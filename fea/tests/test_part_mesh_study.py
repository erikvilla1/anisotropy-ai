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


def stand_in(ratio_at, displacement_at, refuse_below=None, elements_at=lambda h: int(16000 / h**2), solver="CalculiX", element="S8R"):
    """A solve whose lowest ratio and largest displacement at element size h are `ratio_at(h)` and `displacement_at(h)`, listing each
    size and count round a hole it is asked for."""
    asked = []

    def solve_at(step, part_map, setup, size=None, workdir=None, ccx=None, most_elements=None, on_stage=None, round_a_hole=None,
                 size_rule=None):
        h = SIZE if size is None else size
        n = ROUND_A_HOLE if round_a_hole is None else round_a_hole
        asked.append((round(h, 4), n))
        if refuse_below is not None and h < refuse_below:
            raise PartSolveRefused("The part's surfaces could not be meshed with well-shaped quadrilaterals of 1.24 mm: try another element size")
        elements = elements_at(h)
        if most_elements is not None and elements > most_elements:
            raise PartTooLarge(f"At {h:g} mm the part's surfaces take {elements:,} elements", elements)
        model = SimpleNamespace(holes=[{"wall": "W1", "hole": "H1", "elements": n}], element_size_mm=h, size_rule="the rule's",
                                round_a_hole=n)
        answer = {"mesh": {"element": element, "elements": elements}, "solver": {"name": solver}, "walls": [{"id": "W1", "lowest_strength_ratio": ratio_at(h)}],
                  "displacement": {"largest_mm": displacement_at(h)}, "seconds": 1.0}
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
