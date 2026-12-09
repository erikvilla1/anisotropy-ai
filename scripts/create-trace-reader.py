"""A login that can only read agent traces, for the trace viewer on a developer's own machine (ADR-0191 amendment 12). Nothing here
computes a result.

    # PowerShell, in the repository, with the Neon CLI signed in:
    $env:DATABASE_URL_UNPOOLED = neon connection-string production
    uv run --project api python scripts/create-trace-reader.py

It connects with the owner's address (DATABASE_URL_UNPOOLED, else DATABASE_URL, as the migrations do), creates the role `trace_reader`
with a new random password, or gives it a new one if it exists (the old one stops working), and lets it do one thing: call the
function `agent_traces(latest)`, which this script makes. The role can read no table and no view, and writes nothing (its sessions
are read-only too).

The function returns the latest requests worked as stages with what a span carries and nothing else: ids, names, states, times, token
counts and cost. It never returns the engineer's sentence, an email, a stage's words, a plan's steps, a prompt, an answer or a
project's content. It reads the tables with its owner's rights (SECURITY DEFINER), which is why the reader needs none; its text names
the columns when it is called, not when it is made, so it holds no migration back. If a migration changes a column it names, the
function fails when called: run this script again after updating the checkout.

It prints the reader's address once (`--address-only` prints nothing else, for a script that stores it without showing it). Keep it
out of chats, files in the repository and GitHub logs, which on this public repository anyone can read. `scripts/agent-dashboard.ps1
-Setup` runs this and stores the address encrypted for the Windows user. Run it again to replace a lost or leaked password.
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

from sqlalchemy import Engine, create_engine, text

from anisotropy_api.settings import database_url_for_migrations

_spec = importlib.util.spec_from_file_location("create_cost_reader", Path(__file__).with_name("create-cost-reader.py"))
_cost_reader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_cost_reader)  # the login's making and its checks are the cost reader's (ADR-0120 amendment 1)

ROLE = "trace_reader"
FUNCTION = "agent_traces"
MOST = 200  # the most requests one call returns

# What a span carries (`anisotropy_api.trace_spans.spans_of`), and nothing else of each row. A stage keeps its id, number, agents,
# state and flags: not its words, what it does or what it found. A plan gives the number of its steps, not the steps.
TRACES_SQL = f"""
CREATE OR REPLACE FUNCTION {FUNCTION}(latest integer) RETURNS jsonb
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp AS $function$
SELECT coalesce(jsonb_agg(t.trace ORDER BY t.created_at DESC), '[]'::jsonb) FROM (
  SELECT r.created_at, jsonb_build_object(
    'request', jsonb_build_object(
      'id', r.id, 'kind', r.kind, 'state', r.state, 'writer', r.writer, 'model', r.model,
      'orchestrator_version', r.orchestrator_version, 'cost_cap_usd', r.cost_cap_usd,
      'created_at', r.created_at, 'updated_at', r.updated_at,
      'stages', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                   'id', s->'id', 'n', s->'n', 'agents', s->'agents', 'state', s->'state', 'only_reads', s->'only_reads',
                   'from_result', s->'from_result', 'approval', s->'approval') ORDER BY ord), '[]'::jsonb)
                 FROM jsonb_array_elements(r.stages) WITH ORDINALITY AS e(s, ord))),
    'plans', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                'id', p.id, 'parent_id', p.parent_id, 'kind', p.kind, 'planner', p.planner, 'planner_version', p.planner_version,
                'state', p.state, 'model', p.model, 'steps', jsonb_array_length(p.steps), 'approved', p.approved_at IS NOT NULL, 'approved_at', p.approved_at,
                'created_at', p.created_at, 'updated_at', p.updated_at)), '[]'::jsonb)
              FROM agent_plans p WHERE p.trace_id = r.id),
    'runs', (SELECT coalesce(jsonb_agg(jsonb_build_object(
               'id', u.id, 'parent_id', u.parent_id, 'endpoint', u.endpoint, 'status', u.status, 'engine_version', u.engine_version,
               'git_commit', u.git_commit, 'created_at', u.created_at)), '[]'::jsonb)
             FROM runs u WHERE u.trace_id = r.id),
    'calls', (SELECT coalesce(jsonb_agg(jsonb_build_object(
                'id', c.id, 'parent_id', c.parent_id, 'run_id', c.run_id, 'feature', c.feature, 'model', c.model, 'effort', c.effort,
                'input_tokens', c.input_tokens, 'output_tokens', c.output_tokens, 'cache_read_tokens', c.cache_read_tokens,
                'stop_reason', c.stop_reason, 'seconds', c.seconds, 'cost_usd', c.cost_usd, 'called_at', c.called_at)), '[]'::jsonb)
              FROM model_calls c WHERE c.trace_id = r.id)) AS trace
  FROM agent_requests r ORDER BY r.created_at DESC LIMIT greatest(0, least(latest, {MOST}))) t
$function$
"""


def grant_reader(engine: Engine, role: str = ROLE) -> str:
    """Make the function, create or re-key the reader and let it call the function alone; returns the new password."""
    if not _cost_reader.NAME.match(role):
        raise ValueError(f"the role is lowercase letters, digits and underscores, not {role!r}")
    password = _cost_reader.secrets.token_urlsafe(32)
    with engine.begin() as connection:
        connection.execute(text(TRACES_SQL))
        connection.execute(text(f"REVOKE ALL ON FUNCTION {FUNCTION}(integer) FROM PUBLIC"))
        _cost_reader.set_login(connection, role, password)
        database = connection.execute(text("SELECT current_database()")).scalar_one()
        connection.execute(text(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}"))
        connection.execute(text(f'GRANT CONNECT ON DATABASE "{database}" TO {role}'))
        connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {role}"))
        connection.execute(text(f"GRANT EXECUTE ON FUNCTION {FUNCTION}(integer) TO {role}"))
    return password


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python scripts/create-trace-reader.py", description=__doc__.splitlines()[0])
    parser.add_argument("--role", default=ROLE, help=f"the reader's name; default {ROLE}")
    parser.add_argument("--address-only", action="store_true", help="print the address and nothing else, for a script that stores it")
    args = parser.parse_args(argv)
    try:
        owner = database_url_for_migrations()
    except RuntimeError as exc:
        print(f"refused:\n  {exc}", file=sys.stderr)
        return 2
    engine = create_engine(owner)
    try:
        password = grant_reader(engine, args.role)
    except ValueError as exc:
        print(f"refused:\n  {exc}", file=sys.stderr)
        return 2
    finally:
        engine.dispose()
    address = _cost_reader.reader_address(owner, args.role, password)
    if args.address_only:
        print(address)
        return 0
    print(f"The role {args.role} can now call {FUNCTION}(latest) and nothing else.")
    print("Its address, shown once. Keep it out of chats, the repository and GitHub logs:\n")
    print(address)
    return 0


if __name__ == "__main__":
    sys.exit(main())
