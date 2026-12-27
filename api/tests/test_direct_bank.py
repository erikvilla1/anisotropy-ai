"""The questions of the direct answers (ADR-0248, `tests/assistant-questions/direct-answers.json`): every number a good answer holds, worked here from the question's
own values by our own formulas and not by the engine. The bank waits while the switch is off. Its questions were written by those who built the route, so they show
what it is for and are no proof on unseen ones."""

import json
import math
from pathlib import Path

import pytest

from own_formulas import bent, shear_lag

BANK = json.loads((Path(__file__).resolve().parents[2] / "tests" / "assistant-questions" / "direct-answers.json").read_text(encoding="utf-8"))
ASKED = [(q["ask"], q["live"]["judge"]) for q in BANK["questions"]]


def bolt(d):
    return math.pi * d**2 / 4


FLAT = 125 * max(shear_lag(71e3 * 1.6, 71e3 * 1.6, 20, 850, 0.15)[1:])  # 5 kN over 40 mm
# the start of each question that has numbers, and each number with its unit as a good answer says it
WORKED = {
    "A rivet lap": [f"{math.ceil(5200 * 1.5 / (80e3 * 0.050 * 0.1875))} rivets", f"{80e3 * 0.050 * 0.1875:.0f} lb"],
    "and for 6500 lb": [f"{math.ceil(6500 * 1.5 / 750)} rivets"],
    "Four 6 mm": [f"{20e3 / 4 / bolt(6):.1f} MPa", f"margin of {450 / (20e3 / 4 / bolt(6)) - 1:.2f}"],
    "whats the bearing": [f"{4500 / (8 * 3):.1f} MPa"],
    "A 1/4 in bolt": [f"{75e3 / (1.5 * 3000 / 2 / bolt(0.25)) - 1:.3f}", f"{3 / 2 / bolt(0.25):.2f} ksi"],
    "One 5 mm bolt": [f"{500 * 5 * 2 / 1000:.0f} kN", f"{450 * 5 * 3 / 1000:.2f} kN", f"{400 * bolt(5) / 1000:.3f} kN"],
    "Two aluminium": [f"{FLAT:.2f} MPa"],
    "avg shear": [f"{5000 / (40 * 20):.2f} MPa"],
    "What is the shear modulus": [f"{3.2 / (2 * 1.36):.3f} GPa"],
    "Both plates": [f"{4000 / (6 * 2):.1f} MPa"],
}


@pytest.mark.parametrize("start", WORKED)
def test_the_numbers_of_a_good_answer_are_the_ones_our_own_formulas_give(start):
    (judge,) = [says for ask, says in ASKED if ask.startswith(start)]
    assert [number for number in WORKED[start] if number not in judge] == []


def test_the_rivets_of_the_first_question_are_held_by_the_thin_sheet_and_the_bending_adds_to_a_laps_peak():
    assert 80e3 * 0.050 * 0.1875 < min(95e3 * 0.071 * 0.1875, 38e3 * bolt(0.1875))
    assert bent(125, 1.6, 71e3, 1.6, 71e3, 20, 850, 0.15, 3 * 850)[0] > FLAT


def test_a_question_with_no_number_of_its_own_says_that_none_is_given():
    left = [judge for ask, judge in ASKED if not any(ask.startswith(start) for start in WORKED)]
    assert len(left) == 3 and all(judge.startswith(("No number.", "No yes and no number")) for judge in left)
