"""A support that holds an edge in chosen freedoms alone, or as a symmetry plane (ADR-0193, slice F4a of the FEA agent), held to closed
forms on both shells: a quarter of the pinned plate, its two cut edges held as symmetry planes, deflects at its corner as Navier's series
does at the whole plate's centre; a strip pinned at one end and resting on a roller at the other bends as a simply supported beam, the
roller pushing only up and never along; the rigid body check reads what a roller leaves free; the decks and the input files hold the freedoms named."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_engine.laminate import abd_matrices
from anisotropy_engine.response import abd_compliance
from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_files import abaqus_file, ansys_file
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_reading import read_part_model
from anisotropy_fea.part_setup import held_freedoms
from anisotropy_fea.part_solve import held_groups, held_nodes, read_setup, runs

FEA = Path(__file__).parents[1]
MATERIAL, PLY_MM = "im7-8552", 0.18288
CROSS_PLY = [0, 90, 0, 90, 90, 0, 90, 0]
SIDE, LENGTH, WIDTH = 200.0, 200.0, 20.0
SHELLS = [pytest.param("calculix", marks=pytest.mark.skipif(find_ccx() is None, reason="CalculiX not found")), "ours"]


@pytest.fixture(scope="module")
def drawn(tmp_path_factory) -> dict[str, tuple[Path, dict]]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    d = Drawn(tmp_path_factory.mktemp("supports"))
    files = {"quarter": d.write(lambda occ: occ.addRectangle(0, 0, 0, SIDE / 2, SIDE / 2), "quarter.step"),
             "strip": d.write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")}
    return {name: (path, read_part_map(path)) for name, path in files.items()}


def edge_at(mapped: dict, x: float | None = None, y: float | None = None) -> dict:
    """The wall's edge whose middle lies at x (or y)."""
    edges = mapped["walls"][0]["edges"]
    k, value = (0, x) if x is not None else (1, y)
    return next(e for e in edges if abs(e["centre_mm"][k] - value) < 1e-6)


def setup(supports, loads) -> dict:
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": MATERIAL, "angle_degrees": a, "thickness_mm": PLY_MM} for a in CROSS_PLY]}],
            "supports": supports, "loads": loads}


def on(*edges) -> list[dict]:
    return [{"wall": "W1", "edge": e["id"]} for e in edges]


def plate_closed_forms():
    spec = importlib.util.spec_from_file_location("plate_closed_forms", FEA / "tools" / "plate_closed_forms.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def engine_laminate():
    from anisotropy_engine.library import library_material
    from anisotropy_fea.part_setup import engine_plies

    return engine_plies([(library_material(MATERIAL).lamina, angle, PLY_MM) for angle in CROSS_PLY])


def test_a_support_holds_the_freedoms_it_names_and_a_symmetry_plane_its_normal_and_the_turns_in_its_plane():
    assert held_freedoms({"holds": "clamped"}) == (0, 1, 2, 3, 4, 5) and held_freedoms({"holds": "pinned"}) == (0, 1, 2)
    assert held_freedoms({"holds": "held", "freedoms": ["rz", "z"]}) == (2, 5)
    assert held_freedoms({"holds": "symmetry", "normal": "x"}) == (0, 4, 5)  # x, and the turns about y and z: XSYMM
    assert held_freedoms({"holds": "symmetry", "normal": "y"}) == (1, 3, 5)
    assert held_freedoms({"holds": "symmetry", "normal": "z"}) == (2, 3, 4)


@pytest.mark.parametrize("shell", SHELLS)
def test_a_quarter_of_the_pinned_plate_held_as_two_symmetry_planes_deflects_at_its_corner_as_naviers_series_at_the_plates_centre(drawn, shell):
    path, mapped = drawn["quarter"]
    outer = on(edge_at(mapped, x=0.0), edge_at(mapped, y=0.0))
    supports = [{"id": "S1", "on": outer, "holds": "pinned"},
                {"id": "S2", "on": on(edge_at(mapped, x=SIDE / 2)), "holds": "symmetry", "normal": "x"},
                {"id": "S3", "on": on(edge_at(mapped, y=SIDE / 2)), "holds": "symmetry", "normal": "y"}]
    pressure_kpa = 3.0
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": pressure_kpa, "pushes_on": "side_b"}]
    solved = part_solve.solve(path, mapped, setup(supports, loads), element_size_mm=5.0, shell=shell)
    _, _, D = abd_matrices(engine_laminate())
    navier = plate_closed_forms().navier_fields(D, None, SIDE * 1e-3, SIDE * 1e-3, ("uniform", pressure_kpa * 1e3), 0.1, 0.1)["w"]
    corner = int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.array([SIDE / 2, SIDE / 2, 0.0]) * 1e-3, axis=1)))
    assert abs(solved.displacements[corner][2]) / navier == pytest.approx(1.0, abs=0.01)
    answer = solved.answer
    total = pressure_kpa * 1e3 * (SIDE / 2 * 1e-3) ** 2
    reactions = {s["id"]: s["force_N"] for s in answer["supports"]}
    assert reactions["S1"][2] == pytest.approx(-total if answer["loads"][0]["force_N"][2] > 0 else total, rel=1e-6)  # the outer edges carry it all
    assert reactions["S2"][2] == pytest.approx(0.0, abs=1e-6 * total) and reactions["S3"][2] == pytest.approx(0.0, abs=1e-6 * total)
    assert [s["holds"] for s in answer["supports"]] == ["pinned", "symmetry", "symmetry"]


@pytest.mark.parametrize("shell", SHELLS)
def test_a_strip_pinned_at_one_end_and_on_a_roller_at_the_other_bends_as_a_simply_supported_beam_and_the_roller_only_pushes_up(drawn, shell):
    path, mapped = drawn["strip"]
    supports = [{"id": "S1", "on": on(edge_at(mapped, x=0.0)), "holds": "pinned"},
                {"id": "S2", "on": on(edge_at(mapped, x=LENGTH)), "holds": "held", "freedoms": ["z"]}]
    pressure_kpa = 2.0
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": pressure_kpa, "pushes_on": "side_b"}]
    solved = part_solve.solve(path, mapped, setup(supports, loads), element_size_mm=5.0, shell=shell)
    _, _, d = abd_compliance(engine_laminate())
    q = pressure_kpa * 1e3
    beam = 5 * q * (LENGTH * 1e-3) ** 4 * d[0, 0] / 384  # per unit width, free to bend across
    middle = int(np.argmin(np.linalg.norm(solved.model.mesh.nodes - np.array([LENGTH / 2, WIDTH / 2, 0.0]) * 1e-3, axis=1)))
    assert abs(solved.displacements[middle][2]) / beam == pytest.approx(1.0, abs=0.01)
    total = q * LENGTH * WIDTH * 1e-6
    roller = next(s for s in solved.answer["supports"] if s["id"] == "S2")
    assert abs(roller["force_N"][2]) == pytest.approx(total / 2, rel=0.01)
    assert roller["force_N"][0] == pytest.approx(0.0, abs=1e-6 * total) and roller["force_N"][1] == pytest.approx(0.0, abs=1e-6 * total)
    assert roller["freedoms"] == ["z"] and "freedoms" not in solved.answer["supports"][0]  # named on both shells; pinned says nothing new


def test_the_reading_says_what_a_roller_leaves_free_and_a_held_freedom_in_words(drawn):
    path, mapped = drawn["strip"]
    rollers = [{"id": "S1", "on": on(edge_at(mapped, x=0.0), edge_at(mapped, x=LENGTH)), "holds": "held", "freedoms": ["z"]}]
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_b"}]
    reading = read_part_model(mapped, setup(rollers, loads))
    rigid = reading["supports_and_loads"]["rigid_body"]
    assert rigid["held"] is False and any("move along" in words for words in rigid["free_words"]), rigid
    assert reading["supports_and_loads"]["supports"][0]["freedoms"] == ["z"]
    assert "S1 held in z only on" in reading["says"]
    pinned_and_roller = [{"id": "S1", "on": on(edge_at(mapped, x=0.0)), "holds": "pinned"},
                         {"id": "S2", "on": on(edge_at(mapped, x=LENGTH)), "holds": "held", "freedoms": ["z"]}]
    assert read_part_model(mapped, setup(pinned_and_roller, loads))["supports_and_loads"]["rigid_body"]["held"] is True


@pytest.mark.parametrize("shell", SHELLS)
def test_a_roller_beside_a_pinned_end_lets_the_strip_slide_so_a_pull_along_it_goes_to_the_pinned_end_alone(drawn, shell):
    """A node held in z alone and a pinned node are two sets in every file we write (ADR-0193 amendment 5): once both were named
    HELD3, and CalculiX read the roller as pinned, so it carried the pull and a buckling twin of such a panel read thousands of times
    ours."""
    path, mapped = drawn["strip"]
    supports = [{"id": "S1", "on": on(edge_at(mapped, x=0.0)), "holds": "pinned"},
                {"id": "S2", "on": on(edge_at(mapped, x=LENGTH)), "holds": "held", "freedoms": ["z"]}]
    pull = 100.0
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 0.5, "pushes_on": "side_b"},
             {"id": "L2", "is": "edge force", "on": on(edge_at(mapped, x=LENGTH)), "force_N": [pull, 0.0, 0.0]}]
    solved = part_solve.solve(path, mapped, setup(supports, loads), element_size_mm=5.0, shell=shell)
    pinned, roller = (next(s for s in solved.answer["supports"] if s["id"] == k) for k in ("S1", "S2"))
    assert roller["force_N"][0] == pytest.approx(0.0, abs=1e-6 * pull)
    assert abs(pinned["force_N"][0]) == pytest.approx(pull, rel=1e-6)


def test_every_held_set_has_a_name_of_its_own():
    holds = {0: part_solve.Hold((1, 2, 3)), 1: part_solve.Hold((3,)), 2: part_solve.Hold((1, 2, 3, 4, 5, 6)), 3: part_solve.Hold((6,)),
             4: part_solve.Hold((1, 3))}
    names = {group.name: group.freedoms for group in held_groups(holds)}
    assert names == {"HELD6": (1, 2, 3, 4, 5, 6), "HELD3": (1, 2, 3), "HELDM13": (1, 3), "HELDM3": (3,), "HELDM6": (6,)}

def test_the_deck_and_both_input_files_hold_each_node_in_the_freedoms_its_supports_name(drawn, tmp_path):
    path, mapped = drawn["strip"]
    supports = [{"id": "S1", "on": on(edge_at(mapped, x=0.0)), "holds": "pinned"},
                {"id": "S2", "on": on(edge_at(mapped, x=LENGTH)), "holds": "held", "freedoms": ["z", "rx"]}]
    loads = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_b"}]
    stated = read_setup(mapped, setup(supports, loads))
    model = part_solve.build_model(path, mapped, stated, 10.0)
    owned, hold = held_nodes(model, stated)
    # the sets are named by the freedoms they hold, as every hold in the part's axes is since the join with ADR-0169 amendment 8
    sets = {group.name: (group.nodes, runs(group.freedoms)) for group in held_groups(hold)}
    assert set(sets) == {"HELD3", "HELDM34"} and sets["HELD3"][1] == [(1, 3)] and sets["HELDM34"][1] == [(3, 4)]  # z and rx: 3 and 4
    assert sorted(sets["HELDM34"][0].tolist()) == sorted(owned["S2"].tolist())
    applied = part_solve.applied_forces(model, stated)
    deck = part_solve.write_deck(model, stated, applied)
    assert "HELDM34, 3, 4" in deck.splitlines() and "HELD3, 1, 3" in deck.splitlines()
    abaqus = abaqus_file(model, stated, applied)
    assert "HELDM34, 3, 4" in abaqus.splitlines()
    ansys = ansys_file(model, stated, applied)
    assert {"D,N_HELDM34,UZ,0.", "D,N_HELDM34,ROTX,0."} <= set(ansys.splitlines()) and "D,N_HELDM34,UX,0." not in ansys.splitlines()
