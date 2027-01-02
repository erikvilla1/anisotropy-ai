"""The model proposes, the engineer confirms (ADR-0088). The page offers the rows a message may fill; the model reads the message and
proposes values for them; the source guard here keeps a proposal only when the engineer's own words hold it, and the page shows what is
kept in a card the engineer ticks before anything enters the problem. Nothing here computes a result (ADR-0001): a proposal is a value the
engineer wrote, in a row the page offered, converted only between the decimal units of one system (kN to N, GPa to MPa), never across.

The guard, per proposal:
- the row is one the page offered, proposed once;
- the quote is copied from the message;
- a number is one the quote writes (its sign may be read from the words: "cooled by 150" is -150), and a written unit is in the quote;
- the unit is one the row takes: for a coupon, a unit of the row's own system, converted to the row's unit; for a laminate, any unit of the
  row's dimension, kept as written (the engine converts, ADR-0060);
- a choice is one of the row's choices; a notation is written in the quote and is one whole layup as the setup reads it, brackets or
  none (`setup_tools.layup_parts`), so the page can apply every layup kept (amendment 7);
- a list of numbers (a ply thickness per ply row) is numbers split by commas, each one the quote writes, all in the one unit given;
- a positive row (a coupon's force or travel, whose direction the test sets) keeps the amount: a minus sign read from the words ("push it
  down") is dropped, and one the quote writes drops the proposal (amendment 5).
Across the rows (amendment 7): "Symmetric: yes" is kept only where its quote says the stack is mirrored ("symmetric", "mirrored", a
notation ending in s), never for plies listed whole; a layup is dropped where the message states one count of plies and the layup
builds another, or lists more plies than the form has ply rows (both pages read a layup up to that many plies before its mirror).
A coupon's force written as a load per unit of width ("4 N per mm of width", "20 lbf/in"; amendment 8) is a line load, not the force: it
is kept as the total, the line load times the width the message gives or the coupon holds, with the line load as written beside it, and
dropped where there is no width.
A laminate's total thickness proposed for the ply thickness (amendment 9), by quoted words that call it the whole stack's ("total
thickness h = 2 mm", "a 2 mm thick laminate") or as the answer to the chat's own question for the total, is split over the plies the
layup builds (beside it, else on the coupon, else the count the message states), with the total as written beside it; with no count of
plies it is dropped. Ply angles counted from another axis than the page's (amendment 9): where the message names the axis its angles
count from ("0 along x", "angles from the x axis"), angles from x are turned by 90 degrees into the page's count from y, the length, and
the card says so; where the message sets its own x and y and names no such axis, the angles are dropped with a question.
A condition must be offered and asked for in the quote; a question may hold only numbers the message holds.
What the model could not use (amendment 1) is kept as the engineer's own words and a reason by name, nothing the model phrased.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation, localcontext
from functools import lru_cache
from typing import Any

from anisotropy_engine.units import INCH, LBF, UNITS

from .message_text import REACH

# What the model never sees of a form (R-11): who filled it in, notes, sources and names, the team's model and data.
HIDDEN_KEYS = frozenset({"filled_by", "date", "notes", "size_from", "team_model", "test_data", "material_code", "layup_code", "tab_material",
                         "title", "name", "source"})
HIDDEN_ENDINGS = ("_name", "_source", "_notes")
MAX_PROPOSALS = 60
MAX_QUOTE = 400
MAX_LISTED = 40  # the most numbers a list row takes: one per ply row of the coupon form, and more than it holds
# Why the model proposed nothing for a part of the message (ADR-0088 amendment 1), by name; the page writes the sentence for each.
UNREAD_REASONS = ("not_offered", "no_value", "refers_back")
# A reason the server gives, never the model (ADR-0144 amendment 12): a step's value or unit it could not read as written. The step is
# left out and its words listed, and the plan stands without it; it is no reason a model may name, so no model schema offers it.
NOT_READ = "not_read"
ANGLE_UNITS = {"°", "deg", "degs", "degree", "degrees"}  # as `_squash` writes them
TEXTS_KEPT = 2048  # texts kept as `_plain` and `_squash` read them: one check of a plan reads the same sentence hundreds of times
MAX_UNREAD = 5

# The units a coupon row may be proposed in (ADR-0061): name -> (dimension, system, factor to the system's base unit). A value is converted
# within its system by an exact power of ten, and across the two systems by the engine's own constants (`coupon_converted`, ADR-0061
# amendment 2).
COUPON_UNITS: dict[str, tuple[str, str, Decimal]] = {
    "m": ("length", "SI", Decimal(1)), "cm": ("length", "SI", Decimal("0.01")), "mm": ("length", "SI", Decimal("0.001")),
    "in": ("length", "US", Decimal(1)),
    "N": ("force", "SI", Decimal(1)), "kN": ("force", "SI", Decimal(1000)),
    "lbf": ("force", "US", Decimal(1)), "kip": ("force", "US", Decimal(1000)),
    "Pa": ("stress", "SI", Decimal(1)), "kPa": ("stress", "SI", Decimal("1e3")), "MPa": ("stress", "SI", Decimal("1e6")), "GPa": ("stress", "SI", Decimal("1e9")),
    "psi": ("stress", "US", Decimal(1)), "ksi": ("stress", "US", Decimal("1e3")), "Msi": ("stress", "US", Decimal("1e6")),
}
SYSTEM_WORDS = {"SI": "SI units (mm, N, MPa)", "US": "US units (in, lbf, psi)"}
# The US system's base units (in, lbf, psi) in the SI system's (m, N, Pa): the engine's own constants as it writes them (units.py: INCH
# 0.0254 m and LBF 4.4482216152605 N exactly, by definition), so a value is converted by the numbers the engine solves with.
with localcontext() as _exact:
    _exact.prec = 40
    US_IN_SI: dict[str, Decimal] = {"length": Decimal(repr(INCH)), "force": Decimal(repr(LBF))}
    US_IN_SI["stress"] = US_IN_SI["force"] / US_IN_SI["length"] ** 2
ACROSS_DIGITS = 15  # a value converted across the systems is kept to 15 significant figures, which a double holds exactly


def across_systems(unit: str | None, target: str | None) -> bool:
    """Whether a value in `unit` converted to `target` crosses from one system to the other (mm to in, ksi to MPa)."""
    return unit in COUPON_UNITS and target in COUPON_UNITS and COUPON_UNITS[unit][1] != COUPON_UNITS[target][1]


def coupon_converted(number: Decimal, unit: str, target: str) -> Decimal | None:
    """`number` in `unit` as a number in `target`, both units of one quantity in COUPON_UNITS (ADR-0061 amendment 2): within a system by
    an exact power of ten; across the two systems by the engine's constants, worked in 40 digits and rounded once to `ACROSS_DIGITS`
    significant figures. Converted once, where the value enters, and kept: never converted back and again. None when the two are not
    units of one quantity."""
    if unit not in COUPON_UNITS or target not in COUPON_UNITS or COUPON_UNITS[unit][0] != COUPON_UNITS[target][0]:
        return None
    if not across_systems(unit, target):
        return number * COUPON_UNITS[unit][2] / COUPON_UNITS[target][2]
    with localcontext() as ctx:
        ctx.prec = 40
        return _rounded(number * _in_si(unit) / _in_si(target))


def _in_si(unit: str) -> Decimal:
    """One `unit` in the SI system's base unit of its quantity (m, N, Pa), exact."""
    dimension, system, factor = COUPON_UNITS[unit]
    return factor * (US_IN_SI[dimension] if system == "US" else 1)


def _rounded(value: Decimal) -> Decimal:
    return Decimal(format(value, f".{ACROSS_DIGITS}g")) if value != 0 else Decimal(0)


def as_given(number: Decimal | str, unit: str | None, target: str | None) -> str:
    """The words beside a value converted across the systems, which say what was given: " (56 mm as given)"; empty for any other."""
    if not across_systems(unit, target):
        return ""
    shown = _written(number) if isinstance(number, Decimal) else str(number).strip()
    return f" ({shown} {unit} as given)"

# Typed spellings of the units both tables name, squashed (lower case, no spaces, products as *): the canonical name.
_SPELLINGS: dict[str, str] = {
    "inch": "in", "inches": "in", '"': "in", "millimetre": "mm", "millimetres": "mm", "millimeter": "mm", "millimeters": "mm",
    "metre": "m", "metres": "m", "meter": "m", "meters": "m", "centimetre": "cm", "centimetres": "cm", "centimeter": "cm", "centimeters": "cm",
    "newton": "N", "newtons": "N", "kilonewton": "kN", "kilonewtons": "kN", "lb": "lbf", "lbs": "lbf", "pound": "lbf", "pounds": "lbf",
    "pound-force": "lbf", "kips": "kip", "kilogram-force": "kgf", "meganewton": "MN", "meganewtons": "MN", "atmosphere": "atm", "atmospheres": "atm", "bars": "bar", "lbf/in": "lb/in", "lbs/in": "lb/in", "kips/in": "kip/in", "n*mm/mm": "N*mm/mm", "nmm/mm": "N*mm/mm",
    "n*m/m": "N*m/m", "nm/m": "N*m/m", "kn*m/m": "kN*m/m", "knm/m": "kN*m/m", "lb*in/in": "lb*in/in", "lbf*in/in": "lb*in/in",
    "lbin/in": "lb*in/in", "kip*in/in": "kip*in/in", "kipin/in": "kip*in/in",
}
_CANONICAL = {name.lower(): name for name in [*UNITS, *COUPON_UNITS] if name not in ("K",) and "deg" not in name}
# a pressure's units only (a part's pressure, `part_planner.PRESSURE_UNITS`), never a modulus, and forces only a part's load takes
# (`part_planner.FORCE_UNITS`)
PART_UNITS = ("bar", "mbar", "atm", "kgf", "MN")
_CANONICAL |= {name.lower(): name for name in PART_UNITS}
# a number, with an exponent written as e6 or as a power of ten ("18.2 x 10^6", "2.1×10^-3"; ADR-0139 amendment 8), or a power of ten on its
# own ("10^7 psi"): one number, read by `number_of`
_TENS = r"\s*[x×*·]\s*10\s*(?:\^|\*\*)\s*\(?\s*[-+−]?\d{1,3}\s*\)?"
_TEN = r"10\s*(?:\^|\*\*)\s*\(?\s*[-+−]?\d{1,3}\s*\)?"
_NUMBER = re.compile(rf"(?<![A-WYZa-wyz_\d.])[-+]?(?:{_TEN}(?![\d.])|\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+|{_TENS}(?![\d.]))?")
_POWER = re.compile(r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))\s*[x×*·]\s*10\s*(?:\^|\*\*)\s*\(?\s*([-+−]?\d{1,3})\s*\)?")


_TEN_ALONE = re.compile(r"([-+]?)10\s*(?:\^|\*\*)\s*\(?\s*([-+−]?\d{1,3})\s*\)?")


@lru_cache(maxsize=TEXTS_KEPT)
def number_of(token: str) -> Decimal | None:
    """A number as written: plain digits, with an exponent (2e6), times a power of ten ("18.2 x 10^6"), or a power of ten alone ("10^7"); None when it is none."""
    t = token.strip()
    if alone := _TEN_ALONE.fullmatch(t):
        t = f"{alone[1]}1 x 10^{alone[2]}"
    power = _POWER.fullmatch(t)
    try:
        value = Decimal(power.group(1)).scaleb(int(power.group(2).replace("−", "-"))) if power else Decimal(t)
    except (InvalidOperation, ValueError):
        return None
    return value if value.is_finite() else None
_MICRO = re.compile(r"^(?:[x×*]?\s*10\s*\^?\s*\(?\s*-\s*6\s*\)?|[x×*]?\s*10⁻⁶|1?e-6|µ|μ|micro(?:strain)?s?|[µμ][εϵ]|ppm)$")
# the ratio a strain is written as before its degree ("in/in per °F", "10^-6 in/in/°F", "in/in-°F"), which is no unit of its own
_STRAIN_RATIO = re.compile(r"\(?(?<![a-z])(?:(in|mm|cm|m)\.?\s*/\s*\1\.?(?![a-z])|strains?\b)\)?\s*(?:[-·*/]\s*|per\s+)?(?=(?:°|º|deg|[cfk]\b|celsius|fahrenheit|kelvin))")


# a pressure or a stress written as a force over an area, which is a unit the tables name by definition: 1 N/mm² is 1 MPa and 1 kN/m² is
# 1 kPa, exactly (ADR-0061 amendment 4)
_OVER_AREA = re.compile(r"(?<![a-z·*.])(k?n)\s*(?:/\s*(mm|m)(?:\s*\^\s*2|\s*²|2)(?!\d)|(?:/|per\s)\s*(?:sq(?:uare)?\.?\s*)(mm|m|millimet(?:re|er)|met(?:re|er))(?![a-z]))")
_AREA_UNIT = {("n", "mm"): "mpa", ("kn", "mm"): "gpa", ("n", "m"): "pa", ("kn", "m"): "kpa"}


def _over_area(found: re.Match[str]) -> str:
    length = found.group(2) or found.group(3)
    return _AREA_UNIT[(found.group(1), "mm" if length.startswith("mi") or length == "mm" else "m")]


@lru_cache(maxsize=TEXTS_KEPT)
def _plain(text: str) -> str:
    """Text as the guard compares it: one kind of minus and quote mark, thousands separators gone, spaces collapsed, lower case, and a
    force over an area by its unit's own name ("N/mm²" is MPa)."""
    t = text.replace("−", "-").replace("–", "-").replace("“", '"').replace("”", '"').replace("’", "'").replace(" ", " ")
    t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    t = re.sub(r"\s+", " ", t).strip().lower()
    return _OVER_AREA.sub(_over_area, t) if "/" in t or " per " in t else t


@lru_cache(maxsize=TEXTS_KEPT)
def _squash(text: str) -> str:
    return re.sub(r"\s+", "", _plain(text))


def temperature_unit(text: str) -> str | None:
    """A temperature unit as typed (°C, deg C, C, celsius, K, °F) as the engine's table names a change of it; None when it is none."""
    s = re.sub(r"°|º|degrees?|deg|\s", "", text.lower())
    return {"c": "degC", "celsius": "degC", "f": "degF", "fahrenheit": "degF", "k": "K", "kelvin": "K"}.get(s)


@lru_cache(maxsize=1024)
def unit_named(text: str) -> str | None:
    """The canonical name of a unit as typed, from the engine's table and the coupon's forces; None when the text names no unit."""
    t = re.sub(r"(?<=[a-z])\.(?=$|[\s/*·-])", "", _plain(text))  # "in.", "lb./in."
    if not t or text.strip() in ("mN", "mPa"):  # a thousandth, never the million the lower case would read
        return None
    temperature = temperature_unit(t)
    if temperature:
        return temperature
    t = _STRAIN_RATIO.sub("per ", t)
    per = re.match(r"^(.*?)\s*(?:/|per\s+)\s*(°?\s*(?:deg(?:rees?)?\s*)?[a-z]+)$", t)
    if per and temperature_unit(per.group(2)):
        left = per.group(1).strip()
        if left in ("", "1"):
            return f"1/{temperature_unit(per.group(2))}"
        if _MICRO.match(left):
            return f"1e-6/{temperature_unit(per.group(2))}"
        return None
    squashed = t.replace(" ", "").replace("·", "*").replace("×", "*")
    return _SPELLINGS.get(squashed) or _CANONICAL.get(squashed)


def dimension_of(unit: str) -> str | None:
    if unit in UNITS:
        return UNITS[unit][0]
    return COUPON_UNITS[unit][0] if unit in COUPON_UNITS else None


def numbers_written(text: str) -> list[Decimal]:
    """Every number the text writes, the digits of a name such as IM7 apart; a unit may follow a number ("10kN", "0.125mm")."""
    out = []
    for token in _NUMBER.findall(_plain(text)):
        value = number_of(token)
        if value is not None:
            out.append(value)
    return out


# what gives the number after it a minus, or either sign, in words or marks: "minus 5", "negative 5", "\u00b145", "+/-45", "+-45"
_MINUS_WORD = re.compile(r"\b(?:minus|negative)\s+$")
_EITHER_SIGN = re.compile(r"(?:\u00b1|\+\s*/\s*-?|\+-|\bplus\s*(?:-|/|or)\s*minus)\s*$")


def lost_sign(value: Decimal, *texts: str) -> str | None:
    """The number as a text writes it, with its minus, where a step gives it with none: one of the texts (a step's quote, the sentence)
    writes the number, and with a minus every time ("-5 kPa", "\u221245 degrees", "minus 5"); else None (ADR-0144 amendment 31)."""
    if value <= 0:
        return None
    for text in texts:
        plain = _plain(text)
        found = [(m, n) for m in _NUMBER.finditer(plain) if (n := number_of(m.group())) is not None and abs(n) == value]
        if found and all((n < 0 or _MINUS_WORD.search(plain, 0, m.start())) and not _EITHER_SIGN.search(plain[:m.start()] + ("-" if n < 0 else ""))
                         for m, n in found):
            return f"-{_written(value)}"
    return None


def _decimal(text: str) -> Decimal | None:
    t = _plain(text)
    if _POWER.fullmatch(t) or _TEN_ALONE.fullmatch(t):
        return number_of(t)
    if not re.fullmatch(r"[-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?", t):
        return None
    try:
        value = Decimal(t)
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _written(value: Decimal) -> str:
    """A converted value as a row takes it: plain digits, no exponent, no trailing zeros."""
    text = format(value.normalize(), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def model_view_of_form(form: dict[str, str]) -> dict[str, str]:
    """The filled rows the model may see: none that names a person, a source, a note or the team's own files (R-11)."""
    return {key: value for key, value in form.items()
            if value.strip() and key not in HIDDEN_KEYS and not key.endswith(HIDDEN_ENDINGS)}


@dataclass
class Kept:
    proposals: list[dict[str, Any]] = field(default_factory=list)
    conditions: list[dict[str, Any]] = field(default_factory=list)
    question: str | None = None
    dropped: list[dict[str, str]] = field(default_factory=list)
    unread: list[dict[str, str]] = field(default_factory=list)


def _row_value(row: dict[str, Any], value: str, unit_text: str | None, quote: str) -> tuple[str, str | None] | str:
    """The value and unit a row takes from a proposal, or the reason the proposal is dropped."""
    kind = row["kind"]
    if kind == "choice":
        choices = [c["value"] for c in row.get("choices") or []]
        if value not in choices:
            return f"{value!r} is not one of the row's choices"
        if unit_text:
            return "a choice carries no unit"
        return value, None
    if kind == "notation":
        if not value.strip() or _squash(value) not in _squash(quote):
            return "the notation is not written in the quoted words"
        if _layup_parts(value) is None:  # what the page could not apply: one whole layup, brackets or none (amendment 7)
            return "the notation is not one whole layup: the ply angles bottom first, such as [0/90]2s or 0, 90, 90, 0"
        return value.strip(), None
    if kind == "numbers":  # one number per item, split by commas, each one the quote writes, all in one unit (ADR-0088 amendment 4)
        parts = [part.strip() for part in value.split(",")]
        if not 1 <= len(parts) <= MAX_LISTED or not all(parts):
            return f"{value!r} is not a list of numbers split by commas"
        taken = []
        for part in parts:
            one = _row_value({**row, "kind": "number"}, part, unit_text, quote)
            if isinstance(one, str):
                return one
            taken.append(one)
        return ", ".join(v for v, _ in taken), taken[0][1]
    number = _decimal(value)
    if number is None:
        return f"{value!r} is not a number"
    written = numbers_written(quote)
    if unit_text and re.match(r"\s*[x×*·]\s*10", unit_text):  # the power of ten given as the unit's ("27" with "x10^-6 per °F")
        written += [Decimal(m.group(1)) for m in _POWER.finditer(_plain(quote))]
    if abs(number) not in [abs(n) for n in written] and not (number == 0 and re.search(r"\b(zero|nil|none|nothing)\b", _plain(quote))):
        return f"{value} is not a number the quoted words write"
    if row.get("positive") and number < 0:  # an amount whose direction the test sets (ADR-0088 amendment 5)
        if number in written:
            return f"{value} is negative, and the row takes an amount: the test sets its direction"
        number, value = -number, _plain(value).lstrip("+-")  # the sign was read from a direction word, which the test already carries
    if kind == "angle":  # a ply's angle: degrees, the only unit, so a written unit is checked and dropped (ADR-0121 amendment 5)
        if unit_text and _squash(unit_text) not in ANGLE_UNITS:
            return f"{unit_text!r} is not degrees"
        if unit_text and _squash(unit_text) not in _squash(quote):
            return f"the unit {unit_text!r} is not written in the quoted words"
        if abs(number) > 90:
            return f"{value} is not an angle from -90 to 90 degrees"
        return _plain(value).lstrip("+"), None
    if unit_text and _squash(unit_text) not in _squash(quote):
        return f"the unit {unit_text!r} is not written in the quoted words"
    if row.get("unit") in COUPON_UNITS and COUPON_UNITS[row["unit"]][0] == "force":
        # a load per unit of width, by the unit given or the one the quote writes after the number: made the total across the rows
        line = (line_load_unit(unit_text) if unit_text else None) or line_load_after(quote, number)
        if line:
            return _plain(value).lstrip("+"), f"{line[0]}/{line[1]}"
    unit = unit_named(unit_text) if unit_text else None
    if unit_text and unit is None:
        return f"{unit_text!r} is not a unit the engine knows"
    if row.get("dimension"):  # a laminate row: any unit of its dimension, kept as written (the engine converts, ADR-0060)
        if unit is not None and dimension_of(unit) != row["dimension"]:
            return f"{unit_text} is not a unit of {row['dimension'].replace('_', ' ')}"
        return _plain(value).lstrip("+"), unit
    if row.get("unit"):  # a coupon row: a unit of the row's own system, converted to the row's unit (ADR-0061)
        target = row["unit"]
        if unit is None or unit == target:
            return _plain(value).lstrip("+"), target
        converted = coupon_converted(number, unit, target) if unit is not None else None
        if converted is None:
            return f"{unit_text} is not a unit of the row, which is stated in {target}"
        return _written(converted), target  # a unit of the other system too, by the engine's constants (ADR-0061 amendment 2)
    if unit is not None:
        return "the row is a pure number and carries no unit"
    return _plain(value).lstrip("+"), None


# A load per unit of width as typed after a number (amendment 8): "N/mm", "N per mm", "N per mm of width", "lbf/in", "kN per m", and as
# words say it, "N for each mm of width", "lbf for every inch", "N every mm", "N a mm" (ADR-0088 amendment 11)
_LINE_LOAD = re.compile(r"^\s*([a-z]+)\s*(?:/|per\s+(?:unit\s+of\s+)?|for\s+(?:every|each)\s+|every\s+|each\s+(?!in\s+(?!of\b)\w)|an?\s+)\s*([a-z]+)\b")


def line_load_unit(text: str) -> tuple[str, str] | None:
    """A load per unit of width as typed: its force unit and its length unit, by their names; None for any other unit. "5 kN
    each in the first row" is a force."""
    match = _LINE_LOAD.match(_plain(text[:REACH]))
    if not match:
        return None
    force, length = unit_named(match.group(1)), unit_named(match.group(2))
    if force in COUPON_UNITS and length in COUPON_UNITS and COUPON_UNITS[force][0] == "force" and COUPON_UNITS[length][0] == "length":
        return force, length
    return None


def line_load_after(text: str, number: Decimal) -> tuple[str, str] | None:
    """The load per unit of width the text writes right after the number ("4 N per mm of width"), where it writes one there."""
    plain = _plain(text)
    for match in _NUMBER.finditer(plain):
        value = _decimal(match.group())
        if value is not None and abs(value) == abs(number) and (found := line_load_unit(plain[match.end():])):
            return found
    return None


def line_load_total(per: Decimal, line: tuple[str, str], width: Decimal, width_unit: str, force_unit: str) -> Decimal | str:
    """A load per unit of width times the width: the total force in `force_unit` (the width in `width_unit`). A line load in the other
    system's units is converted by the engine's constants first, as any value (ADR-0061 amendment 2): its force and its length each into
    the coupon's. A string (the reason) only when the units are not a force and a length."""
    force, length = line
    if coupon_converted(per, force, force_unit) is None or coupon_converted(width, width_unit, length) is None:
        return f"{force}/{length} is not a load per unit of width in this coupon's {force_unit} and {width_unit}"
    if not across_systems(force, force_unit) and not across_systems(length, width_unit):
        return per * COUPON_UNITS[force][2] / COUPON_UNITS[length][2] * width * COUPON_UNITS[width_unit][2] / COUPON_UNITS[force_unit][2]
    with localcontext() as ctx:  # worked in 40 digits and rounded once
        ctx.prec = 40
        return _rounded(per * _in_si(force) / _in_si(length) * width * _in_si(width_unit) / _in_si(force_unit))


def _layup_parts(value: str) -> tuple[list[float], bool] | None:
    """The setup's own reading of a layup as written (`setup_tools.layup_parts`, which imports this module)."""
    from .setup_tools import layup_parts
    return layup_parts(value)


MIRRORED = re.compile(r"symmetr|mirror|\]\s*_?[\d₀-₉]*\s*_?[sₛ](?![a-z])", re.IGNORECASE)
COUNT_WORDS = {"two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
               "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "eighteen": 18, "twenty": 20, "twenty-four": 24,
               "thirty-two": 32}
PLY_COUNT = re.compile(r"\b(\d+|" + "|".join(sorted(COUNT_WORDS, key=len, reverse=True)) + r")(?:\s+plies\b|-ply\s+(?:laminate|layup|lay-up|stack|panel|coupon|plate|strip|skin)\b)",
                       re.IGNORECASE)


# A count of part of the stack says how many of those plies there are, not how many the laminate has (amendment 10): a word before the
# count that picks some plies out ("the outer six plies", "the remaining 3 plies"), or words after it that place them or give them one
# angle ("four plies on each face", "two plies at 45 degrees", "three plies nearest the core"); "8 plies at 0.125 mm" is still the count.
PART_BEFORE = re.compile(r"\b(?:outer(?:most)?|inner(?:most)?|middle|mid|central|centre|center|core|surface|face|top|bottom|upper|lower|first"
                         r"|last|other|remaining|next|adjacent|outside|inside|cover|extra|additional)\s+$", re.IGNORECASE)
PART_AFTER = re.compile(r"^\s*(?:(?:on|at|in)\s+(?:each|either|both|every|the\s+(?:top|bottom|outside|inside|middle|centre|center|core|surfaces?"
                        r"|faces?|ends?))\b|(?:each|either)\s+(?:side|face|surface)\b|(?:near(?:est)?|closest|next)\b"
                        r"|(?:of|at)\s+(?:±|\+/?-|[-+]?\d+(?:\.\d+)?\s*(?:°|º|deg(?:rees?)?\b)))",
                        re.IGNORECASE)


def plies_stated(message: str) -> int | None:
    """The one count of plies a message states for the whole laminate ("seven plies", "a 16-ply laminate"), or None where it states none
    or several. A count of part of the stack ("the outer six plies are 0.2 mm each") is not one (`PART_BEFORE`, `PART_AFTER`)."""
    counts = {int(m.group(1)) if m.group(1).isdigit() else COUNT_WORDS[m.group(1).lower()] for m in PLY_COUNT.finditer(message)
              if not PART_BEFORE.search(message[max(0, m.start() - 40):m.start()]) and not PART_AFTER.match(message[m.end():m.end() + 40])}
    counts.discard(0)
    return counts.pop() if len(counts) == 1 else None


def _ply_rows() -> int:
    """The form's ply rows, the most plies either page reads in a layup before its mirror (`setup_tools`, which imports this module)."""
    from .setup_tools import _ply_keys
    return len(_ply_keys())


def _across_rows(kept: Kept, message: str, offered: dict[str, dict[str, Any]], form: dict[str, str]) -> None:
    """What the rows kept say together (amendment 7): a Symmetric row is kept only where its words say the stack is mirrored, so plies
    listed whole are not mirrored into twice as many; a layup that builds another count of plies than the message states is dropped; and
    one that lists more plies than the form's ply rows is dropped, since neither page could apply it. A coupon's force given per unit of
    width is made the total with the width proposed beside it, or else the coupon's own (amendment 8)."""
    for p in [p for p in kept.proposals if "/" in (p["unit"] or "") and offered[p["key"]].get("unit") in COUPON_UNITS]:
        force_unit = offered[p["key"]]["unit"]
        width_unit = "mm" if COUPON_UNITS[force_unit][1] == "SI" else "in"
        proposed = next((q for q in kept.proposals if q["key"] == "width"), None)
        width = _decimal(proposed["value"] if proposed else str(form.get("width") or ""))
        force, length = p["unit"].split("/")
        total = line_load_total(Decimal(p["value"]), (force, length), width, width_unit, force_unit) if width and width > 0 else None
        if not isinstance(total, Decimal):
            kept.proposals.remove(p)
            kept.dropped.append({"key": p["key"], "reason": total or f"{p['value']} {force}/{length} is a load per unit of width: the force is "
                                 f"that times the width, and no width is stated; give the width, or the total force"})
            continue
        p.update(value=_written(total), unit=force_unit, written_value=p["value"], written_unit=f"{force}/{length}",
                 across=f"{_written(width)} {width_unit}")
    for p in [p for p in kept.proposals if p["key"] == "symmetric" and p["value"] == "yes" and not MIRRORED.search(p["quote"])]:
        kept.proposals.remove(p)
        kept.dropped.append({"key": "symmetric", "reason": "the quoted words do not say the stack is mirrored: plies listed whole are not mirrored again"})
    stated = plies_stated(message)
    for p in [p for p in kept.proposals if p["key"] == "layup"]:
        parts = _layup_parts(p["value"])
        built = len(parts[0]) * (2 if parts[1] else 1) if parts else None
        if stated is not None and built is not None and built != stated:
            kept.proposals.remove(p)
            kept.dropped.append({"key": "layup", "reason": f"the layup builds {built} plies and the message says {stated}"})
        elif parts and len(parts[0]) > _ply_rows():
            kept.proposals.remove(p)
            kept.dropped.append({"key": "layup", "reason": f"the layup lists {len(parts[0])} plies and the page has {_ply_rows()} ply rows"})


# A laminate's total thickness where the row takes one ply's (amendment 9): the words that call a number the whole stack's thickness, and
# those that call it one ply's, in the singular or the plural ("five total thicknesses"). Only such words make a total: "0.125 mm thick"
# alone stays one ply's thickness, as written.
_STACK = r"(?:total|overall|whole|laminate|plate|panel|skin|wall|stack|coupon|specimen)"
TOTAL_THICKNESS = re.compile(rf"\b{_STACK}(?:'s)?\s+thickness(?:es)?\b|\bthickness(?:es)?\s+(?:of\s+the\s+{_STACK}\b|h\b)|(?<![a-z0-9_])h\s*="
                             rf"|\bthick\s+{_STACK}\b|\b{_STACK}\s+(?:is\s+)?\d+(?:\.\d+)?\s*[a-z]*\s+thick\b"
                             r"|\b(?:in\s+total|in\s+all|altogether|all\s+told)\b|\ba\s+total\s+of\b|\d\s*[a-z]*\s+(?:thick\s+)?total\b")
ONE_PLY = re.compile(r"\bply(?:'s)?\s+thickness(?:es)?\b|\bthickness(?:es)?\s+(?:of\s+)?(?:each|every|one|a)\s+ply\b|\b(?:per|each|every|one)\s+ply\b"
                     r"|\bplies\s+(?:are\s+|of\s+)?\d+(?:\.\d+)?\s*[a-z]*\s+(?:thick|each)\b"
                     # "eight layers, 0.15 mm apiece": the size of one, whatever total follows it (ADR-0088 amendment 23)
                     r"|\d\s*[a-z]+\s+(?:thick\s+)?(?:apiece|each)\b|\b(?:plies|layers|laminae)\s*,?\s+(?:each\s+)?(?:of\s+)?\d+(?:\.\d+)?\s*[a-z]*\s+(?:thick\s+)?(?:apiece|each)\b")


def _clause_of(message: str, quote: str) -> str | None:
    """The clause of the message the quote stands in: from the last full stop, semicolon, comma or line before it to the first after it
    (a decimal point is no full stop); None when the quote is not words of the message."""
    m, q = _plain(message), _plain(quote)
    at = m.find(q)
    if not q or at < 0:
        return None
    ends = [e.end() for e in re.finditer(r"[;,\n]|\.(?!\d)", m[:at])]
    after = re.search(r"[;,\n]|\.(?!\d)", m[at + len(q):])
    return m[ends[-1] if ends else 0: at + len(q) + (after.start() if after else len(m))]


def thickness_is_total(quote: str, asked: str | None = None, message: str | None = None) -> bool:
    """Whether a ply thickness proposed is the laminate's total: its quoted words call it the whole stack's and not one ply's; or they call
    it neither and the clause of the message they stand in does ("the laminate is 2 mm thick in total", quoted "2 mm thick"); or none of
    these say, and the chat's own question the message answers asked first for the total (a bare "3 mm" after "Which total thickness
    h ...?")."""
    q = _plain(quote)
    if ONE_PLY.search(q):
        return False
    if TOTAL_THICKNESS.search(q):
        return True
    clause = _clause_of(message, quote) if message else None
    if clause and ONE_PLY.search(clause):
        return False
    if clause and TOTAL_THICKNESS.search(clause):
        return True
    if not asked:
        return False
    total, one = TOTAL_THICKNESS.search(_plain(asked)), ONE_PLY.search(_plain(asked))
    return total is not None and (one is None or total.start() < one.start())


def _plies_built(layup: str) -> int | None:
    """The plies a layup as written builds, its mirror counted; None for a layup the setup does not read whole."""
    parts = _layup_parts(layup) if layup.strip() else None
    return len(parts[0]) * (2 if parts[1] else 1) if parts else None


# The axis a message counts its ply angles from (amendment 9), as the page's axes name it: x across the width, y along the length (ADR-0065).
_AXIS = r"(x|y|length|width|load|loading direction|pull|span)"
_THE = r"(?:the\s+)?(?:direction\s+of\s+(?:the\s+)?)?(?:(?:applied|tensile|compressive|axial|in-plane)\s+)?"
_REFERENCE = (
    re.compile(rf"(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:is\s+|runs\s+|lies\s+|points\s+)?(?:along|parallel\s+to)\s+{_THE}{_AXIS}(?![a-z0-9])"),
    # the 0 degree plies or fibres said to run along an axis or the load, and 0 degrees "in the" load's or an axis's direction (ADR-0088
    # amendment 22); the degrees must be written there, as "0 in" is also a length
    re.compile(rf"(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:plies|ply|fib(?:re|er)s?|layers?|tapes?)\s+(?:are\s+|is\s+)?"
               rf"(?:run(?:s|ning)?\s+|l(?:ie|ies|ying)\s+|laid\s+|oriented\s+|point(?:s|ing)?\s+)?(?:along|parallel\s+to)\s+{_THE}{_AXIS}(?![a-z0-9])"),
    re.compile(r"(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)\s+(?:is\s+|runs\s+|lies\s+|points\s+)?in\s+the\s+(?:direction\s+of\s+the\s+)?"
               r"(loading direction|load|pull|x|y)(?:[\s-]*(?:axis|direction))?(?![a-z0-9])"),
    re.compile(rf"\b(?:angles?|plies|orientations?|fibre\s+angles?|fiber\s+angles?)\b[^.;:]{{0,40}}?\b(?:from|relative\s+to|with\s+respect\s+to)"
               rf"\s+(?:the\s+)?{_AXIS}(?:[\s-]*axis)?(?![a-z0-9])"),
    # the angle said to be the one between the fibres and an axis, either named first (ADR-0088 amendment 20)
    re.compile(rf"\bangles?\b[^.;:]{{0,40}}?\bbetween\s+(?:the\s+|its\s+)?fib(?:re|er)s?(?:\s+direction)?\s+and\s+(?:the\s+)?{_AXIS}"
               rf"(?:[\s-]*axis)?(?![a-z0-9])"),
    re.compile(rf"\bangles?\b[^.;:]{{0,40}}?\bbetween\s+(?:the\s+)?{_AXIS}(?:[\s-]*axis)?\s+and\s+(?:the\s+|its\s+)?fib(?:re|er)s?\b"),
    # what 0 degrees stands for, said of the fibres: "0 deg means fibres running along y", "at 0 the fibre is parallel to x" (amendment 23)
    re.compile(rf"(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s*,?\s+(?:(?:means|meaning|denotes|indicates|has|have|having|being|is|puts|=)\s+)?(?:that\s+|when\s+|where\s+)?"
               rf"(?:the\s+|its\s+|a\s+ply's\s+)?fib(?:re|er)s?\s+(?:direction\s+)?(?:(?:that\s+)?(?:are|is)\s+)?"
               rf"(?:run(?:s|ning)?\s+|l(?:ie|ies|ying)\s+|laid\s+|oriented\s+|point(?:s|ing)?\s+)?(?:along|parallel\s+to)\s+{_THE}{_AXIS}(?![a-z0-9])"),
)
_AXIS_OF = {"x": "x", "width": "x", "y": "y", "length": "y", "span": "y"}
_LOAD_NAMES = ("load", "loading direction", "pull")
# the 0 degree plies or fibres said to run lengthwise or widthwise, along the length or the width (ADR-0088 amendment 19): the page's
# length is its y whatever the message calls its own axes
_LENGTHWISE = re.compile(r"(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:plies|ply|fib(?:re|er)s?|layers?|tapes?)\s+(?:are\s+|is\s+)?"
                         r"(?:run(?:s|ning)?|l(?:ie|ies|ying)|laid|oriented|point(?:s|ing)?|going)\s+"
                         r"(lengthwise|widthwise|longitudinally|along\s+(?:the\s+|its\s+)?(?:length|width))\b")
# A message whose x runs along the length or the load: its axes are the page's turned, so x there is the page's y.
X_ALONG_LENGTH = re.compile(r"(?<![a-z0-9])x(?:[\s-]*axis)?\s+(?:runs\s+|is\s+|lies\s+|points\s+)?(?:along|parallel\s+to)\s+(?:the\s+)?"
                            r"(length|load|loading direction|pull|span)\b")
# The way an in-plane load runs (ADR-0088 amendment 22), said with the words that load: along an axis or a side ("pull ... with 2 kN along
# x"), or by the straight edge it acts on ("the right edge is pulled"), an edge's load being across the plate from it.
_LOADS = r"\b(?:pull(?:s|ed|ing)?|stretch(?:es|ed|ing)?|compress(?:es|ed|ing|ion)?|squeez(?:e|es|ed|ing)|push(?:es|ed|ing)?|tension|load(?:s|ed|ing)?|force)\b"
_BETWEEN = r"((?:[^.,;:]|[.,](?=\d)){0,60}?)"
_EDGE = r"(?:edge-(left|right|bottom|top)|(left|right|bottom|top|lower|upper)(?:[\s-]*hand)?\s+(?:edge|side|end)|edges?\s+(?:at\s+|where\s+)?([xy])\s*=)"
_LOAD_WAY = re.compile(rf"{_LOADS}{_BETWEEN}\b(?:(?:along|in|parallel\s+to)\s+(?:the\s+|its\s+)?[+-]?(x|y|width|length)(?![a-z0-9])(?!\s*=)|(width|length)wise\b)")
_LOAD_EDGE = (re.compile(rf"{_LOADS}{_BETWEEN}{_EDGE}(?!\s+(?:is\s+|are\s+)?(?:held|clamped|fixed|free|supported|restrained|pinned|gripped)\b)"),
              re.compile(rf"()\b{_EDGE}[^.,;:]{{0,12}}?\s+(?:is|are|gets|carries|takes)\s+(?:then\s+|being\s+|a\s+)?{_LOADS}"),
              re.compile(rf"()\band\s+(?:the\s+)?{_EDGE}\s+(?:with|by)\s+(?=\d)"))  # "... and the top edge with 1 kN"
_ZERO_BEFORE = re.compile(r"(?:(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?|\bfib(?:re|er)s?|\bpl(?:y|ies)|\bangles?)\s*(?:is|are|run(?:s|ning)?|lie(?:s)?|laid|counted)?\s*$")
_HOLDS = re.compile(r"\b(?:hold|held|holding|clamp|fix|support|restrain|pin|grip)")


def _load_ways(plain: str) -> set[str]:
    """The axes or sides the message says a load runs along, in its own words: "x", "y", "width", "length"."""
    return {m.group(2) or m.group(3) for m in _LOAD_WAY.finditer(plain) if not _ZERO_BEFORE.search(m.group(1)) and not _HOLDS.search(m.group(1))}


def _load_axes(plain: str, turned: bool | None) -> set[str]:
    """The page's axes a plate's in-plane load is said to run along; `turned` whether the message's x is the page's y, None when its
    letters are themselves named by the load, so only an edge or a side says which way it runs."""
    letters = {"x": "y", "y": "x"} if turned else {"x": "x", "y": "y"}
    ways = _load_ways(plain)
    axes = {_AXIS_OF[w] for w in ways if w not in letters} | ({letters[w] for w in ways if w in letters} if turned is not None else set())
    if axes:
        return axes
    for pattern in _LOAD_EDGE:
        for m in pattern.finditer(plain):
            if _HOLDS.search(m.group(1)):
                continue
            side, letter = m.group(2) or m.group(3), m.group(4)
            if side:
                axes.add("x" if side in ("left", "right") else "y")
            elif turned is not None:
                axes.add(letters[letter])
    return axes


def x_along_length(plain: str, plate: bool = True) -> bool:
    """Whether the message's x is the page's y, the length: it says so, or its x runs along the load and the load runs along the length.
    A coupon's load always does, so a coupon pulled along x has its x along the length; a plate's runs as the message says it does, and
    along the length where it does not say (ADR-0088 amendment 22)."""
    named = [m.group(1) for m in X_ALONG_LENGTH.finditer(plain)]
    if any(w in ("length", "span") for w in named):
        return True
    if not plate:
        ways = _load_ways(plain)
        return bool(named) or "x" in ways and "y" not in ways
    return bool(named) and _load_axes(plain, None) != {"x"}


# A message that sets its own x and y ("let x and y follow the sides", "the x axis along ...", "x runs along"): its angles may count
# from its x, so a layup with no axis named is asked about, not copied.
OWN_AXES = re.compile(r"\b(?:take|let|choose|define|put|place)\s+(?:the\s+)?(?:axes\s+)?x\b|(?<![a-z0-9])x(?:\s+and\s+y)?(?:[\s-]*ax[ie]s)?\s+"
                      r"(?:runs?\s+|lies?\s+|is\s+|are\s+|points?\s+)?(?:along|parallel\s+to)\b|\bx[\s-]*axis\b")


# 0 degrees named by a side's size ("0 is parallel to the 30 in side", "0 deg along the 600 mm edge"), and the axis the message
# gives that size ("30 in along x", "x runs along its 600 mm edge"): the reference is that axis (ADR-0088
# amendment 17)
_SIZE = r"(\d+(?:\.\d+)?)\s*(?:mm|cm|m|in|inch|inches|ft|\"|'')?"
_SIDE_REFERENCE = re.compile(rf"(?<![a-z0-9.])0\s*(?:°|º|deg(?:rees?)?)?\s+(?:(?:direction|axis|fib(?:re|er)\s+direction)\s+)?"
                             rf"(?:means\s+|is\s+|runs\s+|lies\s+|points\s+|lying\s+|pointing\s+)?(?:(?:the\s+)?fib(?:re|er)s?\s+)?"
                             rf"(?:run(?:ning)?\s+)?(?:along|parallel\s+to)\s+(?:the\s+)?{_SIZE}\s*(?:long\s+)?(?:side|edge)s?\b")
_SIZE_AXIS = (re.compile(rf"(?<![a-z0-9.]){_SIZE}\s+(?:long\s+)?(?:in|along)\s+(?:the\s+)?([xy])(?:[\s-]*(?:axis|direction))?(?![a-z0-9])"),
              re.compile(rf"(?<![a-z0-9])([xy])(?:[\s-]*axis)?\s+(?:runs\s+|is\s+|lies\s+)?(?:along|parallel\s+to)\s+(?:its\s+|the\s+)?{_SIZE}\s*"
                         rf"(?:long\s+)?(?:side|edge)"),
              # the axis letter first, then the side's size it is given to by a short verb (ADR-0088 amendment 18)
              re.compile(rf"(?<![a-z0-9])([xy])(?:[\s-]*axis)?\s+(?:for|names|denotes|marks|is)\s+(?:the\s+)?{_SIZE}\s*"
                         rf"(?:long\s+)?(?:direction|side|edge|span|dimension)"),
              # a size with its axis in brackets after it (ADR-0088 amendment 19)
              re.compile(rf"(?<![a-z0-9.]){_SIZE}\s*\(\s*(?:our\s+|the\s+|its\s+)?([xy])(?:[\s-]*(?:axis|direction))?\s*\)"))


def _sizes(plain: str) -> dict[Decimal, set[str]]:
    """The sizes the message gives along its own x or y, each with the axes it is given along."""
    sizes: dict[Decimal, set[str]] = {}
    for pattern in _SIZE_AXIS:
        for m in pattern.finditer(plain):
            size, axis = (m.group(1), m.group(2)) if m.group(1)[0].isdigit() else (m.group(2), m.group(1))
            sizes.setdefault(Decimal(size), set()).add(axis)
    return sizes


def _side_axes(plain: str) -> set[str]:
    """The message's own axes named as 0 degrees by a side's size, found by the size the message gives along x or y."""
    sizes = _sizes(plain)
    named: set[str] = set()
    for m in _SIDE_REFERENCE.finditer(plain):
        named |= sizes.get(Decimal(m.group(1)), set())
    return named


def angle_reference(message: str, plate: bool = True) -> str | None:
    """The page's axis the message counts its ply angles from, "x" or "y"; "both" where it names both; None where it names neither. A
    message whose x runs along the length has its x and y read as the page's y and x. 0 degrees may be named by a side's size whose
    axis the message gives (`_side_axes`), or by the load, which runs along a coupon's length and, on a plate, the way the message says
    it does (ADR-0088 amendment 22)."""
    plain = _plain(message)
    turned = x_along_length(plain, plate)
    words = {m.group(1) for pattern in _REFERENCE for m in pattern.finditer(plain)}
    own = {_AXIS_OF[w] for w in words if w in ("x", "y")} | _side_axes(plain)  # the message's own axes
    page = {_AXIS_OF[w] for w in words if w in ("width", "length", "span")}  # the page's: its length and width
    page |= {"x" if "width" in m.group(1) else "y" for m in _LENGTHWISE.finditer(plain)}
    if words & set(_LOAD_NAMES):
        page |= (_load_axes(plain, None if any(m.group(1) in _LOAD_NAMES for m in X_ALONG_LENGTH.finditer(plain)) else turned) if plate else set()) or {"y"}
    if turned:
        own = {"y" if axis == "x" else "x" for axis in own}
    named = own | page
    return "both" if len(named) > 1 else named.pop() if named else None


def turned_from_x(angle: Decimal) -> Decimal:
    """A ply's angle counted from x as the page counts it, from y (ADR-0065: the fibre lies at the stated angle plus 90 degrees from x):
    the angle less 90 degrees, brought into (-90, 90] since a fibre has no arrow. 0 becomes 90, 90 becomes 0, 45 becomes -45."""
    turned = angle - 90
    while turned <= -90:
        turned += 180
    while turned > 90:
        turned -= 180
    return turned


def _angle_text(angle: Decimal) -> str:
    return _written(angle) if angle != 0 else "0"


def _turn_layup(layup: str) -> str | None:
    """A layup as written, counted from x, written again counted from y: every ply turned, its mirror kept ("[0/90]2s" -> "[90/0/90/0]s")."""
    parts = _layup_parts(layup)
    if parts is None:
        return None
    angles, mirrored = parts
    return "[" + "/".join(_angle_text(turned_from_x(Decimal(str(a)))) for a in angles) + "]" + ("s" if mirrored else "")


# A ply's fibres given as the axis they run along (ADR-0088 amendment 15): "along x", "parallel to y", "in the x direction", "x-direction",
# or a table's cell that is the axis alone. The message's x and y are the page's (x across the width, y along the length), turned where
# the message says its x runs along the length.
_FIBRE_AXIS = re.compile(r"(?:\b(?:along|parallel\s+to|in)\s+(?:the\s+)?([xy])(?:[\s-]*(?:axis|direction))?|(?<![a-z0-9=])([xy])[\s-]*(?:axis|direction))"
                         r"(?![a-z0-9=])")
_LIST_WORDS = (r"\b(?:and|then|fibres?|fibers?|run(?:s|ning)?|lie|lies|ply|plies|layers?|the|counting|counted|from|underside|bottom|"
               r"top|upper|lower|face|up|upwards?|down|downwards?|first|last|to|each|is|are|in|order)\b")
_TABLE_ROW = re.compile(r"^\s*\|(.+)\|\s*$")
_FIBRE_HEAD = re.compile(r"\b(?:fib(?:re|er)s?|direction|orientation|runs?|along)\b")
_BOTTOM_FIRST = re.compile(r"\b(?:bottom|underside|lower(?:most)?\s+face|lowest)\b[^.;:]{0,30}?\b(?:first|up(?:wards?)?)\b"
                           r"|\bfrom\s+(?:the\s+)?(?:bottom|underside|lower\s+face)\b")
_TOP_FIRST = re.compile(r"\b(?:top|upper(?:most)?\s+face|uppermost)\b[^.;:]{0,30}?\b(?:first|down(?:wards?)?)\b"
                        r"|\bfrom\s+(?:the\s+)?(?:top|upper\s+face)\b")


def _fibre_rows(words: str) -> list[str] | None:
    """The axes a table's fibre column gives, row by row: the column whose head names the fibres or their direction and whose every
    cell is x or y (or "along x"). None when the words hold no such table."""
    rows = [[cell.strip() for cell in m.group(1).split("|")] for line in words.splitlines() if (m := _TABLE_ROW.match(line))]
    rows = [r for r in rows if not all(re.fullmatch(r":?-{2,}:?", c) for c in r)]  # a markdown rule row
    if len(rows) < 3:
        return None
    head, body = rows[0], rows[1:]
    for col, title in enumerate(head):
        if not _FIBRE_HEAD.search(_plain(title)):
            continue
        cells = [_plain(r[col]) if col < len(r) else "" for r in body]
        axes = [m.group(1) or m.group(2) if (m := _FIBRE_AXIS.fullmatch(c)) else c if c in ("x", "y") else None for c in cells]
        if all(axes):
            return [str(a) for a in axes]
    return None


# A cross-ply layup said by its outer and inner plies (ADR-0088 amendment 16): "the two outer plies run along x, the two inner along y",
# "both face layers lengthwise and the core ply across the width". A group is its count, where it lies and its plies; its fibres run
# along an axis or along (or across, spanning) one of the plate's sizes: the width is the page's x, the length its y.
_COUNT = r"\d+|" + "|".join(sorted(["one", *COUNT_WORDS], key=len, reverse=True))
_GROUP = re.compile(rf"\b(?:(?P<n>{_COUNT}|both|the)\s+)?(?:(?P<k>{_COUNT})\s+)?(?P<where>outside|outer(?:most)?|surface|face|skin|"
                    r"inside|inner(?:most)?|middle|central|centre|center|core)\s+(?P<noun>layers?|plies|ply|laminae|lamina|sheets?)\b"
                    # the plies first, then where they lie: "the ply between", "two layers on the outside" (ADR-0088 amendment 21)
                    rf"|\b(?:(?P<n2>{_COUNT}|both|the)\s+)?(?:(?P<k2>{_COUNT})\s+)?(?P<noun2>layers?|plies|ply|laminae|lamina|sheets?)\s+"
                    r"(?:(?P<between>(?:in[\s-]*)?between|(?:in|at)\s+the\s+(?:middle|centre|center|core)|inside)|"
                    r"(?P<faces>(?:on|at)\s+the\s+(?:outside|faces|surfaces)))\b(?!\s+(?:the\s+)?(?:grips?|tabs?|supports?|rollers?))")
_ONE_PLY = ("layer", "ply", "lamina", "sheet")  # one ply, where no count is given: "the middle ply"
_INNER = ("inside", "inner", "innermost", "middle", "central", "centre", "center", "core")
_SIZE_WAY = re.compile(r"\b(?:along|across|parallel\s+to|spanning)\s+(?:the\s+|its\s+)?(?:\d+(?:\.\d+)?\s*(?:mm|cm|m|in|inch(?:es)?|ft)\.?"
                       r"\s+)?(width|length)\b|\b(width|length)wise\b")
_EACH_FACE = re.compile(r"^\s*(?:\w+\s+){0,2}?(?:on|at)\s+(?:each|either|both)\s+(?:faces?|sides?|surfaces?)\b")
_TOTAL = re.compile(rf"\b({_COUNT})[\s-](?:(?:unidirectional|ud|equal|identical|bonded|separate)\s+)?(?:layers?|plies|ply)\b")


def _count(word: str | None) -> int | None:
    if word is None:
        return None
    return int(word) if word.isdigit() else {"one": 1, **COUNT_WORDS}.get(word)


def _group_layup(plain: str, before: str, message: str, swap: bool) -> tuple[str, str] | str | None:
    """A layup said by its outer and inner plies' fibre directions, read into the page's angles counted from y: None when the words
    name no outer and inner plies, the reason when they do and it cannot be read."""
    groups = list(_GROUP.finditer(plain))
    if not groups:
        return None

    def kind_of(g: re.Match[str]) -> str:
        return "inner" if g.group("where") in _INNER or g.group("between") else "outer"

    kinds = {kind_of(g) for g in groups}
    if kinds != {"inner", "outer"} or len(groups) != 2:
        return None if len(kinds) == 1 and len(groups) == 1 else (
            "the plies are said as outer and inner groups that do not make one outer and one inner group: write the layup ply by ply")
    page = {"x": "0" if swap else "90", "y": "90" if swap else "0"}
    read: dict[str, tuple[int | None, str]] = {}
    for i, g in enumerate(groups):
        span = plain[g.end():groups[i + 1].start() if i + 1 < len(groups) else len(plain)]
        ways = {("x" if (m.group(1) or m.group(2)) == "width" else "y", "size") for m in _SIZE_WAY.finditer(span)}
        ways |= {(m.group(1) or m.group(2), "axis") for m in _FIBRE_AXIS.finditer(span)}
        angles = {page[a] if how == "axis" else ("90" if a == "x" else "0") for a, how in ways}
        kind = kind_of(g)
        if len(angles) != 1:
            return (f"the {kind} plies' fibres are not said along one axis or one of the plate's sizes: say which way they run (along x or "
                    "y, or along the width or the length)")
        first, second = g.group("n") or g.group("n2"), g.group("k") or g.group("k2")
        n = _count(second) or (_count(first) if first not in (None, "the") else None)
        if first == "both":
            n = 2
        if n is None and (g.group("noun") or g.group("noun2")) in _ONE_PLY:
            n = 1
        if n is not None and kind == "outer" and _EACH_FACE.match(span):
            n *= 2
        read[kind] = (n, angles.pop())
    totals = {c for m in _TOTAL.finditer(before + " " + plain) if (c := _count(m.group(1)))}
    if len(totals) != 1:
        totals = {c for m in _TOTAL.finditer(_plain(message)) if (c := _count(m.group(1)))}
    totals.discard(1)  # "for one ply: E1 = ..." counts no laminate
    total = next(iter(totals)) if len(totals) == 1 else None
    (outer, outer_angle), (inner, inner_angle) = read["outer"], read["inner"]
    if outer is None and inner is not None and total is not None:
        outer = total - inner
    if inner is None and outer is not None and total is not None:
        inner = total - outer
    if outer is None or inner is None:
        return "the words do not say how many plies are outer and how many inner: give each group's count or the layup ply by ply"
    if total is not None and outer + inner != total:
        return f"the outer and inner plies make {outer + inner}, and the words give {total} plies: write the layup ply by ply"
    if outer % 2 or inner < 1 or outer < 2 or outer + inner > MAX_LISTED:
        return "the outer plies do not split evenly over the two faces: write the layup ply by ply"
    angles = [outer_angle] * (outer // 2) + [inner_angle] * inner + [outer_angle] * (outer // 2)
    layup = "[" + "/".join(angles) + "]"
    working = (f"read as {outer // 2} outer on each face and {inner} inner: along the width is 90, along the length is 0, counted from the "
               "length" + (", x running along it" if swap else ""))
    return layup, working


# A layup listed ply by ply, one ply to a line (or between semicolons), each line the ply's fibre axis and its own thickness:
# "layer 1 - fibres along y - 0.4 mm", "layer 2: parallel to x, 0.25 mm" (ADR-0088 amendment 17). Read by the server, never the model.
_PLY_LINE = re.compile(r"^\s*(?:(?:ply|layer|lamina)\s*)?(?:#?(?:\d+|[a-z])\b\s*)?[-–:.)]*\s*(?:(?:the\s+)?fib(?:re|er)s?\s+)?(?:run(?:s|ning)?\s+)?"
                       r"(?:along|parallel\s+to|in)\s+(?:the\s+)?([xy])(?:[\s-]*(?:axis|direction))?\s*[-–,:;]*\s*"
                       r"(?:(\d+(?:\.\d+)?|\.\d+)\s*(mm|in|inch|inches)\b(?:\s+thick)?)?\s*[.;,]?\s*$")
LENGTH_IN_MM = {"mm": Decimal(1), "in": Decimal("25.4"), "inch": Decimal("25.4"), "inches": Decimal("25.4")}


def plies_by_line(words: str) -> list[tuple[str, Decimal | None]] | None:
    """A layup written one ply to a line, each line its fibre axis (x or y) and, on every line or on none, its own thickness: the plies
    as listed, each (axis, thickness in mm or None). None when the words are not such a list (fewer than two plies, a line that is not
    one ply, thicknesses on some lines only)."""
    lines = [_plain(line) for line in re.split(r"\r?\n|\r|;", words) if line.strip()]
    if len(lines) < 2 or len(lines) > MAX_LISTED:
        return None
    plies: list[tuple[str, Decimal | None]] = []
    for line in lines:
        m = _PLY_LINE.match(line)
        if m is None:
            return None
        number = m.group(2)
        plies.append((m.group(1), Decimal(number) * LENGTH_IN_MM[m.group(3)] if number and m.group(3) else None))
    if len({t is None for _, t in plies}) > 1:
        return None
    return plies


# The same list with the thickness first, or the fibres' way said by one of the plate's sizes, the axis in brackets beside it or not:
# "0.3 mm widthwise (along x)", "0.5 mm, fibres lengthwise", "ply 2: 0.3 mm along y again" (ADR-0088 amendment 23)
_PLY_NUMBER = re.compile(r"^\s*(?:(?:ply|layer|lamina)\s*#?(?:\d+|[a-z])\b|#?\d+(?=\s*[).:](?!\d))|[-•])?\s*(?:[):,–-]|\.(?!\d))*\s*")
_PLY_THICK = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?|\.\d+)\s*(mm|in|inch|inches)\b\.?(?:\s+thick)?")
_PLY_WORDS = (r"\b(?:with|its|the|all|fib(?:re|er)s?|run(?:s|ning)?|l(?:ie|ies|ying)|laid|is|are|again|also|too|then|and|next|on|top|of|it|one|a|"
              r"ply|plies|layer|direction|axis|unidirectional|ud|thick)\b")


def _ply_items(words: str) -> list[tuple[str | None, str | None, Decimal | None]] | None:
    """A layup listed ply by ply, each item its thickness and its fibres' way: per ply the message's axis (x or y) where it is written,
    the plate's size its fibres run along (width or length) where that is, and its thickness in mm. None when the words are no such list."""
    items = [item for item in re.split(r"\r?\n|\r|;", words) if item.strip()]
    if len(items) < 2 or len(items) > MAX_LISTED:
        return None
    plies: list[tuple[str | None, str | None, Decimal | None]] = []
    for item in items:
        rest = _PLY_NUMBER.sub("", _plain(item), count=1)
        thick, axes = list(_PLY_THICK.finditer(rest)), {m.group(1) or m.group(2) for m in _FIBRE_AXIS.finditer(rest)}
        ways = {m.group(1) or m.group(2) for m in _SIZE_WAY.finditer(rest)}
        if len(thick) > 1 or len(axes) > 1 or len(ways) > 1 or not (axes or ways):
            return None
        for pattern in (_PLY_THICK, _FIBRE_AXIS, _SIZE_WAY, re.compile(_PLY_WORDS)):
            rest = pattern.sub(" ", rest)
        if re.search(r"[a-z0-9]", rest):
            return None  # words beyond a ply's thickness and its fibres' way: not a list of plies
        plies.append((axes.pop() if axes else None, ways.pop() if ways else None,
                      Decimal(thick[0].group(1)) * LENGTH_IN_MM[thick[0].group(2)] if thick else None))
    if len({t is None for *_, t in plies}) > 1:
        return None
    return plies


def _item_axes(items: list[tuple[str | None, str | None, Decimal | None]], swap: bool) -> list[str] | str:
    """The message's axis of each listed ply: the one written, else the one its size runs along (the width is the page's x, the length its
    y). The reason when one list's words give a size two axes."""
    of_size = {way: {axis for axis, w, _ in items if w == way and axis} for way in ("width", "length")}
    if any(len(axes) > 1 for axes in of_size.values()) or (of_size["width"] and of_size["width"] == of_size["length"]):
        return "the list of plies gives the plate's width or length two axes: say which axis each runs along"
    page = {"width": "y" if swap else "x", "length": "x" if swap else "y"}
    for way, other in (("width", "length"), ("length", "width")):  # the list's own words for one size settle the other
        if of_size[way]:
            page[way] = next(iter(of_size[way]))
            page[other] = "y" if page[way] == "x" else "x"
    return [axis or page[str(way)] for axis, way, _ in items]


def listed_thicknesses(words: str, before: str) -> list[Decimal] | None:
    """Each ply's thickness in mm, bottom ply first, of a layup listed ply by ply with a thickness on every line; None otherwise, or when
    the list does not say which face it starts at and that matters."""
    lined = plies_by_line(words)
    found = [t for _, t in lined] if lined else [t for *_, t in _ply_items(words) or []]
    if not found or any(t is None for t in found):
        return None
    thick = [t for t in found if t is not None]
    said = _plain(before) + " " + _plain(words)
    bottom, top = bool(_BOTTOM_FIRST.search(said)), bool(_TOP_FIRST.search(said))
    if bottom == top and thick != thick[::-1]:
        return None
    return thick[::-1] if top and not bottom else thick


# A layup given as a bare list of ply angles ("30, -30, 0 and 90 degrees"), three or more, in words that speak of plies or angles
# (ADR-0088 amendment 23). In brackets the page reads it itself.
_ONE_ANGLE = r"[-+]?\d{1,2}(?:\.\d+)?\s*(?:°|º|deg(?:rees?)?\b)?"
_ANGLE_LIST = re.compile(rf"(?<![\w.,/\[+-])(?<!, )(?<!\d and ){_ONE_ANGLE}(?:\s*(?:,\s*(?:and\s+|then\s+)?|\band\s+|/\s*){_ONE_ANGLE}){{2,}}(?![\w/\]]|\.\d)")
_OF_ANGLES = re.compile(r"\b(?:angles?|orientations?|orientated|oriented|fib(?:re|er)s?|pl(?:y|ies)|lay-?up|stack(?:ing)?|layers?|laminae?|degrees?|deg)\b|°|º")


def listed_angles(words: str, before: str, message: str) -> tuple[str, None] | tuple[None, str] | None:
    """A layup written as a bare list of ply angles, as the page writes one, bottom ply first: (layup, None); (None, reason) when the
    list cannot be read; None when the words hold no such list, or more than one."""
    plain, lead = _plain(words), _plain(before)
    found = [m for m in _ANGLE_LIST.finditer(plain) if _OF_ANGLES.search(m.group()) or _OF_ANGLES.search((lead + " " + plain[:m.start()])[-60:])]
    if len(found) != 1:
        return None
    angles = [Decimal(a) for a in re.findall(r"[-+]?\d+(?:\.\d+)?", found[0].group())]
    if len(angles) > MAX_LISTED or any(abs(a) > 90 for a in angles):
        return None
    stated = plies_stated(message)
    if stated is not None and stated != len(angles):
        return None, f"the list gives {len(angles)} plies and the words say {stated}: write the layup ply by ply"
    said = lead + " " + plain
    bottom, top = bool(_BOTTOM_FIRST.search(said)), bool(_TOP_FIRST.search(said))
    if bottom and top:
        return None, "the words say the plies are listed from the bottom and from the top: say which face the list starts at"
    if not bottom and not top and angles != angles[::-1]:
        return None, "the ply angles are listed without the face the list starts at: say whether the first is the bottom or the top ply"
    return "[" + "/".join(_angle_text(a) for a in (angles[::-1] if top else angles)) + "]", None


# Plies named by their numbers in groups, each group's fibres along an axis or a side ("plies 1 and 4 run along y; plies 2 and 3 along the
# long side"), the side named by its size or as the long or short one (ADR-0088 amendment 19)
_NUMBERED = re.compile(r"\bplies\s+(\d+(?:\s*(?:,\s*and|,|and|&)\s*\d+)+)\s+(?:(?:have|has|with)\s+)?(?:(?:their|its|the)\s+)?"
                       r"(?:fib(?:re|er)s?\s+)?(?:(?:are\s+|is\s+)?(?:run(?:s|ning)?|l(?:ie|ies|ying)|laid|oriented|point(?:s|ing)?)\s+)?"
                       r"(?:along|parallel\s+to)\s+(?:the\s+|its\s+)?(x|y|long(?:er)?|short(?:er)?|\d+(?:\.\d+)?\s*(?:mm|cm|m|in|inch|inches|ft)?)"
                       r"(?:[\s-]*(?:axis|direction|sides?|edges?))?(?![a-z0-9])"
                       r"|\bply\s+(\d+)\s+(?:has\s+|with\s+)?(?:(?:its|the)\s+)?(?:fib(?:re|er)s?\s+)?(?:(?:is\s+)?(?:run(?:s|ning)?|l(?:ies|ying)|laid|"
                       r"oriented|point(?:s|ing)?)\s+)?(?:along|parallel\s+to)\s+(?:the\s+|its\s+)?(x|y|long(?:er)?|short(?:er)?|"
                       r"\d+(?:\.\d+)?\s*(?:mm|cm|m|in|inch|inches|ft)?)(?:[\s-]*(?:axis|direction|sides?|edges?))?(?![a-z0-9])")
_LOWEST = re.compile(r"\bply\s+(\d+)\s+(?:is\s+)?(?:the\s+)?(?:lowest|bottom(?:most)?|lowermost|at\s+the\s+bottom|nearest\s+the\s+bottom)\b")
_HIGHEST = re.compile(r"\bply\s+(\d+)\s+(?:is\s+)?(?:the\s+)?(?:highest|top(?:most)?|uppermost|at\s+the\s+top|nearest\s+the\s+top)\b")


def _numbered_layup(plain: str, message: str) -> list[str] | str | None:
    """The message's axis of each ply, in the plies' numbers' order, from groups of numbered plies (`_NUMBERED`); the reason they
    cannot be read; None when the words name no such groups."""
    found = list(_NUMBERED.finditer(plain))
    if not found:
        return None
    text = _plain(message)
    sizes = {size: axes for size, axes in _sizes(text).items() if len(axes) == 1}
    by_axis = {next(iter(axes)): size for size, axes in sizes.items()}
    axis_of: dict[int, str] = {}
    for m in found:
        numbers, side = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
        side = side.strip()
        if side in ("x", "y"):
            axis = side
        elif side.startswith(("long", "short")):
            if set(by_axis) != {"x", "y"} or by_axis["x"] == by_axis["y"]:
                return "the plies' fibres are named by the long or the short side, and the message does not give each side's axis"
            longer = "x" if by_axis["x"] > by_axis["y"] else "y"
            axis = longer if side.startswith("long") else ("y" if longer == "x" else "x")
        else:
            size = Decimal(re.match(r"\d+(?:\.\d+)?", side).group(0))
            if size not in sizes:
                return f"the plies' fibres are named by the {_written(size)} side, which the message gives no axis"
            axis = next(iter(sizes[size]))
        for n in (int(k) for k in re.findall(r"\d+", numbers)):
            if n in axis_of:
                return f"ply {n} is given two fibre directions"
            axis_of[n] = axis
    count = len(axis_of)
    if sorted(axis_of) != list(range(1, count + 1)) or count < 2 or count > MAX_LISTED:
        return None
    axes = [axis_of[n] for n in range(1, count + 1)]
    low = {int(m.group(1)) for m in _LOWEST.finditer(text)} | {count + 1 - int(m.group(1)) for m in _HIGHEST.finditer(text)}
    if low == {count} or (not low and _TOP_FIRST.search(text) and not _BOTTOM_FIRST.search(text)):
        return axes[::-1]
    if low == {1} or (not low and _BOTTOM_FIRST.search(text) and not _TOP_FIRST.search(text)) or axes == axes[::-1]:
        return axes
    return "the plies are numbered without the face ply 1 lies at: say whether ply 1 is the bottom or the top ply"


def fibre_layup(words: str, before: str, message: str, plate: bool = True) -> tuple[str, str] | str | None:
    """A layup given ply by ply as the axis each ply's fibres run along, as a list of words ("parallel to y, parallel to x") or a table's
    column, read into the page's angles counted from y, the length (ADR-0088 amendment 15): fibres along the page's x lie at 90, along
    its y at 0. Returns the layup as the page writes it and the working shown to the engineer; the reason it cannot be read; or None
    when the words give no such layup. `before` is the message's words just before them, where the order of the list is often said."""
    axes = _fibre_rows(words)
    lined = plies_by_line(words) if axes is None else None  # one ply to a line, its thickness beside it (ADR-0088 amendment 17)
    axes = [axis for axis, _ in lined] if lined else axes
    plain = _plain(words)
    if axes is None and (items := _ply_items(words)) is not None:
        listed = _item_axes(items, x_along_length(_plain(message), plate))
        if isinstance(listed, str):
            return listed
        axes = listed
    numbered = _numbered_layup(plain, message) if axes is None else None
    if isinstance(numbered, str):
        return numbered
    if numbered is not None:  # already in order bottom first
        swap = x_along_length(_plain(message), plate)
        angle = {"x": "0" if swap else "90", "y": "90" if swap else "0"}
        return ("[" + "/".join(angle[a] for a in numbered) + "]",
                f"read by the plies' numbers, bottom ply first: along x is {angle['x']}, along y is {angle['y']}, counted from the length"
                + (", x running along it" if swap else ""))
    if axes is None:
        grouped = _group_layup(plain, _plain(before), message, x_along_length(_plain(message), plate))
        if grouped is not None:
            return grouped
        found = list(_FIBRE_AXIS.finditer(plain))
        if len(found) < 2:
            return None
        rest = re.sub(r"\b(?:ply|layer)\s+\d+\b", " ", _FIBRE_AXIS.sub(" ", plain))
        if re.search(r"[a-z0-9]", re.sub(_LIST_WORDS, " ", rest)):
            return None  # words beyond the directions and their separators are not a ply-by-ply list
        axes = [m.group(1) or m.group(2) for m in found]
    if len(axes) > MAX_LISTED:
        return None
    said = _plain(before) + " " + plain
    bottom, top = bool(_BOTTOM_FIRST.search(said)), bool(_TOP_FIRST.search(said))
    if bottom and top:
        return "the words say the plies are listed from the bottom and from the top: say which face the list starts at"
    if not bottom and not top and axes != axes[::-1]:
        return "the plies' fibre directions are given without the face the list starts at: say whether the first is the bottom or the top ply"
    if top:
        axes = axes[::-1]
    swap = x_along_length(_plain(message), plate)  # the message's x along the length is the page's y
    angle = {"x": "0" if swap else "90", "y": "90" if swap else "0"}
    layup = "[" + "/".join(angle[a] for a in axes) + "]"
    working = (f"read bottom first: along x is {angle['x']}, along y is {angle['y']}, counted from the length"
               + (", x running along it" if swap else ""))
    return layup, working


def _angles_and_thickness(kept: Kept, message: str, form: dict[str, str], asked: str | None, plate: bool) -> None:
    """Amendment 9: a total thickness split over the plies, and ply angles counted from another axis turned into the page's or asked about."""
    angle_rows = [p for p in kept.proposals if p["key"] == "layup" or re.fullmatch(r"ply_\d+", p["key"])]
    reference = angle_reference(message, plate)
    if angle_rows and reference == "both":
        for p in angle_rows:
            kept.proposals.remove(p)
            kept.dropped.append({"key": p["key"], "reason": "the message counts the ply angles from x and from y: say which one"})
    elif angle_rows and reference is None and OWN_AXES.search(_plain(message)):
        for p in angle_rows:
            kept.proposals.remove(p)
            kept.dropped.append({"key": p["key"], "reason": "the message sets its own x and y and does not say which one the ply angles count "
                                 "from; this page counts them from y, along the length"})
        kept.question = kept.question or ("Do your ply angles count from x or from y? This page counts them from y, along the length, so an "
                                          "angle from x is turned by 90 degrees.")
    elif reference == "x":
        for p in angle_rows:
            turned = _turn_layup(p["value"]) if p["key"] == "layup" else _angle_text(turned_from_x(Decimal(p["value"])))
            if turned is None:
                kept.proposals.remove(p)
                kept.dropped.append({"key": p["key"], "reason": "the layup could not be turned from x into the page's count from y"})
                continue
            p.update(value=turned, from_axis="x")
    for p in [p for p in kept.proposals if p["key"] == "ply_thickness" and "," not in p["value"] and thickness_is_total(p["quote"], asked, message)]:
        layup = next((q["value"] for q in kept.proposals if q["key"] == "layup"), None) or str(form.get("layup") or "")
        built, stated = _plies_built(layup), plies_stated(message)
        count = built or stated
        written = f"{p['written_value']} {p['written_unit'] or p['unit'] or ''}".strip()
        if count is None:
            kept.proposals.remove(p)
            kept.dropped.append({"key": p["key"], "reason": f"{written} is the laminate's total thickness: each ply's is that over the count of "
                                 "plies, and no layup is given; give the layup, or one ply's thickness"})
            continue
        if built is not None and stated is not None and built != stated:
            kept.proposals.remove(p)
            kept.dropped.append({"key": p["key"], "reason": f"{written} is the laminate's total thickness, the layup builds {built} plies and "
                                 f"the message says {stated}"})
            continue
        p.update(value=_written((Decimal(p["value"]) / count).quantize(Decimal("1e-9")).normalize()), over_plies=count)


def source_guard(raw: dict[str, Any], message: str, rows: list[dict[str, Any]], conditions: list[dict[str, Any]],
                 form: dict[str, str] | None = None, asked: str | None = None, *, plate: bool = True) -> Kept:
    """What of the model's reading the engineer's words hold: the proposals kept, each with the value and unit the row takes, and those
    dropped with the reason. `raw` is the model's answer as parsed; `rows` and `conditions` are what the page offered; `form` is the
    page's setup as it stands (a line load is made a total with its width); `asked` is the chat's own question the message answers, which
    says what a bare value is for (amendment 9); `plate` whether the setup is a plate, whose load may run either way (amendment 22)."""
    kept = Kept()
    plain_message = _plain(message)
    offered = {row["key"]: row for row in rows}
    taken: set[str] = set()
    for item in list(raw.get("proposals") or [])[:MAX_PROPOSALS]:
        if not isinstance(item, dict):
            continue
        key, value, unit_text, quote = (str(item.get("key", "")), str(item.get("value", "")).strip(), item.get("unit"), str(item.get("quote", "")))
        unit_text = str(unit_text).strip() if unit_text not in (None, "") else None

        def drop(reason: str) -> None:
            kept.dropped.append({"key": key, "reason": reason})  # noqa: B023  called in this pass of the loop only

        if key not in offered:
            drop("not a row on offer")
            continue
        if key in taken:
            drop("proposed twice; the first stands")
            continue
        if not quote.strip() or len(quote) > MAX_QUOTE or _plain(quote) not in plain_message:
            drop("the quoted words are not in the message")
            continue
        outcome = _row_value(offered[key], value, unit_text, quote)
        if isinstance(outcome, str):
            drop(outcome)
            continue
        taken.add(key)
        row_value, unit = outcome
        kept.proposals.append({"key": key, "label": offered[key]["label"], "value": row_value, "unit": unit,
                               "written_value": value, "written_unit": unit_text, "quote": quote.strip()})
    _across_rows(kept, message, offered, form or {})
    _angles_and_thickness(kept, message, form or {}, asked, plate)
    on_offer = {c["id"]: c for c in conditions}
    for item in list(raw.get("conditions") or [])[:len(on_offer) + 5]:
        if not isinstance(item, dict):
            continue
        cid, quote = str(item.get("id", "")), str(item.get("quote", ""))
        if cid not in on_offer:
            kept.dropped.append({"key": cid, "reason": "not a condition on offer"})
        elif not quote.strip() or len(quote) > MAX_QUOTE or _plain(quote) not in plain_message:
            kept.dropped.append({"key": cid, "reason": "the quoted words are not in the message"})
        elif cid not in [c["id"] for c in kept.conditions]:
            kept.conditions.append({"id": cid, "title": on_offer[cid]["title"], "quote": quote.strip()})
    question = raw.get("question")
    if isinstance(question, str) and question.strip():
        allowed = [abs(n) for n in numbers_written(message)]
        stray = [n for n in numbers_written(question) if abs(n) not in allowed]
        if len(question) > MAX_QUOTE:
            kept.dropped.append({"key": "question", "reason": "too long"})
        elif stray:
            kept.dropped.append({"key": "question", "reason": "it holds numbers the message does not: " + ", ".join(_written(n) for n in stray)})
        else:
            kept.question = question.strip()
    # what the model could not use: the engineer's own words, once each, with a reason by name; anything else is left out, since the
    # page has nothing to say about words the message does not hold
    quoted = {_plain(p["quote"]) for p in kept.proposals} | {_plain(c["quote"]) for c in kept.conditions}
    for item in list(raw.get("unread") or []):
        if len(kept.unread) >= MAX_UNREAD:
            break
        if not isinstance(item, dict):
            continue
        quote, reason = str(item.get("quote", "")).strip(), str(item.get("reason", ""))
        plain = _plain(quote)
        if not plain or len(quote) > MAX_QUOTE or plain not in plain_message or reason not in UNREAD_REASONS:
            continue
        if plain in quoted:  # words a kept proposal already took, or listed twice
            continue
        quoted.add(plain)
        kept.unread.append({"quote": quote, "reason": reason})
    return kept
