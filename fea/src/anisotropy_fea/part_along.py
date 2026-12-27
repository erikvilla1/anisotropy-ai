"""A wall's elements laid along its plies' fibres round a round hole (ADR-0205 amendment 13, proposed).

Under a load along its fibres a ply splits along them from a hole's side, and the split sets free the strip behind the hole. A crack
band can only run where a row of elements lies along it: rings of elements round a hole lie across the split's path, hold it back and
let the part carry too much. Three things about the rows decide the load (measured on made-up cross-ply plates against an independent
calculation with the split as a line):

- They run level with the fibres from the hole to the wall's ends, since the split runs that far.
- The middle of one row lies at `MIDDLE` of the hole's radius, where the split runs easiest: a row half an element lower reads 5 to 10 %
  more. So the row stands across the hole's shoulder, its lower line through the hole and its upper one over it.
- Its elements are as long as they are high. The plies across the load share the split's shear, and their energy is charged over the
  element's length along their own crack: elements three times as long as high charged the split a third too little.

The wall is cut along every second line of the rows, and Gmsh lays each strip between two lines as a grid two elements high (a
transfinite surface; its counts are even, since Gmsh's quadrilaterals want an even number of edges round a surface). A layup allows
it when all its plies' fibres lie along or across one direction. Lengths in mm."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

MIDDLE = 0.975  # the split's row has its middle at this share of the hole's radius: the easiest height lies between 0.97 and 0.985
LEAST_ROW = 0.08  # a row's height over the smallest hole's radius, at least: a lower one's upper line would only graze the hole
SAME = 1.0  # fibres this many degrees off one direction, or off square to it, lie along or across it
GROWTH, WIDEST = 1.08, 1.6  # away from the holes each row is this much higher than the one before, up to this many times the first


class NotLaid(Exception):
    """The wall's elements could not be laid along its fibres: why, in words an engineer reads."""


@dataclass(frozen=True)
class Rows:
    """One wall's rows: a point of its plane, the unit direction the rows run in and the one across them, the heights of every second
    line between them from that point, the elements' length along them, and the wall's reach along the rows."""

    wall: str
    origin: np.ndarray
    along: np.ndarray
    across: np.ndarray
    lines: np.ndarray
    length: float
    reach: float


def fibre_direction(plies, zero: np.ndarray, normal: np.ndarray, pull: np.ndarray) -> np.ndarray | None:
    """The unit direction in the wall's plane that every ply's fibres lie along or across, the one of the two nearer the load `pull`
    that some ply's fibres lie along; None where the fibres cross at another angle."""
    first = plies[0].angle_deg
    off = np.array([ply.angle_deg - first for ply in plies])
    if (np.abs(off - 90.0 * np.round(off / 90.0)) > SAME).any():
        return None
    zero = zero - (zero @ normal) * normal
    zero = zero / np.linalg.norm(zero)
    square = np.cross(normal, zero)
    ways = {int(turn) % 2 for turn in np.round(off / 90.0)}
    at = [math.radians(first + 90.0 * way) for way in sorted(ways)]
    return max((math.cos(a) * zero + math.sin(a) * square for a in at), key=lambda d: abs(float(d @ pull)))


def rows_of(wall: dict, plies, zero: np.ndarray, pull: np.ndarray, size_mm: float, ring: float) -> Rows:
    """The rows a flat wall with round holes takes: `size_mm` the solve's element size and `ring` a ring's edge over its hole's radius."""
    if (wall.get("shape") or {}).get("is") != "flat":
        raise NotLaid("the wall is not flat")
    if any(hole.get("is") != "round" for hole in wall["holes"]):
        raise NotLaid("a hole of the wall is not round")
    normal = np.asarray(wall["normal"], dtype=float)
    along = fibre_direction(plies, zero, normal, pull)
    if along is None:
        raise NotLaid("the plies' fibres cross at other than a right angle")
    across, origin = np.cross(normal, along), np.asarray(wall["centre_mm"], dtype=float)
    radii = [float(hole["diameter_mm"]) / 2 for hole in wall["holes"]]
    high = max(min(size_mm, ring * min(radii)), LEAST_ROW * min(radii))
    pieces = [piece for loop in wall["loops"] for piece in loop["pieces"]]  # a hole's circle has an end as well, where it was drawn from
    corners = np.array([p[end] for p in pieces for end in ("from_mm", "to_mm")], dtype=float) - origin
    fixed = {}  # each height a line must lie at, and whether a hole's row asks for it
    for height in corners @ across:
        fixed[round(float(height), 9)] = False
    for hole, radius in zip(wall["holes"], radii, strict=True):
        middle = float((np.asarray(hole["centre_mm"], dtype=float) - origin) @ across)
        for side in (-1, 1):
            for edge in (-0.5, 1.5):  # the split's own row and the next one out: a strip holds two rows
                fixed[round(middle + side * (MIDDLE * radius + edge * high), 9)] = True
    heights = sorted(fixed)
    if not fixed or fixed[heights[0]] or fixed[heights[-1]]:
        raise NotLaid("a hole lies too near the wall's edge")
    lines = [heights[0]]
    for low, top in zip(heights[:-1], heights[1:], strict=True):
        if top - low < 1e-6 * high:
            continue
        if top - low < high:
            raise NotLaid("two holes, or a hole and a corner of the wall, ask for rows too near each other")
        steps = _steps(top - low, 2 * high, fixed[low], fixed[top])
        lines += list(low + np.cumsum(steps))
    reach = float(np.abs(corners @ along).max()) + 10 * high
    return Rows(wall["id"], origin, along, across, np.array(lines), high, reach)


def _steps(gap: float, first: float, from_hole: bool, to_hole: bool) -> np.ndarray:
    """Strips that fill a gap between two fixed lines: of the first's height beside a hole's, each higher going away from it."""
    if gap < 1.5 * first:
        return np.array([gap])
    if from_hole == to_hole:
        rows = np.full(max(1, round(gap / first)), 1.0)
    else:
        rows = [first]
        while sum(rows) < gap:
            rows.append(min(rows[-1] * GROWTH, WIDEST * first))
        rows = np.array(rows if from_hole else rows[::-1])
    return rows * gap / rows.sum()


def add_lines(occ, rows: Rows) -> list[tuple[int, int]]:
    """The rows' lines across the wall, the outermost at its edges left out: what the wall is cut along."""
    made = []
    for height in rows.lines[1:-1]:
        ends = [rows.origin + height * rows.across + side * rows.reach * rows.along for side in (-1, 1)]
        made.append((1, occ.addLine(*(occ.addPoint(*end) for end in ends))))
    return made


def lay(gmsh, pieces: list[int], rows: Rows, near: float) -> int:
    """Lay each strip of the wall between two of its lines as a grid two elements high; the elements that makes. Each curve along the
    rows takes elements of the rows' length, and the curves over a strip as many as those under it, until every strip agrees."""
    model, occ = gmsh.model, gmsh.model.occ
    place = {}

    def ends(curve: int) -> list[int]:
        return [abs(int(tag)) for _, tag in model.getBoundary([(1, curve)], oriented=False)]

    def at(point: int) -> tuple[float, float]:
        if point not in place:
            offset = np.asarray(model.getValue(0, point, []), dtype=float) - rows.origin
            place[point] = (float(offset @ rows.along), float(offset @ rows.across))
        return place[point]

    strips, count, straight = [], {}, {}
    for piece in pieces:
        loops, curves = occ.getCurveLoops(piece)
        if len(loops) != 1:
            raise NotLaid("a strip of the wall holds a whole hole")
        curves = [abs(int(tag)) for tag in curves[0]]
        heights = {curve: [at(p)[1] for p in ends(curve)] for curve in curves}
        low, top = min(min(h) for h in heights.values()), max(max(h) for h in heights.values())
        under = [c for c in curves if max(heights[c]) - low <= near]
        over = [c for c in curves if top - min(heights[c]) <= near]
        sides = [c for c in curves if c not in under and c not in over]
        if not under or not over or len(sides) != 2 or any(abs(max(heights[c]) - top) > near or abs(min(heights[c]) - low) > near for c in sides):
            raise NotLaid("the wall's outline leaves a strip that is not four-sided")
        for curve in under + over:
            a, b = sorted(at(p)[0] for p in ends(curve))
            straight[curve] = model.getType(1, curve) == "Line"
            count[curve] = max(1, round(b / rows.length) - round(a / rows.length)) if straight[curve] else max(2, round((b - a) / rows.length))
            count[curve] += count[curve] % 2
        corners = []
        for group, last in ((under, False), (over, True)):
            points = sorted({p for c in group for p in ends(c)}, key=lambda p: at(p)[0], reverse=last)
            corners += [points[0], points[-1]]
        strips.append((piece, under, over, sides, corners))
    for _ in range(4 * len(strips) + 10):
        changed = False
        for _, under, over, _, _ in strips:
            totals = [sum(count[c] for c in group) for group in (under, over)]
            if totals[0] != totals[1]:
                short = under if totals[0] < totals[1] else over
                longest = max((c for c in short if straight[c]), key=lambda c: count[c], default=short[0])
                count[longest] += abs(totals[0] - totals[1])
                changed = True
        if not changed:
            break
    else:
        raise NotLaid("the strips' elements could not be made to meet")
    for curve, n in count.items():
        model.mesh.setTransfiniteCurve(curve, n + 1)
    for piece, _, _, sides, corners in strips:
        for side in sides:
            model.mesh.setTransfiniteCurve(side, 3)
        model.mesh.setTransfiniteSurface(piece, "Left", corners)
        model.mesh.setRecombine(2, piece)  # the grid's own cells, no triangle left where one is pinched over the hole
    return 2 * sum(sum(count[c] for c in over) for _, _, over, _, _ in strips)
