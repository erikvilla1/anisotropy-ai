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
    panels = [w for w in wanted if w["state"] == "proposed" and "design" not in w and "changes" not in w]
    sized = [q for q in EVERY if "held" in q]
    assert len({q["held"]["design"] for q in sized}) >= 3 and {q["live"]["shape"]["state"] for q in sized} == set(bank.STATES), "sizes changed on parts of several designs (ADR-0215)"
    assert any(len(q["live"]["shape"].get("changes", {})) > 1 for q in sized) and any(q["live"]["shape"].get("leaves") for q in sized)
    assert sum(not w["description"]["holes"] for w in panels) >= 2, "a panel with no hole"
    assert sum(len(w["description"]["holes"]) > 1 for w in panels) >= 1, "several holes"
    designs = [q for q in EVERY if "design" in q["live"]["shape"]]
    assert len({q["live"]["shape"]["design"] for q in designs}) >= 3, "parts the library holds a design of (ADR-0215), of several kinds"
    assert sum(bool(q["live"].get("shown")) and "design" not in q["live"]["shape"] for q in EVERY) >= 1, "a design shown that the part is not"
    assert all(len(q["live"]["judge"]) > 20 for q in EVERY), "each question says in words what a good answer holds"
    chosen = specialists.bank("part-start")
    assert chosen["questions"] == {"route": bank.ROUTE} and chosen["banks"] == ["part-start.json"] and chosen["count"] == len(EVERY)


STARTS = [q for q in EVERY if "held" not in q]
SIZED = [q for q in EVERY if "held" in q]


@pytest.mark.parametrize("question", SIZED, ids=ids(SIZED))
def test_the_plainest_answer_to_a_size_change_passes_the_guards_and_changes_the_sizes_the_bank_wants(question):
    want = question["live"]["shape"]
    sentence = question["ask"]
    part, description = bank.part_of(question)
    checked = part_start.check_resize(bank.reference_answer(want, part_start.ARGS), sentence, part, description)
    if want["state"] == "proposed":
        assert checked.ok and checked.question is None, checked.reasons
        got = bank.as_got(Planned("proposed", steps=checked.steps, unread=checked.unread, writer="claude"))
        assert bank.faults(want, got) == []
        assert got["description"]["sizes"] == {**description["sizes"], **want["changes"]} and got["design"]["sizes"] == got["description"]["sizes"]
        for span in want.get("leaves", []):
            assert bank.plain(span) in bank.plain(sentence), f"“{span}” is not in the sentence"
        # the grader faults a size left as it was, a size changed to another value and a size the sentence does not ask to change
        name, value = next(iter(want["changes"].items()))
        assert bank.faults(want, {**got, "changes": {k: v for k, v in got["changes"].items() if k != name}})
        assert bank.faults(want, {**got, "changes": {**got["changes"], name: value + 1}})
        other = next(size["name"] for size in part["sizes"] if size["name"] not in want["changes"])
        assert bank.faults(want, {**got, "changes": {**got["changes"], other: 1}})
    elif want["state"] == "question":
        raw = {"steps": [], "question": "To what length, or by how much?", "unread": []}
        checked = part_start.check_resize(raw, sentence, part, description)
        assert checked.ok and checked.question and not checked.steps, checked.reasons
        assert bank.faults(want, bank.as_got(Planned("question", question=checked.question, writer="claude"))) == []
    else:
        assert not checked.ok and checked.unread and not checked.steps
        refused = Planned("refused", unread=checked.unread, reason="; ".join(checked.reasons), writer="claude")
        assert bank.faults(want, bank.as_got(refused)) == []


@pytest.mark.parametrize("question", STARTS, ids=ids(STARTS))
def test_the_plainest_answer_that_meets_an_expectation_passes_the_guards_and_is_the_part_the_bank_wants(question):
    want = question["live"]["shape"]
    statement = question["ask"]
    raw = bank.reference_answer(want, part_start.ARGS)
    # the library's own find on the statement's words, as the route asks it: the designs the model would be shown
    found, recipes = part_start.library_for(statement)
    designs = part_start.shown_designs(found)
    # (the meaning model, where it is installed, may show more: the bank names the ones the words name)
    assert set(question["live"].get("shown", [])) <= {d["design"] for d in designs}, "the designs the bank says this statement is shown are shown"
    checked = part_start.check_start(raw, statement, None, designs, recipes)
    if want["state"] == "proposed" and "design" in want:
        assert checked.ok and checked.question is None, checked.reasons
        made = Planned("proposed", steps=checked.steps, unread=checked.unread, writer="claude")
        assert bank.faults(want, bank.as_got(made)) == []
        for span in want.get("leaves", []):
            assert bank.plain(span) in bank.plain(statement), f"“{span}” is not in the statement"
        # the grader faults the part stated by its own sizes, a size the statement did not give, and a size left as the design has it
        assert bank.faults(want, {**bank.as_got(made), "design": None})
        got = bank.as_got(made)
        if got["proposed"]:
            assert bank.faults(want, {**got, "proposed": got["proposed"][1:]})
        assert bank.faults(want, {**got, "proposed": [*got["proposed"], next(iter(want["sizes"]))]})
    elif want["state"] == "proposed":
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
