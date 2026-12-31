"""A plan held to its whole message (ADR-0237 amendment 9): every number used, asked about or named on the card; what the words keep kept; a place measured only from the edge
the words name; and the sizes, the depths and the layups told against what the part has now. No model is called: each plan is what a model might answer, written here,
the wrong ones among them."""

from __future__ import annotations

from decimal import Decimal

import pytest
from part_check import checker, part_map
from test_part_damage_plan import PANEL, SETUP, planned, request, said
from test_part_planner import plan, step

from anisotropy_api import named_plies, size_changes, whole_message
from anisotropy_api import part_planner as pp
from anisotropy_api.proposals import _plain
from anisotropy_api.worded_layup import turned_plies

HELD = {"damage": {"wall": "W1", "at_mm": [100, 40, 0], "diameter_mm": 24, "depth": {"plies": 4, "from": "side_a"}},
        "patch": {"across_mm": 84.0, "steps": 4, "step_length_mm": 7.5}, "repaired": True}
OTHER_FACE = {**HELD, "damage": {**HELD["damage"], "depth": {"plies": 4, "from": "side_b"}}}


def stacked(sentence: str, *steps, damaged=HELD):
    """The sentence's plan with these steps and then a damage step that copies nothing."""
    offer = pp.read_offer(part_map(PANEL), SETUP, damaged)
    made = [step(tool, sentence, walls=["W1"], **args) for tool, args in steps]
    return pp.check_part_plan(plan(*made, step("damage", sentence, walls=["W1"], quantities=[]), service="repair"), sentence, offer, checker)


# ---------------------------------------------------------------------------------------------------- every number
@pytest.mark.parametrize(("sentence", "copied", "asked"), [
    ("the damage is 1.2 deep now", {"depth": "1.2 deep"}, "What is the 1.2 the words give for how deep the damage is"),
    ("the damage is 30 across", {"damage": "30 across"}, "Which unit is the 30 in"),
    ("the damage is 1.2 deep now", {}, "The words give 1.2, and nothing in the plan uses it"),
    ("the damage is 30 mm wide and 12 mm long", {"damage": "30 mm wide"}, "The words give 12 mm"),
    ("the hole is oval, 28 mm by 20 mm", {"damage": "28 mm"}, "The words give 20 mm"),
    ("the damage area is 600 mm2", {"damage": "600 mm2"}, "how wide the damage is"), ("the damage is 0 mm deep", {"depth": "0 mm deep"}, "how deep it goes"),
    ("there are two dents, one 30 mm and one 12 mm across", {"damage": "30 mm"}, "The words give 12 mm"),
    ("the top three plies are gone and the fourth ply is damaged too", {"depth": "the top three plies"}, "how deep it goes"),
])
def test_a_size_the_plan_does_not_use_is_asked_and_the_old_one_never_worked_again(sentence, copied, asked):
    out = planned(sentence, copied, damaged=HELD)
    assert out.question is not None and asked in out.question and not out.reasons, (out.question, out.reasons)


@pytest.mark.parametrize(("sentence", "copied", "named"), [
    ("can it still take 50 kN with a 30 mm hole", {"damage": "30 mm"}, "50 kN"), ("is it good for a safety factor of 1.5 with a 30 mm hole", {"damage": "30 mm"}, "1.5"),
    ("a tool dropped from 2 m left it 30 mm across", {"damage": "30 mm across"}, "2 m"),
])
def test_a_number_no_run_takes_is_named_on_the_card(sentence, copied, named):
    out = planned(sentence, copied, damaged=HELD)
    assert request(out)["damage"]["diameter_mm"] == 30 and out.steps[-1]["line"].endswith(f"Not used in this run: {named}.")


@pytest.mark.parametrize(("sentence", "copied", "across"), [
    ("the hole is 30 mm across, up from 24 mm", {"damage": "30 mm across"}, 30), ("the hole went from 24 mm to 30 mm", {"damage": "from 24 mm to 30 mm"}, 30),
    ("the damage is 28 mm wide, not 24, and 5 plies deep rather than 4", {"damage": "28 mm wide", "depth": "5 plies deep"}, 28),
    ("the damage is now 28 mm by 28 mm", {"damage": "28 mm by 28 mm"}, 28), ("the hole is two and a half inches across", {"damage": "two and a half inches across"}, 63.5),
    ("the damage is 30 mm wide and the panel is 2.93 mm thick", {"damage": "30 mm wide"}, 30),
    ("the damage is 30 mm wide on this 200 by 80 mm panel", {"damage": "30 mm wide"}, 30), ("the damage is 30 mm wide now", {"damage": "30"}, 30),
])
def test_a_number_the_plan_used_or_the_part_has_is_no_question(sentence, copied, across):
    out = planned(sentence, copied, damaged=HELD)
    assert request(out)["damage"]["diameter_mm"] == pytest.approx(across) and "Not used" not in out.steps[-1]["line"]


# ---------------------------------------------------------------------------------------------------- what the words keep
@pytest.mark.parametrize(("words", "kept"), [
    ("Switch to AS4/8552 with the same ply thickness", {"ply thickness"}), ("Change the material but don't change how thick the plies are", {"ply thickness"}),
    ("AS4/8552 please, plies as thick as they are now", {"ply thickness"}), ("Use AS4/8552, ply thickness unchanged", {"ply thickness"}),
    ("Use AS4/8552 and leave the ply thickness alone", {"ply thickness"}), ("no thicker or thinner per ply", {"ply thickness"}),
    ("keeping each ply at its present thickness and the angles", {"ply thickness", "layup"}), ("Change the material with the layup staying the same", {"layup"}),
    ("the material changes but the layup and the ply thickness remain", {"layup", "ply thickness"}), ("Do not change the layup, just switch the material", {"layup"}),
    ("The hole is 4 in now but leave it where it is", {"damage's place"}), ("Add two plies without changing the overall thickness", {"wall thickness"}),
    ("Keep the patch as it is and widen the hole", {"patch"}), ("Keep the adhesive thickness and make the hole 30 mm", {"adhesive"}),
    ("Change the current layup to [0/90]s", set()), ("Hold the left edge clamped", set()), ("All but the last 4 plies are cut, leaving 4 plies", set()),
    ("keep the ply thickness at 0.2 mm", set()), ("not the same ply thickness", set()), ("what does it still carry", set()),
])
def test_what_the_words_keep(words, kept):
    assert whole_message.keeps(_plain(words)) == kept


@pytest.mark.parametrize("words", ["but don't change how thick the plies are", "and every ply stays as thick as it is", "with the present ply thickness", "and leave the ply thickness alone"])
def test_a_new_materials_plies_keep_their_thickness_where_the_words_say_so(words):
    out = stacked(f"Change the material to AS4/8552 {words}", ("change_material", {"material": "as4-8552"}))
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    assert out.steps[0]["change"]["thickness_mm"] is None and "plies kept at 0.1829 mm" in out.steps[0]["line"]


def test_a_value_kept_by_the_words_and_changed_by_the_plan_is_asked():
    ask = "Change the material to AS4/8552 at 0.2 mm a ply but keep the panel thickness"
    out = stacked(ask, ("change_material", {"material": "as4-8552", "value": "0.2", "unit": "mm"}))
    assert out.question == "The words keep something the plan changes: the wall thickness from 2.926 mm to 3.2 mm. Should it stay as it is, or change?"
    added = ("add_plies", {"layup": "45 degree", "quantities": said(plies_each_face="one on each face"), "place": "each_face"})
    assert "the wall thickness from 2.926 mm to 3.292 mm" in stacked("Add 45 degree plies, one on each face, without changing the total thickness", added).question
    assert stacked("Add 45 degree plies, one on each face, of the same thickness", added).question is None


def test_a_patch_kept_as_it_is_is_still_a_patch():
    for words in ("but keep the patch as it is", "with everything else as is"):
        assert request(planned(f"widen the hole to 30 mm {words}", {"damage": "30 mm"}, damaged=HELD))["patch"] == HELD["patch"]


# ---------------------------------------------------------------------------------------------------- what a place is measured from
@pytest.mark.parametrize(("sentence", "copied", "named"), [
    ("the damage is 80 mm from the second rivet row", "80 mm from the second rivet row", "the second rivet row"),
    ("the damage is 80 mm from the second rivet row", "80 mm from", "the second rivet row"),
    ("move it 20 mm closer to the stringer", "20 mm closer to the stringer", "the stringer"),
    ("the damage is 80 mm from the edge of the doubler", "80 mm from the edge", "the edge of the doubler"),
])
def test_a_place_told_from_something_that_is_no_edge_is_asked_whatever_edge_the_step_names(sentence, copied, named):
    for edges in (["end-x-low"], None):
        out = planned(sentence, {"at": copied}, damaged=HELD, edges=edges)
        assert not out.reasons and f"from \"{named}\", which I can't take as an edge" in out.question


def test_a_distance_is_measured_from_the_edge_the_words_name():
    ask = "the damage is 60 mm from the clamped end"
    assert request(planned(ask, {"at": "60 mm from the clamped end"}, damaged=HELD, edges=["end-x-low"]))["damage"]["at_mm"] == [60, 40, 0]
    for edge, words in (("end-x-high", ask), ("end-x-low", "the damage is 60 mm from the pulled end"), ("end-x-low", "the damage is 60 mm from the end at x = 200 mm")):
        out = planned(words, {"at": words.removeprefix("the damage is ")}, damaged=HELD, edges=[edge])
        assert out.question is not None and "where its middle is" in out.question, words


@pytest.mark.parametrize(("sentence", "copied"), [
    ("the damage is in the middle of the top edge", "in the middle"), ("the damage is just left of centre", "just left of centre"),
    ("the damage is midway between the middle and the end", "midway between the middle and the end"), ("the damage is now beside the doubler", None),
])
def test_the_middle_of_something_else_is_not_the_middle_of_the_wall(sentence, copied):
    out = planned(sentence, {} if copied is None else {"at": copied}, damaged=HELD)
    assert out.question is not None and "where its middle is" in out.question


def test_an_edge_a_distance_is_measured_from_is_not_the_side_the_damage_is_on():
    out = planned("60 mm from the root and 30 mm from the lower side, 28 mm wide", {"at": "60 mm from the root and 30 mm from the lower side", "damage": "28 mm wide"},
                  damaged=HELD, edges=["end-x-low", "end-y-low"])
    assert request(out)["damage"] == {"wall": "W1", "at_mm": [60, 30, 0], "diameter_mm": 28, "depth": {"plies": 4, "from": "side_a"}}


def test_a_side_told_from_where_the_damage_is_now_is_the_one_across_or_is_asked():
    for damaged, side in ((HELD, "side_b"), (OTHER_FACE, "side_a")):
        assert request(planned("the damage is on the other side", {}, damaged=damaged))["damage"]["depth"] == {"plies": 4, "from": side}
    for words in ("the damage is on the back face, not the front", "let the damage go 3 plies deeper on the other side", "cut the patch from the other side"):
        assert "which side it is on" in planned(words, {}, damaged=HELD).question, words


# ---------------------------------------------------------------------------------------------------- sizes told against the ones held
@pytest.mark.parametrize(("sentence", "copied", "across"), [
    ("the hole is an inch wider now", {"damage": "an inch wider"}, 49.4), ("the damage is half again as wide", {}, 36), ("the damage has grown by 20 percent", {"damage": "20 percent"}, 28.8),
    ("the damage spread 5 mm on each side", {"damage": "5 mm"}, 34), ("the damage grew by 10 mm all round", {"damage": "10 mm"}, 44), ("the damage has doubled in size", {}, 48),
    ("the hole is 1.5 times its old diameter", {"damage": "1.5 times its old diameter"}, 36), ("the hole is a third smaller", {"damage": "a third smaller"}, 16),
    ("same hole but 5 mm larger", {"damage": "5 mm larger"}, 29), ("shrink the damage to three quarters of its width", {"damage": "three quarters of its width"}, 18), ("what if the hole were half that size?", {}, 12),
])
def test_a_width_told_against_the_one_it_has_is_worked_out(sentence, copied, across):
    out = planned(sentence, copied, damaged=HELD)
    assert request(out)["damage"]["diameter_mm"] == pytest.approx(across) and "24 mm before" in out.steps[-1]["line"]


@pytest.mark.parametrize(("sentence", "copied", "patch"), [
    ("make the patch 10 mm wider", {"patch_width": "10 mm wider"}, {"across_mm": 94, "steps": 4}), ("use two more steps", {"steps": "two more steps"}, {**HELD["patch"], "steps": 6}),
    ("drop one step", {}, {**HELD["patch"], "steps": 3}), ("make each step 2 mm longer", {"step_length": "2 mm longer"}, {"steps": 4, "step_length_mm": 9.5}),
    ("twice as many steps", {}, {**HELD["patch"], "steps": 8}),
])
def test_a_size_of_the_patch_told_against_the_one_it_has_is_worked_out(sentence, copied, patch):
    assert request(planned(sentence, copied, damaged=HELD))["patch"] == patch


def test_a_change_said_of_both_is_made_to_both_and_one_beside_another_is_its_own():
    made = request(planned("make the damage and the patch both 10 mm wider", {"damage": "10 mm wider"}, damaged=HELD))
    assert (made["damage"]["diameter_mm"], made["patch"]["across_mm"]) == (34, 94)
    made = request(planned("make the hole 10 mm wider and the patch 20 mm wider", {"damage": "10 mm wider", "patch_width": "20 mm wider"}, damaged=HELD))
    assert (made["damage"]["diameter_mm"], made["patch"]["across_mm"]) == (34, 104)
    assert "36 mm" in planned("the hole is 10 mm wider at 36 mm", {"damage": "36 mm"}, damaged=HELD).question
    out = planned("the damage is one inch across and half as deep as before", {"damage": "one inch across", "depth": "half as deep as before"}, damaged=HELD)
    assert request(out)["damage"]["depth"] == {"plies": 2, "from": "side_a"}
    made = request(planned("What about a 5 mm larger hole and one step fewer?", {"damage": "5 mm larger", "steps": "one step fewer"}, damaged=HELD))
    assert made["damage"]["depth"] == HELD["damage"]["depth"] and made["patch"]["steps"] == 3


def test_a_change_of_a_size_is_what_it_is_of_and_how_much():
    [one] = size_changes.changes("the hole was opened up by 0.125 inch")
    assert (one.what, one.by, one.times) == ("across", Decimal("0.125"), None)
    for words in ("the hole is 10 mm wider than the patch", "half the thickness deep", "move the hole 10 mm further from the clamped end", "use 2 steps", "double-sided tape", "it is half way through"):
        assert size_changes.changes(words) == [], words


# ---------------------------------------------------------------------------------------------------- a depth told by which plies are cut
@pytest.mark.parametrize(("sentence", "copied", "plies"), [
    ("plies 1 to 6 are cut now", {"depth": "plies 1 to 6"}, 6), ("it cuts the first through sixth plies", {"depth": "first through sixth plies"}, 6),
    ("the damage goes down through the 7th ply", {"depth": "through the 7th ply"}, 7), ("the damage stops just above ply 6", {"depth": "just above ply 6"}, 5),
    ("the damage goes down to and including ply 7", {"depth": "down to and including ply 7"}, 7), ("plies 5 to 16 are still sound", {"depth": "plies 5 to 16"}, 4),
    ("plies 1, 2 and 3 are gone", {"depth": "plies 1, 2 and 3"}, 3), ("it goes down to but not including the 6th ply", {"depth": "down to but not including the 6th ply"}, 5), ("only the outer ply is damaged", {"depth": "only the outer ply"}, 1),
    ("the damage reaches the mid-plane", {"depth": "the mid-plane"}, 8), ("5 of the 16 plies are gone", {"depth": "5 of the 16 plies"}, 5), ("fifteen plies are cut", {"depth": "fifteen plies"}, 15), ("the damage is 0.5 mm deeper", {"depth": "0.5 mm deeper"}, 7),
])
def test_a_depth_told_by_which_plies_are_cut_is_read(sentence, copied, plies):
    assert request(planned(sentence, copied, damaged=HELD))["damage"]["depth"] == {"plies": plies, "from": "side_a"}


@pytest.mark.parametrize(("sentence", "copied", "damaged", "asked"), [
    ("the damage goes down to ply 7", {"depth": "down to ply 7"}, HELD, "Does the damage cut ply 7 as well, or stop above it?"),
    ("plies 3 to 6 are cut", {"depth": "plies 3 to 6"}, HELD, "how deep it goes"), ("plies 1, 2 and 5 are cut", {"depth": "plies 1, 2 and 5"}, HELD, "how deep it goes"),
    ("plies 1 to 6 are cut", {"depth": "plies 1 to 6"}, OTHER_FACE, "which side it is on"), ("plies 11 to 16 are cut", {"depth": "plies 11 to 16"}, HELD, "which side it is on"),
])
def test_plies_named_that_leave_the_depth_open_are_asked(sentence, copied, damaged, asked):
    assert asked in planned(sentence, copied, damaged=damaged).question


def test_plies_named_down_to_the_last_are_cut_from_the_other_side():
    out = planned("a dent 24 mm wide in the middle, plies 11 to 16 are cut: what does it still carry", {"damage": "24 mm wide", "at": "in the middle", "depth": "plies 11 to 16"})
    assert request(out)["damage"]["depth"] == {"plies": 6, "from": "side_b"}
    assert named_plies.read("two plies at 45, then four at 0") is None


# ---------------------------------------------------------------------------------------------------- some of the plies turned
NOW = [45, -45, 0, 90, 90, 0, -45, 45]


@pytest.mark.parametrize(("words", "angles"), [
    ("make the 90 degree plies 45", [45, -45, 0, 45, 45, 0, -45, 45]), ("swap the 0s for 90s", [45, -45, 90, 90, 90, 90, -45, 45]), ("swap the 0 and 90 plies", [45, -45, 90, 0, 0, 90, -45, 45]),
    ("turn the outer plies to 0", [0, -45, 0, 90, 90, 0, -45, 0]), ("ply 3 becomes 90", [45, -45, 90, 90, 90, 0, -45, 45]), ("the 90s should be 30", [45, -45, 0, 30, 30, 0, -45, 45]),
    ("use 45 plies instead of the 90s", [45, -45, 0, 45, 45, 0, -45, 45]), ("turn the middle two plies to 0", [45, -45, 0, 0, 0, 0, -45, 45]),
    ("change the ±45 plies to 0", [0, 0, 0, 90, 90, 0, 0, 0]), ("change the -45s to 60", [45, 60, 0, 90, 90, 0, 60, 45]),
    ("Turn all the 90-degree plies into 45-degree ones", [45, -45, 0, 45, 45, 0, -45, 45]), ("two plies at 45, then four at 0", None), ("make the panel 20 mm", None),
])
def test_some_plies_turned_are_worked_out_from_the_layup_the_wall_has(words, angles):
    assert turned_plies(words, NOW) == angles


@pytest.mark.parametrize("words", ["change the 45s to 60", "change the 30s to 0", "make the 0s ±45", "make the top ply 0", "rotate the 0 plies by 45", "ply 9 becomes 0"])
def test_plies_turned_in_words_with_two_readings_or_none_are_asked(words):
    assert isinstance(turned_plies(words, NOW), str)


def test_the_answer_to_which_of_the_plies_is_taken():
    for answer, angles in (("both", [60, 60, 0, 90, 90, 0, 60, 60]), ("the -45 ones", [45, 60, 0, 90, 90, 0, 60, 45]), ("only +45", [60, -45, 0, 90, 90, 0, -45, 60])):
        assert turned_plies("change the 45s to 60", NOW, answer) == angles


def test_a_turned_layup_keeps_the_plies_material_and_thickness_and_comes_first():
    ask = "make the 90 degree plies 45 and work the damage again"
    out = stacked(ask, ("layup", {"material": None, "layup": "make the 90 degree plies 45"}))
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    change = out.steps[0]["change"]
    assert change["angles"] == [45, -45, 0, 45] * 2 + [45, 0, -45, 45] * 2 and change["material"] == "im7-8552" and change["thickness_mm"] == 0.18288
    assert out.steps[0]["line"].startswith("Turn 4 of the 16 plies of W1: [45/-45/0/90/45/-45/0/90]s becomes [45/-45/0/45/45/-45/0/45]s from side A, IM7 / 8552 plies of 0.18288 mm kept")
    ask = "Change the material to AS4/8552 with the same ply thickness and make the 90 degree plies 45"
    out = stacked(ask, ("change_material", {"material": "as4-8552"}), ("layup", {"material": None, "layup": "make the 90 degree plies 45"}))
    assert any("comes before any other step on that wall's plies" in reason for reason in out.reasons)
    out = stacked("replace two of the 0 plies with 90s", ("layup", {"material": None, "layup": "replace two of the 0 plies with 90s"}))
    assert out.question.startswith("I can't tell which plies change from those words.") and not out.reasons
