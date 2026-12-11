"""A region drawn off its stack's middle (ADR-0169 amendment 15): its drawn surface at side A's face, side B's, or a stated distance
from side A, as a wing's skin, cap and zones are drawn on one surface flush with their outer face.

Proved on a made-up part, the IM7/8552 [0/90/0/90]s strip 200 by 20 mm clamped at its root and pulled along its length at its tip.
Drawn at its middle the pull only stretches it; drawn at side A's face the pull acts half the stack's thickness off its middle and
bends it as the beam under a tip moment P h / 2 does, P (h / 2) L^2 d11 / (2 b), on our shell, the other way when drawn at side
B's face; drawn h / 2 from side A it is the middle's exactly. CalculiX's expanded shell spreads a force on a node through the
thickness, so it is refused for such a region and its twin check is not run. The plies then lie below the drawn surface, the files for the other
programs say where the nodes lie in the stack, and solid plies are laid from the drawn face. The setup's check says why a drawn_at
cannot be used."""

from __future__ import annotations

import copy

import numpy as np
import pytest
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, WIDTH, edge_at
from test_part_solve import needs_gmsh, nearest
from test_plate_step import Drawn

from anisotropy_engine.library import library_material
from anisotropy_engine.response import abd_compliance
from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.facet_modes import section_inertia
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_files import abaqus_file, ansys_file, number
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup, engine_plies
from anisotropy_fea.part_shell import second_solver_check

P = 1000.0  # N along the strip at its tip
THICKNESS_MM = PLY_MM * len(CROSS_PLY)


@pytest.fixture(scope="module")
def strip(tmp_path_factory):
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("offset")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def pulled(mapped: dict, drawn_at=None, **more) -> dict:
    region = {"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
              "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]}
    if drawn_at is not None:
        region["drawn_at"] = drawn_at
    return {"schema": "anisotropy.part-setup.v1", "regions": [region],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"}],
            "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "force_N": [P, 0, 0]}],
            **more}


def bent_tip_m() -> float:
    """The tip's deflection under the moment P h / 2 by beam theory, d11 of the stack about its middle with a free width."""
    stack = engine_plies([(library_material(MATERIAL).lamina, a, PLY_MM) for a in CROSS_PLY])
    d11 = float(abd_compliance(stack)[2][0, 0])
    return P * THICKNESS_MM * 1e-3 / 2 * (LENGTH * 1e-3) ** 2 * d11 / (2 * WIDTH * 1e-3)


@needs_gmsh
def test_a_strip_drawn_at_a_face_and_pulled_at_its_tip_bends_as_the_beam_under_the_pulls_moment(strip):
    path, mapped = strip

    def tip(drawn_at) -> np.ndarray:
        solved = part_solve.solve(path, mapped, pulled(mapped, drawn_at), element_size_mm=5.0, shell="ours")
        return solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))]

    middle, side_a, side_b = tip(None), tip("side_a"), tip("side_b")
    assert abs(middle[2]) < 1e-6 * bent_tip_m()  # a pull in its middle only stretches it
    assert abs(side_a[2]) == pytest.approx(bent_tip_m(), rel=0.01)
    assert side_b[2] == pytest.approx(-side_a[2], rel=1e-6)  # the other face: the other way
    # pulled at its top face (side A, +z) the strip's top stretches, so its tip bends down
    assert side_a[2] < 0
    assert tip({"from_side_a_mm": THICKNESS_MM / 2}) == pytest.approx(middle, rel=1e-12, abs=1e-15)


@needs_gmsh
def test_the_shell_that_spreads_a_nodes_force_through_the_thickness_is_refused_and_its_twin_check_is_not_run(strip):
    path, mapped = strip
    with pytest.raises(part_solve.PartSolveRefused, match="solved on our shell or as solid plies"):
        part_solve.solve(path, mapped, pulled(mapped, "side_a"), element_size_mm=10.0, shell="calculix")
    ours = part_solve.solve(path, mapped, pulled(mapped, "side_a"), element_size_mm=10.0, shell="ours")
    check = second_solver_check(ours, path, mapped, pulled(mapped, "side_a"))
    assert check["run"] is False and "drawn off the plies' middle" in check["why"]


@needs_gmsh
def test_the_plies_lie_below_a_surface_drawn_at_side_a_and_the_other_programs_files_say_where_the_nodes_lie(strip):
    path, mapped = strip
    solved = part_solve.solve(path, mapped, pulled(mapped, "side_a"), element_size_mm=10.0, shell="ours")
    heights = solved.points.place[:, 2]
    assert heights.max() == pytest.approx(0.0, abs=1e-12) and heights.min() == pytest.approx(-THICKNESS_MM * 1e-3, rel=1e-9)
    assert -THICKNESS_MM <= solved.answer["walls"][0]["at_mm"][2] <= 0.0
    assert ", offset=0.5" in abaqus_file(solved.model, solved.setup, solved.applied)
    assert "SECOFFSET,TOP" in ansys_file(solved.model, solved.setup, solved.applied)
    zoned = part_solve.solve(path, mapped, pulled(mapped, {"from_side_a_mm": 0.5}), element_size_mm=10.0, shell="ours")
    half = THICKNESS_MM / 2
    assert f", offset={number((half - 0.5) / THICKNESS_MM)}" in abaqus_file(zoned.model, zoned.setup, zoned.applied)
    assert f"SECOFFSET,USER,{number(half - 0.5)}" in ansys_file(zoned.model, zoned.setup, zoned.applied)


@needs_gmsh
def test_solid_plies_are_laid_from_the_drawn_face(strip):
    if find_ccx() is None:
        pytest.skip("CalculiX not found")
    path, mapped = strip
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 1.0, "pushes_on": "side_a"}]
    solved = part_solve.solve(path, mapped, pulled(mapped, "side_b", elements="solid", loads=loads), element_size_mm=10.0)
    heights = solved.points.place[:, 2]
    assert heights.min() == pytest.approx(0.0, abs=1e-12) and heights.max() == pytest.approx(THICKNESS_MM * 1e-3, rel=1e-9)


def test_a_stacks_inertia_about_a_surface_off_its_middle_moves_by_the_parallel_axis():
    stack = engine_plies([(library_material(MATERIAL).lamina, a, PLY_MM) for a in CROSS_PLY])
    rho, h, e = 1580.0, THICKNESS_MM * 1e-3, -THICKNESS_MM * 1e-3 / 2
    about_middle = section_inertia(stack, [rho] * len(stack))
    shifted = section_inertia(stack, [rho] * len(stack), e)
    assert shifted.I0 == pytest.approx(about_middle.I0)
    assert shifted.I1 == pytest.approx(rho * h * e, rel=1e-12)
    assert shifted.I2 == pytest.approx(about_middle.I2 + rho * h * e**2, rel=1e-12)


@needs_gmsh
def test_the_setups_check_says_why_a_drawn_at_cannot_be_used(strip):
    _, mapped = strip

    def problems(drawn_at, **more) -> list[str]:
        return [p["says"] for p in check_part_setup(copy.deepcopy(mapped), pulled(mapped, drawn_at, **more))["problems"]]

    assert problems("side_a") == [] and problems({"from_side_a_mm": 0.3}) == []
    assert problems({"from_side_a_mm": 2}) == [
        f"R1's drawn surface lies 2 mm from side A, and its stack is {THICKNESS_MM:g} mm thick: from_side_a_mm is from 0 (side A's face) "
        "to the stack's thickness (side B's face)"]
    assert problems({"from_side_a_mm": -0.1})[0].startswith("R1's drawn surface lies -0.1 mm from side A")
    assert problems("side_a", analysis="progressive") == [
        "R1 is drawn_at side a, and a progressive failure analysis follows plies about their middle only for now: draw it at its "
        "middle, or solve it as a static analysis"]
    assert problems("side_a", elements="solid") == [
        "R1 is drawn_at side a, and solid plies spread L1 through the thickness, where shells put it on the drawn surface: solve the "
        "part as shells"]
    with pytest.raises(PartSetupRefused, match="drawn_at is \"middle\", \"side_a\", \"side_b\""):
        check_part_setup(copy.deepcopy(mapped), pulled(mapped, "top"))
