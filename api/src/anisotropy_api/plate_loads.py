"""A load, a pressure or a move on a plate keeps the unit the engineer wrote, on the server's side (ADR-0101 amendment 20): the same rules as the
page's own reader (lib/load-units.ts, lib/plate-edits.ts), for a plan or a proposal the model writes.

`load_reason` says why a number cannot stand as a step gives it: its unit left off or cut short (`units_kept`), a unit that measures something
else ("200 kg"), a load the words give per length without saying so in its unit, or one on part of an edge. `load_question` is what the
engineer is asked then. `total_of` makes a load per length the total over its edge and says how, and `in_unit` converts the rest."""

from __future__ import annotations

import re
from collections.abc import Iterable
from decimal import Decimal

from .proposals import _NUMBER, _written, coupon_converted, number_of, unit_named
from .units_kept import _FORCE, _LENGTH, _LINE, _STRESS, Unit, _tidy, _unit_beside, places, read_unit, unit_question, unit_reason

_TAKES = {"force": "force", "pressure": "stress", "move": "length"}
_DIMS = {"force": (_FORCE, _LINE), "pressure": (_STRESS,), "move": (_LENGTH,)}
LENGTH_OF = {"Edge-Left": "length", "Edge-Right": "length", "Edge-Bottom": "width", "Edge-Top": "width"}  # the row a straight edge's own length is

# "each in tension" is a share on each edge and no load per inch: said as "along", which nothing reads as a unit
_EACH_IN = re.compile(r"\b(each|every)(\s+)in(?=\s+(?:(?:both|total|positive|negative|plus|minus|pure|direct|axial|uniaxial|uniform|tension|tensile|compression|compressive|shear"
                      r"|bending|plane|opposite|turn)\b|[-+−]?\s?[xyz]\b|(?:the|a|an|its|this|that)\s+(?:[a-z+−-]+\s+){0,2}?(?:directions?|sense|axis|plane|way|total)\b))", re.I)
_WHOLE = (r"(?:of\s+)?(?:the\s+)?(?:(?:two|three|four|both|straight|opposite|left|right|top|bottom|loaded|free|vertical|horizontal|long|short|whole)\s+)*"
          r"(?:edge|side|end|face|tab|hole|way|direction|time|plate|panel|specimen|coupon|part|(?:load\s+)?case)s?\b")
_PER_LENGTH = re.compile(r"\b(?:line|running)[- ]?(?:loads?|loading|forces?)\b|\bline(?:al|ic)\w*|\blinear(?:[- ]?(?:loads?|loading|forces?))?\b(?!\s+(?:elastic|static|analysis|material|solve))"
                         r"|\b(?:force|load)\s+(?:intensity|density)\b|\b(?:intensity|density)\s+of\s+(?:the\s+)?(?:force|load)\b"
                         r"|\bper[- ](?:unit[- ](?:of[- ])?)?(?:length|width)\b|\bn_?(?:x|y|xy)\s*(?:=|of|is)\s*$", re.I)
_UNIT_OF_LENGTH = r"(?:mm|cm|m|(?:milli|centi)?met(?:re|er)s?|in|inch|ft|foot|yard|unit|length|width)\b"
# a length joined to the load another way than in its unit: "2 kN, per cm", "2 kN of load per cm", "for each cm, 2 kN", "2 kN to the cm"
_JOINED_AFTER = re.compile(rf"[\s,()\-]*(?:(?:of\s+)?(?:load|force|tension|compression|pull|push)[\s,]+)?(?:(?:per|pr)[\s\-]+(?!\s*{_WHOLE})|(?:for\s+)?(?:each|every)\s+(?:(?:unit|single|running)\s+(?:of\s+)?)?(?!in\b){_UNIT_OF_LENGTH}|to\s+the\s+{_UNIT_OF_LENGTH})", re.I)
_JOINED_BEFORE = re.compile(rf"(?:^|[,;.(]\s*|\b(?:and|with|edges?|sides?|it)\s+)(?:per|for\s+(?:each|every)|each|every)\s+(?:\w+\s+)?{_UNIT_OF_LENGTH}(?:\s+of\s+(?:its|the)?\s*(?:edge|width|length))?[\s,]*(?:(?:with|of|by)\s+)?$", re.I)
_PART = re.compile(r"\b(?:half|thirds?|quarters?|part(?:ly|ial|ially)?|portion|segment|stretch\s+of|middle|cent(?:re|er|ral)|first|last|between|near|close\s+to|next\s+to|corners?|point|"
                   r"concentrated|locally|except|excluding|only|varying|varies|taper(?:ed|ing)|triangular|linearly|parabolic|sin(?:e|usoidal|usoidally)|peak|maximum)\b"
                   r"|\bover\s+(?=[\d.])|\bfrom\s+(?=[-+]?\d)", re.I)
_NAMES_A_PLACE = re.compile(r"\b(?:middle|cent(?:re|er|ral)|first|last)\s+(?:(?:round|circular|open)\s+)?(?:holes?|tabs?)\b", re.I)
_BREAK = re.compile(r";|\.(?!\d)|\n|,(?!\d)(?!\s*(?:per|pr|for\s+(?:each|every)|each|every)\b)|\b(?:and|then|while|with\s+a|where)\b", re.I)

_FORCE_LABELS = {"N": 1.0, "kN": 1e3, "MN": 1e6, "mN": 1e-3, "daN": 10.0, "kgf": 9.80665, "lbf": 4.4482216152605, "kip": 4448.2216152605}
_LENGTH_LABELS = {"mm": 1.0, "cm": 10.0, "m": 1e3, "in": 25.4, "ft": 304.8}
_ODD_UNIT = re.compile(r"\s*-?\s*(?:stones?|slugs?|poundals?|grads?|turns?|mrad|dynes?|tons?|tonnes?|microns?|torr|grams?)\b", re.I)  # after a bare number, a unit and no word
KEPT = "kept as it is if the plate's size changes later"


def _near(a: float, b: float) -> bool:
    return abs(a / b - 1) < 1e-9


def _digits(value: float) -> str:
    """As the page writes a number: twelve significant figures, no exponent."""
    return _written(Decimal(f"{value:.12g}"))


def _around(value: Decimal, sentence: str, quote: str) -> list[tuple[str, str, bool]]:
    """The clause each place of the number stands in, the same without its numbers and their units, and whether a length
    is joined to the load beside it; those in the step's own words where they hold it."""
    text = _tidy(sentence)
    within = [m.span() for m in re.finditer(re.escape(_tidy(quote)), text, re.I)] if quote.strip() else []
    found = []
    for match in _NUMBER.finditer(text):
        number = number_of(match.group())
        if number is None or abs(number) != abs(value):
            continue
        before = [m.end() for m in _BREAK.finditer(text, 0, match.start())]
        after = _BREAK.search(text, match.end())
        start, end = before[-1] if before else 0, after.start() if after else len(text)
        rest, at = "", start
        for one in _NUMBER.finditer(text, start, end):
            if one.start() < at:
                continue
            unit = _unit_beside(text, one.end())
            rest, at = rest + text[at:one.start()] + " ", min(unit[1], end) if unit else one.end()
        unit = _unit_beside(text, match.end())
        joined = bool(_JOINED_AFTER.match(text, unit[1] if unit else match.end()) or _JOINED_BEFORE.search(text[:match.start()]))
        found.append((match.start(), (text[start:end], rest + text[at:end], joined)))
    inside = [one for at, one in found if any(a <= at < b for a, b in within)]
    return inside or [one for _, one in found]


def load_reason(value: Decimal, unit: str | None, sentence: str, quote: str, kind: str) -> str | None:
    """Why a force's, a pressure's or a move's number cannot be taken as the step gives it; None where it can. `kind` is force, pressure or move."""
    sentence, quote = _EACH_IN.sub(r"\1\2along", sentence), _EACH_IN.sub(r"\1\2along", quote)
    unit = str(unit).strip() if unit is not None and str(unit).strip() else None
    said = f"{_digits(abs(float(value)))} {unit}" if unit else _digits(abs(float(value)))
    given = read_unit(unit) if unit else None
    if unit and (given is None or given.dims not in _DIMS[kind] or kind == "force" and given.first[0] == _FORCE and not any(_near(given.first[1], size) for size in _FORCE_LABELS.values())):
        return f"{said} is not a {'distance' if kind == 'move' else kind} this plate takes"
    if reason := unit_reason(value, unit, sentence, quote=quote, takes=_TAKES[kind]):
        return reason
    if unit is None and (odd := _odd_unit(value, sentence, quote, kind)):  # "2.5 stone", "0.5 mm/mm", "2 %": a unit all the same
        return f"the sentence writes {odd}, and the step gives it with no unit"
    if kind != "force":
        return None
    around = _around(value, sentence, quote)
    line = given is not None and given.dims == _LINE
    if around and not line and all(joined or _PER_LENGTH.search(rest) for _, rest, joined in around):
        return f"the sentence gives {said} as a load per length, and its unit has no length"
    if around and line and all(_PART.search(_NAMES_A_PLACE.sub(" ", clause)) for clause, _, _ in around):
        return f"the sentence gives {said} on part of the edge or changing along it, and a force here is spread evenly over the whole edge"
    return None


def _odd_unit(value: Decimal, sentence: str, quote: str, kind: str) -> str | None:
    """The number with the unit every place of it carries, where that is a share or a unit this has no size for."""
    at = places(abs(value), sentence, quote, _TAKES[kind])
    if at and all(place.unit is not None for place in at):
        return at[0].said
    text = _tidy(sentence)
    written = [m for m in _NUMBER.finditer(text) if (number := number_of(m.group())) is not None and abs(number) == abs(value)]
    odd = [text[m.start():m.end() + unit.end()] for m in written if (unit := _ODD_UNIT.match(text[m.end():]))]
    return odd[0] if odd and len(odd) == len(written) else None


def in_unit(value: Decimal, unit: str | None, target: str, kind: str) -> Decimal | None:
    """A force or a pressure in the plate's own unit (`target`); None where the unit is not one of that kind."""
    if unit is None or not str(unit).strip():
        return value
    given, into = read_unit(str(unit)), read_unit(target)
    if given is None or into is None or given.dims != into.dims or given.dims not in _DIMS[kind]:
        return None
    if kind == "force" and not any(_near(given.size, size) for size in _FORCE_LABELS.values()):
        return None
    taken, named = Decimal(_digits(float(value) * given.size / into.size)), unit_named(str(unit).strip())
    exact = coupon_converted(value, named, target) if named is not None else None  # every figure of it, for a unit the coupon's rows name too
    return exact if exact is not None and taken and _near(float(exact), float(taken)) else taken


def per_length(unit: str | None) -> Unit | None:
    """The unit where it is a force for each unit of an edge's length ("kN/cm", "lb per ft"); None for any other."""
    given = read_unit(str(unit)) if unit is not None and str(unit).strip() else None
    return given if given is not None and given.dims == _LINE else None


def total_of(value: Decimal, line: Unit, region: str, sizes: dict[str, float | None], force_unit: str, length_unit: str) -> tuple[Decimal, str] | str:
    """A load per length made the total over its edge, in the plate's unit, and the words of the working ("2 kN/cm on 250 mm = 50 kN in total, ..."),
    or why it cannot be: a region with no one length, or a plate with no size yet. `sizes` holds the plate's `width` (along x) and `length` (along y)."""
    label, own = _label(line)
    said = f"{_digits(abs(float(value)))} {label}"
    if region not in LENGTH_OF:
        return f"{said} is a load per length, and {region} has no one length to multiply it by: give the total force on it"
    size = sizes.get(LENGTH_OF[region])
    if not size or size <= 0:
        return f"{said} is a load per length, and the plate has no {LENGTH_OF[region]} yet: set it first, or give the total force"
    into, along = read_unit(force_unit), read_unit(length_unit)
    if into is None or along is None:
        return f"{said} is a load per length, which this plate's units cannot state: give the total force"
    newtons = float(value) * line.size * size * along.size
    total = Decimal(_digits(newtons / into.size))
    # the total is said in the unit written when it is of the plate's own system, else in the plate's
    shown = (f"{_digits(abs(newtons) / _FORCE_LABELS[own])} {own}" if own is not None and (force_unit == "lbf") == (own in ("lbf", "kip")) else f"{_digits(abs(float(total)))} {force_unit}")
    return total, f"{said} on {_digits(size)} {length_unit} = {shown} in total, {KEPT}"


def _label(line: Unit) -> tuple[str, str | None]:
    """A load per length's unit as the page writes it ("lbf/in"), and its force's; the words given where it is neither's."""
    forces = [name for name, size in _FORCE_LABELS.items() if line.first[0] != _FORCE or _near(size, line.first[1])]
    pairs = [(f, w) for f in forces for w, size in _LENGTH_LABELS.items() if _near(_FORCE_LABELS[f] / size, line.size)]
    if line.first[0] != _FORCE:  # "pli" and "klf" are one word
        pairs = [(f, w) for f, w in pairs if f in ("lbf", "kip") and w in ("in", "ft")]
    return (f"{pairs[0][0]}/{pairs[0][1]}", pairs[0][0]) if pairs else (line.said, None)


# ---- what the engineer is asked where a load's unit or its place is all that stands in the way
_NOT_A_KIND = re.compile(r"(?:^|: )(?P<said>\S+(?: .+?)?) is not a (?P<kind>force|pressure|distance) this plate takes$")
_NO_LENGTH = re.compile(r"(?:^|: )the sentence gives (?P<said>.+?) as a load per length, and its unit has no length$")
_ON_PART = re.compile(r"(?:^|: )the sentence gives (?P<said>.+?) on part of the edge or changing along it, and a force here")
_NO_SIZE = re.compile(r"(?:^|: )(?P<said>\S+ .+?) is a load per length, and (?:the plate has no (?P<row>length|width) yet|(?P<region>\S+) has no one length)")
_IN_WHICH = {"force": "What is the load as a force, in N or in lbf?", "pressure": "What is the pressure, in MPa or in psi?", "distance": "What is the distance, in mm or in inches?"}


def load_question(reasons: Iterable[str]) -> str | None:
    """The question for the engineer where every reason a plan was refused for is a unit's or a load's place; None where any other stands."""
    reasons, asked = list(reasons), []
    for reason in reasons:
        if found := _NOT_A_KIND.search(reason):
            asked.append(f"Your message gives “{found['said']}”, which is not a {found['kind']} this plate takes. {_IN_WHICH[found['kind']]}")
        elif found := _NO_LENGTH.search(reason):
            asked.append(f"Your message gives “{found['said']}” as a load per length, but not with both its units. What is it in N/mm or in lb/in, or what is the total force?")
        elif found := _ON_PART.search(reason):
            asked.append(f"Your message gives “{found['said']}” on part of the edge or changing along it, and a force here is spread evenly over the whole edge. What is the load for the whole edge?")
        elif found := _NO_SIZE.search(reason):
            asked.append(f"“{found['said']}” is a load per length. " + (f"What is the plate's {found['row']}, or the total force?" if found["row"] else f"What is the total force on {found['region']}?"))
        elif unit_question([reason]) is None:
            return None
    return asked[0] if asked else unit_question(reasons)
