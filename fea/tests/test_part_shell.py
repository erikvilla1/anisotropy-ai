"""A part's walls solved on our own shell (`part_shell`, ADR-0182 slice 3; fea/docs/theory.md, Section 20).

The same parts as the part flow's own tests (`test_part_solve.py`), meshed by the part flow and solved on our shell, held to the same
closed forms the engine computes: a strip clamped and bent against the engine's beam, a point force between nodes and the probes that
read it, a strip pulled against classical laminate theory with side A up and turned over, an unsymmetric strip that bends toward the
side its coupling says, a plate pinned on its edges against Navier's series, a stiffener's web joined to its skin, a tube under
pressure against p R. Every answer balances its loads to roundoff, the support's moments included, which come out of the solve. The
answer is the part flow's, and its ply faces feed what reads a part-flow solve (`part_design.resultants`). Then the twin: the product's
example wing, our shell beside CalculiX on the same mesh.

Every test skips with a reason when Gmsh is not installed (`uv sync --extra mesh`); the twin also when CalculiX is not.
"""

from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from part_library import stiffened_skin_surfaces, tube_surface  # noqa: E402
from test_part_solve import (  # noqa: E402  the part flow's own parts, setups and closed forms
    CROSS_PLY,
    LENGTH,
    SIDE,
    STUDIO,
    WIDTH,
    clamped,
    clamped_wing,
    engine_laminate,
    lamina,
    needs_ccx,
    needs_gmsh,
    part,
    plate_closed_forms,
    pulled,
    setup,
)
from test_plate_step import Drawn  # noqa: E402

from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.response import Loads, abd_compliance, midplane_response
from anisotropy_engine.rotation import stress_transformation, transformed_reduced_stiffness
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_design import resultants
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_shell import ELEMENT, SOLVER, solve_on_our_shell
from anisotropy_fea.part_solve import MESH_CHECK, SCHEMA, PartSolveRefused, solve


@pytest.fixture(scope="module")
def parts(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    """The strip, the plate, the tee and the tube, drawn once, each with its map."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    drawn = Drawn(tmp_path_factory.mktemp("parts"))
    files = {"strip": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step"),
             "plate": drawn.write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "plate.step"),
             "tee": drawn.write(stiffened_skin_surfaces, "tee.step"),
             "tube": drawn.write(tube_surface, "tube.step")}
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def ours_balanced(answer: dict) -> None:
    """The part flow's answer, solved on our shell: the supports' forces and moments balance the loads' to roundoff, and the mesh check
    beside small features comes last."""
    assert answer["schema"] == SCHEMA and answer["state"] == "solved"
    assert answer["solver"]["name"] == SOLVER and answer["mesh"]["element"] == ELEMENT
    assert [check["name"] for check in answer["checks"]] == ["equilibrium", "moment equilibrium", MESH_CHECK]
    for check in answer["checks"][:2]:
        assert check["passed"], check["says"]


def nearest(solved, point_mm) -> int:
    return int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.asarray(point_mm) * 1e-3, axis=1)))


def beam_d11(angles) -> float:
    _, _, d = abd_compliance(engine_laminate(angles))
    return float(d[0, 0])


@needs_gmsh
def test_a_strip_clamped_and_bent_by_a_force_at_its_end_deflects_as_the_engines_beam_and_its_support_holds_the_force_and_moment(parts):
    path, mapped = part(parts, "strip")
    force = 1.0
    solved = solve_on_our_shell(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, force), ("W1", "E2"))),
                                element_size_mm=5.0)
    answer = solved.answer
    ours_balanced(answer)
    beam = force * (LENGTH * 1e-3) ** 3 * beam_d11(CROSS_PLY) / (3 * WIDTH * 1e-3)
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))]
    assert tip[2] / beam == pytest.approx(1.0, abs=0.002)  # 0.02 % at 5 mm
    assert answer["displacement"]["wall"] == "W1" and answer["displacement"]["at_mm"][0] == pytest.approx(LENGTH)
    (support,) = answer["supports"]
    assert support["about_mm"] == pytest.approx([0.0, WIDTH / 2, 0.0])
    assert support["force_N"] == pytest.approx([0.0, 0.0, -force], abs=1e-12)
    assert support["moment_N_mm"] == pytest.approx([0.0, force * LENGTH, 0.0], abs=1e-8)  # from the solve's own moments: no roundoff
    assert answer["mesh"] == {"elements": 160, "nodes": 205, "element_size_mm": 5.0, "element": ELEMENT, "element_size_from": "the request"}


@needs_gmsh
def test_a_point_force_between_nodes_bends_the_strip_as_a_cantilever_loaded_there_and_probes_read_it(parts):
    """The force goes on the four corners of the element that holds its point, each its bilinear shape function there: they add up
    to the force and their moment is the force's at its point. The tip deflects F a^2 (3L - a) d11 / (6 b), and a probe inside an
    element reads the cantilever's deflection there."""
    path, mapped = part(parts, "strip")
    force, a = 1.0, 0.62 * LENGTH
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")),
                   [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [a, 7.0, 0.0], "force_N": [0.0, 0.0, force]}],
                   probes=[{"id": "P1", "name": "tip", "wall": "W1", "at_mm": [LENGTH, WIDTH / 2, 0.0]},
                           {"id": "P2", "wall": "W1", "at_mm": [LENGTH - 1.25, WIDTH / 2 + 1.0, 0.0]}])
    solved = solve_on_our_shell(path, mapped, stated, element_size_mm=5.0)
    answer = solved.answer
    ours_balanced(answer)
    nodal, nodes = solved.applied.nodal, solved.model.mesh.nodes
    assert np.count_nonzero(np.abs(nodal).sum(axis=1)) == 4
    assert nodal.sum(axis=0) == pytest.approx([0.0, 0.0, force], abs=1e-12)
    point = np.array([a, 7.0, 0.0]) * 1e-3
    assert np.cross(nodes, nodal).sum(axis=0) == pytest.approx(np.cross(point, [0.0, 0.0, force]), abs=1e-12)
    assert answer["loads"] == [{"id": "L1", "force_N": [0.0, 0.0, force], "at_mm": pytest.approx([a, 7.0, 0.0], abs=1e-9), "off_mm": 0.0}]
    d11 = beam_d11(CROSS_PLY)
    tip, inside = answer["probes"]
    beam = force * (a * 1e-3) ** 2 * (3 * LENGTH * 1e-3 - a * 1e-3) * d11 / (6 * WIDTH * 1e-3)
    assert tip["displacement_mm"][2] / (beam * 1e3) == pytest.approx(1.0, abs=0.003)
    x = (LENGTH - 1.25) * 1e-3
    between = force * (a * 1e-3) ** 2 * (3 * x - a * 1e-3) * d11 / (6 * WIDTH * 1e-3)
    assert inside["displacement_mm"][2] / (between * 1e3) == pytest.approx(1.0, abs=0.003)


@needs_gmsh
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
def test_a_strip_pulled_along_its_length_stresses_every_ply_as_laminate_theory_and_twists_at_its_rate(parts, side_a_up):
    """The part flow's unsymmetric, unbalanced strip, its 0 degree direction leaning out of the strip's plane: away from the clamp
    every ply face's stress in its fibre axes is the engine's, with side A up and turned over, and the strip twists at the engine's
    rate. Our shell keeps the plies on one mid-surface, so there is no boundary layer at the free edges to step round."""
    angles = [45, 0, -30, 90]
    path, mapped = part(parts, "strip", side_a_up)
    force, size = 1000.0, 5.0
    solved = solve_on_our_shell(path, mapped, setup(["W1"], angles, clamped(("W1", "E4")), pulled((force, 0, 0), ("W1", "E2")),
                                                    zero=(3, 0, 1)), element_size_mm=size)
    ours_balanced(solved.answer)
    eps0, kappa = midplane_response(engine_laminate(angles), Loads(Nx=force / (WIDTH * 1e-3)))
    faces = solved.points
    middle = np.flatnonzero(np.abs(faces.place[:, 0] * 1e3 - LENGTH / 2) < size)
    assert middle.size == 2 * len(angles) * 4 * 8  # both faces of every ply under each point of the eight elements across two rows
    worst = 0.0
    for k in middle:
        angle = angles[faces.ply[k]]
        expected = stress_transformation(angle) @ (transformed_reduced_stiffness(lamina(), angle) @ (eps0 + faces.height[k] * kappa))
        worst = max(worst, float(np.abs(faces.stress_12[k] - expected).max() / np.abs(expected).max()))
    assert worst < 0.002  # 0.05 % at 5 mm, free edges included
    out_of_a = np.asarray(mapped["walls"][0]["normal"])
    across = np.cross(out_of_a, [1.0, 0.0, 0.0])

    def turned(x: float) -> float:
        one, other = (nearest(solved, (x, WIDTH / 2 + d, 0)) for d in (5.0, -5.0))
        lift = (solved.displacements[one] - solved.displacements[other]) @ out_of_a
        return lift / ((solved.model.mesh.nodes[one] - solved.model.mesh.nodes[other]) @ across)

    assert (turned(150.0) - turned(50.0)) / (-kappa[2] / 2 * 0.1) == pytest.approx(1.0, abs=0.01)


@needs_gmsh
@pytest.mark.parametrize("side_a_up", [True, False], ids=["side A up", "side A turned over"])
def test_an_unsymmetric_cross_ply_strip_pulled_bends_toward_side_a_so_its_plies_stack_from_side_a(parts, side_a_up):
    angles = [0, 90]
    path, mapped = part(parts, "strip", side_a_up)
    force = 100.0
    solved = solve_on_our_shell(path, mapped, setup(["W1"], angles, clamped(("W1", "E4")), pulled((force, 0, 0), ("W1", "E2"))),
                                element_size_mm=5.0)
    ours_balanced(solved.answer)
    _, b, _ = abd_compliance(engine_laminate(angles))
    toward_a = -b[0, 0] * force / (WIDTH * 1e-3) * (LENGTH * 1e-3) ** 2 / 2
    tip = solved.displacements[nearest(solved, (LENGTH, WIDTH / 2, 0))]
    assert tip @ np.asarray(mapped["walls"][0]["normal"]) / toward_a == pytest.approx(1.0, abs=0.01)
    assert np.sign(tip[2]) == (1 if side_a_up else -1)


@needs_gmsh
@pytest.mark.parametrize("pushes_on", ["side_a", "side_b"])
def test_a_plate_pinned_on_its_edges_under_a_pressure_deflects_as_naviers_series_away_from_the_side_pushed(parts, pushes_on):
    path, mapped = part(parts, "plate")
    pressure_kpa = 3.0
    edges = [("W1", e["id"]) for e in mapped["walls"][0]["edges"]]
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": pressure_kpa, "pushes_on": pushes_on}]
    solved = solve_on_our_shell(path, mapped, setup(["W1"], CROSS_PLY, clamped(*edges, holds="pinned"), loads), element_size_mm=10.0)
    answer = solved.answer
    ours_balanced(answer)
    _, _, D = abd_matrices(engine_laminate(CROSS_PLY))
    centre = nearest(solved, (SIDE / 2, SIDE / 2, 0))
    x, y, _ = solved.model.mesh.nodes[centre]
    navier = plate_closed_forms().navier_fields(D, None, SIDE * 1e-3, SIDE * 1e-3, ("uniform", pressure_kpa * 1e3), x, y)["w"]
    toward = -1 if pushes_on == "side_a" else 1
    assert solved.displacements[centre][2] / (toward * navier) == pytest.approx(1.0, abs=0.003)  # 0.04 % at 10 mm
    total = pressure_kpa * 1e3 * (SIDE * 1e-3) ** 2
    assert answer["loads"] == [{"id": "L1", "force_N": pytest.approx([0.0, 0.0, toward * total], abs=1e-9)}]
    assert answer["supports"][0]["force_N"] == pytest.approx([0.0, 0.0, -toward * total], abs=1e-9)


@needs_gmsh
def test_a_stiffeners_web_is_joined_to_its_skin_along_the_seam_and_the_skins_clamp_takes_its_load_and_moment(parts):
    """Only the skin is held and the load is on the web's top edge, so the web's load reaches the clamp only through the seam, where
    the web's bending is the skin's turning about its normal: the drilling freedom our shell carries."""
    path, mapped = part(parts, "tee")
    force = np.array([0.0, 50.0, 100.0])
    solved = solve_on_our_shell(path, mapped, setup(["W1", "W2"], [45, -45, 0, 90, 90, 0, -45, 45], clamped(("W1", "E4")),
                                                    pulled(force, ("W2", "E3"))), element_size_mm=10.0)
    answer = solved.answer
    ours_balanced(answer)
    (support,) = answer["supports"]
    top = next(e for e in mapped["walls"][1]["edges"] if e["id"] == "E3")["centre_mm"]
    assert support["force_N"] == pytest.approx(list(-force), abs=1e-8)
    moment = -np.cross(np.asarray(top) - np.asarray(support["about_mm"]), force)
    assert support["moment_N_mm"] == pytest.approx(list(moment), abs=1e-8 * np.linalg.norm(moment))
    stem = np.unique(solved.model.mesh.elements[solved.model.wall_of == "W2"])
    assert np.abs(solved.displacements[stem]).max() > 0
    assert all(wall["lowest_strength_ratio"] > 0 for wall in answer["walls"])


@needs_gmsh
def test_a_tube_under_a_pressure_inside_carries_its_hoop_force_and_its_ply_faces_give_the_part_flows_resultants(parts):
    """A curved wall drawn as one closed surface, its side A outside, clamped at one end, 1 MPa pushing on side B. Away from the
    clamp the wall carries the hoop force p R and no axial force; read back from the ply faces by the part flow's own rule
    (`part_design.resultants`), the hoop force is p R within half a percent on average and 2 % at every point of Gmsh's free mesh
    (the facets' chord carries p R cos(pi / m))."""
    path, mapped = part(parts, "tube")
    wall = mapped["walls"][0]
    root = next(e["id"] for e in wall["edges"] if abs(e["centre_mm"][0]) < 1e-6)
    pressure_kpa, radius = 1000.0, 0.02
    stated = setup(["W1"], [45, -45, 0, 90, 90, 0, -45, 45], clamped(("W1", root)),
                   [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": pressure_kpa, "pushes_on": "side_b"}])
    solved = solve_on_our_shell(path, mapped, stated, element_size_mm=2.5)
    ours_balanced(solved.answer)
    assert np.abs(solved.answer["loads"][0]["force_N"]).max() < 1e-9  # a closed tube's pressure adds up to nothing
    found = resultants(solved)
    middle = np.abs(found.place[:, 0] - 0.1) < 0.02
    hoop = found.N[middle, 1] / (pressure_kpa * 1e3 * radius)  # the wall's own y, across its 0 degree direction (the tube's axis)
    assert hoop.mean() == pytest.approx(1.0, abs=0.005)  # 0.17 % low at 2.5 mm
    assert np.abs(hoop - 1.0).max() < 0.02  # 1.6 %
    assert np.abs(found.N[middle, 0]).max() < 0.01 * pressure_kpa * 1e3 * radius


@needs_gmsh
def test_a_material_with_no_strengths_is_solved_and_its_wall_has_no_ratio(parts):
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W1", "E2")))
    mine = copy.deepcopy(stated)
    own = lamina()
    mine["materials"] = [{"id": "M1", "name": "Our tape", "E1_MPa": own.E1 / 1e6, "E2_MPa": own.E2 / 1e6, "G12_MPa": own.G12 / 1e6,
                          "nu12": own.nu12}]
    for ply in mine["regions"][0]["plies"]:
        ply["material"] = "M1"
    library = solve_on_our_shell(path, mapped, stated, element_size_mm=10.0)
    solved = solve_on_our_shell(path, mapped, mine, element_size_mm=10.0, model=library.model)
    assert solved.displacements == pytest.approx(library.displacements, rel=1e-9, abs=1e-18)
    (wall,) = solved.answer["walls"]
    assert wall["lowest_strength_ratio"] is None and wall["mode"] is None
    assert solved.answer["strength_ratios_missing"] == "M1 states no strengths, so its plies have no strength ratio"


@needs_gmsh
def test_a_part_its_supports_leave_free_to_turn_is_refused_in_the_part_flows_words(parts):
    path, mapped = part(parts, "strip")
    with pytest.raises(PartSolveRefused, match="moves without bound"):
        solve_on_our_shell(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4"), holds="pinned"), pulled((0, 0, 1.0), ("W1", "E2"))),
                           element_size_mm=10.0)


@needs_gmsh
@needs_ccx
def test_the_example_wing_on_our_shell_is_calculixs_on_the_same_mesh_and_balances_its_lift(tmp_path):
    """The product's example wing clamped at its root with 0.5 kPa of lift on its lower skin, solved by CalculiX and by our shell on
    one mesh. Every node moves as CalculiX's within 0.5 % of the largest movement (0.34 % at 30 mm). Away from the root (200 mm out)
    the two read every ply face at the same Gauss points: half the faces within 0.25 % of the largest stress, 95 % within 3 %, every
    one within 15 % (12.6 %, where a rib meets a skin). Near the root, where the clamped skins meet the spars and the root rib, the
    two shells differ more: slice 4 measures where, and which one the mesh study says is right."""
    step = tmp_path / "wing.step"
    mapped, stated = clamped_wing(step)
    ours = solve_on_our_shell(step, mapped, stated, element_size_mm=30.0)
    ours_balanced(ours.answer)
    assert ours.answer["loads"][0]["force_N"][2] == pytest.approx(422.75, abs=0.01)
    theirs = solve(step, mapped, stated, model=ours.model)
    moved = np.abs(ours.displacements - theirs.displacements).max() / np.abs(theirs.displacements).max()
    assert moved < 0.005

    def by_face(faces) -> tuple[np.ndarray, np.ndarray]:  # each face's (element, point, ply, bottom or top), and the rows in its order
        order = np.lexsort((faces.height, faces.ply, faces.point, faces.element))
        top = np.zeros(len(order), dtype=np.int64)
        top[order[1::2]] = 1
        rows = ((faces.element * 4 + faces.point) * 1000 + faces.ply) * 2 + top
        return np.sort(rows), np.argsort(rows)

    (mine_keys, mine), (other_keys, other) = by_face(ours.points), by_face(theirs.points)
    assert (mine_keys == other_keys).all()  # the same faces, read at the same points
    away = ours.points.place[mine, 1] > 0.2
    mine, other = ours.points.stress_12[mine], theirs.points.stress_12[other]
    apart = np.abs(mine - other).max(axis=1)[away] / np.abs(other).max()
    assert np.median(apart) < 0.0025 and apart.max() < 0.15  # 0.23 % and 12.6 % at 30 mm
    assert np.percentile(apart, 95) < 0.03  # 1.6 %



@needs_gmsh
def test_the_studio_tools_part_solve_solves_on_our_shell_when_asked_and_needs_no_calculix(parts, tmp_path):
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    request = tmp_path / "request.json"
    (tmp_path / "strip.step").write_bytes(path.read_bytes())
    request.write_text(json.dumps({"step": "strip.step", "part_map": mapped, "setup": stated, "element_size_mm": 10.0}), encoding="utf-8")
    out = tmp_path / "out"
    alone = {key: value for key, value in os.environ.items() if key != "ANISOTROPY_CCX"}
    alone["PATH"] = str(Path(sys.executable).parent)  # no ccx on the path: our shell needs none
    done = subprocess.run([sys.executable, str(STUDIO), "part-solve", str(request), "--out", str(out), "--shell", "ours"],
                          capture_output=True, text=True, timeout=180, env=alone)
    assert done.returncode == 0, done.stderr
    answer = json.loads((out / "part-result.json").read_text(encoding="utf-8"))
    ours_balanced(answer)
    assert answer["supports"][0]["force_N"] == pytest.approx([0, 0, -1], abs=1e-12)
