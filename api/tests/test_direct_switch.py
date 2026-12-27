"""The switch of the direct answers (ADR-0248): off unless a deployment says so, and refused where nothing could be asked or counted."""

import dataclasses

import pytest

from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.settings import (ASSISTANT_MODEL_VARIABLE, ASSISTANT_PROVIDER_VARIABLE, DATABASE_VARIABLE, DIRECT_ANSWERS_VARIABLE,
                                     RECORDING_VARIABLE, load_settings)

RECORDS = {RECORDING_VARIABLE: "on", DATABASE_VARIABLE: "postgresql://u:p@localhost/x"}
MODEL = {ASSISTANT_PROVIDER_VARIABLE: "anthropic", ASSISTANT_MODEL_VARIABLE: "claude-opus-5-5", "ANTHROPIC_API_KEY": "none"}


@pytest.mark.parametrize("word, on", [(None, False), ("", False), ("off", False), ("on", True), (" On ", True)])
def test_it_is_off_unless_the_deployment_says_on(word, on):
    assert load_settings({**RECORDS, **MODEL, **({} if word is None else {DIRECT_ANSWERS_VARIABLE: word})}).direct_answers is on


@pytest.mark.parametrize("environ, why", [
    ({**RECORDS, **MODEL, DIRECT_ANSWERS_VARIABLE: "yes"}, "must be 'on' or 'off'"),
    ({**RECORDS, DIRECT_ANSWERS_VARIABLE: "on"}, ASSISTANT_PROVIDER_VARIABLE),
    ({**MODEL, RECORDING_VARIABLE: "off", DIRECT_ANSWERS_VARIABLE: "on"}, "run records on"),
])
def test_it_is_refused_at_startup_where_it_could_not_work(environ, why):
    with pytest.raises(RuntimeError, match=why):
        load_settings(environ)


def test_the_page_is_told_only_where_the_switch_is_on_and_a_model_takes_turns(monkeypatch):
    from fastapi.testclient import TestClient

    from anisotropy_api.main import app
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    with TestClient(app) as client:
        told = lambda: client.get("/v1/workspace/assistant").json()["direct_answers"]  # noqa: E731
        monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=object()))
        assert told() is False, "no switch"
        monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, direct_answers=True))
        assert told() is True
        monkeypatch.setattr(app.state, "assistant", None)
        assert told() is False, "no model to ask"
