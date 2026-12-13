"""The find of similar past jobs (ADR-0222 amendment 3): the requester's own closed jobs most like a part, a sentence, or both.

A past job is a model project an engineer closed as verified, with the record its closing kept (`case_records`). Only those are read,
and only their owner's: an open or a withdrawn job, and anyone else's, is never found. Nor is a job a solver fault has pulled back
(amendment 4, `case_records.pulled_back`): one solved before a fault that touches it was fixed. Nothing here calls a model, solves or draws.
Two things are compared, each as code:

- The part, from its map as our reader made it: what kind of part it is (a job of another kind is never offered for a part map), the
  walls counted by role, each wall's two sizes compared as numbers largest wall to largest, and the holes counted.
- The words, against what the past job was called, what our reader said its part is and what its engineer asked: the share of the
  words' own terms the past job holds, and, when the meaning model is here (ADR-0178), how close they are in meaning.

Every job found has a `score` from 0 to 1 and the reasons in plain words. With both a map and words the part decides: the score is
the map's closeness, and words that fit the job raise it part of the way to 1 (`WORDS_ADD`). Words about something else ("have I done
a part like this before?") never lower a part's own likeness.

What a job found gives, and what it never gives (the plan's gates 2 and 3):

- `start`: the past job's layups, supports, loads and analysis as they were closed. They are a starting point to propose, marked as
  proposed, for a part that is then solved itself.
- `governed`: what limited the past part, in words: the wall, its ply and angle, the mode and the criterion. `checks`: each check's
  name and whether it passed.
- Never a result's value. The past job's strength ratio, displacement, reactions and the place they were read at stay in its record:
  `RESULT_VALUES` names the keys left out, and a test holds that no such number leaves. A past answer is no answer to another part.
- `came_from`: where the memory came from: who closed it and when, when it was solved and by which versions of the solver and the agents.

Beside a new sentence (amendment 5, `jobs_at_start`): the part's planner may be shown the closest of the owner's past jobs, each as
what was asked and how that was set up, in words (`start_example`). They show how words like these were read before and nothing
else: the planner's own checks still take every value of a step from the engineer's sentence, so nothing of a past job can be
planned onto another part.
"""

from __future__ import annotations

import math
import re
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import Engine

from . import case_records, meaning
from .records import CaseRow, owners_closed_cases

MOST_FOUND = 5
MOST_WORDS = 4000
DECIMALS = 3
SAME_KIND = 0.3  # the map's share for a part of the same kind
SAME_ROLES = 0.2  # times how alike the walls counted by role are
SIZES = 0.4  # times how close the walls' sizes are
SAME_HOLES = 0.1  # the holes count the same
MAP_LEAST = 0.45  # a job is found by its map at least this close: the same kind and something more
WORDS_ADD = 0.5  # with a part map: the share of the way to 1 that words wholly like the job raise its score
WORDS_LEAST = 0.25  # a job is found by words at least this close
ASKED_SHOWN = 3  # the sentences of a past job a find shows, the first ones
AT_START = 2  # the past jobs a planner is shown beside a sentence, the closest
START_LEAST = 0.6  # each at least this close: the same kind of part with sizes or words to match, never a job that is only somewhat alike
SENTENCE_MOST = 300
# The keys of a past answer that are a result's values: none leaves a find (gate 2). What governed is told by which wall, ply and mode.
RESULT_VALUES = frozenset({"lowest_strength_ratio", "at_mm", "largest_mm", "vector_mm", "force_N", "moment_N_mm", "about_mm", "says"})
# Words that say nothing of a part: left out when the words' terms are compared.
COMMON = frozenset("a an and are as at be by can do does for from have how i in is it its me my of on or our so than that the their them then "
                   "there this to up we what when which with you your please make made need want like some any one two into under over put "
                   "run solve check find mm".split())


def _tokens(text: str) -> list[str]:
    return [token for token in re.findall(r"[a-z0-9]+", text.lower()) if len(token) > 1 and token not in COMMON]


def _stem(token: str) -> str:
    return token[:-2] if token.endswith("es") and len(token) > 4 else token[:-1] if token.endswith("s") and len(token) > 3 else token


def _kind(part_map: dict[str, Any]) -> str | None:
    kind = part_map.get("kind")
    return kind.get("is") if isinstance(kind, dict) else kind if isinstance(kind, str) else None


def _walls(part_map: dict[str, Any]) -> list[list[float]]:
    """A map's walls' two sizes, each pair largest first, the walls largest first; a wall with no two sizes is left out."""
    sizes = []
    for wall in part_map.get("walls") or []:
        size = wall.get("size_mm") if isinstance(wall, dict) else None
        if isinstance(size, list) and len(size) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in size):
            sizes.append(sorted((float(size[0]), float(size[1])), reverse=True))
    return sorted(sizes, key=lambda pair: (-pair[0] * pair[1], -pair[0], -pair[1]))


def _roles(part_map: dict[str, Any]) -> dict[str, int]:
    roles: dict[str, int] = {}
    for wall in part_map.get("walls") or []:
        role = wall.get("role") if isinstance(wall, dict) else None
        name = role.get("is") if isinstance(role, dict) else None
        if isinstance(name, str):
            roles[name] = roles.get(name, 0) + 1
    return roles


def _holes(part_map: dict[str, Any]) -> int:
    return sum(len(wall.get("holes") or []) for wall in part_map.get("walls") or [] if isinstance(wall, dict))


def _sizes_close(theirs: list[list[float]], ours: list[list[float]]) -> float:
    """How close two parts' walls are in size, 1 the same: one less the mean share by which each size differs, largest wall to
    largest, times the share of walls that have a partner (a part of twice the walls is at most half as close)."""
    shares = [min(abs(a - b) / max(a, b), 1.0) if max(a, b) > 0 else 0.0 for their, our in zip(theirs, ours) for a, b in zip(their, our)]
    if not shares:
        return 0.0
    return (1.0 - sum(shares) / len(shares)) * min(len(theirs), len(ours)) / max(len(theirs), len(ours))


def _roles_close(theirs: dict[str, int], ours: dict[str, int]) -> float:
    names = set(theirs) | set(ours)
    most = sum(max(theirs.get(name, 0), ours.get(name, 0)) for name in names)
    return 0.0 if not most else sum(min(theirs.get(name, 0), ours.get(name, 0)) for name in names) / most


def _count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def by_map(part_map: dict[str, Any], past: dict[str, Any]) -> tuple[float, list[str]] | None:
    """How like a part map a past job's part is, with why, or None when it is not: a part of another kind, or not close enough."""
    kind, theirs = _kind(part_map), _kind(past)
    if kind is None or kind != theirs:
        return None
    why = [f"Our reader reads both parts as a {kind}."]
    score = SAME_KIND
    roles = _roles_close(_roles(part_map), _roles(past))
    if roles:
        score += SAME_ROLES * roles
        if roles == 1:
            why.append("The same walls by role: " + ", ".join(_count(n, role) for role, n in sorted(_roles(past).items())) + ".")
    mine, its = _walls(part_map), _walls(past)
    close = _sizes_close(mine, its)
    score += SIZES * close
    if mine and its:
        why.append(f"{_count(len(mine), 'wall')} against its {len(its)}; their sizes are {round(100 * close)} % alike, largest wall to largest.")
    if _holes(part_map) == _holes(past):
        score += SAME_HOLES
        why.append(f"{_count(_holes(past), 'hole')}, as that part." if _holes(past) else "No hole, as that part.")
    return (min(score, 1.0), why) if score >= MAP_LEAST else None


def _text(record: dict[str, Any]) -> str:
    """What a past job is known by in words: its name, what our reader said its part is, and what its engineer asked."""
    part = record.get("part") if isinstance(record.get("part"), dict) else {}
    asked = [a.get("ask") for a in record.get("asked") or [] if isinstance(a, dict) and isinstance(a.get("ask"), str)]
    return " ".join(str(piece) for piece in (record.get("name"), part.get("name"), part.get("kind"), part.get("says"), *asked) if piece)


def by_words(words: str, record: dict[str, Any]) -> tuple[float, list[str]] | None:
    """How like the words a past job is, with why, or None when it is not close: the share of the words' own terms the job's name,
    part and requests hold, and with the meaning model their closeness in meaning; the mean of the two when both are known."""
    text = _text(record)
    asked, held = {_stem(t) for t in _tokens(words)}, {_stem(t) for t in _tokens(text)}
    shared = sorted(asked & held)
    share = len(shared) / len(asked) if asked else 0.0
    model = meaning.model()
    close = None if model is None or not text else max(round(float(model.vector(text) @ model.vector(words)), meaning.DECIMALS), 0.0)
    score = share if close is None else (share + close) / 2
    if score < WORDS_LEAST:
        return None
    why = [f"The words share {_count(len(shared), 'term')} with that job: {', '.join(shared[:8])}."] if shared else []
    if close is not None and not shared:
        why.append("The words are close in meaning to what that job was called and asked.")
    return min(score, 1.0), why


def _without_values(value: Any) -> Any:
    """A piece of a past answer with every result value left out (`RESULT_VALUES`)."""
    if isinstance(value, dict):
        return {key: _without_values(item) for key, item in value.items() if key not in RESULT_VALUES}
    if isinstance(value, list):
        return [_without_values(item) for item in value]
    return value


def found_job(row: CaseRow, score: float, why: list[str]) -> dict[str, Any]:
    """A past job as a find answers it: what it is, why it was found, its setup as a starting point, what governed it in words, and
    where the memory came from. No value of its result is in it."""
    record = row.record or {}
    part = record.get("part") if isinstance(record.get("part"), dict) else {}
    solver = row.solver or {}
    asked = [a["ask"][:SENTENCE_MOST] for a in record.get("asked") or [] if isinstance(a, dict) and isinstance(a.get("ask"), str)]
    governed = record.get("governed") if isinstance(record.get("governed"), dict) else None
    return {
        "job": str(row.project_id), "name": record.get("name"), "score": score, "why": why,
        "part": {key: part.get(key) for key in ("kind", "says", "walls", "roles")},
        "asked": asked[:ASKED_SHOWN],
        "start": {"layups": record.get("layups") or [], "supports": record.get("supports") or [], "loads": record.get("loads") or [],
                  "analysis": record.get("analysis")},
        "governed": None if governed is None else _without_values(governed),
        "checks": [{"name": check.get("name"), "passed": check.get("passed")} for check in record.get("checks") or [] if isinstance(check, dict)],
        "came_from": {"closed_by": row.closed_by, "closed_at": row.closed_at.isoformat(), "solved_at": solver.get("solved_at"),
                 "solver": {key: solver.get(key) for key in ("engine_version", "api_version", "git_commit")}, "agents": row.agents or {}},
    }


def find_past_jobs(words: str | None = None, part_map: dict[str, Any] | None = None, *, engine: Engine | None, actor: str = "",
                   user_email: str | None = None, limit: int = 3) -> list[dict[str, Any]]:
    """The requester's own closed jobs most like the words, the part map, or both, best first (the last closed first among equals):
    each as `found_job` answers it. An empty list when none is close, or where no records are kept (`engine` None): there is then no
    memory to start from. Refused (ValueError) with neither words nor a map, or a limit outside 1 to `MOST_FOUND`."""
    if not words and part_map is None:
        raise ValueError("a find needs the engineer's words, a part map, or both")
    if words is not None and (not isinstance(words, str) or len(words) > MOST_WORDS):
        raise ValueError(f"the words are not text of at most {MOST_WORDS} characters")
    if part_map is not None and (not isinstance(part_map, dict) or not isinstance(part_map.get("walls"), list)):
        raise ValueError("the part map is not one our reader made: it has no walls")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MOST_FOUND:
        raise ValueError(f"a find answers 1 to {MOST_FOUND} past jobs")
    return [found_job(row, score, why) for row, score, why in _found(words, part_map, engine=engine, actor=actor, user_email=user_email)[:limit]]


def _found(words: str | None, part_map: dict[str, Any] | None, *, engine: Engine | None, actor: str,
           user_email: str | None) -> list[tuple[CaseRow, float, list[str]]]:
    """The requester's own closed jobs that are close, best first, each with its score and why: what both readers of memory share."""
    if engine is None:
        return []
    # a job solved before a solver fault was fixed is set aside until it is solved and closed again (gate 4)
    remembered = [row for row in owners_closed_cases(engine, actor=actor, user_email=user_email) if not case_records.pulled_back(row)]
    return _ranked(words, part_map, remembered)


def _ranked(words: str | None, part_map: dict[str, Any] | None, rows: list[Any]) -> list[tuple[Any, float, list[str]]]:
    """Of closed jobs, those close to the words, the part map, or both, best first (the last closed first among equals), each with its
    score and why. A job is read by its `record`, its `model`, the day it was closed and its id; nothing is read from a database."""
    found = []
    for row in rows:
        past_map = (row.model or {}).get("part_map")
        on_map = by_map(part_map, past_map) if part_map is not None and isinstance(past_map, dict) else None
        if part_map is not None and on_map is None:
            continue  # a part map decides: a job of another kind of part, or of one not close, is never offered for it
        on_words = by_words(words, row.record or {}) if words else None
        parts = [scored for scored in (on_map, on_words) if scored is not None]
        if not parts:
            continue
        if on_map is not None:  # the part decides; words that fit the job raise its score part of the way to 1, and never lower it
            score = on_map[0] + (1.0 - on_map[0]) * WORDS_ADD * (on_words[0] if on_words is not None else 0.0)
        else:
            score = parts[0][0]
        score = round(score, DECIMALS)
        found.append((row, score, [line for _, why in parts for line in why]))
    found.sort(key=lambda item: (-item[1], -item[0].closed_at.timestamp(), str(item[0].project_id)))
    assert all(math.isfinite(score) and 0 <= score <= 1 for _, score, _ in found)
    return found


def _count(n: int, one: str) -> str:
    return f"{n} {one}" if n == 1 else f"{n} {one}s"


def _plies(n: Any) -> str:
    return "1 ply" if n == 1 else f"{n if isinstance(n, int) else 0} plies"


def _degrees(angles: list[Any]) -> str:
    return "/".join(f"{a:g}" if isinstance(a, (int, float)) and not isinstance(a, bool) else "?" for a in angles)


def start_example(row: CaseRow) -> dict[str, Any]:
    """A past job as a planner is shown it beside a new sentence (amendment 5): its name and the day it was closed, what our reader
    said its part is, what its engineer asked, and how that was set up, in words: each layup, support and load by what it is, with the
    engineer's own words that stated it where the model kept them. No id of a wall or an edge of the past part (they name nothing on
    another part), no size of a load, and nothing of its result."""
    record = row.record or {}
    part = record.get("part") if isinstance(record.get("part"), dict) else {}
    said = {entry.get("id"): entry["quote"][:SENTENCE_MOST] for entry in record.get("stated") or []
            if isinstance(entry, dict) and entry.get("source") == "engineer" and isinstance(entry.get("quote"), str) and entry["quote"].strip()}

    def stated(what: str, thing: dict[str, Any], words: str) -> dict[str, Any]:
        return {"is": what, "as": words, **({"said": said[thing.get("id")]} if thing.get("id") in said else {})}

    set_up = []
    for layup in record.get("layups") or []:
        materials = ", ".join(str(m) for m in layup.get("materials") or []) or "a stated material"
        set_up.append(stated("layup", layup, f"{_plies(layup.get('plies'))} of {materials} at "
                                             f"{_degrees(layup.get('angles_degrees') or [])} degrees on {_count(len(layup.get('walls') or []), 'wall')}"))
    for support in record.get("supports") or []:
        holds = support.get("holds") if isinstance(support.get("holds"), str) else "held in chosen freedoms"
        set_up.append(stated("support", support, f"{holds} on {_count(len(support.get('on') or []), 'edge')}"))
    for load in record.get("loads") or []:
        kind = load.get("is") if isinstance(load.get("is"), str) else "edge force"
        on = load.get("on")
        where = ("at one point" if kind == "point force" else _count(len(on or []), "wall") if kind in ("pressure", "acceleration")
                 else _count(len(on or []), "edge"))
        set_up.append(stated("load", load, f"{kind} {'on ' if kind != 'point force' else ''}{where}"))
    asked = [a["ask"][:SENTENCE_MOST] for a in record.get("asked") or [] if isinstance(a, dict) and isinstance(a.get("ask"), str)]
    return {"job": str(row.project_id), "name": record.get("name"), "closed": row.closed_at.date().isoformat(), "part": part.get("says"),
            "asked": asked[:ASKED_SHOWN], "set_up": set_up, "analysis": record.get("analysis")}


def jobs_at_start(words: str, part_map: dict[str, Any], *, engine: Engine | None, actor: str = "",
                  user_email: str | None = None) -> list[dict[str, Any]]:
    """The requester's own closed jobs a planner is shown beside a sentence on a part (amendment 5): at most `AT_START`, each at
    least `START_LEAST` close by the part and the sentence together, best first, as `start_example` words it. None where no records
    are kept, where no job is that close, or for a map our reader did not make. Read only: nothing is kept of the asking."""
    if not isinstance(part_map, dict) or not isinstance(part_map.get("walls"), list):
        return []
    return _at_start(_found((words or "")[:MOST_WORDS] or None, part_map, engine=engine, actor=actor, user_email=user_email))


def _at_start(found: list[tuple[Any, float, list[str]]]) -> list[dict[str, Any]]:
    return [start_example(row) for row, score, _ in found if score >= START_LEAST][:AT_START]


def closest_at_start(words: str, part_map: dict[str, Any], jobs: list[Any]) -> list[dict[str, Any]]:
    """`jobs_at_start` over closed jobs handed in, by the same rule and in the same words: what the measure of memory shows a planner
    (amendment 6, `scripts/practice_memory.py`), where the jobs are a practice set's own and no database is read. Each job is read
    by its `record`, its `model`, the day it was closed (`closed_at`) and its id (`project_id`)."""
    if not isinstance(part_map, dict) or not isinstance(part_map.get("walls"), list):
        return []
    return _at_start(_ranked((words or "")[:MOST_WORDS] or None, part_map, list(jobs)))


# ---------------------------------------------------------------- a question about past jobs on a page that looks none up (amendment 8)

# What a page of the site answers a question about the engineer's own past jobs with: no page looks them up yet (the find is the MCP
# server's), and the theory pages hold no job. Said in these fixed words before any model is asked.
NOT_LOOKED_UP_HERE = ("Past jobs cannot be looked up on this page yet.",
                      "Each job you closed is in your projects: open it there to see its setup and results.",
                      "To work on a new part, say what to analyse: it is set up from your own words, and nothing is taken from a past job.")
_A_PAST_JOB = re.compile(r"\b(?:past|previous|earlier|prior|old|closed|last)\s+(?:[\w-]+\s+){0,3}?(?:jobs?|projects?)\b"
                         r"|\b(?:i|we|who)\s+closed\b|\blast time\b"
                         r"|\bmy\s+(?:last|previous|old|earlier)\s+(?!questions?\b|messages?\b|answers?\b|sentences?\b|requests?\b)")
_DONE_BY_US = re.compile(r"\b(?:have|had|did)\s+(?:i|we)\b(\s+(?:already|previously)\b)?")
_EARLIER = ("before", "already", "previously", "earlier")


def _reads_as(word: str, meant: str) -> bool:
    """A word that is `meant` or a slip of the keys for it ("befroe"): the same first letter and nearly the same letters."""
    return word == meant or (len(word) >= 5 and word[0] == meant[0] and SequenceMatcher(None, word, meant).ratio() >= 0.8)


def asks_about_past_jobs(question: str) -> bool:
    """Whether a question is about the engineer's own past jobs: it names one as past, closed, old or the last ("a past job like a hat
    stringer", "the floor beam we closed", "my last floor beam", "last time"), or asks whether they did something before ("have I
    solved a web plate before?"), a slip of the keys in that last word read too. "Before" inside a sentence is no past job ("does the
    bond fail before the plies?"), and neither is a closed section."""
    plain = re.sub(r"\s+", " ", question.replace("’", "'")).strip().lower()
    if _A_PAST_JOB.search(plain):
        return True
    done = _DONE_BY_US.search(plain)
    words = re.findall(r"[a-z]+", plain)
    return bool(done and (done.group(1) or (words and any(_reads_as(words[-1], meant) for meant in _EARLIER))))

