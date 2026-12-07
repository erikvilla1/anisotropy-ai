"""A plan keeps the cases of its sentence (ADR-0144 amendment 5).

An engineer may state one problem with several cases, four layups asked the same questions, in one message. The planner plans it one case
at a time: each plan sets up, runs and answers one case, and the page asks for the next once it has run. So a plan keeps the words of
every case the sentence states (`cases`, a list, empty for a sentence of one case) and the case it sets up (`case_words`).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-04
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("agent_plans", sa.Column("cases", JSONB(), nullable=False, server_default=sa.text("'[]'::jsonb")))
    op.add_column("agent_plans", sa.Column("case_words", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("agent_plans", "case_words")
    op.drop_column("agent_plans", "cases")
