"""An adherend said to be of the other one's material, and a material said of both (ADR-0184 amendment 49). Plans written by hand; every value is made up."""

import copy
import time

import pytest
from test_joint_new_material import FAILS, JOINT, after, answer, planned, said, step
from test_joint_planner import PATCH_ASK, patch_plan

from anisotropy_api import joint_forms, joint_planner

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
    assert not out.ok and out.asking.startswith("You wrote 100 GPa beside words for both adherends.") and "state it of each" in out.reasons[0]
    left = planned(f"Make {both} brass. {FAILS}", step("describe", f"Make {both} brass.", stated=[stated[1]], whole=False), answer(), table=table)
    assert not left.ok and "brass" in left.asking and "tension strength" in left.asking  # no value is said, and the other's own still have to be asked for


def test_a_materials_name_for_the_strap_is_not_the_adhesives():
    change = "Use a brass strap, 100 GPa, 500 MPa in tension, and the film 0.3 mm thick."
    stated = [said("adherends.load_out.modulus", 100, "GPa"), said("adherends.load_out.name", "brass"), said("adherends.load_out.tension_strength", 500, "MPa"), said("adhesives.1.thickness", 0.3, "mm")]
    assert planned(f"{change} {FAILS}", step("describe", change, stated=stated, whole=False), answer(), table=HELD).ok


def test_a_designs_option_of_the_other_adherends_material_is_chosen_with_its_values():
    """Two outer straps of 0.25 mm plies at 300 MPa carry 150 N/mm a ply: two plies for 300 N/mm, where the steel they were takes one."""
    asked = "How long an overlap carries 300 N/mm with a strap of the same material as the middle plate, laid from 0.25 mm plies?"
    option = {"name": "strap of the same material as the middle plate", "stated": [said("adherends.load_out.ply_thickness", 0.25, "mm")]}
    design = {"steps": [step("design", asked, question=asked, stated=[said("design.load", 300, "N/mm")], cases=[option])], "question": None, "unread": []}
    first = joint_planner.check_joint_plan(design, asked, HELD)
    assert first.question.startswith("Is 300 N/mm the load on the whole joint")  # "with a strap" may be the load of one (amendment 53)
    told = [(first.question, "On the whole joint.")]
    second = joint_planner.check_joint_plan(design, f"{asked} {told[0][1]}", HELD, told)  # and then what the strap is of, asked once as well
    assert not second.ok and second.ask_now and "the other adherend's" in second.asking
    told.append((second.asking, "The same material as the other adherend."))
    out = joint_planner.check_joint_plan(design, " ".join([asked, *(reply for _, reply in told)]), HELD, told)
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
    first = planned(asked, *steps, table={})  # a joint stated in the same message is told in more words than the written forms have: asked, and then taken
    assert not first.ok and (not runs or "the other adherend's" in first.asking)
    reply = "The same material as the other adherend."
    out = planned(f"{asked} {reply}", *steps, asked=(first.asking, reply), table={}) if runs else first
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
    assert not out.ok and "tension strength of 300 MPa" in out.asking.split("If it is")[0] and "900" not in out.asking.split("If it is")[0]  # of the plate that is changed, not of the one it is likened to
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


def alloy(side, modulus=45, strength=500):
    return [said(f"adherends.{side}.modulus", modulus, "GPa"), said(f"adherends.{side}.tension_strength", strength, "MPa")]


@pytest.mark.parametrize("words", ["Make both plates 45 GPa and 500 MPa in tension.", "The plates' modulus is 45 GPa and their tension strength 500 MPa.", "Use 45 GPa and 500 MPa for both plates.", "Both are now 45 GPa, 500 MPa.",
                                   "Both plates are of a new sheet. It has 45 GPa and 500 MPa.", "Make the middle and outer plates 45 GPa, 500 MPa.", "Use 45 GPa and 500 MPa everywhere."])
@pytest.mark.parametrize("side", ["load_in", "load_out"])
def test_a_value_of_both_adherends_that_the_plan_states_of_one_is_asked_about(words, side):
    out = change(words, alloy(side))
    assert not out.ok and "beside words for both adherends" in out.asking and "state it of each" in out.reasons[0]
    both = change(words, [*alloy("load_in"), *alloy("load_out")])
    assert {row["tension_strength"] for row in after(both, STRONG)["adherends"].values()} == {500.0}
    assert not change(words, alloy(side), reply="Both.", asked=out.asking).ok
    only = change(words, alloy(side), reply="The middle one only.", asked=out.asking)
    assert only.ok == (side == "load_in")


@pytest.mark.parametrize("words, side, more", [("Make the outer plates 45 GPa and 500 MPa.", "load_out", ()), ("Make both outer plates 45 GPa and 500 MPa.", "load_out", ()), ("Make the straps 45 GPa and 500 MPa.", "load_out", ()),
                                               ("Of the two plates, make the middle one 45 GPa, 500 MPa.", "load_in", ()), ("Set the middle plate to 45 GPa and 500 MPa and bond the plates with 0.2 mm of adhesive.", "load_in", ()),
                                               ("Make the middle plate 45 GPa and 500 MPa, and both plates 2 mm thick.", "load_in", ("load_in", "load_out"))])
def test_a_value_of_one_adherend_is_not_asked_of_the_other(words, side, more):
    held = after(change(words, [*alloy(side), *(said(f"steps.1.{one}_thickness", 2, "mm") for one in more)]), STRONG)["adherends"]
    assert held[side]["tension_strength"] == 500.0 and sum(row["tension_strength"] == 500.0 for row in held.values()) == 1


def test_a_comparisons_joint_with_a_value_of_both_adherends_has_it_of_both():
    both, one = "both plates at 45 GPa and 500 MPa", "the middle plate alone at 45 GPa and 500 MPa"

    def compared(*cases):
        asked = f"What does it carry {' and '.join(f'with {name}' if name else 'as it is' for name, _ in cases)}?"
        return planned(asked, step("cases", asked, question=asked, asks="failure", cases=[{"name": name, "stated": stated} for name, stated in cases]), table=STRONG)
    out = compared((None, []), (both, alloy("load_in")))
    assert not out.ok and "beside words for both adherends" in out.asking
    assert compared((None, []), (both, [*alloy("load_in"), *alloy("load_out")])).ok
    assert compared((both, [*alloy("load_in"), *alloy("load_out")]), (one, alloy("load_in"))).ok


@pytest.mark.parametrize("side, first, second", [("load_in", "middle plate", "outer plates"), ("load_out", "outer plates", "middle plate")])
def test_a_likeness_to_a_plate_that_changes_itself_never_takes_the_values_it_had(side, first, second):
    words, new = f"Make the {first} titanium, 110 GPa, 800 MPa, and the {second} of the same alloy.", alloy(side, 110, 800)
    out = change(words, new)
    assert not out.ok or {row["tension_strength"] for row in after(out, STRONG)["adherends"].values()} == {800.0}
    both = change(words, [*alloy("load_in", 110, 800), *alloy("load_out", 110, 800)])
    assert {row["tension_strength"] for row in after(both, STRONG)["adherends"].values()} == {800.0}


AFTER = ["at 70 %", ", -30 %", ", 200 MPa", "of joint 2", "in design 1", ", with a lower strength", ", with half the strength", "and with a lower strength", ", with the strength cut by a third", ", the strength 200 MPa",
         ", with holes", ", and a hole in it", "if we need it", "with one side cut out"]
BESIDE = ["Reduce their strength by 30 %.", "They have lost a third of their strength to corrosion.", "Take 60 % of its strength.", "Their yield is 200 MPa.", "They fail at 200 MPa.", "They are full of holes.", "That is wrong.",
          "No, forget that.", "But keep them as now.", "Does it hold at 70 % of that strength?"]


@pytest.mark.parametrize("words", [*(f"Make the outer plates 2 mm thick, of the same alloy as the middle plate{'' if left[0] == ',' else ' '}{left}." for left in AFTER),
                                   *(f"Make the outer plates 2 mm thick, of the same alloy as the middle plate. {left}" for left in BESIDE),
                                   "Make the outer plates 2 mm thick, of ~ the same alloy as the middle plate.", "Make the outer plates 2 mm thick, of the same alloy (?) as the middle plate."])
def test_a_change_with_any_word_number_or_sign_left_over_asks(words):
    out = change(words, [said("steps.1.load_out_thickness", 2, "mm")])
    assert not out.ok and out.asking


@pytest.mark.parametrize("left", AFTER)
def test_a_case_a_design_and_a_reply_with_anything_left_over_ask(left):
    tail = left if left[0] == "," else f" {left}"
    name = "2 mm strap of the same alloy as the middle plate"
    for whole in (name, f"{name}{tail}"):  # the plan's name may leave the rest out
        asked = f"What does it carry as it is and with a {name}{tail}?"
        assert not planned(asked, step("cases", asked, question=asked, asks="failure", cases=[{"name": None, "stated": []}, {"name": whole, "stated": [said("steps.1.load_out_thickness", 2, "mm")]}]), table=STRONG).ok
        design = f"How long an overlap carries 300 N/mm with a strap of the same alloy as the middle plate{tail}?"
        assert not planned(design, step("design", design, question=design, stated=[said("design.load", 300, "N/mm")], cases=[{"name": whole, "stated": [said("adherends.load_out.ply_thickness", 0.25, "mm")]}]), table=STRONG).ok
    words = [said("steps.1.load_out_thickness", 2, "mm")]
    first = change("Make the outer plates 2 mm thick, like the middle plate.", words)
    reply = f"The same material as the other adherend{tail}."
    again = change("Make the outer plates 2 mm thick, like the middle plate.", words, reply=reply, asked=first.asking)
    assert not again.ok or after(again, STRONG)["adherends"]["load_out"].get("tension_strength") != 900.0


@pytest.mark.parametrize("words", ["The outer plates and the middle plate are of the same alloy.", "The outer plates and the middle plate have the same alloy.", "The middle plate and the outer plates are of the same alloy.",
                                   "Make the outer plates and the middle plate of the same alloy. The outer plates are 2 mm thick."])
def test_two_plates_said_to_be_alike_name_no_owner_and_ask(words):
    assert not change(words).ok and not change(words, [said("steps.1.load_out_thickness", 2, "mm")]).ok


@pytest.mark.parametrize("words", ["keep everything else, except the strength", "keep the rest, but not the strength", "everything else the same but a lower strength", "the rest unchanged; the strength is unknown", "keep the rest and drop the strength",
                                   "nothing else changes, apart from the strength", "the same strength, minus 20 %", "same strength, or lower", "keep the strength, but at 60 %", "keep the rest, with 150 MPa strength", "the rest as before, with a new strength"])
def test_a_strength_is_kept_only_where_the_whole_message_says_so(words):
    out = change(f"Make the outer plates 45 GPa, {words}.", [said("adherends.load_out.modulus", 45, "GPa")])
    assert not out.ok or after(out, STRONG)["adherends"]["load_out"].get("tension_strength") != 300.0


@pytest.mark.parametrize("words", ["Make the outer plates 45 GPa and keep the strength.", "Make the outer plates 45 GPa, same strength.", "Make the outer plates 45 GPa. Keep everything else the same.", "Make the outer plates 45 GPa but leave the strengths as they are."])
def test_the_plain_forms_keep_the_strength_and_say_so(words):
    out = change(words, [said("adherends.load_out.modulus", 45, "GPa")])
    assert after(out, STRONG)["adherends"]["load_out"]["tension_strength"] == 300.0 and "still holds" in str(out.steps)


def test_a_comparison_of_thicknesses_names_the_strength_and_its_value():
    asked = "What does it fail at with outer plates to the middle plate's spec, 1.5 mm or 2 mm thick?"
    path = "steps.1.load_out_thickness"
    out = planned(asked, step("compare", asked, question=asked, asks="failure", stated=[said(path, 1.5, "mm"), said(path, 2, "mm")]), table=STRONG)
    assert not out.ok or "tension strength of 300 MPa" in out.steps[0]["line"]
    plain = "What does it fail at with outer plates 1.5 mm or 2 mm thick?"
    out = planned(plain, step("compare", plain, question=plain, asks="failure", stated=[said(path, 1.5, "mm"), said(path, 2, "mm")]), table=STRONG)
    assert out.ok and "tension strength of 300 MPa" in out.steps[0]["line"], (out.asking, out.reasons, out.steps)
    ribs = "What does it carry as it is and with 2 mm straps of the same alloy as the ribs?"
    out = planned(ribs, step("cases", ribs, question=ribs, asks="failure", cases=[{"name": None, "stated": []}, {"name": "2 mm straps", "stated": [said(path, 2, "mm")]}]), table=STRONG)
    assert not out.ok and "tension strength of 300 MPa" in out.asking


@pytest.mark.parametrize("words", ["make the @i " + "2 mm thick, " * 48 + "x", "what load " * 58 + "zz", "keep the rest, " * 38 + "!", "make " + "the " * 140 + "@p", "@i " * 200])
def test_a_long_message_is_read_against_the_forms_at_once(words):
    start = time.perf_counter()
    assert joint_forms.fits(words, []) is None
    assert time.perf_counter() - start < 1


@pytest.mark.parametrize("more", ["same for the other one", "likewise the middle one", "and the same for the middle plate", "for all three"])
def test_a_material_passed_on_to_the_other_plate_in_other_words_is_asked_about(more):
    out = change(f"Make the outer plates titanium, 110 GPa, 800 MPa, {more}.", alloy("load_out", 110, 800))
    assert not out.ok or "tension strength of 900 MPa" in str(out.steps)


THIN = {**STRONG, "steps": [{**STRONG["steps"][0], "load_in_thickness": 1.0, "load_out_thickness": 10.0}]}  # the middle plate governs, so a strength it keeps is the joint's


@pytest.mark.parametrize("words", ["{}, keep their strength.", "{}. Leave their strength unchanged.", "{}. Don't drop their strength.", "{}, same strength.", "{}, 45 GPa.", "{}. Make the middle plate 45 GPa.", "{}. The middle plate is 45 GPa.",
                                   "{}. Make the middle plate of the outer plates' alloy.", "{}. It fails at 500 N/mm.", "{}. It breaks at 500 N/mm.", "{}. It can take 500 N/mm.", "{}?"])
def test_a_likeness_beside_a_form_that_may_contradict_it_and_a_load_that_is_told_ask(words):
    out = change(words.format("Make the outer plates 2 mm thick, of the same alloy as the middle plate"), [said("steps.1.load_out_thickness", 2, "mm")])
    assert not out.ok and out.asking, (out.reasons, out.steps)


@pytest.mark.parametrize("words", ["Make the middle plate 45 GPa. The outer plates are the same strength.", "Make the middle plate 45 GPa. The outer plates at the same strength.", "Make the middle plate 45 GPa, keep the others as they are.",
                                   "Make the middle plate 45 GPa. The others stay the same.", "Make the middle plate 45 GPa. Same strength?", "Make the middle plate 45 GPa. The strength stays the same?", "Make the middle plate 45 GPa. Everything else unchanged?",
                                   "Make the middle plate 45 GPa, no new strength.", "Make the middle plate 45 GPa. Nothing else changes, no new strength."])
def test_a_strength_kept_of_the_other_plate_or_asked_about_is_not_kept(words):
    out = change(words, [alloy("load_in")[0]], table=THIN)
    assert not out.ok and "tension strength of 900 MPa" in out.asking, (out.reasons, out.steps)


@pytest.mark.parametrize("words", ["Make the outer plates 45 GPa, keep their strength. Make the middle plate 45 GPa.", "Make the outer plates 45 GPa. Keep the strength. Make the middle plate 45 GPa.",
                                   *(f"Make both {word} plates 45 GPa, keep everything else." for word in ("annealed", "corroded", "weaker", "brittle", "magnesium"))])
def test_a_strength_kept_of_one_plate_or_beside_a_word_inside_both_plates_is_asked_of_both(words):
    out = change(words, [alloy("load_in")[0], alloy("load_out")[0]], table=THIN)
    assert not out.ok and "tension strength of 900 MPa" in out.asking, (out.reasons, out.steps)


@pytest.mark.parametrize("words", ["Make the middle plate 45 GPa. Make the outer plates 8 mm thick. Keep their strength.", "Make the middle plate 45 GPa. Make the outer plates 8 mm thick. Their strength stays the same.",
                                   "Make the middle plate 45 GPa. The outer plates are 8 mm thick. The rest is as before.", "Make the outer plates 8 mm thick. Make the middle plate 45 GPa. Keep its strength.",
                                   *(f"Make the middle plate 45 GPa. Same strength{end}" for end in ("?!", "!?", " ?", "??", "?."))])
def test_a_strength_kept_after_two_parts_named_apart_or_asked_about_with_other_signs_is_asked(words):
    """Whose "their strength" is cannot be told where two parts are named before it, and "?!" ends a question too: the middle plate's old 900 MPa would govern."""
    out = change(words, [alloy("load_in")[0], *([said("steps.1.load_out_thickness", 8, "mm")] if "8 mm" in words else [])], table=THIN)
    assert not out.ok and "tension strength of 900 MPa" in out.asking, (out.reasons, out.steps)


def test_strengths_kept_after_both_parts_are_changed_one_by_one_are_asked_for():
    out = change("Make the outer plates 45 GPa. Make the middle plate 45 GPa. Keep the strengths.", [alloy("load_in")[0], alloy("load_out")[0]], table=THIN)
    assert not out.ok and "tension strength of 900 MPa" in out.asking, (out.reasons, out.steps)


@pytest.mark.parametrize("words", ["Make both plates 45 GPa, keep their strengths.", "Make both plates 45 GPa. Keep their strengths.", "Make the two plates 45 GPa, keep everything else."])
def test_a_strength_kept_of_both_plates_is_kept_of_both(words):
    out = change(words, [alloy("load_in")[0], alloy("load_out")[0]], table=THIN)
    held = after(out, THIN)["adherends"]
    assert (held["load_in"]["tension_strength"], held["load_out"]["tension_strength"]) == (900.0, 300.0)
