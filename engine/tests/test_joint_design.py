"""What makes a bonded joint stronger, and a bonded patch or overlap chosen by working each one (ADR-0238 amendment 4), held against closed forms written here."""

import math

import pytest

from anisotropy_engine.joint import MissingValues, joint_from_dict, joint_report
from anisotropy_engine.joint_cases import joint_cases
from anisotropy_engine.joint_design import NEAR, STIFFEST, design_joint, improve_joint

LAP = {"units": "mm-MPa", "adherends": {"load_in": {"name": "steel plate", "modulus": 200000}, "load_out": {"modulus": 70000}}, "steps": [{"length": 30, "load_in_thickness": 2, "load_out_thickness": 3}],
       "adhesives": [{"shear_modulus": 900, "thickness": 0.2, "shear_strength": 32}], "applied": {"load": 100}}

# pushed, a lap has no bending worked, so its numbers are the closed forms of the bond held flat
PUSHED = {**LAP, "applied": {"load": -100}}


def state(path: str, value, unit=None) -> dict:
    return {"path": path, "value": value, "unit": unit}


def limit(length: float, inner: float, outer: float, G: float, eta: float, strength: float) -> float:
    """The load that brings a plain lap's largest shear stress to the strength, by Volkersen's two ends; `inner` and `outer` the adherends' E t."""
    lam = math.sqrt(G / eta * (1 / inner + 1 / outer))
    even, odd, u = outer / (inner + outer) - 0.5, 0.5, lam * length / 2
    return strength / (lam * max(even * math.tanh(u) + odd / math.tanh(u), -even * math.tanh(u) + odd / math.tanh(u)))


def test_each_input_is_tried_by_itself_and_ranked_by_what_it_brings():
    found = improve_joint(PUSHED)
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
    two = {**PUSHED, "steps": [{"length": 15, "load_in_thickness": 2, "load_out_thickness": 1.5}, {"length": 15, "load_in_thickness": 1, "load_out_thickness": 3}]}
    assert values["steps.count"][0] == pytest.approx(joint_report(joint_from_dict(two))["adhesives"][0]["elastic_limit_load"], rel=1e-9)
    gains = [row["gain"] for row in found["rows"]]
    assert gains == sorted(gains, reverse=True) and found["rows"][0]["best"]["result"] > found["present"]


def test_the_load_is_what_fails_first_and_the_peak_is_lowered_by_the_same_inputs():
    weak = {**PUSHED, "adherends": {"load_in": {"modulus": 200000, "compression_strength": 60}, "load_out": {"modulus": 70000, "compression_strength": 300}}, "adhesives": [{"shear_modulus": 900, "thickness": 0.2, "shear_strength": 32, "plastic_strain": 0.4}]}
    found = improve_joint(weak)
    assert found["goal"] == "failure" and found["present"] == pytest.approx(120) and found["first"] == "the part the load comes in through breaking"
    rows = {row["path"]: row for row in found["rows"]}
    assert rows["load_in.thickness"]["options"][1]["result"] == pytest.approx(180) and rows["adhesives.1.thickness"]["matters"] == "little"
    peak = improve_joint(PUSHED, "peak")
    sheared = improve_joint({**PUSHED, "adherends": {side: {**row, "shear_modulus": 26000} for side, row in PUSHED["adherends"].items()}, "applied": {"shear": 100.0}}, "peak")
    assert sheared["present"] > 0 and any(row["best"] for row in sheared["rows"]), "a load in the joint's plane is a load"
    at = {row["path"]: [option["result"] for option in row["options"]] for row in peak["rows"]}
    assert peak["present"] == pytest.approx(100 * 32 / limit(30, 4e5, 2.1e5, 900, 0.2, 32)) and at["adhesives.1.thickness"][1] == pytest.approx(100 * 32 / limit(30, 4e5, 2.1e5, 900, 0.3, 32))
    assert "adhesives.1.shear_strength" not in at
    with pytest.raises(MissingValues, match="needs a load"):
        improve_joint({key: value for key, value in PUSHED.items() if key != "applied"}, "peak")


def test_with_a_factor_of_safety_a_stress_is_the_one_at_the_load_times_it_and_a_load_is_given_without_it():
    """The stress by Volkersen's closed form, at the load stated and at the factor times it (ADR-0184 amendment 50)."""
    double = {"units": "mm-MPa", "middle": "load_in", "adherends": {side: {"modulus": 71700} for side in ("load_in", "load_out")}, "steps": [{"length": 25, "load_in_thickness": 3, "load_out_thickness": 3}],
              "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], "applied": {"load": 200}}
    by_hand = 100 * 35 / limit(25, 71700 * 1.5, 71700 * 3, 800, 0.2, 35)  # half of the joint: half the middle plate and half the load
    plain, factored = improve_joint(double, "peak"), improve_joint(double | {"safety": {"factor": 1.5}}, "peak")
    assert plain["present"] == pytest.approx(by_hand) == pytest.approx(15.789, abs=1e-3) and "factor" not in plain
    assert factored["present"] == pytest.approx(1.5 * by_hand) == pytest.approx(23.684, abs=1e-3) and factored["factor"] == 1.5 and factored["at"] == 300
    for row, own in zip(factored["rows"], plain["rows"], strict=True):
        assert [option["result"] for option in row["options"]] == pytest.approx([1.5 * option["result"] for option in own["options"]])
    # a pull that bends the lap, and a load given as a shear, are the same joint with 1.5 times the load
    for load in ({"load": 100}, {"shear": 100}, {"load": 60, "width": 30}):
        table = {**LAP, "adherends": {side: {**row, "shear_modulus": 26000} for side, row in LAP["adherends"].items()}, "applied": load}
        more = {**table, "applied": load | {key: 1.5 * load[key] for key in ("load", "shear") if key in load}}
        assert improve_joint(table | {"safety": {"factor": 1.5}}, "peak") == improve_joint(more, "peak") | {"factor": 1.5}
    # what raises a load gives the loads themselves
    assert improve_joint(double | {"safety": {"factor": 1.5}}) == improve_joint(double) | {"factor": 1.5}
    with pytest.raises(ValueError, match="before the load stated times the factor of safety of 1.5"):
        improve_joint(double | {"applied": {"load": 400}, "safety": {"factor": 1.5}, "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35, "plastic_strain": 0.0001}]}, "peak")


def test_a_joint_of_several_steps_has_every_thickness_of_a_part_tried_together():
    stepped = {**PUSHED, "steps": [{"length": 15, "load_in_thickness": 2, "load_out_thickness": 1.5}, {"length": 15, "load_in_thickness": 1, "load_out_thickness": 3}]}
    row = next(row for row in improve_joint(stepped)["rows"] if row["path"] == "load_out.thickness")
    assert row["unit"] == "times" and [option["value"] for option in row["options"]] == [0.667, 1.5]
    thicker = {**stepped, "steps": [step | {"load_out_thickness": step["load_out_thickness"] * 1.5} for step in stepped["steps"]]}
    assert row["options"][1]["result"] == pytest.approx(joint_report(joint_from_dict(thicker))["adhesives"][0]["elastic_limit_load"], rel=1e-9)


BENT = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000, "tension_strength": 300}, "load_out": {"modulus": 70000, "tension_strength": 300}}, "steps": [{"length": 25, "load_in_thickness": 3, "load_out_thickness": 3}],
        "adhesives": [{"shear_modulus": 900, "thickness": 0.2, "shear_strength": 30, "plastic_strain": 0.5}], "applied": {"load": 100}}


def bent(length: float = 25, load: float = 100, free: float | None = None, **glue) -> dict:
    side = BENT["adherends"]["load_in"] | ({} if free is None else {"free_length": free})
    return {**BENT, "adherends": {"load_in": side, "load_out": side}, "steps": [BENT["steps"][0] | {"length": length}], "adhesives": [BENT["adhesives"][0] | glue], "applied": {"load": load}}


def of(table: dict) -> dict:
    return joint_report(joint_from_dict(table))["adhesives"][0]


def tried_in(found: dict) -> dict:
    return {row["path"]: row["options"] for row in found["rows"]}


def test_a_pulled_lap_is_improved_by_its_loads_with_the_bending_in_them():
    """ADR-0184 amendment 47: held flat this lap fails at three times the load that breaks its plate as it bends, and steps read as a gain."""
    found = improve_joint(BENT)
    rows = tried_in(found)
    assert found["present"] == pytest.approx(of(BENT)["bent"]["breaks"]["load"]) and found["present"] < 0.4 * of(BENT)["breaks"]["load"]
    assert found["goal"] == "failure" and found["first"].endswith("breaking") and found["bending"]["loads"] == "bent" and found["bending"]["peel"] == ["unstated"]
    assert [option["result"] for option in rows["steps.1.length"]] == pytest.approx([of(bent(length))["bent"]["breaks"]["load"] for length in (16.7, 37.5)])
    assert "steps.count" not in rows and found["steps_not_tried"]
    # a longer overlap does nothing for the bond held flat, whose plate breaks first at any length, and is what helps most as it bends
    assert found["rows"][0]["path"] == "steps.1.length" and all(option["result"] < of(BENT)["breaks"]["load"] for options in rows.values() for option in options)


def test_a_trial_whose_bending_cannot_be_worked_has_no_load_and_is_no_gain():
    found = improve_joint(bent(8))
    rows = {row["path"]: row for row in found["rows"]}
    short, thick = rows["steps.1.length"]["options"][0], rows["load_in.thickness"]["options"][1]
    assert short == {"value": 5.33, "no_load": "short"} and thick == {"value": 4.5, "no_load": "short"}
    assert of(bent(5.33)).get("failure_load"), "the bond held flat does have one"
    assert rows["load_in.thickness"]["best"] is None and found["bending"]["why"] == ["short"]
    flat = improve_joint(bent(5))  # its own bending can't be worked: every trial is held flat, the longer lap too
    assert flat["bending"] == {"loads": "flat", "why": ["short"], "peel": None, "free_length": None} and "steps.count" in tried_in(flat)
    assert tried_in(flat)["steps.1.length"][1]["result"] == pytest.approx(of(bent(7.5))["breaks"]["load"])
    assert improve_joint(PUSHED)["bending"] is None


def test_the_peel_counts_in_every_trial_or_the_trial_has_no_load():
    found = improve_joint(bent(peel_strength=40, tensile_modulus=2500, free=100))
    rows = tried_in(found)
    assert found["first"] == "peel in the adhesive" and found["rows"][0]["path"] == "adhesives.1.peel_strength" and found["bending"]["peel"] == ["checked"]
    assert rows["adhesives.1.peel_strength"][1]["result"] == pytest.approx(of(bent(peel_strength=60, tensile_modulus=2500, free=100))["bent"]["breaks"]["load"])
    assert {"adhesives.1.tensile_modulus", "load_in.free_length", "load_out.free_length"} <= rows.keys() and found["bending"]["free_length"]["load_in"]["length"] == 100
    softer = tried_in(improve_joint(bent(shear_modulus=400, peel_strength=40)))["adhesives.1.shear_modulus"]
    assert softer[0] == {"value": 267.0, "no_load": "soft"} and "result" in softer[1]
    stiffer = tried_in(improve_joint(bent(shear_modulus=250, peel_strength=40)))
    assert stiffer["adhesives.1.shear_modulus"][1] == {"value": 375.0, "no_load": "peel"} and "adhesives.1.peel_strength" not in stiffer


def test_the_largest_stress_is_lowered_as_the_lap_bends_and_not_past_its_failure():
    found = improve_joint(BENT, "peak")
    assert found["present"] == pytest.approx(of(BENT)["bending"]["at_load"]["peak_shear"]) and found["present"] > 1.1 * abs(of(BENT)["at_load"]["peak_shear"]["value"])
    fails = of(bent(16.7))["bent"]["failure_load"]
    assert tried_in(improve_joint(bent(load=fails * 1.02), "peak"))["steps.1.length"][0] == {"value": 16.7, "no_load": "past"}
    with pytest.raises(ValueError, match="fails before the load stated"):
        improve_joint(bent(load=5000), "peak")
    with pytest.raises(ValueError, match="fails before the load stated"):  # held flat too
        improve_joint(bent(5, load=5000), "peak")


def test_a_lap_designed_says_what_it_fails_at_as_it_bends():
    plates = [state(f"adherends.{side}.{key}", value, "MPa") for side in ("load_in", "load_out") for key, value in (("modulus", 70000), ("tension_strength", 300))]
    lap = [*plates, state("steps.all.load_in_thickness", 3, "mm"), state("steps.all.load_out_thickness", 3, "mm"), state("adhesives.1.thickness", 0.2, "mm"), state("adhesives.1.shear_modulus", 900, "MPa"), state("adhesives.1.shear_strength", 30, "MPa"),
           state("adhesives.1.plastic_strain", 0.5)]
    found = design_joint(None, lap)
    assert found["bends"]["load"] == pytest.approx(of(found["table"])["bent"]["breaks"]["load"]) and found["bends"]["load"] < found["chosen"]["load"]
    assert design_joint(None, PANEL, GLASS, RULES)["bends"] is None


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


def test_a_choice_among_materials_keeps_the_whole_table_of_each_ones_best():
    found = design_joint(None, PANEL, GLASS, RULES)
    assert [one["name"] for one in found["each"]] == ["all 0", "half at 45"] and found["each"][0]["joint"] == found["table"]
    own, other = (one["joint"]["adherends"]["load_out"] for one in found["each"])
    assert (own["modulus"], own["tension_strength"], other["modulus"], other["tension_strength"]) == (24000, 380, 19000, 260)
    best = next(row for row in found["options"] if row["name"] == "half at 45")
    assert joint_report(joint_from_dict(found["each"][1]["joint"]))["adhesives"][0]["elastic_limit_load"] == pytest.approx(best["load"])
    assert "each" not in design_joint(None, [*PANEL, *GLASS[0]["stated"]], None, RULES)


def test_the_lightest_that_carries_a_load_and_one_nothing_carries():
    light = design_joint(None, PANEL, GLASS, [*RULES, state("design.load", 100, "N/mm"), state("design.aim", "lightest")])
    assert light["need"] == {"load": 100, "kind": "load", "met": True, "any": True} and light["chosen"]["load"] >= 100 and light["chosen"]["plies"] < 11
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


# a yielding doubler that a temperature change strains by itself: round values of its own
HOT = {"units": "mm-MPa", "doubler": "load_out", "adherends": {"load_in": {"modulus": 200000, "tension_strength": 600, "thermal_expansion": 2.3e-05}, "load_out": {"modulus": 110000, "tension_strength": 400, "thermal_expansion": 2e-06}},
       "steps": [{"length": 60, "load_in_thickness": 1.4, "load_out_thickness": 1.1}], "adhesives": [{"shear_modulus": 1400, "thickness": 0.2, "shear_strength": 30, "plastic_strain": 0.15}], "temperature": {"change": 50}, "applied": {"load": 300}}


def hot(change: float = 50, **glue) -> dict:
    return {**HOT, "adhesives": [HOT["adhesives"][0] | glue], "temperature": {"change": change}}


def heat_stress(strength_free: dict) -> float:
    """The largest shear stress a temperature change alone brings in a doubler's bond, by hand: G / eta x the free slip per length / lambda, times tanh of half the bond."""
    glue, step = strength_free["adhesives"][0], strength_free["steps"][0]
    sides = [strength_free["adherends"][side] for side in ("load_in", "load_out")]
    lam = math.sqrt(glue["shear_modulus"] / glue["thickness"] * (1 / (sides[0]["modulus"] * step["load_in_thickness"]) + 1 / (sides[1]["modulus"] * step["load_out_thickness"])))
    slip = abs(sides[0]["thermal_expansion"] - sides[1]["thermal_expansion"]) * abs(strength_free["temperature"]["change"])
    return glue["shear_modulus"] / glue["thickness"] * slip / lam * math.tanh(lam * step["length"] / 2)


@pytest.mark.parametrize("goal", ["failure", "peak"])
def test_a_trial_that_the_temperature_alone_takes_past_its_limit_has_no_load(goal):
    assert heat_stress(HOT) < 30 < heat_stress(hot(shear_modulus=2100))
    rows = tried_in(improve_joint(HOT, goal))
    assert rows["adhesives.1.shear_modulus"][1] == {"value": 2100.0, "no_load": "temperature"} and "result" in rows["adhesives.1.shear_modulus"][0]
    for path, options in rows.items():
        if path == "adhesives.1.shear_strength":
            assert options[0] == {"value": 20.0, "no_load": "temperature"} and options[1]["result"] > of(HOT)["breaks"]["load"] * 0.999
        for option in options:  # each has a number or a reason
            assert ("result" in option) != ("no_load" in option or "refused" in option)


@pytest.mark.parametrize("goal", ["failure", "peak"])
def test_a_joint_that_the_temperature_alone_takes_past_its_limit_is_not_asked_for_a_strength_it_states(goal):
    assert heat_stress(hot(80)) > 30
    for joint in (hot(80), {**hot(80), "adhesives": [{key: value for key, value in HOT["adhesives"][0].items() if key != "plastic_strain"}]}):
        with pytest.raises(ValueError, match="temperature change alone takes the adhesive past its elastic limit") as refused:
            improve_joint(joint, goal)
        assert not isinstance(refused.value, MissingValues)


OPEN = [state("adherends.load_in.modulus", 70000), state("adherends.load_out.modulus", 70000), state("adherends.load_in.shear_modulus", 27000), state("adherends.load_out.shear_modulus", 27000),
        state("adherends.load_in.tension_strength", 400), state("adherends.load_out.tension_strength", 400), state("steps.1.load_in_thickness", 2), state("steps.1.load_out_thickness", 2),
        state("adhesives.1.shear_modulus", 900), state("adhesives.1.thickness", 0.2), state("adhesives.1.shear_strength", 30)]


@pytest.mark.parametrize("limits", [[], [state("design.ledge", 25)], [state("design.load", 100)], [state("design.transfer_lengths", 6)]])
def test_a_bond_is_not_laid_out_under_a_pull_and_a_shear_at_once(limits):
    both = [state("applied.load", 60), state("applied.shear", 50)]
    with pytest.raises(ValueError, match="State the overlap, and the joint is worked under both"):
        design_joint(None, [*OPEN, state("adhesives.1.plastic_strain", 0.3), *both], None, limits)
    assert design_joint(None, [*OPEN, both[0]])["need"]["met"] and design_joint(None, [*OPEN, both[1]])["chosen"]["load"] > 50
    worked = of({**LAP, "adherends": {side: {"modulus": 70000, "shear_modulus": 27000} for side in ("load_in", "load_out")}, "applied": {"load": 60, "shear": 50}})
    assert worked["elastic_limit_load"] and worked["elastic_limit_shear"], "with the overlap stated it is worked under both"


def test_a_bond_that_the_temperature_alone_breaks_down_is_not_asked_for_a_strength_it_states():
    heat = [state("adherends.load_in.thermal_expansion", 2.3e-05), state("adherends.load_out.thermal_expansion", 2e-06), state("temperature.change", 200)]
    with pytest.raises(ValueError, match="temperature change alone takes the adhesive past its elastic limit") as refused:
        design_joint(None, [*OPEN, *heat, state("applied.load", 60)])
    assert not isinstance(refused.value, MissingValues)


# A bond is held against a limit of the kind of the load asked of it (ADR-0184 amendment 60).
def _kind_lap(*more):
    one = lambda path, value, unit: {"path": path, "value": value, "unit": unit}  # noqa: E731
    sides = [one(f"adherends.{side}.{key}", value, unit) for side in ("load_in", "load_out") for key, value, unit in (("modulus", 70, "GPa"), ("shear_modulus", 26, "GPa"), ("tension_strength", 310, "MPa"))]
    return [*sides, one("steps.1.load_in_thickness", 3, "mm"), one("steps.1.load_out_thickness", 3, "mm"), one("adhesives.1.shear_modulus", 1200, "MPa"), one("adhesives.1.thickness", 0.2, "mm"),
            one("adhesives.1.shear_strength", 35, "MPa"), *(one(path, value, "N/mm") for path, value in more)]


@pytest.mark.parametrize("own, asked", [("applied.shear", "design.load"), ("applied.load", "design.shear"), ("held.1.shear", "design.load"), ("held.1.load", "design.shear")])
@pytest.mark.parametrize("first, second", [(130, 130), (200, 200), (80, 200), (200, 80)])
def test_a_load_asked_of_a_bond_under_one_of_the_other_kind_is_refused(own, asked, first, second):
    with pytest.raises(ValueError, match="not laid out under a load along the joint and a shear load in its plane at once"):
        design_joint(None, _kind_lap((own, first)), [], [{"path": asked, "value": second, "unit": "N/mm"}])


def test_two_kinds_asked_at_once_are_refused():
    with pytest.raises(ValueError, match="at once"):
        design_joint(None, _kind_lap(), [], [{"path": path, "value": 100, "unit": "N/mm"} for path in ("design.load", "design.shear")])


@pytest.mark.parametrize("asked, modulus", [("load", 70000), ("shear", 26000)])
def test_a_load_asked_is_held_against_the_limit_of_its_own_kind(asked, modulus):
    found = design_joint(None, _kind_lap(), [], [{"path": f"design.{asked}", "value": 120, "unit": "N/mm"}])
    lam, length = (1200 / 0.2 * 2 / (modulus * 3)) ** 0.5, found["chosen"]["overlap"]
    by_hand = 35 * 2 * math.tanh(lam * length / 2) / lam
    assert found["need"]["kind"] == asked and found["chosen"]["load"] == pytest.approx(by_hand, rel=1e-6) and found["need"]["met"] == (by_hand >= 120)
    assert found["table"].get("applied") == ({"shear": 120} if asked == "shear" else None)


@pytest.mark.parametrize("kind, modulus", [("load", 70000), ("shear", 26000)])
@pytest.mark.parametrize("load, factor", [(60, None), (60, 2), (120, 2), (900, None), (-60, 2), (-900, None)])
def test_the_joints_own_load_is_held_against_the_bond_laid_out_whichever_kind_it_is(kind, modulus, load, factor):
    """A shear stated with the joint and not asked of the bond was compared with nothing: 100 N/mm with a factor of 2 passed beside a bond of 142."""
    found = design_joint(None, _kind_lap((f"applied.{kind}", load)) + ([] if factor is None else [{"path": "safety.factor", "value": factor, "unit": None}]) + [state(f"adherends.{side}.compression_strength", 310) for side in ("load_in", "load_out")])
    lam = (1200 / 0.2 * 2 / (modulus * 3)) ** 0.5
    by_hand, needed = 35 * 2 * math.tanh(lam * found["chosen"]["overlap"] / 2) / lam, abs(load) * (factor or 1)
    assert found["chosen"]["load"] == pytest.approx(by_hand, rel=1e-6)
    need = found["need"]
    assert (need["kind"], need["load"], need["stated"], need.get("needs", abs(load))) == (kind, abs(load), True, needed)
    assert need["met"] == need["any"] == (by_hand >= needed) and found["aim"] == "strongest"


def test_a_pull_asked_of_adherends_with_their_shear_modulus_alone_needs_the_other():
    stated = [entry for entry in _kind_lap() if not entry["path"].endswith("load_in.modulus") and not entry["path"].endswith("load_out.modulus")]
    with pytest.raises(MissingValues, match="modulus along the load"):
        design_joint(None, stated, [], [{"path": "design.load", "value": 120, "unit": "N/mm"}])


@pytest.mark.parametrize("path, factor", [("applied.shear", None), ("applied.shear", 1.5), ("design.shear", None), ("design.shear", 1.5)])
def test_the_rule_sizes_a_bond_under_a_shear_by_the_load_it_has_to_pass(path, factor):
    """It was refused as missing the plastic strain it states. The transfer length is that of the parts' shear moduli, and the yielding bond's own solution carries the load."""
    more = [state("adhesives.1.plastic_strain", 0.3), *([] if factor is None else [state("safety.factor", factor, None)])]
    load, ask = state(path, 200, "N/mm"), state("design.transfer_lengths", 3)
    found = design_joint(None, [*OPEN, *more, *([load] if path.startswith("applied") else [])], None, [ask, *([] if path.startswith("applied") else [load])])
    lam, needed = math.sqrt(900 / 0.2 * 2 / (27000 * 2)), 200 * (factor or 1)
    assert found["rule"]["passes"] == pytest.approx(needed) and found["chosen"]["overlap"] == pytest.approx(needed / 30 + 3 / lam, rel=1e-5)
    assert found["need"]["kind"] == "shear" and found["need"]["met"] and found["chosen"]["load"] >= needed


def test_the_rule_under_a_shear_says_what_it_lacks_and_never_sizes_past_the_adhesive():
    ask, strain = state("design.transfer_lengths", 3), state("adhesives.1.plastic_strain", 0.3)
    with pytest.raises(MissingValues, match="plastic shear strain"):
        design_joint(None, [*OPEN, state("applied.shear", 200)], None, [ask])
    with pytest.raises(ValueError, match="for a doubler under a load along the joint"):
        design_joint(None, [*OPEN, strain, state("applied.shear", 200), state("doubler", "load_out")], None, [ask])
    past = design_joint(None, [*OPEN, strain, state("applied.shear", 5000)], None, [ask])
    lam = math.sqrt(900 / 0.2 * 2 / (27000 * 2))
    most = 2 * 30 / lam * math.sqrt(1 + 2 * 0.3 / (30 / 900))  # both ends of a long bond of equal sheets, by the area under the adhesive's curve
    assert past["rule"]["first"] == "adhesive" and past["rule"]["passes"] == pytest.approx(most, rel=1e-3) and past["need"]["met"] is False
