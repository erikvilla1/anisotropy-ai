"""Whether memory at the start of a job stays on (ADR-0222 amendment 5, the plan's gate 7: "No gain, no memory").

Showing a planner the engineer's past jobs changes what a model reads, so it is on only where it was measured to help. The measure is
a reviewed file of the repository, `library/memory-measure.json` (`SCHEMA`): the same whole problems worked twice by our own agents,
once with no past job shown (`off`) and once with them shown (`on`), each problem graded the same way both times. `stays_on` is the
rule, as code:

- Something improves: more problems pass whole, or the grades summed are higher by a whole problem's worth (`LEAST_GAIN`: a rise
  of less is what one attempt's variation makes, amendment 9), or the problems that pass both ways take fewer rounds to pass.
- Nothing gets worse: no problem that passed stops passing, none is graded lower, and none that passes both ways takes more rounds.
- Enough was measured: at least `LEAST_PROBLEMS` problems.

How a measure is made (amendment 6): `scripts/memory-measure.py` works the practice problems both ways, with the keys of the
other problems remembered as closed jobs are kept and a problem never shown its own key or a near twin's; only a problem that was
shown a past job is in the measure.

With no file, or a file the rule refuses, memory at the start is off, and the deployment's switch for it is refused at startup
(`settings.past_jobs_at_start`): the switch cannot be turned on ahead of the measure. Nothing here calls a model or reads a database.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from pathlib import Path
from typing import Any

SCHEMA = "anisotropy.memory-measure.v1"
REPO = Path(__file__).resolve().parents[3]
FILE = REPO / "library" / "memory-measure.json"
LEAST_PROBLEMS = 10
LEAST_GAIN = 1.0  # the least rise of the grades summed that counts: as much as one more problem passing whole (amendment 9)
KEYS = frozenset({"schema", "measured_at", "git_commit", "problems"})
PROBLEM_KEYS = frozenset({"id", "off", "on"})
WAY_KEYS = frozenset({"passed", "grade", "rounds"})
COMMIT = re.compile(r"[0-9a-f]{40}")
NOT_MEASURED = "memory at the start of a job has not been measured: there is no library/memory-measure.json"


class MeasureRefused(ValueError):
    """A measure that is not one: the reason, in words."""


def _way(value: Any, problem: str, way: str) -> dict[str, Any]:
    """One problem worked one way: whether it passed whole, its grade from 0 to 1, and the rounds it took to pass (null when it did
    not pass)."""
    if not isinstance(value, dict) or set(value) != WAY_KEYS:
        raise MeasureRefused(f"problem {problem}: `{way}` holds exactly passed, grade and rounds")
    passed, grade, rounds = value["passed"], value["grade"], value["rounds"]
    if not isinstance(passed, bool):
        raise MeasureRefused(f"problem {problem}: `{way}.passed` is true or false")
    if isinstance(grade, bool) or not isinstance(grade, (int, float)) or not 0 <= grade <= 1:
        raise MeasureRefused(f"problem {problem}: `{way}.grade` is a number from 0 to 1")
    if passed and (isinstance(rounds, bool) or not isinstance(rounds, int) or rounds < 1):
        raise MeasureRefused(f"problem {problem}: `{way}.rounds` is the whole number of rounds it took to pass, 1 or more")
    if not passed and rounds is not None:
        raise MeasureRefused(f"problem {problem}: `{way}.rounds` is null for a problem that did not pass")
    return {"passed": passed, "grade": float(grade), "rounds": rounds}


def checked(measure: Any) -> dict[str, Any]:
    """A measure read strictly, or `MeasureRefused` with why: its schema, the day it was measured, the commit it was measured at, and
    each problem once, worked both ways."""
    if not isinstance(measure, dict) or set(measure) != KEYS:
        raise MeasureRefused("a measure holds exactly schema, measured_at, git_commit and problems")
    if measure["schema"] != SCHEMA:
        raise MeasureRefused(f"its schema is not {SCHEMA}")
    try:
        dt.date.fromisoformat(measure["measured_at"])
    except (TypeError, ValueError) as exc:
        raise MeasureRefused("`measured_at` is a day, as 2026-12-31") from exc
    if not isinstance(measure["git_commit"], str) or not COMMIT.fullmatch(measure["git_commit"]):
        raise MeasureRefused("`git_commit` is the commit the problems were worked at, 40 hex digits")
    problems = measure["problems"]
    if not isinstance(problems, list):
        raise MeasureRefused("`problems` is a list")
    seen: set[str] = set()
    out = []
    for entry in problems:
        if not isinstance(entry, dict) or set(entry) != PROBLEM_KEYS or not isinstance(entry["id"], str) or not entry["id"].strip():
            raise MeasureRefused("each problem holds exactly its id, `off` and `on`")
        if entry["id"] in seen:
            raise MeasureRefused(f"problem {entry['id']} is listed twice")
        seen.add(entry["id"])
        out.append({"id": entry["id"], "off": _way(entry["off"], entry["id"], "off"), "on": _way(entry["on"], entry["id"], "on")})
    return {**measure, "problems": out}


def stays_on(measure: Any) -> tuple[bool, str]:
    """Whether memory at the start stays on by this measure, and why in one sentence (see the module): something improves, nothing
    gets worse, and enough problems were worked. A measure that cannot be read is no measure: off, with the reason."""
    try:
        problems = checked(measure)["problems"]
    except MeasureRefused as exc:
        return False, f"the measure cannot be read: {exc}"
    if len(problems) < LEAST_PROBLEMS:
        return False, f"only {len(problems)} problems were measured, and the rule needs at least {LEAST_PROBLEMS}"
    worse = [p["id"] for p in problems
             if (p["off"]["passed"] and not p["on"]["passed"]) or p["on"]["grade"] < p["off"]["grade"]
             or (p["off"]["passed"] and p["on"]["passed"] and p["on"]["rounds"] > p["off"]["rounds"])]
    if worse:
        return False, f"with memory on, {len(worse)} of {len(problems)} problems got worse: {', '.join(worse)}"
    passed = (sum(p["off"]["passed"] for p in problems), sum(p["on"]["passed"] for p in problems))
    grades = (sum(p["off"]["grade"] for p in problems), sum(p["on"]["grade"] for p in problems))
    both = [p for p in problems if p["off"]["passed"] and p["on"]["passed"]]
    rounds = (sum(p["off"]["rounds"] for p in both), sum(p["on"]["rounds"] for p in both))
    if passed[1] > passed[0]:
        return True, f"with memory on, {passed[1]} of {len(problems)} problems pass whole against {passed[0]}, and none got worse"
    if grades[1] - grades[0] >= LEAST_GAIN - 1e-9:
        return True, f"with memory on, the grades sum to {grades[1]:.2f} against {grades[0]:.2f}, and none got worse"
    if rounds[1] < rounds[0]:
        return True, f"with memory on, the problems that pass take {rounds[1]} rounds against {rounds[0]}, and none got worse"
    if grades[1] > grades[0]:
        return False, (f"with memory on, the grades sum to {grades[1]:.2f} against {grades[0]:.2f}: a rise of less than one whole problem's "
                       f"worth ({LEAST_GAIN:.2f}) is not counted as a gain, and no more problems pass and the rounds are no fewer")
    return False, "with memory on nothing improved: no more problems pass, the grades are no higher and the rounds no fewer"


def measured(file: Path | None = None) -> tuple[bool, str]:
    """`stays_on` for the repository's own measure; off, saying so, where there is none."""
    file = file or FILE
    if not file.is_file():
        return False, NOT_MEASURED
    try:
        measure = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        return False, f"the measure cannot be read: {exc}"
    return stays_on(measure)
