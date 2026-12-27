"""What the message calls each value, and every value said in the answer (ADR-0248, VR-193)."""

import pytest

from anisotropy_api.bolted_words import _numbers_said
from anisotropy_api.direct import Answer, Direct
from anisotropy_api.direct_names import DIAMETER, LENGTH, MODULUS, SHEAR, SHEAR_MODULUS, SPACING, STRESS, THICKNESS, WIDTH, counted_only, named


@pytest.mark.parametrize(("text", "kinds"), [
    ("The overlap is 40 mm long.", {LENGTH}), ("a film 0.15 mm thick", {THICKNESS}), ("The thickness of the film is 0.15 mm.", {THICKNESS}), ("an overlap of 40 mm", {LENGTH}),
    ("a 40 mm overlap", {LENGTH}), ("a 6 mm bolt", {DIAMETER}), ("a 6 mm bolt spacing", {SPACING}), ("E = 205 GPa", {MODULUS}), ("G_a = 1.2 GPa", {SHEAR_MODULUS}), ("w = 32 mm", {WIDTH}),
    ("Its shear strength is 55 MPa.", {SHEAR}), ("It is stressed to 120 MPa.", {STRESS}), ("The spacing across the load is 36 mm.", {SPACING}), ("It is 40 mm.", set()),
])
def test_the_words_at_a_number_name_its_kind(text, kinds):
    assert named(text, next(place for place in _numbers_said(text) if place.quantity)) == kinds


def test_a_list_of_values_names_none():
    text = "Shear and bearing strengths of 260 and 440 MPa."
    assert all(named(text, place) == set() for place in _numbers_said(text))


BOLTS = ("Two plates are joined in single shear by 4 bolts in one row. The bolts are 7 mm in diameter and have a shear strength of 290 MPa. {load} The upper plate is 5 mm thick and has a bearing "
         "strength of 600 MPa. The lower plate is 6 mm thick and has a bearing strength of 500 MPa. What is the margin of safety in shear of the bolts?")


def solved(load, **changed):
    given = {"members.inner.thickness": ("5", "mm"), "members.inner.bearing_strength": ("600", "MPa"), "members.outer.thickness": ("6", "mm"), "members.outer.bearing_strength": ("500", "MPa"),
             "bolt.diameter": ("7", "mm"), "bolt.shear_strength": ("290", "MPa"), "applied.force": ("10", "kN"), "rows.count": ("1", None), "rows.1.bolts": ("4", None), "shear": ("single", None)}
    given |= {key.replace("__", "."): value for key, value in changed.items()}
    direct = Direct(BOLTS.format(load=load))
    return direct, direct.solve("bolted_joint", [{"path": path, "value": value, "unit": unit} for path, (value, unit) in given.items() if value])


def answer(direct):
    return direct.reply([{"quote": "What is the margin of safety in shear of the bolts", "rows": ["s1.bolt_shear_margin"]}])


def test_the_answer_says_how_the_load_was_taken_and_every_value_under_its_name():
    direct, _ = solved("The joint carries 10 kN.")
    text = answer(direct).text
    assert "10 kN taken as the load on the whole joint, all 4 bolts together." in text
    shown = text.split("Values used\n")[1].split("\n")
    assert "The plate the load comes in through: thickness 5 mm, bearing strength 600 MPa" in shown
    assert "The bolts: diameter 7 mm, shear strength 290 MPa" in shown


@pytest.mark.parametrize("changed", [
    {"bolt__diameter": ("6", "mm")}, {"members__inner__thickness": ("7", "mm")}, {"bolt__shear_strength": ("600", "MPa")},
    {"members__inner__thickness": ("6", "mm"), "members__outer__thickness": ("5", "mm")},
])
def test_a_value_under_anothers_name_is_refused(changed):
    assert "rows" not in solved("The joint carries 10 kN.", **changed)[1]


def test_two_values_for_one_thing_are_asked_about_and_not_chosen_from():
    direct, found = solved("The joint carries 10 kN. The joint carries 12 kN.")
    assert "rows" in found
    assert "whether the load is 10 kN or 12 kN" in answer(direct)["refused"][0]
    asked = direct.reply([{"quote": "What is the margin of safety in shear of the bolts", "needs": "s1"}])
    assert isinstance(asked, Answer) and "whether the load is 10 kN or 12 kN" in asked.text and "Values used" not in asked.text


def test_a_strength_passed_over_has_to_be_stated():
    direct, found = solved("The joint carries 10 kN.", members__inner__bearing_strength=("", None))
    assert "rows" in found and "600 MPa" in answer(direct)["refused"][0]


@pytest.mark.parametrize("load", ["The joint carries 10 kN. That is per bolt.", "Consider one bolt. The force is 10 kN.", "The joint carries 10 kN. Each bolt takes that.", "Load 10 kN ea.", "P_bolt = 10 kN.",
                                  "The load is 10 kN. (per bolt)", "4 x 10 kN.", "All values are per bolt. The shear is 10 kN."])
def test_a_load_the_next_words_put_on_one_bolt_is_not_the_joints(load):
    assert "rows" not in solved(load)[1]


@pytest.mark.parametrize("load", ["The joint carries 10 kN. Each bolt is torqued to 20 N m.", "The joint carries 10 kN. Each bolt is made of steel.", "10 kN is carried by the joint."])
def test_a_sentence_beside_that_says_nothing_of_the_load_does_not_stop_it(load):
    assert "rows" in solved(load)[1]


def test_a_number_that_only_counts_plates_is_no_factor():
    assert counted_only(2, "It passes between two side plates in double shear.") and not counted_only(2, "It passes between two side plates with a factor of safety of 2.")


def test_a_load_the_bolts_share_is_the_whole_of_them_all():
    direct = Direct("A bracket carries 5400 lb. 9 pins share it equally. What is the load on each pin?")
    assert direct.step("share", {"total": "5400 lb", "count": "9"})["rows"][0]["value"] == pytest.approx(600)
