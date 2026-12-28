"""A digit that is only part of a name ("to1 = 0.12 in", "1D", "Lab 1", a list's own "2.") is not named as a number that was not counted, so that the ones that may be a
factor are seen (ADR-0184 amendment 50). In doubt a number stays named. The wordings that have to stay named were written before the code."""

import pytest

from anisotropy_api.joint_words import factors_left

# the message, and the numbers of it that have to stay named
STAY = [("P2 = 1.5 x P1.", ["1.5"]), ("The load goes up x1.5.", ["1.5"]), ("Use SF2.", ["2"]), ("SF2 = 1.5 on the load.", ["1.5"]), ("FS2 on the load.", ["2"]), ("The gust is P3 = 1.4 P0.", ["1.4"]), ("k1 = 1.3 on the load.", ["1.3"]),
        ("The load doubles, x2.", ["2"]), ("Raise the load to1.5 of it.", ["1.5"]), ("Two lines would be plotted.", ["Two"]), ("Write the two equations.", ["two"]), ("It is 3.5X higher.", ["3.5"]), ("The tanh term is 1.", ["1"]),
        ("50% 0° plies.", ["50%"]), ("It has 1, 2 and 3 plies, then 2.00 in.", ["1", "2"]), ("Lab 1 says 1.5 times the load.", ["1.5"]), ("Lab tests showed 1.5 on the load.", ["1.5"]), ("The factor on the load is\n2. Does it hold?", ["2"]),
        ("In Lab 2 times the load is put on.", ["2"]), ("In a 1D model the load is 1.5 times that.", ["1.5"]), ("Case 1.5 on the load.", ["1.5"]), ("1. The load is raised 1.5 times.\n2. It is wet and keeps 0.8 of it.", ["1.5", "0.8"]),
        ("Kt1 = 2.2 at the hole.", ["2.2"]), ("Load 2 of it.", ["2"]), ("The strength F2 = 0.6 of F1.", ["0.6"])]
GO = ["to1 = 0.12 in. ti1 = 0.25 in. to2 = 0.22 in.", "c1 = c2 = c3 = 0.50 in.", "F12su = 13.5 ksi.", "B1 = 3679 psi, and tau = B1 at the end.", "Use the 1D shear lag model.", "This is of a 2-D model.", "The joints of Lab 1 are used.", "See Table 3.",
      "Specifications:\n1. Maximize the load.\n2. Keep it short.\n3. Use a film."]


def named(message):
    """What is named of a message no value of which a plan states."""
    return [message[place.start:place.stop].strip() for place, _ in factors_left(message, [], [], [], [], None, None)]


@pytest.mark.parametrize("message, numbers", STAY)
def test_a_number_that_may_be_a_factor_stays_named(message, numbers):
    found = named(message)
    assert all(any(number in one for one in found) for number in numbers), found


@pytest.mark.parametrize("message", GO)
def test_a_digit_that_is_part_of_a_name_is_not_named(message):
    assert named(message) == []
