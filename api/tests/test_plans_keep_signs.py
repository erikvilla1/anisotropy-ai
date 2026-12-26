"""A plan keeps the sign, the unit and every ask the sentence writes, on every page that plans (ADR-0144 amendment 31). The sentences are
made up. The attacks are the audit's: a minus dropped, a suction pressed on, a unit taken from another number, a step left out."""

from __future__ import annotations

from decimal import Decimal

import pytest

import test_joint_planner as joints
import test_part_planner as parts
import test_planner_kinds as kinds_tests
from anisotropy_api import planner, planner_kinds as kinds
from anisotropy_api.proposals import lost_sign
from test_planner import PLATE, plan, step


def of(raw: dict, sentence: str, content: dict = PLATE):
    return planner.check_plan(raw, sentence, content)


# ------------------------------------------------------------------------------------------------------------------------------ signs

@pytest.mark.parametrize("text, lost", [
    ("Put -5 kPa on it", "-5"), ("Put −5 kPa on it", "-5"), ("Put minus 5 kPa on it", "-5"), ("a negative 5 kPa", "-5"),
    ("Put 5 kPa on it", None), ("plies at ±5", None), ("plies at +/-5", None), ("plus or minus 5", None), ("from 2-5 mm", None),
    ("[5/-5]s", None), ("Put 7 kPa on it", None),
])
def test_a_minus_is_lost_only_where_every_place_that_writes_the_number_has_one(text, lost):
    assert lost_sign(Decimal(5), text) == lost and lost_sign(Decimal(-5), text) is None


def test_a_steps_own_words_say_its_sign_where_the_sentence_writes_the_number_both_ways():
    assert lost_sign(Decimal(30), "ply 2 to -30", "Set ply 1 to 30 and ply 2 to -30") == "-30"
    assert lost_sign(Decimal(30), "ply 1 to 30", "Set ply 1 to 30 and ply 2 to -30") is None


def test_a_plate_pressure_keeps_its_minus_and_a_suction_lifts():
    for said, value, ok in [("Put −4 kPa on the face", "4", False), ("Put −4 kPa on the face", "-4", True), ("Put 4 kPa of suction on the face", "4", False),
                            ("Put 4 kPa of suction on the face", "-4", True), ("Put 4 kPa on the face", "4", True),
                            ("Put 4 kPa of suction on its underside", "4", True)]:
        out = of(plan(step("pressure", said, region="Face", value=value, unit="kPa")), said)
        assert out.ok is ok, (said, value, out.reasons)
    out = of(plan(step("pressure", "Put −4 kPa on the face", region="Face", value="4", unit="kPa")), "Put −4 kPa on the face")
    assert out.reasons == ["step 1: the sentence writes -4, and the step gives 4: copy the value with its sign"]


def test_a_ply_angle_keeps_its_minus():
    said = "Set ply 2 to −30 degrees"
    assert not of(plan(step("stack", said, key="ply_2", value="30")), said).ok
    assert of(plan(step("stack", said, key="ply_2", value="-30")), said).steps[0]["change"]["value"] == "-30"


def test_one_plys_angle_counted_from_x_is_turned_as_a_whole_layups_is():
    said = "The ply angles are counted from x. Set ply 2 to 30 degrees"
    out = of(plan(step("stack", "Set ply 2 to 30 degrees", key="ply_2", value="30")), said)
    assert out.ok and out.steps[0]["change"]["value"] == "-60", out.reasons
    assert "30 counted from x is -60 counted from y" in out.steps[0]["line"]


def test_the_axis_a_step_counted_from_is_not_listed_as_unread():
    said = "The ply angles are counted from x. Set ply 2 to 30 degrees"
    unread = [{"quote": "The ply angles are counted from x", "reason": "not_offered"}]
    turned = of(plan(step("stack", "Set ply 2 to 30 degrees", key="ply_2", value="30"), unread=unread), said)
    assert turned.ok and turned.unread == [], (turned.reasons, turned.unread)
    # said and used by no step, or listed with words that ask for more, it stays
    held = "The ply angles are counted from x. Clamp the left edge"
    assert of(plan(step("hold", "Clamp the left edge", region="Edge-Left", dofs=[1, 2, 3, 4, 5]), unread=unread), held).unread == unread
    more = "The ply angles are counted from x and warm the plate to 80 C. Set ply 2 to 30 degrees"
    both = [{"quote": "The ply angles are counted from x and warm the plate to 80 C", "reason": "not_offered"}]
    assert of(plan(step("stack", "Set ply 2 to 30 degrees", key="ply_2", value="30"), unread=both), more).unread == both


def test_a_size_whose_sign_is_the_setups_needs_none():
    """A strength in compression is typed as a size, and a compression test's load too; a force whose sense the step gives has its sign from it."""
    said = "Set the compressive strength F1c to -1200 MPa"
    row = {"key": "own_F1c", "value": "1200", "unit": "MPa"}
    assert planner._value_reasons({"action": "row", **row}, said) == []
    assert planner._value_reasons({"action": "row", **row, "key": "own_F1t"}, said)
    assert planner._value_reasons({"action": "force", "value": "3", "unit": "kN", "sense": "compression"}, "a load of -3 kN on the top edge") == []
    assert planner._value_reasons({"action": "row", "key": "value", "value": "3", "unit": "kN"}, "compress the coupon with -3 kN") == []


# ------------------------------------------------------------------------------------------------------------------------------ units

@pytest.mark.parametrize("value, unit, ok", [("0.02", "in", True), ("0.02", "mm", False), ("12", "mm", True), ("12", "in", False), ("12", None, False)])
def test_a_repairs_value_takes_the_unit_beside_it_and_not_another_numbers(value, unit, ok):
    reason = kinds._no_unit(Decimal(value), unit, "make the bondline 0.02 in and each step 12 mm")
    assert (reason is None) is ok, reason


def test_a_unit_is_the_same_however_it_is_written_and_a_ranges_end_has_it():
    for unit, said in [("in", "make each step 2 inches"), ("lb/in", "set the load to 2 lbf per inch"), ("N/mm", "set the load to 2 N per mm of width"),
                       ("mm", "sweep the step from 2 to 9 mm"), ("mm", "steps in mm: 2"), ("MPa", "a strength of 2 N/mm²")]:
        assert kinds._no_unit(Decimal(2), unit, said) is None, (unit, said)


def test_a_joint_and_a_repair_refuse_a_unit_of_another_number():
    said = "make the bondline 0.02 in and each step 12 mm"
    swapped = joints.plan(joints.step("describe", said, whole=False, stated=[joints.said("adhesives.1.thickness", "0.02", "mm"),
                                                                              joints.said("steps.all.length", "12", "in")]))
    assert joints.checked(swapped, said).reasons == ["step 1: the sentence writes 0.02 in, and the step gives it in mm",
                                                     "step 1: the sentence writes 12 mm, and the step gives it in in"]
    right = joints.plan(joints.step("describe", said, whole=False, stated=[joints.said("adhesives.1.thickness", "0.02", "in"),
                                                                           joints.said("steps.all.length", "12", "mm")]))
    assert joints.checked(right, said).ok
    ask = "set the bondline to 0.2 mm and the load to 90 N/mm, then solve it"
    raw = kinds_tests.plan(kinds_tests.repair_step("set", "the load to 90 N/mm", quantity="load", value="90", unit="mm"), kinds_tests.repair_step("solve", "solve it"))
    assert "step 1: the sentence writes 90 N/mm, and the step gives it in mm" in kinds.check_repair_plan(raw, ask, kinds_tests.repair()).reasons


# ------------------------------------------------------------------------------------------------------------------------- every ask

HELD = [("hold", "clamp the bottom edge", {"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]})]


@pytest.mark.parametrize("ask", ["Tell me the deflection at the centre.", "Pull the top edge with 2 kN.", "Determine the peak stress.",
                                 "Tell me, for each ply, the largest stress.", "Set the width to 40 mm.", "I need the largest deflection.",
                                 "Check whether it holds.", "Show me the reactions."])
def test_a_plan_that_drops_an_ask_is_refused_and_names_it(ask):
    sentence = f"Press the face with 3 kPa, clamp the bottom edge and run it. {ask}"
    steps = [step("pressure", "Press the face with 3 kPa", region="Face", value="3", unit="kPa"), *(step(t, q, **g) for t, q, g in HELD), step("run", "run it")]
    out = of(plan(*steps), sentence)
    assert not out.ok and ask.rstrip(".") in out.reasons[-1], out.reasons
    listed = of(plan(*steps, unread=[{"quote": ask.rstrip("."), "reason": "not_offered"}]), sentence)
    assert not any("leaves out words" in r for r in listed.reasons), listed.reasons


@pytest.mark.parametrize("said", ["Put no force on the right edge.", "The load of 3 kPa is steady.", "This is a pull test.", "The set is made of two parts."])
def test_words_that_ask_for_no_step_are_no_ask(said):
    assert planner.asked_unplanned(said, [], []) is None


def test_an_ask_left_out_is_named_beside_what_the_tools_refuse():
    sentence = "Clamp the bottom edge with 3 kN, run it and tell me the deflection."
    out = of(plan(step("force", "Clamp the bottom edge with 3 kN", region="Face", value="3", unit="kN", sense="tension"), step("run", "run it")), sentence)
    assert out.reasons[0].startswith("step 1: ") and "tell me the deflection" in out.reasons[-1]


def test_a_stages_change_may_take_the_place_of_what_was_set_before_it_and_never_of_the_run_or_a_question():
    sentence = "set the width to 40 mm. run it and tell me the deflection. make it 50 mm instead."
    assert "set the width to 40 mm" in (planner.asked_unplanned(sentence, ["make it 50 mm instead", "run it", "tell me the deflection"], []) or "")
    with planner.changed_by("make it 50 mm instead"):
        assert planner.asked_unplanned(sentence, ["make it 50 mm instead", "run it", "tell me the deflection"], []) is None
        said = planner.asked_unplanned(sentence, ["make it 50 mm instead"], [])
        assert "“run it”, “tell me the deflection”" in said and "40 mm" not in said


def test_a_wing_a_repair_and_a_joint_plan_every_ask_too():
    wing = kinds.check_wing_plan(kinds_tests.plan(kinds_tests.wing_step("analyze", "run the analysis")),
                                 "run the analysis and tell me the tip deflection", kinds_tests.wing_example())
    repair = kinds.check_repair_plan(kinds_tests.plan(kinds_tests.repair_step("solve", "solve it")), "solve it and tell me the peel stress", kinds_tests.repair())
    joint = joints.checked(joints.plan(joints.step("describe", "make the bondline 0.3 mm", whole=False,
                                                   stated=[joints.said("adhesives.1.thickness", "0.3", "mm")])),
                           "make the bondline 0.3 mm and tell me the elastic limit")
    for out in (wing, repair, joint):
        assert len(out.reasons) == 1 and "leaves out words that ask for a step (“tell me the" in out.reasons[0], out.reasons


# ------------------------------------------------------------------------------------------------------------------------------ a part

def pulled(sentence: str, quote: str, **force):
    return parts.checked(parts.plan(parts.step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                                    parts.step("force", quote, edges=["end-x-high"], unit="kN", **force)), sentence)


def test_a_parts_force_turns_its_direction_or_keeps_its_minus():
    quote = "put a load of -2 kN along x on the end at x = 200"
    sentence = f"clamp the end at x = 0 and {quote}"
    lost = "copy the value with its sign"
    assert any(lost in r for r in pulled(sentence, quote, value="2", direction="+x").reasons)
    for value, direction in [("-2", "+x"), ("2", "-x")]:
        assert not any(lost in r for r in pulled(sentence, quote, value=value, direction=direction).reasons)


@pytest.mark.parametrize("words", ["make the ply my own", "use my own ply", "with our own material"])
def test_words_that_only_say_the_ply_is_the_engineers_own_are_not_said_to_be_unread_beside_its_constants(words):
    """ADR-0144 amendment 34: the plan sets the ply's own constants, so the card does not say beside them that this cannot be set."""
    said = f"{words}: E1 = 135000 MPa, then run it"
    constant = step("material", "E1 = 135000 MPa", key="own_E1", value="135000", unit="MPa")
    out = planner.check_plan(plan(constant, step("run", "run it"), unread=[{"quote": words, "reason": "not_offered"}]), said, PLATE)
    assert out.ok and out.unread == [], (out.reasons, out.unread)


@pytest.mark.parametrize("words", ["make the ply my own colour", "do not use my own ply", "use my own 3 plies"])
def test_words_that_ask_more_than_the_engineers_own_ply_stay_on_the_card(words):
    said = f"{words}: E1 = 135000 MPa, then run it"
    constant = step("material", "E1 = 135000 MPa", key="own_E1", value="135000", unit="MPa")
    out = planner.check_plan(plan(constant, step("run", "run it"), unread=[{"quote": words, "reason": "not_offered"}]), said, PLATE)
    assert [part["quote"] for part in out.unread] == [words]
    alone = planner.check_plan(plan(step("run", "run it"), unread=[{"quote": "use my own ply", "reason": "not_offered"}]), "use my own ply and run it", PLATE)
    assert [part["quote"] for part in alone.unread] == ["use my own ply"], "no constant was set, so the words were not done"


def test_a_place_turned_to_the_corner_is_no_longer_said_to_be_measured_from_the_centre():
    """ADR-0144 amendment 34: the line gave the place from the corner and then said it was measured from the plate's centre."""
    said = "Make the plate 300 mm wide and 400 mm long, coordinates measured from its centre. Run it and give the deflection at x = 0, y = 100 mm."
    content = {**PLATE, "form": {**PLATE["form"], "width": "300", "length": "400"}}
    for tail in (", measured from the plate's centre", " measured from its centre", ""):
        asked = planner.from_corner(f"What is the deflection at x = 0 mm, y = 100 mm{tail}?", said, content)
        assert asked == "What is the deflection at x = 150 mm (x = 0 mm from the centre), y = 300 mm (y = 100 mm from the centre)?"


@pytest.mark.parametrize("text", ["[+-45/0/+-45]s", "[±45/0]s", "+/-45 plies", "a +-45 cover"])
def test_a_ply_of_either_sign_loses_none(text):
    assert lost_sign(Decimal(45), text) is None and lost_sign(Decimal(45), "[-45/0]s") == "-45"
