"""Every answer says which joint was worked (ADR-0248), whatever the message's words are, and a number of bolts says what was counted at the holes. Made-up joints, no model."""

import re
from pathlib import Path

import pytest
from test_direct import BOND, BONDED, PEAK_ASK, solved
from test_direct_unread import ASK, JOINT, STATED, WORDS, _joint, answered, counted

from anisotropy_api.direct import SOLVERS, Answer, Direct
from anisotropy_api.direct_taken import GRANTED, GRANTED_BARE

BOLTED, BONDED_JOINT = GRANTED["bolted_joint"], GRANTED["bonded_joint"]
END = " The holes are 36 mm from the end of the plates."
PAGE = Path(__file__).parents[2] / "lib" / "bolted.ts"


def test_every_solver_on_offer_has_its_sentence():
    assert set(GRANTED) == set(SOLVERS)  # a laminate too, from the day it is offered


@pytest.mark.parametrize("fact", ["straight through the middle of the bolts", "applied once", "every bolt in place and whole", "in line behind", "plain shank", "round holes that fit", "one thickness", "plates that touch", "room temperature"])
def test_the_bolted_sentence_says_each_thing_that_was_worked(fact):
    assert fact in BOLTED


def test_the_bolted_page_says_the_same_sentence():
    said = re.search(r'TAKEN_FOR_GRANTED = "([^"]+)"', PAGE.read_text())
    assert said is None or said[1] == BOLTED


@pytest.mark.parametrize("words", ["", *WORDS["not_counted"], "One bolt has failed.", "The load is perpendicular to the plates.", "The bolts of one row sit in the middle between those of the other.", "One bolt carries most of the load."])
def test_a_bolted_answer_says_it_whatever_the_words_are(words):
    out = answered(words)
    if isinstance(out, Answer):
        assert out.text.count(BOLTED) == 1 and out.text.index(BOLTED) < out.text.index("Values used")
    else:
        assert out["refused"]


def test_a_question_with_a_condition_in_it_gets_it_too():
    ask = f"{ASK} at high temperature"
    direct = solved(JOINT.format("").replace(ASK, ask), "bolted_joint", STATED)
    assert BOLTED in direct.reply([{"quote": ask, "rows": ["s1.first_total"]}]).text


def test_a_bonded_answer_has_its_own():
    out = solved(BOND.format(ask=""), "bonded_joint", BONDED).reply([PEAK_ASK])
    assert out.text.count(BONDED_JOINT) == 1 and BOLTED not in out.text


def test_simple_arithmetic_has_one_and_a_reply_with_no_result_none():
    direct = Direct("The total load on the joint is 40 kN and it has 4 bolts. What is the load on each bolt? What does the joint cost?")
    made = direct.step("share", {"total": "40 kN", "count": "4"})
    parts = [{"quote": "What is the load on each bolt", "rows": [made["rows"][0]["id"]]}, {"quote": "What does the joint cost", "cannot": "a price"}]
    out = direct.reply(parts)
    assert isinstance(out, Answer) and out.text.count(GRANTED_BARE) == 1, out
    alone = Direct("What does the joint cost?").reply([{"quote": "What does the joint cost", "cannot": "a price"}])
    assert "Taken for granted" not in alone.text


# ------------------------------------------------------------------------------------------------------------------------ what a number of bolts counts at the holes

def number(end: str = "", entries: str = "", metal: bool = True, load: str = "160 kN", **joint):
    message, stated = _joint(5, 12, 12.5, joint.get("pitch", 50), joint.get("side", 20), 240, 900, 600, wide=joint.get("wide"))
    stated = stated if metal else stated.replace("members.all.material metal; ", "")
    direct, step, ask = counted(message + end, stated + entries, load)
    out = direct.reply([{"quote": ask, **({"rows": ["s2.count"]} if "rows" in step else {"needs": step["id"]})}])
    assert isinstance(out, Answer), out
    return direct, out.text


def _line(text: str, head: str) -> str:
    return next((line for line in text.split("\n") if line.startswith(head)), "")


@pytest.mark.parametrize("metal", [True, False])
def test_a_number_with_no_concentration_counted_says_so_and_why(metal):
    direct, text = number(metal=metal)
    assert direct.rows["s2.count"].value == 4
    assert "with no stress concentration at the holes counted: 4" in text
    assert "more bolts can then be needed" in _line(text, "Assumed here")


def test_a_number_with_the_whole_concentration_counted_names_the_formula_and_why():
    """The same joint with the distance to the plate's end stated: 16 for 4, by the elastic value."""
    direct, text = number(END, "; layout.edge_distance 36 mm")
    said = _line(text, "Assumed here")
    assert direct.rows["s2.count"].value == 16 and "no stress concentration" not in text
    assert "NASA CR-144899" in said and "on the safe side" in said and "because the distance from the holes to the plate's end is stated" in said and "fewer bolts can be enough" in said


def test_a_number_says_all_that_the_joints_own_first_failing_load_says():
    """Four bolts put into the message itself: what that joint's failing load takes for itself is in the number's answer too."""
    for end, entry in (("", ""), (END, "; layout.edge_distance 36 mm")):
        direct, text = number(end, entry)
        n = int(direct.rows["s2.count"].value)
        message, stated = _joint(5, 12, 12.5, 50, 20, 240, 900, 600)
        whole = solved(message.replace("one row of bolts", f"one row of {n} bolts") + end + f" {ASK}?", "bolted_joint", f"{stated}; rows.all.bolts {n}{entry}")
        own = whole.reply([{"quote": ASK, "rows": ["s1.first_total"]}]).text
        for one in _line(own, "Assumed here").partition(": ")[2].rstrip(".").split("; "):
            assert one in _line(text, "Assumed here"), one
        assert _line(own, "Not checked") == _line(text, "Not checked")
        assert ("with no stress concentration at the holes counted" in own) == ("with no stress concentration at the holes counted" in text)


def test_a_width_made_by_the_spacing_alone_is_said():
    assert "a width of 200 mm, 50 mm for each bolt" in _line(number(side=None)[1], "Assumed here")


def test_where_no_number_carries_it_the_most_says_the_same():
    _, text = number(wide=120, pitch=None, load="190 kN")
    assert "no number of bolts carries the load" in text and "with no stress concentration at the holes counted" in text
    assert text.count(BOLTED) == 1 and "more bolts can then be needed" in _line(text, "Assumed here")


# ------------------------------------------------------------------------------------------------------------------------ one plate with the concentration counted, and the other without

IN, OUT = "the plate the load comes in through", "the plate the load leaves through"
FORMULA, VALUE = "NASA CR-144899's formula", "the value stated"
ONE_PLATE = [(f" The holes are 36 mm from the end of {IN}.", "; members.inner.edge_distance 36 mm", IN, OUT, FORMULA, 16),
             (f" The holes are 36 mm from the end of {OUT}.", "; members.outer.edge_distance 36 mm", OUT, IN, FORMULA, 16),
             (f" T{IN[1:]} has a stress concentration of 2.5 at the holes.", "; members.inner.concentration 2.5", IN, OUT, VALUE, 10)]


def _names_each(text: str, said: str, counted_in: str, none_in: str, how: str) -> None:
    assert "with no stress concentration at the holes counted" not in text
    assert f"with the stress concentration at the holes counted in {counted_in} by {how}, and none counted in {none_in}" in said
    assumed = _line(text, "Assumed here")
    assert f"no stress concentration at the holes of {none_in}, as a ductile metal evens it out" in assumed
    assert (f"counted in {counted_in} because the distance from its holes to its end is stated" in assumed) == (how == FORMULA)  # a value stated is its own reason


@pytest.mark.parametrize("metal", [True, False])
@pytest.mark.parametrize("words, entry, counted_in, none_in, how, bolts", ONE_PLATE)
def test_a_number_names_the_plate_whose_concentration_is_counted(words, entry, counted_in, none_in, how, bolts, metal):
    """The bolts come from the concentration in one plate: that none is counted is not said of the joint."""
    direct, text = number(words, entry, metal)
    assert direct.rows["s2.count"].value == bolts
    _names_each(text, _line(text, "Least whole number"), counted_in, none_in, how)


@pytest.mark.parametrize("metal", [True, False])
@pytest.mark.parametrize("words, entry, counted_in, none_in, how, bolts", ONE_PLATE)
def test_the_joints_own_load_names_that_plate_too(words, entry, counted_in, none_in, how, bolts, metal):
    message, stated = _joint(5, 12, 12.5, 50, 20, 240, 900, 600)
    stated = stated if metal else stated.replace("members.all.material metal; ", "")
    whole = solved(message.replace("one row of bolts", f"one row of {bolts} bolts") + words + f" {ASK}?", "bolted_joint", f"{stated}; rows.all.bolts {bolts}{entry}")
    text = whole.reply([{"quote": ASK, "rows": ["s1.first_total"]}]).text
    _names_each(text, _line(text, "Load at which the joint first fails"), counted_in, none_in, how)
