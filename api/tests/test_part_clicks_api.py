"""The places clicked on a part through its routes (ADR-0253): a message's clicks written into the sentence that is planned and kept, a
click that cannot be told asked back with no model asked, and a request's later stages and changes held to the same places. The
model is a script, the setup's check is the real one."""

from __future__ import annotations

import dataclasses

from anisotropy_api import part_clicks as pc
from anisotropy_api.main import app

from part_check import empty, part_map
from test_orchestrator import listed, stage
from test_part_clicks import E1, E2, PLATE
from test_part_planner import plan, step
from test_part_plans_api import PART_PLANS, needs_test_database, parts_api, scripted  # noqa: F401

LEFT = next(p for p in pc.places(part_map(PLATE)) if p["is"] == "edge" and p["centre_mm"][0] == 0)
RIGHT = next(p for p in pc.places(part_map(PLATE)) if p["is"] == "edge" and p["centre_mm"][0] == 200)
HELD = {"part_map": part_map(PLATE), "setup": empty()}
REQUESTS = "/v1/part-requests"


def pulls(edges: list[str], way: str = "+x") -> dict:
    return plan(step("force", f"Pull edge {RIGHT['id']} of W1 with 2 kN", edges=edges, value="2", unit="kN", direction=way))


@needs_test_database
def test_a_plan_on_the_click_is_kept_and_one_on_any_other_edge_asks(parts_api, monkeypatch):  # noqa: F811
    model = scripted(monkeypatch, pulls(["end-x-high"]))
    sent = {"ask": "Pull this edge with 2 kN", **HELD, "picks": [RIGHT]}
    kept = parts_api.client.post(PART_PLANS, json=sent).json()
    assert (kept["state"], kept["ask"]) == ("proposed", f"Pull edge {RIGHT['id']} of W1 with 2 kN")
    assert kept["steps"][0]["change"]["on"] == [{"wall": "W1", "edge": RIGHT["id"]}] and len(model.asked) == 1
    model = scripted(monkeypatch, pulls(["end-x-low"], "-x"), pulls(["end-x-low"], "-x"))
    asked = parts_api.client.post(PART_PLANS, json=sent).json()
    assert asked["state"] == "question" and asked["question"].startswith("I could not plan this on the place you clicked"), asked
    assert len(model.asked) == 2


@needs_test_database
def test_a_click_that_cannot_be_told_is_asked_with_no_model_asked(parts_api, monkeypatch):  # noqa: F811
    model = scripted(monkeypatch)
    for picks, says in (([], "Which edge do you mean"), ([E1, E2], "Which do you mean by"), ([{**E1, "size": 81.0}], "The part changed since you clicked")):
        body = parts_api.client.post(PART_PLANS, json={"ask": "Pull this edge with 2 kN", **HELD, "picks": picks}).json()
        assert body["state"] == "question" and says in body["question"] and body["question"].endswith(pc.CLICK_AGAIN), body
        assert body["ask"] == "Pull this edge with 2 kN" and body["writer"] == "template"
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    body = parts_api.client.post(REQUESTS, json={"ask": "Pull this edge with 2 kN", **HELD, "picks": [E1, E2]}).json()
    assert body["state"] == "question" and "Which do you mean" in body["question"] and body["stages"] == []
    assert not model.asked
    assert parts_api.client.post(PART_PLANS, json={"ask": "x", **HELD, "picks": [{**E1, "id": "H1"}]}).status_code == 422


@needs_test_database
def test_a_requests_stages_and_changes_stay_on_the_clicks(parts_api, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    hold = f"Clamp edge {LEFT['id']} of W1"
    pull = f"pull edge {RIGHT['id']} of W1 with 2 kN"
    whole = f"{hold} and {pull}"
    both = plan(step("hold", hold, edges=["end-x-low"], holds="clamped"), step("force", pull, edges=["end-x-high"], value="2", unit="kN", direction="+x"))
    more = plan(step("hold", hold, edges=["end-x-low"], holds="clamped"),
                step("force", f"pull edge {RIGHT['id']} of W1 with 3 kN", edges=["end-x-high"], value="3", unit="kN", direction="+x"))
    model = scripted(monkeypatch, listed(stage(["fea"], "Hold one edge and pull the other", [whole])), both, more)
    sent = {**HELD, "picks": [LEFT, RIGHT]}
    asked = parts_api.client.post(REQUESTS, json={"ask": "Clamp this edge and pull this one with 2 kN", **sent})
    assert asked.status_code == 200 and asked.json()["ask"] == whole and asked.json()["state"] == "staged", asked.text
    rid = asked.json()["id"]
    moved = parts_api.client.post(f"{REQUESTS}/{rid}/advance", json=sent)
    assert moved.status_code == 200 and moved.json()["stages"][0]["plan"]["state"] == "proposed", moved.text
    assert '"clicked"' in model.asked[1]["messages"][0]["content"]
    changed = parts_api.client.post(f"{REQUESTS}/{rid}/stages/1/change", json={**sent, "change": "pull this edge with 3 kN", "picks": [LEFT, RIGHT, RIGHT]})
    assert changed.status_code == 200, changed.text
    one = changed.json()["stages"][0]
    assert one["words"][-1] == f"pull edge {RIGHT['id']} of W1 with 3 kN", "the place clicked again is what the change points at"
    assert [s["change"]["on"][0]["edge"] for s in one["plan"]["steps"]] == [LEFT["id"], RIGHT["id"]]
