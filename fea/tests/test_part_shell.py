"""A part's walls solved on our own shell (`part_shell`, ADR-0182 slice 3; fea/docs/theory.md, Section 20).

The same parts as the part flow's own tests (`test_part_solve.py`), meshed by the part flow and solved on our shell, held to the same
closed forms the engine computes: a strip clamped and bent against the engine's beam, a point force between nodes and the probes that
read it, a strip pulled against classical laminate theory with side A up and turned over, an unsymmetric strip that bends toward the
side its coupling says, a plate pinned on its edges against Navier's series, a stiffener's web joined to its skin, a tube under
pressure against p R. Every answer balances its loads to roundoff, the support's moments included, which come out of the solve. The
answer is the part flow's, and its ply faces feed what reads a part-flow solve (`part_design.resultants`). The stress at a free edge is
read at the edge (slice 4): a hole in a wide sheet against Lekhnitskii's closed form, a web bent in its plane against elasticity, and a
part's lowest ratio named at its hole. Then the twin: the product's example wing, our shell beside CalculiX on the same mesh.

Every test skips with a reason when Gmsh is not installed (`uv sync --extra mesh`); the twin also when CalculiX is not.
"""

from __future__ import annotations

import copy
import json
import math
import os
import subprocess
import sys
from types import SimpleNamespace
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).parent))
from part_library import skin_panel_surface, stiffened_skin_surfaces, tube_surface  # noqa: E402
from test_part_solve import (  # noqa: E402  the part flow's own parts, setups and closed forms
    CROSS_PLY,
    LENGTH,
    MATERIAL,
    PLY_MM,
    SIDE,
    STUDIO,
    WIDTH,
    clamped,
    clamped_wing,
    engine_laminate,
    lamina,
    lekhnitskii_lowest,
    needs_ccx,
    needs_gmsh,
    open_hole,  # noqa: F401  the fixture, by name
    open_hole_plate,
    part,
    plate_closed_forms,
    pulled,
    setup,
)
from test_plate_step import Drawn  # noqa: E402

sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
from lekhnitskii_hole import field  # noqa: E402

from anisotropy_engine.failure import first_ply_failure
from anisotropy_engine.library import library_material
from anisotropy_engine.laminate import Ply, abd_matrices
from anisotropy_engine.response import Loads, abd_compliance, midplane_response
from anisotropy_engine.rotation import stress_transformation, transformed_reduced_stiffness
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_design import resultants
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.facet_shell import DOFS, FacetShell, facet_ply_faces, facet_strength_ratios, solve_facet
from anisotropy_fea.free_edges import carried_weights
from anisotropy_fea import part_hole_study, part_settle, part_shell, part_solve
from anisotropy_fea.part_shell import (
    CURVED_CHECK,
    ELEMENT,
    PEAK_MEASURED,
    SOLVER,
    edge_faces,
    free_edge_nodes,
    held_edge_nodes,
    held_edge_states,
    held_weights,
    hole_of,
    our_holds,
    curved_walls_check,
    second_solver_check,
    section_of,
    solve_on_our_shell,
)
from anisotropy_fea.part_solve import HOLE_CHECK, MESH_CHECK, ROUND_A_HOLE, SCHEMA, SHELL, PartSolveRefused, answering_shell, solve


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
    beside small features comes next, then the curved walls' check, then the stress at holes for a part with a hole."""
    assert answer["schema"] == SCHEMA and answer["state"] == "solved"
    assert answer["solver"]["name"] == SOLVER and answer["mesh"]["element"] == ELEMENT
    names = [check["name"] for check in answer["checks"] if check["name"] != "buckling"]  # a pushed wall's word, held by test_part_pressed.py
    assert names in (["equilibrium", "moment equilibrium", MESH_CHECK, CURVED_CHECK], ["equilibrium", "moment equilibrium", MESH_CHECK, CURVED_CHECK, HOLE_CHECK])
    for check in answer["checks"][:2]:
        assert check["passed"], check["says"]


def nearest(solved, point_mm) -> int:
    return int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.asarray(point_mm) * 1e-3, axis=1)))


def beam_d11(angles) -> float:
    _, _, d = abd_compliance(engine_laminate(angles))
    return float(d[0, 0])


def test_walls_that_curve_tightly_for_their_thickness_are_said_to_read_large(parts):
    """ADR-0182 amendment 12. The curved walls' check estimates how much larger the displacement reads from the tie inside walls whose
    normal turns (`facet_shell.tie_softening`): the thick twisted beam, one wall, at 12 by 2 elements (7.5 degrees between them, where
    the tie's raise is held by the turn's ceiling, amendment 15) past the 1 % mark at 1.5 % and named, at 48 by 8 within it at 0.45 %
    (3.2 % before amendment 15); the thin one passes, under 0.01 %; and a flat strip solved as a part passes with nothing to let go."""
    from test_facet_shell import twisted_beam

    one_wall = lambda solved: SimpleNamespace(wall_of=np.array(["W1"] * solved.shell.element_count))  # noqa: E731
    _, coarse = twisted_beam(12, 2, 0.32, "z")
    check = curved_walls_check(one_wall(coarse), coarse)
    assert check["name"] == CURVED_CHECK and not check["passed"] and check["walls"] == ["W1"] and check["rise"] == pytest.approx(0.0150, abs=0.0005)
    assert check["says"] == ("W1 curves tightly for its thickness, so how our shell joins rotations inside a curved wall may let this answer's "
                             "displacement read about 1.5 % larger than the part's: an estimate from the walls' curvature, which the second "
                             "solver's check measures")
    _, thick = twisted_beam(48, 8, 0.32, "z")
    check = curved_walls_check(one_wall(thick), thick)
    assert check["passed"] and check["rise"] == pytest.approx(0.0045, abs=0.0005)
    _, thin = twisted_beam(48, 8, 0.0032, "z")
    assert curved_walls_check(one_wall(thin), thin)["passed"]
    path, mapped = part(parts, "strip")
    answer = solve_on_our_shell(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W1", "E2"))),
                                element_size_mm=5.0).answer
    (flat,) = [c for c in answer["checks"] if c["name"] == CURVED_CHECK]
    assert flat["passed"] and flat["rise"] == 0.0 and flat["walls"] == [] and "(under 0.01 % estimated)" in flat["says"]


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
    # 20 mm wide, the strip is 4 elements of 5 mm across, narrower than 21: laid in 22 rows, 40 along (Section 20.10)
    assert answer["mesh"] == {"elements": 880, "nodes": 943, "element_size_mm": 5.0, "element": ELEMENT, "element_size_from": "the request",
                              "rows_across": {"W1": 22}, "quality": answer["mesh"]["quality"]}
    assert answer["mesh"]["quality"]["elements"] == 880  # the elements' shapes (ADR-0190)



@needs_gmsh
@needs_ccx
@pytest.mark.parametrize("size, below", [(10.0, (0.012, 0.026)), (5.0, (0.005, 0.017))], ids=["10 mm", "5 mm"])
def test_the_clamped_strips_lowest_ratio_is_read_at_its_root_below_calculixs_first_gauss_point(parts, size, below):
    """ADR-0182 amendment 14. The strip clamped and pushed at its end, both shells on one mesh, the wall's lowest strength ratio by
    maximum stress: ours is read at the clamped edge itself, the middle of the root, carried there from the three element middles
    behind it (`held_edge_states`); CalculiX's at its first Gauss point, a fifth of an element in, where the moment is less. Ours
    reads 1.9 % below it at 10 mm and 1.1 % at 5 mm (measured), closing as that point nears the edge; ours is steady (37.27, 37.20)."""
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W1", "E2")), criterion="max_stress")
    ours = solve_on_our_shell(path, mapped, stated, element_size_mm=size)
    theirs = solve(path, mapped, stated, model=ours.model, shell="calculix")
    (wall,), (their_wall,) = ours.answer["walls"], theirs.answer["walls"]
    x, y, _ = wall["at_mm"]
    assert wall["at_held_edge"] and x == 0.0 and abs(y - WIDTH / 2) <= size and "not_known" not in wall and wall["ply"] == 7
    assert their_wall["at_mm"][0] == pytest.approx((1 - 1 / 3**0.5) / 2 * size, abs=1e-6)
    assert below[0] < 1.0 - wall["lowest_strength_ratio"] / their_wall["lowest_strength_ratio"] < below[1]


@needs_gmsh
def test_the_clamped_strips_root_carries_the_engines_beam_moment_peaking_where_the_clamp_holds_its_bending_across(parts, monkeypatch):
    """ADR-0182 amendment 14. The engine's beam at the root: the moment across the root, M = D kappa of the state carried to each held
    side, adds up over the width to the force times the length, F L, the solve balancing it. It is not even across: the clamp holds the
    strip's bending across (kappa_y = 0), which a free edge does not, so it peaks 2.1 % above F L / b at mid-width and falls 3.1 % below
    at the sides read nearest the edges, and the lowest ratio, read at the middle, is 2.0 % below the engine's root held across (M_y = D12 / D11
    M_x): 37.27, 37.20 and 37.23 at 10, 5 and 2.5 mm against 38.00."""
    kept = {}
    reading = part_shell.read_our_answer

    def spy(*given):
        kept["given"] = given
        return reading(*given)

    monkeypatch.setattr(part_shell, "read_our_answer", spy)
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W1", "E2")), criterion="max_stress")
    answer = solve_on_our_shell(path, mapped, stated, element_size_mm=5.0).answer
    model, setup_, _, ours, loads, _, solution, _ = kept["given"]
    read, singular = held_edge_nodes(model, setup_, ours.shell, our_holds(model, setup_, ours)[1], loads.points)
    held = held_edge_states(solution, read, singular, model.wall_of)
    nodes = ours.shell.nodes
    ends = nodes[ours.shell.elements[held.element, held.side]], nodes[ours.shell.elements[held.element, (held.side + 1) % 4]]
    width = np.linalg.norm(ends[1] - ends[0], axis=1)
    moment = (held.curvature @ ours.shell.sections[0].D.T)[:, 0]  # M_x, N m / m, the strip's own axes along x
    beam = 1.0 * LENGTH * 1e-3 / (WIDTH * 1e-3)
    # 22 rows across; the two sides beside the root's corners, where the clamp meets the free edges, are not read
    assert np.all(np.abs(held.middle[:, 0]) < 1e-12) and width.sum() == pytest.approx(WIDTH * 1e-3 * 20 / 22)
    # the sides read carry F L but for the two left out, each a 22nd of the width at about 0.96 of F L / b: 1.0038 of it on average,
    # and with those two read the same way, 1.000000000 (2026-12-08)
    assert -(moment * width).sum() / (beam * width.sum()) == pytest.approx(1.0038, abs=0.0005)
    assert -moment.min() / beam == pytest.approx(1.021, abs=0.001) and -moment.max() / beam == pytest.approx(0.969, abs=0.001)
    plies = engine_laminate(CROSS_PLY)
    _, _, D = abd_matrices(plies)
    held_across = first_ply_failure(plies, Loads(Mx=-beam, My=-beam * D[0, 1] / D[0, 0]), "max_stress").strength_ratio
    (wall,) = answer["walls"]
    assert wall["lowest_strength_ratio"] / held_across == pytest.approx(0.980, abs=0.003)


def test_a_held_sides_column_that_bends_is_cut_to_the_middles_that_step_in():
    """ADR-0182 amendment 14, the guard (`held_weights`). Three middles evenly spaced carry the quadratic's weights 1.875, -1.25 and
    0.375 (sizes 3.5); the example wing's skin at 30 mm has a column whose second and third middles lie side by side, 11.96, 29.02 and
    29.15 mm in, whose quadratic weighs them 2.9, -151.9 and 150.0: it is cut to its first two, a straight line. A column whose third
    middle steps in less than the first's depth (9.33, 25.73, 34.43 mm on the wing's root rib, sizes 5.5) is cut too; one middle carries
    nothing."""
    assert held_weights(np.array([1.0, 3.0, 5.0])) == pytest.approx([1.875, -1.25, 0.375])
    assert np.abs(carried_weights(np.array([11.96, 29.02, 29.15]))).sum() > 300
    assert held_weights(np.array([11.96, 29.02, 29.15])) == pytest.approx([29.02 / 17.06, -11.96 / 17.06])
    assert len(held_weights(np.array([9.33, 25.73, 34.43]))) == 2
    assert held_weights(np.array([12.0])) is None and held_weights(np.array([12.0, 18.0])) is None


def clamped_square(tmp_path: Path, plies: list[dict], material: dict, criterion: str) -> tuple[Path, dict, dict]:
    """A flat 200 mm square part of our own clamped on its four edges under 30 kPa on side A."""
    plate = Drawn(tmp_path).write(lambda occ: occ.addRectangle(0, 0, 0, 200.0, 200.0), "plate.step")
    mapped = read_part_map(plate)
    edges = [{"wall": "W1", "edge": edge["id"]} for edge in mapped["walls"][0]["edges"]]
    stated = {"schema": "anisotropy.part-setup.v1", "materials": [{"id": "M1", **material}],
              "regions": [{"id": "R1", "name": "Plate", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                           "plies": [{"material": "M1", **ply} for ply in plies]}],
              "supports": [{"id": "S1", "on": edges, "holds": "clamped"}],
              "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 30.0, "pushes_on": "side_a"}],
              "criterion": criterion}
    return plate, mapped, stated


@needs_gmsh
@pytest.mark.parametrize("size, high", [(25.0, (0.016, 0.022)), (None, (0.0, 0.003))], ids=["25 mm", "the part flow's size"])
def test_a_square_clamped_on_its_edges_is_read_at_their_middle_as_timoshenkos_moment(tmp_path, size, high):
    """ADR-0182 amendment 14, theory Section 20.5. A 200 mm square of 2 mm, an isotropic material stated as four plies (E 70 GPa, nu
    0.3, every strength 1000 MPa, so the face stress is 1000 MPa over the ratio), clamped on its four edges under 30 kPa: the moment at
    the middle of an edge is 0.0513 q a^2 (Timoshenko and Woinowsky-Krieger, Table 35), a face stress of 92.34 MPa. Read at the edge,
    the part reads it 1.9 % high at 25 mm (8 elements a side) and 0.1 % at the part flow's size (46 a side); at the Gauss points, 12.7 %
    and 4.0 % low (measured 2026-12-08). The square's corners are not read and the lowest is not beside them."""
    E, nu = 70000.0, 0.3
    material = {"name": "Isotropic check", "E1_MPa": E, "E2_MPa": E, "G12_MPa": E / (2 * (1 + nu)), "nu12": nu,
                "strengths_MPa": {key: 1000.0 for key in ("F1t", "F1c", "F2t", "F2c", "F6")}}
    path, mapped, stated = clamped_square(tmp_path, [{"angle_degrees": a, "thickness_mm": 0.5} for a in (0, 90, 90, 0)], material,
                                          "max_stress")
    answer = solve_on_our_shell(path, mapped, stated, **({"element_size_mm": size} if size else {})).answer
    (wall,) = answer["walls"]
    edge = 6 * 0.0513 * 0.03 * 200.0**2 / 2.0**2  # MPa
    assert high[0] < 1000.0 / wall["lowest_strength_ratio"] / edge - 1 < high[1]
    assert wall["at_held_edge"] and "not_known" not in wall and min(wall["at_mm"][:2]) == 0.0
    assert abs(max(wall["at_mm"][:2]) - 100.0) < 0.06 * 200.0
    assert answer["mesh"]["elements"] == (176 if size else 2116)


@needs_gmsh
def test_a_laminated_square_clamped_on_its_edges_reads_its_lowest_there_as_bricks_through_each_ply(tmp_path):
    """ADR-0182 amendment 14. IM7/8552 [45/0/-45/90]s of 0.25 mm, the same square clamped under 30 kPa, Tsai-Hill: one quadratic brick
    through each ply, 48 by 48 graded to 0.25 mm at the edge (`tools/clamped_plate_layered_solid.py`, CalculiX 2.21, 2026-12-08), reads
    the lowest along an edge 4.9264, from the moments across it. The part flow reads 4.9380 at its default size (+0.24 %), off the
    edge's middle as the bricks do, and within 0.7 % on every mesh from 25 mm; at the Gauss points it read 6.5 % high there and 43.7 %
    at 25 mm."""
    lamina = library_material("im7-8552").lamina
    strengths = lamina.strengths
    material = {"name": "IM7/8552", "E1_MPa": lamina.E1 / 1e6, "E2_MPa": lamina.E2 / 1e6, "G12_MPa": lamina.G12 / 1e6, "nu12": lamina.nu12,
                "strengths_MPa": {key: getattr(strengths, key) / 1e6 for key in ("F1t", "F1c", "F2t", "F2c", "F6")}}
    path, mapped, stated = clamped_square(tmp_path, [{"angle_degrees": a, "thickness_mm": 0.25} for a in (45, 0, -45, 90, 90, -45, 0, 45)],
                                          material, "tsai_hill")
    (wall,) = solve_on_our_shell(path, mapped, stated).answer["walls"]
    assert wall["lowest_strength_ratio"] / 4.9264 - 1 == pytest.approx(0.0024, abs=0.002)
    (along,) = [v for v in wall["at_mm"][:2] if 0.0 < v < 200.0]  # on an edge, 20 mm off its middle as the bricks' lowest (x 79.2 mm)
    assert wall["at_held_edge"] and "not_known" not in wall and 10.0 < abs(along - 100.0) < 30.0


@needs_gmsh
def test_the_example_wings_root_meets_its_spar_where_the_stress_has_no_single_value_so_its_lowest_there_is_not_known(tmp_path):
    """ADR-0182 amendment 14. The example wing clamped at its root: where a spar meets a skin at the clamped root the stress has no
    single value and grows as the mesh is refined (the lower skin's lowest 20.41, 18.96 and 17.39 at 30 mm, 15 mm and the part flow's
    size, measured 2026-12-08). Those skins' and that spar's lowest are kept where they are, unmoved, and said not known from this model with the walls
    that meet there; the rear spar's, read away from it, is not. Every side of the root read at the edge passes the guard
    (`held_weights`), so none reads a column that bends."""
    step = tmp_path / "wing.step"
    mapped, stated = clamped_wing(step)
    walls = {wall["id"]: wall for wall in solve_on_our_shell(step, mapped, stated, element_size_mm=30.0).answer["walls"]}
    assert [walls[w]["lowest_strength_ratio"] for w in ("W1", "W2", "W3", "W4")] == pytest.approx([27.3039, 20.4141, 27.5366, 26.8692],
                                                                                                  abs=2e-4)
    assert walls["W1"]["not_known"] == walls["W2"]["not_known"] == {"is": "held joint", "walls": ["W3", "W5"]}
    assert walls["W3"]["not_known"] == {"is": "held joint", "walls": ["W2", "W5"]}
    assert "not_known" not in walls["W4"] and not any(walls[w].get("at_held_edge") for w in walls)


@needs_gmsh
def test_the_boxs_lowest_beside_its_point_force_is_not_known_and_its_root_is_read_at_the_edge(tmp_path):
    """ADR-0182 amendment 14. The rib-less box clamped at its root and pushed up at a tip corner: the front web's lowest is beside the
    point force, where the stress has no single value, kept and said not known from this model; the rear web's is read at the clamped root, 1.3 %
    below its Gauss point (23.38 against 23.68 at 7.5 mm), and the part's lowest, the lower cover's at its tip, does not move."""
    drawn = Drawn(tmp_path).write(open_box, "box.step")
    mapped = read_part_map(drawn)
    walls = {wall["id"]: wall for wall in solve_on_our_shell(drawn, mapped, box_setup(mapped)).answer["walls"]}
    assert walls["W4"]["not_known"] == {"is": "point force", "walls": []}
    assert walls["W1"]["at_held_edge"] and walls["W1"]["at_mm"][0] == 0.0
    assert walls["W1"]["lowest_strength_ratio"] == pytest.approx(23.3764, abs=2e-4)
    assert min(wall["lowest_strength_ratio"] for wall in walls.values()) == pytest.approx(5.76108, abs=2e-5)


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
    assert middle.size == 2 * len(angles) * 4 * 2 * 22  # both faces of every ply under each point of the 22 elements across two rows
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
def test_a_curved_edge_held_at_a_coarse_size_is_followed_though_its_straight_elements_fall_short_of_its_length(parts):
    """ADR-0169 amendment 16. The tube 40 mm across clamped at its end at 10.5 mm, twelve elements round: their chords add up to 1.1 %
    less than the circle, and an edge was taken as followed only when its elements' length was within 1 % of the edge's, so the
    part was refused ("could not be followed through the mesh"). The curves the edge lies along are measured by their own length."""
    path, mapped = part(parts, "tube")
    wall = mapped["walls"][0]
    root = next(e for e in wall["edges"] if abs(e["centre_mm"][0]) < 1e-6)
    assert 2 * 12 * 20 * math.sin(math.pi / 12) < 0.99 * root["length_mm"]  # the twelve chords, against the 1 % the edge had
    stated = setup(["W1"], [45, -45, 0, 90, 90, 0, -45, 45], clamped(("W1", root["id"])),
                   [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 1000.0, "pushes_on": "side_b"}])
    solved = solve_on_our_shell(path, mapped, stated, element_size_mm=10.5)
    ours_balanced(solved.answer)
    held = solved.model.mesh.nodes[np.abs(solved.model.mesh.nodes[:, 0]) < 1e-9]
    assert len(held) == 2 * 12  # the circle's corner and middle nodes


@needs_gmsh
def test_a_surface_the_kernel_leaves_unmeshed_is_refused_at_once_naming_its_wall(parts, monkeypatch):
    """ADR-0169 amendment 16. Gmsh leaves a surface whose edges it cannot keep to with no element, and says no error: the part was
    then refused later in words that named no cause, and the slower ways it meshes could run without end on such a surface. One
    meshing that leaves the stiffener's web empty (as Gmsh leaves it) is refused there, naming the web, and no other way is tried."""
    import gmsh

    generate, calls = gmsh.model.mesh.generate, []

    def leaves_the_web(dim=3):
        calls.append(dim)
        generate(dim)
        web = [(2, tag) for _, tag in gmsh.model.getEntities(2) if gmsh.model.occ.getCenterOfMass(2, tag)[2] > 1.0]
        assert web
        gmsh.model.mesh.clear(web)

    monkeypatch.setattr(gmsh.model.mesh, "generate", leaves_the_web)
    path, mapped = part(parts, "tee")
    stated = setup(["W1", "W2"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1.0), ("W2", "E3")))
    with pytest.raises(PartSolveRefused) as caught:
        solve_on_our_shell(path, mapped, stated, element_size_mm=10.0)
    assert str(caught.value) == ("The part's surfaces could not be meshed at 10 mm: the mesher could not keep to the edges of W2, at any "
                                 "way it meshes. Redraw the surface of that wall, or try another element size")
    assert calls == [2]


# ------------------------------------------------------------------------------------------------ the stress at a free edge (slice 4)

QUASI = [45, 0, -45, 90, 90, -45, 0, 45]


def plies_of(angles) -> list[Ply]:
    return [Ply(material=lamina(), angle_deg=angle, thickness_m=PLY_MM * 1e-3) for angle in angles]


def quarter_sheet(plies: list[Ply], radius: float, half: float, around: int, growth: float = 1.1) -> FacetShell:
    """A quarter of a square sheet 2 half wide with a hole of `radius` at its middle, by symmetry: `around` / 4 elements round the
    quarter of the hole, square at its edge, each ring `growth` times the one inside it out to the sheet's edge along its rays."""
    turn = np.linspace(0.0, np.pi / 2, around // 4 + 1)
    steps = [radius * (np.pi / 2) / (around // 4)]
    while sum(steps) < half - radius:
        steps.append(steps[-1] * growth)
    out = np.concatenate([[0.0], np.cumsum(steps)]) / sum(steps)
    rim = np.array([[half, half * np.tan(t)] if t <= np.pi / 4 else [half / np.tan(t), half] for t in turn])
    rim[-1] = [0.0, half]
    inner = radius * np.column_stack([np.cos(turn), np.sin(turn)])
    nodes = np.array([inner + f * (rim - inner) for f in out]).reshape(-1, 2)
    m = len(turn)
    elements = np.array([[i * m + j, (i + 1) * m + j, (i + 1) * m + j + 1, i * m + j + 1] for i in range(len(out) - 1) for j in range(m - 1)])
    return FacetShell(np.column_stack([nodes, np.zeros(len(nodes))]), elements, np.zeros(len(elements), dtype=int), (section_of(plies),),
                      np.array([1.0, 0.0, 0.0]))


def lowest_round_the_hole(plies: list[Ply], stress: float, radius: float) -> float:
    """The lowest strength ratio round a hole's edge in an infinite sheet pulled along x: Lekhnitskii's stresses at the edge
    (`tools/lekhnitskii_hole.py`) on the laminate's in-plane compliance, put through the plies by the engine, every half degree."""
    thickness = sum(ply.thickness_m for ply in plies)
    a = np.linalg.inv(abd_matrices(plies)[0]) * thickness
    lowest = np.inf
    for t in np.radians(np.arange(0.0, 90.25, 0.5)):
        sx, sy, txy = field(a, stress, radius, radius * (1 + 1e-12) * np.cos(t), radius * (1 + 1e-12) * np.sin(t))
        lowest = min(lowest, first_ply_failure(plies, Loads(Nx=sx * thickness, Ny=sy * thickness, Nxy=txy * thickness)).strength_ratio)
    return lowest


@pytest.mark.parametrize("angles, around, edge_within, gauss_high", [(QUASI, 64, 0.015, 0.03), (CROSS_PLY, 128, 0.025, 0.10)],
                         ids=["quasi-isotropic", "cross-ply"])
def test_a_hole_in_a_wide_sheet_is_read_at_its_edge_within_lekhnitskiis_closed_form(angles, around, edge_within, gauss_high):
    """A 10 mm hole in a sheet 200 mm square pulled at 100 MPa, a quarter by symmetry: the lowest strength ratio round the hole's edge,
    read at the edge (`edge_faces`), against the closed form round an infinite sheet's hole. The quasi-isotropic laminate (Kt 3.0)
    at 64 elements round reads within 1.5 % (-1.0 % measured) where its Gauss points read 3.7 % high; the cross-ply (Kt 5.5), its peak
    sharper, at 128 round within 2.5 % (+1.8 %) where its Gauss points read 11.6 % high, on the unsafe side. A finite sheet's hole,
    d / w = 0.05, adds about 0.25 %."""
    plies, stress, radius = plies_of(angles), 100e6, 5e-3
    shell = quarter_sheet(plies, radius, 0.1, around)
    nodes = shell.nodes
    held = {(k, d): 0.0 for k in range(len(nodes)) for d in (2, 3, 4)}
    held.update({(k, d): 0.0 for k in np.flatnonzero(np.abs(nodes[:, 1]) < 1e-12) for d in (1, 5)})  # the planes of symmetry
    held.update({(k, d): 0.0 for k in np.flatnonzero(np.abs(nodes[:, 0]) < 1e-12) for d in (0, 5)})
    forces = np.zeros((len(nodes), DOFS))
    pulled_edge = sorted(np.flatnonzero(np.abs(nodes[:, 0] - 0.1) < 1e-12), key=lambda k: nodes[k, 1])
    for p, q in zip(pulled_edge[:-1], pulled_edge[1:]):
        share = stress * sum(ply.thickness_m for ply in plies) * (nodes[q, 1] - nodes[p, 1]) / 2
        forces[[p, q], 0] += share
    solved = solve_facet(shell, held, forces)
    faces, node = edge_faces(solved, [plies], np.zeros(0, dtype=np.int64))  # the planes of symmetry are not supports
    on_hole = np.abs(np.linalg.norm(nodes[node, :2], axis=1) - radius) < 1e-9
    edge = facet_strength_ratios(faces, solved, [plies])[on_hole].min()
    gauss = facet_strength_ratios(facet_ply_faces(solved, [plies]), solved, [plies]).min()
    closed = lowest_round_the_hole(plies, stress, radius)
    assert edge == pytest.approx(closed, rel=edge_within)
    assert gauss > (1 + gauss_high) * closed


def test_a_web_bent_in_its_own_plane_is_read_at_its_free_edge():
    """A [+-45] web 200 mm long and 20 mm deep bent in its plane by a couple at its end, one element across its depth: at the free
    edges its plies' ratio is elasticity's pure bending within 0.8 % (+0.6 % measured, the drilling penalty's share), where the Gauss
    points, a fifth of the depth inside, read it 74 % high."""
    plies = plies_of([45, -45, 45, -45, -45, 45, -45, 45])
    length, depth, couple = 0.2, 0.02, 10.0
    nodes = np.array([(x, y, 0.0) for x in np.linspace(0.0, length, 11) for y in (-depth / 2, depth / 2)])
    elements = np.array([[2 * i, 2 * i + 2, 2 * i + 3, 2 * i + 1] for i in range(10)])
    shell = FacetShell(nodes, elements, np.zeros(10, dtype=int), (section_of(plies),), np.array([1.0, 0.0, 0.0]))
    held = {(k, d): 0.0 for k in range(len(nodes)) for d in (2, 3, 4)}
    held.update({(0, 0): 0.0, (1, 0): 0.0, (0, 1): 0.0})
    forces = np.zeros((len(nodes), DOFS))
    forces[20, 0], forces[21, 0] = -couple / depth, couple / depth  # N_x = 12 M y / h^3 on the end, consistently
    solved = solve_facet(shell, held, forces)
    faces, _ = edge_faces(solved, [plies], np.array([0, 1, 20, 21]))
    edge = facet_strength_ratios(faces, solved, [plies]).min()
    closed = min(first_ply_failure(plies, Loads(Nx=sign * 6 * couple / depth**2)).strength_ratio for sign in (1, -1))
    assert edge == pytest.approx(closed, rel=0.008)
    assert facet_strength_ratios(facet_ply_faces(solved, [plies]), solved, [plies]).min() > 1.7 * closed


def test_a_shells_free_edges_are_the_sides_no_other_element_shares():
    """Two elements side by side and a third standing on their shared side, a tee: the free edges' nodes are every node but none of
    the joint's, which three elements share."""
    elements = np.array([[0, 1, 4, 3], [1, 2, 5, 4], [1, 4, 7, 6]])
    assert free_edge_nodes(elements).tolist() == [0, 1, 2, 3, 4, 5, 6, 7]
    assert free_edge_nodes(elements[:2]).tolist() == [0, 1, 2, 3, 4, 5]


@needs_gmsh
def test_a_panels_lowest_ratio_beside_its_hole_is_read_at_the_hole_and_named(tmp_path):
    """The skin panel with a 10 and a 16 mm hole, clamped at one end and pulled at the other: its lowest ratio lies at the 16 mm hole's
    edge and the answer names it, below every Gauss point's."""
    path = Drawn(tmp_path).write(skin_panel_surface, "panel.step")
    mapped = read_part_map(path)
    edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
    stated = setup(["W1"], QUASI, clamped(("W1", edges[0]["id"])), pulled((20000, 0, 0), ("W1", edges[-1]["id"])))
    solved = solve_on_our_shell(path, mapped, stated, element_size_mm=1.0)
    ours_balanced(solved.answer)
    (wall,) = solved.answer["walls"]
    assert wall["at_free_edge"] and wall["at_hole_edge"] == "H2"
    assert np.linalg.norm(np.array(wall["at_mm"][:2]) - [150.0, 40.0]) == pytest.approx(8.0, rel=0.005)  # a side's middle, inside the arc
    assert wall["lowest_strength_ratio"] < solved.points.ratio[np.isfinite(solved.points.ratio)].min()
    largest = wall["largest_stress"]["sigma1_tension"]  # the 0 degree plies' pull peaks at a hole's edge (ADR-0198 amendment 3)
    assert largest["at_hole_edge"] in ("H1", "H2") and largest["angle_degrees"] == 0.0 and largest["value_known"]
    assert largest["MPa"] * 1e6 > solved.points.stress_12[:, 0].max()
    assert wall["lowest_face"]["strength_ratio"] == wall["lowest_strength_ratio"]

@needs_gmsh
@needs_ccx
def test_the_example_wing_on_our_shell_is_calculixs_on_the_same_mesh_and_balances_its_lift(tmp_path):
    """The product's example wing clamped at its root with 0.5 kPa of lift on its lower skin, solved by CalculiX and by our shell on
    one mesh at 30 mm, and the twin check between them (`twin_check`): every node moves as CalculiX's within 0.3 % of the largest
    movement (0.20 % measured; 0.34 % on the bilinear membrane), and away from supports, forces, joints and free edges (two elements)
    the ply faces at the same Gauss points read within 0.3 % of the largest stress at the median and 2 % at the 95th percentile, every
    one within 10 % (0.23 %, 1.1 % and 4.5 % measured; 0.22 %, 1.1 % and 6.2 % with the element's own curvature). At the clamped root
    and where walls meet the two shells differ more, both changing with the mesh; that is where the twin check does not look."""
    step = tmp_path / "wing.step"
    mapped, stated = clamped_wing(step)
    ours = solve_on_our_shell(step, mapped, stated, element_size_mm=30.0)
    ours_balanced(ours.answer)
    assert ours.answer["loads"][0]["force_N"][2] == pytest.approx(422.75, abs=0.01)
    twin = second_solver_check(ours, step, mapped, stated)  # CalculiX on our mesh, as the job runs it (ADR-0182 amendment 4)
    assert twin["passed"], twin["says"]
    assert twin["displacement"] < 0.003 and twin["stress_median"] < 0.003 and twin["stress_95th"] < 0.02 and twin["stress_largest"] < 0.1
    assert twin["elements_away"] == 240 and twin["says"].startswith("on the same mesh this answer's displacements are within 0.20 % of a ")
    # the ribs, bent over their 47 mm depth, store 17 % of their bending energy in shear through the thickness (amendment 7)
    assert twin["thick"] == ["W6", "W7", "W8"] and "; and W6, W7 and W8 are thick for a shell: the shear through their thickness stores " \
        in twin["not_compared"]


@needs_gmsh
@needs_ccx
def test_a_wall_thick_for_a_shell_is_not_compared_with_the_second_solver(tmp_path):
    """ADR-0182 amendment 7. A [0/90/0/90]s IM7/8552 plate clamped on its four edges under a pressure, 20 elements of the size across
    and so laid 22 across (Section 20.10): 100
    thicknesses across it stores 2 % of its bending energy in shear through the thickness, and the second solver agrees with it (0.89 %
    and 0.90 % measured); 10 across it stores 178 %, our shell bends 13.8 % more than the second solver's one brick through the laminate,
    and the twin says it is thick for a shell and compares nothing, so the difference is never read as a fault of the answer."""
    drawn, thickness, found = Drawn(tmp_path), len(CROSS_PLY) * PLY_MM, {}
    for across in (100, 10):
        side = round(across * thickness, 3)
        path = drawn.write(lambda occ, side=side: occ.addRectangle(0, 0, 0, side, side), f"plate-{across}.step")
        mapped = read_part_map(path)
        stated = setup(["W1"], CROSS_PLY, clamped(*[("W1", edge["id"]) for edge in mapped["walls"][0]["edges"]]),
                       [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 100.0, "pushes_on": "side_a"}])
        ours = solve(path, mapped, stated, element_size_mm=round(side / 20, 4))
        found[across] = (ours, second_solver_check(ours, path, mapped, stated), (path, mapped, stated))
    thin, twin, _ = found[100]
    assert thin.shear_share == pytest.approx(0.0197, abs=0.001) and twin["passed"] and twin["thick"] == [] and twin["displacement"] < 0.01
    thick, twin, (path, mapped, stated) = found[10]
    assert thick.shear_share == pytest.approx(1.79, abs=0.02) and thick.wall_shear_shares == {"W1": thick.shear_share}
    assert twin["run"] is False and not twin["passed"] and twin["thick"] == ["W1"]
    assert twin["says"] == ("a second solver could not check this answer: W1 is thick for a shell: the shear through its thickness stores 178 % "
                            "of its bending energy, where the second solver's shell is stiffer through the thickness than the shell theory "
                            "this answer uses, so the two differ there by design")
    theirs = solve(path, mapped, stated, model=thick.model, shell="calculix")
    assert np.abs(thick.displacements).max() / np.abs(theirs.displacements).max() == pytest.approx(1.138, abs=0.005)


@needs_gmsh
def test_a_strip_laid_in_rows_is_counted_by_its_rows_across_where_the_mesh_check_reads_its_depth(tmp_path):
    """A [0/90]s strip 120 by 40 mm, clamped at one end and pulled at the other, at 10 mm: 4 elements of the size across, so laid in 22
    rows (Section 20.10). Its lowest strength ratio lies at a corner of the clamp, where the element nearest it is 1.8 mm across; the
    widest circle there is 1.5 elements of the size deep, but 4 of its rows' length across, and the mesh check passes (counted in the
    size, it named the strip too narrow there)."""
    drawn = Drawn(tmp_path).write(lambda occ: occ.addRectangle(0, 0, 0, 120, 40), "strip.step")
    mapped = read_part_map(drawn)
    (wall,) = mapped["walls"]
    ends = sorted(wall["edges"], key=lambda edge: edge["centre_mm"][0])
    stated = setup([wall["id"]], [0, 90, 90, 0], clamped((wall["id"], ends[0]["id"])), pulled((1000.0, 0, 0), (wall["id"], ends[-1]["id"])))
    solved = solve(drawn, mapped, stated, element_size_mm=10.0, shell="ours")
    assert solved.answer["mesh"]["elements"] == 12 * 22 and solved.answer["mesh"]["rows_across"] == {wall["id"]: 22}
    (lowest,) = solved.answer["walls"]
    assert lowest["at_mm"][0] < 10.0 and min(lowest["at_mm"][1], 40.0 - lowest["at_mm"][1]) < 2.0  # beside the clamp, at its corner
    assert part_solve.wall_depth(solved.model, wall["id"], lowest["at_mm"], 40.0) < 20.0  # under 2 elements of the size
    assert next(check for check in solved.answer["checks"] if check["name"] == MESH_CHECK)["passed"]


def open_box(occ, length=400.0, chord=150.0, depth=30.0) -> None:
    """A box beam with no ribs, open at both ends: two covers 150 mm across and two webs 30 mm deep, 400 mm long."""
    import gmsh

    body = occ.addBox(0, 0, 0, length, chord, depth)
    occ.remove([(3, body)])
    occ.synchronize()
    ends = [(2, s) for _, s in gmsh.model.getEntities(2) if min(abs(occ.getCenterOfMass(2, s)[0]), abs(occ.getCenterOfMass(2, s)[0] - length)) < 1e-6]
    occ.remove(ends, recursive=True)


UNBALANCED = [30, 90, 30, 45, 90, 45, 90, 90, 45, 90, 45, 30, 90, 30]  # covers whose +30 and +45 plies have no -30 and -45 to match


@needs_gmsh
@needs_ccx
def test_a_box_with_no_ribs_twisted_by_its_coupled_covers_racks_and_our_shell_lays_its_narrow_walls_in_rows(tmp_path, monkeypatch):
    """A rib-less box with unbalanced covers, clamped at its root and pushed up at one tip corner, twists, and its covers shear opposite
    ways, so its section racks; the walls bending across their span resist that, as a portal frame (Section 20.10). At the default size
    (7.5 mm, 4 elements down the webs) our shell reads the twist 6.2 % below CalculiX's; with every narrow wall laid in rows across it
    (`narrow_floor`, 22 rows: 21 made even, ADR-0182 amendment 9) 1.8 % below. The rest falls as the whole mesh is refined (1.1 % at
    5 mm and 32 rows, 0.7 % at 3.33 mm and 48), slowly (Section 20.11): what remains is a difference between the two models, open until a
    solid model decides. CalculiX's own mesh is not laid in rows, and reads the twist as on ours within 0.1 %."""
    drawn = Drawn(tmp_path).write(open_box, "box.step")
    mapped = read_part_map(drawn)
    role = {}
    for wall in mapped["walls"]:
        x, y, z = wall["centre_mm"]
        role["lower" if abs(z) < 1e-6 else "upper" if abs(z - 30.0) < 1e-6 else "rear" if abs(y) < 1e-6 else "front"] = wall["id"]
    root = [{"wall": wall["id"], "edge": edge["id"]} for wall in mapped["walls"] for edge in wall["edges"] if abs(edge["centre_mm"][0]) < 1e-6]
    stated = setup([role["upper"], role["lower"]], UNBALANCED, [{"id": "S1", "on": root, "holds": "clamped"}],
                   [{"id": "L1", "is": "point force", "wall": role["lower"], "at_mm": [395.0, 150.0, 0.0], "force_N": [0.0, 0.0, 100.0]}])
    stated["regions"].append({"id": "R2", "name": "Webs", "walls": [role["rear"], role["front"]], "zero_degrees": [1, 0, 0],
                              "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in (45, -45, -45, 45)]})

    def twist(solved) -> float:
        nodes = solved.model.mesh.nodes[: len(solved.displacements)]
        tip = lambda y: solved.displacements[int(np.argmin(np.linalg.norm(nodes - np.array([0.4, y, 0.03]), axis=1))), 2]  # noqa: E731
        return float(tip(0.15) - tip(0.0)) / 0.15

    laid = solve(drawn, mapped, stated, shell="ours")
    assert laid.model.laid_across == laid.answer["mesh"]["rows_across"] == {role[name]: 22 for name in ("upper", "lower", "rear", "front")}
    twin = solve(drawn, mapped, stated, shell="calculix")
    assert twin.model.laid_across == {} and len(twin.model.mesh.elements) < len(laid.model.mesh.elements)
    monkeypatch.setattr(part_solve, "ACROSS_OURS", 0)
    plain = solve(drawn, mapped, stated, shell="ours")
    assert plain.model.laid_across == {} and "rows_across" not in plain.answer["mesh"]
    assert len(plain.model.mesh.elements) == len(twin.model.mesh.elements)
    assert -0.07 < twist(plain) / twist(twin) - 1 < -0.05
    assert -0.02 < twist(laid) / twist(twin) - 1 < 0.0


def box_setup(mapped: dict) -> dict:
    """The rib-less box's setup: [UNBALANCED] covers and [45/-45]s webs, clamped at its root, pushed up 100 N at a tip corner."""
    role = {}
    for wall in mapped["walls"]:
        x, y, z = wall["centre_mm"]
        role["lower" if abs(z) < 1e-6 else "upper" if abs(z - 30.0) < 1e-6 else "rear" if abs(y) < 1e-6 else "front"] = wall["id"]
    root = [{"wall": wall["id"], "edge": edge["id"]} for wall in mapped["walls"] for edge in wall["edges"] if abs(edge["centre_mm"][0]) < 1e-6]
    stated = setup([role["upper"], role["lower"]], UNBALANCED, [{"id": "S1", "on": root, "holds": "clamped"}],
                   [{"id": "L1", "is": "point force", "wall": role["lower"], "at_mm": [395.0, 150.0, 0.0], "force_N": [0.0, 0.0, 100.0]}])
    stated["regions"].append({"id": "R2", "name": "Webs", "walls": [role["rear"], role["front"]], "zero_degrees": [1, 0, 0],
                              "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in (45, -45, -45, 45)]})
    return stated


@needs_gmsh
def test_the_box_s_displacement_settles_with_its_folds_held_and_a_plates_too(tmp_path):
    """ADR-0182 amendments 10 and 11, Sections 19.3 and 20.11. Refined whole, the element size and the rows across its narrow walls
    together, the box's largest displacement away from the point force moves 0.24 % and 0.12 % a step, at order 1.6, an error left of
    0.41 %: settled, since beside its folds the tie keeps its grip as the elements shrink; with the penalty per area there it closed at
    order 0.45 and its corners' check moved it 0.68 %. Solved again with the penalty per area as on the first mesh, its finest moves by
    less than 0.01 %. Pinned under a pressure, a plate of our own, which has no fold, settles within the same study, the corners' check
    moving it by nothing."""
    drawn = Drawn(tmp_path).write(open_box, "box.step")
    mapped = read_part_map(drawn)
    solved = part_settle.settle(drawn, mapped, box_setup(mapped), most_elements=30_000)
    (check,) = [c for c in solved.answer["checks"] if c["name"] == part_settle.DISPLACEMENT_CHECK]
    assert [(m["size_mm"], m["rows"]) for m in check["meshes"]] == [(7.5, 22), (5.0, 32), (3.33333, 48)]
    largest = [m["largest_mm"] for m in check["meshes"]]
    assert [round(100 * (b / a - 1), 2) for a, b in zip(largest, largest[1:])] == [0.24, 0.12]
    assert check["passed"] and 1.5 < check["order"] < 1.7 and 0.003 < check["left"] < 0.005 and not check["rough"], check["says"]
    assert check["corners"]["passed"] and check["corners"]["moved"] < 1e-3
    assert check["clear_mm"] == 15.0 and solved.model.element_size_mm == 3.33333
    plate = Drawn(tmp_path).write(lambda occ: occ.addRectangle(0, 0, 0, SIDE, SIDE), "plate.step")
    pinned = read_part_map(plate)
    edges = [{"wall": "W1", "edge": edge["id"]} for edge in pinned["walls"][0]["edges"]]
    stated = setup(["W1"], CROSS_PLY, [{"id": "S1", "on": edges, "holds": "pinned"}],
                   [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 10.0, "pushes_on": "side_a"}])
    (check,) = [c for c in part_settle.settle(plate, pinned, stated, most_elements=30_000).answer["checks"]
                if c["name"] == part_settle.DISPLACEMENT_CHECK]
    assert check["passed"] and len(check["meshes"]) == 3, check["says"]
    assert check["corners"]["passed"] and check["corners"]["moved"] < 1e-9


@needs_gmsh
@pytest.mark.parametrize("asked", [[], ["--shell", "ours"]], ids=["the part flow's shell", "ours asked for"])
def test_the_studio_tools_part_solve_solves_on_our_shell_and_needs_no_calculix(parts, tmp_path, asked):
    """Since the switch the part flow answers a part with no hole from our shell (ADR-0182 amendment 4), with no CalculiX on the path."""
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    request = tmp_path / "request.json"
    (tmp_path / "strip.step").write_bytes(path.read_bytes())
    request.write_text(json.dumps({"step": "strip.step", "part_map": mapped, "setup": stated, "element_size_mm": 10.0}), encoding="utf-8")
    out = tmp_path / "out"
    alone = {key: value for key, value in os.environ.items() if key != "ANISOTROPY_CCX"}
    alone["PATH"] = str(Path(sys.executable).parent)  # no ccx on the path: our shell needs none
    done = subprocess.run([sys.executable, str(STUDIO), "part-solve", str(request), "--out", str(out), *asked],
                          capture_output=True, text=True, timeout=180, env=alone)
    assert done.returncode == 0, done.stderr
    answer = json.loads((out / "part-result.json").read_text(encoding="utf-8"))
    ours_balanced(answer)
    assert answer["solver"]["name"] == SOLVER and answer["supports"][0]["force_N"] == pytest.approx([0, 0, -1], abs=1e-12)


@needs_gmsh
def test_the_switch_answers_every_part_from_our_shell_a_part_with_a_hole_too(parts, tmp_path):
    """The switch (`part_solve.SHELL`, ADR-0182 amendment 4): our shell answers every part, and since amendment 8 a part with a hole
    too, its rings round a hole refined until the answer settles (`part_hole_study`); a solve may name its shell."""
    assert SHELL == "ours"
    for name in ("strip", "plate", "tee", "tube"):
        assert answering_shell(parts[name][1]) == "ours", name
    panel = read_part_map(Drawn(tmp_path).write(skin_panel_surface, "panel.step"))
    assert [hole["id"] for hole in panel["walls"][0]["holes"]] == ["H1", "H2"] and answering_shell(panel) == "ours"
    path, mapped = part(parts, "strip")
    with pytest.raises(ValueError, match="No shell 'abaqus'"):
        solve(path, mapped, setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2"))), shell="abaqus")


@needs_gmsh
def test_a_twin_calculix_cannot_solve_here_is_said_with_why_and_the_answer_stands(parts, tmp_path):
    """The job's twin (`second_solver_check`) where CalculiX is not installed: not run, said in words that name no tool or folder, never
    as a pass; and where the mesh has more elements than CalculiX takes here."""
    path, mapped = part(parts, "strip")
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 1), ("W1", "E2")))
    ours = solve(path, mapped, stated, element_size_mm=10.0)
    assert ours.answer["solver"]["name"] == SOLVER
    missing = second_solver_check(ours, path, mapped, stated, ccx=str(tmp_path / "no-ccx-here"))
    assert missing == {"name": "twin", "passed": False, "run": False, "why": "it is not installed where this ran",
                       "says": "a second solver could not check this answer: it is not installed where this ran"}
    assert second_solver_check(ours, path, mapped, stated, most_elements=10)["says"] == (
        "a second solver could not check this answer: the mesh has more elements than it takes here")


@needs_gmsh
@needs_ccx
def test_the_studio_tools_twin_solves_one_mesh_on_both_and_writes_the_twin_check(parts, tmp_path):
    """`part-solve --shell twin` on the plate pinned on its edges under a pressure, at 10 mm: part-result.json is our shell's answer with
    the twin check last among its checks, as the job writes it (ADR-0182 amendment 4), and twin.json holds the check, which passes,
    and CalculiX's answer on the same mesh."""
    path, mapped = part(parts, "plate")
    edges = [("W1", e["id"]) for e in mapped["walls"][0]["edges"]]
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 3.0, "pushes_on": "side_a"}]
    stated = setup(["W1"], CROSS_PLY, clamped(*edges, holds="pinned"), loads)
    request = tmp_path / "request.json"
    (tmp_path / "plate.step").write_bytes(path.read_bytes())
    request.write_text(json.dumps({"step": "plate.step", "part_map": mapped, "setup": stated, "element_size_mm": 10.0}), encoding="utf-8")
    out = tmp_path / "out"
    done = subprocess.run([sys.executable, str(STUDIO), "part-solve", str(request), "--out", str(out), "--shell", "twin"],
                          capture_output=True, text=True, timeout=300)
    assert done.returncode == 0, done.stderr
    answer = json.loads((out / "part-result.json").read_text(encoding="utf-8"))
    assert answer["state"] == "solved" and answer["solver"]["name"] == SOLVER
    *checks, check = answer["checks"]
    ours_balanced({**answer, "checks": checks})
    twin = json.loads((out / "twin.json").read_text(encoding="utf-8"))
    assert twin["check"] == check and check["name"] == "twin" and check["passed"], check["says"]
    assert check["elements_away"] == 256 and "CalculiX" not in check["says"] + check["not_compared"]
    assert twin["theirs"]["solver"]["name"] == "CalculiX"
    assert [twin["theirs"]["mesh"][key] for key in ("elements", "element_size_mm")] == [answer["mesh"][key] for key in ("elements", "element_size_mm")]


# --- a hole's edge on our shell (ADR-0182 amendment 8) -----------------------------------------------------------------------------

ANGLED = [0, 45, 0, -45, -45, 0, 45, 0]  # [0/45/0/-45]s: Lekhnitskii's peak 3.502 pulled along its 0 plies, 3.6354 at 24 degrees


def with_plies(stated: dict, angles) -> dict:
    changed = copy.deepcopy(stated)
    changed["regions"][0]["plies"] = [{"material": MATERIAL, "angle_degrees": float(a), "thickness_mm": PLY_MM} for a in angles]
    return changed


def corners_at_holes(monkeypatch, *args, **kwargs) -> tuple:
    """A solve on our shell, and the lowest ratio its corners' own strain (`edge_faces`) reads at its holes' nodes."""
    kept = {}
    reading = part_shell.read_our_answer

    def spy(*given):
        kept["given"] = given
        return reading(*given)

    monkeypatch.setattr(part_shell, "read_our_answer", spy)
    solved = solve(*args, shell="ours", **kwargs)
    model, setup_, _, ours, _, _, solution, _ = kept["given"]
    faces, node = edge_faces(solution, ours.plies, np.zeros(0, dtype=np.int64))
    on = np.array([hole is not None for hole in hole_of(model, ours.shell.nodes, node, faces.element)], dtype=bool)
    return solved, float(facet_strength_ratios(faces, solution, ours.plies, setup_.criterion)[on].min())


@needs_gmsh
def test_our_shell_reads_a_holes_edge_from_the_sides_along_it_and_its_rings_settle_on_lekhnitskiis_closed_form(open_hole, monkeypatch):  # noqa: F811
    """ADR-0182 amendment 8. [0/45/0/-45]s on the open-hole plate of our own, pulled in its plane at 100 MPa: at 64 elements round the
    hole the corners' own strain reads the lowest ratio 4.1 % above Lekhnitskii's closed form, and closes on it at first order as the
    ring is refined; the sides along the hole, each read from its own stretch with no force across the edge, read it 1.0 % above. The
    study refines the ring until the answer settles, at 144 round, within 0.5 % of the closed form."""
    path, mapped, quasi = open_hole
    stated = with_plies(quasi, ANGLED)
    reference = lekhnitskii_lowest(ANGLED, 100e6)
    one, corners = corners_at_holes(monkeypatch, path, mapped, stated)
    (wall,) = one.answer["walls"]
    assert one.answer["mesh"]["element"] == ELEMENT and [hole["elements"] for hole in one.model.holes] == [ROUND_A_HOLE]
    assert wall["at_hole_edge"] == "H1"
    assert corners / reference > 1.03
    assert 1.0 < wall["lowest_strength_ratio"] / reference < 1.015
    monkeypatch.undo()
    solved = part_hole_study.settle(path, mapped, stated, most_elements=30_000)
    check = solved.answer["checks"][-1]
    assert check["name"] == HOLE_CHECK and check["settled"], check["says"]
    assert solved.answer["walls"][0]["lowest_strength_ratio"] / reference == pytest.approx(1.0, abs=0.005)
    assert check["series"][-1]["round"] == solved.model.round_a_hole and solved.answer["mesh"]["element"] == ELEMENT


@needs_gmsh
def test_a_holed_plate_bent_by_a_pressure_is_read_at_its_hole_from_the_sides_and_the_corners_read_it_far_high(tmp_path, monkeypatch):
    """ADR-0182 amendment 8. The open-hole plate pinned at both ends under a pressure, its hole at mid-span where the moment is largest:
    at 64 round the corners' own strain and curvature read [0/90]2s's lowest ratio at the hole 24 % above the refined answer, the
    sides along it 4.9 %, and at 216 round the two agree within 0.5 %: the sides close at second order, the corners at first."""
    path = Drawn(tmp_path).write(open_hole_plate, "open-hole.step")
    mapped = read_part_map(path)
    edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
    stated = setup(["W1"], CROSS_PLY, clamped(("W1", edges[0]["id"]), ("W1", edges[-1]["id"]), holds="pinned"),
                   [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 1.0, "pushes_on": "side_a"}])
    coarse, coarse_corners = corners_at_holes(monkeypatch, path, mapped, stated)
    fine, fine_corners = corners_at_holes(monkeypatch, path, mapped, stated, round_a_hole=216)
    sides = [solved.answer["walls"][0]["lowest_strength_ratio"] for solved in (coarse, fine)]
    assert coarse.answer["walls"][0]["at_hole_edge"] == fine.answer["walls"][0]["at_hole_edge"] == "H1"
    assert coarse_corners / sides[1] > 1.15 and sides[0] / sides[1] < 1.07
    assert fine_corners / sides[1] - 1.0 > 0.01 and abs(sides[1] / fine_corners - 1.0) < 0.05


@needs_gmsh
def test_one_mesh_of_our_shell_is_trusted_at_a_hole_only_for_a_laminate_within_the_peak_it_is_measured_for(open_hole):  # noqa: F811  the fixture
    """ADR-0182 amendment 8. One mesh of our shell, 64 round, reads a hole's edge within 1 % for a laminate whose sharpest peak is
    within 3.4538 (`PEAK_MEASURED`): the quasi-isotropic plate's check passes; [0/45/0/-45]s, 3.6354 pulled 24 degrees off its 0 plies,
    is past it, so its strength ratio is not known from this mesh. The study replaces the check with its own."""
    path, mapped, quasi = open_hole
    assert PEAK_MEASURED == 3.4538
    checks = {name: {c["name"]: c for c in solve(path, mapped, stated, shell="ours").answer["checks"]}[HOLE_CHECK]
              for name, stated in (("quasi", quasi), ("angled", with_plies(quasi, ANGLED)))}
    assert checks["quasi"]["passed"] and checks["quasi"]["measured_to"] == PEAK_MEASURED
    assert not checks["angled"]["passed"] and checks["angled"]["walls"] == ["W1"]
    assert "past the 3.454 that 64 elements round a hole are measured to read within 1 %" in checks["angled"]["says"]
