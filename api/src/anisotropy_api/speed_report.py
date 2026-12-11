"""Where the time of the AI's answers goes: each feature's calls to the model, and each request worked as stages (ADR-0120 amendment 4).

    uv run --project api python -m anisotropy_api.speed_report                    # the last 7 days, the last 10 requests
    uv run --project api python -m anisotropy_api.speed_report --days 2 --requests 5
    uv run --project api python -m anisotropy_api.speed_report --request <id>     # one request's calls, in order

It reads the database the migrations use (DATABASE_URL_UNPOOLED, else DATABASE_URL, from the environment or the nearest .env) through
the views migration 0035 made, `model_call_times` and `agent_request_times`, and prints: each feature's calls for people on the site
(median and slowest tenth of seconds, output tokens per call and per second, the share read from the prompt cache); the last requests
worked as stages, with their seconds overall, the model's seconds and the engineer's, and their calls in order; or one request's calls
with when each started. The cost reader (`cost_reader`) may read the same views. It changes nothing.
"""

from __future__ import annotations

import argparse
import datetime as dt
import sys
import uuid
from collections.abc import Sequence
from typing import Any

from sqlalchemy import Engine, create_engine, text

from .cost_report import table

FEATURES = text("""
SELECT feature, count(*) AS calls,
       round(percentile_cont(0.5) WITHIN GROUP (ORDER BY seconds)::numeric, 1) AS median_seconds,
       round(percentile_cont(0.9) WITHIN GROUP (ORDER BY seconds)::numeric, 1) AS slow_seconds,
       round(sum(seconds), 1) AS seconds,
       round(avg(output_tokens)) AS output_per_call,
       round(sum(output_tokens) / nullif(sum(seconds), 0), 1) AS output_per_second,
       round(100.0 * sum(cache_read_tokens) / nullif(sum(input_tokens + cache_read_tokens + cache_write_tokens), 0), 1) AS cache_read_pct
FROM model_call_times
WHERE source = 'live' AND answered_at >= :since
GROUP BY feature
ORDER BY sum(seconds) DESC, feature
""")

REQUESTS = text("""
SELECT began_at, kind, state, stages, asked_back, seconds_overall, seconds_to_stages, calls, model_seconds, plans, plans_asking,
       plans_approved, engineer_seconds, stage_states, calls_in_order
FROM agent_request_times
WHERE began_at IS NOT NULL
ORDER BY began_at DESC
LIMIT :requests
""")

ONE = text("""
SELECT started_at, round(extract(epoch FROM started_at - min(started_at) OVER ())::numeric, 1) AS at_seconds, feature, model, effort,
       seconds, output_tokens, thinking_tokens, output_per_second, cache_read_tokens, stop_reason, attempts
FROM model_call_times
WHERE request_id = :request
ORDER BY started_at
""")


def _when(value: Any) -> str:
    return "-" if value is None else value.strftime("%Y-%m-%d %H:%M:%S")


def _share(part: Any, whole: Any) -> str:
    return "-" if not whole else f"{100.0 * float(part or 0) / float(whole):.0f}%"


def report(engine: Engine, days: int, requests: int, now: dt.datetime | None = None) -> str:
    """The features of the days before `now` (this moment by default) and the last requests, as text."""
    since = (now or dt.datetime.now(dt.timezone.utc)) - dt.timedelta(days=days)
    with engine.connect() as connection:
        features = connection.execute(FEATURES, {"since": since}).all()
        recent = connection.execute(REQUESTS, {"requests": requests}).all()
    out = [f"Time of the model's calls for people on the site, the last {days} day(s), from model_call_times (slowest tenth = 90th percentile)"]
    out += [table(["feature", "calls", "median s", "slowest tenth s", "total s", "output per call", "output per s", "cache read %"],
                  [tuple(row) for row in features]) if features else "No calls in those days.", ""]
    out.append(f"The last {requests} request(s) worked as stages, from agent_request_times (times UTC; model = the share of the "
               "seconds overall the model's calls took, engineer = seconds before approving a plan)")
    if not recent:
        out.append("No request yet.")
    else:
        out.append(table(["began", "kind", "state", "stages", "asked back", "overall s", "before stages s", "calls", "model s", "model",
                          "plans", "asking", "approved", "engineer s"],
                         [(_when(r.began_at), r.kind, r.state, r.stages, "yes" if r.asked_back else "no", r.seconds_overall, r.seconds_to_stages,
                           r.calls, r.model_seconds, _share(r.model_seconds, r.seconds_overall), r.plans, r.plans_asking, r.plans_approved,
                           r.engineer_seconds) for r in recent]))
        out.append("")
        out += [f"{_when(r.began_at)}  stages: {r.stage_states or '-'}\n    calls: {r.calls_in_order or '-'}" for r in recent]
    return "\n".join(out)


def one_request(engine: Engine, request_id: uuid.UUID) -> str:
    """One request's calls to the model, in the order they started, as text."""
    with engine.connect() as connection:
        calls = connection.execute(ONE, {"request": request_id}).all()
    if not calls:
        return f"No call to the model names the request {request_id}."
    seconds = sum(float(c.seconds) for c in calls)
    rows: Sequence[Sequence[Any]] = [(_when(c.started_at), c.at_seconds, c.feature, c.model, c.effort, c.seconds, c.output_tokens, c.thinking_tokens,
                                      c.output_per_second, c.cache_read_tokens, c.stop_reason, c.attempts) for c in calls]
    return "\n".join([f"The calls of request {request_id} (times UTC)",
                      table(["started", "at s", "feature", "model", "effort", "seconds", "output", "of it thinking", "output per s",
                             "cache read", "ended", "attempts"], rows),
                      f"{len(calls)} call(s), {seconds:.1f} s of the model's."])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m anisotropy_api.speed_report", description=__doc__.splitlines()[0])
    parser.add_argument("--days", type=int, default=7, help="how many recent days of calls to sum by feature; default 7")
    parser.add_argument("--requests", type=int, default=10, help="how many recent requests worked as stages to show; default 10")
    parser.add_argument("--request", help="one request's id: its calls in order, in place of the rest")
    args = parser.parse_args(argv)
    if args.days < 1 or args.requests < 1:
        print("refused:\n  --days and --requests are 1 or more", file=sys.stderr)
        return 2
    try:
        request_id = None if args.request is None else uuid.UUID(args.request)
    except ValueError:
        print(f"refused:\n  --request is a request's id, such as 0f8c2a4e-..., not {args.request!r}", file=sys.stderr)
        return 2
    from .settings import database_url_for_migrations

    try:
        engine = create_engine(database_url_for_migrations())
    except RuntimeError as exc:
        print(f"refused:\n  {exc}", file=sys.stderr)
        return 2
    try:
        print(report(engine, args.days, args.requests) if request_id is None else one_request(engine, request_id))
    finally:
        engine.dispose()
    return 0


if __name__ == "__main__":
    sys.exit(main())
