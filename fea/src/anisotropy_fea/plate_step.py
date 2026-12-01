"""A flat rectangular panel read from a STEP file: its length, width, thickness and the one round hole at its centre (ADR-0147).

The way back in of the STEP file a plate leaves the workspace as (ADR-0146, `coupon_shape`). The workspace's plate is a rectangle with at
most one round hole at its centre (`mesher.hole_centre`), and its thickness is its layup's, so this reads exactly that much and refuses
everything else with what it found: nothing is repaired, guessed or left out silently.

The file is read by Gmsh's OpenCASCADE, the kernel that writes the product's own STEP files. A STEP file states its length unit, and the
kernel converts every coordinate to millimetres as it reads; which unit the file states is read here from its text as well
(`stated_length_unit`), so that a file with no unit, with several, or with one this reader was never tested on is refused by name instead
of read by the kernel's default.

What is accepted (`read_plate_step`):
- exactly one solid, and no surface beside it;
- flat and of one thickness: every face is a plane or a round wall, two planes are its two faces, and every other face runs straight
  through the thickness between them;
- a rectangular outline: four corners, square within `SIZE_TOLERANCE_MM`, each side one or more straight edges in line;
- no hole, or one round hole from face to face whose centre is within `CENTRE_TOLERANCE_MM` of the panel's;
- placed anywhere and turned any way in space.

Which side is the length (`AXES`, `LONGER`): a plate's length runs along y and its width along x, in the workspace and in the file it
writes. A panel that lies that way in the file (its thickness along z, its sides along x and y) keeps it: the side along y is the length,
whichever is longer. A panel turned any other way has no such axis to go by, and its longer side is the length.

Sizes are stated to `SIZE_TOLERANCE_MM`, a nanometre: the last digits a kernel's arithmetic leaves are not a size anyone drew. A refusal
(`PlateStepRefused`) states its sizes in the unit system of the plate that asked and never a path, a module or the kernel's own message.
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
DIRECTION_TOLERANCE = 1e-6  # radians: two directions closer than this are parallel, or square to each other
SIGNIFICANT = 12
SAID = 6  # significant digits of a length in a refusal's words  # the digits a size is written with in a row, as the workspace's lists keep a value
HEADER = b"ISO-10303-21;"  # how every STEP file (ISO 10303-21) begins
AXES = "axes"  # the panel lies as the workspace draws a plate: the side along y is the length
LONGER = "longer"  # the panel is turned in space: the longer side is the length
# The length units a file may state, by how many millimetres one is. Each is read back through the kernel in the tests; a unit that is
# not in this table is refused by name, never read on trust.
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

_COMMENT = re.compile(rb"/\*.*?\*/", re.DOTALL)
_STATEMENT = re.compile(rb"#(\d+)\s*=\s*((?:'(?:[^']|'')*'|[^;'])*);")
_STRING = re.compile(rb"'(?:[^']|'')*'")
_CONTEXT = re.compile(rb"GLOBAL_UNIT_ASSIGNED_CONTEXT\s*\(\s*\(([^)]*)\)\s*\)")
_SI_LENGTH = re.compile(rb"SI_UNIT\s*\(\s*(\$|\.[A-Z]+\.)\s*,\s*\.METRE\.\s*\)")
_CONVERSION = re.compile(rb"CONVERSION_BASED_UNIT\s*\(\s*'((?:[^']|'')*)'\s*,\s*#(\d+)\s*\)")
_MEASURE = re.compile(rb"LENGTH_MEASURE_WITH_UNIT\s*\(\s*LENGTH_MEASURE\s*\(\s*([-+0-9.Ee]+)\s*\)\s*,\s*#(\d+)\s*\)")


def stated_length_unit(data: bytes) -> tuple[float, str]:
    """The length unit a STEP file states for its shape: how many millimetres one is, and its name in words. Read from the unit contexts
    of the file's text (`GLOBAL_UNIT_ASSIGNED_CONTEXT`): an SI unit with its prefix, or a unit defined as so many of another (an inch as
    25.4 mm). Refused: a file that states none, one that states several different ones, and a unit that is not in `LENGTH_UNITS`."""
    # Each statement without what its strings hold: a part named like a unit, or like a unit context, states no unit.
    statements = {int(number): _STRING.sub(b"''", body) for number, body in _STATEMENT.findall(_COMMENT.sub(b" ", data)) if b"UNIT" in body}

    def millimetres(number: int, depth: int = 0) -> float | None:
        body = statements.get(number)
        if body is None or depth > 8 or b"LENGTH_UNIT" not in body:
            return None
        si = _SI_LENGTH.search(body)
        if si is not None:
            prefix = SI_PREFIXES.get(si.group(1).decode("ascii"))
            return None if prefix is None else prefix * 1000.0
        based = _CONVERSION.search(body)
        measure = _MEASURE.search(statements.get(int(based.group(2)), b"")) if based is not None else None
        if measure is None:
            return None
        try:
            of, base = float(measure.group(1)), millimetres(int(measure.group(2)), depth + 1)
        except ValueError:
            return None
        return None if base is None or not math.isfinite(of) or of <= 0 else of * base

    found: list[float | None] = []
    for body in statements.values():
        for context in _CONTEXT.findall(body):
            for reference in re.findall(rb"#(\d+)", context):
                if b"LENGTH_UNIT" in statements.get(int(reference), b""):
                    found.append(millimetres(int(reference)))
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


# ------------------------------------------------------------------------------------------- the shape

def _unit(vector) -> np.ndarray:
    v = np.asarray(vector, dtype=float)
    return v / np.linalg.norm(v)


def _parallel(a: np.ndarray, b: np.ndarray) -> bool:
    return float(np.linalg.norm(np.cross(a, b))) <= DIRECTION_TOLERANCE


def _square(a: np.ndarray, b: np.ndarray) -> bool:
    return abs(float(np.dot(a, b))) <= DIRECTION_TOLERANCE


def _levels(values: list[float]) -> list[float]:
    """The distinct values of a list, two closer than `SIZE_TOLERANCE_MM` being one, in rising order."""
    out: list[float] = []
    for value in sorted(values):
        if not out or value - out[-1] > SIZE_TOLERANCE_MM:
            out.append(value)
    return out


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


def _corners(gmsh, curves: list[int]) -> list[np.ndarray]:
    """The corners of a closed loop of straight edges, in order round it: the points where its direction turns. Edges in line are one side."""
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
    return [points[k] for k in range(count)
            if not _parallel(_unit(points[k] - points[k - 1]), _unit(points[(k + 1) % count] - points[k]))]


def read_plate_step(step_path: Path | str, units: str = "mm-MPa") -> PlateRead:
    """The flat rectangular panel a STEP file holds. `units` is the unit system of the plate that asks, in which a refusal states its
    sizes; the sizes returned are in millimetres. Raises `PlateStepRefused` with what was found for any file that is not one flat
    rectangular solid with at most one round through hole at its centre, and `ShapeError` where Gmsh is not installed."""
    say = _say(units)
    path = Path(step_path)
    data = path.read_bytes()
    if not data.lstrip(b"\xef\xbb\xbf \t\r\n").startswith(HEADER):
        raise PlateStepRefused("This is not a STEP file: a STEP file begins with ISO-10303-21;")
    _, file_unit = stated_length_unit(data)
    if path.suffix.lower() not in (".step", ".stp"):
        raise ShapeError("A STEP file's name ends in .step or .stp")

    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    before = gmsh.option.getString("Geometry.OCCTargetUnit")
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        # the kernel keeps the unit it converts to for the whole process, whatever asked for it last: millimetres are asked for by name
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.add("plate-read")
        try:
            with _quiet():
                gmsh.model.occ.importShapes(str(path), highestDimOnly=False)
            gmsh.model.occ.synchronize()
        except Exception as exc:  # the kernel's own failure: a plain refusal, the cause chained for the log
            raise PlateStepRefused("The file could not be read as a STEP file: it begins as one, and its shape could not be read") from exc
        try:
            return _panel(gmsh, say, file_unit)
        except PlateStepRefused:
            raise
        except Exception as exc:  # as above: none of the kernel's words reach a refusal
            raise PlateStepRefused("The file's shape could not be measured, so nothing was read from it") from exc
    finally:
        gmsh.option.setString("Geometry.OCCTargetUnit", before)
        if owned:
            gmsh.finalize()
        else:
            gmsh.model.remove()


def _panel(gmsh, say: Callable[[float], str], file_unit: str) -> PlateRead:
    """The panel of the model the kernel holds, or the refusal that says what it holds instead."""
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

    # the two faces: the plane of the largest area, and the plane across the thickness from it
    equation = {face: np.asarray(model.getEntityProperties(2, face)[1], dtype=float) for face in planes}
    top = max(planes, key=lambda face: area[face])
    normal = _unit(equation[top][:3])
    level = lambda face: -equation[face][3] * float(np.dot(equation[face][:3], normal))  # noqa: E731  # how far along the normal a plane lies
    across = [face for face in planes if _parallel(_unit(equation[face][:3]), normal)]
    sides = [face for face in planes if face not in across]
    sloped = [face for face in sides if not _square(_unit(equation[face][:3]), normal)]
    if sloped:
        raise PlateStepRefused(f"The solid is not a flat panel of one thickness: {_count(len(sloped), 'face')} "
                               f"{'slopes' if len(sloped) == 1 else 'slope'} across its thickness (a chamfer or a taper)")
    heights = _levels([level(face) for face in across])
    if len(heights) > 2:
        raise PlateStepRefused(f"The solid is not a flat panel of one thickness: it has flat faces at {len(heights)} heights "
                               "(a step, a pocket or a hole that does not go through)")
    if len(heights) < 2:
        raise PlateStepRefused("The solid is not a flat panel: no flat face lies across its thickness from its largest one")
    if len(across) != 2:
        raise PlateStepRefused(f"The panel's two faces are drawn as {len(across)} separate faces, so its outline cannot be read as one rectangle")
    bottom = next(face for face in across if face != top)
    thickness = heights[1] - heights[0]
    for wall in walls:
        if not _parallel(_unit(model.getEntityProperties(2, wall)[1][3:6]), normal):
            raise PlateStepRefused("The solid is not a flat panel of one thickness: a round face does not run straight through its thickness")
    corner_levels = _levels([float(np.dot(_point(gmsh, tag), normal)) for _, tag in model.getBoundary([(3, solid)], oriented=False, recursive=True)])
    if len(corner_levels) != 2 or abs((corner_levels[1] - corner_levels[0]) - thickness) > SIZE_TOLERANCE_MM:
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
        raise PlateStepRefused(f"The outline is not a rectangle: it has {len(corners)} corners, and a rectangle has 4 (a notch, a step or a cut at an edge)")
    side = [float(np.linalg.norm(corners[(k + 1) % 4] - corners[k])) for k in range(4)]
    diagonals = [float(np.linalg.norm(corners[2] - corners[0])), float(np.linalg.norm(corners[3] - corners[1]))]
    if abs(side[0] - side[2]) > SIZE_TOLERANCE_MM or abs(side[1] - side[3]) > SIZE_TOLERANCE_MM or abs(diagonals[0] - diagonals[1]) > SIZE_TOLERANCE_MM:
        raise PlateStepRefused(f"The outline is not a rectangle: its four sides are {', '.join(say(s) for s in side)} and its corners are not square")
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
        if (any(abs(float(a[6]) - radius) > SIZE_TOLERANCE_MM or float(np.linalg.norm(on_face(a[:3]) - hole)) > SIZE_TOLERANCE_MM for a in axes)
                or float(np.abs(from_axis - radius).max()) > SIZE_TOLERANCE_MM):
            raise PlateStepRefused("The panel's hole is not one round hole of one diameter all the way through (a counterbore, or two holes that meet)")
        wall_area = sum(area[wall] for wall in walls)
        if not math.isclose(wall_area, 2 * math.pi * radius * thickness, rel_tol=1e-6):
            raise PlateStepRefused("The panel's hole does not go through: its round wall does not reach from one face to the other")
        offset = hole - centre
        off = [float(np.dot(offset, direction)) for direction in along]
        if float(np.linalg.norm(offset)) > CENTRE_TOLERANCE_MM:
            raise PlateStepRefused(f"The hole is {say(float(np.linalg.norm(offset)))} off the panel's centre ({say(abs(off[0]))} along its "
                                   f"{say(side[0])} side and {say(abs(off[1]))} along its {say(side[1])} side). A plate here has its hole at the "
                                   "centre; a hole off the centre is not read yet")
        diameter = 2 * radius

    # what was read is the whole solid: its volume is the rectangle's, less the hole, times the thickness
    expected = (side[0] * side[1] - (math.pi * (diameter / 2) ** 2 if diameter else 0.0)) * thickness
    if not math.isclose(occ.getMass(3, solid), expected, rel_tol=1e-6):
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
