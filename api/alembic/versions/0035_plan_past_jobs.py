"""The past jobs a plan was read beside (ADR-0222 amendment 7).

A part's planner can be shown the engineer's own closed jobs beside a sentence (amendment 5, off until memory is measured to help).
The engineer must be able to see that it was: the plan's card names those jobs. A plan is read again after its answer (its approval,
a look at it, a stage's plan after a reload), so the row keeps them, as the model was shown them when it was asked:

- `past_jobs`: a list, each `{job, name, closed}`: the past job's project, its name and the day it was closed. Empty for every plan
  whose planner was shown none, which is every plan made before this migration and every plan while the switch is off. The jobs are the
  plan's asker's own (`past_jobs.jobs_at_start` reads no other), so the column holds nothing the row's owner could not already read.

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_plans", sa.Column("past_jobs", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))


def downgrade() -> None:
    op.drop_column("agent_plans", "past_jobs")
