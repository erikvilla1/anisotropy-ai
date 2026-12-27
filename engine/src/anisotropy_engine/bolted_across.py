"""How the bolts of a joint lie across its width (ADR-0236 amendment 14). Four values say it, and three settle the fourth: the width, the spacing across the load,
the number of bolts in a row and the distance from the outer holes to the sides. Lengths are in one unit, whichever it is. Every reader of a joint's description
uses this one rule, so that two of them cannot give two widths for the same words."""

from __future__ import annotations

import math
from typing import NamedTuple

CLOSE = 1e-3  # a description rounds its numbers


class Across(NamedTuple):
    width: float | None = None  # worked from the other three
    bolts: int | None = None  # worked from the other three
    fits: float | None = None  # the width the other three take, where the one stated is another: the four cannot all hold
    asks_bolts: bool = False  # a width and a spacing that no number of bolts goes with


def _alike(a: float, b: float) -> bool:
    return math.isclose(a, b, rel_tol=CLOSE)


def settle(pitch: float | None, width: float | None, side: float | None, count: int | None, counted: bool | None = None) -> Across:
    """`count`: the bolts of every row where all have as many; `counted`: whether each row's number is stated, though they differ."""
    if not (count is not None if counted is None else counted):
        if width is None or pitch is None:
            return Across()
        across = None if side is None else (width - 2 * side) / pitch + 1
        whole = across is not None and round(across) >= 1 and abs(across - round(across)) <= 0.01
        return Across(bolts=round(across)) if whole else Across(asks_bolts=True)
    if side is None or count is None:
        return Across()
    between = (count - 1) * (pitch or 0.0)
    if width is None:
        if pitch is None or count == 1 and _alike(pitch, 2 * side):
            return Across()
        return Across(width=between + 2 * side) if count > 1 else Across(fits=2 * side)
    fits = between + 2 * side
    if pitch is None and count > 1:
        return Across(fits=fits) if fits >= width else Across()  # the bolts are spread over what is left
    return Across() if _alike(fits, width) else Across(fits=fits)


__all__ = ["Across", "CLOSE", "settle"]
