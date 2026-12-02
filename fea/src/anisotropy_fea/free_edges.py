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

    @property
    def count(self) -> int:
        return int(self.element.size)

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
    return EdgeStates(element=element, xy=xy, strain=strain, curvature=curvature if shell else None, strain_12=strain_12, stress_12=stress_12)


__all__ = ["EdgeStates", "acted_on", "carried_weights", "edge_states", "sides_of"]
