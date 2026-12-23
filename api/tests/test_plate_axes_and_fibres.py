"""A plate stated in the sentence's own x and y: a size given along an axis is the width or the length it lies along (ADR-0163 amendment 5),
a layup given ply by ply as the axis each ply's fibres run along is read by the server (ADR-0088 amendment 15), a pressure written in
cosines from the middle is the double half-sine (ADR-0054 amendment 4), and a place measured from the middle is written as the page
measures it, from the corner (ADR-0181 amendment 7). Every statement here is made up for the test."""

from __future__ import annotations

from anisotropy_api import draft, planner
from anisotropy_api.proposals import fibre_layup
from test_planner import PLATE, step

PANEL = {**PLATE, "form": {**PLATE["form"], "length": "180", "width": "300"}}


def plan(sentence: str, *steps, content=PANEL):
    return planner.check_plan({"steps": list(steps), "question": None, "unread": []}, sentence, content)


# ------------------------------------------------------------------------------------------------- sizes along an axis (the draft)

def drafted(*steps):
    return {"template": "plate", "steps": list(steps), "fea": [], "question": None, "unread": []}


def size(quote: str, key: str, value: str):
    return {"tool": "set", "args": {name: {"size": key, "value": value, "unit": "mm"}.get(name) for name in draft.ARGS}, "quote": quote}


def sizes_of(checked):
    return {s["change"]["size"]: s["change"]["value"] for s in checked.steps if s["tool"] == "set"}


def test_a_size_given_along_x_is_the_width_and_along_y_the_length():
    sentence = "A flat plate 300 mm along x and 180 mm along y."
    offered = draft.starts(plates=True)
    kept = draft.check_draft(drafted(size("300 mm along x", "width", "300"), size("180 mm along y", "length", "180")), sentence,
                             offered, every=True)
    assert kept.ok, kept.reasons
    # named the other way round, each is put on the side its axis names, and its line says why (ADR-0163 amendment 10)
    turned = draft.check_draft(drafted(size("300 mm along x", "length", "300"), size("180 mm along y", "width", "180")), sentence,
                               offered, every=True)
    assert turned.ok, turned.reasons
    assert sizes_of(turned) == sizes_of(kept) == {"width": "300", "length": "180"}
    lines = [s["line"] for s in turned.steps if s["tool"] == "set"]
    assert lines[0].endswith(", because the words give it along x") and lines[1].endswith(", because the words give it along y")
    assert not any("because" in s["line"] for s in kept.steps)


def test_two_sizes_given_along_one_axis_are_not_settled_by_code():
    """ADR-0163 amendment 10: a move that would change one side twice keeps the refusal."""
    sentence = "A flat plate 300 mm along x and 180 mm wide."
    both = draft.check_draft(drafted(size("300 mm along x", "length", "300"), size("180 mm wide", "width", "180")), sentence,
                             draft.starts(plates=True), every=True)
    assert not both.ok
    assert both.reasons[0] == ("the set step: its quote gives the size along x, which is this part's width (x runs across the width, "
                                 "y along the length), not its length")


def test_letters_in_brackets_outweigh_long_and_wide():
    """ADR-0163 amendment 10: one quote for both sizes, and a sentence that turns the axes itself."""
    offered = draft.starts(plates=True)
    quote = "340 mm long (x) and 190 mm wide (y)"
    sentence = f"A flat plate, {quote}."
    checked = draft.check_draft(drafted(size(quote, "length", "340"), size(quote, "width", "190")), sentence, offered, every=True)
    assert checked.ok, checked.reasons
    assert sizes_of(checked) == {"width": "340", "length": "190"}
    turned = f"A flat plate, {quote}. Its x axis runs along the length."
    checked = draft.check_draft(drafted(size(quote, "length", "340"), size(quote, "width", "190")), turned, offered, every=True)
    assert checked.ok, checked.reasons
    assert sizes_of(checked) == {"length": "340", "width": "190"}


def test_a_size_with_no_axis_or_on_a_sentence_whose_x_runs_along_the_length_is_read_so():
    assert draft.size_axis_reason("plate", {"action": "set", "size": "length"}, "a 300 mm long plate", "a 300 mm long plate") is None
    sentence = "Its x axis runs along the length; the plate is 300 mm in the x direction."
    assert draft.size_axis_reason("plate", {"action": "set", "size": "length"}, "300 mm in the x direction", sentence) is None
    assert draft.size_axis_reason("plate", {"action": "set", "size": "width"}, "300 mm in the x direction", sentence) is not None
    assert draft.size_axis_reason("wing", {"action": "set", "size": "span"}, "5 m along y", "5 m along y") is None


# ------------------------------------------------------------------------------------------------- plies given by their fibres' axis

TABLE = ("| Ply | Fibre direction | t, mm |\n"
         "| a | y | 0.3 |\n"
         "| b | x | 0.5 |\n"
         "| c | y | 0.3 |")


def test_a_list_of_fibre_axes_is_read_ply_by_ply_bottom_first_in_the_pages_angles():
    sentence = ("A 300 mm by 180 mm panel of three plies, listed from the top face down, fibres parallel to y, parallel to y, "
                "parallel to x. Run it.")
    words = "parallel to y, parallel to y, parallel to x"
    checked = plan(sentence, step("layup", words, value=words), step("run", "run it"))
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"] == {"action": "layup", "value": "[90/0/0]"}  # the top ply listed first, written bottom first
    assert checked.steps[0]["derived"] == ("“parallel to y, parallel to y, parallel to x” read bottom first: along x is 90, along y is 0, "
                                           "counted from the length")


def test_a_table_of_fibre_axes_and_unequal_plies_is_read_and_the_thicknesses_go_bottom_first():
    sentence = f"A panel, plies listed from the bottom:\n\n{TABLE}\n\nRun it."
    checked = plan(sentence, step("layup", TABLE, value=TABLE),
                   step("stack", TABLE, key="ply_thickness", value="0.3, 0.5, 0.3", unit="mm"), step("run", "run it"))
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"] == {"action": "layup", "value": "[0/90/0]"}
    assert checked.steps[0]["derived"] == "the table's fibre column read bottom first: along x is 90, along y is 0, counted from the length"
    assert "|" not in checked.steps[0]["line"]  # the table is named, never shown raw on the card
    assert checked.steps[1]["change"]["value"] == "0.3, 0.5, 0.3"


def test_fibre_axes_with_no_face_named_are_read_only_when_the_order_does_not_matter():
    assert fibre_layup("y-direction, x-direction, y-direction", "", "") == (
        "[0/90/0]", "read bottom first: along x is 90, along y is 0, counted from the length")
    refused = fibre_layup("y-direction, y-direction, x-direction", "", "")
    assert isinstance(refused, str) and "the first is the bottom or the top ply" in refused
    checked = plan("Fibres y-direction, y-direction, x-direction; run it.", step("layup", "y-direction, y-direction, x-direction",
                                                                                 value="y-direction, y-direction, x-direction"),
                   step("run", "run it"))
    assert not checked.ok and "the first is the bottom or the top ply" in checked.reasons[0]


def test_fibre_axes_on_a_sentence_whose_x_runs_along_the_length_are_turned_with_it():
    sentence = "Here x runs along the length. Plies from the bottom: x-direction, y-direction, y-direction."
    assert fibre_layup("x-direction, y-direction, y-direction", "plies from the bottom:", sentence)[0] == "[0/90/90]"


def test_words_that_are_not_a_ply_list_are_left_to_the_layup_reader():
    assert fibre_layup("x = 0, y = 0", "", "") is None
    assert fibre_layup("a 2 mm plate along x", "", "") is None
    assert fibre_layup("[0/90]s", "", "") is None


# ------------------------------------------------------------------------------------------------- a cosine pressure from the middle

def test_a_pressure_in_cosines_from_the_middle_is_the_double_half_sine_and_from_a_corner_is_not():
    pressure = step("pressure", "press the face with 2 kPa", region="Face", value="2", unit="kPa", distribution="sine")
    middle = ("With the origin at the panel's midpoint, press the face with 2 kPa as p0 cos(pi x / a) cos(pi y / b) "
              "and run it.")
    assert plan(middle, pressure, step("run", "run it")).ok
    corner = "Press the face with 2 kPa as p0 cos(pi x / a) cos(pi y / b) and run it."
    assert not plan(corner, pressure, step("run", "run it")).ok


# ------------------------------------------------------------------------------------------------- places measured from the middle

def test_a_place_measured_from_the_middle_is_written_from_the_corner_with_the_sentences_kept():
    sentence = ("Coordinates are counted from the panel's center. Run it and give the shear on the side at x = -150 mm, y = 0.")
    checked = plan(sentence, step("run", "Run it"),
                   step("answer", "give the shear on the side at x = -150 mm, y = 0",
                        question="What is the shear on the side at x = -150 mm, y = 0?"))
    assert checked.ok, checked.reasons
    assert checked.steps[-1]["question"] == ("What is the shear on the side at x = 0 mm (x = -150 mm from the centre), "
                                             "y = 90 mm (y = 0 from the centre)?")


def test_a_place_on_a_sentence_measured_from_the_corner_is_kept_as_written():
    sentence = "Run it and give the shear on the side at x = 0, y = 90 mm."
    checked = plan(sentence, step("run", "Run it"),
                   step("answer", "give the shear on the side at x = 0, y = 90 mm", question="What is the shear at x = 0, y = 90 mm?"))
    assert checked.ok, checked.reasons
    assert checked.steps[-1]["question"] == "What is the shear at x = 0, y = 90 mm?"


# ------------------------------------------------------------------------------------------------- words that ask for a step, dropped

def test_a_plan_that_drops_the_supports_the_run_and_the_answer_without_a_word_is_refused_and_names_them():
    sentence = ("With x and y measured from the sheet's centre, push its face down with q0 cos(pi x / a) cos(pi y / b), q0 = 3 kPa, pin all four "
                "sides, solve it and report how far the middle moves.")
    pressure = step("pressure", "push its face down with q0 cos(pi x / a) cos(pi y / b), q0 = 3 kPa", region="Face", value="3",
                    unit="kPa", distribution="sine")
    checked = plan(sentence, pressure)
    assert not checked.ok
    assert checked.reasons == ["the plan leaves out words that ask for a step (“pin all four sides”, “solve it”, “report how far the "
                               "middle moves”): plan each of them, or list it in the words not read with the reason"]
    listed = planner.check_plan({"steps": [pressure], "question": None,
                                 "unread": [{"quote": "pin all four sides", "reason": "not_offered"},
                                            {"quote": "solve it and report how far the middle moves", "reason": "not_offered"}]},
                                sentence, PANEL)
    assert not any("leaves out words that ask" in r for r in listed.reasons)


def test_a_place_measured_from_the_middle_uses_the_size_the_same_plan_sets():
    """ADR-0181 amendment 9: the middle is the new plate's, not the one on the page before the plan."""
    sentence = ("Make the panel 320 mm wide and 0.5 m long, coordinates counted from its center. Run it and give the deflection at x = 0, y = 70 mm.")
    checked = plan(sentence, step("size", "320 mm wide", key="width", value="320", unit="mm"),
                   step("size", "0.5 m long", key="length", value="0.5", unit="m"), step("run", "Run it"),
                   step("answer", "give the deflection at x = 0, y = 70 mm", question="What is the deflection at x = 0, y = 70 mm?"))
    assert checked.ok, checked.reasons
    assert checked.steps[-1]["question"] == ("What is the deflection at x = 160 mm (x = 0 from the centre), "
                                             "y = 320 mm (y = 70 mm from the centre)?")
