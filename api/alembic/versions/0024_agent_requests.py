"""Requests worked as stages, and the trace every row made for one names (ADR-0191).

A request the orchestrator works as stages is kept as a row of `agent_requests`: the sentence, the project, the stages with their
agents, words, states and what each found, the request's state, and the cost cap it was made under. Its id is the trace: a run, a
plan and a call to the model made for the request name it (`trace_id`) and what in the request made them (`parent_id`: a stage's id,
the request's, or for a call the run of the route that made it), so one request reads as a tree in our own tables. Every row made
outside such a request leaves both empty. The orchestrator's own calls are a feature of their own in `model_calls`, `plan_stages`.

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0024"
down_revision = "0023"
branch_labels = None
depends_on = None

STATES = ("staged", "working", "waiting", "question", "refused", "unavailable", "capped", "done", "stopped")
KINDS = ("coupon", "plate", "wing")
FEATURES_BEFORE = ("explain_setup", "explain_result", "explain_laminate", "propose_changes", "read_question", "answer_question", "choose_tools",
                   "plan_steps")
FEATURES = (*FEATURES_BEFORE, "plan_stages")
TRACED = ("runs", "agent_plans", "model_calls")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        "agent_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("user_email", sa.String(320), nullable=True),
        sa.Column("actor", sa.String(40), nullable=False),
        sa.Column("ask", sa.Text(), nullable=False),
        sa.Column("state", sa.String(12), nullable=False),
        sa.Column("stages", JSONB(), nullable=False),
        sa.Column("question", sa.Text(), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("writer", sa.String(20), nullable=False),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("orchestrator_version", sa.String(12), nullable=True),
        sa.Column("cost_cap_usd", sa.Numeric(12, 6), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"state IN ({_in(STATES)})", name="agent_requests_state_known"),
        sa.CheckConstraint(f"kind IN ({_in(KINDS)})", name="agent_requests_kind_known"),
        sa.CheckConstraint("cost_cap_usd > 0", name="agent_requests_cap_positive"),
    )
    op.create_index("agent_requests_project", "agent_requests", ["project_id"])
    for table in TRACED:
        op.add_column(table, sa.Column("trace_id", sa.Uuid(as_uuid=True), nullable=True))
        op.add_column(table, sa.Column("parent_id", sa.Uuid(as_uuid=True), nullable=True))
        op.create_index(f"{table}_trace_idx", table, ["trace_id"])
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({_in(FEATURES)})")


def downgrade() -> None:
    connection = op.get_bind()
    requests = connection.execute(sa.text("SELECT count(*) FROM agent_requests")).scalar()
    if requests:
        raise RuntimeError(f"the agent_requests table holds {requests} request(s); they would be lost, so this migration is not undone over them")
    calls = connection.execute(sa.text("SELECT count(*) FROM model_calls WHERE feature = 'plan_stages'")).scalar()
    if calls:
        raise RuntimeError(f"model_calls holds {calls} call(s) of plan_stages, which the earlier check refuses; this migration is not undone over them")
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({_in(FEATURES_BEFORE)})")
    for table in reversed(TRACED):
        op.drop_index(f"{table}_trace_idx", table_name=table)
        op.drop_column(table, "parent_id")
        op.drop_column(table, "trace_id")
    op.drop_index("agent_requests_project", table_name="agent_requests")
    op.drop_table("agent_requests")
