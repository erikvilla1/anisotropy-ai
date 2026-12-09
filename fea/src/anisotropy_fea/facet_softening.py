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
- The mode's damage is d = deltaf (delta - delta0) / (delta (deltaf - delta0)), never less than it has been, at most
  1 - `DISCOUNT`. Where the element is too long for its energy (deltaf <= delta0: the ply would snap back) the mode fails at
  once, as a ply discount, and the answer names the largest element that would soften.
- The ply keeps E1 (1 - df), E2 (1 - dm), G12 (1 - ds) and nu12 (1 - df), df and dm the larger of each pair's modes and
  1 - ds = (1 - dft)(1 - dfc)(1 - dmt)(1 - dmc): Abaqus's damaged stiffness, written as a lamina.

The loads as stated, and a moving support's moves, are scaled by one factor. At a fixed damage the part is linear, so under loads
a state is found by the work of the loads (f . u), the factor following from it: the work keeps rising as a crack opens while the
load the part takes falls, so the curve passes its top, as an arc-length method does. At each level the damage and the part's answer
are found together by secant iterations, accelerated by Anderson's mixing of the last few: solve, read the damage the strains bring
(never less than at the last state), solve again, until the damage those strains bring differs from the damage solved with by less
than `SETTLED`. The level rises in steps of `RISE`; where it does not settle, it is halved back towards the last one that did until
they are within `ULTIMATE_WITHIN`. Where the curve passed its top within a step, the state at the top is taken again and the level
comes up to it in shorter steps. Where the work itself turns back (a crack that runs on at a lower load), the last load is held and
the crack let run until it stops or the part gives way (`SPREADING`), unless the load has already fallen below `HOLD_BELOW` of
its largest. The part has given way once its load has fallen to `GAVE_WAY` of the largest; the ultimate load is the largest
factor on the curve, and the damage answered is the state there. Where only moving supports load the part, the factor on the moves
is the level, and the whole curve is followed until the force is `TRACED_TO` of its largest.

SI units throughout (fracture energies in J/m^2).
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace

import numpy as np

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply, abd_matrices, ply_interfaces

from .facet_damage import DISCOUNT, _reach, hashin_ratios
from .facet_shell import FacetShell, FacetSolution, Glued, Laminate, Tie, solve_facet
from .mesh import KernelError

SETTLED = 1e-3  # the largest change of any ply's stiffness left, as a share of it, still to come when the secant iterations end
MOST_ITERATIONS = 60  # secant iterations at one factor while the cracks are still: past them, the cracks are running at that load
SPREADING = 600  # secant iterations at one factor while a crack runs at a constant load, before it is taken as past the ultimate
ANDERSON = 5  # earlier iterations Anderson's mixing takes
RISE = 0.02  # each step of the load factor, a share of the factor
ULTIMATE_WITHIN = 0.005  # the ultimate load, between the last factor that converged and the first that did not, to this share
COLLAPSE = 10.0  # the work of the loads at the factor one grown this many times: the part gives way
GAVE_WAY = 0.8  # under loads, the part has given way once the load it takes has fallen to this share of its largest
HOLD_BELOW = 0.9  # and once a crack runs on at a load below this share of the largest: past the top, the part is breaking
TRACED_TO = 0.1  # under moving supports alone, the curve is followed until the force is this share of its largest
MOST_SOLVES = 1500


@dataclass(frozen=True)
class Energies:
    """A ply material's fracture energies per unit crack area, J/m^2: fibre tension and compression (longitudinal fracture), matrix
    mode I and mode II (transverse fracture)."""

    fibre_tension: float
    fibre_compression: float
    matrix_mode_one: float
    matrix_mode_two: float


@dataclass
class Softening:
    first_factor: float | None
    ultimate_factor: float | None
    stopped: str  # "gave way", "free to move", "traced", "solves"
    curve: list[tuple[float, float, float]] = field(default_factory=list)  # (factor, largest displacement m, work of the loads /factor)
    damage: np.ndarray | None = None  # (ne, plies, 4) each mode's damage at the ultimate load (or the last converged factor)
    onset: np.ndarray | None = None  # (ne, plies, 4) the factor each mode was first reached at, inf where it was not
    too_long: np.ndarray | None = None  # (ne, plies, 4) modes whose element was too long to soften, failed at once
    longest: np.ndarray | None = None  # (ne, plies, 4) the longest element each reached mode would soften in, m
    solves: int = 0
    last: FacetSolution | None = None
    reactions: list[np.ndarray] = field(default_factory=list)  # each converged factor's reactions (n, 6)
    ran: list[float] = field(default_factory=list)  # the factors at which cracks ran on at a constant load before they stopped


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


def reduced_stiffness(lamina: Lamina) -> np.ndarray:
    """The ply's plane stress stiffness Q in its fibre axes (3, 3)."""
    nu21 = lamina.nu12 * lamina.E2 / lamina.E1
    d = 1 - lamina.nu12 * nu21
    return np.array([[lamina.E1 / d, lamina.nu12 * lamina.E2 / d, 0.0], [lamina.nu12 * lamina.E2 / d, lamina.E2 / d, 0.0],
                     [0.0, 0.0, lamina.G12]])


def softened(lamina: Lamina, d: np.ndarray) -> Lamina:
    """The lamina a ply keeps with its four modes' damage `d` (in `MODES` order), as Abaqus's damaged stiffness."""
    df, dm = max(d[0], d[1]), max(d[2], d[3])
    ds = 1 - (1 - d[0]) * (1 - d[1]) * (1 - d[2]) * (1 - d[3])
    keep = lambda x: max(1 - x, DISCOUNT)  # noqa: E731
    return lamina.model_copy(update={"E1": lamina.E1 * keep(df), "E2": lamina.E2 * keep(dm), "G12": lamina.G12 * keep(ds),
                                     "nu12": lamina.nu12 * keep(df)})


def equivalent(strain: np.ndarray, stress: np.ndarray, length: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Each mode's equivalent displacement and stress (n, 4), and the share of a matrix mode's work its shear does (n, 4)."""
    e1, e2, g = strain[:, 0], strain[:, 1], strain[:, 2]
    s1, s2, t = stress[:, 0], stress[:, 1], stress[:, 2]
    pos = lambda x: np.maximum(x, 0.0)  # noqa: E731
    delta = np.zeros((len(strain), 4))
    sigma = np.zeros_like(delta)
    shear = np.zeros_like(delta)
    delta[:, 0], sigma[:, 0] = length * pos(e1), pos(s1)
    delta[:, 1], sigma[:, 1] = length * pos(-e1), pos(-s1)
    for m, sign in ((2, 1.0), (3, -1.0)):
        normal_work = pos(sign * s2) * pos(sign * e2)
        shear_work = np.abs(t * g)
        delta[:, m] = length * np.sqrt(pos(sign * e2) ** 2 + g ** 2)
        with np.errstate(divide="ignore", invalid="ignore"):
            sigma[:, m] = np.where(delta[:, m] > 0, length * (normal_work + shear_work) / delta[:, m], 0.0)
            shear[:, m] = np.where(normal_work + shear_work > 0, shear_work / (normal_work + shear_work), 0.0)
    return delta, sigma, shear


def _sections(shell: FacetShell, plies: Sequence[list[Ply]], base: np.ndarray, damage: np.ndarray) -> FacetShell:
    """The shell with each damaged element's laminate as its plies' damage leaves it, an undamaged one its base section."""
    damaged = np.flatnonzero(damage.reshape(len(base), -1).max(axis=1) > 0)
    sections = list(shell.sections)
    section_of = base.copy()
    for e in damaged:
        s = int(base[e])
        stack = [ply.model_copy(update={"material": softened(ply.material, damage[e, k])}) if damage[e, k].any() else ply
                 for k, ply in enumerate(plies[s])]
        A, B, D = abd_matrices(stack)
        A0 = abd_matrices(list(plies[s]))[0]
        left = float(np.trace(A[:2, :2]) / max(np.trace(A0[:2, :2]), 1e-300))
        section_of[e] = len(sections)
        sections.append(Laminate(A=A, B=B, D=D, H=shell.sections[s].H * left))
    return FacetShell(shell.nodes, shell.elements, section_of, tuple(sections), shell.reference)


def soften_to_failure(shell: FacetShell, plies: Sequence[list[Ply]], energies: Sequence[Energies], held: dict[tuple[int, int], float],
                      forces: np.ndarray | None = None, pressure: np.ndarray | None = None, ties: Sequence[Tie] = (),
                      glued: Sequence[Glued] = (), stage: Callable[[str], None] | None = None) -> Softening:
    """The loads (and the held values, a moving support's moves) raised until the part can carry no more, its plies softening by
    their fracture energies (see the module). `plies[s]` are section s's engine plies, bottom first, each with its lamina's
    strengths; `energies[s][k]` is ply k's material's."""
    base = np.asarray(shell.section_of, dtype=int)
    ne, count = shell.element_count, max(len(stack) for stack in plies)
    for s, stack in enumerate(plies):
        if any(ply.material.strengths is None for ply in stack):
            raise KernelError(f"section {s} has a ply whose material states no strengths, and plies soften from their strengths")
    length = characteristic_lengths(shell)
    loads_moves = forces is None and pressure is None and any(value != 0.0 for value in held.values())
    damage = np.zeros((ne, count, 4))
    kept = {"onset": np.full((ne, count, 4), np.inf), "delta0": np.zeros((ne, count, 4)), "deltaf": np.zeros((ne, count, 4)),
            "too_long": np.zeros((ne, count, 4), dtype=bool), "longest": np.full((ne, count, 4), np.inf)}
    out = Softening(first_factor=None, ultimate_factor=None, stopped="solves")

    def solve_at(factor: float, d: np.ndarray) -> FacetSolution:
        scaled_held = {key: factor * value for key, value in held.items()}
        out.solves += 1
        return solve_facet(_sections(shell, plies, base, d), scaled_held, None if forces is None else factor * np.asarray(forces),
                           pressure=None if pressure is None else factor * np.asarray(pressure), ties=ties, glued=glued)

    def read(solution: FacetSolution, factor: float, d_before: np.ndarray, st: dict) -> np.ndarray:
        """The damage the solution's strains bring, never less than `d_before`; a mode reached for the first time is written into
        the state `st` (its onset factor, delta0, deltaf), which the caller keeps only once the factor converges."""
        onset, delta0, deltaf, too_long, longest = (st[key] for key in ("onset", "delta0", "deltaf", "too_long", "longest"))
        strains = ply_strains(solution, plies, base)
        d = d_before.copy()
        for s, stack in enumerate(plies):
            members = np.flatnonzero(base == s)
            if not members.size:
                continue
            for k, ply in enumerate(stack):
                eps = strains[members, k]
                sig = eps @ reduced_stiffness(ply.material).T
                ratio = hashin_ratios(sig, ply.material.strengths)  # the factor on this state that reaches each mode
                index = np.where(np.isfinite(ratio), 1.0 / np.maximum(ratio, 1e-300) ** 2, 0.0)
                delta, sigma, shear = equivalent(eps, sig, length[members])
                e_ = energies[s][k]
                energy = np.array([e_.fibre_tension, e_.fibre_compression, e_.matrix_mode_one, e_.matrix_mode_two])
                g = np.column_stack([np.full(members.size, energy[0]), np.full(members.size, energy[1]),
                                     (1 - shear[:, 2]) * energy[2] + shear[:, 2] * energy[3], np.full(members.size, energy[3])])
                reached = index >= 1.0
                new = reached & (delta0[members, k] == 0)
                if new.any():
                    rows, modes = np.nonzero(new)
                    at = members[rows]
                    root = np.sqrt(index[rows, modes])
                    d0 = delta[rows, modes] / root
                    s0 = sigma[rows, modes] / root
                    df = 2 * g[rows, modes] / np.maximum(s0, 1e-300)
                    delta0[at, k, modes] = d0
                    deltaf[at, k, modes] = df
                    longest[at, k, modes] = length[at] * df / np.maximum(d0, 1e-300)  # deltaf > delta0 while L < L deltaf/delta0
                    too_long[at, k, modes] = df <= d0
                    onset[at, k, modes] = np.minimum(factor, np.maximum(factor / root, previous[0]))  # within the step it was reached in
                started = delta0[members, k] > 0
                with np.errstate(divide="ignore", invalid="ignore"):
                    grown = np.where(too_long[members, k], 1.0,
                                     deltaf[members, k] * (delta - delta0[members, k]) / (delta * (deltaf[members, k] - delta0[members, k])))
                grown = np.where(started & (delta > delta0[members, k]), np.clip(grown, 0.0, 1 - DISCOUNT), 0.0)
                d[members, k] = np.maximum(d[members, k], grown)
        return d

    def work_of(solution: FacetSolution, factor: float) -> float:
        from .facet_shell import facet_pressure_loads

        u = solution.displacement
        f = np.zeros_like(u) if forces is None else np.asarray(forces, dtype=float).reshape(u.shape)
        if pressure is not None:
            f = f + facet_pressure_loads(solution.shell, pressure)
        if loads_moves:
            return abs(float((solution.reaction * u).sum())) / max(factor, 1e-300) ** 2
        return abs(float((f * u).sum())) / max(factor, 1e-300)

    try:
        first = solve_at(1.0, damage)
    except KernelError:
        out.stopped = "free to move"
        return out
    start_work = work_of(first, 1.0)
    # the first ply failure as the static answer and the ply discount read it: the lowest over each ply's two faces at its element's
    # four points; a ply softens from where its element's middle reaches a mode, at or above it
    none = np.zeros((len(base), max(len(stack) for stack in plies)), dtype=bool)
    lowest = float(_reach(first, [list(stack) for stack in plies], plies, base, none, none).min())
    if not np.isfinite(lowest):
        out.stopped = "no load reaches a mode"
        return out
    out.first_factor = lowest
    previous = [0.0]  # the factor of the last state that settled, as `read` sees it

    def settle(level: float, d: np.ndarray, trial: dict, most: int) -> tuple[bool, np.ndarray, FacetSolution | None, float, int]:
        """The damage and the answer found together at one level (see the module): the level is the load factor under load control,
        else the work of the loads (f . u) the factor is scaled to. Answers whether it settled, the damage, the solution, the factor
        and the iterations it took."""
        history_d, history_r, last_change, solution, factor = [], [], 0.0, None, level
        for iteration in range(most):
            try:
                solution = solve_at(1.0 if by_work else level, d)
            except KernelError:
                return False, d, None, factor, iteration
            if by_work:
                compliance = work_of(solution, 1.0)
                if compliance > COLLAPSE * start_work:
                    return False, d, None, factor, iteration
                factor = level / compliance
                solution = scaled(solution, factor)
            elif work_of(solution, level) > COLLAPSE * start_work:
                return False, d, None, factor, iteration
            residual = read(solution, factor, d, trial) - d  # the damage these strains bring past the damage solved with (never less)
            change = float((np.abs(residual) / np.maximum(1 - d - residual, DISCOUNT)).max())  # as a share of the stiffness left
            rate = min(change / last_change, 0.99) if last_change > 0 else 0.0  # how fast the iterations close in
            last_change = change
            if change / (1 - rate) < SETTLED:  # what is left, as the rate they close in at says, not the last step alone
                return True, d, solution, factor, iteration
            size = float(np.linalg.norm(residual))
            if history_r and size > float(np.linalg.norm(history_r[-1])):  # a mode reached anew, or a step too long: start the mixing again
                history_d, history_r = [], []
            history_d.append(d.ravel().copy())
            history_r.append(residual.ravel().copy())
            if len(history_d) > ANDERSON + 1:
                history_d.pop(0)
                history_r.pop(0)
            nxt = (d + residual).ravel()
            if len(history_r) > 1:  # Anderson's mixing of the last iterations (as GMRES on the secant map), which alone creeps
                dr = np.diff(np.array(history_r), axis=0).T  # (size, m)
                dd = np.diff(np.array(history_d), axis=0).T
                gamma, *_ = np.linalg.lstsq(dr, residual.ravel(), rcond=None)
                nxt = nxt - (dd + dr) @ gamma
            d = np.clip(nxt.reshape(d.shape), d + residual, 1 - DISCOUNT)  # never back: damage only grows, as it does in the part
        return False, d, solution, factor, most

    peak: dict = {}

    def copy_kept(state: dict) -> dict:
        return {key: value.copy() for key, value in state.items()}

    def keep(trial: dict, d: np.ndarray, solution: FacetSolution, factor: float) -> None:
        kept.update(trial)
        out.last = solution
        out.curve.append((factor, float(np.linalg.norm(solution.displacement[:, :3], axis=1).max()), work_of(solution, factor)))
        out.reactions.append(solution.reaction.copy())
        previous[0] = factor
        if factor >= peak.get("factor", -np.inf):  # the state at the top of the curve, which the answer reads
            peak.update(factor=factor, damage=d, kept=copy_kept(kept))
        if stage is not None:
            stage(f"plies soften at {factor:.4g} times the loads")

    # Under loads the level is the work of the loads, which keeps rising as a crack opens while the load it takes falls (a load that
    # only rose could not pass the top of the curve, nor a crack that runs on at a lower load); under a support's moves alone, the
    # factor on the moves, which does the same.
    by_work = not loads_moves
    good_damage = damage
    good = lowest * start_work if by_work else lowest
    largest, largest_force, level, bad, step, top = 0.0, 0.0, good, None, RISE, None
    while out.solves < MOST_SOLVES:
        trial = {key: value.copy() for key, value in kept.items()}
        settled, d, solution, factor, _ = settle(level, good_damage.copy(), trial, MOST_ITERATIONS)
        if settled and by_work and factor < largest and top is not None and step > ULTIMATE_WITHIN:
            # past the top of the curve within this step: go back to the state at its top and come up to it in shorter steps
            kept, good_damage, good, largest = (copy_kept(top[0]), top[1], top[2], top[3])
            del out.curve[top[4]:], out.reactions[top[4]:]
            previous[0] = largest
            step, bad = step / 4, None
            level = good * (1 + step)
            continue
        if settled:
            if factor < largest:
                step, top = RISE, None  # the top found to its share: on along the curve in whole steps
            keep(trial, d, solution, factor)
            good_damage, good = d, level
            if by_work and factor >= largest:  # the state at the top of the curve so far, to come back to
                top = (copy_kept(kept), d, level, factor, len(out.curve))
            largest = max(largest, factor)
            if by_work and factor < GAVE_WAY * largest:
                out.stopped = "gave way"
                break
            if loads_moves:
                force = float(np.abs(solution.reaction[:, :3]).sum())
                largest_force = max(largest_force, force)
                if force < TRACED_TO * largest_force and largest_force > 0:
                    out.stopped = "traced"
                    break
        else:
            bad = level
        if bad is None:
            level = good * (1 + step)
            continue
        if bad - good > ULTIMATE_WITHIN * max(good, 1e-300):
            level = 0.5 * (good + bad)
            continue
        if not by_work:
            out.stopped = "gave way"
            break
        # A step as short as the curve is read to that will not settle: a crack is running. Let it run at that work; where the work
        # itself turns back (the crack runs on at a lower load and less work), hold the load that work would take and let it run
        # there, until it stops and the curve goes on, or the part gives way.
        if previous[0] < HOLD_BELOW * largest:
            out.stopped = "gave way"  # past the top and falling: a crack running here is the part breaking
            break
        level = bad
        trial = {key: value.copy() for key, value in kept.items()}
        settled, d, solution, factor, _ = settle(level, good_damage.copy(), trial, SPREADING)
        if not settled:
            hold = level / work_of(out.last, previous[0])
            trial = {key: value.copy() for key, value in kept.items()}
            by_work = False
            settled, d, solution, factor, _ = settle(hold, good_damage.copy(), trial, SPREADING)
            by_work = True
        if not settled:
            out.stopped = "gave way"
            break
        out.ran.append(factor)
        keep(trial, d, solution, factor)
        largest = max(largest, factor)
        good_damage, good, bad, top = d, factor * work_of(solution, factor), None, None
        if factor < GAVE_WAY * largest:
            out.stopped = "gave way"
            break
        level = good * (1 + step)
    if out.curve:
        factors = [point[0] for point in out.curve]
        out.ultimate_factor = max(factors) if out.stopped in ("gave way", "traced") else None
    if loads_moves and out.reactions:
        forces_seen = [float(np.abs(r[:, :3]).sum()) for r in out.reactions]
        out.ultimate_factor = out.curve[int(np.argmax(forces_seen))][0]  # the moves at the largest force
    if not loads_moves and peak:  # under loads the answer is the state at the ultimate load, not what followed it
        good_damage, kept = peak["damage"], peak["kept"]
    out.damage = good_damage
    out.onset, out.too_long, out.longest = kept["onset"], kept["too_long"], kept["longest"]
    return out
