"""A first draft is kept with the plans (ADR-0163).

The start box sends a sentence that describes a part to the planner's first step, the draft: the template the part starts from, its
typed shape changes and the words that are FEA's. A draft is a planned request like a plan (ADR-0144): it asks the model once or twice,
it is counted with the day's planned requests, and its row says what was asked and what the model and the checks made of it. Like a
repair's plan it names no project: the part is made on the CAD page only once the engineer applies it there.

So `agent_plans.kind` may be `draft`, and a draft, like a repair's plan, has no project. The downgrade refuses while a draft is kept:
its row would break the older rule.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-02
"""

from alembic import op
from sqlalchemy import text

revision = "0019"
down_revision = "0018"
branch_labels = None
depends_on = None

BEFORE = ("coupon", "plate", "wing", "repair")
KINDS = (*BEFORE, "draft")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _rules(kinds: tuple[str, ...], projectless: tuple[str, ...]) -> None:
    op.drop_constraint("agent_plans_kind_known", "agent_plans", type_="check")
    op.drop_constraint("agent_plans_project_by_kind", "agent_plans", type_="check")
    op.create_check_constraint("agent_plans_kind_known", "agent_plans", f"kind IN ({_sql_list(kinds)})")
    op.create_check_constraint("agent_plans_project_by_kind", "agent_plans", f"(kind IN ({_sql_list(projectless)})) = (project_id IS NULL)")


def upgrade() -> None:
    _rules(KINDS, ("repair", "draft"))


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM agent_plans WHERE kind = 'draft'")).scalar()
    if count:
        raise RuntimeError(f"agent_plans holds {count} draft(s); they would break the older rule, so this migration is not undone over them")
    _rules(BEFORE, ("repair",))
