"""Memory for the practice loop (ADR-0222 amendment 6): what the measure of memory at the start of a job is made of.

The plan's gate 7 keeps memory on only where it is measured to help: the same whole problems worked twice by our own agents, once
with no past job shown and once with them shown, graded the same way both times (`anisotropy_api.memory_measure`). This module is the
memory of that measure and the arithmetic of its file; it calls no model, draws nothing and solves nothing.
`scripts/memory-measure.py` works the problems.

- A remembered job is a practice problem's own key, kept as a closed job is kept (`case_records.case_record`): the customer's
  sentences, the key's part as our reader maps it, and the model set up on it by hand. Nothing of a result is in it: a key holds none.
- A problem is shown jobs by the product's own rule and in its own words (`past_jobs.closest_at_start`): at most two, each close
  enough by the part and the sentence together.
- A problem that is itself remembered is never shown its own key, nor a job of its family: a part of the same kind under the same
  kinds of load (`family_of`). A set of practice problems holds near twins, and a twin's key beside a problem is close to its
  answer, which would score as a gain with memory being no good. A problem from outside the remembered set (the held-back fifth
  against the public keys) is shown any job: it has no twin made beside it.
- Only a problem that was shown a past job is measured. One shown none is worked from the same requests both ways, so it tells
  nothing and would only make the measure look larger.
- What is measured of one way (`way`): whether the problem passed whole, its grade as the share of the four steps passed, and the
  rounds it took, as the times the customer wrote: the statement and each answer to a question back.

No benchmark's part, key or number is remembered here, and nothing is written for a problem by its name: a job's family is read from
its key.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from typing import Any

from anisotropy_api import case_records, memory_measure, past_jobs

# the day a practice key counts as closed: one day for all, so a request shown a job reads the same on every day it is worked
CLOSED = dt.datetime(2026, 12, 11, tzinfo=dt.timezone.utc)
STEPS = ("read", "build", "solve", "report")  # `practice_bank.STEPS`
Family = tuple[str | None, tuple[str, ...]]


@dataclass(frozen=True)
class Job:
    """A practice key as a closed job is read (`past_jobs._ranked`, `past_jobs.start_example`)."""

    project_id: str  # the problem's id; a planner is never shown it
    record: dict[str, Any]
    model: dict[str, Any]
    family: Family
    closed_at: dt.datetime = CLOSED


def family_of(part_map: dict[str, Any], setup: dict[str, Any]) -> Family:
    """What makes two problems near twins: the kind of part our reader reads, and the kinds of load on it (none for a part that is
    only held, as for its frequencies)."""
    kind = part_map.get("kind")
    loads = sorted({load.get("is") if isinstance(load.get("is"), str) else "edge force" for load in setup.get("loads") or [] if isinstance(load, dict)})
    return (kind.get("is") if isinstance(kind, dict) else kind if isinstance(kind, str) else None, tuple(loads))


def job_of(problem: dict[str, Any], part_map: dict[str, Any], setup: dict[str, Any]) -> Job:
    """A problem's key as a remembered job: named as its first layup is named (the part, in the key's own word), asked as the
    customer wrote it, and set up as the key is, on the key's part as our reader maps it."""
    regions = [region for region in setup.get("regions") or [] if isinstance(region, dict)]
    name = next((region["name"] for region in regions if isinstance(region.get("name"), str) and region["name"].strip()), "A part")
    model = {"part_map": part_map, "setup": setup}
    asked = [{"ask": sentence} for sentence in (problem["ask"], *(problem.get("replies") or []))]
    return Job(problem["id"], case_records.case_record(name, model, {}, asked=asked, report=None), model, family_of(part_map, setup))


class Memory:
    """The jobs remembered for a measure, and what each problem is shown of them."""

    def __init__(self, jobs: list[Job]):
        self.jobs = list(jobs)
        self.by_id = {job.project_id: job for job in self.jobs}
        if len(self.by_id) != len(self.jobs):
            raise ValueError("a problem is remembered twice")

    def for_problem(self, problem_id: str) -> list[Job]:
        """The jobs a problem may be shown: every job for a problem from outside the remembered set; for a remembered problem, the
        jobs that are neither itself nor of its family."""
        own = self.by_id.get(problem_id)
        return self.jobs if own is None else [job for job in self.jobs if job.project_id != problem_id and job.family != own.family]

    def shown(self, problem_id: str, sentence: str, part_map: dict[str, Any]) -> list[dict[str, Any]]:
        """The past jobs a planner is shown beside a sentence of a problem, on the part the attempt holds."""
        return past_jobs.closest_at_start(sentence, part_map, self.for_problem(problem_id))


def remembering(attempt: type, memory: Memory) -> type:
    """The practice runner's attempt, with the part's planner shown the past jobs `memory` holds for its problem, and the jobs shown
    kept on the attempt's record (`past_jobs_shown`, each plan's ids) as a plan's run record keeps them on the site."""

    class Remembering(attempt):  # type: ignore[misc, valid-type]
        def past_jobs(self, sentence: str) -> list[dict[str, Any]] | None:
            shown = memory.shown(self.problem["id"], sentence, self.part["map"])
            if shown:
                self.record.setdefault("past_jobs_shown", []).append([job["job"] for job in shown])
            return shown or None

    return Remembering


def way(tried: dict[str, Any], grade: dict[str, Any]) -> dict[str, Any]:
    """One problem worked one way, as the measure keeps it: passed whole, the share of the four steps passed, and the rounds it took
    to pass (the times the customer wrote: once, and once more for each question asked back); null rounds where it did not pass."""
    passed = bool(grade["whole"])
    return {"passed": passed, "grade": round(sum(1 for step in STEPS if grade["steps"][step]["passed"]) / len(STEPS), 4),
            "rounds": 1 + len(tried.get("questions") or []) if passed else None}


def measure(problems: list[dict[str, Any]], off: tuple[dict[str, Any], dict[str, Any]], on: tuple[dict[str, Any], dict[str, Any]], *,
            git_commit: str, day: dt.date, name_as: str | None = None) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """The measure of the problems worked both ways (`off` and `on`: the attempts and the grades, each by problem id), and what was
    left out of it, by why: `not shown` (no past job was close enough, so both ways are the same requests) and `not ended` (an
    attempt stopped at the budget either way). With `name_as` each problem is named by that word and its place in the order of the
    ids, so a held-back problem's own id never leaves its repository."""
    entries, left = [], {"not shown": [], "not ended": []}
    for n, problem in enumerate(sorted(problems, key=lambda p: p["id"]), 1):
        ident = problem["id"]
        name = f"{name_as}-{n:02d}" if name_as else ident
        if ident not in off[1] or ident not in on[1]:
            left["not ended"].append(name)
        elif not on[0][ident].get("past_jobs_shown"):
            left["not shown"].append(name)
        else:
            entries.append({"id": name, "off": way(off[0][ident], off[1][ident]), "on": way(on[0][ident], on[1][ident])})
    made = {"schema": memory_measure.SCHEMA, "measured_at": day.isoformat(), "git_commit": git_commit, "problems": entries}
    return memory_measure.checked(made), left


def merged(measures: list[dict[str, Any]]) -> dict[str, Any]:
    """Measures of different problems worked at one commit, as one: the public set's and the held-back set's, each made where its
    problems live. Refused (`memory_measure.MeasureRefused`) for measures of different commits, or a problem measured twice."""
    read = [memory_measure.checked(m) for m in measures]
    if not read:
        raise memory_measure.MeasureRefused("there is no measure to put together")
    if len({m["git_commit"] for m in read}) != 1:
        raise memory_measure.MeasureRefused("the measures were worked at different commits: memory is measured on one build of the agents")
    return memory_measure.checked({"schema": memory_measure.SCHEMA, "measured_at": max(m["measured_at"] for m in read),
                                   "git_commit": read[0]["git_commit"], "problems": [p for m in read for p in m["problems"]]})
