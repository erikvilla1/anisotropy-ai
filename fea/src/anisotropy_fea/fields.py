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
A plate has no grips and no gauge section. One pulled in its plane, square to a clamped edge that ends at a free one, is read away from
that corner (ADR-0108 amendments 2 and 4, `held_corners`): the point where the held run ends has the same unbounded stress, so the
elements within a quarter of the plate's smaller side of it are set apart, and a failure there that comes earlier is reported apart.
It is so read only where the answer read three eighths of that side away is the same (amendment 5); a plate whose answer would move
with the stand-off, that bends, or is loaded in its plane any other way, is read over the whole model.
Every number comes from the solve; a non-finite one is refused.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

import numpy as np

from anisotropy_engine.failure import CRITERIA
from anisotropy_engine.response import Loads, midplane_response, ply_surfaces

from .cases import element_name
from .mesh import KernelError
from .model import Deck, all_boundaries, node_name, resolve_elements, resolve_nodes
from .quality import QualityField, quality_summary
from .recovery import (FACES, FailureField, PlyField, deck_f12_star, element_ply_states, laminate_stress, ply_invariants, ply_mises, ply_ratio_per_ply,
                       strength_ratios)
from .report import PLATE_EDGES, edge_widths, fpf_place, gauge_element, gripped_groups, held_nodes
from .results import ShellSolution, Solution
from .shell import needs_shell
from .test_quantities import MethodInputs, method_summary
from .units import UNIT_LABEL, from_si
from .working import working_of

MODES = ("longitudinal tension", "longitudinal compression", "transverse tension", "transverse compression", "in-plane shear", "interactive",
         "none")  # the engine's governing modes; "none" is an unstressed ply, whose ratio is infinite
STRESS_NAMES = ("S11", "S22", "S12")  # the material-axis stress components, as the team's CAE exports name them
DIGITS = 9  # significant digits written for the arrays; the summary keeps full precision
SENSE = {2: ("in tension", "in compression"), 3: ("lifting the coupon", "pressing the coupon down")}  # by the sign of the reaction, positive first
GAUGE_STAND_OFF = 0.25  # of the smaller of the coupon's width and its gauge length: how far from a tab line the gauge section is read (ADR-0108)
CORNER_STAND_OFF = 0.25  # of the smaller of a plate's width and length: how far from a held corner a plate's answer is read (ADR-0108 amendment 2)
CORNER_CHECK = 0.375  # of the same side: where a plate's answer is read again; it is read away from its corners only where the two agree (amendment 5)
CORNER_AGREEMENT = 0.005  # how much higher, relatively, any criterion's factor may read at CORNER_CHECK than at the stand-off and still agree (amendment 5)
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
            pressure = next(load.value for step in deck.steps for load in step.dloads)
            return {"control": "pressure", "value": pressure, "dof": 3, "set": "the supports", "nodes": [i for i in range(mesh.node_count) if solution.reaction[i, 2] != 0.0],
                    "direction": "on the whole plate, against its normal" if pressure > 0 else "on the whole plate, along its normal", "total_force": float(forces[2])}
        if forces[2] != 0.0:
            return {"control": "force", "value": float(forces[2]), "dof": 3, "set": "the supports",
                    "nodes": [i for i in range(mesh.node_count) if solution.reaction[i, 2] != 0.0], "direction": "along z"}
    try:
        bottom, top = gripped_groups(deck, solution)
    except KernelError:  # a plate loaded in its plane (ADR-0054): the loads say what is applied, every support carries the reaction
        forces = applied_forces(deck, solution)
        dof = int(np.argmax(np.abs(forces[:2]))) + 1 if np.any(forces[:2] != 0.0) else 2
        held = [i for i in range(mesh.node_count) if solution.reaction[i, dof - 1] != 0.0]
        if forces[dof - 1] != 0.0:
            return {"control": "force", "value": float(forces[dof - 1]), "dof": dof, "set": "the supports", "nodes": held, "direction": f"along {'xyz'[dof - 1]}"}
        moved = {}
        for boundary in all_boundaries(deck):
            if boundary.value != 0.0 and boundary.dof_first <= 2:
                for key in resolve_nodes(deck, boundary.target, boundary.line):
                    moved[mesh.node(key)] = (boundary.dof_first, boundary.value)
        if moved:
            dof, value = next(iter(moved.values()))
            return {"control": "displacement", "value": value, "dof": dof, "set": "the moved region", "nodes": sorted(moved), "direction": f"along {'xyz'[dof - 1]}"}
        return {"control": "force", "value": 0.0, "dof": 2, "set": "the supports", "nodes": held, "direction": "along y"}
    pull = float(np.mean(list(top.values())) - np.mean(list(bottom.values())))
    if pull != 0.0:
        return {"control": "displacement", "value": pull, "dof": 2, "set": "the top grip", "nodes": sorted(top), "direction": "along the coupon"}
    total = float(sum(load.value for step in deck.steps for load in step.cloads if load.dof == 2))
    return {"control": "force", "value": total, "dof": 2, "set": "the top grip", "nodes": sorted(top), "direction": "along the coupon"}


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
    """The held runs along a plate's four edges and where they end (ADR-0108 amendments 2 and 4). A run, per edge: the nodes that hold a
    direction in the plane (x or y, fixed or moved by a set amount) together with a neighbour along that edge, with the directions so
    held; a node held alone, as a point that stops the plate sliding, starts none. An end, as (node, edge):

    - in the middle of an edge, a node of a run whose next node along the edge does not hold a direction the run holds: a held stretch
      of the edge stops there;
    - at a corner of the plate, the node only where the run along one edge holds both x and y and the next node along the other edge
      holds neither: a clamped edge that ends at a free one. A clamped edge that meets a symmetry plane (the other edge held across
      itself) goes on clamped across the plane, an edge held in one direction that ends at a free edge is itself such a plane cut by a
      straight free edge, and two held edges that meet hold the corner together: none of the three is an end."""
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


def pulled_square(deck: Deck, mesh: Any, runs: dict[str, dict[int, set[int]]], ends: list[tuple[int, str]]) -> bool:
    """Whether a plate is loaded the way the corner rule is shown for (ADR-0108 amendment 4), read from its loads and supports alone:

    - it stays in its plane: no pressure, no force, moment or set value out of the plane, and a symmetric layup (`shell.needs_shell`);
    - every force and every set motion in the plane acts along one axis, x or y: the pull;
    - every held run that ends lies on an edge square to the pull, so nothing pushes along a clamped edge;
    - the pull passes through the middle of those runs: its moment about it is nothing.

    A plate that bends, is pushed along its clamped edge or is pulled off its middle has its largest stress at the clamped edge or at
    that corner itself, and setting the corner apart would read less than the plate carries. A plate that passes may still have its
    answer set by the stand-off, where the field the clamp sets reaches further than a quarter of the plate's smaller side (a plate
    wider than it is long, a half model): `held_corners` reads it at two stand-offs to tell (ADR-0108 amendment 5)."""
    if needs_shell(deck):
        return False
    pulls: dict[int, list[tuple[int, float]]] = {1: [], 2: []}  # per axis: (node, force) and (node, set motion) apart, below
    moves: dict[int, list[tuple[int, float]]] = {1: [], 2: []}
    for step in deck.steps:
        if step.dloads:
            return False
        for load in step.cloads:
            if load.value == 0.0:
                continue
            if load.dof not in (1, 2):
                return False
            pulls[load.dof] += [(mesh.node(key), load.value) for key in resolve_nodes(deck, load.target, load.line)]
    for boundary in all_boundaries(deck):
        if boundary.value == 0.0:
            continue
        if boundary.dof_first != boundary.dof_last or boundary.dof_first not in (1, 2):
            return False
        moves[boundary.dof_first] += [(mesh.node(key), boundary.value) for key in resolve_nodes(deck, boundary.target, boundary.line)]
    axes = [axis for axis in (1, 2) if pulls[axis] or moves[axis]]
    if len(axes) != 1:
        return False
    pull = axes[0]
    square = ("Edge-Bottom", "Edge-Top") if pull == 2 else ("Edge-Left", "Edge-Right")
    if not ends or any(edge not in square for _, edge in ends):
        return False
    across = mesh.xy[:, 2 - pull]  # the coordinate along the clamped edge: x for a pull along y
    carrying = [node for edge in square for node, dofs in runs[edge].items() if pull in dofs]
    if not carrying:
        return False
    middle = 0.5 * (float(across[carrying].min()) + float(across[carrying].max()))
    extent = float(np.ptp(mesh.xy[:, 0])) + float(np.ptp(mesh.xy[:, 1]))
    for weighted in (pulls[pull], moves[pull]):
        moment = sum(value * (float(across[node]) - middle) for node, value in weighted)
        if abs(moment) > 1e-6 * extent * sum(abs(value) for _, value in weighted):
            return False
    return True


def corner_reading(deck: Deck, solution: Solution, fraction: float) -> dict[str, Any] | None:
    """The elements of a plate pulled square to a clamped edge (`pulled_square`) that lie at least `fraction` of its smaller side from
    every held corner, a point on its edge where a held run ends (`held_runs`), in SI: `elements` the elements read, `near` those whose
    centroid is nearer than `stand_off` to such a point or that have it as a corner, `of` the side the stand-off is a fraction of, and
    `points` the held corners. Geometry alone: whether the answer read there is the plate's is `held_corners`'s question. None for a
    deck that is no plate (not the four edges), for one with a gauge section between grips (`gauge_reading`; a `Gauge` element set
    alone, which a plate with tab regions has, is no gauge section without the grips), for one with no such point, for one loaded any
    other way, or when nothing would be left to read."""
    if not all(name in deck.nsets for name in PLATE_EDGES) or gauge_reading(deck, solution) is not None:
        return None
    mesh = solution.mesh
    runs, found = held_runs(deck, mesh)
    ends = {node for node, _ in found}
    if not ends or not pulled_square(deck, mesh, runs, found):
        return None
    outline = sorted({mesh.node(key) for name in PLATE_EDGES for key in deck.nsets[name]})
    width = float(mesh.xy[outline, 0].max() - mesh.xy[outline, 0].min())
    length = float(mesh.xy[outline, 1].max() - mesh.xy[outline, 1].min())
    if width <= 0.0 or length <= 0.0:
        return None
    stand_off = fraction * min(width, length)
    points = mesh.xy[sorted(ends)]
    centroids = mesh.xy[mesh.connectivity[:, :4]].mean(axis=1)
    distance = np.min(np.linalg.norm(centroids[:, None, :] - points[None, :, :], axis=2), axis=1)
    slack = 1e-6 * min(width, length)  # a centroid on the circle itself is read, whatever the round-off
    touches = np.array([bool(ends & set(mesh.connectivity[e, :4].tolist())) for e in range(mesh.element_count)])
    near_mask = (distance < stand_off - slack) | touches
    inside = [int(e) for e in np.flatnonzero(~near_mask)]
    if not inside:
        return None
    return {"elements": inside, "near": [int(e) for e in np.flatnonzero(near_mask)], "stand_off": stand_off, "fraction": fraction,
            "of": "width" if width <= length else "length", "points": [[float(x), float(y)] for x, y in points]}


def held_corners(deck: Deck, solution: Solution, failures: dict[str, FailureField] | None = None) -> dict[str, Any] | None:
    """Where a plate's answer is read (ADR-0108 amendments 2, 4 and 5), in SI: away from every held corner, a point on its edge where a
    held run ends (`held_runs`: a clamped edge meeting a free one, the ends of a held stretch of an edge), when the plate is pulled in
    its plane, square to that edge and through its middle (`pulled_square`), and only where the answer read there does not depend on
    how far away it is read. At such a point the model's stress has no finite value, as at a coupon's tab line (ADR-0108), so the
    elements within `stand_off` of it, a quarter of the plate's smaller side, and the elements with that node as a corner are set apart
    (`near`); `elements` holds the rest (`corner_reading`). The answer is read again at CORNER_CHECK of the same side (`check`), and by
    every criterion the deck allows (`failures`, every one when not given) its smallest factor there must be within CORNER_AGREEMENT of
    its smallest factor past the stand-off. Where the plate's own field rises toward the corner over a distance the stand-off cuts into,
    as on a plate wider than it is long, a strip clamped along its long side, a half model or a held stretch in the middle of an edge,
    the largest value left lies on the rim of whatever stand-off is chosen and the two readings part: None, and the plate is read over
    the whole model, as before the corner rule. None too for every deck `corner_reading` gives none, for one with no criterion to read,
    and when nothing would be left to read at CORNER_CHECK."""
    reading = corner_reading(deck, solution, CORNER_STAND_OFF)
    if reading is None:
        return None
    further = corner_reading(deck, solution, CORNER_CHECK)
    if further is None:
        return None
    if failures is None:
        failures = failures_of(deck, solution, element_ply_states(solution))
    compared = 0
    for found in failures.values():
        worst = np.stack(found.ratio).reshape(len(found.ratio), -1).min(axis=1)  # each element's smallest factor over its plies and faces
        here, there = float(worst[reading["elements"]].min()), float(worst[further["elements"]].min())
        if not math.isfinite(here):
            continue  # unstressed past the stand-off: nothing to compare by this criterion
        if not there <= (1.0 + CORNER_AGREEMENT) * here:
            return None
        compared += 1
    if not compared:
        return None
    return {**reading, "check": {"stand_off": further["stand_off"], "fraction": CORNER_CHECK}}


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


def classical_laminate_check(solution: Solution, applied: dict[str, Any], reaction_si: float, angles: np.ndarray, units: str,
                             deck: Deck | None = None) -> dict[str, Any] | None:
    """Classical laminate theory for a gripped coupon pulled or pushed along its length (ADR-0066): the reaction over the width as N_y with
    N_x = N_xy = 0 (free edges), the mid-plane strain from the laminate's ABD and every ply's stresses in its fibre axes at its middle, so
    the engineer's hand check sits beside the two solvers in the fields' units. None for another loading (a plate, a bending coupon) or
    a mesh of more than one laminate; the same column the Summary leaves empty. A coupon that narrows (a dog-bone, ADR-0075, read from the
    deck's edge rows) carries the reaction over its narrowest width, where the gauge is."""
    mesh = solution.mesh
    if applied.get("dof") != 2 or applied.get("set") != "the top grip" or len(mesh.sections) != 1:
        return None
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
        out[criterion] = dataclasses.replace(found, factor=float(per_ply[i, k]), element=solution.mesh.element_keys[e], ply=k + 1, governing_mode=mode, face=face)
    return out


def failures_of(deck: Deck, solution: Solution, field: PlyField, criteria: tuple[str, ...] | None = None) -> dict[str, FailureField]:
    """The strength ratios by every criterion the deck allows, or by the criteria named (each must be computable)."""
    f12_star = deck_f12_star(deck)
    out: dict[str, FailureField] = {}
    for criterion in (criteria if criteria is not None else tuple(c for c in CRITERIA if c != "max_strain")):
        try:
            out[criterion] = strength_ratios(solution, criterion, f12_star, field)
        except KernelError:
            if criteria is not None:
                raise
    return out


def answer_of(factor: float, applied: dict[str, Any], reaction: float, force_unit: str, every_load: bool) -> dict[str, Any]:
    """Whether a ply fails at the applied loading by one criterion, and the loading at its first-ply failure (ADR-0085): the factor R
    times the applied value and times the reaction, in the fields' units. R at or below 1 fails: the failure index 1/R has reached 1. A
    plate's every load scales with R together."""
    if not math.isfinite(factor):
        return {"fails": False, "at_failure": None}
    return {"fails": bool(factor <= 1.0),
            "at_failure": {"applied": float(factor * applied["value"]), "unit": applied["unit"], "reaction": float(factor * reaction),
                           "reaction_unit": force_unit, "every_load": every_load}}


BASIS_TABLES = {"gauge": "fpf_gauge", "away": "fpf_away", "whole": "fpf"}  # the summary's table each basis of the answer is read from


def verdict_of(whole: dict[str, dict[str, Any]], gauge: dict[str, dict[str, Any]], away: dict[str, dict[str, Any]] | None = None) -> dict[str, Any] | None:
    """The answer's basis and its earliest criterion (ADR-0085): the gauge section, read past the stand-off from each tab line (ADR-0108),
    when the coupon has one (the number a test coupon that breaks in its gauge is compared with); a plate away from its held corners
    (`held_corners`, ADR-0108 amendments 2, 4 and 5) when the rule holds for it; the whole model otherwise (a plate that bends, one with
    no clamped edge ending at a free one, one whose answer away from it would move with the stand-off, a bending coupon). A failure elsewhere that comes earlier, at the clamped edge of a grip, within the stand-off of a tab line (`near_tab`) or of
    a held corner (`near_corner`), is reported apart as `outside_earlier`. None without a criterion."""
    table, basis = (gauge, "gauge") if gauge else (away, "away") if away else (whole, "whole")
    if not table:
        return None
    earliest = min(table, key=lambda c: table[c]["factor"])
    factor = float(table[earliest]["factor"])
    out: dict[str, Any] = {"basis": basis, "earliest": earliest, "factor": factor, "fails": bool(factor <= 1.0), "outside_earlier": None}
    if basis != "whole" and whole:
        first = min(whole, key=lambda c: whole[c]["factor"])
        w = whole[first]
        if w["factor"] < factor:
            out["outside_earlier"] = {"criterion": first, "factor": float(w["factor"]), "fails": bool(w["factor"] <= 1.0), "element": w["element"],
                                      "label": w["label"], "ply": w["ply"], "angle": w["angle"], "face": w["face"], "mode": w["mode"],
                                      "place": w["place"], "touches_grip": w["touches_grip"], "near_tab": bool(w.get("near_tab", False)),
                                      "near_corner": bool(w.get("near_corner", False)), "xy": w["xy"]}
    return out


FOLLOW_FROM = 0.5
"""The deflection over the thickness past which a linear solve of a plate overstates it by about a tenth or more, so its shape is worth
following (ADR-0142): the clamped plate of `tests/fixtures/studio-followed/` is 10 % over at a linear deflection of half its thickness."""


def run_answer(summary: dict[str, Any]) -> dict[str, Any] | None:
    """A result's answer in a few values, for a list of past runs (ADR-0109): whether a ply fails at the applied loading, the factor, the
    criterion that governs and the ply it names, on the verdict's basis. Picked from the summary as written; None without a verdict. A
    followed plate's says so (`followed`): its answer does not scale with the load."""
    verdict = summary.get("verdict")
    if not verdict:
        return None
    first = summary[BASIS_TABLES[verdict["basis"]]][verdict["earliest"]]
    answer = {"basis": verdict["basis"], "criterion": verdict["earliest"], "fails": bool(verdict["fails"]), "factor": float(verdict["factor"]),
              "ply": int(first["ply"]), "angle": float(first["angle"]), "face": first["face"]}
    if summary.get("followed"):  # a plate whose shape was followed (ADR-0142): the factor is one over the failure index, no multiple of the load
        answer["followed"] = True
    return answer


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


def isotropic_only(deck: Deck) -> bool:
    """Every section is one layer of an isotropic material (ADR-0075): a plastic, whose "ply" is the coupon itself, axis 1 along its length."""
    sections = [section for part in deck.parts.values() for section in part.sections]
    return bool(sections) and all(len(section.layers) == 1 and (material := deck.materials.get(section.layers[0].material)) is not None
                                  and material.elastic is not None and material.elastic.kind == "ISOTROPIC" for section in sections)


def field_data(deck: Deck, solution: Solution, units: str, criteria: tuple[str, ...] | None = None, quality: QualityField | None = None,
               coupon: dict[str, Any] | None = None, method: MethodInputs | None = None, corner_rule: bool = True) -> dict[str, Any]:
    """The solved deck as the viewer reads it. `criteria` names the first-ply-failure criteria to report (default: every one the deck
    allows); `coupon` is the identity the preview carries, passed through; `method`, from `test_quantities.method_inputs(spec)`, adds the
    test-method quantities as `summary["test_method"]` (ADR-0072) for a coupon that names a standard or states a strain measurement.
    `corner_rule` off keeps a plate on the whole-model reading whatever its corners: a plate solved with nonlinear geometry is read so
    (ADR-0108 amendment 4)."""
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
    stress_xy = _finite("ply stress", np.stack(field.stress_xy))
    strain_12 = _finite("ply strain", np.stack(field.strain_12))
    mises = _finite("ply Mises", np.stack(ply_mises(field))[..., 0])  # (ne, plies) or (ne, plies, 2)
    # Tresca, the three principal stresses and the pressure of each ply, what Abaqus prints beside Mises (ADR-0066 amendment 2): element
    # values only, no display averages, so the file grows by five per-ply arrays
    invariants = {name: _finite(f"ply {name}", np.stack(values)) for name, values in ply_invariants(field).items()}
    failures = failures_of(deck, solution, field, criteria)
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
                     "sense": (SUPPORT_SENSE if applied["set"] in ("the supports", "the moved region") else SENSE)[dof][0 if reaction_value > 0 else 1]},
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
    # grips when it touches a held node (ADR-0108 amendment 5), where the value changes as the mesh is refined
    gripped = elements_touching_grips(deck, solution)
    touching_held = elements_touching_held(deck, solution)

    def held_mark(e: int) -> dict[str, bool]:
        return {} if touching_held is None else {"touches_held": e in touching_held}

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
    # a plate's answer, read away from its held corners (ADR-0108 amendments 2, 4 and 5): the same stand-off from every point where a
    # held run ends, for a plate pulled in its plane and solved linear whose answer there does not depend on the stand-off, judged by
    # every criterion the deck allows whichever are reported, so the basis is the plate's and not the choice of criteria
    corners_read = held_corners(deck, solution, failures if criteria is None else None) if reading is None and corner_rule else None
    near_corner = set(corners_read["near"]) if corners_read else set()
    summary["held_corners"] = None if corners_read is None else {
        "stand_off": float(length(corners_read["stand_off"])), "fraction": corners_read["fraction"], "of": corners_read["of"],
        "corners": [length(point).tolist() for point in corners_read["points"]], "elements": len(corners_read["elements"]),
        "left_out": len(corners_read["near"])}
    # the element a question with no place named is answered at (ADR-0099 amendment 3): the gauge centre, the element the hand check
    # and the Verification table read (`report.gauge_element`), for a coupon with a gauge section whose centre lies in an element
    centre = gauge_element(deck, solution) if reading is not None else None
    summary["gauge_centre"] = None if centre is None or centre.centre_in_hole else {
        "element": int(centre.index), "label": centre.name, "xy": [float(length(v)) for v in centre.xy], "basis": centre.basis}
    for criterion, found in failures.items():
        e = mesh.element_keys.index(found.element)
        place, touches_grip, tied = fpf_place(deck, solution, found, units)
        summary["fpf"][criterion] = {"factor": float(found.factor), "index": 1.0 / float(found.factor), "element": int(e),
                                     "label": element_name(found.element), "ply": int(found.ply), "angle": float(angles[found.ply - 1]),
                                     "face": found.face, "mode": found.governing_mode, "place": place, "touches_grip": touches_grip,
                                     "near_tab": e in near_tab and not touches_grip, "near_corner": e in near_corner, **held_mark(e),
                                     "tied_plies": list(tied), "xy": length(centroids[e]).tolist()}
    summary["earliest"] = min(failures, key=lambda c: failures[c].factor) if failures else None
    # the same, over the gauge section alone: the number a test is compared with, read past the stand-off from each tab line (ADR-0108)
    summary["fpf_gauge"] = {}
    for criterion, found in gauge_failures(deck, solution, failures, shell, reading).items():
        e = mesh.element_keys.index(found.element)
        place, touches_grip, tied = fpf_place(deck, solution, found, units)
        summary["fpf_gauge"][criterion] = {"factor": float(found.factor), "index": 1.0 / float(found.factor), "element": int(e),
                                           "label": element_name(found.element), "ply": int(found.ply), "angle": float(angles[found.ply - 1]),
                                           "face": found.face, "mode": found.governing_mode, "place": place, "touches_grip": touches_grip,
                                           "near_tab": False, "tied_plies": list(tied), "xy": length(centroids[e]).tolist()}
    summary["earliest_gauge"] = min(summary["fpf_gauge"], key=lambda c: summary["fpf_gauge"][c]["factor"]) if summary["fpf_gauge"] else None
    # the same, over a plate away from its held corners (ADR-0108 amendment 2)
    summary["fpf_away"] = {}
    if corners_read is not None:
        for criterion, found in gauge_failures(deck, solution, failures, shell, corners_read).items():
            e = mesh.element_keys.index(found.element)
            place, touches_grip, tied = fpf_place(deck, solution, found, units)
            summary["fpf_away"][criterion] = {"factor": float(found.factor), "index": 1.0 / float(found.factor), "element": int(e),
                                              "label": element_name(found.element), "ply": int(found.ply), "angle": float(angles[found.ply - 1]),
                                              "face": found.face, "mode": found.governing_mode, "place": place, "touches_grip": touches_grip,
                                              "near_tab": False, "near_corner": False, "tied_plies": list(tied), "xy": length(centroids[e]).tolist()}
    summary["earliest_away"] = min(summary["fpf_away"], key=lambda c: summary["fpf_away"][c]["factor"]) if summary["fpf_away"] else None
    # the answer (ADR-0085): per criterion, whether a ply fails at the applied loading, and the loading at which the first one would; a
    # linear model scales every stress with the loading, so the loading at first-ply failure is the factor times what is applied
    every_load = applied["set"] in ("the supports", "the moved region")  # a plate: every load scales together
    for table in (summary["fpf"], summary["fpf_gauge"], summary["fpf_away"]):
        for entry in table.values():
            entry.update(answer_of(entry["factor"], summary["applied"], summary["reaction"]["value"], lab["force"], every_load))
    summary["verdict"] = verdict_of(summary["fpf"], summary["fpf_gauge"], summary["fpf_away"])
    inside = reading["elements"] if reading else corners_read["elements"] if corners_read else []
    summary["ply_extremes"] = ply_extremes(stress_12, mises, np.asarray(inside if inside else range(ne), dtype=int), angles, shell,
                                           lambda e: element_name(mesh.element_keys[e]), lambda e: length(centroids[e]).tolist(), stress)
    summary["ply_extremes"]["basis"] = "gauge" if reading and inside else "away" if inside else "whole"
    # the working behind the answer (ADR-0103): for the first ply to fail by each criterion, each step's formula with the values put in
    worked = working_of(solution, field, summary, units)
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
    mises_average = nodal_averages(corners, n, mises_out, held)
    averages: dict[str, Any] = {
        "strain": rounded(strain_average), "section_force": rounded(section_force_average), "laminate_stress": rounded(laminate_average),
        "ply_stress_12": rounded(stress_12_average), "ply_mises": rounded(mises_average),
        "failure_index": failure_average,
    }
    element: dict[str, Any] = {
        "strain": rounded(strain), "section_force": rounded(section_force_out), "laminate_stress": rounded(laminate_out),
        "centroids": rounded(length(centroids)),
        "ply": {"stress_12": rounded(stress_12_out), "stress_xy": rounded(stress(stress_xy)), "strain_12": rounded(strain_12), "mises": rounded(mises_out),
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
                 # where a plate is read, away from its held corners (ADR-0108 amendments 2 and 4); None for a model the rule does not hold for
                 "away_elements": list(corners_read["elements"]) if corners_read else None,
                 "held_elements": np.flatnonzero(held).tolist(),  # clamped inside a grip: drawn as the grip, not by value (ADR-0063 amendment 4)
                 "node_count": n, "element_count": ne, "plies": int(plies), "angles": angles.tolist(), "faces": list(FACES) if shell else None,
                 "translations": translations},
        "nodal": nodal,
        "element": element,
        "ranges": ranges,
        "ranges_note": "the smallest and largest value of each field as written here, element values and display averages apart, per ply and face "
                       "where the field is per ply, the elements clamped inside a grip left out of every field but the displacement: the legend's ends",
        "summary": summary,
    }
    if quality is not None:
        data["quality"] = quality_summary(quality)
    return data
