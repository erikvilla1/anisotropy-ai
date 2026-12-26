"""The made-up people of a set of problems solved at once (ADR-0241): our one service token names which of them a request is for; nobody
else can. Each has records, a running job and coupons of their own, and together they spend a day's dollars on the testing key alone."""

import dataclasses
import datetime as dt
from decimal import Decimal
from types import SimpleNamespace

import pytest

from anisotropy_api import access
from anisotropy_api.access import BATCH_DOMAIN, BATCH_HEADER, is_batch_person
from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.coupon_jobs import CouponJobs
from anisotropy_api.main import MODEL_CALLS_HEADER, app
from anisotropy_api.records import batch_model_spent, checks_model_spent, record_model_calls
from access_tokens import EMAIL, service_token, token
from conftest import needs_test_database
from test_access import behind_access  # noqa: F401  the API behind Access, the team's keys stood in for
from test_assistant_guards import WORDS, _solved, capped  # noqa: F401
from test_laminate_problems import homework
from test_model_costs import Billing, _call, answer


def named(person: str, credential: str | None = None) -> dict[str, str]:
    return {access.HEADER: credential or service_token(), "X-Anisotropy-Actor": "test", BATCH_HEADER: person}


def seen_by(client, monkeypatch, headers) -> tuple[int, str | None]:
    """The status of a request, and the address its handler had."""
    from anisotropy_api import main

    seen: list[str | None] = []
    monkeypatch.setattr(main, "_assistant", lambda request, actor: seen.append(request.state.user_email) or main.TemplateAssistant())
    status = client.post("/v1/laminates/solve", json=homework(), headers=headers).status_code
    return status, seen[0] if seen else None


def test_only_our_service_token_may_name_a_made_up_person(behind_access, monkeypatch):  # noqa: F811
    assert seen_by(behind_access, monkeypatch, named("run7-03")) == (200, "run7-03" + BATCH_DOMAIN)
    assert seen_by(behind_access, monkeypatch, named("run7-03", token(email=EMAIL))) == (200, EMAIL), "a signed-in person stays who they are"
    assert seen_by(behind_access, monkeypatch, {access.HEADER: service_token(), "X-Anisotropy-Actor": "test"}) == (200, None)
    assert seen_by(behind_access, monkeypatch, named("run7-03", token(email="run7-03" + BATCH_DOMAIN)))[0] == 401


@pytest.mark.parametrize("person", ["", "someone@example.com", "run7", "Run7-03", "run7-3", "run7-03 ", "a" * 25 + "-03", "run7-0003"])
def test_a_name_that_is_not_a_run_and_a_number_is_refused(behind_access, monkeypatch, person):  # noqa: F811
    status, _ = seen_by(behind_access, monkeypatch, named(person))
    assert status == (200 if person.strip() != person else 400)


def test_a_set_says_how_many_solvers_to_wake_and_nobody_else_is_heard(behind_access, monkeypatch):  # noqa: F811
    """ADR-0241 amendment 2: of many jobs filed at once the later ones waited over a minute for a sleeping solver, so a set wakes its
    solvers before its first problem. The number is a set's alone: a customer's page wakes one solver, whatever it sends."""
    server = lambda role: SimpleNamespace(role=role, shut_down=lambda: 0)  # all the wake-up reads of the jobs, and what the shutdown calls
    monkeypatch.setattr(app.state, "coupon_jobs", server("queue"), raising=False)
    woken = lambda query, headers: behind_access.post("/v1/wake" + query, headers=headers)
    header = lambda query, headers: woken(query, headers).headers["X-Anisotropy-Wake"]
    assert header("?solvers=20", named("run7-00")) == "20" and header("", named("run7-00")) == "1"
    assert header("?solvers=20", {access.HEADER: token(email=EMAIL)}) == "1", "a signed-in person's number is not heard"
    assert header("?solvers=20", {access.HEADER: service_token()}) == "1", "nor our own checks' without a set's person"
    assert woken("?solvers=0", named("run7-00")).status_code == 422 and woken("?solvers=many", named("run7-00")).status_code == 422
    monkeypatch.setattr(app.state, "coupon_jobs", server("solver"))
    alone = woken("?solvers=20", named("run7-00"))
    assert alone.json() == {"waking": False} and "X-Anisotropy-Wake" not in alone.headers, "a server that runs its own jobs wakes none"


def test_a_made_up_person_s_solves_are_never_taken_from_another_s(tmp_path):
    jobs = CouponJobs(None, lambda *args, **kwargs: None, local_root=tmp_path, reuse=True)
    assert jobs._solve_key("someone@example.com", lambda: "key") == "key"
    assert jobs._solve_key("run7-03" + BATCH_DOMAIN, lambda: "key") is None
    assert is_batch_person("run7-03" + BATCH_DOMAIN) and not is_batch_person(None) and not is_batch_person("a@batch.invalid.example")


@needs_test_database
def test_a_set_spends_the_day_s_dollars_together_on_the_testing_key_and_then_has_no_model(capped, empty_runs, monkeypatch):  # noqa: F811
    now = dt.datetime.now(dt.timezone.utc)
    yesterday = now.replace(hour=0, minute=0, second=0, microsecond=0) - dt.timedelta(seconds=1)
    record_model_calls(empty_runs, [_call(answered_at=yesterday, cost_usd=Decimal("9"))], actor="test", user_email="run6-01" + BATCH_DOMAIN, run_id=None)
    record_model_calls(empty_runs, [_call(answered_at=now, cost_usd=Decimal("9"))], actor="test", user_email=None, run_id=None)
    site, testing = Billing(), Billing(*[answer(WORDS) for _ in range(2)])  # $0.03 a call; the site's own key has no answer to give
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=site))
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, batch_model_usd_per_day=Decimal("0.05")))
    monkeypatch.setattr(app.state, "testing_assistant", None, raising=False)
    assert _solved(capped, **named("run7-01")) == "template", "with no testing key a set asks no model, never the customers' key"
    monkeypatch.setattr(app.state, "testing_assistant", ClaudeAssistant("claude-opus-5-5", client=testing), raising=False)
    assert [_solved(capped, **named(f"run7-{n:02d}")) for n in (1, 2, 3)] == ["anthropic", "anthropic", "template"]
    assert testing.responses == []
    midnight = now.replace(hour=0, minute=0, second=0, microsecond=0)
    assert batch_model_spent(empty_runs, midnight, Decimal("0.04")) == Decimal("0.06")
    assert checks_model_spent(empty_runs, midnight, Decimal("0.04")) == 9, "our checks' own dollars are counted apart"


@needs_test_database
def test_a_set_with_no_dollars_set_asks_no_model(capped, empty_runs, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.state, "testing_assistant", ClaudeAssistant("claude-opus-5-5", client=Billing()), raising=False)
    assert _solved(capped, **named("run7-01")) == "template"


@needs_test_database
def test_a_set_asks_no_model_once_the_testing_key_s_own_limit_is_reached(capped, empty_runs, monkeypatch):  # noqa: F811
    class Refused(ClaudeAssistant):
        limit_reached = True

    testing = Refused("claude-opus-5-5", client=Billing(answer(WORDS)))  # an answer it would give, were it asked
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, batch_model_usd_per_day=Decimal("1")))
    monkeypatch.setattr(app.state, "testing_assistant", testing, raising=False)
    assert _solved(capped, **named("run7-01")) == "template"


@needs_test_database
def test_the_page_of_a_set_is_told_what_answers_it_and_a_customer_s_page_as_before(capped, empty_runs, monkeypatch):  # noqa: F811
    """With a set's AI off the page must work as on a site with no model: told a model reads, it sent a coupon's sentence to be read
    by one that was not asked and showed "Your message was not read" (the first set on the live site, 2026-12-26)."""
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=Billing()))
    monkeypatch.setattr(app.state, "testing_assistant", ClaudeAssistant("claude-opus-5-5", client=Billing()), raising=False)
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, batch_model_usd_per_day=Decimal("1")))
    told = lambda **headers: capped.get("/v1/workspace/assistant", headers=headers).json()["proposes"]
    off = {MODEL_CALLS_HEADER: "off"}
    assert told(**named("run7-01")) is True and told(**named("run7-01"), **off) is False
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, batch_model_usd_per_day=Decimal("0")))
    assert told(**named("run7-01")) is False, "no dollars for sets: the template answers, and the page is told so"
    person, check = {access.HEADER: token(email=EMAIL)}, {access.HEADER: service_token()}
    assert told(**person, **off) is True and told(**check, **off) is True, "for everyone else the answer is the site's, as before"
