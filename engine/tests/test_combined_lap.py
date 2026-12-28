"""A lap pulled along its length and sheared in its plane at once (ADR-0130 amendment 3, ADR-0184 amendment 22), checked by other routes
than the engine's own: the stepped lap's general solution in validation/closed_forms.py, and a published report's chart."""

import importlib.util
import json
import math
from pathlib import Path

import pytest

from anisotropy_engine.joint import describe_joint, described_words, joint_from_dict, joint_report
from anisotropy_engine.repair.combined_lap import combined_lap
from anisotropy_engine.repair.step_lap import Adhesive, Step, step_lap
from anisotropy_engine.repair.yielding_lap import failure_lap

FILM = {"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}


def joint(**changed) -> dict:
    data = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 45000, "shear_modulus": 30000}, "load_out": {"modulus": 60000, "shear_modulus": 9000}},
            "steps": [{"length": 12, "load_in_thickness": 3, "load_out_thickness": 1}, {"length": 18, "load_in_thickness": 2, "load_out_thickness": 2},
                      {"length": 9, "load_in_thickness": 1, "load_out_thickness": 3}],
            "adhesives": [FILM]}
    return {**data, **changed}


def answer(**changed) -> dict:
    return joint_report(joint_from_dict(joint(**changed)))["adhesives"][0]


def by_hand(load: float, inner: float, outer: float) -> dict:
    """The joint above under one load by the general solution of every step, worked without the engine, with the moduli of that load."""
    spec = importlib.util.spec_from_file_location("closed_forms", Path(__file__).parents[1] / "validation" / "closed_forms.py")
    forms = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(forms)
    return forms.stepped_lap({"units": "mm-MPa", "adhesive": FILM, "applied": {"load": load}, "steps": [
        {"length": row["length"], "inner_thickness": row["load_in_thickness"], "outer_thickness": row["load_out_thickness"], "inner_modulus": inner, "outer_modulus": outer}
        for row in joint()["steps"]]})


def test_both_loads_together_are_the_two_worked_alone_at_right_angles():
    along, across = by_hand(150, 45000, 60000), by_hand(-90, 30000, 9000)
    state = answer(applied={"load": 150, "shear": -90})
    pulled = [along["shear_at_ends"][0][0], *(end for _, end in along["shear_at_ends"])]
    sheared = [across["shear_at_ends"][0][0], *(end for _, end in across["shear_at_ends"])]
    for place, a, b in zip(state["at_load"]["stations"], pulled, sheared, strict=True):
        assert (place["along"], place["across"]) == (pytest.approx(a, rel=1e-9), pytest.approx(b, rel=1e-9))
        assert place["shear"] == pytest.approx(math.hypot(a, b), rel=1e-9)
    felt = [math.hypot(a, b) for a, b in zip(pulled, sheared, strict=True)]
    peak = state["at_load"]["peak_shear"]
    assert peak["value"] == pytest.approx(max(felt), rel=1e-9)
    assert (peak["step"], peak["end"]) == [(1, "start"), (1, "end"), (2, "end"), (3, "end")][felt.index(max(felt))]
    for row, a, b in zip(state["at_load"]["boundaries"], along["boundary_forces"], across["boundary_forces"], strict=True):
        assert (row["load_out_force"], row["load_out_shear"]) == (pytest.approx(a, abs=1e-8), pytest.approx(b, abs=1e-8))
        assert (row["load_in_force"], row["load_in_shear"]) == (pytest.approx(150 - a, abs=1e-8), pytest.approx(-90 - b, abs=1e-8))
    factor = 35 / max(felt)  # the elastic limit, both raised together
    assert state["reserve"]["factor"] == pytest.approx(factor, rel=1e-9)
    assert (state["elastic_limit_load"], state["elastic_limit_shear"]) == (pytest.approx(150 * factor, rel=1e-9), pytest.approx(90 * factor, rel=1e-9))
    assert state["at_limit"]["peak_shear"]["value"] == pytest.approx(35, rel=1e-9)
    assert max(place["shear"] for place in state["at_limit"]["curve"]) == pytest.approx(35, rel=1e-9)  # never more inside a step


def test_a_load_held_leaves_the_other_its_limit_and_the_end_that_yields_first_moves():
    report = answer(applied={"load": 150}, held=[{"load": 0}, {"load_share": 0.999}, {"shear_share": 0.5}, {"load": 1e4}, {"load_share": 1}])
    both = report["interaction"]
    assert report["elastic_limit_load"] == pytest.approx(both["alone"]["load"]["limit"], rel=1e-12)  # the load stated is along the joint alone
    stated, none, most, half, past, all_of_it = both["held"]
    assert (stated["held"], stated["from"], stated["value"]) == ("load", "applied", 150)
    assert none["limit"] == pytest.approx(both["alone"]["shear"]["limit"], rel=1e-12) and none["share"] == 0
    assert (most["step"], most["end"]) == (both["alone"]["load"]["step"], both["alone"]["load"]["end"])
    assert (none["step"], none["end"]) != (most["step"], most["end"])
    assert past["limit"] is None and "step" not in past
    assert all_of_it["limit"] == pytest.approx(0, abs=1e-3)
    assert half["held"] == "shear" and half["value"] == pytest.approx(both["alone"]["shear"]["limit"] / 2)
    for row, key in ((stated, "load"), (most, "load"), (half, "shear")):  # both applied together: the adhesive is at its strength there
        other = "shear" if key == "load" else "load"
        at = answer(applied={key: row["value"], other: row["limit"]})
        assert at["reserve"]["factor"] == pytest.approx(1, rel=1e-9)
        assert (at["at_load"]["peak_shear"]["step"], at["at_load"]["peak_shear"]["end"]) == (row["step"], row["end"])
    for end in both["ends"]:  # each boundary's own two limits
        k = 0 if end["end"] == "start" else end["step"]
        lap = combined_lap(joint_from_dict(joint()).stretched, joint_from_dict(joint()).sheared, joint_from_dict(joint()).adhesives[0][1])
        assert [end["load"], end["shear"]] == [pytest.approx(value / 1000) for value in lap.limits[k]]


# DOT/FAA/AR-01/7 (Kim and Kedward, 2001), section 3.4.3: a beam's web joint of table 2, whose elastic limit envelopes figure 17 draws.
# The two ends of each envelope read off the figure: overlap's half length and bond thickness in mm, the shear load and the tension in N/mm.
@pytest.mark.parametrize(("half", "bond", "shear", "tension"), [
    (2.54, 0.508, 153, None), (2.54, 0.381, 144, None), (2.54, 0.254, 129, 84), (2.54, 0.127, 101, 60.5),
    (5.08, 0.508, 202, None), (5.08, 0.381, 179, None), (5.08, 0.254, 149, 86), (5.08, 0.127, 107, 61),
    (12.7, 0.508, 213, None), (12.7, 0.381, 185, None), (12.7, 0.254, 151, 86), (12.7, 0.127, 107, 61)])
def test_a_published_envelope_of_the_two_loads(half, bond, shear, tension):
    web = {"modulus": 14500, "shear_modulus": 44800}
    both = answer(adherends={"load_in": web, "load_out": web}, steps=[{"length": 2 * half, "load_in_thickness": 1.02, "load_out_thickness": 1.02}],
                  adhesives=[{"shear_modulus": 1460, "thickness": bond, "shear_strength": 37.9}], held=[{"load_share": 0.6}])["interaction"]
    assert both["alone"]["shear"]["limit"] == pytest.approx(shear, rel=0.01)
    if tension is not None:
        assert both["alone"]["load"]["limit"] == pytest.approx(tension, rel=0.01)
    assert both["held"][0]["limit"] == pytest.approx(0.8 * both["alone"]["shear"]["limit"], rel=1e-9)  # an ellipse, the two ends alike


def test_two_ends_that_yield_at_once_are_both_named():
    web = {"modulus": 60000, "shear_modulus": 20000}
    both = answer(adherends={"load_in": web, "load_out": web}, steps=[{"length": 20, "load_in_thickness": 2, "load_out_thickness": 2}], held=[{"load_share": 0.5}])["interaction"]
    for row in (both["alone"]["load"], both["alone"]["shear"], both["held"][0]):
        assert (row["x"], [place["x"] for place in row["also"]]) == (0, [20])
    one_end = answer(steps=[{"length": 20, "load_in_thickness": 2, "load_out_thickness": 2}])["interaction"]["alone"]["load"]
    assert "also" not in one_end


def test_a_shear_load_alone_is_a_joint_of_the_shear_moduli_and_needs_no_other():
    only = {side: {"shear_modulus": row["shear_modulus"]} for side, row in joint()["adherends"].items()}
    glue = [{**FILM, "plastic_strain": 0.3}]
    sheared = joint_report(joint_from_dict(joint(adherends=only, applied={"shear": 120}, adhesives=glue)), bending=False)  # a shear load bends nothing
    turned = joint_report(joint_from_dict(joint(adherends={"load_in": {"modulus": 30000}, "load_out": {"modulus": 9000}}, applied={"load": 120}, adhesives=glue)), bending=False)
    assert sheared.pop("loading") == "shear" and sheared == turned  # the same equations, the failure load and all
    with_both = answer(applied={"shear": 120}, adhesives=glue)
    assert with_both["failure_load"] == sheared["adhesives"][0]["failure_load"] == with_both["interaction"]["alone"]["shear"]["failure"]
    assert with_both["interaction"]["held"][0] | {"limit": 0} == with_both["interaction"]["held"][0] | {"limit": 0, "held": "shear", "value": 120}


def test_past_the_elastic_limit_the_two_loads_at_once_are_not_worked():
    glue = [{**FILM, "plastic_strain": 0.3}]
    report = answer(applied={"load": 150, "shear": 90}, adhesives=glue)
    assert "failure_load" not in report and "yielded" not in report["at_load"]
    alone = report["interaction"]["alone"]
    held = joint_from_dict(joint(adhesives=glue))
    for key, steps in (("load", held.stretched), ("shear", held.sheared)):
        assert alone[key]["failure"] == pytest.approx(failure_lap(steps, held.adhesives[0][1]).load_n_per_m / 1000)


def test_a_joint_with_no_shear_moduli_is_answered_as_before_and_every_answer_is_json():
    plain = joint(adherends={"load_in": {"modulus": 45000}, "load_out": {"modulus": 60000}}, applied={"load": 150})
    before, after = joint_report(joint_from_dict(plain)), joint_report(joint_from_dict(joint(applied={"load": 150})))
    assert "loading" not in before and "interaction" not in before["adhesives"][0]
    assert after.pop("loading") == "load" and after["adhesives"][0].pop("interaction") and after == before
    json.dumps(joint_report(joint_from_dict(joint(applied={"load": 150, "shear": 90}, stations={"at": [{"x": 20}]}))), allow_nan=False)
    no_strength = answer(applied={"load": 150, "shear": 90}, adhesives=[{"shear_modulus": 800, "thickness": 0.2}])
    assert no_strength["at_limit"] is None and no_strength["elastic_limit_shear"] is None and no_strength["at_load"]["peak_shear"]["value"] > 0


@pytest.mark.parametrize(("changed", "words"), [
    ({"adherends": {"load_in": {"modulus": 1}, "load_out": {"modulus": 1}}, "applied": {"shear": 5}}, "in-plane shear modulus: state both"),
    ({"adherends": {"load_in": {"shear_modulus": 1}, "load_out": {"shear_modulus": 1}}, "applied": {"load": 5}}, "modulus along it: state both"),
    ({"adherends": {"load_in": {"modulus": 1, "shear_modulus": 1}, "load_out": {"modulus": 1}}}, "leaves through is missing: shear_modulus"),
    ({"adherends": {"load_in": {"name": "a"}, "load_out": {"modulus": 1}}}, "comes in through is missing: modulus"),
    ({"adherends": {"load_in": {"modulus": 1}, "load_out": {"modulus": 1}}, "held": [{"load": 5}]}, "are both stated"),
    ({"held": [{"load": 5, "shear": 5}]}, "is one value"), ({"held": [{"load_share": 25}]}, "from 0 to 1"),
    ({"held": [{"load": 5}], "adhesives": [{"shear_modulus": 1, "thickness": 1}], "applied": {"load": 1}}, "shear strength is stated"),
    ({"applied": {"load": 0, "shear": 0}}, "must not be zero"), ({"applied": {"width": 5}}, "missing: load")])
def test_what_the_two_loads_need_is_asked_for(changed, words):
    with pytest.raises(ValueError, match=words):
        joint_from_dict(joint(**changed))


def test_a_lap_is_one_lap_under_both_loads():
    glue = Adhesive(1e9, 1e-4, 3e7)
    with pytest.raises(ValueError, match="one lap"):
        combined_lap([Step(1e-2, 1e-3, 1e10, 1e-3, 1e10)], [Step(2e-2, 1e-3, 1e9, 1e-3, 1e9)], glue)
    with pytest.raises(ValueError, match="held"):
        combined_lap([Step(1e-2, 1e-3, 1e10, 1e-3, 1e10)], [Step(1e-2, 1e-3, 1e9, 1e-3, 1e9)], glue).limit_beside("tension", 1)
    assert step_lap([Step(1e-2, 1e-3, 1e10, 1e-3, 1e10)], glue, 1.0).peak_shear[0] > 0


def said(path, value, unit=None):
    return {"path": path, "value": value, "unit": unit}


def test_a_sentence_states_the_shear_moduli_the_two_loads_and_a_load_held():
    entries = [said("adherends.load_in.shear_modulus", 5.5, "Msi"), said("steps.2.load_out_shear_modulus", 8, "GPa"), said("applied.shear", 300, "lb/in"), said("held.1.load_share", 25, "%"),
               said("held.2.load", 40)]
    table = describe_joint(joint(applied={"load": 150, "width": 25}, held=[{"shear": 1}, {"shear": 2}, {"shear": 3}]), entries)
    assert table["applied"]["load"] == 150 and table["applied"]["width"] == 25 and table["applied"]["shear"] == pytest.approx(52.538, rel=1e-4)
    assert table["adherends"]["load_in"] == {"modulus": 45000, "shear_modulus": pytest.approx(37921, rel=1e-4)}
    assert table["held"] == [{"load_share": 0.25}, {"load": 40}]  # those stated take the place of the ones before
    words = "; ".join(described_words(table, entries))
    for part in ("in-plane shear modulus 5.5 Msi (37921.2 MPa)", "load-out in-plane shear modulus 8 GPa (8000 MPa)", "the in-plane shear load 300 lb/in (52.5381 N/mm)",
                 "the load along the joint held at 0.25 times its own elastic limit", "the load along the joint held at 40 N/mm"):
        assert part in words
    # a load is taken off by 0 where the other is left, and the last one is not
    assert describe_joint(table, [said("applied.load", 0)])["applied"].keys() == {"shear"}
    assert describe_joint(table, [said("applied.shear", 0)])["applied"] == {"load": 150, "width": 25}
    with pytest.raises(ValueError, match="must not be zero"):
        describe_joint(joint(applied={"shear": 5}), [said("applied.shear", 0)])
    # a modulus is another material's, with a name or on its own (amendment 49), and its shear modulus is stated too; varied on purpose it changes that value alone
    with pytest.raises(ValueError, match="missing: shear_modulus"):
        describe_joint(table, [said("adherends.load_in.modulus", 50000)])
    assert describe_joint(table, [said("adherends.load_in.modulus", 50000)], keep=True)["adherends"]["load_in"]["shear_modulus"] == pytest.approx(37921, rel=1e-4)
    with pytest.raises(ValueError, match="missing: shear_modulus"):
        describe_joint(table, [said("adherends.load_in.modulus", 50000), said("adherends.load_in.name", "steel")])
    turned = describe_joint(table, [said("units", "psi")])
    assert turned["held"][1]["load"] == pytest.approx(228.41, rel=1e-4) and turned["held"][0] == {"load_share": 0.25}
    with pytest.raises(ValueError, match="share of that load's own"):
        describe_joint(table, [said("held.1.load_share", 25, "MPa")])
