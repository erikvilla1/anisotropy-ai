"""A plan held to its whole message (ADR-0237 amendment 9): every number used, asked about or named on the card; what the words keep kept; a place measured only from the edge
the words name; and the sizes, the depths and the layups told against what the part has now. No model is called: each plan is what a model might answer, written here,
the wrong ones among them."""

from __future__ import annotations

from decimal import Decimal

import pytest
from part_check import checker, part_map
from test_part_damage_plan import PANEL, SETUP, planned, request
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


# ---------------------------------------------------------------------------------------------------- what a place is measured from
# ---------------------------------------------------------------------------------------------------- sizes told against the ones held
def test_a_change_of_a_size_is_what_it_is_of_and_how_much():
    [one] = size_changes.changes("the hole was opened up by 0.125 inch")
    assert (one.what, one.by, one.times) == ("across", Decimal("0.125"), None)
    for words in ("the hole is 10 mm wider than the patch", "half the thickness deep", "move the hole 10 mm further from the clamped end", "use 2 steps", "double-sided tape", "it is half way through"):
        assert size_changes.changes(words) == [], words


# ---------------------------------------------------------------------------------------------------- a depth told by which plies are cut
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
