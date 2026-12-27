"""An adherend or an adhesive of another material: what was given for the one before is dropped, and the new values are asked for (ADR-0184 amendment 49)."""

import json

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_api import joint_planner as jp

JOINT = {"units": "mm-MPa", "adherends": {"load_in": {"modulus": 70000.0, "tension_strength": 300.0}, "load_out": {"modulus": 70000.0, "tension_strength": 300.0}},
         "steps": [{"length": 25.0, "load_in_thickness": 3.0, "load_out_thickness": 3.0}],
         "adhesives": [{"shear_modulus": 800.0, "thickness": 0.2, "shear_strength": 35.0, "plastic_strain": 0.4}], "applied": {"load": 200.0}}
FAILS = "What load does it fail at?"
GLUE = "The adhesive's shear strength of 35 MPa and plastic strain of 0.4 were given for the material it had."


def said(path, value, unit=""):
    return {"path": path, "value": str(value), "unit": unit}


def step(tool, quote, **args):
    return {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None} | args}


def answer(question=FAILS, asks="failure"):
    return step("answer", question, question=question, asks=asks)


def planned(sentence, *steps, asked=None, table=JOINT):
    return jp.check_joint_plan({"steps": list(steps), "question": None, "unread": []}, sentence, table, [asked] if asked else None)


def changed(change, stated, reply="", asks="failure", question=FAILS, asked=None):
    return planned(f"{change} {question} {reply}".strip(), step("describe", change, stated=stated, whole=False), answer(question, asks), asked=(asked, reply) if asked else None)


def after(out, table=JOINT):
    assert out.ok, (out.reasons, out.asking)
    return jp.described(table, [each | {"state": "planned"} for each in out.steps])


FM300 = ("Bond it with FM300, shear modulus 400 MPa.", [said("adhesives.1.shear_modulus", 400, "MPa")])


def test_a_new_adhesive_asks_for_its_strength_before_any_load_is_told():
    out = changed(*FM300)
    assert not out.ok and out.asking.startswith(GLUE)
    assert not out.ask_now and changed("Bond it with FM300, G = 400 MPa.", FM300[1]).ask_now  # one that speaks of a modulus or a strength may have been misread, and is planned again first


@pytest.mark.parametrize("reply, kept", [("The same.", True), ("Not known.", False)])
def test_the_answer_keeps_them_or_leaves_them_out(reply, kept):
    out = changed(*FM300, reply, asked=changed(*FM300).asking)
    glue = after(out)["adhesives"][0]
    assert glue["shear_modulus"] == 400 and (glue.get("shear_strength"), glue.get("plastic_strain")) == ((35.0, 0.4) if kept else (None, None))
    assert ("still hold" if kept else "Not used, as given for the material before") in out.steps[0]["line"]


def test_the_new_values_are_the_ones_used():
    change, stated = FM300
    out = changed(change, [*stated, said("adhesives.1.shear_strength", 20, "MPa"), said("adhesives.1.plastic_strain", 0.1)], "Shear strength 20 MPa, plastic strain 0.1.", asked=changed(*FM300).asking)
    fresh = json.loads(json.dumps(JOINT))
    fresh["adhesives"] = [{"shear_modulus": 400.0, "thickness": 0.2, "shear_strength": 20.0, "plastic_strain": 0.1}]
    assert json.dumps(joint_report(joint_from_dict(after(out)))["adhesives"]) == json.dumps(joint_report(joint_from_dict(fresh))["adhesives"])


def test_a_plan_that_leaves_the_new_material_out_asks_and_not_known_drops_it():
    sentence = "What load does it take with a polyurethane glue?"
    out = planned(sentence, answer(sentence))
    assert not out.ok and "polyurethane" in out.asking and "adhesive" in out.asking
    gone = planned(f"{sentence} Not known.", answer(sentence), asked=(out.asking, "Not known."))
    assert not gone.ok and "shear modulus" in (gone.asking or ""), (gone.reasons, gone.asking)
    same = planned(f"{sentence} The same.", answer(sentence), asked=(out.asking, "The same."))
    assert after(same)["adhesives"] == JOINT["adhesives"]


def test_a_peak_stress_does_not_wait_for_an_adherends_strength():
    question = "What is the largest shear stress?"
    out = changed("Make the plates titanium, 110 GPa.", [said(f"adherends.{side}.modulus", 110, "GPa") for side in ("load_in", "load_out")], question=question, asks="peak")
    assert after(out)["adherends"]["load_in"] == {"modulus": 110000.0} and "Not used" in out.steps[0]["line"]


@pytest.mark.parametrize("change, stated, stays", [
    ("Make the overlap 40 mm.", [said("steps.1.length", 40, "mm")], None), ("Raise the load to 300 N/mm.", [said("applied.load", 300, "N/mm")], None),
    ("Make the glue line 0.3 mm thick.", [said("adhesives.1.thickness", 0.3, "mm")], "The adhesive's shear strength of 35 MPa stays as given before")])
def test_a_plain_change_asks_nothing_and_names_the_strengths_that_stay(change, stated, stays):
    out = changed(change, stated)
    after(out)
    assert (stays in out.steps[0]["line"]) if stays else "stay" not in out.steps[0]["line"], out.steps[0]["line"]


def compared(sentence, path, values, unit, between=None):
    return planned(sentence, step("compare", sentence, question=sentence, asks="failure", between=between, stated=[said(path, value, unit) for value in values]))


@pytest.mark.parametrize("sentence, values, cases", [
    ("What load does it fail at with FM300 at 400 MPa or EA9394 at 1500 MPa shear modulus?", (400, 1500), 3), ("What load does it fail at with FM300, shear modulus 400 MPa, instead?", (400,), 2)])
def test_adhesives_compared_have_no_strength_of_the_one_before(sentence, values, cases):
    out = compared(sentence, "adhesives.1.shear_modulus", values, "MPa")
    assert out.ok, (out.reasons, out.asking)
    found = jp.joint_cases(JOINT, out.steps[0]["change"]["cases"], None)["cases"]
    assert [step["tool"] for step in out.steps] == ["cases"] and len(found) == cases
    assert found[0]["joint"]["adhesives"][0]["shear_strength"] == 35.0 and all("shear_strength" not in case["joint"]["adhesives"][0] for case in found[1:])
    assert "not used, as given for the material before" in out.steps[0]["line"]


def test_a_stiffness_varied_on_its_own_keeps_the_strength_and_says_so():
    out = compared("What load does it fail at for an adhesive shear modulus of 400, 800 and 1200 MPa?", "adhesives.1.shear_modulus", (400, 800, 1200), "MPa")
    assert out.ok and out.steps[0]["tool"] == "compare" and "The adhesive's shear strength of 35 MPa stays as given before" in out.steps[0]["line"], (out.asking, out.steps)


def test_a_case_named_for_a_material_with_no_stiffness_is_asked_about():
    sentence = "What does it carry beside one with titanium plates?"
    out = planned(sentence, step("cases", sentence, question=sentence, asks="failure", cases=[{"name": None, "stated": []}, {"name": "titanium plates", "stated": []}]))
    assert not out.ok and "titanium" in (out.asking or ""), (out.reasons, out.asking)


@pytest.mark.parametrize("words", ["It does not have the same strength.", "Do not keep the strengths."])
def test_a_strength_said_not_to_hold_is_never_kept(words):
    out = changed(f"Bond it with FM300, G = 400 MPa. {words}", FM300[1])
    assert not out.ok and out.asking.startswith(GLUE)


def test_a_transverse_shear_modulus_left_behind_is_asked_for_where_the_other_adherend_has_one():
    table = json.loads(json.dumps(JOINT))
    for side in ("load_in", "load_out"):
        table["adherends"][side]["transverse_shear_modulus"] = 26000.0
    change = step("describe", "Make the upper plate titanium, 110 GPa.", stated=[said("adherends.load_in.modulus", 110, "GPa")], whole=False)
    sentence = f"Make the upper plate titanium, 110 GPa. {FAILS}"
    asked = planned(sentence, change, answer(), table=table).asking
    out = planned(f"{sentence} Not known.", change, answer(), asked=(asked, "Not known."), table=table)
    assert not out.ok and out.asking == "What is the transverse shear modulus of the adherend the load comes in through?"
