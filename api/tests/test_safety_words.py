"""The factor of safety a message states, read as the repair page reads it (ADR-0136 amendment 14)."""

import json
from pathlib import Path

import pytest

from anisotropy_api.safety_words import only_factor, said_factor, without_factor

PHRASES = json.loads((Path(__file__).parents[2] / "tests" / "fixtures" / "repair" / "factor-phrases.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("phrase", PHRASES, ids=lambda phrase: phrase["message"])
def test_a_factor_is_read_as_the_page_reads_it(phrase):
    assert said_factor(phrase["message"]) == phrase["factor"]
    assert without_factor(phrase["message"]) == phrase["without"]


@pytest.mark.parametrize(("words", "only"), [
    ("with a factor of safety of 2", True), ("Keep a factor of safety of 2 on all loads", True), ("The factor of safety is 2.", True),
    ("Use a factor of safety of 2 and 25 mm steps", False), ("apply a safety factor of 2 to the 0.2 mm patch plies", False), ("a safety factor of 2 on the plies", False),
    ("a factor of 2", False), ("make the steps longer", False), ("with our usual safety factor", False)])
def test_words_that_state_the_factor_alone_leave_nothing_for_a_step(words, only):
    assert only_factor(words) is only
