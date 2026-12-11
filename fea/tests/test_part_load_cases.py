"""A setup's own load cases (ADR-0169 amendment 13): named patterns of its loads, and cases each summing patterns by factors, as an
analyst states limit and ultimate loads, or a wing its flight cases. Each case is solved as its own setup, so the cases need nothing of
the solve but what one setup does.

Proved on a made-up cantilever strip: each case answers exactly as the same loads stated as one setup do; since the strip is linear,
a case summing two patterns deflects as the patterns' own deflections times their factors added; a factor below 0 turns a force and
pushes a pressure from the other side; the governing case is the one with the lowest strength ratio, answered whole, and every case's
row gives its loads, its probes' readings and the solver that answered it. The setup's check names what a case cannot use, and a
setup with cases is never solved with all its loads at once."""

from __future__ import annotations

import copy
import json
from functools import partial
from pathlib import Path

import pytest
from test_part_probes import CROSS_PLY, LENGTH, MATERIAL, PLY_MM, WIDTH, edge_at
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_cases import load_case_setups, solve_load_cases
from anisotropy_fea.part_job import REPORT, main
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup
from anisotropy_fea.part_solve import PartSolveRefused

SHELLS = [pytest.param("calculix", marks=pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found")), "ours"]
TIP = [LENGTH, WIDTH / 2, 0.0]


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("cases")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def stated(mapped: dict, patterns=None, cases=None) -> dict:
    """The strip clamped at its root, with a tip force down (L1), a pressure on side A (L2) and its tip probed; LP1 the force, LP2 the
    pressure, and three cases: the force alone, twice the force and half the pressure, and the pressure turned."""
    made = {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]}],
            "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": edge_at(mapped, 0.0)["id"]}], "holds": "clamped"}],
            "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": edge_at(mapped, LENGTH)["id"]}], "force_N": [0, 0, -2.0]},
                      {"id": "L2", "is": "pressure", "on": ["W1"], "pressure_kPa": 1.0, "pushes_on": "side_a"}],
            "probes": [{"id": "P1", "wall": "W1", "at_mm": TIP}]}
    made["patterns"] = patterns if patterns is not None else [{"id": "LP1", "name": "tip", "loads": ["L1"]},
                                                              {"id": "LP2", "name": "pressure", "loads": ["L2"]}]
    made["cases"] = cases if cases is not None else [
        {"id": "LC1", "name": "tip alone", "sum": [{"pattern": "LP1", "factor": 1.0}]},
        {"id": "LC2", "name": "ultimate", "sum": [{"pattern": "LP1", "factor": 2.0}, {"pattern": "LP2", "factor": 0.5}]},
        {"id": "LC3", "name": "pressure turned", "sum": [{"pattern": "LP2", "factor": -1.0}, {"pattern": "LP1", "factor": 0.0}]}]
    return made


def as_one(made: dict, loads: list[dict]) -> dict:
    plain = {key: value for key, value in made.items() if key not in ("patterns", "cases")}
    return {**copy.deepcopy(plain), "loads": loads}


def one_mesh(step, mapped, setup, size, most_elements=None, on_stage=None, solve_at=None):
    """The study a job runs, left out: the one mesh at the size given."""
    return solve_at(step, mapped, setup, size, most_elements=most_elements, on_stage=on_stage)


def tip_z(solved) -> float:
    return solved.answer["probes"][0]["displacement_mm"][2]


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_each_case_is_its_patterns_loads_times_their_factors_and_the_setup_given_is_not_changed(strip):
    _, mapped = strip
    made = stated(mapped)
    before = copy.deepcopy(made)
    cases = load_case_setups(made)
    assert made == before
    assert [case["id"] for case, _, _ in cases] == ["LC1", "LC2", "LC3"]
    assert [factors for _, _, factors in cases] == [{"L1": 1.0}, {"L1": 2.0, "L2": 0.5}, {"L2": -1.0, "L1": 0.0}]
    one, two, three = (each for _, each, _ in cases)
    assert "patterns" not in one and "cases" not in one and one["probes"] == made["probes"]
    assert [load["id"] for load in one["loads"]] == ["L1"]
    assert two["loads"][0]["force_N"] == [0.0, 0.0, -4.0] and two["loads"][1]["pressure_kPa"] == 0.5
    assert [load["id"] for load in three["loads"]] == ["L2"], "a factor of 0 leaves the load out"
    assert three["loads"][0]["pressure_kPa"] == 1.0 and three["loads"][0]["pushes_on"] == "side_b", "turned, it pushes from side B"
    # a load in two patterns of one case takes both factors; a pressure acting along a direction turns its direction
    both = stated(mapped, [{"id": "LP1", "loads": ["L1", "L2"]}, {"id": "LP2", "loads": ["L1"]}],
                  [{"id": "LC1", "sum": [{"pattern": "LP1", "factor": 1.5}, {"pattern": "LP2", "factor": -3.0}]}])
    both["loads"][1] = {"id": "L2", "is": "pressure", "on": ["W1"], "pressure_kPa": 1.0, "acts": {"along": [0, 0, -1], "per": "projected area"}}
    (_, each, _), = load_case_setups(both)
    assert each["loads"][0]["force_N"] == [0.0, 0.0, 3.0]  # (1.5 - 3) x -2
    assert each["loads"][1]["pressure_kPa"] == 1.5 and each["loads"][1]["acts"]["along"] == [0, 0, -1]
    (_, flipped, _), = load_case_setups({**both, "cases": [{"id": "LC1", "sum": [{"pattern": "LP1", "factor": -2.0}]}]})
    assert flipped["loads"][1]["pressure_kPa"] == 2.0 and flipped["loads"][1]["acts"]["along"] == [0.0, 0.0, 1.0]


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
@pytest.mark.parametrize("shell", SHELLS)
def test_each_case_answers_as_its_loads_stated_alone_and_the_governing_case_is_answered_whole(strip, shell):
    path, mapped = strip
    made = stated(mapped)
    solve_at = partial(part_solve.solve, shell=shell)
    solved, governing_setup, found = solve_load_cases(path, mapped, made, 10.0, solve_at=solve_at, study=one_mesh)
    rows = {row["id"]: row for row in found["cases"]}
    assert list(rows) == ["LC1", "LC2", "LC3"] and {row["solver"] for row in rows.values()} == {solved.answer["solver"]["name"]}
    force = solve_at(path, mapped, as_one(made, [made["loads"][0]]), 10.0)
    pressure = solve_at(path, mapped, as_one(made, [made["loads"][1]]), 10.0)
    w = {"LP1": tip_z(force), "LP2": tip_z(pressure)}
    moved = {key: next(p for p in row["points"] if p["name"] == "how far P1 moves")["value"] for key, row in rows.items()}
    assert moved["LC1"] == pytest.approx(abs(w["LP1"]), rel=1e-9)
    assert moved["LC2"] == pytest.approx(abs(2 * w["LP1"] + 0.5 * w["LP2"]), rel=1e-6)  # the strip is linear: the patterns add up
    assert moved["LC3"] == pytest.approx(abs(w["LP2"]), rel=1e-9)
    assert rows["LC3"]["loads"][0]["force_N"][2] == pytest.approx(-pressure.answer["loads"][0]["force_N"][2], rel=1e-9)  # turned
    assert rows["LC2"]["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -4.0])
    lowest = min(rows.values(), key=lambda row: row["lowest_strength_ratio"])
    assert found["governing"] == lowest["id"] == "LC2"
    assert solved.answer["walls"][0]["lowest_strength_ratio"] == lowest["lowest_strength_ratio"]
    assert [load["id"] for load in governing_setup["loads"]] == ["L1", "L2"] and "cases" not in governing_setup
    alone = solve_at(path, mapped, governing_setup, 10.0)  # the governing case solved as one setup: the same answer, ratios and all
    assert solved.answer["walls"][0]["lowest_strength_ratio"] == pytest.approx(alone.answer["walls"][0]["lowest_strength_ratio"], rel=1e-9)
    assert solved.answer["supports"][0]["force_N"] == pytest.approx(alone.answer["supports"][0]["force_N"], rel=1e-9, abs=1e-12)
    assert solved.answer["loads"] == alone.answer["loads"]
    assert tip_z(solved) == pytest.approx(tip_z(alone), rel=1e-9)


@pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")
def test_the_setups_check_names_what_a_case_cannot_use_and_a_solve_never_takes_all_the_loads_at_once(strip):
    path, mapped = strip

    def problems(made: dict) -> list[tuple[str, str]]:
        return [(p["where"], p["says"]) for p in check_part_setup(copy.deepcopy(mapped), made)["problems"]]

    assert problems(stated(mapped)) == []
    assert problems({**stated(mapped), "cases": []}) == [
        ("patterns", "The setup's patterns are summed by load cases, and it states none: state its cases, or leave the patterns out")]
    assert problems(stated(mapped, [{"id": "LP1", "loads": ["L1", "L1", "L9"]}], [{"id": "LC1", "sum": []},
                                     {"id": "LC2", "sum": [{"pattern": "LP1", "factor": 0}, {"pattern": "LP7", "factor": 1}]},
                                     {"id": "LC3", "sum": [{"pattern": "LP1", "factor": 0}, {"pattern": "LP1", "factor": 2000}]}])) == [
        ("LP1", "LP1 holds L9, which is not one of the setup's loads"),
        ("LP1", "LP1 lists L1 twice: once is enough, and its factor in a case sets its size"),
        ("L2", "L2 is in no pattern, so no load case puts it on: put it in a pattern, or leave it out"),
        ("LC1", "LC1 sums no pattern: list each pattern it puts on, with its factor"),
        ("LC2", "LC2 sums LP7, which is not one of the setup's patterns"),
        ("LC3", "LC3 sums LP1 twice: give it one factor"),
        ("LC3", "LC3 has a factor past 1000, the most a case multiplies a pattern by here")]
    assert problems(stated(mapped, cases=[{"id": "LC1", "sum": [{"pattern": "LP1", "factor": 0}]}])) == [
        ("LC1", "LC1's factors are all zero, so it puts no load on")]
    buckling = {**stated(mapped), "analysis": "buckling"}
    assert ("cases", "Load cases are solved for a static analysis only for now, and this setup's analysis is buckling: leave the cases "
                     "out, or solve it as static") in problems(buckling)
    with pytest.raises(PartSetupRefused, match="not an id of the form LP1"):
        check_part_setup(copy.deepcopy(mapped), stated(mapped, [{"id": "P1", "loads": ["L1"]}]))
    with pytest.raises(PartSolveRefused, match="each is solved as its own setup"):
        part_solve.solve(path, mapped, stated(mapped), element_size_mm=10.0)
    with pytest.raises(PartSolveRefused, match="L2 is in no pattern"):
        solve_load_cases(path, mapped, stated(mapped, [{"id": "LP1", "loads": ["L1"]}],
                                              [{"id": "LC1", "sum": [{"pattern": "LP1", "factor": 1}]}]), 10.0)


@pytest.mark.skipif(gmsh_available() is None or find_ccx() is None, reason="Gmsh and CalculiX are needed")
def test_the_job_answers_the_governing_case_whole_with_every_case_beside_it(strip, tmp_path):
    path, mapped = strip
    folder = tmp_path / "input"
    folder.mkdir()
    (folder / "part.step").write_bytes(path.read_bytes())
    (folder / "request.json").write_text(json.dumps({"step": "part.step", "part_map": mapped, "setup": stated(mapped), "element_size_mm": 10.0}),
                                         encoding="utf-8")
    out = ["--out", str(tmp_path / "model"), "--result", str(tmp_path / "outcome.json"), "--progress", str(tmp_path / "progress.json")]
    assert main([str(folder / "request.json"), *out]) == 0
    answer = json.loads((tmp_path / "model" / REPORT).read_text(encoding="utf-8"))
    assert answer["governing_case"] == "LC2" and [row["id"] for row in answer["load_cases"]] == ["LC1", "LC2", "LC3"]
    assert answer["loads"][0]["force_N"] == pytest.approx([0.0, 0.0, -4.0])  # the governing case's own loads
    assert {check["name"] for check in answer["checks"]} >= {"twin"}
    assert "cases" in json.loads((tmp_path / "progress.json").read_text(encoding="utf-8"))["done"]
    outcome = json.loads((tmp_path / "outcome.json").read_text(encoding="utf-8"))
    assert outcome["summary"]["load_cases"] == 3 and outcome["summary"]["governing_case"] == "LC2"
