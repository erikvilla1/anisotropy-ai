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
RESIZE = "change_size"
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
    """The plainest answer of a model that meets the expectation: its steps with every argument (null where none is given), the
    values it works out from the statement's words (`derived`, ADR-0207 amendment 1), the question it asks when the words leave a
    value open (`asks`), else none of its own, and the words it wants listed as not read."""
    if want.get("asks"):
        return {"derived": [], "steps": [], "question": want["asks"], "unread": []}
    if any(s["tool"] == RESIZE for s in want.get("steps", [])):  # a size changed: the step's own four arguments
        return {"steps": [{"tool": s["tool"], "quote": s["quote"], "args": dict(s["args"])} for s in want["steps"]], "question": None,
                "unread": [{"quote": quote, "reason": "not_offered"} for quote in want.get("unread", [])]}
    steps = [{"tool": s["tool"], "quote": s["quote"], "args": {**{name: s["args"].get(name) for name in args},
                                                                **{key: s["args"][key] for key in ("design", "sizes") if key in s["args"]}}}
             for s in want.get("steps", [])]
    return {"derived": list(want.get("derived", [])), "steps": steps, "question": None,
            "unread": [{"quote": quote, "reason": "not_offered"} for quote in want.get("unread", [])]}


def part_of(question: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The part a question's sentence is asked on (its `held`: a library design by its id, at the sizes the part has; or a part
    rebuilt from its own file, ADR-0226, with the `description` that draws it), as the route holds one: what the planner of sizes is
    shown, and the description that draws the part."""
    from anisotropy_api import design_library, part_start, rebuilt_part
    held = question["held"]
    if held["design"] == rebuilt_part.REBUILT_DESIGN:
        design, recipe = rebuilt_part.rebuilt_design(list(held["description"]["sizes"])), held["description"]
    else:
        design = design_library.design(held["design"])
        recipe = design["recipe"]
    sizes = {size["name"]: held["sizes"][size["name"]] for size in design["sizes"]}
    return part_start.part_shown(design, sizes), {**recipe, "sizes": sizes}


def as_got(planned: Any) -> dict[str, Any]:
    """What `part_start.make_start` answered, as it is graded and shown."""
    steps = list(planned.steps)
    first = steps[0]["change"] if steps else None
    carried = steps[-1]["change"] if steps and steps[-1]["tool"] == "carry" else {}
    return {"state": planned.state, "description": None if first is None else first["description"], "lines": [s["line"] for s in steps],
            "design": None if first is None else first.get("design"), "proposed": [] if first is None else list(first.get("proposed", [])),
            "changes": {s["change"]["size"]: s["change"]["becomes"] for s in steps if s["tool"] == RESIZE},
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
    if want["state"] == "proposed" and "changes" in want:
        # a named size of a part that is a library design changed (ADR-0215): those sizes, each at what it becomes, and no other
        changed = got.get("changes") or {}
        for name, value in want["changes"].items():
            had = changed.get(name)
            if not isinstance(had, (int, float)) or abs(had - value) > WITHIN_MM * max(1.0, abs(value)):
                found.append(f"{name} {'is not changed' if had is None else f'becomes {had}'}, where the sentence makes it {value}")
        found += [f"{name} is changed to {value}, which the sentence does not ask" for name, value in changed.items() if name not in want["changes"]]
    elif want["state"] == "proposed" and "design" in want:
        # a part stated as a library design (ADR-0215): that design, each size the statement gives at its value, and every other size
        # left as the design has it, as a proposal
        used = got.get("design")
        if not used or used.get("id") != want["design"]:
            return [f"the part is stated {'by its own sizes' if not used else 'as the design ' + str(used.get('id'))}, not as the library's {want['design']}"]
        for name, value in want["sizes"].items():
            had = used["sizes"].get(name)
            if not isinstance(had, (int, float)) or abs(had - value) > WITHIN_MM * max(1.0, abs(value)) or name in got["proposed"]:
                found.append(f"{name} is {had}{' (proposed)' if name in got['proposed'] else ''}, not the {value} the statement gives")
        found += [f"{name} was given a value the statement does not write" for name in used["sizes"] if name not in want["sizes"] and name not in got["proposed"]]
        placed = [plain(p) for p in got["placed"]]
        found += [f"“{span}” was taken as a size of the shape" for span in want.get("leaves", []) if any(plain(span) in p for p in placed)]
    elif want["state"] == "proposed":
        if got.get("design"):
            found.append(f"the part is stated as the library's {got['design'].get('id')}, a design with features the statement does not ask for")
        elif not _same(want["description"], got["description"]):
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
