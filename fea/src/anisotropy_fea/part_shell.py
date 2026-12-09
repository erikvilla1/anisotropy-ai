"""A part's walls solved on our own shell (ADR-0182, slices 3 to 5): the mesh the part flow makes (`part_solve.build_model`), solved by our
shell on walls in space (`facet_shell`) instead of CalculiX's composite S8R shell, and answered in the same part-result
(`anisotropy.part-result.v1`). Theory: `fea/docs/theory.md`, Section 20.

Since the switch (amendment 4, `part_solve.SHELL`) the part flow answers from this shell (`solve_model`, through `part_solve.solve`),
and since amendment 8 a part with a hole too, its rings round a hole refined until the answer settles (`part_hole_study`); CalculiX's
shell is the twin that checks our answer on the same mesh (`second_solver_check`, run by `part_job`). It reads the part as the part
flow reads it and solves the same mesh:

- The model. `build_model` meshes the part in four-node quadrilaterals and promotes them to S8R by adding a node at the middle of every
  edge (`wing_model.quadratic`), which keeps the corner nodes first. Our shell takes the corners alone: the same elements, each listed
  counterclockwise about its normal out of its wall's side A, as `build_model` orders them, so our laminate's z points out of side A as
  the engine's does (`part_setup.engine_plies`). A region's laminate is its plies as the engine takes them, side B first, with A, B
  and D from the engine and H from the plies' equilibrium (`mesh.shear_stiffness_of_plies`) with the out-of-plane rule the part flow
  writes for CalculiX: G13 = G12, G23 = E2 / 3 (ADR-0090), or each as the setup's own material states it (`part_solve.out_of_plane`,
  ADR-0168 amendment 3). Each element's x axis is its region's 0 degree direction projected onto its
  own plane, so a fibre lies where the contract's rule puts it at every element, not at its orientation group's mean normal.
- Loads, as nodal forces on the corners: an edge force over its edges' whole length, half of each element edge's share to each end;
  a point force on the element that holds its point (`part_solve.place_on_wall`), each corner taking its bilinear shape function
  there; a pressure as the consistent forces over each element's plane (`facet_shell.facet_pressure_loads`), pushing toward side B
  when it pushes on side A; a sine (ADR-0169 amendment 9) at its mean over each element (`element_means`). Each load states the total
  it put on. The S8R element's edges are straight and its middle nodes halfway,
  so it maps a place (xi, eta) to the point the bilinear element does: a point force's moment is the force's at its point.
- Supports hold a node's six freedoms when clamped, its three translations when pinned, the freedoms a support names when held in
  chosen freedoms or on a symmetry plane (ADR-0193), and when simply supported the two displacements and the turning
  `part_solve.node_hold` gives (ADR-0169 amendment 8), in the global axes only: a hold along other axes is refused. Every support's force
  and moment come out of the solve, K u - f at its held freedoms, moments included: there is no expanded brick to integrate and no
  printed reaction to compare with, and the reactions balance the loads to roundoff.
- Every ply's faces at each element's four Gauss points (`facet_shell.facet_ply_faces`), stressed by the engine's laminate theory of
  the point's strain and curvature, the curvature recovered across the elements of one wall and one laminate
  (`facet_shell.recovered_curvature`, amendment 5) so a moment that changes along a wall is read at the point, and their strength ratios (`facet_shell.facet_strength_ratios`), given in the part flow's form
  (`part_solve.Points`): plies counted from side A, the faces of a ply bottom (side B's) then top. The middle nodes' displacements are
  their edges' means, as the bilinear element moves, so everything that reads a solve of the part flow reads this one.
- The stress at the free edges read at the edge itself (`edge_faces`, amendment 3): the Gauss points lie a fifth of an element inside,
  where an edge's peak reads low. A hole's edge is read from the sides along it (`hole_edge_faces`, amendment 8): the one force and
  one moment along a free edge, from each side's own stretch and bending. A wall's lowest ratio is the lower of the readings, and the
  answer says when it lies at a free edge and names the hole. One mesh's check of the stress at holes is `part_solve.hole_peaks` with
  the peak our shell is measured for (`PEAK_MEASURED`).
- The twin check (`twin_check`, amendment 3): our shell beside CalculiX on one mesh, displacements and ply stresses away from the
  features where the two differ by design, in words that name no tool; a twin CalculiX cannot solve here is said with why
  (`twin_not_run`, amendment 4).

The answer is the part flow's, with `solver.name` "our shell" and the mesh's element "MITC4"; its checks are the balance of forces and
of moments, to `BALANCE` of the forces and moments added up, and the mesh beside small features (`part_solve.small_features`).
A solve's element ceiling is CalculiX's (`part_solve.most_elements_for`), so the mesh does not change with the switch and the twin
can solve it: ours takes less memory, and none more for more plies (`part_solve.SHELL`, theory Section 20.8).
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import scaled_strength_ratios
from anisotropy_engine.laminate import Ply as EnginePly
from anisotropy_engine.laminate import abd_matrices, ply_interfaces
from anisotropy_engine.response import ply_surface_arrays

from . import __version__
from .calculix import CalculixError
from .facet_shell import (
    DOFS,
    FacetShell,
    FacetSolution,
    Laminate,
    PlyFaces,
    facet_ply_faces,
    facet_pressure_loads,
    facet_strength_ratios,
    recovered_curvature,
    solve_facet,
    tie_softening,
)
from .fields import THICK_FROM
from .part_mesh_quality import mesh_quality
from .mesh import KernelError, ply_shear_moduli, shear_stiffness_of_plies
from .part_solve import (
    MESH_CHECK,
    MM,
    SCHEMA,
    Applied,
    PartModel,
    PartSolveRefused,
    Placed,
    Points,
    Setup,
    Solved,
    _and,
    _mm_point,
    _placed,
    _round,
    _same_mesh,
    _where,
    build_model,
    held_nodes,
    probe_reading,
    hole_peaks,
    out_of_plane,
    read_setup,
    refined_mesh,
    setup_ready,
    sine_shape,
    small_features,
    solve,
    support_named,
    surface_walls,
)

CORNERS = ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))  # an element's corners in its nodes' order, as natural points
SOLVER = "our shell"
ELEMENT = "MITC4"
TWIN_MOVED = 0.01  # the twin check: our displacements within 1 % of CalculiX's largest on the same mesh (0.34 % on the example wing at 30 mm)
TWIN_STRESS = 0.05  # and the 95th percentile of the ply stresses' difference, away from features, within 5 % of its largest (1.6 % there)
TWIN_REACH = 2  # the elements left out of the stress comparison: within this many of a support, a force, a joint between walls or a free edge
# A wall thick for a shell (its shear through the thickness storing `fields.THICK_FROM` of its bending energy or more, ADR-0053 amendment 5)
# is not compared (amendment 7): CalculiX's composite shell is one twenty-node brick through the laminate, stiffer in that shear than the
# first-order theory our shell keeps, and a clamped [0/90/0/90]s IM7/8552 plate 40, 20 and 10 thicknesses across (shares 0.12, 0.47 and
# 1.79) read its largest deflection 1.3 %, 5.2 % and 13.8 % below ours, where 100 across (0.020) read it 0.08 % above (2026-12-07)
THICK_WALLS = ("{walls} {verb} thick for a shell: the shear through {their} thickness stores {share} of {their} bending energy, where the "
               "second solver's shell is stiffer through the thickness than the shell theory this answer uses, so the two differ there "
               "by design")
# where the twin check does not compare the two shells, and why, in the words of the edge plies' warning (ADR-0169 amendment 7)
NOT_COMPARED = ("this answer and the second solver's are not compared within two elements of a support, a force, a joint between walls or "
                "a free edge: at the first three "
                "both solvers' stresses change with the mesh, and beside a free edge the second solver's shell model lets plies at an angle "
                "move against each other through the thickness, so its ply stress there can differ from laminate theory by a tenth or more")
CURVED_CHECK = "curved walls"
CURVED_MARK = 0.01  # the curved walls' check: the displacement read at most 1 % larger than with a firm tie inside walls whose normal
# turns (`facet_shell.tie_softening`, theory Section 19.3, ADR-0182 amendment 12). The estimate tracked every case measured against
# quadratic bricks: a thick twisted strip 3.17 % (3.18 % measured), a quarter-circle strip 0.95 % (about 1.0 %), laminated
# cylindrical panels 0.45 %, 1.65 % and 6.8 % (0.44 %, 1.68 % and 8.1 %), and nothing where a wall bends only along its curve
CURVED_NAMES = 0.2  # the walls the check names: those that let go a fifth or more of what the part lets go
PEAK_MEASURED = 3.4538  # the sharpest peak beside a hole (`part_solve.laminate_peak`, the largest over every direction of pull) that our
# shell, its hole's edge read from the sides along it (`hole_edge_faces`), is measured to read within 1 % of a refined mesh at
# `part_solve.ROUND_A_HOLE` elements round the hole: on the open-hole plate of our own, each laminate pulled in its plane where it
# peaks most and bent by a pressure (ADR-0182 amendment 8), [0/45/-45/90/0]s, 3.4538, read 0.96 % and 0.78 % high, and every laminate
# below it 0.97 % high at most. [0/45/0/-45]s pulled where it peaks most, 3.6354, read 1.07 % high bent, and [0/90]2s, 5.458, 6.7 %
# high pulled. One mesh past it is not known; the study refines it (`part_hole_study`), as a job always does
BALANCE = 1e-7  # our solve keeps every digit: the reactions balance the loads to this share of the forces (and moments) added up, up to
# the round-off of a stiffness whose elements are long and thin beside the laminate's thickness. Measured on the meshes the study of the
# displacement makes (ADR-0182 amendment 10): 1.6e-9 on a 200 by 20 mm strip of 8 plies laid in 48 rows 0.42 mm wide, a third of its
# thickness, and 1.3e-11 at most on a closed box and a plate at up to 52,000 elements; 1e-9 before, set on the answer's own meshes. A
# fault of the solve's, a load or support lost, misses by a share of the whole


@dataclass(frozen=True)
class OurShell:
    """The part's mesh as our shell takes it: the corners of `build_model`'s elements, each region's laminate, and each region's plies as
    the engine takes them (side B first)."""

    shell: FacetShell
    plies: tuple[list[EnginePly], ...]
    corners: int  # the part mesh's first `corners` nodes are the corners; the rest are its middle nodes


@dataclass(frozen=True)
class OurLoads:
    forces: np.ndarray  # (corners, 6) N and N m: every load but the pressures, as nodal forces
    pressure: np.ndarray  # (elements,) Pa, positive pushing on side A (toward side B)
    nodal: np.ndarray  # (corners, 3) N: every load as nodal forces, the pressures' consistent ones included
    by_load: dict[str, np.ndarray]  # load id -> the force it put on, N
    points: dict[str, Placed]  # a point force's id -> where it went on


def our_shell(model: PartModel, setup: Setup, drilling: float | None = None) -> OurShell:
    """The corners of the part's mesh, its elements as `build_model` orders them, one laminate per region and each element's 0 degree
    direction (see the module)."""
    mesh = model.mesh
    corners = int(mesh.elements[:, :4].max()) + 1
    if np.isin(mesh.elements[:, 4:], np.arange(corners)).any():
        raise PartSolveRefused("The part's mesh does not list its corner nodes first, so our shell cannot take it")
    plies = tuple([EnginePly(material=p.lamina, angle_deg=p.angle_deg, thickness_m=p.thickness_m) for p in reversed(region.plies)]
                  for region in setup.regions)
    moduli = tuple([out_of_plane(p) for p in reversed(region.plies)] for region in setup.regions)
    sections = tuple(section_of(stack, stated) for stack, stated in zip(plies, moduli, strict=True))
    zero = np.array([region.zero for region in setup.regions])[model.region_of]
    shell = FacetShell(nodes=mesh.nodes[:corners], elements=np.ascontiguousarray(mesh.elements[:, :4]), section_of=model.region_of,
                       sections=sections, reference=zero, drilling=drilling)
    return OurShell(shell=shell, plies=plies, corners=corners)


def section_of(plies: list[EnginePly], moduli: list[tuple[float, float]] | None = None) -> Laminate:
    """A region's laminate: A, B and D from the engine, H from the plies' equilibrium with each ply's G13 and G23 (`moduli`, as
    `part_solve.out_of_plane` gives them: the setup's own material's when it states them, ADR-0168 amendment 3), and without them
    G13 = G12 and G23 = E2 / 3, the rule the part flow writes for CalculiX (ADR-0090)."""
    A, B, D = abd_matrices(plies)
    moduli = moduli or [(ply.material.G12, ply.material.E2 / 3.0) for ply in plies]
    stiffness = [ply_shear_moduli(stated, ply.angle_deg) for ply, stated in zip(plies, moduli, strict=True)]
    return Laminate(A=A, B=B, D=D, H=shear_stiffness_of_plies(plies, stiffness))


def our_loads(model: PartModel, setup: Setup, ours: OurShell) -> OurLoads:
    """Each load as nodal forces on the corners (see the module)."""
    shell = ours.shell
    forces = np.zeros((ours.corners, DOFS))
    pressure = np.zeros(shell.element_count)
    nodal = np.zeros((ours.corners, 3))
    by_load: dict[str, np.ndarray] = {}
    points: dict[str, Placed] = {}
    for load in setup.loads:
        put = np.zeros((ours.corners, 3))
        if load.kind == "point force":
            placed = _placed(model, setup, load.on[0], load.at_m, f"Load {load.id}'s point")
            np.add.at(put, shell.elements[placed.element], bilinear(placed.xi, placed.eta)[:, None] * load.force_N[None, :])
            points[load.id] = placed
        elif load.kind == "edge force":
            segments = np.vstack([model.edge_lines[pair] for pair in load.on])[:, [0, 2]]
            if (segments >= ours.corners).any():
                raise PartSolveRefused("The part's mesh does not end its edges' segments at corner nodes, so our shell cannot load them")
            lengths = np.linalg.norm(shell.nodes[segments[:, 1]] - shell.nodes[segments[:, 0]], axis=1)
            share = load.force_N[None, :] * (lengths / lengths.sum())[:, None]
            for column in (0, 1):
                np.add.at(put, segments[:, column], share / 2)
        else:
            on = np.isin(model.wall_of, list(load.on))
            signed = np.zeros(shell.element_count)
            signed[on] = load.pressure_Pa if load.pushes_on == "side_a" else -load.pressure_Pa  # positive pushes against the normal
            if load.axes is not None:  # a sine (ADR-0169 amendment 9): each element carries the sine's mean over it
                chosen = np.flatnonzero(on)
                shape = sine_shape(model.mesh.nodes[np.unique(model.mesh.elements[on])], load.axes)
                signed[chosen] *= element_means(model.mesh.nodes[shell.elements[chosen]], shape)
            pressure += signed
            put = facet_pressure_loads(shell, signed)[:, :3]
        if load.kind != "pressure":
            forces[:, :3] += put
        nodal += put
        by_load[load.id] = put.sum(axis=0)
    return OurLoads(forces=forces, pressure=pressure, nodal=nodal, by_load=by_load, points=points)


def element_means(corners: np.ndarray, shape: Callable[[np.ndarray], np.ndarray]) -> np.ndarray:
    """The mean of `shape` over each four-node element, `corners` (ne, 4, 3) in m: its value at the bilinear map's 2 x 2 Gauss points,
    each weighted by the map's area there."""
    g = 1 / math.sqrt(3)
    total = np.zeros(corners.shape[0])
    area = np.zeros(corners.shape[0])
    for xi in (-g, g):
        for eta in (-g, g):
            d_xi = np.array([-(1 - eta), 1 - eta, 1 + eta, -(1 + eta)]) / 4
            d_eta = np.array([-(1 - xi), -(1 + xi), 1 + xi, 1 - xi]) / 4
            weight = np.linalg.norm(np.cross(np.einsum("k,ekj->ej", d_xi, corners), np.einsum("k,ekj->ej", d_eta, corners)), axis=1)
            total += weight * shape(np.einsum("k,ekj->ej", bilinear(xi, eta), corners))
            area += weight
    return total / area


def bilinear(xi: float, eta: float) -> np.ndarray:
    """The four-node element's shape functions at (xi, eta), its corners counterclockwise from (-1, -1)."""
    return np.array([(1 - xi) * (1 - eta), (1 + xi) * (1 - eta), (1 + xi) * (1 + eta), (1 - xi) * (1 + eta)]) / 4


def free_edge_nodes(elements: np.ndarray) -> np.ndarray:
    """The nodes on the shell's free edges, sorted: the ends of every element side that no other element shares, so a hole's edge and a
    wall's own edge where no other wall meets it. A side two walls share at a joint is not free, nor one inside a wall."""
    sides = np.sort(np.stack([elements, np.roll(elements, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    unique, counts = np.unique(sides, axis=0, return_counts=True)
    return np.unique(unique[counts == 1])


def edge_faces(solution: FacetSolution, plies, acted: np.ndarray, corner_curvature: np.ndarray | None = None) -> tuple[PlyFaces, np.ndarray]:
    """Every ply face's stress at the shell's free edges (`free_edge_nodes`): the element's own strain at its corners on a free edge
    (`facet_ply_faces` at the corners, the membrane's incompatible modes included) and the curvature recovered there,
    `corner_curvature` when given and else `recovered_curvature` with the whole shell one wall, and the elements that meet at a node, of
    one laminate, averaged there, as a solver's nodal stress is. A free edge is where a wall's stress peaks (a hole's edge, the edge of a
    web bent in its plane) and the Gauss points lie a fifth of an element inside it (ADR-0182 amendment 3). An element with a node in
    `acted` (held, or a force put on it) is not read so: at a support's corner or a force's point the stress grows as the mesh is
    refined. Answers the faces, one row a node, laminate, ply and face (`element` the first element that meets there, `point` its
    corner), and each row's node."""
    shell = solution.shell
    free = np.zeros(shell.node_count, dtype=bool)
    free[free_edge_nodes(shell.elements)] = True
    touched = np.zeros(shell.node_count, dtype=bool)
    touched[np.asarray(acted, dtype=np.int64)] = True
    chosen = np.flatnonzero(free[shell.elements].any(axis=1) & ~touched[shell.elements].any(axis=1))
    if not chosen.size:
        return (PlyFaces(*(np.zeros(0, dtype=np.int64) for _ in range(4)), np.zeros(0), np.zeros((0, 3)), np.zeros((0, 3))),
                np.zeros(0, dtype=np.int64))
    corner_curvature = recovered_curvature(solution) if corner_curvature is None else corner_curvature
    faces = facet_ply_faces(solution, plies, points=CORNERS, elements=chosen, corner_curvature=corner_curvature)
    element = faces.element
    node = shell.elements[element, faces.point]
    on = free[node]
    section = np.asarray(shell.section_of)[element[on]]
    key = np.column_stack([node[on], section, faces.ply[on], faces.face[on]])
    _, first, inverse = np.unique(key, axis=0, return_index=True, return_inverse=True)
    inverse = inverse.ravel()
    stress = np.zeros((len(first), 3))
    np.add.at(stress, inverse, faces.stress_12[on])
    stress /= np.bincount(inverse, minlength=len(first))[:, None]
    rows = np.flatnonzero(on)[first]
    return (PlyFaces(element=element[rows], point=faces.point[rows], ply=faces.ply[rows], face=faces.face[rows],
                     height=faces.height[rows], place=faces.place[rows], stress_12=stress), node[rows])


def hole_edge_faces(model: PartModel, solution: FacetSolution, plies, acted: np.ndarray) -> tuple[PlyFaces, np.ndarray]:
    """Every ply face's stress at the middle of each element side along a hole's edge, read from that side's own stretch and bending
    (ADR-0182 amendment 8, theory Section 20.9). A free edge carries no force and no moment across it, so the laminate's state at the
    edge is one force per length and one moment along it, N_tt and M_tt. The side's ends give two of its strains: the stretch along it,
    (u_b - u_a).(x_b - x_a) / L^2, and the curvature along it, the turn of the normal (theta x n) from end to end over L, along the
    side. The laminate's compliance (the inverse of its ABD) with N and M along the side alone ties those two strains to N_tt and M_tt,
    and gives every strain and curvature at the side's middle, through the engine's plies to each ply's faces. The corners' own strain
    (`edge_faces`) is a bilinear element's, read where it is least accurate, and closes on the edge's stress at first order as a hole's
    ring is refined; the nodes' displacements and rotations close at second. A side with an end held, or where a force acts, is not
    read so (`edge_faces`). Answers the faces, one row a side, laminate, ply and face (`point` the side, from its element's corner
    `point` to the next), and each row's first node."""
    shell, frames = solution.shell, solution.frames
    sides = np.stack([shell.elements, np.roll(shell.elements, -1, axis=1)], axis=2).reshape(-1, 2)  # element k's side j at 4 k + j
    _, inverse, counts = np.unique(np.sort(sides, axis=1), axis=0, return_inverse=True, return_counts=True)
    touched = np.zeros(shell.node_count, dtype=bool)
    touched[np.asarray(acted, dtype=np.int64)] = True
    candidates = np.flatnonzero((counts[inverse.ravel()] == 1) & ~touched[sides].any(axis=1))
    element = candidates // 4
    start = hole_of(model, shell.nodes, sides[candidates, 0], element)
    end = hole_of(model, shell.nodes, sides[candidates, 1], element)
    along = np.array([a is not None and a == b for a, b in zip(start, end)], dtype=bool)
    index, element = candidates[along], element[along]
    if not index.size:
        return (PlyFaces(*(np.zeros(0, dtype=np.int64) for _ in range(4)), np.zeros(0), np.zeros((0, 3)), np.zeros((0, 3))),
                np.zeros(0, dtype=np.int64))
    a, b = sides[index, 0], sides[index, 1]
    moved, turned = np.asarray(solution.displacement)[:, :3], np.asarray(solution.displacement)[:, 3:6]
    span = shell.nodes[b] - shell.nodes[a]
    length = np.linalg.norm(span, axis=1)
    tangent = span / length[:, None]
    normal = frames.rotation[element, 2]
    stretch = ((moved[b] - moved[a]) * span).sum(axis=1) / length**2
    bend = (np.cross(turned[b] - turned[a], normal) * tangent).sum(axis=1) / length
    local = np.einsum("kij,kj->ki", frames.rotation[element], tangent)  # the side's direction in its element's axes
    along_side = np.column_stack([local[:, 0] ** 2, local[:, 1] ** 2, local[:, 0] * local[:, 1]])  # N = N_tt (c^2, s^2, cs)
    middle = (shell.nodes[a] + shell.nodes[b]) / 2
    section_of = np.asarray(shell.section_of)[element]
    rows = []
    for s, laminate in enumerate(shell.sections):
        members = np.flatnonzero(section_of == s)
        if not members.size:
            continue
        compliance = np.linalg.inv(np.block([[laminate.A, laminate.B], [laminate.B, laminate.D]]))
        t = along_side[members]
        tied = np.einsum("ki,ij,kj->k", t, compliance[:3, :3], t), np.einsum("ki,ij,kj->k", t, compliance[:3, 3:], t), \
            np.einsum("ki,ij,kj->k", t, compliance[3:, :3], t), np.einsum("ki,ij,kj->k", t, compliance[3:, 3:], t)
        aa, ab, ba, bb = tied
        det = aa * bb - ab * ba
        force = (bb * stretch[members] - ab * bend[members]) / det
        moment = (aa * bend[members] - ba * stretch[members]) / det
        resultants = np.hstack([t * force[:, None], t * moment[:, None]])  # (k, 6): N then M in the element's axes
        state = resultants @ compliance.T
        stack = list(plies[s])
        count = len(stack)
        _, _, _, stress_12 = ply_surface_arrays(stack, state[:, :3], state[:, 3:])
        z = ply_interfaces(stack)
        ply = np.tile(np.repeat(np.arange(count), 2), members.size)
        face = np.tile([0, 1], members.size * count)
        height = z[ply + face]
        each = np.repeat(members, count * 2)
        rows.append((element[each], (index % 4)[each], ply, face, height, middle[each] + height[:, None] * normal[each],
                     stress_12.reshape(-1, 3), a[each]))
    columns = [np.concatenate(column) for column in zip(*rows)]
    return PlyFaces(*columns[:7]), columns[7]


def hole_of(model: PartModel, nodes_m: np.ndarray, node: np.ndarray, element: np.ndarray) -> np.ndarray:
    """The hole each free-edge node lies on, by the map's hole on its element's wall whose span reaches it from the hole's centre
    (`PartModel.holes`: a round hole's edge lies at half its diameter, a slot's or a rectangle's within half its diagonal), or None."""
    out = np.full(len(node), None, dtype=object)
    for hole in model.holes:
        half = float(hole["half_mm"])
        reach = half if hole.get("is") == "round" else math.hypot(half, float(hole["across_mm"]) / 2)
        far = np.linalg.norm(nodes_m[node] / MM - np.asarray(hole["centre_mm"], dtype=float), axis=1)
        out[(model.wall_of[element] == hole["wall"]) & (far <= reach * (1 + 1e-6) + 1e-6)] = hole["hole"]
    return out


def our_holds(model: PartModel, setup: Setup, ours: OurShell) -> tuple[dict[str, np.ndarray], dict[tuple[int, int], float]]:
    """Each support's corner nodes (a node on two supports' edges counted with the first that lists it, as `part_solve.held_nodes`
    counts it) and every held freedom, at zero: a clamped node's six, a pinned node's three translations, a node held in chosen
    freedoms or on a symmetry plane those (ADR-0193), a simply supported node's two displacements and one turning (ADR-0169
    amendment 8), every support at a node together. Our shell holds a freedom along the
    part's own axes only, so a hold along other axes (a simply supported edge that runs along none of them) is refused in words."""
    owned, holds = held_nodes(model, setup)
    owned = {key: nodes[nodes < ours.corners] for key, nodes in owned.items()}
    held = {}
    for node, hold in holds.items():
        if node >= ours.corners:
            continue
        if hold.axes is not None:
            raise PartSolveRefused(f"Our own shell holds a node only along the part's axes, and the supports at node {node + 1} hold it "
                                   "along an edge that runs along none of them; CalculiX solves this part")
        held.update({(int(node), f - 1): 0.0 for f in hold.freedoms})
    return owned, held


def solve_on_our_shell(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None,
                       on_stage: Callable[[str], None] | None = None, model: PartModel | None = None) -> Solved:
    """The part's walls solved on our shell, kept whole as the part flow keeps a solve (`part_solve.Solved`), its answer the part
    flow's part-result. The stages are the part flow's: `check`, `mesh` (skipped when `model` is given, a mesh `build_model` made of
    this map for a setup with the same regions, directions, supports and loads), `solve` and `read`. Refuses as the part flow does
    (`PartSolveRefused`, a plain sentence)."""
    stage = on_stage or (lambda _: None)
    stage("check")
    surface_walls(part_map)
    setup_ready(part_map, setup)
    stated = read_setup(part_map, setup)
    if model is not None:
        _same_mesh(model, stated)
        element_size_mm = model.element_size_mm
    if element_size_mm is not None and (isinstance(element_size_mm, bool) or not isinstance(element_size_mm, (int, float))
                                        or not math.isfinite(element_size_mm) or element_size_mm <= 0):
        raise PartSolveRefused("The element size must be a positive number of millimetres")
    began = time.perf_counter()
    stage("mesh")
    if model is None:
        model = build_model(Path(step_path), part_map, stated, element_size_mm)
    return solve_model(model, stated, part_map, stage, began)


def solve_model(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float,
                drilling: float | None = None) -> Solved:
    """A part flow's model, meshed and checked, solved on our shell: the stages `solve` and `read` of `solve_on_our_shell`, and of
    `part_solve.solve` when our shell answers the part (ADR-0182 amendment 4). `began` is when the solve began (`time.perf_counter`).
    `drilling`, the drilling penalty's share of `facet_shell.shear_mean(A)` (`facet_shell.DRILLING` when None), is the check of a part's corners' (ADR-0182
    amendment 10)."""
    ours = our_shell(model, stated, drilling)
    loads = our_loads(model, stated, ours)
    owned, held = our_holds(model, stated, ours)
    probes = {probe.id: _placed(model, stated, probe.wall, probe.at_m, f"Probe {probe.id}'s point") for probe in stated.probes}
    stage("solve")
    solving = time.perf_counter()
    try:
        solution = solve_facet(ours.shell, held, loads.forces, pressure=loads.pressure)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    seconds = time.perf_counter() - solving
    stage("read")
    answer, displacements, points = read_our_answer(model, stated, part_map, ours, loads, owned, solution, probes)
    checks = answer["checks"]  # after the mesh check, before the holes' (which their study puts last)
    checks.insert(next((i + 1 for i, c in enumerate(checks) if c["name"] == MESH_CHECK), len(checks)), curved_walls_check(model, solution))
    answer["solver"] = {"name": SOLVER, "version": __version__, "seconds": round(seconds, 3)}
    answer["seconds"] = round(time.perf_counter() - began, 3)
    nodal = np.zeros(model.mesh.nodes.shape)
    nodal[: ours.corners] = loads.nodal
    share, wall_shares = shear_shares(model, solution)
    return Solved(model, stated, Applied(nodal, loads.by_load, loads.points), displacements, points, answer, share, wall_shares)


def shear_shares(model: PartModel, solution: FacetSolution) -> tuple[float | None, dict[str, float | None]]:
    """The energy our shell stores in shear through the thickness over the energy it stores in bending, for the whole part and for
    each wall: (gamma . Q) A over (kappa . M) A summed over the elements at their centroids, as `results.ShellSolution.shear_share`
    reads a flat shell's (ADR-0053 amendment 5, theory Section 8.7). None where bending and shear together store under a hundredth of
    the energy, the rest stretching."""
    corners = solution.shell.nodes[solution.shell.elements]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]), axis=1)
    stretching = (solution.strain * solution.section_force).sum(axis=1) * area
    bending = (solution.curvature * solution.moment).sum(axis=1) * area
    shear = (solution.shear_strain * solution.shear_force).sum(axis=1) * area

    def share(chosen) -> float | None:
        bent, sheared, stretched = float(bending[chosen].sum()), float(shear[chosen].sum()), float(stretching[chosen].sum())
        if bent <= 0.0 or bent + sheared < 0.01 * (stretched + bent + sheared):
            return None
        return sheared / bent

    return share(slice(None)), {str(wall): share(model.wall_of == wall) for wall in np.unique(model.wall_of)}


def near_features(model: PartModel, setup: Setup, reach: int = TWIN_REACH) -> np.ndarray:
    """Which elements lie within `reach` elements of a feature (bool, one per element): a node a support holds or a force (not a
    pressure) is put on, a node where two walls meet, and a node on a free edge (`free_edge_nodes`, a hole's edge among them). There the
    two shells differ by design: the stress grows with the mesh at a support's corner and a force's point, CalculiX's expanded brick
    and our facets join walls differently, and beside a hole or a free edge CalculiX's expanded shell departs from laminate theory where
    plies lie at an angle (fea/docs/theory.md, Section 20.7)."""
    elements = model.mesh.elements[:, :4]
    count = model.mesh.nodes.shape[0]
    feature = np.zeros(count, dtype=bool)
    feature[np.array(sorted(held_nodes(model, setup)[1]), dtype=np.int64)] = True
    ours = our_shell(model, setup)
    feature[np.flatnonzero(np.abs(our_loads(model, setup, ours).forces).sum(axis=1) > 0)] = True
    feature[free_edge_nodes(elements)] = True
    walls = np.unique(model.wall_of, return_inverse=True)[1].ravel()
    pairs = np.unique(np.column_stack([elements.ravel(), np.repeat(walls, 4)]), axis=0)
    feature[np.bincount(pairs[:, 0], minlength=count) > 1] = True
    near = feature[elements].any(axis=1)
    for _ in range(reach - 1):
        touched = np.zeros(count, dtype=bool)
        touched[elements[near]] = True
        near = touched[elements].any(axis=1)
    return near


def face_keys(points: Points) -> tuple[np.ndarray, np.ndarray]:
    """Each face's key, (element, point, ply, bottom or top), sorted, and the rows in that order: the faces of two solves of one mesh
    are matched by it."""
    order = np.lexsort((points.height, points.ply, points.point, points.element))
    top = np.zeros(len(order), dtype=np.int64)
    top[order[1::2]] = 1
    keys = ((points.element.astype(np.int64) * 4 + points.point) * 1000 + points.ply) * 2 + top
    return np.sort(keys), np.argsort(keys, kind="stable")


def twin_check(ours: Solved, theirs: Solved, reach: int = TWIN_REACH) -> dict:
    """Our shell's solve beside CalculiX's of the same mesh and setup (the twin, ADR-0182 amendment 3): the largest difference of the
    nodes' displacements over CalculiX's largest, and the difference of every ply face's stress at the same Gauss points, its largest
    component over CalculiX's largest stress, away from the features where the two differ by design (`near_features`): its median, 95th
    percentile and largest. It passes when the displacements are within `TWIN_MOVED` and the 95th percentile within `TWIN_STRESS`.
    Its sentences name no tool (ADR-0091): `says` gives the numbers, `not_compared` where the two are not compared and why, in the
    words of the edge plies' warning (ADR-0169 amendment 7), so a difference there is never read as a fault of the answer."""
    model, setup = theirs.model, theirs.setup
    if ours.model.mesh.elements.shape != model.mesh.elements.shape or not (ours.model.mesh.elements == model.mesh.elements).all():
        raise PartSolveRefused("The two solves are not of the same mesh, so they cannot be compared face by face")
    moved = float(np.abs(ours.displacements - theirs.displacements).max() / max(np.abs(theirs.displacements).max(), 1e-300))
    (mine_keys, mine), (other_keys, other) = face_keys(ours.points), face_keys(theirs.points)
    if not np.array_equal(mine_keys, other_keys):
        raise PartSolveRefused("The two solves do not read the same ply faces at the same points")
    thick = sorted((wall for wall, share in ours.wall_shear_shares.items() if share is not None and share >= THICK_FROM),
                   key=lambda wall: (len(wall), wall))
    part_thick = ours.shear_share is not None and ours.shear_share >= THICK_FROM
    away = ~near_features(model, setup, reach)[ours.points.element[mine]] & ~np.isin(model.wall_of[ours.points.element[mine]], thick)
    largest = max(float(np.abs(theirs.points.stress_12).max()), 1e-300)
    apart = np.abs(ours.points.stress_12[mine] - theirs.points.stress_12[other]).max(axis=1)[away] / largest
    median, high, most = (float(np.median(apart)), float(np.percentile(apart, 95)), float(apart.max())) if apart.size else (0.0, 0.0, 0.0)
    walls_thick = None
    if thick:
        shares = [ours.wall_shear_shares[wall] for wall in thick]
        share = f"{100 * shares[0]:.0f} %" if len(thick) == 1 else f"{100 * min(shares):.0f} % to {100 * max(shares):.0f} %"
        walls_thick = THICK_WALLS.format(walls=_and(thick), verb="is" if len(thick) == 1 else "are", their="its" if len(thick) == 1 else "their",
                                         share=share)
    if part_thick and not apart.size:
        return {**twin_not_run(walls_thick or THICK_WALLS.format(walls="its walls", verb="are", their="their",
                                                                 share=f"{100 * ours.shear_share:.0f} %")),
                "shear_share": round(ours.shear_share, 4), "thick": thick}
    passed = (part_thick or moved <= TWIN_MOVED) and high <= TWIN_STRESS
    moved_said = (f"its displacements are not compared, the part being thick for a shell (the shear through its walls' thickness stores "
                  f"{100 * ours.shear_share:.0f} % of their bending energy)" if part_thick else
                  f"this answer's displacements are within {100 * moved:.2f} % of a second solver's largest")
    return {"name": "twin", "passed": bool(passed), "displacement": None if part_thick else round(moved, 6), "stress_median": round(median, 6),
            "stress_95th": round(high, 6), "stress_largest": round(most, 6), "faces": int(apart.size),
            "elements_away": int(np.unique(ours.points.element[mine][away]).size), "thick": thick,
            "says": (f"on the same mesh {moved_said}, and its ply stresses away from supports, forces, joints and free edges"
                     + (" and on walls thick for a shell" if thick else "")
                     + f" within {100 * high:.2f} % of the second solver's largest stress at 95 % of {apart.size} faces (median "
                       f"{100 * median:.2f} %, largest {100 * most:.2f} %)" if apart.size else
                     f"on the same mesh {moved_said}; no ply stress is compared: every element lies within {reach} elements of a support, "
                     f"a force, a joint or a free edge" + (", or on a wall thick for a shell" if thick else "")),
            "not_compared": NOT_COMPARED + (f"; and {walls_thick}" if walls_thick else "")}


def curved_walls_check(model: PartModel, solution: FacetSolution) -> dict:
    """How much larger the displacement may read from the tie inside walls whose normal turns along them (`facet_shell.tie_softening`
    over twice the part's strain energy, theory Section 19.3): passed within `CURVED_MARK`; else it names the walls that let go most.
    A wall thick for how tightly it curves or twists lets go most where its laminate is soft in its own plane's shear. The study of
    the displacement cannot see it, since it does not change with the mesh; the twin check measures it (ADR-0182 amendment 12)."""
    corners = solution.shell.nodes[solution.shell.elements]
    area = 0.5 * np.linalg.norm(np.cross(corners[:, 2] - corners[:, 0], corners[:, 3] - corners[:, 1]), axis=1)
    stored = ((solution.strain * solution.section_force).sum(axis=1) + (solution.curvature * solution.moment).sum(axis=1)
              + (solution.shear_strain * solution.shear_force).sum(axis=1)) * area
    let_go = tie_softening(solution)
    rise = float(let_go.sum() / stored.sum()) if stored.sum() > 0.0 else 0.0
    walls = sorted({str(w) for w in np.unique(model.wall_of) if let_go[model.wall_of == w].sum() >= CURVED_NAMES * let_go.sum() > 0.0})
    passed = rise <= CURVED_MARK
    said = f"{float(f'{100 * rise:.2g}'):g} %" if rise >= 0.0001 else "under 0.01 %"  # an estimate: two figures
    says = (f"the walls' curvature leaves this answer's displacement within 1 % of a firm joint of rotations inside them ({said} estimated)"
            if passed else
            f"{_and(walls)} {'curves' if len(walls) == 1 else 'curve'} tightly for {'its' if len(walls) == 1 else 'their'} thickness, so how our "
            f"shell joins rotations inside a curved wall may let this answer's displacement read about {said} larger than the part's: an "
            "estimate from the walls' curvature, which the second solver's check measures")
    return {"name": CURVED_CHECK, "passed": bool(passed), "rise": round(rise, 6), "mark": CURVED_MARK, "walls": walls, "says": says}


def twin_not_run(why: str) -> dict:
    """The twin check of an answer CalculiX could not solve again here: said with why, never as a pass (ADR-0182 amendment 4)."""
    return {"name": "twin", "passed": False, "run": False, "why": why, "says": f"a second solver could not check this answer: {why}"}


def second_solver_check(ours: Solved, step_path: Path | str, part_map: dict, setup: dict, most_elements: int | None = None,
                        ccx: str | None = None) -> dict:
    """The twin of a part our shell answers (ADR-0182 amendment 4): CalculiX's composite shell solves the answer's own mesh and setup
    (`part_solve.solve`, the model given, so nothing is meshed again) and `twin_check` compares the two. When CalculiX cannot solve it
    here, `twin_not_run` says why in words that name no tool or folder; the answer stands either way."""
    try:
        theirs = solve(step_path, part_map, setup, model=ours.model, most_elements=most_elements, ccx=ccx, shell="calculix")
    except CalculixError:  # `part_solve.solver_refusal` keeps only a solver that is not there as this error
        return twin_not_run("it is not installed where this ran")
    except PartSolveRefused as error:
        said = str(error)
        if "did not finish" in said:
            return twin_not_run("it did not finish within its time on this mesh")
        if "ordering the equations" in said:
            return twin_not_run("its equation solver stopped on this mesh")
        if "elements" in said:
            return twin_not_run("the mesh has more elements than it takes here")
        return twin_not_run("it could not solve this mesh as the part is held")
    return twin_check(ours, theirs)


def solve_refusal(exc: KernelError) -> PartSolveRefused:
    """Our kernel's refusal in the part flow's words: a part its supports leave free to move, or a mesh our shell cannot take."""
    said = str(exc)
    if "singular" in said or "no stiffness" in said:
        return PartSolveRefused("The part moves without bound under the loads: the supports leave it free to move one way or turn about an "
                                "edge, so add a support or clamp one")
    if "warped" in said:
        return PartSolveRefused("The part's mesh has an element too warped for our shell to take as flat: try a smaller element size")
    return PartSolveRefused("The part's walls could not be solved on our shell")


def read_our_answer(model: PartModel, setup: Setup, part_map: dict, ours: OurShell, loads: OurLoads, owned: dict[str, np.ndarray],
                    solution: FacetSolution, probes: dict[str, Placed]) -> tuple[dict, np.ndarray, Points]:
    """The part-result from our solve (see the module), every node's displacement (m), the middle nodes' their edges' means, and every
    ply face in the part flow's form."""
    mesh, shell = model.mesh, ours.shell
    u = np.zeros(mesh.nodes.shape)
    u[: ours.corners] = solution.displacement[:, :3]
    for k in range(4):  # the middle node of each element's edge k, from corner k to corner k + 1
        u[mesh.elements[:, 4 + k]] = (u[mesh.elements[:, k]] + u[mesh.elements[:, (k + 1) % 4]]) / 2
    size = float(np.linalg.norm(mesh.nodes.max(axis=0) - mesh.nodes.min(axis=0)))
    if not np.isfinite(u).all() or np.abs(u).max() > 1e3 * size:
        raise PartSolveRefused("The part moves without bound under the loads: the supports leave it free to move one way or turn about an "
                               "edge, so add a support or clamp one")

    # The curvature at the points recovered across the elements of one wall and one laminate (theory Section 19.8).
    walls = np.unique(model.wall_of, return_inverse=True)[1].ravel()
    corner_curvature = recovered_curvature(solution, walls)
    faces = facet_ply_faces(solution, ours.plies, corner_curvature=corner_curvature)
    ratio = facet_strength_ratios(faces, solution, ours.plies, setup.criterion)
    counts = np.array([len(stack) for stack in ours.plies])[model.region_of[faces.element]]
    ply = counts - 1 - faces.ply  # counted from side A, as the setup lists them
    points = Points(element=faces.element, ply=ply, place=faces.place, height=faces.height, stress_12=faces.stress_12, ratio=ratio,
                    point=faces.point)

    # The stress at the free edges, a hole's among them, read at the edge itself (ADR-0182 amendment 3).
    acted = np.concatenate([*owned.values(), np.flatnonzero(np.abs(loads.forces).sum(axis=1) > 0)]).astype(np.int64)
    # At a hole's edge, read from the sides along it (amendment 8): the free edges elsewhere keep their corners' reading.
    corner, corner_node = edge_faces(solution, ours.plies, acted, corner_curvature)
    off_holes = np.array([hole is None for hole in hole_of(model, shell.nodes, corner_node, corner.element)], dtype=bool)
    sided, sided_node = hole_edge_faces(model, solution, ours.plies, acted)
    edge = PlyFaces(*(np.concatenate([np.asarray(getattr(corner, name))[off_holes], np.asarray(getattr(sided, name))])
                      for name in PlyFaces.__dataclass_fields__))
    edge_node = np.concatenate([corner_node[off_holes], sided_node])
    edge_ratio = facet_strength_ratios(edge, solution, ours.plies, setup.criterion)
    edge_hole = hole_of(model, shell.nodes, edge_node, edge.element)

    walls_out = []
    for wall in part_map["walls"]:
        region_index = int(model.region_of[np.flatnonzero(model.wall_of == wall["id"])[0]])
        region = setup.regions[region_index]
        entry = {"id": wall["id"], "name": wall.get("name"), "lowest_strength_ratio": None, "ply": None, "angle_degrees": None,
                 "at_mm": None, "criterion": setup.criterion, "mode": None, "region": region.id}
        lowest = None  # (ratio, faces, row, read at a free edge)
        for rows, rows_ratio, at_edge in ((faces, ratio, False), (edge, edge_ratio, True)):
            chosen = np.flatnonzero(model.wall_of[rows.element] == wall["id"])
            finite = chosen[np.isfinite(rows_ratio[chosen])]
            if finite.size:
                k = int(finite[np.argmin(rows_ratio[finite])])
                if lowest is None or rows_ratio[k] < lowest[0]:
                    lowest = (float(rows_ratio[k]), rows, k, at_edge)
        if lowest is not None:
            value, rows, k, edge_lowest = lowest
            engine_ply = int(rows.ply[k])
            side_a = len(ours.plies[region_index]) - 1 - engine_ply  # counted from side A, as the setup lists them
            lamina = ours.plies[region_index][engine_ply].material
            _, modes = scaled_strength_ratios(setup.criterion, lamina, rows.stress_12[k:k + 1], None)
            entry.update({"lowest_strength_ratio": _round(value), "ply": side_a + 1,
                          "angle_degrees": region.plies[side_a].angle_deg, "at_mm": _mm_point(rows.place[k]), "mode": modes[0]})
            if edge_lowest:
                entry["at_free_edge"] = True
                if edge_hole[k] is not None:
                    entry["at_hole_edge"] = edge_hole[k]
        walls_out.append(entry)
    unrated = sorted({ply_.material for region in setup.regions for ply_ in region.plies if ply_.lamina.strengths is None})

    size_u = np.linalg.norm(u, axis=1)
    worst = int(np.argmax(size_u))
    first = int(np.flatnonzero((mesh.elements == worst).any(axis=1))[0])
    supports_out, checks = our_reactions(model, setup, ours, loads, owned, solution)
    checks.append(small_features(model, part_map, walls_out))
    peaks = hole_peaks(model, setup, walls_out, PEAK_MEASURED)  # one mesh's check; the study puts its own in its place
    if peaks is not None:
        checks.append(peaks)
    answer = {
        "schema": SCHEMA,
        "state": "solved",
        "mesh": {"elements": int(shell.element_count), "nodes": int(ours.corners), "element_size_mm": model.element_size_mm,
                 "element": ELEMENT, "element_size_from": "the request" if model.size_rule is None else model.size_rule,
                 **refined_mesh(model),
                 "quality": mesh_quality(model.mesh.nodes / MM, model.mesh.elements, model.wall_of, {w["id"]: w["at_mm"] for w in walls_out}),
                 **({"rows_across": dict(model.laid_across)} if model.laid_across else {})},  # each narrow wall's rows (ADR-0182 amendment 9)
        "displacement": {"largest_mm": _round(size_u[worst] / MM), "at_mm": _mm_point(mesh.nodes[worst]), "wall": str(model.wall_of[first]),
                         "vector_mm": _mm_point(u[worst])},
        "walls": walls_out,
        "strength_ratios_missing": None if not unrated else
            f"{_and(unrated)} {'states' if len(unrated) == 1 else 'state'} no strengths, so {'its plies have' if len(unrated) == 1 else 'their plies have'} "
            "no strength ratio",
        "supports": supports_out,
        "loads": [{"id": load_id, "force_N": [_round(v) for v in force], **_where(loads.points.get(load_id))}
                  for load_id, force in loads.by_load.items()],
        "probes": [{"id": probe.id, "name": probe.name, "wall": probe.wall, **_where(probes[probe.id]),
                    "displacement_mm": _mm_point(bilinear(probes[probe.id].xi, probes[probe.id].eta)
                                                 @ u[shell.elements[probes[probe.id].element]]),
                    **probe_reading(model, setup, points, probes[probe.id])}
                   for probe in setup.probes],
        "checks": checks,
    }
    return answer, u, points


def our_reactions(model: PartModel, setup: Setup, ours: OurShell, loads: OurLoads, owned: dict[str, np.ndarray],
                  solution: FacetSolution) -> tuple[list[dict], list[dict]]:
    """Each support's force and moment about its edges' middle, from the solve's reactions at its nodes (K u - f, the loads put straight
    onto a held node already taken off), and the checks that they balance the loads' forces and moments about the part's middle."""
    mesh, nodes = model.mesh, ours.shell.nodes
    centre = model.centre
    force_sum, force_scale = loads.nodal.sum(axis=0), float(np.abs(loads.nodal).sum())
    turning = np.cross(nodes - centre, loads.nodal)
    moment_sum, moment_scale = turning.sum(axis=0), float(np.abs(turning).sum())
    out = []
    for support in setup.supports:
        mine = owned[support.id]
        reaction, couples = solution.reaction[mine, :3], solution.reaction[mine, 3:]
        segments = np.vstack([model.edge_lines[pair] for pair in support.on])
        lengths = np.linalg.norm(mesh.nodes[segments[:, 2]] - mesh.nodes[segments[:, 0]], axis=1)
        about = (lengths[:, None] * mesh.nodes[segments[:, 1]]).sum(axis=0) / lengths.sum()
        force = reaction.sum(axis=0)
        moment = np.cross(nodes[mine] - about, reaction).sum(axis=0) + couples.sum(axis=0)
        force_sum = force_sum + force
        force_scale += float(np.abs(reaction).sum())
        moment_sum = moment_sum + moment + np.cross(about - centre, force)
        moment_scale += float(np.abs(np.cross(nodes[mine] - centre, reaction)).sum()) + float(np.abs(couples).sum())
        out.append({"id": support.id, "holds": support.holds, "force_N": [_round(v) for v in force],
                    "moment_N_mm": [_round(v / MM) for v in moment], "about_mm": _mm_point(about), **support_named(support)})
    balance = float(np.abs(force_sum).max()) / max(force_scale, 1e-300)
    turn = float(np.abs(moment_sum).max()) / max(moment_scale, 1e-300)
    checks = [
        {"name": "equilibrium", "passed": bool(balance <= BALANCE),
         "says": f"the supports' reactions balance the applied loads to {balance:.1e} of the forces added up"},
        {"name": "moment equilibrium", "passed": bool(turn <= BALANCE),
         "says": f"the supports' moments balance the loads' moments about the part's middle to {turn:.1e} of the moments added up"},
    ]
    return out, checks

