"""What a statement writes, held against what was read from it (ADR-0232): a quote found in the statement however its marks were
copied, a number as printed (a power of ten that lost its mark, a fraction, a thousands or a decimal comma, a number in words) and a
unit by its parts, so that no spelling needs a row in a table.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .proposals import temperature_unit

_SAME = str.maketrans({"−": "-", "–": "-", "—": "-", "‐": "-", "‑": "-", "×": "x", "·": "*", "⋅": "*", "“": '"', "”": '"', "″": '"', "’": "'",
                       "′": "'", "µ": "u", "μ": "u", "ν": "v", "υ": "v", "º": "°", "\u00a0": " ", "\u2009": " ", "\u202f": " ",
                       **{chr(ord("₀") + n): str(n) for n in range(10)},
                       **dict(zip("⁰¹²³⁴⁵⁶⁷⁸⁹⁻", "0123456789-", strict=True))})
_WORDS = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
                                     "seventeen eighteen nineteen twenty".split())} | {
    "a": 1, "an": 1, "single": 1, "double": 2, "twice": 2, "triple": 3, "half": Decimal("0.5"), "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
    "seventy": 70, "eighty": 80, "ninety": 90, "hundred": 100}
_ORDINALS = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth thirteenth fourteenth fifteenth "
                                        "sixteenth seventeenth eighteenth nineteenth twentieth".split(), 1)}
_ORDINAL = rf"(?:\d+(?:st|nd|rd|th)|{'|'.join(_ORDINALS)})"
# a power of ten: the sign of a product before the 10, or a space with a caret or a sign after it ("3.4 10-6"). Digits run together are one
# number: the 10 in 0.34107 or in 1105 is no power
_POWER = re.compile(r"([+-]?\d[\d,]*\.?\d*|[+-]?\.\d+)(?:\s*[x*]\s*10\s*(?:\^|(?!0))|\s+10\s*(?:\^|(?=\(?\s*[+-])))\s*\(?\s*([+-]?\s*\d{1,2})\s*\)?", re.I)
_FRACTION = re.compile(r"([+-]?)(?:(\d+)[\s-]+)?(\d+)\s*/\s*(\d+)")


def bare(text: str) -> str:
    """The text with every mark that copying loses or changes taken out: case, spaces, carets, underscores, braces and backslashes."""
    return re.sub(r"[\s^_{}\\$]", "", text.translate(_SAME)).lower()


def says(statement: str, quote: str) -> bool:
    """Whether the statement writes the quote, however its marks were copied."""
    q = bare(quote)
    return bool(q) and q in bare(statement)


def number(text: str) -> Decimal | None:
    """A number as printed: plain, with an exponent, times a power of ten, a fraction or a mixed number, or in words."""
    t = text.translate(_SAME).strip().rstrip(".").strip()
    word = _WORDS.get(t.lower())
    if word is not None:
        return Decimal(word)
    if m := _FRACTION.fullmatch(t):
        sign, whole, top, bottom = m.groups()
        if int(bottom) == 0:
            return None
        value = Decimal(int(whole or 0)) + Decimal(int(top)) / Decimal(int(bottom))
        return -value if sign == "-" else value
    if m := _POWER.fullmatch(t):
        base = number(m.group(1))
        return None if base is None else base.scaleb(int(m.group(2).replace(" ", "")))
    if re.fullmatch(r"[+-]?[1-9]\d{0,2}(,\d{3})+(\.\d+)?", t):
        t = t.replace(",", "")  # thousands
    elif re.fullmatch(r"[+-]?\d+,\d+", t):
        t = t.replace(",", ".")  # a decimal comma: "21,47", "0,125"
    t = re.sub(r"\s+(?=\d{3}(?:\D|$))", "", t)
    try:
        value = Decimal(re.sub(r"^([+-])\s+", r"\1", t))
    except InvalidOperation:
        return None
    return value if value.is_finite() else None


def _digits(text: str) -> str:
    """A pattern for the characters of a printed number, with the marks copying loses left open."""
    made = []
    for c in re.sub(r"[\s^{}()]", "", text.translate(_SAME).lower()):
        made.append(r"[x*]?" if c in "x*" else re.escape(c))
    return r"[\s^{}()]*".join(made)


def writes(statement: str, value: str) -> bool:
    """Whether the statement writes that number: its digits as printed, not a part of a longer number, or the same number in words."""
    held = statement.translate(_SAME).lower()
    if not value.strip():
        return False
    for form in {value, value.replace(",", "")}:
        if re.search(rf"(?<![\d.]){_digits(form)}(?!\d|\.\d)", held):
            return True
    wanted = number(value)
    if wanted is None:
        return False
    if any(Decimal(n) == wanted and re.search(rf"\b{w}\b", held) for w, n in _WORDS.items() if w not in ("a", "an")):
        return True
    return any(number(token) == wanted for token in re.findall(r"[+-]?\d[\d,]*\.?\d*(?:e[+-]?\d+)?", held))


def ordinal(text: str) -> int | None:
    """The number a word of order names: "third", "3rd"."""
    t = text.strip().lower()
    return _ORDINALS.get(t) or (int(re.sub(r"\D", "", t)) if re.fullmatch(_ORDINAL, t) else None)


def ply_named(statement: str, value: str, quote: str) -> tuple[int, str] | None:
    """The number of a ply named by a number or by its order, "3", "third", "2nd from the top", and the face its words count from, empty
    where they name none; None when `value` names no ply, or the statement writes neither that number nor that order."""
    counted = re.compile(rf"\b(?:{_ORDINAL}|(?:ply|layer|lamina)(?:\s+\d+)?)\s+(?:(?:counting|counted)\s+)?from\s+the\s+(top|bottom)\b", re.I)
    held = re.fullmatch(rf"(?:ply\s+)?({_ORDINAL}|\S+)(?:\s+(?:ply|layer|lamina))?(?:\s+(?:(?:counting|counted)\s+)?from\s+the\s+(?:top|bottom))?", value.strip(), re.I)
    if held is None:
        return None
    n = ordinal(held.group(1)) or number(held.group(1))
    if n is None or n != int(n) or n < 1:
        return None
    if not writes(statement, str(int(n))) and int(n) not in {ordinal(w) for w in re.findall(rf"\b{_ORDINAL}\b", statement, re.I)}:
        return None
    side = counted.search(quote) or counted.search(value)
    return int(n), side.group(1).lower() if side else ""


@dataclass(frozen=True)
class Unit:
    """A unit by what it measures, its size in SI and the system it is of."""

    measures: str
    si: Decimal
    system: str  # SI, US or both


_LENGTHS = {"mm": ("0.001", "SI"), "cm": ("0.01", "SI"), "m": ("1", "SI"), "um": ("0.000001", "SI"), "micron": ("0.000001", "SI"),
            "in": ("0.0254", "US"), "ft": ("0.3048", "US"), "mil": ("0.0000254", "US"), "yd": ("0.9144", "US")}
_FORCES = {"n": ("1", "SI"), "kn": ("1000", "SI"), "mn": ("1000000", "SI"), "gn": ("1000000000", "SI"), "dan": ("10", "SI"), "lb": ("4.4482216152605", "US"), "kip": ("4448.2216152605", "US"),
           "kgf": ("9.80665", "SI")}
_PRESSURES = {"pa": ("1", "SI"), "kpa": ("1000", "SI"), "mpa": ("1000000", "SI"), "gpa": ("1000000000", "SI"), "bar": ("100000", "SI"),
              "psi": ("6894.757293168361", "US"), "ksi": ("6894757.293168361", "US"), "msi": ("6894757293.168361", "US"),
              "psf": ("47.88025898033584", "US"), "atm": ("101325", "SI")}
_ALIKE = {'"': "in", "inch": "in", "inches": "in", "ins": "in", "foot": "ft", "feet": "ft", "'": "ft", "mils": "mil", "microns": "micron",
          "micrometer": "um", "micrometre": "um", "micrometers": "um", "micrometres": "um", "millimeter": "mm", "millimetre": "mm",
          "millimeters": "mm", "millimetres": "mm", "meter": "m", "metre": "m", "meters": "m", "metres": "m", "centimeter": "cm",
          "centimetre": "cm", "centimeters": "cm", "centimetres": "cm", "lbf": "lb", "lbs": "lb", "pound": "lb", "pounds": "lb", "kips": "kip",
          "newton": "n", "newtons": "n", "kilonewton": "kn", "kilonewtons": "kn", "pascal": "pa", "pascals": "pa", "megapascal": "mpa", "megapascals": "mpa", "gigapascal": "gpa", "gigapascals": "gpa",
          "ton": "", "kgs": "kg", "thou": "mil", "thous": "mil", "''": "in", "#": "lb", "klb": "kip", "klbf": "kip", "klbs": "kip", "kpsi": "ksi", "mpsi": "msi", "kp": "kgf"}
# a line load or a small length with a name of its own
_NAMED = {"pli": "lb/in", "ppi": "lb/in", "lbs/in/in": "lb/in/in", "thousandths of an inch": "mil", "thousandth of an inch": "mil", "thousandths of inch": "mil"}
# words that say what the unit is measured of, no part of the unit: "N/mm of width", "mm thick", "in each"
_MEASURED_OF = re.compile(r"(?<=[\w\"'²³)])[\s-]+(?:(?:of|per(?:\s+unit)?)[\s-]+)?(?:width|wide|thick|thickness|long|length|each|deep|across|diameter|radius|per\s+ply|all\s+round)$", re.I)
_SCALED = re.compile(r"^(?:[x*]\s*)?(?:10\s*\^?\s*(?P<ten>[369])|e\s*\+?0?(?P<e>[369])|(?P<word>thousand|million|billion))\s*(?=[a-z])", re.I)
_MASSES = {"kg": Decimal(1), "kgs": Decimal(1), "kilogram": Decimal(1), "kilograms": Decimal(1), "gram": Decimal("0.001"), "grams": Decimal("0.001")}
_MEASURES = {(0, 1): "length", (0, 2): "area", (1, 0): "force", (1, 1): "moment", (1, -1): "force_per_length", (1, -2): "pressure", (1, -3): "force_per_volume"}


_SHARES = {"%": Decimal("0.01"), "percent": Decimal("0.01"), "per cent": Decimal("0.01"), "pct": Decimal("0.01"), "in/in": Decimal(1), "in./in.": Decimal(1),
           "mm/mm": Decimal(1), "m/m": Decimal(1), "strain": Decimal(1), "ue": Decimal("1e-6"), "uε": Decimal("1e-6"), "microstrain": Decimal("1e-6"),
           "microstrains": Decimal("1e-6"), "micro-strain": Decimal("1e-6"), "micro strain": Decimal("1e-6"), "ustrain": Decimal("1e-6"), "% strain": Decimal("0.01"), "percent strain": Decimal("0.01"),
           "millistrain": Decimal("0.001"), "mstrain": Decimal("0.001")}
_STRAIN = {"": 1, "1": 1, "in/in": 1, "in./in.": 1, "mm/mm": 1, "m/m": 1, "strain": 1, "ue": Decimal("1e-6"), "uε": Decimal("1e-6"), "microstrain": Decimal("1e-6"),
           "ppm": Decimal("1e-6"), "10^-6": Decimal("1e-6"), "10-6": Decimal("1e-6")}


def _per_temperature(printed: str) -> Unit | None:
    """A thermal expansion's unit: a strain for each degree, "1/F", "per °C", "10^-6/K", "°C^-1"."""
    m = re.fullmatch(r"(.*?)\s*(?:/|\bper\b)\s*([^/]+)", printed) or re.fullmatch(r"(.*?)\s*(\S+?)\^?-1", printed)
    degree = temperature_unit(m.group(2)) if m else None
    strain = _STRAIN.get(m.group(1).strip().lower()) if m else None
    if not degree or strain is None:
        return None
    return Unit("per_temperature", Decimal(strain) * (Decimal(9) / Decimal(5) if degree == "degF" else 1), "US" if degree == "degF" else "SI")


def unit(text: str) -> Unit | None:
    """The unit printed, read by its parts: "in-lbf/in" is a moment over a length, "N/mm^2" a pressure. None when a part is no unit."""
    if text.strip() in ("mN", "mPa"):  # a thousandth, never a million
        size = Decimal("0.001")
        return Unit("force", size, "SI") if text.strip() == "mN" else Unit("pressure", size, "SI")
    printed = text.translate(_SAME).strip()
    if temperature := temperature_unit(printed):
        return Unit("temperature", Decimal(5) / Decimal(9) if temperature == "degF" else Decimal(1), "US" if temperature == "degF" else "SI")
    if per := _per_temperature(printed):
        return per
    if mass := _MASSES.get(printed.lower().rstrip(".")):
        return Unit("mass", mass, "SI")
    if share := _SHARES.get(printed.lower()):  # a share or a strain: 1.5 %, 500 με
        return Unit("share", share, "both")
    if (rest := _MEASURED_OF.sub("", printed)) != printed and rest.strip():
        return unit(rest)
    if (scaled := _SCALED.match(printed)) and (known := unit(printed[scaled.end():])) is not None:
        power = int(scaled["ten"] or scaled["e"] or {"thousand": 3, "million": 6, "billion": 9}[scaled["word"].lower()])
        return Unit(known.measures, known.si.scaleb(power), known.system)
    t = re.sub(r"(?<=[a-z])\.(?=$|[^\w])", "", printed.lower())
    t = _NAMED.get(t, t)
    t = re.sub(r"\b([kmg]) pa\b", r"\1pa", t)
    t = re.sub(r"\b(da|[kmg])?n(mm|cm|m)(?=\^?-\d)", r"\1n \2", t)  # "MNm-2"
    t = re.sub(r"[\s*-]+([a-z]+)\^?-(\d)(?!\d)", r"/\1^\2", t)  # "N mm^-1"
    t = re.sub(r"\bkgs?(?=/(?:mm|cm)(?:\^?2)?$)", "kgf", t)  # a mass over a small length or area is a weight; over a metre squared it may be a sheet's own
    t = re.sub(r"\b(?:sq(?:uare)?)\.?\s*(\w+)", r"\1^2", re.sub(r"\s+per\s+|\bper\s+", "/", t))
    t = re.sub(r"\s*([/*^])\s*", r"\1", t)
    parts = t.split("/")
    if not parts[0] or t in ("%", "-"):
        return None
    force, length, size, systems, moment = 0, 0, Decimal(1), set(), False
    for place, part in enumerate(parts):
        factors = [f for f in re.split(r"[*\-\s]", part.strip("()")) if f]
        if not factors:
            return None
        kinds = []
        for factor in factors:
            m = re.fullmatch(r"([a-z\"'#]+)\^?(\d)?", factor)
            if not m:
                return None
            name, power = _ALIKE.get(m.group(1), m.group(1)), int(m.group(2) or 1) * (-1 if place else 1)
            if name in _LENGTHS:
                held, length = _LENGTHS[name], length + power
                kinds.append("length")
            elif name in _FORCES:
                held, force = _FORCES[name], force + power
                kinds.append("force")
            elif name in _PRESSURES:
                held, force, length = _PRESSURES[name], force + power, length - 2 * power
            else:
                return None
            size *= Decimal(held[0]) ** power
            systems.add(held[1])
        moment = moment or (place == 0 and sorted(kinds) == ["force", "length"])
    measures = "moment_per_length" if moment and (force, length) == (1, 0) else _MEASURES.get((force, length))
    return None if measures is None else Unit(measures, size, systems.pop() if len(systems) == 1 else "both")
