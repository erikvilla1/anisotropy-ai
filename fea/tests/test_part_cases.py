"""A part solved once for each of listed values of one stated quantity, as cases (ADR-0171 amendment 7): the sweep read whole, each
case's setup made by changing that one value (a thickness keeps each ply's share; a load keeps its direction), each case's numbers set
beside the others', and the job on the strip, where a clamped strip twice as thick bends eight times less at its tip under the same force
(the plies' bending stiffness grows with the cube of the thickness), as beam theory has it."""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from test_part_job import arguments, bent_strip, read, request
from test_part_solve import CROSS_PLY, PLY_MM, clamped, needs_ccx, needs_gmsh, parts, pulled, setup  # noqa: F401  parts is the fixture

from anisotropy_fea.part_cases import CASES_STAGE, MOST_CASES, case_numbers, case_setup, read_sweep, solve_cases, unit_of
from anisotropy_fea.part_job import REPORT, main
from anisotropy_fea.part_solve import PartSolveRefused


def two_regions() -> dict:
    stated = setup(["W1", "W2"], CROSS_PLY, clamped(("W1", "E4")), pulled((0, 0, 30), ("W1", "E2")))
    stated["regions"].append({"id": "R2", "name": "Web", "walls": ["W3"], "zero_degrees": [1, 0, 0],
                              "plies": [{"material": "m", "angle_degrees": 0, "thickness_mm": 0.1},
                                        {"material": "m", "angle_degrees": 90, "thickness_mm": 0.3}]})
    stated["loads"].append({"id": "L2", "is": "pressure", "on": ["W3"], "pressure_kPa": 5.0, "pushes_on": "side_a"})
    return stated


@pytest.mark.parametrize("raw, said", [
    (None, "names what it changes"),
    ({"what": "angle", "values": [1, 2]}, "names what it changes"),
    ({"what": "load", "load": "L1", "values": [1]}, "from 2 to"),
    ({"what": "load", "load": "L1", "values": list(range(1, MOST_CASES + 2))}, "from 2 to"),
    ({"what": "load", "load": "L1", "values": [1, -2]}, "each above 0"),
    ({"what": "load", "load": "L1", "values": [1, 1.0]}, "each value once"),
    ({"what": "load", "load": "L1", "values": [1, "2"]}, "as numbers"),
    ({"what": "total_thickness", "values": [1, 2]}, "names its walls"),
    ({"what": "load", "values": [1, 2]}, "names the load"),
])
def test_a_sweep_that_cannot_stand_is_refused_in_a_plain_sentence(raw, said):
    with pytest.raises(PartSolveRefused, match=said):
        read_sweep(raw)


def test_a_total_thickness_scales_every_ply_of_the_walls_named_by_one_factor_and_leaves_the_rest():
    stated = two_regions()
    made = case_setup(stated, read_sweep({"what": "total_thickness", "walls": ["W3"], "values": [2, 4]}), 2.0)
    assert [p["thickness_mm"] for p in made["regions"][1]["plies"]] == pytest.approx([0.5, 1.5])  # each ply keeps its share
    assert made["regions"][0] == stated["regions"][0]
    assert stated["regions"][1]["plies"][0]["thickness_mm"] == 0.1  # the setup given is never changed
    made = case_setup(stated, read_sweep({"what": "total_thickness", "walls": ["W1", "W2"], "values": [2, 4]}), 4.0)
    assert sum(p["thickness_mm"] for p in made["regions"][0]["plies"]) == pytest.approx(4.0)
    assert unit_of(stated, read_sweep({"what": "total_thickness", "walls": ["W3"], "values": [2, 4]})) == "mm"


def test_a_region_shared_with_a_wall_not_named_or_a_wall_with_no_layup_is_refused():
    stated = two_regions()
    with pytest.raises(PartSolveRefused, match="walls swept and walls not swept \\(W2\\)"):
        case_setup(stated, read_sweep({"what": "total_thickness", "walls": ["W1"], "values": [2, 4]}), 2.0)
    with pytest.raises(PartSolveRefused, match="W9 has no layup"):
        case_setup(stated, read_sweep({"what": "total_thickness", "walls": ["W3", "W9"], "values": [2, 4]}), 2.0)


def test_a_loads_size_keeps_its_direction_or_its_side():
    stated = two_regions()
    made = case_setup(stated, read_sweep({"what": "load", "load": "L1", "values": [60, 90]}), 90.0)
    assert made["loads"][0]["force_N"] == pytest.approx([0, 0, 90])
    made = case_setup(stated, read_sweep({"what": "load", "load": "L2", "values": [1, 2]}), 2.0)
    assert made["loads"][1]["pressure_kPa"] == 2.0 and made["loads"][1]["pushes_on"] == "side_a"
    assert unit_of(stated, read_sweep({"what": "load", "load": "L1", "values": [1, 2]})) == "N"
    assert unit_of(stated, read_sweep({"what": "load", "load": "L2", "values": [1, 2]})) == "kPa"
    with pytest.raises(PartSolveRefused, match="L7 is not one of the setup's loads"):
        case_setup(stated, read_sweep({"what": "load", "load": "L7", "values": [1, 2]}), 1.0)


def test_each_case_is_solved_in_turn_and_every_setup_is_made_before_the_first_solve():
    """A stand-in solve: the first case's solve is returned whole and tells its stages; every case's numbers are kept in order. A sweep
    whose later case cannot be made is refused before anything is solved."""
    solved_with: list[float] = []
    stages: list[str] = []

    def stand_in(step, part_map, each, size, most_elements=None, on_stage=None):
        total = sum(p["thickness_mm"] for p in each["regions"][0]["plies"])
        solved_with.append(total)
        if on_stage is not None:
            on_stage("solve")
        answer = {"walls": [{"id": "W1", "lowest_strength_ratio": 2 * total, "ply": 1, "criterion": "max_stress"}],
                  "displacement": {"largest_mm": 1 / total ** 3, "wall": "W1"}, "probes": []}
        return SimpleNamespace(answer=answer)

    stated = bent_strip()
    first, found = solve_cases("part.step", {}, stated, {"what": "total_thickness", "walls": ["W1"], "values": [1, 2, 4]},
                               on_stage=stages.append, solve_at=stand_in)
    assert solved_with == pytest.approx([1, 2, 4]) and stages == ["solve", CASES_STAGE]
    assert first.answer["displacement"]["largest_mm"] == pytest.approx(1.0)
    assert found["unit"] == "mm" and found["walls"] == ["W1"] and found["values"] == [1, 2, 4]
    assert [c["numbers"]["lowest_strength_ratio"] for c in found["cases"]] == pytest.approx([2, 4, 8])
    solved_with.clear()
    stated["regions"][0]["walls"].append("W2")
    with pytest.raises(PartSolveRefused):
        solve_cases("part.step", {}, stated, {"what": "total_thickness", "walls": ["W1"], "values": [1, 2]}, solve_at=stand_in)
    assert solved_with == []


def test_a_cases_numbers_are_its_lowest_ratio_its_largest_displacement_and_its_points():
    answer = {"walls": [{"id": "W1", "lowest_strength_ratio": 3.0, "ply": 2, "criterion": "tsai_hill"},
                        {"id": "W2", "lowest_strength_ratio": 1.5, "ply": 4, "criterion": "tsai_hill"}, {"id": "W3"}],
              "displacement": {"largest_mm": 0.4, "wall": "W2"},
              "probes": [{"id": "P1", "wall": "W1", "displacement_mm": [0, 0, 0.3]}]}
    numbers = case_numbers(answer)
    assert (numbers["lowest_strength_ratio"], numbers["wall"], numbers["ply"]) == (1.5, "W2", 4)
    assert numbers["largest_displacement_mm"] == 0.4 and numbers["points"][0]["value"] == pytest.approx(0.3)


@needs_gmsh
@needs_ccx
def test_the_job_solves_each_thickness_and_a_strip_twice_as_thick_bends_eight_times_less(parts, tmp_path):  # noqa: F811  the fixture
    """The bent strip at its own thickness and at twice it: the answer is the first case's, the cases carry both, and the tip moves
    eight times less on the thicker strip (within 2 %: the shell's transverse shear adds a little to the thin one)."""
    total = PLY_MM * len(CROSS_PLY)
    file, _, _ = request(tmp_path, parts, bent_strip(), sweep={"what": "total_thickness", "walls": ["W1"], "values": [total, 2 * total]})
    assert main(arguments(tmp_path, file)) == 0
    written = read(tmp_path / "model" / REPORT)
    cases = written["cases"]
    assert cases["unit"] == "mm" and [c["value"] for c in cases["cases"]] == pytest.approx([total, 2 * total])
    thin, thick = (c["numbers"]["largest_displacement_mm"] for c in cases["cases"])
    assert written["displacement"]["largest_mm"] == pytest.approx(thin)
    assert thin / thick == pytest.approx(8.0, rel=0.02)
    assert CASES_STAGE in read(tmp_path / "progress.json")["done"]
    assert read(tmp_path / "outcome.json")["summary"]["cases"] == 2


def test_a_request_with_a_sweep_and_a_mesh_study_is_refused(parts, tmp_path):  # noqa: F811  the fixture, by name
    file, _, _ = request(tmp_path, parts, bent_strip(), mesh_study=True, sweep={"what": "load", "load": "L1", "values": [1, 2]})
    assert main(arguments(tmp_path, file)) == 2
    assert "not both" in json.loads((tmp_path / "outcome.json").read_text(encoding="utf-8"))["message"]
