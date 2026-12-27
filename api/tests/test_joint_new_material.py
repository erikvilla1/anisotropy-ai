"""An adherend or an adhesive of another material: what was given for the one before is dropped, and the new values are asked for (ADR-0184 amendment 49)."""

import json

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_api import joint_materials, joint_planner as jp, material_words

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


@pytest.mark.parametrize("sentence, of", [("Take the stiffer alloy, 79 GPa, for both.", "alloy"), ("Use the high strength grade for the plates.", "grade")])
def test_another_grade_of_the_same_metal_is_another_material(sentence, of):
    out = planned(f"{sentence} {FAILS}", answer())
    assert not out.ok and of in out.asking


@pytest.mark.parametrize("sentence", ["It is cured at 120 and sees 80 degrees C in service. What load does it fail at?", "What is the largest shear stress for 200 and 300 N/mm?",
                                      "What load does it fail at if a technician leaves the overlap short?", "It sees 50 °C colder than the cure temperature. What load does it fail at?"])
def test_a_temperature_two_loads_and_a_person_are_no_material(sentence):
    assert planned(sentence, answer(sentence)).ok


@pytest.mark.parametrize("words, names", [("Check the hand answer with a 3D solid model", []), ("Verify it with solid elements in CalculiX", []), ("Run the finite element check on a finer mesh", []),
                                          ("Compare it with a solid finite element model", []), ("Make it a solid laminate", ["solid laminate"]), ("Make the outer plates solid carbon", ["solid carbon"])])
def test_the_words_of_a_check_with_solid_elements_name_no_material(words, names):
    """The joint's own check in 3D was asked about as a new material, "solid"."""
    assert [one.name for one in material_words.named(words, of=joint_materials.vocabulary(JOINT))] == names


def beside(sentence, *cases, table=JOINT):
    return planned(sentence, step("cases", sentence, question=sentence, asks="failure", cases=[{"name": name, "stated": stated} for name, stated in ((None, []), *cases)]), table=table)


@pytest.mark.parametrize("name, stated", [("brass inner plate at 100 GPa and a steel outer plate", [said("adherends.load_in.modulus", 100, "GPa")]), ("brass inner plate", [said("adherends.load_in.tension_strength", 500, "MPa")]),
                                          ("brass inner plate 4 mm thick", [said("steps.1.load_in_thickness", 4, "mm")])])
def test_a_case_with_a_material_whose_stiffness_it_does_not_state_is_asked_about(name, stated):
    """Any other value it states does not make up for it."""
    words = f"{name} at 500 MPa in tension" if "strength" in stated[0]["path"] else name
    out = beside(f"What does it carry as it is and with a {words}?", (name, stated))
    assert not out.ok and "may mean another material" in (out.asking or ""), (out.reasons, out.asking)


def test_an_answer_with_no_change_beside_it_names_the_strengths_of_the_part_its_question_speaks_of():
    question = "What load does it fail at if the outer plate matches the inner one?"
    assert planned(question, answer(question)).steps[0]["line"].endswith(". Each adherend's tension strength of 300 MPa stays as given before")
    assert "stay" not in planned(FAILS, answer()).steps[0]["line"] and "stay" not in planned("What is the largest shear stress in the plates?", answer("What is the largest shear stress in the plates?", "peak")).steps[0]["line"]


LAP = "A steel strap 2 mm thick, 200 GPa and 400 MPa in tension, is lapped on a steel plate 3 mm thick, 200 GPa and 400 MPa, with 0.2 mm of paste, G = 900 MPa, 30 MPa in shear"
STATED = [*(said(f"adherends.{side}.{key}", value, unit) for side in ("load_in", "load_out") for key, value, unit in (("modulus", 200, "GPa"), ("tension_strength", 400, "MPa"))),
          said("steps.1.load_in_thickness", 3, "mm"), said("steps.1.load_out_thickness", 2, "mm"), said("adhesives.1.thickness", 0.2, "mm"), said("adhesives.1.shear_modulus", 900, "MPa"), said("adhesives.1.shear_strength", 30, "MPa")]
BRASS = said("adherends.load_out.tension_strength", 500, "MPa")


def stated_with(question, tool, cases, long=True, **args):
    told = f"{LAP}, over 60 mm." if long else f"{LAP}."
    return planned(f"{told} {question}", step("describe", told, stated=[*STATED, *([said("steps.1.length", 60, "mm")] if long else [])], whole=True),
                   step(tool, question, question=question, asks="failure" if tool == "cases" else None, cases=[{"name": name, "stated": stated} for name, stated in cases], **args), table={})


@pytest.mark.parametrize("name", ["brass strap of 500 MPa in tension", None])
def test_a_joint_and_one_of_another_material_stated_in_one_message_share_no_value_of_it(name):
    out = stated_with("Compare it with a brass strap of 500 MPa in tension: what does each carry?", "cases", [(None, []), (name, [BRASS])])
    assert not out.ok and "modulus" in (out.asking or ""), (out.reasons, out.asking)


@pytest.mark.parametrize("words, stated", [("steel strap of 600 MPa in tension", said("adherends.load_out.tension_strength", 600, "MPa")), ("strap 4 mm thick", said("steps.1.load_out_thickness", 4, "mm"))])
def test_the_same_material_or_another_size_in_one_message_keeps_the_rest(words, stated):
    out = stated_with(f"Compare it with a {words}: what does each carry?", "cases", [(None, []), (words, [stated])])
    assert out.ok, (out.reasons, out.asking)


@pytest.mark.parametrize("values, missing", [([BRASS], "modulus"), ([said("adherends.load_out.modulus", 100, "GPa")], "strength")])
def test_a_designs_option_of_another_material_has_only_its_own_values(values, missing):
    words = f"brass with {values[0]['value']} {values[0]['unit']}"
    question = f"Which strap carries 150 N/mm with the shortest bond, steel, or {words}?"
    out = stated_with(question, "design", [("steel", []), (words, values)], long=False, stated=[said("design.load", 150, "N/mm")])
    assert not out.ok and missing in f"{out.asking} {out.reasons}", (out.reasons, out.asking, [step["line"] for step in out.steps])


THREE = said("steps.all.load_in_thickness", 3, "mm")


@pytest.mark.parametrize("code", ["A 36", "a 36", "17 4", "15 5", "18 8", "17‑4", "18/8", "6/4", "D 2", "S 2", "E 4", "G 10", "A 7", "Ti", "Ti 6 4", "M50", "M 50", "M 300", "17 4 PH", "A36", "17-4"])
def test_a_code_whose_pieces_are_plain_apart_is_another_material(code):
    """"Make the middle plate A 36, 3 mm thick" kept the old strengths and said nothing: "a" is a plain word and 36 a small number."""
    for change in ("Make the middle plate {}, 3 mm thick.", "Use {} for the middle plate, 3 mm thick.", "Make the left plate 3 mm thick, {}.", "{} plates, 3 mm thick."):
        out = changed(change.format(code), [THREE])
        assert not out.ok and "tension strength of 300 MPa" in out.asking, change
    out = changed(f"Bond it with {code}, 0.3 mm thick.", [said("adhesives.1.thickness", 0.3, "mm")])
    assert not out.ok and "shear strength of 35 MPa" in out.asking


@pytest.mark.parametrize(("change", "stated"), [
    ("Make the left plate 3 mm thick, 4130.", THREE), ("Left plate 3 mm thick 7075.", THREE), ("Left plate 3 mm thick, 316.", THREE), ("Plate thickness 3 mm, 4340.", THREE),
    ("The load is 250 N/mm, 2024 plates.", said("applied.load", 250, "N/mm")), ("Raise the load to 250 N/mm, 7075.", said("applied.load", 250, "N/mm"))])
def test_a_number_after_an_amount_that_has_its_unit_is_a_material(change, stated):
    """An alloy's number after "3 mm thick," was taken as part of the thickness."""
    out = changed(change, [stated])
    assert not out.ok and "tension strength of 300 MPa" in out.asking


@pytest.mark.parametrize("change", ["Plates 3 mm thick, 100 wide.", "A 3 mm middle plate.", "Now use a 2 step joint with 3 mm plates.", "Make the plate 3 mm thick, 1/2 of what it was.", "Make the plates 3 mm thick, 3/2 of before.", "The thickness t 3 mm now.", "Make ti 3 mm.",
                                    "ti = 3 mm and to = 3 mm.", "Take steps 1 2 and 3 with 3 mm plates.", "Both plates 3 mm thick; cure 2 hours.", "3 mm plates, 2 of 3 bonded.", "3 mm plates with a 1 to 20 taper.", "3 mm plates, and a 30 to 1 taper.",
                                    "Change to 3 mm plates and 1 1/4 of the load.", "3 mm plates at 20 and 80 C.", "3 mm plates in case 4."])
def test_a_size_a_count_or_a_symbol_is_no_code(change):
    assert changed(change, [THREE]).ok


def loaded(load, lap=25.0):
    return JOINT | {"applied": {"load": load}, "steps": [JOINT["steps"][0] | {"length": lap}]}


def moved(change, stated, table):
    return planned(f"{change} {FAILS}", step("describe", change, stated=stated, whole=False), answer(), table=table)


a_load, a_lap = (lambda value, unit="N/mm": said("applied.load", value, unit)), (lambda value: said("steps.1.length", value, "mm"))


@pytest.mark.parametrize(("change", "stated", "table"), [
    *((form.format(old, new), [a_load(new)], loaded(held)) for old, new, held in (("200", "250", 200.0), ("1,000", "1200", 1000.0), ("200.5", "250", 200.5)) for form in (
        "The load goes from {0} to {1} N/mm.", "The load is {1} N/mm, not {0}.", "The load is {1} N/mm instead of {0}.", "The load was {0}, now {1} N/mm.", "The load is {1} N/mm (was {0}).", "Make the load {1} N/mm, up from {0}.",
        "The load: {0} -> {1} N/mm.", "The load is {1} N/mm, {0} is wrong.", "The load used to be {0}, make it {1} N/mm.")),
    ("The load goes from 200 to 250 kN/m.", [a_load(250, "kN/m")], loaded(200.0)), ("The load goes from 1142 to 1500 lbf/in.", [a_load(1500, "lbf/in")], loaded(200.0)),
    ("The overlap goes from 100 to 120 mm and the load from 200 to 250 N/mm.", [a_lap(120), a_load(250)], loaded(200.0, 100.0))])
def test_the_value_that_is_changed_told_as_it_was_is_no_material(change, stated, table):
    out = moved(change, stated, table)
    assert out.ok, out.asking


@pytest.mark.parametrize(("change", "stated", "held"), [
    ("The plates go from 304 to 316 and the load is 350 N/mm.", a_load(350), 304.0), ("The plates are 316, not 304, and the load is 350 N/mm.", a_load(350), 304.0), ("The load goes from 304 to 350 N/mm, plates in 304.", a_load(350), 304.0),
    ("Make the plates from 301 and the load 350 N/mm.", a_load(350), 301.0), ("What if the plates were 301 and the load 350 N/mm?", a_load(350), 301.0), ("The plates are to be 301, load 350 N/mm.", a_load(350), 301.0),
    ("Plates (301), load 350 N/mm.", a_load(350), 301.0), ("Use 301 with a load of 350 N/mm.", a_load(350), 301.0), ("The load is 350 N/mm, not 301 plates.", a_load(350), 301.0),
    ("The load goes from 200 to 250 N/mm with 2024 plates.", a_load(250), 200.0), ("Change the plates from 7075 to 6061, load 250 N/mm.", a_load(250), 200.0), ("The load is 250 N/mm, not 200, and the plates are 7075.", a_load(250), 200.0),
    ("Sorry, the plates were 304. The load is 350 N/mm.", a_load(350), 304.0), ("The load is 350 N/mm, the alloy was 304.", a_load(350), 304.0), ("The load is 350 N/mm, all from 304.", a_load(350), 304.0), ("The load is 350 N/mm on plates from 304.", a_load(350), 304.0),
    ("The load is 350 N/mm. We machine it from 304.", a_load(350), 304.0), ("The load is 350 N/mm over 304.", a_load(350), 304.0), ("Replacing: 304. The load is 350 N/mm.", a_load(350), 304.0), ("The load is 350 N/mm. 304 is what we use.", a_load(350), 304.0),
    ("The load is 350 N/mm and the plates were 304.", a_load(350), 304.0), ("The load is 350 N/mm, plates not 304.", a_load(350), 304.0),
    ("The overlap is 30 mm, not 200.", a_lap(30), 200.0), ("The load goes from 180 to 250 N/mm.", a_load(250), 200.0)])
def test_an_alloys_number_is_asked_about_even_where_the_load_had_that_value(change, stated, held):
    """Only the value that is changed, told as the old one, passes: the load held here is often the alloy's own number."""
    out = moved(change, [stated], loaded(held))
    assert not out.ok and "tension strength of 300 MPa" in out.asking


@pytest.mark.parametrize("change", ["The load on the plate was 200, now 250 N/mm.", "Raise the load on the plates to 250 N/mm from 200.", "Make the load on the plate 250 N/mm, up from 200.", "The plate load was 200, make it 250 N/mm."])
def test_the_old_load_of_a_plate_is_no_material(change):
    out = moved(change, [a_load(250)], loaded(200.0))
    assert out.ok, out.asking


@pytest.mark.parametrize("change", ["Make the plates 304,316, 3 mm thick.", "The plates are 304,316 respectively, 3 mm thick.", "3 mm plates in 355,275."])
def test_two_steels_with_a_comma_are_no_number_of_thousands(change):
    out = changed(change, [THREE])
    assert not out.ok and "tension strength of 300 MPa" in out.asking


def test_a_code_of_the_material_there_is_asks_nothing():
    table = json.loads(json.dumps(JOINT))
    table["adherends"]["load_in"]["name"], table["adherends"]["load_out"]["name"] = "A36 steel", "17-4PH"
    for change in ("The A 36 plate is 3 mm thick now.", "The 17 4 plate is 3 mm thick now."):
        assert planned(f"{change} {FAILS}", step("describe", change, stated=[THREE], whole=False), answer(), table=table).ok, change
    assert material_words.is_named("17 4", "17-4PH") and not material_words.is_named("7 4", "17-4PH") and not material_words.is_named("A 36", "A 360")


def test_a_plan_that_names_a_steel_like_a_bolts_size_drops_the_old_strengths():
    for name in ("M50", "M 300"):
        assert not changed(f"Make the left plate {name}, 3 mm thick.", [THREE, said("adherends.load_in.name", name)]).ok
