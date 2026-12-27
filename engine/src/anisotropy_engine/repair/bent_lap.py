"""The bending and the peel of a lap bonded on one side (ADR-0184 amendment 46): what the shear-lag model of `step_lap` leaves out.

A pull goes in along the middle of one adherend and out along the middle of the other, a distance e = (ti + to) / 2 + eta apart. The two
forces are a couple, so the lap turns towards the line of the load and the adherends bend, most at the lap's two ends. The bending adds to
the stress on the adherends' surfaces, raises the adhesive's shear at the ends and pulls the adhesive apart there: the peel.

Each adherend is a beam per unit width with its stiffness along the load A and in bending D; the adhesive is a layer that shears and
stretches through its thickness. With N, Q and M an adherend's force along the load, across it and its moment (positive where the bonded
side of the load-in adherend is pressed), w its deflection from the load-in adherend's side to the load-out one's, d the slip of one mid-surface
past the other and hi = (ti + eta) / 2, ho = (to + eta) / 2 the arms of the bond,

    Ni' = -tau                                     No = P - Ni
    d'  = No/Ao - Ni/Ai + hi Mi/Di + ho Mo/Do      tau = d / (eta / G + the adherends' own shear), at most tau_p once the adhesive yields
    wi'' = Mi/Di,  wo'' = Mo/Do                    sigma = E (wo - wi) / eta, the peel
    Qi' = -sigma                                   Qo = -Qi
    Mi' = -Qi + Ni wi' + tau (hi + g)              Mo' = -Qo + No wo' + tau (ho + g),   g = (wo - wi) / 2

The terms N w' are the load acting on the deflected shape: they are why the bending does not grow in step with the load. Outside the lap each
adherend runs on alone for its free length L, where w'' = (P / D) w, to an end that is on the line of the load and can turn, so at the lap's ends

    M = P w,  w' = +- k w / tanh(k L),  k = sqrt(P / D)      (w measured from the line of the load)

With no free length stated it is endless and tanh is 1. That needs a length of about 2 / k (`needed_free_m`), longest for the stiffer adherend: a
shorter one holds its end of the lap nearer to the line of the load, and the other adherend, the thin one, bends the more.

A strap over a cut or a hole (`strap`) is half of a joint that is the same on both sides of the cut: there the load-out adherend, the strap, does not turn
at the lap's end instead, and carries P e there under a small load.

With two adherends alike the moment at the lap's ends is k P e / 2, and k is Hart-Smith's 1 / (1 + xi c + (xi c)^2 / 6), xi = sqrt(P / D), c half the
lap (NASA CR-112236, 1973, equation 39), which corrects Goland and Reissner's of 1944. Here nothing asks the adherends to be alike.

The equations are solved for many loads at once by collocation (Simpson's rule on a mesh graded towards both ends), again and again until the forces
N, the opening g and the yielded lengths they were written with are the ones found.

Not covered: a push (the lap may buckle), steps of different thickness, adherends that yield, adhesive that yields in peel or by peel and shear
together, adherends whose far ends are clamped or guided, and what the adhesive's square ends add at the corners. SI throughout.
"""

import math
from dataclasses import dataclass

import numpy as np

from .step_lap import Adhesive, _positive

STATES = 9  # Ni, d, wi, wi', Mi, Qi, wo - wi, wo' - wi', Mo at a station
SWEEPS = 60  # solves before the forces, the opening and the yielded lengths have to have settled
SETTLED = 1e-6
LOADS = 12  # loads solved at once where one is sought, and between two of them, twice
WITHIN, AGAIN = 4, 2
RUNS_ON = 2.0  # of 1 / sqrt(P / D): 1 / tanh(2) is 1.04


@dataclass(frozen=True)
class Sheet:
    """An adherend per unit width: its thickness (m), its stiffness along the load (N/m) and in bending (N m)."""

    thickness_m: float
    stretch_n_per_m: float
    bend_n_m: float

    def __post_init__(self):
        _positive(self.thickness_m, "The adherend's thickness")
        _positive(self.stretch_n_per_m, "The adherend's stiffness along the load")
        _positive(self.bend_n_m, "The adherend's stiffness in bending")


def even_sheet(thickness_m: float, modulus_pa: float) -> Sheet:
    """An adherend of one modulus through its thickness, bent as a beam."""
    return Sheet(thickness_m, modulus_pa * thickness_m, modulus_pa * thickness_m**3 / 12)


@dataclass(frozen=True)
class BentLap:
    """A lap of one bond: the load-in adherend, the load-out one, the adhesive, its modulus in tension (Pa), the lap's length (m), what
    shears in series with the adhesive (m/Pa), whether the load-out adherend is a strap over a cut at the lap's end, and how far each adherend
    runs on alone outside the lap (m, the load-in one first) to an end that can turn."""

    load_in: Sheet
    load_out: Sheet
    adhesive: Adhesive
    tensile_modulus_pa: float
    length_m: float
    layer_m_per_pa: float = 0.0
    strap: bool = False
    free_m: tuple[float, float] = (math.inf, math.inf)

    def __post_init__(self):
        if not all(length > 0 for length in self.free_m):
            raise ValueError("An adherend's free length outside the lap must be positive")

    @property
    def offset_m(self) -> float:
        """Between the adherends' mid-surfaces."""
        return (self.load_in.thickness_m + self.load_out.thickness_m) / 2 + self.adhesive.thickness_m

    @property
    def shear_stiffness(self) -> float:
        """The shear stress for a unit of slip (Pa/m)."""
        return 1 / (self.adhesive.thickness_m / self.adhesive.shear_modulus_pa + self.layer_m_per_pa)

    @property
    def peel_stiffness(self) -> float:
        """The peel stress for a unit of opening (Pa/m)."""
        return self.tensile_modulus_pa / self.adhesive.thickness_m

    @property
    def decay(self) -> tuple[float, float]:
        """One over the length the shear dies out in from the lap's ends, and the same of the peel (1/m)."""
        a, b, arm = self.load_in, self.load_out, self.adhesive.thickness_m / 2
        return (math.sqrt(self.shear_stiffness * sum(1 / s.stretch_n_per_m + (s.thickness_m / 2 + arm) ** 2 / s.bend_n_m for s in (a, b))),
                (self.peel_stiffness * (1 / a.bend_n_m + 1 / b.bend_n_m) / 4) ** 0.25)

    def needed_free_m(self, load: float) -> tuple[float, float]:
        """How far each adherend has to run on for the lap to bend under `load` (N/m) as it does with endless ones."""
        return tuple(RUNS_ON * math.sqrt(sheet.bend_n_m / load) for sheet in (self.load_in, self.load_out))

    def stations(self) -> np.ndarray:
        """The mesh's x (m): graded from both ends, its first element a small part of the length the shear or the peel dies out in."""
        half, size, places = self.length_m / 2, 1 / (6 * max(self.decay)), [0.0]
        size = min(size, half / 8)
        while places[-1] < half:
            places.append(places[-1] + size)
            size = min(1.15 * size, half / 10)
        left = np.array(places) * half / places[-1]
        return np.concatenate([left, self.length_m - left[-2::-1]])


@dataclass(frozen=True)
class BentStates:
    """A lap under several loads, one row each: the loads (N/m), the stations' x (m) and at each station the adhesive's shear stress and strain
    and its peel stress, and each adherend's moment and force along the load. `settled` says which rows the solve closed for."""

    lap: BentLap
    loads: np.ndarray
    x: np.ndarray
    shear_pa: np.ndarray
    strain: np.ndarray
    peel_pa: np.ndarray
    moments: tuple[np.ndarray, np.ndarray]
    forces: tuple[np.ndarray, np.ndarray]
    settled: np.ndarray

    def surfaces_pa(self, side: int) -> tuple[np.ndarray, np.ndarray]:
        """The largest pull and the largest push on an adherend's surfaces (0 the load-in one, 1 the load-out one) at each load, both as
        sizes, of a section of one modulus."""
        sheet = (self.lap.load_in, self.lap.load_out)[side]
        even, bent = self.forces[side] / sheet.thickness_m, 6 * np.abs(self.moments[side]) / sheet.thickness_m**2
        return (even + bent).max(axis=1), np.maximum((bent - even).max(axis=1), 0.0)

    def largest_moment(self, side: int) -> np.ndarray:
        return np.abs(self.moments[side]).max(axis=1)

    def factors(self) -> tuple[np.ndarray, np.ndarray]:
        """Each adherend's moment at the end of the lap its load is at, over half the load times the offset: the bending moment factor."""
        half = self.loads * self.lap.offset_m / 2
        return np.abs(self.moments[0][:, 0]) / half, np.abs(self.moments[1][:, -1]) / half

    def largest_peel_pa(self) -> np.ndarray:
        """The largest stress pulling the adhesive apart at each load, at one of the lap's ends."""
        return self.peel_pa.max(axis=1)

    def largest_strain(self) -> np.ndarray:
        return np.abs(self.strain).max(axis=1)

    def largest_shear_pa(self) -> np.ndarray:
        return np.abs(self.shear_pa).max(axis=1)


def _solved(lap: BentLap, x: np.ndarray, load: np.ndarray, matrices, sources, scale: np.ndarray) -> np.ndarray:
    """The states at every station for each load: y' = A y + b between the two ends' conditions, A and b given at the stations and
    half way between them. Each element's equations are folded into the next one's by an orthogonal elimination, which stays
    steady where a state both grows and dies out along the lap."""
    count, n, eye = len(load), len(x), np.eye(STATES)
    a, b = lap.load_in, lap.load_out
    left, start = np.zeros((count, 5, STATES)), np.zeros((count, 5))
    left[:, 0, 0], start[:, 0] = 1, load  # the load-in adherend carries it all, along its middle
    left[:, 1, 5] = 1
    left[:, 2, 8] = 1  # the load-out adherend's tip is free
    left[:, 3, 4], left[:, 3, 2] = 1, -load
    rates = [np.sqrt(load / sheet.bend_n_m) for sheet in (a, b)]
    near, far = (rate / np.tanh(rate * free) for rate, free in zip(rates, lap.free_m, strict=True))
    left[:, 4, 3], left[:, 4, 2] = 1, -near
    right, end = np.zeros((count, 4, STATES)), np.zeros((count, 4))
    right[:, 0, 0] = 1  # the load-in adherend's end is free
    right[:, 1, 5] = 1
    if lap.strap:
        right[:, 2, 4] = 1
        right[:, 3, 3] = right[:, 3, 7] = 1
    else:
        right[:, 2, 8], right[:, 2, 2], right[:, 2, 6], end[:, 2] = 1, -load, -load, load * lap.offset_m
        right[:, 3, 3], right[:, 3, 7], right[:, 3, 2], right[:, 3, 6], end[:, 3] = 1, 1, far, far, -far * lap.offset_m

    def sized(rows, values):
        rows = rows * scale
        size = np.linalg.norm(rows, axis=2)
        return rows / size[..., None], values / size

    rows, values = sized(left, start)
    kept, step = [], np.diff(x)
    for i, h in enumerate(step):
        here, mid, there = matrices[2 * i], matrices[2 * i + 1], matrices[2 * i + 2]
        c = -(eye + h / 6 * (here + 4 * mid @ (eye / 2 + h / 8 * here)))
        d = eye - h / 6 * (there + 4 * mid @ (eye / 2 - h / 8 * there))
        r = h / 6 * (sources[2 * i] + sources[2 * i + 2] + 4 * sources[2 * i + 1] + (mid @ (h / 2 * (sources[2 * i] - sources[2 * i + 2]))[..., None])[..., 0])
        c, d, r = c * scale / scale[:, None], d * scale / scale[:, None], r / scale
        turn = np.swapaxes(np.linalg.qr(np.concatenate([rows, c], axis=1), mode="complete")[0], 1, 2)
        folded, beyond = turn @ np.concatenate([rows, c], axis=1), turn @ np.concatenate([np.zeros_like(rows), d], axis=1)
        value = (turn @ np.concatenate([values, r], axis=1)[..., None])[..., 0]
        kept.append((folded[:, :STATES], beyond[:, :STATES], value[:, :STATES]))
        rows, values = beyond[:, STATES:], value[:, STATES:]
    last, given = sized(right, end)
    y = np.linalg.solve(np.concatenate([rows, last], axis=1), np.concatenate([values, given], axis=1)[..., None])[..., 0]
    out = np.zeros((count, n, STATES))
    out[:, -1] = y
    for i in range(n - 2, -1, -1):
        folded, beyond, value = kept[i]
        y = np.linalg.solve(folded, (value - (beyond @ y[..., None])[..., 0])[..., None])[..., 0]
        out[:, i] = y
    return out * scale


def bent_states(lap: BentLap, loads, yields: bool = False) -> BentStates:
    """The lap pulled by each of `loads` (N/m, all above zero). With `yields` the adhesive's shear stress stops at its strength."""
    load = np.atleast_1d(np.asarray(loads, dtype=float))
    if not np.all(np.isfinite(load)) or np.any(load <= 0):
        raise ValueError("The bending of a lap is worked for a pull: each load must be positive and finite")
    a, b, x = lap.load_in, lap.load_out, lap.stations()
    places = np.empty(2 * len(x) - 1)
    places[::2], places[1::2] = x, (x[1:] + x[:-1]) / 2
    stiff, across, most = lap.shear_stiffness, lap.peel_stiffness, lap.adhesive.strength if yields else math.inf
    arm_in, arm_out = (a.thickness_m + lap.adhesive.thickness_m) / 2, (b.thickness_m + lap.adhesive.thickness_m) / 2
    top, length = float(load.max()), lap.length_m
    (sheared, peeled), moment = lap.decay, top * lap.offset_m
    opened = moment * peeled**2 / across
    scale = np.array([top, top * sheared / stiff, lap.offset_m, lap.offset_m * sheared, moment, moment * peeled, opened, opened * peeled, moment])
    force = load[:, None] * (1 - places / length)
    opening, slip = np.zeros_like(force), np.zeros_like(force)
    settled = np.zeros(len(load), dtype=bool)
    found = np.zeros((len(load), len(x), STATES))
    for _ in range(SWEEPS):
        plastic = np.abs(slip) * stiff > most
        matrix, source = np.zeros((len(places), len(load), STATES, STATES)), np.zeros((len(places), len(load), STATES))
        grip, held = np.where(plastic, 0.0, stiff).T, np.where(plastic, np.sign(slip) * most, 0.0).T if yields else np.zeros(force.T.shape)
        lever_in, lever_out = (arm_in + opening / 2).T, (arm_out + opening / 2).T
        matrix[:, :, 0, 1], source[:, :, 0] = -grip, -held
        matrix[:, :, 1, 0], source[:, :, 1] = -(1 / a.stretch_n_per_m + 1 / b.stretch_n_per_m), load / b.stretch_n_per_m
        matrix[:, :, 1, 4], matrix[:, :, 1, 8] = arm_in / a.bend_n_m, arm_out / b.bend_n_m
        matrix[:, :, 2, 3] = matrix[:, :, 6, 7] = 1
        matrix[:, :, 3, 4], matrix[:, :, 7, 4], matrix[:, :, 7, 8] = 1 / a.bend_n_m, -1 / a.bend_n_m, 1 / b.bend_n_m
        matrix[:, :, 4, 5], matrix[:, :, 8, 5] = -1, 1
        matrix[:, :, 4, 3], matrix[:, :, 8, 3], matrix[:, :, 8, 7] = force.T, (load[:, None] - force).T, (load[:, None] - force).T
        matrix[:, :, 4, 1], source[:, :, 4] = grip * lever_in, held * lever_in
        matrix[:, :, 8, 1], source[:, :, 8] = grip * lever_out, held * lever_out
        matrix[:, :, 5, 6] = -across
        new = _solved(lap, x, load, matrix, source, scale)
        change = np.abs((new - found) / scale).max(axis=(1, 2))
        found = new
        # half way along an element the states follow the cubic the rule fits through its two ends
        full = np.empty((len(load), len(places), STATES))
        full[:, ::2] = found
        slope = np.einsum("plij,lpj->lpi", matrix[::2], found) + np.swapaxes(source[::2], 0, 1)
        full[:, 1::2] = (found[:, 1:] + found[:, :-1]) / 2 + np.diff(x)[None, :, None] / 8 * (slope[:, :-1] - slope[:, 1:])
        force, slip, opening = full[:, :, 0], full[:, :, 1], full[:, :, 6]
        settled = change < SETTLED
        if settled.all():
            break
    slip, opening, inner = found[:, :, 1], found[:, :, 6], found[:, :, 0]
    shear = np.clip(slip * stiff, -most, most)
    return BentStates(lap, load, x, shear, slip * stiff / lap.adhesive.shear_modulus_pa, opening * across, (found[:, :, 4], found[:, :, 8]), (inner, load[:, None] - inner), settled)


def _swept(lap: BentLap, loads: np.ndarray, yields: bool) -> BentStates:
    states = bent_states(lap, loads, yields)
    if not states.settled.all():
        raise ArithmeticError("The bending of the lap did not settle at every load")
    return states


def _between(low: float, high: float, below: float, above: float) -> float:
    """Where a share that grows as a power of the load between two loads reaches 1."""
    return low * (high / low) ** (math.log(1 / below) / math.log(above / below)) if below > 0 else low + (high - low) * (1 - below) / (above - below)


def loads_reaching(lap: BentLap, used: dict, tops: dict, yields: bool = False) -> dict:
    """For each name of `used` (of the states, what is used of a strength at each load), the least load (N/m) up to its `tops` at which it
    reaches 1, None where it does not. The loads are swept once for all from a thousandth of the least top up, and the pair a share reaches 1
    between is swept again for it alone."""
    if not used:
        return {}
    grid = np.unique(np.concatenate([np.geomspace(min(tops.values()) / 1000, max(tops.values()), LOADS), list(tops.values())]))
    first, out = _swept(lap, grid, yields), {}
    for name, share_of in used.items():
        loads, share = grid[grid <= tops[name]], share_of(first)[grid <= tops[name]]
        for _ in range(AGAIN):
            past = np.flatnonzero(share >= 1)
            if not len(past) or not past[0]:
                break
            i = past[0]
            within = np.linspace(loads[i - 1], loads[i], WITHIN + 2)
            inner = share_of(_swept(lap, within[1:-1], yields))
            loads, share = within, np.concatenate([share[i - 1:i], inner, share[i:i + 1]])
        past = np.flatnonzero(share >= 1)
        out[name] = None if not len(past) else float(loads[0] / share[0]) if not past[0] else _between(loads[past[0] - 1], loads[past[0]], share[past[0] - 1], share[past[0]])
    return out
