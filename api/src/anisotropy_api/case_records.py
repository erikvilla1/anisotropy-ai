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

What a closing keeps of the job (amendment 2): the model as it was closed, and the case record (`case_record`), which is read, never
worked out. Every value in it is the model's, the closed solve's answer as the solver printed it (`anisotropy.part-result.v1`), or a
row the project's requests left:

- `asked`: the engineer's own sentences in order, each with how its request ended and what its stages were to do; the sentences after
  the first are where an engineer's corrections are read;
- `part`: its name, what our reader says it is, how many walls of each role, the library design it is and its named sizes;
- `layups`, `supports`, `loads`, `analysis`: the setup as the model states it, a region's plies as its materials, angles and thickness;
- `stated`: each thing of the setup with where it came from (the engineer's words quoted, the file, an agent, our rule);
- `governed`: the wall with the lowest strength ratio, as the answer printed that wall; `displacement`, `checks`, `mesh`, `solver`;
- `report`: the project's last report by its id, or none.

`governed` picks one of the answer's own rows (the lowest of the ratios printed), which is the only choice made here. A job is closed
only with its answer in hand: `NotReady` when the answer handed in is not a solved part-result.
"""

from __future__ import annotations

import datetime as dt
import uuid
from typing import Any

from sqlalchemy import Engine

from . import design_library, solver_faults
from .coupon_jobs import PART_SOLVE
from .records import (CaseRow, JobRow, ProjectRow, Run, agents_of_project, close_case, fetch_case, fetch_job, fetch_run, inputs_digest,
                      last_report_of_project, requests_of_project, withdraw_case)

OPEN = "open"
WHY_MOST = 400
NO_SOLVE = "This model has no finished solve yet. Solve it and check the answer, then close the job."
SETUP_CHANGED = "The setup has changed since the last solve. Solve the model again, then close the job."
NOT_A_SOLVE = "The solve this model names is not a finished solve of yours. Solve the model again, then close the job."
NO_FILE = "This model keeps no part file, so the part that was solved cannot be told from the part it holds now. Open the model again, solve it, then close the job."
PART_CHANGED = "The part has been drawn or read again since the last solve. Solve the model again, then close the job."
NO_RECEIPT = "The last solve has no receipt, so the versions that solved it are not known. Solve the model again, then close the job."
NOT_A_MODEL = "Only a model's job can be closed."
FAULT_SINCE = ("A fault in the solver was fixed after this model was last solved, and it touches this job: {what} Solve the model "
               "again, then close the job.")
NO_ANSWER = "The last solve's answer could not be read right now, so the job cannot be closed on it. Try again in a minute; if it stays so, solve the model again."
RECORD_SCHEMA = "anisotropy.case-record.v1"
RESULT_SCHEMA = "anisotropy.part-result.v1"
DISPLACEMENT_CHECK = "displacement"  # `anisotropy_fea.part_settle.DISPLACEMENT_CHECK`: whether the displacement settled as the mesh was refined
ASKED_MOST = 60  # the requests a record lists, the last ones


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
    since = solver_faults.touching(solver_faults.features(model), solver_of(job, run)["faults_fixed"])
    if since:  # a solve made before a fault was fixed is no solve to close a job on (the plan's gate 4)
        raise NotReady(FAULT_SINCE.format(what=since[0]["what"]))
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
    the run record, when the solve ended, and the solver faults that build had fixed (`solver_faults.fixed_here`, as the solve's run
    record lists them; None for a solve older than those lists)."""
    return {"engine_version": run.engine_version, "api_version": run.api_version, "git_commit": run.git_commit, "run": str(run.id),
            "solved_at": None if job.finished_at is None else job.finished_at.isoformat(),
            "faults_fixed": (run.response or {}).get("faults_fixed") if isinstance((run.response or {}).get("faults_fixed"), list) else None}


def pulled_back(row: CaseRow) -> list[dict[str, Any]]:
    """The solver faults that pull a closed job back (ADR-0222 amendment 4): each fault fixed since its solve that touches what it
    solved, as `solver_faults.touching` tells them; none for a job that is not closed. A job pulled back is not remembered: it is
    found by no one until it is solved again and closed again, or withdrawn."""
    if row.status != "closed":
        return []
    return solver_faults.touching(solver_faults.features(row.model), (row.solver or {}).get("faults_fixed"))


def solved_job(engine: Engine, project: ProjectRow) -> uuid.UUID:
    """The solve a project can be closed on, by its job's id; `NotReady` with the reason when it cannot be closed as it stands. The
    caller reads that job's answer and hands it to `close`."""
    model = project.content.get("model") if project.kind == "model" else None
    if not isinstance(model, dict):
        raise NotReady(NOT_A_MODEL)
    return _solve_job(engine, project, model)[0].id


def _numbers(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def governed(result: dict[str, Any]) -> dict[str, Any] | None:
    """The wall that governs an answer: the one whose lowest strength ratio is the lowest printed, as the answer printed it (the first
    of equals). None for an answer that prints no ratio, as a frequencies analysis does."""
    walls = [wall for wall in result.get("walls") or [] if isinstance(wall, dict) and _numbers(wall.get("lowest_strength_ratio"))]
    return None if not walls else dict(min(walls, key=lambda wall: wall["lowest_strength_ratio"]))


def _layup(region: dict[str, Any]) -> dict[str, Any]:
    """A region of the setup as a record states it: its walls, and its plies as their materials, their angles in order and each one's
    thickness, as the model holds them."""
    plies = [ply for ply in region.get("plies") or [] if isinstance(ply, dict)]
    return {"id": region.get("id"), "walls": list(region.get("walls") or []), "plies": len(plies),
            "materials": sorted({str(ply["material"]) for ply in plies if ply.get("material") is not None}),
            "angles_degrees": [ply.get("angle_degrees") for ply in plies], "thicknesses_mm": [ply.get("thickness_mm") for ply in plies]}


def case_record(name: str, model: dict[str, Any], result: dict[str, Any], *, asked: list[dict[str, Any]], report: dict[str, Any] | None) -> dict[str, Any]:
    """What is kept of a closed job (`anisotropy.case-record.v1`), read from the model as it is closed, the closed solve's answer and
    the project's requests. Nothing is worked out: `governed` is one of the answer's own rows."""
    part_map = model.get("part_map") if isinstance(model.get("part_map"), dict) else {}
    setup = model.get("setup") if isinstance(model.get("setup"), dict) else {}
    kind = part_map.get("kind") if isinstance(part_map.get("kind"), dict) else {}
    walls = [wall for wall in part_map.get("walls") or [] if isinstance(wall, dict)]
    roles: dict[str, int] = {}
    for wall in walls:
        role = (wall.get("role") or {}).get("is") if isinstance(wall.get("role"), dict) else None
        if isinstance(role, str):
            roles[role] = roles.get(role, 0) + 1
    design = model.get("design") if isinstance(model.get("design"), dict) else None
    sources = model.get("sources") if isinstance(model.get("sources"), dict) else {}
    displacement = result.get("displacement") if isinstance(result.get("displacement"), dict) else None
    return {
        "schema": RECORD_SCHEMA,
        "name": name,
        "asked": list(asked)[-ASKED_MOST:],
        "part": {"name": part_map.get("name"), "kind": kind.get("is"), "says": kind.get("says"), "walls": len(walls), "roles": dict(sorted(roles.items())),
                 "design": None if design is None else {"id": design.get("id"), "sizes": design.get("sizes")},
                 "drawn": isinstance(model.get("drawn"), dict)},
        "layups": [_layup(region) for region in setup.get("regions") or [] if isinstance(region, dict)],
        "supports": [dict(support) for support in setup.get("supports") or [] if isinstance(support, dict)],
        "loads": [dict(load) for load in setup.get("loads") or [] if isinstance(load, dict)],
        "analysis": setup.get("analysis", "static"),
        "stated": [{"id": str(thing), "source": entry.get("source"), "quote": entry.get("quote")}
                   for thing, entry in sorted(sources.items()) if isinstance(entry, dict)],
        "governed": governed(result),
        "displacement": None if displacement is None else dict(displacement),
        "checks": [dict(check) for check in result.get("checks") or [] if isinstance(check, dict)],
        "mesh": dict(result["mesh"]) if isinstance(result.get("mesh"), dict) else None,
        "solver": dict(result["solver"]) if isinstance(result.get("solver"), dict) else None,
        "report": report,
    }


def design_result(job: JobRow, model: dict[str, Any], result: dict[str, Any], now: dt.datetime) -> dict[str, Any]:
    """The closed solve's answer as its design's one result (ADR-0214): the governing wall and the displacement as printed, the solver
    as the answer names it, and whether the displacement settled when the answer has that check (None when it has none)."""
    solver = result.get("solver") if isinstance(result.get("solver"), dict) else {}
    settled = next((check.get("passed") for check in result.get("checks") or []
                    if isinstance(check, dict) and check.get("name") == DISPLACEMENT_CHECK and isinstance(check.get("passed"), bool)), None)
    setup = model.get("setup") if isinstance(model.get("setup"), dict) else {}
    return {"job_id": str(job.id), "analysis": str(setup.get("analysis", "static")),
            "summary": {"governed": governed(result), "displacement": result.get("displacement") if isinstance(result.get("displacement"), dict) else None},
            "solver": " ".join(str(part) for part in (solver.get("name"), solver.get("version")) if part) or "not named",
            "settled": settled, "made_at": job.finished_at or now}


def close(engine: Engine, project: ProjectRow, *, closed_by: str, result: dict[str, Any] | None, now: dt.datetime) -> CaseRow:
    """A model project closed as verified by `closed_by`, an engineer the caller has already found is named to close (the route's own
    check; nothing here is reachable by an agent), on `result`, the answer of the solve `solved_job` names, as the caller read it.
    `NotReady` when it cannot be closed as it stands, or when the answer is not a solved part-result. The model as it stands and its
    case record are kept with the closing, and its design is written onto its owner's shelf with that answer as its result, when the
    part is one our reader names (`design_library.kept_design`)."""
    model = project.content.get("model") if project.kind == "model" else None
    if not isinstance(model, dict):
        raise NotReady(NOT_A_MODEL)
    if not isinstance(closed_by, str) or not closed_by.strip():
        raise ValueError("a job is closed by someone: an engineer's signed-in email")
    job, run = _solve_job(engine, project, model)
    if not isinstance(result, dict) or result.get("schema") != RESULT_SCHEMA or result.get("state") != "solved":
        raise NotReady(NO_ANSWER)
    record = case_record(project.name, model, result, asked=requests_of_project(engine, project.id, ASKED_MOST),
                         report=last_report_of_project(engine, project.id))
    return close_case(engine, project_id=project.id, closed_by=closed_by.strip().lower(), job_id=str(job.id), model_sha256=model_digest(model),
                      solver=solver_of(job, run), agents=agents_of_project(engine, project.id),
                      design=design_library.kept_design(project.id, project.name, model), now=now,
                      model=model, record=record, design_result=design_result(job, model, result, now))


def withdraw(engine: Engine, project: ProjectRow, *, by: str, why: str, now: dt.datetime) -> CaseRow | None:
    """A closed job withdrawn from memory by its owner, with the reason in their words; None when it is not closed."""
    why = why.strip() if isinstance(why, str) else ""
    if not 0 < len(why) <= WHY_MOST:
        raise ValueError(f"a withdrawal says why, in 1 to {WHY_MOST} characters")
    return withdraw_case(engine, project.id, by=by, why=why, now=now)


def view(engine: Engine, project: ProjectRow, *, may_close: bool) -> dict[str, Any]:
    """A project's case as its owner reads it: open, closed or withdrawn; who closed it and when, on which solve, by which versions;
    whether the model has changed since it was closed; the solver faults fixed since its solve that pull it back (`pulled_back`);
    whether it is remembered (closed, with its case record, and not pulled back) and whether a design
    of it is on the owner's shelf; the case record while it is closed; and whether it can be closed now (`ready`, else `not_ready`
    says why) and whether this requester may close it."""
    row = fetch_case(engine, project.id)
    model = project.content.get("model") if project.kind == "model" else None
    reason = not_ready(engine, project)
    shown: dict[str, Any] = {"status": OPEN if row is None else row.status, "may_close": may_close, "ready": reason is None, "not_ready": reason,
                             "closed_by": None, "closed_at": None, "withdrawn_by": None, "withdrawn_at": None, "withdrawn_why": None,
                             "job": None, "solver": None, "agents": None, "changed_since": None, "remembered": False, "design_kept": False,
                             "record": None, "pulled_back": []}
    if row is None:
        return shown
    changed = None if not isinstance(model, dict) else model_digest(model) != row.model_sha256
    since = pulled_back(row)
    return {**shown, "closed_by": row.closed_by, "closed_at": row.closed_at.isoformat(), "withdrawn_by": row.withdrawn_by,
            "withdrawn_at": None if row.withdrawn_at is None else row.withdrawn_at.isoformat(), "withdrawn_why": row.withdrawn_why,
            "job": row.job_id, "solver": row.solver, "agents": row.agents, "changed_since": changed,
            "pulled_back": since, "remembered": row.status == "closed" and row.record is not None and not since,
            "design_kept": row.status == "closed"
            and design_library.design(str(project.id), engine=engine, actor=project.actor, user_email=project.user_email) is not None,
            "record": row.record if row.status == "closed" else None}

