"""A wall's lowest strength ratio beside a point where the model's stress has no finite value is given with its lowest away from every
such point (ADR-0182 amendment 20), so the answer can lead with "not known" and still say what the rest of the wall reads. On a
made-up strip 200 by 40 mm clamped along both long sides with a point force on its middle line, never on a practice problem."""

from __future__ import annotations

import pytest
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map

LENGTH, WIDTH = 200.0, 40.0


@pytest.fixture(scope="module")
def strip(tmp_path_factory):
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("away")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "strip.step")
    return path, read_part_map(path)


def setup(mapped: dict, at_x: float) -> dict:
    sides = [{"wall": "W1", "edge": e["id"]} for e in mapped["walls"][0]["edges"] if abs(abs(e["centre_mm"][1] - WIDTH / 2) - WIDTH / 2) < 1e-6]
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in [0, 45, -45, 90, 90, -45, 45, 0]]}],
            "supports": [{"id": "S1", "on": sides, "holds": "clamped"}],
            "loads": [{"id": "L1", "is": "point force", "wall": "W1", "at_mm": [at_x, WIDTH / 2, 0.0], "force_N": [0.0, 0.0, -20.0]}]}


def test_a_lowest_beside_a_point_force_comes_with_the_walls_lowest_away_from_it(strip):
    path, mapped = strip
    # the force on the middle line, midway: the lowest lies beside it
    wall = part_solve.solve(path, mapped, setup(mapped, LENGTH / 2), element_size_mm=5.0).answer["walls"][0]
    assert wall["not_known"]["is"] == "point force", wall
    away = wall["away"]
    assert away is not None and away["lowest_strength_ratio"] > wall["lowest_strength_ratio"], (wall["lowest_strength_ratio"], away)
    assert {"ply", "angle_degrees", "at_mm", "mode"} <= set(away)
    assert abs(away["at_mm"][0] - LENGTH / 2) > 1.0 or abs(away["at_mm"][1] - WIDTH / 2) > 1.0, "read off the force's own elements"



def test_away_is_given_exactly_where_the_lowest_is_not_known(strip):
    path, mapped = strip
    stated = setup(mapped, LENGTH / 2)
    stated["loads"] = [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 50.0, "pushes_on": "side_a"}]
    wall = part_solve.solve(path, mapped, stated, element_size_mm=5.0).answer["walls"][0]
    assert ("away" in wall) == (wall.get("not_known") is not None), wall
    if "away" in wall:  # the clamp's ends beside the free ends: the rest of the wall is read off them
        assert wall["away"]["lowest_strength_ratio"] >= wall["lowest_strength_ratio"]
