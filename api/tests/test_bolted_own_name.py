"""A name that the joint holds for a part, said again in a later message, is that part; another material or strength beside it, a swap, or a part made as it is
still asked about, and of the part the words name (ADR-0236 amendment 17)."""

import copy

import pytest
from test_bolted_new_material import JOINT, after, planned, said, step

from anisotropy_api.bolted_planner import check_bolted_plan

INNER, OUTER = "members.inner.", "members.outer."
LOAD, FIVE, THIN = [said("applied.load", 250, "N/mm")], [said(f"{INNER}thickness", 5, "mm")], [said(f"{OUTER}thickness", 1.5, "mm")]
PAIRS = [("lug", "rib"), ("bracket", "lug"), ("spar cap", "strap"), ("aluminium 7075 lug", "steel"), ("rib", "rib")]


def held(inner="lug", outer="rib", bolt=None):
    table = copy.deepcopy(JOINT)
    table["members"]["inner"]["name"], table["members"]["outer"]["name"] = inner, outer
    table["layout"]["width"] = 200.0
    if bolt:
        table["bolt"]["name"] = bolt
    else:
        table["bolt"].pop("name", None)
    return table


def called(name):
    return next((word for word in ("lug", "bracket", "rib") if word in name), name)


def asked_of(out):
    """The parts a question asks the values of."""
    assert out.asking, (out.ok, out.reasons)
    return {part for part, words in {"inner": "he middle plate's", "outer": "ach outer plate's", "bolt": "he bolts'"}.items() if words in out.asking}


def question(words, table, asks="failure"):
    return check_bolted_plan({"steps": [step("answer", words, question=words, asks=asks)], "question": None, "unread": []}, words, table)


@pytest.mark.parametrize("bolt", [None, "titanium"])
@pytest.mark.parametrize("pair", [*PAIRS, ("7075 aluminium", "4130 steel")])
@pytest.mark.parametrize("words", ["Does the {} hold?", "Is the {} strong enough?", "What load does the {} fail at?", "Why does the {} fail first?", "What is the margin of the {}?", "How strong is the {}?"])
def test_a_plain_question_of_a_part_by_its_own_name_is_answered(words, pair, bolt):
    for name in pair:
        assert question(words.format(called(name)), held(*pair, bolt)).ok, name


@pytest.mark.parametrize("words", ["Does the lug or the rib fail first?", "Which fails first, the lug or the bolts?", "Will the ribs survive?"])
def test_a_question_of_two_parts_by_their_names_is_answered(words):
    assert question(words, held()).ok


@pytest.mark.parametrize(("words", "stated", "load"), [
    ("Make the lug 5 mm thick.", FIVE, 360), ("Please make our lug 5 mm.", FIVE, 360), ("Set the lug's thickness to 5 mm.", FIVE, 360), ("Thicken the lug to 5 mm and leave the ribs alone.", FIVE, 360),
    ("The lug takes 300 MPa in tension now.", [said(f"{INNER}tension_strength", 300, "MPa")], 192), ("Make the lug 5 mm thick and the ribs 1.5 mm.", FIVE + THIN, 360),
    ("The load of 250 N/mm goes through the lug.", LOAD, 288), ("Keep the lug as it is. The load is 250 N/mm.", LOAD, 288), ("Ribs 1.5 mm thick, of the same alloy as the lug.", THIN, 216)])
def test_a_size_a_load_a_value_or_that_it_stays_is_taken(words, stated, load):
    table = held()
    assert after(planned(words, stated, table=table), table)["report"]["failure"]["load"] == pytest.approx(load, rel=2e-3)


@pytest.mark.parametrize("pair", PAIRS)
@pytest.mark.parametrize(("words", "stated"), [
    ("Use a low strength {}. The load is 250 N/mm.", LOAD), ("The load is 250 N/mm on a low strength {}.", LOAD), ("Use a weaker {}. The load is 250 N/mm.", LOAD), ("Make the {} titanium. The load is 250 N/mm.", LOAD),
    ("Use a titanium {}, 5 mm thick.", FIVE), ("The {} is 5 mm thick 6061.", FIVE), ("The {} is annealed. The load is 250 N/mm.", LOAD), ("The {} is a spare. The load is 250 N/mm.", LOAD),
    ("Swap the {} for a new one, 5 mm.", FIVE), ("Swap the {} for a 5 mm one.", FIVE), ("Change the {} for a 5 mm one.", FIVE), ("Change the {}. The load is 250 N/mm.", LOAD),
    ("250 N/mm with the {} from the other joint.", LOAD), ("250 N/mm on the {}. It is from the other joint.", LOAD), ("It is from the other joint. 250 N/mm on the {}.", LOAD)])
def test_another_material_or_strength_beside_the_name_or_a_swap_is_asked_about_and_of_that_part(words, stated, pair):
    assert "inner" in (of := asked_of(planned(words.format(called(pair[0])), stated, table=held(*pair)))) and "bolt" not in of
    assert pair[0] == pair[1] or of == {"inner"}


@pytest.mark.parametrize("pair", [("lug", "rib"), ("aluminium 7075 lug", "steel"), ("rib", "rib")])
@pytest.mark.parametrize("words", ["Make the outer plates the same as the {}, 1.5 mm thick.", "Outer plates 1.5 mm thick, cut from the {}.", "Outer plates 1.5 mm, a copy of the {}.", "Outer plates 1.5 mm from the {}.",
                                   "Outer plates 1.5 mm thick, like the {}."])
def test_a_part_made_as_the_named_one_is_asked_about(words, pair):
    assert "outer" in asked_of(planned(words.format(called(pair[0])), THIN, table=held(*pair)))


@pytest.mark.parametrize(("words", "of"), [("The outer plates are lugs now, 1.5 mm.", {"outer"}), ("The outer plates are 1.5 mm lugs now.", {"outer"}), ("The ribs are 1.5 mm lugs now.", {"inner", "outer"}), ("Make the ribs lugs, 1.5 mm thick.", {"inner", "outer"})])
def test_a_part_said_to_be_the_other_one_is_asked_about(words, of):
    assert asked_of(planned(words, THIN, table=held())) == of


@pytest.mark.parametrize(("words", "stated", "of"), [
    ("The outer plates are the 7075 aluminium now, 1.5 mm.", THIN, "outer"), ("Use the 7075 aluminium for the outer plates. The load is 250 N/mm.", LOAD, "outer"), ("Make the 4130 steel 1.5 mm, from the 7075 aluminium.", THIN, "outer"),
    ("Both are the 7075 aluminium. The load is 250 N/mm.", LOAD, "outer"), ("It is the 7075 aluminium everywhere. The load is 250 N/mm.", LOAD, "outer"), ("Use 7075 aluminium. The load is 250 N/mm.", LOAD, "outer"),
    ("The middle one is the 4130 steel, 5 mm.", FIVE, "inner"), ("The 7075 aluminium is now 6061. The load is 250 N/mm.", LOAD, "inner")])
def test_a_material_the_joint_holds_given_to_another_part_is_asked_about(words, stated, of):
    assert of in asked_of(planned(words, stated, table=held("7075 aluminium", "4130 steel")))


def test_the_question_quotes_what_the_engineer_wrote():
    assert "You wrote “cut from the lug”" in planned("Outer plates 1.5 mm thick, cut from the lug.", THIN, table=held()).asking


def designs(words, names, table, stated=lambda size: [said(f"{INNER}thickness", size, "mm")]):
    cases = [{"name": name, "stated": stated(size)} for name, size in names]
    return check_bolted_plan({"steps": [step("design", words, question=words, cases=cases)], "question": None, "unread": []}, words, table)


def test_the_options_of_a_design_and_a_comparison_go_by_the_same_rule():
    assert (out := designs("Which is best, 3 mm lugs or 5 mm lugs?", [("3 mm lugs", 3), ("5 mm lugs", 5)], held())).ok
    assert [option["name"] for option in out.steps[0]["change"]["options"]] == ["3 mm lugs", "5 mm lugs"]
    assert designs("Which is best, 3 mm titanium lugs or 5 mm titanium lugs?", [("3 mm titanium lugs", 3), ("5 mm titanium lugs", 5)], held()).asking
    words = "Compare a lug modulus of 70, 72 and 74 GPa."
    out = check_bolted_plan({"steps": [step("compare", words, question=words, stated=[said(f"{INNER}modulus", value, "GPa") for value in (70, 72, 74)])], "question": None, "unread": []}, words, held())
    assert out.ok and "materials" not in out.steps[0]["change"]


NAMED = [("lug", "rib"), ("clevis", "flange"), ("aluminium 7075", "steel"), ("fitting", "strap")]


@pytest.mark.parametrize("pair", NAMED)
@pytest.mark.parametrize("words", ["The {} is now A 36. The load is 250 N/mm.", "Get the {} in A 36. The load is 250 N/mm.", "The {} is 17 4 now. The load is 250 N/mm.", "The {} is 60 61 now. The load is 250 N/mm.", "The load is 250 N/mm and the {} is 36 now."])
def test_a_material_written_as_a_number_or_with_a_space_is_asked_about_for_a_name_and_for_a_place(words, pair):
    for name, place, part in ((pair[0], "middle plate", "inner"), (pair[1], "outer plates", "outer")):
        assert part in asked_of(planned(words.format(called(name)), LOAD, table=held(*pair))), name
        assert asked_of(planned(words.format(place).replace("plates is", "plates are"), LOAD, table=held(*pair))) == {part}, place


def test_such_a_code_beside_a_size_a_bolt_or_in_a_question_is_asked_about():
    assert asked_of(planned("The outer plates are now A 36, 3 mm thick.", [said(f"{OUTER}thickness", 3, "mm")])) == {"outer"}
    assert asked_of(planned("The lug is 5 mm thick, the rib A 36.", FIVE, table=held())) == {"outer"}
    assert asked_of(question("Does the lug hold in A 36?", held())) == {"inner"}
    assert asked_of(question("Does the middle plate hold in 60 61?", held())) == {"inner"}
    assert asked_of(planned("Use A 36 outer plates. The load is 250 N/mm.", LOAD, table=held())) == {"outer"}
    assert asked_of(planned("The bolts are 12 9 now. The load is 250 N/mm.", LOAD)) == {"bolt"}
    assert designs("Which is best, 3 mm A 36 outer plates or 5 mm A 36 outer plates?", [("3 mm A 36 outer plates", 3), ("5 mm A 36 outer plates", 5)], held(), lambda size: [said(f"{OUTER}thickness", size, "mm")]).asking


@pytest.mark.parametrize("words", ["Does row 2 of the outer plates fail?", "Does the middle plate hold with a factor of 2?", "Does the middle plate hold 1.5 times the load?", "Which of the 2 outer plates carries more?", "What does the middle plate take at bolt 1?",
                                   "Is the margin of the middle plate above 0.2?", "Would a middle plate 5, 6 or 8 mm thick hold?", "Does the lug fail before the 4 bolts?", "Is the middle plate's e/D of 3 enough?", "Would 3, 5 or 6 rows even the bolts out better than the 4 we have?", "Would a lug 5, 6 or 8 mm thick hold?"])
def test_a_number_that_counts_something_is_no_material(words):
    assert question(words, held()).ok


@pytest.mark.parametrize("words", ["What if the rib is a lug?", "What if the ribs are what the lug is?", "Would it hold with a lug for the rib?", "What if we make the rib a lug?", "What if the outer plates are lugs?", "What if both are the lug?"])
def test_a_question_that_makes_one_part_the_other_is_asked_about(words):
    assert "outer" in asked_of(question(words, held()))


ANY = [("the middle plate", (None, None)), ("the lug", ("lug", "rib"))]


@pytest.mark.parametrize(("part", "names"), ANY)
@pytest.mark.parametrize(("words", "path", "new"), [
    ("Change {p} from 4 to 5 mm.", "members.inner.thickness", 5), ("{P} goes from 4 to 5 mm.", "members.inner.thickness", 5), ("{P} is 5 mm, not 4.", "members.inner.thickness", 5),
    ("{P} is 5 mm (was 4).", "members.inner.thickness", 5), ("The thickness of {p} was 4, now 5 mm.", "members.inner.thickness", 5), ("{P} is 5 mm instead of 4.", "members.inner.thickness", 5),
    ("{P} is 5 mm rather than 4 mm.", "members.inner.thickness", 5), ("{P} 4 -> 5 mm.", "members.inner.thickness", 5), ("Reduce {p} from 7 to 5 mm.", "members.inner.thickness", 5),
    ("{P} is 5 mm, it was 6.", "members.inner.thickness", 5), ("The bolt diameter goes from 8 to 10 mm.", "bolt.diameter", 10), ("Change the load on {p} from 300 to 250 N/mm.", "applied.load", 250),
    ("The load on {p} is 250 N/mm instead of 300.", "applied.load", 250)])
def test_the_value_a_size_or_a_load_had_before_is_no_material(words, path, new, part, names):
    out = planned(words.format(p=part, P=part[0].upper() + part[1:]), [said(path, new, "N/mm" if "load" in path else "mm")], table=held(*names))
    assert out.ok, (out.asking, out.reasons)


@pytest.mark.parametrize(("part", "names"), ANY)
@pytest.mark.parametrize("words", ["{P} goes from 4 to 36, 5 mm thick.", "{P} is 5 mm, was 4, now 36.", "{P} is 5 mm, not 36 but 80.", "{P} is 5 mm (was 4), A 36.", "{P} is 5 mm instead of 4, 17 4.",
                                   "{P} goes from 4 to 5 mm and to 36.", "What if {p} was 36, 5 mm thick?", "Change {p} from 4 to 5 mm and the material from 36 to 50.", "Rows 1, 2 and 3 of {p} in 36, 5 mm.",
                                   "{P} is 5 mm, 36 plate.", "{P} from 4 to 5 mm, brass."])
def test_a_code_beside_the_old_value_of_a_size_is_still_asked_about(words, part, names):
    assert planned(words.format(p=part, P=part[0].upper() + part[1:]), FIVE, table=held(*names)).asking


@pytest.mark.parametrize(("part", "names"), ANY)
@pytest.mark.parametrize("words", ["Does {p} fail in row 1 or 3?", "What does {p} see at bolts 1, 2 and 3?", "Is {p} at 0.8 of its strength?", "Does {p} hold with 1 of 3 bolts gone?", "Does {p} hold with 3 rows, or 4?",
                                   "Does {p} hold with a knockdown of 0.8?", "Which bolt carries more, 1 or 3?"])
def test_numbers_of_rows_and_bolts_and_a_share_are_no_material(words, part, names):
    assert question(words.format(p=part), held(*names)).ok


@pytest.mark.parametrize(("part", "names"), ANY)
@pytest.mark.parametrize("code", ["4130", "17 4", "17-4", "D 2", "18/8", "A 36"])
@pytest.mark.parametrize("words", ["Make {p} 5 mm thick, {c}.", "{P} is 5 mm thick {c}.", "{P} is 5 mm thick and {c}.", "{P} is 5 mm / {c}."])
def test_a_code_after_a_size_with_its_unit_is_asked_about(words, code, part, names):
    assert planned(words.format(p=part, P=part[0].upper() + part[1:], c=code), FIVE, table=held(*names)).asking


@pytest.mark.parametrize("words", ["Is the middle plate at 3/4 of its strength?", "Is the middle plate 60/40 loaded?"])
def test_a_fraction_and_a_share_are_no_material(words):
    assert question(words, held(None, None)).ok


FORCE = [said("applied.force", 15, "kN")]


@pytest.mark.parametrize("names", [(None, None), ("rib", "stringer"), ("steel", "aluminium")])
@pytest.mark.parametrize("words", ["Each strap carries 15 kN, the bracket is titanium now.", "The load is 15 kN per bolt and use a cast bracket."])
def test_a_material_of_a_part_the_joint_does_not_know_is_asked_about_for_both_plates(words, names):
    steps = [said("applied.force", "= 2 * 15 kN")] if words.startswith("Each strap") else FORCE  # the load of a strap is carried twice
    assert asked_of(planned(words, steps, table=held(*names))) >= {"inner", "outer"}


@pytest.mark.parametrize("words", ["The 7050 aluminium is titanium now, the straps stay. The load is 250 N/mm.", "The load on the straps is 250 N/mm and the 7050 aluminium is titanium."])
def test_a_part_called_by_its_material_and_given_another_is_the_one_asked_about(words):
    assert "inner" in asked_of(planned(words, LOAD, table=held("7050 aluminium", "15-5PH steel")))


@pytest.mark.parametrize("answer", ["Same as before.", "They stay.", "Those are fine.", "The same values, thanks.", "The strengths stay the same.", "The same.", "Keep them."])
def test_the_ways_to_say_that_the_strengths_hold_end_the_question(answer):
    words, table = "The middle plate is titanium now, 5 mm thick.", held(None, None)
    asked = planned(words, FIVE, table=table).asking
    assert planned(words, FIVE, answer=answer, asked=asked, table=table).ok


@pytest.mark.parametrize("answer", ["Same as the outer plates.", "Those are wrong.", "They stay out.", "The same alloy as before the change."])
def test_an_answer_that_says_something_else_does_not_keep_them(answer):
    words, table = "The middle plate is titanium now, 5 mm thick.", held(None, None)
    asked = planned(words, FIVE, table=table).asking
    out = planned(words, FIVE, answer=answer, asked=asked, table=table)
    assert not out.ok or after(out, table)["table"]["members"]["inner"].get("tension_strength") != table["members"]["inner"]["tension_strength"]


def test_a_grade_told_by_its_strength_is_asked_about_and_a_strength_the_plan_reads_is_not():
    assert planned("The middle plate is 36 ksi plate, 5 mm thick.", FIVE, table=held(None, None)).asking
    assert planned("The middle plate is 300 MPa plate.", [said(f"{INNER}tension_strength", 300, "MPa")], table=held(None, None)).ok
