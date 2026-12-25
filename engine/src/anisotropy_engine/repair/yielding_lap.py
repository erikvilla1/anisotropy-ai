"""A stepped lap bond whose adhesive yields, worked by hand past its elastic limit to the load it fails at (ADR-0130 amendment 2).

The lap is `step_lap`'s: two adherends that only stretch, an adhesive that only shears, steps of one thickness and one modulus
each. The adhesive is elastic up to its shear strength and then holds it: its shear stress is G g up to the strain ge = tp / G and
stays tp until the strain ge + gp, where it parts (elastic and perfectly plastic, Hart-Smith, NASA CR-112235 and CR-112236, 1973).

With g the adhesive's shear strain, N the outer adherend's force and T the applied one, within a step

    eta dg/dx = N / So - (T - N) / Si,    dN/dx = t(g),    so    d2g/dx2 = lambda^2 t(g) / G

Where the adhesive is elastic the strain is a sum of cosh and sinh; where it has yielded it is a parabola. The strain's second
derivative has the strain's own sign, so within a step it is largest in size at the step's ends: a step yields from its ends inward,
and holds at most a yielded zone at its start, an elastic middle and a yielded zone at its end, or it has yielded all along. So a step
is known, zone lengths and all, from the strains at its two ends (`_Span`), and the lap from the strains at every step boundary, fixed
by one equation each: the outer adherend's force at the end of a step is the force at the start of the next.

Adherends that shear through their thickness (`Step.adherend_m_per_pa`) lag the adhesive by the same stress, so the slip between them
is the adhesive's and theirs. Past the yield the stress holds and their part holds with it, and only the adhesive's strain grows. With r
the lag over the adhesive's own flexibility, the slip over its value at the yield is h = (|g| / ge + r) / (1 + r) there, and h obeys the
equation above in the strain's place with the lambda of `step_constants`. A step is solved in h, and joined to the next in the
adhesive's own strain, which runs on from one step to the next.

After a temperature change (`Step.mismatch`) the outer adherend's share of the load has a part that no load brings, and the equations are
the same. The load is then raised from a bond strained by the temperature alone, which must leave it elastic: a bond that the temperature
has yielded gives some of that back where the load strains it the other way, which this does not follow.

The load is found for the largest strain, not the strain for the load: past its yield the load of a short lap stops rising while its
strain goes on. The largest strain is raised from the elastic limit to the strain wanted, the boundary that holds it found on the way.
The stress and the strain are those of a load that only rises: nothing is said of what is left when it is taken off. Not covered:
what `step_lap` leaves out but the adhesive's yielding, and an adherend that breaks first. SI throughout: m, Pa, N/m.
"""

import math
from dataclasses import dataclass

import numpy as np

from .step_lap import Adhesive, Step, StepLap, elastic_limit_load, step_constants, step_lap

RAISE = 1.6  # the largest strain is raised by at most this factor at a time, each solve starting from the one before
LEAST_RAISE = 1.001  # and by less where that is too far to be solved from there, down to this factor


def _core(a: float, b: float, e: float) -> tuple[float, float, float, float]:
    """The slopes at the two ends of an elastic length e with the values a and b there, and their slopes with e (all scaled: strain
    over the elastic strain, length times lambda)."""
    if a == b:
        t = math.tanh(e / 2)
        return -a * t, a * t, -a * (1 - t * t) / 2, a * (1 - t * t) / 2
    x = math.exp(-e)
    sink = -math.expm1(-2 * e)
    csch, coth = 2 * x / sink, (1 + x * x) / sink
    return b * csch - a * coth, b * coth - a * csch, csch * (a * csch - b * coth), csch * (a * coth - b * csch)


@dataclass(frozen=True)
class _Span:
    """One step from the scaled strains at its ends, `length` its length times lambda: the yielded lengths at its start and its end
    (`start`, `end`; the whole step is `start` where it has yielded all along) and the strain's slope at both."""

    a: float
    b: float
    length: float
    start: float
    end: float
    slope_a: float
    slope_b: float

    @property
    def core(self) -> float:
        return max(0.0, self.length - self.start - self.end)

    def tangent(self) -> tuple[float, float, float, float]:
        """How the end slopes move with the end strains: d slope_a / da, / db, d slope_b / da, / db. The yielded lengths carry the
        slope unchanged, the elastic middle as cosh and sinh do."""
        e = self.core
        if e <= 0:
            return -1 / self.length, 1 / self.length, -1 / self.length, 1 / self.length
        x = math.exp(-e)
        sink = -math.expm1(-2 * e)
        csch, coth = 2 * x / sink, (1 + x * x) / sink
        # the middle's ends: dA = da + start * m, dB = db - end * n, with m = csch dB - coth dA and n = coth dB - csch dA
        p, q = self.start, self.end
        m11, m12, m21, m22 = 1 + coth * p, csch * q, csch * p, 1 + coth * q
        det = m11 * m22 - m12 * m21
        ma, mb = (-coth * m22 + csch * m12) / det, (csch * m22 - coth * m12) / det
        na, nb = (-csch * m11 + coth * m21) / det, (coth * m11 - csch * m21) / det
        return ma, mb, na, nb

    def at(self, s: float) -> tuple[float, float]:
        """The scaled strain and its slope at s from the step's start (0 to `length`)."""
        if s <= self.start:
            sign = math.copysign(1.0, self.a)
            return self.a + self.slope_a * s + sign * s * s / 2, self.slope_a + sign * s
        back = self.length - s
        if back <= self.end:
            sign = math.copysign(1.0, self.b)
            return self.b - self.slope_b * back + sign * back * back / 2, self.slope_b - sign * back
        e, u, v = self.core, s - self.start, back - self.end
        a, b = max(-1.0, min(1.0, self.a)), max(-1.0, min(1.0, self.b))
        # a sinh(v) / sinh(e) + b sinh(u) / sinh(e), by decaying exponentials so a long step does not overflow
        sink = -math.expm1(-2 * e)
        ga, gb = math.exp(v - e) / sink, math.exp(u - e) / sink
        xa, xb = math.exp(-2 * v), math.exp(-2 * u)
        return a * ga * (1 - xa) + b * gb * (1 - xb), -a * ga * (1 + xa) + b * gb * (1 + xb)


def _span(a: float, b: float, length: float) -> _Span:
    """The step whose ends are strained a and b: the elastic length left between its yielded ends is the one root of the three lengths'
    sum, found by Newton steps kept inside a bracket."""
    top_a, top_b = max(0.0, abs(a) - 1), max(0.0, abs(b) - 1)
    ca, cb = max(-1.0, min(1.0, a)), max(-1.0, min(1.0, b))
    if not top_a and not top_b:
        slope_a, slope_b, _, _ = _core(ca, cb, length)
        return _Span(a, b, length, 0.0, 0.0, slope_a, slope_b)
    if abs(a) >= 1 and abs(b) >= 1 and (a > 0) == (b > 0) and math.sqrt(2 * top_a) + math.sqrt(2 * top_b) >= length:  # yielded all along
        sign = math.copysign(1.0, a)
        rise = (b - a) / length
        return _Span(a, b, length, length, 0.0, rise - sign * length / 2, rise + sign * length / 2)
    sa, sb = math.copysign(1.0, a), math.copysign(1.0, b)

    def ends(e: float) -> tuple[float, float, float, float, float]:
        m, n, dm, dn = _core(ca, cb, e)
        p = q = dp = dq = 0.0
        if top_a:
            root = math.sqrt(m * m + 2 * top_a)
            p = 2 * top_a / (root - sa * m) if sa * m < 0 else sa * m + root
            dp = sa * dm * (1 + sa * m / root)
        if top_b:
            root = math.sqrt(n * n + 2 * top_b)
            q = 2 * top_b / (root + sb * n) if sb * n > 0 else root - sb * n
            dq = -sb * dn * (1 - sb * n / root)
        return p, q, m, n, 1 + dp + dq

    low, high = 0.0, length
    e = length / 2
    for _ in range(200):
        p, q, m, n, slope = ends(e)
        off = p + q + e - length
        if off > 0:
            high = e
        else:
            low = e
        if abs(off) <= 4e-16 * length or high - low <= 1e-15 * length:
            break
        nexte = e - off / slope if slope > 0 else (low + high) / 2
        e = nexte if low < nexte < high else (low + high) / 2
    p, q, m, n, _ = ends(e)
    return _Span(a, b, length, p, q, m - sa * p if top_a else m, n + sb * q if top_b else n)


@dataclass(frozen=True)
class YieldingLap:
    """A stepped lap past its adhesive's yield, solved. It answers as `StepLap` does (`forces`, `starts`, `shear`, `outer_force`,
    `shear_at_ends`, `peak_shear`), with the adhesive's shear strain (`strain`) and the yielded lengths (`yielded`) besides."""

    steps: tuple[Step, ...]
    adhesive: Adhesive
    load_n_per_m: float
    strains: np.ndarray  # the adhesive's shear strain at the step boundaries over its elastic strain
    spans: tuple[_Span, ...]

    @property
    def starts(self) -> np.ndarray:
        return np.concatenate([[0.0], np.cumsum([step.length_m for step in self.steps])])

    def _place(self, k: int, x: float) -> tuple[float, float]:
        lam, _ = step_constants(self.steps[k], self.adhesive, self.load_n_per_m)
        span = self.spans[k]
        return span.at(min(span.length, max(0.0, lam * (x + self.steps[k].length_m / 2))))

    def strain(self, k: int, x: float) -> float:
        """The adhesive's shear strain in step k, at x from the step's middle."""
        slip, lag = self._place(k, x)[0], _lag(self.steps[k], self.adhesive)
        if lag and abs(slip) > 1:
            slip = math.copysign(1 + (abs(slip) - 1) * (1 + lag), slip)
        return slip * self.adhesive.elastic_strain

    def shear(self, k: int, x: float) -> float:
        """The adhesive's shear stress (Pa) there: elastic up to its strength, which it holds past its yield."""
        return max(-1.0, min(1.0, self._place(k, x)[0])) * self.adhesive.strength

    def outer_force(self, k: int, x: float) -> float:
        """The outer adherend's force per unit width (N/m) there."""
        lam, shared = step_constants(self.steps[k], self.adhesive, self.load_n_per_m)
        return shared + self.adhesive.strength / lam * self._place(k, x)[1]

    @property
    def forces(self) -> np.ndarray:
        inner = [self.outer_force(k, -self.steps[k].length_m / 2) for k in range(1, len(self.steps))]
        return np.array([0.0, *inner, self.steps[-1].end_share * self.load_n_per_m])

    @property
    def shear_at_ends(self) -> np.ndarray:
        return np.array([[self.shear(k, -step.length_m / 2), self.shear(k, step.length_m / 2)] for k, step in enumerate(self.steps)])

    @property
    def peak_place(self) -> tuple[int, str]:
        """The step (from 0) and its end where the adhesive is strained most, named as `StepLap.peak_shear` names it: the first of the
        places that reach the largest strain."""
        sizes = np.abs(self.strains)
        j = int(np.argmax(sizes >= sizes.max() * (1 - 1e-7)))
        return (0, "start") if j == 0 else (j - 1, "end")

    @property
    def peak_shear(self) -> tuple[float, int, str]:
        k, end = self.peak_place
        return float(self.shear_at_ends[k, 0 if end == "start" else 1]), k, end

    @property
    def peak_strain(self) -> float:
        """The adhesive's largest shear strain in size, signed."""
        return float(self.strains[int(np.argmax(np.abs(self.strains)))]) * self.adhesive.elastic_strain

    @property
    def yielded(self) -> list[tuple[float, float]]:
        """Where the adhesive has yielded: from and to, in m from the outer adherend's tip, the zones on the two sides of a step
        boundary joined where the strain keeps its sign across it, which it always does."""
        zones: list[list[float]] = []
        for k, (step, span) in enumerate(zip(self.steps, self.spans, strict=True)):
            lam, _ = step_constants(step, self.adhesive, self.load_n_per_m)
            start, stop = float(self.starts[k]), float(self.starts[k + 1])
            parts = [(start, stop)] if span.start >= span.length else \
                [(start, start + span.start / lam)] * (span.start > 0) + [(stop - span.end / lam, stop)] * (span.end > 0)
            for low, high in parts:
                if zones and low <= zones[-1][1] * (1 + 1e-12):
                    zones[-1][1] = high
                else:
                    zones.append([low, high])
        return [(low, high) for low, high in zones]


def _lag(step: Step, adhesive: Adhesive) -> float:
    """The adherends' shear through their thickness over the adhesive's own: r of the module's words."""
    return step.adherend_m_per_pa * adhesive.shear_modulus_pa / adhesive.thickness_m


def _slip(strain: float, lag: float) -> float:
    """The slip between the adherends over its value at the yield, from the adhesive's strain over its elastic one."""
    return strain if not lag or abs(strain) <= 1 else math.copysign(1 + (abs(strain) - 1) / (1 + lag), strain)


class _System:
    """The lap's equations in the scaled strains at its step boundaries and the load over the adhesive's strength (m)."""

    def __init__(self, steps: list[Step], adhesive: Adhesive):
        self.steps, self.adhesive = steps, adhesive
        lam, share = np.array([step_constants(step, adhesive, 1.0) for step in steps]).T
        self.rest = np.array([step_constants(step, adhesive, 0.0)[1] for step in steps]) / adhesive.strength  # what the temperature change alone brings
        self.share, self.weight = share - self.rest * adhesive.strength, 1 / lam  # the outer adherend's share of the load, and its force for one unit of slope
        self.lags = [_lag(step, adhesive) for step in steps]
        self.lengths = lam * np.array([step.length_m for step in steps])

    def residual(self, g: np.ndarray, load: float) -> tuple[np.ndarray, list[_Span]]:
        spans = [_span(_slip(float(g[k]), self.lags[k]), _slip(float(g[k + 1]), self.lags[k]), float(length)) for k, length in enumerate(self.lengths)]
        begin = self.rest + self.share * load + self.weight * np.array([span.slope_a for span in spans])
        finish = self.rest + self.share * load + self.weight * np.array([span.slope_b for span in spans])
        return np.concatenate([begin, [self.steps[-1].end_share * load]]) - np.concatenate([[0.0], finish]), spans

    def matrix(self, spans: list[_Span]) -> np.ndarray:
        """The residual's slopes with the boundary strains, and with the load in the last column."""
        m = len(spans)
        out = np.zeros((m + 1, m + 2))
        for k, span in enumerate(spans):
            aa, ab, ba, bb = (self.weight[k] * value for value in span.tangent())
            if self.lags[k]:  # the slopes with the adhesive's strain, of which the slip past the yield is a part
                da, db = (1 / (1 + self.lags[k]) if abs(value) > 1 else 1.0 for value in (span.a, span.b))
                aa, ab, ba, bb = aa * da, ab * db, ba * da, bb * db
            out[k, k] += aa
            out[k, k + 1] += ab
            out[k + 1, k] -= ba
            out[k + 1, k + 1] -= bb
            out[k, m + 1] += self.share[k]
            out[k + 1, m + 1] -= self.share[k]
        out[m, m + 1] += self.steps[-1].end_share
        return out

    def hold(self, g: np.ndarray, load: float, j: int, value: float) -> tuple[np.ndarray, float, list[_Span]]:
        """The strains and the load with boundary j strained `value`: Newton steps, each halved while it does not bring the equations
        nearer."""
        g = g * (value / g[j])
        load = load * 1.0
        off, spans = self.residual(g, load)
        scale = float(np.sum(self.lengths * self.weight))  # the load of the whole lap at its strength
        for _ in range(200):
            size = float(np.abs(off).max())
            if size <= 1e-13 * max(scale, abs(load)):
                break
            slopes = self.matrix(spans)
            free = [i for i in range(len(g)) if i != j] + [len(g)]
            move = np.linalg.solve(slopes[:, free], -off)
            part = 1.0
            while True:
                tried = g.copy()
                tried[free[:-1]] += part * move[:-1]
                to = load + part * float(move[-1])
                new, new_spans = self.residual(tried, to)
                if float(np.abs(new).max()) < size or part < 1e-9:
                    break
                part /= 2
            if part < 1e-9:  # no nearer: at the last bits, or it does not solve
                if size > 1e-9 * max(scale, abs(load)):
                    raise ValueError("The yielding lap could not be solved")
                break
            g, load, off, spans = tried, to, new, new_spans
        else:
            raise ValueError("The yielding lap could not be solved")
        return g, load, spans


def _solved(system: _System, g: np.ndarray, load: float, spans: list[_Span]) -> YieldingLap:
    return YieldingLap(tuple(system.steps), system.adhesive, load * system.adhesive.strength, g, tuple(spans))


def _raised(system: _System, lap: YieldingLap, strain: float) -> YieldingLap:
    """The lap with its largest strain raised to `strain` times the elastic one, from a lap solved below it."""
    g, load = lap.strains, lap.load_n_per_m / system.adhesive.strength
    now = float(np.abs(g).max())
    spans, by = list(lap.spans), RAISE
    while now < strain:
        aim, held = min(strain, now * by), (g, load, spans)
        try:
            for _ in range(len(g) + 1):  # the boundary that holds the largest strain may change as it rises
                j = int(np.argmax(np.abs(g)))
                g, load, spans = system.hold(g, load, j, math.copysign(aim, g[j]))
                if float(np.abs(g).max()) <= aim * (1 + 1e-12):
                    break
        except ValueError:  # too far from the lap before to be found from it: raised by less, from the same one
            (g, load, spans), by = held, math.sqrt(by)
            if by < LEAST_RAISE:
                raise
            continue
        now = aim
    return _solved(system, g, load, spans)


def _at_yield(steps: list[Step], adhesive: Adhesive, sign: float) -> tuple[_System, YieldingLap]:
    """The lap at its elastic limit, as the start of everything past it."""
    if any(step.layer_m_per_pa for step in steps):
        raise ValueError("A lap with a layer in series under its adhesive is not worked past the adhesive's yield")
    unit = step_lap(steps, adhesive, sign)
    limit = elastic_limit_load(unit) * sign
    if any(step.mismatch for step in steps):  # the stress is not in proportion to the load
        ends = step_lap(steps, adhesive, limit).shear_at_ends / adhesive.strength
    else:
        ends = unit.shear_at_ends * abs(limit) / adhesive.strength
    system = _System(list(steps), adhesive)
    g = np.concatenate([[ends[0, 0]], ends[:, 1]])
    g = g / np.abs(g).max()
    return system, _solved(system, g, limit / adhesive.strength, system.residual(g, limit / adhesive.strength)[1])


def strained_lap(steps: list[Step], adhesive: Adhesive, strain: float, sign: float = 1.0) -> StepLap | YieldingLap:
    """The lap at the load that brings its largest shear strain to `strain`: `step_lap`'s own answer up to the elastic strain, and past it the
    lap with its adhesive yielded, whatever plastic strain the adhesive is said to take. `sign` is 1 in tension and -1 in compression."""
    if isinstance(strain, bool) or not isinstance(strain, (int, float)) or not math.isfinite(strain) or strain <= 0:
        raise ValueError(f"The shear strain wanted must be a positive, finite number, got {strain!r}")
    way, over = math.copysign(1.0, sign), strain / adhesive.elastic_strain
    if over <= 1 and not any(step.mismatch for step in steps):
        return step_lap(steps, adhesive, way * over * elastic_limit_load(step_lap(steps, adhesive, way)))
    if over < 1:
        raise ValueError("After a temperature change the load is worked for a shear strain at the elastic limit or past it")
    system, lap = _at_yield(steps, adhesive, way)
    return _raised(system, lap, over)


def failure_lap(steps: list[Step], adhesive: Adhesive, sign: float = 1.0) -> YieldingLap:
    """The lap at the load its adhesive fails at: where its largest shear strain reaches the elastic strain and the plastic strain the
    adhesive can take beyond it (`Adhesive.plastic_strain`). `sign` is 1 in tension and -1 in compression. With no plastic strain it is
    the lap at its elastic limit."""
    system, lap = _at_yield(steps, adhesive, math.copysign(1.0, sign))
    return _raised(system, lap, 1 + adhesive.plastic_strain / adhesive.elastic_strain)


def yielding_lap(steps: list[Step], adhesive: Adhesive, load_n_per_m: float) -> StepLap | YieldingLap:
    """The lap under a load (N/m, tension positive): `step_lap`'s own answer up to the elastic limit, and past it the lap with its
    adhesive yielded where the load asks it. A load above the one the adhesive fails at has no answer and is refused."""
    elastic = step_lap(steps, adhesive, load_n_per_m)
    wanted = abs(load_n_per_m)
    if wanted <= elastic_limit_load(elastic):
        return elastic
    system, low = _at_yield(steps, adhesive, load_n_per_m)
    strain = 1 + adhesive.plastic_strain / adhesive.elastic_strain
    high = _raised(system, low, strain)
    if wanted > abs(high.load_n_per_m) * (1 + 1e-12):
        raise ValueError("The load is above the one the adhesive fails at, so the bond has no state under it")
    under, over = 1.0, strain
    f_under, f_over = abs(low.load_n_per_m) - wanted, abs(high.load_n_per_m) - wanted
    lap, side = high, 0
    for _ in range(200):  # the load rises with the largest strain: false position, kept from staying on one side
        if abs(f_over) <= 1e-13 * wanted:
            return lap
        middle = (under * f_over - over * f_under) / (f_over - f_under)
        if not under < middle < over:
            middle = (under + over) / 2
        lap = _raised(system, low, middle)
        found = abs(lap.load_n_per_m) - wanted
        if abs(found) <= 1e-13 * wanted or over - under <= 1e-14 * over:
            return lap
        if found < 0:
            under, f_under, low = middle, found, lap
            f_over = f_over / 2 if side < 0 else f_over
            side = -1
        else:
            over, f_over = middle, found
            f_under = f_under / 2 if side > 0 else f_under
            side = 1
    return lap
