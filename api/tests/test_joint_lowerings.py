"""A number that lowers a strength or raises the load of a bonded joint, missed by the plan, is named and never passed over (ADR-0184 amendment 50): the wordings are made
up. The plan here states everything but the sentence tried and lists nothing as unread."""

import pytest
from anisotropy_api import joint_planner as jp
from anisotropy_api.bolted_words import NO_FACTOR, NOT_USED
from anisotropy_api.joint_factor import FACTOR_ASKED
from anisotropy_api.joint_planner import check_joint_plan
from test_joint_factor import SF, reasons
from test_joint_planner import PATCH_ASK, patch_plan, plan, step
from test_joint_words import planned, said, table_of

LAP = ("Two aluminium plates, each 4 mm thick with E = 72 GPa, overlap by 30 mm and are glued with 0.25 mm of epoxy; its shear modulus is 1100 MPa and its shear strength "
       "32 MPa. It carries 120 N/mm. ")
FACTOR = "Use a factor of safety of {0}. "
STATED = [said("adherends.load_in.modulus", 72, "GPa"), said("adherends.load_out.modulus", 72, "GPa"), said("steps.1.length", 30, "mm"), said("steps.1.load_in_thickness", 4, "mm"),
          said("steps.1.load_out_thickness", 4, "mm"), said("adhesives.1.shear_modulus", 1100, "MPa"), said("adhesives.1.thickness", .25, "mm"), said("adhesives.1.shear_strength", 32, "MPa"),
          said("applied.load", 120, "N/mm")]

MISSED = [
    "Hot and wet it only keeps 60 percent of its strength.", "Only 60 per cent of the shear strength may be used.", "Take only 70 pct of the strength.", "Wet, the strength falls to 22.",
    "The allowable shear stress is 20.", "In a gust the load reaches 190.", "The peak load is 190.", "The load peaks 50 percent higher.", "Add 25 percent for impact.", "The overload is 30 percent.",
    "Only half of what it can take may be used.", "Hot, it keeps half.", "The load may rise by half.", "The strength may be used to half.", "It may only see half its capacity.",
    "Only 60 % of its bond shear strength is left when wet.", "Half the bond's strength is lost.", "Twenty percent of the bond is voids.", "Shock triples the load.", "Impact quadruples it.", "Heat halves the strength.",
    "It creeps to three quarters of its strength.", "A storm brings 45 percent on top.", "The surge is 2 times the steady pull.",
]
SECOND = ["Shock multiplies the load by {0}.", "Heat divides the strength by {0}.", "The impact factor is also {0}.", "Dynamic loads are {0} times static."]
SIZES = [
    "Half the overlap is on each side of the joint line.", "Analyze half of the joint by symmetry.", "Plot it over the left half of the bond.", "Its ends taper over half the overlap.",
    "The hole is drilled to a tolerance on half its thickness.", "The plate is 2024-T3.",
]


def on_lap(words, factor=None, asks="limit", more=()):
    return planned(LAP + (FACTOR.format(factor) if factor else "") + words + " Does it hold?", [*STATED, *([said(SF, factor)] if factor else []), *more], asks=asks)


@pytest.mark.parametrize("factor", [None, "1.5"])
@pytest.mark.parametrize("words", MISSED)
def test_a_lowered_strength_or_a_raised_load_the_plan_missed_is_named(words, factor):
    out = on_lap(words, factor)
    assert not out.ok or set(reasons(out)) & {NOT_USED, NO_FACTOR}, words


@pytest.mark.parametrize("factor", ["1.5", "2"])
@pytest.mark.parametrize("words", SECOND)
def test_a_second_number_equal_to_the_factor_is_a_second_one(words, factor):
    out = on_lap(words.format(factor), factor)
    assert not out.ok or reasons(out), words


@pytest.mark.parametrize("words", SIZES)
def test_a_half_beside_a_size_and_a_number_with_a_unit_of_its_own_lower_nothing(words):
    out = on_lap(words, "1.5")
    assert out.ok and reasons(out) == [], (words, out.unread, out.reasons)


@pytest.mark.parametrize("words", ["Hot and wet it only keeps 60 percent of its strength.", "Wet, the strength falls to 22.", "Hot, it keeps half.", "Shock triples the load.", "In a gust the load reaches 190."])
def test_the_same_is_named_beside_a_comparison_joints_side_by_side_and_a_bond_laid_out(words):
    def step(tool, quote, **args):
        return {"tool": tool, "quote": quote, "args": {"stated": [], "whole": None, "question": None, "asks": None, "form": None, "between": None, "cases": None} | args}

    lengths = "What is the elastic limit at overlaps of 20, 30 and 40 mm?"
    cases = "Compare it with an overlap of 20 mm and one of 45 mm."
    described = step("describe", "Two aluminium plates", stated=STATED, whole=True)
    asked = {
        lengths: step("compare", lengths, question=lengths, asks="limit", stated=[said("steps.all.length", value, "mm") for value in ("20", "30", "40")]),
        cases: step("cases", cases, question=cases, asks="limit", cases=[{"name": None, "stated": [said("steps.all.length", value, "mm")]} for value in ("20", "45")]),
    }
    for question, one in asked.items():
        plain = jp.check_joint_plan({"steps": [described, one], "question": None, "unread": []}, LAP + question, {})
        assert plain.ok and reasons(plain) == [], (question, plain.reasons, plain.unread)
        out = jp.check_joint_plan({"steps": [described, one], "question": None, "unread": []}, f"{LAP}{words} {question}", {})
        assert not out.ok or reasons(out), (question, words)
    laid_out = jp.check_joint_plan(patch_plan(), PATCH_ASK.replace("It has to carry", f"{words} It has to carry"), {})
    assert not laid_out.ok or reasons(laid_out), words


HELD = table_of(planned(LAP + FACTOR.format("1.7") + "Does it hold?", [*STATED, said(SF, "1.7")], asks="limit"))


@pytest.mark.parametrize("words, value", [("It also needs 1.2 for heat.", "1.2"), ("Impact raises the load 1.1 times.", "1.1"), ("The factor of safety for heat is 1.2.", "1.2"), ("Another factor of safety of 1.2.", "1.2"),
                                          ("And a factor of safety of 2 against wear.", "2"), ("Heat costs a further 1.2.", "1.2"), ("Wear needs a factor of safety of 2.5.", "2.5")])
def test_a_factor_held_is_never_replaced_by_one_for_a_cause_or_one_more(words, value):
    out = planned(f"{words} Does it hold?", [said(SF, value)], HELD, asks="limit")
    assert not out.ok and not out.steps and (out.asking == FACTOR_ASKED or "strength" in (out.asking or ""))  # "heat" and "wear" may name another material, which is asked first
    settled = planned(f"{words} Does it hold?", [said(SF, "2.04")], HELD, asks="limit", asked_back=(FACTOR_ASKED, "2.04"))
    assert not settled.ok and "strength" in settled.asking or table_of(settled, HELD)["safety"]["factor"] == 2.04


@pytest.mark.parametrize("words", ["Use a factor of safety of 2 instead.", "The factor of safety is now 2.", "Make the overlap 40 mm. The factor of safety is 2.", "Raise the factor of safety from 1.7 to 2.", "Change the safety factor to 2 instead."])
def test_a_number_said_to_be_the_factor_of_safety_takes_its_place(words):
    more = [said("steps.1.length", 40, "mm")] if "overlap" in words else []
    hold = "Does it hold?"
    out = check_joint_plan(plan(step("describe", words, stated=[said(SF, "2"), *more]), step("answer", hold, question=hold, asks="limit")), f"{words} {hold}", HELD)
    assert out.ok, out.reasons
    assert table_of(out, HELD)["safety"]["factor"] == 2 and reasons(out) == []


@pytest.mark.parametrize("words", ["from 1.6 up to 2.2", "from 1.6 to 2.2", "between 1.6 and 2.2", "of 1.6, or even 2.2 if possible", "of 1.6 to at most 2.2"])
def test_the_answer_settles_the_whole_range_however_it_is_written(words):
    ask = LAP + f"Take a safety factor {words}. Does it hold?"
    assert planned(ask, [*STATED, said(SF, "1.6")], asks="limit").asking == FACTOR_ASKED
    out = planned(ask, [*STATED, said(SF, "1.6")], asks="limit", asked_back=(FACTOR_ASKED, "1.6"))
    assert out.ok and table_of(out)["safety"]["factor"] == 1.6 and reasons(out) == [], out.unread


OPENS = ["The overlap is clean.", "Overlap and glue are as drawn.", "Bond thickness is even.", "Steps are none.", "The lap is clean.", "Way too hot.", "of the length all is bonded."]


@pytest.mark.parametrize("factor", [None, "1.5"])
@pytest.mark.parametrize("words", ["Hot, it keeps 60 percent", "Hot, it only has 60 pct", "Hot, take 60 per cent", "Hot, it keeps 60 %", "Hot, it keeps 0.6", "Hot, it keeps half"])
@pytest.mark.parametrize("end", [". ", ".\n", "\n", "! ", "; "])
def test_a_share_at_the_end_of_a_sentence_is_named_whatever_the_next_one_opens_on(words, end, factor):
    for opens in OPENS:
        out = on_lap(words + end + opens, factor)
        assert not out.ok or set(reasons(out)) & {NOT_USED, NO_FACTOR}, (words, end, opens)
