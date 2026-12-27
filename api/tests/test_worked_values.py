"""Values a sentence fixes by arithmetic on the numbers it writes (ADR-0207 amendment 3): the working the model writes in their place is read by a
small grammar, held to the sentence number by number and unit by unit, worked with its dimensions and shown; or refused in words. Every sentence is our own."""

import math

import pytest

from anisotropy_api.planner import decimal_points
from anisotropy_api.worked_values import is_working, plain_value, work, worked_entry, workings_said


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
    # the least whole number that is enough (ADR-0184 amendment 47)
    ("How many 0.2 mm plies make at least 2.9 mm?", "=ceil(2.9 mm/(0.2 mm))", None, "count", 15, None, "2.9 mm / (0.2 mm) = 14.5, rounded up to 15"),
    ("How many 0.2 mm plies make 3 mm?", "=ceil(3 mm/(0.2 mm))", None, "count", 15, None, "3 mm / (0.2 mm) = 15, rounded up to 15"),
    # a Poisson's ratio takes no unit from the size that follows it
    ("The paste has E = 3.5 GPa, nu = 0.35, 0.25 mm thick.", "=3.5 GPa/(2*(1+0.35))", None, "stress", 3.5 / 2.7, "GPa", None),
    ("The paste is 3.5 GPa with a Poisson's ratio of 0.35, 0.25 mm thick.", "=3.5 GPa/(2*(1+0.35))", None, "stress", 3.5 / 2.7, "GPa", None),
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
    ("The patch has 0.2 mm plies on a 2.9 mm sheet.", "=ceil(2.9 mm/(0.2 mm))", "count", "the sentence asks for none"),
    ("How many 0.2 mm plies make 3 mm?", "=ceil(3 mm)", "count", "is of a plain number"),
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
    assert "one number is no working" in worked_entry("steps.1.length", "=30 mm", None, "length", sentence)[1]  # the planners copy it, below


@pytest.mark.parametrize(("sentence", "written", "kind", "why"), [
    # an angle has its degrees, and is never worked as radians
    ("The scarf in the 3 mm skin is cut at an angle of 5.", "=3 mm/tan(5)", "length", "write it with its unit"),
    ("The scarf in the 3 mm skin has a 1 degree angle.", "=3 mm/tan(1)", "length", "write it with its unit"),
    ("The bevel is 45 degrees on a 3 mm tab.", "=45 degrees*1.0", "ratio", None),
    ("The bevel is 30 degrees, and 15 degrees more at the toe.", "=30 degrees + 15 degrees", "ratio", "an angle is copied"),
    # a unit is the one the sentence gives the number
    ("Two plates lap in a 40 mm strip.", "=40 mm - 2 mm", "length", "2 mm in it is not"),
    ("Two rows of 3 bolts in a 40 mm strip.", "=40 mm - 3 mm", "length", "3 mm in it is not"),
    ("Two rows of 6 bolts carry 9 kN.", "=6 kN + 9 kN", "force", "6 kN in it is not"),
    ("A torque of 5 N·m on a 10 mm pin.", "=5 N/10 mm", "N", "5 N in it is not"),
    ("A 5 mm plate and a 5 in strap.", "=5/2", "length", "more than one unit"),
    ("The strain is 4 % and the force 9 kN.", "=9 kN*4", "force", "write its unit beside it"),
    ("It runs from -30 mm to 40 mm.", "=40 mm - 30 mm", "length", "with its sign"),
    # a count counts what the sentence counts
    ("Bolts of 6 mm join the plates.", "=2*2", "count", "sentence's own"),
    ("Two rows of bolts join the plates.", "=2*2", "count", "counts what the sentence does not"),
    ("Two plates of 12 mm are bolted.", "=12/2", "count", None),
    # two temperatures are stated as they stand, so their order and their scales are the reader's
    ("Cured at 60 °C and used at 20 °C.", "=60 °C - 20 °C", "delta_T", "temperature.cure"),
    ("Cured at 120 °C and used at 68 °F.", "=68 °F - 120 °C", "delta_T", "temperature.cure"),
])
def test_a_number_in_a_working_is_what_the_sentence_makes_of_it(sentence, written, kind, why):
    """ADR-0207 amendment 6."""
    entry, reason = worked_entry("p", written, None, kind, decimal_points(sentence))
    assert entry is None and (why is None or why in reason), reason


@pytest.mark.parametrize(("sentence", "written", "kind", "value"), [
    ("The scarf in the 3 mm skin is cut at 30º.", "=3 mm/tan(30°)", "length", 3 / math.tan(math.radians(30))),
    ("The scarf in the 3 mm skin is cut at 30 degrees.", "=3 mm/tan(30)", "length", 3 / math.tan(math.radians(30))),
    ("The scarf in the 3 mm skin is cut at an angle of 5.", "=3 mm/tan(5 deg)", "length", 3 / math.tan(math.radians(5))),
    ("The bolts take 9, 6 and 5 kN.", "=9 kN + 6 kN + 5 kN", "force", 20000), ("A 3 x 40 mm strap at 90 MPa.", "=3 mm*40 mm*90 MPa", "force", 10800),
    ("All sizes in mm: lap 30, gap 5.", "=30 mm - 5 mm", "length", 25), ("Each plate is two millimetres thick.", "=2 millimetres*2", "length", 4),
    ("It runs from -30 mm to 40 mm.", "=40 mm - (-30 mm)", "length", 70), ("Two rows of three bolts.", "=2*3", "count", 6),
    ("Sixteen 6 mm bolts in two rows.", "=16/2", "count", 8), ("Twelve 1/4 in bolts in three rows.", "=12/3", "count", 4), ("12 M8 bolts in 3 rows.", "=12/3", "count", 4),
])
def test_a_number_takes_the_unit_its_list_its_column_or_its_words_give_it(sentence, written, kind, value):
    entry, reason = worked_entry("p", written, None, kind, decimal_points(sentence))
    unit = {"kN": 1000}.get(entry["unit"], 1) if entry else 1
    assert entry, reason
    assert entry["value"] * unit == pytest.approx(value, rel=1e-5)


@pytest.mark.parametrize(("written", "unit", "plain"), [
    ("=500 MPa", None, ("500", "MPa")), ("= 500 MPa*1", None, ("500", "MPa")), ("=1*500 MPa", None, ("500", "MPa")), ("=(500 MPa)", None, ("500", "MPa")), ("=500", "MPa", ("500", "MPa")),
    ("=4", None, ("4", None)), ("=-40 °C", None, ("-40", "°C")), ("=90 N/mm", None, ("90", "N/mm")), ("=5 kN/5 mm", None, ("=5 kN/5 mm", None)), ("=2*3 mm", None, ("=2*3 mm", None)), ("=60 °C - 20 °C", None, ("=60 °C - 20 °C", None)), ("=9 kN - 6 kN", None, ("=9 kN - 6 kN", None)), ("500", "MPa", ("500", "MPa")),
])
def test_one_number_is_a_value_to_copy(written, unit, plain):
    assert plain_value(written, unit) == plain


def test_the_line_says_each_working_once():
    entries = [{"path": "a", "worked": "2 × 3 mm = 6 mm"}, {"path": "b", "worked": "2 × 3 mm = 6 mm"}, {"path": "c"}]
    assert workings_said(entries) == ". Worked out from your message: 2 × 3 mm = 6 mm" and workings_said([{"path": "c"}]) == ""
