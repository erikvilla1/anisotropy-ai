"""The first draft from one sentence (ADR-0163): the planner's first step, with CAD's tools. One call to the model reads an engineer's
sentence that names a part, and often what to do with it, into a draft: the template the part starts from, the typed shape changes that
make it the part the sentence describes, and the words that are FEA's (the plies and material, the supports and loads, a run, a question
about its result). Nothing here computes a size (ADR-0001) and nothing here calls the model itself.

- The templates are the CAD page's (ADR-0149, ADR-0156, ADR-0157): the D3039 tension coupon, a flat plate where plates are offered, the
  wing and the patch repair, flush in a stepped cut or bonded on top. Each starts as the page starts it (`starts`): the coupon and the
  plate from the form's own blank rows and their test, the wing and the two repairs from the examples the page holds (lib/wing-choices.json,
  lib/repair-choices.json), so the draft is checked on the very part the page then previews it on.
- The tools are each template's typed shape changes, as its own shape route takes them (ADR-0148, ADR-0150, ADR-0151). Every number in a
  change is one the sentence writes, with the unit it writes beside it; a percentage ("20 % longer") or a multiple in words ("twice")
  becomes a factor by a fixed table, never by the model.
- The server keeps a draft only when its template is on offer, every change is one the template takes, every change is made on a copy of
  the template's part by the template's own functions, and each quote, of a change and of the words for FEA, is the sentence's own.
  Otherwise the model gets one more try with the reasons (`planner.plan_with`), then the answer says why there is no draft.
- The draft is kept as a plan of kind `draft` with no project, counted with the day's planned requests (ADR-0144). Its steps: the
  template (Geometry), one per shape change (Geometry, with the line the change makes), and the words for FEA (Setup). Nothing is applied
  here: the engineer applies the shape on the CAD page (the first approval), and FEA's own planner plans the rest, which the engineer
  approves before it runs (the second).
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field, replace
from decimal import Decimal
from functools import lru_cache
from typing import Any

from pydantic import ValidationError

from anisotropy_engine.wing.shape_changes import WingShapeChange, change_wing_shape, wing_shape_map

from . import new_plies, repair_shape_tools, setup_tools, shape_tools, specialists, tool_list, wing_shape_tools
from .planner import (Checked, Planned, _nullable, _quote_reason, _unread, _value_reasons, asked_back_reason, no_step_reason, decimal_points, plan_with, said_back,
                      shown_numbers)
from .planner_kinds import _count, _first_error, _number, _step
from .account import LENGTH_MM, list_markers
from .proposals import COUPON_UNITS, UNREAD_REASONS, _plain, unit_named, x_along_length
from .schemas import RepairShapeChange, ShapeChange

WING_CHOICES = setup_tools.REPO / "lib" / "wing-choices.json"
REPAIR_CHOICES = setup_tools.REPO / "lib" / "repair-choices.json"

TEMPLATE_IDS = ("coupon", "plate", "wing", "repair", "repair_on_top")
# The CAD page each template is shaped on.
PAGES = {"coupon": "coupon", "plate": "coupon", "wing": "wing", "repair": "repair", "repair_on_top": "repair"}
TITLES = {"coupon": "Coupon", "plate": "Flat plate", "wing": "Wing", "repair": "Patch repair, flush", "repair_on_top": "Patch repair, on top"}
ABOUT = {
    "coupon": "A straight test coupon for ASTM D3039 tension: its length, its width and the length each grip holds; tabs and a dog-bone "
              "outline as features. Another kind of coupon test (open-hole, compression, shear, bending) is not a template here.",
    "plate": "A flat rectangular laminate plate, by whatever name its use gives it, held and loaded on regions FEA names: its length and width, and one hole at its centre.",
    "wing": "A straight wing of constant chord with two spars from root to tip: its half span (or its span tip to tip), chord, airfoil, "
            "the spars' places, the ribs one by one and the spar caps' widths.",
    "repair": "A stepped patch repair, flush: a cut stepped down through the laminate around the damage and filled level with patch plies, "
              "with cover plies on top; its panel, the deepest cut, the steps, the step length, the overlap and the bondline.",
    "repair_on_top": "A patch repair bonded on top of the panel over a hole: the patch's plies stacked in steps on the face, round or a "
                     "strip across the panel; its panel, the hole, the steps, the step length, the patch's overlap and the bondline.",
}
SIZE_ACTIONS = ("set", "scale", "add")
ACTIONS: dict[str, tuple[str, ...]] = {
    "coupon": (*SIZE_ACTIONS, "feature"),
    "plate": (*SIZE_ACTIONS, "feature"),
    "wing": (*SIZE_ACTIONS, "feature", "add_rib", "remove_rib", "move_rib"),
    "repair": (*SIZE_ACTIONS, "feature", *repair_shape_tools.STEP_ACTIONS),
    "repair_on_top": (*SIZE_ACTIONS, "feature", *repair_shape_tools.STEP_ACTIONS),
}
# The first draft is a planner's file (ADR-0185, api/specialists/planners/first-draft/): its instructions and its tools, in the order the model is
# shown them; each template's tools above are among them (held by the tests).
SPECIALIST = specialists.load("first-draft")
TOOLS = SPECIALIST.tools_offered()
ARGS = ("size", "value", "unit", "percent", "grow", "times", "feature", "on", "sizes", "rib", "at", "by", "count", "angles")
MAX_FEA = 6  # the spans of the sentence carried to FEA
# A multiple written as a word, by a fixed table: the factor is the table's, never the model's.
TIMES_WORDS = {"double": Decimal(2), "doubled": Decimal(2), "twice": Decimal(2), "triple": Decimal(3), "tripled": Decimal(3),
               "half": Decimal("0.5"), "halve": Decimal("0.5"), "halved": Decimal("0.5")}

# What each tool does and takes, in the words the model is shown: the one tool list's words for the draft (ADR-0183 amendment 4), the
# shape steps of the materials group and the repair's step changes, the repair group's, in the draft's own words.
TOOL_WORDS: dict[str, str] = {t.name: t.words_at("draft") for t in tool_list.offered("draft")}


# ------------------------------------------------------------------------------------------------- the templates' starting parts

@lru_cache(maxsize=None)
def _choices(path: str) -> dict[str, Any]:
    return json.loads(open(path, encoding="utf-8").read())


def blank_content(test: str, units: str | None = None) -> dict[str, Any]:
    """A coupon's or a plate's setup as the CAD page starts its template: every row blank but the defaults the form states, in the form's
    own unit system or the one given (`blankForm`, lib/studio-form.ts), with the template's test."""
    units = units or str(setup_tools.form_definition().get("units") or "mm-MPa")
    form: dict[str, str] = {}
    for f in setup_tools._fields():
        value = (f.get("defaults") or {}).get(units, f.get("default"))
        form[f["key"]] = "" if value is None else str(value)
    form["units"] = units
    form["test"] = test
    if test == setup_tools.plate_test():
        form["element_size"] = ""  # a plate's follows its own size: the software chooses it and settles it (ADR-0089 amendment 12)
    return {"form": form, "plate": {}}


def starts(plates: bool) -> dict[str, dict[str, Any]]:
    """Each template on offer, as the CAD page starts it: the coupon (and the plate, where plates are offered) blank with its test, the
    wing and the repairs as the examples the page holds."""
    out: dict[str, dict[str, Any]] = {"coupon": blank_content(setup_tools.DOGBONE_TEST)}
    if plates:
        out["plate"] = blank_content(setup_tools.plate_test())
    out["wing"] = _choices(str(WING_CHOICES))["example"]
    repairs = _choices(str(REPAIR_CHOICES))
    out["repair"] = repairs["example"]
    out["repair_on_top"] = repairs["external"]
    return out


def starts_digest(offered: dict[str, dict[str, Any]]) -> str:
    """The digest of the starting parts a draft was worked out on: a draft's `base`."""
    return hashlib.sha256(json.dumps(offered, sort_keys=True, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()


def shape_of(template: str, start: dict[str, Any], every: bool) -> dict[str, Any]:
    """A template's part as CAD reads it (the shape map of its own route)."""
    if PAGES[template] == "coupon":
        return shape_tools.shape_map(start, every)
    if template == "wing":
        return wing_shape_map(start)
    return repair_shape_tools.repair_shape_map(start, repair_shape_tools.judged(start))


def _sizes(shape: dict[str, Any]) -> list[dict[str, Any]]:
    return [{"key": s["key"], "label": s["label"], "names": list(s.get("names") or []), "unit": s.get("unit"), "value": s.get("value")}
            for s in shape.get("sizes") or []]


def template_view(template: str, start: dict[str, Any], every: bool) -> dict[str, Any]:
    """What the model is shown of a template: what it is, the tools it takes, its sizes as they start (key, label, the words they are
    asked by, unit, value), its counts (a repair's steps) and its features. No title, source, name or note of anyone's (R-11)."""
    shape = shape_of(template, start, every)
    view: dict[str, Any] = {"id": template, "title": TITLES[template], "about": ABOUT[template], "tools": list(ACTIONS[template]),
                            "units": shape.get("units"), "sizes": _sizes(shape)}
    if PAGES[template] == "coupon":  # a blank part: its unit system is the sentence's (ADR-0163 amendment 1)
        view["units"] = {**(shape.get("units") or {}), "inches": "sizes written in inches start this blank part in inches: copy them as "
                                                                  "written, with in; never convert"}
    if shape.get("counts"):
        view["counts"] = [{"key": c["key"], "label": c["label"], "names": list(c.get("names") or []), "value": c.get("value"),
                           "changed_by": list(c.get("changed_by") or [])} for c in shape["counts"]]
    if template == "wing":
        view["ribs"] = [{"rib": r["rib"], "at": r["at"], "where": r.get("where")} for r in (shape.get("ribs") or {}).get("ribs") or []]
    view["features"] = [{"id": f["id"], "title": f["title"], "on": f.get("on"), "needs": list(f.get("needs") or []),
                         **({"fixed": f["fixed"]} if f.get("fixed") else {})} for f in shape.get("features") or []]
    return view


# ------------------------------------------------------------------------------------------------- what the model is shown and gives

def draft_view(ask: str, offered: dict[str, dict[str, Any]], every: bool, refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """The sentence, the templates on offer and the tools. With `refused`, the draft the model gave before and why it was refused."""
    view: dict[str, Any] = {
        "sentence": ask,
        "templates": [template_view(t, start, every) for t, start in offered.items()],
        "tools": {name: TOOL_WORDS[name] for name in TOOLS},
        "fea": "FEA, after the shape is applied, sets the plies and the material of each zone, the supports and the loads, runs the "
               "analysis and answers questions about its result: the words of the sentence that ask for any of these are FEA's.",
    }
    if refused is not None:
        view["refused"] = {"draft": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def draft_schema(offered: dict[str, dict[str, Any]]) -> dict[str, Any]:
    """The model's answer (structured outputs): the template; the shape changes, each a tool with every argument (null where it takes
    none) and its quote; the spans of the sentence that are FEA's; a question asked back; the words not read."""
    text, nullable_text = {"type": "string"}, _nullable({"type": "string"})
    size_value = {"type": "object", "properties": {"size": text, "value": text}, "required": ["size", "value"], "additionalProperties": False}
    properties = {
        "size": nullable_text, "value": nullable_text, "unit": nullable_text, "percent": nullable_text, "grow": _nullable({"type": "boolean"}),
        "times": nullable_text, "feature": nullable_text, "on": _nullable({"type": "boolean"}),
        "sizes": _nullable({"type": "array", "items": size_value}), "rib": nullable_text, "at": nullable_text, "by": nullable_text,
        "count": nullable_text, "angles": _nullable({"type": "array", "items": text}),
    }
    args = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": list(TOOLS)}, "args": args, "quote": text},
            "required": ["tool", "args", "quote"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"template": _nullable({"type": "string", "enum": list(offered)}), "steps": {"type": "array", "items": step},
                           "fea": {"type": "array", "items": text}, "question": nullable_text, "unread": {"type": "array", "items": unread}},
            "required": ["template", "steps", "fea", "question", "unread"], "additionalProperties": False}


# ------------------------------------------------------------------------------------------------- a step into a template's own change

def _written_number(text: Any, sentence: str, what: str) -> tuple[str | None, str | None]:
    """A number as the sentence writes it, kept as text for the shape routes that read text (the coupon's, the wing's)."""
    number, reason = _number(text, sentence, what)
    if reason:
        return None, reason
    return str(text).strip(), None


def _factor(args: dict[str, Any], sentence: str) -> tuple[Decimal | None, str | None]:
    """A scale's factor, by the fixed table: 1 plus or minus a percentage as written, or a multiple as written or in words."""
    percent, times = args.get("percent"), args.get("times")
    if percent is not None and times is not None:
        return None, "it gives both a percentage and a multiple"
    if percent is not None:
        value, reason = _number(percent, sentence, "percentage")
        if reason:
            return None, reason
        if not isinstance(args.get("grow"), bool):
            return None, "it does not say whether the size grows or shrinks by the percentage"
        factor = Decimal(1) + (abs(value) / 100 if args["grow"] else -abs(value) / 100)
        if factor <= 0:
            return None, f"{percent} % smaller leaves nothing"
        return factor, None
    if times is not None:
        word = re.sub(r"\s+", " ", str(times)).strip().lower()
        if word in TIMES_WORDS:
            if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", _plain(sentence)):
                return TIMES_WORDS[word], None
            return None, f"its multiple {times!r} is not written in the sentence"
        value, reason = _number(times, sentence, "multiple")
        return (None, reason) if reason else (abs(value), None)
    return None, "a scale gives a percentage or a multiple"


def _unit_of(args: dict[str, Any]) -> str | None:
    unit = args.get("unit")
    return str(unit).strip() if isinstance(unit, str) and unit.strip() else None


def _sized(args: dict[str, Any], sentence: str, as_number: bool) -> tuple[dict[str, Any] | None, list[str]]:
    """A feature's sizes, each a number the sentence writes."""
    given = args.get("sizes")
    if given is None:
        return None, []
    out, reasons = {}, []
    for item in given if isinstance(given, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get("size"), str):
            reasons.append("a feature's size names no size")
            continue
        number, reason = _number(item.get("value"), sentence, f"{item['size']} value")
        if reason:
            reasons.append(reason)
            continue
        out[item["size"]] = float(number) if as_number else str(item.get("value")).strip()
    return out, reasons


def _engine_number(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() and abs(value) < 10**15 else float(value)


def change_of(template: str, tool: str, args: dict[str, Any], sentence: str) -> tuple[dict[str, Any] | None, list[str]]:
    """A step as the template's own shape route takes it (`ShapeChange`, `WingShapeChange`, `RepairShapeChange`), or why it cannot be:
    a tool the template does not take, a number the sentence does not write, a unit it does not write beside it, or a change its model
    refuses. A repair's numbers are numbers, as its route reads them; the coupon's and the wing's are the text written."""
    if tool not in ACTIONS[template]:
        return None, [f"{tool} is not a tool of the {TITLES[template].lower()} template"]
    page = PAGES[template]
    numeric = page == "repair"
    unit = _unit_of(args)
    change: dict[str, Any] = {"action": tool}
    reasons: list[str] = []
    if tool in ("set", "add"):
        change["size"] = args.get("size")
        if numeric:
            number, reason = _number(args.get("value"), sentence, "value")
            change["value"] = None if number is None else _engine_number(number)
        else:
            change["value"], reason = _written_number(args.get("value"), sentence, "value")
        if reason:
            return None, [reason]
        if unit:
            change["unit"] = unit
        reasons += _value_reasons({"value": args.get("value"), "unit": unit}, sentence)
    elif tool == "scale":
        change["size"] = args.get("size")
        factor, reason = _factor(args, sentence)
        if reason:
            return None, [reason]
        change["factor"] = _engine_number(factor) if numeric else format(factor.normalize(), "f")
    elif tool == "feature":
        change["feature"], change["on"] = args.get("feature"), args.get("on")
        sizes, more = _sized(args, sentence, numeric)
        reasons += more
        if sizes:
            change["sizes"] = sizes
            if unit:
                change["unit"] = unit
        if args.get("angles") is not None:
            angles = []
            for angle in args["angles"] if isinstance(args["angles"], list) else []:
                number, reason = _number(angle, sentence, "angle")
                if reason:
                    reasons.append(reason)
                else:
                    angles.append(_engine_number(number))
            change["angles"] = angles
    elif tool == "add_rib":
        change["at"], reason = _written_number(args.get("at"), sentence, "place")
        if reason:
            return None, [reason]
        if unit:
            change["unit"] = unit
    elif tool in ("remove_rib", "move_rib"):
        rib, reason = _count(args.get("rib"), sentence, "rib")
        if reason:
            return None, [reason]
        change["rib"] = rib
        if tool == "move_rib":
            key = "at" if args.get("at") is not None else "by"
            change[key], reason = _written_number(args.get(key), sentence, "place" if key == "at" else "distance")
            if reason:
                return None, [reason]
            if unit:
                change["unit"] = unit
    else:  # a repair's steps
        count, reason = _count(args.get("count"), sentence, "count")
        if reason:
            return None, [reason]
        change["count"] = count
        if args.get("angles"):
            angles = []
            for angle in args["angles"] if isinstance(args["angles"], list) else []:
                number, why = _number(angle, sentence, "angle")
                if why:
                    reasons.append(why)
                else:
                    angles.append(_engine_number(number))
            change["angles"] = angles
    if reasons:
        return None, reasons
    model = {"coupon": ShapeChange, "wing": WingShapeChange, "repair": RepairShapeChange}[page]
    try:
        made = model(**change)
    except ValidationError as exc:
        return None, [_first_error(exc)]
    return made.model_dump(exclude_none=True), []


# ------------------------------------------------------------------------------------------------- making the changes, and the check

@dataclass
class Made:
    """What a template's own functions make of the changes on a copy of its starting part: every change or none."""

    ok: bool
    done: list[str] = field(default_factory=list)
    refused: list[dict[str, Any]] = field(default_factory=list)


def laid(template: str, start: dict[str, Any], changes: list[tuple[dict[str, Any], str]], sentence: str) -> list[tuple[dict[str, Any], str]]:
    """A repair's changes with every new ply's angle where the sentence gives them all one (`new_plies`): how many plies a change adds is
    counted on the repair the changes before it make."""
    if PAGES[template] != "repair":
        return changes
    out: list[tuple[dict[str, Any], str]] = []
    for change, quote in changes:
        if len(change.get("angles") or []) == 1:
            before = repair_shape_tools.change_repair_shape(start, [c for c, _ in out]).repair if out else start
            change = change | {"angles": new_plies.every_new_ply(before, change["action"], change.get("count"), change["angles"], sentence)}
        out.append((change, quote))
    return out


def made_on(template: str, start: dict[str, Any], changes: list[dict[str, Any]], every: bool) -> Made:
    """The changes made in order on a copy of the template's starting part by the functions its own shape route uses, and the part they
    make read by the engine where that needs no solver: a wing the engine cannot work, or a repair whose shape it cannot build, is
    refused in its words. A coupon's or a plate's setup check needs the fea package, so the CAD page judges it as it previews it."""
    page = PAGES[template]
    if page == "coupon":
        out = shape_tools.change_shape(start, changes, every=every)
        return Made(out.ok, list(out.done), list(out.refused))
    if page == "wing":
        wing = change_wing_shape(start, changes)
        if not wing.ok:
            return Made(False, refused=list(wing.refused))
        _, refused = wing_shape_tools.worked(wing.wing)
        return Made(True, list(wing.done)) if refused is None else Made(False, refused=[{"change": 0, "reason": f"the wing it makes: {refused}"}])
    repair = repair_shape_tools.change_repair_shape(start, changes)
    if not repair.ok:
        return Made(False, refused=list(repair.refused))
    found = repair_shape_tools.judged(repair.repair)
    if found.state == "fail":
        return Made(False, refused=[{"change": 0, "reason": f"the repair it makes: {p['message']}"} for p in found.problems])
    return Made(True, list(repair.done))


# The counts a change of a repair's steps sets, by the key of the template's own count (`repair_shape_tools`), with the line's word.
_COUNTS = {"set_steps": ("steps", "Steps"), "regroup": ("plies_per_step", "Plies in each step")}


def as_it_is(change: dict[str, Any], shape: dict[str, Any], before: tuple[str, ...] = ()) -> str | None:
    """The line of a size the sentence gives as the template already has it, which no change makes ("a 2 m half span" on a wing whose
    half span is 2 m): set to the same number in the size's own unit, or with no unit. So for a repair's steps and the plies in each
    ("5 steps of 2 plies" on steps of 2), where no change `before` it touched that count. None for any other change."""
    if change.get("action") in _COUNTS:
        key, word = _COUNTS[change["action"]]
        held = next((c.get("value") for c in shape.get("counts") or [] if c.get("key") == key), None)
        touched = {"set_steps": {"add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"}, "regroup": {"regroup", "regroup_steps"}}[change["action"]]
        return f"{word}: {held}, as the template has it" if held == change.get("count") and not touched & set(before) else None
    if change.get("action") != "set":
        return None
    size = next((s for s in shape.get("sizes") or [] if s.get("key") == change.get("size")), None)
    unit = change.get("unit")
    if size is None or (unit is not None and unit != size.get("unit")):
        return None
    try:
        same = size.get("value") is not None and Decimal(str(change.get("value"))) == Decimal(str(size["value"]))
    except (ArithmeticError, ValueError):
        return None
    if not same:
        return None
    label = re.sub(r"\s*\(.*\)$", "", str(size.get("label") or change["size"]))
    return f"{label}: {change['value']} {size.get('unit') or ''}".rstrip() + ", as the template has it"


# The marks a span may be copied without (ADR-0163 amendment 2): emphasis and code marks, and a list's bullet or number at a line's start.
_MARKS = re.compile(r"^[ \t]*(?:[-*•]|\d+[.)])[ \t]+|[*_`]+", re.MULTILINE)


def _bare(text: str) -> tuple[str, list[int]]:
    """The text as a span is matched in it: its marks left out, each run of spaces one space, lower case; and, for each character kept,
    where it stands in the text."""
    kept: list[tuple[str, int]] = []
    marks = [(m.start(), m.end()) for m in _MARKS.finditer(text)]
    at = 0
    for i, ch in enumerate(text.replace("−", "-").replace("“", '"').replace("”", '"').replace("’", "'")):
        while at < len(marks) and marks[at][1] <= i:
            at += 1
        if at < len(marks) and marks[at][0] <= i < marks[at][1]:
            ch = " "  # a mark stands as a space, so the words beside it stay apart
        if ch.isspace():
            if not kept or kept[-1][0] == " ":
                continue
            ch = " "
        kept.append((ch.lower(), i))
    while kept and kept[-1][0] == " ":
        kept.pop()
    return "".join(c for c, _ in kept), [i for _, i in kept]


def own_span(span: str, sentence: str) -> str | None:
    """The sentence's own words for a span the model gives: the span as the sentence writes it, marks and all, where the span copies the
    sentence with its emphasis, code marks or a list's bullets and numbers left out, or its spaces changed; None where it copies none."""
    bare, _ = _bare(span)
    whole, where = _bare(sentence)
    found = whole.find(bare) if bare.strip() else -1
    if found < 0:
        return None
    return sentence[where[found]:where[found + len(bare) - 1] + 1].strip().strip("*_`").strip()


def _fea_words(given: Any, sentence: str) -> tuple[list[str], list[str]]:
    """The spans of the sentence that are FEA's, each the sentence's own words, in the order the sentence writes them. A span is carried
    as the sentence writes it, of any length the sentence has (amendment 2): FEA reads the words, and no card quotes them."""
    spans, reasons = [], []
    for span in given if isinstance(given, list) else []:
        if not isinstance(span, str) or not span.strip():
            continue
        own = own_span(span, sentence)
        if own is None:
            reasons.append("words given to FEA are not words of the sentence")
            continue
        spans.append(own)
    if len(spans) > MAX_FEA:
        reasons.append(f"at most {MAX_FEA} spans of the sentence go to FEA")
    at = _plain(sentence)
    return sorted(dict.fromkeys(spans), key=lambda s: at.find(_plain(s))), reasons


def fea_message(spans: list[str], sentence: str | None = None) -> str:
    """The words carried to FEA's assistant (amendment 4): the engineer's own text from FEA's first span to the end of its last, as
    written, with its line breaks, headings, emphasis and list markers and every word between the spans, so a lead-in that says what
    the list after it is for ("for each of the three sizes:") and the sentences' own ends stay. What comes before the first span (the
    shape's words, drafted on the CAD page) is not carried. Without the sentence, or where a span is not found in it, the spans in its
    order, joined as a list."""
    places = [(at, at + len(span)) for span in spans if (at := sentence.find(span) if sentence else -1) >= 0]
    if not sentence or not places or len(places) != len(spans):
        return ", ".join(s.strip().rstrip(",;.") for s in spans)
    return sentence[min(a for a, _ in places):max(b for _, b in places)].strip()


# A number the sentence writes as a token of its own ("10", "0.04", the "8552" of "IM7/8552"; not the "7" of "IM7"), with the unit or
# word written after it, to name it by.
WRITTEN_NUMBER = re.compile(r'(?<![\w.])\d+(?:\.\d+)?(?:\s*(?:%|"|[a-z]+(?:/[a-z]+)?))?')


def _left_out(sentence: str, spans: list[str]) -> list[re.Match[str]]:
    """The numbers of the plain sentence that no span holds, a list's markers left out (ADR-0163 amendment 3): "1." numbers an item."""
    said = _plain(sentence)
    held: list[tuple[int, int]] = []
    for span in spans:
        part = _plain(span)
        at = said.find(part) if part else -1
        while at >= 0:
            held.append((at, at + len(part)))
            at = said.find(part, at + 1)
    markers = list_markers(sentence, said)
    return [m for m in WRITTEN_NUMBER.finditer(said)
            if m.start() not in markers and not any(a <= m.start() and m.end() <= b for a, b in held)]


def left_out(sentence: str, spans: list[str]) -> list[str]:
    """The numbers the sentence writes that no step's quote and none of FEA's words hold (ADR-0163 amendment 1): a size the sentence
    gives is drafted, given to FEA or asked about, never dropped without a word ("a 10 in coupon" drafted as the blank coupon). A list's
    markers are no numbers (amendment 3)."""
    return [m.group().strip() for m in _left_out(sentence, spans)]


# a length after an axis and an equals sign is a place on the part, not a size of it: "x = 50 mm"
_AT_AXIS = re.compile(r"\b[xyz]\s*=\s*$")
_NUMBER_AND_WORD = re.compile(r"(\d+(?:\.\d+)?)\s*(.*)")


def _length_mm(match: re.Match[str]) -> Decimal | None:
    """The length a written number states, in millimetres, or None when the word after it is no unit of length."""
    found = _NUMBER_AND_WORD.fullmatch(match.group().strip())
    if found is None or found.group(2) not in LENGTH_MM:
        return None
    return Decimal(found.group(1)) * LENGTH_MM[found.group(2)]


def _pieces(sentence: str) -> list[str]:
    """The sentence in pieces, each as it writes it: its lines, each cut after a full stop, a semicolon or a colon that stands outside
    brackets, so a piece is one statement of the problem ("(a [0/90]s stack, 0 parallel to x).", "direction 1 is the fibre:")."""
    out: list[str] = []
    for line in sentence.replace("\r\n", "\n").split("\n"):
        depth, start = 0, 0
        for i, ch in enumerate(line):
            depth += ch in "([{"
            depth -= ch in ")]}" and depth > 0
            ends = depth == 0 and ch in ".;:" and (i + 1 == len(line) or line[i + 1].isspace())
            if ends and not re.fullmatch(r"\s*\d{1,2}\.", line[start:i + 1]):  # a list's marker stays with its item
                out.append(line[start:i + 1])
                start = i + 1
        out.append(line[start:])
    return [p.strip() for p in out if p.strip().strip("*_`-").strip()]


def carried_to_fea(sentence: str, spans: list[str], quotes: list[str]) -> tuple[list[str], list[str]]:
    """What the code carries to FEA of the numbers no step and no span of FEA's holds (ADR-0163 amendment 3), and the sizes still
    missing. A number that is no size (a layup's angles, an axis's label, a modulus) goes to FEA in the piece of the sentence that
    writes it, as the sentence writes it, so nothing is dropped and no draft is refused for words that are not its shape. A length is a
    size, and still drafted or asked about (amendment 1), unless the steps draft that same length, or it is a place ("x = 50 mm").
    Returns (the sizes missing, as `left_out` names them; the pieces carried, in the sentence's order)."""
    said = _plain(sentence)
    drafted = {length for quote in quotes for m in WRITTEN_NUMBER.finditer(_plain(quote)) if (length := _length_mm(m)) is not None}
    pieces, at = [], 0
    for piece in _pieces(sentence):
        found = said.find(_plain(piece), at)
        if found >= 0:
            pieces.append((found, found + len(_plain(piece)), piece))
            at = found + len(_plain(piece))
    missing: list[str] = []
    carried: list[str] = []
    for m in _left_out(sentence, spans + quotes):
        length = _length_mm(m)
        if length is not None and length not in drafted and not _AT_AXIS.search(said[:m.start()]):
            missing.append(m.group().strip())
            continue
        piece = next((p for a, b, p in pieces if a <= m.start() < b), None)
        if piece is None:
            missing.append(m.group().strip())
        elif piece.rstrip(":").strip() not in carried:
            carried.append(piece.rstrip(":").strip())  # a heading's colon introduces what follows, which FEA's own words hold
    return missing, carried


def blank_units(template: str, changes: list[dict[str, Any]], sentence: str) -> str | None:
    """The unit system a blank coupon or plate starts in when every length its sizes are written in is in inches (ADR-0163 amendment 1),
    as an engineer sets the form's Units row before typing them: "in-ksi" when the sentence writes ksi, else "in-psi". None otherwise,
    and with lengths of both systems: the template's own system, into which a size in the other system's unit is converted by the
    engine's constants, its line saying what was given (ADR-0061 amendment 2)."""
    if PAGES[template] != "coupon":
        return None
    systems = set()
    for change in changes:
        written = [change.get("unit")] + [s.get("unit") for s in change.get("sizes") or [] if isinstance(s, dict)]
        for unit in written:
            named = unit_named(str(unit)) if unit else None
            if named in COUPON_UNITS and COUPON_UNITS[named][0] == "length":
                systems.add(COUPON_UNITS[named][1])
    if systems != {"US"}:
        return None
    return "in-ksi" if re.search(r"\bksi\b", sentence, re.IGNORECASE) else "in-psi"


def blank_share(template: str, changes: list[tuple[dict[str, Any], str]], shape: dict[str, Any]) -> str | None:
    """The question asked back when a change makes a share of, or adds to, a size the template leaves blank and the sentence does not
    set first ("the coupon template but 20% wider"): there is nothing to start from, and the draft never chooses one (ADR-0163
    amendment 1). None when every such size has a value."""
    blank = {s["key"]: s for s in shape.get("sizes") or [] if s.get("value") is None}
    for change, quote in changes:
        size = change.get("size")
        if change.get("action") == "set":
            blank.pop(size, None)
        elif change.get("action") in ("scale", "add") and size in blank:
            name = re.sub(r"\s*\(.*\)$", "", str(blank[size].get("label") or size)).lower()
            return f"The {TITLES[template].lower()} template has no {name} yet, so “{quote}” has nothing to start from. What {name} should it have?"
    return None


# A size given along an axis ("250 mm in x", "200 mm along y", "120 mm in the x direction", "an x-length of 90 mm"): on a coupon or a plate
# the page's x runs across the width and its y along the length (ADR-0065), so the axis says which size it is (ADR-0163 amendment 5).
SIZE_AXIS = re.compile(r"\b(?:in|along|parallel\s+to)\s+(?:the\s+)?([xy])(?:[\s-]*(?:axis|direction))?(?![a-z0-9=])"
                       r"|(?<![a-z0-9=])([xy])[\s-]*(?:direction|dimension|extent|length|span|axis)\b"  # "(our x axis)" too: ADR-0163 am. 7
                       r"|\(\s*(?:its\s+|the\s+)?([xy])\s*\)")  # the letter alone in brackets, "250 mm wide (y)": ADR-0163 am. 9
AXIS_SIZE = {"x": "width", "y": "length"}


def _axes_of(words: str) -> set[str]:
    return {m.group(1) or m.group(2) or m.group(3) for m in SIZE_AXIS.finditer(words)}


def _axis_beside(quote: str, value: Any) -> set[str]:
    """The axis a quote of several sizes gives the one set: the words from its number to the next ("400 mm long (y) by 250 mm wide (x)")."""
    numbers = list(re.finditer(r"\d+(?:\.\d+)?|\.\d+", quote))
    wanted = setup_tools._decimal(setup_tools._text(value))
    found: set[str] = set()
    for m, following in zip(numbers, [*numbers[1:], None]):
        if wanted is not None and Decimal(m.group()) == wanted:
            found |= _axes_of(quote[m.end():following.start() if following else len(quote)])
    return found


def size_by_axis(template: str, change: dict[str, Any], quote: str, sentence: str) -> tuple[str, str] | None:
    """The axis letter the words give a size set on a coupon or a plate, and which of its length and width that is: along x the width,
    along y the length (turned where the sentence says its x runs along the length). None when they name no axis, or two."""
    if PAGES.get(template) != "coupon" or change.get("action") != "set" or change.get("size") not in ("length", "width"):
        return None
    axes = _axes_of(_plain(quote))
    if len(axes) > 1:
        axes = _axis_beside(_plain(quote), change.get("value"))
    if not axes:  # the axis said in brackets just after the size the quote gives ("... 250 mm (its y axis)"; ADR-0163 amendment 7)
        at = _plain(sentence).find(_plain(quote))
        after = re.match(r"\s*\(([^()]{1,40})\)", _plain(sentence)[at + len(_plain(quote)):]) if at >= 0 and quote.strip() else None
        axes = _axes_of(after.group(0)) if after else set()
    if len(axes) != 1:
        return None
    axis = axes.pop()
    turned = x_along_length(_plain(sentence), template == "plate")
    return axis, AXIS_SIZE[("y" if axis == "x" else "x") if turned else axis]


def size_axis_reason(template: str, change: dict[str, Any], quote: str, sentence: str) -> str | None:
    """Why a size set on a coupon or a plate is the other of its length and width, by the axis its words give (`size_by_axis`). None
    when they name no axis or the right size."""
    given = size_by_axis(template, change, quote, sentence)
    if given is None or change["size"] == given[1]:
        return None
    size = given[1]
    axis = next(a for a, named in AXIS_SIZE.items() if named == size)
    return (f"its quote gives the size along {axis}, which is this part's {size} (x runs across the width, y along the length), "
            f"not its {change['size']}")


def put_on_axis(template: str, changes: list[tuple[dict[str, Any], str]], sentence: str) -> tuple[list[tuple[dict[str, Any], str]], dict[int, str], list[str]]:
    """The changes with each size on the side its axis names (ADR-0163 amendment 10): "long" and "wide" are the engineer's words for a
    side, the letter beside the number says which side of this page it is. With them, by place in the list, the axis of each size moved,
    and the reasons kept for a move that would change one side twice, which code does not settle."""
    given = [size_by_axis(template, change, quote, sentence) for change, quote in changes]
    moved = {i: g[0] for i, ((change, _), g) in enumerate(zip(changes, given)) if g is not None and g[1] != change["size"]}
    placed = [({**change, "size": given[i][1]}, quote) if i in moved else (change, quote) for i, (change, quote) in enumerate(changes)]
    reasons = []
    for i in moved:
        if sum(change.get("size") == placed[i][0]["size"] for change, _ in placed) > 1:
            change, quote = changes[i]
            reasons.append(f"the {change['action']} step: {size_axis_reason(template, change, quote, sentence)}")
    return placed, moved, reasons


def check_draft(raw: dict[str, Any], sentence: str, offered: dict[str, dict[str, Any]], every: bool) -> Checked:
    """The checks a draft passes before it is kept: a question asked back stands alone and decides nothing; the template is one on
    offer; each change is a tool it takes, with the sentence's own numbers and units and its own quote; the changes are made on a copy
    of the template's part, every one or none; and FEA's words are the sentence's own. The steps when it is kept: the template, one
    per change with the line it makes, and the words for FEA."""
    out = Checked()
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    spans, fea_reasons = _fea_words(raw.get("fea"), sentence)
    out.unread = _unread(raw.get("unread"), sentence, quoted | {_plain(s) for s in spans})
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        given = shown_numbers(draft_view(sentence, offered, every))  # the templates' own numbers, by their words (ADR-0139 amendment 1)
        reason = asked_back_reason(question, sentence, given)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, sentence, given)
        else:
            out.question = question.strip()
        return out
    template = raw.get("template")
    if template not in offered:
        out.reasons.append(no_step_reason(out.unread) if template is None else f"{template} is not a template on offer")
        return out
    out.reasons += fea_reasons
    changes: list[tuple[dict[str, Any], str]] = []
    lines = iter(())
    for raw_step in steps:
        if not isinstance(raw_step, dict) or not isinstance(raw_step.get("args"), dict):
            out.reasons.append("a step is not a tool with its arguments")
            continue
        tool = str(raw_step.get("tool"))
        quote_reason = _quote_reason(raw_step.get("quote"), sentence)
        if quote_reason:
            out.reasons.append(f"the {tool} step's quote {quote_reason}")
            continue
        change, reasons = change_of(template, tool, raw_step["args"], sentence)
        if reasons:
            out.reasons += [f"the {tool} step: {r}" for r in reasons]
            continue
        changes.append((change, str(raw_step["quote"]).strip()))
    changes, moved, turned = put_on_axis(template, changes, sentence)
    out.reasons += turned
    if out.reasons:
        return out
    missing, carried = carried_to_fea(sentence, spans, [quote for _, quote in changes])
    out.reasons += [f"“{n}” is in no step and in none of FEA's words: a size the sentence gives is drafted, or asked about" for n in missing]
    if out.reasons:
        return out
    if carried:  # a piece the code carries stands in for a span of FEA's it holds
        spans = [s for s in spans if not any(_plain(s) in _plain(c) for c in carried)] + carried
        at = _plain(sentence)
        spans = sorted(dict.fromkeys(spans), key=lambda s: at.find(_plain(s)))
    start = offered[template]
    units = blank_units(template, [c for c, _ in changes], sentence)
    if units:
        start = blank_content(start["form"]["test"], units)
    shape = shape_of(template, start, every)
    asked = blank_share(template, changes, shape)
    if asked:
        out.question = asked
        return out
    changes = laid(template, start, changes, sentence)
    asked_as = [as_it_is(c, shape, tuple(b["action"] for b, _ in changes[:i])) for i, (c, _) in enumerate(changes)]
    made_changes = [c for (c, _), kept in zip(changes, asked_as, strict=True) if kept is None]
    if made_changes:
        made = made_on(template, start, made_changes, every)
        if not made.ok:
            out.reasons += [f"change {r['change']}: {r['reason']}" if r.get("change") else str(r["reason"]) for r in made.refused]
            return out
        lines = iter(made.done)
    stated = f", stated in {setup_tools.form_definition()['unit_systems'][units]['words']}" if units else ""
    out.steps = [_step(1, "Geometry", "template", f"Start from the {TITLES[template].lower()} template{stated}",
                       change={"template": template, "page": PAGES[template], **({"units": units} if units else {})})]
    for i, (change, quote) in enumerate(changes):
        kept = asked_as[i]
        why = f", because the words give it along {moved[i]}" if i in moved else ""
        n = len(out.steps) + 1
        out.steps.append(_step(n, "Geometry", change["action"], kept + why, quote=quote) if kept is not None
                         else _step(n, "Geometry", change["action"], next(lines) + why, quote=quote, change=change))
    if spans:
        words = fea_message(spans, sentence)
        out.steps.append(_step(len(out.steps) + 1, "Setup", "fea", f"In FEA: “{words}”", change={"words": words}))
    return out


def make_draft(assistant: Any, sentence: str, offered: dict[str, dict[str, Any]], every: bool, calls: list) -> Planned:
    """The draft for a sentence: one call to the model and one more try with the reasons (`planner.plan_with`)."""
    sentence = decimal_points(sentence)
    made = plan_with(assistant, calls, view=lambda refused: draft_view(sentence, offered, every, refused), schema=draft_schema(offered),
                     check=lambda raw: check_draft(raw, sentence, offered, every), system=SPECIALIST.instructions)
    return with_draft_lists(made, sentence, offered, every)


def with_draft_lists(made: Planned, sentence: str, offered: dict[str, dict[str, Any]], every: bool) -> Planned:
    """A proposed draft with what its card says of the part (ADR-0251): what the part holds that the sentence did not say, and what the
    sentence says that neither the shape nor the words for FEA take. Nothing of the draft changes."""
    from . import draft_run_lists  # it reads this module's words
    if made.state != "proposed":
        return made
    change = made.steps[0]["change"]
    template, start = change["template"], offered[change["template"]]
    if change.get("units"):
        start = blank_content(start["form"]["test"], change["units"])
    shape = shape_of(template, start, every)
    also = draft_run_lists.also_uses(template, start, made.steps, shape)
    return replace(made, also_uses=also, not_used=draft_run_lists.not_used(template, sentence, made.steps, [part["quote"] for part in made.unread], shape,
                                                                           [entry["says"] for entry in also]))
