"""Another width for a bolted joint that already has one (ADR-0236 amendment 15): the message is asked for the joint's width and the whole load on it, and only a sentence with both is
worked. Plans written by hand; the margins are worked by hand from what holds. Every joint and sentence here is our own."""

import math
import re

import pytest

from anisotropy_api import bolted_planner as bp

from test_bolted_planner import plan, said, step

ASK = " Does it carry the load?"
OF_ANOTHER = "which may mean another material"  # the question of amendment 16


def checked_with_the_same(raw: dict, sentence: str, table: dict):
    """What the checks make of a message whose words may name another material, once the engineer has answered that the strengths still hold: "clip", "new joint" (amendment 16)."""
    first = bp.check_bolted_plan(raw, sentence, table)
    assert OF_ANOTHER in (first.asking or ""), first
    return bp.check_bolted_plan(raw, f"{sentence} The same.", table, [(first.asking, "The same.")])

JOINT = ("One row of 2 bolts 50 mm apart laps two plates{wide}. Each plate is 3 mm thick, 100 MPa in tension and 900 MPa in bearing, in single shear, with 12 mm bolts of "
         "500 MPa in shear and no stress concentration. The load is 8 kN{load}.")


def told(sentence: str, stated: list, table: dict | None = None):
    """What the checks make of a message: the question asked back, or the joint and its margin."""
    steps = [step("describe", sentence.split(". ")[0].removesuffix(ASK), stated, not table)] if stated else []
    checked = bp.check_bolted_plan(plan(*steps, step("answer", ASK.strip(), question=ASK.strip(), asks="failure")), sentence, table or {})
    if checked.asking:
        assert checked.reasons
        return checked.asking, None, None
    assert not checked.reasons, checked.reasons
    found = bp.worked(table or {}, checked.steps)
    assert found["report"], found["question"]
    return None, found["table"], found["report"]["failure"]["margin"]


def joint(wide: str = " 110 mm wide", load: str = "", *more, width: str | None = "110", unit: str = "mm"):
    stated = [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "2"), said("layout.pitch", "50", "mm"), said("members.all.thickness", "3", "mm"),
              said("members.all.tension_strength", "100", "MPa"), said("members.all.bearing_strength", "900", "MPa"), said("bolt.diameter", "12", "mm"),
              said("bolt.shear_strength", "500", "MPa"), said("concentration.method", "none"), said("applied.force", "8", "kN"), *more]
    if width:
        stated.append(said("layout.width", width, unit))
    asked, table, margin = told(JOINT.format(wide=wide, load=load) + ASK, stated)
    assert asked is None
    return table, margin


def net(width: float, load: float = 8000) -> float:
    return (width - 2 * 12) * 3 * 100 / load - 1


KN, WHOLE = said("applied.force", "8", "kN"), said("applied.width_is", "joint")
NINE, STRIP = said("applied.force", "9", "kN"), said("applied.width_is", "strip")
ON, OWN = said("applied.width", "80", "mm"), said("layout.width", "80", "mm")
WHICH = ('The joint is 110 mm wide so far, and this message gives 80 mm. How wide is the joint, and what is the whole load on it? '
         'Give both in one sentence, like this: "The joint is ... mm wide and carries ... kN in all."')


@pytest.mark.parametrize("sentence, stated, question", [
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, ON, WHOLE], WHICH),
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, ON, said("applied.width_is", "strip")], WHICH),  # planned as a strip's all the same
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, ON], WHICH), ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, OWN], WHICH),
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN], WHICH),  # and where the plan leaves it out
    ("The joint is 80 mm wide.", [OWN], WHICH), ("The plates are 80 mm wide.", [], WHICH), ("The width of the joint is 80 mm.", [OWN], WHICH),
    ("The load is 100 N/mm over the joint's whole 80 mm of width.", [said("applied.load", "100", "N/mm"), ON], WHICH),
    ("The load is 8 kN on the joint's full width of 8 cm.", [KN, said("applied.width", "8", "cm"), WHOLE], WHICH.replace("80 mm", "8 cm")),
    ("The load is 8 kN; the plates measure 80 mm from side to side.", [KN, ON], WHICH), ("The load is 8 kN. The free edges are 80 mm apart.", [KN, ON], WHICH),
    ("The load is 8 kN over 80 mm of width.", [KN, ON], WHICH), ("The load is 8 kN on 80 mm.", [KN, ON], WHICH),
])
def test_another_width_for_the_joint_is_asked_about_whatever_it_is_given_with(sentence, stated, question):
    table, margin = joint()
    assert margin == pytest.approx(net(110))
    assert told(sentence + ASK, stated, table)[0] == question


OTHER = ("The load is 8 kN over the joint's whole 80 mm of width.", "The load is 8 kN on 80 mm.", "The load is 8 kN on the 80 mm wide joint.", "The joint is 80 mm wide.")


@pytest.mark.parametrize("answer, width, load", [
    ("The joint is 110 mm wide and carries 11 kN in all.", 110, 11000), ("The joint is 80 mm wide and carries 8 kN in all.", 80, 8000), ("It is 11 cm wide, and it carries 11,000 N in total.", 110, 11000),
    ("The joint is 110 mm wide. It carries 11 kN in all. Thanks.", 110, 11000), ("Sorry, the joint is 80 mm wide and the whole load on it is 8 kN.", 80, 8000), ("The plates are 80 mm wide and carry a total load of 8 kN. What fails first?", 80, 8000),
    # one more answer comes after those before it, and the last one with both holds
    ("110 mm. The joint is 110 mm wide and carries 11 kN in all.", 110, 11000), ("The joint is 110 mm wide and carries 11 kN in all. The joint is 80 mm wide and carries 8 kN in all.", 80, 8000),
])
def test_an_answer_with_the_width_and_the_whole_load_is_worked_wherever_the_plan_puts_the_numbers(answer, width, load):
    for before in OTHER:
        for stated in ([KN, ON, WHOLE], [KN, OWN], [KN, ON, said("applied.width_is", "strip")], [KN], []):
            table, _ = joint()
            asked, table, margin = told(f"{before}{ASK} {answer}", [] if "8 kN" not in before + answer and KN in stated else stated, table)
            assert asked is None and table["layout"]["width"] == width and table["applied"] == {"force": load} and margin == pytest.approx(net(width, load))


@pytest.mark.parametrize("answer", [
    "80 mm.", "110 mm.", "The joint is 110 mm wide.", "The old one.", "Each 80 mm of it.", "110 mm, 11 kN.", "The joint is 110 mm wide and carries 11 kN.", "The joint is 110 mm wide and carries 11 kN on each strip.", "The joint is not 110 mm wide and carries 11 kN in all.",
    "If the joint is 110 mm wide and carries 11 kN in all.", "The joint is 110 mm wide and carries 11 kN in all?", "The joint is 110 mm wide and carries 11 kN in all. No, that is wrong.", "The joint is 110 mm wide and carries 11 kN in all. What if the load is twice that?",
    "The joint is 110 mm wide and carries 11 kN in all. 80 mm.", "The joint is 110 mm wide and carries 100 N/mm in all.", "The patch is 110 mm wide and carries 11 kN in all.", "The joint is 110 mm wide and each bolt carries 11 kN in all.", "Both.", "Yes."])
def test_any_other_answer_is_asked_the_same_again(answer):
    for before in OTHER[:3]:
        for stated in ([KN, ON, WHOLE], [KN, ON], [KN, OWN], [KN]):
            table, _ = joint()
            assert told(f"{before}{ASK} {answer}", stated, table)[0] == WHICH


def test_what_the_question_was_about_is_not_listed_as_not_used_and_any_other_number_is():
    table, _ = joint()
    answer = "The joint is 110 mm wide and carries 11 kN in all."
    for stated in ([KN, ON], [KN], []):
        for more, listed in (("", []), (" The bolts are 10 mm.", ["10 mm"]), (" There is a second load of 25 kN.", ["25 kN"])):
            sentence = f"The load is 8 kN on 80 mm.{more}{ASK} {answer}"
            steps = [step("describe", "The load is 8 kN on 80 mm", stated, False)] if stated else []
            out = bp.check_bolted_plan(plan(*steps, step("answer", ASK.strip(), question=ASK.strip(), asks="failure")), sentence, table)
            assert not out.reasons and len(out.unread) == len(listed) and all(any(one in part["quote"] for part in out.unread) for one in listed)


def test_a_load_in_all_is_the_whole_joints_where_the_loads_were_counted_on_half_of_it():
    stated = [said("shear", "double"), said("rows.count", "one"), said("rows.all.bolts", "2"), said("layout.pitch", "50", "mm"), said("members.all.thickness", "3", "mm"), said("members.all.tension_strength", "100", "MPa"),
              said("members.all.bearing_strength", "900", "MPa"), said("bolt.diameter", "12", "mm"), said("bolt.shear_strength", "500", "MPa"), said("concentration.method", "none"), said("applied.force", "8", "kN"), said("applied.on", "half"), said("layout.width", "110", "mm")]
    first_message = JOINT.format(wide=" 110 mm wide", load=" on half of the joint").replace("single shear", "double shear") + ASK
    _, table, margin = told(first_message, stated)
    assert table["applied"] == {"force": 16000, "on": "half"}
    asked, table, margin = told(f"The load is 8 kN on 80 mm.{ASK} The joint is 110 mm wide and carries 11 kN in all.", [KN, ON], table)
    assert asked is None and table["applied"] == {"force": 11000} and margin == pytest.approx(net(110, 11000))


def bolts_govern():
    """The same joint of 400 MPa plates and 100 MPa bolts: two bolts carry 22.6 kN at any width that is not very small, so that a narrower joint is no safer guess."""
    more = [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "2"), said("layout.pitch", "50", "mm"), said("members.all.thickness", "3", "mm"), said("members.all.tension_strength", "400", "MPa"),
            said("members.all.bearing_strength", "900", "MPa"), said("bolt.diameter", "12", "mm"), said("bolt.shear_strength", "100", "MPa"), said("concentration.method", "none"), said("applied.force", "8", "kN"), said("layout.width", "110", "mm")]
    text = ("One row of 2 bolts 50 mm apart laps two plates 110 mm wide. Each plate is 3 mm thick, 400 MPa in tension and 900 MPa in bearing, in single shear, with 12 mm bolts of 100 MPa in shear and no stress concentration. The load is 8 kN.")
    return told(text + ASK, more)[1]


@pytest.mark.parametrize("sentence", ["Now the width it acts on is 80 mm. The load is 9 kN.", "The load is 9 kN. Now the loaded width is 80 mm.", "The load is 9 kN. The width it is pulled over is now 80 mm.", "The load is 9 kN over 80 mm, not 110 mm.",
                                      "Make the load 9 kN and the width it acts on 80 mm.", "Change the load to 9 kN on 80 mm.", "Set the loaded width to 80 mm. The load is 9 kN."])
def test_a_change_of_the_width_a_load_is_on_is_no_change_of_the_joint(sentence):
    shear = 2 * math.pi / 4 * 12**2 * 100
    for stated in ([NINE, OWN], [NINE, ON], [NINE, ON, WHOLE], [NINE, ON, STRIP]):
        assert told(sentence + ASK, stated, bolts_govern())[0] == WHICH
        for width, load in ((110, 12.4), (80, 9)):
            asked, table, margin = told(f"{sentence}{ASK} The joint is {width} mm wide and carries {load:g} kN in all.", stated, bolts_govern())
            assert asked is None and table["layout"]["width"] == width and margin == pytest.approx(shear / (load * 1000) - 1)


@pytest.mark.parametrize("sentence, stated, width, load", [
    ("Make the joint 80 mm wide.", [OWN], 80, 8000), ("The joint is now 80 mm wide.", [OWN], 80, 8000), ("What if it is 80 mm wide?", [OWN], 80, 8000), ("Now it is 80 mm wide with 9 kN on it.", [OWN, said("applied.force", "9", "kN")], 80, 9000),
    ("The joint is 80 mm wide, not 110 mm.", [OWN], 80, 8000), ("Make the load 9 kN and the width 80 mm.", [said("applied.force", "9", "kN"), OWN], 80, 9000), ("Correction: the plates are 80 mm wide.", [OWN], 80, 8000),
    # a strip of the joint, and the width it has, are no other width
    ("The load is 8 kN on every 80 mm of width.", [KN, ON, said("applied.width_is", "strip")], 110, 11000), ("The load is 8 kN per 80 mm.", [KN, ON], 110, 11000), ("The load is 8 kN on an 80 mm strip.", [KN, ON], 110, 11000),
    ("The load is 8 kN on 80 mm of its width.", [KN, ON], 110, 11000), ("The load is 9 kN over the joint's whole 110 mm of width.", [said("applied.force", "9", "kN"), said("applied.width", "110", "mm"), WHOLE], 110, 9000),
    ("The load is 9 kN on the 11 cm wide joint.", [said("applied.force", "9", "kN"), said("layout.width", "11", "cm")], 110, 9000), ("The load is 9 kN.", [said("applied.force", "9", "kN")], 110, 9000)])
def test_a_change_that_says_so_and_a_strip_are_not_asked_about(sentence, stated, width, load):
    table, _ = joint()
    asked, table, margin = told(sentence + ASK, stated, table)
    assert asked is None and table["layout"]["width"] == width and margin == pytest.approx(net(width, load))


def test_the_whole_width_of_a_first_message_is_the_joints_and_no_strip():
    for says in (WHOLE, said("applied.width_is", "strip")):  # whatever the plan calls it
        table, margin = joint("", " over the joint's whole 80 mm of width", ON, says, width=None)
        assert table["layout"]["width"] == 80 and table["applied"] == {"force": 8000} and margin == pytest.approx(net(80))


def test_a_joint_in_inches_is_held_against_a_width_in_millimetres():
    table, _ = joint(" 4 in wide", width="4", unit="in")
    assert told("The load is 8 kN over the joint's whole 101.6 mm of width." + ASK, [KN, said("applied.width", "101.6", "mm"), WHOLE], table)[0] is None
    assert told("The load is 8 kN over the joint's whole 80 mm of width." + ASK, [KN, ON, WHOLE], table)[0]


FIRST = ("{row} Each plate is 3 mm thick, 100 MPa in tension and 900 MPa in bearing, in single shear, with 12 mm bolts of 500 MPa in shear and no stress concentration. {load}" + ASK)


def first(row: str, load: str, wide: str, on: str, answer: str = ""):
    stated = [said("shear", "single"), said("rows.count", "one"), said("rows.all.bolts", "2"), said("layout.pitch", "50", "mm"), said("members.all.thickness", "3", "mm"),
              said("members.all.tension_strength", "100", "MPa"), said("members.all.bearing_strength", "900", "MPa"), said("bolt.diameter", "12", "mm"),
              said("bolt.shear_strength", "500", "MPa"), said("concentration.method", "none"), NINE, said("layout.width", wide, "mm"), said("applied.width", on, "mm"), STRIP]
    return told(FIRST.format(row=row, load=load) + answer, stated)


@pytest.mark.parametrize("row", ["One row of 2 bolts 50 mm apart laps two plates 110 mm wide.", "A row of 2 bolts spaced 50 mm in plates 110 mm wide.", "2 bolts 50 mm apart in one row lap two plates 110 mm wide.",
                                 "One row of 2 bolts 50 mm apart joins plates 110 mm wide."])
@pytest.mark.parametrize("load", ["The load is 9 kN on each 50 mm of width.", "The load is 9 kN per 50 mm.", "The load is 9 kN on every 50 mm strip.", "Each 50 mm of width takes 9 kN."])
def test_a_joint_told_whole_is_never_asked_about_and_its_load_stays_on_each_so_much(row, load):
    """The bolts' spacing is the same number as the strip's width, and stands beside the word plates."""
    for answer in ("", " 110 mm.", " The joint is 110 mm wide."):
        asked, table, margin = first(row, load, "110", "50", answer)
        assert asked is None and table["layout"]["width"] == 110 and margin == pytest.approx(net(110, 9000 * 110 / 50))


@pytest.mark.parametrize("load", ["on each 80 mm of width", "per 80 mm", "on an 80 mm wide strip"])
def test_a_strip_as_wide_as_the_joint_takes_all_of_its_load(load):
    for answer in ("", " 80 mm.", " The whole joint."):
        asked, table, margin = first("One row of 2 bolts 50 mm apart laps two plates 80 mm wide.", f"The load is 9 kN {load}.", "80", "80", answer)
        assert asked is None and table["layout"]["width"] == 80 and table["applied"] == {"force": 9000} and margin == pytest.approx(net(80, 9000))


@pytest.mark.parametrize("sentence, stated", [
    ("The plates are a full 5 mm thick. The load is 9 kN.", [NINE, said("members.all.thickness", "5", "mm")]), ("The load is 9 kN, with the whole 60 mm of overlap.", [NINE]), ("The load is 9 kN, with a spacer plate 60 mm wide.", [NINE])])
def test_a_thickness_an_overlap_and_a_spacer_are_no_width_of_the_joint(sentence, stated):
    table, _ = joint()
    asked, table, _ = told(sentence + ASK, stated, table)
    assert asked is None and table["layout"]["width"] == 110


def test_a_load_written_over_its_width_is_on_each_so_much():
    table, _ = joint()
    asked, table, margin = told(f"The load is 9 kN/80 mm.{ASK}", [NINE, ON], table)
    assert asked is None and table["layout"]["width"] == 110 and margin == pytest.approx(net(110, 9000 * 110 / 80))


@pytest.mark.parametrize("sentence", ["Make the joint 80 mm wide. The load is 9 kN.", "The load is 9 kN on each 80 mm of width.", "The load is 9 kN on the joint, 80 mm wide.", "80 mm carries 9 kN.", "The load is 9 kN/80 mm.",
                                      "The load of 9 kN is applied to 80 mm of it."])
def test_a_width_the_plan_leaves_out_is_asked_about_however_plainly_it_is_said(sentence):
    table, _ = joint()
    assert told(sentence + ASK, [NINE], table)[0] == WHICH


@pytest.mark.parametrize("sentence", ["The joint takes 9 kN with 80 mm loaded.", "What if we pull on 80 mm with 9 kN?", "The load introduction is cut to 80 mm. The load is 9 kN."])
def test_a_length_beside_a_load_that_no_step_takes_is_asked_about_whatever_its_words(sentence):
    assert told(sentence + ASK, [NINE], joint()[0])[0] == WHICH


@pytest.mark.parametrize("short", ["The 80 mm was a typo.", "Ignore the 80 mm.", "Not 80 mm."])
def test_the_width_asked_about_said_again_is_not_listed_as_not_used(short):
    def left(sentence):
        return bp.check_bolted_plan(plan(step("answer", ASK.strip(), question=ASK.strip(), asks="failure")), sentence, joint()[0]).unread
    first = "The load is 9 kN on the 80 mm wide joint." + ASK
    assert left(f"{first} {short} The joint is 110 mm wide and carries 9 kN in all.") == []
    # another number, and a strength, stay listed
    assert left(f"{first} 90 mm. The joint is 110 mm wide and carries 9 kN in all.")[0]["quote"] == "90 mm"
    asks = plan(step("answer", ASK.strip(), question=ASK.strip(), asks="failure"))
    assert "12 kN" in checked_with_the_same(asks, f"{first} The rated strength of a clip is 12 kN. The joint is 110 mm wide and carries 9 kN in all.", joint()[0]).unread[0]["quote"]


BOTH = " The joint is 110 mm wide and carries 12 kN in all."


def planned(sentence: str, *steps) -> tuple:
    """The joint a plan leaves, with what its designs and comparisons found."""
    table = joint()[0]
    checked = bp.check_bolted_plan(plan(*steps), sentence, table)
    assert not checked.reasons, checked.reasons
    return checked, bp.worked(table, checked.steps)


@pytest.mark.parametrize("held, cases", [([], None), ([said("design.force", "8", "kN")], None), ([], [{"name": "", "stated": [said("applied.force", "8", "kN")]}]),
                                         ([], [{"name": "", "stated": [said("applied.force", "8", "kN"), said("applied.width", "80", "mm"), said("bolt.diameter", "10", "mm")]}])])
def test_a_design_beside_the_full_sentence_is_held_to_its_load_in_every_option(held, cases):
    # an option that kept the 8 kN read a margin of 2.225 where 1.15 is right on 12 kN
    lay = "Lay out 10 mm bolts for me."
    _, found = planned(f"The load on 80 mm of it is 8 kN. {lay}{BOTH}", step("design", lay, held, question=lay, cases=cases))
    assert found["table"]["applied"] == {"force": 12000.0} and found["table"]["layout"]["width"] == 110.0
    design = next(value for value in found["compared"].values() if value["kind"] == "design")
    assert design["need"]["force"] == 12000.0
    drilled = 10 if found["table"]["bolt"]["diameter"] == 10.0 else 12
    assert found["report"]["failure"]["margin"] == pytest.approx((110 - 2 * drilled) * 300 / 12000 - 1)


def test_a_comparison_and_a_size_beside_the_full_sentence_are_worked_at_its_width_and_load():
    ask = "Which is best, 10, 12 or 14 mm bolts?"
    _, found = planned(f"The load on 80 mm of it is 8 kN. {ask}{BOTH}", step("compare", ask, [said("bolt.diameter", size, "mm") for size in ("10", "12", "14")], question=ask))
    rows = next(iter(found["compared"].values()))["rows"]
    assert [row["failure"]["margin"] for row in rows] == [pytest.approx((110 - 2 * size) * 300 / 12000 - 1) for size in (10, 12, 14)]
    ask = "How many bolts are needed?"
    _, found = planned(f"The load on 80 mm of it is 8 kN. {ask}{BOTH}", step("compare", ask, [said("rows.all.bolts", "needed")], question=ask))
    assert next(iter(found["compared"].values()))["load"] == 12000.0
    # loads are never compared, at any width: the answer says so, and asks for no message that would be refused too
    ask = "Compare 8, 9 and 10 kN on 80 mm of it."
    _, found = planned(ask + BOTH, step("compare", ask[:-1], [said("applied.force", size, "kN") for size in ("8", "9", "10")], question=ask))
    assert "not an input that can be compared" in next(iter(found["compared"].values()))["refused"] and found["report"]["failure"]["margin"] == pytest.approx(1.15)


def test_a_message_that_is_itself_the_full_sentence_is_worked_and_a_strength_may_follow_it():
    sentence = "The joint is 90 mm wide and carries 12 kN in all."
    _, found = planned(sentence, step("describe", sentence, [said("applied.width", "90", "mm"), said("applied.force", "12", "kN")], False))
    assert found["report"]["failure"]["margin"] == pytest.approx((90 - 24) * 300 / 12000 - 1)
    ask = "What end distance is needed?"
    size = step("compare", ask, [said("layout.edge_distance", "needed")], question=ask)
    _, found = planned(f"The load on 80 mm of it is 8 kN. {ask}{BOTH}", size)
    assert found["missing"]
    _, found = planned(f"The load on 80 mm of it is 8 kN. {ask}{BOTH} The shear strength is 60 MPa.", step("describe", "The joint is 110 mm wide", [said("members.all.shear_strength", "60", "MPa")], False), size)
    assert found["table"]["applied"] == {"force": 12000.0} and next(iter(found["compared"].values()))["value"] == pytest.approx(12000 / (2 * 2 * 3 * 60) + 6, rel=1e-3)


@pytest.mark.parametrize("sentence", ["The load is 9 kN on the 3 mm plates.", "The load is 9 kN over the full 3 mm of plate thickness.", "The load on the joint's full 3 mm plates is 9 kN.", "The complete 3 mm plate carries 9 kN."])
def test_how_thick_the_plates_are_is_no_width_of_the_joint(sentence):
    asked, table, margin = told(sentence + ASK, [NINE], joint()[0])
    assert asked is None and table["layout"]["width"] == 110.0 and margin == pytest.approx(net(110, 9000))


@pytest.mark.parametrize("sentence", ["The load is 9 kN on 3 mm of the plate.", "The load is 9 kN per 3 mm.", "The 3 mm wide plates carry 9 kN.", "The load is 9 kN on its width of 3 mm.", "The load is 9 kN on the 4 mm plates."])
def test_a_width_as_big_as_the_plates_thickness_is_still_asked_about(sentence):
    assert told(sentence + ASK, [NINE], joint()[0])[0]


FACTS = ["There is a sideways load of 6 kN.", "A side load of 6 kN acts on it too.", "The bending load is 6 kN.", "The test failed under a load of 6 kN.", "The peak load is 21 kN.", "The dynamic load is 21 kN.", "The ultimate load is 21 kN.", "The gust load is 21 kN.",
         "In a gust, the load is 21 kN.", "The load goes up to 21 kN in a gust.", "The load is 8 kN and 21 kN at the peak.", "The load per row is 21 kN.", "The crack is 6 mm across.", "A slot 20 mm wide is cut in the plate.", "The slot is 20 mm across.", "A 20 mm wide notch sits at the edge.",
         "The washers are 20 mm wide.", "A cut-out 20 mm wide takes away width.", "The plate has a 20 mm wide groove.", "The top plate is 60 mm wide.", "The lower plate is 60 mm wide.", "The plate is 60 mm wide.", "The plates narrow to 60 mm at the bolts.", "The plates taper to 60 mm wide at the bolt row.",
         "The width at the bolts is 60 mm.", "The load is offset by 20 mm across the width.", "The load sits 20 mm off the middle of the width.", "The load is 20 mm from the edge.", "The fastener row is 60 mm wide.", "The plate behind it is 200 mm wide.", "The plates are 60 mm wide at the last bolt.",
         "The plates are 80 mm and 60 mm wide.", "Does it hold 45 kN?", "The load is 45 kN.", "20 mm of the width has no load.", "The clip carries 25 kN."]


@pytest.mark.parametrize("fact", FACTS)
def test_the_full_sentence_hides_no_other_fact_of_the_message(fact):
    number = re.findall(r"\d+", fact)[-1]
    for first, stated in (("Now the load is 8 kN on 80 mm.", [KN, ON]), ("Now the load is 8 kN on 80 mm.", []), ("Now the load is 8 kN on 80 mm.", [said("applied.force", number, "kN")] if "kN" in fact else [said("layout.width", number, "mm")])):
        sentence = f"{first} {fact}{ASK} The joint is 80 mm wide and carries 8 kN in all."
        steps = [step("describe", first.rstrip("."), stated, False)] if stated else []
        out = (checked_with_the_same if "clip" in fact else bp.check_bolted_plan)(plan(*steps, step("answer", ASK.strip(), question=ASK.strip(), asks="failure")), sentence, joint()[0])
        assert not out.reasons and any(number in part["quote"] for part in out.unread), out.unread


@pytest.mark.parametrize("sentence", ["The joint is 80 mm wide and the load is 9 kN.", "The joint is 80 mm wide with a load of 9 kN.", "The width is 80 mm, the load 9 kN.", "Now the load is 9 kN on the 80 mm wide joint.", "The load is now 9 kN, and the joint is 80 mm wide.",
                                      "The load is 9 kN; make the joint 80 mm wide.", "The load is 9 kN. The width is 80 mm."])
def test_a_message_that_states_the_joints_width_and_its_load_is_worked_however_the_plan_puts_it(sentence):
    for stated in ([NINE, OWN], [NINE, ON], [NINE, ON, WHOLE], [NINE, ON, STRIP], [NINE, OWN, STRIP]):
        asked, table, margin = told(sentence + ASK, stated, joint()[0])
        assert asked is None and table["layout"]["width"] == 80.0 and margin == pytest.approx(net(80, 9000))


def test_a_new_joint_with_both_facts_is_asked_about_its_strengths_and_then_worked():
    sentence = "The new joint is 80 mm wide and carries 9 kN in all."
    for stated in ([NINE, OWN], [NINE, ON], [NINE, ON, STRIP]):
        out = checked_with_the_same(plan(step("describe", sentence.rstrip("."), stated, False), step("answer", ASK.strip(), question=ASK.strip(), asks="failure")), sentence + ASK, joint()[0])
        found = bp.worked(joint()[0], out.steps)
        assert found["table"]["layout"]["width"] == 80.0 and found["report"]["failure"]["margin"] == pytest.approx(net(80, 9000))


SAME, GONE = ("The same.", "They still hold.", "Yes."), ("Not known.",)


@pytest.mark.parametrize("answer", [*SAME, *GONE])
@pytest.mark.parametrize("width_first", [True, False])
def test_the_width_is_not_asked_about_again_after_the_answer_about_the_strengths(answer, width_first):
    # the two questions of one message, in either order: the second answer took the first one back, and the width was asked about without end
    full = "The joint is 80 mm wide and carries 8 kN in all."
    sentence = f"The load is 8 kN on 80 mm in titanium.{ASK}"
    raw = plan(step("describe", "The load is 8 kN on 80 mm in titanium", [KN, ON], False), step("answer", ASK.strip(), question=ASK.strip(), asks="failure"))
    of_material = bp.check_bolted_plan(raw, f"{sentence} {full}", joint()[0], [(WHICH, full)]).asking
    assert OF_ANOTHER in of_material
    told = [(WHICH, full), (of_material, answer)] if width_first else [(of_material, answer), (WHICH, full)]
    out = bp.check_bolted_plan(raw, " ".join([sentence, *(text for _, text in told)]), joint()[0], told)
    assert not out.reasons, out.asking
    found = bp.worked(joint()[0], out.steps)
    assert found["table"]["layout"]["width"] == 80.0 and found["table"]["applied"] == {"force": 8000.0}
    assert found["report"]["failure"]["margin"] == pytest.approx(net(80)) if answer in SAME else "tension_strength" not in found["table"]["members"]["inner"]


@pytest.mark.parametrize("answer, right", [("90 MPa in tension, 700 MPa in bearing and 400 MPa in shear.", True), ("The plates have 90 MPa in tension and 700 MPa in bearing; the bolts 400 MPa in shear.", True), ("90 MPa in tension, 700 MPa in bearing and 400 MPa in shear, on 60 mm.", False),
                                           ("90 MPa in tension, 700 MPa in bearing and 400 MPa in shear, at half the load.", False)])
def test_values_given_after_the_sentence_with_both_facts_do_not_take_it_back(answer, right):
    full = "The joint is 80 mm wide and carries 8 kN in all."
    sentence = f"The load is 8 kN on 80 mm in titanium.{ASK} {full}"
    values = [said("members.all.tension_strength", "90", "MPa"), said("members.all.bearing_strength", "700", "MPa"), said("bolt.shear_strength", "400", "MPa")]
    raw = [plan(step("describe", "The load is 8 kN on 80 mm in titanium", [KN, ON, *more], False), step("answer", ASK.strip(), question=ASK.strip(), asks="failure")) for more in ([], values)]
    asked = bp.check_bolted_plan(raw[0], sentence, joint()[0], [(WHICH, full)]).asking
    out = bp.check_bolted_plan(raw[1], f"{sentence} {answer}", joint()[0], [(WHICH, full), (asked, answer)])
    if right:
        assert bp.worked(joint()[0], out.steps)["report"]["failure"]["margin"] == pytest.approx((80 - 24) * 3 * 90 / 8000 - 1)
    else:
        assert "how wide is the joint" in out.asking.lower()


GIVEN = ["Tension 90 MPa, bearing 700 MPa, bolts 400 MPa in shear.", "Titanium: 90 MPa in tension, 700 MPa in bearing, bolts 400 MPa in shear, both sides.", "Ftu 90 MPa, Fbru 700 MPa, bolts Fsu 400 MPa.", "Use 90 MPa in tension, 700 MPa in bearing and 400 MPa in shear for the bolts.",
         "Our data sheet says 90 MPa in tension but 700 MPa in bearing, and 400 MPa in shear for the bolts, thanks", "90 N/mm² in tension, 700 N/mm2 in bearing, 400 newtons per square millimetre in shear.", "The doubler has 90 MPa in tension and 700 MPa in bearing, the bolts 400 MPa in shear."]


@pytest.mark.parametrize("answer", GIVEN)
@pytest.mark.parametrize("width_first", [True, False])
def test_the_strengths_given_in_any_words_do_not_bring_the_width_back(answer, width_first):
    # an answer was known by a short list of words, and each other wording asked for the width and the load a second time
    full = "The joint is 80 mm wide and carries 8 kN in all."
    sentence = f"The load is 8 kN on 80 mm in titanium.{ASK}"
    values = [said("members.all.tension_strength", "90", "MPa"), said("members.all.bearing_strength", "700", "MPa"), said("bolt.shear_strength", "400", "MPa")]
    raw = [plan(step("describe", "The load is 8 kN on 80 mm in titanium", [KN, ON, *more], False), step("answer", ASK.strip(), question=ASK.strip(), asks="failure")) for more in ([], values)]
    of_material = bp.check_bolted_plan(raw[0], f"{sentence} {full}", joint()[0], [(WHICH, full)]).asking
    asked = [(WHICH, full), (of_material, answer)] if width_first else [(of_material, answer), (WHICH, full)]
    whole = f"{sentence} {asked[0][1].rstrip('.')}. {asked[1][1]}"  # as the page puts an answer after the message
    out = bp.check_bolted_plan(raw[1], whole, joint()[0], asked)
    assert not out.reasons, (out.asking, out.reasons)
    found = bp.worked(joint()[0], out.steps)
    assert found["table"]["layout"]["width"] == 80.0 and found["table"]["applied"] == {"force": 8000.0}
    assert found["report"]["failure"]["margin"] == pytest.approx((80 - 24) * 3 * 90 / 8000 - 1)


@pytest.mark.parametrize("load", ["Each bolt takes 3 kN", "One bolt carries 3 kN", "3 kN per bolt", "Every bolt sees 3 kN"])
@pytest.mark.parametrize("wide", ["80", "150"])
@pytest.mark.parametrize("path", ["applied.width", "layout.width"])
def test_a_load_on_one_part_and_on_a_strip_is_asked_for_with_the_width(load, wide, path):
    # "The whole joint." answered whose load it is, and 3 kN on each 150 mm of a joint 110 mm wide was then worked as 2.2 kN
    sentence = f"{load} over a {wide} mm wide strip.{ASK}"
    raw = plan(step("describe", sentence.removesuffix(ASK), [said("applied.force", "3", "kN"), said(path, wide, "mm")], False), step("answer", ASK.strip(), question=ASK.strip(), asks="failure"))
    first = bp.check_bolted_plan(raw, sentence, joint()[0])
    assert first.asking == WHICH.replace("80 mm", f"{wide} mm")
    out = bp.check_bolted_plan(raw, sentence + BOTH, joint()[0], [(first.asking, BOTH.strip())])
    found = bp.worked(joint()[0], out.steps)
    assert not out.reasons and found["table"]["layout"]["width"] == 110.0 and found["table"]["applied"] == {"force": 12000.0}


@pytest.mark.parametrize("answer", ["The same, but the joint is narrower.", "The same. That is on each strip.", "They hold on 90 mm only.", "The same, at twice the load.", "Still 100 MPa, and 90 wide.", "The same, on each bolt.", "They hold, over ninety millimetres.",
                                    "90 MPa in tension, 700 MPa in bearing, each bolt carries 4 kN shear.", "90 MPa in tension, 700 MPa in bearing and 9 kN tension on it.", "90 in tension, 700 in bearing, 2 kip bearing load."])
def test_an_answer_about_the_strengths_that_says_more_leaves_the_width_asked_about(answer):
    full = "The joint is 80 mm wide and carries 8 kN in all."
    sentence = f"The load is 8 kN on 80 mm in titanium.{ASK} {full}"
    raw = plan(step("describe", "The load is 8 kN on 80 mm in titanium", [KN, ON], False), step("answer", ASK.strip(), question=ASK.strip(), asks="failure"))
    asked = bp.check_bolted_plan(raw, sentence, joint()[0], [(WHICH, full)]).asking
    assert "how wide is the joint" in bp.check_bolted_plan(raw, f"{sentence} {answer}", joint()[0], [(WHICH, full), (asked, answer)]).asking.lower()


@pytest.mark.parametrize("more", [", the outer plates cut from the middle plate.", ". The outer plates are brass.", " in titanium.", " with stronger bolts.", ". All plates are alike.", " with outer plates as the middle plate."])
def test_a_layout_at_a_width_that_speaks_of_a_material_is_asked_about(more):
    named = any(word in more for word in ("brass", "titanium", "stronger"))  # after the sentence with both facts the option is gone, and only a named material is asked about, as in "Lay out the bolts, the outer plates cut from the middle plate."
    for wide, after in (("110", ""), *([("150", " The joint is 110 mm wide and carries 12 kN in all.")] if named else [])):
        ask = f"Lay out the bolts for a {wide} mm wide joint{more}"
        out = bp.check_bolted_plan(plan(step("design", ask, [], question=ask, cases=[{"name": "", "stated": [said("layout.width", wide, "mm")]}])), ask + after, joint()[0])
        assert OF_ANOTHER in (out.asking or ""), out


@pytest.mark.parametrize("sentence", ["The joint is 80 mm wide and the load is 9 kN on each strip.", "The joint is 80 mm wide at the bolts and the load is 9 kN.", "The load is 9 kN and the joint is 80 mm wide. The old one.", "The joint is 80 mm wide and the load is 9 kN. The load is 20 kN.",
                                      "The joint is not 80 mm wide and the load is 9 kN.", "The load is 9 kN on 80 mm. The joint is 80 mm wide and the load is 9 kN."])
def test_a_message_with_a_word_more_is_still_asked_about(sentence):
    for stated in ([NINE, OWN], [NINE, ON]):
        assert told(sentence + ASK, stated, joint()[0])[0] == WHICH


def test_a_load_that_was_one_per_width_is_asked_about_where_the_joint_gets_another_width():
    table = told("The load is 9 kN on each 50 mm of width." + ASK, [NINE, said("applied.width", "50", "mm")], joint()[0])[1]
    assert told("The joint is 80 mm wide and the load is 9 kN." + ASK, [NINE, OWN], table)[0] == WHICH


@pytest.mark.parametrize("more", ["That is for one bolt and the shear strength is 60 MPa.", "Forget that load; the shear strength is 60 MPa."])
def test_words_that_take_the_load_back_before_a_strength_are_asked_about(more):
    assert told(f"The load is 8 kN on 80 mm.{ASK} The joint is 110 mm wide and carries 11 kN in all. {more}", [KN, ON], joint()[0])[0] == WHICH


def test_a_design_is_laid_out_at_the_width_asked_for():
    ask = "Lay out the bolts for an 80 mm wide joint that carries 20 kN."
    checked, found = planned(ask, step("design", ask, [said("design.force", "20", "kN")], question=ask, cases=[{"name": "", "stated": [OWN]}]))
    design = next(iter(found["compared"].values()))
    assert found["table"]["layout"]["width"] == design["width"] == 80.0 and "80 mm wide" in checked.steps[0]["line"]
    # two 12 mm bolts leave 56 mm of plate, 16.8 kN; one leaves 68 mm, 20.4 kN
    across, carried = design["chosen"]["across"], design["chosen"]["load"] * 80
    assert carried == pytest.approx((80 - 12 * across) * 300) and design["need"]["met"] == (carried >= 20000)


@pytest.mark.parametrize("ask, cases", [("Lay out the bolts for 80 or 90 mm wide joints.", [{"name": "", "stated": [OWN, said("layout.width", "90", "mm")]}]),
                                        ("Lay out the bolts for 80 or 90 mm wide joints.", [{"name": "80", "stated": [OWN]}, {"name": "90", "stated": [said("layout.width", "90", "mm")]}]),
                                        ("Lay out the bolts for 14 kN over 80 mm.", [{"name": "", "stated": [OWN]}]), ("Lay out the bolts for 14 kN on an 80 mm wide strip.", [{"name": "", "stated": [OWN]}])])
def test_a_design_at_several_widths_or_at_one_in_doubt_is_asked_about(ask, cases):
    laid = step("design", ask, [], question=ask, cases=cases)
    out = bp.check_bolted_plan(plan(laid), ask, joint()[0])
    assert out.asking and "How wide is the joint, and what is the whole load on it?" in out.asking
    _, found = planned(ask + BOTH, laid)
    assert found["table"]["layout"]["width"] == 110.0 and found["table"]["applied"] == {"force": 12000.0}


@pytest.mark.parametrize("ask", ["Lay out the bolts for a joint 200 mm wide at the ends.", "Lay out the bolts for a joint 200 mm wide at the ends that carries 40 kN.", "Lay out the bolts for a 200 mm wide joint at the ends.", "Lay out the bolts for a joint 200 mm wide between the grips.",
                                 "Lay out the bolts for a joint 200 mm wide outside the lap.", "We had a layout for a 200 mm wide joint; lay out the bolts for ours.", "Lay out the bolts for our joint, not for a 200 mm wide joint.", "Do not lay out the bolts for a 200 mm wide joint.",
                                 "Lay out the bolts for a 200 mm wide joint like the old one.", "Lay out the bolts for a 200 mm wide joint or this one.", "Lay out the bolts as in a 200 mm wide joint.", "On a 200 mm wide joint we used three bolts. Lay out the bolts for this one.",
                                 "Lay out the bolts for a 200 mm wide joint, cut to 80 mm at the row.", "Lay out the bolts for a 200 mm wide joint with a 90 mm slot.", "Lay out the bolts for a 200 mm wide joint. That is at the ends.", "Lay out the bolts for a 200 mm wide joint. It narrows at the bolts.",
                                 "Lay out the bolts for a 200 mm wide joint that carries 40 kN at the ends.", "Lay out the bolts for a 200 mm wide joint that carries 40 kN on each strip."])
def test_a_design_width_of_another_place_or_another_joint_is_asked_about(ask):
    held = [said("design.force", "40", "kN")] if "40 kN" in ask else []
    out = bp.check_bolted_plan(plan(step("design", ask, held, question=ask, cases=[{"name": "", "stated": [said("layout.width", "200", "mm")]}])), ask, joint()[0])
    assert out.asking and "How wide is the joint" in out.asking


@pytest.mark.parametrize("ask", ["Lay out the bolts for an 80 mm wide joint.", "Design the bolt layout for a joint 80 mm wide.", "Please lay out the bolts for the 80 mm wide joint with 8 or 10 mm bolts.", "Can you lay out the bolts for me for an 80 mm wide lap to carry 9 kN?",
                                 "Make the joint 80 mm wide and lay out the bolts."])
def test_a_layout_plainly_asked_for_at_a_width_is_laid_out_there(ask):
    sizes = [said("bolt.diameter", size, "mm") for size in ("8", "10")] if "8 or 10" in ask else []
    _, found = planned(ask, step("design", ask.rstrip("."), [NINE | {"path": "design.force"}] if "9 kN" in ask else [], question=ask, cases=[{"name": "", "stated": [OWN, *sizes]}]))
    assert found["table"]["layout"]["width"] == 80.0
