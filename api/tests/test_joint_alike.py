"""An adherend said to be of the other one's material, and a material said of both (ADR-0184 amendment 49). Plans written by hand; every value is made up."""

import copy

import pytest
from test_joint_new_material import FAILS, JOINT, answer, planned, said, step

HELD = copy.deepcopy(JOINT) | {"middle": "load_in"}
HELD["adherends"]["load_in"].update(name="aluminium 7075")
HELD["adherends"]["load_out"].update(name="steel", modulus=200000.0, tension_strength=900.0)
BARE = copy.deepcopy(JOINT)


def beside(name, table=HELD, reply=None, question="", path="steps.1.load_out_thickness"):
    asked = f"What does it carry as it is and with a {name}?"
    cases = [{"name": None, "stated": []}, {"name": name, "stated": [said(path, 3, "mm")]}]
    return planned(f"{asked} {reply or ''}".strip(), step("cases", asked, question=asked, asks="failure", cases=cases), asked=(question, reply) if reply else None, table=table)


def own(out):
    assert out.ok, (out.reasons, out.asking)
    return {entry["path"]: entry["value"] for entry in out.steps[-1]["change"]["cases"][1]["stated"]}


@pytest.mark.parametrize("name", ["3 mm strap of the same material as the middle plate", "3 mm strap in the middle plate's material", "3 mm strap cut from the middle plate's stock"])
def test_a_joint_said_to_be_of_the_other_adherends_material_has_its_values(name):
    values = own(beside(name))
    assert values["adherends.load_out.modulus"] == 70000.0 and values["adherends.load_out.tension_strength"] == 300.0


@pytest.mark.parametrize("name", ["3 mm strap like the middle plate", "3 mm strap matching the middle plate", "3 mm strap not of the same material as the middle plate"])
def test_where_the_words_may_say_it_the_engineer_is_asked(name):
    out = beside(name)
    assert not out.ok and "tension strength of 900 MPa" in out.asking and "the other adherend's" in out.asking
    assert "adherends.load_out.modulus" not in own(beside(name, reply="The same.", question=out.asking))
    assert own(beside(name, reply="The same material as the other adherend.", question=out.asking))["adherends.load_out.tension_strength"] == 300.0


@pytest.mark.parametrize("name", ["3 mm strap", "3 mm strap on each side of the middle plate", "strap 3 mm thick, as thick as the middle plate", "3 mm strap with the same thickness as the middle plate"])
def test_a_size_or_a_place_says_nothing_of_the_material(name):
    assert not any(path.startswith("adherends.") for path in own(beside(name)))


def test_a_change_that_likens_one_to_the_other_is_asked_about():
    change = "Make the strap like the middle plate, 3 mm thick."
    out = planned(f"{change} {FAILS}", step("describe", change, stated=[said("steps.1.load_out_thickness", 3, "mm")], whole=False), answer(), table=HELD)
    assert not out.ok and "tension strength of 900 MPa" in out.asking


@pytest.mark.parametrize("table, both, side", [(HELD, "the middle and the outer plates", "load_out"), (BARE, "the left plate and the right plate", "load_out"), (BARE, "the upper and lower plates", "load_in")])
def test_a_material_said_of_both_adherends_is_asked_for_the_one_the_plan_leaves_out(table, both, side):
    change = f"Make {both} brass, 100 GPa, 500 MPa in tension."
    stated = [said(f"adherends.{side}.modulus", 100, "GPa"), said(f"adherends.{side}.name", "brass"), said(f"adherends.{side}.tension_strength", 500, "MPa")]
    out = planned(f"{change} {FAILS}", step("describe", change, stated=stated, whole=False), answer(), table=table)
    assert not out.ok and "brass" in out.asking and "tension strength" in out.asking


def test_a_materials_name_for_the_strap_is_not_the_adhesives():
    change = "Use a brass strap, 100 GPa, 500 MPa in tension, and the film 0.3 mm thick."
    stated = [said("adherends.load_out.modulus", 100, "GPa"), said("adherends.load_out.name", "brass"), said("adherends.load_out.tension_strength", 500, "MPa"), said("adhesives.1.thickness", 0.3, "mm")]
    assert planned(f"{change} {FAILS}", step("describe", change, stated=stated, whole=False), answer(), table=HELD).ok
