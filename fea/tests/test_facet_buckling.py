"""Our shell's buckling load factors (ADR-0202 amendment 1): a simply supported cross-ply plate pressed along x buckles at laminated
plate theory's N_cr = pi^2 / b^2 min_m [D11 (m b / a)^2 + 2 (D12 + 2 D66) + D22 (a / (m b))^2], and a strip clamped at one end and
pressed along its length at Euler's P_cr = pi^2 EI / (4 L^2), EI = b / d11; the loads reversed (pulling) never buckle either."""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_facet_modes import CROSS, PLY, plate
from test_facet_shell import IM7, laminate

from anisotropy_engine.laminate import Ply
from anisotropy_engine.response import abd_compliance
from anisotropy_fea.facet_modes import assemble_geometric, buckling_modes
from anisotropy_fea.facet_shell import solve_facet


def edge_forces(n_nodes: int, total: float) -> np.ndarray:
    """A uniform edge load `total` (N) shared out along `n_nodes` evenly spaced nodes: half shares at the two ends."""
    share = np.full(n_nodes, total / (n_nodes - 1))
    share[[0, -1]] /= 2
    return share


def pressed_plate(a: float, b: float, n: int, m: int, N: float):
    """The plate a by b on n by m elements, simply supported (w held on every edge), held along x at x = 0 and pressed by N (N/m)
    along x at x = a; v held at one corner and every rotation about the normal (a flat plate's) held."""
    shell, index = plate(a, b, n, m)
    held = {}
    for i in range(n + 1):
        for j in range(m + 1):
            if i in (0, n) or j in (0, m):
                held[(index(i, j), 2)] = 0.0
            held[(index(i, j), 5)] = 0.0
    for j in range(m + 1):
        held[(index(0, j), 0)] = 0.0
    held[(index(0, 0), 1)] = 0.0
    forces = np.zeros((shell.node_count, 6))
    forces[[index(n, j) for j in range(m + 1)], 0] = -edge_forces(m + 1, N * b)
    return solve_facet(shell, held, forces=forces), list(held)


def test_a_simply_supported_cross_ply_plate_buckles_at_the_laminated_plate_load():
    a, b, N = 0.2, 0.2, 1000.0
    solution, held = pressed_plate(a, b, 20, 20, N)
    assert solution.section_force[:, 0] == pytest.approx(-N, rel=1e-6)
    D = laminate(CROSS, PLY).D
    theory = sorted(math.pi**2 / b**2 * (D[0, 0] * (m * b / a) ** 2 + 2 * (D[0, 1] + 2 * D[2, 2]) + D[1, 1] * (a / (m * b)) ** 2)
                    for m in range(1, 5))
    found = buckling_modes(solution, held, count=2)
    assert found.factors[0] * N == pytest.approx(theory[0], rel=0.01)
    assert found.factors[1] * N == pytest.approx(theory[1], rel=0.02)
    assert found.reversed_lowest is None  # pulled, it never buckles
    assert np.abs(found.shapes[0][:, :3]).max() == pytest.approx(1.0)
    w = found.shapes[0][:, 2]
    assert np.abs(w).max() > 100 * np.abs(found.shapes[0][:, :2]).max()  # it buckles across its plane


def test_a_strip_clamped_at_one_end_and_pressed_along_its_length_buckles_at_eulers_load():
    L, b, P = 0.2, 0.02, 10.0
    shell, index = plate(L, b, 40, 4)
    held = {(index(0, j), dof): 0.0 for j in range(5) for dof in range(6)}
    forces = np.zeros((shell.node_count, 6))
    forces[[index(40, j) for j in range(5)], 0] = -edge_forces(5, P)
    solution = solve_facet(shell, held, forces=forces)
    d11 = float(abd_compliance([Ply(material=IM7, angle_deg=a, thickness_m=PLY) for a in CROSS])[2][0, 0])
    euler = math.pi**2 * (b / d11) / (4 * L**2)
    found = buckling_modes(solution, list(held), count=1)
    assert found.factors[0] * P == pytest.approx(euler, rel=0.01)


def test_loads_that_pull_alone_have_only_a_reversed_factor_and_no_load_has_none():
    a, b = 0.2, 0.2
    solution, held = pressed_plate(a, b, 8, 8, -1000.0)  # pulled
    found = buckling_modes(solution, held, count=2)
    assert len(found.factors) == 0
    assert found.reversed_lowest is not None and found.reversed_lowest > 0
    pressed, _ = pressed_plate(a, b, 8, 8, 1000.0)
    assert found.reversed_lowest == pytest.approx(buckling_modes(pressed, held, count=1).factors[0], rel=1e-6)
    G = assemble_geometric(solution.shell, np.zeros_like(solution.section_force))
    assert abs(G).max() == 0
