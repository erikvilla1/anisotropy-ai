"""A bond along a taper worked by hand: a scarf, where two adherends thin against each other on a smooth slope (ADR-0243).

It is the lap of `step_lap`, two adherends that only stretch and an adhesive that only shears, with one difference: an adherend's
stiffness is not one value in each step but runs in a straight line from one end of a stretch to the other. A scarf is one such stretch
where each adherend has one modulus, the outer one (the patch) growing from a feather edge to its whole thickness while the inner one
(the laminate) thins to nothing, or one stretch for each ply where the plies are stated, so a stiff ply's end is seen where it lies.
A stretch may also be even, so a patch that ends in a scarf and runs on over what is left of the laminate is the same lap.

With u the displacements, s = u_o - u_i the slip, K the stiffnesses E t at x, m = (alpha_i - alpha_o) DT and t the shear stress,

    N_o = K_o u_o',    N_i = K_i (u_i' - m),    N_o' = t(s / eta) = -N_i',    N_o + N_i = T

t is G s / eta up to the adhesive's shear strength and holds it from there, elastic and perfectly plastic (Hart-Smith, NASA CR-112238,
1973, section 3.2, which works the case of an adhesive yielded all along). At a feather edge K and N both go to zero and the strain N / K
stays finite, so the equations have no closed form in general; they are solved by finite elements along the lap, quadratic in the
displacements and shortest at the ends of each stretch, where the shear stress changes fastest.

The load is found for the largest strain, as in `yielding_lap`: the loaded end is moved until the adhesive's largest strain is the one
wanted, and the load is what that takes. The strain follows the load and the temperature change together, as if both rose at once: where the
change alone has yielded the bond one way and the load strains it the other (`TaperLap.yielded_unloaded`), what the first leaves behind
is not followed.

Not covered: peel and bending, which a scarf in line has little of and a repair of one face's plies has more of; the adhesive's stress
through its thickness; the adherends' own shear; plies that part; and anything across the width. SI throughout: m, Pa, N/m.
"""

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import cached_property

import numpy as np

from .step_lap import Adhesive, _positive

GROWTH = 1.35  # each element at most this much longer than the one before it, away from a stretch's ends
FIRST = 0.25  # the first element at a stretch's end, over the length the shear stress changes in there
MOST = 12  # no element is longer than its stretch over this
ALIKE = 1e-7  # two values this near, as a share, are equal but for rounding, which differs from one processor to another
BALANCED = 1e-6  # the forces left over in a balanced lap, at most this much of what the bond carries
_POINTS = np.array([-math.sqrt(0.6), 0.0, math.sqrt(0.6)])
_WEIGHTS = np.array([5.0, 8.0, 5.0]) / 9.0
_SHAPE = np.stack([_POINTS * (_POINTS - 1) / 2, 1 - _POINTS**2, _POINTS * (_POINTS + 1) / 2], axis=1)  # a row a point
_SLOPE = np.stack([_POINTS - 0.5, -2 * _POINTS, _POINTS + 0.5], axis=1)


@dataclass(frozen=True)
class Stretch:
    """A length of the lap (m) in which each adherend's stiffness E t (N/m) runs in a straight line: (at its start, at its end). A
    stiffness may be zero at an end, a feather edge, and not at both. `mismatch` is the inner adherend's free strain less the outer's."""

    length_m: float
    outer: tuple[float, float]
    inner: tuple[float, float]
    mismatch: float = 0.0

    def __post_init__(self):
        _positive(self.length_m, "A stretch's length")
        for name, ends in (("outer", self.outer), ("inner", self.inner)):
            if len(ends) != 2 or any(isinstance(k, bool) or not math.isfinite(k) or k < 0 for k in ends) or max(ends) <= 0:
                raise ValueError(f"The {name} adherend's stiffness must be finite, not negative, and above zero at one end at least, got {ends!r}")
        if isinstance(self.mismatch, bool) or not math.isfinite(self.mismatch):
            raise ValueError(f"The thermal mismatch must be finite, got {self.mismatch!r}")


def scarf(length_m: float, outer_n_per_m: float, inner_n_per_m: float, mismatch: float = 0.0) -> list[Stretch]:
    """A plain scarf between two adherends of one modulus each: the outer one from nothing to all of it, the inner one the other way."""
    return [Stretch(length_m, (0.0, outer_n_per_m), (inner_n_per_m, 0.0), mismatch)]


def _divided(stretch: Stretch, flexibility: float) -> np.ndarray:
    """The ends of a stretch's elements from 0 to its length. At an end the shear stress changes over 1 / lambda, or at a feather edge
    over the length in which the thinning adherend's stiffness reaches the bond's own times that length."""
    length = stretch.length_m

    def first(at: int) -> float:
        scales = []
        for ends in (stretch.outer, stretch.inner):
            k, other = ends[at], ends[1 - at]
            scales.append(math.sqrt(k * flexibility) if k > 0 else other / length * flexibility)
        return min(FIRST * min(scales), length / MOST)

    sizes = [first(0), first(1)]
    left, right = [0.0], [length]
    while right[-1] - left[-1] > sizes[0] + sizes[1]:
        side = 0 if sizes[0] <= sizes[1] else 1
        if side == 0:
            left.append(left[-1] + sizes[0])
        else:
            right.append(right[-1] - sizes[1])
        sizes[side] = min(sizes[side] * GROWTH, length / MOST)
    middle = [(left[-1] + right[-1]) / 2] if right[-1] - left[-1] > min(sizes) else []
    if not middle and len(left) > 1 and right[-1] - left[-1] < 0.3 * sizes[0]:
        left.pop()
    return np.array(left + middle + right[::-1])


def _chain(diagonal: np.ndarray, beside: np.ndarray, right: np.ndarray) -> np.ndarray:
    """A row of 2 by 2 blocks solved: `diagonal` (n, 2, 2), `beside` (n - 1, 2, 2) the block of each row with the next one's unknowns, the
    whole symmetric, and `right` (n, 2, m). Every second row is worked out of its neighbours until one is left (cyclic reduction)."""
    n = len(diagonal)
    if n == 1:
        return np.linalg.solve(diagonal, right)
    odd = np.linalg.inv(diagonal[1::2])
    before, after = beside[0::2], beside[1::2]  # each odd row's block under the row before it, and with the row after it
    turned = before.swapaxes(1, 2)
    kept, rest = diagonal[0::2].copy(), right[0::2].copy()
    kept[: len(odd)] -= before @ odd @ turned
    rest[: len(odd)] -= before @ odd @ right[1::2]
    held = odd[: len(after)]
    kept[1 : len(after) + 1] -= after.swapaxes(1, 2) @ held @ after
    rest[1 : len(after) + 1] -= after.swapaxes(1, 2) @ held @ right[1::2][: len(after)]
    found = np.empty_like(right)
    found[0::2] = _chain(kept, -before[: len(after)] @ held @ after, rest)
    left = right[1::2] - turned @ found[0::2][: len(odd)]
    left[: len(after)] -= after @ found[2::2]
    found[1::2] = odd @ left
    return found


def first_largest(values: np.ndarray) -> int:
    """Where the largest value is, counted along the flat array: the first of those equal but for rounding."""
    most = np.max(values)
    return int(np.argmax(values >= most - ALIKE * abs(most)))


@dataclass(frozen=True)
class State:
    """The lap under a load (N/m, signed): the nodes' x (m) and the adhesive's shear strain there; and at points between them, x, the
    outer adherend's force (N/m) and the strains the forces give the outer and the inner adherend."""

    load_n_per_m: float
    x: np.ndarray
    strain: np.ndarray
    at: np.ndarray
    outer_force: np.ndarray
    outer_strain: np.ndarray
    inner_strain: np.ndarray
    end_m: float = 0.0  # how far the loaded end has moved against the other
    edges: np.ndarray | None = None  # each element's two ends, x (count, 2)
    outer_edge: np.ndarray | None = None  # and the strain the forces give the outer adherend there
    inner_edge: np.ndarray | None = None  # and the inner one

    @property
    def peak(self) -> tuple[float, float]:
        """The largest strain in size, signed, and its x: the first of equal ones."""
        sizes = np.abs(self.strain)
        k = first_largest(sizes)
        return math.copysign(float(sizes.max()), float(self.strain[k])), float(self.x[k])


class TaperLap:
    """A lap of stretches from the outer adherend's tip. `continues` where the inner adherend runs on at the lap's end and the end is a
    plane of symmetry, as a repair's middle is; otherwise the inner adherend ends there and the outer one carries everything."""

    def __init__(self, stretches: list[Stretch], adhesive: Adhesive, continues: bool = False):
        if not stretches:
            raise ValueError("A lap needs at least one stretch")
        self.stretches, self.adhesive, self.continues = list(stretches), adhesive, continues
        flexibility = adhesive.thickness_m / adhesive.shear_modulus_pa
        ends, owner, base = [np.array([0.0])], [], 0.0
        for k, stretch in enumerate(self.stretches):
            cut = _divided(stretch, flexibility)
            ends.append(base + cut[1:])
            owner += [k] * (len(cut) - 1)
            base += stretch.length_m
        edges = np.concatenate(ends)
        self.length_m, count = base, len(owner)
        self.x = np.empty(2 * count + 1)
        self.x[::2], self.x[1::2] = edges, (edges[1:] + edges[:-1]) / 2
        half = np.diff(edges) / 2
        self._nodes = 2 * np.arange(count)[:, None] + np.arange(3)
        starts = np.concatenate([[0.0], np.cumsum([s.length_m for s in self.stretches])])[:-1][owner]
        lengths = np.array([s.length_m for s in self.stretches])[owner]
        self._at = edges[:-1, None] + half[:, None] * (1 + _POINTS)
        share = (self._at - starts[:, None]) / lengths[:, None]
        table = lambda side: np.array([getattr(s, side) for s in self.stretches])[owner]  # noqa: E731
        self._ko, self._ki = (v[:, :1] * (1 - share) + v[:, 1:] * share for v in (table("outer"), table("inner")))
        self._m = np.array([s.mismatch for s in self.stretches])[owner][:, None]
        self.owner = np.array(owner)  # each element's stretch
        self._edges = np.stack([edges[:-1], edges[1:]], axis=1)
        along = (self._edges - starts[:, None]) / lengths[:, None]
        self._edge_k = tuple(v[:, :1] * (1 - along) + v[:, 1:] * along for v in (table("outer"), table("inner")))
        self._edge_rise = tuple((v[:, 1:] - v[:, :1]) / lengths[:, None] for v in (table("outer"), table("inner")))
        self._b = _SLOPE[None, :, :] / half[:, None, None]
        self._w = _WEIGHTS[None, :] * half[:, None]
        n = len(self.x)
        self._n = n
        self._dofs = (2 * self._nodes[:, :, None] + np.arange(2)).reshape(count, 6)  # an element's unknowns: outer then inner at its three nodes
        # The unknowns in the order outer then inner at each node, less those held: the outer adherend's end, and with symmetry the inner's.
        held = [2 * n - 2] + ([2 * n - 1] if continues else [])
        self._free = np.setdiff1d(np.arange(2 * n), held)
        self._pull = np.zeros(2 * n)
        self._pull[1] = -1.0
        stretch = np.zeros((count, 6, 6))  # each element's part of the adherends' stiffness
        warm = np.zeros(2 * n)
        for side, stiff in ((0, self._ko), (1, self._ki)):
            stretch[:, side::2, side::2] = np.einsum("eg,egi,egj->eij", stiff * self._w, self._b, self._b)
        np.add.at(warm, 2 * self._nodes + 1, np.einsum("eg,egi->ei", self._ki * self._m * self._w, self._b))
        self._stretch, self._warm = stretch, warm

    # The adhesive's part of the equations.

    def _bond(self, slip: np.ndarray, elastic: bool) -> tuple[np.ndarray, np.ndarray]:
        eta, g = self.adhesive.thickness_m, self.adhesive.shear_modulus_pa
        inside = slip[self._nodes] @ _SHAPE.T
        stress, slope = g / eta * inside, np.full_like(inside, g / eta)
        if not elastic:
            top = self.adhesive.strength
            past = np.abs(stress) > top
            stress, slope = np.where(past, np.sign(stress) * top, stress), np.where(past, 0.0, slope)
        return stress, slope

    def _system(self, u: np.ndarray, elastic: bool) -> tuple[np.ndarray, np.ndarray]:
        """The forces out of balance with no load applied, and each element's part of their slope with the displacements."""
        stress, slope = self._bond(u[::2] - u[1::2], elastic)
        out = -self._warm
        np.add.at(out, self._dofs, np.einsum("eij,ej->ei", self._stretch, u[self._dofs]))
        part = np.einsum("eg,gi->ei", stress * self._w, _SHAPE)
        np.add.at(out, 2 * self._nodes, part)
        np.add.at(out, 2 * self._nodes + 1, -part)
        block = np.einsum("eg,gi,gj->eij", slope * self._w, _SHAPE, _SHAPE)
        tangent = self._stretch.copy()
        for a, row in ((1, 0), (-1, 1)):
            for b, column in ((1, 0), (-1, 1)):
                tangent[:, row::2, column::2] += a * b * block
        return out, tangent

    def _solved(self, tangent: np.ndarray, right: np.ndarray, free: np.ndarray) -> np.ndarray:
        """The displacements (2n, m) that take the forces `right` (2n, m), those not in `free` held at zero: each element's middle node is
        worked out first, which leaves the elements' ends in a row, each beside the next."""
        ends, middle, count = [0, 1, 4, 5], [2, 3], len(tangent)
        cross, inner = tangent[:, ends][:, :, middle], np.linalg.inv(tangent[:, middle][:, :, middle])
        force = right.reshape(self._n, 2, -1)
        left = tangent[:, ends][:, :, ends] - cross @ inner @ cross.swapaxes(1, 2)
        passed = cross @ inner @ force[1::2]
        diagonal, sums = np.zeros((count + 1, 2, 2)), force[0::2].copy()
        diagonal[:-1] += left[:, :2, :2]
        diagonal[1:] += left[:, 2:, 2:]
        sums[:-1] -= passed[:, :2]
        sums[1:] -= passed[:, 2:]
        beside = left[:, :2, 2:].copy()
        for dof in np.setdiff1d(np.arange(2 * self._n), free):  # held ones lie at the elements' ends
            node, side = dof // 4, dof % 2
            diagonal[node, side, :] = diagonal[node, :, side] = 0.0
            diagonal[node, side, side] = 1.0
            sums[node, side] = 0.0
            if node < count:
                beside[node, side, :] = 0.0
            if node:
                beside[node - 1, :, side] = 0.0
        found = np.empty_like(force)
        found[0::2] = _chain(diagonal, beside, sums)
        around = np.concatenate([found[0:-1:2], found[2::2]], axis=1)
        found[1::2] = inner @ (force[1::2] - cross.swapaxes(1, 2) @ around)
        return found.reshape(right.shape)

    @cached_property
    def _elastic(self) -> tuple[np.ndarray, np.ndarray]:
        """The displacements of the temperature change alone and of a unit load alone, the adhesive elastic."""
        _, tangent = self._system(np.zeros(2 * self._n), True)
        found = self._solved(tangent, np.stack([self._warm, self._pull], axis=1), self._free)
        return found[:, 0], found[:, 1]

    def _strain(self, u: np.ndarray) -> np.ndarray:
        return (u[::2] - u[1::2]) / self.adhesive.thickness_m

    def _edge_strains(self, u: np.ndarray, load: float, elastic: bool) -> tuple[np.ndarray, np.ndarray]:
        """The strain the forces give each adherend at both ends of every element. An adherend's force there is the bond's, summed from the
        lap's end where that adherend carries nothing, over its stiffness; where its edge is a feather, the shear stress over the rate its
        stiffness grows at, which is what the two come to."""
        stress, _ = self._bond(u[::2] - u[1::2], elastic)
        passed = np.concatenate([[0.0], np.cumsum(np.einsum("eg,eg->e", stress, self._w))])
        rest = load - passed if self.continues else passed[-1] - passed
        slip = (u[::2] - u[1::2])[::2] * self.adhesive.shear_modulus_pa / self.adhesive.thickness_m
        shear = slip if elastic else np.clip(slip, -self.adhesive.strength, self.adhesive.strength)
        at = lambda ends: np.stack([ends[:-1], ends[1:]], axis=1)  # noqa: E731
        out = []
        for force, way, k, rise in ((at(passed), 1.0, self._edge_k[0], self._edge_rise[0]), (at(rest), -1.0, self._edge_k[1], self._edge_rise[1])):
            feather = k <= 1e-12 * np.max(k)
            with np.errstate(divide="ignore", invalid="ignore"):
                out.append(np.where(feather, way * at(shear) / rise, force / np.where(feather, 1.0, k)))
        return out[0], out[1]

    def _state(self, u: np.ndarray, load: float, elastic: bool = False) -> State:
        slope = lambda side: np.einsum("egi,ei->eg", self._b, u[2 * self._nodes + side])  # noqa: E731
        outer, inner = slope(0), slope(1) - self._m
        return State(load, self.x, self._strain(u), self._at.ravel(), (self._ko * outer).ravel(), outer.ravel(), inner.ravel(), -float(u[1]),
                     self._edges, *self._edge_strains(u, load, elastic))

    def elastic(self, load_n_per_m: float) -> State:
        """The lap under a load, its adhesive elastic whatever its strength."""
        still, unit = self._elastic
        return self._state(still + load_n_per_m * unit, load_n_per_m, True)

    def _reach(self, strain: float, sign: float) -> tuple[float, int, float]:
        """The least load of a sign that brings a node to a strain with the adhesive elastic: the load, the node and the strain's sign."""
        still, unit = (self._strain(u) for u in self._elastic)
        if np.max(np.abs(still)) >= strain:
            k = int(np.argmax(np.abs(still)))
            return 0.0, k, float(np.sign(still[k]))
        rate = unit * sign
        way = np.where(rate >= 0, 1.0, -1.0)
        with np.errstate(divide="ignore"):
            loads = (strain - way * still) / np.abs(rate)
        k = int(np.argmin(loads))
        return sign * float(loads[k]), k, float(way[k])

    def elastic_limit(self, sign: float = 1.0) -> float:
        """The load (N/m, signed) at which the adhesive first reaches its strength; 0 where the temperature change alone brings it there."""
        return self._reach(self.adhesive.elastic_strain, sign)[0]

    def _settled(self, u: np.ndarray, free: np.ndarray) -> np.ndarray:
        """The displacements that balance the lap, the ones not in `free` held as they come. The energy is convex, so along each of Newton's
        steps its slope only rises, and the step is cut where the slope comes to zero. A state is returned only once the forces left over,
        summed along the lap, are nothing beside those the bond carries; one that cannot be brought there is refused."""
        u = u.copy()
        out, tangent = self._system(u, False)
        for _ in range(200):
            balance = np.zeros_like(out)
            balance[free] = out[free]
            tangent[:, range(6), range(6)] *= 1 + 1e-13
            move = self._solved(tangent, balance[:, None], free)[:, 0]
            gain = float(move @ balance)  # how fast the energy falls at the start of the step
            if float(np.sum(np.abs(balance))) <= BALANCED * self._carried(u):
                return u - move if self._left(u - move, free) <= self._left(u, free) else u
            low, high, part = 0.0, 1.0, 1.0
            below, above = gain, 0.0
            for _ in range(60):  # the slope at the whole step, then between: zero, or small beside the start's
                tried = u - part * move
                out, tangent = self._system(tried, False)
                now = float(move[free] @ out[free])
                if (part == 1.0 and now >= 0) or abs(now) <= 0.1 * gain:
                    break
                if now > 0:
                    low, below = part, now
                else:
                    high, above = part, now
                part = low + (high - low) * min(max(below / (below - above), 0.1), 0.9)
            u = tried
        raise ValueError("The bond's yielding could not be followed to this load")

    def _left(self, u: np.ndarray, free: np.ndarray) -> float:
        """The forces out of balance (N/m), their sizes summed along the lap."""
        return float(np.sum(np.abs(self._system(u, False)[0][free])))

    def _carried(self, u: np.ndarray) -> float:
        """What the bond carries (N/m), the sizes of its shear stress summed along the lap."""
        return float(np.sum(np.abs(self._bond(u[::2] - u[1::2], False)[0]) * self._w))

    def _pulled(self, u: np.ndarray, end: float) -> tuple[np.ndarray, float]:
        """The lap with its loaded end moved by `end` (m) from u, and the load that takes."""
        u = u.copy()
        u[1] = -end
        u = self._settled(u, self._free[self._free != 1])
        return u, -float(self._system(u, False)[0][1])

    def at_strain(self, strain: float, sign: float = 1.0) -> State:
        """The lap at the load of a sign that brings the adhesive's largest strain to `strain`. Where the temperature change alone
        strains it further, the lap under no load."""
        limit = self.adhesive.elastic_strain
        load, _, _ = self._reach(min(strain, limit), sign)
        still, unit = self._elastic
        if strain <= limit and load:
            return self.elastic(load)
        if abs(self.unloaded.peak[0]) >= strain:
            return self.unloaded
        u = still + load * unit if load else self._rest
        largest = lambda v: float(np.max(np.abs(self._strain(v))))  # noqa: E731
        low, below = -u[1], largest(u) - strain
        move = sign * max(abs(unit[1] * (load or self.adhesive.strength * self.length_m)), limit * self.adhesive.thickness_m)
        for _ in range(200):  # out until the strain is passed
            tried, load = self._pulled(u, low + move)
            above = largest(tried) - strain
            if above >= 0:
                break
            u, low, below, move = tried, low + move, above, 2 * move
        tried, load = self._closed(lambda v, load: largest(v) - strain, u, low, below, tried, load, low + move, above, 1e-9 * strain)
        return self._state(tried, load)

    def reaches(self, measure: Callable[[State], float], last: State) -> State | None:
        """The lap at the least load, on the way from no load to the state `last`, at which `measure` comes up to zero; None where it is
        still below zero at `last`. The measure is one that grows with the load once it grows, as an adherend's largest strain over what it
        takes does."""
        value = lambda u, load: measure(self._state(u, load))  # noqa: E731
        below, above = measure(self.unloaded), measure(last)
        if below >= 0:
            return self.unloaded
        if above < 0:
            return None
        low, high = self.unloaded.end_m, last.end_m
        u, load = self._pulled(self._rest, high)
        return self._state(*self._closed(value, self._rest, low, below, u, load, high, above, 1e-9))

    def _closed(self, value, u, low, below, tried, load, high, above, enough) -> tuple[np.ndarray, float]:
        """The displacements and the load where `value` is zero, between the loaded end at `low` (u, `below` zero) and at `high` (`tried`,
        not below it): the secant, its idle end's weight halved (Illinois)."""
        side = 0
        while abs(high - low) > 1e-13 * max(abs(high), abs(low)):
            middle = high - above * (high - low) / (above - below)
            tried, load = self._pulled(u, middle)
            now = value(tried, load)
            if abs(now) <= enough:
                break
            if now < 0:
                u, low, below = tried, middle, now
                above, side = (above / 2 if side == -1 else above), -1
            else:
                high, above = middle, now
                below, side = (below / 2 if side == 1 else below), 1
        return tried, load

    def at_load(self, load_n_per_m: float) -> State:
        """The lap under a load, its adhesive yielded where the load strains it past its elastic limit. A load over the one the adhesive
        fails at is refused: nothing carries it."""
        sign = 1.0 if load_n_per_m >= 0 else -1.0
        elastic = self.elastic(load_n_per_m)
        if abs(elastic.peak[0]) <= self.adhesive.elastic_strain:
            return elastic
        if load_n_per_m == 0:
            return self.unloaded
        failed = self.failure(sign)
        if abs(load_n_per_m) > abs(failed.load_n_per_m) * (1 + 1e-9):
            raise ValueError("The adhesive fails below this load")
        low, high = -self._rest[1], failed.end_m
        u = self._rest
        for _ in range(200):
            middle = (low + high) / 2
            u, load = self._pulled(u, middle)
            if abs(load - load_n_per_m) <= 1e-9 * abs(load_n_per_m) or abs(high - low) <= 1e-13 * abs(high):
                break
            low, high = (middle, high) if sign * (load - load_n_per_m) < 0 else (low, middle)
        return self._state(u, load)

    @cached_property
    def _rest(self) -> np.ndarray:
        still = self._elastic[0]
        return still if np.max(np.abs(self._strain(still))) <= self.adhesive.elastic_strain else self._settled(still, self._free)

    @cached_property
    def unloaded(self) -> State:
        """The lap after the temperature change with no load on it."""
        return self._state(self._rest, 0.0)

    @property
    def yielded_unloaded(self) -> bool:
        """Whether the temperature change alone has yielded the adhesive."""
        return abs(self.unloaded.peak[0]) > self.adhesive.elastic_strain

    def failure(self, sign: float = 1.0) -> State:
        """The lap at the load the adhesive fails at, its largest strain the elastic one and its plastic strain together."""
        return self.at_strain(self.adhesive.elastic_strain + self.adhesive.plastic_strain, sign)
