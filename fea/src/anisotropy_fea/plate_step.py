"""A flat rectangular panel read from a STEP file: its length, width, thickness and the one round hole at its centre (ADR-0147).

The way back in of the STEP file a plate leaves the workspace as (ADR-0146, `coupon_shape`). The workspace's plate is a rectangle with at
most one round hole at its centre (`mesher.hole_centre`), and its thickness is its layup's, so this reads exactly that much and refuses
everything else with what it found: nothing is repaired, guessed or left out silently.

The file is read by Gmsh's OpenCASCADE, the kernel that writes the product's own STEP files. A STEP file states its length unit, and the
kernel converts every coordinate to millimetres as it reads; which unit the file states is read here from its text as well
(`stated_length_unit`), so that a file with no unit, with several, or with one this reader was never tested on is refused by name instead
of read by the kernel's default. A unit defined as so many of another is read when the other is a metric unit and refused when it is
itself a defined unit (a foot as 12 inches): the kernel does not follow the second definition. What the text states and what the kernel
read must then agree (`_confirm_unit`): the corners the text states, in the unit it states, span the panel the kernel read.

The file's text is someone else's. It is read in one pass (`_plain`), no number in it that is not finite or is past `LARGEST_NUMBER`
reaches the kernel (`_refuse_numbers`), and the kernel is told to open no other file a file names (`Geometry.OCCImportLabels`).

What is accepted (`read_plate_step`):
- exactly one solid, and no surface beside it;
- flat and of one thickness: every face is a plane or a round wall, two planes are its two faces, and every other face runs straight
  through the thickness between them;
- a rectangular outline: four corners, square within `SIZE_TOLERANCE_MM`, each side one or more straight edges in line;
- no hole, or one round hole from face to face whose centre is within `CENTRE_TOLERANCE_MM` of the panel's;
- placed anywhere and turned any way in space: along the file's axes, when a round hole runs through it, along whichever side, or else
  its side along z is its smallest or one side is at most `THIN` of each other side; turned off them, only when its thickness is at most
  `THIN` of each side.

Which side is the thickness (`_through`): a plate's width runs along x, its length along y and its thickness along z, in the workspace and
in the file it writes. A round hole through the solid (`_bored`: a round face where the two flat faces across it each open in a loop of
round edges) runs from face to face, so its way is the thickness, whichever side that is along the axes, and the flat face across it
when the solid is turned; holes through it two ways are refused. A round face that is no such hole (a fillet, a notch, a hole that does
not go through, or one that slants through and opens in ellipses) tells nothing. With no hole to go by, a solid whose faces are square to
x, y and z has its thickness along z when its span along z is its smallest; else, when its span along x or y is at most `THIN` of each
other span, it is a panel standing on its edge or its end in the file (as a CAD program with y up draws a flat panel), whose thickness is
that span; else it is refused with its three spans: the file does not show which is the thickness. So every plate the product writes
with a hole reads back as itself, as does the same plate saved with y up or x up; one with no hole reads back when it is no thicker
than it is wide and long, and is refused when it is thicker, unless its width or its length is at most a third of each other side: it
then lies in its file as a panel on that edge would, and is read as one, that side and the thickness swapped, which the preview shows
by stating the file's thickness beside the layup's. A solid turned any other way with no hole has no axis to go by: its largest flat
face is one of its two faces, and it is refused unless it is clearly thinner than it is wide. A round face that does not run straight
through the thickness is refused as that when a hole showed the thickness, and against "the side taken for its thickness", with its
size, when the proportions or the largest face gave it. Thirds and ties are compared within `SIZE_TOLERANCE_MM`.

Which side is the length (`AXES`, `LONGER`): a panel that lies as the workspace draws a plate (its thickness along z, its sides along x
and y) keeps it: the side along y is the length, whichever is longer. A panel turned any other way, or standing on its edge, has no such
axis to go by, and its longer side is the length.

Sizes are stated to `SIZE_TOLERANCE_MM`, a nanometre: the last digits a kernel's arithmetic leaves are not a size anyone drew. A file
whose numbers are written with too few digits fails those checks by a little. By less than `COARSE_MM` it is refused as too coarse to
read, not as a shape it does not have. By more, but no more than the rounding of numbers written as finely as the file's can make in
that check, nothing in the file tells the rounding from the shape, and the refusal names both. How finely (`_finest`): the place its
points are written to, the hole's own among them, in millimetres by the unit it states, and its directions' place, a direction's 0 or 1
being an axis's and exact; numbers written with an exponent by the place of the largest at the most digits any shows, their zeros
saying nothing. How far, check by check (`Written`): a check of places (the outline's sides and corners, the hole's size and centre)
by the rounding of points alone; a check of a direction (a face that slopes, a hole that leans) by the rounding of directions over that
check's own lever; a check of places against the two faces (a corner off them, a face at a third height, the hole's wall, the volume)
by both, the faces' directions carried across the panel. A hole off the centre by no more than `Written.centre_mm` past the centre's
tolerance is either off the centre or put there by the rounding. Further out, it is the shape. A refusal (`PlateStepRefused`) states its sizes in the unit system of the plate that asked and never a path, a
module or the kernel's own message.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import numpy as np

from .coupon_shape import SMALLEST_MM
from .units import UNIT_LABEL, from_si
from .wing_shape import ShapeError, _gmsh, _quiet

MM = 1e-3  # metres per millimetre
SIZE_TOLERANCE_MM = 1e-6  # two sizes closer than this are one size: the tolerance the product's own STEP files are held to (ADR-0146)
CENTRE_TOLERANCE_MM = SMALLEST_MM  # a hole's centre within a micrometre of the panel's is at the centre: the smallest size the product draws
COARSE_MM = SMALLEST_MM  # a check that fails by less than this is the rounding of the file's numbers, not a feature of the part (`_out`)
LARGEST_NUMBER = 1e12  # no number of a file read here is larger: a million kilometres in millimetres
MOST_CORNERS = 512  # the corner points of a file whose stated unit is checked against the shape read; a panel has a few dozen at most
DIRECTION_TOLERANCE = 1e-6  # radians: two directions closer than this are parallel, or square to each other
# A span clearly smaller than another is at most this part of it: a panel standing on its edge in the file, along x or y, is this thin
# beside its other sides (else, with no hole to tell, it is read with its thickness along z only when that is its smallest side, and
# refused otherwise), and a turned panel is read only when its thickness is (else it is refused). A third leaves a plate the product
# writes 4 mm wide and 8 mm thick with no hole refused rather than read on its edge; one 4 mm wide and 12 mm thick is read on its edge, its
# width and thickness swapped. A third is compared within `SIZE_TOLERANCE_MM`, so a float's third of 0.3 is 0.1.
THIN = 1 / 3
SIGNIFICANT = 12  # the digits a size is written with in a row, as the workspace's lists keep a value
SAID = 6  # significant digits of a length in a refusal's words
HEADER = b"ISO-10303-21;"  # how every STEP file (ISO 10303-21) begins
AXES = "axes"  # the panel lies as the workspace draws a plate: the side along y is the length
LONGER = "longer"  # the panel is turned in space: the longer side is the length
# The length units a file may state, by how many millimetres one is. Each is read back through the kernel in the tests; a unit that is
# not in this table is refused by name, never read on trust. A unit may be a metric one (`SI_PREFIXES`) or defined as so many of a
# metric one; one defined through another defined unit is refused, because the kernel reads its numbers as millimetres.
LENGTH_UNITS: dict[float, str] = {1.0: "millimetres", 10.0: "centimetres", 1000.0: "metres", 25.4: "inches", 304.8: "feet"}
SI_PREFIXES = {"$": 1.0, ".MILLI.": 1e-3, ".CENTI.": 1e-2, ".DECI.": 1e-1, ".MICRO.": 1e-6, ".KILO.": 1e3}
CURVE_WORDS = {"Line": "straight", "Circle": "round"}  # how an edge is named in a refusal; any other kind is "curved"


class PlateStepRefused(ShapeError):
    """The file is not one flat rectangular panel with at most one round hole at its centre; the message says what was found."""


@dataclass(frozen=True)
class PlateRead:
    """What a STEP file of a flat panel holds, in millimetres, each size to `SIZE_TOLERANCE_MM`."""

    length: float
    width: float
    thickness: float
    hole_diameter: float | None  # None: the panel has no hole
    file_unit: str  # the length unit the file states, in words: "millimetres", "inches"
    length_from: str  # `AXES` or `LONGER`: how the length was told from the width


def size_text(value_mm: float, units: str, digits: int = SIGNIFICANT) -> str:
    """A size as a row of a plate stated in `units` takes it: plain digits, `digits` significant ones at most, no exponent, no trailing zeros."""
    stated = from_si(value_mm * MM, "length", units)
    text = format(Decimal(f"{stated:.{digits}g}"), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def _say(units: str) -> Callable[[float], str]:
    """A length in millimetres as a refusal states it: in the plate's own unit, with its label, to `SAID` significant digits."""
    return lambda value_mm: f"{size_text(_stated(value_mm), units, SAID)} {UNIT_LABEL[units]['length']}"


def _stated(value_mm: float) -> float:
    """A size to `SIZE_TOLERANCE_MM`, without the last digits a float's arithmetic leaves."""
    return float(f"{round(value_mm / SIZE_TOLERANCE_MM) * SIZE_TOLERANCE_MM:.9f}")


def _count(n: int, one: str, many: str | None = None) -> str:
    return f"{n} {one if n == 1 else many or one + 's'}"


# ------------------------------------------------------------------------------------------- the unit the file states

_OPENS = re.compile(rb"'|/\*")  # where a name (a string) or a comment begins
_STATEMENT = re.compile(rb"#(\d+)\s*=([^;]*);")  # read from text without names or comments, cut at its last semicolon: one pass
# the list of units a context assigns holds no parenthesis: stopping at the next one, an opening never closed costs what it holds
_CONTEXT = re.compile(rb"GLOBAL_UNIT_ASSIGNED_CONTEXT\s*\(\s*\(([^()]*)\)\s*\)")
_SI_LENGTH = re.compile(rb"SI_UNIT\s*\(\s*(\$|\.[A-Z]+\.)\s*,\s*\.METRE\.\s*\)")
_CONVERSION = re.compile(rb"CONVERSION_BASED_UNIT\s*\(\s*(?:'')+\s*,\s*#(\d+)\s*\)")
# the whole statement of a unit's measure, by either of its names, its value typed as a length measure or a bare number (as some older
# exporters write it, and the kernel reads it the same; the unit it counts must still be metric); any other way is not read on trust
_MEASURE = re.compile(rb"(?:LENGTH_)?MEASURE_WITH_UNIT\s*\(\s*(?:LENGTH_MEASURE\s*\(\s*([-+0-9.Ee]+)\s*\)|([-+0-9.Ee]+))\s*,\s*#(\d+)\s*\)")
_NUMBER = re.compile(rb"(?<![#\w.])[-+]?(?:\d+\.?\d*|\.\d+)(?:[Ee][-+]?\d+)?")
_NOT_A_NUMBER = re.compile(rb"(?<![\w.#])[-+]?(?:NAN|INF|INFINITY)(?![\w.])|#(?:INF|IND|QNAN|SNAN)\b", re.IGNORECASE)
_VERTEX = re.compile(rb"=\s*VERTEX_POINT\s*\(\s*(?:'')*\s*,\s*#(\d+)\s*\)")
_POINT = re.compile(rb"#(\d+)\s*=\s*CARTESIAN_POINT\s*\(\s*(?:'')*\s*,\s*\(([^()]*)\)\s*\)")
CHAINED_UNIT = ("The file defines its length unit as so many of another defined unit, not of a metric one (a foot as 12 inches, say). Such a unit "
                "is not read: a unit is read when it is metric, or defined as so many of a metric unit")
NOT_A_SIZE = "The file holds a number that cannot be a size: it is not a number, is infinite, or is larger than 1e12. Nothing was read from it"
NOT_READ = "The file could not be read as a STEP file: it begins as one, and its shape could not be read"


def _plain(data: bytes) -> tuple[bytes, bool]:
    """A STEP file's text without its comments and with every name (string) emptied, and whether the text is whole: False when it ends
    inside a name or a comment, and what follows the last one that closed is then left out. One pass over the bytes, each name and
    comment found by a search for where it ends, so text made to stall a pattern costs what its length costs. A quote doubled inside a
    name reads as two names side by side, which empties the same."""
    parts: list[bytes] = []
    at = 0
    while True:
        opens = _OPENS.search(data, at)
        if opens is None:
            parts.append(data[at:])
            return b"".join(parts), True
        parts.append(data[at:opens.start()])
        name = opens.group() == b"'"
        closes = data.find(b"'" if name else b"*/", opens.end())
        if closes < 0:
            return b"".join(parts), False
        parts.append(b"''" if name else b" ")
        at = closes + (1 if name else 2)


def _refuse_numbers(plain: bytes) -> None:
    """Refuses a file that holds a number the kernel cannot take: NAN, an infinity, or one past `LARGEST_NUMBER`. One coordinate of a
    small file set to NAN or 1.E400 kept the kernel busy past the time allowed, or ended it with a signal."""
    if _NOT_A_NUMBER.search(plain) or any(not abs(float(number)) <= LARGEST_NUMBER for number in _NUMBER.findall(plain)):
        raise PlateStepRefused(NOT_A_SIZE)


def stated_length_unit(data: bytes) -> tuple[float, str]:
    """The length unit a STEP file states for its shape: how many millimetres one is, and its name in words. Read from the unit contexts
    of the file's text (`GLOBAL_UNIT_ASSIGNED_CONTEXT`): an SI unit with its prefix, or a unit defined as so many of an SI unit (an inch
    as 25.4 mm). Refused: a file that states none, one that states several different ones, a unit that is not in `LENGTH_UNITS`, and a
    unit defined through another defined unit."""
    return _stated_unit(_plain(data)[0])


def _stated_unit(plain: bytes) -> tuple[float, str]:
    """`stated_length_unit` of a file's text as `_plain` leaves it."""
    # Each statement that names a unit, by its number as written without leading zeros (never as an integer: a number may be any length).
    statements = {number.lstrip(b"0"): body.strip() for number, body in _STATEMENT.findall(plain[: plain.rfind(b";") + 1]) if b"UNIT" in body}
    # Each statement a unit counts is worked out once, by its number, however many units name it: a file of thousands of units that all
    # count one long statement would otherwise have it read again for each of them, and take minutes.
    metrics: dict[bytes, float | None] = {}
    conversions: dict[bytes, float | None] = {}
    defined: dict[bytes, bool] = {}

    def is_defined(number: bytes) -> bool:
        """Whether a unit's statement defines it as so many of another unit."""
        if number not in defined:
            defined[number] = b"CONVERSION_BASED_UNIT" in statements.get(number, b"")
        return defined[number]

    def metric(number: bytes) -> float | None:
        """The millimetres of an SI length unit's statement, or None when it is not one whose prefix is read."""
        if number not in metrics:
            body = statements.get(number, b"")
            si = _SI_LENGTH.search(body) if b"LENGTH_UNIT" in body and not is_defined(number) else None
            prefix = None if si is None or len(_SI_LENGTH.findall(body)) != 1 else SI_PREFIXES.get(si.group(1).decode("ascii"))
            metrics[number] = None if prefix is None else prefix * 1000.0
        return metrics[number]

    def conversion(number: bytes) -> float | None:
        """The millimetres a measure statement (`_MEASURE`) gives a unit defined by it, or None when it is written another way. The unit
        it counts must be a metric unit itself. The kernel does not follow a second definition (it reads a foot stated as 12 inches as
        12 mm), so a unit defined through a defined unit is refused by name."""
        if number not in conversions:
            measure = _MEASURE.fullmatch(statements.get(number, b""))
            of_number = b"" if measure is None else measure.group(3).lstrip(b"0")
            if measure is not None and is_defined(of_number):
                raise PlateStepRefused(CHAINED_UNIT)
            try:
                of = math.nan if measure is None else float(measure.group(1) or measure.group(2))
            except ValueError:
                of = math.nan
            base = None if measure is None else metric(of_number)
            conversions[number] = None if base is None or not math.isfinite(of) or of <= 0 else of * base
        return conversions[number]

    def millimetres(number: bytes) -> float | None:
        body = statements.get(number)
        if body is None or b"LENGTH_UNIT" not in body:
            return None
        if b"CONVERSION_BASED_UNIT" not in body:
            return metric(number)
        # so many of another unit, by the measure statement it names
        based = _CONVERSION.search(body) if b"SI_UNIT" not in body else None
        return None if based is None else conversion(based.group(1).lstrip(b"0"))

    # every length unit a unit context of the file assigns, each worked out once however often it is named
    assigned = {reference.lstrip(b"0") for body in statements.values() for context in _CONTEXT.findall(body) for reference in re.findall(rb"#(\d+)", context)}
    found = [millimetres(number) for number in sorted(assigned) if b"LENGTH_UNIT" in statements.get(number, b"")]
    if not found:
        raise PlateStepRefused("The file states no length unit, so its sizes cannot be read. A STEP file states the unit its lengths are in")
    if any(factor is None for factor in found):
        raise PlateStepRefused(f"The file states a length unit that could not be read. Lengths in {_units_read()} are read")
    named = {next((known for known in LENGTH_UNITS if math.isclose(factor, known, rel_tol=1e-9)), factor) for factor in found}
    unknown = sorted(factor for factor in named if factor not in LENGTH_UNITS)
    if unknown:
        raise PlateStepRefused(f"The file states its lengths in a unit of {unknown[0]:g} mm, which is not read. Lengths in {_units_read()} are read")
    if len(named) > 1:
        raise PlateStepRefused(f"The file states more than one length unit ({' and '.join(LENGTH_UNITS[factor] for factor in sorted(named))}), "
                               "so it is not one part in one unit")
    factor = named.pop()
    return factor, LENGTH_UNITS[factor]


def _units_read() -> str:
    names = list(LENGTH_UNITS.values())
    return ", ".join(names[:-1]) + " and " + names[-1]


def _span(plain: bytes) -> float | None:
    """The largest distance between two corner points as the file's own text states them (each `VERTEX_POINT` and the `CARTESIAN_POINT`
    it names), in the file's unit; None when the text states fewer than two, more than `MOST_CORNERS`, or one that cannot be read."""
    wanted = {number.lstrip(b"0") for number in _VERTEX.findall(plain)}
    if not 2 <= len(wanted) <= MOST_CORNERS:
        return None
    points: dict[bytes, list[float]] = {}
    for number, inside in _POINT.findall(plain):
        if number.lstrip(b"0") in wanted:
            try:
                points[number.lstrip(b"0")] = [float(value) for value in inside.split(b",")]
            except ValueError:
                return None
    if len(points) != len(wanted) or any(len(point) != 3 for point in points.values()):
        return None
    at = np.asarray(list(points.values()), dtype=float)
    return float(np.sqrt(((at[:, None, :] - at[None, :, :]) ** 2).sum(axis=2).max()))


_WRITTEN = re.compile(rb"[-+]?(\d*)\.(\d*)(?:[Ee]([-+]?\d{1,4}))?")  # a real as written: its digits before and after its point, its exponent
_DIRECTION = re.compile(rb"=\s*DIRECTION\s*\(\s*(?:'')*\s*,\s*\(([^()]*)\)\s*\)")
TWICE_ROOT_3 = 2 * math.sqrt(3)  # a point or a direction out by half a place in each of three numbers, for each of two compared, twice over


@dataclass(frozen=True)
class Written:
    """How finely a file's numbers are written (`_written`): the place of the last digit of its points' coordinates, in millimetres (the
    corners', the hole's centre and every other point's), and of its directions' components (`_finest`). 0 where nothing shows them
    rounded.

    Each check has its own band, by what its numbers are (the fourth review: the rounding of the directions carried across the panel was
    laid on checks no direction moves). A check of places, an outline's sides and corners or a hole's size and centre, is out by the
    rounding of points alone, however large the panel (`points`). A check of a direction, a face that slopes or a hole that leans, is out
    by the rounding of directions carried over that check's own lever (`turns`). A check of places against the two faces, a corner off
    them, a face at a third height, a hole's wall or the volume, which go by the thickness between the faces, is out by both, the faces'
    directions carried across the panel (`faces`). Each gives how far, in millimetres, and the words that name it."""

    point_mm: float = 0.0
    direction: float = 0.0

    def points(self, say: Callable[[float], str]) -> tuple[float, str]:
        """How far the rounding of points can put a check of places out: a point out by half a place in each coordinate, for each of the
        two things a check compares, and twice over, since a check may compare two such differences (two opposite sides)."""
        return TWICE_ROOT_3 * self.point_mm, f"the rounding of numbers written to {say(self.point_mm)}"

    def turns(self, lever_mm: float, lever: str) -> tuple[float, str]:
        """How far the rounding of directions can put a check of a direction out over its lever, `lever_mm` (in words, `lever`): each of
        the two directions compared out by half a place in each component, twice over."""
        return TWICE_ROOT_3 * self.direction * lever_mm, f"the rounding of directions written to {_place(self.direction)} over {lever}"

    def faces(self, say: Callable[[float], str], reach_mm: float) -> tuple[float, str]:
        """How far the rounding can put a check of places against the faces out: the points', and the faces' directions carried across
        the panel, `reach_mm` corner to corner. A file whose directions are all axes (`_finest`) has the points' alone."""
        out, words = self.points(say)
        if not self.direction:
            return out, words
        return (out + TWICE_ROOT_3 * self.direction * reach_mm,
                f"{words} and of directions written to {_place(self.direction)} over the panel's {say(reach_mm)} corner to corner")

    @property
    def centre_mm(self) -> float:
        """How far the rounding can put a centred hole off the panel's centre: the hole's centre, and the mean of the corners, each out
        by half a place in each of three coordinates."""
        return math.sqrt(3) * self.point_mm


def _place(place: float) -> str:
    """A direction's place in plain digits: 0.0001."""
    return f"{place:.{max(0, round(-math.log10(place)))}f}" if place > 0 else "0"


def _finest(lists: list[bytes], axis: bool = False) -> float:
    """How finely the numbers of these comma-separated lists are written, in their unit: the place of the last digit their rounding
    leaves, 0 if nothing shows one. A number written without an exponent is written to a place, the same for all of a file's numbers,
    and a whole number (`250.`) says nothing of how many digits its file keeps: the finest place any of them shows. A number written
    with an exponent (2.5007E+02) is written to so many significant digits, so its place grows with its size: the most digits any of them
    shows, at the place of the largest of them; a zero (0.0000E+00) says nothing, since it is written with all its digits whatever its
    file keeps (the fourth review: such zeros were taken as written finest). With `axis`, the lists are directions, and a component of 0
    or 1 (0.000, -1.000) is an axis's, exact, and says nothing either. A file that writes both ways has the coarser of the two."""
    places: list[int] = []
    digits, largest = 0, 0.0
    for inside in lists:
        for value in inside.split(b","):
            written = _WRITTEN.fullmatch(value.strip())
            if written is None:
                continue
            number = abs(float(written.group(0)))
            if axis and number in (0.0, 1.0):
                continue
            if written.group(3) is None:
                if written.group(2):
                    places.append(len(written.group(2)))
            elif number > 0.0:
                digits = max(digits, len((written.group(1) + written.group(2)).lstrip(b"0")))
                largest = max(largest, number)
    # held under 1e-300, so no text makes the power underflow; the largest number is under `LARGEST_NUMBER` (`_refuse_numbers`)
    plain = 10.0 ** -min(max(places), 300) if places else 0.0
    exponent = 10.0 ** max(math.floor(math.log10(largest)) - (digits - 1), -300) if largest > 0.0 and digits else 0.0
    return max(plain, exponent)


def _written(plain: bytes, factor: float) -> Written:
    """How finely a file's points and directions in space are written, its points' place in millimetres by the unit it states (`factor`).
    A point or a direction of two numbers is on a face's own parameters (an angle round a hole's wall, 6.28318530718), not in space."""
    def spatial(lists: list[bytes]) -> list[bytes]:
        return [inside for inside in lists if inside.count(b",") == 2]

    return Written(point_mm=_finest(spatial([inside for _, inside in _POINT.findall(plain)])) * factor,
                   direction=_finest(spatial(_DIRECTION.findall(plain)), axis=True))


def _confirm_unit(plain: bytes, factor: float, file_unit: str, read: PlateRead) -> None:
    """Refuses a panel whose sizes, read by the kernel, are not the file's own numbers in the unit the file's text states. The unit's name
    comes from the text and the sizes from the kernel, which converts by what it made of the file: where the two differ (a unit stated
    twice, stated outside the file's data, or in a form the kernel reads another way) the sizes would be given under the wrong unit.
    The corners of a rectangular panel span its diagonal through the thickness, so the corner points the text states, times the stated
    unit, must span the same."""
    diagonal = math.sqrt(read.length ** 2 + read.width ** 2 + read.thickness ** 2)
    span = _span(plain)
    if span is None or abs(span * factor - diagonal) > 1e-6 * diagonal + 10 * SIZE_TOLERANCE_MM:
        raise PlateStepRefused(f"The file's sizes could not be checked against the unit it states ({file_unit}): the corner points in its text and the "
                               "shape read from it do not agree, so nothing was read from it")


# ------------------------------------------------------------------------------------------- the shape

def _unit(vector) -> np.ndarray:
    v = np.asarray(vector, dtype=float)
    return v / np.linalg.norm(v)


def _parallel(a: np.ndarray, b: np.ndarray) -> bool:
    return float(np.linalg.norm(np.cross(a, b))) <= DIRECTION_TOLERANCE


def _square(a: np.ndarray, b: np.ndarray) -> bool:
    return abs(float(np.dot(a, b))) <= DIRECTION_TOLERANCE


def _levels(values: list[float], within: float = SIZE_TOLERANCE_MM) -> list[float]:
    """The distinct values of a list, two closer than `within` being one, in rising order."""
    out: list[float] = []
    for value in sorted(values):
        if not out or value - out[-1] > within:
            out.append(value)
    return out


def _coarse(say: Callable[[float], str], what: str) -> PlateStepRefused:
    """The refusal of a file whose numbers fail a check by less than `COARSE_MM`: what is out is the rounding of the numbers the file
    was written with, so it is not told as a chamfer, a taper or a corner the part does not have."""
    return PlateStepRefused(f"The file's numbers are too coarse to read the panel: {what}, by less than {say(COARSE_MM)}. "
                            "Save the file with more digits and read it again")


def _out(say: Callable[[float], str], out_mm: float, band: tuple[float, str], what: str, shape: str) -> PlateStepRefused:
    """The refusal of a check that fails by `out_mm`: under `COARSE_MM`, the file's numbers are too coarse (`_coarse`, `what`); within
    what the rounding of the file's numbers can make in this check (`band`, from `Written`: how far, and its words), the `shape` it would
    be or the rounding, both named, since nothing in the file tells them apart; further out, the `shape`."""
    if out_mm < COARSE_MM:
        return _coarse(say, what)
    reach, words = band
    if out_mm <= reach:
        return PlateStepRefused(f"{shape}, or the file's numbers are too coarse to tell: it is out by {say(out_mm)}, and {words} can put it out "
                                "that far. Save the file with more digits and read it again")
    return PlateStepRefused(shape)


def _spread(values: list[float], within: float) -> tuple[int, float]:
    """How many levels the values make, two closer than `within` being one, and how far apart the furthest two of one level lie."""
    levels: list[list[float]] = []
    for value in sorted(values):
        if levels and value - levels[-1][-1] <= within:
            levels[-1].append(value)
        else:
            levels.append([value])
    return len(levels), max(level[-1] - level[0] for level in levels)


def _tan(sine: float) -> float:
    """The tangent of an angle from its sine, for an angle under a right angle."""
    return sine / math.sqrt(max(1.0 - sine * sine, 1e-300))


def _edge_words(kinds: list[str]) -> str:
    """The edges of a loop in words: "2 straight edges and 2 round ones"."""
    words = [CURVE_WORDS.get(kind, "curved") for kind in kinds]
    parts = [_count(words.count(word), f"{word} edge") for word in ("straight", "round", "curved") if word in words]
    return " and ".join(parts)


def _loops(gmsh, face: int) -> list[list[int]]:
    """The curves of each closed loop that bounds a face."""
    _, curves = gmsh.model.occ.getCurveLoops(face)
    return [[int(curve) for curve in loop] for loop in curves]


def _point(gmsh, tag: int) -> np.ndarray:
    return np.asarray(gmsh.model.getValue(0, tag, []), dtype=float)


def _ends(gmsh, curve: int) -> list[int]:
    return [tag for _, tag in gmsh.model.getBoundary([(1, curve)], oriented=False, combined=False)]


def _on_curve(gmsh, curve: int, n: int = 5) -> np.ndarray:
    """A few points along a curve, its ends left out."""
    low, high = gmsh.model.getParametrizationBounds(1, curve)
    at = [low[0] + (high[0] - low[0]) * (k + 0.5) / n for k in range(n)]
    return np.asarray(gmsh.model.getValue(1, curve, at), dtype=float).reshape(-1, 3)


def _extent(gmsh, curves: list[int]) -> float:
    """How far a loop reaches: the diagonal of the box round its curves. The outline's is the largest of a face's loops."""
    boxes = np.asarray([gmsh.model.getBoundingBox(1, curve) for curve in curves], dtype=float)
    return float(np.linalg.norm(boxes[:, 3:].max(axis=0) - boxes[:, :3].min(axis=0)))


def _corners(gmsh, curves: list[int], least_mm: float = 0.0, bends: bool = False) -> list:
    """The corners of a closed loop of straight edges, in order round it: the points where its direction turns. Edges in line are one side.
    With `least_mm`, a turn that carries the shorter of its two edges less than that far out of line is no corner. With `bends`, how far
    each turn carries it out of line, in place of the corners."""
    ends = {curve: _ends(gmsh, curve) for curve in curves}
    if any(len(pair) != 2 for pair in ends.values()):
        raise PlateStepRefused("The outline is not a closed run of edges that meet end to end")
    order, left = [curves[0]], set(curves[1:])
    chain = list(ends[curves[0]])
    while left:
        following = next((curve for curve in left if chain[-1] in ends[curve]), None)
        if following is None:
            raise PlateStepRefused("The outline is not a closed run of edges that meet end to end")
        a, b = ends[following]
        chain.append(b if a == chain[-1] else a)
        order.append(following)
        left.remove(following)
    if chain[-1] != chain[0]:
        raise PlateStepRefused("The outline is not a closed run of edges that meet end to end")
    points = [_point(gmsh, tag) for tag in chain[:-1]]
    count = len(points)

    def bend(k: int) -> float | None:
        """How far the turn at a point carries the shorter of its two edges out of line; None where the edges are in line."""
        before, after = points[k] - points[k - 1], points[(k + 1) % count] - points[k]
        if _parallel(_unit(before), _unit(after)):
            return None
        return float(np.linalg.norm(np.cross(_unit(before), _unit(after)))) * min(float(np.linalg.norm(before)), float(np.linalg.norm(after)))

    out = [bend(k) for k in range(count)]
    if bends:
        return [b for b in out if b is not None]
    return [points[k] for k in range(count) if out[k] is not None and out[k] >= least_mm]


def read_plate_step(step_path: Path | str, units: str = "mm-MPa") -> PlateRead:
    """The flat rectangular panel a STEP file holds. `units` is the unit system of the plate that asks, in which a refusal states its
    sizes; the sizes returned are in millimetres. Raises `PlateStepRefused` with what was found for any file that is not one flat
    rectangular solid with at most one round through hole at its centre, and `ShapeError` where Gmsh is not installed."""
    say = _say(units)
    path = Path(step_path)
    data = path.read_bytes()
    if not data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(HEADER):
        raise PlateStepRefused("This is not a STEP file: a STEP file begins with ISO-10303-21;")
    plain, whole = _plain(data)
    factor, file_unit = _stated_unit(plain)
    if not whole:  # it ends inside a name or a comment: cut short or damaged, and not the kernel's to guess at
        raise PlateStepRefused(NOT_READ)
    _refuse_numbers(plain)
    written = _written(plain, factor)  # how finely its numbers are written: how far their rounding can put a check out
    if path.suffix.lower() not in (".step", ".stp"):
        raise ShapeError("A STEP file's name ends in .step or .stp")

    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    before = gmsh.option.getString("Geometry.OCCTargetUnit")
    labels = gmsh.option.getNumber("Geometry.OCCImportLabels")
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        # the kernel keeps the unit it converts to for the whole process, whatever asked for it last: millimetres are asked for by name
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        # With labels the kernel reads the file's documents too and opens any other file one of them names, by any path on this machine.
        # Nothing here uses a label, so they are off while a file from outside is read.
        gmsh.option.setNumber("Geometry.OCCImportLabels", 0)
        gmsh.model.add("plate-read")
        try:
            with _quiet():
                gmsh.model.occ.importShapes(str(path), highestDimOnly=False)
            gmsh.model.occ.synchronize()
        except Exception as exc:  # the kernel's own failure: a plain refusal, the cause chained for the log
            raise PlateStepRefused(NOT_READ) from exc
        try:
            read = _panel(gmsh, say, file_unit, written)
        except PlateStepRefused:
            raise
        except Exception as exc:  # as above: none of the kernel's words reach a refusal
            raise PlateStepRefused("The file's shape could not be measured, so nothing was read from it") from exc
        _confirm_unit(plain, factor, file_unit, read)
        return read
    finally:
        gmsh.option.setString("Geometry.OCCTargetUnit", before)
        gmsh.option.setNumber("Geometry.OCCImportLabels", labels)
        if owned:
            gmsh.finalize()
        else:
            gmsh.model.remove()


def _opens(gmsh, face: int) -> bool:
    """Whether a flat face has a loop of round edges inside its outline: the opening of a round hole."""
    loops = sorted(_loops(gmsh, face), key=lambda loop: -_extent(gmsh, loop))
    return any(all(gmsh.model.getType(1, curve) == "Circle" for curve in loop) for loop in loops[1:])


def _bored(gmsh, planes: list[int], walls: list[int], equation: dict[int, np.ndarray]) -> list[np.ndarray]:
    """The ways round holes run through the solid: the way of a round face where two flat faces across it each open in a loop of round
    edges, the hole's two ends. A round face that is no round hole through the solid (a fillet, a rounded edge or corner, a notch, a
    slot, a hole that does not go through) shows no way. Each way is looked at once, through a hole or not, and each face for an opening
    once at most (the fifth review: a way that was no hole through was looked at again for every round face along it, and every face
    across it again for an opening, so 400 blind holes took 15 s)."""
    ways: list[np.ndarray] = []
    seen: list[np.ndarray] = []
    opening: dict[int, bool] = {}

    def opens(face: int) -> bool:
        if face not in opening:
            opening[face] = _opens(gmsh, face)
        return opening[face]

    for wall in walls:
        way = _unit(gmsh.model.getEntityProperties(2, wall)[1][3:6])
        if any(_parallel(way, other) for other in seen):
            continue
        seen.append(way)
        if sum(1 for face in planes if _parallel(_unit(equation[face][:3]), way) and opens(face)) >= 2:
            ways.append(way)
    return ways


def _through(gmsh, solid: int, planes: list[int], walls: list[int], equation: dict[int, np.ndarray], area: dict[int, float],
             say: Callable[[float], str]) -> tuple[bool, int, bool]:
    """Whether the solid lies along the file's axes (every flat face square to x, y or z), the flat face its thickness runs through, and
    whether a hole told it. A round hole through the solid (`_bored`) runs from face to face, so its way is the thickness, whichever side
    that is: along the axes, the side it runs along, whatever the proportions (the fourth review: a plate saved with y up, thicker than
    wide, was refused though its hole showed its thickness); turned, the flat face across it. Holes through it two ways are refused.
    With no such hole (a round face that is a fillet, a notch or a hole that does not go through tells nothing), the proportions tell it:
    along the axes, a block whose span along z is its smallest (or as small as another) is read as the workspace draws a plate, its
    thickness along z; else a block whose span along x or along y is at most `THIN` of each of its other spans is a panel standing on its
    edge or its end in the file, as a CAD program with y up draws a flat panel, and that span is its thickness; any other block is refused
    with its three spans: the file does not show which is its thickness, and a guess would read a plate thicker than it is wide, or a
    panel on its edge, with its width for its thickness. Turned any other way, its largest flat face is one of its two faces (and `_panel`
    reads it only when it is clearly thinner than it is wide). Sizes and thirds are compared within `SIZE_TOLERANCE_MM`."""
    axes = np.eye(3)
    largest = max(planes, key=lambda face: area[face])
    bored = _bored(gmsh, planes, walls, equation)
    if len(bored) > 1:
        raise PlateStepRefused(f"The panel has round holes through it in {_count(len(bored), 'direction')}. A plate here has one round hole at its "
                               "centre, through its thickness")
    hole = bored[0] if bored else None
    across = lambda direction: [face for face in planes if _parallel(_unit(equation[face][:3]), direction)]  # noqa: E731
    if not all(any(_parallel(_unit(equation[face][:3]), axis) for axis in axes) for face in planes):
        facing = across(hole) if hole is not None else []
        return False, max(facing, key=lambda face: area[face]) if facing else largest, hole is not None
    low, high = np.split(np.asarray(gmsh.model.getBoundingBox(3, solid), dtype=float), 2)
    span = [_stated(float(s)) for s in high - low]
    if hole is not None:
        thin = [k for k in range(3) if _parallel(hole, axes[k])]
    elif span[2] <= min(span[0], span[1]) + SIZE_TOLERANCE_MM:
        thin = [2]
    else:
        thin = [k for k in (0, 1) if all(span[k] <= THIN * span[j] + SIZE_TOLERANCE_MM for j in range(3) if j != k)]
    if not thin:
        raise PlateStepRefused(f"The file does not show which side of the panel is its thickness: its sides along x, y and z are {say(span[0])}, "
                               f"{say(span[1])} and {say(span[2])}, the side along z is not its smallest, and no side is at most a third of each "
                               "other side. Save the panel with its thickness along z and no larger than its other sides, or on its edge with its "
                               "thickness at most a third of each other side")
    facing = across(axes[thin[0]])
    return True, max(facing, key=lambda face: area[face]) if facing else largest, hole is not None


def _panel(gmsh, say: Callable[[float], str], file_unit: str, written: Written = Written()) -> PlateRead:  # noqa: B008  # frozen
    """The panel of the model the kernel holds, or the refusal that says what it holds instead. `written` is how finely the file's
    numbers are written (`_written`): how far their rounding can put a check out, which a refusal then names beside the shape."""
    model, occ = gmsh.model, gmsh.model.occ
    solids = [tag for _, tag in model.getEntities(3)]
    surfaces = [tag for _, tag in model.getEntities(2)]
    if not solids:
        held = f"{_count(len(surfaces), 'surface')} with no thickness" if surfaces else "no shape at all"
        raise PlateStepRefused(f"The file holds no solid: it holds {held}. A panel is read as one solid with its thickness")
    if len(solids) > 1:
        raise PlateStepRefused(f"The file holds {len(solids)} solids, an assembly. One panel is read: save the panel alone as its own file")
    solid = solids[0]
    faces = [tag for _, tag in model.getBoundary([(3, solid)], oriented=False)]
    loose = len(set(surfaces) - set(faces))
    if loose:
        raise PlateStepRefused(f"The file holds one solid and {_count(loose, 'surface')} that {'is' if loose == 1 else 'are'} no part of it. "
                               "One panel is read: save the panel alone as its own file")

    kinds = {face: model.getType(2, face) for face in faces}
    planes = [face for face in faces if kinds[face] == "Plane"]
    walls = [face for face in faces if kinds[face] == "Cylinder"]
    other = [kinds[face] for face in faces if kinds[face] not in ("Plane", "Cylinder")]
    area = {face: occ.getMass(2, face) for face in faces}
    if not planes:
        raise PlateStepRefused(f"The solid is not flat: none of its {_count(len(faces), 'face')} is a plane")
    if kinds[max(faces, key=lambda face: area[face])] != "Plane":
        raise PlateStepRefused("The solid is not flat: its largest face is curved, and a panel's largest faces are its two flat ones")
    if other:
        cones = other.count("Cone")
        found = f"{_count(cones, 'conical face')} (a countersunk hole?)" if cones == len(other) else _count(len(other), "curved face")
        raise PlateStepRefused(f"The solid is not a flat panel of one thickness: it has {found}")

    # the two faces: the plane the thickness runs through (`_through`), and the plane across the thickness from it
    equation = {face: np.asarray(model.getEntityProperties(2, face)[1], dtype=float) for face in planes}
    along_axes, top, holed = _through(gmsh, solid, planes, walls, equation, area, say)
    normal = _unit(equation[top][:3])
    level = lambda face: -equation[face][3] * float(np.dot(equation[face][:3], normal))  # noqa: E731  # how far along the normal a plane lies
    across = [face for face in planes if _parallel(_unit(equation[face][:3]), normal)]
    sides = [face for face in planes if face not in across]
    sloped = [face for face in sides if not _square(_unit(equation[face][:3]), normal)]
    corner_points = np.asarray([_point(gmsh, tag) for _, tag in model.getBoundary([(3, solid)], oriented=False, recursive=True)], dtype=float)
    along_normal = corner_points @ normal
    # how far the panel reaches corner to corner, however it is turned: twice its furthest corner from their mean (its diagonal, for a box)
    reach = 2 * float(np.linalg.norm(corner_points - corner_points.mean(axis=0), axis=1).max())
    if sloped:
        # How far each of these faces leans: a side across the solid's depth, a face that is nearly one of the two across the solid's
        # reach. Under `COARSE_MM` it is the rounding of the file's numbers, not a chamfer (`_out`).
        # Each face over its own lever, by the rounding of directions alone (`Written.turns`): one that slopes further than the rounding
        # can make over its lever is a shape, whatever the others.
        depth = float(along_normal.max() - along_normal.min())
        leans = []
        for face in sloped:
            direction = _unit(equation[face][:3])
            across_it, with_it = abs(float(np.dot(direction, normal))), float(np.linalg.norm(np.cross(direction, normal)))
            leans.append((depth * _tan(across_it), written.turns(depth, f"its thickness of {say(depth)}")) if across_it < with_it else
                         (reach * _tan(with_it), written.turns(reach, f"the panel's {say(reach)} corner to corner")))
        lean, band = max(leans, key=lambda found: (found[0] > found[1][0], found[0]))
        raise _out(say, lean, band, "its sides are not square to its two faces",
                   f"The solid is not a flat panel of one thickness: {_count(len(sloped), 'face')} {'slopes' if len(sloped) == 1 else 'slope'} "
                   "across its thickness (a chamfer or a taper)")
    heights = _levels([level(face) for face in across])
    if len(heights) > 2:
        band = written.faces(say, reach)
        two, out = _spread([level(face) for face in across], max(COARSE_MM, band[0]))
        raise _out(say, out if two == 2 else math.inf, band, "its flat faces lie at more than two heights",
                   f"The solid is not a flat panel of one thickness: it has flat faces at {len(heights)} heights (a step, a pocket or a hole that "
                   "does not go through)")
    if len(heights) < 2:
        raise PlateStepRefused("The solid is not a flat panel: no flat face lies across its thickness from its largest one")
    if len(across) != 2:
        raise PlateStepRefused(f"The panel's two faces are drawn as {len(across)} separate faces, so its outline cannot be read as one rectangle")
    bottom = next(face for face in across if face != top)
    thickness = heights[1] - heights[0]
    if not along_axes:
        # A turned panel has no axis to tell its thickness by, only its largest faces: it is read only when it is clearly thinner than it
        # is wide, and otherwise refused, so that a panel thicker than it is wide is never read with its width taken for its thickness.
        directions: list[np.ndarray] = []
        for face in sides:
            direction = _unit(equation[face][:3])
            if not any(_parallel(direction, seen) for seen in directions):
                directions.append(direction)
        spans = sorted(_stated(float(np.ptp(corner_points @ direction))) for direction in directions)
        if spans and _stated(thickness) > THIN * spans[0] + SIZE_TOLERANCE_MM:
            sizes = [say(size) for size in sorted([_stated(thickness), *spans[:2]])]
            raise PlateStepRefused(f"The panel is turned in the file and is not clearly thinner than it is wide: its sides are {', '.join(sizes[:-1])} "
                                   f"and {sizes[-1]}. A turned panel is read only when its thickness is at most a third of each other side, so which "
                                   "side is its thickness is not guessed. Save it lying as a plate is drawn here, its thickness along z and its sides "
                                   "along x and y")
    for wall in walls:
        axis = _unit(model.getEntityProperties(2, wall)[1][3:6])
        if not _parallel(axis, normal):
            # With a round hole through it, its thickness is the hole's way (`_through`), and this face runs across it. With none, it is
            # the side its proportions give, or a turned panel's largest face, which is all that is said of it: the face may be a fillet,
            # a notch, a hole that does not go through, or a hole that slants through the panel, whose openings are not circles.
            taken = "its thickness" if holed else "the side taken for its thickness"
            raise _out(say, thickness * _tan(float(np.linalg.norm(np.cross(axis, normal)))), written.turns(thickness, f"its thickness of {say(thickness)}"),
                       f"a round face does not run square through {taken}",
                       f"The solid is not a flat panel of one thickness: a round face does not run straight through {taken}"
                       + ("" if holed else f", {say(_stated(thickness))}"))
    corner_levels = _levels([float(value) for value in along_normal])
    if len(corner_levels) != 2 or abs((corner_levels[1] - corner_levels[0]) - thickness) > SIZE_TOLERANCE_MM:
        out = max(min(abs(float(value) - height) for height in heights) for value in along_normal)  # how far a corner is off both faces
        raise _out(say, out, written.faces(say, reach), "its corners do not lie on its two faces",
                   "The solid is not a flat panel of one thickness: its corners do not all lie on its two faces")

    # the outline: the loop of the face that reaches furthest; any other loop is a hole
    loops = sorted(_loops(gmsh, top), key=lambda loop: -_extent(gmsh, loop))
    under = sorted(_loops(gmsh, bottom), key=lambda loop: -_extent(gmsh, loop))
    outline, holes = loops[0], loops[1:]
    edge_kinds = [model.getType(1, curve) for curve in outline]
    if any(kind != "Line" for kind in edge_kinds):
        raise PlateStepRefused(f"The outline is not a rectangle: it has {_edge_words(edge_kinds)} (rounded corners, or a curved side)")
    corners = _corners(gmsh, outline)
    if len(corners) != 4:
        bends = sorted(_corners(gmsh, outline, bends=True), reverse=True)  # how far each turn carries its shorter edge out of line
        raise _out(say, bends[4] if len(bends) > 4 and bends[3] > max(COARSE_MM, written.points(say)[0]) else math.inf, written.points(say),
                   "the edges of one of its sides are not in line",
                   f"The outline is not a rectangle: it has {len(corners)} corners, and a rectangle has 4 (a notch, a step or a cut at an edge)")
    side = [float(np.linalg.norm(corners[(k + 1) % 4] - corners[k])) for k in range(4)]
    diagonals = [float(np.linalg.norm(corners[2] - corners[0])), float(np.linalg.norm(corners[3] - corners[1]))]
    unequal, askew = max(abs(side[0] - side[2]), abs(side[1] - side[3])), abs(diagonals[0] - diagonals[1])
    if unequal > SIZE_TOLERANCE_MM or askew > SIZE_TOLERANCE_MM:
        sides_said = ", ".join(say(s) for s in side)
        # a trapezoid, or any four sides that do not pair: how far, since the sides as said may look equal
        raise _out(say, max(unequal, askew), written.points(say), "its opposite sides are not equal" if unequal > SIZE_TOLERANCE_MM else "its corners are not square",
                   f"The outline is not a rectangle: its opposite sides differ by {say(unequal)} (its four sides are {sides_said})" if unequal > SIZE_TOLERANCE_MM
                   else f"The outline is not a rectangle: its four sides are {sides_said} and its corners are not square")
    along = [_unit(corners[1] - corners[0]), _unit(corners[2] - corners[1])]
    centre = sum(corners) / 4

    # a hole: one loop of round edges on each face, a round wall between them from face to face, at the centre
    diameter: float | None = None
    if len(holes) > 1 or len(under) - 1 > 1:
        many = max(len(holes), len(under) - 1)
        raise PlateStepRefused(f"The panel has {many} holes or cut-outs. A plate here has one round hole at its centre; several holes are not read yet")
    if len(holes) != len(under) - 1:
        raise PlateStepRefused("The panel has a hole or a pocket that does not go through: it opens on one face only")
    if not holes and walls:
        raise PlateStepRefused(f"The solid is not a plain panel: it has {_count(len(walls), 'round face')} that {'is' if len(walls) == 1 else 'are'} no through hole")
    if holes:
        hole_kinds = [model.getType(1, curve) for loop in (holes[0], under[1]) for curve in loop]
        if any(kind != "Circle" for kind in hole_kinds):
            raise PlateStepRefused(f"The panel's cut-out is not a round hole: its edge has {_edge_words([model.getType(1, c) for c in holes[0]])} "
                                   "(a slot, a square or an oval)")
        if not walls:
            raise PlateStepRefused("The panel's hole is not round all the way through: no round wall joins its two openings")
        axes = [np.asarray(model.getEntityProperties(2, wall)[1], dtype=float) for wall in walls]
        radius = float(axes[0][6])
        on_face = lambda point: point - normal * (float(np.dot(point, normal)) - level(top))  # noqa: E731  # dropped onto the outline's plane
        hole = on_face(axes[0][:3])
        rims = np.vstack([_on_curve(gmsh, curve) for loop in (holes[0], under[1]) for curve in loop])
        from_axis = np.linalg.norm(np.cross(rims - axes[0][:3], normal), axis=1)
        uneven = max(max(abs(float(a[6]) - radius) for a in axes), max(float(np.linalg.norm(on_face(a[:3]) - hole)) for a in axes),
                     float(np.abs(from_axis - radius).max()))
        if uneven > SIZE_TOLERANCE_MM:
            raise _out(say, uneven, written.points(say), "its hole is not of one diameter about one centre",
                       "The panel's hole is not one round hole of one diameter all the way through (a counterbore, or two holes that meet)")
        wall_area = sum(area[wall] for wall in walls)
        if not math.isclose(wall_area, 2 * math.pi * radius * thickness, rel_tol=1e-6):  # the wall's height, by its area, beside the thickness
            raise _out(say, abs(wall_area / (2 * math.pi * radius) - thickness), written.faces(say, reach), "its hole's wall does not reach from one face to the other",
                       "The panel's hole does not go through: its round wall does not reach from one face to the other")
        offset = hole - centre
        off = [float(np.dot(offset, direction)) for direction in along]
        away = float(np.linalg.norm(offset))
        where = (f"The hole is {say(away)} off the panel's centre ({say(abs(off[0]))} along its {say(side[0])} side and {say(abs(off[1]))} along "
                 f"its {say(side[1])} side)")
        # Off the centre by no more than the rounding of the numbers the file is written with can put a centred hole (`Written.centre_mm`,
        # the hole's own and the corners' numbers each out by half a place), past the centre's tolerance: nothing in the file tells the
        # two apart, so both are named.
        if CENTRE_TOLERANCE_MM < away <= CENTRE_TOLERANCE_MM + written.centre_mm:
            raise PlateStepRefused(f"{where}: either it is off the centre, which is not read yet, or the file's numbers, written to "
                                   f"{say(written.point_mm)}, put a centred hole that far off. Save the file with more digits to tell, and read it again")
        if away > CENTRE_TOLERANCE_MM:
            raise PlateStepRefused(f"{where}. A plate here has its hole at the centre; a hole off the centre is not read yet")
        diameter = 2 * radius

    # what was read is the whole solid: its volume is the rectangle's, less the hole, times the thickness
    expected = (side[0] * side[1] - (math.pi * (diameter / 2) ** 2 if diameter else 0.0)) * thickness
    if not math.isclose(occ.getMass(3, solid), expected, rel_tol=1e-6):  # the difference, as a thickness over the outline
        raise _out(say, abs(occ.getMass(3, solid) - expected) / (side[0] * side[1]), written.faces(say, reach),
                   "its volume is not its outline's area, less the hole, times its thickness",
                   "The solid is not a plain panel: its volume is not its outline's area, less the hole, times its thickness, so something in it "
                   "was not understood")

    # which side is the length: the side along y for a panel that lies as the workspace draws a plate, else the longer side
    x, y, z = np.eye(3)
    lies = _parallel(normal, z) and ((_parallel(along[0], x) and _parallel(along[1], y)) or (_parallel(along[0], y) and _parallel(along[1], x)))
    if lies:
        length, width = (side[0], side[1]) if _parallel(along[0], y) else (side[1], side[0])
    else:
        length, width = max(side[0], side[1]), min(side[0], side[1])
    return PlateRead(length=_stated(length), width=_stated(width), thickness=_stated(thickness),
                     hole_diameter=None if diameter is None else _stated(diameter),
                     file_unit=file_unit, length_from=AXES if lies else LONGER)
