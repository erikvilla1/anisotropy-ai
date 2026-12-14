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

- `sizes`: the part's named sizes. A name ends in `_mm` (a length or a place, in millimetres), `_count` (a whole number), `_degrees`
  (an angle) or `_percent` (a share of a length the part names, 0 to 100: an airfoil's camber and thickness, ADR-0226 amendment 14),
  and every named size is used by a move. Any number of a move may be a number or a reference to them,
  {"size": name, "times": k, "plus": p}, where `plus` is a number or another reference: its value is the size times k plus p. A
  reference is read only where its kind of size is (a count where a count is read). So one named size changed (`with_sizes`) changes
  every move that uses it, and `uses` lists where each is used, as sum of times x size plus a number.
- `moves`, built in order, each with its own `id` (lower-case letters, digits and hyphens):
  - `sheet`: one flat wall in the x-y plane at z = 0, its side A facing +z, drawn at its mid-surface (a surface: the layup gives its
    thickness, as `drawn_part`'s panel). Its `outline` is a `rectangle` {length_mm, width_mm}, x across the width from 0 and y along
    the length from 0, as v1's panel; a `circle` {diameter_mm} centred on the origin; a `polygon` {points_mm: [[x, y], ...]}, a simple one of 3 to `MOST_POINTS` corners; or an
    `airfoil` {chord_mm, naca: "dddd" | {camber_percent, camber_position_percent, thickness_percent} | points: {upper: [[x, z], ...],
    lower: [...]}}, a NACA four-digit airfoil by its digits or by the three numbers they stand for (amendment 14: its largest camber, a
    whole percent of the chord from 0 to 9; where it is largest, a whole tenth of the chord from the nose, 10 to 90 %, or 0 with no
    camber; its thickness, a whole percent from 1 to 99), the chord along x from 0 and the airfoil's
    thickness along +y, its points fractions of the chord from the leading edge, drawn as a spline through them for each surface
    (a NACA four-digit airfoil through `AIRFOIL_POINTS` points from its formula, closer at the nose, each laid off from the camber
    line square to it as the definition draws it, so a cambered one reaches a little ahead of its nose and past the end of its chord;
    one spline runs round its nose and is cut there), an open trailing edge closed by a straight line.
    A rectangle's corners may be rounded, all four to one `corner_radius_mm`, and a polygon's each to its own, `corner_radii_mm`
    [r, ...] one for each corner, 0 where it is sharp (ADR-0226 amendment 2): an arc of that radius tangent to both sides, so that a
    rounded corner turns in (an outside corner) or out (an inside corner) as its sides do. Each side keeps a straight part at least
    `SMALLEST_MM` long between its corners' arcs. A side keeps its name (`side.k`, from corner k); the arc of corner k is `corner.k`.
    A sheet may be laid `on` another (ADR-0213 amendment 4): {"sheet": a sheet before it, laid on no other, "side": "a" | "b",
    "gap_mm": a reference to the named sizes, "at_mm": [x, y]}: parallel to that sheet, its mid-surface `gap_mm` from that sheet's
    toward its side A (+z, "a") or away from it ("b"), its outline's origin at `at_mm`, over part of it at least (a doubler on a
    skin, an adherend on another). The gap between two mid-surfaces is half of each layup's thickness and the adhesive's, which the
    layup stage sets, so it is always a reference, never a number: the layup stage changes its sizes (`with_sizes`) and the part is
    drawn again. A laid sheet is a sheet like any other: cutouts go `in` it at the part's x-y, and flanges stand on it.
  - `cutout`: through the wall `in` (a sheet before it): a `round` {diameter_mm}, a `slot` {length_mm tip to tip, width_mm,
    angle_degrees from x toward y}, a `rectangle` {width_mm along x, height_mm along y} or a `polygon` {points_mm, offsets from the
    centre}, centred `at_mm` [x, y], a rectangle's or a polygon's corners rounded as an outline's are (`corner_radius_mm`,
    `corner_radii_mm`). One wholly inside its wall and clear of the wall's edges is a hole; one that crosses the outline
    is a notch, and changes the outline. `repeat` {count, step_mm: [dx, dy]} makes a row of the same cutout, each copy its own
    feature (`id.1`, `id.2`, ...). Cutouts lie apart from each other. A cutout in a sheet cut to an airfoil may state `from`
    (ADR-0213 amendment 5): `camber`, `upper` or `lower`; its y is then measured from that line of the airfoil (its camber line, its
    upper or its lower surface, `airfoil_line`) at its centre's x, each copy's at its own x, within the chord: a rib's holes on its
    camber line and a spar cap's notch on a surface stay there as the airfoil and its chord change. A cutout may be `in` a flange before it (ADR-0226 amendment
    6): then `at_mm` and the shape lie in the flange's own axes, u along the edge it stands on, from the end it runs from toward +z,
    else +y, else +x, and v up the flange from that edge (where the walls would meet drawn sharp), as x and y lie in a sheet. A
    cutout in a flange is a hole, wholly inside its flat, clear of its edges and its bends. A cutout may be `in` a wall of a profile
    before it (amendment 16), named by the profile's id and the wall's number (`section.2`): then `at_mm` and the shape lie in that
    wall's own axes, u along the part (the axis the profile is swept along, from where the sweep starts) and v across the wall (along
    its segment of the section, running toward +z, else +y, else +x, from the end it runs from). Such a cutout is a hole, wholly inside
    its wall, clear of its edges and at least `SMALLEST_MM` clear of every wall standing on it (a tee's stem keeps its whole edge).
  - `flange` (ADR-0213 amendment 1): a flat wall `height_mm` high standing `on` {"wall": a sheet or a flange before it,
    "edge_at_mm": [x, y, z]} the straight edge of that wall nearest the point, along the whole edge, turned `angle_degrees` (over 0,
    under 180; 90 stands square) from that wall's plane toward its side A (`side` "a") or away from it ("b"). Side A of a flat wall
    faces up (+z), else +y, else +x, as the reader names it; the angle is the one the reader gives the join. With
    `bend_radius_mm` (ADR-0226 amendment 5) it is joined by a round bend of that radius at the middle of the wall's thickness: the
    sizes stay those of the part drawn sharp (the walls' planes meet at the edge named), each flat taken back by R tan(angle/2)
    from that line, and the bend (`<flange>.bend`) joins them smoothly. With `length_mm` and `along_mm` (amendment 7) it stands
    along part of the edge, a tab: `length_mm` long, its middle `along_mm` along the edge from the end its cutouts' u runs from
    (below), running to an end of the edge or stopping at least `SMALLEST_MM` short of it. Bent, its sheet's flat is notched under
    it as deep as the bend takes back, where the walls would meet drawn sharp; beside it the sheet reaches that line (a relief of
    no width). A bend along part of a side stands on a sheet. A tab on a sheet may (amendment 12) stand `inset_mm` in from the
    edge named, where a CAD program stands it inside the sheet's edge (half the thickness, for a tab whose outside face is flush
    with that edge): the walls meet drawn sharp on the line that far in, and the sheet is notched under the tab to it (and on by
    the bend's set back); and it may have bend reliefs, `relief_width_mm` and `relief_depth_mm` together: beside each end of it
    short of the edge's end a notch that wide along the edge and that deep into the sheet from the line where the walls meet,
    deeper than its bend takes back; with `relief_shape` "obround" (amendment 13) the notch's end is round, a half circle as wide as
    it, its depth to the bottom of that round and the round starting where the bend ends or past it ("rectangle", the default, is
    square).
  - `profile` (amendment 1): an open polyline `section_mm` [[u, v], ...] swept straight from 0 to `length_mm` `along` x, y or z, one
    flat wall per segment (`id.1`, `id.2`, ...) joined where the section turns: an L, a C, a Z, a hat. The section may close round a
    cell (amendment 18), its last point its first, at least three segments and a corner where it closes: a box beam, a trapezoid, a
    ring of flat walls joined at each turn, the last wall to the first. Along x the section's [u, v]
    lies in (y, z), along y in (x, z), along z in (x, y) (`FRAMES`). With `branches_mm` (ADR-0226 amendment 15), [[[u, v], ...], ...],
    its section has more polylines, each swept the same way, its walls numbered on after the section's: each stands on a segment of
    one before it, or one before it stands on it, where an end of a segment lies inside another, at least `SMALLEST_MM` from its ends
    and leaving it at more than `TEE_DEGREES` (a tee: an I or T beam, a panel with blades, a wing box whose skins run past its spars).
    A polyline runs straight on only at a point where an end of one other polyline stands, leaving the line at more than
    `TEE_DEGREES` (amendment 17, a split: an I beam drawn for meshing, each flange two walls in one plane each side of the web), each
    piece joined to it at a corner. Two polylines may cross (amendment 20: a blade through a skin), each whole or running straight
    on where the other crosses it. Polylines meet nowhere else; only the section closes, a branch never (a box's inner web is a
    branch with both ends on it). The walls a tee joins are not cut where they meet, as a customer's surface model draws them. With
    `branches_along_mm` (amendment 21), one entry a branch, null or [from, to], a branch runs along part of the length only, from
    and to places along it from where the sweep starts (a stiffener running out short of its skin's ends); it stands only where the
    wall under it runs, and polylines drawn in pieces where it stands or passing through it run alike. Its walls' own axes still
    start where the part's sweep starts.
  - `tube` (amendment 1): a closed `section` swept the same way, centred on the axis: `round` {diameter_mm}, one curved wall, or
    `rectangle` {width_mm along u, height_mm along v}, four flat walls (`id.1` at -v/2 first, then round the section toward +u).
  Walls meet only where a move joins them (a flange's edge, a section's turn): walls that touch or cross anywhere else are refused.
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
walls, each wall's area, centre, edges and holes, each join where one was built, of its kind and angle, and none elsewhere, and the
part's kind where the description fixes it (`_expected_kind`). The walls are cut where they meet, so their meshes share nodes; the
kernel writes each surface of a surface model on its own, so each wall is a body of the file, as in the product's example C-channel. Only then is a drawing answered, with `features`: what each move became in the map.
"""

from __future__ import annotations

import copy
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import numpy as np

from .drawn_part import LARGEST_MM, SMALLEST_MM, DrawnPartRefused
from .drawn_part import SCHEMA as V1_SCHEMA
from .part_map import _loop_measure
from .wing_shape import ShapeError, _gmsh, _quiet

SCHEMA = "anisotropy.drawn-part.v2"
RELIEF_SHAPES = ("rectangle", "obround")  # a tab's bend reliefs' ends: square, or a half circle as wide as the relief (ADR-0226 am. 13)
MOST_MOVES = 64
MOST_SIZES = 64
MOST_POINTS = 200  # corners of a polygon, points of an airfoil's surface
MOST_COPIES = 64  # copies of one repeated cutout
MOST_BRANCHES = 16  # polylines of a profile's section besides its first (ADR-0226 amendment 15)
TEE_DEGREES = 1.0  # a branch leaves the segment it stands on at more than this (the reader's smooth limit, part_map.SMOOTH_DEGREES)
MOST_CUTOUTS = 256  # cutouts of a whole part, copies counted
MOST_DEPTH = 8  # references inside references
MOST_DEGREES = 360.0
AIRFOIL_POINTS = 61  # points of a NACA airfoil's surface, at the chord stations the wing's file draws it at
NAME_LONGEST = 64
NAME = re.compile(r"[a-z][a-z0-9_]*")
IDENT = re.compile(r"[a-z][a-z0-9-]*")
KINDS = {"_mm": "length", "_count": "count", "_degrees": "angle", "_percent": "percent"}
# an airfoil sheet's lines a cutout's centre may be placed from, across the chord (ADR-0213 amendment 5), and their names in words
LINES = {"camber": "camber line", "upper": "upper surface", "lower": "lower surface"}
AREA_SHARE = 1e-9  # a built area agrees with the description's arithmetic to this share of its wall's outline
# an airfoil's outline cut by a notch (ADR-0213 amendment 5): the map integrates a free curve along it in a fixed number of stretches
# (`part_map.FREE_SPANS`), so the outline whole and the same curve cut in pieces at a notch differ by that integration's own error,
# about 1e-7 of the area (a NACA 2412 rib of 450 mm cut by two notches: 8.5e-4 mm2 of 16 662 mm2); a cutout lost or cut twice is
# thousands of times more
CUT_CURVE_SHARE = 1e-6
READ_MM = 1e-5  # a place or a size read back from the file agrees with the one built to this: the map keeps 1e-6 mm
THROUGH_MM = 1e-6  # an airfoil's spline passes through each point it states within this
BEND_MM = 1e-3  # a solid's bend is a cylinder tangent to the mid-surfaces of the two flat walls it joins to this (`as_mid_surface`)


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
    radii: tuple[float, ...] = ()  # a rectangle's or a polygon's corners rounded (amendment 2): one radius a corner, 0 sharp; () none

    @property
    def rounded(self) -> bool:
        return any(r > 0 for r in self.radii)


@dataclass(frozen=True)
class Shape:
    is_: str  # round, slot, rectangle, polygon
    diameter_mm: float = 0.0
    length_mm: float = 0.0
    width_mm: float = 0.0
    height_mm: float = 0.0
    angle_degrees: float = 0.0
    points: tuple[tuple[float, float], ...] = ()  # polygon offsets
    radii: tuple[float, ...] = ()  # as an outline's

    @property
    def rounded(self) -> bool:
        return any(r > 0 for r in self.radii)

    @property
    def corners(self) -> tuple[tuple[float, float], ...]:
        """A rectangle's or a polygon's corners from its centre, in order."""
        if self.is_ == "rectangle":
            w, h = self.width_mm / 2, self.height_mm / 2
            return ((-w, -h), (w, -h), (w, h), (-w, h))
        return self.points

    @property
    def area_mm2(self) -> float:
        if self.is_ == "round":
            return math.pi * self.diameter_mm**2 / 4
        if self.is_ == "slot":
            return (self.length_mm - self.width_mm) * self.width_mm + math.pi * self.width_mm**2 / 4
        if self.rounded:
            return _round_area(self.corners, self.radii)
        if self.is_ == "rectangle":
            return self.width_mm * self.height_mm
        return abs(_shoelace(self.points))


@dataclass(frozen=True)
class Sheet:
    id: str
    outline: Outline
    on: str | None = None  # the sheet it is laid on (amendment 4), with its side, the gap's value and the reference it was read from
    side: str | None = None
    gap_mm: float = 0.0
    gap_from: dict[str, Any] | None = None
    at: tuple[float, float] = (0.0, 0.0)  # where its outline's origin lies in the part's x-y

    @property
    def z(self) -> float:
        """The plane of its mid-surface: z = 0, or the gap toward the side it is laid on."""
        return 0.0 if self.on is None else (self.gap_mm if self.side == "a" else -self.gap_mm)


@dataclass(frozen=True)
class Cut:
    """One cutout as drawn: a move, or one copy of a repeated move (`feature` id.1, id.2, ...)."""

    move: str
    feature: str
    sheet: str
    shape: Shape
    at: tuple[float, float]
    z: float = 0.0  # its sheet's plane
    own_axes: bool = False  # in a flange (ADR-0226 amendment 6) or a profile's wall (amendment 16): placed in that wall's own axes
    axes: tuple[tuple[float, ...], ...] | None = None  # that wall's, once it is built: its origin, u and v in the part's x, y, z


@dataclass(frozen=True)
class Flange:
    """A flat wall standing on the straight edge of a sheet or a flange nearest `edge_at`, turned `angle` degrees from that wall's
    plane toward its side A (`side` "a") or away from it ("b"), its edge sharp or bent to `bend_radius_mm`."""

    id: str
    on: str
    edge_at: tuple[float, float, float]
    height_mm: float
    angle_degrees: float
    side: str
    bend_radius_mm: float = 0.0  # its bend's radius at the mid-surface (ADR-0226 amendment 5); 0: a sharp edge
    # along part of its edge (amendment 7): its length along the edge and its middle's place along it, from the end its holes' u runs
    # from; None: along the whole edge
    length_mm: float | None = None
    along_mm: float | None = None
    # a tab's bend reliefs (amendment 12): a notch this wide along the edge beside each end of the tab that stops short of the edge's
    # end, this deep into its sheet from where the walls would meet drawn sharp; None: no relief beyond the bend's own notch
    relief_width_mm: float | None = None
    relief_depth_mm: float | None = None
    # a tab standing in from its sheet's edge (amendment 12): the walls meet drawn sharp on the line this far in from the edge named
    inset_mm: float | None = None
    relief_shape: str = "rectangle"  # its reliefs' ends: square ("rectangle") or a half circle ("obround", amendment 13)


@dataclass(frozen=True)
class Swept:
    """A section swept straight from 0 to `length_mm` along an axis: a profile (a polyline, open or closed, one wall per segment) or a tube
    (round, one curved wall; or a rectangle, four walls), its section's [u, v] laid on the axes `FRAMES` gives `along`."""

    id: str
    move: str  # profile, tube
    along: str
    length_mm: float
    section: tuple[tuple[float, float], ...] = ()  # the profile's polyline, or the rectangle tube's corners
    diameter_mm: float = 0.0  # a round tube's
    branches: tuple[tuple[tuple[float, float], ...], ...] = ()  # a profile's further polylines, each standing on one before it
    # where each branch runs along the length (ADR-0226 amendment 21): from and to, or None along the whole of it
    spans: tuple[tuple[float, float] | None, ...] = ()


@dataclass(frozen=True)
class Recipe:
    """A description read and found drawable: its sizes, its moves resolved to numbers, and where each named size is used."""

    description: dict[str, Any]  # as stated (a v1 description: as the v2 it reads as)
    sizes: dict[str, float]
    sheets: tuple[Sheet, ...]
    cuts: tuple[Cut, ...]
    used: tuple[dict[str, Any], ...] = field(default=())
    walls: tuple[Flange | Swept, ...] = ()  # the moves after the sheets that make walls, in their order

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

    def percent(self, raw: Any, what: str, move: str, path: str) -> float:
        share = self.value(raw, what, move, path, "percent")
        if not 0 <= share <= 100:
            raise RecipeRefused(f"{what} is {share:g} %; a share is stated from 0 to 100 %")
        return share

    def count(self, raw: Any, what: str, move: str, path: str) -> int:
        count = self.value(raw, what, move, path, "count")
        if abs(count - round(count)) > 1e-9 or round(count) < 1:
            raise RecipeRefused(f"{what} is {count:g}; a count is a whole number, 1 or more")
        if round(count) > MOST_COPIES:
            raise RecipeRefused(f"{what} is {round(count)}; at most {MOST_COPIES} copies are drawn")
        return int(round(count))

    def pair(self, raw: Any, what: str, move: str, path: str, sized: bool = False, axes: str = "xy") -> tuple[float, float]:
        if not isinstance(raw, list) or len(raw) != 2:
            raise RecipeRefused(f"{what} is not stated as two distances, [{axes[0]}, {axes[1]}]")
        read = self.size if sized else self.place
        return read(raw[0], f"{what}'s {axes[0]}", move, f"{path}.0"), read(raw[1], f"{what}'s {axes[1]}", move, f"{path}.1")

    def points(self, raw: Any, what: str, move: str, path: str, fewest: int = 3, axes: str = "xy") -> tuple[tuple[float, float], ...]:
        if not isinstance(raw, list) or not fewest <= len(raw) <= MOST_POINTS:
            raise RecipeRefused(f"{what} is not stated as a list of {fewest} to {MOST_POINTS} points [{axes[0]}, {axes[1]}]")
        return tuple(self.pair(point, f"{what}' point {n}", move, f"{path}.{n - 1}", axes=axes) for n, point in enumerate(raw, start=1))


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
            raise RecipeRefused(f"The size {name} does not end in _mm, _count, _degrees or _percent, so its kind is not known")
        value = _number(raw, f"The size {name}")
        if kind == "length" and abs(value) > LARGEST_MM:
            raise RecipeRefused(f"The size {name} is {_mm(value)}; nothing is drawn past {_mm(LARGEST_MM)}")
        if kind == "count" and (value != round(value) or not 1 <= value <= MOST_COPIES):
            raise RecipeRefused(f"The size {name} is {value:g}; a count is a whole number from 1 to {MOST_COPIES}")
        if kind == "angle" and abs(value) > MOST_DEGREES:
            raise RecipeRefused(f"The size {name} is {value:g} degrees; an angle is stated within {MOST_DEGREES:g} degrees")
        if kind == "percent" and not 0 <= value <= 100:
            raise RecipeRefused(f"The size {name} is {value:g} %; a share is stated from 0 to 100 %")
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


@dataclass(frozen=True)
class _Corner:
    """A corner of a polygon as drawn (amendment 2): sharp (`radius` 0, `a` and `b` the corner itself), or rounded by an arc of
    `radius` tangent to both its sides, from `a` on the side before it to `b` on the side after it, about `centre`, turning `turn`
    radians (counterclockwise positive): the way its sides turn."""

    at: np.ndarray
    a: np.ndarray
    b: np.ndarray
    radius: float = 0.0
    centre: np.ndarray | None = None
    turn: float = 0.0

    def on_arc(self, p: np.ndarray) -> float | None:
        """How far round the arc from `a` (radians) the point's direction from the centre lies, or None when it lies past the arc."""
        da, dp = self.a - self.centre, np.asarray(p, dtype=float) - self.centre
        phi = math.atan2(float(da[0] * dp[1] - da[1] * dp[0]), float(da @ dp)) * (1.0 if self.turn > 0 else -1.0)
        phi %= 2 * math.pi
        return phi if phi <= abs(self.turn) + 1e-12 else None

    def along(self, share: float) -> np.ndarray:
        """The point `share` of the way round the arc from `a`."""
        angle = self.turn * share
        d = self.a - self.centre
        return self.centre + np.array([d[0] * math.cos(angle) - d[1] * math.sin(angle), d[0] * math.sin(angle) + d[1] * math.cos(angle)])


def _rounded(points: tuple[tuple[float, float], ...], radii: tuple[float, ...], what: str | None = None) -> list[_Corner]:
    """A polygon's corners as drawn with their radii (amendment 2). With `what`, a rounding that cannot be drawn is refused: a rounded
    corner whose sides run straight on, two corners rounded more than the side between them is long (each side keeps a straight part
    at least `SMALLEST_MM` long), or arcs that cross the polygon's other sides."""
    xy = [np.asarray(p, dtype=float) for p in points]
    n = len(xy)
    corners: list[_Corner] = []
    for k in range(n):
        r = float(radii[k]) if radii else 0.0
        at = xy[k]
        if r <= 0:
            corners.append(_Corner(at, at, at))
            continue
        u = (at - xy[k - 1]) / float(np.linalg.norm(at - xy[k - 1]))
        v = (xy[(k + 1) % n] - at) / float(np.linalg.norm(xy[(k + 1) % n] - at))
        turn = math.atan2(float(u[0] * v[1] - u[1] * v[0]), float(u @ v))
        if what is not None and r * abs(turn) < SMALLEST_MM:
            raise RecipeRefused(f"{what}: corner {k + 1} is rounded to {_mm(r)}, and its sides turn too little there for an arc to be drawn")
        t = r * math.tan(abs(turn) / 2)
        a, b = at - t * u, at + t * v
        centre = a + math.copysign(r, turn) * np.array([-u[1], u[0]])
        corners.append(_Corner(at, a, b, r, centre, turn))
    if what is None:
        return corners
    for k in range(n):
        one, two = corners[k], corners[(k + 1) % n]
        side = float(np.linalg.norm(two.at - one.at))
        taken = float(np.linalg.norm(one.b - one.at) + np.linalg.norm(two.at - two.a))
        if taken > 0 and side - taken < SMALLEST_MM:
            raise RecipeRefused(f"{what}: corners {k + 1} and {(k + 1) % n + 1} are rounded more than side {k + 1} between them is long "
                                f"({_mm(side)}, of which their arcs take {_mm(taken)}): each side keeps a straight part")
    rim = [p for c in corners for p in ((c.at,) if c.radius <= 0 else (c.a, c.along(0.25), c.along(0.5), c.along(0.75), c.b))]
    m = len(rim)
    for i in range(m):
        for j in range(i + 2, m):
            if i == 0 and j == m - 1:
                continue
            if _segments_cross(rim[i], rim[(i + 1) % m], rim[j], rim[(j + 1) % m]):
                raise RecipeRefused(f"{what}: its rounded corners cross its other sides, so it is not one outline")
    return corners


def _round_area(points: tuple[tuple[float, float], ...], radii: tuple[float, ...]) -> float:
    """A polygon's area with its corners rounded: each arc takes r^2 (tan(a/2) - a/2) from an outside corner that turns by a, and adds
    it at an inside one."""
    signed = _shoelace(points)
    way = 1.0 if signed > 0 else -1.0
    change = sum(c.radius**2 * (math.tan(abs(c.turn) / 2) - abs(c.turn) / 2) * (1.0 if c.turn * way > 0 else -1.0)
                 for c in _rounded(points, radii) if c.radius > 0)
    return abs(signed) - change


def _round_through(corners: list[_Corner]) -> list[tuple[float, float]]:
    """The points a rounded polygon's curves pass through: each sharp corner; each arc's ends and middle."""
    through = []
    for c in corners:
        through += [tuple(c.at)] if c.radius <= 0 else [tuple(c.a), tuple(c.along(0.5)), tuple(c.b)]
    return [(float(x), float(y)) for x, y in through]


def _round_extent(corners: list[_Corner]) -> tuple[np.ndarray, np.ndarray]:
    """The box round a rounded polygon: its sharp corners, its arcs' ends, and each arc's point farthest along x or y where the arc
    reaches it."""
    found = [p for c in corners for p in ((c.at,) if c.radius <= 0 else (c.a, c.b))]
    for c in (c for c in corners if c.radius > 0):
        for way in ((1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0)):
            far = c.centre + c.radius * np.asarray(way)
            if c.on_arc(far) is not None:
                found.append(far)
    stacked = np.asarray(found, dtype=float)
    return stacked.min(axis=0), stacked.max(axis=0)


def _round_part(corners: list[_Corner], p: np.ndarray) -> tuple[str, float, float]:
    """Which part of a rounded polygon's boundary a point lies nearest: a side (`side.k`, how far along it from corner k, as
    `_nearest_side` says) or a corner's arc (`corner.k`, how far round it); and how far the point lies from it."""
    p = np.asarray(p, dtype=float)
    n = len(corners)
    best: tuple[float, str, float] | None = None
    for k in range(n):
        one, two = corners[k], corners[(k + 1) % n]
        gap = _segment_distance(p, one.b, two.a)
        if best is None or gap < best[0]:
            best = (gap, f"side.{k + 1}", float((p - one.at) @ (two.at - one.at)))
        if one.radius > 0:
            round_ = one.on_arc(p)
            gap = abs(float(np.linalg.norm(p - one.centre)) - one.radius) if round_ is not None else \
                min(float(np.linalg.norm(p - one.a)), float(np.linalg.norm(p - one.b)))
            if gap < best[0]:
                best = (gap, f"corner.{k + 1}", round_ if round_ is not None else 0.0)
    return best[1], best[2], best[0]


def _round_surface(occ, corners: list[_Corner], at: tuple[float, float] = (0.0, 0.0)) -> int:
    """A rounded polygon as one plane surface at z = 0, its corners moved by `at`: a line along each side's straight part, an arc
    round each rounded corner."""
    x, y = at
    def point(v: np.ndarray) -> int:
        return occ.addPoint(float(v[0]) + x, float(v[1]) + y, 0.0)
    ends = [(point(c.at),) * 2 if c.radius <= 0 else (point(c.a), point(c.b)) for c in corners]
    curves, centres = [], []
    for k, c in enumerate(corners):
        if c.radius > 0:
            centre = point(c.centre)
            centres.append(centre)
            curves.append(occ.addCircleArc(ends[k][0], centre, ends[k][1]))
        curves.append(occ.addLine(ends[k][1], ends[(k + 1) % len(corners)][0]))
    surface = occ.addPlaneSurface([occ.addCurveLoop(curves)])
    occ.remove([(0, t) for t in centres])
    return surface


def _radii(found: dict, key: str, count: int, what: str, reader: _Reader, move: str, path: str) -> tuple[float, ...]:
    """A rectangle's `corner_radius_mm` (all four corners) or a polygon's `corner_radii_mm` (one a corner, 0 sharp); () if none."""
    if key not in found:
        return ()
    if key == "corner_radius_mm":
        return (reader.size(found[key], f"{what}'s corner radius", move, f"{path}.{key}"),) * count
    listed = found[key]
    if not isinstance(listed, list) or len(listed) != count:
        raise RecipeRefused(f"{what}'s corner radii are not stated as a list of {count}, one for each corner (0 where it is sharp)")
    return tuple(0.0 if (not isinstance(r, (bool, dict)) and r == 0) else
                 reader.size(r, f"{what}'s corner {n} radius", move, f"{path}.{key}.{n - 1}") for n, r in enumerate(listed, start=1))


NACA_SHARES = ("camber_percent", "camber_position_percent", "thickness_percent")  # a NACA four-digit airfoil's numbers (amendment 14)


def naca_digits(camber: float, position: float, thickness: float, what: str) -> str:
    """The four digits of the NACA four-digit airfoil of this largest camber and thickness, in percent of its chord, its camber largest
    `position` percent of the chord from its nose; refused, saying why, where no four digits name it."""
    def whole(share: float) -> int | None:
        return round(share) if abs(share - round(share)) <= 1e-9 else None

    m, p, t = whole(camber), whole(position / 10), whole(thickness)
    if m is None or not 0 <= m <= 9:
        raise RecipeRefused(f"{what} has a camber of {camber:g} % of its chord; a NACA four-digit airfoil's is a whole percent from 0 "
                            "to 9")
    if p is None or not 0 <= p <= 9:
        raise RecipeRefused(f"{what} has its camber largest {position:g} % of its chord from its nose; a NACA four-digit airfoil's is "
                            "largest at a whole tenth of its chord, from 10 to 90 %")
    if t is None or not 1 <= t <= 99:
        raise RecipeRefused(f"{what} is {thickness:g} % of its chord thick; a NACA four-digit airfoil is a whole percent from 1 to 99 "
                            "thick")
    if (m == 0) != (p == 0):
        raise RecipeRefused(f"{what} has no camber, so its camber is largest nowhere: its place is 0 %, not {position:g} %" if m == 0 else
                            f"{what} has a camber of {m} % of its chord, so it is largest somewhere from 10 to 90 % of its chord from its "
                            "nose, not 0 %")
    return f"{m}{p}{t:02d}"


def _airfoil(found: dict, what: str, reader: _Reader, move: str) -> Outline:
    from anisotropy_engine.wing.airfoil import Airfoil

    chord = reader.size(found["chord_mm"], f"{what}'s chord", move, "outline.chord_mm")
    if ("naca" in found) == ("points" in found):
        raise RecipeRefused(f"{what} states its NACA digits or its points, one of the two")
    if "naca" in found:
        digits = found["naca"]
        if isinstance(digits, dict):  # the three numbers the digits stand for, each a number or a named size (amendment 14)
            shares = _keys(digits, f"{what}'s NACA airfoil", NACA_SHARES)
            digits = naca_digits(*(reader.percent(shares[key], f"{what}'s {words}", move, f"outline.naca.{key}")
                                   for key, words in zip(NACA_SHARES, ("camber", "camber's place", "thickness"))), what)
        if not isinstance(digits, str) or not re.fullmatch(r"\d{4}", digits):
            raise RecipeRefused(f"{what}'s NACA airfoil is not four digits")
        try:
            foil = Airfoil(name=f"NACA {digits}", naca=digits)
        except ValueError as exc:
            raise RecipeRefused(f"{what}: NACA {digits} is not a four-digit airfoil with a thickness") from exc
        upper, lower = foil.outline_points([float(v) for v in (1 - np.cos(np.linspace(0.0, math.pi, AIRFOIL_POINTS))) / 2])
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
        found = _keys(raw, what, ("is", "length_mm", "width_mm"), ("corner_radius_mm",))
        length = reader.size(found["length_mm"], f"{what}'s length", move, "outline.length_mm")
        width = reader.size(found["width_mm"], f"{what}'s width", move, "outline.width_mm")
        points = ((0.0, 0.0), (width, 0.0), (width, length), (0.0, length))
        radii = _radii(found, "corner_radius_mm", 4, what, reader, move, "outline")
        _rounded(points, radii, what)
        return Outline("rectangle", points=points, length_mm=length, width_mm=width, radii=radii)
    if raw["is"] == "polygon":
        found = _keys(raw, what, ("is", "points_mm"), ("corner_radii_mm",))
        points = reader.points(found["points_mm"], what, move, "outline.points_mm")
        _simple(points, what)
        radii = _radii(found, "corner_radii_mm", len(points), what, reader, move, "outline")
        _rounded(points, radii, what)
        return Outline("polygon", points=points, radii=radii)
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
        found = _keys(raw, what, ("is", "width_mm", "height_mm"), ("corner_radius_mm",))
        shape = Shape("rectangle", width_mm=reader.size(found["width_mm"], f"{what}'s width", move, "shape.width_mm"),
                      height_mm=reader.size(found["height_mm"], f"{what}'s height", move, "shape.height_mm"))
        radii = _radii(found, "corner_radius_mm", 4, what, reader, move, "shape")
        _rounded(shape.corners, radii, what)
        return Shape("rectangle", width_mm=shape.width_mm, height_mm=shape.height_mm, radii=radii)
    found = _keys(raw, what, ("is", "points_mm"), ("corner_radii_mm",))
    points = reader.points(found["points_mm"], what, move, "shape.points_mm")
    _simple(points, what)
    radii = _radii(found, "corner_radii_mm", len(points), what, reader, move, "shape")
    _rounded(points, radii, what)
    return Shape("polygon", points=points, radii=radii)


FRAMES = {"x": ((0.0, 1.0, 0.0), (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)),  # along: the section's u, its v, and the axis swept along
          "y": ((1.0, 0.0, 0.0), (0.0, 0.0, 1.0), (0.0, 1.0, 0.0)),
          "z": ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))}


def _along(raw: Any, what: str) -> str:
    if raw not in FRAMES:
        raise RecipeRefused(f"{what} runs along x, y or z")
    return raw


def _flange(move: dict, ident: str, reader: _Reader, walls: set[str]) -> Flange:
    what = f"The flange {ident}"
    found = _keys(move, what, ("id", "move", "on", "height_mm", "angle_degrees", "side"),
                  ("bend_radius_mm", "length_mm", "along_mm", "relief_width_mm", "relief_depth_mm", "inset_mm", "relief_shape"))
    on = _keys(found["on"], f"{what}'s place", ("wall", "edge_at_mm"))
    if on["wall"] not in walls:
        raise RecipeRefused(f"{what} stands on {str(on['wall'])[:NAME_LONGEST]}, which is no sheet or flange before it")
    at = on["edge_at_mm"]
    if not isinstance(at, list) or len(at) != 3:
        raise RecipeRefused(f"{what}'s edge is not stated by a point near it, [x, y, z]")
    point = tuple(reader.place(v, f"{what}'s edge point {'xyz'[k]}", ident, f"on.edge_at_mm.{k}") for k, v in enumerate(at))
    angle = reader.angle(found["angle_degrees"], f"{what}'s angle", ident, "angle_degrees")
    if not 0 < angle < 180:
        raise RecipeRefused(f"{what} turns {angle:g} degrees from its wall; a flange turns more than 0 and less than 180 degrees")
    if found["side"] not in ("a", "b"):
        raise RecipeRefused(f"{what} turns to side a or side b of its wall")
    height = reader.size(found["height_mm"], f"{what}'s height", ident, "height_mm")
    bend = reader.size(found["bend_radius_mm"], f"{what}'s bend radius", ident, "bend_radius_mm") if "bend_radius_mm" in found else 0.0
    if ("length_mm" in found) != ("along_mm" in found):
        raise RecipeRefused(f"{what} states its length along its edge and where its middle is along it together, or neither (then it "
                            "stands along the whole edge)")
    if ("relief_width_mm" in found) != ("relief_depth_mm" in found):
        raise RecipeRefused(f"{what} states its bend reliefs' width and depth together, or neither")
    if "relief_shape" in found and "relief_width_mm" not in found:
        raise RecipeRefused(f"{what} states the shape of bend reliefs it does not have; it states their width and depth with it")
    if found.get("relief_shape", "rectangle") not in RELIEF_SHAPES:
        raise RecipeRefused(f"{what}'s bend reliefs are {str(found['relief_shape'])[:NAME_LONGEST]}; a relief is a rectangle or "
                            "obround (its end round)")
    if "length_mm" not in found:
        if "relief_width_mm" in found or "inset_mm" in found:
            kind = "bend reliefs" if "relief_width_mm" in found else "an inset"
            raise RecipeRefused(f"{what} stands along its whole edge, and {kind} belong to a tab (with its length and where its middle "
                                "is): a whole edge set in is a smaller sheet, and it has no ends short of the edge's to relieve")
        return Flange(ident, on["wall"], point, height, angle, found["side"], bend)
    relief = ((reader.size(found["relief_width_mm"], f"{what}'s bend reliefs' width", ident, "relief_width_mm"),
               reader.size(found["relief_depth_mm"], f"{what}'s bend reliefs' depth", ident, "relief_depth_mm"))
              if "relief_width_mm" in found else (None, None))
    inset = reader.size(found["inset_mm"], f"{what}'s inset from its edge", ident, "inset_mm") if "inset_mm" in found else None
    return Flange(ident, on["wall"], point, height, angle, found["side"], bend,
                  reader.size(found["length_mm"], f"{what}'s length along its edge", ident, "length_mm"),
                  reader.size(found["along_mm"], f"{what}'s middle along its edge", ident, "along_mm"), *relief, inset,
                  found.get("relief_shape", "rectangle"))


def _closes(xy: Any) -> bool:
    """Whether a polyline's last point is its first: a closed section, a cell (ADR-0226 amendment 18)."""
    return len(xy) > 3 and float(np.linalg.norm(np.asarray(xy[0], dtype=float) - np.asarray(xy[-1], dtype=float))) < SMALLEST_MM


def _polyline(xy: np.ndarray, what: str, closes: bool = False) -> list[int]:
    """A polyline of a profile's section: no segment of no length, none running back, none crossing another; open, or where `closes`
    (the section itself, amendment 18) closed on itself, its last point its first, at least three segments round a cell and a corner
    where it closes. Answers the points where it runs straight on (counted from 0), which only a branch standing there allows
    (`_straight_on`, amendment 17)."""
    n = len(xy) - 1
    for k in range(n):
        if float(np.linalg.norm(xy[k + 1] - xy[k])) < SMALLEST_MM:
            raise RecipeRefused(f"{what}: points {k + 1} and {k + 2} are one point")
    closed = n > 1 and float(np.linalg.norm(xy[0] - xy[-1])) < SMALLEST_MM
    if closed and not closes:
        raise RecipeRefused(f"{what} closes on itself; only a profile's section closes round a cell, and its branches stand on it")
    if closed and n < 3:
        raise RecipeRefused(f"{what} closes on itself in {n} segments; a closed section has at least three")
    straight = []
    for k in range(n - 1 + closed):
        after = xy[k + 2] if k + 2 <= n else xy[1]  # round the cell where it closes
        turn = _turn_degrees(xy[k + 1] - xy[k], after - xy[k + 1])
        if turn < 1e-6 and k + 1 == n:
            raise RecipeRefused(f"{what} runs straight on where it closes; start a closed section at a corner")
        if turn < 1e-6:
            straight.append(k + 1)
        if turn > 180 - 1e-6:
            raise RecipeRefused(f"{what} turns back on itself at point {k + 2 if k + 1 < n else 1}")
    for i in range(n):
        for j in range(i + 2, n):
            if not (closed and i == 0 and j == n - 1) and _segments_cross(xy[i], xy[i + 1], xy[j], xy[j + 1]):
                raise RecipeRefused(f"{what}: its segments {i + 1} and {j + 1} cross")
    return straight


def _straight_on(straight: list[int], held: set[int], what: str) -> None:
    """A polyline runs straight on at a point only where a branch stands between its two pieces (amendment 17): elsewhere the two are
    one segment."""
    for k in straight:
        if k not in held:
            raise RecipeRefused(f"{what}: points {k} to {k + 2} lie on one straight line; make them one segment, or stand a branch "
                                "where its two pieces meet")


def _point_to_segment(p: np.ndarray, a: np.ndarray, b: np.ndarray) -> tuple[float, float]:
    """How far a point lies from a segment, and how far along it (0 at a, its length at b) the nearest point of it lies."""
    run = b - a
    length = float(np.linalg.norm(run))
    along = min(max(float((p - a) @ run) / length, 0.0), length)
    return float(np.linalg.norm(a + along * run / length - p)), along


def _segment_gap(p: np.ndarray, q: np.ndarray, r: np.ndarray, s: np.ndarray) -> float:
    """How near two segments of a plane come."""
    if _segments_cross(p, q, r, s):
        return 0.0
    return min(_point_to_segment(p, r, s)[0], _point_to_segment(q, r, s)[0], _point_to_segment(r, p, q)[0], _point_to_segment(s, p, q)[0])


def _tees(polylines: list[np.ndarray], what: str, straight: list[list[int]] | None = None
          ) -> tuple[list[tuple[int, int, float]], list[tuple[int, int, int]], set[int], list[tuple[int, int, str, float]]]:
    """Where a profile's polylines meet (ADR-0226 amendments 15, 17 and 20): the tees, each as (the stem segment, the segment it
    stands on, the angle between their walls' planes, 0 to 90 degrees, as the reader gives a tee's), and the splits, each as (the stem
    segment, the two segments it stands between), segments counted through the polylines in order; and the straight points the splits
    hold, each as the segment after it. Two polylines meet only where an end of a segment of one lies inside a segment of the other,
    at least `SMALLEST_MM` from its ends, and leaves it at more than `TEE_DEGREES` (a tee); where an end of one polyline lies on a
    point where another runs straight on, `straight` (by polyline, the points counted from 0), leaving that line at more than
    `TEE_DEGREES` (a split: a wall drawn in two pieces with a web standing where they meet, as a surface model drawn for meshing draws
    an I beam). Amendment 20, crosses: where two polylines each run straight on at one point, crossing there at more than
    `TEE_DEGREES` (a skin drawn in two pieces with a blade standing on each face where they meet, the blade's two pieces the other
    polyline, each of its pieces a split of the skin's); where a polyline runs straight on at a point inside a segment of another
    (a blade in two pieces, one standing on each face of a whole skin, each piece a tee); and where a segment passes through
    another, each crossing the other inside it (`_met`: a blade through a skin, both whole, the walls `joined` as a crossing). Each
    branch meets the polylines before it. Anything else is refused."""
    straight = straight or [[] for _ in polylines]
    segments = [(n, k, line[k], line[k + 1]) for n, line in enumerate(polylines) for k in range(len(line) - 1)]
    first = [sum(len(line) - 1 for line in polylines[:n]) for n in range(len(polylines))]  # each polyline's first segment
    names = ["its section"] + [f"its branch {n}" for n in range(1, len(polylines))]
    found: list[tuple[int, int, float]] = []
    splits: list[tuple[int, int, int]] = []
    linked: set[tuple[int, int]] = set()
    handled: set[frozenset[int]] = set()
    taken: set[tuple[int, int]] = set()  # the pieces each side of a straight point something already stands at
    held: set[int] = set()
    joined: list[tuple[int, int, str, float]] = []  # walls passing through each other (amendment 20)
    for n, m in [(a, b) for a in range(len(polylines)) for b in range(a + 1, len(polylines))]:  # the crosses (amendment 20)
        for k, h in ((k, h) for k in straight[n] for h in straight[m]
                     if float(np.linalg.norm(polylines[n][k] - polylines[m][h])) <= READ_MM):
            one, other = polylines[n], polylines[m]
            run, across = one[k + 1] - one[k - 1], other[h + 1] - other[h - 1]
            planes = math.degrees(math.acos(min(1.0, abs(float(run @ across)) / float(np.linalg.norm(run) * np.linalg.norm(across)))))
            if planes <= TEE_DEGREES:
                raise RecipeRefused(f"{what}: {names[n]} and {names[m]} lie along each other where both run straight on; a branch "
                                    f"crosses the line it crosses at more than {TEE_DEGREES:g} degrees")
            pair, stems = (first[n] + k - 1, first[n] + k), (first[m] + h - 1, first[m] + h)
            if pair in taken or stems in taken:
                raise RecipeRefused(f"{what}: {names[n]} and {names[m]} cross where another branch already stands; two polylines "
                                    "cross at a point")
            splits += [(stem, *pair) for stem in stems]
            taken |= {pair, stems}
            held |= {pair[1], stems[1]}
            handled |= {frozenset((stem, piece)) for stem in stems for piece in pair}
            linked |= {(n, m), (m, n)}
    for m, line in enumerate(polylines):  # a polyline running straight on through a segment of another, its two pieces standing on
        for h in (h for h in straight[m] if first[m] + h not in held):  # the segment's two faces in line (amendment 20)
            for _, _, c, d in (seg for seg in segments if seg[0] != m):
                gap, along = _point_to_segment(line[h], c, d)
                if gap > READ_MM or min(along, float(np.linalg.norm(d - c)) - along) < SMALLEST_MM:
                    continue
                held.add(first[m] + h)
    for n, line in enumerate(polylines):  # the splits: an end of a polyline on a point where another runs straight on
        if _closes(line):
            continue  # a closed section has no end (amendment 18)
        for stem, end, away in ((first[n], line[0], line[1]), (first[n] + len(line) - 2, line[-1], line[-2])):
            for m, other in enumerate(polylines):
                for k in (k for k in straight[m] if m != n and float(np.linalg.norm(other[k] - end)) <= READ_MM):
                    run, leaves = other[k + 1] - other[k - 1], away - end
                    planes = math.degrees(math.acos(min(1.0, abs(float(run @ leaves)) / float(np.linalg.norm(run) * np.linalg.norm(leaves)))))
                    where = f"{what}: {names[n]} and {names[m]}"
                    if planes <= TEE_DEGREES:
                        raise RecipeRefused(f"{where} lie along each other where one runs straight on; a branch leaves the line it stands "
                                            f"on at more than {TEE_DEGREES:g} degrees")
                    pair = (first[m] + k - 1, first[m] + k)
                    if pair in taken:
                        raise RecipeRefused(f"{where} meet where another branch already stands; one branch stands where a polyline runs "
                                            "straight on")
                    splits.append((stem, *pair))
                    taken.add(pair)
                    held.add(pair[1])
                    handled |= {frozenset((stem, pair[0])), frozenset((stem, pair[1]))}
                    linked |= {(n, m), (m, n)}
    for i, (n, k, p, q) in enumerate(segments):
        for j in range(i + 1, len(segments)):
            m, h, r, s = segments[j]
            if m == n or frozenset((i, j)) in handled or _segment_gap(p, q, r, s) >= SMALLEST_MM:
                continue
            where = f"{what}: segment {k + 1} of {names[n]} and segment {h + 1} of {names[m]}"
            ends = [(stem, base, end) for stem, base, (a, b), (c, d) in ((i, j, (p, q), (r, s)), (j, i, (r, s), (p, q)))
                    for end in (a, b) if _point_to_segment(end, c, d)[0] <= READ_MM]
            planes = None if ends else _met(segments, i, j, where)  # passing through each other (amendment 20)
            if planes is not None:
                joined.append((i, j, "crossing", planes))
                linked |= {(n, m), (m, n)}
                continue
            if len(ends) != 1:
                how = "meet at their ends" if len(ends) > 1 else f"come within {_mm(SMALLEST_MM)} with no end of one inside the other"
                raise RecipeRefused(f"{where} {how}; a branch meets the section where an end of one segment stands inside another")
            stem, base, end = ends[0]
            c, d = segments[base][2], segments[base][3]
            along = _point_to_segment(end, c, d)[1]
            if min(along, float(np.linalg.norm(d - c)) - along) < SMALLEST_MM:
                raise RecipeRefused(f"{where} meet at an end of the segment one stands on; a branch stands inside a segment, at least "
                                    f"{_mm(SMALLEST_MM)} from its ends")
            run_stem, run_base = segments[stem][3] - segments[stem][2], d - c
            planes = math.degrees(math.acos(min(1.0, abs(float(run_stem @ run_base)) / float(np.linalg.norm(run_stem) * np.linalg.norm(run_base)))))
            if planes <= TEE_DEGREES:
                raise RecipeRefused(f"{where} lie along each other; a branch leaves the segment it stands on at more than "
                                    f"{TEE_DEGREES:g} degrees")
            found.append((stem, base, planes))
            linked |= {(n, m), (m, n)}
    for n in range(1, len(polylines)):
        if not any((n, m) in linked for m in range(n)):
            raise RecipeRefused(f"{what}: its branch {n} does not meet the section before it; each branch stands on a segment before "
                                "it, or one stands on it")
    return found, splits, held, joined


def _met(segments: list[tuple[int, int, np.ndarray, np.ndarray]], i: int, j: int, where: str) -> float | None:
    """Two segments of a profile that pass through each other (amendment 20: a blade drawn through a skin, both whole), each crossing
    the other inside it, at least `SMALLEST_MM` from its ends and at more than `TEE_DEGREES`: the angle between their walls' planes,
    0 to 90 degrees, as the reader gives a crossing's. None where they meet otherwise."""
    p, q = segments[i][2:]
    r, s = segments[j][2:]
    one, two = q - p, s - r
    cross = float(one[0] * two[1] - one[1] * two[0])
    if abs(cross) < 1e-12 or not _segments_cross(p, q, r, s):
        return None
    at = p + float((r - p)[0] * two[1] - (r - p)[1] * two[0]) / cross * one
    if min(float(np.linalg.norm(at - e)) for e in (p, q, r, s)) < SMALLEST_MM:
        return None
    planes = math.degrees(math.acos(min(1.0, abs(float(one @ two)) / float(np.linalg.norm(one) * np.linalg.norm(two)))))
    if planes <= TEE_DEGREES:
        raise RecipeRefused(f"{where} pass through each other nearly along each other; a branch crosses the segment it passes through "
                            f"at more than {TEE_DEGREES:g} degrees")
    return planes


def _profile(move: dict, ident: str, reader: _Reader) -> Swept:
    what = f"The profile {ident}"
    found = _keys(move, what, ("id", "move", "section_mm", "length_mm", "along"), ("branches_mm", "branches_along_mm"))
    section = reader.points(found["section_mm"], f"{what}'s section", ident, "section_mm", fewest=2, axes="uv")
    straight = [_polyline(np.asarray(section, dtype=float), f"{what}'s section", closes=True)]
    branches: list[tuple[tuple[float, float], ...]] = []
    if "branches_mm" in found:
        raw = found["branches_mm"]
        if not isinstance(raw, list) or not 1 <= len(raw) <= MOST_BRANCHES:
            raise RecipeRefused(f"{what}'s branches are not stated as a list of 1 to {MOST_BRANCHES} polylines")
        for n, line in enumerate(raw, start=1):
            branch = reader.points(line, f"{what}'s branch {n}", ident, f"branches_mm.{n - 1}", fewest=2, axes="uv")
            straight.append(_polyline(np.asarray(branch, dtype=float), f"{what}'s branch {n}"))
            branches.append(branch)
    lines = [np.asarray(line, dtype=float) for line in (section, *branches)]
    length = reader.size(found["length_mm"], f"{what}'s length", ident, "length_mm")
    spans = _spans(found.get("branches_along_mm"), len(branches), length, what, ident, reader) if "branches_along_mm" in found else []
    # the straight points something stands at, each by the piece after it: its number less the polyline's first is the point
    tees, splits, held, joined = _tees(lines, what, straight) if branches else ([], [], set(), [])
    for n, points in enumerate(straight):
        start = sum(len(other) - 1 for other in lines[:n])
        _straight_on(points, {k - start for k in held}, f"{what}'s section" if n == 0 else f"{what}'s branch {n}")
    if any(span is not None for span in spans):
        _spans_met(lines, [(0.0, length)] + [span or (0.0, length) for span in spans], tees, splits, joined, what)
    return Swept(ident, "profile", _along(found["along"], what), length, section, branches=tuple(branches),
                 spans=tuple(spans) if any(span is not None for span in spans) else ())


def _spans(raw: Any, count: int, length: float, what: str, ident: str, reader: _Reader) -> list[tuple[float, float] | None]:
    """Where each branch of a profile runs along its length (ADR-0226 amendment 21): `branches_along_mm`, one entry a branch, null
    where it runs the whole length, else [from, to] along it from where the sweep starts (a stiffener running out short of its skin's
    ends). A run from 0 to the length is the whole length."""
    if not count:
        raise RecipeRefused(f"{what} states where its branches run along its length, and it has no branches")
    if not isinstance(raw, list) or len(raw) != count:
        raise RecipeRefused(f"{what} states where its branches run along its length as a list of {count}, one for each branch: null "
                            "where it runs the whole length, else [from, to] along it")
    spans: list[tuple[float, float] | None] = []
    for n, run in enumerate(raw, start=1):
        if run is None:
            spans.append(None)
            continue
        if not isinstance(run, list) or len(run) != 2:
            raise RecipeRefused(f"{what}'s branch {n} is not stated along its length as null (the whole length) or [from, to]")
        start, end = (reader.place(v, f"{what}'s branch {n}'s {'start' if k == 0 else 'end'} along its length", ident,
                                   f"branches_along_mm.{n - 1}.{k}") for k, v in enumerate(run))
        if start < -1e-9 or end > length + 1e-9 or end - start < SMALLEST_MM:
            raise RecipeRefused(f"{what}'s branch {n} runs along its length from {_mm(start)} to {_mm(end)}; a branch runs from 0 or "
                                f"more to the profile's length, {_mm(length)}, or less, toward it")
        spans.append(None if start <= 1e-9 and end >= length - 1e-9 else (start, end))
    return spans


def _spans_met(lines: list[np.ndarray], runs: list[tuple[float, float]], tees: list[tuple[int, int, float]],
               splits: list[tuple[int, int, int]], joined: list[tuple[int, int, str, float]], what: str) -> None:
    """A branch along part of the length (ADR-0226 amendment 21) stands only where the wall under it runs, from end to end of it: a
    tee's stem runs within its wall's run; and walls drawn in pieces where a branch stands, or passing through each other, run alike."""
    first = [sum(len(line) - 1 for line in lines[:n]) for n in range(len(lines))]
    line_of = lambda segment: max(n for n in range(len(lines)) if first[n] <= segment)  # noqa: E731
    names = ["its section"] + [f"its branch {n}" for n in range(1, len(lines))]
    said = lambda n: f"from {_mm(runs[n][0])} to {_mm(runs[n][1])}"  # noqa: E731
    for stem, base, _ in tees:
        n, m = line_of(stem), line_of(base)
        if runs[n][0] < runs[m][0] - 1e-9 or runs[n][1] > runs[m][1] + 1e-9:
            raise RecipeRefused(f"{what}'s {names[n][4:]} runs along its length {said(n)}, past an end of {names[m]}, which it stands on "
                                f"({said(m)}): a branch stands only where the wall under it runs")
    pairs = [(stem, one, "stands where {} runs straight on, drawn in two pieces there,") for stem, one, _ in splits]
    pairs += [(one, two, "passes through {}") for one, two, _, _ in joined]
    for a, b, words in pairs:
        n, m = line_of(a), line_of(b)
        if abs(runs[n][0] - runs[m][0]) > 1e-9 or abs(runs[n][1] - runs[m][1]) > 1e-9:
            raise RecipeRefused(f"{what}'s {names[n][4:]} {words.format(names[m])} and runs along another part of its length ({said(n)}, "
                                f"where that runs {said(m)}), which is not drawn yet")


def _segments(profile: Swept) -> int:
    """How many walls a profile makes: one a segment of each of its polylines."""
    return sum(len(line) - 1 for line in (profile.section, *profile.branches))


def _tube(move: dict, ident: str, reader: _Reader) -> Swept:
    what = f"The tube {ident}"
    found = _keys(move, what, ("id", "move", "section", "length_mm", "along"))
    raw = found["section"]
    if not isinstance(raw, dict) or raw.get("is") not in ("round", "rectangle"):
        raise RecipeRefused(f"{what}'s section is not round or a rectangle")
    length = reader.size(found["length_mm"], f"{what}'s length", ident, "length_mm")
    along = _along(found["along"], what)
    if raw["is"] == "round":
        section = _keys(raw, f"{what}'s section", ("is", "diameter_mm"))
        return Swept(ident, "tube", along, length,
                     diameter_mm=reader.size(section["diameter_mm"], f"{what}'s diameter", ident, "section.diameter_mm"))
    section = _keys(raw, f"{what}'s section", ("is", "width_mm", "height_mm"))
    w = reader.size(section["width_mm"], f"{what}'s width", ident, "section.width_mm") / 2
    h = reader.size(section["height_mm"], f"{what}'s height", ident, "section.height_mm") / 2
    return Swept(ident, "tube", along, length, ((-w, -h), (w, -h), (w, h), (-w, h)))


def _laid(raw: Any, ident: str, outline: Outline, reader: _Reader, sheets: list[Sheet]) -> Sheet:
    """A sheet laid on another (amendment 4): the sheet under it, before it and laid on none; the side; the gap, a reference to the
    named sizes; and where its outline's origin lies."""
    what = f"The sheet {ident}"
    on = _keys(raw, f"{what}'s place", ("sheet", "side", "gap_mm", "at_mm"))
    under = next((sheet for sheet in sheets if sheet.id == on["sheet"]), None)
    if under is None:
        raise RecipeRefused(f"{what} is laid on {str(on['sheet'])[:NAME_LONGEST]}, which is no sheet before it")
    if under.on is not None:
        raise RecipeRefused(f"{what} is laid on {under.id}, which is itself laid on {under.on}: lay both on the sheet under them")
    if on["side"] not in ("a", "b"):
        raise RecipeRefused(f"{what} is laid on side a or side b of {under.id}")
    if not isinstance(on["gap_mm"], dict):
        raise RecipeRefused(f"{what}'s gap to {under.id} is stated as a number: state it as a named size (bond_gap_mm), since the gap "
                            "between two mid-surfaces is half of each layup's thickness and the adhesive's, which the layup stage sets")
    gap = reader.size(on["gap_mm"], f"{what}'s gap to {under.id}", ident, "on.gap_mm")
    used = reader.used[-1]
    at = reader.pair(on["at_mm"], f"{what}'s origin", ident, "on.at_mm")
    return Sheet(ident, outline, under.id, on["side"], gap, {"terms": copy.deepcopy(used["terms"]), "plus": used["plus"]}, at)


def airfoil_line(outline: Outline, line: str, x_over_c: float) -> float:
    """The height of an airfoil outline's camber line, or of its upper or lower surface, at a chord position, as a share of its chord
    (ADR-0213 amendment 5): a NACA airfoil's from its formula, a surface where it passes over that position as it is drawn (laid off
    square to the camber line); an airfoil of points' straight between its points, its camber line halfway between its surfaces."""
    from anisotropy_engine.wing.airfoil import Airfoil

    foil = (Airfoil(name=f"NACA {outline.naca}", naca=outline.naca) if outline.naca is not None
            else Airfoil(name="stated", upper=outline.upper, lower=outline.lower))
    if line == "camber":
        return foil.camber_height(x_over_c)
    upper, lower = foil.surface_heights(x_over_c)
    return upper if line == "upper" else lower


def _from_line(found: dict, ident: str, sheets: list[Sheet]) -> Callable[..., tuple[float, float]]:
    """Where a cutout's centre lies, from its `at_mm`: as stated, or with `from` (ADR-0213 amendment 5) its y measured from its airfoil
    sheet's camber line, upper surface or lower surface at the centre's own x, so that a hole stays on the camber line and a notch on
    a surface whatever the airfoil's camber, thickness or chord."""
    if "from" not in found:
        return lambda at, copy_of=None: at
    what = f"The cutout {ident}"
    line = found["from"]
    if not isinstance(line, str) or line not in LINES:
        raise RecipeRefused(f"{what} is placed from {str(line)[:NAME_LONGEST]}: a cutout is placed from its airfoil's camber line "
                            "(camber), upper surface (upper) or lower surface (lower)")
    words = LINES[line]
    sheet = next((sheet for sheet in sheets if sheet.id == found["in"]), None)
    if sheet is None or sheet.outline.is_ != "airfoil":
        raise RecipeRefused(f"{what} is placed from the {words} of {str(found['in'])[:NAME_LONGEST]}, which is no sheet cut to an "
                            "airfoil")
    chord = sheet.outline.chord_mm

    def placed(at: tuple[float, float], copy_of: int | None = None) -> tuple[float, float]:
        x = at[0] - sheet.at[0]
        if not 0 <= x <= chord:
            which = what if copy_of is None else f"{what} (copy {copy_of})"
            raise RecipeRefused(f"{which} has its centre at x = {_mm(at[0])}, off its airfoil's chord ({_mm(sheet.at[0])} to "
                                f"{_mm(sheet.at[0] + chord)}), where its {words} has no height")
        return at[0], at[1] + sheet.at[1] + chord * airfoil_line(sheet.outline, line, x / chord)

    return placed


def _turn_degrees(one: np.ndarray, two: np.ndarray) -> float:
    cosine = float(np.dot(one, two) / (np.linalg.norm(one) * np.linalg.norm(two)))
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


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
    walls: list[Flange | Swept] = []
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
            found = _keys(move, f"The sheet {ident}", ("id", "move", "outline"), ("on",))
            outline = _outline(found["outline"], reader, ident)
            sheets.append(Sheet(ident, outline) if "on" not in found else _laid(found["on"], ident, outline, reader, sheets))
        elif kind == "cutout":
            found = _keys(move, f"The cutout {ident}", ("id", "move", "in", "shape", "at_mm"), ("repeat", "from"))
            own = {w.id for w in walls if isinstance(w, Flange)} | {f"{w.id}.{k}" for w in walls if isinstance(w, Swept)
                                                                     and w.move == "profile" for k in range(1, _segments(w) + 1)}
            if found["in"] not in {sheet.id for sheet in sheets} | own:
                raise RecipeRefused(f"The cutout {ident} is in {str(found['in'])[:NAME_LONGEST]}, which is no sheet, flange or wall of a "
                                    "profile before it")
            shape = _shape(found["shape"], reader, ident)
            at = reader.pair(found["at_mm"], f"The cutout {ident}'s centre", ident, "at_mm")
            z = next((sheet.z for sheet in sheets if sheet.id == found["in"]), 0.0)
            walled = found["in"] in own
            line = _from_line(found, ident, sheets)
            if "repeat" not in found:
                cuts.append(Cut(ident, ident, found["in"], shape, line(at), z, walled))
            else:
                repeat = _keys(found["repeat"], f"The cutout {ident}'s repeat", ("count", "step_mm"))
                count = reader.count(repeat["count"], f"The cutout {ident}'s count", ident, "repeat.count")
                step = reader.pair(repeat["step_mm"], f"The cutout {ident}'s step", ident, "repeat.step_mm")
                if count > 1 and math.hypot(*step) < SMALLEST_MM:
                    raise RecipeRefused(f"The cutout {ident} repeats {count} times with no step, so its copies are one place")
                cuts += [Cut(ident, f"{ident}.{k}", found["in"], shape, line((at[0] + (k - 1) * step[0], at[1] + (k - 1) * step[1]), k), z,
                             walled) for k in range(1, count + 1)]
        elif kind == "flange":
            walls.append(_flange(move, ident, reader, {sheet.id for sheet in sheets} | {w.id for w in walls if isinstance(w, Flange)}))
        elif kind == "profile":
            walls.append(_profile(move, ident, reader))
        elif kind == "tube":
            walls.append(_tube(move, ident, reader))
        else:
            raise RecipeRefused(f"Move {ident} is not a sheet, a cutout, a flange, a profile or a tube")
        if len(cuts) > MOST_CUTOUTS:
            raise RecipeRefused(f"The part states more than {MOST_CUTOUTS} cutouts; at most {MOST_CUTOUTS} are drawn")
    if not sheets and not any(isinstance(w, Swept) for w in walls):
        raise RecipeRefused("The part states no wall: a sheet, a profile or a tube")
    unused = sorted(set(sizes) - {term["size"] for use in reader.used for term in use["terms"]})
    if unused:
        raise RecipeRefused(f"The part names {', '.join(unused)}, which no move uses")
    return Recipe({**copy.deepcopy(dict(part)), "sizes": dict(part.get("sizes", {}))}, sizes, tuple(sheets), tuple(cuts), tuple(reader.used),
                  tuple(walls))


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
    # Each wall's edges by a name its moves give them, which the same description drawn at other sizes gives the same edges (`side.2`
    # of an outline or a wall's quadrilateral, `upper`, `lower` and `trailing` of an airfoil, `rim` of a circle, `start` and `end` of a
    # round tube, `notch:side.1` of a notch; `/1`, `/2` ... along a side cut in pieces), by the map's wall id then edge id; and each
    # wall's box in the part's axes by its moves' own arithmetic, [[x0, y0, z0], [x1, y1, z1]] (`part_replace` carries a setup by both).
    edge_names: dict[str, dict[str, str]] = field(default_factory=dict)
    boxes: dict[str, list[list[float]]] = field(default_factory=dict)
    # Each sheet's narrowest web round its holes (ADR-0224) by the map's wall id: {"least_mm", "between": [a hole's feature, another's
    # or "edge"]}; a sheet without holes is not listed.
    webs: dict[str, dict[str, Any]] = field(default_factory=dict)


def _outline_surface(occ, outline: Outline) -> tuple[int, list[tuple[float, float]]]:
    """The outline as one plane surface at z = 0, and the points its curves must pass through."""
    if outline.rounded:
        corners = _rounded(outline.points, outline.radii)
        return _round_surface(occ, corners), _round_through(corners)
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
    if outline.naca is not None:
        # The formula's nose is round: one spline runs round it through both surfaces' points, from the upper surface's end to the
        # lower's, as a CAD program draws an outline through the definition's points, and is cut at the nose so that each surface is a
        # curve of its own. (Two splines each held square to the camber line at the nose bulge ahead of a cambered one's nose.)
        tags = [occ.addPoint(x, y, 0.0) for x, y in upper[::-1] + lower[1:]]
        round_nose = occ.addSpline(tags)
        nose = tags[len(upper) - 1]
        trailing = occ.addLine(tags[-1], tags[0])
        occ.remove([(0, t) for t in tags[1:-1] if t != nose])
        _, (halves, aft, *_) = occ.fragment([(1, round_nose), (1, trailing)], [(0, nose)])
        top, bottom = sorted((t for _, t in halves), key=lambda t: -occ.getBoundingBox(1, t)[4])  # the upper surface reaches higher
        return occ.addPlaneSurface([occ.addCurveLoop([top, bottom, aft[0][1]])]), upper + lower
    nose = occ.addPoint(upper[0][0], upper[0][1], 0.0)

    def spline(points: list[tuple[float, float]], end: int | None, side: int) -> tuple[int, int]:
        tags = [nose] + [occ.addPoint(x, y, 0.0) for x, y in points[1:-1]]
        tags.append(end if end is not None else occ.addPoint(points[-1][0], points[-1][1], 0.0))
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
    """The cutout as a plane surface in its sheet's plane."""
    shape, (x, y) = cut.shape, cut.at
    if shape.rounded:
        tag = _round_surface(occ, _rounded(shape.corners, shape.radii), cut.at)
    elif shape.is_ == "round":
        tag = occ.addDisk(x, y, 0.0, shape.diameter_mm / 2, shape.diameter_mm / 2)
    elif shape.is_ == "rectangle":
        tag = occ.addRectangle(x - shape.width_mm / 2, y - shape.height_mm / 2, 0.0, shape.width_mm, shape.height_mm)
    elif shape.is_ == "slot":
        tag = _stadium(occ, shape, cut.at)
    else:
        tags = [occ.addPoint(x + u, y + v, 0.0) for u, v in shape.points]
        lines = [occ.addLine(tags[k], tags[(k + 1) % len(tags)]) for k in range(len(tags))]
        tag = occ.addPlaneSurface([occ.addCurveLoop(lines)])
    if cut.z:
        occ.translate([(2, tag)], 0.0, 0.0, cut.z)
    if cut.axes is not None:  # laid from the part's x-y onto the flange: x to u, y to v, z to u x v, the origin to the flange's
        _lay(occ, [(2, tag)], *(np.asarray(a, dtype=float) for a in cut.axes))
    return tag


def _lay(occ, made: list[tuple[int, int]], origin: np.ndarray, u: np.ndarray, v: np.ndarray) -> None:
    """Entities drawn in the x-y plane turned and moved so that x runs along u, y along v and the origin lies at `origin`: by turns
    and a move only, which the kernel makes exactly (a general linear map would redraw a circle as a spline)."""
    n = np.cross(u, v)
    z = np.array([0.0, 0.0, 1.0])
    axis = np.cross(z, n)
    if float(np.linalg.norm(axis)) > 1e-12:
        turn = math.atan2(float(np.linalg.norm(axis)), float(z @ n))
        occ.rotate(made, 0.0, 0.0, 0.0, *map(float, axis / np.linalg.norm(axis)), turn)
    elif float(z @ n) < 0:
        turn = math.pi
        axis = np.array([1.0, 0.0, 0.0])
        occ.rotate(made, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, turn)
    else:
        turn = 0.0
    x = _turned(np.array([1.0, 0.0, 0.0]), axis, turn)
    spin = math.atan2(float(np.cross(x, u) @ n), float(x @ u))
    if abs(spin) > 1e-15:
        occ.rotate(made, 0.0, 0.0, 0.0, *map(float, n), spin)
    occ.translate(made, *map(float, origin))


def _turned(p: np.ndarray, axis: np.ndarray, turn: float) -> np.ndarray:
    """A vector turned by `turn` radians about `axis` (Rodrigues)."""
    if turn == 0.0:
        return p
    k = axis / float(np.linalg.norm(axis))
    return p * math.cos(turn) + np.cross(k, p) * math.sin(turn) + k * float(k @ p) * (1 - math.cos(turn))


def _sheet_surface(occ, sheet: Sheet) -> tuple[int, list[tuple[float, float, float]]]:
    """The sheet's outline as one plane surface in its plane, its origin where it is laid, and the points its curves pass through."""
    tag, through = _outline_surface(occ, sheet.outline)
    (x, y), z = sheet.at, sheet.z
    if x or y or z:
        occ.translate([(2, tag)], x, y, z)
    return tag, [(u + x, v + y, z) for u, v in through]


def _on_boundary(cut: Cut, point: np.ndarray) -> float:
    """How far a point of the sheet's plane lies from a cutout's boundary, by the cutout's own arithmetic."""
    shape = cut.shape
    if cut.axes is not None:
        origin, u, v = (np.asarray(a, dtype=float) for a in cut.axes)
        point = np.asarray([float((np.asarray(point, dtype=float) - origin) @ u), float((np.asarray(point, dtype=float) - origin) @ v)])
    p = np.asarray(point[:2], dtype=float) - np.asarray(cut.at, dtype=float)
    if shape.is_ == "round":
        return abs(float(np.linalg.norm(p)) - shape.diameter_mm / 2)
    if shape.is_ == "slot":
        angle = math.radians(shape.angle_degrees)
        d = np.array([math.cos(angle), math.sin(angle)])
        s = (shape.length_mm - shape.width_mm) / 2
        t = float(np.clip(p @ d, -s, s))
        return abs(float(np.linalg.norm(p - t * d)) - shape.width_mm / 2)
    if shape.rounded:
        return _round_part(_rounded(shape.corners, shape.radii), p)[2]
    corners = list(shape.corners)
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


EDGE = "edge"  # what a hole's web to its sheet's outline lies between, beside the hole's feature


def _web(occ, holes: list[Cut], clears: dict[str, float], tools: dict[str, int], boxes: dict[str, np.ndarray]) -> tuple[float, str, str] | None:
    """A sheet's narrowest web round its holes (ADR-0224): the least distance between two of its holes, or between a hole and the sheet's
    outline, measured by the kernel on the shapes built, and the two it lies between (two holes' features, or a hole's and `EDGE`).
    Notches cross the outline, so they bound no web here. None for a sheet without holes. A pair whose boxes lie further apart than
    the narrowest web found so far cannot be narrower, so it is not measured."""
    found: tuple[float, str, str] | None = None
    for cut in holes:
        if found is None or clears[cut.feature] < found[0]:
            found = (clears[cut.feature], cut.feature, EDGE)
    for i, one in enumerate(holes):
        for two in holes[i + 1:]:
            a, b = boxes[one.feature], boxes[two.feature]
            gap = float(np.max(np.maximum(a[:3] - b[3:], b[:3] - a[3:])))  # the boxes' gap along the axis they are furthest apart
            if found is not None and gap >= found[0]:
                continue
            apart = _distance(occ, (2, tools[one.feature]), (2, tools[two.feature]))
            if found is None or apart < found[0]:
                found = (apart, one.feature, two.feature)
    return found


@dataclass
class _Wall:
    """One wall as the check build made it: the move or feature it is, how it is built again (`geometry`, for a wall that is not a
    sheet), its area by the description's arithmetic, its surface in the check build, and once measured the centre, edges and holes
    the reader will find on it, which edges come from which notch and which hole is which cutout."""

    feature: str
    move: str  # sheet, flange, profile, tube
    flat: bool
    area: float
    tag: int
    geometry: tuple = ()
    holes_cut: list[Cut] = field(default_factory=list)
    notches: list[Cut] = field(default_factory=list)
    normal: np.ndarray | None = None  # a flat wall's side A
    centre: np.ndarray | None = None
    edges: list[dict] = field(default_factory=list)
    holes: list[dict] = field(default_factory=list)
    notch_of_edge: dict[str, str] = field(default_factory=dict)
    cut_of_hole: dict[str, Cut] = field(default_factory=dict)
    outline: Outline | None = None  # a sheet's
    edge_names: dict[str, str] = field(default_factory=dict)
    offset: np.ndarray | None = None  # a sheet's: where its outline's origin lies, [x, y, z]
    overlap: tuple[float, list[list[float]]] | None = None  # a laid sheet's: its area over the sheet under it, and that area's box in x-y
    axes: tuple[tuple[float, ...], ...] | None = None  # a flange's or a profile's wall's own axes, where its cutouts are placed: origin, u, v
    run: str | None = None  # a branched profile's wall: its polyline, cut only with the walls of it where the walls are cut (amendment 15)
    web: tuple[float, str, str] | None = None  # a sheet's narrowest web round its holes: mm, and the two it lies between (`_web`)


@dataclass
class _Join:
    walls: tuple[str, str]
    is_: str  # corner or smooth, as the reader names an edge-to-edge join; a tee (amendment 15)
    angle_degrees: float
    stem: str | None = None  # a tee's: the wall whose edge stands on the other


@dataclass
class _Built:
    walls: list[_Wall]
    joins: list[_Join]
    moves: dict[str, list[str]]  # a move that makes several walls -> their features, in order
    kind: str | None  # the part's kind as the reader must name it, where the description fixes it
    laid: dict[str, Sheet] = field(default_factory=dict)  # each sheet laid on another, by its id
    drawn: Recipe | None = None  # the description the walls are built by: its sheets taken back by their bends (`_bent_walls`)


def _side_a(normal: np.ndarray) -> np.ndarray:
    """A flat wall's normal turned to the reader's side A: up (+z), else +y, else +x."""
    for axis in (2, 1, 0):
        if abs(normal[axis]) > 1e-9:
            return normal if normal[axis] > 0 else -normal
    return normal


def _wall_surface(occ, geometry: tuple) -> int:
    """A wall that is not a sheet, built from what the check build worked out: a flat quadrilateral, a round tube's surface, or a
    bend's (an arc from one wall's flat to the other's about its centre, swept along the edge)."""
    if geometry[0] == "quad":
        tags = [occ.addPoint(*map(float, corner)) for corner in geometry[1]]
        lines = [occ.addLine(tags[k], tags[(k + 1) % 4]) for k in range(4)]
        return occ.addPlaneSurface([occ.addCurveLoop(lines)])
    if geometry[0] == "bend":
        _, first, centre, then, along, _, _ = geometry
        tags = [occ.addPoint(*map(float, p)) for p in (first, centre, then)]
        arc = occ.addCircleArc(tags[0], tags[1], tags[2])
        occ.remove([(0, tags[1])])
        made = occ.extrude([(1, arc)], *map(float, along))
        return next(tag for dim, tag in made if dim == 2)
    _, axis, across, radius, length = geometry
    circle = occ.addCircle(0.0, 0.0, 0.0, radius, zAxis=list(map(float, axis)), xAxis=list(map(float, across)))
    made = occ.extrude([(1, circle)], *(float(v) * length for v in axis))
    return next(tag for dim, tag in made if dim == 2)


def _quad(start: np.ndarray, end: np.ndarray, way: np.ndarray) -> tuple:
    return ("quad", (start, end, end + way, start + way))


def _sheets(gmsh, recipe: Recipe) -> list[_Wall]:
    """Each sheet's outline and cutouts measured, each cutout placed (a hole, a notch, or refused), each sheet cut."""
    from .part_map import _area_and_centre

    occ = gmsh.model.occ
    outlines: dict[str, int] = {}
    for sheet in recipe.sheets:
        what = f"The sheet {sheet.id}"
        tag, through = _sheet_surface(occ, sheet)
        occ.synchronize()
        if len(gmsh.model.getEntities(2)) != len(outlines) + 1:
            raise ShapeError(f"{what} was not built as one surface")
        area = occ.getMass(2, tag)
        if sheet.outline.is_ != "airfoil":
            expected = (math.pi * sheet.outline.width_mm**2 / 4 if sheet.outline.is_ == "circle"
                        else _round_area(sheet.outline.points, sheet.outline.radii))
            if abs(area - expected) > AREA_SHARE * expected:
                raise ShapeError(f"{what} was not built with its outline's area")
        for x, y, z in through:
            point = occ.addPoint(x, y, z)
            reach = min(_distance(occ, (0, point), (1, curve)) for curve in _boundary(gmsh, 2, tag))
            occ.remove([(0, point)])
            if reach > THROUGH_MM:
                raise ShapeError(f"{what}'s outline was not built through every point it states")
        outlines[sheet.id] = tag
    occ.synchronize()
    tools: dict[str, int] = {}
    in_sheets = [cut for cut in recipe.cuts if not cut.own_axes]  # those of a flange or a profile's wall once it is built (`_cut_walls`)
    for cut in in_sheets:
        tool = _cut_surface(occ, cut)
        tools[cut.feature] = tool
        if abs(occ.getMass(2, tool) - cut.shape.area_mm2) > AREA_SHARE * cut.shape.area_mm2:
            raise ShapeError(f"The cutout {cut.feature} was not built with its shape's area")
    occ.synchronize()
    boxes = _apart_cutouts(occ, in_sheets, tools)
    made: list[_Wall] = []
    for sheet in recipe.sheets:
        outline = outlines[sheet.id]
        outline_area = _area_and_centre(gmsh, outline)[0]  # as the map reads it (a free curve's face is integrated along it)
        outline_curves = _boundary(gmsh, 2, outline)
        holes, notches, removed = [], [], 0.0
        clears: dict[str, float] = {}
        for cut in (c for c in in_sheets if c.sheet == sheet.id):
            tool = tools[cut.feature]
            # On copies: where the result is a copy itself (a cutout wholly inside), the kernel lists it only in the map of pieces.
            _, pieces = occ.intersect(occ.copy([(2, outline)]), occ.copy([(2, tool)]))
            found = sorted({piece for listed in pieces for piece in listed if piece[0] == 2})
            occ.synchronize()
            inside = sum(_area_and_centre(gmsh, t)[0] for _, t in found)
            occ.remove(found, recursive=True)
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
                clears[cut.feature] = clear
                removed += full
            else:
                if inside >= outline_area * (1 - 1e-7):
                    raise RecipeRefused(f"{where}, takes the whole sheet {sheet.id} away")
                notches.append(cut)
                removed += inside
        web = _web(occ, holes, clears, tools, boxes)
        cut_out = [(2, outline)]
        if holes or notches:
            cut_out, _ = occ.cut([(2, outline)], [(2, tools[c.feature]) for c in holes + notches], removeObject=True, removeTool=True)
        occ.synchronize()
        surfaces = [t for d, t in cut_out if d == 2]
        if len(surfaces) != 1:
            crossing = ", ".join(n.feature for n in notches)
            raise RecipeRefused(f"The cutouts crossing the outline of the sheet {sheet.id} ({crossing}) cut it into {len(surfaces)} pieces; "
                                "a sheet is drawn as one piece")
        area = _area_and_centre(gmsh, surfaces[0])[0]  # as the map reads it
        share = CUT_CURVE_SHARE if notches and sheet.outline.is_ == "airfoil" else AREA_SHARE
        if abs(area - (outline_area - removed)) > share * outline_area:
            raise ShapeError(f"The sheet {sheet.id} was not built with the area of its outline less its cutouts")
        made.append(_Wall(sheet.id, "sheet", True, area, surfaces[0], holes_cut=holes, notches=notches, normal=np.array([0.0, 0.0, 1.0]),
                          outline=sheet.outline, offset=np.array([*sheet.at, sheet.z]), web=web))
    for sheet in (s for s in recipe.sheets if s.on is not None):
        _overlap(gmsh, sheet, next(w for w in made if w.feature == sheet.id), next(w for w in made if w.feature == sheet.on))
    return made


def _overlap(gmsh, sheet: Sheet, wall: _Wall, under: _Wall) -> None:
    """Where a laid sheet lies over the sheet under it, both as cut: refused where it lies over none of it."""
    occ = gmsh.model.occ
    moved = occ.copy([(2, wall.tag)])
    occ.translate(moved, 0.0, 0.0, -sheet.z)
    _, pieces = occ.intersect(occ.copy([(2, under.tag)]), moved)
    found = sorted({piece for listed in pieces for piece in listed if piece[0] == 2})
    area = sum(occ.getMass(2, t) for _, t in found)
    if area <= AREA_SHARE * wall.area:
        occ.remove(found, recursive=True)
        occ.synchronize()
        raise RecipeRefused(f"The sheet {sheet.id}, laid on {sheet.on} with its origin at [{sheet.at[0]:.6g}, {sheet.at[1]:.6g}] mm, lies "
                            f"over none of it: a sheet is laid where it lies over the sheet under it")
    boxes = np.array([occ.getBoundingBox(2, t) for _, t in found])
    occ.remove(found, recursive=True)
    occ.synchronize()
    # the kernel widens a box by its tolerance: kept to the micrometre's thousandth, as the map keeps places
    low, high = boxes[:, :2].min(axis=0), boxes[:, 3:5].max(axis=0)
    wall.overlap = (round(area, 6), [[round(float(v), 6) + 0.0 for v in low], [round(float(v), 6) + 0.0 for v in high]])


def _apart_cutouts(occ, cuts: list[Cut], tools: dict[str, int]) -> dict[str, np.ndarray]:
    """No two cutouts of one wall meet. Each cutout's bounding box, by its feature."""
    boxes = {cut.feature: np.asarray(occ.getBoundingBox(2, tools[cut.feature])) for cut in cuts}
    for i, one in enumerate(cuts):
        for two in cuts[i + 1:]:
            if one.sheet != two.sheet or _apart(boxes[one.feature], boxes[two.feature]):
                continue
            if _distance(occ, (2, tools[one.feature]), (2, tools[two.feature])) < SMALLEST_MM:
                raise RecipeRefused(f"The cutouts {one.feature} and {two.feature} meet: cutouts are drawn apart from each other")
    return boxes


def _apart(a: np.ndarray, b: np.ndarray) -> bool:
    """Two bounding boxes further apart than the smallest size: what they hold cannot meet."""
    return bool(np.any(a[:3] > b[3:] + SMALLEST_MM) or np.any(b[:3] > a[3:] + SMALLEST_MM))


def _joined(turn: float) -> str:
    from .part_map import SMOOTH_DEGREES

    return "smooth" if turn <= SMOOTH_DEGREES else "corner"


def _flange_edge(gmsh, flange: Flange, base: _Wall) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """The straight edge of its wall nearest the point a flange states, from its start to its end, and the way across it away from
    the middle of that wall (`out`)."""
    occ = gmsh.model.occ
    what = f"The flange {flange.id}"
    point = occ.addPoint(*flange.edge_at)
    reaches = sorted((_distance(occ, (0, point), (1, curve)), curve) for curve in _boundary(gmsh, 2, base.tag))
    occ.remove([(0, point)])
    occ.synchronize()
    if len(reaches) > 1 and reaches[1][0] - reaches[0][0] < SMALLEST_MM:
        raise RecipeRefused(f"{what}'s point {_where(flange.edge_at)} is as near two edges of {flange.on}; name a point nearer one")
    curve = reaches[0][1]
    if gmsh.model.getType(1, curve) != "Line":
        raise RecipeRefused(f"{what} stands on an edge of {flange.on} that is not straight; a flange stands on a straight edge")
    ends = [np.asarray(gmsh.model.getValue(0, abs(p), []), dtype=float) for _, p in gmsh.model.getBoundary([(1, curve)], oriented=False)]
    start, end = ends
    along = (end - start) / float(np.linalg.norm(end - start))
    out = np.cross(along, base.normal)
    middle = np.asarray(occ.getCenterOfMass(2, base.tag), dtype=float)
    if float(np.dot(middle - start, out)) > 0:
        out = -out
    return start, end, out


def _flange_way(flange: Flange, out: np.ndarray, normal: np.ndarray) -> np.ndarray:
    """The way a flange runs from its edge, `height_mm` long: turned `angle_degrees` from `out` toward its wall's side A or away."""
    angle = math.radians(flange.angle_degrees)
    return flange.height_mm * (math.cos(angle) * out + math.sin(angle) * (1 if flange.side == "a" else -1) * normal)


def _flange_span(flange: Flange, start: np.ndarray, end: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """The part of its edge a flange stands on, in the order the edge runs: the whole edge, or (ADR-0226 amendment 7) `length_mm` of
    it with its middle `along_mm` from the end its holes' u runs from (`_flange_axes`). It stands within the edge, running to an end
    of it or stopping at least `SMALLEST_MM` short."""
    if flange.length_mm is None or flange.along_mm is None:
        return start, end
    run = end - start
    edge = float(np.linalg.norm(run))
    u = _side_a(run / edge)
    forward = float(u @ run) > 0
    origin = start if forward else end
    low, high = flange.along_mm - flange.length_mm / 2, flange.along_mm + flange.length_mm / 2
    what = f"The flange {flange.id}"
    if low < -READ_MM or high > edge + READ_MM:
        raise RecipeRefused(f"{what} runs from {_mm(low)} to {_mm(high)} along its edge of {flange.on}, which is {_mm(edge)} long; a "
                            "flange stands within the edge it names")
    for gap in (low, edge - high):
        if READ_MM < gap < SMALLEST_MM:
            raise RecipeRefused(f"{what} stops {_mm(gap)} short of an end of its edge of {flange.on}; a flange runs to the end of its "
                                f"edge or stops at least {_mm(SMALLEST_MM)} short of it")
    low, high = (0.0 if low <= READ_MM else low), (edge if high >= edge - READ_MM else high)
    a, b = origin + low * u, origin + high * u
    return (a, b) if forward else (b, a)


def _flange_wall(gmsh, flange: Flange, base: _Wall) -> _Wall:
    """The flange's quadrilateral on the straight edge of its wall nearest the point it states, along the whole of it or the part
    it states, or on the line `inset_mm` in from that part (amendment 12)."""
    start, end, out = _flange_edge(gmsh, flange, base)
    start, end = _flange_span(flange, start, end)
    start, end = start - (flange.inset_mm or 0.0) * out, end - (flange.inset_mm or 0.0) * out
    way = _flange_way(flange, out, base.normal)
    geometry = _quad(start, end, way)
    normal = _side_a(np.cross(end - start, way) / float(np.linalg.norm(np.cross(end - start, way))))
    return _Wall(flange.id, "flange", True, flange.height_mm * float(np.linalg.norm(end - start)), _wall_surface(gmsh.model.occ, geometry),
                 geometry, normal=normal, axes=_flange_axes(start, end, way))


def _flange_axes(start: np.ndarray, end: np.ndarray, way: np.ndarray) -> tuple[tuple[float, ...], ...]:
    """A flange's own axes, where its cutouts are placed (ADR-0226 amendment 6): u along the edge it stands on, running toward +z,
    else +y, else +x, from the end it runs from; v up the flange from that edge, where the walls would meet drawn sharp."""
    run = (end - start) / float(np.linalg.norm(end - start))
    u = _side_a(run)
    origin = start if float(u @ run) > 0 else end
    v = way / float(np.linalg.norm(way))
    return tuple(tuple(float(c) + 0.0 for c in a) for a in (origin, u, v))


def _cut_walls(gmsh, recipe: Recipe, walls: list[_Wall], bands: dict[str, list[tuple[list[np.ndarray], str]]],
               moves: tuple[str, ...] = ("flange", "profile")) -> None:
    """Each flange (ADR-0226 amendment 6) and each wall of a profile (amendment 16) among `moves` cut by the cutouts in it, placed in
    its own axes: each a hole wholly inside its flat, clear of its edges and of the strips its bends take (`bands`: each strip's
    corners and the flange whose bend it is), or refused."""
    occ = gmsh.model.occ
    for wall in (w for w in walls if w.move in moves and w.axes is not None):
        cuts = [replace(c, axes=wall.axes) for c in recipe.cuts if c.own_axes and c.sheet == wall.feature]
        if not cuts:
            continue
        kind = "flange" if wall.move == "flange" else "wall"
        tools = {cut.feature: _cut_surface(occ, cut) for cut in cuts}
        occ.synchronize()
        for cut in cuts:
            if abs(occ.getMass(2, tools[cut.feature]) - cut.shape.area_mm2) > AREA_SHARE * cut.shape.area_mm2:
                raise ShapeError(f"The cutout {cut.feature} was not built with its shape's area")
        _apart_cutouts(occ, cuts, tools)
        for corners, bend in bands.get(wall.feature, []):
            tags = [occ.addPoint(*map(float, c)) for c in corners]
            strip = occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(tags[i], tags[(i + 1) % 4]) for i in range(4)])])
            occ.synchronize()
            on = [cut.feature for cut in cuts if _distance(occ, (2, tools[cut.feature]), (2, strip)) < SMALLEST_MM]
            occ.remove([(2, strip)], recursive=True)
            occ.synchronize()
            if on:
                raise RecipeRefused(f"The cutout {on[0]} lies where the bend of {bend} is drawn; a cutout lies on a flat wall, clear of its "
                                    "bends")
        curves = _boundary(gmsh, 2, wall.tag)
        removed = 0.0
        for cut in cuts:
            _, pieces = occ.intersect(occ.copy([(2, wall.tag)]), occ.copy([(2, tools[cut.feature])]))
            found = sorted({piece for listed in pieces for piece in listed if piece[0] == 2})
            inside = sum(occ.getMass(2, t) for _, t in found)
            occ.remove(found, recursive=True)
            occ.synchronize()
            clear = min(_distance(occ, (1, a), (1, b)) for a in curves for b in _boundary(gmsh, 2, tools[cut.feature]))
            where = f"The cutout {cut.feature}, centred at [{cut.at[0]:.6g}, {cut.at[1]:.6g}] mm in the {kind} {wall.feature}"
            if inside <= AREA_SHARE * cut.shape.area_mm2:
                raise RecipeRefused(f"{where}, lies outside it, so it cuts nothing")
            if inside < cut.shape.area_mm2 * (1 - 1e-7) or clear < SMALLEST_MM:
                raise RecipeRefused(f"{where}, reaches its edge; a cutout in a {'flange' if kind == 'flange' else 'wall of a profile'} is "
                                    "a hole, wholly inside it and clear of its edges")
            removed += cut.shape.area_mm2
        made, _ = occ.cut([(2, wall.tag)], [(2, tools[c.feature]) for c in cuts], removeObject=True, removeTool=True)
        occ.synchronize()
        surfaces = [t for d, t in made if d == 2]
        if len(surfaces) != 1:
            raise ShapeError(f"The {kind} {wall.feature} was not cut by its cutouts as one surface")
        wall.tag, wall.area, wall.holes_cut = surfaces[0], wall.area - removed, cuts


def _clear_of_stems(gmsh, walls: list[_Wall], joins: list[_Join]) -> None:
    """No hole of a wall reaches a wall that stands on it (a tee, amendment 15): the stem's edge stays whole on its wall (amendment 16)."""
    occ = gmsh.model.occ
    by_feature = {w.feature: w for w in walls}
    for join in (j for j in joins if j.is_ == "tee" and j.stem is not None):
        base = by_feature[next(f for f in join.walls if f != join.stem)]
        stem = by_feature[join.stem]
        for cut in base.holes_cut:
            tool = _cut_surface(occ, cut)
            occ.synchronize()
            reach = _distance(occ, (2, tool), (2, stem.tag))
            occ.remove([(2, tool)], recursive=True)
            occ.synchronize()
            if reach < SMALLEST_MM:
                raise RecipeRefused(f"The cutout {cut.feature} in the wall {base.feature} reaches the wall {stem.feature}, which stands on "
                                    f"it; a cutout lies at least {_mm(SMALLEST_MM)} clear of the walls standing on its wall")


@dataclass
class _Stood:
    """Where a flange stands as the part drawn with sharp edges places it: its own edge from `start` to `end`, `out` across that edge
    away from the wall it stands on, that wall's side A, which side of that wall its edge lies on (of its outline or its
    quadrilateral, counted from 0; None for an edge of neither, a notch's), the flange's own quadrilateral, and where along that side
    it stands (`span`: from and to, measured from the side's first corner, and the side's length)."""

    start: np.ndarray
    end: np.ndarray
    out: np.ndarray
    normal: np.ndarray
    side: int | None
    corners: tuple[np.ndarray, ...]
    span: tuple[float, float, float] | None = None

    @property
    def whole(self) -> bool:
        return self.span is None or (self.span[0] <= READ_MM and self.span[1] >= self.span[2] - READ_MM)


@dataclass
class _Trim:
    """A bend taking a wall's flat back from one of its sides, by `setback`, along `span` of it (as `_Stood.span`); for a tab
    (amendment 12) also its inset, and its bend reliefs beside it."""

    setback: float
    flange: str
    span: tuple[float, float, float]
    relief: tuple[float, float] | None = None  # its bend reliefs' width along the side and depth into the sheet (amendment 12)
    inset: float = 0.0  # how far in from the side the walls meet drawn sharp (amendment 12)
    round_relief: bool = False  # its reliefs' ends a half circle (amendment 13)

    @property
    def back(self) -> float:
        """How far the sheet is taken back from its side under the flange: its inset and its bend's setback."""
        return self.inset + self.setback

    def flush(self, end: int) -> bool:
        """Whether it runs to the side's first corner (0) or its second (1)."""
        return self.span[0] <= READ_MM if end == 0 else self.span[1] >= self.span[2] - READ_MM


def _corners_of(base: _Wall) -> list[np.ndarray] | None:
    """A sheet's rectangle or polygon corners, or a flange's quadrilateral's, in the part's axes; None for any other wall."""
    if base.move == "sheet":
        if base.outline.is_ not in ("rectangle", "polygon"):
            return None
        return [np.array([x, y, 0.0]) + base.offset for x, y in base.outline.points]
    if base.geometry and base.geometry[0] == "quad":
        return [np.asarray(c, dtype=float) for c in base.geometry[1]]
    return None


def _side_of(base: _Wall, start: np.ndarray, end: np.ndarray) -> int | None:
    """Which side of a sheet's rectangle or polygon outline, or of a flange's quadrilateral, runs from start to end (either way)."""
    corners = _corners_of(base)
    if corners is None:
        return None
    n = len(corners)
    for k in range(n):
        a, b = corners[k], corners[(k + 1) % n]
        if min(np.linalg.norm(a - start) + np.linalg.norm(b - end), np.linalg.norm(a - end) + np.linalg.norm(b - start)) <= 2 * READ_MM:
            return k
    return None


def _stood(gmsh, recipe: Recipe) -> dict[str, _Stood]:
    """Where each flange stands, from the part drawn with sharp edges: the sheets with their cutouts, each flange on the edge it names."""
    walls = {w.feature: w for w in _sheets(gmsh, recipe)}
    found: dict[str, _Stood] = {}
    for move in recipe.walls:
        if not isinstance(move, Flange):
            continue
        base = walls[move.on]
        edge_start, edge_end, out = _flange_edge(gmsh, move, base)
        start, end = _flange_span(move, edge_start, edge_end)
        start, end = start - (move.inset_mm or 0.0) * out, end - (move.inset_mm or 0.0) * out
        wall = _flange_wall(gmsh, move, base)
        gmsh.model.occ.synchronize()
        walls[move.id] = wall
        side, span = _side_of(base, edge_start, edge_end), None
        if side is not None:
            corners = _corners_of(base) or []
            a, b = corners[side], corners[(side + 1) % len(corners)]
            length = float(np.linalg.norm(b - a))
            s0, s1 = sorted(float((p - a) @ (b - a)) / length for p in (start, end))
            span = (s0, s1, length)
        found[move.id] = _Stood(start, end, out, base.normal, side, tuple(wall.geometry[1]), span)
    return found


def _notched(flange: Flange) -> bool:
    """Whether a flange takes its wall back from the edge it stands on: bent, relieved or set in from it."""
    return bool(flange.bend_radius_mm or flange.relief_width_mm is not None or flange.inset_mm)


def _setback(flange: Flange) -> float:
    """How far a bend takes the flat of each wall back from the edge the two would meet at, sharp: its radius times the tangent of
    half its turn."""
    return flange.bend_radius_mm * math.tan(math.radians(flange.angle_degrees) / 2)


def _bent_walls(gmsh, recipe: Recipe) -> tuple[Recipe, list[_Wall], list[_Join], set[frozenset[str]]]:
    """The walls of a part with bent flanges (ADR-0226 amendment 5). Its sizes are the part's drawn sharp: each wall's outline and each
    flange's height reach the edge two walls would meet at. A bend of radius r turning a degrees takes each wall's flat back from that
    edge by r tan(a/2), along the flange's edge, and joins the two by a curved wall tangent to both: a part of a cylinder r round, a
    degrees of it, its feature `<flange>.bend`. So a bend stands on a side of a rectangle or a polygon outline, or of a flange, whose
    sides beside it are square to it where it runs to them; along part of a side (amendment 7) it notches a sheet; no flange stands
    on the part of a side a bend shortens, and flanges on one side stand apart. Answers the description the walls are drawn by (each
    sheet with its outline as cut back), the walls, their joins, and the pairs of walls that meet along a bend."""
    occ = gmsh.model.occ
    stood = _stood(gmsh, recipe)
    gmsh.model.remove()
    gmsh.model.add("recipe check")
    flanges = [m for m in recipe.walls if isinstance(m, Flange)]
    sheet_ids = {s.id for s in recipe.sheets}
    sides = {s.id: len(s.outline.points) for s in recipe.sheets} | {f.id: 4 for f in flanges}
    trims: dict[str, dict[int, list[_Trim]]] = {}
    for flange in (f for f in flanges if _notched(f)):
        place = stood[flange.id]
        relieved = flange.relief_width_mm is not None and flange.relief_depth_mm is not None
        if (relieved or flange.inset_mm) and flange.on not in sheet_ids:
            kind = "has bend reliefs" if relieved else "is set in from its edge"
            raise RecipeRefused(f"The flange {flange.id} {kind} and stands on the flange {flange.on}; a tab with bend reliefs or set in "
                                "from its edge stands on a sheet")
        if place.side is None or place.span is None:
            under = next((s for s in recipe.sheets if s.id == flange.on), None)
            if under is not None and under.outline.rounded:
                raise RecipeRefused(f"The bend of {flange.id} stands on a side of {flange.on} whose corners are rounded; a bend stands on a "
                                    "side with sharp corners")
            kind = "bent" if flange.bend_radius_mm else "relieved" if relieved else "set in"
            raise RecipeRefused(f"The flange {flange.id} is {kind} where it stands on an edge of {flange.on} that is no whole side of its "
                                "outline or its quadrilateral; a bend, a relief or an inset is drawn along a straight side")
        if not place.whole and flange.on not in sheet_ids:
            raise RecipeRefused(f"The flange {flange.id} is bent along part of a side of the flange {flange.on}; a bend along part of a "
                                "side stands on a sheet today")
        setback = _setback(flange) if flange.bend_radius_mm else 0.0
        relief = (flange.relief_width_mm, flange.relief_depth_mm) if relieved else None
        trims.setdefault(flange.on, {}).setdefault(place.side, []).append(_Trim(setback, flange.id, place.span, relief,
                                                                                  flange.inset_mm or 0.0,
                                                                                  flange.relief_shape == "obround"))
        if flange.bend_radius_mm:
            own = float(np.linalg.norm(place.end - place.start))
            trims.setdefault(flange.id, {})[0] = [_Trim(setback, flange.id, (0.0, own, own))]
    for flange in flanges:
        place, cut = stood[flange.id], trims.get(flange.on, {})
        if not cut:
            continue
        if place.side is None or place.span is None:
            by = next(iter(cut.values()))[0].flange
            raise RecipeRefused(f"The flange {flange.id} stands on a side of {flange.on} that the bend of {by} shortens; a flange stands "
                                "on a side no bend shortens")
        n, (s0, s1, length) = sides[flange.on], place.span
        shortened = ([t.flange for t in cut.get((place.side - 1) % n, []) if t.flush(1) and s0 < t.back - READ_MM]
                     + [t.flange for t in cut.get((place.side + 1) % n, []) if t.flush(0) and s1 > length - t.back + READ_MM])
        if shortened:
            raise RecipeRefused(f"The flange {flange.id} stands on a side of {flange.on} that the bend of {shortened[0]} shortens; a flange "
                                "stands on a side no bend shortens, or on the part of it the bend leaves")
        own_relief = next((t.relief[0] for t in cut.get(place.side, []) if t.flange == flange.id and t.relief), 0.0)
        beside = [t.flange for t in cut.get(place.side, []) if t.flange != flange.id
                  and s0 - own_relief < t.span[1] + (t.relief[0] if t.relief else 0.0) + SMALLEST_MM
                  and t.span[0] - (t.relief[0] if t.relief else 0.0) < s1 + own_relief + SMALLEST_MM]
        if beside:
            raise RecipeRefused(f"The flanges {flange.id} and {beside[0]} stand on parts of one side of {flange.on} that meet; flanges on "
                                "one side stand apart")
    bands: dict[str, list[tuple[list[np.ndarray], str]]] = {}
    sheets, reliefs = [], []
    for sheet in recipe.sheets:
        cut_back, bands[sheet.id], round_ends = _cut_back(sheet, trims.get(sheet.id, {}), stood)
        sheets.append(cut_back)
        reliefs += round_ends
    drawn = Recipe(recipe.description, recipe.sizes, tuple(sheets), recipe.cuts + tuple(reliefs), recipe.used, recipe.walls)
    _clear_of_bends(gmsh, recipe, bands)
    walls = _sheets(gmsh, drawn)
    joins: list[_Join] = []
    bent: set[frozenset[str]] = set()
    bands = {}
    for flange in flanges:
        place = stood[flange.id]
        on_quad = {k: (found[0].setback, found[0].flange) for k, found in trims.get(flange.id, {}).items()}
        corners = _quad_cut_back(flange, place, on_quad)
        geometry = ("quad", corners)
        along, way = corners[1] - corners[0], corners[3] - corners[0]
        normal = _side_a(np.cross(along, way) / float(np.linalg.norm(np.cross(along, way))))
        area = float(np.linalg.norm(along)) * float(np.linalg.norm(way))
        sharp = [np.asarray(c, dtype=float) for c in place.corners]
        axes = _flange_axes(place.start, place.end, sharp[3] - sharp[0])
        walls.append(_Wall(flange.id, "flange", True, area, _wall_surface(occ, geometry), geometry, normal=normal, axes=axes))
        bands[flange.id] = [([sharp[k], sharp[(k + 1) % 4], corners[(k + 1) % 4], corners[k]], bend) for k, (_, bend) in on_quad.items()]
        if not flange.bend_radius_mm:
            joins.append(_Join((flange.on, flange.id), _joined(flange.angle_degrees), flange.angle_degrees))
            continue
        setback, radius, turn = _setback(flange), flange.bend_radius_mm, math.radians(flange.angle_degrees)
        first = place.start - setback * place.out
        then = place.start + setback * (place.corners[3] - place.corners[0]) / float(np.linalg.norm(place.corners[3] - place.corners[0]))
        centre = first + radius * (1 if flange.side == "a" else -1) * place.normal
        bend = ("bend", first, centre, then, place.end - place.start, radius, turn)
        feature = f"{flange.id}.bend"
        walls.append(_Wall(feature, "bend", False, radius * turn * float(np.linalg.norm(place.end - place.start)),
                           _wall_surface(occ, bend), bend))
        joins += [_Join((flange.on, feature), "smooth", 0.0), _Join((feature, flange.id), "smooth", 0.0)]
        bent.add(frozenset((flange.on, flange.id)))
    occ.synchronize()
    _cut_walls(gmsh, recipe, walls, bands, ("flange",))
    return drawn, walls, joins, bent


def _cut_back(sheet: Sheet, trims: dict[int, list[_Trim]], stood: dict[str, _Stood]
              ) -> tuple[Sheet, list[tuple[list[np.ndarray], str]], list[Cut]]:
    """A sheet with each side a bend stands on taken back into it by the bend's setback, square to the side, along the part of it the
    bend stands on: along a whole side its corners move in, and its outline is a polygon of the same corners in the same order, so
    each side keeps its name; along part of a side (ADR-0226 amendment 7) the sheet is notched under the bend as deep as its setback,
    a corner moving in where the bend runs to it. A tab's inset and its square reliefs (amendment 12) are corners of the outline; its
    round-ended reliefs (amendment 13) are slots across the side, centred on it, cut as notches. Answers the sheet as drawn, the strip
    each bend takes (its corners in the sheet's own axes, and the flange whose bend it is), and those slots."""
    if not trims:
        return sheet, [], []
    outline = sheet.outline
    points = [np.asarray(p, dtype=float) for p in outline.points]
    n = len(points)
    moved = list(points)
    inserted: dict[int, list[np.ndarray]] = {}
    bands: list[tuple[list[np.ndarray], str]] = []
    round_ends: list[Cut] = []
    for k, on_side in trims.items():
        a, b = points[k], points[(k + 1) % n]
        run = (b - a) / float(np.linalg.norm(b - a))
        for trim in sorted(on_side, key=lambda t: t.span[0]):
            what = f"The bend of {trim.flange}"
            inward = -stood[trim.flange].out[:2]
            ends = [end for end in (0, 1) if trim.flush(end)]
            if outline.radii and any(outline.radii[(k + end) % n] for end in ends):
                raise RecipeRefused(f"{what} stands on a side of {sheet.id} whose corners are rounded; a bend stands on a side with sharp "
                                    "corners")
            for end in ends:
                corner, neighbour = (k, (k - 1) % n) if end == 0 else ((k + 1) % n, (k + 2) % n)
                side = points[neighbour] - points[corner]
                length = float(np.linalg.norm(side))
                if abs(float(side @ run)) > READ_MM * length:
                    raise RecipeRefused(f"{what} stands on a side of {sheet.id} whose neighbouring sides are not square to it; a bend "
                                        "runs to a corner of a side only where that corner is square")
                if 0 < float(side @ inward) < trim.back + SMALLEST_MM:  # a side running out from it (a notch's) grows instead
                    raise RecipeRefused(f"{what} takes {_mm(trim.back)} back from its side of {sheet.id}, more than the sides beside it "
                                        "are long; a smaller radius or a longer side is drawn")
                moved[corner] = moved[corner] + trim.back * inward
            low, high = a + trim.span[0] * run, a + trim.span[1] * run
            deep, line = trim.back * inward, trim.inset * inward
            first, last = [low, low + deep], [high + deep, high]
            if trim.relief is not None:  # a notch beside each end short of the side's, `width` along it and `depth` into the sheet
                width, depth = trim.relief
                if depth < trim.setback + SMALLEST_MM:
                    raise RecipeRefused(f"The bend reliefs of {trim.flange} are {_mm(depth)} deep, and its bend takes the sheet "
                                        f"{_mm(trim.setback)} back; a relief reaches at least {_mm(SMALLEST_MM)} deeper than its bend")
                side = float(np.linalg.norm(b - a))
                if (not trim.flush(0) and trim.span[0] - width < SMALLEST_MM) or (not trim.flush(1) and trim.span[1] + width > side - SMALLEST_MM):
                    raise RecipeRefused(f"The bend reliefs of {trim.flange}, {_mm(width)} wide beside its ends, run past the ends of its side "
                                        f"of {sheet.id}; a relief stops at least {_mm(SMALLEST_MM)} short of a corner")
                if trim.round_relief and depth - width / 2 < max(trim.setback - READ_MM, SMALLEST_MM):
                    starts = f"so their round ends start {_mm(depth - width / 2)} in"
                    raise RecipeRefused(
                        f"The bend reliefs of {trim.flange} are {_mm(depth)} deep and {_mm(width)} wide, {starts}, and its bend takes the "
                        f"sheet {_mm(trim.setback)} back; a round-ended relief's round starts where its bend ends or past it" if trim.setback
                        else f"The bend reliefs of {trim.flange} are {_mm(depth)} deep and {_mm(width)} wide, {starts} from where its walls "
                        f"meet; a round-ended relief's straight sides reach at least {_mm(SMALLEST_MM)} past that line")
                notch = line + depth * inward
                if trim.round_relief:  # a slot across the side, centred on it: its inner half is the relief
                    turned = math.degrees(math.atan2(float(inward[1]), float(inward[0])))
                    shape = Shape("slot", length_mm=2 * (trim.inset + depth), width_mm=width, angle_degrees=turned)
                    round_ends += [Cut(trim.flange, f"{trim.flange}.relief.{n}", sheet.id, shape, (float(c[0]), float(c[1])), sheet.z)
                                   for n, (c, end) in enumerate(((low - width / 2 * run, 0), (high + width / 2 * run, 1)), start=1)
                                   if not trim.flush(end)]
                else:
                    first = [low - width * run, low - width * run + notch, low + notch, low + deep]
                    last = [high + deep, high + notch, high + width * run + notch, high + width * run]
            if trim.back > 0 or (trim.relief is not None and not trim.round_relief):  # else the side runs on straight under it
                inserted.setdefault(k, []).extend(([] if trim.flush(0) else first) + ([] if trim.flush(1) else last))
            if trim.setback > 0:
                bands.append(([low + line, high + line, high + deep, low + deep], trim.flange))
    corners: list[tuple[float, float]] = []
    radii: list[float] = []
    for k in range(n):
        for point, radius in [(moved[k], outline.radii[k] if outline.radii else 0.0)] + [(p, 0.0) for p in inserted.get(k, [])]:
            corners.append((float(point[0]), float(point[1])))
            radii.append(radius)
    what = f"The outline of {sheet.id}, taken back by its bends,"
    _simple(tuple(corners), what)
    if any(math.dist(corners[k], corners[(k + 1) % len(corners)]) < SMALLEST_MM for k in range(len(corners))):
        raise RecipeRefused(f"{what} has a side shorter than {_mm(SMALLEST_MM)}; a smaller radius or a longer side is drawn")
    kept = tuple(radii) if outline.radii else ()
    _rounded(tuple(corners), kept or (0.0,) * len(corners), what)
    return Sheet(sheet.id, Outline("polygon", points=tuple(corners), radii=kept), sheet.on, sheet.side, sheet.gap_mm, sheet.gap_from,
                 sheet.at), bands, round_ends


def _quad_cut_back(flange: Flange, place: _Stood, trims: dict[int, tuple[float, str]]) -> tuple[np.ndarray, ...]:
    """A flange's quadrilateral with each side a bend stands on taken back by the bend's setback: its own edge by its own bend, its
    other sides by the bends of the flanges standing on them."""
    c0, c1, c2, c3 = (np.asarray(c, dtype=float) for c in place.corners)
    length, height = float(np.linalg.norm(c1 - c0)), float(np.linalg.norm(c3 - c0))
    run, up = (c1 - c0) / length, (c3 - c0) / height
    back = {k: setback for k, (setback, _) in trims.items()}
    if height - back.get(0, 0.0) - back.get(2, 0.0) < SMALLEST_MM or length - back.get(1, 0.0) - back.get(3, 0.0) < SMALLEST_MM:
        raise RecipeRefused(f"The bends of the flange {flange.id} take back more than it is high or long; a smaller radius or a larger "
                            "flange is drawn")
    return (c0 + back.get(0, 0.0) * up + back.get(3, 0.0) * run, c1 + back.get(0, 0.0) * up - back.get(1, 0.0) * run,
            c2 - back.get(2, 0.0) * up - back.get(1, 0.0) * run, c3 - back.get(2, 0.0) * up + back.get(3, 0.0) * run)


def _clear_of_bends(gmsh, recipe: Recipe, bands: dict[str, list[tuple[list[np.ndarray], str]]]) -> None:
    """No cutout lies in the strip of a sheet a bend takes back (`bands`, in each sheet's own axes): there the sheet is the bend, which
    takes no cutout."""
    occ = gmsh.model.occ
    for sheet in recipe.sheets:
        for band, flange in bands.get(sheet.id, []):
            tags = [occ.addPoint(float(x) + sheet.at[0], float(y) + sheet.at[1], sheet.z) for x, y in band]
            strip = occ.addPlaneSurface([occ.addCurveLoop([occ.addLine(tags[i], tags[(i + 1) % 4]) for i in range(4)])])
            for one in (c for c in recipe.cuts if c.sheet == sheet.id):
                tool = _cut_surface(occ, one)
                occ.synchronize()
                reach = _distance(occ, (2, tool), (2, strip))
                occ.remove([(2, tool)], recursive=True)
                if reach < SMALLEST_MM:
                    occ.remove([(2, strip)], recursive=True)
                    occ.synchronize()
                    raise RecipeRefused(f"The cutout {one.feature} lies where the bend of {flange} is drawn; a cutout lies on a flat wall, "
                                        "clear of its bends")
            occ.remove([(2, strip)], recursive=True)
            occ.synchronize()


def _swept_walls(gmsh, swept: Swept) -> tuple[list[_Wall], list[_Join]]:
    """A profile's walls, one a segment, or a tube's: each with its arithmetic area, and the joins between them."""
    occ = gmsh.model.occ
    u, v, axis = (np.asarray(e, dtype=float) for e in FRAMES[swept.along])
    if swept.diameter_mm:
        geometry = ("tube", axis, u, swept.diameter_mm / 2, swept.length_mm)
        return [_Wall(swept.id, "tube", False, math.pi * swept.diameter_mm * swept.length_mm, _wall_surface(occ, geometry), geometry)], []
    closed = swept.move == "tube"
    lines = [swept.section, *swept.branches]
    walls, joins = [], []
    for n, line in enumerate(lines):
        run = swept.spans[n - 1] if n and swept.spans and swept.spans[n - 1] is not None else (0.0, swept.length_mm)
        shift = run[0] * axis  # a branch along part of the length (amendment 21) starts there, its own axes still from the part's start
        points = [a * u + b * v for a, b in line]
        ring = closed or n == 0 and _closes(line)  # a tube, or a profile's section closed round a cell (amendment 18)
        if ring and not closed:
            points = points[:-1]  # its last point is its first
        count = len(points) if ring else len(points) - 1
        first = len(walls)
        for k in range(count):
            start, end = points[k], points[(k + 1) % len(points)]
            geometry = _quad(start + shift, end + shift, (run[1] - run[0]) * axis)
            normal = _side_a(np.cross(end - start, axis) / float(np.linalg.norm(end - start)))
            walls.append(_Wall(f"{swept.id}.{len(walls) + 1}", swept.move, True, float(np.linalg.norm(end - start)) * (run[1] - run[0]),
                               _wall_surface(occ, geometry), geometry, normal=normal, run=f"{swept.id}#{n}" if swept.branches else None,
                               axes=None if closed else _profile_axes(start, end, axis)))
        for k in range(count if ring else count - 1):
            one, two = walls[first + k], walls[first + (k + 1) % count]
            turn = _turn_degrees(points[(k + 1) % len(points)] - points[k], points[(k + 2) % len(points)] - points[(k + 1) % len(points)])
            joins.append(_Join((one.feature, two.feature), _joined(turn), turn))
    if swept.branches:
        arrays = [np.asarray(line, dtype=float) for line in lines]
        tees, splits, _, joined = _tees(arrays, f"The profile {swept.id}", [_polyline(line, f"The profile {swept.id}", closes=n == 0)
                                                                for n, line in enumerate(arrays)])
        for stem, base, planes in tees:
            joins.append(_Join((walls[base].feature, walls[stem].feature), "tee", planes, walls[stem].feature))
        for one, two, kind, angle in joined:  # passing through each other (amendment 20)
            joins.append(_Join((walls[one].feature, walls[two].feature), kind, angle))
        ends = [w.geometry[1][:2] for w in walls]  # each wall's segment of the section, where the sweep starts
        for stem, one, two in splits:  # a wall drawn in two pieces, each joined to the wall standing where they meet (amendment 17)
            meet = ends[one][1]
            leaves = next(end for end in ends[stem] if float(np.linalg.norm(end - meet)) > READ_MM) - meet
            for half, away in ((one, ends[one][0]), (two, ends[two][1])):
                turn = _turn_degrees(meet - away, leaves)
                joins.append(_Join((walls[half].feature, walls[stem].feature), _joined(turn), turn))
    return walls, joins


def _profile_axes(start: np.ndarray, end: np.ndarray, axis: np.ndarray) -> tuple[tuple[float, ...], ...]:
    """A profile's wall's own axes, where its cutouts are placed (ADR-0226 amendment 16): u along the part, the axis it is swept along,
    from where the sweep starts; v across the wall, along its segment of the section running toward +z, else +y, else +x, from the
    end it runs from."""
    run = (end - start) / float(np.linalg.norm(end - start))
    v = _side_a(run)
    origin = start if float(v @ run) > 0 else end
    return tuple(tuple(float(c) + 0.0 for c in a) for a in (origin, axis, v))


def _cut_where_they_meet(gmsh, tags: list[tuple[int, str | None]]) -> list[list[tuple[int, int]]]:
    """The walls cut where they meet, as the file's surfaces share the edges they meet along: all of them at once, except that the
    walls of each polyline of a branched profile are cut only with each other (amendment 15), so that a wall a branch stands on stays
    one surface and the reader finds the tee, as it does in a customer's surface model; the solver cuts them where they meet as it
    meshes. Answers what each wall became, in the order given."""
    occ = gmsh.model.occ
    groups: dict[str | None, list[int]] = {}
    for k, (_, run) in enumerate(tags):
        groups.setdefault(run, []).append(k)
    made: list[list[tuple[int, int]]] = [[] for _ in tags]
    for members in groups.values():
        if len(members) == 1 and len(groups) > 1:
            made[members[0]] = [(2, tags[members[0]][0])]
            continue
        _, pieces = occ.fragment([(2, tags[k][0]) for k in members], [])
        for k, piece in zip(members, pieces, strict=True):
            made[k] = list(piece)
    return made


def _expected_kind(walls: list[_Wall], joins: list[_Join], recipe: Recipe) -> str | None:
    """The kind the reader must name where the description fixes it: one sheet is a plate, a round tube a tube, a rectangle tube a box
    beam; flat walls joined at corners one after another are an angle (two) or a bent strip (more). Anything else is as read."""
    if len(walls) == 1:
        return {"sheet": "plate", "tube": "tube"}.get(walls[0].move)
    if len(recipe.walls) == 1 and not recipe.sheets and isinstance(recipe.walls[0], Swept) and recipe.walls[0].move == "tube":
        return "box beam"
    degree: dict[str, int] = {w.feature: 0 for w in walls}
    for join in joins:
        for one in join.walls:
            degree[one] += 1
    path = len(joins) == len(walls) - 1 and all(d <= 2 for d in degree.values()) and all(j.is_ == "corner" for j in joins)
    if path and all(w.flat for w in walls) and _connected(walls, joins):
        return "angle" if len(walls) == 2 else "bent strip"
    return None


def _connected(walls: list[_Wall], joins: list[_Join]) -> bool:
    return _components(walls, joins) == 1


def _components(walls: list[_Wall], joins: list[_Join]) -> int:
    parent = {w.feature: w.feature for w in walls}

    def root(one: str) -> str:
        while parent[one] != one:
            one = parent[one]
        return one

    for join in joins:
        parent[root(join.walls[0])] = root(join.walls[1])
    return len({root(w.feature) for w in walls})


def _measure(gmsh, recipe: Recipe) -> _Built:
    """The check build (see the module): every outline and cutout measured, each cutout placed, each sheet cut; each wall standing on
    another or swept built where its move puts it; no two walls meeting where no move joins them; the walls cut where they meet, each
    still one surface; and what the reader will find on each."""
    from .part_map import _area_and_centre, _sheet_edges

    occ = gmsh.model.occ
    joins: list[_Join] = []
    moves: dict[str, list[str]] = {}
    bent: set[frozenset[str]] = set()
    if any(isinstance(move, Flange) and _notched(move) for move in recipe.walls):
        drawn, walls, joins, bent = _bent_walls(gmsh, recipe)
    else:
        drawn, walls = recipe, _sheets(gmsh, recipe)
    for move in recipe.walls:
        if isinstance(move, Flange):
            if drawn is not recipe:
                continue
            base = next(w for w in walls if w.feature == move.on)
            walls.append(_flange_wall(gmsh, move, base))
            joins.append(_Join((move.on, move.id), _joined(move.angle_degrees), move.angle_degrees))
        else:
            made, between = _swept_walls(gmsh, move)
            walls += made
            joins += between
            if len(made) > 1 or move.move == "profile":
                moves[move.id] = [w.feature for w in made]
        occ.synchronize()
    _cut_walls(gmsh, recipe, walls, {}, ("flange", "profile") if drawn is recipe else ("profile",))
    _clear_of_stems(gmsh, walls, joins)
    for wall in walls:
        if wall.move != "sheet" and abs(occ.getMass(2, wall.tag) - wall.area) > AREA_SHARE * wall.area:
            raise ShapeError(f"The wall {wall.feature} was not built with its area")
    paired = {frozenset(j.walls) for j in joins} | bent
    boxes = {w.feature: np.asarray(occ.getBoundingBox(2, w.tag)) for w in walls}
    for i, one in enumerate(walls):
        for two in walls[i + 1:]:
            if frozenset((one.feature, two.feature)) in paired or _apart(boxes[one.feature], boxes[two.feature]):
                continue
            if _distance(occ, (2, one.tag), (2, two.tag)) < SMALLEST_MM:
                raise RecipeRefused(f"The walls {one.feature} and {two.feature} meet where no move joins them: walls meet only along the "
                                    "edge a flange stands on or where a section turns")
    if len(walls) > 1:
        pieces = _cut_where_they_meet(gmsh, [(w.tag, w.run) for w in walls])
        occ.synchronize()
        for wall, made in zip(walls, pieces, strict=True):
            surfaces = [t for d, t in made if d == 2]
            if len(surfaces) != 1:
                raise RecipeRefused(f"The wall {wall.feature} is crossed by another wall; walls meet only along their edges")
            wall.tag = surfaces[0]
        if len(gmsh.model.getEntities(2)) != len(walls):
            raise ShapeError("The walls were not built as one surface each")
    for wall in walls:
        area, wall.centre = _area_and_centre(gmsh, wall.tag)  # as the map reads them
        if abs(area - wall.area) > AREA_SHARE * max(wall.area, 1.0):
            raise ShapeError(f"The wall {wall.feature} lost or gained area where the walls were joined")
        edges, holes = _sheet_edges(gmsh, _Tag(wall.tag))
        wall.edges, wall.holes = [e for e, _ in edges], holes
        for edge, _ in edges:
            middle = _middle(gmsh, edge["curves"][0])
            for notch in wall.notches:
                if abs(middle[2] - notch.z) <= READ_MM and _on_boundary(notch, middle) <= READ_MM:
                    wall.notch_of_edge[edge["id"]] = notch.feature
        for hole in holes:
            middle = _middle(gmsh, hole["curves"][0])
            owners = [c for c in wall.holes_cut if _on_boundary(c, middle) <= READ_MM]
            if len(owners) != 1:
                raise ShapeError(f"A hole of the wall {wall.feature} is not one of its cutouts")
            wall.cut_of_hole[hole["id"]] = owners[0]
        if len(holes) != len(wall.holes_cut) or len({c.feature for c in wall.cut_of_hole.values()}) != len(wall.holes_cut):
            raise ShapeError(f"The wall {wall.feature} was not built with a hole for each cutout inside it")
        if any(notch.feature not in wall.notch_of_edge.values() for notch in wall.notches):
            raise ShapeError(f"A notch of the sheet {wall.feature} changed no edge of it")
        wall.edge_names = _edge_names(wall, {e["id"]: [_middle(gmsh, c) for c in e["curves"]] for e, _ in edges})
    return _Built(walls, joins, moves, _expected_kind(walls, joins, recipe), {s.id: s for s in recipe.sheets if s.on is not None}, drawn)


def _nearest_side(corners: list[np.ndarray], p: np.ndarray, closed: bool = True) -> tuple[int, float]:
    """The side of a polyline nearest a point (counted from 0) and how far along it the point lies."""
    count = len(corners) if closed else len(corners) - 1
    k = min(range(count), key=lambda i: _segment_distance(p, corners[i], corners[(i + 1) % len(corners)]))
    a, b = corners[k], corners[(k + 1) % len(corners)]
    return k, float((p - a) @ (b - a))


def _cut_part(shape: Shape, q: np.ndarray) -> tuple[str, float]:
    """Which part of a cutout's boundary a point of it lies on, by the cutout's own arithmetic (q from its centre)."""
    if shape.is_ == "round":
        return "arc", math.atan2(q[1], q[0])
    if shape.is_ == "slot":
        angle = math.radians(shape.angle_degrees)
        d = np.array([math.cos(angle), math.sin(angle)])
        n = np.array([-d[1], d[0]])
        along, straight = float(q @ d), (shape.length_mm - shape.width_mm) / 2
        if abs(along) < straight - READ_MM:
            return ("side.1" if q @ n > 0 else "side.2"), along
        return ("end.1" if along > 0 else "end.2"), float(q @ n)
    if shape.rounded:
        part, along, _ = _round_part(_rounded(shape.corners, shape.radii), q)
        return part, along
    k, along = _nearest_side([np.asarray(c, dtype=float) for c in shape.corners], q)
    return f"side.{k + 1}", along


def _outline_part(outline: Outline, p: np.ndarray) -> tuple[str, float]:
    """Which part of a sheet's outline a point of it lies on: a side of a rectangle or a polygon, a circle's rim, an airfoil's upper or
    lower surface or its open trailing edge."""
    if outline.rounded:
        part, along, _ = _round_part(_rounded(outline.points, outline.radii), p)
        return part, along
    if outline.is_ in ("rectangle", "polygon"):
        k, along = _nearest_side([np.asarray(c, dtype=float) for c in outline.points], p)
        return f"side.{k + 1}", along
    if outline.is_ == "circle":
        return "rim", math.atan2(p[1], p[0])
    chord = outline.chord_mm
    if outline.upper[-1] != outline.lower[-1]:  # the open trailing edge: a straight line from the upper surface's end to the lower's
        a, b = np.array(outline.upper[-1]) * chord, np.array(outline.lower[-1]) * chord
        t = float(np.clip((p[:2] - a) @ (b - a) / float((b - a) @ (b - a)), 0.0, 1.0))
        if float(np.linalg.norm(p[:2] - a - t * (b - a))) <= READ_MM * max(1.0, chord):
            return "trailing", float(p[1])
    # the camber line parts the surfaces: a cambered NACA airfoil's upper surface reaches ahead of the nose, where it is the only one
    x = float(np.clip(p[0] / chord, 0.0, 1.0))
    if outline.naca is not None:
        from anisotropy_engine.wing.airfoil import Airfoil

        mean = Airfoil(name=f"NACA {outline.naca}", naca=outline.naca).camber_height(x) * chord
    else:
        mean = (np.interp(x, *np.array(outline.upper).T) + np.interp(x, *np.array(outline.lower).T)) / 2 * chord
    return ("upper" if p[1] > mean else "lower"), float(p[0])


def _edge_names(wall: _Wall, middles: dict[str, list[np.ndarray]]) -> dict[str, str]:
    """Each edge of a wall named by what its moves make of it (see `Drawn`). An edge of several curves is named by each of its curves'
    parts, joined by "+"; a part cut in several edges is named with /1, /2, ... in order along it."""
    found: dict[str, tuple[str, float]] = {}
    for edge, points in middles.items():
        parts: list[tuple[str, float]] = []
        for middle in points:
            if wall.move == "sheet":
                notch = next((n for n in wall.notches if _on_boundary(n, middle) <= READ_MM), None)
                if notch is not None:
                    part, along = _cut_part(notch.shape, middle[:2] - np.asarray(notch.at, dtype=float))
                    parts.append((f"{notch.feature}:{part}", along))
                else:
                    parts.append(_outline_part(wall.outline, middle[:2] - wall.offset[:2]))
            elif wall.geometry[0] == "quad":
                k, along = _nearest_side([np.asarray(c, dtype=float) for c in wall.geometry[1]], middle)
                parts.append((f"side.{k + 1}", along))
            elif wall.geometry[0] == "bend":  # named as the flat quadrilateral it is rolled from: side.1 on the wall it stands on
                _, first, _, then, way, _, _ = wall.geometry
                run = way / float(np.linalg.norm(way))
                along = float((middle - first) @ run)
                off = [float(np.linalg.norm((middle - p) - float((middle - p) @ run) * run)) for p in (first, then)]
                name = ("side.1" if off[0] <= READ_MM else "side.3" if off[1] <= READ_MM
                        else "side.4" if abs(along) <= READ_MM else "side.2")
                parts.append((name, along))
            else:
                _, axis, _, _, length = wall.geometry
                along = float(middle @ axis)
                parts.append(("start" if abs(along) <= READ_MM else "end" if abs(along - length) <= READ_MM else "seam", 0.0))
        found[edge] = ("+".join(sorted({name for name, _ in parts})), min(along for _, along in parts))
    named: dict[str, str] = {}
    for base in {name for name, _ in found.values()}:
        same = sorted((along, edge) for edge, (name, along) in found.items() if name == base)
        for k, (_, edge) in enumerate(same, start=1):
            named[edge] = base if len(same) == 1 else f"{base}/{k}"
    return named


def _wall_box(wall: _Wall) -> tuple[np.ndarray, np.ndarray]:
    """A wall's box in the part's axes by its moves' own arithmetic: a sheet's outline (a notch does not change it), a quadrilateral's
    corners, a round tube's circle swept along its axis."""
    if wall.move == "sheet":
        outline = wall.outline
        if outline.is_ == "airfoil":
            corners = np.array(outline.upper + outline.lower) * outline.chord_mm  # a cambered NACA one reaches past 0 and the chord
        elif outline.rounded and outline.is_ == "polygon":  # a rectangle's sides each keep a straight part: its box is its corners'
            corners = np.vstack(_round_extent(_rounded(outline.points, outline.radii)))
        else:
            corners = np.asarray(outline.points, dtype=float)
        low, high = corners.min(axis=0), corners.max(axis=0)
        return np.array([low[0], low[1], 0.0]) + wall.offset, np.array([high[0], high[1], 0.0]) + wall.offset
    if wall.geometry[0] == "quad":
        corners = np.asarray(wall.geometry[1], dtype=float)
        return corners.min(axis=0), corners.max(axis=0)
    if wall.geometry[0] == "bend":  # the arc's own box (its ends and wherever it turns back on an axis), swept along the edge
        _, first, centre, then, way, radius, turn = wall.geometry
        one = (first - centre) / radius
        two = ((then - centre) / radius - math.cos(turn) * one) / math.sin(turn)
        points = [first, then]
        for axis in range(3):
            at = math.atan2(two[axis], one[axis])
            points += [centre + radius * (math.cos(a) * one + math.sin(a) * two) for a in (at, at + math.pi, at - math.pi)
                       if 0.0 <= a <= turn]
        found = np.asarray(points, dtype=float)
        low, high = found.min(axis=0), found.max(axis=0)
        return np.minimum(low, low + way), np.maximum(high, high + way)
    _, axis, _, radius, length = wall.geometry
    across = radius * (1.0 - np.abs(axis))
    return -across, across + length * axis


@dataclass
class _Tag:
    tag: int


def _middle(gmsh, curve: int) -> np.ndarray:
    low, high = gmsh.model.getParametrizationBounds(1, curve)
    return np.asarray(gmsh.model.getValue(1, curve, [(low[0] + high[0]) / 2]), dtype=float)


def _build(gmsh, recipe: Recipe, built: _Built) -> None:
    """The shape alone: each sheet in the order v1 builds its panel (its outline, its cutouts, the outline cut by them), then every
    other wall as the check build placed it, and all of them cut where they meet."""
    occ = gmsh.model.occ
    for sheet in recipe.sheets:
        outline, _ = _sheet_surface(occ, sheet)
        tools = [(2, _cut_surface(occ, cut)) for cut in recipe.cuts if cut.sheet == sheet.id]
        if tools:
            occ.cut([(2, outline)], tools)
    runs: dict[int, str] = {}
    for wall in built.walls:
        if wall.move != "sheet":
            surface = _wall_surface(occ, wall.geometry)
            if wall.holes_cut:
                made, _ = occ.cut([(2, surface)], [(2, _cut_surface(occ, cut)) for cut in wall.holes_cut])
                surface = next(t for d, t in made if d == 2)
            if wall.run is not None:
                runs[surface] = wall.run
    occ.synchronize()
    if len(built.walls) > 1 and runs:
        _cut_where_they_meet(gmsh, [(tag, runs.get(tag)) for _, tag in gmsh.model.getEntities(2)])
        occ.synchronize()
    elif len(built.walls) > 1:
        occ.fragment(gmsh.model.getEntities(2), [])
        occ.synchronize()


def _close(a: Any, b: Any, tolerance: float) -> bool:
    return float(np.max(np.abs(np.asarray(a, dtype=float) - np.asarray(b, dtype=float)))) <= tolerance


def _read_back(mapped: dict, built: _Built) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, str]], dict[str, list[list[float]]]]:
    """The map read from the file checked against what was built; the features, and each wall's edge names and box by the map's ids.
    `ShapeError` says the first thing that differs."""
    walls = mapped["walls"]
    # The kernel writes each surface of a surface model on its own, so each wall is a body of the file; how they join is read from
    # where they meet (`part_map._seams`), as in any surface model a customer brings.
    if len(walls) != len(built.walls) or len(mapped["bodies"]) != len(built.walls):
        raise ShapeError(f"The file was read as {len(walls)} walls in {len(mapped['bodies'])} bodies, and {len(built.walls)} walls were "
                         "drawn")
    if mapped["body_joins"]:
        raise ShapeError("The file was read with bodies touching, and none was drawn touching another")
    features: dict[str, dict[str, Any]] = {}
    wall_of: dict[str, str] = {}
    names: dict[str, dict[str, str]] = {}
    boxes: dict[str, list[list[float]]] = {}
    for one in built.walls:
        found = [w for w in walls if w["id"] not in wall_of.values() and _close(w["centre_mm"], one.centre, READ_MM)]
        if len(found) > 1:  # walls centred at one place (a blade through the middle of a skin, amendment 20): told apart by area,
            found = [w for w in found if abs(w["area_mm2"] - one.area) <= READ_MM * max(1.0, math.sqrt(one.area)) * 4]
        if len(found) > 1 and one.normal is not None:  # then by facing
            found = [w for w in found if abs(abs(float(np.asarray(w.get("normal") or [0, 0, 0], dtype=float) @ one.normal)) - 1) <= 1e-6]
        if len(found) != 1:
            raise ShapeError(f"The wall {one.feature} was not read back from the file where it was drawn")
        wall = found[0]
        wall_of[one.feature] = wall["id"]
        what = f"The wall {one.feature} read back"
        if wall["drawn_as"] != "mid-surface" or ((wall["shape"] or {}).get("is") == "flat") != one.flat:
            raise ShapeError(f"{what} is not the {'flat' if one.flat else 'curved'} surface drawn")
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
        names[wall["id"]] = {edge_of[e]: name for e, name in one.edge_names.items()}
        boxes[wall["id"]] = [[float(v) for v in corner] for corner in _wall_box(one)]
        hole_of: dict[str, dict] = {}
        for hole in one.holes:
            same = [h for h in wall["holes"] if h["is"] == hole["is"] and _close(h["centre_mm"], hole["centre_mm"], READ_MM)
                    and _close(h.get("diameter_mm", h.get("size_mm")), hole.get("diameter_mm", hole.get("size_mm")), READ_MM)]
            if len(same) != 1:
                raise ShapeError(f"{what}: the hole of {one.cut_of_hole[hole['id']].feature} was not read as it was drawn")
            hole_of[hole["id"]] = same[0]
        features[one.feature] = {"is": "wall", "wall": wall["id"], "centre_mm": wall["centre_mm"]}
        for hole_id, cut in one.cut_of_hole.items():
            read = hole_of[hole_id]
            features[cut.feature] = {"is": "hole", "wall": wall["id"], "hole": read["id"], "centre_mm": read["centre_mm"]}
        for notch in one.notches:
            edges = sorted((edge_of[e] for e, f in one.notch_of_edge.items() if f == notch.feature), key=lambda e: int(e[1:]))
            features[notch.feature] = {"is": "notch", "wall": wall["id"], "edges": edges, "centre_mm": [*map(float, notch.at), notch.z]}
    for move, made in built.moves.items():
        features[move] = {"is": "walls", "walls": [wall_of[f] for f in made]}
    for one in built.walls:
        sheet = built.laid.get(one.feature)
        if sheet is not None:  # what the setup bonds the two walls by (ADR-0204), and the sizes the layup stage sets the gap through
            area, box = one.overlap
            features[one.feature]["laid_on"] = {"wall": wall_of[sheet.on], "sheet": sheet.on, "side": sheet.side, "gap_mm": sheet.gap_mm,
                                                "gap_from": copy.deepcopy(sheet.gap_from), "overlap_mm2": area, "overlap_box_mm": box}
    read = {frozenset((j["wall"], j["with"])): j for j in mapped["wall_joins"]}
    drawn = {frozenset((wall_of[j.walls[0]], wall_of[j.walls[1]])): j for j in built.joins}
    if set(read) != set(drawn):
        extra = sorted(" and ".join(sorted(pair)) for pair in set(read) - set(drawn))
        missing = sorted(" and ".join(sorted(pair)) for pair in set(drawn) - set(read))
        raise ShapeError("The file was read with other joins than were drawn" + (f": {', '.join(extra)} joined" if extra else "")
                         + (f"; {', '.join(missing)} not joined" if missing else ""))
    for pair, join in drawn.items():
        found = read[pair]
        if found["is"] != join.is_ or abs(found["angle_degrees"] - join.angle_degrees) > 0.01:
            raise ShapeError(f"The walls {join.walls[0]} and {join.walls[1]} were read joined as a {found['is']} at "
                             f"{found['angle_degrees']:g} degrees, and were drawn as a {join.is_} at {join.angle_degrees:.6g}")
        if join.stem is not None and found.get("stem") != wall_of[join.stem]:
            raise ShapeError(f"The walls {join.walls[0]} and {join.walls[1]} were read as a tee whose stem is not {join.stem}")
    if built.kind is not None and mapped["kind"]["is"] != built.kind:
        raise ShapeError(f"The part was read back as a {mapped['kind']['is']}, and was drawn as a {built.kind}")
    return features, names, boxes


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
                _build(gmsh, built.drawn or recipe, built)
                if len(gmsh.model.getEntities(2)) != len(built.walls):
                    raise ShapeError("The part was not built as one surface for each wall")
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
        features, names, boxes = _read_back(mapped, built)
    except BaseException:
        step_path.unlink(missing_ok=True)
        raise
    webs = {features[wall.feature]["wall"]: {"least_mm": round(wall.web[0], 6), "between": [wall.web[1], wall.web[2]]}
            for wall in built.walls if wall.web is not None and features.get(wall.feature, {}).get("is") == "wall"}
    return Drawn(step_path, mapped, drawing, features, names, boxes, webs)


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
    bodies, walls (each matched by its centre: its shape, area, size, plane, edges and holes, each edge and hole matched by its centre and
    compared by its length or size), joins
    and kind. `motion` {"rotation": 3 x 3, "shift_mm": [x, y, z]} is applied to map_b's places and directions first (a file drawn
    elsewhere, turned or mirrored); without it they are compared where they lie. The answer's differences say each one in a sentence,
    with sizes in millimetres; none when the parts are the same."""
    differences, _ = _compared(map_a, map_b, tolerance_mm, motion, angle_degrees)
    return not differences, differences


def paired_parts(map_a: dict[str, Any], map_b: dict[str, Any], tolerance_mm: float, motion: dict[str, Any] | None = None,
                 angle_degrees: float = 0.5) -> dict[str, dict] | None:
    """What each wall, edge and hole of map_b is in map_a, when the two read the same part (`same_part`, which pairs them so: each wall
    by its centre, each edge and hole of it by theirs): {"walls": {b wall: a wall}, "edges": {(b wall, b edge): (a wall, a edge)},
    "holes": {(b wall, b hole): (a wall, a hole)}}; None when they are not the same part. A setup stated on map_b names its walls,
    edges and holes by map_b's ids: these say them in map_a's (ADR-0226 amendment 1)."""
    differences, pairs = _compared(map_a, map_b, tolerance_mm, motion, angle_degrees)
    return None if differences else pairs


def _compared(map_a: dict[str, Any], map_b: dict[str, Any], tolerance_mm: float, motion: dict[str, Any] | None,
              angle_degrees: float) -> tuple[list[str], dict[str, dict]]:
    tolerance = _number(tolerance_mm, "The tolerance")
    if tolerance <= 0:
        raise RecipeRefused("The tolerance is more than nothing")
    rotation, shift = _moved(motion)
    place = lambda p: rotation @ np.asarray(p, dtype=float) + shift  # noqa: E731
    differences: list[str] = []
    walls_a, walls_b = map_a.get("walls") or [], map_b.get("walls") or []
    # Solids are compared by their count; surfaces by their walls and joins alone, since one file stitches the surfaces it shares
    # edges between into one body and another writes each on its own, and the shape is the same.
    solids_a = [b for b in map_a.get("bodies") or [] if b.get("is") != "surfaces"]
    solids_b = [b for b in map_b.get("bodies") or [] if b.get("is") != "surfaces"]
    if len(solids_a) != len(solids_b):
        differences.append(f"{len(solids_a)} solid bodies against {len(solids_b)}")
    if len(walls_a) != len(walls_b):
        differences.append(f"{len(walls_a)} walls against {len(walls_b)}")
    match: dict[str, str] = {}
    paired: dict[str, dict] = {"walls": {}, "edges": {}, "holes": {}, "edge_runs": {}}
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
        paired["walls"][other["id"]] = wall["id"]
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
        # Each edge is matched as each hole is, by its centre, and compared by its length: a count alone passes a rib turned end
        # for end in its own plane, whose walls and holes can all lie where the other's do.
        edges_b = list(other.get("edges") or [])
        left_a: list[dict] = []
        for edge in wall.get("edges") or []:
            near_edge = min(edges_b, key=lambda e: float(np.linalg.norm(place(e["centre_mm"]) - np.asarray(edge["centre_mm"]))),
                            default=None)
            if near_edge is None or float(np.linalg.norm(place(near_edge["centre_mm"]) - np.asarray(edge["centre_mm"]))) > tolerance:
                left_a.append(edge)
                continue
            edges_b.remove(near_edge)
            paired["edges"][(other["id"], near_edge["id"])] = (wall["id"], edge["id"])
            if abs(edge["length_mm"] - near_edge["length_mm"]) > tolerance:
                differences.append(f"{what}'s edge {edge['id']} is {_mm(edge['length_mm'])} long against {_mm(near_edge['length_mm'])}")
        # An outline cut into edges at other places (one curve round an airfoil's nose against two, a straight side in two pieces) is
        # the same outline: what is left on each side is taken in runs of edges that follow one another round it, and a run is matched
        # to the other's as one edge is, by the centre and length of the run as a whole (ADR-0226 amendment 9).
        if left_a and edges_b:
            for run_a, run_b in _runs_matched(wall, left_a, other, edges_b, place, tolerance):
                left_a = [e for e in left_a if e not in run_a]
                edges_b = [e for e in edges_b if e not in run_b]
                paired["edge_runs"][(other["id"], tuple(e["id"] for e in run_b))] = (wall["id"], tuple(e["id"] for e in run_a))
        if (left_a or edges_b) and len(wall.get("edges") or []) != len(other.get("edges") or []):
            differences.append(f"{what} has {len(wall['edges'])} edges against {len(other['edges'])}")
        for edge in left_a:
            differences.append(f"{what}'s edge {edge['id']} at {_where(edge['centre_mm'])} has no edge of the other part there")
        for edge in edges_b:
            differences.append(f"{what} has no edge at {_where(place(edge['centre_mm']))}, where the other has {edge['id']}")
        holes_b = list(other.get("holes") or [])
        for hole in wall.get("holes") or []:
            near_hole = sorted(holes_b, key=lambda h: float(np.linalg.norm(place(h["centre_mm"]) - np.asarray(hole["centre_mm"]))))
            if not near_hole or float(np.linalg.norm(place(near_hole[0]["centre_mm"]) - np.asarray(hole["centre_mm"]))) > tolerance:
                differences.append(f"{what}'s hole {hole['id']} at {_where(hole['centre_mm'])} has no hole of the other part there")
                continue
            found = near_hole[0]
            holes_b.remove(found)
            paired["holes"][(other["id"], found["id"])] = (wall["id"], hole["id"])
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
    return differences, paired


def _runs_matched(wall_a: dict, left_a: list[dict], wall_b: dict, left_b: list[dict], place, tolerance: float) -> list[tuple[list[dict], list[dict]]]:
    """The runs of the edges left on each wall that are one another's (`_compared`): each run edges that follow one another round
    the wall's outline, one at least of the pair more than one edge, the two with their centres (the centre of the run's length)
    within `tolerance` and their lengths within it. None is matched when a wall's outline does not name every edge left."""
    runs_a, runs_b = _edge_runs(wall_a, left_a), _edge_runs(wall_b, left_b)
    if runs_a is None or runs_b is None:
        return []

    def measured(run: list[dict]) -> tuple[float, np.ndarray]:
        length = sum(float(edge["length_mm"]) for edge in run)
        return length, sum(float(edge["length_mm"]) * np.asarray(edge["centre_mm"], dtype=float) for edge in run) / length

    found = []
    free = list(runs_b)
    for run in runs_a:
        length, centre = measured(run)
        for other in free:
            other_length, other_centre = measured(other)
            if (len(run) > 1 or len(other) > 1) and abs(length - other_length) <= tolerance \
                    and float(np.linalg.norm(place(other_centre) - centre)) <= tolerance:
                found.append((run, other))
                free.remove(other)
                break
    return found


def _edge_runs(wall: dict, left: list[dict]) -> list[list[dict]] | None:
    """The edges `left` of a wall in runs of edges that follow one another round its outline (the outer loop of `loops`), one run
    of them all when the whole outline is left; None when the wall states no outline, or one that does not name each edge once. A
    piece that names no edge (a solid's mid-surface along a bend, `as_mid_surface`) ends a run, as an edge not left does."""
    outline = next((loop for loop in wall.get("loops") or [] if loop.get("is") == "outline"), None)
    if outline is None:
        return None
    order: list[str | None] = []
    for piece in outline.get("pieces") or []:
        edge = piece.get("edge")
        if not order or order[-1] != edge:
            order.append(edge)
    if len(order) > 1 and order[0] == order[-1]:
        order.pop()
    by_id = {edge["id"]: edge for edge in left}
    named = [edge for edge in order if edge is not None]
    if len(set(named)) != len(named) or not set(by_id) <= set(named):
        return None
    start = next((n for n, edge in enumerate(order) if edge not in by_id), None)
    if start is None:
        return [[by_id[edge] for edge in order]]
    runs: list[list[dict]] = [[]]
    for edge in order[start:] + order[:start]:
        if edge in by_id:
            runs[-1].append(by_id[edge])
        elif runs[-1]:
            runs.append([])
    return [run for run in runs if run]


def as_mid_surface(part_map: dict[str, Any]) -> dict[str, Any]:
    """A map as its walls' mid-surfaces read it (ADR-0226): each flat solid wall of one thickness with its holes' centres moved from
    the face they were measured on to its mid-surface, and a body made of such walls alone said to be surfaces. A body of flat walls
    joined by bends (a bent sheet, amendment 5) is carried to its mid-surfaces whole (`_mid_bends`): each bend as the cylinder at the
    middle of its thickness, tangent to its two walls' mid-surfaces, and each wall's edges as a surface model's are, one a piece of its
    outline, those along a bend meeting it. A description draws a sheet at its mid-surface, and the layup gives its thickness: this is
    the map that drawing is compared with, by a part's rebuild (`part_rebuild`) and by its match to a design (`part_fit.match_design`).
    A body of flat walls meeting sharp (machined, welded or extruded: a T, an I, an angle, a box) is carried whole too (`_mid_sharp`,
    amendment 19): each wall's side at a join carried to the other wall's mid-surface, as a surface model drawn sharp meets there.
    A cross (amendment 22: a blade through a skin, the solid's four walls meeting round the block they share) is carried so too, the
    two pieces of the skin and of the blade each joined smoothly where they meet, as a surface model drawn in four pieces is.
    A wall that is not flat or not of one thickness, and its body, are left as they are."""
    out = copy.deepcopy(part_map)
    moved: set[str] = set()
    for wall in out.get("walls") or []:
        if wall.get("drawn_as") != "solid" or (wall.get("shape") or {}).get("is") != "flat" or wall.get("constant_thickness") is not True:
            continue
        normal = np.asarray(wall["normal"], dtype=float)
        centre = np.asarray(wall["centre_mm"], dtype=float)
        for hole in wall.get("holes") or []:
            at = np.asarray(hole["centre_mm"], dtype=float)
            hole["centre_mm"] = [round(float(v), 6) + 0.0 for v in at - float((at - centre) @ normal) * normal]
        wall["drawn_as"] = "mid-surface"
        moved.add(wall["id"])
    by_id = {wall.get("id"): wall for wall in out.get("walls") or []}
    for body in out.get("bodies") or []:
        if body.get("is") == "walls" and body.get("walls") and set(body["walls"]) <= moved:
            walls = {ident: by_id[ident] for ident in body["walls"] if ident in by_id}
            joins = [j for j in out.get("wall_joins") or [] if j.get("wall") in walls and j.get("with") in walls]
            added = [] if len(walls) == 1 and not joins else _mid_sharp(walls, joins) if len(walls) == len(body["walls"]) else None
            if added is not None:
                body["is"] = "surfaces"
                out["wall_joins"] = (out.get("wall_joins") or []) + added
                for join in added:  # the pieces of a cross's skin, and of its blade, joined where they meet
                    for one, two in ((join["wall"], join["with"]), (join["with"], join["wall"])):
                        walls[one]["joins"] = sorted({*(walls[one].get("joins") or []), two}, key=lambda w: int(w[1:]) if w[1:].isdigit() else 0)
            else:  # walls of a solid that meet some other way: left a solid, its holes alone carried
                for ident in walls:
                    walls[ident]["drawn_as"] = "solid"
        elif body.get("is") == "walls" and body.get("walls") and set(body["walls"]) & moved:
            walls = {ident: by_id[ident] for ident in body["walls"] if ident in by_id}
            joins = [j for j in out.get("wall_joins") or [] if j.get("wall") in walls and j.get("with") in walls]
            if len(walls) == len(body["walls"]) and _mid_bends(walls, joins, moved):
                body["is"] = "surfaces"
    return out


SHARP_MM = 1e-3  # a solid wall's side lies at another's face when within half that wall's thickness and this of its mid-surface


def _mid_sharp(walls: dict[str, dict], joins: list[dict]) -> list[dict] | None:
    """A solid's flat walls of one thickness (already at their mid-surfaces, `as_mid_surface`) that meet sharp, carried to where their
    mid-surfaces meet, in place (ADR-0226 amendment 19), and the joins to add (a cross's); None, with nothing changed, unless every
    join is a corner and each is read so. At each join a wall's side along it that lies at the other wall (within half the other's
    thickness of its mid-surface: at its face) is carried to the other's mid-surface, along the wall's own plane. Where only one
    wall's side lies at the other, that wall stands on the other inside its outline: a tee, the wall its stem (a web on a flange).
    Where each wall's side lies at the other, the two turn a corner (the leg of an angle, a box's corner, whichever wall the file gave
    the corner's block to). Each wall's area, centre, size and edges are then those of its outline carried; a side carried is an
    edge that meets the other wall. Amendment 22, a cross: a blade through a skin is four walls in a solid, the skin's two pieces
    and the blade's two each ending at the block all four share, each piece's side there at both pieces of the other. Such a side is
    carried once, to the plane the two pieces share, and the two pieces of each are joined smoothly along it, as a surface model
    drawn in four pieces is; a side at two walls that share no plane (three walls meeting at one line) is not carried."""
    def outline_of(wall: dict) -> list[dict] | None:
        loop = next((lp for lp in wall.get("loops") or [] if lp.get("is") == "outline"), None)
        pieces = (loop or {}).get("pieces") or []
        return pieces if pieces and all(pc.get("is") == "line" for pc in pieces) else None

    outlines = {ident: outline_of(wall) for ident, wall in walls.items()}
    if not joins or any(o is None for o in outlines.values()) or any(j.get("is") != "corner" for j in joins):
        return None
    if any(loop.get("is") == "hole" and loop.get("hole") not in {h.get("id") for h in wall.get("holes") or []}
           for wall in walls.values() for loop in wall.get("loops") or []):
        return None  # a loop no hole of the wall bounds: its outline not read as its own
    plane = {ident: (np.asarray(w["normal"], dtype=float), np.asarray(w["centre_mm"], dtype=float)) for ident, w in walls.items()}

    def side_at(ident: str, other: str, line: np.ndarray) -> int | None:
        normal, centre = plane[other]
        reach = float(walls[other]["thickness_mm"]) / 2 + SHARP_MM
        found = []
        for k, piece in enumerate(outlines[ident]):
            a, b = np.asarray(piece["from_mm"], dtype=float), np.asarray(piece["to_mm"], dtype=float)
            if abs(float((b - a) @ line)) < math.cos(math.radians(0.1)) * float(np.linalg.norm(b - a)):
                continue
            off = max(abs(float((a - centre) @ normal)), abs(float((b - centre) @ normal)))
            if off <= reach:
                found.append((off, k))
        return min(found)[1] if len(found) == 1 else None

    moves: list[tuple[str, int, str]] = []  # (wall, its outline piece, the wall it is carried to)
    read: list[tuple[dict, str | None]] = []
    for join in joins:
        one, two = join["wall"], join["with"]
        line = np.cross(plane[one][0], plane[two][0])
        if float(np.linalg.norm(line)) < 1e-9:
            return None
        line = line / np.linalg.norm(line)
        at_one, at_two = side_at(one, two, line), side_at(two, one, line)
        if at_one is None and at_two is None:
            return None
        moves += [(one, at_one, two)] if at_one is not None else []
        moves += [(two, at_two, one)] if at_two is not None else []
        read.append((join, None if at_one is not None and at_two is not None else one if at_one is not None else two))
    targets: dict[tuple[str, int], list[str]] = {}
    for ident, k, other in moves:
        targets.setdefault((ident, k), []).append(other)
    crossed = _crossed(targets, plane)
    if crossed is None:
        return None  # one side at two walls that are not the two pieces of a wall through it: three meeting at one line
    if {(ident, (k + step) % len(outlines[ident])) for ident, k in targets for step in (-1, 1)} & set(targets):
        return None  # two sides of a wall next to each other both carried: a wall between two walls along one end
    carried: list[tuple[str, int, list[float], list[float]]] = []
    for (ident, k), (other, *_) in targets.items():
        pieces = outlines[ident]
        normal, centre = plane[other]
        a, b = (np.asarray(pieces[k][key], dtype=float) for key in ("from_mm", "to_mm"))
        way = np.cross(plane[ident][0], b - a)
        way = way / np.linalg.norm(way)
        if abs(float(way @ normal)) < 1e-6:
            return None
        ends = [at - float((at - centre) @ normal) / float(way @ normal) * way for at in (a, b)]
        carried.append((ident, k, *([round(float(v), 9) + 0.0 for v in at] for at in ends)))
    for ident, k, start, end in carried:  # each side carried, and the sides beside it to its new ends
        pieces = outlines[ident]
        pieces[k]["from_mm"] = pieces[k - 1]["to_mm"] = start
        pieces[k]["to_mm"] = pieces[(k + 1) % len(pieces)]["from_mm"] = end

    for ident, wall in walls.items():  # each wall's area and centre: its outline's, less its holes'
        along = np.asarray(wall["along"], dtype=float)
        across = np.cross(plane[ident][0], along)
        origin = np.asarray(outlines[ident][0]["from_mm"], dtype=float)
        area, moment = 0.0, np.zeros(2)
        for loop in wall.get("loops") or []:
            loop_area, loop_mid = _loop_measure(loop.get("pieces") or [], origin, along, across, plane[ident][0])
            sign = 1.0 if loop.get("is") == "outline" else -1.0
            area += sign * loop_area
            moment += sign * loop_area * loop_mid
        points = [np.asarray(pc["from_mm"], dtype=float) for pc in outlines[ident]]
        wall["area_mm2"] = round(area, 6) + 0.0
        wall["centre_mm"] = [round(float(v), 6) + 0.0 for v in origin + moment[0] / area * along + moment[1] / area * across]
        wall["size_mm"] = [round(float(np.ptp([p @ axis for p in points])), 6) + 0.0 for axis in (along, across)]
    for ident, wall in walls.items():
        edges = {edge["id"]: edge for edge in wall.get("edges") or []}
        meets = {k: sorted({*others, *crossed.get(ident, ())}, key=lambda w: int(w[1:]) if w[1:].isdigit() else 0)
                 for (wall_id, k), others in targets.items() if wall_id == ident}
        for k, piece in enumerate(outlines[ident]):
            a, b = np.asarray(piece["from_mm"], dtype=float), np.asarray(piece["to_mm"], dtype=float)
            if piece.get("edge") not in edges:
                number = 1 + max((int(e[1:]) for e in edges if e[1:].isdigit()), default=0)
                piece["edge"] = f"E{number}"
                edges[piece["edge"]] = {"id": piece["edge"]}
            edge = edges[piece["edge"]]
            edge["length_mm"] = round(float(np.linalg.norm(b - a)), 6) + 0.0
            edge["centre_mm"] = [round(float(v), 6) + 0.0 for v in (a + b) / 2]
            edge["meets"] = meets.get(k, [])
        wall["edges"] = sorted(edges.values(), key=lambda e: int(e["id"][1:]) if e["id"][1:].isdigit() else 0)
    for join, stem in read:
        join["is"] = "tee" if stem else "corner"
        if stem:
            join["stem"] = stem
        owner, other = (stem, join["with"] if stem == join["wall"] else join["wall"]) if stem else (join["wall"], join["with"])
        side = next(outlines[ident][k] for ident, k, to in moves if ident == owner and to == other)
        join["length_mm"] = round(float(np.linalg.norm(np.asarray(side["to_mm"]) - np.asarray(side["from_mm"]))), 6) + 0.0
    added = []
    for one, two in sorted({tuple(sorted((ident, *partner), key=lambda w: int(w[1:]) if w[1:].isdigit() else 0))
                            for ident, partner in crossed.items()}):
        side = next(outlines[one][k] for ident, k in targets if ident == one)
        added.append({"wall": one, "with": two, "angle_degrees": 0.0, "is": "smooth",
                      "length_mm": round(float(np.linalg.norm(np.asarray(side["to_mm"]) - np.asarray(side["from_mm"]))), 6) + 0.0})
    return added


def _crossed(targets: dict[tuple[str, int], list[str]], plane: dict[str, tuple[np.ndarray, np.ndarray]]) -> dict[str, tuple[str]] | None:
    """For each wall a side of which lies at two walls (`_mid_sharp`'s sides found at other walls, by wall and side), the other piece
    of its own wall: a cross (ADR-0226 amendment 22) is a blade through a skin, four walls in a solid, the skin's two pieces in one
    plane, the blade's two in another, each piece's side at the block they share lying at both pieces of the other. None when a side
    lies at more than two walls, at two that share no plane, or where the four do not so pair; empty where no side lies at two."""
    crossed: dict[str, tuple[str]] = {}
    for (ident, _), others in targets.items():
        if len(others) == 1:
            continue
        if len(others) > 2:
            return None
        (n1, c1), (n2, c2) = (plane[o] for o in others)
        if abs(abs(float(n1 @ n2)) - 1) > 1e-9 or abs(float((c2 - c1) @ n1)) > SHARP_MM:
            return None
        partners = set()
        for other in others:  # each piece of the wall through it has its own side at this wall and at this wall's other piece
            sides = [found for (wall, _), found in targets.items() if wall == other and ident in found]
            if len(sides) != 1 or len(sides[0]) != 2:
                return None
            partners |= set(sides[0]) - {ident}
        if len(partners) != 1 or ident in crossed:
            return None
        crossed[ident] = tuple(partners)
    if any(crossed.get(partner[0]) != (ident,) for ident, partner in crossed.items()):
        return None
    return crossed


def _mid_bends(walls: dict[str, dict], joins: list[dict], flat: set[str]) -> bool:
    """A solid's flat walls (`flat`, already at their mid-surfaces) and the bends between them carried to their mid-surfaces, in place;
    False, with nothing changed, unless each other wall is a bend of one thickness, curved one way with no hole, joined smoothly to
    two flat walls, and the cylinder at the middle of its thickness is tangent to their mid-surfaces where their outlines end at it."""
    def line_of(wall: dict, axis: np.ndarray, near: np.ndarray) -> tuple[dict, np.ndarray, np.ndarray] | None:
        pieces = [pc for lp in wall.get("loops") or [] if lp.get("is") == "outline" for pc in lp.get("pieces") or []]
        lines = []
        for piece in pieces:
            a, b = np.asarray(piece["from_mm"], dtype=float), np.asarray(piece["to_mm"], dtype=float)
            if piece.get("is") != "line" or abs(float((b - a) @ axis)) < math.cos(math.radians(0.1)) * float(np.linalg.norm(b - a)):
                continue
            if not min(float(a @ axis), float(b @ axis)) - BEND_MM <= float(near @ axis) <= max(float(a @ axis), float(b @ axis)) + BEND_MM:
                continue  # an edge along the bend's way beyond its ends (a sheet's edge beside a flange along part of its side)
            off = (near - a) - float((near - a) @ axis) * axis
            lines.append((float(np.linalg.norm(off)), piece, *sorted((a, b), key=lambda p: float(p @ axis))))
        return min(lines, key=lambda found: found[0])[1:] if lines else None

    seams: dict[str, list[tuple[dict, str]]] = {ident: [] for ident in flat if ident in walls}
    bends: dict[str, dict] = {}
    for ident, wall in walls.items():
        if ident in flat:
            continue
        shape, side = wall.get("shape") or {}, (wall.get("side_a") or {}).get("is")
        meets = [j for j in joins if ident in (j["wall"], j["with"])]
        others = [j["with"] if j["wall"] == ident else j["wall"] for j in meets]
        if (shape.get("is") != "curved one way" or wall.get("constant_thickness") is not True or wall.get("holes")
                or side not in ("outer", "inner") or len(meets) != 2 or any(j.get("is") != "smooth" for j in meets)
                or any(o not in flat for o in others) or len(set(others)) != 2):
            return False
        axis = np.asarray(wall["along"], dtype=float)
        axis /= float(np.linalg.norm(axis))
        centre = np.asarray(wall["centre_mm"], dtype=float)
        one, two = (walls[o] for o in others)
        first, then = line_of(one, axis, centre), line_of(two, axis, centre)
        if first is None or then is None:
            return False
        (piece_one, a1, b1), (piece_two, a2, b2) = first, then
        if max(abs(float((a1 - a2) @ axis)), abs(float((b1 - b2) @ axis))) > BEND_MM:
            return False
        normals = [np.asarray(w["normal"], dtype=float) for w in (one, two)]
        system = np.vstack([*normals, axis])
        if abs(float(np.linalg.det(system))) < 1e-9:
            return False
        sharp = np.linalg.solve(system, [float(normals[0] @ np.asarray(one["centre_mm"], dtype=float)),
                                         float(normals[1] @ np.asarray(two["centre_mm"], dtype=float)), float(a1 @ axis)])
        start_two = a2 + float((a1 - a2) @ axis) * axis
        reach_one, reach_two = float(np.linalg.norm(sharp - a1)), float(np.linalg.norm(sharp - start_two))
        if reach_one < BEND_MM or abs(reach_one - reach_two) > BEND_MM:
            return False
        turn = math.acos(max(-1.0, min(1.0, float((sharp - a1) @ (start_two - sharp)) / (reach_one * reach_two))))
        radius = reach_one / math.tan(turn / 2)
        inside = normals[0] if float((start_two - a1) @ normals[0]) > 0 else -normals[0]
        middle = a1 + radius * inside
        thickness = float(wall["thickness_mm"])
        stated = float(np.mean(shape["radius_mm"]))
        if (abs(float(np.linalg.norm(middle - start_two)) - radius) > BEND_MM
                or abs(stated - (radius + thickness / 2 if side == "outer" else radius - thickness / 2)) > BEND_MM):
            return False
        length = float(np.linalg.norm(b1 - a1))
        across = (a1 + start_two) / 2 - middle
        across /= float(np.linalg.norm(across))
        arc = radius * math.sin(turn / 2) / (turn / 2) * across  # an arc's centre of length, from its circle's centre
        ends = [middle + arc, middle + arc + length * axis]
        found = (middle + arc) + (length / 2) * axis
        if float(np.linalg.norm(found - centre)) > BEND_MM:
            return False
        chord = float(np.linalg.norm(start_two - a1))
        bends[ident] = {"shape": {"is": "curved one way", "radius_mm": [_rounded_mm(radius)] * 2}, "drawn_as": "mid-surface",
                        "area_mm2": _rounded_mm(radius * turn * length), "size_mm": sorted([_rounded_mm(length), _rounded_mm(chord)], reverse=True),
                        "edges": [{"id": "E1", "centre_mm": _rounded_point((a1 + b1) / 2), "length_mm": _rounded_mm(length), "meets": [others[0]]},
                                  {"id": "E2", "centre_mm": _rounded_point(ends[1]), "length_mm": _rounded_mm(radius * turn), "meets": []},
                                  {"id": "E3", "centre_mm": _rounded_point((a2 + b2) / 2), "length_mm": _rounded_mm(length), "meets": [others[1]]},
                                  {"id": "E4", "centre_mm": _rounded_point(ends[0]), "length_mm": _rounded_mm(radius * turn), "meets": []}]}
        seams[others[0]].append((piece_one, ident))
        seams[others[1]].append((piece_two, ident))
    if not bends:
        return False
    for ident, change in bends.items():
        walls[ident].update(change)
    for ident, found in seams.items():
        walls[ident]["edges"] = _loop_edges(walls[ident], found)
    return True


def _loop_edges(wall: dict, seams: list[tuple[dict, str]]) -> list[dict]:
    """A flat wall's edges as a surface model's are read: one a piece of its outline, those along a seam meeting the wall there."""
    edges = []
    pieces = [pc for lp in wall.get("loops") or [] if lp.get("is") == "outline" for pc in lp.get("pieces") or []]
    for n, piece in enumerate(pieces, start=1):
        a, b = np.asarray(piece["from_mm"], dtype=float), np.asarray(piece["to_mm"], dtype=float)
        if piece["is"] == "line":
            centre, length = (a + b) / 2, float(np.linalg.norm(b - a))
        elif piece["is"] == "arc":
            middle, radius, turn = np.asarray(piece["centre_mm"], dtype=float), float(piece["radius_mm"]), math.radians(abs(float(piece["turn_degrees"])))
            # its middle point: its start turned half its turn about side A (counterclockwise positive), whatever its turn, so that a
            # half circle, whose chord runs through its centre, is not taken the way the map's rounding points (ADR-0226 am. 13)
            normal = np.asarray(wall["normal"], dtype=float)
            normal /= float(np.linalg.norm(normal))
            start, half = a - middle, math.radians(float(piece["turn_degrees"])) / 2
            across = (start * math.cos(half) + np.cross(normal, start) * math.sin(half)
                      + normal * float(normal @ start) * (1 - math.cos(half)))
            across /= float(np.linalg.norm(across))
            centre, length = middle + radius * math.sin(turn / 2) / (turn / 2) * across, radius * turn
        else:
            points = np.asarray(piece["points_mm"], dtype=float)
            steps = np.linalg.norm(np.diff(points, axis=0), axis=1)
            length = float(steps.sum())
            centre = ((points[1:] + points[:-1]) / 2 * steps[:, None]).sum(axis=0) / length
        meets = [bend for seam, bend in seams if seam is piece]
        edges.append({"id": f"E{n}", "centre_mm": _rounded_point(centre), "length_mm": _rounded_mm(length), "meets": meets})
    return edges


def _rounded_mm(value: float) -> float:
    return round(float(value), 6) + 0.0


def _rounded_point(point: Any) -> list[float]:
    return [_rounded_mm(v) for v in point]


def _where(point: Any) -> str:
    return "[" + ", ".join(f"{float(v):.6g}" for v in point) + "] mm"


def _sizes_words(sizes: Any) -> str:
    return " by ".join(f"{float(v):.6g}" for v in sizes) + " mm"
