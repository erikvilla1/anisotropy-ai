"""The workspace's planner for a wing and a repair (ADR-0144, build step 5): the same one call to the model, the same checks before a plan
is kept, and the same one approval, on a wing's description (a kept `wing` project, ADR-0122) or a repair's (which the page holds,
ADR-0135, so a repair's plan names no project). Nothing here computes a result (ADR-0001) and nothing here calls the model itself:
every change is the engine's own (`PlyChange`, ADR-0128; `RepairChange` and `RepairSweep`, ADR-0136), previewed by the engine before a
plan is kept, every number in a step is one the sentence writes, and a unit, a percentage of the span or a count in words is turned into
the engine's form by a fixed table, never by the model.

- A wing's tools: `add_plies` and `remove_plies` (plies of one angle in one part over a stretch of the half span), `analyze` (the hand
  calculation, ADR-0115), `check` (the finite element check, a job within the day's analyses, ADR-0119) and `answer`. The page reports
  the check as its job ends, and the answers (`WING_REPORTED`).
- A repair's tools: the engine's changes (`set`, `add_steps`, `remove_steps`, `set_steps`, `regroup`, `regroup_steps`), `sweep`,
  `use_pick` (the sweep's own pick, which no step writes: the model gives it no value), `solve` (the slice, ADR-0132), `bond` (followed
  until it lets go, ADR-0140), `plies` (the repair carried until its plies and its bond cannot hold the load, ADR-0141: a job of minutes
  the page starts and follows) and `answer`. The server carries every step but the plies' run and the answers (`REPAIR_REPORTED`).
- `wing_view`, `repair_view`: what the model is shown, never a title, a source, a name or a note (R-11). `wing_schema`,
  `repair_schema`: its answer in a fixed schema. `check_wing_plan`, `check_repair_plan`: the checks a plan passes before it is kept.
  `make_wing_plan`, `make_repair_plan`: one call and one more try (`planner.plan_with`).
- `changed_wing`: a wing plan's changes made by the engine, for its approval. `run_summary`: what a run record keeps of a run's answer.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import re
from decimal import Decimal
from typing import Any, get_args

from pydantic import ValidationError

from anisotropy_engine.repair import MissingRepairValues, RepairChange, RepairSweep, bond_needs, ply_needs, preview_change as preview_repair_change, repair_from_dict, repair_missing, \
    repair_unstated, solve_needs, sweep_repair
from anisotropy_engine.repair.repair_file import A_BALANCED, A_PULL
from anisotropy_engine.library import library_adhesive, library_material, list_datasets
from anisotropy_engine.repair.changes import CHOICES, QUANTITIES, STATED_PATHS, Stated
from anisotropy_engine.units import UNIT_SYSTEMS
from anisotropy_engine.wing.shape_changes import _in_length, length_unit
from anisotropy_engine.wing.changes import PARTS, PlyChange, change_wing, preview_change as preview_wing_change

from . import new_plies, safety_words, setup_tools, specialists, tool_list, typical_values
from .message_text import ends_at
from .planner import (ASK_WORDS, MAX_STEPS, NONE_SHOWN, Checked, Planned, Shown, _nullable, _question_reason, _quote_reason, _unread, answer_line, asked_back_reason, asked_unplanned, asks_for, left_out,
                      no_step_reason, own_words, quotes_of, read_cases, run_leaves_out, said_back, settling, decimal_points, plan_with, shown_numbers, stray_numbers)
from .proposals import _NUMBER, UNREAD_REASONS, line_load_unit, lost_sign, number_of, _plain, _squash, numbers_written, unit_named
from .repair_load import LoadRead, LoadReason, load_read
from .units_kept import asked_as, unit_reason as kept_reason

# What a refusal of the engine's may raise while it previews a change, works a sweep or reads a description.
REFUSALS = (ValueError, TypeError, KeyError, ArithmeticError)

# A count may be written as a word: the page's own (lib/wing-chat.ts and lib/repair-chat.ts, COUNT_WORDS), one way each.
COUNT_WORDS = {"a": 1, "an": 1, "one": 1, "another": 1, "single": 1, "a pair of": 2, "a couple of": 2, "two": 2, "three": 3, "four": 4,
               "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12}


def _step(n: int, role: str, tool: str, line: str, *, quote: str | None = None, regions: list[str] | None = None,
          change: dict[str, Any] | None = None, question: str | None = None) -> dict[str, Any]:
    return {"n": n, "role": role, "tool": tool, "line": line, "quote": quote, "regions": list(regions or []), "change": change,
            "question": question, "state": "planned", "note": None}


def _schema(tools: list[str], properties: dict[str, Any]) -> dict[str, Any]:
    """The model's answer (structured outputs), as a coupon's: steps of a tool on offer, its arguments (every one, null where it takes
    none) and its quote; a question asked back; the words not read."""
    text = {"type": "string"}
    args = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": tools}, "args": args, "quote": text},
            "required": ["tool", "args", "quote"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    return {"type": "object",
            "properties": {"steps": {"type": "array", "items": step}, "question": _nullable(text), "unread": {"type": "array", "items": unread}},
            "required": ["steps", "question", "unread"], "additionalProperties": False}


def _opened(raw: dict[str, Any], sentence: str, places: str = "", shown: Shown = NONE_SHOWN) -> tuple[Checked, list | None]:
    """The words not read, and a question asked back, which stands alone with no step, or no step at all; the steps to check otherwise
    (None when the answer is settled here), as a coupon's plan is read. `places` is the words of the places on offer (a part's ends,
    ADR-0171 amendment 2): a question may write a number they write, to say which place it asks of, beside the sentence's own. `shown`
    is the numbers the view showed the model: a question may write one by the word the view names it by (ADR-0139 amendment 1)."""
    out = Checked()
    steps = raw.get("steps")
    steps = steps if isinstance(steps, list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    out.unread = _unread(raw.get("unread"), sentence, quoted)
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        allowed = f"{sentence} {places}" if places else sentence
        reason = asked_back_reason(question, allowed, shown)  # as a coupon's: a question, deciding nothing (ADR-0144, step 4)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, allowed, shown)
        else:
            out.question = question.strip()
        return out, None
    if not steps:
        out.reasons.append(no_step_reason(out.unread))
        return out, None
    return out, steps


def _number(text: Any, sentence: str, what: str, named: bool = False, directed: bool = False) -> tuple[Decimal | None, str | None]:
    """One number as a step copies it from the sentence: the number, or why it cannot be one (none, several, one the sentence does not
    write, or one it writes only with a minus the step leaves off, ADR-0144 amendment 31). A minus may come from the words, as a coupon's
    force's may. `named`: `what` names whose value it is already ("the patch's ply thickness"), so the reason does not begin "its".
    `directed`: the step gives the value's direction beside it, and may turn that instead of the sign."""
    if text is None or not str(text).strip():
        return None, f"it names no {what}" if not named else f"{what} is given no value"
    found = numbers_written(str(text))
    if len(found) != 1:
        return None, f"{what if named else f'its {what}'} {text!r} is not one number"
    stray = stray_numbers(str(text), sentence)
    if stray:
        return None, f"{', '.join(stray)} is not a number the sentence writes; a value is copied as written and the tools convert it"
    signed = None if directed else lost_sign(found[0], sentence)
    if signed:
        return None, f"the sentence writes {signed}, and the step gives {setup_tools._written(found[0])}: copy the value with its sign"
    return found[0], None


# what a count written in one word with it is of ("a three-step joint", "two-row splice"), beside a word that only looks like one ("two-part paste")
_COUNTED = r"(?:step|ply|plies|layer|row|bolt|fastener|rivet|pin|screw|hole|column|line|stage|tier)s?(?:ped|ed)?\b"


def rows_listed(table: str, entries: Any) -> int | None:
    """How many rows of a table a description lists one by one ("6 kN on the first bolt, 4 kN on the second"): two or more, numbered from 1 with
    none left out. The count is then the list's own, whether the sentence writes it or not. None for anything else."""
    rows = {int(m.group(1)) for entry in entries if isinstance(entry, dict) and (m := re.match(rf"{table}\.(\d+)\.", str(entry.get("path") or "")))}
    return len(rows) if len(rows) > 1 and rows == set(range(1, len(rows) + 1)) else None


def _count(text: Any, sentence: str, what: str, named: bool = False) -> tuple[int | None, str | None]:
    """A count as the sentence writes it, in digits or in words ("two plies", "add a step"), turned into a whole number by the table."""
    whose = what if named else f"its {what}"
    word = re.sub(r"\s+", " ", str(text or "")).strip().lower()
    if word in COUNT_WORDS:
        if re.search(rf"(?<![\w-]){re.escape(word)}(?!\w)(?!-(?!{_COUNTED}))", _plain(sentence)):
            return COUNT_WORDS[word], None
        return None, f"{whose} {text!r} is not written in the sentence"
    value, reason = _number(text, sentence, what, named)
    if reason:
        return None, reason
    if value != value.to_integral_value() or value < 1:
        return None, f"{whose} {text!r} is not a whole number of 1 or more"
    return int(value), None


def _first_error(exc: ValidationError) -> str:
    """The engine's own reason for a change it does not take, without pydantic's frame."""
    error = exc.errors()[0]
    message = str(error.get("msg", "")).removeprefix("Value error, ")
    where = ".".join(str(part) for part in error.get("loc", ()) if part != "__root__")
    return message if not where else f"{where}: {message}"


def _words(text: str) -> str:
    """An engine sentence after a colon: its first word in lower case unless it is a name, as an answer's line is written."""
    first, _, rest = text.partition(" ")
    if first[:1].isupper() and first[1:].islower() and first.isalpha():
        first = first.lower()
    return f"{first} {rest}" if rest else first


# ===================================================================================================== a wing (ADR-0122, ADR-0128)

WING_CHANGES = ("add_plies", "remove_plies")
WING_RUNS = ("analyze", "check")
# The wing planner is a file (ADR-0185, api/specialists/planners/wing/): its instructions and its tools, in the order the model is shown them.
WING = specialists.load("wing")
WING_TOOLS = WING.tools_offered()
WING_REPORTED = ("check", "answer")  # the page reports the check as its job ends (`/v1/wings/checks/{job}`), and each answer
WING_ARGS = ("part", "angle", "count", "from", "to", "placement", "question")
WING_LINES = {"analyze": "Work the wing by hand: every flight case, its margins, mass, deflection and frequencies",
              "check": "Run the finite element check of the wing beside the hand calculation"}
SPAN_ENDS = {"root": Decimal(0), "tip": Decimal(100)}  # where along the half span, in percent from the root, by its word

# What the model is shown of each step, by name: its sentence and what it takes, from the one tool list (ADR-0183, its `wing` group).
WING_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("wing_planner", WING_TOOLS, "wing")


def wing_parts(wing: dict[str, Any]) -> list[str]:
    """The parts whose plies a change may set: those of the wing file that the wing has (the spar caps only when it has them)."""
    return [part for part in PARTS if isinstance(wing.get(part), dict)]


def wing_view(ask: str, wing: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence, the wing's units and each part on offer with the outer half of its laminate and its zones
    (fractions of the half span from the root, as the wing file holds them), and the tools. Never the wing's title or source (R-11)."""
    parts = []
    for part in wing_parts(wing):
        table = wing[part]
        parts.append({"part": part, "is": PARTS[part], "half_stack": list(table.get("half_stack") or []),
                      "sandwich": bool(table.get("core") or table.get("core_thickness")),
                      "zones": [{"start": z.get("start"), "end": z.get("end"), "half_stack": list(z.get("half_stack") or [])}
                                for z in table.get("zones") or [] if isinstance(z, dict)]})
    view: dict[str, Any] = {"sentence": ask, "wing": {"units": wing.get("units"), "parts": parts},
                            "tools": [{"name": name, "does": WING_TOOL_WORDS[name][0], "takes": dict(WING_TOOL_WORDS[name][1])} for name in WING_TOOLS]}
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def wing_schema(wing: dict[str, Any]) -> dict[str, Any]:
    text = {"type": "string"}
    parts = wing_parts(wing)
    return _schema(list(WING_TOOLS), {
        "part": _nullable({"type": "string", "enum": parts}) if parts else {"type": "null"}, "angle": _nullable(text), "count": _nullable(text),
        "from": _nullable(text), "to": _nullable(text), "placement": _nullable({"type": "string", "enum": ["beside", "middle"]}),
        "question": _nullable(text)})


# How a place along the span is written after its number (ADR-0128 amendment 4): a percentage, a length, or a share of the span
_NUM = r"(?<![\w.])[-+]?(?:\d+(?:\.\d+)?|\.\d+)"
_PLACE_UNIT = (r"(?:\s*(?P<percent>%|percent\b|per\s+cent\b|pct\b)|\s*(?P<length>mm|cm|m|met(?:re|er)s?|millimet(?:re|er)s?|centimet(?:re|er)s?|"
               r"ft|feet|foot|inch(?:es)?|in(?!\s+(?:the|a|an|each|both)\b))(?![a-z0-9])"
               r"|\s*(?P<share>(?:of|times|x)\s+(?:the\s+|its\s+)?(?:(?:wing|half|semi|full)(?:'s)?[\s-]*)*span\b))")
_PLACE = re.compile(rf"(?P<far>\b(?:last|outer(?:most)?|outboard|final)\s+)?(?P<number>{_NUM})(?:{_PLACE_UNIT})?(?P<tip>[^.,;\d]{{0,20}}?\b(?:from|of|before)\s+the\s+tip\b)?")
_TO_NEXT = re.compile(r"\s*(?:to|and|through|until|up\s+to|-)\s*(?:the\s+)?$")
LENGTH_WORDS = {"metre": "m", "metres": "m", "meter": "m", "meters": "m", "millimetre": "mm", "millimetres": "mm", "millimeter": "mm",
                "millimeters": "mm", "centimetre": "cm", "centimetres": "cm", "centimeter": "cm", "centimeters": "cm", "feet": "ft", "foot": "ft",
                "inch": "in", "inches": "in"}


def _places(words: str) -> list[tuple[Decimal, str | None, bool]]:
    """Each number of the words as a place along the span: its value, how it is written ("%", "share", a length unit, or None where the
    words give no unit) and whether it counts from the tip. The two ends of a range share a unit written once ("from 1 to 3 m", "20 and
    60%"), and a bare number between 0 and 1 is a share."""
    plain = _plain(words)
    found = list(_PLACE.finditer(plain))
    kinds: list[str | None] = []
    for m in found:
        length = m.group("length")
        bare = "share" if 0 < Decimal(m.group("number")) < 1 else None
        kinds.append("%" if m.group("percent") else LENGTH_WORDS.get(length, length) if length else "share" if m.group("share") else bare)
    written = [bool(m.group("percent") or m.group("length") or m.group("share")) for m in found]
    for i in range(len(found) - 1):
        if _TO_NEXT.fullmatch(plain[found[i].end():found[i + 1].start()]):
            if written[i + 1] and not written[i]:
                kinds[i] = kinds[i + 1]
            elif not written[i + 1] and kinds[i] is not None:
                kinds[i + 1] = kinds[i]
    return [(Decimal(m.group("number")), kind, bool(m.group("far") or m.group("tip"))) for m, kind in zip(found, kinds)]


# A number stands for a percentage of the half span with no unit written only where nothing but the end, a stop or a word a sentence goes on with
# follows it, and no part of the wing is named or counted by it. "1/2 of the span", "2 thirds", "3 bays", "rib 3", "2 chords" and "20 degrees" are asked for.
_PLACE_ENDS = re.compile(
    r"\s*(?:$|[;!?)\]]|[.,:](?!\s*\d)|\.\s|,\s|(?:%|percent\b|pct\b)|-\s*(?=[\d.])|(?:of|times|x)\s+(?:the\s+|its\s+)?(?:(?:wing|half|semi|full)(?:'s)?[\s-]*)*span\b"
    r"|out\b(?!\s+of\b)|(?:and|or|to|through|until|up|then|with|so|but|from|on|at|in|for|by|while|where|when|as|is|past|beyond|before|after|along|across|over|only|instead|please|"
    r"inclusive|measured|counted|outward|(?:out|in)board(?=\s*(?:$|[.,;]|(?:of|from|and|on)\b))|spanwise|span|half[\s-]span|semi[\s-]?span|b/2|run|check)\b)")
_LEADS = (r"to|from|first|last|inner|outer|inboard|outboard|outermost|innermost|and|or|between|until|till|through|about|around|approximately|roughly|nearly|some|at|is|be|are|as|up|within|over|past|beyond|"
          r"of|near|by|the|its|than|only|just|exactly|not|out|then|for|plus|minus|span|eta|x|y|z|location|percent|percentage|place|range|end|ends|start|starts|stop|stops")
_SPAN_SAID = re.compile(r"\s*(?:of|times|x)\s+(?:the\s+|its\s+)?(?:(?:(?:wing|half|semi)(?:'s)?[\s-]*)*span|way)\b|\s*(?:out|outboard)\s+from\s+the\s+root\b")
_PART_NAMED = re.compile(  # what stands before the number, where that is a name ("rib 3", "zone 3", "rib no. 3", "ribs 2 to 5") or the top of a fraction
    rf"(?:\d\s*[/:]\s*|\b(?!(?:{_LEADS})\b)[a-z]+(?:\s+(?:station|position|location|number|no|nr)\b)*\.?\s*[-(#]*\s*(?:\d+\s*(?:to|and|through|-|,)\s*)?|\b(?:rib|bay|frame|panel|station|zone)s?\s*[:=(]\s*)$")
# A share of something else than the half span the wing is stated by ("20 % of the chord", "20 % of the full span")
_SHARE_OF = re.compile(rf"(?P<number>{_NUM})\s*(?:%|percent\b|per\s+cent\b|pct\b)?\s*of\s+(?:(?:the|its)\s+)?(?:(?:wing|local|root|tip|mean)(?:'s)?\s+)?(?:chord|(?:full|whole|entire|total|overall|tip[\s-]to[\s-]tip)\s+(?:wing\s*)?span)\b")
_PLIES_AFTER = re.compile(r"\s+(?:(?:more|extra|new|additional|off|single|carbon|glass|cap|[±+-]*[\d.]+[\s-]?(?:°|deg(?:rees?)?|mm|in)?)[\s-]+){0,4}?(?:pl(?:y|ies)|layers?)\b")


def _no_place(number: Decimal, words: str) -> str | None:
    """What the words write where the number is no place along the span; None where they write it as one anywhere, or only as a count of plies."""
    plain, other = _plain(words), None
    for m in re.finditer(_NUM, plain):
        if Decimal(m.group()) != number:
            continue
        if _PLIES_AFTER.match(plain, m.end()):  # "add 2 0-degree plies"
            continue
        before = ends_at(_PART_NAMED, plain, m.start()) if not 0 < number < 1 else None  # no rib and no count is a share
        if _SPAN_SAID.match(plain, m.end()) or not before and _PLACE_ENDS.match(plain, m.end()):
            return None
        after = re.compile(r"\s*[^\s.,;!?]+(?:\s+(?!and\b|to\b|run\b)[^\s.,;!?]+)?").match(plain, m.end())
        other = other or (before.group() + m.group() if before else m.group() + (after.group() if after else ""))
    return other


def _span(text: Any, sentence: str, end: str, quote: str = "", wing: dict[str, Any] | None = None) -> tuple[Decimal | None, str | None]:
    """Where along the half span, as a percentage from the root: `root` or `tip` by the word, else a number the sentence writes, read by
    what it is written as: a percentage, a share of the span ("0.2 of the half span") or a length ("1 m"), which is worked out on the
    wing's own half span (ADR-0128 amendment 4). A place counted from the tip, or the outer part of the span, is turned to count from
    the root."""
    if text is None or not str(text).strip():
        return SPAN_ENDS["root" if end == "from" else "tip"], None
    word = str(text).strip().lower()
    if word in SPAN_ENDS:
        return SPAN_ENDS[word], None
    what = f"place along the span ({end})"
    number, reason = _number(text, sentence, what)
    if number is None:
        return None, reason
    for words in (quote, sentence):
        ways = {(kind, far) for value, kind, far in _places(words) if value == number}
        ways = {w for w in ways if w[0] is not None} or ways
        if ways:
            break
    if not {kind for kind, _ in ways} - {None, "share"} and (reason := asked_as(
            kept_reason(number, None, sentence, quote=quote, takes="length"), "Where is that along the half span, as a percentage or in the wing's own unit?")):
        return None, f"its {what} {text!r}: {reason}"  # 20" and 2' are lengths, and no 20 % or 2 %
    if other := next((m for m in _SHARE_OF.finditer(_plain(sentence)) if Decimal(m["number"]) == number), None):
        return None, f"its {what} {text!r}: the sentence writes “{other.group()}”, which is no share of the half span: plan nothing and ask where that is, as a percentage of the half span"
    if {kind for kind, _ in ways} <= {None, "share"} and (other := _no_place(number, sentence)):
        return None, f"its {what} {text!r}: the sentence writes “{other}”, which is no percentage of the half span and no length: plan nothing and ask where that is, as a percentage of the half span"
    if not ways:
        return number, None
    if len(ways) > 1:
        return None, f"its {what} {text!r} is written in more than one way in the sentence: plan nothing and ask for it as a percentage of the half span"
    kind, far = ways.pop()
    if kind in (None, "%"):
        place = number
    elif kind == "share":
        place = number * 100
    else:
        half = (wing or {}).get("geometry", {}).get("half_span")
        length = _in_length(number, kind, wing or {})
        if isinstance(length, str):
            return None, f"its {what} {number} {kind}: {length}"
        if not isinstance(half, (int, float)) or half <= 0:
            return None, f"its {what} {number} {kind} is a length, and this wing gives no half span to work it out on: ask for a percentage"
        place = 100 * length / Decimal(str(half))
        if place > 100:
            return None, f"its {what} {number} {kind} is past the tip: the half span is {half:g} {length_unit(wing or {})}"
    if place > 100 or place < 0:
        return None, f"its {what} {text!r} is not on the half span, which runs from 0 to 100 %"
    return (100 - place if far else place), None


# The words that put plies in or take them out, whatever else the sentence says of the wing ("reduce the stress by adding 2 plies")
_PUTS = re.compile(r"\b(?:add(?:s|ed|ing)?|insert(?:s|ed|ing)?|put(?:s|ting)?|lay(?:ing)?\s+(?:on|up)|more|extra|additional)\b")
_TAKES = re.compile(r"\b(?:remov(?:e|es|ed|ing)|delet(?:e|es|ed|ing)|tak(?:e|es|en|ing)\s+(?:out|off|away)|fewer|less)\b")
_BOTH_SIGNS = re.compile(r"(?:±|\+/-|\+-|plus\s+(?:or|and)\s+minus|plus-minus)\s*(\d+(?:\.\d+)?)")


def _way_reason(tool: str, quote: str) -> str | None:
    """Why a step puts plies in where its own words take them out, or the other way round. None where the words say both or neither."""
    puts, takes = _PUTS.search(_plain(quote)), _TAKES.search(_plain(quote))
    if tool == "add_plies" and takes and not puts:
        return "its words take plies out, and add_plies puts them in: use remove_plies"
    if tool == "remove_plies" and puts and not takes:
        return "its words put plies in, and remove_plies takes them out: use add_plies"
    return None


def _ply_change(tool: str, args: dict[str, Any], sentence: str, parts: list[str], quote: str, wing: dict[str, Any]) -> tuple[PlyChange | None, list[str]]:
    """A step's change of plies in the engine's form, every number the sentence's; or why it cannot be made one."""
    part = args.get("part")
    if part not in parts:
        return None, [f"{part or 'no part'} is not a part of this wing; it has {', '.join(parts)}"]
    way = _way_reason(tool, quote)
    reasons = [way] if way else []
    angle, reason = _number(args.get("angle"), sentence, "ply angle")
    if reason:
        reasons.append(reason)
    count, reason = _count(args.get("count"), sentence, "count of plies")
    reason = reason or asked_as(kept_reason(Decimal(count or 0), None, sentence, quote=quote, takes="count", words=COUNT_WORDS), "How many plies is that?")  # "2 mm of plies" is no 2 plies
    if reason:
        reasons.append(reason)
    start, reason = _span(args.get("from"), sentence, "from", quote, wing)
    if reason:
        reasons.append(reason)
    end, reason = _span(args.get("to"), sentence, "to", quote, wing)
    if reason:
        reasons.append(reason)
    placement = args.get("placement") or "beside"
    if placement not in ("beside", "middle"):
        reasons.append(f"{placement!r} is not a placement; plies go beside those of the same angle, or at the middle")
    if reasons:
        return None, reasons
    try:
        change = PlyChange(action=tool, part=part, angle=float(angle), count=count, start=float(start / 100), end=float(end / 100),
                           placement=placement if tool == "add_plies" else "beside")
    except ValidationError as exc:
        return None, [_first_error(exc)]
    return change, []


def check_wing_plan(raw: dict[str, Any], sentence: str, wing: dict[str, Any]) -> Checked:
    """A wing's plan judged against the sentence and the wing it was worked out on: only the tools on offer; every quote words of the
    sentence; every part one the wing has; every number the sentence's; the changes first, then the hand calculation and the check, each
    once, then the answers; at most `MAX_STEPS` steps; and every change previewed by the engine on the wing as the changes before it
    leave it, every one or none. The steps kept carry the engine's own sentence as their line and its `PlyChange` as their change."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(wing_view(sentence, wing)))
    if steps is None:
        return out
    parts = wing_parts(wing)
    planned: list[tuple[int, str, PlyChange | None, str, str | None]] = []
    ran: list[str] = []
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in WING_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(WING_TOOLS)}")
            continue
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool in WING_RUNS:
            if tool in ran:
                refuse("the plan works the wing by hand once" if tool == "analyze" else "the plan runs the check once")
                continue
            ran.append(tool)
            planned.append((index, tool, None, quote, None))
            continue
        if tool == "answer":
            reason = _question_reason(args.get("question"), sentence)
            if reason:
                refuse(reason)
            elif not ran:
                refuse("an answer reads the result of the hand calculation or the check, so it comes after one of them")
            else:
                planned.append((index, tool, None, quote, args["question"].strip()))
            continue
        if ran:
            refuse("a change after the hand calculation or the check would not be in it: the changes come first")
            continue
        change, reasons = _ply_change(tool, args, sentence, parts, quote, wing)
        for reason in reasons:
            refuse(reason)
        if change is not None:
            planned.append((index, tool, change, quote, None))

    # "±45" is two angles: a step for one of them alone would leave the other out
    changes = [(index, change, quote) for index, _, change, quote, _ in planned if change is not None]
    for index, change, quote in changes:
        both = {float(m.group(1)) for m in _BOTH_SIGNS.finditer(quote.lower())}
        if abs(change.angle) in both and change.angle and not any(c.part == change.part and c.angle == -change.angle for _, c, _ in changes):
            out.reasons.append(f"step {index}: its words write ±{abs(change.angle):g}, which is both signs, and no step takes "
                               f"{-change.angle:g}: ask whether the count is of each angle or of both together")

    # worked or answered with no change while the sentence asks for one no step makes: the answer would be read as the changed wing's
    out.reasons += run_leaves_out(out.unread, ran=any(entry[2] is None for entry in planned),
                                  changes=any(entry[2] is not None for entry in planned), refused=bool(out.reasons))
    left = None if out.reasons else asked_unplanned(sentence, quotes_of(steps), out.unread)  # as a coupon's (ADR-0144 amendment 31)
    if left:
        out.reasons.append(left)
    if len(planned) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(planned)} steps; a plan has at most {MAX_STEPS}")
    if out.reasons:
        return out

    lines: dict[int, str] = {}
    data = wing
    for index, _, change, _, _ in planned:
        if change is None:
            continue
        try:
            preview = preview_wing_change(data, change)  # the engine's change, worked by hand before and after
        except REFUSALS as exc:
            out.reasons.append(f"step {index}: {str(exc) or exc.__class__.__name__}")
            return out
        lines[index], data = preview["words"], preview["wing"]

    kept = []
    for index, tool, change, quote, asked in planned:
        if change is not None:
            kept.append(_step(0, "Setup", tool, lines[index], quote=quote, regions=[change.part], change=change.model_dump(mode="json")))
        elif tool == "answer":
            kept.append(_step(0, "Report", tool, answer_line(asked), quote=quote, question=asked))
        else:
            kept.append(_step(0, "Solver", tool, WING_LINES[tool], quote=quote))
    for n, step in enumerate(kept, start=1):
        step["n"] = n
    out.steps = kept
    return out


def make_wing_plan(assistant: Any, sentence: str, wing: dict[str, Any], calls: list) -> Planned:
    sentence = decimal_points(sentence)
    return with_wing_card(plan_with(assistant, calls, view=lambda refused: wing_view(sentence, wing, refused), schema=wing_schema(wing),
                                    check=lambda raw: check_wing_plan(raw, sentence, wing), system=WING.instructions), wing)


def with_wing_card(made: Planned, wing: dict[str, Any]) -> Planned:
    """A proposed wing plan with what its card says of the run (ADR-0251), read from the wing before and after its steps; nothing of the plan
    changes."""
    from . import wing_run_card  # it reads this module's words
    return made if made.state != "proposed" else dataclasses.replace(made, run_card=wing_run_card.of(wing, made.steps))


def changed_wing(wing: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any] | None:
    """A wing plan's changes made in order by the engine (`change_wing`), for its approval: the wing file they give, or None when the
    plan changes nothing. A change the wing no longer takes raises the engine's refusal."""
    changes = [PlyChange(**step["change"]) for step in steps if step["tool"] in WING_CHANGES]
    if not changes:
        return None
    for change in changes:
        wing = change_wing(wing, change)
    return wing


# ===================================================================================================== a repair (ADR-0135, ADR-0136)

REPAIR_ACTIONS = get_args(RepairChange.model_fields["action"].annotation)  # the engine's changes: describe, set and the steps'
# The repair planner's steps, in the order the model is shown them: the tool list's (ADR-0183). The changes are those its approval
# carries as the engine's own `RepairChange`; the runs those that start one.
# The repair planner is a file (ADR-0185, api/specialists/planners/repair/), its tools among the tool list's.
REPAIR = specialists.load("repair")
REPAIR_TOOLS = REPAIR.tools_offered()
REPAIR_CHANGES = tuple(tool.name for tool in tool_list.offered("repair_planner", "repair") if tool.carries in REPAIR_ACTIONS and tool.name in REPAIR_TOOLS)
REPAIR_RUNS = tuple(tool.name for tool in tool_list.offered("repair_planner", "repair") if tool.kind == "starts_run" and tool.name in REPAIR_TOOLS)
REPAIR_REPORTED = ("answer", "plies")  # the page starts the plies' run (a job of minutes) and follows it; the server carries the rest
REPAIR_ARGS = ("quantity", "value", "unit", "count", "angles", "start", "end", "values", "load", "load_unit", "cut_faces", "question", "form", "stated",
               "choice", "table")
# The three typed descriptions (ADR-0219): each is the engine's description of its own paths, read as a describe step's are.
TYPED_DESCRIPTIONS = ("hold", "gauge", "weave")
# Their one choice, one argument for the three as the API's structured outputs take at most 16 parameters of a union type: how the panel
# is held, the face a gauge reads, or how a ply's fibres run.
TYPED_CHOICES = (*CHOICES["panel.held"], *CHOICES["panel.gauge_face"], *CHOICES["patch.weave"])
SET_QUANTITIES = tuple(QUANTITIES)
SWEPT = ("step_length", "bondline", "cover_overlap", "patch_overlap", "steps")
STEPS_WORDS = "the number of steps"
REPAIR_LINES = {"solve": "Solve the slice of the repair as it then stands", "bond": "Follow the bond until it lets go",
                "plies": "Carry the repair until its plies and its bond cannot hold the load"}
SOLVED = ("solve", "bond", "plies")  # the runs of the slice, each planned once, after every change and the sweep
CUT_FACES = ("open", "bonded")

# A unit as the engine spells it (engine units.py), from the page's own table (lib/repair-chat.ts, ENGINE_UNIT); a unit the engine has
# no name for goes to it as written and is refused there in its words.
REPAIR_UNITS = {
    "mm": "mm", "millimeter": "mm", "millimeters": "mm", "millimetre": "mm", "millimetres": "mm", "cm": "cm", "m": "m", "in": "in", "inch": "in",
    "inches": "in", '"': "in", "n/mm": "N/mm", "n/m": "N/m", "kn/m": "kN/m", "kn/mm": "kN/mm", "lb/in": "lb/in", "lbf/in": "lb/in", "lbs/in": "lb/in",
    "lb/inch": "lb/in", "lbf/inch": "lb/in", "lbs/inch": "lb/in", "pli": "lb/in", "kip/in": "kip/in", "kips/in": "kip/in", "psi": "psi", "ksi": "ksi",
    "msi": "Msi", "mpa": "MPa", "gpa": "GPa",
}
_UNIT_AFTER = re.compile(r"\s*(kn/mm|kn/m|n/mm|n/m|lbf?s?/in(?:ch)?|kips?/in|pli|millimet(?:er|re)s?|mm|cm|inch(?:es)?|in|\"|m|psi|ksi|msi|mpa|gpa)(?![a-z/])")

# What each step does and takes, in the model's words: the tool list's (ADR-0183), where each repair tool is defined once
# (`tool_groups/repair.py`).
REPAIR_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("repair_planner", REPAIR_TOOLS, "repair")


# What each path of a description is, in the model's words (the engine's `STATED_PATHS`): the paths are shown with these.
TABLE_PATH_WORDS = {"parent": "the laminate's", "patch": "the patch's", "cover": "the cover plies'"}
KEY_PATH_WORDS = {
    "library": "material from the library, by its name as written", "name": "typed material's name, as written",
    "isotropic": "material, isotropic \"in its plane\" or \"in every direction\"", "E": "Young's modulus, for a ply isotropic in its plane",
    "nu": "Poisson's ratio, for a ply isotropic in its plane", "E1": "modulus along the fibres", "E2": "modulus across the fibres",
    "G12": "in-plane shear modulus", "nu12": "major Poisson's ratio", "ply_thickness": "ply thickness, one ply's thickness as written for its plies (\"plies ... thick\")", "E3": "modulus through the thickness",
    "G13": "shear modulus G13", "G23": "shear modulus G23", "nu13": "Poisson's ratio nu13", "nu23": "Poisson's ratio nu23",
    "layup": "plies' angles, one entry for each ply (the laminate's from its bottom face, the patch's deepest first, the cover's lowest first)",
    "plies": "number of plies, for plies isotropic in their plane, whose angle changes nothing",
    "weave": "fibres' run: tape (a unidirectional tape) or woven (a woven fabric, its fibres running both ways)",
}
PATH_WORDS = {
    "units": "the unit system the repair is stated in from now on: " + ", ".join(CHOICES["units"]),
    "kind": "flush (the patch's plies in the stepped cut) or external (a patch bonded on top over the hole)",
    **{f"{table}.{key}": f"{TABLE_PATH_WORDS[table]} {words}" for table in ("parent", "patch", "cover") for key, words in KEY_PATH_WORDS.items()},
    "damage.diameter": "the deepest cut's diameter (the hole's, for a patch bonded on top)", "steps.count": "the number of steps",
    "steps.plies": "the plies each step removes", "steps.length": "a step's length: one entry when every step is as long, else one for each "
    "ledge, the steps less one, from the widest step inward", "cover.overlap": "how far the cover plies reach past the widest cut",
    "patch.overlap": "how far a patch bonded on top reaches past the hole's edge", "patch.shape": "round or strip",
    "adhesive.shear_modulus": "the adhesive's shear modulus (a new adhesive)", "adhesive.thickness": "the bondline's thickness",
    "adhesive.shear_strength": "the adhesive's shear strength or allowable shear stress", "adhesive.poisson": "the adhesive's Poisson's ratio",
    "adhesive.peel_strength": "the adhesive's peel strength", "adhesive.library": "the library's adhesive whose published values fill what the sentence leaves out, by its id "
    "in the list of typical: only where the sentence asks for typical or published values", "panel.length": "the panel's length along the load",
    "panel.width": "the panel's width", "panel.held": "how the panel is held under its load: flat (on its back face) or ends (a strip "
    "gripped at its two ends, as in a test machine, free to bend between them; the panel's length is then its length between the grips)",
    "panel.gauge": "the length of a gauge centred on the repair of a strip gripped at its ends, as its test reads it (an extensometer's "
    "or a strain gauge's length)", "panel.gauge_face": "the face the gauge reads: back (the laminate's own face) or front (the repair's side)",
    "applied.load": "the load per unit width",
}


_MISSING = re.compile(r"\[(\w+)\] is missing: (\w+(?:, \w+)*)")


def in_words(reason: str) -> str:
    """The reader's "[patch] is missing: ply_thickness" as the offer's words, "the patch's ply thickness is not stated": the reason is
    shown to the engineer, who never sees a key (chat-answer criterion 8), and to the model, which reads the paths by these words."""
    def said(match: re.Match) -> str:
        table, keys = match.group(1), match.group(2).split(", ")
        words = [(PATH_WORDS.get(f"{table}.{key}") or f"the {table}'s {key.replace('_', ' ')}").split(",")[0].split(" (")[0] for key in keys]
        listed = words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"
        return f"{listed} {'is' if len(words) == 1 else 'are'} not stated"
    worded = _MISSING.sub(said, reason)
    return worded[:1].upper() + worded[1:] if worded != reason else reason


def _library_id(written: str) -> str | None:
    """A library material as the sentence names it ("IM7/8552"), by its id or its name with every mark and space taken out."""
    said = re.sub(r"[^a-z0-9]", "", written.lower())
    if not said:
        return None
    for dataset in list_datasets():
        for name in (dataset.get("material_id"), dataset.get("name")):
            if isinstance(name, str) and re.sub(r"[^a-z0-9]", "", name.lower()) == said:
                return dataset["material_id"]
    return None


def repair_digest(repair: dict[str, Any]) -> str:
    """The SHA-256 of a repair's description, the plan's `base`: its keys in order, and a whole number written as one whether it came as
    100 or 100.0, so a description that went through the browser's JSON is the same description."""
    def plain(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: plain(item) for key, item in value.items()}
        if isinstance(value, list):
            return [plain(item) for item in value]
        if isinstance(value, float) and value.is_integer() and abs(value) < 2 ** 53:
            return int(value)
        return value
    return hashlib.sha256(json.dumps(plain(repair), sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()


def _system(repair: dict[str, Any]) -> dict[str, Any]:
    return UNIT_SYSTEMS.get(repair.get("units"), UNIT_SYSTEMS["mm-MPa"])


def repair_view(ask: str, repair: dict[str, Any], refused: dict[str, Any] | None = None, cases_done: list[str] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence; the repair's units, whether its patch is flush or bonded on top, its steps and the plies in
    a step, whether the patch's plies are listed, and each quantity a change may set with its value as stated and its unit; the tools;
    and the sentence's cases planned before this request, when it states several (`cases_done`, the words of each, ADR-0144 amendment
    7). Never the repair's title or source (R-11). The repair is null where none is stated yet (ADR-0136 amendment 10)."""
    system = _system(repair)
    steps = repair.get("steps") if isinstance(repair.get("steps"), dict) else {}
    patch = repair.get("patch") if isinstance(repair.get("patch"), dict) else {}
    quantities = []
    for name, (table, key, kind, words) in QUANTITIES.items():
        stated = repair.get(table) if isinstance(repair.get(table), dict) else {}
        quantities.append({"quantity": name, "is": words, "value": stated.get(key), "unit": system[kind][1]})
    view: dict[str, Any] = {
        "sentence": ask,
        "repair": None if repair_unstated(repair) else {
                   "units": repair.get("units"), "patch": "bonded on top" if repair.get("kind") == "external" else "flush",
                   "steps": steps.get("count"), "plies_per_step": steps.get("plies", 1), "patch_plies_listed": isinstance(patch.get("layup"), list),
                   "quantities": quantities, "materials": _materials_held(repair), "panel": _panel_held(repair)},
        "paths": [{"path": path, "is": PATH_WORDS[path]} for path in STATED_PATHS if path != "adhesive.library" or typical_values.asked(ask)],
        "tools": [{"name": name, "does": REPAIR_TOOL_WORDS[name][0], "takes": dict(REPAIR_TOOL_WORDS[name][1])} for name in REPAIR_TOOLS],
        "cases_done": list(cases_done or [])}
    if typical_values.asked(ask):  # published values stand in for what the sentence leaves out only where it asks for them (ADR-0240)
        view["typical"] = typical_values.shown()
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def _weave_held(stated: dict[str, Any]) -> str | None:
    """How a table's own material's fibres run, as its library record or its table says (ADR-0219); None for plies of another's ply."""
    if "library" in stated:
        try:
            return "woven" if library_material(stated["library"], stated.get("dataset")).woven else "tape"
        except ValueError:
            return None
    return ("woven" if stated.get("weave") == "woven" else "tape") if "E1" in stated else None


def _panel_held(repair: dict[str, Any]) -> dict[str, Any]:
    """The repair's shape and how its panel is held, with its gauge (ADR-0219): only a strip is gripped, and a gauge reads a gripped one."""
    patch = repair.get("patch") if isinstance(repair.get("patch"), dict) else {}
    panel = repair.get("panel") if isinstance(repair.get("panel"), dict) else {}
    return {"shape": patch.get("shape", "round"), "held": panel.get("held", "flat"), "gauge": panel.get("gauge"),
            "gauge_face": panel.get("gauge_face", "back") if "gauge" in panel else None}


def _materials_held(repair: dict[str, Any]) -> dict[str, Any]:
    """What the repair's laminate, patch and cover plies are made of now, by the library's id or as typed, their plies, and one ply's
    thickness in the repair's units as the engine reads it (a library material's own, ADR-0144 amendment 6), so a question asked back
    may name the rule a flush patch's plies keep: never a typed material's name (R-11)."""
    thick = _ply_thicknesses(repair)
    held: dict[str, Any] = {}
    for table in ("parent", "patch", "cover"):
        stated = repair.get(table)
        if not isinstance(stated, dict):
            held[table] = None
            continue
        material = f"the library's {stated['library']}" if "library" in stated else "typed" if "E1" in stated else "the laminate's"
        layup = stated.get("layup")
        held[table] = {"material": material, "plies": len(layup) if isinstance(layup, list) else None, "weave": _weave_held(stated)}
        if table in thick:
            held[table]["ply_thickness"] = thick[table]
    return held


def _ply_thicknesses(repair: dict[str, Any]) -> dict[str, str]:
    """One ply's thickness of the laminate, the patch and the cover plies, written with the repair's length unit ("0.1829 mm"); none
    when the engine cannot read the repair as it stands."""
    try:
        read, _ = repair_from_dict(repair)
    except REFUSALS:
        return {}
    factor, unit = _system(repair)["length"]
    out: dict[str, str] = {}
    for table, material in (("parent", read.parent_material), ("patch", read.patch_material), ("cover", read.cover_material)):
        if material is not None:
            out[table] = f"{material.ply_thickness_m / factor:.6g} {unit}"
    return out


# The form of an answer, as the model that read the question says it (ADR-0136 amendment 10, as a joint's): one that states none is a number.
ANSWER_FORMS = ("number", "curve", "explanation", "comparison")


def repair_schema() -> dict[str, Any]:
    text = {"type": "string"}
    entry = {"type": "object", "properties": {"path": {"type": "string", "enum": list(STATED_PATHS)}, "value": text, "unit": text},
             "required": ["path", "value", "unit"], "additionalProperties": False}
    schema = _schema(list(REPAIR_TOOLS), {
        "quantity": _nullable({"type": "string", "enum": [*SET_QUANTITIES, "steps"]}), "value": _nullable(text), "unit": _nullable(text),
        "count": _nullable(text), "angles": _nullable({"type": "array", "items": text}), "start": _nullable(text), "end": _nullable(text),
        "values": {"type": "array", "items": text}, "load": _nullable(text), "load_unit": _nullable(text), "cut_faces": _nullable({"type": "string", "enum": list(CUT_FACES)}),
        "question": _nullable(text), "form": _nullable({"type": "string", "enum": list(ANSWER_FORMS)}), "stated": {"type": "array", "items": entry},
        "choice": _nullable({"type": "string", "enum": list(TYPED_CHOICES)}), "table": _nullable({"type": "string", "enum": list(TABLE_PATH_WORDS)})})
    # the cases first, as a coupon's (ADR-0144 amendments 5 and 7): the model says whether the sentence states several before a step
    schema["properties"] = {"cases": {"type": "array", "items": text}, "case": _nullable(text), **schema["properties"]}
    schema["required"] = ["cases", "case", *schema["required"]]
    return schema


_DOTTED = re.compile(r"(?<=[A-Za-z])\.(?=\s*(?:$|[/*·,;:)\]-])|\s)")


def undotted(text: str) -> str:
    """Units without the full stop an abbreviation is written with ("0.09 in.", "500 lb./in."): the point of a number stays."""
    return _DOTTED.sub("", text)


def _unit(unit: Any, sentence: str) -> tuple[str | None, str | None]:
    """A unit as the step copies it, in the engine's spelling; or why it is not the sentence's."""
    if unit is None:
        return None, None
    written = undotted(str(unit).strip())
    if not written or _squash(written) not in _squash(undotted(sentence)):
        return None, f"the unit {unit} is not written in the sentence"
    named = _squash(written)  # "N/mm²" is MPa there
    return REPAIR_UNITS.get(named, written), None


def name_written(name: str, sentence: str) -> bool:
    """Whether a name is the sentence's own: written there as it stands, or made only of words the sentence writes, in any order ("Inner
    titanium adherend" of a table's "titanium" and "inner adherend"; ADR-0144 amendment 33). A word it does not write makes it no name."""
    written = {word for word in re.findall(r"[^\W_]+", _plain(sentence))}
    words = re.findall(r"[^\W_]+", _plain(name))
    return bool(name) and (_squash(name) in _squash(sentence) or bool(words) and all(word in written for word in words))


def units_beside(sentence: str, number: Decimal) -> list[str | None]:
    """The unit the sentence writes right after each place it writes the number, None where it writes none."""
    text = _plain(undotted(sentence))
    found: list[str | None] = []
    for match in _NUMBER.finditer(text):
        value = number_of(match.group())
        if value is None or abs(value) != abs(number):
            continue
        after = _UNIT_AFTER.match(text, match.end())
        found.append(after.group(1) if after else None)
    return found


def _unit_meant(text: str) -> str | None:
    """The one name of a unit however it is written ("inches", "N per mm", "lbf/in"); None for words that are no unit."""
    line = line_load_unit(text)
    named = f"{line[0]}/{line[1]}" if line else REPAIR_UNITS.get(_squash(text)) or unit_named(text)
    return None if named is None else {"lb": "lbf"}.get(named, named).replace("lb/", "lbf/")


def _no_unit(value: Decimal, unit: str | None, sentence: str) -> str | None:
    """Why a value's unit is not the one the sentence writes with it: the value given with none where the sentence writes one everywhere
    (the engine would read it in the file's own unit), or given in a unit written beside another number ("the bondline 0.01 in and each step 10 mm"
    is no 0.01 mm; ADR-0144 amendment 31). A place that writes no unit beside the number says nothing: a range's end has its unit."""
    text, meant = _plain(undotted(sentence)), None if unit is None else _unit_meant(unit)
    if unit is not None and meant is None:
        return None
    beside = []
    for match in _NUMBER.finditer(text):
        number = number_of(match.group())
        if number is not None and abs(number) == abs(value):
            line, after = line_load_unit(text[match.end():]), _UNIT_AFTER.match(text, match.end())
            beside.append(f"{line[0]}/{line[1]}" if line else after.group(1) if after else None)
    if not beside or not all(beside) or (unit is not None and meant in {_unit_meant(b) for b in beside}):
        return None
    said = f"the sentence writes {setup_tools._written(abs(value))} {REPAIR_UNITS.get(beside[0].lower(), beside[0])}"
    return f"{said}, and the step gives it {'with no unit' if unit is None else f'in {unit}'}"


def _factor_as_load(value: Decimal, unit: str | None, message: str) -> str | None:
    """Why a number a step takes as a load may be a factor's figure, by the page's own rule (lib/repair-load.ts; ADR-0136 amendment 14): the
    message speaks of a factor, a margin or an allowance, and writes the number nowhere with the step's unit, or with the word load beside it in a
    sentence that speaks of none. None where it is said to be a load, or where the message speaks of no factor at all."""
    if not safety_words.may_state_factor(message):
        return None
    for sentence in (_plain(undotted(s)) for s in safety_words.sentences_of(message)):
        for match in _NUMBER.finditer(sentence):
            number = number_of(match.group())
            if number is None or abs(number) != abs(value):
                continue
            line, after = line_load_unit(sentence[match.end():]), _UNIT_AFTER.match(sentence, match.end())
            beside = f"{line[0]}/{line[1]}" if line else after.group(1) if after else None
            if _unit_meant(beside) == _unit_meant(unit) if unit and beside else not unit and safety_words.said_as_load(sentence, match.start(), match.end()):
                return None
    return (f"the message speaks of a factor or a margin and does not say that {setup_tools._written(abs(value))} is a load: a load is written with its unit, or with the word "
            "load beside it in a sentence of its own. A factor is never a load: leave the load as it is, or ask which load is meant")


def _load_read(value: Decimal, unit: str | None, sentence: str, message: str | None = None) -> LoadRead:
    """A step's load held to the unit the sentence writes with it (`load_read`), and refused where its number may be a factor's figure: that is asked
    of the number and the unit as written, before the unit is converted. `message` is the sentence with its factor's words still in it."""
    load = load_read(value, unit, sentence)
    factor = None if load.reason else _factor_as_load(value, unit, message or sentence)
    return load._replace(unit=None, reason=LoadReason(factor)) if factor else load


# one step or ledge named by its number or its place, as the repair page's chat reads it (`namesOneStep` in lib/repair-chat.ts)
_ONE_STEP = re.compile(r"\b(?:step|ledge)\s*(?:no\.?\s*|number\s+|#\s*)?(?:\d+(?![\d./]|\s*(?:mm|cm|m|in|inch|inches)\b|\s*\")|one|two|three|four|five|six)\b|"
                       r"\b(?:steps|ledges)\s+\d+\s*(?:,|and|&)\s*\d+\b|"
                       r"\b(?:first|second|third|fourth|fifth|sixth|\d+(?:st|nd|rd|th)|last|other|deepest|widest|top|bottom|lowest|uppermost|outer(?:most)?|"
                       r"inner(?:most)?|middle)\s+(?:steps?|ledges?)\b")
_EVERY_STEP = re.compile(r"\b(?:each|every|all(?: of)?(?: the)?)\s+(?:steps?|ledges?)\b")
_BUT_ONE = re.compile(r"\b(?:except|but|apart from|other than)\b")
ONE_STEP_REASON = ("the sentence gives one step its own length, and this step would set every step's; each ledge's own length is stated only with all "
                   "of them, one for each ledge from the widest step inward")


def _one_steps_length(tool: str, args: dict[str, Any], quote: str, sentence: str) -> str | None:
    """Why a length is not every step's: its quote names one step, or, where the quote names no step, the sentence does (ADR-0136 amendment 8)."""
    if tool == "set":
        single = args.get("quantity") == "step_length"
    else:
        stated = args.get("stated") if tool == "describe" and isinstance(args.get("stated"), list) else []
        single = sum(isinstance(entry, dict) and entry.get("path") == "steps.length" for entry in stated) == 1
    if not single:
        return None
    words, whole = _plain(quote), _plain(sentence)
    if not re.search(r"\b(?:steps?|ledges?)\b", words):
        words = whole
    elif words in whole:  # with the rest of its clause, where "except the first" stands
        words += re.split(r"[,;:?!]|\.(?!\d)|\s(?:and|then)\s", whole.split(words, 1)[1], maxsplit=1)[0]
    named = _BUT_ONE.search(words) if _EVERY_STEP.search(words) else _ONE_STEP.search(words)
    return ONE_STEP_REASON if named else None


def path_said(path: str) -> str:
    """A description's path in the words the model is shown it by ("the patch's ply thickness"): a reason shown to the engineer names no
    key (chat-answer criterion 8)."""
    return PATH_SAID.get(path) or PATH_WORDS[path].split(",")[0].split(" (")[0].split(":")[0]


PATH_SAID = {"units": "the repair's units", "kind": "whether the patch is flush or bonded on top", "patch.shape": "the patch's shape"}


def held_values(repair: dict[str, Any]) -> dict[str, tuple[Decimal, str]]:
    """Each quantity the view shows the model with its value as the repair holds it (`repair_view`'s `quantities`), by the path a
    description states it at, with the repair's unit: the bondline 0.1 mm."""
    system, held = _system(repair), {}
    for table, key, kind, _ in QUANTITIES.values():
        value = repair.get(table, {}).get(key) if isinstance(repair.get(table), dict) else None
        if f"{table}.{key}" in STATED_PATHS and isinstance(value, (int, float)) and not isinstance(value, bool):
            held[f"{table}.{key}"] = (Decimal(str(value)), system[kind][1])
    return held


def _kept(path: str, written: str, unit: str | None, held: dict[str, tuple[Decimal, str]]) -> dict[str, Any] | None:
    """A value the sentence does not write, restated as the repair holds it and the view shows it (its value, in the repair's unit or
    with none): it changes nothing, and a new adhesive, whose table a stated shear modulus starts afresh, keeps its bondline by it."""
    if path not in held:
        return None
    found = numbers_written(written)
    value, held_unit = held[path]
    if len(found) != 1 or found[0] != value or (unit is not None and unit.lower() != held_unit.lower()):
        return None
    return {"path": path, "value": float(value), "unit": held_unit}


# A ply thickness written as another table's ("the laminate's"): the words that name each table whose plies a repair holds.
TABLE_NAMED = {"parent": re.compile(r"\blaminate"), "cover": re.compile(r"\bcover")}


def ply_thicknesses(repair: dict[str, Any]) -> dict[str, tuple[Decimal, str]]:
    """The ply thickness of the laminate and of the cover plies as the repair holds them (a library material's from its record), in the
    repair's unit of length: what "the laminate's" names when a description gives it as another table's ply thickness."""
    try:
        stated, _ = repair_from_dict(repair)
    except REFUSALS:
        return {}
    factor, unit = _system(repair)["length"]
    held = {}
    for table, metres in (("parent", stated.ply_thickness_m), ("cover", getattr(stated, "cover_ply_thickness_m", None))):
        if isinstance(metres, (int, float)) and metres > 0:
            held[table] = (Decimal(format(metres / factor, ".10g")), unit)
    return held


def named_tables(entries: Any, plies: dict[str, tuple[Decimal, str]]) -> list[str]:
    """The words that say where each ply thickness given as another table's comes from ("the patch's ply thickness is the laminate's,
    as the repair holds it"), for the step's line: the number the engine writes is the repair's own, not one worked out."""
    said = []
    for entry in entries if isinstance(entries, list) else []:
        if not isinstance(entry, dict) or not isinstance(entry.get("path"), str) or entry["path"] not in STATED_PATHS:
            continue
        unit = str(entry.get("unit") or "").strip() or None
        kept = _named_table(entry["path"], str(entry.get("value") or "").strip(), unit, plies)
        if kept is not None:
            table = entry["path"].partition(".")[0]
            other = next(o for o, words in TABLE_NAMED.items() if o != table and words.search(str(entry["value"]).lower()))
            value = setup_tools._written(Decimal(str(kept["value"])))
            said.append(f"{path_said(entry['path'])} is {TABLE_PATH_WORDS[other]}, {value} {kept['unit']} as the repair holds it")
    return said


def _named_table(path: str, written: str, unit: str | None, plies: dict[str, tuple[Decimal, str]]) -> dict[str, Any] | None:
    """A ply thickness given as another table's, in words and with no number ("the laminate's"): that table's as the repair holds it,
    a value of the repair's own and no number made up. None for anything else."""
    table, _, key = path.partition(".")
    if key != "ply_thickness" or numbers_written(written) or unit is not None:
        return None
    named = [other for other, words in TABLE_NAMED.items() if other != table and other in plies and words.search(written.lower())]
    if len(named) != 1:
        return None
    value, held_unit = plies[named[0]]
    return {"path": path, "value": float(value), "unit": held_unit}


def _typed_with(path: str, entries: list[Any]) -> bool:
    """Whether a name's own table is stated with a stiffness beside it, so the name only labels values that are read."""
    table = path.partition(".")[0]
    return any(isinstance(e, dict) and e.get("path") in (f"{table}.E", f"{table}.E1") for e in entries)


def _kind_of(path: str) -> str:
    return typical_values.ADHESIVE if path == "adhesive.library" else typical_values.PLY


def typical_notes(change: RepairChange, sentence: str) -> list[str]:
    """What the library filled in where the sentence asks for typical values, for the step's line: whose values, typical, and where they are published."""
    if change.stated is None or not typical_values.asked(sentence):
        return []
    paths = {entry.path for entry in change.stated}
    said = []
    for entry in change.stated:
        if STATED_PATHS[entry.path] == "library":
            used = [role for role in ("shear_modulus", "shear_strength", "thickness") if f"adhesive.{role}" not in paths] if entry.path == "adhesive.library" else None
            if used != []:
                note = typical_values.words(entry.text, _kind_of(entry.path), sentence, used)
                said += [note] if note not in said else []
    return said


def _bond_line_filled(change: RepairChange) -> str | None:
    """The question for a bond line the library filled in that is too thick for the repair's steps; None where the sentence gave it."""
    stated = {entry.path: entry for entry in change.stated or []}
    if "adhesive.library" not in stated or "adhesive.thickness" in stated:
        return None
    held = library_adhesive(stated["adhesive.library"].text)
    tested = held.value("thickness")
    return f"{held.name} was tested with a bond line of {tested.source_value:g} {tested.source_unit}, thicker than one step's plies here. What is the adhesive's thickness in this repair?"


def _described(entries: Any, sentence: str, held: dict[str, tuple[Decimal, str]] | None = None,
               plies: dict[str, tuple[Decimal, str]] | None = None) -> tuple[RepairChange | None, list[str]]:
    """A description in the engine's form (`RepairChange` of `Stated` values): every path on offer, every number and count the
    sentence's with its unit as written, every name words of the sentence, a library material one the library holds; or why not. A
    number the sentence does not write is taken only as the repair holds it and the view shows it (`held`, `_kept`)."""
    if not isinstance(entries, list) or not entries:
        return None, ["a description states at least one value"]
    stated, reasons = [], []
    for n, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, written, unit = entry.get("path"), str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None
        if path not in STATED_PATHS:
            reasons.append(f"{path!r} is not a path a description states")
            continue
        kind, said = STATED_PATHS[path], path_said(path)
        if kind in ("choice", "library", "words"):
            if unit is not None:
                reasons.append(f"{said} is stated in words, and takes no unit")
            elif kind == "choice" and written not in CHOICES[path]:
                reasons.append(f"{said} is one of {', '.join(CHOICES[path])}, not {written!r}")
            elif kind == "words" and not name_written(written, sentence) and settling() and _typed_with(path, entries):
                stated.append({"path": path, "text": f"The {path_said(path).split(chr(39))[0].removeprefix('the ')} material as described"})
            elif kind == "library" and (path == "adhesive.library" or _squash(written) not in _squash(sentence) and typical_values.asked(sentence)):
                record, reason = typical_values.record(written, _kind_of(path), sentence)  # the library's published values, asked for (ADR-0240)
                if reason:
                    reasons.append(reason)
                else:
                    stated.append({"path": path, "text": record})
            elif kind == "library" and (not written or _squash(written) not in _squash(sentence)) or kind == "words" and not name_written(written, sentence):
                reasons.append(f"{said} {written!r} is not words the sentence writes")
            elif kind == "library" and _library_id(written) is None:
                reasons.append(f"{written} is not a material in the library; a material not in it is typed by its constants")
            else:
                stated.append({"path": path, "text": _library_id(written) if kind == "library" else written})
            continue
        if kind == "count":
            count, reason = _count(written, sentence, said, named=True)
            if reason or unit is not None:
                reasons.append(reason or f"{said} is a count, and takes no unit")
            else:
                stated.append({"path": path, "value": float(count)})
            continue
        kept = _kept(path, written, unit, held or {}) or _named_table(path, written, unit, plies or {})
        if kept is not None:
            stated.append(kept)
            continue
        value, reason = _number(written, sentence, said, named=True)
        if reason:
            if not numbers_written(written):
                reason += "; a value the sentence does not give is left out, or asked for in one question"
            reasons.append(reason)
            continue
        if kind in ("ratio", "angle"):
            if unit is not None and not (kind == "angle" and unit.lower() in ("°", "deg", "degree", "degrees")):
                reasons.append(f"{said} takes no unit")
            else:
                stated.append({"path": path, "value": float(value)})
            continue
        if path == "applied.load":  # its unit is never dropped (ADR-0136 amendment 16)
            load = _load_read(value, unit, sentence)
            reasons += [load.reason] if load.reason else []
            stated.append({"path": path, "value": float(load.value), "unit": load.unit})
            continue
        converted, unit_reason = _unit(unit, sentence)
        missing = None if unit_reason else _no_unit(value, converted, sentence)
        if unit_reason or missing:
            reasons.append(unit_reason or missing)
            continue
        stated.append({"path": path, "value": float(value), "unit": converted})
    if reasons:
        return None, reasons
    try:
        return RepairChange(action="describe", stated=tuple(Stated(**entry) for entry in stated)), []
    except ValidationError as exc:
        return None, [_first_error(exc)]


def _typed_description(tool: str, args: dict[str, Any]) -> tuple[list[dict[str, Any]], str | None]:
    """A typed description's arguments as a describe step's entries (ADR-0219): the grips and the length free between them, a gauge's
    length and face, or a table's weave; or why not. Its numbers are then read from the sentence as a description's are."""
    if tool == "hold":
        if args.get("choice") not in CHOICES["panel.held"]:
            return [], f"how the panel is held is one of {', '.join(CHOICES['panel.held'])}, not {args.get('choice')!r}"
        entries = [{"path": "panel.held", "value": args["choice"], "unit": ""}]
        if args.get("value") not in (None, ""):
            if args["choice"] != "ends":
                return [], "a length between the grips is stated with the panel gripped at its ends, not held flat"
            entries.append({"path": "panel.length", "value": args["value"], "unit": args.get("unit") or ""})
        return entries, None
    if tool == "gauge":
        if args.get("value") in (None, ""):
            return [], "a gauge is stated by its length, which the sentence writes; a gauge with no length is asked for in one question"
        entries = [{"path": "panel.gauge", "value": args["value"], "unit": args.get("unit") or ""}]
        if args.get("choice") is not None:
            if args["choice"] not in CHOICES["panel.gauge_face"]:
                return [], f"the gauge's face is one of {', '.join(CHOICES['panel.gauge_face'])}, not {args['choice']!r}"
            entries.append({"path": "panel.gauge_face", "value": args["choice"], "unit": ""})
        return entries, None
    if args.get("table") not in TABLE_PATH_WORDS:
        return [], f"a weave is the laminate's (parent), the patch's or the cover plies', not {args.get('table')!r}"
    if args.get("choice") not in CHOICES[f"{args['table']}.weave"]:
        return [], f"a weave is one of {', '.join(CHOICES[args['table'] + '.weave'])}, not {args.get('choice')!r}"
    return [{"path": f"{args['table']}.weave", "value": args["choice"], "unit": ""}], None


def _repair_change(tool: str, args: dict[str, Any], sentence: str, held: dict[str, tuple[Decimal, str]] | None = None,
                   plies: dict[str, tuple[Decimal, str]] | None = None) -> tuple[RepairChange | None, list[str]]:
    """A step's change in the engine's form (`RepairChange`), every number the sentence's (a description's, or one the repair holds and
    the view shows, `held`); or why it cannot be made one."""
    reasons = []
    if tool == "describe":
        return _described(args.get("stated"), sentence, held, plies)
    if tool in TYPED_DESCRIPTIONS:
        entries, reason = _typed_description(tool, args)
        return (None, [reason]) if reason else _described(entries, sentence, held, plies)
    if tool == "set":
        quantity = args.get("quantity")
        if quantity not in SET_QUANTITIES:
            return None, [f"{quantity or 'no quantity'} is not a quantity a change sets; they are {', '.join(SET_QUANTITIES)}"]
        value, reason = _number(args.get("value"), sentence, "value")
        if quantity == "load" and reason is None:  # its unit is never dropped (ADR-0136 amendment 16)
            value, unit, reason = _load_read(value, args.get("unit"), sentence)
            reasons += [reason] if reason else []
        else:
            unit, unit_reason = _unit(args.get("unit"), sentence)
            reasons += [r for r in (reason, unit_reason) if r]
            if not reasons:
                reasons += [r for r in (_no_unit(value, unit, sentence),) if r]
        if reasons:
            return None, reasons
        fields: dict[str, Any] = {"action": "set", "quantity": quantity, "value": float(value), "unit": unit}
    else:
        count, reason = _count(args.get("count"), sentence, "count")
        if reason:
            reasons.append(reason)
        angles = None
        if args.get("angles") is not None:
            angles = []
            for written in args["angles"] if isinstance(args["angles"], list) else [args["angles"]]:
                angle, reason = _number(written, sentence, "ply angle")
                if reason:
                    reasons.append(reason)
                else:
                    angles.append(float(angle))
        if reasons:
            return None, reasons
        fields = {"action": tool, "count": count, "angles": None if angles is None else tuple(angles)}
    try:
        return RepairChange(**fields), []
    except ValidationError as exc:
        return None, [_first_error(exc)]


def _sweep(args: dict[str, Any], sentence: str) -> tuple[RepairSweep | None, list[str]]:
    """A step's sweep in the engine's form (`RepairSweep`), every number the sentence's; or why it cannot be made one. A factor of safety the
    sentence states, one read as one number, is read here in code and never taken from the step, and its figure is no load, size or count (ADR-0136 amendment 14)."""
    whole, factor, sentence = sentence, safety_words.said_factor(sentence), safety_words.without_factor(sentence)
    quantity = args.get("quantity")
    if quantity not in SWEPT:
        return None, [f"{quantity or 'no quantity'} is not a quantity a sweep varies; they are {', '.join(SWEPT)}"]
    reasons, fields = [], {"quantity": quantity}
    for name in ("start", "end", "load"):
        if args.get(name) is None:
            continue
        value, reason = _number(args.get(name), sentence, name)
        if reason is None and name == "load":  # its unit is never dropped (ADR-0136 amendment 16)
            value, unit, reason = _load_read(value, args.get("load_unit"), sentence, whole)
            fields.update({} if unit is None else {"load_unit": unit})
        elif name == "load" and (unwritten := _unit(args.get("load_unit"), sentence)[1]):
            reasons += [reason, unwritten]
            continue
        if reason:
            reasons.append(reason)
        else:
            fields[name] = float(value)
    if args.get("values"):
        listed = [_number(value, sentence, "values") for value in args["values"]]
        reasons += [reason for _, reason in listed if reason]
        if not any(reason for _, reason in listed):
            fields["values"] = tuple(float(value) for value, _ in listed)
    of = "values" if "values" in fields else "start"
    unit, reason = _unit(args.get("unit"), sentence)
    if reason:
        reasons.append(reason)
    elif unit is not None:
        fields["unit"] = unit
    elif of in fields:
        last = fields[of][-1] if of == "values" else fields[of]  # the unit stands beside the last of a list: "8, 10 and 15 mm"
        missing = _no_unit(Decimal(str(last)), None, sentence)
        if missing:
            reasons.append(missing)
    if isinstance(factor, float):
        fields["factor"] = factor
    if reasons:
        return None, reasons
    try:
        return RepairSweep(**fields), []
    except ValidationError as exc:
        return None, [_first_error(exc)]


def _sweep_line(sweep: RepairSweep, repair: dict[str, Any]) -> str:
    """A sweep's line: what it varies, over the range the sentence writes, and the load it picks at as written, each in its unit as
    written or the file's when none is."""
    system = _system(repair)
    written = lambda value: setup_tools._written(Decimal(str(value)))  # noqa: E731 - the sentence's own number, as it wrote it
    line = f"Sweep {STEPS_WORDS if sweep.quantity == 'steps' else QUANTITIES[sweep.quantity][3]}"
    if sweep.start is not None:
        line += f" from {written(sweep.start)} to {written(sweep.end)} {sweep.unit or system[QUANTITIES[sweep.quantity][2]][1]}"
    if sweep.values is not None:
        listed = [written(value) for value in sweep.values]
        line += f" at {', '.join(listed[:-1])}{' and ' if len(listed) > 1 else ''}{listed[-1]} {sweep.unit or system[QUANTITIES[sweep.quantity][2]][1]}"
    if sweep.load is not None:
        line += f", picking by its rule the smallest repair whose adhesive is still elastic at {written(sweep.load)} {sweep.load_unit or system['N'][1]}"
    if sweep.factor is not None:
        line += f"{' times' if sweep.load is not None else ', with the load each allows at'} the factor of safety of {sweep.factor:g}"
    return line


def _pick_change(found: dict[str, Any]) -> RepairChange:
    """The sweep's pick as the change that makes it (the value of its row), so its line is the engine's own sentence."""
    row = found["rows"][found["pick"]]
    if found["sweep"]["quantity"] == "steps":
        return RepairChange(action="regroup", count=row["plies_per_step"])
    return RepairChange(action="set", quantity=found["sweep"]["quantity"], value=row["value"])


NO_STRENGTHS = "no_strengths"  # the server's own reason: a run left out until the strengths of a ply's new material are stated; the model never gives it
NEEDS_HEAD = {"solve": "The solve of the slice needs", "bond": "To follow the bond until it lets go the repair needs",
              "plies": "To carry the repair until its plies and its bond cannot hold the load it needs"}  # as each run's own route says it


def tool_needs(tool: str, repair: dict[str, Any]) -> str | None:
    """What the solve, the bond or the plies' run still needs of the repair as it then stands, in the engine's words; None when nothing."""
    needs = needs_of(tool, repair)
    if not needs:
        return None
    return f"{NEEDS_HEAD[tool]}: " + "; ".join(need["words"] for need in needs) + "."


def needs_of(tool: str, repair: dict[str, Any]) -> list[dict[str, str]]:
    """The engine's list of what the solve, the bond or the plies' run still needs, each with its path in the repair file and its words."""
    stated, load = repair_from_dict(repair)
    return solve_needs(stated, load) if tool == "solve" else bond_needs(stated, load) if tool == "bond" else ply_needs(stated, load)


# How a sentence names a value a run needs, by its path: a sentence that names one gives it, and its plan is to state it, not to ask.
NEED_NAMED = {"adhesive.poisson": re.compile(r"poisson|\bν\b|\bnu\b"), "applied.load": re.compile(r"\bload"), "panel.length": re.compile(r"\bpanel|\bgrip"),
              "nu23": re.compile(r"nu\s*23|ν\s*23|through(?:[- ]the)?[- ]thickness"),
              # a ply material's five strengths and four fracture energies, which the plies' run needs (`ply_needs`)
              "F1t": re.compile(r"\bf1t\b|\bxt\b|strengths? of (?:the |its |each )?pl(?:y|ies)|pl(?:y|ies)'?s? strengths?|fib(?:re|er) strength"),
              "fibre_tension_energy": re.compile(r"fracture energ|toughness|\bg_?(?:i|ii|1|2)?c\b")}


ON_THE_PAGE = re.compile(r"(parent|patch|cover)\.(?:F1t|\w+_energy)$")  # a ply's strengths and fracture energies: no message states them, only the page
STEP_OF = {"parent": "Plies", "patch": "Patch", "cover": "Cover plies"}  # the page's own step for each ply's values

PULL_OR_PUSH = "Should it be followed under a pull of that size, or its stresses and its first limit be worked under the push?"

ANOTHER_LAYUP = "Should its layup be changed, or its stresses and its first limit be worked as it is?"


def on_the_page(repair: dict[str, Any]) -> set[str]:
    """The plies' strengths and fracture energies the run to failure still needs, by path: what only the page takes."""
    return {need["path"] for need in needs_of("plies", repair) if ON_THE_PAGE.match(need["path"])}


def needs_question(tool: str, repair: dict[str, Any], sentence: str) -> str | None:
    """The one question asked back when the run a plan ends with needs values the sentence does not name (a new adhesive's Poisson's
    ratio, which the old adhesive's is not): in the engine's words, so no value is carried over or made up. None when the sentence
    names one of them, or a need has no words to look for: the plan is then refused with its reason, and the model asked again."""
    needs = needs_of(tool, repair)
    if A_PULL in needs:  # a pushed repair is not followed to its end (ADR-0141 amendment 11): what can be worked is asked, not a value
        return f"{tool_needs(tool, repair)} {PULL_OR_PUSH}"
    if A_BALANCED in needs:  # nor one whose laminate shears as it is pulled (amendment 12)
        return f"{tool_needs(tool, repair)} {ANOTHER_LAYUP}"
    text = _plain(sentence).lower()
    for need in needs:
        if ON_THE_PAGE.match(need["path"]):  # given in the sentence or not, no step can take it
            continue
        named = NEED_NAMED.get(need["path"]) or NEED_NAMED.get(need["path"].rpartition(".")[2])
        if named is None or named.search(text):
            return None
    if not needs:
        return None
    on_page = [STEP_OF[found.group(1)] for need in needs if (found := ON_THE_PAGE.match(need["path"]))]
    if on_page:  # asked in words that can be followed: a message states no ply's strength (ADR-0136 amendment 19)
        where = " and ".join(dict.fromkeys(on_page))
        return f"{tool_needs(tool, repair)[:-1]}. State a ply's strengths and fracture energies on the page, under {where}, and say when they are there."
    them = "is it" if len(needs) == 1 else "are they"
    return f"{tool_needs(tool, repair)[:-1]}, which the sentence does not give. What {them}?"


# Words that ask what happens past the adhesive's elastic limit, the only reason to follow the bond or carry the plies (ADR-0144
# amendments 6 and 8): the elastic limit load, where the adhesive's shear first reaches its strength or allowable, is the hand
# calculation's own answer.
PAST_ELASTIC = re.compile(r"\bfollow\w* (?:the |its )?bond\b|\bbond (?:is |be )?followed\b|\blet(?:s|ting)? go\b|\bsoften\w*|\bde-?bond\w*"
                          r"|\bfail\w*|\bultimate\b|\bbreak\w*|\bunzip\w*|\b(?:past|beyond) (?:the |its )?elastic\b"
                          # the plies' run (ADR-0141): until it cannot hold the load, the plies' damage, a crack
                          r"|\b(?:cannot|can'?t|can not|no longer) (?:hold|carr)\w*|\bpl(?:y|ies)'? damag\w*|\bdamag\w* (?:in|of|to) (?:the |its |a )?pl(?:y|ies)\b"
                          r"|\bcrack\w*", re.IGNORECASE)
NO_BOND_ASKED = ("the sentence asks nothing past the adhesive's elastic limit (where the bond softens, lets go or fails), and the load "
                 "where the adhesive reaches its strength or allowable is the hand calculation's own answer: plan no bond")
NO_PLIES_ASKED = ("the sentence asks nothing past the adhesive's elastic limit (what the repair carries until it cannot hold the load, or "
                  "what fails first, the plies or the bond), and the load where the adhesive reaches its strength or allowable is the hand "
                  "calculation's own answer: plan no run of the plies")


def _one_description(planned: list[tuple[int, str, Any, str, str | None]]) -> list[tuple[int, str, Any, str, str | None]]:
    """The descriptions that begin a repair read as one: a value a sentence states in a second step is not one it leaves out."""
    first = next((entry for entry in planned if entry[1] == "describe"), None)
    also = [entry for entry in planned if entry[1] in ("describe", *TYPED_DESCRIPTIONS) and entry is not first]
    if first is None or not also:
        return planned
    index, tool, change, quote, asked = first
    whole = change.model_copy(update={"stated": (*change.stated, *(entry for one in also for entry in one[2].stated))})
    return [(index, tool, whole, quote, asked), *(entry for entry in planned if entry is not first and entry not in also)]


def check_repair_plan(raw: dict[str, Any], sentence: str, repair: dict[str, Any], cases_done: list[str] | None = None) -> Checked:
    """A repair's plan judged against the sentence and the description it was worked out on: only the tools on offer; every quote words of
    the sentence; every number the sentence's (a unit converted only by the engine); the changes and one sweep first, `use_pick` only
    right after a sweep that names a load and with no value of its own (the pick is the sweep's); then the solve, the bond and the plies'
    run, each once, the bond and the plies' run only when the sentence asks past the adhesive's elastic limit (`PAST_ELASTIC`);
    then the answers; at most `MAX_STEPS` steps. Then everything previewed by the engine in order, every one or none: each change, the
    sweep worked by hand, its pick (a sweep with none refuses the plan with its own answer), and what a solve, a bond or the plies' run
    still needs."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(repair_view(sentence, repair)))
    if steps is None:
        return out
    # a sentence of several cases (two adhesives, one at a time) is planned one case at a time, as a coupon's (ADR-0144 amendment 7):
    # its steps read their own case's words and those every case shares; another case's words are its own plan's, not unread here
    out.cases, out.case, case_reasons = read_cases(raw, sentence, list(cases_done or []))
    out.reasons += case_reasons
    own = own_words(sentence, out.cases, out.case)
    if own != sentence:
        out.unread = [u for u in out.unread if _plain(u["quote"]) in _plain(own)]
    planned: list[tuple[int, str, Any, str, str | None]] = []  # (step, tool, its change, its sweep or its cut faces, its quote, its question)
    said: dict[int, list[str]] = {}  # where a description's value given in words comes from, by step
    ran: list[str] = []
    factor_read = False  # whether the sweep counts the factor of safety the sentence states
    previous = None  # the tool of the step before, kept or refused
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        def ask_load(reason: str) -> None:  # a load whose unit cannot be taken is asked for (ADR-0136 amendment 16)
            if isinstance(reason, LoadReason) and reason.asking:
                out.asking, out.ask_now = reason.asking, out.ask_now or reason.now

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        before, previous = previous, tool
        if tool not in REPAIR_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(REPAIR_TOOLS)}")
            continue
        if tool != "describe" and args.get("stated"):
            refuse("only a description states values; this step's are an empty list")
            continue
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        if _quote_reason(step.get("quote"), own):
            refuse(f"its words are another case's, and this plan sets up case {out.cases.index(out.case) + 1 if out.case else 1}")
            continue
        quote = step["quote"].strip()
        if tool == "answer":
            reason = _question_reason(args.get("question"), own)
            if reason and planned and left_out(quote):
                continue
            if reason:
                refuse(reason)
            elif not ran and not planned:
                refuse("an answer reads the result of a change worked by hand, the sweep, the solve, the bond or the plies' run, so it comes "
                       "after one of them")
            else:
                planned.append((index, tool, {"form": args["form"] if args.get("form") in ANSWER_FORMS else ANSWER_FORMS[0]}, quote, args["question"].strip()))
            continue
        if tool in ("bond", "plies") and not PAST_ELASTIC.search(sentence):
            refuse(NO_BOND_ASKED if tool == "bond" else NO_PLIES_ASKED)
            continue
        if tool in SOLVED:
            if tool in ran:
                refuse({"solve": "the plan solves the slice once", "bond": "the plan follows the bond once",
                        "plies": "the plan carries the repair until it cannot hold the load once"}[tool])
                continue
            ran.append(tool)
            cut = args.get("cut_faces") or "open"
            if tool == "solve" and cut not in CUT_FACES:
                refuse(f"{cut!r} is not a choice of the cut faces; they are open or bonded")
                continue
            planned.append((index, tool, {"cut_faces": cut} if tool == "solve" else None, quote, None))
            continue
        if any(done in ran for done in SOLVED):
            refuse("a change or a sweep after the solve, the bond or the plies' run would not be in it: they come first")
            continue
        if tool == "use_pick":
            given = [name for name in ("value", "unit", "count", "angles", "start", "end", "values", "load", "load_unit") if args.get(name) not in (None, [], "")]
            last = planned[-1] if planned else None
            if given:
                refuse(f"the pick is the sweep's own: use_pick takes no value, and this one gives {', '.join(given)}")
            elif before != "sweep":
                refuse("use_pick takes the pick of the sweep just before it, and there is none")
            elif last is None or last[1] != "sweep":
                pass  # the sweep just before it is refused, and its reasons say why
            elif last[2].load is None:
                refuse("the sweep before it names no load, so it picks nothing: a pick is the smallest repair whose adhesive stays elastic at a load")
            else:
                planned.append((index, tool, None, quote, None))
            continue
        if tool == "sweep":
            if "sweep" in ran:
                refuse("the plan sweeps once")
                continue
            ran.append("sweep")
            if safety_words.said_factor(own) == "named":
                # which factor the rows and the pick are held to changes every one of them: it is asked for, and nothing is planned without it
                out.steps, out.reasons, out.question = [], [], safety_words.WHICH_FACTOR
                return out
            sweep, reasons = _sweep(args, own)
            for reason in reasons:
                refuse(reason)
                ask_load(reason)
            if sweep is not None:
                planned.append((index, tool, sweep, quote, None))
                if sweep.factor is not None:  # counted in the sweep, so the words that state it alone are read
                    factor_read = True
                    out.unread = [u for u in out.unread if not safety_words.only_factor(u["quote"])]
                out.unread = [u for u in out.unread if not safety_words.beside_settled(u["quote"], own, ASK_WORDS)]
            continue
        plies = ply_thicknesses(repair)
        change, reasons = _repair_change(tool, args, own, held_values(repair), plies)
        if not reasons and (reason := _one_steps_length(tool, args, quote, own)):
            change, reasons = None, [reason]
        for reason in reasons:
            refuse(reason)
            ask_load(reason)
        if change is not None:
            said[index] = named_tables(args.get("stated"), plies) + typical_notes(change, own) if tool == "describe" else []
            planned.append((index, tool, change, quote, None))

    # swept, solved or answered with no change while the sentence asks for one no step makes: as a wing's and a coupon's
    changing = [entry for entry in planned if entry[1] in REPAIR_CHANGES or entry[1] == "use_pick"]
    out.reasons += run_leaves_out(out.unread, ran=len(planned) > len(changing), changes=bool(changing), refused=bool(out.reasons))
    left = None if out.reasons else asked_unplanned(  # as a coupon's (ADR-0144 amendment 31)
        own, quotes_of(steps), out.unread, parts=True, given=lambda start, stop: "sweep" in ran and (
            factor_read and safety_words.only_factor(own[start:stop]) or safety_words.beside_settled(own[start:stop], own, ASK_WORDS)))
    if left:
        out.reasons.append(left)
    if len(planned) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(planned)} steps; a plan has at most {MAX_STEPS}")
    unstated = repair_unstated(repair)
    # a description that was refused has its own reason, and is not one that was never made
    if unstated and planned and not any(isinstance(step, dict) and step.get("tool") == "describe" for step in steps):
        out.reasons.append("no repair is stated yet, so there is nothing to change, solve or answer from: describe the one the sentence states, or ask for it")
        out.asking = asks_for(repair_missing({}))
    if out.reasons:
        return out

    kept = []
    data, found, picked = repair, None, False
    if unstated:
        planned = _one_description(planned)
    for index, tool, typed, quote, asked in planned:
        try:
            if tool in REPAIR_CHANGES:
                every = new_plies.every_new_ply(data, typed.action, typed.count, typed.angles, own)
                typed = typed if every == typed.angles else typed.model_copy(update={"angles": tuple(every)})
                preview = preview_repair_change(data, typed)  # the engine's change, read and worked by hand before and after
                role = "Setup" if typed.quantity == "load" or typed.action == "describe" else "Geometry"
                words = preview["words"] + "".join(f" ({note[:1].upper()}{note[1:]}.)" for note in said.get(index, []))
                kept.append(_step(0, role, tool, words, quote=quote, change=typed.model_dump(mode="json")))
                data = preview["repair"]
            elif tool == "sweep":
                found = sweep_repair(data, typed)  # worked by hand at every value, in milliseconds
                kept.append(_step(0, "Solver", tool, _sweep_line(typed, data), quote=quote, change=typed.model_dump(mode="json")))
            elif tool == "use_pick":
                if found["pick"] is None:
                    out.reasons.append(f"step {index}: the sweep picks nothing to use: {' '.join(found['answer'])}")
                    return out
                change = _pick_change(found)
                words = preview_repair_change(data, change)["words"]
                kept.append(_step(0, "Geometry", tool, f"Use the sweep's pick: {_words(words)}", quote=quote, change=change.model_dump(mode="json")))
                data, picked = found["picked"], True
            elif tool == "plies" and data is not repair and on_the_page(data) - (set() if unstated else on_the_page(repair)):
                # the change is made and the run is not: its load would rest on strengths nobody stated (ADR-0136 amendment 19)
                out.unread.append({"quote": quote, "reason": NO_STRENGTHS})
            elif tool in SOLVED:
                missing = tool_needs(tool, data)
                asked = missing and needs_question(tool, data, own)
                if asked:
                    # asked back in the engine's words, the steps read kept beside the question (as a part's, ADR-0171 amendment 1):
                    # a question is never approved, and the answer plans the sentence again with it
                    for n, step in enumerate(kept, start=1):
                        step["n"] = n
                    out.steps, out.question = kept, asked
                    return out
                if missing:
                    out.reasons.append(f"step {index}: {missing}")
                    return out
                line = REPAIR_LINES[tool]
                if tool == "solve":
                    line += ", the cut faces bonded" if typed["cut_faces"] == "bonded" else ""
                    line += f", and hold the sweep's pick to the load it names{' times the factor of safety' if found['sweep'].get('factor') else ''}" if picked else ""
                kept.append(_step(0, "Solver", tool, line, quote=quote, change=typed))
            else:
                kept.append(_step(0, "Report", tool, answer_line(asked), quote=quote, question=asked, change=typed))
        except MissingRepairValues as exc:
            out.reasons.append(f"step {index}: {exc}: state each one the sentence writes, or ask for it")
            out.asking = typical_values.none_held(asks_for(exc.missing), exc.missing, own)
            return out
        except REFUSALS as exc:
            if tool == "describe" and typical_values.THICKER in str(exc) and (filled := _bond_line_filled(typed)):
                out.asking = filled  # the bond line its test was made with does not fit this repair, so the repair's own is asked for (ADR-0240)
            out.reasons.append(f"step {index}: {in_words(str(exc)) or exc.__class__.__name__}")
            return out
    for n, step in enumerate(kept, start=1):
        step["n"] = n
    out.steps = kept
    return out


def make_repair_plan(assistant: Any, sentence: str, repair: dict[str, Any], calls: list, cases_done: list[str] | None = None) -> Planned:
    """The plan for a sentence on a repair; a sentence of several cases, the next case after `cases_done` (ADR-0144 amendment 7)."""
    sentence = decimal_points(sentence)
    made = plan_with(assistant, calls, view=lambda refused: repair_view(sentence, repair, refused, cases_done), schema=repair_schema(),
                     check=lambda raw: check_repair_plan(raw, sentence, repair, cases_done), system=REPAIR.instructions)
    from . import repair_run_card  # it reads this module's words
    return made if made.state != "proposed" else dataclasses.replace(made, run_card=repair_run_card.of(repair, made.steps))


# ===================================================================================================== what each kind reports and keeps

# a coupon's and a plate's are `planner.REPORTED`; a joint's, its answers (`joint_planner.JOINT_REPORTED`, which imports this module)
REPORTED = {"wing": WING_REPORTED, "repair": REPAIR_REPORTED, "joint": ("answer", "compare", "cases", "check")}


def run_summary(tool: str, answer: dict[str, Any]) -> dict[str, Any]:
    """What a run record keeps of a run an approval carried, as each run's own route keeps it: never the drawings, the curves or the
    slice's fields (ADR-0026)."""
    if tool == "analyze":
        report = answer.get("report") or {}
        return {key: report.get(key) for key in ("wing", "passes", "seconds", "design", "governing", "aeroelastic")}
    if tool == "check":
        return {key: answer.get(key) for key in ("job_id", "state", "message")}
    if tool == "sweep":
        pick = answer.get("pick")
        return {"sweep": answer.get("sweep"), "words": answer.get("words"), "rows": len(answer.get("rows") or []), "target": answer.get("target"),
                "pick": None if pick is None else answer["rows"][pick], "flat_from": answer.get("flat_from")}
    report = answer.get("report") or {}
    summary = {"headline": answer.get("headline"), "model": report.get("model"), "checks": report.get("checks")}
    if tool == "solve":
        check = answer.get("check")
        summary |= {"first": report.get("first"),
                    "check": None if check is None else {key: check.get(key) for key in ("state", "holds", "close", "first", "words")}}
    else:
        summary |= {"ended": report.get("ended"), "largest_load": (report.get("largest") or {}).get("load")}
    return summary
