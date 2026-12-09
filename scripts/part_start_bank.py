"""The bank of the start of a part from words (`tests/assistant-questions/part-start.json`, ADR-0206 amendment 1) read and graded by
code. A question is a whole problem stated with no file; what is wanted is the shape it states (`live.shape`): `proposed` with the drawn
part's description, a `question` back, or `refused` with the words listed as not read. The API's test holds each expectation to the
planner's own guards (`api/tests/test_part_start_bank.py`) and `scripts/assistant-live.py --features part-start` puts each to the real
model. No page plays the bank yet (its `waiting`)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BANK = ROOT / "tests" / "assistant-questions" / "part-start.json"
FEATURE = "part-start"
ROUTE = "start"
STATES = ("proposed", "question", "refused")
WITHIN_MM = 1e-9


def bank() -> dict[str, Any]:
    return json.loads(BANK.read_text(encoding="utf-8"))


def questions() -> list[dict[str, Any]]:
    """The bank's questions, each with its id (`part-start#n`, as the other banks' are named)."""
    return [{**question, "id": f"{FEATURE}#{n}", "feature": FEATURE} for n, question in enumerate(bank()["questions"], 1)]


def plain(text: str) -> str:
    return " ".join(str(text).lower().split())


def reference_answer(want: dict[str, Any], args: tuple[str, ...]) -> dict[str, Any]:
    """The plainest answer of a model that meets the expectation: its steps with every argument (null where none is given), no question
    of its own, and the words it wants listed as not read."""
    steps = [{"tool": s["tool"], "quote": s["quote"], "args": {name: s["args"].get(name) for name in args}} for s in want.get("steps", [])]
    return {"steps": steps, "question": None, "unread": [{"quote": quote, "reason": "not_offered"} for quote in want.get("unread", [])]}


def as_got(planned: Any) -> dict[str, Any]:
    """What `part_start.make_start` answered, as it is graded and shown."""
    steps = list(planned.steps)
    first = steps[0]["change"] if steps else None
    carried = steps[-1]["change"] if steps and steps[-1]["tool"] == "carry" else {}
    return {"state": planned.state, "description": None if first is None else first["description"], "lines": [s["line"] for s in steps],
            "placed": list(carried.get("placed", [])), "question": planned.question, "unread": [u["quote"] for u in planned.unread],
            "reason": planned.reason, "writer": planned.writer}


def _same(want: dict[str, Any], got: dict[str, Any]) -> bool:
    def numbers(d: dict[str, Any]) -> list[float]:
        return [d["panel"]["length_mm"], d["panel"]["width_mm"], *(v for h in d["holes"] for v in (h["diameter_mm"], *h["at_mm"]))]
    a, b = numbers(want), numbers(got)
    return len(a) == len(b) and all(abs(x - y) <= WITHIN_MM * max(1.0, abs(x)) for x, y in zip(a, b))


def faults(want: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    """Why what was answered is not what the bank wants; none when it is."""
    if got is None or got["writer"] == "template" and got["state"] == "unavailable":
        return ["the model gave no answer"]
    if got["state"] != want["state"]:
        return [f"{got['state']} where {want['state']} was wanted" + (f": {got['reason']}" if got.get("reason") else "")
                + (f": {got['question']}" if got.get("question") else "")]
    found: list[str] = []
    if want["state"] == "proposed":
        if not _same(want["description"], got["description"]):
            found.append(f"the part stated is {json.dumps(got['description'], sort_keys=True)}, not {json.dumps(want['description'], sort_keys=True)}")
        placed = [plain(p) for p in got["placed"]]
        found += [f"“{span}” was taken as a size of the shape" for span in want.get("leaves", []) if any(plain(span) in p for p in placed)]
    if want["state"] == "refused":
        missing = [span for span in want.get("unread", []) if not any(plain(span) in plain(u) or plain(u) in plain(span) for u in got["unread"])]
        found += [f"“{span}” is not listed as not read" for span in missing]
    return found


def shown(got: dict[str, Any] | None) -> str:
    if got is None:
        return "no answer"
    if got["state"] == "proposed":
        return " · ".join(got["lines"])
    if got["state"] == "question":
        return f"asks: {got['question']}"
    return f"{got['state']}: {got.get('reason') or ''}" + (f" (not read: {'; '.join(got['unread'])})" if got["unread"] else "")
