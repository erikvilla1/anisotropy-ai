"""The Optimization agent's study of a named size (`tests/assistant-questions/size-study.json`, ADR-0224 amendment 1) read and graded by
code.

A question is a sentence an engineer writes for a study, on a part that is a design of our library held at the sizes it has (`held`:
the design by its id, the sizes, what the engineer lets each size take, `may_change`, and the setup's analysis). The model is shown the
part with what each size may take and reads the sentence into one `size_study` step (the agent's one call); the API's checks keep or
refuse it, count the values of a range out, hold what may change and ask back what only the engineer can say.

The bank says what a right outcome is in terms code can read (`live.study`): the state; for a study kept, the size studied by the
design's own name, every value in millimetres (or degrees), the rules each value must pass, and the analysis the solve is set to; for
a question or a refusal, words it must hold where the server writes them. So the reading is right or it is not, and no model grades
another's. `sound` is a right reading of the sentence, which the free test gives in the model's place.

Used by `api/tests/test_size_study_bank.py`, which holds the bank to the API's own checks with no model, and by
`scripts/assistant-live.py --features size-study`, which asks the real model. Nothing here calls a model."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "size-study.json"
FEATURE = "size-study"
ROUTES = ("study",)
CLOSE = 1e-6  # how near a value counted from the model's reading is to the bank's to be the same value
READY = {"state": "ready"}  # the check of a setup that solves: a study is asked of a part set up to be solved


def bank() -> dict[str, Any]:
    return json.loads(BANK.read_text(encoding="utf-8"))


def questions() -> list[dict[str, Any]]:
    """The bank's questions, each with its id (`size-study#n`, as the other banks' are named)."""
    return [{**q, "id": f"{FEATURE}#{n}", "feature": FEATURE, "project": "part"} for n, q in enumerate(bank()["questions"], 1)]


def part_of(question: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any], dict[str, Any] | None]:
    """What a question's study is made on, as the route holds it: the part the model is shown (the design's entry at the sizes held),
    the description that draws it, the setup, its check, and what the engineer lets each size take."""
    from anisotropy_api import design_library, part_start

    held = question["held"]
    design = design_library.design(held["design"])
    sizes = {size["name"]: held.get("sizes", {}).get(size["name"], design["recipe"]["sizes"][size["name"]]) for size in design["sizes"]}
    return (part_start.part_shown(design, sizes), {**design["recipe"], "sizes": sizes}, {"analysis": held.get("analysis", "static")},
            READY, held.get("may_change"))


def as_got(planned: Any) -> dict[str, Any]:
    """What `size_study.make_study` answered, as it is graded and shown."""
    steps = list(planned.steps)
    solve = next((s for s in steps if s.get("sweep")), None)
    sweep = (solve or {}).get("sweep") or {}
    return {"state": planned.state, "question": planned.question, "reason": planned.reason, "writer": planned.writer,
            "size": sweep.get("size"), "values": list(sweep.get("values", [])), "rules": dict(sweep.get("rules", {})),
            "analysis": (solve or {}).get("analysis"), "line": (solve or {}).get("line"), "unread": [u["quote"] for u in planned.unread]}


def _near(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=CLOSE, abs_tol=1e-9)


def _holds(text: str | None, words: list[str]) -> list[str]:
    return [w for w in words if w.lower() not in (text or "").lower()]


def faults(want: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    """Everything wrong with what a sentence came to, against the bank's `live.study`."""
    if got is None:
        return ["nothing came back"]
    if got["state"] != want["state"]:
        told = f" ({got['question'] or got['reason']})" if got.get("question") or got.get("reason") else ""
        return [f"came to {got['state']}{told}, expected {want['state']}"]
    out: list[str] = []
    if want["state"] == "question":
        out += [f"the question does not say “{w}”" for w in _holds(got["question"], want.get("asks", []))]
    if want["state"] == "refused":
        out += [f"the refusal does not say “{w}”" for w in _holds(got["reason"], want.get("says", []))]
    if want["state"] != "proposed":
        return out
    if got["size"] != want["size"]:
        out.append(f"the study changes {got['size']}, expected {want['size']}")
    values = got["values"]
    if len(values) != len(want["values"]) or not all(_near(a, b) for a, b in zip(values, want["values"])):
        out.append(f"the values are {', '.join(f'{v:g}' for v in values)}, expected {', '.join(f'{v:g}' for v in want['values'])}")
    rules = got["rules"]
    if set(rules) != set(want["rules"]) or not all(_near(rules[k], v) for k, v in want["rules"].items() if k in rules):
        out.append(f"the rules are {rules}, expected {want['rules']}")
    if got["analysis"] != want.get("analysis"):
        out.append(f"the solve is set to {got['analysis'] or 'the setup as it is'}, expected {want.get('analysis') or 'the setup as it is'}")
    return out


def shown(got: dict[str, Any] | None) -> str:
    """What a sentence came to, in one line for a report."""
    if got is None:
        return "nothing"
    if got["state"] != "proposed":
        return f"{got['state']}: {got.get('question') or got.get('reason') or ''}".strip()
    return got["line"] or ""
