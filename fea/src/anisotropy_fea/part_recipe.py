"""A part described by named sizes and building moves, drawn as the file the part flow reads (ADR-0213).

`drawn_part` (ADR-0206) draws one shape: a flat rectangle with round holes. A customer's part, or a design of the library, is more
than that: a rib shaped like an airfoil with holes for its spars, a bracket with a flange, a channel, a tube. This module draws such a
part from one description, `anisotropy.drawn-part.v2` (`SCHEMA`), the description the CAD stage plans, the library keeps as a design's
recipe and the model record keeps as `drawn`:

    {"schema": "anisotropy.drawn-part.v2",
     "sizes": {"chord_mm": 450, "spar_d_mm": 20, "front_spar_at_mm": 112.5},
     "moves": [{"id": "web", "move": "sheet", "outline": {"is": "airfoil", "naca": "0012", "chord_mm": {"size": "chord_mm"}}},
               {"id": "front-spar", "move": "cutout", "in": "web", "shape": {"is": "round", "diameter_mm": {"size": "spar_d_mm"}},
                "at_mm": [{"size": "front_spar_at_mm"}, 0]}]}

- `sizes`: the part's named sizes. A name ends in `_mm` (a length or a place, in millimetres), `_count` (a whole number) or `_degrees`
  (an angle), and every named size is used by a move. Any number of a move may be a number or a reference to them,
  {"size": name, "times": k, "plus": p}, where `plus` is a number or another reference: its value is the size times k plus p. A
  reference is read only where its kind of size is (a count where a count is read). So one named size changed (`with_sizes`) changes
  every move that uses it, and `uses` lists where each is used, as sum of times x size plus a number.
- `moves`, built in order, each with its own `id` (lower-case letters, digits and hyphens):
  - `sheet`: one flat wall in the x-y plane at z = 0, its side A facing +z, drawn at its mid-surface (a surface: the layup gives its
    thickness, as `drawn_part`'s panel). Its `outline` is a `rectangle` {length_mm, width_mm}, x across the width from 0 and y along
    the length from 0, as v1's panel; a `circle` {diameter_mm} centred on the origin; a `polygon` {points_mm: [[x, y], ...]}, a simple one of 3 to `MOST_POINTS` corners; or an
    `airfoil` {chord_mm, naca: "dddd" | points: {upper: [[x, z], ...], lower: [...]}}, the chord along x from 0 and the airfoil's
    thickness along +y, its points fractions of the chord from the leading edge, drawn as a spline through them for each surface
    (a NACA four-digit airfoil through `AIRFOIL_POINTS` points from its formula, closer at the nose), an open trailing edge closed
    by a straight line.
  - `cutout`: through the wall `in` (a sheet before it): a `round` {diameter_mm}, a `slot` {length_mm tip to tip, width_mm,
    angle_degrees from x toward y}, a `rectangle` {width_mm along x, height_mm along y} or a `polygon` {points_mm, offsets from the
    centre}, centred `at_mm` [x, y]. One wholly inside its wall and clear of the wall's edges is a hole; one that crosses the outline
    is a notch, and changes the outline. `repeat` {count, step_mm: [dx, dy]} makes a row of the same cutout, each copy its own
    feature (`id.1`, `id.2`, ...). Cutouts lie apart from each other.
  - `flange`, `profile`, `tube`: walls standing on others and swept sections (`_wall_moves`, ADR-0213 amendment 1).
- An `anisotropy.drawn-part.v1` description (`drawn_part`) is read as a rectangle sheet `panel` and round cutouts `hole-1`,
  `hole-2`, ..., and draws the same file and the same map.

Nothing is defaulted (ADR-0003). A description is read strictly (`read_recipe`): an unknown key, a number that is not finite, a size
out of range, a reference to a size not named, a shape this version does not draw is refused with a `RecipeRefused` that says which,
in plain words, with sizes in millimetres, never a path, a module or the kernel's words.

How a drawing is made sure of (`draw_recipe`). The shape is built twice in Gmsh's OpenCASCADE kernel. The first build is the check:
each outline and each cutout is built alone and measured against the description's own arithmetic (its area; the airfoil's spline
through every point it states); each cutout is found inside its wall and clear of its edges (a hole), across its outline (a notch),
or refused (outside the wall, touching an edge, meeting another cutout); the wall cut by its cutouts is one surface of the outline's
area less its holes' and its notches'. The second build is the shape alone, as v1 builds it, written as the STEP file. That file is
then read by `part_map.read_part`, the reader every customer's file goes through, and what it reads must be what was built: the
walls, each wall's area, centre, edges and holes, no join where none was built and a join where one was, and the part's kind where
the description fixes it. Only then is a drawing answered, with `features`: what each move became in the map.
"""

from __future__ import annotations

import copy
import math
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from .drawn_part import LARGEST_MM, SMALLEST_MM, DrawnPartRefused
from .drawn_part import SCHEMA as V1_SCHEMA
from .wing_shape import ShapeError, _gmsh, _quiet

SCHEMA = "anisotropy.drawn-part.v2"
MOST_MOVES = 64
MOST_SIZES = 64
MOST_POINTS = 200  # corners of a polygon, points of an airfoil's surface
MOST_COPIES = 64  # copies of one repeated cutout
MOST_CUTOUTS = 256  # cutouts of a whole part, copies counted
MOST_DEPTH = 8  # references inside references
MOST_DEGREES = 360.0
AIRFOIL_POINTS = 61  # points of a NACA airfoil's surface, as the wing's file draws it
NAME_LONGEST = 64
NAME = re.compile(r"[a-z][a-z0-9_]*")
IDENT = re.compile(r"[a-z][a-z0-9-]*")
KINDS = {"_mm": "length", "_count": "count", "_degrees": "angle"}
AREA_SHARE = 1e-9  # a built area agrees with the description's arithmetic to this share of its wall's outline
READ_MM = 1e-5  # a place or a size read back from the file agrees with the one built to this: the map keeps 1e-6 mm
THROUGH_MM = 1e-6  # an airfoil's spline passes through each point it states within this


class RecipeRefused(DrawnPartRefused):
    """The description cannot be drawn: what it states is missing, is not a size, or is not a shape this version draws."""


# --- the description, read -------------------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Outline:
    is_: str  # rectangle, circle, polygon, airfoil
    points: tuple[tuple[float, float], ...] = ()  # rectangle and polygon corners, in order; four points of a circle
    chord_mm: float = 0.0
    naca: str | None = None
    upper: tuple[tuple[float, float], ...] = ()  # airfoil, fractions of the chord
    lower: tuple[tuple[float, float], ...] = ()
    length_mm: float = 0.0
    width_mm: float = 0.0  # a rectangle's width, a circle's diameter


@dataclass(frozen=True)
class Shape:
    is_: str  # round, slot, rectangle, polygon
    diameter_mm: float = 0.0
    length_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    angle_degrees: float = 0.0
    points: tuple[tuple[float, float], ...] = ()  # polygon offsets

    @property
    def area_mm2(self) -> float:
        if self.is_ == "round":
            return math.pi * self.diameter_mm**2 / 4
        if self.is_ == "slot":
            return (self.length_mm - self.width_mm) * self.width_mm + math.pi * self.width_mm**2 / 4
        if self.is_ == "rectangle":
            return self.width_mm * self.height_mm
        return abs(_shoelace(self.points))


@dataclass(frozen=True)
class Sheet:
    id: str
    outline: Outline


@dataclass(frozen=True)
class Cut:
    """One cutout as drawn: a move, or one copy of a repeated move (`feature` id.1, id.2, ...)."""

    move: str
    feature: str
    sheet: str
    shape: Shape
    at: tuple[float, float]


@dataclass(frozen=True)
class Recipe:
    """A description read and found drawable: its sizes, its moves resolved to numbers, and where each named size is used."""

    description: dict[str, Any]  # as stated (a v1 description: as the v2 it reads as)
    sizes: dict[str, float]
    sheets: tuple[Sheet, ...]
    cuts: tuple[Cut, ...]
    used: tuple[dict[str, Any], ...] = field(default=())

    def stated(self) -> dict[str, Any]:
        return copy.deepcopy(self.description)


def _mm(value: float) -> str:
    return f"{value:.6g} mm"


def _keys(found: Any, what: str, required: tuple[str, ...], optional: tuple[str, ...] = ()) -> dict[str, Any]:
    if not isinstance(found, dict):
        raise RecipeRefused(f"{what} is not stated as its parts by name")
    unknown = sorted(str(key) for key in found if key not in required + optional)
    if unknown:
        raise RecipeRefused(f"{what} states {', '.join(unknown)}, which it does not have")
    missing = [key for key in required if key not in found]
    if missing:
        raise RecipeRefused(f"{what} does not state {', '.join(missing)}")
    return found


def _number(value: Any, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise RecipeRefused(f"{what} is not a number")
    return float(value)


def _kind_of(name: str) -> str | None:
    return next((kind for ending, kind in KINDS.items() if name.endswith(ending)), None)


class _Reader:
    """Reads the moves' numbers, each a number or a reference to the named sizes, and keeps where each size is used."""

    def __init__(self, sizes: dict[str, float]):
        self.sizes = sizes
        self.used: list[dict[str, Any]] = []

    def value(self, raw: Any, what: str, move: str, path: str, kind: str = "length") -> float:
        if not isinstance(raw, dict):
            return _number(raw, what)
        terms: dict[str, float] = {}
        plus = self._linear(raw, what, kind, terms, 1.0, 0)
        value = sum(times * self.sizes[name] for name, times in terms.items()) + plus
        if not math.isfinite(value):
            raise RecipeRefused(f"{what} is not a number")
        self.used.append({"move": move, "field": path, "terms": [{"size": n, "times": t} for n, t in terms.items()], "plus": plus})
        return value

    def _linear(self, raw: dict, what: str, kind: str, terms: dict[str, float], scale: float, depth: int) -> float:
        if depth >= MOST_DEPTH:
            raise RecipeRefused(f"{what} refers to sizes more than {MOST_DEPTH} deep")
        found = _keys(raw, f"{what}'s reference", ("size",), ("times", "plus"))
        name = found["size"]
        if not isinstance(name, str) or name not in self.sizes:
            raise RecipeRefused(f"{what} refers to a size the part does not name: {str(name)[:NAME_LONGEST]}")
        if _kind_of(name) != kind:
            raise RecipeRefused(f"{what} is {'a ' + kind if kind != 'angle' else 'an angle'}, and {name} is not")
        times = _number(found.get("times", 1), f"{what}'s times")
        terms[name] = terms.get(name, 0.0) + scale * times
        plus = found.get("plus", 0)
        if isinstance(plus, dict):
            return self._linear(plus, what, kind, terms, scale, depth + 1)
        return scale * _number(plus, f"{what}'s plus")

    def size(self, raw: Any, what: str, move: str, path: str) -> float:
        size = self.value(raw, what, move, path)
        if size < SMALLEST_MM:
            raise RecipeRefused(f"{what} is {_mm(size)}; the smallest size drawn is {_mm(SMALLEST_MM)}")
        if size > LARGEST_MM:
            raise RecipeRefused(f"{what} is {_mm(size)}; the largest size drawn is {_mm(LARGEST_MM)}")
        return size

    def place(self, raw: Any, what: str, move: str, path: str) -> float:
        place = self.value(raw, what, move, path)
        if abs(place) > LARGEST_MM:
            raise RecipeRefused(f"{what} is {_mm(place)}; nothing is drawn past {_mm(LARGEST_MM)} from the origin")
        return place

    def angle(self, raw: Any, what: str, move: str, path: str) -> float:
        angle = self.value(raw, what, move, path, "angle")
        if abs(angle) > MOST_DEGREES:
            raise RecipeRefused(f"{what} is {angle:g} degrees; an angle is stated within {MOST_DEGREES:g} degrees")
        return angle

    def count(self, raw: Any, what: str, move: str, path: str) -> int:
        count = self.value(raw, what, move, path, "count")
        if abs(count - round(count)) > 1e-9 or round(count) < 1:
            raise RecipeRefused(f"{what} is {count:g}; a count is a whole number, 1 or more")
        if round(count) > MOST_COPIES:
            raise RecipeRefused(f"{what} is {round(count)}; at most {MOST_COPIES} copies are drawn")
        return int(round(count))

    def pair(self, raw: Any, what: str, move: str, path: str, sized: bool = False) -> tuple[float, float]:
        if not isinstance(raw, list) or len(raw) != 2:
            raise RecipeRefused(f"{what} is not stated as two distances, [x, y]")
        read = self.size if sized else self.place
        return read(raw[0], f"{what}'s x", move, f"{path}.0"), read(raw[1], f"{what}'s y", move, f"{path}.1")

    def points(self, raw: Any, what: str, move: str, path: str) -> tuple[tuple[float, float], ...]:
        if not isinstance(raw, list) or not 3 <= len(raw) <= MOST_POINTS:
            raise RecipeRefused(f"{what} is not stated as a list of 3 to {MOST_POINTS} points [x, y]")
        return tuple(self.pair(point, f"{what}' point {n}", move, f"{path}.{n - 1}") for n, point in enumerate(raw, start=1))


def _sizes(found: Any) -> dict[str, float]:
    if not isinstance(found, dict):
        raise RecipeRefused("The part's sizes are not stated by name")
    if len(found) > MOST_SIZES:
        raise RecipeRefused(f"The part names {len(found)} sizes; at most {MOST_SIZES} are read")
    sizes: dict[str, float] = {}
    for name, raw in found.items():
        shown = str(name)[:NAME_LONGEST]
        if not isinstance(name, str) or len(name) > NAME_LONGEST or not NAME.fullmatch(name):
            raise RecipeRefused(f"The size name {shown} is not lower-case letters, digits and underscores")
        kind = _kind_of(name)
        if kind is None:
            raise RecipeRefused(f"The size {name} does not end in _mm, _count or _degrees, so its kind is not known")
        value = _number(raw, f"The size {name}")
        if kind == "length" and abs(value) > LARGEST_MM:
            raise RecipeRefused(f"The size {name} is {_mm(value)}; nothing is drawn past {_mm(LARGEST_MM)}")
        if kind == "count" and (value != round(value) or not 1 <= value <= MOST_COPIES):
            raise RecipeRefused(f"The size {name} is {value:g}; a count is a whole number from 1 to {MOST_COPIES}")
        if kind == "angle" and abs(value) > MOST_DEGREES:
            raise RecipeRefused(f"The size {name} is {value:g} degrees; an angle is stated within {MOST_DEGREES:g} degrees")
        sizes[name] = float(value)
    return sizes


def _shoelace(points: tuple[tuple[float, float], ...] | np.ndarray) -> float:
    xy = np.asarray(points, dtype=float)
    return 0.5 * float(np.sum(xy[:, 0] * np.roll(xy[:, 1], -1) - np.roll(xy[:, 0], -1) * xy[:, 1]))


def _segments_cross(p: np.ndarray, q: np.ndarray, r: np.ndarray, s: np.ndarray) -> bool:
    """Whether segments pq and rs share a point (touching counts)."""
    def side(a, b, c) -> float:
        return float((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]))

    def within(a, b, c) -> bool:
        return min(a[0], b[0]) - 1e-12 <= c[0] <= max(a[0], b[0]) + 1e-12 and min(a[1], b[1]) - 1e-12 <= c[1] <= max(a[1], b[1]) + 1e-12

    d1, d2, d3, d4 = side(r, s, p), side(r, s, q), side(p, q, r), side(p, q, s)
    if ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) and 0 not in (d1, d2, d3, d4):
        return True
    return (d1 == 0 and within(r, s, p)) or (d2 == 0 and within(r, s, q)) or (d3 == 0 and within(p, q, r)) or (d4 == 0 and within(p, q, s))


def _simple(points: tuple[tuple[float, float], ...], what: str) -> None:
    """A polygon's corners apart from each other, its sides crossing nowhere but where they meet, its area more than nothing."""
    xy = np.asarray(points, dtype=float)
    n = len(xy)
    for i in range(n):
        if float(np.linalg.norm(xy[i] - xy[(i + 1) % n])) < SMALLEST_MM:
            raise RecipeRefused(f"{what}: corners {i + 1} and {(i + 1) % n + 1} are one point")
    for i in range(n):
        for j in range(i + 1, n):
            if j == i + 1 or (i == 0 and j == n - 1):
                continue
            if _segments_cross(xy[i], xy[(i + 1) % n], xy[j], xy[(j + 1) % n]):
                raise RecipeRefused(f"{what}: its sides {i + 1} and {j + 1} cross, so it is not one outline")
    if abs(_shoelace(xy)) < SMALLEST_MM**2:
        raise RecipeRefused(f"{what} encloses no area")


def _airfoil(found: dict, what: str, reader: _Reader, move: str) -> Outline:
    from anisotropy_engine.wing.airfoil import Airfoil

    chord = reader.size(found["chord_mm"], f"{what}'s chord", move, "outline.chord_mm")
    if ("naca" in found) == ("points" in found):
        raise RecipeRefused(f"{what} states its NACA digits or its points, one of the two")
    if "naca" in found:
        digits = found["naca"]
        if not isinstance(digits, str) or not re.fullmatch(r"\d{4}", digits):
            raise RecipeRefused(f"{what}'s NACA airfoil is not four digits")
        try:
            foil = Airfoil(name=f"NACA {digits}", naca=digits)
        except ValueError as exc:
            raise RecipeRefused(f"{what}: NACA {digits} is not a four-digit airfoil with a thickness") from exc
        x = (1 - np.cos(np.linspace(0.0, math.pi, AIRFOIL_POINTS))) / 2
        heights = [foil.surface_heights(float(v)) for v in x]
        upper = tuple((float(v), h[0]) for v, h in zip(x, heights))
        lower = tuple((float(v), h[1]) for v, h in zip(x, heights))
        return Outline("airfoil", chord_mm=chord, naca=digits, upper=upper, lower=lower)
    points = _keys(found["points"], f"{what}'s points", ("upper", "lower"))
    surfaces = []
    for label in ("upper", "lower"):
        listed = points[label]
        if not isinstance(listed, list) or not 2 <= len(listed) <= MOST_POINTS:
            raise RecipeRefused(f"{what}'s {label} surface is not stated as 2 to {MOST_POINTS} points [x, z]")
        surface = []
        for n, point in enumerate(listed, start=1):
            if not isinstance(point, list) or len(point) != 2:
                raise RecipeRefused(f"{what}'s {label} point {n} is not stated as [x, z], fractions of the chord")
            surface.append((_number(point[0], f"{what}'s {label} point {n}"), _number(point[1], f"{what}'s {label} point {n}")))
        surfaces.append(tuple(surface))
    upper, lower = surfaces
    try:
        Airfoil(name="stated", upper=upper, lower=lower)
    except ValueError as exc:
        raise RecipeRefused(f"{what}: {str(exc).splitlines()[-1][:160]}") from exc
    if upper[0] != lower[0] or upper[0][0] != 0:
        raise RecipeRefused(f"{what}: the upper and lower surfaces start from one nose point at x = 0")
    if upper[-1][0] != 1 or lower[-1][0] != 1:
        raise RecipeRefused(f"{what}: each surface runs to the trailing edge at x = 1")
    for x in sorted({p[0] for p in upper[1:]} | {p[0] for p in lower[1:]}):
        top = float(np.interp(x, [p[0] for p in upper], [p[1] for p in upper]))
        bottom = float(np.interp(x, [p[0] for p in lower], [p[1] for p in lower]))
        if top < bottom or (x < 1 and (top - bottom) * chord < SMALLEST_MM):
            raise RecipeRefused(f"{what}: the upper surface is not above the lower one at {x:g} of the chord")
    return Outline("airfoil", chord_mm=chord, upper=upper, lower=lower)


def _outline(raw: Any, reader: _Reader, move: str) -> Outline:
    what = f"The outline of {move}"
    if not isinstance(raw, dict) or raw.get("is") not in ("rectangle", "circle", "polygon", "airfoil"):
        raise RecipeRefused(f"{what} is not a rectangle, a circle, a polygon or an airfoil")
    if raw["is"] == "circle":
        found = _keys(raw, what, ("is", "diameter_mm"))
        diameter = reader.size(found["diameter_mm"], f"{what}'s diameter", move, "outline.diameter_mm")
        r = diameter / 2
        return Outline("circle", points=((r, 0.0), (0.0, r), (-r, 0.0), (0.0, -r)), width_mm=diameter)
    if raw["is"] == "rectangle":
        found = _keys(raw, what, ("is", "length_mm", "width_mm"))
        length = reader.size(found["length_mm"], f"{what}'s length", move, "outline.length_mm")
        width = reader.size(found["width_mm"], f"{what}'s width", move, "outline.width_mm")
        return Outline("rectangle", points=((0.0, 0.0), (width, 0.0), (width, length), (0.0, length)), length_mm=length, width_mm=width)
    if raw["is"] == "polygon":
        found = _keys(raw, what, ("is", "points_mm"))
        points = reader.points(found["points_mm"], what, move, "outline.points_mm")
        _simple(points, what)
        return Outline("polygon", points=points)
    return _airfoil(_keys(raw, what, ("is", "chord_mm"), ("naca", "points")), what, reader, move)


def _shape(raw: Any, reader: _Reader, move: str) -> Shape:
    what = f"The cutout {move}"
    if not isinstance(raw, dict) or raw.get("is") not in ("round", "slot", "rectangle", "polygon"):
        raise RecipeRefused(f"{what} is not round, a slot, a rectangle or a polygon")
    kind = raw["is"]
    if kind == "round":
        found = _keys(raw, what, ("is", "diameter_mm"))
        return Shape("round", diameter_mm=reader.size(found["diameter_mm"], f"{what}'s diameter", move, "shape.diameter_mm"))
    if kind == "slot":
        found = _keys(raw, what, ("is", "length_mm", "width_mm", "angle_degrees"))
        length = reader.size(found["length_mm"], f"{what}'s length", move, "shape.length_mm")
        width = reader.size(found["width_mm"], f"{what}'s width", move, "shape.width_mm")
        if length - width < SMALLEST_MM:
            raise RecipeRefused(f"{what} is {_mm(length)} long and {_mm(width)} wide: a slot is longer than it is wide (as long is round)")
        return Shape("slot", length_mm=length, width_mm=width,
                     angle_degrees=reader.angle(found["angle_degrees"], f"{what}'s angle", move, "shape.angle_degrees"))
    if kind == "rectangle":
        found = _keys(raw, what, ("is", "width_mm", "height_mm"))
        return Shape("rectangle", width_mm=reader.size(found["width_mm"], f"{what}'s width", move, "shape.width_mm"),
                      height_mm=reader.size(found["height_mm"], f"{what}'s height", move, "shape.height_mm"))
    found = _keys(raw, what, ("is", "points_mm"))
    points = reader.points(found["points_mm"], what, move, "shape.points_mm")
    _simple(points, what)
    return Shape("polygon", points=points)


def _from_v1(description: dict) -> dict:
    """A v1 description as the v2 it reads as: the panel a rectangle sheet, each hole a round cutout of its own."""
    from .drawn_part import read_drawn_part

    try:
        part = read_drawn_part(description)
    except RecipeRefused:
        raise
    except DrawnPartRefused as exc:
        raise RecipeRefused(str(exc)) from exc
    moves: list[dict[str, Any]] = [{"id": "panel", "move": "sheet",
                                    "outline": {"is": "rectangle", "length_mm": part.length_mm, "width_mm": part.width_mm}}]
    moves += [{"id": f"hole-{n}", "move": "cutout", "in": "panel", "shape": {"is": "round", "diameter_mm": hole.diameter_mm},
               "at_mm": [hole.x_mm, hole.y_mm]} for n, hole in enumerate(part.holes, start=1)]
    return {"schema": SCHEMA, "sizes": {}, "moves": moves}


def read_recipe(description: Any) -> Recipe:
    """The description read strictly into a part that can be built; `RecipeRefused` says the first thing that stops it."""
    if isinstance(description, dict) and description.get("schema") == V1_SCHEMA:
        description = _from_v1(description)
    part = _keys(description, "The part", ("schema", "moves"), ("sizes",))
    if part["schema"] != SCHEMA:
        raise RecipeRefused(f"The part is not stated as {SCHEMA} or {V1_SCHEMA}")
    sizes = _sizes(part.get("sizes", {}))
    moves = part["moves"]
    if not isinstance(moves, list) or not moves:
        raise RecipeRefused("The part's moves are not stated as a list")
    if len(moves) > MOST_MOVES:
        raise RecipeRefused(f"The part states {len(moves)} moves; at most {MOST_MOVES} are drawn")
    reader = _Reader(sizes)
    seen: set[str] = set()
    sheets: list[Sheet] = []
    cuts: list[Cut] = []
    for n, move in enumerate(moves, start=1):
        if not isinstance(move, dict):
            raise RecipeRefused(f"Move {n} is not stated as its parts by name")
        ident = move.get("id")
        if not isinstance(ident, str) or len(ident) > NAME_LONGEST or not IDENT.fullmatch(ident):
            raise RecipeRefused(f"Move {n}'s id is not lower-case letters, digits and hyphens, starting with a letter")
        if ident in seen:
            raise RecipeRefused(f"Two moves are called {ident}")
        seen.add(ident)
        kind = move.get("move")
        if kind == "sheet":
            found = _keys(move, f"The sheet {ident}", ("id", "move", "outline"))
            sheets.append(Sheet(ident, _outline(found["outline"], reader, ident)))
        elif kind == "cutout":
            found = _keys(move, f"The cutout {ident}", ("id", "move", "in", "shape", "at_mm"), ("repeat",))
            if found["in"] not in {sheet.id for sheet in sheets}:
                raise RecipeRefused(f"The cutout {ident} is in {str(found['in'])[:NAME_LONGEST]}, which is no sheet before it")
            shape = _shape(found["shape"], reader, ident)
            at = reader.pair(found["at_mm"], f"The cutout {ident}'s centre", ident, "at_mm")
            if "repeat" not in found:
                cuts.append(Cut(ident, ident, found["in"], shape, at))
            else:
                repeat = _keys(found["repeat"], f"The cutout {ident}'s repeat", ("count", "step_mm"))
                count = reader.count(repeat["count"], f"The cutout {ident}'s count", ident, "repeat.count")
                step = reader.pair(repeat["step_mm"], f"The cutout {ident}'s step", ident, "repeat.step_mm")
                if count > 1 and math.hypot(*step) < SMALLEST_MM:
                    raise RecipeRefused(f"The cutout {ident} repeats {count} times with no step, so its copies are one place")
                cuts += [Cut(ident, f"{ident}.{k}", found["in"], shape, (at[0] + (k - 1) * step[0], at[1] + (k - 1) * step[1]))
                         for k in range(1, count + 1)]
        elif kind in ("flange", "profile", "tube"):
            raise RecipeRefused(f"The {kind} {ident} cannot be drawn by this version yet: it draws sheets and cutouts")
        else:
            raise RecipeRefused(f"Move {ident} is not a sheet, a cutout, a flange, a profile or a tube")
        if len(cuts) > MOST_CUTOUTS:
            raise RecipeRefused(f"The part states more than {MOST_CUTOUTS} cutouts; at most {MOST_CUTOUTS} are drawn")
    if not sheets:
        raise RecipeRefused("The part states no wall: a sheet is its first move")
    unused = sorted(set(sizes) - {term["size"] for use in reader.used for term in use["terms"]})
    if unused:
        raise RecipeRefused(f"The part names {', '.join(unused)}, which no move uses")
    return Recipe({**copy.deepcopy(dict(part)), "sizes": dict(part.get("sizes", {}))}, sizes, tuple(sheets), tuple(cuts), tuple(reader.used))


def with_sizes(recipe: Recipe, changes: dict[str, Any]) -> Recipe:
    """The same moves with some named sizes changed, read again in full: a size the part does not name is refused, and so is a change
    after which the part cannot be drawn (a hole that no longer fits), in the same words as any description."""
    if not isinstance(changes, dict):
        raise RecipeRefused("The sizes to change are not stated by name")
    described = recipe.stated()
    for name, value in changes.items():
        if name not in recipe.sizes:
            raise RecipeRefused(f"The part names no size {str(name)[:NAME_LONGEST]}")
        described["sizes"][name] = value
    return read_recipe(described)


def uses(recipe: Recipe) -> list[dict[str, Any]]:
    """Where each named size is used: the move, the field (a dotted path in the move, "at_mm.0"), and the field's value as the sum of
    each size times its factor plus a number."""
    return copy.deepcopy(list(recipe.used))


# --- the drawing ----------------------------------------------------------------------------------------------------------------


@dataclass
class Drawn:
    """A recipe drawn: the STEP file, the part map and drawing `part_map.read_part` reads from it, and what each move became."""

    path: Path
    part_map: dict[str, Any]
    drawing: dict[str, Any]
    features: dict[str, dict[str, Any]]


def _outline_surface(occ, outline: Outline) -> tuple[int, list[tuple[float, float]]]:
    """The outline as one plane surface at z = 0, and the points its curves must pass through."""
    if outline.is_ == "rectangle":
        return occ.addRectangle(0.0, 0.0, 0.0, outline.width_mm, outline.length_mm), list(outline.points)
    if outline.is_ == "circle":
        return occ.addDisk(0.0, 0.0, 0.0, outline.width_mm / 2, outline.width_mm / 2), list(outline.points)
    if outline.is_ == "polygon":
        tags = [occ.addPoint(x, y, 0.0) for x, y in outline.points]
        lines = [occ.addLine(tags[k], tags[(k + 1) % len(tags)]) for k in range(len(tags))]
        return occ.addPlaneSurface([occ.addCurveLoop(lines)]), list(outline.points)
    chord = outline.chord_mm
    upper = [(x * chord, z * chord) for x, z in outline.upper]
    lower = [(x * chord, z * chord) for x, z in outline.lower]
    nose = occ.addPoint(upper[0][0], upper[0][1], 0.0)

    def spline(points: list[tuple[float, float]], end: int | None, side: int) -> tuple[int, int]:
        tags = [nose] + [occ.addPoint(x, y, 0.0) for x, y in points[1:-1]]
        tags.append(end if end is not None else occ.addPoint(points[-1][0], points[-1][1], 0.0))
        if outline.naca is not None:  # the formula's nose is round: each surface leaves it square to the chord, as the wing's skins do
            tangents = [0.0] * (3 * len(tags))
            tangents[1] = float(side)
            tag = occ.addSpline(tags, tangents=tangents)
        else:
            tag = occ.addSpline(tags)
        occ.remove([(0, t) for t in tags[1:-1]])
        return tag, tags[-1]

    top, aft = spline(upper, None, +1)
    closed = upper[-1] == lower[-1]
    bottom, bottom_end = spline(lower, aft if closed else None, -1)
    curves = [top, bottom] + ([] if closed else [occ.addLine(bottom_end, aft)])
    return occ.addPlaneSurface([occ.addCurveLoop(curves)]), upper + lower


def _stadium(occ, shape: Shape, at: tuple[float, float]) -> int:
    angle = math.radians(shape.angle_degrees)
    d = np.array([math.cos(angle), math.sin(angle)])
    n = np.array([-d[1], d[0]])
    r = shape.width_mm / 2
    s = (shape.length_mm - shape.width_mm) / 2
    c = np.asarray(at, dtype=float)
    def point(v):
        return occ.addPoint(float(v[0]), float(v[1]), 0.0)
    ends = [c + s * d, c - s * d]
    p = [point(ends[0] + r * n), point(ends[0] + r * d), point(ends[0] - r * n), point(ends[1] - r * n), point(ends[1] - r * d),
         point(ends[1] + r * n)]
    centres = [point(ends[0]), point(ends[1])]
    curves = [occ.addCircleArc(p[0], centres[0], p[1]), occ.addCircleArc(p[1], centres[0], p[2]), occ.addLine(p[2], p[3]),
              occ.addCircleArc(p[3], centres[1], p[4]), occ.addCircleArc(p[4], centres[1], p[5]), occ.addLine(p[5], p[0])]
    surface = occ.addPlaneSurface([occ.addCurveLoop(curves)])
    occ.remove([(0, t) for t in centres])
    return surface


def _cut_surface(occ, cut: Cut) -> int:
    shape, (x, y) = cut.shape, cut.at
    if shape.is_ == "round":
        return occ.addDisk(x, y, 0.0, shape.diameter_mm / 2, shape.diameter_mm / 2)
    if shape.is_ == "rectangle":
        return occ.addRectangle(x - shape.width_mm / 2, y - shape.height_mm / 2, 0.0, shape.width_mm, shape.height_mm)
    if shape.is_ == "slot":
        return _stadium(occ, shape, cut.at)
    tags = [occ.addPoint(x + u, y + v, 0.0) for u, v in shape.points]
    lines = [occ.addLine(tags[k], tags[(k + 1) % len(tags)]) for k in range(len(tags))]
    return occ.addPlaneSurface([occ.addCurveLoop(lines)])


def _on_boundary(cut: Cut, point: np.ndarray) -> float:
    """How far a point of the sheet's plane lies from a cutout's boundary, by the cutout's own arithmetic."""
    shape = cut.shape
    p = np.asarray(point[:2], dtype=float) - np.asarray(cut.at, dtype=float)
    if shape.is_ == "round":
        return abs(float(np.linalg.norm(p)) - shape.diameter_mm / 2)
    if shape.is_ == "slot":
        angle = math.radians(shape.angle_degrees)
        d = np.array([math.cos(angle), math.sin(angle)])
        s = (shape.length_mm - shape.width_mm) / 2
        t = float(np.clip(p @ d, -s, s))
        return abs(float(np.linalg.norm(p - t * d)) - shape.width_mm / 2)
    if shape.is_ == "rectangle":
        w, h = shape.width_mm / 2, shape.height_mm / 2
        corners = [(-w, -h), (w, -h), (w, h), (-w, h)]
    else:
        corners = list(shape.points)
    return min(_segment_distance(p, np.asarray(corners[k]), np.asarray(corners[(k + 1) % len(corners)])) for k in range(len(corners)))


def _segment_distance(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> float:
    ab = b - a
    t = float(np.clip((p - a) @ ab / max(float(ab @ ab), 1e-300), 0.0, 1.0))
    return float(np.linalg.norm(p - (a + t * ab)))


def _boundary(gmsh, dim: int, tag: int) -> list[int]:
    return [abs(c) for _, c in gmsh.model.getBoundary([(dim, tag)], combined=False, oriented=False)]


def _distance(occ, one: tuple[int, int], two: tuple[int, int]) -> float:
    found = occ.getDistance(one[0], one[1], two[0], two[1])[0]
    if found < 0:
        raise ShapeError("The part cannot be drawn from these sizes: the geometry kernel could not measure it")
    return found


@dataclass
class _Built:
    """What the check build found of one sheet: its surface's area and centre, the edges and holes the reader will find on it, which
    of its curves come from which notch, and which of its holes is which cutout."""

    sheet: Sheet
    area: float
    centre: np.ndarray
    edges: list[dict]
    holes: list[dict]
    notch_of_edge: dict[str, str]  # edge id (as the check reads it) -> cut feature
    cut_of_hole: dict[str, Cut]  # hole id (as the check reads it) -> cut
    notches: list[Cut]


def _measure(gmsh, recipe: Recipe) -> list[_Built]:
    """The check build (see the module): every outline and cutout measured, each cutout placed, each wall cut and measured."""
    from .part_map import _sheet_edges

    occ = gmsh.model.occ
    built: list[_Built] = []
    outlines: dict[str, int] = {}
    for sheet in recipe.sheets:
        what = f"The sheet {sheet.id}"
        tag, through = _outline_surface(occ, sheet.outline)
        occ.synchronize()
        if len(gmsh.model.getEntities(2)) != len(outlines) + 1:
            raise ShapeError(f"{what} was not built as one surface")
        area = occ.getMass(2, tag)
        if sheet.outline.is_ != "airfoil":
            expected = abs(_shoelace(sheet.outline.points)) if sheet.outline.is_ != "circle" else math.pi * sheet.outline.width_mm**2 / 4
            if abs(area - expected) > AREA_SHARE * expected:
                raise ShapeError(f"{what} was not built with its outline's area")
        for x, y in through:
            point = occ.addPoint(x, y, 0.0)
            reach = min(_distance(occ, (0, point), (1, curve)) for curve in _boundary(gmsh, 2, tag))
            occ.remove([(0, point)])
            if reach > THROUGH_MM:
                raise ShapeError(f"{what}'s outline was not built through every point it states")
        for other, other_tag in outlines.items():
            if _distance(occ, (2, tag), (2, other_tag)) < SMALLEST_MM:
                raise RecipeRefused(f"The sheets {other} and {sheet.id} meet; sheets are drawn apart (one outline makes one sheet)")
        outlines[sheet.id] = tag
    occ.synchronize()
    tools: dict[str, int] = {}
    for cut in recipe.cuts:
        tool = _cut_surface(occ, cut)
        tools[cut.feature] = tool
        if abs(occ.getMass(2, tool) - cut.shape.area_mm2) > AREA_SHARE * cut.shape.area_mm2:
            raise ShapeError(f"The cutout {cut.feature} was not built with its shape's area")
    occ.synchronize()
    boxes = {feature: np.asarray(occ.getBoundingBox(2, tag)) for feature, tag in tools.items()}
    for i, one in enumerate(recipe.cuts):
        for two in recipe.cuts[i + 1:]:
            if one.sheet != two.sheet:
                continue
            a, b = boxes[one.feature], boxes[two.feature]
            if np.any(a[:3] > b[3:] + SMALLEST_MM) or np.any(b[:3] > a[3:] + SMALLEST_MM):
                continue
            if _distance(occ, (2, tools[one.feature]), (2, tools[two.feature])) < SMALLEST_MM:
                raise RecipeRefused(f"The cutouts {one.feature} and {two.feature} meet: cutouts are drawn apart from each other")
    for sheet in recipe.sheets:
        outline = outlines[sheet.id]
        outline_area = occ.getMass(2, outline)
        outline_curves = _boundary(gmsh, 2, outline)
        holes, notches, removed = [], [], 0.0
        for cut in (c for c in recipe.cuts if c.sheet == sheet.id):
            tool = tools[cut.feature]
            # On copies: where the result is a copy itself (a cutout wholly inside), the kernel lists it only in the map of pieces.
            _, pieces = occ.intersect(occ.copy([(2, outline)]), occ.copy([(2, tool)]))
            made = sorted({piece for found in pieces for piece in found if piece[0] == 2})
            inside = sum(occ.getMass(2, t) for _, t in made)
            occ.remove(made, recursive=True)
            occ.synchronize()
            clear = min(_distance(occ, (1, a), (1, b)) for a in outline_curves for b in _boundary(gmsh, 2, tool))
            full = cut.shape.area_mm2
            where = f"The cutout {cut.feature}, centred at [{cut.at[0]:.6g}, {cut.at[1]:.6g}] mm"
            if inside <= AREA_SHARE * full:
                raise RecipeRefused(f"{where}, lies outside the sheet {sheet.id}, so it cuts nothing")
            if inside >= full * (1 - 1e-7):
                if clear < SMALLEST_MM:
                    raise RecipeRefused(f"{where}, touches the edge of the sheet {sheet.id}: a cutout lies clear of the edges (a hole) or "
                                        "crosses them (a notch)")
                holes.append(cut)
                removed += full
            else:
                if inside >= outline_area * (1 - 1e-7):
                    raise RecipeRefused(f"{where}, takes the whole sheet {sheet.id} away")
                notches.append(cut)
                removed += inside
        cut_out = [(2, outline)]
        if holes or notches:
            cut_out, _ = occ.cut([(2, outline)], [(2, tools[c.feature]) for c in holes + notches], removeObject=True, removeTool=True)
        occ.synchronize()
        surfaces = [t for d, t in cut_out if d == 2]
        if len(surfaces) != 1:
            crossing = ", ".join(n.feature for n in notches)
            raise RecipeRefused(f"The cutouts crossing the outline of the sheet {sheet.id} ({crossing}) cut it into {len(surfaces)} pieces; "
                                "a sheet is drawn as one piece")
        tag = surfaces[0]
        area = occ.getMass(2, tag)
        if abs(area - (outline_area - removed)) > AREA_SHARE * outline_area:
            raise ShapeError(f"The sheet {sheet.id} was not built with the area of its outline less its cutouts")
        edges, read_holes = _sheet_edges(gmsh, _Tag(tag))
        notch_of_edge = {}
        for edge, _ in edges:
            middle = _middle(gmsh, edge["curves"][0])
            for notch in notches:
                if _on_boundary(notch, middle) <= READ_MM:
                    notch_of_edge[edge["id"]] = notch.feature
        cut_of_hole = {}
        for hole in read_holes:
            middle = _middle(gmsh, hole["curves"][0])
            owners = [c for c in holes if _on_boundary(c, middle) <= READ_MM]
            if len(owners) != 1:
                raise ShapeError(f"A hole of the sheet {sheet.id} is not one of its cutouts")
            cut_of_hole[hole["id"]] = owners[0]
        if len(read_holes) != len(holes) or len(set(c.feature for c in cut_of_hole.values())) != len(holes):
            raise ShapeError(f"The sheet {sheet.id} was not built with a hole for each cutout inside it")
        if any(not any(f == n.feature for f in notch_of_edge.values()) for n in notches):
            raise ShapeError(f"A notch of the sheet {sheet.id} changed no edge of it")
        built.append(_Built(sheet, area, np.asarray(occ.getCenterOfMass(2, tag), dtype=float), [e for e, _ in edges], read_holes,
                            notch_of_edge, cut_of_hole, notches))
    return built


@dataclass
class _Tag:
    tag: int


def _middle(gmsh, curve: int) -> np.ndarray:
    low, high = gmsh.model.getParametrizationBounds(1, curve)
    return np.asarray(gmsh.model.getValue(1, curve, [(low[0] + high[0]) / 2]), dtype=float)


def _build(gmsh, recipe: Recipe) -> None:
    """The shape alone, in the order v1 builds its panel: each outline, its cutouts, the outline cut by them."""
    occ = gmsh.model.occ
    for sheet in recipe.sheets:
        outline, _ = _outline_surface(occ, sheet.outline)
        tools = [(2, _cut_surface(occ, cut)) for cut in recipe.cuts if cut.sheet == sheet.id]
        if tools:
            occ.cut([(2, outline)], tools)
    occ.synchronize()


def _close(a: Any, b: Any, tolerance: float) -> bool:
    return float(np.max(np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)))) <= tolerance


def _read_back(mapped: dict, built: list[_Built]) -> dict[str, dict[str, Any]]:
    """The map read from the file checked against what was built; the features. `ShapeError` says the first thing that differs."""
    walls = mapped["walls"]
    if len(walls) != len(built) or len(mapped["bodies"]) != len(built):
        raise ShapeError(f"The file was read as {len(walls)} walls in {len(mapped['bodies'])} bodies, and {len(built)} sheets were drawn")
    if mapped["wall_joins"] or mapped["body_joins"]:
        raise ShapeError("The file was read with walls joined, and the sheets were drawn apart")
    features: dict[str, dict[str, Any]] = {}
    taken: set[str] = set()
    for one in built:
        found = [w for w in walls if w["id"] not in taken and _close(w["centre_mm"], [*one.centre[:2], 0.0], READ_MM)]
        if len(found) != 1:
            raise ShapeError(f"The sheet {one.sheet.id} was not read back from the file where it was drawn")
        wall = found[0]
        taken.add(wall["id"])
        what = f"The sheet {one.sheet.id} read back"
        if wall["drawn_as"] != "mid-surface" or (wall["shape"] or {}).get("is") != "flat":
            raise ShapeError(f"{what} is not a flat surface")
        if abs(wall["area_mm2"] - one.area) > READ_MM * max(1.0, math.sqrt(one.area)) * 4:
            raise ShapeError(f"{what} does not have the area drawn")
        if len(wall["edges"]) != len(one.edges) or len(wall["holes"]) != len(one.holes):
            raise ShapeError(f"{what} has {len(wall['edges'])} edges and {len(wall['holes'])} holes, and was drawn with "
                             f"{len(one.edges)} and {len(one.holes)}")
        edge_of: dict[str, str] = {}
        for edge in one.edges:
            same = [e for e in wall["edges"] if _close(e["centre_mm"], edge["centre_mm"], READ_MM)
                    and abs(e["length_mm"] - edge["length_mm"]) <= READ_MM]
            if len(same) != 1:
                raise ShapeError(f"{what}: an edge {edge['length_mm']:.6g} mm long was not read where it was drawn")
            edge_of[edge["id"]] = same[0]["id"]
        hole_of: dict[str, dict] = {}
        for hole in one.holes:
            same = [h for h in wall["holes"] if h["is"] == hole["is"] and _close(h["centre_mm"], hole["centre_mm"], READ_MM)
                    and _close(h.get("diameter_mm", h.get("size_mm")), hole.get("diameter_mm", hole.get("size_mm")), READ_MM)]
            if len(same) != 1:
                raise ShapeError(f"{what}: the hole of {one.cut_of_hole[hole['id']].feature} was not read as it was drawn")
            hole_of[hole["id"]] = same[0]
        features[one.sheet.id] = {"is": "wall", "wall": wall["id"], "centre_mm": wall["centre_mm"]}
        for hole_id, cut in one.cut_of_hole.items():
            read = hole_of[hole_id]
            features[cut.feature] = {"is": "hole", "wall": wall["id"], "hole": read["id"], "centre_mm": read["centre_mm"]}
        for notch in one.notches:
            edges = sorted((edge_of[e] for e, f in one.notch_of_edge.items() if f == notch.feature), key=lambda e: int(e[1:]))
            features[notch.feature] = {"is": "notch", "wall": wall["id"], "edges": edges, "centre_mm": [*map(float, notch.at), 0.0]}
    if len(built) == 1 and mapped["kind"]["is"] != "plate":
        raise ShapeError(f"The sheet was read back as a {mapped['kind']['is']}, not a plate")
    return features


def draw_recipe(recipe: Recipe, step_path: Path | str) -> Drawn:
    """The part drawn as a STEP file in millimetres at `step_path`, read back by the part map's reader and checked against what was
    built (see the module). A description the kernel cannot build, or builds or reads as another shape, raises `ShapeError` (a
    `RecipeRefused` when it is the description's) and leaves no file."""
    from .part_map import read_part

    step_path = Path(step_path)
    if step_path.suffix.lower() not in (".step", ".stp"):
        raise ShapeError("A STEP file's name ends in .step or .stp")
    gmsh = _gmsh()
    owned = not gmsh.isInitialized()
    if owned:
        gmsh.initialize()
    written = False
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setNumber("General.Verbosity", 0)
        try:
            gmsh.model.add("recipe check")
            try:
                built = _measure(gmsh, recipe)
            finally:
                gmsh.model.remove()
            gmsh.model.add("drawn part")
            try:
                _build(gmsh, recipe)
                if len(gmsh.model.getEntities(2)) != len(recipe.sheets):
                    raise ShapeError("The part was not built as one surface for each sheet")
                with _quiet():  # OpenCASCADE's STEP writer prints its transfer statistics to the terminal
                    gmsh.write(str(step_path))
                written = True
            finally:
                gmsh.model.remove()
        except (ShapeError, RecipeRefused):
            raise
        except Exception as exc:  # the kernel's own failure (its message names its internals): a plain refusal, the cause chained
            raise ShapeError("The part cannot be drawn from these sizes: the geometry kernel could not build it") from exc
    except BaseException:
        if written:
            step_path.unlink(missing_ok=True)
        raise
    finally:
        if owned:
            gmsh.finalize()
    try:
        mapped, drawing = read_part(step_path)
        features = _read_back(mapped, built)
    except BaseException:
        step_path.unlink(missing_ok=True)
        raise
    return Drawn(step_path, mapped, drawing, features)


# --- two maps compared ----------------------------------------------------------------------------------------------------------


def _moved(motion: dict[str, Any] | None) -> tuple[np.ndarray, np.ndarray]:
    if motion is None:
        return np.eye(3), np.zeros(3)
    found = _keys(motion, "The motion", ("rotation", "shift_mm"))
    rotation = np.asarray(found["rotation"], dtype=float)
    shift = np.asarray(found["shift_mm"], dtype=float)
    if rotation.shape != (3, 3) or shift.shape != (3,) or not np.all(np.isfinite(rotation)) or not np.all(np.isfinite(shift)):
        raise RecipeRefused("The motion is not a 3 x 3 rotation and a shift [x, y, z] in mm")
    if not np.allclose(rotation @ rotation.T, np.eye(3), atol=1e-9):
        raise RecipeRefused("The motion's rotation is not a rotation (or a mirror): it stretches the part")
    return rotation, shift


def _perimeter(wall: dict) -> float:
    holes = sum(math.pi * h["diameter_mm"] if h["is"] == "round" else 2 * sum(h["size_mm"]) for h in wall.get("holes") or [])
    return sum(e["length_mm"] for e in wall.get("edges") or []) + holes


def same_part(map_a: dict[str, Any], map_b: dict[str, Any], tolerance_mm: float, motion: dict[str, Any] | None = None,
              angle_degrees: float = 0.5) -> tuple[bool, list[str]]:
    """Whether two part maps read the same part, to `tolerance_mm` in every place and size and `angle_degrees` in every angle: the same
    bodies, walls (each matched by its centre: its shape, area, size, plane, edges and holes, each hole matched by its centre), joins
    and kind. `motion` {"rotation": 3 x 3, "shift_mm": [x, y, z]} is applied to map_b's places and directions first (a file drawn
    elsewhere, turned or mirrored); without it they are compared where they lie. The answer's differences say each one in a sentence,
    with sizes in millimetres; none when the parts are the same."""
    tolerance = _number(tolerance_mm, "The tolerance")
    if tolerance <= 0:
        raise RecipeRefused("The tolerance is more than nothing")
    rotation, shift = _moved(motion)
    place = lambda p: rotation @ np.asarray(p, dtype=float) + shift  # noqa: E731
    differences: list[str] = []
    walls_a, walls_b = map_a.get("walls") or [], map_b.get("walls") or []
    if len(map_a.get("bodies") or []) != len(map_b.get("bodies") or []):
        differences.append(f"{len(map_a.get('bodies') or [])} bodies against {len(map_b.get('bodies') or [])}")
    if len(walls_a) != len(walls_b):
        differences.append(f"{len(walls_a)} walls against {len(walls_b)}")
    match: dict[str, str] = {}
    free = {w["id"]: w for w in walls_b}
    # Each wall is matched to the other part's wall nearest its centre, within half its own largest size, nearest pairs first; a match
    # whose centres differ by more than the tolerance is a difference, and so is a wall left with none.
    def apart(one: dict, two: dict) -> float:
        return float(np.linalg.norm(place(two["centre_mm"]) - np.asarray(one["centre_mm"], dtype=float)))

    pairs = sorted((apart(a, b), a["id"], b["id"]) for a in walls_a for b in walls_b if apart(a, b) <= max(a["size_mm"]) / 2)
    for _, one, two in pairs:
        if one not in match and two in free:
            match[one] = two
            free.pop(two)
    for wall in walls_a:
        if wall["id"] not in match:
            differences.append(f"{wall['id']} has no wall of the other part at its centre {_where(wall['centre_mm'])}")
            continue
        other = next(w for w in walls_b if w["id"] == match[wall["id"]])
        what = f"{wall['id']} (the other's {other['id']})"
        if apart(wall, other) > tolerance:
            differences.append(f"{what} has its centre {apart(wall, other):.6g} mm from the other's")
        if (wall.get("shape") or {}).get("is") != (other.get("shape") or {}).get("is"):
            differences.append(f"{what} is {(wall.get('shape') or {}).get('is')} against {(other.get('shape') or {}).get('is')}")
        allowed = tolerance * max(_perimeter(wall), _perimeter(other))
        if abs(wall["area_mm2"] - other["area_mm2"]) > allowed:
            differences.append(f"{what} has {wall['area_mm2']:.6g} mm2 against {other['area_mm2']:.6g} mm2")
        if not _close(sorted(wall["size_mm"]), sorted(other["size_mm"]), tolerance):
            differences.append(f"{what} is {_sizes_words(wall['size_mm'])} against {_sizes_words(other['size_mm'])}")
        if wall.get("normal") and other.get("normal"):
            turned = abs(float(np.dot(wall["normal"], rotation @ np.asarray(other["normal"], dtype=float))))
            if math.degrees(math.acos(min(1.0, turned))) > angle_degrees:
                differences.append(f"{what} does not lie in the same plane")
        if len(wall.get("edges") or []) != len(other.get("edges") or []):
            differences.append(f"{what} has {len(wall['edges'])} edges against {len(other['edges'])}")
        holes_b = list(other.get("holes") or [])
        for hole in wall.get("holes") or []:
            near_hole = sorted(holes_b, key=lambda h: float(np.linalg.norm(place(h["centre_mm"]) - np.asarray(hole["centre_mm"]))))
            if not near_hole or float(np.linalg.norm(place(near_hole[0]["centre_mm"]) - np.asarray(hole["centre_mm"]))) > tolerance:
                differences.append(f"{what}'s hole {hole['id']} at {_where(hole['centre_mm'])} has no hole of the other part there")
                continue
            found = near_hole[0]
            holes_b.remove(found)
            if found["is"] != hole["is"]:
                differences.append(f"{what}'s hole {hole['id']} is {hole['is']} against {found['is']}")
            elif hole["is"] == "round" and abs(hole["diameter_mm"] - found["diameter_mm"]) > tolerance:
                differences.append(f"{what}'s hole {hole['id']} is {_mm(hole['diameter_mm'])} across against {_mm(found['diameter_mm'])}")
            elif hole["is"] != "round" and not _close(sorted(hole["size_mm"]), sorted(found["size_mm"]), tolerance):
                differences.append(f"{what}'s hole {hole['id']} is {_sizes_words(hole['size_mm'])} against {_sizes_words(found['size_mm'])}")
        for hole in holes_b:
            differences.append(f"{what} has no hole at {_where(place(hole['centre_mm']))}, where the other has {hole['id']}")
    for wall in free.values():
        differences.append(f"the other part's {wall['id']} at {_where(place(wall['centre_mm']))} has no wall of this one there")
    joins_b = {(frozenset((j["wall"], j["with"])), j["is"]): j for j in map_b.get("wall_joins") or []}
    back = {b: a for a, b in match.items()}
    seen = set()
    for join in map_a.get("wall_joins") or []:
        if join["wall"] not in match or join["with"] not in match:
            continue
        key = (frozenset((match[join["wall"]], match[join["with"]])), join["is"])
        found = joins_b.get(key)
        seen.add(key)
        if found is None:
            differences.append(f"{join['wall']} and {join['with']} join ({join['is']}) and the other part's walls there do not")
        elif abs(found["angle_degrees"] - join["angle_degrees"]) > angle_degrees:
            differences.append(f"{join['wall']} and {join['with']} join at {join['angle_degrees']:g} degrees against "
                               f"{found['angle_degrees']:g}")
    for key, join in joins_b.items():
        if key not in seen and join["wall"] in back and join["with"] in back:
            differences.append(f"the other part's {join['wall']} and {join['with']} join ({join['is']}) and this part's walls there do not")
    kind_a, kind_b = (map_a.get("kind") or {}).get("is"), (map_b.get("kind") or {}).get("is")
    if kind_a != kind_b:
        differences.append(f"the part reads as a {kind_a} against a {kind_b}")
    return not differences, differences


def _where(point: Any) -> str:
    return "[" + ", ".join(f"{float(v):.6g}" for v in point) + "] mm"


def _sizes_words(sizes: Any) -> str:
    return " by ".join(f"{float(v):.6g}" for v in sizes) + " mm"
