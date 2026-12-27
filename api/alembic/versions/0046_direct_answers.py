"""The turns of a simple question answered from the solvers are kept in `model_calls` as a feature of their own, `direct_answer` (ADR-0248).

Revision ID: 0046
Revises: 0042
Create Date: 2026-12-27
"""

import sqlalchemy as sa
from alembic import op

revision = "0046"
down_revision = "0042"
branch_labels = None
depends_on = None

FEATURES_BEFORE = ("explain_setup", "explain_result", "explain_laminate", "propose_changes", "read_question", "answer_question", "choose_tools",
                   "plan_steps", "plan_stages", "write_report", "check_reader", "check_judge", "check_mcp")
FEATURES = (*FEATURES_BEFORE, "direct_answer")


def _known(features: tuple[str, ...]) -> None:
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({', '.join(repr(name) for name in features)})")


def upgrade() -> None:
    _known(FEATURES)


def downgrade() -> None:
    count = op.get_bind().execute(sa.text("SELECT count(*) FROM model_calls WHERE feature = 'direct_answer'")).scalar()
    if count:
        raise RuntimeError(f"the model_calls table holds {count} turn(s) of direct answers; the cost history would be lost, so this migration is not undone over them")
    _known(FEATURES_BEFORE)
