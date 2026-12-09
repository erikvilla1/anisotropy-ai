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


@pytest.mark.parametrize("size", [1e-3, 0.5e-3])
def test_a_strip_pulled_past_its_strength_softens_as_the_crack_bands_closed_form_on_any_mesh(size):
    shell, stacks, held, left = pulled_strip(size)
    found = soften_to_failure(shell, stacks, [[ENERGIES] * 2, [ENERGIES] * 2], held)
    assert found.stopped == "traced"
    sigma0 = WEAKER * CARBON.strengths.F1t
    deltaf = 2 * G_FIBRE / sigma0
    area = WIDE * 2 * PLY
    end_move = held[next(iter(k for k in held if held[k] != 0.0))]
    peak = 0.0
    checked = 0
    for (factor, _, _), reaction in zip(found.curve, found.reactions):
        sigma = -reaction[left, 0].sum() / area
        peak = max(peak, sigma)
        u = factor * end_move
        if sigma < 0.97 * sigma0 and u > sigma0 * BAR / CARBON.E1:  # on the softening branch
            assert u == pytest.approx(sigma * BAR / CARBON.E1 + deltaf * (1 - sigma / sigma0), rel=0.01)
            checked += 1
    assert peak == pytest.approx(sigma0, rel=0.02) and checked >= 5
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


def test_the_force_is_the_same_curve_on_two_meshes_where_a_ply_discount_would_not_be():
    curves = []
    for size in (1e-3, 0.5e-3):
        shell, stacks, held, left = pulled_strip(size)
        found = soften_to_failure(shell, stacks, [[ENERGIES] * 2, [ENERGIES] * 2], held)
        end_move = next(v for v in held.values() if v != 0.0)
        curves.append([(f * end_move, -r[left, 0].sum()) for (f, _, _), r in zip(found.curve, found.reactions)])
    u_fine = np.array([u for u, _ in curves[1]])
    f_fine = np.array([f for _, f in curves[1]])
    for u, f in curves[0]:
        if u_fine.min() <= u <= u_fine.max():
            assert f == pytest.approx(np.interp(u, u_fine, f_fine), rel=0.03, abs=0.02 * f_fine.max())
    _ = DOFS
