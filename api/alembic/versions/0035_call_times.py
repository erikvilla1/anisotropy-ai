"""How long each call to the model took, and where a request worked as stages spent its time (ADR-0120 amendment 4).

Every call keeps how long it took (`model_calls.seconds`, ADR-0120) and, inside a request worked as stages, the request and what in it
made the call (`trace_id`, `parent_id`, ADR-0191). Nobody could read those times: the cost views sum dollars and tokens, and the trace
reader (`agent_traces`) is a function on the founder's own computer. A practice attempt on 2026-12-11 took three and a half minutes
and stopped before a solve, and nobody could say from the records which calls took that time. Two views read the times in plain
columns, with no email and none of the engineer's words:

- `model_call_times`: one row per call: when it started and answered, its source, client, feature, model and effort, its seconds,
  tokens and output tokens per second, how it ended, its attempts, and the request and stage it was made for.
- `agent_request_times`: one row per request worked as stages: its kind and state, its stages' agents and states, whether it asked
  back, when it began (its first call's start) and last moved, its seconds overall and before the stages were listed, its calls and
  the model's seconds, its plans, those asking back and those approved and the engineer's seconds before approving, and its calls in
  order with when each started.

The views read the rows and add nothing to them. The reader of the cost views (`cost_reader`, ADR-0120) may read both when that role
exists. The downgrade drops the views; no row is lost.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-11
"""

from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None

CALLS = """
CREATE VIEW model_call_times AS
SELECT called_at - make_interval(secs => seconds) AS started_at,
       called_at AS answered_at,
       source, actor, feature, model, effort,
       round(seconds::numeric, 2) AS seconds,
       input_tokens, cache_read_tokens, cache_write_tokens, output_tokens, thinking_tokens,
       round((output_tokens / nullif(seconds, 0))::numeric, 1) AS output_per_second,
       stop_reason,
       CASE WHEN jsonb_typeof(attempts) = 'array' THEN jsonb_array_length(attempts) ELSE 1 END AS attempts,
       trace_id AS request_id,
       parent_id
FROM model_calls
ORDER BY called_at DESC
"""

REQUESTS = """
CREATE VIEW agent_request_times AS
WITH timed AS (
    SELECT trace_id, feature, seconds, output_tokens, called_at,
           called_at - make_interval(secs => seconds) AS started_at
    FROM model_calls
    WHERE trace_id IS NOT NULL
), calls AS (
    SELECT trace_id,
           count(*) AS calls,
           sum(seconds) AS model_seconds,
           sum(output_tokens) AS output_tokens,
           min(started_at) AS first_call_at,
           max(called_at) AS last_answer_at,
           string_agg(feature || ' ' || round(seconds::numeric, 1) || ' s at +' || round(extract(epoch FROM started_at - first)::numeric, 1) || ' s',
                      ', ' ORDER BY started_at) AS calls_in_order
    FROM (SELECT *, min(started_at) OVER (PARTITION BY trace_id) AS first FROM timed) AS ordered
    GROUP BY trace_id
), plans AS (
    SELECT trace_id,
           count(*) AS plans,
           count(*) FILTER (WHERE question IS NOT NULL) AS plans_asking,
           count(approved_at) AS plans_approved,
           sum(extract(epoch FROM approved_at - created_at)) AS engineer_seconds
    FROM agent_plans
    WHERE trace_id IS NOT NULL
    GROUP BY trace_id
), spans AS (
    SELECT r.*, c.calls, c.model_seconds, c.output_tokens, c.calls_in_order,
           least(r.created_at, c.first_call_at) AS began_at,
           greatest(r.updated_at, c.last_answer_at) AS last_at
    FROM agent_requests r
    LEFT JOIN calls c ON c.trace_id = r.id
)
SELECT s.id AS request_id, s.kind, s.actor, s.state,
       CASE WHEN jsonb_typeof(s.stages) = 'array' THEN jsonb_array_length(s.stages) ELSE 0 END AS stages,
       (SELECT string_agg(concat_ws(' ', stage->>'n', translate(stage->>'agents', '[]" ', ''), stage->>'state'), ', ' ORDER BY (stage->>'n')::int)
        FROM jsonb_array_elements(CASE WHEN jsonb_typeof(s.stages) = 'array' THEN s.stages ELSE '[]'::jsonb END) AS stage) AS stage_states,
       s.question IS NOT NULL AS asked_back,
       s.began_at, s.last_at,
       round(extract(epoch FROM s.last_at - s.began_at)::numeric, 1) AS seconds_overall,
       round(extract(epoch FROM s.created_at - s.began_at)::numeric, 1) AS seconds_to_stages,
       coalesce(s.calls, 0) AS calls,
       round(coalesce(s.model_seconds, 0)::numeric, 1) AS model_seconds,
       coalesce(s.output_tokens, 0) AS output_tokens,
       coalesce(p.plans, 0) AS plans,
       coalesce(p.plans_asking, 0) AS plans_asking,
       coalesce(p.plans_approved, 0) AS plans_approved,
       round(p.engineer_seconds::numeric, 1) AS engineer_seconds,
       s.calls_in_order
FROM spans s
LEFT JOIN plans p ON p.trace_id = s.id
ORDER BY s.began_at DESC
"""

CALLS_COMMENT = ("Each call to the model: when it started and answered, source, client, feature, model, effort, seconds, tokens, output "
                 "tokens per second, how it ended, attempts, and the request worked as stages and the stage it was made for; no email "
                 "(ADR-0120 amendment 4)")
REQUESTS_COMMENT = ("Each request worked as stages: kind, state, stages, asked back, when it began and last moved, seconds overall and "
                    "before the stages were listed, calls and the model's seconds, plans asking and approved, the engineer's seconds before "
                    "approving, and its calls in order; no email and no words (ADR-0120 amendment 4)")

VIEWS = ("model_call_times", "agent_request_times")

# Granted only where the cost views' reader exists (ADR-0120): the hosted database; a test database or a new one has no such role.
GRANT = f"""
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'cost_reader') THEN
        GRANT SELECT ON {", ".join(VIEWS)} TO cost_reader;
    END IF;
END $$
"""


def upgrade() -> None:
    op.execute(CALLS)
    op.execute(REQUESTS)
    for view, comment in (("model_call_times", CALLS_COMMENT), ("agent_request_times", REQUESTS_COMMENT)):
        op.execute(f"COMMENT ON VIEW {view} IS '{comment.replace(chr(39), chr(39) * 2)}'")
    op.execute(GRANT)


def downgrade() -> None:
    for view in reversed(VIEWS):
        op.execute(f"DROP VIEW {view}")
