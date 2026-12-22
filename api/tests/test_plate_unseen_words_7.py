"""More ways an engineer states a thin plate, each made up here: the layup by its outside layers and the one between, a hold for the
whole thickness, asks and supports under labels, a question whether the elements suit the part, and a plate's own element size."""

from __future__ import annotations

from anisotropy_api import draft, planner, setup_tools
from anisotropy_api.part_planner import TRUST_ASKED
from anisotropy_api.proposals import fibre_layup
from test_planner import PLATE, step

EDGES = ("Edge-Left", "Edge-Right", "Edge-Bottom", "Edge-Top")


def test_outer_layers_and_the_one_between_make_a_layup():
    """ADR-0088 amendment 21: where the inner ply lies may follow its noun, and one ply named alone is one."""
    said = "Both outside layers lie along y; the layer between lies along x."
    assert fibre_layup(said, "", "")[0] == "[0/90/0]"
    assert fibre_layup("two layers on the outside along x, four plies in the middle along y", "", "")[0] == "[90/0/0/0/0/90]"
    # a single layer's own constants give no total for the laminate
    assert fibre_layup(said, "", said + " One layer has E1 = 41 GPa.")[0] == "[0/90/0]"
    assert "do not split evenly" in fibre_layup("the outer ply along x and the inner ply along y", "", "")
    assert "words give 5" in fibre_layup(said, "five separate layers:", "")


def test_a_hold_for_the_whole_thickness_said_of_any_side_holds_the_tilt():
    """ADR-0101 amendment 17."""
    change = {"region": "Edge-Left", "dofs": [2, 3]}
    quote = "the door rests simply on its frame"
    for after in ("Any edge is kept from rising and from sliding along itself for the full thickness.",
                  "A side cannot rise or slide along itself, throughout the thickness."):
        assert planner.thickness_tilts(change, f"{quote}. {after}", quote) == {4}, after
    assert planner.thickness_tilts(change, f"{quote}. The laminate is 3 mm in thickness.", quote) == set()


def test_a_label_is_planned_by_a_step_that_takes_the_words_under_it():
    """ADR-0144 amendment 29: "Support:" is a heading, not a request of its own; words under it no step takes are still named."""
    sentence = "Support: every side is clamped. Pressure: 3 kPa on the face.\n\nFind: the peak deflection."
    assert planner.asked_unplanned(sentence, ["every side is clamped", "3 kPa on the face", "the peak deflection"], []) is None
    left = planner.asked_unplanned(sentence, ["every side is clamped", "3 kPa on the face"], [])
    assert left is not None and "Find: the peak deflection" in left and "Support" not in left
    assert "Support" in str(planner.asked_unplanned("Support: every side is clamped.\n\nThe face carries 3 kPa.", ["The face carries 3 kPa"], []))


def test_a_question_whether_the_elements_suit_the_part_is_the_trust_question():
    """ADR-0099 amendment 14."""
    for asked in ("is shell theory appropriate for this door?", "Are plate elements suitable here?", "comment on the validity of shell elements",
                  "can the model be believed?", "how big could the error be?"):
        assert TRUST_ASKED.search(asked), asked
    for other in ("use shell elements of 2 mm", "find a suitable layup", "how big is the plate?"):
        assert not TRUST_ASKED.search(other), other


def test_a_plate_starts_with_its_element_size_left_to_the_software():
    """ADR-0089 amendment 12: a coupon's usual 2 mm on a 600 mm plate is 90,000 elements, over what the solver takes."""
    for units in setup_tools.UNIT_SYSTEMS if hasattr(setup_tools, "UNIT_SYSTEMS") else ("mm-MPa", "m-Pa", "in-psi", "in-ksi"):
        assert draft.blank_content(setup_tools.plate_test(), units)["form"]["element_size"] == ""
        assert draft.blank_content(setup_tools.DOGBONE_TEST, units)["form"]["element_size"] != ""


def test_a_plate_told_in_labels_is_planned_whole():
    sentence = ("Stack: both outside layers along y, the layer between along x, each 0.5 mm. Support: every side is clamped. "
                "Load: 2 kPa on the face. Solve it and say whether shell theory is suitable here.")
    words = "both outside layers along y, the layer between along x"
    steps = [step("layup", words, value=words), step("stack", "each 0.5 mm", key="ply_thickness", value="0.5", unit="mm"),
             *(step("hold", "every side is clamped", region=e, dofs=[1, 2, 3, 4, 5, 6]) for e in EDGES),
             step("pressure", "2 kPa on the face", region="Face", value="2", unit="kPa"), step("run", "Solve it"),
             step("answer", "say whether shell theory is suitable here", question="Is shell theory suitable here?")]
    checked = planner.check_plan({"steps": steps, "question": None, "unread": []}, sentence, PLATE)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["value"] == "[0/90/0]"
