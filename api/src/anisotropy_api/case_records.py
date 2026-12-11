"""The case record of a model project (ADR-0222): the gate on what the agents remember of past jobs.

A model project is a job: a part, its setup, where each value came from and its last solve (ADR-0206). It is open until an engineer
named to do so closes it as verified, and only a closed job is ever found as memory: its design on its owner's shelf (ADR-0214
amendment 2), and later its record. Nothing here computes a result, calls a model or is a tool: no agent closes a job, and none
reads an open one.

A job can be closed only as it was solved. `not_ready` says in a sentence why one cannot be, or None:

- the model names a finished solve (`solve`), on the setup it holds now;
- that solve is a done part's solve of the project's owner;
- the part solved is the part the model keeps (the kept file's SHA-256 is the solved file's), so a part drawn or read again after its
  solve is not closed on the earlier answer;
- the solve has its receipt (a run record), which is where the versions that solved it are read from.

What a closing records beside who and when: the solve's job, the digest of the model as it stood, the solver's versions (`solver_of`)
and the agents' (`records.agents_of_project`). A job closed and then changed stays closed as it was closed: `view` says the model has
changed since (`changed_since`), and closing again records the model as it stands then.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import Engine

from . import design_library
from .coupon_jobs import PART_SOLVE
from .records import (CaseRow, JobRow, ProjectRow, Run, agents_of_project, close_case, fetch_case, fetch_job, fetch_run, inputs_digest, withdraw_case)

OPEN = "open"
WHY_MOST = 400
NO_SOLVE = "This model has no finished solve yet. Solve it and check the answer, then close the job."
SETUP_CHANGED = "The setup has changed since the last solve. Solve the model again, then close the job."
NOT_A_SOLVE = "The solve this model names is not a finished solve of yours. Solve the model again, then close the job."
NO_FILE = "This model keeps no part file, so the part that was solved cannot be told from the part it holds now. Open the model again, solve it, then close the job."
PART_CHANGED = "The part has been drawn or read again since the last solve. Solve the model again, then close the job."
NO_RECEIPT = "The last solve has no receipt, so the versions that solved it are not known. Solve the model again, then close the job."
NOT_A_MODEL = "Only a model's job can be closed."


class NotReady(ValueError):
    """A job that cannot be closed as it stands; the message is the sentence the engineer reads."""


def model_digest(model: dict[str, Any]) -> str:
    """The digest of a model as its project holds it (canonical JSON, `records.inputs_digest`)."""
    return inputs_digest(model)


def _solve_job(engine: Engine, project: ProjectRow, model: dict[str, Any]) -> tuple[JobRow, Run]:
    """The done solve a model names and its run record, when the model can be closed on it; `NotReady` with the reason otherwise."""
    solve = model.get("solve")
    if not isinstance(solve, dict) or not isinstance(solve.get("job"), str):
        raise NotReady(NO_SOLVE)
    if solve.get("setup") != model.get("setup"):
        raise NotReady(SETUP_CHANGED)
    try:
        job = fetch_job(engine, uuid.UUID(solve["job"]))
    except ValueError:
        job = None
    if job is None or job.state != "done" or (job.inputs or {}).get("kind") != PART_SOLVE \
            or job.user_email != project.user_email or (project.user_email is None and job.actor != project.actor):
        raise NotReady(NOT_A_SOLVE)
    kept = model.get("file")
    if not isinstance(kept, dict) or not isinstance(kept.get("sha256"), str):
        raise NotReady(NO_FILE)
    if kept["sha256"] != job.inputs.get("sha256"):
        raise NotReady(PART_CHANGED)
    run = None if job.run_id is None else fetch_run(engine, job.run_id)
    if run is None or run.status != "solved":
        raise NotReady(NO_RECEIPT)
    return job, run


def not_ready(engine: Engine, project: ProjectRow) -> str | None:
    """Why a project cannot be closed as it stands, in a sentence, or None when it can."""
    model = project.content.get("model") if project.kind == "model" else None
    if not isinstance(model, dict):
        return NOT_A_MODEL
    try:
        _solve_job(engine, project, model)
    except NotReady as exc:
        return str(exc)
    return None


def solver_of(job: JobRow, run: Run) -> dict[str, Any]:
    """The versions that solved a job, from its receipt: the engine's and the API's versions, the commit the service was built from,
    the run record and when the solve ended."""
    return {"engine_version": run.engine_version, "api_version": run.api_version, "git_commit": run.git_commit, "run": str(run.id),
            "solved_at": None if job.finished_at is None else job.finished_at.isoformat()}


def close(engine: Engine, project: ProjectRow, *, closed_by: str, now: dt.datetime) -> CaseRow:
    """A model project closed as verified by `closed_by`, an engineer the caller has already found is named to close (the route's own
    check; nothing here is reachable by an agent). `NotReady` when it cannot be closed as it stands. Its design is written onto its
    owner's shelf as the model stands now, when the part is one our reader names (`design_library.kept_design`)."""
    model = project.content.get("model") if project.kind == "model" else None
    if not isinstance(model, dict):
        raise NotReady(NOT_A_MODEL)
    if not isinstance(closed_by, str) or not closed_by.strip():
        raise ValueError("a job is closed by someone: an engineer's signed-in email")
    job, run = _solve_job(engine, project, model)
    return close_case(engine, project_id=project.id, closed_by=closed_by.strip().lower(), job_id=str(job.id), model_sha256=model_digest(model),
                      solver=solver_of(job, run), agents=agents_of_project(engine, project.id),
                      design=design_library.kept_design(project.id, project.name, model), now=now)


def withdraw(engine: Engine, project: ProjectRow, *, by: str, why: str, now: dt.datetime) -> CaseRow | None:
    """A closed job withdrawn from memory by its owner, with the reason in their words; None when it is not closed."""
    why = why.strip() if isinstance(why, str) else ""
    if not 0 < len(why) <= WHY_MOST:
        raise ValueError(f"a withdrawal says why, in 1 to {WHY_MOST} characters")
    return withdraw_case(engine, project.id, by=by, why=why, now=now)


def view(engine: Engine, project: ProjectRow, *, may_close: bool) -> dict[str, Any]:
    """A project's case as its owner reads it: open, closed or withdrawn; who closed it and when, on which solve, by which versions;
    whether the model has changed since it was closed; whether a design of it is remembered; and whether it can be closed now
    (`ready`, else `not_ready` says why) and whether this requester may close it."""
    row = fetch_case(engine, project.id)
    model = project.content.get("model") if project.kind == "model" else None
    reason = not_ready(engine, project)
    shown: dict[str, Any] = {"status": OPEN if row is None else row.status, "may_close": may_close, "ready": reason is None, "not_ready": reason,
                             "closed_by": None, "closed_at": None, "withdrawn_by": None, "withdrawn_at": None, "withdrawn_why": None,
                             "job": None, "solver": None, "agents": None, "changed_since": None, "remembered": False}
    if row is None:
        return shown
    changed = None if not isinstance(model, dict) else model_digest(model) != row.model_sha256
    return {**shown, "closed_by": row.closed_by, "closed_at": row.closed_at.isoformat(), "withdrawn_by": row.withdrawn_by,
            "withdrawn_at": None if row.withdrawn_at is None else row.withdrawn_at.isoformat(), "withdrawn_why": row.withdrawn_why,
            "job": row.job_id, "solver": row.solver, "agents": row.agents, "changed_since": changed,
            "remembered": row.status == "closed"
            and design_library.design(str(project.id), engine=engine, actor=project.actor, user_email=project.user_email) is not None}

