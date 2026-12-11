"""Two walls bonded through an adhesive layer on our shell (F5b; `facet_shell.Glued`): springs between the faces, shear G / t along
them and peel E / t across. Doublers glued on both faces of a pulled strip pass its load in and out as Volkersen's shear lag says,
nearer on finer meshes; a rigid motion stretches no spring; and a layer made very stiff bonds as the rigid tie does (ADR-0204)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest
from test_facet_shell import grid, isotropic
from test_facet_ties import FORCES, LENGTH, PLY, bonded, clamped_root, tip_forces

from anisotropy_fea.facet_shell import DOFS, FacetShell, Glued, glue_stresses, solve_facet

# The strip, pulled, and two doublers over its middle third, one on each face: thickness (m), modulus (Pa), Poisson's ratio zero so
# that the width carries no strain across and the strip is Volkersen's.
STRIP_T, DOUBLER_T, E = 2e-3, 1e-3, 70e9
SPAN, START, END = 0.3, 0.1, 0.2
WIDTH = 0.02  # as test_facet_ties' strips
LAYER_T = 1e-3
SHEAR, PEEL = 0.2e9 / LAYER_T, 0.52e9 / LAYER_T  # G / t and E / t of the layer, Pa/m
PULL = 2000.0  # N


def foot(point: np.ndarray, nodes: np.ndarray, elements: np.ndarray, along: int, across: int, step: float, start: float):
    """The element of a flat x-y grid under a point and the bilinear weights of its corners at the point's foot."""
    i = min(int((point[0] - start) / step + 1e-9), along - 1)
    j = min(int(point[1] / (WIDTH / across) + 1e-9), across - 1)
    element = elements[i * across + j]
    corners = nodes[element]
    xi = 2 * (point[0] - corners[0, 0]) / (corners[1, 0] - corners[0, 0]) - 1
    eta = 2 * (point[1] - corners[0, 1]) / (corners[3, 1] - corners[0, 1]) - 1
    weights = ((1 - xi) * (1 - eta) / 4, (1 + xi) * (1 - eta) / 4, (1 + xi) * (1 + eta) / 4, (1 - xi) * (1 + eta) / 4)
    return tuple(int(v) for v in element), tuple(float(w) for w in weights)


def shares(along: int, across: int, dx: float, dy: float) -> np.ndarray:
    """Each grid node's share of the grid's area: a fourth of each element it is a corner of."""
    count = np.zeros((along + 1, across + 1))
    count[:-1, :-1] += 1
    count[1:, :-1] += 1
    count[1:, 1:] += 1
    count[:-1, 1:] += 1
    return (count * dx * dy / 4).ravel()


def doubled_strip(per_doubler: int, levers: bool = False):
    """The strip from x = 0 to SPAN at z = 0, its elements per_doubler over each third, and a doubler over its middle third on each
    face, node over node, every doubler node glued to the strip under it. Volkersen's shear lag passes the load between mid-surfaces
    (each wall's strain even through its thickness), so the levers are zero unless asked for."""
    along, across = 3 * per_doubler, 2
    step = SPAN / along
    strip_nodes, strip_elements, index = grid(along, across, lambda s, t: (SPAN * s, WIDTH * t, 0.0))
    gap = (STRIP_T + DOUBLER_T) / 2 + LAYER_T
    nodes, elements, sections = [strip_nodes], [strip_elements], [np.zeros(len(strip_elements), int)]
    glued, faces = [], []
    area = shares(per_doubler, across, step, WIDTH / across)
    for side in (1.0, -1.0):
        first = sum(len(n) for n in nodes)
        points, quads, _ = grid(per_doubler, across, lambda s, t, z=side * gap: (START + (END - START) * s, WIDTH * t, z))
        nodes.append(points)
        elements.append(quads + first if side > 0 else quads[:, ::-1] + first)
        sections.append(np.ones(len(quads), int))
        for k, point in enumerate(points):
            masters, weights = foot(point, strip_nodes, strip_elements, along, across, step, 0.0)
            glued.append(Glued(first + k, masters, weights, (0.0, 0.0, side), (STRIP_T + LAYER_T) / 2 if levers else 0.0,
                               (DOUBLER_T + LAYER_T) / 2 if levers else 0.0, float(area[k]), SHEAR, PEEL))
        faces.append((first, points))
    shell = FacetShell(nodes=np.vstack(nodes), elements=np.vstack(elements), section_of=np.concatenate(sections),
                       sections=(isotropic(E, 0.0, STRIP_T), isotropic(E, 0.0, DOUBLER_T)), reference=np.array([1.0, 0.0, 0.0]))
    held = clamped_root(index)
    forces = np.zeros((shell.node_count, DOFS))
    for j, share in zip(range(across + 1), (0.25, 0.5, 0.25), strict=True):
        forces[index(along, j), 0] = share * PULL
    return shell, held, forces, glued, faces


def volkersen(x: np.ndarray) -> np.ndarray:
    """The layer's shear stress on the doubler (Pa) at x: tau = A sinh(omega s) about the doubler's middle, omega^2 =
    (G / t)(1 / (E t_d) + 2 / (E t_s)), zero force in the doubler at its ends, so the strip carries the whole N = PULL / WIDTH there."""
    omega = np.sqrt(SHEAR * (1 / (E * DOUBLER_T) + 2 / (E * STRIP_T)))
    half = (END - START) / 2
    s = x - (START + END) / 2
    return -SHEAR * (PULL / WIDTH) / (E * STRIP_T) * np.sinh(omega * s) / (omega * np.cosh(omega * half))


def shear_lag_error(per_doubler: int) -> float:
    shell, held, forces, glued, _ = doubled_strip(per_doubler)
    solution = solve_facet(shell, held, forces=forces, glued=glued)
    stress = glue_stresses(solution.displacement, glued)
    exact = volkersen(shell.nodes[[g.node for g in glued], 0])
    assert np.abs(stress[:, 1:]).max() <= 1e-9 * np.abs(exact).max()  # no shear across the width and no peel: the pull alone
    return float(np.abs(stress[:, 0] - exact).max() / np.abs(exact).max())


def test_doublers_glued_on_both_faces_of_a_pulled_strip_take_its_load_as_volkersen_says():
    """The layer's shear along the doublers, peak at their ends, within 0.5 % of the closed form at 40 elements over a doubler and
    about four times nearer at each halving of the elements (the layer is lumped at the nodes, an error of the square of their
    spacing)."""
    errors = [shear_lag_error(n) for n in (20, 40, 80)]
    assert errors[1] <= 5e-3
    assert errors[1] < errors[0] / 3 and errors[2] < errors[1] / 3


def test_the_layer_on_each_doubler_is_in_balance_and_the_root_carries_the_pull():
    shell, held, forces, glued, faces = doubled_strip(40, levers=True)
    solution = solve_facet(shell, held, forces=forces, glued=glued)
    stress = glue_stresses(solution.displacement, glued)
    area = np.array([g.area for g in glued])
    half = len(glued) // 2
    for part in (slice(0, half), slice(half, None)):
        force = (stress[part] * area[part, None]).sum(axis=0)
        assert np.abs(force).max() <= 1e-6 * PULL  # a doubler free of all else: what the layer pulls it with sums to nothing
    root = solution.reaction[:3].sum(axis=0)
    assert root[0] == pytest.approx(-PULL, rel=1e-9)
    assert solution.free_residual <= 1e-8 * PULL


def test_a_rigid_motion_stretches_no_spring():
    """With the levers from each mid-surface to the layer's middle, a node and the point under it are one point moved rigidly: every
    move apart is zero."""
    shell, _, _, glued, _ = doubled_strip(10, levers=True)
    rng = np.random.default_rng(7)
    theta, move = rng.normal(size=3) * 1e-3, rng.normal(size=3) * 1e-3
    rigid = np.zeros((shell.node_count, DOFS))
    rigid[:, :3] = move + np.cross(theta, shell.nodes)
    rigid[:, 3:] = theta
    assert np.abs(glue_stresses(rigid, glued)).max() <= 1e-15 * SHEAR * 1e3


def stiff_layer_against_tie(load: str, shear_scale: float) -> float:
    """The tip of test_facet_ties' bonded pair of strips (all 0 degree plies) through a layer of 10^16 Pa/m, as near the rigid tie's
    as the largest difference over the largest move; each wall's transverse shear stiffness times shear_scale."""
    lower, upper = [0] * 8, [0] * 4
    shell, ties, at = bonded(20, 20, lower, upper)
    shell = replace(shell, sections=tuple(replace(s, H=s.H * shear_scale) for s in shell.sections))
    held = clamped_root(at["index"])
    forces = tip_forces(shell.node_count, at["index"], 20, FORCES[load])
    tie = solve_facet(shell, held, forces=forces, ties=ties)
    area = shares(20, 2, LENGTH / 20, WIDTH / 2)
    glued = [Glued(t.node, t.masters, t.weights, (0.0, 0.0, 1.0), len(lower) * PLY / 2, len(upper) * PLY / 2, float(area[k]), 1e16, 1e16)
             for k, t in enumerate(ties)]
    layer = solve_facet(shell, held, forces=forces, glued=glued)
    tip = [at["index"](20, j) for j in range(3)]
    ours, rigid = layer.displacement[tip, :3], tie.displacement[tip, :3]
    return float(np.abs(ours - rigid).max() / np.abs(rigid).max())


def test_a_very_stiff_layer_bonds_as_the_rigid_tie_does():
    """A layer of no thickness made very stiff holds the two faces together but not the two walls' turns: each wall keeps its own
    transverse shear. With that shear made stiff the pair is the tie's within 0.01 % pulled and 0.5 % bent; with the plies' own
    shear it bends 2 to 4 % more than the tie, the walls shearing apart near the held end (why the rigid tie, nearer the bricks,
    bonds walls without a layer)."""
    assert stiff_layer_against_tie("pull", 1e3) <= 1e-4
    assert stiff_layer_against_tie("bend", 1e3) <= 5e-3
    assert 0.02 <= stiff_layer_against_tie("bend", 1.0) <= 0.04


def winkler_peel(along: int) -> tuple[float, float]:
    """A doubler on a strip held still, bent at one end by a moment M0 per width: the layer's peel at that end and Hetenyi's beam on
    an elastic foundation, sigma = 2 M0 lambda^2 with lambda^4 = k / (4 D) (k the layer's peel stiffness per area, D = E t^3 / 12
    with Poisson's ratio zero), the doubler 12 transfer lengths long, as long as an endless one. The layer's shear is made slight,
    so that only its peel holds the doubler's bending."""
    length, moment = 0.03, 5.0  # m, N m/m
    strip_nodes, strip_elements, index = grid(along, 2, lambda s, t: (length * s, WIDTH * t, 0.0))
    gap = (STRIP_T + DOUBLER_T) / 2 + LAYER_T
    points, quads, top = grid(along, 2, lambda s, t: (length * s, WIDTH * t, gap))
    first = len(strip_nodes)
    shell = FacetShell(nodes=np.vstack([strip_nodes, points]), elements=np.vstack([strip_elements, quads + first]),
                       section_of=np.r_[np.zeros(len(strip_elements), int), np.ones(len(quads), int)],
                       sections=(isotropic(E, 0.0, STRIP_T), isotropic(E, 0.0, DOUBLER_T)), reference=np.array([1.0, 0.0, 0.0]))
    area = shares(along, 2, length / along, WIDTH / 2)
    glued = [Glued(first + k, *foot(p, strip_nodes, strip_elements, along, 2, length / along, 0.0), (0.0, 0.0, 1.0),
                   (STRIP_T + LAYER_T) / 2, (DOUBLER_T + LAYER_T) / 2, float(area[k]), 1e3, PEEL) for k, p in enumerate(points)]
    held = {(node, dof): 0.0 for node in range(first) for dof in range(DOFS)}
    forces = np.zeros((shell.node_count, DOFS))
    for j, share in zip(range(3), (0.25, 0.5, 0.25), strict=True):
        forces[first + top(0, j), 4] = share * moment * WIDTH
    solution = solve_facet(shell, held, forces=forces, glued=glued)
    peel = glue_stresses(solution.displacement, glued)[:, 2]
    lam = (PEEL / (4 * E * DOUBLER_T**3 / 12)) ** 0.25
    return float(np.abs(peel[[top(0, j) for j in range(3)]]).mean()), 2 * moment * lam**2


def test_a_doubler_bent_at_its_end_peels_its_layer_as_a_beam_on_an_elastic_foundation():
    """The layer's peel where the doubler is bent: 1.9 % under Hetenyi's at elements a fifth of the transfer length, 1 / lambda, and
    0.5 % at a tenth (the springs at the nodes hold the doubler's bending: about half the square of lambda h)."""
    errors = [abs(winkler_peel(n)[0] / winkler_peel(n)[1] - 1) for n in (60, 120)]
    assert errors[1] <= 1e-2
    assert errors[1] < errors[0] / 3
