"""What a plan's card says of its run before the approval (ADR-0251).

`agent_plans.run_card`: what the plan changes with the value before it, the loads and conditions its run is worked at, and every other value
the run is sent, in words, as the engineer was shown them when the plan was made. Null for a plan made before this migration and for a page
whose card does not say it yet. It holds the setup's own values, which the project and the plan's steps already hold.

Revision ID: 0048
Revises: 0047
Create Date: 2027-01-02
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0048"
down_revision = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_plans", sa.Column("run_card", JSONB(none_as_null=True), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_plans", "run_card")
