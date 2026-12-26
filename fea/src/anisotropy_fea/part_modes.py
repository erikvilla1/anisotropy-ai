"""A part's natural frequencies (ADR-0202, slice F6a of the FEA agent): a setup's `"analysis": "frequencies"` finds the lowest
`modes` natural frequencies of the part with its supports held and no load on it, on our shell (`facet_modes`), whichever shell would
answer the part under loads. Theory: `fea/docs/theory.md`, Section 20.

The mesh, the laminates and the holds are our shell's for a static solve (`part_shell`): each region's plies, and each ply's density
from the library or the setup, give its section's mass per area and its first and second moments through the thickness
(`facet_modes.section_inertia`). The answer is the part-result with `analysis` "frequencies" and, for each mode, lowest first:

- `hz`, its natural frequency;
- `moves_most`: where its shape moves most, the wall, the place and whether that motion is across the wall or in its plane;
- `effective_mass_share`: the share of the part's mass the mode carries when its supports are shaken along x, y and z. Modes that
  carry most of the mass along a direction are the ones a shake that way excites; their shares added up say how much of the mass
  the modes found cover.

Its checks: the mass the modes move is the walls' areal mass times their area, and the mesh beside small features. Under the walls'
answer, each wall lists only its region: a mode has no stress of its own, its shape's size being arbitrary.

A part's buckling (ADR-0202 amendment 1): a setup's `"analysis": "buckling"` solves the loads on our shell, the answer a static
solve's, and on the membrane forces that solve leaves in the walls finds the lowest `modes` factors that the loads times each would
buckle the part at (`facet_modes.buckling_modes`). The answer adds `buckling`:

- `modes`, lowest first: each one's `factor` and where its shape moves most (`moves_most`, as a natural mode's);
- `lowest_factor`, the first one's factor, or null where the loads as stated do not buckle the part (a part only pulled);
- `searched_to_factor`, where it is null and the loads press nowhere enough: the factor up to which there is none (ADR-0202 amendment 6),
  known from the shell's stiffness with the loads on it, not from the modes a search happened to hold;
- `reversed_lowest_factor`: the lowest factor of the loads reversed, where the search found one: a load that may come either way
  buckles the part at the lower of the two.

Its own check, `buckling`, passes where the lowest factor is above 1: the part carries its loads without buckling, as far as a linear
buckling solve says, which is an upper bound for a real, slightly crooked part. At or below 1 the part buckles before its loads are
reached, and the static answer does not stand.

The second solver (ADR-0202 amendment 2): CalculiX's composite shells solve the same mesh, materials, plies and supports with a
`*FREQUENCY` step, or with a `*BUCKLE` step of the same loads (`part_solve.write_deck`), and `modes_twin_check` compares its
frequencies or its factors with ours, mode by mode in order, within `TWIN_MODES`. For buckling it is the factors' check; the static
answer they are read on has the static twin of its own. CalculiX's buckle step, as we measured it, finds the factors nearest 1, not
the lowest: its manual describes a shifted solve, K - sigma K_G, that starts again with a new shift when the factor found lies
outside 5 sigma to 50000 sigma, and on a panel pressed at 14 times its buckling load it returned 0.61 and 0.95 and missed 0.07 and
0.40. So it solves the loads times our lowest factor, and a tenth and a hundredth of that (`BELOW_SCALES`). The run at our lowest
factor's loads, whose factors lie near 1 where its search is best, gives the modes compared with ours, each as it found it however
close two lie (a shear web's two lowest lie 0.4 % apart); the runs at the smaller loads add only a factor below that run's lowest, each
such mode once: a mode below our lowest, which our solve missed, is found there and fails the check. Their factors above it are not
taken, since far from 1 its search does not settle them (a web's second mode came back 11.28 for 9.90 and 6.02 for 5.94). A support
that moves its edges is not compared in a buckle step.
"""

from __future__ import annotations

import time
from collections.abc import Callable

import numpy as np

import re
import shutil
from dataclasses import replace
import tempfile
from pathlib import Path

from . import __version__
from .calculix import CalculixError, run_calculix
from .facet_modes import buckling_modes, natural_modes, reach, section_inertia
from .mesh import KernelError
from .part_mesh_quality import mesh_quality
from .part_shell import (ELEMENT, NOT_INSTALLED, NOT_SOLVED, ONE_HELD_TWIN, OUT_OF_TIME, SOLVER, our_holds, our_shell, solve_model_kept, solve_refusal,
                         twin_not_run)
from .part_solve import (
    bonds_answer,
    held_nodes,
    one_held_own,
    MM,
    SCHEMA,
    SOLVER_THREADS,
    SOLVER_TIMEOUT_S,
    Applied,
    PartModel,
    PartSolveRefused,
    Points,
    Setup,
    Solved,
    _mm_point,
    _round,
    applied_forces,
    refined_mesh,
    small_features,
    support_named,
    write_deck,
)

ACROSS = 0.7  # a mode moves across its wall where its largest motion lies within 45 degrees of the wall's normal (cos 45 = 0.71)
MASS_AGREES = 1e-9  # the mass the modes move and the walls' areal mass times their area agree to this share
AXES = ("x", "y", "z")
TWIN_MODES = 0.03  # the second solver's frequencies or buckling factors agree with ours within 3 % mode by mode (0.1 % on the strip's
# bending modes at 5 mm, 1.3 % on its twist: the eight-node and the four-node shell differ most where a wall twists)
BELOW_SCALES = (1.0, 0.1, 0.01)  # the buckle twin's loads: ours times our lowest factor, a tenth and a hundredth of that
SAME_MODE = 0.005  # two of the twin's factors within 0.5 % are one mode found twice
NONE_SHARE = 1e-6  # a mode's share of the mass below this is roundoff: a mode that moves only across a flat wall moves none of it in plane


def solve_modes(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float) -> Solved:
    """The part's lowest natural modes on our shell (see the module): the stages `solve` and `read` of `part_solve.solve`."""
    ours = our_shell(model, stated)
    for region in stated.regions:
        if any(ply.density_kg_m3 is None for ply in region.plies):  # the setup's check refuses it first; a direct call is refused here
            raise PartSolveRefused(f"Region {region.id}'s mass is not known: a ply's material states no density")
    inertias = tuple(section_inertia(stack, [ply.density_kg_m3 for ply in reversed(region.plies)], region.offset_m)
                     for stack, region in zip(ours.plies, stated.regions, strict=True))
    _, held, axes = our_holds(model, stated, ours)
    stage("solve")
    solving = time.perf_counter()
    try:
        modes = natural_modes(ours.shell, inertias, list(held), stated.modes, ties=model.ties, glued=model.glued, axes=axes)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    seconds = time.perf_counter() - solving
    stage("read")
    mesh, shell = model.mesh, ours.shell
    out = [{"mode": k + 1, "hz": _round(float(modes.hz[k])), "moves_most": moves_most(model, shell, ours.corners, modes.shapes[k]),
            "effective_mass_share": {axis: _share(modes.effective_mass_kg[k, a], modes.mass_kg[a]) for a, axis in enumerate(AXES)}}
           for k in range(len(modes.hz))]
    covered = {axis: _share(modes.effective_mass_kg[:, a].sum(), modes.mass_kg[a]) for a, axis in enumerate(AXES)}
    areal = np.array([region.areal_mass_kg_m2 for region in stated.regions])[shell.section_of]
    corners = shell.nodes[shell.elements]
    areas = 0.5 * np.linalg.norm(np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]), axis=1)
    walls_mass = float((areal * areas).sum())
    moved = float(modes.mass_kg[2])
    walls_out = [{"id": wall["id"], "name": wall.get("name"), "region": stated.regions[int(model.region_of[
        np.flatnonzero(model.wall_of == wall["id"])[0]])].id, "lowest_strength_ratio": None, "at_mm": None} for wall in part_map["walls"]]
    checks = [{"name": "mass", "passed": bool(abs(moved - walls_mass) <= MASS_AGREES * walls_mass),
               "says": f"the modes move {moved * 1e3:.4g} g, the walls' mass per area times their area ({walls_mass * 1e3:.4g} g)"},
              small_features(model, part_map, walls_out)]
    answer = {
        "schema": SCHEMA,
        "state": "solved",
        "analysis": "frequencies",
        "mesh": {"elements": int(shell.element_count), "nodes": int(ours.corners), "element_size_mm": model.element_size_mm,
                 "element": ELEMENT, "element_size_from": "the request" if model.size_rule is None else model.size_rule,
                 **refined_mesh(model), "quality": mesh_quality(mesh.nodes / MM, mesh.elements, model.wall_of, {})},
        "mass_g": _round(moved * 1e3),
        "modes": out,
        "effective_mass_covered": covered,
        "walls": walls_out,
        **bonds_answer(model),
        "supports": [{"id": support.id, "holds": support.holds, **support_named(support)} for support in stated.supports],
        "loads": [],
        "probes": [],
        "checks": checks,
        "solver": {"name": SOLVER, "version": __version__, "seconds": round(seconds, 3)},
        "seconds": round(time.perf_counter() - began, 3),
    }
    first = np.zeros(mesh.nodes.shape)  # the first mode's shape, its largest translation 1 mm, at the corners and the edges' middles
    first[: ours.corners] = modes.shapes[0][:, :3] * MM
    for k in range(4):
        first[mesh.elements[:, 4 + k]] = (first[mesh.elements[:, k]] + first[mesh.elements[:, (k + 1) % 4]]) / 2
    empty = np.zeros(0)
    points = Points(element=empty.astype(int), ply=empty.astype(int), place=np.zeros((0, 3)), height=empty, stress_12=np.zeros((0, 3)),
                    ratio=empty, point=empty.astype(int))
    return Solved(model, stated, Applied(np.zeros(mesh.nodes.shape), {}), first, points, answer, mode_shape=modes.shapes[0][:, :3])


def solve_buckling(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float,
                   drilling: float | None = None) -> Solved:
    """The part's answer to its loads on our shell and the lowest factors on them that buckle it (see the module): the stages `solve`
    and `read` of `part_solve.solve`. `drilling`, the drilling penalty's share (`facet_shell.DRILLING` when None), is what the study of
    the lowest factor's check of the part's corners changes (`part_settle`, ADR-0202 amendment 4)."""
    solved, solution, held, axes = solve_model_kept(model, stated, part_map, stage, began, drilling)
    solving = time.perf_counter()
    try:
        found = buckling_modes(solution, list(held), stated.modes, ties=model.ties, glued=model.glued, axes=axes)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    shell = solution.shell
    corners = shell.node_count
    modes = [{"mode": k + 1, "factor": _round(float(found.factors[k])), "moves_most": moves_most(model, shell, corners, found.shapes[k])}
             for k in range(len(found.factors))]
    lowest = modes[0]["factor"] if modes else None
    reversed_lowest = None if found.reversed_lowest is None else _round(float(found.reversed_lowest))
    answer = solved.answer
    answer["analysis"] = "buckling"
    answer["buckling"] = {"lowest_factor": lowest, "modes": modes, "reversed_lowest_factor": reversed_lowest}
    # none found is none only up to the factor whose waves this mesh can hold (`facet_modes.reach`, amendment 7)
    held_to = reach(solution)
    searched_to = None if found.searched_to is None else _round(min(float(found.searched_to), held_to))
    if searched_to is not None:
        answer["buckling"]["searched_to_factor"] = searched_to
    answer["checks"].append(buckling_check(lowest, modes[0]["moves_most"] if modes else None, reversed_lowest, searched_to))
    answer["solver"]["seconds"] = round(answer["solver"]["seconds"] + time.perf_counter() - solving, 3)
    answer["seconds"] = round(time.perf_counter() - began, 3)
    if not modes:
        return solved
    # mode 1's shape for the result field (ADR-0223), and as our shell's solution for the study of the lowest factor (amendment 4)
    return replace(solved, mode_shape=found.shapes[0][:, :3], mode_facet=replace(solution, displacement=found.shapes[0]))


def buckling_check(lowest: float | None, moves: dict | None, reversed_lowest: float | None, searched_to: float | None = None) -> dict:
    """The result's own check of its buckling: passed where the loads times its lowest factor are more than the loads (see the module)."""
    turned = ("" if reversed_lowest is None else
              f"; the loads reversed would buckle it at {_said(reversed_lowest)} times, so a load that may come either way buckles it at "
              f"the lower of the two")
    if lowest is None:
        if searched_to is not None and searched_to < 1:
            return {"name": "buckling", "passed": False, "factor": None,
                    "says": f"this mesh is too coarse to show whether the loads as stated buckle the part: solve it again with smaller elements{turned}"}
        far = "" if searched_to is None else f" up to {_said(searched_to)} times them"
        return {"name": "buckling", "passed": True, "factor": None,
                "says": f"the loads as stated buckle the part at no factor{far}: they pull more than they press{turned}"}
    where = f"(mode 1, on {moves['wall']}, {moves['how']})"
    if lowest > 1:
        says = (f"the loads times {_said(lowest)} buckle the part {where}: it carries them without buckling, as far as a linear buckling "
                f"solve says, an upper bound for a real part that is not perfectly straight{turned}")
    else:
        says = (f"the loads times {_said(lowest)} buckle the part {where}: it buckles before its loads are reached, so the stresses and "
                f"displacements answered for the full loads do not stand{turned}")
    return {"name": "buckling", "passed": bool(lowest > 1), "factor": lowest, "says": says}


def _said(factor: float) -> str:
    """A factor in words, four significant figures."""
    return f"{factor:.4g}"


def moves_most(model: PartModel, shell, corners: int, shape: np.ndarray) -> dict:
    """Where a mode's shape (n, 6) moves most: its wall, the place and whether that motion is across the wall or in its plane."""
    element_of_node = np.full(corners, -1)
    element_of_node[shell.elements.ravel()[::-1]] = np.repeat(np.arange(shell.element_count), 4)[::-1]
    translation = shape[:, :3]
    size = np.linalg.norm(translation, axis=1)
    node = int(np.argmax(size))
    element = int(element_of_node[node])
    across = abs(float(_normals(shell)[element] @ translation[node])) / max(float(size[node]), 1e-300) >= ACROSS
    return {"wall": str(model.wall_of[element]), "at_mm": _mm_point(shell.nodes[node]), "how": "across the wall" if across else "in the wall's plane"}


def _share(part: float, whole: float) -> float:
    """A share of the mass, roundoff below `NONE_SHARE` said as none."""
    share = float(part) / float(whole)
    return 0.0 if share < NONE_SHARE else _round(share)


def _normals(shell) -> np.ndarray:
    """Each element's unit normal, along the cross product of its diagonals."""
    corners = shell.nodes[shell.elements]
    normal = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
    return normal / np.linalg.norm(normal, axis=1)[:, None]


# ------------------------------------------------------------------------------------------------------------------- the second solver

FLOAT = r"[-+]?\d*\.?\d+(?:[EeDd][-+]?\d+)?"


def _distinct(values: list[float]) -> list[float]:
    """Sorted factors, one of each: the runs at the smaller load scales find a missed mode more than once, a hair apart."""
    out: list[float] = []
    for value in values:
        if not out or value > out[-1] * (1 + SAME_MODE):
            out.append(value)
    return out


def twin_factors(runs: list[list[float]]) -> list[float]:
    """The twin's buckling factors from its runs at `BELOW_SCALES`, each scaled back (see the module): the first run's, at our lowest
    factor's loads, each mode as it found it, and from the others only a factor below the first run's lowest, each such mode once."""
    first = sorted(runs[0]) if runs else []
    below = [value for run in runs[1:] for value in run if not first or value < first[0] * (1 - SAME_MODE)]
    return _distinct(sorted(below)) + first


def read_frequencies(dat: str) -> list[float]:
    """The natural frequencies (Hz, CYCLES/TIME) CalculiX prints under its eigenvalue output, lowest first."""
    start = dat.find("E I G E N V A L U E   O U T P U T")
    if start < 0:
        return []
    end = dat.find("P A R T I C I P A T I O N", start)
    rows = re.findall(rf"^\s*\d+\s+({FLOAT})\s+({FLOAT})\s+({FLOAT})\s+({FLOAT})\s*$", dat[start: end if end > 0 else None], re.M)
    return [float(row[2].replace("D", "E")) for row in rows]


def read_buckling_factors(dat: str) -> list[float]:
    """The buckling factors CalculiX prints under its buckling factor output, as it orders them."""
    start = dat.find("B U C K L I N G   F A C T O R   O U T P U T")
    if start < 0:
        return []
    return [float(f.replace("D", "E")) for f in re.findall(rf"^\s*\d+\s+({FLOAT})\s*$", dat[start:], re.M)]


BUCKLING_TWIN = "buckling twin"  # the check of a buckling answer's factors; its static answer's check is the twin


def modes_twin_check(ours: Solved, ccx: str | None = None) -> dict:
    """The twin of a part's natural frequencies (the check `twin`) or buckling factors (`BUCKLING_TWIN`), see the module: CalculiX on
    the answer's own mesh, compared mode by mode. Said with why, never as a pass, when CalculiX cannot run it here."""
    setup = ours.setup
    checked = _modes_twin(ours, ccx)
    return checked if setup.analysis == "frequencies" else {**checked, "name": BUCKLING_TWIN}


def _modes_twin(ours: Solved, ccx: str | None) -> dict:
    setup, answer = ours.setup, ours.answer
    frequencies = setup.analysis == "frequencies"
    if not frequencies and any(support.moves_m is not None for support in setup.supports):
        return twin_not_run("a support that moves its edges is not compared in a buckling step")
    if one_held_own(held_nodes(ours.model, setup)[1]):  # ADR-0169 amendment 18
        return twin_not_run(ONE_HELD_TWIN)
    # CalculiX's buckle step, as measured, finds the factors nearest 1, not the lowest (`BELOW_SCALES`): it solves the loads times our
    # lowest factor, and a tenth and a hundredth of that, so that a mode below ours is found whether or not ours is right.
    lowest = None if frequencies else answer["buckling"]["lowest_factor"]
    base = 1.0 if lowest is None else float(lowest)
    written = None if frequencies else applied_forces(ours.model, setup)  # the deck's own loads on all eight nodes
    found: list[float] = []
    runs: list[list[float]] = []  # each buckle run's factors, scaled back
    for scale in ((1.0,) if frequencies else tuple(base * share for share in BELOW_SCALES)):
        if frequencies:
            applied = Applied(np.zeros(ours.model.mesh.nodes.shape), {})
        else:
            applied = replace(written, nodal=written.nodal * scale, couples=None if written.couples is None else written.couples * scale)
        deck = write_deck(ours.model, setup, applied, plane=False, step="frequency" if frequencies else "buckle")
        folder = Path(tempfile.mkdtemp(prefix="part-modes-"))
        try:
            (folder / "part.inp").write_text(deck, encoding="utf-8")
            try:
                run = run_calculix(folder / "part.inp", ccx=ccx, workdir=folder, timeout_s=SOLVER_TIMEOUT_S, threads=SOLVER_THREADS)
            except CalculixError as exc:
                said = str(exc)
                if "not found" in said:
                    return twin_not_run(NOT_INSTALLED)
                if "did not finish" in said:
                    return twin_not_run(OUT_OF_TIME)
                return twin_not_run(NOT_SOLVED)
            dat = run.dat_text
        finally:
            shutil.rmtree(folder, ignore_errors=True)
        if frequencies:
            found += read_frequencies(dat)
        else:
            runs.append([f * scale for f in read_buckling_factors(dat) if f > 0])
    if frequencies:
        mine = [float(mode["hz"]) for mode in answer["modes"]]
        theirs = found
        what, unit = "natural frequencies", " Hz"
    else:
        mine = [float(mode["factor"]) for mode in answer["buckling"]["modes"]]
        theirs = twin_factors(runs)
        what, unit = "buckling factors", ""
    compared = min(len(mine), len(theirs))
    if compared == 0:
        if not mine and not theirs:
            return {"name": "twin", "passed": True, "run": True, "difference": 0.0, "compared": 0, "theirs": [],
                    "says": f"a second solver, on the same mesh, finds no {what} of the loads as stated either"}
        return twin_not_run(f"it found no {what} to compare")
    gaps = [abs(theirs[k] - mine[k]) / max(abs(mine[k]), 1e-300) for k in range(compared)]
    worst = int(np.argmax(gaps))
    passed = bool(gaps[worst] <= TWIN_MODES)
    said = ", ".join(f"{value:.4g}" for value in theirs[:compared])
    says = (f"a second solver, on the same mesh, finds the {what} {said}{unit}: mode {worst + 1} differs most, by "
            f"{100 * gaps[worst]:.2g} % ({'within' if passed else 'past'} {100 * TWIN_MODES:g} %)")
    return {"name": "twin", "passed": passed, "run": True, "difference": _round(gaps[worst]), "compared": compared,
            "theirs": [_round(value) for value in theirs[:compared]], "says": says}
