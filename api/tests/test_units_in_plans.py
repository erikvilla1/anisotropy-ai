"""A plan of the AI's for a coupon, a bonded joint, a bolted joint, a flush scarf or a wing keeps the unit the message writes with each number
(ADR-0144 amendment 46). Each case goes through the page's own check: the unit kept is taken with its value, and one dropped, cut short or changed is
sent back by name. The sizes are by definition (an inch is 25.4 mm, a pound force 4.4482216152605 N), never read from the check."""

import json
from types import SimpleNamespace

import pytest

import anisotropy_api.bolted_planner as bolted_planner
import anisotropy_api.joint_planner as joint_planner
import anisotropy_api.planner as planner
import anisotropy_api.planner_kinds as planner_kinds
import anisotropy_api.scarf_planner as scarf_planner
from test_bolted_planner import ROW, ROW_ASK, plan as bolted_plan, step as bolted_step
from test_joint_planner import LAP_M, LAPS, LETTERED, held, plan as joint_plan, said, step as joint_step
from test_planner import COUPON, plan as coupon_plan, step as coupon_step
from test_scarf_planner import LENGTH_ASK, LENGTH_PLAN
from test_wings_api import capped

HALF_SPAN = 2.0  # m, the example wing's


def bonded(path, value, unit, words):
    raw = joint_plan(joint_step("describe", words, stated=[said(path, value, unit)]), joint_step("answer", "tell me the peak shear stress", question="What is the peak shear stress?"))
    return joint_planner.check_joint_plan(raw, f"{words} and tell me the peak shear stress", held())


def bolted(path, value, unit, sentence):
    entries = [entry for entry in ROW if entry["path"] != path] + [said(path, value, unit)]
    raw = bolted_plan(bolted_step("describe", ROW_ASK.split(".")[0], entries, True), bolted_step("answer", "What load does it fail at?", question="What load does the joint fail at?", asks="failure"))
    return bolted_planner.check_bolted_plan(raw, sentence, {})


def scarf(path, value, unit, old, new):
    sentence, raw = LENGTH_ASK.replace(old, new), json.loads(json.dumps(LENGTH_PLAN))
    assert sentence != LENGTH_ASK
    stated = raw["steps"][0]["args"]["stated"]
    stated[:] = [entry for entry in stated if entry["path"] != path] + [said(path, value, unit)]
    raw["steps"][1]["quote"] = sentence.split("?")[0] + "?"
    return scarf_planner.check_scarf_plan(raw, sentence, {})


def coupon(key, value, unit, words):
    if key == "value":
        steps = [coupon_step("setting", words, key="value", value=value, unit=unit), coupon_step("setting", words, key="control", value="force")]
    else:
        steps = [coupon_step("size", words, key=key, value=value, unit=unit)]
    return planner.check_plan(coupon_plan(*steps, coupon_step("run", "run it")), f"{words} and run it", COUPON)


def wing(words, unit_system="SI", **given):
    args = {"part": "spar_caps", "angle": "0", "count": "2", **given}
    data = capped() if unit_system == "SI" else {**capped(), "units": unit_system}
    steps = [{"tool": tool, "args": {name: own.get(name) for name in planner_kinds.WING_ARGS}, "quote": quote} for tool, own, quote in (("add_plies", args, words), ("check", {}, "run the check"))]
    return planner_kinds.check_wing_plan({"steps": steps, "question": None, "unread": []}, f"{words} and run the check", data)


def held_as(checked, path):
    """The value and unit a joint's plan holds for a path."""
    assert checked.ok, checked.reasons
    return next((entry["value"], entry.get("unit")) for entry in checked.steps[0]["change"]["stated"] if entry["path"] == path)


def sent_back(checked, written):
    """Not taken: the reason names the number and the unit the message writes, or the unit it does not write at all."""
    assert not checked.ok
    assert any(f"the sentence writes {written.replace(',', '')}" in reason or reason.endswith("is not written in the sentence") for reason in checked.reasons), checked.reasons


# ------------------------------------------------------------------------------------------- the bonded joint

@pytest.mark.parametrize("written, unit, wrong", [
    ("3 kN/cm", "kN/cm", (None, "", "kN", "N", "kN/m", "N/cm")),
    ("3 lb/in", "lb/in", ("", "lb", "N/mm", "kip/in")),
    ("3 MN/m", "MN/m", ("", "MN", "N/m", "kN/m")),
])
def test_a_bonded_joints_load_keeps_its_unit(written, unit, wrong):
    words = f"set the load to {written}"
    for given in wrong:
        sent_back(bonded("applied.load", "3", given or "", words), written)
    kept = bonded("applied.load", "3", unit, words)
    if kept.ok:
        assert float(held_as(kept, "applied.load")[0]) == 3 and held_as(kept, "applied.load")[1]
    else:
        assert not any("and the step gives it" in reason for reason in kept.reasons), "a unit the page does not take is asked for, and is not called a wrong copy"


@pytest.mark.parametrize("written, unit, wrong", [("2 mils", "mils", ("", "mm", "in")), ("0.13 mm", "mm", ("in", "cm")), ("2 thou", "thou", ("", "mm"))])
def test_a_bonded_joints_length_keeps_its_unit(written, unit, wrong):
    value, words = written.split()[0], f"set the glue line thickness to {written}"
    for given in wrong:
        assert not bonded("adhesives.1.thickness", value, given, words).ok, given
    if unit == "mm":
        assert float(held_as(bonded("adhesives.1.thickness", value, unit, words), "adhesives.1.thickness")[0]) == 0.13


@pytest.mark.parametrize("first", ["", "in"])
def test_the_first_number_of_a_range_may_leave_its_unit_to_the_ranges_end(first):
    asked = "What load does each lap stay elastic to with the paste from 0.001 to 0.05 in?"
    told = LETTERED.split(" Find")[0]

    def checked(*ends):
        raw = joint_plan(joint_step("describe", told, stated=LAP_M, whole=True),
                         joint_step("cases", asked, question=asked, asks="limit", cases=LAPS, stated=[said("bondline.from", "0.001", ends[0]), said("bondline.to", "0.05", ends[1])]))
        return joint_planner.check_joint_plan(raw, f"{told} {asked}", {})

    kept = checked(first, "in")
    assert kept.ok, kept.reasons
    assert kept.steps[1]["change"]["against"] == {"path": "adhesives.all.thickness", "from": {"value": 0.001, "unit": "in"}, "to": {"value": 0.05, "unit": "in"}}
    assert not checked("", "").ok and not checked("in", "").ok, "the end's own unit is never left off"


def test_a_pasted_list_with_its_units_in_the_headings_is_taken():
    words = "Set the paste.\nGlue thickness (mm): 0.15\nG (MPa): 1100\nShear strength (MPa): 40"
    stated = [said("adhesives.1.thickness", "0.15", "mm"), said("adhesives.1.shear_modulus", "1100", "MPa"), said("adhesives.1.shear_strength", "40", "MPa")]
    raw = joint_plan(joint_step("describe", words, stated=stated), joint_step("answer", "Tell me the peak shear stress", question="What is the peak shear stress?"))
    checked = joint_planner.check_joint_plan(raw, f"{words}\nTell me the peak shear stress", held())
    assert held_as(checked, "adhesives.1.thickness") == (0.15, "mm") and held_as(checked, "adhesives.1.shear_modulus") == (1100, "MPa")


# ------------------------------------------------------------------------------------------- the bolted joint

@pytest.mark.parametrize("written, unit, wrong", [
    ("3 kN/cm", "kN/cm", ("", "kN", "N/mm")),
    ("1,200 lb/in", "lb/in", ("", "lb", "N/mm")),
    ("2 kN in opposite directions", "kN", ("", "N", "kN/in", "lbf")),
])
def test_a_bolted_joints_load_keeps_its_unit(written, unit, wrong):
    sentence, value = f"{ROW_ASK} The load is {written}.", written.split()[0]
    said_so = written.split(" in opp")[0]
    for given in wrong:
        sent_back(bolted("applied.load", value, given, sentence), said_so)
    kept = bolted("applied.load", value, unit, sentence)
    assert kept.ok or not any("and the step gives it" in reason for reason in kept.reasons), kept.reasons


@pytest.mark.parametrize("written, unit, wrong", [("65 kip/in2", "kip/in2", ("", "kip", "MPa")), ("4.5 t/cm2", "t/cm2", ("", "t", "MPa")), ("45 MN/m2", "MN/m2", ("GPa", "MN"))])
def test_a_bolted_joints_strength_keeps_its_unit(written, unit, wrong):
    sentence = ROW_ASK.replace("450 MPa", written)
    for given in wrong:
        assert not bolted("members.all.tension_strength", written.split()[0], given, sentence).ok, given


@pytest.mark.parametrize("written", ["30 kgf/mm", "3 t/cm"])
def test_a_load_in_kilograms_or_tonnes_over_a_width_is_asked_for_and_never_breaks_the_check(written):
    value, unit = written.split()
    assert not bonded("applied.load", value, unit, f"set the load to {written}").ok
    assert not bolted("applied.load", value, unit, f"{ROW_ASK} The load is {written}.").ok


# ------------------------------------------------------------------------------------------- the flush scarf

def test_a_scarfs_load_ply_and_modulus_keep_their_units():
    sent_back(scarf("applied.load", "2", "", "380 N/mm", "2 kN/cm"), "2 kN/cm")
    sent_back(scarf("applied.load", "2", "kN", "380 N/mm", "2 kN/cm"), "2 kN/cm")
    sent_back(scarf("both.ply_thickness", "5", "", "0.13 mm", "5 thou"), "5 thou")
    sent_back(scarf("adhesive.shear_modulus", "4.5", "", "G 700 MPa", "G 4.5 t/cm2"), "4.5 t/cm2")
    assert held_as(scarf("applied.load", "0.38", "kN/mm", "380 N/mm", "0.38 kN/mm"), "applied.load") == (0.38, "kN/mm")


# ------------------------------------------------------------------------------------------- the coupon

@pytest.mark.parametrize("key, words, value, unit, wrong", [
    ("value", "set the load to 2 kip", "2", "kip", (None, "N", "kN")),
    ("value", "set the load to 2 t", "2", "t", (None, "N", "kN")),
    ("width", "make the width 0.1 ft", "0.1", "ft", (None, "mm", "in")),
    ("width", "make the width 1 in", "1", "in", (None, "mm")),
])
def test_a_coupons_row_keeps_its_unit(key, words, value, unit, wrong):
    for given in wrong:
        checked = coupon(key, value, given, words)
        assert not checked.ok, (given, checked.steps)
    kept = coupon(key, value, unit, words)
    if unit in ("kip", "in"):
        assert kept.ok, kept.reasons
    assert kept.ok or not any("and the step gives it" in reason for reason in kept.reasons), kept.reasons


# ------------------------------------------------------------------------------------------- the wing

PLIES = "add 2 0-degree plies to the spar caps"


@pytest.mark.parametrize("words, to, percent", [
    ("out to 40%", "40", 40), ("out to 40", "40", 40), ("out to 0.4", "0.4", 40), ("out to 0.4 of the half span", "0.4", 40), ("out to 0.35 of the way to the tip", "0.35", 35), ("out to station 0.35", "0.35", 35), ("out to 0.5 m", "0.5", 100 * 0.5 / HALF_SPAN),
    ("out to 50 cm", "50", 100 * 0.5 / HALF_SPAN), ("out to 500 millimetres", "500", 100 * 0.5 / HALF_SPAN), ("out to 30, past rib 30", "30", 30), ("out to 45 with the plies at 45 degrees", "45", 45),
    ("out to 2", "2", 2), ("for the first 3 ribs, to 30", "30", 30),
])
def test_a_wings_place_is_taken_as_written(words, to, percent):
    checked = wing(f"{PLIES} {words}", to=to)
    assert checked.ok, checked.reasons
    assert checked.steps[0]["change"]["start"] == 0 and checked.steps[0]["change"]["end"] == pytest.approx(percent / 100, abs=1e-9)


@pytest.mark.parametrize("words, to, written", [
    ('out to 20"', "20", '20"'), ("out to 2'", "2", "2'"), ("out to 20”", "20", '20"'), ("out to 30 thou", "30", "30 thou"), ("out to 1 yd", "1", "1 yd"), ("out to 20 dm", "20", "20 dm"),
    ("out to 1/2 of the span", "1", "1/2"), ("out to 3/4 of the half span", "3", "3/4"), ("out to rib 3", "3", "rib 3"), ("out to the 3rd rib", "3", "3rd rib"), ("over the first 3 bays", "3", "3 bays"),
    ("out to 2 thirds of the span", "2", "2 thirds"), ("out to 1 half", "1", "1 half"), ("out to 1:3", "1", "1:3"), ("out to 3 out of 4", "3", "3 out"), ("out to rib-3", "3", "rib-3"), ("out to rib (3)", "3", "rib (3"),
    ("out to rib: 3", "3", "rib: 3"), ("out to rib station 3", "3", "rib station 3"), ("out to zone 3", "3", "zone 3"), ("out to station 30", "30", "station 30"), ("over the first 3 inboard bays", "3", "3 inboard"),
    ("out to 3 root chords", "3", "3 root"), ("out to 3 times the chord", "3", "3 times"), ("out to 0.6 of a metre", "0.6", "0.6 of a"), ("out to 1 1/2 m", "1", "1 1/2"), ("out to 1½ m", "1", "1½"),
    ("out to 20 % of the chord", "20", "20 % of the chord"), ("out to 20 % of the full span", "20", "20 % of the full span"), ("out to 30 foo", "30", "30 foo"), ("out to 2 chords", "2", "2 chords"), ("out to 0.5 chords", "0.5", "0.5 chords"), ("out to 20 degrees", "20", "20 degrees"), ("out to 2 kN", "2", "2 kN"),
])
def test_a_wings_place_in_another_measure_is_asked_for_and_never_taken_as_a_percentage(words, to, written):
    checked = wing(f"{PLIES} {words}", to=to)
    assert not checked.ok
    assert any(written.lower() in reason.lower() for reason in checked.reasons), checked.reasons


def test_a_thickness_of_plies_is_no_count_of_them():
    for amount, count in (("2 mm of", "2"), ("three mm of", "three"), ("3 thou of", "3")):
        checked = wing(f"add {amount} 0-degree plies to the spar caps", count=count)
        assert not checked.ok and "How many plies is that?" in checked.reasons[0], checked.reasons
    for amount, count, plies in (("6", "6", 6), ("two more", "two", 2), ("4 extra", "4", 4)):
        checked = wing(f"add {amount} 0-degree plies to the spar caps", count=count)
        assert checked.ok and checked.steps[0]["change"]["count"] == plies, checked.reasons


# ------------------------------------------------------------------------------------------- what is asked

def test_a_unit_dropped_on_both_tries_is_asked_of_the_engineer(monkeypatch):
    words = "set the load to 3 kN/cm"
    raw = joint_plan(joint_step("describe", words, stated=[said("applied.load", "3")]), joint_step("answer", "tell me the peak shear stress", question="What is the peak shear stress?"))
    asked = []

    def answered(assistant, view, schema, system=None):
        asked.append(view)
        return SimpleNamespace(raw=raw, reason=None, writer="model", model="model", calls=[])

    monkeypatch.setattr(planner, "_asked", answered)
    monkeypatch.setattr(planner, "_billed", lambda calls, reading: reading)
    out = planner.plan_with(None, [], view=lambda refused: {"refused": refused}, schema={}, check=lambda plan: joint_planner.check_joint_plan(plan, f"{words} and tell me the peak shear stress", held()))
    assert len(asked) == 2 and "3 kN/cm" in asked[1]["refused"]["reasons"][0]
    assert out.state == "question" and "“3 kN/cm”" in out.question and "in N/mm or in lb/in" in out.question
