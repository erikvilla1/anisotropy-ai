"""A part's mesh study (ADR-0189, slice F2b of the FEA agent): the part solved on three meshes, each finer everywhere by one factor,
and each number's series judged by the coupon's rule. The logic is held on stand-ins for the solve whose numbers are known forms of
the element size; the real study on the skin panel last, through CalculiX."""

from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from anisotropy_fea import hole_study, part_mesh_study
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_solve import ROUND_A_HOLE, PartSolveRefused, PartTooLarge

PART_MAP = {"walls": [{"id": "W1", "area_mm2": 200.0 * 80.0 - math.pi * 25.0, "drawn_as": "mid-surface",
                       "holes": [{"id": "H1", "is": "round", "diameter_mm": 10.0}]}]}
SIZE = 2.8


def stand_in(ratio_at, displacement_at, refuse_below=None, elements_at=lambda h: int(16000 / h**2), solver="CalculiX", element="S8R",
             probes_at=None, checks=(), across=None):
    """A solve whose lowest ratio and largest displacement at element size h are `ratio_at(h)` and `displacement_at(h)`, listing each
    size and count round a hole it is asked for."""
    asked = []

    def solve_at(step, part_map, setup, size=None, workdir=None, ccx=None, most_elements=None, on_stage=None, round_a_hole=None,
                 size_rule=None, **rows):
        h = SIZE if size is None else size
        n = ROUND_A_HOLE if round_a_hole is None else round_a_hole
        asked.append((round(h, 4), n, *([rows.get("across", across)] if across else [])))
        if refuse_below is not None and h < refuse_below:
            raise PartSolveRefused("The part's surfaces could not be meshed with well-shaped quadrilaterals of 1.24 mm: try another element size")
        elements = elements_at(h)
        if most_elements is not None and elements > most_elements:
            raise PartTooLarge(f"At {h:g} mm the part's surfaces take {elements:,} elements", elements)
        model = SimpleNamespace(holes=[{"wall": "W1", "hole": "H1", "elements": n}], element_size_mm=h, size_rule="the rule's",
                                round_a_hole=n, across=rows.get("across", across or 0))
        answer = {"mesh": {"element": element, "elements": elements}, "solver": {"name": solver}, "walls": [{"id": "W1", "lowest_strength_ratio": ratio_at(h)}],
                  "displacement": {"largest_mm": displacement_at(h)}, "seconds": 1.0, "checks": list(checks),
                  **({"probes": probes_at(h)} if probes_at else {})}
        plies = (SimpleNamespace(thickness_m=0.18288e-3),) * 8
        setup_read = SimpleNamespace(regions=[SimpleNamespace(walls=("W1",), plies=plies, thickness_m=8 * 0.18288e-3)])
        return SimpleNamespace(model=model, answer=answer, setup=setup_read)

    return solve_at, asked


def test_a_part_whose_numbers_close_at_the_elements_order_is_solved_on_three_meshes_and_said_settled():
    """2 + 0.001 h^2 and 0.5 + 0.0001 h^2: second order, as the elements close; each mesh's size is the last over 1.5 and its rings
    1.5 times as many, and both numbers settle, their order 2 and the error left under the mark."""
    solve_at, asked = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5 + 0.0001 * h**2)
    stages = []
    last, found = part_mesh_study.study("part.step", PART_MAP, {}, on_stage=stages.append, solve_at=solve_at)
    assert asked == [(2.8, 64), (round(2.8 / 1.5, 4), 96), (round(2.8 / 1.5**2, 4), 144)]  # the stand-in rounds what it is asked
    assert stages == [part_mesh_study.STUDY_STAGE] and last.model.round_a_hole == 144
    assert found["schema"] == part_mesh_study.SCHEMA and found["settled"] and not found["at_the_limit"] and found["refused"] is None
    assert [n["name"] for n in found["numbers"]] == ["lowest strength ratio", "largest displacement"]
    for number in found["numbers"]:
        assert number["settled"] and not number["singular"] and number["left"] < hole_study.SETTLED
        assert number["estimate"]["order"] == pytest.approx(2.0, abs=1e-6)
    assert [m["elements_round"] for m in found["meshes"]] == [64, 96, 144]
    assert found["says"].startswith("Solved on 3 meshes, the elements 2.8, 1.867 and 1.244 mm (")
    assert "The lowest strength ratio read 2.008, 2.003 and" not in found["says"]  # numbers are listed with commas
    assert "The lowest strength ratio read 2.008, 2.003, 2.002 and has settled: the error left in the last is estimated at " in found["says"]


def test_a_strength_ratio_falling_as_a_singular_points_stress_grows_is_said_not_settling_while_the_displacement_settles():
    """At a point force the stress grows as h^-0.5, so the ratio falls as h^0.5: its steps shrink at order 0.5, under the slow order,
    and the study says it is not settling as a singular point's value, where the displacement beside it settles."""
    solve_at, _ = stand_in(lambda h: 2.0 * h**0.5, lambda h: 0.5 + 0.0001 * h**2)
    _, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    ratio, displacement = found["numbers"]
    assert ratio["singular"] and not ratio["settled"] and ratio["estimate"]["order"] == pytest.approx(0.5, abs=1e-3)
    assert displacement["settled"] and not found["settled"]
    assert "is not settling: it keeps moving as a value at a singular point does, where the mesh decides the value, not the part." \
        in found["says"]


def test_steps_that_grow_as_the_mesh_shrinks_are_said_not_settling():
    solve_at, _ = stand_in(lambda h: 1.0 / (1.0 + 1.0 / h**3), lambda h: 0.5)
    _, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    ratio, displacement = found["numbers"]
    steps = [abs(b - a) for a, b in zip(ratio["values"], ratio["values"][1:])]
    assert steps[1] > steps[0] and ratio["singular"] and not ratio["settled"]
    assert displacement["settled"] and displacement["left"] == 0.0  # a number the mesh does not move has settled


def test_a_study_whose_next_mesh_passes_the_ceiling_stops_and_estimates_nothing():
    """At 4,000 elements the panel's second mesh (about 4,600) does not fit: one mesh solved, nothing estimated, and the ceiling said."""
    solve_at, asked = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5, elements_at=lambda h: int(16000 / h**2))
    last, found = part_mesh_study.study("part.step", PART_MAP, {}, most_elements=4000, solve_at=solve_at)
    assert len(asked) == 1 and found["at_the_limit"] and not found["settled"] and len(found["meshes"]) == 1
    assert all(n["estimate"] is None for n in found["numbers"])
    assert "too few meshes to estimate what is left" in found["says"]
    assert f"A finer mesh would pass the {found['most']:,} elements a solve here may hold." in found["says"]


def test_a_part_that_cannot_be_meshed_finer_stops_there_in_the_meshers_words():
    solve_at, asked = stand_in(lambda h: 2.0, lambda h: 0.5, refuse_below=1.5)
    _, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    assert len(asked) == 3 and len(found["meshes"]) == 2 and found["refused"].startswith("The part's surfaces could not be meshed")
    assert "A finer mesh could not be made: The part's surfaces could not be meshed" in found["says"]


def test_finest_elements_smaller_than_the_laminate_on_calculixs_shells_are_said_to_move_the_answer_too():
    """The stand-in's 1.46 mm laminate is thicker than the third mesh's 1.24 mm elements: on CalculiX's expanded shells (S8R) the study
    says part of the change may be the shells'. On our own shell, or on a flat sheet solved as one layer in its plane (CPS8R), it does
    not."""
    for solver, element, differ in (("CalculiX", "S8R", True), ("Anisotropy shell", "S8R", False), ("CalculiX", "CPS8R", False)):
        solve_at, _ = stand_in(lambda h: 2.0, lambda h: 0.5, solver=solver, element=element)
        _, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
        assert found["shells_may_differ"] is differ and ("smaller than the thickest laminate (1.46 mm)" in found["says"]) is differ


def test_a_part_whose_narrow_walls_are_laid_in_rows_is_studied_with_the_rows_finer_by_the_same_factor():
    """ADR-0189 amendment 3. A narrow wall on our shell is laid in rows across its narrowest span (`part_solve.ACROSS_OURS`), which a
    smaller size alone does not change: each mesh of the study is asked for the first's rows times the ratio, as it is asked for the
    first's elements round a hole times it, so the mesh is finer everywhere."""
    solve_at, asked = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5 + 0.0001 * h**2, across=21, element="MITC4", solver="ours")
    strip = {"walls": [{"id": "W1", "area_mm2": 200.0 * 40.0, "size_mm": [200.0, 40.0], "drawn_as": "mid-surface", "holes": [],
                        "edges": [{"id": f"E{k}"} for k in range(1, 5)]}]}
    part_mesh_study.study("part.step", strip, {}, solve_at=solve_at)
    assert [rows for _, _, rows in asked] == [21, 32, 47]


needs_gmsh = pytest.mark.skipif(gmsh_available() is None, reason="needs Gmsh")


@needs_gmsh
def test_a_point_beside_a_clamped_edge_is_never_said_closer_than_the_study_starting_coarse_can_say(tmp_path):
    """ADR-0189 amendment 3. A made-up cross-ply plate 120 by 40 mm, clamped on all four edges under 20 kPa, laid at 20 mm in rows
    across its 40 mm width; a point 1.5 mm inside the middle of a long edge, in the first row, and one at the middle. The study
    refined the size along the plate and kept the rows across it, so the point beside the edge read 0.000387, 0.000377 and
    0.000375 mm, 6 % above the same model's 0.625 mm answer, with 1.3 % of error said to be left (and the Verification agent's
    plate of 2026-12-11 read 84 % high, said settled within 0.41 %). With the rows finer by the same factor, the error each value
    states left holds what is left against the fine answer."""
    from test_plate_step import Drawn

    from anisotropy_fea.part_map import read_part_map
    from anisotropy_fea.part_solve import solve

    path = Drawn(tmp_path).write(lambda occ: occ.addRectangle(0, 0, 0, 40.0, 120.0), "plate.step")
    mapped = read_part_map(path)
    stated = {"schema": "anisotropy.part-setup.v1",
              "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [0, 1, 0],
                           "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in [0, 90, 0, 90, 90, 0, 90, 0]]}],
              "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": e["id"]} for e in mapped["walls"][0]["edges"]], "holds": "clamped"}],
              "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 20.0, "pushes_on": "side_a"}],
              "probes": [{"id": "P1", "wall": "W1", "at_mm": [1.5, 60.0, 0.0]}, {"id": "P2", "wall": "W1", "at_mm": [20.0, 60.0, 0.0]}]}
    _, found = part_mesh_study.study(path, mapped, stated, element_size_mm=20.0)
    meshes = found["meshes"]
    assert all(b["elements"] > 2.0 * a["elements"] for a, b in zip(meshes, meshes[1:]))  # finer both ways, about 1.5 squared a step
    fine = {probe["id"]: math.hypot(*probe["displacement_mm"]) for probe in solve(path, mapped, stated, element_size_mm=0.625).answer["probes"]}
    for number in found["read"]:
        point = number["name"].split()[2]
        missed = abs(number["values"][-1] / fine[point] - 1.0)
        assert number["left"] is not None and missed < number["left"], (number["says"], fine[point])
        assert not number["settled"] or missed < hole_study.SETTLED


@pytest.mark.skipif(gmsh_available() is None or find_ccx() is None, reason="needs Gmsh and CalculiX")
def test_the_skin_panel_pulled_along_its_length_settles_its_displacement_on_three_real_meshes(tmp_path):
    """The skin panel, clamped at x = 0 and pulled 2000 N at x = 200, solved by the real solve at 2.8, 1.87 and 1.24 mm with 64, 96
    and 144 elements round each hole: the meshes hold more elements each time, and the largest displacement, an average over the
    panel, settles."""
    from part_library import skin_panel_surface
    from test_plate_step import Drawn

    from anisotropy_fea.part_map import read_part_map

    path = Drawn(tmp_path).write(skin_panel_surface, "panel.step")
    mapped = read_part_map(path)
    edges = sorted(mapped["walls"][0]["edges"], key=lambda edge: edge["centre_mm"][0])
    stated = {"schema": "anisotropy.part-setup.v1",
              "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                           "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in [0, 90, 0, 90, 90, 0, 90, 0]]}],
              "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edges[0]["id"]}], "holds": "clamped"}],
              "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edges[-1]["id"]}], "force_N": [2000.0, 0.0, 0.0]}]}
    last, found = part_mesh_study.study(path, mapped, stated, workdir=tmp_path / "runs")
    meshes = found["meshes"]
    assert [m["element_size_mm"] for m in meshes] == pytest.approx([2.8, 2.8 / 1.5, 2.8 / 1.5**2]) and [m["round_a_hole"] for m in meshes] == [64, 96, 144]
    assert meshes[0]["elements"] < meshes[1]["elements"] < meshes[2]["elements"]
    displacement = found["numbers"][1]
    assert displacement["name"] == "largest displacement" and displacement["settled"], found["says"]
    assert last.answer["mesh"]["elements"] == meshes[-1]["elements"]
    # a part with a hole is answered by our own shell (ADR-0182 amendment 8), whose answer's change is not said to be the shells'
    assert last.answer["mesh"]["element"] == "MITC4" and not found["shells_may_differ"]


def test_a_point_stress_has_no_shown_order_and_takes_the_unsure_safety_while_the_point_displacement_beside_it_keeps_order_two():
    """ADR-0182 amendment 16: on three meshes whose point stress and point displacement both close at order 2, the displacement is
    judged at its formal order 2 with the factor of safety 1.25, and the stress, whose order no one has shown on a part's mesh, with
    the unsure factor 3."""
    def probes(h):
        return [{"id": "P1", "name": None, "wall": "W1", "displacement_mm": [0.0, 0.0, 1.0 + 0.001 * h**2],
                 "at_heights": [{"asked": "0.5 of the thickness", "height_mm": 0.73, "on_interface": False,
                                 "plies": [{"ply": 1, "angle_degrees": 0.0, "stress_MPa": [0, 0, 0],
                                            "stress_wall_MPa": [500.0 + 0.2 * h**2, 20.0 + 0.01 * h**2, 3.0 + 0.01 * h**2]}]}]}]
    solve_at, _ = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5 + 0.0001 * h**2, probes_at=probes)
    _, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    read = {(n["name"], n["where"]): n for n in found["read"]}
    moves = read[("how far P1 moves", "P1 on W1")]["estimate"]
    sigma_x = read[("sigma_x of ply 1", "P1 on W1, 0.5 of the thickness")]["estimate"]
    assert moves["order"] == pytest.approx(2.0, abs=1e-6) and sigma_x["order"] == pytest.approx(2.0, abs=1e-6)
    assert moves["safety"] == hole_study.SAFETY == 1.25
    assert sigma_x["safety"] == hole_study.SAFETY_UNSURE == 3.0


def test_each_value_read_at_a_point_is_followed_in_one_shape_and_the_model_says_what_the_mesh_cannot():
    """ADR-0189 amendment 2: every value a point read gives (how far it moves, and at each height each ply's stress in the wall's
    directions and the transverse shear) is followed over the meshes in the shape the two numbers have, with where it is, its unit
    and its sentence; a stress small beside the others at its height is given and not judged; and the model's own limits are listed
    apart: the transverse shear's estimate, and what the second solver found."""
    def probes(h):
        return [{"id": "P1", "name": None, "wall": "W1", "displacement_mm": [0.0, 0.0, 1.0 + 0.001 * h**2],
                 "at_heights": [{"asked": "0.5 of the thickness", "height_mm": 0.73, "on_interface": False,
                                 "transverse_shear_MPa": [20.0 * h**0.5, 1e-4],
                                 "plies": [{"ply": 1, "angle_degrees": 0.0, "stress_MPa": [0, 0, 0],
                                            "stress_wall_MPa": [500.0 + 0.2 * h**2, 20.0 + 0.01 * h**2, 3.0 + 0.01 * h**2]}]}]}]
    twin = {"name": "twin", "passed": True, "displacement": 0.004, "says": "this answer's displacements are within 0.40 % of a second solver's largest"}
    solve_at, _ = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5 + 0.0001 * h**2, probes_at=probes, checks=[twin])
    _, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    read = {(n["name"], n["where"]): n for n in found["read"]}
    keys = set(found["numbers"][0]) | {"small"}
    assert all(set(n) == keys for n in found["read"]), "one shape for every number"
    moves = read[("how far P1 moves", "P1 on W1")]
    assert moves["unit"] == "mm" and moves["settled"]
    sigma_x = read[("sigma_x of ply 1", "P1 on W1, 0.5 of the thickness")]
    assert sigma_x["unit"] == "MPa" and sigma_x["settled"] and sigma_x["estimate"]["order"] == pytest.approx(2.0, abs=1e-6)
    assert sigma_x["says"].startswith("The sigma_x of ply 1 at P1 on W1, 0.5 of the thickness read 501.6, 500.7, 500.3 MPa and has settled")
    shear = read[("tau_xz", "P1 on W1, 0.5 of the thickness")]
    assert not shear["settled"] and shear["singular"]
    small = read[("tau_yz", "P1 on W1, 0.5 of the thickness")]
    assert small["small"] and small["estimate"] is None and "not judged" in small["says"]
    assert [m["kind"] for m in found["model"]] == ["theory limit", "second solver"]
    assert found["model"][1]["difference"] == 0.004 and "cylindrical bending" in found["model"][0]["says"]
    assert "Of the 4 values read at points, 3 have settled; 1 has not (each says so)." in found["says"]


def _not_measured() -> dict:
    return {"name": "stress at holes", "passed": False, "walls": ["W1"], "peaks": [{"wall": "W1", "peak": 3.0, "along_degrees": 0}],
            "measured_to": None, "fails_all_the_same": False,
            "says": "144 elements round a hole are not measured for the stress beside it, so the strength ratio of W1 is not known from this mesh"}


def test_a_hole_check_on_the_studys_refined_rings_is_judged_by_the_studys_settled_ratio_there():
    """ADR-0189 amendment 4: the finest mesh's rings (64 x 1.5^2 = 144) are past the count one mesh's check is measured for, so it said
    the ratio beside the hole was not known, beside the study's own 'every value settled'. The study's series is the measure."""
    solve_at, _ = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5 + 0.0001 * h**2, checks=[_not_measured()])
    last, found = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    assert found["settled"]
    hole = next(c for c in last.answer["checks"] if c["name"] == "stress at holes")
    assert hole["passed"] and hole["walls"] == [] and hole["by_study"]
    assert hole["says"].startswith("the study refined the elements round each hole with the rest of the mesh (64, 96 and 144 round)")
    assert "it settled over the 3 meshes" in hole["says"] and "not measured" not in hole["says"]


def test_a_hole_check_the_study_cannot_settle_or_did_not_follow_stays_not_known_and_says_why():
    solve_at, _ = stand_in(lambda h: 2.0 * h**0.5, lambda h: 0.5, checks=[_not_measured()])
    last, _ = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    hole = next(c for c in last.answer["checks"] if c["name"] == "stress at holes")
    assert not hole["passed"] and hole["walls"] == ["W1"] and "did not settle over the 3 meshes" in hole["says"]
    elsewhere = {**_not_measured(), "walls": ["W2"]}
    solve_at, _ = stand_in(lambda h: 2.0 + 0.001 * h**2, lambda h: 0.5, checks=[elsewhere])
    last, _ = part_mesh_study.study("part.step", PART_MAP, {}, solve_at=solve_at)
    assert next(c for c in last.answer["checks"] if c["name"] == "stress at holes") == elsewhere, "the lowest is on W1, not beside W2's holes"
