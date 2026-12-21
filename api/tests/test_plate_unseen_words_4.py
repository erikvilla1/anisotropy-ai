"""More words a plate is stated in that the readers now take (made-up statements): numbers with thousands separators (ADR-0143
amendment 2), a plate stated in in-ksi (ADR-0101 amendment 13), a hold said to cover the span between the two faces or every z
(ADR-0101 amendment 14), 0 degrees named by a side whose size the axis letter is given first (ADR-0088 amendment 18) and the trust
question asked as how far values may be relied on (ADR-0099 amendment 10)."""
from __future__ import annotations

from anisotropy_api import part_planner, planner, setup_tools
from anisotropy_api.proposals import angle_reference
from test_plate_axes_and_fibres import PANEL, plan
from test_planner import step


def test_a_number_with_thousands_separators_is_one_number_and_a_list_is_not():
    assert setup_tools._decimal("52,000") == 52000
    assert setup_tools._decimal("1,250.5") == 1250.5
    assert setup_tools._decimal("-3,100") == -3100
    assert setup_tools._decimal("0.3, 0.6") is None
    assert setup_tools._decimal("12,50") is None  # not groups of three: not one number


def test_a_modulus_written_with_a_thousands_comma_is_set_as_written():
    sentence = "The tape has E1 = 61,500 and E2 = 9,800 (N/mm^2). Solve it."
    checked = plan(sentence, step("material", "E1 = 61,500", key="own_E1", value="61,500"),
                   step("material", "E2 = 9,800", key="own_E2", value="9,800"), step("run", "Solve it"), content=PANEL)
    assert checked.ok, checked.reasons


def test_a_hold_said_to_cover_the_span_between_the_faces_or_every_z_holds_the_tilt_too():
    for words in ("for each point between the top face and the bottom face", "between its lower surface and its upper surface",
                  "for every value of z", "at each z"):
        assert planner.THROUGH_THICKNESS.search(words), words
    assert not planner.THROUGH_THICKNESS.search("at each z = 0.5 mm")
    sentence = ("Each edge sits on a knife edge that stops it moving out of plane and sliding along itself, which applies between "
                "its lower surface and its upper surface. Solve it.")
    quote = "stops it moving out of plane and sliding along itself"
    checked = plan(sentence, step("hold", quote, region="Edge-Left", dofs=[2, 3]), step("run", "Solve it"), content=PANEL)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["dofs"] == [2, 3, 4]


def test_zero_degrees_named_by_a_side_whose_axis_letter_comes_first():
    sentence = ("A sheet 900 mm by 500 mm; I take y for the 900 mm side and x for the 500 mm side. Plies [0/90]s with the 0 degree "
                "axis running along the 900 mm side.")
    assert angle_reference(sentence) == "y"
    assert angle_reference("x for the 700 mm span, y for the 300 mm span; 0 deg direction pointing along the 650 mm edge") is None


def test_how_far_values_may_be_relied_on_is_the_trust_question_on_the_part_page_too():
    assert part_planner.TRUST_ASKED.search("and say whether these deflections are to be relied upon")
    assert not part_planner.TRUST_ASKED.search("the bracket relies on two bolts")


def test_a_plate_offer_in_each_of_the_four_unit_systems_is_taken_and_a_mixed_one_is_not():
    import pytest
    from anisotropy_api.schemas import PlateOffer
    from test_plate_proposals import REGIONS
    for force, stress in (("N", "MPa"), ("N", "Pa"), ("lbf", "psi"), ("lbf", "ksi")):
        PlateOffer(regions=REGIONS, here=[], force_unit=force, stress_unit=stress, held=[], loaded=[])
    with pytest.raises(ValueError, match="one system"):
        PlateOffer(regions=REGIONS, here=[], force_unit="N", stress_unit="ksi", held=[], loaded=[])


def test_a_support_named_then_spelled_out_for_every_edge_in_the_next_sentence_holds_the_tilt_too():
    sentence = ("Supports: knife edges all round. On every side the plate cannot move out of plane or slide along that side, "
                "for every value of z. Solve it.")
    checked = plan(sentence, step("hold", "knife edges all round", region="Edge-Bottom", dofs=[1, 3]), step("run", "Solve it"),
                   content=PANEL)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["dofs"] == [1, 3, 5]
    # the next sentence names one other edge, not every edge: it says nothing of this one
    other = "Supports: knife edges all round. The left side is also kept from turning, for every value of z. Solve it."
    kept = plan(other, step("hold", "knife edges all round", region="Edge-Bottom", dofs=[1, 3]), step("run", "Solve it"), content=PANEL)
    assert kept.ok, kept.reasons
    assert kept.steps[0]["change"]["dofs"] == [1, 3]
