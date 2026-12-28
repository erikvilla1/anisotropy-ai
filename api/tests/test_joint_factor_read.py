"""Which factor of safety a bonded joint's message states, by the one reader of a stated factor (ADR-0184 amendment 50): a range, two numbers or a factor shared out is
asked about and never counted, whatever the plan states, and the answer settles it."""

import re

import pytest
from anisotropy_api import joint_planner as jp
from anisotropy_api.bolted_words import NO_FACTOR, NOT_USED
from anisotropy_api.joint_factor import FACTOR_ASKED
from test_joint_factor import LOAD, LOADED, SF, reasons
from test_joint_words import lap, planned, said, table_of

RANGE = " with a safety factor between 1.5 and 2"


def factor_of(out, before=None):
    return (table_of(out, before).get("safety") or {}).get("factor")


def asks_which(out):
    return not out.ok and not out.steps and out.asking == FACTOR_ASKED and out.ask_now


@pytest.mark.parametrize("words, stated", [
    (RANGE, ("1.5", "2", None)), (" with a factor of safety of 1.5 to 2", ("1.5", "2", None)), (" with a safety factor of 1.5-2", ("1.5", "2", None)),
    (" with a safety factor of 1.5 or 2", ("1.5", "2", None)), (" with a design factor between 1.5 and 2", ("1.5", "2", None)), (" with a safety factor of 1.5 x 1.3", ("1.5", "1.3", None)),
    (" with an FoS of 1.5 each for heat and for the fitting", ("1.5", None)), (" with a safety factor of 1.5 on yield and 2 on ultimate", ("1.5", "2", None)),
    (" with a safety factor of 1.5 and an impact factor of 1.3", ("1.5", None)), (" with a safety factor of 1.5 and 1.2 for vibration", ("1.5", None)), (" with a safety factor of 1.5 and a 20 % overload", ("1.5", None)),
    (" with a safety factor of 2. I mean 3", ("2", "3", None)), (". The safety factor is 1.5. The factor of safety is 2", ("1.5", "2", None)), (" with a safety factor of 0.8", ("0.8", None)),
    (" and needs a factor of 1.5 to 2", ("1.5", "2")), (" and must take 1.5 to 2 times that load", ("1.5", "2")), (" and must take between 1.5 and 2 times that load", ("1.5", "2")),
    (" and we want 1.5 or 2 on it", ("1.5", "2"))])
def test_which_factor_holds_is_asked_and_none_is_counted(words, stated):
    for value in stated:
        assert asks_which(planned(LOADED.format(words), lap(LOAD, *([said(SF, value)] if value else [])), asks="limit")), value


@pytest.mark.parametrize("words, stated, factor", [
    (" with a safety factor of two and a half", "two and a half", 2.5), (" with a safety factor of two and a half", "2.5", 2.5), (" with a safety factor of 3:1", "3:1", 3), (" with a safety factor of 1 1/2", "1 1/2", 1.5),
    (" with a safety factor of at least 1.5", "1.5", 1.5), (" and must take 1.5 times that load", "1.5", 1.5), (". Ultimate factor 1.5", "1.5", 1.5),
    (" and must keep a margin with a factor of safety of 1.5", "1.5", 1.5), (". The safety factor is 2. Use that safety factor of 2 for the load", "2", 2)])
def test_one_factor_is_counted_once_whatever_its_name(words, stated, factor):
    out = planned(LOADED.format(words), lap(LOAD, said(SF, stated)), asks="limit")
    assert factor_of(out) == factor and reasons(out) == []


def test_a_factor_raised_from_the_one_the_joint_has_is_the_new_one():
    held = table_of(planned(LOADED.format(" with a safety factor of 1.5"), lap(LOAD, said(SF, "1.5")), asks="limit"))
    out = planned("Raise the factor of safety from 1.5 to 2. Does it hold?", [said(SF, "2")], held, asks="limit")
    assert factor_of(out, held) == 2 and reasons(out) == []
    assert asks_which(planned("Take a factor of safety from 1.6 to 2. Does it hold?", [said(SF, "2")], held, asks="limit"))
    assert asks_which(planned("Does it hold with a safety factor between 1.5 and 2?", [], held, asks="limit"))


@pytest.mark.parametrize("answer", ["2", "2 please", "use 2", "a factor of safety of 2"])
def test_the_answer_settles_which_factor_holds(answer):
    out = planned(LOADED.format(RANGE), lap(LOAD, said(SF, "2")), asks="limit", asked_back=(FACTOR_ASKED, answer))
    assert factor_of(out) == 2 and reasons(out) == []
    for wrong in ([said(SF, "1.5")], []):  # the plan states another number, or none
        lost = planned(LOADED.format(RANGE), lap(LOAD, *wrong), asks="limit", asked_back=(FACTOR_ASKED, answer))
        assert not lost.ok and "the engineer says that the factor of safety is 2" in " ".join(lost.reasons)


def test_an_answer_of_no_factor_works_the_joint_with_none():
    for stated in ([], [said(SF, "1")]):
        out = planned(LOADED.format(RANGE), lap(LOAD, *stated), asks="limit", asked_back=(FACTOR_ASKED, "none"))
        assert factor_of(out) is None and reasons(out) == []


@pytest.mark.parametrize("answer", ["between 1.5 and 2", "the higher one", "0.5", "2 on yield"])
def test_an_answer_that_is_not_one_number_is_asked_again(answer):
    for value in ("1.5", "2"):
        assert asks_which(planned(LOADED.format(RANGE), lap(LOAD, said(SF, value)), asks="limit", asked_back=(FACTOR_ASKED, answer)))


def test_what_lowers_a_strength_is_not_settled_by_the_answer():
    out = planned(LOADED.format(RANGE + ". A knockdown factor of 0.8 applies"), lap(LOAD, said(SF, "2")), asks="limit", asked_back=(FACTOR_ASKED, "2"))
    assert reasons(out) == [NOT_USED]
    out = planned(LOADED.format(" with a safety factor of 1.5 and 1.2 for vibration"), lap(LOAD, said(SF, "1.5")), asks="limit", asked_back=(FACTOR_ASKED, "1.5"))
    assert reasons(out) == [NO_FACTOR]


@pytest.mark.parametrize("question", ["What is the factor of safety at twice the load?", "What is the factor of safety at 200 N/mm?", "Give the factor of safety at 200 N/mm. Does it hold?", "What is the factor of safety?", "Does it hold with no safety factor?", "The paste is a factor of 2 to 3 stiffer than the film. Does it hold?"])
def test_a_question_for_the_factor_is_not_asked_back(question):
    assert planned(LOADED.replace("{0}. Does it hold?", ". ") + question, lap(LOAD), asks="limit").asking != FACTOR_ASKED


def side_by_side(words):
    ask = LOADED.format("") + " " + words
    steps = [{"tool": "describe", "quote": "Two 3 mm aluminium plates", "args": {"stated": lap(LOAD), "whole": True}},
             {"tool": "cases", "quote": words, "args": {"question": words, "asks": "limit", "stated": [], "cases": [{"name": None, "stated": [said(SF, value)]} for value in ("1.5", "2")]}}]
    return jp.check_joint_plan({"steps": steps, "question": None, "unread": []}, ask, {})


def test_joints_side_by_side_each_hold_their_own_factor():
    out = side_by_side("Compare one with a safety factor of 1.5 and one with a safety factor of 2.")
    assert out.asking != FACTOR_ASKED and out.ok, out.reasons
    assert [case["stated"][0]["value"] for case in out.steps[1]["change"]["cases"]] == [1.5, 2]
    assert asks_which(side_by_side("Compare it with a safety factor between 1.5 and 2."))
    assert re.search("one factor of safety", " ".join(side_by_side("Compare it with a safety factor of 1.5 to 2.").reasons))
