"""The kinds of fault the first sealed test of the repair reader found (ADR-0254 amendment 3), each held by messages of our own: the bank's sixteenth to
twenty-fifth, with the reading a model should give of them written by hand. What is held is what the code after the model makes of a right reading."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

import pytest
from repair_readings import ask, layup, member, reading, said, value

from anisotropy_api import repair_card, repair_reader
from anisotropy_api.planner import Planned

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
import repair_reading_bank as bank  # noqa: E402

BANK = {q["id"].partition("#")[2]: q for q in bank.questions()}
PLIES = [value("both", "E1", "142", "GPa", "E1 142 GPa"), value("both", "E2", "9.2", "GPa", "E2 9.2 GPa"), value("both", "G12", "4.8", "GPa", "G12 4.8 GPa"),
         value("both", "nu12", "0.31", "", "nu12 0.31"), value("both", "ply_thickness", "0.2", "mm", "0.2 mm each")]
OF_SKIN = [each | {"of": "laminate"} for each in PLIES]
GLUE = [value("glue", "thickness", "0.13", "mm", "0.13 mm thick"), value("glue", "shear_modulus", "650", "MPa", "shear modulus 650 MPa"), value("glue", "shear_strength", "35", "MPa", "shear strength 35 MPa")]
PULL = said("tension", "tension")


def slopes(*sizes: str) -> list[dict[str, Any]]:
    return [value("taper", "slope", size, "", f"{size}:1") for size in sizes]


RAW: dict[str, dict[str, Any]] = {
    "16": reading(
        about="bonded_joint", part="wing skin", cut=said("slope", "scarf joint"), held=said("bonded", "bonded"), sense=said("tension", "pull"), layups=[layup("laminate", "[45/-45/0/90]s")],
        values=[*OF_SKIN, *GLUE, value("taper", "slope", "30", "", "1 in 30"), value("load", "load_force_per_width", "260", "N/mm")],
        asks=[ask("margin", "What reserve is left"), ask("bond_shear", "at which end of the scarf is the glue worked hardest")]),
    "17": reading(
        place=said("cut_in", "flush"), cut=said("slope", "scarf"), through=said("through", "burned through"), sense=PULL, layups=[layup("laminate", "[45/-45/0/90]s")],
        members=[member("patch", quote="the same plies", same="all")], values=[*OF_SKIN, *GLUE],
        asks=[ask("load_carried", "How much tension does each one take before something gives", *slopes("15", "25", "35")), ask("first_failure", "what gives", *slopes("15", "25", "35"))]),
    "18": reading(
        place=said("cut_in", "flush"), cut=said("steps", "steps"), through=said("through", "all eight plies cut away"), sense=PULL, steps_from=said("outside", "from the surface"),
        layups=[layup("laminate", "[0/45/-45/90]s", count="8", count_quote="eight plies")], members=[member("patch", quote="New plies as removed", same="all")],
        values=[*OF_SKIN, *GLUE, value("taper", "plies_per_step", "2", "", "two plies a step"), value("taper", "step_length", "14", "mm"), value("taper", "step_length", "14", "mm"),
                value("taper", "step_length", "10", "mm"), value("taper", "step_length", "18", "mm", "18 mm long"), value("load", "load_force_per_width", "170", "N/mm")],
        asks=[ask("bond_shear", "Peak glue shear and where along the bond"), ask("holds", "does the glue stay elastic")]),
    "19": reading(
        place=said("on_top", "bonded centrally over"), held=said("bonded", "bonded"), sense=PULL, members=[member("patch", "titanium", given="words")],
        values=[value("patch", "thickness", "1", "mm", "1 mm thick"), value("patch", "outer_diameter", "110", "mm"), value("damage", "diameter", "50", "mm"), value("laminate", "thickness", "2.5", "mm"),
                value("patch", "E", "112", "GPa"), value("laminate", "E", "62", "GPa"), value("glue", "thickness", "5", "thou"), value("glue", "shear_modulus", "95", "kpsi"),
                value("glue", "shear_strength", "5.2", "kpsi"), value("load", "width", "150", "mm"), value("load", "load_force", "20", "kN")],
        asks=[ask("size", "How far does the plate reach past the hole"), ask("holds", "will the glue stay below yield"), ask("elastic_limit_load", "at what total force does it start to yield")]),
    "20": reading(
        place=said("on_top", "External patch"), cut=said("steps", "one ply stops every 6 mm"), sense=PULL, members=[member("patch", quote="same prepreg as the panel", same="material")],
        layups=[layup("laminate", "[0/45/-45/90]s"), layup("patch", "[45/0/0/-45]")],
        values=[*OF_SKIN, *GLUE, value("taper", "step_length", "6", "mm"), value("taper", "plies_per_step", "1", "", "one ply"), value("patch", "first_overlap", "22", "mm")],
        asks=[ask("elastic_limit_load", "at what running load does the bond begin to yield"), ask("stiffness_match", "is the patch stiff enough for what it covers")]),
    "21": reading(
        place=said("cut_in", "Flush"), cut=said("slope", "scarf"), through=said("through", "right through"), sense=PULL, layups=[layup("laminate", "[45/0/-45/90]2s", "[45/0/-45/90]_2s", count="16", count_quote="16 plies")],
        members=[member("patch", quote="puts back what was removed", same="all")],
        values=[*OF_SKIN, *GLUE, *slopes("20"), value("laminate", "thickness", "3.6", "mm"), value("load", "load_force_per_width", "300", "N/mm")], asks=[ask("margin", "Margin")]),
    "22": reading(
        place=said("cut_in", "flush"), cut=said("slope", "scarf"), through=said("through", "through the whole"), sense=PULL, layups=[layup("laminate", "[45/-45/0/90]s")],
        members=[member("patch", quote="same plies back in", same="all")],
        values=[*OF_SKIN, *GLUE, value("taper", "taper_length", "50", "mm"), value("damage", "diameter", "30", "mm"), value("load", "load_force_per_width", "220", "N/mm")],
        asks=[ask("size", "What slope is that"), ask("size", "how wide is the cut at the surface"), ask("needed_size", "how short could the scarf be and still carry the load", find="scarf")]),
    "23": reading(
        place=said("on_top", "glued onto the face"), cut=said("steps", "9 mm steps"), sense=PULL, members=[member("patch", quote="the skin's own tape", same="material")],
        layups=[layup("laminate", "[0/45/-45/90]s"), layup("patch", "[0/45/-45/0]")],
        values=[*OF_SKIN, *GLUE, value("damage", "diameter", "28", "mm"), value("taper", "plies_per_step", "1", "", "1 ply per step"), value("taper", "step_length", "9", "mm"),
                value("patch", "whole_overlap", "48", "mm"), value("load", "load_strain", "1800", "microstrain")],
        asks=[ask("bond_shear", "Highest shear in the bond, where it sits"), ask("elastic_limit_load", "the strain at which the bond yields")]),
    "24": reading(
        place=said("cut_in", "Inlaid"), cut=said("steps", "4 steps"), through=said("through", "taking out all"), sense=said("tension", "Tension"), members=[member("patch", quote="from the same roll", same="material")],
        layups=[layup("laminate", "[0/+45/-45/90]s")],
        values=[value("taper", "steps", "4", "", "4 steps"), value("taper", "step_length", "1/2", "in"), value("taper", "plies_per_step", "2", "", "2 plies to the step"), value("damage", "diameter", "1", "in", "1 in hole"),
                value("laminate", "E1", "20.6", "Msi"), value("laminate", "E2", "1.33", "Msi"), value("laminate", "G12", "0.7", "Msi"), value("laminate", "nu12", "0.31", "", "nu12 0.31"),
                value("laminate", "ply_thickness", "8", "mils"), value("glue", "thickness", "6", "mils"), value("glue", "shear_modulus", "95,000", "psi"), value("glue", "shear_strength", "5000", "psi"),
                value("load", "load_force_per_width", "1,000", "pounds per inch of width"), value("load", "safety", "1.5", "", "1.5 factor of safety")], asks=[ask("holds", "Good or not")]),
    "25": reading(
        place=said("cut_in", "flush"), cut=said("slope", "scarf"), core=said("sandwich", "Foam-cored"), sense=PULL, layups=[layup("laminate", "[45/-45/0/90]s")], members=[member("patch", quote="original plies restored", same="all")],
        values=[*OF_SKIN, *GLUE, *slopes("25"), value("load", "cure", "120", "°C")], asks=[ask("load_carried", "What tension can the face take there"), ask("first_failure", "what fails first")]),
}


def read(n: str, choices: dict[str, str] | None = None) -> dict[str, Any]:
    made, reasons = repair_reader.judge(RAW[n], BANK[n]["ask"], choices)
    assert reasons == [], reasons
    return made


def words(n: str, choices: dict[str, str] | None = None) -> list[str]:
    return [one["words"] for one in repair_reader.worked(read(n, choices))["answers"]]


@pytest.mark.parametrize("n", RAW)
def test_a_right_reading_of_each_message_has_no_fault(n):
    of_both = RAW[n] | {"values": [each | {"of": "both"} if each in OF_SKIN else each for each in RAW[n]["values"]]}  # the model gives a prepreg that the patch shares so
    assert [one["words"] for one in repair_reader.worked(repair_reader.judge(of_both, BANK[n]["ask"])[0])["answers"]] == words(n)
    checked = repair_reader.check(of_both, BANK[n]["ask"])
    assert checked.reasons == []
    assert bank.faults(BANK[n]["live"]["repair"], bank.as_got(Planned("proposed", steps=checked.steps, writer="claude"))) == []


def test_a_scarf_joint_is_worked_as_a_scarf_and_says_which_end_the_glue_is_worked_hardest():  # kinds 1 and 9
    margin, shear = words("16")
    assert margin.startswith("The margin is +") and "from the patch's outer edge" in shear
    assert "14.41 mm down" in shear and "as high, within 2 %, 33.6 mm down it" in shear  # the two sides are alike, so the shear is alike from both ends
    assert "The average along the slope is 5.417 MPa" in shear  # 260 N/mm over 48 mm
    lap = RAW["16"] | {"cut": said()}
    assert not repair_reader.this_form(lap)  # a plain lap goes on to the joints' own page


def test_sizes_offered_to_compare_are_the_cases_of_every_question_and_never_asked_for():  # kind 3
    got = words("17")
    assert [line.partition(":")[0] for line in got] == ["With slope 15", "With slope 25", "With slope 35"] * 2
    assert all("the glue reaches its elastic limit first" in line for line in got)


def test_a_range_is_one_choice_with_both_its_ends():  # kind 3
    raw = RAW["21"] | {"values": [each for each in RAW["21"]["values"] if each["what"] != "slope" and (each["of"], each["what"]) != ("laminate", "thickness")] + [value("taper", "slope", "20", "", "20 to 30", to="30")]}
    message = BANK["21"]["ask"].replace("20:1", "a slope of 20 to 30").replace(", 3.6 mm thick in all", "")
    made, reasons = repair_reader.judge(raw, message)
    assert reasons == [] and repair_reader.to_settle(made) == ["The slope runs from 20 to 30. Which value should I set up?"]
    assert repair_reader.to_settle(repair_reader.judge(raw, message, {"taper.slope.range": "high"})[0]) == []


def test_a_length_for_each_step_keeps_equal_ones_and_the_deepest_is_the_bottom_of_the_cut():  # kind 7
    made = read("18")
    assert any(line["text"] == "Step lengths in the order given: 14 mm, 14 mm, 10 mm, 18 mm" for line in made["fields"]["taper"]["lines"])
    shear, holds = words("18")
    assert "at the edge of the opening" in shear and "as high, within 2 %, at the outer edge of the cut" in shear and "The average along the bond is 4.474 MPa" in shear  # 170 N/mm over 14, 14 and 10 mm
    assert holds.startswith("Yes")


def test_a_size_that_follows_from_others_is_worked_out_and_a_total_force_is_answered_as_one():  # kinds 4, 5 and 9
    reach, holds, limit = words("19")
    assert "reaches 30 mm past the damage on each side" in reach and "kN over the 150 mm width" in limit
    assert "133.3 N/mm asked" in holds  # 20 kN over 150 mm


def test_a_size_no_answer_needs_is_not_asked_for_and_the_card_draws_no_repair_with_one_stood_in():  # kind 2
    made = read("20")
    assert repair_reader.to_settle(made) == [] and "size_not_needed" in {flag["code"] for flag in made["fields"]["damage"]["flags"]}
    assert repair_card.confirmed(made)["table"] is None
    wide = RAW["20"] | {"asks": [*RAW["20"]["asks"], ask("size", "is the patch stiff enough for what it covers")]}
    again, _ = repair_reader.judge(wide, BANK["20"]["ask"])
    assert len(repair_reader.to_settle(again)) == 1 and "hole" in repair_reader.to_settle(again)[0]
    assert "size_not_needed" not in {flag["code"] for flag in again["fields"]["damage"]["flags"]}  # not said to be needless where one answer needs it


@pytest.mark.parametrize(("pick", "thick"), [("laminate.ply_thickness", 0.2), ("laminate.thickness", 0.225)])
@pytest.mark.parametrize("of", ["laminate", "both"])
def test_two_values_that_disagree_cannot_be_confirmed_until_one_is_picked(of, pick, thick, monkeypatch):  # kind 10
    monkeypatch.setitem(RAW, "21", RAW["21"] | {"values": [each | {"of": of} if each in OF_SKIN else each for each in RAW["21"]["values"]]})
    made = read("21")
    flag = next(flag for flag in made["fields"]["laminate"]["flags"] if flag["code"] == "thickness_differs")
    assert len(repair_reader.to_settle(made)) == 1 and [option["value"] for option in flag["choice"]["options"]] == ["laminate.ply_thickness", "laminate.thickness"]
    chosen = read("21", {"agree_laminate": pick})
    assert repair_reader.to_settle(chosen) == []
    assert repair_card.confirmed(chosen)["table"]["laminate"]["ply_thickness"] == pytest.approx(thick)


def test_the_length_it_has_is_given_for_that_question_and_the_length_it_needs_for_the_other():  # kind 11
    slope, wide, short = words("22")
    assert "31.25 to 1" in slope and "130 mm across" in slope and wide == "The answer above gives this too."
    assert "50 mm long on each side as described" in short and "has to be" in short


def test_a_strain_is_answered_with_the_strain_and_the_peak_with_its_place():  # kind 9
    shear, limit = words("23")
    assert "at the edge of the hole" in shear and "microstrain" in limit


def test_shop_units_and_a_unit_written_in_words_are_read():  # kind 5
    assert words("24")[0].startswith("No") and "1,000 lb/in asked times the factor of safety of 1.5" in words("24")[0]


def test_a_face_sheet_is_worked_alone_and_said_so_and_one_temperature_is_no_change():  # kind 6
    made = read("25")
    assert "sandwich" in {flag["code"] for flag in made["fields"]["laminate"]["flags"]} and repair_reader.to_settle(made) == []


@pytest.mark.parametrize("n", RAW)
def test_a_value_shown_as_read_is_never_asked_for_too_and_a_value_left_out_never_breaks_the_card(n):  # kind 8
    for i, left in enumerate(RAW[n]["values"]):
        raw = RAW[n] | {"values": RAW[n]["values"][:i] + RAW[n]["values"][i + 1:], "aside": [left["quote"]]}
        made, reasons = repair_reader.judge(raw, BANK[n]["ask"])
        assert reasons == []
        asked = " ".join(repair_reader.to_settle(made))
        if not asked and not made["setup"].get("cannot"):
            assert repair_reader.worked(made)["answers"]
            repair_card.confirmed(made)
        for word, key in (("the adhesive's shear modulus", "glue.shear_modulus"), ("the adhesive's thickness", "glue.thickness"), ("the damage", "damage.diameter")):
            assert word not in asked or key not in made["setup"]["said"]["values"]


def test_a_hole_that_is_not_stated_is_left_out_only_because_no_answer_changes_with_it():  # kind 2
    said_nothing, answers = words("20"), []
    for size in ("10", "60"):
        message = BANK["20"]["ask"].replace("over the damage", f"over the {size} mm damage")
        raw = RAW["20"] | {"values": [*RAW["20"]["values"], value("damage", "diameter", size, "mm")]}
        made, reasons = repair_reader.judge(raw, message)
        assert reasons == []
        answers.append([one["words"] for one in repair_reader.worked(made)["answers"]])
    assert answers == [said_nothing, said_nothing]


def test_a_scarf_patch_is_held_to_the_plies_it_stands_in_for_without_its_glue_or_load():  # kind 2
    question = next(q for q in BANK.values() if q["ask"].startswith("We bond a titanium patch"))
    raw = reading(place=said("cut_in", "into a 5 degree scarf"), cut=said("slope", "scarf"), sense=PULL, members=[member("patch", "titanium", given="words")],
                  values=[value("patch", "E", "114", "GPa"), value("laminate", "E", "70", "GPa"), value("laminate", "thickness", "3", "mm")], asks=[ask("stiffness_match", "What tension will the glue take")])
    made, _ = repair_reader.judge(raw, question["ask"])
    assert repair_reader.to_settle(made) == [] and repair_reader.worked(made)["answers"][0]["value"] == pytest.approx(114 / 70)
    assert "1.63 times that of the plies it stands in for" in repair_reader.worked(made)["answers"][0]["words"]


def test_an_overlap_asked_of_a_scarf_is_the_length_of_its_slope():  # kind 11
    raw = RAW["22"] | {"asks": [ask("needed_size", "how short could the scarf be", find="overlap")]}
    assert "has to be" in repair_reader.worked(repair_reader.judge(raw, BANK["22"]["ask"])[0])["answers"][0]["words"]


def test_cases_of_two_questions_are_put_together_where_one_lacks_what_the_other_offers():  # kind 3
    weak = ask("load_carried", "what gives", value("glue", "shear_modulus", "650", "MPa", "shear modulus 650 MPa"))
    raw = RAW["17"] | {"asks": [RAW["17"]["asks"][0], weak]}
    made, reasons = repair_reader.judge(raw, BANK["17"]["ask"])
    assert reasons == [] and repair_reader.to_settle(made) == []
    assert [one["n"] for one in repair_reader.worked(made)["answers"]] == [1, 1, 1, 2, 2, 2]


def test_a_smallest_reach_is_looked_for_below_the_first_value_tried():  # kind 11
    raw = RAW["19"] | {"asks": [ask("needed_size", "How far does the plate reach past the hole", find="overlap")]}
    got = repair_reader.worked(repair_reader.judge(raw, BANK["19"]["ask"])[0])["answers"][0]
    assert got["value"] < 7.5 and "was not tried" not in got["words"]  # a quarter of the 30 mm it has is the first value the page's own search tries


def test_a_yield_load_says_which_side_of_it_the_stated_load_is_on():  # kind 9
    raw = RAW["18"] | {"asks": [ask("elastic_limit_load", "does the glue stay elastic")]}
    got = repair_reader.worked(repair_reader.judge(raw, BANK["18"]["ask"])[0])["answers"][0]["words"]
    assert "177 N/mm" in got and "The 170 N/mm stated is within that, so the glue stays elastic there." in got


def test_a_doubt_of_the_reading_is_not_said_beside_the_codes_own_question_nor_kept_after_the_pick():  # kinds 8 and 10
    raw = RAW["21"] | {"doubts": [{"field": "laminate", "quote": "3.6 mm thick in all", "why": "two_values", "other": "3.2 mm"}]}
    made, reasons = repair_reader.judge(raw, BANK["21"]["ask"])
    assert reasons == [] and [flag["code"] for flag in made["fields"]["laminate"]["flags"] if flag["state"] != "assumed"] == ["thickness_differs"]
    assert repair_reader.to_settle(repair_reader.judge(raw, BANK["21"]["ask"], {"agree_laminate": "laminate.thickness"})[0]) == []
    alone = RAW["22"] | {"doubts": [{"field": "taper", "quote": "50 mm", "why": "two_values", "other": ""}]}
    assert len(repair_reader.to_settle(repair_reader.judge(alone, BANK["22"]["ask"])[0])) == 1  # with no check of the code's own, the doubt holds the yes
