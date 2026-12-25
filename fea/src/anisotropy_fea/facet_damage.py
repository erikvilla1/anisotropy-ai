"""Plies that fail one after another as the loads rise, on our shell (F7a, ADR-0205): a progressive failure analysis.

An analyst asked what load a part finally carries does not stop at its first ply failure. In Abaqus a shell's plies are given
Hashin's damage onset and lose stiffness when it is reached; in Ansys a progressive damage of the plies does the same. Here, on
our facet shell, with the loads as stated scaled by one factor:

- Onset is Hashin's (1980) in the ply's fibre axes, four modes, each reached when its index is one (`hashin_ratios`):

      fibre tension       (s1 >= 0)  (s1 / F1t)^2
      fibre compression   (s1 < 0)   (s1 / F1c)^2
      matrix tension      (s2 >= 0)  (s2 / F2t)^2 + (t12 / F6)^2
      matrix compression  (s2 < 0)   (s2 / F2c)^2 + (t12 / F6)^2

  (Abaqus's Hashin with alpha 0, and its transverse shear strength taken as half of F2c, which leaves the compression mode its
  quadratic part). Each index is quadratic in the stress, so the factor on the loads that brings a ply face to it is one over its
  square root: a linear solve at the loads as stated gives every face's factor at once. Where a ply states its transverse shear
  strength ST (a model read from a file that states one), matrix compression is Hashin's whole form,

      (s2 / (2 ST))^2 + ((F2c / (2 ST))^2 - 1) s2 / F2c + (t12 / F6)^2

  whose factor is the positive root of a f^2 + b f = 1, a its quadratic part and b its linear one.
- A ply that fails is discounted where it failed, element by element (the ply discount): a matrix failure leaves it `DISCOUNT` of
  its E2, G12 and nu12, a fibre failure that share of all four. Its strengths stay, so a discounted ply can still fail by fibre.
- The loads rise to the lowest factor at which an intact mode of any ply of any element is reached; every mode reached there, or
  within `STEP` above it, fails (an increment of the loads of 1 %, so a failure creeping element by element round a hole does not
  take a solve for each element, and none fails more than 1 % early);
  the part is solved again at the same factor, and whatever its new stresses bring to failure fails too, until nothing more does
  (the failure spreads at a constant load); then the loads rise again (`progressive_failure`).
- It stops when the part can carry no more: the work the loads do at the factor one has grown `COLLAPSE` times since the start
  (a broken load path), the solve finds the part free to move, or no ply is left to fail. The factor it stopped at is the
  ultimate load's; the first failure's is the first ply failure's, by Hashin.

A ply's failure is smeared over its element, so where stress peaks (at a hole's edge, a point force) the path the failure takes
and the ultimate load depend on the mesh, as every ply discount's do: settled by a mesh study, not by one mesh.

SI units throughout.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field

import numpy as np

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply, abd_matrices

from .facet_shell import IN_PLANE, FacetShell, FacetSolution, Glued, Laminate, Tie, facet_ply_faces, solve_facet
from .mesh import KernelError

MODES = ("fibre tension", "fibre compression", "matrix tension", "matrix compression")
DISCOUNT = 1e-3  # of a failed ply's stiffness in what failed: what it keeps, so the equations keep an answer (the ply discount)
COLLAPSE = 10.0  # the work of the loads at the factor one grown this many times: the part can carry no more
SAME_FACTOR = 1e-6  # a failure within this share of the load factor is at the same load: it spreads, the loads do not rise
STEP = 0.01  # failures within this share above the load factor fail with it, as an increment of the loads by 1 % would take them
MOST_SOLVES = 400  # solves before the analysis stops and says so


def hashin_ratios(stress_12: np.ndarray, strengths, across: float | None = None) -> np.ndarray:
    """Each row's factor on its stress that reaches each of Hashin's four modes (n, 4), in `MODES` order: one over the square root
    of the mode's index, infinite where the mode's sign does not hold (fibre tension under a compressed fibre) or its index is
    nothing. `across`, the ply's transverse shear strength where it states one: matrix compression is then Hashin's whole form
    (see the module), the same as without it where `across` is half of F2c."""
    s = np.asarray(stress_12, dtype=float).reshape(-1, 3)
    s1, s2, t12 = s[:, 0], s[:, 1], s[:, 2]
    index = np.zeros((len(s), 4))
    index[:, 0] = np.where(s1 >= 0, (s1 / strengths.F1t) ** 2, 0.0)
    index[:, 1] = np.where(s1 < 0, (s1 / strengths.F1c) ** 2, 0.0)
    shear = (t12 / strengths.F6) ** 2
    index[:, 2] = np.where(s2 >= 0, (s2 / strengths.F2t) ** 2 + shear, 0.0)
    index[:, 3] = np.where(s2 < 0, (s2 / strengths.F2c) ** 2 + shear, 0.0)
    with np.errstate(divide="ignore"):
        ratio = np.where(index > 0, 1.0 / np.sqrt(np.maximum(index, 1e-300)), np.inf)
    if across is not None:
        a = np.where(s2 < 0, (s2 / (2.0 * across)) ** 2 + shear, 0.0)
        b = np.where(s2 < 0, ((strengths.F2c / (2.0 * across)) ** 2 - 1.0) * s2 / strengths.F2c, 0.0)
        # a f^2 + b f = 1: f = 2 / (b + sqrt(b^2 + 4 a)), which holds as a goes to nothing (f = 1 / b where b is above it)
        root = b + np.sqrt(b * b + 4.0 * a)
        with np.errstate(divide="ignore"):
            ratio[:, 3] = np.where(root > 0, 2.0 / np.maximum(root, 1e-300), np.inf)
    return ratio


def discounted(lamina: Lamina, fibre: bool, matrix: bool) -> Lamina:
    """The lamina a ply is left with: `DISCOUNT` of its E2, G12 and nu12 after a matrix failure, of all four after a fibre one."""
    if not fibre and not matrix:
        return lamina
    return lamina.model_copy(update={"E1": lamina.E1 * (DISCOUNT if fibre else 1.0), "E2": lamina.E2 * DISCOUNT,
                                     "G12": lamina.G12 * DISCOUNT, "nu12": lamina.nu12 * DISCOUNT})


def section_of_plies(plies: list[Ply], H: np.ndarray, intact: list[Ply]) -> Laminate:
    """A laminate of the plies as they are, its transverse shear stiffness the intact one's scaled by how much of its in-plane
    stiffness is left (a crack through a ply lowers its shear across the thickness too, in proportion)."""
    A, B, D = abd_matrices(plies)
    A0 = abd_matrices(intact)[0]
    left = float(np.trace(A[:2, :2]) / max(np.trace(A0[:2, :2]), 1e-300))
    return Laminate(A=A, B=B, D=D, H=H * left)


@dataclass
class Event:
    """Plies that failed together: the load factor, the base section (region), the ply counted from the bottom as the engine counts
    it, its angle, the mode and the elements it failed in."""

    factor: float
    section: int
    ply: int
    angle_deg: float
    mode: str
    elements: list[int]
    spreading: bool  # at the same factor as the failure before it, the load passed on by that failure


@dataclass
class Progress:
    first_factor: float | None
    ultimate_factor: float | None
    stopped: str  # why it stopped: "collapse", "free to move", "every ply failed", "solves", "no strengths"
    events: list[Event] = field(default_factory=list)
    curve: list[tuple[float, float]] = field(default_factory=list)  # (load factor, largest displacement at it, m)
    fibre: np.ndarray | None = None  # (ne, plies) whether each element's ply has failed by fibre
    matrix: np.ndarray | None = None  # (ne, plies) and by matrix
    solves: int = 0
    last: FacetSolution | None = None  # the last solve at the factor one, the damage as it stood


def progressive_failure(shell: FacetShell, plies: Sequence[list[Ply]], held: dict[tuple[int, int], float],
                        forces: np.ndarray | None = None, pressure: np.ndarray | None = None, ties: Sequence[Tie] = (),
                        glued: Sequence[Glued] = (), stage: Callable[[str], None] | None = None,
                        axes: Mapping[int, np.ndarray] | None = None) -> Progress:
    """The loads raised until the part can carry no more (see the module). `plies[s]` are section s's engine plies, bottom first,
    each with its lamina's strengths; the loads are those at the factor one; `axes`, the nodes held in their own
    (`facet_shell.solve_facet`). A section whose plies state no strengths is refused."""
    base = np.asarray(shell.section_of, dtype=int)
    count = max(len(stack) for stack in plies)
    for s, stack in enumerate(plies):
        if any(ply.material.strengths is None for ply in stack):
            raise KernelError(f"section {s} has a ply whose material states no strengths, and plies fail by their strengths")
    ne = shell.element_count
    fibre = np.zeros((ne, count), dtype=bool)
    matrix = np.zeros((ne, count), dtype=bool)
    progress = Progress(first_factor=None, ultimate_factor=None, stopped="solves", fibre=fibre, matrix=matrix)
    factor, start_work = 0.0, None
    forces_all = None if forces is None else np.asarray(forces, dtype=float)
    spreading = False
    for _ in range(MOST_SOLVES):
        damaged_shell, damaged_plies = _damaged(shell, plies, base, fibre, matrix)
        try:
            solution = solve_facet(damaged_shell, held, forces_all, pressure=pressure, ties=ties, glued=glued, axes=axes)
        except KernelError:
            progress.stopped, progress.ultimate_factor = "free to move", factor
            break
        progress.solves += 1
        progress.last = solution
        work = _work(solution, damaged_shell, forces_all, pressure)
        start_work = work if start_work is None else start_work
        largest = float(np.linalg.norm(solution.displacement[:, :3], axis=1).max())
        if factor > 0:
            progress.curve.append((factor, factor * largest))
        if work > COLLAPSE * start_work:
            progress.stopped, progress.ultimate_factor = "collapse", factor
            break
        reach = _reach(solution, damaged_plies, plies, base, fibre, matrix)  # (ne, plies, 4) the factor reaching each intact mode
        if not np.isfinite(reach).any():
            progress.stopped, progress.ultimate_factor = "every ply failed", factor
            break
        lowest = float(reach.min())
        spreading = lowest <= factor * (1 + SAME_FACTOR)
        if not spreading:
            factor = lowest
            progress.curve.append((factor, factor * largest))
            if progress.first_factor is None:
                progress.first_factor = factor
            if stage is not None:
                stage(f"plies fail at {factor:.4g} times the loads")
        failing = reach <= factor * (1 + STEP)
        for s in range(len(plies)):
            for k in range(len(plies[s])):
                for m, mode in enumerate(MODES):
                    elements = np.flatnonzero(failing[:, k, m] & (base == s))
                    if elements.size:
                        progress.events.append(Event(factor=factor, section=s, ply=k, angle_deg=plies[s][k].angle_deg, mode=mode,
                                                     elements=elements.tolist(), spreading=spreading))
        fibre |= failing[:, :, 0] | failing[:, :, 1]
        matrix |= failing[:, :, 2] | failing[:, :, 3]
    return progress


def _damaged(shell: FacetShell, plies: Sequence[list[Ply]], base: np.ndarray, fibre: np.ndarray, matrix: np.ndarray
             ) -> tuple[FacetShell, list[list[Ply]]]:
    """The shell with each element's laminate as its plies' failures leave it: one section for each base section and pattern of
    failures."""
    count = fibre.shape[1]
    keys = np.column_stack([base, fibre.astype(np.int64) * 2 + matrix.astype(np.int64)])
    unique, section_of = np.unique(keys, axis=0, return_inverse=True)
    sections, stacks = [], []
    for row in unique:
        s, states = int(row[0]), row[1:]
        intact = list(plies[s])
        now = [ply.model_copy(update={"material": discounted(ply.material, bool(states[k] & 2), bool(states[k] & 1))})
               if k < count and states[k] else ply for k, ply in enumerate(intact)]
        sections.append(section_of_plies(now, shell.sections[s].H, intact) if any(states[: len(intact)]) else shell.sections[s])
        stacks.append(now)
    return FacetShell(shell.nodes, shell.elements, section_of.ravel(), tuple(sections), shell.reference), stacks


def _work(solution: FacetSolution, shell: FacetShell, forces: np.ndarray | None, pressure: np.ndarray | None) -> float:
    """The work the loads do at the factor one: the forces times the displacements, the pressures' through their nodal loads."""
    from .facet_shell import facet_pressure_loads

    f = np.zeros_like(solution.displacement) if forces is None else forces.reshape(solution.displacement.shape)
    if pressure is not None:
        f = f + facet_pressure_loads(shell, pressure)
    return abs(float((f * solution.displacement).sum()))


def _reach(solution: FacetSolution, damaged_plies: list[list[Ply]], plies: Sequence[list[Ply]], base: np.ndarray,
           fibre: np.ndarray, matrix: np.ndarray, across: Sequence[Sequence[float | None]] | None = None) -> np.ndarray:
    """Each element's ply's factor on the loads that reaches each of its intact modes (ne, plies, 4), the lowest over the ply's two
    faces at the element's four points; infinite for a mode that has failed (both fibre modes once the fibre has, both matrix modes
    once the matrix has) and for a ply past the element's laminate. `across` as `hashin_ratios` takes it, by section and ply."""
    faces = facet_ply_faces(solution, damaged_plies, IN_PLANE)
    ne, count = fibre.shape
    reach = np.full((ne, count, 4), np.inf)
    section = base[faces.element]
    for s, stack in enumerate(plies):
        for k, ply in enumerate(stack):
            rows = np.flatnonzero((section == s) & (faces.ply == k))
            if not rows.size:
                continue
            ratio = hashin_ratios(faces.stress_12[rows], ply.material.strengths, None if across is None else across[s][k])
            per = np.full((ne, 4), np.inf)
            np.minimum.at(per, faces.element[rows], ratio)
            members = np.flatnonzero(base == s)
            reach[members, k] = per[members]
    reach[:, :, :2][fibre] = np.inf
    reach[:, :, 2:][matrix | fibre] = np.inf
    return reach
