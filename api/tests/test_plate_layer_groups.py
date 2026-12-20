"""A cross-ply layup said by its outer and inner plies is read by the server into the page's angles (ADR-0088 amendment 16), and a
trust question asked in words of confidence is the trust question (ADR-0099 amendment 8). Every statement here is made up."""

from __future__ import annotations

from decimal import Decimal

from anisotropy_api.part_planner import TRUST_ASKED
from anisotropy_api.proposals import fibre_layup
from test_planner import step
from test_plate_axes_and_fibres import plan


def test_outer_and_inner_plies_said_by_the_plates_sizes_are_read_symmetric():
    words = "The pair of skin plies are laid lengthwise and the three core plies across the 40 cm width."
    assert fibre_layup(words, "a 5-ply glass panel.", "") == ("[0/90/90/90/0]", "read as 1 outer on each face and 3 inner: along the "
                                                               "width is 90, along the length is 0, counted from the length")
    # one outer ply on each face, the inner count from the stated total
    said = fibre_layup("one surface ply on each face along the y axis and the middle plies along the x axis", "an 8-ply stack:", "")
    assert said == ("[0/90/90/90/90/90/90/0]", "read as 1 outer on each face and 6 inner: along the width is 90, along the length is 0, "
                                               "counted from the length")


def test_outer_and_inner_plies_on_a_sentence_whose_x_runs_along_the_length_turn_with_it():
    sentence = "A strip whose x axis runs along the length. Both outer plies parallel to x, two inner plies parallel to y."
    assert fibre_layup("Both outer plies parallel to x, two inner plies parallel to y.", "", sentence)[0] == "[0/90/90/0]"


def test_groups_that_cannot_be_read_say_why():
    assert "how many plies" in fibre_layup("the outer plies along x and the inner plies along y", "", "")
    assert "do not split evenly" in fibre_layup("three outer plies along x and two inner plies along y", "", "")
    assert "one axis" in fibre_layup("two outer plies at 45 degrees and two inner plies along y", "", "")
    assert "make 4, and the words give 6" in fibre_layup("two outer plies along x, two inner plies along y", "a 6-ply skin:", "")
    assert fibre_layup("the middle ply is thicker", "", "") is None


def test_a_plate_plan_takes_the_groups_from_its_layup_step():
    sentence = ("A made-up 300 x 180 mm plate, six plies of 0.2 mm: the two outer plies run along the length and the four inner plies "
                "along the width. Hold its edges and solve it.")
    checked = plan(sentence, step("layup", "the two outer plies run along the length and the four inner plies along the width",
                                  value="the two outer plies run along the length and the four inner plies along the width"),
                   step("run", "solve it"))
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"] == {"action": "layup", "value": "[0/90/90/90/90/0]"}
    assert "read as 1 outer on each face and 4 inner" in checked.steps[0]["derived"]


def test_a_question_of_confidence_is_the_trust_question():
    for ask in ("and a line on the confidence each figure merits", "How much confidence can I place in the stresses?"):
        assert TRUST_ASKED.search(ask), ask
    assert not TRUST_ASKED.search("what is the stress in the middle ply")


def test_a_constant_written_equal_to_another_takes_the_value_after_both():
    # "E2 = E3 = ..." gives E2 (ADR-0171 amendment 26); a label alone with no value after the chain gives none
    from anisotropy_api.part_planner import _labelled
    assert _labelled("E2", "E2 = E3 = 9.5 GPa") == (Decimal("9.5"), "GPa", "")
    assert _labelled("nu12", "nu12 = nu13 = 0.28") == (Decimal("0.28"), "", "")
    assert _labelled("G12", "G12 = G13 = 5.1 GPa")[:2] == (Decimal("5.1"), "GPa")
    assert _labelled("E2", "E2 = E3")[0] is None
