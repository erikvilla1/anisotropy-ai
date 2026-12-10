"""A bounded search for a better coupon or plate (ADR-0209 amendment 2): the written rules of one suggestion (ADR-0152: plies added at
the angle that carries the load, a weak ply turned, the part made 25 % wider) applied round after round to the best setups found, each
judged by a preview solve of our kernel, at most `search.TRIES` of them in `search.ROUNDS` rounds (`anisotropy_engine.search`). Each round
reads the lowest margin of the setup it goes on from, so when 0° plies stop the 90° plies cracking first and the 45° plies fail in shear
next, the next round offers ±45° plies.

What ranks first, the founder's rule for the wing's suggestion carried over ("Pass first, then per kg", 2026-12-01): for a setup whose
lowest margin fails at its load, the setups that hold before those that do not, the lightest first, then the highest R; for one that holds,
the most R added for each unit of mass added, a change that adds none first. A setup counts only when its preview raises R by more than
1 % (lowers the failure index, with nonlinear geometry), as one suggestion's change does.

The mass is compared, not weighed: the part keeps its length and its plies their thickness, so its mass goes with the plies times the
width; `mass_added` is the share that adds. Every R is a preview solve's, at the setup's own mesh, the same as the workspace's preview.

A search takes one preview a try, a second or so on the example coupon and up to half a minute on a fine mesh, so it runs as a job
(`SearchJobs`): the route starts it and answers its id, and the page or the client asks for it until it is done. Jobs live in this
process only: one running per person, each kept for an hour after it ends, so a restarted server has none and says so.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Callable

from anisotropy_engine.search import Kind, Move, search, situations

from . import setup_tools, shape_tools
from .suggestions import (Candidate, Previewed, _made, candidates, first_problem, laminate, layup_words, loading_of, lowest_margin, raises,
                          stack_of)

KEPT_S = 3600.0  # how long a finished search is kept for its requester to read
SEARCH_SECONDS = 600.0  # no round begins after this: a fine mesh's previews would otherwise hold the solver for a quarter of an hour
JUDGED_KEYS = ("criterion", "name", "factor", "index", "fails", "measure", "ply", "angle", "mode_words", "place", "basis_words",
               "touches_held", "at_held_corner")


class Unsolved(Exception):
    """The setup as stated does not solve, or its result has no first-ply failure: there is nothing to search from."""


def _width(content: dict[str, Any], checklist: dict[str, Any]) -> float | None:
    """The part's width in the form's units: the row as written, or the size the fea package chose for it."""
    written = setup_tools._decimal(setup_tools.form_of(content).get("width"))
    if written is not None:
        return float(written)
    chosen = shape_tools.chosen_sizes(checklist).get("width")
    return None if chosen is None or not isinstance(chosen.get("value"), (int, float)) else float(chosen["value"])


def _plies(content: dict[str, Any]) -> tuple[int | None, str | None]:
    """How many plies the laminate holds and its layup in the page's words; None for an isotropic part or a stack no rule can read."""
    found = stack_of(setup_tools.form_of(content))
    if isinstance(found, str):
        return None, None
    stack, symmetric = found
    return len(laminate(stack, symmetric)), layup_words(stack, symmetric)


@dataclass
class SetupKind:
    """The search's kind for one setup: previews through `preview`, and remembers each setup's checklist by its digest, since a wider part
    is drawn from the sizes its own check chose."""

    preview: Callable[[dict[str, Any]], Previewed]
    every: bool
    checklists: dict[str, dict[str, Any]] = field(default_factory=dict)
    lock: threading.Lock = field(default_factory=threading.Lock)

    def judge(self, content: dict[str, Any]) -> dict[str, Any]:
        found = self.preview(content)
        if found.summary is None:
            raise ValueError(f"the setup check refuses it: {first_problem(found.checklist)}")
        lowest = lowest_margin(found.summary)
        if lowest is None:
            raise ValueError("its result gives no first-ply failure")
        with self.lock:
            self.checklists[setup_tools.content_digest(content)] = found.checklist
        plies, layup = _plies(content)
        return {**{key: lowest.get(key) for key in JUDGED_KEYS}, "lowest": lowest, "loading": loading_of(content, found.summary),
                "plies": plies, "layup": layup, "width": _width(content, found.checklist)}

    def moves(self, content: dict[str, Any], judged: dict[str, Any]) -> list[Move]:
        offered = candidates(content, judged["lowest"], judged["loading"])
        if isinstance(offered, str):
            return []
        checklist = self.checklists.get(setup_tools.content_digest(content)) or {}
        return [self._move(content, candidate, checklist) for candidate in offered]

    def _move(self, content: dict[str, Any], candidate: Candidate, checklist: dict[str, Any]) -> Move:
        made = candidate.refused or _made(content, candidate, self.every, checklist)
        change = {"kind": candidate.kind, "changes": candidate.changes,
                  "layup": None if candidate.layup is None else {"before": candidate.layup[0], "after": candidate.layup[1]}}
        if not isinstance(made, str):
            change.update(rows=made[1], done=made[2])

        def apply(_: dict[str, Any]) -> dict[str, Any]:
            if isinstance(made, str):
                raise ValueError(made)
            return made[0]
        return Move(candidate.rule, candidate.title, candidate.why, change, apply)


def section(judged: dict[str, Any]) -> float:
    """What the mass goes with, the length and the ply thickness kept: the plies times the width (either 1 when it is not known)."""
    return float(judged.get("plies") or 1) * float(judged.get("width") or 1.0)


def mass_added(before: dict[str, Any], judged: dict[str, Any]) -> float:
    return section(judged) / section(before) - 1.0


def _r(judged: dict[str, Any]) -> float:
    """The measure as a number that rises as the setup gets better: R, or with nonlinear geometry the inverse of the failure index."""
    if judged["measure"] == "index":
        index = judged.get("index") or 0.0
        return 1.0 / index if index > 0 else 0.0
    return float(judged["factor"])


def _order(before: dict[str, Any], judged: dict[str, Any]) -> tuple:
    added = mass_added(before, judged)
    if before["fails"]:
        return (0, added, -_r(judged)) if not judged["fails"] else (1, -_r(judged), added)
    gain = _r(judged) - _r(before)
    return (0, -gain, 0.0) if added <= 1e-12 else (1, -(gain / added), -gain)


def _counts(before: dict[str, Any], judged: dict[str, Any]) -> bool:
    return raises(before, judged)


def _covers(kept: dict[str, Any], other: dict[str, Any]) -> bool:
    """A setup offered covers another that holds no more often, is no better by more than 1 % and is no lighter: plies that do not raise
    R are not a choice."""
    return (int(not other["fails"]) <= int(not kept["fails"]) and not raises(kept, other)
            and section(other) >= section(kept) - 1e-12)


def _step_words(step: dict[str, Any]) -> str:
    """One step of a found setup's chain in one line: its title and the layup it makes, or the sizes it moves."""
    change = step["change"]
    if change.get("layup"):
        return f"{step['title']}: {change['layup']['before']} → {change['layup']['after']}"
    done = "; ".join(change.get("done") or [])
    return f"{step['title']}: {done}" if done else step["title"]


def search_setup(content: dict[str, Any], preview: Callable[[dict[str, Any]], Previewed], *, every: bool = False, parallel: int = 1,
                 seconds: float | None = SEARCH_SECONDS, progress: Callable[[int, int], None] | None = None, **bounds) -> dict[str, Any]:
    """The setup as stated and a bounded search from it: the best setups found (each with its chain of changes, the row changes and lines
    of each step, the setup it makes, its lowest margin, the mass it adds and whether it holds at its load), every setup tried, and why
    none was found when none was. Raises `Unsolved` when the stated setup does not solve or has no first-ply failure."""
    kind = SetupKind(preview, every)
    try:
        before = kind.judge(content)
    except ValueError as exc:
        raise Unsolved(str(exc).removeprefix("the setup check refuses it: ")) from exc
    offered = candidates(content, before["lowest"], before["loading"])
    if isinstance(offered, str):
        return {"state": "none", "before": before, "best": [], "tried": [], "worked": 0, "rounds": 0, "capped": False, "stopped": None,
                "bounds": None, "seconds": 0.0, "reason": offered, "ranked_by": None, "fails": before["fails"], "any_passes": False,
                "situations": ["nothing-better"], "digest": setup_tools.content_digest(content)}
    found = search(content, Kind(moves=kind.moves, judge=kind.judge, order=_order, counts=_counts, covers=_covers),
                   parallel=parallel, seconds=seconds, progress=progress, judged=before, **bounds)
    for row in found["best"]:
        judged = row["judged"]
        row["mass_added"] = round(mass_added(before, judged), 6)
        row["passes"] = not judged["fails"]
        row["words"] = [_step_words(step) for step in row["changes"]]
        row["digest"] = setup_tools.content_digest(row["design"])
    fails, any_passes = bool(before["fails"]), any(row["passes"] for row in found["best"])
    better = "raises R" if before["measure"] == "factor" else "lowers the failure index"
    reason = None if found["best"] else (f"None of the setups tried {better} by more than 1 %." if found["worked"] else
                                         "; ".join(f"{' then '.join(t['titles'])}: {t['reason']}" for t in found["tried"]) or
                                         "No written rule offers a change for this answer.")
    ranked_by = ("A setup that holds at its load before one that does not, the lightest first." if fails else
                 "The most R added for each unit of mass added; a change that adds no mass first.")
    return {**found, "state": "found" if found["best"] else "none", "reason": reason, "ranked_by": ranked_by, "fails": fails,
            "any_passes": any_passes, "digest": setup_tools.content_digest(content),
            "situations": situations(found, goal=(any_passes if fails else None), hand=False, preview=True)}


# ----------------------------------------------------------------------------------------------------- the jobs

@dataclass
class SearchJob:
    id: str
    owner: str
    kind: str  # coupon or plate
    started: float
    state: str = "running"  # running, done, unsolved or failed
    worked: int = 0
    rounds: int = 0
    answer: dict[str, Any] | None = None
    reason: str | None = None
    ended: float | None = None
    recorded: bool = False


class SearchJobs:
    """The coupon and plate searches this process runs: one running per person, each kept `KEPT_S` after it ends."""

    def __init__(self) -> None:
        self.jobs: dict[str, SearchJob] = {}
        self.lock = threading.Lock()

    def _sweep(self, now: float) -> None:
        for key in [k for k, job in self.jobs.items() if job.ended is not None and now - job.ended > KEPT_S]:
            del self.jobs[key]

    def start(self, owner: str, kind: str, work: Callable[[Callable[[int, int], None]], dict[str, Any]]) -> SearchJob | None:
        """A new job running `work` in a thread, or None while the owner's last one still runs."""
        now = time.time()
        with self.lock:
            self._sweep(now)
            if any(job.owner == owner and job.state == "running" for job in self.jobs.values()):
                return None
            job = SearchJob(id=str(uuid.uuid4()), owner=owner, kind=kind, started=now)
            self.jobs[job.id] = job

        def told(worked: int, round_: int) -> None:
            job.worked, job.rounds = worked, round_

        def run() -> None:
            try:
                job.answer = work(told)
                job.state = "done"
            except Unsolved as exc:
                job.state, job.reason = "unsolved", str(exc)
            except Exception as exc:  # noqa: BLE001 (a search that breaks ends with a reason; the cause stays in the log)
                print(f"a setup search failed: {exc.__class__.__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", flush=True)
                job.state, job.reason = "failed", "The search could not finish here. Try again in a minute."
            job.ended = time.time()

        threading.Thread(target=run, name=f"setup-search-{job.id}", daemon=True).start()
        return job

    def get(self, owner: str, job_id: str) -> SearchJob | None:
        with self.lock:
            self._sweep(time.time())
            job = self.jobs.get(job_id)
        return job if job is not None and job.owner == owner else None

