"""A hold, a move, a turn or a pressure is put on the whole of its region: one said of a part of it, or changing along it, is asked about (VR-558,
ADR-0101 amendment 20). The messages are the page's too: tests/plate-part-of-region.test.ts."""

import json
import os
from pathlib import Path

import pytest

from anisotropy_api import planner
from anisotropy_api.plate_loads import load_question
from anisotropy_api.plate_proposals import plate_guard
from anisotropy_api.plate_words import page_patterns, part_reason

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"
CASES = json.loads((FIXTURES / "plate-part-of-region.json").read_text())
EDGES = ("Edge-Left", "Edge-Right", "Edge-Top", "Edge-Bottom", "Hole")
OFFER = {"regions": [{"name": n, "kind": "edge"} for n in EDGES] + [{"name": n, "kind": "area"} for n in ("Face", "Tab-Bottom", "Tab-Top")],
         "here": [], "force_unit": "N", "stress_unit": "MPa", "size": {"x": 120.0, "y": 350.0, "unit": "mm"}}


@pytest.mark.parametrize(("text", "region", "kind", "value", "unit", "dof", "want"), CASES, ids=[c[0] for c in CASES])
def test_a_part_of_a_region_is_asked_about_and_a_whole_one_stands(text, region, kind, value, unit, dof, want):
    tool = "pressure" if kind == "sine" else kind
    args = {"region": region, **({"dofs": [1, 2, 3, 4, 5, 6]} if kind == "hold" else {"value": value, "unit": unit})}
    args |= {"dof": dof} if kind == "move" else {"distribution": "sine"} if kind == "sine" else {}
    form = {"test": "plate", "units": "mm-MPa", "width": "120", "length": "350", "hole_diameter": "25", "tab_length": "40"}
    checked = planner.check_plan({"steps": [{"tool": tool, "args": args, "quote": text, "derived": None}], "question": None, "unread": []}, text,
                                 {"form": form, "plate": {"supports": [], "loads": [], "regions": []}})
    assert (not checked.reasons) == (want != "part"), checked.reasons
    if want != "part":  # and the line says where it was put, so a part this did not read is not taken in silence
        where = {"Face": "on the whole face", "Hole": "all around the hole"}.get(region, f"on the whole {region.split('-')[-1].lower()} {region.split('-')[0].lower()}")
        assert where in next(step["line"] for step in checked.steps if step.get("change")), checked.steps
    if kind == "move":
        return
    supports = [{"region": region, "directions": ["x", "y", "z"], "quote": text}] if kind == "hold" else []
    loads = [] if kind == "hold" else [{"region": region, "kind": "pressure", "direction": "normal", "sense": "as_signed", "value": value, "unit": unit, "quote": text,
                                        "distribution": "sine" if kind == "sine" else "uniform"}]
    kept = plate_guard({"supports": supports, "loads": loads}, text, OFFER)
    assert bool(kept.supports or kept.loads) == (want != "part"), kept.dropped


def test_the_question_names_the_words_and_the_way_to_load_a_part():
    text = "clamp the lower third of the left edge"
    asked = load_question([part_reason(text, text, "Edge-Left", "hold")])
    assert asked is not None and "third" in asked and "draw a box on the plate" in asked


def test_a_box_drawn_on_the_plate_is_loaded_by_its_name():
    text = "press the middle patch with 3 kPa"
    assert part_reason(text, text, "middle patch", "pressure") is None


def test_the_page_reads_the_same_patterns():
    """`lib/plate-part-words.json` is written from here: run with ANISOTROPY_WRITE_PLANNER_FIXTURES=1 after a change to them."""
    page, ours = FIXTURES.parent.parent / "lib" / "plate-part-words.json", json.dumps(page_patterns(), indent=1, ensure_ascii=False) + "\n"
    if os.environ.get("ANISOTROPY_WRITE_PLANNER_FIXTURES"):
        page.write_text(ours, encoding="utf-8")
    assert page.read_text(encoding="utf-8") == ours


def test_the_other_pair_s_length_beside_two_edges_is_a_part_of_them():  # the page reads this one as a move, which is open on main too
    text = "clamp the left and right edges 120 mm up"
    assert part_reason(text, text, "Edge-Left", "hold", {"width": 120.0, "length": 350.0})
    assert not part_reason("clamp the left and right edges, 350 mm each", "", "Edge-Left", "hold", {"width": 120.0, "length": 350.0})
