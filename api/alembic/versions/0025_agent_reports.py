"""Reports of a project, written by the Report agent from the project's runs (ADR-0192).

A report is kept as a row of `agent_reports`: the project, who asked, the title, the record it was written from (its facts, the
verdict and the limits in the product's sentences, the theory on offer, the runs read) with its digest, the sections as kept (each the
model's words or code's, with the ids of their theory and rows), who wrote them and why a model's were set aside, and the version of
the Report agent's file. Rows are only added. A report written as a stage of a request worked as stages names it (`trace_id`) and the
stage (`parent_id`). The Report agent's calls are a feature of their own in `model_calls`, `write_report`.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

KINDS = ("wing",)
FEATURES_BEFORE = ("explain_setup", "explain_result", "explain_laminate", "propose_changes", "read_question", "answer_question", "choose_tools",
                   "plan_steps", "plan_stages")
FEATURES = (*FEATURES_BEFORE, "write_report")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        "agent_reports",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("kind", sa.String(8), nullable=False),
        sa.Column("user_email", sa.String(320), nullable=True),
        sa.Column("actor", sa.String(40), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("record", JSONB(), nullable=False),
        sa.Column("record_sha256", sa.String(64), nullable=False),
        sa.Column("sections", JSONB(), nullable=False),
        sa.Column("writer", sa.String(20), nullable=False),
        sa.Column("model", sa.String(80), nullable=True),
        sa.Column("withheld", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("agent_version", sa.String(12), nullable=False),
        sa.Column("trace_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("parent_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"kind IN ({_in(KINDS)})", name="agent_reports_kind_known"),
        sa.CheckConstraint("withheld = false OR writer = 'template'", name="agent_reports_withheld_by_template"),
    )
    op.create_index("agent_reports_project", "agent_reports", ["project_id", "created_at"])
    op.create_index("agent_reports_trace_idx", "agent_reports", ["trace_id"])
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({_in(FEATURES)})")


def downgrade() -> None:
    connection = op.get_bind()
    reports = connection.execute(sa.text("SELECT count(*) FROM agent_reports")).scalar()
    if reports:
        raise RuntimeError(f"the agent_reports table holds {reports} report(s); they would be lost, so this migration is not undone over them")
    calls = connection.execute(sa.text("SELECT count(*) FROM model_calls WHERE feature = 'write_report'")).scalar()
    if calls:
        raise RuntimeError(f"model_calls holds {calls} call(s) of write_report, which the earlier check refuses; this migration is not undone over them")
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({_in(FEATURES_BEFORE)})")
    op.drop_index("agent_reports_trace_idx", table_name="agent_reports")
    op.drop_index("agent_reports_project", table_name="agent_reports")
    op.drop_table("agent_reports")
