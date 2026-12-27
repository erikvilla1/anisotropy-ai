"""Plies that soften by their fracture energies as the loads rise, on our shell (F7b, ADR-0205 amendment 1): the crack band.

The ply discount of `facet_damage` drops a failed ply's stiffness at once, over its whole element, so where failure starts at a
peak of stress it gathers into the elements there and the load the part carries falls as they shrink (measured on a panel with
holes). Here each of Hashin's four modes, once reached, softens the ply in a straight line until the energy it has released per
unit of crack area is the mode's fracture energy, the softening spread over the element's characteristic length (Bazant and Oh's
crack band, as Abaqus's damage evolution for Hashin's modes, Lapczyk and Hurtado 2007). The energy a crack takes is then the
same whatever the element's size, and so is the load the part carries.

Each element's ply is read at its middle, at the element's centroid (one point a ply, as a shell's section point), in its fibre
axes, with the stress it would carry undamaged (the effective stress):

- Onset is Hashin's (`facet_damage.hashin_ratios`). For each mode an equivalent displacement and stress, with L the element's
  characteristic length, the square root of its area (gamma12 the engineering shear strain):

      fibre tension       delta = L <e1>                      sigma = <s1>
      fibre compression   delta = L <-e1>                     sigma = <-s1>
      matrix tension      delta = L sqrt(<e2>^2 + g12^2)      sigma = L (<s2><e2> + t12 g12) / delta
      matrix compression  delta = L sqrt(<-e2>^2 + g12^2)     sigma = L (<-s2><-e2> + t12 g12) / delta

  At onset, delta0 = delta / sqrt(F) and sigma0 = sigma / sqrt(F), F the mode's index, and the displacement it fails at is
  deltaf = 2 G / sigma0, G the mode's fracture energy. In a matrix mode G is the share of the mode I and mode II energies the
  normal and shear work take at onset.
- Damage comes in teeth (sequentially linear analysis, Rots and Invernizzi): tooth i leaves a mode 1 - d_i = `TOOTH`^i of its
  stiffness, to 1 - `DISCOUNT` at the last, a fibre mode in teeth of 0.6 and a matrix mode in coarser teeth of 0.3. The part is linear at any fixed damage, so each step solves it once at its stated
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

Under loads the ultimate load is the largest factor at which a tooth was taken, and the damage answered is the state there; the
part has given way once, its fibres breaking, a step reaches its tooth only below `GAVE_WAY` of that (a crack's teeth dip the
load a little as it runs; a part under its loads does not follow its curve back up from a deep fall, but matrix cracks alone that
dip it as they run across a ply stop where the fibres still carry the loads), or once it is `COLLAPSE` times softer under its
loads than at the start (what it carries after, on the plies'
residual stiffness, is not a load it takes). Where only moving supports load the part (amendment 2), the force is the one the moves
work against, the ultimate is the move at the largest force, and the curve is followed until the part is that soft and every crack
started has opened ("traced"); or it is that soft, the cracks of the last step have opened and the next tooth needs the supports
moved further than they have been (the cracks left part open in what unloaded are not opened by pulling the broken part on).
Where plies still whole then hold most of its work it is not broken but bent, as an unsymmetric laminate bends once its
other plies crack, short of the end ("bent", amendment 8). Or, with fibres breaking, the curve has turned back under the move of its largest force and the
force is under `FELL` of the largest (the cracks run with the supports held, and the rest of the fall is not
followed). Matrix cracks never end it alone.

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
from .facet_shell import FacetShell, FacetSolution, Glued, Laminate, Tie, element_frames
from .facet_steps import SteppedShell
from .mesh import KernelError

TOOTH = (0.6, 0.6, 0.3, 0.3)  # each tooth of a mode's saw-tooth leaves it this share of its stiffness (fibre, fibre, matrix, matrix)
TOGETHER = (0.002, 0.002, 0.03, 0.03)  # a mode's teeth reached within this share above the lowest factor are taken in the same step
COLLAPSE = 10.0  # the part has given way once it is this many times softer under its loads than at the start
GAVE_WAY = 0.8  # under loads, with fibres breaking, the part has given way once a step reaches its tooth below this share of its largest
BELOW = 0.999  # a softening mode's later teeth are placed at this share of its onset's stress at most
PATIENCE = 300  # under moves, with fibres breaking, the solves the curve is followed past its largest force without falling under `FELL`,
# or as many as it took to reach it where that is more: the break has spread over many rows of elements and its force hangs there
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
    too_long: np.ndarray | None = None  # (ne, plies, 4) modes whose element was too long to soften, failed at once
    longest: np.ndarray | None = None  # (ne, plies, 4) the longest element each reached mode would soften in, m
    solves: int = 0
    last: FacetSolution | None = None
    reactions: list[np.ndarray] = field(default_factory=list)  # each converged factor's reactions (n, 6)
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
    """Each element's length across each mode's crack, (ne, plies, 4), m: its area over its extent along the crack. A fibre mode's
    crack runs across its ply's fibres and a matrix mode's along them, whatever the element's own sides."""
    xyz = shell.nodes[shell.elements]
    area = 0.5 * np.linalg.norm(np.cross(xyz[:, 2] - xyz[:, 0], xyz[:, 3] - xyz[:, 1]), axis=1)
    rotation = element_frames(shell).rotation
    flat = np.einsum("eni,eai->ena", xyz, rotation[:, :2])  # each corner in its element's plane
    out = np.ones((shell.element_count, max(len(stack) for stack in plies), 4))
    for s, stack in enumerate(plies):
        members = np.flatnonzero(base == s)
        for k, ply in enumerate(stack):
            c, s_ = np.cos(np.radians(ply.angle_deg)), np.sin(np.radians(ply.angle_deg))
            for modes, along in ((slice(0, 2), (-s_, c)), (slice(2, 4), (c, s_))):
                extent = np.ptp(flat[members] @ np.asarray(along), axis=1)
                out[members, k, modes] = (area[members] / extent)[:, None]
    return out


def ply_strains(solution: FacetSolution, plies: Sequence[list[Ply]], base: np.ndarray) -> np.ndarray:
    """Each element's plies' strain at their middles at its centroid, in each ply's fibre axes (ne, plies, 3): e1, e2, g12."""
    ne = solution.strain.shape[0]
    count = max(len(stack) for stack in plies)
    out = np.zeros((ne, count, 3))
    for s, stack in enumerate(plies):
        members = np.flatnonzero(base == s)
        if not members.size:
            continue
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
    keep = lambda x: max(1 - x, DISCOUNT)  # noqa: E731
    return lamina.model_copy(update={"E1": lamina.E1 * keep(df), "E2": lamina.E2 * keep(dm), "G12": lamina.G12 * keep(ds),
                                     "nu12": lamina.nu12 * keep(df)})


def effective_stress(strain: np.ndarray, lamina: Lamina, d: np.ndarray) -> np.ndarray:
    """The stress (n, 3) a ply at damage `d` (n, 4) would carry undamaged, as Abaqus reads it: the damaged stiffness's stress, each
    part over what its modulus keeps. A fibre crack's opening then pulls nothing across through the Poisson's ratio it lost."""
    df, dm = np.maximum(d[:, 0], d[:, 1]), np.maximum(d[:, 2], d[:, 3])
    keep_f, keep_m = np.maximum(1 - df, DISCOUNT), np.maximum(1 - dm, DISCOUNT)
    nu12, nu21 = lamina.nu12 * keep_f, lamina.nu12 * lamina.E2 * keep_m / lamina.E1
    under = 1 - nu12 * nu21
    e1, e2, g = strain[:, 0], strain[:, 1], strain[:, 2]
    return np.stack([(lamina.E1 * e1 + nu12 * lamina.E2 * keep_m / keep_f * e2) / under,
                     (lamina.E2 * e2 + nu12 * lamina.E2 * e1) / under, lamina.G12 * g], axis=1)


def equivalent(strain: np.ndarray, stress: np.ndarray, length: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each mode's equivalent displacement and stress (n, 4), and the share of a matrix mode's work its shear does (n, 4)."""
    e1, e2, g = strain[:, 0], strain[:, 1], strain[:, 2]
    s1, s2, t = stress[:, 0], stress[:, 1], stress[:, 2]
    pos = lambda x: np.maximum(x, 0.0)  # noqa: E731
    delta = np.zeros((len(strain), 4))
    sigma = np.zeros_like(delta)
    shear = np.zeros_like(delta)
    delta[:, 0], sigma[:, 0] = length[:, 0] * pos(e1), pos(s1)
    delta[:, 1], sigma[:, 1] = length[:, 1] * pos(-e1), pos(-s1)
    for m, sign in ((2, 1.0), (3, -1.0)):
        normal_work = pos(sign * s2) * pos(sign * e2)
        shear_work = np.abs(t * g)
        delta[:, m] = length[:, m] * np.sqrt(pos(sign * e2) ** 2 + g ** 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            sigma[:, m] = np.where(delta[:, m] > 0, length[:, m] * (normal_work + shear_work) / delta[:, m], 0.0)
            shear[:, m] = np.where(normal_work + shear_work > 0, shear_work / (normal_work + shear_work), 0.0)
    return delta, sigma, shear


def _sections(shell: FacetShell, plies: Sequence[list[Ply]], base: np.ndarray, damage: np.ndarray,
              known: dict[tuple[int, bytes], Laminate] | None = None) -> FacetShell:
    """The shell with each damaged element's laminate as its plies' damage leaves it, an undamaged one its base section. Elements of
    one section at one damage share a laminate, kept in `known` from solve to solve."""
    damaged = np.flatnonzero(damage.reshape(len(base), -1).max(axis=1) > 0)
    known = {} if known is None else known
    sections = list(shell.sections)
    section_of = base.copy()
    placed: dict[tuple[int, bytes], int] = {}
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
        section_of[e] = placed[key]
    return FacetShell(shell.nodes, shell.elements, section_of, tuple(sections), shell.reference)


def teeth(tooth: float = 0.6) -> np.ndarray:
    """The damage of each tooth of a saw-tooth whose teeth each leave `tooth` of the stiffness, 0 (intact) to 1 - `DISCOUNT`."""
    count = int(np.ceil(np.log(DISCOUNT) / np.log(tooth)))
    return np.minimum(1.0 - tooth ** np.arange(count + 1), 1.0 - DISCOUNT)


def reach_of(d: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    """The equivalent displacement, over the onset's, at which a mode at damage `d` meets the straight softening line whose
    displacement at failure is `ratio` times the onset's: the next tooth's trigger."""
    return ratio / (ratio - d * (ratio - 1.0))


def line_energy(d: np.ndarray, ratio: np.ndarray) -> np.ndarray:
    """The energy the straight softening line of failure-to-onset ratio `ratio` has released by damage `d`, over sigma0 delta0 / 2
    (the integral of the equivalent displacement squared over the damage; `ratio` at d = 1, which is 2 G / (sigma0 delta0))."""
    return ratio / (ratio - 1.0) * (reach_of(d, ratio) - 1.0)


def soften_to_failure(shell: FacetShell, plies: Sequence[list[Ply]], energies: Sequence[Energies], held: dict[tuple[int, int], float],
                      forces: np.ndarray | None = None, pressure: np.ndarray | None = None, ties: Sequence[Tie] = (),
                      glued: Sequence[Glued] = (), stage: Callable[[str], None] | None = None,
                      axes: Mapping[int, np.ndarray] | None = None, fell: float = FELL,
                      across: Sequence[Sequence[float | None]] | None = None) -> Softening:
    """The loads (and the held values, a moving support's moves) raised until the part can carry no more, its plies softening by
    their fracture energies in teeth, one step at a time (see the module). `plies[s]` are section s's engine plies, bottom first,
    each with its lamina's strengths; `energies[s][k]` is ply k's material's; `axes`, the nodes held in their own
    (`facet_shell.solve_facet`); `fell`, under moves alone, the share of its largest force the curve is followed down to once fibres
    break and the cracks run at a held move; `across[s][k]`, ply k's transverse shear strength where its material states one
    (`facet_damage.hashin_ratios`)."""
    base = np.asarray(shell.section_of, dtype=int)
    ne, count = shell.element_count, max(len(stack) for stack in plies)
    for s, stack in enumerate(plies):
        if any(ply.material.strengths is None for ply in stack):
            raise KernelError(f"section {s} has a ply whose material states no strengths, and plies soften from their strengths")
    area = characteristic_lengths(shell) ** 2
    length = band_widths(shell, plies, base)
    loads_moves = forces is None and pressure is None and any(value != 0.0 for value in held.values())
    each = [teeth(t) for t in TOOTH]
    table = np.array([np.pad(d, (0, max(map(len, each)) - len(d)), mode="edge") for d in each])  # (4, teeth) each mode's damages
    mode = np.broadcast_to(np.arange(4), (ne, count, 4))
    last = np.broadcast_to(np.array([len(d) - 1 for d in each]), (ne, count, 4))  # each mode's last tooth
    together = np.broadcast_to(np.array(TOGETHER, dtype=float), (ne, count, 4))

    def d_of(at: np.ndarray, which: np.ndarray = mode) -> np.ndarray:
        return table[which, at]
    tooth = np.zeros((ne, count, 4), dtype=int)
    onset = np.full((ne, count, 4), np.inf)
    step = np.full((ne, count, 4), -1, dtype=int)
    delta0 = np.zeros((ne, count, 4))
    ratio = np.zeros((ne, count, 4))  # each started mode's straight line: displacement at failure over the onset's
    reach = np.ones((ne, count, 4))  # the equivalent displacement, over the onset's, at which each mode takes its next tooth
    released = np.zeros((ne, count, 4))  # the energy each mode has released, over sigma0 delta0 / 2 per unit of crack area
    too_long = np.zeros((ne, count, 4), dtype=bool)
    shut = np.zeros((ne, count, 4), dtype=bool)  # modes reached with no opening of their own, failed at once (`OPENS`)
    longest = np.full((ne, count, 4), np.inf)
    energy = np.zeros((ne, count, 4))
    mixed = np.ones((ne, count), dtype=bool)  # matrix tension's energy is the share of mode I and mode II its normal and shear work take
    thickness = np.zeros((ne, count))
    angle = np.zeros((ne, count))  # each ply's fibres from its element's x axis, rad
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

    def solve(d: np.ndarray) -> FacetSolution:
        out.solves += 1
        return stepped.solve(_sections(shell, plies, base, d, laminates))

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

    damage = np.zeros((ne, count, 4))
    try:
        unit = solve(damage)
    except KernelError:
        out.stopped = "free to move"
        return out
    start = compliance(unit)
    none = np.zeros((ne, count), dtype=bool)
    out.first_factor = float(_reach(unit, [list(stack) for stack in plies], plies, base, none, none, across).min())
    if not np.isfinite(out.first_factor):
        out.stopped = "no load reaches a mode"
        out.first_factor = None
        return out
    largest, peak = 0.0, None
    # under moves: the largest move reached, the largest force and the move it was at, and a crack of the last step still opening
    furthest, most, at_most, ran = 0.0, 0.0, 0.0, False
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
        strains = ply_strains(unit, plies, base)
        trigger = np.full((ne, count, 4), np.inf)
        sigma_at, delta_at, shear_at = np.zeros((ne, count, 4)), np.zeros((ne, count, 4)), np.zeros((ne, count, 4))
        for s, stack in enumerate(plies):
            members = np.flatnonzero(base == s)
            if not members.size:
                continue
            for k, ply in enumerate(stack):
                eps = strains[members, k]
                sig = effective_stress(eps, ply.material, damage[members, k])
                delta, sigma, shear = equivalent(eps, sig, length[members, k])
                sigma_at[members, k], delta_at[members, k], shear_at[members, k] = sigma, delta, shear
                fresh = tooth[members, k] == 0
                start_at = hashin_ratios(sig, ply.material.strengths, None if across is None else across[s][k])
                going = (tooth[members, k] > 0) & (tooth[members, k] < last[members, k])
                with np.errstate(divide="ignore", invalid="ignore"):
                    next_at = np.where(delta > 0, delta0[members, k] * reach[members, k] / delta, np.inf)
                trigger[members, k] = np.where(fresh, start_at, np.where(going, next_at, np.inf))
        trigger[~np.isfinite(trigger) | (trigger <= 0)] = np.inf
        factor = float(trigger.min())
        if not np.isfinite(factor):
            out.stopped = "every ply failed"
            break
        if not loads_moves and factor < GAVE_WAY * largest and (tooth[:, :, :2] > 0).any():
            # past its top with fibres breaking: a part under its loads does not follow its curve back up. Matrix cracks alone
            # dip it too as they run across a ply, but they stop where the fibres still carry the loads, so the curve goes on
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
        out.curve.append((factor, float(np.linalg.norm(state.displacement[:, :3], axis=1).max()), before))
        out.reactions.append(state.reaction.copy())
        out.last = state
        if loads_moves:
            out.pull.append(pull)
            if factor < at_most and pull < fell * most and (tooth[:, :, :2] > 0).any():
                # fibres breaking, the curve turned back under the move of its largest force (the cracks run at a held move), and
                # the force under `fell` of the largest: the part has given way; the rest of its fall is not followed
                out.stopped = "gave way"
                break
            if pull > most:
                most, at_most = pull, factor
                out.at_ultimate = damage.copy()
            furthest = max(furthest, factor)
            if pull >= most:
                risen = len(out.curve)
            elif (tooth[:, :, :2] > 0).any() and len(out.curve) - risen > max(PATIENCE, risen):
                break  # `stopped` stays "solves": the largest force so far, said to be at least that
        if factor >= largest:
            largest = factor
            peak = (damage.copy(), onset.copy(), too_long.copy(), longest.copy())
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
        if new.any():
            g = energy.copy()
            g[:, :, 2] = np.where(mixed, (1 - shear_at[:, :, 2]) * energy[:, :, 2] + shear_at[:, :, 2] * energy[:, :, 3], energy[:, :, 2])
            d0 = delta_at[new] * trigger[new]
            s0 = sigma_at[new] * trigger[new]
            wanted = 2 * g[new] / np.maximum(s0 * d0, 1e-300)
            delta0[new] = d0
            ratio[new] = wanted
            too_long[new] = wanted <= 1.0  # the line would snap back: the element is too long for the mode's energy
            members, layers, _ = np.nonzero(new)
            shut[new] = delta_at[new] <= OPENS * length[new] * np.linalg.norm(strains[members, layers], axis=1)
            longest[new] = length[new] * wanted  # the element length at which the line would snap back
            # under loads a mode first reached on a dip, as cracks run on at the load the part holds, is reached at that load
            onset[new] = trigger[new] if loads_moves else np.maximum(trigger[new], largest)
            step[new] = len(out.curve) - 1
            reach[new] = 1.0
        at = np.zeros_like(trigger)
        at[now] = delta_at[now] * factor / np.maximum(delta0[now], 1e-300)  # where each tooth taken is, over its onset
        was = d_of(tooth)
        tooth[now] = np.where(too_long[now] | shut[now], last[now], tooth[now] + 1)
        ran = bool((now & (tooth < last)).any())
        damage = d_of(tooth) * (tooth > 0)
        try:
            unit = solve(damage)
        except KernelError:
            out.stopped = "free to move"
            break
        # the energy the step gave up, shared among its teeth as each would release it at a fixed strain; each mode's next tooth
        # is placed so that, given up in the same proportion, its energy comes to the line's by that tooth's damage
        steps = (damage - was)[now]
        guess = at[now] ** 2 * steps  # over sigma0 delta0 / 2 per unit of crack area
        local = guess * 0.5 * (sigma_at[now] * trigger[now] / np.maximum(at[now], 1e-300)) * delta0[now] \
            * (area[np.nonzero(now)[0]] / length[now]) * thickness[np.nonzero(now)[:2]]
        gave = given_up(factor, before, compliance(unit))
        out.dissipated += gave
        share = gave / max(float(local.sum()), 1e-300) if local.sum() > 0 else 1.0
        released[now] += guess * share
        going = now & (tooth < last)
        if going.any():
            idx = np.nonzero(going)
            which = mode[going]
            following = np.minimum(tooth[going] + 1, last[going])
            # the last tooth takes the rest of the line's energy, the residual stiffness only a device of the solve
            target = line_energy(np.where(following == last[going], 1.0, d_of(following, which)), ratio[going]) - released[going]
            step_next = d_of(following, which) - d_of(tooth[going], which)
            amplified = max(share, 1.0)  # a tooth at a held strain releases least: the part's unloading only adds to it
            wanted_reach = np.sqrt(np.maximum(target, 0.0) / np.maximum(amplified * step_next, 1e-300))
            # a softening mode never carries its onset's stress again: where nothing unloads into it (one state all over, the
            # share one) the energy alone would place the tooth above its strength
            wanted_reach = np.minimum(wanted_reach, BELOW / (1.0 - d_of(tooth[going], which)))
            reach[idx] = np.maximum(wanted_reach, at[going])  # never back below where the last tooth was taken
    if out.curve:
        if loads_moves and out.pull:
            out.ultimate_factor = out.curve[int(np.argmax(out.pull))][0]  # the moves at the largest force
        elif out.stopped in ("gave way", "free to move", "every ply failed"):
            out.ultimate_factor = largest
    if peak is not None and not loads_moves:
        damage, onset, too_long, longest = peak
        out.at_ultimate = damage
    out.damage = damage
    out.onset, out.too_long, out.longest, out.step = onset, too_long, longest, step
    return out
