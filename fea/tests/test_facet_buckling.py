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
    assert found.searched_to >= 1000 and found.searched_to >= 1000 * found.reversed_lowest  # none, and known to there
    pressed, _ = pressed_plate(a, b, 8, 8, 1000.0)
    assert found.reversed_lowest == pytest.approx(buckling_modes(pressed, held, count=1).factors[0], rel=1e-6)
    G = assemble_geometric(solution.shell, np.zeros_like(solution.section_force))
    assert abs(G).max() == 0


def pulled_and_pressed(a: float, b: float, n: int, m: int, Nx: float, Ny: float):
    """The same plate pulled by Nx along x and pressed by Ny across it (N/m), held in its plane along x = 0 and along y = 0 alone, so
    that both are the same all over it."""
    shell, index = plate(a, b, n, m)
    held = {(index(i, j), 2): 0.0 for i in range(n + 1) for j in range(m + 1) if i in (0, n) or j in (0, m)}
    held |= {(index(i, j), 5): 0.0 for i in range(n + 1) for j in range(m + 1)}
    held |= {(index(0, j), 0): 0.0 for j in range(m + 1)} | {(index(i, 0), 1): 0.0 for i in range(n + 1)}
    forces = np.zeros((shell.node_count, 6))
    forces[[index(n, j) for j in range(m + 1)], 0] = edge_forces(m + 1, Nx * b)
    forces[[index(i, m) for i in range(n + 1)], 1] = -edge_forces(n + 1, Ny * a)
    return solve_facet(shell, held, forces=forces), list(held)


@pytest.mark.parametrize("a, pull, push, count", [(0.8, 2000.0, 60.0, 1), (1.6, 8000.0, 190.0, 1), (1.6, 8000.0, 190.0, 4)])
def test_a_plate_mostly_pulled_buckles_where_it_is_pressed_though_every_mode_nearest_nothing_is_the_loads_reversed(a, pull, push, count):
    """Pulled along x and pressed across by a thirtieth or a fortieth of that, the plate buckles at laminated plate theory's factor; more than eighty modes of the loads reversed have factors closer to nothing (ADR-0202 amendment 6)."""
    b = 0.2
    solution, held = pulled_and_pressed(a, b, 64, 16, pull, push)
    assert solution.section_force[:, 0] == pytest.approx(pull, rel=1e-6) and solution.section_force[:, 1] == pytest.approx(-push, rel=1e-6)
    D = laminate(CROSS, PLY).D
    theory = sorted(math.pi**2 * (D[0, 0] * (m / a) ** 4 + 2 * (D[0, 1] + 2 * D[2, 2]) * (m * n / (a * b)) ** 2 + D[1, 1] * (n / b) ** 4)
                    / (push * (n / b) ** 2 - pull * (m / a) ** 2)
                    for m in range(1, 8) for n in range(1, 8) if push * (n / b) ** 2 > pull * (m / a) ** 2)
    found = buckling_modes(solution, held, count=count)
    assert found.factors[0] == pytest.approx(theory[0], rel=0.02) and found.searched_to is None
    assert list(found.factors) == sorted(found.factors) and found.reversed_lowest is not None
    assert found.shapes.shape == (len(found.factors), solution.shell.node_count, 6) and np.abs(found.shapes[0][:, :3]).max() == pytest.approx(1.0)


def test_the_lowest_factor_is_known_from_the_stiffness_with_the_loads_on_it():
    """Just under the lowest factor K + lambda K_G is positive definite and just above it is not, whatever modes the search held."""
    from anisotropy_fea.facet_modes import _buckled
    from anisotropy_fea.facet_shell import assemble_facet

    solution, held = pulled_and_pressed(1.6, 0.2, 32, 8, 8000.0, 190.0)
    lowest = float(buckling_modes(solution, held, count=1).factors[0])
    free = np.setdiff1d(np.arange(6 * solution.shell.node_count), [6 * node + dof for node, dof in held])
    K = assemble_facet(solution.shell)[free][:, free].tocsc()
    G = assemble_geometric(solution.shell, solution.section_force)[free][:, free].tocsc()
    assert not _buckled(K, G, 0.999 * lowest) and _buckled(K, G, 1.001 * lowest)
