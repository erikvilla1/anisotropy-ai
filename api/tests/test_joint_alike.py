"""An adherend said to be of the other one's material, and a material said of both (ADR-0184 amendment 49). Plans written by hand; every value is made up."""

import copy

import pytest
from test_joint_new_material import FAILS, JOINT, after, answer, planned, said, step
from test_joint_planner import PATCH_ASK, patch_plan

HELD = copy.deepcopy(JOINT) | {"middle": "load_in"}
HELD["adherends"]["load_in"].update(name="aluminium 7075")
HELD["adherends"]["load_out"].update(name="steel", modulus=200000.0, tension_strength=900.0)
BARE = copy.deepcopy(JOINT)


def beside(name, table=HELD, reply=None, question="", path="steps.1.load_out_thickness"):
    asked = f"What does it carry as it is and with a {name}?"
    cases = [{"name": None, "stated": []}, {"name": name, "stated": [said(path, 3, "mm")]}]
    return planned(f"{asked} {reply or ''}".strip(), step("cases", asked, question=asked, asks="failure", cases=cases), asked=(question, reply) if reply else None, table=table)


def own(out):
    assert out.ok, (out.reasons, out.asking)
    return {entry["path"]: entry["value"] for entry in out.steps[-1]["change"]["cases"][1]["stated"]}


@pytest.mark.parametrize("name", ["3 mm strap of the same material as the middle plate", "3 mm strap in the middle plate's material", "3 mm strap cut from the middle plate's stock"])
def test_a_joint_said_to_be_of_the_other_adherends_material_has_its_values(name):
    values = own(beside(name))
    assert values["adherends.load_out.modulus"] == 70000.0 and values["adherends.load_out.tension_strength"] == 300.0


@pytest.mark.parametrize("name", ["3 mm strap like the middle plate", "3 mm strap matching the middle plate", "3 mm strap not of the same material as the middle plate"])
def test_where_the_words_may_say_it_the_engineer_is_asked(name):
    out = beside(name)
    assert not out.ok and "tension strength of 900 MPa" in out.asking and "the other adherend's" in out.asking
    assert "adherends.load_out.modulus" not in own(beside(name, reply="The same.", question=out.asking))
    assert own(beside(name, reply="The same material as the other adherend.", question=out.asking))["adherends.load_out.tension_strength"] == 300.0


@pytest.mark.parametrize("name", ["3 mm strap", "3 mm strap on each side of the middle plate", "strap 3 mm thick, as thick as the middle plate", "3 mm strap with the same thickness as the middle plate"])
def test_a_size_or_a_place_says_nothing_of_the_material(name):
    assert not any(path.startswith("adherends.") for path in own(beside(name)))


def test_a_change_that_likens_one_to_the_other_is_asked_about():
    change = "Make the strap like the middle plate, 3 mm thick."
    out = planned(f"{change} {FAILS}", step("describe", change, stated=[said("steps.1.load_out_thickness", 3, "mm")], whole=False), answer(), table=HELD)
    assert not out.ok and "tension strength of 900 MPa" in out.asking


@pytest.mark.parametrize("table, both, side", [(HELD, "the middle and the outer plates", "load_out"), (BARE, "the left plate and the right plate", "load_out"), (BARE, "the upper and lower plates", "load_in")])
def test_a_material_said_of_both_adherends_is_asked_for_the_one_the_plan_leaves_out(table, both, side):
    change = f"Make {both} brass, 100 GPa, 500 MPa in tension."
    stated = [said(f"adherends.{side}.modulus", 100, "GPa"), said(f"adherends.{side}.name", "brass"), said(f"adherends.{side}.tension_strength", 500, "MPa")]
    out = planned(f"{change} {FAILS}", step("describe", change, stated=stated, whole=False), answer(), table=table)
    assert not out.ok and "brass" in out.asking and "tension strength" in out.asking


def test_a_materials_name_for_the_strap_is_not_the_adhesives():
    change = "Use a brass strap, 100 GPa, 500 MPa in tension, and the film 0.3 mm thick."
    stated = [said("adherends.load_out.modulus", 100, "GPa"), said("adherends.load_out.name", "brass"), said("adherends.load_out.tension_strength", 500, "MPa"), said("adhesives.1.thickness", 0.3, "mm")]
    assert planned(f"{change} {FAILS}", step("describe", change, stated=stated, whole=False), answer(), table=HELD).ok


def test_a_designs_option_of_the_other_adherends_material_is_chosen_with_its_values():
    """Two outer straps of 0.25 mm plies at 300 MPa carry 150 N/mm a ply: two plies for 300 N/mm, where the steel they were takes one."""
    asked = "How long an overlap carries 300 N/mm with a strap of the same material as the middle plate, laid from 0.25 mm plies?"
    option = {"name": "strap of the same material as the middle plate", "stated": [said("adherends.load_out.ply_thickness", 0.25, "mm")]}
    out = planned(asked, step("design", asked, question=asked, stated=[said("design.load", 300, "N/mm")], cases=[option]), table=HELD)
    assert out.ok, (out.reasons, out.asking)
    found = next(each for each in out.steps if each["tool"] == "design")["change"]["found"]["chosen"]
    assert found["plies"] == 2 and found["load"] == pytest.approx(300, rel=1e-3) and found["first"] == "aluminium 7075 breaking"
    joint = after(out, HELD)["adherends"]["load_out"]
    assert (joint["modulus"], joint["tension_strength"]) == (70000.0, 300.0)


@pytest.mark.parametrize("name, runs", [("patch of the same material as the panel", True), ("the same material as the panel", False), ("patch like the panel", False)])
def test_a_joint_stated_with_a_design_gives_an_option_the_panels_values_or_asks(name, runs):
    glass = [said("adherends.load_out.modulus", "24", "GPa"), said("adherends.load_out.tension_strength", "380", "MPa")]
    asked = PATCH_ASK.replace("either all 0°, 24 GPa and 380 MPa in tension, or half at 45°, 19 GPa and 260 MPa in tension", f"24 GPa and 380 MPa in tension, or a {name}")
    assert asked != PATCH_ASK
    steps = patch_plan(cases=[{"name": "wet layup glass", "stated": glass}, {"name": name, "stated": []}])["steps"]
    out = planned(asked, *steps, table={})
    if not runs:
        assert not out.ok and out.asking
        return
    assert out.ok, (out.reasons, out.asking)
    joint = after(out, {})["adherends"]["load_out"]
    assert (joint["modulus"], joint["tension_strength"], joint["name"]) == (60000.0, 500.0, "carbon panel")


def test_a_modulus_range_of_another_material_is_not_called_by_the_name_of_the_one_before():
    asked = "Which modulus range works for a brass strap, 80 to 120 GPa?"
    path = "adherends.load_out.modulus"
    out = planned(asked, step("compare", asked, question=asked, stated=[said(path, 80, "GPa"), said(path, 120, "GPa")], between=True), table=HELD)
    assert out.ok, (out.reasons, out.asking)
    assert "80 GPa modulus of the load-out part" in out.steps[0]["line"] and "of steel" not in out.steps[0]["line"]


# the middle plate is the stronger one: a strength copied where it should not be reads too high
STRONG = copy.deepcopy(HELD)
STRONG["adherends"] = {"load_in": copy.deepcopy(HELD["adherends"]["load_out"]), "load_out": copy.deepcopy(HELD["adherends"]["load_in"])}
TIES = ["of the same alloy as the middle plate, annealed", "of almost the same alloy as the middle plate", "of the same alloy family as the middle plate", "of the same alloy as the middle plate with a lower strength",
        "of the same alloy as the middle plate had before", "of the same alloy as the middle plate used to be", "of the same alloy as the middle plate of the last joint", "of the same alloy as the middle plate on the other wing",
        "of the same laminate as the middle plate turned 90 degrees", "in the middle plate's alloy, softened"]


def change(words, stated=(), table=STRONG, reply="", asked=None):
    sentence = f"{words} {FAILS} {reply}".strip()
    return planned(sentence, *([step("describe", words, stated=list(stated), whole=False)] if stated else []), answer(), asked=(asked, reply) if asked else None, table=table)


@pytest.mark.parametrize("part", ["outer plates", "outer plate", "straps"])
@pytest.mark.parametrize("tie", TIES)
def test_a_word_beside_the_likeness_is_asked_about_and_the_strong_plates_strength_is_not_taken(tie, part):
    out = change(f"Make the {part} 2 mm thick, {tie}.", [said("steps.1.load_out_thickness", 2, "mm")])
    assert not out.ok and "tension strength of 300 MPa" in out.asking and "900" not in out.asking  # of the plate that is changed, not of the one it is likened to
    same = change(f"Make the {part} 2 mm thick, {tie}.", [said("steps.1.load_out_thickness", 2, "mm")], reply="The same.", asked=out.asking)
    assert after(same, STRONG)["adherends"]["load_out"]["tension_strength"] == 300.0
    beside_it = beside(f"3 mm {part} {tie}", table=STRONG)
    assert not beside_it.ok and "tension strength of 300 MPa" in beside_it.asking


@pytest.mark.parametrize("words", ["The outer plates are not of the same alloy as the middle plate.", "The outer plates cannot be of the same alloy as the middle plate.", "The outer plates are of the same alloy as before.",
                                   "The outer plates are of the same alloy as the ribs.", "Swap the materials of the two plates."])
def test_a_likeness_denied_or_to_something_else_copies_nothing(words):
    assert not change(words).ok


def test_the_plain_likeness_of_plural_plates_copies_the_middle_plates_values():
    out = change("Make the outer plates 2 mm thick, of the same alloy as the middle plate.", [said("steps.1.load_out_thickness", 2, "mm")])
    assert after(out, STRONG)["adherends"]["load_out"]["tension_strength"] == 900.0


@pytest.mark.parametrize("words", ["make the outer plates titanium, 110 GPa and 800 MPa in tension", "change the outer straps to titanium, 110 GPa and 800 MPa in tension"])
def test_a_material_of_the_outer_plates_is_not_asked_of_the_middle_plate(words):
    out = change(f"{words[0].upper()}{words[1:]}.", [said("adherends.load_out.modulus", 110, "GPa"), said("adherends.load_out.tension_strength", 800, "MPa")])
    held = after(out, STRONG)["adherends"]
    assert (held["load_in"]["tension_strength"], held["load_out"]["tension_strength"]) == (900.0, 800.0)


@pytest.mark.parametrize("name", ["3 mm strap, matched to the middle plate", "3 mm strap (as the middle plate)", "3 mm strap, like the middle one"])
def test_words_after_a_comma_or_in_brackets_are_read(name):
    out = beside(name)
    assert not out.ok and out.asking


@pytest.mark.parametrize("words", ["everything else about them is unknown", "nothing else is known", "all else I will give later", "I doubt the same strength applies", "half the same strength"])
def test_only_a_plain_clause_says_that_the_strength_stays(words):
    stated = [said("adherends.load_out.modulus", 45, "GPa")]
    assert not change(f"Make the outer plates 45 GPa, {words}.", stated).ok
    assert "still holds" in change("Make the outer plates 45 GPa, same strength.", stated).steps[0]["line"]


@pytest.mark.parametrize("words", ["Please make both outer plates 2 mm thick and keep everything else the same.", "Make the outer plates 2 mm thick and leave the middle plate as it is.", "Make the outer plates 2 mm thick, half as thick as the middle plate."])
def test_a_change_of_size_alone_asks_nothing(words):
    assert after(change(words, [said("steps.1.load_out_thickness", 2, "mm")]), STRONG)["adherends"] == STRONG["adherends"]
