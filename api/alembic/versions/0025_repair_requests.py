"""A repair's sentence worked as stages (ADR-0191 amendment 10).

A repair is no kept project: its description comes with each call. So a request worked as stages may go with no project
(`agent_requests.project_id` empty), and is then the asker's, as a repair's plan is. The kinds a request is taken on gain `repair`.

Revision ID: 0025
Revises: 0024
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None

KINDS_BEFORE = ("coupon", "plate", "wing")
KINDS = (*KINDS_BEFORE, "repair")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.alter_column("agent_requests", "project_id", existing_type=sa.Uuid(as_uuid=True), nullable=True)
    op.drop_constraint("agent_requests_kind_known", "agent_requests", type_="check")
    op.create_check_constraint("agent_requests_kind_known", "agent_requests", f"kind IN ({_in(KINDS)})")


def downgrade() -> None:
    op.execute("DELETE FROM agent_requests WHERE project_id IS NULL OR kind = 'repair'")
    op.drop_constraint("agent_requests_kind_known", "agent_requests", type_="check")
    op.create_check_constraint("agent_requests_kind_known", "agent_requests", f"kind IN ({_in(KINDS_BEFORE)})")
    op.alter_column("agent_requests", "project_id", existing_type=sa.Uuid(as_uuid=True), nullable=False)
