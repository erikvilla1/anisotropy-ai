"""A load, a pressure or a move on a plate keeps the unit the engineer wrote, on the server's side (ADR-0101 amendment 20): the same rules as the
page's own reader (lib/load-units.ts, lib/plate-edits.ts), for a plan or a proposal the model writes.

`load_reason` says why a number cannot stand as a step gives it: its unit left off or cut short (`units_kept`), a unit that measures something
else ("200 kg"), a load the words give per length without saying so in its unit, or one on part of an edge. `load_question` is what the
engineer is asked then. `total_of` makes a load per length the total over its edge and says how, and `in_unit` converts the rest."""

from __future__ import annotations

import contextlib
import re
from collections.abc import Iterable
from decimal import Decimal

from .proposals import _NUMBER, _written, coupon_converted, number_of, unit_named
from .plate_words import _own, _pieces, _spots, _told, part_reason, plain_reason
from .units_kept import _FORCE, _LENGTH, _LINE, _STRESS, Unit, _tidy, places, read_unit, unit_question, unit_reason

_TAKES = {"force": "force", "pressure": "stress", "move": "length"}
_DIMS = {"force": (_FORCE, _LINE), "pressure": (_STRESS,), "move": (_LENGTH,)}
LENGTH_OF = {"Edge-Left": "length", "Edge-Right": "length", "Edge-Bottom": "width", "Edge-Top": "width"}  # the row a straight edge's own length is

# "2 kN each in" and "each in tension" are a share on each edge and no load per inch: said as "along", which nothing reads as a unit. Inches where the
# edge's own length follows ("each in of the edge"), and where "for" stands before it, unless a direction or a sense follows; "/in" and "per in" always are
_A_SENSE = (r"(?=\s+(?:(?:both|total|positive|negative|plus|minus|pure|direct|simple|outward|inward|axial|uniaxial|uniform|tension|tensile|compression|compressive|shear"
            r"|bending|plane|opposite|turn)\b|[-+−]?\s?[xyz]\b|(?:the|a|an|its|this|that)\s+(?:[a-z+−-]+\s+){0,2}?(?:directions?|sense|axis|plane|way|total)\b))")
_EACH_IN = re.compile(rf"(?<!\bfor )(?<!\bper )(?<!/)\b(each)(\s+)in\b(?!\s+of\b|\s+(?:length|width)\b(?!\s*direction))|\b(each|every)(\s+)in{_A_SENSE}", re.I)
# the same "each in" with no direction or sense after it: a push inward on each of two edges; on one edge, or with a pull, it may be inches, as on the page
_BARE_EACH_IN = re.compile(rf"\b(?:each|every)\s+in\b(?!\s+of\b|\s+(?:length|width)\b)(?!{_A_SENSE})", re.I)
_A_PULL = re.compile(r"\b(?:pull|tension|tensile|stretch|outward)\w*", re.I)
_AN_INCH = re.compile(r"(/\s*|\bper\s+)in\b(?=\.?\s+(?:in\s+)?(?:tension|tensile|compress|shear))", re.I)  # "300 lb/in tension"

_FORCE_LABELS = {"N": 1.0, "kN": 1e3, "MN": 1e6, "mN": 1e-3, "daN": 10.0, "kgf": 9.80665, "lbf": 4.4482216152605, "kip": 4448.2216152605}
_LENGTH_LABELS = {"mm": 1.0, "cm": 10.0, "m": 1e3, "in": 25.4, "ft": 304.8}
_ODD_UNIT = re.compile(r"\s*-?\s*(?:stones?|slugs?|poundals?|grads?|turns?|mrad|dynes?|tons?|tonnes?|microns?|torr|grams?)\b", re.I)  # after a bare number, a unit and no word
KEPT = "kept as it is if the plate's size changes later"


def _near(a: float, b: float) -> bool:
    return abs(a / b - 1) < 1e-9


def _digits(value: float) -> str:
    """As the page writes a number: twelve significant figures, no exponent."""
    return _written(Decimal(f"{value:.12g}"))


def each_along(words: str) -> str:
    """A message whose "each in" is a way and no inch, with "along" in its place: "2 kN each in" is 2 kN on each edge, inward."""
    return _EACH_IN.sub(lambda m: f"{m[1] or m[3]}{m[2] or m[4]}along", words)


def load_reason(value: Decimal, unit: str | None, sentence: str, quote: str, kind: str, region: str, sizes: dict[str, float] | None = None) -> str | None:
    """Why a force's, a pressure's or a move's number cannot be taken as the step gives it; None where it can. `kind` is force, pressure or move,
    `region` the one the step loads and `sizes` the plate's width and length in metres: the number is held to the words said of it, never to the whole message."""
    written, own = sentence, quote
    sentence, quote = _AN_INCH.sub(r"\1inch", each_along(sentence)), _AN_INCH.sub(r"\1inch", each_along(quote))
    unit = str(unit).strip() if unit is not None and str(unit).strip() else None
    said = f"{_digits(abs(float(value)))} {unit}" if unit else _digits(abs(float(value)))
    given = read_unit(unit) if unit else None
    if unit and (given is None or given.dims not in _DIMS[kind] or kind == "force" and given.first[0] == _FORCE and not any(_near(given.first[1], size) for size in _FORCE_LABELS.values())):
        return f"{said} is not a {'distance' if kind == 'move' else kind} this plate takes"
    if reason := unit_reason(value, unit, sentence, quote=quote, takes=_TAKES[kind]):
        return reason
    if unit is None and (odd := _odd_unit(value, sentence, quote, kind)):  # "2.5 stone", "0.5 mm/mm", "2 %": a unit all the same
        return f"the sentence writes {odd}, and the step gives it with no unit"
    if reason := plain_reason(value, unit, given, sentence, quote, kind, region, sizes):
        return reason
    if kind != "force":
        return part_reason(written, own, region, kind, sizes)
    if kind == "force" and (given is None or given.dims == _FORCE) and _maybe_inches(value, written, own, region):
        return f"the sentence gives {said} each in, which may be the total on each edge or a load for each inch"
    return None


def sizes_of(sizes: dict[str, object], unit: str | None) -> dict[str, float]:
    """The plate's `width` and `length` in metres, those that are set, for `load_reason`."""
    length, out = read_unit(unit or ""), {}
    for key, size in sizes.items():
        with contextlib.suppress(TypeError, ValueError):
            if length is not None and float(str(size)) > 0:
                out[key] = float(str(size)) * length.size
    return out


def _maybe_inches(value: Decimal, sentence: str, quote: str, region: str) -> bool:
    """Whether the load is said "each in" of one edge, or of a pull, where the "in" can hardly be inward ("pull the right edge with 300 lb each in")."""
    text = _told(sentence)
    pieces = _pieces(text)
    for spot in _own(_spots(text, pieces, value), text, quote, region):
        piece = pieces[spot.piece]
        if _BARE_EACH_IN.search(text, spot.end, max(p.end for p in pieces if p.sentence == piece.sentence)) and (len(spot.regions) < 2 or _A_PULL.search(text, piece.start, piece.end)):
            return True
    return False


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
_EITHER_IN = re.compile(r"(?:^|: )the sentence gives (?P<said>.+?) each in, which may be the total")
_NOT_KNOWN = re.compile(r"(?:^|: )the sentence gives (?P<said>.+?) with words this does not know \((?P<words>.+?)\), and a force here")
_OF_PART = re.compile(r"(?:^|: )the sentence says (?P<words>“.+?”) of the (?P<kind>pressure|move|turn|hold) on (?P<region>.+?), which may be a part of it")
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
        elif found := _EITHER_IN.search(reason):
            asked.append(f"Is “{found['said']} each in” the total on each edge, or a load for each inch?")
        elif found := _NOT_KNOWN.search(reason):
            asked.append(f"Your message gives “{found['said']}” with “{found['words']}”. Is it the total force, spread evenly over the whole edge? If it is a load per length, give both its units, such as N/mm or lb/in.")
        elif found := _OF_PART.search(reason):
            asked.append(f"Is the {found['kind']} on the whole of {found['region']}? Your message says {found['words']} of it, and a {found['kind']} here is on the whole region. For a part, draw a box on the plate and name it.")
        elif found := _NO_SIZE.search(reason):
            asked.append(f"“{found['said']}” is a load per length. " + (f"What is the plate's {found['row']}, or the total force?" if found["row"] else f"What is the total force on {found['region']}?"))
        elif unit_question([reason]) is None:
            return None
    return asked[0] if asked else unit_question(reasons)
