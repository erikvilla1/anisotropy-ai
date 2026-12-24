"""The part planner reads the ways engineers commonly state a support, a unit, a criterion, a load and a layup (practice step D, the
first practice score's general gaps, FINDINGS part 2): the supports library's words for a support kind (ADR-0216), a pressure in bar,
Tsai-Wu with its interaction term, a load per unit of width, a count of plies at one angle and a woven ply named by its weave. Each on a
made-up panel, 200 by 80 mm (`skin-panel-surface`), never on a practice problem."""

from __future__ import annotations

import pytest
from test_part_planner import checked, offer, plan, step, with_args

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
                        step("hold", "simply support all four edges", edges=["free-W1"], holds=pp.SIMPLY_FREE),
                        step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-high"], value=value, unit=unit,
                             direction="-x"),
                        step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-low"], value=value, unit=unit,
                             direction="+x"),
                        step(run, "buckles it")), ask)


def _raw_buckle(quote: str = "simply support all four edges") -> dict:
    return plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                step("hold", quote, edges=["free-W1"], holds=pp.SIMPLY_FREE),
                step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-high"], value=None, unit="lbf/in",
                     direction="-x"),
                step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-low"], value=None, unit="lbf/in",
                     direction="+x"),
                step("buckling", "buckles it"))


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


# ------------------------------------------- practice re-score 2: a moment, held freedoms, a load found, the middle read (amendment 19)
# Each on the made-up panel, 200 by 80 mm, lying in x and y (`skin-panel-surface`): the ends at x = 0 and 200 mm, its long edges at
# y = 0 and 80 mm, its two holes on y = 40 mm at x = 50 and 150 mm.

LAYUP = step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s")
CLAMP = step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped")


def _moment(ask: str, value="3", unit="in-lb", direction="+y", quote="3 in-lb") -> object:
    return checked(plan(LAYUP, CLAMP, step("moment", quote, edges=["end-x-high"], value=value, unit=unit, direction=direction),
                        step("solve", "solve")), ask)


MOMENT_ASK = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, and at the end at x = 200 a pure bending moment of 3 in-lb "
              "bends it out of its plane: solve")


def test_an_end_moment_is_a_step_its_size_in_the_unit_written_about_the_axis_given():
    out = _moment(MOMENT_ASK)
    assert out.ok, out.reasons
    moment = next(s for s in out.steps if s["tool"] == "moment")
    assert moment["change"]["moment_N_mm"] == pytest.approx([0.0, 3 * 4.4482216152605 * 25.4, 0.0], rel=1e-12)
    assert moment["line"].startswith("A moment of 3 lbf·in (338.954 N·mm) about +y (by the right-hand rule) on the end at x = 200 mm")
    setup, effects = pp.change_part_setup({"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []},
                                          pp.changes_of(out.steps))
    assert setup["loads"] == [{"id": "L1", "is": "edge moment", "on": [{"wall": "W1", "edge": "E2"}],
                               "moment_N_mm": moment["change"]["moment_N_mm"]}]
    again, effects = pp.change_part_setup(setup, [{"action": "moment", "on": [{"wall": "W1", "edge": "E2"}], "moment_N_mm": [0, -50.0, 0]}])
    assert [load["id"] for load in again["loads"]] == ["L2"] and effects[0]["emptied"] == ["L1"], "a moment about the same axis replaced"


@pytest.mark.parametrize(("value", "unit", "written", "n_mm"), [
    ("2", "N·m", "2 N·m", 2000.0), ("2", "N m", "2 N m", 2000.0), ("2", "Nm", "2 Nm", 2000.0), ("500", "N-mm", "500 N-mm", 500.0),
    ("3", "lbf·in", "3 inch-pounds", 3 * 4.4482216152605 * 25.4), ("1", "ft-lb", "1 ft-lb", 4.4482216152605 * 304.8)])
def test_a_moment_is_read_in_the_units_engineers_write(value, unit, written, n_mm):
    ask = f"Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, and put a bending moment of {written} on the end at x = 200, and solve"
    out = _moment(ask, value=value, unit=unit, quote=f"a bending moment of {written} on the end at x = 200")
    assert out.ok, out.reasons
    assert next(s for s in out.steps if s["tool"] == "moment")["change"]["moment_N_mm"][1] == pytest.approx(n_mm, rel=1e-12)


@pytest.mark.parametrize(("ask", "given", "why"), [
    (MOMENT_ASK, {"direction": "+z"}, "turns it in its plane"),
    (MOMENT_ASK, {"unit": "N·m"}, "the sentence writes 3 lbf·in, and the step gives it in N·m"),
    (MOMENT_ASK, {"unit": "kPa"}, "is not a unit of a moment"),
    (MOMENT_ASK, {"value": "4"}, "4 is not a number the sentence writes"),
    (MOMENT_ASK.replace("a pure bending moment of 3 in-lb bends it out of its plane", "3 in-lb of load pushes it"), {},
     "names no moment, couple or torque"),
])
def test_a_moment_the_sentence_does_not_state_so_is_refused(ask, given, why):
    out = _moment(ask, **given)
    assert not out.ok and any(why in r for r in out.reasons), out.reasons


@pytest.mark.parametrize("words", ["bolted solidly along the end at x = 0", "rigidly bolted along the end at x = 0",
                                   "bolted firmly to the wall along the end at x = 0", "the end at x = 0 is riveted rigidly"])
def test_a_fastening_said_solid_rigid_or_firm_is_a_clamp(words):
    out = checked(plan(step("hold", words, edges=["end-x-low"], holds="clamped"), service=None), words)
    assert out.ok, out.reasons
    loose = "bolted along the end at x = 0"
    out = checked(plan(step("hold", loose, edges=["end-x-low"], holds="clamped"), service=None), loose)
    assert not out.ok, "a bolted edge alone says no kind: asked, as before"


def _held(words: str, holds: str, freedoms: list[str], edges=("free-W1",)) -> object:
    return checked(plan(step("hold", words, edges=list(edges), holds=holds, freedoms=freedoms), service=None), words)


def test_a_simple_support_out_of_plane_only_is_simply_supported_free_in_plane():
    """ADR-0169 amendment 18: a simple support said held out of plane only, or free in its plane, is the support free in plane, which
    holds the turn along each edge too; a hold of the normal alone, or a simple support held along each edge, goes against the words."""
    for words in ("all four edges simply supported, out-of-plane only", "all four edges simply supported, free in their plane"):
        out = _held(words, "simply supported, free in plane", [])
        assert out.ok, (words, out.reasons)
        assert out.steps[0]["change"]["holds"] == "simply supported, free in plane"
        assert out.steps[0]["line"].startswith("Simply support, free in plane,"), out.steps[0]["line"]
        setup, _ = pp.change_part_setup({"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []},
                                        pp.changes_of(out.steps))
        assert setup["supports"][0]["holds"] == "simply supported, free in plane" and "freedoms" not in setup["supports"][0]
        simple = _held(words, "simply supported", [])
        assert not simple.ok and any("also holds each edge along its own line: hold them simply supported, free in plane" in r
                                     for r in simple.reasons), simple.reasons
    alone = _held("all four edges simply supported, out-of-plane only", "held", ["z"])
    assert not alone.ok and any("which is simply supported, free in plane: it holds the turn along each edge too" in r
                                for r in alone.reasons), alone.reasons
    wrong = _held("all four edges simply supported, out-of-plane only", "held", ["y", "z"])
    assert not wrong.ok and any("out of plane only, which is along z alone" in r for r in wrong.reasons)
    plain = _held("all four edges simply supported", "simply supported, free in plane", [])
    assert not plain.ok and any("does not say the edges are simply supported, free in plane" in r for r in plain.reasons)


def test_a_flat_walls_edges_simply_supported_for_buckling_are_free_in_plane_unless_the_words_hold_them_along_themselves():
    """ADR-0169 amendment 18: a simple support holding each edge along its own line would carry the in-plane load that buckles a
    panel through the sides that run along it, so a sentence that asks for buckling names the support free in plane, as the buckling
    charts mean a simply supported edge; words that hold the edges along themselves keep the hard support, and a curved wall's edge
    is simply supported, the curved panel's edge."""
    hard = checked(with_args(_raw_buckle(), 2, holds="simply supported"), BUCKLE)
    assert not hard.ok and any("asks the part's buckling, and a simple support also holds each edge along its own line" in r
                               and "simply supported, free in plane" in r for r in hard.reasons), hard.reasons
    along = BUCKLE.replace("simply support all four edges", "simply support all four edges, each held along its own line")
    kept = checked(with_args(_raw_buckle(quote="simply support all four edges, each held along its own line"), 2,
                             holds="simply supported"), along)
    assert kept.ok, kept.reasons
    static = "Lay up IM7/8552 [0/90]2s on all walls, simply support all four edges, put 10 kPa on side A and solve"
    assert _held("simply support all four edges", "simply supported", []).ok, "a simple support asked no buckling stays as it was"
    assert not checked(plan(step("hold", "simply support all four edges", edges=["free-W1"], holds=pp.SIMPLY_FREE), service=None),
                       static).ok, "free in plane is named by its words or by the buckling asked, never by a pressure"
    wing = ("Lay up IM7/8552 [0/90]2s on all walls, simply support the root and compress the tip along y: what load in kN buckles "
            "it?")
    curved = checked(plan(step("hold", "simply support the root", edges=["end-y-low"], holds="simply supported"), service=None), wing,
                     name="product-wing")
    assert not any("asks the part's buckling" in r for r in curved.reasons), curved.reasons
    free = checked(plan(step("hold", "simply support the root", edges=["end-y-low"], holds=pp.SIMPLY_FREE), service=None), wing,
                   name="product-wing")
    assert not free.ok and any("holds edges of flat walls only" in r for r in free.reasons), free.reasons


def test_a_squeeze_on_one_end_of_a_panel_free_in_its_plane_is_met_on_the_other():
    """ADR-0169 amendment 18: a panel held along its normal alone is free in its plane, so a load along it on one end alone would move
    it without bound: the plan is refused, naming the axis and the two ways to meet it; the same load opposite on the other end, or a
    support that holds the axis, is taken."""
    one = checked(plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                       step("hold", "simply support all four edges", edges=["free-W1"], holds=pp.SIMPLY_FREE),
                       step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-high"], value=None, unit="lbf/in",
                            direction="-x"),
                       step("buckling", "buckles it")), BUCKLE)
    assert not one.ok and any(r.startswith("step 3: no support holds the part along x, and the loads push it") and "along -x in all" in r
                              and "the same load, opposite, on its other end" in r for r in one.reasons), one.reasons
    both = _buckle(BUCKLE)
    assert both.ok, both.reasons
    clamp = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0 and compress the panel along x on its 80 mm ends: what "
             "running load Nx in lbf/in buckles it?")
    held = checked(plan(step("layup", "Lay up IM7/8552 [0/90]2s on all walls", walls=["all"], material="im7-8552", layup="[0/90]2s"),
                        step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                        step("force", "compress the panel along x on its 80 mm ends", edges=["end-x-high"], value=None, unit="lbf/in",
                             direction="-x"),
                        step("buckling", "buckles it")), clamp)
    assert held.ok, held.reasons


def test_an_edge_held_out_of_plane_only_with_no_simple_support_named_is_held_in_the_walls_normal_alone():
    words = "the edges rest on rollers, held out-of-plane only"
    out = _held(words, "held", ["z"])
    assert out.ok, out.reasons
    assert out.steps[0]["change"]["holds"] == "held" and out.steps[0]["change"]["freedoms"] == ["z"]
    assert "along z alone; free along x and y and to turn about x, y and z" in out.steps[0]["line"], out.steps[0]["line"]


def test_built_in_against_rotation_but_free_to_slide_in_the_plane_holds_the_normal_and_the_out_of_plane_turns():
    # a thin wall has no turn of its own about its normal: an edge free to slide in the wall's plane is held along the normal and
    # against the two turns across it, and a step that also holds the turn about the normal is refused (ADR-0171 amendment 24)
    words = "the end at x = 0 is built in against rotation but free to slide in the plane"
    out = _held(words, "held", ["z", "rx", "ry"], edges=("end-x-low",))
    assert out.ok, out.reasons
    assert "along z and against turning about x and y alone; free along x and y and to turn about z" in out.steps[0]["line"], \
        out.steps[0]["line"]
    drilled = _held(words, "held", ["z", "rx", "ry", "rz"], edges=("end-x-low",))
    assert not drilled.ok and any("holds rz, the turn about the wall's normal, which a thin wall has not" in r
                                  and "held in z, rx and ry alone" in r for r in drilled.reasons), drilled.reasons
    clamped = _held(words, "clamped", [], edges=("end-x-low",))
    assert not clamped.ok and any("free to slide, and a clamp holds every translation" in r for r in clamped.reasons)
    sliding = _held(words, "held", ["x", "z", "rx", "ry", "rz"], edges=("end-x-low",))
    assert not sliding.ok and any("free to slide in their plane" in r for r in sliding.reasons)
    turning = _held(words, "held", ["z"], edges=("end-x-low",))
    assert not turning.ok and any("against turning, and the step holds no turn" in r for r in turning.reasons)


def test_freedoms_the_sentence_does_not_name_or_a_list_that_is_none_are_refused():
    out = _held("hold the end at x = 0", "held", ["z"], edges=("end-x-low",))
    assert not out.ok and any("do not say which freedoms" in r for r in out.reasons)
    for freedoms in ([], ["z", "z"], ["w"]):
        out = _held("the end at x = 0 is held in z only", "held", freedoms, edges=("end-x-low",))
        assert not out.ok and any("lists some of x, y, z, rx, ry and rz, each once" in r for r in out.reasons)


def test_a_panel_held_out_of_plane_only_under_a_pressure_is_ready_to_solve():
    ask = ("Lay up IM7/8552 [0/90]2s on all walls, all four edges simply supported, out-of-plane only, 10 kPa on side A, and solve")
    out = checked(plan(LAYUP, step("hold", "all four edges simply supported, out-of-plane only", edges=["free-W1"],
                                   holds="simply supported, free in plane"),
                       step("pressure", "10 kPa on side A", walls=["W1"], value="10", unit="kPa", side="side_a"),
                       step("solve", "solve")), ask)
    assert out.ok and out.question is None, (out.reasons, out.question)


FAIL_ASK = ("Lay up IM7/8552 [0/90]2s on all walls and clamp the end at x = 0. I don't have a load yet: at what total pull on the end at "
            "x = 200 does the first ply fail?")


def _fails(ask: str, value=None, unit=None, tool="force", asked: str | None = None) -> object:
    asked = asked or ask.rsplit(": ", 1)[-1]
    load = (step("force", "on the end at x = 200", edges=["end-x-high"], value=value, unit=unit, direction="+x") if tool == "force"
            else step("pressure", "on the panel", walls=["W1"], value=value, unit=unit, side="side_a"))
    return checked(plan(LAYUP, CLAMP, load, step("solve", asked), step("answer", asked, question=asked)), ask)


def test_a_load_at_failure_asked_with_no_size_is_found_on_a_reference_load_of_one():
    out = _fails(FAIL_ASK)
    assert out.ok, out.reasons
    force = next(s for s in out.steps if s["tool"] == "force")
    assert force["change"]["force_N"] == [1.0, 0.0, 0.0]
    assert force["change"]["reference"] == {"value": 1, "unit": "N", "per_length": False}
    assert force["line"].endswith("the strength ratio on it is the load at which the first ply fails, in N"), force["line"]
    lbf = _fails(FAIL_ASK.replace("does the first ply fail?", "in lbf does the first ply fail?"), unit="lbf")
    assert lbf.ok, lbf.reasons
    assert next(s for s in lbf.steps if s["tool"] == "force")["change"]["force_N"][0] == pytest.approx(4.4482216152605, rel=1e-12)
    other = _fails(FAIL_ASK.replace("does the first ply fail?", "in lbf does the first ply fail?"), unit="kN")
    assert not other.ok and any("writes no kN" in r and "lbf" in r for r in other.reasons)


@pytest.mark.parametrize("asked", ["how much pull can the panel take before the first ply fails?", "what is its failure load?",
                                   "what is the load at first-ply failure?", "how much can it take?"])
def test_the_ways_a_load_at_failure_is_asked_each_find_it_on_a_reference_load(asked):
    out = _fails(f"Lay up IM7/8552 [0/90]2s on all walls and clamp the end at x = 0, pulled on the end at x = 200: {asked}")
    assert out.ok, (asked, out.reasons)


def test_a_pressure_at_failure_is_found_on_a_reference_pressure_and_a_load_not_asked_is_still_refused():
    out = _fails("Lay up IM7/8552 [0/90]2s on all walls and clamp the end at x = 0: what pressure in psi on the panel makes the first "
                 "ply fail?", unit="psi", tool="pressure")
    assert out.ok, out.reasons
    pressure = next(s for s in out.steps if s["tool"] == "pressure")
    assert pressure["change"]["reference"] == {"value": 1, "unit": "psi", "per_length": False}
    assert pressure["change"]["pressure_kPa"] == pytest.approx(6.894757293168361, rel=1e-9)
    assert pressure["line"].startswith("A reference pressure of 1 psi (6.89476 kPa) on")
    plain = _fails("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, pull on the end at x = 200 and solve: does it hold?")
    assert not plain.ok, "a load asked of nothing has no size: still refused"


@pytest.mark.parametrize("asked", ["What is the centre deflection?", "How much does it flex in the middle?",
                                   "What is the deflection at mid-span?", "How far does the middle of the panel sag?"])
def test_how_far_the_middle_of_a_panel_moves_is_read_at_its_middle(asked):
    ask = f"Lay up IM7/8552 [0/90]2s on all walls, simply support all four edges, put 10 kPa on side A and solve. {asked}"
    raw = plan(LAYUP, step("hold", "simply support all four edges", edges=["free-W1"], holds="simply supported"),
               step("pressure", "put 10 kPa on side A", walls=["W1"], value="10", unit="kPa", side="side_a"),
               step("solve", "solve"), step("answer", asked, question=asked))
    out = checked(raw, ask)
    assert out.ok, out.reasons
    probe = next(s for s in out.steps if s["tool"] == "probe")
    assert probe["change"] == {"action": "probe", "wall": "W1", "at_mm": [100.0, 40.0, 0.0], "effect": probe["change"]["effect"]}
    assert probe["line"].startswith("The middle of W1, read at (100, 40, 0) mm")


def test_no_middle_probe_on_a_wall_with_a_hole_there_or_a_part_of_several_walls_none_named():
    ask = ("Lay up IM7/8552 [0/90]2s on all walls, clamp the end at x = 0, push the end at x = 300 down with 20 N and solve. "
           "What is the centre deflection?")
    raw = plan(LAYUP, step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
               step("force", "push the end at x = 300 down with 20 N", edges=["end-x-high"], value="20", unit="N", direction="-z"),
               step("solve", "solve"), step("answer", "What is the centre deflection?", question="What is the centre deflection?"))
    holed = checked(raw, ask, "open-hole-panel-surface")
    assert holed.ok, holed.reasons
    assert not any(s["tool"] == "probe" for s in holed.steps), "the hole is at the middle"
    beam = checked(raw, ask, "i-beam-surfaces")
    assert beam.ok, beam.reasons
    assert not any(s["tool"] == "probe" for s in beam.steps), "three walls, none named: whose middle is not said"


def test_a_free_end_that_droops_is_read_at_the_tip():
    out = _cantilever("skin-panel-surface", "How far does the free end droop?", "How far does the free end droop?", ["end-x-low"])
    assert out.ok, out.reasons
    assert next(s for s in out.steps if s["tool"] == "probe")["change"]["at_mm"] == [200.0, 40.0, 0.0]


# An edge named by its own length (ADR-0171 amendment 30): the panel is 200 by 80 mm, so its ends are 80 mm and its long edges 200 mm.


@pytest.mark.parametrize(("words", "edges", "right"), [
    ("rigidly bolted along one of its 80 mm ends", ["end-y-low"], ["end-x-low", "end-x-high"]),
    ("rigidly bolted along its 200 mm back edge", ["end-x-low"], ["end-y-low", "end-y-high"]),
    ("the two 8 cm sides are clamped", ["end-y-low", "end-y-high"], ["end-x-low", "end-x-high"]),
])
def test_an_edge_the_words_name_by_its_length_is_not_taken_for_one_of_another_length(words, edges, right):
    out = checked(plan(step("hold", words, edges=edges, holds="clamped"), service=None), words)
    reason = next(r for r in out.reasons if "name an edge by its length" in r)
    assert not out.ok and all(ident in reason for ident in right)
    out = checked(plan(step("hold", words, edges=right[:1], holds="clamped"), service=None), words)
    assert out.ok, out.reasons


@pytest.mark.parametrize(("words", "edges"), [
    ("clamped along the 200 mm end", ["end-x-high"]),               # the end at x = 200 mm
    ("clamped along its 65 mm edge", ["end-x-low"]),                # no edge is that long: nothing better to name
    ("clamped along the edge, with an 80 mm edge distance to the bolts", ["end-y-low"]),
    ("clamped along the long edge of the 80 mm wide panel", ["end-y-low"]),
])
def test_a_length_that_names_no_edge_leaves_the_planners_edge_alone(words, edges):
    out = checked(plan(step("hold", words, edges=edges, holds="clamped"), service=None), words)
    assert out.ok, out.reasons


def test_a_force_on_an_edge_named_by_its_length_is_held_to_it_too():
    words = "50 N straight down (-z) along the free 80 mm end"
    out = checked(plan(step("force", words, edges=["end-y-high"], value="50", unit="N", direction="-z"), service=None), words)
    assert not out.ok and any("name an edge by its length" in r for r in out.reasons)
