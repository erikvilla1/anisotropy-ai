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


def setup_of(case: str) -> dict:
    from conftest import OPTIMIZATION
    return json.loads((OPTIMIZATION / f"{case}-setup-search.json").read_text(encoding="utf-8"))["content"]


def test_a_coupon_search_offers_setups_that_hold_lightest_first_with_r_and_the_mass_share(call):
    found, = call(("search_setup_designs", {"setup": setup_of("coupon-forced")}))
    assert found["state"] == "found" and found["applied"] is False and found["before"]["fails"] is True
    first = found["best"][0]
    assert first["passes"] and first["mass_added"] == 0.25 and first["changes"] == ["Add two 0° plies: [45/0/−45/90]s → [45/0/−45/90/0]s"]
    assert first["factor"] > 1 and "mass_added is a share" in found["measures"] and "design" not in json.dumps(found["best"])
    assert {skill["name"] for skill in found["skills"]} == {"offer-the-options", "run-the-pick"} and found["note"]


def test_a_search_still_running_answers_its_id_and_is_asked_for_again(call, fake, monkeypatch):
    from anisotropy_mcp import server
    monkeypatch.setattr(server, "SEARCH_WAIT_S", 0.0)
    fake.search_polls = 1
    running, = call(("search_setup_designs", {"setup": setup_of("plate-held")}))
    assert running["state"] == "running" and running["search"] == "exam-plate-held" and running["worked"] == 4 and "again" in running["note"]
    done, = call(("search_setup_designs", {"search": running["search"]}))
    assert done["state"] == "found" and done["search"] == "exam-plate-held" and done["before"]["fails"] is False


def test_a_coupon_under_a_set_travel_is_answered_with_the_reason(call):
    found, = call(("search_setup_designs", {"setup": setup_of("coupon-travel")}))
    assert found["state"] == "none" and found["best"] == [] and "set travel" in found["reason"]
