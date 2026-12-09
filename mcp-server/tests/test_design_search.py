"""The Optimization agent's searches as the MCP client meets them (ADR-0209): the best designs in rank in sentences and numbers, never
a design file, nothing applied, and the agent's skills with their note only when they load."""

import json

from conftest import optimization_case


def test_a_repair_search_offers_its_designs_in_words_and_numbers_and_the_skills_that_load(call):
    found, = call(("search_repair_designs", {"repair": "example-external"}))
    assert found["state"] == "found" and found["applied"] is False and found["worked"] >= 1
    first = found["best"][0]
    assert first["rank"] == 1 and first["changes"] == ["The bondline's thickness goes from 0.1 mm to 0.25 mm."]
    assert first["carries"] is True and first["elastic_limit_load"] > found["before"]["elastic_limit_load"]
    assert "design" not in json.dumps(found["best"]) and "tried" not in found  # never the files, never every try
    assert {"designs-found", "hand-ranked", "at-an-offer-bound"} <= set(found["situations"])
    assert {skill["name"] for skill in found["skills"]} == {"offer-the-options", "check-the-pick", "at-an-offer-bound"} and found["note"]


def test_a_repair_with_no_strength_is_answered_with_the_reason_and_no_design(call):
    from conftest import repair_case
    found, = call(("search_repair_designs", {"repair": str(repair_case("no-strength"))}))
    assert found["state"] == "none" and found["best"] == [] and "shear strength" in found["reason"]
    assert [skill["name"] for skill in found["skills"]] == ["nothing-better"]


def test_a_failing_wing_search_offers_passing_wings_lightest_first(call):
    found, = call(("search_wing_designs", {"wing": str(optimization_case("wing-fails"))}))
    passing = [row for row in found["best"] if row["passes"]]
    assert found["before"]["passes"] is False and passing and found["best"][0]["passes"]
    assert [row["mass_added"] for row in passing] == sorted(row["mass_added"] for row in passing)
    assert found["best"][0]["governs"]["check"] and found["best"][0]["lowest_margin"] >= 0


def test_a_wing_no_search_fixes_says_the_goal_is_not_reached(call):
    found, = call(("search_wing_designs", {"wing": str(optimization_case("wing-far-short"))}))
    assert not any(row["passes"] for row in found["best"]) and "goal-not-reached" in found["situations"]
    assert "goal-not-reached" in {skill["name"] for skill in found["skills"]}
