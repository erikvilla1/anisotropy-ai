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
    rf"(?<![A-Za-zµμ_./·*])(?:(?P<force>{_FORCE})(?:[ -]force)?(?:\s*/\s*|[\s-]+(?:per|an?|each|every|for\s+(?:each|every))[\s-]+(?:(?:one|each|every|linear|running|unit(?:\s+of)?)\s+)?)"
    rf"(?P<width>{_WIDTH})|(?P<force2>{_FORCE})[\s·.*]*(?P<width2>{_WIDTH})\s*(?:\^?\s*\(?-1\)?|⁻¹)|(?P<named>ppi|pli|plf|klf))"
    r"(?![\w²³^⁻µμ])(?!\s*(?:/|\^|[·*]\s*[a-z]))", re.I)
_FORCE_ALONE = re.compile(  # "2 kN", "50 kg", "2k": a unit of a force or a weight, which a load per width is not
    r"(?:(?:da|[kmµμ])?n(?:ewtons?)?|(?:kilo|mega|deca)newtons?|k?lbf?s?|(?:kilo)?pounds?|poundals?|kips?|(?-i:k)|kgf?|kilos?|kilograms?|tons?|tonnes?|tf"
    r"|grams?|dyn|dynes?|ozf?|ounces?|stones?)(?![\wµμ²³^])", re.I)
_OTHER = re.compile(  # any other unit: a length, a stress, a moment, "kN/ply", "N per bolt"
    r"(?:n[·.*-]?m{1,2}|mm|cm|m|in|inch(?:es)?|ft|feet|foot|millimet(?:re|er)s?|[kmg]?pa|[kmg]si|psi|bar|g|°\s*[cfk]?|deg(?:rees)?|%|percent|\")(?![\wµμ])"
    r"|(?!and/or)[a-zµμ·.*]+[²³\d]*\s*(?:/|⁻|\^)|[a-z]+(?:[ -]force)?\s+per\b", re.I)
# A load's number is bare only where what follows it is the end, a stop, or a word that may follow a finished number. Whatever else stands right
# after it is a unit or a multiplier nobody listed ("15 t", "800 #/in", "3 thousand lb/in"), and is asked about. The same words are in lib/repair-load.ts.
_JOINING = (r"and|or(?!\s+(?:so|more|less)\s+(?:k?n|k?lbf?s?|kips?|kgf?|k|t|tons?|tonnes?)\b)|but|with|without|then|than|at|for|please|pls|plz|thanks|thx|now|instead|to|from|under|as(?!\s+(?:k?n|k?lbf?s?|kips?|kgf?|k|t|tons?|tonnes?)\b)|is|are|was|were|be|has|where|when|while|which|that|if|so|because|before|after|until|vs|versus|only|again|still|also|too|ok|okay|yet|today|along|through|on|by hand|"
            "the|an|it|its|this|these|there|we|you|i|my|our|applied|acts?|acting|pulls?|pulling|goes|comes|stated|given|loads?|loading|tension|tensile|"
            "elastic|axial|axially|spanwise|remote|static|max|maximum|and/or|do|does|would|will|can|could|should|how|what|give|tell|show|solve|check|keep|make|set|add|use|change|compare|follow|carry|run|"
            "find|calculate|compute|work|let|go|any|no|all|once|here|see|ref|about|around|each|every|"
            "units?|longitudinal|one|other|same|did|am|right|correct|maybe|tomorrow|re-?run|re-?solve|redo|get|have|need|plot|preview|put|report|start|such|update|want|whatever|who|why|yes|explain|asap|cheers|mate|ta|ty|sir|thickness|temperature|adhesive|laminate|patch|modulus|width|bondline|overlap|damage|hole|skin"
            r"|design|ultimate|limit|nominal|peak|uniaxial|biaxial|far|away|near|between|due|next|first|just|like|since|unless|except|into|onto|throughout|overall|everywhere|constant|uniform|rather|not|per|taken|given|[a-z]{2,}(?:ing|ly)|(?!hundred)[a-z]{3,}ed")
_ENDS = re.compile(
    rf"\s*$|\s*[.,;:?!)\]”’|…](?!\d)|\s+(?:[-–—&+→•=<>]|--|=>)\s(?!\s*(?:{_FORCE}|kg|k|t)\b(?!\s*(?:=|:|\d)))|\s*\(\s*(?:[\d~≈=]|[a-z]\w*\s*[=:])"
    rf"|(?:\s+|\s*\(\s*)(?:(?:{_JOINING})(?![\w/·*^-])|(?:over|across|by)\b(?!\s+(?:an?\s+)?[\d.])"
    r"|(?:in|of)\s+(?:loads?|loading|tension|compression|pull|shear|bending|the|this|that|its|my|our|both|one|order|which|case|line|place|steps?|total)\b)", re.I)
# What a study runs over ("each step length", "every time") and a source ("per the drawing"): no share of the load
_STUDY = (r"(?:of\s+)?(?:(?:the|these|those|this|that|our|my|your|a)\s+)?(?:(?:(?:(?:step|ply|overlap|bond\s*line|adhesive|patch|hole|damage|load)\s+)?(?:lengths?|thickness(?:es)?|sizes?|values?|diameters?|cases?|angles?)|(?:(?:test|design|stress|project|material|customer|client)\s+)?(?:runs?|times?|one|stud(?:y|ies)|sweeps?|solves?|checks?|designs?|iterations?|mesh(?:es)?|"
          r"variants?|options?|materials?|angles?|directions?|sections?|drawings?|spec(?:s|ification)?|reports?|standards?|plan|sheet|figure|table|notes?|manual|request|procedure|test|number|way|discussion|advice|email|astm|iso|din|sacma))\b|(?:unit\s+)?(?:of\s+)?width\b)")
_THING = r"(?:ply|plies|layers?|laminas?|bolts?|fasteners?|rivets?|patch|sides?|faces?|steps?|ledges?|rows?)"
# "150 N/mm, each ply": the words end there, or give only the ply's own thickness. "150 N/mm, each ply is 0.2 mm" starts the next item
_EACH_THING = (r"\s*[,|]\s*(?:(?:for|in|on)\s+)?(?:each|every)\s+(?:(?:ply|plies|layers?|laminas?|bolts?|fasteners?|rivets?|patch|steps?|ledges?)(?=\s*(?:$|[.;)?!](?!\d)|\|(?!\s*\d)))"
               r"|(?:ply|layer|lamina)(?=\s+of\s+[\d.]))")
# "per ply", "for each bolt", "a ply", "of width per ply": a share of the load, so the number before it is not the whole load. A word that is neither a
# part that carries load nor a study's is asked about.
_SHARE = re.compile(
    r"(?:\s+(?:of\s+(?:(?:the|its|patch|panel|joint|laminate|repair)\s+)*(?:width|edge)|wide|of\s+run|run)\b)?"
    rf"(?:{_EACH_THING}|\s*\(?\s*per\b(?!\s+{_STUDY})|\s*[,|]\s*per\b(?!\s+{_STUDY})(?=\s+[^\s,;:?!.)|=]+(?![^\s,;:?!.)|=])(?!\s*(?:=|:|\d)|\s+(?:of|is|are|has|have|with)\b))|(?:\s+|\s*\(\s*)(?:(?:for|in|on)\s+(?:each|every)\b|(?:each|every)\b(?!\s+[^\s,;:?!.)|=]+(?:\s+[^\s,;:?!.)|=]+)?\s*(?:=|:|\s(?:is(?!\s+it\b)|are|has|have)\b)))(?!\s+(?:{_STUDY}|(?:side|end|edge|repair)\b))"
    rf"|\s*,\s*(?:for|in|on)\s+(?:each|every)\b(?!\s+(?:{_STUDY}|(?:side|end|edge|repair)\b))(?=\s+[^\s,;:?!.)|=]+(?![^\s,;:?!.)|=])(?!\s*(?:=|:|\d)|\s+(?:of|is|are|has|have|with)\b))|\s*[,(]?\s+an?\s+{_THING}\b(?!\s*(?:=|:|\d)|\s+(?:of|is|are|has|have|with)\b))(?:\s+[^\s,;:?!.)|]+)?", re.I)
_SHARED = re.compile(rf"\bloads?\s+(?:per|(?:for|in|on)\s+(?:each|every))\s+{_THING}\b[^\d.;]*$", re.I)  # "the load per ply is 50 N/mm"
_UNLISTED = re.compile(r"(?:mt|te|tonf|cwt|kp|psf|ksf|atm|(?:metric|short|long|us)\s+ton\w*|#\S*|thousand|hundred|million)(?![a-z])(?!\s*(?:=|:|\d)|\s+(?:is|are|of)\b)", re.I)  # after a comma only a unit is looked for: "15, tonnes"
_TIMES = re.compile(r"\s*(?:\*{1,2}|×|·)\s*(?:[\d.(]|(?:mm|cm|m|in|ft)\b)[^\s,;:?!]*|\s*(?:x|times|multiplied\s+by)\s*[\d.]+", re.I)  # "3 kN/cm x 25 mm", "2 kN/m**2": more than the load stands there
_CELL = re.compile(r"\s*\|\s*")  # a table's next cell, or the next line, holds the unit: "| Load | 150 | N/mm |"
_BREAK = re.compile(r"[ ]*[\n\r\t]\s*(?!\s|[Pp]er\b(?!\s+\w+\s*[:=\d])|/)")  # the end of a line or a tab ends a number, as a stop does
_A_UNIT = re.compile(  # a word after a comma or on the next line is the unit only where no value of its own follows, and a single letter only where it ends there
    rf"(?:(?!\w\b)(?:{_FORCE}|kg|kgf|tons?|tonnes?|[kmg]?pa|[kmg]?si|bar|mm|cm)(?![a-z])(?!\s*(?:=|:|\d)|\s+(?:is|are|of)\b)|(?:[nkgt]|%|°\S*)(?=\s*(?:[.,;)|?!]|$)))", re.I)
_APART = re.compile(r"\s*[,(]?\s*(?:(?:measured|given|stated|expressed|written|all|both)\s+)?in\s+|\s*,\s*", re.I)  # "2, in kN", "200 measured in N/mm"
_FACTOR = re.compile(r"\b(?:factors?(?:\s+of\s+safety)?|ratio|fos|sf|margin)\s*(?:of|is|=|:|at)?\s*$", re.I)  # "a factor of 1.5" writes no load
_LOADED = re.compile(  # "the load is 50 MPa", never "the step length is 10 mm"
    r"\b(?:load(?:s|ed|ing)?|pull(?:s|ed)?|tension|carr(?:y|ies|ying))\b(?:(?!\b(?:length|thick\w*|steps?|width|bond\w*|modulus|strength|diameter|floor|hole)\b)[^\d.;,]){0,40}$", re.I)
_LIST = re.compile(rf"(?:\s*(?:,\s*(?:and|or)?|to|and|or|through|-)\s*{_NUMBER.pattern})+", re.I)  # "100 and 200 N/mm": the unit stands beside the last
_A_NAME = re.compile(r"\b(?:steps?|ledges?|ply|plies|layers?|cases?|fig(?:ure)?|tables?|problem|example|part|rows?|no|number)\.?\s*#?\s*$", re.I)  # "step 2" is no 2
_A_COUNT = re.compile(r"\s*-?\s*(?:steps?|stepped|ply|plies|layers?|ledges?|rows?|bolts?)\b", re.I)
_LOAD_IN = re.compile(r"\bload(?:s|ing)?\b[^\d.;]{0,30}?(?:\bin\s+|[(\[]\s*)$", re.I)  # "the load in kN/cm is 2", "load (kN) = 2"
# The unit in words of its own, "units: kN", "the unit of the load is kN/cm", and after it, "kN is the unit", ", N total". It is the load's only where it
# names the load or stands behind its number with no other quantity between (`_apart`). The same rule is in lib/repair-load.ts (`unitApart`).
_UNIT_IS = re.compile(r"""\b(?:load\s+)?units?(?:\s+(?:of|for)\s+(?:the\s+)?(?:load|force))?\b\s*(?:[:=|]|[-–]>?|→|(?:is|are|in|of|being)\b)?\s*(?:total\s+)?[(\['‘“"*]*""", re.I)
_IS_UNIT = re.compile(r"(?:^|(?<=[\s(]))([^\s,;|()]+(?:\s+per\s+[a-z]+)?)\s+(?:(?:is|are|as|being)\s+(?:(?:the|its|my|our)\s+)?(?:load\s+)?units?\b|units?\b|(?:is|are)\s+meant\b|(?:(?:in\s+)?total|altogether|overall|in\s+all|all\s+told)\b(?=\s*(?:$|[.,;)|?!])))", re.I)
_ONLY = re.compile(r"(?:[\s.,;:|()\[\]>→–-]|(?:and|with|in|the|its|where|all|measured|given|stated|expressed|are|is|my|our|it|load|force)\b)*", re.I)  # words that name no quantity
_MARK = re.compile(r"[.,](?!\d)|[;:|()]")
_LISTED = re.compile(r"\s*(?:[,;/&|·.-]|and\b)?\s*(?:and\s+)?(?:mm|cm|m|in(?!\s+(?:all|total))|inch(?:es)?|ft|feet|(?:milli|centi)?met(?:re|er)s?|s|ms|sec(?:onds?)?|[kmg]?pa|(?:mega|giga|kilo)?pascals?|[km]?si|psi|kg|g|tonnes?|t|[km]?n|newtons?)(?![\w/²³^]|\s*(?:=|:|\d))", re.I)  # "N, MPa, mm": another unit behind a force names a system of units
_FOR_A_PART = re.compile(r"\s*(?:/\s*(?:mm|cm|m|in)\s*)?(?:/|per\b|for\s+each\b)\s*(?:ply|plies|layer|lamina|bolt|fastener|rivet|side|face|step|ledge|row)\b", re.I)  # "N/ply", "N/mm/ply"
_HAS_UNIT = re.compile(r"""\s*-?\s*(?:(?:mm|cm|m|in|inch(?:es)?|ft|mils?|µm|um|s|kg|°\s*[cf]?|c|f|k|deg\w*|[kmg]?pa|[km]?si|psi|[km]?n|lbf?|kips?|steps?|stepped|ply|plies|layers?|ledges?|rows?|bolts?)(?![a-z])|[%\"°])""", re.I)  # "12 mm", "8 plies": a number with a unit or a count of its own
_A_PLACE = re.compile(r"\b(?:steps?|ledges?|ply|plies|layers?|cases?|fig(?:ure)?|tables?|problem|example|part|rows?|no|number|ref(?:erence)?|page|sheet|section|run)\.?\s*#?\s*$", re.I)  # "table 3", "step 12"
_STOP = re.compile(r"(?<=[A-Za-z])\.(?=\s+(?!per\b|force\b|of\s+width\b)[^\d\s])")  # "150 N/mm. Each ply is": the stop ends the load; "lb. per in" and "fig. 2" have none
_DOT = re.compile(r"(?<=[A-Za-z])\.(?=\s*(?:$|[/*·,;:)\]-])|\s)")


class Place(NamedTuple):
    """One place the sentence writes the number: its unit there as a load per width, "force", "other" or None where it writes none."""
    unit: Line | str | None
    said: str
    loaded: bool = False  # the words before it call it the load
    apart: bool = False  # its unit stands after "in": "200, in N/mm"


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
    """The words with one kind of minus, no thousands separators, no stop after a unit and no marks of a page
    ("**150** N/mm", "$150\\,$N/mm"); the case kept, for "MN" is no "mN"."""
    text = re.sub(r"(?<!\S)\*{1,3}(?=\S)|(?<=\S)\*{1,3}(?=[\s.,;:)]|$)|\"(?=[A-Za-z])|(?<=[A-Za-z])\"", "", re.sub(r"\\[,;: ]|\$", " ", text))
    text = _BREAK.sub(" | ", text.strip())
    text = re.sub(r"(/\s*(?:mm|cm|m|in|inch|ft))\s*/\s*unit\s+width\b", r"\1", text, flags=re.I)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"[−–]", "-", text))
    return _DOT.sub("", _STOP.sub(" ;", re.sub(r"\s+", " ", text))).strip()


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
    """The unit right after a number, and where it ends; "unknown" for words that are neither a unit known here nor ones a finished number may stand before."""
    start = re.compile(r"\s*-?\s*[(\[]?\s*").match(text, end).end()  # type: ignore[union-attr]
    if (found := _LINE.match(text, start)) and (line := _line(found)):
        share = _SHARE.match(text, found.end()) or _TIMES.match(text, found.end())
        return ("other", share.end()) if share else (line, found.end())
    if (found := _OTHER.match(text, start)) and re.search(r"[/⁻^]$|per$", found.group(), re.I):  # "kN/ply", "N/mm/mm": said whole
        return "other", re.compile(r"\s*[^\s,;:?!]*").match(text, found.end()).end()  # type: ignore[union-attr]
    for kind, words in (("force", _FORCE_ALONE), ("other", _OTHER)):
        if found := words.match(text, start):
            return kind, found.end()
    if share := _SHARE.match(text, end):
        return "other", share.end()
    if not _ENDS.match(text, end):
        return "unknown", re.compile(r"\s*[^\s,;:?!]*").match(text, end).end()  # type: ignore[union-attr]
    return None, end


def places(value: Decimal, sentence: str) -> list[Place]:
    """Each place the sentence writes the number as a value, with its unit there: "step 2" and "2 plies" are none, and a list's unit is its last's."""
    text, found = _clean(sentence), []
    for match in _NUMBER.finditer(text):
        number = number_of(match.group())
        if number is None or abs(number) != abs(value) or _A_COUNT.match(text, match.end()) or re.search(r"(?:\^|\*\*)\s*$|[A-Za-z]$", text[:match.start()]):  # "kN/m^2" writes no 2
            continue
        start, apart = match.end() - (match.group().endswith(".") and not re.match(r"\s*-?\s*[A-Za-z]+/", text[match.end():])), False  # a sentence's stop is none of its number's
        if re.search(r"\d[ '’]$", text[:match.start()]) and re.fullmatch(r"\d{3}", match.group()):  # the tail of "2 500"
            found.append(Place("other", text[:match.end()].split(" ")[-1] if text[match.start() - 1] != " " else " ".join(text[:match.end()].split(" ")[-2:])))
            continue
        unit, end = _at(text, start)
        if unit in (None, "unknown") and (away := _APART.match(text, start) or _CELL.match(text, start)):
            beyond, after = _at(text, away.end())
            if away.group().strip() in ("|", ",") and beyond in ("other", "unknown", "force"):  # the next words are the unit only where they are one
                rest = text[away.end():]
                bar = "|" in away.group()
                cell = bar and re.match(r"[^\s|\d.,;]{1,3}\s*(?:\|(?!\s*\d)|[.;](?!\d)|$)", rest)  # "| 15 | t |"
                known = (_A_UNIT.match(rest) and not (bar and re.match(r"\w\b", rest))) or cell
                beyond = beyond if beyond == "force" and known else "other" if known or _UNLISTED.match(rest) else "unknown"
            if beyond not in (None, "unknown"):
                unit, end, apart = beyond, after, True
        if unit in (None, "unknown") and (listed := _LIST.match(text, start)):
            beyond, after = _at(text, listed.end())
            if beyond is not None and beyond not in ("other", "unknown"):  # "2 and 10 mm" gives the 2 no length
                unit, start, end = beyond, listed.end(), after
        if unit in (None, "unknown") and (_A_NAME.search(text[:match.start()]) or _FACTOR.search(text[:match.start()])):
            continue
        unit = "other" if unit == "unknown" else unit
        if re.search(r"\d\s*/\s*$", text[:match.start()]):  # "1/2 kN/cm" writes no 2
            unit = "other"
        if _SHARED.search(text[:match.start()]):
            unit = "other"
        written = text[start:end].rstrip(".").replace(" | ", " ")
        found.append(Place(unit, match.group() + written + (")" if "(" in written and ")" not in written else ""), bool(_LOADED.search(text[:match.start()])), apart))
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


def _apart(value: Decimal, sentence: str) -> tuple[Line | str, str, bool] | None:
    """The unit the sentence gives the load in words of its own, as written, and whether it is surely the load's; None where it names none, a system of
    units, or another quantity's."""
    text = _clean(sentence)
    numbers = [m for m in _NUMBER.finditer(text)]
    ends = [(listed.end() if (listed := _LIST.match(text, m.end())) else m.end()) for m in numbers if (n := number_of(m.group())) is not None and abs(n) == abs(value)]
    for match, at in [(m, m.end()) for m in _UNIT_IS.finditer(text)] + [(m, m.start(1)) for m in _IS_UNIT.finditer(text)]:
        unit: Line | str | None = None
        if match.re is _IS_UNIT and re.match(r"n\s+(?:in\s|total|overall|altogether|all\s)", text[at:]):  # "n total" is a count
            continue
        if (found := _LINE.match(text, at)) and (unit := _line(found)):
            unit = "other" if _SHARE.match(text, found.end()) else unit
        elif found := _FORCE_ALONE.match(text, at):
            rest = text[found.end():]
            large = re.fullmatch(r"kn|kilonewtons?|kips?", found.group(), re.I)  # "kN, mm" is no N/mm
            if _FOR_A_PART.match(rest):
                unit = "other"
            elif re.match(r"\s*(?:[=:/^²³]|\d)", rest) or (_LISTED.match(rest) and not large) or (not large and re.match(r"\s*[,(]\s*(?:per|(?:for\s+)?(?:each|every))\s+(?:mm|millimet)", rest, re.I)):
                continue
            else:
                unit = "force"
        if unit is None or found is None or re.search(r"\d\s*-?\s*$", text[:at]) and at == match.start(1 if match.re is _IS_UNIT else 0):  # "2 kg in total"
            continue
        before = [end for end in ends if end <= match.start()]
        since = max(before, default=0)
        between = text[since:match.start()]
        named = bool(re.search(r"\bload\b", match.group(), re.I))
        if before and _ONLY.fullmatch(between):
            return unit, found.group(), True
        clause = between[max((m.end() for m in _MARK.finditer(between)), default=0):]
        if not _ONLY.fullmatch(clause):  # "toughness units: lbf/in"
            continue
        if named:
            return unit, found.group(), True
        if any(since <= m.start() < match.start() and not _HAS_UNIT.match(text, m.end()) and not _A_PLACE.search(text[:m.start()]) for m in numbers):
            continue  # "peel strength 4, unit: N/cm"
        return unit, found.group(), False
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
    if wrong and wrong.apart and given is None:
        return LoadRead(*in_engine_unit(value, wrong.unit))  # type: ignore[arg-type]
    if wrong:
        return _refused(value, f"the sentence writes {wrong.said}, and the step gives it {how}", f"Is the load {wrong.said}?")
    # a length or a stress of the same number is no load ("steps of 10 mm, a load of 10"), unless the sentence calls it the load
    others, bare = [p for p in at if p.unit == "other"], any(p.unit is None for p in at)
    wrong = next((p for p in at if p.unit == "force"), None) or next((p for p in others if p.loaded or not bare), None)
    if wrong:
        whole = wrong.unit == "force"
        return _refused(value, (WHOLE_FORCE if whole else NO_LOAD).format(said=wrong.said) + ": plan no load from it, and ask for the load in one question",
                        (ASK_WHOLE if whole else ASK_LOAD).format(said=wrong.said), whole and not lines)  # a load written elsewhere is the plan's to take first
    if given is None:
        stated = _load_in(sentence)
        if stated is None and (apart := _apart(value, sentence)):
            of, name, sure = apart
            said = _said(value, name)
            if isinstance(of, tuple) and (sure or _same(of, ("N", "mm"))):
                return LoadRead(*in_engine_unit(value, of)) if sure else LoadRead(value, None)
            if isinstance(of, tuple):
                return _refused(value, f"the sentence names {name} and does not say whether it is the load's unit", f"Is the load {said}?")
            whole = of == "force"
            return _refused(value, (WHOLE_FORCE if whole else NO_LOAD).format(said=said) + ": plan no load from it, and ask for the load in one question",
                            (ASK_WHOLE if whole else ASK_LOAD).format(said=said), whole and not lines)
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
