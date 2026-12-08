"""A path reads a part's answer along a straight line on a wall (ADR-0198 amendment 1, slice F8b of the FEA agent), as an Abaqus or an
Ansys path does: at evenly spaced points, the displacement, the lowest strength ratio and the force and moment per width, each taken as a
probe takes them. Along a cantilever strip under a tip force the moment per width falls as F (L - x) / b and the deflection follows
F x^2 (3L - x) / 6EI, on both shells; across the skin panel the pull per width sums to the pull, and a path along its holes' line lists
the points inside the holes as off the wall."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest
from test_part_probes import LENGTH, SHELLS, WIDTH, engine_laminate, setup
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import PartSetupRefused, check_part_setup
from anisotropy_fea.part_solve import PartSolveRefused

PAGE = Path(__file__).resolve().parents[2] / "tests/fixtures/part-page/skin-panel-surface.json"


@pytest.fixture(scope="module")
def strip(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("paths")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


@pytest.fixture(scope="module")
def panel(tmp_path_factory) -> tuple[Path, dict]:
    if gmsh_available() is None or find_ccx() is None:
        pytest.skip("Gmsh and CalculiX are needed")
    from part_library import LIBRARY
    from test_part_map import written

    page = json.loads(PAGE.read_text(encoding="utf-8"))
    return written(Drawn(tmp_path_factory.mktemp("panel")), next(p for p in LIBRARY if p.name == "skin-panel-surface")), page


def along(made: dict, start, end, points: int, ident: str = "A1") -> dict:
    made.setdefault("paths", []).append({"id": ident, "wall": "W1", "from_mm": list(start), "to_mm": list(end), "points": points})
    return made


@pytest.mark.parametrize("shell", SHELLS)
def test_a_path_along_a_cantilever_reads_its_moment_falling_to_the_tip_and_its_deflection_as_beam_theory(strip, shell):
    from anisotropy_engine.response import abd_compliance

    path, mapped = strip
    force = 1.0  # N down at the tip
    solved = part_solve.solve(path, mapped, along(setup(mapped, [0.0, 0.0, -force]), (20.0, 12.5, 0.0), (190.0, 12.5, 0.0), 18),
                              element_size_mm=5.0, shell=shell)
    read = solved.answer["paths"][0]
    assert read["length_mm"] == pytest.approx(170.0) and read["off_wall"] == 0 and len(read["points"]) == 18
    _, _, d = abd_compliance(engine_laminate())
    stiffness = WIDTH * 1e-3 / d[0, 0]  # EI = b / d11, N m^2
    for row in read["points"]:
        x = row["at_mm"][0]
        assert row["distance_mm"] == pytest.approx(x - 20.0, abs=1e-6)
        assert abs(row["M_N_mm_per_mm"][0]) == pytest.approx(force * (LENGTH - x) / WIDTH, rel=0.01), x
        deflection = force * (x * 1e-3) ** 2 * (3 * LENGTH * 1e-3 - x * 1e-3) / (6 * stiffness) * 1e3  # mm
        assert abs(row["displacement_mm"][2]) == pytest.approx(deflection, rel=0.02), x
    assert read["largest_displacement"]["distance_mm"] == pytest.approx(170.0)
    root = read["points"][0]
    assert read["lowest_strength_ratio"]["distance_mm"] == root["distance_mm"]  # the moment is largest at the root's end
    assert read["lowest_strength_ratio"]["value"] == root["lowest_strength_ratio"]
    assert {"ply", "face"} <= set(read["lowest_strength_ratio"])


def test_a_path_across_the_skin_panel_sums_its_pull_and_a_path_along_its_holes_reads_them_as_off_the_wall(panel):
    path, page = panel
    made = along(dict(page["setup"]), (100.0, 0.0, 0.0), (100.0, 80.0, 0.0), 41)
    made = along(made, (0.0, 40.0, 0.0), (200.0, 40.0, 0.0), 101, "A2")
    solved = part_solve.solve(path, page["read"]["map"], made, element_size_mm=2.8)
    across, length = solved.answer["paths"]
    Nx = np.array([row["N_N_per_mm"][0] for row in across["points"]])
    y = np.array([row["distance_mm"] for row in across["points"]])
    assert np.trapezoid(Nx, y) == pytest.approx(2000.0, rel=0.01)
    holes = {50.0: 5.0, 150.0: 8.0}  # centre x: radius, mm
    for row in length["points"]:
        x = row["at_mm"][0]
        inside = min(abs(x - c) - r for c, r in holes.items())
        if inside < -1.5:
            assert row["on_wall"] is False and "displacement_mm" not in row, x
        elif inside > 0.5:
            assert row["on_wall"] is True, x
    assert length["off_wall"] == sum(1 for row in length["points"] if not row["on_wall"]) >= 6


def test_the_check_and_the_solve_refuse_a_path_that_is_not_one(strip):
    path, mapped = strip
    with pytest.raises(PartSetupRefused, match="A1 starts where it ends"):
        check_part_setup(mapped, along(setup(mapped, [0.0, 0.0, -1.0]), (10.0, 10.0, 0.0), (10.0, 10.0, 0.0), 5))
    with pytest.raises(PartSetupRefused, match="A1's points is a whole number from 2 to 201"):
        check_part_setup(mapped, along(setup(mapped, [0.0, 0.0, -1.0]), (10.0, 10.0, 0.0), (50.0, 10.0, 0.0), 500))
    off = check_part_setup(mapped, along(setup(mapped, [0.0, 0.0, -1.0]), (10.0, 10.0, 5.0), (50.0, 10.0, 0.0), 5))
    assert [p["where"] for p in off["problems"]] == ["A1"] and "A1's start" in off["problems"][0]["says"]
    assert not check_part_setup(mapped, along(setup(mapped, [0.0, 0.0, -1.0]), (10.0, 10.0, 0.0), (50.0, 10.0, 0.0), 5))["problems"]
    with pytest.raises(PartSolveRefused, match="Path A1 does not cross wall W1"):
        part_solve.solve(path, mapped, along(setup(mapped, [0.0, 0.0, -1.0]), (300.0, 10.0, 0.0), (400.0, 10.0, 0.0), 5),
                         element_size_mm=10.0, shell="ours")
