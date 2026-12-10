"""A part's shape judged before it is analysed (ADR-0208 amendment 1): a hole near an edge, holes close, a hole large for the width and
a size that reads as another unit, on a part stated in sizes and on a part's map; a sound part has nothing to say."""

import copy
import json
from pathlib import Path

import pytest

from anisotropy_engine.shape_standing import SITUATIONS, drawn_standing, map_standing

PARTS = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "part-agent"


def drawn(length=300, width=60, holes=((10, 30, 150),)):
    return {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": length, "width_mm": width},
            "holes": [{"diameter_mm": d, "at_mm": [x, y]} for d, x, y in holes]}


def verdicts(standing):
    return {c["name"]: c["verdict"] for c in standing["checks"]}


def test_an_open_hole_coupon_six_diameters_wide_is_sound():
    standing = drawn_standing(drawn())
    assert standing["situations"] == [] and verdicts(standing) == {"edge distance": "pass", "hole spacing": "not run", "hole width": "pass",
                                                                   "units": "pass"}


@pytest.mark.parametrize(("part", "situations"), [
    (drawn(holes=((10, 30, 15),)), ["hole-near-edge"]),  # 15 mm from the end: 1.5 diameters
    (drawn(width=200, holes=((10, 100, 100), (10, 100, 125))), ["holes-close"]),  # 25 mm apart: 2.5 diameters
    (drawn(width=36, holes=((10, 18, 150),)), ["hole-near-edge", "hole-large-for-width"]),  # 3.6 wide, 1.8 from each side
    (drawn(length=11.8, width=2.36, holes=((0.39, 1.18, 5.9),)), ["size-looks-like-another-unit"]),  # inches read as millimetres
    (drawn(length=300_000, width=60_000, holes=((10_000, 30_000, 150_000),)), ["size-looks-like-another-unit"]),  # millimetres as metres
])
def test_each_trap_sets_its_situation_and_no_other(part, situations):
    assert drawn_standing(part)["situations"] == situations


def test_the_edge_a_hole_is_near_is_the_one_beside_it_square_to_it():
    standing = drawn_standing(drawn(holes=((10, 30, 15),)))
    warned = next(c for c in standing["checks"] if c["verdict"] == "warn")
    assert warned["where"] == ["W1", "H1", "E1"] and "15 mm from edge E1, 1.5 times its diameter" in warned["says"]


def test_every_situation_is_set_by_a_case():
    found = set()
    for part in (drawn(holes=((10, 30, 15),)), drawn(width=200, holes=((10, 100, 100), (10, 100, 125))), drawn(width=36, holes=((10, 18, 150),)),
                 drawn(length=8, width=3, holes=())):
        found.update(drawn_standing(part)["situations"])
    assert found == set(SITUATIONS)


def test_a_map_is_judged_as_its_sizes_are_drawn():
    panel = json.loads((PARTS / "skin-panel-surface.json").read_text(encoding="utf-8"))
    assert map_standing(panel)["situations"] == []
    near = copy.deepcopy(panel)
    near["walls"][0]["holes"][0]["centre_mm"] = [50.0, 12.0, 0.0]
    standing = map_standing(near)
    assert standing["situations"] == ["hole-near-edge"]
    assert "12 mm from edge E1, 1.2 times its diameter" in next(c for c in standing["checks"] if c["verdict"] == "warn")["says"]


def test_a_solid_map_reads_its_edges_by_their_facing():
    plate = json.loads((PARTS / "plate-two-holes.json").read_text(encoding="utf-8"))
    assert map_standing(plate)["situations"] == []
    near = copy.deepcopy(plate)
    near["walls"][0]["holes"][1]["centre_mm"] = [185.0, 40.0, 3.0]  # 15 mm from the end at x = 200, 16 mm across
    assert map_standing(near)["situations"] == ["hole-near-edge"]


def test_a_wall_that_is_not_flat_or_a_hole_that_is_not_round_is_not_judged():
    panel = json.loads((PARTS / "skin-panel-surface.json").read_text(encoding="utf-8"))
    bent = copy.deepcopy(panel)
    bent["walls"][0]["shape"] = {"is": "curved"}
    bent["walls"][0]["holes"][0]["centre_mm"] = [50.0, 5.0, 0.0]
    assert verdicts(map_standing(bent))["edge distance"] == "not run"
    other = copy.deepcopy(panel)
    for hole in other["walls"][0]["holes"]:
        hole.update({"is": "other", "diameter_mm": None})
    assert map_standing(other)["situations"] == []
