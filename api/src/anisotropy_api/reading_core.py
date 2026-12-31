"""What every reading of an engineer's message is made with (ADR-0254, taken out of the plate's, ADR-0232). One call to the model copies what a
message says into a form of typed fields, each with the words it came from; the code here holds the form to the message. A quote or a
number the message does not write is refused, a unit is read by its parts, a second printing of one quantity is compared with the first, a
material's name is looked for in the library, and a number of the message that the form did not take is found (`left_over`).

A page's own reader is a form (its schema), a `Reading` that judges it field by field, and its words in the Reader's file: the plate's is
`statement_reader.py`, the repair's `repair_reader.py`. Nothing here knows a plate from a repair, and nothing computes a result (ADR-0001).
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from . import setup_tools, specialists
from .layup_code import Stack
from .planner import Checked, Planned, plan_with
from .statement_words import Unit, number, says, unit, writes

_LETTERS = re.compile(r"[^a-z0-9]")
AGENT = "reader"  # the agent whose file holds the words of every reading, a call for each form
STATES = ("read", "assumed", "check", "missing")
APART = Decimal("0.03")  # two printings of one quantity further apart than this are shown as two
WHY = ("lost_sign", "lost_exponent", "lost_symbol", "unit_slip", "two_values", "unclear")
WHY_WORDS = {"lost_sign": "a sign may have been lost in copying", "lost_exponent": "a power of ten may have been lost in copying",
             "lost_symbol": "a symbol may have been lost in copying", "unit_slip": "the unit looks wrong for the value",
             "two_values": "the statement gives two values that disagree", "unclear": "the words can be read more than one way"}
# how a material's name says that its plies are woven, or that they are not
WOVEN = re.compile(r"\b(?:\d*k[- ]?)?(?:plain[- ]weave|pw|(?:[458]|four|five|eight)[- ]?(?:hs|h|harness)(?:[- ]satin)?|satin(?:[- ]weave)?|twill(?:[- ]weave)?|woven|weave|"
                   r"(?<!crimp )(?:fabric|cloth))(?:\s+\d+k)?\b", re.I)
TAPE = re.compile(r"\b(?:(?:slit[- ]|uni)?tape|unidirectional|uni|ud)\b", re.I)


# ----------------------------------------------------------------------------------------------- a form's schema

def _of(**properties: Any) -> dict[str, Any]:
    return {"type": "object", "properties": properties, "required": list(properties), "additionalProperties": False}


def _many(item: dict[str, Any]) -> dict[str, Any]:
    return {"type": "array", "items": item}


def _one(names: tuple[str, ...]) -> dict[str, Any]:
    return {"type": "string", "enum": list(names)}


# ----------------------------------------------------------------------------------------------- a field as the card shows it

@dataclass
class Shown:
    """One field as the card shows it: its state, a line for each thing read with its words, and what is unsure."""

    state: str = "read"
    lines: list[dict[str, str]] = field(default_factory=list)
    flags: list[dict[str, Any]] = field(default_factory=list)

    def line(self, text: str, quote: str = "") -> None:
        if {"text": text, "quote": quote} not in self.lines:
            self.lines.append({"text": text, "quote": quote})

    def flag(self, code: str, words: str, state: str = "check", **choice: Any) -> None:
        """What is unsure, in words; with `key` and `options` ([value, words] pairs), the choice that settles it."""
        entry: dict[str, Any] = {"code": code, "words": words, "state": state}
        if choice:
            entry["choice"] = {"key": choice["key"], "options": [{"value": v, "words": w} for v, w in choice["options"]]}
        if entry not in self.flags:
            self.flags.append(entry)
        if STATES.index(state) > STATES.index(self.state):
            self.state = state

    def as_dict(self) -> dict[str, Any]:
        return {"state": self.state, "lines": self.lines, "flags": self.flags}


@dataclass(frozen=True)
class Quantity:
    """A value as printed and in SI, and the end of its range when it has one."""

    text: str
    value: Decimal
    unit: str
    known: Unit | None
    to: Decimal | None = None

    @property
    def si(self) -> Decimal | None:
        return None if self.known is None else self.value * self.known.si


def _plain(value: Decimal) -> str:
    text = format(value.normalize(), "f")
    return text if len(text) <= 12 else f"{float(value):.4g}"


def _angle(value: float) -> str:
    return f"{value:g}"


def _stack_words(plies: tuple[float, ...]) -> str:
    return "/".join(_angle(a) for a in plies)


def _mm(si: Decimal) -> str:
    return f"{float(si * 1000):.4g} mm"


class Reading:
    """One pass over a form the model filled. `reasons` are what the model must put right: a quote or a number the message does not write,
    a field that contradicts itself. `shown` holds each field of the card (`names`, "units" among them), `about` the one being judged."""

    def __init__(self, raw: dict[str, Any], statement: str, names: tuple[str, ...], choices: dict[str, str] | None = None):
        self.raw, self.statement, self.choices = raw, statement, dict(choices or {})
        self.reasons: list[tuple[str, str]] = []  # the field each is about, and why
        self.about = names[0]
        self.shown = {name: Shown() for name in names}
        self.setup: dict[str, Any] = {}
        self.systems: set[str] = set()
        self.unitless: list[str] = []

    def refuse(self, why: str) -> None:
        self.reasons.append((self.about, why))

    def not_held(self) -> None:
        """With no try left, a field that holds words or numbers the message does not write is marked for the engineer to look at."""
        for about, why in self.reasons:
            self.shown[about].flag("not_found", f"I could not hold this to the statement's words ({why}). Please check it.")

    # ---- what the statement writes

    def quoted(self, quote: str, what: str, needed: bool = True) -> None:
        if not quote.strip():
            if needed:
                self.refuse(f"{what} has no quote")
        elif not says(self.statement, quote):
            self.refuse(f"{what}: the statement does not write {quote!r}; copy one run of its words")

    def quantity(self, entry: dict[str, Any], what: str, about: str, expects: str | None = None, needed: bool | None = None) -> Quantity | None:
        """The value of an entry with its unit, checked against the statement and against its second printing; None with no value. A unit
        not known is asked about where the value goes into the setup: with `needed`, or when `expects` says what it measures."""
        text = entry["value"].strip()
        if not text:
            return None
        value = number(text)
        if value is None:
            self.refuse(f"{what}: {text!r} is not a number as printed; give the digits alone and the unit apart")
            return None
        if not writes(self.statement, text):
            self.refuse(f"{what}: the statement does not write the number {text}")
        to = None
        if entry.get("to", "").strip():
            to = number(entry["to"])
            if to is None or not writes(self.statement, entry["to"]):
                self.refuse(f"{what}: the statement does not write the number {entry['to']!r}")
        name = entry["unit"].strip()
        known = unit(name) if name else None
        if name and not says(self.statement, name):
            self.refuse(f"{what}: the statement does not write the unit {name!r}")
        if name and known is None and (expects is not None if needed is None else needed):
            self.shown["units"].flag("unit_not_known", f"The unit {name} of the {what} is not one I know. What is it?", "missing")
        if known is not None:
            if known.system != "both" and known.measures != "temperature":
                self.systems.add(known.system)
            self.shown["units"].line(f"{what}: {text} {name}", entry.get("quote", ""))
            if expects and known.measures != expects:
                self._misfit(what, text, name, known, expects, about)
        self._second(entry, what, value, known, about)
        return Quantity(f"{text} {name}".strip(), value, name, known, to)

    def _misfit(self, what: str, text: str, name: str, known: Unit, expects: str, about: str) -> None:
        if expects == "moment_per_length" and known.measures in ("force", "force_per_length", "moment"):
            words = f"The {what} is a moment on each unit of width, and the statement prints it in {name}. I read it as a moment per width."
        else:
            words = f"The {what} is printed as {text} {name}, which measures {known.measures.replace('_', ' ')}, not {expects.replace('_', ' ')}."
        self.shown["units"].flag("unit_does_not_fit", words)
        self.shown[about].flag("unit_does_not_fit", words)

    def _second(self, entry: dict[str, Any], what: str, value: Decimal, known: Unit | None, about: str) -> None:
        text, name = entry.get("also_value", "").strip(), entry.get("also_unit", "").strip()
        other, held = (number(text), unit(name)) if text and name else (None, None)
        if other is None or held is None or known is None or known.measures != held.measures or known.measures == "temperature":
            return
        if not writes(self.statement, text):
            self.refuse(f"{what}: the statement does not write the number {text}")
            return
        first, second = value * known.si, other * held.si
        if second and abs(first / second - 1) > APART:
            words = (f"The {what} is printed as {entry['value']} {entry['unit']} and as {text} {name}, which are "
                     f"{abs(float(first / second) - 1) * 100:.0f} % apart. I use the first.")
            self.shown["units"].flag("two_printings_apart", words)
            self.shown[about].flag("two_printings_apart", words)

    def _list(self, entry: dict[str, Any], what: str) -> Stack | None:
        angles: list[float] = []
        for k, ply in enumerate(entry["plies"], start=1):
            text = ply["angle"].strip()
            value = {"x": Decimal(0), "y": Decimal(90)}.get(text.lower()) if text.lower() in ("x", "y") else number(text.replace("°", ""))
            if value is None or abs(value) > 90:
                self.refuse(f"{what}: ply {k}'s angle {text!r} is not an angle from -90 to 90, or x or y")
                return None
            if text.lower() not in ("x", "y") and not writes(self.statement, text.replace("°", "").lstrip("+")) \
                    and not writes(self.statement, text.lstrip("+-−")):
                self.refuse(f"{what}: the statement does not write ply {k}'s angle {text}")
            angles.append(float(value) or 0.0)
        if not angles:
            self.refuse(f"{what} is a list with no ply in it")
            return None
        of = tuple(ply["material"].strip() for ply in entry["plies"])
        for name in dict.fromkeys(filter(None, of)):
            self.quoted(name, f"the material of a ply of {what}")
        return Stack(tuple(angles), False, (), of if any(of) else ())


# ----------------------------------------------------------------------------------------------- what the form did not take

# a number of a message: not one glued to a letter, which is part of a name (IM7, T300), and not a digit of another number
_WRITTEN = re.compile(r"(?<![\w.,/])[+-]?(?:\d+\s*/\s*\d+(?![\d/])|\d+(?:,\d+)*(?:\.\d+)?(?:e[+-]?\d+)?|\.\d+)(?![\d])", re.I)
_UNIT_AFTER = re.compile(r"\s*-?\s*([A-Za-zµμ°%\"″']+(?:\s*[/*·^-]\s*[A-Za-z°\"0-9²³]+){0,2})")


def _places(statement: str, quote: str) -> list[tuple[int, int]]:
    """Where a statement writes a quote, whatever white space stands between its words."""
    parts = [re.escape(part) for part in quote.split()]
    return [found.span() for found in re.finditer(r"\s+".join(parts), statement, re.I)] if parts else []


def _in_words(after: str) -> Any:
    """A unit for each length or area written in words, "pounds per inch of width", which its first word alone would make another."""
    said = re.match(r"[^\W\d]+\.?\s+(?:per|a)\s+(?:square\s+|linear\s+)?[^\W\d]+", after)
    return unit(said.group()) if said else None


def left_over(statement: str, taken: list[tuple[str, str]], quotes: list[str]) -> list[str]:
    """The numbers a statement writes that the form did not take, each with the words around it. `taken` is every value the form holds with
    its unit; `quotes` the words that are held whole: a name, a layup, what is said to be put aside. A number that repeats a value taken is
    that value said again, unless its own unit measures something else. Only numbers are looked for: words with none are never called unused."""
    whole = [span for quote in quotes for span in _places(statement, quote)]
    values = [(value, unit(name) if name.strip() else None) for text, name in taken if (value := number(text)) is not None]
    found = []
    for token in _WRITTEN.finditer(statement):
        start, end = token.span()
        if any(a <= start and end <= b for a, b in whole) or re.match(r"[A-Za-z]", statement[end:end + 1]) and unit(re.match(r"[A-Za-z]+", statement[end:]).group()) is None:
            continue
        value = number(token.group())
        after = _UNIT_AFTER.match(statement, end)
        own = None if after is None else _in_words(statement[after.start(1):]) or unit(after.group(1)) or unit(re.split(r"[\s-]", after.group(1))[0])
        if value is None or any(abs(value) == abs(held) and (own is None or known is None or own.measures == known.measures) for held, known in values):
            continue
        around = re.compile(r"(?:\S+\s+){0,3}\S*$"), re.compile(r"\S*(?:\s+\S+){0,3}")
        found.append(" ".join(f"{around[0].search(statement[:start]).group()}{token.group()}{around[1].match(statement[end:]).group()}".split()))
    return list(dict.fromkeys(found))


# ----------------------------------------------------------------------------------------------- the library

def _row_ply(row: dict[str, Any]) -> Decimal:
    return Decimal(str(row["Ply thickness (mm)"])).quantize(Decimal("0.00001")).normalize()


def _bare_name(name: str) -> str:
    """A material's letters and digits with the words of its weave or its tape left out, so that two of one fibre and resin are alike."""
    return _LETTERS.sub("", TAPE.sub(" ", WOVEN.sub(" ", name)).lower())


def library_named(name: str, woven: bool | None = None, both: bool = False) -> list[dict[str, Any]]:
    """The library's materials whose name or id holds the letters and digits of `name`, or the other way round; the exact ones alone when
    there are some. With `woven`, those that are woven, or those that are not; with `both`, near names too, since one of another weave may be
    meant. A row is woven when its E2 is near its E1."""
    asked = _bare_name(name)
    if len(asked) < 4:
        return []
    rows = [(row, [_bare_name(str(row[key])) for key in ("Id", "Name")]) for row in setup_tools.form_definition()["library"]
            if woven is None or (row["E2 (MPa)"] > row["E1 (MPa)"] / 2) == woven]
    exact = [row for row, held in rows if asked in held]
    near = [row for row, held in rows if any(h in asked or asked in h for h in held)]
    return near if both else exact or near


# ----------------------------------------------------------------------------------------------- the call

def reading_view(statement: str, refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the statement; with `refused`, the reading it gave and why it was refused."""
    view: dict[str, Any] = {"statement": statement}
    if refused is not None:
        view["refused"] = {"reading": refused["plan"], "reasons": list(refused["reasons"])}
    return view


ADDED = "The engineer adds:"


def with_added(statement: str, added: list[str]) -> str:
    """A statement with what the engineer said after seeing a reading of it, each on a line of its own, so it is quoted like the rest."""
    return "\n\n".join([statement.strip(), *(f"{ADDED} {words.strip()}" for words in added if words.strip())])


def made(assistant: Any, statement: str, calls: list, *, schema: dict[str, Any], check: Callable[..., Checked], system: str) -> Planned:
    """A reading: one call to the model, and one more with the reasons when code refuses what it gave. The second is shown whatever code
    finds in it, with what does not hold marked: an engineer puts one field right faster than they start over."""
    tries = iter((False, True))
    return plan_with(assistant, calls, view=lambda refused: reading_view(statement, refused), schema=schema,
                     check=lambda raw: check(raw, statement, last=next(tries)), system=system, reads=True)


class ReaderWords:
    """What a reading's row keeps of the words its model was given (ADR-0185 amendment 4): the agent's own call stands where a planner
    would, with the agent's version for both."""

    def record(self) -> dict[str, Any]:
        version = specialists.agent(AGENT).version
        return {"planner": AGENT, "planner_version": version, "agents": {AGENT: version}}


def digest(schema: dict[str, Any], system: str) -> str:
    """What a kept reading was made with: the form's schema and the reader's words."""
    return hashlib.sha256(json.dumps([schema, system], sort_keys=True).encode("utf-8")).hexdigest()
