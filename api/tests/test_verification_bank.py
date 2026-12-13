"""The Verification agent's exam and question bank (ADR-0221) held to the API's own checks, with no model.

The exam is nine made-up parts solved by the product's own solver (tests/fixtures/verification/, written by
scripts/make-verification-exam-fixtures.py), each with one fault planted in its model, or none. Given a sound reading of the
engineer's sentence, the agent's rounds must find what was planted (a unit, a direction, a load, a support, a mesh that does not carry
the value), must fault nothing in a sound model, and must answer cannot match where no check of a model can see the fault. The bank
(`tests/assistant-questions/verification.json`) asks those nine sentences and more, in several styles; every question's sound
reading comes to what the bank expects, so the bank never asks for what the API cannot give, and the grader fails a wrong reading.
`scripts/assistant-live.py --features verification` asks the real model the same questions."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest

from anisotropy_api import specialists
from anisotropy_api import verification as v
from anisotropy_api.assistant import Reading

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("verification_bank", ROOT / "scripts" / "verification_bank.py")
bank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bank)

QUESTIONS = bank.questions()
CASES = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted(bank.CASES.glob("exam-*.json"))}
# What each exam part's rounds must come to, given a sound reading of its sentence: each round's state, the checks that are suspect
# and the one thing offered. Held here, apart from the bank, so a change to either is seen against the other.
PLANTED = {
    "exam-sound": [("matched", [], None)],
    "exam-sound-inches": [("matched", [], None)],
    "exam-load-in-newtons": [("ask", ["units"], "units")],
    "exam-load-stated": [("ask", ["units", "loads"], "units")],
    "exam-opposite-sign": [("ask", ["direction"], "direction")],
    "exam-support-left-off": [("ask", ["supports"], "supports.named")],
    "exam-stack-turned": [("cannot match", [], None)],
    "exam-coarse-mesh": [("cannot match", ["mesh"], None)],
    "exam-load-ten-percent-low": [("fix", [], "mesh.study"), ("cannot match", [], None)],
}
SAYS = {  # words each part's last answer must hold: the finding in the engineer's terms
    "exam-load-in-newtons": "the target is 4.448 times our value, the ratio of a pound-force to a newton",
    "exam-load-stated": "your sentence states a load of 0.5 lbf, which is 2.224 N, and the model's forces are L1 0.5 N.",
    "exam-opposite-sign": "our value has the target's size and the opposite sign",
    "exam-support-left-off": 'names 2 places the article was held ("clamped at one end"; "propped at the other end") and the model holds 1: S1 clamped',
    "exam-stack-turned": "[0/90/0/90/90/0/90/0] from side A, 0 degrees along (0, 1, 0)",
    "exam-coarse-mesh": "has not settled",
    "exam-load-ten-percent-low": "The loads as applied add up to (0, 4000, 0) N along x, y and z.",
}


class Stored:
    def __init__(self, raw):
        self.raw = raw

    def targets(self, view, schema, system):
        return Reading(copy.deepcopy(self.raw), "claude", "a-model")


def got_for(question: dict, raw: dict | None = None) -> dict:
    case = CASES[question["case"]]
    return bank.as_got(v.propose(Stored(raw or question["sound"]), question["ask"], case["result"], []), case)


def ids(questions: list[dict]) -> list[str]:
    return [f"{q['id']} {q['ask'][:40]}" for q in questions]


def test_the_exam_holds_a_sound_part_and_one_part_for_each_fault_planted_and_each_is_a_solved_result_with_its_standing():
    assert set(CASES) == set(PLANTED) and len(CASES) >= 9
    planted = " ".join(case["what"] for case in CASES.values())
    for fault in ("a unit", "a direction", "a support", "the mesh", "the stack", "a load", "nothing"):
        assert fault in planted, f"no exam part plants {fault}"
    for name, case in CASES.items():
        assert set(case) >= {"what", "drawn", "ask", "reading", "part_map", "setup", "result"}, name
        result = case["result"]
        assert result["schema"] == v.RESULT_SCHEMA and result["standing"]["schema"] == "anisotropy.part-standing.v1", name
        assert result["solver"]["name"] and result["mesh"]["elements"] > 100, f"{name}: a result our solver made, not one written by hand"
        assert case["drawn"]["schema"] == "anisotropy.drawn-part.v1" and case["setup"]["schema"] == "anisotropy.part-setup.v1"
        for after in (case.get("after") or {}).values():
            assert after["schema"] == v.RESULT_SCHEMA and "mesh_study" in after, f"{name}: the result after a mesh study holds the study"


@pytest.mark.parametrize("name", sorted(PLANTED))
def test_each_planted_fault_is_found_a_sound_model_is_not_faulted_and_what_no_check_can_see_ends_cannot_match(name):
    case = CASES[name]
    proposed = v.propose(Stored(case["reading"]), case["ask"], case["result"], [])
    assert proposed.state == "proposed", proposed.reason
    rounds: list[dict] = []
    result = case["result"]
    for state, suspects, offered in PLANTED[name]:
        worked = v.work_round(proposed.rule, result, case["setup"], case["part_map"], rounds)
        rounds.append(worked)
        assert worked["state"] == state, worked["answer"]
        assert [c["name"] for c in worked["checks"] if c["verdict"] == "suspect"] == suspects, worked["answer"]
        fix = worked["fix"]
        assert (fix or {}).get("key") == offered
        if fix is not None:
            assert fix["tool"] not in v.NEVER and (fix["kind"] == "ask") == (fix["tool"] is None), "a step never changes what was stated"
            result = (case.get("after") or {}).get(fix["key"], result)
    last = rounds[-1]
    assert last["state"] in v.ENDED or last["fix"]["kind"] == "ask", "each exam part ends, or asks the engineer its one question"
    if name in SAYS:
        assert SAYS[name] in " ".join(last["answer"]), last["answer"]
    assert last["situations"] and specialists.skills_for(v.AGENT, last["situations"]), "the round's situations load the agent's skills"
    told = json.dumps(rounds)
    assert "study" in told or "mesh.study" not in told
    for word in ("safe", "certif"):
        assert word not in " ".join(s for r in rounds for s in r["answer"]).lower()


def test_the_bank_asks_every_exam_part_in_several_ways_and_the_agent_names_it():
    held = bank.bank()
    assert held["feature"] == "verification" and held["waiting"] and all((ROOT / path).is_file() for path in held["watches"])
    assert {q["route"] for q in QUESTIONS} == set(bank.ROUTES) and len(QUESTIONS) >= 15
    assert len({q["ask"] for q in QUESTIONS}) == len(QUESTIONS), "a question asked twice"
    assert len({q["style"] for q in QUESTIONS}) >= 5 and any(q["style"] == "typo" for q in QUESTIONS) and len({q["kind"] for q in QUESTIONS}) >= 2
    exam = {q["case"]: q for q in QUESTIONS if q.get("exam")}
    assert set(exam) == set(CASES), "each exam part is asked once as the engineer of its fixture wrote it"
    for name, question in exam.items():
        assert question["ask"] == CASES[name]["ask"] and question["sound"] == CASES[name]["reading"], f"{name}: write the bank again from the fixture"
        assert [(r["state"], r.get("suspects", []), r.get("fix")) for r in question["live"]["target"]["rounds"]] == PLANTED[name], name
    assert sum(1 for q in QUESTIONS if q["live"]["target"]["state"] == "question") >= 3, "sentences the agent must ask back about"
    assert any("proposed" == line["tolerance"] for q in QUESTIONS for line in q["live"]["target"].get("targets", [])), "a tolerance left to be proposed"
    assert all(len(q["live"]["judge"]) > 20 and q["case"] in CASES for q in QUESTIONS)
    chosen = json.loads((specialists.ROOT / "verification" / "bank.json").read_text(encoding="utf-8"))
    assert chosen == {"agent": "verification", "about": chosen["about"], "questions": {"routes": list(bank.ROUTES)},
                      "banks": ["verification.json"], "count": len(QUESTIONS)}


@pytest.mark.parametrize("question", QUESTIONS, ids=ids(QUESTIONS))
def test_a_sound_reading_of_each_question_comes_to_what_the_bank_expects_and_a_wrong_one_is_failed(question):
    want = question["live"]["target"]
    got = got_for(question)
    assert bank.faults(want, got) == [], bank.shown(got)
    assert bank.shown(got) and bank.faults(want, None) == ["nothing came back"]
    if want["state"] == "question":
        case = CASES[question["case"]]
        wrong = bank.as_got(v.propose(Stored(case["reading"]), case["ask"], case["result"], []), case)
        assert bank.faults(want, wrong) == ["came to proposed, expected question"]
        return
    asked = bank.as_got(v.propose(Stored({"targets": [], "article": [], "question": "Which point do you mean?"}), question["ask"],
                                  CASES[question["case"]]["result"], []), CASES[question["case"]])
    assert bank.faults(want, asked) == ["came to question, expected proposed"]
    # the same reading with one line's tolerance left to the product, or its source said otherwise, is another rule: the grader says so
    other = copy.deepcopy(question["sound"])
    first = other["targets"][0]
    if first["tolerance"] is None:
        first["source"] = "hand_calculation" if first["source"] != "hand_calculation" else "reference"
    else:
        first["tolerance"] = None
    assert bank.faults(want, got_for(question, other)), "a reading with another tolerance or source passed the grader"
    if len(want["targets"]) > 1:
        fewer = copy.deepcopy(question["sound"])
        fewer["targets"].pop()
        assert any("lines, expected" in fault for fault in bank.faults(want, got_for(question, fewer)))


def test_a_refused_answer_is_shown_in_the_models_own_words_so_a_report_says_what_was_refused():
    question = next(q for q in QUESTIONS if q["live"]["target"]["state"] == "proposed")
    case = CASES[question["case"]]
    said = {"targets": [], "article": [], "question": "It reads 999 MPa at some point, which one do you mean?"}
    got = bank.as_got(v.propose(Stored(said), question["ask"], case["result"], []), case)
    assert got["state"] == "refused" and got["answer"] == said
    assert bank.shown(got).startswith("refused: ") and "The model's answer: " in bank.shown(got) and "999 MPa at some point" in bank.shown(got)
    assert "The model's answer" not in bank.shown(got_for(question))
