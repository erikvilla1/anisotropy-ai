"""More ways an engineer states a thin plate, each made up here: plies listed with a thickness each, a bare list of ply angles, moduli under
one unit, the size of one ply said with the laminate's total, an axis letter in brackets, and a hold at every level."""

from __future__ import annotations

from decimal import Decimal

import pytest

from anisotropy_api import draft, planner
from anisotropy_api.proposals import angle_reference, fibre_layup, listed_angles, listed_thicknesses, thickness_is_total
from test_planner import PLATE, step

BLANK = {**PLATE, "form": {**PLATE["form"], **{k: "" for k in PLATE["form"] if k.startswith(("ply_", "own_")) or k in ("library", "symmetric")}}}
UP = "Stacked from the bottom: "


def plan(sentence: str, *steps):
    return planner.check_plan({"steps": list(steps), "question": None, "unread": []}, sentence, BLANK)


@pytest.mark.parametrize("said, layup, thick", [
    ("0.3 mm, fibres along x; 0.5 mm, fibres along y; 0.2 mm, fibres along x", "[90/0/90]", ["0.3", "0.5", "0.2"]),
    ("0.3 mm lengthwise\n0.5 mm widthwise", "[0/90]", ["0.3", "0.5"]),
    ("1) 0.3 mm spanning the width\n2) 0.4 mm spanning the length", "[90/0]", ["0.3", "0.4"]),
    ("ply 1: .3 mm parallel to y; ply 2: .4 mm parallel to x", "[0/90]", ["0.3", "0.4"]),
    # the list's own axis for a size settles the other size too
    ("0.3 mm widthwise (along y); 0.4 mm along the length", "[0/90]", ["0.3", "0.4"]),
])
def test_plies_listed_with_a_thickness_each_make_the_layup_and_its_thicknesses(said, layup, thick):
    """ADR-0088 amendment 23."""
    assert fibre_layup(said, UP, UP + said)[0] == layup
    assert listed_thicknesses(said, UP) == [Decimal(t) for t in thick]
    assert listed_thicknesses(said, "Stacked from the top: ") == [Decimal(t) for t in thick[::-1]]


def test_a_list_that_is_not_plies_or_does_not_say_its_first_face_is_not_guessed():
    assert fibre_layup("0.3 mm of glue along x; 0.5 mm gap along y", UP, "") is None
    assert "two axes" in fibre_layup("0.3 mm widthwise (along y); 0.4 mm widthwise (along x)", UP, "")
    assert "without the face" in fibre_layup("0.3 mm along x; 0.5 mm along y", "", "")
    assert listed_thicknesses("0.3 mm along x; 0.5 mm along y", "") is None


def test_the_ply_thicknesses_of_a_plan_go_in_the_lists_order():
    """ADR-0144 amendment 32: the layup is turned bottom first by the server, so thicknesses left in the list's order would be another plate."""
    said = "0.3 mm along x; 0.5 mm along y"
    sentence = f"From the top: {said}."
    layup = step("layup", said, value=said)
    wrong = plan(sentence, layup, step("stack", said, key="ply_thickness", value="0.3, 0.5", unit="mm"))
    assert wrong.reasons == ["step 2: the list of plies gives, bottom ply first, 0.5, 0.3 mm: give the ply thicknesses in that order"]
    right = plan(sentence, layup, step("stack", said, key="ply_thickness", value="0.5, 0.3", unit="mm"))
    assert right.ok, right.reasons
    assert right.steps[0]["change"]["value"] == "[0/90]"


@pytest.mark.parametrize("words, before, read", [
    ("30, -30, 0 and 90 degrees", UP, "[30/-30/0/90]"),
    ("30, -30, 0 and 90 degrees", "Ply angles from the top: ", "[90/0/-30/30]"),
    ("ply angles 0, 45, 0", "", "[0/45/0]"),
])
def test_a_bare_list_of_ply_angles_is_a_layup(words, before, read):
    assert listed_angles(words, before, before + words) == (read, None)


def test_a_bare_list_is_read_only_as_plies_and_asked_about_where_it_is_unsure():
    assert listed_angles("load steps of 10, 20, 30", "", "") is None
    assert listed_angles("ply angles 0, 90, 120", UP, "") is None
    assert "without the face" in listed_angles("ply angles 0, 90, 90", "", "")[1]
    assert "words say 4" in listed_angles("ply angles 0, 90, 0", "", "four plies, ply angles 0, 90, 0")[1]


def test_angles_the_model_wrote_beside_a_list_are_read_from_the_list():
    """ADR-0144 amendment 32: the server reads the quote; the model's own angles are never taken."""
    said = "from the bottom the plies lie at 0, 45, 90 degrees"
    for value in ("[90/45/0]", "[0/45/90]"):
        checked = plan(f"Stack: {said}.", step("layup", said, value=value))
        assert checked.ok, checked.reasons
        assert checked.steps[0]["change"]["value"] == "[0/45/90]"
    refused = plan("Make it stiff.", step("layup", "Make it stiff", value="[0/90/0]"))
    assert "is not written so in the sentence" in refused.reasons[0]


@pytest.mark.parametrize("said, axis", [
    ("0 deg means fibres running along y", "y"), ("at 0° the fibres lie along x", "x"), ("where 0 denotes fibres parallel to the x axis", "x"),
    ("held at x = 0 and the fibres are waxed", None),
])
def test_what_zero_degrees_stands_for_is_the_reference(said, axis):
    assert angle_reference(said) == axis


def test_moduli_under_one_unit_take_it_and_a_ratio_beside_them_does_not():
    """ADR-0144 amendment 32."""
    sentence = "Constants in GPa: E1 = 41, E2 = 9, nu12 = 0.28. The plate is 9 mm thick."
    checked = plan(sentence, step("material", "E1 = 41", key="own_E1", value="41", unit="GPa"), step("material", "E2 = 9", key="own_E2", value="9", unit="GPa"),
                   step("material", "nu12 = 0.28", key="own_nu12", value="0.28"))
    assert checked.ok, checked.reasons
    lost = plan(sentence, step("material", "E1 = 41", key="own_E1", value="41"))
    assert lost.reasons == ["step 1: the sentence writes 41 GPa, and the step gives it with no unit"]
    other = plan(sentence, step("material", "E1 = 41", key="own_E1", value="41", unit="mm"))
    assert not other.ok
    assert planner.units_beside("E1 = 41 and E2 = 9, all in GPa", Decimal(41)) == ["GPa"]
    assert planner.units_beside("Moduli (Msi): E1 6, G12 0.7", Decimal("0.7")) == ["Msi"]
    # a unit named in another sentence, or two of them, says nothing
    assert planner.units_beside("Constants in GPa are typical. E1 = 41.", Decimal(41)) == [None]
    assert planner.units_beside("Moduli in GPa, strengths in MPa: E1 = 41", Decimal(41)) == [None]


def test_the_size_of_one_ply_is_no_total_though_a_total_follows():
    """ADR-0088 amendment 23."""
    for said in ("eight layers, 0.15 mm apiece (1.2 mm in total)", "eight plies of 0.15 mm each, 1.2 mm altogether"):
        assert thickness_is_total("0.15 mm", None, said) is False, said
    assert thickness_is_total("2 mm", None, "the laminate is 2 mm thick in total") is True


@pytest.mark.parametrize("quote, value, right", [
    ("420 mm long (x)", "420", "width"), ("420 mm long (x) by 210 mm wide (y)", "420", "width"), ("420 mm long (x) by 210 mm wide (y)", "210", "length"),
])
def test_an_axis_letter_in_brackets_says_which_size_it_is(quote, value, right):
    """ADR-0163 amendment 9."""
    other = {"width": "length", "length": "width"}[right]
    assert draft.size_axis_reason("plate", {"action": "set", "size": right, "value": value}, quote, quote) is None
    assert f"this part's {right}" in draft.size_axis_reason("plate", {"action": "set", "size": other, "value": value}, quote, quote)


def test_a_hold_at_every_level_or_whatever_the_height_holds_the_tilt():
    """ADR-0101 amendment 19."""
    for said in ("at each level of the panel", "for any height within the stack", "regardless of height", "no matter the depth"):
        assert planner.THROUGH_THICKNESS.search(said), said
    for said in ("at every point of the edge", "at each level of load", "whatever the load"):
        assert not planner.THROUGH_THICKNESS.search(said), said
