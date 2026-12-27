"""What a load of the message is on, before it goes into a solver (ADR-0248): made-up messages. One bolt's, one row's or one strap's load is never taken as the whole joint's."""

import pytest
from anisotropy_api.bolted_words import _numbers_said
from anisotropy_api.direct_loads import one_bolts, whole
from test_direct import BONDED, SHEARED, UNLOADED, Direct, refused, solved, stated

BOLTS = "Two plates 3.4 mm thick and 120 mm wide are joined by 4 bolts of 7 mm in one row in single shear, with holes of 7 mm. The bolts have a shear strength of 290 MPa. "
STRAPS = "A middle plate 4 mm thick is bonded between two straps, each 2 mm thick, with an overlap of 25 mm. "
# One bolt's or one row's in truth, or open: never the whole
ONE_BOLTS = [
    "Each of the four bolts is made of steel and carries 10 kN.",
    "Each bolt is torqued and carries 10 kN.",
    "For each bolt, the load is 10 kN.",
    "On every bolt, 10 kN acts in shear.",
    "The load is 10 kN, on each bolt.",
    "Each bolt, once tightened, carries 10 kN.",
    "The load is 10 kN (per bolt).",
    "Load per bolt: 10 kN.",
    "Every one of the bolts has a load of 10 kN.",
    "The bolts are each loaded with 10 kN.",
    "The bolts individually carry 10 kN.",
    "Each of them carries 10 kN.",
    "One of them carries 10 kN.",
    "They carry 10 kN each.",
    "The bolts see 10 kN.",
    "The bolts carry 10 kN.",
    "The load on the bolts is 10 kN.",
    "The shear on each fastener is 2 times 5 kN, so 10 kN.",
    "The outermost bolt sees 10 kN.",
    "Bolt loads are 10 kN.",
    "The bolt shear is 10 kN.",
    "Each hole is loaded by 10 kN.",
    "Each bolt transfers a force; that force is 10 kN.",
    "Each bolt carries a load. The load is 10 kN.",
    "The joint carries 10 kN, on each bolt.",
    "Each bolt in the joint carries 10 kN.",
    "On each bolt, the joint carries 10 kN.",
    "The total load on each bolt is 10 kN.",
    "A total of 4 bolts carry 10 kN.",
    "Each bolt is torqued. It carries 10 kN.",
    "The joint has 4 bolts and each carries 10 kN.",
    "The bolts in the joint carry 10 kN.",
    "The load on the joint's 4 bolts is 10 kN.",
    "The plates are held together by bolts carrying 10 kN.",
    "The plates are joined by four bolts that carry 10 kN.",
    "The first row carries 10 kN.",
    "On the first row, 10 kN acts.",
    "The first row is torqued and carries 10 kN.",
    "Load per bolt:|10 kN",
    "Each bolt carries approx. 10 kN.",
    "Bolt 1 carries 10 kN.",
    "Half of the joint carries 10 kN.",
    "The bolts are torqued. They carry 10 kN.",
    "For each bolt we take the total load of 10 kN.",
    "In the joint each fastener transmits 10 kN of shear.",
    "A rivet of this joint is loaded by 10 kN.",
    "10 kN goes into each of the four holes.",
    "The joint is made so that a bolt takes 10 kN.",
    "Four bolts clamp the plates and carry 10 kN.",
    "The joint carries 10 kN per fastener.",
    "The joint transfers 10 kN through each bolt.",
    "The joint's bolts each see 10 kN.",
    "The joint has a load of 10 kN at every bolt.",
    "Load = 10 kN/bolt.",
    "10 kN/bolt is applied to the joint.",
    "The joint is loaded so that every bolt carries its 10 kN.",
    "The joint sees 10 kN on one bolt.",
    "The joint sees 10 kN on the first bolt.",
    "The joint carries 10 kN in the first row.",
    "The joint is loaded with 10 kN at the bolts.",
    "The joint is pulled until the bolts each see 10 kN.",
]
# The whole joint's in truth
WHOLES = [
    "The joint carries 10 kN.",
    "It carries 10 kN.",
    "The load is 10 kN.",
    "A pull of 10 kN acts on the joint.",
    "The four bolts carry 10 kN in total.",
    "10 kN is shared by the bolts.",
    "The total load is 10 kN.",
    "The joint is pulled with 10 kN.",
    "The plates are pulled with 10 kN.",
    "The plates carry 10 kN.",
    "Two plates are joined by 4 bolts and carry 10 kN.",
    "The joint has 3 rows, each of 2 bolts, and carries 10 kN.",
    "Each bolt is 7 mm in diameter and the joint carries 10 kN.",
    "How many bolts are needed for 10 kN?",
    "What load does each bolt carry when the joint is pulled with 10 kN?",
    "The joint must carry 10 kN. What does each bolt carry?",
    "The load is 10 kN. How much load does each bolt take?",
    "A tensile load of 10 kN is applied to the plates.",
    "A riveted lap joint with 4 rivets carries 10 kN.",
    "The bolted joint is subjected to a tensile force of 10 kN.",
    "The splice carries a load of 10 kN.",
    "The joint is loaded in tension by 10 kN.",
    "There are 2 bolts in each row and the joint carries 10 kN.",
    "Under a load of 10 kN, does the joint hold?",
    "Applied load: 10 kN.",
    "P = 10 kN.",
    "Is the joint safe under 10 kN?",
    "The joint carries 10 kN and the bolt shear strength is 290 MPa.",
    "The load of 10 kN is shared equally among the four bolts.",
]
# One strap's or one bond's in truth, or open
ONE_STRAPS = [
    "Each strap carries 10 kN.",
    "Each side carries 10 kN.",
    "Half of the joint carries 10 kN.",
    "On each strap, 10 kN acts.",
    "Each strap is pulled and carries 10 kN.",
    "The straps carry 10 kN each.",
    "Each bondline carries 10 kN.",
    "One strap carries 10 kN.",
    "The load per bond line is 10 kN.",
    "The straps carry 10 kN.",
    "The load is 10 kN, on each side.",
    "The load is 10 kN per strap.",
    "The top strap carries 10 kN.",
    "Each strap takes a load. The load is 10 kN.",
    "The outer plates each carry 10 kN.",
    "Each plate carries 10 kN.",
    "The joint carries 10 kN on each side.",
    "The joint carries 10 kN per bond.",
    "Each half of the joint carries 10 kN.",
    "The load in the outer plates is 10 kN.",
    "Each shear plane carries 10 kN.",
    "The adhesive layers each pass 10 kN.",
]
BOTH_STRAPS = [
    "The joint carries 10 kN.",
    "The load is 10 kN.",
    "The middle plate carries 10 kN.",
    "The middle plate is pulled with 10 kN.",
    "The joint is pulled with 10 kN at each end.",
    "A plate has a strap on each side and carries 10 kN.",
    "The total load is 10 kN.",
    "The assembly is loaded with 10 kN.",
    "Each strap is 2 mm thick and the joint carries 10 kN.",
    "What load does each strap carry when the joint is pulled with 10 kN?",
]


def places(text):
    return [place for place in _numbers_said(text) if place.quantity not in ("length", "stress") and place.bare == 10]


@pytest.mark.parametrize("words", ONE_BOLTS)
def test_a_load_that_may_be_one_bolts_is_not_the_whole_joints(words):
    text = BOLTS + words.replace("|", "\n")
    assert places(text) and not any(whole(place, text, True, False) for place in places(text))


@pytest.mark.parametrize("words", WHOLES)
def test_a_load_on_the_joint_is_taken_as_the_whole_and_not_as_one_bolts(words):
    text = BOLTS + words
    assert all(whole(place, text, True, False) and not one_bolts(place, text) for place in places(text))


@pytest.mark.parametrize("words", ONE_STRAPS)
def test_a_load_that_may_be_one_straps_is_not_the_whole_joints(words):
    text = STRAPS + words
    assert places(text) and not any(whole(place, text, False, True) for place in places(text))


@pytest.mark.parametrize("words", BOTH_STRAPS)
def test_a_load_on_a_joint_of_two_bonds_is_taken_as_the_whole(words):
    text = STRAPS + words
    assert all(whole(place, text, False, True) for place in places(text))


def test_a_bare_number_equal_to_the_load_is_no_place_of_it():
    direct = Direct(BOLTS + "Both plates have a bearing strength of 510 MPa. Each bolt carries 4 kN. What is the margin of safety?")
    assert refused(direct.solve("bolted_joint", stated(UNLOADED + "; applied.force 4 kN")))
    direct.solve("bolted_joint", stated(UNLOADED + "; rows.all.bolt_load 4 kN"))
    assert next(row.value for key, row in direct.rows.items() if key.endswith("bolt_shear_margin")) == pytest.approx(SHEARED / 4000 - 1, rel=1e-3)


def test_an_open_load_is_asked_of_the_engineer_under_either_entry():
    message = BOLTS + "Both plates have a bearing strength of 510 MPa. The bolts carry 10 kN. What is the margin of safety?"
    for entry in ("applied.force", "rows.all.bolt_load"):
        direct = Direct(message)
        found = direct.solve("bolted_joint", stated(UNLOADED + f"; {entry} 10 kN"))
        assert "rows" not in found and "on the whole joint or on each bolt" in found["needs"]


def test_one_straps_load_is_not_the_whole_of_a_bonded_double_lap():
    entries = "middle load_in; " + BONDED.replace("load_in_thickness 2 mm", "load_in_thickness 4 mm")
    text = ("A plate 4 mm thick is bonded between two straps 2 mm thick, all 30 mm wide, over 25 mm with a 0.2 mm film whose shear modulus is 900 MPa and strength 40 MPa; aluminium E = 70 GPa. "
            "{load} What is the peak shear stress in the adhesive?")
    assert "whole joint" in refused(Direct(text.format(load="Each strap carries 3 kN.")).solve("bonded_joint", stated(entries.replace("6 kN", "3 kN"))))
    solved(text.format(load="The joint carries 6 kN."), "bonded_joint", entries)


def test_a_load_shared_alike_is_not_set_against_a_bolt_of_rows_that_need_not_share_alike():
    text = ("Two plates 3.4 mm thick and 120 mm wide are joined by 6 bolts of 7 mm in 3 rows of 2 bolts in single shear, with holes of 7 mm. The bolts have a shear strength of 290 MPa. "
            "Both plates have a bearing strength of 510 MPa. The first row carries 0.5 of the load. The joint carries 40 kN. What is the margin of safety?")
    rows = UNLOADED.replace("rows.count 1", "rows.count 3").replace("rows.1.bolts 4", "rows.all.bolts 2") + "; rows.1.share 0.5"
    direct = solved(text, "bolted_joint", rows)
    direct.step("share", {"total": "40 kN", "count": "6"})
    assert "shared alike" in refused(direct.step("margin", {"strength": "s1.bolt_shear_per_bolt", "stress": "s2.share"}))
    assert "own share" in refused(direct.step("count", {"needed": "40 kN", "each": "s1.bolt_shear_per_bolt"}))
    under = solved(text, "bolted_joint", rows + "; applied.force 40 kN")
    assert under.rows["s1.bolt_shear_margin"].value == pytest.approx(SHEARED / 10000 - 1, rel=1e-3)


@pytest.mark.parametrize("words, entry", [("Load = 10 kN/bolt.", "10 kN"), ("Each bolt is torqued and carries 2 times 5 kN.", "=2*5 kN"), ("Each bolt is torqued and carries 2 x 5 kN.", "=2*5 kN")])
def test_one_bolts_load_in_another_form_is_refused_too(words, entry):
    assert refused(Direct(BOLTS + "Both plates have a bearing strength of 510 MPa. " + words + " What is the margin of safety?").solve("bolted_joint", stated(UNLOADED + f"; applied.force {entry}")))
