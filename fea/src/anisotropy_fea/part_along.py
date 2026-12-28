"""A wall's elements laid along its plies' fibres past its holes and notches (ADR-0205 amendment 13, proposed).

Under a load along its fibres a ply splits along them from a hole's side, and the split sets free the strip behind the hole. A crack
band can only run where a row of elements lies along it: rings of elements round a hole lie across the split's path, hold it back and
let the part carry too much. Five things about the rows decide the load (measured on made-up cross-ply plates against an independent
calculation with the split as a line):

- They run level with the fibres from the hole to the wall's ends, since the split runs that far.
- The middle of one row lies at `MIDDLE` of the hole's radius, where the split runs easiest: a row half an element lower reads 5 to 10 %
  more. So the row stands across the hole's shoulder, its lower line through the hole and its upper one over it.
- Its elements are low beside what the split softens over (`SOFTENS_OVER`), or it starts at the stress of one element's middle, late.
- They are low beside the hole's radius too (`BESIDE_RADIUS`): the stress that starts the split falls away within a small part of it.
- They are twice as long as they are high beside the hole, and away from it they grow, along the rows and across them: the energy the
  plies across the load share in the split is charged by the split's length, not theirs (`facet_softening.Splits`).

The wall is cut along every second line of the rows and across them where the elements begin to grow, and Gmsh lays each strip between two
lines as a grid two elements high (a transfinite surface; its counts are even, since Gmsh's quadrilaterals want an even number of edges
round a surface). A layup allows it when all its plies' fibres lie along or across one direction. Lengths in mm."""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

MIDDLE = 0.975  # the split's row has its middle at this share of the hole's radius: the easiest height lies between 0.97 and 0.985
LONGER = 2.0  # beside a tip the elements are this many times as long as they are high
SOFTENS_OVER = 0.275  # a row's height, at most, over the length a split of the plies' energies softens over (`split_length`), so its elements are
# 0.55 of it long: those 0.85 of it start their split 12 % late beside a hole, at the stress of one element's middle, those 0.57 of it 2 % late
BESIDE_RADIUS = 0.035  # and over the hole's radius: the stress that starts the split, and that breaks the fibres beside it, falls away from the
# edge within a small part of the radius, and a row reads it at its middle. Rows 0.07 of it high read 5 to 8 % high beside a 10 mm hole
LEAST_SOFTENS = 0.1  # but it need be no lower than this share of `split_length` however small the hole
CLEAR, TALLEST = 0.8, 2.0  # the line over a hole's top stands clear of it by this share of a row at least, so that the two rows between them are
# not squeezed flat; a hole so large that they would be more than this many times as high as the others is not laid
SPLITS_UNDER = 0.5  # a ply splits only where it is weaker across its fibres or in shear than this share of its strength along them: beside a hole
# the stress across the fibres and the shear stay well under half the peak along them
SAME = 1.0  # fibres this many degrees off one direction, or off square to it, lie along or across it
HARDER = 1.1  # beside a tip, a split begins at this many times its strength in a row that is not its own (`harder`)
HIGHER, GROWTH = 0.15, 0.1  # away from the holes each row is higher than the one before by this share, and each element along the rows longer
FAR = 1.5  # up to the solve's element size, or this many times what a split softens over where that is less: a split that runs there is under way
SLIM = 12.0  # and no element is longer than this many times the lowest row's height
CORNER = 0.25  # a line across a corner of the wall's outline, this share of a strip or less from it, is moved to it: no element is squeezed between
# The longest plates, mm along the rows, whose breaking loads were held against an independent calculation (`of_a_checked_kind`): with
# plies across the load, and with every ply along it. A plate of 200 mm with every ply along it read 24 % high
LONGEST_CHECKED = (200.0, 100.0)

ODD_STRIP = "the wall's outline leaves a strip between the rows that is not four-sided"


class NotLaid(Exception):
    """The wall's elements could not be laid along its fibres: why, in words an engineer reads."""


@dataclass(frozen=True)
class Rows:
    """One wall's rows: a point of its plane, the unit direction the rows run in and the one across them, the heights of every second
    line between them from that point, the elements' length along them, the wall's reach along the rows, the tips a split starts beside,
    and the places along the rows where the elements begin or cease to grow, each with their length there (`_lengths`)."""

    wall: str
    origin: np.ndarray
    along: np.ndarray
    across: np.ndarray
    lines: np.ndarray
    length: float
    reach: float
    tips: tuple[Tip, ...] = ()
    places: tuple[tuple[float, float], ...] = ()
    high: float = 0.0  # the rows' height beside a tip
    checked: bool = False  # whether the wall is of a kind whose breaking load was held against an independent calculation (`of_a_checked_kind`)

    def long(self, at: float) -> float:
        """The elements' length at a place along the rows."""
        return float(np.interp(at, *zip(*self.places, strict=True))) if self.places else self.length

    def before(self, at: float) -> float:
        """How many elements lie along the rows up to a place, from a fixed one."""
        if not self.places:
            return at / self.length
        s, long = (np.array(column) for column in zip(*self.places, strict=True))
        ends = np.concatenate([[min(at, s[0])], s[(s > s[0]) & (s < at)], [at]]) if at > s[0] else np.array([s[0]])
        size = np.interp(ends, s, long)
        steps, mean = np.diff(ends), 0.5 * (size[1:] + size[:-1])
        grows = np.abs(size[1:] - size[:-1]) > 1e-9 * mean
        with np.errstate(divide="ignore", invalid="ignore"):
            each = np.where(grows, steps * np.log(size[1:] / size[:-1]) / (size[1:] - size[:-1]), steps / mean)
        return float(each.sum()) + min(at - s[0], 0.0) / float(long[0])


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
    2 G E / S^2 for its opening and for its sliding. `energies[k]` is ply k's material's (`facet_softening.Energies`). Infinite where no ply
    splits before its fibres break: a ply with no strengths or no energies, or strong along its fibres' sides (`SPLITS_UNDER`)."""
    lengths = [math.inf]
    for ply, energy in zip(plies, energies, strict=True):
        lamina = ply.lamina
        if energy is None or lamina.strengths is None:
            continue
        if min(lamina.strengths.F2t, lamina.strengths.F6) < SPLITS_UNDER * max(lamina.strengths.F1t, lamina.strengths.F1c):
            lengths += [2 * energy.matrix_mode_one * lamina.E2 / lamina.strengths.F2t**2,
                        2 * energy.matrix_mode_two * lamina.G12 / lamina.strengths.F6**2]
    return min(lengths)


@dataclass(frozen=True)
class Tip:
    """Where a hole's or a notch's edge reaches furthest across the fibres, the wall going on beyond it: a split starts beside it. Its
    height across the rows, the side the wall goes on at (1 above, -1 below), the radius it is rounded to (nothing at a sharp corner), its
    place along the rows, from where it begins to where it ends (one place at a rounded tip), and the reach along them of the hole or notch."""

    height: float
    beyond: int
    radius: float
    begins: float = 0.0
    ends: float = 0.0
    spans: tuple[float, float] = (0.0, 0.0)

    @property
    def middle(self) -> float:
        """The height the split runs at with the least load: the middle of its row."""
        return self.height - self.beyond * (1 - MIDDLE) * self.radius

    def lines(self, high: float) -> tuple[float, float]:
        """How far past the split's own height the two lines lie that the strip over the tip is laid between: half a row of `high` under it,
        and a row and a half over it or as much more as clears the tip."""
        return -0.5 * high, max(1.5 * high, (1 - MIDDLE) * self.radius + CLEAR * high)

    def over(self, high: float) -> tuple[float, float]:
        """Where along the rows the edge of the hole or notch rises through the line under that strip and falls back through it."""
        chord = math.sqrt(max(self.radius**2 - (MIDDLE * self.radius + self.lines(high)[0])**2, 0.0))
        return self.begins - chord, self.ends + chord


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
                first, back = k, last  # and both ways along the edge while it goes on away from the tip
                while beyond * (ring[(first - 1) % count, 1] - ring[first % count, 1]) < -near and first > k - count:
                    first -= 1
                while beyond * (ring[(back + 1) % count, 1] - ring[back % count, 1]) < -near and back < last + count:
                    back += 1
                of_it = ring[np.arange(first, back + 1) % count, 0]
                tips.append(Tip(float(height), beyond, max(loop[k][1], loop[last % count][1], loop[k - 1][1] if last > k else 0.0),
                                *sorted((float(ring[k, 0]), float(ring[last % count, 0]))), (float(of_it.min()), float(of_it.max()))))
            else:
                ends.append(float(height))
    return tips, ends


def rows_of(wall: dict, plies, zero: np.ndarray, pull: np.ndarray, size_mm: float, softens_mm: float = math.inf,
            finer: float = 1.0, met: np.ndarray | None = None) -> Rows | None:
    """The rows a flat wall with holes or notches takes: `size_mm` the solve's element size, `softens_mm` the length its plies' splits soften
    over (`split_length`), `finer` how many times finer than a first mesh a study asks for them, and `met` the corners (n, 3) of the walls
    that meet it, on its plane. None where no fibre is cut by a hole or a notch."""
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
    high = min(size_mm, min(max(BESIDE_RADIUS * radius, LEAST_SOFTENS * softens_mm), SOFTENS_OVER * softens_mm) / finer)
    if max(np.ptp(tip.lines(high)) for tip in tips) > 2 * TALLEST * high:
        raise NotLaid("a hole or a notch is too large for rows as low as the plies' splits ask for")
    fixed = {}  # each height a line must lie at, and whether a tip's row asks for it
    for height in ends + ([] if met is None else list((np.asarray(met) - origin) @ across)):
        fixed[round(float(height), 9)] = False
    for tip in tips:
        for line in tip.lines(high):
            fixed[round(tip.middle + tip.beyond * line, 9)] = True
    heights = sorted(fixed)
    if fixed[heights[0]] or fixed[heights[-1]]:
        raise NotLaid("a hole or a notch lies too near the wall's edge")
    lines = [heights[0]]
    for low, top in zip(heights[:-1], heights[1:], strict=True):
        if top - low < 1e-6 * high:
            continue
        if top - low < high:
            raise NotLaid("two holes or notches, or one and a corner of the wall, ask for rows too near each other")
        steps = _steps(top - low, 2 * high, fixed[low], fixed[top], max(1.0, size_mm / high))
        lines += list(low + np.cumsum(steps))
    corners = np.array([p[end] for loop in wall["loops"] for p in loop["pieces"] for end in ("from_mm", "to_mm") if end in p], dtype=float) - origin
    lines = _at_corners(lines, corners @ across, heights)
    long = min(LONGER * high, max(size_mm, high))
    reach = float(np.abs(corners @ along).max()) + 10 * long
    margin = softens_mm if math.isfinite(softens_mm) else 0.0
    # the elements over a tip lie right over those of the line above it: a whole number of them, even as Gmsh wants, over the tip and beside it
    low, top = min(tips, key=lambda tip: tip.radius).over(high)
    if top - low > high:
        long = (top - low) / max(2, 2 * round((top - low) / (2 * long)))
    even = []
    for tip in tips:
        margin, (low, top) = max(margin, tip.radius / 4), tip.over(high)
        even.append((low - 2 * long * math.ceil((low - tip.spans[0] + margin) / (2 * long)),
                     top + 2 * long * math.ceil((tip.spans[1] + margin - top) / (2 * long))))
    places = _lengths(even, long, max(long, min(size_mm, FAR * softens_mm / finer, SLIM * high)), reach)
    return Rows(wall["id"], origin, along, across, np.array(lines), long, reach, tuple(tips), places, high)


def _lengths(even: list[tuple[float, float]], first: float, most: float, reach: float) -> tuple[tuple[float, float], ...]:
    """Where along the rows the elements begin or cease to grow, each place with their length there: `first` in the `even` spans, then each
    `GROWTH` longer than the one before going away from them, to `most`, out to the wall's `reach` both ways."""
    joined = []
    for low, top in sorted(even):
        if joined and low - joined[-1][1] < 8 * first:
            joined[-1][1] = max(joined[-1][1], top)
        else:
            joined.append([low, top])
    grows = (most - first) / GROWTH  # the way they take to grow from the one to the other
    places = [(-reach, min(most, first + GROWTH * max(joined[0][0] + reach, 0.0))), (joined[0][0] - grows, most)]
    for k, (low, top) in enumerate(joined):
        places += [(low, first), (top, first)]
        if k + 1 < len(joined):
            gap = joined[k + 1][0] - top
            places += [(top + grows, most), (top + gap - grows, most)] if gap > 2 * grows else [(top + gap / 2, first + GROWTH * gap / 2)]
    places += [(joined[-1][1] + grows, most), (reach, min(most, first + GROWTH * max(reach - joined[-1][1], 0.0)))]
    kept = []
    for at, long in sorted((min(max(at, -reach), reach), long) for at, long in places):
        if not kept or at - kept[-1][0] > 1e-6 * first:
            kept.append((at, long))
    return tuple(kept)


def _at_corners(lines: list[float], corners: np.ndarray, fixed: list[float]) -> list[float]:
    """The lines, each that is not `fixed` and lies within `CORNER` of its lower strip of a corner's height moved to that height."""
    moved = list(lines)
    for k in range(1, len(lines) - 1):
        near = corners[np.argmin(np.abs(corners - lines[k]))]
        if min(abs(lines[k] - height) for height in fixed) > 1e-6 and abs(near - lines[k]) <= CORNER * min(np.diff(lines[k - 1:k + 2])):
            moved[k] = float(near)
    return moved


def _steps(gap: float, first: float, from_hole: bool, to_hole: bool, most: float) -> np.ndarray:
    """Strips that fill a gap between two fixed lines: of the first's height beside a hole's, each higher going away from it."""
    if gap < 1.5 * first:
        return np.array([gap])
    if from_hole and to_hole and gap >= 3 * first:  # each higher to the middle, and lower again
        half = _steps(gap / 2, first, True, False, most)
        return np.concatenate([half, half[::-1]])
    if from_hole == to_hole:
        rows = np.full(max(1, round(gap / first)), 1.0)
    else:
        rows = [first]
        while sum(rows) < gap:
            rows.append(min(rows[-1] * (1 + HIGHER)**2, most * first))
        rows = np.array(rows if from_hole else rows[::-1])
    return rows * gap / rows.sum()


def of_a_checked_kind(rows: Rows, wall: dict, plies) -> bool:
    """Whether a wall laid in `rows` is of a kind whose breaking load was held against an independent calculation, pressed along the rows and
    by nothing else: one hole, or two slots straight opposite; a stack that reads the same from both sides, its plies all along the load or
    as much of it across the load as along; and no longer than those plates were (`LONGEST_CHECKED`)."""
    tips = rows.tips
    if len(tips) != 2:
        return False
    one, other = tips
    opposite = abs(one.begins - other.begins) <= rows.length and abs(one.ends - other.ends) <= rows.length and one.beyond != other.beyond
    ends = np.array([p[end] for loop in wall["loops"] for p in loop["pieces"] for end in ("from_mm", "to_mm") if end in p], dtype=float) - rows.origin
    at = ends @ rows.across
    if wall.get("holes"):
        shaped = len(wall["holes"]) == 1
    else:  # slots: each cut in from its edge by more than it is wide
        shaped = all(tip.spans[1] - tip.spans[0] < (tip.height - at.min() if tip.beyond > 0 else at.max() - tip.height) for tip in tips)
    if not (opposite and shaped):
        return False
    turn = [float(ply.angle_deg) - float(plies[0].angle_deg) for ply in plies]
    thick = [float(ply.thickness_m) for ply in plies]
    square = [int(round(t / 90.0)) % 2 for t in turn]
    same = all(plies[k].material == plies[-1 - k].material and square[k] == square[-1 - k] and abs(thick[k] - thick[-1 - k]) <= 1e-6 * thick[k] for k in range(len(plies)))
    odd = sum(t for t, way in zip(thick, square, strict=True) if way)
    crossed = abs(2 * odd - sum(thick)) <= 1e-6 * sum(thick)
    return same and (crossed or odd == 0.0) and float(np.ptp(ends @ rows.along)) <= LONGEST_CHECKED[0 if crossed else 1] + 1e-6


def beside_a_tip(rows: Rows, at_mm) -> bool:
    """Whether a place of the wall lies beside one of the tips its rows are laid for, within the tip's radius and a few elements of it."""
    offset = np.asarray(at_mm, dtype=float) - rows.origin
    s, t = float(offset @ rows.along), float(offset @ rows.across)
    return any(abs(t - tip.height) <= tip.radius / 2 + 5 * rows.high
               and max(tip.begins - s, s - tip.ends) <= tip.radius + 5 * rows.length for tip in rows.tips)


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
        near |= (np.abs(out) <= tip.radius / 2 + 3 * rows.high) & (off <= 2 * tip.radius + 3 * rows.length)
        edge = np.sqrt(np.maximum(tip.radius**2 - off**2, 0.0)) - MIDDLE * tip.radius  # the hole's edge there, over the split's height
        under, top = tip.lines(rows.high)
        over = (np.maximum(edge, under) + top) / 2  # its row's upper line, bent over the hole
        own |= (out >= under * (1 + 1e-6)) & (out <= over * (1 + 1e-6)) & (off <= 2 * tip.radius + 3 * rows.length)
    return np.where(near & ~own, HARDER, 1.0)


def add_lines(occ, wall: dict, rows: Rows, face: int) -> list[tuple[int, int]]:
    """What the wall, `face` of the model, is cut along: the rows' lines, the outermost at its edges left out, and the lines across them
    where the elements begin or cease to grow, but none so near a corner of the wall that it leaves a sliver. Only what of them lies on
    the wall is kept, so none cuts into another wall beside it."""
    low, top = rows.lines[0] - rows.length, rows.lines[-1] + rows.length
    ends = [[rows.origin + height * rows.across + side * rows.reach * rows.along for side in (-1, 1)] for height in rows.lines[1:-1]]
    corners = np.array([p[end] for loop in wall["loops"] for p in loop["pieces"] for end in ("from_mm", "to_mm") if end in p], dtype=float)
    corners = (corners - rows.origin) @ rows.along
    for at, long in rows.places[1:-1]:
        if np.abs(corners - at).min(initial=math.inf) > 2 * long:
            ends.append([rows.origin + at * rows.along + height * rows.across for height in (low, top)])
    lines = [(1, occ.addLine(*(occ.addPoint(*end) for end in pair))) for pair in ends]
    return [piece for piece in occ.intersect(lines, occ.copy([(2, face)]))[0] if piece[0] == 1]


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

    strips, count, straight, spans = [], {}, {}, {}
    for piece in pieces:
        loops, curves = occ.getCurveLoops(piece)
        if len(loops) != 1:
            raise NotLaid("a strip of the wall holds a whole hole")
        under, over, sides, corners = _four_sides([abs(int(tag)) for tag in curves[0]], ends, lambda p: at(p)[1], near)
        for curve in under + over:
            a, b = sorted(at(p)[0] for p in ends(curve))
            straight[curve], spans[curve] = model.getType(1, curve) == "Line", (a, b)
            count[curve] = max(1, round(rows.before(b) - rows.before(a))) if straight[curve] else max(2, round((b - a) / rows.length))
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
        first, last = (rows.long(place) for place in spans[curve])
        ratio = (last / first)**(1 / (n - 1)) if straight[curve] and n > 1 else 1.0
        if abs(ratio - 1) > 1e-9:  # told along the curve as Gmsh holds it
            begin = np.asarray(model.getValue(1, curve, [model.getParametrizationBounds(1, curve)[0][0]]), dtype=float) - rows.origin
            ratio = ratio if abs(float(begin @ rows.along) - spans[curve][0]) < abs(float(begin @ rows.along) - spans[curve][1]) else 1 / ratio
            model.mesh.setTransfiniteCurve(curve, n + 1, "Progression", ratio)
        else:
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
