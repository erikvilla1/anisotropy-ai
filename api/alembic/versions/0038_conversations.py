"""Conversations are kept (ADR-0234): what was said on a workspace page, with the joint or the patch it is about.

Until now a page's talk lived in the page alone and a reload lost it, and one browser held one joint and one repair. `conversations`
keeps each talk as the page states it, under the signed-in email behind Cloudflare Access or the actor locally, as `projects` keeps a
project. A conversation about a coupon, a laminate, a wing or a part has the id of its project, which holds the values; one about a
joint or a patch holds them itself. There is no foreign key to the project: a page saves the two at once and either may arrive first.
`delete_project` deletes both.

The downgrade refuses while a conversation is kept: what was said would be lost.

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

KINDS = ("joint", "repair", "fea", "laminate", "wing", "model")


def upgrade() -> None:
    op.create_table(
        "conversations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("name", sa.Text, nullable=False, server_default=""),
        sa.Column("actor", sa.String(40), nullable=False),
        sa.Column("user_email", sa.String(320)),
        sa.Column("content", sa.JSON, nullable=False),  # read back as written, its keys in the page's order: a plan is matched to the joint it left by its text
        sa.Column("revision", sa.Integer, nullable=False),
        sa.Column("writer", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN (" + ", ".join(f"'{kind}'" for kind in KINDS) + ")", name="conversations_kind_known"),
        sa.CheckConstraint("revision >= 1", name="conversations_revision_positive"),
    )
    op.create_index("conversations_owner", "conversations", ["user_email", "actor", "updated_at"])


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM conversations")).scalar()
    if count:
        raise RuntimeError(f"the conversations table holds {count} conversation(s); what was said would be lost, so this migration is "
                           "not undone over them")
    op.drop_index("conversations_owner", table_name="conversations")
    op.drop_table("conversations")
