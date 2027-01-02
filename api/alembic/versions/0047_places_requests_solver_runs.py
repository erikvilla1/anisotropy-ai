"""Places, requests that name them, and solver runs, as rows (ADR-0252).

`places`: a wall, an edge, a hole or a corner of a part, with its size and its centre: a library design's, or a project's part's, and gone
with it. `place_requests`: what was written, the places clicked with it, the plan it became and whether that was approved: our own
team's, or a customer's with the time of a recorded yes, which the table itself asks for; gone with its project. `solver_runs`: one row
per solve we made in number, solved, refused or stopped, each result with its unit in its column's name; a value that is not known is
empty with the reason beside it. No table that existed changes.

`solver_runs.design_id` names a library design and is no foreign key: a run stays what it was when the library drops the design.

The downgrade refuses while a request is kept: nothing else holds it. Places and runs are made again from the repository's code.

Revision ID: 0047
Revises: 0043
Create Date: 2026-12-30
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy import text
from sqlalchemy.dialects.postgresql import JSONB

revision = "0047"
down_revision = "0043"
branch_labels = None
depends_on = None

FINITE = "('NaN'::float8, 'Infinity'::float8, '-Infinity'::float8)"
NUMBERS = ("longest_mm", "area_mm2", "laminate_mm", "force_x_n", "force_y_n", "force_z_n", "pressure_kpa", "movement_mm", "movement_change", "along_load_mm",
           "strength_ratio", "strength_away_ratio", "strength_away_change", "hand_along_load_mm", "hand_strength_ratio", "coarse_element_mm", "fine_element_mm", "third_element_mm", "seconds")


def _numbers(*names: str) -> list[sa.Column]:
    return [sa.Column(name, sa.Float) for name in names]


def upgrade() -> None:
    op.create_table(
        "places",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("design_id", sa.String(80), sa.ForeignKey("designs.id", ondelete="CASCADE")),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE")),
        sa.Column("kind", sa.String(10), nullable=False),
        sa.Column("wall", sa.String(10), nullable=False),
        sa.Column("place", sa.String(20)),
        sa.Column("size", sa.Float, nullable=False),
        sa.Column("size_unit", sa.String(10), nullable=False),
        sa.Column("centre_x_mm", sa.Float, nullable=False),
        sa.Column("centre_y_mm", sa.Float, nullable=False),
        sa.Column("centre_z_mm", sa.Float, nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("(design_id IS NULL) <> (project_id IS NULL)", name="places_of_one_part"),
        sa.CheckConstraint("(kind = 'wall' AND size_unit = 'mm2') OR (kind IN ('edge', 'hole') AND size_unit = 'mm') "
                           "OR (kind = 'corner' AND size_unit = 'degrees')", name="places_kind_and_unit"),
        sa.CheckConstraint("(kind = 'wall') = (place IS NULL)", name="places_wall_is_itself"),
        sa.CheckConstraint(" AND ".join(f"{name} NOT IN {FINITE}" for name in ("size", "centre_x_mm", "centre_y_mm", "centre_z_mm")), name="places_finite"),
    )
    for owner in ("design_id", "project_id"):
        op.create_index(f"places_once_{owner[:-3]}", "places", [owner, "wall", "kind", text("coalesce(place, '')")], unique=True,
                        postgresql_where=text(f"{owner} IS NOT NULL"))
    op.create_table(
        "place_requests",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True),
        sa.Column("project_id", sa.Uuid(as_uuid=True), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("written", sa.Text, nullable=False),
        sa.Column("picks", JSONB, nullable=False),
        sa.Column("plan", JSONB),
        sa.Column("approved", sa.Boolean),
        sa.Column("whose", sa.String(10), nullable=False),
        sa.Column("yes_at", sa.DateTime(timezone=True)),
        sa.Column("asked_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("whose IN ('team', 'customer')", name="place_requests_whose_known"),
        # a customer's request is kept only with the time of their recorded yes; the team's own needs none
        sa.CheckConstraint("(whose = 'customer') = (yes_at IS NOT NULL)", name="place_requests_customers_yes"),
        sa.CheckConstraint("jsonb_typeof(picks) = 'array'", name="place_requests_picks_listed"),
        sa.CheckConstraint("approved IS NULL OR plan IS NOT NULL", name="place_requests_approved_is_a_plans"),
    )
    op.create_index("place_requests_project", "place_requests", ["project_id"])
    op.create_table(
        "solver_runs",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("made_by", sa.String(20), nullable=False),
        sa.Column("seed", sa.BigInteger, nullable=False),
        sa.Column("number", sa.Integer, nullable=False),
        # the part
        sa.Column("design_id", sa.String(80), nullable=False),
        sa.Column("part_kind", sa.String(40)),
        sa.Column("walls", sa.Integer),
        sa.Column("holes", sa.Integer),
        *_numbers("longest_mm", "area_mm2"),
        sa.Column("sizes", JSONB, nullable=False),
        sa.Column("sizes_changed", JSONB, nullable=False),
        # its laminate
        sa.Column("material", sa.String(60), nullable=False),
        sa.Column("layup", sa.String(40), nullable=False),
        sa.Column("plies", sa.Integer, nullable=False),
        *_numbers("laminate_mm"),
        sa.Column("stack", JSONB, nullable=False),
        # how it is held and loaded
        sa.Column("way", sa.String(40)),
        sa.Column("straight_pull", sa.Boolean, nullable=False),
        *_numbers("force_x_n", "force_y_n", "force_z_n", "pressure_kpa"),
        sa.Column("held_at", JSONB, nullable=False),
        sa.Column("loaded_at", JSONB, nullable=False),
        sa.Column("setup", JSONB(none_as_null=True)),
        # what came of it
        sa.Column("state", sa.String(10), nullable=False),
        sa.Column("why_not", sa.Text),
        sa.Column("settled", sa.Boolean),
        *_numbers("movement_mm", "movement_change", "along_load_mm"),
        sa.Column("small_movement", sa.Boolean),
        sa.Column("shear_share", sa.Float),  # the energy in shear through the thickness over that in bending
        *_numbers("strength_ratio"),  # the whole part's
        sa.Column("strength_why", sa.Text),
        *_numbers("strength_away_ratio", "strength_away_change"),  # away from held edges, joints and corners: never the part's strength
        sa.Column("strength_away_why", sa.Text),
        sa.Column("small_at_strength", sa.Boolean),  # whether a linear answer still holds at the load that ratio speaks of
        sa.Column("failure_mode", sa.String(60)),
        sa.Column("buckling_not_checked", sa.Boolean),
        *_numbers("hand_along_load_mm", "hand_strength_ratio"),
        # what answered
        *_numbers("coarse_element_mm", "fine_element_mm", "third_element_mm"),
        sa.Column("coarse_elements", sa.Integer),
        sa.Column("fine_elements", sa.Integer),
        sa.Column("third_elements", sa.Integer),
        sa.Column("checks", JSONB, nullable=False),
        sa.Column("solver", sa.String(40), nullable=False),
        sa.Column("solver_version", sa.String(40), nullable=False),
        sa.Column("code_commit", sa.String(41)),
        *_numbers("seconds"),
        sa.Column("saved_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("made_by IN ('made_runs')", name="solver_runs_made_by_known"),
        sa.CheckConstraint("state IN ('solved', 'refused', 'stopped')", name="solver_runs_state_known"),
        sa.CheckConstraint("(state = 'solved') = (why_not IS NULL)", name="solver_runs_why_not"),
        sa.CheckConstraint("(state = 'solved') = (movement_mm IS NOT NULL AND settled IS NOT NULL AND setup IS NOT NULL AND buckling_not_checked IS NOT NULL)", name="solver_runs_solved_has_answer"),
        sa.CheckConstraint("state = 'solved' OR (movement_mm IS NULL AND settled IS NULL AND strength_ratio IS NULL AND strength_away_ratio IS NULL AND along_load_mm IS NULL)",
                           name="solver_runs_no_answer_unsolved"),
        sa.CheckConstraint("state <> 'solved' OR (strength_ratio IS NULL) = (strength_why IS NOT NULL)", name="solver_runs_strength_why"),
        sa.CheckConstraint("state <> 'solved' OR (strength_away_ratio IS NULL) = (strength_away_why IS NOT NULL)", name="solver_runs_strength_away_why"),
        sa.CheckConstraint("strength_ratio IS NULL OR straight_pull", name="solver_runs_strength_of_a_straight_pull"),
        sa.CheckConstraint("strength_away_ratio IS NULL OR straight_pull OR third_elements IS NOT NULL", name="solver_runs_strength_on_a_third_mesh"),
        sa.CheckConstraint("small_movement OR (strength_ratio IS NULL AND strength_away_ratio IS NULL)", name="solver_runs_strength_small"),
        sa.CheckConstraint(" AND ".join(f"({name} IS NULL OR {name} NOT IN {FINITE})" for name in NUMBERS), name="solver_runs_finite"),
    )
    op.create_index("solver_runs_design", "solver_runs", ["design_id"])


def downgrade() -> None:
    count = op.get_bind().execute(text("SELECT count(*) FROM place_requests")).scalar()
    if count:
        raise RuntimeError(f"place_requests holds {count} request(s); they would be lost, so this migration is not undone over them")
    op.drop_table("solver_runs")
    op.drop_table("place_requests")
    op.drop_table("places")
