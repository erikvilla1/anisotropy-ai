"""The Report agent's question bank (`tests/assistant-questions/report.json`, ADR-0192) read and graded by code.

A question is what an engineer asks of a report on a wing's page ("wing" holds the example wing, "wing-caps" the example with spar
caps), with the project as it stands: the page's wing, changed as the question says (`report.change`), with the example's finite
element check when the question says the project holds one (`report.check`). Or it is asked on a coupon's or a plate's results
(ADR-0192 amendment 2): "results" holds the tension coupon the page's run was of, "plate-results" the plate clamped at its bottom and
pulled at its top; the record is the setup and the fact sheet that run wrote, with the second solver's line the question names
(`report.result`). The model is shown the record code makes of that
project and the engineer's words, and writes the report's five sections; `report.check_report` keeps them or refuses them. The bank
says what a right report holds in terms code can read: it is the model's, not the template's that stands when the model's is refused
twice, and a section's words carry one of the spans named (`says`). The words the engineer would hand a customer are a judge's to
grade (`live.judge`), as in every bank (ADR-0121).

Used by `api/tests/test_report_bank.py`, which holds the bank to the API's own checks with no model, and by
`scripts/assistant-live.py`, which asks the real model. Nothing here calls a model."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "report.json"
FEATURE = "report"
ROUTES = ("report",)
# The wing each page holds (the pages of tests/assistant-questions/harness.ts a report is asked on), and the checks a project may hold.
PAGES = {"wing": ROOT / "tests" / "fixtures" / "wing" / "example-answer.json", "wing-caps": ROOT / "tests" / "fixtures" / "wing" / "caps-answer.json"}
CHECKS = {"example-check": ROOT / "tests" / "fixtures" / "wing" / "example-check.json"}
CHECKED_PAGE = {"example-check": "wing"}  # the page whose wing, unchanged, each check was run on
FIXTURES = ROOT / "tests" / "fixtures"
_PLIES = {"ply_1": "45", "ply_2": "0", "ply_3": "-45", "ply_4": "90", "symmetric": "yes"}
# A coupon's or a plate's results page: the kind, the run's fact sheet, and the project's setup that run was of (its rows as the
# page's values hold them: tests/fixtures/studio/values.json, tests/fixtures/studio-plate-clamped/values.json)
RESULTS = {
    "results": ("coupon", FIXTURES / "studio" / "explanation.json",
                {"form": {"test": "unnotched tension", "units": "mm-MPa", "length": "250", "width": "25", "tab_length": "56",
                          "library": "im7-8552", **_PLIES, "control": "displacement", "value": "1", "element_size": "5"},
                 "plate": {"supports": [], "loads": [], "regions": []}}),
    "plate-results": ("plate", FIXTURES / "studio-plate-clamped" / "explanation.json",
                      {"form": {"test": "plate", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", **_PLIES,
                                "element_size": "6.25"},
                       "plate": {"supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6], "value": ""}],
                                 "loads": [{"region": "Edge-Top", "kind": "force", "dof": 2, "total": "10000"}], "regions": []}}),
}


def bank() -> dict[str, Any]:
    return json.loads(BANK.read_text(encoding="utf-8"))


def questions() -> list[dict[str, Any]]:
    """The bank's questions, each with its id (`report#n`, as the other banks' are named)."""
    return [{**q, "id": f"{FEATURE}#{n}", "feature": FEATURE, "project": RESULTS[q["page"]][0] if q["page"] in RESULTS else "wing"}
            for n, q in enumerate(bank()["questions"], 1)]


def merged(base: dict[str, Any], change: dict[str, Any]) -> dict[str, Any]:
    """A wing with a question's change laid over it, table by table."""
    out = copy.deepcopy(base)
    for key, value in change.items():
        out[key] = merged(out[key], value) if isinstance(value, dict) and isinstance(out.get(key), dict) else copy.deepcopy(value)
    return out


def wing_of(question: dict[str, Any]) -> dict[str, Any]:
    page = json.loads(PAGES[question["page"]].read_text(encoding="utf-8"))["wing"]
    return merged(page, question["report"].get("change") or {})


def check_of(question: dict[str, Any]) -> dict[str, Any] | None:
    name = question["report"].get("check")
    if name is None:
        return None
    found = json.loads(CHECKS[name].read_text(encoding="utf-8"))
    return found.get("report") or found


def record(question: dict[str, Any]) -> Any:
    """The record the API makes of the question's project (`main._report_record`): the wing's hand calculation worked by the engine,
    and its finite element check when the project holds one; a coupon's or a plate's setup and its run's fact sheet."""
    from anisotropy_engine.wing.analysis import analyze_wing
    from anisotropy_engine.wing.wing_file import wing_from_dict, wing_report

    from anisotropy_api import planner, report, setup_tools

    if question["page"] in RESULTS:
        kind, sheet, content = RESULTS[question["page"]]
        facts = json.loads(sheet.read_text(encoding="utf-8"))["facts"]
        return report.coupon_record(kind, setup_tools.read_setup(content), facts, result=question["report"].get("result"),
                                    materials=planner.library(), title="Bank", run={"job": "bank"})

    wing = wing_of(question)
    stated, envelope = wing_from_dict(wing)
    worked = wing_report(analyze_wing(stated, envelope), wing["units"], wing["envelope"]["speed_unit"])
    check = check_of(question)
    return report.wing_record(wing, worked, check, engine_version="bank", check_run=None if check is None else {"job": "bank"})


def plain(text: str) -> str:
    return " ".join(str(text).replace("−", "-").lower().split())


def written_as_got(written: Any, calls: int) -> dict[str, Any]:
    """`report.Written` in the shape the grader reads, with the number of calls it took."""
    return {"writer": written.writer, "withheld": written.withheld, "reason": written.reason, "calls": calls,
            "sections": [{"key": s["key"], "paragraphs": list(s["paragraphs"]), "theory": list(s["theory"]), "rows": list(s["rows"])}
                         for s in written.sections]}


def faults(want: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    """What is wrong with a report against the bank's expectation (`live.report`); none when it holds. `got` is `written_as_got`'s."""
    if got is None:
        return ["the model gave no answer in this run"]
    if got["writer"] == "template":
        return [f"the model's report was refused twice: {got['reason']}" if got["withheld"] else f"no report of the model's: {got['reason']}"]
    words = {s["key"]: plain(" ".join(s["paragraphs"])) for s in got["sections"]}
    out = []
    for said in want.get("says", []):
        if not any(plain(span) in words.get(said["section"], "") for span in said["any"]):
            out.append(f"its {said['section']} says none of " + ", ".join(f"“{span}”" for span in said["any"]))
    return out


def shown(got: dict[str, Any] | None) -> str:
    """One line of what the report says, for the run's report."""
    if got is None:
        return "the model gave no answer in this run"
    if got["writer"] == "template":
        return f"the template's report stood: {got['reason']}"
    again = " (on its second call)" if got["calls"] > 1 else ""
    return f"written{again}: " + " | ".join(f"{s['key']}: {' '.join(s['paragraphs'])[:120]}" for s in got["sections"])


def judged(record: Any, got: dict[str, Any]) -> dict[str, Any]:
    """The report as an engineer would read it, for the judge: each section's heading, the verdict and the limits where the page places
    them, the words, the theory it rests on by name, and its table as the record prints it."""
    from anisotropy_api import report

    return {s["heading"]: {**({"verdict": s["verdict"]} if s["verdict"] else {}), **({"limits, as code states them": s["stated"]} if s["stated"] else {}),
                           "words": s["paragraphs"],
                           **({"rests on": [t["cited"] for t in s["theory"]]} if s["theory"] else {}),
                           **({"table": [f"{r['label']}: {r['value']} {r['unit']}".strip() for r in s["rows"]]} if s["rows"] else {})}
            for s in report.shown(record, got["sections"])}
