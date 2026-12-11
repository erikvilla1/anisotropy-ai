"""A layup for each region of a part, sized to carry the loads stated on it (ADR-0173, slice 5a of the general part agent).

A part mapped from its STEP file (ADR-0167), set up (`anisotropy.part-setup.v1`, ADR-0168) and solvable by the part flow (ADR-0169,
ADR-0182 amendment 4) is designed here: which stack of one library ply material, at the angles allowed, each region should have so that
its lowest strength ratio is at least a target. The method is the fully stressed design loop of aerostructures sizing, by the resultants
each wall carries:

1. The part is solved as it is set up, its starting layup in every region (`part_solve.solve`).
2. Every element's plies are taken through the thickness into the laminate's resultants N = (Nx, Ny, Nxy) and M = (Mx, My, Mxy), in
   the element's own material axes, x along its 0 degree direction as the solve oriented it and z out of side A (`resultants`). A
   ply's stress varies linearly through it, so the integrals are exact from the stress on its two faces, which the solve reads. On our
   shell the places it reads at an edge are taken too, a free edge's corners, a hole's sides and a clamped edge's sides, so a layup
   is sized where the answer reads its lowest ratio (ADR-0173 amendment 1).
3. For each region to design, every stack of the family (`candidate_stacks`: symmetric, balanced, the angles allowed, the engine's
   design rules met, at most the plies allowed, stacked by one rule, `half_stack`) is given those resultants, and its lowest strength
   ratio over the region's every point is the engine's (`stack_ratios`: the ABD matrix inverted once per stack, every point's plies
   by `response.ply_surface_arrays` and `failure.scaled_strength_ratios`, the setup's criterion). The lightest stack whose lowest
   ratio reaches the target is chosen, a tie going to the higher ratio (`size_region`); when none does, the strongest.
4. A stiffer region draws more load, so the chosen layups are solved again and sized again, round after round, until no region's
   layup changes or `MOST_ROUNDS` sizings have been made, when the last choice is solved once more. The last solve verifies the
   layups it solved: the design is `designed` only when every designed region's lowest ratio in it, the solve's own, reaches the
   target, and `fell short` otherwise, each region that does not named with why.
5. A part with a hole has its verifying solve refined round each hole until the answer settles, as a part's own solve is
   (`part_hole_study.settle`, ADR-0182 amendment 8), so the target is judged on the settled stress at the holes; a design that has
   no time left for that study, or whose study does not settle, says that the stress at the holes is not known from its mesh.

The mesh is made once, at an element size that suits the thickest stack allowed (a hosted job's ceiling is lowered for thicker
laminates, `part_solve.most_elements_for`), and solved round after round with each round's plies, so every round sees the same
elements. Nothing in the answer is computed but by the engine (stiffness, ply stresses, strength ratios, design rules, masses per
area through `part_setup`'s check) and by `part_solve` (the solves); this module only takes the solve's ply stresses through the
thickness and keeps the rounds.

Units at the boundary: millimetres, newtons, kilopascals and degrees, as the setup states them; SI inside (ADR-0002).
"""

from __future__ import annotations

import copy
import gc
import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import scaled_strength_ratios
from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply
from anisotropy_engine.layup_rules import RuleLimits, layup_rules
from anisotropy_engine.library import find_dataset, library_material
from anisotropy_engine.response import abd_matrix, ply_surface_arrays
from anisotropy_engine.rotation import stress_transformation
from anisotropy_engine.summary import RELATIVE_TOLERANCE

from .part_hole_study import MOST_MESHES, SETTLE_STAGE, settle
from .part_setup import CORE_FAMILY, THICKEST_PLY_MM, check_part_setup, engine_plies
from .part_solve import (
    HOLE_CHECK,
    MM,
    PartSolveRefused,
    Solved,
    build_model,
    default_element_size,
    expected_elements,
    most_elements_for,
    narrow_floor,
    read_setup,
    setup_ready,
    size_within_ceiling,
    solve,
    surface_walls,
    too_many_elements,
    offsets_of,
)

SCHEMA = "anisotropy.part-design.v1"
SETUP_SCHEMA = "anisotropy.part-setup.v1"
FAMILY = (0.0, 45.0, -45.0, 90.0)  # the angles a design may allow; +45 and -45 together, so every stack is balanced
MOST_ROUNDS = 3  # sizings; a fourth solve verifies the third's choice when the layups have not settled
MOST_PLIES = 64  # the thickest stack a design takes: the hosted ceiling was measured to 64 plies (ADR-0170)
LARGEST_TARGET = 100.0  # a strength ratio past this is a typing error
SEED_POINTS = 32  # the points a stack is first tried at: the solve's weakest in the region, beside each resultant's largest
CHUNK_VALUES = 500_000  # points times plies taken at once through `ply_surface_arrays`, about 100 MB of its arrays
LIMITS = RuleLimits()  # the engine's default design rules (ADR-0123): 10 % in each direction, at most 4 plies of one angle in a row
DESIGN_KEYS = ("target_strength_ratio", "material", "ply_thickness_mm", "most_plies")
DESIGN_OPTIONAL = ("dataset", "angles_degrees", "regions")
STACKING = ("symmetric about its middle and written by its half from side A; +45/-45 on the outside when the angles allow them; the "
            "rest of the half's plies, a +45/-45 pair counted as one, dealt one at a time to the angle furthest behind its even share, "
            "a tie to 0 before +45/-45 before 90; kept only when the engine's design rules are met (ADR-0123's default limits), the "
            "10 % rule over the angles allowed")


class PartDesignRefused(PartSolveRefused):
    """A design that cannot be made as asked; the message says why, in plain words."""


# ------------------------------------------------------------------------------------------------------------------------- the request

@dataclass(frozen=True)
class Design:
    """What a design is asked for (`read_design`)."""

    target: float
    material_id: str
    dataset: str | None  # as the request names it; None for the library's own
    ply_thickness_mm: float
    angles: tuple[float, ...]
    angles_stated: bool
    most_plies: int
    regions: tuple[str, ...]  # the regions to design, in the setup's order
    regions_stated: bool
    lamina: Lamina
    material_words: str  # "im7-8552 (its dataset)"


def read_design(design, setup: dict) -> Design:
    """The request's `design`, refused in a plain sentence unless it is one:

    - `target_strength_ratio` (required, never defaulted: ADR-0003): the lowest strength ratio every designed region must reach in the
      verifying solve, from 1 to `LARGEST_TARGET`;
    - `material` (required) and `dataset` (optional, the library's own when not named): a ply material of the engine's library, not a
      core, with the strengths the criterion reads;
    - `ply_thickness_mm` (required, as a setup's ply states it, ADR-0168 option 4): more than 0 and at most 2 mm;
    - `most_plies` (required): the thickest stack a region may have, from 2 to `MOST_PLIES`; it sets the element size too;
    - `angles_degrees` (optional, `FAMILY` when not stated, and the answer says so): angles of 0, 45, -45 and 90, +45 and -45 together;
    - `regions` (optional, every region of the setup when not stated): the ids of the regions to design; the others keep their layup.

    An optional key given as null is not stated, as if it were left out: the plan a page sends writes every key (ADR-0174)."""
    if not isinstance(design, dict):
        raise PartDesignRefused("The request's design is not an object")
    design = {key: value for key, value in design.items() if not (key in DESIGN_OPTIONAL and value is None)}
    for key in design:
        if key not in DESIGN_KEYS and key not in DESIGN_OPTIONAL:
            raise PartDesignRefused(f"The design has {_quoted(key)}, which it does not take: it takes {', '.join(DESIGN_KEYS + DESIGN_OPTIONAL)}")
    for key in DESIGN_KEYS:
        if key not in design:
            raise PartDesignRefused(f"The design has no {key}" + (": a design is sized to a target the engineer states" if key == "target_strength_ratio" else ""))
    target = _number(design["target_strength_ratio"], "The design's target_strength_ratio")
    if not 1 <= target <= LARGEST_TARGET:
        raise PartDesignRefused(f"The design's target_strength_ratio is from 1 to {LARGEST_TARGET:g}, the factor on every load at which the "
                                "first ply fails: 1 is first-ply failure at the loads stated")
    material_id = design["material"]
    if not isinstance(material_id, str) or not material_id.strip() or len(material_id) > 200:
        raise PartDesignRefused("The design's material is a ply material's id in the library")
    dataset = design.get("dataset")
    if dataset is not None and (not isinstance(dataset, str) or not dataset.strip() or len(dataset) > 200):
        raise PartDesignRefused("The design's dataset is a dataset's id in the library")
    try:
        record = find_dataset(material_id, dataset)
    except ValueError:
        raise PartDesignRefused(f"The library has no {material_id}" + (f" with the dataset {dataset}" if dataset else "")
                                + ": name a ply material of the library") from None
    if record.get("family") == CORE_FAMILY:
        raise PartDesignRefused(f"{material_id} is a sandwich core: a design stacks plies")
    try:
        found = library_material(material_id, dataset)
    except ValueError:
        raise PartDesignRefused(f"The library gives {material_id} no elastic constants for a ply") from None
    if found.lamina.strengths is None:
        raise PartDesignRefused(f"The library gives {material_id} no strengths, so no stack of it has a strength ratio")
    thickness = _number(design["ply_thickness_mm"], "The design's ply_thickness_mm")
    if not 0 < thickness <= THICKEST_PLY_MM:
        raise PartDesignRefused(f"The design's ply_thickness_mm is more than 0 and at most {THICKEST_PLY_MM:g} mm")
    most = design["most_plies"]
    if isinstance(most, bool) or not isinstance(most, int) or not 2 <= most <= MOST_PLIES:
        raise PartDesignRefused(f"The design's most_plies is a whole number from 2 to {MOST_PLIES}, the thickest stack a region may have")
    angles, angles_stated = FAMILY, "angles_degrees" in design
    if angles_stated:
        listed = design["angles_degrees"]
        if not isinstance(listed, list) or not listed:
            raise PartDesignRefused("The design's angles_degrees is a list of the angles allowed: 0, 45, -45 and 90")
        angles = tuple(_number(a, "An angle of the design's angles_degrees") for a in listed)
        if any(a not in FAMILY for a in angles) or len(set(angles)) != len(angles):
            raise PartDesignRefused("The design's angles_degrees are each one of 0, 45, -45 and 90, once")
        if (45.0 in angles) != (-45.0 in angles):
            raise PartDesignRefused("The design's angles_degrees allow +45 and -45 together, so every stack is balanced")
        angles = tuple(a for a in FAMILY if a in angles)
    ids = [region.get("id") for region in setup.get("regions", []) if isinstance(region, dict)]
    regions, regions_stated = tuple(ids), "regions" in design
    if regions_stated:
        listed = design["regions"]
        if not isinstance(listed, list) or not listed or not all(isinstance(r, str) for r in listed):
            raise PartDesignRefused("The design's regions is a list of the setup's region ids to design")
        if len(set(listed)) != len(listed):
            raise PartDesignRefused("The design's regions name a region twice")
        unknown = [r for r in listed if r not in ids]
        if unknown:
            raise PartDesignRefused(f"The design's regions name {unknown[0][:20]}, which is not a region of the setup")
        regions = tuple(r for r in ids if r in listed)
    words = f"{found.material_id} ({found.dataset})"
    return Design(target, material_id, dataset, thickness, angles, angles_stated, most, regions, regions_stated, found.lamina, words)


def _number(value, what: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise PartDesignRefused(f"{what} is not a number")
    return float(value)


def _quoted(key) -> str:
    text = str(key)
    return repr(text if len(text) <= 40 else text[:40] + "...")


# ------------------------------------------------------------------------------------------------------------------- the resultants

@dataclass(frozen=True)
class Resultants:
    """The laminate's resultants under each in-plane point of every element (`resultants`): the element, its in-plane point (0 to 3;
    a place read at an edge -1 less its index, `Solved.edges`), where the point lies on the mid-surface (m), N = [Nx, Ny, Nxy] (N/m)
    and M = [Mx, My, Mxy] (N m/m) in the element's own axes: x along its 0 degree direction, y 90 degrees from it about the normal out
    of side A, z along that normal, and the lowest strength ratio of the plies solved under it."""

    element: np.ndarray
    point: np.ndarray
    place: np.ndarray
    N: np.ndarray
    M: np.ndarray
    lowest: np.ndarray

    @cached_property
    def loads(self) -> np.ndarray:
        """[Nx, Ny, Nxy, Mx, My, Mxy] per row, the engine's order (`response.Loads.as_vector`)."""
        return np.hstack([self.N, self.M])


def resultants(solved: Solved, edges: bool = False) -> Resultants:
    """Every element's resultants from the solve's stress on both faces of each ply (`part_solve.ply_faces`): each face's stress is
    turned from the ply's fibre axes into the element's by the engine's transformation (`rotation.stress_transformation` of minus the
    ply's angle), and, the stress varying linearly through a ply between its faces at z_b and z_t, t = z_t - z_b,

        N = sum over the plies of t (sigma_b + sigma_t) / 2,
        M = sum over the plies of t / 6 [sigma_b (2 z_b + z_t) + sigma_t (z_b + 2 z_t)],

    exactly. z is the height along the normal out of side A from the mid-surface, the engine's z for the plies listed side B first.
    With `edges`, the places our shell reads at an edge (`Solved.edges`) follow the Gauss points, each its own row, `point` -1 less
    its index: the answer's lowest ratio is read there as well (ADR-0182 amendments 3, 8 and 14; ADR-0173 amendment 1)."""
    parts = [_resultants_of(solved.points, solved, 0)]
    if edges and solved.edges is not None and solved.edges.element.size:
        parts.append(_resultants_of(solved.edges, solved, -1))
    return Resultants(*(np.concatenate([getattr(part, name) for part in parts]) for name in Resultants.__dataclass_fields__))


def _resultants_of(faces, solved: Solved, sign: int) -> Resultants:
    """`resultants` under each place of these faces, `faces.point` its point within the element (`sign` 0) or its index among the
    places read at an edge (`sign` -1, given as -1 less it)."""
    model, setup = solved.model, solved.setup
    order = np.lexsort((faces.height, faces.ply, faces.point, faces.element))
    bottom, top = order[0::2], order[1::2]
    if (bottom.size != top.size or (faces.element[bottom] != faces.element[top]).any() or (faces.point[bottom] != faces.point[top]).any()
            or (faces.ply[bottom] != faces.ply[top]).any() or not (faces.height[bottom] < faces.height[top]).all()):
        raise PartDesignRefused("The solve did not give both faces of every ply under every point, so its resultants cannot be taken")
    element, ply = faces.element[bottom], faces.ply[bottom]
    angle = np.empty(bottom.size)
    for k, region in enumerate(setup.regions):
        chosen = model.region_of[element] == k
        angle[chosen] = np.array([p.angle_deg for p in region.plies])[ply[chosen]]
    sigma_b, sigma_t = np.empty((bottom.size, 3)), np.empty((bottom.size, 3))
    for value in np.unique(angle):
        chosen = angle == value
        back = stress_transformation(-float(value))  # [sigma_x, sigma_y, tau_xy] = T(-theta) [sigma1, sigma2, tau12]
        sigma_b[chosen] = faces.stress_12[bottom[chosen]] @ back.T
        sigma_t[chosen] = faces.stress_12[top[chosen]] @ back.T
    z_b, z_t = faces.height[bottom][:, None], faces.height[top][:, None]
    t = z_t - z_b
    n_part = t * (sigma_b + sigma_t) / 2
    m_part = t / 6 * (sigma_b * (2 * z_b + z_t) + sigma_t * (z_b + 2 * z_t))
    keys, slot = np.unique(np.column_stack([element, faces.point[bottom]]), axis=0, return_inverse=True)
    slot = slot.ravel()
    N, M = np.zeros((len(keys), 3)), np.zeros((len(keys), 3))
    np.add.at(N, slot, n_part)
    np.add.at(M, slot, m_part)
    lowest = np.full(len(keys), np.inf)
    np.minimum.at(lowest, slot, np.minimum(faces.ratio[bottom], faces.ratio[top]))
    first = np.zeros(len(keys), dtype=np.int64)
    first[slot[::-1]] = bottom[::-1]  # any face under the point: its place less its height along the normal is the mid-surface's
    lift = faces.height[first] + offsets_of(model, solved.setup, faces.element[first])  # to the drawn surface (ADR-0169 am. 15)
    place = faces.place[first] - lift[:, None] * model.normals[faces.element[first]]
    point = keys[:, 1] if sign == 0 else -1 - keys[:, 1]
    return Resultants(element=keys[:, 0], point=point, place=place, N=N, M=M, lowest=lowest)


# ---------------------------------------------------------------------------------------------------------------------- the stacks

def half_stack(zeros: int, pairs: int, nineties: int) -> tuple[float, ...]:
    """The half of a symmetric stack from side A to its middle, by the stacking rule (`STACKING`): +45/-45 first when it holds a pair,
    then its other plies, a pair counted as one, each placed at the angle furthest behind its even share of those placed so far, a tie
    to 0 before +45/-45 before 90."""
    half: list[float] = []
    left = {"0": zeros, "pair": pairs, "90": nineties}
    if pairs:
        half += [45.0, -45.0]
        left["pair"] -= 1
    units = sum(left.values())
    placed = dict.fromkeys(left, 0)
    for k in range(units):
        # behind = share * (k + 1) - placed, scaled by `units` to stay in whole numbers; max keeps the first on a tie
        kind = max((name for name in left if placed[name] < left[name]), key=lambda name: left[name] * (k + 1) - placed[name] * units)
        placed[kind] += 1
        half += [45.0, -45.0] if kind == "pair" else [0.0 if kind == "0" else 90.0]
    return tuple(half)


def stack_words(angles: tuple[float, ...] | list[float]) -> str:
    """A symmetric stack as an engineer writes it, by its half: [45/-45/0/90]s."""
    half = angles[: len(angles) // 2]
    return "[" + "/".join(f"{a:g}" for a in half) + "]s"


@dataclass(frozen=True)
class Candidate:
    """A stack of the family: its angles from side A (a symmetric stack reads the same from side B), the engine's plies, and how the
    half was made up."""

    angles: tuple[float, ...]
    plies: tuple[Ply, ...]  # the engine's order: side B first (`part_setup.engine_plies`)
    zeros: int
    pairs: int
    nineties: int

    @property
    def count(self) -> int:
        return len(self.angles)

    @cached_property
    def inverse(self) -> np.ndarray:
        """The inverted ABD matrix, once per stack: [eps0; kappa] = inverse [N; M]."""
        return np.linalg.inv(abd_matrix(list(self.plies)))


def candidate_stacks(design: Design) -> list[Candidate]:
    """Every stack of the family a design may choose, fewest plies first: symmetric (written by its half, `half_stack`), balanced
    (+45 and -45 in pairs), of the design's material, ply thickness and angles, at most `most_plies` plies, and meeting the engine's
    design rules at their default limits (`layup_rules.layup_rules`; the 10 % rule over the angles the design allows)."""
    allowed = set(design.angles)
    out = []
    for size in range(1, design.most_plies // 2 + 1):
        for pairs in range(size // 2 + 1) if 45.0 in allowed else (0,):
            for zeros in range(size - 2 * pairs + 1) if 0.0 in allowed else (0,):
                nineties = size - 2 * pairs - zeros
                if nineties and 90.0 not in allowed:
                    continue
                half = half_stack(zeros, pairs, nineties)
                angles = half + half[::-1]
                plies = tuple(engine_plies([(design.lamina, angle, design.ply_thickness_mm) for angle in angles]))
                if rules_met(plies, design.angles):
                    out.append(Candidate(angles, plies, zeros, pairs, nineties))
    if not out:
        raise PartDesignRefused(f"No stack of at most {design.most_plies} plies at {_angles_words(design.angles)} meets the design rules "
                                "(symmetric, balanced, at least 10 % of the plies at each angle allowed, at most "
                                f"{LIMITS.max_in_a_row} of one angle in a row): allow more plies or other angles")
    return out


def rules_met(plies, angles: tuple[float, ...]) -> bool:
    """The engine's four design rules of a stack (ADR-0123) at their default limits; the 10 % rule is judged over the angles allowed,
    a direction the designer leaves out being their choice."""
    ten, in_a_row, balance, symmetry = layup_rules(list(plies), LIMITS)
    shares = ten.detail["shares"]
    spread = all(shares[f"{a:g}"] >= LIMITS.min_share - RELATIVE_TOLERANCE for a in angles)
    return spread and in_a_row.met and balance.met and symmetry.met


def _listed(items: list[str]) -> str:
    shown = items[:12]
    more = len(items) - len(shown)
    if more:
        return f"{', '.join(shown)} and {more} more"
    return shown[0] if len(shown) == 1 else ", ".join(shown[:-1]) + " and " + shown[-1]


def _angles_words(angles) -> str:
    words = [f"{a:g}" for a in angles]
    return (words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]) + " degrees"


# ------------------------------------------------------------------------------------------------------------------------- the ratios

def stack_ratios(plies: list[Ply] | tuple[Ply, ...], criterion: str, loads: np.ndarray, inverse: np.ndarray | None = None
                 ) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """For each row of `loads` ([Nx, Ny, Nxy, Mx, My, Mxy], N/m and N m/m, the engine's order), the stack's lowest strength ratio over
    both faces of every ply, and the ply (the engine's index, side B first) and face (0 the bottom, 1 the top) where it lies: the
    engine's first-ply failure (`failure.first_ply_failure`) of every row at once. The ABD matrix is inverted once (`inverse`, when
    given, is that inverse); each row's mid-plane strains and curvatures are its loads through it, its ply faces' stresses the engine's
    `response.ply_surface_arrays`, and their ratios the engine's `failure.scaled_strength_ratios`, ply by ply, taken
    `CHUNK_VALUES` at a time."""
    plies = list(plies)
    loads = np.asarray(loads, dtype=float)
    inverse = np.linalg.inv(abd_matrix(plies)) if inverse is None else inverse
    count = len(plies)
    lowest = np.empty(loads.shape[0])
    where_ply = np.empty(loads.shape[0], dtype=np.int64)
    where_face = np.empty(loads.shape[0], dtype=np.int64)
    step = max(1, CHUNK_VALUES // count)
    for start in range(0, loads.shape[0], step):
        part = loads[start:start + step]
        deformation = part @ inverse.T
        _, _, _, stress_12 = ply_surface_arrays(plies, deformation[:, :3], deformation[:, 3:])  # (n, plies, 2, 3)
        ratio = np.empty(stress_12.shape[:3])
        for k, ply in enumerate(plies):
            ratio[:, k, :] = scaled_strength_ratios(criterion, ply.material, stress_12[:, k].reshape(-1, 3), None,
                                                    with_modes=False)[0].reshape(-1, 2)
        flat = ratio.reshape(ratio.shape[0], -1)
        at = np.argmin(flat, axis=1)
        lowest[start:start + step] = flat[np.arange(flat.shape[0]), at]
        where_ply[start:start + step], where_face[start:start + step] = at // 2, at % 2
    return lowest, where_ply, where_face


@dataclass(frozen=True)
class Sizing:
    """A region's choice in one round: the stack, its lowest ratio on the round's resultants and where (the point's row), whether it
    reaches the target, how many stacks were tried at the screen's points and how many at every point."""

    candidate: Candidate
    ratio: float
    row: int
    met: bool
    screened: int
    everywhere: int


def size_region(candidates: list[Candidate], loads: np.ndarray, criterion: str, target: float, seed: np.ndarray) -> Sizing:
    """The lightest stack whose lowest ratio over `loads` (the region's rows) reaches `target`, a tie of plies going to the higher
    ratio; when none does, the strongest, a tie going to the fewer plies. One material and one ply thickness make fewer plies lighter.

    A stack's lowest ratio over a few rows is never below its lowest over them all, so each stack is first tried at the rows in
    `seed` and at every row where a stack tried at all of them was weakest: one that falls below the target there is dropped
    exactly, and the rest are tried at every row, the most promising first, until none left could beat the best found."""
    screen = set(int(r) for r in seed)
    full: dict[int, tuple[float, int]] = {}

    def everywhere(index: int) -> tuple[float, int]:
        if index not in full:
            ratio, _, _ = stack_ratios(candidates[index].plies, criterion, loads, candidates[index].inverse)
            row = int(np.argmin(ratio))
            full[index] = (float(ratio[row]), row)
            screen.add(row)
        return full[index]

    screened: set[int] = set()

    def at_screen(indices: list[int]) -> list[tuple[float, int]]:
        rows = np.array(sorted(screen), dtype=np.int64)
        screened.update(indices)
        return [(float(stack_ratios(candidates[i].plies, criterion, loads[rows], candidates[i].inverse)[0].min()), i) for i in indices]

    by_count: dict[int, list[int]] = {}
    for index, candidate in enumerate(candidates):
        by_count.setdefault(candidate.count, []).append(index)
    for count in sorted(by_count):
        hopeful = sorted((item for item in at_screen(by_count[count]) if item[0] >= target), key=lambda item: -item[0])
        best: tuple[float, int] | None = None
        for upper, index in hopeful:
            if best is not None and best[0] >= upper:
                break  # no stack left at this count can beat it: each one's ratio is at most its ratio at the screen
            ratio, _ = everywhere(index)
            if ratio >= target and (best is None or ratio > best[0]):
                best = (ratio, index)
        if best is not None:
            return Sizing(candidates[best[1]], best[0], full[best[1]][1], True, len(screened), len(full))
    strongest: tuple[float, int] | None = None
    for upper, index in sorted(at_screen(list(range(len(candidates)))), key=lambda item: (-item[0], candidates[item[1]].count)):
        if strongest is not None and strongest[0] >= upper:
            break
        ratio, _ = everywhere(index)
        if strongest is None or ratio > strongest[0] or (ratio == strongest[0] and candidates[index].count < candidates[strongest[1]].count):
            strongest = (ratio, index)
    assert strongest is not None
    return Sizing(candidates[strongest[1]], strongest[0], full[strongest[1]][1], False, len(screened), len(full))


# -------------------------------------------------------------------------------------------------------------------------- the loop

def design_part(step_path: Path | str, part_map: dict, setup: dict, design: dict, element_size_mm: float | None = None,
                most_elements: int | None = None, on_stage: Callable[[str, str | None], None] | None = None, rounds: int = MOST_ROUNDS,
                budget_s: float | None = None, ccx: str | None = None) -> dict:
    """The part-design (`anisotropy.part-design.v1`, see the module and ADR-0173) of a part's regions under its setup's loads.

    `element_size_mm` is the request's, kept through every round; without it, the solve's rule, made larger when a ceiling of
    `most_elements` (stated for 8 plies, lowered for the thickest stack allowed, `part_solve.most_elements_for`) would refuse it. A
    size, given or not, whose mesh would pass that ceiling at the thickest stack is refused before it is solved. `on_stage` is told
    each stage (`check`, `mesh`, `solve k`, `size k`) as it begins, and within a solve its own steps. `rounds` is the most sizings;
    `budget_s`, when given, is the time the design may take: no third or later solve is started that the longest solve so far, and a
    fifth of it, would take past it, and the last solve made verifies the layups it solved. Raises `PartDesignRefused` (a
    `part_solve.PartSolveRefused`) in a plain sentence for what cannot be designed."""
    began = time.monotonic()
    tell = on_stage or (lambda _stage, _step: None)
    tell("check", None)
    surface_walls(part_map)
    start_check = setup_ready(part_map, setup)
    wanted = read_design(design, setup)
    stated = read_setup(part_map, setup)
    cored = [region.id for region in stated.regions if any(ply.core for ply in region.plies)]
    if cored:  # ADR-0169 amendment 14
        raise PartDesignRefused(f"{_listed(cored)} {'has' if len(cored) == 1 else 'have'} a sandwich core layer, and a design stacks "
                                "plies of one material only for now")
    criterion = stated.criterion
    if criterion not in ("max_stress", "tsai_hill"):  # the setup's check and the solve refuse the others first
        raise PartDesignRefused(f"A design reads the strength ratios of maximum stress or Tsai-Hill, not {criterion}")
    candidates = candidate_stacks(wanted)
    designed = [k for k, region in enumerate(stated.regions) if region.id in wanted.regions]
    thickest = [max(len(region.plies), wanted.most_plies) if k in designed else len(region.plies) for k, region in enumerate(stated.regions)]
    if element_size_mm is not None and (isinstance(element_size_mm, bool) or not isinstance(element_size_mm, (int, float))
                                        or not math.isfinite(element_size_mm) or element_size_mm <= 0):
        raise PartDesignRefused("The element size must be a positive number of millimetres")

    # The element size, for the thickest stack allowed, kept through every round.
    region_of_wall = {wall: k for k, region in enumerate(stated.regions) for wall in region.walls}
    size_rule, across = None, None
    if most_elements is not None:
        plies = [thickest[region_of_wall[wall["id"]]] for wall in part_map["walls"]]
        most = most_elements_for(most_elements, plies, [float(wall["area_mm2"]) for wall in part_map["walls"]])
        lowered = plies if most < most_elements else None
        if element_size_mm is None:
            try:
                element_size_mm, size_rule = size_within_ceiling(part_map, most, lowered)
            except PartSolveRefused as refused:  # the solve's sentence, and what a design can change
                raise PartDesignRefused(f"{refused}. A design is meshed for the thickest stack it allows, {wanted.most_plies} plies "
                                        "here: allow fewer plies") from None
        expected = expected_elements(part_map, element_size_mm)
        if expected > most:
            raise too_many_elements(expected, most, element_size_mm, about=True, plies=lowered)
        across = narrow_floor(part_map, element_size_mm, most - expected)  # our shell's rows across narrow walls (ADR-0182 amendment 9)
    elif element_size_mm is None:
        element_size_mm, size_rule = default_element_size(part_map)
    tell("mesh", None)
    model = build_model(Path(step_path), part_map, stated, float(element_size_mm), size_rule, across=across)
    if most_elements is not None:
        per_element = np.array(thickest)[model.region_of]
        most = most_elements_for(most_elements, per_element)
        if model.mesh.elements.shape[0] > most:
            raise too_many_elements(int(model.mesh.elements.shape[0]), most, model.element_size_mm,
                                    plies=per_element if most < most_elements else None)

    current = copy.deepcopy(setup)
    last: tuple[dict, Solved] | None = None  # the last solve's setup and answer: it verifies the layups it solved
    start_ratios: dict[int, float] = {}  # each region's lowest ratio in the first solve, of the setup as given
    seconds: list[float] = []
    rounds_out: list[dict] = []
    last_sizing: dict[str, Sizing] = {}
    settled, stopped = False, None
    for k in range(1, rounds + 2):
        if budget_s is not None and k >= 3 and time.monotonic() - began + 1.2 * max(seconds) > budget_s:
            stopped = (f"another solve, which takes about {max(seconds):.0f} s here, would pass the {budget_s:.0f} s a design may take, so "
                       f"solve {k - 1} verifies the layups it solved")
            break
        last = None  # a solve's ply faces take memory beside the next solve's CalculiX: only the last is kept
        gc.collect()
        tell(f"solve {k}", None)
        clock = time.monotonic()
        solved = solve(step_path, part_map, current, most_elements=most_elements, model=model, ccx=ccx,
                       on_stage=lambda step, k=k: tell(f"solve {k}", step))
        seconds.append(time.monotonic() - clock)
        last = (current, solved)
        read = _read(solved)
        face_region = solved.model.region_of[read.element]
        if k == 1:
            start_ratios = {index: float(np.min(read.ratio[face_region == index])) for index in range(len(stated.regions))}
        if k == rounds + 1:  # the last choice, verified
            stopped = f"the layups had not settled after {rounds} sizings, so solve {k} verifies the last of them"
            break
        tell(f"size {k}", None)
        loads = resultants(solved, edges=True)
        region_rows = solved.model.region_of[loads.element]
        weakest = loads.lowest
        entry = {"round": k, "solve_seconds": round(seconds[-1], 1), "regions": []}
        changed = []
        for index in designed:
            region = stated.regions[index]
            rows = np.nonzero(region_rows == index)[0]
            seed = _seed(loads.loads[rows], weakest[rows])
            sizing = size_region(candidates, loads.loads[rows], criterion, wanted.target, seed)
            last_sizing[region.id] = sizing
            solved_region = _region_of(current, region.id)
            solved_ratio = float(np.min(read.ratio[face_region == index]))
            solved_plies = engine_plies([(ply.lamina, ply.angle_deg, ply.thickness_m / MM) for ply in solved.setup.regions[index].plies])
            on_resultants = float(np.min(stack_ratios(solved_plies, criterion, loads.loads[rows])[0]))
            change = _plies(wanted, sizing.candidate.angles) != solved_region["plies"]
            if change:
                changed.append(region.id)
            entry["regions"].append({
                "id": region.id, "solved_plies": len(solved_region["plies"]), "lowest_strength_ratio": _round(solved_ratio),
                "on_resultants": _round(on_resultants), "chosen_angles_degrees": list(sizing.candidate.angles),
                "chosen_stack": stack_words(sizing.candidate.angles), "chosen_plies": sizing.candidate.count,
                "chosen_ratio": _round(sizing.ratio), "chosen_meets_target": sizing.met, "chosen_at_mm": _mm(loads.place[rows[sizing.row]]),
                "stacks_tried": sizing.screened, "stacks_tried_everywhere": sizing.everywhere, "changed": change})
        rounds_out.append(entry)
        del loads, region_rows, weakest, face_region, read
        if not changed:
            settled = True
            stopped = f"no region's layup changed in sizing {k}, so solve {k} verifies them"
            break
        current = copy.deepcopy(current)
        for region in current["regions"]:
            if region["id"] in changed:
                region["plies"] = _plies(wanted, last_sizing[region["id"]].candidate.angles)
    assert last is not None
    # The verifying solve's holes refined until its answer settles, as a part's own solve's are (`part_hole_study.settle`, ADR-0182
    # amendment 8), the first mesh of the study being the verifying solve itself: not started where the study's most meshes, each taken
    # as long as the longest solve so far and a fifth more, would pass the time the design may take. The one mesh's check of the stress
    # at the holes stands then, and the answer says what it says.
    if last[1].model.holes and (budget_s is None or time.monotonic() - began + 1.2 * (MOST_MESHES - 1) * max(seconds) <= budget_s):
        final_setup, verify = last

        def solve_at(step, part, at_setup, size=None, workdir=None, solver=None, most=None, stage=None, round_a_hole=None, size_rule=None):
            if round_a_hole is None:
                return verify
            return solve(step, part, at_setup, size, workdir, solver, most, stage, round_a_hole=round_a_hole, size_rule=size_rule)

        last = (final_setup, settle(step_path, part_map, final_setup, model.element_size_mm, ccx=ccx, most_elements=most_elements,
                                    on_stage=lambda stage: tell(stage, None), solve_at=solve_at))
    return _answer(wanted, stated, setup, start_check, last, len(seconds), start_ratios, rounds_out, last_sizing, settled, stopped,
                   part_map, began, candidates)


def _read(solved: Solved):
    """Every ply face the answer reads its lowest ratios from: the Gauss points, and on our shell the places read at an edge
    (`Solved.edges`), as one set of rows with their elements and ratios."""
    faces = solved.points
    if solved.edges is None or not solved.edges.element.size:
        return faces
    return type(faces)(*(np.concatenate([getattr(faces, name), getattr(solved.edges, name)]) for name in faces.__dataclass_fields__))


def _seed(loads: np.ndarray, weakest: np.ndarray) -> np.ndarray:
    """The rows a stack is first tried at: the solve's `SEED_POINTS` weakest in the region, and each resultant's largest and least."""
    rows = set(np.argsort(weakest, kind="stable")[:SEED_POINTS].tolist())
    rows |= set(np.argmax(loads, axis=0).tolist()) | set(np.argmin(loads, axis=0).tolist())
    return np.array(sorted(rows), dtype=np.int64)


def _plies(design: Design, angles) -> list[dict]:
    """A stack as a setup's plies, listed from side A."""
    extra = {"dataset": design.dataset} if design.dataset is not None else {}
    return [{"material": design.material_id, **extra, "angle_degrees": float(a), "thickness_mm": design.ply_thickness_mm} for a in angles]


def _region_of(setup: dict, region_id: str) -> dict:
    return next(region for region in setup["regions"] if region["id"] == region_id)


def _round(value: float) -> float | None:
    return None if value is None else float(f"{float(value):.6g}") + 0.0


def _mm(point: np.ndarray) -> list[float]:
    return [round(float(v) / MM, 6) + 0.0 for v in point]


def _answer(wanted: Design, stated, start: dict, start_check: dict, last: tuple[dict, Solved], solves: int, start_ratios: dict[int, float],
            rounds_out: list[dict], last_sizing: dict[str, Sizing], settled: bool, stopped: str | None, part_map: dict, began: float,
            candidates: list[Candidate]) -> dict:
    final_setup, verify = last
    final_check = check_part_setup(part_map, final_setup)
    if final_check["state"] != "ready":  # it was solved, so the check passed it: a fault of ours if not
        raise RuntimeError("The designed setup is not ready by the setup's check")
    walls = {wall["id"]: wall for wall in verify.answer["walls"]}
    before = {region["id"]: region for region in start_check["regions"]}
    after = {region["id"]: region for region in final_check["regions"]}
    regions, short = [], []
    for index, region in enumerate(stated.regions):
        rated = [walls[w] for w in region.walls if walls[w]["lowest_strength_ratio"] is not None]
        lowest = min(rated, key=lambda wall: wall["lowest_strength_ratio"]) if rated else None
        is_designed = region.id in wanted.regions
        chosen = _region_of(final_setup, region.id)["plies"]
        meets = None if not is_designed else bool(lowest is not None and lowest["lowest_strength_ratio"] >= wanted.target)
        why = None
        if is_designed and not meets:
            why = _short(region.id, lowest, wanted, last_sizing.get(region.id), settled, rounds_out)
            short.append({"where": region.id, "says": why})
        start_plies = _region_of(start, region.id)["plies"]
        regions.append({
            "id": region.id, "name": _region_of(start, region.id).get("name"), "walls": list(region.walls), "designed": is_designed,
            "start": {"plies": start_plies, "count": len(start_plies), "thickness_mm": before[region.id]["thickness_mm"],
                      "mass_g": before[region.id]["mass_g"],
                      "lowest_strength_ratio": _round(start_ratios[index])},
            "chosen": {"angles_degrees": [float(p["angle_degrees"]) for p in chosen],
                       "stack": stack_words([float(p["angle_degrees"]) for p in chosen]) if is_designed else None,
                       "count": len(chosen), "thickness_mm": after[region.id]["thickness_mm"], "mass_g": after[region.id]["mass_g"]},
            "lowest_strength_ratio": None if lowest is None else lowest["lowest_strength_ratio"],
            "wall": None if lowest is None else lowest["id"], "ply": None if lowest is None else lowest["ply"],
            "angle_degrees": None if lowest is None else lowest["angle_degrees"], "mode": None if lowest is None else lowest["mode"],
            "at_mm": None if lowest is None else lowest["at_mm"], "meets_target": meets, "short": why,
            "not_known": None if lowest is None else lowest.get("not_known"),
        })
    state = "fell short" if short else "designed"
    mass_before, mass_after = start_check["mass_g"], final_check["mass_g"]
    named = _listed(list(wanted.regions))
    says = (f"Designed: {named} {'reaches' if len(wanted.regions) == 1 else 'each reach'} a strength ratio of {wanted.target:g} "
            f"({stated.criterion}) in the verifying solve" if not short else
            f"Fell short: {_listed([item['where'] for item in short])} {'does' if len(short) == 1 else 'do'} not reach a strength ratio of "
            f"{wanted.target:g} ({stated.criterion}) in the verifying solve")
    if mass_before is not None and mass_after is not None:
        says += f"; the walls weigh {mass_after:.4g} g, from {mass_before:.4g} g"
    holes = next((check for check in verify.answer["checks"] if check.get("name") == HOLE_CHECK and not check.get("passed")), None)
    unknown = list(holes.get("walls") or []) if holes else []
    if unknown:  # as a part's own solve says it (`part_job.headline`): its ratio there can read high
        says += f"; the stress at the holes of wall{'s' if len(unknown) > 1 else ''} {', '.join(unknown)} is not known from this mesh"
    for region in regions:  # a lowest beside a point where the model's stress has no finite value (ADR-0182 amendment 14, ADR-0173
        # amendment 1): sized and verified on the same reading, but the reading falls as the mesh is refined
        if region["designed"] and region["not_known"]:
            says += (f"; the lowest strength ratio of {region['id']}, on {region['wall']}, is not known from this model: it lies beside a "
                     f"{region['not_known']['is']}, where the stress has no finite value")
    return {
        "schema": SCHEMA,
        "state": state,
        "says": says,
        "target_strength_ratio": wanted.target,
        "criterion": stated.criterion,
        "material": {"material": wanted.material_id, "dataset": wanted.dataset, "named": wanted.material_words,
                     "ply_thickness_mm": wanted.ply_thickness_mm},
        "angles_degrees": list(wanted.angles),
        "angles_stated": wanted.angles_stated,
        "regions_stated": wanted.regions_stated,
        "most_plies": wanted.most_plies,
        "stacking": STACKING,
        "rules": {"min_share": LIMITS.min_share, "max_in_a_row": LIMITS.max_in_a_row},
        "stacks": len(candidates),
        "regions": regions,
        "short": short,
        "rounds": rounds_out,
        "solves": solves,
        "settled": settled,
        "stopped": stopped,
        "mass_g": {"before": mass_before, "after": mass_after,
                   "missing": start_check["mass_missing"] or final_check["mass_missing"]},
        "setup": final_setup,
        "setup_check": final_check["state"],
        "part_result": verify.answer,
        "seconds": round(time.monotonic() - began, 1),
    }


def _short(region_id: str, lowest: dict | None, wanted: Design, sizing: Sizing | None, settled: bool, rounds_out: list[dict]) -> str:
    """Why a designed region does not reach the target in the verifying solve, in a plain sentence."""
    read = "no ply of it is stressed" if lowest is None else (
        f"its lowest strength ratio in the verifying solve is {lowest['lowest_strength_ratio']:.4g}, at wall {lowest['id']}, ply "
        f"{lowest['ply']} ({lowest['mode']})")
    if sizing is not None and not sizing.met:
        return (f"{region_id}: no stack of at most {wanted.most_plies} plies of {wanted.material_words} at "
                f"{_angles_words(wanted.angles)} reaches {wanted.target:g} on the loads of the last sizing: the strongest, "
                f"{stack_words(sizing.candidate.angles)} ({sizing.candidate.count} plies), reaches {sizing.ratio:.4g}; {read}. Allow more "
                "plies, other angles or a stronger material")
    if not settled:
        return (f"{region_id}: {read}, below {wanted.target:g}; the layups had not settled when the design stopped, so the loads it "
                "was sized on were not yet the loads it carries")
    entry = next(item for item in rounds_out[-1]["regions"] if item["id"] == region_id)
    return (f"{region_id}: {read}, below {wanted.target:g}, where laminate theory on the same solve's resultants gives this stack "
            f"{entry['on_resultants']:.4g}: the solve's ply stresses differ from laminate theory's there")


# ------------------------------------------------------------------------------------------------------------------------- the job

# The most a design runs: `settle`, the study of the verifying solve's holes, only for a part with a hole (ADR-0182 amendment 8)
STAGES = ("check", "mesh", "solve 1", "size 1", "solve 2", "size 2", "solve 3", "size 3", "solve 4", SETTLE_STAGE)
REPORT = "part-design.json"
OUTPUT_KEY = "part_design"
# The most elements a design's solves take, for 8 plies, and fewer for its thickest stack (`part_solve.most_elements_for`): a hosted
# job's ceiling (`part_job.MOST_ELEMENTS`, ADR-0170), which holds CalculiX's memory within a solver's 8 GiB. A design runs several
# solves in the one job, so its time is held by `BUDGET_S` as well (ADR-0173, Why: the time of each round measured).
MOST_ELEMENTS = 30_000
# The seconds a design may take as a hosted job: the queue stops a job after 12 minutes (worker/solver-queue.ts, JOB_TIMEOUT_MS), and a
# third or later solve is not started that would end past this, leaving two minutes for what follows the last solve and for a slower
# machine. The last solve made then verifies the layups it solved.
BUDGET_S = 600.0


def read_request(path: Path) -> tuple[Path, dict, dict, object, object]:
    """The request's STEP file, part map, setup, design and element size (None when it names none), as a part's solve reads its own
    (`part_job.read_request`): refused, in a plain sentence, when the request is not JSON or lacks one of the four, or names its STEP
    file by anything but its name in the request's own folder, or that file is not there. The rest is the design's to judge."""
    import json

    try:
        request = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        raise PartDesignRefused("The request is not a JSON file") from None
    if not isinstance(request, dict) or not {"step", "part_map", "setup", "design"} <= set(request) or not isinstance(request["step"], str):
        raise PartDesignRefused("The request names the STEP file (step), its part map (part_map), the setup (setup) and what to design "
                                "(design)")
    if Path(request["step"]).name != request["step"] or request["step"] in ("", ".", ".."):
        raise PartDesignRefused("The request names its STEP file by the file's name alone, in the request's own folder")
    step = path.parent / request["step"]
    if not step.is_file():
        raise PartDesignRefused("The request's STEP file is not there")
    return step, request["part_map"], request["setup"], request["design"], request.get("element_size_mm")


def _write(path: Path, payload: dict) -> None:
    """A JSON file written whole: to a neighbour first, then moved into place, so a reader never sees half of it."""
    import json

    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".draft")
    draft.write_text(json.dumps(payload, indent=1), encoding="utf-8")
    draft.replace(path)


def main(argv: list[str] | None = None) -> int:
    """`python -m anisotropy_fea.part_design request.json --out DIR --result outcome.json --progress progress.json [--most N]
    [--budget S]`: a part's layup design as a job, as a part's solve runs (`part_job`, ADR-0170). The request is {step, part_map, setup,
    design, element_size_mm?}, the STEP file named by its name in the request's own folder. DIR/part-design.json is the answer; the
    progress is written after every stage (`STAGES`, the stage running and the solve's own step within it) and the outcome at the end:
    `done` with the file (a design that fell short is done, and says so), `refused` with the design's or the solve's own sentence, or
    `stopped` when this machine could not run it, in words that name no folder."""
    import argparse
    import traceback

    from .calculix import CalculixError
    from .wing_shape import ShapeError

    parser = argparse.ArgumentParser(prog="python -m anisotropy_fea.part_design",
                                     description="Design the layup of a part's regions for the loads on it, as a job (ADR-0173).")
    parser.add_argument("request", type=Path, help="request.json: {step, part_map, setup, design, element_size_mm?}, the STEP file beside it")
    parser.add_argument("--out", type=Path, required=True, help="folder for part-design.json")
    parser.add_argument("--result", type=Path, required=True, help="the outcome, written at the end")
    parser.add_argument("--progress", type=Path, required=True, help="the stage, rewritten after every step")
    parser.add_argument("--most", type=int, default=MOST_ELEMENTS,
                        help=f"the most elements a solve takes, fewer past 8 plies, at the thickest stack allowed (default {MOST_ELEMENTS:,})")
    parser.add_argument("--budget", type=float, default=BUDGET_S, help=f"the seconds the design may take (default {BUDGET_S:g})")
    args = parser.parse_args(argv)
    began = time.monotonic()
    done: list[str] = []
    timings: dict[str, float] = {}
    clock: dict = {"stage": None, "at": began, "step": None}

    def progress(stage: str | None, step: str | None = None) -> None:
        now = time.monotonic()
        if stage != clock["stage"]:
            if clock["stage"] is not None:
                done.append(clock["stage"])
                timings[f"{clock['stage'].replace(' ', '_')}_s"] = round(now - clock["at"], 1)
            clock.update(stage=stage, at=now)
        clock["step"] = step
        _write(args.progress, {"stage": stage, "step": step, "done": list(done), "stages": list(STAGES), "outputs": {}, "coupon": None,
                               "attempt": None, "timings": dict(timings)})

    def end(status: str, message: str, outputs: dict | None = None, summary: dict | None = None) -> int:
        progress(None)
        _write(args.result, {"status": status, "message": message, "result": message if status == "done" else None, "coupon": None,
                             "attempt": None, "outputs": outputs or {}, "documents": None, "seconds": round(time.monotonic() - began, 1),
                             "summary": summary})
        print(f"{status}: {message}", flush=True)
        return 0 if status == "done" else 2

    progress(None)
    try:
        step, part_map, setup, design, size = read_request(args.request)
        answer = design_part(step, part_map, setup, design, size, most_elements=args.most, on_stage=progress, budget_s=args.budget)
    except PartSolveRefused as error:  # the design's or the solve's own sentence: what the request, the setup or the part does not allow
        return end("refused", str(error))
    except CalculixError as error:
        print(f"CalculiX could not be run: {error}", flush=True)
        return end("stopped", "The part could not be designed here: CalculiX is not installed where this job ran")
    except ShapeError as error:
        print(f"Gmsh could not be run: {error}", flush=True)
        return end("stopped", "The part could not be meshed here: Gmsh is not installed where this job ran")
    except Exception as error:  # a fault of ours or the machine's: the cause goes to the console, the outcome names no folder
        traceback.print_exc()
        return end("stopped", f"The part could not be designed: the design stopped on a fault of its own ({type(error).__name__})")
    report = args.out / REPORT
    _write(report, answer)
    mesh = answer["part_result"]["mesh"]
    summary = {"state": answer["state"], "regions": len(answer["regions"]), "solves": answer["solves"], "settled": answer["settled"],
               "elements": mesh["elements"], "element_size_mm": mesh["element_size_mm"], "mass_before_g": answer["mass_g"]["before"],
               "mass_after_g": answer["mass_g"]["after"], "seconds": answer["seconds"]}
    return end("done", answer["says"], {OUTPUT_KEY: str(report.resolve())}, summary)


if __name__ == "__main__":
    raise SystemExit(main())
