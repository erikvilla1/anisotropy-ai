"""Several bonded joints worked side by side (ADR-0238), checked against closed forms written here and each joint worked on its own."""

import copy
import functools
import math

import pytest

from anisotropy_engine.joint import describe_joint, joint_from_dict, joint_report
from anisotropy_engine.joint_cases import MAX_CASES, MOST_BENT, joint_cases

held_flat = functools.partial(joint_cases, bending=False)  # against closed forms of the bond held flat

STEPPED = {"units": "mm-MPa", "adherends": {"load_in": {"name": "titanium lug", "modulus": 110000}, "load_out": {"name": "carbon skin", "modulus": 62000}},
           "steps": [{"length": 18, "load_in_thickness": 5, "load_out_thickness": 2}, {"length": 22, "load_in_thickness": 3, "load_out_thickness": 4}, {"length": 25, "load_in_thickness": 1.5, "load_out_thickness": 6}],
           "adhesives": [{"shear_modulus": 900, "thickness": 0.15, "shear_strength": 30}], "applied": {"load": 420}}


def state(path: str, value, unit=None) -> dict:
    return {"path": path, "value": value, "unit": unit}


PLAIN = [state("steps.count", 1), state("steps.1.length", 65), state("steps.1.load_in_thickness", 5), state("steps.1.load_out_thickness", 6)]


def lap_peaks(length: float, inner: float, outer: float, G: float, eta: float, load: float) -> tuple[float, float]:
    """A lap of one step's shear stress at its start and its end, `inner` and `outer` the two adherends' E t."""
    lam = math.sqrt(G / eta * (1 / inner + 1 / outer))
    shared, u = load * outer / (inner + outer), lam * length / 2
    even, odd = shared - load / 2, load / 2
    return lam * (even * math.tanh(u) + odd / math.tanh(u)), lam * (-even * math.tanh(u) + odd / math.tanh(u))


def test_each_case_is_a_whole_joint_with_only_what_it_states_changed():
    given = copy.deepcopy(STEPPED)
    found = joint_cases(given, [{"name": "stepped", "stated": []}, {"name": "plain", "stated": PLAIN}])
    assert given == STEPPED  # the joint itself is not changed
    stepped, plain = found["cases"]
    assert (stepped["name"], stepped["steps"], stepped["differs"]) == ("stepped", 3, []) and (plain["steps"], plain["length"]) == (1, 65)
    assert plain["joint"]["steps"] == [{"length": 65, "load_in_thickness": 5, "load_out_thickness": 6}] and plain["joint"]["adhesives"] == STEPPED["adhesives"]
    start, end = lap_peaks(65, 110000 * 5, 62000 * 6, 900, 0.15, 420)
    row, = plain["adhesives"]
    assert [b["shear"] for b in row["boundaries"]] == pytest.approx([start, end], rel=1e-9) and row["peak_shear"] == pytest.approx(max(start, end), rel=1e-9)
    assert row["elastic_limit_load"] == pytest.approx(420 * 30 / max(start, end), rel=1e-9) and row["basis"] == "load" and row["elastic"] is False
    own = joint_report(joint_from_dict(STEPPED))["adhesives"][0]
    assert stepped["adhesives"][0]["curve"] == own["at_load"]["curve"] and stepped["adhesives"][0]["elastic_limit_load"] == own["elastic_limit_load"]
    assert [b["load_out_force"] for b in stepped["adhesives"][0]["boundaries"]] == [b["load_out_force"] for b in own["at_load"]["boundaries"]]
    times, = found["beside"]
    assert times["elastic_limit_load"] == pytest.approx([own["elastic_limit_load"] / row["elastic_limit_load"], 1.0]) and "failure_load" not in times


def test_with_no_load_stated_each_case_is_at_its_own_elastic_limit_and_says_where_it_yields():
    even = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 24000, "tension_strength": 270}, "load_out": {"modulus": 24000, "tension_strength": 270}},
            "steps": [{"length": 25, "load_in_thickness": 3, "load_out_thickness": 3}], "adhesives": [{"shear_modulus": 760, "thickness": 0.13, "shear_strength": 52, "plastic_strain": 0}]}
    found = held_flat(even, [{"stated": []}, {"stated": [state("steps.1.load_out_thickness", 6)]}, {"stated": [state("steps.1.load_out_thickness", 0.5)]}])
    first, thick, thin = (case["adhesives"][0] for case in found["cases"])
    assert [place["x"] for place in first["yields_at"]] == [0, 25] and [place["x"] for place in thick["yields_at"]] == [0] and [place["x"] for place in thin["yields_at"]] == [25]
    for case, outer in ((first, 3), (thick, 6), (thin, 0.5)):
        assert case["basis"] == "limit" and case["peak_shear"] == pytest.approx(52) and case["load"] == pytest.approx(case["elastic_limit_load"])
        assert case["breaks"]["load_in"]["whole"] == pytest.approx(270 * 3) and case["breaks"]["load_out"]["whole"] == pytest.approx(270 * outer)
        assert case["elastic_limit_load"] == pytest.approx(52 / max(lap_peaks(25, 24000 * 3, 24000 * outer, 760, 0.13, 1.0)), rel=1e-9)
        # with no plastic strain to it the adhesive fails where it reaches its strength, and the least of the three loads is the joint's
        assert case["failure_load"] == pytest.approx(case["elastic_limit_load"]) and case["expected_load"] == pytest.approx(min(case["failure_load"], 270 * outer, 270 * 3))
    assert (first["first"], thin["first"]) == ("adhesive", "load_out" if 270 * 0.5 < thin["failure_load"] else "adhesive")
    assert found["cases"][1]["differs"] == ["step 1: load-out 6 mm"]


def test_one_case_alone_is_set_beside_the_joint_itself():
    found = joint_cases(STEPPED, [{"name": "thicker film", "stated": [state("adhesives.1.thickness", 0.012, "in")]}])
    assert [case["name"] for case in found["cases"]] == [None, "thicker film"] and found["cases"][1]["joint"]["adhesives"][0]["thickness"] == pytest.approx(0.3048)


def test_a_case_with_one_ply_step_more_keeps_the_skin_and_says_only_what_differs():
    """A patch of 0.4 mm plies on a 2 mm skin, one more in each step; then the same with a step more, every step said again and the skin not (ADR-0238 amendment 3)."""
    ply = [state("adherends.load_out.ply_thickness", 0.4, "mm")]
    patch = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 200000}, "load_out": {"modulus": 200000}}, "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 32}],
             "steps": [{"length": length, "load_in_thickness": 2, "load_out_thickness": 0.4 * plies} for length, plies in ((15, 1), (15, 2), (40, 3))], "applied": {"load": 180}}
    patch = describe_joint(patch, [*ply, *(state(f"steps.{n}.load_out_plies", n) for n in (1, 2, 3))])
    lengths = (15, 15, 15, 40)
    more = [*ply, state("steps.count", 4), *(state(f"steps.{n}.length", length, "mm") for n, length in enumerate(lengths, 1)), *(state(f"steps.{n}.load_out_plies", float(n)) for n in (1, 2, 3, 4))]
    _, grown = joint_cases(patch, [{"stated": []}, {"name": "one ply more", "stated": more}])["cases"]
    whole = describe_joint(patch, [*more, state("steps.all.load_in_thickness", 2, "mm")])
    assert grown["refused"] is None and grown["joint"] == whole
    assert grown["differs"] == ["4 steps", "step 3: 15 mm long", "step 4: 40 mm long, load-out 1.6 mm (4 plies)"]
    # the joint said again whole differs in nothing, and one ply is one
    again = [*ply, state("steps.count", 3), state("steps.2.length", 15, "mm"), state("steps.3.load_out_plies", 3)]
    same, single = joint_cases(patch, [{"stated": again}, {"name": "one ply", "stated": [*ply, state("steps.2.load_out_plies", 1)]}])["cases"]
    assert same["differs"] == [] and single["differs"] == ["step 2: load-out 0.4 mm (1 ply)"]


def test_a_stepped_joint_beside_the_same_with_no_steps_is_the_plain_lap_stated_whole():
    """Its number of steps alone is enough: what the one step is comes from the stepped joint, and is said (ADR-0238 amendment 3)."""
    _, short, whole = joint_cases(STEPPED, [{"stated": []}, {"name": "no steps", "stated": [state("steps.count", 1)]}, {"name": "stated", "stated": PLAIN}])["cases"]
    assert short["joint"] == whole["joint"] and short["adhesives"] == whole["adhesives"]
    assert short["differs"] == ["1 step", "step 1: 65 mm long, load-in 5 mm, load-out 6 mm"]


def test_a_case_that_cannot_be_worked_keeps_its_reason_and_stops_none_of_the_others():
    found = joint_cases(STEPPED, [{"stated": []}, {"name": "four steps", "stated": [state("steps.count", 4)]}, {"stated": PLAIN}])
    assert [bool(case["refused"]) for case in found["cases"]] == [False, True, False] and "missing" in found["cases"][1]["refused"]
    assert found["beside"][0]["peak_shear"][1] is None


@pytest.mark.parametrize(("cases", "says"), [
    ([], "by their cases"), ([{"stated": []}], "From 2 to"), ([{"stated": [state("steps.1.length", n + 1)]} for n in range(MAX_CASES + 1)], "From 2 to"), ([{"stated": []}, {"name": "same", "stated": []}], "they are one joint"),
    ([{"stated": []}, {"stated": [state("units", "SI")]}], "one unit system"), ([{"stated": []}, {"stated": [state("adhesives.count", 2)]}], "the same adhesives")])
def test_what_is_no_set_of_joints_is_refused(cases, says):
    with pytest.raises(ValueError, match=says):
        joint_cases(STEPPED, cases)


def test_cases_over_a_range_are_each_worked_at_every_point():
    through = lambda G: [state(f"adherends.{side}.transverse_shear_modulus", G) for side in ("load_in", "load_out")]  # noqa: E731
    lap = STEPPED | {"steps": [{"length": 50, "load_in_thickness": 2.5, "load_out_thickness": 2}], "adherends": {side: row | {"transverse_shear_modulus": 4000} for side, row in STEPPED["adherends"].items()}}
    found = held_flat(lap, [{"name": f"{G} MPa", "stated": through(G)} for G in (3000, 9000, 60000)], {"path": "adhesives.all.thickness", "from": state("", 0.03), "to": state("", 1.2)})
    against = found["against"]
    assert (against["name"], against["unit"], against["wide"]) == ("adhesive thickness", "mm", True)
    assert [row["value"] for row in against["rows"] if row["round"]] == pytest.approx([0.03, 0.05, 0.1, 0.2, 0.5, 1, 1.2]) and len(against["rows"]) > 40
    for row in against["rows"]:
        for G, (each,) in zip((3000, 9000, 60000), row["cases"], strict=True):
            plain = max(lap_peaks(50, 110000 * 2.5, 62000 * 2, 900, row["value"], 420))
            softer = max(lap_peaks(50, 110000 * 2.5, 62000 * 2, 1, row["value"] / 900 + 4.5 / 3 / G, 420))
            assert each["peak_shear"] == pytest.approx(softer, rel=1e-9) and each["ratio"] == pytest.approx(softer / plain, rel=1e-9)
            assert each["elastic_limit_load"] == pytest.approx(420 * 30 / softer, rel=1e-9) and each["failure_load"] is None
    # the joint itself alone over a range
    own, = zip(*(row["cases"] for row in held_flat(lap, [{"stated": []}], {"path": "adhesives.all.thickness", "from": state("", 0.03), "to": state("", 1.2)})["against"]["rows"]), strict=True)
    assert [row["peak_shear"] for row, in own] == pytest.approx([max(lap_peaks(50, 110000 * 2.5, 62000 * 2, 1, row["value"] / 900 + 4.5 / 3 / 4000, 420)) for row in against["rows"]], rel=1e-9)
    with pytest.raises(ValueError, match="worked over"):
        held_flat(lap, [{"stated": through(3000)}], {"path": "steps.count", "from": state("", 1), "to": state("", 3)})
    with pytest.raises(ValueError, match="two different values"):
        held_flat(lap, [{"stated": through(3000)}], {"path": "adhesives.all.thickness", "from": state("", 0.1), "to": state("", 0.1)})


def test_a_thickness_counted_in_plies_is_said_with_their_number_alone():
    found = joint_cases(STEPPED, [{"stated": []}, {"stated": [state("adherends.load_out.ply_thickness", 0.25, "mm"), state("steps.3.load_out_plies", 32)]}])
    assert found["cases"][1]["differs"] == ["step 3: load-out 8 mm (32 plies)"] and found["cases"][1]["joint"]["steps"][2]["load_out_thickness"] == 8


def double_lap(length: float, inner: float, G: float, eta: float, tau: float, plastic: float) -> tuple[float, float]:
    """An even double lap whose bond yields from both ends: the load on both bonds together that brings it to its plastic strain, and the length still
    elastic. Written here: beyond the elastic part's end the strain grows with the constant stress, from the slope the elastic part leaves it."""
    lam = math.sqrt(2 * G / eta / inner)

    def strain(d: float) -> float:
        p = (length - d) / 2  # yielded at each end
        return lam * tau / G * math.tanh(lam * d / 2) * p + lam**2 * tau / G * p**2 / 2
    low, high = 0.0, length
    for _ in range(200):
        d = (low + high) / 2
        low, high = (d, high) if strain(d) > plastic else (low, d)
    return 2 * tau * (length - d + 2 / lam * math.tanh(lam * d / 2)), d


def test_joints_that_yield_before_they_fail_show_each_at_the_load_it_fails_at():
    even = {"units": "mm-MPa", "middle": "load_in", "adherends": {side: {"modulus": 72000} for side in ("load_in", "load_out")}, "steps": [{"length": 60, "load_in_thickness": 6, "load_out_thickness": 3}],
            "adhesives": [{"shear_modulus": 850, "thickness": 0.15, "shear_strength": 33, "plastic_strain": 0.2}]}
    found = joint_cases(even, [{"stated": []}, {"stated": [state("steps.1.length", 35)]}])
    for case, length in zip(found["cases"], (60, 35), strict=True):
        row, = case["adhesives"]
        load, elastic = double_lap(length, 72000 * 3, 850, 0.15, 33, 0.2)
        failed = row["at_failure"]
        assert row["failure_load"] == pytest.approx(load, rel=1e-6) and failed["load"] == row["failure_load"] and failed["elastic_length"] == pytest.approx(elastic, rel=1e-5)
        assert [zone["length"] for zone in failed["yielded"]] == pytest.approx([(length - elastic) / 2] * 2, rel=1e-5)
        assert max(failed["strain_curve"]) == pytest.approx(33 / 850 + 0.2) and len(failed["curve"]) == len(failed["strain_curve"])
        assert row["longest"] >= row["failure_load"]
    assert found["cases"][0]["adhesives"][0]["longest"] == found["cases"][1]["adhesives"][0]["longest"]


def test_a_brittle_bond_past_its_load_is_compared_by_what_its_stress_would_be():
    lap = STEPPED | {"adhesives": [STEPPED["adhesives"][0] | {"plastic_strain": 0}]}
    stepped, plain = (case["adhesives"][0] for case in joint_cases(lap, [{"stated": []}, {"stated": PLAIN}])["cases"])
    peak = max(lap_peaks(65, 110000 * 5, 62000 * 6, 900, 0.15, 420))
    assert plain["failure_load"] == pytest.approx(420 * 30 / peak) and plain["failure_load"] < 420
    assert (plain["basis"], plain["load"], plain["elastic"]) == ("load", 420, False) and plain["peak_shear"] == pytest.approx(peak)
    assert stepped["peak_shear"] == joint_cases(STEPPED, [{"stated": []}, {"stated": PLAIN}])["cases"][0]["adhesives"][0]["peak_shear"]
    # one that yields first has no such state, and is shown at the load it fails at
    soft = STEPPED | {"adhesives": [STEPPED["adhesives"][0] | {"plastic_strain": 0.001}]}
    assert joint_cases(soft, [{"stated": []}, {"stated": PLAIN}])["cases"][1]["adhesives"][0]["basis"] == "failure"


def bent(free=(60, 80), thick=6, length=40, plastic=0.5, **adhesive) -> dict:
    """A pulled lap of one bond, a 2 mm plate on one `thick`: the overlap bends."""
    return {"units": "mm-MPa", "adherends": {side: {"modulus": 70000, "tension_strength": 300} | ({} if run is None else {"free_length": run}) for side, run in zip(("load_in", "load_out"), free, strict=True)},
            "steps": [{"length": length, "load_in_thickness": 2, "load_out_thickness": thick}],
            "adhesives": [{"shear_modulus": 900, "thickness": 0.2, "shear_strength": 40, "plastic_strain": plastic} | adhesive], "applied": {"load": 60}}


def test_joints_that_bend_are_set_side_by_side_by_their_loads_with_the_bending_in_them():
    """Two joints that differ in how far one plate runs on alone: held flat they are one joint (the second review of amendment 47)."""
    given, shorter = bent(peel_strength=60), [state("adherends.load_out.free_length", 20)]
    found = joint_cases(given, [{"stated": []}, {"stated": shorter}])
    assert found["bending"]["loads"] == "bent" and found["bending"]["peel"] == ["checked"]
    for case, table in zip(found["cases"], (given, describe_joint(given, shorter)), strict=True):
        (row,), alone = case["adhesives"], joint_report(joint_from_dict(table))["adhesives"][0]
        of, breaks = alone["bent"], alone["bent"]["breaks"]
        assert (row["expected_load"], row["first"], row["elastic_limit_load"], row["failure_load"], row["missing"]) == (breaks["load"], breaks["first"], of["elastic_limit_load"], of["failure_load"], breaks["missing"])
        assert row["peak_shear"] == alone["bending"]["at_load"]["peak_shear"] and row["elastic"] is (of["reserve"]["factor"] >= 1) and row["no_load"] is None
        assert row["held_flat"]["expected_load"] == alone["breaks"]["load"] == pytest.approx(600) and row["curve"] == alone["at_load"]["curve"]
        assert row["at_failure"] is None and row["longest"] is None and row["breaks"]["load_in"]["held"] == pytest.approx(alone["bending"]["adherends"]["load_in"]["load"])
    long, short = (case["adhesives"][0]["expected_load"] for case in found["cases"])
    assert abs(short - long) > 0.2 * min(short, long) and max(found["beside"][0]["expected_load"]) == pytest.approx(max(short, long) / min(short, long))


def test_a_joint_whose_bending_cannot_be_worked_has_no_load_beside_one_that_bends():
    found = joint_cases(bent(free=(None, None), thick=2), [{"stated": []}, {"stated": [state("steps.1.load_out_thickness", 4.1)]}])
    fine, (row,) = found["cases"][0]["adhesives"][0], found["cases"][1]["adhesives"]
    assert found["bending"]["loads"] == "bent" and found["bending"]["why"] == ["free_length"] and fine["no_load"] is None and fine["expected_load"] < 300
    assert row["no_load"] == "free_length" and all(row[key] is None for key in ("peak_shear", "elastic_limit_load", "failure_load", "expected_load", "elastic", "first")) and row["breaks"] == {}
    assert found["beside"] == [{}]


def test_a_joint_whose_peel_is_not_worked_has_no_failure_load_beside_one_that_peels():
    found = joint_cases(bent(free=(None, None), thick=2, shear_modulus=310, peel_strength=5), [{"stated": []}, {"stated": [state("adhesives.1.shear_modulus", 290), state("adhesives.1.shear_strength", 40), state("adhesives.1.peel_strength", 5)]}])
    peels, soft = (case["adhesives"][0] for case in found["cases"])
    assert peels["first"] == "peel" and peels["expected_load"] == peels["peel_load"] and found["bending"]["peel"] == ["checked"]
    assert soft["no_load"] == "soft" and soft["expected_load"] is None and soft["failure_load"] is None and soft["elastic_limit_load"] > 0


def test_joints_only_some_of_which_bend_are_all_held_flat_with_the_bent_loads_beside():
    """A plain lap beside the same with a step in it: what the step does is not to be read off a load that bends and one that does not."""
    given = bent(free=(None, None), thick=2)
    step = [state("steps.count", 2), state("steps.1.length", 20), state("steps.2.length", 20), state("steps.1.load_out_thickness", 1), state("steps.2.load_out_thickness", 2)]
    found = joint_cases(given, [{"stated": []}, {"stated": step}])
    plain, stepped = (case["adhesives"][0] for case in found["cases"])
    assert found["bending"] == {"loads": "flat", "why": ["steps"], "peel": None, "free_length": None}
    assert plain["expected_load"] == pytest.approx(600) and stepped["bent"] is None and plain["bent"]["expected_load"] < 300


@pytest.mark.parametrize(("change", "words"), [({"free": (None, None)}, "how far each runs on"), ({"shear_modulus": 100, "peel_strength": 5}, "too soft")])
def test_joints_that_differ_only_in_what_the_bending_uses_are_refused_where_it_is_not_worked(change, words):
    with pytest.raises(ValueError, match=words):
        joint_cases(bent(**change), [{"stated": []}, {"stated": [state("adhesives.1.peel_strength", 30)]}])


def test_over_a_range_the_loads_have_the_bending_in_them_at_its_round_values():
    given = bent(free=(None, None), thick=2)
    against = {"path": "steps.all.length", "from": state("", 20), "to": state("", 40)}
    over = joint_cases(given, [{"stated": []}, {"stated": [state("adhesives.1.thickness", 0.4)]}], against)["against"]
    assert over["bending"]["loads"] == "bent" and over["bending"]["free_length"]["load_in"]["at_least"] > 0
    for row in over["rows"]:
        for thickness, (each,) in zip((0.2, 0.4), row["cases"], strict=True):
            if not row["round"]:
                assert each["expected_load"] is None and each["peak_shear"] is None
                continue
            alone = joint_report(joint_from_dict(bent(free=(None, None), thick=2, length=row["value"], thickness=thickness)))["adhesives"][0]
            assert each["expected_load"] == pytest.approx(alone["bent"]["breaks"]["load"], rel=1e-9) and each["peak_shear"] == pytest.approx(alone["bending"]["at_load"]["peak_shear"], rel=1e-9)


def test_a_range_over_a_change_that_ends_the_bending_is_held_flat_and_many_joints_are_worked_at_fewer_values():
    given = bent(free=(None, None), thick=2)
    warm = joint_cases(describe_joint(given, [state("adherends.load_in.thermal_expansion", 23e-6), state("adherends.load_out.thermal_expansion", 10e-6)]),
                       [{"stated": []}], {"path": "temperature.change", "from": state("", -60), "to": state("", 0)})
    assert warm["bending"]["loads"] == "bent" and warm["against"]["bending"]["loads"] == "flat"
    many = joint_cases(given, [{"stated": [state("adhesives.1.thickness", 0.2 + n / 100)]} for n in range(1, 9)], {"path": "steps.all.length", "from": state("", 20), "to": state("", 60)})["against"]
    assert 3 <= sum(row["round"] for row in many["rows"]) <= MOST_BENT / 8 and [many["rows"][0]["value"], many["rows"][-1]["value"]] == [20, 60]
