"""Words a plate is stated in that the readers now take (made-up statements): 0 degrees named by a side's size (ADR-0088 amendment
17), a hold through the thickness said by the faces it runs between (ADR-0101 amendment 12), a trust question asked as how near the
answer comes to the true one (ADR-0099 amendment 9) and a layup listed one ply to a line with each ply's thickness."""
from __future__ import annotations

from anisotropy_api import part_planner, planner
from anisotropy_api.proposals import angle_reference, fibre_layup
from test_plate_axes_and_fibres import PANEL, plan
from test_planner import step


def test_zero_degrees_named_by_a_sides_size_is_the_axis_that_size_lies_along():
    sentence = ("A sheet 30 in along x and 20 in along y, laid up 0/90/90/0 where 0 is parallel to the 30 in side. Solve it.")
    assert angle_reference(sentence) == "x"
    assert angle_reference("Let x run along its 600 mm edge and y along its 400 mm edge; 0 runs along the 400 mm edge.") == "y"
    assert angle_reference("A 600 by 400 mm sheet, 0 along the 500 mm side.") is None  # a size no axis is given
    checked = plan(sentence, step("layup", "laid up 0/90/90/0", value="0/90/90/0"), step("run", "Solve it"), content=PANEL)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"] == {"action": "layup", "value": "[90/0/0/90]"}


def test_a_hold_said_to_run_between_the_two_skins_holds_the_tilt_too():
    sentence = ("Each edge rests on a roller that keeps it from moving out of plane and from sliding along itself, from its bottom "
                "skin to its top skin. Solve it.")
    quote = "keeps it from moving out of plane and from sliding along itself"
    checked = plan(sentence, step("hold", quote, region="Edge-Bottom", dofs=[1, 3]), step("run", "Solve it"), content=PANEL)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["dofs"] == [1, 3, 5]
    every = "kept from sliding at every height through the thickness"
    assert planner.THROUGH_THICKNESS.search(every)


def test_how_close_to_the_true_answer_or_good_enough_to_use_is_the_trust_question():
    assert part_planner.TRUST_ASKED.search("and say how near the numbers sit to the exact solid answer")
    assert part_planner.TRUST_ASKED.search("are the numbers this shell gives good enough to design with?")
    assert not part_planner.TRUST_ASKED.search("is the panel strong enough for 5 kPa?")


def test_a_layup_one_ply_to_a_line_with_its_thickness_is_read_by_its_fibre_axes_on_the_plate_page():
    words = "layer 1 - fibres along y - 0.4 mm\nlayer 2 - fibres along x - 0.2 mm\nlayer 3 - fibres along y - 0.4 mm"
    read = fibre_layup(words, "listed from the bottom:", f"A panel, listed from the bottom:\n{words}\nSolve it.")
    assert read is not None and not isinstance(read, str) and read[0] == "[0/90/0]"
