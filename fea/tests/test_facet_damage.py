"""Plies failing one after another as the loads rise, on our shell (F7a, ADR-0205; `facet_damage.progressive_failure`).

The proof: a strip pulled or pressed along its length is in one state everywhere, so its plies fail as laminate theory's ply
discount says, worked here on its own (the engine's laminate and ply stresses, Hashin's indices written out again): every failure
at the same factor, in the same order, and the last at the ultimate load. And Hashin's four modes, each on its own."""

from __future__ import annotations

import numpy as np
import pytest
from test_facet_shell import grid

from anisotropy_engine.lamina import Lamina, Strengths
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.response import ply_surfaces
from anisotropy_fea.facet_damage import DISCOUNT, MODES, hashin_ratios, progressive_failure
from anisotropy_fea.facet_shell import DOFS, FacetShell, Laminate
from anisotropy_fea.mesh import ply_shear_moduli, shear_stiffness_of_plies

# A carbon ply of round numbers (not a benchmark's): moduli and strengths in Pa.
CARBON = Lamina(E1=150e9, E2=9e9, G12=5e9, nu12=0.3, strengths=Strengths(F1t=2000e6, F1c=1200e6, F2t=50e6, F2c=200e6, F6=80e6))
PLY = 0.15e-3
LENGTH, WIDTH = 0.1, 0.02


def plies_of(angles, lamina: Lamina = CARBON, thickness_m: float = PLY) -> list[Ply]:
    return [Ply(material=lamina, angle_deg=a, thickness_m=thickness_m) for a in angles]


def laminate(plies: list[Ply]) -> Laminate:
    A, B, D = abd_matrices(plies)
    H = shear_stiffness_of_plies(plies, [ply_shear_moduli((CARBON.G12, CARBON.E2 / 3.0), p.angle_deg) for p in plies])
    return Laminate(A=A, B=B, D=D, H=H)


def strip(angles, along: int = 8, across: int = 2):
    """The strip pulled at x = LENGTH by a force of 1 N per mm of width at the factor one, held at x = 0 along x, across the
    plane and in its turns, and at one corner across its length: free to narrow, so in one state everywhere."""
    nodes, elements, index = grid(along, across, lambda s, t: (LENGTH * s, WIDTH * t, 0.0))
    stack = plies_of(angles)
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.zeros(len(elements), int), sections=(laminate(stack),),
                       reference=np.array([1.0, 0.0, 0.0]))
    held = {(index(0, j), dof): 0.0 for j in range(across + 1) for dof in (0, 2, 3, 4, 5)}
    held[(index(0, 0), 1)] = 0.0
    forces = np.zeros((shell.node_count, DOFS))
    for j in range(across + 1):
        forces[index(along, j), 0] = (0.5 if j in (0, across) else 1.0) / across * 1000.0 * WIDTH
    return shell, [stack], held, forces


def hashin_index(s1, s2, t12, st) -> list[float]:
    """Hashin's four indices of a stress, written out (the module's `MODES` order)."""
    return [(s1 / st.F1t) ** 2 if s1 >= 0 else 0.0, (s1 / st.F1c) ** 2 if s1 < 0 else 0.0,
            (s2 / st.F2t) ** 2 + (t12 / st.F6) ** 2 if s2 >= 0 else 0.0, (s2 / st.F2c) ** 2 + (t12 / st.F6) ** 2 if s2 < 0 else 0.0]


def ply_discount(angles, N: float, lamina: Lamina = CARBON, thickness_m: float = PLY) -> list[tuple[float, int, str]]:
    """Laminate theory's ply discount of a laminate under N (N/m along x at the factor one), its plies bottom first: each failure's
    factor, ply and mode, the failures at one factor followed until none is left, until the laminate's stiffness along x falls under
    a tenth."""
    stack = plies_of(angles, lamina, thickness_m)
    fibre, matrix = [False] * len(stack), [False] * len(stack)
    events, factor = [], 0.0
    start = None
    for _ in range(100):
        now = []
        for ply, f, m in zip(stack, fibre, matrix, strict=True):
            lamina = ply.material
            if f or m:
                lamina = Lamina(E1=lamina.E1 * (DISCOUNT if f else 1.0), E2=lamina.E2 * DISCOUNT, G12=lamina.G12 * DISCOUNT,
                                nu12=lamina.nu12 * DISCOUNT, strengths=lamina.strengths)
            now.append(Ply(material=lamina, angle_deg=ply.angle_deg, thickness_m=ply.thickness_m))
        A = abd_matrices(now)[0]
        compliance = np.linalg.inv(A)[0, 0]
        start = compliance if start is None else start
        if compliance > 10 * start:
            return events
        eps0 = np.linalg.solve(A, [N, 0.0, 0.0])
        reach = []
        for face in ply_surfaces(now, eps0, np.zeros(3)):
            k = face.ply_index
            for m, index in enumerate(hashin_index(*face.stress_12, lamina.strengths)):
                done = fibre[k] if m < 2 else (fibre[k] or matrix[k])
                if index > 0 and not done:
                    reach.append((1 / np.sqrt(index), k, MODES[m]))
        lowest = min(r for r, _, _ in reach)
        factor = max(factor, lowest)
        failing = {(k, mode) for r, k, mode in reach if r <= factor * (1 + 1e-6)}
        events += [(factor, k, mode) for k, mode in sorted(failing)]
        for k, mode in failing:
            if mode.startswith("fibre"):
                fibre[k] = True
            else:
                matrix[k] = True
    raise AssertionError("the ply discount did not end")


@pytest.mark.parametrize("angles", [[0, 90, 90, 0], [0, 45, -45, 90, 90, -45, 45, 0], [45, -45, -45, 45]])
@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_a_strip_fails_ply_by_ply_as_laminate_theorys_ply_discount_says(angles, sign):
    """Pulled or pressed: every failure at laminate theory's factor within 1e-6, ply by ply and mode by mode, in every element at
    once; the first is the first ply failure by Hashin and the last the ultimate load, where the strip's stiffness is gone."""
    shell, plies, held, forces = strip(angles)
    progress = progressive_failure(shell, plies, held, forces * sign)
    expected = ply_discount(angles, sign * 1000.0)
    ours = sorted({(round(e.factor, 9), e.ply, e.mode) for e in progress.events})
    assert [(k, mode) for _, k, mode in ours] == [(k, mode) for _, k, mode in sorted((round(f, 9), k, m) for f, k, m in expected)]
    for (f_ours, _, _), (f_clt, _, _) in zip(ours, sorted(expected), strict=True):
        assert f_ours == pytest.approx(f_clt, rel=1e-6)
    assert all(len(e.elements) == shell.element_count for e in progress.events)
    assert progress.first_factor == pytest.approx(min(f for f, _, _ in expected), rel=1e-6)
    assert progress.stopped == "collapse" and progress.ultimate_factor == pytest.approx(max(f for f, _, _ in expected), rel=1e-6)


def test_hashins_four_modes_each_on_its_own():
    st = CARBON.strengths
    ratios = hashin_ratios(np.array([[1000e6, 0, 0], [-600e6, 0, 0], [25e6, 0, 0.0], [0, 25e6, 0], [0, -100e6, 0], [0, 0, 40e6],
                                     [0, 30e6, 40e6]]), st)
    assert ratios[0] == pytest.approx([2.0, np.inf, np.inf, np.inf])
    assert ratios[1] == pytest.approx([np.inf, 2.0, np.inf, np.inf])
    assert ratios[3][2] == pytest.approx(2.0) and ratios[4][3] == pytest.approx(2.0)
    assert ratios[5][2] == pytest.approx(2.0)  # shear alone reaches the matrix's tension mode (s2 = 0 counts as tension)
    assert ratios[6][2] == pytest.approx(1 / np.sqrt((30 / 50) ** 2 + (40 / 80) ** 2))
