"""A wall's elements laid along its plies' fibres past its holes and notches (ADR-0205 amendment 13, proposed).

Under a load along its fibres a ply splits along them from a hole's side, and the split sets free the strip behind the hole. A crack
band can only run where a row of elements lies along it: rings of elements round a hole lie across the split's path, hold it back and
let the part carry too much. Four things about the rows decide the load (measured on made-up cross-ply plates against an independent
calculation with the split as a line):

- They run level with the fibres from the hole to the wall's ends, since the split runs that far.
- The middle of one row lies at `MIDDLE` of the hole's radius, where the split runs easiest: a row half an element lower reads 5 to 10 %
  more. So the row stands across the hole's shoulder, its lower line through the hole and its upper one over it.
- Its elements are low beside what the split softens over (`SOFTENS_OVER`), or it starts at the stress of one element's middle, late.
- Its elements are as long as they are high, over the hole's top as beside it: a row squeezed flat there starts the split too early. The plies across the load share the split's shear, and their energy is charged over the
  element's length along their own crack: elements three times as long as high charged the split a third too little.

The wall is cut along every second line of the rows, and Gmsh lays each strip between two lines as a grid two elements high (a
transfinite surface; its counts are even, since Gmsh's quadrilaterals want an even number of edges round a surface). A layup allows
it when all its plies' fibres lie along or across one direction. Lengths in mm."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

MIDDLE = 0.975  # the split's row has its middle at this share of the hole's radius: the easiest height lies between 0.97 and 0.985
SOFTENS_OVER = 0.55  # a row's height, at most, over the length a split of the plies' energies softens over (`split_length`): rows 0.85 of it
# high start their split 12 % late beside a hole, at the stress of one element's middle, rows 0.57 of it high 2 % late
LEAST_SOFTENS = 0.35  # and it need be no lower than this share of it however small the hole: the split's start is then spread over three rows
LEAST_ROW = 0.03  # a row's height over the smallest hole's radius, at least: a lower one's elements over the hole's top would be slivers
SAME = 1.0  # fibres this many degrees off one direction, or off square to it, lie along or across it
HARDER = 1.1  # beside a tip, a split begins at this many times its strength in a row that is not its own (`harder`)
GROWTH, WIDEST = 1.08, 1.6  # away from the holes each row is this much higher than the one before, up to this many times the first


ODD_STRIP = "the wall's outline leaves a strip between the rows that is not four-sided"


class NotLaid(Exception):
    """The wall's elements could not be laid along its fibres: why, in words an engineer reads."""


@dataclass(frozen=True)
class Rows:
    """One wall's rows: a point of its plane, the unit direction the rows run in and the one across them, the heights of every second
    line between them from that point, the elements' length along them, the wall's reach along the rows and the tips a split starts beside."""

    wall: str
    origin: np.ndarray
    along: np.ndarray
    across: np.ndarray
    lines: np.ndarray
    length: float
    reach: float
    tips: tuple[Tip, ...] = ()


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


def split_length(plies, energies) -> float:
    """The length, m, the shortest of the plies' splits softens over: an element that long across a split would snap back as it starts,
    2 G E / S^2 for its opening and for its sliding. `energies[k]` is ply k's material's (`facet_softening.Energies`); a ply with no strengths
    or no energies says nothing."""
    lengths = [math.inf]
    for ply, energy in zip(plies, energies, strict=True):
        lamina = ply.lamina
        if energy is not None and lamina.strengths is not None:
            lengths += [2 * energy.matrix_mode_one * lamina.E2 / lamina.strengths.F2t**2,
                        2 * energy.matrix_mode_two * lamina.G12 / lamina.strengths.F6**2]
    return min(lengths)


@dataclass(frozen=True)
class Tip:
    """Where a hole's or a notch's edge reaches furthest across the fibres, the wall going on beyond it: a split starts beside it. Its
    height across the rows, the side the wall goes on at (1 above, -1 below), the radius it is rounded to (nothing at a sharp corner) and
    its place along the rows, from where it begins to where it ends (one place at a rounded tip)."""

    height: float
    beyond: int
    radius: float
    begins: float = 0.0
    ends: float = 0.0

    @property
    def middle(self) -> float:
        """The height the split runs at with the least load: the middle of its row."""
        return self.height - self.beyond * (1 - MIDDLE) * self.radius


def _sampled(piece: dict, flat, across: np.ndarray) -> list[tuple[np.ndarray, float]]:
    """Points along a piece of an outline from its start to before its end, in the wall's plane, each with the radius the edge turns at
    there: an arc's every few degrees and where it reaches furthest across the rows (`across`, the rows' direction across them, 3D)."""
    start = flat(piece["from_mm"]) if "from_mm" in piece else None
    if piece["is"] == "line":
        return [(start, 0.0)]
    if piece["is"] != "arc":
        points = [flat(point) for point in piece["points_mm"]]
        return [(point, _turns_at(points, k)) for k, point in enumerate(points[:-1])]
    centre, radius = np.asarray(piece["centre_mm"], dtype=float), float(piece["radius_mm"])
    middle, turn = flat(centre), math.radians(float(piece["turn_degrees"]))
    begin = math.atan2(*(start - middle)[::-1])
    if np.linalg.norm(middle + radius * np.array([math.cos(begin + turn), math.sin(begin + turn)]) - flat(piece["to_mm"])) > 1e-3 * radius:
        turn = -turn  # the piece turns seen from the wall's other side
    stops = set(np.linspace(0.0, 1.0, max(2, math.ceil(abs(turn) / math.radians(5.0)) + 1))[:-1])
    for peak in (0.5 * math.pi, 1.5 * math.pi):  # where it reaches furthest
        stops.add(((peak - begin) * math.copysign(1.0, turn)) % (2 * math.pi) / abs(turn))
    return [(middle + radius * np.array([math.cos(begin + turn * k), math.sin(begin + turn * k)]), radius) for k in sorted(stops) if k < 1.0 - 1e-9]


def _turns_at(points: list[np.ndarray], k: int) -> float:
    """The radius of the circle through a curve's point and its two neighbours; nothing at its ends or where it runs straight."""
    if not 0 < k < len(points) - 1:
        return 0.0
    a, b, c = points[k - 1], points[k], points[k + 1]
    twice = abs((b - a)[0] * (c - a)[1] - (b - a)[1] * (c - a)[0])
    return float(np.linalg.norm(b - a) * np.linalg.norm(c - b) * np.linalg.norm(c - a) / (2 * twice)) if twice > 1e-12 else 0.0


def _inside(point: np.ndarray, rings: list[np.ndarray]) -> bool:
    """Whether a point lies on the wall: inside its outline and in none of its holes (an odd number of crossings of all their edges)."""
    crossed = False
    for ring in rings:
        after = np.roll(ring, -1, axis=0)
        spans = (ring[:, 1] > point[1]) != (after[:, 1] > point[1])
        with np.errstate(divide="ignore", invalid="ignore"):
            at = ring[:, 0] + (point[1] - ring[:, 1]) * (after[:, 0] - ring[:, 0]) / (after[:, 1] - ring[:, 1])
        crossed ^= bool(np.count_nonzero(spans & (at > point[0])) % 2)
    return crossed


def reaches(wall: dict, origin: np.ndarray, along: np.ndarray, across: np.ndarray) -> tuple[list[Tip], list[float]]:
    """Where a flat wall's outline and holes turn back across the rows: the tips a split starts beside, and the heights of the places
    where the wall itself ends, or a hole's flat side does."""
    def flat(point) -> np.ndarray:
        offset = np.asarray(point, dtype=float) - origin
        return np.array([float(offset @ along), float(offset @ across)])

    loops = [[found for piece in loop["pieces"] for found in _sampled(piece, flat, across)] for loop in wall["loops"]]
    rings = [np.array([point for point, _ in loop]) for loop in loops]
    span = float(np.ptp(np.vstack(rings), axis=0).max())
    tips, ends = [], []
    for loop, ring in zip(loops, rings, strict=True):
        count, near = len(ring), 1e-6 * span
        for k in range(count):  # each run of points at one height, once, from its first
            height = ring[k, 1]
            if abs(ring[k - 1, 1] - height) <= near:
                continue
            last = k
            while abs(ring[(last + 1) % count, 1] - height) <= near and last - k < count:
                last += 1
            before, after = ring[k - 1, 1] - height, ring[(last + 1) % count, 1] - height
            if before * after < 0:
                continue  # the edge goes on across the rows
            beyond = 1 if before < 0 else -1  # a highest place has the wall or nothing above it
            middle = 0.5 * (ring[k] + ring[last % count])
            if _inside(middle + np.array([1.234e-5 * span, beyond * 1e-3 * span]), rings):
                tips.append(Tip(float(height), beyond, max(loop[k][1], loop[last % count][1], loop[k - 1][1] if last > k else 0.0),
                                *sorted((float(ring[k, 0]), float(ring[last % count, 0])))))
            else:
                ends.append(float(height))
    return tips, ends


def rows_of(wall: dict, plies, zero: np.ndarray, pull: np.ndarray, size_mm: float, ring: float, softens_mm: float = math.inf,
            finer: float = 1.0, met: np.ndarray | None = None) -> Rows | None:
    """The rows a flat wall with holes or notches takes: `size_mm` the solve's element size, `ring` a ring's edge over its hole's radius,
    `softens_mm` the length its plies' splits soften over (`split_length`), `finer` how many times finer than a first mesh a study asks
    for them, and `met` the corners (n, 3) of the walls that meet it, on its plane. None where no fibre is cut by a hole or a notch."""
    if (wall.get("shape") or {}).get("is") != "flat":
        raise NotLaid("the wall is not flat")
    normal = np.asarray(wall["normal"], dtype=float)
    along = fibre_direction(plies, zero, normal, pull)
    if along is None:
        raise NotLaid("the plies' fibres cross at other than a right angle")
    across, origin = np.cross(normal, along), np.asarray(wall["centre_mm"], dtype=float)
    tips, ends = reaches(wall, origin, along, across)
    if not tips:
        return None
    radius = min(tip.radius for tip in tips)
    high = max(min(size_mm, min(max(ring * radius, LEAST_SOFTENS * softens_mm), SOFTENS_OVER * softens_mm) / finer), LEAST_ROW * radius)
    fixed = {}  # each height a line must lie at, and whether a tip's row asks for it
    for height in ends + ([] if met is None else list((np.asarray(met) - origin) @ across)):
        fixed[round(float(height), 9)] = False
    for tip in tips:
        for edge in (-0.5, 1.5):  # the split's own row and the next one out: a strip holds two rows
            fixed[round(tip.middle + tip.beyond * edge * high, 9)] = True
    heights = sorted(fixed)
    if fixed[heights[0]] or fixed[heights[-1]]:
        raise NotLaid("a hole or a notch lies too near the wall's edge")
    lines = [heights[0]]
    for low, top in zip(heights[:-1], heights[1:], strict=True):
        if top - low < 1e-6 * high:
            continue
        if top - low < high:
            raise NotLaid("two holes or notches, or one and a corner of the wall, ask for rows too near each other")
        steps = _steps(top - low, 2 * high, fixed[low], fixed[top])
        lines += list(low + np.cumsum(steps))
    corners = np.array([p[end] for loop in wall["loops"] for p in loop["pieces"] for end in ("from_mm", "to_mm") if end in p], dtype=float) - origin
    reach = float(np.abs(corners @ along).max()) + 10 * high
    return Rows(wall["id"], origin, along, across, np.array(lines), high, reach, tuple(tips))


def _steps(gap: float, first: float, from_hole: bool, to_hole: bool) -> np.ndarray:
    """Strips that fill a gap between two fixed lines: of the first's height beside a hole's, each higher going away from it."""
    if gap < 1.5 * first:
        return np.array([gap])
    if from_hole and to_hole and gap >= 3 * first:  # each higher to the middle, and lower again
        half = _steps(gap / 2, first, True, False)
        return np.concatenate([half, half[::-1]])
    if from_hole == to_hole:
        rows = np.full(max(1, round(gap / first)), 1.0)
    else:
        rows = [first]
        while sum(rows) < gap:
            rows.append(min(rows[-1] * GROWTH, WIDEST * first))
        rows = np.array(rows if from_hole else rows[::-1])
    return rows * gap / rows.sum()


def harder(rows: Rows, centre_mm: np.ndarray) -> np.ndarray:
    """How many times its strength a split begins at in each element of a laid wall (their middles, n by 3): `HARDER` beside a tip in the
    rows that are not the split's own, 1 elsewhere. Beside a hole two or three rows reach the strength at one element's middle within a few
    per cent of the load, and a split in a row a twelfth of the radius lower needs a fifth more load to run."""
    offset = np.asarray(centre_mm, dtype=float) - rows.origin
    s, t = offset @ rows.along, offset @ rows.across
    own, near = np.zeros(len(s), dtype=bool), np.zeros(len(s), dtype=bool)
    for tip in rows.tips:
        out = tip.beyond * (t - tip.middle)  # how far past the split's own height, on the wall's side
        off = np.maximum(np.maximum(tip.begins - s, s - tip.ends), 0.0)  # and along the rows from the tip
        near |= (np.abs(out) <= tip.radius / 2 + 3 * rows.length) & (off <= 2 * tip.radius + 3 * rows.length)
        edge = np.sqrt(np.maximum(tip.radius**2 - off**2, 0.0)) - MIDDLE * tip.radius  # the hole's edge there, over the split's height
        over = np.where(edge > -0.5 * rows.length, (edge + 1.5 * rows.length) / 2, 0.5 * rows.length)  # its row's upper line, bent over the hole
        own |= (out >= -0.5 * rows.length * (1 + 1e-6)) & (out <= over * (1 + 1e-6)) & (off <= 2 * tip.radius + 3 * rows.length)
    return np.where(near & ~own, HARDER, 1.0)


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
        under, over, sides, corners = _four_sides([abs(int(tag)) for tag in curves[0]], ends, lambda p: at(p)[1], near)
        for curve in under + over:
            a, b = sorted(at(p)[0] for p in ends(curve))
            straight[curve] = model.getType(1, curve) == "Line"
            count[curve] = max(1, round(b / rows.length) - round(a / rows.length)) if straight[curve] else max(2, round((b - a) / rows.length))
            count[curve] += count[curve] % 2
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
            for curve in side:
                model.mesh.setTransfiniteCurve(curve, 3 - len(side) + 1)
        model.mesh.setTransfiniteSurface(piece, "Left", corners)
        model.mesh.setRecombine(2, piece)  # the grid's own cells, no triangle left where one is pinched over the hole
    return 2 * sum(sum(count[c] for c in over) for _, _, over, _, _ in strips)


def _four_sides(curves: list[int], ends, height, near: float) -> tuple[list[int], list[int], list[list[int]], list[int]]:
    """A strip's outline walked round: the curves along its lower line and along its upper one, each with whatever dips from it and comes
    back (a hole's top, a notch's bottom), its two sides, of one or two curves each, and its four corners in turn."""
    points = []
    for curve, following in zip(curves, curves[1:] + curves[:1], strict=True):
        shared = [p for p in ends(curve) if p in ends(following)]
        if not shared:
            raise NotLaid(ODD_STRIP)
        points.append(shared)
    if len(curves) == 2 or any(len(p) != 1 for p in points):
        raise NotLaid(ODD_STRIP)
    after = [p[0] for p in points]  # the point each curve ends at, walked in turn
    low, top = min(height(p) for p in after), max(height(p) for p in after)
    level = [-1 if height(p) - low <= near else 1 if top - height(p) <= near else 0 for p in after]
    first = next(k for k, at_line in enumerate(level) if at_line)
    order = [(first + 1 + k) % len(curves) for k in range(len(curves))]
    under, over, sides, corners, chain, came = [], [], [], [], [], (level[first], after[first])
    for k in order:
        chain.append(curves[k])
        if not level[k]:
            continue
        if level[k] == came[0]:
            (under if level[k] < 0 else over).extend(chain)
        else:
            sides.append(chain)
            corners += [came[1], after[k]]
        chain, came = [], (level[k], after[k])
    if len(sides) != 2 or not under or not over or max(map(len, sides)) > 2:
        raise NotLaid(ODD_STRIP)
    return under, over, sides, corners
