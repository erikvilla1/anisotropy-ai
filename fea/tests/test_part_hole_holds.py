"""A part held at its holes' bores (ADR-0171 amendment 20, ADR-0187): the setup the part planner makes when a sentence holds a rib at
its spar holes, a piece of each whole hole with a support on those pieces, solved. On a made-up rib drawn by a recipe (a NACA 0015
outline of 320 mm chord, 18 mm spar holes at 80 and 220 mm, a 24 mm hole between: `airfoil-rib-holes` in the planner's fixtures),
never on a practice problem. The proofs are the balance of forces and the order of stiffness: the two bores carry all of a pressure
on the rib, a bore pinned lets the rib turn about it where a clamped one does not, and the 24 mm hole left free carries nothing."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np
import pytest

from anisotropy_fea import part_recipe, part_solve
from anisotropy_fea.mesher import gmsh_available

pytestmark = pytest.mark.skipif(gmsh_available() is None, reason="Gmsh is not available")

FIXTURE = Path(__file__).parents[2] / "tests" / "fixtures" / "part-agent" / "airfoil-rib-holes.json"
SIZE = 6.0
LAYUP = [0, 45, -45, 90, 90, -45, 45, 0]


@pytest.fixture(scope="module")
def rib(tmp_path_factory) -> tuple[Path, dict]:
    from test_part_map import AGENT_RECIPES

    path = tmp_path_factory.mktemp("rib") / "rib.step"
    mapped = part_recipe.draw_recipe(part_recipe.read_recipe(AGENT_RECIPES["airfoil-rib-holes"]), path).part_map
    assert [h["diameter_mm"] for h in mapped["walls"][0]["holes"]] == [18.0, 24.0, 18.0]
    assert [h["id"] for h in json.loads(FIXTURE.read_text(encoding="utf-8"))["walls"][0]["holes"]] == ["H1", "H2", "H3"]
    return path, mapped


def setup(holds: str, holes=("H1", "H3")) -> dict:
    pieces = [{"id": f"C{n}", "wall": "W1", "hole": h} for n, h in enumerate(holes, start=1)]
    return {"schema": "anisotropy.part-setup.v1",
            "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                         "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in LAYUP]}],
            "pieces": pieces, "supports": [{"id": "S1", "on": [{"piece": p["id"]} for p in pieces], "holds": holds}],
            "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 2.0, "pushes_on": "side_a"}]}


def test_a_rib_clamped_at_its_two_spar_holes_carries_the_whole_pressure_at_those_bores(rib):
    path, mapped = rib
    solved = part_solve.solve(path, mapped, setup("clamped"), element_size_mm=SIZE)
    (support,) = solved.answer["supports"]
    total = 2.0e-3 * mapped["walls"][0]["area_mm2"]  # 2 kPa = 0.002 N/mm2 on the rib's area less its holes
    assert abs(support["force_N"][2]) == pytest.approx(total, rel=0.01)
    assert support["force_N"][:2] == pytest.approx([0.0, 0.0], abs=1e-6 * total)
    nodes = solved.model.mesh.nodes * 1e3
    moved = np.abs(solved.displacements[:, 2])
    for x, r in ((80.0, 9.0), (220.0, 9.0)):  # every node on a held bore stays put
        on_bore = np.abs(np.hypot(nodes[:, 0] - x, nodes[:, 1]) - r) < 1e-3
        assert on_bore.sum() >= 8 and moved[on_bore].max() == 0.0
    middle = np.abs(np.hypot(nodes[:, 0] - 150.0, nodes[:, 1]) - 12.0) < 1e-3  # the 24 mm hole between is free
    assert middle.sum() >= 8 and moved[middle].max() > 0.0
    assert solved.answer["displacement"]["at_mm"][0] > 220.0 or solved.answer["displacement"]["at_mm"][0] < 80.0, \
        "the rib moves most out at its nose or its tail, past the spars"


def test_a_rib_pinned_at_its_spar_holes_moves_more_than_one_clamped_there(rib):
    path, mapped = rib
    clamped = part_solve.solve(path, mapped, setup("clamped"), element_size_mm=SIZE).answer["displacement"]["largest_mm"]
    pinned = part_solve.solve(path, mapped, setup("pinned"), element_size_mm=SIZE).answer["displacement"]["largest_mm"]
    assert pinned > clamped > 0.0
