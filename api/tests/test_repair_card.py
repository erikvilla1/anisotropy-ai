"""A whole repair message as a card that is confirmed (ADR-0254 amendment 1): what the card holds, what confirming works by code, the switch that is off
until it is turned on, and the routes. The messages are the reader's own, made up (`repair_readings`); no model is asked."""

from __future__ import annotations

import dataclasses

import pytest

from anisotropy_api import repair_card, repair_reader
from anisotropy_api.main import app
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE, REPAIR_READINGS_VARIABLE, load_settings
from conftest import needs_test_database
from repair_readings import FLUSH, ON_TOP, SCARF, WHOLE, flush, on_top, reading, scarf, whole
from test_planner import planning, scripted  # noqa: F401  (the fixture)
from test_planner_kinds import contract

READINGS = "/v1/workspace/repair-readings"


def shown(raw: dict, message: str, **choices) -> dict:
    return repair_card.card(repair_reader.judge(raw, message, choices, last=True)[0], choices)


def test_a_card_lists_all_that_is_open_in_one_go_and_waits():
    card = shown(on_top(), ON_TOP)
    assert card["ready"] is False and card["drawing"] is None and card["repair"] == "external"
    assert len(card["needs"]) >= 2, "every missing thing at once, not the first alone"
    assert {need["field"] for need in card["needs"]} <= set(card["fields"])
    assert [need["words"] for need in card["needs"]] == repair_reader.to_settle(repair_reader.judge(on_top(), ON_TOP, last=True)[0])


@pytest.mark.parametrize("raw,message,kind,drawn", [(whole, WHOLE, "external", "repair"), (flush, FLUSH, "flush", "repair"), (scarf, SCARF, "scarf", "scarf")])
def test_a_whole_message_is_drawn_and_confirmed_with_every_question_answered_in_order(raw, message, kind, drawn):
    read = repair_reader.judge(raw(), message, last=True)[0]
    card = repair_card.card(read)
    assert card["ready"] and card["needs"] == card["cannot"] == [] and card["repair"] == kind and list(card["drawing"]) == [drawn]
    done = repair_card.confirmed(read)
    assert (done["page"], done["kind"]) == (drawn, kind) and done["table"]
    assert [one["quote"] for one in done["answers"]] == [one["quote"] for one in raw()["asks"]]
    assert all(one["words"] for one in done["answers"]) and len(card["answers"]) == len(raw()["asks"])
    assert ("upper estimate" in done["caution"]) == (kind == "scarf") and done["caution"]
    read["setup"]["not_used"] = ["12 bolts nearby"]
    assert repair_card.confirmed(read)["not_used"] == ["12 bolts nearby"]  # the card is gone after the yes, so the answers say it


def test_a_load_the_repair_is_not_worked_for_is_said_and_never_confirmed():
    bent = whole()
    bent["sense"] = {"is": "bending", "quote": "The pull"}
    card = shown(bent, WHOLE)
    assert card["ready"] is False and "bending" in card["cannot"][0] and card["drawing"] is None


def test_the_switch_is_off_unless_it_says_on_and_needs_the_records():
    kept = {RECORDING_VARIABLE: "on", DATABASE_VARIABLE: "postgresql://nobody@localhost/none"}
    assert load_settings(kept).repair_readings is False and load_settings({**kept, REPAIR_READINGS_VARIABLE: "off"}).repair_readings is False
    assert load_settings({**kept, REPAIR_READINGS_VARIABLE: " On "}).repair_readings is True
    with pytest.raises(RuntimeError, match="'on' or 'off'"):
        load_settings({**kept, REPAIR_READINGS_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match="run records"):
        load_settings({RECORDING_VARIABLE: "off", REPAIR_READINGS_VARIABLE: "on"})


@pytest.fixture()
def switched_on(planning, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, repair_readings=True))
    return planning


@needs_test_database
def test_with_the_switch_off_nothing_is_read_and_the_page_is_told(planning, monkeypatch):  # noqa: F811
    model = scripted(monkeypatch, whole())
    assert planning.client.get("/v1/workspace/assistant").json()["repair_readings"] is False
    assert planning.client.post(READINGS, json={"statement": WHOLE}).status_code == 404 and model.asked == []


@needs_test_database
@pytest.mark.parametrize("raw,message,name", [(whole, WHOLE, "on-top"), (scarf, SCARF, "scarf")])
def test_a_message_is_read_once_confirmed_once_and_answered_by_code(switched_on, monkeypatch, raw, message, name):
    client, model = switched_on.client, scripted(monkeypatch, raw())
    assert client.get("/v1/workspace/assistant").json()["repair_readings"] is True
    body = client.post(READINGS, json={"statement": message}).json()
    assert body["state"] == "proposed" and body["card"]["ready"] is True and "raw" not in body["card"]
    contract(f"repair-reading-{name}.json", body)
    done = client.post(f"{READINGS}/{body['id']}/confirm", json={}).json()
    contract(f"repair-reading-{name}-confirmed.json", done)
    again = client.post(f"{READINGS}/{body['id']}/confirm", json={}).json()
    assert {**again, "run_id": None} == {**done, "run_id": None} and len(model.asked) == 1
    assert client.post(f"{READINGS}/{body['id']}/choices", json={"choices": {"sense": "compression"}}).status_code == 409
    assert client.post(f"/v1/workspace/readings/{body['id']}/confirm", json={}).status_code == 404, "a repair's reading is no plate's"


@needs_test_database
def test_an_open_reading_is_not_confirmed_a_pick_is_taken_by_code_and_added_words_are_read_with_it(switched_on, monkeypatch):
    client, model = switched_on.client, scripted(monkeypatch, on_top(), on_top(), on_top())
    body = client.post(READINGS, json={"statement": ON_TOP}).json()
    contract("repair-reading-open.json", body)
    refused = client.post(f"{READINGS}/{body['id']}/confirm", json={})
    assert refused.status_code == 422 and all(need["words"] in refused.json()["detail"] for need in body["card"]["needs"])
    picked = client.post(f"{READINGS}/{body['id']}/choices", json={"choices": {"sense": "compression"}}).json()
    assert picked["card"]["choices"] == {"sense": "compression"} and len(model.asked) == 1
    client.post(READINGS, json={"statement": ON_TOP, "added": ["the shear modulus of the glue is 700 MPa"]})
    assert "The engineer adds: the shear modulus of the glue is 700 MPa" in str(model.asked[1]["messages"])


@needs_test_database
def test_a_message_of_something_else_is_refused_and_the_page_goes_on(switched_on, monkeypatch):
    scripted(monkeypatch, reading(about="other"))
    body = switched_on.client.post(READINGS, json={"statement": "Design a bracket for 3 kN"}).json()
    assert body["state"] == "refused" and body["card"] is None


def test_a_change_that_moves_nothing_is_said_to_and_one_that_does_is_not():
    longer_steps = repair_card.confirmed(repair_reader.judge(whole(), WHOLE, last=True)[0])["answers"][3]
    steeper = repair_card.confirmed(repair_reader.judge(scarf(), SCARF, last=True)[0])["answers"][2]
    assert longer_steps["words"].endswith("the same as without the change.") and "the same as" not in steeper["words"]
