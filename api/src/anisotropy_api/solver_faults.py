"""Solver faults that pull remembered jobs back (ADR-0222 amendment 4, the plan's gate 4).

A fault is a reviewed file of the repository, `library/solver-faults/<id>.json` (`SCHEMA`), added by the change that fixes it. It
says in plain words what was wrong and which jobs it touches. Because the file ships with the fix, a build that holds the file is a
build that has the fault fixed: `fixed_here` is that build's list, and every part's solve writes it into its run record
(`faults_fixed`). So whether a job was solved before a fix is read from the job's own receipt, never from a clock or a version
number.

A closed job is pulled back by a fault when its solve's receipt does not list the fault as fixed and the fault touches what the job
solved (`touching`). A solve older than these lists has none, so every fault that touches it pulls it back; a job that keeps no model
(`features` None) is touched by every fault. Both are the cautious side: a memory is set aside sooner than trusted wrongly.

What a fault touches is told by what a model states before any solve, so it can be asked of an open model too (`touches`): the kind
of analysis, the kinds of load and of support in its setup, and the kind of part our reader names. A support that moves its edges
(`moves_mm`, not all zero) is also of the kind `moved` (`MOVED`, amendment 10), so a fault of moved supports touches the jobs that
have one and no other. A key left out narrows nothing; a fault with no key touches every job.

Nothing here calls a model, solves, or changes a row: it reads files and compares.
"""

from __future__ import annotations

import datetime as dt
import json
import re
from functools import cache
from pathlib import Path
from typing import Any

SCHEMA = "anisotropy.solver-fault.v1"
REPO = Path(__file__).resolve().parents[3]
FOLDER = REPO / "library" / "solver-faults"
# What a fault may narrow by, each a list of which the job must have one: the analysis the setup asks, a load's kind (`is`), a
# support's kind (`holds`, and `MOVED` where it moves its edges), and the kind of part our reader names (`part_map.kind.is`).
TOUCHES = ("analysis", "loads", "supports", "part_kinds")
MOVED = "moved"
KEYS = frozenset({"schema", "id", "found", "what", "touches", "record"})
ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
ID_MOST = 60
WHAT_LEAST, WHAT_MOST = 20, 400


class FaultRefused(ValueError):
    """A fault file this library cannot hold; the message says which file and why."""


def checked(fault: Any, name: str) -> dict[str, Any]:
    """A fault file's content, held strictly (a mistyped key would otherwise widen or narrow what is pulled back without a word)."""
    if not isinstance(fault, dict) or set(fault) - KEYS or not {"schema", "id", "found", "what", "touches"} <= set(fault):
        raise FaultRefused(f"{name}: a fault has schema, id, found, what and touches, and may have record; nothing else")
    if fault["schema"] != SCHEMA:
        raise FaultRefused(f"{name}: schema is not {SCHEMA}")
    if not isinstance(fault["id"], str) or not ID.fullmatch(fault["id"]) or len(fault["id"]) > ID_MOST:
        raise FaultRefused(f"{name}: id is lower-case words joined by hyphens, at most {ID_MOST} characters")
    try:
        dt.date.fromisoformat(fault["found"])
    except (TypeError, ValueError) as exc:
        raise FaultRefused(f"{name}: found is the day it was found, as YYYY-MM-DD") from exc
    what = fault["what"]
    if not isinstance(what, str) or not WHAT_LEAST <= len(what) <= WHAT_MOST or "\n" in what or what != what.strip():
        raise FaultRefused(f"{name}: what is one line of {WHAT_LEAST} to {WHAT_MOST} characters: what was wrong, as a job's owner reads it")
    touches = fault["touches"]
    if not isinstance(touches, dict) or set(touches) - set(TOUCHES):
        raise FaultRefused(f"{name}: touches may narrow by {', '.join(TOUCHES)} only")
    for key, values in touches.items():
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v for v in values) or len(set(values)) != len(values):
            raise FaultRefused(f"{name}: touches.{key} is a list of one or more names, each once; leave the key out to narrow nothing")
    if "record" in fault and (not isinstance(fault["record"], str) or not fault["record"].strip()):
        raise FaultRefused(f"{name}: record names the decision record of the fix")
    return fault


def faults(folder: Path | None = None) -> tuple[dict[str, Any], ...]:
    """Every fault of a folder (`FOLDER`, `library/solver-faults/`, by default), by id; read once per process and folder. A file is
    named for its fault."""
    return _read(folder or FOLDER)


@cache
def _read(folder: Path) -> tuple[dict[str, Any], ...]:
    found = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            fault = checked(json.loads(path.read_text(encoding="utf-8")), path.name)
        except json.JSONDecodeError as exc:
            raise FaultRefused(f"{path.name}: not JSON ({exc.msg})") from exc
        if path.stem != fault["id"]:
            raise FaultRefused(f"{path.name} holds the fault {fault['id']}; a file is named for its fault")
        found.append(fault)
    return tuple(found)


def fixed_here(folder: Path | None = None) -> list[str]:
    """The ids of the faults this build has fixed: every fault whose file it holds. Written into a solve's run record."""
    return [fault["id"] for fault in faults(folder)]


def features(model: dict[str, Any] | None) -> dict[str, Any] | None:
    """What a fault is asked of a model: its analysis, its loads' and supports' kinds (with `MOVED` where a support moves its edges)
    and its part's kind. None for no model."""
    if not isinstance(model, dict):
        return None
    setup = model.get("setup") if isinstance(model.get("setup"), dict) else {}
    part_map = model.get("part_map") if isinstance(model.get("part_map"), dict) else {}
    kind = part_map.get("kind")
    supports = [support for support in setup.get("supports") or [] if isinstance(support, dict)]
    moved = any(isinstance(support.get("moves_mm"), list) and any(isinstance(m, (int, float)) and m != 0 for m in support["moves_mm"])
                for support in supports)
    return {"analysis": [str(setup.get("analysis", "static"))],
            "loads": sorted({str(load["is"]) for load in setup.get("loads") or [] if isinstance(load, dict) and load.get("is")}),
            "supports": sorted({str(support["holds"]) for support in supports if support.get("holds")} | ({MOVED} if moved else set())),
            "part_kinds": [kind["is"]] if isinstance(kind, dict) and isinstance(kind.get("is"), str) else []}


def touches(fault: dict[str, Any], of: dict[str, Any] | None) -> bool:
    """Whether a fault touches a job with these features: for every key the fault narrows by, the job has one of its names. A job
    whose features are not known (None) is touched by every fault."""
    if of is None:
        return True
    return all(set(names) & set(of.get(key) or []) for key, names in fault["touches"].items())


def touching(of: dict[str, Any] | None, faults_fixed: Any, *, folder: Path | None = None) -> list[dict[str, Any]]:
    """The faults that pull a job back: each fault this build knows that the job's solve does not list as fixed (`faults_fixed`, the
    list its run record holds; anything else, as an older solve's nothing, lists none) and that touches the job. As the owner reads
    them: the fault's id, the day it was found, what was wrong and the record of its fix."""
    fixed = {name for name in faults_fixed if isinstance(name, str)} if isinstance(faults_fixed, list) else set()
    return [{"fault": fault["id"], "found": fault["found"], "what": fault["what"], "record": fault.get("record")}
            for fault in faults(folder) if fault["id"] not in fixed and touches(fault, of)]
