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


# ---------------------------------------------------------------------------------------------- a support that moves its edges (am. 2)

def tip(mapped: dict) -> dict:
    return next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0] - LENGTH) < 1e-6)


def moved(mapped: dict, moves_mm: list[float], freedoms: list[str]) -> dict:
    made = setup(mapped, [])
    made["supports"].append({"id": "S2", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "holds": "held", "freedoms": freedoms,
                             "moves_mm": moves_mm})
    return made


def engine_laminate():
    from anisotropy_engine.library import library_material
    from anisotropy_fea.part_setup import engine_plies

    return engine_plies([(library_material(MATERIAL).lamina, angle, PLY_MM) for angle in CROSS_PLY])


@pytest.mark.parametrize("shell", SHELLS)
def test_a_cantilever_whose_tip_is_pushed_down_takes_a_cantilevers_shape_and_its_tip_force_with_no_load_stated(strip, shell):
    from anisotropy_engine.response import abd_compliance

    path, mapped = strip
    delta_mm = -2.0
    solved = part_solve.solve(path, mapped, moved(mapped, [0.0, 0.0, delta_mm], ["z"]), element_size_mm=5.0, shell=shell)
    nodes = solved.model.mesh.nodes
    middle = int(np.argmin(np.linalg.norm(nodes - np.array([LENGTH / 2, WIDTH / 2, 0.0]) * 1e-3, axis=1)))
    end = int(np.argmin(np.linalg.norm(nodes - np.array([LENGTH, WIDTH / 2, 0.0]) * 1e-3, axis=1)))
    assert solved.displacements[end][2] == pytest.approx(delta_mm * 1e-3, rel=1e-9)
    assert solved.displacements[middle][2] / (delta_mm * 1e-3) == pytest.approx(5 / 16, abs=0.01 * 5 / 16)  # x^2 (3L - x) / 2L^3 at L/2
    _, _, d = abd_compliance(engine_laminate())
    force = 3 * abs(delta_mm) * 1e-3 * WIDTH * 1e-3 / (d[0, 0] * (LENGTH * 1e-3) ** 3)  # 3 EI delta / L^3, EI = b / d11
    reactions = {s["id"]: s for s in solved.answer["supports"]}
    assert abs(reactions["S2"]["force_N"][2]) == pytest.approx(force, rel=0.02)
    assert reactions["S2"]["force_N"][2] == pytest.approx(-reactions["S1"]["force_N"][2], rel=1e-5)  # nothing else loads it
    assert reactions["S2"]["moves_mm"] == [0.0, 0.0, delta_mm] and solved.answer["loads"] == []


@pytest.mark.parametrize("shell", SHELLS)
def test_a_strip_pulled_by_moving_its_end_along_its_length_carries_its_stiffness_times_the_stretch(strip, shell):
    from anisotropy_engine.engineering import engineering_constants

    path, mapped = strip
    stretch_mm = 0.1
    stated = moved(mapped, [stretch_mm, 0.0, 0.0], ["x"])
    stated["supports"][0]["holds"] = "pinned"
    solved = part_solve.solve(path, mapped, stated, element_size_mm=5.0, shell=shell)
    thickness = PLY_MM * len(CROSS_PLY) * 1e-3
    force = engineering_constants(engine_laminate()).Ex * thickness * WIDTH * 1e-3 * stretch_mm / LENGTH
    reactions = {s["id"]: s for s in solved.answer["supports"]}
    assert abs(reactions["S2"]["force_N"][0]) == pytest.approx(force, rel=0.02)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_moved_end_moves_the_corner_it_shares_with_a_symmetry_edge_listed_before_it(strip, shell):
    """A quarter model: the long edge at y = 0 a symmetry plane, listed first, and the end at x = LENGTH held along x and moved.
    The corner the two share is held across by the plane and moved along by the end, so the strip, free to narrow, stretches evenly:
    every node moves as its place along the strip, and the end carries the laminate's stiffness times the stretch. Counted with the
    plane alone, the corner would stay where it was while its neighbours moved (ADR-0193 amendment 6)."""
    from anisotropy_engine.engineering import engineering_constants

    path, mapped = strip
    stretch_mm = 0.1
    lower = next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][1]) < 1e-6)
    root = next(e for e in mapped["walls"][0]["edges"] if abs(e["centre_mm"][0]) < 1e-6)
    stated = setup(mapped, [])
    stated["supports"] = [
        {"id": "S1", "on": [{"wall": "W1", "edge": lower["id"]}], "holds": "symmetry", "normal": "y"},
        {"id": "S2", "on": [{"wall": "W1", "edge": root["id"]}], "holds": "held", "freedoms": ["x", "z", "ry"]},
        {"id": "S3", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "holds": "held", "freedoms": ["x"],
         "moves_mm": [stretch_mm, 0.0, 0.0]}]
    solved = part_solve.solve(path, mapped, stated, element_size_mm=5.0, shell=shell)
    nodes = solved.model.mesh.nodes
    assert solved.displacements[:, 0] == pytest.approx(nodes[:, 0] / (LENGTH * 1e-3) * stretch_mm * 1e-3, abs=1e-4 * stretch_mm * 1e-3)
    thickness = PLY_MM * len(CROSS_PLY) * 1e-3
    force = engineering_constants(engine_laminate()).Ex * thickness * WIDTH * 1e-3 * stretch_mm / LENGTH
    reactions = {s["id"]: s for s in solved.answer["supports"]}
    assert reactions["S3"]["force_N"][0] == pytest.approx(force, rel=1e-3)
    # the held end takes it all back; its corner on the plane is counted with the plane, listed first, as a shared node is
    assert reactions["S1"]["force_N"][0] + reactions["S2"]["force_N"][0] == pytest.approx(-force, rel=1e-3)
    assert abs(reactions["S1"]["force_N"][0]) < force / 20
    owned, _ = part_solve.held_nodes(solved.model, read_setup(mapped, stated))
    corner = int(np.argmin(np.linalg.norm(nodes - np.array([LENGTH, 0.0, 0.0]) * 1e-3, axis=1)))
    assert corner in owned["S3"].tolist() and corner not in owned["S1"].tolist()
    # a node the moved end shares with a support that holds the same translation stays with the first that lists it, as before
    clamped = setup(mapped, [])
    clamped["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": lower["id"]}], "holds": "pinned"},
                           {"id": "S3", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "holds": "held", "freedoms": ["x"],
                            "moves_mm": [stretch_mm, 0.0, 0.0]}]
    owned, _ = part_solve.held_nodes(solved.model, read_setup(mapped, clamped))
    assert corner in owned["S1"].tolist() and corner not in owned["S3"].tolist()


def test_the_deck_the_files_and_the_reading_carry_a_support_that_moves_and_the_check_refuses_a_move_it_does_not_hold(strip):
    from anisotropy_fea.part_files import abaqus_file, ansys_file
    from anisotropy_fea.part_setup import PartSetupRefused

    path, mapped = strip
    made = moved(mapped, [0.0, 0.0, -2.0], ["z"])
    stated = read_setup(mapped, made)
    model = part_solve.build_model(path, mapped, stated, 10.0)
    applied = applied_forces(model, stated)
    assert "SUPPORT2, 3, 3, -2" in part_solve.write_deck(model, stated, applied).splitlines()
    assert "SUPPORT2, 3, 3, -2." in abaqus_file(model, stated, applied).splitlines()
    assert "D,N_SUPPORT2,UZ,-2." in ansys_file(model, stated, applied).splitlines()
    assert not check_part_setup(mapped, made)["problems"]  # a moving support is a load enough
    reading = read_part_model(mapped, made)
    assert "S2 held in z only and moved by (0, 0, -2) mm on" in reading["says"]
    wrong = moved(mapped, [1.0, 0.0, -2.0], ["z"])
    with pytest.raises(PartSetupRefused, match="moves its edges along x, which it does not hold"):
        check_part_setup(mapped, wrong)


# ------------------------------------------------------------------------------------------------------------- an edge moment (am. 3)

@pytest.mark.parametrize("shell", SHELLS)
def test_a_cantilever_bent_by_a_moment_on_its_tip_edge_bends_into_a_circle_and_its_root_takes_the_moment_back(strip, shell):
    from anisotropy_engine.response import abd_compliance

    path, mapped = strip
    moment_n_mm = 2000.0
    bent = [{"id": "L1", "is": "edge moment", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "moment_N_mm": [0.0, moment_n_mm, 0.0]}]
    solved = part_solve.solve(path, mapped, setup(mapped, bent), element_size_mm=5.0, shell=shell)
    _, _, d = abd_compliance(engine_laminate())
    curvature = d[0, 0] * moment_n_mm * 1e-3 / (WIDTH * 1e-3)  # 1/m: the moment per width times d11
    nodes = solved.model.mesh.nodes
    for x in (LENGTH / 2, LENGTH):
        at = int(np.argmin(np.linalg.norm(nodes - np.array([x, WIDTH / 2, 0.0]) * 1e-3, axis=1)))
        assert abs(solved.displacements[at][2]) / (curvature * (x * 1e-3) ** 2 / 2) == pytest.approx(1.0, abs=0.01), x
    root_support = solved.answer["supports"][0]
    assert root_support["moment_N_mm"][1] == pytest.approx(-moment_n_mm, rel=1e-4)
    assert np.abs(root_support["force_N"]).max() <= 1e-6 * moment_n_mm
    assert all(check["passed"] for check in solved.answer["checks"] if check["name"] in ("equilibrium", "moment equilibrium"))
    assert solved.answer["loads"][0]["moment_N_mm"] == pytest.approx([0.0, moment_n_mm, 0.0])


def test_an_edge_moment_goes_on_the_rotations_of_the_deck_and_both_files_and_the_reading_sums_it_as_a_couple(strip):
    from anisotropy_fea.part_files import abaqus_file, ansys_file

    path, mapped = strip
    bent = [{"id": "L1", "is": "edge moment", "on": [{"wall": "W1", "edge": tip(mapped)["id"]}], "moment_N_mm": [0.0, 600.0, 0.0]}]
    made = setup(mapped, bent)
    stated = read_setup(mapped, made)
    model = part_solve.build_model(path, mapped, stated, 10.0)
    applied = applied_forces(model, stated)
    assert applied.couples.sum(axis=0) * 1e3 == pytest.approx([0.0, 600.0, 0.0]) and not applied.nodal.any()
    deck = part_solve.write_deck(model, stated, applied).splitlines()
    assert any(line.split(", ")[1:2] == ["5"] for line in deck[deck.index("*CLOAD") + 1:] if line[:1].isdigit())
    assert any(",MY," in line for line in ansys_file(model, stated, applied).splitlines())
    abaqus = abaqus_file(model, stated, applied).splitlines()
    assert any(line.split(", ")[1:2] == ["5"] for line in abaqus[abaqus.index("*Cload") + 1:] if line[:1].isdigit())
    loads = read_part_model(mapped, made)["supports_and_loads"]
    assert loads["total_force_N"] == [0.0, 0.0, 0.0] and loads["total_moment_Nmm"] == pytest.approx([0.0, 600.0, 0.0])
    assert not check_part_setup(mapped, made)["problems"]
