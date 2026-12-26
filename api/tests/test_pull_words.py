"""A part to be followed past its first ply failure is read from what a statement gives and asks (ADR-0206 amendment 40)."""

import json
from pathlib import Path

import pytest

from anisotropy_api.pull_words import HOW_LOADED, past_first_ply

CASES = json.loads((Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "pulled-to-failure.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("statement", CASES["followed_to_failure"])
def test_a_part_followed_to_failure_is_known_by_what_is_said(statement):
    assert past_first_ply(statement)


@pytest.mark.parametrize("statement", CASES["not"])
def test_a_problem_that_stops_before_it_is_not(statement):
    assert not past_first_ply(statement)


@pytest.mark.parametrize("clause", ["Load it in stroke control", "run it under displacement control", "pull it slowly", "Pull the strip quasi-statically",
                                    "load the bar in crosshead control", "run the test in position control"])
def test_a_clause_that_says_only_how_the_end_is_moved(clause):
    assert HOW_LOADED.search(clause)


@pytest.mark.parametrize("clause", ["Load it with 5 kN", "load the free edge in tension", "Run it to 5 mm", "pull it slowly to 5 mm", "Run a buckling analysis"])
def test_a_clause_that_asks_for_more_is_kept(clause):
    assert not HOW_LOADED.search(clause)
