"""Slips a model may make in the form of a change to a damaged part (ADR-0237 amendments 10 and 11, `damage_doubts.py`): each is planned with a warning that
says what the message seems to say and what the plan does, or is asked where the words leave a value out. The right answers to messages like these are in
`test_damage_changes_whole.py`, where no warning may stand on them but those named there."""

import pytest
from test_damage_form import item, made

GROWN, OUT = "the damaged spot has grown 0.125 in all the way round", "the delam runs 0.6 in out from its center in every direction"
SOUND, NEARER = "13 of the 16 plies are still good, damage is on side B", "damage is 10 mm closer to the clamped end"
HOLE, PULLED = "its centre is 46 mm from the centre of the 10 mm hole, between the holes", "the damage is 4.2 in from the end we pull on"
ENDS, RADIUS, FIRST = "the damage starts at x = 84 mm and ends at x = 112 mm", "the damage radius is 14 mm", "the first ply left sound is ply 3"
MIDDLE, BOTTOM = "Remove the two 90s at the mid-plane", "add a 0 ply on the bottom face"


def warned(out) -> str:
    """The warnings of a plan that stands, on its run and nowhere else."""
    assert not out.reasons and out.question is None, (out.reasons, out.question)
    assert all("warnings" not in step for step in out.steps[:-1]) and out.steps[-1]["tool"] == "damage"
    return " ".join(out.steps[-1].get("warnings") or [])


@pytest.mark.parametrize(("sentence", "form", "why"), [
    (GROWN, ("damage_width", "27.175 mm", "24 mm + 0.125 in"), "a radius, or an amount on every side"),
    (GROWN, ("damage_width", "3.175 mm", "0.125 in"), "a radius, or an amount on every side"),
    (OUT, ("damage_width", "0.6 in", "0.6 in"), "a radius, or an amount on every side"),
    (RADIUS, ("damage_width", "14 mm", "14 mm"), "a radius, or an amount on every side"),
    (SOUND, ("damage_depth", "13 plies", "13"), "as the plies left sound"),
    (SOUND, ("damage_depth", "3 plies", "16 - 13"), "side b"),
    (FIRST, ("damage_depth", "3 plies", "3"), "as the plies left sound"),
    (NEARER, ("damage_x", "110 mm", "100 mm + 10 mm"), "nearer to what stands at x = 0 mm"),
    (NEARER, ("damage_x", "10 mm", "10 mm"), "by 10 mm"),
    (NEARER, ("damage_x", "190 mm", "200 mm - 10 mm", "end-x-high"), 'measures from "the clamped end"'),
    (HOLE, ("damage_x", "46 mm", "46 mm"), "x = 50 mm"),
    (HOLE, ("damage_x", "104 mm", "150 mm - 46 mm", "hole-W1-H2"), "x = 50 mm"),
    (PULLED, ("damage_x", "106.68 mm", "0 mm + 4.2 in", "end-x-low"), "the end we pull on"),
    (ENDS, ("damage_width", "28 mm", "112 mm - 84 mm"), "whose middle is x = 98 mm"),
    (ENDS, ("damage_x", "98 mm", "(84 mm + 112 mm) / 2"), "28 mm across"),
    ("the damage is on the bottom, same depth", ("damage_side", "side_a", ""), "on the bottom"),
])
def test_a_slip_is_planned_with_a_warning(sentence, form, why):
    what, value, working, *frm = form
    out = made(sentence, item(what, value, sentence, working, *frm))
    assert why in warned(out)


@pytest.mark.parametrize(("sentence", "form", "asks"), [
    ("the damage sits 9 mm off the lengthwise centreline", ("damage_y", "49 mm", "40 mm + 9 mm"), "Which way is the damage off that line"),
    ("NDI gives the damage depth as 2", ("damage_depth", "2 plies", "2"), "a number of plies, or a length"),
    ("The centre of the damage is 44 mm from the centre of the hole", ("damage_x", "94 mm", "50 mm + 44 mm", "hole-W1-H1"), "the 10 mm hole at x = 50 mm or the 16 mm hole at x = 150 mm"),
    ("Turns out the damage goes deeper than that", ("damage_depth", "5 plies", "4 + 1"), "How deep does the damage go now"),
])
def test_a_value_the_words_leave_out_is_asked(sentence, form, asks):
    what, value, working, *frm = form
    out = made(sentence, item(what, value, sentence, working, *frm))
    assert asks in (out.question or ""), (out.reasons, out.question)


@pytest.mark.parametrize(("sentence", "plies", "why"), [
    (MIDDLE, "1-3, 5-12, 14-16", "changes none there"), (BOTTOM, "new 0, 1-16", "side B alone"), (BOTTOM, "new 0, 1-16, new 0", "side B alone")])
def test_plies_changed_where_the_words_do_not_say_are_planned_with_a_warning(sentence, plies, why):
    out = made(sentence, plies=plies, plies_words=sentence)
    assert why in warned(out)


def test_plies_changed_where_the_words_say_are_planned():
    for sentence, plies in ((MIDDLE, "1-7, 10-16"), (BOTTOM, "1-16, new 0")):
        out = made(sentence, plies=plies, plies_words=sentence)
        assert not warned(out)
