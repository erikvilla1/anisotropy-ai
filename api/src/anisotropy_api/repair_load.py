"""The unit of a load on a repair is never dropped (ADR-0136 amendment 16): the server's half of lib/repair-load.ts, for a plan's load.

A repair's load is a force for each unit of width. `load_read` holds the load a step gives to the unit the sentence writes with its number:
a load per width in a unit the engine has no name for ("2 kN/cm", "6 lb/ft") is converted by the units' own definitions; a unit the
sentence writes and the step leaves off or changes is refused; a number whose unit is no load per width ("2 kN", "50 kg") is refused, and
the engineer is asked for the load. It reads words and computes nothing but the conversion. A bare number, and a factor of safety, are
read as before."""

from __future__ import annotations

import re
from decimal import Decimal, localcontext
from typing import NamedTuple

from anisotropy_engine.units import INCH, LBF

from .proposals import _NUMBER, _written, number_of

Line = tuple[str, str]  # a force's name and a width's: ("kN", "cm")

_POUND, _INCH = Decimal(repr(LBF)), Decimal(repr(INCH)) * 1000  # a pound force in N and an inch in mm, the engine's own constants
# each force in N or lb and each width in mm or in, exact, by definition
_FORCES: dict[str, tuple[re.Pattern[str], Decimal, str]] = {
    "N": (re.compile(r"n|newtons?", re.I), Decimal(1), "SI"), "kN": (re.compile(r"kn|kilonewtons?", re.I), Decimal(1000), "SI"),
    "MN": (re.compile(r"MN|[Mm]eganewtons?"), Decimal(1000000), "SI"), "daN": (re.compile(r"dan|decanewtons?", re.I), Decimal(10), "SI"),
    "kgf": (re.compile(r"kgf", re.I), Decimal("9.80665"), "SI"), "lb": (re.compile(r"lbf?s?|pounds?", re.I), Decimal(1), "US"),
    "kip": (re.compile(r"kips?|klbf?s?|kilopounds?", re.I), Decimal(1000), "US"),
}
_WIDTHS: dict[str, tuple[re.Pattern[str], Decimal, str]] = {
    "mm": (re.compile(r"mm|millimet(?:re|er)s?", re.I), Decimal(1), "SI"), "cm": (re.compile(r"cm|centimet(?:re|er)s?", re.I), Decimal(10), "SI"),
    "m": (re.compile(r"m|met(?:re|er)s?", re.I), Decimal(1000), "SI"), "in": (re.compile(r"in(?:ch(?:es)?)?", re.I), Decimal(1), "US"),
    "ft": (re.compile(r"ft|foot|feet", re.I), Decimal(12), "US"),
}
_NAMED: dict[str, Line] = {"ppi": ("lb", "in"), "pli": ("lb", "in"), "plf": ("lb", "ft"), "klf": ("kip", "ft")}
ENGINE_UNITS: dict[Line, str] = {("N", "mm"): "N/mm", ("N", "m"): "N/m", ("kN", "m"): "kN/m", ("kN", "mm"): "kN/mm", ("MN", "m"): "kN/mm",
                                 ("lb", "in"): "lb/in", ("kip", "in"): "kip/in"}

_FORCE = r"(?:da|[km])?n(?:ewtons?)?|kilonewtons?|meganewtons?|decanewtons?|k?lbf?s?|(?:kilo)?pounds?|kips?|kgf"
_WIDTH = r"mm|millimet(?:re|er)s?|cm|centimet(?:re|er)s?|met(?:re|er)s?|m|in(?:ch(?:es)?)?|ft|foot|feet"
_LINE = re.compile(  # "kN/cm", "N per mm of width", "lbf for every inch", "kN·m⁻¹", "plf"; never "kN/m²" or "N/mm/mm", which have more behind them
    rf"(?<![\w./·*])(?:(?P<force>{_FORCE})(?:[ -]force)?(?:\s*/\s*|[\s-]+(?:per|an?|each|every|for\s+(?:each|every))[\s-]+(?:(?:one|each|every|linear|running|unit(?:\s+of)?)\s+)?)"
    rf"(?P<width>{_WIDTH})|(?P<force2>{_FORCE})[\s·.*]*(?P<width2>{_WIDTH})\s*(?:\^?\s*\(?-1\)?|⁻¹)|(?P<named>ppi|pli|plf|klf))"
    r"(?![\w²³^⁻µμ])(?!\s*(?:/|\^|[·*]\s*[a-z])|\s+per\b(?!\s+unit\b))", re.I)
_FORCE_ALONE = re.compile(  # "2 kN", "50 kg", "2k": a unit of a force or a weight, which a load per width is not
    r"(?:(?:da|[kmµμ])?n(?:ewtons?)?|(?:kilo|mega|deca)newtons?|k?lbf?s?|(?:kilo)?pounds?|poundals?|kips?|(?-i:k)|kgf?|kilos?|kilograms?|tons?|tonnes?|tf"
    r"|grams?|dyn|dynes?|ozf?|ounces?|stones?)(?![\wµμ²³^])", re.I)
_OTHER = re.compile(  # any other unit: a length, a stress, a moment, "kN/ply", "N per bolt"
    r"(?:n[·.*-]?m{1,2}|mm|cm|m|in|inch(?:es)?|ft|feet|foot|millimet(?:re|er)s?|[kmg]?pa|[kmg]si|psi|bar|g|°\s*[cfk]?|deg(?:rees)?|%|percent|\")(?![\wµμ])"
    r"|(?!and/or)[a-zµμ·.*]+[²³\d]*\s*(?:/|⁻|\^)|[a-z]+(?:[ -]force)?\s+per\b", re.I)
_LIST = re.compile(rf"(?:\s*(?:,\s*(?:and|or)?|to|and|or|through|-)\s*{_NUMBER.pattern})+", re.I)  # "100 and 200 N/mm": the unit stands beside the last
_A_NAME = re.compile(r"\b(?:steps?|ledges?|ply|plies|layers?|cases?|fig(?:ure)?|tables?|problem|example|part|rows?|no|number)\.?\s*#?\s*$", re.I)  # "step 2" is no 2
_A_COUNT = re.compile(r"\s*-?\s*(?:steps?|stepped|ply|plies|layers?|ledges?|rows?|bolts?)\b", re.I)
_LOAD_IN = re.compile(r"\bload(?:s|ing)?\b[^\d.;]{0,30}?(?:\bin\s+|[(\[]\s*)$", re.I)  # "the load in kN/cm is 2", "load (kN) = 2"
_DOT = re.compile(r"(?<=[A-Za-z])\.(?=\s*(?:$|[/*·,;:)\]-])|\s)")


class Place(NamedTuple):
    """One place the sentence writes the number: its unit there as a load per width, "force", "other" or None where it writes none."""
    unit: Line | str | None
    said: str


class LoadReason(str):
    """Why a step's load cannot be taken; `asking` is the question for the engineer, put at once with `now`."""
    asking: str | None = None
    now: bool = False


class LoadRead(NamedTuple):
    """A step's load as the engine takes it, or why it cannot be."""
    value: Decimal
    unit: str | None
    reason: LoadReason | None = None


def _refused(value: Decimal, reason: str, asking: str | None = None, now: bool = False) -> LoadRead:
    why = LoadReason(reason)
    why.asking, why.now = asking, now
    return LoadRead(value, None, why)


def _clean(text: str) -> str:
    """The words with one kind of minus, no thousands separators and no stop after a unit; the case kept, for "MN" is no "mN"."""
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"[−–]", "-", text))
    return _DOT.sub("", re.sub(r"\s+", " ", text)).strip()


def _line(found: re.Match[str]) -> Line | None:
    """The load per width a match writes; None where its force has no name here ("mN/mm")."""
    if found["named"]:
        return _NAMED[found["named"].lower()]
    force, width = found["force"] or found["force2"], found["width"] or found["width2"]
    names = [next((name for name, (words, _, _) in table.items() if words.fullmatch(said)), None) for table, said in ((_FORCES, force), (_WIDTHS, width))]
    return (names[0], names[1]) if names[0] and names[1] else None


def line_named(unit: str) -> Line | None:
    """A unit as a load per width, "kN per cm" as ("kN", "cm"); None for any other."""
    found = _LINE.fullmatch(re.sub(r"\s+(?:of|per\s+unit)(?:\s+(?:the\s+|its\s+)?width)?$", "", _clean(unit), flags=re.I))
    return _line(found) if found else None


def _size(line: Line) -> Decimal:
    """One of a load per width in N/mm."""
    (_, force, of), (_, width, across) = _FORCES[line[0]], _WIDTHS[line[1]]
    return (force * (_POUND if of == "US" else 1)) / (width * (_INCH if across == "US" else 1))


def _same(a: Line, b: Line) -> bool:
    return a == b or abs(_size(a) / _size(b) - 1) < Decimal("1e-20")


def in_engine_unit(value: Decimal, line: Line) -> tuple[Decimal, str]:
    """A load per width in a unit the engine has: the number as written wherever it has the unit, else in N/mm, or in lb/in for pounds over feet."""
    if line in ENGINE_UNITS:
        return value, ENGINE_UNITS[line]
    target: Line = ("lb", "in") if _FORCES[line[0]][2] == _WIDTHS[line[1]][2] == "US" else ("N", "mm")
    with localcontext() as ctx:
        ctx.prec = 40
        return Decimal(format(value * _size(line) / _size(target), ".15g")), ENGINE_UNITS[target]


def _at(text: str, end: int) -> tuple[Line | str | None, int]:
    """The unit right after a number, and where it ends."""
    start = re.compile(r"\s*-?\s*[(\[]?\s*").match(text, end).end()  # type: ignore[union-attr]
    if (found := _LINE.match(text, start)) and (line := _line(found)):
        return line, found.end()
    if (found := _OTHER.match(text, start)) and re.search(r"[/⁻^]$|per$", found.group(), re.I):  # "kN/ply", "N/mm/mm": said whole
        return "other", re.compile(r"\s*[^\s,;:?!]*").match(text, found.end()).end()  # type: ignore[union-attr]
    for kind, words in (("force", _FORCE_ALONE), ("other", _OTHER)):
        if found := words.match(text, start):
            return kind, found.end()
    return None, end


def places(value: Decimal, sentence: str) -> list[Place]:
    """Each place the sentence writes the number as a value, with its unit there: "step 2" and "2 plies" are none, and a list's unit is its last's."""
    text, found = _clean(sentence), []
    for match in _NUMBER.finditer(text):
        number = number_of(match.group())
        if number is None or abs(number) != abs(value) or _A_COUNT.match(text, match.end()):
            continue
        start = match.end()
        unit, end = _at(text, start)
        if unit is None and (listed := _LIST.match(text, start)):
            beyond, after = _at(text, listed.end())
            if beyond is not None and beyond != "other":  # "2 and 10 mm" gives the 2 no length
                unit, start, end = beyond, listed.end(), after
        if unit is None and _A_NAME.search(text[:match.start()]):
            continue
        if re.search(r"\d\s*/\s*$", text[:match.start()]):  # "1/2 kN/cm" writes no 2
            unit = "other"
        written = text[start:end].rstrip(".")
        found.append(Place(unit, match.group() + written + (")" if "(" in written and ")" not in written else "")))
    return found


def _load_in(sentence: str) -> tuple[Line | str, str] | None:
    """The unit the sentence states its load in apart from the number, and as written: "the load in kN/cm is 2"; None where it states none so."""
    text = _clean(sentence)
    for match in re.finditer(r"\bin\s+|[(\[]\s*", text, re.I):
        if _LOAD_IN.search(text[:match.end()]):
            if (found := _LINE.match(text, match.end())) and (line := _line(found)):
                return line, found.group()
            if found := _FORCE_ALONE.match(text, match.end()):
                return "force", found.group()
    return None


WHOLE_FORCE = "“{said}” is a whole force, and the load here is a force for each unit of width"
NO_LOAD = "“{said}” is not read as a load per unit of width"
ASK_WHOLE = WHOLE_FORCE + ". What is it divided by the width it acts across, with its unit, such as 100 N/mm?"
ASK_LOAD = NO_LOAD + ". What is the load, with its unit, such as 100 N/mm?"


def load_read(value: Decimal, unit: str | None, sentence: str) -> LoadRead:
    """The load a step gives, held to the unit the sentence writes with its number."""
    given = str(unit).strip() if unit is not None and str(unit).strip() else None
    line, at = line_named(given) if given else None, places(value, sentence)
    if line and any(isinstance(place.unit, tuple) and _same(place.unit, line) for place in at):
        return LoadRead(*in_engine_unit(value, line))
    lines = [found for match in _LINE.finditer(_clean(sentence)) if (found := _line(match))]
    how = "with no unit" if given is None else f"in {given}"
    wrong = next((p for p in at if isinstance(p.unit, tuple)), None)
    if wrong:
        return _refused(value, f"the sentence writes {wrong.said}, and the step gives it {how}", f"Is the load {wrong.said}?")
    wrong = next((p for p in at if p.unit == "force"), None) or (at[0] if at and all(p.unit == "other" for p in at) else None)
    if wrong:
        whole = wrong.unit == "force"
        return _refused(value, (WHOLE_FORCE if whole else NO_LOAD).format(said=wrong.said) + ": plan no load from it, and ask for the load in one question",
                        (ASK_WHOLE if whole else ASK_LOAD).format(said=wrong.said), whole and not lines)  # a load written elsewhere is the plan's to take first
    if given is None:
        stated = _load_in(sentence)
        if stated is None:
            return LoadRead(value, None)
        if isinstance(stated[0], tuple):  # the number stands bare, and the sentence says what the load is in
            return LoadRead(*in_engine_unit(value, stated[0]))
        said = _said(value, stated[1])
        return _refused(value, WHOLE_FORCE.format(said=said) + ": plan no load from it, and ask for the load in one question", ASK_WHOLE.format(said=said), not lines)
    if line and any(_same(line, other) for other in lines):  # the number stands bare, and its unit elsewhere: "loads in N/mm: 120"
        return LoadRead(*in_engine_unit(value, line))
    if line or _clean(given).lower() not in _clean(sentence).lower():
        return _refused(value, f"the unit {given} is not written in the sentence")
    return _refused(value, NO_LOAD.format(said=_said(value, given)), ASK_LOAD.format(said=_said(value, given)))


def _said(value: Decimal, unit: str | None) -> str:
    return f"{_written(value)} {unit}" if unit else _written(value)
