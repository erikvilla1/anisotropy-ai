"""Plies that soften by their fracture energies as the loads rise, on our shell (F7b, ADR-0205 amendment 1): the crack band.

The ply discount of `facet_damage` drops a failed ply's stiffness at once, over its whole element, so where failure starts at a
peak of stress it gathers into the elements there and the load the part carries falls as they shrink (measured on a panel with
holes). Here each of Hashin's four modes, once reached, softens the ply in a straight line until the energy it has released per
unit of crack area is the mode's fracture energy, the softening spread over the element's length across the mode's crack (Bazant and Oh's
crack band, as Abaqus's damage evolution for Hashin's modes, Lapczyk and Hurtado 2007). The energy a crack takes is then the
same whatever the element's size, and so is the load the part carries.

Each element's ply is read at its middle, at the element's centroid (one point a ply, as a shell's section point), in its fibre
axes, with the stress it would carry undamaged (the effective stress):

- Onset is Hashin's (`facet_damage.hashin_ratios`). For each mode an equivalent displacement and stress, with L the element's
  length across the mode's crack, Oliver's (1989; `band_widths`, amendment 12; gamma12 the engineering shear strain):

      fibre tension       delta = L <s1> / E1                 sigma = <s1>
      fibre compression   delta = L <-s1> / E1                sigma = <-s1>
      matrix tension      delta = L sqrt(<e2>^2 + g12^2)      sigma = L (<s2><e2> + t12 g12) / delta
      matrix compression  delta = L sqrt(<-e2>^2 + g12^2)     sigma = L (<-s2><-e2> + t12 g12) / delta

  A fibre mode's delta is the strain along the fibres with the sideways stress's share, -nu12 s2 / E1, taken off (e1 + nu12 s2 / E1
  = s1 / E1, s1 the effective stress): with L <e1> a ply also pulled sideways would soften from F - nu12 s2 and not from its strength.
  At onset, delta0 = delta / sqrt(F) and sigma0 = sigma / sqrt(F), F the mode's index, and the displacement it fails at is
  deltaf = 2 G / sigma0, G the mode's fracture energy. In a matrix mode G is the share of the mode I and mode II energies the
  normal and shear work take at onset.
- Damage comes in teeth (sequentially linear analysis, Rots and Invernizzi): tooth i leaves a mode 1 - d_i = `TOOTH`^i of its
  stiffness, a fibre mode in teeth of 0.8 and a matrix mode in coarser teeth of 0.3, and the last leaves it `LEFT` (amendment 12:
  what a broken ply keeps pulls across its open crack by the crack's opening over the element's length, so a thousandth, as the ply
  discount keeps, held a long crack shut the more the finer its elements). The part is linear at any fixed damage, so each step solves it once at its stated
  loads (or moves) and finds the factor on them at which the next tooth is reached anywhere: a fresh mode at Hashin's onset, a
  softening one where its equivalent displacement reaches the place set for its next tooth. Every tooth reached within
  `TOGETHER` of that factor is taken (0.2 % for a fibre mode, whose cracks set the ultimate load; 3 % for a matrix mode, whose
  cracks spread over many elements), and the part is solved again. No iteration, so nothing can settle while a crack still runs.
  A fibre crack starts along one line across the fibres (amendment 2): of the elements reaching a fibre mode for the first time in
  a step, those on the plane through the first across its ply's fibres; the rest follow as the crack loads them. A part in one
  state all over would otherwise soften in every element together, nothing unloading, and carry on past its strength.
- Each started mode follows the straight softening line from (delta0, sigma0) to deltaf = 2 G / sigma0, whose energy released by
  damage d is known in closed form (`line_energy`). At each step the energy the part gives up (its moves, the work-conjugate of
  its loads, held: 1/2 f^2 C (1 - C/C') under loads, C the compliance) is shared among the teeth taken as each would release it at
  a held strain, and each mode's next tooth is placed where, given up in the same proportion, its energy reaches the line's by
  that tooth's damage; the last tooth takes the rest of G. So each mode releases G per unit of crack area whatever the tooth size
  and the element's size (checked on a pulled strip to 0.1 %). No tooth is placed above `BELOW` of the mode's stress at onset: a
  softening mode does not carry its strength again, which the energy alone would have it do where nothing unloads into it.
- Where the element is too long for its energy (deltaf <= delta0: the line would snap back) the mode fails at once, as a ply
  discount, and the answer names the largest element that would soften.
- Where a mode is reached with no opening of its own (amendment 7) it fails at once too. A ply held from narrowing by the plies
  across it reaches matrix tension by its transverse stress while its strain across the fibres is a squeeze and it is not
  sheared: <e2> and gamma12 are both nothing, so delta0 is nothing but the solve's rounding, and a softening line drawn from it
  places every later tooth by that rounding. `OPENS` is the share of the element's length times the ply's strain under which an
  onset's delta is taken as none.
- The ply keeps E1 (1 - df), E2 (1 - dm), G12 (1 - ds) and nu12 (1 - df), df and dm the larger of each pair's modes and
  1 - ds = (1 - dft)(1 - dfc)(1 - dmt)(1 - dmc): Abaqus's damaged stiffness, written as a lamina. The stress it would carry
  undamaged, which the modes are read with, is the damaged stiffness's stress over what each modulus keeps, as Abaqus's
  effective stress: a fibre crack's opening pulls nothing across through the Poisson's ratio it lost.

The ultimate load is not the highest tooth where a break grows, since each new element of a break needs a peak of load that is the
mesh's: it is read at the load that does the work of one step of the break (`breaking_load`, amendment 12), and the damage answered
is the state where that step begins. A fibre mode begins at `BESIDE` times its strength on the fibres of a break beside it.

Under loads the part has given way once, its fibres breaking, a fibre's tooth is reached only below `GAVE_WAY` of the largest, or the
load has fallen that far by the work of the last steps (`fallen`): a crack's teeth dip the load a little as it runs, and a part under
its loads does not follow its curve back up from a deep fall, but matrix cracks alone that dip it as they run across a ply stop where
the fibres still carry the loads, and one matrix tooth far down takes next to no energy. Or once it is `COLLAPSE` times softer under its
loads than at the start (what it carries after, on the plies'
residual stiffness, is not a load it takes). Where only moving supports load the part (amendment 2), the force is the one the moves
work against, the ultimate is the move at the largest force so read, and the curve is followed until the part is that soft and every crack
started has opened ("traced"); or it is that soft, the cracks of the last step have opened and the next tooth needs the supports
moved further than they have been (the cracks left part open in what unloaded are not opened by pulling the broken part on).
Where plies still whole then hold most of its work it is not broken but bent, as an unsymmetric laminate bends once its
other plies crack, short of the end ("bent", amendment 8). Or, with fibres breaking, the curve has turned back under the move of its largest force and the
force is under `FELL` of the largest, or under `GAVE_WAY` of it after a long fall (`PATIENCE`): the cracks run with the supports held,
and the rest of the fall is not followed. Matrix cracks never end it alone.

SI units throughout (fracture energies in J/m^2).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace

import numpy as np

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply, abd_matrices, ply_interfaces
from anisotropy_engine.rotation import transformed_reduced_stiffness

from .facet_damage import DISCOUNT, _reach, hashin_ratios
from .facet_shell import FacetShell, FacetSolution, Glued, Laminate, Tie, element_frames, least_shear
from .facet_steps import READ, SteppedShell, TooMuchWork
from .factoring import one_processor
from .mesh import KernelError

TOOTH = (0.8, 0.8, 0.3, 0.3)  # each tooth of a mode's saw-tooth leaves it this share of its stiffness (fibre, fibre, matrix, matrix)
TOGETHER = (0.002, 0.002, 0.03, 0.03)  # a mode's teeth reached within this share above the lowest factor are taken in the same step
SPLIT_TOOTH, SPLIT_TOGETHER = 0.6, 0.01  # the matrix modes' where the elements lie in rows along the fibres (`splits`): rows side by side reach
# their strength within a per cent or two of each other beside a hole, and the split is to run in the one it runs in at the least load. With the
# coarse teeth the row that is taken first loses 70 % of its stiffness at once and the split runs on there, whichever it is
COLLAPSE = 10.0  # the part has given way once it is this many times softer under its loads than at the start
RUN_OFF, RUN_STEPS = 0.7, 100  # under loads, on elements laid along the fibres, the splits have run off with it once the load that does the work
# of so many steps, and the load now, are under this share of the largest: the rest of the fall is the splits' running on, not read
GAVE_WAY = 0.8  # under loads, with fibres breaking, the part has given way once its load falls below this share of its largest
BESIDE = 1.05  # a fibre mode begins at this many times its strength where the same ply's has begun on the same fibres near it (`on_its_fibres`)
ALONG = np.cos(np.radians(10.0))  # two elements' plies whose fibres lie within 10 degrees are one ply, the same place in the stack and material
AT_REST = TOOTH[0] ** -0.5  # a fibre crack begun is at rest where its next tooth needs this many times the load: a tooth's height, so that what it
# carries lies under its softening line, not on a tooth above it, and the part holds that load whatever its elements
BELOW = 0.999  # a softening mode's later teeth are placed at this share of its onset's stress at most
LEFT = 1e-6  # of its stiffness, what a ply keeps in what has broken through: so little that a crack wide open pulls nothing across itself
# (1e-5 and 1e-7 give the same load to 0.01 %)
PATIENCE = 300  # under moves, with fibres breaking, the solves the curve is followed past its largest force before how far it has fallen is asked,
# or as many as it took to reach it where that is more: a force that still hangs (`HANGS`) has a break spread over many rows of elements; one
# that falls is followed on until it is under `GAVE_WAY` of its largest, not to `FELL`, for `LONGEST_FALL` times as many solves at most
HANGS = 0.9  # a force hangs while the largest of its last teeth, as many as one element's fibres take, is over this share of its largest:
# the breaks spread over many rows hung at 0.92 to 1.00 (ADR-0205 amendment 6), one that runs falls by more over as many solves
LONGEST_FALL = 3
FELL = 0.5  # under moves, with fibres breaking and cracks running at a held move, it has given way once its force is below this share
MOST_SOLVES = 4000
OPENS = 1e-9  # a mode opens a crack of its own when its delta at onset is over this share of its element's length times its ply's strain


@dataclass(frozen=True)
class Energies:
    """A ply material's fracture energies per unit crack area, J/m^2: fibre tension and compression (longitudinal fracture), matrix
    mode I and mode II (transverse fracture). With `by_mode` the two matrix energies are stated for Hashin's modes and not for the
    crack's opening and sliding, as Abaqus's damage evolution states them: the first is matrix tension's whatever its shear, the
    second matrix compression's."""

    fibre_tension: float
    fibre_compression: float
    matrix_mode_one: float
    matrix_mode_two: float
    by_mode: bool = False


@dataclass(frozen=True)
class Splits:
    """A part whose elements lie in rows along its plies' fibres, for the splits that run between them (ADR-0205 amendment 13): its matrix
    softens in finer teeth (`SPLIT_TOOTH`), and a split sheared along the rows takes the plies' energy per unit of split. A ply across the rows is
    sheared in the split's own band, not in cracks of its own an element's length apart, so what it takes there is not to hang on how long
    the elements are. `along` (ne, 3), each element's rows' unit direction, nothing where it lies in none; `harder` (ne,), how many times
    its strength a matrix mode begins at: over one beside a tip in the rows a split needs more load to run in than in the tip's own."""

    along: np.ndarray
    harder: np.ndarray


@dataclass
class Softening:
    first_factor: float | None
    ultimate_factor: float | None
    stopped: str  # "gave way", "free to move", "traced", "bent", "solves"
    curve: list[tuple[float, float, float]] = field(default_factory=list)  # (factor, largest displacement m, work of the loads /factor)
    pull: list[float] = field(default_factory=list)  # under moves, each curve point's force on the moved supports times their stated moves, J
    step: np.ndarray | None = None  # (ne, plies, 4) the curve point each mode was first reached at, -1 where it was not
    at_ultimate: np.ndarray | None = None  # (ne, plies, 4) each mode's damage just before the step of the ultimate load
    damage: np.ndarray | None = None  # (ne, plies, 4) each mode's damage at the ultimate load (or the last converged factor)
    onset: np.ndarray | None = None  # (ne, plies, 4) the factor each mode was first reached at, inf where it was not
    beginning: np.ndarray | None = None  # (ne, plies, 4) under loads, the modes that begin at the ultimate load itself
    too_long: np.ndarray | None = None  # (ne, plies, 4) modes whose element was too long to soften, failed at once
    longest: np.ndarray | None = None  # (ne, plies, 4) the longest element each reached mode would soften in, m
    solves: int = 0
    work: float = 0.0  # what the solves took, counted and not timed (`facet_steps.SteppedShell.work`)
    last: FacetSolution | None = None
    reactions: list[np.ndarray] = field(default_factory=list)  # each converged factor's reactions (n, 6)
    top: int | None = None  # the curve point the ultimate is read at: where the step of the break that sets it begins (`breaking_load`)
    fell_to: float = FELL  # under moves, the share of its largest force the curve was to be followed down to where the run ended
    of_top: float = 1.0  # the ultimate's load over the load at that point, which is a tooth's: 1 where no break grows
    dissipated: float = 0.0  # the energy the cracks took, J: what the part gave up at each step of its damage, its moves held


def scaled(solution: FacetSolution, factor: float) -> FacetSolution:
    """The solution of the loads times `factor`: the part is linear at a fixed damage."""
    return replace(solution, displacement=factor * solution.displacement, reaction=factor * solution.reaction,
                   strain=factor * solution.strain, curvature=factor * solution.curvature, shear_strain=factor * solution.shear_strain,
                   section_force=factor * solution.section_force, moment=factor * solution.moment,
                   shear_force=factor * solution.shear_force, free_residual=factor * solution.free_residual)


def characteristic_lengths(shell: FacetShell) -> np.ndarray:
    """Each element's characteristic length, the square root of its area (m), as Abaqus takes a shell element's."""
    xyz = shell.nodes[shell.elements]
    return np.sqrt(0.5 * np.linalg.norm(np.cross(xyz[:, 2] - xyz[:, 0], xyz[:, 3] - xyz[:, 1]), axis=1))


def band_widths(shell: FacetShell, plies: Sequence[list[Ply]], base: np.ndarray) -> np.ndarray:
    """Each element's length across each mode's crack, (ne, plies, 4), m: Oliver's length (1989), the distance a crack through the
    element's middle opens over, which is one over the slope there of the shape functions of the corners ahead of the crack. For a
    four cornered element that is twice its area over the sum of its two diagonals' extents along the crack. A fibre mode's crack
    runs across its ply's fibres and a matrix mode's along them, whatever the element's own sides: on a square whose sides lie so it is
    its side, and on one turned 45 degrees its diagonal, where a row of elements side by side takes the energy of one crack."""
    xyz = shell.nodes[shell.elements]
    area = 0.5 * np.linalg.norm(np.cross(xyz[:, 2] - xyz[:, 0], xyz[:, 3] - xyz[:, 1]), axis=1)
    rotation = element_frames(shell).rotation
    flat = np.einsum("eni,eai->ena", xyz, rotation[:, :2])  # each corner in its element's plane
    diagonals = np.stack([flat[:, 2] - flat[:, 0], flat[:, 3] - flat[:, 1]], axis=1)
    out = np.ones((shell.element_count, max(len(stack) for stack in plies), 4))
    for s, stack in enumerate(plies):
        members = np.flatnonzero(base == s)
        for k, ply in enumerate(stack):
            c, s_ = np.cos(np.radians(ply.angle_deg)), np.sin(np.radians(ply.angle_deg))
            for modes, along in ((slice(0, 2), (-s_, c)), (slice(2, 4), (c, s_))):
                extents = np.abs(diagonals[members] @ np.asarray(along)).sum(axis=1)
                out[members, k, modes] = (2 * area[members] / extents)[:, None]
    return out


def longer_than_high(shell: FacetShell, along: np.ndarray, length: np.ndarray) -> np.ndarray:
    """Each element's ply's length across its matrix crack over the element's height across its row (ne, plies): what a split's shear energy
    in that ply is multiplied by, so that it is taken per unit of split (`Splits`); 1 for a ply along the rows, and where there are none."""
    xyz = shell.nodes[shell.elements]
    ahead = sum(np.abs(((xyz[:, a] - xyz[:, b]) * along).sum(axis=1)) for a, b in ((2, 0), (3, 1)))  # the diagonals' reach, as `band_widths`
    high = 2 * characteristic_lengths(shell) ** 2 / np.where(ahead > 0, ahead, 1.0)
    return np.where((ahead > 0)[:, None], length[:, :, 2] / high[:, None], 1.0)


def on_its_fibres(shell: FacetShell, centre: np.ndarray, e: int, fibres: np.ndarray, across: np.ndarray, width: float, near: float,
                  same: np.ndarray) -> np.ndarray:
    """The elements on the fibres that run through element `e` (its own index among them): their middles within half its `width` of the
    fibre through its middle, within `near` along it, of the `same` ply, and joined to it by such elements, corner to corner. A hole or
    a free edge between cuts the fibres."""
    gap = centre - centre[e]
    could = np.flatnonzero(same & (np.abs(gap @ across) < 0.5 * width) & (np.abs(gap @ fibres) <= near))
    corners = shell.elements[could]
    reached = could == e
    while True:
        more = reached | np.isin(corners, corners[reached]).any(axis=1)
        if (more == reached).all():
            return could[reached]
        reached = more


@dataclass(frozen=True)
class Start:
    """A fibre mode's beginning in one element's ply: the curve point it began at, the element's own breaking energy (J), the length of
    the material a break's softening takes (m), the elements beside it a break goes on into, of the same ply and off its fibres, and its
    width along the crack (m)."""

    point: int
    element: int
    ply: int
    energy: float
    near: float
    next_ones: np.ndarray
    width: float = 0.0


def same_work(load: np.ndarray, given: np.ndarray, rise: np.ndarray, begin: int, end: int) -> float:
    """The one load that does the work the loads of the curve points `begin` to `end` (not itself) do on the damage taken there: its
    square is twice the energy `given` up over the `rise` in compliance. The largest of them where the damage left the part no softer."""
    softer = float(rise[begin:end].sum())
    most = float(load[begin:end].max())
    return min(float(np.sqrt(2 * given[begin:end].sum() / softer)), most) if softer > 0 else most


def split_load(load: np.ndarray, given: np.ndarray, rise: np.ndarray, point: int, cracks: np.ndarray | None) -> float:
    """The load a part holds at a curve point where its fibre breaks rest and its plies split: the load that does the work of the split's
    next step, over the breaking energy of the matrix cracks that began last (`cracks`, J at each point), and never more than the point's
    own. Nothing where the run ends inside that step."""
    begun = np.flatnonzero(cracks[: point + 1]) if cracks is not None else ()
    if not len(begun):
        return float(load[point])
    end = point + int(np.searchsorted(np.cumsum(given[point:]), cracks[begun[-1]])) + 1
    return min(float(load[point]), same_work(load, given, rise, point, end)) if end <= len(given) else 0.0


def energy_begun(starts: Sequence[Start]) -> dict[int, float]:
    """The breaking energy (J) of all the fibre modes that began at each curve point, by point: a laminate's plies break through one
    element together, and a plate's even ends run together, so a step of the break takes the energy of them all."""
    own: dict[int, float] = {}
    for start in starts:
        own[start.point] = own.get(start.point, 0.0) + start.energy
    return own


def same_end(one: Start, other: Start, centre: np.ndarray) -> bool:
    """Whether two fibre modes are one end of a break, an element further on: of the same ply, within the softening length of each other."""
    return one.ply == other.ply and float(np.linalg.norm(centre[one.element] - centre[other.element])) <= max(one.near, other.near)


def begun_inside(starts: Sequence[Start], ends: Sequence[Start], begin: int, end: int, centre: np.ndarray) -> list[Start]:
    """`ends`, and each other end of the break that began from the curve point `begin` to before `end`, once each however far it went."""
    found = list(ends)
    for start in starts:
        if begin <= start.point < end and not any(same_end(start, known, centre) for known in found):
            found.append(start)
    return found


def steps_over(given: np.ndarray, starts: Sequence[Start], centre: np.ndarray) -> tuple[list[int], list[Start]]:
    """The curve point each start's step of the break is over at, past the last point where the run ends inside it; and the ends that ran
    as the last began, its own among them.

    A step is over once every end that runs has gone on by one element: where the next element begins beside its own, and the cracks have
    taken the breaking energy of all that began with it (`energy_begun`). Where the next does not begin beside it only the energy says
    when, and the cracks' work goes to every end that runs: such a step takes the energy of one element of each other end that began
    inside it too, and is not over before one that still ran as it began. An end that goes on a little way off is the same end."""
    took = np.concatenate([[0.0], np.cumsum(given)])
    begun = {(start.element, start.ply): start.point for start in reversed(starts)}
    beside = [[at for e in start.next_ones if (at := begun.get((int(e), start.ply), -1)) > start.point] for start in starts]
    own = energy_begun(starts)

    def taken(since: int, energy: float) -> int:
        return int(np.searchsorted(took, took[since] + energy))

    spent = {}  # by the point ends began at, where the cracks have taken the energy of an element of each and of those begun inside
    for at in own:
        together, before, end = [start for start in starts if start.point == at], -1, taken(at, own[at])
        while end > before:
            before = end
            end = max(end, taken(at, sum(start.energy for start in begun_inside(starts, together, at + 1, end, centre))))
        spent[at] = end

    def running(at: int) -> list[Start]:
        return [start for start, goes_on in zip(starts, beside, strict=True) if start.point < at < spent[start.point] and not goes_on
                and not any(start.point < later.point <= at and same_end(start, later, centre) for later in starts)]

    last = max(own)
    return [max(min(goes_on), taken(start.point, own[start.point])) if goes_on else
            max([spent[start.point]] + [spent[other.point] for other in running(start.point)])
            for start, goes_on in zip(starts, beside, strict=True)], [start for start in starts if start.point == last] + running(last)


def breaking_load(load: np.ndarray, given: np.ndarray, rise: np.ndarray, starts: Sequence[Start], centre: np.ndarray,
                  at_rest: np.ndarray | None = None, cracks: np.ndarray | None = None) -> tuple[int, float]:
    """The load a part breaks at, from its curve of teeth: the curve point it is read at and the load over that point's (ADR-0205
    amendment 12). `load` is each point's load (or force), `given` the energy its damage gave up (J) and `rise` the compliance it added.

    A break that grows needs a peak of load for each new element, and the load falls while that element softens until the next begins.
    The peaks are the mesh's and shrink with it; the load that does the same work over one step of the break is not. So a fibre break
    that begins on its own is read at the load it begins at: none begun before it within its softening length, and no end begun before
    it still running, for the load it would begin at then is a peak of that end's teeth, not the part's. And every step of a
    break is read by its work, from an element's beginning to the next one's beside it, and until the cracks have taken the breaking
    energy of all that began with it (`energy_begun`). However many ends run at once, a step is over when its own end has moved on by
    an element. The next need not begin beside it: where matrix cracks and crushing spread, the break goes on at another place, and the
    step is over with the energy of one element of each end that ran in it, whether or not they began together (`steps_over`): over one
    end's alone it would be read at half a step, near its peak. Where the plies split along their fibres while the breaks begun are `at_rest`
    (`AT_REST`) the load is one the part holds, as before any fibre broke. It is a peak of the split's own teeth, so it is read by its work too,
    from that point until the cracks have taken the energy of the matrix cracks that began last (`cracks`, J at each curve point), and as it
    stands where none has begun. A step the run ends inside is not read, but where the last fibre break to begin stops
    and the load rises past the one it began at, that later peak is read over as much of the cracks' work before it, again that of every
    end still running. The largest of these, and of the loads before any fibre broke, is the load."""
    count = len(load)
    peak = int(count - 1 - np.argmax(load[::-1]))
    if not starts:
        return peak, 1.0
    first_in = {}  # the curve point each element's fibres first began to break at
    for start in starts:
        first_in[start.element] = min(first_in.get(start.element, count), start.point)
    broken, since = np.array(list(first_in)), np.array(list(first_in.values()))
    before = load[: min(start.point for start in starts) + 1]
    best = (float(before.max()), int(np.argmax(before)))
    if at_rest is not None and at_rest.any():
        for point in np.flatnonzero(at_rest):
            best = max(best, (split_load(load, given, rise, int(point), cracks), int(point)))
    took = np.concatenate([[0.0], np.cumsum(given)])
    ends, running = steps_over(given, starts, centre)
    for start, end in zip(starts, ends, strict=True):
        earlier = broken[since < start.point]
        quiet = not any(other.point < start.point <= over for other, over in zip(starts, ends, strict=True))  # no end begun before it runs
        if quiet and (not earlier.size or np.linalg.norm(centre[earlier] - centre[start.element], axis=1).min() > start.near):
            best = max(best, (float(load[start.point]), start.point))
        if end <= len(given):
            best = max(best, (same_work(load, given, rise, start.point, end), start.point))
    last = running[0].point
    if last + 1 < len(given):
        top = last + 1 + int(np.argmax(load[last + 1: len(given)]))
        if load[top] > load[last]:
            begin, after = last, top + 1
            while begin < after:  # an element of every end that still ran as the last began, and of every one begun inside
                after = begin
                wanted = sum(start.energy for start in begun_inside(starts, running, begin, last, centre))
                begin = max(0, int(np.searchsorted(took, took[top + 1] - wanted, side="right")) - 1)
            best = max(best, (same_work(load, given, rise, begin, top + 1), top))
    value, point = best
    return point, value / float(load[point])


def fallen(load: Sequence[float], given: Sequence[float], rise: Sequence[float], starts: Sequence[Start], under: float) -> bool:
    """Whether the load has fallen below `under` by its work: the load that does the work of the last steps, as many as
    took the breaking energy of the last fibres to begin (`energy_begun`), all of them since the first fibre began."""
    last = starts[-1].point
    wanted, taken, softer, most = sum(s.energy for s in starts if s.point == last), 0.0, 0.0, 0.0
    for at in range(len(given) - 1, starts[0].point - 1, -1):
        taken, softer, most = taken + given[at], softer + rise[at], max(most, load[at])
        if taken >= wanted:
            return softer > 0 and min(np.sqrt(2 * taken / softer), most) < under
    return False


def worked_at(given: Sequence[float], rise: Sequence[float], steps: int) -> float:
    """The one load that does the work of the last `steps` steps, or no limit where there are fewer or the part grew no softer."""
    softer = sum(rise[-steps:])
    return float(np.sqrt(2 * sum(given[-steps:]) / softer)) if len(given) >= steps and softer > 0 else np.inf


def members_of(base: np.ndarray, count: int) -> list[np.ndarray | slice]:
    """Each of `count` sections' elements, as an index of them; all of them where one section holds them, which takes no copy."""
    return [slice(None) if (base == s).all() else np.flatnonzero(base == s) for s in range(count)]


def ply_strains(solution: FacetSolution, plies: Sequence[list[Ply]], base: np.ndarray) -> np.ndarray:
    """Each element's plies' strain at their middles at its centroid, in each ply's fibre axes (ne, plies, 3): e1, e2, g12."""
    ne = solution.strain.shape[0]
    count = max(len(stack) for stack in plies)
    out = np.zeros((ne, count, 3))
    for stack, members in zip(plies, members_of(base, len(plies)), strict=True):
        z = np.asarray(ply_interfaces(list(stack)))
        for k, ply in enumerate(stack):
            middle = 0.5 * (z[k] + z[k + 1])
            e = solution.strain[members] + middle * solution.curvature[members]
            c, s_ = np.cos(np.radians(ply.angle_deg)), np.sin(np.radians(ply.angle_deg))
            out[members, k, 0] = c * c * e[:, 0] + s_ * s_ * e[:, 1] + c * s_ * e[:, 2]
            out[members, k, 1] = s_ * s_ * e[:, 0] + c * c * e[:, 1] - c * s_ * e[:, 2]
            out[members, k, 2] = -2 * c * s_ * e[:, 0] + 2 * c * s_ * e[:, 1] + (c * c - s_ * s_) * e[:, 2]
    return out


def unbroken_share(solution: FacetSolution, plies: Sequence[list[Ply]], base: np.ndarray, tooth: np.ndarray, work: float) -> float:
    """The share of the part's `work` (twice its strain energy, J) that what is still whole holds: all the work of a ply no crack has
    begun in, `tooth` (ne, plies, 4) all none, and the fibres' own along themselves in a ply only its matrix has cracked. In a part in
    two every path crosses cracked plies' residual stiffness, which then holds nearly all of it: this is near one over how many
    times softer the part is."""
    area, held = characteristic_lengths(solution.shell) ** 2, 0.0
    uncracked, fibres = ~(tooth > 0).any(axis=2), ~(tooth[:, :, :2] > 0).any(axis=2)
    for s, stack in enumerate(plies):
        members = np.flatnonzero(base == s)
        z = np.asarray(ply_interfaces(list(stack)))
        for k, ply in enumerate(stack):
            c, s_ = np.cos(np.radians(ply.angle_deg)), np.sin(np.radians(ply.angle_deg))
            along = np.array([c * c, s_ * s_, c * s_])
            t, curved = z[k + 1] - z[k], solution.curvature[members]
            middle = solution.strain[members] + 0.5 * (z[k] + z[k + 1]) * curved
            for which, stiffness in ((uncracked, transformed_reduced_stiffness(ply.material, ply.angle_deg)),
                                     (fibres & ~uncracked, ply.material.E1 * np.outer(along, along))):
                per_area = t * np.einsum("ei,ij,ej->e", middle, stiffness, middle) + t**3 / 12 * np.einsum("ei,ij,ej->e", curved, stiffness, curved)
                held += float((area[members] * which[members, k] * per_area).sum())
    return held / max(work, 1e-300)


def softened(lamina: Lamina, d: np.ndarray) -> Lamina:
    """The lamina a ply keeps with its four modes' damage `d` (in `MODES` order), as Abaqus's damaged stiffness."""
    df, dm = max(d[0], d[1]), max(d[2], d[3])
    ds = 1 - (1 - d[0]) * (1 - d[1]) * (1 - d[2]) * (1 - d[3])
    keep = lambda x: max(1 - x, LEFT)  # noqa: E731
    return lamina.model_copy(update={"E1": lamina.E1 * keep(df), "E2": lamina.E2 * keep(dm), "G12": lamina.G12 * keep(ds),
                                     "nu12": lamina.nu12 * keep(df)})


def effective_stress(strain: np.ndarray, lamina: Lamina, d: np.ndarray) -> np.ndarray:
    """The stress (n, 3) a ply at damage `d` (n, 4) would carry undamaged, as Abaqus reads it: the damaged stiffness's stress, each
    part over what its modulus keeps. A fibre crack's opening then pulls nothing across through the Poisson's ratio it lost."""
    df, dm = np.maximum(d[:, 0], d[:, 1]), np.maximum(d[:, 2], d[:, 3])
    keep_f, keep_m = np.maximum(1 - df, LEFT), np.maximum(1 - dm, LEFT)
    nu12, nu21 = lamina.nu12 * keep_f, lamina.nu12 * lamina.E2 * keep_m / lamina.E1
    under = 1 - nu12 * nu21
    e1, e2, g = strain[:, 0], strain[:, 1], strain[:, 2]
    return np.stack([(lamina.E1 * e1 + nu12 * lamina.E2 * keep_m / keep_f * e2) / under,
                     (lamina.E2 * e2 + nu12 * lamina.E2 * e1) / under, lamina.G12 * g], axis=1)


def equivalent(strain: np.ndarray, stress: np.ndarray, length: np.ndarray, along: float) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each mode's equivalent displacement and stress (n, 4), and the share of a matrix mode's work its shear does (n, 4). `along` is
    the ply's undamaged modulus along its fibres (E1). A fibre mode's displacement is its length times the effective stress over E1:
    the strain along the fibres with the sideways stress's share, -nu12 s2 / E1, taken off. A ply pulled sideways too then reaches its
    strength at the same displacement and softens from its strength itself, not from its strength less nu12 s2."""
    e2, g = strain[:, 1], strain[:, 2]
    s1, s2, t = stress[:, 0], stress[:, 1], stress[:, 2]
    pos = lambda x: np.maximum(x, 0.0)  # noqa: E731
    delta = np.zeros((len(strain), 4))
    sigma = np.zeros_like(delta)
    shear = np.zeros_like(delta)
    delta[:, 0], sigma[:, 0] = length[:, 0] * pos(s1) / along, pos(s1)
    delta[:, 1], sigma[:, 1] = length[:, 1] * pos(-s1) / along, pos(-s1)
    for m, sign in ((2, 1.0), (3, -1.0)):
        normal_work = pos(sign * s2) * pos(sign * e2)
        shear_work = np.abs(t * g)
        delta[:, m] = length[:, m] * np.sqrt(pos(sign * e2) ** 2 + g ** 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            sigma[:, m] = np.where(delta[:, m] > 0, length[:, m] * (normal_work + shear_work) / delta[:, m], 0.0)
            shear[:, m] = np.where(normal_work + shear_work > 0, shear_work / (normal_work + shear_work), 0.0)
    return delta, sigma, shear


def read_plies(solution: FacetSolution, plies: Sequence[list[Ply]], of: Sequence[np.ndarray | slice], damage: np.ndarray, length: np.ndarray,
               across: Sequence[Sequence[float | None]] | None, tooth: np.ndarray, last: np.ndarray, delta0: np.ndarray, reach: np.ndarray
               ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Every ply's strain at its middle and the stress it would carry undamaged there (ne, plies, 3), and the factor on the loads at which
    each mode takes its next tooth (ne, plies, 4), infinite where it takes none. `ply_strains`, `effective_stress` and
    `facet_damage.hashin_ratios` in one pass, a column of one ply at a time in the same operations, so the same numbers to the last
    bit; `equivalent` only where a mode has begun. A run reads every ply hundreds of times, and that was most of its time."""
    ne, count = tooth.shape[:2]
    strains, stresses = (np.zeros((ne, count, 3), order="F") for _ in range(2))
    trigger = np.full((ne, count, 4), np.inf, order="F")
    with np.errstate(divide="ignore", invalid="ignore", over="ignore"):
        for s, (stack, here) in enumerate(zip(plies, of, strict=True)):
            epsilon, kappa = (values[here].T.copy() for values in (solution.strain, solution.curvature))
            z = np.asarray(ply_interfaces(list(stack)))
            for k, ply in enumerate(stack):
                lamina, strengths = ply.material, ply.material.strengths
                middle = 0.5 * (z[k] + z[k + 1])
                x, y, xy = (epsilon[i] + middle * kappa[i] for i in range(3))
                c, s_ = np.cos(np.radians(ply.angle_deg)), np.sin(np.radians(ply.angle_deg))
                e1 = c * c * x + s_ * s_ * y + c * s_ * xy
                e2 = s_ * s_ * x + c * c * y - c * s_ * xy
                g = -2 * c * s_ * x + 2 * c * s_ * y + (c * c - s_ * s_) * xy
                df, dm = (np.maximum(damage[here, k, m], damage[here, k, m + 1]) for m in (0, 2))
                keep_f, keep_m = np.maximum(1 - df, LEFT), np.maximum(1 - dm, LEFT)
                nu12, nu21 = lamina.nu12 * keep_f, lamina.nu12 * lamina.E2 * keep_m / lamina.E1
                under = 1 - nu12 * nu21
                s1 = (lamina.E1 * e1 + nu12 * lamina.E2 * keep_m / keep_f * e2) / under
                s2 = (lamina.E2 * e2 + nu12 * lamina.E2 * e1) / under
                t = lamina.G12 * g
                for kept, columns in ((strains, (e1, e2, g)), (stresses, (s1, s2, t))):
                    for i, column in enumerate(columns):
                        kept[here, k, i] = column
                shear = (t / strengths.F6) ** 2
                pulled, pressed = s2 >= 0, s2 < 0
                index = [(np.maximum(s1, 0.0) / strengths.F1t) ** 2, (np.minimum(s1, 0.0) / strengths.F1c) ** 2,
                         ((s2 / strengths.F2t) ** 2 + shear) * pulled, ((s2 / strengths.F2c) ** 2 + shear) * pressed]
                at = [1.0 / np.sqrt(each) for each in index]
                if across is not None and (own := across[s][k]) is not None:
                    a = ((s2 / (2.0 * own)) ** 2 + shear) * pressed
                    b = ((strengths.F2c / (2.0 * own)) ** 2 - 1.0) * s2 / strengths.F2c * pressed
                    root = b + np.sqrt(b * b + 4.0 * a)
                    at[3] = np.where(root > 0, 2.0 / np.maximum(root, 1e-300), np.inf)
                for m in range(4):
                    trigger[here, k, m] = at[m]
        begun = np.nonzero(tooth > 0)
        if begun[0].size:
            e, k, m = begun
            along = np.zeros((len(plies), count))
            for s, stack in enumerate(plies):
                along[s, :len(stack)] = [ply.material.E1 for ply in stack]
            in_section = np.zeros(ne, dtype=int)
            for s, here in enumerate(of):
                in_section[here] = s
            delta = equivalent(strains[e, k], stresses[e, k], length[e, k], along[in_section[e], k])[0][np.arange(e.size), m]
            going = tooth[begun] < last[begun]
            trigger[begun] = np.where(going & (delta > 0), delta0[begun] * reach[begun] / delta, np.inf)
        trigger[~((trigger > 0) & (trigger < np.inf))] = np.inf
    return strains, stresses, trigger


def _sections(shell: FacetShell, plies: Sequence[list[Ply]], base: np.ndarray, damage: np.ndarray,
              known: dict[tuple[int, bytes], Laminate] | None = None) -> FacetShell:
    """The shell with each damaged element's laminate as its plies' damage leaves it, an undamaged one its base section. Elements of
    one section at one damage share a laminate, kept in `known` from solve to solve. A damaged element keeps of its drilling tie what its
    laminate keeps of its least shear stiffness: a tie as stiff as the fibres left whole would carry a load from one side of a split to
    the other, more the further they slide."""
    damaged = np.flatnonzero(damage.reshape(len(base), -1).max(axis=1) > 0)
    known = {} if known is None else known
    sections = list(shell.sections)
    section_of, tied = base.copy(), np.ones(len(base))
    placed: dict[tuple[int, bytes], int] = {}
    keeps: dict[tuple[int, bytes], float] = {}
    for e in damaged:
        s = int(base[e])
        key = (s, damage[e].tobytes())
        if key not in placed:
            if key not in known:
                stack = [ply.model_copy(update={"material": softened(ply.material, damage[e, k])}) if damage[e, k].any() else ply
                         for k, ply in enumerate(plies[s])]
                A, B, D = abd_matrices(stack)
                A0 = abd_matrices(list(plies[s]))[0]
                left = float(np.trace(A[:2, :2]) / max(np.trace(A0[:2, :2]), 1e-300))
                known[key] = Laminate(A=A, B=B, D=D, H=shell.sections[s].H * left)
            placed[key] = len(sections)
            sections.append(known[key])
            keeps[key] = min(float(least_shear(known[key].A) / least_shear(shell.sections[s].A)), 1.0)
        section_of[e] = placed[key]
        tied[e] = keeps[key]
    return FacetShell(shell.nodes, shell.elements, section_of, tuple(sections), shell.reference, tied=tied)


def teeth(tooth: float) -> np.ndarray:
    """The damage of each tooth of a saw-tooth whose teeth each leave `tooth` of the stiffness, 0 (intact) to 1 - `LEFT`: the
    tooth that would leave `DISCOUNT` or less leaves only `LEFT`, for what is left pulls on an open crack by its opening over the
    element's length, more the finer the mesh and the further the crack has run."""
    count = int(np.ceil(np.log(DISCOUNT) / np.log(tooth)))
    return np.append(1.0 - tooth ** np.arange(count), 1.0 - LEFT)


def reach_of(d: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    """The equivalent displacement, over the onset's, at which a mode at damage `d` meets the straight softening line whose
    displacement at failure is `ratio` times the onset's: the next tooth's trigger."""
    return ratio / (ratio - d * (ratio - 1.0))


def line_energy(d: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    """The energy the straight softening line of failure-to-onset ratio `ratio` has released by damage `d`, over sigma0 delta0 / 2
    (the integral of the equivalent displacement squared over the damage; `ratio` at d = 1, which is 2 G / (sigma0 delta0))."""
    return ratio / (ratio - 1.0) * (reach_of(d, ratio) - 1.0)


@one_processor()
def soften_to_failure(shell: FacetShell, plies: Sequence[list[Ply]], energies: Sequence[Energies], held: dict[tuple[int, int], float],
                      forces: np.ndarray | None = None, pressure: np.ndarray | None = None, ties: Sequence[Tie] = (),
                      glued: Sequence[Glued] = (), stage: Callable[[str], None] | None = None,
                      axes: Mapping[int, np.ndarray] | None = None, fell: float = FELL,
                      across: Sequence[Sequence[float | None]] | None = None, splits: Splits | None = None,
                      most_work: float | None = None) -> Softening:
    """The loads (and the held values, a moving support's moves) raised until the part can carry no more, its plies softening by
    their fracture energies in teeth, one step at a time (see the module). `plies[s]` are section s's engine plies, bottom first,
    each with its lamina's strengths; `energies[s][k]` is ply k's material's; `axes`, the nodes held in their own
    (`facet_shell.solve_facet`); `fell`, under moves alone, the share of its largest force the curve is followed down to once fibres
    break and the cracks run at a held move; `across[s][k]`, ply k's transverse shear strength where its material states one
    (`facet_damage.hashin_ratios`); `splits`, where the elements lie in rows along the plies' fibres (`Splits`). Past `most_work`, where
    given, the run raises `facet_steps.TooMuchWork`: by what its solves took and not by the clock, so the same part stops, or does
    not, on every machine (ADR-0205 amendment 14)."""
    base = np.asarray(shell.section_of, dtype=int)
    ne, count = shell.element_count, max(len(stack) for stack in plies)
    for s, stack in enumerate(plies):
        if any(ply.material.strengths is None for ply in stack):
            raise KernelError(f"section {s} has a ply whose material states no strengths, and plies soften from their strengths")
    area = characteristic_lengths(shell) ** 2
    # each array of the plies' lies in memory one mode of one ply after another, as `read_plies` takes them
    length = np.asfortranarray(band_widths(shell, plies, base))
    loads_moves = forces is None and pressure is None and any(value != 0.0 for value in held.values())
    each = [teeth(t) for t in (*TOOTH[:2], *((SPLIT_TOOTH,) * 2 if splits else TOOTH[2:]))]
    table = np.array([np.pad(d, (0, max(map(len, each)) - len(d)), mode="edge") for d in each])  # (4, teeth) each mode's damages
    mode = np.broadcast_to(np.arange(4), (ne, count, 4))
    last = np.broadcast_to(np.array([len(d) - 1 for d in each]), (ne, count, 4))  # each mode's last tooth
    together = np.broadcast_to(np.array((*TOGETHER[:2], *((SPLIT_TOGETHER,) * 2 if splits else TOGETHER[2:])), dtype=float), (ne, count, 4))

    def d_of(at: np.ndarray, which: np.ndarray = mode) -> np.ndarray:
        return table[which, at]
    tooth = np.zeros((ne, count, 4), dtype=int, order="F")
    onset = np.full((ne, count, 4), np.inf, order="F")
    step = np.full((ne, count, 4), -1, dtype=int, order="F")
    delta0 = np.zeros((ne, count, 4), order="F")
    ratio = np.zeros((ne, count, 4), order="F")  # each started mode's straight line: displacement at failure over the onset's
    reach = np.ones((ne, count, 4), order="F")  # the equivalent displacement, over the onset's, at which each mode takes its next tooth
    released = np.zeros((ne, count, 4), order="F")  # the energy each mode has released, over sigma0 delta0 / 2 per unit of crack area
    too_long = np.zeros((ne, count, 4), dtype=bool, order="F")
    shut = np.zeros((ne, count, 4), dtype=bool, order="F")  # modes reached with no opening of their own, failed at once (`OPENS`)
    longest = np.full((ne, count, 4), np.inf, order="F")
    energy = np.zeros((ne, count, 4), order="F")
    split_share = np.ones((ne, count), order="F") if splits is None else longer_than_high(shell, splits.along, length)
    mixed = np.ones((ne, count), dtype=bool, order="F")  # matrix tension's energy is the share of mode I and mode II its normal and shear work take
    thickness = np.zeros((ne, count), order="F")
    angle = np.zeros((ne, count), order="F")  # each ply's fibres from its element's x axis, rad
    for s, stack in enumerate(plies):
        members = np.flatnonzero(base == s)
        for k in range(len(stack)):
            e_ = energies[s][k]
            energy[members, k] = [e_.fibre_tension, e_.fibre_compression, e_.matrix_mode_one, e_.matrix_mode_two]
            mixed[members, k] = not e_.by_mode
            thickness[members, k] = stack[k].thickness_m
            angle[members, k] = np.radians(stack[k].angle_deg)
    out = Softening(first_factor=None, ultimate_factor=None, stopped="solves")
    laminates: dict[tuple[int, bytes], Laminate] = {}
    stepped = SteppedShell(held, None if forces is None else np.asarray(forces), pressure, ties, glued, axes)

    read = READ * float(sum(len(stack) * int((base == s).sum()) for s, stack in enumerate(plies)))  # the work of reading every ply once

    def solve(d: np.ndarray) -> FacetSolution:
        out.solves += 1
        solution = stepped.solve(_sections(shell, plies, base, d, laminates))
        out.work = stepped.work + read * out.solves
        if most_work is not None and out.work > most_work:
            raise TooMuchWork(out.work)
        return solution

    def compliance(solution: FacetSolution) -> float:
        from .facet_shell import facet_pressure_loads

        u = solution.displacement
        if loads_moves:
            return 1.0 / max(abs(float((solution.reaction * u).sum())), 1e-300)
        f = np.zeros_like(u) if forces is None else np.asarray(forces, dtype=float).reshape(u.shape)
        if pressure is not None:
            f = f + facet_pressure_loads(solution.shell, pressure)
        return abs(float((f * u).sum()))

    def given_up(factor: float, before: float, after: float) -> float:
        """The energy the part gives up when its damage steps at `factor`, its moves (the work-conjugate of its loads) held."""
        if loads_moves:
            return 0.5 * factor ** 2 * (1.0 / before - 1.0 / after)
        return 0.5 * factor ** 2 * before * (1.0 - before / after)

    def bends() -> bool:
        """Whether a part this soft is only bent, not in two: an unsymmetric laminate's cracks leave its load to plies still whole and
        off its middle, which it bends far softer."""
        return unbroken_share(unit, plies, base, tooth, 1.0 / compliance(unit)) > 0.5

    damage = np.zeros((ne, count, 4), order="F")
    try:
        unit = solve(damage)
    except KernelError:
        out.stopped = "free to move"
        return out
    start = compliance(unit)
    none = np.zeros((ne, count), dtype=bool, order="F")
    out.first_factor = float(_reach(unit, [list(stack) for stack in plies], plies, base, none, none, across).min())
    if not np.isfinite(out.first_factor):
        out.stopped = "no load reaches a mode"
        out.first_factor = None
        return out
    largest = 0.0
    beside = np.zeros((ne, count, 2), dtype=bool, order="F")  # fibre modes the same ply's has begun near, on the same fibres (`BESIDE`)
    fibre_strength = np.ones((ne, count, 2), order="F")
    axial = np.zeros((ne, count), order="F")
    made_of: dict = {}
    material = np.full((ne, count), -1, order="F")  # each ply's material, by number: what makes two elements' plies at one place in the stack one ply
    for s, stack in enumerate(plies):
        members = np.flatnonzero(base == s)
        for k, ply in enumerate(stack):
            lamina = ply.material
            fibre_strength[members, k], axial[members, k] = (lamina.strengths.F1t, lamina.strengths.F1c), lamina.E1
            material[members, k] = made_of.setdefault((lamina.E1, lamina.E2, lamina.strengths.F1t, lamina.strengths.F1c), len(made_of))
    starts: list[Start] = []
    given: list[float] = []  # each step's energy, and the compliance it added
    rise: list[float] = []
    cracks: list[float] = []  # the breaking energy, J, of the matrix cracks that began at each curve point
    resting: list[bool] = []  # whether every fibre crack begun is at rest at each curve point (`AT_REST`)
    taken: list[tuple] = []  # the teeth each step took: what makes the damage at any curve point again
    # under moves: the largest move reached, the largest force and the move it was at, and a crack of the last step still opening
    furthest, most, at_most, ran = 0.0, 0.0, 0.0, False
    of = members_of(base, len(plies))
    risen = 0  # the curve's points when the force was last its largest
    while out.solves < MOST_SOLVES:
        # a load path broken: the part is COLLAPSE times softer than at the start (under moves alone, once every crack started has
        # opened); what it carries after on the plies' residual stiffness is not a load it takes
        broken = compliance(unit) > COLLAPSE * start
        if loads_moves:
            if broken and not ((tooth > 0) & (tooth < last)).any():
                out.stopped = "bent" if bends() else "traced"
                break
        elif broken:
            out.stopped = "gave way"
            break
        # the factor on the loads at which each mode reaches its next tooth, the part linear at its damage now
        strains, stresses, trigger = read_plies(unit, plies, of, damage, length, across, tooth, last, delta0, reach)
        # a tooth stands above the straight line it follows, so what lies beside a break on the same fibres reads more stress than the
        # break passes: it begins only a little over its strength, or row after row would spend their energy on one crack
        trigger[:, :, :2] = np.where((tooth[:, :, :2] == 0) & beside, BESIDE * trigger[:, :, :2], trigger[:, :, :2])
        if splits is not None:
            trigger[:, :, 2:] = np.where(tooth[:, :, 2:] == 0, splits.harder[:, None, None] * trigger[:, :, 2:], trigger[:, :, 2:])
        factor = float(trigger.min())
        if not np.isfinite(factor):
            out.stopped = "every ply failed"
            break
        if not loads_moves and starts and (float(trigger[:, :, :2].min()) <= factor < GAVE_WAY * largest
                                           or fallen([point[0] for point in out.curve], given, rise, starts, GAVE_WAY * largest)):
            # past its top with fibres breaking: a part under its loads does not follow its curve back up. One matrix tooth far down
            # does not say so: a ply crushed across its fibres cracks again at next to no load, for next to no energy, and the
            # loads climb on. The matrix's teeth end it by their work, once they have taken the energy of a step of the break
            out.stopped = "gave way"
            break
        if not loads_moves and splits is not None and factor < RUN_OFF * largest and worked_at(given, rise, RUN_STEPS) < RUN_OFF * largest:
            out.stopped = "gave way"
            break
        before = compliance(unit)
        pull = factor / before if loads_moves else 0.0  # the force on the moved supports times their stated moves
        if loads_moves and broken and factor > furthest and not ran:
            # broken, its running cracks opened, and the next tooth only where the supports move further than they have: the cracks
            # left started in what unloaded are not opened by pulling its remains apart on the plies' residual stiffness
            out.stopped = "bent" if bends() else "gave way"
            break
        # the state just before this step's teeth, at the load that reaches them
        state = scaled(unit, factor)
        begun = trigger[:, :, :2][tooth[:, :, :2] > 0]
        cracks.append(0.0)
        resting.append(not begun.size or float(begun.min()) >= AT_REST * factor)
        out.curve.append((factor, float(np.linalg.norm(state.displacement[:, :3], axis=1).max()), before))
        out.reactions.append(state.reaction.copy())
        out.last = state
        if loads_moves:
            out.pull.append(pull)
            past = len(out.curve) - risen
            long = past > max(PATIENCE, risen)
            out.fell_to = max(fell, GAVE_WAY) if long else fell
            if factor < at_most and pull < out.fell_to * most and (tooth[:, :, :2] > 0).any():
                # fibres breaking, the curve turned back under the move of its largest force (the cracks run at a held move), and
                # the force under `fell` of the largest: the part has given way; the rest of its fall is not followed
                out.stopped = "gave way"
                break
            if pull > most:
                most, at_most = pull, factor
            furthest = max(furthest, factor)
            if pull >= most:
                risen = len(out.curve)
            elif long and (tooth[:, :, :2] > 0).any() and (max(out.pull[-len(each[0]):]) > HANGS * most or past > LONGEST_FALL * max(PATIENCE, risen)):
                break  # `stopped` stays "solves": the largest force so far, said to be at least that
        largest = max(largest, factor)
        if stage is not None and out.solves % 50 == 0:
            stage(f"plies soften at {factor:.4g} times the loads")
        # every tooth reached within TOGETHER of the lowest is taken: a mode reached for the first time starts its softening line
        now = trigger <= factor * (1 + together)
        # a fibre crack starts along one line across the fibres: where many elements reach the mode together (a part in one state
        # all over) those on the line through the first, across its ply's fibres, start it, and the rest follow only as it loads
        # them. Softening spread over them all, one behind another along the fibres, would carry on past the strength
        starting = now & (tooth == 0)
        starting[:, :, 2:] = False
        if starting.any():
            where = np.nonzero(starting)
            lowest = int(np.argmin(trigger[starting]))
            e0, k0 = int(where[0][lowest]), int(where[1][lowest])
            frames = unit.frames
            fibres = np.cos(angle[e0, k0]) * frames.rotation[e0, 0] + np.sin(angle[e0, k0]) * frames.rotation[e0, 1]
            starting[np.abs((frames.centre - frames.centre[e0]) @ fibres) <= 0.5 * length[e0, k0, 0]] = False
            now &= ~starting
        new = now & (tooth == 0)
        now = np.nonzero(now)
        delta_at, sigma_at, shear_at = (values[np.arange(now[0].size), now[2]] for values in equivalent(
            strains[now[:2]], stresses[now[:2]], length[now[:2]], axial[now[:2]]))
        if new.any():
            # each new mode's energy, matrix tension's the share of mode I and of mode II its normal and shear work take
            first = new[now]
            members, layers, modes = new_at = tuple(axis[first] for axis in now)
            delta_new, sigma_new, sheared = delta_at[first], sigma_at[first], shear_at[first]
            g = energy[new_at]
            pulled, by_share, shear_energy = modes == 2, mixed[members, layers], energy[members, layers, 3]
            work = np.where(by_share | (modes == 3), sheared * shear_energy, sheared * g)  # the shear's
            g = np.where(pulled & by_share, (1 - sheared) * g + work, g)
            if splits is not None:  # the shear's share of the work, taken per unit of split
                g = np.where(modes >= 2, g + (split_share[members, layers] - 1) * work, g)
            reached = trigger[new_at]
            d0, s0 = delta_new * reached, sigma_new * reached
            wanted = 2 * g / np.maximum(s0 * d0, 1e-300)
            delta0[new_at], ratio[new_at], reach[new_at] = d0, wanted, 1.0
            too_long[new_at] = wanted <= 1.0  # the line would snap back: the element is too long for the mode's energy
            shut[new_at] = delta_new <= OPENS * length[new_at] * np.linalg.norm(strains[members, layers], axis=1)
            longest[new_at] = length[new_at] * wanted  # the element length at which the line would snap back
            # under loads a mode first reached on a dip, as cracks run on at the load the part holds, is reached at that load
            onset[new_at] = reached if loads_moves else np.maximum(reached, largest)
            step[new_at] = len(out.curve) - 1
            matrix = modes >= 2
            cracks[-1] += float((g * area[members] / length[members, layers, 2] * thickness[members, layers])[matrix].sum())
            rotation, middles = unit.frames.rotation, unit.frames.centre
            for e, k, m in zip(members[~matrix], layers[~matrix], modes[~matrix], strict=True):
                c, s_ = np.cos(angle[e, k]), np.sin(angle[e, k])
                fibres, across_them = c * rotation[e, 0] + s_ * rotation[e, 1], c * rotation[e, 1] - s_ * rotation[e, 0]
                theirs = np.cos(angle[:, k, None]) * rotation[:, 0] + np.sin(angle[:, k, None]) * rotation[:, 1]
                same = (material[:, k] == material[e, k]) & (np.abs(theirs @ fibres) >= ALONG)
                width = area[e] / length[e, k, m]
                near = axial[e, k] * energy[e, k, m] / fibre_strength[e, k, m] ** 2
                beside[on_its_fibres(shell, middles, e, fibres, across_them, width, near, same), k, m] = True
                touching = same & np.isin(shell.elements, shell.elements[e]).any(axis=1)
                touching &= np.abs((middles - middles[e]) @ across_them) >= 0.5 * width
                starts.append(Start(len(out.curve) - 1, int(e), int(k), float(energy[e, k, m] * width * thickness[e, k]), float(near),
                                    np.flatnonzero(touching), float(width)))
        at = delta_at * factor / np.maximum(delta0[now], 1e-300)  # where each tooth taken is, over its onset
        was = damage[now]
        tooth[now] = np.where(too_long[now] | shut[now], last[now], tooth[now] + 1)
        going = tooth[now] < last[now]
        ran = bool(going.any())
        damage = damage.copy(order="K")
        damage[now] = d_of(tooth[now], mode[now])
        taken.append((*now, tooth[now]))
        try:
            unit = solve(damage)
        except KernelError:
            out.stopped = "free to move"
            break
        # the energy the step gave up, shared among its teeth as each would release it at a fixed strain; each mode's next tooth
        # is placed so that, given up in the same proportion, its energy comes to the line's by that tooth's damage
        steps = damage[now] - was
        guess = at ** 2 * steps  # over sigma0 delta0 / 2 per unit of crack area
        local = guess * 0.5 * (sigma_at * trigger[now] / np.maximum(at, 1e-300)) * delta0[now] \
            * (area[now[0]] / length[now]) * thickness[now[:2]]
        gave = given_up(factor, before, compliance(unit))
        out.dissipated += gave
        given.append(gave)
        rise.append(compliance(unit) - before)
        share = gave / max(float(local.sum()), 1e-300) if local.sum() > 0 else 1.0
        released[now] += guess * share
        if ran:
            idx = tuple(axis[going] for axis in now)
            which = mode[idx]
            following = np.minimum(tooth[idx] + 1, last[idx])
            # the last tooth takes the rest of the line's energy, the residual stiffness only a device of the solve
            target = line_energy(np.where(following == last[idx], 1.0, d_of(following, which)), ratio[idx]) - released[idx]
            step_next = d_of(following, which) - d_of(tooth[idx], which)
            amplified = max(share, 1.0)  # a tooth at a held strain releases least: the part's unloading only adds to it
            wanted_reach = np.sqrt(np.maximum(target, 0.0) / np.maximum(amplified * step_next, 1e-300))
            # a softening mode never carries its onset's stress again: where nothing unloads into it (one state all over, the
            # share one) the energy alone would place the tooth above its strength
            wanted_reach = np.minimum(wanted_reach, BELOW / (1.0 - d_of(tooth[idx], which)))
            reach[idx] = np.maximum(wanted_reach, at[going])  # never back below where the last tooth was taken
    if out.curve:
        load = np.array(out.pull if loads_moves else [point[0] for point in out.curve])
        out.top, out.of_top = breaking_load(load, np.array(given), np.array(rise), starts, unit.frames.centre, np.array(resting),
                                              np.array(cracks))
        at_top = np.zeros_like(tooth)
        for elements, layers, modes, reached in taken[: out.top]:
            at_top[elements, layers, modes] = reached
        out.at_ultimate = d_of(at_top) * (at_top > 0)
        if loads_moves or out.stopped in ("gave way", "free to move", "every ply failed"):
            out.ultimate_factor = out.curve[out.top][0] * out.of_top  # under moves, the move at which the part, so damaged, carries it
        if not loads_moves:
            damage, later = out.at_ultimate, (step >= out.top) | (step < 0)  # begun after that load, or never
            onset = np.where(later, np.inf, np.minimum(onset, out.curve[out.top][0] * out.of_top))
            # what begins at that load itself is not yet in the state the part carries it in, but says how far the load is to be trusted
            out.beginning = step == out.top
            after = later & ~out.beginning
            too_long, longest = too_long & ~after, np.where(after, np.inf, longest)
    out.damage = damage
    out.onset, out.too_long, out.longest, out.step = onset, too_long, longest, step
    return out
