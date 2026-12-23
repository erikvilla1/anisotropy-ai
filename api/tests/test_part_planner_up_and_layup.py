"""An up or a down that belongs to its verb ("lay up", "held down") is no direction; a design's sentence that asks which layup it chose
gets that answer; and walls asked for thicker are asked for their layup (ADR-0171 amendment 29). Sentences made up here, on the bank's
made-up parts."""

from __future__ import annotations

import dataclasses

import pytest
from part_check import checker
from test_part_planner import checked, offer, page_setup, plan, step

from anisotropy_api import orchestrator
from anisotropy_api import part_planner as pp
from anisotropy_api.planner import MAX_QUESTION

LAID = {"Lay up": "Lay up all walls with IM7/8552 [0/90]2s", "Set up": "Set the panel up with IM7/8552 [0/90]2s on all walls",
        "Laid": "All walls are laid up with IM7/8552 [0/90]2s"}
CORNER = "the corner at x = 200 mm, y = 80 mm, z = 0"


def _pushed(first: str, load: str, direction: str, value: str = "50"):
    sentence = f"{first}, clamp the end at x = 0, {load} and solve"
    return checked(plan(step("layup", first, walls=["all"], material="im7-8552", layup="[0/90]2s"),
                        step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                        step("point_force", load, walls=["W1"], at=["200 mm", "80 mm", "0"], value=value, unit="N", direction=direction),
                        step("solve", "solve")), sentence)


@pytest.mark.parametrize("first", LAID.values(), ids=LAID.keys())
def test_a_layup_laid_up_says_nothing_of_a_forces_direction(first):
    out = _pushed(first, f"put 50 N along -z on {CORNER}", "-z")
    assert out.ok, out.reasons
    assert " along -z at the point" in out.steps[2]["line"]
    out = _pushed(first, f"push {CORNER} down with 50 N", "-z")
    assert out.ok and " down (-z) at the point" in out.steps[2]["line"], out.reasons
    out = _pushed(first, f"push {CORNER} down with 50 N", "+z")
    assert not out.ok and "the sentence says down, and the step's force points along +z" in out.reasons[0]
    out = _pushed(first, f"push {CORNER} up with 50 N", "+z")
    assert out.ok and " up (+z) at the point" in out.steps[2]["line"], out.reasons
    out = _pushed(first, f"push {CORNER} up with 50 N", "-z")
    assert not out.ok and "the sentence says up" in out.reasons[0]
    out = _pushed(first, f"put 50 N on {CORNER}", "+z")
    assert not out.ok and "does not say which way" in out.reasons[0], "lay up named no direction for the force either"


def test_a_minus_is_not_lost_behind_a_lay_up():
    out = _pushed(LAID["Lay up"], f"put -50 N in z on {CORNER}", "+z")
    assert not out.ok and "copy the value with its sign" in out.reasons[0], out.reasons
    assert _pushed(LAID["Lay up"], f"put -50 N in z on {CORNER}", "-z").ok


@pytest.mark.parametrize(("said", "senses"), [
    ("lay up the panel", (False, False)), ("lay the panel up with [0/90]s", (False, False)), ("lay-up [0/90]s", (False, False)),
    ("lay [0/90]2s up on the skin", (False, False)), ("set it up and run it", (False, False)), ("a skin made up of 8 plies", (False, False)),
    ("up to 16 plies", (False, False)), ("the left end is held down", (False, False)), ("bolt it down at x = 0", (False, False)),
    ("lay up the panel and push the tip up", (True, False)), ("lay up the panel, push the tip down", (False, True)),
    ("push the free end up with 5 n", (True, False)), ("push the back up", (True, False)), ("set the force up", (True, False)),
    ("push the pin down", (False, True)), ("pull the clamp down", (False, True)), ("lift the tip", (True, False)),
    ("lay the walls with tape and push up", (True, False)), ("hold it down and pull the corner up", (True, False)),
    ("5 n upward", (True, False)), ("lay the skins, load the tip up", (True, False))])
def test_an_up_or_a_down_is_a_direction_unless_it_is_its_verbs_own(said, senses):
    assert pp._senses(said) == senses


def test_an_acceleration_beside_a_set_up_or_a_held_down_is_read_by_its_own_words():
    def shaken(quote: str, direction: str):
        first = "Lay up IM7/8552 [0/90]2s on the panel, clamp the end at x = 0 mm"
        return checked(plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel", walls=["W1"], material="im7-8552", layup="[0/90]2s"),
                            step("hold", "clamp the end at x = 0 mm", edges=["end-x-low"], holds="clamped"),
                            step("acceleration", quote, walls=["W1"], value="6", unit="g", direction=direction), step("solve", "solve")),
                       f"{first}, {quote}, solve")
    assert shaken("set it up under 6 g along -z", "-z").ok
    assert shaken("with it held down it takes 6 g along +z", "+z").ok
    assert "the sentence says up" in shaken("it takes 6 g up", "-z").reasons[0]


# ---------------------------------------------------------------------------------------------------- which layup the design chose

DESIGN = "design the layup to a strength ratio of 12 with no more than 16 plies"


def _designed(sentence: str, *answers):
    held = page_setup("skin-panel-surface")
    return checked(plan(step("design", sentence, target="12", most_plies="16"), *answers, service="layup_design"), sentence,
                   "skin-panel-surface", held)


@pytest.mark.parametrize("ask", [" and tell me which layup it chose", "; what stacking sequence did you end up with?", ", then give me the final layup",
                                 " and say how many plies it needs", ". Which plies did it pick?"])
def test_a_design_whose_sentence_asks_which_layup_it_chose_answers_it_though_no_step_asked(ask):
    out = _designed(DESIGN + ask)
    assert out.ok and out.question is None, out.reasons
    assert [s["tool"] for s in out.steps] == ["check", "design", "answer"]
    assert out.steps[-1]["question"] == pp.DESIGN_ASKS and out.steps[-1]["role"] == "Report" and out.steps[-1]["n"] == 3


def test_a_design_that_asks_no_layup_back_or_whose_plan_asks_it_already_gets_no_second_answer():
    assert [s["tool"] for s in _designed(DESIGN).steps] == ["check", "design"]
    ask = DESIGN + " and tell me which layup it chose"
    out = _designed(ask, step("answer", "tell me which layup it chose", question="Which layup did it choose?"))
    assert [s.get("question") for s in out.steps] == [None, None, "Which layup did it choose?"]
    out = _designed(ask + " and the largest deflection", step("answer", "the largest deflection", question="What is the largest deflection?"))
    assert [s.get("question") for s in out.steps] == [None, None, pp.DESIGN_ASKS, "What is the largest deflection?"]


# ---------------------------------------------------------------------------------------------------------- thicker, with no layup

@pytest.mark.parametrize("question", ["How much thicker should the skins be, as a total thickness or as plies to add?",
                                      "What total thickness should the skins have?", "How many more plies should they get?"])
def test_walls_asked_for_thicker_are_asked_for_their_layup_and_offered_a_design(question):
    out = checked(plan(question=question), "make the skins a bit thicker", "product-wing", page_setup("product-wing"))
    assert out.question == ("Thicker or thinner alone does not say which plies change. What layup do you want there, or should one be designed "
                            "for the loads, to a strength ratio and a maximum number of plies you give?")
    assert out.steps == []


@pytest.mark.parametrize(("sentence", "question"), [
    ("make the skins a bit thicker", "Which layup should the skins have?"), ("make one of them thicker", "Which wall should be thicker?"),
    ("make the skins thicker, [0/90]2s", "What is the ply thickness?"), ("lay up the skins", "What total thickness should the skins have?")])
def test_a_question_that_asks_for_the_layup_or_for_something_else_stays_the_models(sentence, question):
    assert checked(plan(question=question), sentence, "product-wing", page_setup("product-wing")).question == question


THICKER_ASKED = ("Thicker or thinner alone does not say which plies change. What layup do you want there, or should one be designed for the "
                 "loads, to a strength ratio and a maximum number of plies you give?")


def test_a_stage_with_no_design_offers_none_and_one_with_no_layup_keeps_the_models_question():
    kept, asked = offer("product-wing"), "How much thicker should the skins be?"

    def question(*tools: str) -> str | None:
        return pp.check_part_plan(plan(question=asked), "make the skins thicker", dataclasses.replace(kept, stage_tools=tools), checker).question

    assert question("layup") == "Thicker or thinner alone does not say which plies change. What layup do you want there?"
    assert question("layup", "design") == THICKER_ASKED
    assert question("hold") == asked


@pytest.mark.parametrize(("sentence", "question"), [
    ("make the skins a bit thicker", "How much thicker should the skins be, as a total thickness or as plies to add?"),
    ("make W1 thinner", "How thin should W1 be: what total thickness, or which plies should come out?")])
def test_the_list_of_stages_asks_for_the_layup_too_on_a_part_held_and_nowhere_else(sentence, question):
    listed = {"stages": [], "question": question}
    assert orchestrator.check_stages(listed, sentence, "part").question == THICKER_ASKED
    assert len(THICKER_ASKED) <= MAX_QUESTION
    for out in (orchestrator.check_stages(listed, sentence, "part", sized=True), orchestrator.check_stages(listed, sentence, "part", part_held=False),
                orchestrator.check_stages(listed, sentence, "wing")):
        assert out.ok and out.question == question, "a size drawn, a part not there yet and a wing's plies are asked as before"
