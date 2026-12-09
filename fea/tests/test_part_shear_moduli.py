"""A material of the setup's own may state its transverse shear moduli G13 and G23 (ADR-0168 amendment 3): each one stated replaces
the solve's rule (G13 = G12, G23 = E2 / 3, ADR-0090) in our shell's transverse shear stiffness, in the CalculiX deck and in the Abaqus
and Ansys files; one not stated keeps the rule.

The proof is a thick plate, where the transverse shear stiffness sets the deflection: a [0/90/90/0] plate ten thicknesses across, of a
ply with E1 = 25 E2, G12 = G13 = 0.5 E2, G23 = 0.2 E2 and nu12 = 0.25, simply supported on its four edges under a double half-sine
pressure, deflects at its middle as the one-term Navier solution of first-order shear deformation theory with the laminate's D and its
transverse shear stiffness H from the plies' equilibrium (written in the test from the engine's D and `mesh.shear_stiffness_of_plies`);
with G23 left to the rule it deflects 13 % less."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_engine.laminate import Ply as EnginePly
from anisotropy_engine.laminate import abd_matrices
from anisotropy_fea.mesh import ply_shear_moduli, shear_stiffness_of_plies
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_files import abaqus_file, ansys_file
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup, own_material, read_material
from anisotropy_fea.part_solve import MPA, out_of_plane, read_setup, solve, write_deck

SIDE = 20.0  # mm
SPAN_OVER_THICKNESS = 10
E2 = 8000.0  # MPa
ANGLES = (0, 90, 90, 0)
STATED = {"id": "M1", "name": "Tape", "E1_MPa": 25 * E2, "E2_MPa": E2, "G12_MPa": 0.5 * E2, "nu12": 0.25,
          "G13_MPa": 0.5 * E2, "G23_MPa": 0.2 * E2}


@pytest.fixture(scope="module")
def plate(tmp_path_factory) -> tuple:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("shear")).write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "plate.step")
    return path, read_part_map(path)


def stated(mapped: dict, material: dict = STATED) -> dict:
    h = SIDE / SPAN_OVER_THICKNESS
    edges = [{"wall": w["id"], "edge": e["id"]} for w in mapped["walls"] for e in w["edges"]]
    return {"schema": "anisotropy.part-setup.v1", "materials": [material],
            "regions": [{"id": "R1", "name": "Plate", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": "M1", "angle_degrees": a, "thickness_mm": h / len(ANGLES)} for a in ANGLES]}],
            "supports": [{"id": "S1", "on": edges, "holds": "simply supported"}],
            "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 1.0, "pushes_on": "side_a", "distribution": "sine"}]}


def navier_fsdt(material: dict, q0_pa: float) -> float:
    """The one-term Navier deflection of first-order shear deformation theory, m, for the symmetric cross-ply square plate: w = W sin sin,
    the rotations X cos sin and Y sin cos, from D (the engine's) and H from the plies' equilibrium with the material's G13 and G23."""
    lamina = own_material(read_material(material, 1)).lamina
    h, a = SIDE / SPAN_OVER_THICKNESS * 1e-3, SIDE * 1e-3
    plies = [EnginePly(material=lamina, angle_deg=angle, thickness_m=h / len(ANGLES)) for angle in reversed(ANGLES)]
    _, _, D = abd_matrices(plies)
    G13, G23 = material.get("G13_MPa", material["G12_MPa"]) * MPA, material.get("G23_MPa", material["E2_MPa"] / 3) * MPA
    H = shear_stiffness_of_plies(plies, [ply_shear_moduli((G13, G23), ply.angle_deg) for ply in plies])
    k = math.pi / a
    S = np.array([[H[0, 0] * k**2 + H[1, 1] * k**2, H[0, 0] * k, H[1, 1] * k],
                  [H[0, 0] * k, D[0, 0] * k**2 + D[2, 2] * k**2 + H[0, 0], (D[0, 1] + D[2, 2]) * k**2],
                  [H[1, 1] * k, (D[0, 1] + D[2, 2]) * k**2, D[2, 2] * k**2 + D[1, 1] * k**2 + H[1, 1]]])
    return float(np.linalg.solve(S, [q0_pa, 0.0, 0.0])[0])


def centre_w(solved) -> float:
    nodes = solved.model.mesh.nodes
    return float(solved.displacements[int(np.argmin(np.linalg.norm(nodes - [SIDE / 2e3, SIDE / 2e3, 0], axis=1)))][2])


def test_a_stated_g13_and_g23_are_read_and_checked_and_one_left_out_keeps_the_rule(plate):
    path, mapped = plate
    setup = read_setup(mapped, stated(mapped))
    assert out_of_plane(setup.regions[0].plies[0]) == pytest.approx((0.5 * E2 * MPA, 0.2 * E2 * MPA), rel=1e-12)
    only = {key: value for key, value in STATED.items() if key != "G13_MPa"}
    ply = read_setup(mapped, stated(mapped, only)).regions[0].plies[0]
    assert out_of_plane(ply) == pytest.approx((0.5 * E2 * MPA, 0.2 * E2 * MPA), rel=1e-12)  # G13 by the rule: G12
    neither = {key: value for key, value in STATED.items() if key not in ("G13_MPa", "G23_MPa")}
    ply = read_setup(mapped, stated(mapped, neither)).regions[0].plies[0]
    assert out_of_plane(ply) == pytest.approx((0.5 * E2 * MPA, E2 / 3 * MPA), rel=1e-12)
    assert check_part_setup(copy.deepcopy(mapped), stated(mapped))["state"] == "ready"
    answer = check_part_setup(copy.deepcopy(mapped), stated(mapped, {**STATED, "G23_MPa": 0}))
    assert answer["state"] == "incomplete"
    says = [p["says"] for p in answer["problems"]]
    assert says == ["M1 (Tape): G23 is 0 MPa, and a modulus is above zero"] + [
        f"R1 ply {n}: M1 cannot be a ply: G23 is 0 MPa, and a modulus is above zero" for n in range(1, len(ANGLES) + 1)]
    with pytest.raises(PartSetupRefused, match="M1's G13_MPa"):
        check_part_setup(copy.deepcopy(mapped), stated(mapped, {**STATED, "G13_MPa": "soft"}))


def test_a_thick_plate_of_a_stated_g23_deflects_as_first_order_theory_with_it_on_our_shell(plate):
    path, mapped = plate
    solved = solve(path, mapped, stated(mapped), element_size_mm=1.0)
    assert solved.answer["solver"]["name"] == "our shell"
    navier = -navier_fsdt(STATED, 1.0e3)  # a pressure on side A pushes along -z here
    assert centre_w(solved) / navier == pytest.approx(1.0, abs=0.01)
    ruled = {key: value for key, value in STATED.items() if key not in ("G13_MPa", "G23_MPa")}
    by_rule = solve(path, mapped, stated(mapped, ruled), element_size_mm=1.0)
    assert centre_w(by_rule) / -navier_fsdt(ruled, 1.0e3) == pytest.approx(1.0, abs=0.01)
    assert centre_w(by_rule) / centre_w(solved) == pytest.approx(0.87, abs=0.01)  # 13 % less with G23 = E2 / 3


def test_the_calculix_deck_and_the_abaqus_and_ansys_files_carry_the_stated_moduli(plate):
    path, mapped = plate
    solved = solve(path, mapped, stated(mapped), element_size_mm=2.0)
    deck = write_deck(solved.model, solved.setup, solved.applied).splitlines()
    at = deck.index("*ELASTIC, TYPE=ENGINEERING CONSTANTS")
    assert [float(v) for v in deck[at + 1].split(",")][-1] == pytest.approx(0.5 * E2)  # G13
    assert [float(v) for v in deck[at + 2].split(",")] == pytest.approx([0.2 * E2, 293.0])  # G23, then the temperature
    abaqus = abaqus_file(solved.model, solved.setup, solved.applied).splitlines()
    lamina = abaqus[abaqus.index("*Elastic, type=LAMINA") + 1]
    assert [float(v) for v in lamina.split(",")][-2:] == pytest.approx([0.5 * E2, 0.2 * E2])
    ansys = ansys_file(solved.model, solved.setup, solved.applied).splitlines()
    assert {line.split(",")[1]: float(line.split(",")[3]) for line in ansys if line.startswith("MP,G")} == pytest.approx(
        {"GXY": 0.5 * E2, "GYZ": 0.2 * E2, "GXZ": 0.5 * E2})
