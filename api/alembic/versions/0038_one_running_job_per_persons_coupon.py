"""One running job holds a person's coupon, not everyone's coupon of that name (ADR-0106 amendment 1).

Migration 0008 let one running job hold a coupon by the coupon's name alone, while everyone's coupons were in one folder. Since
ADR-0106 each signed-in person has a folder of their own, and a name is made from the material, the test and the layup counted in that
folder, so everyone's first plate has the same name. With the old index their jobs ran one after the other, however many solvers were
free. The index is now by the name and the owner; the jobs with no email share one folder and still take turns on it.

The downgrade refuses while two people's running jobs hold one name (the old index would not hold them).

Revision ID: 0038
Revises: 0037
Create Date: 2026-12-23
"""

import sqlalchemy as sa
from alembic import op

revision = "0038"
down_revision = "0037"
branch_labels = None
depends_on = None

NAME, OLD_NAME = "jobs_one_running_job_per_persons_coupon", "jobs_one_running_job_per_coupon"
RUNNING = sa.text("state = 'running'")


def upgrade() -> None:
    op.create_index(NAME, "jobs", ["coupon", sa.text("coalesce(user_email, '')")], unique=True, postgresql_where=RUNNING)
    op.drop_index(OLD_NAME, table_name="jobs")


def downgrade() -> None:
    count = op.get_bind().execute(sa.text("SELECT count(*) FROM (SELECT coupon FROM jobs WHERE state = 'running' AND coupon IS NOT NULL "
                                          "GROUP BY coupon HAVING count(*) > 1) AS shared")).scalar()
    if count:
        raise RuntimeError(f"{count} coupon name(s) are held by two people's running jobs; the old index holds one job per name, so this migration "
                           "is not undone while they run")
    op.create_index(OLD_NAME, "jobs", ["coupon"], unique=True, postgresql_where=RUNNING)
    op.drop_index(NAME, table_name="jobs")
