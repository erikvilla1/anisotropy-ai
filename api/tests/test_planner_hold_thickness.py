"""A plate's edge held along itself through its full thickness is held at every height: the plan's hold also holds the matching tilt,
and its line says so (ADR-0101 amendment 9). Every statement here is made up for the test."""

from __future__ import annotations

from anisotropy_api import planner
from test_planner import PLATE, step

SENTENCE = ("Make a made-up panel. Supports. Its four edges are held across the full thickness: on the left and right edges it cannot "
            "move in z nor slide along the edge; on the bottom and top edges the same. Each edge may turn about its own line. Put a "
            "uniform 2 kPa on the face and solve it.")


def holds(sentence: str, *given):
    plan = {"steps": [*(step("hold", quote, region=region, dofs=dofs) for region, dofs, quote in given), step("run", "solve it")],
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
