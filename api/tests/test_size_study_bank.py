"""The Optimization agent's study bank (`tests/assistant-questions/size-study.json`, ADR-0224 amendment 1) held to the API's own checks,
with no model: every question's sound reading, given in the model's place, comes to what the bank expects (so the bank never asks for
what the API cannot give), and the grader fails a wrong reading. `scripts/assistant-live.py --features size-study` asks the real model
the same questions."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

from anisotropy_api import design_library, size_study, specialists
from anisotropy_api.assistant import Reading

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("size_study_bank", ROOT / "scripts" / "size_study_bank.py")
bank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bank)

QUESTIONS = bank.questions()


class Stored:
    """The model's place: the reading the bank gives, every time it is asked."""

    def __init__(self, raw):
        self.raw, self.asked = raw, 0

    def plan(self, view, schema, system=None):
        self.asked += 1
        return Reading(copy.deepcopy(self.raw), "claude", "a-model")


def got_for(question: dict, raw: dict | None = None) -> dict:
    return bank.as_got(size_study.make_study(Stored(raw or question["sound"]), question["ask"], [], *bank.part_of(question)))


def ids(questions: list[dict]) -> list[str]:
    return [f"{q['id']} {q['ask'][:40]}" for q in questions]


def test_the_bank_asks_each_thing_a_study_must_do_in_enough_ways_and_the_agent_chooses_it():
    held = bank.bank()
    assert held["feature"] == bank.FEATURE and held["waiting"] and all((ROOT / path).is_file() for path in held["watches"])
    assert {q["route"] for q in QUESTIONS} == set(bank.ROUTES) and len(QUESTIONS) >= 10
    assert len({q["kind"] for q in QUESTIONS}) >= 2 and len({q["style"] for q in QUESTIONS}) >= 4 and any(q["style"] == "typo" for q in QUESTIONS)
    assert len({q["ask"] for q in QUESTIONS}) == len(QUESTIONS), "a sentence asked twice"
    assert all(len(q["live"]["judge"]) > 20 for q in QUESTIONS), "each question says in words what a good outcome holds"
    wanted = [q["live"]["study"] for q in QUESTIONS]
    assert sum(w["state"] == "proposed" for w in wanted) >= 5 and sum(w["state"] == "question" for w in wanted) >= 5
    assert any(w["state"] == "refused" for w in wanted)
    # a length in inches, a buckling rule solved as buckling, a web with its unit, a size held fixed and one held to a range
    assert any(w.get("analysis") == "buckling" for w in wanted) and any("least_web_mm" in w.get("rules", {}) for w in wanted)
    assert any(q["style"] == "units" and q["sound"]["steps"] and q["sound"]["steps"][0]["args"]["unit"] == "in" for q in QUESTIONS)
    marks = [m for q in QUESTIONS for m in (q["held"].get("may_change") or {}).values()]
    assert False in marks and any(isinstance(m, dict) for m in marks)
    for q in QUESTIONS:
        assert set(q["held"]) <= {"design", "sizes", "may_change", "analysis"} and design_library.design(q["held"]["design"])
    chosen = json.loads((specialists.ROOT / "optimization" / "bank.json").read_text(encoding="utf-8"))
    assert chosen == {"agent": "optimization", "about": chosen["about"], "questions": {"routes": list(bank.ROUTES)},
                      "banks": ["size-study.json"], "count": len(QUESTIONS)}


@pytest.mark.parametrize("question", QUESTIONS, ids=ids(QUESTIONS))
def test_each_questions_sound_reading_comes_to_what_the_bank_expects(question):
    got = got_for(question)
    assert bank.faults(question["live"]["study"], got) == [], bank.shown(got)
    assert "the the " not in (got["question"] or "") + (got["reason"] or "") + (got["line"] or ""), "a size named with its article twice"


def test_the_grader_fails_a_wrong_size_a_value_the_model_converted_a_rule_left_out_and_a_study_where_a_question_was_due():
    first = QUESTIONS[0]
    want = first["live"]["study"]
    wrong_size = copy.deepcopy(first["sound"])
    wrong_size["steps"][0]["args"]["name"] = "spar_d_mm"
    assert bank.faults(want, got_for(first, wrong_size)) == ["the study changes spar_d_mm, expected hole_d_mm"]
    no_rule = copy.deepcopy(first["sound"])
    no_rule["steps"][0]["args"]["strength_ratio"] = None
    assert bank.faults(want, got_for(first, no_rule))[0].startswith("came to question")
    inches = next(q for q in QUESTIONS if q["sound"]["steps"] and q["sound"]["steps"][0]["args"]["unit"] == "in")
    converted = copy.deepcopy(inches["sound"])
    args = converted["steps"][0]["args"]
    args["unit"], args["values"] = "mm", ["25.4", "31.75", "38.1"]
    assert bank.faults(inches["live"]["study"], got_for(inches, converted)) != [], "a number the sentence does not write is refused"
    fixed = next(q for q in QUESTIONS if False in (q["held"].get("may_change") or {}).values())
    studied = {**got_for(QUESTIONS[0]), "state": "proposed"}
    assert bank.faults(fixed["live"]["study"], studied) == [f"came to proposed ({studied['question'] or studied['reason']}), expected question"] \
        or bank.faults(fixed["live"]["study"], studied)[0].startswith("came to proposed")
    assert bank.faults(want, None) == ["nothing came back"]


def test_a_question_is_asked_back_in_the_servers_words_and_the_model_is_asked_once_when_the_sound_reading_holds():
    fixed = next(q for q in QUESTIONS if False in (q["held"].get("may_change") or {}).values())
    got = got_for(fixed)
    assert got["question"].startswith("The diameter of each lightening hole is fixed on this part"), got["question"]
    count = next(q for q in QUESTIONS if q["live"]["study"]["state"] == "refused")
    assert got_for(count)["reason"].startswith("A study of a count, such as the number of lightening holes, is not offered yet")
    stored = Stored(QUESTIONS[0]["sound"])
    size_study.make_study(stored, QUESTIONS[0]["ask"], [], *bank.part_of(QUESTIONS[0]))
    assert stored.asked == 1
