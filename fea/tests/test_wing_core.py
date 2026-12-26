"""The shear of a wing's cores in its CalculiX model, and its cored panels' buckling (ADR-0117 amendment 4). CalculiX's composite shell is a
brick whose layers share one shear strain, so a cored section written with its materials' own shear moduli is many times too stiff in
shear and its core reads far too little of it. Here a cantilever strip of a wing's skin is solved from the wing model's own deck against
beam theory with the core's shear, and the engine's buckling of a cored panel against our own shell's.
"""

import math

import numpy as np
import pytest
from test_facet_buckling import edge_forces
from test_facet_shell import grid
from test_wing_model import example, needs_ccx

from anisotropy_engine.buckling import ritz_buckling
from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.sandwich import core_shear_stiffness
from anisotropy_engine.wing.description import CoreMaterial, Layup
from anisotropy_engine.wing.section import member_laminate
from anisotropy_fea.facet_modes import buckling_modes
from anisotropy_fea.facet_shell import FacetShell, Laminate, solve_facet
from anisotropy_fea.mesh import _shear_of, _shear_profile
from anisotropy_fea.wing_model import (
    CORE_SHEAR, QuadraticMesh, WingModel, core_shear, core_transverse, layer_transverse, layers, orientation_groups, out_of_plane, run_wing_model,
    section_plies, shear_forces, shell_sections, write_deck,
)
from anisotropy_fea.wing_shape import Part

LONG, WIDE, SIDE, PULL = 0.060, 0.020, 0.005, 10.0  # m, m, m, N: the strip, its elements' side and the force across its free end


def cored(half=(0.0, 90.0), core_m=0.010, shear_modulus_Pa=15e6) -> Layup:
    """A skin of the example wing's material over a core of a stated shear modulus."""
    skin = example()[0].skin
    return skin.model_copy(update=dict(half_stack_deg=tuple(float(a) for a in half), core_thickness_m=core_m,
                                       core=CoreMaterial(name="stated", modulus_Pa=50e6, shear_modulus_Pa=shear_modulus_Pa, shear_strength_Pa=1e6)))


def strip(layup: Layup) -> WingModel:
    """The wing model of a flat strip of skin along the span, clamped at the root, with one load pattern: PULL up across its free end."""
    n, m = round(LONG / SIDE), round(WIDE / SIDE)
    ids, nodes = {}, []

    def node(i, j):
        if (i, j) not in ids:
            ids[i, j] = len(nodes)
            nodes.append((j * SIDE / 2, i * SIDE / 2, 0.0))
        return ids[i, j]
    elements = [[node(2 * i, 2 * j), node(2 * i, 2 * j + 2), node(2 * i + 2, 2 * j + 2), node(2 * i + 2, 2 * j),
                 node(2 * i, 2 * j + 1), node(2 * i + 1, 2 * j + 2), node(2 * i + 2, 2 * j + 1), node(2 * i + 1, 2 * j)]
                for i in range(n) for j in range(m)]
    mesh = QuadraticMesh(nodes=np.array(nodes), elements=np.array(elements), element_sets={"Upper skin": np.arange(len(elements))},
                         root=np.array([k for (i, _), k in ids.items() if i == 0]))
    part_of = np.full(len(elements), "Upper skin", dtype=object)
    kind_of = np.full(len(elements), "skin", dtype=object)
    parts = {"Upper skin": Part("Upper skin", "skin", layup.fiber_thickness_m + layup.core_thickness_m, LONG * WIDE, None, stack=layup)}
    sections, section_of = shell_sections(parts, part_of)
    force = np.zeros(len(nodes))
    for j in range(m):  # an even line load on a quadratic edge: 1/6, 4/6, 1/6 of each element's
        force[[ids[2 * n, 2 * j], ids[2 * n, 2 * j + 1], ids[2 * n, 2 * j + 2]]] += PULL / m * np.array([1, 4, 1]) / 6
    wing, envelope = example()
    model = WingModel(wing=wing, envelope=envelope, section=None, mesh=mesh, part_of=part_of, kind_of=kind_of, section_of=section_of,
                      sections=sections, parts=parts, groups=orientation_groups(mesh, kind_of, section_of), patterns={"lift": force},
                      deck="", element_size_m=SIDE, build_seconds=0.0)
    model.deck = write_deck(model)
    return model


def theory(layup: Layup) -> tuple[float, float]:
    """The strip's tip deflection, m, as a beam that bends and shears, and the stress in its core at PULL, Pa, from the plies' equilibrium."""
    stack = layers(layup)
    plies = section_plies(layup, stack)
    H = core_transverse(layup, stack) * sum(layer.thickness_m for layer in stack)
    D = member_laminate(layup).D
    d11 = np.linalg.inv(D)[0, 0]
    k = next(k for k, layer in enumerate(stack) if layer.material == "CORE")
    T = max(abs(_shear_of(_shear_profile(plies)[k][2](t))[0, 0]) for t in (0, 0.5, 1))
    return PULL * LONG**3 / 3 * d11 / WIDE + PULL * LONG / (H[0, 0] * WIDE), PULL / WIDE * T


def our_shell(layup: Layup) -> Laminate:
    """The section as our own shell takes it, its shear stiffness the plies' equilibrium's."""
    stack = layers(layup)
    A, B, D = abd_matrices(section_plies(layup, stack))
    whole = sum(layer.thickness_m for layer in stack)
    return Laminate(A=A, B=B, D=D, H=core_transverse(layup, stack) * whole)


def tip_on_our_shell(layup: Layup, n: int = 24, m: int = 8) -> float:
    """The strip's mean tip deflection on our own shell, m: a +/-45 strip this short is no beam, its clamp holding it across."""
    nodes, elements, index = grid(n, m, lambda s, t: (LONG * s, WIDE * t, 0.0))
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (our_shell(layup),), np.array([1.0, 0.0, 0.0]))
    held = {(index(0, j), k): 0.0 for j in range(m + 1) for k in range(6)} | {(node, 5): 0.0 for node in range(shell.node_count)}
    end = [index(n, j) for j in range(m + 1)]
    forces = np.zeros((shell.node_count, 6))
    forces[end, 2] = edge_forces(m + 1, PULL)
    return float(solve_facet(shell, held, forces=forces).displacement[end, 2].mean())


# ------------------------------------------------------------------------------------------- the section, no solver

def test_a_cored_sections_stiffness_in_shear_is_nearly_its_cores_and_the_layers_side_by_side_add_up_to_it():
    layup = cored()
    stack = layers(layup)
    whole = sum(layer.thickness_m for layer in stack)
    H = core_transverse(layup, stack) * whole
    half = layup.fiber_thickness_m / 2
    thin = core_shear_stiffness(half, layup.core_thickness_m, half, layup.core.shear_modulus_Pa)
    assert H[0, 0] == pytest.approx(thin, rel=0.05) and H[1, 1] == pytest.approx(thin, rel=0.05), "thin faces: G d^2 / c"
    # what CalculiX adds: each layer's own moduli, turned from its fibre axes, over its thickness
    added = np.zeros((2, 2))
    for layer in stack:
        a = math.radians(layer.angle_deg)
        R = np.array([[math.cos(a), math.sin(a)], [-math.sin(a), math.cos(a)]])
        added += R.T @ np.diag(layer_transverse(H / whole, layer.angle_deg)) @ R * layer.thickness_m
    np.testing.assert_allclose(added, H, atol=1e-9 * H[0, 0])
    G13, G23 = out_of_plane(layup.material.lamina)
    own = (G13 + G23) / 2 * layup.fiber_thickness_m + layup.core.shear_modulus_Pa * layup.core_thickness_m
    assert own > 5 * H[0, 0], "the materials' own moduli side by side are many times too stiff"


def test_plies_alone_keep_their_material_and_a_cored_section_takes_one_of_its_own_for_each_angle():
    model = strip(cored())
    assert "*MATERIAL, NAME=PLY_1_0\n" in model.deck and "*MATERIAL, NAME=PLY_1_90\n" in model.deck and "*MATERIAL, NAME=CORE_1\n" in model.deck
    assert not any(line.split(", ")[2:3] == ["PLY"] for line in model.deck.splitlines()), "no layer of the cored section is the plain ply"
    solid = strip(cored().model_copy(update=dict(core_thickness_m=0.0, core=None)))
    assert solid.sections[0].transverse is None and "PLY_1" not in solid.deck and "CORE" not in solid.deck


def test_a_force_across_the_section_shears_its_core_by_the_force_over_the_faces_distance_wherever_it_points():
    layup = cored(half=(0.0, 45.0, -45.0))
    model = strip(layup)
    forces = np.zeros((len(model.section_of), 4, 2))
    d = layup.core_thickness_m + layup.fiber_thickness_m / 2
    forces[0], forces[1], forces[2] = (1000.0, 0.0), (0.0, -1000.0), (600.0, 800.0)
    tau = core_shear(model, forces)
    np.testing.assert_allclose(tau[:3], 1000.0 / d, rtol=0.03)
    assert (tau[3:] == 0).all()
    forces[3] = np.array([[-1.0, 0], [1.0, 0], [-1.0, 0], [1.0, 0]]) * 100.0  # linear across the element: read at its corners, sqrt(3) further
    assert core_shear(model, forces)[3] == pytest.approx(100.0 * math.sqrt(3) / d, rel=0.03)


# ------------------------------------------------------------------------------------------- solved

@needs_ccx
@pytest.mark.parametrize("half, shear_modulus_Pa", [((0, 90), 1e6), ((0, 90), 40e6), ((45, -45), 15e6)])
def test_a_cored_strip_bends_and_shears_as_a_sandwich_beam_and_its_core_is_read_at_beam_theorys_stress(half, shear_modulus_Pa, tmp_path):
    layup = cored(half, shear_modulus_Pa=shear_modulus_Pa)
    model = strip(layup)
    results = run_wing_model(model, tmp_path)
    tip = np.abs(model.mesh.nodes[:, 1] - LONG) < 1e-9
    deflection, stress = theory(layup)
    found = results.displacement["lift"][tip, 2].mean()
    assert found == pytest.approx(tip_on_our_shell(layup), rel=0.03)
    forces = shear_forces(model, results.stress["lift"], results)
    station = model.mesh.nodes[model.mesh.elements[:, :4], 1].mean(axis=1)
    middle = np.abs(station - LONG / 2) < SIDE  # two rows of elements across, the whole width: their force is the strip's
    assert np.abs(forces[middle, :, 0].mean()) == pytest.approx(PULL / WIDE, rel=0.02)
    if half == (0, 90):
        assert found == pytest.approx(deflection, rel=0.03)
        # even across the width; +/-45 faces crowd the force to one edge, where the core is sheared most
        assert np.median(core_shear(model, forces)[middle]) == pytest.approx(stress, rel=0.05)


@pytest.mark.parametrize("shear_modulus_Pa, thin_times", [(97e6, 1.5), (15e6, 8.0)])
def test_a_cored_panel_buckles_on_our_own_shell_at_the_engines_load_with_the_cores_shear(shear_modulus_Pa, thin_times):
    """Two solvers that share no code but the section's stiffness: the double sine series with the core's shear against our shell, whose
    shear stiffness is the plies' equilibrium's. The edges are held as the series': across the panel, and against turning along each."""
    layup = cored((0, 45, -45, 0), core_m=0.006, shear_modulus_Pa=shear_modulus_Pa)
    a, b, N = 0.36, 0.18, 1e5
    member = member_laminate(layup)
    n, m = 24, 12
    nodes, elements, index = grid(n, m, lambda s, t: (a * s, b * t, 0.0))
    shell = FacetShell(nodes, elements, np.zeros(len(elements), dtype=int), (our_shell(layup),), np.array([1.0, 0.0, 0.0]))
    held = {(index(i, j), 5): 0.0 for i in range(n + 1) for j in range(m + 1)}
    for i in range(n + 1):
        for j in (0, m):
            held[index(i, j), 2] = held[index(i, j), 4] = 0.0
    for j in range(m + 1):
        for i in (0, n):
            held[index(i, j), 2] = held[index(i, j), 3] = 0.0
        held[index(0, j), 0] = 0.0
    held[index(0, 0), 1] = 0.0
    forces = np.zeros((shell.node_count, 6))
    forces[[index(n, j) for j in range(m + 1)], 0] = -edge_forces(m + 1, N * b)
    found = buckling_modes(solve_facet(shell, held, forces=forces), list(held), count=1).factors[0]
    series = ritz_buckling(member.D, a, b, [-N, 0, 0], 12, member.core_shear).load_factor
    thin = ritz_buckling(member.D, a, b, [-N, 0, 0], 12).load_factor
    assert series == pytest.approx(found, rel=0.03)
    assert thin > thin_times * series, "left out, the core's softness would hide this much"
    assert series * N <= member.core_shear
