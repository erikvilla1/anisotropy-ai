"""A part's flat walls solved as solid layers, one twenty-node brick through each ply (ADR-0201, slice F3a of the FEA agent). A thin
cantilever strip of the cross-ply laminate bends as laminate theory's beam, F L^3 d11 / (3 b) at its tip; the shear its plies pass
between them at mid-span is the laminated beam's, (V / b) times the integral of the plies' bending stress per unit moment from the
face up to the interface; a strip simply supported on its middle line under a pressure deflects 5 p L^4 d11 / 384; and a tip pushed
down by a set amount takes 3 delta / (L^3 d11 / b). Laminates of an odd number of plies, whose middle has no node at an edge's middle
nodes, are held there by the mean of the two faces beside it."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, WIDTH, edge_at, engine_laminate, setup
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_files import write_files
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_solid import BRICK_LONGEST

pytestmark = pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found")
ODD = [0, 90, 0, 90, 0]  # five plies: the middle level is a ply's middle, which an edge's middle nodes do not have


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("solid")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def solid(made: dict, plies: list[float] | None = None) -> dict:
    made["elements"] = "solid"
    if plies is not None:
        made["regions"][0]["plies"] = [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in plies]
    return made


def d11(plies: list[float]) -> float:
    """The laminate's bending compliance d11, 1/(N m), by the engine's laminate theory."""
    from anisotropy_engine.library import library_material
    from anisotropy_engine.response import abd_compliance
    from anisotropy_fea.part_setup import engine_plies

    return float(abd_compliance(engine_plies([(library_material(MATERIAL).lamina, a, PLY_MM) for a in plies]))[2][0, 0])


def node_at(solved, x_mm: float, y_mm: float) -> int:
    return int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.array([x_mm, y_mm, 0.0]) * 1e-3, axis=1)))


def beam_shear(at_heights_mm: list[float], V_N: float) -> list[float]:
    """The laminated beam's shear between plies at each height (MPa), under a shear force V on the strip's width: (V / b) times the
    integral, from the face toward side B up to the height, of the plies' sigma_x per unit Mx (`midplane_response`)."""
    from anisotropy_engine.laminate import ply_interfaces
    from anisotropy_engine.response import Loads, midplane_response, ply_surface_arrays

    plies = engine_laminate()
    eps0, kappa = midplane_response(plies, Loads(Mx=1.0))
    sigma_x = ply_surface_arrays(plies, eps0[None], kappa[None])[1][0][:, :, 0]  # (plies, bottom then top), side B first
    z = ply_interfaces(plies)
    carried = np.concatenate([[0.0], np.cumsum((z[1:] - z[:-1]) * sigma_x.mean(axis=1))])
    return [float(np.interp(h * 1e-3, z, carried)) * V_N / (WIDTH * 1e-3) / 1e6 for h in at_heights_mm]


def test_a_thin_cantilever_of_solid_plies_bends_as_laminate_theorys_beam(strip):
    path, mapped = strip
    force = 1.0
    solved = part_solve.solve(path, mapped, solid(setup(mapped, [0.0, 0.0, -force])), element_size_mm=5.0)
    answer = solved.answer
    stiffness = WIDTH * 1e-3 / d11(CROSS_PLY)  # EI = b / d11
    tip = solved.displacements[node_at(solved, LENGTH, WIDTH / 2)]
    assert abs(tip[2]) == pytest.approx(force * (LENGTH * 1e-3) ** 3 / (3 * stiffness), rel=0.01)
    assert answer["mesh"]["element"] == "C3D20R"
    assert answer["mesh"]["elements"] == answer["mesh"]["in_plane_elements"] * len(CROSS_PLY)
    checks = {c["name"]: c for c in answer["checks"]}
    assert checks["equilibrium"]["passed"] and checks["moment equilibrium"]["passed"]
    assert answer["supports"][0]["force_N"][2] == pytest.approx(force, rel=1e-6)
    assert answer["supports"][0]["moment_N_mm"][1] == pytest.approx(-force * LENGTH, rel=1e-5)
    bricks = checks["bricks through the plies"]
    assert not bricks["passed"] and bricks["size_over_thinnest_ply"] == pytest.approx(5.0 / PLY_MM, rel=1e-3)
    assert f"at most {BRICK_LONGEST * PLY_MM:.3g} mm" in bricks["says"]
    assert answer["walls"][0]["lowest_strength_ratio"] > 0
    assert write_files(solved, path.parent / "files") == {}  # no Abaqus or Ansys file of a solid yet


def test_the_shear_between_the_plies_at_mid_span_is_the_laminated_beams(strip):
    path, mapped = strip
    force = 100.0
    made = solid(setup(mapped, [0.0, 0.0, -force]))
    made["probes"] = [{"id": "P1", "wall": "W1", "at_mm": [LENGTH / 2, WIDTH / 2, 0.0]}]
    solved = part_solve.solve(path, mapped, made, element_size_mm=2.5)
    interfaces = solved.answer["probes"][0]["interfaces"]
    assert [i["between_plies"] for i in interfaces] == [[k, k + 1] for k in range(1, len(CROSS_PLY))]
    heights = [i["height_mm"] for i in interfaces]
    assert heights == pytest.approx([PLY_MM * (len(CROSS_PLY) / 2 - k) for k in range(1, len(CROSS_PLY))], abs=1e-9)
    expected = beam_shear(heights, force)
    read = [abs(i["tau_xz_MPa"]) for i in interfaces]
    assert read == pytest.approx([abs(v) for v in expected], rel=0.02)
    largest = max(read)
    assert all(abs(i["tau_yz_MPa"]) <= 0.25 * largest and abs(i["sigma_zz_MPa"]) <= 0.1 * largest for i in interfaces)
    checks = {c["name"]: c for c in solved.answer["checks"]}
    assert checks["bricks through the plies"]["passed"]
    between = solved.answer["walls"][0]["interlaminar"]
    assert between["tau_xz"]["largest"]["beside"] == "support S1"  # the clamp through the plies: a singular point
    assert between["tau_xz"]["largest"]["value_known"] is False and "no finite value" in between["tau_xz"]["largest"]["why"]
    away = between["tau_xz"]["largest_away"]
    # read at element middles, the largest away from the clamp is the beam's own mid-plane shear: the bricks' spurious swing near the
    # clamp (up to 2.5 times it at one in-plane point by the bilinear field) cancels in the mean of an element's four points
    assert "beside" not in away and abs(away["MPa"]) == pytest.approx(abs(beam_shear([0.0], force)[0]), rel=0.02)
    # the middle three interfaces carry nearly the same (the beam's differ by 0.5 %, the 90 degree plies there carrying little bending)
    assert away["between_plies"] in ([3, 4], [4, 5], [5, 6])
    # away is a length of the laminate, never of the mesh: six decay lengths h / pi sqrt(E1 / G12) from the clamp, two thicknesses
    # from a free edge
    from anisotropy_engine.library import library_material

    lamina = library_material(MATERIAL).lamina
    h = PLY_MM * len(CROSS_PLY)
    assert between["away_means_mm"] == pytest.approx({"from_supports_and_loads": 6 * h / np.pi * np.sqrt(lamina.E1 / lamina.G12),
                                                      "from_free_edges": 2 * h}, rel=1e-5)
    assert away["at_mm"][0] >= between["away_means_mm"]["from_supports_and_loads"]


def test_a_strip_simply_supported_on_its_middle_line_deflects_as_a_beam_and_an_odd_laminate_is_held_by_its_faces_mean(strip):
    path, mapped = strip
    pressure_kPa = 1.0
    made = solid(setup(mapped, [0.0, 0.0, 0.0], holds="pinned"), ODD)
    made["supports"].append({"id": "S2", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "pinned"})
    made["loads"] = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": pressure_kPa, "pushes_on": "side_a"}]
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    middle = solved.displacements[node_at(solved, LENGTH / 2, WIDTH / 2)]
    expected = 5 * pressure_kPa * 1e3 * (LENGTH * 1e-3) ** 4 * d11(ODD) / 384
    assert abs(middle[2]) == pytest.approx(expected, rel=0.02)
    checks = {c["name"]: c for c in solved.answer["checks"]}
    assert checks["equilibrium"]["passed"] and checks["moment equilibrium"]["passed"]
    total = pressure_kPa * 1e3 * LENGTH * WIDTH * 1e-6
    assert sum(abs(s["force_N"][2]) for s in solved.answer["supports"]) == pytest.approx(total, rel=1e-5)


def test_a_cantilever_whose_tip_is_pushed_down_takes_the_beams_force(strip):
    path, mapped = strip
    push = 2.0  # mm
    made = solid(setup(mapped, [0.0, 0.0, 0.0]), ODD)
    made["loads"] = []
    made["supports"].append({"id": "S2", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "held",
                             "freedoms": ["z"], "moves_mm": [0.0, 0.0, -push]})
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    tip = solved.displacements[node_at(solved, LENGTH, WIDTH / 2)]
    assert tip[2] == pytest.approx(-push * 1e-3, rel=1e-6)
    stiffness = WIDTH * 1e-3 / d11(ODD)
    force = 3 * stiffness * push * 1e-3 / (LENGTH * 1e-3) ** 3
    assert solved.answer["supports"][1]["force_N"][2] == pytest.approx(-force, rel=0.02)  # it pushes the tip down
    assert solved.answer["supports"][1]["moves_mm"] == [0.0, 0.0, -push]
    assert {c["name"]: c for c in solved.answer["checks"]}["equilibrium"]["passed"]


def test_a_pinned_tip_moved_through_an_odd_laminate_ties_the_middle_to_its_value(strip):
    path, mapped = strip
    push = 2.0
    made = solid(setup(mapped, [0.0, 0.0, 0.0]), ODD)
    made["loads"] = []
    made["supports"].append({"id": "S2", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "pinned",
                             "moves_mm": [0.0, 0.0, -push]})
    solved = part_solve.solve(path, mapped, made, element_size_mm=5.0)
    edge = solved.model.edge_lines[("W1", edge_at(mapped, LENGTH)["id"])]
    assert solved.displacements[np.unique(edge)][:, 2] == pytest.approx(-push * 1e-3, rel=1e-6)
    stiffness = WIDTH * 1e-3 / d11(ODD)
    assert solved.answer["supports"][1]["force_N"][2] == pytest.approx(-3 * stiffness * push * 1e-3 / (LENGTH * 1e-3) ** 3, rel=0.02)


def test_what_solid_walls_do_not_take_yet_is_said_by_name(strip):
    path, mapped = strip
    made = solid(setup(mapped, [0.0, 0.0, -1.0]))
    made["loads"].append({"id": "L2", "is": "edge moment", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}],
                          "moment_N_mm": [0.0, 10.0, 0.0]})
    made["supports"].append({"id": "S2", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "holds": "held",
                             "freedoms": ["ry"]})
    check = check_part_setup(mapped, made)
    assert check["elements"] == "solid" and check["state"] == "incomplete"
    said = {p["where"]: p["says"] for p in check["problems"]}
    assert "moment on edges" in said["L2"] and "turns alone" in said["S2"]
    curved = {**mapped, "walls": [{**mapped["walls"][0], "shape": {"is": "curved one way", "radius_mm": [50.0, 50.0]}}]}
    assert any("not flat" in p["says"] for p in check_part_setup(curved, solid(setup(mapped, [0.0, 0.0, -1.0])))["problems"])
    with pytest.raises(Exception, match="elements is"):
        check_part_setup(mapped, {**setup(mapped, [0.0, 0.0, -1.0]), "elements": "brick"})
    # a turn about y needs the line through the thickness held along x, which a hold of z and ry alone leaves free
    turned = solid(setup(mapped, [0.0, 0.0, -1.0]))
    turned["supports"][0] = {**turned["supports"][0], "holds": "held", "freedoms": ["x", "y", "z", "ry"]}
    part_solve.solve(path, mapped, turned, element_size_mm=10.0)  # x held: the edge is clamped against turning about y
    turned["supports"][0]["freedoms"] = ["y", "z", "rx", "ry", "rz"]
    with pytest.raises(part_solve.PartSolveRefused, match="without the translation x"):
        part_solve.solve(path, mapped, turned, element_size_mm=10.0)


def test_a_cantilevers_own_weight_and_a_force_at_a_point_of_its_tip_bend_it_as_a_beam(strip):
    path, mapped = strip
    from test_part_loads import AREAL_MASS, GRAVITY

    weighed = part_solve.solve(path, mapped, solid({**setup(mapped, [0.0, 0.0, 0.0]), "loads": GRAVITY}), element_size_mm=5.0)
    stiffness = WIDTH * 1e-3 / d11(CROSS_PLY)
    per_length = AREAL_MASS * 9.81 * WIDTH * 1e-3  # N/m
    tip = weighed.displacements[node_at(weighed, LENGTH, WIDTH / 2)]
    assert abs(tip[2]) == pytest.approx(per_length * (LENGTH * 1e-3) ** 4 / (8 * stiffness), rel=0.01)
    weight = per_length * LENGTH * 1e-3
    assert weighed.answer["supports"][0]["force_N"][2] == pytest.approx(weight, rel=1e-5)
    assert weighed.answer["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -weight], rel=1e-6, abs=1e-9)
    force = 1.0
    pointed = solid(setup(mapped, [0.0, 0.0, 0.0]))
    pointed["loads"] = [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [LENGTH, WIDTH / 2, 0.0], "force_N": [0.0, 0.0, -force]}]
    solved = part_solve.solve(path, mapped, pointed, element_size_mm=5.0)
    tip = solved.displacements[node_at(solved, LENGTH - 5.0, WIDTH / 2)]  # an element from the force: its local dent left behind
    x = (LENGTH - 5.0) * 1e-3
    assert abs(tip[2]) == pytest.approx(force * x ** 2 * (3 * LENGTH * 1e-3 - x) / (6 * stiffness), rel=0.02)
    assert solved.answer["loads"][0]["at_mm"] == pytest.approx([LENGTH, WIDTH / 2, 0.0])
