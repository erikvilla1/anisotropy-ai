"""The ply states at a free edge, carried there from the element centroids, for the strength check (ADR-0085 amendment 2).

The kernel reads each element's strain at its centroid, half an element in from the model's edge. Where the stress rises toward a
free edge, as beside a hole, every centroid reads below the edge, and a strength check read at the centroids finds the first ply to
fail too late. So the answer is also read at the middle of each element side that lies on a free edge, with the strain there carried
from the centroids of the column of elements behind that side: the element, the element across its opposite side, and the one across
that one's, three centroids at their distances from the side, a quadratic through them evaluated at the side (the reading the
open-hole benchmark sets for Kt at a hole: the three ligament centroids nearest the hole carried to r = R). The strain is carried, not the stress,
so each ply's stress follows from the strain by its own stiffness as at a centroid, and the criterion means what it means there. A
strain that is constant or linear along the column is carried unchanged, so an edge under a uniform state reads what its centroids read.

A side is on a free edge when no other element shares it and no support, load or coupling acts on either of its nodes. It is read only
where the field is smooth: every element of its column is of the side's own laminate, none carries a node a support, load or coupling
acts on, and none is clamped inside a grip, so the stress at a held or loaded edge, whose value grows as the mesh is refined, is read at
the centroids as before. A column of two elements is carried by a straight line; a side with no element behind it is not read.

A plate's held edge is read the same way where the support holds its rotation across the edge, as a clamped edge does (ADR-0108
amendment 7, `held_states`): under a pressure the bending moment peaks at such an edge and falls away from it within a fraction of the
plate's span, so every centroid of the first row reads it half an element in (about half its value on a clamped plate's default mesh)
and the answer comes late. Each element side whose two nodes are held across the side (out of the plane, and in the rotation about the
side's own line) is read for the element beside it that the supports do not hold whole, by the column behind it, as a free side is. The
support's own line does not stop a column, nor does a symmetry plane; a node another support holds out of the plane or pins in it does,
so a column beside a corner where two held edges meet is not read and the corner is read at its centroids as before. Nor is a side beside a node where a held edge ends at a free one (`skip_nodes`), where
the stress has no single value (ADR-0108 amendment 6).

A bending coupon's loading nose is read the same way (ADR-0085 amendment 4, `line_states`): its line runs across the strip inside the
model, where the bending moment peaks in a kink, linear on each side, so every centroid reads it half an element short and the answer
read there comes late. Each element side on the nose's line is read from each side of it, by the column behind it on that side, as a
free side is: the moment is linear along each column, so the line's value is carried there unchanged. The nose's own nodes are what
its load acts on and do not stop a column; a support's do, as at a free edge.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from anisotropy_engine.response import ply_surface_arrays

from .model import Deck, all_boundaries, coupled_nodes, reference_node, resolve_nodes
from .results import ShellSolution, Solution

DEPTH = 3  # the column behind a free side: the element and the two behind it, so a quadratic is carried through three centroids

@dataclass(frozen=True)
class EdgeStates:
    """The free-edge points of a solve, each the middle of an element side on a free edge, read for that element: the strain carried
    there from the centroids behind it, and each ply's state from that strain, SI, in the shapes `recovery.PlyField` gives an element
    (one state per ply, or both faces in a shell)."""

    element: np.ndarray  # (p,) the element whose side it is: its laminate, and the element the strength check names
    xy: np.ndarray  # (p, 2), m: the middle of the side
    strain: np.ndarray  # (p, 3): eps_x, eps_y, gamma_xy carried to the side
    curvature: np.ndarray | None  # (p, 3) in a shell state, else None
    strain_12: list[np.ndarray]  # per point, (plies, 3) or (plies, 2, 3)
    stress_12: list[np.ndarray]  # Pa
    on_held: np.ndarray | None = None  # (p,) bool: the point lies on a plate's held edge (`held_states`), not on a free edge; None: none does
    on_nose: np.ndarray | None = None  # (p,) bool: the point lies on a loading nose's line (`line_states`), not on a free edge; None: none does

    @property
    def count(self) -> int:
        return int(self.element.size)

    def held(self, point: int) -> bool:
        """Whether this point lies on a plate's held edge (ADR-0108 amendment 7) rather than on a free edge."""
        return self.on_held is not None and bool(self.on_held[point])

    def nose(self, point: int) -> bool:
        """Whether this point lies on a loading nose's line (ADR-0085 amendment 4) rather than on a free edge."""
        return self.on_nose is not None and bool(self.on_nose[point])

    def of(self, element: int) -> list[int]:
        """The points on this element's free sides."""
        return np.flatnonzero(self.element == element).tolist()


def acted_on(deck: Deck, solution: Solution) -> set[int]:
    """The mesh nodes a support, a load or a coupling acts on: no free edge passes through them."""
    mesh = solution.mesh
    keys = set()
    for boundary in all_boundaries(deck):
        keys.update(resolve_nodes(deck, boundary.target, boundary.line))
    for step in deck.steps:
        for load in step.cloads:
            keys.update(resolve_nodes(deck, load.target, load.line))
    for coupling in deck.couplings:
        keys.update(coupled_nodes(deck, coupling))
        keys.add(reference_node(deck, coupling))
    return {mesh.index[key] for key in keys if key in mesh.index}


def sides_of(connectivity: np.ndarray) -> dict[tuple[int, int], list[tuple[int, int]]]:
    """Each element side, by its two nodes in order, to the (element, side) pairs that carry it: side j of an element runs from its corner j
    to corner j + 1."""
    sides: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for e, quad in enumerate(np.asarray(connectivity)[:, :4].tolist()):
        for j in range(4):
            a, b = quad[j], quad[(j + 1) % 4]
            sides.setdefault((a, b) if a < b else (b, a), []).append((e, j))
    return sides


def carried_weights(depths: np.ndarray) -> np.ndarray | None:
    """Weights w over the values at these depths behind a side such that w @ f is the polynomial through them, of one degree less than
    their number, at depth zero (Lagrange's form); None unless the depths rise from above zero."""
    d = np.asarray(depths, dtype=float)
    if len(d) < 2 or d[0] <= 0.0 or np.any(np.diff(d) <= 0.0):
        return None
    return np.array([np.prod([-d[j] / (d[i] - d[j]) for j in range(len(d)) if j != i]) for i in range(len(d))])


def edge_states(deck: Deck, solution: Solution, skip: np.ndarray | None = None) -> EdgeStates:
    """Every free-edge point of the solve and its ply states. `skip` flags the elements clamped inside a grip (`fields.held_in_grips`):
    they carry no point and stand in no column."""
    mesh = solution.mesh
    corners = np.asarray(mesh.connectivity)[:, :4]
    skip = np.zeros(mesh.element_count, dtype=bool) if skip is None else np.asarray(skip, dtype=bool)
    held = acted_on(deck, solution)
    # an element beside a held, loaded or coupled node, or beside one that has such a node: no column passes through it, so a point is
    # read only past the zone where a support's or a grip's corner sets the stress (a free edge meeting a held one has no finite value)
    near = {n for quad in corners.tolist() if held & set(quad) for n in quad}
    touches_held = np.array([bool(near & set(quad)) for quad in corners.tolist()], dtype=bool) | skip
    near_skip = {n for e in np.flatnonzero(skip).tolist() for n in corners[e].tolist()}
    touches_held |= np.array([bool(near_skip & set(quad)) for quad in corners.tolist()], dtype=bool)
    sides = sides_of(corners)
    centroids = mesh.xy[corners].mean(axis=1)
    section_of = np.asarray(mesh.element_section)
    shell = isinstance(solution, ShellSolution)
    elements, points, strains, curvatures = [], [], [], []
    for pairs in sides.values():
        if len(pairs) != 1:
            continue
        e, j = pairs[0]
        a, b = corners[e, j], corners[e, (j + 1) % 4]
        if a in held or b in held or skip[e] or touches_held[e]:
            continue
        column = [e]
        here, entry = e, j
        while len(column) < DEPTH:  # across the side opposite the one entered by, to the element that shares it
            p, q = corners[here, (entry + 2) % 4], corners[here, (entry + 3) % 4]
            across = [(f, k) for f, k in sides[(p, q) if p < q else (q, p)] if f != here]
            if not across:
                break
            here, entry = across[0]
            if skip[here] or touches_held[here] or section_of[here] != section_of[e] or here in column:
                break
            column.append(here)
        middle = (mesh.xy[a] + mesh.xy[b]) / 2.0
        along = mesh.xy[b] - mesh.xy[a]
        normal = np.array([-along[1], along[0]]) / float(np.linalg.norm(along))
        if normal @ (centroids[e] - middle) < 0.0:
            normal = -normal  # into the element
        weights = carried_weights((centroids[column] - middle) @ normal)
        if weights is None:
            continue
        elements.append(e)
        points.append(middle)
        strains.append(weights @ solution.strain[column])
        curvatures.append(weights @ solution.curvature[column] if shell else np.zeros(3))
    return _states(solution, elements, points, strains, curvatures)


def _states(solution: Solution, elements: list[int], points: list[np.ndarray], strains: list[np.ndarray], curvatures: list[np.ndarray],
            on_held: bool = False, on_nose: bool = False) -> EdgeStates:
    """The points in element order (ties in the order found), each ply's state from its carried strain and curvature."""
    mesh = solution.mesh
    section_of = np.asarray(mesh.element_section)
    shell = isinstance(solution, ShellSolution)
    order = np.lexsort((np.arange(len(elements)), np.array(elements, dtype=int))) if elements else np.zeros(0, dtype=int)
    element = np.array(elements, dtype=int)[order]
    xy = np.array(points, dtype=float).reshape(-1, 2)[order]
    strain = np.array(strains, dtype=float).reshape(-1, 3)[order]
    curvature = np.array(curvatures, dtype=float).reshape(-1, 3)[order]
    strain_12: list = [None] * len(element)
    stress_12: list = [None] * len(element)
    section = section_of[element] if len(element) else np.zeros(0, dtype=int)
    for s in sorted(set(section.tolist())):
        members = np.flatnonzero(section == s)
        states = ply_surface_arrays(mesh.sections[s].plies, strain[members], curvature[members])
        if not shell:
            states = tuple(state[:, :, 0] for state in states)  # one face per ply in a membrane state, as `element_ply_states`
        for i, p in enumerate(members.tolist()):
            strain_12[p] = states[2][i].copy()
            stress_12[p] = states[3][i].copy()
    return EdgeStates(element=element, xy=xy, strain=strain, curvature=curvature if shell else None, strain_12=strain_12, stress_12=stress_12,
                      on_held=np.full(len(element), True) if on_held else None, on_nose=np.full(len(element), True) if on_nose else None)


def line_states(deck: Deck, solution: Solution, names: tuple[str, ...]) -> EdgeStates:
    """The points on a loading nose's line (ADR-0085 amendment 4): the middle of every element side whose two nodes lie in one of the
    node sets `names`, read once for each element that shares the side, with the strain and curvature carried there from the centroids
    of the column behind the side on that element's side of the line, as `edge_states` carries them to a free side. A column stops at an
    element beside a node another support, load or coupling acts on, or of another laminate; the nose's own nodes do not stop it."""
    mesh = solution.mesh
    corners = np.asarray(mesh.connectivity)[:, :4]
    line: set[int] = set()
    for name in names:
        line.update(mesh.index[key] for key in deck.nsets.get(name, ()) if key in mesh.index)
    if not line:
        return _states(solution, [], [], [], [], on_nose=True)
    held = acted_on(deck, solution) - line
    near = {n for quad in corners.tolist() if held & set(quad) for n in quad}
    touches_held = np.array([bool(near & set(quad)) for quad in corners.tolist()], dtype=bool)
    sides = sides_of(corners)
    centroids = mesh.xy[corners].mean(axis=1)
    section_of = np.asarray(mesh.element_section)
    shell = isinstance(solution, ShellSolution)
    elements, points, strains, curvatures = [], [], [], []
    for (a, b), pairs in sides.items():
        if a not in line or b not in line:
            continue
        for e, j in pairs:
            if touches_held[e]:
                continue
            column = [e]
            here, entry = e, j
            while len(column) < DEPTH:
                p, q = corners[here, (entry + 2) % 4], corners[here, (entry + 3) % 4]
                across = [(f, k) for f, k in sides[(p, q) if p < q else (q, p)] if f != here]
                if not across:
                    break
                here, entry = across[0]
                if touches_held[here] or section_of[here] != section_of[e] or here in column:
                    break
                column.append(here)
            middle = (mesh.xy[a] + mesh.xy[b]) / 2.0
            along = mesh.xy[b] - mesh.xy[a]
            normal = np.array([-along[1], along[0]]) / float(np.linalg.norm(along))
            if normal @ (centroids[e] - middle) < 0.0:
                normal = -normal  # into the element, away from the line on its own side
            weights = carried_weights((centroids[column] - middle) @ normal)
            if weights is None:
                continue
            elements.append(e)
            points.append(middle)
            strains.append(weights @ solution.strain[column])
            curvatures.append(weights @ solution.curvature[column] if shell else np.zeros(3))
    return _states(solution, elements, points, strains, curvatures, on_nose=True)


def held_states(deck: Deck, solution: Solution, skip_nodes: set[int] | None = None) -> EdgeStates:
    """The points on a plate's held edges whose rotation across the edge the supports hold (ADR-0108 amendment 7): the middle of every
    element side whose two nodes are held out of the plane (dof 3) and in the rotation about the side's own line (dof 4 for a side along
    x, 5 along y, both for any other), read for each element sharing it that the supports do not hold at all four corners, with the strain
    and curvature carried there from the centroids of the column behind it, as `edge_states` carries them to a free side. A column stops at
    an element with a node off the side's line held out of the plane or in both directions in it (a symmetry plane, which holds one, is no
    stop), a coupled node, or another laminate; a side whose element has a node in `skip_nodes`
    (where a held edge ends at a free one) is not read. Empty for a solve that is not a shell: a membrane has no rotation to hold."""
    if not isinstance(solution, ShellSolution):
        return _states(solution, [], [], [], [], on_held=True)
    mesh = solution.mesh
    corners = np.asarray(mesh.connectivity)[:, :4]
    dofs_of: dict[int, set[int]] = {}
    for boundary in all_boundaries(deck):
        for key in resolve_nodes(deck, boundary.target, boundary.line):
            if key in mesh.index:
                dofs_of.setdefault(mesh.index[key], set()).update(range(boundary.dof_first, boundary.dof_last + 1))
    coupled: set[int] = set()
    for coupling in deck.couplings:
        coupled.update(mesh.index[key] for key in (*coupled_nodes(deck, coupling), reference_node(deck, coupling)) if key in mesh.index)
    skip = set(skip_nodes or ())
    whole = np.array([all(3 in dofs_of.get(n, ()) for n in quad) for quad in corners.tolist()], dtype=bool)  # held at all four corners
    span = float(np.max(np.ptp(mesh.xy, axis=0))) or 1.0
    sides = sides_of(corners)
    centroids = mesh.xy[corners].mean(axis=1)
    section_of = np.asarray(mesh.element_section)
    elements, points, strains, curvatures = [], [], [], []
    for (a, b), pairs in sides.items():
        along = mesh.xy[b] - mesh.xy[a]
        length = float(np.linalg.norm(along))
        if length == 0.0:
            continue
        d = along / length
        rotation = {4} if abs(d[1]) <= 1e-9 else {5} if abs(d[0]) <= 1e-9 else {4, 5}
        if not all({3, *rotation} <= dofs_of.get(n, set()) for n in (a, b)):
            continue
        middle = (mesh.xy[a] + mesh.xy[b]) / 2.0
        normal = np.array([-d[1], d[0]])

        def stops(e: int, normal: np.ndarray = normal, middle: np.ndarray = middle) -> bool:  # a node off this side's line held out of
            # the plane or in both directions in it, or a coupled one
            return any(n in coupled or (abs(float(normal @ (mesh.xy[n] - middle))) > 1e-9 * span
                                        and (3 in dofs_of.get(n, ()) or {1, 2} <= dofs_of.get(n, set())))
                       for n in corners[e].tolist())

        for e, j in pairs:
            if whole[e] or stops(e) or skip & set(corners[e].tolist()):
                continue
            column = [e]
            here, entry = e, j
            while len(column) < DEPTH:  # across the side opposite the one entered by, to the element that shares it
                p, q = corners[here, (entry + 2) % 4], corners[here, (entry + 3) % 4]
                across = [(f, k) for f, k in sides[(p, q) if p < q else (q, p)] if f != here]
                if not across:
                    break
                here, entry = across[0]
                if whole[here] or stops(here) or section_of[here] != section_of[e] or here in column:
                    break
                column.append(here)
            inward = normal if normal @ (centroids[e] - middle) > 0.0 else -normal
            weights = carried_weights((centroids[column] - middle) @ inward)
            if weights is None:
                continue
            elements.append(e)
            points.append(middle)
            strains.append(weights @ solution.strain[column])
            curvatures.append(weights @ solution.curvature[column])
    return _states(solution, elements, points, strains, curvatures, on_held=True)


def merged(first: EdgeStates, second: EdgeStates) -> EdgeStates:
    """Two sets of points as one, the first's points first, each keeping whether it lies on a plate's held edge or a loading nose's line."""
    if not second.count:
        return first
    if not first.count:
        return second
    helds = lambda states: states.on_held if states.on_held is not None else np.zeros(states.count, dtype=bool)  # noqa: E731
    noses = lambda states: states.on_nose if states.on_nose is not None else np.zeros(states.count, dtype=bool)  # noqa: E731
    curvature = None if first.curvature is None or second.curvature is None else np.vstack([first.curvature, second.curvature])
    return EdgeStates(element=np.concatenate([first.element, second.element]), xy=np.vstack([first.xy, second.xy]),
                      strain=np.vstack([first.strain, second.strain]), curvature=curvature,
                      strain_12=[*first.strain_12, *second.strain_12], stress_12=[*first.stress_12, *second.stress_12],
                      on_held=np.concatenate([helds(first), helds(second)]), on_nose=np.concatenate([noses(first), noses(second)]))


__all__ = ["EdgeStates", "acted_on", "carried_weights", "edge_states", "held_states", "line_states", "merged", "sides_of"]
