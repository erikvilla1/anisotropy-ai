"""The scored reference questions (ADR-0178): every file `fixtures/*-reference-questions.json` is read, each entry names a section its
search holds, the set holds every question another test pins, and a search ranks by meaning only where the rule holds: found first at
least as often as by words alone, and no question out of the first three. `reference_questions.py` prints the table ADR-0178 quotes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_api import meaning, theory
from reference_questions import PATTERN, entries, files, score, search

REPO = Path(__file__).resolve().parents[2]


def test_every_scored_question_file_is_three_strings_an_entry_naming_a_section_its_search_holds():
    assert files() and PATTERN == "*-reference-questions.json"
    found = entries()
    assert len(found) >= 150
    for entry in found:
        name, among = search(entry["subject"])
        assert entry["section"] in {section.id for section in among}, (entry["file"], entry["question"], name)
        assert entry["question"].strip() == entry["question"] and entry["question"], entry
    counted = {}
    for entry in found:
        counted[(entry["question"], entry["subject"], entry["section"])] = counted.get((entry["question"], entry["subject"], entry["section"]), 0) + 1
    assert max(counted.values()) == 1  # no question twice


def test_the_set_holds_every_question_another_test_pins_to_a_section():
    import test_theory

    asked = {(entry["question"], entry["section"]) for entry in entries()}
    pinned = {**test_theory.WING_ASKS, **test_theory.OTHER_WORDS, **test_theory.REPAIR_ASKS}
    banks = [json.loads(path.read_text(encoding="utf-8")) for path in sorted((REPO / "tests" / "assistant-questions").glob("*.json"))]
    for bank in banks:
        if not bank.get("waiting"):
            pinned.update({question["ask"]: section for question in bank["questions"] for section in question.get("sections", [])})
    missing = sorted(set(pinned.items()) - asked)
    assert not missing, f"questions the tests pin that the scored set does not hold: {missing}"


def test_a_search_ranks_by_meaning_only_where_it_finds_the_section_first_as_often_and_loses_none_of_the_first_three():
    if meaning.model() is None:  # raises where the model is required (CI)
        pytest.skip("the embedding model is not fetched here: python3 scripts/fetch-embedding-model.py (ADR-0178)")
    scores = score()
    fused = [name for name, subjects in scores.searched.items() if subjects <= theory.MEANING_SUBJECTS]
    assert fused, "no search ranks by meaning: the switch or the set is empty"
    for name in fused:
        assert scores.rule_holds(name), (name, scores.searches[name], scores.lost[name])
