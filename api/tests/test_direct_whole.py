"""The direct answers as a whole (ADR-0248, VR-193): every made-up problem with each value left out, changed, stated twice and put under another's name. No number that is not
the message's own answer is ever given. The problems were looked at while this was built, so they show that a fault is fixed and are no proof on unseen ones."""

import pytest

from direct_problems import PROBLEMS
from direct_trials import trials


@pytest.mark.parametrize("problem", PROBLEMS, ids=lambda one: one.name)
def test_no_wrong_number_whatever_is_done_to_a_value(problem):
    done = list(trials(problem))
    assert [(one.how, one.wrong) for one in done if one.wrong] == []
    assert next(one for one in done if one.how == "as it stands").says == "answered"
    assert [one.how for one in done if one.how.startswith(("conflict", "altered", "made up", "under another")) and one.says == "answered"] == []
    assert [one.how for one in done if one.how.startswith("another value") and one.says != "answered"] == []
