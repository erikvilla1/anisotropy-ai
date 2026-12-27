"""What the studio's viewer shows after a solve (ADR-0051, faces and bending since ADR-0053): every field of the solution and a summary of
its extremes, as one JSON-ready dict in the deck's units.

The fields are the kernel's and the engine's (`kernel.solve_deck`, `recovery.element_ply_states`, `recovery.strength_ratios`): nodal
displacement and reaction; per element the membrane strain, the section forces, every ply's stress and strain in material and laminate
axes, the ply von Mises stress, and per criterion every ply's strength ratio R and failure index 1/R. A shell solve adds the deflection w
and the rotations at the nodes, the curvature, the moments and the transverse shear forces per element, and keeps both faces of every ply
(`mesh.faces` names them; a membrane solve has one value per ply and `faces` is null). The browser draws them and computes nothing.
Smooth contours need one value per node, so the mean over the elements that share a node is written here too, under `nodal.averages`,
and labelled a display average: the element values are the result. An element clamped inside a grip (every corner held by it,
`mesh.held_elements`) moves as one body, so its zero strain and stress are the clamp's, not a result: it is left out of the averages
and of the ranges of every field derived from the strain, so a tab line keeps its step instead of a ramp the model does not have, and a
node only such elements touch has no average (ADR-0063 amendment 4). `ranges` holds the smallest and largest value of every field the
viewer can show, element values and display averages apart, per ply and face where the field is per ply, so the legend's ends are
written here and the browser derives none (ADR-0063).

The summary names the applied loading, the reaction that balances it, the largest displacement, the largest ply stresses, and per
criterion the first ply to fail, with its element, ply, face, mode and place in the words the coupon document uses (`report.fpf_place`).
It also names, per criterion, the first ply to fail in the gauge section alone (`gauge_failures`), the number a test is compared with.
The gauge section is read where the mesh does not set the value (ADR-0108, `gauge_reading`): the deck's `Gauge` elements whose centroid
is at least a quarter of the coupon's width from each tab line, since the corner where a tab line meets a free edge has a stress that
grows without limit as the mesh is refined. The stand-off and the elements read are written with the fields, so no reader derives them.
A plate has no grips and no gauge section: its answer is read over the whole model (ADR-0108 amendment 6). Each of its first failures and
ply peaks says whether its element has a node the supports hold (`touches_held`), where the stress changes as the mesh is refined,
and, on a plate loaded in its plane (`loaded_in_plane`), whether that node is where a held edge meets a free one (`at_held_corner`:
an end of `held_runs`, or a convex corner of a region held inside it, `held_region_corners`), where the stress has no single value,
so the number the element reads depends on the mesh. Such a plate's mesh lists both sets of elements (`mesh.touching_held`,
`mesh.at_held_corners`), written for a plate without grips alone, so a reader tells it from a coupon by that mark and never takes the
plate's Grip- node sets for grips.
Every number comes from the solve; a non-finite one is refused.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import numpy as np

from anisotropy_engine.failure import CRITERIA
from anisotropy_engine.laminate import ply_interfaces
from anisotropy_engine.response import Loads, midplane_response, ply_surface_arrays, ply_surfaces

from .cases import element_name
from .mesh import KernelError, section_shear_spread
from .model import Deck, all_boundaries, node_name, resolve_elements, resolve_nodes
from .quality import QualityField, quality_summary
from .free_edges import EdgeStates, edge_states, held_states, line_states, merged
from .recovery import (FACES, TRANSVERSE_SHEAR, FailureField, PlyField, at_edges, deck_f12_star, element_ply_states, laminate_stress, ply_invariants, ply_mises,
                       ply_ratio_per_ply, strength_ratios, transverse_shear_stresses)
from .report import PLATE_EDGES, edge_widths, fpf_place, gauge_element, gripped_groups, held_nodes, plate_without_grips
from .results import ShellSolution, Solution
from .test_quantities import MethodInputs, method_summary
from .units import UNIT_LABEL, from_si
from .working import working_of

MODES = ("longitudinal tension", "longitudinal compression", "transverse tension", "transverse compression", "in-plane shear", "interactive",
         "none")  # the engine's governing modes; "none" is an unstressed ply, whose ratio is infinite
STRESS_NAMES = ("S11", "S22", "S12")  # the material-axis stress components, as the team's CAE exports name them
# each ply's stress in the laminate axes x and y beside its fibre axes (ADR-0066 amendment 3), by the names Ansys gives them: in-plane,
# and a shell's shear through the thickness
LAMINATE_STRESS_NAMES = ("SX", "SY", "SXY")
LAMINATE_SHEAR_NAMES = ("SXZ", "SYZ")
DIGITS = 9  # significant digits written for the arrays; the summary keeps full precision
SENSE = {2: ("in tension", "in compression"), 3: ("lifting the coupon", "pressing the coupon down")}  # by the sign of the reaction, positive first
GAUGE_STAND_OFF = 0.25  # of the smaller of the coupon's width and its gauge length: how far from a tab line the gauge section is read (ADR-0108)
SUPPORT_SENSE = {1: ("pushing along +x", "pushing along -x"), 2: ("pushing along +y", "pushing along -y"), 3: ("pushing the plate up", "holding the plate down")}


def rounded(values: np.ndarray) -> list:
    """An array as nested lists of floats at DIGITS significant digits; a value JSON cannot carry becomes None: NaN at a node no element
    touches, an infinite strength ratio in an unstressed ply."""
    flat = np.asarray(values, dtype=float).reshape(-1)
    out = [None if not np.isfinite(v) else float(f"{v:.{DIGITS}g}") for v in flat]
    return np.asarray(out, dtype=object).reshape(np.shape(values)).tolist()


def span(values: np.ndarray) -> list:
    """The smallest and largest finite entry of an array, at DIGITS significant digits, so each end equals the array's own extreme as
    written; [None, None] when no entry is finite (a nodal average at a node no element touches)."""
    flat = np.asarray(values, dtype=float).reshape(-1)
    finite = flat[np.isfinite(flat)]
    return rounded(np.array([finite.min(), finite.max()])) if finite.size else [None, None]


def per_ply_spans(values: np.ndarray) -> list:
    """`span` of each ply's values in an array shaped (count, plies[, faces]): a [min, max] per ply, or per ply and face."""
    values = np.asarray(values, dtype=float)
    if values.ndim == 3:
        return [[span(values[:, k, f]) for f in range(values.shape[2])] for k in range(values.shape[1])]
    return [span(values[:, k]) for k in range(values.shape[1])]


def nodal_averages(connectivity: np.ndarray, node_count: int, element_values: np.ndarray, skip: np.ndarray | None = None) -> np.ndarray:
    """The mean over the elements that share each corner node, for display; NaN at a node no element touches. `skip` marks elements
    left out (those clamped inside a grip): a node only they touch is NaN too."""
    values = np.asarray(element_values, dtype=float)
    corners = np.asarray(connectivity)[:, :4]
    if skip is not None and np.any(skip):
        keep = ~np.asarray(skip, dtype=bool)
        values, corners = values[keep], corners[keep]
    totals = np.zeros((node_count, *values.shape[1:]))
    counts = np.zeros(node_count)
    for k in range(4):
        np.add.at(totals, corners[:, k], values)
        np.add.at(counts, corners[:, k], 1.0)
    with np.errstate(invalid="ignore", divide="ignore"):
        return totals / counts.reshape((node_count,) + (1,) * (values.ndim - 1))


def _finite(name: str, values: np.ndarray) -> np.ndarray:
    values = np.asarray(values, dtype=float)
    if not np.all(np.isfinite(values)):
        raise KernelError(f"{name} holds a non-finite value; the solve is not usable")
    return values


def polygon_areas(xy: np.ndarray, corners: np.ndarray) -> np.ndarray:
    """The area of every quadrilateral by the shoelace formula."""
    x, y = xy[corners, 0], xy[corners, 1]
    return 0.5 * np.abs(np.sum(x * np.roll(y, -1, axis=1) - y * np.roll(x, -1, axis=1), axis=1))


def applied_forces(deck: Deck, solution: Solution) -> np.ndarray:
    """The external forces along x, y, z the deck applies, SI: concentrated loads on dofs 1 to 3 and the total of every pressure."""
    mesh = solution.mesh
    total = np.zeros(3)
    for step in deck.steps:
        for load in step.cloads:
            if load.dof <= 3:
                total[load.dof - 1] += load.value * len(resolve_nodes(deck, load.target, load.line))
        for dload in step.dloads:
            elements = [mesh.element(key) for key in resolve_elements(deck, dload.target, dload.line)]
            total[2] += -dload.value * polygon_areas(mesh.xy, mesh.connectivity[elements, :4]).sum()
    return total


def applied_loading(deck: Deck, solution: Solution) -> dict[str, Any]:
    """What the deck applies, SI, and where its reaction is read: a prescribed pull between the grips or a load along the coupon (dof 2);
    for a shell solve a prescribed deflection at the loading nose, a load along z or a pressure (dof 3)."""
    mesh = solution.mesh
    if isinstance(solution, ShellSolution):
        nose: dict[int, float] = {}
        for boundary in all_boundaries(deck):
            if boundary.dof_first <= 3 <= boundary.dof_last and boundary.value != 0.0:
                for key in resolve_nodes(deck, boundary.target, boundary.line):
                    nose[mesh.node(key)] = boundary.value
        if nose:
            values = sorted(set(nose.values()))
            return {"control": "displacement", "value": values[0] if len(values) == 1 else float(np.mean(values)), "dof": 3, "set": "the loading nose",
                    "nodes": sorted(nose), "direction": "along z, down onto the coupon" if values[0] < 0 else "along z, up"}
        forces = applied_forces(deck, solution)
        if any(step.dloads for step in deck.steps):
            # one pressure, or one per element where it varies over the plate (ADR-0054 amendment 2): then the largest is the value read
            pressures = [load.value for step in deck.steps for load in step.dloads]
            pressure = max(pressures, key=abs)
            varies = len(set(pressures)) > 1
            where = "on the plate, varying from element to element, largest here," if varies else "on the whole plate,"
            way = "pressing it down (along -z)" if pressure > 0 else "lifting it (along +z)"
            return {"control": "pressure", "value": pressure, "dof": 3, "set": "the supports", "nodes": [i for i in range(mesh.node_count) if solution.reaction[i, 2] != 0.0],
                    "direction": f"{where} {way}", "total_force": float(forces[2]),
                    **({"varies": True} if varies else {})}
        if forces[2] != 0.0:
            return {"control": "force", "value": float(forces[2]), "dof": 3, "set": "the supports",
                    "nodes": [i for i in range(mesh.node_count) if solution.reaction[i, 2] != 0.0],
                    "direction": "along z, down onto the plate" if forces[2] < 0 else "along z, up"}
    try:
        bottom, top = gripped_groups(deck, solution)
    except KernelError:
        driven = _force_driven_grips(deck, solution)
        if driven is not None:  # a coupon pulled by a force on its top grip: the held bottom grip answers it, the coupon in tension
            held, total = driven
            return {"control": "force", "value": total, "dof": 2, "set": "the bottom grip", "nodes": sorted(held), "direction": "along the coupon"}
        # a plate loaded in its plane (ADR-0054): the loads say what is applied, every support carries the reaction
        forces = applied_forces(deck, solution)
        dof = int(np.argmax(np.abs(forces[:2]))) + 1 if np.any(forces[:2] != 0.0) else 2
        held = [i for i in range(mesh.node_count) if solution.reaction[i, dof - 1] != 0.0]
        if forces[dof - 1] != 0.0:
            return {"control": "force", "value": float(forces[dof - 1]), "dof": dof, "set": "the supports", "nodes": held,
                    "direction": f"along {'-' if forces[dof - 1] < 0 else '+'}{'xyz'[dof - 1]}"}
        moved = _moved_in_plane(deck, mesh)
        if moved is not None:
            return moved
        return {"control": "force", "value": 0.0, "dof": 2, "set": "the supports", "nodes": held, "direction": "along y"}
    pull = float(np.mean(list(top.values())) - np.mean(list(bottom.values())))
    if pull != 0.0:
        return {"control": "displacement", "value": pull, "dof": 2, "set": "the top grip", "nodes": sorted(top), "direction": "along the coupon"}
    total = float(sum(load.value for step in deck.steps for load in step.cloads if load.dof == 2))
    if total == 0.0:
        # held along y at both ends yet neither pulled nor loaded along y: a model moved along x (a coupon drawn along x, say), whose
        # answer is the moved boundary's reaction along its move, not the force its held ends take across it (ADR-0105 amendment 2)
        moved = _moved_in_plane(deck, mesh)
        if moved is not None:
            return moved
    return {"control": "force", "value": total, "dof": 2, "set": "the top grip", "nodes": sorted(top), "direction": "along the coupon"}


def _moved_in_plane(deck: Deck, mesh) -> dict[str, Any] | None:
    """A boundary that moves in the plate's plane, as what the deck applies: the first moved node's dof and value, and every moved
    node, where its reaction is read. None where no boundary moves in the plane."""
    moved = {}
    for boundary in all_boundaries(deck):
        if boundary.value != 0.0 and boundary.dof_first <= 2:
            for key in resolve_nodes(deck, boundary.target, boundary.line):
                moved[mesh.node(key)] = (boundary.dof_first, boundary.value)
    if not moved:
        return None
    dof, value = next(iter(moved.values()))
    return {"control": "displacement", "value": value, "dof": dof, "set": "the moved region", "nodes": sorted(moved),
            "direction": f"along {'-' if value < 0 else '+'}{'xyz'[dof - 1]}"}


def _force_driven_grips(deck: Deck, solution: Solution) -> tuple[dict[int, float], float] | None:
    """A coupon whose top grip is driven by a force along it through a coupling (ADR-0030 amendment 7) and whose bottom grip is held: the
    bottom grip's nodes and the total force along the coupon; None for anything else, a plate among them. Such a coupon was read as a
    plate before 2026-12-02 ("the supports, pushing along -y", and no laminate-theory column)."""
    try:
        bottom, top = gripped_groups(deck, solution, loaded=True)
    except KernelError:
        return None
    if not top or not all(math.isnan(v) for v in top.values()) or any(math.isnan(v) or v != 0.0 for v in bottom.values()):
        return None
    total = float(sum(load.value * len(resolve_nodes(deck, load.target, load.line)) for step in deck.steps for load in step.cloads if load.dof == 2))
    return (bottom, total) if total != 0.0 else None


def gauge_reading(deck: Deck, solution: Solution) -> dict[str, Any] | None:
    """Where the gauge section is read (ADR-0108), in SI: the deck's `Gauge` elements that touch no gripped node and whose centroid is
    at least `stand_off` from each tab line, the innermost row of gripped nodes at each end. The stand-off is GAUGE_STAND_OFF of the
    coupon's width, or of the gauge length when that is the smaller (`of` says which), so the middle half of a short gauge is always
    read. The corner where a tab line meets a free edge is a point where the model's stress has no finite value: an element beside it
    reads higher on every finer mesh, and a quarter width is past the zone where that sets the smallest strength ratio (the ADR's
    table). `near` holds the `Gauge` elements left out. None for a deck without that set or without grips (a plate, a bending coupon)."""
    mesh = solution.mesh
    keys = deck.elsets.get("Gauge")
    if not keys:
        return None
    try:
        bottom, top = gripped_groups(deck, solution, loaded=True)
    except KernelError:
        return None
    gripped = {i for i in (*bottom, *top) if mesh.node_keys[i][0] is not None}
    instance = [i for i in range(mesh.node_count) if mesh.node_keys[i][0] is not None]
    lo = max(float(mesh.xy[i, 1]) for i in bottom if mesh.node_keys[i][0] is not None)
    hi = min(float(mesh.xy[i, 1]) for i in top if mesh.node_keys[i][0] is not None)
    width = float(mesh.xy[instance, 0].max() - mesh.xy[instance, 0].min())
    length = hi - lo
    if length <= 0.0 or width <= 0.0:
        return None
    of = "width" if width <= length else "gauge length"
    stand_off = GAUGE_STAND_OFF * min(width, length)
    slack = 1e-6 * length  # a centroid on the line itself is read, whatever the round-off of its mean
    inside, near = [], []
    for key in keys:
        e = mesh.element(key)
        corners = mesh.connectivity[e, :4]
        y = float(mesh.xy[corners, 1].mean())
        clear = lo + stand_off - slack <= y <= hi - stand_off + slack
        (inside if clear and not gripped & set(corners.tolist()) else near).append(e)
    return {"elements": inside, "near": near, "stand_off": stand_off, "fraction": GAUGE_STAND_OFF, "of": of, "tab_lines": (lo, hi), "width": width}


def gauge_elements(deck: Deck, solution: Solution) -> list[int]:
    """The mesh indices of the elements the gauge section is read at (`gauge_reading`, ADR-0108). Empty for a deck without a `Gauge` set
    or without grips (a plate, a bending coupon)."""
    reading = gauge_reading(deck, solution)
    return reading["elements"] if reading else []


def held_runs(deck: Deck, mesh: Any) -> tuple[dict[str, dict[int, set[int]]], list[tuple[int, str]]]:
    """The held runs along a plate's four edges and where they end (ADR-0108 amendments 4 and 6). A run, per edge: the nodes that hold a
    direction in the plane (x or y, fixed or moved by a set amount) together with a neighbour along that edge, with the directions so
    held; a node held alone, as a point that stops the plate sliding, starts none. An end, as (node, edge):

    - in the middle of an edge, a node of a run whose next node along the edge does not hold a direction the run holds: a held stretch
      of the edge stops there;
    - at a corner of the plate, the node only where the run along one edge holds both x and y and the next node along the other edge
      holds neither: a clamped edge that ends at a free one. A clamped edge that meets a symmetry plane (the other edge held across
      itself) goes on clamped across the plane, an edge held in one direction that ends at a free edge is itself such a plane cut by a
      straight free edge, and two held edges that meet hold the corner together: none of the three is an end.

    `elements_at_held_corners` marks the elements at an end."""
    held: dict[int, set[int]] = {}
    for boundary in all_boundaries(deck):
        dofs = {d for d in (1, 2) if boundary.dof_first <= d <= boundary.dof_last}
        if dofs:
            for key in resolve_nodes(deck, boundary.target, boundary.line):
                held.setdefault(mesh.node(key), set()).update(dofs)
    rows: dict[str, list[int]] = {}
    for name in PLATE_EDGES:
        along = 0 if name in ("Edge-Bottom", "Edge-Top") else 1
        rows[name] = sorted({mesh.node(key) for key in deck.nsets[name]}, key=lambda i: float(mesh.xy[i, along]))
    runs: dict[str, dict[int, set[int]]] = {name: {} for name in PLATE_EDGES}
    for name, row in rows.items():
        for a, b in zip(row, row[1:]):
            both = held.get(a, set()) & held.get(b, set())
            if both:
                runs[name].setdefault(a, set()).update(both)
                runs[name].setdefault(b, set()).update(both)
    beside: dict[int, dict[str, int]] = {}  # a corner of the plate: the next node along each of the two edges that meet there
    for name, row in rows.items():
        if len(row) > 1:
            beside.setdefault(row[0], {})[name] = row[1]
            beside.setdefault(row[-1], {})[name] = row[-2]
    ends: list[tuple[int, str]] = []
    for name, row in rows.items():
        for i, node in enumerate(row):
            mine = runs[name].get(node)
            if not mine:
                continue
            others = [n for edge, n in beside.get(node, {}).items() if edge != name]
            if others:  # a corner of the plate
                if mine >= {1, 2} and not any(held.get(n) for n in others):
                    ends.append((node, name))
            elif any(mine - held.get(row[j], set()) for j in (i - 1, i + 1) if 0 <= j < len(row)):
                ends.append((node, name))
    return runs, ends


def elements_touching_grips(deck: Deck, solution: Solution) -> set[int]:
    """The mesh indices of the elements with a gripped node: the row along each tab line, the clamped edge (ADR-0066). Empty for a deck
    without grips (a plate, a bending coupon)."""
    mesh = solution.mesh
    try:
        bottom, top = gripped_groups(deck, solution, loaded=True)
    except KernelError:
        return set()
    gripped = {i for i in (*bottom, *top) if mesh.node_keys[i][0] is not None}
    return {e for e in range(mesh.element_count) if gripped & set(mesh.connectivity[e, :4].tolist())}


def elements_touching_held(deck: Deck, solution: Solution) -> set[int] | None:
    """The mesh indices of a plate's elements with a held node (`report.held_nodes`, ADR-0108 amendment 5): a clamped, pinned or
    supported edge or region, where the stress an element reads changes as the mesh is refined. None for a deck that is not a plate
    without grips: a coupon is marked at its grips (`elements_touching_grips`) and a bending coupon not at all."""
    held = held_nodes(deck, solution)
    if held is None:
        return None
    mesh = solution.mesh
    return {e for e in range(mesh.element_count) if held & set(mesh.connectivity[e, :4].tolist())}


def held_region_corners(deck: Deck, mesh: Any) -> set[int]:
    """The convex corners of a region held inside a plate (ADR-0108 amendment 6): nodes off the plate's four edges, held in its plane in
    one direction or both, where the elements held at all four corners that meet there turn through less than half a turn, as a corner
    of a held pad does (a quarter turn). The plate around such a corner is held on both sides of a wedge of three quarters of a turn,
    where the stress has no finite value, whether the pad holds x, y or both: no symmetry plane lies inside a plate. A node along a held
    region's side (half a turn), the corner where two held regions overlap (three quarters of a turn) and the rim of a held hole (no
    element held at all four corners, its stress finite) are none; the plate's own edges are read by `held_runs`."""
    held: dict[int, set[int]] = {}
    for boundary in all_boundaries(deck):
        for key in resolve_nodes(deck, boundary.target, boundary.line):
            held.setdefault(mesh.node(key), set()).update(d for d in (1, 2) if boundary.dof_first <= d <= boundary.dof_last)
    in_plane = {i for i, dofs in held.items() if dofs}
    on_edges = {mesh.node(key) for name in PLATE_EDGES for key in deck.nsets.get(name, [])}
    turn: dict[int, float] = {}  # per node, the angle the elements held at all four corners that meet there span
    for quad in mesh.connectivity[:, :4].tolist():
        if not all(i in in_plane for i in quad):
            continue
        for k, i in enumerate(quad):
            a, b = mesh.xy[quad[k - 1]] - mesh.xy[i], mesh.xy[quad[(k + 1) % 4]] - mesh.xy[i]
            turn[i] = turn.get(i, 0.0) + math.acos(max(-1.0, min(1.0, float(a @ b) / float(np.linalg.norm(a) * np.linalg.norm(b)))))
    return {i for i, angle in turn.items() if i not in on_edges and angle < math.pi * (1.0 - 1e-6)}


def loaded_in_plane(deck: Deck) -> bool:
    """Whether a plate carries a load in its plane (ADR-0108 amendment 6, fifth review S1): a force along x or y on a node that is free to
    move that way, or a support that moves the plate a set amount along x or y. It is read from the deck's loads and supports, never from
    the solve, so it is the same on every mesh. The membrane stress where a held edge ends at a free one then has no finite value, whatever
    bending is added: a strip pulled in its plane under a stray load across it keeps falling on every finer mesh. A plate loaded only out
    of its plane (a pressure, a force along z, a moment, a set move along z or a set rotation) carries none, and its stress there is finite.
    An unsymmetric layup pulled in its plane, which bends as it stretches, and a plate solved with its shape followed are read by the same
    rule: their first failure at such a point keeps falling with the mesh too."""
    held: set[tuple[Any, int]] = set()
    for boundary in all_boundaries(deck):
        for dof in range(max(boundary.dof_first, 1), min(boundary.dof_last, 2) + 1):
            if boundary.value != 0.0:
                return True
            held.update((key, dof) for key in resolve_nodes(deck, boundary.target, boundary.line))
    return any(load.dof in (1, 2) and load.value != 0.0 and any((key, load.dof) not in held for key in resolve_nodes(deck, load.target, load.line))
               for step in deck.steps for load in step.cloads)


def elements_at_held_corners(deck: Deck, solution: Solution) -> set[int]:
    """The mesh indices of a plate's elements with a node where a held edge meets a free one: an end of `held_runs` on the plate's
    edges, or a convex corner of a region held inside it (`held_region_corners`), on a plate loaded in its plane (`loaded_in_plane`),
    whether solved linear or with its shape followed (ADR-0142; ADR-0108 amendment 6). There the model's stress has no single value, as
    at a coupon's tab line (ADR-0108): the factor such an element reads keeps changing as the mesh is refined, so the number depends on
    the mesh and what the real support does decides it. Empty for a plate loaded only out of its plane, whose stress there is finite, for
    one without such a point, and for a deck that is not a plate without grips (`report.plate_without_grips`)."""
    if not plate_without_grips(deck) or not loaded_in_plane(deck):
        return set()
    mesh = solution.mesh
    ends = {node for node, _ in held_runs(deck, mesh)[1]} | held_region_corners(deck, mesh)
    return {e for e in range(mesh.element_count) if ends & set(mesh.connectivity[e, :4].tolist())}


def held_in_grips(deck: Deck, solution: Solution) -> np.ndarray:
    """A flag per element: every corner is held by a grip, so the element moves as one body and its strain and stress are zero by the
    clamp, not by the solve (ADR-0063 amendment 4). The row along a tab line has free corners and is not flagged. All false for a deck
    without grips (a plate, a bending coupon)."""
    mesh = solution.mesh
    flags = np.zeros(mesh.element_count, dtype=bool)
    try:
        bottom, top = gripped_groups(deck, solution, loaded=True)
    except KernelError:
        return flags
    gripped = {i for i in (*bottom, *top) if mesh.node_keys[i][0] is not None}
    for e in range(mesh.element_count):
        flags[e] = set(mesh.connectivity[e, :4].tolist()) <= gripped
    return flags


# The largest peak beside a hole, over the far stress, the open-hole coupon's default hole mesh is measured for: the Lekhnitskii regression's
# own case (tests/test_lekhnitskii_hole.py, axis 1 along the pull, 4.21933, to four places up), read 1.9 % under at the product's 2 mm. Not a tuned number:
# the default rows (64 nodes and 12 rings, ADR-0030 amendment 10) were set at Kirsch's 3, and past the largest peak measured the answer
# is not known from this mesh (ADR-0030 amendment 12). A [0/90]2s laminate, 5.46, read about 7 % under there.
HOLE_PEAK_MEASURED = 4.2194


def hole_peak(plies, along: int = 1) -> float:
    """Lekhnitskii's peak stress beside a circular hole in an infinite plate of this laminate pulled along axis `along` of the plies' frame
    (0 x, 1 y; a coupon is pulled along y), over the far stress: 1 + sqrt(2 (sqrt(Ep/Eq) - nu_pq) + Ep/Gpq) with the laminate's in-plane
    moduli from its compliance under force per width, p along the pull and q across it. 3 for a laminate stiff alike every way in its plane;
    an unbalanced laminate's coupling enters through its compliance, the formula being the orthotropic one."""
    thickness = sum(float(ply.thickness_m) for ply in plies)
    a = np.column_stack([midplane_response(plies, Loads(**{name: 1.0}))[0] for name in ("Nx", "Ny", "Nxy")]) * thickness
    p, q = along, 1 - along
    pull, across, shear, poisson = 1.0 / a[p, p], 1.0 / a[q, q], 1.0 / a[2, 2], -a[p, q] / a[p, p]
    return 1.0 + math.sqrt(2.0 * (math.sqrt(pull / across) - poisson) + pull / shear)


def classical_laminate_check(solution: Solution, applied: dict[str, Any], reaction_si: float, angles: np.ndarray, units: str,
                             deck: Deck | None = None) -> dict[str, Any] | None:
    """Classical laminate theory for a gripped coupon pulled or pushed along its length (ADR-0066): the reaction over the width as N_y with
    N_x = N_xy = 0 (free edges), the mid-plane strain from the laminate's ABD and every ply's stresses in its fibre axes at its middle, so
    the engineer's hand check sits beside the two solvers in the fields' units. None for another loading (a plate, a bending coupon) or
    a mesh of more than one laminate; the same column the Summary leaves empty. A coupon that narrows (a dog-bone, ADR-0075, read from the
    deck's edge rows) carries the reaction over its narrowest width, where the gauge is."""
    mesh = solution.mesh
    if applied.get("dof") != 2 or applied.get("set") not in ("the top grip", "the bottom grip") or len(mesh.sections) != 1:
        return None
    if applied["set"] == "the bottom grip":  # the held grip under a force answers against the pull: the coupon carries the opposite
        reaction_si = -reaction_si
    section = mesh.sections[0]
    width = float(mesh.xy[:, 0].max() - mesh.xy[:, 0].min())
    rows = edge_widths(deck, solution) if deck is not None else None
    if rows is not None:
        width = min(width, float(rows[1].min()))
    if width <= 0.0:
        return None
    eps0, kappa = midplane_response(section.plies, Loads(Ny=reaction_si / width))
    surfaces = ply_surfaces(section.plies, eps0, kappa)
    per_ply = []
    for k in range(len(section.plies)):
        bottom, top = surfaces[2 * k], surfaces[2 * k + 1]
        middle = (np.asarray(bottom.stress_12) + np.asarray(top.stress_12)) / 2.0
        per_ply.append({"ply": k + 1, "angle": float(angles[k]), "stress_12": from_si(middle, "stress", units).tolist()})
    return {"Ny": float(from_si(reaction_si / width, "force_per_length", units)), "width": float(from_si(width, "length", units)),
            "strain": [float(eps0[0]), float(eps0[1]), float(eps0[2])], "plies": per_ply,
            "note": "classical laminate theory: the reaction over the width as N_y, N_x = N_xy = 0, each ply at its middle"}


def gauge_failures(deck: Deck, solution: Solution, failures: dict[str, FailureField], shell: bool,
                   reading: dict[str, Any] | None = None) -> dict[str, FailureField]:
    """Per criterion, the first ply to fail among the elements the gauge section is read at (`gauge_reading`, ADR-0108; the caller's own
    reading when it has one), as a FailureField with that element, ply, face and mode; a criterion whose gauge plies are all unstressed
    (an infinite ratio) is left out."""
    inside = reading["elements"] if reading is not None else gauge_elements(deck, solution)
    out: dict[str, FailureField] = {}
    for criterion, found in failures.items():
        if not inside:
            continue
        per_ply = np.stack([ply_ratio_per_ply(found.ratio[e]) for e in inside])  # (inside, plies)
        if not np.isfinite(per_ply).any():
            continue
        i, k = (int(v) for v in np.unravel_index(int(np.argmin(per_ply)), per_ply.shape))
        e = inside[i]
        if shell:
            face_index = int(np.argmin(np.asarray(found.ratio[e])[k]))
            face, mode = FACES[face_index], found.mode[e][k][face_index]
        else:
            face, mode = None, found.mode[e][k]
        read = dataclasses.replace(found, factor=float(per_ply[i, k]), element=solution.mesh.element_keys[e], ply=k + 1, governing_mode=mode, face=face,
                                   point=None)
        out[criterion] = at_edges(read, solution, found.edges, inside=inside)  # a free edge among them reads there (ADR-0085 amendment 2)
    return out


def failures_of(deck: Deck, solution: Solution, field: PlyField, criteria: tuple[str, ...] | None = None,
                edges: EdgeStates | None = None) -> dict[str, FailureField]:
    """The strength ratios by every criterion the deck allows, or by the criteria named (each must be computable), at the element
    centroids and at the free-edge points `edges` when given (ADR-0085 amendment 2): the first ply to fail is read at a free edge where
    it fails there first."""
    f12_star = deck_f12_star(deck)
    out: dict[str, FailureField] = {}
    for criterion in (criteria if criteria is not None else tuple(c for c in CRITERIA if c != "max_strain")):
        try:
            out[criterion] = at_edges(strength_ratios(solution, criterion, f12_star, field), solution, edges, f12_star)
        except KernelError:
            if criteria is not None:
                raise
    return out


NOSE_SETS = ("Nose", "Nose-1", "Nose-2")  # a bending coupon's loading nose lines, as the mesher names them (`spec.node_lines`)


def nose_sets(deck: Deck, solution: Solution) -> tuple[str, ...]:
    """The node sets of a bending coupon's loading nose(s), in a shell solve of a deck with both support lines; none otherwise."""
    if not isinstance(solution, ShellSolution) or _lines_y(deck, solution.mesh, ("Support-Left", "Support-Right")) is None:
        return ()
    return tuple(name for name in NOSE_SETS if deck.nsets.get(name))


def answer_edges(deck: Deck, solution: Solution) -> EdgeStates:
    """The free-edge points the answer is read at too (ADR-0085 amendment 2), past the elements clamped inside a grip; on a bending
    coupon the points on its loading nose's line, from each side of it (amendment 4), where the moment peaks and every centroid reads
    it half an element short; and on a plate without grips the points on its edges held across them, as a clamped edge is (ADR-0108
    amendment 7, `free_edges.held_states`), where the bending moment peaks and every centroid reads it half an element in; never beside
    a node where a held edge ends at a free one (`held_runs`). A plate loaded in its plane (`loaded_in_plane`) keeps its centroid
    reading there: the stress where such an edge ends has no single value (amendment 6), and its field reaches along the edge, so a
    point carried to the edge near the end reads the mesh."""
    edges = edge_states(deck, solution, held_in_grips(deck, solution))
    noses = nose_sets(deck, solution)
    if noses:
        edges = merged(edges, line_states(deck, solution, noses))
    if not plate_without_grips(deck) or loaded_in_plane(deck):
        return edges
    ends = {node for node, _ in held_runs(deck, solution.mesh)[1]}
    return merged(edges, held_states(deck, solution, ends))


def answer_of(factor: float, applied: dict[str, Any], reaction: float, force_unit: str, every_load: bool) -> dict[str, Any]:
    """Whether a ply fails at the applied loading by one criterion, and the loading at its first-ply failure (ADR-0085): the factor R
    times the applied value and times the reaction, in the fields' units. R at or below 1 fails: the failure index 1/R has reached 1. A
    plate's every load scales with R together."""
    if not math.isfinite(factor):
        return {"fails": False, "at_failure": None}
    return {"fails": bool(factor <= 1.0),
            "at_failure": {"applied": float(factor * applied["value"]), "unit": applied["unit"], "reaction": float(factor * reaction),
                           "reaction_unit": force_unit, "every_load": every_load}}


def verdict_of(whole: dict[str, dict[str, Any]], gauge: dict[str, dict[str, Any]]) -> dict[str, Any] | None:
    """The answer's basis and its earliest criterion (ADR-0085): the gauge section, read past the stand-off from each tab line (ADR-0108),
    when the coupon has one (the number a test coupon that breaks in its gauge is compared with), the whole model otherwise (a plate, a
    bending coupon). A failure elsewhere that comes earlier, at the clamped edge of a grip or within the stand-off of a tab line
    (`near_tab`), is reported apart as `outside_earlier`. None without a criterion."""
    table, basis = (gauge, "gauge") if gauge else (whole, "whole")
    if not table:
        return None
    earliest = min(table, key=lambda c: table[c]["factor"])
    factor = float(table[earliest]["factor"])
    out: dict[str, Any] = {"basis": basis, "earliest": earliest, "factor": factor, "fails": bool(factor <= 1.0), "outside_earlier": None}
    if basis == "gauge" and whole:
        first = min(whole, key=lambda c: whole[c]["factor"])
        w = whole[first]
        if w["factor"] < factor:
            out["outside_earlier"] = {"criterion": first, "factor": float(w["factor"]), "fails": bool(w["factor"] <= 1.0), "element": w["element"],
                                      "label": w["label"], "ply": w["ply"], "angle": w["angle"], "face": w["face"], "mode": w["mode"],
                                      "place": w["place"], "touches_grip": w["touches_grip"], "near_tab": bool(w.get("near_tab", False)),
                                      "xy": w["xy"]}
    return out


def verdict_factor(deck: Deck, solution: Solution, criteria: tuple[str, ...] | None = None) -> float | None:
    """The verdict's factor alone, read as `field_data` reads it (its basis, the gauge section where the coupon has one, and its earliest
    criterion), without the fields: what a study of the rows round a hole compares from mesh to mesh (ADR-0030 amendment 13), at a
    tenth of the time. None without a criterion."""
    field = element_ply_states(solution)
    failures = failures_of(deck, solution, field, criteria, answer_edges(deck, solution))
    gauge = gauge_failures(deck, solution, failures, isinstance(solution, ShellSolution), gauge_reading(deck, solution))
    table = gauge if gauge else failures
    return min(float(found.factor) for found in table.values()) if table else None


FOLLOW_FROM = 0.5
"""The deflection over the thickness past which a linear solve of a plate overstates it by about a tenth or more, so its shape is worth
following (ADR-0142): the clamped plate of `tests/fixtures/studio-followed/` is 10 % over at a linear deflection of half its thickness."""
THICK_FROM = 0.05
"""The share of a shell's bending energy stored in transverse shear past which the laminate is thick for the shell's first-order theory
(ADR-0053 amendment 5): the plies' in-plane stress, which the theory keeps straight through each ply, is then about a percent or more off
on a laminate whose plies are far stiffer along the fibre than in transverse shear, and the error grows with the share."""


def run_answer(summary: dict[str, Any]) -> dict[str, Any] | None:
    """A result's answer in a few values, for a list of past runs (ADR-0109): whether a ply fails at the applied loading, the factor, the
    criterion that governs and the ply it names, on the verdict's basis. Picked from the summary as written; None without a verdict. A
    followed plate's says so (`followed`): its answer does not scale with the load."""
    verdict = summary.get("verdict")
    if not verdict:
        return None
    first = summary["fpf_gauge" if verdict["basis"] == "gauge" else "fpf"][verdict["earliest"]]
    answer = {"basis": verdict["basis"], "criterion": verdict["earliest"], "fails": bool(verdict["fails"]), "factor": float(verdict["factor"]),
              "ply": int(first["ply"]), "angle": float(first["angle"]), "face": first["face"]}
    if summary.get("followed"):  # a plate whose shape was followed (ADR-0142): the factor is one over the failure index, no multiple of the load
        answer["followed"] = True
    if hole_not_known(summary):  # the hole's rows did not settle the answer, or a quick solve past the peak its rows are measured for
        answer["not_known"] = True
    if bend_not_known(summary):  # a bending coupon's mesh did not settle the answer (ADR-0030 amendment 16)
        answer["not_known"] = True
    if plate_not_known(summary):  # a plate's mesh did not settle the answer, or it grows at a corner of the supports (amendment 17)
        answer["not_known"] = True
    return answer


def hole_summary(study: dict[str, Any]) -> dict[str, Any] | None:
    """The study of an open-hole coupon's hole rows (`hole_study.settle`, ADR-0030 amendment 13) as the fields carry it: what it settled
    (`on`: the answer's factor, or with no criterion the peak stress at the hole, amendment 14), whether that settled, the estimated
    error left (a fraction, or None where the series did not move one way with shrinking steps), the rows the answer is on, the rows
    the study began on (the second solver's mesh), the series the estimate is made on, how many meshes were solved, and whether the
    last series is the finest the element limit allows, and the ring (amendment 15): as built and as used, and the last check of it, its
    wider ring, how far the answer moved there (a fraction, signed; None where the ring reached the plate's side or the wider ring would
    pass the element limit) and whether it held. None where the study did not apply."""
    if not study.get("applies"):
        return None
    found = study.get("estimate") or {}
    first = study["solves"][0]
    summary = {"on": study.get("on", "factor"), "settled": bool(study["settled"]), "left": found.get("left"), "mark": study["mark"], "rows": study["rows"],
               "first": {key: first[key] for key in ("nodes", "rings", "elements")}, "meshes": len(study["solves"]),
               "at_the_limit": bool(study["at_the_limit"]), "most": study["most"],
               "series": [{key: entry[key] for key in ("nodes", "rings", "elements", "factor")} for entry in study["series"]]}
    if study.get("ring"):  # a study written before amendment 15 has none
        last = (study.get("ring_checks") or [{}])[-1]
        summary["ring"] = {**study["ring"], "checked": last.get("wider"), "moved": last.get("move"), "held": last.get("held"),
                           "checks": len(study.get("ring_checks") or [])}
    return summary


def hole_not_known(summary: dict[str, Any]) -> bool:
    """Whether the answer beside an open-hole coupon's hole is not known from its mesh. With the run's study of the hole's rows
    (`hole_study`, ADR-0030 amendment 13): when it did not settle, except where a ply fails at the applied loading and every step of the
    series lowered the factor, since a finer mesh then fails it all the same. Without one (a quick solve on the rows as built): when no
    ply fails and the laminate's peak beside the hole is past the largest those rows are measured for (`HOLE_PEAK_MEASURED`, amendment 12).
    With no criterion the study settles the peak stress at the hole (amendment 14), and no ply fails: what is not known is that stress."""
    verdict = summary.get("verdict") or {}
    fails = bool(verdict.get("fails"))
    study = summary.get("hole_study")
    if study is not None:
        if study["settled"]:
            return False
        factors = [entry["factor"] for entry in study["series"]]
        falling = len(factors) > 1 and all(b < a for a, b in zip(factors, factors[1:]))
        ring = study.get("ring") or {}
        if ring.get("held") is not None and not ring["held"]:  # the rows settled but a wider ring moved the answer (amendment 15)
            falling = falling and (ring.get("moved") or 0.0) < 0.0
        elif ring.get("checks") and ring.get("held") is None:  # the wider ring would pass the element limit: unchecked either way
            falling = False
        return not (fails and falling)
    return not fails and bool((summary.get("hole_peak") or {}).get("beyond"))


def bend_summary(study: dict[str, Any], units: str) -> dict[str, Any] | None:
    """The study of a bending coupon's mesh (`bend_study.settle`, ADR-0030 amendment 16) as the fields carry it, in the result's units: what
    it settled (`on`: the answer's factor, or with no criterion the largest sigma_1 on the nose's line; `bend`: the deflection under the
    nose, or under a set travel the force the noses carry), whether both settled, the larger estimated error left (a fraction, or None
    where a series neither moved one way with shrinking steps nor closed by turns), the mesh the answer is on and the one the study began on (the second
    solver's), each with its element size, columns, rows per span, partition lines and elements, how many meshes were solved, whether the
    last series is the finest the element limit allows, and the series the estimates are made on. None where the study did not apply."""
    if not study.get("applies"):
        return None
    length = lambda v: float(f"{float(from_si(v, 'length', units)):.9g}")  # noqa: E731  (a size or line as the form would type it)
    partitions = [length(v) for v in study.get("partitions", [])]

    def mesh(m: dict[str, Any]) -> dict[str, Any]:
        return {"size": length(m["size"]), "nx": int(m["nx"]), "y_seeds": [int(n) for n in m["y_seeds"]], "partitions": partitions,
                "elements": int(m["elements"])}

    return {"on": study["on"], "bend": study["bend"], "settled": bool(study["settled"]), "left": study.get("left"), "mark": study["mark"],
            "mesh": mesh(study["mesh"]), "first": mesh(study["first"]), "meshes": len(study["solves"]), "at_the_limit": bool(study["at_the_limit"]),
            "most": study["most"], "series": [{"size": length(e["size"]), "elements": int(e["elements"]), "factor": float(e["factor"]),
                                               "bend_value": float(e["bend_value"])} for e in study["series"]]}


def bend_not_known(summary: dict[str, Any]) -> bool:
    """Whether a bending coupon's answer is not known from its mesh (ADR-0030 amendment 16): its run's study of the mesh did not settle,
    except where a ply fails at the applied loading and every step of the series lowered the factor, since a finer mesh fails it all the
    same. False without such a study."""
    study = summary.get("bend_study")
    if study is None or study["settled"]:
        return False
    fails = bool((summary.get("verdict") or {}).get("fails"))
    factors = [entry["factor"] for entry in study["series"]]
    falling = len(factors) > 1 and all(b < a for a, b in zip(factors, factors[1:]))
    return not (fails and falling)


def plate_summary(study: dict[str, Any], units: str) -> dict[str, Any] | None:
    """The study of a plate's mesh (`plate_study.settle`, ADR-0030 amendment 17) as the fields carry it, in the result's units: what it
    settled (`on`: the answer's factor, or with no criterion the largest sigma_1 over the plate), whether the answer and the largest
    deflection both settled, whether the answer grows at a corner of the supports (`corner`) and where it was read on the last mesh, the
    larger estimated error left (a fraction, or None), each quantity's own error left, the mesh the answer is on and the one the study
    began on (the second solver's), each with its element size, columns, rows and elements, how many meshes were solved, whether the last
    series is the finest the element limit allows, and the series the estimates are made on. None where the study did not apply."""
    if not study.get("applies"):
        return None
    length = lambda v: float(f"{float(from_si(v, 'length', units)):.9g}")  # noqa: E731  (a size as the form would type it)

    def mesh(m: dict[str, Any]) -> dict[str, Any]:
        return {"size": length(m["size"]), "nx": int(m["nx"]), "ny": int(m["ny"]), "elements": int(m["elements"])}

    found = study.get("estimate") or {}
    each = {name: None if found.get(name) is None else found[name].get("left") for name in ("answer", "deflection")}
    return {"on": study["on"], "settled": bool(study["settled"]), "corner": bool(study.get("corner")), "where": study.get("where"),
            "left": study.get("left"), "left_each": each, "mark": study["mark"], "mesh": mesh(study["mesh"]), "first": mesh(study["first"]),
            "meshes": len(study["solves"]), "at_the_limit": bool(study["at_the_limit"]), "most": study["most"],
            "series": [{"size": length(e["size"]), "elements": int(e["elements"]), "factor": float(e["factor"]),
                        "deflection": float(e["deflection"])} for e in study["series"]]}


def plate_not_known(summary: dict[str, Any]) -> bool:
    """Whether a plate's answer is not known (ADR-0030 amendment 17): its run's study of the mesh did not settle it. Where it grows at a
    corner of the supports (`corner`) it is not known from this model, failing or not, since the model's stress there has no finite
    value (ADR-0108 amendment 8). Elsewhere, as a bending coupon's (`bend_not_known`): except where a ply fails at the applied loading
    and every step of the series lowered the factor, since a finer mesh fails it all the same. False without such a study."""
    study = summary.get("plate_study")
    if study is None or study["settled"]:
        return False
    if study.get("corner"):
        return True
    fails = bool((summary.get("verdict") or {}).get("fails"))
    factors = [entry["factor"] for entry in study["series"]]
    falling = len(factors) > 1 and all(b < a for a, b in zip(factors, factors[1:]))
    return not (fails and falling)


def hole_edge_stress(solution: Solution, edges: EdgeStates) -> dict[str, Any] | None:
    """The peak stress at a coupon's hole (ADR-0030 amendment 14): the laminate's stress along the hole's edge, its largest in magnitude,
    read at the free-edge points inside the coupon's outline (the hole's; the outline's own sides are left out) from the strain carried
    there as the strength check reads it (ADR-0085 amendment 2). The laminate's stress is its plies' mean through the thickness, as
    `recovery.laminate_stress` takes it at a centroid; a free edge carries none across it, so the larger principal stress of that mean
    is the stress along the edge. SI, with the point it is read at; None where no free-edge point lies inside the outline."""
    if edges.count == 0:
        return None
    mesh = solution.mesh
    low, high = mesh.xy.min(axis=0), mesh.xy.max(axis=0)
    tolerance = 1e-6 * float(np.max(high - low))
    inside = np.all((edges.xy > low + tolerance) & (edges.xy < high - tolerance), axis=1)
    free = np.ones(edges.count, dtype=bool)
    for flags in (edges.on_held, edges.on_nose):  # a plate's held edge (ADR-0108 amendment 7) and a loading nose's line (ADR-0085
        if flags is not None:  # amendment 4) are no free edge
            free &= ~flags
    points = np.flatnonzero(inside & free)
    if not points.size:
        return None
    section = np.asarray(mesh.element_section)[edges.element[points]]
    mean = np.zeros((points.size, 3))
    for s in sorted(set(section.tolist())):
        members = np.flatnonzero(section == s)
        plies = mesh.sections[s].plies
        curvature = edges.curvature[points[members]] if edges.curvature is not None else np.zeros((members.size, 3))
        stress_xy = ply_surface_arrays(plies, edges.strain[points[members]], curvature)[1]  # (n, plies, faces, 3)
        thickness = np.array([float(ply.thickness_m) for ply in plies])
        mean[members] = np.einsum("k,nkc->nc", thickness, stress_xy.mean(axis=2)) / thickness.sum()
    middle, radius = (mean[:, 0] + mean[:, 1]) / 2.0, np.hypot((mean[:, 0] - mean[:, 1]) / 2.0, mean[:, 2])
    along = np.where(np.abs(middle + radius) >= np.abs(middle - radius), middle + radius, middle - radius)
    i = int(np.argmax(np.abs(along)))
    point = int(points[i])
    return {"value": float(along[i]), "point": point, "element": int(edges.element[point]), "xy": edges.xy[point].copy()}


def ply_extremes(stress_12: np.ndarray, mises: np.ndarray, elements: np.ndarray, angles: np.ndarray, shell: bool,
                 label: Any, xy: Any, stress: Any) -> dict[str, Any]:
    """The largest ply stresses over `elements` (the gauge section's, or every element), each ply's in its own fibre axes (ADR-0085):
    sigma_1 and sigma_2 at their largest tension and largest compression apart, tau_12 and von Mises at their largest magnitude, each
    with its element, centroid and face; and the same over every ply. A sign never reached (a ply in pure compression has no tension)
    is None: within 1e-9 of the component's largest magnitude counts as zero."""
    picked = stress_12[elements]  # (n, plies, 3) or (n, plies, 2, 3)
    picked_mises = mises[elements]  # (n, plies) or (n, plies, 2)

    def entry(values: np.ndarray, pick: str, with_ply: bool) -> dict[str, Any] | None:
        flat = int(np.argmax(values) if pick == "tension" else np.argmin(values) if pick == "compression" else np.argmax(np.abs(values)))
        value = float(values.reshape(-1)[flat])
        tiny = 1e-9 * float(np.max(np.abs(values))) if values.size else 0.0
        if (pick == "tension" and value <= tiny) or (pick == "compression" and value >= -tiny) or (pick == "largest" and abs(value) <= 0.0):
            return None
        where = np.unravel_index(flat, values.shape)
        e = int(elements[where[0]])
        out: dict[str, Any] = {"value": float(stress(value)), "element": e, "label": label(e), "xy": xy(e)}
        if with_ply:
            k = int(where[1])
            out.update(ply=k + 1, angle=float(angles[k]))
        out["face"] = FACES[int(where[-1])] if shell else None
        return out

    def of(component: np.ndarray, picks: tuple[str, ...], with_ply: bool) -> dict[str, Any]:
        return {pick: entry(component, pick, with_ply) for pick in picks}

    plies: list[dict[str, Any]] = []
    for k in range(picked.shape[1]):
        plies.append({"ply": k + 1, "angle": float(angles[k]),
                      "S11": of(picked[:, k, ..., 0], ("tension", "compression"), False), "S22": of(picked[:, k, ..., 1], ("tension", "compression"), False),
                      "S12": of(picked[:, k, ..., 2], ("largest",), False), "mises": of(picked_mises[:, k], ("largest",), False)})
    overall = {"S11": of(picked[..., 0], ("tension", "compression"), True), "S22": of(picked[..., 1], ("tension", "compression"), True),
               "S12": of(picked[..., 2], ("largest",), True), "mises": of(picked_mises, ("largest",), True)}
    return {"plies": plies, "overall": overall}


def direction_spread(deck: Deck) -> float | None:
    """The largest share, over the deck's sections, of how their plies' shear flexibility changes with direction that the shell's one
    shear stiffness cannot hold (`mesh.section_shear_spread`, ADR-0053 amendment 8); None when no section's plies state G13 and G23."""
    spreads = [spread for part in deck.parts.values() for k, section in enumerate(part.sections)
               if (spread := section_shear_spread(section, deck.materials, f"{part.name}-{k}")) is not None]
    return max(spreads) if spreads else None


def isotropic_only(deck: Deck) -> bool:
    """Every section is one layer of an isotropic material (ADR-0075): a plastic, whose "ply" is the coupon itself, axis 1 along its length."""
    sections = [section for part in deck.parts.values() for section in part.sections]
    return bool(sections) and all(len(section.layers) == 1 and (material := deck.materials.get(section.layers[0].material)) is not None
                                  and material.elastic is not None and material.elastic.kind == "ISOTROPIC" for section in sections)


def _lines_y(deck: Deck, mesh: Any, names: tuple[str, ...]) -> list[float] | None:
    """The y of each named node line of a bending coupon, SI, or None when the deck lacks one."""
    ys = []
    for name in names:
        if name not in deck.nsets or not deck.nsets[name]:
            return None
        ys.append(float(np.mean([mesh.xy[mesh.node(key)][1] for key in deck.nsets[name]])))
    return ys


def _grid(values: np.ndarray, points: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray] | None:
    """Values at points laid out on a rectangular grid (a structured mesh's nodes or element centroids): the sorted distinct x and y and
    the values as (rows, columns, ...); None when the points are not such a grid."""
    xs, ys = np.unique(np.round(points[:, 0], 12)), np.unique(np.round(points[:, 1], 12))
    if xs.size * ys.size != points.shape[0]:
        return None
    col = np.searchsorted(xs, np.round(points[:, 0], 12))
    row = np.searchsorted(ys, np.round(points[:, 1], 12))
    grid = np.full((ys.size, xs.size, *values.shape[1:]), np.nan)
    grid[row, col] = values
    return (xs, ys, grid) if not np.isnan(grid).any() else None


def _across(xs: np.ndarray, row: np.ndarray, x: float) -> np.ndarray:
    """A row's value at x, linear between the two columns either side of it (the one column at x when one sits there)."""
    j = int(np.clip(np.searchsorted(xs, x), 1, xs.size - 1)) if xs.size > 1 else 0
    if xs.size == 1:
        return row[0]
    t = (x - xs[j - 1]) / (xs[j] - xs[j - 1])
    return (1.0 - t) * row[j - 1] + t * row[j]


def _along(ys: np.ndarray, rows: np.ndarray, y: float, kink: bool) -> np.ndarray | None:
    """The value at y along the length from rows of values already read across the width. Away from a line load the value is read linearly
    between the rows either side of y. On a loaded line (`kink`) the bending moment turns, so each side's value is carried to the line
    straight from its own two nearest rows and the two are averaged: exact where the moment is linear on each side, as it is in a strip
    pushed along a line. None when a side has fewer than two rows."""
    if not kink:
        j = int(np.clip(np.searchsorted(ys, y), 1, ys.size - 1))
        t = (y - ys[j - 1]) / (ys[j] - ys[j - 1])
        return (1.0 - t) * rows[j - 1] + t * rows[j]
    below, above = np.flatnonzero(ys < y), np.flatnonzero(ys > y)
    if below.size < 2 or above.size < 2:
        return None
    sides = []
    for a, b in ((below[-1], below[-2]), (above[0], above[1])):
        sides.append(rows[a] + (y - ys[a]) * (rows[a] - rows[b]) / (ys[a] - ys[b]))
    return 0.5 * (sides[0] + sides[1])


def flexure_readings(deck: Deck, solution: Solution, stress_12: np.ndarray, angles: np.ndarray, units: str) -> dict[str, Any] | None:
    """A bending coupon's readings on its centre line, halfway across the width (ADR-0089 amendment 10), the values a flexure test reports:
    under the loading nose (between the two noses, at mid-span, in four-point bending) the deflection and the stresses of the two outer
    faces, the bottom face of the bottom ply and the top face of the top ply, each in the ply's fibre axes. The deflection is the nodes'
    w carried to the point; a stress is read from the element centroids, across the width between the columns either side of the line and
    along the length as `_along` reads it, so it is the value on the line itself and not half an element away. `shear` adds the shear
    stress between the plies halfway along each shear span (`_shear_spans`). None for anything but a shell solve of a bending coupon on a
    structured mesh."""
    if not isinstance(solution, ShellSolution) or stress_12.ndim != 4:
        return None
    mesh = solution.mesh
    supports = _lines_y(deck, mesh, ("Support-Left", "Support-Right"))
    noses = _lines_y(deck, mesh, ("Nose",)) or _lines_y(deck, mesh, ("Nose-1", "Nose-2"))
    if supports is None or noses is None:
        return None
    corners = mesh.connectivity[:, :4]
    centroids = mesh.xy[corners].mean(axis=1)
    x = 0.5 * (float(mesh.xy[:, 0].min()) + float(mesh.xy[:, 0].max()))
    nodes = _grid(solution.displacement[:corners.max() + 1, 2], mesh.xy[:corners.max() + 1]) if mesh.node_count == corners.max() + 1 else None
    if nodes is None:  # second-order elements: the corner nodes alone make the grid
        used = np.unique(corners)
        nodes = _grid(solution.displacement[used, 2], mesh.xy[used])
    outer = np.stack([stress_12[:, 0, 0, :], stress_12[:, -1, 1, :]], axis=1)  # (ne, 2 faces, 3): bottom of ply 1, top of the top ply
    cells = _grid(outer, centroids)
    if nodes is None or cells is None:
        return None
    one = len(noses) == 1
    at = noses[0] if one else 0.5 * (noses[0] + noses[1])
    xs, ys, w = nodes
    deflection = _along(ys, np.array([_across(xs, row, x) for row in w]), at, kink=False)
    cx, cy, values = cells
    faces = _along(cy, np.array([_across(cx, row, x) for row in values]), at, kink=one)
    if faces is None:
        return None
    faces = np.where(np.abs(faces) <= 1e-9 * float(np.abs(faces).max()), 0.0, faces)  # round-off on a line of symmetry reads as the zero it is
    length = lambda v: float(from_si(v, "length", units))  # noqa: E731
    stress = lambda v: float(from_si(v, "stress", units))  # noqa: E731
    plies = stress_12.shape[1]
    face = lambda k, ply: {"ply": ply, "angle": float(angles[ply - 1]), **{name: stress(faces[k, i]) for i, name in enumerate(STRESS_NAMES)}}  # noqa: E731
    out = {"x": length(x), "y": length(at), "place": "under the loading nose" if one else "at mid-span, between the loading noses",
           "supports": [length(y) for y in supports], "noses": [length(y) for y in noses], "deflection": length(float(deflection)),
           "bottom": face(0, 1), "top": face(1, plies)}
    shear = _shear_spans(solution, centroids, x, supports, noses, angles, length, stress)
    if shear is not None:
        out["shear"] = shear
    line = nose_line_extremes(line_states(deck, solution, nose_sets(deck, solution)), angles, length, stress)
    if line is not None:
        out["nose_line"] = line
    return out


def nose_line_extremes(line: EdgeStates, angles: np.ndarray, length: Any, stress: Any) -> dict[str, Any] | None:
    """The largest ply stresses on a bending coupon's loading nose line, across its whole width and through every ply and face, each ply in
    its own fibre axes (ADR-0085 amendment 4): sigma_1 and sigma_2 at their largest tension and compression apart and tau_12 at its largest
    magnitude, each with its ply, face and point (the middle of an element side on the line, read from the side of it that gives the
    value). Where the moment peaks in a kink these are the values the centroids beside the line read half an element short; the strength
    check reads the same points. None when no point is read on the line."""
    if not line.count:
        return None
    values = np.stack(line.stress_12)  # (points, plies, 2 faces, 3), Pa

    def entry(component: np.ndarray, pick: str) -> dict[str, Any] | None:
        flat = int(np.argmax(component) if pick == "tension" else np.argmin(component) if pick == "compression" else np.argmax(np.abs(component)))
        value = float(component.reshape(-1)[flat])
        tiny = 1e-9 * float(np.max(np.abs(component)))
        if (pick == "tension" and value <= tiny) or (pick == "compression" and value >= -tiny) or (pick == "largest" and abs(value) <= tiny):
            return None
        p, k, f = (int(v) for v in np.unravel_index(flat, component.shape))
        return {"value": float(stress(value)), "ply": k + 1, "angle": float(angles[k]), "face": FACES[f],
                "xy": [float(length(v)) for v in line.xy[p]], "element": int(line.element[p])}

    picks = {"S11": ("tension", "compression"), "S22": ("tension", "compression"), "S12": ("largest",)}
    return {"points": int(line.count),
            **{name: {pick: entry(values[..., i], pick) for pick in picks[name]} for i, name in enumerate(STRESS_NAMES)}}


def _shear_spans(solution: ShellSolution, centroids: np.ndarray, x: float, supports: list[float], noses: list[float], angles: np.ndarray,
                 length: Any, stress: Any) -> dict[str, Any] | None:
    """The shear stress through the thickness in the length-thickness plane (tau_yz: the coupon's length runs along y) at every interface
    between two plies, on the centre line halfway between each support and its nearer nose, where the strip carries a constant shear force
    away from every line (ADR-0089 amendment 10), from the shear forces by the plies' equilibrium (ADR-0053 amendment 2). Read from the
    element centroids as the faces are, linear along the length since nothing turns there. The largest is named with its side. None for a
    coupon of one ply or of more than one section."""
    mesh = solution.mesh
    shear = transverse_shear_stresses(solution)
    if shear is None or len(mesh.sections) != 1 or len(mesh.sections[0].plies) < 2:
        return None
    inner = np.stack(shear["xy"])[:, 1:, 0, 1]  # (ne, plies - 1): tau_yz on the bottom face of each ply above an interface
    cells = _grid(inner, centroids)
    if cells is None:
        return None
    cx, cy, values = cells
    across = np.array([_across(cx, row, x) for row in values])
    ys = [0.5 * (min(supports) + min(noses)), 0.5 * (max(noses) + max(supports))]
    at = np.stack([_along(cy, across, y, kink=False) for y in ys])  # (2 sides, plies - 1)
    z = ply_interfaces(list(mesh.sections[0].plies))[1:-1]
    side, j = (int(i) for i in np.unravel_index(int(np.argmax(np.abs(at))), at.shape))
    return {"plane": "length-thickness", "place": "halfway between each support and the loading nose" if len(noses) == 1 else
            "halfway between each support and its nearer loading nose", "y": [length(y) for y in ys],
            "interfaces": [{"below": k + 1, "above": k + 2, "angles": [float(angles[k]), float(angles[k + 1])], "z": length(float(z[k])),
                            "values": [stress(float(at[0, k])), stress(float(at[1, k]))]} for k in range(at.shape[1])],
            "largest": {"below": j + 1, "above": j + 2, "z": length(float(z[j])), "y": length(ys[side]), "value": stress(float(at[side, j]))}}


def field_data(deck: Deck, solution: Solution, units: str, criteria: tuple[str, ...] | None = None, quality: QualityField | None = None,
               coupon: dict[str, Any] | None = None, method: MethodInputs | None = None, hole: float | None = None) -> dict[str, Any]:
    """The solved deck as the viewer reads it. `criteria` names the first-ply-failure criteria to report (default: every one the deck
    allows); `coupon` is the identity the preview carries, passed through; `method`, from `test_quantities.method_inputs(spec)`, adds the
    test-method quantities as `summary["test_method"]` (ADR-0072) for a coupon that names a standard or states a strain measurement.
    `hole` is an open-hole coupon's hole diameter (`spec.geometry.hole_diameter`, in SI), so the peak stress at the hole is read whether
    or not the coupon names a standard: `method` carries the diameter only where it does, and a coupon typed with no standard had none."""
    mesh = solution.mesh
    shell = isinstance(solution, ShellSolution)
    n, ne = mesh.node_count, mesh.element_count
    lab = UNIT_LABEL[units]
    length = lambda a: from_si(np.asarray(a, dtype=float), "length", units)  # noqa: E731
    stress = lambda a: from_si(np.asarray(a, dtype=float), "stress", units)  # noqa: E731
    per_length = lambda a: from_si(np.asarray(a, dtype=float), "force_per_length", units)  # noqa: E731
    curvature_units = lambda a: from_si(np.asarray(a, dtype=float), "per_length", units)  # noqa: E731
    translations = 3 if shell else 2
    displacement = _finite("displacement", solution.displacement[:, :translations])
    rotation = _finite("rotation", solution.displacement[:, 3:5]) if shell else None
    reaction = _finite("reaction", solution.reaction[:, :translations])
    strain = _finite("strain", solution.strain)
    section_force = _finite("section force", solution.section_force)
    field = element_ply_states(solution)
    plies = field.stress_12[0].shape[0]
    if any(s.shape[0] != plies for s in field.stress_12):
        raise KernelError("the elements carry different ply counts; the viewer shows one laminate")
    angles = np.asarray(field.angles_deg[0], dtype=float)
    stress_12 = _finite("ply stress", np.stack(field.stress_12))  # (ne, plies, 3) or (ne, plies, 2, 3)
    stress_xy = _finite("ply stress", np.stack(field.stress_xy))  # in the laminate axes x and y
    strain_12 = _finite("ply strain", np.stack(field.strain_12))
    mises = _finite("ply Mises", np.stack(ply_mises(field))[..., 0])  # (ne, plies) or (ne, plies, 2)
    # Tresca, the three principal stresses and the pressure of each ply, what Abaqus prints beside Mises (ADR-0066 amendment 2): element
    # values only, no display averages, so the file grows by five per-ply arrays
    invariants = {name: _finite(f"ply {name}", np.stack(values)) for name, values in ply_invariants(field).items()}
    edges = answer_edges(deck, solution)
    failures = failures_of(deck, solution, field, criteria, edges)
    corners = mesh.connectivity[:, :4]
    centroids = mesh.xy[corners].mean(axis=1)
    magnitude = np.linalg.norm(displacement, axis=1)
    held = held_in_grips(deck, solution)  # clamped inside a grip: out of the averages and of the ranges of the strain's fields
    free = ~held if np.any(~held) else np.ones(ne, dtype=bool)

    failure: dict[str, Any] = {}
    failure_average: dict[str, Any] = {}
    failure_ranges: dict[str, Any] = {}
    failure_ply_ranges: dict[str, Any] = {}
    for criterion, found in failures.items():
        ratio = np.stack(found.ratio)  # (ne, plies[, 2]); infinite in an unstressed ply (a rigidly gripped tab, a midplane face), never NaN
        if np.any(np.isnan(ratio)):
            raise KernelError(f"{criterion} ratio holds a NaN; the solve is not usable")
        if shell:
            mode = [[[MODES.index(m) for m in faces] for faces in modes] for modes in found.mode]
        else:
            mode = [[MODES.index(m) for m in modes] for modes in found.mode]
        with np.errstate(divide="ignore"):
            index = np.where(np.isinf(ratio), 0.0, 1.0 / ratio)  # the failure index of an unstressed ply is 0
        per_ply = np.stack([ply_ratio_per_ply(r) for r in found.ratio])  # (ne, plies): the smaller face in a shell state
        entry: dict[str, Any] = {"ratio": rounded(ratio), "index": rounded(index), "mode": mode, "worst_ply": (np.argmin(per_ply, axis=1) + 1).tolist(),
                                 "element_index": rounded(index.reshape(ne, -1).max(axis=1))}
        if shell:
            worst = np.argmin(per_ply, axis=1)
            entry["worst_face"] = [FACES[int(np.argmin(ratio[e, k]))] for e, k in enumerate(worst)]
        failure[criterion] = entry
        element_index = index.reshape(ne, -1).max(axis=1)
        index_average = nodal_averages(corners, n, element_index, held)
        failure_average[criterion] = rounded(index_average)
        failure_ranges[criterion] = {"element": span(element_index[free]), "nodal": span(index_average)}
        failure_ply_ranges[criterion] = {"element": per_ply_spans((index.max(axis=2) if shell else index)[free])}  # the worse face of each ply

    # the summary: where the extremes are
    applied = applied_loading(deck, solution)
    dof = applied["dof"]
    reaction_value = float(reaction[applied["nodes"]].sum(axis=0)[dof - 1]) if applied["nodes"] else float(reaction[:, dof - 1].sum())
    applied_kind = {"displacement": "length", "force": "force", "pressure": "stress"}[applied["control"]]
    at = int(np.argmax(magnitude))
    axis = "xyz"[int(np.argmax(np.abs(displacement[at])))]
    external = applied_forces(deck, solution)
    balance = reaction.sum(axis=0) + external[:translations]
    summary: dict[str, Any] = {
        "max_displacement": {"value": float(length(magnitude[at])), "node": at, "label": node_name(mesh.node_keys[at]),
                             "xy": length(mesh.xy[at]).tolist(), "components": length(displacement[at]).tolist(), "axis": axis},
        "reaction": {"set": applied["set"], "value": float(from_si(reaction_value, "force", units)), "dof": dof,
                     "sense": (SUPPORT_SENSE if applied["set"] in ("the supports", "the moved region") else SENSE)[dof][0 if (-reaction_value if applied["set"] == "the bottom grip" else reaction_value) > 0 else 1]},
        "applied": {"control": applied["control"], "value": float(from_si(applied["value"], applied_kind, units)), "unit": lab[applied_kind], "dof": dof,
                    "direction": applied["direction"]},
        "max_ply": {},
        "fpf": {},
        "equilibrium_residual": float(from_si(float(np.max(np.abs(balance))), "force", units)),
        "free_residual": float(from_si(solution.free_residual, "force", units)),
    }
    if "total_force" in applied:
        summary["applied"]["total_force"] = float(from_si(applied["total_force"], "force", units))
    if shell:  # how far the plate leaves its plane against its thickness: what says whether its shape should be followed (ADR-0142)
        out_of_plane = np.abs(displacement[:, 2])
        thickness = min(sum(ply.thickness_m for ply in section.plies) for section in mesh.sections)
        ratio = float(out_of_plane.max() / thickness)
        summary["deflection"] = {"value": float(length(out_of_plane.max())), "thickness": float(length(thickness)), "ratio": ratio,
                                 "past_linear": ratio > FOLLOW_FROM}
        share = solution.shear_share()  # how thick the laminate is for a shell, from its own result (ADR-0053 amendment 5)
        summary["shell_thickness"] = None if share is None else {"shear_share": share, "limit": THICK_FROM, "thick": share > THICK_FROM,
                                                                 "direction_spread": direction_spread(deck)}
    summary["isotropic"] = isotropic_only(deck)

    def place_of(flat_index: int, array: np.ndarray) -> dict[str, Any]:
        where = np.unravel_index(flat_index, array.shape)
        e, k = int(where[0]), int(where[1])
        out = {"element": e, "label": element_name(mesh.element_keys[e]), "ply": k + 1, "angle": float(angles[k]), "xy": length(centroids[e]).tolist()}
        out["face"] = FACES[int(where[2])] if shell else None
        return out

    for i, name in enumerate(STRESS_NAMES):
        component = stress_12[..., i]
        flat = int(np.argmax(np.abs(component)))
        summary["max_ply"][name] = {"value": float(stress(component.reshape(-1)[flat])), **place_of(flat, component)}
    flat = int(np.argmax(mises))
    summary["max_ply"]["mises"] = {"value": float(stress(mises.reshape(-1)[flat])), **place_of(flat, mises)}
    # every ply's own peaks at the element centroids (ADR-0066): the stress concentration an engineer compares across solvers ply by ply,
    # each marked when its element touches a gripped node, the clamped edge where the value grows with the mesh, and on a plate without
    # grips when it touches a held node (ADR-0108 amendment 5), where the value changes as the mesh is refined, or a node where a held edge
    # meets a free one on a plate loaded in its plane (amendment 6), where it has no single value; the first failures are marked the same way
    gripped = elements_touching_grips(deck, solution)
    touching_held = elements_touching_held(deck, solution)
    at_corner = elements_at_held_corners(deck, solution)

    def held_mark(e: int) -> dict[str, bool]:  # the end of a stretch held in one direction only is held there too
        return {} if touching_held is None else {"touches_held": e in touching_held or e in at_corner, "at_held_corner": e in at_corner}

    summary["ply_peaks"] = []
    for k in range(plies):
        peak: dict[str, Any] = {"ply": k + 1, "angle": float(angles[k])}
        for i, name in enumerate(STRESS_NAMES):
            component = stress_12[:, k, ..., i]  # (ne,) or (ne, 2) for a shell state
            flat = int(np.argmax(np.abs(component)))
            where = np.unravel_index(flat, component.shape)
            e = int(where[0])
            peak[name] = {"value": float(stress(component.reshape(-1)[flat])), "element": e, "label": element_name(mesh.element_keys[e]),
                          "xy": length(centroids[e]).tolist(), "face": FACES[int(where[1])] if shell else None, "touches_grip": e in gripped,
                          **held_mark(e)}
        summary["ply_peaks"].append(peak)
    summary["clt"] = classical_laminate_check(solution, applied, reaction_value, angles, units, deck)
    # where the gauge section is read (ADR-0108): at least the stand-off from each tab line, the same distance on every mesh
    reading = gauge_reading(deck, solution)
    near_tab = set(reading["near"]) if reading else set()  # with no gripped node: inside the stand-off, beside the row at the grip
    summary["gauge_reading"] = None if reading is None else {
        "stand_off": float(length(reading["stand_off"])), "fraction": reading["fraction"], "of": reading["of"],
        "tab_lines": [float(length(v)) for v in reading["tab_lines"]], "elements": len(reading["elements"]), "left_out": len(reading["near"])}
    # the element a question with no place named is answered at (ADR-0099 amendment 3): the gauge centre, the element the hand check
    # and the Verification table read (`report.gauge_element`), for a coupon with a gauge section whose centre lies in an element
    centre = gauge_element(deck, solution) if reading is not None else None
    summary["gauge_centre"] = None if centre is None or centre.centre_in_hole else {
        "element": int(centre.index), "label": centre.name, "xy": [float(length(v)) for v in centre.xy], "basis": centre.basis}
    def read_at(found: FailureField, e: int) -> dict[str, Any]:  # where the first ply to fail is read: the centroid, a free edge's point,
        if found.point is None:                                      # or a point on a loading nose's line (amendment 4)
            return {"xy": length(centroids[e]).tolist(), "edge_point": None}
        return {"xy": length(found.edges.xy[found.point]).tolist(), "edge_point": int(found.point)}

    for criterion, found in failures.items():
        e = mesh.element_keys.index(found.element)
        place, touches_grip, tied = fpf_place(deck, solution, found, units)
        summary["fpf"][criterion] = {"factor": float(found.factor), "index": 1.0 / float(found.factor), "element": int(e),
                                     "label": element_name(found.element), "ply": int(found.ply), "angle": float(angles[found.ply - 1]),
                                     "face": found.face, "mode": found.governing_mode, "place": place, "touches_grip": touches_grip,
                                     "near_tab": e in near_tab and not touches_grip, **held_mark(e),
                                     "tied_plies": list(tied), **read_at(found, e)}
    summary["earliest"] = min(failures, key=lambda c: failures[c].factor) if failures else None
    # the same, over the gauge section alone: the number a test is compared with, read past the stand-off from each tab line (ADR-0108)
    summary["fpf_gauge"] = {}
    for criterion, found in gauge_failures(deck, solution, failures, shell, reading).items():
        e = mesh.element_keys.index(found.element)
        place, touches_grip, tied = fpf_place(deck, solution, found, units)
        summary["fpf_gauge"][criterion] = {"factor": float(found.factor), "index": 1.0 / float(found.factor), "element": int(e),
                                           "label": element_name(found.element), "ply": int(found.ply), "angle": float(angles[found.ply - 1]),
                                           "face": found.face, "mode": found.governing_mode, "place": place, "touches_grip": touches_grip,
                                           "near_tab": False, "tied_plies": list(tied), **read_at(found, e)}
    summary["earliest_gauge"] = min(summary["fpf_gauge"], key=lambda c: summary["fpf_gauge"][c]["factor"]) if summary["fpf_gauge"] else None
    # the answer (ADR-0085): per criterion, whether a ply fails at the applied loading, and the loading at which the first one would; a
    # linear model scales every stress with the loading, so the loading at first-ply failure is the factor times what is applied
    every_load = applied["set"] in ("the supports", "the moved region")  # a plate: every load scales together
    for table in (summary["fpf"], summary["fpf_gauge"]):
        for entry in table.values():
            entry.update(answer_of(entry["factor"], summary["applied"], summary["reaction"]["value"], lab["force"], every_load))
    summary["verdict"] = verdict_of(summary["fpf"], summary["fpf_gauge"])
    if method is not None and method.hole_diameter and not method.isotropic and applied.get("dof") == 2 and len(mesh.sections) == 1:
        # an open-hole coupon: its laminate's peak beside the hole, and whether the default hole mesh is measured for one so sharp
        peak = hole_peak(mesh.sections[0].plies)
        summary["hole_peak"] = {"peak": round(peak, 4), "measured_to": HOLE_PEAK_MEASURED, "beyond": bool(peak > HOLE_PEAK_MEASURED)}
    if hole or (method is not None and method.hole_diameter):  # the peak stress at the hole, read at its edge (ADR-0030 amendment 14)
        edge = hole_edge_stress(solution, edges)
        summary["hole_edge"] = None if edge is None else {
            "value": float(stress(edge["value"])), "element": edge["element"], "label": element_name(mesh.element_keys[edge["element"]]),
            "xy": length(edge["xy"]).tolist()}
    inside = reading["elements"] if reading else []

    def extremes_over(elements: Any) -> dict[str, Any]:
        return ply_extremes(stress_12, mises, np.asarray(elements, dtype=int), angles, shell, lambda e: element_name(mesh.element_keys[e]),
                            lambda e: length(centroids[e]).tolist(), stress)

    summary["ply_extremes"] = extremes_over(inside if inside else range(ne))
    summary["ply_extremes"]["basis"] = "gauge" if inside else "whole"
    if inside and summary["verdict"] is None:  # no criterion reports a failure outside the gauge section, so the higher stresses there are kept
        summary["ply_extremes"]["whole"] = extremes_over(range(ne))["overall"]
    flexure = flexure_readings(deck, solution, stress_12, angles, units)
    if flexure is not None:  # a bending coupon's readings on its centre line (ADR-0089 amendment 10)
        summary["flexure"] = flexure
    # the working behind the answer (ADR-0103): for the first ply to fail by each criterion, each step's formula with the values put in
    worked = working_of(solution, field, summary, units, edges)
    if worked is not None:
        summary["working"] = worked
    if method is not None and applied["dof"] == 2 and len(mesh.sections) == 1:
        # the force along the coupon: the moving grip's reaction under a displacement, the applied total under a force (ADR-0072)
        force = reaction_value if applied["set"] == "the top grip" else float(applied["value"])
        probes = {name[len("Probe-"):]: mesh.node(keys[0]) for name, keys in deck.nsets.items() if name.startswith("Probe-") and len(keys) == 1}
        basis, found = ("the gauge section", summary["fpf_gauge"]) if summary["fpf_gauge"] else ("the whole coupon", summary["fpf"])
        summary["test_method"] = method_summary(method, mesh.xy, displacement, probes, force, mesh.sections[0].plies, found, basis, units,
                                                [node_name(k) for k in mesh.node_keys])

    section_force_out, stress_12_out, mises_out, displacement_out = per_length(section_force), stress(stress_12), stress(mises), length(displacement)
    strain_average = nodal_averages(corners, n, strain, held)
    section_force_average = nodal_averages(corners, n, section_force_out, held)
    # the stress of the whole laminate, the section force over its thickness, in the model's axes: one picture with no ply to choose
    laminate_out = stress(_finite("laminate stress", laminate_stress(solution)))
    laminate_average = nodal_averages(corners, n, laminate_out, held)
    stress_12_average = nodal_averages(corners, n, stress_12_out, held)
    stress_xy_out = stress(stress_xy)
    mises_average = nodal_averages(corners, n, mises_out, held)
    averages: dict[str, Any] = {
        "strain": rounded(strain_average), "section_force": rounded(section_force_average), "laminate_stress": rounded(laminate_average),
        "ply_stress_12": rounded(stress_12_average), "ply_mises": rounded(mises_average),
        "failure_index": failure_average,
    }
    element: dict[str, Any] = {
        "strain": rounded(strain), "section_force": rounded(section_force_out), "laminate_stress": rounded(laminate_out),
        "centroids": rounded(length(centroids)),
        "ply": {"stress_12": rounded(stress_12_out), "stress_xy": rounded(stress_xy_out), "strain_12": rounded(strain_12), "mises": rounded(mises_out),
                "invariants": {name: rounded(stress(values)) for name, values in invariants.items()}},
        "failure": failure, "modes": list(MODES),
    }
    nodal: dict[str, Any] = {"displacement": rounded(displacement_out), "magnitude": rounded(length(magnitude)), "reaction": rounded(reaction)}

    # the ends of every field the viewer can show, as written above: the element values and the display averages apart (ADR-0063)
    # an element clamped inside a grip is left out of the element values' ends too, as it is out of the averages (ADR-0063 amendment 4)
    def both(element_values: np.ndarray, average_values: np.ndarray) -> dict[str, list]:
        return {"element": span(element_values[free]), "nodal": span(average_values)}

    ranges: dict[str, Any] = {"u_mag": {"nodal": span(length(magnitude))}}
    for i, name in enumerate(("u_x", "u_y", "u_z")[:translations]):
        ranges[name] = {"nodal": span(displacement_out[:, i])}
    for i, name in enumerate(("eps_x", "eps_y", "gamma_xy")):
        ranges[name] = both(strain[:, i], strain_average[:, i])
    for i, name in enumerate(("N_x", "N_y", "N_xy")):
        ranges[name] = both(section_force_out[:, i], section_force_average[:, i])
    for i, name in enumerate(("S_x", "S_y", "S_xy")):
        ranges[name] = both(laminate_out[:, i], laminate_average[:, i])
    for i, name in enumerate(STRESS_NAMES):
        ranges[name] = {"element": per_ply_spans(stress_12_out[free][..., i]), "nodal": per_ply_spans(stress_12_average[..., i])}
    ranges["mises"] = {"element": per_ply_spans(mises_out[free]), "nodal": per_ply_spans(mises_average)}
    for name, values in invariants.items():
        ranges[name] = {"element": per_ply_spans(stress(values)[free])}
    # the ply's stress in the laminate axes (ADR-0066 amendment 3): element values only, as written above, no display averages
    for i, name in enumerate(LAMINATE_STRESS_NAMES):
        ranges[name] = {"element": per_ply_spans(stress_xy_out[free][..., i])}
    ranges["failure_index"] = failure_ranges
    ranges["failure_index_ply"] = failure_ply_ranges

    if shell:
        curvature = _finite("curvature", solution.curvature)
        moment = _finite("moment", solution.moment)
        shear_force = _finite("shear force", solution.shear_force)
        curvature_out, shear_force_out = curvature_units(curvature), per_length(shear_force)
        curvature_average = nodal_averages(corners, n, curvature_out, held)
        moment_average = nodal_averages(corners, n, moment, held)
        shear_force_average = nodal_averages(corners, n, shear_force_out, held)
        element.update({"curvature": rounded(curvature_out), "moment": rounded(moment), "shear_force": rounded(shear_force_out),
                        "shear_strain": rounded(_finite("shear strain", solution.shear_strain))})
        nodal["rotation"] = rounded(rotation)
        nodal["moment_reaction"] = rounded(solution.reaction[:, 3:5])
        averages.update({"curvature": rounded(curvature_average), "moment": rounded(moment_average), "shear_force": rounded(shear_force_average)})
        for i, name in enumerate(("theta_x", "theta_y")):
            ranges[name] = {"nodal": span(rotation[:, i])}
        for i, name in enumerate(("kappa_x", "kappa_y", "kappa_xy")):
            ranges[name] = both(curvature_out[:, i], curvature_average[:, i])
        for i, name in enumerate(("M_x", "M_y", "M_xy")):
            ranges[name] = both(moment[:, i], moment_average[:, i])
        for i, name in enumerate(("Q_x", "Q_y")):
            ranges[name] = both(shear_force_out[:, i], shear_force_average[:, i])
        # each ply's shear stress through the thickness on its two faces, from the shear forces by the plies' equilibrium (ADR-0053
        # amendment 2): in the ply's material axes for the viewer and the probe, and in the laminate axes beside them
        shear = transverse_shear_stresses(solution)
        shear_12 = stress(_finite("transverse shear stress", np.stack(shear["12"])))
        shear_12_average = nodal_averages(corners, n, shear_12, held)
        element["ply"]["transverse_shear_12"] = rounded(shear_12)
        shear_xy = stress(_finite("transverse shear stress", np.stack(shear["xy"])))
        element["ply"]["transverse_shear_xy"] = rounded(shear_xy)
        # and at each ply's mid-height, so a height inside a ply is read on the ply's own parabola (ADR-0181 amendment 6)
        element["ply"]["transverse_shear_12_mid"] = rounded(stress(_finite("transverse shear stress", np.stack(shear["12_mid"]))))
        element["ply"]["transverse_shear_xy_mid"] = rounded(stress(_finite("transverse shear stress", np.stack(shear["xy_mid"]))))
        averages["ply_transverse_shear_12"] = rounded(shear_12_average)
        for i, name in enumerate(TRANSVERSE_SHEAR):
            ranges[name] = {"element": per_ply_spans(shear_12[free][..., i]), "nodal": per_ply_spans(shear_12_average[..., i])}
        for i, name in enumerate(LAMINATE_SHEAR_NAMES):  # in the laminate axes (ADR-0066 amendment 3): element values only
            ranges[name] = {"element": per_ply_spans(shear_xy[free][..., i])}
    nodal["averages"] = averages
    nodal["averages_note"] = ("display averages: the mean over the elements sharing each node, for smooth contours, leaving out the elements "
                              "clamped inside a grip (mesh.held_elements); the element values are the result")

    data: dict[str, Any] = {
        "units": units, "labels": {**lab, "strain": "-", "ratio": "-"},
        "coupon": coupon or {},
        "kernel": "shell" if shell else "membrane",
        "mesh": {"nodes": rounded(length(mesh.xy)), "quads": corners.tolist(), "node_labels": [node_name(k) for k in mesh.node_keys],
                 "element_labels": [element_name(k) for k in mesh.element_keys],
                 "node_sets": {name: [mesh.node(key) for key in keys] for name, keys in deck.nsets.items()},
                 "element_sets": {name: [mesh.element(key) for key in keys] for name, keys in deck.elsets.items()},
                 "gauge_elements": list(reading["elements"]) if reading else None,  # where the gauge section is read (ADR-0108)
                 "held_elements": np.flatnonzero(held).tolist(),  # clamped inside a grip: drawn as the grip, not by value (ADR-0063 amendment 4)
                 "node_count": n, "element_count": ne, "plies": int(plies), "angles": angles.tolist(), "faces": list(FACES) if shell else None,
                 "translations": translations,
                 # each ply's thickness, bottom first, where one section covers the model: what a height through the laminate is placed by
                 # (`places.through`, ADR-0181); null with several sections
                 "ply_thickness": rounded(length([ply.thickness_m for ply in mesh.sections[0].plies])) if len(mesh.sections) == 1 else None},
        "nodal": nodal,
        "element": element,
        "ranges": ranges,
        "ranges_note": "the smallest and largest value of each field as written here, element values and display averages apart, per ply and face "
                       "where the field is per ply, the elements clamped inside a grip left out of every field but the displacement: the legend's ends",
        "summary": summary,
    }
    if touching_held is not None:
        # a plate without grips (`report.plate_without_grips`, ADR-0108 amendments 5 and 6): its supports are no grips, whatever its node
        # sets are named, so a reader marks an element by these lists and not by a set's name: the elements with a held node, where the
        # value changes as the mesh is refined, and among them those with a node where a held edge meets a free one, where it has no
        # single value. A coupon has neither key: its grips are its `Grip-` node sets.
        data["mesh"]["touching_held"] = sorted(touching_held | at_corner)
        data["mesh"]["at_held_corners"] = sorted(at_corner)
    if quality is not None:
        data["quality"] = quality_summary(quality)
    return data
