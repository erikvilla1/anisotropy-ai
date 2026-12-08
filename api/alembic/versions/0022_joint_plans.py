"""A bonded joint's plan is kept with the plans (ADR-0184 amendment 2).

The joint's page reads an engineer's sentence that states a bonded joint, or changes the one on the page, into a plan of typed steps: the
joint described in values, then answers. A joint's plan is a planned request like a repair's (ADR-0144): it asks the model once or twice,
it is counted with the day's planned requests, and its row says what was asked and what the model and the checks made of it. Like a
repair's plan it names no project: the page holds the joint's table, and the plan's `base` is its digest.

So `agent_plans.kind` may be `joint`, and a joint's plan, like a repair's, a draft and a part's, has no project. The downgrade refuses
while a joint's plan is kept: its row would break the older rule.

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-08
"""

from alembic import op
from sqlalchemy import text

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None

BEFORE = ("coupon", "plate", "wing", "repair", "draft", "part")
KINDS = (*BEFORE, "joint")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _rules(kinds: tuple[str, ...], projectless: tuple[str, ...]) -> None:
    op.drop_constraint("agent_plans_kind_known", "agent_plans", type_="check")
    op.drop_constraint("agent_plans_project_by_kind", "agent_plans", type_="check")
    op.create_check_constraint("agent_plans_kind_known", "agent_plans", f"kind IN ({_sql_list(kinds)})")
    op.create_check_constraint("agent_plans_project_by_kind", "agent_plans", f"(kind IN ({_sql_list(projectless)})) = (project_id IS NULL)")


def upgrade() -> None:
    _rules(KINDS, ("repair", "draft", "part", "joint"))


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM agent_plans WHERE kind = 'joint'")).scalar()
    if count:
        raise RuntimeError(f"agent_plans holds {count} joint plan(s); they would break the older rule, so this migration is not undone over them")
    _rules(BEFORE, ("repair", "draft", "part"))
