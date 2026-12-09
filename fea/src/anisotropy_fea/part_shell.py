"""A part's walls solved on our own shell (ADR-0182, slices 3 to 5): the mesh the part flow makes (`part_solve.build_model`), solved by our
shell on walls in space (`facet_shell`) instead of CalculiX's composite S8R shell, and answered in the same part-result
(`anisotropy.part-result.v1`). Theory: `fea/docs/theory.md`, Section 20.

Since the switch (amendment 4, `part_solve.SHELL`) the part flow answers from this shell (`solve_model`, through `part_solve.solve`),
except a part with a hole, which CalculiX answers until our rings round a hole are refined until the answer settles; CalculiX's shell
is the twin that checks our answer on the same mesh (`second_solver_check`, run by `part_job`). It reads the part as the part flow
reads it and solves the same mesh:

- The model. `build_model` meshes the part in four-node quadrilaterals and promotes them to S8R by adding a node at the middle of every
  edge (`wing_model.quadratic`), which keeps the corner nodes first. Our shell takes the corners alone: the same elements, each listed
  counterclockwise about its normal out of its wall's side A, as `build_model` orders them, so our laminate's z points out of side A as
  the engine's does (`part_setup.engine_plies`). A region's laminate is its plies as the engine takes them, side B first, with A, B
  and D from the engine and H from the plies' equilibrium (`mesh.shear_stiffness_of_plies`) with the out-of-plane rule the part flow
  writes for CalculiX: G13 = G12, G23 = E2 / 3 (ADR-0090). Each element's x axis is its region's 0 degree direction projected onto its
  own plane, so a fibre lies where the contract's rule puts it at every element, not at its orientation group's mean normal.
- Loads, as nodal forces on the corners: an edge force over its edges' whole length, half of each element edge's share to each end;
  a point force on the element that holds its point (`part_solve.place_on_wall`), each corner taking its bilinear shape function
  there; a pressure as the consistent forces over each element's plane (`facet_shell.facet_pressure_loads`), pushing toward side B
  when it pushes on side A. Each load states the total it put on. The S8R element's edges are straight and its middle nodes halfway,
  so it maps a place (xi, eta) to the point the bilinear element does: a point force's moment is the force's at its point.
- Supports hold a node's six freedoms when clamped, its three translations when pinned, and the freedoms a support names when held in
  chosen freedoms or on a symmetry plane (ADR-0193), in the global axes. Every support's force
  and moment come out of the solve, K u - f at its held freedoms, moments included: there is no expanded brick to integrate and no
  printed reaction to compare with, and the reactions balance the loads to roundoff.
- Every ply's faces at each element's four Gauss points (`facet_shell.facet_ply_faces`), stressed by the engine's laminate theory of
  the point's strain and curvature, the curvature recovered across the elements of one wall and one laminate
  (`facet_shell.recovered_curvature`, amendment 5) so a moment that changes along a wall is read at the point, and their strength ratios (`facet_shell.facet_strength_ratios`), given in the part flow's form
  (`part_solve.Points`): plies counted from side A, the faces of a ply bottom (side B's) then top. The middle nodes' displacements are
  their edges' means, as the bilinear element moves, so everything that reads a solve of the part flow reads this one.
- The stress at the free edges, a hole's among them, read at the edge itself (`edge_faces`, amendment 3): the Gauss points lie a
  fifth of an element inside, where an edge's peak reads low. A wall's lowest ratio is the lower of the two readings, and the answer
  says when it lies at a free edge and names the hole.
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
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from anisotropy_engine.failure import scaled_strength_ratios
from anisotropy_engine.laminate import Ply as EnginePly
from anisotropy_engine.laminate import abd_matrices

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
)
from .fields import THICK_FROM
from .part_mesh_quality import mesh_quality
from .mesh import KernelError, ply_shear_moduli, shear_stiffness_of_plies
from .part_solve import (
    bonds_answer,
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
    acceleration_traction,
    build_model,
    held_nodes,
    path_places,
    path_reading,
    probe_reading,
    first_ply_failure,
    wall_hot_spots,
    wall_stresses,
    read_setup,
    refined_mesh,
    setup_ready,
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
TWIN_BONDED_MOVED = 0.03  # with walls bonded on (ADR-0204): the second solver ties their faces, not their mid-surfaces by a rigid offset,
# and its pair bends softer: a strip doubled along its length, its tip 2.0 % past ours and 1.9 % past the stack as solid layers
# (ours 0.7 % short of those, as the one shell of the stack is); a doubler over the middle, 1.6 % (2026-12-08)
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
BALANCE = 1e-9  # our solve keeps every digit: the reactions balance the loads to this share of the forces (and moments) added up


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
    moments: dict[str, np.ndarray] = field(default_factory=dict)  # an edge moment's id -> its total couple, N m (ADR-0193 am. 3)


def our_shell(model: PartModel, setup: Setup) -> OurShell:
    """The corners of the part's mesh, its elements as `build_model` orders them, one laminate per region and each element's 0 degree
    direction (see the module)."""
    mesh = model.mesh
    corners = int(mesh.elements[:, :4].max()) + 1
    if np.isin(mesh.elements[:, 4:], np.arange(corners)).any():
        raise PartSolveRefused("The part's mesh does not list its corner nodes first, so our shell cannot take it")
    plies = tuple([EnginePly(material=p.lamina, angle_deg=p.angle_deg, thickness_m=p.thickness_m) for p in reversed(region.plies)]
                  for region in setup.regions)
    sections = tuple(section_of(stack) for stack in plies)
    zero = np.array([region.zero for region in setup.regions])[model.region_of]
    shell = FacetShell(nodes=mesh.nodes[:corners], elements=np.ascontiguousarray(mesh.elements[:, :4]), section_of=model.region_of,
                       sections=sections, reference=zero)
    return OurShell(shell=shell, plies=plies, corners=corners)


def section_of(plies: list[EnginePly]) -> Laminate:
    """A region's laminate: A, B and D from the engine, H from the plies' equilibrium with G13 = G12 and G23 = E2 / 3, the rule the
    part flow writes for CalculiX (ADR-0090)."""
    A, B, D = abd_matrices(plies)
    moduli = [ply_shear_moduli((ply.material.G12, ply.material.E2 / 3.0), ply.angle_deg) for ply in plies]
    return Laminate(A=A, B=B, D=D, H=shear_stiffness_of_plies(plies, moduli))


def our_loads(model: PartModel, setup: Setup, ours: OurShell) -> OurLoads:
    """Each load as nodal forces on the corners (see the module)."""
    shell = ours.shell
    forces = np.zeros((ours.corners, DOFS))
    pressure = np.zeros(shell.element_count)
    nodal = np.zeros((ours.corners, 3))
    by_load: dict[str, np.ndarray] = {}
    points: dict[str, Placed] = {}
    moments: dict[str, np.ndarray] = {}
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
        elif load.kind == "edge moment":  # half of each segment's share of the couple to each of its ends (ADR-0193 amendment 3)
            segments = np.vstack([model.edge_lines[pair] for pair in load.on])[:, [0, 2]]
            if (segments >= ours.corners).any():
                raise PartSolveRefused("The part's mesh does not end its edges' segments at corner nodes, so our shell cannot load them")
            lengths = np.linalg.norm(shell.nodes[segments[:, 1]] - shell.nodes[segments[:, 0]], axis=1)
            share = load.moment_Nm[None, :] * (lengths / lengths.sum())[:, None]
            for column in (0, 1):
                np.add.at(forces[:, 3:], segments[:, column], share / 2)
            moments[load.id] = load.moment_Nm.copy()
        elif load.kind == "acceleration":  # each element's mass times the acceleration, a quarter to each corner (ADR-0193 am. 1)
            traction = acceleration_traction(model, setup, load)
            X = shell.nodes[shell.elements]
            area = np.linalg.norm(np.cross(X[:, 2] - X[:, 0], X[:, 3] - X[:, 1]), axis=1) / 2
            np.add.at(put, shell.elements, (traction * area[:, None] / 4)[:, None, :])
        else:
            on = np.isin(model.wall_of, list(load.on))
            signed = np.zeros(shell.element_count)
            signed[on] = load.pressure_Pa if load.pushes_on == "side_a" else -load.pressure_Pa  # positive pushes against the normal
            pressure += signed
            put = facet_pressure_loads(shell, signed)[:, :3]
        if load.kind != "pressure":
            forces[:, :3] += put
        nodal += put
        by_load[load.id] = put.sum(axis=0)
    return OurLoads(forces=forces, pressure=pressure, nodal=nodal, by_load=by_load, points=points, moments=moments)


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
    counts it) and every held freedom, at zero or at the value a moving support sets: a clamped node's six, a pinned node's three translations, a node held in chosen
    freedoms or on a symmetry plane those (ADR-0193), every freedom any support holds where two hold one node."""
    owned, hold = held_nodes(model, setup)
    owned = {key: nodes[nodes < ours.corners] for key, nodes in owned.items()}
    held = {(int(n), d): 0.0 for n in np.flatnonzero(hold[: ours.corners]) for d in range(6) if int(hold[n]) >> d & 1}
    for support in setup.supports:  # a support that moves its edges sets its held translations there (ADR-0193 amendment 2)
        if support.moves_m is not None:
            for n in owned[support.id]:
                for d in range(3):
                    if d in support.freedoms and support.moves_m[d] != 0.0:
                        held[(int(n), d)] = float(support.moves_m[d])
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


def solve_model(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float) -> Solved:
    """A part flow's model, meshed and checked, solved on our shell: the stages `solve` and `read` of `solve_on_our_shell`, and of
    `part_solve.solve` when our shell answers the part (ADR-0182 amendment 4). `began` is when the solve began (`time.perf_counter`)."""
    return solve_model_kept(model, stated, part_map, stage, began)[0]


def solve_model_kept(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float
                     ) -> tuple[Solved, FacetSolution, dict[tuple[int, int], float]]:
    """`solve_model`, keeping our shell's solution and the freedoms it held, which a buckling analysis reads on (ADR-0202 amendment 1)."""
    ours = our_shell(model, stated)
    loads = our_loads(model, stated, ours)
    owned, held = our_holds(model, stated, ours)
    probes = {probe.id: _placed(model, stated, probe.wall, probe.at_m, f"Probe {probe.id}'s point") for probe in stated.probes}
    path_places(model, stated)  # a path that misses its wall is refused before the solve runs
    stage("solve")
    solving = time.perf_counter()
    try:
        solution = solve_facet(ours.shell, held, loads.forces, pressure=loads.pressure, ties=model.ties, glued=model.glued)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    seconds = time.perf_counter() - solving
    stage("read")
    answer, displacements, points = read_our_answer(model, stated, part_map, ours, loads, owned, solution, probes)
    answer["solver"] = {"name": SOLVER, "version": __version__, "seconds": round(seconds, 3)}
    answer["seconds"] = round(time.perf_counter() - began, 3)
    nodal = np.zeros(model.mesh.nodes.shape)
    nodal[: ours.corners] = loads.nodal
    share, wall_shares = shear_shares(model, solution)
    couples = None
    if loads.moments:  # an edge moment's couples, for the input files (ADR-0193 amendment 3)
        couples = np.zeros(model.mesh.nodes.shape)
        couples[: ours.corners] = loads.forces[:, 3:]
    return Solved(model, stated, Applied(nodal, loads.by_load, loads.points, couples, loads.moments), displacements, points, answer, share,
                  wall_shares), solution, held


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
    pressure) is put on, a node where two walls meet, a node on a free edge (`free_edge_nodes`, a hole's edge among them) and the nodes
    under a bonded wall's free edge, where its bond ends (ADR-0204). There the
    two shells differ by design: the stress grows with the mesh at a support's corner and a force's point, CalculiX's expanded brick
    and our facets join walls differently, and beside a hole or a free edge CalculiX's expanded shell departs from laminate theory where
    plies lie at an angle (fea/docs/theory.md, Section 20.7)."""
    elements = model.mesh.elements[:, :4]
    count = model.mesh.nodes.shape[0]
    feature = np.zeros(count, dtype=bool)
    feature[np.flatnonzero(held_nodes(model, setup)[1])] = True
    ours = our_shell(model, setup)
    feature[np.flatnonzero(np.abs(our_loads(model, setup, ours).forces).sum(axis=1) > 0)] = True
    feature[free_edge_nodes(elements)] = True
    walls = np.unique(model.wall_of, return_inverse=True)[1].ravel()
    pairs = np.unique(np.column_stack([elements.ravel(), np.repeat(walls, 4)]), axis=0)
    feature[np.bincount(pairs[:, 0], minlength=count) > 1] = True
    for tie in (*model.ties, *model.glued):  # where a bond ends, the wall under it too (ADR-0204): its outline is a bonded wall's free edge
        if feature[tie.node]:
            feature[[node for node, weight in zip(tie.masters, tie.weights, strict=True) if weight > 0]] = True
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
    percentile and largest. It passes when the displacements are within `TWIN_MOVED` (`TWIN_BONDED_MOVED` with walls bonded on,
    ADR-0204) and the 95th percentile within `TWIN_STRESS`.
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
    bonded = bool(setup.connections)
    passed = (part_thick or moved <= (TWIN_BONDED_MOVED if bonded else TWIN_MOVED)) and high <= TWIN_STRESS
    moved_said = (f"its displacements are not compared, the part being thick for a shell (the shear through its walls' thickness stores "
                  f"{100 * ours.shear_share:.0f} % of their bending energy)" if part_thick else
                  f"this answer's displacements are within {100 * moved:.2f} % of a second solver's largest"
                  + (f" (walls bonded on: the second solver ties their faces, not their mid-surfaces, and its bonded walls bend about 2 % "
                     f"more than the same walls as solid layers, so the two are compared within {100 * TWIN_BONDED_MOVED:.0f} %)"
                     if any(c.adhesive is None for c in setup.connections) else
                     f" (walls bonded through an adhesive: the second solver solves the layer as bricks between the walls' faces, ours as "
                     f"springs, and the two come together as the mesh is made finer, so they are compared within "
                     f"{100 * TWIN_BONDED_MOVED:.0f} %)" if bonded else ""))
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


LAYER_RESOLVED = (0.4, 0.2)  # an adhesive layer's peak is known from the mesh where its elements are within these shares of its
# transfer lengths in shear and in peel (omega h <= 0.4 and lambda h <= 0.2: each peak within about 2 %, fea/tests/test_facet_glue.py)


def layer_answers(answer: dict, model: PartModel, setup: Setup, ours: OurShell, solution: FacetSolution) -> dict:
    """`bonds_answer`'s connections, each bonded through an adhesive with its `layer` (ADR-0204 amendment 1): the layer's largest
    shear stress and its largest peel (pulling the faces apart) and its largest press (pushing them together), MPa, each with its place;
    `peak_known`, whether the elements at the place of each are fine enough to hold the peak (`LAYER_RESOLVED` of the transfer lengths,
    the shear lag's 1 / omega with omega^2 = (G / t)(1 / A1 + 1 / A2) and the peel's 1 / lambda with lambda^4 = k (1 / D1 + 1 / D2) / 4,
    from each wall's softest in-plane and bending stiffness), `element_needed_mm`, the sizes that would in shear and in peel, and
    `says`; and where the adhesive's strengths
    are stated, `first_reaches_strength`: the factor the loads times which bring the layer to its shear or peel strength first, and
    which and where (the layer is linear)."""
    if not model.glued or "connections" not in answer:
        return answer
    from .facet_shell import glue_stresses

    region_index = {wall: k for k, region in enumerate(setup.regions) for wall in region.walls}
    corners = ours.shell.elements
    side = np.linalg.norm(ours.shell.nodes[corners] - ours.shell.nodes[np.roll(corners, -1, axis=1)], axis=2).max(axis=1)
    biggest = np.zeros(ours.corners)
    np.maximum.at(biggest, corners.ravel(), np.repeat(side, 4))
    by_id = {c.id: c for c in model.connections}
    for entry in answer["connections"]:
        connection = by_id[entry["id"]]
        if connection.adhesive is None:
            continue
        glued = model.glued[slice(*model.bonds[connection.id]["layer"])]
        stress = glue_stresses(solution.displacement, glued)
        normal = np.array([g.normal for g in glued])
        peel = np.einsum("ki,ki->k", stress, normal)
        shear = np.linalg.norm(stress - peel[:, None] * normal, axis=1)
        sections = [ours.shell.sections[region_index[w]] for w in (connection.base, connection.on)]
        in_plane = [float(np.linalg.eigvalsh(s.A[:2, :2]).min()) for s in sections]
        bending = [float(np.linalg.eigvalsh(s.D[:2, :2]).min()) for s in sections]
        k_shear, k_peel = connection.adhesive.stiffness_pa_m()
        omega, lam = math.sqrt(k_shear * sum(1 / a for a in in_plane)), (k_peel * sum(1 / d for d in bending) / 4) ** 0.25
        needed = {"shear": LAYER_RESOLVED[0] / omega, "peel": LAYER_RESOLVED[1] / lam}
        nodes = np.array([g.node for g in glued])

        def peak(values: np.ndarray, sign: float, size: float, nodes: np.ndarray = nodes) -> dict:
            k = int(np.argmax(sign * values))
            return {"mpa": _round(float(values[k]) / 1e6), "at_mm": _mm_point(ours.shell.nodes[nodes[k]]),
                    "peak_known": bool(biggest[nodes[k]] <= size * (1 + 1e-9))}

        layer = {"largest_shear": peak(shear, 1.0, needed["shear"]), "largest_peel": peak(peel, 1.0, needed["peel"]),
                 "largest_press": peak(peel, -1.0, needed["peel"]), "element_needed_mm": {k: _round(v / MM) for k, v in needed.items()}}
        unknown = [kind for kind, key in (("shear", "largest_shear"), ("peel", "largest_peel")) if not layer[key]["peak_known"]]
        where = {kind: ", ".join(f"{v:.4g}" for v in layer[f"largest_{kind}"]["at_mm"]) for kind in ("shear", "peel")}
        needs = ", ".join(f"the {kind}'s needs elements of {needed[kind] / MM:.2g} mm there" for kind in unknown)
        layer["says"] = (f"The layer's shear is largest, {layer['largest_shear']['mpa']:.3g} MPa, at ({where['shear']}) mm, and its peel "
                         f"{layer['largest_peel']['mpa']:.3g} MPa at ({where['peel']}) mm."
                         + ("" if not unknown else
                            f" {'Neither peak is' if len(unknown) == 2 else f'Its {unknown[0]} peak is not'} known from these elements: "
                            f"{needs} (refine along the edges of the wall bonded on)."))
        strengths = [(by, strength * 1e6, values) for by, strength, values in
                     (("shear", connection.adhesive.shear_strength_mpa, shear), ("peel", connection.adhesive.peel_strength_mpa, peel))
                     if strength is not None]
        if strengths:
            factors = [(strength / values.max() if values.max() > 0 else math.inf, by, int(np.argmax(values)))
                       for by, strength, values in strengths]
            factor, by, k = min(factors)
            layer["first_reaches_strength"] = None if not math.isfinite(factor) else {
                "factor": _round(factor), "by": by, "at_mm": _mm_point(ours.shell.nodes[nodes[k]]),
                "says": f"The loads times {factor:.3g} bring the adhesive to its {by} strength first, where its {by} is largest"}
        entry["layer"] = layer
    return answer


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
    ratio = facet_strength_ratios(faces, solution, ours.plies, setup.criterion, setup.f12_star)
    counts = np.array([len(stack) for stack in ours.plies])[model.region_of[faces.element]]
    ply = counts - 1 - faces.ply  # counted from side A, as the setup lists them
    points = Points(element=faces.element, ply=ply, place=faces.place, height=faces.height, stress_12=faces.stress_12, ratio=ratio,
                    point=faces.point)

    # The stress at the free edges, a hole's among them, read at the edge itself (ADR-0182 amendment 3).
    acted = np.concatenate([*owned.values(), np.flatnonzero(np.abs(loads.forces).sum(axis=1) > 0)]).astype(np.int64)
    edge, edge_node = edge_faces(solution, ours.plies, acted, corner_curvature)
    edge_ratio = facet_strength_ratios(edge, solution, ours.plies, setup.criterion, setup.f12_star)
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
            _, modes = scaled_strength_ratios(setup.criterion, lamina, rows.stress_12[k:k + 1], setup.f12_star)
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
    wall_hot_spots(model, setup, points, walls_out)
    edge_counts = np.array([len(stack) for stack in ours.plies])[model.region_of[edge.element]] if edge.element.size else np.zeros(0, int)
    wall_stresses(model, setup, part_map, [(points, None),
                                           (Points(element=edge.element, ply=edge_counts - 1 - edge.ply, place=edge.place,
                                                   height=edge.height, stress_12=edge.stress_12, ratio=edge_ratio, point=edge.point),
                                            np.asarray(edge_hole, dtype=object))], walls_out)
    checks.append(small_features(model, part_map, walls_out))
    answer = {
        "schema": SCHEMA,
        "state": "solved",
        "mesh": {"elements": int(shell.element_count), "nodes": int(ours.corners), "element_size_mm": model.element_size_mm,
                 "element": ELEMENT, "element_size_from": "the request" if model.size_rule is None else model.size_rule,
                 **refined_mesh(model),
                 "quality": mesh_quality(model.mesh.nodes / MM, model.mesh.elements, model.wall_of, {w["id"]: w["at_mm"] for w in walls_out})},
        "displacement": {"largest_mm": _round(size_u[worst] / MM), "at_mm": _mm_point(mesh.nodes[worst]), "wall": str(model.wall_of[first]),
                         "vector_mm": _mm_point(u[worst])},
        "walls": walls_out,
        **layer_answers(bonds_answer(model), model, setup, ours, solution),
        "first_ply_failure": first_ply_failure(setup, walls_out),
        "strength_ratios_missing": None if not unrated else
            f"{_and(unrated)} {'states' if len(unrated) == 1 else 'state'} no strengths, so {'its plies have' if len(unrated) == 1 else 'their plies have'} "
            "no strength ratio",
        "supports": supports_out,
        "loads": [{"id": load_id, "force_N": [_round(v) for v in force], **_where(loads.points.get(load_id)),
                   **({"moment_N_mm": [_round(v / MM) for v in loads.moments[load_id]]} if load_id in loads.moments else {})}
                  for load_id, force in loads.by_load.items()],
        "probes": [{"id": probe.id, "name": probe.name, "wall": probe.wall, **_where(probes[probe.id]),
                    "displacement_mm": _mm_point(bilinear(probes[probe.id].xi, probes[probe.id].eta)
                                                 @ u[shell.elements[probes[probe.id].element]]),
                    **probe_reading(model, setup, points, probes[probe.id], probe.heights,
                                    solution.shear_force[probes[probe.id].element],
                                    ours.plies[int(model.region_of[probes[probe.id].element])])}
                   for probe in setup.probes],
        **({"paths": [path_reading(model, setup, points, path, placed, lambda at: bilinear(at.xi, at.eta) @ u[shell.elements[at.element]])
                      for path, placed in zip(setup.paths, path_places(model, setup).values(), strict=True)]} if setup.paths else {}),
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
    couples = loads.forces[:, 3:]  # an edge moment's (ADR-0193 amendment 3)
    moment_sum = turning.sum(axis=0) + couples.sum(axis=0)
    moment_scale = float(np.abs(turning).sum()) + float(np.abs(couples).sum())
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

