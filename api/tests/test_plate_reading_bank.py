"""The bank of the reading of a plate problem (`tests/assistant-questions/plate-reading.json`, ADR-0232) held to its own rules and to the
grader, with no model: each statement asks something of every kind of field, what it wants is what its own words say, and the grader
faults a reading that gives a value with no mark where a mark is wanted."""

from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

import pytest
from statement_readings import COPIED, FULL, copied, full

from anisotropy_api import statement_reader
from anisotropy_api.planner import Planned

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import plate_reading_bank as bank  # noqa: E402

EVERY = bank.questions()
SHOWS = "".join((ROOT / "api" / "src" / "anisotropy_api" / name).read_text(encoding="utf-8") for name in ("statement_reader.py", "reading_core.py"))


def got(raw: dict, statement: str) -> dict:
    shown, reasons = statement_reader.judge(raw, statement)
    assert reasons == []
    return {"state": "proposed", "reason": None, "writer": "claude", "raw": raw, "reading": shown}


def test_the_bank_asks_of_every_field_in_enough_ways_and_the_agents_file_names_it():
    held = bank.bank()
    assert held["feature"] == bank.FEATURE and all((ROOT / path).is_file() for path in [*held["watches"], *held["records"]])
    assert len({q["ask"] for q in EVERY}) == len(EVERY) >= 35 and any(q["style"] == "typo" for q in EVERY)
    asked = [name for q in EVERY for name in q["live"]["reading"]]
    assert all(asked.count(name) >= 5 for name in statement_reader.FIELDS), {name: asked.count(name) for name in statement_reader.FIELDS}
    assert all(set(q["live"]["reading"]) <= set(statement_reader.ABOUT) and len(q["live"]["judge"]) > 20 and q["source"] for q in EVERY)
    assert any(not q["live"]["reading"] for q in EVERY), "a statement that is no plate"
    chosen = json.loads((ROOT / "api" / "specialists" / "reader" / "bank.json").read_text(encoding="utf-8"))
    assert chosen["agent"] == statement_reader.AGENT and chosen["banks"][0] == "plate-reading.json" and chosen["count"] >= len(EVERY)


@pytest.mark.parametrize("question", EVERY, ids=[q["id"] for q in EVERY])
def test_every_mark_wanted_is_one_the_reader_can_give(question):
    for name, want in question["live"]["reading"].items():
        for wanted in [*want.get("marked", []), *filter(None, [want.get("or_marked")])]:
            assert all(f'"{code}"' in SHOWS for code in wanted.split("|")), f"{name}: {wanted}"


def test_a_right_reading_holds_and_a_wrong_or_unmarked_value_is_a_miss_of_its_field():
    want = {"size": {"x_mm": 400, "y_mm": 200, "ply_mm": 0.125}, "layup": {"plies": ["0/45/-45/90/90/-45/45/0"], "clean": True}, "zero": {"along": "x"},
            "supports": {"held": {"all_edges": {"deflection": "held", "rotation": "free", "normal": "free"}}}, "loads": {"are": [{"quantity": "pressure", "si": 2000}], "count": 1},
            "units": {"clean": True}, "asks": {"are": ["deflection"]}}
    assert bank.faults(want, got(full(), FULL)) == []
    wrong = copy.deepcopy(want)
    wrong["size"]["x_mm"], wrong["zero"] = 410, {"along": "x", "marked": ["zero_assumed"]}
    found = bank.graded(wrong, got(full(), FULL))
    assert [name for name, why in found.items() if why] == ["size", "zero"]
    assert "Fields read right: 5 of 7" in bank.score([({"live": {"reading": wrong}}, got(full(), FULL))])


def test_the_banks_own_expectation_of_the_copied_report_holds_for_a_right_reading():
    question = next(q for q in EVERY if "TP-3007" in q["source"])
    want = {**question["live"]["reading"], "layup": {"plies": question["live"]["reading"]["layup"]["plies"][:3], "marked": ["several"]}}  # the test's passage has three
    assert bank.faults(want, got(copied(), COPIED)) == []


def test_a_statement_that_is_no_plate_is_right_only_when_it_is_told_so():
    refused = Planned("refused", reason=statement_reader.NOT_A_PLATE)
    assert bank.faults({}, bank.as_got(refused)) == [] and bank.faults({}, got(full(), FULL)) != []
    assert bank.graded({"size": {}}, bank.as_got(refused))["size"][0].startswith("no reading")
