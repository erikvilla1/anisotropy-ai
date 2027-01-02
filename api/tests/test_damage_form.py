"""The form a change to a damaged part is stated in (ADR-0237 amendment 10, `damage_form.py`): what each thing is now, its working, and the words it
comes from. No model is called: each form is what a model might answer, written here, the wrong ones among them."""

from __future__ import annotations

import pytest
from part_check import checker, part_map
from test_part_damage_plan import PANEL, SETUP
from test_part_planner import plan, step
from test_planner import Scripted

from anisotropy_api import damage_form as df
from anisotropy_api import part_planner as pp
from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.planner import changed_by

# 200 by 80 mm, clamped at x = 0 and pulled at x = 200, [45/-45/0/90]2s of 0.18288 mm plies, drawn holes at (50, 40) and (150, 40)
HELD = {"damage": {"wall": "W1", "at_mm": [100, 40, 0], "diameter_mm": 24, "depth": {"plies": 4, "from": "side_a"}},
        "patch": {"across_mm": 84.0, "steps": 4, "step_length_mm": 7.5}, "repaired": True}
FROM_B = {**HELD, "damage": {**HELD["damage"], "depth": {"plies": 4, "from": "side_b"}}}
THROUGH = {**HELD, "damage": {**HELD["damage"], "depth": "through"}, "patch": {"steps": 12}}
MM = 0.18288


def item(what: str, value: str, words: str, working: str = "", frm: str = "") -> dict:
    """One line of the form: the value with its unit beside it, and the value itself for its working when none is given."""
    number, _, unit = value.partition(" ") if value[:1].isdigit() else (value, "", "")
    return {"what": what, "value": number, "unit": unit, "working": working or (value if value[:1].isdigit() else ""), "words": words, "from": frm}


def made(sentence: str, *items: dict, plies: str = "", plies_words: str = "", held: dict = HELD, change: str = "", **args):
    offer = pp.read_offer(part_map(PANEL), SETUP, held)
    one = step("change_damaged", sentence, walls=["W1"], changes=list(items), plies=plies.split(", ") if plies else [], plies_words=plies_words, **args)
    return pp.check_part_plan(plan(one, service="repair"), sentence, offer, checker)


def run_of(out) -> dict:
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    assert out.steps[-1]["tool"] == "damage"
    return out.steps[-1]["damage"]


def warned(out) -> str:
    """What the plan that stands warns of, on its run."""
    run_of(out)
    return " ".join(out.steps[-1].get("warnings") or [])


def asked(out) -> str:
    """What the engineer is asked: at once, or in the end should the model answer the same twice."""
    assert out.question or (out.reasons and out.asking), (out.reasons, out.question, out.asking, [s["line"] for s in out.steps])
    return out.question or out.asking


# ---------------------------------------------------------------------------------------------------- sizes, each with its working
W, D = "damage_width", "damage_depth"


@pytest.mark.parametrize(("sentence", "value", "words", "working", "across"), [
    ("The hole is 30 mm across now, not 24 mm.", "30 mm", "30 mm across", "", 30),
    ("the hole went from 24 mm to 30 mm", "30 mm", "from 24 mm to 30 mm", "", 30),
    ("the damage is 2 5/16 in wide now", "2.3125 in", "2 5/16 in wide", "2 5/16 in", 58.7375),
    ("the damage is 1-1/2 in wide now", "1.5 in", "1-1/2 in wide", "1-1/2 in", 38.1),
    ("the damage is 0.9 in wide now", "0.9 in", "0.9 in wide", "", 22.86),
    ("the hole is two and a half inches across", "2.5 in", "two and a half inches across", "2.5 in", 63.5),
    ("the hole is an inch wider now", "49.4 mm", "an inch wider", "24 mm + 1 in", 49.4),
    ("the damage has grown by 20 percent", "28.8 mm", "grown by 20 percent", "24 mm * (1 + 20 %)", 28.8),
    ("the damage spread 5 mm on each side", "34 mm", "spread 5 mm on each side", "24 mm + 2 * 5 mm", 34),
    ("the damage grew by 10 mm all round", "44 mm", "grew by 10 mm all round", "24 mm + 2 * 10 mm", 44),
    ("the damage has doubled in size", "48 mm", "doubled in size", "24 mm * 2", 48),
    ("the hole is 1.5 times its old diameter", "36 mm", "1.5 times its old diameter", "24 mm * 1.5", 36),
    ("the hole is a third smaller", "16 mm", "a third smaller", "24 mm * (1 - 1/3)", 16),
    ("shrink the damage to three quarters of its width", "18 mm", "three quarters of its width", "24 mm * 3/4", 18),
    ("what if the hole were half that size?", "12 mm", "half that size", "24 mm / 2", 12),
    ("the damage is half again as wide", "36 mm", "half again as wide", "24 mm * 1.5", 36),
    ("the damage shrank by 4 mm after sanding", "20 mm", "shrank by 4 mm", "24 mm - 4 mm", 20),
    ("There is another 10 mm on the hole.", "34 mm", "another 10 mm on the hole", "24 mm + 10 mm", 34),
    ("The hole has opened up, 8 mm more than it was.", "32 mm", "8 mm more than it was", "24 mm + 8 mm", 32),
    ("the damage reaches 15 mm from its middle in every direction", "30 mm", "reaches 15 mm from its middle", "2 * 15 mm", 30),
    ("the hole has a 15 mm radius now", "30 mm", "15 mm radius", "2 * 15 mm", 30),
    ("the damage is 1 in + 1/8 in across", "28.575 mm", "1 in + 1/8 in across", "1 in + 1/8 in", 28.575),
])
def test_a_width_is_the_value_its_working_gives(sentence, value, words, working, across):
    out = made(sentence, item(W, value, words, working))
    run = run_of(out)
    assert run["damage"] == {**HELD["damage"], "diameter_mm": pytest.approx(across)} and run["patch"] == HELD["patch"]
    assert "24 mm before" in out.steps[-1]["line"]


def test_the_working_is_shown_where_the_message_did_not_write_the_value_itself():
    assert "34 mm (24 mm before; 24 mm + 10 mm) across" in made("make the damage 10 mm wider", item(W, "34 mm", "10 mm wider", "24 mm + 10 mm")).steps[-1]["line"]
    assert "30 mm (24 mm before) across" in made("the damage is 30 mm wide", item(W, "30 mm", "30 mm wide")).steps[-1]["line"]


@pytest.mark.parametrize(("sentence", "value", "words", "working", "depth"), [  # the wall has 16 plies
    ("the damage is 6 plies deep now", "6 plies", "6 plies deep", "", 6),
    ("the damage is 2 plies deeper", "6 plies", "2 plies deeper", "4 + 2", 6), ("one more ply is damaged", "5 plies", "one more ply is damaged", "4 + 1", 5),
    ("the damage is half as deep", "2 plies", "half as deep", "4 / 2", 2), ("the damage is 1 mm deep", "1 mm", "1 mm deep", "", 6),
    ("the damage is 0.5 mm deeper", "1.23152 mm", "0.5 mm deeper", f"4 * {MM} mm + 0.5 mm", 7),
    ("the hole goes through all but the last 5 plies", "11 plies", "all but the last 5 plies", "16 - 5", 11),
    ("5 of the 16 plies are still good", "11 plies", "5 of the 16 plies are still good", "16 - 5", 11),
    ("the hole stops 2 plies short of the other face", "14 plies", "2 plies short of the other face", "16 - 2", 14),
    ("a quarter of the thickness is still intact", "12 plies", "a quarter of the thickness is still intact", "16 * (1 - 1/4)", 12),
    ("the hole goes through all but the last ply", "15 plies", "all but the last ply", "16 - 1", 15),
    ("the damage reaches the mid-plane", "8 plies", "reaches the mid-plane", "16 / 2", 8),
    ("plies 1 to 6 are cut now", "6 plies", "plies 1 to 6", "6", 6), ("plies 5 to 16 are still sound", "4 plies", "plies 5 to 16 are still sound", "5 - 1", 4),
    ("the damage goes down through the 7th ply", "7 plies", "down through the 7th ply", "7", 7),
    ("the damage stops just above ply 6", "5 plies", "just above ply 6", "6 - 1", 5),
    ("only the outer ply is damaged", "1 ply", "only the outer ply is damaged", "1", 1),
    ("the damage goes down through the second 90 degree ply", "8 plies", "down through the second 90 degree ply", "8", 8),
    ("the damage stops at the first 90 ply", "3 plies", "stops at the first 90 ply", "4 - 1", 3),
])
def test_a_depth_is_the_value_its_working_gives(sentence, value, words, working, depth):
    assert run_of(made(sentence, item(D, value, words, working)))["damage"] == {**HELD["damage"], "depth": {"plies": depth, "from": "side_a"}}


def test_a_depth_goes_right_through_only_where_the_words_say_so():
    for words in ("the hole goes through the whole thickness", "the damage is right through all 16 plies", "The hole is through now."):
        assert run_of(made(words, item(D, "through", words)))["damage"]["depth"] == "through", words
    for words in ("the hole goes almost right through", "the hole goes through all but a few plies"):
        assert "how deep" in asked(made(words, item(D, "through", words))).lower(), words
    assert "right through the wall" in warned(made("the hole is 4 plies deep", item(D, "through", "the hole is 4 plies deep")))


def test_a_partial_damage_stays_on_its_side_and_the_other_side_is_the_one_across():
    out = made("the damage is 6 plies deep now", item(D, "6 plies", "6 plies deep"), held=FROM_B)
    assert run_of(out)["damage"]["depth"] == {"plies": 6, "from": "side_b"} and "side B" in out.steps[-1]["line"] and "the side it was on" in out.steps[-1]["line"]
    for held, side in ((HELD, "side_b"), (FROM_B, "side_a")):
        assert run_of(made("the damage is on the other side", item("damage_side", side, "on the other side"), held=held))["damage"]["depth"] == {"plies": 4, "from": side}
    out = made("plies 11 to 16 are cut", item(D, "6 plies", "plies 11 to 16 are cut", "16 - 10"), item("damage_side", "side_b", "plies 11 to 16 are cut"))
    assert out.question or out.reasons, "10 is no number of the message or the part"
    out = made("plies 11 to 16 are cut", item(D, "6 plies", "plies 11 to 16 are cut", "16 - 11 + 1"), item("damage_side", "side_b", "plies 11 to 16 are cut"))
    assert run_of(out)["damage"]["depth"] == {"plies": 6, "from": "side_b"}
    for words in ("plies 11 to 16 are cut", "all but the first 5 plies are cut"):
        working = "16 - 11 + 1" if "11" in words else "16 - 5"
        assert "side" in warned(made(words, item(D, f"{6 if '11' in words else 11} plies", words, working))), "a depth from the other face, and the form keeps the side"


# ---------------------------------------------------------------------------------------------------- where it is
X, Y = "damage_x", "damage_y"


@pytest.mark.parametrize(("sentence", "items", "at"), [
    ("move the damage to x = 90 mm, y = 40 mm", [item(X, "90 mm", "x = 90 mm"), item(Y, "40 mm", "y = 40 mm")], [90, 40, 0]),
    ("Shift the damage 20 mm towards the loaded end", [item(X, "120 mm", "20 mm towards the loaded end", "100 mm + 20 mm", "end-x-high")], [120, 40, 0]),
    ("the damage is 1 in further from the clamped end than I said", [item(X, "125.4 mm", "1 in further from the clamped end", "100 mm + 1 in", "end-x-low")], [125.4, 40, 0]),
    ("move the damage 10 mm away from the side at y = 0", [item(Y, "50 mm", "10 mm away from the side at y = 0", "40 mm + 10 mm", "end-y-low")], [100, 50, 0]),
    ("move the damage 10 mm in -x", [item(X, "90 mm", "10 mm in -x", "100 mm - 10 mm")], [90, 40, 0]),
    ("the damage is 60 mm away from the loaded end", [item(X, "140 mm", "60 mm away from the loaded end", "200 mm - 60 mm", "end-x-high")], [140, 40, 0]),
    ("60 mm from the clamped end and 30 mm up from the lower edge", [item(X, "60 mm", "60 mm from the clamped end", "", "end-x-low"),
                                                                        item(Y, "30 mm", "30 mm up from the lower edge", "", "end-y-low")], [60, 30, 0]),
    ("The damage sits 30 mm past the 10 mm hole.", [item(X, "80 mm", "30 mm past the 10 mm hole", "50 mm + 30 mm", "hole-W1-H1")], [80, 40, 0]),
    ("the damage is halfway between the two holes", [item(X, "100 mm", "halfway between the two holes", "(50 mm + 150 mm) / 2")], [100, 40, 0]),
    ("the damage is a quarter of the way along from the clamped end", [item(X, "50 mm", "a quarter of the way along from the clamped end", "200 mm / 4", "end-x-low")], [50, 40, 0]),
    ("the damage is in the middle of the panel after all", [item(X, "100 mm", "in the middle of the panel", "200 mm / 2"), item(Y, "40 mm", "in the middle of the panel", "80 mm / 2")], [100, 40, 0]),
])
def test_a_place_is_worked_from_the_part(sentence, items, at):
    assert run_of(made(sentence, *items))["damage"] == {**HELD["damage"], "at_mm": pytest.approx(at)}


def test_a_size_told_by_its_two_ends_gives_the_width_and_the_middle():
    ask = "The cut-out runs from 80 mm to 110 mm from the clamped end now."
    words = "from 80 mm to 110 mm from the clamped end"
    out = made(ask, item(W, "30 mm", words, "110 mm - 80 mm"), item(X, "95 mm", words, "(80 mm + 110 mm) / 2", "end-x-low"))
    assert run_of(out)["damage"] == {**HELD["damage"], "at_mm": [95, 40, 0], "diameter_mm": 30}


@pytest.mark.parametrize(("sentence", "items", "said"), [
    ("the damage is 60 mm from the loaded end", [item(X, "60 mm", "60 mm from the loaded end", "", "end-x-high")], "where its middle is"),
    ("the damage is 80 mm from the second rivet row", [item(X, "80 mm", "80 mm from the second rivet row", "", "end-x-low")], 'from "the second rivet row"'),
    ("move it 20 mm closer to the stringer", [item(X, "80 mm", "20 mm closer to the stringer", "100 mm - 20 mm", "end-x-low")], 'the stringer"'),
    ("the damage is in the wrong place", [], "where its middle is"),
    ("move the damage 20 mm to the left and work it again", [], "Where on the wall"),
    ("the damage is now beside the doubler", [], "where its middle is"),
])
def test_a_place_not_told_from_the_part_or_worked_the_wrong_way_is_asked(sentence, items, said):
    assert said in asked(made(sentence, *items))


# ---------------------------------------------------------------------------------------------------- the patch
@pytest.mark.parametrize(("sentence", "items", "held", "patch"), [
    ("use 8 steps", [item("steps", "8", "8 steps")], THROUGH, {"steps": 8}),
    ("make the patch 60 mm across", [item("patch_width", "60 mm", "60 mm across")], THROUGH, {"steps": 12, "across_mm": 60}),
    ("2 plies per step instead", [item("plies_per_step", "2", "2 plies per step")], THROUGH, {"plies_per_step": 2}),
    ("use EA 9696 instead", [item("adhesive", "EA 9696", "EA 9696")], THROUGH, {"steps": 12, "adhesive": {"name": "EA 9696"}}),
    ("cut the steps from side B", [item("damage_side", "side_b", "from side B")], THROUGH, {"steps": 12, "cut_from": "side_b"}),
    ("go back to your suggested patch", [item("patch", "suggested", "go back to your suggested patch")], THROUGH, None),
    ("make the steps 5 mm long", [item("step_length", "5 mm", "5 mm long")], {**THROUGH, "patch": {"steps": 8, "across_mm": 60}}, {"steps": 8, "step_length_mm": 5}),
    ("make the patch 10 mm wider", [item("patch_width", "94 mm", "10 mm wider", "84 mm + 10 mm")], HELD, {"across_mm": 94, "steps": 4}),
    ("drop one step", [item("steps", "3", "drop one step", "4 - 1")], HELD, {**HELD["patch"], "steps": 3}),
    ("make each step 2 mm longer", [item("step_length", "9.5 mm", "2 mm longer", "7.5 mm + 2 mm")], HELD, {"steps": 4, "step_length_mm": 9.5}),
    ("give the patch a radius of 60 mm", [item("patch_width", "120 mm", "radius of 60 mm", "2 * 60 mm")], HELD, {"across_mm": 120, "steps": 4}),
    ("work the damaged panel again", [], HELD, HELD["patch"]),
])
def test_the_patchs_sizes_are_stated_the_same_way(sentence, items, held, patch):
    run = run_of(made(sentence, *items, held=held))
    assert run["damage"] == held["damage"] and run.get("patch") == patch


def test_no_patch_or_a_patch_kept_as_it_is():
    assert run_of(made("work it without a patch", item("patch", "none", "without a patch")))["repaired"] is False
    for words in ("but keep the patch as it is", "with everything else as is"):
        assert run_of(made(f"widen the hole to 30 mm {words}", item(W, "30 mm", "30 mm")))["patch"] == HELD["patch"]


def test_changes_to_several_things_are_each_their_own():
    ask = "make the damage and the patch both 10 mm wider"
    run = run_of(made(ask, item(W, "34 mm", ask, "24 mm + 10 mm"), item("patch_width", "94 mm", ask, "84 mm + 10 mm")))
    assert (run["damage"]["diameter_mm"], run["patch"]["across_mm"]) == (34, 94)
    run = run_of(made("the damage is one inch across and half as deep as before", item(W, "1 in", "one inch across"), item(D, "2 plies", "half as deep", "4 / 2")))
    assert (run["damage"]["diameter_mm"], run["damage"]["depth"]["plies"]) == (25.4, 2)


@pytest.mark.parametrize("sentence", ["Make it 50 mm across", "it should be 50 mm wide now", "try a diameter of 50 mm"])
def test_a_new_width_that_may_be_the_damages_or_the_patchs_is_asked(sentence):
    words = sentence[sentence.index("50") - (12 if "diameter" in sentence else 0):]
    for what in (W, "patch_width"):
        assert made(sentence, item(what, "50 mm", words)).question == "Is 50 mm the new width of the damage, 24 mm now, or of the patch, 84 mm now?"
    assert run_of(made(f"{sentence}. the damage", item(W, "50 mm", words)))["damage"]["diameter_mm"] == 50
    assert run_of(made(sentence, item(W, "50 mm", words), held={**HELD, "patch": {}, "repaired": False}))["damage"]["diameter_mm"] == 50


# ---------------------------------------------------------------------------------------------------- what is refused, then asked
@pytest.mark.parametrize(("sentence", "items", "why", "ask"), [
    ("make the damage 10 mm wider", [item(W, "35 mm", "10 mm wider", "24 mm + 10 mm")], "34", "How wide"),
    ("make the damage 10 mm wider", [item(W, "36 mm", "10 mm wider", "24 mm + 12 mm")], "12 mm", "How wide"),
    ("the damage is 30 mm wide", [item(W, "30 mm", "30 mm across")], "not in the message", "How wide"),
    ("the damage is 30 mm wide", [item(W, "30 in", "30 mm wide", "30 in")], "30 in", ""),
    ("use 8 steps", [item("steps", "8.5", "8 steps", "8 + 0.5")], "", ""),
    ("the damage is 3.1 mm deep", [item(D, "3.1 mm", "3.1 mm deep")], "at most the wall's 2.9 mm", "How deep"),
])
def test_a_form_that_does_not_follow_is_refused_and_then_asked(sentence, items, why, ask):
    out = made(sentence, *items)
    assert out.reasons and why in " ".join(out.reasons) and out.asking and ask in out.asking, (out.reasons, out.asking)


@pytest.mark.parametrize(("sentence", "items", "said"), [
    ("the damage is 30 across", [item(W, "30 mm", "30 across", "30")], "Which unit is the 30 in"),
    ("the damage is 1.2 deep now", [item(D, "1.2 mm", "1.2 deep")], "Which unit is the 1.2 in"),
    ("the damage is 1.2 deep now", [], "1.2"), ("the damage is 30 mm wide and 12 mm long", [item(W, "30 mm", "30 mm wide")], "12 mm"),
    ("the hole is oval, 28 mm by 20 mm", [item(W, "28 mm", "28 mm")], "20 mm"), ("the damage area is 600 mm2", [item(W, "600 mm", "600 mm2")], ""),
    ("the damage is 0 mm deep", [item(D, "0 mm", "0 mm deep")], "How deep"), ("make the damage wider", [], "How wide"), ("make the damage deeper", [], "How deep"),
    ("the damage is 30 mm wide, shift the patch 5 mm over", [item(W, "30 mm", "30 mm wide")], "5 mm"),
    ("the hole is 10 mm wider at 36 mm", [item(W, "34 mm", "10 mm wider", "24 mm + 10 mm")], "36 mm"),
    ("the damage is through, leaving 20 plies sound", [item(D, "through", "through")], ""), ("the damage is 30 plies deep", [item(D, "30 plies", "30 plies deep")], "How deep"),
])
def test_what_the_message_leaves_open_or_the_form_leaves_out_is_asked(sentence, items, said):
    assert said in asked(made(sentence, *items))


@pytest.mark.parametrize(("sentence", "items", "named"), [
    ("can it still take 50 kN with a 30 mm hole", [item(W, "30 mm", "30 mm hole")], "50 kN"),
    ("is it good for a safety factor of 1.5 with a 30 mm hole", [item(W, "30 mm", "30 mm hole")], "1.5"),
    ("a tool dropped from 2 m left it 30 mm across", [item(W, "30 mm", "30 mm across")], "2 m"),
])
def test_a_number_no_run_takes_is_named_on_the_card(sentence, items, named):
    out = made(sentence, *items)
    assert run_of(out)["damage"]["diameter_mm"] == 30 and out.steps[-1]["line"].endswith(f"Not used in this run: {named}.")


@pytest.mark.parametrize("sentence", [
    "the damage is 30 mm wide, not 24, and 4 plies deep", "the damage is now 30 mm by 30 mm", "the damage is 30 mm wide on this 200 by 80 mm panel",
    "the damage is 30 mm wide and the panel is 2.9 mm thick",
])
def test_a_number_the_form_used_or_the_part_has_is_no_question(sentence):
    out = made(sentence, item(W, "30 mm", "30 mm"))
    assert run_of(out)["damage"]["diameter_mm"] == 30 and "Not used" not in out.steps[-1]["line"]


# ---------------------------------------------------------------------------------------------------- the plies
STACK = [45, -45, 0, 90] * 2 + [90, 0, -45, 45] * 2


@pytest.mark.parametrize(("sentence", "plies", "angles"), [
    ("Add two more 45 degree plies, one on each face.", "new 45, 1-16, new 45", [45, *STACK, 45]),
    ("Take out the two middle plies.", "1-7, 10-16", STACK[:7] + STACK[9:]),
    ("Remove the outermost ply on side A", "2-16", STACK[1:]),
    ("take all the 90 degree plies out", "1-3, 5-7, 10-12, 14-16", [a for a in STACK if a != 90]),
    ("make the 90 degree plies 45", "1-3, 4=45, 5-7, 8=45, 9=45, 10-12, 13=45, 14-16", [45 if a == 90 else a for a in STACK]),
    ("swap the 0 and 90 plies", "1, 2, 3=90, 4=0, 5, 6, 7=90, 8=0, 9=0, 10=90, 11, 12, 13=0, 14=90, 15, 16", [{0: 90, 90: 0}.get(a, a) for a in STACK]),
    ("Relay it as [0/90]2s", "new 0, new 90, new 0, new 90, new 90, new 0, new 90, new 0", [0, 90, 0, 90, 90, 0, 90, 0]),
    ("Ply 3 should be at 30 degrees.", "1, 2, 3=30, 4-16", [45, -45, 30, *STACK[3:]]),
])
def test_the_plies_are_listed_as_they_then_are(sentence, plies, angles):
    out = made(f"{sentence} Work it again.", plies=plies, plies_words=sentence)
    run_of(out)
    change = next(s["change"] for s in out.steps if s["tool"] in ("layup", "add_plies"))
    assert change["angles"] == angles if change["action"] == "layup" else change["angles"] == [45]
    assert f"{len(angles)} plies" in out.steps[0]["line"] or f"become {len(angles)}" in out.steps[0]["line"] or f"stay {len(angles)}" in out.steps[0]["line"]


@pytest.mark.parametrize(("sentence", "plies", "said"), [
    ("Add two 45 degree plies on each face", "new 45, 1-16, new 45", "Which plies change"), ("Add two 45 degree plies, one on each face", "new 30, 1-16, new 30", "Which plies change"),
    ("Add two 45 degree plies", "new 45, 1-16, new 45", "where they go"), ("take out two of the 0 plies", "1, 2, 4-13, 15, 16", "Which of them"),
    ("take out the two middle plies", "1-8, 10-16", ""), ("take out ply 3", "1-3, 5-16", ""), ("add two plies, one on each face", "new 45, 1-16, new 45", "At what angle"),
    ("make the panel thicker with some more plies", "new 45, 1-16, new 45", ""),
])
def test_a_list_of_plies_the_words_do_not_give_is_asked(sentence, plies, said):
    assert said in asked(made(sentence, plies=plies, plies_words=sentence))


def test_a_new_material_keeps_the_ply_thickness_only_where_the_words_say_so():
    material = item("material", "as4-8552", "AS4/8552")
    assert "How thick is one ply" in asked(made("Change it to AS4/8552", material))
    for words in ("but don't change how thick the plies are", "with the present ply thickness", "and leave the ply thickness alone"):
        ask = f"Change the material to AS4/8552 {words}"
        out = made(ask, material, item("ply_thickness", f"{MM} mm", words, f"{MM} mm"))
        assert run_of(out) and [s["tool"] for s in out.steps] == ["change_material", "check", "damage"], ask
        assert out.steps[0]["change"]["material"] == "as4-8552"
    out = made("AS4/8552 now, 3.04 mm in total", material, item("ply_thickness", "0.19 mm", "3.04 mm in total", "3.04 mm / 16"))
    assert run_of(out) and out.steps[0]["change"]["thickness_mm"] == pytest.approx(0.19)


def test_a_value_kept_by_the_words_and_changed_by_the_form_is_a_warning():
    ask = "Change the material to AS4/8552 at 0.2 mm a ply but keep the panel thickness"
    out = made(ask, item("material", "as4-8552", "AS4/8552"), item("ply_thickness", "0.2 mm", "0.2 mm a ply"))
    assert warned(out) == "Your message may keep something this plan changes: the wall thickness from 2.926 mm to 3.2 mm."
    ask = "Add 45 degree plies, one on each face, without changing the total thickness"
    assert "the wall thickness from 2.926 mm to 3.292 mm" in warned(made(ask, plies="new 45, 1-16, new 45", plies_words="Add 45 degree plies, one on each face"))


# ---------------------------------------------------------------------------------------------------- what stands on a plan as a warning (amendment 11)
@pytest.mark.parametrize(("sentence", "items", "says"), [
    ("make the damage 10 mm wider", [item(W, "10 mm", "10 mm wider")], "by how much the damage's width changes from the 24 mm it has now. This plan takes 10 mm as the new value"),
    ("There is another 10 mm on the hole.", [item(W, "10 mm", "another 10 mm on the hole")], "This plan takes 10 mm as the new value itself"),
    ("Shift the damage 20 mm towards the loaded end", [item(X, "80 mm", "20 mm towards the loaded end", "100 mm - 20 mm", "end-x-high")], "This plan moves it the other way, from x = 100 to 80 mm"),
    ("the damage is 60 mm from the loaded end", [item(X, "60 mm", "60 mm from the loaded end", "", "end-x-low")], 'Your message measures from "the loaded end". This plan measures from the end at x = 0 mm'),
    ("only the first 4 plies are sound", [item(D, "through", "only the first 4 plies are sound")], "This plan has the damage right through the wall"),
])
def test_a_doubt_of_the_wording_is_a_warning_and_the_plan_stands(sentence, items, says):
    assert says in warned(made(sentence, *items))


def test_a_plan_with_nothing_in_doubt_carries_no_warning():
    assert warned(made("the damage is 30 mm wide", item(W, "30 mm", "30 mm wide"))) == ""


@pytest.mark.parametrize(("sentence", "value", "working", "plies", "says"), [
    ("0.079 in of good laminate is left", "0.91948 mm", f"{16 * MM:.5f} mm - 0.079 in", 5, "which is 5.03 plies and is taken as 5"),
    ("the damage is 1 mm deep", "1 mm", "1 mm", 6, "reaches into 6"), ("the damage is 0.9 mm deep", "0.9 mm", "0.9 mm", 5, "reaches into 5"),
    ("the damage is 0.01 mm deep", "0.01 mm", "0.01 mm", 1, "reaches into 1"),
])
def test_a_depth_a_little_past_a_ply_is_that_ply(sentence, value, working, plies, says):
    out = made(sentence, item(D, value, sentence, working))
    assert run_of(out)["damage"]["depth"]["plies"] == plies and says in out.steps[-1]["line"]


def test_pi_is_a_number_a_working_may_use():
    for working in ("110 mm / pi", "110 mm / π", "110 mm / 3.14159"):
        out = made("the rim of the damage is 110 mm round", item(W, "35.01 mm", "110 mm round", working))
        assert run_of(out)["damage"]["diameter_mm"] == pytest.approx(35.014, abs=1e-3)


@pytest.mark.parametrize(("sentence", "value", "state"), [
    ("Keep the IM7 fibre but go to the BT250E-6 resin at 0.14 mm a ply", "im7-bt250e-6", "warned"), ("Change it to AS4/8552 at 0.2 mm a ply", "as4-8552", "clean"),
    ("Change it to AS4 at 0.2 mm a ply", "as4-3501-6", "refused"), ("Go to a stiffer fibre at 0.2 mm a ply", "im7-bt250e-6", "refused"),
])
def test_a_material_named_in_pieces_is_taken_with_a_warning_and_one_not_named_is_refused(sentence, value, state):
    size = "0.14 mm" if "0.14" in sentence else "0.2 mm"
    out = made(sentence, item("material", value, sentence), item("ply_thickness", size, f"{size} a ply"))
    assert ("refused" if out.reasons else "warned" if warned(out) else "clean") == state, out.reasons


def test_two_sizes_that_disagree_are_set_against_each_other():
    ask = "Damage now measures 1.25 in (38 mm) across"
    for value in ("1.25 in", "38 mm"):
        assert made(ask, item(W, value, ask)).question == "Your message gives 1.25 in and 38 mm for one size, and they differ: 1.25 in is 31.75 mm. Which one is right?"
    assert run_of(made("Damage now measures 1.25 in (32 mm) across", item(W, "1.25 in", "1.25 in (32 mm) across")))


def test_a_unit_the_message_gives_is_not_asked():
    offer = pp.read_offer(part_map(PANEL), SETUP, HELD)
    asks = {**plan(service="repair"), "steps": [], "question": "Is the ply thickness of 0.0075 in inches or in millimetres?"}
    out = pp.check_part_plan(asks, pp.mils_in_inches("the tape cured to 7.5 mil a ply, work the damage again"), offer, checker)
    assert out.question is None and "0.0075 in" in out.reasons[0]
    asks["question"] = "Is the 30 in millimetres or in inches?"
    assert pp.check_part_plan(asks, "the damage is 30 wide", offer, checker).question


# ---------------------------------------------------------------------------------------------------- the arithmetic alone
@pytest.mark.parametrize(("text", "mm"), [
    ("24 mm + 10 mm", 34), ("1 in - 5 mm", 20.4), ("(80 mm + 110 mm) / 2", 95), ("2 5/16 in", 58.7375), ("24 mm * (1 + 25 %)", 30), ("24 mm × 3/4", 18), ("2.5 cm", 25),
])
def test_the_arithmetic_is_done_again(text, mm):
    assert float(df.work(text).value) == pytest.approx(mm)


@pytest.mark.parametrize("text", ["", "24 mm +", "24 mm ** 9", "__import__('os')", "24 mm * 3 mm", "1 / 0", "(" * 200 + "1", "24 mm + x"])
def test_a_working_that_is_no_arithmetic_is_refused(text):
    with pytest.raises(df.Wrong):
        df.work(text)


# ---------------------------------------------------------------------------------------------------- a plan that waits, and a stage of its own
def test_a_change_of_a_waiting_plan_is_the_form_again_and_the_number_it_replaced_is_no_question():
    first, change = "make the hole 30 mm and use 8 steps", "use 6 steps"
    with changed_by(change):
        out = made(f"{first}. {change}.", item(W, "30 mm", "30 mm"), item("steps", "6", change), held=THROUGH)
    run = run_of(out)
    assert (run["damage"]["diameter_mm"], run["patch"]) == (30, {"steps": 6})


def test_the_form_is_offered_only_beside_a_damaged_part_and_then_in_place_of_the_steps_that_copy_words():
    copying = {"damage", "layup", "add_plies", "change_material"}
    alone, beside = (set(pp.tools_on_offer(pp.read_offer(part_map(PANEL), SETUP, held))) for held in (None, HELD))
    assert copying <= alone and "change_damaged" not in alone
    assert "change_damaged" in beside and not copying & beside


def test_a_length_in_mil_reaches_the_form_in_inches():
    ask = "the damage is 900 mil wide now"
    model = Scripted(plan(step("change_damaged", pp.mils_in_inches(ask), walls=["W1"], changes=[item(W, "0.9 in", "0.9 in wide")]), service="repair"))
    out = pp.make_part_plan(ClaudeAssistant("claude-opus-5-5", client=model), ask, pp.read_offer(part_map(PANEL), SETUP, HELD), checker, [], ["repair"])
    assert out.state == "proposed" and out.steps[-1]["damage"]["damage"]["diameter_mm"] == pytest.approx(22.86), (out.reason, out.question)
