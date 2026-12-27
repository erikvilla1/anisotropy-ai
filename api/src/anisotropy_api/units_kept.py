"""The one check that a number a plan takes from the message keeps the unit the message writes with it (ADR-0144 amendment 46).

`unit_reason` says why the unit a step gives cannot be the message's: left off ("2 kN/cm" given as 2), cut short ("2 kN/cm" as 2 kN) or
another one ("0.3 MN/m" as 0.3 N/m). It holds no list of whole units: a unit is read as a product of a few names, each with what it measures
and its size by definition, so "N/mm²", "MPa" and "N per square mm" are one unit, and "kN a cm" is a load per width. It converts nothing and guesses nothing: where it refuses, the
step is planned again, and after that the engineer is asked (`unit_question`). A number the message writes with no unit is as it was before.

Every planner that copies a number calls it with the unit the engine will take, after its spelling is mended."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping
from decimal import Decimal
from typing import NamedTuple

from anisotropy_engine.units import INCH, LBF

from .proposals import _NUMBER, number_of
from .repair_load import _A_COUNT, _A_NAME, _clean

_NEAR = 1e-9
_NUM = r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?(?![\w.]*\d)"
_IN, _LB, _KGF = INCH * 1000, LBF, 9.80665  # an inch in mm, a pound force and a kilogram force in N
Dims = tuple[tuple[str, int], ...]


class Unit(NamedTuple):
    """What a unit measures, as powers of a force (N), a length (mm), a mass (kg) or a name that equals only itself, and its size in them."""
    dims: Dims
    size: float
    first: tuple[Dims, float]  # the name it opens with: the kN of "kN/cm"
    said: str
    strip: bool = False  # a force over a width with a number of its own ("30 kN per 100 mm")

    def same(self, other: Unit) -> bool:
        return self.dims == other.dims and abs(self.size / other.size - 1) < _NEAR

    @property
    def soft(self) -> bool:
        """A share, an angle, a temperature or a number of diameters: the planners' own checks hold these."""
        return not self.dims or any(name == "soft" for name, _ in self.dims)


class Place(NamedTuple):
    """One place the message writes the number, with its unit there, or None where it writes none."""
    unit: Unit | None
    said: str
    beside: bool = True  # False where the unit stands after another number of the list, or in a heading


_FORCE: Dims = (("N", 1),)
_LENGTH: Dims = (("mm", 1),)
_LINE: Dims = (("N", 1), ("mm", -1))
_STRESS: Dims = (("N", 1), ("mm", -2))
# what a value of each kind is measured in: a load may be a whole force or a force for each unit of width
_KINDS: dict[str, tuple[Dims, ...]] = {"N": (_LINE, _FORCE), "load": (_LINE, _FORCE), "force": (_FORCE, _LINE), "length": (_LENGTH,), "stress": (_STRESS,),
                                       "modulus": (_STRESS,), "strength": (_STRESS,), "amount": (_FORCE, _LINE, _LENGTH)}
_READ_IN = ("mm", "N", "N/mm", "MPa")  # what a number with no unit is read in, unless the caller says otherwise

_PREFIX_WORDS = {"": 1.0, "nano": 1e-9, "micro": 1e-6, "milli": 1e-3, "centi": 1e-2, "deci": 0.1, "deca": 10.0, "deka": 10.0, "hecto": 100.0, "kilo": 1e3,
                 "mega": 1e6, "giga": 1e9, "tera": 1e12}
_PREFIXES = {"": 1.0, "n": 1e-9, "u": 1e-6, "m": 1e-3, "c": 1e-2, "d": 0.1, "da": 10.0, "h": 100.0, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}
_BASES: dict[str, tuple[Dims, float]] = {"newton": (_FORCE, 1.0), "pascal": (_STRESS, 1e-6), "joule": ((("N", 1), ("mm", 1)), 1e3), "metre": (_LENGTH, 1e3),
                                         "meter": (_LENGTH, 1e3), "bar": (_STRESS, 0.1), "psi": (_STRESS, LBF / (INCH * 1000)**2)}
_NAMES: dict[str, tuple[Dims, float]] = {prefix + base + plural: (dims, by * size) for prefix, by in _PREFIX_WORDS.items()
                                         for base, (dims, size) in _BASES.items() for plural in ("", "s")}


def _named(names: str, dims: Dims, size: float) -> None:
    _NAMES.update({name: (dims, size) for name in names.split()})


_named("mm", _LENGTH, 1.0)
_named("cm cms", _LENGTH, 10.0)
_named("dm", _LENGTH, 100.0)
_named("m", _LENGTH, 1e3)
_named("km", _LENGTH, 1e6)
_named("um micron microns", _LENGTH, 1e-3)
_named("nm", _LENGTH, 1e-6)
_named("in ins inch inches", _LENGTH, _IN)
_named("mil mils thou thous thousandths", _LENGTH, _IN / 1000)
_named("ft foot feet", _LENGTH, 12 * _IN)
_named("yd yds yard yards", _LENGTH, 36 * _IN)
_named("dyn dyne dynes", _FORCE, 1e-5)
_named("kgf kgfs kp kilopond kiloponds", _FORCE, _KGF)
_named("gf", _FORCE, _KGF / 1000)
_named("tf", _FORCE, _KGF * 1000)
_named("lb lbs lbf lbfs lbsf pound pounds", _FORCE, _LB)
_named("ozf", _FORCE, _LB / 16)
_named("kip kips klb klbs klbf klbfs kilopound kilopounds", _FORCE, 1000 * _LB)
_named("psi psia psig", _STRESS, _LB / _IN**2)
_named("ksi kpsi", _STRESS, 1e3 * _LB / _IN**2)
_named("msi mpsi", _STRESS, 1e6 * _LB / _IN**2)
_named("psf", _STRESS, _LB / (12 * _IN)**2)
_named("ksf", _STRESS, 1000 * _LB / (12 * _IN)**2)
_named("bar bars", _STRESS, 0.1)
_named("mbar mbars millibar millibars", _STRESS, 1e-4)
_named("kbar", _STRESS, 100.0)
_named("atm atms", _STRESS, 0.101325)
_named("ppi pli", _LINE, _LB / _IN)
_named("plf", _LINE, _LB / (12 * _IN))
_named("klf", _LINE, 1000 * _LB / (12 * _IN))
_named("kg kgs kilo kilos kilogram kilograms kilogramme kilogrammes", (("kg", 1),), 1.0)
_named("g gram grams gramme grammes", (("g", 1),), 1.0)  # a weight or a load factor
_named("tonne tonnes", (("kg", 1),), 1000.0)
_named("lbm lbms", (("kg", 1),), 0.45359237)
_named("k", (("k", 1),), 1.0)  # kips, thousands or kelvin
_named("t", (("t", 1),), 1.0)
_named("ton tons tonf", (("ton", 1),), 1.0)
_named("oz ounce ounces", (("oz", 1),), 1.0)
_named("torr mmhg", (("torr", 1),), 1.0)
_MANY = ("hundred", "thousand", "million", "billion", "dozen")
for _many in _MANY:
    _named(_many, ((_many, 1),), 1.0)
_named("deg degs degree degrees rad rads radian radians percent pct diameter diameters dia dias celsius fahrenheit kelvin microstrain", (("soft", 1),), 1.0)

_SYMBOL = re.compile(r"(da|[numcdhkKMGT]?)(N|Pa)|([kKmMgG]?)(n|pa|PA|pA)|(k?)(J)")
_MOMENT = re.compile(r"([kKMm]?)([Nn])(mm|cm|m|M|MM)")
_WORD = re.compile(r"[A-Za-z]+")
_POWER = re.compile(r"\s?(?:\^|\*\*)\s?\(?\s?([-+]?\s?[1-4])(?:\s?\))?(?!\.?\d)|(-?[1-4])(?![\d.]*\d|\w)")
_SQUARE = re.compile(r"sq(?:uare)?\.?\s*", re.I)
_FORCE_WORD = re.compile(r"[\s-]?force\b", re.I)
_FILLER = r"(?:(?:one|each|every|linear|lineal|running|unit(?:\s+of)?|an?)\s+)*"
_OVER = re.compile(rf"(?P<slash>\s*/\s*)\(?\s*{_FILLER}|[\s-]+(?:per|for\s+(?:each|every))[\s-]+{_FILLER}", re.I)
_EACH = re.compile(r"[\s-]+(?:an?|each|every|for\s+an?|(?:to|on|over)\s+(?:the|each|every))[\s-]+(?:(?:linear|running)\s+)?", re.I)
_TIMES = re.compile(r"\s*[·⋅∙*×.]\s*|\s*-\s*|\s+")
_PLACED = re.compile(r"\s+(?:from|away|off|along(?!\s+(?:the|its|each|every|both)\s+(?:\w+\s+)?(?:edges?|sides?|widths?|overlaps?|lengths?|joints?|bonds?)\b)|above|below|beyond|past|in\s+from)\b", re.I)  # "2 kN a metre from the end" is no kN/m, and "a metre along the edge" is
_PARTS = re.compile(  # what a load is shared over and no length: "kN/bolt"
    r"\s*(?:bolts?|fasteners?|rivets?|pins?|holes?|rows?|plies|ply|layers?|laps?|sides?|ends?|faces?|steps?|ledges?|members?|plates?|straps?|joints?|specimens?|coupons?|parts?|ribs?|spars?|or|and)\b", re.I)
# After a number, "in" is an inch before the thing it measures ("2 in overlap", "0.5 in lap shear") and no inch before what a load or a part is in:
# "2 in the middle", "450 in tension", "3 in-plane", "2 in opposite directions", "450 in the warp direction".
_MANNER = r"(?:pure|direct|simple|plain|static|axial|uniaxial|biaxial|equibiaxial|uniform|positive|negative|plus|minus|straight|total|equal|both|each)"
_SENSE = r"(?:directions?|senses?|ways|axis|axes)"
_NO_INCH = re.compile(
    r"-(?:plane|line|service|situ|phase|house)\b|\s+(?:each|both|all)\b(?!\s*(?:$|[,;:.)\]!?|¦]|(?:and|or|then|with|but|so|for|from)\b))|\s+(?:the|an?|every|this|that|these|those|any|one|its|our|my|total|turn|series|parallel|place|line|plane|front|addition|between|"
    r"tension|tensile|compression|compressive|shear|bearing|bending|torsion|peel|direction|use|service|SI|US|metric|imperial|[xyz]|step|steps|ply|plies|layers?|rows?)\b|\s+(?=\d+\s+(?:rows?|plies|steps?|layers?)\b)"
    rf"|\s+(?:{_MANNER}\s+)+(?:tension|compression|shear|bearing|bending|torsion|peel|loading|pull|push|parts|shares|halves|amounts|[xyz])\b|\s+[xyz1-3]{1,2}[\s-]?plane\b|\s+[-+]\s?[xyz]\b"
    rf"|\s+(?:(?!(?:from|of|to|at|along|on|by|with|and|or|in|over|for|per|long|wide|deep|thick|high|tall|away|apart)\b)[\w°-]+\s+){{1,3}}?{_SENSE}\b", re.I)
# After "each" the word is an inch only where the phrase ends or goes on to what is measured by the inch ("2 kN each in of width"); with more after it, it is the
# "in" of "2 kN each in opposite directions" or "each in the first row", whatever the words are. After "/", "per", "an" and "every" nothing but an inch can stand.
_EACH_INCH = re.compile(
    r"\.?\s*(?:$|[,;:)\]!?|¦]|\.(?!\d)|[-\s]*\b(?:of|along|across|around|(?:(?:edge|overlap|bond|bondline|joint|seam|weld|plate|specimen|coupon|panel|strip|laminate)\s+)?(?:width|length)|wide|long)\b)", re.I)


def _atom(word: str) -> tuple[Dims, float] | None:
    """One name of a unit. The capital tells milli from mega ("mN", "MN"); a stress all in small letters is mega ("mpa"), for nobody writes a millipascal so."""
    if found := _SYMBOL.fullmatch(word):
        prefix, base = found[1] or found[3] or found[5] or "", found[2] or found[4] or found[6]
        if base == "n" and prefix == "m":
            return (("mn", 1),), 1.0  # milli or mega: only the engineer knows
        by = 1e6 if base == "pa" and prefix == "m" else 1e9 if prefix == "g" else _PREFIXES[prefix]
        dims, size = _BASES[{"n": "newton", "pa": "pascal", "j": "joule"}[base.lower()]]
        return (dims, by * size) if not (prefix == "g" and base == "n") else None
    if word != "nm" and (found := _MOMENT.fullmatch(word)):  # "Nm", "kNm", "Nmm"
        return (("N", 1), ("mm", 1)), _PREFIXES[found[1]] * {"mm": 1.0, "cm": 10.0, "m": 1000.0}[found[3].lower()]
    if word in ("C", "F", "D", "d"):
        return (("soft", 1),), 1.0
    return _NAMES.get(word.lower())


def _powered(dims: Dims, size: float, power: int) -> tuple[Dims, float]:
    return tuple((name, n * power) for name, n in dims), size**power


def _product(a: tuple[Dims, float], b: tuple[Dims, float]) -> tuple[Dims, float]:
    total = dict(a[0])
    for name, n in b[0]:
        total[name] = total.get(name, 0) + n
    return tuple(sorted((name, n) for name, n in total.items() if n)), a[1] * b[1]


def _name_at(text: str, at: int, over: bool = False) -> tuple[tuple[Dims, float], int, bool] | None:
    """The name of a unit at a place, with its power, where it ends, and whether the power is written as one below nought ("cm^-1")."""
    square = _SQUARE.match(text, at)
    start = square.end() if square else at
    word = _WORD.match(text, start)
    if not word:
        return None
    end = word.end()
    if over and word[0] in ("s", "sec", "min", "h", "hr"):  # a speed's, and never a value's own
        return ((("s", 1),), {"s": 1.0, "sec": 1.0, "min": 60.0}.get(word[0], 3600.0)), end, False
    named = _atom(word[0])
    if named is None:
        return None
    lower = word[0].lower()
    if (forced := _FORCE_WORD.match(text, end)) and lower in ("pound", "pounds", "lb", "lbs", "kg", "kilogram", "kilograms", "tonne", "tonnes", "gram", "grams"):
        end = forced.end()
        named = named if lower[0] in "lp" else (_FORCE, _KGF * (named[1] if lower[0] in "kt" else 1e-3))
    power, below = 1, False
    if raised := _POWER.match(text, end):
        power, end = int(re.sub(r"\s", "", raised[1] or raised[2])), raised.end()
        below = power < 0
    if not square and text[end:end + 1].isalnum():
        return None
    return _powered(*named, power * (2 if square else 1)), end, below


def _unit_at(text: str, at: int) -> tuple[Unit, int] | None:
    """The unit written at a place, read to its end, and where that is; None where the words there are no unit."""
    if mark := re.compile(r"\"|''|'(?!\w*[A-Za-z])").match(text, at):
        name, end = (_LENGTH, 12 * _IN if mark[0] == "'" else _IN), mark.end()
        below = False
    elif sign := re.compile(r"°\s*(?:[CFK]\b)?|%|per\s?cent\b|[x×]?\s?[dD]\b", re.I).match(text, at):
        return Unit((("soft", 1),), 1.0, ((("soft", 1),), 1.0), sign[0]), sign.end()
    else:
        found = _name_at(text, at)
        if found is None:
            return None
        name, end, below = found
        if _no_inch(text, at):
            return None
    if below:
        return None
    total, first = name, name
    if name[0][0][0] in _MANY and (more := re.compile(r"\s+").match(text, end)) and (of := _unit_at(text, more.end())):  # "3 million psi" is no 3 psi
        return Unit(((text[at:of[1]].lower(), 1),), 1.0, first, text[at:of[1]]), of[1]
    while True:
        if over := _OVER.match(text, end):
            if (below_line := _name_at(text, over.end(), over=True)) and not _each_in(text, over.end()):
                total, end = _product(total, _powered(*below_line[0], -1)), below_line[1]
                continue
            rest = text[over.end():]
            if re.match(r"[\d.]", rest) and (not over["slash"] or first[0] == _FORCE and (later := _measured_next(text, over.end())) and later.dims == _LENGTH):
                stop = re.compile(r"[\d.]+\s*[^\s,;]*").match(text, over.end()).end()  # type: ignore[union-attr]  # "2 kN per 100 mm"
                return Unit(((text[at:stop].lower(), 1),), 1.0, first, text[at:stop], strip=first[0] == _FORCE), stop
            if over["slash"] and re.match(r"[A-Za-z]", rest) and not _PARTS.match(rest):  # "kN/foo": no unit known here, and not a kN
                stop = re.compile(r"[^\s,;)]*").match(text, over.end()).end()  # type: ignore[union-attr]
                return Unit(((text[at:stop].lower(), 1),), 1.0, first, text[at:stop]), stop
        if total[0] == _FORCE and (each := _EACH.match(text, end)) and (width := _name_at(text, each.end())) and width[0][0] == _LENGTH and not _each_in(text, each.end()) and not _PLACED.match(text, width[1]):
            total, end = _product(total, _powered(*width[0], -1)), width[1]
            continue
        if (joined := _TIMES.match(text, end)) and (more := _name_at(text, joined.end())):
            by_space, moment = joined[0].isspace(), {total[0], more[0][0]} == {_FORCE, _LENGTH}
            inch = re.match(r"in\b", text[joined.end():], re.I)
            if more[2] or moment and not (by_space and (inch or total[0] == _LENGTH and more[0][1] != _LB)):
                total, end = _product(total, more[0]), more[1]
                continue
        break
    if total[0] == _LENGTH and total[1] == 12 * _IN and (rest_of := re.compile(r"\s*-?\s*\d[\d./\s-]*(?:\"|''|in\b|inch(?:es)?\b)", re.I).match(text, end)):
        return Unit((("feet and inches", 1),), 1.0, first, text[at:rest_of.end()]), rest_of.end()  # "1 ft 6 in" is one length, and neither number alone
    return Unit(tuple(sorted(total[0])), total[1], first, text[at:end]), end


def _no_inch(text: str, at: int) -> bool:
    """Whether the word after a number is the "in" of "in the middle" and no inch; "in-lb" and "in^2" are inches by what is joined to them."""
    if not re.compile(r"in\b", re.I).match(text, at):
        return False
    joined = re.compile(r"\s*[-·*.]\s*").match(text, at + 2)
    return bool(_NO_INCH.match(text, at + 2)) and not (joined and _name_at(text, joined.end()))


def _each_in(text: str, at: int) -> bool:
    """Whether the word at a place is the "in" of "each in opposite directions" and no inch."""
    return bool(re.compile(r"\beach[\s-]+$", re.I).search(text, max(0, at - 12), at) and re.compile(r"in\b", re.I).match(text, at) and not _EACH_INCH.match(text, at + 2))


def _measured_next(text: str, at: int) -> Unit | None:
    number = _NUMBER.match(text, at)
    found = _unit_at(text, re.compile(r"\s*").match(text, number.end()).end()) if number else None  # type: ignore[union-attr]
    return found[0] if found else None


_PREFIX = re.compile(rf"\b({'|'.join(word for word in _PREFIX_WORDS if word)})[\s-]+(?=(?:{'|'.join(_BASES)})s?\b)", re.I)  # "giga pascals", "centi-metres"


def _tidy(text: str) -> str:
    """The message in one kind of each mark, its powers in plain digits; the case is kept. A line's end is marked "¦" and a tab "|", as a table's cells
    are, for the unit of a number is not looked for past them (`_unit_beside`)."""
    for marks, plain in (("“”„″", '"'), ("‘’′", "'"), ("∕⁄", "/"), ("µμ", "u"), ("º", "°"), ("‑", "-")):
        text = re.sub(f"[{marks}]", plain, text)
    text = re.sub(r"[⁻¹²³⁴]+", lambda m: "^" + m[0].translate(str.maketrans("⁻¹²³⁴", "-1234")), text)
    text = _PREFIX.sub(r"\1", text)
    text = re.sub(r"\s*(?:\r?\n|\r)\s*(?=(?:/|per\s)\s*[A-Za-z])", " ", text)  # "2 kN⏎per cm" is one phrase
    text = re.sub(r"\t", " | ", re.sub(r"\s*(?:\r?\n|\r)\s*", " ¦ ", text))
    return _clean(text)


def read_unit(text: str) -> Unit | None:
    """A unit given on its own; None where it is none known here."""
    tidy = _tidy(text)
    found = _unit_at(tidy, 0) if tidy else None
    if found is None:
        return None
    rest = tidy[found[1]:].strip(" ).")
    return found[0] if not rest or re.match(r"of\b|(?:per|/|each|an?)\s", rest, re.I) or _PARTS.match(rest.lstrip("/ ")) else None


_OF_PLIES = re.compile(r"\s+of\s+(?:(?:the|more|extra|new|-?\d+)(?:[\s-]*(?:°|deg(?:rees?)?))?[\s-]+){0,3}(?:pl(?:y|ies)|layers?|laminate|material|carbon|glass)\b", re.I)
_GAP = re.compile(r"\s*-?\s*[(\[]?\s*")
_LISTED = re.compile(rf"(?:\s*(?:,|/|;)\s*{_NUM})*\s*(?:,?\s*\b(?:and|or|to|through|by|then)\b|x|×|-|&|±|\+/-|,|/|;)\s*{_NUM}", re.I)
_TRIPLE = re.compile(rf"(?:\s*[x×]\s*{_NUM}){{2}}", re.I)
_DIVIDED = re.compile(r"\s*/\s*(?:2|4|8|16|32|64|128)(?![\d.])")
_FACTOR = re.compile(r"\b(?:factors?(?:\s+of(?:\s+safety)?)?|safety|FoS|SF|KDF|margin(?:\s+of)?)\s*(?:of|is|=|:)?\s*$", re.I)
_HEAD = re.compile(r"\bin\s+|[(\[]\s*|,\s*|\|\s*", re.I)
_A_NUMBER_BEFORE = re.compile(r"(?<![A-Za-z_\d.])[\d.]+\s*$")  # not the 11 of "E11 (GPa)"
_HEAD_TO = re.compile(rf"\s*[)\]]?\s*(?:(?:is|are|was|of|equals?|at)\b|=|:|[|¦])?\s*(?:{_NUM}\s*(?:,|and|or|to|/|\|)\s*)*$", re.I)


def _quoted(text: str, at: int) -> bool:
    """Whether the mark at a place closes a quotation: '20 kN and 5" is asked' is no 5 inches."""
    mark = text[at:at + 1]
    if mark not in "\"'" or not mark:
        return False
    before = text[:at]
    opened = len(re.findall(rf"(?:^|(?<=[\s(\[])){mark}(?=\S)", before))
    closed = len(re.findall(rf"(?<=[^\s\d]){mark}(?=$|[\s,.;:)\]])", before))
    return opened > closed


# A letter given a value of its own is a name and no unit: the G of "0.15⏎G (MPa): 1100", the t of "9 (t = 5)", the d of "9 - d 11".
_A_NAME_OF = re.compile(r"[A-Za-z]\d?")
_VALUE_NEXT = re.compile(rf"\s*(?:[=:≈]\s*(?:about\s+|~\s*)?(?={_NUM})|[(\[][^)\]]*[)\]]\s*[=:|]?\s*(?={_NUM})|\|?\s*(?={_NUM}))")
_ENDS = re.compile(r"\s*(?:$|[|¦)\],;:!?]|\.(?!\d)|(?:and|or|to|in|of|with|along|at|on|for|from|per|then|but|so|over|by|as)\b)", re.I)
_CLOSES = re.compile(r"\s*[)\]]")
_HEADS_NEXT = re.compile(rf"\s*[)\]]\s*[=:|]\s*{_NUM}")
_ORDINARY = r"(?:and|or|to|for|of|at|with|from|by|as|is|are|was|then|but|so|on|over|in|the|an?|all|both|each)"
_WEIGHTED = re.compile(rf"\s+(?!{_ORDINARY}\b)([A-Za-z]+)[\s-]+(?=(?:tonnes?|tons?|pounds?|lbs?|ounces?|t)\b)", re.I)  # "metric tonnes", "short tons": no plain tonne
_COINED = re.compile(r"\s*-?(?!\d)([^\s\d,;:.()\[\]|¦/]{1,12})\s*(?:/|\bper\b)\s*(?=[A-Za-z])", re.I)  # "te/m", "#/in": a unit by its form, whatever its name
# A fraction or a multiplier between a number and its unit belongs to the number: "6 hundredths of an inch", "1 1/2 in", "6½ kN/cm", "6 and a half kN".
_PARTLY = re.compile(
    r"\s*[½¼¾⅓⅔⅛⅜⅝⅞⅕⅖⅗⅘⅙⅚]|(?:\s+|-)\d+\s*/\s*(?:2|3|4|8|16|32|64|128)(?!\.?\d)|\s+and\s+(?:an?|one|three|two)[\s-]+(?:half|halves|third|quarter|eighth)s?\b"
    r"|[\s-]+(?:half|halves|(?:(?:twenty|thirty|sixty)[\s-])?(?:third|quarter|four?th|fifth|sixth|seventh|eighth|ninth|tenth|hundredth|sixteenth|second)s)\b"
    r"|[\s-]+(?:half|third|quarter|tenth|hundredth)\s+(?:of\s+)?an?\b|[\s-]+(?:thousandths?|millionths?)\s+of\s+an?\s+(?!in(?:ch)?\b)", re.I)


_LOADS = ("N", "load", "force")
_UNKNOWN_WORD = re.compile(  # after a load's number, a word as short as a unit's and none a sentence goes on with
    rf"\s+(?!(?i:{_ORDINARY}|per|via|how|who|why|if|or|not|now|max|min|net|due|say|can|may|has|had|will|we|it|my|our|its|per|run|set|get|use|ply|end|top|one|two|up|down|out|off|x|y|z)\b)"
    r"([A-Za-z]{1,3}(?![A-Za-z])|[A-Za-z]+[A-Z]\w*)")


_GIVEN = re.compile(rf"\s*[=:]\s*{_NUM}")


def _known(text: str, at: int) -> bool:
    """Whether what stands at a place is a force, a length, a load per width or a stress as a whole: "N/mm", and no "t / mm"."""
    found = _unit_at(text, at)
    return bool(found) and found[0].dims in (_FORCE, _LENGTH, _LINE, _STRESS)


_TENTH = re.compile(r"[-+]?((?:\d+(?:\.\d*)?|\.\d+))\s*[x×*·]\s*10")


def _is_name(text: str, at: int, end: int, apart: bool) -> bool:
    """Whether the letter at a place is the name of a value and no unit. `apart`: a line's end, a tab, a dash or a bracket stands between it and the number."""
    whole = text[at:end]
    if apart and _GIVEN.match(text, end) or re.match(r"[A-Za-z]\d?\s*/", whole) and _GIVEN.match(text, end) and not _known(text, at):
        return True  # "0.15⏎G / MPa: 1100", "0.15⏎N/mm: 250": the head of the next value
    if not _A_NAME_OF.fullmatch(whole):
        return False
    if _HEADS_NEXT.match(text, end) or re.match(rf"\s*[(\[][^)\]]*[)\]]\s*[=:|]\s*{_NUM}", text[end:]):  # "0.15 G (MPa): 1100"
        return True
    if given := _VALUE_NEXT.match(text, end):
        if apart:
            return True
        if text[end:given.end()].strip()[:1] in ("=", ":", "≈"):  # "0.15 G = 1100"; "100 N = 22.5 lbf" is one load said twice
            own, other = _unit_at(text, at), _measured_next(text, given.end())
            return not (own and other and own[0].dims == other.dims)
        return False
    return apart and not _ENDS.match(text, end)


def _unit_beside(text: str, end: int) -> tuple[Unit, int] | None:
    """The unit right after a number, also in brackets ("120 (kN/m)"), after a comma, or named after "in" ("120 in N/mm"). A line's end or a tab ends the
    number: past one, only a unit that stands there alone counts ("0.15 | mm")."""
    crossed = re.compile(r"\s*([|¦,])\s*").match(text, end)
    if crossed:
        at = crossed.end()
        found = _unit_at(text, at)
        if found is None or _is_name(text, at, found[1], True):
            return None
        if crossed[1] == "¦" and re.compile(rf"\s*\|\s*{_NUM}").match(text, found[1]):  # "0.15⏎G / MPa | 1100"
            return None
        if crossed[1] == "¦" and _A_NAME_OF.fullmatch(text[at:found[1]]) and not re.compile(r"\s*(?:$|¦|[.;])").match(text, found[1]):
            return None  # "0.15⏎G | MPa | 1100"
        plain = re.fullmatch(r"[a-z]+", text[at:found[1]], re.I) and not _SYMBOL.fullmatch(text[at:found[1]]) or text[at] in "\"'"
        return found if (_ENDS.match(text, found[1]) if crossed[1] == "," or plain else True) and not found[0].soft else None
    gap = _GAP.match(text, end)
    at = gap.end()  # type: ignore[union-attr]
    if _quoted(text, at):
        return None
    if found := _unit_at(text, at):
        bracket = any(mark in gap[0] for mark in "([")  # type: ignore[index]
        apart = bracket or gap[0].strip() == "-" and gap[0] != "-"  # type: ignore[index]
        if bracket and _HEADS_NEXT.match(text, found[1]):  # "Plate 2 (mm) = 3": the unit is the 3's, and the 2 a name
            return None
        if _is_name(text, at, found[1], apart) or bracket and _A_NAME_OF.fullmatch(text[at:found[1]]) and not _CLOSES.match(text, found[1]):
            return None
        return found
    if (named := re.compile(r"\s+in\s+").match(text, end)) and (found := _unit_at(text, named.end())) and {name for name, _ in found[0].dims} <= {"N", "mm"}:
        return found
    for known in (_WEIGHTED, _COINED):  # a unit by its form and none known here: it equals nothing, so it is asked for
        if odd := known.match(text, end):
            last = re.compile(r"[^\s,;:)\]|¦]+").match(text, odd.end())
            said = text[end:last.end() if last else odd.end()].strip()
            return Unit(((said.lower(), 1),), 1.0, (((said.lower(), 1),), 1.0), said), last.end() if last else odd.end()
    return None


_NAME_OVER = re.compile(r"(?<![\w/])[A-Za-z]\w*\s*/\s*")


def _headed(text: str, start: int) -> Unit | None:
    """The unit a heading gives the number at a place: "load (kN/cm): 2", "the load in kN/cm is 2", the head of its own column, or the cell before it."""
    before = text[:start]
    line = before.rfind("¦") + 1
    if line and "|" in text[line:(text + "¦").index("¦", line)] and (row := _in_column(text, start, line)):
        return row
    for named in _NAME_OVER.finditer(before, max(0, start - 60)):  # "t / mm: 0.15"
        over = _unit_at(before, named.end())
        if over and not over[0].soft and re.fullmatch(r"\s*[=:|]\s*", before[over[1]:]) and not _known(before, named.start()):
            return over[0]
    for head in _HEAD.finditer(before, max(0, start - 60)):
        if _A_NUMBER_BEFORE.search(before[:head.start()]):  # "10 (mm) 20": the bracket is the 10's
            continue
        found = _unit_at(before, head.end())
        if not found or found[0].soft or not _HEAD_TO.match(before, found[1]):
            continue
        if (not _CLOSES.match(before, found[1]) if head[0][0] in "([" else head[0][0] in "|,") and _A_NAME_OF.fullmatch(before[head.end():found[1]]):  # "| G | 1100", ", t = 5", "(t = 5)"
            continue
        if "¦" in before[found[1]:] and "|" in before[before.rfind("¦", 0, head.start()) + 1:found[1]]:  # the head of another column
            continue
        return found[0]
    return None


def _in_column(text: str, start: int, line: int) -> Unit | None:
    """The unit in brackets at the head of a number's own column, in the nearest line above with as many cells and no number of its own."""
    place, cells = text[line:start].count("|"), len(text[line:(text + "¦").index("¦", line)].split("|"))
    for above in reversed(text[:line - 1].split("¦")):
        heads = above.split("|")
        if len(heads) != cells:
            return None
        if (told := re.search(r"[(\[]\s*", heads[place])) and (found := _unit_at(heads[place], told.end())) and not found[0].soft and _CLOSES.match(heads[place], found[1]):
            return found[0]
    return None


def _may_be(unit: Unit | None, kinds: Iterable[Dims]) -> bool:
    """Whether a unit measures one of these kinds, or may: a weight, "t" or "k" stands for a force ("4.5 t/cm2"), and a unit not known here for anything."""
    if unit is None or unit.soft or unit.said == "":
        return False
    known = {"kg": "N", "t": "N", "ton": "N", "k": "N", "oz": "N", "mn": "N", "N": "N", "mm": "mm", "s": "s", "feet and inches": "mm"}
    return any(name not in known for name, _ in unit.dims) or tuple(sorted((known[name], n) for name, n in unit.dims)) in kinds


def _another_kind(unit: Unit, takes: str | None) -> bool:
    """Whether a unit measures some other known kind of value: "a load of 5, 30 mm wide" gives the 5 no millimetres."""
    return takes in _KINDS and unit.dims not in _KINDS[takes] and unit.dims in (_LENGTH, _FORCE, _LINE, _STRESS)


def places(value: Decimal, sentence: str, quote: str = "", takes: str | None = None, words: Mapping[str, int] | None = None) -> list[Place]:
    """Each place the message writes the number as a value of this kind, with its unit there. Where the step's own words hold the number, only
    those places count, and a unit is read on past their end. A number in a list takes the unit written after the last of it."""
    text, count = _tidy(sentence), takes == "count"
    plies: list[Place] = []
    found: list[tuple[int, Place]] = []
    for match in _NUMBER.finditer(text):
        number, start = number_of(match.group()), match.end()
        if number is not None and abs(number) != abs(value) and takes in _KINDS and (ten := _TENTH.match(match.group())) and Decimal(ten[1]) == abs(value):
            beside = _unit_beside(text, start)  # "6×10³ psi" given as 6
            found.append((match.start(), Place(Unit((("a part", 1),), 1.0, ((("a part", 1),), 1.0), "a part"), text[match.start():beside[1] if beside else start])))
            continue
        if number is None or abs(number) != abs(value):
            continue
        digits = match.group().lstrip("+-")
        if re.search(r"\d\s*/\s*$", text[:match.start()]) and _DIVIDED.fullmatch("/" + digits) or not count and (_DIVIDED.match(text, start)):
            stop = _DIVIDED.match(text, start).end() if _DIVIDED.match(text, start) else start  # type: ignore[union-attr]
            if beside := _unit_beside(text, stop):  # "3/8 in" writes no 3 and no 8 of anything
                begin = re.search(r"(?:\d+\s*/\s*)?$", text[:match.start()]).start()  # type: ignore[union-attr]
                found.append((match.start(), Place(Unit((("a part", 1),), 1.0, ((("a part", 1),), 1.0), ""), text[begin:beside[1]].strip())))
                continue
        if not count and takes in _KINDS and (part := _PARTLY.match(text, start)):  # the plan's number is a part of what is written, whatever its unit
            beside = _unit_beside(text, part.end()) or _unit_beside(text, re.compile(r"\s*(?:of\s+)?(?:an?\s+)?").match(text, part.end()).end() - 1)  # type: ignore[union-attr]
            found.append((match.start(), Place(Unit((("a part", 1),), 1.0, ((("a part", 1),), 1.0), "a part"), text[match.start():beside[1] if beside else part.end()].strip())))
            continue
        beside = _unit_beside(text, start)
        said = match.group() + text[start:beside[1]] if beside else digits
        if count and beside and _OF_PLIES.match(text, beside[1]):  # "2 mm of 0-degree plies": how thick, and never how many
            plies.append(Place(beside[0], said))
        unit, own = beside[0] if beside else None, bool(beside)
        if unit is None and not count and not _A_COUNT.match(text, start) and (listed := _TRIPLE.match(text, start) or _LISTED.match(text, start)):
            borrowed = _unit_beside(text, listed.end())
            if borrowed and not borrowed[0].soft and not _another_kind(borrowed[0], takes):
                unit, said = borrowed[0], f"{digits} {borrowed[0].said}"
        if unit is None and (headed := _headed(text, match.start())):
            unit, said = headed, f"{digits} {headed.said}"
        if unit is None and takes in _LOADS and not _A_COUNT.match(text, start) and (word := _UNKNOWN_WORD.match(text, start)):  # "6 foo": no unit known here, so ask
            unit, own = Unit(((word[1].lower(), 1),), 1.0, (((word[1].lower(), 1),), 1.0), word[1]), True
            said = f"{digits} {word[1]}"
        if unit is None and not count and (_A_COUNT.match(text, start) or _A_NAME.search(text[:match.start()]) or _FACTOR.search(text[:match.start()])):
            continue
        found.append((match.start(), Place(unit, said + (")" if "(" in said and ")" not in said else ""), own)))
    for word in (name for name, number in (words or {}).items() if number == value):
        for match in re.finditer(rf"(?<![\w-]){re.escape(word)}(?!\w)", text, re.I):
            beside = _unit_beside(text, match.end())
            if beside and _OF_PLIES.match(text, beside[1]):
                plies.append(Place(beside[0], text[match.start():beside[1]]))
            found.append((match.start(), Place(beside[0] if beside else None, text[match.start():beside[1] if beside else match.end()])))
    if plies:
        return plies
    words_of = [re.escape(word) for word in re.split(r"[\s|¦]+", _tidy(quote)) if word]  # a quote is copied with a space where the message has a line's end
    within = [m.span() for m in re.finditer(r"[\s|¦]+".join(words_of), text, re.I)] if words_of else []
    inside = [place for at, place in found if any(a <= at < b for a, b in within)]
    return inside or [place for _, place in found]


def _heads(text: str, given: Unit) -> bool:
    """Whether the message writes a unit apart from any number: "in N/mm: 120", "(mm)", "units: mm, N, MPa"."""
    return any((found := _unit_at(text, head.end())) and found[0].same(given) and not _A_NUMBER_BEFORE.search(text[:head.start()])
               for head in re.finditer(r"\bin\s+|[(\[:=|]\s*|,\s*|\bunits?\s+(?:are\s+|is\s+)?", text, re.I))


def unit_reason(value: Decimal | float, unit: str | None, sentence: str, *, quote: str = "", takes: str | None = None, words: Mapping[str, int] | None = None,
                strips: bool = False, read_in: Iterable[str] = _READ_IN) -> str | None:
    """Why a number's unit is not the one the message writes with it; None where it is, or where the message writes none.

    `unit`: the unit the engine will take, None for none. `quote`: the step's own words of the message. `takes`: the kind of value, where it is
    known ("N" a load per width, "force", "length", "stress", "modulus", or "count", which takes no unit); `words`: the counts written as words;
    `strips`: a force over a stated width ("30 kN per 100 mm") may be given as its force, for the planner keeps the width beside it;
    `read_in`: the units the planner reads a bare number in."""
    number = abs(value if isinstance(value, Decimal) else Decimal(repr(value)))
    given = None if unit is None or not str(unit).strip() else read_unit(str(unit))
    if unit is not None and str(unit).strip() and given is None or not number:
        return None
    at = places(number, sentence, quote, takes, words)
    if not at or all(place.unit is None for place in at):
        return None
    hard = [place for place in at if place.unit is not None and (given is not None or takes == "count" or not place.unit.soft)]
    told: list[Unit] = []
    if given is None and takes in _KINDS:  # a bare number is read in the unit its list or heading says, where that is the unit bare numbers are read in
        bare = [one for name in read_in if (one := read_unit(name))]
        told = [place.unit for place in at if place.unit and not place.beside and any(place.unit.same(one) for one in bare)]
        at = [Place(None, place.said) if not place.beside and place.unit in told else place for place in at]
        hard = [place for place in at if place.unit is not None and not place.unit.soft]
    every, wanted = all(place.unit is not None for place in at), _KINDS.get(takes or "", ())
    hard.sort(key=lambda place: place.unit is None or place.unit.dims not in wanted)  # the reason names the place that writes such a value, where one does
    if given is None:
        if not hard:
            return None
        if takes == "count" or all(not place.unit.soft for place in at if place.unit) and every:
            return None if takes == "count" and not every else _why(hard[0], None)
        wrong = next((place for place in hard if place.unit and _may_be(place.unit, wanted) and not any(place.unit.same(one) for one in told)), None)
        return _why(wrong, None) if wrong else None
    if any(place.unit is not None and (place.unit.same(given) or strips and place.unit.strip and place.unit.first == (given.dims, given.size)) for place in at):
        return None
    if every:
        return _why(hard[0], str(unit))
    if _heads(_tidy(sentence), given):
        return None
    wrong = next((place for place in hard if place.unit and (_may_be(place.unit, (given.dims,)) or place.unit.first == (given.dims, given.size))), None)
    return _why(wrong, str(unit)) if wrong else None


def _why(place: Place, unit: str | None) -> str:
    said = re.sub(r"\s*[|¦]\s*", " ", re.sub(r"(?<=[\d\s])um\b", "µm", place.said))
    return f"the sentence writes {said}, and the step gives it {'with no unit' if unit is None else f'in {unit}'}"


_WHY = re.compile(r"(?:^|: )the sentence writes (?P<said>.+?), and the step gives it (?:with no unit|in [^“”]+?)(?:: ask “(?P<ask>[^”]+)”)?$")
_ASKING = ": ask “{}”"  # what a planner adds to a reason to ask in its own words
_IN_WHICH = {_LENGTH: "in mm or in inches", _FORCE: "in N or in lbf", _LINE: "in N/mm or in lb/in", _STRESS: "in MPa or in ksi"}


def asked_as(reason: str | None, question: str) -> str | None:
    """A reason with the question its planner wants put to the engineer in place of the general one."""
    return None if reason is None else reason + _ASKING.format(question)


def unit_question(reasons: Iterable[str]) -> str | None:
    """What the engineer is asked where a value's unit is all that stands in the way of the plan; None where anything else does."""
    said: list[str] = []
    own: list[str] = []
    for reason in reasons:
        found = _WHY.search(reason)
        if not found:
            return None
        said.append(found["said"])
        own += [found["ask"]] if found["ask"] else []
    said = list(dict.fromkeys(said))
    if not said:
        return None
    text = _tidy(said[0])
    number = _NUMBER.match(text)
    beside = _unit_beside(text, number.end()) if number else None
    which = _IN_WHICH.get(beside[0].dims) if beside and len(said) == 1 else None
    named = " and ".join([", ".join(f"“{one}”" for one in said[:-1]), f"“{said[-1]}”"]) if len(said) > 1 else f"“{said[0]}”"
    if own:
        return f"Your message writes {named}. {' '.join(dict.fromkeys(own))}"
    return f"Your message writes {named}, and {'these units were' if len(said) > 1 else 'its unit was'} not kept in the plan. " + (
        f"What is the value {which}?" if which else "What are the values, each with its unit?" if len(said) > 1 else "What is the value, with its unit?")
