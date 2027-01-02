"""Every number a statement writes is placed or listed (ADR-0206 amendment 3). A request worked as stages carries the engineer's
statement to several agents, each given quotes of it, and each stage's plan keeps the quote every step was read from and lists what it
did not read. A number that no step's quote holds and no plan lists was dropped with no word: a load, a thickness, the second layup of
several. This module finds those numbers by code, from the quotes alone. It reads no meaning and judges nothing.

- A number is *placed* when a step's quote holds it, *listed* when a plan's unread part holds it (the plan says why), and *waiting*
  while a stage not planned yet carries it in its words.
- A step may take several values under one short quote (a joint stated anew from six sentences). So a number no quote holds is still
  placed when a step of the request states its value: in the step's line, its change or its question, as written or in another unit
  of the same quantity by a fixed table. This errs towards placed: a small bare number may be matched by chance, and is then not listed.
- A number the statement itself writes as approximate ("about 6 mm thick", "roughly", "~") is placed when a step states a value of
  its quantity within a tenth of it: the engineer said it was no exact value, and the step's own value took its place (a total
  thickness asked back as a layup, whose plies' thicknesses sum near it). A layup step states its total thickness, its plies' summed.
- A length that is a size of the part as it was read (a part's map: a wall's size, an edge's length, a hole's diameter, a thickness) is
  the part's own: the file, or the drawing made from the statement (ADR-0206 amendment 1), holds it.
- The digits of a designation ("IM7/8552") are no quantity, and a layup in brackets is listed whole, never angle by angle.
- Whatever is left is returned as written, in the statement's order, once each: `not_placed`. Nothing is added to a plan, changed or
  refused on it; the page says it beside the request."""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable

from .numbers_read import fastener_sizes
from .planner import decimal_points, mils_in_inches
from .proposals import _plain, unit_named

# a number as a statement writes it (the same lookbehind as `draft.WRITTEN_NUMBER`: "IM7" and "D3039" write none), and what may name it
# with its power of ten where it is written with one ("16.0e6 psi" is one number, sixteen million)
_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?:e[-+]?\d+(?![\w.]))?")
_NAMED_BY = re.compile(r'\s*(%|"|[a-zµμ°]+(?:/[a-z]+)?)')
LENGTH_MM: dict[str, Decimal] = {"mm": Decimal(1), "cm": Decimal(10), "m": Decimal(1000), "in": Decimal("25.4")}
# the units of one quantity, each as its base unit, for a value a step states in another unit than the statement's
_FORCE_N: dict[str, Decimal] = {"N": Decimal(1), "kN": Decimal(1000), "lbf": Decimal("4.4482216152605"), "kip": Decimal("4448.2216152605")}
_STRESS_PA: dict[str, Decimal] = {"Pa": Decimal(1), "kPa": Decimal("1e3"), "MPa": Decimal("1e6"), "GPa": Decimal("1e9"),
                                  "psi": Decimal("6894.757293168"), "ksi": Decimal("6894757.293168"), "Msi": Decimal("6894757293.168")}
_QUANTITIES = (LENGTH_MM, _FORCE_N, _STRESS_PA)
# how near a step's value is to the statement's to be that value: a line prints a converted value rounded
_SAME = Decimal("0.0005")
# a number the statement writes as approximate, by the word just before it, and how near a step's value is to take its place
_ABOUT = re.compile(r"(?:\b(?:about|around|approx(?:imately|\.)?|roughly|nominal(?:ly)?|circa|nearly|some)|~|≈)\s*$")
_ABOUT_NEAR = Decimal("0.1")
# how near a stated length is to a size of the part to be that size: the part's map rounds to a micrometre
# a designation, whose digits are no quantity: letters then digits, joined on by a slash or a hyphen ("IM7/8552", "AS4/3501-6")
_DESIGNATION = re.compile(r"(?<!\S)[a-z]+\d+[a-z]*[/-]\S*")
# a layup written in brackets with its subscript: listed whole, never angle by angle
_BRACKETS = re.compile(r"\[[^\[\]]*\]\w*")
# a list's marker, which numbers the items of a request and is no quantity (ADR-0206 amendment 28): "1." or "2)" at the start of the
# statement or a line, or after a colon or a semicolon that ends the line before it ("Please report: 1. the stress; 2. the deflection")
_MARKER = re.compile(r"(?:^|\n|[:;]\s)\s*(\d{1,2})[.)](?=\s+\D)")
_NEAR = Decimal("0.0005")
_LENGTH_KEYS = ("size_mm", "length_mm", "diameter_mm", "thickness_mm", "box_mm", "thickness_range_mm")


def _as_read(text: str) -> str:
    """A text as every planner reads it, with a bolt's size as the bolted joint's does ("1/4-20" is 0.25 in; ADR-0236 amendment 7): a step's quote
    may be in the one form or the other, and is then found all the same."""
    return re.sub(r'(?<=\d)\s?"', " in", _plain(fastener_sizes(decimal_points(text))))


def _held(said: str, spans: Iterable[str]) -> list[tuple[int, int]]:
    """Where each span stands in the statement, every time it does (`draft.left_out`'s rule)."""
    held: list[tuple[int, int]] = []
    for span in spans:
        whole = _as_read(span) if isinstance(span, str) else ""
        # a stage's planner reads its quotes joined as sentences (`orchestrator.sentence_of`), so a step's quote may run over a join:
        # each of its sentences is then looked for on its own
        for part in [whole] if whole in said else [p.strip() for p in re.split(r"\.\s+", whole)]:
            part = part if part in said else part.rstrip(".")
            at = said.find(part) if part else -1
            while at >= 0:
                held.append((at, at + len(part)))
                at = said.find(part, at + 1)
    return held


def part_lengths(part_map: Any) -> list[Decimal]:
    """Every length a part's map states, in millimetres: sizes, edge lengths, hole diameters, thicknesses and the box's three sides."""
    found: list[Decimal] = []

    def walk(value: Any, key: str = "") -> None:
        if isinstance(value, dict):
            for name, inner in value.items():
                walk(inner, str(name))
        elif isinstance(value, list):
            if key == "box_mm" and len(value) == 2 and all(isinstance(c, list) and len(c) == 3 for c in value):
                value = [b - a for a, b in zip(*value) if isinstance(a, (int, float)) and isinstance(b, (int, float))]
            for inner in value:
                walk(inner, key)
        elif key in _LENGTH_KEYS and isinstance(value, (int, float)) and not isinstance(value, bool) and value > 0:
            found.append(Decimal(str(value)))

    walk(part_map)
    return found


def _is_a_size(number: str, unit: str | None, lengths_mm: list[Decimal]) -> bool:
    if unit not in LENGTH_MM or not lengths_mm:
        return False
    try:
        stated = Decimal(number) * LENGTH_MM[unit]
    except InvalidOperation:
        return False
    return any(abs(stated - length) <= _NEAR * max(Decimal(1), length) for length in lengths_mm)


def _stated(number: str, unit: str | None, values: list[Decimal], near: Decimal = _SAME) -> bool:
    """Whether a step states this value: the number as written, or in another unit of its quantity; `near` is how close counts."""
    if not values:
        return False
    try:
        written = Decimal(number)
    except InvalidOperation:
        return False
    table = next((t for t in _QUANTITIES if unit in t), None)
    ways = [written] if table is None else [written * table[unit] / factor for factor in table.values()]
    return any(abs(way - value) <= near * abs(way) for way in ways for value in values)


def step_values(steps: Iterable[dict[str, Any]]) -> list[Decimal]:
    """Every number a plan's steps state: in each step's line and question as text reads them, and in its change, whatever its shape."""
    from .planner import named_numbers  # here: the planner reads this module's caller, and nothing else of it is needed

    found: list[Decimal] = []

    def walk(value: Any) -> None:
        if isinstance(value, dict):
            for inner in value.values():
                walk(inner)
        elif isinstance(value, (list, tuple)):
            for inner in value:
                walk(inner)
        elif isinstance(value, str):
            found.extend(n for n, _ in named_numbers(value))
        elif isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
            try:
                found.append(abs(Decimal(str(value))))
            except InvalidOperation:
                pass

    for step in steps:
        if isinstance(step, dict):
            walk([step.get("line"), step.get("question"), step.get("change")])
            change = step.get("change")
            if isinstance(change, dict) and isinstance(change.get("angles"), list) and isinstance(change.get("thickness_mm"), (int, float)):
                # a layup states its total thickness too: its plies' thicknesses summed
                found.append(Decimal(str(change["thickness_mm"])) * len(change["angles"]))
    return found


def not_placed(statement: str, spans: Iterable[str], lengths_mm: Iterable[Decimal] = (), values: Iterable[Decimal] = ()) -> list[str]:
    """The numbers the statement writes that no span holds, that are no size of the part and that no step states (`values`), as written
    with their unit, in order, once each."""
    statement = mils_in_inches(decimal_points(statement))  # as every planner read it (ADR-0139 amendment 6), a mil in inches on both sides
    spans = [mils_in_inches(span) for span in spans]
    said = _as_read(statement)
    held = _held(said, spans)
    # the markers are read where the statement keeps its lines, then found again in its plain form by their order
    markers = list_markers(statement, said)
    sizes = list(lengths_mm)
    stated = list(values)
    left: list[str] = []
    names = [m.span() for m in _DESIGNATION.finditer(said)]
    layups = [m for m in _BRACKETS.finditer(said)]
    for found in _NUMBER.finditer(said):
        at = (found.start(), found.end())
        if any(a <= at[0] and at[1] <= b for a, b in held + names) or at[0] in markers:
            continue
        layup = next((m.group() for m in layups if m.start() <= at[0] and at[1] <= m.end()), None)
        after = _NAMED_BY.match(said, found.end())
        named = after.group(1) if after else None
        unit = unit_named(named) if named else None
        if layup is None and (_is_a_size(found.group(), unit, sizes) or _stated(found.group(), unit, stated)):
            continue
        if layup is None and unit is not None and _ABOUT.search(said[:found.start()]) and _stated(found.group(), unit, stated, _ABOUT_NEAR):
            continue
        shown = layup or found.group() + ("%" if named == "%" else "" if unit is None else f" {unit}")
        if shown not in left:
            left.append(shown)
    return left


def list_markers(statement: str, said: str) -> set[int]:
    """Where in the plain statement (`_plain`) each list marker's number starts: the markers as the statement writes them, with its
    lines, matched in order to the same digits followed by "." or ")" in the plain text."""
    wanted: list[str] = []
    for m in _MARKER.finditer(statement.replace("\r\n", "\n")):  # a list counts up from 1: "load: 5. Then run it" writes a value
        if int(m.group(1)) == len(wanted) + 1:
            wanted.append(m.group(1))
    found: set[int] = set()
    at = 0
    for digits in wanted:
        hit = re.compile(rf"(?<![\w.]){re.escape(digits)}[.)](?=\s)").search(said, at)
        if hit is None:
            break
        found.add(hit.start())
        at = hit.end()
    return found


def request_spans(stages: Iterable[dict[str, Any]]) -> list[str]:
    """What a request's stages hold of its statement: for a stage with a plan, each step's quote and each part the plan lists as not
    read, and while the plan asks a question the stage's own words, which its answer plans again; for a stage not planned yet, its
    words. `stages`: each with `words` and `plan` (None, or the plan's `state`, `steps` and `unread`)."""
    spans: list[str] = []
    for stage in stages:
        plan = stage.get("plan")
        words = [w for w in stage.get("words") or [] if isinstance(w, str)]
        if not isinstance(plan, dict):
            spans += words
            continue
        spans += [s["quote"] for s in plan.get("steps") or [] if isinstance(s, dict) and isinstance(s.get("quote"), str)]
        spans += [u["quote"] for u in plan.get("unread") or [] if isinstance(u, dict) and isinstance(u.get("quote"), str)]
        # a plan that asks, could not be made, reached its cap or was refused says why in its own words, beside the request: its stage's
        # numbers are not "used by no step" (a refused plan listed every number of the statement so, ADR-0206 amendment 28)
        if plan.get("state") in ("question", "unavailable", "capped", "refused"):
            spans += words
    return spans


def request_values(stages: Iterable[dict[str, Any]]) -> list[Decimal]:
    """Every number the steps of a request's plans state (`step_values`)."""
    return [value for stage in stages if isinstance(stage.get("plan"), dict) for value in step_values(stage["plan"].get("steps") or [])]
