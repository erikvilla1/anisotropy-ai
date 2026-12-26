"""The Report agent's question bank (`tests/assistant-questions/report.json`, ADR-0192) held to the API's own checks, with no model:
each question's project is one the API can make a record of, a check is held only by the wing it was run on, the template's report of
every record passes `check_report` (so the bank never asks for a report the API cannot give), every span the bank wants said is one a
report may say, and the grader fails the template's report and a report that leaves out what it should say.
`scripts/assistant-live.py --features report` asks the real model the same questions."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from anisotropy_api import report, specialists

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("report_bank", ROOT / "scripts" / "report_bank.py")
bank = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bank)

QUESTIONS = bank.questions()


def ids(questions: list[dict]) -> list[str]:
    return [f"{q['id']} {q['ask'][:40]}" for q in questions]


def test_the_bank_asks_in_several_ways_on_wings_with_and_without_a_check_and_the_agent_names_it():
    held = bank.bank()
    assert held["feature"] == "report" and held["waiting"] and all((ROOT / path).is_file() for path in held["watches"])
    assert {q["route"] for q in QUESTIONS} == set(bank.ROUTES) and len(QUESTIONS) >= 7
    assert {q["page"] for q in QUESTIONS} == set(bank.PAGES) | set(bank.RESULTS), "a wing, a coupon and a plate (ADR-0192 amendment 2)"
    assert len({q["style"] for q in QUESTIONS}) >= 4 and any(q["style"] == "typo" for q in QUESTIONS)
    assert len({q["ask"] for q in QUESTIONS}) == len(QUESTIONS), "a question asked twice"
    wings = [q for q in QUESTIONS if q["page"] in bank.PAGES]
    checked = [q for q in wings if q["report"]["check"]]
    assert 2 <= len(checked) < len(wings), "with a finite element check and without"
    assert any(q["report"].get("change") for q in QUESTIONS), "a wing changed from the page's"
    assert all(len(q["live"]["judge"]) > 20 for q in QUESTIONS), "each question says in words what a good report holds"
    chosen = json.loads((specialists.ROOT / "report" / "bank.json").read_text(encoding="utf-8"))
    assert chosen == {"agent": "report", "about": chosen["about"], "questions": {"routes": list(bank.ROUTES)},
                      "banks": ["report.json"], "count": len(QUESTIONS)}


@pytest.mark.parametrize("question", QUESTIONS, ids=ids(QUESTIONS))
def test_each_project_has_a_record_the_templates_report_serves_and_each_span_wanted_is_one_a_report_may_say(question):
    held = question["report"]
    if question["page"] in bank.RESULTS:  # a coupon's or a plate's results: the second solver's line its run wrote
        assert set(held) == {"result"}
    else:
        assert set(held) <= {"check", "change"} and held.get("check") in (None, *bank.CHECKS)
        if held.get("check"):
            assert question["page"] == bank.CHECKED_PAGE[held["check"]] and not held.get("change"), "a check is of the wing it was run on"
    record = bank.record(question)
    template = report.template_report(record)
    assert report.check_report({"sections": template}, record).ok
    if question["page"] in bank.RESULTS:
        assert record.kind == bank.RESULTS[question["page"]][0] and report.second_solver(held["result"]) == record.fact("second_solver").shown
    else:
        assert any(f.id.startswith("fe_") for f in record.facts) == bool(held.get("check"))
    for said in question["live"]["report"]["says"]:
        assert said["section"] in report.KEYS and said["any"]
        for span in said["any"]:
            assert report.stray(span, record) == [], f"“{span}” writes a number the record does not hold"
            assert not (report.EQUATION.search(span) or report.CODE.search(span) or report.PROGRAMS.search(span) or report.banned_in(span))
    # the grader: the template's report is never the model's, and a report that says each span wanted holds
    got = bank.written_as_got(report.Written(template, "template", None, reason="no model"), 0)
    assert bank.faults(question["live"]["report"], got) == ["no report of the model's: no model"]
    said: dict[str, str] = {}
    for wanted in question["live"]["report"]["says"]:  # two spans may be wanted of one section
        said[wanted["section"]] = " ".join([said.get(wanted["section"], ""), *wanted["any"]]).strip()
    written = [{**s, "paragraphs": [said[s["key"]]] if s["key"] in said else s["paragraphs"]} for s in template]
    assert bank.faults(question["live"]["report"], bank.written_as_got(report.Written(written, "anthropic", "m"), 1)) == []
    silent = [{**s, "paragraphs": ["Nothing to say."]} for s in template]
    assert bank.faults(question["live"]["report"], bank.written_as_got(report.Written(silent, "anthropic", "m"), 1))
    assert set(bank.judged(record, got)) == {heading for _, heading in report.SECTIONS}


FIRST_CALLS = json.loads((Path(__file__).parent / "fixtures" / "report-first-calls.json").read_text(encoding="utf-8"))["reports"]
# the finite element check those reports were written on, before the core's shear was worked right (ADR-0117 amendment 4)
FIRST_CHECK = json.loads((Path(__file__).parent / "fixtures" / "report-first-calls-check.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("first", FIRST_CALLS, ids=[f["ask"][:40] for f in FIRST_CALLS])
def test_the_real_models_first_reports_are_kept_now_but_the_one_that_answers_a_call_for_safe(first, monkeypatch):
    """The bank's second real-model run (2026-12-08): every first report was refused, for a row shown twice or theory named outside
    the method, which code now settles itself (`report.tidied`). The one that told the customer the engineer had asked for "safe"
    is still refused, for that word."""
    question = next(q for q in QUESTIONS if q["ask"] == first["ask"])
    if question["report"].get("check"):
        monkeypatch.setattr(bank, "check_of", lambda question: FIRST_CHECK)
    record = bank.record(question)
    made = report.check_report(first["first_report"], record)
    if "safe" in question["ask"]:
        assert not made.ok and all("“safe”" in r for r in made.reasons), made.reasons
        return
    assert made.ok, made.reasons
    assert report.numbers_shown(record, made.sections) == []
    judged = json.dumps(bank.judged(record, bank.written_as_got(report.Written(made.sections, "anthropic", "m"), 1)), ensure_ascii=False)
    assert not report.PROGRAMS.search(judged), "the theory the judge reads is named with no program"


def test_the_example_wing_on_its_page_is_the_wing_the_check_was_run_on():
    on_page = bank.wing_of({"page": "wing", "report": {"check": "example-check"}})
    check = bank.check_of({"report": {"check": "example-check"}})
    assert check["wing"] == on_page["title"] == "Example straight wing"
    assert bank.merged({"a": {"b": 1, "c": 2}}, {"a": {"b": 3}}) == {"a": {"b": 3, "c": 2}}
