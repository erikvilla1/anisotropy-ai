"""What a job solves, by its key, so that an identical solve is made once (ADR-0234).

`solve_key` is the digest of everything that can change a job's answer and of the code that makes it (`anisotropy_api.reuse`); null for
a job that is always solved for itself: one started with the switch off, with no sign-in, by a founder or a reviewer, or of a kind that
is not reused. `solve_reused` is true for a job whose solver took a kept solve in place of its own. It is for us alone: no answer of the
API and no page says it.

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0039"
down_revision = "0038"
branch_labels = None
depends_on = None

INDEX = "jobs_solve_key_idx"


def upgrade() -> None:
    op.add_column("jobs", sa.Column("solve_key", sa.Text(), nullable=True))
    op.add_column("jobs", sa.Column("solve_reused", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_index(INDEX, "jobs", ["solve_key"], postgresql_where=sa.text("solve_key IS NOT NULL"))


def downgrade() -> None:
    op.drop_index(INDEX, table_name="jobs")
    op.drop_column("jobs", "solve_reused")
    op.drop_column("jobs", "solve_key")
