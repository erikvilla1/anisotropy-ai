"""What makes a bonded joint stronger, and a bonded patch or overlap chosen by working each one (ADR-0238 amendment 4), held against closed forms written here."""

import math

import pytest

from anisotropy_engine.joint import MissingValues, joint_from_dict, joint_report
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_design import NEAR, STIFFEST, design_joint, improve_joint

LAP = {"units": "mm-MPa", "adherends": {"load_in": {"name": "steel plate", "modulus": 200000}, "load_out": {"modulus": 70000}}, "steps": [{"length": 30, "load_in_thickness": 2, "load_out_thickness": 3}],
       "adhesives": [{"shear_modulus": 900, "thickness": 0.2, "shear_strength": 32}], "applied": {"load": 100}}


def state(path: str, value, unit=None) -> dict:
    return {"path": path, "value": value, "unit": unit}


def limit(length: float, inner: float, outer: float, G: float, eta: float, strength: float) -> float:
    """The load that brings a plain lap's largest shear stress to the strength, by Volkersen's two ends; `inner` and `outer` the adherends' E t."""
    lam = math.sqrt(G / eta * (1 / inner + 1 / outer))
    even, odd, u = outer / (inner + outer) - 0.5, 0.5, lam * length / 2
    return strength / (lam * max(even * math.tanh(u) + odd / math.tanh(u), -even * math.tanh(u) + odd / math.tanh(u)))


def test_each_input_is_tried_by_itself_and_ranked_by_what_it_brings():
    found = improve_joint(LAP)
    now = limit(30, 200000 * 2, 70000 * 3, 900, 0.2, 32)
    assert (found["goal"], found["unit"]) == ("limit", "N/mm") and found["present"] == pytest.approx(now, rel=1e-9)
    rows = {row["path"]: row for row in found["rows"]}
    values = {path: [option["result"] for option in row["options"]] for path, row in rows.items()}
    assert values["adhesives.1.thickness"] == pytest.approx([limit(30, 4e5, 2.1e5, 900, eta, 32) for eta in (0.133, 0.3)], rel=1e-9)
    assert values["steps.1.length"] == pytest.approx([limit(length, 4e5, 2.1e5, 900, 0.2, 32) for length in (20, 45)], rel=1e-9)
    assert values["load_out.thickness"] == pytest.approx([limit(30, 4e5, 70000 * t, 900, 0.2, 32) for t in (2, 4.5)], rel=1e-9)
    assert values["load_in.modulus"] == pytest.approx([limit(30, e * 2, 2.1e5, 900, 0.2, 32) for e in (133000, 300000)], rel=1e-9)
    assert rows["load_in.modulus"]["name"] == "modulus of steel plate" and rows["steps.1.length"]["matters"] == "little"
    # two and three equal steps, each adherend tapered evenly to its tip, are whole joints of their own
    two = {**LAP, "steps": [{"length": 15, "load_in_thickness": 2, "load_out_thickness": 1.5}, {"length": 15, "load_in_thickness": 1, "load_out_thickness": 3}]}
    assert values["steps.count"][0] == pytest.approx(joint_report(joint_from_dict(two))["adhesives"][0]["elastic_limit_load"], rel=1e-9)
    gains = [row["gain"] for row in found["rows"]]
    assert gains == sorted(gains, reverse=True) and found["rows"][0]["best"]["result"] > found["present"]


def test_the_load_is_what_fails_first_and_the_peak_is_lowered_by_the_same_inputs():
    weak = {**LAP, "adherends": {"load_in": {"modulus": 200000, "tension_strength": 60}, "load_out": {"modulus": 70000, "tension_strength": 300}}, "adhesives": [{"shear_modulus": 900, "thickness": 0.2, "shear_strength": 32, "plastic_strain": 0.4}]}
    found = improve_joint(weak)
    assert found["goal"] == "failure" and found["present"] == pytest.approx(120) and found["first"] == "the part the load comes in through breaking"
    rows = {row["path"]: row for row in found["rows"]}
    assert rows["load_in.thickness"]["options"][1]["result"] == pytest.approx(180) and rows["adhesives.1.thickness"]["matters"] == "little"
    peak = improve_joint(LAP, "peak")
    at = {row["path"]: [option["result"] for option in row["options"]] for row in peak["rows"]}
    assert peak["present"] == pytest.approx(100 * 32 / limit(30, 4e5, 2.1e5, 900, 0.2, 32)) and at["adhesives.1.thickness"][1] == pytest.approx(100 * 32 / limit(30, 4e5, 2.1e5, 900, 0.3, 32))
    assert "adhesives.1.shear_strength" not in at
    with pytest.raises(MissingValues, match="needs a load"):
        improve_joint({key: value for key, value in LAP.items() if key != "applied"}, "peak")


def test_a_joint_of_several_steps_has_every_thickness_of_a_part_tried_together():
    stepped = {**LAP, "steps": [{"length": 15, "load_in_thickness": 2, "load_out_thickness": 1.5}, {"length": 15, "load_in_thickness": 1, "load_out_thickness": 3}]}
    row = next(row for row in improve_joint(stepped)["rows"] if row["path"] == "load_out.thickness")
    assert row["unit"] == "times" and [option["value"] for option in row["options"]] == [0.667, 1.5]
    thicker = {**stepped, "steps": [step | {"load_out_thickness": step["load_out_thickness"] * 1.5} for step in stepped["steps"]]}
    assert row["options"][1]["result"] == pytest.approx(joint_report(joint_from_dict(thicker))["adhesives"][0]["elastic_limit_load"], rel=1e-9)


PANEL = [state("adherends.load_in.modulus", 60, "GPa"), state("adherends.load_in.tension_strength", 500, "MPa"), state("steps.all.load_in_thickness", 2.4, "mm"), state("adherends.load_out.ply_thickness", 0.25, "mm"),
         state("adhesives.1.thickness", 0.2, "mm"), state("adhesives.1.shear_modulus", 800, "MPa"), state("adhesives.1.shear_strength", 35, "MPa")]
GLASS = [{"name": "all 0", "stated": [state("adherends.load_out.modulus", 24, "GPa"), state("adherends.load_out.tension_strength", 380, "MPa")]},
         {"name": "half at 45", "stated": [state("adherends.load_out.modulus", 19, "GPa"), state("adherends.load_out.tension_strength", 260, "MPa")]}]
RULES = [state("design.damage", 40, "mm"), state("design.ledge_thicknesses", 15), state("design.drop", 8, "mm"), state("design.longest", 0.3, "m")]


def test_a_patch_keeps_its_rules_and_is_the_least_material_near_the_strongest():
    found = design_joint(None, PANEL, GLASS, RULES)
    chosen, steps = found["chosen"], found["table"]["steps"]
    assert chosen["name"] == "all 0" and len(steps) == chosen["plies"] == 11
    assert [step["load_out_thickness"] for step in steps] == pytest.approx([0.25 * (k + 1) for k in range(11)]) and all(step["load_in_thickness"] == 2.4 for step in steps)
    assert steps[-1]["length"] >= 15 * 2.4 - 1e-9 and all(step["length"] > 8 for step in steps[:-1])
    assert chosen["long"] == pytest.approx(40 + 2 * sum(step["length"] for step in steps)) and chosen["long"] <= 300
    # the load is the whole joint's own, worked on its table, and no other choice within the rules is much stronger
    assert chosen["load"] == pytest.approx(joint_report(joint_from_dict(found["table"]))["adhesives"][0]["elastic_limit_load"]) and chosen["load"] >= found["most"] * (1 - NEAR)
    assert found["stiffness"] == pytest.approx(24 * 2.75 / (60 * 2.4)) and found["worked"] > 50
    first = next(row for row in found["by_plies"] if row["name"] == "all 0")["points"]
    assert first[0]["plies"] == 1 and [p["load"] for p in first] == sorted(p["load"] for p in first)
    with pytest.raises(ValueError, match="fits in the length"):
        design_joint(None, PANEL, GLASS, [*RULES[:3], state("design.longest", 60, "mm")])


def test_the_lightest_that_carries_a_load_and_one_nothing_carries():
    light = design_joint(None, PANEL, GLASS, [*RULES, state("design.load", 100, "N/mm"), state("design.aim", "lightest")])
    assert light["need"] == {"load": 100, "met": True, "any": True} and light["chosen"]["load"] >= 100 and light["chosen"]["plies"] < 11
    out = design_joint(None, PANEL, GLASS, [*RULES, state("design.load", 900, "N/mm")])
    assert out["need"]["met"] is False and out["chosen"]["plies"] == 11


def test_with_no_rule_the_lengths_are_so_many_transfer_lengths_and_the_patch_no_stiffer_than_it_should_be():
    found = design_joint(None, PANEL, GLASS[:1])
    assert found["by_transfer"] == ["ledge", "drop"] and found["damage"] is None and found["stiffness"] < STIFFEST * 1.2
    lam = [row["lambda"] for row in found["report"]["adhesives"][0]["equations"]["constants"]]
    assert found["steps"][-1]["length"] >= 3 / max(lam)


def test_an_overlap_alone_is_chosen_where_both_thicknesses_are_stated():
    plates = [state("adherends.load_in.modulus", 70, "GPa"), state("adherends.load_out.modulus", 70, "GPa"), state("adherends.load_in.tension_strength", 300, "MPa"), state("adherends.load_out.tension_strength", 300, "MPa"),
              state("steps.1.load_in_thickness", 2, "mm"), state("steps.1.load_out_thickness", 2, "mm"), state("adhesives.1.thickness", 0.2, "mm"), state("adhesives.1.shear_modulus", 800, "MPa"), state("adhesives.1.shear_strength", 30, "MPa")]
    found = design_joint(None, plates)
    length = found["chosen"]["overlap"]
    assert found["chosen"]["plies"] is None and found["chosen"]["load"] == pytest.approx(limit(length, 1.4e5, 1.4e5, 800, 0.2, 30)) and found["chosen"]["load"] > 0.95 * limit(10 * length, 1.4e5, 1.4e5, 800, 0.2, 30)
    with pytest.raises(ValueError, match="stated already"):
        design_joint(None, [*plates, state("steps.1.length", 25, "mm")])
    with pytest.raises(MissingValues, match="strength"):
        design_joint(None, [entry for entry in plates if not entry["path"].endswith("load_out.tension_strength")])


def test_the_shear_parameter_is_given_and_the_other_share_stands_beside_the_one_worked():
    sheared = {**LAP, "adherends": {"load_in": {"modulus": 200000, "transverse_shear_modulus": 5000}, "load_out": {"modulus": 70000, "transverse_shear_modulus": 3000}}, "bondline": {"from": 0.1, "to": 1, "count": 3}}
    answer = joint_report(joint_from_dict(sheared))["adhesives"][0]
    through, alpha = answer["transverse"], lambda share, eta=0.2: math.sqrt(1 + 900 / eta * share * (2 / 5000 + 3 / 3000))
    assert through["with"]["parameter"] == pytest.approx([alpha(1 / 3)]) and through["other"]["parameter"] == pytest.approx([alpha(1 / 4)]) and through["other"]["share"] == 0.25
    # of a bond many transfer lengths long the parameter is what the largest stress falls by
    long = joint_report(joint_from_dict({**sheared, "steps": [{**LAP["steps"][0], "length": 400}]}))["adhesives"][0]["transverse"]
    assert 1 / long["with"]["ratio"] == pytest.approx(alpha(1 / 3), rel=1e-6) and 1 / long["other"]["ratio"] == pytest.approx(alpha(1 / 4), rel=1e-6)
    for row in answer["bondline"]:
        own = joint_report(joint_from_dict({**sheared, "adhesives": [{**LAP["adhesives"][0], "thickness": row["thickness"]}], "transverse": {"share": 0.25}}))["adhesives"][0]["transverse"]["with"]["ratio"]
        assert row["other"]["share"] == 0.25 and row["other"]["ratio"] == pytest.approx(own)
    ranged = joint_cases({key: value for key, value in sheared.items() if key != "bondline"}, [{"stated": []}], {"path": "adhesives.1.thickness", "from": {"value": 0.1, "unit": "mm"}, "to": {"value": 1, "unit": "mm"}})["against"]["rows"]
    assert ranged[0]["cases"][0][0]["other"]["ratio"] == pytest.approx(answer["bondline"][0]["other"]["ratio"])


PLY = [state(f"adherends.load_out.{key}", value, unit) for key, value, unit in (("E1", 130, "GPa"), ("E2", 9, "GPa"), ("G12", 5, "GPa"), ("nu12", 0.3, None), ("F1t", 1900, "MPa"), ("F1c", 1100, "MPa"),
                                                                                  ("F2t", 55, "MPa"), ("F2c", 180, "MPa"), ("F6", 80, "MPa"))]


def test_a_laminates_own_modulus_and_strength_are_used_whatever_its_ply_is_said_to_be():
    plain, both = design_joint(None, PANEL, GLASS, RULES), design_joint(None, [*PANEL, *PLY], [{**one, "stated": [*one["stated"], state("adherends.load_out.layup", "[0/45]")]} for one in GLASS], RULES)
    assert both["chosen"] == plain["chosen"] and both["ply_aside"] is True and plain["ply_aside"] is False
    assert "E1" not in both["table"]["adherends"]["load_out"]


def test_a_patch_given_by_its_ply_alone_is_worked_from_its_plies_in_the_order_stated():
    layups = [{"name": name, "stated": [state("adherends.load_out.layup", value)]} for name, value in (("all 0", "0"), ("cross", "[0/90]"))]
    found = design_joint(None, [*PANEL, *PLY], layups, RULES)
    assert {row["name"] for row in found["options"]} == {"all 0", "cross"} and found["stiffness"] <= STIFFEST * 1.3
    again = joint_report(joint_from_dict(found["table"]))["adhesives"][0]
    assert found["chosen"]["load"] == pytest.approx(min(value for value in (again["elastic_limit_load"], (again["breaks"] or {}).get("load")) if value))
    cross = design_joint(None, [*PANEL, *PLY], layups[1:], RULES)
    joint = joint_from_dict(cross["table"])
    q = 1 / (1 - 0.3**2 * 9 / 130)  # two plies, one each way, held flat: A11, A22 and A12 of the pair by hand
    a11, a12 = (130 + 9) / 2 * q, 0.3 * 9 * q
    assert joint.steps[0].outer_modulus_pa == pytest.approx(130e9) and joint.steps[1].outer_modulus_pa == pytest.approx((a11 - a12**2 / a11) * 1e9)
    with pytest.raises(MissingValues, match="angles of the patch's plies"):
        design_joint(None, [*PANEL, *PLY], None, RULES)


DOUBLED = [state("adherends.load_in.modulus", 200, "GPa"), state("adherends.load_out.modulus", 200, "GPa"), state("adherends.load_in.tension_strength", 400, "MPa"), state("adherends.load_out.tension_strength", 400, "MPa"),
           state("steps.all.load_in_thickness", 1.6, "mm"), state("steps.all.load_out_thickness", 1.0, "mm"), state("adhesives.1.shear_modulus", 500, "MPa"), state("adhesives.1.thickness", 0.2, "mm"),
           state("adhesives.1.shear_strength", 30, "MPa"), state("adhesives.1.plastic_ratio", 12)]


@pytest.mark.parametrize("more, passes, faces, sides, inner", [
    ([], 400.0, 1, 1, 1.6),  # a lap: the thinner sheet's strength, all through the bond
    ([state("doubler", "load_out")], 640 / 2.6, 1, 2, 1.6),  # a doubler takes its share of the sheet's strength alone
    ([state("doubler", "load_out"), state("middle", "load_in")], 640 * 2 / 3.6, 2, 2, 0.8)])  # one on each face, each bond passing half of it
def test_the_shortest_overlap_is_the_plastic_zone_and_so_many_transfer_lengths(more, passes, faces, sides, inner):
    found = design_joint(None, [*DOUBLED, *more], None, [state("design.transfer_lengths", 3)])
    lam = math.sqrt(500 / 0.2 * (1 / (200000 * inner) + 1 / 200000))
    rule, length = found["rule"], passes / (faces * 30) + 3 / lam
    assert rule["passes"] == pytest.approx(passes, rel=1e-6) and rule["elastic"] == pytest.approx(3 / lam) and rule["each"] == pytest.approx(length, rel=1e-6)
    assert found["table"]["steps"][0]["length"] == pytest.approx(sides * length, rel=1e-5) and found["by_transfer"] == [] and found["worked"] == 1
    if sides == 2:  # a doubler's end alone: its elastic load times the root of 1 and twice the plastic ratio
        assert rule["most"] == pytest.approx(faces * 30 / lam * math.sqrt(1 + 2 * 12), rel=1e-6)
    assert found["chosen"]["load"] == pytest.approx(rule["develops"], rel=1e-6), "the joint of that length does develop it, by the yielding bond's own solution"


def test_the_rule_takes_the_load_asked_for_and_refuses_what_it_cannot_size():
    asked = design_joint(None, DOUBLED, None, [state("design.transfer_lengths", 2), state("design.load", 300, "N/mm")])
    assert asked["rule"]["passes"] == 300 and asked["rule"]["plastic"] == pytest.approx(10) and asked["need"]["met"]
    with pytest.raises(ValueError, match="longer than there is room for"):
        design_joint(None, DOUBLED, None, [state("design.transfer_lengths", 3), state("design.longest", 20, "mm")])
    with pytest.raises(ValueError, match="sizes one overlap"):
        design_joint(None, PANEL, GLASS, [state("design.transfer_lengths", 3)])
    with pytest.raises(MissingValues, match="plastic shear strain"):
        design_joint(None, [entry for entry in DOUBLED if not entry["path"].endswith("plastic_ratio")], None, [state("design.transfer_lengths", 3)])
