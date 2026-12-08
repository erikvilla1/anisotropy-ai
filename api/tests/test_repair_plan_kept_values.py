"""What the repair-bank check found (2026-12-08): a new adhesive, whose table a stated shear modulus starts afresh, restates the bondline
the repair holds, a number the sentence does not write; and a reason about a described value names its path in words, never a key
(chat-answer criterion 8). A made-up problem: no benchmark's words."""

from __future__ import annotations

from anisotropy_api import planner_kinds as kinds

from test_planner_kinds import entry, plan, repair, repair_step

ASK = "A new adhesive on this repair: shear modulus 150 ksi and shear strength 6 ksi, its Poisson's ratio 0.35"


def adhesive(thickness: str | None, unit: str | None = "mm") -> dict:
    stated = [entry("adhesive.shear_modulus", "150", "ksi"), entry("adhesive.shear_strength", "6", "ksi"), entry("adhesive.poisson", "0.35")]
    if thickness is not None:
        stated.append(entry("adhesive.thickness", thickness, unit))
    return plan(repair_step("describe", ASK, stated=stated))


def test_the_bondline_the_repair_holds_may_be_restated_for_a_new_adhesive():
    assert repair()["adhesive"]["thickness"] == 0.12  # the view shows it as the bondline's thickness, 0.12 mm
    assert kinds.held_values(repair())["adhesive.thickness"] == (kinds.Decimal("0.12"), "mm")
    for unit in ("mm", None):
        checked = kinds.check_repair_plan(adhesive("0.12", unit), ASK, repair())
        assert checked.ok, checked.reasons
        assert checked.steps[0]["change"]["stated"][-1] == {"path": "adhesive.thickness", "value": 0.12, "text": None, "unit": "mm"}


def test_a_bondline_neither_the_sentence_nor_the_repair_holds_is_refused():
    assert kinds.check_repair_plan(adhesive("0.2"), ASK, repair()).reasons == [
        "step 1: 0.2 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    assert kinds.check_repair_plan(adhesive("0.12", "in"), ASK, repair()).reasons == [
        "step 1: 0.12 is not a number the sentence writes; a value is copied as written and the tools convert it"]


def test_a_new_adhesive_with_no_bondline_is_refused_by_the_reader_in_words():
    reasons = kinds.check_repair_plan(adhesive(None), ASK, repair()).reasons
    assert len(reasons) == 1 and "the bondline's thickness is not stated" in reasons[0].lower() and "adhesive." not in reasons[0], reasons


def test_a_described_value_that_is_not_a_number_is_refused_in_words_and_left_out():
    ask = "Make the patch titanium, isotropic in every direction, E 110 GPa and Poisson's ratio 0.31"
    stated = [entry("patch.isotropic", "in every direction"), entry("patch.E", "110", "GPa"), entry("patch.nu", "0.31"),
              entry("patch.ply_thickness", "the laminate's", None)]
    reasons = kinds.check_repair_plan(plan(repair_step("describe", ask, stated=stated)), ask, repair()).reasons
    assert reasons == ["step 1: the patch's ply thickness \"the laminate's\" is not one number; a value the sentence does not give is "
                       "left out, or asked for in one question"], reasons
    assert all("ply_thickness" not in reason and "patch." not in reason for reason in reasons)
