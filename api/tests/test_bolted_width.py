"""Another width for a bolted joint that already has one (ADR-0236 amendment 15): the message is asked which one holds, unless it says that the joint is changed or answers
that question. Plans written by hand; the margins are worked by hand from the width that holds. Every joint and sentence here is our own."""

import pytest

from anisotropy_api import bolted_planner as bp

from test_bolted_planner import plan, said, step

ASK = " Does it carry the load?"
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
ON, OWN = said("applied.width", "80", "mm"), said("layout.width", "80", "mm")
WHICH = "Which width holds for the joint: the 110 mm it has so far, or 80 mm?"
EITHER = "The joint is 110 mm wide so far. Is 80 mm its whole width now, or is the load on each 80 mm of it?"


@pytest.mark.parametrize("sentence, stated, question", [
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, ON, WHOLE], WHICH),
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, ON, said("applied.width_is", "strip")], WHICH),  # planned as a strip's all the same
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, ON], WHICH), ("The load is 8 kN over the joint's whole 80 mm of width.", [KN, OWN], WHICH),
    ("The load is 8 kN over the joint's whole 80 mm of width.", [KN], WHICH),  # and where the plan leaves it out
    ("Now the load is 8 kN on the 80 mm wide joint.", [KN, OWN], WHICH), ("Now the load is 8 kN on the 80 mm wide lap.", [KN, ON], WHICH),
    ("The joint is 80 mm wide.", [OWN], WHICH), ("The plates are 80 mm wide.", [], WHICH), ("The width of the joint is 80 mm.", [OWN], WHICH),
    ("The load is 100 N/mm over the joint's whole 80 mm of width.", [said("applied.load", "100", "N/mm"), ON], WHICH),
    ("The load is now 8 kN, and the joint is 80 mm wide.", [KN, OWN], WHICH), ("The load is 8 kN on the joint's full width of 8 cm.", [KN, said("applied.width", "8", "cm"), WHOLE], WHICH.replace("80 mm", "8 cm")),
    ("The load is 8 kN over 80 mm of width.", [KN, ON], EITHER), ("The load is 8 kN on 80 mm.", [KN, ON], EITHER),
])
def test_another_width_for_the_joint_is_asked_about_whatever_it_is_given_with(sentence, stated, question):
    table, margin = joint()
    assert margin == pytest.approx(net(110))
    assert told(sentence + ASK, stated, table)[0] == question


@pytest.mark.parametrize("answer, stated, width, load", [
    ("80 mm", [KN, ON, WHOLE], 80, None), ("It is 80 mm wide.", [KN, OWN], 80, None), ("80 mm.", [KN, ON, said("applied.width_is", "strip")], 80, None), ("80", [KN, OWN], 80, None),
    ("The new one.", [KN, ON, WHOLE], 80, None), ("80 mm, not 110 mm.", [KN, OWN], 80, None), ("Not 110 mm.", [KN, OWN], 80, None),
    ("110 mm", [KN, ON, WHOLE], 110, None), ("It stays 110 mm.", [KN, said("layout.width", "110", "mm"), ON, WHOLE], 110, None), ("The old one.", [KN, OWN], 110, None),
    ("110 mm.", [KN, said("layout.width", "110", "mm")], 110, None), ("Not 80 mm.", [KN, ON, WHOLE], 110, None),
])
def test_the_answer_is_taken_as_it_is_given_and_not_asked_twice(answer, stated, width, load):
    """The page sends the answer after the message it was asked of."""
    for before in ("The load is 8 kN over the joint's whole 80 mm of width.", "The load is 8 kN on 80 mm."):
        table, _ = joint()
        asked, table, margin = told(f"{before}{ASK} {answer}", stated, table)
        assert asked is None and table["layout"]["width"] == width and margin == pytest.approx(net(width))
        assert set(table["applied"]) == {"force"}


@pytest.mark.parametrize("answer", ["On each strip.", "Each 80 mm of it."])
def test_a_strip_named_in_the_answer_is_a_strip(answer):
    table, _ = joint()
    asked, table, margin = told(f"The load is 8 kN on 80 mm.{ASK} {answer}", [KN, ON, said("applied.width_is", "strip")], table)
    assert asked is None and table["layout"]["width"] == 110 and margin == pytest.approx(net(110, 11000))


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
    table, margin = joint("", " over the joint's whole 80 mm of width", ON, WHOLE, width=None)
    assert table["layout"]["width"] == 80 and table["applied"] == {"force": 8000} and margin == pytest.approx(net(80))


def test_a_joint_in_inches_is_held_against_a_width_in_millimetres():
    table, _ = joint(" 4 in wide", width="4", unit="in")
    assert told("The load is 8 kN over the joint's whole 101.6 mm of width." + ASK, [KN, said("applied.width", "101.6", "mm"), WHOLE], table)[0] is None
    assert told("The load is 8 kN over the joint's whole 80 mm of width." + ASK, [KN, ON, WHOLE], table)[0]
