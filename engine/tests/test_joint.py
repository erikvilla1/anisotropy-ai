"""A bonded joint stated as a table and worked by hand (ADR-0184), checked against closed forms written here, not the engine's."""

import math

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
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
])
def test_a_joint_that_cannot_be_read_is_refused_in_words(changed, words):
    data = joint(**changed)
    if data.get("applied") is None:
        data.pop("applied", None)
    with pytest.raises(ValueError, match=words):
        joint_from_dict(data)
