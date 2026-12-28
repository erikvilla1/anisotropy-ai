"""A bonded joint held against a factor of safety stated (ADR-0184 amendment 50). The numbers it is checked against are worked here by closed forms, or were
derived apart from the engine: the single lap's limit with its bending in it is two beams and the glue solved as a boundary value problem."""

import copy
import math

import pytest

from anisotropy_engine.joint import MissingValues, describe_joint, described_words, joint_from_dict, joint_report, stated_path, with_bending
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_compare import compare_joint
from anisotropy_engine.joint_design import design_joint

E, G, ETA, LENGTH, TAU = 70e3, 900.0, 0.2, 25.0, 40.0
GLUE = {"shear_modulus": G, "thickness": ETA, "shear_strength": TAU}


def table(middle: bool = True, glue=None, load=400, **more) -> dict:
    """Two 2 mm straps on a 4 mm middle, or two 2 mm straps: either way each bond is between 140 kN/mm and 140 kN/mm."""
    return {"units": "mm-MPa", **({"middle": "load_in"} if middle else {}), "adherends": {"load_in": {"modulus": E}, "load_out": {"modulus": E}},
            "steps": [{"length": LENGTH, "load_in_thickness": 4 if middle else 2, "load_out_thickness": 2}],
            "adhesives": glue or [dict(GLUE)], **({} if load is None else {"applied": {"load": load}}), **more}


def state(path: str, value, unit=None) -> dict:
    return {"path": path, "value": value, "unit": unit}


def report(data: dict, factor=None) -> dict:
    return joint_report(joint_from_dict(data | ({} if factor is None else {"safety": {"factor": factor}})))


def answer(data: dict, factor=None) -> dict:
    return report(data, factor)["adhesives"][0]


def limit(g: float = G, tau: float = TAU) -> float:
    lam = math.sqrt(g / ETA * 2 / (E * 2))
    return 2 * tau * 2 * math.tanh(lam * LENGTH / 2) / lam


@pytest.mark.parametrize("factor, allows, margin", [(1.5, 144.47, -0.278), (2, 108.36, -0.458)])
def test_a_single_lap_is_held_against_the_factor_with_its_bending_in_it(factor, allows, margin):
    # 216.71 N/mm by the two beams and the glue solved apart; 314.41 N/mm were the bond held flat
    own = answer(table(middle=False, load=200), factor)
    bent = with_bending(own)
    assert bent["elastic_limit_load"] == pytest.approx(216.71, rel=1e-3) and bent["reserve"]["margin"] == pytest.approx(0.0836, abs=1e-3)
    assert bent["safety"]["limit"] == {"allows": pytest.approx(allows, rel=1e-3), "margin": pytest.approx(margin, abs=1e-3), "kept": False}
    assert own["safety"]["limit"]["allows"] == pytest.approx(limit() / 2 / factor, rel=1e-9)  # held flat, and under its own name


@pytest.mark.parametrize("factor", [1.5, 2, 3.25])
def test_a_double_lap_allows_its_limit_over_the_factor(factor):
    own, bare = report(table(), factor), report(table())
    ratio = limit() / 400 / factor
    assert own["safety"] == {"factor": factor, "load": 400, "needs": 400 * factor}
    assert own["adhesives"][0]["safety"] == {"limit": {"allows": pytest.approx(limit() / factor, rel=1e-9), "margin": pytest.approx(ratio - 1, rel=1e-9), "kept": ratio >= 1}}
    # nothing else moves: the stress under the load, the limit and its place beside the load are the joint's own
    left = {key: value for key, value in own["adhesives"][0].items() if key != "safety"}
    assert left == bare["adhesives"][0] and "safety" not in bare and "safety" not in bare["adhesives"][0]


@pytest.mark.parametrize("glue, name, factor, allows, margin", [
    (GLUE, "limit", 1.5, 419.22, 0.0480), (GLUE, "limit", 2, 314.41, -0.214), (GLUE | {"plastic_strain": 0.1}, "failure", 1.5, 977.2, 1.443),
    (GLUE | {"plastic_strain": 0.1}, "failure", 2, 732.9, 0.832), ({"shear_modulus": 400, "thickness": ETA, "shear_strength": 25}, "limit", 2, 287.28, -0.282)])
def test_the_numbers_worked_before_the_engine_was_changed(glue, name, factor, allows, margin):
    row = answer(table(glue=[glue]), factor)["safety"][name]
    assert row == {"allows": pytest.approx(allows, rel=1e-3), "margin": pytest.approx(margin, abs=1e-3), "kept": margin >= 0}


def test_the_failure_load_is_held_against_the_factor_too():
    # plastic strain 0.1: a length p yields at each end, from the strain the elastic trough between leaves there
    lam, c, elastic = math.sqrt(G / ETA * 2 / (E * 2)), LENGTH / 2, TAU / G
    low, high = 0.0, c
    for _ in range(80):
        p = (low + high) / 2
        strain = elastic * (1 + lam * p * math.tanh(lam * (c - p)) + (lam * p) ** 2 / 2)
        low, high = (p, high) if strain < elastic + 0.1 else (low, p)
    fails = 2 * (2 * p * TAU + 2 * TAU * math.tanh(lam * (c - p)) / lam)
    own = answer(table(glue=[GLUE | {"plastic_strain": 0.1}]), 2)
    assert own["safety"]["failure"] == {"allows": pytest.approx(fails / 2, rel=1e-6), "margin": pytest.approx(fails / 800 - 1, rel=1e-6), "kept": True}
    assert own["safety"]["limit"]["kept"] is False  # elastic to 314 N/mm with a factor of 2, and failing at 1,466


def test_an_adherend_that_breaks_first_is_held_against_the_factor():
    data = table(glue=[GLUE | {"plastic_strain": 0.1}])
    data["adherends"]["load_in"]["tension_strength"] = data["adherends"]["load_out"]["tension_strength"] = 300
    own = answer(data, 2)
    assert own["breaks"]["first"] in ("load_in", "load_out") and own["breaks"]["load"] == pytest.approx(1200)
    assert own["safety"]["breaks"] == {"allows": pytest.approx(600), "margin": pytest.approx(0.5), "kept": True}
    assert own["safety"]["failure"]["allows"] == pytest.approx(own["failure_load"] / 2)


def test_two_loads_are_raised_together():
    data = table(applied={"load": 400, "shear": 100})
    for side in ("load_in", "load_out"):
        data["adherends"][side]["shear_modulus"] = 26e3
    slow = math.sqrt(G / ETA * 2 / (26e3 * 2))
    alone = 2 * TAU * 2 * math.tanh(slow * LENGTH / 2) / slow
    times = 1 / math.hypot(400 / limit(), 100 / alone)
    own = answer(data, 1.5)["safety"]["limit"]
    assert own == {"allows": pytest.approx(400 * times / 1.5, rel=1e-9), "allows_shear": pytest.approx(100 * times / 1.5, rel=1e-9),
                   "margin": pytest.approx(times / 1.5 - 1, rel=1e-9), "kept": False}


def test_a_shear_load_alone_is_held_against_it():
    data = table(applied={"shear": 100})
    for side in ("load_in", "load_out"):
        data["adherends"][side]["shear_modulus"] = 26e3
    slow = math.sqrt(G / ETA * 2 / (26e3 * 2))
    alone = 2 * TAU * 2 * math.tanh(slow * LENGTH / 2) / slow
    own = report(data, 2)
    assert own["safety"]["load"] == pytest.approx(100) and own["adhesives"][0]["safety"]["limit"] == {
        "allows": pytest.approx(alone / 2, rel=1e-9), "margin": pytest.approx(alone / 200 - 1, rel=1e-9), "kept": alone >= 200}


@pytest.mark.parametrize("factor", [1.5, 2])
def test_a_temperature_change_is_not_multiplied(factor):
    data = table(temperature={"change": -50})
    data["adherends"]["load_in"]["thermal_expansion"], data["adherends"]["load_out"]["thermal_expansion"] = 23e-6, 12e-6
    lam = math.sqrt(G / ETA * 2 / (E * 2))
    heat = G / ETA * 11e-6 * 50 * math.tanh(lam * LENGTH / 2) / lam  # what the change alone leaves at the ends
    allows = limit() * (TAU - heat) / TAU / factor
    own = answer(data, factor)["safety"]["limit"]
    assert own["allows"] == pytest.approx(allows, rel=1e-6) and own["margin"] == pytest.approx(allows / 400 - 1, rel=1e-6)
    # what it would be with the change multiplied as well
    assert own["allows"] > 1.15 * limit() * (TAU / factor - heat) / TAU
    alone = answer({key: value for key, value in data.items() if key != "applied"}, factor)
    assert alone["safety"]["limit"] == {"allows": pytest.approx(allows, rel=1e-6)}  # no load stated: what it allows, and no verdict


def test_each_adhesive_is_held_against_it_by_itself():
    first, second = report(table(glue=[dict(GLUE), {"shear_modulus": 400, "thickness": ETA, "shear_strength": 25}]), 1.5)["adhesives"]
    assert (first["safety"]["limit"]["kept"], second["safety"]["limit"]["kept"]) == (True, False)
    assert second["safety"]["limit"]["allows"] == pytest.approx(limit(400, 25) / 1.5, rel=1e-9)


@pytest.mark.parametrize("middle", [True, False])
@pytest.mark.parametrize("factor", [1.5, 2, 3])
def test_a_load_of_just_what_it_allows_is_kept(middle, factor):
    of = lambda data, by=None: with_bending(a) if "bent" in (a := answer(data, by)) else a  # noqa: E731
    most = of(table(middle, load=100))["elastic_limit_load"]
    assert of(table(middle, load=most / factor), factor)["safety"]["limit"] == {"allows": pytest.approx(most / factor), "margin": 0.0, "kept": True}
    over = of(table(middle, load=1.0001 * most / factor), factor)["safety"]["limit"]
    assert over["kept"] is False and over["margin"] < 0


def test_a_pushed_joint_and_a_width_are_held_against_it_by_size():
    own = answer(table(applied={"load": -400, "width": 30}), 2)
    assert own["safety"]["limit"] == {"allows": pytest.approx(limit() / 2, rel=1e-9), "allows_total": pytest.approx(limit() * 15, rel=1e-9),
                                      "margin": pytest.approx(limit() / 800 - 1, rel=1e-9), "kept": False}


def test_a_load_at_a_design_strain_is_held_against_it():
    own = answer(table(glue=[GLUE | {"plastic_strain": 0.1, "design_share": 0.25}]), 2)
    assert own["safety"]["design"] == {"allows": own["design"]["load"] / 2, "margin": pytest.approx(own["design"]["load"] / 800 - 1), "kept": own["design"]["load"] >= 800}


def test_what_is_not_known_is_left_out():
    glue = [{"shear_modulus": G, "thickness": ETA}]
    assert answer(table(glue=glue), 2)["safety"] == {}
    free = report(table(load=None), 2)
    assert free["safety"] == {"factor": 2} and free["adhesives"][0]["safety"] == {"limit": {"allows": pytest.approx(limit() / 2, rel=1e-9)}}
    lap = answer(table(False, glue, load=200), 2)
    assert lap["safety"] == {} and with_bending(lap)["safety"] == {}


def test_it_is_stated_kept_and_taken_off():
    made = describe_joint(table(), [state("safety.factor", 1.5)])
    assert made["safety"] == {"factor": 1.5} and described_words(made, [state("safety.factor", 1.5)]) == ["a factor of safety of 1.5 on the load"]
    assert stated_path("safety.factor") == ("safety", None, "factor") and stated_path("safety.margin") is None
    assert describe_joint(made, [state("applied.load", 300)])["safety"] == {"factor": 1.5}
    in_pounds = describe_joint(made, [state("units", "US")])
    assert in_pounds["safety"] == {"factor": 1.5}
    ours, theirs = answer(made)["safety"]["limit"], answer(in_pounds)["safety"]["limit"]
    assert theirs["margin"] == pytest.approx(ours["margin"], rel=1e-6) and theirs["allows"] * 0.1751268 == pytest.approx(ours["allows"], rel=1e-6)
    off = describe_joint(made, [state("safety.factor", 1)])
    assert off == table() and described_words(off, [state("safety.factor", 1)]) == ["no factor of safety"]
    assert report(table(), 1) == report(table())


def test_a_joint_of_its_own_does_not_take_the_one_befores_factor():
    entries = [state("adherends.load_in.modulus", E), state("adherends.load_out.modulus", E), state("steps.1.length", 25), state("steps.1.load_in_thickness", 2),
               state("steps.1.load_out_thickness", 2), *(state(f"adhesives.1.{key}", value) for key, value in GLUE.items())]
    held = table() | {"safety": {"factor": 2}}
    assert "safety" not in describe_joint(held, entries, whole=True)
    assert describe_joint(held, [*entries, state("safety.factor", 3)], whole=True)["safety"] == {"factor": 3}


@pytest.mark.parametrize("value, error", [(0.5, ValueError), (0, ValueError), (-2, ValueError), (150, MissingValues), ("two", ValueError), (True, ValueError), (float("nan"), ValueError)])
def test_a_factor_that_is_none_is_refused(value, error):
    with pytest.raises(ValueError) as one:
        joint_from_dict(table(safety={"factor": value}))
    with pytest.raises(ValueError) as other:
        describe_joint(table(), [state("safety.factor", value)])
    assert type(one.value) is error and type(other.value) is error
    if error is MissingValues:
        assert "150 % is 1.5" in one.value.missing[0]
    with pytest.raises(ValueError):
        joint_from_dict(table(safety={"margin": 1.5}))


def test_joints_side_by_side_each_hold_their_own():
    data = table() | {"safety": {"factor": 1.5}}
    before = copy.deepcopy(data)
    found = joint_cases(data, [{"name": "as it is", "stated": []}, {"name": "less load", "stated": [state("applied.load", 100)]}, {"name": "more asked", "stated": [state("safety.factor", 2)]},
                               {"name": "none", "stated": [state("safety.factor", 1)]}])
    rows = [case["adhesives"][0] for case in found["cases"]]
    assert data == before and found["safety"]["factor"] == 1.5 and [case.get("safety", {}).get("factor") for case in found["cases"]] == [1.5, 1.5, 2, None]
    assert [row["elastic"] for row in rows] == [True] * 4  # at the load stated, whatever is asked beyond it
    assert [row["safety"]["limit"]["kept"] if "safety" in row else None for row in rows] == [True, True, False, None]
    assert rows[1]["safety"]["limit"]["margin"] == pytest.approx(limit() / 150 - 1, rel=1e-9)


def test_a_comparison_holds_each_row_against_it():
    lap = table(middle=False, load=100) | {"safety": {"factor": 2}}
    found = compare_joint(lap, "applied.load", [state("", 100), state("", 200)])
    assert found["safety"] == {"factor": 2, "load": 100, "needs": 200} and found["bending"]["loads"] == "bent"
    rows = {row["value"]: row["adhesives"][0] for row in found["rows"]}
    assert [(rows[load]["elastic"], rows[load]["safety"]["limit"]["kept"]) for load in (100, 200)] == [(True, True), (True, False)]
    assert rows[200]["safety"]["limit"] == {"allows": pytest.approx(108.36, rel=1e-3), "margin": pytest.approx(-0.458, abs=1e-3), "kept": False}
    assert "safety" not in compare_joint(table(), "applied.load", [state("", 100)])["rows"][0]["adhesives"][0]


def test_a_bond_laid_out_for_a_load_carries_it_with_the_factor():
    stated = [state("adherends.load_in.modulus", E), state("adherends.load_out.modulus", E), state("adherends.load_in.tension_strength", 900), state("adherends.load_out.tension_strength", 900),
              state("steps.all.load_in_thickness", 4), state("steps.all.load_out_thickness", 4), *(state(f"adhesives.1.{key}", value) for key, value in (GLUE | {"plastic_strain": 0.1}).items())]
    asked = [state("design.load", 600)]
    bare, kept = design_joint(None, stated, limits=asked), design_joint(None, [*stated, state("safety.factor", 1.5)], limits=asked)
    assert bare["need"] == {"load": 600, "kind": "load", "met": True, "any": True}
    assert kept["need"] == {"load": 600, "kind": "load", "met": True, "any": True, "factor": 1.5, "needs": 900} and kept["chosen"]["load"] >= 900 > bare["chosen"]["load"]
    assert kept["chosen"]["overlap"] > bare["chosen"]["overlap"] and kept["report"]["safety"]["factor"] == 1.5
    assert bare["bends"]["met"] is (bare["bends"]["load"] >= 600) and kept["bends"]["met"] is (kept["bends"]["load"] >= 900)
    over = design_joint(None, [*stated, state("safety.factor", 5)], limits=asked)
    assert over["need"]["met"] is False and over["need"]["any"] is False


def test_an_overlap_by_the_rule_passes_the_load_with_the_factor():
    stated = [state("adherends.load_in.modulus", E), state("adherends.load_out.modulus", E), state("adherends.load_in.tension_strength", 900), state("adherends.load_out.tension_strength", 900),
              state("steps.all.load_in_thickness", 4), state("steps.all.load_out_thickness", 4), *(state(f"adhesives.1.{key}", value) for key, value in (GLUE | {"plastic_strain": 0.1}).items())]
    rule = [state("design.load", 400), state("design.transfer_lengths", 2)]
    bare, kept = design_joint(None, stated, limits=rule)["rule"], design_joint(None, [*stated, state("safety.factor", 1.5)], limits=rule)["rule"]
    assert (bare["develops"], kept["develops"]) == (400, 600) and kept["plastic"] == pytest.approx(600 / TAU) and kept["elastic"] == bare["elastic"]
