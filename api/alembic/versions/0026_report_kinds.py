"""A report of a coupon or a plate project, beside a wing's (ADR-0192 amendment 2).

`agent_reports.kind` may be `coupon` or `plate` as well as `wing`: the Report agent writes a coupon's or a plate's report from the
fact sheet of the project's latest finished run of its model as it stands.

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-08
"""

import sqlalchemy as sa
from alembic import op

revision = "0026"
down_revision = "0025"
branch_labels = None
depends_on = None

KINDS_BEFORE = ("wing",)
KINDS = ("wing", "coupon", "plate")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.drop_constraint("agent_reports_kind_known", "agent_reports", type_="check")
    op.create_check_constraint("agent_reports_kind_known", "agent_reports", f"kind IN ({_in(KINDS)})")


def downgrade() -> None:
    reports = op.get_bind().execute(sa.text(f"SELECT count(*) FROM agent_reports WHERE kind NOT IN ({_in(KINDS_BEFORE)})")).scalar()
    if reports:
        raise RuntimeError(f"agent_reports holds {reports} report(s) of a coupon or a plate, which the earlier check refuses; this migration "
                           "is not undone over them")
    op.drop_constraint("agent_reports_kind_known", "agent_reports", type_="check")
    op.create_check_constraint("agent_reports_kind_known", "agent_reports", f"kind IN ({_in(KINDS_BEFORE)})")
