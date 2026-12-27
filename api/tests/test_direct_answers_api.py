"""The direct route as the page asks it (ADR-0248), with a stand-in client: no model is asked and nothing is spent."""

import dataclasses

import pytest

from anisotropy_engine.joint import Joint, joint_report
from anisotropy_api import main
from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.direct_rows import results_of
from anisotropy_api.main import DIRECT_ANSWERS, JOINT_PLANS, RUN_ID_HEADER, app
from conftest import needs_test_database
from test_direct import BOND, BONDED, MANY, PEAK, PEAK_ASK, RIVET, RIVETED, stated
from test_direct_loop import Client, call, reply, solve
from test_joint_planner import joints_api  # noqa: F401
from test_planner import calls
from test_planner_kinds import contract, run_of

pytestmark = needs_test_database
NOTHING = {"text": None, "working": [], "assumptions": [], "asks": [], "joint": None, "bolted": None}


@pytest.fixture
def direct(joints_api, monkeypatch):  # noqa: F811
    """The page's API with the switch on; `direct(*turns)` sets what the model answers, turn by turn."""
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, direct_answers=True))

    def scripted(*turns, **how) -> Client:
        model = Client(*turns, **how)
        monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=model))
        return model

    scripted.client, scripted.engine = joints_api.client, joints_api.engine
    return scripted


def ask(client, message: str = BOND.format(ask="")):
    asked = client.post(DIRECT_ANSWERS, json={"ask": message})
    assert asked.status_code == 200, asked.text
    return asked


def solve_bolted(text: str = RIVETED):
    return call("solve", kind="bolted_joint", stated=[{**one, "unit": one["unit"] or ""} for one in stated(text)])


def count(factor: str = "1.5"):
    return call("step", name="count", given=[{"input": "needed", "value": "7000 lb"}, {"input": "each", "value": "s1.least_per_bolt"}, {"input": "factor", "value": factor}])


def test_a_question_is_answered_with_its_joint_and_its_record_says_how(direct):
    direct([solve()], [reply(PEAK_ASK)])
    asked = ask(direct.client)
    body = asked.json()
    contract("direct-bonded.json", body)
    assert body["answered"] and f"{PEAK:.4g} MPa" in body["text"] and body["working"] and body["assumptions"] and body["asks"] == [] and body["bolted"] is None
    assert "reason" not in body and "trace" not in body, "what the page has no use for stays in the record"
    record = run_of(direct.engine, asked.headers[RUN_ID_HEADER])
    assert record.endpoint == DIRECT_ANSWERS and record.inputs == {"ask": BOND.format(ask="")} and record.response["text"] == body["text"]
    assert [one["name"] for one in record.response["trace"]["tools"]] == ["solve", "reply"] and "peak_shear" in record.response["trace"]["tools"][0]["gave"]
    assert record.response["trace"]["words"] and float(record.response["trace"]["cost_usd"]) > 0 and (record.llm_provider,) == ("anthropic",)
    assert len(calls(direct.engine)) == 2, "every billed turn is a row"
    # the joint it hands over is the one that was solved
    held = results_of("bonded_joint", joint_report(Joint(body["joint"])), "s1")
    assert next(row.value for row in held.rows if row.id == "s1.peak_shear") == pytest.approx(PEAK, rel=1e-6)


def test_a_factor_the_solver_did_not_take_keeps_the_joint_from_the_next_question(direct):
    direct([solve_bolted()], [count()], [reply({"quote": MANY, "rows": ["s2.count", "s1.least_by"]})])
    body = ask(direct.client, RIVET).json()
    contract("direct-rivets.json", body)
    assert body["answered"] and "with the factor of 1.5 counted" in body["text"] and body["bolted"] is None and body["joint"] is None


def test_a_missing_value_is_asked_for_and_no_joint_is_handed_over(direct):
    message = BOND.format(ask="").replace("; aluminium E = 70 GPa", "")
    without = "; ".join(one for one in BONDED.split("; ") if "modulus 70" not in one)
    direct([solve(without)], [reply({**PEAK_ASK, "rows": [], "needs": "s1"})])
    body = ask(direct.client, message).json()
    contract("direct-asks.json", body)
    assert body["answered"] and len(body["asks"]) == 1 and body["joint"] is None and "Still needed" in body["text"]


@pytest.mark.parametrize("turns, how, why", [
    ([[solve()], [reply({**PEAK_ASK, "rows": [], "cannot": "it takes a fatigue curve of the adhesive"})]], {}, "nothing in it is worked"),
    ([[solve()]], {"stop": "max_tokens"}, "ended early"),
    ([[solve()]], {}, "cost limit"),
])
def test_where_there_is_no_answer_the_page_is_told_only_that(direct, turns, how, why):
    direct(*turns, **how)
    asked = ask(direct.client)
    body = asked.json()
    assert body["answered"] is False and body | NOTHING == body and why not in asked.text
    trace = run_of(direct.engine, asked.headers[RUN_ID_HEADER]).response["trace"]
    assert why in trace["reason"] and float(trace["cost_usd"]) > 0 and calls(direct.engine), "what was billed is written down all the same"


def test_an_error_after_a_billed_turn_is_no_answer_and_the_turn_is_kept(direct, monkeypatch):
    model = direct([solve()], [reply(PEAK_ASK)])
    monkeypatch.setattr("anisotropy_api.direct_loop._run", lambda *given: 1 / 0)
    asked = ask(direct.client)
    assert asked.json()["answered"] is False and "division" not in asked.text and len(model.sent) == len(calls(direct.engine)) == 1
    assert "ZeroDivisionError" in run_of(direct.engine, asked.headers[RUN_ID_HEADER]).response["trace"]["reason"]


def test_an_answered_question_counts_among_the_days_requests_and_one_not_answered_does_not(direct, monkeypatch):
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=2))
    direct([solve()], stop="max_tokens")
    assert ask(direct.client).json()["requests_left"] == 2
    for left in (1, 0):
        direct([solve()], [reply(PEAK_ASK)])
        assert ask(direct.client).json()["requests_left"] == left
    model = direct([solve()], [reply(PEAK_ASK)])
    assert ask(direct.client).json()["answered"] is False and model.sent == []
    planned = direct.client.post(JOINT_PLANS, json={"ask": "a joint", "joint": {}}).json()
    assert planned["state"] == "capped" and model.sent == [], "the plan that follows says the day's requests are used"


def test_with_the_switch_off_nothing_is_asked(direct, monkeypatch):
    model = direct([solve()], [reply(PEAK_ASK)])
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, direct_answers=False))
    monkeypatch.setattr(main, "directly_answered_since", lambda *given: pytest.fail("counted with the switch off"))
    assert ask(direct.client).json()["answered"] is False and model.sent == [] and calls(direct.engine) == []
