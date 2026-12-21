"""More words a plate is stated in that the readers now take (made-up statements): a verb said of something is no ask for a step
(ADR-0144 amendment 27); a size's axis in brackets after it (ADR-0163 amendment 7, ADR-0088 amendment 19); plies numbered in groups,
each group's fibres along an axis or a side (ADR-0088 amendment 19); 0 degree plies said to run lengthwise (ADR-0088 amendment 19);
a hold over a panel's depth (ADR-0101 amendment 16); whether the theory is good enough or the values could be far off (ADR-0099
amendment 11); displacements held at zero by their symbols on the part page (ADR-0171 amendment 28)."""
from __future__ import annotations

from anisotropy_api import draft, part_planner, planner
from anisotropy_api.proposals import angle_reference, fibre_layup
from test_plate_axes_and_fibres import PANEL


def test_a_verb_said_of_something_is_no_ask_and_one_that_opens_its_clause_is():
    said = "The stiffeners run along both long edges. Solve it."
    assert planner.asked_unplanned(said, ["Solve it"], []) is None
    asked = "Pin the edges, then run it and please report the sag."
    assert planner.asked_unplanned(asked, [], []) == ("the plan leaves out words that ask for a step (“Pin the edges”, “run it”, “report the "
                                                     "sag”): plan each of them, or list it in the words not read with the reason")
    assert planner.asked_unplanned("We need a full report of it.", [], []) is None
    assert "solve" in planner.asked_unplanned("(b) solve for the sag.", [], [])


def test_a_size_with_its_axis_in_brackets_after_it_is_that_axis_size():
    sentence = "A sheet: its longer side is 500 mm (the x axis) and its shorter side 300 mm (the y axis)."
    assert draft.size_axis_reason("plate", {"action": "set", "size": "length"}, "its longer side is 500 mm", sentence) is not None
    assert draft.size_axis_reason("plate", {"action": "set", "size": "width"}, "its longer side is 500 mm", sentence) is None


def test_plies_numbered_in_groups_are_read_by_their_fibre_axis_or_side():
    message = ("A sheet 500 mm (the x axis) by 300 mm (the y axis). Plies 1 and 4 lie along the shorter side and plies 2 and 3 "
               "along the longer side; ply 1 is at the bottom.")
    words = "Plies 1 and 4 lie along the shorter side and plies 2 and 3 along the longer side"
    read = fibre_layup(words, "", message)
    assert read is not None and not isinstance(read, str) and read[0] == "[0/90/90/0]"
    by_size = "Plies 1 and 3 run along the 500 mm side; ply 2 runs along y"
    read = fibre_layup(by_size, "", message.replace(words, by_size))
    assert read is not None and not isinstance(read, str) and read[0] == "[90/0/90]"
    uneven = "Plies 1 and 2 run along x, ply 3 along y"
    told = fibre_layup(uneven, "", "A sheet 500 mm along x and 300 mm along y. " + uneven + ".")
    assert told == "the plies are numbered without the face ply 1 lies at: say whether ply 1 is the bottom or the top ply"
    top = fibre_layup(uneven, "", "A sheet 500 mm along x and 300 mm along y. " + uneven + "; ply 3 is the lowest.")
    assert top is not None and not isinstance(top, str) and top[0] == "[0/90/90]"


def test_zero_degree_plies_said_to_run_lengthwise_count_from_the_pages_length():
    assert angle_reference("Take x along the length. Plies [0/45]s, the 0 deg fibres lying lengthwise.") == "y"
    assert angle_reference("A sheet with its 0 deg fibres lying widthwise.") == "x"


def test_a_hold_over_a_panels_depth_holds_the_tilt_too():
    assert planner.THROUGH_THICKNESS.search("kept from sliding, over the whole panel's depth")


def test_whether_the_theory_is_good_enough_or_values_could_be_far_off_is_the_trust_question():
    assert part_planner.TRUST_ASKED.search("is plate theory good enough here?")
    assert part_planner.TRUST_ASKED.search("say if the stresses might be way off")
    assert not part_planner.TRUST_ASKED.search("the clip may be well out of reach")


def test_displacements_held_at_zero_by_their_symbols_name_the_freedoms_on_the_part_page():
    assert part_planner.HELD_NAMED.search("on both short edges u and w are held at zero")
    assert part_planner.HELD_NAMED.search("along y = 0, v = w = 0")
    assert not part_planner.HELD_NAMED.search("a 2 mm wall")
