"""The rows round an open-hole coupon's hole, refined until the answer settles (ADR-0030 amendment 13).

A hole's peak is read at its edge (ADR-0085 amendment 2), and how closely depends on how sharp the laminate's peak is: the default rows
(64 nodes and 12 rings at 2 mm, amendment 10) read a quasi-isotropic laminate's factor about 0.8 % high and a [0/90]2s one 7 % high.
So no fixed count of rows is right for every laminate. The coupon is solved by our kernel alone with its rows as built, then with
every row `RATIO` times as many (nodes round the hole and rings, the rings' growth eased so the rings keep their span), and so on.
From the last three answers the error left in the last is estimated by the grid convergence index (Richardson's extrapolation with the
order the series itself shows, for the uneven steps whole rows make, held to the elements' own and times a factor of safety, by a rule
of the form reported for Roache's grid convergence index, `order_and_safety`): the answer has settled when the three move one way, the steps shrinking as the mesh does, and the estimate is
under `SETTLED` of the last.
The run then uses the last rows.

Where the next rows would pass the kernel's element limit before the answer settles, the study solves the series of three that ends
at the largest rows that fit, the finest mesh the limit allows; if that has not settled either, the answer is not known from this mesh
and the series is shown, never its last value as the answer. Nothing here judges a laminate by its peak: the series decides.

With no failure criterion (none chosen, or strengths that allow none) the run has no factor, and its stresses beside the hole are read
on the rows as built just as low (amendment 14). The study then settles the peak stress at the hole instead (`fields.hole_edge_stress`:
the laminate's stress along the hole's edge, read where the strength check reads it), by the same series, estimate and mark, and says
so (`on`): what settled is that stress, not a strength.

The series refines the rows only; it holds the ringed square's extent and the plate's elements beyond it as built, so its estimate
cannot see an error they make (amendment 15). Where the elements beyond the ring are large against the hole, the stress there is read
coarsely and the answer settles on a value as much as 2 % from the closed form while the estimate says under 0.5 %. So an answer that
settled is checked once more: the settled rows solved again with the ring `RING_STEP` times as wide (its nodes, rings and first ring
kept, the rings' growth raised to reach the wider square), within the plate. Where the answer moves by no more than `SETTLED`, it
stands; where it moves more, the study begins again from the rows as built on the wider ring, and checks that ring in turn, at most
`RING_CHECKS` times. A ring that reaches the plate's side (it could widen by less than `RING_ROOM`) has nothing beyond it to check. An answer the ring still moves after the
last check, or whose wider ring would pass the element limit, is not known from this mesh.
"""

from __future__ import annotations

import math
import tempfile
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .abaqus_reader import read_deck
from .femodel import build_model
from .fields import answer_edges, hole_edge_stress, verdict_factor
from .recovery import deck_f12_star, element_ply_states, strength_ratios
from .mesher import hole_centre
from .spec import MOST_ELEMENTS, CouponSpec, element_estimate
from .units import deck_units_of, from_si
from .write_abaqus import write_abaqus

RATIO = 1.5  # each step of the series: the rows times this, to the nearest whole rows
SETTLED = 0.005  # the estimated error left at which the answer has settled, as a fraction of the last answer
FORMAL_ORDER = 2.0  # the order the answer read at the hole's edge closes at as the rows shrink: the strain at a bilinear element's centre
# is second order on the O-grid's even rows, and carried to the edge by a quadratic (ADR-0085 amendment 2); the highest an estimate takes
HOLE_EDGE = "hole edge"  # the answer, or with no criterion the peak stress, read at a hole's edge: a coupon's (amendment 13) or a part's
# The order each quantity a study settles closes at in theory, stated in this one place (ADR-0030 amendment 16). A quantity not named here
# has none, and its estimate always takes the unsure branch of `order_and_safety`, until someone shows its order and names it here.
FORMAL_ORDERS: dict[str, float] = {
    HOLE_EDGE: FORMAL_ORDER,
    "nose deflection": 2.0,  # a bending coupon's deflection under its nose: a bilinear element's displacement (amendment 16)
    "nose force": 2.0,  # the force a bending coupon's nose moved by a set travel carries: those displacements' reactions (amendment 16)
    "plate deflection": 2.0,  # a plate's largest deflection, a node's: shows 1.95 to 1.99 on made-up plates whose stress is regular (amendment 17)
    # a part's mesh study (ADR-0189) follows these two; both keep the order 2 every study took before amendment 16, which the part's
    # study has not shown for its own elements: its test for a singular point watches the ratio where the order does not hold
    "part lowest strength ratio": FORMAL_ORDER,
    "part largest displacement": FORMAL_ORDER,
    "part displacement at a point": FORMAL_ORDER,  # a point read's displacement in that study (ADR-0189 amendment 2), a node's as the largest
    # is; a point read's stress ("part stress at a point") is left out: no order has been shown for it on a part's mesh, so it takes
    # SAFETY_UNSURE, and `oscillating` where its last step turns back (ADR-0182 amendment 16)
    "part lowest buckling factor": 2.0,  # an eigenvalue: its error is the square of its mode's in the energy norm, which a bilinear
    # element closes at order 1 (Strang and Fix); 2.02 on the finest three of five published flat panels, 1.5 to 1.8 on coarser ones
    # (ADR-0202 amendment 4)
}
ORDER_AGREES = 0.1  # the order a series shows agrees with the formal order when within this share of it
SAFETY = 1.25  # then the estimate is the grid convergence index with the formal order and this factor of safety; otherwise
SAFETY_UNSURE = 3.0  # with this factor, and the order the series shows held between LEAST_ORDER and the formal order: the form reported
LEAST_ORDER = 0.5  # for Roache's index, the window and the floor our reading of a secondary account, not yet checked against the source
# (ADR-0030 amendment 13). It stands on the amendment's regression cases and the watch row. It replaces a factor of 1.5 measured on them:
# a ninth, a part's free mesh, showed an order of 5.3 on a lucky step and "settled" 2.7 % from the closed form, and with the order held
# to 2 the [0/15/0/-15]s coupon's estimate fell under its own error
OSCILLATES = -1.0  # a quantity with no formal order whose last step turns back and is shorter than the one before (OSCILLATES < ratio < 0)
# closes by oscillating, and its error left is the range of its last three times SAFETY_UNSURE (`oscillating`, amendment 16)
TURNS_FROM = 4  # the fewest answers such a series must have before it may say settled: three cannot show where an oscillation turns
STILL = 1e-9  # a step below this fraction of the answer is no step: the answer does not depend on the hole's rows there
FEWEST_NODES = 8  # the fewest nodes round a hole the spec takes; a series never goes below them
ORDER_ITERATIONS = 200  # the most steps of the fixed point that finds the order a series shows
ORDER_LOWEST, ORDER_HIGHEST, ORDER_GRID = 0.05, 20.0, 400  # where an order is looked for by halving when the fixed point does not settle
FINEST_STEPS = 400  # how finely the largest rows that fit are searched: the factor in steps of 1/FINEST_STEPS of the rows as built
RING_STEP = 2.0  # the ring check (amendment 15): the ringed square's half-side, in hole radii, times this, within the plate
RING_CHECKS = 3  # the most times a study widens its ring and begins again: from the default 2 radii to 16
RING_ROOM = 1.25  # a ring the plate lets widen by less than this factor reaches its side: no elements of the plate's are left to check


def rows(spec: CouponSpec) -> dict[str, Any]:
    """The hole's rows of a spec, as the series lists them: nodes round the hole, rings, and the elements of the whole model."""
    hole = spec.mesh.hole
    return {"nodes": int(hole.circumferential), "rings": int(hole.radial_layers), "elements": int(element_estimate(spec))}


def widest_ring(spec: CouponSpec) -> float:
    """The widest ring, in hole radii, the plate leaves room for: the ringed square's half-side one element size inside the plate's
    sides and short of the grips' tabs, so a row of the plate's own elements stays beyond it."""
    g = spec.geometry
    cx, cy = hole_centre(g.width, g.length)
    return (min(cx, cy - (g.tab_length or 0.0)) - spec.mesh.element_size) / (g.hole_diameter / 2)


def with_ring(spec: CouponSpec, ring: float) -> CouponSpec:
    """The spec with its ringed square `ring` hole radii wide, its hole's rows kept: the same nodes round the hole and rings, the first
    ring as thick (along the axes through the hole, where the rings span the square's half-side less the radius), the rings' growth
    raised so they reach the wider square. A ring no wider than built leaves the spec as it is."""
    hole = spec.mesh.hole
    if ring <= hole.ring_ratio:
        return spec
    n, g = int(hole.radial_layers), float(hole.growth)
    reach = lambda q: n if q == 1.0 else (q**n - 1.0) / (q - 1.0)  # noqa: E731  the rings' span over the first ring's thickness
    wanted = reach(g) * (ring - 1.0) / (hole.ring_ratio - 1.0)
    low, high = g, max(2.0 * g, 2.0)
    while reach(high) < wanted:
        high *= 2.0
    for _ in range(200):
        middle = (low + high) / 2.0
        low, high = (middle, high) if reach(middle) < wanted else (low, middle)
    changed = hole.model_copy(update={"ring_ratio": float(f"{ring:.8g}"), "growth": float(f"{high:.8g}")})
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"hole": changed})})


def on_rows(spec: CouponSpec, chosen: dict[str, Any]) -> CouponSpec:
    """The spec on the rows a series chose (nodes round the hole, rings and their growth), on its own ring."""
    changed = spec.mesh.hole.model_copy(update={"circumferential": int(chosen["nodes"]), "radial_layers": int(chosen["rings"]),
                                                "growth": float(chosen["growth"])})
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"hole": changed})})


def scaled(spec: CouponSpec, factor: float) -> CouponSpec | None:
    """The spec with its hole's rows `factor` times as many: the nodes round the hole to the nearest count whose quarter is odd or even as
    the rows as built have it, the rings to the nearest whole number, and the rings' growth g to g^(rings as built / rings), so the rings keep their span and grading. The rows as
    built for a factor of 1. None where that leaves fewer than `FEWEST_NODES` nodes or no ring."""
    hole = spec.mesh.hole
    if factor == 1.0:
        return spec
    quarter = hole.circumferential // 4  # nodes per quarter of the hole, kept odd or even as built: odd puts an element's side, even a node,
    odd = quarter % 2  # on each axis through the hole, where the peak is read, so a series that mixed them would read two ways
    nodes = 4 * (2 * round((quarter * factor - odd) / 2) + odd)
    rings = round(hole.radial_layers * factor)
    if nodes < FEWEST_NODES or rings < 1:
        return None
    growth = float(f"{hole.growth ** (hole.radial_layers / rings):.8g}")
    changed = hole.model_copy(update={"circumferential": int(nodes), "radial_layers": int(rings), "growth": growth})
    return spec.model_copy(update={"mesh": spec.mesh.model_copy(update={"hole": changed})})


def fits(spec: CouponSpec | None, most: int) -> bool:
    return spec is not None and element_estimate(spec) <= most


def finest_factor(spec: CouponSpec, most: int) -> float | None:
    """The largest factor on the rows as built whose rows keep the model within `most` elements, searched in steps of
    1/`FINEST_STEPS`; None when even the rows as built do not fit."""
    if not fits(spec, most):
        return None
    low, high = FINEST_STEPS, 2 * FINEST_STEPS
    while fits(scaled(spec, high / FINEST_STEPS), most):
        low, high = high, 2 * high
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(scaled(spec, middle / FINEST_STEPS), most) else (low, middle)
    return low / FINEST_STEPS


def size(nodes: int, rings: int) -> float:
    """The representative size of the hole's rows: one over the square root of the elements round the hole (nodes round it times rings),
    as a two-dimensional study measures a mesh by its cells (Celik et al. 2008)."""
    return 1.0 / math.sqrt(nodes * rings)


def estimate(answers: list[float], sizes: list[float] | None = None, *, quantity: str) -> dict[str, Any] | None:
    """The estimate of the error left in the last of the last three answers, by the grid convergence index of Celik et al. (2008), which
    allows the uneven steps that whole rows make: with the sizes h1 > h2 > h3 of the three meshes (`size`; steps of `RATIO` when not
    given), the steps d1 = a2 - a1 and d2 = a3 - a2 and the refinement ratios r32 = h1 / h2 and r21 = h2 / h3, the order p the series
    shows solves p = |ln|d1 / d2| + ln((r21^p - 1) / (r32^p - 1))| / ln r21, and the error left is Fs |d2| / (r21^q - 1) as a fraction of
    |a3|, with the order q and the factor of safety Fs that `order_and_safety` takes from p (`order` is p, `order_used` q, `safety` Fs). `monotone` when the three
    move one way and the order is positive (the steps shrink as the mesh does), the only case the estimate holds for. Two steps of no
    size (below `STILL`) are a settled answer: the hole's rows do not move it. `quantity` names what the answers are, and so the order
    it closes at in theory (`FORMAL_ORDERS`; none for a quantity it does not name, ADR-0030 amendment 16). A quantity with none whose
    last step turns back is estimated by `oscillating` instead. None for fewer than three answers."""
    if len(answers) < 3:
        return None
    a1, a2, a3 = answers[-3:]
    h1, h2, h3 = (sizes or [RATIO ** -k for k in range(len(answers))])[-3:]
    scale = abs(a3) or 1.0
    d1, d2 = a2 - a1, a3 - a2
    if abs(d1) <= STILL * scale and abs(d2) <= STILL * scale:
        return {"ratio": 0.0, "order": None, "left": 0.0, "monotone": True}
    if abs(d1) <= STILL * scale:
        return {"ratio": None, "order": None, "left": None, "monotone": False}  # a still step, then a moving one
    ratio = d2 / d1
    if abs(d2) <= STILL * scale:
        return {"ratio": float(ratio), "order": None, "left": 0.0, "monotone": True}  # the last step is no step: nothing is left to move
    if ratio < 0.0 and FORMAL_ORDERS.get(quantity) is None:
        return oscillating([a1, a2, a3], ratio, scale, len(answers))
    order = observed_order(d1, d2, h1 / h2, h2 / h3) if ratio > 0.0 else None
    if order is None:
        return {"ratio": float(ratio), "order": None, "left": None, "monotone": False}
    used, safety = order_and_safety(order, FORMAL_ORDERS.get(quantity))
    left = safety * abs(d2) / ((h2 / h3) ** used - 1.0) / scale
    return {"ratio": float(ratio), "order": float(order), "order_used": float(used), "safety": float(safety), "left": float(left),
            "monotone": True}


def oscillating(three: list[float], ratio: float, scale: float, count: int) -> dict[str, Any]:
    """The estimate for a quantity with no formal order whose last step turns back (ratio d2 / d1 below zero; ADR-0030 amendment 16):
    one read at a point that moves as the mesh is refined, as a bending coupon's answer moves along its nose's line, closes by turns from
    either side, so its steps give no order. Where the turn is shorter than the step before (`OSCILLATES` < ratio), the error left in the
    last is the whole range of the three times `SAFETY_UNSURE`, as a fraction of the last: the wider of two published forms for a series
    that does not move one way, half the range with no factor (Stern et al. 2001, J. Fluids Eng. 123, 793) and three times the largest
    difference among the solutions (Eca and Hoekstra), both UNVERIFIED: our reading, the sources not yet read. A series of fewer than
    `TURNS_FROM` answers has no estimate, since three cannot show where an oscillation turns; nor has a turn as long as the step before,
    or longer, which does not close. `monotone` is False and `oscillating` says which."""
    if ratio <= OSCILLATES:
        return {"ratio": float(ratio), "order": None, "left": None, "monotone": False, "oscillating": False}
    if count < TURNS_FROM:
        return {"ratio": float(ratio), "order": None, "left": None, "monotone": False, "oscillating": True}
    left = SAFETY_UNSURE * (max(three) - min(three)) / scale
    return {"ratio": float(ratio), "order": None, "safety": SAFETY_UNSURE, "left": float(left), "monotone": False, "oscillating": True}


def turns_unbounded(found: dict[str, Any] | None, count: int) -> bool:
    """Whether a series at the element limit takes one mesh a step coarser than its first (ADR-0030 amendment 18): its answer closes by
    turns, shorter each time, and the series has too few meshes to bound it (`oscillating`, fewer than `TURNS_FROM`). The coarser mesh
    costs little beside the finest the limit allows, and without it an answer that has turned by a few thousandths of a percent is said
    not to be known."""
    return bool(found and found.get("oscillating") and found.get("left") is None and count < TURNS_FROM)


def order_and_safety(order: float, formal: float | None) -> tuple[float, float]:
    """The order the estimate is made with and its factor of safety, from the order a series shows: where it agrees with the formal
    order within `ORDER_AGREES`, the formal order and `SAFETY`; otherwise that order held between `LEAST_ORDER` and the formal order,
    and `SAFETY_UNSURE`. A series whose steps shrink faster by chance shows a higher order and would make an estimate too small. A
    quantity with no formal order (`formal` None: a bending coupon's answer, ADR-0030 amendment 16) has nothing for the order it shows
    to agree with, so it is always the second: that order held between `LEAST_ORDER` and `FORMAL_ORDER`, and `SAFETY_UNSURE`."""
    if formal is not None and abs(order - formal) <= ORDER_AGREES * formal:
        return formal, SAFETY
    return min(max(LEAST_ORDER, order), FORMAL_ORDER if formal is None else formal), SAFETY_UNSURE


def observed_order(d1: float, d2: float, r32: float, r21: float) -> float | None:
    """The order the series shows (Celik et al. 2008, equations 3 to 5, for steps one way): the fixed point of
    p = |ln|d1 / d2| + ln((r21^p - 1) / (r32^p - 1))| / ln r21. None where it is not positive or none is found.
    With uneven steps (ADR-0030 amendment 20) a coarse step shorter than the fine one is what a converging series makes when the coarse
    ratio is the smaller (1.05 then 1.5: d1 / d2 = 0.17 at the second order), and the iteration can circle where the coarse ratio is the
    larger; so it starts at 1 where the even steps' order ln|d1 / d2| / ln r21 is not positive, and where it does not settle the same
    equation is solved by halving between orders `ORDER_LOWEST` and `ORDER_HIGHEST`. An order is kept only where the sum inside the bars
    is positive there, as it is for a series that closes as c h^p does; with even steps that sum is ln|d1 / d2| whatever the order, so a
    series whose steps grow as the mesh is refined still has none."""
    ln21 = math.log(r21)

    def inside(p: float) -> float:
        return math.log(abs(d1 / d2)) + math.log((r21 ** p - 1.0) / (r32 ** p - 1.0))

    def kept(p: float) -> float | None:
        return p if p > 0.0 and inside(p) > 0.0 else None

    order = math.log(abs(d1 / d2)) / ln21
    if order <= 0.0:
        order = 1.0
    try:
        for _ in range(ORDER_ITERATIONS):
            if order <= 0.0:
                break
            following = abs(inside(order)) / ln21
            if abs(following - order) < 1e-12 * max(1.0, order):
                return kept(following)
            order = following
    except (OverflowError, ZeroDivisionError, ValueError):  # an order that runs off without settling
        pass
    return _order_by_halving(lambda p: p * ln21 - inside(p), kept)


def _order_by_halving(gap: Callable[[float], float], kept: Callable[[float], float | None]) -> float | None:
    """The lowest order between `ORDER_LOWEST` and `ORDER_HIGHEST` where `gap` (p ln r21 less the sum inside the bars) turns from below
    zero to above it, found by halving; None where it does not turn there."""
    grid = [ORDER_LOWEST * (ORDER_HIGHEST / ORDER_LOWEST) ** (k / ORDER_GRID) for k in range(ORDER_GRID + 1)]
    try:
        values = [gap(p) for p in grid]
    except (OverflowError, ZeroDivisionError, ValueError):
        return None
    for (low, g_low), (high, g_high) in zip(zip(grid, values), zip(grid[1:], values[1:])):
        if g_low < 0.0 <= g_high:
            for _ in range(ORDER_ITERATIONS):
                middle = 0.5 * (low + high)
                if gap(middle) < 0.0:
                    low = middle
                else:
                    high = middle
                if high - low < 1e-12 * high:
                    break
            return kept(0.5 * (low + high))
    return None


def sizes(series: list[dict[str, Any]]) -> list[float]:
    return [size(e["nodes"], e["rings"]) for e in series]


def watch(series: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The rule watched on a run (ADR-0030 amendment 13): for every four meshes in a row of the series refined by `RATIO`, the error left
    in the third answer as the first three estimated it, against the step the fourth made, as a fraction of the third. Where the series
    moves one way the third's error is at least that step, so an estimate under it was too small. The order and factor of safety
    (`order_and_safety`) stand on the amendment's cases, and this shows on every run with four meshes or more whether they hold. Empty for fewer
    than four."""
    found = []
    for k in range(3, len(series)):
        three, fourth = series[k - 3:k], series[k]
        made = estimate([e["factor"] for e in three], sizes(three), quantity=HOLE_EDGE)
        third, second = three[-1]["factor"], three[-2]["factor"]
        step = abs(fourth["factor"] - third) / (abs(third) or 1.0)
        left = None if made is None else made["left"]
        found.append({"meshes": [{"nodes": e["nodes"], "rings": e["rings"]} for e in three],
                      "next": {"nodes": fourth["nodes"], "rings": fourth["rings"]}, "estimate": left, "step": float(step),
                      "one_way": bool((fourth["factor"] - third) * (third - second) > 0.0), "covered": None if left is None else bool(left >= step)})
    return found


def settled(found: dict[str, Any] | None) -> bool:
    """The estimate is under `SETTLED`, made on three that move one way or, for a quantity with no formal order, close by turns
    (`oscillating`)."""
    return bool(found and (found["monotone"] or found.get("oscillating")) and found["left"] is not None and found["left"] < SETTLED)


class Peak(float):
    """The peak stress at the hole in the spec's units (`fields.hole_edge_stress`, its magnitude): what a study settles where no criterion
    gives the run a factor (ADR-0030 amendment 14). A float, so the estimate takes it as it takes a factor."""


def answer_factor(spec: CouponSpec) -> float | None:
    """The run's answer on this spec, as the run reads it (`fields.field_data`, by `fields.verdict_factor`): the factor on the applied loading at first-ply failure,
    on the answer's basis, by the criterion that governs. Where the spec's strengths allow no criterion, or none is chosen, the peak
    stress at the hole as the run reads it (`Peak`, amendment 14); None where there is neither."""
    model = build_model(spec)
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "hole-study.inp"
        path.write_text(write_abaqus(model), encoding="utf-8", newline="\n")
        deck = read_deck(path, deck_units_of(spec.units))
    from .kernel import solve_deck  # noqa: E402  (the kernel imports the readers; kept local as build_model.py keeps it)

    solution = solve_deck(deck)
    field = element_ply_states(solution)
    available = []
    for criterion in spec.output.fpf_criteria:
        try:
            strength_ratios(solution, criterion, deck_f12_star(deck), field)
            available.append(criterion)
        except Exception:  # noqa: BLE001  a criterion the deck's strengths do not allow is left out, as build_model.py leaves it
            continue
    if not available:
        found = hole_edge_stress(solution, answer_edges(deck, solution))
        return None if found is None else Peak(abs(float(from_si(found["value"], "stress", spec.units))))
    return verdict_factor(deck, solution, tuple(available))


def applies(spec: CouponSpec) -> bool:
    """Whether the hole's rows are refined until the answer settles: a coupon meshed by Gmsh round a hole."""
    return spec.mesh.mesher == "gmsh" and spec.mesh.hole is not None and spec.geometry.hole_diameter is not None


def settle(spec: CouponSpec, solve: Callable[[CouponSpec], float | None] = answer_factor, most: int = MOST_ELEMENTS) -> dict[str, Any]:
    """The coupon's answer as its hole's rows are refined by `RATIO`, from the rows as built, until it settles; where the next rows would
    pass `most` elements first, the series of three that ends at the largest rows that fit. An answer that settled is then checked on a
    ring `RING_STEP` times as wide (`ring_checks`, amendment 15); where it moves by more than `SETTLED` the study begins again on the
    wider ring. Returns every solve of the series in the order made (its rows, ring, elements, answer and seconds), what the answer is
    (`on`: "factor", or "peak" where `solve` gave the peak stress at the hole, `Peak`), the series the estimate is made on, the
    estimate, whether it settled, the rule watched on the series refined from the rows as built (`watch`), each check of the ring
    (`ring_checks`), the ring as built and as used (`ring`), and the rows the run uses: the last of the series the estimate is made on,
    with its ring. A spec whose rows as built already pass `most` is left to the setup check that refuses it."""
    solved: dict[tuple[int, int, float, float], dict[str, Any]] = {}
    order: list[dict[str, Any]] = []
    checks: list[dict[str, Any]] = []
    built = float(spec.mesh.hole.ring_ratio)

    def answer(level: CouponSpec, series_solve: bool = True) -> dict[str, Any] | None:
        hole = level.mesh.hole
        key = (int(hole.circumferential), int(hole.radial_layers), float(hole.ring_ratio), float(hole.growth))
        if key not in solved:
            began = time.perf_counter()
            factor = solve(level)
            if factor is None:
                return None
            solved[key] = {**rows(level), "growth": float(hole.growth), "ring": float(hole.ring_ratio), "factor": factor,
                           "seconds": round(time.perf_counter() - began, 2)}
            if series_solve:
                order.append(solved[key])
        return solved[key]

    def unsettled(why: str) -> dict[str, Any]:
        return {"applies": False, "why": why, "solves": order, "series": []}

    def series_on(start: CouponSpec) -> tuple[list[dict[str, Any]], dict[str, Any] | None, bool, list[dict[str, Any]]] | str:
        """The series on one ring, from the rows `start` is built with: (the series the estimate is made on, the estimate, whether it is
        the series at the limit, the series refined by `RATIO` from those rows for the watch), or why there is none."""
        series: list[dict[str, Any]] = []
        factor = 1.0
        while True:
            entry = answer(scaled(start, factor))
            if entry is None:
                return "no answer to settle: no criterion, and no point on the hole's edge"
            series.append(entry)
            found = estimate([e["factor"] for e in series], sizes(series), quantity=HOLE_EDGE)
            if settled(found):
                return series, found, False, series
            if not fits(scaled(start, factor * RATIO), most):
                break
            factor *= RATIO
        finest = finest_factor(start, most)
        last: list[dict[str, Any]] = []
        for step in (RATIO**2, RATIO, 1.0):
            level = scaled(start, finest / step) if finest is not None else None
            if level is None:
                return series, estimate([e["factor"] for e in series], sizes(series), quantity=HOLE_EDGE), False, series
            entry = answer(level)
            if entry is None:
                return "no answer to settle: no criterion, and no point on the hole's edge"
            if not last or (entry["nodes"], entry["rings"]) != (last[-1]["nodes"], last[-1]["rings"]):
                last.append(entry)
        return last, estimate([e["factor"] for e in last], sizes(last), quantity=HOLE_EDGE), True, series

    if not fits(spec, most):
        return {"applies": False, "why": f"the rows as built pass {most:,} elements", "solves": [], "series": []}
    start = spec
    while True:
        made = series_on(start)
        if isinstance(made, str):
            return unsettled(made)
        chosen, found, finest, series = made
        ring = float(start.mesh.hole.ring_ratio)
        held: bool | None = settled(found)
        if held:  # the ring check: the settled rows on a wider ring (amendment 15)
            wider = min(RING_STEP * ring, widest_ring(start))
            if wider < RING_ROOM * ring:
                checks.append({"ring": ring, "wider": None, "held": True, "why": "the ring reaches the plate's side"})
            else:
                wide = with_ring(on_rows(start, chosen[-1]), wider)
                if not fits(wide, most):
                    checks.append({"ring": ring, "wider": float(wide.mesh.hole.ring_ratio), "held": None, "elements": rows(wide)["elements"],
                                   "why": f"the wider ring passes {most:,} elements"})
                    held = None
                else:
                    entry = answer(wide, series_solve=False)
                    if entry is None:
                        return unsettled("no answer to settle: no criterion, and no point on the hole's edge")
                    last = chosen[-1]["factor"]
                    move = (float(entry["factor"]) - float(last)) / (abs(float(last)) or 1.0)
                    held = abs(move) <= SETTLED
                    checks.append({"ring": ring, "wider": entry["ring"], "held": held, "move": float(move), "answer": last,
                                   "wider_answer": entry["factor"], "nodes": entry["nodes"], "rings": entry["rings"], "growth": entry["growth"],
                                   "elements": entry["elements"], "seconds": entry["seconds"]})
                    if not held and len(checks) < RING_CHECKS:
                        start = with_ring(spec, float(entry["ring"]))  # the rows as built, on the wider ring: the study begins again
                        if fits(start, most):
                            continue
        on = "peak" if isinstance(order[0]["factor"], Peak) else "factor"
        return {"applies": True, "on": on, "solves": order, "series": chosen, "estimate": found, "settled": bool(held), "mark": SETTLED,
                "ratio": RATIO, "safety": None if found is None else found.get("safety"), "most": most, "at_the_limit": finest,
                "watch": watch(series), "ring_checks": checks, "ring": {"built": built, "used": ring},
                "rows": {**{key: chosen[-1][key] for key in ("nodes", "rings", "elements", "growth")}, "ring": ring}}


def with_rows(text: str, chosen: dict[str, Any]) -> str:
    """A spec's TOML text with its [mesh.hole] rows set to the study's: nodes round the hole, rings and the rings' growth, and where the
    study widened the ring (`chosen["ring"]`, amendment 15) the ring ratio, each line saying so; every other line as it was. Refused
    when the text has no [mesh.hole] table with those keys."""
    lines = text.split("\n")
    try:
        start = lines.index("[mesh.hole]")
    except ValueError:
        raise ValueError("the spec has no [mesh.hole] table") from None
    values: dict[str, Any] = {"circumferential": int(chosen["nodes"]), "radial_layers": int(chosen["rings"]), "growth": float(chosen["growth"])}
    if chosen.get("ring") is not None:
        values["ring_ratio"] = float(chosen["ring"])
    seen = set()
    for i in range(start + 1, len(lines)):
        line = lines[i].strip()
        if line.startswith("["):
            break
        key = line.split("=", 1)[0].strip()
        if key in values:
            current = line.split("=", 1)[1].split("#", 1)[0].strip()
            if key == "ring_ratio" and float(current) == values[key]:
                seen.add(key)  # the ring as built: the line stays as it was
                continue
            lines[i] = f"{key} = {values[key]!r}  # the rows the answer settled on (ADR-0030 amendment {'15' if key == 'ring_ratio' else '13'})"
            seen.add(key)
    if seen != set(values):
        raise ValueError(f"the spec's [mesh.hole] table lacks {', '.join(sorted(set(values) - seen))}")
    return "\n".join(lines)
