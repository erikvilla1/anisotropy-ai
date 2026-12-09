"""Sends one request worked as stages (ADR-0191 amendment 4), or the latest ones (amendment 12), to a trace viewer on this machine, as
OpenTelemetry spans: the request, its stages, and every plan, run and call to the model made for it, read from the database's rows
(`anisotropy_api.trace_spans`).

For a developer's own machine only. The viewer is Arize Phoenix, run locally and never added to this repository or the hosted site
(Elastic License 2.0; free to run on one's own machine, read 2026-12-08):

    uvx arize-phoenix serve                       # the viewer, at http://localhost:6006
    DATABASE_URL=postgresql://... uv run --project api --with opentelemetry-sdk --with opentelemetry-exporter-otlp-proto-http \
        python scripts/trace-export.py <request id> [--endpoint http://localhost:6006/v1/traces] [--dry-run]

`--latest N` in place of a request id sends the latest N requests. It reads them with the login that can only read traces
(`TRACE_READER_DATABASE_URL`, made by `scripts/create-trace-reader.py`; else `DATABASE_URL`), through the database's function
`agent_traces`. On Windows `scripts\\agent-dashboard` starts the viewer, does this and opens the page.

The spans carry names, states, times, token counts and cost; never the sentence, an email, a prompt, an answer or a project's content.
The endpoint must be this machine (localhost) unless --allow-remote is given: a remote viewer is a place the data would leave to.
`--dry-run` prints the tree and sends nothing, and needs no OpenTelemetry package."""

from __future__ import annotations

import argparse
import os
import sys
import uuid
from urllib.parse import urlparse

LOCAL = {"localhost", "127.0.0.1", "::1"}


def rows(url: str, request_id: uuid.UUID):
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    from anisotropy_api.records import AgentPlanRow, AgentRequestRow, ModelCallRow, Run

    with Session(create_engine(url), expire_on_commit=False) as session:
        request = session.get(AgentRequestRow, request_id)
        if request is None:
            return None
        return (request, list(session.scalars(select(AgentPlanRow).where(AgentPlanRow.trace_id == request_id))),
                list(session.scalars(select(Run).where(Run.trace_id == request_id))),
                list(session.scalars(select(ModelCallRow).where(ModelCallRow.trace_id == request_id))))


def latest(url: str, count: int) -> list[dict]:
    """The latest requests, as the database's function `agent_traces` gives them: what a span carries and nothing else."""
    from sqlalchemy import create_engine, text
    from sqlalchemy.engine import make_url

    address = make_url(url)
    if address.drivername == "postgresql":  # the plain form Neon gives; this project's driver is psycopg 3
        address = address.set(drivername="postgresql+psycopg")
    engine = create_engine(address)
    try:
        with engine.connect() as connection:
            return list(connection.execute(text("SELECT agent_traces(:latest)"), {"latest": count}).scalar_one())
    finally:
        engine.dispose()


def tree(spans) -> str:
    by_parent: dict = {}
    for span in spans:
        by_parent.setdefault(span.parent, []).append(span)
    lines: list[str] = []

    def walk(parent, indent: int) -> None:
        for span in by_parent.get(parent, []):
            cost = span.attributes.get("call.cost_usd")
            lines.append(f"{'  ' * indent}{span.name}  {(span.end - span.start).total_seconds():.2f} s"
                         + (f"  ${cost:.4f}" if cost is not None else "") + ("  FAILED" if span.failed else ""))
            walk(span.id, indent + 1)

    walk(None, 0)
    return "\n".join(lines)


def send(spans, request_id: uuid.UUID, endpoint: str) -> None:
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import ReadableSpan
    from opentelemetry.sdk.trace.export import SpanExportResult
    from opentelemetry.trace import SpanContext, SpanKind, Status, StatusCode, TraceFlags

    from anisotropy_api.trace_spans import SERVICE, span_id_of, trace_id_of

    trace = trace_id_of(request_id)
    resource = Resource.create({"service.name": SERVICE, "openinference.project.name": "anisotropy"})  # the viewer's project, not its "default"

    def context(row_id: uuid.UUID) -> SpanContext:
        return SpanContext(trace_id=trace, span_id=span_id_of(row_id), is_remote=False, trace_flags=TraceFlags(TraceFlags.SAMPLED))

    def nanos(when) -> int:
        return int(when.timestamp() * 1e9)

    readable = [ReadableSpan(name=span.name, context=context(span.id), parent=None if span.parent is None else context(span.parent),
                             resource=resource, attributes=span.attributes, kind=SpanKind.INTERNAL,
                             status=Status(StatusCode.ERROR if span.failed else StatusCode.OK), start_time=nanos(span.start), end_time=nanos(span.end))
                for span in spans]
    exporter = OTLPSpanExporter(endpoint=endpoint)
    try:
        if exporter.export(readable) is not SpanExportResult.SUCCESS:
            raise SystemExit(f"The viewer at {endpoint} did not take the spans. Is it running?")
    finally:
        exporter.shutdown()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("request", type=uuid.UUID, nargs="?", help="the request's id (agent_requests.id), which is its trace id")
    parser.add_argument("--latest", type=int, metavar="N", help="in place of an id: the latest N requests, read with the trace reader's login")
    parser.add_argument("--endpoint", default="http://localhost:6006/v1/traces", help="the viewer's OTLP/HTTP address")
    parser.add_argument("--allow-remote", action="store_true", help="send to an address that is not this machine")
    parser.add_argument("--dry-run", action="store_true", help="print the tree and send nothing")
    args = parser.parse_args()
    if (args.request is None) == (args.latest is None):
        parser.error("give a request's id or --latest N, one of the two")
    if args.latest is not None and args.latest < 1:
        parser.error("--latest takes a number from 1")
    url = (os.environ.get("TRACE_READER_DATABASE_URL", "").strip() if args.latest is not None else "") or os.environ.get("DATABASE_URL", "").strip()
    if not url:
        print("TRACE_READER_DATABASE_URL is not set: the login that reads traces." if args.latest is not None
              else "DATABASE_URL is not set: the database the request's rows are in.", file=sys.stderr)
        return 2
    if not args.dry_run and not args.allow_remote and (urlparse(args.endpoint).hostname or "") not in LOCAL:
        print(f"{args.endpoint} is not this machine. A viewer elsewhere is a place the data would leave to: pass --allow-remote if that is meant.",
              file=sys.stderr)
        return 2
    from anisotropy_api.trace_spans import rows_of, spans_of

    if args.latest is not None:
        traces = latest(url, args.latest)
        if not traces:
            print("No request has been worked as stages yet.")
            return 0
        total = 0
        for trace in reversed(traces):  # oldest first, so the viewer lists the newest on top
            found = rows_of(trace)
            spans = spans_of(*found)
            total += len(spans)
            print(f"{found[0].created_at:%Y-%m-%d %H:%M} UTC  {found[0].id}  {found[0].state}")
            print(tree(spans))
            if not args.dry_run:
                send(spans, found[0].id, args.endpoint)
        print(f"{len(traces)} requests, {total} spans. " + ("Nothing was sent." if args.dry_run else f"Sent to {args.endpoint}."))
        return 0
    found = rows(url, args.request)
    if found is None:
        print(f"No request {args.request}.", file=sys.stderr)
        return 1
    spans = spans_of(*found)
    print(tree(spans))
    if args.dry_run:
        print(f"{len(spans)} spans. Nothing was sent.")
        return 0
    send(spans, args.request, args.endpoint)
    print(f"{len(spans)} spans sent to {args.endpoint}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
