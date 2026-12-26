"""Values a sentence fixes by arithmetic on the numbers it writes (ADR-0207 amendment 3): the working the model writes in their place is read by a
small grammar, held to the sentence number by number and unit by unit, worked with its dimensions and shown; or refused in words. Every sentence is our own."""

import math

import pytest

from anisotropy_api.planner import decimal_points
from anisotropy_api.worked_values import is_working, work, worked_entry, workings_said


@pytest.mark.parametrize("sentence, written, unit, kind, value, given, said", [
    ("Each strip is 130 mm long and the bonded pair is 230 mm long.", "=130 mm + 130 mm - 230 mm", None, "length", 30, "mm", "130 mm + 130 mm − 230 mm = 30 mm"),
    ("A 95 mm strap is centred over a 15 mm gap.", "=(95 mm - 15 mm)/2", None, "length", 40, "mm", "(95 mm − 15 mm) / 2 = 40 mm"),
    ("The 1.6 mm skin is stressed to 110 MPa.", "=110 MPa*1.6 mm", None, "N", 176, "N/mm", "110 MPa × 1.6 mm = 176 N/mm"),
    ("A 0.08 in sheet at 25 ksi.", "=25 ksi*0.08 in", None, "N", 2000, "lb/in", "25 ksi × 0.08 in = 2000 lb/in"),
    ("The rivets take 0.55 of the 700 MPa ultimate.", "=0.55*700 MPa", None, "stress", 385, "MPa", "0.55 × 700 MPa = 385 MPa"),
    ("Holes are drilled 1/64 in over the 5/16 in bolt.", "=5/16 in + 1/64 in", None, "length", 0.328125, "in", None),
    ("Eighteen plies of 0.14 mm.", "=18*0.14 mm", None, "length", 2.52, "mm", "18 × 0.14 mm = 2.52 mm"),
    ("A bond of 40 % of the 60 mm plate.", "=40 %*60 mm", None, "length", 24, "mm", None),
    ("A 6 mm rivet is good for 8 kN.", "=8 kN/(pi*(6 mm)^2/4)", None, "stress", 8000 / (math.pi * 9), "MPa", None),
    ("The tube is 400 mm round and carries 30 kN.", "=30 kN/400 mm", None, "N", 75, "N/mm", "30 kN / 400 mm = 75 N/mm"),
    ("Patches of 300 mm² bond on a 20 mm strip.", "=300 mm^2/20 mm", None, "length", 15, "mm", None),
])
def test_a_working_on_the_sentences_own_numbers_gives_the_value(sentence, written, unit, kind, value, given, said):
    assert is_working(written)
    found = work(written, unit, kind, decimal_points(sentence))  # as the planner reads it, its fractions closed up
    assert found.value == pytest.approx(value, rel=1e-5) and found.unit == given
    assert said is None or found.said == said


@pytest.mark.parametrize("sentence, written, kind, why", [
    ("Each strip is 130 mm long.", "=130 mm + 130 mm - 230 mm", "length", "230 mm in it is not a value the sentence writes"),
    ("The 1.6 mm skin is stressed to 110 MPa.", "=110 MPa/1.6 mm", "N", "another kind of value"),
    ("The 1.6 mm skin is stressed to 110 MPa.", "=110 MPa*1.6 mm", "length", "it comes to a load per unit width, and this is a length"),
    ("The strip is 30 mm wide.", "=30 in", "length", "30 in in it is not a value the sentence writes"),
    ("The strip is 30 mm wide.", "=30 mm*7", "length", "7 in it is not a number the sentence writes"),
    ("The strip is 30 mm wide.", "=__import__('os')", "length", "is not a number, a unit or a sign it takes"),
    ("The strip is 30 mm wide.", "=(30 mm", "length", "not closed"),
    ("The strip is 30 mm wide.", "=", "length", "a short sum of numbers"),
    ("The strip is 30 mm wide.", "=30 mm/(1-1)", "length", None),
])
def test_a_working_the_sentence_does_not_hold_is_refused_in_words(sentence, written, kind, why):
    entry, reason = worked_entry("steps.1.length", written, None, kind, sentence)
    assert entry is None and reason.startswith(f"steps.1.length: the working {written!r} gives no value: ")
    assert why is None or why in reason


def test_a_count_is_whole_and_a_number_copied_has_no_working_to_show():
    sentence = "Two rows of 3 rivets, 12 rivets in all over 30 mm."
    assert worked_entry("rows.all.bolts", "=12/4", None, "count", sentence)[0] == {"path": "rows.all.bolts", "value": 3, "unit": None, "worked": "12 / 4 = 3"}
    assert "whole number" in worked_entry("rows.all.bolts", "=3/2", None, "count", sentence)[1]
    assert "worked" not in worked_entry("steps.1.length", "=30 mm", None, "length", sentence)[0]


def test_the_line_says_each_working_once():
    entries = [{"path": "a", "worked": "2 × 3 mm = 6 mm"}, {"path": "b", "worked": "2 × 3 mm = 6 mm"}, {"path": "c"}]
    assert workings_said(entries) == ". Worked out from your message: 2 × 3 mm = 6 mm" and workings_said([{"path": "c"}]) == ""
