"""A part's pressure shaped as a sine (ADR-0169 amendment 9): its value at the middle of its walls, falling as a double half-sine to
nothing on their sides, on flat walls in one plane.

A [0/90/0/90]s plate simply supported on its four edges under p0 sin(pi x / a) sin(pi y / a) deflects at its middle as Navier's one term
says, p0 / (D11 a1^4 + 2 (D12 + 2 D66) a1^2 a2^2 + D22 a2^4) with a1 = a2 = pi / a, and the pressure adds up to 4 p0 a^2 / pi^2; the
same plate drawn as two surfaces side by side takes one sine over both. The setup's check refuses a sine on walls that do not lie in one
plane, and on a curved wall, and the solve does too."""

from __future__ import annotations

import copy
import math

import numpy as np
import pytest
from part_library import LIBRARY
from test_part_map import written
from test_part_solve import CROSS_PLY, SIDE, clamped, engine_laminate, needs_ccx, needs_gmsh, nearest, setup
from test_plate_step import Drawn

from anisotropy_engine.laminate import abd_matrices
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_files import abaqus_file
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup
from anisotropy_fea.part_solve import PartSolveRefused, solve


@pytest.fixture(scope="module")
def drawn(tmp_path_factory) -> dict[str, tuple]:
    """The 200 mm plate, the same plate drawn as two surfaces side by side, the stiffened skin and the tube, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawing = Drawn(tmp_path_factory.mktemp("sine"))
    files = {"plate": drawing.write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "plate.step"),
             "halves": drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, SIDE / 2, SIDE), occ.addRectangle(SIDE / 2, 0, 0, SIDE / 2, SIDE)),
                                     "halves.step")}
    for part in LIBRARY:
        if part.name in ("stiffened-skin-surfaces", "tube-surface"):
            files[part.name] = written(drawing, part)
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def sine(kpa: float, walls=("W1",)) -> list[dict]:
    return [{"id": "L1", "is": "pressure", "on": list(walls), "pressure_kPa": kpa, "pushes_on": "side_a", "distribution": "sine"}]


def outer_edges(mapped: dict) -> list[tuple[str, str]]:
    """The edges that meet no other wall: the plate's outline."""
    return [(w["id"], e["id"]) for w in mapped["walls"] for e in w["edges"] if not e["meets"]]


@needs_gmsh
@needs_ccx
def test_a_plate_simply_supported_under_a_sine_pressure_deflects_as_naviers_one_term_and_carries_its_integral(drawn):
    path, mapped = drawn["plate"]
    kpa = 3.0
    held = clamped(*outer_edges(mapped), holds="simply supported")
    solved = solve(path, mapped, setup(["W1"], CROSS_PLY, held, sine(kpa)), element_size_mm=10.0, shell="calculix")  # ours: below
    _, _, D = abd_matrices(engine_laminate(CROSS_PLY))
    k = math.pi / (SIDE * 1e-3)
    navier = -kpa * 1e3 / ((D[0, 0] + 2 * (D[0, 1] + 2 * D[2, 2]) + D[1, 1]) * k**4)  # a pressure on side A pushes along -z here
    centre = nearest(solved, (SIDE / 2, SIDE / 2, 0))
    assert solved.displacements[centre][2] / navier == pytest.approx(1.0, abs=0.01)
    total = 4 * kpa * 1e3 * (SIDE * 1e-3) ** 2 / math.pi**2
    assert solved.answer["loads"] == [{"id": "L1", "force_N": pytest.approx([0.0, 0.0, -total], rel=1e-6, abs=1e-9)}]
    assert solved.answer["supports"][0]["force_N"] == pytest.approx([0.0, 0.0, total], rel=1e-5, abs=1e-6 * total)
    # nothing at the edges, the most at the middle: the nodal forces of an element at a corner are far less than at the middle
    nodal = np.linalg.norm(solved.applied.nodal, axis=1)
    assert nodal[nearest(solved, (5, 5, 0))] < 0.01 * nodal[centre]
    # the Abaqus and Ansys files carry it as the same nodal forces (ADR-0180): their sum is the sine's integral
    text = abaqus_file(solved.model, solved.setup, solved.applied).splitlines()
    cloads = text[text.index("*Cload") + 1:]
    z = sum(float(line.split(",")[2]) for line in cloads[:next(k for k, line in enumerate(cloads) if line.startswith("*"))] if line.split(",")[1].strip() == "3")
    assert z == pytest.approx(-total, rel=1e-8)


@needs_gmsh
@needs_ccx
def test_two_surfaces_side_by_side_take_one_sine_over_both(drawn):
    path, mapped = drawn["halves"]
    one_path, one_map = drawn["plate"]
    held = clamped(*outer_edges(mapped), holds="simply supported")
    halves = solve(path, mapped, setup(["W1", "W2"], CROSS_PLY, held, sine(3.0, ("W1", "W2"))), element_size_mm=10.0, shell="calculix")
    whole = solve(one_path, one_map, setup(["W1"], CROSS_PLY, clamped(*outer_edges(one_map), holds="simply supported"), sine(3.0)),
                  element_size_mm=10.0, shell="calculix")
    assert halves.answer["loads"][0]["force_N"] == pytest.approx(whole.answer["loads"][0]["force_N"], rel=1e-6, abs=1e-9)
    w = halves.displacements[nearest(halves, (SIDE / 2, SIDE / 2, 0))][2]
    assert w / whole.displacements[nearest(whole, (SIDE / 2, SIDE / 2, 0))][2] == pytest.approx(1.0, abs=0.005)


@needs_gmsh
def test_a_sine_on_walls_in_two_planes_or_on_a_curved_wall_is_refused_by_the_check_and_the_solve(drawn):
    def stated(walls, mapped):
        return {"schema": "anisotropy.part-setup.v1",
                "regions": [{"id": "R1", "walls": [w["id"] for w in mapped["walls"]], "zero_degrees": [1, 0, 0],
                             "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in CROSS_PLY]}],
                "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": mapped["walls"][0]["edges"][0]["id"]}], "holds": "clamped"}],
                "loads": sine(3.0, walls)}

    path, tee = drawn["stiffened-skin-surfaces"]
    answer = check_part_setup(copy.deepcopy(tee), stated(["W1", "W2"], tee))
    assert answer["state"] == "incomplete"
    assert [(p["where"], p["says"]) for p in answer["problems"]] == [
        ("L1", "L1's walls do not lie in one plane (W1 and W2): a sine pressure falls to nothing on the sides of one flat surface")]
    assert check_part_setup(copy.deepcopy(tee), stated(["W1"], tee))["state"] == "ready"
    _, tube = drawn["tube-surface"]
    answer = check_part_setup(copy.deepcopy(tube), {**stated(["W1"], tube), "regions": [{**stated(["W1"], tube)["regions"][0],
                                                                                          "zero_degrees": [0, 0, 1]}]})
    assert [(p["where"], p["says"]) for p in answer["problems"]] == [
        ("L1", "L1's sine pressure goes on flat walls drawn at their mid-surface, and W1 is not")]
    with pytest.raises(PartSolveRefused, match="setup is not ready|do not lie in one plane"):
        solve(path, tee, stated(["W1", "W2"], tee), element_size_mm=10.0)
    bad = stated(["W1"], tee)
    bad["loads"][0]["distribution"] = "triangle"
    with pytest.raises(PartSetupRefused, match="L1's distribution is uniform or sine"):
        check_part_setup(copy.deepcopy(tee), bad)


@needs_gmsh
def test_our_own_shell_takes_the_sine_too(drawn):
    """Our own shell (ADR-0182) puts the sine on each element as its mean there: the same plate deflects as Navier's one term and the
    load sums to the sine's integral, 4 p0 a^2 / pi^2."""
    from anisotropy_fea.part_shell import solve_on_our_shell

    path, mapped = drawn["plate"]
    kpa = 3.0
    held = clamped(*outer_edges(mapped), holds="simply supported")
    solved = solve_on_our_shell(path, mapped, setup(["W1"], CROSS_PLY, held, sine(kpa)), element_size_mm=10.0)
    _, _, D = abd_matrices(engine_laminate(CROSS_PLY))
    k = math.pi / (SIDE * 1e-3)
    navier = -kpa * 1e3 / ((D[0, 0] + 2 * (D[0, 1] + 2 * D[2, 2]) + D[1, 1]) * k**4)
    assert solved.displacements[nearest(solved, (SIDE / 2, SIDE / 2, 0))][2] / navier == pytest.approx(1.0, abs=0.005)
    total = 4 * kpa * 1e3 * (SIDE * 1e-3) ** 2 / math.pi**2
    assert solved.answer["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -total], rel=1e-3, abs=1e-9)
