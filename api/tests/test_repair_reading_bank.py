"""The bank of the reading of a whole repair message (`tests/assistant-questions/repair-reading.json`, ADR-0254) held to its own rules and to the grader."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest
from repair_readings import FLUSH, ON_TOP, SCARF, flush, on_top, scarf

from anisotropy_api import repair_reader
from anisotropy_api.planner import Planned
from anisotropy_api.repair_setup import ASKS

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import repair_reading_bank as bank  # noqa: E402

EVERY = bank.questions()


def got(raw: dict, message: str) -> dict:
    checked = repair_reader.check(raw, message)
    assert checked.reasons == []
    return bank.as_got(Planned("proposed", steps=checked.steps, writer="claude"))


def test_the_bank_holds_every_kind_and_the_agents_file_names_it():
    held = bank.bank()
    assert held["feature"] == bank.FEATURE and all((ROOT / path).is_file() for path in [*held["watches"], *held["records"]])
    assert {q["live"]["repair"].get("kind") for q in EVERY} >= {"external", "flush", "scarf"} and any(not q["live"]["repair"] for q in EVERY)
    chosen = json.loads((ROOT / "api" / "specialists" / "reader" / "bank.json").read_text(encoding="utf-8"))
    others = json.loads((ROOT / "tests" / "assistant-questions" / "plate-reading.json").read_text(encoding="utf-8"))["questions"]
    assert "repair-reading.json" in chosen["banks"] and chosen["count"] == len(EVERY) + len(others)


@pytest.mark.parametrize("question", EVERY, ids=[q["id"] for q in EVERY])
def test_a_question_wants_only_what_a_reading_holds(question):
    want = question["live"]["repair"]
    assert set(want) <= {"kind", "values", "may", "layups", "sense", "through", "across", "asks", "settle", "not_used"}
    assert all(what in ASKS for one in want.get("asks", []) for what in one.partition(" x")[0].split("|"))
    assert all(words in question["ask"] for words in want.get("not_used", []))
    assert all(isinstance(size, int | float) for size in want.get("may", {}).values())  # a value that may be read is graded too


def test_a_value_with_two_right_places_or_none_needed_is_still_graded_for_its_size():
    want = {"values": {"laminate.ply_thickness|both.ply_thickness": 0.00019, "damage.diameter": 0.03, "taper.step_length": 0.00762, "glue.thickness": 0.00015}, "may": {"load.force_per_width": 240000}}
    held = got(on_top(), ON_TOP)
    assert bank.faults(want, held) == []
    assert any("ply_thickness" in why for why in bank.faults({"values": want["values"] | {"laminate.ply_thickness|both.ply_thickness": 0.0002}, "may": want["may"]}, held))
    assert any("load.force_per_width" in why for why in bank.faults({"values": want["values"], "may": {"load.force_per_width": 1}}, held))


@pytest.mark.parametrize(("start", "raw", "message"), [("Our skin", on_top, ON_TOP), ("Flush repair of a 16", scarf, SCARF)])
def test_a_right_reading_holds_the_banks_own_question(start, raw, message):
    question = next(q for q in EVERY if q["ask"].startswith(start))
    assert question["ask"] == message and bank.faults(question["live"]["repair"], got(raw(), message)) == []


def test_a_wrong_value_a_value_too_many_and_a_needless_question_are_each_a_miss():
    want = copy.deepcopy(next(q for q in EVERY if q["ask"].startswith("Our skin"))["live"]["repair"])
    want["values"]["damage.diameter"] = 0.031
    del want["values"]["glue.thickness"]
    want["settle"] = want["settle"][:-1]
    found = bank.faults(want, got(on_top(), ON_TOP))
    assert len(found) == 3 and any("damage.diameter" in line for line in found) and any("need not" in line for line in found) and any("no such value" in line for line in found)
    assert "messages with no miss: 0 of 1" in bank.score([({"live": {"repair": want}}, got(on_top(), ON_TOP))])


def test_what_is_no_repair_is_right_only_when_it_is_told_so():
    refused = bank.as_got(Planned("refused", reason=repair_reader.NOT_THIS))
    assert bank.faults({}, refused) == [] and bank.faults({}, got(flush(), FLUSH)) != [] and bank.shown(refused).startswith("no reading")
