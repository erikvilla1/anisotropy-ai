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
from functools import lru_cache
from typing import NamedTuple

from anisotropy_engine.units import INCH, LBF

from .message_text import ends_at
from .proposals import _NUMBER, TEXTS_KEPT, number_of
from .repair_load import _A_COUNT, _A_NAME, _DOT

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
_CODE = re.compile(r"(?:[A-Z]{1,3}|Al|Ti)[\s-]?\d")  # a material's name: "D 2", "S355", "AL 7075"
_FILLER = r"(?:(?:one|each|every|linear|lineal|running|unit(?:\s+of)?|an?)\s+)*"
_OVER = re.compile(rf"(?P<slash>\s*/\s*)\(?\s*{_FILLER}|[\s-]+(?:per|for\s+(?:each|every))[\s-]+{_FILLER}", re.I)
_EACH = re.compile(r"[\s-]+(?:an?|each|every|for\s+an?|(?:to|on|over)\s+(?:the|each|every))[\s-]+(?:(?:linear|running)\s+)?", re.I)
_TIMES = re.compile(r"\s*[·⋅∙*×]\s*|\.(?!\s)|-|\s+")  # a stop or a hyphen joins two units only with no space at it: "4.5 kN - in tension"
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
    r"\.?\s*(?:$|[,;:)\]!?|¦]|\.(?!\d)|(?<=\s)(?:in|to|on)\b|[-\s]*\b(?:of|along|across|around|(?:(?:edge|overlap|bond|bondline|joint|seam|weld|plate|specimen|coupon|panel|strip|laminate)\s+)?(?:width|length)|wide|long)\b)", re.I)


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


@lru_cache(maxsize=8192)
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
        if (over := _OVER.match(text, end)) and not (total[0] == _LENGTH and _CODE.match(text, over.end())):  # "5 mm / D 2" is 5 mm, of that steel
            if (below_line := _name_at(text, over.end(), over=True)) and not _each_in(text, over.end()):
                total, end = _product(total, _powered(*below_line[0], -1)), below_line[1]
                continue
            rest = text[over.end():]
            if re.match(r"[\d.]", rest) and (not over["slash"] or first[0] == _FORCE and (later := _measured_next(text, over.end())) and later.dims == _LENGTH):
                stop = re.compile(r"[\d.]+\s*[^\s,;]*").match(text, over.end()).end()  # type: ignore[union-attr]  # "2 kN per 100 mm"
                return Unit(((text[at:stop].lower(), 1),), 1.0, first, text[at:stop], strip=first[0] == _FORCE), stop
            if over["slash"] and total[0] not in (_LENGTH, _STRESS) and re.match(r"[A-Za-z]", rest) and not _PARTS.match(rest):  # "kN/foo": no unit known here, and not a kN; "8 mm / steel" is 8 mm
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


_CSV = re.compile(r"(?:^|(?<=[\n\r]))[^\n\r]+")
_THOUSANDS = re.compile(r"\s*[-+]?\d{1,3}(?:,\d{3})+(?:\.\d+)?\s*[^\d,]*")


def _barred(line: re.Match[str]) -> str:
    """A line of cells between commas or semicolons, as a spreadsheet saves it ("t,mm,0.15"), with a bar between them."""
    row = line[0]
    for mark in (";", ","):
        inner = row.strip().rstrip(";,")
        if mark in inner and "|" not in row and not re.search(rf"{mark}\s", inner) and not (mark == "," and (";" in inner or _THOUSANDS.fullmatch(inner))):
            joined = re.findall(r"\d,\d+(?![\d])\.?", inner) if mark == "," else []
            if joined and re.search(r"[A-Za-z]", inner) and all(re.fullmatch(r"\d,\d{3}\.?", one) for one in joined):
                return row  # "E 70,000 MPa": the comma may be a thousands mark
            return row.replace(inner, inner.replace(mark, " | "))
    return row


@lru_cache(maxsize=TEXTS_KEPT)
def _tidy(text: str) -> str:
    """The message in one kind of each mark, its powers in plain digits; the case is kept. A line's end is marked "¦" and a tab "|", as a table's cells
    are, for the unit of a number is not looked for past them (`_unit_beside`)."""
    for marks, plain in (("“”„″", '"'), ("‘’′", "'"), ("∕⁄", "/"), ("µμ", "u"), ("º", "°"), ("‑", "-")):
        text = re.sub(f"[{marks}]", plain, text)
    text = re.sub(r"[⁻¹²³⁴]+", lambda m: "^" + m[0].translate(str.maketrans("⁻¹²³⁴", "-1234")), text)
    text = re.sub(r"(?<![\w*])(\*{1,3})(?=\S)([^*\n]*?\S)\1(?!\d)", r"\2", re.sub(r"\\[,;: ]|\$", " ", text).replace("`", ""))  # "**150** N/mm", "$150\,$N/mm"; "mm**2" is a power
    text = re.sub(r"[{<]\s*([^{}<>\d][^{}<>]{0,14})[}>]", r"(\1)", text)  # "t {mm}: 0.15"
    text = _PREFIX.sub(r"\1", _CSV.sub(_barred, text))
    text = re.sub(r"\s*(?:\r?\n|\r)\s*(?=(?:/|per\s)\s*[A-Za-z])", " ", text)  # "2 kN⏎per cm" is one phrase
    text = re.sub(r"(/|\bper)[^\S\n\r]*(?:\r?\n|\r)\s*(?=[A-Za-z])", r"\1 ", text)  # and so is "2 kN /⏎cm"
    text = re.sub(r"(?:^|(?<=[\n\r]))\t+(?=[^\t\n\r]*(?:[\n\r]|$))", "", text)  # an indent is no empty cell
    text = re.sub(r"\s*(?:\r?\n|\r)\s*", " ¦ ", text.replace("\t", " | "))
    text = re.sub(r"(/\s*(?:mm|cm|m|in|inch|ft))\s*/\s*unit\s+width\b", r"\1", text, flags=re.I)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", re.sub(r"[−–]", "-", text))  # one kind of minus and no thousands separators
    text = re.sub(r"(?<=[A-Za-z])\.\s+(?=[A-Za-z]\d?\s*[=:])", " ; ", text)  # "4500 N. m = 3" writes no N m
    return _DOT.sub("", re.sub(r"\s+", " ", text)).strip()


def read_unit(text: str) -> Unit | None:
    """A unit given on its own; None where it is none known here."""
    tidy = _tidy(text)
    found = _unit_at(tidy, 0) if tidy else None
    if found is None:
        return None
    rest = tidy[found[1]:].strip(" ).")
    return found[0] if not rest or re.match(r"of\b|(?:per|/|each|an?)\s", rest, re.I) or _PARTS.match(rest.lstrip("/ ")) else None


_OF_PLIES = re.compile(r"\s+of\s+(?:(?:the|more|extra|new|-?\d+)(?:[\s-]*(?:°|deg(?:rees?)?))?[\s-]+){0,3}(?:pl(?:y|ies)|layers?|laminate|material|carbon|glass)\b", re.I)
_GAP = re.compile(r"\s*(?:-|#(?=\s)|//)?\s*[(\[]?\s*")
_NO_ITEM = r"(?!\s*\d{1,2}[.)]\s+(?:[^\W\d]|[(\[*|]))"  # the "2." of "0.15; 2. G (MPa): 1100" numbers the next line and is no value
_ITEM = r"(?:\(?(?:\d{1,2}|[a-zA-Z])[.)]\s+|[-*•+]+\s*)"
_LISTED = re.compile(rf"(?:\s*(?:,|/|;){_NO_ITEM}\s*{_NUM})*\s*(?:,?\s*\b(?:and|or|to|through|by|then)\b|x|×|-|&|±|\+/-|/|[,;]{_NO_ITEM})\s*{_NUM}", re.I)
_TRIPLE = re.compile(rf"(?:\s*[x×]\s*{_NUM}){{2}}", re.I)
_DIVIDED = re.compile(r"\s*/\s*(?:2|4|8|16|32|64|128)(?![\d.])")
_FACTOR = re.compile(r"\b(?:factors?(?:\s+of(?:\s+safety)?)?|safety|FoS|SF|KDF|margin(?:\s+of)?)\s*(?:of|is|=|:)?\s*$", re.I)
_HEAD = re.compile(r"\bin\s+|\s*/\s*[(\[]\s*|[(\[]\s*(?:in\s+(?=[A-Za-z]))?|,\s*(?:in\s+(?=[A-Za-z(\[]))?|\|\s*|\s*/\s*", re.I)
_MARK = r"(?:[:=≈~|¦→]|-(?=\s)|:=|[-=]>|\.{2,}|…|\b(?:is|are|was|of|equals?|at)\b)"
_A_NUMBER_BEFORE = re.compile(r"(?<![A-Za-z_\d.])[\d.]+\s*$")  # not the 11 of "E11 (GPa)"
_A_ITEM = re.compile(_ITEM)
_AN_ITEM_BEFORE = re.compile(rf"(?:^|[¦|;,.])\s*{_ITEM}$")  # nor the "2." that numbers a line
_IN_A_NAME = re.compile(r"[^\W\d][A-Za-z]*\s+\d\s*$")  # "Plate 2"
_MARKED = re.compile(rf"\s*[)\]]?\s*{_MARK}", re.I)
_HEAD_TO = re.compile(rf"\s*[)\]]?\s*(?:{_MARK}\s*){{0,2}}(?:{_NUM}\s*(?:,|and|or|to|/|\|)\s*)*$", re.I)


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
    r"|[\s-]+(?:half|third|quarter|tenth|hundredth)\s+(?:of\s+)?an?\b|\s+times\s+(?=[\d.])|[\s-]+(?:thousandths?|millionths?)\s+of\s+an?\s+(?!in(?:ch)?\b)", re.I)


_LOADS = ("N", "load", "force")
_UNKNOWN_WORD = re.compile(  # after a load's number, a word as short as a unit's and none a sentence goes on with
    rf"\s+(?!(?i:{_ORDINARY}|per|via|how|who|why|if|or|not|now|max|min|net|due|say|can|may|has|had|will|we|it|my|our|its|per|run|set|get|use|ply|end|top|one|two|up|down|out|off|far|ok|any|see|dir|no|yes|yet|too|mid|via|rms|x|y|z)\b)"
    r"([A-Za-z]{1,3}(?![A-Za-z])|[A-Za-z]+[A-Z]\w*)")


# A name with a unit of its own and a value after it is the head of that value, in any of the ways a list is written: "G / MPa: 1100",
# "G (MPa) = 1100", "Glue modulus, MPa: 1100", "G in MPa 1100", "G | MPa | 1100".
_JOINT = re.compile(r"\s*/\s*[(\[]\s*|\s*[(\[]\s*(?:in\s+(?=[A-Za-z]))?|\s*/\s*|\s*,\s*(?:in\s+(?=[A-Za-z(\[]))?|\s*\|\s*|\s+in\s+|\s+", re.I)
_TITLE = re.compile(rf"{_ITEM}?([^\W\d][\w.'*^-]*)(?:\s+[\w.'*^-]+){{0,4}}")
_ITS_VALUE = re.compile(rf"\s*[)\]]?[*_]*\s*(?P<marks>(?:{_MARK}[*_]*\s*){{0,2}})(?:(?<!¦ )|(?!\d{{1,2}}[.)]\s+[^¦\d]*\d))(?P<value>{_NUM})", re.I)
_VALUE_ENDS = re.compile(r"\s*(?:$|[¦|;,.)])")
_UNIT_FIRST = re.compile(rf"{_ITEM}?[(\[]\s*")  # "(mm) t: 0.15"
_ITS_NAME = re.compile(r"\s*[)\]]\s*[^\W\d][\w.'-]*(?:\s+[\w.'-]+){0,4}\s*[:=]\s*")


def _titles(text: str, at: int, begin: int, apart: str) -> bool:
    """Whether the words at a place are the head of the next value and so no unit of the number before them, which begins at `begin`. `apart`: the
    mark between the two, "" where there is none. Where the head may also be a unit ("N/mm: 250", "te/m: 3"), only the layout tells: a mark
    between, a list whose number before has such a head itself, or a value that stands alone."""
    if apart and (first := _UNIT_FIRST.match(text, at)) and (unit := _unit_at(text, first.end())) and (name := _ITS_NAME.match(text, unit[1])):
        return bool(re.compile(_NUM).match(text, name.end()))
    if apart and (item := _A_ITEM.match(text, at)):
        at = item.end()
    whole = _unit_at(text, at)
    for joint in _JOINT.finditer(text, at, at + 70):
        title = _TITLE.fullmatch(text, at, joint.start())
        if not title:
            if joint.start() > at:
                return False
            continue
        unit = _unit_at(text, joint.end())
        if not unit or unit[0].soft or not (value := _ITS_VALUE.match(text, unit[1])):
            continue
        if not apart and "/" not in joint[0] and _A_NAME_OF.fullmatch(text[joint.end():unit[1]]) and not _CLOSES.match(text, unit[1]):
            continue  # "4500 N, t = 2 mm": the t is the next value's name, and no head "N, in tonnes"
        alone, marks = value[0].endswith(".") or bool(_VALUE_ENDS.match(text, value.end())), value["marks"].strip()
        spans = bool(whole and whole[1] > joint.start() and not whole[0].soft) and not (re.search(r"[(\[]", joint[0]) and _CLOSES.match(text, unit[1]))  # "N/mm": a name and its unit, or one unit
        name, slash = title[1], joint[0].strip() == "/"
        named = _atom(name) is None or ("soft", 1) in _atom(name)[0]  # type: ignore[index]  # no unit's name; "diameter" is a name here
        if spans or slash and not named and len(name) > 1:
            told = _measured_next(text, value.start("value"))
            if whole and told and told.dims == whole[0].dims and not told.same(whole[0]):  # "5 N/mm = 28.6 lb/in" is one load said twice
                return False
            if apart and (marks and alone or (marks or alone) and _A_NAME_OF.fullmatch(name)) and (marks != "¦" or _headed(text, begin) is not None):
                return True
            return bool(_A_NAME_OF.fullmatch(name) and marks) and _headed(text, begin) is not None
        if apart:
            return bool(marks) or not joint[0].isspace() or named or len(name) == 1
        if not named and (len(name) > 1 or text[at:joint.start()] != name):  # "25 m glue (mm): 5" is 25 m
            return False
        if slash and unit[0].dims == _LENGTH:  # "2 te/m: 3 bolts"
            return bool(marks) and (alone or "=" in marks or _headed(text, begin) is not None)
        return not joint[0].isspace() or bool(marks)
    return False


def _is_name(text: str, at: int, end: int, apart: bool) -> bool:
    """Whether the letter at a place is the name of a value and no unit. `apart`: a line's end, a tab, a dash or a bracket stands between it and the number."""
    if not _A_NAME_OF.fullmatch(text[at:end]):
        return False
    if given := _VALUE_NEXT.match(text, end):
        if apart:
            return True
        if text[end:given.end()].strip()[:1] in ("=", ":", "≈"):  # "0.15 G = 1100"; "100 N = 22.5 lbf" is one load said twice
            own, other = _unit_at(text, at), _measured_next(text, given.end())
            return not (own and other and own[0].dims == other.dims)
        return False
    return apart and not _ENDS.match(text, end)


def _named_in(text: str, end: int) -> tuple[Unit, int] | None:
    """The unit a number is said to be in: "25 in mm", "250, in N/mm". "5 in lb" may be a moment."""
    named = re.compile(r"\s*,?\s+in\s+", re.I).match(text, end)
    found = _unit_at(text, named.end()) if named else None
    if not found or found[0].dims not in (_LENGTH, _LINE, _STRESS, _FORCE) or found[0].dims == _FORCE and found[0].size == _LB:
        return None
    word = text[named.end():found[1]]  # type: ignore[union-attr]
    return found if len(word) > 1 or _ENDS.match(text, found[1]) and not _VALUE_NEXT.match(text, found[1]) else None


@lru_cache(maxsize=8192)
def _unit_beside(text: str, end: int, begin: int | None = None) -> tuple[Unit, int] | None:
    """The unit right after a number, also in brackets ("120 (kN/m)"), after a comma, or named after "in" ("120 in N/mm"). A line's end or a tab ends the
    number: past one, only a unit that stands there alone counts ("0.15 | mm"). `begin`: where the number begins."""
    begin = end if begin is None else begin
    if named := _named_in(text, end):
        return named
    crossed = re.compile(r"\s*([|¦,])\s*").match(text, end)
    if crossed:
        at = crossed.end()
        if _titles(text, at, begin, crossed[1]):
            return None
        found = _unit_at(text, at)
        if found is None or _is_name(text, at, found[1], True):
            return None
        if crossed[1] == "¦" and _A_NAME_OF.fullmatch(text[at:found[1]]) and not re.compile(r"\s*(?:$|¦|[.;])").match(text, found[1]):
            return None  # "0.15⏎G | MPa | 1100"
        plain = re.fullmatch(r"[a-z]+", text[at:found[1]], re.I) and not _SYMBOL.fullmatch(text[at:found[1]]) or text[at] in "\"'"
        return found if (_PLAIN.match(text, at) or not plain and crossed[1] != "," or _ENDS.match(text, found[1])) and not found[0].soft else None
    gap = _GAP.match(text, end)
    at = gap.end()  # type: ignore[union-attr]
    if _quoted(text, at) or _titles(text, at, begin, "." if text[end - 1:end] == "." and gap[0] else "-" if gap[0].strip() == "-" and gap[0] != "-" else ""):  # type: ignore[index]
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


_PLAIN = re.compile(r"(?:mm|cm|um|mils?|inch(?:es)?|microns?|[kMGm]?Pa|[kM]N|[kmM]?psi|ksi|[mM]si|lbs?f?|kips?|N(?=\s?(?:/|per\b))|m(?=\s*[:=])|in(?=\s*[:=]))(?![A-Za-z])")
_PLAIN_TO = re.compile(rf"\s*(?:{_MARK}\s*){{0,2}}$")


def _plain_head(text: str, start: int, takes: str | None) -> Unit | None:
    """The unit that ends a heading with no mark before it: "Load kN/cm: 2", "Overlap mm 25"."""
    before = text[:start]
    for gap in re.finditer(r"(?<=[\w)\].'])\s+(?=[A-Za-z])", before[-60:]):
        at = max(0, len(before) - 60) + gap.end()
        if _PLAIN.match(text, at) and (found := _unit_at(text, at)) and found[1] <= start and _PLAIN_TO.match(before, found[1]) and not _after_number(before[:at], True):
            return found[0] if found[0].dims in _KINDS.get(takes or "", ()) else None
    return None


def _after_number(before: str, names: bool = False) -> bool:
    """Whether the words before a unit end in a number, whose unit it then is. `names`: a number in a name ("Plate 2") does not count."""
    return bool(_A_NUMBER_BEFORE.search(before)) and not _AN_ITEM_BEFORE.search(before) and not (names and _IN_A_NAME.search(before))


def _slashed(before: str, slash: re.Match[str], unit: Unit, end: int, takes: str | None) -> Unit | None:
    """The unit of a heading with a slash: the mm of "t / mm", but the whole of "Load kN/cm", and an unknown one for a load's "Load te/m"."""
    word = re.compile(r"[^\s|¦,;:()\[\]/]+$").search(before[:slash.start()])
    if not word or word[0][0].isdigit() and not ends_at(_IN_A_NAME, before, word.end()) or _after_number(before[:word.start()], True) and not (_atom(word[0]) is None or ("soft", 1) in _atom(word[0])[0]):  # type: ignore[index]
        return None
    if re.search(r"[(\[]", slash[0]):
        return unit if _CLOSES.match(before, end) else None
    kinds, whole = _KINDS.get(takes or "", ()), _unit_at(before, word.start())
    if whole and whole[1] >= end and not whole[0].soft:  # "Bolt diameter / mm" is no diameter
        return unit if _A_NAME_OF.fullmatch(word[0]) and unit.dims in kinds and whole[0].dims not in kinds else whole[0]
    if takes in _LOADS and unit.dims == _LENGTH:
        said = before[word.start():end]
        return Unit(((said.lower(), 1),), 1.0, (((said.lower(), 1),), 1.0), said)
    return unit


def _headed(text: str, start: int, takes: str | None = None) -> Unit | None:
    """The unit a heading gives the number at a place: "load (kN/cm): 2", "load / (kN/cm): 2", "the load in kN/cm is 2", the head of its own column, or
    the cell before it."""
    before = text[:start]
    line = before.rfind("¦") + 1
    row_of = _row(text[line:(text + "¦").index("¦", line)].rstrip(" ,;"))
    if line and len(row_of) > 1 and (row := _in_column(text, start, line)):
        return row
    for head in _HEAD.finditer(before, max(0, start - 60)):
        found = _unit_at(before, head.end())
        if found and _after_number(before[:head.start()], bool(_MARKED.match(before, found[1]))):  # "10 (mm) 20": the bracket is the 10's
            continue
        if found and not found[0].soft and re.search(r"[(\[]", head[0]) and (name := _ITS_NAME.match(before, found[1])) and name.end() == len(before):  # "(mm) t: 0.15"
            return found[0]
        if found and "/" not in head[0] and takes in _KINDS and found[0].dims not in _KINDS[takes] and re.match(r"[A-Za-z]\d?\s*/", before[head.end():]):
            continue  # "| T / N/mm |": the slash comes next
        if not found or found[0].soft or not _HEAD_TO.match(before, found[1]):
            continue
        if "/" in head[0]:
            if (unit := _slashed(before, head, *found, takes)) and not _of_a_row(before, head.start(), found[1], len(row_of)):
                return unit
            continue
        if (not _CLOSES.match(before, found[1]) if head[0][0] in "([" else head[0][0] in "|,") and _A_NAME_OF.fullmatch(before[head.end():found[1]]) and not (takes == "length" and found[0].said == "m"):  # "| G | 1100", ", t = 5", "(t = 5)"
            continue
        if _of_a_row(before, head.start(), found[1], len(row_of)):
            continue
        return found[0]
    return _plain_head(text, start, takes)


def _cells(line: str) -> list[str]:
    """The cells of a line: between bars, or, in a row of numbers or of heads, between semicolons or commas."""
    return next((line.split(mark) for mark in "|;," if mark in line), [line])


def _row(line: str) -> list[str]:
    """The cells of a number's own line; one where it is no row of a table: "0.15; G (MPa)"."""
    cells = _cells(line)
    return cells if "|" in line or not any(re.search(r"[A-Za-z]", re.sub(r"\d[eE][-+]?\d", "", one)) for one in cells[1:]) else [line]


def _of_a_row(before: str, head: int, end: int, cells: int) -> bool:
    """Whether a unit in a line above the number is the head of another column."""
    if "¦" not in before[end:]:
        return False
    line = before[before.rfind("¦", 0, head) + 1:(before + "¦").index("¦", end)]
    return "|" in line or cells > 1 and len(_cells(line)) == cells and not line.rstrip().endswith(":")


def _in_column(text: str, start: int, line: int) -> Unit | None:
    """The unit at the head of a number's own column, after the name ("t (mm)", "t / mm", "t, mm", "t in mm") or in a row of units, in the nearest
    line above with as many cells and no number of its own."""
    row = text[line:(text + "¦").index("¦", line)].rstrip(" ,;")
    mark = next((mark for mark in "|;," if mark in row), "|")
    place, cells = text[line:start].count(mark), len(row.split(mark))
    if re.search(r"[A-Za-z]", re.sub(r"[eE][-+]?\d", "", row.split(mark)[place])):  # the cell holds more than its number
        return None
    for above in reversed(text[:line - 1].split("¦")):
        heads = above.split(mark)
        if len(heads) != cells:
            return None
        head = heads[place].strip()
        if re.match(r"[-+]?[\d.]", head):
            continue
        units = [found for one in heads if (found := read_unit(one.strip(" ()[]")))]
        if len(units) > 1 and not any(one.soft for one in units) and all(read_unit(one.strip(" ()[]")) or not re.search(r"\w", one) for one in heads) and any(len(one.said) > 1 for one in units):
            return read_unit(head.strip("()[]"))
        for joint in _JOINT.finditer(head):
            if (found := _unit_at(head, joint.end())) and not found[0].soft and re.fullmatch(r"\s*[)\]]?\s*[:=]?\s*", head[found[1]:]) and (joint[0].strip() or len(found[0].said) > 1):
                if joint[0].strip() == "/" and (whole := _unit_at(head, 0)) and whole[1] >= found[1] and not _A_NAME_OF.fullmatch(re.match(r"\w*", head)[0]):  # type: ignore[index]
                    return whole[0]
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


_A_TOP, _WHOLE_TOP = re.compile(r"\d\s*/\s*$"), re.compile(r"\d+\s*/\s*$")  # the 3 of "3/8", before its 8
_TENTH = re.compile(r"[-+]?((?:\d+(?:\.\d*)?|\.\d+))\s*[x×*·]\s*10")  # "6×10³ psi"


@lru_cache(maxsize=64)
def _numbers_of(text: str) -> tuple[tuple[re.Match[str], Decimal | None, Decimal | None], ...]:
    """Each number a text writes, with its size, and the 6 of a "6×10³"."""
    return tuple((match, None if (number := number_of(match.group())) is None else abs(number), Decimal(ten[1]) if (ten := _TENTH.match(match.group())) else None)
                 for match in _NUMBER.finditer(text))


@lru_cache(maxsize=256)
def _quoted_at(text: str, quote: str) -> tuple[tuple[int, int], ...]:
    """Where the message, as tidied, has a quote of it, which is copied with a space where the message has a line's end."""
    words = [re.escape(word) for word in re.split(r"[\s|¦]+", _tidy(quote)) if word]
    return tuple(m.span() for m in re.finditer(r"[\s|¦]+".join(words), text, re.I)) if words else ()


def places(value: Decimal, sentence: str, quote: str = "", takes: str | None = None, words: Mapping[str, int] | None = None) -> list[Place]:
    """Each place the message writes the number as a value of this kind, with its unit there. Where the step's own words hold the number, only
    those places count, and a unit is read on past their end. A number in a list takes the unit written after the last of it."""
    text, count = _tidy(sentence), takes == "count"
    plies: list[Place] = []
    found: list[tuple[int, Place]] = []
    size = abs(value)
    for match, number, tenth in _numbers_of(text):
        if number is not None and number != size and tenth != size:
            continue
        start = match.end()
        if number is not None and number != size and takes in _KINDS and tenth == size:
            beside = _unit_beside(text, start)  # "6×10³ psi" given as 6
            found.append((match.start(), Place(Unit((("a part", 1),), 1.0, ((("a part", 1),), 1.0), "a part"), text[match.start():beside[1] if beside else start])))
            continue
        if number is None or number != size or text[match.start() - 1:match.start()] == "^":  # a power is no value
            continue
        digits = match.group().lstrip("+-")
        if ends_at(_A_TOP, text, match.start()) and _DIVIDED.fullmatch("/" + digits) or not count and (_DIVIDED.match(text, start)):
            stop = _DIVIDED.match(text, start).end() if _DIVIDED.match(text, start) else start  # type: ignore[union-attr]
            if beside := _unit_beside(text, stop):  # "3/8 in" writes no 3 and no 8 of anything
                begin = top.start() if (top := ends_at(_WHOLE_TOP, text, match.start())) else match.start()
                found.append((match.start(), Place(Unit((("a part", 1),), 1.0, ((("a part", 1),), 1.0), ""), text[begin:beside[1]].strip())))
                continue
        if not count and takes in _KINDS and (part := _PARTLY.match(text, start)):  # the plan's number is a part of what is written, whatever its unit
            beside = _unit_beside(text, part.end()) or _unit_beside(text, re.compile(r"\s*(?:of\s+)?(?:an?\s+)?").match(text, part.end()).end() - 1)  # type: ignore[union-attr]
            found.append((match.start(), Place(Unit((("a part", 1),), 1.0, ((("a part", 1),), 1.0), "a part"), text[match.start():beside[1] if beside else part.end()].strip())))
            continue
        beside = _unit_beside(text, start, match.start())
        said = match.group() + text[start:beside[1]] if beside else digits
        if count and beside and _OF_PLIES.match(text, beside[1]):  # "2 mm of 0-degree plies": how thick, and never how many
            plies.append(Place(beside[0], said))
        unit, own = beside[0] if beside else None, bool(beside)
        if unit is None and not count and not _A_COUNT.match(text, start) and (listed := _TRIPLE.match(text, start) or _LISTED.match(text, start)):
            borrowed = _unit_beside(text, listed.end())
            if borrowed and not borrowed[0].soft and not _another_kind(borrowed[0], takes):
                unit, said = borrowed[0], f"{digits} {borrowed[0].said}"
        if unit is None and (headed := _headed(text, match.start(), takes)):
            unit, said = headed, f"{digits} {headed.said}"
        if unit is None and takes in _LOADS and not _A_COUNT.match(text, start) and not match.group().endswith(".") and (word := _UNKNOWN_WORD.match(text, start)):  # "6 foo": no unit known here, so ask
            unit, own = Unit(((word[1].lower(), 1),), 1.0, (((word[1].lower(), 1),), 1.0), word[1]), True
            said = f"{digits} {word[1]}"
        if unit is None and not count and (_A_COUNT.match(text, start) or ends_at(_A_NAME, text, match.start()) or ends_at(_FACTOR, text, match.start())):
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
    numbered = re.compile(r"(?:^|[¦;|])\s*\(?$")
    if values := [one for one in found if not (ends_at(numbered, text, one[0]) and re.compile(r"\d{1,2}[.)]\s+[^¦\d][^¦\d]*¦?\s*\d").match(text, one[0]))]:  # the "2." before a line
        found = values
    within = _quoted_at(text, quote)
    inside = [place for at, place in found if any(a <= at < b for a, b in within)]
    return inside or [place for _, place in found]


def _heads(text: str, given: Unit) -> bool:
    """Whether the message writes a unit apart from any number: "in N/mm: 120", "(mm)", "units: mm, N, MPa"."""
    return any((found := _unit_at(text, head.end())) and found[0].same(given) and not ends_at(_A_NUMBER_BEFORE, text, head.start())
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
