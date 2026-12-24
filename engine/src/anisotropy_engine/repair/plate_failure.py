"""The load that breaks an adherend of a stepped lap, beside the loads its adhesive takes (ADR-0130 amendment 6).

The lap gives each adherend's force everywhere along it (`step_lap`, and `yielding_lap` past the adhesive's yield). An adherend's stress
is its force over its thickness in the step, even through the thickness, and it breaks where that reaches its strength along the load,
in tension or in compression. Within a step the force is largest at an end, or where the shear stress passes through zero inside it, so a
step is checked there, on each side of every boundary with that step's own thickness.

The load is raised from none, in one direction. With T its size and r(T) the largest stress over the strength of its sign anywhere in
the adherend, the adherend breaks at the least T with r(T) = 1. While the adhesive is elastic each stress is a constant (the temperature
change's, `Step.mismatch`) and a part in proportion to the load, so r is the largest of a set of straight lines: with no temperature
change r(T) is in proportion to T, and with one it is crossed once from below. Past the adhesive's yield the forces are those of the
yielded lap, and the load is searched for between the elastic limit and the load the adhesive fails at.

What the adhesive takes past its elastic limit is stated by its plastic strain. With none stated the lap is worked elastic above that
limit too, and the load is what the adherend would break at were the bond to hold so (`BreakLoad.beyond`).

`whole` is the load that breaks an adherend where it carries all of it: the inner one at the lap's start, the outer one at its end. No
adhesive changes it, and no adherend takes more. A doubler never carries all of it (`Step.end_share`), so it has none.

An adherend's strength is one for its whole length, or one for each step in the steps' order: a laminate whose plies end from step to step
takes a load of its own in each (`ply_failure.stack_strength`).

Not covered: bending from the offset load path of a joint with one lap, a hole's or a cut's stress concentration, buckling in compression,
and an adherend that yields. SI throughout: m, Pa, N/m.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from .step_lap import Adhesive, Step, StepLap, elastic_range, step_lap
from .yielding_lap import YieldingLap, failure_lap, yielding_lap

SIDES = ("inner", "outer")


@dataclass(frozen=True)
class Strength:
    """An adherend's strength along the load (Pa), in tension and in compression, each None where it is not stated."""

    tension_pa: float | None = None
    compression_pa: float | None = None

    def __post_init__(self):
        for value, name in ((self.tension_pa, "tension"), (self.compression_pa, "compression")):
            if value is not None and (isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or value <= 0):
                raise ValueError(f"An adherend's {name} strength must be a positive, finite number, got {value!r}")

    def of(self, stress: float) -> float | None:
        """The strength a stress of this sign is held against."""
        return self.compression_pa if stress < 0 else self.tension_pa


Strengths = Strength | Sequence[Strength]  # one for the whole adherend, or one for each step


def _in_step(strength: Strengths, step: int) -> Strength:
    return strength if isinstance(strength, Strength) else strength[step]


@dataclass(frozen=True)
class Stressed:
    """The place in an adherend where its stress is nearest its strength: the stress (Pa, signed) over the strength of its sign, the step
    (from 0), x from the step's middle, and the end of the step it is at, or "inside"."""

    ratio: float
    stress_pa: float
    step: int
    x: float
    end: str


@dataclass(frozen=True)
class BreakLoad:
    """The load (N/m, signed) an adherend breaks at and where; `beyond` where the lap was worked elastic there though its adhesive's
    elastic limit is below it."""

    load_n_per_m: float
    place: Stressed
    beyond: bool = False


def _stresses(lap: StepLap | YieldingLap, side: str):
    """Every place an adherend's stress can be largest, in the order of the lap: each step's two ends with its own thickness, and between
    them the point where the shear stress passes through zero, as the step (from 0), x from its middle, the place's name and the stress."""
    for k, step in enumerate(lap.steps):
        half, thickness = step.length_m / 2, step.inner_thickness_m if side == "inner" else step.outer_thickness_m
        carried = lambda outer: float(outer if side == "outer" else lap.load_n_per_m - outer)  # noqa: E731
        yield k, -half, "start", carried(lap.forces[k]) / thickness
        start = lap.shear(k, -half)
        if start * lap.shear(k, half) < 0:  # the shear stress has one zero in a step it changes sign in: the force's own extreme
            low, high = -half, half
            while low < (middle := (low + high) / 2) < high:
                low, high = (middle, high) if lap.shear(k, middle) * start > 0 else (low, middle)
            yield k, low, "inside", carried(lap.outer_force(k, low)) / thickness
        yield k, half, "end", carried(lap.forces[k + 1]) / thickness


def taken_load(lap: StepLap | YieldingLap) -> tuple[float, int, float]:
    """The most the outer adherend carries anywhere (N/m, signed), the step (from 0) and x from its middle: of a doubler, what the bond
    passes into it over one end and back out over the other."""
    k, x, force = max(((k, x, stress * lap.steps[k].outer_thickness_m) for k, x, _, stress in _stresses(lap, "outer")), key=lambda place: abs(place[2]))
    return force, k, x


def worst_stress(lap: StepLap | YieldingLap, side: str, strength: Strengths) -> Stressed | None:
    """Where an adherend's stress is nearest its strength under the lap's load, the first of the places that reach it; None where no
    stress in it is of a sign whose strength is stated."""
    found = None
    for k, x, end, stress in _stresses(lap, side):
        most = _in_step(strength, k).of(stress)
        if stress and most is not None and (found is None or abs(stress) / most > found.ratio * (1 + 1e-9)):
            found = Stressed(abs(stress) / most, stress, k, x, end)
    return found


def unstated(lap: StepLap | YieldingLap, side: str, strength: Strengths) -> bool:
    """Whether an adherend carries a stress of a sign whose strength is not stated: what `worst_stress` leaves out."""
    stresses = [(k, stress) for k, _, _, stress in _stresses(lap, side)]
    small = 1e-9 * max(abs(stress) for _, stress in stresses)
    return any(abs(stress) > small and _in_step(strength, k).of(stress) is None for k, stress in stresses)


def whole_load(steps: list[Step], side: str, strength: Strengths, sign: float = 1.0) -> float | None:
    """The load (N/m, in size) that breaks an adherend where it carries all of it, None where the strength of that sign is not stated, and
    for a doubler, which carries only what the bond passes into it."""
    if side == "outer" and not steps[-1].end_share:
        return None
    most = _in_step(strength, 0 if side == "inner" else len(steps) - 1).of(sign)
    return None if most is None else most * (steps[0].inner_thickness_m if side == "inner" else steps[-1].outer_thickness_m)


def _crossed(ratio, low: float, f_low: float, high: float, f_high: float) -> float:
    """The load between two where the ratio is 1, below it at `low` and not at `high`: false position, kept from staying on one side."""
    side = 0
    for _ in range(200):
        middle = low + (1 - f_low) * (high - low) / (f_high - f_low)
        if not low < middle < high:
            middle = (low + high) / 2
        if high - low <= 1e-12 * high or not low < middle < high:
            return high
        found = ratio(middle)
        if abs(found - 1) <= 1e-12:
            return middle
        if found < 1:
            low, f_low = middle, found
            f_high = 1 + (f_high - 1) / 2 if side < 0 else f_high
            side = -1
        else:
            high, f_high = middle, found
            f_low = 1 - (1 - f_low) / 2 if side > 0 else f_low
            side = 1
    return high


def break_load(steps: list[Step], adhesive: Adhesive, side: str, strength: Strengths, sign: float = 1.0, yields: bool = False) -> BreakLoad | None:
    """The load in a direction (`sign` 1 in tension, -1 in compression) at which an adherend, "inner" or "outer", first reaches its
    strength. With `yields` the adhesive is worked past its elastic limit by its plastic strain, and the answer is None where it fails
    before the adherend breaks. None too where no stress in the adherend is of a sign whose strength is stated."""
    if side not in SIDES:
        raise ValueError(f"An adherend of the lap is one of {', '.join(SIDES)}, got {side!r}")
    sign = math.copysign(1.0, sign)
    found = None if adhesive.shear_strength_pa is None else elastic_range(steps, adhesive)
    limit = None if found is None else found.limit(sign)
    if limit is None and yields:
        raise ValueError("The temperature change alone has yielded the adhesive: the load an adherend breaks at is not worked from there")

    def place(lap: StepLap | YieldingLap) -> Stressed | None:
        return worst_stress(lap, side, strength)

    def elastic(load: float) -> Stressed | None:
        return place(step_lap(steps, adhesive, sign * load))

    def ratio(stressed: Stressed | None) -> float:
        return 0.0 if stressed is None else stressed.ratio

    high = whole_load(steps, side, strength, sign) or 1.0
    full = elastic(high)
    if not any(step.mismatch for step in steps):
        if full is None:
            return None
        load = high / full.ratio
    else:
        rest, reached = elastic(0.0), ratio(full)
        if ratio(rest) >= 1:
            return BreakLoad(0.0, rest)
        while reached < 1:  # each stress is a constant and a part in proportion to the load, so the ratio passes 1 once, from below
            if high > 1e15:
                return None
            high *= 2
            reached = ratio(elastic(high))
        load = _crossed(lambda each: ratio(elastic(each)), 0.0, ratio(rest), high, reached)
    if not yields or load <= limit:
        return BreakLoad(sign * load, elastic(load), beyond=limit is None or load > limit * (1 + 1e-12))
    end = failure_lap(steps, adhesive, sign)
    top, worst = abs(end.load_n_per_m), place(end)
    if ratio(worst) < 1:
        return None
    load = _crossed(lambda each: ratio(place(yielding_lap(steps, adhesive, sign * each))), limit, ratio(elastic(limit)), top, ratio(worst))
    return BreakLoad(sign * load, place(yielding_lap(steps, adhesive, sign * load)))
