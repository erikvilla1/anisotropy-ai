"""Run records: the table every solve is written to (ADR-0026). Nothing here computes a result.

A row is the receipt of one request: the inputs as received, the versions that answered, the
response or the rejection, and who asked. Rows are never updated or deleted; the database enforces
that with a trigger created by the first migration. A correction is a new row whose
`supersedes_run_id` names the old one.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import subprocess
import uuid
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

from contextlib import contextmanager

from sqlalchemy import (JSON, BigInteger, Boolean, CheckConstraint, DateTime, Engine, Float, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, Uuid,
                        and_, create_engine, delete, func, inspect, select, text, update)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import make_url
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .access import BATCH_DOMAIN
from .model_costs import FEATURES, SOURCES, ModelCall

# Who triggered a run. Adding one is a migration, so a new consumer is a reviewed change.
# `founder-agent` is the founder's own tooling outside this repository, an outside client of the API (ADR-0028);
# `studio` is the website's coupon studio (ADR-0051, migration 0004); `browser` is for the hosted tier's clients (ADR-0056, migration 0005).
ACTORS = ("founder-terminal", "calculator", "founder-agent", "assistant", "test", "studio", "browser")
STATUSES = ("solved", "rejected")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "runs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now()"))
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    # The route that answered, e.g. /v1/cases/solve; says how to read `inputs` and `response`.
    endpoint: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    # The request exactly as received: {"case": {...}} or {"toml": "..."}.
    # none_as_null: a Python None is SQL NULL, not the JSON value null, so the check constraints see it.
    inputs: Mapped[dict] = mapped_column(JSONB(none_as_null=True), nullable=False)
    inputs_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    engine_version: Mapped[str] = mapped_column(String(40), nullable=False)
    api_version: Mapped[str] = mapped_column(String(40), nullable=False)
    git_commit: Mapped[str | None] = mapped_column(String(40))
    # The CaseResponse body as returned (results, criteria, material provenance, comparison, problems).
    response: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    # The 422 detail when the engine or the contract rejected the request.
    error: Mapped[str | None] = mapped_column(Text)
    supersedes_run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("runs.id"))
    # Filled only when a language model drafted the inputs (planned assistant).
    llm_provider: Mapped[str | None] = mapped_column(String(40))
    llm_model_version: Mapped[str | None] = mapped_column(String(80))
    # The email Cloudflare Access verified for the request (ADR-0056, migration 0005); empty with Access off, and for a service token.
    user_email: Mapped[str | None] = mapped_column(String(320))
    # The request worked as stages this row is part of, and what in it made the row (ADR-0191, migration 0024): the trace is the
    # request's id (`agent_requests.id`), the parent a stage's id or the request's. Empty for every row outside such a request.
    trace_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))

    __table_args__ = (
        CheckConstraint(f"actor IN ({_sql_list(ACTORS)})", name="runs_actor_known"),
        CheckConstraint(f"status IN ({_sql_list(STATUSES)})", name="runs_status_known"),
        CheckConstraint("(status = 'solved') = (response IS NOT NULL)", name="runs_solved_has_response"),
        CheckConstraint("(status = 'rejected') = (error IS NOT NULL)", name="runs_rejected_has_error"),
    )


JOB_STATES = ("queued", "running", "done", "stopped", "refused")  # queued since migration 0008 (the job queue)


class JobRow(Base):
    """A coupon job's status (ADR-0050 amendment 2, migration 0006): what GET /v1/coupon-jobs answers once the process that ran the
    job is gone. Unlike a run, a row changes: `running` when the job starts, then `done`, `stopped` or `refused` with what the tool
    reported, the files by key, where the store keeps them (`stored`) and the receipt's `run_id`. The receipt itself stays the
    immutable run record (ADR-0026). `process` names the API process that ran the job, so a new process can tell which running
    rows it never saw end."""

    __tablename__ = "jobs"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    stage: Mapped[str | None] = mapped_column(Text)
    stages_done: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    stages: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    coupon: Mapped[str | None] = mapped_column(Text)
    attempt: Mapped[str | None] = mapped_column(Text)
    message: Mapped[str | None] = mapped_column(Text)
    inputs: Mapped[dict] = mapped_column(JSONB, nullable=False)
    outputs: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    stored: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    started_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("runs.id"))
    log_tail: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    process: Mapped[str] = mapped_column(String(36), nullable=False)
    # The project the job was started for (ADR-0062 part 6, migration 0007); None for a job started without one.
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id"))
    # The job queue (ADR-0056 amendment 3, migration 0008): what a solver container needs to run a queued job (the coupon's name or
    # the input's object key, and the tool's options), the last sign of life of the container running it, and that container's peak
    # memory when the job ended.
    source: Mapped[str | None] = mapped_column(Text)
    options: Mapped[list] = mapped_column(JSONB, nullable=False, server_default=text("'[]'::jsonb"))
    heartbeat_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    peak_memory_bytes: Mapped[int | None] = mapped_column(BigInteger)
    # Where a job's time goes (ADR-0056 amendment 6, migration 0009): when its solver took it up, and the seconds of each of the tool's
    # stages and of the solver's own phases (restore_s, lock_wait_s, gate_s, upload_s).
    claimed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    timings: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    # The answer in a few values, as the run's tool picked it from the summary our engine wrote (ADR-0109, migration 0012): what the list
    # of past analyses shows. None for a job that did not end done, one before the migration, or a result without a criterion.
    answer: Mapped[dict | None] = mapped_column(JSONB)
    # Identical solves made once (ADR-0234, migration 0039): what the job solves, by its key (`reuse`), None for a job always solved for
    # itself; and whether its solver took a kept solve in place of its own, which nothing outside this table says.
    solve_key: Mapped[str | None] = mapped_column(Text)
    solve_reused: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))

    __table_args__ = (CheckConstraint(f"state IN ({_sql_list(JOB_STATES)})", name="jobs_state_known"),)


QA_LAYERS = ("data", "physics", "fea", "output", "software")  # anisotropy_fea.qa.LAYERS on the day of migration 0018
QA_VERDICTS = ("pass", "warn", "block")
QA_CHECK_ID = re.compile(r"[A-Z][A-Z0-9_-]{1,63}")


class QACheckRow(Base):
    """One quality check of one coupon job (ADR-0137, migration 0018): its layer, id and rule version, its verdict, its label and
    message as a customer reads them, what it measured and the record or clause behind it. Written once when the job ends done, from
    the QA file the run's tool wrote; never updated or deleted, which a trigger enforces as the runs table's does (ADR-0026). The job's
    owner is the owner of its checks."""

    __tablename__ = "qa_checks"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    job_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("jobs.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    recorded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    layer: Mapped[str] = mapped_column(String(10), nullable=False)
    check_id: Mapped[str] = mapped_column(String(64), nullable=False)
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    verdict: Mapped[str] = mapped_column(String(5), nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[dict] = mapped_column(JSONB, nullable=False)
    basis: Mapped[str] = mapped_column(String(40), nullable=False)

    __table_args__ = (CheckConstraint(f"layer IN ({_sql_list(QA_LAYERS)})", name="qa_checks_layer_known"),
                      CheckConstraint(f"verdict IN ({_sql_list(QA_VERDICTS)})", name="qa_checks_verdict_known"),
                      CheckConstraint("version >= 1", name="qa_checks_version_positive"),
                      UniqueConstraint("job_id", "position", name="qa_checks_one_per_place"))


PROJECT_KINDS = ("fea", "laminate", "wing", "model")  # a wing since migration 0014 (ADR-0122), a model since 0030 (ADR-0206 amendment 6)


class ProjectRow(Base):
    """A workspace project (ADR-0062 part 6, migration 0007): the rows of a coupon test, the draft of a laminate problem or a wing's
    description (ADR-0122, migration 0014), as the page states them, under a name the engineer gives. `content` is the page's own object; the fea package judges a coupon's rows at check
    time as always (ADR-0051), and the designation it derived is written back here with the check's run. The owner is the signed-in
    email behind Cloudflare Access (ADR-0056), or, locally, the actor. Rows here change; the runs stay the immutable receipts."""

    __tablename__ = "projects"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    form_version: Mapped[str | None] = mapped_column(String(20))
    units: Mapped[str | None] = mapped_column(String(20))
    designation: Mapped[str | None] = mapped_column(Text)
    last_check_run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("runs.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (CheckConstraint(f"kind IN ({_sql_list(PROJECT_KINDS)})", name="projects_kind_known"),)


# What a conversation is about (ADR-0235, migration 0040): a bonded joint, a patch repair a bolted joint (migration 0042) or a flush scarf (0043), whose values it holds itself, or a project of
# one of the kinds above, whose id it shares and whose values the project holds; or the opening chat's, about no work yet (migration 0041).
CONVERSATION_KINDS = ("chat", "joint", "repair", "bolted", "scarf", *PROJECT_KINDS)


class ConversationRow(Base):
    """A conversation of the workspace (ADR-0235, migration 0040): the talk between an engineer and the assistant, as the page states it,
    with the joint or the patch it is about. The owner is the signed-in email behind Cloudflare Access (ADR-0056), or, locally, the
    actor, as a project's is. `revision` counts its saves from 1 and `writer` names the open page that made the last one, so a page that
    holds an older copy is refused instead of writing over a newer one."""

    __tablename__ = "conversations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    content: Mapped[dict] = mapped_column(JSON, nullable=False)  # JSON, not JSONB: read back as written, its keys in the page's order
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    writer: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (CheckConstraint(f"kind IN ({_sql_list(CONVERSATION_KINDS)})", name="conversations_kind_known"),
                      CheckConstraint("revision >= 1", name="conversations_revision_positive"))


VERSION_MAKERS = ("you", "assistant")


class ModelVersionRow(Base):
    """A version of a project's model (ADR-0143, migration 0016; the versions of ADR-0113 kept by the server instead of the browser): the
    setup after one settled change, who made it (the engineer, or the assistant from a message of theirs) and why, what it changed in
    lines, and the run made from it with its answer as the page printed it. Numbered from 1 within the project; going back is a new
    version, so no earlier one is rewritten except to note the run made from it. `digest` tells a change from none (`setup_key`)."""

    __tablename__ = "model_versions"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    n: Mapped[int] = mapped_column(Integer, primary_key=True)
    made_by: Mapped[str] = mapped_column(String(12), nullable=False)
    why: Mapped[str | None] = mapped_column(Text)
    changes: Mapped[list] = mapped_column(JSONB, nullable=False)
    content: Mapped[dict] = mapped_column(JSONB, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    job_id: Mapped[str | None] = mapped_column(String(64))
    result: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (CheckConstraint(f"made_by IN ({_sql_list(VERSION_MAKERS)})", name="model_versions_maker_known"),
                      CheckConstraint("n >= 1", name="model_versions_n_positive"))


# A plan's states (ADR-0144, migration 0017), as `planner.STATES` names them; and those of a request that asked no model, which are not
# counted against the day's planned requests. What a plan plans on, as `planner.KINDS` names them: a repair is no kept project.
PLAN_STATES = ("proposed", "question", "refused", "unavailable", "capped", "approved", "running", "done", "stopped")
PLANS_UNCOUNTED = ("capped", "unavailable")
# A draft, like a repair's plan, names no project (ADR-0163), and nor does a part's plan, whose map and setup the page holds (ADR-0171).
PLAN_KINDS = ("coupon", "plate", "wing", "repair", "draft", "part", "joint", "bolted", "scarf")
PROJECTLESS_KINDS = ("repair", "draft", "part", "joint", "bolted", "scarf")


class AgentPlanRow(Base):
    """A plan of the workspace's planner (ADR-0144, migration 0017): one engineer's sentence read into typed tool steps, with who asked,
    what it plans on (`kind`), its state, its steps as they run (each with its own state and note), the setup it was worked out on
    (`base`, the digest of the content or of the repair's description), the question asked back or why there is no plan, the words not
    read, who wrote it, and the job and version its approval made. A coupon's, a plate's or a wing's goes with its project and is the
    project owner's (`owns_project`); a repair's names no project, since the page holds the repair, and is its asker's (`owns_plan`), and so
    does a first draft (ADR-0163, migration 0019), whose part is made on the CAD page only once the engineer applies it, and a part's plan
    (ADR-0171, migration 0020), whose part map and setup the page holds, and a bonded joint's (ADR-0184 amendment 2, migration 0022),
    whose table the page holds."""

    __tablename__ = "agent_plans"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    ask: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(12), nullable=False)
    steps: Mapped[list] = mapped_column(JSONB, nullable=False)
    base: Mapped[str] = mapped_column(String(64), nullable=False)
    question: Mapped[str | None] = mapped_column(Text)
    unread: Mapped[list] = mapped_column(JSONB, nullable=False)
    reason: Mapped[str | None] = mapped_column(Text)
    writer: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str | None] = mapped_column(String(80))
    job_id: Mapped[str | None] = mapped_column(String(64))
    version_n: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    approved_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # a sentence of several cases, planned one case at a time (ADR-0144 amendment 5, migration 0021): the words of each, and this plan's
    cases: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    case_words: Mapped[str | None] = mapped_column(Text)
    # the words its model was given, when a model was asked (ADR-0185 amendment 4, migration 0023): the planner (a folder of
    # api/specialists/planners/), the digest of its files, and each agent it is made of with the digest of that agent's files
    planner: Mapped[str | None] = mapped_column(String(40))
    planner_version: Mapped[str | None] = mapped_column(String(12))
    agents: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    # The request worked as stages this row is part of, and what in it made the row (ADR-0191, migration 0024): the trace is the
    # request's id (`agent_requests.id`), the parent a stage's id or the request's. Empty for every row outside such a request.
    trace_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    # the asker's own closed jobs its planner was shown beside the sentence (ADR-0222 amendment 7, migration 0036), each
    # `{job, name, closed}`, for the plan's card to name; [] when it was shown none
    past_jobs: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    # what its card says of its run (ADR-0251, migration 0048): what the plan changes, and every value the run is sent, in words; None where
    # the page's card does not say it
    run_card: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))

    __table_args__ = (CheckConstraint(f"state IN ({_sql_list(PLAN_STATES)})", name="agent_plans_state_known"),
                      CheckConstraint("(planner IS NULL) = (planner_version IS NULL)", name="agent_plans_planner_versioned"),
                      CheckConstraint(f"kind IN ({_sql_list(PLAN_KINDS)})", name="agent_plans_kind_known"),
                      CheckConstraint(f"(kind IN ({_sql_list(PROJECTLESS_KINDS)})) = (project_id IS NULL)", name="agent_plans_project_by_kind"))


REQUEST_STATES = ("staged", "working", "waiting", "question", "refused", "unavailable", "capped", "done", "stopped")  # `orchestrator.STATES`
REQUEST_KINDS = ("coupon", "plate", "wing", "repair", "part", "joint")  # `orchestrator.KINDS`: the kept projects, and a repair, a part and a joint, which come with each call


class AgentRequestRow(Base):
    """A request worked as stages (ADR-0191, migration 0024): one engineer's sentence on a kept project, the stages the orchestrator
    listed for it, each with its agents, the words it carries, its state, the plan it was planned as (`agent_plans.id`) or the run that
    read for it, and what it found; the request's state, the question asked back or why there are no stages, who wrote the list and the
    version of the orchestrator's file, and the cost cap it was made under. Its id is the trace every row made for it names
    (`trace_id` on runs, plans and model calls). It goes with its project and is the project owner's (`owns_project`)."""

    __tablename__ = "agent_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # none for a repair's request (migration 0026): a repair is no kept project, and the request is then the asker's (`owns_plan`)
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    ask: Mapped[str] = mapped_column(Text, nullable=False)
    state: Mapped[str] = mapped_column(String(12), nullable=False)
    stages: Mapped[list] = mapped_column(JSONB, nullable=False)
    question: Mapped[str | None] = mapped_column(Text)
    reason: Mapped[str | None] = mapped_column(Text)
    writer: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str | None] = mapped_column(String(80))
    orchestrator_version: Mapped[str | None] = mapped_column(String(12))
    cost_cap_usd: Mapped[Decimal] = mapped_column(Numeric(12, 6), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (CheckConstraint(f"state IN ({_sql_list(REQUEST_STATES)})", name="agent_requests_state_known"),
                      CheckConstraint(f"kind IN ({_sql_list(REQUEST_KINDS)})", name="agent_requests_kind_known"),
                      CheckConstraint("cost_cap_usd > 0", name="agent_requests_cap_positive"))


REPORT_KINDS = ("wing", "coupon", "plate")  # `report.KINDS`: the kinds of project a report is written for today (migration 0027)


class AgentReportRow(Base):
    """A report of a project (ADR-0192, migration 0025): how its model was analysed, written by the Report agent from the project's runs.
    The record it was written from (`record`: its facts, the verdict and the limits in the product's sentences, the theory on offer and
    the runs read) and its digest; the sections as shown, each the model's words or code's with their theory (its equations as the page
    printed them) and their rows (each value as the record printed it), so a report reads as it was written; who
    wrote them, and when a model's were set aside, why (`withheld`, `reason`); the version of the Report agent's file. It goes with its
    project and is the project owner's (`owns_project`). Rows are only added: a report is written again as a new one. The request
    worked as stages it was written for, when there is one, is its trace (`trace_id`, `parent_id` its stage)."""

    __tablename__ = "agent_reports"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    kind: Mapped[str] = mapped_column(String(8), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    record: Mapped[dict] = mapped_column(JSONB, nullable=False)
    record_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    sections: Mapped[list] = mapped_column(JSONB, nullable=False)
    writer: Mapped[str] = mapped_column(String(20), nullable=False)
    model: Mapped[str | None] = mapped_column(String(80))
    withheld: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    reason: Mapped[str | None] = mapped_column(Text)
    agent_version: Mapped[str] = mapped_column(String(12), nullable=False)
    trace_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (CheckConstraint(f"kind IN ({_sql_list(REPORT_KINDS)})", name="agent_reports_kind_known"),
                      CheckConstraint("withheld = false OR writer = 'template'", name="agent_reports_withheld_by_template"))


UPLOAD_VERDICTS = ("agrees", "differs", "incomplete", "refused")


class UploadTokenRow(Base):
    """What the connector sends with (ADR-0094 part 6, migration 0010): the SHA-256 of a token its owner created, never the token, the
    token's last characters to tell one from another, and when it was last used and cancelled. The owner is a project's: the signed-in
    email behind Cloudflare Access, or the actor locally. A cancelled token keeps its row, so the uploads it sent still name it."""

    __tablename__ = "upload_tokens"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    name: Mapped[str] = mapped_column(Text, nullable=False, server_default="")
    token_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    hint: Mapped[str] = mapped_column(String(8), nullable=False)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))


class PairingCodeRow(Base):
    """A one-time code that connects a user's machine to their account (ADR-0094 amendment 1, migration 0011). The signed-in page
    asks for one and hands it to the machine in a link; the machine swaps it, once and within minutes, for an upload token of its
    own. Only the code's SHA-256 is kept. `used_at` is when it was swapped and `token_id` the token it became."""

    __tablename__ = "pairing_codes"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    code_sha256: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    token_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("upload_tokens.id"))


class UploadRow(Base):
    """A bundle sent from a user's own Abaqus (ADR-0094 part 6, migration 0010): private, its owner's alone. The bundle itself is in the
    object store under `object_key`; the row keeps its SHA-256 and size, what the check found (`facts`, `in_scope`), the token it came
    with when the connector sent it, and, once it was put beside a run of ours, that job, the verdict and the comparison as
    `fea/tools/abaqus_upload.py compare` wrote it. `not_compared` says why no comparison was made. `may_train` is false unless its owner
    ticked the box. The row is deleted with the bundle when the owner asks."""

    __tablename__ = "abaqus_uploads"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True)
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    token_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("upload_tokens.id"))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    bundle_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    bundle_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    object_key: Mapped[str] = mapped_column(Text, nullable=False)
    units: Mapped[str] = mapped_column(String(20), nullable=False)
    job: Mapped[str | None] = mapped_column(Text)
    coupon: Mapped[str | None] = mapped_column(Text)
    in_scope: Mapped[bool] = mapped_column(Boolean, nullable=False)
    facts: Mapped[dict] = mapped_column(JSONB, nullable=False)
    may_train: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    job_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("jobs.id"))
    verdict: Mapped[str | None] = mapped_column(String(12))
    comparison: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    compared_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    not_compared: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(f"verdict IS NULL OR verdict IN ({_sql_list(UPLOAD_VERDICTS)})", name="abaqus_uploads_verdict_known"),
        CheckConstraint("(verdict IS NULL) = (comparison IS NULL)", name="abaqus_uploads_verdict_has_comparison"),
    )


class ModelCallRow(Base):
    """One call to the language model and what it cost (ADR-0120, migration 0013): when, who asked, for what, which model answered,
    the tokens it was billed for by kind, and the cost at the list's prices on the day. Read it through the views
    `model_costs_by_person`, `model_costs_by_feature` and `model_costs_by_day`, or `python -m anisotropy_api.cost_report`.
    Rows are only added; the run a row names may be cleared (ADR-0026 amendment 2), and the row stays with that link empty."""

    __tablename__ = "model_calls"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    called_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False, comment="When the model answered")
    user_email: Mapped[str | None] = mapped_column(String(320), comment="Who asked: the signed-in email; empty when nobody was signed in")
    actor: Mapped[str] = mapped_column(String(40), nullable=False, comment="Which client sent the request: studio, browser, assistant ...")
    feature: Mapped[str] = mapped_column(String(40), nullable=False, comment="What the call was for, such as explain_result")
    model: Mapped[str] = mapped_column(String(80), nullable=False, comment="The model that answered")
    effort: Mapped[str | None] = mapped_column(String(10), comment="The effort the call asked for")
    input_tokens: Mapped[int] = mapped_column(Integer, nullable=False, comment="Tokens read, billed at the input price")
    output_tokens: Mapped[int] = mapped_column(Integer, nullable=False,
                                               comment="Tokens written, billed at the output price; the hidden thinking is part of them")
    thinking_tokens: Mapped[int | None] = mapped_column(Integer, comment="The part of output_tokens that was hidden thinking, as the API reports it")
    cache_read_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"), comment="Tokens read from the prompt cache")
    cache_write_tokens: Mapped[int] = mapped_column(Integer, nullable=False, server_default=text("0"), comment="Tokens written to the prompt cache")
    answer_characters: Mapped[int] = mapped_column(Integer, nullable=False, comment="Length of the answer we received, in characters")
    stop_reason: Mapped[str | None] = mapped_column(String(20), comment="How the call ended: end_turn, max_tokens, refusal")
    seconds: Mapped[float] = mapped_column(Float, nullable=False, comment="How long the call took")
    cost_usd: Mapped[Decimal | None] = mapped_column(Numeric(12, 6), comment="US dollars at the list prices of prices_as_of; empty when not priced")
    prices_as_of: Mapped[str | None] = mapped_column(String(10), comment="The date of the price list the cost was taken from")
    run_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("runs.id", ondelete="SET NULL"),
                                                     comment="The run record of the request the call answered")
    attempts: Mapped[list | None] = mapped_column(JSONB(none_as_null=True), comment="Each attempt's tokens when there was more than one")
    trace_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True),
                                                       comment="The request worked as stages the call was made for (agent_requests.id); empty outside one")
    parent_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), comment="What in that request made the call: its run, else a stage or the request")
    source: Mapped[str] = mapped_column(String(10), nullable=False, server_default=text("'live'"),
                                        comment="Who the call was made for: live (a person on the site) or check (an answer-check run)")

    __table_args__ = (
        CheckConstraint(f"feature IN ({_sql_list(FEATURES)})", name="model_calls_feature_known"),
        CheckConstraint(f"source IN ({_sql_list(SOURCES)})", name="model_calls_source_known"),
        CheckConstraint("input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND cache_write_tokens >= 0 "
                        "AND answer_characters >= 0", name="model_calls_counts_not_negative"),
        CheckConstraint("thinking_tokens IS NULL OR thinking_tokens BETWEEN 0 AND output_tokens", name="model_calls_thinking_within_output"),
        {"comment": "One row per call to the language model: who asked, for what, the tokens billed and the cost (ADR-0120)"},
    )


# The design library (ADR-0214, migration 0031): where a design comes from, where a named size's value came from, and its units.
DESIGN_SOURCES = ("ours", "nist-edm", "calculix-examples", "customer-job")
CUSTOMER_SOURCE = "customer-job"
SIZE_CAME_FROM = ("file", "said", "agent", "rule")
SIZE_UNITS = ("mm", "count", "degrees", "percent")  # percent: a share of the chord, an airfoil's (migration 0037)


class DesignRow(Base):
    """A design of the library (ADR-0214, migration 0031): a kind of part described so the agents can start from it. Ours and the public
    sources' are the repository's files (`library/designs/`), written here at startup (`write_our_designs`), with no owner; a customer's
    is kept here alone under its owner (the signed-in email, or locally the actor, as a project's) and the project it came from, and goes
    with that project. Nothing reads a customer's design for anyone but its owner; `consent_shared` records a yes, never assumed."""

    __tablename__ = "designs"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    called: Mapped[list] = mapped_column(JSONB, nullable=False)  # the names an engineer calls such a part, lower case
    words: Mapped[str] = mapped_column(Text, nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False)
    licence: Mapped[str] = mapped_column(Text, nullable=False)
    actor: Mapped[str | None] = mapped_column(String(40))
    user_email: Mapped[str | None] = mapped_column(String(320))
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"))
    consent_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default=text("false"))
    consent_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    recipe: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    model: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    reads_as: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    step: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint(f"source IN ({_sql_list(DESIGN_SOURCES)})", name="designs_source_known"),
        CheckConstraint("(source = 'customer-job') = (actor IS NOT NULL)", name="designs_customer_has_owner"),
        CheckConstraint("(source = 'customer-job') = (project_id IS NOT NULL)", name="designs_customer_has_project"),
        CheckConstraint("actor IS NOT NULL OR user_email IS NULL", name="designs_email_has_actor"),
        CheckConstraint("consent_shared = (consent_at IS NOT NULL)", name="designs_consent_recorded"),
        CheckConstraint("NOT consent_shared OR source = 'customer-job'", name="designs_consent_customers_only"),
    )


class DesignSizeRow(Base):
    """One named size of a design (ADR-0214): what it sizes in words, its value in its unit, and where the value came from (the file
    read, what the engineer said, an agent's proposal, or our own rule). Kept in the design's order (`position`)."""

    __tablename__ = "design_sizes"

    design_id: Mapped[str] = mapped_column(String(80), ForeignKey("designs.id", ondelete="CASCADE"), primary_key=True)
    name: Mapped[str] = mapped_column(String(60), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    role: Mapped[str] = mapped_column(Text, nullable=False)
    value: Mapped[float] = mapped_column(Float, nullable=False)
    unit: Mapped[str] = mapped_column(String(10), nullable=False)
    came_from: Mapped[str] = mapped_column(String(10), nullable=False)

    __table_args__ = (
        CheckConstraint(f"unit IN ({_sql_list(SIZE_UNITS)})", name="design_sizes_unit_known"),
        CheckConstraint(f"came_from IN ({_sql_list(SIZE_CAME_FROM)})", name="design_sizes_came_from_known"),
        CheckConstraint("value NOT IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8)", name="design_sizes_value_finite"),
    )


class DesignResultRow(Base):
    """What a solve of a design answered (ADR-0214): the job, the analysis, its summary as printed, the solver and whether it settled."""

    __tablename__ = "design_results"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    design_id: Mapped[str] = mapped_column(String(80), ForeignKey("designs.id", ondelete="CASCADE"), nullable=False)
    job_id: Mapped[str | None] = mapped_column(String(64))
    analysis: Mapped[str] = mapped_column(Text, nullable=False)
    summary: Mapped[dict] = mapped_column(JSONB, nullable=False)
    solver: Mapped[str] = mapped_column(Text, nullable=False)
    settled: Mapped[bool | None] = mapped_column(Boolean)
    made_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


PLACE_UNITS = {"wall": "mm2", "edge": "mm", "hole": "mm", "corner": "degrees"}  # what a place's one size is in, by its kind (ADR-0252)
RUN_STATES = ("solved", "refused", "stopped")


class PlaceRow(Base):
    """A wall, an edge, a hole or a corner of a part (ADR-0252, migration 0047): which one, its one size in its unit and its centre, as
    our part reader states them. Of a library design or of a project's part, one of the two, and gone with it. The number alone names
    nothing for certain: a wall's or an edge's can change when a size does, so its size and centre stand beside it."""

    __tablename__ = "places"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    design_id: Mapped[str | None] = mapped_column(String(80), ForeignKey("designs.id", ondelete="CASCADE"))
    project_id: Mapped[uuid.UUID | None] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    wall: Mapped[str] = mapped_column(String(10), nullable=False)
    place: Mapped[str | None] = mapped_column(String(20))  # the edge's, hole's or corner's id in its wall; none for the wall itself
    size: Mapped[float] = mapped_column(Float, nullable=False)
    size_unit: Mapped[str] = mapped_column(String(10), nullable=False)
    centre_x_mm: Mapped[float] = mapped_column(Float, nullable=False)
    centre_y_mm: Mapped[float] = mapped_column(Float, nullable=False)
    centre_z_mm: Mapped[float] = mapped_column(Float, nullable=False)
    read_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class PlaceRequestRow(Base):
    """A request that names places (ADR-0252, migration 0047): the words, the places clicked with them in their order, the plan it became
    and whether that was approved. Our own team's, or a customer's with the time of their recorded yes; gone with its project."""

    __tablename__ = "place_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False)
    written: Mapped[str] = mapped_column(Text, nullable=False)
    picks: Mapped[list] = mapped_column(JSONB, nullable=False)
    plan: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    approved: Mapped[bool | None] = mapped_column(Boolean)
    whose: Mapped[str] = mapped_column(String(10), nullable=False)
    yes_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    asked_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class SolverRunRow(Base):
    """One solve of a library part made in number (ADR-0252, migration 0047; `anisotropy_fea.made_runs`), never a customer's job and never
    shown as one: the part and its sizes, its plies, how it was held and loaded, and what the solver answered on two meshes. A value that
    is not known is empty with the reason beside it. Its id is the digest of what was asked and the code that answered."""

    __tablename__ = "solver_runs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    made_by: Mapped[str] = mapped_column(String(20), nullable=False)
    seed: Mapped[int] = mapped_column(BigInteger, nullable=False)
    number: Mapped[int] = mapped_column(Integer, nullable=False)
    design_id: Mapped[str] = mapped_column(String(80), nullable=False)
    part_kind: Mapped[str | None] = mapped_column(String(40))
    walls: Mapped[int | None] = mapped_column(Integer)
    holes: Mapped[int | None] = mapped_column(Integer)
    longest_mm: Mapped[float | None] = mapped_column(Float)
    area_mm2: Mapped[float | None] = mapped_column(Float)
    sizes: Mapped[dict] = mapped_column(JSONB, nullable=False)
    sizes_changed: Mapped[dict] = mapped_column(JSONB, nullable=False)
    material: Mapped[str] = mapped_column(String(60), nullable=False)
    layup: Mapped[str] = mapped_column(String(40), nullable=False)
    plies: Mapped[int] = mapped_column(Integer, nullable=False)
    laminate_mm: Mapped[float | None] = mapped_column(Float)
    stack: Mapped[list] = mapped_column(JSONB, nullable=False)  # each ply's angle and thickness from side A
    way: Mapped[str | None] = mapped_column(String(40))
    straight_pull: Mapped[bool] = mapped_column(Boolean, nullable=False)  # a hand formula answers it: it checks the solver
    force_x_n: Mapped[float | None] = mapped_column(Float)
    force_y_n: Mapped[float | None] = mapped_column(Float)
    force_z_n: Mapped[float | None] = mapped_column(Float)
    pressure_kpa: Mapped[float | None] = mapped_column(Float)
    held_at: Mapped[list] = mapped_column(JSONB, nullable=False)
    loaded_at: Mapped[list] = mapped_column(JSONB, nullable=False)
    setup: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))  # the setup solved, each region's plies left out: `stack` holds them
    state: Mapped[str] = mapped_column(String(10), nullable=False)
    why_not: Mapped[str | None] = mapped_column(Text)
    settled: Mapped[bool | None] = mapped_column(Boolean)
    movement_mm: Mapped[float | None] = mapped_column(Float)
    movement_change: Mapped[float | None] = mapped_column(Float)
    along_load_mm: Mapped[float | None] = mapped_column(Float)
    small_movement: Mapped[bool | None] = mapped_column(Boolean)
    shear_share: Mapped[float | None] = mapped_column(Float)  # the energy in shear through the thickness over that in bending
    strength_ratio: Mapped[float | None] = mapped_column(Float)  # the whole part's, a straight pull's alone
    strength_why: Mapped[str | None] = mapped_column(Text)
    strength_away_ratio: Mapped[float | None] = mapped_column(Float)  # away from held edges, joints and corners: never the part's strength
    strength_away_change: Mapped[float | None] = mapped_column(Float)
    strength_away_why: Mapped[str | None] = mapped_column(Text)
    small_at_strength: Mapped[bool | None] = mapped_column(Boolean)  # whether a linear answer still holds at the load that ratio speaks of
    failure_mode: Mapped[str | None] = mapped_column(String(60))
    buckling_not_checked: Mapped[bool | None] = mapped_column(Boolean)  # a wall is pushed: the part may buckle before that load
    hand_along_load_mm: Mapped[float | None] = mapped_column(Float)
    hand_strength_ratio: Mapped[float | None] = mapped_column(Float)
    coarse_element_mm: Mapped[float | None] = mapped_column(Float)
    fine_element_mm: Mapped[float | None] = mapped_column(Float)
    third_element_mm: Mapped[float | None] = mapped_column(Float)
    coarse_elements: Mapped[int | None] = mapped_column(Integer)
    fine_elements: Mapped[int | None] = mapped_column(Integer)
    third_elements: Mapped[int | None] = mapped_column(Integer)
    checks: Mapped[list] = mapped_column(JSONB, nullable=False)
    solver: Mapped[str] = mapped_column(String(40), nullable=False)
    solver_version: Mapped[str] = mapped_column(String(40), nullable=False)
    code_commit: Mapped[str | None] = mapped_column(String(41))
    seconds: Mapped[float | None] = mapped_column(Float)
    saved_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)


# The airfoil store (ADR-0218 amendment 1, migration 0032): named airfoils the agents read that are not ours to republish.
AIRFOIL_FAMILIES = ("naca4", "naca5", "naca6", "other")
AIRFOIL_RIGHTS = ("Public domain", "Open publisher data")


CASE_STATUSES = ("closed", "withdrawn")  # a model project with no case record is open (ADR-0222, migration 0033)


class CaseRow(Base):
    """The case record of a model project (ADR-0222, migration 0033): the gate on what is remembered. A model project is a job; it is
    open until an engineer named to do so closes it as verified, and only a closed job is found as memory (its design on its owner's
    shelf, ADR-0214 amendment 2). The row says who closed it and when, the solve it was closed on (`job_id`), the digest of the model as
    it stood (`model_sha256`), the versions that solved it (`solver`: the engine's and the API's versions, the commit, the run and when
    it ended) and the versions of the agents that worked on the project (`agents`: the orchestrator's file, each planner's and each
    agent's files by digest, the models asked). A closed job may be withdrawn, by whom, when and why: the row stays, and the job is no
    longer found. `history` lists each closing and withdrawal in order. It goes with its project and is the project owner's alone.

    What it keeps of the job (amendment 2, migration 0034): `model`, the model as it stood when it was closed, and `record`, the case
    record read from it, from the closed solve's answer and from what the project's requests left (`case_records.case_record`). Both
    are written at each closing and are null for a row closed before the migration."""

    __tablename__ = "case_records"

    project_id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True)
    actor: Mapped[str] = mapped_column(String(40), nullable=False)
    user_email: Mapped[str | None] = mapped_column(String(320))
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    closed_by: Mapped[str] = mapped_column(String(320), nullable=False)
    closed_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    withdrawn_by: Mapped[str | None] = mapped_column(String(320))
    withdrawn_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    withdrawn_why: Mapped[str | None] = mapped_column(Text)
    job_id: Mapped[str] = mapped_column(String(64), nullable=False)
    model_sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    solver: Mapped[dict] = mapped_column(JSONB, nullable=False)
    agents: Mapped[dict] = mapped_column(JSONB, nullable=False)
    history: Mapped[list] = mapped_column(JSONB, nullable=False, default=list, server_default=text("'[]'::jsonb"))
    model: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    record: Mapped[dict | None] = mapped_column(JSONB(none_as_null=True))
    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint(f"status IN ({_sql_list(CASE_STATUSES)})", name="case_records_status_known"),
        CheckConstraint("(status = 'withdrawn') = (withdrawn_at IS NOT NULL)", name="case_records_withdrawn_dated"),
        CheckConstraint("(withdrawn_at IS NULL) = (withdrawn_by IS NULL) AND (withdrawn_at IS NULL) = (withdrawn_why IS NULL)",
                        name="case_records_withdrawal_whole"),
        CheckConstraint("closed_by <> ''", name="case_records_closed_by_someone"),
    )


class AirfoilRow(Base):
    """An airfoil of the private store (ADR-0218 amendment 1): its whole `anisotropy.airfoil.v1` entry as the private repository's file
    states it, read and proved before it is written (`airfoil_library.load`) and again when it is read. The public shelf is the
    repository's own files; nothing serves this table whole."""

    __tablename__ = "airfoils"

    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    family: Mapped[str] = mapped_column(String(10), nullable=False)
    rights: Mapped[str] = mapped_column(String(30), nullable=False)
    entry: Mapped[dict] = mapped_column(JSONB, nullable=False)
    digest: Mapped[str] = mapped_column(String(64), nullable=False)
    loaded_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        CheckConstraint(f"family IN ({_sql_list(AIRFOIL_FAMILIES)})", name="airfoils_family_known"),
        CheckConstraint(f"rights IN ({_sql_list(AIRFOIL_RIGHTS)})", name="airfoils_rights_known"),
    )


CONNECT_TIMEOUT_S = 5
# TCP keepalives and the user timeout, libpq's own parameters: a connection whose network went away under it (a container's can,
# ADR-0056 amendment 5) fails within about half a minute instead of waiting for an answer that never comes. A system without one of
# them ignores it.
KEEPALIVE = {"keepalives": 1, "keepalives_idle": 15, "keepalives_interval": 5, "keepalives_count": 3, "tcp_user_timeout": 30_000}
# The connections of one process: this many kept open, and more up to the second number while they are needed (ADR-0056 amendment 19). A
# request that waits for the AI holds none. SQLAlchemy's own 5 and 15 were set for the framework's 40 requests at once.
POOL_KEPT, POOL_MOST = 10, 40


def connect(database_url: str) -> Engine:
    """A connection pool for the API process.

    `pool_pre_ping` drops connections the server closed; the connect timeout makes an unreachable
    server a startup error within seconds instead of a long wait; KEEPALIVE bounds a wait on a dead connection.
    """
    return create_engine(database_url, pool_pre_ping=True, pool_size=POOL_KEPT, max_overflow=POOL_MOST - POOL_KEPT,
                         connect_args={"connect_timeout": CONNECT_TIMEOUT_S, **KEEPALIVE})


def check_ready(engine: Engine) -> None:
    """Fail at startup rather than at the first solve: the server answers and the runs table exists."""
    shown = make_url(engine.url).render_as_string(hide_password=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            for table in (Run.__tablename__, JobRow.__tablename__, ProjectRow.__tablename__, UploadTokenRow.__tablename__, UploadRow.__tablename__,
                          ModelCallRow.__tablename__, QACheckRow.__tablename__, ConversationRow.__tablename__):
                if not inspect(connection).has_table(table):
                    raise RuntimeError(
                        f"The database at {shown} has no '{table}' table. "
                        "Apply the migrations: cd api && uv run alembic upgrade head"
                    )
    except OperationalError as exc:
        raise RuntimeError(f"Cannot reach the run records database at {shown}: {exc}") from exc


def inputs_digest(inputs: dict) -> str:
    """SHA-256 of the request in canonical JSON, so identical requests share a digest."""
    canonical = json.dumps(inputs, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


COMMIT_VARIABLE = "ANISOTROPY_GIT_COMMIT"  # the commit a container image was built from; there is no .git inside it (ADR-0056)
COMMIT = re.compile(r"^[0-9a-f]{40}$")


def git_commit(environ: Mapping[str, str] | None = None, cwd: Path | None = None) -> str | None:
    """The repository commit the API runs from: the checkout's HEAD when the code sits in one, else the commit named by
    ANISOTROPY_GIT_COMMIT (the solver image sets it at build), else None (a plain install). A variable that is set but is not a
    40-digit commit is refused with its name (ADR-0003)."""
    try:
        done = subprocess.run(["git", "rev-parse", "HEAD"], cwd=cwd or Path(__file__).resolve().parent,
                              capture_output=True, text=True, timeout=5, check=False)
        found = done.stdout.strip() if done.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        found = ""
    if COMMIT.match(found):
        return found
    named = (os.environ if environ is None else environ).get(COMMIT_VARIABLE, "").strip().lower()
    if not named:
        return None
    if not COMMIT.match(named):
        raise RuntimeError(f"{COMMIT_VARIABLE} must be the 40-digit commit the image was built from, not {named!r}")
    return named


def record_run(engine: Engine, *, actor: str, endpoint: str, inputs: dict, engine_version: str, api_version: str,
               git_commit: str | None, response: dict | None = None, error: str | None = None,
               llm_provider: str | None = None, llm_model_version: str | None = None, user_email: str | None = None,
               trace_id: uuid.UUID | None = None, parent_id: uuid.UUID | None = None) -> uuid.UUID:
    """Insert one row and return its id. A database failure raises; the caller decides what that means. `llm_provider` and
    `llm_model_version` name the language model whose draft the response holds (ADR-0052); None when the template wrote it.
    `user_email` is the signed-in email Cloudflare Access verified (ADR-0056); None with Access off."""
    run = Run(actor=actor, endpoint=endpoint, status="solved" if error is None else "rejected", inputs=inputs,
              inputs_sha256=inputs_digest(inputs), engine_version=engine_version, api_version=api_version,
              git_commit=git_commit, response=response, error=error, llm_provider=llm_provider, llm_model_version=llm_model_version,
              user_email=user_email, trace_id=trace_id, parent_id=parent_id)
    with Session(engine) as session:
        session.add(run)
        session.commit()
        return run.id


def kept_response(engine: Engine, *, endpoint: str, inputs: dict, llm_model_version: str) -> dict | None:
    """The newest answer a language model of that version wrote for the same request to the same route, or None: what an explanation
    asked again is given back from (ADR-0052 amendment 3). The caller has checked that the requester may see what the route names."""
    statement = (select(Run.response).where(Run.endpoint == endpoint, Run.status == "solved", Run.inputs_sha256 == inputs_digest(inputs),
                                            Run.llm_model_version == llm_model_version)
                 .order_by(Run.created_at.desc()).limit(1))
    with Session(engine) as session:
        return session.scalar(statement)


def model_calls_since(engine: Engine, user_email: str, since: dt.datetime) -> int:
    """How many calls to the model the signed-in person's requests made at or after `since` (ADR-0120), whatever the client, for the
    day's cap (ADR-0139)."""
    statement = (select(func.count()).select_from(ModelCallRow)
                 .where(ModelCallRow.called_at >= since, ModelCallRow.user_email == user_email))
    with Session(engine) as session:
        return session.scalar(statement) or 0


def checks_model_spent(engine: Engine, since: dt.datetime, unpriced: Decimal) -> Decimal:
    """What the site's calls to the model for requests with no signed-in email cost at or after `since`, in US dollars: our own checks',
    behind a service token (ADR-0138 amendment 7). A call with no price on record counts `unpriced`; the calls of an answer check
    (`source` "check"), made in no request to the site, are not the site's."""
    statement = (select(func.coalesce(func.sum(func.coalesce(ModelCallRow.cost_usd, unpriced)), 0))
                 .where(ModelCallRow.called_at >= since, ModelCallRow.user_email.is_(None), ModelCallRow.source == "live"))
    with Session(engine) as session:
        return Decimal(session.scalar(statement) or 0)


def batch_model_spent(engine: Engine, since: dt.datetime, unpriced: Decimal) -> Decimal:
    """What the calls to the model for the made-up people of the sets of problems solved at once cost at or after `since`, in US dollars
    (ADR-0241), as `checks_model_spent` adds up our checks'."""
    statement = (select(func.coalesce(func.sum(func.coalesce(ModelCallRow.cost_usd, unpriced)), 0))
                 .where(ModelCallRow.called_at >= since, ModelCallRow.user_email.endswith(BATCH_DOMAIN), ModelCallRow.source == "live"))
    with Session(engine) as session:
        return Decimal(session.scalar(statement) or 0)


def record_model_calls(engine: Engine, calls: list[ModelCall], *, actor: str, user_email: str | None, run_id: uuid.UUID | None,
                       trace_id: uuid.UUID | None = None, parent_id: uuid.UUID | None = None, source: str = "live") -> int:
    """One row per call (ADR-0120), in one transaction; returns how many. `source` is "check" for the calls of an answer-check run. A database failure raises; the caller decides. A call made
    for a request worked as stages names it (`trace_id`) and what made the call (`parent_id`, ADR-0191)."""
    if not calls:
        return 0
    with Session(engine) as session:
        session.add_all(ModelCallRow(called_at=c.answered_at, user_email=user_email, actor=actor, feature=c.feature, model=c.model, effort=c.effort,
                                     input_tokens=c.input_tokens, output_tokens=c.output_tokens, thinking_tokens=c.thinking_tokens,
                                     cache_read_tokens=c.cache_read_tokens, cache_write_tokens=c.cache_write_tokens,
                                     answer_characters=c.answer_characters, stop_reason=c.stop_reason, seconds=c.seconds, cost_usd=c.cost_usd,
                                     prices_as_of=c.prices_as_of, run_id=run_id, attempts=list(c.attempts) if c.attempts else None,
                                     trace_id=trace_id, parent_id=parent_id, source=source)
                        for c in calls)
        session.commit()
    return len(calls)


EVERYONE = "*"  # in place of an owner's email: no narrowing by owner (the local API, which has no sign-in; ADR-0104)


def _owned(statement, column, user_email: str | None):
    """The statement narrowed to the rows of one owner (ADR-0104): the signed-in email that made them, None for the rows made with no
    one signed in, EVERYONE for no narrowing."""
    if user_email == EVERYONE:
        return statement
    return statement.where(column.is_(None) if user_email is None else column == user_email)


def fetch_run(engine: Engine, run_id: uuid.UUID) -> Run | None:
    with Session(engine) as session:
        return session.get(Run, run_id)


def list_runs(engine: Engine, *, actor: str | None = None, endpoint: str | None = None, status: str | None = None,
              since: dt.datetime | None = None, until: dt.datetime | None = None, limit: int = 50, user_email: str | None = EVERYONE) -> list[Run]:
    """The newest runs first, narrowed by the given filters; `since` is inclusive, `until` exclusive; `user_email` keeps one owner's."""
    statement = _owned(select(Run).order_by(Run.created_at.desc(), Run.id).limit(limit), Run.user_email, user_email)
    if actor is not None:
        statement = statement.where(Run.actor == actor)
    if endpoint is not None:
        statement = statement.where(Run.endpoint == endpoint)
    if status is not None:
        statement = statement.where(Run.status == status)
    if since is not None:
        statement = statement.where(Run.created_at >= since)
    if until is not None:
        statement = statement.where(Run.created_at < until)
    with Session(engine) as session:
        return list(session.scalars(statement))


# ------------------------------------------------------------------------------------------- the jobs table (ADR-0050 amendment 2)

def insert_job(engine: Engine, *, job_id: uuid.UUID, actor: str, user_email: str | None, inputs: dict, started_at: dt.datetime, process: str,
               project_id: uuid.UUID | None = None, state: str = "running", source: str | None = None, options: list[str] | None = None,
               solve_key: str | None = None) -> None:
    """The row of a job that has just started, or, with the queue, just been queued with its `source` and `options` (migration 0008);
    `project_id` names the project it was started for, when one was (ADR-0062 part 6), `solve_key` what it solves when an identical
    solve may stand for its own (ADR-0234)."""
    with Session(engine) as session:
        session.add(JobRow(id=job_id, actor=actor, user_email=user_email, state=state, inputs=inputs, started_at=started_at, process=process,
                           stages_done=[], stages=[], outputs={}, stored={}, log_tail=[], project_id=project_id, source=source, options=list(options or []),
                           solve_key=solve_key))
        session.commit()


def update_job(engine: Engine, job_id: uuid.UUID, **fields) -> None:
    """The row as the job now stands: its state, stage, what it reported, where the store keeps the files, its receipt's id."""
    with Session(engine) as session:
        row = session.get(JobRow, job_id)
        if row is None:
            raise LookupError(f"no row for coupon job {job_id}")
        for name, value in fields.items():
            setattr(row, name, value)
        session.commit()


def fetch_job(engine: Engine, job_id: uuid.UUID) -> JobRow | None:
    with Session(engine) as session:
        return session.get(JobRow, job_id)


def list_jobs(engine: Engine, limit: int = 50, user_email: str | None = EVERYONE) -> list[JobRow]:
    """The newest jobs first; `user_email` keeps one owner's (ADR-0104)."""
    with Session(engine) as session:
        return list(session.scalars(_owned(select(JobRow).order_by(JobRow.started_at.desc(), JobRow.id).limit(limit), JobRow.user_email, user_email)))


# ------------------------------------------------------------------------------------------- the QA record (ADR-0137)

class QARecordError(ValueError):
    """A QA file that does not hold checks the record can keep."""


def qa_rows(qa: Mapping) -> list[dict]:
    """The checks of a run's QA file (`anisotropy_fea.qa.qa_record`) as the table's columns, refused whole when one of them is not a
    check the record can keep: an unknown layer or verdict, an id that is not one, a label or message that is not text, evidence that
    is not an object or too large to be a check's few values."""
    checks = qa.get("checks") if isinstance(qa, Mapping) else None
    if not isinstance(checks, list) or not checks or len(checks) > 200:
        raise QARecordError("a QA file holds a list of 1 to 200 checks")
    rows = []
    for position, c in enumerate(checks):
        if not isinstance(c, Mapping):
            raise QARecordError(f"check {position} is not an object")
        layer, check_id, verdict, version = c.get("layer"), c.get("check"), c.get("verdict"), c.get("version")
        label, message, evidence, basis = c.get("label"), c.get("message"), c.get("evidence", {}), c.get("basis", "")
        if layer not in QA_LAYERS or verdict not in QA_VERDICTS:
            raise QARecordError(f"check {position}: layer {layer!r} or verdict {verdict!r} is not one the record knows")
        if not isinstance(check_id, str) or not QA_CHECK_ID.fullmatch(check_id):
            raise QARecordError(f"check {position}: {check_id!r} is not a check's id")
        if not isinstance(version, int) or isinstance(version, bool) or version < 1:
            raise QARecordError(f"check {position}: its rule's version is a whole number from 1")
        if not all(isinstance(t, str) and len(t) <= 4000 for t in (label, message)) or not isinstance(basis, str) or len(basis) > 40:
            raise QARecordError(f"check {position}: its label, message and basis are text of a check's length")
        try:
            shown = json.dumps(evidence, allow_nan=False) if isinstance(evidence, Mapping) else None  # JSONB refuses NaN and infinities
        except (TypeError, ValueError):
            shown = None
        if shown is None or len(shown) > 4000:
            raise QARecordError(f"check {position}: its evidence is an object of a few finite values")
        rows.append({"position": position, "layer": layer, "check_id": check_id, "version": version, "verdict": verdict, "label": label,
                     "message": message, "evidence": dict(evidence), "basis": basis})
    return rows


def qa_verdict(rows: list[dict]) -> str:
    """A run's verdict from its checks alone, as `anisotropy_fea.qa.run_verdict` gives it: blocked, needs engineer, ready, unchecked."""
    verdicts = {row["verdict"] for row in rows}
    return "unchecked" if not rows else "blocked" if "block" in verdicts else "needs engineer" if "warn" in verdicts else "ready"


def qa_counts(rows: list[dict]) -> dict[str, int]:
    return {verdict: sum(row["verdict"] == verdict for row in rows) for verdict in QA_VERDICTS}


def insert_qa_checks(engine: Engine, job_id: uuid.UUID, rows: list[dict], recorded_at: dt.datetime) -> int:
    """A job's checks, written once (ADR-0137); a second write for the same job is refused, as the record is never rewritten."""
    with Session(engine) as session:
        if session.scalar(select(func.count()).select_from(QACheckRow).where(QACheckRow.job_id == job_id)):
            raise QARecordError(f"the QA record of job {job_id} is written already")
        session.add_all(QACheckRow(id=uuid.uuid4(), job_id=job_id, recorded_at=recorded_at, **row) for row in rows)
        session.commit()
    return len(rows)


def fetch_qa_checks(engine: Engine, job_id: uuid.UUID) -> list[QACheckRow]:
    """A job's checks in the order its run wrote them; none for a job whose record was not written."""
    with Session(engine) as session:
        return list(session.scalars(select(QACheckRow).where(QACheckRow.job_id == job_id).order_by(QACheckRow.position)))


def coupon_owners(engine: Engine) -> set[tuple[str, str | None]]:
    """Each coupon a job has named, with each owner whose job named it (the signed-in email, None for none)."""
    with Session(engine) as session:
        return {(coupon, email) for coupon, email in session.execute(select(JobRow.coupon, JobRow.user_email).where(JobRow.coupon.is_not(None)).distinct())}


def coupons_of(owners: set[tuple[str, str | None]], user_email: str | None) -> set[str]:
    """The names of the coupons that owner's jobs have run and no one else's have (ADR-0104): what the list of coupons shows them
    and what they may reopen. A coupon's folder holds the rows of whoever ran it last, so a name two people have run is offered to
    neither."""
    by_coupon: dict[str, set[str | None]] = {}
    for coupon, email in owners:
        by_coupon.setdefault(coupon, set()).add(email)
    return {coupon for coupon, emails in by_coupon.items() if emails == {user_email}}


# ------------------------------------------------------------------------------------------- the projects table (ADR-0062 part 6)

class ProjectTaken(Exception):
    """The project exists and belongs to someone else: answered as if it did not exist, so no project is confirmed to a stranger."""


class KindChanged(Exception):
    """A project's kind never changes: a coupon project does not become a laminate one."""


def owns_project(row: ProjectRow, actor: str, user_email: str | None) -> bool:
    """Behind Access the owner is the signed-in email; locally, with no email, the actor that made it."""
    if user_email is not None:
        return row.user_email == user_email
    return row.user_email is None and row.actor == actor


def upsert_project(engine: Engine, *, project_id: uuid.UUID, kind: str, name: str, actor: str, user_email: str | None, content: dict,
                   form_version: str | None, units: str | None, now: dt.datetime) -> tuple[ProjectRow, bool]:
    """The project as the page states it now: created when new (True), replaced when it is the requester's own."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(ProjectRow, project_id)
        created = row is None
        if row is None:
            row = ProjectRow(id=project_id, kind=kind, actor=actor, user_email=user_email, created_at=now)
            session.add(row)
        elif not owns_project(row, actor, user_email):
            raise ProjectTaken(str(project_id))
        elif row.kind != kind:
            raise KindChanged(f"project {project_id} is a {row.kind} project; it does not become a {kind} one")
        row.name, row.content, row.form_version, row.units, row.updated_at = name, content, form_version, units, now
        session.commit()
        return row, created


def fetch_project(engine: Engine, project_id: uuid.UUID) -> ProjectRow | None:
    with Session(engine, expire_on_commit=False) as session:
        return session.get(ProjectRow, project_id)


def list_projects(engine: Engine, *, actor: str, user_email: str | None, limit: int = 50) -> list[ProjectRow]:
    """The requester's projects, the last changed first: by signed-in email behind Access, by actor locally."""
    statement = select(ProjectRow).order_by(ProjectRow.updated_at.desc(), ProjectRow.id).limit(limit)
    if user_email is not None:
        statement = statement.where(ProjectRow.user_email == user_email)
    else:
        statement = statement.where(ProjectRow.user_email.is_(None), ProjectRow.actor == actor)
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(statement))


def update_project(engine: Engine, project_id: uuid.UUID, **fields) -> ProjectRow:
    """A few columns of a project moved: its name, or the designation and the run of its last check."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(ProjectRow, project_id)
        if row is None:
            raise LookupError(f"no row for project {project_id}")
        for name, value in fields.items():
            setattr(row, name, value)
        session.commit()
        return row


def delete_project(engine: Engine, project_id: uuid.UUID) -> None:
    """A project gone, with its versions and whatever else is kept under it and deleted with it (the tables' own `ON DELETE CASCADE`)."""
    with Session(engine) as session:
        # the plans made for the project's requests name them by trace and no project (a part's plan is projectless): gone with them
        asked = select(AgentRequestRow.id).where(AgentRequestRow.project_id == project_id)
        session.execute(delete(AgentPlanRow).where(AgentPlanRow.trace_id.in_(asked)))
        session.execute(delete(ConversationRow).where(ConversationRow.id == project_id))  # its talk, kept under its id (ADR-0235)
        session.execute(delete(ProjectRow).where(ProjectRow.id == project_id))
        session.commit()


# --------------------------------------------------------------------------------------------- the conversations (ADR-0235)

class ConversationTaken(Exception):
    """The conversation, or the project of its id, belongs to someone else: answered as if it did not exist."""


class ConversationMoved(Exception):
    """Another open page has saved the conversation since this one read it."""

    def __init__(self, revision: int):
        super().__init__(f"revision {revision} is newer")
        self.revision = revision


def owns_conversation(row: ConversationRow, actor: str, user_email: str | None) -> bool:
    """The rule of `owns_project`: the signed-in email behind Access; locally, with no email, the actor that made it."""
    if user_email is not None:
        return row.user_email == user_email
    return row.user_email is None and row.actor == actor


def save_conversation(engine: Engine, *, conversation_id: uuid.UUID, kind: str, name: str, actor: str, user_email: str | None, content: dict,
                      base: int | None, writer: str, now: dt.datetime) -> tuple[ConversationRow, bool]:
    """The conversation as the page states it now: created when new (True), replaced when it is the requester's own and `base` is the
    revision it is at, or its last save came from this same page (whose answer may have been lost on the way)."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(ConversationRow, conversation_id, with_for_update=True)
        created = row is None
        if row is None:
            project = session.get(ProjectRow, conversation_id)
            if project is not None and not owns_project(project, actor, user_email):
                raise ConversationTaken(str(conversation_id))
            row = ConversationRow(id=conversation_id, kind=kind, actor=actor, user_email=user_email, revision=0, created_at=now)
            session.add(row)
        elif not owns_conversation(row, actor, user_email):
            raise ConversationTaken(str(conversation_id))
        elif row.kind != kind:
            raise KindChanged(f"conversation {conversation_id} is about a {row.kind}; it does not become one about a {kind}")
        elif row.revision != base and row.writer != writer:
            raise ConversationMoved(row.revision)
        row.name, row.content, row.writer, row.updated_at, row.revision = name, content, writer, now, row.revision + 1
        try:
            session.commit()
        except IntegrityError:  # two pages made it in the same moment: the other's save stands
            session.rollback()
            raise ConversationMoved(1) from None
        return row, created


def fetch_conversation(engine: Engine, conversation_id: uuid.UUID) -> ConversationRow | None:
    with Session(engine, expire_on_commit=False) as session:
        return session.get(ConversationRow, conversation_id)


def list_conversations(engine: Engine, *, actor: str, user_email: str | None, kind: str | None = None, limit: int = 50) -> list:
    """The requester's conversations, the last changed first, without what was said: the content is read by its id."""
    statement = select(ConversationRow.id, ConversationRow.kind, ConversationRow.name, ConversationRow.revision, ConversationRow.created_at,
                       ConversationRow.updated_at).order_by(ConversationRow.updated_at.desc(), ConversationRow.id).limit(limit)
    if user_email is not None:
        statement = statement.where(ConversationRow.user_email == user_email)
    else:
        statement = statement.where(ConversationRow.user_email.is_(None), ConversationRow.actor == actor)
    if kind is not None:
        statement = statement.where(ConversationRow.kind == kind)
    with Session(engine) as session:
        return list(session.execute(statement))


def delete_conversation(engine: Engine, conversation_id: uuid.UUID) -> None:
    with Session(engine) as session:
        session.execute(delete(ConversationRow).where(ConversationRow.id == conversation_id))
        session.commit()


def project_jobs(engine: Engine, project_id: uuid.UUID, limit: int = 50) -> list[JobRow]:
    """The jobs started for a project, newest first."""
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(select(JobRow).where(JobRow.project_id == project_id).order_by(JobRow.started_at.desc(), JobRow.id).limit(limit)))


def add_version(engine: Engine, project_id: uuid.UUID, *, made_by: str, why: str | None, changes: list[str], content: dict, digest: str,
                now: dt.datetime) -> tuple[ModelVersionRow, bool]:
    """A new version of a project's model, numbered after its last (True); the last one again (False) when the setup is the same. The
    project's row is locked while the number is chosen, so two changes at once never take one number."""
    with Session(engine, expire_on_commit=False) as session:
        session.execute(select(ProjectRow.id).where(ProjectRow.id == project_id).with_for_update())
        last = session.scalars(select(ModelVersionRow).where(ModelVersionRow.project_id == project_id).order_by(ModelVersionRow.n.desc()).limit(1)).first()
        if last is not None and last.digest == digest:
            return last, False
        row = ModelVersionRow(project_id=project_id, n=(last.n if last else 0) + 1, made_by=made_by, why=why, changes=list(changes),
                              content=content, digest=digest, created_at=now)
        session.add(row)
        session.commit()
        return row, True


def list_versions(engine: Engine, project_id: uuid.UUID, limit: int = 50) -> list[ModelVersionRow]:
    """A project's last versions, the oldest of them first."""
    with Session(engine, expire_on_commit=False) as session:
        rows = list(session.scalars(select(ModelVersionRow).where(ModelVersionRow.project_id == project_id)
                                    .order_by(ModelVersionRow.n.desc()).limit(limit)))
    return rows[::-1]


def mark_version_run(engine: Engine, project_id: uuid.UUID, n: int, *, job_id: str, result: dict | None) -> ModelVersionRow | None:
    """The run made from a version, and its answer once read; None when the project has no such version."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(ModelVersionRow, (project_id, n))
        if row is None:
            return None
        row.job_id, row.result = job_id, result
        session.commit()
        return row


def _apply_setup_in(session: Session, project_id: uuid.UUID, *, base: str, digest_of, content: dict, made_by: str, why: str | None,
                    changes: list[str], version_digest: str, now: dt.datetime) -> tuple[ProjectRow, ModelVersionRow] | None:
    """`apply_setup` inside a transaction the caller holds, so a plan's approval is one with it (ADR-0144)."""
    row = session.scalars(select(ProjectRow).where(ProjectRow.id == project_id).with_for_update()).first()
    if row is None or digest_of(dict(row.content)) != base:
        return None
    row.content, row.updated_at = content, now
    last = session.scalars(select(ModelVersionRow).where(ModelVersionRow.project_id == project_id).order_by(ModelVersionRow.n.desc()).limit(1)).first()
    version = ModelVersionRow(project_id=project_id, n=(last.n if last else 0) + 1, made_by=made_by, why=why, changes=list(changes),
                              content=content, digest=version_digest, created_at=now)
    session.add(version)
    return row, version


def apply_setup(engine: Engine, project_id: uuid.UUID, *, base: str, digest_of, content: dict, made_by: str, why: str | None,
                changes: list[str], version_digest: str, now: dt.datetime) -> tuple[ProjectRow, ModelVersionRow] | None:
    """A project's content replaced by a changed setup and kept as a new version, in one transaction, only while the content is still
    the one the change was worked out on (`digest_of(content) == base`); None when it has changed since."""
    with Session(engine, expire_on_commit=False) as session:
        kept = _apply_setup_in(session, project_id, base=base, digest_of=digest_of, content=content, made_by=made_by, why=why,
                               changes=changes, version_digest=version_digest, now=now)
        if kept is None:
            return None
        session.commit()
        return kept


# -------------------------------------------------------------------------------- the workspace's plans (ADR-0144)

def add_plan(engine: Engine, **fields) -> AgentPlanRow:
    """A plan as the planner made it, or a request that came to none (`question`, `refused`, `unavailable`, `capped`)."""
    with Session(engine, expire_on_commit=False) as session:
        row = AgentPlanRow(**fields)
        session.add(row)
        session.commit()
        return row


def fetch_plan(engine: Engine, project_id: uuid.UUID, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A plan of a project, by its id; None when there is none or it is another project's. Whose a plan is, is its project's
    (`owns_project`), which the caller checks first."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(AgentPlanRow, plan_id)
        return row if row is not None and row.project_id == project_id else None


def owns_plan(row: AgentPlanRow, actor: str, user_email: str | None) -> bool:
    """Whose a repair's plan is, with no project to ask: the signed-in email behind Access; locally, with no email, the actor that asked."""
    if user_email is not None:
        return row.user_email == user_email
    return row.user_email is None and row.actor == actor


def _projectless_plan(engine: Engine, plan_id: uuid.UUID, kind: str) -> AgentPlanRow | None:
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(AgentPlanRow, plan_id)
        return row if row is not None and row.kind == kind and row.project_id is None else None


def fetch_repair_plan(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A repair's plan by its id; None when there is none or the plan is a project's. Whose it is (`owns_plan`) is the caller's to check."""
    return _projectless_plan(engine, plan_id, "repair")


def fetch_part_plan(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A part's plan by its id (ADR-0171); None when there is none or the plan is of another kind. Whose it is (`owns_plan`) is the
    caller's to check."""
    return _projectless_plan(engine, plan_id, "part")


def fetch_reading(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A read statement by its id (ADR-0233), kept as a draft whose one step is the reading; None when there is none or the row is
    another draft's. Whose it is (`owns_plan`) is the caller's to check."""
    row = _projectless_plan(engine, plan_id, "draft")
    return row if row is not None and [step.get("tool") for step in row.steps] == ["read_statement"] else None


def fetch_repair_reading(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A read repair message by its id (ADR-0254), kept as a draft whose one step is the reading; None as `fetch_reading` says."""
    row = _projectless_plan(engine, plan_id, "draft")
    return row if row is not None and [step.get("tool") for step in row.steps] == ["read_repair"] else None


def fetch_joint_plan(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A bonded joint's plan by its id (ADR-0184 amendment 2); None when there is none or the plan is of another kind. Whose it is
    (`owns_plan`) is the caller's to check."""
    return _projectless_plan(engine, plan_id, "joint")


def fetch_bolted_plan(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A bolted joint's plan by its id (ADR-0236), as a bonded joint's."""
    return _projectless_plan(engine, plan_id, "bolted")


def fetch_scarf_plan(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    """A flush scarf's plan by its id (ADR-0243 amendment 2), as a bonded joint's."""
    return _projectless_plan(engine, plan_id, "scarf")


def update_plan(engine: Engine, plan_id: uuid.UUID, **fields) -> AgentPlanRow:
    """A few columns of a plan moved: its state and steps as its approval runs them, its job."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(AgentPlanRow, plan_id)
        if row is None:
            raise LookupError(f"no row for plan {plan_id}")
        for name, value in fields.items():
            setattr(row, name, value)
        session.commit()
        return row


def edit_plan(engine: Engine, plan_id: uuid.UUID, edit, now: dt.datetime, job_id: str | None = None) -> AgentPlanRow | None:
    """A plan's steps and state changed by `edit(steps, job_id) -> state` with its row locked, so two reports at once never lose one;
    `job_id` is the job the row names as it then stands, or None. Whatever `edit` raises leaves the row as it was, and so do a
    state of None and an edit that leaves the steps and the state as they were: nothing is written then, the row's time of change
    neither. A `job_id` given is written on a row that names no job yet, with the edit (a part's solve, which the page starts, names
    its job as it is reported, ADR-0171); `edit` is the one to refuse a job other than the row's. None when there is no such plan."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.scalars(select(AgentPlanRow).where(AgentPlanRow.id == plan_id).with_for_update()).first()
        if row is None:
            return None
        steps = json.loads(json.dumps(row.steps))
        state = edit(steps, row.job_id)
        named = job_id is not None and row.job_id is None
        if state is not None and (steps != row.steps or state != row.state or named):  # an edit that changes nothing writes nothing
            row.steps, row.state, row.updated_at = steps, state, now
            if named:
                row.job_id = job_id
        session.commit()
        return row


def settle_plan_runs(engine: Engine, settle, now: dt.datetime, *, kinds: tuple[str, ...], ended: tuple[str, ...],
                     job_id: uuid.UUID | str | None = None, state: str | None = None, since: dt.datetime | None = None,
                     lost_before: dt.datetime | None = None) -> int:
    """The run of every plan of `kinds` whose job has ended, settled from the job's own outcome with the plan's row locked (ADR-0144
    amendment 2): `settle(steps, job_state) -> state` is given each plan whose run is still `running` and whose job is in one of the
    `ended` states, and the steps it changed are written back with the state it answers (None changes nothing). With `job_id`, the
    plans of that job alone, and with `state` the job's state as its own process knows it (a job kept in no table). Without one,
    every such plan approved at or after `since` whose job ended at or after it: a sweep is for an end that was missed, not for the
    plans kept before the server settled runs, which it does not read; and among them every plan whose job has no record at all,
    once it was approved before `lost_before`, given to `settle` with a state of None (an approval writes the job's id a moment
    before it starts the job). How many were settled. A row another request holds is left for the next look when every plan is
    swept, and waited for when one job is named. What `settle` raises for one plan is said on the console with the plan's id, that
    row is left as it was, and the others are settled all the same."""
    statement = select(AgentPlanRow).where(AgentPlanRow.kind.in_(kinds), AgentPlanRow.state.in_(("running", "done", "stopped")),
                                           AgentPlanRow.job_id.is_not(None), AgentPlanRow.steps.contains([{"tool": "run", "state": "running"}]))
    if job_id is not None:
        statement = statement.where(AgentPlanRow.job_id == str(job_id))
    elif since is not None:  # a job ends within hours of its plan's approval, so an older plan is none of a sweep's: it is not read
        statement = statement.where(AgentPlanRow.approved_at >= since)
    settled = 0
    with Session(engine) as session:
        for row in session.scalars(statement.with_for_update(skip_locked=job_id is None)):
            job_state = state
            if job_state is None:
                try:
                    job = session.get(JobRow, uuid.UUID(row.job_id))
                except ValueError:
                    continue
                job_state = None if job is None else job.state
                if job is not None and since is not None and (job.finished_at is None or job.finished_at < since):
                    continue
                if job is None and (lost_before is None or row.approved_at is None or row.approved_at >= lost_before):
                    continue  # no record of its job, and its approval may still be about to start it
            if job_state is not None and job_state not in ended:
                continue
            try:
                steps = json.loads(json.dumps(row.steps))
                after = settle(steps, job_state)
            except Exception as exc:  # noqa: BLE001  one plan that cannot be settled (steps kept in another shape) is said and left
                print(f"plan {row.id}: its run was not settled: {exc.__class__.__name__}: {str(exc).splitlines()[0] if str(exc) else ''}", flush=True)
                continue
            if after is not None:
                row.steps, row.state, row.updated_at = steps, after, now
                settled += 1
        session.commit()
    return settled


def plans_since(engine: Engine, user_email: str, since: dt.datetime) -> int:
    """How many planned requests the signed-in person made at or after `since`, whatever the project or the client (ADR-0144): each one
    that asked the model, kept as a plan or not, and none that asked none (`PLANS_UNCOUNTED`, and a question the server asked back in its
    own words before any model was asked, written by the `template`: a part's root, ADR-0171), as `planner.counted` counts one."""
    asked_by_the_server = (AgentPlanRow.state == "question") & (AgentPlanRow.writer == "template")
    statement = (select(func.count()).select_from(AgentPlanRow)
                 .where(AgentPlanRow.user_email == user_email, AgentPlanRow.created_at >= since, AgentPlanRow.state.not_in(PLANS_UNCOUNTED),
                        ~asked_by_the_server))
    with Session(engine) as session:
        return session.scalar(statement) or 0


# -------------------------------------------------------------------------------- requests worked as stages (ADR-0191)

def add_request(engine: Engine, **fields) -> AgentRequestRow:
    with Session(engine, expire_on_commit=False) as session:
        row = AgentRequestRow(**fields)
        session.add(row)
        session.commit()
        return row


def fetch_request(engine: Engine, project_id: uuid.UUID, request_id: uuid.UUID) -> AgentRequestRow | None:
    """A request of a project, by its id; None when there is none or it is another project's. Whose it is, is its project's."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(AgentRequestRow, request_id)
        # a part's request on a kept model is read by the part's own routes, with the map and setup it is worked on (ADR-0206 amendment 7)
        return row if row is not None and row.project_id == project_id and row.kind != "part" else None


def fetch_projectless_request(engine: Engine, request_id: uuid.UUID, kind: str) -> AgentRequestRow | None:
    """A request of that kind that goes with no project (a repair's), by its id; None when there is none. Whose it is, `owns_plan` says."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(AgentRequestRow, request_id)
        # a part's request may name the kept model it was asked on (ADR-0206 amendment 7); it is still the asker's
        return row if row is not None and row.kind == kind and (row.project_id is None or kind == "part") else None


def stage_question(engine: Engine, kind: str, user_email: str | None, actor: str, since: dt.datetime, listed: bool = True) -> AgentRequestRow | None:
    """That asker's latest request of that kind, when it ended with a stage's question back (ADR-0191 amendment 14): the request listed
    stages and one's plan asked, so its state is `question` and it holds stages. Its sentence is the one an answer continues, and its
    stages the ones the answer picks up (amendment 17). None when the latest request ended another way, or was made before `since`. An
    asker is an email, else the actor with no email, as a request is recorded. With `listed` False, one that asked back before any stage
    was listed."""
    whose = AgentRequestRow.user_email == user_email if user_email else and_(AgentRequestRow.user_email.is_(None), AgentRequestRow.actor == actor)
    statement = (select(AgentRequestRow).where(AgentRequestRow.kind == kind, whose, AgentRequestRow.created_at >= since)
                 .order_by(AgentRequestRow.created_at.desc()).limit(1))
    with Session(engine, expire_on_commit=False) as session:
        latest = session.scalars(statement).first()
    return latest if latest is not None and latest.state == "question" and bool(latest.stages) == listed else None


def questions_answered(engine: Engine, kind: str, user_email: str | None, actor: str, since: dt.datetime, sentence: str) -> list[tuple[str, str]]:
    """The questions that asker's plans of that kind asked back of this sentence since `since`, the first first, each with the text sent after it: a plan's
    question belongs to the sentence it was asked of, and the answer comes as that sentence with words after it (ADR-0184 amendment 48). A question asked
    twice of the same words is kept as it was asked last."""
    whose = AgentPlanRow.user_email == user_email if user_email else and_(AgentPlanRow.user_email.is_(None), AgentPlanRow.actor == actor)
    statement = (select(AgentPlanRow.ask, AgentPlanRow.question).where(AgentPlanRow.kind == kind, whose, AgentPlanRow.created_at >= since, AgentPlanRow.state == "question")
                 .order_by(AgentPlanRow.created_at.desc()).limit(40))
    with Session(engine) as session:
        rows = session.execute(statement).all()
    said, ends = sentence.strip(), {}
    for ask, question in rows:
        base = ask.strip().rstrip(".").rstrip()
        if question and base and said.startswith(base) and said[len(base):len(base) + 1] in (".", " ", "\n", "\t") and said[len(base):].strip(". \n\t"):
            ends.setdefault(len(base), question)
    at = sorted(ends)
    return [(ends[start], said[start:stop].strip(". \n\t")) for start, stop in zip(at, [*at[1:], len(said)])]


def edit_request(engine: Engine, request_id: uuid.UUID, edit, now: dt.datetime) -> AgentRequestRow | None:
    """A request's stages edited in one transaction, its row locked: `edit(stages)` changes a copy in place and returns the fields
    that change beside them (the state, a reason), or None to leave the row as it is. None when the request is gone."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.scalars(select(AgentRequestRow).where(AgentRequestRow.id == request_id).with_for_update()).first()
        if row is None:
            return None
        stages = [dict(stage) for stage in row.stages]
        fields = edit(stages)
        if fields is not None:
            row.stages, row.updated_at = stages, now
            for key, value in fields.items():
                setattr(row, key, value)
            session.commit()
        return row


def trace_calls(engine: Engine, trace_id: uuid.UUID) -> tuple[int, Decimal]:
    """The calls to the model made for a request worked as stages: how many, and what they cost at the price list (a call not priced
    counts as a call and adds no cost)."""
    statement = select(func.count(), func.coalesce(func.sum(ModelCallRow.cost_usd), 0)).where(ModelCallRow.trace_id == trace_id)
    with Session(engine) as session:
        count, cost = session.execute(statement).one()
        return int(count), Decimal(cost)


# -------------------------------------------------------------------------------- reports of a project (ADR-0192)

def add_report(engine: Engine, **fields) -> AgentReportRow:
    with Session(engine, expire_on_commit=False) as session:
        row = AgentReportRow(**fields)
        session.add(row)
        session.commit()
        return row


def fetch_report(engine: Engine, project_id: uuid.UUID, report_id: uuid.UUID) -> AgentReportRow | None:
    """A report of a project, by its id; None when there is none or it is another project's. Whose it is, is its project's."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(AgentReportRow, report_id)
        return row if row is not None and row.project_id == project_id else None


def list_reports(engine: Engine, project_id: uuid.UUID, limit: int = 20) -> list[AgentReportRow]:
    """A project's reports, the newest first."""
    statement = (select(AgentReportRow).where(AgentReportRow.project_id == project_id)
                 .order_by(AgentReportRow.created_at.desc(), AgentReportRow.id).limit(limit))
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(statement))


def fetch_any_plan(engine: Engine, plan_id: uuid.UUID) -> AgentPlanRow | None:
    with Session(engine, expire_on_commit=False) as session:
        return session.get(AgentPlanRow, plan_id)


class PlanTaken(Exception):
    """A plan's approval refused: it is no plan to approve any more (approved already, or never proposed), or the project changed since
    it was made. The message says which, in the words the page shows."""


STALE_PLAN = "The model changed since this plan was made. Ask again for a new plan."


def approve_plan(engine: Engine, plan_id: uuid.UUID, project_id: uuid.UUID, *, base: str, digest_of, content: dict | None, why: str,
                 changes: list[str], version_digest: str | None, steps: list, now: dt.datetime,
                 versioned: bool = True) -> tuple[AgentPlanRow, ProjectRow, ModelVersionRow | None]:
    """A plan approved in one transaction (ADR-0144): its row locked and still `proposed`, the project still on the setup the plan was
    worked out on (`base`), the changed setup (`content`) kept with a new version by the assistant with the ask as why, and the plan
    `approved` with its steps and the version's number. A plan with no change keeps no version, and neither does a wing's
    (`versioned` false): a wing's versions are kept in the browser (ADR-0122), so its content alone is replaced. PlanTaken when it is no
    plan to approve or the project changed since; nothing is written then."""
    with Session(engine, expire_on_commit=False) as session:
        plan = session.scalars(select(AgentPlanRow).where(AgentPlanRow.id == plan_id, AgentPlanRow.project_id == project_id)
                               .with_for_update()).first()
        if plan is None or plan.state != "proposed":
            raise PlanTaken("This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
        if plan.base != base:
            raise PlanTaken(STALE_PLAN)
        version = None
        if content is not None and not versioned:
            project = session.scalars(select(ProjectRow).where(ProjectRow.id == project_id).with_for_update()).first()
            if project is None or digest_of(dict(project.content)) != base:
                raise PlanTaken(STALE_PLAN)
            project.content, project.updated_at = content, now
        elif content is not None:
            kept = _apply_setup_in(session, project_id, base=base, digest_of=digest_of, content=content, made_by="assistant", why=why,
                                   changes=changes, version_digest=version_digest or "", now=now)
            if kept is None:
                raise PlanTaken(STALE_PLAN)
            project, version = kept
        else:
            project = session.scalars(select(ProjectRow).where(ProjectRow.id == project_id).with_for_update()).first()
            if project is None or digest_of(dict(project.content)) != base:
                raise PlanTaken(STALE_PLAN)
        plan.state, plan.steps, plan.approved_at, plan.updated_at = "approved", steps, now, now
        plan.version_n = None if version is None else version.n
        session.commit()
        return plan, project, version


STALE_REPAIR = "The repair changed since this plan was made. Ask again for a new plan."
STALE_PART = "The part map or its setup changed since this plan was made. Ask again for a new plan."
STALE_JOINT = "The joint changed since this plan was made. Ask again for a new plan."
STALE_SCARF = "The scarf changed since this plan was made. Ask again for a new plan."


def _approve_projectless(engine: Engine, plan_id: uuid.UUID, kind: str, stale: str, *, base: str, steps: list, now: dt.datetime) -> AgentPlanRow:
    with Session(engine, expire_on_commit=False) as session:
        plan = session.scalars(select(AgentPlanRow).where(AgentPlanRow.id == plan_id, AgentPlanRow.kind == kind).with_for_update()).first()
        if plan is None or plan.state != "proposed":
            raise PlanTaken("This plan was approved already, or it is not a plan to approve. Ask again for a new one.")
        if plan.base != base:
            raise PlanTaken(stale)
        plan.state, plan.steps, plan.approved_at, plan.updated_at = "approved", steps, now, now
        session.commit()
        return plan


def approve_repair_plan(engine: Engine, plan_id: uuid.UUID, *, base: str, steps: list, now: dt.datetime) -> AgentPlanRow:
    """A repair's plan approved, once: its row locked, still `proposed` and worked out on the description the approval carries
    (`base`, its digest), and set `approved` with its steps. There is no project to change: the page holds the repair, and the approval
    answers the description the plan makes of it. PlanTaken when it is no plan to approve, or the description is another; nothing is
    written then."""
    return _approve_projectless(engine, plan_id, "repair", STALE_REPAIR, base=base, steps=steps, now=now)


def approve_part_plan(engine: Engine, plan_id: uuid.UUID, *, base: str, steps: list, now: dt.datetime) -> AgentPlanRow:
    """A part's plan approved, once (ADR-0171), as a repair's is: still `proposed`, worked out on the map and setup the approval carries
    (`base`, their digest), and set `approved` with its steps. The page holds the part's map and setup, so no project changes."""
    return _approve_projectless(engine, plan_id, "part", STALE_PART, base=base, steps=steps, now=now)


def approve_joint_plan(engine: Engine, plan_id: uuid.UUID, *, base: str, steps: list, now: dt.datetime) -> AgentPlanRow:
    """A bonded joint's plan approved, once (ADR-0184 amendment 2), as a repair's is: still `proposed`, worked out on the joint the
    approval carries (`base`, its digest), and set `approved` with its steps. The page holds the joint, so no project changes."""
    return _approve_projectless(engine, plan_id, "joint", STALE_JOINT, base=base, steps=steps, now=now)


def approve_bolted_plan(engine: Engine, plan_id: uuid.UUID, *, base: str, steps: list, now: dt.datetime) -> AgentPlanRow:
    """A bolted joint's plan approved, once (ADR-0236), as a bonded joint's is: on the joint the approval carries (`base`, its digest)."""
    return _approve_projectless(engine, plan_id, "bolted", STALE_JOINT, base=base, steps=steps, now=now)


def approve_scarf_plan(engine: Engine, plan_id: uuid.UUID, *, base: str, steps: list, now: dt.datetime) -> AgentPlanRow:
    """A flush scarf's plan approved, once (ADR-0243 amendment 2), as a bolted joint's is: on the scarf the approval carries (`base`, its digest)."""
    return _approve_projectless(engine, plan_id, "scarf", STALE_SCARF, base=base, steps=steps, now=now)


def fetch_version(engine: Engine, project_id: uuid.UUID, n: int | None) -> ModelVersionRow | None:
    """One version of a project's model by its number; None for none."""
    if n is None:
        return None
    with Session(engine, expire_on_commit=False) as session:
        return session.get(ModelVersionRow, (project_id, n))


# -------------------------------------------------------------------------------- the per-user limits (ADR-0056, stage 5)

def _by_person(statement, user_email: str | None, actor: str):
    """A person is the signed-in email when Access gave one; without it, the actor stands for the person (the local API, a service token)."""
    return statement.where(JobRow.user_email == user_email) if user_email is not None else statement.where(JobRow.user_email.is_(None), JobRow.actor == actor)


def running_job_of(engine: Engine, user_email: str | None, actor: str) -> JobRow | None:
    """The person's job still `running` or `queued`, in any process, or None (ADR-0056, the per-user limits)."""
    with Session(engine) as session:
        return session.scalars(_by_person(select(JobRow).where(JobRow.state.in_(("queued", "running"))), user_email, actor).limit(1)).first()


def jobs_started_since(engine: Engine, user_email: str | None, actor: str, since: dt.datetime) -> int:
    """How many jobs the person started at or after `since`, whatever became of them."""
    with Session(engine) as session:
        return session.scalar(_by_person(select(func.count()).select_from(JobRow).where(JobRow.started_at >= since), user_email, actor))


def stop_orphans(engine: Engine, reason: str) -> list[tuple[uuid.UUID, dict]]:
    """Every row still `running` when a process starts belongs to a process that stopped before its job ended (one job at a time, one
    process at a time in the beta): it is marked `stopped` with the reason. Returns each such job's id and inputs, so what it left
    beside its row can be removed (a part's solve's file, ADR-0170)."""
    with Session(engine) as session:
        rows = list(session.scalars(select(JobRow).where(JobRow.state == "running")))
        now = dt.datetime.now(dt.timezone.utc)
        for row in rows:
            row.state, row.message, row.finished_at = "stopped", reason, now
        stopped = [(row.id, row.inputs) for row in rows]
        session.commit()
        return stopped


# ------------------------------------------------------------------------------- the uploads from Abaqus (ADR-0094 part 6, step 5)

def _by_owner(statement, row, user_email: str | None, actor: str):
    """A project's rule for any owned table: the signed-in email behind Access; locally, with no email, the actor."""
    return statement.where(row.user_email == user_email) if user_email is not None else statement.where(row.user_email.is_(None), row.actor == actor)


def insert_upload_token(engine: Engine, *, token_id: uuid.UUID, actor: str, user_email: str | None, name: str, token_sha256: str, hint: str,
                        now: dt.datetime) -> UploadTokenRow:
    with Session(engine, expire_on_commit=False) as session:
        row = UploadTokenRow(id=token_id, actor=actor, user_email=user_email, name=name, token_sha256=token_sha256, hint=hint, created_at=now)
        session.add(row)
        session.commit()
        return row


def list_upload_tokens(engine: Engine, *, actor: str, user_email: str | None) -> list[UploadTokenRow]:
    """The requester's tokens, newest first, the cancelled ones among them."""
    statement = _by_owner(select(UploadTokenRow).order_by(UploadTokenRow.created_at.desc(), UploadTokenRow.id), UploadTokenRow, user_email, actor)
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(statement))


def insert_pairing_code(engine: Engine, *, code_id: uuid.UUID, actor: str, user_email: str | None, code_sha256: str, now: dt.datetime,
                        expires_at: dt.datetime) -> PairingCodeRow:
    """A new code for the requester. Their earlier codes that were never swapped end now, so one code stands at a time."""
    with Session(engine, expire_on_commit=False) as session:
        session.execute(_by_owner(update(PairingCodeRow).where(PairingCodeRow.used_at.is_(None), PairingCodeRow.expires_at > now), PairingCodeRow,
                                  user_email, actor).values(expires_at=now))
        row = PairingCodeRow(id=code_id, actor=actor, user_email=user_email, code_sha256=code_sha256, created_at=now, expires_at=expires_at)
        session.add(row)
        session.commit()
        return row


def fetch_pairing_code(engine: Engine, code_sha256: str, now: dt.datetime) -> PairingCodeRow | None:
    """The code with that digest when it could still be swapped, unchanged; None otherwise."""
    with Session(engine, expire_on_commit=False) as session:
        return session.scalars(select(PairingCodeRow).where(PairingCodeRow.code_sha256 == code_sha256, PairingCodeRow.used_at.is_(None),
                                                            PairingCodeRow.expires_at > now)).first()


def claim_pairing_code(engine: Engine, code_sha256: str, now: dt.datetime) -> PairingCodeRow | None:
    """The code with that digest when it was never swapped and has not ended, marked as swapped now; None otherwise. The update names
    the unused row, so of two requests with one code one gets it."""
    with Session(engine, expire_on_commit=False) as session:
        claimed = session.execute(update(PairingCodeRow).where(PairingCodeRow.code_sha256 == code_sha256, PairingCodeRow.used_at.is_(None),
                                                               PairingCodeRow.expires_at > now).values(used_at=now).returning(PairingCodeRow.id)).first()
        session.commit()
        return None if claimed is None else session.get(PairingCodeRow, claimed[0])


def name_pairing_token(engine: Engine, code_id: uuid.UUID, token_id: uuid.UUID) -> None:
    """Write down which token a swapped code became."""
    with Session(engine) as session:
        session.execute(update(PairingCodeRow).where(PairingCodeRow.id == code_id).values(token_id=token_id))
        session.commit()


def live_upload_tokens(engine: Engine, *, actor: str, user_email: str | None) -> int:
    """How many of the requester's tokens are not cancelled."""
    statement = _by_owner(select(func.count()).select_from(UploadTokenRow).where(UploadTokenRow.revoked_at.is_(None)), UploadTokenRow, user_email, actor)
    with Session(engine) as session:
        return session.scalar(statement)


def revoke_upload_token(engine: Engine, token_id: uuid.UUID, *, actor: str, user_email: str | None, now: dt.datetime) -> UploadTokenRow | None:
    """The requester's token, cancelled (once: a second call leaves the first time); None when there is none of theirs by that id."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(UploadTokenRow, token_id)
        if row is None or not owns_project(row, actor, user_email):
            return None
        if row.revoked_at is None:
            row.revoked_at = now
            session.commit()
        return row


def use_upload_token(engine: Engine, token_sha256: str, now: dt.datetime) -> UploadTokenRow | None:
    """The token with that digest when it is not cancelled, marked as used now; None for an unknown or a cancelled one."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.scalars(select(UploadTokenRow).where(UploadTokenRow.token_sha256 == token_sha256, UploadTokenRow.revoked_at.is_(None))).first()
        if row is None:
            return None
        row.last_used_at = now
        session.commit()
        return row


def insert_upload(engine: Engine, **fields) -> UploadRow:
    with Session(engine, expire_on_commit=False) as session:
        row = UploadRow(**fields)
        session.add(row)
        session.commit()
        return row


def fetch_upload(engine: Engine, upload_id: uuid.UUID) -> UploadRow | None:
    with Session(engine, expire_on_commit=False) as session:
        return session.get(UploadRow, upload_id)


def list_uploads(engine: Engine, *, actor: str, user_email: str | None, everyone: bool = False, limit: int = 50,
                 job_id: uuid.UUID | None = None) -> list[UploadRow]:
    """The requester's uploads, newest first; `everyone` lists every owner's, which is for a founder alone (ADR-0094 part 6). With
    `job_id`, only those that stand beside that run of ours."""
    statement = select(UploadRow).order_by(UploadRow.created_at.desc(), UploadRow.id).limit(limit)
    if not everyone:
        statement = _by_owner(statement, UploadRow, user_email, actor)
    if job_id is not None:
        statement = statement.where(UploadRow.job_id == job_id)
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(statement))


def count_uploads(engine: Engine, *, actor: str, user_email: str | None) -> int:
    with Session(engine) as session:
        return session.scalar(_by_owner(select(func.count()).select_from(UploadRow), UploadRow, user_email, actor))


def update_upload(engine: Engine, upload_id: uuid.UUID, **fields) -> UploadRow:
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(UploadRow, upload_id)
        if row is None:
            raise LookupError(f"no row for upload {upload_id}")
        for name, value in fields.items():
            setattr(row, name, value)
        session.commit()
        return row


def delete_upload(engine: Engine, upload_id: uuid.UUID) -> None:
    with Session(engine) as session:
        session.execute(delete(UploadRow).where(UploadRow.id == upload_id))
        session.commit()


def latest_done_job(engine: Engine, *, coupon: str, actor: str, user_email: str | None) -> JobRow | None:
    """The requester's newest job of that coupon that is done, or None: the run of ours an upload is put beside when none is named."""
    statement = _by_person(select(JobRow).where(JobRow.coupon == coupon, JobRow.state == "done").order_by(JobRow.started_at.desc(), JobRow.id).limit(1),
                           user_email, actor)
    with Session(engine, expire_on_commit=False) as session:
        return session.scalars(statement).first()


# ----------------------------------------------------------------------------------- the job queue (ADR-0056 amendment 3)

NAMING_LOCK = 0x616E69736F  # the advisory lock taken while a job names its coupon: "aniso" in ASCII, any fixed number would do


class SolveHeld(RuntimeError):
    """An identical solve is running in another solver, so this job waits for it (ADR-0234)."""


SAME_SOLVE_LOOKS_BACK = dt.timedelta(hours=1)  # how long a solve that ended with nothing kept counts against waiting for another
SAME_SOLVE_FAILURES = 2  # after this many identical solves failed, the rest no longer take turns


def claim_job(engine: Engine, job_id: uuid.UUID, process: str, now: dt.datetime, solve_key: str | None = None) -> JobRow | None:
    """The queued job, now `running` in this process with its first heartbeat and the time of the claim, from which the sweep counts
    the most a job may run (`sweep_stale`); None when the row is not queued (taken already, ended, or unknown), so a message delivered
    twice runs the job once. With `solve_key`, of a solve nothing is kept of, the job is claimed only when no other running job makes the
    same solve (`SolveHeld` otherwise, and the row stays queued): of the identical jobs waiting, one at a time is let go, under a lock on
    the key, so when the first one fails the next solves. They stop taking turns when waiting has shown no use within the last hour: an
    identical job ended done and nothing was kept of it, or SAME_SOLVE_FAILURES of them did not end done."""
    with Session(engine, expire_on_commit=False) as session:
        if solve_key is not None:
            session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:key, 0))"), {"key": solve_key})
            same = [JobRow.solve_key == solve_key, JobRow.id != job_id]
            running = session.scalar(select(func.count()).select_from(JobRow).where(*same, JobRow.state == "running"))
            ended = dict(session.execute(select(JobRow.state, func.count()).where(*same, JobRow.finished_at > now - SAME_SOLVE_LOOKS_BACK,
                                                                                  JobRow.claimed_at.is_not(None)).group_by(JobRow.state)).all())
            if running and not ended.pop("done", 0) and sum(ended.values()) < SAME_SOLVE_FAILURES:
                raise SolveHeld(f"another solver makes the solve of job {job_id}")
        claimed = session.execute(update(JobRow).where(JobRow.id == job_id, JobRow.state == "queued")
                                  .values(state="running", process=process, heartbeat_at=now, claimed_at=now, message=None).returning(JobRow.id)).first()
        session.commit()
        return None if claimed is None else session.get(JobRow, job_id)


def write_own_job(engine: Engine, job_id: uuid.UUID, process: str, **fields) -> bool:
    """A solver's write of the row of the job it runs, made only while the row is still that solver's: `running`, under its
    `process`. False when the row was taken from it (the sweep stopped it, or another process did), and then nothing is written: a
    solver that lost its job never writes over the row's end (ADR-0056 amendment 16)."""
    with Session(engine) as session:
        written = session.execute(update(JobRow).where(JobRow.id == job_id, JobRow.state == "running", JobRow.process == process)
                                  .values(**fields).returning(JobRow.id)).first()
        session.commit()
        return written is not None


def owns_job(engine: Engine, job_id: uuid.UUID, process: str) -> bool:
    """Whether the job's row is still `running` under this process."""
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(JobRow).where(JobRow.id == job_id, JobRow.state == "running",
                                                                              JobRow.process == process)) == 1


def claim_coupon(engine: Engine, job_id: uuid.UUID, coupon: str) -> JobRow | None:
    """Name the running job's coupon on its row. None when that worked; the running job that holds the coupon when another of the same
    person's does, which the unique index over the running rows refuses (migrations 0008 and 0038): each person's coupons are their own
    (ADR-0106), so two people's jobs on coupons of one name run at once, and the jobs with no email share theirs."""
    try:
        with Session(engine) as session:
            session.execute(update(JobRow).where(JobRow.id == job_id).values(coupon=coupon))
            session.commit()
            return None
    except IntegrityError:
        with Session(engine, expire_on_commit=False) as session:
            owner = select(JobRow.user_email).where(JobRow.id == job_id).scalar_subquery()
            return session.scalars(select(JobRow).where(JobRow.coupon == coupon, JobRow.state == "running", JobRow.id != job_id,
                                                        JobRow.user_email.is_not_distinct_from(owner))).first()


LOCK_TIMED_OUT = "55P03"  # PostgreSQL's lock_not_available: a lock waited for longer than lock_timeout


@contextmanager
def naming_lock(engine: Engine, wait_s: float | None = None):
    """One job at a time names its coupon (the designation's codes and the attempt's number are read from the coupons there are), held
    for one transaction by PostgreSQL's transaction-level advisory lock, which works through a transaction-mode pooler and is let go
    when the transaction ends, a lost connection included. With `wait_s`, the wait for it is at most that long (`lock_timeout`, which
    bounds an advisory lock's wait too): past it the lock's statement fails with `LOCK_TIMED_OUT` (`lock_timed_out`), so a holder
    whose session never ends cannot hold every later job for good (ADR-0056 amendment 16)."""
    with engine.connect() as connection, connection.begin():
        if wait_s is not None:
            connection.execute(text("SELECT set_config('lock_timeout', :wait, true)"), {"wait": f"{max(1, round(wait_s * 1000))}ms"})
        connection.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": NAMING_LOCK})
        yield


def lock_timed_out(error: BaseException) -> bool:
    """Whether a database error is a lock's wait that ran past `lock_timeout` (`naming_lock`)."""
    original = getattr(error, "orig", None)
    return LOCK_TIMED_OUT in (getattr(original, "sqlstate", None), getattr(original, "pgcode", None))


def sweep_stale(engine: Engine, now: dt.datetime, *, silent_after: dt.timedelta, queued_after: dt.timedelta,
                overran_after: dt.timedelta | None = None) -> list[tuple[uuid.UUID, dict]]:
    """Stop the jobs nothing will finish: a running job whose container has sent no heartbeat for `silent_after` (the container is
    gone), a job queued longer than `queued_after` (its message was lost or ran out of retries), and, with `overran_after`, a solver's
    running job claimed longer ago than that, however fresh its heartbeat: past the most a job may run, its solver kept beating but
    did not end it (ADR-0056 amendment 16). A running row with no heartbeat is a local job's and is never swept. Returns each stopped
    job's id and inputs, read in the same statement that stops it, so whoever swept it removes what it left beside its row (ADR-0170)."""
    with Session(engine) as session:
        silent = session.execute(update(JobRow).where(JobRow.state == "running", JobRow.heartbeat_at.is_not(None), JobRow.heartbeat_at < now - silent_after)
                                 .values(state="stopped", finished_at=now, message=f"the solver running this job stopped answering for "
                                                                                   f"{silent_after.total_seconds():g} s, so it did not finish; start it again")
                                 .returning(JobRow.id, JobRow.inputs)).all()
        overran = [] if overran_after is None else session.execute(
            update(JobRow).where(JobRow.state == "running", JobRow.heartbeat_at.is_not(None),
                                 func.coalesce(JobRow.claimed_at, JobRow.started_at) < now - overran_after)
            .values(state="stopped", finished_at=now, message=f"this job ran for more than {overran_after.total_seconds() / 60:g} minutes, longer than "
                                                              "any job may run, and its solver did not end it, so it did not finish; start it again")
            .returning(JobRow.id, JobRow.inputs)).all()
        waiting = session.execute(update(JobRow).where(JobRow.state == "queued", JobRow.started_at < now - queued_after)
                                  .values(state="stopped", finished_at=now, message=f"no solver took this job up in {queued_after.total_seconds() / 60:g} minutes; "
                                                                                    "start it again")
                                  .returning(JobRow.id, JobRow.inputs)).all()
        session.commit()
        return [(job_id, inputs) for job_id, inputs in (*silent, *overran, *waiting)]


def queue_position(engine: Engine, job_id: uuid.UUID, queued_at: dt.datetime) -> int:
    """How many queued jobs were queued before this one."""
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(JobRow).where(JobRow.state == "queued", JobRow.started_at < queued_at, JobRow.id != job_id))


# ------------------------------------------------------------------------------------------------------------ the design library


def _design_sizes(design_id: str, sizes: list[dict]) -> list[DesignSizeRow]:
    return [DesignSizeRow(design_id=design_id, name=size["name"], position=n, role=size["role"], value=float(size["value"]),
                          unit=size["unit"], came_from=size["came_from"]) for n, size in enumerate(sizes)]


def write_our_designs(engine: Engine, designs: list[dict], now: dt.datetime) -> tuple[int, int]:
    """Our designs and the public sources' as the repository's files state them (ADR-0214), written over what the table held of them,
    sizes and all; one the files no longer hold is removed with its sizes and results. A customer's design is never touched here.
    Answers (written, removed)."""
    listed = {design["id"] for design in designs}
    with Session(engine) as session:
        taken = session.scalars(select(DesignRow.id).where(DesignRow.id.in_(listed), DesignRow.source == CUSTOMER_SOURCE)).all()
        if taken:
            raise ValueError(f"a customer's design holds the id {', '.join(sorted(taken))}, which one of ours names")
        gone = session.scalars(select(DesignRow.id).where(DesignRow.source != CUSTOMER_SOURCE, DesignRow.id.not_in(listed))).all()
        if gone:
            session.execute(delete(DesignRow).where(DesignRow.id.in_(gone)))
        for design in designs:
            row = session.get(DesignRow, design["id"])
            if row is None:
                row = DesignRow(id=design["id"], created_at=now)
                session.add(row)
            row.name, row.kind, row.called, row.words = design["name"], design["kind"], design["called"], design["words"]
            row.source, row.licence = design["source"], design["licence"]
            row.recipe, row.model, row.reads_as, row.step, row.updated_at = design["recipe"], design["model"], design["reads_as"], design["step"], now
            session.execute(delete(DesignSizeRow).where(DesignSizeRow.design_id == design["id"]))
            session.flush()
            session.add_all(_design_sizes(design["id"], design["sizes"]))
        session.commit()
    return len(designs), len(gone)


def owns_design(row: DesignRow, actor: str, user_email: str | None) -> bool:
    """A customer's design is its owner's alone, as a project is (`owns_project`): the signed-in email behind Access, the actor locally."""
    if row.source != CUSTOMER_SOURCE:
        return False
    if user_email is not None:
        return row.user_email == user_email
    return row.user_email is None and row.actor == actor


def _owners_designs(statement, actor: str, user_email: str | None):
    """The statement narrowed to the requester's own designs that may be read: only those of a job an engineer closed and no one has
    withdrawn (`CaseRow`, ADR-0222). A customer's design with no closed case is never read, whoever asks and however it got there."""
    remembered = select(CaseRow.project_id).where(CaseRow.status == "closed")
    statement = statement.where(DesignRow.source == CUSTOMER_SOURCE, DesignRow.project_id.in_(remembered))
    if user_email is not None:
        return statement.where(DesignRow.user_email == user_email)
    return statement.where(DesignRow.user_email.is_(None), DesignRow.actor == actor)


def owners_designs(engine: Engine, *, actor: str, user_email: str | None) -> list[tuple[DesignRow, list[DesignSizeRow]]]:
    """The requester's own designs (ADR-0214), the last changed first, each with its sizes in order: never another owner's, consent or
    not, and only those of a job an engineer closed (`_owners_designs`)."""
    with Session(engine, expire_on_commit=False) as session:
        rows = list(session.scalars(_owners_designs(select(DesignRow), actor, user_email).order_by(DesignRow.updated_at.desc(), DesignRow.id)))
        sizes = _sizes_of(session, [row.id for row in rows])
    return [(row, sizes.get(row.id, [])) for row in rows]


def _sizes_of(session: Session, ids: list[str]) -> dict[str, list[DesignSizeRow]]:
    found: dict[str, list[DesignSizeRow]] = {}
    if ids:
        for size in session.scalars(select(DesignSizeRow).where(DesignSizeRow.design_id.in_(ids)).order_by(DesignSizeRow.design_id, DesignSizeRow.position)):
            found.setdefault(size.design_id, []).append(size)
    return found


def fetch_owners_design(engine: Engine, design_id: str, *, actor: str, user_email: str | None) -> tuple[DesignRow, list[DesignSizeRow]] | None:
    """One of the requester's own designs with its sizes, or None: unknown, another owner's and one whose job is not closed are answered
    alike."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.scalar(_owners_designs(select(DesignRow), actor, user_email).where(DesignRow.id == design_id))
        if row is None:
            return None
        return row, _sizes_of(session, [row.id]).get(row.id, [])


def _keep_design_in(session: Session, design: dict, *, project_id: uuid.UUID, actor: str, user_email: str | None, now: dt.datetime) -> bool:
    """A customer's closed job's design written onto their own shelf (ADR-0214 amendments 1 and 2), as a step of the closing's own
    transaction (`close_case`): one design per model project, its id the project's, written over the one kept before with its sizes;
    owned as the project is, and never shared: `consent_shared` is left as it was, false unless the owner said yes. False, writing
    nothing, when the id is held by one of ours or by another owner's or another project's design."""
    row = session.get(DesignRow, design["id"])
    if row is not None and (row.source != CUSTOMER_SOURCE or row.project_id != project_id or not owns_design(row, actor, user_email)):
        return False
    if row is None:
        row = DesignRow(id=design["id"], source=CUSTOMER_SOURCE, actor=actor, user_email=user_email, project_id=project_id,
                        consent_shared=False, consent_at=None, created_at=now)
        session.add(row)
    row.name, row.kind, row.called, row.words, row.licence = design["name"], design["kind"], design["called"], design["words"], design["licence"]
    row.recipe, row.model, row.reads_as, row.step, row.updated_at = design["recipe"], design["model"], design["reads_as"], design["step"], now
    session.execute(delete(DesignSizeRow).where(DesignSizeRow.design_id == design["id"]))
    session.flush()
    session.add_all(_design_sizes(design["id"], design["sizes"]))
    return True


# ------------------------------------------------------------------------------------------------------------ the case record (ADR-0222)


class DesignTaken(Exception):
    """A closed job's design cannot be written: its id is held by a design that is not this project's. Nothing was written."""


def fetch_case(engine: Engine, project_id: uuid.UUID) -> CaseRow | None:
    with Session(engine, expire_on_commit=False) as session:
        return session.get(CaseRow, project_id)


def agents_of_project(engine: Engine, project_id: uuid.UUID) -> dict:
    """The versions of the agents that worked on a project, from the rows they left: the orchestrator's file for each request worked as
    stages, each planner's files and each agent's files by digest for each plan of those requests or of the project, and the models
    asked. Every list is sorted and holds a version once; all empty when no agent took part."""
    with Session(engine) as session:
        requests = list(session.scalars(select(AgentRequestRow).where(AgentRequestRow.project_id == project_id)))
        traces = [request.id for request in requests]
        theirs = AgentPlanRow.project_id == project_id  # a part's plan names no project: it is its request's, by trace
        plans = list(session.scalars(select(AgentPlanRow).where(theirs | AgentPlanRow.trace_id.in_(traces) if traces else theirs)))
    planners: dict[str, set[str]] = {}
    agents: dict[str, set[str]] = {}
    for plan in plans:
        if plan.planner is not None and plan.planner_version is not None:
            planners.setdefault(plan.planner, set()).add(plan.planner_version)
        for name, digest in (plan.agents or {}).items():
            if isinstance(digest, str):
                agents.setdefault(str(name), set()).add(digest)
    models = {row.model for row in (*requests, *plans) if row.model}
    return {"orchestrator": sorted({r.orchestrator_version for r in requests if r.orchestrator_version}),
            "planners": {name: sorted(found) for name, found in sorted(planners.items())},
            "agents": {name: sorted(found) for name, found in sorted(agents.items())}, "models": sorted(models)}


def requests_of_project(engine: Engine, project_id: uuid.UUID, limit: int = 60) -> list[dict]:
    """What was asked on a project, the oldest first: each request worked as stages with when it was asked, the engineer's sentence, how
    it ended, and each stage's agents, what it was to do and how it ended. The last `limit` requests."""
    with Session(engine) as session:
        rows = list(session.scalars(select(AgentRequestRow).where(AgentRequestRow.project_id == project_id)
                                    .order_by(AgentRequestRow.created_at.desc(), AgentRequestRow.id).limit(limit)))
    return [{"at": row.created_at.isoformat(), "ask": row.ask, "state": row.state,
             "stages": [{"agents": list(stage.get("agents") or []), "does": stage.get("does"), "state": stage.get("state")}
                        for stage in (row.stages or []) if isinstance(stage, dict)]} for row in reversed(rows)]


def last_report_of_project(engine: Engine, project_id: uuid.UUID) -> dict | None:
    """The last report written for a project that was not set aside, by its id, title and time; None when there is none."""
    with Session(engine) as session:
        row = session.scalars(select(AgentReportRow).where(AgentReportRow.project_id == project_id, AgentReportRow.withheld.is_(False))
                              .order_by(AgentReportRow.created_at.desc(), AgentReportRow.id).limit(1)).first()
    return None if row is None else {"id": str(row.id), "title": row.title, "at": row.created_at.isoformat(), "writer": row.writer}


def close_case(engine: Engine, *, project_id: uuid.UUID, closed_by: str, job_id: str, model_sha256: str, solver: dict, agents: dict,
               design: dict | None, now: dt.datetime, model: dict | None = None, record: dict | None = None,
               design_result: dict | None = None) -> CaseRow:
    """A model project closed as verified (ADR-0222), in one transaction: its case record written (again, when it was closed or withdrawn
    before, its history kept), owned as the project is, and its design written onto its owner's shelf as it stands now (`design`, what
    `design_library.kept_design` reads of the model), or removed when the model has none to keep. `model` is the model as it is
    closed and `record` what is read of the job (amendment 2); `design_result`, the closed solve's answer as the design's one result
    (its job, analysis, summary as printed, solver, whether it settled when the solve says, and when). LookupError when the project is
    gone; `DesignTaken`, writing nothing, when the design's id is not the project's or is held by a design that is not this project's."""
    with Session(engine, expire_on_commit=False) as session:
        project = session.get(ProjectRow, project_id, with_for_update=True)
        if project is None:
            raise LookupError(f"no row for project {project_id}")
        row = session.get(CaseRow, project_id)
        if row is None:
            row = CaseRow(project_id=project_id, history=[], created_at=now)
            session.add(row)
        row.actor, row.user_email, row.status, row.closed_by, row.closed_at = project.actor, project.user_email, "closed", closed_by, now
        row.withdrawn_by = row.withdrawn_at = row.withdrawn_why = None
        row.job_id, row.model_sha256, row.solver, row.agents, row.updated_at = job_id, model_sha256, solver, agents, now
        row.model, row.record = model, record
        row.history = [*row.history, {"did": "closed", "by": closed_by, "at": now.isoformat(), "job": job_id, "model_sha256": model_sha256}]
        if design is None:
            session.execute(delete(DesignRow).where(DesignRow.project_id == project_id, DesignRow.source == CUSTOMER_SOURCE))
        elif design["id"] != str(project_id) or not _keep_design_in(session, design, project_id=project_id, actor=project.actor,
                                                                    user_email=project.user_email, now=now):
            session.rollback()
            raise DesignTaken(design["id"])
        else:  # the one result a customer's design has is the answer of the solve its job was closed on
            session.flush()
            session.execute(delete(DesignResultRow).where(DesignResultRow.design_id == design["id"]))
            if design_result is not None:
                session.add(DesignResultRow(design_id=design["id"], job_id=design_result["job_id"], analysis=design_result["analysis"],
                                            summary=design_result["summary"], solver=design_result["solver"],
                                            settled=design_result.get("settled"), made_at=design_result["made_at"]))
        session.commit()
        return row


def withdraw_case(engine: Engine, project_id: uuid.UUID, *, by: str, why: str, now: dt.datetime) -> CaseRow | None:
    """A closed job withdrawn from memory (ADR-0222): its case record says by whom, when and why, and its design leaves its owner's
    shelf. None, changing nothing, when the project has no closed case."""
    with Session(engine, expire_on_commit=False) as session:
        row = session.get(CaseRow, project_id, with_for_update=True)
        if row is None or row.status != "closed":
            return None
        row.status, row.withdrawn_by, row.withdrawn_at, row.withdrawn_why, row.updated_at = "withdrawn", by, now, why, now
        row.history = [*row.history, {"did": "withdrawn", "by": by, "at": now.isoformat(), "why": why}]
        session.execute(delete(DesignRow).where(DesignRow.project_id == project_id, DesignRow.source == CUSTOMER_SOURCE))
        session.commit()
        return row


CASES_READ = 200  # the closed jobs of one owner a find reads, the last closed first: a plain search, no index (ADR-0222 amendment 3)


def owners_closed_cases(engine: Engine, *, actor: str, user_email: str | None, limit: int = CASES_READ) -> list[CaseRow]:
    """The requester's own closed jobs that keep their record (ADR-0222), the last closed first: never another owner's, never an open
    or a withdrawn job, never one closed before a record was kept. The owner is the signed-in email, or locally the actor, as a
    project's is."""
    statement = select(CaseRow).where(CaseRow.status == "closed", CaseRow.record.isnot(None), CaseRow.model.isnot(None))
    statement = statement.where(CaseRow.user_email == user_email) if user_email is not None \
        else statement.where(CaseRow.user_email.is_(None), CaseRow.actor == actor)
    with Session(engine, expire_on_commit=False) as session:
        return list(session.scalars(statement.order_by(CaseRow.closed_at.desc(), CaseRow.project_id).limit(limit)))


def airfoil_digest(entry: dict) -> str:
    """An airfoil entry's sha256 over its JSON with sorted keys: the same entry, the same digest."""
    return hashlib.sha256(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode("utf-8")).hexdigest()


def write_airfoils(engine: Engine, entries: list[dict], now: dt.datetime) -> dict[str, int]:
    """The store made the entries given, every one already read and proved (ADR-0218 amendment 1): a new id added, a changed entry
    rewritten, an unchanged one left as it is, and an id no longer given removed, all in one transaction. Answers how many of each."""
    counts = {"added": 0, "changed": 0, "same": 0, "removed": 0}
    given = {entry["id"]: entry for entry in entries}
    with Session(engine) as session, session.begin():
        held = {row.id: row for row in session.scalars(select(AirfoilRow))}
        for airfoil_id, entry in given.items():
            digest = airfoil_digest(entry)
            row = held.get(airfoil_id)
            if row is None:
                session.add(AirfoilRow(id=airfoil_id, name=entry["name"], family=entry["family"], rights=entry["rights"], entry=entry,
                                       digest=digest, loaded_at=now))
                counts["added"] += 1
            elif row.digest != digest:
                row.name, row.family, row.rights, row.entry, row.digest, row.loaded_at = (entry["name"], entry["family"], entry["rights"],
                                                                                          entry, digest, now)
                counts["changed"] += 1
            else:
                counts["same"] += 1
        gone = sorted(set(held) - set(given))
        if gone:
            session.execute(delete(AirfoilRow).where(AirfoilRow.id.in_(gone)))
        counts["removed"] = len(gone)
    return counts


def stored_airfoils(engine: Engine) -> list[dict]:
    """Every entry of the airfoil store, by id: not yet proved here (`airfoil_library.stored` proves each)."""
    with Session(engine) as session:
        return [row.entry for row in session.scalars(select(AirfoilRow).order_by(AirfoilRow.id))]


def airfoils_digest(engine: Engine) -> str:
    """One digest of the whole store (its ids and their digests), cheap to read: what a process compares before it reads the store again."""
    with Session(engine) as session:
        rows = session.execute(select(AirfoilRow.id, AirfoilRow.digest).order_by(AirfoilRow.id)).all()
    return hashlib.sha256("".join(f"{i}:{d};" for i, d in rows).encode("utf-8")).hexdigest()
