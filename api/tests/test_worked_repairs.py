"""The worked repair examples (ADR-0242): each is told in our own words with its source and page and no number of it, they stand in places
of their own beside the shelf so no page loses its place, a floor holds how often the right one is found, and the free check of the
library (`scripts/check-reference-library.py`) finds nothing wrong, and finds each fault it is there for."""

from __future__ import annotations

import copy
import importlib.util
import json
import re
from pathlib import Path

import pytest
import yaml

from anisotropy_api import theory
from reference_questions import entries as older_questions
from test_theory import NEVER_SHOWN

REPO = Path(__file__).resolve().parents[2]
QUESTIONS = json.loads((Path(__file__).parent / "fixtures" / "worked-repair-questions.json").read_text(encoding="utf-8"))

spec = importlib.util.spec_from_file_location("check_reference_library_under_test", REPO / "scripts" / "check-reference-library.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)


def test_every_example_is_told_in_words_with_its_source_and_page_and_none_of_its_numbers():
    held, files = theory.worked_repair_sections(), list(theory.worked_repairs().values())
    assert len(held) == len(files) == len(list(theory.WORKED_REPAIRS.glob("*.json"))) >= 20
    for section, entry in zip(held, files):
        source = entry["source"]
        body, cited = section.text.rsplit("\n\nSource: ", 1)
        assert section.id == f"worked-repairs:{entry['id']}" and section.document == "Worked repair examples" and section.title == entry["name"]
        for said in (entry["means"], *entry["method"], entry["came_out"], entry["lesson"], theory.WORKED_REPAIR_RULE):
            assert said in body, (entry["id"], said)
        assert not re.search(r"\d", section.title + body + section.also), entry["id"]  # nothing a model could copy as the project's
        for said in (source["report"], source["title"], source["authors"], str(source["year"]), source["rights"], *source["pages"]):
            assert said.rstrip(".") in cited, (entry["id"], said)
        assert (source["url"] or "") in cited and source.get("label", "") in cited, entry["id"]
        assert not NEVER_SHOWN.search(f"{section.title}\n{body}"), entry["id"]
        assert entry["values"] and "values" not in section.text, entry["id"]


def test_an_example_has_a_place_of_its_own_so_no_older_question_loses_a_page():
    shelf = theory.shelf_sections()
    assert not any(section.subject == "worked-repairs" for section in shelf) and "worked-repairs" not in theory.SHELF_SUBJECTS
    for question in [entry["question"] for entry in older_questions()][::8]:
        pages, both = theory.find(question, among=shelf, limit=4), theory.find_on_shelf(question, limit=4)
        assert both[:len(pages)] == pages, question  # the shelf's answer is what it was, and the examples follow it
        assert all(section.subject == "worked-repairs" for section, _ in both[len(pages):]) and len(both) <= len(pages) + theory.EXAMPLES_SHOWN
    for among in (None, theory.wing_sections(), theory.repair_sections(), theory.part_sections()):  # nor a page's own search
        assert not any(section.subject == "worked-repairs" for section, _ in theory.find("bonded doubler repair of a stiffener", among=among, limit=10))


def test_a_question_the_pages_answer_better_brings_no_example():
    for question in ("what does tsai-wu mean", "what is an airfoil", "how do I fix an edge so it can't move or rotate", "zzqx"):
        assert theory.find_worked_repairs(question) == [], question


@pytest.mark.parametrize("written_by", sorted({question["written_by"] for question in QUESTIONS}))
def test_at_least_eighteen_of_twenty_questions_bring_the_right_example_in_the_first_three(written_by):
    # one set was written while the examples were, the other by someone who had not seen the search; both are asked once an example
    asked = [question for question in QUESTIONS if question["written_by"] == written_by]
    ids = {section.id for section in theory.worked_repair_sections()}
    assert len(asked) == 20 and {question["section"] for question in asked} == ids
    found = [question["section"] in [section.id for section, _ in theory.find_worked_repairs(question["question"])[:3]] for question in asked]
    assert sum(found) >= 18, [question["question"] for question, right in zip(asked, found) if not right]


def test_the_free_check_finds_nothing_wrong_in_the_library(capsys):
    assert check.main([]) == 0, capsys.readouterr().out


def _entry() -> dict:
    return copy.deepcopy(theory.worked_repairs()["one-sided-doubler-overlap"])


@pytest.mark.parametrize(("spoil", "said"), [
    (lambda e: e["source"].pop("pages"), "nothing in source.pages"),
    (lambda e: e.update(id="another"), "not its file's name"),
    (lambda e: e["source"].update(rights="Copyright of its publisher"), "may we use it"),
    (lambda e: e["method"].append("Make it 25 mm long."), "a number in its words"),
    (lambda e: e["values"][0].update(page="999"), "not among its source's pages"),
    (lambda e: e["values"][0].update(page=""), "no page for"),
    (lambda e: e["source"].update(report="MIL-HDBK-17-3F, Volume 3 of 5"), "no longer in force"),
])
def test_the_free_check_finds_each_fault_of_an_example(spoil, said):
    entry = _entry()
    assert check.example_faults(entry, entry["id"]) == []
    spoil(entry)
    faults = check.example_faults(entry, "one-sided-doubler-overlap")
    assert len(faults) == 1 and said in faults[0], faults


def test_the_free_check_finds_what_is_there_twice_a_link_that_is_gone_and_a_value_that_no_longer_matches(tmp_path):
    entry = _entry()
    section = theory.worked_repair_section(entry)
    again = theory.worked_repair_section({**entry, "id": "again", "name": "The same under another name"})
    found = check.twice([entry, {**entry, "id": "again"}], (section, again))
    assert any("place in a report twice" in line for line in found) and any("nearly the same words" in line for line in found), found

    broken, unsure = check.links((section,), [entry], ask=lambda url: "broken: 404")
    assert len(broken) == 1 and entry["source"]["url"] in broken[0] and unsure == []
    assert check.links((section,), [entry], ask=lambda url: "not checked: 403")[0] == []  # refused is not gone

    entry["values"] = [{"what": "Overlap", "value": "2", "unit": "in", "page": "A-3", "is": "given"}]
    (tmp_path / "examples").mkdir()
    (tmp_path / "sources.yaml").write_text(yaml.safe_dump({"r": {"report": entry["source"]["report"], "pages": [{"from": 10, "to": 20, "prefix": "A-", "offset": 9}]}}))
    kept = {"source": {"key": "r"}, "given": [{"q": "Overlap", "v": 2, "unit": "in", "pdf": 12}], "results": []}
    (tmp_path / "examples" / f"{entry['checked']['record']}.yaml").write_text(yaml.safe_dump(kept))
    assert check.against([entry], tmp_path) == []
    entry["values"][0]["value"] = "3"
    assert len(check.against([entry], tmp_path)) == 2  # what we hold is not the copy's, and the copy's is not held
