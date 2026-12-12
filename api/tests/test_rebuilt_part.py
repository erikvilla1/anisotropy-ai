"""A part rebuilt from its own file as named sizes (ADR-0226): what each size is, said from its name alone."""

import json
from pathlib import Path

import pytest

from anisotropy_api import rebuilt_part
from anisotropy_api.rebuilt_part import is_rebuilt_name, rebuilt_design, size_role, size_unit


@pytest.mark.parametrize("name, beside, words", [
    ("width_mm", [], "the part's width, across it (x)"),
    ("length_mm", [], "the part's length, along it (y)"),
    ("diameter_mm", [], "the part's diameter"),
    ("step_x1_mm", [], "where the outline steps, across the part (x): the 1st step from the corner"),
    ("step_y12_mm", [], "where the outline steps, along the part (y): the 12th step from the corner"),
    ("hole_diameter_mm", [], "the diameter of the hole"),
    ("hole_diameter_mm", ["hole_count"], "the diameter of each hole"),
    ("slot_length_mm", [], "the length of the slot, tip to tip"),
    ("slot_width_mm", ["slot_count"], "the width of each slot"),
    ("cutout_width_mm", [], "the width of the cutout, across the part (x)"),
    ("cutout_b_height_mm", ["cutout_b_count"], "the height of each cutout B, along the part (y)"),
    ("hole_x_mm", [], "where the hole's centre is, across the part (x)"),
    ("hole_x_mm", ["hole_count"], "where the first hole's centre is, across the part (x)"),
    ("hole_b_2_y_mm", [], "where hole B2's centre is, along the part (y)"),
    ("hole_b_2_y_mm", ["hole_b_count"], "where hole B2's centre is, along the part (y)"),  # another row's count says nothing of this one
    ("hole_b_2_y_mm", ["hole_b_2_count"], "where the first hole B2's centre is, along the part (y)"),
    ("hole_count", [], "how many holes in a row"),
    ("slot_a_pitch_mm", [], "the spacing of the slots A, centre to centre"),
    ("hole_pitch_y_mm", [], "the spacing of the holes, centre to centre, along the part (y)"),
    ("hole_row_pitch_mm", [], "the spacing between the rows of holes"),
    ("hole_row_pitch_x_mm", [], "the spacing between the rows of holes, across the part (x)"),
    # rounded corners (ADR-0226 amendment 2): an outside corner's radius, an inside one's, a letter each where one kind has several
    ("corner_radius_mm", [], "the radius of the part's rounded corners"),
    ("inside_corner_radius_mm", [], "the radius of the part's rounded inside corners"),
    ("corner_b_radius_mm", ["corner_a_radius_mm"],
     "the radius of the part's rounded corners B, the 2nd radius met going round the outline from its corner nearest x = 0, y = 0"),
    ("cutout_corner_radius_mm", [], "the radius of the rounded corners of the cutout"),
    ("cutout_b_corner_radius_mm", ["cutout_b_count"], "the radius of the rounded corners of each cutout B"),
    # a NACA airfoil outline (ADR-0226 amendment 3): its chord, and x and y said along and across it, places from the nose
    ("chord_mm", [], "the chord of the part's airfoil outline, from its nose to its trailing edge (x)"),
    ("hole_a_x_mm", ["chord_mm", "hole_a_count"], "where the first hole A's centre is, along the chord from the nose (x)"),
    ("hole_y_mm", ["chord_mm"], "where the hole's centre is, from the chord line toward the upper surface (y)"),
    ("hole_pitch_x_mm", ["chord_mm"], "the spacing of the holes, centre to centre, along the chord (x)"),
    ("cutout_height_mm", ["chord_mm"], "the height of the cutout, across the chord (y)"),
    # flanges on a base wall's sides (ADR-0226 amendment 4): one, several of one height and angle, a letter a family
    ("flange_height_mm", [], "the height of the flange, from the side it stands on"),
    ("flanges_height_mm", [], "the height of each of the flanges, from the side each stands on"),
    ("flange_b_angle_degrees", ["flange_a_angle_degrees"], "the angle flange B is bent from the wall it stands on (90 stands square)"),
    ("flanges_a_angle_degrees", [], "the angle each of the flanges A is bent from the wall it stands on (90 stands square)"),
    ("width_mm", ["flanges_height_mm"], "the base wall's width, across it (x)"),
    # bent flanges (ADR-0226 amendment 5): one radius for every bend, or a letter a radius in the order the flanges are built
    ("bend_radius_mm", ["flanges_height_mm"],
     "the radius of the bends, at the middle of the wall's thickness (half the thickness more than inside each bend)"),
    ("bend_b_radius_mm", ["bend_a_radius_mm"], "the radius of bends B, at the middle of the wall's thickness (half the thickness more "
                                               "than inside each bend): the 2nd radius met building the flanges out from the base wall"),
    # holes in a flange (ADR-0226 amendment 6): placed along it from the end of its edge and up it from that edge
    ("hole_2_along_mm", ["hole_2_count", "flange_height_mm"],
     "where the first hole 2's centre is along its flange, from the end of the edge the flange stands on"),
    ("hole_a_up_mm", ["flange_height_mm"], "where hole A's centre is up its flange, from the edge the flange stands on"),
    ("hole_2_pitch_along_mm", ["hole_2_count"], "the spacing of the holes 2, centre to centre, along their flange's edge"),
    ("cutout_row_pitch_up_mm", ["cutout_count"], "the spacing between the rows of cutouts, up their flange"),
    ("cutout_width_mm", ["flange_height_mm"], "the width of the cutout: across the base wall (x), or along the edge in a flange"),
    # a flange along part of a side, a tab (ADR-0226 amendment 7): its length and where its middle is
    ("flange_length_mm", ["flange_height_mm"], "the length of the flange along the side it stands on (a tab, along part of it)"),
    ("flanges_b_length_mm", ["flanges_b_height_mm"], "the length of each of the flanges B along the side each stands on (a tab, along "
                                                     "part of it)"),
    ("flange_along_mm", ["flange_height_mm"], "where the middle of the flange is along the side it stands on, from the end of that side"),
    ("flanges_a_along_2_mm", ["flanges_a_height_mm"], "where the middle of a flange A is along the side it stands on, from the end of "
                                                      "that side (the 2nd such place)"),
    ("length_mm", ["flange_length_mm"], "the base wall's length, along it (y)"),
    # one section swept along the part, its walls standing on each other (ADR-0226 amendment 15): the part's sizes name its height
    ("width_mm", ["height_mm", "length_mm"], "the width of the part's section, across it (x)"),
    ("length_mm", ["height_mm"], "the part's length, along it (y), end to end"),
    # where a wall starts or ends short of the part's ends (amendment 21): along y, from its end where y is least
    ("step_y2_mm", ["height_mm"], "where a wall of the section starts or ends along the part (y), short of its ends (a stiffener running "
                                  "out): the 2nd such place from its end where y is least (a place as far in from its other end moves "
                                  "with it)"),
    ("step_x2_mm", ["height_mm"], "where a wall of the section stands or turns, across it (x): the 2nd such place from its side where x "
                                  "is least (a place as far in from its other side moves with it)"),
    ("step_z1_mm", ["height_mm"], "where a wall of the section stands or turns, up it (z): the 1st such place from its bottom (a place "
                                  "as far down from its top moves with it)"),
    ("step_x1_mm", ["height_mm", "flange_height_mm"], "where the outline steps, across the part (x): the 1st step from the corner"),
])
def test_each_size_of_a_rebuilt_part_says_what_it_is_from_its_name_and_the_parts_other_names(name, beside, words):
    # a family is one hole until the part names its count, then each of a row and the first of it
    assert is_rebuilt_name(name) and size_role(name, [name, *beside]) == words


def test_a_name_outside_the_grammar_is_no_rebuilt_size_and_is_said_as_its_own_words():
    assert not is_rebuilt_name("spar_gap_mm") and size_role("spar_gap_mm") == "spar gap"
    assert not is_rebuilt_name("hole_depth_mm") and not is_rebuilt_name(3) and not is_rebuilt_name("corner_radius_a_mm")
    assert not is_rebuilt_name("flange_width_mm") and not is_rebuilt_name("flanges_ab_height_mm")
    assert not is_rebuilt_name("bend_mm") and not is_rebuilt_name("bends_radius_mm")
    assert is_rebuilt_name("slot_b_1_pitch_up_mm") and not is_rebuilt_name("hole_along_x_mm") and not is_rebuilt_name("hole_down_mm")
    assert is_rebuilt_name("flanges_along_3_mm") and not is_rebuilt_name("flange_along_x_mm") and not is_rebuilt_name("flange_width_mm")
    assert (size_unit("hole_count"), size_unit("slot_x_mm"), size_unit("turn_degrees")) == ("count", "mm", "degrees")
    assert rebuilt_design(["width_mm", "spar_gap_mm"]) is None and rebuilt_design([]) is None
    design = rebuilt_design(["width_mm", "hole_diameter_mm", "hole_count"])
    assert design == {"id": rebuilt_part.REBUILT_DESIGN, "name": rebuilt_part.NAME, "words": rebuilt_part.WORDS, "sizes": [
        {"name": "width_mm", "role": "the part's width, across it (x)", "unit": "mm"},
        {"name": "hole_diameter_mm", "role": "the diameter of each hole", "unit": "mm"},  # the part's own names say it is a row
        {"name": "hole_count", "role": "how many holes in a row", "unit": "count"}]}


def test_the_words_are_the_ones_the_page_says():
    # tests/fixtures/rebuilt-size-words.json holds the page's words (lib/rebuilt-part.ts) and these to one list
    fixture = json.loads((Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "rebuilt-size-words.json").read_text(encoding="utf-8"))
    assert (fixture["design"], fixture["name"]) == (rebuilt_part.REBUILT_DESIGN, rebuilt_part.NAME)
    assert all(s["role"] == size_role(s["name"], [s["name"], *s.get("beside", [])]) and s["unit"] == size_unit(s["name"]) for s in fixture["sizes"])
