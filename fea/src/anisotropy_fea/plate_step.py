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
- placed anywhere and turned any way in space: along the file's axes, only when its hole runs along z or along its smallest side, or else
  its side along z is its smallest or one side is at most `THIN` of each other side; turned off them, only when its thickness is at most
  `THIN` of each side.

Which side is the thickness (`_through`): a plate's width runs along x, its length along y and its thickness along z, in the workspace and
in the file it writes. A hole runs from face to face, so a solid whose round faces all run one way has its thickness that way: along
the axes, when that way is z or the solid's smallest side. Else a solid whose faces are square to x, y and z has its thickness along z
when its span along z is its smallest; else, when its span along x or y is at most `THIN` of each other span, it is a panel standing on
its edge or its end in the file (as a CAD program with y up draws a flat panel), whose thickness is that span; else it is refused with its
three spans: the file does not show which is the thickness. So every plate the product writes with a hole reads back as itself; one with
no hole reads back when it is no thicker than it is wide and long, and is refused when it is thicker, unless its width or its length is
at most a third of each other side: it then lies in its file as a panel on that edge would, and is read as one, that side and the
thickness swapped, which the preview shows by stating the file's thickness beside the layup's. A solid turned any other way has no axis
to go by: the flat face across its round faces, or else its largest, is one of its two faces, and it is refused unless it is clearly
thinner than it is wide. Thirds and ties are compared within `SIZE_TOLERANCE_MM`.

Which side is the length (`AXES`, `LONGER`): a panel that lies as the workspace draws a plate (its thickness along z, its sides along x
and y) keeps it: the side along y is the length, whichever is longer. A panel turned any other way, or standing on its edge, has no such
axis to go by, and its longer side is the length.

Sizes are stated to `SIZE_TOLERANCE_MM`, a nanometre: the last digits a kernel's arithmetic leaves are not a size anyone drew. A file
whose numbers are written with too few digits fails those checks by less than `COARSE_MM`, and is refused as too coarse to read, not as
a shape it does not have. A refusal (`PlateStepRefused`) states its sizes in the unit system of the plate that asked and never a path, a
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
COARSE_MM = SMALLEST_MM  # a check that fails by less than this is the rounding of the file's numbers, not a feature of the part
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
# the whole statement of a unit's measure, by either of its names; any other way of writing one is not read on trust
_MEASURE = re.compile(rb"(?:LENGTH_)?MEASURE_WITH_UNIT\s*\(\s*LENGTH_MEASURE\s*\(\s*([-+0-9.Ee]+)\s*\)\s*,\s*#(\d+)\s*\)")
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
            of_number = b"" if measure is None else measure.group(2).lstrip(b"0")
            if measure is not None and is_defined(of_number):
                raise PlateStepRefused(CHAINED_UNIT)
            try:
                of = math.nan if measure is None else float(measure.group(1))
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


_WRITTEN = re.compile(rb"[-+]?\d*\.(\d*)(?:[Ee]([-+]?\d{1,4}))?")  # a real as written: the digits after its point, and its exponent


def _written_step(plain: bytes) -> float | None:
    """The place of the last digit the file's corner points are written to, in the file's unit: 1e-4 for a file written to four decimals.
    The finest place any of their numbers is written to, since a whole number (`250.`) says nothing of how many digits its file keeps.
    None when the text states fewer than two corner points or more than `MOST_CORNERS`, as `_span`."""
    wanted = {number.lstrip(b"0") for number in _VERTEX.findall(plain)}
    if not 2 <= len(wanted) <= MOST_CORNERS:
        return None
    places: list[int] = []
    for number, inside in _POINT.findall(plain):
        if number.lstrip(b"0") in wanted:
            for value in inside.split(b","):
                written = _WRITTEN.fullmatch(value.strip())
                if written is not None:
                    places.append(len(written.group(1)) - int(written.group(2) or 0))
    # held between 1e-300 and 1e12 of the file's unit, the largest number a file may hold, so no text makes the power overflow
    return 10.0 ** -min(max(max(places), -12), 300) if places else None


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


def _corners(gmsh, curves: list[int], least_mm: float = 0.0) -> list[np.ndarray]:
    """The corners of a closed loop of straight edges, in order round it: the points where its direction turns. Edges in line are one side.
    With `least_mm`, a turn that carries the shorter of its two edges less than that far out of line is no corner."""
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

    def turns(k: int) -> bool:
        before, after = points[k] - points[k - 1], points[(k + 1) % count] - points[k]
        if _parallel(_unit(before), _unit(after)):
            return False
        out_of_line = float(np.linalg.norm(np.cross(_unit(before), _unit(after)))) * min(float(np.linalg.norm(before)), float(np.linalg.norm(after)))
        return out_of_line >= least_mm

    return [points[k] for k in range(count) if turns(k)]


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
    step = _written_step(plain)
    rounding_mm = 0.0 if step is None else step * factor  # how far a coordinate the file states may be from the one drawn, twice over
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
            read = _panel(gmsh, say, file_unit, rounding_mm)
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


def _round_way(gmsh, walls: list[int]) -> np.ndarray | None:
    """The one direction every round face of the solid runs along (a hole's axis, or the corners' of a rounded outline), or None when it
    has none or they run more ways than one."""
    ways = [_unit(gmsh.model.getEntityProperties(2, wall)[1][3:6]) for wall in walls]
    return ways[0] if ways and all(_parallel(way, ways[0]) for way in ways) else None


def _through(gmsh, solid: int, planes: list[int], walls: list[int], equation: dict[int, np.ndarray], area: dict[int, float],
             say: Callable[[float], str]) -> tuple[bool, int]:
    """Whether the solid lies along the file's axes (every flat face square to x, y or z), and the flat face its thickness runs through.
    A hole runs from face to face, so where the solid's round faces all run one way, that way tells the thickness: along the axes, when
    it is z, as the workspace draws a plate, whatever the proportions, or the solid's smallest side; turned, when a flat face lies across
    it. Else, along the axes, a block whose span along z is its smallest (or as small as another) is read as the workspace draws a plate,
    its thickness along z; else a block whose span along x or along y is at most `THIN` of each of its other spans is a panel standing on
    its edge or its end in the file, as a CAD program with y up draws a flat panel, and that span is its thickness; any other block is
    refused with its three spans: the file does not show which is its thickness, and a guess would read a plate thicker than it is wide,
    or a panel on its edge, with its width for its thickness. Turned any other way, its largest flat face is one of its two faces (and
    `_panel` reads it only when it is clearly thinner than it is wide). Sizes and thirds are compared within `SIZE_TOLERANCE_MM`."""
    axes = np.eye(3)
    largest = max(planes, key=lambda face: area[face])
    way = _round_way(gmsh, walls)
    across = lambda direction: [face for face in planes if _parallel(_unit(equation[face][:3]), direction)]  # noqa: E731
    if not all(any(_parallel(_unit(equation[face][:3]), axis) for axis in axes) for face in planes):
        facing = across(way) if way is not None else []
        return False, max(facing, key=lambda face: area[face]) if facing else largest
    low, high = np.split(np.asarray(gmsh.model.getBoundingBox(3, solid), dtype=float), 2)
    span = [_stated(float(s)) for s in high - low]
    holed = [k for k in range(3) if way is not None and _parallel(way, axes[k])]
    if holed and (holed[0] == 2 or span[holed[0]] <= min(span) + SIZE_TOLERANCE_MM):
        thin = holed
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
    return True, max(facing, key=lambda face: area[face]) if facing else largest


def _panel(gmsh, say: Callable[[float], str], file_unit: str, rounding_mm: float = 0.0) -> PlateRead:
    """The panel of the model the kernel holds, or the refusal that says what it holds instead. `rounding_mm` is the place of the last
    digit the file's corner points are written to (`_written_step`), in millimetres: how far a hole's centre may be put off the panel's by
    the rounding of the file's own numbers."""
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
    along_axes, top = _through(gmsh, solid, planes, walls, equation, area, say)
    normal = _unit(equation[top][:3])
    level = lambda face: -equation[face][3] * float(np.dot(equation[face][:3], normal))  # noqa: E731  # how far along the normal a plane lies
    across = [face for face in planes if _parallel(_unit(equation[face][:3]), normal)]
    sides = [face for face in planes if face not in across]
    sloped = [face for face in sides if not _square(_unit(equation[face][:3]), normal)]
    corner_points = np.asarray([_point(gmsh, tag) for _, tag in model.getBoundary([(3, solid)], oriented=False, recursive=True)], dtype=float)
    along_normal = corner_points @ normal
    if sloped:
        # How far each of these faces leans: a side across the solid's depth, a face that is nearly one of the two across the solid's
        # reach. Under `COARSE_MM` it is the rounding of the file's numbers, not a chamfer.
        depth = float(along_normal.max() - along_normal.min())
        reach = float(np.linalg.norm(corner_points.max(axis=0) - corner_points.min(axis=0)))
        leans = []
        for face in sloped:
            direction = _unit(equation[face][:3])
            across_it, with_it = abs(float(np.dot(direction, normal))), float(np.linalg.norm(np.cross(direction, normal)))
            leans.append(depth * _tan(across_it) if across_it < with_it else reach * _tan(with_it))
        if max(leans) < COARSE_MM:
            raise _coarse(say, "its sides are not square to its two faces")
        raise PlateStepRefused(f"The solid is not a flat panel of one thickness: {_count(len(sloped), 'face')} "
                               f"{'slopes' if len(sloped) == 1 else 'slope'} across its thickness (a chamfer or a taper)")
    heights = _levels([level(face) for face in across])
    if len(heights) > 2:
        if len(_levels([level(face) for face in across], COARSE_MM)) == 2:
            raise _coarse(say, "its flat faces lie at more than two heights")
        raise PlateStepRefused(f"The solid is not a flat panel of one thickness: it has flat faces at {len(heights)} heights "
                               "(a step, a pocket or a hole that does not go through)")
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
        reach = sorted(_stated(float(np.ptp(corner_points @ direction))) for direction in directions)
        if reach and _stated(thickness) > THIN * reach[0] + SIZE_TOLERANCE_MM:
            sizes = [say(size) for size in sorted([_stated(thickness), *reach[:2]])]
            raise PlateStepRefused(f"The panel is turned in the file and is not clearly thinner than it is wide: its sides are {', '.join(sizes[:-1])} "
                                   f"and {sizes[-1]}. A turned panel is read only when its thickness is at most a third of each other side, so which "
                                   "side is its thickness is not guessed. Save it lying as a plate is drawn here, its thickness along z and its sides "
                                   "along x and y")
    for wall in walls:
        axis = _unit(model.getEntityProperties(2, wall)[1][3:6])
        if not _parallel(axis, normal):
            if thickness * _tan(float(np.linalg.norm(np.cross(axis, normal)))) < COARSE_MM:
                raise _coarse(say, "its hole does not run square through its thickness")
            raise PlateStepRefused("The solid is not a flat panel of one thickness: a round face does not run straight through its thickness")
    corner_levels = _levels([float(value) for value in along_normal])
    if len(corner_levels) != 2 or abs((corner_levels[1] - corner_levels[0]) - thickness) > SIZE_TOLERANCE_MM:
        nearly = _levels([float(value) for value in along_normal], COARSE_MM)
        if len(nearly) == 2 and abs((nearly[1] - nearly[0]) - thickness) < COARSE_MM:
            raise _coarse(say, "its corners do not lie on its two faces")
        raise PlateStepRefused("The solid is not a flat panel of one thickness: its corners do not all lie on its two faces")

    # the outline: the loop of the face that reaches furthest; any other loop is a hole
    loops = sorted(_loops(gmsh, top), key=lambda loop: -_extent(gmsh, loop))
    under = sorted(_loops(gmsh, bottom), key=lambda loop: -_extent(gmsh, loop))
    outline, holes = loops[0], loops[1:]
    edge_kinds = [model.getType(1, curve) for curve in outline]
    if any(kind != "Line" for kind in edge_kinds):
        raise PlateStepRefused(f"The outline is not a rectangle: it has {_edge_words(edge_kinds)} (rounded corners, or a curved side)")
    corners = _corners(gmsh, outline)
    if len(corners) != 4:
        if len(_corners(gmsh, outline, COARSE_MM)) == 4:
            raise _coarse(say, "the edges of one of its sides are not in line")
        raise PlateStepRefused(f"The outline is not a rectangle: it has {len(corners)} corners, and a rectangle has 4 (a notch, a step or a cut at an edge)")
    side = [float(np.linalg.norm(corners[(k + 1) % 4] - corners[k])) for k in range(4)]
    diagonals = [float(np.linalg.norm(corners[2] - corners[0])), float(np.linalg.norm(corners[3] - corners[1]))]
    unequal, askew = max(abs(side[0] - side[2]), abs(side[1] - side[3])), abs(diagonals[0] - diagonals[1])
    if unequal > SIZE_TOLERANCE_MM or askew > SIZE_TOLERANCE_MM:
        if max(unequal, askew) < COARSE_MM:
            raise _coarse(say, "its opposite sides are not equal" if unequal > SIZE_TOLERANCE_MM else "its corners are not square")
        sides_said = ", ".join(say(s) for s in side)
        if unequal > SIZE_TOLERANCE_MM:  # a trapezoid, or any four sides that do not pair: how far, since the sides as said may look equal
            raise PlateStepRefused(f"The outline is not a rectangle: its opposite sides differ by {say(unequal)} (its four sides are {sides_said})")
        raise PlateStepRefused(f"The outline is not a rectangle: its four sides are {sides_said} and its corners are not square")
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
            if uneven < COARSE_MM:
                raise _coarse(say, "its hole is not of one diameter about one centre")
            raise PlateStepRefused("The panel's hole is not one round hole of one diameter all the way through (a counterbore, or two holes that meet)")
        wall_area = sum(area[wall] for wall in walls)
        if not math.isclose(wall_area, 2 * math.pi * radius * thickness, rel_tol=1e-6):
            if abs(wall_area / (2 * math.pi * radius) - thickness) < COARSE_MM:  # the wall's height, by its area, beside the thickness
                raise _coarse(say, "its hole's wall does not reach from one face to the other")
            raise PlateStepRefused("The panel's hole does not go through: its round wall does not reach from one face to the other")
        offset = hole - centre
        off = [float(np.dot(offset, direction)) for direction in along]
        away = float(np.linalg.norm(offset))
        # Off the centre by less than `COARSE_MM` past its tolerance, and by no more than the rounding of the numbers the file is written
        # with (each of the hole's and the corners' three coordinates out by up to half a place): the rounding, as the checks above call it.
        if CENTRE_TOLERANCE_MM < away < CENTRE_TOLERANCE_MM + COARSE_MM and away <= math.sqrt(3) * rounding_mm:
            raise PlateStepRefused(f"The file's numbers are too coarse to read the panel: its hole is {say(away)} off the panel's centre, within the "
                                   "rounding of the numbers it is written with. Save the file with more digits and read it again")
        if away > CENTRE_TOLERANCE_MM:
            raise PlateStepRefused(f"The hole is {say(float(np.linalg.norm(offset)))} off the panel's centre ({say(abs(off[0]))} along its "
                                   f"{say(side[0])} side and {say(abs(off[1]))} along its {say(side[1])} side). A plate here has its hole at the "
                                   "centre; a hole off the centre is not read yet")
        diameter = 2 * radius

    # what was read is the whole solid: its volume is the rectangle's, less the hole, times the thickness
    expected = (side[0] * side[1] - (math.pi * (diameter / 2) ** 2 if diameter else 0.0)) * thickness
    if not math.isclose(occ.getMass(3, solid), expected, rel_tol=1e-6):
        if abs(occ.getMass(3, solid) - expected) / (side[0] * side[1]) < COARSE_MM:  # the difference, as a thickness over the outline
            raise _coarse(say, "its volume is not its outline's area, less the hole, times its thickness")
        raise PlateStepRefused("The solid is not a plain panel: its volume is not its outline's area, less the hole, times its thickness, so "
                               "something in it was not understood")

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
