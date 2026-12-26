"""A plan that reads the values right is not thrown away over one part it missed (ADR-0144 amendment 33, ADR-0191 amendment 34): what a
sentence asks and no step answers is said on the card, before the approval. The sentences are made up."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import test_joint_planner as joints
import test_planner_kinds as repairs
from anisotropy_api import joint_planner as jp, orchestrator, planner, planner_kinds as kinds
from test_orchestrator import listed, stage


def given(monkeypatch, *raws):
    """A model that answers with these plans in turn, and what each call showed it; None is a call that gave nothing."""
    answers, shown = list(raws), []

    def asked(assistant, view, schema, system):
        shown.append(view)
        return SimpleNamespace(raw=answers.pop(0), reason="none", writer="model", model="model", calls=[])
    monkeypatch.setattr(planner, "_asked", asked)
    monkeypatch.setattr(planner, "_billed", lambda calls, reading: reading)
    return shown


def planned(monkeypatch, sentence, *raws, check=None):
    shown = given(monkeypatch, *raws)
    out = planner.plan_with(None, [], view=lambda refused: {"refused": refused}, schema={},
                            check=check or (lambda raw: jp.check_joint_plan(raw, sentence, joints.held())))
    return out, shown


MORE = " How much heavier is a bolted joint? Give the average shear stress in the bondline."
SAID = ["How much heavier is a bolted joint", "Give the average shear stress in the bondline"]


def test_a_result_no_step_answers_is_said_and_the_plan_stands_after_its_one_more_try(monkeypatch):
    out, shown = planned(monkeypatch, joints.WHOLE_ASK + MORE, joints.GOOD, joints.GOOD)
    assert out.state == "proposed" and [s["tool"] for s in out.steps] == ["describe", "answer"], out.reason
    assert out.unread == [{"quote": words, "reason": planner.NOT_PLANNED} for words in SAID]
    assert len(shown) == 2 and all(words in shown[1]["refused"]["reasons"][0] for words in SAID), "the model is asked for them first"


def test_the_plan_before_stands_where_the_second_try_gives_none_or_breaks_a_value(monkeypatch):
    broken = joints.with_entry(joints.GOOD, 2, value="28")
    for again in (None, broken):
        out, _ = planned(monkeypatch, joints.WHOLE_ASK + MORE, joints.GOOD, again)
        assert out.state == "proposed" and len(out.unread) == 2, out.reason


def test_a_plan_with_another_fault_is_refused_as_before(monkeypatch):
    broken = joints.with_entry(joints.GOOD, 2, value="28")
    out, _ = planned(monkeypatch, joints.WHOLE_ASK + MORE, broken, broken)
    assert out.state == "refused" and "28 is not a number the sentence writes" in out.reason


@pytest.mark.parametrize("more, words", [
    (" Solve it again with the load doubled.", "Solve it again"),  # work of its own
    (" Check that the bond is thick enough.", "Check that"),
    (" Find the shear stress with the far end clamped.", "with the far end clamped"),  # a hold no step sets
    (" Find the shear stress at 7000 lb/in.", "7000 lb/in"),  # a value no step reads
])
def test_words_that_set_the_problem_up_or_ask_for_work_still_refuse_it(monkeypatch, more, words):
    out, _ = planned(monkeypatch, joints.WHOLE_ASK + more, joints.GOOD, joints.GOOD)
    assert out.state == "refused" and words in out.reason, (out.state, out.unread)


def test_a_case_supposed_in_the_question_is_said_and_the_joint_stands_as_stated(monkeypatch):
    out, _ = planned(monkeypatch, joints.WHOLE_ASK + " What is the peak stress if the bond thickness is doubled?", joints.GOOD, joints.GOOD)
    assert out.state == "proposed" and out.unread[0]["reason"] == planner.NOT_PLANNED


def test_a_plan_is_checked_as_strictly_outside_that_one_reading():
    refused = joints.checked(joints.GOOD, joints.WHOLE_ASK + MORE)
    assert not refused.ok and not planner.settling()


@pytest.mark.parametrize("opening", ["Solve this problem using a hand method. ", "Analyze the following problem by closed-form theory: "])
def test_a_line_that_only_sets_the_problem_asks_for_no_step(opening):
    assert joints.checked(joints.GOOD, opening + joints.WHOLE_ASK).ok
    assert planner.asked_unplanned(opening, [], []) is not None, "alone, it is all the sentence asks"


def test_words_on_how_sure_the_answer_may_be_ask_for_no_step():
    assert joints.checked(joints.GOOD, joints.WHOLE_ASK + " Give me your best estimate.").ok
    assert not joints.checked(joints.GOOD, joints.WHOLE_ASK + " Give me a rough estimate of the peel stress.").ok


def test_every_ask_a_long_problem_lists_as_not_read_is_kept():
    asks = [f"Report result number {n} of the list" for n in ("one", "two", "three", "four", "five", "six", "seven", "eight")]
    long = "Describe " + "how the peel stress builds up toward each end of the overlap " * 8
    sentence = joints.WHOLE_ASK + " " + ". ".join(asks) + ". " + long.strip() + "."
    raw = {**joints.GOOD, "unread": [{"quote": q, "reason": "not_offered"} for q in [*asks, long.strip()]]}
    out = joints.checked(raw, sentence)
    assert out.ok and len(out.unread) == 9, out.reasons


# ------------------------------------------------------------------------------------------------------------------------------ names

def test_a_name_put_together_from_the_sentences_words_is_the_sentences():
    out = joints.checked(joints.with_entry(joints.GOOD, 5, value="Panel carbon"))
    assert out.ok and out.steps[0]["change"]["stated"][4]["value"] == "Panel carbon", out.reasons
    assert not joints.checked(joints.with_entry(joints.GOOD, 5, value="Woven carbon panel")).ok


def test_a_name_that_is_not_the_sentences_costs_a_plan_only_its_name(monkeypatch):
    invented = joints.with_entry(joints.GOOD, 5, value="Woven carbon panel")
    out, shown = planned(monkeypatch, joints.WHOLE_ASK, invented, invented)
    paths = [s["path"] for s in out.steps[0]["change"]["stated"]]
    assert out.state == "proposed" and "adherends.load_in.name" not in paths and "adherends.load_in.modulus" in paths, out.reason
    assert "Woven" not in out.steps[0]["line"] and len(shown) == 2


def test_a_name_beside_values_that_are_not_its_own_still_refuses_the_plan(monkeypatch):
    ask = "make the bond 0.3 mm thick"
    raw = joints.plan(joints.step("describe", ask, stated=[joints.said("adhesives.1.thickness", "0.3", "mm"), joints.said("adhesives.1.name", "film X")]))
    out, _ = planned(monkeypatch, ask, raw, raw)
    assert out.state == "refused", "the row before keeps its shear modulus, so the new name is no label only"


def test_a_repairs_material_named_in_other_words_keeps_its_values(monkeypatch):
    raw = json.loads(json.dumps(repairs.DESCRIBE_GOOD))
    raw["steps"][0]["args"]["stated"][0]["value"] = "aramid fabric"
    out, _ = planned(monkeypatch, "", raw, raw, check=lambda r: kinds.check_repair_plan(r, repairs.DESCRIBE_ASK, repairs.repair()))
    assert out.state == "proposed" and "aramid" not in json.dumps(out.steps) and "as described" in json.dumps(out.steps), out.reason


# ------------------------------------------------------------------------------------------------------------------------------ stages

def test_a_lone_stage_that_works_is_not_refused_for_how_many_quotes_it_has():
    apart = (" " + "x" * 401 + " ").join(f"{n} mm" for n in range(10))
    many = [f"{n} mm" for n in range(10)]
    found = orchestrator.check_stages(listed(stage(["fea"], "Run it", many)), apart, "plate", whole=True)
    assert found.ok and orchestrator.whole_for_one(found, apart).stages[0]["words"] == [apart], found.reasons
    assert not orchestrator.check_stages(listed(stage(["fea"], "Run it", ["words nobody wrote"])), apart, "plate", whole=True).ok
    two = listed(stage(["layup"], "Lay it up", many), stage(["fea"], "Run it", ["9 mm"], from_result=True))
    assert not orchestrator.check_stages(two, apart, "plate", whole=True).ok, "a list of two is held to its quotes"
