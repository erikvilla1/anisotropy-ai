"""A turn about a flat wall's own normal held along an edge (ADR-0169 amendment 19). A thin wall has no such turn of its own: our shell
ties it to the wall's in-plane turning by a penalty alone (the drilling turn) and CalculiX's expanded shell by its knots, so holding it
does not hold the wall from turning in its plane. Counted as held, a panel free to slide in its plane whose sides hold it was left
turning in its plane against that penalty alone, and its lowest buckling factor was that turn's, not the panel's. On a made-up panel
300 by 200 mm, never on a practice problem: the loaded ends simply supported free in plane, the sides held out of plane and against the
two turns across the normal, with and without the turn about it, both ends pushed; the factors are the same, and our shell and
CalculiX agree."""

from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest
from test_plate_step import Drawn

from anisotropy_fea import part_solve
from anisotropy_fea.calculix import find_ccx
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_reading import read_part_model
from anisotropy_fea.part_rigid import flat_normals, held_rows
from anisotropy_fea.part_setup import check_part_setup

LENGTH, WIDTH, PUSH = 300.0, 200.0, 1000.0
LAYUP = [45, -45, 0, 90, 90, 0, -45, 45]
SIDES = (["z", "rx", "ry"], ["z", "rx", "ry", "rz"])


@pytest.fixture(scope="module")
def panel(tmp_path_factory):
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    path = Drawn(tmp_path_factory.mktemp("drill")).write(lambda occ: occ.addRectangle(0, 0, 0, LENGTH, WIDTH), "panel.step")
    return path, read_part_map(path)


def setup(mapped: dict, sides: list[str]) -> dict:
    def edge(x=None, y=None):
        return next(e["id"] for e in mapped["walls"][0]["edges"]
                    if (x is None or abs(e["centre_mm"][0] - x) < 1e-6) and (y is None or abs(e["centre_mm"][1] - y) < 1e-6))

    ends = [{"wall": "W1", "edge": edge(x=0.0)}, {"wall": "W1", "edge": edge(x=LENGTH)}]
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in LAYUP]}],
            "supports": [{"id": "S1", "on": ends, "holds": "simply supported, free in plane"},
                         {"id": "S2", "on": [{"wall": "W1", "edge": edge(y=0.0)}, {"wall": "W1", "edge": edge(y=WIDTH)}],
                          "holds": "held", "freedoms": sides}],
            "loads": [{"id": "L1", "is": "edge force", "on": [ends[0]], "force_N": [PUSH, 0, 0]},
                      {"id": "L2", "is": "edge force", "on": [ends[1]], "force_N": [-PUSH, 0, 0]}],
            "analysis": "buckling", "modes": 3}


def test_holding_the_turn_about_a_flat_walls_normal_leaves_its_buckling_factor_as_it_is(panel):
    path, mapped = panel
    factors = {}
    for sides in SIDES:
        stated = setup(mapped, sides)
        assert check_part_setup(mapped, stated)["state"] == "ready"
        solved = part_solve.solve(path, mapped, stated, element_size_mm=20.0)
        factors[len(sides)] = float(solved.answer["buckling"]["lowest_factor"])
        whole = next(c for c in solved.answer["checks"] if c["name"] == "held as a whole")
        # the turn in the plane is held at a corner as the two slides are, where no load pushes it
        assert len(whole["holds"]) == 3, whole
        # the mode is the panel's buckle out of its plane, not a turn of the whole panel in it
        assert np.abs(solved.mode_shape[:, 2]).max() == pytest.approx(np.abs(solved.mode_shape).max())
    assert factors[4] == pytest.approx(factors[3], rel=1e-9), factors


def test_the_second_solver_finds_the_same_factor_with_the_turn_about_the_normal_held(panel):
    if find_ccx() is None:
        pytest.skip("CalculiX is not installed")
    path, mapped = panel
    stated = setup(mapped, SIDES[1])
    ours = float(part_solve.solve(path, mapped, stated, element_size_mm=20.0).answer["buckling"]["lowest_factor"])
    theirs = float(part_solve.solve(path, mapped, stated, element_size_mm=20.0, shell="calculix")
                   .answer["buckling"]["lowest_factor"])
    assert theirs == pytest.approx(ours, rel=0.03), (ours, theirs)


def test_the_reading_says_the_panel_is_free_to_turn_in_its_plane(panel):
    _, mapped = panel
    for sides in SIDES:
        free = read_part_model(mapped, setup(mapped, sides))["supports_and_loads"]["rigid_body"]["free_words"]
        assert any(words.startswith("turn about an axis along +z") for words in free), (sides, free)


def test_a_turn_held_where_walls_meet_at_an_angle_still_counts():
    # two square elements folded along the line x = 0: the fold's nodes 1 and 2 lie in both planes, the others in one
    model = SimpleNamespace(mesh=SimpleNamespace(elements=np.array([[0, 1, 2, 3], [1, 4, 5, 2]])),
                            normals=np.array([[0.0, 0.0, 1.0], [1.0, 0.0, 0.0]]))
    flat = flat_normals(model, [0, 1, 2, 3, 4, 5])
    assert sorted(flat) == [0, 3, 4, 5]
    nodes = np.array([[-1, 0, 0], [0, 0, 0], [0, 1, 0], [-1, 1, 0], [0, 0, 1], [0, 1, 1]], dtype=float)
    held = {n: part_solve.Hold((6,)) for n in range(6)}  # rz everywhere
    rows = held_rows(nodes, held, nodes.mean(axis=0), 1.0, flat)
    # the flat nodes of the wall lying in x and y hold no turn; the fold's two and the other wall's (whose normal is x) hold rz
    assert len(rows) == 4 and np.allclose(rows[:, 5], 1.0)
