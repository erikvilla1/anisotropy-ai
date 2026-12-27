"""The factor of safety a message states, read as the repair page reads it (ADR-0136 amendment 14)."""

import json
import time
from pathlib import Path

import pytest

from anisotropy_api.safety_words import bare_number, only_factor, said_factor, without_factor

FIXTURES = Path(__file__).parents[2] / "tests" / "fixtures" / "repair"
PHRASES = json.loads((FIXTURES / "factor-phrases.json").read_text(encoding="utf-8"))
BARE = json.loads((FIXTURES / "bare-numbers.json").read_text(encoding="utf-8"))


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


@pytest.mark.parametrize("phrase", BARE, ids=lambda phrase: phrase["message"])
def test_a_number_said_alone_is_found_as_the_page_finds_it(phrase):
    assert bare_number(phrase["message"]) == phrase["number"]


@pytest.mark.parametrize("message", ["make it " + "1" * 3000 + " foo", "a factor of safety of 2. " + "." * 3000 + "x", "FS 2. " + "1 1/2 " * 900 + "q", "make it" + " a  " * 1000 + "q", "fs 2 " * 1000])
def test_a_long_message_is_read_in_seconds(message):
    started = time.perf_counter()
    said_factor(message), without_factor(message), bare_number(message)
    assert time.perf_counter() - started < 5
