"""The bank of the start of a part from words (`tests/assistant-questions/part-start.json`, ADR-0206 amendment 1) held to the planner's
own guards, with no model: each expectation is of its own statement, the plainest answer that meets it passes `part_start.check_start`
and comes to the very description the bank wants, and the grader faults an answer that is another part. Every statement is made up."""

import json
import sys
from pathlib import Path

import pytest

from anisotropy_api import part_start, specialists
from anisotropy_api.planner import Planned

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import part_start_bank as bank  # noqa: E402

EVERY = bank.questions()


def ids(questions):
    return [q["id"] for q in questions]


def test_the_bank_asks_enough_in_enough_ways_and_the_planners_file_names_it():
    held = bank.bank()
    assert held["feature"] == bank.FEATURE and held["waiting"] and all((ROOT / path).is_file() for path in [*held["watches"], *held["records"]])
    assert len(EVERY) >= 12 and {q["route"] for q in EVERY} == {bank.ROUTE}
    assert len({q["style"] for q in EVERY}) >= 6 and any(q["style"] == "typo" for q in EVERY) and len({q["ask"] for q in EVERY}) == len(EVERY)
    wanted = [q["live"]["shape"] for q in EVERY]
    assert {w["state"] for w in wanted} == set(bank.STATES)
    assert sum(w["state"] == "proposed" and not w["description"]["holes"] for w in wanted) >= 2, "a panel with no hole"
    assert sum(w["state"] == "proposed" and len(w["description"]["holes"]) > 1 for w in wanted) >= 1, "several holes"
    assert all(len(q["live"]["judge"]) > 20 for q in EVERY), "each question says in words what a good answer holds"
    chosen = specialists.bank("part-start")
    assert chosen["questions"] == {"route": bank.ROUTE} and chosen["banks"] == ["part-start.json"] and chosen["count"] == len(EVERY)


@pytest.mark.parametrize("question", EVERY, ids=ids(EVERY))
def test_the_plainest_answer_that_meets_an_expectation_passes_the_guards_and_is_the_part_the_bank_wants(question):
    want = question["live"]["shape"]
    statement = question["ask"]
    raw = bank.reference_answer(want, part_start.ARGS)
    checked = part_start.check_start(raw, statement)
    if want["state"] == "proposed":
        assert checked.ok and checked.question is None, checked.reasons
        made = Planned("proposed", steps=checked.steps, unread=checked.unread, writer="claude")
        assert bank.faults(want, bank.as_got(made)) == []
        assert checked.steps[-1]["change"]["words"] == statement
        for span in want.get("leaves", []):
            assert bank.plain(span) in bank.plain(statement), f"“{span}” is not in the statement"
    elif want["state"] == "question":
        assert checked.ok and checked.question and not checked.steps, checked.reasons
        assert bank.faults(want, bank.as_got(Planned("question", question=checked.question, writer="claude"))) == []
    else:
        assert not checked.ok and checked.unread and not checked.steps
        refused = Planned("refused", unread=checked.unread, reason="; ".join(checked.reasons), writer="claude")
        assert bank.faults(want, bank.as_got(refused)) == []


def test_the_grader_faults_another_part_a_size_taken_from_the_analysis_and_another_state():
    question = EVERY[0]
    want = question["live"]["shape"]
    good = part_start.check_start(bank.reference_answer(want, part_start.ARGS), question["ask"])
    got = bank.as_got(Planned("proposed", steps=good.steps, writer="claude"))
    other = json.loads(json.dumps(got))
    other["description"]["panel"]["width_mm"] += 1
    assert any("the part stated is" in fault for fault in bank.faults(want, other))
    taken = {**got, "placed": [*got["placed"], "plies 0.125 mm thick"]}
    assert bank.faults(want, taken) == ["“0.125 mm” was taken as a size of the shape"]
    assert bank.faults(want, {**got, "state": "question", "question": "Which?"}) == ["question where proposed was wanted: Which?"]
    assert bank.faults(want, None) == ["the model gave no answer"]
    assert "Draw a flat panel 320 mm long and 48 mm wide" in bank.shown(got)
