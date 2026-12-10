"""The start of a part stated in words (ADR-0206 amendment 1): the first step of intake when an engineer states a whole problem and
brings no file. One call to the model reads the statement for its shape alone, a flat panel and its round holes, as typed steps; code
makes the drawn part's description (`anisotropy.drawn-part.v1`) from them, and the fea package draws it (`POST /v1/part-drawings`).
From there the part is a part like any other, and the statement goes on whole, in the engineer's own words, to the part's agents
(`/v1/part-requests`), who read the layup, the supports, the loads and what to run from it. No template and no kind of project is
picked, and nothing here computes a result (ADR-0001).

- The steps are the `start` group's of the one tool list (`tool_groups/start.py`): `panel` and `hole`. Every number in a step is one
  the statement writes, copied as written with its unit (`planner_kinds._number`); a length becomes millimetres by a fixed table
  (`LENGTH_MM`), exactly, never by the model.
- The server keeps the steps only when there is one panel, each quote is the statement's own, each size has a unit of length, and
  the drawn part's description holds. A hole "at the centre" is placed by code at half the width and half the length. A hole whose
  place the statement does not give is asked back, never placed by a guess (ADR-0003). Otherwise the model gets one more try with
  the reasons (`planner.plan_with`), then the answer says why no part was stated.
- Nothing the statement writes is dropped here: the last step carries the statement whole, so a number that is no size of the shape
  reaches the agents that place it. The numbers this step did place are listed (`placed`), for the page to mark where each went.
- A shape that is not a flat panel with round holes is listed as not read (`not_offered`) and no part is stated: the page then
  says so, and the engineer brings a file.

The plan is kept as a plan of kind `draft` with no project (it is a first draft of a part from words, counted with the day's planned
requests, ADR-0144), by the planner `part-start` (api/specialists/planners/part-start/).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from anisotropy_engine.shape_standing import drawn_standing

from . import specialists, tool_list
from .planner import Checked, Planned, _nullable, _quote_reason, _unread, asked_back_reason, no_step_reason, plan_with, said_back
from .planner_kinds import _number, _step
from .proposals import UNREAD_REASONS, _plain, unit_named

DRAWN_PART = "anisotropy.drawn-part.v1"  # `anisotropy_fea.drawn_part.SCHEMA`; the fea package reads and judges the description
SPECIALIST = specialists.load("part-start")
TOOLS = SPECIALIST.tools_offered("part")
TOOL_WORDS: dict[str, str] = {name: words for name, (words, _) in tool_list.step_words("start", TOOLS, "part").items()}
ARGS = ("length", "length_unit", "width", "width_unit", "diameter", "diameter_unit", "centred", "across", "across_unit", "along", "along_unit")
MOST_HOLES = 64  # `anisotropy_fea.drawn_part.MOST_HOLES`
# A length as written, in millimetres, exactly: the only arithmetic done on a size here.
LENGTH_MM: dict[str, Decimal] = {"mm": Decimal(1), "cm": Decimal(10), "m": Decimal(1000), "in": Decimal("25.4")}
UNITS_WORDS = "mm, cm, m or in"

# What draws a description and says why it cannot be drawn: the route's, which asks the fea package; None where nothing can draw here.
Drawer = Callable[[dict[str, Any]], str | None]


def start_view(statement: str, refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the statement and the tools. With `refused`, the steps it gave before and why they were refused."""
    view: dict[str, Any] = {
        "statement": statement,
        "tools": {name: TOOL_WORDS[name] for name in TOOLS},
        "after": "Once the shape is drawn, the whole statement goes in the engineer's own words to the agents that set the part up: "
                 "its material, plies, supports, loads, cases, runs and answers are theirs.",
    }
    if refused is not None:
        view["refused"] = {"steps": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def start_schema() -> dict[str, Any]:
    """The model's answer (structured outputs): the steps, each a tool with every argument (null where it takes none) and its quote;
    a question asked back; the words not read."""
    text, nullable_text = {"type": "string"}, _nullable({"type": "string"})
    properties = {name: _nullable({"type": "boolean"}) if name == "centred" else nullable_text for name in ARGS}
    args = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": list(TOOLS)}, "args": args, "quote": text},
            "required": ["tool", "args", "quote"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    return {"type": "object", "properties": {"steps": {"type": "array", "items": step}, "question": nullable_text,
                                             "unread": {"type": "array", "items": unread}},
            "required": ["steps", "question", "unread"], "additionalProperties": False}


def _unit_written(unit: str, quote: str) -> bool:
    """The unit stands in the step's quote as a word of its own: the "in" of "12 in by 3 in", never the "in" inside "pin"."""
    return re.search(rf"(?<![a-z]){re.escape(_plain(unit))}(?![a-z])", _plain(quote)) is not None


def _length(value: Any, unit: Any, statement: str, what: str, quote: str) -> tuple[Decimal | None, str | None, str | None]:
    """A length as the statement writes it, in millimetres: the value, its unit's name, or why it is none. The unit is one the
    step's quote writes: a size is never given a unit from elsewhere in the statement."""
    number, reason = _number(value, statement, what)
    if reason:
        return None, None, reason
    named = unit_named(str(unit)) if isinstance(unit, str) and unit.strip() else None
    if named not in LENGTH_MM:
        return None, None, f"its {what} has no unit of length written beside it ({UNITS_WORDS})"
    if not _unit_written(str(unit), quote):
        return None, None, f"the unit {unit!r} of its {what} is not written in its quote"
    if number <= 0:
        return None, None, f"its {what} {value!r} is not a size"
    return _Stated(number * LENGTH_MM[named], f"{str(value).strip()} {named}"), named, None


def _mm(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


class _Stated(Decimal):
    """A length in millimetres that keeps how the statement wrote it ("12 in"), for the plan's line."""

    written: str

    def __new__(cls, value: Decimal, written: str) -> "_Stated":
        made = super().__new__(cls, value)
        made.written = written
        return made


def _said(value: Decimal) -> str:
    """A length as the plan's line says it: as the statement wrote it, and in millimetres beside it when it was written in another unit,
    so the engineer sees both their own number and the size that is drawn."""
    mm = f"{_mm(value):g} mm"
    written = getattr(value, "written", mm)
    return mm if written.endswith(" mm") else f"{written} ({mm})"


def check_start(raw: dict[str, Any], statement: str, draw: Drawer | None = None) -> Checked:
    """The checks the steps pass before they are kept (the header's rules). The steps when kept: the panel, with the whole drawn part's
    description as its change, one per hole, and the statement carried whole to the part's agents."""
    out = Checked()
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    out.unread = _unread(raw.get("unread"), statement, quoted)
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        reason = asked_back_reason(question, statement)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, statement)
        else:
            out.question = question.strip()
        return out
    panels: list[tuple[Decimal, Decimal, str]] = []
    holes: list[tuple[Decimal, Decimal | None, Decimal | None, bool, str]] = []
    for raw_step in steps:
        if not isinstance(raw_step, dict) or not isinstance(raw_step.get("args"), dict) or raw_step.get("tool") not in TOOLS:
            out.reasons.append("a step is not a tool on offer with its arguments")
            continue
        tool, args = str(raw_step["tool"]), raw_step["args"]
        quote_reason = _quote_reason(raw_step.get("quote"), statement)
        if quote_reason:
            out.reasons.append(f"the {tool} step's quote {quote_reason}")
            continue
        quote = str(raw_step["quote"]).strip()
        if tool == "panel":
            length, _, why_length = _length(args.get("length"), args.get("length_unit"), statement, "length", quote)
            width, _, why_width = _length(args.get("width"), args.get("width_unit"), statement, "width", quote)
            if why_length or why_width:
                out.reasons += [f"the panel step: {why}" for why in (why_length, why_width) if why]
                continue
            panels.append((length, width, quote))
        else:
            diameter, _, why = _length(args.get("diameter"), args.get("diameter_unit"), statement, "diameter", quote)
            if why:
                out.reasons.append(f"the hole step: {why}")
                continue
            centred = args.get("centred") is True
            place: list[Decimal | None] = []
            for key in ("across", "along"):
                if args.get(key) is None or not str(args[key]).strip():
                    place.append(None)
                    continue
                at, _, why = _length(args[key], args.get(f"{key}_unit"), statement, f"place {key}", quote)
                if why:
                    out.reasons.append(f"the hole step: {why}")
                place.append(at)
            if centred and any(at is not None for at in place):
                out.reasons.append("the hole step: it says the hole is centred and gives a place as well")
            holes.append((diameter, place[0], place[1], centred, quote))
    if out.reasons:
        return out
    if not panels:
        out.reasons.append(no_step_reason(out.unread) if not holes else "a hole is stated and no panel for it to be in")
        return out
    if len(panels) > 1:
        out.reasons.append("more than one panel is stated: a part stated in words is one flat panel")
        return out
    if len(holes) > MOST_HOLES:
        out.reasons.append(f"{len(holes)} holes are stated; at most {MOST_HOLES} are drawn")
        return out
    length, width, panel_quote = panels[0]
    for _, across, along, centred, quote in holes:
        if not centred and (across is None or along is None):
            out.question = (f"Where is the hole of “{quote}”: at the centre of the panel, or how far across the width and along the "
                            "length?")[:200]
            return out
    description = {"schema": DRAWN_PART, "panel": {"length_mm": _mm(length), "width_mm": _mm(width)},
                   "holes": [{"diameter_mm": _mm(d), "at_mm": [_mm(width / 2 if c else x), _mm(length / 2 if c else y)]}
                             for d, x, y, c, _ in holes]}
    if draw is not None:
        refusal = draw(description)
        if refusal:
            out.reasons.append(f"the part cannot be drawn: {refusal.rstrip('.')}")
            return out
    placed = [panel_quote, *(quote for *_, quote in holes)]
    out.steps = [_step(1, "Geometry", "panel", f"Draw a flat panel {_said(length)} long and {_said(width)} wide", quote=panel_quote,
                       change={"description": description, "sha256": description_digest(description), "shape": shape_of(description)})]
    for n, (diameter, across, along, centred, quote) in enumerate(holes, start=1):
        where = ("at its centre" if centred else f"{_said(across)} across the width and {_said(along)} along the length")
        out.steps.append(_step(len(out.steps) + 1, "Geometry", "hole", f"With a round hole {_said(diameter)} across, {where}", quote=quote,
                               change={"hole": description["holes"][n - 1], "centred": centred}))
    out.steps.append(_step(len(out.steps) + 1, "Setup", "carry", "Then the part's agents read the whole statement, in your words, for "
                           "its material, plies, supports, loads and what to run",
                           change={"words": statement, "placed": placed}))
    return out


def shape_of(description: dict[str, Any]) -> dict[str, Any]:
    """The drawn part's shape judged before it is drawn by the CAD agent's rules of thumb (ADR-0208 amendment 1): a hole near an edge,
    holes close, a hole large for the width, a size that reads as another unit; with the CAD agent's skills for what it finds. Said with
    the plan, never a reason to refuse it: the engineer decides."""
    standing = drawn_standing(description)
    return {**standing, "skills": specialists.skills_for("cad", standing["situations"])}


def description_digest(description: dict[str, Any]) -> str:
    """The digest of a drawn part's description, as the page sends it to be drawn: the plan names the very part it proposes."""
    return hashlib.sha256(json.dumps(description, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def base_digest() -> str:
    """What a start is worked out on: the tools and their words alone (no project, no template)."""
    return hashlib.sha256(json.dumps({"schema": DRAWN_PART, "tools": TOOL_WORDS}, sort_keys=True).encode("utf-8")).hexdigest()


def make_start(assistant: Any, statement: str, calls: list, draw: Drawer | None = None) -> Planned:
    """The start for a statement: one call to the model and one more try with the reasons (`planner.plan_with`)."""
    return plan_with(assistant, calls, view=lambda refused: start_view(statement, refused), schema=start_schema(),
                     check=lambda raw: check_start(raw, statement, draw), system=SPECIALIST.instructions)
