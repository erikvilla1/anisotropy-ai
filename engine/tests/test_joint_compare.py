"""One value of a bonded joint compared at several (ADR-0184 amendment 32), checked against a closed form written here, not the engine's."""

import copy
import functools
import math

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.joint_compare import LINE_POINTS, compare_joint, compared_kind

LAP = {"units": "mm-MPa", "adherends": {"load_in": {"name": "plate", "modulus": 70000}, "load_out": {"modulus": 70000}},
       "steps": [{"length": 40, "load_in_thickness": 3, "load_out_thickness": 3}],
       "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], "applied": {"load": 300}}


held_flat = functools.partial(compare_joint, bending=False)  # against closed forms of the bond held flat


def lap(**changed) -> dict:
    return copy.deepcopy(LAP) | changed


def volkersen(length: float, *, G: float = 800, eta: float = 0.2, t: float = 3, P: float = 300, E: float = 70000) -> tuple[float, float]:
    """A balanced lap's shear stress at its ends and in its middle."""
    half = math.sqrt(G / eta * 2 / (E * t)) * length / 2
    return P / length * half / math.tanh(half), P / length * half / math.sinh(half)


def peaks(found: dict) -> dict[float, float]:
    return {row["value"]: row["adhesives"][0]["peak_shear"] for row in found["rows"]}


def test_every_row_is_the_joint_worked_at_that_value():
    given = lap()
    found = held_flat(given, "steps.all.length", [{"value": 20}, {"value": 30}, {"value": 60}])
    assert [row["value"] for row in found["rows"]] == [20, 30, 40, 60] and [row["current"] for row in found["rows"]] == [False, False, True, False]
    for row in found["rows"]:
        (one,), (end, middle) = row["adhesives"], volkersen(row["value"])
        assert one["peak_shear"] == pytest.approx(end, rel=1e-9) and one["least_shear"] == pytest.approx(middle, rel=1e-9)
        assert one["elastic_limit_load"] == pytest.approx(300 * 35 / end, rel=1e-9) and one["elastic"] is True
    assert (found["name"], found["unit"], found["present"], found["stated"]) == ("overlap", "mm", 40.0, True)
    assert given == LAP  # a comparison changes nothing


def test_with_no_values_it_looks_about_the_one_the_joint_has_and_says_so():
    found = compare_joint(lap(), "steps.1.length")
    assert [row["value"] for row in found["rows"]] == [20, 30, 40, 60] and found["stated"] is False
    assert [row["value"] for row in compare_joint(lap(applied={"load": 12.7}), "applied.load")["rows"]] == [6.35, 9.5, 12.7, 19]


def test_the_graphs_points_are_worked_and_none_is_drawn_between():
    found = held_flat(lap(), "steps.all.length")
    assert len(found["line"]) == LINE_POINTS + 3 and [p["value"] for p in found["line"]] == sorted(p["value"] for p in found["line"])
    for point in found["line"]:
        assert point["adhesives"][0]["peak_shear"] == pytest.approx(volkersen(point["value"])[0], rel=1e-9)


def test_where_a_larger_value_stops_mattering_is_said_only_where_it_does():
    found = held_flat(lap(), "steps.all.length")
    ends = {length: volkersen(length)[0] for length in (20, 30, 60)}
    assert abs(ends[30] / ends[60] - 1) < 0.01 < abs(ends[20] / ends[60] - 1)
    at = {"from": 30.0, "every_row": False}
    assert found["flat"] == [{"peak_shear": at, "elastic_limit_load": at, "failure_load": None}]
    assert held_flat(lap(), "applied.load")["flat"][0]["peak_shear"] is None


def test_a_range_is_worked_at_its_ends_and_at_round_values_between():
    found = compare_joint(lap(), "steps.all.length", [{"value": 1, "unit": "in"}, {"value": 60, "unit": "mm"}], between=True)
    assert [row["value"] for row in found["rows"]] == [25.4, 30, 40, 50, 60]
    assert [row.get("typed") for row in found["rows"]] == ["1 in", None, None, None, None]


def test_the_same_joint_in_inches_gives_the_same_stresses():
    psi, inch = 0.006894757293168361, 25.4
    us = {"units": "psi", "adherends": {"load_in": {"modulus": 70000 / psi}, "load_out": {"modulus": 70000 / psi}},
          "steps": [{"length": 40 / inch, "load_in_thickness": 3 / inch, "load_out_thickness": 3 / inch}],
          "adhesives": [{"shear_modulus": 800 / psi, "thickness": 0.2 / inch}], "applied": {"load": 300 / psi / inch}}
    found = held_flat(us, "steps.all.length", [{"value": 20, "unit": "mm"}])
    assert found["unit"] == "in" and found["rows"][0]["typed"] == "20 mm"
    assert found["rows"][0]["adhesives"][0]["peak_shear"] * psi == pytest.approx(volkersen(20)[0], rel=1e-6)


@pytest.mark.parametrize(("path", "value", "same"), [
    ("adhesives.1.thickness", 0.5, {"eta": 0.5}), ("adhesives.all.shear_modulus", 400, {"G": 400}), ("applied.load", 450, {"P": 450})])
def test_other_inputs_are_compared_the_same_way(path, value, same):
    assert peaks(held_flat(lap(), path, [{"value": value}]))[value] == pytest.approx(volkersen(40, **same)[0], rel=1e-9)


def test_an_adhesive_past_its_limit_says_so_and_one_worked_to_failure_gives_its_load():
    found = held_flat(lap(), "applied.load", [{"value": 500}])
    assert [row["adhesives"][0]["elastic"] for row in found["rows"]] == [True, False]
    ductile = lap(adhesives=[LAP["adhesives"][0] | {"plastic_strain": 0.5}])
    row = held_flat(ductile, "steps.all.length", [{"value": 60}])["rows"][-1]
    alone = joint_report(joint_from_dict(ductile | {"steps": [LAP["steps"][0] | {"length": 60}]}))["adhesives"][0]
    assert row["adhesives"][0]["failure_load"] == pytest.approx(alone["failure_load"], rel=1e-12)


def test_a_joint_of_several_steps_names_the_step_or_gives_the_values():
    steps = [{"length": 10, "load_in_thickness": 3, "load_out_thickness": 1}, {"length": 15, "load_in_thickness": 1, "load_out_thickness": 3}]
    found = compare_joint(lap(steps=steps), "steps.2.length")
    assert found["name"] == "length of step 2" and found["present"] == 15
    with pytest.raises(ValueError, match="the steps differ in it"):
        compare_joint(lap(steps=steps), "steps.all.length")
    both = compare_joint(lap(steps=steps), "steps.all.length", [{"value": 10}, {"value": 20}])
    assert both["present"] is None and [row["value"] for row in both["rows"]] == [10, 20]


def test_a_value_the_calculation_refuses_is_a_row_with_its_reason():
    found = compare_joint(lap(adhesives=[LAP["adhesives"][0] | {"plastic_strain": 0.5}]), "adhesives.1.plastic_strain", [{"value": 0.2}, {"value": 9}])
    assert [bool(row["refused"]) for row in found["rows"]] == [False, False, True] and found["rows"][2]["adhesives"] == []


@pytest.mark.parametrize(("path", "values", "between", "words"), [
    ("steps.count", None, False, "not a value of the joint a comparison varies"), ("adhesives.1.name", None, False, "not a value"),
    ("steps.3.length", None, False, "step 3 is not one of them"), ("steps.all.length", [{"value": -5}], False, "positive"),
    ("steps.all.length", [{"value": 5, "unit": "kg"}], False, "not one of its units"), ("steps.all.length", [{"value": 40}], False, "two different values"),
    ("steps.all.length", [{"value": 40}], True, "two different values"), ("steps.all.length", [{"value": 1 + n} for n in range(13)], False, "At most 12"),
    ("temperature.change", None, False, "none of its own"), ("applied.shear", None, False, "none of its own")])
def test_what_cannot_be_compared_is_refused_in_words(path, values, between, words):
    with pytest.raises(ValueError, match=words):
        compare_joint(lap(), path, values, between)


def test_a_joint_that_cannot_be_read_is_refused_before_anything_is_compared():
    with pytest.raises(ValueError, match="missing"):
        compare_joint(lap(steps=[{"length": 40}]), "steps.all.length")


def test_what_may_be_compared_is_the_numbers_a_joint_states():
    assert compared_kind("steps.2.load_in_thickness") == "length" and compared_kind("adherends.load_out.modulus") == "modulus"
    assert compared_kind("temperature.change") == "delta_T" and compared_kind("units") is None and compared_kind("adherends.load_in.thermal_expansion") is None


def test_with_an_adherends_strength_stated_the_load_it_fails_at_is_the_joints_and_names_what_goes_first():
    """Amendment 28's answer in every row: a short overlap fails in the adhesive, below the fully plastic load 35 MPa x 5 mm, a long one in
    the plate, at its strength times its thickness."""
    given = lap(adhesives=[LAP["adhesives"][0] | {"plastic_strain": 0.2}], adherends={"load_in": {"name": "plate", "modulus": 70000, "tension_strength": 100}, "load_out": {"modulus": 70000}})
    rows = {row["value"]: row["adhesives"][0] for row in held_flat(given, "steps.all.length", [{"value": 5}, {"value": 60}])["rows"]}
    assert rows[5]["first"] == "adhesive" and rows[5]["failure_load"] == pytest.approx(175, rel=0.01)
    assert rows[40]["first"] == rows[60]["first"] == "load_in" and rows[60]["failure_load"] == pytest.approx(300, rel=1e-9)
    assert all(row["adhesives"][0]["first"] is None for row in held_flat(lap(), "steps.all.length", [{"value": 5}])["rows"])


# A pulled lap of two parts, one three times as thick, that run on alone for a stated length: its bending counts (amendment 47).
STRONG = {"modulus": 70000, "tension_strength": 300, "compression_strength": 300}


def bent(free=(60, 80), thick=6, **adhesive) -> dict:
    return {"units": "mm-MPa", "adherends": {side: STRONG | ({} if one is None else {"free_length": one}) for side, one in zip(("load_in", "load_out"), free, strict=True)},
            "steps": [{"length": 25, "load_in_thickness": 2, "load_out_thickness": thick}],
            "adhesives": [{"shear_modulus": 1000, "thickness": 0.2, "shear_strength": 30, "plastic_strain": 1} | adhesive], "applied": {"load": 100}}


def loads(found: dict, of: str = "failure_load") -> dict:
    return {row["value"]: row["adhesives"][0][of] for row in found["rows"]}


@pytest.mark.parametrize(("path", "put", "values"), [
    ("adherends.load_out.free_length", lambda v: bent(free=(60, v), peel_strength=60), (20, 80, 200)), ("adhesives.all.peel_strength", lambda v: bent(peel_strength=v), (10, 60)),
    ("steps.all.length", lambda v: bent(thick=2) | {"steps": [{"length": v, "load_in_thickness": 2, "load_out_thickness": 2}]}, (10, 50))])
def test_each_row_of_a_lap_that_bends_is_that_joint_with_its_bending(path, put, values):
    found = compare_joint(put(values[0]), path, [{"value": v} for v in values[1:]])
    assert found["bending"]["loads"] == "bent" and len(found["line"]) == len(found["rows"])
    for row in found["rows"]:
        (alone,), (one,) = joint_report(joint_from_dict(put(row["value"])))["adhesives"], row["adhesives"]
        assert one["failure_load"] == pytest.approx(alone["bent"]["breaks"]["load"], rel=1e-9) and one["first"] == alone["bent"]["breaks"]["first"]
        assert one["elastic_limit_load"] == pytest.approx(alone["bent"]["elastic_limit_load"], rel=1e-9) and one["peak_shear"] == alone["bending"]["at_load"]["peak_shear"]
    assert min(loads(found).values()) < 0.8 * max(loads(found).values())  # the value does change the load


def test_a_value_the_bending_cannot_be_worked_at_has_no_load_and_says_why():
    found = compare_joint(bent(free=(None, None), thick=2), "steps.all.load_out_thickness", [{"value": 4}, {"value": 4.1}])
    assert [row["adhesives"][0]["no_load"] for row in found["rows"]] == [None, None, "free_length"] and found["bending"]["why"] == ["free_length"]
    last = found["rows"][-1]["adhesives"][0]
    assert last["failure_load"] is last["elastic_limit_load"] is last["peak_shear"] is last["elastic"] is None and [p["value"] for p in found["line"]][-1] == 4.1
    ran = found["bending"]["free_length"]["load_out"]
    assert ran["stated"] is False and ran["at_least"] > 40


def test_a_load_whose_peel_is_not_worked_is_not_set_beside_one_that_peels():
    found = compare_joint(bent(free=(None, None), thick=2, shear_modulus=310, peel_strength=5), "adhesives.all.shear_modulus", [{"value": 290}])
    assert [row["adhesives"][0]["no_load"] for row in found["rows"]] == ["soft", None] and loads(found)[290] is None and found["rows"][1]["adhesives"][0]["first"] == "peel"
    assert found["bending"]["peel"] == ["checked"]


def test_joints_only_some_of_which_bend_are_all_held_flat_and_the_bent_loads_stand_beside():
    given = bent(free=(None, None), thick=2)
    given["adherends"] = {side: row | {"thermal_expansion": alpha} for (side, row), alpha in zip(given["adherends"].items(), (1e-5, 2e-5), strict=True)}
    found = compare_joint(given, "temperature.change", [{"value": 0}, {"value": -40}])
    assert found["bending"] | {"free_length": None} == {"loads": "flat", "why": ["temperature"], "peel": None, "free_length": None}
    cold, warm = (row["adhesives"][0] for row in found["rows"])
    assert cold["failure_load"] == warm["failure_load"] == pytest.approx(600) and cold["bent"] is None and warm["bent"]["failure_load"] < 0.5 * 600


@pytest.mark.parametrize(("joint", "path", "words"), [
    (bent(free=(None, None)), "adhesives.all.peel_strength", "how far each runs on"), (bent(free=(None, None)), "adhesives.all.tensile_modulus", "not worked for this joint"),
    (bent(shear_modulus=100, peel_strength=5), "adhesives.all.peel_strength", "too soft")])
def test_a_value_only_the_bending_uses_is_not_compared_where_it_is_not_worked(joint, path, words):
    with pytest.raises(ValueError, match=words):
        compare_joint(joint, path, [{"value": 10}, {"value": 20}])


def test_a_joint_whose_bending_does_not_count_is_compared_as_before():
    found = compare_joint(lap(applied={"load": -300}), "steps.all.length")
    assert found["bending"] is None and len(found["line"]) == LINE_POINTS + 3 and "no_load" not in found["rows"][0]["adhesives"][0]
