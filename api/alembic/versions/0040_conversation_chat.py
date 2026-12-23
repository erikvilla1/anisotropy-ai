"""A conversation of the opening chat, before it is about any work (ADR-0234 amendment 2).

The downgrade refuses while one is kept: what was said would be lost.

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-23
"""

from alembic import op
from sqlalchemy import text

revision = "0040"
down_revision = "0039"
branch_labels = None
depends_on = None

BEFORE = ("joint", "repair", "fea", "laminate", "wing", "model")


def _allow(kinds: tuple[str, ...]) -> None:
    op.drop_constraint("conversations_kind_known", "conversations", type_="check")
    op.create_check_constraint("conversations_kind_known", "conversations", "kind IN (" + ", ".join(f"'{kind}'" for kind in kinds) + ")")


def upgrade() -> None:
    _allow(("chat", *BEFORE))


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM conversations WHERE kind = 'chat'")).scalar()
    if count:
        raise RuntimeError(f"{count} conversation(s) of the opening chat are kept; what was said would be lost, so this migration is not undone over them")
    _allow(BEFORE)
