"""A request worked as stages (ADR-0191) read back from its rows as a tree of spans, in OpenTelemetry's terms (amendment 4): the
request at the root, a span for each stage, and under them every plan, run and call to the model that names the request as its trace
(`trace_id`, `parent_id` on `agent_plans`, `runs`, `model_calls`). `scripts/trace-export.py` sends the tree to a viewer on the
developer's own machine.

A span carries names, states, times, token counts and cost. It never carries the engineer's sentence, an email, a project's content,
a prompt or an answer: a viewer is another place data would rest, and those stay in the database. Nothing here is imported by the
running API, opens a connection or needs a package the API does not already have."""

from __future__ import annotations

import datetime as dt
import uuid
from dataclasses import dataclass, field
from decimal import Decimal
from types import SimpleNamespace
from typing import Any

# The kinds the viewer groups spans by (the OpenInference convention, which its LLM views read).
KIND = "openinference.span.kind"
SERVICE = "anisotropy-api"
# A request's states that are not a good end (`orchestrator.ENDED` without done and a question back): the viewer marks the request failed.
FAILED_STATES = ("stopped", "refused", "unavailable", "capped")
# The two parts of an approved plan's time, each a span under the plan with an id made from the plan's (amendment 13).
WAIT, WORK = "wait for approval", "work the steps"


@dataclass
class Span:
    """One span: who it is (`id`, a UUID of ours), what it hangs under, its name, when it began and ended and what it says."""

    id: uuid.UUID
    parent: uuid.UUID | None
    name: str
    start: dt.datetime
    end: dt.datetime
    attributes: dict[str, Any] = field(default_factory=dict)
    failed: bool = False


def trace_id_of(request_id: uuid.UUID) -> int:
    """The trace's 128-bit id: the request's own id."""
    return request_id.int


def span_id_of(row_id: uuid.UUID) -> int:
    """A span's 64-bit id: the first half of its row's UUID (a random UUID's first half is never zero in practice; one that is takes 1)."""
    return (row_id.int >> 64) or 1


def _clean(attributes: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in attributes.items() if value is not None}


def spans_of(request: Any, plans: list[Any], runs: list[Any], calls: list[Any]) -> list[Span]:
    """The request's rows as spans, the root first. A row whose parent is not in the trace (an older row, a parent since deleted) hangs
    under the request. A stage, a plan's run and the request itself have no clock of their own in the rows, so each spans its children:
    it begins with the earliest and ends with the latest of what hangs under it and its own times."""
    root = Span(request.id, None, f"request {request.kind}", request.created_at, request.updated_at,
                _clean({KIND: "AGENT", "request.state": request.state, "request.kind": request.kind, "request.stages": len(request.stages),
                        "request.writer": request.writer, "request.model": request.model, "orchestrator.version": request.orchestrator_version,
                        "request.cost_cap_usd": float(request.cost_cap_usd)}),
                failed=request.state in FAILED_STATES)
    spans: dict[uuid.UUID, Span] = {root.id: root}
    for stage in request.stages:
        stage_id = uuid.UUID(stage["id"])
        spans[stage_id] = Span(stage_id, root.id, f"stage {stage['n']} {'+'.join(stage['agents'])}", request.created_at, request.created_at,
                               _clean({KIND: "CHAIN", "stage.n": stage["n"], "stage.agents": list(stage["agents"]), "stage.state": stage["state"],
                                       "stage.only_reads": bool(stage.get("only_reads")), "stage.from_result": bool(stage.get("from_result")),
                                       "stage.approval": stage.get("approval")}),
                               failed=stage["state"] == "failed")
    for plan in plans:
        spans[plan.id] = Span(plan.id, plan.parent_id, f"plan {plan.planner or plan.kind}", plan.created_at, plan.updated_at,
                              _clean({KIND: "CHAIN", "plan.state": plan.state, "plan.planner": plan.planner, "plan.planner_version": plan.planner_version,
                                      "plan.steps": len(plan.steps), "plan.model": plan.model,
                                      "plan.approved": plan.approved_at is not None}),
                              failed=plan.state in ("refused", "stopped"))
        approved = plan.approved_at
        if isinstance(approved, dt.datetime) and plan.created_at <= approved <= plan.updated_at:
            # the plan's own clock, split where the engineer approved it: the wait before, the work on its steps (the solve) after
            for name, start, end in ((WAIT, plan.created_at, approved), (WORK, approved, plan.updated_at)):
                part = uuid.uuid5(plan.id, name)
                spans[part] = Span(part, plan.id, f"{name}", start, end, {KIND: "CHAIN", "plan.part": name},
                                   failed=name == WORK and plan.state == "stopped")
    for run in runs:
        spans[run.id] = Span(run.id, run.parent_id, f"run {run.endpoint}", run.created_at, run.created_at,
                             _clean({KIND: "TOOL", "run.endpoint": run.endpoint, "run.status": run.status, "run.engine_version": run.engine_version,
                                     "run.git_commit": run.git_commit}),
                             failed=run.status == "rejected")  # a run is solved or rejected (records.Run); a solved run is not a failure
    for call in calls:
        began = call.called_at - dt.timedelta(seconds=float(call.seconds or 0.0))
        spans[call.id] = Span(call.id, call.parent_id or call.run_id, f"model {call.feature}", began, call.called_at,
                              _clean({KIND: "LLM", "llm.model_name": call.model, "llm.token_count.prompt": call.input_tokens,
                                      "llm.token_count.completion": call.output_tokens, "llm.token_count.total": call.input_tokens + call.output_tokens,
                                      "llm.token_count.prompt_details.cache_read": call.cache_read_tokens, "call.feature": call.feature,
                                      "call.effort": call.effort, "call.stop_reason": call.stop_reason, "call.seconds": float(call.seconds or 0.0),
                                      "call.cost_usd": None if call.cost_usd is None else float(call.cost_usd)}),
                              failed=call.stop_reason == "refusal")
    for span in spans.values():
        if span.id != root.id and (span.parent is None or span.parent not in spans or span.parent == span.id):
            span.parent = root.id
    # each span reaches over what hangs under it: deepest first, so a stage takes its plan's and its runs' times
    # a stage has no clock of its own, so it takes the times of what hangs under it and nothing of the request's start
    depth = {key: _depth(spans, key) for key in spans}
    stages = {uuid.UUID(stage["id"]) for stage in request.stages}
    timed: set[uuid.UUID] = set()
    for key in sorted(spans, key=lambda k: -depth[k]):
        span = spans[key]
        if span.parent is None or (key in stages and key not in timed):
            continue
        parent = spans[span.parent]
        if parent.id in stages and parent.id not in timed:
            parent.start, parent.end = span.start, span.end
            timed.add(parent.id)
        else:
            parent.start, parent.end = min(parent.start, span.start), max(parent.end, span.end)
    for span in spans.values():  # a stage with nothing under it sits at its request's start; none ends before it begins
        span.end = max(span.end, span.start)
    return sorted(spans.values(), key=lambda s: (depth[s.id], s.attributes.get("stage.n", 0), s.start, str(s.id)))


def rows_of(trace: dict[str, Any]) -> tuple[Any, list[Any], list[Any], list[Any]]:
    """One trace as the database's function `agent_traces` returns it (`scripts/create-trace-reader.py`, amendment 12) as what `spans_of`
    takes: the request, its plans, runs and calls. The function gives ids and times as text and a plan's steps as their number; here
    they become what the rows themselves hold, so both ways of reading give the same spans. A function made before amendment 13 gives a
    plan's approval as yes or no alone, and its plan is then one span with no parts."""
    def when(value: str) -> dt.datetime:
        return dt.datetime.fromisoformat(value)

    def ident(value: str | None) -> uuid.UUID | None:
        return None if value is None else uuid.UUID(value)

    r = trace["request"]
    request = SimpleNamespace(id=uuid.UUID(r["id"]), kind=r["kind"], state=r["state"], stages=list(r["stages"]), writer=r["writer"], model=r["model"],
                              orchestrator_version=r["orchestrator_version"], cost_cap_usd=Decimal(str(r["cost_cap_usd"])),
                              created_at=when(r["created_at"]), updated_at=when(r["updated_at"]))
    plans = [SimpleNamespace(id=uuid.UUID(p["id"]), parent_id=ident(p["parent_id"]), kind=p["kind"], planner=p["planner"],
                             planner_version=p["planner_version"], state=p["state"], model=p["model"], steps=[None] * int(p["steps"]),
                             approved_at=when(p["approved_at"]) if p.get("approved_at") else (True if p["approved"] else None), created_at=when(p["created_at"]), updated_at=when(p["updated_at"]))
             for p in trace["plans"]]
    runs = [SimpleNamespace(id=uuid.UUID(u["id"]), parent_id=ident(u["parent_id"]), endpoint=u["endpoint"], status=u["status"],
                            engine_version=u["engine_version"], git_commit=u["git_commit"], created_at=when(u["created_at"]))
            for u in trace["runs"]]
    calls = [SimpleNamespace(id=uuid.UUID(c["id"]), parent_id=ident(c["parent_id"]), run_id=ident(c["run_id"]), feature=c["feature"], model=c["model"],
                             effort=c["effort"], input_tokens=c["input_tokens"], output_tokens=c["output_tokens"],
                             cache_read_tokens=c["cache_read_tokens"], stop_reason=c["stop_reason"], seconds=c["seconds"],
                             cost_usd=None if c["cost_usd"] is None else Decimal(str(c["cost_usd"])), called_at=when(c["called_at"]))
             for c in trace["calls"]]
    return request, plans, runs, calls


def _depth(spans: dict[uuid.UUID, Span], key: uuid.UUID) -> int:
    seen, depth = {key}, 0
    while spans[key].parent is not None and spans[key].parent not in seen:
        key = spans[key].parent
        seen.add(key)
        depth += 1
    return depth
