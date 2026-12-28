"""A plate or a bolt of another material: what was given for the one before is dropped, and the new values are asked for (ADR-0236)."""

import json
import re
from pathlib import Path

import pytest

from anisotropy_api import bolted_planner, material_words
from anisotropy_api.bolted_planner import _of_another_material, check_bolted_plan, worked
from anisotropy_engine.bolted import MissingValues, bolted_report, compare_bolted, describe_bolted, Bolted
from anisotropy_engine.bolted_design import _taken_from_skin, design_bolted, design_limits

JOINT = {"units": "mm-MPa", "shear": "double", "members": {"inner": {"material": "metal", "thickness": 4.0, "modulus": 70000.0, "bearing_strength": 600.0, "tension_strength": 450.0},
                                                         "outer": {"material": "metal", "thickness": 3.0, "modulus": 200000.0, "bearing_strength": 1200.0, "tension_strength": 900.0}},
         "bolt": {"diameter": 8.0, "modulus": 200000.0, "shear_strength": 600.0}, "rows": [{"spacing": 40.0}, {}], "layout": {"pitch": 40.0, "edge_distance": 24.0}, "applied": {"load": 300.0}}
REPO = Path(__file__).resolve().parents[2]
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


THICK = [said("members.inner.thickness", 4, "mm")]


@pytest.mark.parametrize("change", [
    "Swap the middle plate for 5052 aluminium, 4 mm thick.", "Exchange the middle plate for brass, 4 mm thick.", "The middle plate will be brass, 4 mm thick.", "We go for a brass middle plate, 4 mm thick.",
    "I want a brass middle plate, 4 mm thick.", "What if the middle plate was brass, 4 mm thick.", "Let us have the middle plate in brass, 4 mm thick.", "Use a 4 mm brass plate in the middle.",
    "The middle plate is a 4 mm brass sheet now.", "Make the middle plate 17-4PH, 4 mm thick.", "Fit a middle plate of A286, 4 mm thick.", "Our middle plate comes in IM7/8552, 4 mm thick.",
    "Swap the middle plate for 5052, 4 mm thick.", "The middle plate gets 2024-T3 this time, 4 mm thick."])
def test_a_plan_that_leaves_the_new_material_out_asks_about_that_plate_alone(change):
    out = planned(change, THICK)
    assert not out.ok and out.asking.startswith("You wrote “") and "”, which may mean another material. The middle plate's modulus of 70000 MPa, tension strength of 450 MPa and bearing strength of 600 MPa were given" in out.asking and "outer" not in out.asking


def test_a_new_plate_with_one_strength_asks_for_the_other():
    out = planned("Swap the middle plate for 5052 aluminium with a bearing strength of 400 MPa.", [said("members.inner.bearing_strength", 400, "MPa")])
    assert not out.ok and "tension strength of 450 MPa" in out.asking


def test_a_plate_swapped_for_one_of_no_named_material_asks_for_the_rest():
    out = planned("Swap the middle plate for one with a bearing strength of 400 MPa.", [said("members.inner.bearing_strength", 400, "MPa")])
    assert not out.ok and "The middle plate's modulus of 70000 MPa and tension strength of 450 MPa were given" in out.asking


def test_two_parts_change_and_the_plan_states_one():
    out = planned("Make the middle plate steel, modulus 200 GPa, tension strength 1900 MPa and bearing 1900 MPa, and the bolts brass.",
                  [said("members.inner.modulus", 200, "GPa"), said("members.inner.tension_strength", 1900, "MPa"), said("members.inner.bearing_strength", 1900, "MPa")])
    assert not out.ok and "The bolts' modulus of 200000 MPa and shear strength of 600 MPa were given" in out.asking and "plate" not in out.asking


def test_a_material_of_no_part_is_asked_about_for_every_part():
    out = planned("Now in titanium, 40 mm pitch.", [said("layout.pitch", 40, "mm")])
    assert not out.ok and out.asking.startswith("You wrote “titanium”") and all(part in out.asking for part in ("middle plate", "outer plate", "bolts"))


@pytest.mark.parametrize("held, name", [("aluminium 7075", "aluminium 5052"), (None, "aluminium 6061"), ("7075", "5052"), ("al 7075", "al 6061"), ("alloy 718", "alloy 625"), ("steel", "titanium M8 bolts")])
def test_an_alloys_number_is_no_size(held, name):
    part = JOINT["bolt"] if "bolts" in name else JOINT["members"]["inner"]
    table = json.loads(json.dumps(JOINT))
    (table["bolt"] if "bolts" in name else table["members"]["inner"]).update({"name": held} if held else {})
    now = describe_bolted(table, [{"path": "bolt.name" if "bolts" in name else "members.inner.name", "value": name, "unit": None}])
    row = now["bolt"] if "bolts" in name else now["members"]["inner"]
    assert not [key for key in row if key.endswith("strength")] and [key for key in part if key.endswith("strength")]


@pytest.mark.parametrize("name", ["M10", "M10 bolts", "M8 x 1.25", "3/8 in", "1/4 inch bolts", "10 mm screws", "the bolts"])
def test_a_size_or_a_parts_own_word_is_no_material(name):
    assert describe_bolted(JOINT, [{"path": "bolt.name", "value": name, "unit": None}])["bolt"]["shear_strength"] == 600.0


@pytest.mark.parametrize("answer", ["It is 5052-H32.", "See drawing 12.", "Same as before, 2 of them."])
def test_a_number_that_is_none_of_the_values_is_no_answer(answer):
    ask = planned(*TO_5052).asking
    assert planned(*TO_5052, answer, asked=ask).asking == ask


@pytest.mark.parametrize("change, stated", [
    ("Make the middle plate 5 mm thick.", [said("members.inner.thickness", 5, "mm")]),
    ("Make the steel outer plates 4 mm thick.", [said("members.outer.thickness", 4, "mm")]),
    ("The joint carries 5000 N/mm now.", [said("applied.load", 5000, "N/mm")]),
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


def test_a_modulus_stated_again_is_another_plate():  # alloys of one metal are equally stiff
    assert "tension_strength" not in describe_bolted(JOINT, [{"path": "members.inner.modulus", "value": 70, "unit": "GPa"}])["members"]["inner"]


def test_a_material_the_part_is_known_to_have_is_no_change():
    table = json.loads(json.dumps(JOINT))
    table["members"]["outer"]["name"] = "steel"
    assert planned("The steel plates carry 200 N/mm.", [said("applied.load", 200, "N/mm")], table=table).ok
    assert not planned("Make the middle plate steel, 4 mm thick.", THICK, table=table).ok


def test_two_parts_called_alike_that_held_the_same_are_said_once():
    left = [("each adherend", "tension strength of 300 MPa", path, 300.0) for path in ("adherends.load_in.tension_strength", "adherends.load_out.tension_strength")]
    assert material_words.in_doubt(left, "", []).question.startswith("Each adherend's tension strength of 300 MPa was given for the material it had. What is it now?")


# ------------------------------------------------------------------------- any word that is not a plain one (amendment 8)

def of(inner=None, outer=None, bolt=None):
    table = json.loads(json.dumps(JOINT))
    for row, name in ((table["members"]["inner"], inner), (table["members"]["outer"], outer), (table["bolt"], bolt)):
        row.update({"name": name} if name else {})
    return table


BOTH = [*THICK, said("members.outer.thickness", 4, "mm")]


@pytest.mark.parametrize("words", ["5052-h32", "17-4ph", "a286", "im7/8552", "ti-6al-4v", "al 5052", "Al5052", "2024 T3", "Ti", "4130", "Delrin", "PEEK", "FR4", "Hastelloy", "plywood", "S-glass", "phenolic", "chromoly", "polycarbonate", "EN AW-5083",
                                   "cast aluminium", "a softer aluminium", "another aluminium", "a different material", "a weaker material", "lead", "bamboo", "316", "high-strength", "3d-printed", "300M", "paper", "felt", "of the same material as the bolts"])
def test_a_material_no_list_holds_is_asked_about(words):
    out = planned(f"Make the middle plate {words}, 4 mm thick.", THICK, table=of("aluminium 7075"))
    assert not out.ok and "The middle plate's modulus of 70000 MPa, tension strength of 450 MPa" in out.asking and "outer" not in out.asking


@pytest.mark.parametrize("change", ["The middle plate is no longer aluminium 7075, 4 mm thick.", "The middle plate is annealed now, 4 mm thick.", "Swap the middle plate for 5052 in 4 mm.", "Why not brass for the middle plate, 4 mm thick?",
                                    "Take a different plate in the middle, 4 mm.", "Make the middle plate of what the wing is made of, 4 mm.", "Use Delrin for the middle plate, 4 mm.", "make teh middle plate alumnium 5083, 4 mm"])
def test_however_the_change_is_worded(change):
    assert "given for the material" in (planned(change, THICK, table=of("aluminium 7075")).asking or "")


@pytest.mark.parametrize("change, table, asked, left", [
    ("Make both plates aluminium 5052, 4 mm thick.", of("steel", "aluminium 5052"), "middle plate", "outer plate"), ("Make all the plates steel, 4 mm thick.", of("aluminium 7075", "steel"), "middle plate", "outer plate"),
    ("The other plate is steel too, 4 mm thick.", of("aluminium 7075", "steel"), "middle plate", "outer plate"), ("Make it steel, 4 mm thick.", of("aluminium 7075", None, "steel"), "middle plate", "the bolts'"),
    ("Same joint in steel, 4 mm thick.", of("aluminium 7075", None, "steel"), "each outer plate", "the bolts'")])
def test_each_part_is_set_beside_its_own_name(change, table, asked, left):
    out = planned(change, BOTH, table=table)
    assert not out.ok and asked in out.asking and left not in out.asking


@pytest.mark.parametrize("change", [
    "Make the middle plate 4 mm thick.", "Keep the aluminium 7075 middle plate, 4 mm thick.", "The middle plate stays 7075 and is 4 mm thick.", "Set the thickness of the middle plate to 4 mm and keep everything else as it is.",
    "Can we go down to 4 mm on the middle plate without it breaking?", "The drawing says the middle plate is 4 mm, sorry.", "Increase the load to 5000 and make the middle plate 4 mm.", "make teh midle plate 4 mm", "The same material but 4 mm in the middle plate.",
    "Is a 4 mm middle plate acceptable?", "My boss wants a thinner middle plate, 4 mm."])
def test_a_plain_change_asks_nothing_and_names_the_strengths_that_stay(change):
    out = planned(change, THICK, table=of("aluminium 7075"))
    assert out.ok, out.asking
    assert "The middle plate's bearing strength of 600 MPa and tension strength of 450 MPa" in out.steps[0]["line"] and out.steps[0]["line"].endswith("as given before")


def test_a_change_of_the_load_alone_names_no_strength():
    assert "as given before" not in planned("The joint carries 5000 N/mm now.", [said("applied.load", 5000, "N/mm")]).steps[0]["line"]


def test_the_plate_the_words_say_is_not_made_another():
    out = planned("The brass middle plate is 4 mm thick.", THICK)
    assert out.ok and "tension strength of 450 MPa" in out.steps[0]["line"]


def test_the_same_leaves_the_joint_as_it_was_and_not_known_drops_the_rest():
    change, table = "Make the middle plate Delrin, 4 mm thick.", of("aluminium 7075")
    ask = planned(change, THICK, table=table).asking
    assert after(planned(change, THICK, "The same.", asked=ask, table=table), table)["table"]["members"]["inner"] == table["members"]["inner"]
    plate = after(planned(change, THICK, "Not known.", asked=ask, table=table), table)["table"]["members"]["inner"]
    assert plate == {"thickness": 4.0, "name": "Delrin"}


@pytest.mark.parametrize("asks", ["failure", "bolts"])
def test_a_question_alone_that_names_a_material_is_asked_about(asks):
    raw = {"steps": [step("answer", "What load does it fail at in Delrin?", question="What load does it fail at in Delrin?", asks=asks)], "question": None, "unread": []}
    asked = check_bolted_plan(raw, "What load does it fail at in Delrin?", JOINT)
    assert not asked.ok and asked.asking.startswith("You wrote “Delrin”")
    unknown = check_bolted_plan(raw, "What load does it fail at in Delrin? Not known.", JOINT, [(asked.asking, "Not known.")])
    assert unknown.ok and [each["tool"] for each in unknown.steps] == ["describe", "answer"] and "tension_strength" not in worked(JOINT, [dict(each, state="planned") for each in unknown.steps])["table"]["members"]["inner"]


def compared(sentence, path, values, unit):
    raw = {"steps": [step("compare", sentence, stated=[said(path, value, unit) for value in values], question=sentence)], "question": None, "unread": []}
    return check_bolted_plan(raw, sentence, of("aluminium 7075"))


def test_materials_compared_have_no_strength_of_the_one_before():
    out = compared("What does it fail at with Delrin at 3 GPa or PEEK at 4 GPa in the middle plate?", "members.inner.modulus", [3, 4], "GPa")
    assert out.ok and out.steps[0]["change"]["materials"] and "no strength of the one before" in out.steps[0]["line"]
    assert not compared("What does it fail at with a brass middle plate of 4 or 5 mm?", "members.inner.thickness", [4, 5], "mm").ok


@pytest.mark.parametrize("sentence, path, values, unit", [("What does it fail at with the middle plate at 60 or 80 GPa?", "members.inner.modulus", [60, 80], "GPa"), ("What does it fail at with the middle plate at 4 or 5 mm?", "members.inner.thickness", [4, 5], "mm")])
def test_a_value_varied_on_its_own_names_the_strengths_it_is_worked_with(sentence, path, values, unit):
    assert "The middle plate's bearing strength of 600 MPa and tension strength of 450 MPa stay as given before" in compared(sentence, path, values, unit).steps[0]["line"]


MATERIALS = ("steel stainless aluminium aluminum titanium brass bronze copper nickel iron lead tin zinc silver gold tungsten cork wood oak balsa plywood nylon peek delrin acetal teflon ptfe pvc acrylic glass carbon graphite boron kevlar aramid basalt composite metal alloy plastic "
             "polymer rubber epoxy resin foam cfrp gfrp hastelloy inconel monel invar kovar chromoly duralumin phenolic magnesium beryllium cobalt cast forged wrought annealed tempered hardened soft softer harder cheaper lighter heavier stiffer different another new material grade stock "
             "coated plated rolled extruded sintered printed woven fabric prepreg al ti cu mg")


@pytest.mark.parametrize("word", MATERIALS.split())
def test_no_word_of_a_material_is_a_plain_one(word):
    assert material_words.names_one(word)


@pytest.mark.parametrize("name, path", [("titanium", "members.outer.name"), ("aluminium", None), ("thin patch", None), ("Delrin bolts", "bolt.name")])
def test_a_design_option_of_another_material_does_not_take_the_strengths_there_are(name, path):
    option = {"name": name, "stated": [{"path": "members.outer.thickness", "value": 2.0, "unit": "mm"}]}
    assert [entry["path"] for entry in _of_another_material(option, of("aluminium 7075", "aluminium 6061"))["stated"][1:]] == ([path] if path else [])


def test_an_option_of_another_material_has_only_the_values_stated_for_it():
    option = {"name": "brass outer plates", "stated": [{"path": "members.outer.thickness", "value": 3.0, "unit": "mm"}, {"path": "members.outer.bearing_strength", "value": 500.0, "unit": "MPa"}]}
    plate = describe_bolted(JOINT, _of_another_material(option, JOINT)["stated"])["members"]["outer"]
    assert plate["bearing_strength"] == 500.0 and "tension_strength" not in plate and "modulus" not in plate


def test_an_answer_names_the_strengths_of_the_plate_its_question_speaks_of():
    question = "What load does it fail at if the middle plate matches the bolts?"
    raw = {"steps": [step("answer", question, question=question, asks="failure")], "question": None, "unread": []}
    line = check_bolted_plan(raw, question, JOINT).steps[0]["line"]
    assert line.endswith("The answer uses the middle plate's bearing strength of 600 MPa and tension strength of 450 MPa and the bolts' shear strength of 600 MPa") and "outer" not in line


def test_an_answer_after_new_strengths_does_not_say_that_they_were_given_before():
    out = planned("Make the middle plate brass, modulus 100 GPa, tension strength 230 MPa, bearing strength 400 MPa.", [said("members.inner.modulus", 100, "GPa"), said("members.inner.tension_strength", 230, "MPa"),
                  said("members.inner.bearing_strength", 400, "MPa")], question="What load does the middle plate fail at?")
    assert out.ok and "The answer uses the middle plate's bearing strength of 400 MPa and tension strength of 230 MPa" in out.steps[1]["line"] and "given before" not in out.steps[1]["line"]


@pytest.mark.parametrize("change", ["Swap brass in for the middle plate, 4 mm.", "Swap in brass for the middle plate, 4 mm.", "Make the middle plate from brass, machined to 4 mm."])
def test_a_material_swapped_in_is_the_new_one(change):
    out = planned(change, THICK, table=of("aluminium 7075", "steel", "titanium"))
    assert not out.ok and "“brass”" in out.asking and "outer" not in out.asking


@pytest.mark.parametrize("words, parts", [
    ("Make the middle and the outer plates brass.", {"inner", "outer"}), ("Make brass middle and outer plates.", {"inner", "outer"}), ("The middle and outer brass plates are thicker.", {"inner", "outer"}),
    ("The middle plate and the outer plates are brass sheets.", {"inner", "outer"}), ("Use brass for the outer plates and the bolts.", {"outer", "bolt"}),
    ("The bolts, the middle plate and the outer plates are now brass.", {"inner", "outer", "bolt"}),
    ("Thin the outer plates and make the middle plate brass.", {"inner"}), ("Make the middle plate brass and the outer plates 2 mm thick.", {"inner"})])
def test_a_material_is_of_every_part_joined_to_the_one_it_stands_beside(words, parts):
    assert [set(one.parts) for one in material_words.named(words)] == [parts]


def test_a_plate_named_with_another_is_asked_for_too():
    change = "Make the middle and the outer plates brass, with a modulus of 100 GPa, a tension strength of 300 MPa and a bearing strength of 500 MPa."
    out = planned(change, [said("members.outer.modulus", 100, "GPa"), said("members.outer.tension_strength", 300, "MPa"), said("members.outer.bearing_strength", 500, "MPa")])
    assert not out.ok and "The middle plate's modulus of 70000 MPa, tension strength of 450 MPa and bearing strength of 600 MPa were given for the material it had" in out.asking


STEEL_OUT = of("aluminium 7075", "steel", "steel")
STEEL_OUT["layout"]["width"], STEEL_OUT["applied"]["load"] = 200.0, 250.0
THIN, THIN_MIDDLE = said("members.outer.thickness", 1.5, "mm"), said("members.inner.thickness", 2, "mm")
BRASS_VALUES = "a modulus of 100 GPa, a tension strength of 300 MPa and a bearing strength of 500 MPa"
ALL_OF = lambda side, thickness, values: [said(f"members.{side}.{key}", value, unit) for key, value, unit in zip(("thickness", "modulus", "tension_strength", "bearing_strength"), (thickness, *values), ("mm", "GPa", "MPa", "MPa"))]  # noqa: E731


def designed(words, *cases, answer="", asked=None, table=STEEL_OUT):
    sentence = f"Design the splice for 250 N/mm: {words}"
    raw = {"steps": [step("design", sentence, question=sentence, cases=[{"name": name, "stated": stated} for name, stated in cases])], "question": None, "unread": []}
    return check_bolted_plan(raw, f"{sentence} {answer}".strip(), table, [(asked, answer)] if asked else None)


def load(out, table=STEEL_OUT):
    found = after(out, table)
    assert found["missing"] == []
    return found["report"]["failure"]["load"]


SHEET = "1.5 mm thick with a modulus of 70 GPa, a tension strength of 450 MPa and a bearing strength of 600 MPa"


def test_outer_plates_of_the_middle_plates_material_carry_what_they_carry_with_its_values_written_out():
    stated = load(designed(f"aluminium 7075 outer plates {SHEET}.", ("aluminium 7075 outer plates", ALL_OF("outer", 1.5, (70, 450, 600)))))
    assert stated == pytest.approx(216.0)
    for name in ("outer plates of the same material as the middle plate", "outer plates in the same alloy as the middle plate", "outer plates made of the middle plate's material", "the middle plate's material", "outer plates in the material of the middle plate"):
        assert load(designed(f"{name}, 1.5 mm thick.", (name, [THIN]))) == pytest.approx(stated), name
    assert load(designed("outer plates 1.5 mm thick, of the same material as the middle plate.", ("outer plates", [THIN]))) == pytest.approx(stated)  # the option's name leaves it out
    for change in ("Make the outer plates of the same material as the middle plate, 1.5 mm thick.", "Use the middle plate's material for the outer plates, 1.5 mm thick."):
        assert load(planned(change, [THIN], table=STEEL_OUT)) < 0.76 * load(planned("Make the outer plates 1.5 mm thick.", [THIN], table=STEEL_OUT)), change


def test_the_middle_plate_of_the_outer_plates_material_has_theirs():
    name = "a middle plate of the same material as the outer plates"
    plate = after(designed(f"{name}, 2 mm thick.", (name, [THIN_MIDDLE])), STEEL_OUT)["table"]["members"]["inner"]
    assert (plate["modulus"], plate["tension_strength"], plate["bearing_strength"], plate["name"]) == (200000.0, 900.0, 1200.0, "steel")


def test_a_value_stated_beside_the_likeness_is_asked_about_for_the_others():
    name = "the same material as the middle plate with a bearing strength of 500 MPa"
    asks = designed(f"{name}, 1.5 mm thick.", (name, [THIN, said("members.outer.bearing_strength", 500, "MPa")])).asking
    assert "modulus of 200000 MPa and tension strength of 900 MPa were given for the material it had" in asks and "1200" not in asks


def test_what_the_other_plate_lacks_is_not_kept_from_before():
    table = json.loads(json.dumps(STEEL_OUT))
    del table["members"]["inner"]["bearing_strength"]
    name = "outer plates of the same material as the middle plate"
    plate = after(designed(f"{name}, 1.5 mm thick.", (name, [THIN]), table=table), table)["table"]["members"]["outer"]
    assert plate["tension_strength"] == 450.0 and "bearing_strength" not in plate  # a metal's is then taken as its strength in tension, and said to be
    asks = planned("Make the outer plates of the same material as the middle plate, 1.5 mm thick.", [THIN], table=table)
    assert not asks.ok and "bearing strength of 1200 MPa" in asks.asking and "900" not in asks.asking


@pytest.mark.parametrize("name", ["outer plates like the middle plate", "outer plates matching the middle plate", "outer plates in the bolts' material", "outer plates of nearly the same material as the middle plate", "outer plates not of the same material as the middle plate",
                                  "outer plates taken from the middle plate", "outer plates that follow the middle plate", "outer plates of the same material as the middle plate but stronger", "outer plates of the same steel as the middle plate",
                                  "outer plates of the same material as the middle plate in a harder temper"])
def test_an_option_that_speaks_of_another_plate_otherwise_is_asked_about(name):
    asks = designed(f"{name}, 1.5 mm thick.", (name, [THIN]))
    if asks.ok:  # or it has none of the old values, and what is missing is named
        assert after(asks, STEEL_OUT)["missing"]
        return
    assert "ach outer plate's modulus of 200000 MPa, tension strength of 900 MPa and bearing strength of 1200 MPa were given for the material it had" in asks.asking


@pytest.mark.parametrize("answer, right", [("the same", 288.0), ("The same as the middle plate.", 216.0), ("not known", None)])
def test_the_answer_to_a_likeness_is_followed(answer, right):
    name = "outer plates like the middle plate"
    asked = designed(f"{name}, 1.5 mm thick.", (name, [THIN])).asking
    out = designed(f"{name}, 1.5 mm thick.", (name, [THIN]), answer=answer, asked=asked)
    assert load(out) == pytest.approx(right) if right else after(out, STEEL_OUT)["missing"]
    change = "Outer plates like the middle plate, 1.5 mm thick."
    asked = planned(change, [THIN], table=STEEL_OUT).asking
    plate = after(planned(change, [THIN], answer=answer, asked=asked, table=STEEL_OUT), STEEL_OUT)["table"]["members"]["outer"]
    assert plate.get("tension_strength") == {288.0: 900.0, 216.0: 450.0, None: None}[right]


@pytest.mark.parametrize("name", ["outer plates thinner than the middle plate", "outer plates half as thick as the middle plate", "outer plates on each side of the middle plate", "outer plates of the same thickness as the middle plate", "outer plates over the middle plate",
                                  "outer plates half the thickness of the middle plate", "outer plates of the same steel", "steel outer plates", "thin plates", "", "outer plates with the middle plate 4 mm thick"])
def test_a_size_or_a_place_by_another_plate_asks_nothing(name):
    assert load(designed(f"{name}, 1.5 mm thick.", (name, [THIN]))) == pytest.approx(288.0)


@pytest.mark.parametrize("change", ["Make the outer plates half as thick as the middle plate, 1.5 mm.", "Make the outer plates thinner than the middle plate, 1.5 mm.", "The same material but 1.5 mm in the outer plates.", "Put 1.5 mm outer plates on each side of the middle plate.",
                                    "Keep the plates of the same material but make the outer plates 1.5 mm."])
def test_a_plain_change_of_size_by_another_plate_asks_nothing(change):
    assert planned(change, [THIN], table=STEEL_OUT).ok


@pytest.mark.parametrize("words, name", [(f"brass outer plates 3 mm thick with {BRASS_VALUES}, and a brass middle plate.", "brass outer plates"), (f"the splice in brass throughout, 3 mm thick with {BRASS_VALUES}.", "brass"),
                                         (f"brass, 3 mm thick with {BRASS_VALUES}, for the outer plates and the middle plate.", "brass"), (f"all in brass, 3 mm thick with {BRASS_VALUES}.", "brass"), (f"everything in brass, 3 mm thick with {BRASS_VALUES}.", "brass"),
                                         (f"brass outer plates 3 mm thick with {BRASS_VALUES}, and the middle plate also, in brass.", "brass outer plates"), (f"a middle plate and outer plates of brass, 3 mm thick with {BRASS_VALUES}.", "brass")])
def test_a_material_said_of_two_plates_and_planned_for_one_is_asked_about(words, name):
    asks = designed(words, (name, ALL_OF("outer", 3, (100, 300, 500))))
    assert not asks.ok and "he middle plate's modulus of 70000 MPa, tension strength of 450 MPa and bearing strength of 600 MPa" in asks.asking and "outer" not in asks.asking


def test_a_material_planned_for_both_plates_is_worked_with_both():
    words = f"brass outer plates 3 mm thick with {BRASS_VALUES}, and a brass middle plate."
    assert load(designed(words, ("brass outer plates", [*ALL_OF("outer", 3, (100, 300, 500)), *ALL_OF("inner", 3, (100, 300, 500))[1:]]))) == pytest.approx(192.0)


@pytest.mark.parametrize("words", [f"choose from brass 3 mm thick with {BRASS_VALUES}, or steel 1.5 mm thick, for the outer plates.", f"outer plates for the aluminium middle plate: brass 3 mm thick with {BRASS_VALUES}, or steel 1.5 mm thick.",
                                   f"with the middle plate as it is, brass 3 mm thick with {BRASS_VALUES}, or steel 1.5 mm thick.", f"brass 3 mm thick with {BRASS_VALUES}, or steel 1.5 mm thick, both on offer."])
def test_materials_on_offer_for_one_plate_ask_nothing_of_the_other(words):
    assert load(designed(words, ("brass", ALL_OF("outer", 3, (100, 300, 500))), ("steel", [THIN]))) == pytest.approx(288.0)


def test_the_same_material_for_all_the_plates_or_as_the_new_one_is_asked_about():
    assert not planned("Make all the plates of the same material, outer plates 1.5 mm thick.", [THIN], table=STEEL_OUT).ok
    words = f"a brass middle plate 3 mm thick with {BRASS_VALUES}, and outer plates of the same material."
    asks = designed(words, ("brass middle plate", ALL_OF("inner", 3, (100, 300, 500))))
    assert not asks.ok and "outer plate's modulus of 200000 MPa" in asks.asking


def test_a_question_whether_the_plates_are_alike_changes_nothing():
    asks = "Are the outer plates of the same material as the middle plate?"
    raw = {"steps": [step("answer", asks, question=asks, asks="failure")], "question": None, "unread": []}
    out = check_bolted_plan(raw, asks, STEEL_OUT)
    assert not out.ok or all(each["tool"] != "describe" for each in out.steps)


STRONG_MIDDLE = of("steel", "aluminium 7075", "steel")
STRONG_MIDDLE["layout"]["width"], STRONG_MIDDLE["applied"]["load"] = 200.0, 250.0
for _side, _values in (("inner", (200000.0, 900.0, 1200.0)), ("outer", (70000.0, 450.0, 600.0))):
    STRONG_MIDDLE["members"][_side].update(zip(("modulus", "tension_strength", "bearing_strength"), _values, strict=True))


@pytest.mark.parametrize("turned", [", annealed", ", softened", ", welded", ", heat treated", ", clad", " had before", " used to be", " of the last joint", " in joint 2", " of joint B", " on the other wing", ", 2024", " in T3", " when new", " as delivered"])
def test_a_word_after_the_likeness_that_may_turn_it_is_asked_about(turned):
    name = f"outer plates of the same alloy as the middle plate{turned}"
    for written in (name, "outer plates of the same alloy as the middle plate", "outer plates"):  # however much of it the plan's name has
        asks = designed(f"{name}, 1.5 mm thick.", (written, [THIN]), table=STRONG_MIDDLE)
        assert not asks.ok and "ach outer plate's modulus of 70000 MPa, tension strength of 450 MPa and bearing strength of 600 MPa were given for the material it had" in asks.asking, written
    assert planned(f"Make the outer plates 1.5 mm thick, of the same alloy as the middle plate{turned}.", [THIN], table=STRONG_MIDDLE).asking


def test_a_word_of_another_sentence_that_may_turn_the_likeness_is_asked_about():
    name = "outer plates of the same alloy as the middle plate"
    assert designed(f"{name}, 1.5 mm thick. Both are annealed.", (name, [THIN]), table=STRONG_MIDDLE).asking
    assert planned("Make the outer plates 1.5 mm thick, of the same alloy as the middle plate. They are annealed.", [THIN], table=STRONG_MIDDLE).asking


@pytest.mark.parametrize("rest", [", 1.5 mm thick, with a safety factor of 1.5.", " and 1.5 mm thick.", ", each 1.5 mm thick."])
def test_a_size_or_a_load_after_the_likeness_leaves_it_sure(rest):
    name = "outer plates of the same alloy as the middle plate"
    assert load(designed(f"{name}{rest}", (name, [THIN]))) == pytest.approx(216.0)
    assert load(planned(f"Make the {name}{rest}", [THIN], table=STEEL_OUT)) == pytest.approx(216.0)


@pytest.mark.parametrize("words", ["outer plates, same stuff as the middle plate", "outer plates, matched to the middle plate", "outer plates, made as the middle plate is", "outer plates (as the middle plate)", "outer plates; middle plate spec",
                                   "outer plates on the middle plate's data", "outer plates fitted to the middle plate's spec", "outer plates, thickness and alloy as the middle plate", "outer plates, half the thickness of the middle plate and otherwise the same",
                                   "outer plates over the middle plate, same alloy as it", "outer plates bolted to the middle plate, of the same alloy", "outer plates on each side of the middle plate, both of its material", "all three plates alike", "straps of the base metal"])
def test_a_tie_after_a_comma_or_beside_a_size_or_a_place_is_asked_about(words):
    for written in (words, re.split(r"[,;(]", words)[0].strip()):
        assert designed(f"{words}, 1.5 mm thick.", (written, [THIN])).asking, written


def test_a_plate_on_the_others_data_is_asked_about_in_a_change_too():
    assert planned("Make the outer plates 2 mm thick, on the middle plate's data.", [said("members.outer.thickness", 2, "mm")], table=STEEL_OUT).asking


@pytest.mark.parametrize("name", ["outer plates", "outer plates bolted to the middle plate", "outer plates of the same steel, on each side of the middle plate"])
@pytest.mark.parametrize("rest", ["and keep the middle plate at 4 mm", "with the middle plate as it is"])
def test_the_other_plate_kept_as_it_is_asks_nothing(name, rest):
    assert load(designed(f"{name}, 1.5 mm thick, {rest}.", (name, [THIN]))) == pytest.approx(288.0)


@pytest.mark.parametrize("too", [", the middle one likewise.", ". Same for the middle plate.", ", the middle plate too.", ", and the middle plate.", ". Do the middle plate the same way.", ". The middle plate follows.", ", for all three.",
                                 ". The same goes for the middle.", ". The other plate is the same.", ". All three plates are like that."])
def test_the_like_said_of_the_other_plate_and_left_out_of_the_plan_is_asked_about(too):
    values = ALL_OF("outer", 3, (100, 300, 500))
    for asks in (designed(f"brass outer plates 3 mm thick with {BRASS_VALUES}{too}", ("brass outer plates", values)), planned(f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}{too}", values, table=STEEL_OUT)):
        assert not asks.ok and "he middle plate's modulus of 70000 MPa, tension strength of 450 MPa and bearing strength of 600 MPa were given for the material it had" in asks.asking


def test_brass_for_all_three_planned_for_the_outer_plates_is_asked_about():
    assert "he middle plate's modulus" in designed(f"brass for all three, outer 3 mm thick with {BRASS_VALUES}.", ("brass", ALL_OF("outer", 3, (100, 300, 500)))).asking


@pytest.mark.parametrize("rest", [", with the middle plate as it is.", ". Keep the middle plate the same.", ". The middle plate stays the same.", ". Also make the middle plate 5 mm thick.", ", on each side of the middle plate.", ". The middle plate is 4 mm thick.",
                                  ", as wide as the middle plate.", ", with the same middle plate.", ", for the wing skin.", ". Both plates are 200 mm wide.", ". Keep all the bolts the same."])
def test_the_other_plates_size_place_or_staying_as_it_is_asks_nothing_of_it(rest):
    values = ALL_OF("outer", 3, (100, 300, 500))
    assert designed(f"brass outer plates 3 mm thick with {BRASS_VALUES}{rest}", ("brass outer plates", values)).ok
    assert planned(f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}{rest}", values, table=STEEL_OUT).ok


@pytest.mark.parametrize("turned", ["Both come from the last joint.", "It was softened.", "They had it before."])
def test_a_plain_sentence_that_turns_the_likeness_is_asked_about(turned):
    name = "outer plates of the same alloy as the middle plate"
    assert designed(f"{name}, 1.5 mm thick. {turned}", (name, [THIN])).asking


def test_the_same_metal_with_nothing_said_of_which_is_asked_about():
    assert designed("outer plates in the same metal, 1.5 mm thick.", ("outer plates in the same metal", [THIN])).asking


@pytest.mark.parametrize("added", [" at 80 % strength", ", with a strength factor of 0.8", ", at 0.8 of the strength", " but with 300 MPa of strength", ". Their strength is 80 % of it", ". Take half the strength", ". Take 80 % of the strength", ". The strength is 300 MPa", ". No", "? Or not", ", for stiffness",
                                   ", at 0.8", ". My boss wants it hot"])
def test_a_strength_is_copied_only_where_nothing_is_added(added):
    name = "outer plates 1.5 mm thick, of the same alloy as the middle plate"
    for written in (name, "outer plates"):
        assert designed(f"{name}{added}.", (written, [THIN]), table=STRONG_MIDDLE).asking, written
    assert planned(f"Make the {name}{added}.", [THIN], table=STRONG_MIDDLE).asking


@pytest.mark.parametrize("tie", ["The outer plates are of the same alloy as the middle plate.", "Use the middle plate's alloy for the outer plates.", "They are of the same alloy as the middle plate."])
def test_a_likeness_in_a_sentence_of_its_own_after_two_options_is_asked_about(tie):
    for sizes in ("1.5 mm thick or 2 mm thick", "1.5 mm thick, 2 mm thick"):
        assert designed(f"outer plates {sizes}. {tie}", ("outer plates 1.5 mm thick", [THIN]), ("outer plates 2 mm thick" if sizes[10] == "," else "2 mm thick", [said("members.outer.thickness", 2, "mm")])).asking


@pytest.mark.parametrize("too", [", ditto for the middle plate.", ". The middle plate changes the same way.", ", and so is the middle plate.", ", as is the middle plate.", ", the middle one follows suit.", ". Do the same with the middle plate.", ". Use it for the middle plate.", ", the middle plate in sympathy.",
                                 ", similarly the centre.", ". The rest is brass-like.", ", for the lot.", ", across the board.", ". The middle plate is 4 mm thick, same alloy.", ", the middle plate, 4 mm thick, likewise.", ", and the others.", ". Upgrade the middle plate accordingly.", ". The middle plate gets those strengths.", ", and the middle plate, bolts 8 mm.", ". The bolts stay the same and the middle plate follows."])
def test_any_other_word_of_the_other_plate_beside_a_new_material_is_asked_about(too):
    values = ALL_OF("outer", 3, (100, 300, 500))
    for asks in (designed(f"brass outer plates 3 mm thick with {BRASS_VALUES}{too}", ("brass outer plates", values)), planned(f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}{too}", values, table=STEEL_OUT)):
        assert not asks.ok and "he middle plate's modulus of 70000 MPa" in asks.asking


@pytest.mark.parametrize("rest", [". What load does the middle plate carry?", ". Does the middle plate fail first?", ". Keep everything else the same.", ", both 3 mm thick.", ", the middle plate, 4 mm thick.", ". The middle plate is aluminium 7075.", ". The middle plate does not change.", ", with 4 bolts in each row.",
                                  ". The middle plate and the bolts stay the same.", ". Does it fail in the outer plates or the middle plate?", ". All other dimensions stay.", ". The load per bolt matters most.", ", on the same 8 mm bolts."])
def test_a_plain_word_of_the_other_plate_beside_a_new_material_asks_nothing(rest):
    values = ALL_OF("outer", 3, (100, 300, 500))
    asks = planned(f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}{rest}", values, table=STEEL_OUT)
    assert not asks.asking, asks.asking


def test_the_answers_to_the_like_said_of_the_other_plate_are_followed():
    values, change = ALL_OF("outer", 3, (100, 300, 500)), f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}. Same for the middle plate."
    asked = planned(change, values, table=STEEL_OUT).asking
    for answer, right in (("The same as the outer plates.", 300.0), ("the same", 450.0), ("not known", None)):
        plate = after(planned(change, values, answer=answer, asked=asked, table=STEEL_OUT), STEEL_OUT)["table"]["members"]["inner"]
        assert plate.get("tension_strength") == right, answer


@pytest.mark.parametrize("tie", ["in keeping with the middle plate", "taken from the middle plate", "cut from the middle plate's sheet", "as the middle plate", "in the same metal throughout", "after the middle plate"])
def test_a_plain_change_that_ties_a_plate_to_the_other_in_any_words_is_asked_about(tie):
    assert "ach outer plate's modulus" in planned(f"Make the outer plates 1.5 mm thick, {tie}.", [THIN], table=STEEL_OUT).asking


@pytest.mark.parametrize("which", ["the outer plates", "both outer plates", "either outer plate", "the two outer plates", "the straps", "the cover plates"])
def test_the_outer_plates_are_one_part_however_they_are_counted(which):
    five = [said("members.inner.thickness", 5, "mm")]
    out = planned(f"Make the middle plate 5 mm thick, of the same alloy as {which}.", five, table=STEEL_OUT)
    assert out.asking or after(out, STEEL_OUT)["table"]["members"]["inner"]["tension_strength"] == 900.0
    assert not out.asking or "middle plate's modulus of 70000 MPa" in out.asking and "outer" not in out.asking.split("material. ")[-1]


@pytest.mark.parametrize("words, part", [("middle plates", "inner"), ("inner plates", "inner"), ("inner sheets", "inner"), ("main plates", "inner"), ("the plates in the middle", "inner"), ("patch plates", "outer"), ("outer plates", "outer"), ("cover sheets", "outer"), ("doubler plates", "outer")])
def test_a_plural_after_the_word_of_a_side_is_of_that_side_alone(words, part):
    assert material_words.parts_of(words) == {part}


@pytest.mark.parametrize("more", ["Halve the strength at the bolts.", "The strength at the bolts is reduced by a fifth.", "Bearing at the bolts is half of that.", "Corroded at the bolts.", "The bolt holes are damaged.", "Fasteners reduce the strength by a fifth.", "Bolts take 0.7 of it.", "For bolts, use 60 %.",
                                  "They fail at 43500 lbf/in^2 in tension.", "They fail at 43.5 kips/in^2.", "They fail at 300 MN/m^2 in tension.", "They hold 300 N/ mm ^ 2.", "They fail at 300 N/mm**2.", "They fail at 300 N mm^-2.", "They fail at 43500 lbf per in 2.", "They fail at 300 N per mm per mm.", "They fail at 300 N/mm².",
                                  "Tension 43.", "They hold 43.", "They hold 43 in tension.", "They fail at 43 and 60.", "Tension 65 to 70.", "Tension 43, 200 mm wide.", "Tension 43 and 2 rows of bolts.", "Bolts 43.", "Tension nine."])
def test_a_strength_said_with_the_bolts_or_in_any_unit_of_stress_is_asked_about(more):
    name = "outer plates 1.5 mm thick, of the same alloy as the middle plate"
    assert designed(f"{name}. {more}", (name, [THIN]), table=STRONG_MIDDLE).asking
    assert planned(f"Make the outer plates 1.5 mm thick, of the same alloy as the middle plate. {more}", [THIN], table=STRONG_MIDDLE).asking


@pytest.mark.parametrize("more", ["Keep the bolts.", "The bolts stay the same.", "Same bolts.", "Two rows of bolts.", "2 rows of 3.", "Rows: 2.", "2 or 3 rows.", "The bolts are 0.25 in.", "The width is 200 mm and the pitch is 30 mm.", "The bolts are M8.", "The load is 250 N/mm."])
def test_the_bolts_staying_or_a_size_or_load_of_theirs_leaves_the_likeness_plain(more):
    name = "outer plates 1.5 mm thick, of the same alloy as the middle plate"
    assert not designed(f"{name}. {more}", (name, [THIN]), table=STRONG_MIDDLE).asking


@pytest.mark.parametrize("more", ["The plates are the same.", "The plates match.", "Make the middle plate 4 mm thick from it.", "A 4 mm middle plate of it."])
def test_the_other_plate_tied_to_a_new_material_beside_its_size_is_asked_about(more):
    values = ALL_OF("outer", 3, (100, 300, 500))
    sized = [said("members.inner.thickness", 4, "mm")] if "4 mm" in more else []
    assert planned(f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}. {more}", [*values, *sized], table=STEEL_OUT).asking


@pytest.mark.parametrize("more", ["The middle plate gives the metal for them.", "The middle plate was cut to make them.", "The plates are the same."])
def test_a_plate_that_is_the_source_of_the_other_is_asked_about_in_a_design_and_a_change(more):
    assert planned(f"Make the outer plates 2 mm thick. {more}", [said("members.outer.thickness", 2, "mm")], table=STEEL_OUT).asking
    assert designed(f"outer plates 1.5 mm thick. {more}", ("outer plates 1.5 mm thick", [THIN])).asking


@pytest.mark.parametrize("more", ["The middle plate cracked.", "Both plates are 200 mm wide.", "The middle plate is 4 mm thick and it stays."])
def test_a_plain_word_of_the_other_plate_after_a_size_asks_nothing(more):
    assert not planned(f"Make the outer plates 2 mm thick. {more}", [said("members.outer.thickness", 2, "mm")], table=STEEL_OUT).asking


def test_a_bare_number_between_any_two_listed_words_is_never_let_by():
    """Every pair of the words that may stand beside a likeness, with a number between them: it is a size, an inch at the end (which is named as not used), or it asks."""
    listed = ["", *sorted(bolted_planner._BESIDE)]
    for number in ("43", "43.5", "43 and 60", "43 or 60"):
        assert {f"{a} {number} {b}".strip() for a in listed for b in listed if b != "in" and bolted_planner._only_beside(f"{a} {number} {b}")} == set()


@pytest.mark.parametrize("more", [".\nTension 43\nBolts 8 mm", ".\nTension: 43\nPlates 200 mm wide", ". Tension 43 outer plates, 65 middle plate.", ". Two outer plates of 43.", ". Outer plates 43, 200 mm wide.", ". Tension 43 or 200 mm wide.", ". Tension M43."])
def test_a_bare_strength_before_words_of_something_else_is_asked_about(more):
    name = "outer plates 1.5 mm thick, of the same alloy as the middle plate"
    assert designed(f"{name}{more}", (name, [THIN]), table=STRONG_MIDDLE).asking
    assert planned(f"Make the outer plates 1.5 mm thick, of the same alloy as the middle plate{more}", [THIN], table=STRONG_MIDDLE).asking


def test_a_number_that_may_be_a_strength_or_inches_is_named_where_it_is_taken_for_inches():
    name = "outer plates 1.5 mm thick, of the same alloy as the middle plate"
    out = designed(f"{name}. They hold 43 in: tension.", (name, [THIN]), table=STRONG_MIDDLE)
    assert out.asking or any("43 in" in part["quote"] for part in out.unread)


@pytest.mark.parametrize("joiner", ["/", " / ", ",", ", ", " ,", " and ", " or ", " to ", " x ", " by ", " - ", " + ", " ; ", ": ", "\n", " \" ", " & "])
def test_a_bare_number_joined_to_a_size_in_any_way_is_never_part_of_it(joiner):
    for size in ("8 mm bolts", "200 mm wide", "0.25 in bolts"):
        assert not bolted_planner._only_beside(f"tension 43.5{joiner}{size}"), (joiner, size)
    assert bolted_planner._only_beside("1/4 in bolts") and bolted_planner._only_beside("200 mm wide") and bolted_planner._only_beside('3/8" bolts')


@pytest.mark.parametrize("more", ["The middle plate follows whatever the workshop has decided for the parts it sent us at the end of the last long week.", "The plates are the same ones that the workshop sent us at the end of the last long week for the other half of the splice."])
def test_a_long_clause_of_another_part_is_asked_about_and_does_not_send_the_plan_back(more):
    values = ALL_OF("outer", 3, (100, 300, 500))
    out = planned(f"Make the outer plates brass, 3 mm thick with {BRASS_VALUES}. {more}", values, table=STEEL_OUT)
    assert out.asking and not any("80 characters" in reason for reason in out.reasons)


# A part the joint has no name of its own for may be of another material: the word asks wherever the message is more than the load that comes in there.
_OTHER_PARTS = ("lug", "clevis", "flange", "bracket", "rib", "spar", "stringer", "frame")
_LOAD, _INNER, _OUTER = said("applied.load", 250, "N/mm"), said("members.inner.thickness", 5, "mm"), said("members.outer.thickness", 1.5, "mm")


@pytest.mark.parametrize("part", _OTHER_PARTS)
@pytest.mark.parametrize(("change", "stated"), [
    ("Use a low strength {}. The load is 250 N/mm.", _LOAD), ("The load is 250 N/mm on a low strength {}.", _LOAD), ("Use a lower strength {}, 5 mm thick.", _INNER),
    ("The load is 250 N/mm on the {}, a low strength one.", _LOAD), ("The load is 250 N/mm from the {}. It is a low strength one.", _LOAD),
    ("Make the outer plates the same as the {}, 1.5 mm thick.", _OUTER), ("Outer plates 1.5 mm thick, cut from the {}.", _OUTER), ("Swap the {} for a new one, 5 mm.", _INNER),
    ("The {} is 5 mm thick 6061.", _INNER), ("Make the {} titanium. The load is 250 N/mm.", _LOAD)])
def test_a_part_the_joint_does_not_name_may_be_of_another_material(part, change, stated):
    assert planned(change.format(part), [stated]).asking


@pytest.mark.parametrize("part", _OTHER_PARTS)
def test_a_load_and_the_part_it_comes_in_at_name_no_material(part):
    for words in ("And 25 kN from the {} too.", "Now the load is 250 N/mm with a {}.", "It sees another 5 kips at the {}", "25 kN on the {} now", "And 25 kN from the {} too. What load does it fail at?"):
        assert not material_words.named(words.format(part)), words
    for words in ("And 25 kN from the new {} too.", "Now the load is 250 N/mm with a {} of low strength.", "25 kN from the {}, the weak one", "Weak now, 25 kN from the {}", "25 kN from the {}. Does a weaker one hold?",
                  "25 kN from the {}. Is it still 7075?"):
        assert material_words.named(words.format(part)), words


@pytest.mark.parametrize("part", _OTHER_PARTS)
@pytest.mark.parametrize("name", ["outer plates the same as the {}", "outer plates like the {}", "outer plates cut from the {}", "low strength {}s as outer plates"])
def test_a_design_of_another_part_never_takes_the_old_strengths(part, name):
    name = name.format(part)
    sentence = f"Design the splice for 250 N/mm: {name}, 1.5 mm thick."
    table = JOINT | {"layout": JOINT["layout"] | {"width": 200.0}}
    plan = {"steps": [step("design", sentence, cases=[{"name": name, "stated": [_OUTER]}], question=sentence)], "question": None, "unread": []}
    checked = check_bolted_plan(plan, sentence, table)
    if not checked.ok:
        assert checked.asking
        return
    change = checked.steps[-1]["change"]
    with pytest.raises(MissingValues):
        design_bolted(table, change["options"], design_limits(change["held"], table["units"]))


HALVED = {"units": "mm-MPa", "shear": "single", "members": {side: {"material": "metal", "thickness": 5.0, "tension_strength": 500.0, "bearing_strength": 400.0} for side in ("inner", "outer")},
          "bolt": {"diameter": 10.0, "shear_strength": 400.0}, "rows": [{"bolts": 1}], "layout": {"width": 60.0}, "concentration": {"method": "none"}, "applied": {"load": 300.0},
          "worked_from": {f"members.{side}.bearing_strength": "800 MPa / 2" for side in ("inner", "outer")}}


def came_from(found, kind="bearing"):
    return {one["of"]: one.get("from") for one in found["report"]["strengths"] if one["kind"] == kind}


def test_a_strength_that_still_holds_keeps_how_it_was_worked():
    """"The same." made 400 MPa, worked from 800 MPa / 2, a value "as you wrote it", and the yes no longer said that the bolt's was not halved (VR-423)."""
    change, stated = "Both plates are 6061 aluminium now.", [said("members.all.name", "6061 aluminium")]
    asked = planned(change, stated, table=HALVED).asking
    first = after(planned(change, stated, "The same.", asked=asked, table=HALVED), HALVED)
    assert came_from(first) == {"inner": "800 MPa / 2", "outer": "800 MPa / 2"} and came_from(first, "shear") == {"bolt": None}
    later = after(planned("Now the load is 310 N/mm.", [said("applied.load", 310, "N/mm")], table=first["table"]), first["table"])
    assert came_from(later) == came_from(first)
    given = after(planned("Now the plates take 420 MPa in bearing.", [said("members.all.bearing_strength", 420, "MPa")], table=first["table"]), first["table"])
    assert "worked_from" not in given["table"]  # the engineer's own number now


def test_a_patch_of_the_skins_material_has_the_skins_workings():
    skin = {"units": "mm-MPa", "kind": "patch", "members": {"inner": HALVED["members"]["inner"]}, "worked_from": {"members.inner.bearing_strength": "800 MPa / 2"}}
    taken = {entry["path"]: entry for entry in bolted_planner._of_the_skins_material([], [], skin)}
    assert taken["members.outer.bearing_strength"]["from"] == "800 MPa / 2" and "from" not in taken["members.outer.tension_strength"]
    assert _taken_from_skin(skin) and skin["worked_from"] == {f"members.{side}.bearing_strength": "800 MPa / 2" for side in ("inner", "outer")}


HALF_IN = JOINT | {"members": JOINT["members"] | {"inner": JOINT["members"]["inner"] | {"bearing_strength": 300.0}}, "worked_from": {"members.inner.bearing_strength": "600 MPa / 2"}}


def test_a_plate_as_the_other_has_its_workings_too():
    change = "Make the outer plates 3 mm thick, the same as the middle plate."
    stated, answer = [said("members.outer.thickness", 3, "mm")], "The same as the middle plate."
    first = after(planned(change, stated, answer, asked=planned(change, stated, table=HALF_IN).asking, table=HALF_IN), HALF_IN)
    assert came_from(first) == {"inner": "600 MPa / 2", "outer": "600 MPa / 2"} and came_from(first, "tension") == {"inner": None, "outer": None}
    new = [said("members.inner.tension_strength", 900, "MPa"), said("members.inner.bearing_strength", 1200, "MPa")]
    later = after(planned("Now the middle plate takes 900 MPa in tension and 1200 MPa in bearing.", new, table=first["table"]), first["table"])
    assert came_from(later) == {"inner": None, "outer": "600 MPa / 2"}


@pytest.mark.parametrize("name, answer", [("outer plates of the same material as the middle plate", ""), ("outer plates cut from the middle plate", "The same as the middle plate.")])
def test_an_option_as_another_plate_has_its_workings_too(name, answer):
    table = HALF_IN | {"layout": JOINT["layout"] | {"width": 200.0}}
    case = (name, [said("members.outer.thickness", 1.5, "mm")])
    out = designed(f"{name}, 1.5 mm thick.", case, table=table)
    assert bool(out.asking) == bool(answer)
    out = designed(f"{name}, 1.5 mm thick.", case, answer=answer, asked=out.asking, table=table) if answer else out
    assert came_from(after(out, table)) == {"inner": "600 MPa / 2", "outer": "600 MPa / 2"}


ROWS = json.loads((REPO / "tests/fixtures/planner/bolted-rows.json").read_text())["approved"]["bolted"]  # the joint of the question bank, with no strength stated
SWAP = ("Swap the plate in the middle for steel, E 29 Msi.", [said("members.inner.modulus", 29, "Msi")])  # the bank's own question, with "How do the bolts share it now?"


@pytest.mark.parametrize("question", [
    "How do the bolts share it now?", "How do the fasteners share it then?", "Do the bolts share it evenly?", "How evenly do the bolts share it?", "What does the worst bolt carry?", "Do the bolts hold?",
    "Will the bolts take it?", "Can the bolts carry that now?", "Are the bolts ok?", "Do the straps still carry it?", "How does that change the bolt loads?", "How hard does each bolt work now?",
    "Are the end bolts still the worst?", "Do the outer bolts carry more than the inner ones?", "How is it shared among the bolts?", "Is the load on the straps still ok?",
    "How does the load split across the bolts?", "Do the straps carry 3 kip?", "Does each strap hold 3 kip?"])
def test_a_question_of_the_load_in_the_bolts_or_the_straps_is_no_new_material_of_theirs(question):
    assert planned(*SWAP, question=question, asks="bolts", table=ROWS).ok


@pytest.mark.parametrize("question", [
    "Do the bolts share it with the plate?", "What if the bolts share it?", "Will the bolts take it too?", "Would the straps take the same?", "Do the bolts take that one?", "Do the bolts take it from the plate?",
    "How do the straps share it, same alloy?", "How do the bolts share it now that they are steel?", "Do the bolts take the change?", "Do the bolts take 36?", "And the bolts?", "How about the bolts?",
    "Does it hold if we make the straps of it?", "What does it take if we give the straps that?", "Would the straps hold in it?", "How is the load shared if the straps are of it?", "Do the straps hold? They match.",
    "Do the bolts hold? They get it.", "Do the straps hold? All steel.", "They match. Do the straps hold?", "Do the straps hold? Cut from the middle plate.", "Can the straps take it instead?", "Can the bolts share it?", "It is for two. Do the bolts hold?", "Do the bolts hold? 30 Msi.", "Keep the change for the bolts. Do the bolts hold?", "Do the bolts hold? Keep it for the bolts.", "It is 16 Msi. Do the bolts hold?", "The middle plate is one of three in it. Do the straps hold?", "Not only the middle plate. Do the straps hold?", "36. Do the bolts hold?", "Does it hold if we make the straps thicker?",
    "What load does it fail at if we change the straps?", "Does it hold if the straps get two more rows?"])
def test_a_question_that_may_give_the_bolts_or_the_straps_the_material_is_asked_about(question):
    assert planned(*SWAP, question=question, asks="bolts", table=ROWS).asking


def test_the_load_said_as_a_statement_beside_a_new_plate_is_still_asked_about():
    assert planned(f"{SWAP[0]} The bolts share it.", SWAP[1], table=ROWS).asking


GIVES = "steel, E 29 Msi"


@pytest.mark.parametrize("change", ["Swap the middle plate for {m}.", "The middle plate is {m} now.", "Make the middle plate a steel one, 29 Msi.", "Use {m} for the middle plate.", "The middle plate is now made of {m}."])
def test_a_plain_sentence_that_gives_one_plate_its_material_leaves_the_bolts(change):
    assert planned(change.format(m=GIVES), SWAP[1], question="Do the bolts hold?", asks="bolts", table=ROWS).ok


@pytest.mark.parametrize("change", ["Swap the middle plate and the hardware for {m}.", "The middle plate is {m}, and so is the hardware.", "The middle plate is {m}, along with its neighbours.", "The middle plate is {m}, use it for the joint.",
                                    "The middle plate is {m}, a single alloy joint.", "The joint is {m} now, the middle plate first.", "Swap the middle plate, and what it sits between, for {m}.",
                                    "The middle plate is x3 {m}.", "The middle plate is hardware {m}.",
                                    "Swap the middle plate for steel, bolts, E 29 Msi.", "Swap the middle plate for steel; bolts, E 29 Msi."])
@pytest.mark.parametrize("question", ["Do the bolts hold?", "How do the straps share it now?"])
def test_a_sentence_that_may_give_more_than_the_one_plate_its_material_is_asked_about(change, question):
    assert planned(change.format(m=GIVES), SWAP[1], question=question, asks="bolts", table=ROWS).asking


@pytest.mark.parametrize("change", ["Swap the middle plate and the hardware for {m}.", "Swap the middle plate and its neighbours for {m}.", "The middle plate is {m}, and so are the lockbolts.", "The middle plate is {m}, hardware included.",
                                    "The middle plate is {m}, use it for the joint.", "The joint is {m} now, the middle plate first.", "The middle plate is {m}, a single alloy joint.", "The middle plate is {m}, no titanium left.",
                                    "The middle plate is {m}. So is the assembly.", "Swap the middle plate, and what it sits between, for {m}.",
                                    "The middle plate is {m} overall.", "The middle plate is {m}, hardware likewise.", "The middle plate is {m}. Keep the change for the bolts.", "The middle plate is {m}. It holds for the straps.", "Swap the middle plate + studs for {m}.", "The middle plate is 29 Msi now, and so is the hardware.",
                                    "Keep the joint and the middle plate in {m}.", "Same joint, the middle plate and the hardware are {m}.", "Keep the hardware and the middle plate in {m}.", "The middle plate is {m}, the hardware stays in it.",
                                    "The middle plate is {m}, not only with the same hardware."])
def test_a_part_by_a_name_the_joint_has_not_is_asked_about_whatever_the_question(change):
    assert planned(change.format(m=GIVES), SWAP[1], asks="bolts", table=ROWS).asking


@pytest.mark.parametrize("change", ["The supplier sent {m} for the middle plate.", "The middle plate is {m} because of the cost.", "The middle plate is {m} and the holes stay where they are.", "The middle plate is {m} for the wing.",
                                    "The middle plate is {m}, nothing else changes.", "The middle plate is {m} and the joint carries 3000 lbf/in.", "The middle plate of the joint is {m}.", "Swap the middle plate for {m} and keep the rest.",
                                    "The middle plate is {m} and the design factor is 1.5.", "The joint is the same but the middle plate is {m}.", "The middle plate is {m} for the fuselage skin splice.", "The middle plate is {m}. Keep the bolts.",
                                    "Same joint, the middle plate is {m}.", "The same joint, but the middle plate is {m}.", "Take the same joint with the middle plate in {m}.", "Keep the joint as it is but make the middle plate of {m}.",
                                    "For this joint, swap the middle plate for {m}.", "The middle plate is {m}, the hardware stays.", "The middle plate is {m}, same hardware.", "The middle plate is {m}, but the hardware is not.",
                                    "Swap the middle plate for {m}, keep the hardware.", "The middle plate is {m}, washers as before."])
def test_a_sentence_that_says_nothing_of_another_part_beside_the_new_material_asks_nothing(change):
    assert planned(change.format(m=GIVES), SWAP[1], asks="bolts", table=ROWS).ok
