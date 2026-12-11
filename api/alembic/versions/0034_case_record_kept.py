"""What a closed job keeps (ADR-0222 amendment 2): the model as it was closed, and the case record read from it.

Migration 0033 made the gate: a row of `case_records` says who closed a job, on which solve and by which versions. It kept nothing of
the job itself, and the model project it points at can be changed the minute after it is closed. Two columns, both written when a job is
closed and both the project owner's alone, as the row is:

- `model`: the model as it stood when it was closed (the part map, the setup, where each thing came from, the file's receipt, the
  solve named). It is what `model_sha256` is the digest of.
- `record`: the case record (`anisotropy.case-record.v1`), read from that model, the closed solve's answer as the solver printed it and
  the rows the project's requests left: what was asked in the engineer's own sentences, the part, each region's material and layup,
  the supports and loads, what governed, the checks, what the engineer stated or changed, and the report when there is one. No value
  in it is computed here.

Both are null for a row closed before this migration; such a job is closed again to be remembered with its record. Nothing is deleted.

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-11
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("case_records", sa.Column("model", JSONB))
    op.add_column("case_records", sa.Column("record", JSONB))


def downgrade() -> None:
    held = op.get_bind().execute(sa.text("SELECT count(*) FROM case_records WHERE record IS NOT NULL OR model IS NOT NULL")).scalar_one()
    if held:
        raise RuntimeError(f"case_records holds the record of {held} closed job(s): downgrading would lose what was remembered of them. "
                           "Withdraw and delete them deliberately first.")
    op.drop_column("case_records", "record")
    op.drop_column("case_records", "model")
