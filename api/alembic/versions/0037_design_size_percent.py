"""A design's size may be a percent (ADR-0215 amendment 4).

A NACA four-digit airfoil is three shares of its chord: its camber, where its camber is largest and its thickness, each in percent
(`_percent`, ADR-0226 amendment 14). A part rebuilt from its own file already says its airfoil so; the library's flat wing rib now
does too, so a sentence that names an airfoil draws it. `design_sizes.unit` takes `percent` beside `mm`, `count` and `degrees`.
Nothing already kept changes: every row kept before holds one of the three units it held.

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-13
"""

from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None

UNITS_BEFORE = ("mm", "count", "degrees")
UNITS = ("mm", "count", "degrees", "percent")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.drop_constraint("design_sizes_unit_known", "design_sizes", type_="check")
    op.create_check_constraint("design_sizes_unit_known", "design_sizes", f"unit IN ({_in(UNITS)})")


def downgrade() -> None:
    op.execute("DELETE FROM design_sizes WHERE unit = 'percent'")
    op.drop_constraint("design_sizes_unit_known", "design_sizes", type_="check")
    op.create_check_constraint("design_sizes_unit_known", "design_sizes", f"unit IN ({_in(UNITS_BEFORE)})")
