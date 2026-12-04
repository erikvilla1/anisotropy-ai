"""A part's plan is kept with the plans (ADR-0171).

The part agent plans an engineer's sentence on any part read from a STEP file: its setup filled by typed steps and solved. A part's plan
is a planned request like a coupon's (ADR-0144): it asks the model once or twice, it is counted with the day's planned requests, and its
row says what was asked and what the model and the checks made of it. Like a repair's plan it names no project: the page holds the part's
map and setup, and the plan's `base` is their digest.

So `agent_plans.kind` may be `part`, and a part's plan, like a repair's and a draft, has no project. The downgrade refuses while a part's
plan is kept: its row would break the older rule.

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-03
"""

from alembic import op
from sqlalchemy import text

revision = "0020"
down_revision = "0019"
branch_labels = None
depends_on = None

BEFORE = ("coupon", "plate", "wing", "repair", "draft")
KINDS = (*BEFORE, "part")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _rules(kinds: tuple[str, ...], projectless: tuple[str, ...]) -> None:
    op.drop_constraint("agent_plans_kind_known", "agent_plans", type_="check")
    op.drop_constraint("agent_plans_project_by_kind", "agent_plans", type_="check")
    op.create_check_constraint("agent_plans_kind_known", "agent_plans", f"kind IN ({_sql_list(kinds)})")
    op.create_check_constraint("agent_plans_project_by_kind", "agent_plans", f"(kind IN ({_sql_list(projectless)})) = (project_id IS NULL)")


def upgrade() -> None:
    _rules(KINDS, ("repair", "draft", "part"))


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM agent_plans WHERE kind = 'part'")).scalar()
    if count:
        raise RuntimeError(f"agent_plans holds {count} part plan(s); they would break the older rule, so this migration is not undone over them")
    _rules(BEFORE, ("repair", "draft"))
