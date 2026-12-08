"""What the repair-bank check found (2026-12-08): a new adhesive, whose table a stated shear modulus starts afresh, restates the bondline
the repair holds, a number the sentence does not write; and a reason about a described value names its path in words, never a key
(chat-answer criterion 8). A made-up problem: no benchmark's words."""

from __future__ import annotations

from anisotropy_api import planner_kinds as kinds

from conftest import needs_test_database
from test_planner import scripted
from test_planner_kinds import PLANS, entry, kinds_api, plan, repair, repair_step  # noqa: F401  (kinds_api is a fixture)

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
              entry("patch.ply_thickness", "as before", None)]
    reasons = kinds.check_repair_plan(plan(repair_step("describe", ask, stated=stated)), ask, repair()).reasons
    assert reasons == ["step 1: the patch's ply thickness 'as before' is not one number; a value the sentence does not give is "
                       "left out, or asked for in one question"], reasons
    assert all("ply_thickness" not in reason and "patch." not in reason for reason in reasons)


# The repair bank's second real-model run (2026-12-08): the solve after a new adhesive needs its Poisson's ratio, which the sentence
# does not give; and a patch "in plies as thick as the laminate's" gives its ply thickness as the laminate's, in words.
from test_repairs_api import example  # noqa: E402

TWO = ("Two adhesives on this repair, one at a time: first the adhesive's shear modulus 150 ksi and shear strength 6 ksi, then shear "
       "modulus 260 ksi and shear strength 8 ksi, each followed by the solve")
FIRST = "first the adhesive's shear modulus 150 ksi and shear strength 6 ksi"
SECOND = "then shear modulus 260 ksi and shear strength 8 ksi"


def first_adhesive() -> dict:
    stated = [entry("adhesive.shear_modulus", "150", "ksi"), entry("adhesive.shear_strength", "6", "ksi"), entry("adhesive.thickness", "0.1", "mm")]
    return {**plan(repair_step("describe", FIRST, stated=stated), repair_step("solve", "each followed by the solve")),
            "cases": [FIRST, SECOND], "case": FIRST}


def test_a_solve_that_needs_a_value_the_sentence_does_not_give_asks_for_it_with_the_steps_read():
    assert example()["adhesive"]["poisson"] == 0.35  # the old adhesive's, which a new adhesive does not carry over
    checked = kinds.check_repair_plan(first_adhesive(), TWO, example())
    assert checked.ok, checked.reasons
    assert checked.question == ("The solve of the slice needs: the adhesive's Poisson's ratio, which the sentence does not give. "
                                "What is it?")
    assert [step["tool"] for step in checked.steps] == ["describe"] and checked.steps[0]["n"] == 1
    assert "0.35" not in checked.question and "0.35" not in checked.steps[0]["line"]


def test_a_solve_whose_need_the_sentence_names_is_refused_so_the_model_states_it():
    named = TWO + ", the new adhesive's Poisson's ratio 0.4"
    checked = kinds.check_repair_plan(first_adhesive(), named, example())
    assert checked.question is None
    assert checked.reasons == ["step 2: The solve of the slice needs: the adhesive's Poisson's ratio."]


TITANIUM = ("The patch is titanium, isotropic, E = 110 GPa and Poisson's ratio 0.31, in plies as thick as the laminate's, cut in three "
            "steps with these ledges:\n| Ledge | Length (mm) |\n|---|---|\n| 1 (widest) | 14 |\n| 2 | 11 |")


def titanium(thickness: str) -> dict:
    stated = [entry("patch.isotropic", "in every direction"), entry("patch.E", "110", "GPa"), entry("patch.nu", "0.31"),
              entry("patch.ply_thickness", thickness, None), entry("steps.count", "three"), entry("steps.length", "14", "mm"),
              entry("steps.length", "11", "mm")]
    return plan(repair_step("describe", TITANIUM, stated=stated))


def test_a_ply_thickness_given_as_the_laminates_is_the_laminates_as_the_repair_holds_it():
    laminate = kinds.ply_thicknesses(example())["parent"]
    assert laminate[1] == "mm" and laminate[0] > 0  # the library record's cured ply thickness
    checked = kinds.check_repair_plan(titanium("the laminate's"), TITANIUM, example())
    assert checked.ok, checked.reasons
    thickness = [s for s in checked.steps[0]["change"]["stated"] if s["path"] == "patch.ply_thickness"]
    assert thickness == [{"path": "patch.ply_thickness", "value": float(laminate[0]), "text": None, "unit": "mm"}]
    # the number the engine writes is said to be the repair's own, not one worked out
    assert checked.steps[0]["line"].endswith(f"(The patch's ply thickness is the laminate's, {laminate[0]} mm as the repair holds it.)")


def test_words_that_name_no_other_table_are_still_refused():
    reasons = kinds.check_repair_plan(titanium("as usual"), TITANIUM, example()).reasons
    assert reasons == ["step 1: the patch's ply thickness 'as usual' is not one number; a value the sentence does not give is left out, "
                       "or asked for in one question"]


@needs_test_database
def test_the_route_answers_a_question_back_with_the_steps_read_and_asks_the_model_once(kinds_api, monkeypatch):  # noqa: F811
    model = scripted(monkeypatch, first_adhesive())
    answer = kinds_api.client.post(PLANS, json={"ask": TWO, "repair": example()})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "question" and body["question"].endswith("which the sentence does not give. What is it?"), body
    assert [step["tool"] for step in body["steps"]] == ["describe"]
    assert len(model.asked) == 1  # a question asked back is no refusal: the model is not asked again

