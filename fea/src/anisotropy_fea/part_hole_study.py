"""The elements round a part's holes refined until its answer settles (ADR-0169 amendment 6), the open-hole coupon's rule (ADR-0030
amendment 13, `hole_study`) on a part.

How closely a hole's elements read the stress beside it depends on how sharply the laminate's stress peaks there, so no one count of
elements round a hole is right for every laminate. A flat sheet loaded in its plane, solved as one layer of laminate theory
(`part_solve.membrane_axis`, amendment 5), is solved with `ROUND_A_HOLE` elements round every hole, then with `RATIO` times as many,
and so on, the element size elsewhere kept as the first solve's; where the setup refines a hole past that, the series starts at the
count the first mesh has round its holes (ADR-0169 amendment 11). The answer refined is the lowest strength ratio of the walls with a
hole, the number the part's answer states. From the last three the error left in the last is estimated by the coupon's own rule, one
rule in one place (`hole_study.estimate`: Celik et al.'s grid convergence index for uneven steps, with the order and factor of safety
of the form reported for Roache's index, `hole_study.order_and_safety`): the answer has settled when the three move one way, the steps shrinking as
the mesh does, and the estimate is under `hole_study.SETTLED` of the last. The rule's formal order of 2 is the part's elements' too:
eight-node elements' stress, at their points and carried out to their corners, closes at second order as the element shrinks. The
rings round a hole are laid in layers (`part_solve`, the ring's boundary layer), so the series moves one way; a step that shrinks by
chance shows an order the elements do not have, and the rule never takes it. The answer is then the last solve's. A series that
turns back twice in a row moves within the mesh's own noise (`swinging`), and one not settled in `MOST_MESHES` meshes is not refined
further: either is not known from this mesh, its series shown.

Where the next count would pass the solve's ceiling on elements first, the study solves the three that end at the largest count that
fits; if those have not settled either, or the part cannot be meshed finer, the answer is not known from this mesh and the series is
shown, never its last value as the answer. A ply that fails all the same is said to: the series fell at every step, so a finer mesh
reads it lower still.

Our own shell (`part_shell`, ADR-0182 amendment 8) is refined the same way: it takes the laminate's ABD whole, with no brick through
its thickness, so elements smaller than the laminate's thickness read it as laminate theory does; it reads a hole's edge from the sides
along it, whose stretch and bending close at second order as the ring is refined (`part_shell.hole_edge_faces`). A part solved as
CalculiX's shells is not refined: elements much smaller than the laminate's thickness change what its expanded shells read
(amendment 5), so its series would not settle on laminate theory's answer. Its walls with a hole keep the one mesh's check
(`part_solve.hole_peaks`): past the peak `ROUND_A_HOLE` is measured for, not known from this mesh.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path

from . import hole_study
from .part_shell import ELEMENT as OUR_ELEMENT
from .part_solve import GROWN_SPARE, HOLE_CHECK, ROUND_A_HOLE, PartSolveRefused, PartTooLarge, Solved, _and, expected_elements, most_elements_for, solve

REFINED = ("CPS8R", OUR_ELEMENT)  # the elements whose rings are refined: one plane-stress layer, and our shell (ADR-0182 amendment 8)
RATIO = hole_study.RATIO  # each step of the series: the elements round a hole times this, to the nearest whole element
STUDY_MOST = 30_000  # the study's ceiling where the solve states none: the hosted job's (`part_job.MOST_ELEMENTS`)
SETTLE_STAGE = "settle"  # the stage a job is told while the study refines the mesh round the holes
SWINGS = 2  # reversals in a row after which a series is taken to swing up and down: the study stops there, not known (ADR-0169
# amendment 6). Fixed before the study's evidence was measured with it: [0/30/0/-30]s on a plate of our own swings by 0.3 % at 216
# round, where it had refined to the ceiling, about 78 s and 26,000 elements, to the same end
MOST_MESHES = 6  # the most meshes the study solves below the ceiling, 64 to 486 round: a series not settled by then is not known
# (ADR-0169 amendment 6). A cost limit, set after the amendment's 16 studies were seen, not evidence of accuracy: it can only end in
# not known, never in a false settled. Every one of them that settled did so within 5; one that crept by a part in 10,000 at a time,
# one way and back, ran to the ceiling instead, 15 solves and 185 s, to the same end


def applies(solved: Solved) -> bool:
    """Whether the study refines this solve: a static answer (a part's natural frequencies, buckling and plies followed to failure keep
    their one mesh, ADR-0202 and ADR-0205) of a part with a hole solved by our shell or as one layer in its plane (CPS8R, `REFINED`),
    whose walls with a hole have a strength ratio."""
    return (solved.setup.analysis == "static" and solved.answer["mesh"]["element"] in REFINED and bool(solved.model.holes)
            and lowest(solved) is not None)


def holed_walls(solved: Solved) -> list[str]:
    return sorted({hole["wall"] for hole in solved.model.holes}, key=lambda w: (len(w), w))


def lowest(solved: Solved) -> tuple[float, str] | None:
    """The lowest strength ratio of the walls with a hole and its wall; None when none of them has one."""
    holed = set(holed_walls(solved))
    rated = [(wall["lowest_strength_ratio"], wall["id"]) for wall in solved.answer["walls"]
             if wall["id"] in holed and wall.get("lowest_strength_ratio") is not None]
    return min(rated) if rated else None


def rounds(count: int) -> int:
    return int(round(count))


def settle(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None, workdir: Path | str | None = None,
           ccx: str | None = None, most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
           solve_at: Callable[..., Solved] | None = None) -> Solved:
    """The part solved (`part_solve.solve`, the same arguments) and, where the study applies, solved again with its holes' rings
    refined by `RATIO` until the answer settles (see the module). Returns the last solve of the series the estimate is made on, its
    check of the stress at the holes (`HOLE_CHECK`) in place of the one mesh's: the series (each count round a hole, the elements of
    the whole mesh, the lowest ratio and its wall, the seconds), the estimate, whether it settled, whether at the ceiling, and whether
    a ply fails all the same. `solve_at` stands in for `part_solve.solve` (a test's)."""
    run = solve_at or solve
    first = run(step_path, part_map, setup, element_size_mm, workdir, ccx, most_elements, on_stage)
    if not applies(first):
        return first
    stage = on_stage or (lambda _: None)
    stage(SETTLE_STAGE)
    began = time.perf_counter()
    size, rule = first.model.element_size_mm, first.model.size_rule
    plies_of = {wall: len(region.plies) for region in first.setup.regions for wall in region.walls}
    most = most_elements_for(most_elements or STUDY_MOST, [plies_of[wall["id"]] for wall in part_map["walls"]],
                             [float(wall["area_mm2"]) for wall in part_map["walls"]])
    if expected_elements(part_map, size, ROUND_A_HOLE) > most:  # a part past the ceiling already, solved where none is stated: not refined
        return first
    # the series starts at the count the first mesh already has round its holes: more than `ROUND_A_HOLE` where the setup refines a
    # hole (`refine`), whose stated size holds until the study's own ring is finer, so that every mesh after it is finer round each hole
    start = max(ROUND_A_HOLE, *(int(hole["elements"]) for hole in first.model.holes))
    solved: dict[int, Solved] = {start: first}
    entries: dict[int, dict] = {}
    refused: list[int] = []
    too_large: list[int] = []
    grown = [GROWN_SPARE]  # how much more a mesh holds than its estimate: the spare, or the most a mesh made here held over its own

    def entry(count: int) -> dict | None:
        if count not in entries:
            if count not in solved:
                started = time.perf_counter()
                try:
                    solved[count] = run(step_path, part_map, setup, size, workdir, ccx, most_elements, None, round_a_hole=count, size_rule=rule)
                except PartTooLarge as over:  # a finer ring past the ceiling once meshed, though its estimate fitted: the ceiling is below
                    too_large.append(count)
                    grown.append(over.elements / expected_elements(part_map, size, count))
                    return None
                except PartSolveRefused:  # a ring the mesher cannot make: the study ends there
                    refused.append(count)
                    return None
                seconds = time.perf_counter() - started
            else:
                seconds = float(first.answer.get("seconds") or 0.0)
            found = lowest(solved[count])
            if found is None:
                refused.append(count)
                return None
            grown.append(int(solved[count].answer["mesh"]["elements"]) / expected_elements(part_map, size, count))
            holes = [hole["elements"] for hole in solved[count].model.holes]
            entries[count] = {"round": count, "elements_round": min(holes), "elements": int(solved[count].answer["mesh"]["elements"]),
                              "ratio": found[0], "wall": found[1], "seconds": round(seconds, 2)}
        return entries[count]

    def fits(count: int) -> bool:  # a mesh holds a few percent more elements than its estimate: the spare a grown size keeps, or
        # the most the meshes made so far held over theirs; and below every count whose mesh passed the ceiling
        return expected_elements(part_map, size, count) * max(grown) <= most and all(count < over for over in too_large)

    series: list[dict] = []
    count = start
    chosen, limit, capped = None, False, False
    while True:
        made = entry(count)
        if made is None:
            chosen, limit = series, bool(too_large) and not refused  # past the ceiling: the three ending at the largest that fits
            break
        series.append(made)
        found = estimate_of(series)
        if hole_study.settled(found):
            chosen = series
            break
        if swinging(series):
            chosen = series
            break
        if len(series) >= MOST_MESHES:
            chosen, capped = series, True
            break
        following = rounds(count * RATIO)
        if not fits(following):
            limit = True
            break
        count = following
    if limit:
        last: list[dict] = []
        for _ in range(3):  # a count whose mesh passes the ceiling lowers what fits, and the three are sought again below it
            over = len(too_large)
            finest = largest_fitting(fits, series[-1]["round"])
            last = []
            for step in (RATIO**2, RATIO, 1.0):
                made = entry(max(start, rounds(finest / step)))
                if made is None:
                    break
                if not last or made["round"] != last[-1]["round"]:
                    last.append(made)
            if len(last) == 3 or len(too_large) == over:
                break
        chosen = last if len(last) == 3 else series
    found = estimate_of(chosen)
    answered = solved[chosen[-1]["round"]]
    check = study_check(chosen, found, series, limit, most, bool(refused), answered, time.perf_counter() - began, capped)
    answered.answer["checks"] = [c for c in answered.answer["checks"] if c.get("name") != HOLE_CHECK] + [check]
    return answered


def estimate_of(series: list[dict]) -> dict | None:
    """The estimate on the last three of a series (`hole_study.estimate`, the coupon's rule), its sizes one over the elements round a
    hole asked for."""
    return hole_study.estimate([e["ratio"] for e in series], [1.0 / e["round"] for e in series], quantity=hole_study.HOLE_EDGE)


def swinging(series: list[dict]) -> bool:
    """Whether the last `SWINGS` + 1 steps of a series each turned back on the one before: the answer moves up and down, so no three
    in a row move one way and the rule cannot estimate it, however small the steps. A step of no size (`hole_study.STILL` of the
    answer) turns nothing."""
    ratios = [e["ratio"] for e in series[-(SWINGS + 2):]]
    if len(ratios) < SWINGS + 2:
        return False
    steps = [b - a for a, b in zip(ratios, ratios[1:])]
    if any(abs(step) <= hole_study.STILL * (abs(ratios[-1]) or 1.0) for step in steps):
        return False
    return all(a * b < 0.0 for a, b in zip(steps, steps[1:]))


def largest_fitting(fits: Callable[[int], bool], start: int) -> int:
    """The largest count round a hole from `start` up that keeps the part within the ceiling (`fits` grows false as it rises)."""
    low, high = start, start * 2
    while fits(high):
        low, high = high, high * 2
    while high - low > 1:
        middle = (low + high) // 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


def study_check(chosen: list[dict], found: dict | None, series: list[dict], limit: bool, most: int, refused: bool, answered: Solved,
                seconds: float, capped: bool = False) -> dict:
    """The check of the stress at the part's holes as the study leaves it, in the part-result's words."""
    settled = hole_study.settled(found)
    walls = holed_walls(answered)
    ratios = [e["ratio"] for e in chosen]
    falling = len(ratios) > 1 and all(b < a for a, b in zip(ratios, ratios[1:]))
    overall = min((w["lowest_strength_ratio"] for w in answered.answer["walls"] if w.get("lowest_strength_ratio") is not None), default=None)
    fails = overall is not None and overall < 1.0 and (overall < ratios[-1] or falling)
    swung = not settled and swinging(chosen)
    read = ", ".join(f"{e['ratio']:.4g} at {e['elements_round']}" for e in chosen[-(SWINGS + 2 if swung else 3):])
    tail = ratios[-(SWINGS + 2):]
    spread = (max(tail) - min(tail)) / (abs(tail[-1]) or 1.0)
    left = None if found is None else found.get("left")
    estimated = ("the three do not move one way with shrinking steps, so the error left cannot be estimated" if left is None
                 else f"the error left in the last is estimated at {100 * left:.2g} %")
    of = f"the lowest strength ratio of {_and(walls)}"
    if settled:
        says = (f"refined round the holes until the answer settled: {of} read {read} elements round each hole, and {estimated}, "
                f"under the {100 * hole_study.SETTLED:g} % taken as settled")
    elif swung:
        says = (f"refined round the holes until the answer stopped moving one way: {of} read {read} elements round each hole, up and "
                f"down by {100 * spread:.2g} % at most, so the error left cannot be estimated, "
                + ("and whether it holds is not known from this mesh, though a ply fails all the same" if fails else "and it is not known from this mesh"))
    else:
        why = (f"refined round the holes as far as {most:,} elements allow" if limit and not refused
               else "refined round the holes until the part could not be meshed finer" if refused
               else f"refined round the holes in {len(series)} meshes, the most the study solves" if capped
               else "refined round the holes")
        then = "and" if left is None else "so"
        near = ratios[-3:]
        within = (f", within {100 * (max(near) - min(near)) / (abs(near[-1]) or 1.0):.2g} % of each other" if capped else "")
        says = (f"{why}, {of} has not settled: it read {read} elements round each hole{within}, and {estimated}, "
                + ("" if left is None else f"past the {100 * hole_study.SETTLED:g} % taken as settled, ")
                + (f"{then} whether it holds is not known from this mesh, though a ply fails all the same: every finer mesh read it lower"
                   if fails else f"{then} it is not known from this mesh"))
    return {"name": HOLE_CHECK, "passed": settled, "walls": [] if settled else walls, "says": says,
            "series": chosen, "solves": series if series is not chosen else None, "estimate": found, "settled": settled,
            "mark": hole_study.SETTLED, "ratio": RATIO, "safety": None if found is None else found.get("safety"), "most": most, "at_the_limit": limit,
            "swung": swung, "capped": capped, "fails_all_the_same": bool(fails and not settled), "seconds": round(seconds, 1)}
