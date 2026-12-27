"""A plate or a bolt of another material: what was given for the one before is dropped, and the new values are asked for (ADR-0236)."""

import json

import pytest

from anisotropy_api.bolted_planner import check_bolted_plan, worked
from anisotropy_engine.bolted import bolted_report, compare_bolted, describe_bolted, Bolted

JOINT = {"units": "mm-MPa", "shear": "double", "members": {"inner": {"material": "metal", "thickness": 4.0, "modulus": 70000.0, "bearing_strength": 600.0, "tension_strength": 450.0},
                                                         "outer": {"material": "metal", "thickness": 3.0, "modulus": 200000.0, "bearing_strength": 1200.0, "tension_strength": 900.0}},
         "bolt": {"diameter": 8.0, "modulus": 200000.0, "shear_strength": 600.0}, "rows": [{"spacing": 40.0}, {}], "layout": {"pitch": 40.0, "edge_distance": 24.0}, "applied": {"load": 300.0}}
FAILS = "What load does it fail at?"


def said(path, value, unit=""):
    return {"path": path, "value": str(value), "unit": unit}


def step(tool, quote, **args):
    return {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "cases": None} | args}


def planned(change, stated, answer="", asks="failure", question=FAILS, asked=None, table=JOINT):
    sentence = f"{change} {question} {answer}".strip()
    raw = {"steps": [step("describe", change, stated=stated, whole=False), step("answer", question, question=question, asks=asks)], "question": None, "unread": []}
    return check_bolted_plan(raw, sentence, table, [(asked, answer)] if asked else None)


def after(out, table=JOINT):
    assert out.ok, (out.reasons, out.asking)
    return worked(table, [dict(each, state="planned") for each in out.steps])


TO_5052 = ("Change the middle plate to 5052 aluminium, modulus 69 GPa.", [said("members.inner.modulus", 69, "GPa")])


def test_a_new_plate_asks_for_its_strengths_before_any_load_is_told():
    out = planned(*TO_5052)
    assert not out.ok and out.asking == ("The middle plate's tension strength of 450 MPa and bearing strength of 600 MPa were given for the material it had. What are they now? "
                                         'Answer "the same" if they still hold, or "not known" to leave them out.')


def test_the_new_strengths_are_the_ones_used():
    ask = planned(*TO_5052).asking
    change, stated = TO_5052
    found = after(planned(change, [*stated, said("members.inner.tension_strength", 230, "MPa"), said("members.inner.bearing_strength", 400, "MPa")], "Tension strength 230 MPa, bearing 400 MPa.", asked=ask))
    fresh = json.loads(json.dumps(JOINT))
    fresh["members"]["inner"] = {"material": "metal", "thickness": 4.0, "modulus": 69000.0, "tension_strength": 230.0, "bearing_strength": 400.0}
    assert found["report"]["failure"]["load"] == pytest.approx(bolted_report(Bolted(fresh))["failure"]["load"], rel=1e-9)
    assert not found["report"].get("at_most")


@pytest.mark.parametrize("answer, kept", [("The same.", True), ("They still hold.", True), ("Not known.", False), ("I don't know them.", False)])
def test_the_answer_keeps_them_or_leaves_them_out(answer, kept):
    out = planned(*TO_5052, answer, asked=planned(*TO_5052).asking)
    plate = after(out)["table"]["members"]["inner"]
    assert (plate.get("tension_strength"), plate.get("bearing_strength")) == ((450.0, 600.0) if kept else (None, None))
    assert ("still hold" if kept else "Not used, as given for the material before") in out.steps[0]["line"]
    assert kept or after(out)["report"]["at_most"] is True


@pytest.mark.parametrize("answer", ["Perhaps.", "They are lower."])
def test_an_answer_that_says_neither_is_asked_again(answer):
    ask = planned(*TO_5052).asking
    assert planned(*TO_5052, answer, asked=ask).asking == ask


def test_one_value_answered_leaves_out_the_other_and_says_so():
    change, stated = TO_5052
    out = planned(change, [*stated, said("members.inner.tension_strength", 230, "MPa")], "Tension strength 230 MPa.", asked=planned(*TO_5052).asking)
    found = after(out)
    assert "bearing_strength" not in found["table"]["members"]["inner"] and found["report"]["at_most"] is True
    assert "Not used, as given for the material before: the middle plate's bearing strength of 600 MPa" in out.steps[0]["line"]


@pytest.mark.parametrize("change, stated", [
    ("Change the middle plate to 5052 aluminium, modulus 70 GPa.", [said("members.inner.modulus", 70, "GPa")]),  # as stiff as the plate before
    ("The middle plate is now 5052 aluminium instead.", [said("members.inner.material", "metal")]),
    ("The middle plate is now 5052 aluminium instead.", [said("members.inner.name", "5052 aluminium")]),
    ("Make the middle plate a carbon laminate, modulus 60 GPa.", [said("members.inner.modulus", 60, "GPa"), said("members.inner.material", "composite")]),
    ("Use titanium bolts instead, modulus 110 GPa.", [said("bolt.modulus", 110, "GPa")]),
    ("Try the middle plate at 110 GPa.", [said("members.inner.modulus", 110, "GPa")])])
def test_every_way_of_saying_another_material_asks(change, stated):
    out = planned(change, stated)
    assert not out.ok and "given for the material" in out.asking


def test_a_material_no_step_states_is_asked_about():
    out = planned("The middle plate is now 5052 aluminium instead, and 5 mm thick.", [said("members.inner.thickness", 5, "mm")])
    assert not out.ok and out.asking == "Which part is 5052 aluminium now, and what are its modulus and its strengths?"


@pytest.mark.parametrize("change, stated", [
    ("Make the middle plate 5 mm thick.", [said("members.inner.thickness", 5, "mm")]),
    ("Make the 70 GPa middle plate 5 mm thick.", [said("members.inner.thickness", 5, "mm"), said("members.inner.modulus", 70, "GPa")]),
    ("Use M10 bolts.", [said("bolt.diameter", 10, "mm"), said("bolt.name", "M10")]),
    ("Take a bearing strength of 500 MPa for the middle plate.", [said("members.inner.bearing_strength", 500, "MPa")])])
def test_what_is_no_new_material_asks_nothing(change, stated):
    found = after(planned(change, stated))["table"]
    assert found["members"]["inner"]["tension_strength"] == 450.0 and found["bolt"]["shear_strength"] == 600.0


def test_the_load_on_each_bolt_does_not_wait_for_a_strength():
    out = planned(*TO_5052, asks="bolts", question="How much does each bolt carry?")
    assert "tension_strength" not in after(out)["table"]["members"]["inner"]


def test_a_modulus_varied_on_its_own_keeps_the_strengths_and_materials_compared_do_not():
    assert not any(row.get("not_checked") for row in compare_bolted(JOINT, "members.inner.modulus", [60.0, 80.0], "GPa")["rows"])
    assert all(row["not_checked"] for row in compare_bolted(JOINT, "members.inner.modulus", [60.0, 80.0], "GPa", keep=False)["rows"])


def test_the_rule_reads_the_same_stiffness_in_another_unit():
    held = describe_bolted(JOINT, [{"path": "members.inner.modulus", "value": 10.15, "unit": "Msi"}])  # 69.98 GPa
    assert held["members"]["inner"]["tension_strength"] == 450.0
