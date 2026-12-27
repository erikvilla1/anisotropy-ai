"""A value the sentence fixes by arithmetic on values it writes, on a joint's description (ADR-0207 amendment 3).

"Each sheet is 150 mm long and the specimen measures 275 mm end to end" fixes the overlap, and "stressed to 90 MPa" the load of a plate whose
thickness is written. The model never does the sum: it writes the working in place of the value, "=150 mm + 150 mm - 275 mm", each number with
the unit the sentence writes beside it. This module reads the working by a small grammar of its own (nothing is ever run as code), holds every
number and unit in it to the sentence, works it in SI with its dimensions, and refuses one whose result is no length, load or stress where the
path takes one. The step's line shows the working with its result, so the engineer sees where the value came from before relying on it.

    value   = "=" sum
    sum     = product (("+" | "-") product)*
    product = power (("*" | "/") power)*
    power   = ["-"] atom ["^" whole number]
    atom    = number [unit] | "pi" | "(" sum ")" | "sqrt" "(" sum ")" | ("sin" | "cos" | "tan") "(" sum ")" | "plies" "(" layup ")" | "ceil" "(" sum ")"

1, 2 and 4 need not be written (a half, both sides, a circle's area); any other number must be, in digits or in words, and a working of nothing
else is none. A unit is the one the sentence gives that number: beside it, at the end of its list ("9, 6 and 5 kN"), or over its column. An angle has
its degrees. "ceil" is the least whole number that is enough, where the sentence asks for one: the fewest plies that make a stiffness. One number alone is no working: it is a value to copy, held to the sentence as every copied value is (`plain_value`).
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from fractions import Fraction
from typing import Any

from anisotropy_engine.layup_text import layup_angles
from anisotropy_engine.units import DEG_F, FOOT, INCH, LBF, UNITS

from .planner import decimal_points
from .proposals import _NUMBER, lost_sign, number_of, unit_named
from .written_layup import layup_written

Dims = tuple[Fraction, Fraction, Fraction]  # powers of force, length and temperature
NONE: Dims = (Fraction(0), Fraction(0), Fraction(0))
_of = lambda *powers: tuple(Fraction(p) for p in powers)  # noqa: E731
_DIMENSION = {"pressure": _of(1, -2, 0), "length": _of(0, 1, 0), "force_per_length": _of(1, -1, 0), "temperature_change": _of(0, 0, 1), "expansion": _of(0, 0, -1)}
# what each kind of value is, and the unit its result is given in where the plan names none: metric, then inch-pound
KINDS: dict[str, tuple[Dims, str | None, str | None]] = {
    "length": (_of(0, 1, 0), "mm", "in"), "modulus": (_of(1, -2, 0), "GPa", "Msi"), "stress": (_of(1, -2, 0), "MPa", "ksi"), "N": (_of(1, -1, 0), "N/mm", "lb/in"),
    "force": (_of(1, 0, 0), "N", "lb"), "alpha": (_of(0, 0, -1), "1/degC", "1/degF"), "delta_T": (_of(0, 0, 1), "degC", "degF"),
    **{kind: (NONE, None, None) for kind in ("strain", "ratio", "share", "portion", "poisson", "count", "times")}}
SAID = {_of(0, 1, 0): "a length", _of(1, -2, 0): "a stress", _of(1, -1, 0): "a load per unit width", _of(1, 0, 0): "a force", _of(0, 2, 0): "an area", _of(0, 0, 1): "a temperature change",
        _of(0, 0, -1): "a thermal expansion", NONE: "a plain number"}
_BASE: dict[str, tuple[float, Dims]] = {
    **{name.lower(): (factor, _DIMENSION[dimension]) for name, (dimension, factor) in UNITS.items() if dimension in ("pressure", "length") and name != "m"}, "m": (1.0, _of(0, 1, 0)),
    **dict.fromkeys(("inch", "inches", '"', "in."), (INCH, _of(0, 1, 0))), **dict.fromkeys(("ft", "foot", "feet", "'"), (FOOT, _of(0, 1, 0))),
    **dict.fromkeys(("millimetre", "millimetres", "millimeter", "millimeters"), (1e-3, _of(0, 1, 0))), **dict.fromkeys(("metre", "metres", "meter", "meters"), (1.0, _of(0, 1, 0))),
    **dict.fromkeys(("mil", "mils", "thou"), (INCH / 1000, _of(0, 1, 0))), **dict.fromkeys(("um", "µm", "μm", "micron", "microns"), (1e-6, _of(0, 1, 0))),
    **dict.fromkeys(("n", "newton", "newtons"), (1.0, _of(1, 0, 0))), "kn": (1e3, _of(1, 0, 0)), **dict.fromkeys(("lb", "lbs", "lbf", "pound", "pounds"), (LBF, _of(1, 0, 0))),
    **dict.fromkeys(("kip", "kips"), (1e3 * LBF, _of(1, 0, 0))), "bar": (1e5, _of(1, -2, 0)), "atm": (101325.0, _of(1, -2, 0)), **dict.fromkeys(("pli",), (LBF / INCH, _of(1, -1, 0))),
    **dict.fromkeys(("%", "percent"), (0.01, NONE)), **dict.fromkeys(("microstrain", "microstrains", "ustrain", "µε", "με", "µϵ", "μϵ", "µe", "μe"), (1e-6, NONE)),
    **dict.fromkeys(("deg", "degree", "degrees", "°"), (math.pi / 180, NONE)), **dict.fromkeys(("rad", "radian", "radians"), (1.0, NONE)), **dict.fromkeys(("°c", "degc", "k"), (1.0, _of(0, 0, 1))), **dict.fromkeys(("°f", "degf"), (DEG_F, _of(0, 0, 1)))}
_ENGINE = {**{name: (factor, _DIMENSION[dimension]) for name, (dimension, factor) in UNITS.items() if dimension in _DIMENSION},
           "N": (1.0, _of(1, 0, 0)), "kN": (1e3, _of(1, 0, 0)), "lb": (LBF, _of(1, 0, 0)), "kip": (1e3 * LBF, _of(1, 0, 0)), "%": (0.01, NONE)}
_WORD = r"(?:°\s*[cfCF]\b|[%\"'°]|[a-zA-Zµμ][a-zA-Zµμεϵ]*)"
_UNIT = re.compile(rf"\s*-?\s*({_WORD}(?:\s*\^\s*[234])?(?:\s*/\s*{_WORD}(?:\s*\^\s*[234])?)?)")
_NAMES = frozenset({"pi", "sqrt", "sin", "cos", "tan", "plies", "ceil"})
# a sentence that wants the least whole number that is enough: "the fewest whole plies", "at least as stiff", "how many plies does it need"
_ENOUGH = re.compile(r"\b(?:how\s+many|(?:what|which)\s+number|number\s+of|few(?:est)?|least|minimum|min|smallest|lowest|whole|round\w*|enough|no\s+less|not\s+less|or\s+more|match\w*|equals?)\b", re.I)
# what names a number with no unit right before it, whatever list goes on after it: "nu = 0.30, 0.15 mm thick"
_PURE = re.compile(r"(?:\b(?:nu(?:_?\w{1,3})?|poisson(?:['’]?s)?(?:\s+ratio)?|ratio|factor|fraction)|[νυ](?:_?\w{1,3})?)\s*(?:=|:|\bof\b|\bis\b|\s)\s*$", re.I)
_ANGLES = frozenset({"deg", "degree", "degrees", "°", "rad", "radian", "radians"})
_NEXT = re.compile(rf"\s*(?:,|;|&|\*|/|-|\bx\b|\b(?:and|or|to|by|then)\b)(?:\s*\b(?:and|or|then)\b)?\s*(?:{_NUMBER.pattern})")  # from one number of a list to the next
# what a number with no unit counts, with the size it may have between ("sixteen 6 mm bolts"): never a size
_THINGS = r"\s*(?:\d+(?:\.\d+)?\s*-?(?:mm|cm|in|inch|\")\s*-?\s*)?(?:[a-z][\w-]*\s+){0,2}?(?:step|ply|plies|layer|row|bolt|fastener|rivet|pin|screw|hole|column|line|stage|tier)s?\b"
MAX_WORKING = 200
FREE = (1, 2, 4)  # numbers a working may write that the sentence does not: halves, both sides, a circle's area
_ONES = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_WRITTEN = {word: n for n, word in enumerate(_ONES, start=1)} | {word: n for n, word in zip(range(20, 100, 10), "twenty thirty forty fifty sixty seventy eighty ninety".split(), strict=True)}
_WRITTEN |= {"hundred": 100, "dozen": 12, "third": 3, "thirds": 3, "triple": 3, "tripled": 3, "thrice": 3, "fifth": 5, "fifths": 5, "sixth": 6, "sixths": 6, "eighth": 8, "eighths": 8,
             "tenth": 10, "tenths": 10}


class NotWorked(ValueError):
    """Why a working gives no value: words for the model's one more try."""


@dataclass(frozen=True)
class Worked:
    value: float
    unit: str | None
    said: str  # "150 mm + 150 mm − 275 mm = 25 mm"


def is_working(written: object) -> bool:
    return isinstance(written, str) and written.strip().startswith("=")


def _even(text: str) -> str:
    """The working, or the sentence, with one sign for each operation and each power, and its units with "/" for "per"."""
    for old, new in (("−", "-"), ("–", "-"), ("×", "*"), ("·", "*"), ("÷", "/"), ("**", "^"), ("²", "^2"), ("³", "^3"), ("π", "pi"), ("√", "sqrt"), ("”", '"'), ("“", '"'), ("’", "'"), ("º", "°"), ("˚", "°")):
        text = text.replace(old, new)
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)
    text = re.sub(r"\b(?:sq\.?|square)\s+(in|inch|inches|mm|cm|m|ft|millimet(?:re|er)s?|met(?:re|er)s?)\b", r"\1^2", text, flags=re.I)
    text = re.sub(r"\b(in|mm|cm|m|ft)2\b", r"\1^2", text)
    text = re.sub(r"\bM(\d+(?:\.\d+)?)\b(?!\s*(?:Pa|N)\b)", r"\1 mm", text)  # an M8 bolt is 8 mm across
    return re.sub(r"(?<=[A-Za-z%])\s+per\s+(?=[A-Za-z])", "/", text)


def unit_of(text: str) -> tuple[float, Dims] | None:
    """A unit's factor to SI and its dimensions, from the words it is written in ("mm^2", "kN/m", "lb/in"); None for words that are no unit."""
    if text.strip() in ("mN", "mPa"):
        return None
    factor, dims = 1.0, NONE
    for place, part in enumerate(re.split(r"\s*/\s*", text.strip())):
        found = re.fullmatch(rf"({_WORD})(?:\s*\^\s*([234]))?", part)
        base = found and _BASE.get(re.sub(r"\s", "", found[1]).lower())
        if not base:
            return None
        power = int(found[2] or 1) * (-1 if place else 1)
        factor, dims = factor * base[0] ** power, tuple(a + power * b for a, b in zip(dims, base[1], strict=True))
    return factor, dims


def _unit_at(text: str, at: int) -> tuple[str, tuple[float, Dims], int] | None:
    """The unit written from this place on, the longest words that are one, and where it ends."""
    found = _UNIT.match(text, at)
    while found:
        words = found[1]
        for said in (words, words.partition("/")[0].strip()):
            if said.lower() not in _NAMES and (unit := unit_of(said)):
                return re.sub(r"\s", "", said), unit, found.start(1) + len(said)
        return None
    return None


OTHER: tuple[float, Dims] = (0.0, (Fraction(9), Fraction(9), Fraction(9)))  # a unit that no value here is in, as a torque's


def _places(sentence: str, value: float) -> list[re.Match[str]]:
    return [found for found in _NUMBER.finditer(sentence) if (number := number_of(found.group())) is not None and abs(float(number)) == abs(value)]


def _beside(sentence: str, value: float) -> list[tuple[float, Dims] | None]:
    """The unit the sentence gives each place it writes the number: right after it, or after the last of its list or its range ("9, 6 and
    5 kN", "3 x 40 mm"); None where it writes none."""
    out = []
    for found in _places(sentence, value):
        at, after = found.end(), _unit_at(sentence, found.end())
        for _ in range(0 if _PURE.search(sentence[max(0, found.start() - 40):found.start()]) else 12):
            if after or not (more := _NEXT.match(sentence, at)):
                break
            at = more.end()
            after = _unit_at(sentence, at)
        out.append(None if not after else OTHER if re.match(r"\s*\*\s*(?:m|mm|cm|in|ft)\b", sentence[after[2]:]) else after[1])
    return out


def _headed(sentence: str, value: float, words: str, unit: tuple[float, Dims]) -> bool:
    """Whether a number written with no unit is in this one by what stands over or before it: "t (mm) = 3", "all sizes in mm", "an angle of 5"."""
    for found in _places(sentence, value):
        if _unit_at(sentence, found.end()) or re.match(_THINGS, sentence[found.end():], re.I) or re.match(r"\s*(?:plates?|sheets?|straps?|sides?|times)\b", sentence[found.end():], re.I):
            continue
        if words.lower() in _ANGLES and unit[0] != 1.0 and re.search(r"\bangle\b[^.;\d]{0,20}$", sentence[:found.start()], re.I):
            return True
        for head in re.finditer(rf"[(\[]\s*({_WORD}(?:\^[234])?(?:/{_WORD}(?:\^[234])?)?)\s*[)\]]|\b(?:in|are|is)\s+({_WORD}(?:\^[234])?(?:/{_WORD}(?:\^[234])?)?)(?=\s*(?:[,.;:|)]|$|\n|and\b))", sentence):
            if unit_of(head[1] or head[2]) == unit:
                return True
    return False


def _unit_in_words(sentence: str, value: float) -> set[tuple[float, Dims]]:
    """The units the sentence writes after the number in words: "two millimetres"."""
    said = [word for word, number in _WRITTEN.items() if number == value]
    return {after[1] for word in said for found in re.finditer(rf"\b{word}\b", sentence, re.I) if (after := _unit_at(sentence, found.end()))}


def _in_words(sentence: str, value: float) -> bool:
    """Whether the sentence writes the number in words: "thirty times", "a third", "one and a half", "three quarters"."""
    words = re.findall(r"[a-z]+", sentence.lower())
    if value == 1.5:
        return bool(re.search(r"\b(?:one\s+and\s+a\s+half|half\s+as\s+\w+\s+again|half\s+again)\b", sentence, re.I))
    said = {_WRITTEN[word] for word in words if word in _WRITTEN}
    said |= {_WRITTEN[a] + _WRITTEN[b] for a, b in zip(words, words[1:], strict=False) if _WRITTEN.get(a, 0) >= 20 and 0 < _WRITTEN.get(b, 0) < 10}
    return value in said


class _Reader:
    """One working read from left to right, each value kept with its dimensions, and what was read kept as the line shows it."""

    def __init__(self, text: str, sentence: str, count_plies: Callable[[str], int] | None) -> None:
        self.text, self.at, self.sentence, self.count_plies = text, 0, _even(sentence), count_plies
        self.said: list[str] = []
        self.units: list[str] = []
        self.steps = 0  # the operations read
        self.sourced = False  # whether a number of the sentence's own is in it, and not only halves and doubles
        self.dividing = False
        self.counts: list[float] = []  # its numbers with no unit, but for what it divides by
        self.angle: bool | None = None  # inside sin( ), cos( ) or tan( ): whether an angle's unit has been read
        self.negative = False  # after a sign of its own
        self.loose_angle = False  # an angle's unit outside them

    def _next(self, *signs: str) -> str | None:
        rest = self.text[self.at:]
        for sign in signs:
            if found := re.match(rf"\s*{re.escape(sign)}", rest):
                self.at += found.end()
                return sign
        return None

    def sum(self) -> tuple[float, Dims]:
        value, dims = self.product()
        while sign := self._next("+", "-"):
            self.said.append(f" {'+' if sign == '+' else '−'} ")
            self.steps += 1
            other, also = self.product()
            if also != dims:
                raise NotWorked(f"it adds {SAID.get(dims, 'one kind of value')} and {SAID.get(also, 'another')}")
            value += other if sign == "+" else -other
        return value, dims

    def product(self) -> tuple[float, Dims]:
        value, dims = self.power()
        while sign := self._next("*", "/"):
            self.said.append(" × " if sign == "*" else " / ")
            self.steps += 1
            self.dividing = sign == "/"
            other, also = self.power()
            self.dividing = False
            if sign == "/" and other == 0:
                raise NotWorked("it divides by zero")
            value = value * other if sign == "*" else value / other
            dims = tuple(a + b if sign == "*" else a - b for a, b in zip(dims, also, strict=True))
        return value, dims

    def power(self) -> tuple[float, Dims]:
        if self._next("-"):
            self.said.append("−")
            outside, self.negative = self.negative, True
            value, dims = self.power()
            self.negative = outside
            return -value, dims
        value, dims = self.atom()
        if self._next("^"):
            found = re.match(r"\s*([234])(?![\d.])", self.text[self.at:])
            if not found:
                raise NotWorked("a power in it is 2, 3 or 4")
            self.at += found.end()
            self.steps += 1
            self.said.append({"2": "²", "3": "³", "4": "⁴"}[found[1]])
            value, dims = value ** int(found[1]), tuple(int(found[1]) * a for a in dims)
        return value, dims

    def _bracket(self) -> tuple[float, Dims]:
        if not self._next("("):
            raise NotWorked("a bracket in it is not opened")
        self.said.append("(")
        value = self.sum()
        if not self._next(")"):
            raise NotWorked("a bracket in it is not closed")
        self.said.append(")")
        return value

    def atom(self) -> tuple[float, Dims]:
        rest = self.text[self.at:]
        if re.match(r"\s*\(", rest):
            return self._bracket()
        name = re.match(r"\s*(pi|sqrt|sin|cos|tan|plies|ceil)\b", rest)
        if name:
            self.at += name.end()
            if name[1] == "pi":
                self.said.append("π")
                return math.pi, NONE
            if name[1] == "plies":
                return self._plies()
            if name[1] == "ceil":
                return self._enough()
            self.said.append(name[1])
            self.steps += 1
            outside, self.angle = self.angle, False if name[1] != "sqrt" else self.angle
            value, dims = self._bracket()
            if name[1] != "sqrt" and dims == NONE and not self.angle:
                raise NotWorked(f"{name[1]} is of an angle: write it with its unit, as in {name[1]}(5 deg)")
            self.angle = outside
            if name[1] == "sqrt":
                if value < 0:
                    raise NotWorked("it takes the root of a negative number")
                return math.sqrt(value), tuple(a / 2 for a in dims)
            if dims != NONE:
                raise NotWorked(f"{name[1]} is of an angle")
            return getattr(math, name[1])(value), NONE
        return self._number()

    def _plies(self) -> tuple[float, Dims]:
        found = re.match(r"\s*\(\s*([^()]{1,120}(?:\([^()]*\)[^()]*)*)\)", self.text[self.at:])
        if not found or self.count_plies is None:
            raise NotWorked("plies( ) counts the plies of a layup the sentence writes, copied as written")
        self.at += found.end()
        count = self.count_plies(found[1].strip())
        self.steps, self.sourced = self.steps + 1, True
        self.said.append(f"{count} plies")
        return float(count), NONE

    def _enough(self) -> tuple[float, Dims]:
        if not _ENOUGH.search(self.sentence):
            raise NotWorked("ceil( ) is the least whole number that is enough, and the sentence asks for none")
        value, dims = self._bracket()
        if dims != NONE:
            raise NotWorked(f"ceil( ) is of a plain number, and this comes to {SAID.get(dims, 'another kind of value')}")
        self.steps += 1
        whole = float(math.ceil(value - 1e-9 * abs(value)))
        self.said[-1] = f" = {value:.4g}, rounded up to {whole:g})"
        return whole, NONE

    def _number(self) -> tuple[float, Dims]:
        start = re.match(r"\s*", self.text[self.at:]).end() + self.at
        found = _NUMBER.match(self.text, start)
        if found and not _beside(self.sentence, float(number_of(found.group()) or 0)):  # "3 * 10^2" is a sum's, where the sentence writes no such number
            found = re.compile(r"\d+(?:\.\d+)?|\.\d+").match(self.text, start)
        value = float(number_of(found.group())) if found and number_of(found.group()) is not None else None
        if value is None:
            raise NotWorked(f"“{self.text[start:start + 20]}” in it is not a number, a unit or a sign it takes")
        if value > 0 and not self.negative and lost_sign(number_of(found.group()), self.sentence):
            raise NotWorked(f"the sentence writes -{value:g}: write it with its sign, in brackets")
        self.at = found.end()
        after = _unit_at(self.text, self.at)
        beside = _beside(self.sentence, value)
        if after:
            words, unit, self.at = after
            if unit not in beside and unit not in _unit_in_words(self.sentence, value) and not _headed(self.sentence, value, words, unit):
                raise NotWorked(f"{value:g} {words} in it is not a value the sentence writes")
            return self._with(value, words, unit)
        if beside and all(beside) and OTHER not in beside:  # written with a unit everywhere, so it has that one
            if len(set(beside)) > 1:
                raise NotWorked(f"the sentence writes {value:g} with more than one unit: write the one meant beside it")
            words = next((after[0] for place in _places(self.sentence, value) if (after := _unit_at(self.sentence, place.end()))), None)
            if words is None:
                raise NotWorked(f"write the unit of {value:g} beside it")
            if value not in FREE:
                return self._with(value, words, beside[0])
            if beside[0][1] == NONE and not self.dividing:  # "4 % more" is no four times
                raise NotWorked(f"the sentence writes {value:g} {words}: write its unit beside it")
        if not beside and value not in FREE and not _in_words(self.sentence, value) or OTHER in beside and value not in FREE:
            raise NotWorked(f"{value:g} in it is not a number the sentence writes: a working takes the sentence's own numbers, with 1, 2 and 4 for halves and both sides")
        self.sourced = self.sourced or value not in FREE or None in beside or _in_words(self.sentence, value)
        if not (self.dividing and value in FREE):
            self.counts.append(value)
        self.said.append(f"{value:g}")
        return value, NONE

    def _with(self, value: float, words: str, unit: tuple[float, Dims]) -> tuple[float, Dims]:
        """A number with its unit, as the sentence gives it."""
        self.sourced = True
        if words.lower() in _ANGLES:
            self.angle, self.loose_angle = None if self.angle is None else True, self.loose_angle or self.angle is None
        self.units.append(words)
        self.said.append(f"{value:g}{'' if words in ('%', chr(176), chr(34)) else ' '}{words}")
        return value * unit[0], unit[1]


_SINGLE = re.compile(rf"=\s*(?P<sign>[-−–+]?)\s*(?P<number>{_NUMBER.pattern})\s*(?P<unit>[^\s\d()*+][^()*+]*)?")


def plain_value(written: str, unit: str | None) -> tuple[str, str | None]:
    """A value and its unit where what is written after "=" is one number alone: a value to copy, so its reader holds it to the sentence as any
    copied value. A factor of 1 and brackets around it are nothing. Any other value as it is."""
    if not is_working(written):
        return written, unit
    text, before = written.strip(), None
    while text != before:
        before = text
        text = re.sub(r"\s*[*×·/÷]\s*1(?:\.0*)?\s*(?=$|\))", "", text)
        text = re.sub(r"(?<=[=(])\s*1(?:\.0*)?\s*[*×·]\s*", "", text)
        text = re.sub(r"^=\s*\(([^()]*)\)\s*$", r"=\1", text)
    found = _SINGLE.fullmatch(text)
    if not found:
        return written, unit
    said = (found["unit"] or "").strip() or None
    if said and re.search(r"[-−–/]\s*[\d.]|\s\d", said):  # another number after it
        return written, unit
    return f"{'-' if found['sign'] in ('-', '−', '–') else ''}{found['number'].strip()}", said or unit


def _counted(reader: _Reader, sentence: str) -> bool:
    """Whether each number a count is worked from counts something in the sentence, used no more often than it is written: "=2*2" is no four
    bolts where only two rows are spoken of."""
    text = _even(sentence)
    for value in set(reader.counts):
        words = [word for word, number in _WRITTEN.items() if number == value] + (["both", "double", "twice"] if value == 2 else [])
        written = sum(bool(re.match(_THINGS, text[place.end():], re.I)) for place in _places(text, value))
        written += len(re.findall(rf"\b(?:{'|'.join(words)})\b(?=[\s-]*{_THINGS})", text, re.I)) if words else 0
        if reader.counts.count(value) > written:
            return False
    return True


def _read(text: str, sentence: str, count_plies: Callable[[str], int] | None) -> tuple[_Reader, float, Dims]:
    reader = _Reader(_even(text).strip(), sentence, count_plies)
    value, dims = reader.sum()
    if rest := reader.text[reader.at:].strip():
        raise NotWorked(f"“{rest[:20]}” in it is not a number, a unit or a sign it takes")
    return reader, value, dims


def work(written: str, unit: str | None, kind: str, sentence: str, count_plies: Callable[[str], int] | None = None) -> Worked:
    """A working's value, in the unit the plan names, or in the first unit in it that such a value is given in, or in the sentence's own system.
    Raises `NotWorked` with why there is none."""
    if kind not in KINDS:
        raise NotWorked("this value is copied as written and takes no working")
    text = written.strip()[1:].strip()
    if not text or len(text) > MAX_WORKING:
        raise NotWorked("a working is a short sum of numbers the sentence writes")
    try:
        reader, value, dims = _read(text, sentence, count_plies)
    except NotWorked as first:
        closed = decimal_points(text)  # "5/16 in + 1/64 in", as the sentence is read with its fractions closed up
        if closed == text:
            raise
        try:
            reader, value, dims = _read(closed, sentence, count_plies)
        except NotWorked:
            raise first from None
    wanted, metric, american = KINDS[kind]
    if dims != wanted:
        raise NotWorked(f"it comes to {SAID.get(dims, 'another kind of value')}, and this is {SAID[wanted]}: write each number with the unit the sentence writes beside it")
    if not reader.steps:
        raise NotWorked("one number is no working: copy it as the sentence writes it, with its unit and no =")
    if not reader.sourced:
        raise NotWorked("no number in it is the sentence's own")
    if kind == "count" and not _counted(reader, sentence):
        raise NotWorked("it counts what the sentence does not: a count is worked from numbers the sentence gives of rows, bolts, steps or plies")
    if wanted == NONE and reader.loose_angle:
        raise NotWorked("an angle is copied with its degrees, and takes no working")
    if kind == "delta_T" and len(reader.units) > 1:
        raise NotWorked("two temperatures are no change to work out: state each under its own path, temperature.cure and temperature.service, with its own degrees")
    if not math.isfinite(value):
        raise NotWorked("it gives no number")
    said = re.sub(r"\^2\b", "²", "".join(reader.said)).replace("^3", "³").replace("^4", "⁴")
    if wanted == NONE:
        tidy = float(f"{value:.12g}")
        if text.startswith("ceil") and said.endswith(f"rounded up to {tidy:g})"):  # the whole of it: its brackets say nothing
            return Worked(tidy, None, said[1:-1])
        return Worked(tidy, None, f"{said} = {tidy:.6g}")
    named = [name for text_ in ([unit] if unit else []) + reader.units if (name := _engine_unit(text_, wanted, kind))]
    inches = sum(bool(re.search(r"\b(?:in|inch|inches|lbs?|lbf|psi|ksi|msi|kips?|mils?|ft)\b|\"", u, re.I)) for u in reader.units)
    given = named[0] if named else american if inches * 2 > len(reader.units) else metric
    out = float(f"{value / _ENGINE[given][0]:.6g}")
    shown = {"1/degC": "per °C", "1/degF": "per °F", "degC": "°C", "degF": "°F"}.get(given, given)
    return Worked(out, given, f"{said} = {out:.6g} {shown}")


def _engine_unit(text: str, wanted: Dims, kind: str) -> str | None:
    """The engine's name of a unit as written, where a value of this kind may be given in it."""
    name = {"lbf": "lb", "lbs": "lb", "pounds": "lb", "kips": "kip", '"': "in", "n": "N", "kn": "kN"}.get(text.lower()) or unit_named(text)
    if name is None or name not in _ENGINE or _ENGINE[name][1] != wanted:
        return None
    return name


def written_plies(sentence: str) -> Callable[[str], int]:
    """How many plies a layup the sentence writes has."""
    def count(layup: str) -> int:
        angles = layup_angles(layup)
        if not angles or len(angles) < 2 or layup_written(layup, sentence, "the layup"):
            raise NotWorked(f"the layup {layup} in it is not one the sentence writes")
        return len(angles)
    return count


def worked_entry(path: str, written: str, unit: str | None, kind: str | None, sentence: str) -> tuple[dict[str, Any] | None, str | None]:
    """A description's entry whose value is a working: the value it comes to with its unit, and the working as the step's line shows it; or why
    it has none, in words for the model's one more try."""
    try:
        found = work(written, unit, str(kind), sentence, written_plies(sentence))
        said = {"worked": found.said} if re.search(r" [−+×/] |[²³⁴(]", found.said) else {}  # one number copied is no working
        if kind != "count":
            return {"path": path, "value": found.value, "unit": found.unit} | said, None
        if found.value < 1 or abs(found.value - round(found.value)) > 1e-6:
            raise NotWorked(f"it comes to {found.value:g}, and a count is a whole number")
        if said and path.endswith("_plies") and "rounded up to" in said["worked"]:  # what it counts, as the sentence asked how many
            said["worked"] += " plies" if round(found.value) != 1 else " ply"
        return {"path": path, "value": round(found.value), "unit": None} | said, None
    except NotWorked as why:
        return None, f"{path}: the working {written!r} gives no value: {why}"


def workings_said(entries: list[dict[str, Any]]) -> str:
    """The workings of a step's values, each once, for the end of its line; nothing where it has none."""
    said = list(dict.fromkeys(entry["worked"] for entry in entries if entry.get("worked")))
    return f". Worked out from your message: {'; '.join(said)}" if said else ""
