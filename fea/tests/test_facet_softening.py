"""Plies that soften by their fracture energies (F7b, ADR-0205 amendment 1): the crack band on our shell.

The proof is the crack band's own closed form. A strip of 0 degree plies, free to narrow, is pulled by moving one end, with one row
of elements a little weaker. Past its strength that row softens while the rest unloads, and the strip's end moves

    u = sigma L / E1 + deltaf (1 - sigma / sigma0),   deltaf = 2 G / sigma0,

whatever the row's width: the energy the crack takes is G times its area. So the force against the end's move is the same curve on
every mesh, which a ply discount's is not."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from test_facet_damage import CARBON, PLY, hashin_index, laminate, plies_of
from test_facet_damage import strip as loaded_strip
from test_facet_ties import grid

from anisotropy_engine.lamina import Strengths
from anisotropy_fea.facet_shell import DOFS, FacetShell, solve_facet
from anisotropy_fea.facet_damage import MODES, hashin_ratios
from anisotropy_fea.facet_softening import (
    LEFT, Energies, Start, _sections, breaking_load, characteristic_lengths, effective_stress, equivalent, fallen, members_of, ply_strains,
    read_plies, soften_to_failure, softened, steps_over, worked_at,
)

BAR, WIDE = 0.02, 0.004  # the strip, m
G_FIBRE = 400e3  # J/m^2: long enough a softening that the 20 mm strip does not snap back (L < 2 G E1 / sigma0^2)
WEAKER = 0.95
ENERGIES = Energies(fibre_tension=G_FIBRE, fibre_compression=G_FIBRE, matrix_mode_one=300.0, matrix_mode_two=800.0)


def pulled_strip(size: float, end_move: float = 2e-4, angles=(0, 0)):
    along, across = round(BAR / size), round(WIDE / size)
    nodes, elements, index = grid(along, across, lambda s, t: (BAR * s, WIDE * t, 0.0))
    strong = plies_of(list(angles))
    weak_lamina = CARBON.model_copy(update={"strengths": Strengths(**{**CARBON.strengths.model_dump(),
                                                                      "F1t": WEAKER * CARBON.strengths.F1t})})
    weak = plies_of(list(angles), lamina=weak_lamina)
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


@pytest.mark.parametrize("across", [None, [[90e6] * 4, [None] * 3]])
def test_every_ply_is_read_as_its_own_parts_read_it(across):
    """`read_plies` against the functions it takes in one pass, to the last bit: two sections of different stacks, some plies cracked, some
    modes begun, some at their last tooth, and elements that nothing strains."""
    rng, ne = np.random.default_rng(3), 400
    plies = [plies_of([0, 45, -45, 90]), plies_of([90, 30, 0])]
    base = rng.integers(0, 2, ne)
    of, whole = members_of(base, 2), (ne, 4, 4)
    solution = SimpleNamespace(strain=1e-3 * rng.normal(size=(ne, 3)) * (rng.random((ne, 1)) > 0.05), curvature=rng.normal(size=(ne, 3)))
    solution.curvature[:100] = 0.0
    solution.curvature[solution.strain[:, 0] == 0.0] = 0.0
    damage = np.where(rng.random(whole) < 0.2, rng.random(whole), 0.0)
    tooth, last = rng.integers(0, 5, whole) * (rng.random(whole) < 0.3), np.full(whole, 4)
    length, delta0, reach = (rng.random(whole) for _ in range(3))
    strains, stresses, trigger = read_plies(solution, plies, of, damage, length, across, tooth, last, delta0, reach)
    assert np.array_equal(strains, ply_strains(solution, plies, base))
    expected = np.full(whole, np.inf)
    for s, stack in enumerate(plies):
        for k, ply in enumerate(stack):
            at = of[s], k
            stress = effective_stress(strains[at], ply.material, damage[at])
            assert np.array_equal(stresses[at], stress)
            delta = equivalent(strains[at], stress, length[at], ply.material.E1)[0]
            with np.errstate(divide="ignore", invalid="ignore"):
                onward = np.where((tooth[at] < last[at]) & (delta > 0), delta0[at] * reach[at] / delta, np.inf)
            expected[at] = np.where(tooth[at] == 0, hashin_ratios(stress, ply.material.strengths, across and across[s][k]), onward)
    expected[~np.isfinite(expected) | (expected <= 0)] = np.inf
    assert np.isfinite(expected).any(axis=(0, 1)).all() and np.array_equal(trigger, expected)


@pytest.mark.parametrize("high", [2e-3, 1e-4])
def test_a_row_split_through_holds_nothing_however_far_its_sides_slide(high):
    """A [0/90/90/0] sheet whose middle row has split along its 0 fibres, its far side moved along the split: nothing holds it but what
    a ply keeps, in low rows as in square elements. The drilling tie once followed the fibres left whole, and there a split broken
    through carried a load that grew with its slide: a pressed plate with a hole read 1.9 times what it takes (ADR-0205 amendment 13)."""
    heights = np.array([0.0, 4e-3, 6e-3, 6e-3 + high, 8e-3 + high, 12e-3 + high])
    nodes, elements, index = grid(10, 5, lambda s, t: (0.02 * s, float(np.interp(5 * t, range(6), heights)), 0.0))
    plies = plies_of([0, 90, 90, 0])
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.zeros(len(elements), int), sections=(laminate(plies),),
                       reference=np.array([1.0, 0.0, 0.0]))
    held = {(index(i, 0), dof): 0.0 for i in range(11) for dof in (0, 1, 2)} | {(index(i, 5), dof): 0.0 for i in range(11) for dof in (1, 2)}
    held |= {(index(i, 5), 0): 1e-4 for i in range(11)}
    middle = np.asarray(nodes)[np.asarray(elements)].mean(axis=1)[:, 1]
    split = np.zeros((len(elements), 4, 4))
    split[(middle > 6e-3) & (middle < 6e-3 + high), :, 3] = 1 - LEFT
    whole, broken = (solve_facet(_sections(shell, [plies], shell.section_of, d), dict(held)) for d in (0 * split, split))
    slide = [abs(sum(s.reaction[index(i, 5), 0] for i in range(11))) for s in (whole, broken)]
    assert slide[1] < 1e-3 * slide[0]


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
    delta, sigma, shear = equivalent(strain, stress, np.full((4, 4), 2e-3), 150e9)
    assert delta[0, 0] == pytest.approx(2e-5) and sigma[0, 0] == pytest.approx(1500e6) and delta[0, 1] == 0.0
    assert delta[1, 1] == pytest.approx(2e-5) and sigma[1, 1] == pytest.approx(1500e6)
    assert delta[2, 2] == pytest.approx(2e-3 * 0.005)
    assert sigma[2, 2] * delta[2, 2] == pytest.approx(2e-3 * (30e6 * 0.003 + 20e6 * 0.004))  # sigma delta = L times the work
    assert shear[2, 2] == pytest.approx(80e3 / (90e3 + 80e3)) and delta[3, 2] == pytest.approx(2e-3 * 0.004)
    assert delta[3, 3] == pytest.approx(2e-3 * 0.005)


def test_a_softened_ply_keeps_abaqus_damaged_stiffness_and_a_broken_one_next_to_none():
    ply = softened(CARBON, np.array([0.5, 0.0, 0.2, 0.0]))
    assert ply.E1 == pytest.approx(0.5 * CARBON.E1) and ply.E2 == pytest.approx(0.8 * CARBON.E2)
    assert ply.G12 == pytest.approx(0.5 * 0.8 * CARBON.G12) and ply.nu12 == pytest.approx(0.5 * CARBON.nu12)
    gone = softened(CARBON, np.array([1.0, 1.0, 1.0, 1.0]))
    assert gone.E1 == pytest.approx(LEFT * CARBON.E1) and gone.G12 == pytest.approx(LEFT * CARBON.G12) and LEFT <= 1e-5


def test_an_elements_characteristic_length_is_the_root_of_its_area():
    shell, _, _, _ = pulled_strip(1e-3)
    assert characteristic_lengths(shell) == pytest.approx(np.full(shell.element_count, 1e-3))


@pytest.mark.parametrize(("angle", "mode", "energy"), [(0, "fibre_tension", G_FIBRE), (90, "matrix_mode_one", 300.0)])
def test_a_square_turned_across_its_crack_takes_the_energy_of_the_crack_it_carries(angle, mode, energy):
    """A square of 0.5 mm turned 45 degrees to the pull. Squares turned so stand in a row across the pull each half over the next, so
    each carries half its diagonal of the crack: G times that, its thickness deep. Its area over its whole extent across the pull
    charged it twice that, and the root of its area 1.41 times. (A matrix mode's few coarse teeth leave 0.3 to 0.5 % of the energy untaken, on a straight square too.)"""
    half = 0.5e-3 / np.sqrt(2)  # half its diagonal, m
    nodes = np.array([[-half, 0.0, 0.0], [0.0, -half, 0.0], [half, 0.0, 0.0], [0.0, half, 0.0]])
    far = Strengths(F1t=1e12, F1c=1e12, F2t=1e12, F2c=1e12, F6=1e12)
    one = {"fibre_tension": "F1t", "matrix_mode_one": "F2t"}[mode]
    ply = plies_of([angle], lamina=CARBON.model_copy(update={"strengths": far.model_copy(update={one: getattr(CARBON.strengths, one)})}))
    shell = FacetShell(nodes=nodes, elements=np.array([[0, 1, 2, 3]]), section_of=np.zeros(1, int), sections=(laminate(ply),),
                       reference=np.array([1.0, 0.0, 0.0]))
    energies = Energies(**{"fibre_tension": 1e9, "fibre_compression": 1e9, "matrix_mode_one": 1e9, "matrix_mode_two": 1e9, mode: energy})
    held = {(n, dof): 0.0 for n in range(4) for dof in range(6)} | {(2, 0): 1e-4}  # one corner pulled away from the other three
    found = soften_to_failure(shell, [ply], [[energies]], held)
    assert found.stopped == "traced" and not found.too_long.any()
    assert found.dissipated == pytest.approx(energy * half * PLY, rel=1e-3 if angle == 0 else 5e-3)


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
    """A quarter of a square plate 80 a wide with a centre crack 2 a long across its fibres, pulled along them by 100 MPa: the
    crack a soft row of elements, the row ahead of it of the same plies, uniform elements of `size` to 2 mm past the tip and
    growing by `grow` to the edges. The plate is that wide for the closed answer below, a wide sheet's: at 20 a, as tall as it is wide
    and stiff along the pull, the crack adds 2.3 % more compliance than the sheet's, on any mesh, and at 80 a within 0.1 %."""
    def axis(uniform_to, end):
        xs, step = list(np.arange(0.0, uniform_to + 1e-12, size)), size
        while xs[-1] < end:
            step *= grow
            xs.append(min(end, xs[-1] + step))
        if end - xs[-2] < 0.5 * step:
            xs.pop(-2)
        return np.array(xs)

    width = 40 * a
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


def line_crack(a: float, zone: float, count: int = 200) -> float:
    """The load a centre crack 2 a long carries in a wide sheet over what fracture mechanics says of a sharp one, the material ahead of
    each tip holding its strength at first and nothing once it has opened by twice its energy over its strength, in a straight line
    between: Muskhelishvili's openings of a sheet's crack under its far stress and the zone's own stresses, and no stress peak at the
    zone's end (Barenblatt; Dugdale). `zone` is E' G / strength^2. No elements, and nothing of the module's. In strengths, with E' 1."""
    best = 0.0
    for reach in np.linspace(0.3, 1.2, 46) * zone:
        end, first = a + reach, np.arcsin(a / (a + reach))
        half = (np.pi / 2 - first) / count / 2
        at = first + half * (2 * np.arange(count) + 1)
        points, weights = np.polynomial.legendre.leggauss(8)
        rise = end * np.cos(at)
        opens = np.zeros((count, count))  # the closing at each point by a stress of 1 over each piece of the zone
        for point, weight in zip(points, weights, strict=True):
            there = end * np.cos(at + half * point)
            opens += 4 / np.pi * np.log(np.abs((rise[:, None] + there) / (rise[:, None] - there))) * there * half * weight
        # the logarithm's own piece exactly
        opens[np.diag_indices(count)] -= 4 / np.pi * rise * half * (2 * (np.log(half) - 1) - (weights * np.log(np.abs(half * points))).sum())
        rows = np.zeros((count + 1, count + 1))
        rows[:count, :count] = np.eye(count) - opens / (2 * zone)
        rows[:count, count] = 4 * rise / (2 * zone)
        rows[count, :count], rows[count, count] = 2 * half, -np.pi / 2
        found = np.linalg.solve(rows, np.append(np.ones(count), 0.0))
        if found[:count].min() < 0:  # opened through: the crack has grown
            break
        best = max(best, float(found[count]))
    return best / np.sqrt(zone / (np.pi * a))


@pytest.mark.parametrize("size", [0.2e-3, 0.1e-3])
def test_a_centre_crack_grows_at_the_load_fracture_mechanics_gives_on_two_meshes(size):
    """A crack in a wide orthotropic plate, its breaking zone (E' G / sigma0^2 is 0.61 mm here) over several elements: the crack band's
    ultimate load is the line crack's, 0.9755 of what linear elastic fracture mechanics says of a sharp one, whose zone has no length."""
    owed = line_crack(5e-3, 0.61184e-3)
    assert owed == pytest.approx(0.9755, abs=2e-4) and line_crack(40e-3, 0.61184e-3) == pytest.approx(0.9967, abs=2e-4)
    found, closed = centre_crack(5e-3, size, 50e3)
    assert found.stopped == "gave way"
    assert found.ultimate_factor == pytest.approx(owed * closed, rel=0.03)
    # and as it runs it needs less and less load, what fracture mechanics says of a crack as long as it then is: over each element's
    # length of growth, the load that does the work its energy takes. A broken ply that keeps a thousandth of its stiffness pulls the
    # open crack shut, and this read 5 % too high at 0.2 mm and 12 % at 0.1 mm by 1.5 mm of growth, and higher the further it ran
    load, _, soft = np.array(found.curve).T
    given = 0.5 * load[:-1] ** 2 * soft[:-1] * (1 - soft[:-1] / soft[1:])
    grown = np.append(0.0, np.cumsum(given)) / (50e3 * PLY)
    marks = np.searchsorted(grown, np.arange(0.3e-3, 1.1e-3, size))
    assert len(marks) >= 4 and marks[-1] < len(grown)
    for begin, end in zip(marks[:-1], marks[1:], strict=True):
        reads = np.sqrt(2 * given[begin:end].sum() / (soft[end] - soft[begin]))
        assert reads == pytest.approx(closed * np.sqrt(5e-3 / (5e-3 + 0.5 * (grown[begin] + grown[end]))), rel=0.03)


def begun(point, element, next_ones=(), energy=1.0):
    return Start(point=point, element=element, ply=0, energy=energy, near=1.0, next_ones=np.array(next_ones, dtype=int))


def test_a_load_held_while_a_ply_splits_is_read_by_the_splits_work_and_not_at_its_peak():
    """A fibre break begun at 1.0 rests while the plies split under loads up to 1.8: read over the energy of the split's last element to
    begin, and as it stands where no split has begun. Not read where the run ends inside that step."""
    load = np.array([1.0, 0.9, 1.8, 1.2, 1.5, 1.1])
    given = np.full(6, 0.5)
    rise = 2 * given / load**2
    rest, cracks = np.array([0, 0, 1, 0, 0, 0], dtype=bool), np.array([0.0, 1.0, 0.0, 0.0, 0.0, 0.0])
    point, over = breaking_load(load, given, rise, [begun(0, 0, [1])], np.zeros((3, 3)), rest, cracks)
    assert point == 2 and over * load[2] == pytest.approx(np.sqrt(2 * 1.0 / rise[2:4].sum())) and 1.2 < over * load[2] < 1.8
    point, over = breaking_load(load, given, rise, [begun(0, 0, [1])], np.zeros((3, 3)), rest, np.zeros(6))
    assert (point, over) == (2, 1.0)
    point, over = breaking_load(load, given, rise, [begun(0, 0, [1])], np.zeros((3, 3)), rest, 5 * cracks)
    assert over * load[point] < 1.2


def test_a_step_of_a_break_whose_next_element_begins_elsewhere_is_read_over_its_own_energy():
    """Element 0 begins on its own at 1.0, 1 beside it at 1.2, and 2, near them and beside neither, at 2.0: the step from 2 takes the
    energy of all that began with it, and its load is the one that does the same work, not its first peak nor the load of the steps
    before. Not read where the run ends inside it."""
    load = np.array([1.0, 0.9, 1.2, 1.1, 2.0, 1.6, 1.8, 1.0])
    given = np.full(8, 0.5)
    rise = 2 * given / load**2
    middles = np.zeros((3, 3))
    first, beside = begun(0, 0, [1]), begun(2, 1)
    point, over = breaking_load(load, given, rise, [first, beside, begun(4, 2)], middles)
    assert point == 4 and over * load[4] == pytest.approx(np.sqrt(2 * 1.0 / rise[4:6].sum())) and 1.6 < over * load[4] < 2.0
    # a second ply breaks through the same element with it: twice the energy, so twice the steps
    point, over = breaking_load(load, given, rise, [first, beside, begun(4, 2), begun(4, 2)], middles)
    assert over * load[point] == pytest.approx(np.sqrt(2 * 2.0 / rise[4:8].sum()))
    # more than the run took before it ended: 2.0 is not read for want of the rest
    point, over = breaking_load(load, given, rise, [first, beside, begun(4, 2, energy=9.0)], middles)
    assert over * load[point] < 1.3


def test_ends_that_run_at_once_but_begin_a_few_steps_apart_are_read_over_an_element_of_each():
    """A break runs from both sides of a hole: elements 0 and 1 begin together, then 2 beyond 0 and 3 beyond 1 a point apart, neither
    right beside. The cracks' work goes to both ends, so either's step takes both energies: over one's alone it is half a step, read
    near its peak, and the load is too high."""
    load = np.array([1.0, 0.9, 2.0, 1.95, 1.8, 1.6, 1.5, 1.4])
    given = np.full(8, 0.5)
    rise = 2 * given / load**2
    middles = np.array([[2.0, 0, 0], [-2.0, 0, 0], [2.5, 0, 0], [-2.5, 0, 0], [2.9, 0, 0]])
    first = [begun(0, 0), begun(0, 1)]
    one, other = begun(2, 2), begun(3, 3)
    both = np.sqrt(2 * 2.0 / rise[2:6].sum())  # an element of each, 2 J, from the first's beginning
    ends, running = steps_over(given, [*first, one, other], middles)
    assert ends == [4, 4, 6, 6] and running == [other, one]
    point, over = breaking_load(load, given, rise, [*first, one, other], middles)
    assert point == 2 and over * load[point] == pytest.approx(both) and both < 1.83 < np.sqrt(2 * 1.0 / rise[2:4].sum())
    # begun in one step they are read alike
    point, over = breaking_load(load, given, rise, [*first, one, begun(2, 3)], middles)
    assert point == 2 and over * load[point] == pytest.approx(both)
    # an end that goes on a little way off, element 4 beyond 2, is still one end: the step from 2 takes one element of it
    ends, _ = steps_over(given, [*first, one, other, begun(4, 4)], middles)
    assert ends[2] == 6
    # and where the load rises past the last end's beginning, the peak is read over an element of both ends before it
    load = np.array([1.0, 0.9, 1.5, 1.4, 1.6, 1.7, 1.9, 2.0, 1.0])
    given = np.full(9, 0.5)
    rise = 2 * given / load**2
    starts = [begun(0, 0, energy=0.2), begun(0, 1, energy=0.2), begun(2, 2, energy=1.8), begun(3, 3, energy=1.8)]
    point, over = breaking_load(load, given, rise, starts, middles)
    assert point == 7 and over * load[point] == pytest.approx(np.sqrt(2 * 4.0 / rise[:8].sum()))
    # an end over and done before the last began has no part in it
    starts = [begun(0, 0, energy=0.2), begun(0, 1, energy=0.2), begun(2, 2, energy=0.4), begun(4, 3, energy=1.0)]
    point, over = breaking_load(load, given, rise, starts, middles)
    assert point == 7 and over * load[point] == pytest.approx(np.sqrt(2 * 1.0 / rise[6:8].sum()))


def test_a_break_that_begins_far_off_is_read_at_that_load_only_once_no_other_end_runs():
    """Element 0's break runs at about 1.5 and its teeth peak at 2.0. Element 1, further from it than its softening length, begins at that
    peak: were 2.0 read as the load of a part still whole, a coarse tooth would set the strength. Once the first break is over the
    second has begun by itself, and what it begins at is what the part carries."""
    load = np.array([1.0, 0.9, 2.0, 1.4, 1.3, 1.2, 1.1, 1.0])
    given = np.full(8, 0.5)
    rise = 2 * given / load**2
    far = np.array([[0.0, 0, 0], [5.0, 0, 0], [0.5, 0, 0]])
    # two joules to break each: the second begins inside the first's step, so either's is over with four, at the end of the curve
    starts = [begun(0, 0, energy=2.0), begun(2, 1, energy=2.0)]
    point, over = breaking_load(load, given, rise, starts, far)
    assert point == 2 and over * load[point] == pytest.approx(np.sqrt(2 * 3.0 / rise[2:8].sum())) and over * load[point] < 1.5
    # the point the first is over at is where it goes on, at its next peak: still running
    for beside in ([], [2]):
        starts = [begun(0, 0, beside, energy=1.0), begun(2, 1, energy=2.0), *([begun(2, 2, energy=2.0)] if beside else [])]
        point, over = breaking_load(load, given, rise, starts, far)
        assert over * load[point] < 1.5
    # half a joule: over before the second begins, which is then read at its own load
    point, over = breaking_load(load, given, rise, [begun(0, 0, energy=0.5), begun(2, 1, energy=2.0)], far)
    assert (point, over) == (2, 1.0)


def test_the_load_of_the_last_steps_is_read_by_their_work_and_only_once_there_are_so_many():
    """At a held load P a step that adds the compliance c gives up P^2 c / 2, whatever the peaks between."""
    rise = [0.2, 0.1, 0.3]
    given = [0.5 * 4.0 * rise[0], 0.5 * 1.0 * rise[1], 0.5 * 1.0 * rise[2]]
    assert worked_at(given, rise, 2) == pytest.approx(1.0)
    assert worked_at(given, rise, 4) == np.inf and worked_at([0.1, 0.1], [0.0, 0.0], 2) == np.inf


def test_a_tooth_far_down_that_takes_next_to_no_energy_has_not_let_the_load_fall():
    """The load has fallen once the last steps' work says so, over the energy of a step of the break."""
    starts = [begun(0, 0)]
    loads, given = [1.3, 1.5, 0.4, 1.6], [0.5, 0.5, 0.001, 0.5]
    rise = [2 * g / f**2 for f, g in zip(loads, given, strict=True)]
    assert not fallen(loads, given, rise, starts, 0.8 * 1.6)
    assert not fallen(loads[:3], given[:3], rise[:3], starts, 0.8 * 1.5)
    loads, given = loads + [0.9, 0.8], given + [0.5, 0.5]
    rise = [2 * g / f**2 for f, g in zip(loads, given, strict=True)]
    assert fallen(loads, given, rise, starts, 0.8 * 1.6)
    assert not fallen(loads[-1:], given[-1:], rise[-1:], starts, 0.8 * 1.6)  # less than a step's energy taken yet


# A laminate pulled by a grip that moves (ADR-0205 amendment 2): a strip 60 mm by 12 mm, one end held and the other moved along it.
LONG, BROAD = 0.06, 0.012
PULL = 1e-3  # the stated move, m
LAMINATE_ENERGIES = Energies(fibre_tension=100e3, fibre_compression=100e3, matrix_mode_one=300.0, matrix_mode_two=800.0)
CROSS, QUASI = [0, 90, 90, 0], [0, 45, 90, -45, -45, 90, 45, 0]


def gripped(angles, size: float, narrowing: bool = True):
    """The strip, its plies, what holds it and the held end's nodes: both ends held out of plane and in their turns, the far end
    moved by `PULL` along the strip. `narrowing` leaves the ends free to narrow (one corner held across), so the strip is in one
    state all over; otherwise both grips hold their width, as clamped tabs do."""
    along, across = round(LONG / size), round(BROAD / size)
    nodes, elements, index = grid(along, across, lambda s, t: (LONG * s, BROAD * t, 0.0))
    stack = plies_of(angles)
    shell = FacetShell(nodes=nodes, elements=elements, section_of=np.zeros(len(elements), int), sections=(laminate(stack),),
                       reference=np.array([1.0, 0.0, 0.0]))
    held = {}
    for j in range(across + 1):
        for end in (0, along):
            for dof in ((0, 2, 3, 4, 5) if narrowing else range(6)):
                held[(index(end, j), dof)] = 0.0
        held[(index(along, j), 0)] = PULL
    if narrowing:
        held[(index(0, 0), 1)] = 0.0
    return shell, [stack], held, [index(0, j) for j in range(across + 1)]


def pulled(angles, size: float, narrowing: bool = True, **more):
    """The run, and its curve as (the grip's move m, the force on the held end N) at each step."""
    shell, stacks, held, left = gripped(angles, size, narrowing)
    found = soften_to_failure(shell, stacks, [[LAMINATE_ENERGIES] * len(angles)], held, **more)
    return found, [(f * PULL, -r[left, 0].sum()) for (f, _, _), r in zip(found.curve, found.reactions)]


def laminate_by_hand(angles, lamina=None, ply: float | None = None) -> list[tuple[float, float, int, str]]:
    """Laminate theory worked on its own for a strip free to narrow, pulled along x: each failure's strain along x, the force per
    width just before it (N/m), its ply and its mode, to the first fibre failure. A ply whose matrix has failed keeps `LEFT`
    of E2 and G12 (the elements here are too long for a matrix crack's energy, so it fails at once); a mode is read with the
    stress its ply would carry undamaged. `lamina` and `ply`, the plies' material and thickness (m), are this file's without them."""
    lamina, ply = lamina or CARBON, ply or PLY
    st = lamina.strengths
    cracked = [False] * len(angles)
    events = []
    for _ in range(len(angles) + 1):
        A = np.zeros((3, 3))
        turned = []
        for a, gone in zip(angles, cracked, strict=True):
            keep = LEFT if gone else 1.0
            E1, E2, G12, nu12 = lamina.E1, lamina.E2 * keep, lamina.G12 * keep, lamina.nu12
            under = 1 - nu12 * nu12 * E2 / E1
            Q = np.array([[E1 / under, nu12 * E2 / under, 0.0], [nu12 * E2 / under, E2 / under, 0.0], [0.0, 0.0, G12]])
            c, s = np.cos(np.radians(a)), np.sin(np.radians(a))
            T = np.array([[c * c, s * s, c * s], [s * s, c * c, -c * s], [-2 * c * s, 2 * c * s, c * c - s * s]])  # strain to the ply's axes
            A += T.T @ Q @ T * ply
            turned.append(T)
        strain = np.array([1.0, *np.linalg.solve(A[1:, 1:], -A[1:, 0])])  # no force across the strip and no shear force
        under = 1 - lamina.nu12**2 * lamina.E2 / lamina.E1
        whole = np.array([[lamina.E1 / under, lamina.nu12 * lamina.E2 / under, 0.0],
                          [lamina.nu12 * lamina.E2 / under, lamina.E2 / under, 0.0], [0.0, 0.0, lamina.G12]])
        reach = []
        for k, T in enumerate(turned):
            for m, index in enumerate(hashin_index(*(whole @ T @ strain), st)):
                if index > 0 and not (m >= 2 and cracked[k]):
                    reach.append((1 / np.sqrt(index), k, MODES[m]))
        lowest = min(r for r, _, _ in reach)
        now = [(k, mode) for r, k, mode in reach if r <= lowest * (1 + 1e-9)]
        events += [(lowest, float(A[0] @ strain) * lowest, k, mode) for k, mode in now]
        if any(mode.startswith("fibre") for _, mode in now):
            return events
        for k, _ in now:
            cracked[k] = True
    raise AssertionError("no fibre failed")


@pytest.mark.parametrize("angles", [CROSS, QUASI])
@pytest.mark.parametrize("size", [6e-3, 3e-3])
def test_a_laminate_pulled_by_its_grip_cracks_and_breaks_where_laminate_theory_says_on_two_meshes(angles, size):
    """Free to narrow, the strip is in one state all over: its matrix cracks at laminate theory's moves, ply group by ply group, each
    dropping its stiffness while the pull goes on, and its largest force is where the 0 degree fibres break. The fibre crack starts
    along one line of elements, the force falls with the curve turning back, and the run ends there."""
    found, curve = pulled(angles, size)
    by_hand = laminate_by_hand(angles)
    assert by_hand[-1][3] == "fibre tension" and angles[by_hand[-1][2]] == 0
    first, last = by_hand[0], by_hand[-1]
    assert curve[0][0] == pytest.approx(first[0] * LONG, rel=1e-4) and curve[0][1] == pytest.approx(first[1] * BROAD, rel=1e-4)
    top = int(np.argmax([force for _, force in curve]))
    assert curve[top][0] == pytest.approx(last[0] * LONG, rel=1e-3) and curve[top][1] == pytest.approx(last[1] * BROAD, rel=1e-3)
    assert found.ultimate_factor * PULL == pytest.approx(curve[top][0])
    assert curve[top][1] > 1.5 * curve[0][1]  # the matrix cracks are not the end
    assert curve[1][1] / curve[1][0] < 0.97 * curve[0][1] / curve[0][0]  # and each drops the strip's stiffness
    # the order: every matrix crack of laminate theory before the fibres, each in every element at once, the fibres along one line
    for strain, _, k, mode in (event for event in by_hand if not event[3].startswith("fibre")):
        steps = found.step[:, k, MODES.index(mode)]
        assert (steps >= 0).all() and steps.max() < top
        assert curve[int(steps.min())][0] == pytest.approx(strain * LONG, rel=1e-3)
    fibres = found.step[:, by_hand[-1][2], 0]
    assert (fibres == top).sum() == round(BROAD / size)  # one line across the fibres starts the crack
    assert found.at_ultimate is not None and not found.at_ultimate[:, :, :2].any()  # no fibre damage yet at the largest force
    assert found.stopped == "gave way" and curve[-1][1] < 0.5 * curve[top][1] and curve[-1][0] < curve[top][0]
    assert found.solves < 100  # the largest force is the third point; a fibre mode's 32 teeth (15 before amendment 12) fill the fall


def test_one_state_all_over_carries_its_strength_and_no_more_on_a_fine_mesh():
    """A strip of 0 degree plies under a force, its elements far shorter than its fibres' energy lets them soften in: every
    element reaches its strength together. One line of them starts the crack and the strip carries its strength, 600 N/mm. (Softened
    all together, with each tooth placed by its energy alone, it read 779.5.)"""
    shell, plies, held, forces = loaded_strip([0, 0], along=32, across=8)
    energies = Energies(fibre_tension=400e3, fibre_compression=400e3, matrix_mode_one=300.0, matrix_mode_two=800.0)
    found = soften_to_failure(shell, plies, [[energies] * 2], held, forces)
    assert found.stopped == "gave way"
    assert found.ultimate_factor == pytest.approx(CARBON.strengths.F1t * 2 * PLY / 1000.0, rel=1e-6)
    assert (found.step[:, 0, 0] == 0).sum() == 8


def test_a_force_and_a_moved_grip_break_a_laminate_at_the_same_force():
    """The cross ply strip under a force per width, and pulled by its grip: the largest force per width is the same."""
    shell, plies, held, forces = loaded_strip(CROSS)
    loaded = soften_to_failure(shell, plies, [[LAMINATE_ENERGIES] * 4], held, forces)
    _, curve = pulled(CROSS, 6e-3)
    assert loaded.stopped == "gave way"
    assert loaded.ultimate_factor * 1000.0 == pytest.approx(max(force for _, force in curve) / BROAD, rel=1e-3)


def test_grips_that_hold_the_width_break_the_fibres_at_their_corners_and_the_run_ends_once_the_force_has_halved():
    """Clamped grips keep the strip from narrowing, so the stress peaks at their corners and the fibres break there a little
    sooner than in the strip free to narrow. The crack then runs with the grip held: the curve turns back, and it is followed
    until the force is under half its largest (`fell`), not to the end. Followed only to 0.8, the largest force is the same."""
    free, free_curve = pulled(QUASI, 3e-3)
    found, curve = pulled(QUASI, 3e-3, narrowing=False)
    top = int(np.argmax([force for _, force in curve]))
    largest = max(force for _, force in free_curve)
    assert 0.95 * largest < curve[top][1] < largest
    assert found.stopped == "gave way" and found.solves < 110  # 91: a fibre mode falls in 32 teeth, 15 before amendment 12
    assert curve[-1][1] < 0.5 * curve[top][1] and min(move for move, _ in curve[top:]) < curve[top][0]
    assert all(force >= 0.5 * curve[top][1] for _, force in curve[top:-1])
    sooner, _ = pulled(QUASI, 3e-3, narrowing=False, fell=0.8)
    assert sooner.ultimate_factor == found.ultimate_factor and sooner.solves < found.solves


@pytest.mark.parametrize("size", [1e-3, 0.5e-3])
def test_a_broken_strip_is_not_pulled_on_to_open_the_cracks_left_in_what_unloaded(size):
    """A cross ply strip with a weaker row: its 90 degree plies crack all over, then the weaker row's fibres soften to nothing while
    the rest unloads, its matrix cracks left part open. The run ends there, the strip broken, and its largest force and the energy
    its fibre crack took (G times its area, with a little from the matrix cracks) are the same on both meshes: it is not pulled on
    by its plies' residual stiffness to the stronger rows' strength."""
    shell, stacks, held, left = pulled_strip(size, angles=CROSS)
    found = soften_to_failure(shell, stacks, [[ENERGIES] * 4, [ENERGIES] * 4], held)
    end_move = next(v for v in held.values() if v != 0.0)
    curve = [(f * end_move, -r[left, 0].sum()) for (f, _, _), r in zip(found.curve, found.reactions)]
    assert found.stopped in ("traced", "gave way") and found.solves < 60
    # the load the strip breaks at is read where its weaker row begins to break; a later tooth of the curve stands a third of a per cent
    # over it on the finer mesh, the mesh's own peak, which `breaking_load` does not read (ADR-0205 amendment 12)
    assert curve[found.top][1] * found.of_top == pytest.approx(2320.6, rel=1e-3)
    assert found.ultimate_factor == pytest.approx(found.curve[found.top][0] * found.of_top)
    assert max(force for _, force in curve) == pytest.approx(2320.6, rel=5e-3)
    assert 0.99 < found.dissipated / (G_FIBRE * WIDE * 2 * PLY) < 1.03
