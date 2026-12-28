"""A ply thickness the sentence states is the one the run takes, or the plan does not stand (`ply_thickness`, ADR-0171 amendment 36)."""

from __future__ import annotations

import copy

import pytest

from anisotropy_api import part_planner as pp
from anisotropy_api import ply_thickness
from anisotropy_api.planner import decimal_points

from part_check import empty
from test_part_planner import PANEL_PLAN, checked, plan, step

REST = ", clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve"
LAY = "Lay up IM7/8552 [0/90]2s on all walls"


def panel(sentence: str, **layup) -> dict:
    """The panel's plan with the layup step given these values and quoting the sentence up to its supports."""
    first = step("layup", sentence.split(", clamp")[0], walls=["all"], material="im7-8552", layup="[0/90]2s", **layup)
    return plan(first, *copy.deepcopy(PANEL_PLAN["steps"][1:]))


@pytest.mark.parametrize("words, said", [
    (" with 0.15 mm plies", "0.15 mm"), (" with 0,15 mm plies", "0.15 mm"), (", plies of 0.0075 in", "0.0075 in"), (", each ply 0.0075 in thick", "0.0075 in"),
    (", ply thickness = 0.131 mm", "0.131 mm"), (", ply t=.131 mm", "0.131 mm"), (", 0.0052-in-thick plies", "0.0052 in"), (", 0.2 mm a ply", "0.2 mm"),
    (", 0.15 mm each", "0.15 mm"), (", 0.2 mm per ply", "0.2 mm"), (", a ply thickness of 0.0052 inches", "0.0052 in"), (", plies 0.006\" thick", "0.006 in"),
    (", 5 mil plies", "5 mil"), (", plies 125 microns thick", "125 µm"), (", every ply is 0.0060 in. thick", "0.006 in"), (", plies of 0.125", "0.125"),
    (", every ply measured to be 0.19 mm", "0.19 mm"), (", ply thickness changed from 0.18288 mm to 0.2 mm", "0.2 mm")])
def test_a_ply_thickness_the_plan_leaves_out_stops_it_whatever_the_wording(words, said):
    sentence = decimal_points(LAY + words + REST)  # as `make_part_plan` hands it on
    out = checked(panel(sentence), sentence)
    assert not out.ok and out.steps == []
    assert any(f"the sentence gives plies {said} thick, and this step lays them up at 0.18288 mm (the library's ply)" in r for r in out.reasons), out.reasons


@pytest.mark.parametrize("words, value, unit, mm", [(" with 0.15 mm plies", "0.15", "mm", 0.15), (", plies of 0.0075 in", "0.0075", "in", 0.1905)])
def test_a_ply_thickness_the_step_gives_stands_and_reaches_the_setup(words, value, unit, mm):
    out = checked(panel(LAY + words + REST, value=value, unit=unit), LAY + words + REST)
    assert out.ok, out.reasons
    assert out.steps[0]["change"]["thickness_mm"] == pytest.approx(mm)


def test_another_length_of_the_sentence_taken_for_the_ply_thickness_stops_the_plan():
    said = LAY + " with 0.15 mm plies and tabs 1.5 mm thick" + REST
    out = checked(panel(said, value="1.5", unit="mm"), said)
    assert not out.ok and "the sentence gives plies 0.15 mm thick" in " ".join(out.reasons)


@pytest.mark.parametrize("words", ["", " with the library's ply thickness", ", 8 plies", " (ply 1 at the bottom)"])
def test_a_sentence_that_states_no_thickness_is_not_stopped(words):
    out = checked(panel(LAY + words + REST), LAY + words + REST)
    assert out.ok, out.reasons


def test_a_laminates_whole_thickness_left_out_stops_the_plan_and_one_the_library_rounds_to_does_not():
    said = LAY + ", 0.1 in thick in total" + REST
    out = checked(panel(said), said)
    assert not out.ok and "the sentence gives 0.1 in thick, and this step's 8 plies at 0.18288 mm" in " ".join(out.reasons)
    said = LAY + ", 1.5 mm thick in total" + REST  # 8 x 0.18288 = 1.463 mm
    assert checked(panel(said), said).ok


def test_a_run_with_no_layup_step_stops_when_the_setup_has_other_plies_and_stands_when_it_has_these():
    laid = checked(PANEL_PLAN, "Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull the end at x = 200 with 2 kN and solve")
    setup, _ = pp.change_part_setup(empty(), pp.changes_of(laid.steps))
    said = "With 0.15 mm plies, solve it again"
    out = checked(plan(step("solve", "solve it again")), said, setup=setup)
    assert not out.ok and "no step of the plan sets them: the plies would stay 0.18288 mm" in " ".join(out.reasons)
    assert not checked(plan(step("solve", "solve it again")), "With 0.2 mm plies, solve it again", setup=setup).ok  # not 0.183 mm rounded
    said = "With the 0.183 mm plies, solve it again"  # as many decimals as the sentence writes
    assert checked(plan(step("solve", "solve it again")), said, setup=setup).ok


# ------------------------------------------------------------------------------------------------ two layups, and the reader alone

def laid(*steps):
    return [ply_thickness.Laid(n, quote, layup, tuple(ply_thickness.Decimal(t) for t in mm), words, 8, own)
            for n, (quote, layup, mm, words, own) in enumerate(steps, start=1)]


WEB = "Lay up the web in IM7/8552 [0/90]2s with 0.15 mm plies"
FLANGE = "the flanges in AS4/8552 [45/-45]2s with 0.2 mm plies"


@pytest.mark.parametrize("web, flange, steps", [
    (("0.15", True), ("0.2", True), []), (("0.18288", False), ("0.2", True), [1]), (("0.15", True), ("0.18288", False), [2]),
    (("0.2", True), ("0.15", True), [1, 2]), (("0.18288", False), ("0.18288", False), [1, 2])])
def test_two_materials_each_with_its_own_ply_thickness(web, flange, steps):
    plan_steps = laid((WEB, "[0/90]2s", [web[0]], f"{web[0]} mm", web[1]), (FLANGE, "[45/-45]2s", [flange[0]], f"{flange[0]} mm", flange[1]))
    assert [at for at, _ in ply_thickness.left_out(f"{WEB} and {FLANGE}, then solve", plan_steps, [])] == steps


def test_a_thickness_of_one_layup_does_not_stop_the_other_that_states_none():
    flange = "the flanges in IM7/8552 [45/-45]2s"
    for quote in (WEB, "Lay up the web in IM7/8552 [0/90]2s"):  # the quote holds the thickness, or stops before it
        steps = laid((quote, "[0/90]2s", ["0.15"], "0.15 mm", True), (flange, "[45/-45]2s", ["0.18288"], "the library's", False))
        assert ply_thickness.left_out(f"{WEB} and {flange}, then solve", steps, []) == []
        steps = laid((quote, "[0/90]2s", ["0.18288"], "the library's", False), (flange, "[45/-45]2s", ["0.18288"], "the library's", False))
        assert [at for at, _ in ply_thickness.left_out(f"{WEB} and {flange}, then solve", steps, [])] == [1]


@pytest.mark.parametrize("said", [
    "why is ply 4 in compression?", "a flush patch in 4 steps of 2 plies, 12 mm each", "2 plies at 12 mm from the edge", "adhesive film ply 0.2 mm thick",
    "damaged 20 mm across and 5 plies deep from side A at x = 100 mm", "3 steps of 1 ply each: 15 mm, 15 mm and 40 mm long", "drop 2 plies every 10 mm",
    "a 25 mm hole through all 19 plies", "a patch of 11 plies, 13 in across", "add two more 45 degree plies, one on each face"])
def test_lengths_that_are_no_plys_thickness_are_not_read_as_one(said):
    assert ply_thickness.stated(decimal_points(said)) == []


def test_a_thickness_stated_in_the_latest_change_takes_the_place_of_the_one_before_it():
    said = "[0/90]s with 0.15 mm plies. Make it 0.2 mm plies"
    assert [s.words for s in ply_thickness.stated(said)] == ["0.15 mm", "0.2 mm"]
    assert [s.words for s in ply_thickness.stated(said, said.index("Make"))] == ["0.2 mm"]
