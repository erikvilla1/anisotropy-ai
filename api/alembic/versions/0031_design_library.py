"""The design library (ADR-0214): designs, their named sizes and the results made from them.

A design is a kind of part described so the agents can start from it: what it is called and what it is in words, the part kind our reader names it, its named
sizes (`design_sizes`, one row per size: what it sizes, its value and unit, and where the value came from) and the recipe that draws it
(`anisotropy.drawn-part.v2`, or none). Our own designs are reviewed files in the repository (`library/designs/`), written into the table
when the API starts; a customer's design is kept here alone, under its owner (the signed-in email, or locally the actor) and the project
it came from, and goes with that project. `consent_shared` is false unless a yes was recorded, with its time; nothing here shows a
customer's design to anyone else. `design_results` holds what a solve of a design answered, as it was printed.

The downgrade refuses while a customer's design is kept: it would be lost. Our designs come back from the repository's files.

Revision ID: 0031
Revises: 0030
Create Date: 2026-12-10
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import JSONB

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None

SOURCES = ("ours", "nist-edm", "calculix-examples", "customer-job")
CAME_FROM = ("file", "said", "agent", "rule")
UNITS = ("mm", "count", "degrees")


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.create_table(
        "designs",
        sa.Column("id", sa.String(80), primary_key=True),
        sa.Column("name", sa.Text, nullable=False),
        sa.Column("kind", sa.String(40), nullable=False),
        sa.Column("called", JSONB, nullable=False),
        sa.Column("words", sa.Text, nullable=False),
        sa.Column("source", sa.String(30), nullable=False),
        sa.Column("licence", sa.Text, nullable=False),
        sa.Column("actor", sa.String(40)),
        sa.Column("user_email", sa.String(320)),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE")),
        sa.Column("consent_shared", sa.Boolean, nullable=False, server_default=sa.text("false")),
        sa.Column("consent_at", sa.DateTime(timezone=True)),
        sa.Column("recipe", JSONB),
        sa.Column("model", JSONB),
        sa.Column("reads_as", JSONB),
        sa.Column("step", sa.Text),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(f"source IN ({_in(SOURCES)})", name="designs_source_known"),
        # a customer's design has an owner and the project it came from; ours and the public sources' have neither
        sa.CheckConstraint("(source = 'customer-job') = (actor IS NOT NULL)", name="designs_customer_has_owner"),
        sa.CheckConstraint("(source = 'customer-job') = (project_id IS NOT NULL)", name="designs_customer_has_project"),
        sa.CheckConstraint("actor IS NOT NULL OR user_email IS NULL", name="designs_email_has_actor"),
        # shared only with a recorded yes, and only a customer's design is ever asked
        sa.CheckConstraint("consent_shared = (consent_at IS NOT NULL)", name="designs_consent_recorded"),
        sa.CheckConstraint("NOT consent_shared OR source = 'customer-job'", name="designs_consent_customers_only"),
    )
    op.create_index("designs_owner", "designs", ["user_email", "actor"])
    op.create_table(
        "design_sizes",
        sa.Column("design_id", sa.String(80), sa.ForeignKey("designs.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("name", sa.String(60), primary_key=True),
        sa.Column("position", sa.Integer, nullable=False),
        sa.Column("role", sa.Text, nullable=False),
        sa.Column("value", sa.Float, nullable=False),
        sa.Column("unit", sa.String(10), nullable=False),
        sa.Column("came_from", sa.String(10), nullable=False),
        sa.CheckConstraint(f"unit IN ({_in(UNITS)})", name="design_sizes_unit_known"),
        sa.CheckConstraint(f"came_from IN ({_in(CAME_FROM)})", name="design_sizes_came_from_known"),
        sa.CheckConstraint("value NOT IN ('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8)", name="design_sizes_value_finite"),
    )
    op.create_table(
        "design_results",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("design_id", sa.String(80), sa.ForeignKey("designs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.String(64)),
        sa.Column("analysis", sa.Text, nullable=False),
        sa.Column("summary", JSONB, nullable=False),
        sa.Column("solver", sa.Text, nullable=False),
        sa.Column("settled", sa.Boolean),
        sa.Column("made_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("design_results_design", "design_results", ["design_id"])


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM designs WHERE source = 'customer-job'")).scalar()
    if count:
        raise RuntimeError(f"the designs table holds {count} customer design(s); they would be lost, so this migration is not undone "
                           "over them")
    op.drop_table("design_results")
    op.drop_table("design_sizes")
    op.drop_table("designs")
