"""Our shell's natural frequencies (ADR-0202): a simply supported cross-ply plate vibrates at the Navier frequencies of laminated plate
theory, omega_mn = pi^2 sqrt((D11 (m/a)^4 + 2 (D12 + 2 D66) (m/a)^2 (n/b)^2 + D22 (n/b)^4) / I0), and a cantilever strip at a beam's,
1.8751^2 sqrt(EI / (m L^4)) with EI = b / d11, its first mode carrying 61.3 % of the strip's mass when it is shaken across its
plane."""

from __future__ import annotations

import math

import numpy as np
import pytest
from test_facet_shell import IM7, grid, laminate

from anisotropy_engine.laminate import Ply
from anisotropy_fea.facet_modes import MOST_MODES, assemble_mass, natural_modes, section_inertia
from anisotropy_fea.facet_shell import FacetShell
from anisotropy_fea.mesh import KernelError

PLY = 0.125e-3
RHO = 1570.0
CROSS = [0, 90, 90, 0]


def inertia(angles, rho=RHO):
    return section_inertia([Ply(material=IM7, angle_deg=a, thickness_m=PLY) for a in angles], [rho] * len(angles))


def plate(a: float, b: float, n: int, m: int, angles=CROSS) -> tuple[FacetShell, callable]:
    nodes, elements, index = grid(n, m, lambda s, t: (a * s, b * t, 0.0))
    return FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (laminate(angles, PLY),), np.array([1.0, 0.0, 0.0])), index


def test_a_laminates_inertias_are_its_plies_mass_and_its_moments_about_the_middle():
    plies = [Ply(material=IM7, angle_deg=a, thickness_m=PLY) for a in (0, 90)]
    one = section_inertia(plies, [1000.0, 2000.0])  # the lower ply from -t to 0, the upper from 0 to t
    assert one.I0 == pytest.approx(3000.0 * PLY)
    assert one.I1 == pytest.approx(1000.0 * (0 - PLY**2) / 2 + 2000.0 * PLY**2 / 2)
    assert one.I2 == pytest.approx(3000.0 * PLY**3 / 3)
    assert inertia(CROSS).I1 == pytest.approx(0.0, abs=1e-18)  # a laminate whose mass is symmetric about its middle


def test_the_mass_matrix_carries_the_shells_mass_along_every_axis():
    shell, _ = plate(0.2, 0.1, 6, 3)
    M = assemble_mass(shell, (inertia(CROSS),))
    mass = 0.2 * 0.1 * inertia(CROSS).I0
    for axis in range(3):
        r = np.zeros(M.shape[0])
        r[axis::6] = 1.0
        assert r @ (M @ r) == pytest.approx(mass, rel=1e-12)
    assert abs(M - M.T).max() <= 1e-12 * abs(M).max()


def test_a_simply_supported_cross_ply_plate_vibrates_at_the_navier_frequencies():
    a, b, n = 0.2, 0.2, 24
    shell, index = plate(a, b, n, n)
    held = []
    for i in range(n + 1):
        for j in range(n + 1):
            if i in (0, n) or j in (0, n):
                held += [(index(i, j), 0), (index(i, j), 1), (index(i, j), 2)]  # w held; u and v too, the membrane being apart (B = 0)
            held.append((index(i, j), 5))  # a flat plate's rotation about its normal
    modes = natural_modes(shell, (inertia(CROSS),), held, count=4)
    D = laminate(CROSS, PLY).D
    I0 = inertia(CROSS).I0
    navier = sorted(math.pi**2 * math.sqrt((D[0, 0] * (m / a) ** 4 + 2 * (D[0, 1] + 2 * D[2, 2]) * (m / a) ** 2 * (k / b) ** 2
                                            + D[1, 1] * (k / b) ** 4) / I0) / (2 * math.pi) for m in range(1, 4) for k in range(1, 4))
    assert modes.hz[0] == pytest.approx(navier[0], rel=0.003)  # 24 elements across its one half wave
    assert modes.hz[:3] == pytest.approx(navier[:3], rel=0.01)  # 12 across each of the next two's
    assert modes.hz[3] == pytest.approx(navier[3], rel=0.02)  # 8 across each of its three half waves one way


def test_a_cantilever_strip_vibrates_as_a_beam_and_its_first_mode_carries_61_percent_of_its_mass():
    L, b = 0.2, 0.02
    shell, index = plate(L, b, 40, 4)
    held = [(index(0, j), dof) for j in range(5) for dof in range(6)]
    modes = natural_modes(shell, (inertia(CROSS),), held, count=3)
    from anisotropy_engine.response import abd_compliance

    d11 = float(abd_compliance([Ply(material=IM7, angle_deg=a, thickness_m=PLY) for a in CROSS])[2][0, 0])
    EI, mass_per_length = b / d11, inertia(CROSS).I0 * b
    beam = 1.8751**2 * math.sqrt(EI / (mass_per_length * L**4)) / (2 * math.pi)
    assert modes.hz[0] == pytest.approx(beam, rel=0.01)
    assert modes.mass_kg[2] == pytest.approx(inertia(CROSS).I0 * b * L, rel=1e-12)
    assert modes.effective_mass_kg[0, 2] / modes.mass_kg[2] == pytest.approx(0.613, abs=0.01)
    assert np.abs(modes.shapes[0][:, :3]).max() == pytest.approx(1.0)


def test_a_shell_free_to_move_and_a_wrong_count_are_refused():
    shell, index = plate(0.1, 0.1, 4, 4)
    with pytest.raises(KernelError, match="rigid body"):
        natural_modes(shell, (inertia(CROSS),), [], count=2)
    with pytest.raises(KernelError, match="number of modes"):
        natural_modes(shell, (inertia(CROSS),), [(0, 0)], count=MOST_MODES + 1)
