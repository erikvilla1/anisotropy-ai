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
  when it pushes on side A; a sine (ADR-0169 amendment 9) or a line (amendment 12) at its mean over each element (`element_means`); a
  pressure that acts along a direction as a force per area, p |n . along| along, over each element (`facet_traction_loads`, amendment
  12), with the other forces, not with the pressures (it does not follow the wall's normal). Each load states the total
  it put on. The S8R element's edges are straight and its middle nodes halfway,
  so it maps a place (xi, eta) to the point the bilinear element does: a point force's moment is the force's at its point.
- Supports hold a node's six freedoms when clamped, its three translations when pinned, the freedoms a support names when held in
  chosen freedoms or on a symmetry plane (ADR-0193), and when simply supported the two displacements and the turning
  `part_solve.node_hold` gives (ADR-0169 amendment 8), or the one displacement and the turning when free in its plane (amendment 18),
  in the global axes where they lie along them and otherwise in the node's own axes (`facet_shell.solve_facet`), held at the node on
  the mid-surface itself. A static solve of a part with a node held in its own axes is CalculiX's (`part_solve.solve`); its natural
  frequencies, its buckling and its plies followed to failure are ours, as every part's are. Every support's force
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
from dataclasses import dataclass, field, replace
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
    FOLD_DEGREES,
    FacetShell,
    FacetSolution,
    Laminate,
    PlyFaces,
    about_surface,
    at_middle,
    facet_ply_faces,
    facet_pressure_loads,
    facet_strength_ratios,
    facet_traction_loads,
    recovered_curvature,
    combined_solution,
    solve_facet,
    solve_facet_many,
    tie_softening,
)
from .fields import THICK_FROM
from .free_edges import DEPTH, carried_weights, sides_of
from .part_mesh_quality import mesh_quality
from .part_pressed import said_beside, said_of_cases
from .stopwatch import timed
from .mesh import KernelError, _shear_of, _shear_profile, ply_shear_moduli, shear_stiffness_of_plies
from .part_rigid import SWINGS_SAYS, turned_by_forces, turns_key, turns_to_check
from .part_solve import (
    bonds_answer,
    one_held_own,
    pressed,
    put_otherwise,
    ASTRAY,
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
    acceleration_traction,
    astray_words,
    build_model,
    held_check,
    held_nodes,
    path_places,
    path_reading,
    probe_reading,
    set_moves,
    first_ply_failure,
    CORE_HEIGHTS,
    away_from_supports,
    core_shear_answer,
    has_core,
    wall_hot_spots,
    wall_stresses,
    hole_peaks,
    out_of_plane,
    out_of_plane_most,
    read_setup,
    refined_mesh,
    setup_ready,
    pressure_shape,
    small_features,
    solve,
    support_named,
    surface_walls,
)

CORNERS = ((-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0))  # an element's corners in its nodes' order, as natural points
CARRIED_MOST = 5.0  # a held side is carried only by weights whose sizes add to at most this: 3.5 for three middles evenly spaced
# (1.875, -1.25, 0.375), 2 for two (1.5, -0.5); a column whose middles crowd together would multiply their noise
SINGULAR = ("point force", "support end", "held joint", "held corner")  # where the model's stress has no single value, so a wall's
# lowest ratio read beside it is not known from this model (`held_edge_nodes`, ADR-0182 amendment 14): a point force, where a clamp ends beside a node
# it does not hold, where a clamped edge meets another wall, and a corner of clamped edges; a point beside more than one is named by
# the first
SOLVER = "our shell"
ELEMENT = "MITC4"
TWIN_MOVED = 0.01  # the twin check: our displacements within 1 % of CalculiX's largest on the same mesh (0.34 % on the example wing at 30 mm)
TWIN_STRESS = 0.05  # and the 95th percentile of the ply stresses' difference, away from features, within 5 % of its largest (1.6 % there)
TWIN_BONDED_MOVED = 0.03  # with walls bonded on (ADR-0204): the second solver ties their faces, not their mid-surfaces by a rigid offset,
# and its pair bends softer: a strip doubled along its length, its tip 2.0 % past ours and 1.9 % past the stack as solid layers
# (ours 0.7 % short of those, as the one shell of the stack is); a doubler over the middle, 1.6 % (2026-12-08)
ONE_HELD_TWIN = ("its edges held free in their plane along no axis of the drawing are held at its shells' faces, where they take a share "
                 "of the load in the wall's plane, so it would solve another part")  # ADR-0169 amendment 18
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
    moments: dict[str, np.ndarray] = field(default_factory=dict)  # an edge moment's id -> its total couple, N m (ADR-0193 am. 3)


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
    sections = tuple(section_of(stack, stated, region.offset_m) for stack, stated, region in zip(plies, moduli, setup.regions, strict=True))
    zero = np.array([region.zero for region in setup.regions])[model.region_of]
    shell = FacetShell(nodes=mesh.nodes[:corners], elements=np.ascontiguousarray(mesh.elements[:, :4]), section_of=model.region_of,
                       sections=sections, reference=zero, drilling=drilling)
    return OurShell(shell=shell, plies=plies, corners=corners)


def section_of(plies: list[EnginePly], moduli: list[tuple[float, float]] | None = None, offset: float = 0.0) -> Laminate:
    """A region's laminate: A, B and D from the engine, H from the plies' equilibrium with each ply's G13 and G23 (`moduli`, as
    `part_solve.out_of_plane` gives them: the setup's own material's when it states them, ADR-0168 amendment 3), and without them
    G13 = G12 and G23 = E2 / 3, the rule the part flow writes for CalculiX (ADR-0090). About the drawn surface, which the plies'
    middle lies `offset` from along the normal out of side A (`facet_shell.about_surface`, ADR-0169 amendment 15)."""
    A, B, D = about_surface(*abd_matrices(plies), offset)
    moduli = moduli or [(ply.material.G12, ply.material.E2 / 3.0) for ply in plies]
    stiffness = [ply_shear_moduli(stated, ply.angle_deg) for ply, stated in zip(plies, moduli, strict=True)]
    return Laminate(A=A, B=B, D=D, H=shear_stiffness_of_plies(plies, stiffness), offset=offset)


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
            on = pressed(model, load)
            chosen = np.flatnonzero(on)
            shape = pressure_shape(model.mesh, load, on)
            # a sine (ADR-0169 amendment 9) or a line (amendment 12): each element carries the shape's mean over it
            means = np.ones(chosen.size) if shape is None else element_means(model.mesh.nodes[shell.elements[chosen]], shape)
            if load.acts is not None:  # along its direction, per the area seen along it (ADR-0169 amendment 12): a force per area
                traction = np.zeros((shell.element_count, 3))
                traction[chosen] = (load.pressure_Pa * means * np.abs(model.normals[chosen] @ load.acts))[:, None] * load.acts[None, :]
                put = facet_traction_loads(shell, traction)[:, :3]
            else:
                signed = np.zeros(shell.element_count)
                signed[chosen] = (load.pressure_Pa if load.pushes_on == "side_a" else -load.pressure_Pa) * means  # positive against the normal
                pressure += signed
                put = facet_pressure_loads(shell, signed)[:, :3]
        if load.kind != "pressure" or load.acts is not None:
            forces[:, :3] += put
        nodal += put
        by_load[load.id] = put.sum(axis=0)
    return OurLoads(forces=forces, pressure=pressure, nodal=nodal, by_load=by_load, points=points, moments=moments)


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


def wall_sides(shell: FacetShell, wall_of: np.ndarray) -> np.ndarray:
    """Each wall's own edge: the element sides, (k, 3) its two nodes sorted and the wall's index (`np.unique` of `wall_of`), that no
    other element of the same wall shares. A wall's edge where another wall joins it along the edge (a rib along a skin's root) is
    still its own edge, as a hole's or a free one is."""
    walls = np.unique(wall_of, return_inverse=True)[1].ravel()
    sides = np.sort(np.stack([shell.elements, np.roll(shell.elements, -1, axis=1)], axis=2).reshape(-1, 2), axis=1)
    keyed, counts = np.unique(np.column_stack([sides, np.repeat(walls, shell.elements.shape[1])]), axis=0, return_counts=True)
    return keyed[counts == 1]


def held_edge_nodes(model: PartModel, setup: Setup, shell: FacetShell, held: dict[tuple[int, int], float],
                    points: dict[str, Placed]) -> tuple[np.ndarray, np.ndarray]:
    """The clamped nodes read at the edge as a free edge is read (`held_edge_faces`), and the nodes where the model's stress has no
    single value (ADR-0182 amendment 14, theory Section 20.5). A node on a wall's own edge (`wall_sides`) that holds all six
    freedoms, on a clamped edge, is read there: the moment across a clamped edge peaks at it, and a Gauss point a fifth of an element in
    reads it low. It is not read, and is singular, where the clamp ends beside a node of the wall's edge that is not clamped ("support
    end"), where another wall meets the clamped edge at the node and does not run along it, as a spar meets a skin's root ("held
    joint"), and where clamped edges meet at a corner, their tangents turning more than `FOLD_DEGREES` ("held corner"); the corners of
    the element a point force goes on are singular too ("point force"). Answers `read`, (node_count,) bool, and `singular`,
    (node_count,) the index into `SINGULAR` (the first that applies), -1 elsewhere."""
    count = shell.node_count
    freedoms = np.zeros((count, DOFS), dtype=bool)
    for node, dof in held:
        freedoms[node, dof] = True
    clamped = freedoms.all(axis=1)
    edge = wall_sides(shell, model.wall_of)
    walls = np.unique(model.wall_of, return_inverse=True)[1].ravel()
    every = {tuple(side) for side in np.column_stack([np.sort(np.stack([shell.elements, np.roll(shell.elements, -1, axis=1)], axis=2)
                                                                      .reshape(-1, 2), axis=1), np.repeat(walls, 4)]).tolist()}
    touching: dict[int, set[int]] = {}
    for element, wall in enumerate(walls.tolist()):
        for node in shell.elements[element].tolist():
            touching.setdefault(node, set()).add(wall)
    at = np.zeros(count, dtype=bool)
    ends = np.zeros(count, dtype=bool)
    joint = np.zeros(count, dtype=bool)
    along: dict[tuple[int, int], list[int]] = {}  # (node, wall) -> the nodes beside it along that wall's edge
    for a, b, wall in edge.tolist():
        along.setdefault((a, wall), []).append(b)
        along.setdefault((b, wall), []).append(a)
    for (node, wall), beside in along.items():
        if not clamped[node]:
            continue
        at[node] = True
        sides = [(min(node, m), max(node, m)) for m in beside]
        others = touching[node] - {wall}
        loose = [side for side, m in zip(sides, beside) if not clamped[m]]  # the wall's edge runs on unclamped: a joint, or free
        ends[node] |= any(not any((*side, other) in every for other in others) for side in loose)
        joint[node] |= any(not all((*side, other) in every for side in sides) for other in others)
    into: dict[int, list[np.ndarray]] = {}  # a node where a clamped edge ends -> each such edge's tangent into it there
    nodes_m = model.mesh.nodes
    for pair in sorted({pair for support in setup.supports if support.holds == "clamped" for pair in support.on}):
        segments = model.edge_lines[pair]
        at_ends, times = np.unique(segments[:, [0, 2]], return_counts=True)
        for node in at_ends[times == 1].tolist():
            row, end = map(int, np.argwhere(segments[:, [0, 2]] == node)[0])
            p0, pm, p2 = nodes_m[segments[row]]
            tangent = -3 * p0 + 4 * pm - p2 if end == 0 else -p0 + 4 * pm - 3 * p2
            into.setdefault(node, []).append(tangent / np.linalg.norm(tangent))

    def turns(node: int) -> bool:
        tangents = into.get(node, [])
        if len(tangents) != 2:
            return bool(tangents)
        return math.degrees(math.acos(float(np.clip(-tangents[0] @ tangents[1], -1.0, 1.0)))) > FOLD_DEGREES

    corner = np.zeros(count, dtype=bool)
    corner[[node for node in np.flatnonzero(at & ~ends & ~joint).tolist() if turns(node)]] = True
    forced = np.zeros(count, dtype=bool)
    for placed in points.values():
        forced[shell.elements[placed.element]] = True
    singular = np.full(count, -1, dtype=np.int64)
    for kind, nodes in reversed(list(zip(range(len(SINGULAR)), (forced, ends, joint, corner)))):
        singular[nodes] = kind
    return at & (singular < 0), singular


def held_weights(depths: np.ndarray) -> np.ndarray | None:
    """The weights that carry a held side's state from the element middles at these depths behind it, in order, by the polynomial
    through them (`free_edges.carried_weights`), on the first of them that pass the guard: each middle a step of at least the first's
    depth further in than the one before, and the weights' sizes adding to at most `CARRIED_MOST`. On a free mesh a column can bend:
    the example wing's skin at 30 mm has middles 11.96, 29.02 and 29.15 mm in, whose quadratic has weights 2.9, -151.9 and 150.0 and
    multiplies the middles' differences a hundredfold; its first two carry a straight line. None where fewer than two pass."""
    depths = np.asarray(depths, dtype=float)
    while len(depths) > 1:
        weights = carried_weights(depths)
        if weights is not None and np.all(np.diff(depths) >= depths[0]) and np.abs(weights).sum() <= CARRIED_MOST:
            return weights
        depths = depths[:-1]
    return None


@dataclass(frozen=True)
class HeldStates:
    """The state carried to the middle of each element side read on a clamped edge (`held_edge_states`), in its element's axes."""

    element: np.ndarray  # (k,) the side's element
    side: np.ndarray  # (k,) the side, from the element's corner `side` to the next
    node: np.ndarray  # (k,) its first node
    middle: np.ndarray  # (k, 3), m
    strain: np.ndarray  # (k, 3) eps_x, eps_y, gamma_xy
    curvature: np.ndarray  # (k, 3) kappa_x, kappa_y, kappa_xy, 1/m


def held_edge_states(solution: FacetSolution, read: np.ndarray, singular: np.ndarray, wall_of: np.ndarray) -> HeldStates:
    """The membrane strain and the curvature at the middle of each element side on a clamped edge, both its nodes read there
    (`held_edge_nodes`): carried to the side from the middles of the column of elements behind it, the element and
    the two across each one's opposite side, by the quadratic through them at their distances from the side, the plate's reading of a
    held edge and of a free one (`free_edges.carried_weights`, ADR-0085 amendment 2, ADR-0108 amendment 7; ADR-0182 amendment 14,
    theory Section 20.5). Each middle's state is turned into the first element's axes. A column ends at an element beside a node
    where the stress has no single value, of another laminate or another wall; two elements carry a straight line, one none. The
    middle is where the bilinear element reads its strain best, so the quadratic closes on a clamped edge's moment, which peaks there
    and falls within a fraction of the span, at second order. A column whose middles do not step at least the first's depth
    further in each, or whose weights' sizes add to more than `CARRIED_MOST`, is cut short (`held_weights`)."""
    shell, frames = solution.shell, solution.frames
    corners = shell.elements
    sides = sides_of(corners)
    beside = (np.asarray(singular) >= 0)[corners].any(axis=1)
    section_of = np.asarray(shell.section_of)

    def carried_column(e: int, j: int, a: int, b: int):
        """The side's element, side, first node, middle, the column's weights and the column, or None where it cannot be carried."""
        column, here, entry = [e], e, j
        while len(column) < DEPTH:  # across the side opposite the one entered by, to the element that shares it
            p, q = int(corners[here, (entry + 2) % 4]), int(corners[here, (entry + 3) % 4])
            across = [(f, k) for f, k in sides[(p, q) if p < q else (q, p)] if f != here]
            if len(across) != 1:
                break
            here, entry = across[0]
            if beside[here] or section_of[here] != section_of[e] or wall_of[here] != wall_of[e] or here in column:
                break
            column.append(here)
        middle = (shell.nodes[a] + shell.nodes[b]) / 2
        inward = np.cross(frames.rotation[e, 2], shell.nodes[b] - shell.nodes[a])
        inward = inward / np.linalg.norm(inward)
        if inward @ (frames.centre[e] - middle) < 0:
            inward = -inward
        weights = held_weights((frames.centre[column] - middle) @ inward)
        return None if weights is None else (e, j, a, middle, weights, column[:len(weights)])

    found = []  # (element, side, first node, middle, weights, column)
    for pairs in sides.values():
        for e, j in pairs:  # a side on its wall's own edge: no other element of the wall shares it
            a, b = int(corners[e, j]), int(corners[e, (j + 1) % 4])
            if read[a] and read[b] and not beside[e] and [wall_of[f] for f, _ in pairs].count(wall_of[e]) == 1:
                found.append(carried_column(e, j, a, b))
    found = [f for f in found if f is not None]
    if not found:
        return HeldStates(*(np.zeros(0, dtype=np.int64) for _ in range(3)), *(np.zeros((0, 3)) for _ in range(3)))

    def turned(values: np.ndarray, column: list[int], into: int) -> np.ndarray:
        """Strains or curvatures (k, 3), the shear an engineering one, of the column's elements in their axes, in element `into`'s."""
        tensors = np.stack([[[v[0], v[2] / 2], [v[2] / 2, v[1]]] for v in values])
        turn = frames.rotation[into, :2] @ np.transpose(frames.rotation[column, :2], (0, 2, 1))  # (k, 2, 2)
        out = turn @ tensors @ np.transpose(turn, (0, 2, 1))
        return np.column_stack([out[:, 0, 0], out[:, 1, 1], 2 * out[:, 0, 1]])

    return HeldStates(element=np.array([f[0] for f in found]), side=np.array([f[1] for f in found]), node=np.array([f[2] for f in found]),
                      middle=np.array([f[3] for f in found]),
                      strain=np.array([f[4] @ turned(solution.strain[f[5]], f[5], f[0]) for f in found]),
                      curvature=np.array([f[4] @ turned(solution.curvature[f[5]], f[5], f[0]) for f in found]))


def held_edge_faces(solution: FacetSolution, plies, read: np.ndarray, singular: np.ndarray, wall_of: np.ndarray
                    ) -> tuple[PlyFaces, np.ndarray]:
    """Every ply face's stress at the middle of each element side on a clamped edge, from the state carried there
    (`held_edge_states`) through the engine's plies. Answers the faces, one row a side, laminate, ply and face (`point` the side, from
    its element's corner `point` to the next), and each row's first node."""
    held = held_edge_states(solution, read, singular, wall_of)
    if not held.element.size:
        return (PlyFaces(*(np.zeros(0, dtype=np.int64) for _ in range(4)), np.zeros(0), np.zeros((0, 3)), np.zeros((0, 3))),
                np.zeros(0, dtype=np.int64))
    frames, section_of = solution.frames, np.asarray(solution.shell.section_of)
    element, strain, curvature = held.element, held.strain, held.curvature
    rows = []
    for s, stack in enumerate(plies):
        members = np.flatnonzero(section_of[element] == s)
        if not members.size:
            continue
        stack = list(stack)
        count = len(stack)
        offset = solution.shell.sections[s].offset  # the plies' middle from the drawn surface (ADR-0169 amendment 15)
        _, _, _, stress_12 = ply_surface_arrays(stack, at_middle(strain[members], curvature[members], offset), curvature[members])
        z = ply_interfaces(stack)
        ply = np.tile(np.repeat(np.arange(count), 2), members.size)
        face = np.tile([0, 1], members.size * count)
        height = z[ply + face]
        each = np.repeat(members, count * 2)
        rows.append((element[each], held.side[each], ply, face, height,
                     held.middle[each] + (height + offset)[:, None] * frames.rotation[element[each], 2], stress_12.reshape(-1, 3),
                     held.node[each]))
    columns = [np.concatenate(column) for column in zip(*rows)]
    return PlyFaces(*columns[:7]), columns[7]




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
        _, _, _, stress_12 = ply_surface_arrays(stack, at_middle(state[:, :3], state[:, 3:], laminate.offset), state[:, 3:])
        z = ply_interfaces(stack)
        ply = np.tile(np.repeat(np.arange(count), 2), members.size)
        face = np.tile([0, 1], members.size * count)
        height = z[ply + face]
        each = np.repeat(members, count * 2)
        rows.append((element[each], (index % 4)[each], ply, face, height, middle[each] + (height + laminate.offset)[:, None] * normal[each],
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


def our_holds(model: PartModel, setup: Setup, ours: OurShell
              ) -> tuple[dict[str, np.ndarray], dict[tuple[int, int], float], dict[int, np.ndarray]]:
    """Each support's corner nodes (a node on two supports' edges counted with the first that lists it, as `part_solve.held_nodes`
    counts it), every held freedom, at zero or at the value a moving support sets: a clamped node's six, a pinned node's three
    translations, a node held in chosen freedoms or on a symmetry plane those (ADR-0193), a simply supported node's two displacements
    and one turning (ADR-0169 amendment 8), or its one displacement and one turning when it is free in its plane (amendment 18), every
    support at a node together; and the nodes held in their own axes, node -> (3, 3) its axes as rows, where those directions lie
    along no axis of the part (`facet_shell.solve_facet` holds such a node's freedoms along them). A moved support's nodes are held
    along the part's axes (`part_solve.held_nodes`)."""
    owned, holds = held_nodes(model, setup)
    owned = {key: nodes[nodes < ours.corners] for key, nodes in owned.items()}
    held, axes = {}, {}
    for node, hold in holds.items():
        if node >= ours.corners:
            continue
        if hold.axes is not None:
            axes[int(node)] = np.asarray(hold.axes, dtype=float)
        held.update({(int(node), f - 1): 0.0 for f in hold.freedoms})
    for support in setup.supports:  # a support that moves its edges sets its held translations there (ADR-0193 amendment 2)
        if support.moves_m is not None:
            for n in owned[support.id]:
                for d in range(3):
                    if d in support.freedoms and support.moves_m[d] != 0.0:
                        held[(int(n), d)] = float(support.moves_m[d])
    return owned, held, axes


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
    return solve_model_kept(model, stated, part_map, stage, began, drilling)[0]


def solve_model_kept(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float,
                     drilling: float | None = None
                     ) -> tuple[Solved, FacetSolution, dict[tuple[int, int], float], dict[int, np.ndarray]]:
    """`solve_model`, keeping our shell's solution, the freedoms it held and the nodes it held in their own axes, which a buckling
    analysis reads on (ADR-0202 amendment 1)."""
    ours = our_shell(model, stated, drilling)
    loads = our_loads(model, stated, ours)
    # a part whose supports' moves act on a free turn in a way only its solved forces can tell is held for this solve, and its
    # answer stands only if those forces bear it out (ADR-0169 amendment 22)
    to_check = turns_to_check(model, stated)
    if to_check is not None and (np.any(loads.pressure) or loads.moments):
        to_check = None  # a pressure follows the wall as it turns and a moment's work in a turn is not a force's: not judged, refused
    model.turns_stay = None if to_check is None else (turns_key(stated), *to_check)
    try:
        owned, held, axes = our_holds(model, stated, ours)
        probes = {probe.id: _placed(model, stated, probe.wall, probe.at_m, f"Probe {probe.id}'s point") for probe in stated.probes}
        path_places(model, stated)  # a path that misses its wall is refused before the solve runs
        stage("solve")
        solving = time.perf_counter()
        try:
            solution = solve_facet(ours.shell, held, loads.forces, pressure=loads.pressure, ties=model.ties, glued=model.glued, axes=axes)
        except KernelError as exc:
            raise solve_refusal(exc) from exc
        if to_check is not None and turned_by_forces(ours.shell.nodes - to_check[1], solution.reaction[:, :3] + loads.nodal, to_check[0]):
            raise PartSolveRefused(SWINGS_SAYS)
    except Exception:
        model.turns_stay = None
        raise
    seconds = time.perf_counter() - solving
    stage("read")
    return read_kept(model, stated, part_map, ours, loads, owned, solution, probes, seconds, began), solution, held, axes


def read_kept(model: PartModel, stated: Setup, part_map: dict, ours: OurShell, loads: OurLoads, owned: dict[str, np.ndarray],
              solution: FacetSolution, probes: dict, seconds: float, began: float) -> Solved:
    """Our shell's solution read into the part flow's solve, kept whole (`solve_model_kept`'s `read` stage)."""
    with timed("read_answer_s"):
        answer, displacements, points, edges = read_our_answer(model, stated, part_map, ours, loads, owned, solution, probes)
    checks = answer["checks"]  # after the mesh check, before the holes' (which their study puts last)
    checks.insert(next((i + 1 for i, c in enumerate(checks) if c["name"] == MESH_CHECK), len(checks)), curved_walls_check(model, solution))
    answer["solver"] = {"name": SOLVER, "version": __version__, "seconds": round(seconds, 3)}
    answer["seconds"] = round(time.perf_counter() - began, 3)
    nodal = np.zeros(model.mesh.nodes.shape)
    nodal[: ours.corners] = loads.nodal
    share, wall_shares = shear_shares(model, solution)
    said_beside(answer, model, stated, points)  # a pushed wall whose buckling this answer does not check (ADR-0202 amendment 5)
    couples = None
    if loads.moments:  # an edge moment's couples, for the input files (ADR-0193 amendment 3)
        couples = np.zeros(model.mesh.nodes.shape)
        couples[: ours.corners] = loads.forces[:, 3:]
    return Solved(model, stated, Applied(nodal, loads.by_load, loads.points, couples, loads.moments), displacements, points, answer, share,
                  wall_shares, edges, facet=solution)


def solve_model_cases(model: PartModel, stated: Setup, part_map: dict, stage: Callable[[str], None], began: float,
                      drilling: float | None, cases: list[tuple[dict, Setup, dict[str, float]]]) -> Solved:
    """A setup's load cases on our shell (ADR-0169 amendment 13), the setup `stated` with all its loads, each case (its entry, its own
    setup read, each load's factor): a static solve is linear, so each load is solved once, at its stated size, on the stiffness
    factored once (`solve_facet_many`), and each case's solution is the loads' solutions times its factors, summed
    (`combined_solution`), and a moved support's own solution once in every case. Each case is read as its own setup is, its ratios
    from its own stresses (a ratio is not linear in the loads, but the stresses are). The governing case (`part_cases.governing`) is
    answered whole, with `governing_case` and every case's row (`part_cases.load_case_row`) as `load_cases`. The supports, and the
    holds a part free to move as a whole takes (ADR-0169 amendment 10), are those of the setup with all its loads, the same in every
    case."""
    from .part_beside import carries
    from .part_cases import governing, load_case_row

    ours = our_shell(model, stated, drilling)
    owned, held, axes = our_holds(model, stated, ours)
    probes = {probe.id: _placed(model, stated, probe.wall, probe.at_m, f"Probe {probe.id}'s point") for probe in stated.probes}
    path_places(model, stated)
    stage("solve")
    solving = time.perf_counter()
    used = [load for load in stated.loads if any(factors.get(load.id, 0.0) != 0.0 for _, _, factors in cases)]
    still = dict.fromkeys(held, 0.0)
    loadings = [(still, our_loads(model, replace(stated, loads=[load]), ours)) for load in used]
    moved = any(value != 0.0 for value in held.values())
    try:
        solutions = solve_facet_many(ours.shell, [(hold, loads.forces + facet_pressure_loads(ours.shell, loads.pressure))
                                                  for hold, loads in loadings]
                                     + ([(held, np.zeros((ours.shell.node_count, DOFS)))] if moved else []),
                                     ties=model.ties, glued=model.glued, axes=axes)
    except KernelError as exc:
        raise solve_refusal(exc) from exc
    seconds = (time.perf_counter() - solving) / len(cases)
    stage("read")
    rows, answers, kept, best = [], [], [], None
    for case, own, factors in cases:
        weights = [factors.get(load.id, 0.0) for load in used] + ([1.0] if moved else [])
        solution = combined_solution(solutions, weights)
        loads = our_loads(model, own, ours)
        solved = read_kept(model, own, part_map, ours, loads, owned, solution, probes, seconds, began)
        rows.append(load_case_row(case, solved.answer))
        answers.append(solved.answer)
        kept.append((case["id"], solution, carries(solved.answer)))
        if governing(rows) == len(rows) - 1:
            best = solved
    assert best is not None
    said_of_cases(best.answer, answers)
    best.answer["governing_case"] = rows[governing(rows)]["id"]
    best.answer["load_cases"] = rows
    return replace(best, cases=tuple(kept))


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
    feature[np.array(sorted(held_nodes(model, setup)[1]), dtype=np.int64)] = True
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


# Why the second solver's check of a part was not run where the reason is this run's and not the part's: another run of the same part may
# well have it, so such an answer is not kept for the next identical solve (`part_job`'s `repeatable`, ADR-0234)
NOT_INSTALLED, OUT_OF_TIME, SOLVER_STOPPED, NOT_SOLVED, OWN_FAULT = (
    "it is not installed where this ran", "it did not finish within its time on this mesh", "its equation solver stopped on this mesh",
    "it could not solve this mesh as the part is held", "it stopped on a fault of its own")
THIS_RUNS_OWN = frozenset({NOT_INSTALLED, OUT_OF_TIME, SOLVER_STOPPED, NOT_SOLVED, OWN_FAULT})


def twin_not_run(why: str) -> dict:
    """The twin check of an answer CalculiX could not solve again here: said with why, never as a pass (ADR-0182 amendment 4)."""
    return {"name": "twin", "passed": False, "run": False, "why": why, "says": f"a second solver could not check this answer: {why}"}


def second_solver_check(ours: Solved, step_path: Path | str, part_map: dict, setup: dict, most_elements: int | None = None,
                        ccx: str | None = None) -> dict:
    """The twin of a part our shell answers (ADR-0182 amendment 4): CalculiX's composite shell solves the answer's own mesh and setup
    (`part_solve.solve`, the model given, so nothing is meshed again) and `twin_check` compares the two. When CalculiX cannot solve it
    here, `twin_not_run` says why in words that name no tool or folder; the answer stands either way."""
    if has_core(ours.setup):
        return twin_not_run("its shells take a sandwich core's shear side by side with the faces', so the core reads far too stiff there")
    if any(region.offset_m for region in ours.setup.regions):  # ADR-0169 amendment 15
        return twin_not_run("its shells put a force on a surface drawn off the plies' middle at their middle, so it would solve another "
                            "part")
    if one_held_own(held_nodes(ours.model, ours.setup)[1]):  # ADR-0169 amendment 18
        return twin_not_run(ONE_HELD_TWIN)
    try:
        theirs = solve(step_path, part_map, setup, model=ours.model, most_elements=most_elements, ccx=ccx, shell="calculix")
    except CalculixError:  # `part_solve.solver_refusal` keeps only a solver that is not there as this error
        return twin_not_run(NOT_INSTALLED)
    except PartSolveRefused as error:
        said = str(error)
        if "did not finish" in said:
            return twin_not_run(OUT_OF_TIME)
        if "ordering the equations" in said:
            return twin_not_run(SOLVER_STOPPED)
        if "elements" in said:
            return twin_not_run("the mesh has more elements than it takes here")
        return twin_not_run(NOT_SOLVED)
    with timed("twin_compare_s"):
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
                    solution: FacetSolution, probes: dict[str, Placed]) -> tuple[dict, np.ndarray, Points, Points]:
    """The part-result from our solve (see the module), every node's displacement (m), the middle nodes' their edges' means, every
    ply face at the Gauss points in the part flow's form, and every ply face read at an edge, `point` the index of the place read."""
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

    # The stress at the free edges, a hole's among them, read at the edge itself (ADR-0182 amendment 3), and at the clamped edges
    # (amendment 14) but where the model's stress has no single value there (`held_edge_nodes`).
    acted = np.concatenate([*owned.values(), np.flatnonzero(np.abs(loads.forces).sum(axis=1) > 0)]).astype(np.int64)
    # At a hole's edge, read from the sides along it (amendment 8): the free edges elsewhere keep their corners' reading.
    corner, corner_node = edge_faces(solution, ours.plies, acted, corner_curvature)
    off_holes = np.array([hole is None for hole in hole_of(model, shell.nodes, corner_node, corner.element)], dtype=bool)
    sided, sided_node = hole_edge_faces(model, solution, ours.plies, acted)
    read, singular = held_edge_nodes(model, setup, shell, our_holds(model, setup, ours)[1], loads.points)
    carried, carried_node = held_edge_faces(solution, ours.plies, read, singular, model.wall_of)
    edge = PlyFaces(*(np.concatenate([np.asarray(getattr(corner, name))[off_holes], np.asarray(getattr(sided, name)),
                                      np.asarray(getattr(carried, name))]) for name in PlyFaces.__dataclass_fields__))
    edge_node = np.concatenate([corner_node[off_holes], sided_node, carried_node])
    edge_ratio = facet_strength_ratios(edge, solution, ours.plies, setup.criterion, setup.f12_star)
    # each place read at an edge, its faces through the thickness: a corner's node, a hole's side, a clamped side
    source = np.repeat([0, 1, 2], [int(off_holes.sum()), len(sided_node), len(carried_node)])
    place_read = np.unique(np.column_stack([source, edge.element, edge.point]), axis=0, return_inverse=True)[1].ravel()
    edge_counts = np.array([len(stack) for stack in ours.plies])[model.region_of[edge.element]]
    edges = Points(element=edge.element, ply=edge_counts - 1 - edge.ply, place=edge.place, height=edge.height, stress_12=edge.stress_12,
                   ratio=edge_ratio, point=place_read)
    edge_hole = hole_of(model, shell.nodes, edge_node, edge.element)

    named = np.where(singular >= 0, singular, len(SINGULAR))
    beside = named[shell.elements].min(axis=1)  # each element's singular node, the first named; len(SINGULAR) where none

    def where_read(rows: PlyFaces, k: int, at_edge: bool, region_index: int) -> dict:
        """A wall's lowest point in the answer's words: its ratio, ply counted from side A, angle, place, mode and where it was read."""
        region = setup.regions[region_index]
        engine_ply = int(rows.ply[k])
        side_a = len(ours.plies[region_index]) - 1 - engine_ply  # counted from side A, as the setup lists them
        lamina = ours.plies[region_index][engine_ply].material
        _, modes = scaled_strength_ratios(setup.criterion, lamina, rows.stress_12[k:k + 1], setup.f12_star)
        out = {"lowest_strength_ratio": _round(float(rows_ratio_of[id(rows)][k])), "ply": side_a + 1,
               "angle_degrees": region.plies[side_a].angle_deg, "at_mm": _mm_point(rows.place[k]), "mode": modes[0]}
        if at_edge and read[edge_node[k]]:
            out["at_held_edge"] = True
        elif at_edge:
            out["at_free_edge"] = True
            if edge_hole[k] is not None:
                out["at_hole_edge"] = edge_hole[k]
        return out

    rows_ratio_of = {id(faces): ratio, id(edge): edge_ratio}
    walls_out = []
    for wall in part_map["walls"]:
        region_index = int(model.region_of[np.flatnonzero(model.wall_of == wall["id"])[0]])
        region = setup.regions[region_index]
        entry = {"id": wall["id"], "name": wall.get("name"), "lowest_strength_ratio": None, "ply": None, "angle_degrees": None,
                 "at_mm": None, "criterion": setup.criterion, "mode": None, "region": region.id}
        lowest = None  # (ratio, faces, row, read at an edge)
        for rows, rows_ratio, at_edge in ((faces, ratio, False), (edge, edge_ratio, True)):
            chosen = np.flatnonzero(model.wall_of[rows.element] == wall["id"])
            finite = chosen[np.isfinite(rows_ratio[chosen])]
            if finite.size:
                k = int(finite[np.argmin(rows_ratio[finite])])
                if lowest is None or rows_ratio[k] < lowest[0]:
                    lowest = (float(rows_ratio[k]), rows, k, at_edge)
        if lowest is not None:
            _, rows, k, at_edge = lowest
            entry.update(where_read(rows, k, at_edge, region_index))
            kind = int(beside[rows.element[k]])
            if kind < len(SINGULAR):  # beside a point where the model's stress has no single value: kept in view and said
                node = int(shell.elements[rows.element[k]][np.argmin(named[shell.elements[rows.element[k]]])])
                meeting = sorted({str(model.wall_of[e]) for e in np.flatnonzero((shell.elements == node).any(axis=1))} - {wall["id"]})
                entry["not_known"] = {"is": SINGULAR[kind], "walls": meeting if SINGULAR[kind] == "held joint" else []}
                # the wall's lowest away from every such point, which the answer gives beside the one not known (ADR-0182
                # amendment 20): read off the elements that touch none of them
                away = None
                for rows, rows_ratio, at_edge in ((faces, ratio, False), (edge, edge_ratio, True)):
                    chosen = np.flatnonzero((model.wall_of[rows.element] == wall["id"]) & (beside[rows.element] == len(SINGULAR)))
                    finite = chosen[np.isfinite(rows_ratio[chosen])]
                    if finite.size:
                        j = int(finite[np.argmin(rows_ratio[finite])])
                        if away is None or rows_ratio[j] < away[0]:
                            away = (float(rows_ratio[j]), rows, j, at_edge)
                entry["away"] = where_read(away[1], away[2], away[3], region_index) if away is not None else None
        walls_out.append(entry)
    unrated = sorted({ply_.material for region in setup.regions for ply_ in region.plies if ply_.lamina.strengths is None and not ply_.core})

    size_u = np.linalg.norm(u, axis=1)
    worst = int(np.argmax(size_u))
    first = int(np.flatnonzero((mesh.elements == worst).any(axis=1))[0])
    supports_out, checks = our_reactions(model, setup, ours, loads, owned, solution)
    wall_hot_spots(model, setup, points, walls_out)
    wall_stresses(model, setup, part_map, [(points, None), (edges, np.asarray(edge_hole, dtype=object))], walls_out)
    checks.append(small_features(model, part_map, walls_out))
    stated = held_nodes(model, setup, whole=False)
    whole = held_check(model, setup, stated[1], set_moves(setup, stated[0]))  # held as a whole, and where (ADR-0169 am. 10, 20)
    if whole is not None:
        checks.append(whole)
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
                         "vector_mm": _mm_point(u[worst]), "out_of_plane": out_of_plane_most(mesh.nodes, mesh.elements, u, model.wall_of)},
        "walls": walls_out,
        **layer_answers(bonds_answer(model), model, setup, ours, solution),
        **({"core_shear": core_shear_answer(model, setup, part_map, our_core_shear(model, setup, ours, solution, away_from_supports(model, setup) & (beside == len(SINGULAR))))}
           if has_core(setup) else {}),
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
    return answer, u, points, edges


def our_core_shear(model: PartModel, setup: Setup, ours: OurShell, solution: FacetSolution, away: np.ndarray | None = None) -> dict[str, tuple]:
    """Each cored wall's largest transverse shear in a core layer (ADR-0169 amendment 14): in every element, its shear forces through the
    plies' equilibrium (`mesh.shear_through_thickness`, as a probe reads it) at `CORE_HEIGHTS` of each core layer, the resultant
    sqrt(tau_xz^2 + tau_yz^2) the same in any axes of the wall's plane; with its core ply, counted from side A from 0, and the element's
    middle; then the same over the elements `away` marks (None where it marks none on the wall). A free face carries none."""
    shell = ours.shell
    middles = shell.nodes[shell.elements].mean(axis=1)
    best: dict[str, tuple[float, int, np.ndarray]] = {}
    for r, region in enumerate(setup.regions):
        count = len(region.plies)
        cores = [k for k, ply in enumerate(region.plies) if ply.core]
        mine = np.flatnonzero(model.region_of == r)
        if not cores or not mine.size:
            continue
        profile = _shear_profile(ours.plies[r])
        forces = solution.shear_force[mine]  # (n, 2) N/m
        largest, which = np.zeros(mine.size), np.zeros(mine.size, dtype=int)
        for k in cores:
            j = count - 1 - k  # the engine's ply, side B first
            for t in CORE_HEIGHTS:
                if (j == 0 and t == 0.0) or (j == count - 1 and t == 1.0):
                    continue
                size = np.linalg.norm(forces @ _shear_of(profile[j][2](t)).T, axis=1)
                higher = size > largest
                largest[higher], which[higher] = size[higher], k
        for wall in np.unique(model.wall_of[mine]).tolist():
            on = np.flatnonzero(model.wall_of[mine] == wall)
            i = int(on[np.argmax(largest[on])])
            far = on[away[mine[on]]] if away is not None else on[:0]
            j = int(far[np.argmax(largest[far])]) if far.size else None
            best[wall] = (float(largest[i]), int(which[i]), middles[mine[i]],
                          None if j is None else (float(largest[j]), int(which[j]), middles[mine[j]]))
    return best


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
    lost = put_otherwise(setup, loads.nodal, loads.by_load) / max(force_scale, 1e-300)
    checks = [
        {"name": "equilibrium", "passed": bool(balance <= BALANCE and lost <= ASTRAY),
         "says": f"the supports' reactions balance the applied loads to {balance:.1e} of the forces added up" + astray_words(lost)},
        {"name": "moment equilibrium", "passed": bool(turn <= BALANCE),
         "says": f"the supports' moments balance the loads' moments about the part's middle to {turn:.1e} of the moments added up"},
    ]
    return out, checks

