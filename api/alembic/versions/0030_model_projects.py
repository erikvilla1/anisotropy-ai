"""A model built by the agents is a project of its own kind (ADR-0206 amendment 6).

A part's map and setup lived in the page's memory alone (ADR-0172): a reload started again from the file. A model is now kept like a
coupon, a laminate or a wing, in the projects table under the signed-in email: its part map, its setup and where each value came from,
under `model` in the content. The downgrade refuses while a model project exists, because the old constraint would not admit it.

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-09
"""

from alembic import op
from sqlalchemy import text

revision = "0030"
down_revision = "0029"
branch_labels = None
depends_on = None

OLD_KINDS = ("fea", "laminate", "wing")
NEW_KINDS = (*OLD_KINDS, "model")


def _sql_list(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def _recreate(kinds: tuple[str, ...]) -> None:
    op.drop_constraint("projects_kind_known", "projects", type_="check")
    op.create_check_constraint("projects_kind_known", "projects", f"kind IN ({_sql_list(kinds)})")


def upgrade() -> None:
    _recreate(NEW_KINDS)


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM projects WHERE kind = 'model'")).scalar()
    if count:
        raise RuntimeError(f"the projects table holds {count} model project(s); the old constraint would not admit them, so this migration "
                           "is not undone over them")
    _recreate(OLD_KINDS)
