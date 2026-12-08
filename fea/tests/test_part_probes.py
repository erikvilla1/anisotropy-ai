"""A probe reads the laminate through its thickness (ADR-0198, slice F8a of the FEA agent): every ply's stress on both its faces, its
strength ratio, the lowest, and the force and moment resultants, taken from the four in-plane points of the element that holds it. A strip
bent by a moment on its tip carries M / b everywhere, and a strip pulled by its end its reaction over its width, so the probe's resultants
and every ply's stress are laminate theory's under them, on both shells; the field through the points is met exactly where it is bilinear."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from test_part_loads import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, SHELLS, WIDTH, engine_laminate, moved, setup, tip
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_solve import Placed, Points, probe_reading

MIDDLE = [LENGTH / 2 + 2.5, WIDTH / 2 + 2.5, 0.0]  # inside an element, off its integration points: the reading is taken there


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("probes")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def probed(made: dict, at_mm=MIDDLE) -> dict:
    made["probes"] = [{"id": "P1", "wall": "W1", "at_mm": list(at_mm)}]
    return made


def laminate_theory(N_per_m=(0.0, 0.0, 0.0), M=(0.0, 0.0, 0.0)) -> np.ndarray:
    """Every ply's [sigma1, sigma2, tau12] in Pa on its face toward side A and then toward side B, side A's ply first, under the
    resultants given (N/m and N m/m), by the engine's laminate theory: the engine lists the plies side B first and its z points out of
    side A, so its last ply's top face is the first ply's face toward side A."""
    from anisotropy_engine.response import Loads, midplane_response, ply_surface_arrays

    plies = engine_laminate()
    eps0, kappa = midplane_response(plies, Loads(Nx=N_per_m[0], Ny=N_per_m[1], Nxy=N_per_m[2], Mx=M[0], My=M[1], Mxy=M[2]))
    stress_12 = ply_surface_arrays(plies, eps0[None], kappa[None])[3][0]  # (plies, 2 faces bottom then top, 3)
    return stress_12[::-1, ::-1]  # side A's ply first, its face toward side A first


def stresses(reading: dict) -> np.ndarray:
    return np.array([[face["stress_MPa"] for face in ply["faces"]] for ply in reading["plies"]]) * 1e6


@pytest.mark.parametrize("shell", SHELLS)
def test_a_probe_on_a_strip_bent_by_a_moment_reads_m_over_b_and_every_plys_stress_as_laminate_theory_does(strip, shell):
    path, mapped = strip
    moment_n_mm = 2000.0
    bent = [{"id": "L1", "is": "edge moment", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "moment_N_mm": [0.0, moment_n_mm, 0.0]}]
    solved = part_solve.solve(path, mapped, probed(setup(mapped, bent)), element_size_mm=5.0, shell=shell)
    reading = solved.answer["probes"][0]
    M = reading["resultants"]["M_N_mm_per_mm"]
    assert abs(M[0]) == pytest.approx(moment_n_mm / WIDTH, rel=0.01)
    assert abs(M[1]) <= 0.05 * abs(M[0]) and abs(M[2]) <= 0.01 * abs(M[0])
    assert np.abs(reading["resultants"]["N_N_per_mm"]).max() <= 0.01 * abs(M[0]) / (PLY_MM * len(CROSS_PLY))
    # The sign is the bending's: a tip that rises along the normal out of side A stretches side B, kappa_x = -w'' < 0, so Mx < 0.
    nodes = solved.model.mesh.nodes
    end = int(np.argmin(np.linalg.norm(nodes - np.array([LENGTH, WIDTH / 2, 0.0]) * 1e-3, axis=1)))
    rises = float(solved.displacements[end] @ solved.model.normals[0]) > 0
    assert (M[0] < 0) == rises
    expected = laminate_theory(M=(M[0], 0.0, 0.0))
    largest = np.abs(expected[..., 0]).max()
    assert np.abs(stresses(reading) - expected).max() <= 0.02 * largest
    assert [ply["angle_degrees"] for ply in reading["plies"]] == CROSS_PLY
    assert reading["plies"][0]["faces"][0]["height_mm"] == pytest.approx(PLY_MM * len(CROSS_PLY) / 2, rel=1e-3)
    ratios = [(face["strength_ratio"], ply["ply"], face["face"]) for ply in reading["plies"] for face in ply["faces"]]
    low = min(ratios)
    assert reading["lowest_strength_ratio"] == low[0] and reading["lowest_at"] == {"ply": low[1], "face": low[2]}
    from anisotropy_engine.failure import scaled_strength_ratios
    from anisotropy_engine.library import library_material

    theory = scaled_strength_ratios("max_stress", library_material(MATERIAL).lamina, expected.reshape(-1, 3), None)[0]
    assert low[0] == pytest.approx(theory.min(), rel=0.03)
    assert low[1] == int(np.argmin(theory)) // 2 + 1  # a 90 degree ply next to the outside, stretched across its fibres


@pytest.mark.parametrize("shell", SHELLS)
def test_a_probe_on_a_strip_pulled_by_its_end_reads_the_pull_over_the_width_and_the_plies_stress_under_it(strip, shell):
    path, mapped = strip
    stated = moved(mapped, [0.1, 0.0, 0.0], ["x"])
    stated["supports"][0]["holds"] = "pinned"
    solved = part_solve.solve(path, mapped, probed(stated), element_size_mm=5.0, shell=shell)
    reading = solved.answer["probes"][0]
    pull = next(s for s in solved.answer["supports"] if s["id"] == "S2")["force_N"][0]
    N = reading["resultants"]["N_N_per_mm"]
    assert N[0] == pytest.approx(pull / WIDTH, rel=0.01)
    assert abs(N[1]) <= 0.02 * N[0] and abs(N[2]) <= 0.01 * N[0]
    expected = laminate_theory(N_per_m=(N[0] * 1e3, 0.0, 0.0))
    assert np.abs(stresses(reading) - expected).max() <= 0.02 * np.abs(expected[..., 0]).max()


def test_the_reading_is_the_bilinear_field_through_the_four_points_met_exactly_at_a_point_and_its_ratio_is_the_criterions():
    from anisotropy_engine.failure import scaled_strength_ratios
    from anisotropy_engine.library import library_material

    lamina = library_material(MATERIAL).lamina
    region = part_solve.Region("R1", ("W1",), tuple(part_solve.Ply(MATERIAL, lamina, a, PLY_MM * 1e-3) for a in (0.0, 90.0)),
                               np.array([1.0, 0.0, 0.0]))
    model = SimpleNamespace(region_of=np.array([0]))
    stated = SimpleNamespace(regions=(region,), criterion="max_stress")
    g = 1 / np.sqrt(3.0)
    corners = [(-g, -g), (g, -g), (-g, g), (g, g)]

    def field(xi, eta, ply, face):  # a bilinear stress, Pa, different on every face
        return np.array([1e8 + 3e7 * xi - 2e7 * eta + 5e6 * xi * eta, -4e6 + 1e6 * eta, 2e6 * xi]) * (1 + ply + 0.5 * face)

    rows = [(p, ply, face) for p in range(4) for ply in range(2) for face in range(2)]
    heights = {(0, 0): 0.0, (0, 1): PLY_MM * 1e-3, (1, 0): -PLY_MM * 1e-3, (1, 1): 0.0}  # side A's ply on top
    points = Points(element=np.zeros(len(rows), dtype=int), ply=np.array([r[1] for r in rows]),
                    place=np.zeros((len(rows), 3)), height=np.array([heights[(r[1], r[2])] for r in rows]),
                    stress_12=np.array([field(*corners[r[0]], r[1], r[2]) for r in rows]), ratio=np.zeros(len(rows)),
                    point=np.array([r[0] for r in rows]))
    for xi, eta in ((0.3, -0.7), (1.0, 1.0), corners[2]):
        reading = probe_reading(model, stated, points, Placed(0, xi, eta, np.zeros(3), 0.0))
        for ply in range(2):
            for face, side in ((1, "toward side A"), (0, "toward side B")):
                got = next(f for f in reading["plies"][ply]["faces"] if f["face"] == side)
                expected = field(xi, eta, ply, face)
                assert np.array(got["stress_MPa"]) * 1e6 == pytest.approx(expected, rel=1e-5)
                ratio = scaled_strength_ratios("max_stress", lamina, expected[None], None)[0][0]
                assert got["strength_ratio"] == pytest.approx(ratio, rel=1e-5)


def test_probes_across_the_skin_panels_middle_read_its_pull_round_the_holes_and_together_carry_all_of_it(tmp_path):
    """The library's skin panel (200 by 80 mm, holes of 10 and 16 mm on its middle line, pulled 2 kN along x): probes across x = 100
    read less than the mean 25 N/mm behind the holes and more beside them, and their Nx summed across the width is the pull, within 1 %."""
    import json

    from part_library import LIBRARY
    from test_part_map import written

    from anisotropy_fea.calculix import find_ccx

    if gmsh_available() is None or find_ccx() is None:
        pytest.skip("Gmsh and CalculiX are needed")
    path = written(Drawn(tmp_path), next(p for p in LIBRARY if p.name == "skin-panel-surface"))
    page = json.loads((Path(__file__).resolve().parents[2] / "tests/fixtures/part-page/skin-panel-surface.json").read_text(encoding="utf-8"))
    across = np.linspace(0.0, 80.0, 41)
    stated = {**page["setup"], "probes": [{"id": f"P{k + 1}", "wall": "W1", "at_mm": [100.0, float(y), 0.0]} for k, y in enumerate(across)]}
    solved = part_solve.solve(path, page["read"]["map"], stated, element_size_mm=2.8)
    Nx = np.array([probe["resultants"]["N_N_per_mm"][0] for probe in solved.answer["probes"]])
    assert np.trapezoid(Nx, across) == pytest.approx(2000.0, rel=0.01)
    assert Nx[20] < 0.8 * 25.0 < 25.0 < Nx[0]  # behind the holes on their line, and at the free edges
