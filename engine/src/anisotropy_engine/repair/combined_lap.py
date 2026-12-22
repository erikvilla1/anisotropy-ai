"""A stepped lap bond pulled along its length and sheared in its plane at once, worked by hand to its adhesive's elastic limit
(ADR-0130 amendment 3).

A load along the lap (N/m, across the bond's length) stretches the adherends and shears the adhesive along the lap. A shear load in
the plane (N/m too) shears the adherends in their plane and the adhesive across the lap, along the bond's own length. The second obeys
the first's equations with each adherend's in-plane shear modulus in place of its modulus along the load (Kim and Kedward,
DOT/FAA/AR-01/7, 2001), so it is `step_lap` of `Step`s that hold the shear moduli. The two shear stresses act in the bond's plane at
right angles, each from its own load alone, so what the adhesive feels at a point is

    tau = sqrt(tau_along^2 + tau_across^2)

and an adhesive that yields by von Mises' rule, whose shear strength is its yield in pure shear, reaches its elastic limit where that
is its shear strength. Along a step each stress solves tau'' = lambda^2 tau, so its square, and the sum of the two, has no largest
value inside the step: the adhesive yields first at a step's end, and the lap is known by its two stresses at the step boundaries.

Which boundary it is changes with the mix of the loads: each boundary takes the pairs of loads inside an ellipse of its own, and the
lap those inside all of them. Not covered: the load past the elastic limit under both loads at once, where the yielding adhesive's
stress turns as it strains, and what `step_lap` leaves out. SI throughout: m, Pa, N/m.
"""

import math
from dataclasses import dataclass

import numpy as np

from .step_lap import Adhesive, Step, StepLap, step_lap


@dataclass(frozen=True)
class CombinedLap:
    """A lap under a load along it and an in-plane shear load, each solved alone at one unit of load (1 N/m): `along` and `across`."""

    along: StepLap
    across: StepLap

    @property
    def stresses(self) -> np.ndarray:
        """The size of the two shear stresses (Pa, along the lap and across it) at every step boundary, each for one unit of its load."""
        ends = [np.abs(lap.shear_at_ends) for lap in (self.along, self.across)]
        return np.array([np.concatenate([[end[0, 0]], end[:, 1]]) for end in ends]).T

    @property
    def limits(self) -> np.ndarray:
        """For each step boundary, the load along the lap alone and the shear load alone (N/m) that yields the adhesive there: the two
        half axes of its ellipse. Infinite where a load leaves the adhesive there unstressed."""
        with np.errstate(divide="ignore"):
            return self.along.adhesive.strength / self.stresses

    def peak(self, load_n_per_m: float, shear_n_per_m: float) -> tuple[float, int]:
        """The largest shear stress (Pa) under both loads, and the first boundary (from 0) that reaches it within one part in 10^9, as
        `StepLap.peak_shear` names its place."""
        felt = np.hypot(load_n_per_m * self.stresses[:, 0], shear_n_per_m * self.stresses[:, 1])
        most = float(felt.max())
        return most, int(np.argmax(felt >= most * (1 - 1e-9)))

    def factor(self, load_n_per_m: float, shear_n_per_m: float) -> float:
        """How many times both loads, raised together, reach the elastic limit."""
        most, _ = self.peak(load_n_per_m, shear_n_per_m)
        if most == 0:
            raise ValueError("No load is applied, so there is no shear stress to scale")
        return self.along.adhesive.strength / most

    def limit_beside(self, held: str, load_n_per_m: float) -> tuple[float, list[int]] | None:
        """The other load at the elastic limit while one is held: `held` names the one held, "load" (along the lap) or "shear", at
        `load_n_per_m`. The limit in N/m, positive, and the boundary that yields first, or those
        that do at once; None where the load held is past its own limit."""
        if held not in ("load", "shear"):
            raise ValueError(f'The load held is "load" or "shear", got {held!r}')
        mine, other = self.limits.T if held == "load" else self.limits.T[::-1]
        left = 1 - (load_n_per_m / mine) ** 2
        if left.min() < -1e-12:
            return None
        return least(other * np.sqrt(np.maximum(0.0, left)))


def least(limits: np.ndarray) -> tuple[float, list[int]]:
    """The lowest of the boundaries' limits, and every boundary (from 0) that reaches it within one part in 10^9: both ends of a lap whose
    adherends are alike yield at once."""
    low = float(limits.min())
    return low, [int(k) for k in np.flatnonzero(limits <= low * (1 + 1e-9))]


def combined_lap(steps: list[Step], shear_steps: list[Step], adhesive: Adhesive) -> CombinedLap:
    """The lap under both loads: `steps` with each adherend's modulus along the load, `shear_steps` the same steps with its in-plane
    shear modulus in that place."""
    if len(steps) != len(shear_steps) or any(
            not math.isclose(getattr(a, key), getattr(b, key), rel_tol=1e-12)
            for a, b in zip(steps, shear_steps, strict=False) for key in ("length_m", "outer_thickness_m", "inner_thickness_m")):
        raise ValueError("The lap is one lap: its steps are the same under both loads but for the moduli")
    return CombinedLap(step_lap(list(steps), adhesive, 1.0), step_lap(list(shear_steps), adhesive, 1.0))
