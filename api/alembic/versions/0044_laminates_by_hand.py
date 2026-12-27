"""The plan of a laminate worked by hand is kept with the plans, and its conversation with the conversations (ADR-0247).

As a flush scarf's (migration 0043): a planned request of its own kind, with no project, whose `base` is the digest of the table the
conversation holds as its values. The downgrade refuses while either is kept: the older rules would not hold them.

Revision ID: 0044
Revises: 0043
Create Date: 2026-12-27
"""

from alembic import op
from sqlalchemy import text

revision = "0044"
down_revision = "0043"
branch_labels = None
depends_on = None

PROJECTLESS = ("repair", "draft", "part", "joint", "bolted", "scarf")
PLANS = ("coupon", "plate", "wing", *PROJECTLESS)
TALKS = ("chat", "joint", "repair", "bolted", "scarf", "fea", "laminate", "wing", "model")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _rules(more: tuple[str, ...]) -> None:
    op.drop_constraint("agent_plans_kind_known", "agent_plans", type_="check")
    op.drop_constraint("agent_plans_project_by_kind", "agent_plans", type_="check")
    op.drop_constraint("conversations_kind_known", "conversations", type_="check")
    op.create_check_constraint("agent_plans_kind_known", "agent_plans", f"kind IN ({_sql_list((*PLANS, *more))})")
    op.create_check_constraint("agent_plans_project_by_kind", "agent_plans", f"(kind IN ({_sql_list((*PROJECTLESS, *more))})) = (project_id IS NULL)")
    op.create_check_constraint("conversations_kind_known", "conversations", f"kind IN ({_sql_list((*TALKS, *more))})")


def upgrade() -> None:
    _rules(("plies",))


def downgrade() -> None:
    for table in ("agent_plans", "conversations"):
        count = op.get_bind().execute(text(f"SELECT count(*) FROM {table} WHERE kind = 'plies'")).scalar()
        if count:
            raise RuntimeError(f"{table} holds {count} row(s) about laminates worked by hand; they would break the older rule, so this migration is not undone over them")
    _rules(())
