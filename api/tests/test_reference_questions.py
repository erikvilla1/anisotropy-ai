"""The scored reference questions (ADR-0178): every file `fixtures/*-reference-questions.json` is read, each entry names a section its
search holds, the set holds every question another test pins, and a search ranks by meaning only where the rule holds: found first at
least as often as by words alone, and no question out of the first three. `reference_questions.py` prints the table ADR-0178 quotes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_api import meaning, theory
from reference_questions import PATTERN, entries, files, ranking, score, search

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


def test_the_one_shelf_ranks_by_words_alone_and_finds_most_questions_of_every_search_among_its_first_three():
    # ADR-0211: the one search every agent calls holds every section of every subject, the library's materials and our worked examples.
    # Over it the fusion with meaning failed ADR-0178's rule (it put seven questions out of the first three to gain ten), so it ranks by
    # words alone; each question is scored by the search it was written for, and a floor keeps the shelf from drifting under it.
    among = theory.shelf_sections()
    assert not {section.subject for section in among} <= theory.MEANING_SUBJECTS, "the shelf ranks by words alone"
    assert {section.subject for section in theory.sections()} | set(theory.SHELF_SUBJECTS) == {section.subject for section in among}
    asked = first = three = 0
    by_search: dict[str, list[int]] = {}
    for entry in entries():
        words = ranking(entry["question"], among, False)
        name = search(entry["subject"])[0]
        counted = by_search.setdefault(name, [0, 0, 0])
        counted[0] += 1
        counted[1] += words[:1] == [entry["section"]]
        counted[2] += entry["section"] in words[:3]
        asked, first, three = asked + 1, first + (words[:1] == [entry["section"]]), three + (entry["section"] in words[:3])
    assert three >= 0.80 * asked and first >= 0.60 * asked, (first, three, asked)
    shelf = by_search["shelf"]  # the questions of a material or a worked example, which only this search finds
    assert shelf[2] >= shelf[0] - 1 and shelf[1] >= 0.75 * shelf[0], shelf
    for name, (n, _, found) in by_search.items():
        assert found >= 0.60 * n, (name, found, n)
