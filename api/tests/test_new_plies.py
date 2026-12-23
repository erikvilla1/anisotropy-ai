"""One angle a sentence gives every ply is every new ply's (ADR-0136 amendment 9)."""

import json

import pytest

from anisotropy_api import draft, new_plies, planner_kinds as kinds

TOP = json.loads((kinds.setup_tools.REPO / "lib" / "repair-choices.json").read_text(encoding="utf-8"))["external"]


@pytest.mark.parametrize(("sentence", "angle", "every"), [
    ("Go to 5 steps, all plies at 0 degrees.", 0, True), ("12 plies of wet layup glass, all at 0 degrees, 0.01 in per ply", 0, True),
    ("Add a step, each ply at 45°", 45, True), ("add two steps with every new ply -45 deg", -45, True), ("all the plies are laid at 22.5°.", 22.5, True),
    ("Add a step with a ply at 0 degrees.", 0, False), ("Add a step, all its plies at 0 and 90 degrees.", 0, False),
    ("all plies [0/90]", 0, False), ("make each step 45 mm long and add one with a 45 degree ply", 45, False), ("all at 30 degrees", 0, False),
])
def test_one_angle_for_every_ply_is_read_only_where_the_sentence_says_every(sentence, angle, every):
    assert new_plies.one_angle_for_every_ply(angle, sentence) is every


def test_the_plies_that_take_it_are_counted_on_the_repair():
    said = "all plies at 0 degrees"
    assert TOP["steps"]["count"] == 3 and TOP["steps"]["plies"] == 2
    assert new_plies.every_new_ply(TOP, "set_steps", 5, [0], said) == [0, 0, 0, 0]
    assert new_plies.every_new_ply(TOP, "add_steps", 1, [0], said) == [0, 0]
    assert new_plies.every_new_ply(TOP, "add_steps", 1, [0], "a ply at 0 degrees") == [0]  # one ply's angle: the engine asks for the other
    assert new_plies.every_new_ply(TOP, "add_steps", 1, None, said) is None  # none given is none filled in
    assert new_plies.every_new_ply(TOP, "set_steps", 2, [0], said) == [0]


def test_the_repair_planner_and_the_first_draft_take_it():
    ask = "Go to 5 steps, all the new plies at 0 degrees."
    raw = {"steps": [{"tool": "set_steps", "args": {**dict.fromkeys(kinds.REPAIR_ARGS), "count": "5", "angles": ["0"]}, "quote": ask}], "question": None, "unread": []}
    out = kinds.check_repair_plan(raw, ask, TOP)
    assert not out.reasons and out.steps[0]["change"]["angles"] == [0, 0, 0, 0], out.reasons
    start = draft.starts(True)["repair_on_top"]
    ((change, _),) = draft.laid("repair_on_top", start, [({"action": "set_steps", "count": 5, "angles": [0]}, ask)], ask)
    assert change["angles"] == [0, 0, 0, 0] and draft.made_on("repair_on_top", start, [change], True).ok


def test_a_count_the_template_already_has_is_said_and_changes_nothing():
    shape = draft.shape_of("repair_on_top", draft.starts(True)["repair_on_top"], True)
    assert draft.as_it_is({"action": "regroup", "count": 2}, shape, ("set_steps",)) == "Plies in each step: 2, as the template has it"
    assert draft.as_it_is({"action": "set_steps", "count": 3}, shape) == "Steps: 3, as the template has it"
    assert draft.as_it_is({"action": "regroup", "count": 3}, shape) is None
    assert draft.as_it_is({"action": "regroup", "count": 2}, shape, ("regroup_steps",)) is None  # regrouped before it: it is a change
