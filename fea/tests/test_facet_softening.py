"""Plies that soften by their fracture energies (F7b, ADR-0205 amendment 1): the crack band on our shell.

The proof is the crack band's own closed form. A strip of 0 degree plies, free to narrow, is pulled by moving one end, with one row
of elements a little weaker. Past its strength that row softens while the rest unloads, and the strip's end moves

    u = sigma L / E1 + deltaf (1 - sigma / sigma0),   deltaf = 2 G / sigma0,

whatever the row's width: the energy the crack takes is G times its area. So the force against the end's move is the same curve on
every mesh, which a ply discount's is not."""

from __future__ import annotations

import numpy as np
import pytest
from test_facet_damage import CARBON, PLY, laminate, plies_of
from test_facet_ties import grid

from anisotropy_engine.lamina import Strengths
from anisotropy_fea.facet_shell import DOFS, FacetShell
from anisotropy_fea.facet_softening import Energies, characteristic_lengths, equivalent, soften_to_failure, softened

BAR, WIDE = 0.02, 0.004  # the strip, m
G_FIBRE = 400e3  # J/m^2: long enough a softening that the 20 mm strip does not snap back (L < 2 G E1 / sigma0^2)
WEAKER = 0.95
ENERGIES = Energies(fibre_tension=G_FIBRE, fibre_compression=G_FIBRE, matrix_mode_one=300.0, matrix_mode_two=800.0)


def pulled_strip(size: float, end_move: float = 2e-4):
    along, across = round(BAR / size), round(WIDE / size)
    nodes, elements, index = grid(along, across, lambda s, t: (BAR * s, WIDE * t, 0.0))
    strong = plies_of([0, 0])
    weak_lamina = CARBON.model_copy(update={"strengths": Strengths(**{**CARBON.strengths.model_dump(),
                                                                      "F1t": WEAKER * CARBON.strengths.F1t})})
    weak = plies_of([0, 0], lamina=weak_lamina)
    centre = np.asarray(nodes)[np.asarray(elements)].mean(axis=1)[:, 0]
    section_of = ((centre > BAR / 2 - size) & (centre < BAR / 2)).astype(int)  # the row of elements just short of the middle
    assert section_of.sum() == across
    shell = FacetShell(nodes=nodes, elements=elements, section_of=section_of, sections=(laminate(strong), laminate(weak)),
                       reference=np.array([1.0, 0.0, 0.0]))
    held = {(index(0, j), dof): 0.0 for j in range(across + 1) for dof in (0, 2, 3, 4, 5)}
    held[(index(0, 0), 1)] = 0.0
    for j in range(across + 1):
        held[(index(along, j), 0)] = end_move
    left = [index(0, j) for j in range(across + 1)]
    return shell, [strong, weak], held, left


def dissipated(curve: list[tuple[float, float]]) -> float:
    """The energy a saw-tooth curve of (end move, force) at each step's teeth released: each step drops the strip's stiffness at a
    fixed move, so it releases half the move squared times the stiffness it lost."""
    stiffness = [f / u for u, f in curve]
    return sum(0.5 * curve[i][0] ** 2 * (stiffness[i] - stiffness[i + 1]) for i in range(len(curve) - 1))


@pytest.mark.parametrize("size", [1e-3, 0.5e-3])
def test_a_strip_pulled_past_its_strength_takes_its_fracture_energy_on_any_mesh(size):
    """The row past its strength softens in teeth while the rest unloads; the strip carries its strength at most, the teeth lie on the
    softening line that releases the fracture energy, and the work the crack took is G times its area whatever the row's width."""
    shell, stacks, held, left = pulled_strip(size)
    found = soften_to_failure(shell, stacks, [[ENERGIES] * 2, [ENERGIES] * 2], held)
    assert found.stopped == "traced"
    sigma0 = WEAKER * CARBON.strengths.F1t
    area = WIDE * 2 * PLY
    end_move = next(v for v in held.values() if v != 0.0)
    curve = [(f * end_move, -r[left, 0].sum()) for (f, _, _), r in zip(found.curve, found.reactions)]
    assert max(force for _, force in curve) / area == pytest.approx(sigma0, rel=0.01)
    assert found.dissipated == pytest.approx(G_FIBRE * area, rel=0.01)
    assert 0.85 * found.dissipated < dissipated(curve) < found.dissipated  # the curve's steps, all but the last, give the same energy
    assert found.too_long is not None and not found.too_long.any()


def test_the_equivalent_displacement_and_stress_of_each_mode():
    strain = np.array([[0.01, 0.0, 0.0], [-0.01, 0.0, 0.0], [0.0, 0.003, 0.004], [0.0, -0.003, 0.004]])
    stress = np.array([[1500e6, 0.0, 0.0], [-1500e6, 0.0, 0.0], [0.0, 30e6, 20e6], [0.0, -30e6, 20e6]])
    delta, sigma, shear = equivalent(strain, stress, np.full(4, 2e-3))
    assert delta[0, 0] == pytest.approx(2e-5) and sigma[0, 0] == pytest.approx(1500e6) and delta[0, 1] == 0.0
    assert delta[1, 1] == pytest.approx(2e-5) and sigma[1, 1] == pytest.approx(1500e6)
    assert delta[2, 2] == pytest.approx(2e-3 * 0.005)
    assert sigma[2, 2] * delta[2, 2] == pytest.approx(2e-3 * (30e6 * 0.003 + 20e6 * 0.004))  # sigma delta = L times the work
    assert shear[2, 2] == pytest.approx(80e3 / (90e3 + 80e3)) and delta[3, 2] == pytest.approx(2e-3 * 0.004)
    assert delta[3, 3] == pytest.approx(2e-3 * 0.005)


def test_a_softened_ply_keeps_abaqus_damaged_stiffness_and_never_less_than_the_discount():
    ply = softened(CARBON, np.array([0.5, 0.0, 0.2, 0.0]))
    assert ply.E1 == pytest.approx(0.5 * CARBON.E1) and ply.E2 == pytest.approx(0.8 * CARBON.E2)
    assert ply.G12 == pytest.approx(0.5 * 0.8 * CARBON.G12) and ply.nu12 == pytest.approx(0.5 * CARBON.nu12)
    gone = softened(CARBON, np.array([1.0, 1.0, 1.0, 1.0]))
    assert gone.E1 == pytest.approx(1e-3 * CARBON.E1) and gone.G12 == pytest.approx(1e-3 * CARBON.G12)


def test_an_elements_characteristic_length_is_the_root_of_its_area():
    shell, _, _, _ = pulled_strip(1e-3)
    assert characteristic_lengths(shell) == pytest.approx(np.full(shell.element_count, 1e-3))


def test_the_force_falls_alike_on_two_meshes_where_a_ply_discount_would_not():
    """The saw-tooth's teeth fall at other moves on each mesh, but the move at which the force has halved is the same: the band
    softens over its width, so a narrower row opens further for the same energy."""
    halved = []
    for size in (1e-3, 0.5e-3):
        shell, stacks, held, left = pulled_strip(size)
        found = soften_to_failure(shell, stacks, [[ENERGIES] * 2, [ENERGIES] * 2], held)
        end_move = next(v for v in held.values() if v != 0.0)
        curve = [(f * end_move, -r[left, 0].sum()) for (f, _, _), r in zip(found.curve, found.reactions)]
        top = max(force for _, force in curve)
        i = next(i for i, (_, force) in enumerate(curve) if force < top / 2)
        (u0, f0), (u1, f1) = curve[i - 1], curve[i]
        halved.append(u0 + (f0 - top / 2) / (f0 - f1) * (u1 - u0))
    assert halved[0] == pytest.approx(halved[1], rel=0.03)
    _ = DOFS


def centre_crack(a: float, size: float, energy: float, grow: float = 1.3):
    """A quarter of a square plate 20 a wide with a centre crack 2 a long across its fibres, pulled along them by 100 MPa: the
    crack a soft row of elements, the row ahead of it of the same plies, uniform elements of `size` to 2 mm past the tip and
    growing by `grow` to the edges."""
    def axis(uniform_to, end):
        xs, step = list(np.arange(0.0, uniform_to + 1e-12, size)), size
        while xs[-1] < end:
            step *= grow
            xs.append(min(end, xs[-1] + step))
        if end - xs[-2] < 0.5 * step:
            xs.pop(-2)
        return np.array(xs)

    width = 10 * a
    xs = axis(a + 2e-3, width)
    up = axis(0.0, width)[1:]
    ys = np.concatenate([-up[::-1] - size / 2, [-size / 2, size / 2], up + size / 2])
    n, m = len(xs) - 1, len(ys) - 1
    nodes, elements, index = grid(n, m, lambda s, t: (xs[round(s * n)], ys[round(t * m)], 0.0))
    strong = CARBON.model_copy(update={"strengths": Strengths(F1t=CARBON.strengths.F1t, F1c=CARBON.strengths.F1c,
                                                               F2t=1e10, F2c=1e10, F6=1e10)})  # only the fibres break
    soft = strong.model_copy(update={"E1": strong.E1 * 1e-6, "E2": strong.E2 * 1e-6, "G12": strong.G12 * 1e-6,
                                     "strengths": Strengths(F1t=1e15, F1c=1e15, F2t=1e15, F2c=1e15, F6=1e15)})
    ply, cracked = plies_of([90], lamina=strong), plies_of([90], lamina=soft)
    centre = nodes[elements].mean(axis=1)
    section_of = ((np.abs(centre[:, 1]) < size / 2) & (centre[:, 0] < a)).astype(int)
    shell = FacetShell(nodes=nodes, elements=elements, section_of=section_of, sections=(laminate(ply), laminate(cracked)),
                       reference=np.array([1.0, 0.0, 0.0]))
    held = {(k, dof): 0.0 for k in range(len(nodes)) for dof in (2, 3, 4)}
    held.update({(index(0, j), 0): 0.0 for j in range(m + 1)})  # the crack's middle
    held.update({(index(i, 0), 1): 0.0 for i in range(n + 1)})  # the far edge below, held along the load
    forces = np.zeros((len(nodes), 6))
    for i in range(n):
        for k in (index(i, m), index(i + 1, m)):
            forces[k, 1] += 100e6 * (xs[i + 1] - xs[i]) * PLY / 2
    energies = Energies(fibre_tension=energy, fibre_compression=energy, matrix_mode_one=1e6, matrix_mode_two=1e6)
    found = soften_to_failure(shell, [ply, cracked], [[energies], [energies]], held, forces)
    # orthotropic LEFM (Sih, Paris and Irwin), the crack along x and the fibres along y, with the secant width correction
    a11, a22, a12, a66 = 1 / strong.E2, 1 / strong.E1, -strong.nu12 / strong.E1, 1 / strong.G12
    compliance = np.sqrt(a11 * a22 / 2) * np.sqrt(np.sqrt(a22 / a11) + (2 * a12 + a66) / (2 * a11))
    closed = np.sqrt(energy / (np.pi * a * compliance)) * np.sqrt(np.cos(np.pi * a / (2 * width)))
    return found, closed / 100e6


@pytest.mark.parametrize("size", [0.2e-3, 0.1e-3])
def test_a_centre_crack_grows_at_the_load_fracture_mechanics_gives_on_two_meshes(size):
    """A sharp crack in a wide orthotropic plate, its process zone (about E' G / sigma0^2, 0.6 mm here) over several elements: the
    crack band's ultimate load is linear elastic fracture mechanics' (within a few %), from the energy alone."""
    found, closed = centre_crack(5e-3, size, 50e3)
    assert found.stopped == "gave way"
    assert found.ultimate_factor == pytest.approx(closed, rel=0.03)
