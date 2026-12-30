"""The day's cap on calls to the model per person, and the weekly counts of what the guards set aside (ADR-0139), against the test
database. A stub plays the model, as test_model_costs.py does; nothing here calls one."""

import ast
import dataclasses
import datetime as dt
import importlib.util
import json
from decimal import Decimal
from pathlib import Path

import anthropic
import httpx2
import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError

from anisotropy_api import access, main
from anisotropy_api.assistant import CHECKED_MODELS, DAILY_LIMIT_REASON, LIMIT_REFUSAL_S, ClaudeAssistant, LimitedAssistant, TemplateAssistant
from anisotropy_api.main import MODEL_CALLS_HEADER, MODEL_KEY_HEADER, MODEL_LEFT_HEADER, app
from anisotropy_api.planner import PLAN_LIMIT_REASON
from anisotropy_api.records import model_calls_since, record_model_calls
from anisotropy_api.settings import (ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, MODEL_CALLS_PER_DAY_VARIABLE,
                                     RECORDING_VARIABLE, AccessSettings)

from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, service_token, token
from conftest import TEST_URL, alembic_config, needs_test_database
from test_assistant import StubClient
from test_laminate_problems import homework
from test_model_costs import Billing, _call, answer

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("guards_migration", ROOT / "api" / "alembic" / "versions" / "0015_assistant_guards.py")
migration = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(migration)

OTHER = "colleague@example.com"
WORDS = "The laminate is symmetric and balanced."  # no number and no verdict: the guards keep it


# --------------------------------------------------------------------------------------------- the writer past the cap

def test_past_the_cap_nothing_is_asked_and_every_answer_carries_the_reason_the_page_reads():
    limited = LimitedAssistant(100)
    template = ["The template's sentence."]
    for draft in (limited.explain_setup({}, template), limited.explain_result({}, template), limited.explain_laminate({}, template)):
        assert draft.prose == tuple(template) and draft.writer == "template" and draft.model is None and draft.call is None
        assert draft.reason == DAILY_LIMIT_REASON and not draft.withheld
    for reading in (limited.propose({}), limited.read_question({}, {}), limited.answer_question({}, {}), limited.answer_general({}, {}),
                    limited.choose_tools({})):
        assert reading.raw is None and reading.model is None and reading.reason == DAILY_LIMIT_REASON


def test_the_reason_is_one_sentence_in_the_api_the_page_and_the_view():
    page = (ROOT / "lib" / "studio-api.ts").read_text(encoding="utf-8")
    assert f'export const DAILY_LIMIT_REASON = "{DAILY_LIMIT_REASON}";' in page
    assert migration.CAPPED == DAILY_LIMIT_REASON


# --------------------------------------------------------------------------------------------- the count and the cap on the API

@needs_test_database
def test_the_count_is_by_email_whatever_the_client_since_the_time_given(empty_runs):
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE model_calls"))
    today = dt.datetime(2026, 11, 24, 9, tzinfo=dt.timezone.utc)
    midnight = today.replace(hour=0)
    record_model_calls(empty_runs, [_call(answered_at=today), _call(answered_at=midnight - dt.timedelta(minutes=1))],
                       actor="browser", user_email=EMAIL, run_id=None)
    record_model_calls(empty_runs, [_call(answered_at=today)], actor="assistant", user_email=EMAIL, run_id=None)  # the MCP server, signed in
    record_model_calls(empty_runs, [_call(answered_at=today)], actor="assistant", user_email=None, run_id=None)
    try:
        assert model_calls_since(empty_runs, EMAIL, midnight) == 2  # yesterday's call is not today's, and a call with no email is no one's
        assert model_calls_since(empty_runs, OTHER, midnight) == 0
    finally:
        with empty_runs.begin() as connection:
            connection.execute(text("TRUNCATE model_calls"))


@pytest.fixture
def capped(empty_runs, monkeypatch):
    """The API behind Cloudflare Access with run records on and a cap of two calls a day, as the hosted site runs with its own number."""
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    monkeypatch.setenv(MODEL_CALLS_PER_DAY_VARIABLE, "2")
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE model_calls"))
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser"}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        yield client
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE model_calls"))


@needs_test_database
def test_past_the_day_s_cap_a_person_gets_the_template_and_the_reason_and_no_call_is_made(capped, empty_runs):
    before = app.state.assistant
    client = Billing(answer(WORDS), answer(WORDS), answer(WORDS))  # three answers: two for the engineer, one for a colleague
    app.state.assistant = ClaudeAssistant("claude-opus-5-5", client=client)
    try:
        bodies = [capped.post("/v1/laminates/solve", json=homework(), headers={access.HEADER: token(email=EMAIL)}) for _ in range(3)]
        colleague = capped.post("/v1/laminates/solve", json=homework(), headers={access.HEADER: token(email=OTHER)})
    finally:
        app.state.assistant = before
    assert all(body.status_code == 200 for body in bodies + [colleague]), [body.text for body in bodies]
    assert [body.json()["writer"] for body in bodies] == ["anthropic", "anthropic", "template"]
    third = bodies[2].json()
    assert third["reason"] == DAILY_LIMIT_REASON and third["model"] is None and third["prose"]  # the engine's sentences still answer
    assert colleague.json()["writer"] == "anthropic"  # a cap is per person
    assert client.responses == []  # the capped request asked nothing
    with empty_runs.connect() as connection:
        calls = dict(connection.execute(text("SELECT user_email, count(*) FROM model_calls GROUP BY user_email")).all())
        recorded = connection.execute(text("SELECT response->>'reason' FROM runs WHERE user_email = :e ORDER BY created_at"), {"e": EMAIL}).scalars().all()
    assert calls == {EMAIL: 2, OTHER: 1}
    assert recorded == [None, None, DAILY_LIMIT_REASON]  # the run record says why no model wrote, and the view counts it


@needs_test_database
def test_a_request_with_no_email_a_service_token_of_ours_is_not_counted_by_a_person_s_cap(capped, empty_runs):
    before = app.state.assistant
    app.state.assistant = ClaudeAssistant("claude-opus-5-5", client=Billing(*[answer(WORDS) for _ in range(3)]))
    try:
        writers = [capped.post("/v1/laminates/solve", json=homework(), headers={access.HEADER: service_token()}).json()["writer"] for _ in range(3)]
    finally:
        app.state.assistant = before
    assert writers == ["anthropic"] * 3  # the site check has the month's dollars of our own checks instead (ADR-0138 amendment 7)


def _solved(client, **headers) -> str:
    answered = client.post("/v1/laminates/solve", json=homework(), headers=headers)
    assert answered.status_code == 200, answered.text
    return answered.json()["writer"]


@needs_test_database
def test_our_own_checks_stop_at_the_month_s_dollars_on_the_site_itself_and_no_person_does(capped, empty_runs, monkeypatch):
    """Whatever route a check's page calls: every call to the model passes this one place (ADR-0138 amendment 7)."""
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, checks_model_usd_per_month=Decimal("0.05")))
    now = dt.datetime.now(dt.timezone.utc)
    last_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(seconds=1)
    record_model_calls(empty_runs, [_call(answered_at=last_month, cost_usd=Decimal("9"))], actor="test", user_email=None, run_id=None)
    record_model_calls(empty_runs, [_call(answered_at=now, cost_usd=Decimal("9"))], actor="browser", user_email=OTHER, run_id=None)
    record_model_calls(empty_runs, [_call(answered_at=now, cost_usd=Decimal("9"))], actor="check", user_email=None, run_id=None, source="check")
    check, person = {access.HEADER: service_token()}, {access.HEADER: token(email=EMAIL)}
    left = lambda headers: capped.get("/v1/workspace/assistant", headers=headers).headers.get(MODEL_LEFT_HEADER)
    client = Billing(*[answer(WORDS) for _ in range(3)])  # two for the check at $0.03, one for the engineer
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=client))
    assert left(check) == "0.050000"  # neither last month's call, a customer's, nor an answer check's is counted
    assert [_solved(capped, **check) for _ in range(3)] == ["anthropic", "anthropic", "template"]
    assert left(check) == "0.000000"
    assert _solved(capped, **person) == "anthropic" and left(person) is None  # a customer is neither stopped nor told
    assert client.responses == []


@needs_test_database
def test_a_call_with_no_price_counts_on_the_high_side_and_a_sum_that_cannot_be_read_leaves_nothing(capped, empty_runs, monkeypatch):
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, checks_model_usd_per_month=Decimal("0.05")))
    now = dt.datetime.now(dt.timezone.utc)
    record_model_calls(empty_runs, [_call(answered_at=now, cost_usd=None)], actor="test", user_email=None, run_id=None)
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=Billing()))
    check = {access.HEADER: service_token()}
    assert capped.get("/v1/workspace/assistant", headers=check).headers[MODEL_LEFT_HEADER] == "0.010000"

    def unread(*_):
        raise OperationalError("SELECT", {}, Exception("the database is away"))
    monkeypatch.setattr(main, "checks_model_spent", unread)
    assert capped.get("/v1/workspace/assistant", headers=check).headers[MODEL_LEFT_HEADER] == "0.000000"
    assert _solved(capped, **check) == "template"  # nothing asked: the stub has no answer to give


@needs_test_database
def test_a_request_that_asks_for_no_model_gets_none_and_nothing_a_request_says_turns_one_on(capped, empty_runs, monkeypatch):
    client = Billing(answer(WORDS))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=client))
    for who in ({access.HEADER: service_token()}, {access.HEADER: token(email=EMAIL)}):
        assert _solved(capped, **who, **{MODEL_CALLS_HEADER: "off"}) == "template"
    assert len(client.responses) == 1  # nothing was asked
    assert _solved(capped, **{access.HEADER: service_token(), MODEL_CALLS_HEADER: "on"}) == "anthropic"
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant())
    assert _solved(capped, **{access.HEADER: service_token(), MODEL_CALLS_HEADER: "on"}) == "template"


@needs_test_database
def test_our_own_testing_asks_with_the_testing_key_and_a_customer_with_the_site_s(capped, monkeypatch):
    """The site check's service token, and an exam of the product's AI on a person's sign-in, which says so by its actor (ADR-0138
    amendment 8). Nobody else's request touches the testing key, and nothing of theirs is stopped by it."""
    site, testing = Billing(answer(WORDS)), Billing(answer(WORDS), answer(WORDS))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=site))
    monkeypatch.setattr(app.state, "testing_assistant", ClaudeAssistant("claude-opus-5-5", client=testing))
    check, person = {access.HEADER: service_token()}, {access.HEADER: token(email=EMAIL)}
    exam = {**person, "X-Anisotropy-Actor": "test"}
    assert _solved(capped, **check) == "anthropic" and (len(site.responses), len(testing.responses)) == (1, 1)
    assert _solved(capped, **exam) == "anthropic" and (len(site.responses), len(testing.responses)) == (1, 0)
    assert _solved(capped, **person) == "anthropic" and (len(site.responses), len(testing.responses)) == (0, 0)
    key = lambda headers: capped.get("/v1/workspace/assistant", headers=headers).headers.get(MODEL_KEY_HEADER)
    assert (key(check), key(exam), key(person)) == ("testing", "testing", None)
    monkeypatch.setattr(app.state, "testing_assistant", None)  # a deployment with no testing key says so, and asks with its own
    assert (key(check), key(exam), key(person)) == ("site", "site", None)


@needs_test_database
def test_once_the_testing_key_s_own_limit_is_reached_our_checks_ask_no_more_and_a_customer_is_answered(capped, monkeypatch):
    refused = StubClient(error=_limit_refusal())
    site = Billing(answer(WORDS))
    testing = ClaudeAssistant("claude-opus-5-5", client=refused)
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=site))
    monkeypatch.setattr(app.state, "testing_assistant", testing)
    check, person = {access.HEADER: service_token()}, {access.HEADER: token(email=EMAIL)}
    left = lambda: capped.get("/v1/workspace/assistant", headers=check).headers.get(MODEL_LEFT_HEADER)
    assert left() is None  # no month's limit is set here, and the key has not been refused
    assert [_solved(capped, **check) for _ in range(3)] == ["template"] * 3 and len(refused.calls) == 1  # refused once, not asked again
    assert left() == "0.000000"
    assert _solved(capped, **person) == "anthropic"
    testing._limit_refused_at -= LIMIT_REFUSAL_S  # an hour on: asked again, so a limit the founder raised is found
    assert left() is None and _solved(capped, **check) == "template" and len(refused.calls) == 2


def _limit_refusal():
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    message = "You have reached your specified workspace API usage limits. You will regain access on 2027-01-01 at 00:00 UTC."
    return anthropic.BadRequestError(message, response=httpx2.Response(400, request=request), body=None)


def test_only_a_refusal_for_the_spending_limit_counts_as_one():
    limit = ClaudeAssistant("m", client=StubClient(error=_limit_refusal()))
    assert not limit.limit_reached
    limit.read_question({"message": "?"}, {})
    assert limit.limit_reached
    request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
    other = ClaudeAssistant("m", client=StubClient(error=anthropic.BadRequestError("max_tokens: too large", response=httpx2.Response(400, request=request), body=None)))
    other.read_question({"message": "?"}, {})
    assert not other.limit_reached


def test_every_call_to_the_model_a_request_makes_passes_the_one_place_that_limits_it():
    """A route that took the model from the application itself would pass by the caps and the "off" header, as the site check's first
    budget was passed by (ADR-0138 amendment 7), or ask with the customers' key for a test (amendment 8). Only the start of the API, the
    place that picks whose key asks and what tells a check of it may name it, and only the place that limits it, and the page's question
    of whether a model is there, may take what is picked."""
    source = (ROOT / "api" / "src" / "anisotropy_api" / "main.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    named: dict[str, set[str]] = {"assistant": set(), "testing_assistant": set(), "_asks_with": set()}
    for function in (node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))):
        for node in ast.walk(function):
            if isinstance(node, ast.Attribute) and node.attr in named and ast.unparse(node.value).endswith("app.state"):
                named[node.attr].add(function.name)
            elif isinstance(node, ast.Call) and ast.unparse(node.func) == "getattr" and len(node.args) > 1 and ast.unparse(node.args[1]).strip("'") in named:
                named[ast.unparse(node.args[1]).strip("'")].add(function.name)
            elif isinstance(node, ast.Call) and ast.unparse(node.func) == "_asks_with":
                named["_asks_with"].add(function.name)
    assert named == {"assistant": {"lifespan", "_asks_with"},
                     "testing_assistant": {"_batch_assistant", "lifespan", "_asks_with", "_checks_left", "workspace_assistant"},
                     "_asks_with": {"_assistant", "workspace_assistant"}}


@needs_test_database
def test_with_no_cap_set_the_model_is_asked_every_time(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.delenv(MODEL_CALLS_PER_DAY_VARIABLE, raising=False)
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser"}) as client:
        before = app.state.assistant
        app.state.assistant = ClaudeAssistant("claude-opus-5-5", client=Billing(*[answer(WORDS) for _ in range(3)]))
        try:
            writers = [client.post("/v1/laminates/solve", json=homework()).json()["writer"] for _ in range(3)]
        finally:
            app.state.assistant = before
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE model_calls"))
    assert writers == ["anthropic"] * 3


# --------------------------------------------------------------------------------------------- the checked models (ADR-0121 amendment 8)

def test_the_page_is_told_whether_the_model_is_one_the_assistant_check_was_run_with(monkeypatch):
    client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=Billing()), raising=False)
    assert client.get("/v1/workspace/assistant").json()["checked"] is True and "claude-opus-5-5" in CHECKED_MODELS
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-unchecked-0", client=Billing()), raising=False)
    assert client.get("/v1/workspace/assistant").json() == {"proposes": True, "provider": "anthropic", "model": "claude-unchecked-0", "checked": False, "stages": False, "plates_on_model": False, "start_on_model": False, "readings": False, "repair_readings": False}


# --------------------------------------------------------------------------------------------- the guards' weekly view

def _run(connection, endpoint: str, at: dt.datetime, response: dict) -> None:
    connection.execute(text("INSERT INTO runs (id, created_at, actor, endpoint, status, inputs, inputs_sha256, engine_version, api_version, response) "
                            "VALUES (gen_random_uuid(), :at, 'browser', :endpoint, 'solved', '{}', :digest, '0', '0', CAST(:response AS jsonb))"),
                       {"at": at, "endpoint": endpoint, "digest": "0" * 64, "response": json.dumps(response)})


KEPT = {"writer": "anthropic", "model": "claude-opus-5-5", "withheld": False, "reason": None}
SET_ASIDE = {"writer": "template", "model": None, "withheld": True, "reason": "the model's answer said “laminate fails”, against the engine's verdict"}
NO_ANSWER = {"writer": "template", "model": None, "withheld": False, "reason": "the model could not be reached; the template's prose stands"}
CAPPED = {"writer": "template", "model": None, "withheld": False, "reason": DAILY_LIMIT_REASON}
NO_MODEL = {"writer": "template", "model": None, "withheld": False, "reason": None}  # no model set: nothing was asked


@needs_test_database
def test_the_view_counts_each_week_and_route_and_flags_a_jump_in_answers_set_aside(empty_runs):
    monday = dt.datetime(2026, 11, 16, 9, tzinfo=dt.timezone.utc)
    answers = "/v1/workspace/result-answers"
    with empty_runs.begin() as connection:
        for weeks in (1, 2, 3, 4):  # the four weeks before: every answer kept
            for _ in range(2):
                _run(connection, answers, monday - dt.timedelta(weeks=weeks), KEPT)
        for response in (KEPT, SET_ASIDE, SET_ASIDE, NO_ANSWER, CAPPED, NO_MODEL):
            _run(connection, answers, monday, response)
        _run(connection, "/v1/coupon-jobs/3f0c/explain", monday, KEPT)
        _run(connection, "/v1/workspace/proposals", monday, {**KEPT, "dropped": [{"field": "width", "reason": "not_offered"}]})
        _run(connection, "/v1/workspace/result-questions", monday, {**KEPT, "dropped": []})
        _run(connection, "/v1/coupons/check", monday, {"items": []})  # no writer: not the model's
    with empty_runs.connect() as connection:
        rows = connection.execute(text("SELECT feature, asked, kept, set_aside, with_dropped, no_answer, capped, set_aside_pct, usual_set_aside_pct, flag "
                                       "FROM assistant_guards_by_feature WHERE week_of = '2026-11-16' ORDER BY feature")).all()
        first = connection.execute(text("SELECT flag FROM assistant_guards_by_feature WHERE week_of = '2026-10-19'")).scalar_one()
        comment = connection.execute(text("SELECT obj_description('assistant_guards_by_feature'::regclass)")).scalar_one()
    by_feature = {row[0]: tuple(row[1:]) for row in rows}
    assert set(by_feature) == {"explain", "workspace/proposals", "workspace/result-answers", "workspace/result-questions"}
    asked, kept, set_aside, with_dropped, no_answer, capped, pct, usual, flag = by_feature["workspace/result-answers"]
    assert (asked, kept, set_aside, with_dropped, no_answer, capped) == (4, 1, 2, 0, 1, 1)  # the capped one asked no model
    assert (float(pct), float(usual), flag) == (50.0, 0.0, "look: more answers set aside than usual")
    assert by_feature["workspace/proposals"][:4] == (1, 1, 0, 1) and by_feature["workspace/result-questions"][3] == 0
    assert by_feature["explain"][-1] == "no earlier week to compare with" and first == "no earlier week to compare with"
    assert "ADR-0139" in comment


@needs_test_database
def test_a_request_past_the_days_planned_requests_is_counted_capped(empty_runs):
    """A sentence past the day's planned requests (ADR-0144) asked no model, as one past the day's calls: the view counts it capped
    (migration 0017), not as a request the model did not answer."""
    monday = dt.datetime(2026, 11, 16, 9, tzinfo=dt.timezone.utc)
    plans = "/v1/projects/{project_id}/plans"
    with empty_runs.begin() as connection:
        for response in (KEPT, {"writer": "template", "model": None, "withheld": False, "reason": PLAN_LIMIT_REASON}):
            _run(connection, plans, monday, response)
    with empty_runs.connect() as connection:
        row = connection.execute(text("SELECT asked, kept, no_answer, capped FROM assistant_guards_by_feature WHERE feature = 'projects/{project_id}/plans'")).one()
        comment = connection.execute(text("SELECT obj_description('assistant_guards_by_feature'::regclass)")).scalar_one()
    assert tuple(row) == (1, 1, 0, 1) and "ADR-0139" in comment


@needs_test_database
def test_the_migration_adds_the_view_and_takes_it_away(empty_runs):
    config = alembic_config(TEST_URL)
    assert "assistant_guards_by_feature" in inspect(empty_runs).get_view_names()
    command.downgrade(config, "0014")
    assert "assistant_guards_by_feature" not in inspect(empty_runs).get_view_names()
    command.upgrade(config, "head")
    assert "assistant_guards_by_feature" in inspect(empty_runs).get_view_names()
