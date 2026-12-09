"""The answer checks' calls are kept in `model_calls` too, marked by their source (ADR-0120 amendment 3).

The real-model Assistant check (ADR-0121) spent the founder's second API key and left no record in the database, so the monthly cost
report could not set it beside what customers' requests cost. A row gains `source`: `live` for a call made for a person on the site
(every row until now) and `check` for a call a check run made. The check's calls are three features of their own: the readers' answers
(`check_reader`), the small judge's verdicts (`check_judge`) and an MCP client's turns (`check_mcp`). `model_costs_by_day` gains
`source` as its last column, so a day and model are split by it; the other two views are unchanged (a check call has no person: its
`actor` is `check` and its email empty).

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-09
"""

import sqlalchemy as sa
from alembic import op

revision = "0029"
down_revision = "0028"
branch_labels = None
depends_on = None

FEATURES_BEFORE = ("explain_setup", "explain_result", "explain_laminate", "propose_changes", "read_question", "answer_question", "choose_tools",
                   "plan_steps", "plan_stages", "write_report")
FEATURES = (*FEATURES_BEFORE, "check_reader", "check_judge", "check_mcp")
SOURCES = ("live", "check")

BY_DAY = """
CREATE OR REPLACE VIEW model_costs_by_day AS
SELECT (called_at AT TIME ZONE 'UTC')::date AS day,
       model,
       count(*) AS calls,
       sum(input_tokens) AS input_tokens,
       sum(output_tokens) AS output_tokens,
       sum(thinking_tokens) AS thinking_tokens,
       sum(cache_read_tokens) AS cache_read_tokens,
       sum(cache_write_tokens) AS cache_write_tokens,
       sum(cost_usd) AS cost_usd,
       count(*) FILTER (WHERE cost_usd IS NULL) AS unpriced_calls,
       source
FROM model_calls
GROUP BY 1, 2, source
ORDER BY day DESC, model, source
"""

BY_DAY_BEFORE = """
CREATE OR REPLACE VIEW model_costs_by_day AS
SELECT (called_at AT TIME ZONE 'UTC')::date AS day,
       model,
       count(*) AS calls,
       sum(input_tokens) AS input_tokens,
       sum(output_tokens) AS output_tokens,
       sum(thinking_tokens) AS thinking_tokens,
       sum(cache_read_tokens) AS cache_read_tokens,
       sum(cache_write_tokens) AS cache_write_tokens,
       sum(cost_usd) AS cost_usd,
       count(*) FILTER (WHERE cost_usd IS NULL) AS unpriced_calls
FROM model_calls
GROUP BY 1, 2
ORDER BY day DESC, model
"""


def _in(values: tuple[str, ...]) -> str:
    return ", ".join(f"'{value}'" for value in values)


def upgrade() -> None:
    op.add_column("model_calls", sa.Column("source", sa.String(10), nullable=False, server_default=sa.text("'live'"),
                                           comment="Who the call was made for: live (a person on the site) or check (an answer-check run)"))
    op.create_check_constraint("model_calls_source_known", "model_calls", f"source IN ({_in(SOURCES)})")
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({_in(FEATURES)})")
    op.execute(BY_DAY)


def downgrade() -> None:
    count = op.get_bind().execute(sa.text("SELECT count(*) FROM model_calls WHERE source <> 'live'")).scalar()
    if count:
        raise RuntimeError(f"the model_calls table holds {count} call(s) of the answer checks; the cost history would be lost, so this migration is not undone over them")
    op.execute("DROP VIEW model_costs_by_day")
    op.execute(BY_DAY_BEFORE)
    op.drop_constraint("model_calls_feature_known", "model_calls", type_="check")
    op.create_check_constraint("model_calls_feature_known", "model_calls", f"feature IN ({_in(FEATURES_BEFORE)})")
    op.drop_constraint("model_calls_source_known", "model_calls", type_="check")
    op.drop_column("model_calls", "source")
