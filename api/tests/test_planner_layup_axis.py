"""A layup step's angles counted from x are turned into the page's count from y, the length, and the step says so (ADR-0088 amendment
13), as the chat's rows are (amendment 9). Every statement here is made up for the test."""

from __future__ import annotations

from anisotropy_api import planner
from test_planner import COUPON, PLATE, step


def layup_plan(sentence: str, layup: str, content=PLATE):
    plan = {"steps": [step("layup", layup, value=layup), step("run", "solve it")], "question": None, "unread": []}
    return planner.check_plan(plan, sentence, content)


def test_a_layup_with_zero_along_x_is_turned_and_says_so():
    sentence = "Lay the panel up as [0/45/-45/90]s with 0 along x, clamp its edges and solve it."
    checked = layup_plan(sentence, "[0/45/-45/90]s")
    assert checked.ok, checked.reasons
    first = checked.steps[0]
    assert first["change"] == {"action": "layup", "value": "[90/-45/45/0]s"}
    assert first["derived"] == "[0/45/-45/90]s counted from x is [90/-45/45/0]s counted from y, as this page counts"
    assert first["line"].endswith("(" + first["derived"] + ")")


def test_angles_from_the_x_axis_are_turned_on_a_coupon_too():
    checked = layup_plan("A [30/-30]2s coupon, angles from the x axis; solve it.", "[30/-30]2s", COUPON)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["value"] == "[-60/60/-60/60]s"  # the repeat written out


def test_a_layup_counted_from_the_length_or_named_from_no_axis_is_kept_as_written():
    for sentence in ("Lay the panel up as [0/90]s with 0 along the length and solve it.", "Lay the panel up as [0/90]s and solve it."):
        checked = layup_plan(sentence, "[0/90]s")
        assert checked.ok, checked.reasons
        assert checked.steps[0]["change"] == {"action": "layup", "value": "[0/90]s"} and "derived" not in checked.steps[0]


def test_a_layup_counted_from_both_axes_is_refused():
    checked = layup_plan("Lay the panel up as [0/90]s with 0 along x; angles from the y axis are also fine. Solve it.", "[0/90]s")
    assert not checked.ok
    assert any("from x and from y" in r for r in checked.reasons)
