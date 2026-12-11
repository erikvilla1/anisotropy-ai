"""A job is remembered only once an engineer closes it (ADR-0222): the case record of a model project.

A model project is a job: a part, its setup and its last solve (ADR-0206). Since ADR-0214 amendment 1 every model saved with a done solve
was written onto its owner's shelf of designs, checked by an engineer or not, and found again by the agents. `case_records` is the gate:
one row per model project an engineer has closed as verified, with who closed it and when, the solve it was closed on, the digest of the
model as it stood, and the versions of the solver and of the agents that made it. A project with no row is open. A closed job may be
withdrawn, by whom, when and why; its row stays, so what was once remembered is known. `history` lists each closing and withdrawal.
It goes with its project (`ON DELETE CASCADE`) and is the project owner's alone.

The customer designs written since ADR-0214 amendment 1 are deleted here: none was closed by an engineer, so none may be found as memory.
Nothing of a customer's is lost: each was written from its model project, which is kept, and is written again from it when the job is
closed. Our own designs (the repository's files) are not touched.

The downgrade refuses while a job is closed: who closed it would be lost.

Revision ID: 0033
Revises: 0032
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None

STATUSES = ("closed", "withdrawn")


def upgrade() -> None:
    op.create_table(
        "case_records",
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("actor", sa.String(40), nullable=False),
        sa.Column("user_email", sa.String(320)),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("closed_by", sa.String(320), nullable=False),
        sa.Column("closed_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("withdrawn_by", sa.String(320)),
        sa.Column("withdrawn_at", sa.DateTime(timezone=True)),
        sa.Column("withdrawn_why", sa.Text),
        sa.Column("job_id", sa.String(64), nullable=False),
        sa.Column("model_sha256", sa.String(64), nullable=False),
        sa.Column("solver", JSONB, nullable=False),
        sa.Column("agents", JSONB, nullable=False),
        sa.Column("history", JSONB, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('closed', 'withdrawn')", name="case_records_status_known"),
        # a withdrawal says who, when and why; a closed job holds none of the three
        sa.CheckConstraint("(status = 'withdrawn') = (withdrawn_at IS NOT NULL)", name="case_records_withdrawn_dated"),
        sa.CheckConstraint("(withdrawn_at IS NULL) = (withdrawn_by IS NULL) AND (withdrawn_at IS NULL) = (withdrawn_why IS NULL)",
                           name="case_records_withdrawal_whole"),
        sa.CheckConstraint("closed_by <> ''", name="case_records_closed_by_someone"),
    )
    op.create_index("case_records_owner", "case_records", ["user_email", "actor", "status"])
    op.execute("DELETE FROM designs WHERE source = 'customer-job'")


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM case_records")).scalar()
    if count:
        raise RuntimeError(f"the case_records table holds {count} closed or withdrawn job(s); who closed them would be lost, so this "
                           "migration is not undone over them")
    op.drop_index("case_records_owner", table_name="case_records")
    op.drop_table("case_records")
