"""Published typical values, where a sentence asks for them (ADR-0240): the model names a record of the library and never writes or sees a value of it,
code fills in what the sentence leaves out and says whose it is, and a sentence that does not ask, or a product the library does not hold, is asked
back as before. The problems are made up."""

from __future__ import annotations

import json

import pytest

from anisotropy_api import bolted_planner, joint_planner as jp, planner_kinds as kinds, typical_values
from anisotropy_engine.repair import change_repair, from_library, RepairChange

from test_joint_planner import plan as joint_plan, said, step
from test_planner_kinds import entry, plan as repair_plan, repair, repair_step


@pytest.mark.parametrize("sentence", [
    "Use typical published values for the adhesive.", "Take textbook values for whatever I left out.", "Assume handbook properties for the film.",
    "Go with typical moduli for the tape.", "For anything missing, use values from the library.", "Pick a typical film adhesive.",
])
def test_a_sentence_that_asks_for_published_values_is_read_as_asking(sentence):
    assert typical_values.asked(sentence)


@pytest.mark.parametrize("sentence", [
    "The skin is a typical carbon laminate 2 mm thick.", "Don't use typical values, ask me.", "The adhesive is 0.2 mm thick with G = 700 MPa.",
    "A typical repair of a fairing, 3 steps.", "What is the peak shear stress?",
])
def test_the_word_typical_alone_asks_for_no_values(sentence):
    assert not typical_values.asked(sentence)


def test_the_shelf_names_the_records_and_holds_no_value_of_theirs():
    shelf = typical_values.shown()
    assert {"id": "ea-9394", "name": "EA 9394", "form": "Paste adhesive"} in shelf["adhesives"] and all(set(row) == {"id", "name", "family", "fibres"} for row in shelf["plies"])


LAP = "Two titanium sheets 2 mm thick, modulus 112 GPa, are lapped over 30 mm with a film adhesive and carry 120 N/mm."
ASKS = " Use typical published values for the adhesive."
PEAK = " What is the largest shear stress?"


def lap(ask: str, *more: dict, library: str | None = "ea-9695"):
    values = [said("adherends.load_in.modulus", "112", "GPa"), said("adherends.load_out.modulus", "112", "GPa"), said("steps.1.length", "30", "mm"),
              said("steps.1.load_in_thickness", "2", "mm"), said("steps.1.load_out_thickness", "2", "mm"), said("applied.load", "120", "N/mm"), *more]
    values += [said("adhesives.1.library", library)] if library else []
    raw = joint_plan(step("describe", "Two titanium sheets 2 mm thick, modulus 112 GPa", stated=values, whole=True),
                     step("answer", "What is the largest shear stress?", question="What is the largest shear stress?", asks="peak", form="number"))
    return jp.check_joint_plan(raw, ask, {})


def test_a_joints_adhesive_is_filled_from_the_record_and_said_as_typical_with_its_source():
    out = lap(LAP + ASKS + PEAK)
    assert out.reasons == [] and out.ok
    line, stated = out.steps[0]["line"], {item["path"]: (item["value"], item["unit"]) for item in out.steps[0]["change"]["stated"]}
    assert stated["adhesives.1.shear_modulus"] == (0.1416, "Msi") and stated["adhesives.1.shear_strength"] == (6.4816, "ksi") and stated["adhesives.1.thickness"] == (0.011, "in")
    assert stated["adhesives.1.name"] == ("EA 9695 (typical values)", None) and "units" not in stated, "the joint stays in the units its sentence is in"
    assert "Typical published values, not design values: EA 9695, picked from the library because no adhesive is named" in line
    assert "DOT/FAA/AR-02/97" in line and "p. 14" in line and "Room temperature, dry" in line and not line.endswith("..")


def test_what_the_sentence_states_of_the_adhesive_stays_its_own():
    ask = LAP.replace("a film adhesive", "a film adhesive 0.15 mm thick") + ASKS + PEAK
    out = lap(ask, said("adhesives.1.thickness", "0.15", "mm"))
    stated = {item["path"]: (item["value"], item["unit"]) for item in out.steps[0]["change"]["stated"]}
    assert stated["adhesives.1.thickness"] == (0.15, "mm") and stated["adhesives.1.shear_modulus"] == (0.1416, "Msi") and "bond line" not in out.steps[0]["line"]


def test_no_value_is_filled_where_the_sentence_does_not_ask_or_names_another_product_or_kind():
    assert "does not ask for typical or published values" in lap(LAP + PEAK).reasons[0]
    named = lap(LAP.replace("a film adhesive", "Redux 312 film adhesive") + ASKS + PEAK)
    assert "names Redux 312" in named.reasons[0] and "EA 9695 is another adhesive" in named.reasons[0] and "0.1416" not in named.reasons[0]
    assert "is a film adhesive: take a paste" in lap(LAP.replace("film", "paste") + ASKS + PEAK).reasons[0]
    assert "library holds no published values for glue-1" in lap(LAP + ASKS + PEAK, library="glue-1").reasons[0]


def test_the_question_for_what_is_missing_says_which_product_the_library_does_not_hold():
    ask = LAP.replace("a film adhesive", "Redux 312 film adhesive") + ASKS + PEAK
    assert lap(ask, library=None).asking.startswith("The library holds no published values for Redux 312, so none is filled in. What are the adhesive's shear modulus")
    assert lap(LAP + PEAK, library=None).asking.startswith("What are the adhesive's shear modulus")
    metal = "Two sheets are lapped with a film adhesive." + ASKS
    assert typical_values.none_held("What is each adherend's modulus?", ["each adherend's modulus"], metal).startswith("The library's typical values are for composite plies and adhesives")


def test_an_adherends_ply_is_filled_beside_its_layup():
    ask = ("A [0/90/90/0] laminate of T300/5208 is lapped onto a titanium sheet 2 mm thick, 112 GPa, over 30 mm. The adhesive is 0.2 mm thick, G = 800 MPa, 35 MPa in shear. "
           "The load is 90 N/mm. Use published ply values. Which ply fails first?")
    values = [said("adherends.load_in.layup", "[0/90/90/0]"), said("adherends.load_in.library", "t300-5208"), said("adherends.load_out.modulus", "112", "GPa"), said("steps.1.length", "30", "mm"),
              said("steps.1.load_out_thickness", "2", "mm"), said("adhesives.1.thickness", "0.2", "mm"), said("adhesives.1.shear_modulus", "800", "MPa"),
              said("adhesives.1.shear_strength", "35", "MPa"), said("applied.load", "90", "N/mm")]
    out = jp.check_joint_plan(joint_plan(step("describe", "A [0/90/90/0] laminate of T300/5208", stated=values, whole=True),
                                         step("answer", "Which ply fails first?", question="Which ply fails first?", asks="breaks", form="number")), ask, {})
    assert out.reasons == [], out.reasons
    stated = {item["path"]: item["value"] for item in out.steps[0]["change"]["stated"]}
    assert stated["adherends.load_in.E1"] == 19 and stated["adherends.load_in.nu12"] == 0.38 and stated["adherends.load_in.F6"] == 10 and stated["adherends.load_in.ply_thickness"] == 0.00535
    assert "its five strengths" in out.steps[0]["line"] and "picked from the library" not in out.steps[0]["line"], "the sentence names the ply"


def test_the_models_view_offers_the_library_only_where_the_sentence_asks():
    asks, plain = jp.joint_view(LAP + ASKS, {}), jp.joint_view(LAP, {})
    assert "typical" in asks and any(path["path"] == "adhesives.<n>.library" for path in asks["paths"])
    assert "typical" not in plain and not any("library" in path["path"] for path in plain["paths"])
    asked, alone = kinds.repair_view("Use typical values for the adhesive", repair()), kinds.repair_view("Make the steps 12 mm", repair())
    assert "typical" in asked and "typical" not in alone and "adhesive.library" not in json.dumps(alone)


FILM = "Change the adhesive to EA 9695 film with its published values, 0.15 mm thick"


def bonded(ask: str, *more: dict):
    return kinds.check_repair_plan(repair_plan(repair_step("describe", ask[:30], stated=[entry("adhesive.library", "EA 9695"), *more])), ask, repair())


def test_a_repairs_adhesive_is_the_librarys_and_its_answer_can_say_so():
    out = bonded(FILM, entry("adhesive.thickness", "0.15", "mm"))
    assert out.ok, out.reasons
    line = out.steps[0]["line"]
    assert "Typical published values, not design values: EA 9695: shear modulus 0.1416 Msi, apparent shear strength 6.4816 ksi (" in line and "bond line" not in line and ".." not in line
    made = change_repair(repair(), RepairChange.model_validate(out.steps[0]["change"]))
    assert [item["name"] for item in from_library(made)][0] == "EA 9695"


def test_a_tested_bond_line_too_thick_for_the_repairs_steps_is_asked_for():
    ask = FILM.replace(", 0.15 mm thick", "")
    out = bonded(ask)
    assert not out.ok and out.asking == "EA 9695 was tested with a bond line of 0.011 in, thicker than one step's plies here. What is the adhesive's thickness in this repair?"


def test_a_bolted_joint_asked_for_typical_strengths_says_the_library_holds_none():
    ask = "Three 5 mm bolts in a row join two plates 3 mm thick in single shear. Use typical values for what is missing. What load does it fail at?"
    assert typical_values.none_held("What are the strengths?", ["the strengths, to find the load it fails at (each plate's in tension and in bearing, the bolts' in shear), or the load it carries"], ask) \
        == "The library's typical values are for composite plies and adhesives; it holds none for a metal or a fastener. What are the strengths?"
    assert bolted_planner.typical_values is typical_values
