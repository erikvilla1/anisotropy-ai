"""Walls bonded face to face in the part flow (ADR-0204): a doubler drawn at its mid-surface over a skin drawn at its own, the two
half their layups' thicknesses apart, stated as a connection {"is": "bonded", "walls": [skin, doubler]}. The solve lays a copy of the
doubler's outline on the skin, meshes the doubler as the skin is meshed under it, node over node, and ties each of the doubler's
nodes to the skin's under it by a rigid offset (`part_solve.bonded_ties`, `facet_shell.Tie`).

The proof: a strip with a doubler along its whole length is the one strip of both stacks, pulled, bent, vibrating and pressed until
it buckles; a doubler over part of the strip carries its share where it lies and nothing past its ends; and what cannot be bonded is
said in a sentence."""

from __future__ import annotations

import copy
import time
from pathlib import Path

import numpy as np
import pytest
from test_plate_step import Drawn
from test_part_solve import needs_ccx, needs_gmsh

from anisotropy_fea.part_map import read_part_map
from anisotropy_fea import part_solve
from anisotropy_fea.part_setup import check_part_setup
from anisotropy_fea.part_shell import solve_model_kept
from anisotropy_fea.part_solve import PartSolveRefused

pytestmark = needs_gmsh

PLY = 0.18288  # mm, the library's cured ply of IM7/8552
LOWER, UPPER = [0, 90, 0, 90, 90, 0, 90, 0], [45, -45, 0, 0]  # from side A, which faces up; the doubler is unsymmetric
T_LOWER, T_UPPER = len(LOWER) * PLY, len(UPPER) * PLY
GAP = (T_LOWER + T_UPPER) / 2
LENGTH, WIDTH = 200.0, 20.0


@pytest.fixture(scope="module")
def drawn(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    """The strip with a doubler along its whole length, the strip with one over its middle half, the one strip of both stacks (drawn
    at the stack's middle, a doubler's thickness over the strip's), a doubler that runs past the strip's end and one wholly past it."""
    drawing = Drawn(tmp_path_factory.mktemp("bonded"))
    files = {
        "whole": drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, LENGTH, WIDTH), occ.addRectangle(0, 0, GAP, LENGTH, WIDTH)),
                               "whole.step"),
        "middle": drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, LENGTH, WIDTH), occ.addRectangle(50, 0, GAP, 100, WIDTH)),
                                "middle.step"),
        "one": drawing.write(lambda occ: occ.addRectangle(0, 0, T_UPPER / 2, LENGTH, WIDTH), "one.step"),
        "past": drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, LENGTH, WIDTH), occ.addRectangle(150, 0, GAP, 100, WIDTH)),
                              "past.step"),
        "off": drawing.write(lambda occ: (occ.addRectangle(0, 0, 0, LENGTH, WIDTH), occ.addRectangle(250, 0, GAP, 100, WIDTH)),
                             "off.step"),
    }
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def edge_at(mapped: dict, wall: str, x: float) -> dict:
    found = next(w for w in mapped["walls"] if w["id"] == wall)
    return {"wall": wall, "edge": next(e["id"] for e in found["edges"] if abs(e["centre_mm"][0] - x) < 1e-6)}


def region(ident: str, wall: str, angles: list[float]) -> dict:
    return {"id": ident, "walls": [wall], "zero_degrees": [1, 0, 0],
            "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": PLY} for a in angles]}


def bonded_setup(mapped: dict, loads: list[dict], **more) -> dict:
    return {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", "W1", LOWER), region("R2", "W2", UPPER)],
            "supports": [{"id": "S1", "holds": "clamped", "on": [edge_at(mapped, "W1", 0.0)]}], "loads": loads,
            "connections": [{"id": "J1", "is": "bonded", "walls": ["W1", "W2"]}], **more}


def tip_load(mapped: dict, force: list[float], moment: list[float] | None = None) -> list[dict]:
    loads = [{"id": "L1", "is": "edge force", "on": [edge_at(mapped, "W1", LENGTH)], "force_N": force}]
    if moment is not None:
        loads.append({"id": "L2", "is": "edge moment", "on": [edge_at(mapped, "W1", LENGTH)], "moment_N_mm": moment})
    return loads


def kept(path: Path, mapped: dict, setup: dict, size_mm: float = 5.0):
    """The part solved on our shell, its shell's solution kept (`part_shell.solve_model_kept`): every node's six freedoms."""
    stated = part_solve.read_setup(mapped, setup)
    model = part_solve.build_model(path, mapped, stated, size_mm)
    return solve_model_kept(model, stated, mapped, lambda _: None, time.perf_counter())[:2]


def node_at(solved, point_mm) -> int:
    return int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.asarray(point_mm) * 1e-3, axis=1)))


FORCES = {"pull": [1000.0, 0.0, 0.0], "bend": [0.0, 0.0, -2.0], "both": [1000.0, 0.0, -2.0]}


@pytest.mark.parametrize("load", ["pull", "bend", "both"])
def test_a_strip_with_a_doubler_along_its_whole_length_is_the_one_strip_of_both_stacks(drawn, load):
    """The pair, loaded at the strip's mid-surface, against the one strip loaded at the stack's middle by the same force and the
    moment of its offset: the tip of the strip's mid-surface moves as the one strip's point there."""
    path, mapped = drawn["whole"]
    force = np.array(FORCES[load])
    pair, pair_solution = kept(path, mapped, bonded_setup(mapped, tip_load(mapped, list(force))))
    assert pair.model.bonds["J1"]["alike"] and pair.model.bonds["J1"]["overlap_mm2"] == pytest.approx(LENGTH * WIDTH, rel=1e-9)
    one_path, one_map = drawn["one"]
    offset = np.array([0.0, 0.0, -T_UPPER / 2])  # mm, from the stack's middle to the strip's mid-surface
    moment = list(np.cross(offset, force))
    one_setup = {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", "W1", UPPER + LOWER)],
                 "supports": [{"id": "S1", "holds": "clamped", "on": [edge_at(one_map, "W1", 0.0)]}],
                 "loads": tip_load(one_map, list(force), moment if np.abs(moment).max() > 0 else None)}
    one, one_solution = kept(one_path, one_map, one_setup)
    ours = pair_solution.displacement[node_at(pair, [LENGTH, WIDTH / 2, 0.0])]
    theirs = one_solution.displacement[node_at(one, [LENGTH, WIDTH / 2, T_UPPER / 2])]
    theirs_there = theirs[:3] + np.cross(theirs[3:], offset * 1e-3)
    assert np.abs(ours[:3] - theirs_there).max() <= 2e-3 * np.abs(theirs_there).max()
    checks = {check["name"]: check["passed"] for check in pair.answer["checks"]}
    assert checks["equilibrium"] and checks["moment equilibrium"]


def test_a_doubler_over_the_middle_carries_its_share_there_and_the_strip_alone_past_its_ends(drawn):
    """Pulled, the strip's own force per width is the whole pull past the doubler's ends and the doubler's is none at its free ends
    and its stiffness's share over its middle, read on probes of both walls."""
    path, mapped = drawn["middle"]
    probes = [{"id": "P1", "wall": "W1", "at_mm": [25.0, 10.0, 0.0]}, {"id": "P2", "wall": "W1", "at_mm": [100.0, 10.0, 0.0]},
              {"id": "P3", "wall": "W2", "at_mm": [100.0, 10.0, GAP]}]
    solved = part_solve.solve(path, mapped, bonded_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]), probes=probes),
                              element_size_mm=2.5)
    bond = solved.model.bonds["J1"]
    assert bond["alike"] and bond["overlap_mm2"] == pytest.approx(100 * WIDTH, rel=1e-9)
    nx = {probe["id"]: probe["resultants"]["N_N_per_mm"][0] for probe in solved.answer["probes"]}
    assert nx["P1"] == pytest.approx(1000.0 / WIDTH, rel=0.02)
    assert nx["P2"] + nx["P3"] == pytest.approx(1000.0 / WIDTH, rel=0.02)  # the two carry the pull between them over the doubler
    assert 0.1 < nx["P3"] / (nx["P2"] + nx["P3"]) < 0.6


def test_a_doubler_past_the_strips_end_is_bonded_where_it_lies_over_it_and_one_wholly_past_it_is_refused(drawn):
    """Past the strip's end the doubler's nodes are free: it is bonded over its first half alone, and its bond ends at the strip's
    end, where the stress is marked as not known; one with no node over the strip bonds nothing and is refused."""
    path, mapped = drawn["past"]
    solved = part_solve.solve(path, mapped, bonded_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0])), element_size_mm=5.0)
    (bond,) = solved.answer["connections"]
    assert bond["bonded_mm2"] == pytest.approx(50 * WIDTH) and bond["meshed_alike"]
    assert bond["tied_nodes"] == (50 // 5 + 1) * (20 // 5 + 1) and bond["free_nodes"] == (50 // 5) * (20 // 5 + 1)
    _, names = part_solve.singular_places(solved.model, solved.setup, mapped)
    assert sum("W2's bond J1" in name for name in names) == 2 * (50 // 5 + 20 // 5)  # three sides of its own and the strip's end
    off, off_map = drawn["off"]
    with pytest.raises(PartSolveRefused, match="No part of W2 lies over W1"):
        part_solve.solve(off, off_map, bonded_setup(off_map, tip_load(off_map, [1000.0, 0.0, 0.0])), element_size_mm=5.0)


def test_bonded_walls_the_check_cannot_take_are_named_with_what_is_wrong(drawn):
    _, whole = drawn["whole"]
    held = bonded_setup(whole, tip_load(whole, [1000.0, 0.0, 0.0]))
    held["supports"].append({"id": "S2", "holds": "pinned", "on": [edge_at(whole, "W2", 0.0)]})
    says = {p["where"]: p["says"] for p in check_part_setup(whole, held)["problems"]}
    assert "hold the wall it is bonded to instead" in says["S2"]
    thicker = copy.deepcopy(bonded_setup(whole, tip_load(whole, [1000.0, 0.0, 0.0])))
    thicker["regions"][1]["plies"] *= 2
    says = {p["where"]: p["says"] for p in check_part_setup(whole, thicker)["problems"]}
    assert "lie half their layups' thicknesses apart" in says["J1"]
    itself = bonded_setup(whole, tip_load(whole, [1000.0, 0.0, 0.0]))
    itself["connections"][0]["walls"] = ["W1", "W1"]
    assert "on itself" in check_part_setup(whole, itself)["problems"][0]["says"]


def test_a_strip_with_a_doubler_along_its_whole_length_vibrates_as_the_one_strip_of_both_stacks(drawn):
    path, mapped = drawn["whole"]
    pair = part_solve.solve(path, mapped, bonded_setup(mapped, [], analysis="frequencies", modes=3), element_size_mm=5.0)
    one_path, one_map = drawn["one"]
    one = part_solve.solve(one_path, one_map, {"schema": "anisotropy.part-setup.v1", "regions": [region("R1", "W1", UPPER + LOWER)],
                                               "supports": [{"id": "S1", "holds": "clamped", "on": [edge_at(one_map, "W1", 0.0)]}],
                                               "loads": [], "analysis": "frequencies", "modes": 3}, element_size_mm=5.0,
                           across=0)  # meshed as the pair is: bonded walls lay no rows across a narrow wall (ADR-0182 amendment 16)
    ours = [mode["hz"] for mode in pair.answer["modes"]]
    theirs = [mode["hz"] for mode in one.answer["modes"]]
    assert ours == pytest.approx(theirs, rel=3e-3)


def test_the_answer_states_each_bond_and_marks_the_stress_where_it_ends_as_not_known(drawn):
    path, mapped = drawn["middle"]
    solved = part_solve.solve(path, mapped, bonded_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0])), element_size_mm=5.0)
    (bond,) = solved.answer["connections"]
    assert bond["walls"] == ["W1", "W2"] and bond["meshed_alike"] and bond["bonded_mm2"] == pytest.approx(2000.0)
    assert bond["tied_nodes"] == (100 // 5 + 1) * (20 // 5 + 1)
    assert "W2 is bonded on W1 over 2,000 mm2, rigidly" in bond["says"] and "not known from one mesh" in bond["says"]
    places, names = part_solve.singular_places(solved.model, solved.setup, mapped)
    assert sum("W2's bond J1" in name for name in names) == 2 * (100 // 5 + 20 // 5)  # the doubler's outline
    doubler = next(wall for wall in solved.answer["walls"] if wall["id"] == "W2")
    largest = doubler["largest_stress"]["sigma1_tension"]
    assert largest["value_known"] is False and "bond J1" in largest["why"]


@needs_ccx
def test_the_second_solver_ties_the_bonded_faces_and_agrees_within_its_bonded_limit(drawn):
    """CalculiX ties the faces of the two shells (`part_solve.tie_lines`), on the same mesh: its pair bends a little softer than ours
    (by design: see `part_shell.TWIN_BONDED_MOVED`), its ply stresses away from the bond's ends agree within the twin's 5 %."""
    from anisotropy_fea.part_shell import TWIN_BONDED_MOVED, second_solver_check

    path, mapped = drawn["middle"]
    setup = bonded_setup(mapped, tip_load(mapped, [1000.0, 0.0, 0.0]))
    ours = part_solve.solve(path, mapped, setup, element_size_mm=2.5, shell="ours")
    twin = second_solver_check(ours, path, mapped, setup)
    assert twin["passed"] and 0.005 < twin["displacement"] <= TWIN_BONDED_MOVED
    assert twin["stress_95th"] <= 0.01
    assert "ties their faces, not their mid-surfaces" in twin["says"]


@needs_ccx
def test_the_second_solver_finds_a_bonded_parts_frequencies_and_buckling_factors_within_the_twins_three_percent(drawn):
    """The tie written for CalculiX's frequency and buckle steps as for its static one: a doubler over the strip's middle vibrates
    and buckles in CalculiX within the modes twin's 3 % (1.8 % and 1.3 % measured, its face tie the softer)."""
    from anisotropy_fea.part_modes import modes_twin_check

    path, mapped = drawn["middle"]
    shaken = part_solve.solve(path, mapped, bonded_setup(mapped, [], analysis="frequencies", modes=3), element_size_mm=5.0)
    pressed = part_solve.solve(path, mapped, bonded_setup(mapped, tip_load(mapped, [-100.0, 0.0, 0.0]), analysis="buckling", modes=2),
                               element_size_mm=5.0)
    for solved in (shaken, pressed):
        twin = modes_twin_check(solved)
        assert twin["run"] and twin["passed"], twin["says"]
