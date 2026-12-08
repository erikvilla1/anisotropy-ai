"""An acceleration of a part's own mass, gravity among them (ADR-0193 amendment 1, slice F4b of the FEA agent): each wall's mass per
area times the acceleration, put on as the consistent forces of a load per area. On a flat wall square to it, the same nodal forces as a
pressure of that size, so the two solve alike on both shells; in all, the part's mass times the acceleration, which the supports
balance; the check refuses a wall whose plies' densities are not known, and the reading sums the load before a solve."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_reading import read_part_model
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_solve import applied_forces, consistent_pressure, read_setup

MATERIAL, PLY_MM, DENSITY = "im7-8552", 0.18288, 1580.0  # the library's IM7/8552, kg/m^3
CROSS_PLY = [0, 90, 0, 90, 90, 0, 90, 0]
LENGTH, WIDTH, G = 200.0, 20.0, 9.81
AREAL_MASS = DENSITY * PLY_MM * 1e-3 * len(CROSS_PLY)  # kg/m^2
SHELLS = [pytest.param("calculix", marks=pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found")), "ours"]


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("loads")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def root(mapped: dict) -> dict:
    return next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0]) < 1e-6)


def setup(mapped: dict, loads: list[dict], material: str = MATERIAL, materials: list[dict] | None = None) -> dict:
    made = {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": material, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": root(mapped)["id"]}], "holds": "clamped"}], "loads": loads}
    if materials:
        made["materials"] = materials
    return made


GRAVITY = [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0.0, 0.0, -G]}]


def test_gravity_on_a_flat_wall_is_the_same_nodal_forces_as_a_pressure_of_its_weight_per_area_and_adds_up_to_its_weight(strip):
    path, mapped = strip
    stated = read_setup(mapped, setup(mapped, GRAVITY))
    model = part_solve.build_model(path, mapped, stated, 5.0)
    applied = applied_forces(model, stated)
    weight = AREAL_MASS * LENGTH * WIDTH * 1e-6 * G
    assert applied.by_load["L1"] == pytest.approx([0.0, 0.0, -weight], abs=1e-9 * weight)
    normal_z = np.sign(np.cross(*(model.mesh.nodes[model.mesh.elements[0, [1, 3]]] - model.mesh.nodes[model.mesh.elements[0, 0]]))[2])
    pressure = np.full(model.mesh.elements.shape[0], -normal_z * AREAL_MASS * G)  # along the normal, toward -z
    assert np.allclose(applied.nodal, consistent_pressure(model.mesh, pressure), rtol=0, atol=1e-12 * weight)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_cantilever_under_its_own_weight_bends_as_under_a_pressure_of_that_weight_and_its_root_carries_the_weight(strip, shell):
    path, mapped = strip
    weighed = part_solve.solve(path, mapped, setup(mapped, GRAVITY), element_size_mm=5.0, shell=shell)
    side = "side_a" if _normal_up(weighed.model) else "side_b"
    pressed = part_solve.solve(path, mapped, setup(mapped, [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": AREAL_MASS * G * 1e-3,
                                                              "pushes_on": side}]), element_size_mm=5.0, shell=shell)
    assert np.allclose(weighed.displacements, pressed.displacements, rtol=1e-6, atol=1e-9 * np.abs(pressed.displacements).max())
    weight = AREAL_MASS * LENGTH * WIDTH * 1e-6 * G
    assert weighed.answer["supports"][0]["force_N"][2] == pytest.approx(weight, rel=1e-5)
    assert all(check["passed"] for check in weighed.answer["checks"] if check["name"] == "equilibrium")
    assert weighed.answer["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -weight], rel=1e-5, abs=1e-6 * weight)


def _normal_up(model) -> bool:
    """Whether the strip's side A faces +z: a pressure on side A then pushes down, as gravity does."""
    element = model.mesh.nodes[model.mesh.elements[0]]
    return bool(np.cross(element[1] - element[0], element[3] - element[0])[2] > 0)


def test_an_acceleration_needs_every_plys_density_and_the_check_says_whose_is_missing(strip):
    _, mapped = strip
    own = [{"id": "M1", "name": "Stated ply", "E1_MPa": 160000, "E2_MPa": 9000, "G12_MPa": 5000, "nu12": 0.3}]
    checked = check_part_setup(mapped, setup(mapped, GRAVITY, material="M1", materials=own))
    words = " ".join(p["says"] if isinstance(p, dict) else str(p) for p in checked["problems"])
    assert "L1 needs W1's mass" in words and "density" in words, checked["problems"]
    assert not check_part_setup(mapped, setup(mapped, GRAVITY))["problems"]


def test_the_reading_sums_an_acceleration_as_each_walls_mass_times_it_before_a_solve(strip):
    _, mapped = strip
    sideways = [{"id": "L1", "is": "acceleration", "on": ["W1"], "acceleration_m_s2": [3 * G, 0.0, -G]}]
    loads = read_part_model(mapped, setup(mapped, sideways))["supports_and_loads"]
    mass = AREAL_MASS * LENGTH * WIDTH * 1e-6
    assert loads["loads"][0]["force_N"] == pytest.approx([3 * G * mass, 0.0, -G * mass], rel=5e-3)  # the reading rounds to three digits
    assert loads["total_force_N"] == pytest.approx([3 * G * mass, 0.0, -G * mass], rel=5e-3)  # the reading rounds to three digits and not loads["not_summed"]
