"""A part our shell answers, its whole mesh refined, the element size and the rows across its narrow walls together, until its
displacement settles (ADR-0182 amendment 10), by the rule that settles the stress at a hole (`hole_study.estimate`).

How fast our shell's displacement closes as its elements shrink depends on the part (fea/docs/theory.md Section 20.11): a strip bent
as a cantilever closes at once, a plate pinned under a pressure at about order 0.5 until its mesh is fine, and a closed box clamped at
its root, whose clamp holds its walls from warping, at about order 0.5 over the meshes a solve here allows. So the displacement of one
mesh is not known to have settled, and the rows the narrow walls are laid in (`part_solve.ACROSS_OURS`, amendment 9) are a floor
under it, not its proof. The part as answered (`part_hole_study.settle`: its holes' rings refined first, until their stress settles)
is solved again with its elements `RATIO` times smaller and its narrow walls in `RATIO` times as many rows, and so on; a wall is laid
in rows where it is narrower than the rows times the size, which the two keep, so the same walls are laid at every step. The
elements round a hole stay as the study of the holes left them.

What is judged is each probe's displacement and the largest displacement more than `POINT_CLEAR` of the series' coarsest elements
from every point force: under a point force, a shell that bends with shear through its thickness moves without limit as the
elements shrink (as the logarithm of one over the size), so the displacement there is the mesh's, never settled, while anywhere a
stated distance from it the displacement has a value the series closes on. Each is estimated by the coupon's rule, one rule in one
place (`hole_study.estimate`), its error left a share of the largest displacement so judged, so a probe that barely moves is judged
against what the part moves, not against itself; one whose three turn back settles only when its steps are so small that the most
the rule would estimate from them, at its least order and larger factor of safety, is under the mark. The displacement has settled
when every one of them has, within `MOST_MESHES` meshes; where the next mesh would pass the solve's ceiling, the last three solved,
or, before three are, the three ending at the finest that fits, going coarser. The answer is the finest mesh's; one not settled shows the error left the rule estimates beside
it (a rough estimate where the series closes at an order below 1), or, where it cannot estimate one, says the displacement is not
known from this mesh.

The series starts coarser (ADR-0182 amendment 19): the rule needs three meshes, not three finer than the answer's, and two coarser
ones cost a fraction of the answer's own solve where two finer cost several times it. So the part is first solved at `RATIO` and
`RATIO` squared times the answer's size, and where the displacement has settled on those three and the answer is `steady` (its mesh
check, its standing's singular points, its walls' lowest strength ratios against the mesh before), the answer is the mesh the part
was first solved on. Otherwise the series goes on finer as above, and from the size it always ended on the displacement alone
decides, so the worst case is the series above with two cheap solves before it.

Our shell ties each wall's rotation about its normal to its rotation in its plane; where walls meet, that rotation is the other
wall's bending rotation. Beside a fold the tie keeps its grip as the elements shrink (`facet_shell.FOLD_GRIP`, ADR-0182 amendment
11); elsewhere it is a penalty per unit area (`facet_shell.DRILLING`), which would loosen a joint the fold finder did not see, one
whose walls meet at a shallow angle, so that the meshes judged differ in their joints as well as their size (theory Section 20.11).
So the finest mesh is solved once more with the penalty per area as firm as on the first judged (`corner_check`); where that moves
the largest displacement past the mark, the estimate measures no mesh error, and the check says the displacement is not known to
better than how the part's corners are modelled, with no error left (`joined`).

A part's holes keep the study of their rings: its check is carried to the finest mesh, which reads them with the same elements round
each hole and finer ones beyond; where the finest reads a lowest strength ratio at a hole more than `hole_study.SETTLED` from the
one the study settled on, the stress at the holes is not known from this mesh. A part CalculiX's shells or one plane-stress layer
answer is not refined here: their elements' answers do not close on laminate theory's as they shrink (`part_hole_study`).

A part's buckling (ADR-0202 amendment 4) is refined the same way, on our shell, which always answers it: the same series of whole
meshes, coarser ones first, the same ceiling and the same most meshes, and the same rule, but what is judged is the lowest buckling
factor, and the lowest factor of the loads reversed where every mesh judged found one: each an eigenvalue, whose error is the square
of its mode's in the energy norm, so it closes at order 2 (`hole_study.FORMAL_ORDERS`), each judged against itself. The factor alone
decides where the series ends, from the answer's own mesh on: it is what a buckling answer asks, and the static answer beside it is
judged by its own checks as on one mesh. The answer is the finest mesh's, and the check (`BUCKLING_CHECK`) says whether the lowest
factor settled, the error left, or that it is not known from this mesh. The corners' check asks the same of the factor: where the
tie holds nothing in the static solution and in mode 1's shape (`tie_share_of`), nothing is solved again; otherwise the finest mesh
is solved again with its joints held as on the first judged, and a lowest factor that moves past the mark is not known to better
than how the part's corners are modelled. A part's natural frequencies and its plies followed to failure keep their one mesh,

but for a part pulled to failure by a support that moves (ADR-0205 amendment 4), whose largest force is what the answer is asked
for: it is solved on the two coarser meshes as well, and the largest force and the move it is at are judged on the three by the
same rule, each against itself (`settle_pull`). A mesh whose elements are longer than its plies can soften in where the failure
gathers fails them at once, as a ply discount, and is not one of the three: where a coarser mesh is such, or the answer's own, the
series goes finer in its place, `PULL_FINER` meshes at most, and one more where the answer's own elements were such and its break
does not start at one place (ADR-0205 amendment 12). A finer mesh is started only where the job's time holds it, as the meshes before
it grew, and one that runs past its time is stopped: it is no mesh of the study and its load is nowhere. The answer is the finest of the three, and its check of the ultimate
load says the three forces, the error left and whether the force settled; where it did not, it says where the fibres first break
if that is a point whose stress has no value in the model (the end of a held edge), since a break that begins there begins
earlier on every finer mesh, and whether the fibres first broke before the largest force, a rise that grows as the elements shrink.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import numpy as np

from . import facet_shell, hole_study, part_hole_study
from .part_shell import ELEMENT as OUR_ELEMENT
from .part_standing import NEAR_ELEMENTS, _distance, _singular_places, standing_of
from .stopwatch import timed
from .part_solve import GROWN_SPARE, HOLE_CHECK, MESH_CHECK, MM, PartSolveRefused, PartTooLarge, Solved, _and, expected_elements, most_elements_for, \
    narrow_elements, solve

RATIO = hole_study.RATIO  # each step of the series: the element size over this, the rows across a narrow wall times it, to whole rows
DISPLACEMENT_CHECK = "displacement"  # the check's name in the part-result
REFINE_STAGE = "refine"  # the stage a job is told while the study refines the whole mesh
MOST_MESHES = 4  # the most meshes the study solves below the ceiling, the answer's included: a cost limit, which can only end in not
# known, never in a false settled. The default size covers a part with about 2,000 elements (`part_solve.TARGET_ELEMENTS`), so the
# fourth holds about 23,000, near the hosted job's ceiling (`part_hole_study.STUDY_MOST`)
POINT_CLEAR = 2.0  # the largest displacement is read more than this many of the series' coarsest elements from every point force: the
# elements that hold the force's point and those round them on the coarsest mesh, where its displacement is the mesh's
ROUGH_ORDER = 1.0  # an estimate made at an order the series shows below this is said to be rough: the rule's order is then its guess
STUDY_MOST = part_hole_study.STUDY_MOST  # the study's ceiling where the solve states none: the hosted job's
COARSER = 2  # the series starts this many steps coarser than the answer's size (ADR-0182 amendment 19): with the answer's they are the
# three the rule needs, for about 0.64 of the answer's own solve, where two finer ones cost about 7 times it
MOST_EARLY = 3  # from this many meshes at the answer's size or finer, the displacement's estimate alone ends the series, as it always
# did; before that it must also be `steady`
TIE_AT_REST = 1e-9  # the corners' check solves the finest mesh again only where `facet_shell.tie_share` passes this: the most, as a
# share in the energy norm, a firmer penalty could move the answer. Round-off: flat parts measured 3e-20 to 9e-19, a folded channel
# 3e-3 to 6e-3 (ADR-0182 amendment 18), so nothing lies near it
QUANTITY = "part largest displacement"  # what the series is in `hole_study.FORMAL_ORDERS`, the one table of the orders a study settles at
BUCKLING_CHECK = "buckling factor"  # the check's name in a buckling answer: whether its lowest factor settled (ADR-0202 amendment 4)
FACTOR_QUANTITY = "part lowest buckling factor"  # what a buckling answer's series is in `hole_study.FORMAL_ORDERS`
FACTORS = (("lowest", "lowest_factor", "the lowest buckling factor"), ("reversed", "reversed_lowest_factor", "the loads reversed"))  # what a
# buckling answer's series judges: its name, its key in the answer's `buckling`, its words
PULL_CHECK = "ultimate load"  # the check of a pull's largest force (`part_damage.pulled_check`), which the study of its meshes joins
PULL_QUANTITY = "part pull largest force"  # what a pull's series is in `hole_study.FORMAL_ORDERS`: no order is shown for it yet
PULL_FINER = 2  # the most meshes finer than the answer's a pull's study solves, where a coarser mesh's elements are too long to soften
PULL_START_S = 480.0  # a finer mesh of a pull is started only where it is expected to end this long after the job's solve began (s): the
# queue stops a job after 12 minutes and its answer is then lost (`part_job.MOST_ELEMENTS`)
PULL_STOP_S = 600.0  # and it is stopped, and left out, once that long has passed all the same


class OutOfTime(Exception):
    """A finer mesh of a pull's study ran past the job's time: it has no load."""



def applies(solved: Solved) -> bool:
    """Whether the study refines this solve: our shell answered it, a static answer, or a buckling answer with a lowest factor (ADR-0202
    amendment 4; one whose loads only pull has none to settle). A part's natural frequencies and its plies followed to failure keep
    their one mesh (ADR-0202, ADR-0205)."""
    if solved.answer["mesh"]["element"] != OUR_ELEMENT:
        return False
    return solved.setup.analysis == "static" or (buckled(solved) and factors_of(solved)["lowest"] is not None)


def buckled(solved: Solved) -> bool:
    """Whether the solve is a buckling answer (ADR-0202 amendment 1)."""
    return solved.setup.analysis == "buckling"


def factors_of(solved: Solved) -> dict[str, float | None]:
    """A buckling answer's factors the study judges (`FACTORS`), each None where the solve found none."""
    found = solved.answer.get("buckling") or {}
    return {name: (None if found.get(key) is None else float(found[key])) for name, key, _ in FACTORS}


def pulled(solved: Solved) -> bool:
    """Whether the solve is a part pulled to failure by a support that moves, on our shell, with a largest force (ADR-0205 am. 3)."""
    found = solved.answer.get("progressive") or {}
    moved = found.get("moved") or []
    return (solved.setup.analysis == "progressive" and found.get("raised") == "moves" and solved.answer["mesh"]["element"] == OUR_ELEMENT
            and bool(moved) and moved[0].get("largest_force_n") is not None)


def rows_at(size_mm: float, size0_mm: float, rows0: int) -> int:
    """The rows across a narrow wall at a size of the series: the answer's rows times its size over this one, to whole rows; 0, none,
    where the answer laid none."""
    return int(round(rows0 * size0_mm / size_mm)) if rows0 else 0


def sized(size_mm: float) -> float:
    return float(f"{size_mm:.6g}")


def settle(step_path: Path | str, part_map: dict, setup: dict, element_size_mm: float | None = None, workdir: Path | str | None = None,
           ccx: str | None = None, most_elements: int | None = None, on_stage: Callable[[str], None] | None = None,
           solve_at: Callable[..., Solved] | None = None, coarser_first: bool = True) -> Solved:
    """The part solved and its holes settled (`part_hole_study.settle`, the same arguments) and, where our shell answered it, solved
    again on a series of whole meshes until the displacement settles (see the module). With `coarser_first` the series starts
    `COARSER` steps coarser than the answer's size and may end before the size the study used to end on (`steady`, ADR-0182
    amendment 19); without it the series starts at the answer's size, as before that amendment. Returns the finest solve of the series the
    estimate is made on, with the check of its displacement (`DISPLACEMENT_CHECK`): the meshes judged (each size, rows, elements, the
    largest displacement and the probes' displacements), each quantity's estimate, whether it settled, whether at the ceiling. `solve_at`
    stands in for `part_solve.solve` (a test's)."""
    run, since = solve_at or solve, time.perf_counter()
    first = part_hole_study.settle(step_path, part_map, setup, element_size_mm, workdir, ccx, most_elements, on_stage, solve_at=solve_at)
    if pulled(first):  # a part pulled to failure: its largest force on three meshes (ADR-0205 amendment 4)
        return settle_pull(first, run, step_path, part_map, setup, workdir, ccx, most_elements, on_stage, since)
    if not applies(first):
        return first
    stage = on_stage or (lambda _: None)
    stage(REFINE_STAGE)
    began = time.perf_counter()
    size0, rows0, round_a_hole = first.model.element_size_mm, first.model.across, first.model.round_a_hole
    buckling = buckled(first)  # the lowest buckling factor is judged, alone (ADR-0202 amendment 4)
    rule = f"the answer's {size0:g} mm refined {RATIO:g} times a step until the {'lowest buckling factor' if buckling else 'displacement'} settled"
    plies_of = {wall: len(region.plies) for region in first.setup.regions for wall in region.walls}
    most = most_elements_for(most_elements or STUDY_MOST, [plies_of[wall["id"]] for wall in part_map["walls"]],
                             [float(wall["area_mm2"]) for wall in part_map["walls"]])
    points = [placed.point for placed in first.applied.points.values()]  # each point force's point, m
    solved: dict[float, Solved] = {sized(size0): first}
    entries: dict[float, dict] = {}
    refused: list[float] = []
    too_large: list[float] = []
    grown = [GROWN_SPARE]

    def expected(size: float) -> float:
        return expected_elements(part_map, size, round_a_hole) + narrow_elements(part_map, size, rows_at(size, size0, rows0))

    def fits(size: float) -> bool:  # as the holes' study judges a mesh's count: its estimate with the spare a mesh holds over it
        return expected(size) * max(grown) <= most and all(size > over for over in too_large)

    def entry(size: float) -> dict | None:
        size = sized(size)
        if size not in entries:
            seconds = float(first.answer.get("seconds") or 0.0)
            if size not in solved:
                started = time.perf_counter()
                try:
                    solved[size] = run(step_path, part_map, setup, size, workdir, ccx, most_elements, None, round_a_hole=round_a_hole,
                                       size_rule=rule, across=rows_at(size, size0, rows0))
                except PartTooLarge as over:  # past the ceiling once meshed, though its estimate fitted
                    too_large.append(size)
                    grown.append(over.elements / expected(size))
                    return None
                except PartSolveRefused:  # a mesh the mesher cannot make: the study ends there
                    refused.append(size)
                    return None
                seconds = time.perf_counter() - started
            done = solved[size]
            grown.append(int(done.answer["mesh"]["elements"]) / expected(size))
            entries[size] = {"size_mm": size, "rows": max(done.model.laid_across.values(), default=0),
                             "elements": int(done.answer["mesh"]["elements"]), "seconds": round(seconds, 2),
                             "moved": np.linalg.norm(done.displacements, axis=1) / MM, "nodes": done.model.mesh.nodes,
                             "probes": {p["id"]: float(np.linalg.norm(p["displacement_mm"])) for p in done.answer.get("probes") or []},
                             **({"factors": factors_of(done)} if buckling else {})}
        return entries[size]

    def judge(three: list[dict]) -> dict:
        return judged_factors(three) if buckling else judged(three, points)

    series: list[dict] = []
    if coarser_first:  # the meshes coarser than the answer's, the coarsest first: each a fraction of the answer's cost (amendment 19)
        for step in range(1, COARSER + 1):
            larger = sized(size0 * RATIO**step)
            started = time.perf_counter()
            try:
                solved[larger] = run(step_path, part_map, setup, larger, workdir, ccx, most_elements, None, round_a_hole=round_a_hole,
                                     size_rule=rule, across=rows_at(larger, size0, rows0))
            except PartSolveRefused:  # a part too small or too narrow to mesh coarser: the series starts where it can
                break
            series.insert(0, {**entry(larger), "seconds": round(time.perf_counter() - started, 2)})
            entries[larger] = series[0]
        del grown[1:]  # what a mesh holds over its estimate is learnt from the answer's size down, as before: the ceiling's own question
    coarser = len(series)
    earliest = size0 / RATIO ** (MOST_EARLY - 1) * (1 + 1e-5)  # at this size and finer (a size is kept to six figures, `sized`) the
    # displacement alone decides, as it did
    size = size0
    limit, capped = False, False
    while True:
        made = entry(size)
        if made is None:
            limit = bool(too_large) and not refused
            break
        series.append(made)
        if len(series) >= 3 and judge(series[-3:])["settled"] and (
                buckling or made["size_mm"] <= earliest or steady(solved[series[-2]["size_mm"]], solved[made["size_mm"]], part_map, setup)):
            break
        if len(series) - coarser >= MOST_MESHES:
            capped = True
            break
        if not fits(size / RATIO):
            limit = True
            break
        size = size / RATIO
    chosen = series[-3:]
    # the ceiling reached before three meshes, or before the three settled, with room left below it: the three ending at the finest
    # that fits, going coarser in even steps, so that the study spends what the ceiling allows (ADR-0182 amendment 17)
    room = bool(series) and finest_fitting(fits, series[-1]["size_mm"]) < series[-1]["size_mm"] * (1 - 1e-3)
    if limit and (len(chosen) < 3 or (room and not judge(chosen)["settled"])):
        last: list[dict] = []
        for _ in range(3):  # a size whose mesh passes the ceiling lowers what fits, and the three are sought again above it
            over = len(too_large)
            finest = finest_fitting(fits, series[-1]["size_mm"] if series else size0)
            last = []
            for step in (RATIO**2, RATIO, 1.0):
                made = entry(finest * step)
                if made is None:
                    break
                last.append(made)
            if len(last) == 3 or len(too_large) == over:
                break
        chosen = last if len(last) == 3 else series[-3:]
    if not chosen:
        return first
    found = judge(chosen)
    answered = solved[chosen[-1]["size_mm"]]
    if answered is not first:
        carry_holes(first, answered)
    coarser = chosen[-1]["size_mm"] >= size0 * (1 - 1e-9) and chosen[0]["size_mm"] > size0 * (1 + 1e-9)
    check = (factor_check if buckling else study_check)(chosen, found, series, limit, most, bool(refused), capped, answered,
                                                       time.perf_counter() - began, coarser=coarser)
    if len(chosen) >= 2 and chosen[0]["size_mm"] > chosen[-1]["size_mm"]:
        finest, tighter = chosen[-1]["size_mm"], (chosen[0]["size_mm"] / chosen[-1]["size_mm"]) ** 2
        with timed("corner_check_s"):  # what the check costs where it solves nothing again: the bound alone
            share = tie_share_of(answered, tighter)

        def again() -> Solved:
            return run(step_path, part_map, setup, None, workdir, ccx, None, None, model=answered.model,
                       drilling=facet_shell.DRILLING * tighter)

        corners = (factor_corner_check(entries[finest]["factors"]["lowest"], tighter, again, share=share) if buckling
                   else corner_check(entries[finest], points, float(found.get("clear_mm") or 0.0), tighter, again, share=share))
        joined(check, corners, FACTOR_WORDS if buckling else DISPLACEMENT_WORDS)
    name = BUCKLING_CHECK if buckling else DISPLACEMENT_CHECK
    answered.answer["checks"] = [c for c in answered.answer["checks"] if c.get("name") != name] + [check]
    if not isinstance(answered, Solved):  # a test's stand-in for a solve
        return answered
    # the two coarser meshes judged, which show how far a buckling factor read beside the answer still falls (`part_beside`)
    return replace(answered, coarser=tuple(solved[e["size_mm"]] for e in chosen[:-1] if e["size_mm"] > chosen[-1]["size_mm"]))


def settle_pull(first: Solved, run: Callable[..., Solved], step_path: Path | str, part_map: dict, setup: dict,
                workdir: Path | str | None, ccx: str | None, most_elements: int | None,
                on_stage: Callable[[str], None] | None, since: float | None = None) -> Solved:
    """A part pulled to failure by a support that moves, solved on the two coarser meshes too, and its largest force judged on three
    (see the module). Returns the finest of the three judged, its check of the ultimate load joined with the study's. `since`: when the
    part's solve began (`time.perf_counter`), what its time is counted from."""
    from .part_damage import NOT_ENDED, pulled_words

    (on_stage or (lambda _: None))(REFINE_STAGE)
    began = time.perf_counter()
    size0, rows0, round_a_hole = first.model.element_size_mm, first.model.across, first.model.round_a_hole
    rule = f"the answer's {size0:g} mm, {RATIO:g} times a step, to see whether the largest force of the pull settles"
    plies_of = {wall: len(region.plies) for region in first.setup.regions for wall in region.walls}
    most = most_elements_for(most_elements or STUDY_MOST, [plies_of[wall["id"]] for wall in part_map["walls"]],
                             [float(wall["area_mm2"]) for wall in part_map["walls"]])
    solved: dict[float, Solved] = {sized(size0): first}
    series: list[dict] = []
    since = began - float(first.answer.get("seconds") or 0.0) if since is None else since
    untimely: str | None = None  # the finer mesh the job's time did not hold
    # an answer whose elements could not lie along its fibres, or not in time, is judged on meshes laid as its own is
    rings = {} if getattr(first.model, "not_along", None) is None else {"in_rings": first.model.not_along}

    def in_time(_: str) -> None:
        if time.perf_counter() - since > PULL_STOP_S:
            raise OutOfTime

    def entry(size: float, done: Solved, seconds: float) -> dict:
        found = done.answer["progressive"]
        pull, fibre = found["moved"][0], found.get("first_fibre_failure")
        return {"size_mm": size, "rows": max(done.model.laid_across.values(), default=0), "elements": int(done.answer["mesh"]["elements"]),
                "seconds": round(seconds, 2), "largest_force_n": float(pull["largest_force_n"]), "at_move_mm": float(pull["at_move_mm"]),
                "first_fibre_force_n": None if fibre is None else float(fibre["force_n"]),
                "softens": found.get("element_needed_mm") is None and found.get("stopped") not in NOT_ENDED, "spread": found.get("stopped") in NOT_ENDED,
                "needed_mm": found.get("element_needed_mm")}

    def tried(size: float, stage: Callable[[str], None] | None = None) -> dict | None:
        size = sized(size)
        started = time.perf_counter()
        try:
            solved[size] = run(step_path, part_map, setup, size, workdir, ccx, most_elements, stage, round_a_hole=round_a_hole,
                               size_rule=rule, across=rows_at(size, size0, rows0), **rings)
        except PartSolveRefused:  # a mesh the mesher cannot make, or one past the ceiling: the series does without it
            return None
        return entry(size, solved[size], time.perf_counter() - started) if pulled(solved[size]) else None

    # a wall laid along its fibres in rows lower than the size asked takes the same rows at a coarser one: the same mesh, which tells nothing
    laid = getattr(first.model, "along", None) or {}
    alike = any(rows.high < size0 * (1 - 1e-9) for rows in laid.values())
    for step in range(0 if alike else COARSER, 0, -1):  # the coarser meshes, the coarsest first: each a fraction of the answer's cost,
        try:  # which is most of the job's time where its elements lie along the fibres
            made = tried(size0 * RATIO**step, in_time if laid else None)
        except OutOfTime:
            untimely = "the coarser meshes were left out, since they ran past the time of a job"
            break
        if made is not None:
            series.append(made)
    series.append(entry(sized(size0), first, float(first.answer.get("seconds") or 0.0)))
    size, finer = size0, 0
    # one more where the answer's own elements were too long to soften, so that three finer ones may be judged; not where the break
    # starts at one place, which no number of meshes settles
    most_finer = PULL_FINER + bool(series[-1]["needed_mm"] and not first.answer["progressive"].get("break_starts_at_one_place"))
    # none is tried past a mesh over whose rows the break spread, which a finer one does the more, nor where even the finest that would
    # be tried is longer than the plies can soften in (ADR-0205 amendment 6)
    while not alike and untimely is None and sum(e["softens"] for e in series) < 3 and finer < most_finer and not series[-1]["spread"]:
        if series[-1]["needed_mm"] and size / RATIO ** (most_finer - finer) > series[-1]["needed_mm"]:
            break
        size = size / RATIO
        if expected_elements(part_map, size, round_a_hole) + narrow_elements(part_map, size, rows_at(size, size0, rows0)) > most:
            break
        # its time as the last mesh's grew over the one before, never less than its elements grow
        last, before = series[-1]["seconds"], series[-2]["seconds"] if len(series) > 1 else 0.0
        grows = max(RATIO**2, last / before) if before > 0 else RATIO**4
        if time.perf_counter() - since + last * grows > PULL_START_S:
            untimely = f"a finer mesh of {size:.3g} mm was not started, since the time of a job would not have held it"
            break
        try:
            made = tried(size, in_time)
        except OutOfTime:
            untimely = f"a finer mesh of {size:.3g} mm was stopped, since it ran past the time of a job, and has no load"
            break
        if made is None:
            break
        series.append(made)
        finer += 1
    chosen = [e for e in series if e["softens"]][-3:] or series[-1:]
    answered = solved[chosen[-1]["size_mm"]]
    found = judged_pull(chosen)
    progressive = answered.answer["progressive"]
    check = next(c for c in answered.answer["checks"] if c.get("name") == PULL_CHECK)
    study = pull_study(chosen, found, series, progressive, part_map, setup, time.perf_counter() - began, own=answered is first,
                       untimely=untimely)
    # a part that bent away short of its break has no largest force for its meshes to settle (ADR-0205 amendment 8)
    judged = check["says"] if progressive["stopped"] == "bent" else f"{check['says']}; {study['says']}"
    check.update({"settled": bool(check.get("settled")) and study["settled"], "says": judged,
                  "meshes": study["meshes"], "quantities": study["quantities"], "left": study["left"], "mark": hole_study.SETTLED,
                  "ratio": RATIO, "study_seconds": study["seconds"], "begins_at": study["begins_at"]})
    progressive["ultimate_settled"] = check["settled"]
    progressive["meshes"] = study["meshes"]
    progressive["meshes_settled"] = study["settled"]
    progressive["says"] = pulled_words(progressive, progressive["element_needed_mm"] is None, progressive["element_needed_mm"],
                                       progressive["may_read_high_measured_percent"] is not None, study=study["says"])
    return answered


def judged_pull(three: list[dict]) -> dict:
    """The estimate on three meshes of a pull's largest force and of the move it is at, each judged against itself by
    `share_estimate`; settled when both are. Fewer than three cannot be estimated."""
    if len(three) < 3:
        return {"settled": False, "quantities": [], "left": None, "order": None}
    sizes = [e["size_mm"] for e in three]
    quantities = []
    for what, key in (("largest force", "largest_force_n"), ("its move", "at_move_mm")):
        values = [e[key] for e in three]
        quantities.append({"what": what, "values": [round(v, 6) for v in values],
                           **share_estimate(values, sizes, abs(values[-1]) or 1.0, PULL_QUANTITY)})
    lefts = [q["left"] for q in quantities]
    worst = max(quantities, key=lambda q: math.inf if q["left"] is None else q["left"])
    return {"settled": all(q["settled"] for q in quantities), "quantities": quantities,
            "left": None if any(v is None for v in lefts) else max(lefts), "order": worst.get("order")}


def pull_study(chosen: list[dict], found: dict, series: list[dict], progressive: dict, part_map: dict, setup: dict,
               seconds: float, own: bool = True, untimely: str | None = None) -> dict:
    """What the study of a pull's meshes says: the forces it read, the error left, whether the largest force settled, and where it did
    not, where the fibres first break if that is a point whose stress has no value in the model. `own`: the finest judged is the mesh
    the part was first solved on. Where the break starts at one place every mesh may read high alike (`part_damage.ONE_PLACE_HIGH`,
    ADR-0205 amendment 10), so meshes that agree settle nothing there and the change between them is not given as the error left.
    `untimely`: the finer mesh the job's time did not hold, in words."""
    one_place = bool(progressive.get("break_starts_at_one_place"))
    settled = bool(found["settled"]) and len(chosen) == 3 and not one_place
    at = ", ".join(f"{e['size_mm']:.3g}" for e in chosen)
    forces = ", ".join(f"{e['largest_force_n']:,.5g}" if e["largest_force_n"] < 1e5 else f"{e['largest_force_n']:,.0f}" for e in chosen)
    moves = ", ".join(f"{e['at_move_mm']:.4g}" for e in chosen)
    of = f"the largest force read {forces} N at moves of {moves} mm with elements of {at} mm"
    left = found.get("left")
    estimated = ("the three do not move one way with shrinking steps, so the error left cannot be estimated" if left is None
                 else f"the error left in the last is estimated at {100 * left:.2g} % of it")
    if one_place:
        left = None
        estimated = "how near they are to one another does not show how far they are from the right force where a break starts at one place"
    fibre, begins = progressive.get("first_fibre_failure"), None
    if fibre is not None and not settled:
        point, reach = np.asarray(fibre["at_mm"], dtype=float), NEAR_ELEMENTS * chosen[-1]["size_mm"]
        begins = next((words for what, words, a, b, _ in _singular_places(part_map, setup)
                       if what == "support end" and _distance(point, a, b) <= reach), None)
    grips = "" if begins is None else (
        f"; its fibres first break at {begins}, where the stress rises each time the mesh is refined, so the break begins earlier on a "
        "finer mesh: where the test holds the part free to narrow, hold it along the pull alone there, or model its tabs")
    too_long = [e for e in series if not e["softens"]]
    if len(chosen) < 3:
        says = (f"the largest force is one mesh's, not known to have settled: {of}, and too few meshes could be solved whose elements "
                "are short enough for their plies to soften in" + ("" if untimely is None else f": {untimely}") + grips)
    elif settled:
        says = (f"solved on {'two coarser meshes as well' if own else 'three meshes'}, the largest force had settled: {of}, and "
                f"{estimated}, under the {100 * hole_study.SETTLED:g} % taken as settled")
    else:
        values = [e["largest_force_n"] for e in chosen]
        spread = (max(values) - min(values)) / abs(values[-1])
        says = (f"solved on three meshes, the largest force has not settled: {of}, within {100 * spread:.2g} % of one another, and "
                f"{estimated}"
                + ("" if left is None else f", past the {100 * hole_study.SETTLED:g} % taken as settled")
                + grips)
        if fibre is not None and fibre.get("when") == "before":
            says += (f"; the fibres first broke at {fibre['force_n']:,.5g} N, before the largest force, and the part carried more "
                     "as the break spread, a rise that grows as the elements shrink: the force at the first fibre break is the "
                     "steadier number")
    if too_long:
        listed = ", ".join(f"{e['size_mm']:.3g} mm ({e['largest_force_n']:,.5g} N)" for e in too_long if e not in chosen)
        if listed:
            says += (f"; solved too and left out: {listed}, where the elements are longer than the plies can soften in where the failure "
                     "gathers, or the break spread")
    keep = ("size_mm", "rows", "elements", "seconds", "largest_force_n", "at_move_mm", "first_fibre_force_n")
    judged = ("what", "values", "monotone") if one_place else ("what", "values", "left", "order", "order_used", "safety", "monotone", "settled")
    return {"settled": settled, "says": says, "meshes": [{k: e[k] for k in keep} for e in chosen], "left": left, "begins_at": begins,
            "quantities": [{k: q.get(k) for k in judged} for q in found["quantities"]],
            "seconds": round(seconds, 1)}


def steady(before: Solved, last: Solved, part_map: dict, setup: dict) -> bool:
    """Whether a series may end on `last` before the size the study used to end on (ADR-0182 amendment 19): its mesh is fine enough
    beside the part's small features (the mesh check, which a finer mesh could pass where this one does not); no wall's lowest strength
    ratio lies within the standing's reach of a singular point (`part_standing`, a reach in elements, so a finer mesh can clear it; a
    standing that cannot be read is not steady); and every wall's lowest strength ratio is within `hole_study.SETTLED` of the one the
    mesh before it read. The displacement's own estimate is the caller's. This settles no strength ratio: it only keeps the study from
    ending early on a mesh whose stresses still move or cannot be trusted where a finer one's could, and there it goes on to the meshes
    it always solved."""
    if any(check.get("name") == MESH_CHECK and not check.get("passed") for check in last.answer.get("checks") or []):
        return False
    standing = standing_of(last.answer, part_map, setup)
    if standing is None or any(check["name"] == "singular point" and check["verdict"] == "warn" for check in standing["checks"]):
        return False
    earlier = {wall["id"]: wall.get("lowest_strength_ratio") for wall in before.answer["walls"]}
    for wall in last.answer["walls"]:
        now, then = wall.get("lowest_strength_ratio"), earlier.get(wall["id"])
        if (now is None) != (then is None):
            return False
        if now is not None and abs(now - then) > hole_study.SETTLED * abs(now):
            return False
    return True


def tie_share_of(answered: Solved, tighter: float) -> float | None:
    """`facet_shell.tie_share` of the answer's own solution for the penalty `tighter` times larger: the most, in the energy norm, the
    corners' solve could move it by; None where the solve kept no solution of our shell's (a stand-in's). A buckling answer's is the
    larger of its static solution's and its mode 1's (ADR-0202 amendment 4): the firmer tie stiffens the mode by its share squared at
    most, as the mode's energy over its stiffness says, and moves the membrane forces the mode is found on by the solution's."""
    solution = getattr(answered, "facet", None)
    if solution is None:
        return None
    share = facet_shell.tie_share(solution, facet_shell.DRILLING * tighter)
    mode = getattr(answered, "mode_facet", None)
    if buckled(answered):
        if mode is None:
            return None
        share = max(share, facet_shell.tie_share(mode, facet_shell.DRILLING * tighter))
    return share


def corner_check(made: dict, points: list[np.ndarray], clear_mm: float, tighter: float, again: Callable[[], Solved],
                 share: float | None = None) -> dict:
    """Whether the series judged one model on its meshes (ADR-0182 amendments 10 and 11, fea/docs/theory.md Section 20.11). Our
    shell ties a wall's rotation about its normal, which at a fold is the other wall's bending rotation, to the wall's own rotation in
    its plane: beside a fold by a grip that holds as the elements shrink (`facet_shell.FOLD_GRIP`), elsewhere by a penalty per unit
    area (`facet_shell.DRILLING`), which loosens a joint as they shrink. The finest mesh (`made`, its entry in the series) is solved
    again by `again` with the penalty `tighter` times larger, the square of the first judged size over the finest, which ties any joint
    the penalty holds as firmly as on the first; the share its largest displacement, read where the study reads it, moves by. A part
    whose joints are all folds hardly moves; one that moves by more than `hole_study.SETTLED` mixed the mesh with the joint.

    Where the penalty holds nothing in the answer itself, the mesh is not solved again (ADR-0182 amendment 18): `share`
    (`tie_share_of`) bounds, in the energy norm, how far the firmer penalty could move the solution, and at `TIE_AT_REST` or under,
    round-off, the second solve would return the first. A flat part bent out of its plane is one: it has no joint. The check then
    passes with `moved` 0 and `solved_again` False, and says so."""
    started = time.perf_counter()
    largest, _ = largest_away(made, points, clear_mm)
    if share is not None and share <= TIE_AT_REST:
        return {"passed": True, "moved": 0.0, "tighter": round(float(tighter), 6), "largest_mm": round(largest, 6),
                "held_mm": round(largest, 6), "mark": hole_study.SETTLED, "seconds": round(time.perf_counter() - started, 2),
                "solved_again": False, "tie_share": float(share)}
    with timed("corner_check_s"):
        solved = again()
    held, _ = largest_away({"moved": np.linalg.norm(solved.displacements, axis=1) / MM, "nodes": made["nodes"]}, points, clear_mm)
    moved = abs(held - largest) / max(abs(largest), 1e-300)
    return {"passed": bool(moved <= hole_study.SETTLED), "moved": float(moved), "tighter": round(float(tighter), 6),
            "largest_mm": round(largest, 6), "held_mm": round(held, 6), "mark": hole_study.SETTLED,
            "seconds": round(time.perf_counter() - started, 2), "solved_again": True,
            **({} if share is None else {"tie_share": float(share)})}


def factor_corner_check(factor: float | None, tighter: float, again: Callable[[], Solved], share: float | None = None) -> dict:
    """`corner_check` for a buckling answer (ADR-0202 amendment 4): `factor` the finest mesh's lowest buckling factor, and the share it
    moves by when `again` solves that mesh with the penalty `tighter` times larger; not solved again where `share` is at rest."""
    started = time.perf_counter()
    if share is not None and share <= TIE_AT_REST:
        return {"passed": True, "moved": 0.0, "tighter": round(float(tighter), 6), "factor": factor, "held_factor": factor,
                "mark": hole_study.SETTLED, "seconds": round(time.perf_counter() - started, 2), "solved_again": False, "tie_share": float(share)}
    with timed("corner_check_s"):
        held = factors_of(again())["lowest"]
    moved = None if factor is None or held is None else abs(held - factor) / max(abs(factor), 1e-300)
    return {"passed": moved is not None and moved <= hole_study.SETTLED, "moved": moved, "tighter": round(float(tighter), 6),
            "factor": factor, "held_factor": held, "mark": hole_study.SETTLED, "seconds": round(time.perf_counter() - started, 2),
            "solved_again": True, **({} if share is None else {"tie_share": float(share)})}


# what the corners' check judges, what it reads, and what a tie that carries nothing leaves as it was: in a static answer, and in a
# buckling answer (ADR-0202 amendment 4)
DISPLACEMENT_WORDS = ("the displacement", "its largest displacement", "moves no displacement")
FACTOR_WORDS = ("the lowest buckling factor", "its lowest buckling factor", "changes no buckling factor")


def joined(check: dict, corners: dict, words: tuple[str, str] = DISPLACEMENT_WORDS) -> None:
    """The corners' check put in the displacement's: where it moved the displacement past the mark, the study's estimate is no measure
    of the mesh's error, so the check does not pass, states no error left and says the displacement is not known to better than how the
    part's corners are modelled, saying what the meshes read but not the estimate, which is kept beside it as the series gave it. The
    corners' check says its own sentence in either case. `words`: what is judged and what is read (`FACTOR_WORDS` for a buckling
    answer's lowest factor)."""
    what, read, unmoved = words
    check["corners"] = corners
    if corners.get("solved_again") is False:  # nothing for a firmer joint to move: said as it is, with no solve to report
        corners["says"] = ("no joint between walls is held by the tie that loosens as the elements shrink: in this answer the tie carries "
                           f"nothing, so holding it as firmly as on the first mesh {unmoved}, and the finest mesh was not solved again")
        return
    moved = corners["moved"]
    by = "an amount not known" if moved is None else "less than 0.01 %" if moved < 1e-4 else f"{100 * moved:.2g} %"
    said = f"solved again with each joint between walls held as firmly as on the first mesh, {read} moves by {by}"
    corners["says"] = f"{said}, {'within' if corners['passed'] else 'past'} the {100 * hole_study.SETTLED:g} %"
    if corners["passed"]:  # the study's own words stand
        return
    corners["left"], corners["rough"] = check["left"], check["rough"]
    check.update({"passed": False, "settled": False, "left": None, "rough": False,
                  "says": (f"refined whole: {check['read']}; but {said}, past the {100 * hole_study.SETTLED:g} %: where walls meet, our shell's "
                           "joint loosens as the elements shrink, so the meshes judged differ in their joints as well as their size, and "
                           f"{what} is not known to better than how the part's corners are modelled")})


def finest_fitting(fits: Callable[[float], bool], start: float) -> float:
    """The smallest element size between `start`, a size solved within the ceiling, and `start` over `RATIO` that keeps the part within
    it (`fits` grows false as the size falls), found to a thousandth of `start`; `start` itself where nothing finer fits."""
    low, high = start / RATIO, start
    if fits(low):
        return low
    while high - low > 1e-3 * start:
        middle = 0.5 * (low + high)
        low, high = (low, middle) if fits(middle) else (middle, high)
    return high


def largest_away(made: dict, points: list[np.ndarray], clear_mm: float) -> tuple[float, int]:
    """The largest displacement of a solve, mm, and its node, among the nodes more than `clear_mm` from every point force."""
    moved = made["moved"]
    keep = np.ones(moved.shape[0], dtype=bool)
    for point in points:
        keep &= np.linalg.norm(made["nodes"] - point, axis=1) / MM > clear_mm
    if not keep.any():
        keep[:] = True
    k = int(np.flatnonzero(keep)[np.argmax(moved[keep])])
    return float(moved[k]), k


def share_estimate(values: list[float], sizes: list[float], scale: float, quantity: str = QUANTITY) -> dict:
    """`hole_study.estimate` of three values, its error left a share of `scale`, the largest displacement, not of the value itself;
    and, for three that turn back, settled only when the most the rule would estimate from steps that size, at its least order and
    larger factor of safety, is under the mark. `quantity`: what the values are in `hole_study.FORMAL_ORDERS`."""
    found = hole_study.estimate(values, sizes, quantity=quantity) or {"left": None, "monotone": False, "order": None}
    found = dict(found)
    last = abs(values[-1])
    if found.get("left") is not None:
        found["left"] = float(found["left"] * (last or 1.0) / scale) if last else 0.0
    if not found.get("monotone"):
        steps = max(abs(b - a) for a, b in zip(values[-3:], values[-2:]))
        r = sizes[-2] / sizes[-1]
        bound = hole_study.SAFETY_UNSURE * steps / (r**hole_study.LEAST_ORDER - 1.0) / scale
        found["bound"] = float(bound)
        found["left"] = float(bound) if bound < hole_study.SETTLED else None
    found["settled"] = found["left"] is not None and found["left"] < hole_study.SETTLED
    return found


def judged(three: list[dict], points: list[np.ndarray]) -> dict:
    """The estimate on three meshes of the series: the largest displacement more than `POINT_CLEAR` of their coarsest elements from
    every point force, and each probe's, each as a share of that largest on the finest; settled when every one is."""
    clear = POINT_CLEAR * max(e["size_mm"] for e in three) if points else 0.0
    sizes = [e["size_mm"] for e in three]
    largest = [largest_away(e, points, clear) for e in three]
    scale = largest[-1][0]
    quantities = []
    if scale <= 0.0:  # nothing moves: nothing to settle
        return {"settled": True, "clear_mm": clear or None, "scale_mm": 0.0, "quantities": [], "left": 0.0, "order": None}
    values = [value for value, _ in largest]
    quantities.append({"what": "largest", "values": [round(v, 6) for v in values], **share_estimate(values, sizes, scale)})
    for probe in three[-1]["probes"]:
        values = [e["probes"][probe] for e in three]
        quantities.append({"what": probe, "values": [round(v, 6) for v in values], **share_estimate(values, sizes, scale)})
    lefts = [q["left"] for q in quantities]
    left = None if any(v is None for v in lefts) else max(lefts)
    worst = max(quantities, key=lambda q: math.inf if q["left"] is None else q["left"])
    node = largest[-1][1]
    return {"settled": all(q["settled"] for q in quantities), "clear_mm": clear or None, "scale_mm": round(scale, 6),
            "at_mm": [round(float(v) / MM, 6) + 0.0 for v in three[-1]["nodes"][node]], "quantities": quantities, "left": left,
            "order": worst.get("order"), "worst": worst["what"]}


def judged_factors(three: list[dict]) -> dict:
    """The estimate on three meshes of a buckling answer's series (ADR-0202 amendment 4): its lowest factor, and the lowest of its loads
    reversed where all three found one, each judged against itself by `share_estimate` at the factor's order; settled when both are. A
    lowest factor missing from one of the three (none found there) cannot be estimated."""
    sizes = [e["size_mm"] for e in three]
    quantities = []
    for name, _, _ in FACTORS:
        values = [e["factors"][name] for e in three]
        if any(v is None for v in values):
            if name == "lowest":
                quantities.append({"what": name, "values": values, "left": None, "monotone": False, "order": None, "settled": False})
            continue
        quantities.append({"what": name, "values": [round(v, 6) for v in values],
                           **share_estimate(values, sizes, abs(values[-1]) or 1.0, FACTOR_QUANTITY)})
    lefts = [q["left"] for q in quantities]
    left = None if any(v is None for v in lefts) else max(lefts)
    worst = max(quantities, key=lambda q: math.inf if q["left"] is None else q["left"])
    return {"settled": all(q["settled"] for q in quantities), "quantities": quantities, "left": left, "order": worst.get("order"),
            "worst": worst["what"]}


def carry_holes(first: Solved, answered: Solved) -> None:
    """The holes' study's check put on the finest mesh in place of that mesh's own: the same elements round each hole, finer ones
    beyond. Where the finest reads the lowest strength ratio at a hole more than `hole_study.SETTLED` from the one the study settled on,
    the stress at the holes is not known from this mesh."""
    check = next((c for c in first.answer["checks"] if c.get("name") == HOLE_CHECK), None)
    if check is None:
        return
    carried = dict(check)
    if check.get("series") and check.get("settled"):
        before, now = part_hole_study.lowest(first), part_hole_study.lowest(answered)
        if before is not None and now is not None:
            moved = abs(now[0] - before[0]) / (abs(before[0]) or 1.0)
            carried["finest"] = {"ratio": now[0], "wall": now[1], "moved": round(moved, 6)}
            if moved > hole_study.SETTLED:
                walls = part_hole_study.holed_walls(answered)
                carried.update({"passed": False, "settled": False, "walls": walls,
                                "says": (f"{check['says']}; but on the finest mesh of the displacement's study, with as many elements round "
                                         f"each hole and finer ones beyond, it read {now[0]:.4g}, {100 * moved:.2g} % from it, so the stress at "
                                         "the holes is not known from this mesh")})
    answered.answer["checks"] = [c for c in answered.answer["checks"] if c.get("name") != HOLE_CHECK] + [carried]


def study_check(chosen: list[dict], found: dict, series: list[dict], limit: bool, most: int, refused: bool, capped: bool,
                answered: Solved, seconds: float, coarser: bool = False) -> dict:
    """The check of the part's displacement as the study leaves it, in the part-result's words. `coarser`: the three judged end on the
    answer's own size, the two before it coarser (ADR-0182 amendment 19), which the sentence says as it is."""
    settled = bool(found["settled"]) and len(chosen) == 3
    clear = found.get("clear_mm")
    away = f" more than {clear:.3g} mm from a point force" if clear else ""
    largest = next((q for q in found["quantities"] if q["what"] == "largest"), None)
    read = ", ".join(f"{v:.5g} mm" for v in (largest["values"] if largest else []))
    at = ", ".join(f"{e['size_mm']:.3g}" for e in chosen)
    probes = [q["what"] for q in found["quantities"] if q["what"] != "largest"]
    each = f", and {_and(probes)} likewise" if probes else ""
    left, order = found.get("left"), found.get("order")
    rough = left is not None and not settled and order is not None and order < ROUGH_ORDER
    estimated = ("the three do not move one way with shrinking steps, so the error left cannot be estimated" if left is None
                 else f"the error left in the last is estimated at {100 * left:.2g} % of it")
    of = f"the largest displacement{away} read {read} with elements of {at} mm{each}"
    if len(chosen) < 3:
        says = (f"refined whole until the part could not be meshed finer, the displacement has not settled: {of}, too few meshes to "
                "estimate the error left, so it is not known from this mesh")
    elif settled:
        how = ("the element size and the rows across narrow walls together" if any(e["rows"] for e in chosen)
               else f"its elements {RATIO:g} times smaller at each step")
        opened = (f"solved on two coarser meshes as well, {how.replace('smaller', 'larger')}, and the displacement had settled" if coarser
                  else f"refined whole, {how}, until the displacement settled")
        says = f"{opened}: {of}, and {estimated}, under the {100 * hole_study.SETTLED:g} % taken as settled"
    else:
        why = (f"refined whole as far as {most:,} elements allow" if limit and not refused
               else "refined whole until the part could not be meshed finer" if refused
               else f"refined whole in {len(series)} meshes, the most the study solves" if capped
               else "refined whole")
        says = (f"{why}, the displacement has not settled: {of}, and {estimated}"
                + ("" if left is None else f", past the {100 * hole_study.SETTLED:g} % taken as settled")
                + (f"; a rough estimate, since the series closes slowly (at order {order:.2g}, below {ROUGH_ORDER:g})" if rough else "")
                + ("; the displacement is not known from this mesh" if left is None else ""))
    d = answered.answer["displacement"]
    under = clear and largest is not None and d["largest_mm"] > largest["values"][-1] * (1.0 + hole_study.SETTLED)
    point = (f"; the part's largest displacement, {d['largest_mm']:.4g} mm, is under a point force, where a shell that bends with shear "
             "through its thickness moves without limit as the elements shrink: it is the mesh's, so the displacement is read more than "
             f"{clear:.3g} mm from it") if under else ""
    says += point
    keep = ("size_mm", "rows", "elements", "seconds")
    shown = [{**{k: e[k] for k in keep}, "largest_mm": v, "probes_mm": {p: round(e["probes"][p], 6) for p in probes}}
             for e, v in zip(chosen, largest["values"] if largest else [None] * len(chosen))]
    solves = None if [e["size_mm"] for e in series] == [e["size_mm"] for e in chosen] else [{k: e[k] for k in keep} for e in series]
    return {"name": DISPLACEMENT_CHECK, "passed": settled, "says": says, "read": of + point, "settled": settled, "meshes": shown, "solves": solves,
            "quantities": [{k: q.get(k) for k in ("what", "values", "left", "order", "order_used", "safety", "monotone", "settled")}
                           for q in found["quantities"]],
            "left": left, "order": order, "rough": bool(rough), "clear_mm": clear, "largest_away_mm": found.get("scale_mm"),
            "at_mm": found.get("at_mm"), "mark": hole_study.SETTLED, "ratio": RATIO, "most": most, "at_the_limit": limit,
            "capped": capped, "seconds": round(seconds, 1), "coarser": bool(coarser)}


def factor_check(chosen: list[dict], found: dict, series: list[dict], limit: bool, most: int, refused: bool, capped: bool,
                 answered: Solved, seconds: float, coarser: bool = False) -> dict:
    """`study_check` for a buckling answer (ADR-0202 amendment 4): the check of its lowest buckling factor as the study leaves it, in the
    part-result's words, named `BUCKLING_CHECK`."""
    settled = bool(found["settled"]) and len(chosen) == 3
    values = {q["what"]: q["values"] for q in found["quantities"]}

    def figures(what: str) -> str:
        return ", ".join("none" if v is None else f"{v:.5g}" for v in values[what])

    at = ", ".join(f"{e['size_mm']:.3g}" for e in chosen)
    of = (f"the lowest buckling factor read {figures('lowest')} with elements of {at} mm"
          + (f", and with the loads reversed {figures('reversed')}" if "reversed" in values else ""))
    left, order = found.get("left"), found.get("order")
    rough = left is not None and not settled and order is not None and order < ROUGH_ORDER
    estimated = ("the three do not move one way with shrinking steps, so the error left cannot be estimated" if left is None
                 else f"the error left in the last is estimated at {100 * left:.2g} % of it")
    if len(chosen) < 3:
        says = (f"refined whole until the part could not be meshed finer, the lowest buckling factor has not settled: {of}, too few "
                "meshes to estimate the error left, so it is not known from this mesh")
    elif settled:
        how = ("the element size and the rows across narrow walls together" if any(e["rows"] for e in chosen)
               else f"its elements {RATIO:g} times smaller at each step")
        opened = (f"solved on two coarser meshes as well, {how.replace('smaller', 'larger')}, and the lowest buckling factor had settled"
                  if coarser else f"refined whole, {how}, until the lowest buckling factor settled")
        says = f"{opened}: {of}, and {estimated}, under the {100 * hole_study.SETTLED:g} % taken as settled"
    else:
        why = (f"refined whole as far as {most:,} elements allow" if limit and not refused
               else "refined whole until the part could not be meshed finer" if refused
               else f"refined whole in {len(series)} meshes, the most the study solves" if capped
               else "refined whole")
        says = (f"{why}, the lowest buckling factor has not settled: {of}, and {estimated}"
                + ("" if left is None else f", past the {100 * hole_study.SETTLED:g} % taken as settled")
                + (f"; a rough estimate, since the series closes slowly (at order {order:.2g}, below {ROUGH_ORDER:g})" if rough else "")
                + ("; the lowest buckling factor is not known from this mesh" if left is None else ""))
    keep = ("size_mm", "rows", "elements", "seconds")
    shown = [{**{k: e[k] for k in keep}, "factor": e["factors"]["lowest"],
              **({"reversed_factor": e["factors"]["reversed"]} if "reversed" in values else {})} for e in chosen]
    solves = None if [e["size_mm"] for e in series] == [e["size_mm"] for e in chosen] else [{k: e[k] for k in keep} for e in series]
    return {"name": BUCKLING_CHECK, "passed": settled, "says": says, "read": of, "settled": settled, "meshes": shown, "solves": solves,
            "quantities": [{k: q.get(k) for k in ("what", "values", "left", "order", "order_used", "safety", "monotone", "settled")}
                           for q in found["quantities"]],
            "left": left, "order": order, "rough": bool(rough), "mark": hole_study.SETTLED, "ratio": RATIO, "most": most,
            "at_the_limit": limit, "capped": capped, "seconds": round(seconds, 1), "coarser": bool(coarser)}
