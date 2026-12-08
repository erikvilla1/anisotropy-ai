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
"""

from __future__ import annotations

import time
from collections.abc import Callable

import numpy as np

from . import __version__
from .facet_modes import natural_modes, section_inertia
from .mesh import KernelError
from .part_mesh_quality import mesh_quality
from .part_shell import ELEMENT, SOLVER, our_holds, our_shell, solve_refusal
from .part_solve import (
    MM,
    SCHEMA,
    Applied,
    PartModel,
    PartSolveRefused,
    Points,
    Setup,
    Solved,
    _mm_point,
    _round,
    refined_mesh,
    small_features,
    support_named,
)

ACROSS = 0.7  # a mode moves across its wall where its largest motion lies within 45 degrees of the wall's normal (cos 45 = 0.71)
MASS_AGREES = 1e-9  # the mass the modes move and the walls' areal mass times their area agree to this share
AXES = ("x", "y", "z")
NONE_SHARE = 1e-6  # a mode's share of the mass below this is roundoff: a mode that moves only across a flat wall moves none of it in plane


def solve_modes(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float) -> Solved:
    """The part's lowest natural modes on our shell (see the module): the stages `solve` and `read` of `part_solve.solve`."""
    ours = our_shell(model, stated)
    for region in stated.regions:
        if any(ply.density_kg_m3 is None for ply in region.plies):  # the setup's check refuses it first; a direct call is refused here
            raise PartSolveRefused(f"Region {region.id}'s mass is not known: a ply's material states no density")
    inertias = tuple(section_inertia(stack, [ply.density_kg_m3 for ply in reversed(region.plies)])
                     for stack, region in zip(ours.plies, stated.regions, strict=True))
    _, held = our_holds(model, stated, ours)
    stage("solve")
    solving = time.perf_counter()
    try:
        modes = natural_modes(ours.shell, inertias, list(held), stated.modes)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    seconds = time.perf_counter() - solving
    stage("read")
    mesh, shell = model.mesh, ours.shell
    element_of_node = np.full(ours.corners, -1)
    element_of_node[shell.elements.ravel()[::-1]] = np.repeat(np.arange(shell.element_count), 4)[::-1]
    normals = _normals(shell)
    out = []
    for k in range(len(modes.hz)):
        translation = modes.shapes[k][:, :3]
        size = np.linalg.norm(translation, axis=1)
        node = int(np.argmax(size))
        element = int(element_of_node[node])
        across = abs(float(normals[element] @ translation[node])) / max(float(size[node]), 1e-300) >= ACROSS
        out.append({"mode": k + 1, "hz": _round(float(modes.hz[k])),
                    "moves_most": {"wall": str(model.wall_of[element]), "at_mm": _mm_point(shell.nodes[node]),
                                   "how": "across the wall" if across else "in the wall's plane"},
                    "effective_mass_share": {axis: _share(modes.effective_mass_kg[k, a], modes.mass_kg[a]) for a, axis in enumerate(AXES)}})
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
    return Solved(model, stated, Applied(np.zeros(mesh.nodes.shape), {}), first, points, answer)


def _share(part: float, whole: float) -> float:
    """A share of the mass, roundoff below `NONE_SHARE` said as none."""
    share = float(part) / float(whole)
    return 0.0 if share < NONE_SHARE else _round(share)


def _normals(shell) -> np.ndarray:
    """Each element's unit normal, along the cross product of its diagonals."""
    corners = shell.nodes[shell.elements]
    normal = np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1])
    return normal / np.linalg.norm(normal, axis=1)[:, None]
