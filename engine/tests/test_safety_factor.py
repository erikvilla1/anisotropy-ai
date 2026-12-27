"""The load a factor of safety allows and whether it is kept (ADR-0136 amendment 14), by the definition: allowed = reached / factor."""

import math

import pytest

from anisotropy_engine.safety_factor import factored, keeps, safety_factor


def test_the_load_allowed_is_the_load_reached_over_the_factor():
    assert factored(1164.0, None, 2.0) == {"load": 1164.0, "allows": 582.0}
    kept = factored(1164.0, 400.0, 2.0)
    assert kept["kept"] and math.isclose(kept["margin"], 1164 / 800 - 1)
    missed = factored(1164.0, 600.0, 2.0)
    assert not missed["kept"] and math.isclose(missed["margin"], 0.97 - 1)
    assert factored(1164.0, -600.0, 2.0) == missed  # a push is held by its size
    assert factored(-1164.0, 582.0, 2.0) | {"load": 0} == {"load": 0, "allows": 582.0, "margin": 0.0, "kept": True}  # kept exactly is kept
    assert "kept" not in factored(1164.0, 0.0, 2.0)


def test_a_factor_kept_to_the_digits_a_size_is_given_with_is_kept_and_one_missed_by_more_is_not():
    assert keeps(2 * (1 - 1e-10), 2) and not keeps(2 * (1 - 1e-6), 2)


@pytest.mark.parametrize("value", [0.5, 0, -2, 21, 150, math.inf, math.nan, True, "2", None])
def test_a_number_that_is_no_factor_of_safety_is_refused(value):
    with pytest.raises(ValueError, match="factor of safety"):
        safety_factor(value)
    assert safety_factor(1) == 1.0 and safety_factor(20) == 20.0
