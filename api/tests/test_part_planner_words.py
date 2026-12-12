"""The part planner reads the ways engineers commonly state a support, a unit, a criterion, a load and a layup (practice step D, the
first practice score's general gaps, FINDINGS part 2): the supports library's words for a support kind (ADR-0216), a pressure in bar,
Tsai-Wu with its interaction term, a load per unit of width, a count of plies at one angle and a woven ply named by its weave. Each on a
made-up panel, 200 by 80 mm (`skin-panel-surface`), never on a practice problem."""

from __future__ import annotations

import pytest
from test_part_planner import checked, offer, plan, step

from anisotropy_api import part_planner as pp


@pytest.mark.parametrize(("words", "holds"), [
    ("the long edges rest on two stiff frames", "simply supported"),
    ("the far edge is latched shut", "simply supported"),
    ("the panel sits on its frame along both long edges", "simply supported"),
    ("one end is gripped in the jaws", "clamped"),
    ("the end is built in", "clamped"),
    ("the edge is hinged", "pinned"),
])
def test_a_support_named_in_the_supports_librarys_words_is_set_as_that_kind(words, holds):
    out = checked(plan(step("hold", words, edges=["end-y-low"], holds=holds), service=None), words)
    assert out.ok, out.reasons
    assert out.steps[0]["change"]["holds"] == holds


def test_a_support_the_words_do_not_name_is_still_refused():
    words = "the long edge carries the panel"
    out = checked(plan(step("hold", words, edges=["end-y-low"], holds="simply supported"), service=None), words)
    assert not out.ok and any("does not say the edges are simply supported" in r for r in out.reasons)


@pytest.mark.parametrize(("value", "unit", "kpa", "words"), [
    ("0.35", "bar", 35.0, "0.35 bar (35 kPa)"), ("150", "mbar", 15.0, "150 mbar (15 kPa)")])
def test_a_pressure_in_bar_or_millibar_is_taken_by_its_exact_factor(value, unit, kpa, words):
    ask = f"put a head of {value} {unit} on the panel pushing on side A"
    out = checked(plan(step("pressure", ask, walls=["W1"], value=value, unit=unit, side="side_a"), service=None), ask)
    assert out.ok, out.reasons
    assert out.steps[0]["change"]["pressure_kPa"] == pytest.approx(kpa, rel=1e-12)
    assert out.steps[0]["line"].startswith(f"A pressure of {words}")


@pytest.mark.parametrize("words", ["judge the plies by Tsai-Wu with the interaction term taken as -0.4",
                                   "use Tsai-Wu, f12* = -0.4", "strength ratios by Tsai-Wu (F12 star of -0.4)"])
def test_tsai_wu_is_set_with_the_interaction_term_the_sentence_writes(words):
    out = checked(plan(step("criterion", words, criterion="tsai_wu"), service=None), words)
    assert out.ok, out.reasons
    change = out.steps[0]["change"]
    assert change["criterion"] == "tsai_wu" and change["f12_star"] == -0.4
    assert out.steps[0]["line"] == "Strength ratios by Tsai-Wu, its interaction term f12* = -0.4 as the sentence gives it"
    setup, _ = pp.change_part_setup({"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []},
                                    pp.changes_of(out.steps))
    assert setup["criterion"] == "tsai_wu" and setup["f12_star"] == -0.4
    again, _ = pp.change_part_setup(setup, [{"action": "criterion", "criterion": "tsai_hill"}])
    assert again["criterion"] == "tsai_hill" and "f12_star" not in again, "the interaction term goes with Tsai-Wu"


def test_tsai_wu_with_no_interaction_term_is_asked_back_and_one_outside_its_range_is_refused():
    words = "judge the plies by Tsai-Wu"
    out = checked(plan(step("criterion", words, criterion="tsai_wu"), service=None), words)
    assert out.question is not None and "interaction term f12*" in out.question and out.question.endswith("?")
    words = "judge the plies by Tsai-Wu with f12* = 1.5"
    out = checked(plan(step("criterion", words, criterion="tsai_wu"), service=None), words)
    assert not out.ok and any("strictly between -1 and 1" in r for r in out.reasons)


@pytest.mark.parametrize(("edges", "value", "unit", "written", "newtons"), [
    (["end-x-high"], "25", "N/mm", "25 N per mm of width", 2000.0),       # the 80 mm end
    (["end-y-high"], "4", "N/mm", "4 N/mm along it", 800.0),              # the 200 mm side, pulled along +y
    (["end-x-high"], "100", "lbf/in", "100 lbf/in of width", None),
])
def test_an_edge_load_per_unit_width_is_the_total_over_the_edges_length(edges, value, unit, written, newtons):
    ask = f"pull the edge with {written}"
    direction = "+y" if edges == ["end-y-high"] else "+x"
    out = checked(plan(step("force", ask, edges=edges, value=value, unit=unit, direction=direction), service=None), ask)
    assert out.ok, out.reasons
    force = out.steps[0]["change"]["force_N"]["xyz".index(direction[1])]
    if newtons is None:  # 100 lbf/in over 80 mm
        newtons = 100 * 4.4482216152605 / 25.4 * 80
    assert force == pytest.approx(newtons, rel=1e-9)
    assert "of width over the edges'" in out.steps[0]["line"] and "N in all" in out.steps[0]["line"]


def test_a_load_per_width_the_sentence_does_not_write_so_is_refused():
    ask = "pull the edge with 25 N"
    out = checked(plan(step("force", ask, edges=["end-x-high"], value="25", unit="N/mm", direction="+x"), service=None), ask)
    assert not out.ok and any("does not write 25 N per mm" in r for r in out.reasons)


def test_a_count_of_woven_plies_at_warp_and_fill_is_a_stack_at_the_warp_and_a_tape_is_asked_for_brackets():
    ask = "lay the panel up with eight plies of the T650/5320-1 plain weave fabric, all at 45/-45"
    out = checked(plan(step("layup", ask, walls=["all"], material="t650-5320-1-pw", layup="eight plies of the T650/5320-1 plain weave "
                            "fabric, all at 45/-45"), service=None), ask)
    assert out.ok, out.reasons
    assert out.steps[0]["change"]["angles"] == [45.0] * 8
    ask = "lay the panel up with 6 plies of IM7/8552 at 0/90"
    out = checked(plan(step("layup", ask, walls=["all"], material="im7-8552", layup="6 plies of IM7/8552 at 0/90"), service=None), ask)
    assert not out.ok and any("material is a tape: write the stack in brackets" in r for r in out.reasons)
    ask = "lay the panel up with 6 plies of IM7/8552 all at 45 degrees"
    out = checked(plan(step("layup", ask, walls=["all"], material="im7-8552", layup="6 plies of IM7/8552 all at 45 degrees"),
                       service=None), ask)
    assert out.ok and out.steps[0]["change"]["angles"] == [45.0] * 6


def test_a_ply_called_woven_names_the_woven_material_of_its_fibre_and_resin_not_the_tape():
    ask = "lay it up [0/45]2s in the AS4/8552 plain weave"
    out = checked(plan(step("layup", ask, walls=["all"], material="as4-8552s-pw", layup="[0/45]2s"), service=None), ask)
    assert out.ok, out.reasons
    out = checked(plan(step("layup", ask, walls=["all"], material="as4-8552", layup="[0/45]2s"), service=None), ask)
    assert not out.ok and any("names AS4 PW / 8552S, the woven ply, not the tape AS4 / 8552" in r for r in out.reasons)
    ask = "lay it up [0/45]2s in AS4/8552 with 0.19 mm plies"
    out = checked(plan(step("layup", ask, walls=["all"], material="as4-8552", layup="[0/45]2s", value="0.19", unit="mm"),
                       service=None), ask)
    assert out.ok, "a tape named with no word of a weave stays the tape"


def test_a_flat_panels_long_edges_are_named_edges_and_its_short_ones_ends():
    """ADR-0171 amendment 14. The panel 200 by 80 mm: the groups across its length are its ends, the groups across its width its long
    edges, so "its two long edges rest on frames" is not planned as "the end at y = 0 mm and the end at y = 80 mm"."""
    groups = offer("skin-panel-surface").groups
    assert groups["end-x-low"].words == "the end at x = 0 mm" and groups["end-x-high"].words == "the end at x = 200 mm"
    assert groups["end-y-low"].words == "the edge at y = 0 mm" and groups["end-y-high"].words == "the edge at y = 80 mm"
    words = "its two long edges rest on frames"
    out = checked(plan(step("hold", words, edges=["end-y-low", "end-y-high"], holds="simply supported"), service=None), words)
    assert out.ok, out.reasons
    assert "the edge at y = 0 mm and the edge at y = 80 mm" in out.steps[0]["line"]


def test_a_count_of_plies_is_said_once_in_its_line_with_the_angle_each_ply_lies_at():
    """ADR-0171 amendment 14. A layup the sentence writes as a count is not copied after the material's name, where it read "with T650
    PW / 5320-1 eight plies of the T650/5320-1 plain weave fabric, all at 0/90: 8 plies of ..."."""
    ask = "lay the panel up with eight plies of the T650/5320-1 plain weave fabric, all at 0/90"
    out = checked(plan(step("layup", ask, walls=["all"], material="t650-5320-1-pw", layup="eight plies of the T650/5320-1 plain weave "
                            "fabric, all at 0/90"), service=None), ask)
    assert out.ok, out.reasons
    line = out.steps[0]["line"]
    assert "plain weave" not in line and line.count("plies") == 1, line
    assert ": 8 plies of " in line and "each at 0 degrees (a woven ply, its warp at 0 degrees), from side A" in line
