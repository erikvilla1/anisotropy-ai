"""A bonded joint stated as a table and worked by hand (ADR-0184), checked against closed forms written here, not the engine's."""

import json
import math
import re

import pytest

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report, stated_path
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


# ----------------------------------------------------------------------------------------------- the adherends' plies (amendment 6)

# A typed ply of our own, so the check below is worked from values written here: E1, E2, G12 in MPa, nu12, and its strengths.
PLY = {"E1": 140000, "E2": 9000, "G12": 4500, "nu12": 0.3, "ply_thickness": 0.25, "F1t": 2000, "F1c": 1200, "F2t": 50, "F2c": 200, "F6": 80}


def plied(**changed) -> dict:
    """The joint above with its carbon adherend stated by its plies: 12, 8 and 4 plies over the three steps, the plies dropped
    from the top."""
    whole = [0, 45, -45, 90, 0, 0, 0, 0, 90, -45, 45, 0]
    data = joint(adherends={"load_in": {"name": "carbon laminate", **PLY, "layup": whole}, "load_out": {"name": "aluminium strap", "modulus": 70000}},
                 steps=[{"length": 10, "load_in_thickness": 3.0, "load_out_thickness": 0.5},
                        {"length": 15, "load_in_thickness": 2.0, "load_out_thickness": 1.5, "load_in_layup": whole[:8]},
                        {"length": 20, "load_in_thickness": 1.0, "load_out_thickness": 2.5, "load_in_layup": whole[:4]}])
    data.update(changed)
    return data


def _flat_ply_stresses(angles: list[float], force_n_per_mm: float) -> list[list[float]]:
    """Classical laminate theory written here, not the engine's: each ply's [s1, s2, t12] in MPa under N_x, held flat."""
    E1, E2, G12, nu12, t = PLY["E1"], PLY["E2"], PLY["G12"], PLY["nu12"], PLY["ply_thickness"]
    nu21 = nu12 * E2 / E1
    d = 1 - nu12 * nu21
    Q11, Q22, Q12, Q66 = E1 / d, E2 / d, nu12 * E2 / d, G12

    def qbar(theta):
        c, s = math.cos(math.radians(theta)), math.sin(math.radians(theta))
        return [[Q11 * c**4 + 2 * (Q12 + 2 * Q66) * s**2 * c**2 + Q22 * s**4, (Q11 + Q22 - 4 * Q66) * s**2 * c**2 + Q12 * (s**4 + c**4),
                 (Q11 - Q12 - 2 * Q66) * s * c**3 + (Q12 - Q22 + 2 * Q66) * s**3 * c],
                [(Q11 + Q22 - 4 * Q66) * s**2 * c**2 + Q12 * (s**4 + c**4), Q11 * s**4 + 2 * (Q12 + 2 * Q66) * s**2 * c**2 + Q22 * c**4,
                 (Q11 - Q12 - 2 * Q66) * s**3 * c + (Q12 - Q22 + 2 * Q66) * s * c**3],
                [(Q11 - Q12 - 2 * Q66) * s * c**3 + (Q12 - Q22 + 2 * Q66) * s**3 * c, (Q11 - Q12 - 2 * Q66) * s**3 * c + (Q12 - Q22 + 2 * Q66) * s * c**3,
                 (Q11 + Q22 - 2 * Q12 - 2 * Q66) * s**2 * c**2 + Q66 * (s**4 + c**4)]]

    A = [[sum(qbar(a)[i][j] * t for a in angles) for j in range(3)] for i in range(3)]
    # solve A e = [N, 0, 0] by Cramer's rule
    def det(m):
        return (m[0][0] * (m[1][1] * m[2][2] - m[1][2] * m[2][1]) - m[0][1] * (m[1][0] * m[2][2] - m[1][2] * m[2][0])
                + m[0][2] * (m[1][0] * m[2][1] - m[1][1] * m[2][0]))
    D = det(A)
    rhs = [force_n_per_mm, 0, 0]
    e = [det([[rhs[r] if c == k else A[r][c] for c in range(3)] for r in range(3)]) / D for k in range(3)]
    out = []
    for a in angles:
        q = qbar(a)
        sx, sy, txy = (sum(q[i][j] * e[j] for j in range(3)) for i in range(3))
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        out.append([sx * c * c + sy * s * s + 2 * txy * s * c, sx * s * s + sy * c * c - 2 * txy * s * c, (sy - sx) * s * c + txy * (c * c - s * s)])
    return out


def test_each_steps_plies_are_checked_and_the_first_ply_to_fail_is_named_with_its_load():
    report = joint_report(joint_from_dict(plied()))
    check = report["adhesives"][0]["plies"]
    assert check["criterion"] == "max_stress" and check["under"] == "load"
    shown = {row["step"]: row for row in check["steps"]}
    assert set(shown) == {1, 2, 3} and all(row["adherend"] == "load_in" for row in check["steps"])
    state = report["adhesives"][0]["at_load"]
    for row in check["steps"]:
        # the adherend's force at the end the check names, from the boundaries the joint reports
        boundary = state["boundaries"][row["step"] - 1 if row["end"] == "start" else row["step"]] if row["end"] == "start" or row["step"] < 3 else None
        if boundary is not None:
            assert row["force"] == pytest.approx(boundary["load_in_force"], rel=1e-9)
        angles = plied()["steps"][row["step"] - 1].get("load_in_layup", plied()["adherends"]["load_in"]["layup"])
        stresses = _flat_ply_stresses(angles, row["force"])
        assert row["stress"] == pytest.approx(stresses[row["ply"] - 1], rel=1e-6, abs=1e-9)
        # maximum stress, worked here over every ply: the smallest of strength / stress
        def ratio(s):
            s1, s2, t12 = s
            return min(PLY["F1t"] / s1 if s1 > 0 else PLY["F1c"] / -s1 if s1 < 0 else math.inf,
                       PLY["F2t"] / s2 if s2 > 0 else PLY["F2c"] / -s2 if s2 < 0 else math.inf, PLY["F6"] / abs(t12) if t12 else math.inf)
        assert row["strength_ratio"] == pytest.approx(min(ratio(s) for s in stresses), rel=1e-9)
        assert row["load"] == pytest.approx(row["strength_ratio"] * 300, rel=1e-12)
    first = check["first"]
    assert first["strength_ratio"] == min(row["strength_ratio"] for row in check["steps"])
    assert first["name"] == "carbon laminate" and first["material"] == "the typed ply"


def test_with_no_load_the_check_gives_the_load_the_first_ply_fails_at():
    data = plied()
    data.pop("applied")
    check = joint_report(joint_from_dict(data))["adhesives"][0]["plies"]
    loaded = joint_report(joint_from_dict(plied()))["adhesives"][0]["plies"]
    assert check["under"] == "unit"
    assert check["first"]["load"] == pytest.approx(loaded["first"]["load"], rel=1e-9)


def test_an_adherend_of_plies_needs_no_modulus_and_takes_each_steps_from_its_plies():
    data = plied()
    del data["adherends"]["load_in"]["name"]
    report = joint_report(joint_from_dict(data))
    assert report["adhesives"][0]["plies"]["first"]["name"] is None
    # a quasi-isotropic modulus is worked out, not stated: the lap moves when the modulus does
    stated = plied()
    stated["adherends"]["load_in"]["modulus"] = 55000
    assert joint_report(joint_from_dict(stated))["adhesives"][0]["at_load"]["peak_shear"]["value"] != pytest.approx(
        report["adhesives"][0]["at_load"]["peak_shear"]["value"], rel=1e-6)


def test_tsai_wu_is_checked_with_its_f12_and_refused_without():
    data = plied(check={"criterion": "tsai_wu", "f12_star": -0.5})
    assert joint_report(joint_from_dict(data))["adhesives"][0]["plies"]["criterion"] == "tsai_wu"
    with pytest.raises(ValueError, match="Tsai-Wu needs an explicit f12_star"):
        joint_from_dict(plied(check={"criterion": "tsai_wu"}))


@pytest.mark.parametrize(("change", "words"), [
    (lambda d: d["adherends"]["load_in"].pop("E1"), "The load-in adherend's ply material is missing: E1"),
    (lambda d: d["adherends"]["load_in"].pop("layup"), "states a ply material: state its layup too"),
    (lambda d: d["steps"][1].pop("load_in_layup"), r"Step 2's load-in thickness, 2 mm, is not its 12 plies' 3 mm: state the plies the step holds"),
    (lambda d: d["adherends"]["load_in"].pop("F6"), "gives some strengths: give all of F1t, F1c, F2t, F2c, F6 or none"),
    (lambda d: d["steps"][0].update(load_out_layup=[0]), "Step 1 states its load-out layup: state the load-out adherend's ply material and layup too"),
    (lambda d: d.update(check={"criterion": "hashin"}), "The check's criterion must be one of"),
    (lambda d: d["adherends"]["load_in"].update(layup=[0, 100]), "angles are from -90 to 90 degrees"),
])
def test_an_adherend_of_plies_that_cannot_be_read_is_refused_in_words(change, words):
    data = plied()
    change(data)
    with pytest.raises(ValueError, match=words):
        joint_from_dict(data)


def test_a_joint_of_moduli_has_no_ply_check_and_a_check_without_plies_is_refused():
    assert joint_report(joint_from_dict(joint()))["adhesives"][0]["plies"] is None
    with pytest.raises(ValueError, match="The check needs an adherend of plies"):
        joint_from_dict(joint(check={"criterion": "max_stress"}))


def test_a_library_ply_brings_its_strengths_and_its_thickness():
    data = plied()
    t = 0.183
    data["adherends"]["load_in"] = {"library": "im7-8552", "layup": [0, 45, -45, 90, 90, -45, 45, 0]}
    data["steps"] = [{"length": 10, "load_in_thickness": 8 * t, "load_out_thickness": 2}]
    first = joint_report(joint_from_dict(data))["adhesives"][0]["plies"]["first"]
    assert first["material"] == "IM7 / 8552" and first["angle"] == 90
