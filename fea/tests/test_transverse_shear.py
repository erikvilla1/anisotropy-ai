"""Each ply's shear stress through the thickness of a shell (ADR-0053 amendment 2), from the element's shear forces by the plies'
equilibrium under cylindrical bending: the parabola of a single material, zero on both free faces, the shear forces again when integrated,
continuous across the plies, turned to each ply's fibre axes, and on a simply supported cross-ply plate loaded by a sine the closed form
of the Navier solution's shear force."""

import gzip
import json
import math
import os
from pathlib import Path

import numpy as np
import pytest

from anisotropy_engine.lamina import Lamina
from anisotropy_engine.laminate import Ply, abd_matrices, ply_interfaces
from anisotropy_fea.abaqus_reader import read_deck
from anisotropy_fea.enabled import ALL_TESTS_VARIABLE
from anisotropy_fea.femodel import build_model
from anisotropy_fea.fields import field_data
from anisotropy_fea.intake import check_form, designation_for, read_values, spec_from_values
from anisotropy_fea.kernel import solve_deck
from anisotropy_fea.units import deck_units_of
from anisotropy_fea.mesh import shear_integrals, shear_of_gradients
from anisotropy_fea.recovery import TRANSVERSE_SHEAR, shear_through_thickness, transverse_shear_stresses
from anisotropy_fea.write_abaqus import write_abaqus

from test_varying_pressure import plate as sine_plate

STEEL = Lamina(E1=200e9, E2=200e9, G12=200e9 / 2.6, nu12=0.3)
CARBON = Lamina(E1=172.5e9, E2=6.9e9, G12=3.45e9, nu12=0.25)


def stack(material: Lamina, angles: list[float], thickness: float) -> list[Ply]:
    return [Ply(material=material, angle_deg=a, thickness_m=thickness) for a in angles]


def test_a_single_material_gives_the_parabola_with_its_peak_at_the_middle():
    """One material in four equal layers: tau = 3 Q / (2 h) (1 - 4 z^2 / h^2), 1.5 Q / h at the middle and 9/8 Q / h at the quarters."""
    h = 0.004
    T = shear_through_thickness(stack(STEEL, [0, 30, -60, 90], h / 4))
    assert T[0] == pytest.approx(np.zeros((2, 2))) and T[-1] == pytest.approx(np.zeros((2, 2)))
    assert T[2] == pytest.approx(np.eye(2) * 1.5 / h, rel=1e-9)
    assert T[1] == pytest.approx(np.eye(2) * 1.125 / h, rel=1e-9) and T[3] == pytest.approx(np.eye(2) * 1.125 / h, rel=1e-9)


@pytest.mark.parametrize("angles", [[0, 90, 90, 0], [0, 90], [45, -45, 0, 90, 30], [0, 0, 90, 90, 0]])
def test_the_stress_integrates_to_the_shear_forces_and_is_zero_on_both_faces(angles):
    """Every ply split in two, so Simpson's rule over each ply is exact for the quadratic it is: the integral through the thickness is Q,
    whatever the layup, unsymmetric ones included (A b + B d = 0 brings the top face back to zero, B b + D d = I gives Q)."""
    plies = [ply for a in angles for ply in stack(CARBON, [a, a], 0.000125)]
    T = shear_through_thickness(plies)
    z = ply_interfaces(plies)
    integral = sum((z[k + 2] - z[k]) / 6 * (T[k] + 4 * T[k + 1] + T[k + 2]) for k in range(0, len(plies), 2))
    assert integral == pytest.approx(np.eye(2), abs=1e-9)
    assert not T[0].any() and not T[-1].any()


def test_on_the_cross_ply_plate_the_shear_at_an_edge_is_the_navier_solutions_and_turns_with_each_ply(tmp_path):
    """The cross-ply Navier case stated as a plate (`test_varying_pressure`): at the element beside the midpoint of the edge at x = 0, the
    tau_xz halfway through the thickness is the profile times the closed-form shear force Q_x of the Navier solution with transverse shear, read at the
    element's centroid; the kernel's Q_x is the MITC4 element's, within 0.5 % on 32 elements a side. The 0 degree plies carry it as S13,
    the 90 degree plies as -S23, and the stress is the same on both sides of each interface."""
    spec = sine_plate()
    model = build_model(spec)
    path = tmp_path / "plate.inp"
    path.write_text(write_abaqus(model), encoding="utf-8")
    deck = read_deck(path, spec.units)
    solution = solve_deck(deck)
    mesh = solution.mesh
    shear = transverse_shear_stresses(solution)
    assert len(shear["xy"]) == mesh.element_count and shear["xy"][0].shape == (4, 2, 2) and shear["12"][0].shape == (4, 2, 2)
    centroids = mesh.xy[mesh.connectivity[:, :4]].mean(axis=1)
    a, n = 0.1, 32
    e = int(np.flatnonzero((centroids[:, 0] < a / n) & (np.abs(centroids[:, 1] - a / 2) < 0.6 * a / n))[0])
    section = mesh.sections[mesh.element_section[e]]
    assert [ply.angle_deg for ply in section.plies] == [0.0, 90.0, 90.0, 0.0]  # [90, 0]s from the length axis y: 0 along x
    # the Navier solution with transverse shear (H as the shell takes it, from the plies) under q0 sin sin pushing toward +z
    A, B, D = abd_matrices(section.plies)
    H, p, q, q0 = section.H, math.pi / a, math.pi / a, 0.01e6
    M = np.array([[H[0, 0] * p * p + H[1, 1] * q * q, H[0, 0] * p, H[1, 1] * q],
                  [H[0, 0] * p, D[0, 0] * p * p + D[2, 2] * q * q + H[0, 0], (D[0, 1] + D[2, 2]) * p * q],
                  [H[1, 1] * q, (D[0, 1] + D[2, 2]) * p * q, D[2, 2] * p * p + D[1, 1] * q * q + H[1, 1]]])
    W, X, _ = np.linalg.solve(M, [q0, 0.0, 0.0])
    Qx = H[0, 0] * (X + W * p) * math.cos(p * centroids[e, 0]) * math.sin(q * centroids[e, 1])
    assert solution.shear_force[e, 0] == pytest.approx(Qx, rel=5e-3)
    # the plies' equilibrium with the Navier solution's moment gradients at the centroid (ADR-0053 amendment 10): the twisting moment
    # carries part of Q_x, so the shear at z = 0 differs from the cylindrical bending estimate, here by about 1 %
    x, y = centroids[e]
    _, X, Y = np.linalg.solve(M, [q0, 0.0, 0.0])  # the rotations X cos sin and Y sin cos; the curvatures are their gradients
    cx, sx, cy, sy = math.cos(p * x), math.sin(p * x), math.cos(q * y), math.sin(q * y)
    curvature_x = np.array([-p * p * X * cx * sy, -p * q * Y * cx * sy, -(q * X + p * Y) * p * sx * cy])  # d/dx of [k_x, k_y, k_xy]
    curvature_y = np.array([-p * q * X * sx * cy, -q * q * Y * sx * cy, -(q * X + p * Y) * q * cx * sy])
    G = np.stack([D @ curvature_x, D @ curvature_y], axis=-1)[None]
    assert G[0, 0, 0] + G[0, 2, 1] == pytest.approx(Qx, rel=1e-9)  # moment equilibrium: dM_x/dx + dM_xy/dy = Q_x
    expected = shear_of_gradients(shear_integrals(section.plies)[0], G)[0, 2, 0]  # the interface between plies 2 and 3, z = 0
    cylindrical = shear_through_thickness(section.plies)[2, 0, 0] * Qx
    assert abs(expected / cylindrical - 1) > 5e-3  # the test tells the two apart
    tau = shear["xy"][e]
    assert tau[1, 1, 0] == pytest.approx(expected, rel=5e-3) and tau[2, 0, 0] == tau[1, 1, 0]  # continuous across the interface
    assert tau[0, 0] == pytest.approx([0, 0]) and tau[3, 1] == pytest.approx([0, 0])  # free faces
    local = shear["12"][e]
    assert local[0, 1, 0] == pytest.approx(tau[0, 1, 0]) and local[1, 1, 1] == pytest.approx(-tau[1, 1, 0])  # 0: S13 = tau_xz; 90: S23 = -tau_xz
    # in the viewer's fields: the material axes per ply and face, their ranges, the laminate axes beside them
    fields = field_data(deck, solution, spec.units)
    ply = fields["element"]["ply"]
    assert np.array(ply["transverse_shear_12"]).shape == (mesh.element_count, 4, 2, 2)
    assert ply["transverse_shear_xy"][e][1][1][0] == pytest.approx(tau[1, 1, 0] * 1e-6, rel=1e-6)  # MPa
    for name in TRANSVERSE_SHEAR:
        assert len(fields["ranges"][name]["element"]) == 4 and len(fields["ranges"][name]["nodal"][0]) == 2
    # and in the laminate axes, by their Ansys names, with the ends of their element values (ADR-0066 amendment 3): no display averages
    xz = np.array(ply["transverse_shear_xy"])[..., 0]
    assert fields["ranges"]["SXZ"]["element"][1][1] == pytest.approx([xz[:, 1, 1].min(), xz[:, 1, 1].max()])
    assert set(fields["ranges"]["SYZ"]) == {"element"} and len(fields["ranges"]["SYZ"]["element"]) == 4
    sx = np.array(ply["stress_xy"])[..., 0]
    assert fields["ranges"]["SX"]["element"][3][1] == pytest.approx([sx[:, 3, 1].min(), sx[:, 3, 1].max()])
    assert all(set(fields["ranges"][name]) == {"element"} for name in ("SX", "SY", "SXY"))


def test_a_membrane_state_has_no_shear_through_the_thickness():
    assert transverse_shear_stresses(object()) is None  # only a shell solution carries shear forces


FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
SHEAR_PAGE = FIXTURES / "studio-plate-shear" / "fields.json.gz"


def test_the_plate_page_the_question_banks_ask_shear_on_is_the_products_own_result(tmp_path, monkeypatch):
    """tests/fixtures/studio-plate-shear/fields.json.gz is the shell result the question banks ask a ply's shear through the thickness of
    (page "plate-shear", tests/assistant-questions/harness.ts, ADR-0066 amendment 4): the clamped 200 by 200 mm IM7/8552 [45/0/-45/90]s
    plate of tests/fixtures/studio-followed/ under its 0.03 MPa, as the page sends it, solved linear by our kernel, kept small. Its 0 degree
    plies run along the length axis y, so their tau_13 is tau_yz and their tau_23 is -tau_xz: the trap a reader of tau_xz must not fall in.
    Rewrite it with  ANISOTROPY_WRITE_FIXTURES=1 uv run pytest tests/test_transverse_shear.py -k page_the_question  after a change to the
    plate's mesh or to what the fields hold."""
    monkeypatch.setenv(ALL_TESTS_VARIABLE, "on")  # a plate is offered on a founder's sign-in only
    rows = json.loads((FIXTURES / "studio-followed" / "page-values.json").read_text(encoding="utf-8"))
    (tmp_path / "values.json").write_text(json.dumps({**rows, "nonlinear_geometry": False}), encoding="utf-8")
    checked = check_form(read_values(tmp_path / "values.json"))
    spec = spec_from_values(checked, designation_for(checked, tmp_path / "none"), "values.json")
    (tmp_path / "deck.inp").write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    deck = read_deck(tmp_path / "deck.inp", deck_units_of(spec.units))
    fields = field_data(deck, solve_deck(deck), spec.units)
    if os.environ.get("ANISOTROPY_WRITE_FIXTURES") == "1":
        SHEAR_PAGE.parent.mkdir(parents=True, exist_ok=True)
        SHEAR_PAGE.write_bytes(gzip.compress(json.dumps(fields, separators=(",", ":")).encode("utf-8"), mtime=0))
    pinned = json.loads(gzip.decompress(SHEAR_PAGE.read_bytes()))
    assert pinned["mesh"]["element_count"] == fields["mesh"]["element_count"] == 64
    assert pinned["mesh"]["angles"] == [45.0, 0.0, -45.0, 90.0, 90.0, -45.0, 0.0, 45.0]
    ply = pinned["element"]["ply"]
    xy, local = np.array(ply["transverse_shear_xy"]), np.array(ply["transverse_shear_12"])
    for k in (1, 6):  # the 0 degree plies, fibres along y: tau_13 = tau_yz, tau_23 = -tau_xz
        assert local[:, k, :, 0] == pytest.approx(xy[:, k, :, 1], abs=1e-9) and local[:, k, :, 1] == pytest.approx(-xy[:, k, :, 0], abs=1e-9)
    for k in (3, 4):  # the 90 degree plies, fibres along x: tau_13 = tau_xz, tau_23 = tau_yz
        assert local[:, k] == pytest.approx(xy[:, k], abs=1e-9)
    for k, angle in enumerate(pinned["mesh"]["angles"]):  # every ply, the +-45s a mix of both: turned by its angle from x, in (-90, 90]
        from_x = (angle % 180.0) - 90.0  # the page counts from y: 0 is 90 from x, 45 is -45, -45 is 45, 90 is 0; nine figures kept
        theta = math.radians(90.0 if from_x == -90.0 else from_x)
        c, s = math.cos(theta), math.sin(theta)
        assert local[:, k, :, 0] == pytest.approx(c * xy[:, k, :, 0] + s * xy[:, k, :, 1], abs=5e-8)
        assert local[:, k, :, 1] == pytest.approx(-s * xy[:, k, :, 0] + c * xy[:, k, :, 1], abs=5e-8)
    today, then = (np.abs(np.array(f["element"]["ply"]["transverse_shear_xy"])).max() for f in (fields, pinned))
    assert today == pytest.approx(then, rel=1e-6)


@pytest.mark.parametrize("angles", [[0, 90, 90, 0], [0, 90], [45, -45, 0, 90, 30]])
def test_the_shear_from_any_moment_gradients_integrates_to_them_and_is_cylindrical_bending_for_the_cylindrical_ones(angles):
    """ADR-0053 amendment 10. With the moments' gradients G = [dM/dx, dM/dy] the plies' equilibrium gives the shear at each interface and
    each ply's middle; Simpson's rule over each ply is exact for the quadratic it is, so the integral through the thickness is
    [dM_x/dx + dM_xy/dy, dM_xy/dx + dM_y/dy] whatever G is. With G = [[Q_x, 0], [0, Q_y], [0, 0]] it is `shear_through_thickness` and
    `shear_at_ply_middles`."""
    from anisotropy_fea.mesh import shear_at_ply_middles

    plies = stack(CARBON, angles, 0.000125)
    faces, middles = shear_integrals(plies)
    G = np.array([[[3.0, -1.0], [0.5, 2.0], [-0.7, 1.3]]]) * 1e3  # made-up gradients, N/m
    at_faces, at_middles = shear_of_gradients(faces, G)[0], shear_of_gradients(middles, G)[0]
    z = ply_interfaces(plies)
    integral = sum((z[k + 1] - z[k]) / 6 * (at_faces[k] + 4 * at_middles[k] + at_faces[k + 1]) for k in range(len(plies)))
    assert integral == pytest.approx([G[0, 0, 0] + G[0, 2, 1], G[0, 2, 0] + G[0, 1, 1]], rel=1e-9)
    assert not at_faces[0].any() and not at_faces[-1].any()  # both free faces
    Q = np.array([2.0e3, -1.5e3])
    cylindrical = np.array([[[Q[0], 0.0], [0.0, Q[1]], [0.0, 0.0]]])
    assert shear_of_gradients(faces, cylindrical)[0] == pytest.approx(shear_through_thickness(plies) @ Q, rel=1e-9, abs=1e-9)
    assert shear_of_gradients(middles, cylindrical)[0] == pytest.approx(shear_at_ply_middles(plies) @ Q, rel=1e-9, abs=1e-9)


def test_the_moments_gradients_of_a_plane_moment_field_are_its_slopes_at_every_element(tmp_path):
    """`moment_gradients` fits a plane through the moments of an element and its node-sharing neighbours: moments made linear in x and y
    over the Navier plate's mesh come back with their slopes at every element, edges and corners included."""
    import dataclasses

    from anisotropy_fea.recovery import moment_gradients

    spec = sine_plate()
    path = tmp_path / "plate.inp"
    path.write_text(write_abaqus(build_model(spec)), encoding="utf-8")
    solution = solve_deck(read_deck(path, spec.units))
    centroids = solution.mesh.xy[solution.mesh.connectivity[:, :4]].mean(axis=1)
    slopes = np.array([[2.0, -3.0], [0.5, 4.0], [-1.0, 1.5]])  # N/m: rows M_x, M_y, M_xy; columns d/dx, d/dy
    planar = dataclasses.replace(solution, moment=7.0 + centroids @ slopes.T)
    G = moment_gradients(planar)
    assert G.shape == (solution.mesh.element_count, 3, 2) and G == pytest.approx(np.broadcast_to(slopes, G.shape), rel=1e-6)
