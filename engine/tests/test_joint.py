"""A bonded joint stated as a table and worked by hand (ADR-0184), checked against closed forms written here, not the engine's."""

import json
import math
import re

import pytest

from anisotropy_engine.joint import MissingValues, describe_joint, described_words, joint_from_dict, joint_report, stated_path
from anisotropy_engine.repair import lap_from_dict, lap_report
from anisotropy_engine.units import INCH, LBF, PSI


def joint(**changed) -> dict:
    """A joint of our own: an aluminium strap stepped into a carbon laminate over three steps, in mm-MPa."""
    data = {
        "units": "mm-MPa",
        "adherends": {"load_in": {"name": "carbon laminate", "modulus": 55000}, "load_out": {"name": "aluminium strap", "modulus": 70000}},
        "steps": [{"length": 10, "load_in_thickness": 3.0, "load_out_thickness": 0.5},
                  {"length": 15, "load_in_thickness": 2.0, "load_out_thickness": 1.5},
                  {"length": 20, "load_in_thickness": 1.0, "load_out_thickness": 2.5}],
        "adhesives": [{"name": "film adhesive", "shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}],
        "applied": {"load": 300},
    }
    data.update(changed)
    return data


def test_one_balanced_step_is_volkersens_closed_form():
    # balanced adherends over one step: tau(x) = (P lam / 2) cosh(lam x) / sinh(lam c), x from the middle, lam^2 = G / eta (2 / E t)
    E, t, G, eta, L, P = 70000.0, 2.0, 1000.0, 0.2, 20.0, 200.0
    data = joint(adherends={"load_in": {"modulus": E}, "load_out": {"modulus": E}},
                 steps=[{"length": L, "load_in_thickness": t, "load_out_thickness": t}],
                 adhesives=[{"shear_modulus": G, "thickness": eta}], applied={"load": P}, stations={"divisions": 8})
    answer = joint_report(joint_from_dict(data))["adhesives"][0]
    lam, c = math.sqrt(G / eta * 2 / (E * t)), L / 2
    for station in answer["at_load"]["stations"]:
        x = station["x"] - c
        assert station["shear"] == pytest.approx(P * lam / 2 * math.cosh(lam * x) / math.sinh(lam * c), rel=1e-9)
    assert answer["at_load"]["peak_shear"]["value"] == pytest.approx(P * lam / 2 / math.tanh(lam * c), rel=1e-9)
    assert [b["load_out_force"] for b in answer["at_load"]["boundaries"]] == pytest.approx([0.0, P], abs=1e-9)
    assert answer["elastic_limit_load"] is None and answer["at_limit"] is None  # no shear strength stated


def test_the_forces_balance_and_the_shear_carries_the_force_from_one_adherend_to_the_other():
    report = joint_report(joint_from_dict(joint(stations={"divisions": 20})))
    state = report["adhesives"][0]["at_load"]
    assert report["length"] == pytest.approx(45.0) and report["adherends"] == {"load_in": "carbon laminate", "load_out": "aluminium strap"}
    for boundary in state["boundaries"]:
        assert boundary["load_in_force"] + boundary["load_out_force"] == pytest.approx(300.0, rel=1e-12)
    assert state["boundaries"][0]["load_out_force"] == pytest.approx(0.0, abs=1e-9)
    assert state["boundaries"][-1]["load_in_force"] == pytest.approx(0.0, abs=1e-9)
    assert [b["x"] for b in state["boundaries"]] == pytest.approx([0, 10, 25, 45])
    stations = state["stations"]
    assert len(stations) == 3 * 20 + 1  # both ends of every step and the points that divide each into 20, a shared end listed once
    for k in range(3):  # Simpson's rule over the step: the shear's integral is the load-out adherend's rise in force
        points = [s for s in stations if s["step"] == k + 1 or (s["step"] == k and s["fraction"] == 1.0)]
        h = points[1]["x"] - points[0]["x"]
        area = h / 3 * sum(p["shear"] * (1 if i in (0, len(points) - 1) else 4 if i % 2 else 2) for i, p in enumerate(points))
        rise = state["boundaries"][k + 1]["load_out_force"] - state["boundaries"][k]["load_out_force"]
        assert area == pytest.approx(rise, rel=1e-4)
    peak = state["peak_shear"]
    assert abs(peak["value"]) == pytest.approx(max(abs(s["shear"]) for s in stations), rel=1e-12)
    assert peak["x"] in [s["x"] for s in stations]
    curve = state["curve"]  # the drawing's points: 24 parts of every step whatever stations were asked for, through every station of 1 in 4
    assert len(curve) == 3 * 24 + 1 and curve[0]["x"] == 0 and curve[-1]["x"] == pytest.approx(45.0)
    assert [c["shear"] for c in curve[::24]] == pytest.approx([s["shear"] for s in stations[::20]], rel=1e-12)


def test_a_place_asked_for_is_reported_by_step_or_by_distance_in_any_length_unit_as_volkersens_closed_form():
    # one balanced step, x from the middle: tau = (P lam / 2) cosh(lam x) / sinh(lam c); the load-out force P/2 (1 + sinh(lam x) / sinh(lam c))
    E, t, G, eta, L, P = 70000.0, 2.0, 1000.0, 0.2, 20.0, 200.0
    places = [{"step": 1, "fraction": 0.3}, {"x": 14.0}, {"x": 5.08 / 25.4, "unit": "in"}, {"x": 0}, {"x": L}]
    data = joint(adherends={"load_in": {"modulus": E}, "load_out": {"modulus": E}}, steps=[{"length": L, "load_in_thickness": t, "load_out_thickness": t}],
                 adhesives=[{"shear_modulus": G, "thickness": eta}], applied={"load": P}, stations={"at": places})
    state = joint_report(joint_from_dict(data))["adhesives"][0]["at_load"]
    lam, c = math.sqrt(G / eta * 2 / (E * t)), L / 2
    reported = state["places"]
    assert [p["x"] for p in reported] == pytest.approx([6.0, 14.0, 5.08, 0.0, 20.0])
    assert [(p["step"], p["fraction"]) for p in reported] == pytest.approx([(1, 0.3), (1, 0.7), (1, 0.254), (1, 0.0), (1, 1.0)])
    for place in reported:
        x = place["x"] - c
        assert place["shear"] == pytest.approx(P * lam / 2 * math.cosh(lam * x) / math.sinh(lam * c), rel=1e-9)
        assert place["load_out_force"] == pytest.approx(P / 2 * (1 + math.sinh(lam * x) / math.sinh(lam * c)), rel=1e-9, abs=1e-9)
        assert place["load_in_force"] + place["load_out_force"] == pytest.approx(P, rel=1e-12)
    assert len(state["stations"]) == 2, "the places are reported besides the stations, which stay the steps' ends"


def test_a_place_on_a_boundary_is_the_first_steps_end_and_each_step_passes_its_share_of_the_load():
    report = joint_report(joint_from_dict(joint(stations={"at": [{"x": 10}, {"step": 2, "fraction": 0}, {"step": 3, "fraction": 0.5}]})))
    answer = report["adhesives"][0]
    state = answer["at_load"]
    end, start, middle = state["places"]
    assert (end["step"], end["fraction"], start["step"], start["fraction"]) == (1, 1.0, 2, 0.0)
    boundary = state["boundaries"][1]
    for place in (end, start):  # the shear stress and the forces are continuous across a boundary (ADR-0130)
        assert place["x"] == pytest.approx(10.0)
        assert (place["load_in_force"], place["load_out_force"]) == pytest.approx((boundary["load_in_force"], boundary["load_out_force"]), rel=1e-9)
    assert end["shear"] == pytest.approx(start["shear"], rel=1e-9)
    assert middle["x"] == pytest.approx(35.0)
    loads = state["step_loads"]
    assert [s["step"] for s in loads] == [1, 2, 3] and sum(s["load"] for s in loads) == pytest.approx(300.0, rel=1e-12)
    for k, share in enumerate(loads):
        assert share["load"] == pytest.approx(state["boundaries"][k + 1]["load_out_force"] - state["boundaries"][k]["load_out_force"], rel=1e-12)
    # at the elastic limit the places scale with the load, as everything else does
    factor = answer["elastic_limit_load"] / 300.0
    assert [p["shear"] for p in answer["at_limit"]["places"]] == pytest.approx([p["shear"] * factor for p in state["places"]], rel=1e-12)
    assert [s["load"] for s in answer["at_limit"]["step_loads"]] == pytest.approx([s["load"] * factor for s in loads], rel=1e-12)
    # no places asked for: none reported
    assert joint_report(joint_from_dict(joint()))["adhesives"][0]["at_load"]["places"] == []


def test_each_adhesive_is_answered_at_its_own_elastic_limit_and_one_without_a_load_is_answered_there_only():
    stiff = {"name": "stiff", "shear_modulus": 2000, "thickness": 0.2, "shear_strength": 40}
    soft = {"name": "soft", "shear_modulus": 500, "thickness": 0.2, "shear_strength": 30}
    report = joint_report(joint_from_dict(joint(adhesives=[stiff, soft], stations={"divisions": 5})))
    first, second = report["adhesives"]
    assert (first["name"], second["name"]) == ("stiff", "soft")
    assert abs(first["at_load"]["peak_shear"]["value"]) > abs(second["at_load"]["peak_shear"]["value"])  # a stiffer bond peaks harder
    for answer, strength in ((first, 40.0), (second, 30.0)):
        limit = answer["elastic_limit_load"]
        assert limit == pytest.approx(300.0 * strength / abs(answer["at_load"]["peak_shear"]["value"]), rel=1e-12)
        at = answer["at_limit"]
        assert at["load"] == pytest.approx(limit) and abs(at["peak_shear"]["value"]) == pytest.approx(strength, rel=1e-12)
        assert max(abs(s["shear"]) for s in at["stations"]) <= strength * (1 + 1e-9)
        for under, there in zip(answer["at_load"]["boundaries"], at["boundaries"]):
            assert there["load_in_force"] == pytest.approx(under["load_in_force"] * limit / 300.0, rel=1e-12, abs=1e-9)
    unloaded = joint(adhesives=[stiff, soft])
    del unloaded["applied"]
    alone = joint_report(joint_from_dict(unloaded))["adhesives"]
    assert [a["at_load"] for a in alone] == [None, None]
    assert [a["elastic_limit_load"] for a in alone] == pytest.approx([first["elastic_limit_load"], second["elastic_limit_load"]], rel=1e-12)


def test_the_same_joint_in_inches_and_pounds_gives_the_same_answer():
    metric = joint_report(joint_from_dict(joint(stations={"divisions": 2})))["adhesives"][0]
    mm, mpa, n_mm = 1 / (INCH * 1e3), 1e6 / PSI, 1e3 * INCH / LBF  # one mm in inches, one MPa in psi, one N/mm in lb/in
    us = joint(units="psi",
               adherends={"load_in": {"modulus": 55000 * mpa}, "load_out": {"modulus": 70000 * mpa}},
               steps=[{"length": s["length"] * mm, "load_in_thickness": s["load_in_thickness"] * mm, "load_out_thickness": s["load_out_thickness"] * mm}
                      for s in joint()["steps"]],
               adhesives=[{"shear_modulus": 800 * mpa, "thickness": 0.2 * mm, "shear_strength": 35 * mpa}], applied={"load": 300 * n_mm},
               stations={"divisions": 2})
    report = joint_report(joint_from_dict(us))
    assert report["units"]["force"] == "lb/in" and report["units"]["stress"] == "psi" and report["units"]["length"] == "in"
    imperial = report["adhesives"][0]
    assert imperial["elastic_limit_load"] == pytest.approx(metric["elastic_limit_load"] * n_mm, rel=1e-9)
    assert [s["shear"] for s in imperial["at_load"]["stations"]] == pytest.approx([s["shear"] * mpa for s in metric["at_load"]["stations"]], rel=1e-9)


def test_a_joint_is_the_repairs_own_lap_with_the_load_out_adherend_outside():
    data = joint()
    lap = lap_report(lap_from_dict({
        "units": "mm-MPa", "adhesive": {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35},
        "steps": [{"length": s["length"], "outer_thickness": s["load_out_thickness"], "outer_modulus": 70000,
                   "inner_thickness": s["load_in_thickness"], "inner_modulus": 55000} for s in data["steps"]],
        "applied": {"load": 300}}), "mm-MPa")
    answer = joint_report(joint_from_dict(data))["adhesives"][0]
    assert [b["load_out_force"] for b in answer["at_load"]["boundaries"]] == pytest.approx(lap["boundary_forces"], rel=1e-12, abs=1e-12)
    assert answer["elastic_limit_load"] == pytest.approx(lap["elastic_limit_load"], rel=1e-12)


def test_a_steps_own_modulus_replaces_its_adherends():
    data = joint()
    data["steps"][2] = {**data["steps"][2], "load_in_modulus": 40000}
    changed = joint_report(joint_from_dict(data))["adhesives"][0]["at_load"]["boundaries"]
    same = joint_report(joint_from_dict(joint()))["adhesives"][0]["at_load"]["boundaries"]
    assert changed[2]["load_out_force"] != pytest.approx(same[2]["load_out_force"])


@pytest.mark.parametrize(("changed", "words"), [
    ({"units": "furlongs"}, "units must be one of"),
    ({"adherends": {"load_in": {"modulus": 55000}}}, "The adherends is missing: load_out"),
    ({"adherends": {"load_in": {"modulus": 55000, "colour": "black"}, "load_out": {"modulus": 70000}}}, "does not read: colour"),
    ({"steps": []}, "at least one step"),
    ({"steps": [{"length": 10, "load_in_thickness": 1.0}]}, "Step 1 is missing: load_out_thickness"),
    ({"steps": [{"length": -10, "load_in_thickness": 1.0, "load_out_thickness": 1.0}]}, "Step 1's length must be a positive, finite number, got -10"),
    ({"adhesives": []}, "at least one adhesive"),
    ({"adhesives": [{"shear_modulus": 800}]}, "Adhesive 1 is missing: thickness"),
    ({"applied": {"load": 0}}, "must not be zero"),
    ({"applied": None, "adhesives": [{"shear_modulus": 800, "thickness": 0.2}]}, "State the load, or each adhesive's shear strength"),
    ({"stations": {"divisions": 0}}, "divisions must be a whole number from 1 to 20"),
    ({"stations": {"divisions": 2.5}}, "divisions must be a whole number"),
    ({"bolts": 4}, "The joint has values this calculation does not read: bolts"),
    ({"stations": {"at": [{"x": 46}]}}, r"Place 1, x = 46 mm, is not on the joint: it runs from 0 to 45 mm"),
    ({"stations": {"at": [{"x": 2, "unit": "in"}]}}, r"Place 1, x = 2 in, is not on the joint"),
    ({"stations": {"at": [{"x": 1, "unit": "MPa"}]}}, r"Place 1 is in 'MPa', which is not one of its units"),
    ({"stations": {"at": [{"step": 4, "fraction": 0.5}]}}, "Place 1's step must be a whole number from 1 to 3, got 4"),
    ({"stations": {"at": [{"step": 1, "fraction": 1.5}]}}, "Place 1's fraction must be from 0, the step's start, to 1, its end, got 1.5"),
    ({"stations": {"at": [{"step": 1}]}}, "Place 1 is missing: fraction"),
    ({"stations": {"at": [{"x": 1, "y": 2}]}}, "Place 1 has values this calculation does not read: y"),
    ({"stations": {"at": [5]}}, "Place 1 must be a step and a fraction of it, or a distance x"),
    ({"stations": {"at": [{"x": 1}] * 21}}, "At most 20 places are reported besides the stations, got 21"),
])
def test_a_joint_that_cannot_be_read_is_refused_in_words(changed, words):
    data = joint(**changed)
    if data.get("applied") is None:
        data.pop("applied", None)
    with pytest.raises(ValueError, match=words):
        joint_from_dict(data)


# ----------------------------------------------------------------------------------------------- a joint stated in values (amendment 2)


def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def test_a_whole_joint_stated_in_inches_becomes_the_table_in_its_own_units():
    # a titanium strap into a glass laminate, two steps, stated in inches, ksi and Msi into an mm-MPa page
    entries = [said("adherends.load_in.modulus", 3.5, "Msi"), said("adherends.load_in.name", "glass laminate"),
               said("adherends.load_out.modulus", 15.0, "Msi"), said("steps.count", 2),
               said("steps.all.length", 0.5, "in"),
               said("steps.1.load_in_thickness", 0.1, "in"), said("steps.1.load_out_thickness", 0.05, "in"),
               said("steps.2.load_in_thickness", 0.05, "in"), said("steps.2.load_out_thickness", 0.1, "in"),
               said("adhesives.1.shear_modulus", 58, "ksi"), said("adhesives.1.thickness", 0.008, "in"),
               said("applied.load", 2000, "lb/in")]
    table = describe_joint({"units": "mm-MPa"}, entries, whole=True)
    assert table["units"] == "mm-MPa"
    assert table["adherends"]["load_in"] == {"modulus": pytest.approx(3.5e6 * PSI / 1e6), "name": "glass laminate"}
    assert table["steps"][0] == {"length": 12.7, "load_in_thickness": 2.54, "load_out_thickness": 1.27}
    assert table["steps"][1]["length"] == 12.7
    assert table["adhesives"] == [{"shear_modulus": pytest.approx(58e3 * PSI / 1e6), "thickness": 0.2032}]
    assert table["applied"]["load"] == pytest.approx(2000 * LBF / INCH / 1e3)
    # the same joint in the units it was stated in gives the same answer
    us = describe_joint(None, [said("units", "US"), *entries], whole=True)
    assert us["steps"][0] == {"length": 0.5, "load_in_thickness": 0.1, "load_out_thickness": 0.05}
    peak = lambda t: joint_report(joint_from_dict(t))["adhesives"][0]["at_load"]["peak_shear"]["value"]  # noqa: E731
    assert peak(us) * PSI * 1e3 == pytest.approx(peak(table) * 1e6, rel=1e-9)


def test_a_change_keeps_what_is_not_stated_and_a_change_of_units_converts_what_is_kept():
    held = joint()
    table = describe_joint(held, [said("adhesives.1.thickness", 0.3)])
    assert table["adhesives"][0] == {**held["adhesives"][0], "thickness": 0.3}
    assert table["steps"] == held["steps"] and table["applied"] == held["applied"]
    assert held["adhesives"][0]["thickness"] == 0.2  # the table held is not changed
    inches = describe_joint(held, [said("units", "US")])
    assert inches["steps"][0]["length"] == pytest.approx(10 / 25.4)
    assert inches["adherends"]["load_out"]["modulus"] == pytest.approx(70000e6 / (1e6 * PSI))
    assert inches["applied"]["load"] == pytest.approx(300e3 / (LBF / INCH))
    # a place's distance in the table's own unit is converted with it; one with its own unit, or a step and a fraction, stays as stated
    placed = describe_joint(joint(stations={"at": [{"x": 25.4}, {"x": 5, "unit": "mm"}, {"step": 2, "fraction": 0.5}]}), [said("units", "US")])
    assert placed["stations"]["at"] == [{"x": 1.0}, {"x": 5, "unit": "mm"}, {"step": 2, "fraction": 0.5}]


def test_a_count_cuts_or_adds_rows_and_every_step_takes_a_value_stated_for_all():
    held = joint()
    two = describe_joint(held, [said("steps.count", 2), said("steps.all.length", 12)])
    assert [s["length"] for s in two["steps"]] == [12, 12]
    assert two["steps"][1]["load_out_thickness"] == 1.5
    with pytest.raises(ValueError, match="Step 4 is missing: length, load_in_thickness, load_out_thickness"):
        describe_joint(held, [said("steps.count", 4)])
    four = describe_joint(held, [said("steps.4.length", 5), said("steps.4.load_in_thickness", 0.5), said("steps.4.load_out_thickness", 3)])
    assert len(four["steps"]) == 4 and four["steps"][:3] == held["steps"]


def test_a_step_added_keeps_the_thickness_an_adherend_has_in_every_step():
    """ADR-0238 amendment 3: the skin under a patch that gets a step more; what varies from step to step, or is not said of either adherend, is asked for."""
    skin = joint(steps=[{"length": 15, "load_in_thickness": 2, "load_out_thickness": 0.4}, {"length": 40, "load_in_thickness": 2, "load_out_thickness": 0.8}])
    added = describe_joint(skin, [said("steps.3.length", 40), said("steps.3.load_out_thickness", 1.2)])
    assert added["steps"][:2] == skin["steps"] and added["steps"][2] == {"length": 40, "load_in_thickness": 2, "load_out_thickness": 1.2}
    split = describe_joint(joint(steps=skin["steps"][:1]), [said("steps.count", 2), said("steps.2.length", 9), said("steps.2.load_in_thickness", 1)])
    assert split["steps"][1] == {"length": 9, "load_in_thickness": 1, "load_out_thickness": 0.4}
    own = joint(steps=[skin["steps"][0], {**skin["steps"][1], "load_in_modulus": 40000}])
    for held, stated, missing in ((skin, [said("steps.3.length", 40)], "load_in_thickness, load_out_thickness"), (skin, [said("steps.3.length", 40), said("steps.3.load_in_thickness", 2)], "load_out_thickness"),
                                  (skin, [said("steps.3.load_out_thickness", 1.2)], "length"), (own, [said("steps.3.length", 40), said("steps.3.load_out_thickness", 1.2)], "load_in_thickness")):
        with pytest.raises(ValueError, match=f"Step 3 is missing: {missing}$"):
            describe_joint(held, stated)
    with pytest.raises(ValueError, match="Step 2 is missing: load_in_thickness"):  # a joint of its own keeps nothing of a step it states first
        describe_joint(None, [said("adherends.load_in.modulus", 70000), said("adherends.load_out.modulus", 70000), said("adhesives.1.shear_modulus", 800), said("adhesives.1.thickness", 0.2),
                              said("steps.1.length", 15), said("steps.1.load_in_thickness", 2), said("steps.1.load_out_thickness", 1), said("steps.2.length", 15), said("steps.2.load_out_thickness", 2)], True)


def test_steps_cut_to_one_are_the_joint_with_no_steps_as_long_and_as_thick_as_it_is_in_all():
    held = joint(steps=[{"length": 10, "load_in_thickness": 3, "load_out_thickness": 0.5}, {"length": 12, "load_in_thickness": 2, "load_out_thickness": 1}, {"length": 20, "load_in_thickness": 1, "load_out_thickness": 1.5}])
    assert describe_joint(held, [said("steps.count", 1)])["steps"] == [{"length": 42, "load_in_thickness": 3, "load_out_thickness": 1.5}]
    assert describe_joint(held, [said("steps.count", 1), said("steps.1.length", 30), said("steps.all.load_out_thickness", 2)])["steps"] == [{"length": 30, "load_in_thickness": 3, "load_out_thickness": 2}]
    assert describe_joint(held, [said("steps.count", 2)])["steps"] == held["steps"][:2], "cut to more than one, the first ones are kept"


def test_a_row_stated_whole_replaces_the_row_and_a_value_alone_changes_it():
    held = joint(steps=[{"length": 10, "load_in_thickness": 3.0, "load_out_thickness": 0.5, "load_in_modulus": 40000}])
    whole_row = describe_joint(held, [said("steps.1.length", 8), said("steps.1.load_in_thickness", 2), said("steps.1.load_out_thickness", 1)])
    assert whole_row["steps"] == [{"length": 8, "load_in_thickness": 2, "load_out_thickness": 1}]  # the old step's modulus is gone
    one_value = describe_joint(held, [said("steps.1.length", 8)])
    assert one_value["steps"][0]["load_in_modulus"] == 40000
    renamed = describe_joint(held, [said("adherends.load_out.modulus", 110000)])
    assert renamed["adherends"]["load_out"] == {"modulus": 110000}  # a new adherend: its old name is not kept beside it
    second = describe_joint(held, [said("adhesives.2.shear_modulus", 500), said("adhesives.2.thickness", 0.1), said("adhesives.2.name", "paste")])
    assert [a.get("name") for a in second["adhesives"]] == ["film adhesive", "paste"]


@pytest.mark.parametrize("entries, words", [
    ([], "states at least one value"),
    ([said("steps.1.width", 3)], "path 'steps.1.width' is not one a joint states"),
    ([said("steps.1.length", 3, "lb/in")], "Step 1's length is in 'lb/in', which is not one of its units"),
    ([said("steps.1.length", -3)], "Step 1's length must be a positive, finite number"),
    ([said("applied.load", 5, "MPa")], "The load is in 'MPa'"),
    ([said("adherends.load_in.name", 4)], "is words, with no unit"),
    ([said("steps.count", 0)], "whole number of 1 or more"),
    ([said("adhesives.count", 9)], "at most 8 adhesives"),
    ([said("units", "cgs")], "units must be one of"),
])
def test_a_description_that_cannot_be_read_is_refused_in_words(entries, words):
    with pytest.raises(ValueError, match=re.escape(words) if "'" in words else words):
        describe_joint(joint(), entries)


def test_a_whole_joint_missing_a_value_is_refused_by_name():
    with pytest.raises(ValueError, match="The adherends is missing: load_out"):
        describe_joint(None, [said("adherends.load_in.modulus", 50000), said("steps.1.length", 5), said("steps.1.load_in_thickness", 1),
                              said("steps.1.load_out_thickness", 1), said("adhesives.1.shear_modulus", 500), said("adhesives.1.thickness", 0.1),
                              said("applied.load", 100)], whole=True)


def test_the_paths_a_description_may_state():
    assert stated_path("steps.all.load_out_modulus") == ("steps", "all", "load_out_modulus")
    assert stated_path("adhesives.3.name") == ("adhesives", 3, "name")
    assert stated_path("adherends.load_in.modulus") == ("adherends", "load_in", "modulus")
    assert stated_path("steps.count") == ("steps", None, "count")
    for path in ("steps.0.length", "steps.x.length", "adherends.middle.modulus", "applied", "stations.count", 3):
        assert stated_path(path) is None


def test_a_thickness_in_plies_is_multiplied_out_with_the_adherends_ply_thickness():
    entries = [said("adherends.load_in.ply_thickness", 0.25, "mm"), said("steps.count", 2), said("steps.1.load_in_plies", 4),
               said("steps.2.load_in_plies", 2), said("steps.all.length", 6)]
    table = describe_joint(joint(), entries)
    assert [s["load_in_thickness"] for s in table["steps"]] == [1.0, 0.5]
    assert "ply_thickness" not in json.dumps(table) and "plies" not in json.dumps(table)  # the table keeps the thickness only
    with pytest.raises(ValueError, match="Step 1's load-in plies are counted in plies, so the load-in adherend's ply thickness is stated with them"):
        describe_joint(joint(), [said("steps.1.load_in_plies", 4)])


def test_what_a_description_stated_is_said_in_the_tables_units():
    entries = [said("units", "US"), said("adherends.load_out.modulus", 15.5, "Msi"), said("adherends.load_out.name", "titanium strap"),
               said("adherends.load_in.ply_thickness", 0.01, "in"), said("steps.count", 2), said("steps.1.load_in_plies", 5),
               said("steps.all.length", 12.7, "mm"), said("adhesives.1.thickness", 0.0045), said("applied.load", 3000, "lb/in")]
    table = describe_joint(joint(), entries)
    assert described_words(table, entries) == [
        "in US (in, Msi, ksi, lb/in)", "the load-out adherend: 15.5 Msi, “titanium strap”", "the load-in adherend: plies 0.01 in thick", "2 steps",
        "step 1: load-in 0.05 in (5 plies)", "every step: 12.7 mm (0.5 in) long", "adhesive 1: 0.0045 in thick", "the load 3000 lb/in"]
    # a value typed in another unit than the joint's is shown as typed, with the joint's value beside it, as a repair's line shows it
    entries = [said("applied.load", 3000, "lb/in"), said("adherends.load_out.modulus", 55, "GPa"), said("adherends.load_in.modulus", 70000, "MPa"),
               said("adherends.load_in.ply_thickness", 0.008, "in"), said("steps.count", 2), said("steps.1.load_in_plies", 3)]
    table = describe_joint(joint(), entries)
    assert described_words(table, entries) == [
        "the load 3000 lb/in (525.381 N/mm)", "the load-out adherend: 55 GPa (55000 MPa)", "the load-in adherend: 70000 MPa, plies 0.008 in (0.2032 mm) thick",
        "2 steps", "step 1: load-in 0.6096 mm (3 plies)"]


# ------------------------------------------------------------------------------- a load stated as a total force on a width (amendment 9)

def test_a_total_force_on_a_width_is_divided_out_by_the_engine_and_the_answer_gives_totals_too():
    # an engineer who writes "pulled with 6 kN, 40 mm wide" has stated the load: the engine divides, nobody who reads the sentence does
    entries = [said("applied.force", 6, "kN"), said("applied.width", 40, "mm")]
    table = describe_joint(joint(), entries)
    assert table["applied"] == {"load": 150.0, "width": 40.0}
    assert described_words(table, entries) == ["the load 6 kN on a width of 40 mm (150 N/mm)"]
    report = joint_report(joint_from_dict(table))
    per_width = joint_report(joint_from_dict(joint(applied={"load": 150})))
    assert report["width"] == 40.0 and report["total"] == {"unit": "N", "load": pytest.approx(6000.0)}
    assert report["adhesives"][0]["elastic_limit_load"] == pytest.approx(per_width["adhesives"][0]["elastic_limit_load"], rel=1e-12)
    assert report["adhesives"][0]["elastic_limit_total"] == pytest.approx(40 * report["adhesives"][0]["elastic_limit_load"], rel=1e-12)
    assert per_width["width"] is None and per_width["total"] is None and per_width["adhesives"][0]["elastic_limit_total"] is None
    # a width typed in another unit than the joint's is shown as typed, with what the joint holds beside it
    inch = [said("applied.force", 900, "lb"), said("applied.width", 3, "in")]
    assert described_words(describe_joint(joint(), inch), inch) == ["the load 900 lb on a width of 3 in (52.5381 N/mm on 76.2 mm)"]
    # in inch units the total is in pounds, whatever units the force and the width were typed in
    us = describe_joint(joint(), [said("units", "psi"), said("applied.force", 450, "lb"), said("applied.width", 50.8, "mm")])
    assert us["applied"] == {"load": pytest.approx(225.0), "width": pytest.approx(2.0)}
    in_pounds = joint_report(joint_from_dict(us))
    assert in_pounds["total"] == {"unit": "lb", "load": pytest.approx(450.0)}
    assert in_pounds["adhesives"][0]["elastic_limit_total"] == pytest.approx(2 * in_pounds["adhesives"][0]["elastic_limit_load"], rel=1e-9)


def test_the_limit_is_given_beside_the_load_stated_as_a_factor_a_share_and_a_difference():
    # amendment 10: "what is the reserve over the load?" and "by what factor is the load under the limit?" are answered with numbers
    answer = joint_report(joint_from_dict(joint()))["adhesives"][0]
    limit, load = answer["elastic_limit_load"], answer["at_load"]["load"]
    assert answer["reserve"] == {"factor": pytest.approx(limit / load), "margin": pytest.approx(limit / load - 1), "percent": pytest.approx((limit / load - 1) * 100),
                                 "above": pytest.approx(limit - load)}
    over = joint_report(joint_from_dict(joint(applied={"load": 2 * limit})))["adhesives"][0]["reserve"]
    assert over["factor"] == pytest.approx(0.5) and over["percent"] == pytest.approx(-50) and over["above"] == pytest.approx(-limit)
    unloaded = joint()
    del unloaded["applied"]
    assert joint_report(joint_from_dict(unloaded))["adhesives"][0]["reserve"] is None
    pulled = joint_report(joint_from_dict(joint(applied={"load": -load})))["adhesives"][0]["reserve"]  # a load's sense changes nothing
    assert pulled["factor"] == pytest.approx(limit / load)


def test_each_limit_is_given_beside_the_lowest_of_the_joints_limits():
    # amendment 11: "which adhesive carries more, and by what percentage?" is answered with the engine's number
    paste = {"name": "paste", "shear_modulus": 400, "thickness": 0.3, "shear_strength": 22}
    none = {"name": "no strength", "shear_modulus": 600, "thickness": 0.2}
    two = joint_report(joint_from_dict(joint(adhesives=[joint()["adhesives"][0], paste, none])))["adhesives"]
    limits = [a["elastic_limit_load"] for a in two[:2]]
    low, high = (0, 1) if limits[0] < limits[1] else (1, 0)
    assert two[low]["above_lowest"] == {"factor": pytest.approx(1.0), "percent": pytest.approx(0.0), "above": pytest.approx(0.0)}
    assert two[high]["above_lowest"] == {"factor": pytest.approx(limits[high] / limits[low]),
                                         "percent": pytest.approx((limits[high] / limits[low] - 1) * 100),
                                         "above": pytest.approx(limits[high] - limits[low])}
    assert limits[high] / limits[low] > 1.01, "the two limits differ, so the comparison is not empty"
    assert two[2]["above_lowest"] is None  # no shear strength, no limit to compare
    assert joint_report(joint_from_dict(joint()))["adhesives"][0]["above_lowest"] is None  # one limit: nothing to compare it with
    unloaded = joint(adhesives=[joint()["adhesives"][0], paste])
    del unloaded["applied"]
    assert joint_report(joint_from_dict(unloaded))["adhesives"][high]["above_lowest"]["percent"] == pytest.approx(two[high]["above_lowest"]["percent"])


def test_a_width_is_kept_beside_the_load_and_converted_with_it():
    both = describe_joint(joint(), [said("applied.load", 200, "N/mm"), said("applied.width", 1, "in")])
    assert both["applied"] == {"load": 200.0, "width": 25.4}
    assert described_words(both, [said("applied.load", 200, "N/mm"), said("applied.width", 1, "in")]) == ["the load 200 N/mm on a width of 1 in (25.4 mm)"]
    assert describe_joint(both, [said("units", "US")])["applied"]["width"] == pytest.approx(1.0)
    assert describe_joint(both, [said("applied.width", 30)])["applied"] == {"load": 200.0, "width": 30.0}  # a width alone is the held load's
    assert describe_joint(both, [said("applied.load", 100)])["applied"] == {"load": 100.0}  # a load stated anew, with no width beside it


@pytest.mark.parametrize(("entries", "words"), [
    ([("applied.force", 6, "kN")], "The load is a total force, so the width it acts on is stated with it"),
    ([("applied.force", 6, None), ("applied.width", 40, "mm")], "The total force is stated with its unit: N, kN, lb, kip"),
    ([("applied.force", 6, "N/mm"), ("applied.width", 40, "mm")], "The total force is in 'N/mm', which is not one of its units"),
    ([("applied.force", 6, "kN"), ("applied.width", 0, "mm")], "The width the load acts on must be a positive, finite number"),
    ([("applied.force", 6, "kN"), ("applied.width", 40, "mm"), ("applied.load", 150, None)], "The load is stated once"),
])
def test_a_total_force_that_cannot_be_read_is_refused_in_words(entries, words):
    with pytest.raises(ValueError, match=words):
        describe_joint(joint(), [said(*entry) for entry in entries])


# ----------------------------------------------------------------------------------------------- positions (ADR-0184 amendment 12)

def _by_positions(axis: str | None, ends: dict[int, dict[str, float]]) -> list[dict]:
    """A made-up three-step joint stated whole, its steps by positions."""
    entries = [{"path": "units", "value": "mm-MPa", "unit": None}, {"path": "adherends.load_in.modulus", "value": 60, "unit": "GPa"},
               {"path": "adherends.load_out.modulus", "value": 110, "unit": "GPa"}, {"path": "steps.count", "value": 3, "unit": None},
               {"path": "adhesives.1.shear_modulus", "value": 900, "unit": "MPa"}, {"path": "adhesives.1.thickness", "value": 0.2, "unit": "mm"},
               {"path": "adhesives.1.shear_strength", "value": 30, "unit": "MPa"}, {"path": "applied.load", "value": 150, "unit": "N/mm"}]
    if axis:
        entries.append({"path": "axis.from", "value": axis, "unit": None})
    for n, (thick_in, thick_out) in enumerate([(3.0, 1.0), (2.0, 2.0), (1.0, 3.0)], 1):
        entries += [{"path": f"steps.{n}.load_in_thickness", "value": thick_in, "unit": "mm"}, {"path": f"steps.{n}.load_out_thickness", "value": thick_out, "unit": "mm"}]
        entries += [{"path": f"steps.{n}.{key}", "value": value, "unit": None} for key, value in ends.get(n, {}).items()]
    return entries


def test_a_step_stated_by_half_its_length_is_the_joint_stated_by_the_whole():
    whole = describe_joint(None, [*_one_step(), {"path": "steps.1.length", "value": 18, "unit": "mm"}], whole=True)
    entries = [*_one_step(), {"path": "steps.1.half_length", "value": 0.9, "unit": "cm"}]
    assert describe_joint(None, entries, whole=True) == whole
    assert "step 1: load-in 3 mm, load-out 2 mm, half length 0.9 cm (9 mm), so 18 mm long" in described_words(whole, entries)
    every = describe_joint({**whole, "steps": whole["steps"] * 2}, [{"path": "steps.all.half_length", "value": 5, "unit": None}])
    assert [step["length"] for step in every["steps"]] == [10, 10]
    with pytest.raises(ValueError, match="Step 1 is stated once: by its length, or by half of it"):
        describe_joint(None, [*entries, {"path": "steps.1.length", "value": 18, "unit": "mm"}], whole=True)
    with pytest.raises(ValueError, match="stated once"):
        describe_joint(None, [*entries, {"path": "steps.1.from", "value": 0, "unit": "mm"}, {"path": "steps.1.to", "value": 18, "unit": "mm"}], whole=True)


def test_a_middle_plate_stated_by_half_its_thickness_is_the_joint_stated_by_the_whole():
    # ADR-0238: the plate a sentence writes as 2t, with t given
    rest = [entry for entry in _one_step() if entry["path"] != "steps.1.load_in_thickness"] + [{"path": "steps.1.length", "value": 18, "unit": "mm"}, {"path": "middle", "value": "load_in", "unit": None}]
    whole = describe_joint(None, [*rest, {"path": "steps.1.load_in_thickness", "value": 5, "unit": "mm"}], whole=True)
    halved = [*rest, {"path": "steps.1.load_in_half_thickness", "value": 0.25, "unit": "cm"}]
    assert describe_joint(None, halved, whole=True) == whole
    assert any("load-in twice 0.25 cm (2.5 mm), so 5 mm" in line for line in described_words(whole, halved)), described_words(whole, halved)
    every = describe_joint({**whole, "steps": whole["steps"] * 2}, [{"path": "steps.all.load_out_half_thickness", "value": 2, "unit": None}])
    assert [step["load_out_thickness"] for step in every["steps"]] == [4, 4]
    for again in ({"path": "steps.1.load_in_thickness", "value": 5, "unit": "mm"},):
        for both in ([*halved, again], [again, *halved]):
            with pytest.raises(ValueError, match="Step 1's load-in thickness is stated once: whole, or by half of it"):
                describe_joint(None, both, whole=True)


def _one_step() -> list[dict]:
    """A joint of one step but for its length: made-up values."""
    return [{"path": path, "value": value, "unit": unit} for path, value, unit in (
        ("adherends.load_in.modulus", 70000, "MPa"), ("adherends.load_out.modulus", 110000, "MPa"), ("steps.1.load_in_thickness", 3, "mm"),
        ("steps.1.load_out_thickness", 2, "mm"), ("adhesives.1.shear_modulus", 800, "MPa"), ("adhesives.1.thickness", 0.2, "mm"),
        ("applied.load", 100, "N/mm"))]


def test_steps_stated_by_positions_are_the_joint_stated_by_lengths():
    # Test values only. The steps finish at 7, 16 and 21 mm from the joint's start: 7, 9 and 5 mm long.
    entries = _by_positions(None, {1: {"to": 7}, 2: {"to": 16}, 3: {"to": 21}})
    table = describe_joint(None, entries, whole=True)
    assert [step["length"] for step in table["steps"]] == [7, 9, 5] and "axis" not in table
    assert "step 2: load-in 2 mm, load-out 2 mm, to 16 mm, so 9 mm long" in described_words(table, entries)
    both = describe_joint(None, _by_positions("load_in", {1: {"from": 0, "to": 7}, 2: {"from": 7, "to": 16}, 3: {"from": 16, "to": 21}}), whole=True)
    assert both == table
    report = joint_report(joint_from_dict(table))
    assert report["axis"] == {"from": "load_in", "offset": 0.0}
    state = report["adhesives"][0]["at_load"]
    assert all(place["at"] == pytest.approx(place["x"]) for place in state["stations"] + state["boundaries"]) and state["peak_shear"]["at"] == state["peak_shear"]["x"]


def test_positions_measured_from_the_other_end_give_the_same_joint_and_the_answer_at_those_positions():
    # the same joint dimensioned from the load-out adherend's full-load end: step 1, at the joint's start, is at the largest positions
    entries = _by_positions("load_out", {3: {"from": 0, "to": 5}, 2: {"from": 5, "to": 14}, 1: {"from": 14, "to": 21}})
    table = describe_joint(None, entries, whole=True)
    assert [step["length"] for step in table["steps"]] == [7, 9, 5] and table["axis"] == {"from": "load_out"}
    assert "positions measured from the load-out end" in described_words(table, entries)
    plain = joint_report(joint_from_dict({key: value for key, value in table.items() if key != "axis"}))["adhesives"][0]
    asked = {**table, "stations": {"at": [{"x": 0}, {"x": 5}, {"x": 0.5, "unit": "cm"}, {"x": 21}]}}
    report = joint_report(joint_from_dict(asked))
    own = report["adhesives"][0]
    assert report["axis"] == {"from": "load_out", "offset": 0.0}
    assert own["elastic_limit_load"] == pytest.approx(plain["elastic_limit_load"])  # the joint is the same joint
    assert [(place["at"], place["x"]) for place in own["at_load"]["boundaries"]] == [(21.0, 0.0), (14.0, 7.0), (5.0, 16.0), (0.0, 21.0)]
    places = own["at_load"]["places"]
    assert [(place["at"], place["step"], place["fraction"]) for place in places] == [(0.0, 3, 1.0), (5.0, 2, 1.0), (5.0, 2, 1.0), (21.0, 1, 0.0)]
    assert places[0]["load_out_force"] == pytest.approx(150) and places[3]["load_in_force"] == pytest.approx(150)
    assert own["at_load"]["peak_shear"]["at"] == pytest.approx(21 - own["at_load"]["peak_shear"]["x"])
    with pytest.raises(ValueError, match="is not on the joint: it runs from 0 to 21 mm"):
        joint_from_dict({**table, "stations": {"at": [{"x": 22}]}})
    # in another unit system the axis' offset is converted with every other length
    shifted = describe_joint(None, _by_positions("load_out", {3: {"from": 10, "to": 15}, 2: {"from": 15, "to": 24}, 1: {"from": 24, "to": 31}}), whole=True)
    assert shifted["axis"] == {"from": "load_out", "offset": 10} and [step["length"] for step in shifted["steps"]] == [7, 9, 5]
    assert describe_joint(shifted, [{"path": "units", "value": "US", "unit": None}])["axis"]["offset"] == pytest.approx(10 / 25.4)
    # a joint stated anew is measured its own way
    assert "axis" not in describe_joint(shifted, _by_positions(None, {1: {"to": 7}, 2: {"to": 16}, 3: {"to": 21}}), whole=True)


@pytest.mark.parametrize("ends, words", [
    ({1: {"from": 0, "to": 7}, 2: {"from": 8, "to": 16}, 3: {"from": 16, "to": 21}}, "Step 2 starts at 8 mm, where step 1 ends at 7 mm: the steps follow one another"),
    ({1: {"to": 7}, 2: {"to": 7}, 3: {"to": 21}}, "Step 2 runs from 7 mm to 7 mm"),
    ({1: {"to": 7}, 3: {"to": 21}}, "state where step 3 starts"),
    ({1: {"from": 0}, 2: {"from": 7}, 3: {"from": 16}}, "Step 3 is stated by where it starts alone: state where it ends"),
])
def test_positions_that_do_not_state_the_steps_are_refused_in_words(ends, words):
    entries = _by_positions(None, ends) + ([{"path": "steps.2.length", "value": 9, "unit": "mm"}] if 2 not in ends else [])
    with pytest.raises(ValueError, match=words):
        describe_joint(None, entries, whole=True)


def test_a_step_is_stated_by_its_length_or_by_positions_not_both_and_the_axis_end_is_one_of_two():
    entries = _by_positions(None, {1: {"to": 7}, 2: {"to": 16}, 3: {"to": 21}})
    with pytest.raises(ValueError, match="Step 2 is stated once"):
        describe_joint(None, entries + [{"path": "steps.2.length", "value": 9, "unit": "mm"}], whole=True)
    with pytest.raises(ValueError, match="one of load_in, load_out"):
        describe_joint(None, entries + [{"path": "axis.from", "value": "the left", "unit": None}], whole=True)
    with pytest.raises(ValueError, match="for each step by its number"):
        describe_joint(None, entries + [{"path": "steps.all.to", "value": 7, "unit": "mm"}], whole=True)
    assert stated_path("steps.2.from") == ("steps", 2, "from") and stated_path("axis.from") == ("axis", None, "from")


def _patch(*more: dict) -> list[dict]:
    """A patch on a uniform sheet, stated by the plies each of its four steps takes."""
    entry = lambda path, value, unit=None: {"path": path, "value": value, "unit": unit}  # noqa: E731
    return [entry("units", "psi"), entry("adherends.load_in.modulus", 9.0, "Msi"), entry("adherends.load_out.modulus", 6.0, "Msi"),
            entry("adherends.load_out.ply_thickness", 0.01, "in"), entry("adherends.load_out.plies_per_step", 3), entry("steps.count", 4),
            entry("steps.all.length", 0.5, "in"), entry("steps.all.load_in_thickness", 0.1, "in"), entry("adhesives.1.shear_modulus", 90.0, "ksi"),
            entry("adhesives.1.thickness", 0.006, "in"), entry("applied.load", 700.0, "lb/in"), *more]


def test_an_adherend_stated_by_its_plies_in_each_step_is_counted_from_its_own_tip():
    """ADR-0184 amendment 27: the patch is thinnest at the joint's start, where its tip is; an adherend the load comes in through at the far end."""
    entries = _patch({"path": "adherends.load_out.plies", "value": 12, "unit": None})
    table = describe_joint(None, entries, whole=True)
    assert [row["load_out_thickness"] for row in table["steps"]] == pytest.approx([0.03, 0.06, 0.09, 0.12])
    assert [row["load_in_thickness"] for row in table["steps"]] == [0.1] * 4
    assert "3 plies more in each step from its tip, 12 in all, so 0.03, 0.06, 0.09, 0.12 in thick in steps 1 to 4" in "; ".join(described_words(table, entries))
    turned = [{**e, "path": e["path"].replace("load_out", "x").replace("load_in", "load_out").replace("x", "load_in") if "load_" in e["path"] else e["path"]} for e in entries]
    assert [row["load_in_thickness"] for row in describe_joint(None, turned, whole=True)["steps"]] == pytest.approx([0.12, 0.09, 0.06, 0.03])


def test_plies_in_each_step_that_do_not_fit_what_else_is_stated_are_refused():
    none = lambda path, value: {"path": path, "value": value, "unit": None}  # noqa: E731
    for wrong, words in ((_patch(none("adherends.load_out.plies", 10)), "4 steps of 3 plies each are 12 plies, and the load-out adherend is stated with 10"),
                         (_patch(none("steps.2.load_out_plies", 6)), "thickness is stated once"),
                         ([e for e in _patch() if "ply_thickness" not in e["path"]], "its ply thickness is stated with them"),
                         ([e for e in _patch(none("adherends.load_out.plies", 12)) if "per_step" not in e["path"]], "state how many each step takes")):
        with pytest.raises(ValueError, match=words):
            describe_joint(None, wrong, whole=True)


def test_each_step_says_its_average_shear_and_the_length_the_bond_hands_load_across_over():
    """One lap has a closed form: the average is the load over the length, and lambda^2 = G/eta (1/S_in + 1/S_out), so the peak is the
    average times (lambda L / 2) / tanh(lambda L / 2) between equal adherends (Volkersen)."""
    lap = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000}, "load_out": {"modulus": 70000}},
           "steps": [{"length": 40, "load_in_thickness": 3, "load_out_thickness": 3}],
           "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], "applied": {"load": 300}}
    state = joint_report(joint_from_dict(lap))["adhesives"][0]["at_load"]
    step = state["step_loads"][0]
    rate = math.sqrt(800 / 0.2 * 2 / (70000 * 3))
    assert step["average_shear"] == pytest.approx(300 / 40, rel=1e-12)
    assert step["transfer_length"] == pytest.approx(1 / rate, rel=1e-12)
    half = 40 / step["transfer_length"] / 2
    assert state["peak_shear"]["value"] == pytest.approx(step["average_shear"] * half / math.tanh(half), rel=1e-9)
    # what the strap has taken by a place along the bond, P/2 (1 + sinh(lambda (x - L/2)) / sinh(lambda L/2)), at every point of the curve
    for point in state["curve"]:
        taken = 150 * (1 + math.sinh((point["x"] - 20) / step["transfer_length"]) / math.sinh(half))
        assert point["load_out_force"] == pytest.approx(taken, abs=1e-7) and point["load_in_force"] == pytest.approx(300 - taken, abs=1e-7)
    # the same joint in inches says the same length and the same stress
    inch, psi = 25.4, 0.006894757293168361
    us = {"units": "psi", "adherends": {"load_in": {"modulus": 70000 / psi}, "load_out": {"modulus": 70000 / psi}},
          "steps": [{"length": 40 / inch, "load_in_thickness": 3 / inch, "load_out_thickness": 3 / inch}],
          "adhesives": [{"shear_modulus": 800 / psi, "thickness": 0.2 / inch}], "applied": {"load": 300 / psi / inch}}
    other = joint_report(joint_from_dict(us))["adhesives"][0]["at_load"]["step_loads"][0]
    assert other["transfer_length"] * inch == pytest.approx(step["transfer_length"], rel=1e-6)
    assert other["average_shear"] * psi == pytest.approx(step["average_shear"], rel=1e-6)


def test_the_average_stands_beside_the_largest_shear_stress():
    report = joint_report(joint_from_dict(joint()))["adhesives"][0]["at_load"]
    length = sum(step["length"] for step in joint()["steps"])
    assert report["average"]["shear"] == pytest.approx(abs(report["load"]) / length)
    assert report["average"]["times"] == pytest.approx(abs(report["peak_shear"]["value"]) / report["average"]["shear"])


def test_a_long_bond_is_one_that_a_longer_one_does_not_change():
    entries = [{"path": path, "value": value, "unit": unit} for path, value, unit in (
        ("units", "mm-MPa", None), ("adherends.load_in.modulus", 40, "GPa"), ("adherends.load_out.modulus", 90, "GPa"), ("steps.1.load_in_thickness", 4, "mm"), ("steps.1.load_out_thickness", 2, "mm"),
        ("steps.1.length", "long", None), ("adhesives.1.shear_modulus", 900, "MPa"), ("adhesives.1.thickness", 0.3, "mm"), ("adhesives.1.shear_strength", 30, "MPa"), ("adhesives.1.plastic_strain", 0.3, None))]
    table = describe_joint({}, entries, True)
    twice = {**table, "steps": [{**table["steps"][0], "length": 2 * table["steps"][0]["length"]}]}
    one, two = (joint_report(joint_from_dict(each))["adhesives"][0] for each in (table, twice))
    assert one["elastic_limit_load"] == pytest.approx(two["elastic_limit_load"], rel=1e-5) and one["failure_load"] == pytest.approx(two["failure_load"], rel=1e-5)
    assert any("long, worked at" in line for line in described_words(table, entries))
    with pytest.raises(MissingValues) as lacks:  # nothing is worked for a bond whose other values are not there
        describe_joint({}, [entry for entry in entries if entry["path"] != "adhesives.1.thickness"], True)
    assert lacks.value.missing == ["the adhesive's thickness"] or len(lacks.value.missing) == 1


# ---------------------------------------------------- each adherend's own stress and stiffness, and a width with no load (ADR-0184 amendment 47)

def test_each_adherends_average_stress_is_its_load_over_its_thickness():
    stepped = joint_report(joint_from_dict(joint()))["adhesives"][0]["at_load"]
    boundaries, steps = stepped["boundaries"], joint()["steps"]
    for side in ("load_in", "load_out"):  # between a lap's step ends each adherend's load only falls or only grows, so the largest is at a step's end, in the step
        most = max(boundaries[k + end][f"{side}_force"] / step[f"{side}_thickness"] for k, step in enumerate(steps) for end in (0, 1))
        assert stepped["adherend_stress"][side]["value"] == pytest.approx(most)
    # past the bond each carries the whole load on its full thickness
    assert (stepped["adherend_stress"]["load_in"]["full"], stepped["adherend_stress"]["load_out"]["full"]) == (pytest.approx(300 / 3), pytest.approx(300 / 2.5))
    # a double lap: the middle plate at the whole load over its thickness, each outer strap at half the load over its own
    double = joint_report(joint_from_dict(joint(middle="load_in", steps=[{"length": 40, "load_in_thickness": 5.0, "load_out_thickness": 2.0}])))
    own = double["adhesives"][0]["at_load"]["adherend_stress"]
    assert (own["load_in"]["value"], own["load_out"]["value"]) == (pytest.approx(300 / 5), pytest.approx(300 / 2 / 2))
    assert (own["load_in"]["x"], own["load_out"]["x"]) == (0.0, 40.0)


def test_a_long_doublers_stress_is_its_share_by_stiffness():
    report = joint_report(joint_from_dict(joint(doubler="load_out", steps=[{"length": 400, "load_in_thickness": 3.0, "load_out_thickness": 1.0}])))
    own, share = report["adhesives"][0]["at_load"]["adherend_stress"], 70000 * 1 / (70000 * 1 + 55000 * 3)
    assert own["load_out"]["value"] == pytest.approx(300 * share / 1.0, rel=1e-6) and own["load_in"]["value"] == pytest.approx(300 / 3)
    assert type(own["load_out"]["value"]) is float and "full" not in own["load_out"] and own["load_in"]["full"] == pytest.approx(300 / 3)


def test_the_adherends_stiffness_and_its_ratio():
    assert joint_report(joint_from_dict(joint()))["stiffness"] == {"load_in": pytest.approx(55000 * 3), "load_out": pytest.approx(70000 * 2.5), "ratio": pytest.approx(70000 * 2.5 / (55000 * 3))}
    both = joint_report(joint_from_dict(joint(middle="load_in", steps=[{"length": 40, "load_in_thickness": 5.0, "load_out_thickness": 2.0}])))["stiffness"]
    assert (both["load_in"], both["load_out"]) == (pytest.approx(55000 * 5), pytest.approx(70000 * 2 * 2))
    assert both["ratio"] == pytest.approx(2 * 2.0 * 70000 / (55000 * 5))  # both straps together over the plate


def test_a_width_with_no_load_gives_each_load_found_as_a_total_on_it():
    table = joint()
    del table["applied"]
    free = joint_report(joint_from_dict(table))["adhesives"][0]
    entries = [said("applied.width", 80, "mm")]
    wide = describe_joint(table, entries)
    assert wide["applied"] == {"width": 80.0} and "a width of 80 mm, for each load as a total on it" in described_words(wide, entries)
    report = joint_report(joint_from_dict(wide))
    assert report["adhesives"][0]["at_load"] is None and report["total"] == {"unit": "N", "load": None}
    assert report["adhesives"][0]["elastic_limit_load"] == pytest.approx(free["elastic_limit_load"])
    assert report["adhesives"][0]["elastic_limit_total"] == pytest.approx(80 * free["elastic_limit_load"])


def test_a_thickness_in_mils_is_thousandths_of_an_inch():
    table = describe_joint(joint(units="US"), [said("adhesives.1.thickness", 6, "mil")])
    assert table["adhesives"][0]["thickness"] == pytest.approx(0.006)


def test_the_largest_stress_inside_a_step_where_the_load_turns_back_is_found_as_the_lap_itself_finds_it():
    # a strap thick in its middle step draws more load there than its thin end can keep, and hands some back
    steps = [{"length": 60, "load_in_thickness": 3.0, "load_out_thickness": 1.0}, {"length": 80, "load_in_thickness": 1.0, "load_out_thickness": 6.0},
             {"length": 60, "load_in_thickness": 3.0, "load_out_thickness": 1.5}]
    data = joint(steps=steps)
    lap = lap_from_dict({"units": "mm-MPa", "adhesive": {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35},
                         "steps": [{"length": s["length"], "outer_thickness": s["load_out_thickness"], "outer_modulus": 70000,
                                    "inner_thickness": s["load_in_thickness"], "inner_modulus": 55000} for s in steps], "applied": {"load": 300}})
    rows, own = abs(lap.adherend_stresses()) / 1e6, joint_report(joint_from_dict(data))["adhesives"][0]["at_load"]["adherend_stress"]
    assert (own["load_out"]["value"], own["load_in"]["value"]) == (pytest.approx(rows[:, 0].max(), rel=1e-3), pytest.approx(rows[:, 1].max(), rel=1e-3))
