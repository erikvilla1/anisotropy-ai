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


# ---------------------------------------------------------------------------------------- how far the tip moves (amendment 15)

def _cantilever(name: str, ask: str, asked: str, edges: list[str], *extra) -> object:
    raw = plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
               step("hold", "clamp the end at x = 0", edges=edges, holds="clamped"),
               step("force", "push the end at x = 200 down with 20 N", edges=["end-x-high"], value="20", unit="N", direction="-z"),
               *extra, step("solve", asked), step("answer", asked, question=asked))
    return checked(raw, f"Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, push the end at x = 200 down with 20 N. {ask}", name)


@pytest.mark.parametrize(("ask", "said"), [("What is the tip deflection?", "tip deflection"),
                                           ("How far does the free end move?", "How far does the free end"),
                                           ("What is the displacement at the tip?", "displacement at the tip"),
                                           ("How much will the free-end deflect?", "free-end deflect")])
def test_how_far_the_tip_moves_is_read_at_the_middle_of_the_end_no_support_holds(ask, said):
    out = _cantilever("skin-panel-surface", ask, ask, ["end-x-low"])
    assert out.ok, out.reasons
    probe = next(s for s in out.steps if s["tool"] == "probe")
    assert probe["quote"] == said
    assert probe["change"]["wall"] == "W1" and probe["change"]["at_mm"] == [200.0, 40.0, 0.0]
    assert probe["line"].startswith("The tip, the end no support holds: read the middle of W1's edge at the end at x = 200 mm")
    assert [s["tool"] for s in out.steps].index("probe") < [s["tool"] for s in out.steps].index("solve")
    assert next(s for s in out.steps if s["tool"] == "solve")["line"].startswith("Solve the part: how far each point read moves")


def test_the_tip_of_a_part_of_several_walls_is_read_on_the_wall_with_the_longest_edge_there():
    out = _cantilever("i-beam-surfaces", "What is the tip deflection?", "What is the tip deflection?", ["end-x-low"])
    assert out.ok, out.reasons
    probe = next(s for s in out.steps if s["tool"] == "probe")
    assert probe["change"]["wall"] == "W1" and probe["change"]["at_mm"] == [200.0, 0.0, 20.0], "the web's middle, not a flange's"


def test_no_tip_probe_where_the_words_ask_none_a_step_reads_a_point_or_the_free_end_is_not_one():
    largest = _cantilever("skin-panel-surface", "What is the largest deflection?", "What is the largest deflection?", ["end-x-low"])
    assert largest.ok and not any(s["tool"] == "probe" for s in largest.steps), "a load at the tip and the largest deflection asked"
    own = _cantilever("skin-panel-surface", "What is the tip deflection at (200, 0, 0) mm?", "What is the tip deflection at (200, 0, 0) mm?",
                      ["end-x-low"], step("probe", "tip deflection at (200, 0, 0) mm", walls=["W1"], at=["200 mm", "0", "0"]))
    assert own.ok, own.reasons
    assert [s["change"]["at_mm"] for s in own.steps if s["tool"] == "probe"] == [[200.0, 0.0, 0.0]], "the model's own point is kept alone"
    both = _cantilever("skin-panel-surface", "What is the tip deflection?", "What is the tip deflection?", ["end-x-low", "end-x-high"])
    assert not any(s["tool"] == "probe" for s in both.steps or []), "both ends held: no free end"
    tied = _cantilever("i-beam-surfaces", "What is the tip deflection?", "What is the tip deflection?", ["end-z-low"])
    assert not any(s["tool"] == "probe" for s in tied.steps or []), "the end across from the held one has walls' edges equally long"


@pytest.mark.parametrize("ask", ["How far does the free end of the stiffener move?", "What is the stiffener's tip deflection?"])
def test_the_tip_of_a_wall_the_sentence_names_is_read_on_that_wall(ask):
    out = _cantilever("stiffened-skin-surfaces", ask, ask, ["end-x-low"])
    assert out.ok, out.reasons
    probe = next(s for s in out.steps if s["tool"] == "probe")
    assert probe["change"]["wall"] == "W2" and probe["change"]["at_mm"] == [200.0, 50.0, 15.0], "the stiffener's, not the skin's longer edge"


def test_two_ends_of_a_part_that_mirrors_itself_between_them_are_shown_alike():
    def alike(name: str) -> dict:
        return {g["id"]: g.get("alike") for g in pp.part_view("clamp one end", offer(name))["edge_groups"] if g["id"].startswith("end-")}

    beam = alike("i-beam-surfaces")
    assert beam["end-x-low"] == "end-x-high" and beam["end-x-high"] == "end-x-low", "an I beam's two ends are alike"
    assert alike("plate-two-holes")["end-x-low"] is None, "two holes of two sizes: the ends are not alike along x"
    assert alike("plate-two-holes")["end-y-low"] == "end-y-high", "both holes on the middle line: alike across it"
    assert alike("cad-hole-near-edge")["end-y-low"] is None, "a hole near one edge"
    assert alike("stiffened-skin-surfaces")["end-z-low"] is None, "the skin and the stiffener's top are not alike"
    assert set(alike("product-wing").values()) == {None}, "a wing's root and tip are asked about, never taken as alike"


# ------------------------------------------------------------- a buckling load asked with no size of it (amendment 16)

BUCKLE = ("Lay up IM7/8552 [0/90]2s on all walls, simply support all four edges and compress the panel along x on its 80 mm ends: "
          "what running load Nx in lbf/in buckles it?")


def _buckle(ask: str, value=None, unit="lbf/in", run="buckling") -> object:
    return checked(plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                        step("hold", "simply support all four edges", edges=["free-W1"], holds="simply supported"),
                        step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-high"], value=value, unit=unit,
                             direction="-x"),
                        step(run, "buckles it")), ask)


def test_a_buckling_load_asked_with_no_size_is_found_on_a_reference_load_of_one_of_the_unit_asked():
    out = _buckle(BUCKLE)
    assert out.ok, out.reasons
    force = next(s for s in out.steps if s["tool"] == "force")
    assert force["change"]["force_N"][0] == pytest.approx(-4.4482216152605 / 25.4 * 80, rel=1e-12)
    assert force["change"]["reference"] == {"value": 1, "unit": "lbf/in", "per_length": True}
    assert force["line"].startswith("A reference load of 1 lbf/in over the edges' 80 mm (14.0101 N in all) pushing (-x)")
    assert force["line"].endswith("the buckling factor on it is the load that buckles the part, in lbf/in")
    setup, _ = pp.change_part_setup({"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []},
                                    pp.changes_of(out.steps))
    assert "reference" not in setup["loads"][0], "the setup's load is a load; the reference is the plan's word for it"
    kn = _buckle("Lay up IM7/8552 [0/90]2s on all walls, simply support all four edges and compress the panel along x on its 80 mm "
                 "ends: what load in kN buckles it?", unit="kN")
    assert kn.ok, kn.reasons
    assert next(s for s in kn.steps if s["tool"] == "force")["change"]["force_N"][0] == -1000.0


def test_a_force_with_no_size_is_refused_outside_a_buckling_load_asked_or_in_a_unit_the_sentence_does_not_write():
    solved = _buckle(BUCKLE, run="solve")
    assert not solved.ok, "a solve has no load to find: a force with no size is not a load"
    other = _buckle(BUCKLE, unit="N/mm")
    assert not other.ok and any("writes no N/mm" in r and "lbf/in" in r for r in other.reasons)
    given = _buckle(BUCKLE.replace("what running load Nx in lbf/in buckles it?", "at 50 lbf/in, what factor buckles it?"), value="50")
    assert given.ok, given.reasons
    assert "reference" not in next(s for s in given.steps if s["tool"] == "force")["change"], "a size the sentence gives is the load"
