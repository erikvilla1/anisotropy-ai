"""A layup told in words (ADR-0237 amendment 9): read whole where its words have one meaning, asked where they have two or are cut short."""

from __future__ import annotations

import pytest
from part_check import checker, empty, part_map
from test_part_planner import plan, step

from anisotropy_api import part_planner as pp
from anisotropy_api.worded_layup import cut_short, worded_layup


@pytest.mark.parametrize(("words", "angles"), [
    ("two plies at 45, four at 0 and two at 45", [45, 45, 0, 0, 0, 0, 45, 45]),
    ("two 45 degree plies, then two zero degree plies and two 45 degree plies", [45, 45, 0, 0, 45, 45]),
    ("0, 90, 90 and 0", [0, 90, 90, 0]), ("a 45, a minus 45, a 0 and a 90", [45, -45, 0, 90]),
    ("two plies at plus or minus 45, then four at 0", [45, -45, 0, 0, 0, 0]),
    ("45, -45, 0 and 90, symmetric", [45, -45, 0, 90, 90, 0, -45, 45]),
    ("one ply at 45 degrees, one at 0, and the same in reverse order", [45, 0, 0, 45]),
    ("eight plies alternating 0 and 90 degrees", [0, 90] * 4), ("six plies alternating 0 and 90, starting with 90", [90, 0] * 3),
    ("16 plies: 45, -45, 0, 90 repeated twice, symmetric", [45, -45, 0, 90, 45, -45, 0, 90, 90, 0, -45, 45, 90, 0, -45, 45]),
])
def test_a_list_in_words_with_one_meaning_is_read_ply_by_ply(words, angles):
    assert worded_layup(words) == angles


@pytest.mark.parametrize("words", [
    "0, 90 repeated twice", "one 45, two 0 and one 90 twice",  # two of them or three; the last run or all of it
    "two at 45, 0 and 90", "four plies at plus or minus 45",  # whether the count goes on; in which order
    "0, 90, 0, symmetric",  # listed whole, or half of it
    "alternating 0 and 90", "quasi-isotropic, 16 plies", "12 plies: 0, 90, 90 and 0", "mostly 0 with some 45s", "4 plies at 0, 0.2 mm each", "",
])
def test_words_with_two_meanings_or_none_are_not_read(words):
    assert worded_layup(words) is None


@pytest.mark.parametrize(("words", "sentence", "short"), [
    ("two plies at 45, four at 0", "lay it up with two plies at 45, four at 0 and two at 45 from side A", True),
    ("four at 0 and two at 45", "lay it up with two plies at 45, four at 0 and two at 45 from side A", True),
    ("0, 90 and 45", "use 0, 90 and 45, symmetric", True), ("0, 90, 0 and 90", "8 plies: 0, 90, 0 and 90", True),
    ("0, 90, 0 and 90", "use 0, 90, 0 and 90, and a hole 5 plies deep", False),
    ("two plies at 45, four at 0", "use two plies at 45, four at 0, 0.2 mm each", False),
])
def test_a_copy_that_leaves_out_part_of_the_list_is_seen(words, sentence, short):
    assert cut_short(words, sentence) is short


def _laid(sentence: str, layup: str):
    offer = pp.read_offer(part_map("skin-panel-surface"), empty(), None)
    return pp.check_part_plan(plan(step("layup", sentence, walls=["W1"], material="im7-8552", layup=layup)), sentence, offer, checker)


def test_the_plan_writes_the_code_the_words_were_read_as_and_asks_for_one_it_cannot_tell():
    words = "two plies at 45, four at 0 and two at 45"
    out = _laid(f"Lay the panel up in IM7/8552 with {words}.", words)
    assert not out.reasons and out.question is None and "[45/45/0/0/0/0/45/45]: 8 plies" in out.steps[0]["line"], (out.reasons, out.question)
    for copied, sentence in ((words[:25], f"Lay the panel up in IM7/8552 with {words}."), ("0, 90 repeated twice", "Lay the panel up in IM7/8552, 0, 90 repeated twice.")):
        asked = _laid(sentence, copied)
        assert not asked.reasons and asked.question is not None and "What is the layup" in asked.question, (asked.reasons, asked.question)


def test_a_count_at_one_angle_is_not_read_out_of_a_longer_list():
    assert pp.counted_layup("two plies at 45, four at 0 and two at 45", False) == (None, "")
    assert pp.counted_layup("10 plies of 0.2 mm tape, all at 0", False)[0] == [0.0] * 10
