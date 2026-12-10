"""A bounded search over the changes written rules offer (the Optimization agent, ADR-0209).

One suggestion (ADR-0152, ADR-0165) tries each change a rule offers once, on the design as it is, and offers the best. A search goes on
from the best of those: each round applies the rules again to the few best designs the round before found, so changes combine (longer
steps and one more step; plies on the skin and then on the caps). It is bounded, so it always ends and its cost is known before it starts:

- at most `TRIES` designs are worked (each by the hand calculation or a preview solve, never by a model), in at most `ROUNDS` rounds;
- each round goes on from the `BEAM` best designs of the round before; a design found twice is worked once, and a change that does not
  better the design it was made on by the kind's least rise is worked but neither kept nor gone on from (it adds only cost);
- the answer holds the `KEEP` best designs found, each with the chain of changes that makes it from the design as stated, and every
  design worked, refused or not, so the engineer can see what was tried. A design a better-ranked one already offered covers (as good
  within the kind's least rise, and no lighter or smaller: `Kind.covers`) is not offered, so the three are three real choices, not one
  change and the same change with plies that do nothing added.

What "best" means is the kind's (`Kind.order`), the founder's rules for one suggestion carried over: pass first, then the lightest or the
smallest; a design counts only when it is better than the one stated by more than the kind's least rise (`Kind.counts`). Nothing is
applied: the engineer picks one, or none.
"""

from __future__ import annotations

import json
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

# The situations a search's answer can be in, each the trigger of one of the Optimization agent's skills (api/specialists/optimization/
# skills/, whose `on` names them; a test holds every situation to a skill): designs found to offer; none better; found, but none reaches
# the goal (carries the load, passes, holds at its load); a bound on tries or time stopped it; ranked by a hand calculation a solve
# should check; a design at the bound of what is offered (the bondline's 0.25 mm); and ranked by preview solves the full analysis should
# check (a coupon's or a plate's, ADR-0209 amendment 2).
SITUATIONS = ("designs-found", "nothing-better", "goal-not-reached", "search-capped", "hand-ranked", "at-an-offer-bound", "preview-ranked")
TRIES = 40  # the most designs one search works (the founder's bound, 2026-12-09)
ROUNDS = 3
BEAM = 3  # the designs each round goes on from
KEEP = 3  # the designs the answer offers


@dataclass(frozen=True)
class Move:
    """One change a written rule offers to a design: its rule, its title in a heading's words, why, the change as the kind's tools state
    it (a dict, or a list of them) and how it makes the changed design (`apply`, which raises ValueError when the change cannot be made)."""

    rule: str
    title: str
    why: str
    change: Any
    apply: Callable[[dict], dict]


@dataclass(frozen=True)
class Kind:
    """What a search needs of a kind of design: the moves its rules offer a design (given the design and its judgement), how a design is
    judged (raises ValueError when it cannot be worked), the order in which judged designs rank (lower first), and whether a judged design
    counts against the one stated."""

    moves: Callable[[dict, dict], list[Move]]
    judge: Callable[[dict], dict]
    order: Callable[[dict, dict], tuple]
    counts: Callable[[dict, dict], bool]
    covers: Callable[[dict, dict], bool] = lambda kept, other: False  # whether a design offered makes another not worth offering


@dataclass
class Found:
    design: dict
    judged: dict
    chain: list[Move] = field(default_factory=list)


def _key(design: dict) -> str:
    return json.dumps(design, sort_keys=True, default=str)


def _chain(found: Found) -> list[dict]:
    return [{"rule": m.rule, "title": m.title, "why": m.why, "change": m.change} for m in found.chain]


def situations(found: dict, *, goal: bool | None, hand: bool, bound: bool = False, preview: bool = False) -> list[str]:
    """The situations of a kind's search answer: `goal` whether a found design reaches the goal the stated one misses (None when the
    stated one reaches it, or there is no goal), `hand` whether the designs are ranked by a hand calculation, `bound` whether a found
    design sits at a bound of what is offered, `preview` whether they are ranked by preview solves."""
    said = ["designs-found"] if found["best"] else ["nothing-better"]
    if found["best"] and goal is False:
        said.append("goal-not-reached")
    if found.get("capped"):
        said.append("search-capped")
    if found["best"] and hand:
        said.append("hand-ranked")
    if bound:
        said.append("at-an-offer-bound")
    if found["best"] and preview:
        said.append("preview-ranked")
    return said


def search(base: dict, kind: Kind, *, tries: int = TRIES, rounds: int = ROUNDS, beam: int = BEAM, keep: int = KEEP, parallel: int = 1,
           seconds: float | None = None, progress: Callable[[int, int], None] | None = None, judged: dict | None = None) -> dict:
    """The design as stated, judged, and a bounded search from it: `best` (at most `keep`, ranked), `tried` (every design worked or
    refused, in the order tried), the number of designs worked, the rounds run, whether a bound stopped it and which (`stopped`: `tries`,
    or `time` when `seconds` had passed before a round began). A round's designs are judged `parallel` at a time (a kind judged by a
    preview solve uses the solver's warm workers), and in the order the moves were offered, so the answer is the same at any `parallel`.
    `progress(worked, round)` is told after each round; `judged`, the stated design's judgement when the caller has it already (a
    preview solve is not asked twice). A design the stated one cannot be judged as raises the kind's ValueError."""
    began = time.perf_counter()
    start = Found(base, kind.judge(base) if judged is None else judged)
    seen, worked, tried, frontier = {_key(base)}, [], [], [start]
    rounds_run, capped, stopped = 0, False, None
    for round_ in range(1, rounds + 1):
        if seconds is not None and round_ > 1 and time.perf_counter() - began >= seconds:
            capped, stopped = True, "time"
            break
        made: list[tuple[dict, Found, list[Move], dict]] = []  # each design this round, in the order its move was offered
        for parent in frontier:
            for move in kind.moves(parent.design, parent.judged):
                if len(worked) + len(made) >= tries:
                    capped, stopped = True, "tries"
                    break
                chain = [*parent.chain, move]
                entry = {"round": round_, "titles": [m.title for m in chain]}
                try:
                    design = move.apply(parent.design)
                except ValueError as exc:
                    tried.append({**entry, "state": "refused", "reason": str(exc)})
                    continue
                if _key(design) in seen:
                    continue
                seen.add(_key(design))
                tried.append(entry)  # filled in once judged, so the order stays the order tried
                made.append((entry, parent, chain, design))
            if capped:
                break
        found_now: list[Found] = []
        for (entry, parent, chain, design), judged in zip(made, _judged([m[3] for m in made], kind.judge, parallel)):
            if isinstance(judged, ValueError):
                worked.append(None)
                entry.update(state="refused", reason=str(judged))
                continue
            found = Found(design, judged, chain)
            gains = kind.counts(parent.judged, judged)  # a change that does not better the design it was made on adds only cost
            worked.append(found if gains else None)
            if gains:
                found_now.append(found)
            entry.update(state="worked", judged=judged, counts=gains and kind.counts(start.judged, judged))
        rounds_run = round_
        if progress is not None:
            progress(len(worked), round_)
        frontier = sorted(found_now, key=lambda f: kind.order(start.judged, f.judged))[:beam]
        if capped or not frontier:
            break
    counted = sorted((f for f in worked if f is not None and kind.counts(start.judged, f.judged)), key=lambda f: kind.order(start.judged, f.judged))
    offered: list[Found] = []
    for f in counted:
        if len(offered) < keep and not any(kind.covers(kept.judged, f.judged) for kept in offered):
            offered.append(f)
    best = [{"rank": n, "changes": _chain(f), "design": f.design, "judged": f.judged} for n, f in enumerate(offered, 1)]
    return {"before": start.judged, "best": best, "tried": tried, "worked": len(worked), "rounds": rounds_run, "capped": capped,
            "stopped": stopped, "bounds": {"tries": tries, "rounds": rounds, "beam": beam, "keep": keep},
            "seconds": round(time.perf_counter() - began, 3)}


def _judged(designs: list[dict], judge: Callable[[dict], dict], parallel: int) -> list[dict | ValueError]:
    """Each design judged, in order, `parallel` at a time; a design the kind cannot judge gives its ValueError in its place."""
    def one(design: dict) -> dict | ValueError:
        try:
            return judge(design)
        except ValueError as exc:
            return exc
    if parallel <= 1 or len(designs) <= 1:
        return [one(d) for d in designs]
    with ThreadPoolExecutor(max_workers=min(parallel, len(designs))) as pool:
        return list(pool.map(one, designs))
