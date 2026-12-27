"""What a part's run takes that the sentence did not say (`part_run_lists.also_uses`, ADR-0251), read from the setup the run is sent."""

from __future__ import annotations

import ast
import copy
import math
from pathlib import Path

import pytest

from anisotropy_api import part_planner, part_run_lists, run_lists

from test_part_damage_plan import HELD, planned
from test_part_planner import PANEL_ASK, PANEL_PLAN, checked, offer, plan, step

PANEL = "skin-panel-surface"


def as_set_up(raw: dict = PANEL_PLAN, ask: str = PANEL_ASK) -> dict:
    """The setup a plan leaves, as the page holds it when the next sentence comes."""
    out = checked(raw, ask)
    assert out.ok, out.reasons
    return part_planner.change_part_setup(offer(PANEL).setup, part_planner.changes_of(out.steps))[0]


def both(raw: dict, ask: str, setup: dict | None = None) -> tuple[list[str], list[dict]]:
    out = checked(raw, ask, setup=setup)
    assert out.ok and not out.question, (out.reasons, out.question)
    read = offer(PANEL, setup)
    unused = part_run_lists.not_used(ask, out.steps, [u["quote"] for u in out.unread], read)
    return unused, part_run_lists.also_uses(ask, out.steps, unused, read)


def of(items: list[dict], how: str) -> list[str]:
    return [item["says"] for item in items if item["how"] == how]


def test_a_sentence_that_says_everything_leaves_only_the_library_and_the_standard_settings():
    _, uses = both(PANEL_PLAN, PANEL_ASK)
    assert {item["how"] for item in uses} == {"library", "standard"}
    assert "A ply thickness of 0.18288 mm for IM7 / 8552, the library's" in of(uses, "library")
    assert "The maximum stress criterion, as none was named" in of(uses, "standard")


def test_an_old_load_support_and_layup_are_shown_beside_a_new_load():
    ask = "Add 10 kPa on the top of W1 and solve it"
    raw = plan(step("pressure", "10 kPa on the top of W1", walls=["W1"], value="10", unit="kPa", side="side_a"), step("solve", "solve it"))
    _, uses = both(raw, ask, as_set_up())
    assert of(uses, "kept") == ["A 2 kN pull (+x) on the end at x = 200 mm, kept from before",
                                "Clamped on the end at x = 0 mm, kept from before",
                                "The layup of W1: IM7 / 8552 [0/90]2s, 0.18288 mm a ply, 0 degrees along x, kept from before"]


def test_a_load_the_plan_replaces_is_not_kept():
    ask = "pull the end at x = 200 with 3 kN and solve"
    raw = plan(step("force", "pull the end at x = 200 with 3 kN", edges=["end-x-high"], value="3", unit="kN", direction="+x"), step("solve", "solve"))
    _, uses = both(raw, ask, as_set_up())
    assert not any("pull" in says for says in of(uses, "kept")) and len(of(uses, "kept")) == 2


def test_a_ply_thickness_left_out_makes_the_librarys_a_stand_in_that_stays_open():
    ask = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve with a ply of 0.0075 in"
    unused, uses = both(plan(*PANEL_PLAN["steps"][:3], step("solve", "solve")), ask)
    assert any("0.0075 in" in words for words in unused)
    assert of(uses, "stand-in") == ["A ply thickness of 0.18288 mm for IM7 / 8552, the library's: the plan took none from your message"]


@pytest.mark.parametrize("load, says", [
    ({"is": "edge force", "on": [{"wall": "W1", "edge": "E?"}], "force_N": [-500, 0, 0]}, "A 500 N push (-x) on the end at x = 200 mm"),
    ({"is": "edge force", "on": [{"wall": "W1", "edge": "E?"}], "force_N": [0, 0, -1500]}, "A 1.5 kN force along -z on the end at x = 200 mm"),
    ({"is": "edge moment", "on": [{"wall": "W1", "edge": "E?"}], "moment_N_mm": [0, 2000, 0]}, "A 2 N·m moment about +y on the end at x = 200 mm"),
    ({"is": "point force", "wall": "W1", "at_mm": [100, 40, 0], "force_N": [0, 0, 50]}, "A 50 N force along +z at (100, 40, 0) mm on W1"),
    ({"is": "acceleration", "on": ["W1"], "acceleration_m_s2": [0, 0, -9.81]}, "An acceleration of 9.81 m/s² along -z on the own mass of W1"),
    ({"is": "pressure", "on": ["W1"], "pressure_kPa": 10, "pushes_on": "side_b"}, "A pressure of 10 kPa on side B of W1"),
    ({"is": "a kind the page adds later"}, "A load, a kind the page adds later"),
])
def test_every_kind_of_load_kept_is_said(load, says):
    setup = as_set_up()
    pulled = setup["loads"][0]["on"]
    setup["loads"] = [{"id": "L1", **{k: copy.deepcopy(pulled) if k == "on" and v and isinstance(v[0], dict) else v for k, v in load.items()}}]
    steps = [{"tool": "solve", "line": part_planner.LINES["solve as it stands"], "quote": "solve"}]
    kept = of(part_run_lists.also_uses("solve", steps, [], offer(PANEL, setup)), "kept")
    assert kept[0] == f"{says}, kept from before"


def test_a_criterion_a_finer_mesh_and_a_setting_not_known_here_are_said_when_kept():
    setup = {**as_set_up(), "criterion": "tsai_wu", "f12_star": -0.5, "refine": [{"id": "F1", "wall": "W1", "hole": "H1", "size_mm": 0.5}], "warp_mm": 2}
    steps = [{"tool": "solve", "line": "", "quote": "solve"}]
    uses = part_run_lists.also_uses("solve", steps, [], offer(PANEL, setup))
    assert {"The Tsai-Wu criterion with f12* = -0.5, kept from before", "A finer mesh at the places set: 0.5 mm at W1 H1, kept from before",
            "The setting warp mm: 2, kept from before"} <= set(of(uses, "kept"))
    assert len(of(uses, "standard")) == 1 and "mm away from those places, which the software sets" in of(uses, "standard")[0]


def test_a_load_whose_size_the_cases_set_is_not_said_to_keep_its_size():
    steps = [{"tool": "solve", "line": "", "quote": "solve", "sweep": {"what": "load", "load": "L1", "values": [1000, 2000]}}]
    kept = of(part_run_lists.also_uses("solve", steps, [], offer(PANEL, as_set_up())), "kept")
    assert kept[0] == "A pull (+x) on the end at x = 200 mm, its place kept from before and its size each case's"


def test_a_damaged_part_run_again_says_what_it_keeps_of_the_damage_and_the_patch():
    out = planned("make the hole 30 mm", {"damage": "30 mm"}, damaged=HELD)
    assert out.ok, out.reasons
    read = part_planner.read_offer(offer(PANEL).part_map, as_set_up(), HELD)
    kept = of(part_run_lists.also_uses("make the hole 30 mm", out.steps, [], read), "kept")
    assert "The damage in W1: right through the wall, centred at (100, 40, 0) mm, kept from before" in kept
    assert "The patch: 12 steps, kept from before" in kept


def test_a_plan_that_runs_nothing_has_no_list_and_the_setup_given_is_never_changed():
    setup = as_set_up()
    before = copy.deepcopy(setup)
    assert part_run_lists.also_uses("clamp it", [{"tool": "answer", "line": "", "quote": ""}], [], offer(PANEL, setup)) == []
    part_run_lists.also_uses("solve", [{"tool": "solve", "line": "", "quote": "solve"}], [], offer(PANEL, setup))
    assert setup == before


@pytest.mark.parametrize("before", [True, False])
def test_a_design_keeps_its_ply_material_only_from_a_layup_that_was_there_before(before):
    """The page's design contract first said "of the layup there before" of a layup the same sentence states."""
    find = "design W1 to a strength ratio of at least 1.5 with at most 16 plies"
    steps = [step("design", find, walls=["W1"], target="1.5", most_plies="16")]
    ask = find if before else f"{PANEL_ASK.removesuffix(' and solve')}, {find}"
    _, uses = both(plan(*([] if before else PANEL_PLAN["steps"][:3]), *steps), ask, as_set_up() if before else None)
    assert ("The ply material IM7 / 8552, of the layup there before" in of(uses, "kept")) is before
    assert bool(of(uses, "kept")) is before


def test_a_place_pointed_at_and_not_named_is_said_with_the_place_the_plan_took():
    """The page sends the sentence and never what is picked on the model, so "this edge" is the plan's own reading."""
    ask = "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull this edge with 2 kN, put 10 kPa on this wall and solve"
    steps = [*PANEL_PLAN["steps"][:2], step("force", "pull this edge with 2 kN", edges=["end-x-high"], value="2", unit="kN", direction="+x"),
             step("pressure", "put 10 kPa on this wall", walls=["W1"], value="10", unit="kPa", side="side_a"), step("solve", "solve")]
    unused, uses = both(plan(*steps), ask, None)
    assert unused == []
    assert of(uses, "place") == ["“this edge” is taken as the end at x = 200 mm: what is picked on the model is not read",
                                 "“this wall” is taken as W1: what is picked on the model is not read"]


@pytest.mark.parametrize("quote, said", [
    ("Pull this top edge with 2 kN", ["this top edge"]), ("clamp it here, then", ["here"]), ("hold these two edges", ["these two edges"]),
    ("solve this panel", []), ("this time pull the edge", []), ("the edge at x = 0", []), ("pull this edge-bonded strip", [])])
def test_only_words_that_point_at_a_place_are_listed(quote, said):
    lines = run_lists.pointed_at(quote, quote, part_run_lists.PLACES, "W1")
    assert lines == [f"“{words}” is taken as W1: what is picked on the model is not read" for words in said]


def test_every_value_the_software_sets_is_written_with_its_number():
    """The element size is the solve's own rule, held here to the solver's two constants, and a library material's line gives what the run takes."""
    source = ast.parse((Path(__file__).parents[2] / "fea/src/anisotropy_fea/part_solve.py").read_text(encoding="utf-8"))  # read, as the solver's
    # own packages are not the server's
    wanted = {"TARGET_ELEMENTS", "ACROSS_NARROWEST", "ROUND_A_HOLE", "default_element_size"}
    rule: dict = {"math": math}
    exec(compile(ast.Module([n for n in source.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") in wanted
                             or isinstance(n, ast.FunctionDef) and n.name in wanted], []), "part_solve", "exec"), rule)
    assert (part_run_lists.TARGET_ELEMENTS, part_run_lists.ACROSS_NARROWEST, part_run_lists.ROUND_A_HOLE) == (
        rule["TARGET_ELEMENTS"], rule["ACROSS_NARROWEST"], rule["ROUND_A_HOLE"])
    for part in (PANEL, "wing-box-surfaces", "plate-two-holes", "z-stringer-surfaces"):
        part_map = offer(part).part_map
        assert part_run_lists.element_size_mm(part_map) == rule["default_element_size"](part_map)[0]
    uses = part_run_lists.also_uses("solve", [{"tool": "solve", "line": "", "quote": "solve"}], [], offer(PANEL, as_set_up()))
    material, = (said for said in of(uses, "library") if "strengths" in said)
    assert "E1 158.5 GPa" in material and "G23 = E2 / 3 = 2.988 GPa" in material and "F1t 2501 MPa" in material
    assert all(any(c.isdigit() for c in said) for kind in ("library", "stand-in") for said in of(uses, kind))
