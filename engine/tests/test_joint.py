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
    assert answer["reserve"] == {"factor": pytest.approx(limit / load), "percent": pytest.approx((limit / load - 1) * 100),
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
    with pytest.raises(ValueError, match="The width the load acts on is stated with the load"):
        describe_joint({"units": "mm-MPa"}, [said("applied.width", 40, "mm")], whole=True)
