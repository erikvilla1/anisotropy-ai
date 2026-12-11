"""The airfoil store (ADR-0218 amendment 1): named airfoils the agents read that are not ours to republish.

The public shelf is the repository's files (`library/airfoils/`), every one Public domain. An airfoil whose coordinates a publisher lets
anyone download but does not let us host again (rights "Open publisher data", ADR-0018: the UIUC Airfoil Coordinates Database's NACA and
Eppler sections, Erik's choice of 2026-12-10) is kept here alone: loaded from the private repository by its own workflow, each entry read
and proved as a shelf file is (`airfoil_library.read_airfoil`, `proof`) before it is written and again when it is read. Nothing serves the
table whole; the agents find an entry by its name or by the one search.

`entry` is the whole `anisotropy.airfoil.v1` entry as the private file states it; `digest` is its sha256, so a load says what changed.

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-10
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None

FAMILIES = ("naca4", "naca5", "naca6", "other")
RIGHTS = ("Public domain", "Open publisher data")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        "airfoils",
        sa.Column("id", sa.String(60), primary_key=True),
        sa.Column("name", sa.String(80), nullable=False),
        sa.Column("family", sa.String(10), nullable=False),
        sa.Column("rights", sa.String(30), nullable=False),
        sa.Column("entry", JSONB, nullable=False),
        sa.Column("digest", sa.String(64), nullable=False),
        sa.Column("loaded_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"family IN ({_in(FAMILIES)})", name="airfoils_family_known"),
        sa.CheckConstraint(f"rights IN ({_in(RIGHTS)})", name="airfoils_rights_known"),
    )


def downgrade() -> None:
    # nothing here is lost: the private repository holds every entry, and its workflow loads them again
    op.drop_table("airfoils")
