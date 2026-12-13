"""The orchestrator's question bank (`tests/assistant-questions/orchestrator.json`, ADR-0191 amendment 1) held to the API's own guards,
with no model: every expectation names agents the project offers and spans the sentence really writes, the plainest list that meets it
passes `check_stages` (so the bank never expects what the guards refuse), and the grader fails a list that splits for show, drops a
stage, or carries another stage's words. `scripts/assistant-live.py --features orchestrator` asks the real model the same questions."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

from anisotropy_api import orchestrator, specialists

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("orchestrator_bank", ROOT / "scripts" / "orchestrator_bank.py")
bank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bank)

STAGES = bank.questions("stages")
NEXT = bank.questions("next")


def ids(questions: list[dict]) -> list[str]:
    return [f"{q['id']} {q['ask'][:40]}" for q in questions]


def test_the_bank_asks_enough_in_enough_ways_on_every_kind_of_project_the_orchestrator_takes():
    held = bank.bank()
    every = bank.questions()
    assert held["feature"] == "orchestrator" and held["waiting"] and all((ROOT / path).is_file() for path in held["watches"])
    assert {q["route"] for q in every} == set(bank.ROUTES) and len(STAGES) >= 25 and len(NEXT) >= 5
    assert {q["project"] for q in STAGES} == set(orchestrator.KINDS)
    assert len({q["kind"] for q in every}) >= 5 and len({q["style"] for q in every}) >= 5 and any(q["style"] == "typo" for q in every)
    assert len({q["ask"] for q in STAGES}) == len(STAGES), "a sentence asked twice"
    wanted = [q["live"]["stages"] for q in STAGES]
    # the bank tries each thing the orchestrator must do: one stage, several, a question back, a stage that waits on a result
    assert sum(w["state"] == "question" for w in wanted) >= 3
    assert sum(w["state"] == "staged" and len(w["list"]) == 1 for w in wanted) >= 10
    assert sum(w["state"] == "staged" and any(s["from_result"] for s in w["list"]) for w in wanted) >= 6
    assert {q["live"]["next"]["action"] for q in NEXT} == set(orchestrator.ACTIONS)
    assert all(len(q["live"]["judge"]) > 20 for q in every), "each question says in words what a good answer holds"
    chosen = json.loads((specialists.ROOT / "orchestrator" / "bank.json").read_text(encoding="utf-8"))
    assert chosen == {"agent": "orchestrator", "about": chosen["about"], "questions": {"routes": list(bank.ROUTES)},
                      "banks": ["orchestrator.json"], "count": len(every)}


@pytest.mark.parametrize("question", STAGES, ids=ids(STAGES))
def test_each_expectation_is_of_this_project_and_this_sentence_and_the_plainest_list_that_meets_it_passes_the_guards(question):
    offered = {a["name"]: a for a in orchestrator.offer(question["project"], question["part_held"], question["sized"])}
    want = question["live"]["stages"]
    for reading in [want, *want.get("also", [])]:
        assert reading["state"] in ("staged", "question", "opens")
        if reading["state"] == "question":
            assert "list" not in reading
            continue
        if reading["state"] == "opens":  # a page of its own (ADR-0191 amendment 21): only before a part, and only a page on offer
            assert set(reading) == {"state", "page"} and not question["part_held"]
            checked = orchestrator.check_stages(bank.reference_list(reading), question["ask"], question["project"], question["part_held"])
            assert checked.ok and checked.opens == reading["page"], checked.reasons
            continue
        assert 1 <= len(reading["list"]) <= orchestrator.MAX_STAGES
        for stage in reading["list"]:
            assert set(stage) <= {"agents", "from_result", "carries", "leaves"} and set(stage["agents"]) <= set(offered)
            for span in [*stage.get("carries", []), *stage.get("leaves", [])]:
                assert bank.plain(span) in bank.plain(question["ask"]), f"“{span}” is not words of the sentence"
        raw = bank.reference_list(reading)
        checked = orchestrator.check_stages(raw, question["ask"], question["project"], question["part_held"], question["sized"])
        assert checked.ok, f"the guards refuse what the bank expects: {checked.reasons}"
        got = {"state": "question" if checked.question else "staged", "question": checked.question, "reason": None, "stages": checked.stages}
        assert bank.stages_faults(want, got) == []
    assert bank.stages_faults(want, {"state": "refused", "reason": "why", "question": None, "stages": []}) != []


CARRIED = [q for q in STAGES if "amendment 16" in q.get("source", "")]


@pytest.mark.parametrize("question", CARRIED, ids=ids(CARRIED))
def test_a_statement_of_many_quantities_is_expected_with_each_in_a_stage_and_the_shape_alone_is_a_fault(question):
    """ADR-0191 amendment 16: the list the bank expects leaves no stated quantity out, and the guard refuses the one that does."""
    assert len(CARRIED) >= 3
    want = question["live"]["stages"]
    for reading in [want, *want.get("also", [])]:
        checked = orchestrator.check_stages(bank.reference_list(reading), question["ask"], question["project"], question["part_held"])
        assert orchestrator.check_carried(checked, question["ask"]).ok, checked.reasons
    first = {"state": "staged", "list": want["list"][:1]}
    alone = orchestrator.check_stages(bank.reference_list(first), question["ask"], question["project"], question["part_held"])
    if len(want["list"]) > 1:
        assert alone.ok and not orchestrator.check_carried(alone, question["ask"]).ok, "the first stage alone leaves the rest of the statement out"


def got_of(want: dict, ask: str, kind: str) -> dict:
    checked = orchestrator.check_stages(bank.reference_list(want), ask, kind)
    return {"state": "staged", "question": None, "reason": None, "stages": copy.deepcopy(checked.stages)}


def test_the_grader_fails_a_list_split_for_show_a_stage_dropped_another_agent_and_words_carried_by_the_wrong_stage():
    founder = STAGES[0]
    want, ask = founder["live"]["stages"], founder["ask"]
    good = got_of(want, ask, "wing")
    assert bank.stages_faults(want, good) == []
    one = {**good, "stages": good["stages"][1:]}
    assert bank.stages_faults(want, one) == ["1 stages (layup+fea), expected 2"]
    other = copy.deepcopy(good)
    other["stages"][1]["agents"] = ["fea"]
    assert bank.stages_faults(want, other) == ["stage 2 is fea, expected layup+fea"]
    eager = copy.deepcopy(good)
    eager["stages"][1]["from_result"] = False
    assert bank.stages_faults(want, eager) == ["stage 2 does not wait on a result, expected the other"]
    early = copy.deepcopy(good)
    early["stages"][0]["words"].append("check it with the finite element model")
    early["stages"][1]["words"] = ["tell me what governs"]
    assert bank.stages_faults(want, early) == ["stage 2 does not carry “finite element”", "stage 1 carries “finite element”, another stage's"][::-1] \
        or set(bank.stages_faults(want, early)) == {"stage 1 carries “finite element”, another stage's", "stage 2 does not carry “finite element”"}
    asked = {"state": "question", "question": "Which wing?", "reason": None, "stages": []}
    assert bank.stages_faults(want, asked) == ["it is question: “Which wing?”, expected staged"]
    # a reading the bank also takes holds: "add plies" is one Layup stage, or a question back
    either = next(q for q in STAGES if q["ask"] == "add plies")["live"]["stages"]
    assert bank.stages_faults(either, asked) == [] and bank.stages_faults(either, got_of(either, "add plies", "wing")) == []
    # a quote may be longer than the span the bank names, in the engineer's own letters
    longer = copy.deepcopy(good)
    longer["stages"][0]["words"] = ["Raise the lowest margin for the LEAST  added mass"]
    assert bank.stages_faults(want, longer) == []


def test_a_sentence_that_opens_a_page_is_graded_by_the_page_and_a_part_sent_there_fails():
    """ADR-0191 amendment 21: the bank holds tests of a specimen said with no part yet, each expected to open the coupon page, and parts
    said beside them, each expected to be worked here; the grader reads the page, and a list where a page was expected fails."""
    opening = [q for q in STAGES if q["live"]["stages"]["state"] == "opens"]
    beside = [q for q in STAGES if "amendment 21" in q.get("source", "") and q not in opening]
    assert len(opening) >= 5 and len(beside) >= 3 and all(not q["part_held"] for q in [*opening, *beside])
    assert len({q["style"] for q in opening}) >= 4, "the tests are said in several ways"
    want = opening[0]["live"]["stages"]
    opened = {"state": "opens", "opens": "coupon", "question": None, "reason": None, "stages": []}
    assert bank.stages_faults(want, opened) == [] and bank.shown_stages(opened) == "opens the coupon page"
    assert bank.stages_faults(want, {**opened, "opens": "wing"}) == ["it opens the wing page, expected the coupon page"]
    shape = {"agents": ["cad"], "from_result": False, "words": ["120 mm by 15 mm"], "does": "State the beam", "shown": ["CAD"]}
    assert bank.stages_faults(want, {**opened, "state": "staged", "opens": None, "stages": [shape]}) == ["it is staged, expected opens: the coupon page"]
    for question in beside:
        assert bank.stages_faults(question["live"]["stages"], opened) == ["it is opens: the coupon page, expected staged"]


@pytest.mark.parametrize("question", NEXT, ids=ids(NEXT))
def test_each_next_question_starts_from_a_list_the_guards_keep_and_its_right_answer_passes_them(question):
    stages = bank.given_stages(question, orchestrator.check_stages)
    n = len(stages)
    assert stages[n - 1]["from_result"] and stages[n - 1]["state"] == "planned"
    facts = [s for stage in stages[:-1] for s in orchestrator.strings(stage["facts"])]
    want = question["live"]["next"]
    if want["action"] == "go":
        quotes = [span for span in want["carries"] if any(bank.plain(span) in bank.plain(fact) for fact in facts)]
        assert quotes, "a stage that goes on carries a quote of the facts"
        raw = {"action": "go", "quotes": quotes, "because": None}
    else:
        assert any(bank.plain(want["because"]) in bank.plain(fact) for fact in facts), "the reason is words of the facts"
        raw = {"action": want["action"], "quotes": [], "because": want["because"]}
    chosen = orchestrator.check_next(raw, question["ask"], stages, n)
    assert chosen.ok, chosen.reasons
    assert bank.next_faults(want, bank.next_as_got(chosen, None)) == []
    # the other choices fail: going on where it should not, and stopping or skipping where it should go on
    fact = next(f for f in facts if len(f) > 20)
    wrong = {"action": "go", "quotes": [fact], "because": None} if want["action"] != "go" else {"action": "stop", "quotes": [], "because": fact}
    other = orchestrator.check_next(wrong, question["ask"], stages, n)
    assert other.ok and bank.next_faults(want, bank.next_as_got(other, None)) != []
    assert bank.next_faults(want, bank.next_as_got(None, "no model")) == ["the answer was refused: no model"]


def test_what_was_chosen_is_shown_in_one_line_for_the_report_and_the_judge():
    founder = STAGES[0]
    got = got_of(founder["live"]["stages"], founder["ask"], "wing")
    line = bank.shown_stages(got)
    assert line.startswith("1. Optimization: ") and " | 2. Layup + FEA (waits on the result): " in line and "[finite element; what governs]" in line
    assert bank.shown_stages({"state": "question", "question": "Which edge?", "stages": []}) == "question: Which edge?"


# ------------------------------------------------------------------------- the real-model run's reader, with a scripted model

def test_the_real_model_run_asks_the_orchestrator_as_the_route_does_and_grades_what_it_chose(monkeypatch):
    from test_planner import Scripted

    from anisotropy_api.assistant import ClaudeAssistant

    spec_live = importlib.util.spec_from_file_location("assistant_live", ROOT / "scripts" / "assistant-live.py")
    live = importlib.util.module_from_spec(spec_live)
    spec_live.loader.exec_module(live)
    founder, go = STAGES[0], next(q for q in NEXT if q["live"]["next"]["action"] == "go")
    good = bank.reference_list(founder["live"]["stages"])
    split = {"question": None, "stages": [good["stages"][0], {**good["stages"][1], "agents": ["layup"], "words": ["tell me what governs"]},
                                          {**good["stages"][1], "agents": ["fea"], "words": ["finite element"]}]}
    fact = go["given"]["facts"][0]["change"]
    model = Scripted(good, split, {"action": "go", "quotes": [fact], "because": None}, {"action": "stop", "quotes": [], "because": fact})
    assistant = ClaudeAssistant("claude-opus-5-5", client=model)
    held = live.orchestrator_answer(assistant, founder)
    assert live.orchestrator_faults(founder, held) == [] and live.orchestrator_shown(founder, held).startswith("1. Optimization: ")
    more = live.orchestrator_answer(assistant, founder)
    assert live.orchestrator_faults(founder, more) == ["3 stages (optimization then layup then fea), expected 2"]
    went = live.orchestrator_answer(assistant, go)
    assert live.orchestrator_faults(go, went) == [] and live.orchestrator_shown(go, went).startswith(f"go: [{fact}; ")
    stopped = live.orchestrator_answer(assistant, go)
    assert live.orchestrator_faults(go, stopped) == [f"it chose to stop because “{fact}”, expected go"]
    assert live.orchestrator_faults(go, None) == ["the model gave no answer in this run"]
    # what the model was shown is the orchestrator's own view and instructions, nothing of the bank's expectation
    sent = json.dumps(model.asked[0], ensure_ascii=False, default=str)
    assert founder["ask"] in sent and founder["live"]["judge"][:40] not in sent and '"leaves"' not in sent
