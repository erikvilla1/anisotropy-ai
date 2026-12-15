"""A crash case in g on a part's own mass with a mass fastened on (ADR-0171 amendment 22): the setup the part planner writes, an
acceleration of the walls and a point force of the mass times it at the mass's place, solves to reactions that carry the whole weight
at that many g. On a made-up strip 200 by 40 mm clamped at one end, never on a practice problem."""

from __future__ import annotations

import pytest
from test_plate_step import Drawn

from anisotropy_engine.library import library_material
from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup

LENGTH, WIDTH, PLY_MM, G = 200.0, 40.0, 0.18288, 9.80665
LAYUP = [0, 90, 90, 0, 0, 90, 90, 0]
SHOCK, GAUGE_KG = 12.0, 0.25


@pytest.fixture(scope="module")
def strip(tmp_path_factory):
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("crash")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def test_a_strip_shaken_at_12_g_with_a_gauge_at_its_free_end_carries_its_own_and_the_gauges_weight_at_its_clamp(strip):
    path, mapped = strip
    root = next(e["id"] for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0]) < 1e-6)
    a = SHOCK * G
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": t, "thickness_mm": PLY_MM} for t in LAYUP]}],
             "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": root}], "holds": "clamped"}],
             "loads": [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0, 0, -a]},
                       {"id": "L2", "is": "point force", "wall": "W1", "at_mm": [LENGTH, WIDTH / 2, 0], "force_N": [0, 0, -GAUGE_KG * a]}]}
    assert check_part_setup(mapped, setup)["state"] == "ready"
    solved = part_solve.solve(path, mapped, setup, element_size_mm=10.0)
    plate_kg = LENGTH * WIDTH * len(LAYUP) * PLY_MM * 1e-9 * library_material("im7-8552").density_kg_per_m3
    (held,) = solved.answer["supports"]
    assert held["force_N"][2] == pytest.approx((plate_kg + GAUGE_KG) * a, rel=1e-3), "the clamp carries the strip's and the gauge's weight"
    # about the clamped edge: the strip's weight at its middle and the gauge's at the free end
    arm = abs(held["moment_N_mm"][1])
    assert arm == pytest.approx(plate_kg * a * LENGTH / 2 + GAUGE_KG * a * LENGTH, rel=1e-3)
