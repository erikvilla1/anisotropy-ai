"""A factor of safety on a load (ADR-0136 amendment 14): the load it allows, and whether it is kept.

A factor of safety is the load something reaches (a limit, or a failure) over the load it is used at. So the load it allows is the load
reached over the factor, and a load stated keeps the factor where the load reached is at least the factor times it. The margin of safety
is what is left of that ratio above one, with the factor in it. A push is held by its size.
"""

from __future__ import annotations

import math

KEPT_CLOSE = 1e-8  # a size is given to ten digits, and carries the load it was found for
MOST_FACTOR = 20.0  # above any factor of safety in use: one stated above it is a percentage, or another number


def safety_factor(value: object) -> float:
    """A factor of safety as stated, or a `ValueError` that says why it is not one."""
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"The factor of safety must be a finite number, got {value!r}")
    if value < 1:
        raise ValueError(f"A factor of safety is 1 or more, got {value:g}")
    if value > MOST_FACTOR:
        raise ValueError(f"A factor of safety of {value:g} is not one in use: state it as a number, 1.5 for 150 %")
    return float(value)


def keeps(ratio: float, factor: float = 1.0) -> bool:
    """Whether a load reached that is `ratio` times the load stated keeps the factor of safety: one kept exactly is."""
    return ratio >= factor * (1 - KEPT_CLOSE)


def factored(load: float, stated: float | None, factor: float) -> dict:
    """A load something reaches held against a factor of safety: the load it `allows` (its size over the factor) and, beside a load stated that
    is not zero, the `margin` of safety with the factor in it and whether the factor is `kept`."""
    out: dict = {"load": load, "allows": abs(load) / factor}
    if stated:
        ratio = abs(load) / abs(stated) / factor
        out |= {"margin": 0.0 if abs(ratio - 1) < KEPT_CLOSE else ratio - 1, "kept": keeps(ratio)}
    return out
