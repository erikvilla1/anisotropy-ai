"""A part's and a bonded joint's sentence worked as stages (ADR-0191 amendment 11).

The kinds a request is taken on gain `part` and `joint`: like a repair's, such a request has no project, and what the page holds
(a part's map and setup, a joint's table) comes with each call.

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-08
"""

from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None

KINDS_BEFORE = ("coupon", "plate", "wing", "repair")
KINDS = (*KINDS_BEFORE, "part", "joint")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.drop_constraint("agent_requests_kind_known", "agent_requests", type_="check")
    op.create_check_constraint("agent_requests_kind_known", "agent_requests", f"kind IN ({_in(KINDS)})")


def downgrade() -> None:
    op.execute("DELETE FROM agent_requests WHERE kind IN ('part', 'joint')")
    op.drop_constraint("agent_requests_kind_known", "agent_requests", type_="check")
    op.create_check_constraint("agent_requests_kind_known", "agent_requests", f"kind IN ({_in(KINDS_BEFORE)})")
