"""A plate's edge held along itself through its full thickness is held at every height: the plan's hold also holds the matching tilt,
and its line says so (ADR-0101 amendment 9). Every statement here is made up for the test."""

from __future__ import annotations

from anisotropy_api import planner
from test_planner import PLATE, step

SENTENCE = ("Make a made-up panel. Supports. Its four edges are held across the full thickness: on the left and right edges it cannot "
            "move in z nor slide along the edge; on the bottom and top edges the same. Each edge may turn about its own line. Put a "
            "uniform 2 kPa on the face and solve it.")


def holds(sentence: str, *given):
    plan = {"steps": [*(step("hold", quote, region=region, dofs=dofs) for region, dofs, quote in given),
                      step("pressure", "Put a uniform 2 kPa on the face", region="Face", value="2", unit="kPa"), step("run", "solve it")],
            "question": None, "unread": []}
    return planner.check_plan(plan, sentence, PLATE)


def test_an_edge_held_along_itself_through_the_whole_thickness_holds_its_tilt():
    checked = holds(SENTENCE, ("Edge-Left", [2, 3], "on the left and right edges it cannot move in z nor slide along the edge"),
                    ("Edge-Bottom", [1, 3], "on the bottom and top edges the same"))
    assert checked.ok, checked.reasons
    left, bottom = checked.steps[0], checked.steps[1]
    assert left["change"]["dofs"] == [2, 3, 4] and bottom["change"]["dofs"] == [1, 3, 5]
    assert left["derived"] == "held through the thickness, so held at every height: y with the tilt about x"
    assert bottom["derived"] == "held through the thickness, so held at every height: x with the tilt about y"
    assert left["line"].endswith("(" + left["derived"] + ")")


def test_no_tilt_without_the_words_or_past_a_full_stop():
    plain = SENTENCE.replace(" across the full thickness", "")
    checked = holds(plain, ("Edge-Left", [2, 3], "on the left and right edges it cannot move in z nor slide along the edge"))
    assert checked.ok and checked.steps[0]["change"]["dofs"] == [2, 3] and "derived" not in checked.steps[0]
    # the plies' axis 3 runs through the thickness in another sentence: no hold is changed by it
    other = "Axis 3 runs through the thickness. " + plain
    checked = holds(other, ("Edge-Left", [2, 3], "on the left and right edges it cannot move in z nor slide along the edge"))
    assert checked.ok and checked.steps[0]["change"]["dofs"] == [2, 3]


def test_a_hold_out_of_plane_alone_gains_nothing():
    checked = holds(SENTENCE, ("Edge-Left", [3], "on the left and right edges it cannot move in z"))
    assert checked.ok and checked.steps[0]["change"]["dofs"] == [3] and "derived" not in checked.steps[0]


AFTER = ("Make a made-up panel 300 mm square. All four sides rest on simple supports (every side is kept in z and from slipping along "
         "itself over the full thickness, and turns freely). Put a uniform 2 kPa on the face and solve it.")


def test_the_words_after_the_quote_in_the_same_sentence_hold_it_too():
    # the hold quoted by its first words, its height said after them in the same sentence (ADR-0101 amendment 11)
    checked = holds(AFTER, ("Edge-Left", [2, 3], "All four sides rest on simple supports"),
                    ("Edge-Top", [1, 3], "every side is kept in z and from slipping along itself"))
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["dofs"] == [2, 3, 4] and checked.steps[1]["change"]["dofs"] == [1, 3, 5]
    # a full stop ends the sentence the words belong to, unless the next one opens on every edge (ADR-0101 amendment 15)
    split = AFTER.replace("simple supports (every", "simple supports. Every").replace("freely).", "freely.")
    checked = holds(split, ("Edge-Left", [2, 3], "All four sides rest on simple supports"))
    assert checked.ok and checked.steps[0]["change"]["dofs"] == [2, 3, 4]
    apart = AFTER.replace("simple supports (every", "simple supports. The panel's every").replace("freely).", "freely.")
    checked = holds(apart, ("Edge-Left", [2, 3], "All four sides rest on simple supports"))
    assert checked.ok and checked.steps[0]["change"]["dofs"] == [2, 3]


def test_words_after_the_quote_that_turn_to_another_edge_are_not_its_own():
    sentence = ("Make a made-up panel 300 mm square. The left edge is held in z and along y, and the bottom edge in z and along x "
                "across its full thickness. Put a uniform 2 kPa on the face and solve it.")
    checked = holds(sentence, ("Edge-Left", [2, 3], "The left edge is held in z and along y"),
                    ("Edge-Bottom", [1, 3], "the bottom edge in z and along x across its full thickness"))
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["dofs"] == [2, 3] and checked.steps[1]["change"]["dofs"] == [1, 3, 5]
