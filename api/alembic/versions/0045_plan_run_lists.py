"""What a plan's card says the run really uses (ADR-0251).

Before an engineer approves a plan, its card says what the run takes that the sentence did not say, and what the sentence says that the
run does not take. Both are worked out by code when the plan is made, on the setup it was made on. A plan is read again after its answer
(its approval, a look at it, a stage's plan after a reload), so the row keeps them as the engineer was shown them:

- `run_lists`: `{also_uses: [{how, says}], not_used: [words]}`; {} for a plan with nothing to say and for every plan made before this
  migration. It holds the plan's own values and the sentence's own words, which the row already holds in `steps` and `ask`.

Revision ID: 0045
Revises: 0043
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0045"
down_revision = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_plans", sa.Column("run_lists", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))


def downgrade() -> None:
    op.drop_column("agent_plans", "run_lists")
