"""A repair's sentence of several cases (ADR-0144 amendment 7): two adhesives, one at a time, are two cases, each its own plan, as a
coupon's layups are (amendment 5). The model lists the cases and plans the first not done; each step reads its own case's words and
those every case shares, so a value of the other case is refused whichever words it quotes; and the route keeps the cases and plans the
next after those the page says are done. A made-up problem: no benchmark's words."""

from __future__ import annotations

import json

from anisotropy_api import planner_kinds as kinds

from conftest import needs_test_database
from schema_limits import assert_within_limits
from test_planner import scripted
from test_planner_kinds import PLANS, entry, kinds_api, plan, repair, repair_step  # noqa: F401  (kinds_api is a fixture)

SENTENCE = ("Two adhesives on this repair, one at a time: a. shear modulus 150 ksi and shear strength 6 ksi; b. shear modulus 260 ksi "
            "and shear strength 8 ksi; each with a 0.15 mm bondline and a Poisson's ratio of 0.35. Solve the slice for each.")
CASE_A = "a. shear modulus 150 ksi and shear strength 6 ksi"
CASE_B = "b. shear modulus 260 ksi and shear strength 8 ksi"


def case_plan(case: str, modulus: str, strength: str, cases: tuple[str, ...] = (CASE_A, CASE_B)) -> dict:
    stated = [entry("adhesive.shear_modulus", modulus, "ksi"), entry("adhesive.shear_strength", strength, "ksi"),
              entry("adhesive.thickness", "0.15", "mm"), entry("adhesive.poisson", "0.35")]
    return {**plan(repair_step("describe", case, stated=stated), repair_step("solve", "Solve the slice for each")),
            "cases": list(cases), "case": case}


PLAN_A = case_plan(CASE_A, "150", "6")
PLAN_B = case_plan(CASE_B, "260", "8")


def test_two_adhesives_one_at_a_time_plan_the_first_from_its_own_words():
    checked = kinds.check_repair_plan(PLAN_A, SENTENCE, repair())
    assert checked.ok, checked.reasons
    assert (checked.cases, checked.case) == ([CASE_A, CASE_B], CASE_A)
    describe, solve = checked.steps
    assert (describe["tool"], solve["tool"]) == ("describe", "solve")
    assert "150 ksi" in describe["line"] and "6 ksi" in describe["line"] and "260" not in describe["line"]
    assert checked.unread == []


def test_the_next_case_is_planned_after_those_done():
    checked = kinds.check_repair_plan(PLAN_B, SENTENCE, repair(), [CASE_A])
    assert checked.ok, checked.reasons
    assert checked.case == CASE_B and "260 ksi" in checked.steps[0]["line"]
    again = kinds.check_repair_plan(PLAN_A, SENTENCE, repair(), [CASE_A])
    assert again.reasons == ["case 2 of 2 is the next to plan: plan it alone, with its words as the case",
                             "step 1: its words are another case's, and this plan sets up case 2"]
    every = kinds.check_repair_plan(PLAN_B, SENTENCE, repair(), [CASE_A, CASE_B])
    assert every.reasons == ["every case the sentence states was planned before"]


def test_a_value_of_the_other_case_is_refused_whichever_words_the_step_quotes():
    mixed = case_plan(CASE_A, "260", "6")
    assert kinds.check_repair_plan(mixed, SENTENCE, repair()).reasons == [
        "step 1: 260 is not a number the sentence writes; a value is copied as written and the tools convert it"]
    quoted = {**PLAN_A, "steps": [repair_step("describe", CASE_B, stated=PLAN_A["steps"][0]["args"]["stated"]), PLAN_A["steps"][1]]}
    assert kinds.check_repair_plan(quoted, SENTENCE, repair()).reasons == [
        "step 1: its words are another case's, and this plan sets up case 1"]


def test_cases_are_the_sentences_words_and_one_case_is_none():
    made_up = {**PLAN_A, "cases": [CASE_A, "c. an epoxy film"]}
    assert ("case 2 is not words of the sentence: each case is the words that state it, copied as written (its parts joined by …, "
            "when the sentence states them apart)") in kinds.check_repair_plan(made_up, SENTENCE, repair()).reasons
    one = {**PLAN_A, "cases": [], "case": None}
    checked = kinds.check_repair_plan(one, SENTENCE, repair())
    assert checked.ok and (checked.cases, checked.case) == ([], None), "a plan with no cases listed is one case, as before"


def test_the_model_is_shown_the_cases_done_and_asked_for_the_cases_first():
    assert kinds.repair_view(SENTENCE, repair(), None, [CASE_A])["cases_done"] == [CASE_A]
    assert kinds.repair_view(SENTENCE, repair())["cases_done"] == []
    schema = kinds.repair_schema()
    assert list(schema["properties"])[:2] == ["cases", "case"] and schema["required"][:2] == ["cases", "case"]
    assert schema["properties"]["cases"] == {"type": "array", "items": {"type": "string"}}
    assert_within_limits(schema)


@needs_test_database
def test_each_case_is_its_own_repair_plan_kept_with_the_cases(kinds_api, monkeypatch):  # noqa: F811  (the fixture imported above)
    model = scripted(monkeypatch, PLAN_A, PLAN_B)
    client = kinds_api.client
    first = client.post(PLANS, json={"ask": SENTENCE, "repair": repair()}).json()
    assert (first["state"], first["cases"], first["case"]) == ("proposed", [CASE_A, CASE_B], CASE_A), first
    assert (client.get(f"{PLANS}/{first['id']}").json()["case"]) == CASE_A
    second = client.post(PLANS, json={"ask": SENTENCE, "repair": repair(), "cases_done": [CASE_A]}).json()
    assert (second["state"], second["case"]) == ("proposed", CASE_B), second
    assert json.loads(model.asked[1]["messages"][0]["content"])["cases_done"] == [CASE_A]
