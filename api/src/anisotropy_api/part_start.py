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
- A length written as a fraction ("1/4 in", "1-1/2 in") is that fraction of its unit, worked out exactly here; a hole "on the
  centreline" or "at mid-length" is placed by code at the middle of the width or of the length (`middle`), only where its quote
  says so (ADR-0206 amendment 29).
- A size the statement fixes by a relation of values it writes ("a length 40 times its thickness", the thickness its plies' count
  times each ply's), never by a number of its own (ADR-0207 amendment 1): the model names each value under `derived`, in order, by
  its relation and the quotes of its inputs, and gives the size as "@name". `derived.derive` works each one out; the step's line shows
  the working, and every input's quote is placed. A value worked out that no size takes is refused, and so is one where the words
  leave open which size it is (the model asks the engineer).

- A part the library holds a design of (ADR-0215): where `design_find` finds designs close to the statement, the model is shown
  them (what each is and its named sizes) and one more step, `use_design`: the design's id and, for each named size the statement
  gives, its value as written with its quote. Code fills the design's description (`anisotropy.drawn-part.v2`) with those sizes, the
  rest as the design has them, and the same drawing holds the plan to a part that can be drawn. A size the statement gave is the
  engineer's (`said`, with its quote); a size left as the design has it is the agent's proposal, and the plan says so. A number a
  size's quote writes and no size takes is a reason to refuse: a written size is never dropped. Where no design is close the model is
  shown exactly what it was shown before designs: the same tools, the same answer's shape, the same words.

The plan is kept as a plan of kind `draft` with no project (it is a first draft of a part from words, counted with the day's planned
requests, ADR-0144), by the planner `part-start` (api/specialists/planners/part-start/).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from decimal import Decimal, localcontext
from typing import Any

from anisotropy_engine.shape_standing import drawn_standing

from . import part_clicks, specialists, tool_list
from .derived import INPUTS as RELATIONS
from .derived import KNOWN, Derived, NotDerived, _same, derive, inputs_of
from .planner import (RESULT_ASKED_BACK, Checked, Planned, _decimal, _nullable, _quote_reason, _unread, asked_back_reason, no_step_reason, decimal_points, plan_with,
                      said_back)
from .planner_kinds import _count, _number, _step
from .proposals import UNREAD_REASONS, _plain, numbers_written, unit_named

DRAWN_PART = "anisotropy.drawn-part.v1"  # `anisotropy_fea.drawn_part.SCHEMA`; the fea package reads and judges the description
SPECIALIST = specialists.load("part-start")
DESIGN_TOOL = "use_design"  # shown only with designs the library found close to the statement (ADR-0215)
OFFERED = SPECIALIST.tools_offered("part")
RESIZE_TOOL = "change_size"  # shown only for a part that has named sizes (a library design, ADR-0215, or rebuilt from its file, ADR-0226), alone
TOOLS = tuple(name for name in OFFERED if name not in (DESIGN_TOOL, RESIZE_TOOL))  # what every statement is shown: the shape stated by its own sizes
WITH_DESIGNS = (*TOOLS, DESIGN_TOOL)  # what a statement the library holds designs close to is shown
TOOL_WORDS: dict[str, str] = {name: words for name, (words, _) in tool_list.step_words("start", OFFERED, "part").items()}
DRAWN_DESIGN = "anisotropy.drawn-part.v2"  # `anisotropy_fea.part_recipe.SCHEMA`: a library design's description
MOST_DESIGNS = 3  # the designs shown with one statement
DESIGNS_RULE = ("These are designs of our library that may be the part the statement describes. When one is, state the part with "
                "use_design alone, giving only the sizes the statement writes; this comes before the rule on shapes that are not "
                "offered: a wing rib, a bracket or a section that one of these designs is, is offered through use_design. When none "
                "of them is the part, state the shape with the other tools as if no design were shown. A design brings every feature it "
                "has, asked for or not (its holes, its outline, its flanges): a plain panel, plate or strip with only the holes the "
                "statement gives is stated with panel and hole, never as a design that has more. Never give a size the "
                "statement does not write: the design's own value stays and is shown to the engineer as a proposal. A size the "
                "statement gives that the design has no name for is listed under unread, never fitted to another size. A NACA "
                "four-digit airfoil the statement names by its digits gives three sizes of a design whose airfoil has them, each in "
                "percent of the chord: its camber, where its camber is largest and its thickness (NACA 2412: 2, 40 and 12), each "
                "quoting the digits.")
ARGS = ("length", "length_unit", "width", "width_unit", "diameter", "diameter_unit", "centred", "across", "across_unit", "along", "along_unit")
MOST_HOLES = 64  # `anisotropy_fea.drawn_part.MOST_HOLES`
MOST_DERIVED = 8  # the values worked out for one statement's shape (ADR-0207 amendment 1)
# A length as written, in millimetres, exactly: the only arithmetic done on a size here.
LENGTH_MM: dict[str, Decimal] = {"mm": Decimal(1), "cm": Decimal(10), "m": Decimal(1000), "in": Decimal("25.4")}
UNITS_WORDS = "mm, cm, m or in"
# A length written as a fraction of its unit, as imperial sizes are: "1/4", "3/8", "1 1/2", "1-1/2" (the whole number, then the part)
FRACTION = re.compile(r"^\s*(?:(\d+)(?:\s+|\s*-\s*))?(\d+)\s*/\s*(\d+)\s*$")
FRACTION_DIGITS = 12  # significant digits a fraction's value keeps (one that does not end, 1/3)
MIDDLE = "middle"  # a hole's place across or along given as the middle of the width or the length
MIDDLE_SAID = re.compile(r"\b(?:centre|center|centred|centered|centreline|centerline|central|middle|mid|midway|halfway)", re.IGNORECASE)

# What draws a description and says why it cannot be drawn: the route's, which asks the fea package; None where nothing can draw here.
Drawer = Callable[[dict[str, Any]], str | None]


def library_for(statement: str, *, engine: Any = None, actor: str = "", user_email: str | None = None) -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]]]:
    """What the library holds for a statement (ADR-0215): what `design_find.find_designs` answers for its words among the designs the
    requester may see (ADR-0214), at most `MOST_DESIGNS`, and each one's description by its id. The route's and the bank's one reader."""
    from . import design_find, design_library
    found = design_find.find_designs(words=statement[:design_find.MOST_WORDS], engine=engine, actor=actor, user_email=user_email, limit=MOST_DESIGNS)
    recipes: dict[str, dict[str, Any]] = {}
    for entry in found:
        held = design_library.design(entry["design"], engine=engine, actor=actor, user_email=user_email)
        if held is not None and isinstance(held.get("recipe"), dict):
            recipes[entry["design"]] = held["recipe"]
    return [entry for entry in found if entry["design"] in recipes], recipes


def shown_designs(found: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The designs a statement is shown, from what `design_find.find_designs` or `design_library.design` answers: each by its id, its
    name, what it is, and its named sizes with what each is, its value and its unit. At most `MOST_DESIGNS`."""
    return [{"design": d.get("design", d.get("id")), "name": d["name"], "is": d["words"],
             "sizes": [{"name": size["name"], "is": size["role"], "value": size["value"], "unit": size["unit"]} for size in d["sizes"]]}
            for d in (found or [])[:MOST_DESIGNS]]


def start_view(statement: str, refused: dict[str, Any] | None = None, designs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """What the model is shown: the statement and the tools. With `refused`, the steps it gave before and why they were refused. With
    `designs` (`shown_designs`), the library's designs close to the statement, the step that uses one, and the rule for it."""
    view: dict[str, Any] = {
        "statement": statement,
        "tools": {name: TOOL_WORDS[name] for name in (WITH_DESIGNS if designs else TOOLS)},
        "after": "Once the shape is drawn, the whole statement goes in the engineer's own words to the agents that set the part up: "
                 "its material, plies, supports, loads, cases, runs and answers are theirs.",
    }
    if designs:
        view["designs"] = designs
        view["designs_rule"] = DESIGNS_RULE
    if refused is not None:
        view["refused"] = {"steps": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def start_schema(designs: bool = False) -> dict[str, Any]:
    """The model's answer (structured outputs): the steps, each a tool with every argument (null where it takes none) and its quote;
    a question asked back; the words not read. With `designs`, a step may also be `use_design`, with the design's id and its sizes."""
    text, nullable_text = {"type": "string"}, _nullable({"type": "string"})
    properties = {name: _nullable({"type": "boolean"}) if name == "centred" else nullable_text for name in ARGS}
    if designs:
        size = {"type": "object", "properties": {"name": text, "value": text, "unit": nullable_text, "quote": text},
                "required": ["name", "value", "unit", "quote"], "additionalProperties": False}
        properties = {**properties, "design": nullable_text, "sizes": _nullable({"type": "array", "items": size})}
    args = {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": list(WITH_DESIGNS if designs else TOOLS)}, "args": args, "quote": text},
            "required": ["tool", "args", "quote"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    # a value the statement fixes by a relation of values it writes: what it is, the relation and the quotes of its inputs in the
    # relation's order; the server works it out and a size takes it as "@name" (ADR-0207 amendment 1)
    derived = {"type": "object", "properties": {"name": nullable_text, "relation": {"type": "string", "enum": list(RELATIONS)},
                                                "inputs": {"type": "array", "items": text}},
               "required": ["name", "relation", "inputs"], "additionalProperties": False}
    return {"type": "object", "properties": {"derived": {"type": "array", "items": derived}, "steps": {"type": "array", "items": step},
                                             "question": nullable_text, "unread": {"type": "array", "items": unread}},
            "required": ["derived", "steps", "question", "unread"], "additionalProperties": False}


def _worked(raw: Any, statement: str) -> tuple[dict[str, Derived], dict[str, tuple[str, ...]], str | None]:
    """The values the statement fixes by a relation (ADR-0207 amendment 1), each worked out by `derived.derive` in the order given, a
    later one taking an earlier by "@name"; and for each, the names of the earlier values it takes. Or why they cannot stand: an input
    named wrong is the model's to fix; words that leave a value open are the engineer's to say, so the model is told to ask."""
    known: dict[str, Derived] = {}
    takes: dict[str, tuple[str, ...]] = {}
    if raw is None:
        return known, takes, None
    if not isinstance(raw, list) or not all(isinstance(entry, dict) for entry in raw):
        return known, takes, "derived lists the values worked out, each a name, a relation and its inputs"
    if len(raw) > MOST_DERIVED:
        return known, takes, f"{len(raw)} values are worked out; at most {MOST_DERIVED} are"
    for n, entry in enumerate(raw, start=1):
        relation = entry.get("relation")
        try:
            worked = derive(relation, inputs_of(relation, entry.get("inputs")), statement, name=entry.get("name"), known=known,
                            quoted=lambda quote, text: _quote_reason(quote, text) is None)
        except NotDerived as refused:
            return known, takes, (f"value {n} under derived: {refused.why}" +
                                  (": state nothing and ask the engineer" if refused.ask else ""))
        if any(_same(worked.name, name) for name in known):
            return known, takes, f"value {n} under derived is named {worked.name}, as an earlier one is: name each value once"
        earlier = [str(i).strip()[len(KNOWN):].strip() for i in entry.get("inputs") or [] if isinstance(i, str) and i.strip().startswith(KNOWN)]
        takes[worked.name] = tuple(next(name for name in known if _same(name, key)) for key in earlier)
        known[worked.name] = worked
    return known, takes, None


def _needed(used: list[str], takes: dict[str, tuple[str, ...]]) -> set[str]:
    """The values the sizes take, and every earlier value each was worked out from."""
    wanted: set[str] = set()
    todo = list(used)
    while todo:
        name = todo.pop()
        if name not in wanted:
            wanted.add(name)
            todo += takes.get(name, ())
    return wanted


def _working(used: list[str], takes: dict[str, tuple[str, ...]], known: dict[str, Derived]) -> list[str]:
    """The lines a step shows for the values its sizes take: each, and every earlier value it was worked out from, in the order they
    were worked out."""
    wanted = _needed(used, takes)
    return [known[name].line for name in known if name in wanted]


def _unit_written(unit: str, quote: str) -> bool:
    """The unit stands in the step's quote as a word of its own: the "in" of "12 in by 3 in", never the "in" inside "pin"."""
    return re.search(rf"(?<![a-z]){re.escape(_plain(unit))}(?![a-z])", _plain(quote)) is not None


def _length(value: Any, unit: Any, statement: str, what: str, quote: str,
            known: dict[str, Derived] | None = None) -> tuple[Decimal | None, str | None, str | None]:
    """A length as the statement writes it, in millimetres: the value, its unit's name, or why it is none. The unit is one the
    step's quote writes: a size is never given a unit from elsewhere in the statement. A value worked out under derived ("@name",
    `known`) takes the unit of its working, as it is shown."""
    if isinstance(value, str) and value.strip().startswith(KNOWN):
        key = value.strip()[len(KNOWN):].strip()
        line = next((worked for name, worked in (known or {}).items() if _same(name, key)), None)
        if line is None:
            return None, None, f"its {what} {value.strip()} names no value worked out under derived"
        if isinstance(unit, str) and unit.strip() and unit_named(unit) != line.unit:
            return None, None, f"its {what} {value.strip()} is worked out in {line.unit}: give its unit as null"
        if line.unit not in LENGTH_MM:
            return None, None, f"its {what} {value.strip()} is worked out in {line.unit}, which is no unit of length ({UNITS_WORDS})"
        if line.value <= 0:
            return None, None, f"its {what} {value.strip()} is not a size"
        made = _Stated(Decimal(line.text) * LENGTH_MM[line.unit], f"{line.text} {line.unit}")
        made.worked = line.name
        return made, line.unit, None
    fraction = _fraction(value, statement, what)
    number, reason = fraction if fraction is not None else _number(value, statement, what)
    if reason:
        return None, None, reason
    named = unit_named(str(unit)) if isinstance(unit, str) and unit.strip() else None
    if named not in LENGTH_MM:
        return None, None, f"its {what} has no unit of length written beside it ({UNITS_WORDS})"
    if not _unit_written(str(unit), quote):
        return None, None, f"the unit {unit!r} of its {what} is not written in its quote"
    if number <= 0:
        return None, None, f"its {what} {value!r} is not a size"
    with localcontext() as ctx:
        ctx.prec = 34
        mm = number * LENGTH_MM[named]
    return _Stated(_kept(mm) if fraction is not None else mm, f"{str(value).strip()} {named}"), named, None


def _fraction(value: Any, statement: str, what: str) -> tuple[Decimal | None, str | None] | None:
    """A length written as a fraction of its unit ("1/4", "1-1/2"): its value, worked out here at 34 digits, or why it is none; None
    when the value is no fraction. The fraction is one the statement writes, as it writes it."""
    found = FRACTION.match(value) if isinstance(value, str) else None
    if found is None:
        return None
    whole, top, bottom = found.groups()
    if int(bottom) == 0:
        return None, f"its {what} {value.strip()!r} divides by zero"
    written = (rf"(?<![\d./-]){whole}(?:\s+|\s*-\s*)" if whole else r"(?<![\d./-])") + rf"{top}\s*/\s*{bottom}(?![\d/])"
    if re.search(written, statement) is None:
        return None, f"its {what} {value.strip()!r} is not written so in the sentence; a value is copied as written"
    with localcontext() as ctx:
        ctx.prec = 34
        return Decimal(int(whole or 0)) + Decimal(int(top)) / Decimal(int(bottom)), None


def _kept(value: Decimal) -> Decimal:
    """A length worked out from a fraction, in millimetres, to `FRACTION_DIGITS` significant digits: exact where it ends sooner."""
    return value.quantize(Decimal(1).scaleb(value.adjusted() - FRACTION_DIGITS + 1)).normalize() if value else value


def _mm(value: Decimal) -> int | float:
    return int(value) if value == value.to_integral_value() else float(value)


class _Stated(Decimal):
    """A length in millimetres that keeps how the statement wrote it ("12 in"), for the plan's line."""

    written: str
    worked: str | None  # the name of the value worked out under derived that it is, if it is one

    def __new__(cls, value: Decimal, written: str) -> "_Stated":
        made = super().__new__(cls, value)
        made.written = written
        made.worked = None
        return made


def _said(value: Decimal) -> str:
    """A length as the plan's line says it: as the statement wrote it, and in millimetres beside it when it was written in another unit,
    so the engineer sees both their own number and the size that is drawn."""
    mm = f"{_mm(value):g} mm"
    written = getattr(value, "written", mm)
    return mm if written.endswith(" mm") else f"{written} ({mm})"


ANGLE_UNITS = ("deg", "degree", "degrees", "°")


LENGTH_AFTER = re.compile(r"\s*-?\s*(mm|cm|m|in|inch|inches|millimet(?:re|er)s?|centimet(?:re|er)s?|met(?:re|er)s?|\"|″)(?![a-z])", re.I)


def _only_a_length(value: str, quote: str) -> bool:
    """Whether every place the quote writes this number has a unit of length straight after it: then it is a length the statement
    gave, and no count ("1 in diameter" gives no count of one)."""
    places = [m.end() for m in re.finditer(rf"(?<![\d.,]){re.escape(value)}(?![\d]|[.,]\d)", quote)]
    return bool(places) and all(LENGTH_AFTER.match(quote, at) for at in places)


def _design_size(entry: Any, about: dict[str, Any], statement: str) -> tuple[int | float | None, str | None, str | None]:
    """One size of a design as the statement gives it: its value in the design's unit (a length in millimetres, a count whole, an
    angle in degrees), the quote it was read from, or why it is none. `about` is the design's own entry for the size."""
    name = about["name"]
    quote_reason = _quote_reason(entry.get("quote"), statement)
    if quote_reason:
        return None, None, f"the size {name}: {quote_reason}"
    quote = str(entry["quote"]).strip()
    if about["unit"] == "count":
        count, why = _count(entry.get("value"), statement, f"the size {name}", named=True)
        if why is None and _only_a_length(str(entry.get("value")).strip(), quote):
            why = f"the size {name} is a count, and “{quote}” writes {str(entry['value']).strip()} only as a length"
        return (count, quote, None) if why is None else (None, None, why)
    if about["unit"] == "degrees":
        angle, why = _number(entry.get("value"), statement, f"the size {name}", named=True)
        if why is None and entry.get("unit") is not None and _plain(str(entry["unit"])) not in ANGLE_UNITS:
            why = f"the size {name} is an angle, and its unit {entry['unit']!r} is no unit of angle"
        return (_mm(angle), quote, None) if why is None else (None, None, why)
    if about["unit"] == "percent":  # a share of the chord (ADR-0215 amendment 4), written, or given by the NACA digits the quote writes
        share, why = _number(entry.get("value"), statement, f"the size {name}", named=True)
        given = naca_share(name, quote)
        if why and given is not None and _decimal(str(entry.get("value")).strip().rstrip("%").strip()) == given:
            share, why = given, None
        if why is None and not 0 <= share <= 100:
            why = f"the size {name} is a share of the chord from 0 to 100 %, not {share:g} %"
        return (_mm(share), quote, None) if why is None else (None, None, why)
    length, _, why = _length(entry.get("value"), entry.get("unit"), statement, name, quote)
    return (_mm(length), quote, None) if why is None else (None, None, f"the size {name}: {why}")


SCALED_DIGITS = 2  # a proposed length that follows the main one, in millimetres, to a hundredth


def _scaled(description: dict[str, Any], about: dict[str, dict[str, Any]], said: dict[str, tuple[int | float, str]],
            proposed: list[str]) -> tuple[dict[str, Any], str] | None:
    """The description with every length the statement did not give multiplied by the ratio the statement's value of the design's
    largest length has to the design's own, and that length's name; None when the statement does not give that length, gives it as the
    design has it, or no length is left to follow. Counts and angles never follow."""
    lengths = [name for name in about if about[name]["unit"] == "mm"]
    main = max(lengths, key=lambda name: about[name]["value"], default=None)
    free = [name for name in proposed if name in lengths]
    if main is None or main not in said or not free or not about[main]["value"]:
        return None
    ratio = said[main][0] / about[main]["value"]
    if ratio == 1:
        return None
    follows = json.loads(json.dumps(description))
    for name in free:
        value = round(about[name]["value"] * ratio, SCALED_DIGITS)
        follows["sizes"][name] = int(value) if value == int(value) else value
    return follows, main


def _check_design(out: Checked, step: dict[str, Any], statement: str, designs: list[dict[str, Any]], recipes: dict[str, dict[str, Any]],
                  draw: Drawer | None) -> Checked:
    """The `use_design` step held to the header's rule: a design that was shown, each size one of its own, given once, as the
    statement writes it; no written number of a size's quote left out. Kept, the plan's first step holds the design's description at
    those sizes, the design by its id with every size, and where each size came from."""
    args = step["args"]
    shown = next((d for d in designs if d["design"] == args.get("design")), None)
    if shown is None or shown["design"] not in recipes:
        out.reasons.append(f"the design {args.get('design')!r} is not one of the designs shown")
        return out
    quote_reason = _quote_reason(step.get("quote"), statement)
    if quote_reason:
        out.reasons.append(f"the use_design step's quote {quote_reason}")
        return out
    about = {size["name"]: size for size in shown["sizes"]}
    said: dict[str, tuple[int | float, str]] = {}
    for entry in args.get("sizes") or []:
        name = entry.get("name") if isinstance(entry, dict) else None
        if name not in about:
            out.reasons.append(f"{name!r} is not a named size of the design {shown['name']} ({', '.join(about)})")
        elif name in said:
            out.reasons.append(f"the size {name} is given twice")
        else:
            value, quote, why = _design_size(entry, about[name], statement)
            if why:
                out.reasons.append(why)
            else:
                said[name] = (value, quote)
    if out.reasons:
        return out
    # a number a size's quote writes is a size the engineer gave: each is taken by a size read from that quote, never dropped
    for quote in dict.fromkeys(quote for _, quote in said.values()):
        taken = [Decimal(str(numbers_written(str(next(e["value"] for e in args["sizes"] if e["name"] == name)))[0]))
                 for name, (_, q) in said.items() if q == quote and numbers_written(str(next(e["value"] for e in args["sizes"] if e["name"] == name)))]
        # a NACA designation the quote writes is taken by the airfoil's shares it gives (ADR-0215 amendment 4): "NACA 2412" is 2, 40, 12
        named = [Decimal("".join(digits)) for digits in NACA_DIGITS.findall(quote)
                 if any(q == quote and naca_share(name, quote) is not None for name, (_, q) in said.items())]
        left = [number for number in numbers_written(quote) if number not in taken and number not in named]
        if left:
            out.reasons.append(f"“{quote}” writes {', '.join(f'{n:g}' for n in left)}, which no size of the design takes: a size the "
                               "sentence writes is given to the size it is, or its words are not quoted for another size")
            return out
    description = json.loads(json.dumps(recipes[shown["design"]]))
    for name, (value, _) in said.items():
        description["sizes"][name] = value
    proposed = [name for name in about if name not in said]
    scaled_with = None
    if draw is not None:
        refusal = draw(description)
        if refusal:
            # the design's own values may not fit a part of another size: where the statement gives the design's largest length, the
            # lengths it does not give follow it in proportion, and that part is drawn; they stay proposals
            follows = _scaled(description, about, said, proposed)
            if follows is None or draw(follows[0]):
                out.reasons.append(f"the part cannot be drawn at these sizes: {refusal.rstrip('.')}")
                return out
            description, scaled_with = follows
    words = {"mm": " mm", "degrees": " degrees", "count": "", "percent": " %"}
    given = [f"{size_short(name, about)} {value:g}{words.get(about[name]['unit'], '')}" for name, (value, _) in said.items()]
    line = f"Start from the library's {shown['name']}" + (f", with {'; '.join(given)}" if given else "")
    if proposed and scaled_with:
        line += (f". {len(proposed)} of its sizes you did not give are proposals: its lengths follow {about[scaled_with]['is']} in "
                 "proportion, since the design's own do not fit a part of this size")
    elif proposed:
        line += f". {len(proposed)} of its sizes you did not give stay as the design has them, as proposals"
    sources = {name: ({"source": "said", "quote": said[name][1]} if name in said else {"source": "agent", "quote": None}) for name in about}
    out.steps = [_step(1, "Geometry", DESIGN_TOOL, line, quote=str(step["quote"]).strip(),
                       change={"description": description, "sha256": description_digest(description),
                               "design": {"id": shown["design"], "sizes": {name: description["sizes"][name] for name in about}},
                               "sources": sources, "proposed": proposed,
                               "shown": {"name": shown["name"], "sizes": [{"name": name, "role": about[name]["is"], "unit": about[name]["unit"]}
                                                                          for name in about]}}),
                 _step(2, "Setup", "carry", "Then the part's agents read the whole statement, in your words, for its material, plies, "
                       "supports, loads and what to run", change={"words": statement, "placed": [quote for _, quote in said.values()]})]
    return out


# What a question back of the shape's planner may not ask (ADR-0206 amendment 37): a result. It asks only what the shape needs, where
# the statement's sizes fit two readings; how far the part moves, its stresses, whether it fails or buckles and its frequencies are the
# part's agents' to work out once it is drawn, from the same statement, never asked back of the engineer who asked them. How much load it
# carries is theirs too: a load is no size of a shape (ADR-0139 amendment 13).
# A word a shape's own question may hold (a twisted blade; is it safe to read a size so) is not on the list.
RESULT_ASKED = re.compile(r"\b(?:deflect\w*|flex\w*|sag(?:s|ging)?|bow(?:s|ing)?|displace\w*|deform\w*|stress\w*|strain\w*|fail\w*|"
                          r"buckl\w*|frequenc\w*|vibrat\w*|strength\w*|margins?|"
                          r"(?:how\s+much|what|largest|highest|maximum|max|peak)\s+(?:\w+\s+){0,2}(?:loads?|forces?))\b", re.IGNORECASE)


def shape_question_reason(question: str) -> str | None:
    """Why a question back of the shape's planner cannot stand: it asks for a result (`RESULT_ASKED`). None for any other."""
    found = RESULT_ASKED.search(question)
    if not found:
        return None
    return (f"the question back asks for a result (“{found.group(0)}”), which the part's agents work out once the part is drawn: state "
            "the shape the statement gives, and ask only where its sizes fit two readings of the shape")


def _question_reason(question: str, sentence: str) -> str | None:
    """Why a question back cannot stand: every planner's rules, with the shape's own words where the fault is a result asked for (the
    general rule of ADR-0139 amendment 4 finds some of them first, and the shape's reason says what to do here instead)."""
    reason = asked_back_reason(question, sentence)
    if reason in (None, RESULT_ASKED_BACK):
        return shape_question_reason(question) or reason
    return reason


def check_start(raw: dict[str, Any], statement: str, draw: Drawer | None = None, designs: list[dict[str, Any]] | None = None,
                recipes: dict[str, dict[str, Any]] | None = None) -> Checked:
    """The checks the steps pass before they are kept (the header's rules). The steps when kept: the panel, with the whole drawn part's
    description as its change, one per hole, and the statement carried whole to the part's agents; or, with `designs` shown and one
    used, the design at the statement's sizes (`_check_design`; `recipes` holds each shown design's description by its id)."""
    out = Checked()
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    out.unread = _unread(raw.get("unread"), statement, quoted)
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        reason = _question_reason(question, statement)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, statement)
        else:
            out.question = question.strip()
        return out
    known, takes, why = _worked(raw.get("derived"), statement)
    if why:
        out.reasons.append(why)
        return out
    using = [s for s in steps if isinstance(s, dict) and s.get("tool") == DESIGN_TOOL and isinstance(s.get("args"), dict)]
    if using and designs:
        if len(steps) != 1:
            out.reasons.append("use_design stands alone: the part is the design at the sizes given, or it is stated by its own sizes")
            return out
        if known:
            out.reasons.append("a design takes the sizes the statement writes: a value worked out under derived is a size of a panel or a hole")
            return out
        return _check_design(out, using[0], statement, designs, recipes or {}, draw)
    panels: list[tuple[Decimal, Decimal, str]] = []
    holes: list[tuple[Decimal, Decimal | str | None, Decimal | str | None, bool, str]] = []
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
            length, _, why_length = _length(args.get("length"), args.get("length_unit"), statement, "length", quote, known)
            width, _, why_width = _length(args.get("width"), args.get("width_unit"), statement, "width", quote, known)
            if why_length or why_width:
                out.reasons += [f"the panel step: {why}" for why in (why_length, why_width) if why]
                continue
            panels.append((length, width, quote))
        else:
            diameter, _, why = _length(args.get("diameter"), args.get("diameter_unit"), statement, "diameter", quote, known)
            if why:
                out.reasons.append(f"the hole step: {why}")
                continue
            centred = args.get("centred") is True
            place: list[Decimal | str | None] = []
            for key in ("across", "along"):
                if args.get(key) is None or not str(args[key]).strip():
                    place.append(None)
                    continue
                if _plain(str(args[key])) == MIDDLE:  # on the centreline, or at mid-length: placed by code at half the size
                    if MIDDLE_SAID.search(quote) is None:
                        out.reasons.append(f"the hole step: its place {key} is the middle, and its quote says no centre, centreline or middle")
                    place.append(MIDDLE)
                    continue
                at, _, why = _length(args[key], args.get(f"{key}_unit"), statement, f"place {key}", quote, known)
                if why:
                    out.reasons.append(f"the hole step: {why}")
                place.append(at)
            if centred and any(at is not None for at in place):
                out.reasons.append("the hole step: it says the hole is centred and gives a place as well")
            elif place == [MIDDLE, MIDDLE]:
                out.reasons.append("the hole step: a hole in the middle both ways is centred: give centred true")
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
    taken = [getattr(size, "worked", None) for size in (length, width, *(v for d, x, y, _, _ in holes for v in (d, x, y)))]
    needed = _needed([name for name in taken if name], takes)
    idle = [name for name in known if name not in needed]
    if idle:
        out.reasons.append(f"{', '.join(idle)} {'is' if len(idle) == 1 else 'are'} worked out under derived and no size of the shape "
                           "takes it: work out only the sizes the shape is drawn by")
        return out
    for _, across, along, centred, quote in holes:
        if not centred and (across is None or along is None):
            out.question = (f"Where is the hole of “{quote}”: at the centre of the panel, or how far across the width and along the "
                            "length?")[:200]
            return out
    def at(size: Decimal, given: Decimal | str | None, centred: bool) -> int | float:
        return _mm(size / 2 if centred or given == MIDDLE else Decimal(given))  # type: ignore[arg-type]

    description = {"schema": DRAWN_PART, "panel": {"length_mm": _mm(length), "width_mm": _mm(width)},
                   "holes": [{"diameter_mm": _mm(d), "at_mm": [at(width, x, c), at(length, y, c)]} for d, x, y, c, _ in holes]}
    if draw is not None:
        refusal = draw(description)
        if refusal:
            out.reasons.append(f"the part cannot be drawn: {refusal.rstrip('.')}")
            return out
    # every quote a worked value was read from is placed too: the ratio's "40" is the shape's, as a size written outright is
    inputs = [quote for line in known.values() for quote in line.quotes if not quote.startswith(KNOWN)]
    placed = list(dict.fromkeys([panel_quote, *(quote for *_, quote in holes), *inputs]))
    out.steps = [_with_working(_step(1, "Geometry", "panel", f"Draw a flat panel {_said(length)} long and {_said(width)} wide", quote=panel_quote,
                                     change={"description": description, "sha256": description_digest(description), "shape": shape_of(description)}),
                               [length, width], takes, known)]
    for n, (diameter, across, along, centred, quote) in enumerate(holes, start=1):
        where = ("at its centre" if centred else
                 f"{'at the middle of the width' if across == MIDDLE else f'{_said(across)} across the width'} and "
                 f"{'at the middle of the length' if along == MIDDLE else f'{_said(along)} along the length'}")
        out.steps.append(_with_working(_step(len(out.steps) + 1, "Geometry", "hole", f"With a round hole {_said(diameter)} across, {where}",
                                             quote=quote, change={"hole": description["holes"][n - 1], "centred": centred}),
                                       [diameter, across, along], takes, known))
    out.steps.append(_step(len(out.steps) + 1, "Setup", "carry", "Then the part's agents read the whole statement, in your words, for "
                           "its material, plies, supports, loads and what to run",
                           change={"words": statement, "placed": placed}))
    return out


def _with_working(step: dict[str, Any], sizes: list[Any], takes: dict[str, tuple[str, ...]], known: dict[str, Derived]) -> dict[str, Any]:
    """A step whose sizes take values worked out under derived, with their working on its line ("... (length = 40 × 2.25 mm = 90 mm)")
    and kept beside it, as the planner keeps a derived row's (ADR-0207); the step as it was when none does."""
    lines = _working([name for name in (getattr(size, "worked", None) for size in sizes) if name], takes, known)
    if lines:
        step["line"] = f"{step['line']} ({'; '.join(lines)})"
        step["derived"] = "; ".join(lines)
    return step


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
    return hashlib.sha256(json.dumps({"schema": DRAWN_PART, "tools": {name: TOOL_WORDS[name] for name in TOOLS}}, sort_keys=True).encode("utf-8")).hexdigest()


def make_start(assistant: Any, statement: str, calls: list, draw: Drawer | None = None, found: list[dict[str, Any]] | None = None,
               recipes: dict[str, dict[str, Any]] | None = None) -> Planned:
    """The start for a statement: one call to the model and one more try with the reasons (`planner.plan_with`). `found` is what the
    library's find answered for the statement and `recipes` each found design's description by its id: with them the model is shown
    the designs and may state the part as one (ADR-0215); with none, exactly what it was shown before."""
    designs = [d for d in shown_designs(found) if d["design"] in (recipes or {})]
    statement = decimal_points(statement, fractions=False)  # a length's fraction is read exactly, by `_fraction`
    return plan_with(assistant, calls, view=lambda refused: start_view(statement, refused, designs), schema=start_schema(bool(designs)),
                     check=lambda raw: check_start(raw, statement, draw, designs, recipes), system=SPECIALIST.instructions)


# ------------------------------------------------------------------------------- a named size of a drawn design changed (ADR-0215)
RESIZE_RULE = ("The part is already drawn: it is the part shown under part, at the sizes shown, either a design of our library or "
               "the engineer's own part rebuilt from its file as named sizes. State only what the "
               "sentence asks to change of its shape, one change_size step for each size changed, with the sentence's own words for "
               "it as the quote. A size the sentence does not ask to change gets no step. What the sentence asks of the material, "
               "the plies, the supports, the loads or the runs is not yours and needs no step and no mention. A change of the shape "
               "that no named size of the part makes (another outline, a feature the part does not have) is listed under unread "
               "as not offered, never fitted to a size. A NACA four-digit airfoil the sentence names by its digits stands for three "
               "sizes, each in percent of the chord: its camber, where its camber is largest and its thickness (NACA 4415: 4, 40 and "
               "15); a step changes each of them that differs from the part's, quoting the digits.")
HOWS = ("to", "more", "less")
RESIZE_ARGS = ("name", "value", "unit", "how")


def resize_view(sentence: str, part: dict[str, Any], refused: dict[str, Any] | None = None, clicked: part_clicks.Sizes | None = None) -> dict[str, Any]:
    """What the model is shown to change a size: the sentence, the part as the design it is (`shown_designs`' entry, its sizes as the
    part has them), the one step and its rule. With `refused`, the steps it gave before and why they were refused. With `clicked`, the
    places the engineer clicked, a hole with the sizes that draw it (ADR-0255)."""
    view: dict[str, Any] = {"statement": sentence, "part": part, "tools": {RESIZE_TOOL: TOOL_WORDS[RESIZE_TOOL]}, "part_rule": RESIZE_RULE}
    if clicked is not None and clicked.clicks:
        view["clicked"] = clicked.view()
    if refused is not None:
        view["refused"] = {"steps": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def resize_schema() -> dict[str, Any]:
    text, nullable_text = {"type": "string"}, _nullable({"type": "string"})
    args = {"type": "object", "properties": {"name": text, "value": text, "unit": nullable_text, "how": {"type": "string", "enum": list(HOWS)}},
            "required": list(RESIZE_ARGS), "additionalProperties": False}
    step = {"type": "object", "properties": {"tool": {"type": "string", "enum": [RESIZE_TOOL]}, "args": args, "quote": text},
            "required": ["tool", "args", "quote"], "additionalProperties": False}
    unread = {"type": "object", "properties": {"quote": text, "reason": {"type": "string", "enum": list(UNREAD_REASONS)}},
              "required": ["quote", "reason"], "additionalProperties": False}
    return {"type": "object", "properties": {"steps": {"type": "array", "items": step}, "question": nullable_text,
                                             "unread": {"type": "array", "items": unread}},
            "required": ["steps", "question", "unread"], "additionalProperties": False}


def part_shown(design: dict[str, Any], sizes: dict[str, Any]) -> dict[str, Any]:
    """A part that is a library design as the model is shown it: the design (what `design_library.design` answers, or for a part
    rebuilt from its own file what `rebuilt_part.rebuilt_design` answers, ADR-0226) with each named size at the value the part has
    (`sizes`, the model's own)."""
    return {"design": design["id"], "name": design["name"], "is": design["words"],
            "sizes": [{"name": size["name"], "is": size["role"], "value": sizes[size["name"]], "unit": size["unit"]} for size in design["sizes"]]}


NACA_DIGITS = re.compile(r"\bNACA[\s-]*(\d)(\d)(\d\d)\b", re.IGNORECASE)  # a four-digit designation as a sentence writes it
NACA_SHARES = {"camber_percent": lambda m: Decimal(m[1]), "camber_position_percent": lambda m: 10 * Decimal(m[2]),
               "thickness_percent": lambda m: Decimal(m[3])}


def naca_share(name: str, quote: str) -> Decimal | None:
    """The value a NACA four-digit designation the quote writes gives a size of the airfoil it names (ADR-0226 amendment 14): its
    first digit the camber in percent of the chord, its second where the camber is largest in tenths of it, its last two the
    thickness; None where the size is none of those or the quote writes no designation, or more than one."""
    found = NACA_DIGITS.findall(quote)
    if name not in NACA_SHARES or len(found) != 1:
        return None
    return NACA_SHARES[name]((None, *found[0]))


def _whole(value: Decimal) -> bool:
    return value == value.to_integral_value()


def size_short(name: str, about: dict[str, dict[str, Any]]) -> str:
    """A named size as a plan's line names it: its role up to the first comma ("the chord", where the design states "the chord, leading
    edge to trailing edge, along x"), or the whole role where two of the design's sizes would then read the same."""
    short = {key: str(size["is"]).split(",")[0].strip() for key, size in about.items()}
    return short[name] if short[name] and sum(1 for said in short.values() if said == short[name]) == 1 else str(about[name]["is"])


def size_said(size: dict[str, Any]) -> str:
    """A named size as a sentence names it: its role as the design states it ("the diameter of each lightening hole"), and a count as
    the number of what it counts ("the number of lightening holes", where the role is "how many lightening holes")."""
    role = str(size["is"])
    return f"the number of {role.removeprefix('how many ')}" if size["unit"] == "count" and role.startswith("how many ") else role


def opening(text: str) -> str:
    """Words that open a sentence: the first letter a capital."""
    return text[:1].upper() + text[1:]


def held_back(changed: dict[str, int | float], part: dict[str, Any], may_change: dict[str, Any] | None) -> str | None:
    """The question asked back, in the server's words, when a size change goes where the engineer does not let it (ADR-0224 amendment
    1): a size marked fixed, or a value outside the range it may take. None when every change keeps to what may change."""
    about = {size["name"]: size for size in part["sizes"]}
    units = {"mm": " mm", "degrees": "°", "count": ""}
    for name, value in changed.items():
        limit = (may_change or {}).get(name)
        role, unit = opening(size_said(about[name])), units.get(about[name]["unit"], "")
        if limit is False:
            return f"{role} is fixed on this part, so it is not changed. May it change?"
        if isinstance(limit, dict) and not limit["from"] <= value <= limit["to"]:
            return (f"{role} may change from {float(limit['from']):g} to {float(limit['to']):g}{unit} on this part, and {value:g}{unit} "
                    "is outside that. Change it all the same, or keep it within the range?")
    return None


def check_resize(raw: dict[str, Any], sentence: str, part: dict[str, Any], description: dict[str, Any], draw: Drawer | None = None,
                 may_change: dict[str, Any] | None = None, clicked: part_clicks.Sizes | None = None) -> Checked:
    """The size changes held to the rule before they are kept: each names a size of the design, once; its value is a number the
    sentence writes, a length with the unit its quote writes; the new size is the value (`to`) or the part's size grown or shrunk by
    it, a sum done here and never by the model; a count stays a whole number of 1 or more and a length above zero; and the part can be
    drawn at the new sizes (`draw`, the fea package's own sentence when it cannot). Kept, each step holds the size's name, what it was
    and what it becomes, and all hold the description at the new sizes and the sizes changed, as the drawing's route takes them."""
    out = Checked()
    steps = raw.get("steps") if isinstance(raw.get("steps"), list) else []
    quoted = {_plain(s["quote"]) for s in steps if isinstance(s, dict) and isinstance(s.get("quote"), str) and s["quote"].strip()}
    out.unread = _unread(raw.get("unread"), sentence, quoted)
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        reason = _question_reason(question, sentence)
        if reason:
            out.reasons.append(reason)
            out.said = said_back(question, sentence)
        else:
            out.question = question.strip()
        return out
    about = {size["name"]: size for size in part["sizes"]}
    changed: dict[str, tuple[int | float, str]] = {}
    for step in steps:
        if not isinstance(step, dict) or step.get("tool") != RESIZE_TOOL or not isinstance(step.get("args"), dict):
            out.reasons.append("a step is not change_size with its arguments")
            continue
        args = step["args"]
        name = args.get("name")
        if name not in about:
            out.reasons.append(f"{name!r} is not a named size of the {part['name']} ({', '.join(about)})")
            continue
        if name in changed:
            out.reasons.append(f"the size {name} is changed twice")
            continue
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            out.reasons.append(f"the size {name}: {quote_reason}")
            continue
        quote = str(step["quote"]).strip()
        how = args.get("how")
        if how not in HOWS:
            out.reasons.append(f"the size {name}: how is one of {', '.join(HOWS)}")
            continue
        unit, was = about[name]["unit"], Decimal(str(about[name]["value"]))
        if unit == "count":
            count, why = _count(args.get("value"), sentence, f"the size {name}", named=True)
            if why is None and _only_a_length(str(args.get("value")).strip(), quote):
                why = f"the size {name} is a count, and “{quote}” writes {str(args['value']).strip()} only as a length"
            value = None if why else Decimal(count)
        elif unit == "degrees":
            value, why = _number(args.get("value"), sentence, f"the size {name}", named=True)
        elif unit == "percent":  # a share of the chord (ADR-0226 amendment 14), written, or given by the NACA digits the quote writes
            value, why = _number(args.get("value"), sentence, f"the size {name}", named=True)
            given = naca_share(name, quote)
            if why and given is not None and _decimal(str(args.get("value")).strip().rstrip("%").strip()) == given:
                value, why = given, None
        else:
            value, _, why = _length(args.get("value"), args.get("unit"), sentence, name, quote)
            why = f"the size {name}: {why}" if why else None
        if why:
            out.reasons.append(why)
            continue
        new = value if how == "to" else was + value if how == "more" else was - value
        if unit == "count" and (not _whole(new) or new < 1):
            out.reasons.append(f"the size {name} would be {new}, not a whole number of 1 or more")
        elif unit == "mm" and new <= 0:
            out.reasons.append(f"the size {name} would be {new} mm, not a size")
        elif unit == "percent" and not 0 <= new <= 100:
            out.reasons.append(f"the size {name} would be {_mm(new)} %, not a share from 0 to 100 %")
        elif new == was:
            out.reasons.append(f"the size {name} is {_mm(was)} already: a step changes a size")
        else:
            changed[name] = (_mm(new), quote)
    if out.reasons:
        return out
    if not changed:
        out.reasons.append(no_step_reason(out.unread))
        return out
    if clicked is not None and clicked.clicks:  # a size changed for a place clicked is one that draws that place (ADR-0255)
        reasons, asked = clicked.judge({name: quote for name, (_, quote) in changed.items()}, sentence)
        if reasons:
            out.reasons += reasons
            out.asking = f"No named size of the part is known to draw {clicked.clicks[0].about}. Which size should change, and to what?"
            return out
        if asked is not None:
            out.question = asked
            return out
    asked = held_back({name: value for name, (value, _) in changed.items()}, part, may_change)
    if asked is not None:  # what the engineer lets change holds: asked back, never changed past it
        out.question = asked
        return out
    new_description = json.loads(json.dumps(description))
    for name, (value, _) in changed.items():
        new_description["sizes"][name] = value
    if draw is not None:
        refusal = draw(new_description)
        if refusal:
            out.reasons.append(f"the part cannot be drawn at these sizes: {refusal.rstrip('.')}")
            return out
    words = {"mm": " mm", "degrees": " degrees", "count": "", "percent": " %"}
    sizes = {name: value for name, (value, _) in changed.items()}
    for n, (name, (value, quote)) in enumerate(changed.items(), start=1):
        unit = words.get(about[name]["unit"], "")
        out.steps.append(_step(n, "Geometry", RESIZE_TOOL, f"Change {size_short(name, about)} from {_mm(Decimal(str(about[name]['value']))):g}{unit} to "
                               f"{value:g}{unit}; the part is drawn again and its setup carried over", quote=quote,
                               change={"size": name, "was": about[name]["value"], "becomes": value, "sizes": sizes, "from": description,
                                       "description": new_description, "sha256": description_digest(new_description),
                                       "design": {"id": part["design"], "sizes": {key: new_description["sizes"][key] for key in about}}}))
    return out


def make_resize(assistant: Any, sentence: str, calls: list, part: dict[str, Any], description: dict[str, Any], draw: Drawer | None = None,
                may_change: dict[str, Any] | None = None, clicked: part_clicks.Sizes | None = None) -> Planned:
    """The size changes a sentence asks of a part that has named sizes (a library design, or rebuilt from its own file): one call to
    the model and one more try with the reasons. `may_change`, what the engineer lets change (ADR-0224 amendment 1), is held by code
    alone: the model is shown the part as before."""
    sentence = decimal_points(sentence, fractions=False)
    return plan_with(assistant, calls, view=lambda refused: resize_view(sentence, part, refused, clicked), schema=resize_schema(),
                     check=lambda raw: check_resize(raw, sentence, part, description, draw, may_change, clicked), system=SPECIALIST.instructions)


def resize_digest(description: dict[str, Any]) -> str:
    """What a size change is worked out on: the part's description as it is, and the step's words."""
    return hashlib.sha256(json.dumps({"description": description, "tool": TOOL_WORDS[RESIZE_TOOL]}, sort_keys=True).encode("utf-8")).hexdigest()

