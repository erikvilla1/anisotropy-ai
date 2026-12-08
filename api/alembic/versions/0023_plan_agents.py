"""A plan names the words its model was given (ADR-0185 amendment 4).

The planners the API asks a model through are files (`api/specialists/`): a planner, made of agents by work, each with a version, the
digest of its files. A plan's row keeps, when a model was asked, the planner (`planner`, its folder's name), its version
(`planner_version`) and each agent it is made of with that agent's version (`agents`, an object, empty when none), so a plan can be
traced to the exact words its model was given. A plan made before this migration, or with no model asked, names none.

This revision follows 0021 on the plan branch, where the bonded joint's 0022 (ADR-0184 amendment 2) has not landed yet: when it lands,
`down_revision` becomes "0022" in the same merge (two heads fail every test that upgrades the database to head).

Revision ID: 0023
Revises: 0021
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0023"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_plans", sa.Column("planner", sa.String(40), nullable=True))
    op.add_column("agent_plans", sa.Column("planner_version", sa.String(12), nullable=True))
    op.add_column("agent_plans", sa.Column("agents", JSONB(), nullable=False, server_default=sa.text("'{}'::jsonb")))
    op.create_check_constraint("agent_plans_planner_versioned", "agent_plans", "(planner IS NULL) = (planner_version IS NULL)")


def downgrade() -> None:
    op.drop_constraint("agent_plans_planner_versioned", "agent_plans", type_="check")
    op.drop_column("agent_plans", "agents")
    op.drop_column("agent_plans", "planner_version")
    op.drop_column("agent_plans", "planner")
