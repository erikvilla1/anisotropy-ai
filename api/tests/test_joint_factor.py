"""A factor of safety stated on a bonded joint is read, kept with the joint and counted, or said to be left out (ADR-0184 amendment 50): the wordings the
bolted joint's reviews found, said of a bond, by the same rule."""

import pytest
from anisotropy_api.bolted_words import NO_FACTOR, NOT_USED
from anisotropy_api.joint_factor import FACTOR_ASKED
from anisotropy_api.joint_planner import described, make_joint_plan
from anisotropy_engine.joint import joint_from_dict, joint_report
from test_joint_words import FAILS, LAP, lap, planned, said, table_of

SF = "safety.factor"
LOADED = LAP + "It carries 200 N/mm{0}. Does it hold?"
LOAD = said("applied.load", 200, "N/mm")


def reasons(out):
    assert out.ok, out.reasons
    return [part["reason"] for part in out.unread]


@pytest.mark.parametrize("words, stated, factor", [
    (", with a safety factor of 1.6", "1.6", 1.6), (" with FoS = 1.6", "1.6", 1.6), (" (SF: 1.6)", "1.6", 1.6), (" and needs a 1.6 FoS", "1.6", 1.6), (" and must have a safety factor of two", "two", 2.0),
    (" and must have a safety factor of two", "2", 2.0), (" and needs a safety factor of 160 %", "160 %", 1.6), (" and needs a 2:1 safety factor", "2:1", 2.0), (" and needs a 1.6x safety factor", "1.6x", 1.6),
    (" and needs a factor of 1.6", "1.6", 1.6), (" with a design factor of 1.6", "1.6", 1.6), (" and must take 1.6 times that load", "1.6", 1.6), (" and must take twice that", "2", 2.0),
    (" and must hold at 160 % of that", "1.6", 1.6), ("; a margin of safety of at least 0.6 is required", "1.6", 1.6), (" and we want 1.6 on it", "1.6", 1.6), (" with a safety factor of 1.6 to 1", "1.6", 1.6),
    (". Safety factor 2, two adhesives are on offer later", "2", 2.0)])
def test_a_factor_is_kept_with_the_joint_and_counted_or_said_to_be_left_out(words, stated, factor):
    ask = LOADED.format(words)
    out = planned(ask, lap(LOAD, said(SF, stated)), asks="limit")
    assert reasons(out) == [] and table_of(out)["safety"] == {"factor": factor}
    report = joint_report(joint_from_dict(table_of(out)))
    assert report["safety"]["factor"] == factor and report["safety"]["needs"] == pytest.approx(200 * factor)
    assert reasons(planned(ask, lap(LOAD), asks="limit")) == [NO_FACTOR]


@pytest.mark.parametrize("question", ["What is the margin of safety with a factor of safety of 1.5?", "What is the largest load it can carry with a factor of safety of 1.5?",
                                      "What is the allowable load with a factor of safety of 1.5?", "Will the bond hold with a factor of safety of 1.5?"])
def test_a_factor_in_the_question_is_the_joints_too(question):
    ask = LOADED.replace("{0}. Does it hold?", ". ") + question
    out = planned(ask, lap(LOAD, said(SF, "1.5")), asks="limit")
    assert reasons(out) == [] and table_of(out)["safety"] == {"factor": 1.5}
    assert reasons(planned(ask, lap(LOAD), asks="limit")) == [NO_FACTOR]


@pytest.mark.parametrize("words", [
    ". Keep the utilisation under 0.7", ". We want 2 on it", ". It must hold double", ". It must hold twice the joint's load", ". It must hold double the bond load", " with 60 % in hand", ". It has to survive x1.5", ". Keep our standard safety factor",
    ". It sees 5 g",
    ". It must hold 1.5 design loads", ". It must hold 2 ultimate loads", ". It must hold 1.5 limit loads", ". It must hold 1.5 joint loads", ". It must hold 2 joint loads", ". It must hold 1.5 its design values",
    ". It must hold 2 its design values", " (design case 1.5)", ". It is made in 1 step and 1.5 on the load", ". It is made in 1 step and 2 on the load", ". It must hold 2 loads",
    ". It must hold 2 design loads without joint failure", ". It must hold one and a half design loads", ". It must hold 1.5 design-loads", ". Size it for 2 limit loads"])
def test_what_may_be_a_factor_and_is_not_counted_is_said(words):
    assert reasons(planned(LOADED.format(words), lap(LOAD), asks="limit")) == [NO_FACTOR]


@pytest.mark.parametrize("words", [
    ". Poisson's ratio is 0.33 for the plates and 0.38 for the paste", ". The two plates are clean", ". Answer in 3 significant figures", ". It is the 2nd joint of 4 joints", ". Both of the 2 faces are primed", ". nu12 = 0.3", ". It is bonded over one quarter of its width",
    ". See figure 1.5", ". This is problem 2.4 of the set", ". There are 2 load cases", ". The 2 strengths are typical values", ". These are 3 measured values", ". The film is in 2 layers", ". The plates run on for 4.5 overlap lengths", ". It is step 1 of 3",
    ". The 2 plate lengths are equal", ". The two failure loads are asked for later", ". The 2 aluminium plates are primed"])
def test_a_number_that_counts_or_names_is_no_factor(words):
    assert NO_FACTOR not in reasons(planned(LOADED.format(words), lap(LOAD), asks="limit"))


def test_a_count_of_the_same_size_never_uses_the_factor_up():
    """Two adhesives and a factor of two: the plan that states the count alone has not stated the factor."""
    ask = LAP + "A second paste is 0.2 mm thick, G = 900 MPa, 30 MPa in shear. It carries 200 N/mm with a factor of safety of 2. Does it hold?"
    entries = lap(LOAD, said("adhesives.count", 2), said("adhesives.2.shear_modulus", 900, "MPa"), said("adhesives.2.thickness", 0.2, "mm"), said("adhesives.2.shear_strength", 30, "MPa"))
    assert NO_FACTOR in reasons(planned(ask, entries, asks="limit"))
    assert NO_FACTOR not in reasons(planned(ask, [*entries, said(SF, 2)], asks="limit"))


def test_a_value_of_the_joint_never_stands_for_another_number():
    """The strain past yield, 0.4, is written once: the 40 % that is taken off later is not it."""
    assert reasons(planned(LOADED.format(". Take 40 % off for heat"), lap(LOAD), asks="limit")) == [NOT_USED]


@pytest.mark.parametrize("words", [
    ". The shear strength is reduced by 20 %", ". Its strength is factored by 0.8", ". Hot and wet it keeps 80 % of its strength", ". The glue loses a fifth of its strength in water", ". Halve the strength", ". Halving its strength for heat is our rule",
    ". Only half remains when hot", ". Derate it by 40 %", ". It loses fifty percent when hot", ". A knockdown factor of 0.8 applies", ". The knockdown is 1.2", ". We use a wet knockdown", ". Use no more than two thirds of its strength",
    ". The shear modulus is reduced by 20 % when hot", ". A scatter factor of 3 is usual here", ". It must hold 1.5 adhesive strengths", ". It must reach 1.5 strengths"])
def test_what_lowers_a_strength_is_no_factor_that_a_later_one_settles(words):
    """The plan uses the strength whole. "State the factor of safety" would end the line with the strength as high as it was."""
    assert reasons(planned(LOADED.format(words), lap(LOAD), asks="limit")) == [NOT_USED]
    assert reasons(planned(LOADED.format(" with a safety factor of 1.3" + words), lap(LOAD, said(SF, "1.3")), asks="limit")) == [NOT_USED]


def test_a_strength_the_plan_lowers_is_counted():
    ask = LOADED.format(". Its shear strength is factored by 0.8")
    entries = [entry for entry in lap(LOAD) if entry["path"] != "adhesives.1.shear_strength"]
    out = planned(ask, [*entries, said("adhesives.1.shear_strength", "= 35 MPa * 0.8")], asks="limit")
    assert reasons(out) == [] and table_of(out)["adhesives"][0]["shear_strength"] == pytest.approx(28)


def test_a_size_that_is_halved_lowers_no_strength():
    assert reasons(planned(LOADED.format(". We may halve the overlap later"), lap(LOAD), asks="limit")) == []


def test_a_factor_worked_into_the_load_is_sent_back():
    for more in ([], [said(SF, "1.6")]):
        out = planned(LOADED.format(" with a safety factor of 1.6"), lap(said("applied.load", "= 1.6 * 200 N/mm"), *more), asks="limit")
        assert not out.ok and "the factor once, as safety.factor" in " ".join(out.reasons)


def test_a_factor_stays_until_it_is_taken_off_or_changed():
    held = table_of(planned(LOADED.format(" with a safety factor of 1.6"), lap(LOAD, said(SF, "1.6")), asks="limit"))
    assert reasons(planned("Does it hold with the factor of safety of 1.6?", [], held, asks="limit")) == []  # the one it has
    assert planned("Does it hold with a factor of safety of 2?", [], held, asks="limit").asking == FACTOR_ASKED  # it may be tried, or meant to stay
    assert table_of(planned("Make the overlap 40 mm long. Does it hold?", [said("steps.1.length", 40, "mm")], held, asks="limit"), held)["safety"] == {"factor": 1.6}
    assert "safety" not in table_of(planned("Drop the safety factor. Does it hold?", [said(SF, "1")], held, asks="limit"), held)
    kept = planned("Don't drop the safety factor. Does it hold?", [said(SF, "1")], held, asks="limit")
    assert not kept.ok


@pytest.mark.parametrize("words, stated, why", [(" with a safety factor of 1.6", ("1.7", ""), "1.7 is not a number the sentence writes"), (" with a safety factor of 1.6", ("1.6", "mm"), "is not a number the sentence writes"),
                                                (" with a safety factor of 25", ("25", ""), "not usable")])
def test_a_factor_nobody_wrote_or_none_uses_is_refused(words, stated, why):
    out = planned(LOADED.format(words), lap(LOAD, said(SF, *stated)), asks="limit")
    assert not out.ok and why in " ".join(out.reasons), out.reasons


def test_a_question_at_a_multiple_of_the_load_is_worked_there_by_the_page():
    ask, more = LAP + "It carries 200 N/mm. ", ("Is it still elastic at twice the load?", "It must take twice the load. Is it still elastic?")
    held = described({}, planned(ask + "Is it still elastic?", lap(LOAD), asks="limit").steps)
    assert [reasons(planned(each, [], held, asks="limit")) for each in more] == [[], [NO_FACTOR]]


@pytest.mark.parametrize("question", ["Is it still elastic at twice the load?", "Does it hold at double the load?", "Will the bond hold at 3 times the load?", "Does the joint fail at 2 times that load?", "Is it elastic at half the load?"])
def test_a_question_at_a_multiple_of_the_load_is_worked_in_the_message_that_states_the_joint(question):
    """The page judges the joint just stated there, so no load is asked for; the factor beside it is kept, and named where the plan leaves it out."""
    ask = LAP + "It carries 200 N/mm{0}. " + question
    assert reasons(planned(ask.format(""), lap(LOAD), asks="limit")) == []
    held = planned(ask.format(" with a safety factor of 1.05"), lap(LOAD, said(SF, "1.05")), asks="limit")
    assert reasons(held) == [] and table_of(held)["safety"] == {"factor": 1.05}
    assert reasons(planned(ask.format(" with a safety factor of 1.05"), lap(LOAD), asks="limit")) == [NO_FACTOR]


@pytest.mark.parametrize("words", [
    "What is the peak shear at twice the load?", "What is the margin of safety at twice the load?", "Is it still elastic at twice the load with a 4 mm plate?", "Is it still elastic at twice the load, and what is the peak shear there?",
    "Does a second lap hold at twice the load?", "It must take twice the load. Is it still elastic?", "At half the load, does it hold?"])
def test_a_multiple_of_the_load_the_page_would_not_judge_is_asked_for_with_its_unit(words):
    out = planned(LAP + "It carries 200 N/mm. " + words, lap(LOAD), asks="limit")
    assert not out.ok and out.asking.endswith("What is the load there, with its unit?")


def test_a_supposed_change_of_a_size_is_no_factor_and_one_of_the_load_is_said():
    ask = LAP + "It carries 200 N/mm. "
    assert NO_FACTOR not in reasons(planned(ask + "What if the bond thickness is doubled? Is it still elastic?", lap(LOAD), asks="limit"))
    held = described({}, planned(ask + "Is it still elastic?", lap(LOAD), asks="limit").steps)
    for more in ("What if the load doubles?", "What if it needs a safety factor of 2?"):
        assert NO_FACTOR in reasons(planned(f"{more} Is it still elastic?", [], held, asks="limit"))
    assert NO_FACTOR in reasons(planned(f"{ask}What if it needs a safety factor of 2? Is it still elastic?", lap(LOAD), asks="limit"))
    assert planned(f"{ask}What if the load doubles? Is it still elastic?", lap(LOAD), asks="limit").asking


def test_a_value_with_a_unit_nothing_uses_is_still_said():
    assert reasons(planned(LOADED.format(" with a safety factor of 1.6 at 80 °C"), lap(LOAD, said(SF, "1.6")), asks="limit")) == [NOT_USED]


def test_a_factor_stated_once_is_not_lost_on_the_next_try():
    from anisotropy_api.assistant import ClaudeAssistant
    from test_planner import Scripted

    step = lambda tool, quote, **args: {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None} | args}  # noqa: E731
    ask, answer = LOADED.format(" with something to spare, as in our trade"), step("answer", "Does it hold?", question="Does it hold?", asks="limit")
    tries = [{"steps": [step("describe", "Two 3 mm aluminium plates", stated=lap(LOAD, *more), whole=True), answer], "question": None, "unread": []} for more in ([said(SF, "1.7")], [])]
    out = make_joint_plan(ClaudeAssistant("claude-opus-5-5", client=Scripted(*tries)), ask, {}, [])
    assert out.state == "proposed" and [part["reason"] for part in out.unread] == [NO_FACTOR]
    assert reasons(planned(ask, lap(LOAD), asks="limit")) == []  # no number and no name of a factor in it: only the first try told
    assert "safety" not in described({}, out.steps) and FAILS
