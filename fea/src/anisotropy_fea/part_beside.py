"""Whether a part buckles before its plies fail, found beside every answer that judges plies alone (ADR-0202 amendment 7).

A static answer gives the strength ratio its first ply fails at, and a part's plies followed to failure the load they carry. Neither
sees a thin wall bend away first. `part_pressed` said so where the loads push a wall, by the size of the push against the wall's own
force; a wall mostly pulled can buckle too, and no share of its force tells it. So the answer's own solution on our shell, the
stiffness and the membrane forces it already holds, is asked for the lowest factor on its loads that buckles the part
(`facet_modes.buckling_modes`), as a buckling analysis is.

It is asked only as far as it matters: up to `FAR` times L, the factor the plies carry (`carries`; the lowest of its load cases', since
the part has failed at the first of them), by one factorization where there is none. A factor f below L is said before L: past f the
part bends out of its shape, which a linear answer does not follow. It may carry more once it has buckled, as a pulled sheet that
wrinkles beside a hole does; how much is another analysis's question.

A mesh too coarse for a wave is too stiff in it, and gives its factor high or not at all. So no factor is said, and no part cleared, on
the word of one mesh:

- `reach` is the factor up to which a mesh holds every wave a wall can buckle in, two elements to the half wave (`facet_modes.reach`,
  a bound by the wall's own bending stiffness and force, which no search on that mesh could show). None found clears the part only up
  to there; and a factor found counts only where no shorter wave could lie under it unseen.
- The error left in a factor is what the same loads on two coarser meshes, those of the displacement's study where it solved them, give
  by the rule that settles a part's own buckling (`part_settle.share_estimate`).

Where one of the two does not hold, the loads are solved again on finer meshes, for this question alone, up to `FINER_MOST` elements.
Neither goes on past `LIMIT_S` seconds, so the answer is never lost to its check. What is still not shown then is said: a factor is "no more than", and one above L does not clear the part.

The answer's check `buckling` holds `run` True, `factor` (None where there is none up to `searched_to`), `strength` L, `first` True
where the part buckles before its plies fail, `settled` whether the meshes show the factor (or that there is none) to `CLOSE`, `case`
the load case it speaks for, `strength_case` the one L is of, `case_first` True where that case buckles the part before its own plies
fail, `walls` where its mode moves most, `left` the error left in the factor as a share of it, and `size_mm` the elements it was found on.
Where our shell holds no solution of the answer (walls solved in CalculiX, or as solid layers) the check of `part_pressed` stands.
"""

from __future__ import annotations

import math
import time
from collections.abc import Callable
from dataclasses import dataclass

from .facet_modes import buckling_modes, reach
from .mesh import KernelError
from .part_pressed import CHECK, JUDGED
from .part_settle import FACTOR_QUANTITY, RATIO, share_estimate
from .part_solve import PartSolveRefused, Solved, _round

FAR = 10.0  # the factor is looked for up to this many times the one the plies carry: past it the plies fail long before
COARSER = 2  # the meshes coarser than a factor's own that show how far it still falls: with its own, the three an estimate takes
SEEN = 2.0  # a wave a mesh holds two elements to the half wave is found on it under this many times its factor: (tan x / x)^2 = 1.62, x = pi / 4
CLOSE = 0.05  # a factor whose meshes leave no more than this share of it is said as it is; past it, as the most it can be
LIMIT_S = 240.0  # seconds the check is given: past it no other mesh is solved or searched, and what is not shown by then is said to be so
FINER_MOST = 12_000  # the most elements of a mesh solved for this question alone, a few seconds each: a cost limit, ending in "not known"


@dataclass(frozen=True)
class Loading:
    """One loading of a solve that is judged for buckling: the load case's id (None for a setup with none), our shell's solution of it,
    and the factor on it that its plies carry (None where no ply has a strength)."""

    case: str | None
    facet: object
    carries: float | None


def carries(answer: dict) -> float | None:
    """The factor on the loads that an answer says its plies carry: the largest load followed to, or the first ply failure where the
    plies were not followed past it, or the lowest strength ratio of a ply or a core."""
    found = answer.get("progressive") if answer.get("analysis") == "progressive" else None
    if isinstance(found, dict):
        for key in ("ultimate_factor", "first_failure_factor"):
            if found.get(key) is not None:
                return float(found[key])
    ratios = [row.get("lowest_strength_ratio") for row in answer.get("walls") or []]
    ratios += [row.get("strength_ratio") for row in answer.get("core_shear") or []]
    rated = [float(r) for r in ratios if r is not None]
    return min(rated) if rated else None


def loadings(solved: Solved) -> list[Loading]:
    """The loadings to judge: each load case of a setup that has them, else the answer's own."""
    if solved.cases:
        return [Loading(case, facet, strength) for case, facet, strength in solved.cases]
    return [] if solved.facet is None else [Loading(None, solved.facet, carries(solved.answer))]


def lowest_factor(solved: Solved, facet, far: float, guess: float | None = None) -> tuple[float | None, dict | None]:
    """The lowest factor up to `far` on a solution's loads that buckles the part, and where its mode moves most; (None, None) where there
    is none. `guess` is the factor a coarser mesh gave."""
    from .part_modes import moves_most
    from .part_shell import our_holds, our_shell

    model, stated = solved.model, solved.setup
    _, held, axes = our_holds(model, stated, our_shell(model, stated))
    found = buckling_modes(facet, list(held), 1, ties=model.ties, glued=model.glued, axes=axes, far=far, guess=guess)
    if not len(found.factors):
        return None, None
    return float(found.factors[0]), moves_most(model, facet.shell, facet.shell.node_count, found.shapes[0])


@dataclass(frozen=True)
class Found:
    """One loading's lowest factor on one mesh (None: none up to the factor searched), where its mode moves most, and the mesh's `reach`."""

    factor: float | None
    moves: dict | None
    reach: float
    size_mm: float


def judge(solved: Solved, on: Callable[[int], Solved | None], until: float = math.inf) -> dict | None:
    """The check of an answer's buckling, or None where our shell holds no solution of it. `on(k)` gives the same loads solved on a mesh k
    steps of `RATIO` coarser than the answer's, finer where k is below 0, or None where there is none. Past `until`, on the monotonic
    clock, no further load case is judged: it is said not to be known."""
    if solved.setup.analysis not in JUDGED:
        return None
    all_of = loadings(solved)
    rated = [each for each in all_of if each.carries is not None]
    lowest = min(rated, key=lambda each: each.carries) if rated else None
    strength = None if lowest is None else lowest.carries
    unasked = {"factor": None, "moves": None, "far": 0.0, "left": None, "size_mm": solved.model.element_size_mm, "settled": False, "holds": False,
               "unasked": True}
    rows = [{**(_followed(solved, loading, max(1.0, strength or 1.0), on) if time.monotonic() < until else unasked), "case": loading.case,
             "own": loading.carries, "strength": strength, "strength_case": None if lowest is None else lowest.case} for loading in all_of]
    if not rows:
        return None
    chosen = min(rows, key=_order)
    return _check({**chosen, "settled": all(row["settled"] for row in rows)}, solved.setup.analysis, moves=not solved.setup.loads)


def _followed(solved: Solved, loading: Loading, need: float, on: Callable[[int], Solved | None]) -> dict:
    """One loading's lowest factor, on the answer's mesh and on finer ones until it is shown (see the module): the factor or None, the
    mesh's `far`, the factor up to which none is shown, the error `left`, and whether it is `settled` and `holds`, `need` the larger of
    1 and the factor the plies carry."""
    far, held = SEEN * FAR * need, {}

    def look(k: int, guess: float | None) -> Found | None:
        if k not in held:
            other = on(k)
            mine = None if other is None else next((each for each in loadings(other) if each.case == loading.case), None)
            try:
                held[k] = None if mine is None else _found(other, mine.facet, far, guess)
            except KernelError:  # a fault of that mesh's search: the others stand
                held[k] = None
        return held[k]

    # the coarsest mesh is asked first, a few per cent of the work: its factor starts the answer's own search just under the lowest
    coarsest = look(COARSER, None)
    held[0] = _found(solved, loading.facet, far, None if coarsest is None else coarsest.factor)
    k = 0
    while True:
        now = held[k]
        row = {"factor": now.factor, "moves": now.moves, "far": min(FAR * need, now.reach), "left": None, "size_mm": now.size_mm}
        if now.factor is None or (now.factor > FAR * need and now.reach >= need):
            row |= {"factor": None, "moves": None, "settled": now.reach >= need, "holds": now.reach >= need}
        else:
            seen = now.reach >= now.factor  # no shorter wave lies unseen under the factor found
            if seen:
                middle, coarsest = look(k + 1, now.factor), look(k + COARSER, now.factor)
                if middle is not None and coarsest is not None and middle.factor is not None and coarsest.factor is not None:
                    row["left"] = _left([coarsest.factor, middle.factor, now.factor], [coarsest.size_mm, middle.size_mm, now.size_mm])
            row["settled"] = seen and row["left"] is not None and row["left"] <= CLOSE
            row["holds"] = ((now.reach >= need and now.factor >= SEEN * need)
                            or (seen and row["left"] is not None and now.factor * (1.0 - row["left"]) > need))
        if row["settled"] or row["holds"]:
            return row
        # the next mesh: one step finer, or as many as bring the reach to the factor asked, as far as the elements allow
        wanted = min(now.factor or SEEN * need, SEEN * need)
        steps = max(1, math.ceil(math.log(max(wanted / now.reach, 1.0)) / (2 * math.log(RATIO)) - 1e-9))
        elements = loading.facet.shell.element_count * RATIO ** (-2 * k)
        while steps > 0 and elements * RATIO ** (2 * steps) > FINER_MOST:
            steps -= 1
        if steps == 0 or look(k - steps, now.factor) is None:
            return row
        k -= steps


def _found(solved: Solved, facet, far: float, guess: float | None) -> Found:
    factor, moves = lowest_factor(solved, facet, far, guess)
    return Found(factor, moves, reach(facet), solved.model.element_size_mm)


def _left(values: list[float], sizes: list[float]) -> float | None:
    """The error left in the last of three factors, the coarsest mesh's first, as a share of it; None where it is not known."""
    found = share_estimate(values, sizes, abs(values[-1]), FACTOR_QUANTITY)
    left = found["left"] if found["left"] is not None else found.get("bound")
    return None if left is None or not math.isfinite(left) else float(left)


def _first(row: dict) -> bool:
    """Whether a loading buckles the part before its plies fail: at or below their factor, or at its stated size where they have none."""
    return row["factor"] is not None and row["factor"] <= (1.0 if row["strength"] is None else row["strength"])


def _order(row: dict) -> tuple:
    """The loading an answer's one check speaks for: one that buckles before the plies fail or at its stated size, by its lowest factor;
    then one not known; then the nearest."""
    size = math.inf if row["factor"] is None else row["factor"]
    return (0, size) if _first(row) or size <= 1.0 else (1, size) if not row["holds"] else (2, size)


def _check(row: dict, analysis: str, moves: bool = False) -> dict:
    """The check in the part-result's words (see the module); `moves` where the answer has no load, and what is raised is its supports'
    stated moves."""
    factor, strength, case, own = row["factor"], row["strength"], row["case"], row["own"]
    first, holds = _first(row), row["holds"]
    plies = "its plies fail" if analysis == "progressive" else "its first ply fails"
    one = case is not None
    fails = "" if strength is None else f"{plies} at {_said(strength)} times" + (f" load case {row['strength_case']}" if one and row["strength_case"] != case else "")
    of = f"load case {case}" if one else "the stated moves" if moves else "the loads stated"
    where = "" if row["moves"] is None else f" ({row['moves']['wall']} moves most, {row['moves']['how']})"
    real = "a real part, not perfectly straight, can buckle lower"
    at = "" if factor is None else ("" if row["settled"] or (holds and not first) else "no more than ") + _said(factor)
    coarse = "" if row["settled"] or factor is None else ", and a finer mesh can bring it lower"
    case_first = bool(one and factor is not None and own is not None and factor <= own)
    # a case that buckles the part before its own plies fail, though another case fails the part's plies sooner
    alone = f"; under load case {case} alone it buckles before {plies.replace('its', 'its own')}, at {_said(own)} times" if case_first and not first else ""
    if factor is None and holds:
        says = (f"{of} buckle{'s' if one else ''} the part at no factor up to {_said(row['far'])}"
                + (f", {FAR:g} times the one {plies} at" if strength is not None and strength > 1 and row["far"] >= FAR * strength * (1 - 1e-9) else ""))
    elif factor is None:
        cause = "the time this check is given ran out before it could show" if row.get("unasked") else "this mesh is too coarse to show"
        says = (f"{cause} whether {of} buckle{'s' if one else ''} the part"
                + ("" if not fails else f" before {fails}") + ": ask for the load it buckles at" + ("" if row.get("unasked") else ", with smaller elements"))
    elif factor <= 1:
        says = (f"{of} buckle{'s' if one else ''} the part, at {at} times {'its' if one else 'their'} size{where}{coarse}"
                + ("" if first or not fails else f", after {fails}")
                + f": past that it bends out of its shape, and this answer's stresses and displacements do not follow it there; {real}")
    elif first:
        says = (f"the part buckles at {at} times {of}{where}{coarse}, before {fails}: "
                f"past {_said(factor)} it bends out of its shape, and this answer does not follow it there; {real}")
    elif holds:
        says = f"the part buckles at {at} times {of}{where}" + ("" if not fails else f", after {fails}") + f"{alone}; {real}"
    else:
        says = (f"the part buckles at {_said(factor)} times {of} on this mesh{where}, and a finer mesh can bring it lower"
                + ("" if not fails else f", so whether that is before {fails} is not known") + f"{alone}: ask for the load it buckles at")
    return {"name": CHECK, "passed": holds and not first and (factor is None or factor > 1), "run": True,
            "factor": None if factor is None else _round(factor), "first": first, "settled": bool(row["settled"]),
            "strength": None if strength is None else _round(strength), "strength_case": row["strength_case"], "case_first": case_first,
            "searched_to": _round(row["far"]) if factor is None else None, "left": None if row["left"] is None else _round(row["left"]),
            "size_mm": _round(row["size_mm"]), "case": case,
            "walls": [] if row["moves"] is None else [row["moves"]["wall"]], "at_mm": None if row["moves"] is None else row["moves"]["at_mm"],
            "says": says}


def _said(factor: float) -> str:
    return f"{factor:.3g}"


def put_beside(solved: Solved, again: Callable[[float], Solved]) -> None:
    """The answer with its check of buckling (`judge`), in place of the one that says a pushed wall was not checked. `again(size)` solves
    the setup's loads as a static setup with elements of that size, mm, where the study of the answer holds no such mesh. A solve
    that cannot be judged keeps the check it had, or, where it had none, says it was not checked."""
    made: dict[int, Solved | None] = {k: mesh for k, mesh in enumerate(reversed(solved.coarser), start=1)}
    until = time.monotonic() + LIMIT_S

    def on(k: int) -> Solved | None:
        if time.monotonic() > until:  # the job's own time is the answer's: this check may not take it all
            return None
        if k not in made:
            try:
                made[k] = again(solved.model.element_size_mm * RATIO**k)
            except (PartSolveRefused, KernelError):  # a part too small to mesh coarser, or too large to mesh finer
                made[k] = None
        return made[k]

    answer = solved.answer
    try:
        check = judge(solved, on, until)
    except KernelError as exc:
        return not_found(answer, str(exc))
    if check is not None:
        answer["checks"] = [c for c in answer["checks"] if c.get("name") != CHECK] + [check]


def not_found(answer: dict, why: str) -> None:
    """An answer whose buckling could not be looked for: the check it had (`part_pressed`), or one that says it was not checked."""
    check = next((c for c in answer["checks"] if c.get("name") == CHECK), None)
    if check is None:
        check = {"name": CHECK, "passed": False, "run": False, "walls": [],
                 "says": f"whether the part buckles before its plies fail was not checked ({why}): ask for the load it buckles at"}
        answer["checks"].append(check)
    check["why"] = why
