"""The times of the model's calls and of a request worked as stages (migration 0035, ADR-0120 amendment 4): the two views read the rows
the API keeps, with no email and no words, the report prints them, and the migration goes down and up again."""

import datetime as dt
import uuid
from decimal import Decimal

import pytest
from alembic import command
from sqlalchemy import inspect, text

from anisotropy_api.model_costs import PRICES_AS_OF, ModelCall
from anisotropy_api.records import add_plan, add_request, record_model_calls
from anisotropy_api.speed_report import main, one_request, report
from conftest import TEST_URL, alembic_config, needs_test_database

SENT = dt.datetime(2026, 12, 11, 8, 53, tzinfo=dt.timezone.utc)
EMAIL = "engineer@example.com"
ASK = "a flat cantilever panel, 300 by 100 mm, tip load 50 N"


def _call(feature: str, start: float, seconds: float, output: int = 1000, cache_read: int = 0) -> ModelCall:
    """A call that started `start` seconds after the sentence was sent and took `seconds`."""
    return ModelCall(feature=feature, answered_at=SENT + dt.timedelta(seconds=start + seconds), model="claude-opus-5-5", effort="low",
                     input_tokens=3000, output_tokens=output, thinking_tokens=output // 2, cache_read_tokens=cache_read, cache_write_tokens=0,
                     answer_characters=900, stop_reason="end_turn", seconds=seconds, cost_usd=Decimal("0.020000"), prices_as_of=PRICES_AS_OF)


@pytest.fixture
def timed(empty_runs):
    """One part request: its stages listed in 8 s, the first stage planned in 15 s and approved 20 s later, the second planned in 60 s
    and asking back; and a call outside any request, by another client."""
    engine = empty_runs
    request_id, first, second = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    stages = [{"n": 1, "id": str(first), "agents": ["cad"], "state": "done"}, {"n": 2, "id": str(second), "agents": ["fea", "materials"], "state": "waiting"}]
    record_model_calls(engine, [_call("plan_stages", 0, 8.0, output=500)], actor="browser", user_email=EMAIL, run_id=None, trace_id=request_id, parent_id=request_id)
    record_model_calls(engine, [_call("plan_steps", 10, 15.0, cache_read=2000)], actor="browser", user_email=EMAIL, run_id=None, trace_id=request_id, parent_id=first)
    record_model_calls(engine, [_call("plan_steps", 50, 60.0, output=2400)], actor="browser", user_email=EMAIL, run_id=None, trace_id=request_id, parent_id=second)
    record_model_calls(engine, [_call("explain_result", 200, 4.0, output=300)], actor="assistant", user_email=None, run_id=None)
    add_request(engine, id=request_id, project_id=None, kind="part", user_email=EMAIL, actor="browser", ask=ASK, state="waiting", stages=stages,
                question=None, reason=None, writer="claude", model="claude-opus-5-5", orchestrator_version="1", cost_cap_usd=Decimal("0.30"),
                created_at=SENT + dt.timedelta(seconds=8.5), updated_at=SENT + dt.timedelta(seconds=110.5))
    plan = dict(kind="part", user_email=EMAIL, actor="browser", ask=ASK, steps=[], base="0" * 64, unread=[], reason=None, writer="claude",
                model="claude-opus-5-5", trace_id=request_id)
    add_plan(engine, **plan, state="done", question=None, created_at=SENT + dt.timedelta(seconds=25), approved_at=SENT + dt.timedelta(seconds=45),
             updated_at=SENT + dt.timedelta(seconds=48), parent_id=first)
    add_plan(engine, **plan, state="question", question="Are the strengths in MPa?", created_at=SENT + dt.timedelta(seconds=110),
             approved_at=None, updated_at=SENT + dt.timedelta(seconds=110), parent_id=second)
    yield engine, request_id
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE model_calls, agent_plans, agent_requests CASCADE"))


@needs_test_database
def test_each_call_reads_with_its_start_speed_and_request_and_no_email(timed):
    engine, request_id = timed
    columns = [column["name"] for column in inspect(engine).get_columns("model_call_times")]
    assert "user_email" not in columns and {"started_at", "answered_at", "seconds", "output_per_second", "request_id", "parent_id"} <= set(columns)
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT feature, started_at, seconds, output_per_second, attempts FROM model_call_times "
                                       "WHERE request_id = :r ORDER BY started_at"), {"r": request_id}).all()
        outside = connection.execute(text("SELECT request_id, actor FROM model_call_times WHERE feature = 'explain_result'")).one()
    assert [(r.feature, r.started_at, r.seconds, r.output_per_second, r.attempts) for r in rows] == [
        ("plan_stages", SENT, Decimal("8.00"), Decimal("62.5"), 1),
        ("plan_steps", SENT + dt.timedelta(seconds=10), Decimal("15.00"), Decimal("66.7"), 1),
        ("plan_steps", SENT + dt.timedelta(seconds=50), Decimal("60.00"), Decimal("40.0"), 1)]
    assert tuple(outside) == (None, "assistant")


@needs_test_database
def test_a_request_reads_where_its_time_went(timed):
    engine, request_id = timed
    columns = [column["name"] for column in inspect(engine).get_columns("agent_request_times")]
    assert not {"user_email", "ask", "question", "reason"} & set(columns)
    with engine.connect() as connection:
        row = connection.execute(text("SELECT * FROM agent_request_times WHERE request_id = :r"), {"r": request_id}).one()
    assert (row.kind, row.state, row.stages, row.stage_states, row.asked_back) == ("part", "waiting", 2, "1 cad done, 2 fea,materials waiting", False)
    assert (row.began_at, row.last_at) == (SENT, SENT + dt.timedelta(seconds=110.5))
    assert (row.seconds_overall, row.seconds_to_stages, row.calls, row.model_seconds, row.output_tokens) == (
        Decimal("110.5"), Decimal("8.5"), 3, Decimal("83.0"), 3900)
    assert (row.plans, row.plans_asking, row.plans_approved, row.engineer_seconds) == (2, 1, 1, Decimal("20.0"))
    assert row.calls_in_order == "plan_stages 8.0 s at +0.0 s, plan_steps 15.0 s at +10.0 s, plan_steps 60.0 s at +50.0 s"


@needs_test_database
def test_the_report_prints_the_features_the_requests_and_one_requests_calls(timed):
    engine, request_id = timed
    printed = report(engine, 7, 10, now=SENT + dt.timedelta(days=1))
    assert "No calls in those days." in report(engine, 7, 10, now=SENT + dt.timedelta(days=8))
    features = printed.split("\n\n")[0]
    assert features.index("plan_steps") < features.index("plan_stages") < features.index("explain_result")  # most seconds first
    steps = next(line for line in features.splitlines() if line.startswith("plan_steps")).split()
    assert steps[1:4] == ["2", "37.5", "55.5"]  # two calls, the median of 15 s and 60 s, the 90th percentile
    assert "2026-12-11 08:53:00  part  waiting" in printed and "75%" in printed  # 83 of 110.5 s were the model's
    assert "calls: plan_stages 8.0 s at +0.0 s, plan_steps 15.0 s at +10.0 s" in printed
    one = one_request(engine, request_id)
    assert one.count("plan_steps") == 2 and "3 call(s), 83.0 s of the model's." in one
    assert "No call to the model names" in one_request(engine, uuid.uuid4())


def test_the_command_refuses_what_it_cannot_read(capsys):
    assert main(["--days", "0"]) == 2
    assert main(["--request", "the panel"]) == 2
    assert "is a request's id" in capsys.readouterr().err


@needs_test_database
def test_the_migration_goes_down_and_up_and_keeps_every_row(timed):
    engine, _ = timed
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0034")
    assert not {"model_call_times", "agent_request_times"} & set(inspect(engine).get_view_names())
    with engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM model_calls")).scalar_one() == 4
    command.upgrade(config, "head")
    assert {"model_call_times", "agent_request_times"} <= set(inspect(engine).get_view_names())
