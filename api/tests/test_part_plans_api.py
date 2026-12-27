"""A part's plans through the API (ADR-0171): POST /v1/part-plans plans an engineer's sentence on a part read from a STEP file, with its
part map and setup in the request; GET reads the plan; /approve makes its changes on a copy of the setup and answers the setup and its
check, once; /steps/{n} takes the solve's report with the part-solve job the page started, and the answers'. A scripted client plays the
model, as api/tests/test_planner.py does, and the setup's own check runs behind the route's LiveSolver in a process of its own
(`part_check.STAND_IN`): nothing here calls a model or a solver. The contract with the page is `tests/fixtures/planner/part-plan-*.json`
and `part-approve*.json`, written from these answers with ANISOTROPY_WRITE_PLANNER_FIXTURES=1, the model's name in them a placeholder."""

from __future__ import annotations

import dataclasses
import json
import os
import sys
import uuid
from types import SimpleNamespace

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

import datetime as dt

from anisotropy_api import access, part_services
from anisotropy_api.coupon_jobs import PART_DAMAGE, PART_DESIGN, PART_REPAIR, PART_SOLVE, Job
from anisotropy_api import part_planner as pp
from anisotropy_api.assistant import TemplateAssistant
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import PART_PLANS, RUN_ID_HEADER, SETUP_BUSY, app
from anisotropy_api.records import STALE_PART
from anisotropy_api.schemas import PART_SETUP_LIMIT_BYTES
from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, token
from conftest import TEST_URL, alembic_config, needs_test_database, instructions
from part_check import PAGES, empty, page_setup, part_map, seen, stand_in
from test_part_planner import (COUPON_ASK, COUPON_PLAN, DESIGN_ARGS, DESIGN_ASK, MATERIAL_ASK, MATERIAL_PLAN, PANEL_ASK, PANEL_PLAN, REPAIR_ASK, REPAIR_BASIS, REPAIR_VALUES, REPAIRED, VERDICT,
                               WING_ASK, WING_NAMES, WING_PLAN, WING_REPAIR_ASK, plan, repair_not_yet, step)
from test_planner import calls, has_keys, scripted
from test_planner_kinds import FIXTURES, WRITE, close, fixed, run_of

MODEL = "the-model"  # the contract names no model: the page shows whichever the server names


@pytest.fixture
def parts_api(empty_runs, monkeypatch, tmp_path):
    """The API behind Cloudflare Access with run records on, the setup's own check behind its LiveSolver, and no model until a test
    scripts one."""
    import anisotropy_api.main as main_module
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    script, seen_file = stand_in(tmp_path)
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser", access.HEADER: token()}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        live = LiveSolver([sys.executable, str(script)], tmp_path / "live", 0, timeout_s=60.0, wait_s=60.0)
        monkeypatch.setattr(app.state, "live", live, raising=False)
        monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
        yield SimpleNamespace(client=client, engine=empty_runs, seen=seen_file, main=main_module)
        live.close()


def solve_job(state: str = "done", email: str = EMAIL, kind: str = PART_SOLVE) -> str:
    """A part's solve as the page would have started it (`POST /v1/part-solves`), or its layup design (`POST /v1/part-designs`),
    registered with the API's jobs in the state given: the plan's solve or design is reported with its id."""
    job = Job(uuid.uuid4(), "browser", {"kind": kind}, None, dt.datetime.now(dt.timezone.utc), state=state, user_email=email,
              snapshot={"stage": None, "done": [], "stages": [], "outputs": {}, "coupon": None, "attempt": None, "log_tail": [], "message": None})
    app.state.coupon_jobs.jobs[job.id] = job
    return str(job.id)


def contract(name: str, body: dict) -> dict:
    """The contract's file for this answer, as `test_planner_kinds.contract` keeps one, with the model's name a placeholder."""
    ours = fixed(body)
    if ours.get("model") is not None:
        ours["model"] = MODEL
    if isinstance(ours.get("plan"), dict) and ours["plan"].get("model") is not None:
        ours["plan"]["model"] = MODEL
    path = FIXTURES / name
    if os.environ.get(WRITE) == "1":
        path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert path.exists(), f"no {name}: run these tests with {WRITE}=1"
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert close(ours, kept), f"{name} is not this answer: if the change is meant, run these tests with {WRITE}=1"
    return kept


def asked(client, ask: str = WING_ASK, name: str = "product-wing", setup: dict | None = None, **headers):
    answer = client.post(PART_PLANS, json={"ask": ask, "part_map": part_map(name), "setup": empty() if setup is None else setup},
                         headers=headers)
    assert answer.status_code == 200, answer.text
    return answer


def approve(client, body: dict, name: str = "product-wing", setup: dict | None = None):
    return client.post(f"{PART_PLANS}/{body['id']}/approve",
                       json={"part_map": part_map(name), "setup": empty() if setup is None else setup, "base": body["base"]})


@needs_test_database
def test_the_wing_sentence_end_to_end(parts_api, monkeypatch):
    model = scripted(monkeypatch, WING_PLAN)
    client = parts_api.client
    answer = asked(client)
    body = answer.json()
    kept = contract("part-plan-proposed.json", body)
    has_keys(body, kept)
    assert (body["state"], body["kind"], body["project"], body["ask"], body["writer"]) == ("proposed", "part", None, WING_ASK, "anthropic")
    assert body["model"] and body["base"] == pp.part_digest(part_map("product-wing"), empty()) and body["requests_left"] == 29
    assert body["run_id"] == answer.headers[RUN_ID_HEADER]
    assert [(s["n"], s["tool"]) for s in body["steps"]] == [(1, "layup"), (2, "hold"), (3, "pressure"), (4, "check"), (5, "solve")]
    assert body["done"] == [s["line"] for s in body["steps"][:3]]
    [request] = model.asked
    assert instructions(request) == pp.SPECIALIST.instructions
    assert request["output_config"]["format"]["schema"] == pp.part_schema(pp.read_offer(part_map("product-wing"), empty()))
    shown = request["messages"][0]["content"].lower()
    assert [name for name in WING_NAMES if name.lower() in shown] == ["Lower skin"], "only the name the sentence writes"
    assert EMAIL not in shown
    checks = seen(parts_api.seen)
    assert len(checks) == 2, "the map and setup as given, then the setup the plan makes"
    assert all(c["part_map"]["name"] is None and all(w["name"] is None for w in c["part_map"]["walls"]) for c in checks), "R-11"
    assert checks[0]["setup"] == empty() and [r["id"] for r in checks[1]["setup"]["regions"]] == ["R1", "R2"]
    record = run_of(parts_api.engine, body["run_id"])
    assert (record.endpoint, record.llm_provider) == (PART_PLANS, "anthropic")
    data = json.dumps({"part_map": part_map("product-wing"), "setup": empty()}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    assert record.inputs["ask"] == WING_ASK and record.inputs["bytes"] == len(data) and set(record.inputs) == {"ask", "bytes", "sha256"}
    assert "upper skin" not in json.dumps(record.inputs).lower() + json.dumps(record.response).lower()
    assert len(calls(parts_api.engine)) == 1
    assert client.get(f"{PART_PLANS}/{body['id']}").json()["steps"] == body["steps"]

    approved = approve(client, body)
    assert approved.status_code == 200, approved.text
    done = approved.json()
    kept = contract("part-approve.json", done)
    has_keys(done, kept)
    has_keys(done["plan"], kept["plan"])
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "done", "planned"] and done["plan"]["state"] == "running"
    assert [r["id"] for r in done["setup"]["regions"]] == ["R1", "R2"] and [s["id"] for s in done["setup"]["supports"]] == ["S1"]
    assert done["setup"]["loads"] == [{"id": "L1", "is": "pressure", "on": ["W2"], "pressure_kPa": 0.5, "pushes_on": "side_a"}]
    assert done["check"]["state"] == "ready" and done["check"]["check"]["state"] == "ready"
    assert done["run_id"] == approved.headers[RUN_ID_HEADER]
    record = run_of(parts_api.engine, done["run_id"])
    assert record.endpoint == PART_PLANS + "/{plan_id}/approve" and set(record.inputs) == {"base", "bytes", "sha256"}
    assert record.response["check"] == {"state": "ready", "problems": 0, "regions": 2, "walls": 9} and "setup" not in record.response
    assert approve(client, body).status_code == 409, "approved once"

    job = solve_job()
    solved = client.post(f"{PART_PLANS}/{body['id']}/steps/5", json={"state": "done", "job": job})
    assert solved.status_code == 200, solved.text
    assert (solved.json()["state"], solved.json()["job"]) == ("done", job)
    assert client.get(f"{PART_PLANS}/{body['id']}").json()["job"] == job


@needs_test_database
def test_a_panel_plan_with_an_answer_is_reported_by_the_page_step_by_step(parts_api, monkeypatch):
    ask = PANEL_ASK + " and tell me which wall has the lowest strength ratio"
    scripted(monkeypatch, plan(*PANEL_PLAN["steps"], step("answer", "tell me which wall has the lowest strength ratio",
                                                          question="Which wall has the lowest strength ratio?")))
    client = parts_api.client
    body = asked(client, ask, "skin-panel-surface").json()
    contract("part-plan-answered.json", body)
    assert body["state"] == "proposed", body["reason"]
    plan_id = body["id"]
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": str(uuid.uuid4())}).status_code == 409, "not approved"
    done = contract("part-approve-answered.json", approve(client, body, "skin-panel-surface").json())
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "done", "planned", "planned"]
    job = solve_job("running")
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done"}).status_code == 422, "the solve names its job"
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/6", json={"state": "done", "job": job}).status_code == 422, "only the solve names a job"
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/4", json={"state": "done"}).status_code == 409, "the check is the server's"
    running = client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "running", "job": job})
    assert running.status_code == 200 and running.json()["job"] == job
    other = client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": solve_job()})
    assert other.status_code == 409 and job in other.json()["detail"], "the plan's solve is one job"
    early = client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": job})
    assert early.status_code == 409 and "has not ended done" in early.json()["detail"], "done only once its job is"
    for stranger in (str(uuid.uuid4()), solve_job(email="someone-else@example.com")):
        assert client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": stranger}).status_code == 404, "not theirs"
    app.state.coupon_jobs.jobs[uuid.UUID(job)].state = "done"
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": job}).status_code == 200
    answered = client.post(f"{PART_PLANS}/{plan_id}/steps/6", json={"state": "done", "note": "W1, 3.2"})
    assert answered.status_code == 200 and answered.json()["state"] == "done"


PULL_LAYUP = "Lay up IM7/8552 [0/90]2s on the strip"
PULL_GRIP = "clamp the end at x = 200 and pull it 4 mm along x"
PULL_FIND = "find the peak load and the load-displacement curve"
PULL_ASK = f"{PULL_LAYUP}, clamp the end at x = 0, {PULL_GRIP}, and {PULL_FIND}"


@needs_test_database
def test_a_pull_to_failure_is_planned_and_approved_as_the_pages_contract_and_leaves_the_setup_the_pages_fixture_solved(parts_api, monkeypatch):
    """A strip pulled to failure by a grip that moves (ADR-0171 amendment 31, ADR-0172 amendment 22): the plan and its approval as the
    part page's browser test plays them (tests/browser/part.spec.ts), on the strip the page's fixture reads. The setup the approval
    leaves, with what the solve's step adds, is the very setup that fixture's clamped pull was solved from
    (tests/fixtures/part-page/pulled-strip.json, written by fea/tests/test_part_progressive.py), so the page test's answer is the
    answer to its own sentence."""
    strip = json.loads((PAGES / "pulled-strip.json").read_text(encoding="utf-8"))
    mapped, solved = strip["read"]["map"], strip["clamped"]["setup"]
    scripted(monkeypatch, plan(step("layup", PULL_LAYUP, walls=["all"], material="im7-8552", layup="[0/90]2s"),
                               step("hold", "clamp the end at x = 0", edges=["end-x-low"], holds="clamped"),
                               step("move", PULL_GRIP, edges=["end-x-high"], holds="clamped", value="4", unit="mm", direction="+x"),
                               step("progressive", PULL_FIND)))
    client = parts_api.client
    answer = client.post(PART_PLANS, json={"ask": PULL_ASK, "part_map": mapped, "setup": empty()})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    contract("part-plan-pull.json", body)
    assert body["state"] == "proposed", body["reason"]
    assert [s["tool"] for s in body["steps"]] == ["layup", "hold", "move", "check", "solve"]
    solve = body["steps"][4]
    assert solve["analysis"] == "progressive" and solve["progressive"] == {"setup": {"analysis": "progressive", "law": "crack band"}, "shown_in": None}
    approved = client.post(f"{PART_PLANS}/{body['id']}/approve", json={"part_map": mapped, "setup": empty(), "base": body["base"]})
    assert approved.status_code == 200, approved.text
    done = contract("part-approve-pull.json", approved.json())
    assert done["check"]["state"] == "ready", done["check"]
    assert done["setup"] | solve["progressive"]["setup"] == solved, "the page's fixture was solved from this setup"


OLD_LOAD_ASK = "Add 10 kPa on the top, wet, with a safety factor of 1.5, and solve it"


@needs_test_database
def test_the_card_names_the_old_load_and_the_words_left_out_and_the_run_is_sent_the_same_with_and_without_them(parts_api, monkeypatch):
    """The brief's own example of ADR-0251, end to end: a panel that holds a 2 kN pull from before is given a pressure. The plan's answer
    names the pull and the two things said that no run takes, a later read and the approval answer the same lists, and the setup the
    approval makes is the same, byte for byte, as one approved with the lists taken off the plan's row."""
    client = parts_api.client
    scripted(monkeypatch, PANEL_PLAN)
    first = asked(client, PANEL_ASK, "skin-panel-surface").json()
    held = approve(client, first, "skin-panel-surface").json()["setup"]
    steps = plan(step("pressure", "Add 10 kPa on the top", walls=["W1"], value="10", unit="kPa", side="side_a"), step("solve", "solve it"))
    scripted(monkeypatch, steps)
    body = asked(client, OLD_LOAD_ASK, "skin-panel-surface", held).json()
    contract("part-plan-run-lists.json", body)
    assert body["state"] == "proposed", body["reason"]
    kept = [entry["says"] for entry in body["also_uses"] if entry["how"] == "kept"]
    assert kept[0] == "A 2 kN pull (+x) on the end at x = 200 mm, kept from before" and len(kept) == 3, kept
    assert body["not_used"] == ["wet", "safety factor of 1.5"]
    again = client.get(f"{PART_PLANS}/{body['id']}").json()
    assert (again["also_uses"], again["not_used"]) == (body["also_uses"], body["not_used"])
    done = contract("part-approve-run-lists.json", approve(client, body, "skin-panel-surface", held).json())
    assert done["plan"]["also_uses"] == body["also_uses"]
    assert [load["is"] for load in done["setup"]["loads"]] == ["edge force", "pressure"], "the old pull is in what is run, as the card said"

    scripted(monkeypatch, steps)
    bare = asked(client, OLD_LOAD_ASK, "skin-panel-surface", held).json()
    with parts_api.engine.begin() as connection:
        connection.execute(text("UPDATE agent_plans SET run_lists = '{}'::jsonb WHERE id = :id"), {"id": bare["id"]})
    without = approve(client, bare, "skin-panel-surface", held).json()
    assert "also_uses" not in without["plan"] and "not_used" not in without["plan"]
    assert json.dumps(without["setup"]) == json.dumps(done["setup"]) and bare["base"] == body["base"] and bare["steps"] == body["steps"]


@needs_test_database
def test_a_solve_that_fails_stops_the_plan_and_skips_the_answers(parts_api, monkeypatch):
    ask = PANEL_ASK + " and tell me if it holds"
    scripted(monkeypatch, plan(*PANEL_PLAN["steps"], step("answer", "tell me if it holds", question="Does it hold?")))
    client = parts_api.client
    body = asked(client, ask, "skin-panel-surface").json()
    approve(client, body, "skin-panel-surface")
    failed = client.post(f"{PART_PLANS}/{body['id']}/steps/5", json={"state": "failed", "job": solve_job("stopped"), "note": "the solver stopped"})
    assert failed.status_code == 200, failed.text
    assert failed.json()["state"] == "stopped" and [s["state"] for s in failed.json()["steps"]][-2:] == ["failed", "skipped"]


@needs_test_database
def test_a_setup_not_ready_after_approval_stops_the_plan_at_its_check(parts_api, monkeypatch):
    """A plan made on a setup that was ready, approved on a page whose setup the plan's changes leave incomplete, cannot be: the
    approval's digest is the plan's. So an approval that leaves the check not ready is one whose own changes do: the plan stops there."""
    ask = "Lay up IM7/8552 [0/90]2s on all walls and solve"
    stated = empty()
    stated["supports"] = [{"id": "S1", "on": [{"wall": "W1", "edge": "E1"}], "holds": "clamped"}]
    stated["loads"] = [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [100.0, 0.0, 0.0]}]
    scripted(monkeypatch, plan(PANEL_PLAN["steps"][0], step("solve", "solve")))
    client = parts_api.client
    body = asked(client, ask, "skin-panel-surface", stated).json()
    assert body["state"] == "proposed", body
    done = approve(client, body, "skin-panel-surface", stated).json()
    assert done["check"]["state"] == "ready" and done["plan"]["steps"][1]["state"] == "done"


@needs_test_database
def test_a_plan_of_changes_alone_is_done_at_its_approval_and_its_setup_may_stay_incomplete(parts_api, monkeypatch):
    scripted(monkeypatch, plan(step("criterion", "use Tsai-Hill", criterion="tsai_hill"), service=None))
    client = parts_api.client
    body = asked(client, "use Tsai-Hill", "skin-panel-surface").json()
    assert [s["line"] for s in body["steps"]] == ["Strength ratios by Tsai-Hill"]
    done = approve(client, body, "skin-panel-surface").json()
    assert (done["plan"]["state"], [s["state"] for s in done["plan"]["steps"]]) == ("done", ["done"])
    assert done["setup"]["criterion"] == "tsai_hill" and done["check"]["state"] == "incomplete", "nothing holds or loads the panel yet"
    assert done["check"]["check"]["walls"][0]["name"] is None, "the check is worked on the map with no name"


@needs_test_database
def test_a_panel_with_one_hole_opened_as_the_open_hole_coupon_is_approved_with_nothing_changed_and_reported_by_the_page(parts_api, monkeypatch):
    """ADR-0171 amendment 6: the plan's one step opens the coupon on the FEA page, which the page carries; the part's setup is left as it
    was, and the step is reported done once the page has handed the message on."""
    scripted(monkeypatch, COUPON_PLAN)
    client = parts_api.client
    body = asked(client, COUPON_ASK, "open-hole-panel-surface").json()
    contract("part-plan-coupon.json", body)
    assert body["state"] == "proposed" and [s["tool"] for s in body["steps"]] == ["coupon"] and body["unread"] == [], body
    assert body["steps"][0]["line"].startswith("Open the panel as an open-hole tension coupon on the FEA page: 300 mm long along the pull")
    done = contract("part-approve-coupon.json", approve(client, body, "open-hole-panel-surface").json())
    assert done["setup"] == empty() and [s["state"] for s in done["plan"]["steps"]] == ["planned"] and done["plan"]["state"] == "running"
    assert client.post(f"{PART_PLANS}/{body['id']}/steps/1", json={"state": "done", "job": str(uuid.uuid4())}).status_code == 422, "no job"
    opened = client.post(f"{PART_PLANS}/{body['id']}/steps/1", json={"state": "done", "note": "opened on the FEA page"})
    assert opened.status_code == 200 and opened.json()["state"] == "done", opened.text


@needs_test_database
def test_a_map_or_setup_changed_since_the_plan_is_409_and_nothing_is_approved(parts_api, monkeypatch):
    scripted(monkeypatch, WING_PLAN)
    client = parts_api.client
    body = asked(client).json()
    changed = empty()
    changed["criterion"] = "tsai_hill"
    stale = approve(client, body, setup=changed)
    assert stale.status_code == 409 and stale.json()["detail"] == STALE_PART
    other = client.post(f"{PART_PLANS}/{body['id']}/approve", json={"part_map": part_map("product-wing"), "setup": empty(), "base": "0" * 64})
    assert other.status_code == 409 and other.json()["detail"] == STALE_PART
    assert client.get(f"{PART_PLANS}/{body['id']}").json()["state"] == "proposed"
    browsers = json.loads(json.dumps(part_map("product-wing")))
    browsers["axes"][0]["size_mm"] = int(browsers["axes"][0]["size_mm"])  # 2000.0 through the browser's JSON is 2000
    approved = client.post(f"{PART_PLANS}/{body['id']}/approve", json={"part_map": browsers, "setup": empty(), "base": body["base"]})
    assert approved.status_code == 200, approved.text


@needs_test_database
def test_the_root_is_asked_back_in_the_servers_words_with_no_model_and_not_counted(parts_api, monkeypatch):
    model = scripted(monkeypatch)
    client = parts_api.client
    body = asked(client, "clamp the root, put 2 kPa on W2 on its side A and solve").json()
    wing = pp.read_offer(part_map("product-wing"), empty())
    assert (body["state"], body["question"], body["writer"], body["model"], body["steps"]) == ("question", pp.root_question(wing), "template",
                                                                                                None, [])
    assert body["requests_left"] == 30 and model.asked == [] and calls(parts_api.engine) == [], "no model, so no request counted"
    contract("part-plan-question.json", body)
    again = asked(client, "load the tip with 2 kN up").json()
    assert (again["state"], again["requests_left"]) == ("question", 30), "the kept questions are not counted either"


@needs_test_database
def test_a_solve_on_a_setup_not_ready_is_asked_back_with_the_steps_read_which_nothing_approves(parts_api, monkeypatch):
    ask = "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0 and run the static check"
    model = scripted(monkeypatch, plan(*WING_PLAN["steps"][:2], WING_PLAN["steps"][3]))
    client = parts_api.client
    body = asked(client, ask).json()
    assert (body["state"], body["writer"], len(model.asked)) == ("question", "anthropic", 1)
    assert body["question"] == ("The setup is not ready to solve: the setup loads the part nowhere: state at least one load, or a support that moves "
                                "its edges. What should be added before the solve?")
    assert [(s["tool"], s["state"]) for s in body["steps"]] == [("layup", "planned"), ("hold", "planned"), ("check", "planned"),
                                                                 ("solve", "planned")], "the steps read stay beside the question"
    assert body["requests_left"] == 29, "a question the model's plan led to is counted"
    contract("part-plan-not-ready.json", body)
    assert approve(client, body).status_code == 409, "a question is never approved"
    assert client.post(f"{PART_PLANS}/{body['id']}/steps/4", json={"state": "done", "job": solve_job()}).status_code == 409
    assert client.get(f"{PART_PLANS}/{body['id']}").json()["state"] == "question"


@needs_test_database
def test_a_plan_with_a_stated_material_and_a_point_force_is_answered_proposed_or_asked_back_and_approved(parts_api, monkeypatch):
    """The steps a plan's answer could not name (a stated material, a point force) were kept and then answered 500: proposed, asked back
    with the steps read beside the question (a setup with no support), read again and approved, each is answered."""
    client = parts_api.client
    unheld = plan(*[s for s in MATERIAL_PLAN["steps"] if s["tool"] != "hold"])
    scripted(monkeypatch, unheld, MATERIAL_PLAN)
    [held] = [s["quote"] for s in MATERIAL_PLAN["steps"] if s["tool"] == "hold"]
    says_no_support = MATERIAL_ASK.replace(held, "")  # a sentence that asks for the support is planned again instead (ADR-0144 amendment 31)
    asked_back = asked(client, says_no_support, name="skin-panel-surface").json()
    assert asked_back["state"] == "question" and asked_back["question"].startswith("The setup is not ready to solve: the setup holds the part nowhere")
    assert [s["tool"] for s in asked_back["steps"]] == ["material", "layup", "point_force", "check", "solve"]
    body = asked(client, MATERIAL_ASK, name="skin-panel-surface").json()
    assert (body["state"], [s["tool"] for s in body["steps"]]) == ("proposed", ["material", "layup", "hold", "point_force", "check", "solve"])
    assert client.get(f"{PART_PLANS}/{body['id']}").status_code == 200
    approved = approve(client, body, name="skin-panel-surface")
    assert approved.status_code == 200, approved.text


@needs_test_database
@pytest.mark.usefixtures(repair_not_yet.__name__)
def test_a_service_not_available_is_answered_in_the_catalogs_words_after_one_call(parts_api, monkeypatch):
    """Every service is available now (ADR-0176): the catalog is held here as it stood before the repair, so the words for a service not
    available yet, and the page's answer to them (`part-plan-unavailable.json`), stay for the next service the build order adds."""
    model = scripted(monkeypatch, plan(service="repair"))
    body = asked(parts_api.client, "repair the dent in the skin and tell me what it carries", "stiffened-skin-surfaces").json()
    assert (body["state"], body["reason"], body["steps"]) == ("refused", part_services.unavailable_words("repair"), [])
    assert len(model.asked) == 1 and len(calls(parts_api.engine)) == 1, "the server's answer is settled: no second call"
    contract("part-plan-unavailable.json", body)


def design_job(state: str = "done", email: str = EMAIL) -> str:
    return solve_job(state, email, PART_DESIGN)


@needs_test_database
def test_a_design_on_the_wing_as_the_page_holds_it_is_checked_at_approval_and_reported_with_its_part_design_job(parts_api, monkeypatch):
    held = page_setup("product-wing")
    model = scripted(monkeypatch, plan(step("design", DESIGN_ASK, **DESIGN_ARGS), service="layup_design"))
    client = parts_api.client
    body = asked(client, DESIGN_ASK, setup=held).json()
    kept = contract("part-plan-design.json", body)
    has_keys(body, kept)
    assert (body["state"], body["writer"], len(model.asked)) == ("proposed", "anthropic", 1), body["reason"]
    assert [(s["n"], s["role"], s["tool"]) for s in body["steps"]] == [(1, "Solver", "check"), (2, "Solver", "design")]
    design = body["steps"][1]
    assert design["design"] == {"target_strength_ratio": 1.5, "material": "im7-8552", "dataset": None, "ply_thickness_mm": 0.18288,
                                "most_plies": 32, "angles_degrees": None, "regions": ["R1"]}
    assert design["regions"] == ["W1", "W2", "W3", "W4"] and design["change"] is None
    assert "design" not in body["steps"][0], "only the design's step holds the key"
    assert client.get(f"{PART_PLANS}/{body['id']}").json()["steps"] == body["steps"], "the design is kept with the plan"

    done = contract("part-approve-design.json", approve(client, body, setup=held).json())
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "planned"] and done["plan"]["state"] == "running"
    assert done["setup"] == held and done["check"]["state"] == "ready", "a design changes no setup at its approval"
    assert done["plan"]["steps"][1]["design"] == design["design"]
    plan_id = body["id"]
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": solve_job()}).status_code == 404, "a solve is no design"
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done"}).status_code == 422, "the design names its job"
    job = design_job("running")
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "running", "job": job}).status_code == 200
    early = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": job})
    assert early.status_code == 409 and early.json()["detail"] == "The design's job has not ended done: it is running."
    other = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": design_job()})
    assert other.status_code == 409 and other.json()["detail"] == f"The plan's design is job {job}; this report names another."
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": design_job(email="someone-else@example.com")}
                       ).status_code == 404, "not theirs"
    app.state.coupon_jobs.jobs[uuid.UUID(job)].state = "done"
    finished = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": job})
    assert finished.status_code == 200 and (finished.json()["state"], finished.json()["job"]) == ("done", job)


WING_DESIGN_ASK = ("Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 8 kPa on the lower skin pushing on its outer "
                   "side, design the lightest layup to a strength ratio of 1.5 with at most 16 plies and tell me which wall has the lowest "
                   "strength ratio")
WING_DESIGN_PLAN = plan(
    step("layup", "Put IM7/8552 [45/-45/0/90]s on every wall", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"),
    step("hold", "clamp the root at y = 0", edges=["end-y-low"], holds="clamped"),
    step("pressure", "put 8 kPa on the lower skin pushing on its outer side", walls=["W2"], value="8", unit="kPa", side="side_a"),
    step("design", "design the lightest layup to a strength ratio of 1.5 with at most 16 plies", target="1.5", most_plies="16"),
    step("answer", "tell me which wall has the lowest strength ratio", question="Which wall has the lowest strength ratio?"),
    service="layup_design")


@needs_test_database
def test_the_wing_set_up_and_designed_in_one_sentence_is_the_pages_design_contract(parts_api, monkeypatch):
    """The page's browser tests of a design (`tests/browser/part.spec.ts`) run on these two answers of the server, the plan and its
    approval, beside the fea package's real design of the same wing at 8 kPa (`tests/fixtures/part-page/part-design-wing-*.json`)."""
    scripted(monkeypatch, WING_DESIGN_PLAN)
    client = parts_api.client
    body = asked(client, WING_DESIGN_ASK).json()
    assert body["state"] == "proposed", (body.get("reason"), body.get("question"))
    kept = contract("part-plan-design-wing.json", body)
    has_keys(body, kept)
    assert [s["tool"] for s in body["steps"]] == ["layup", "hold", "pressure", "check", "design", "answer"]
    design = body["steps"][4]
    assert design["design"] == {"target_strength_ratio": 1.5, "material": "im7-8552", "dataset": None, "ply_thickness_mm": 0.18288,
                                "most_plies": 16, "angles_degrees": None, "regions": None}, "every region, none named"
    done = contract("part-approve-design-wing.json", approve(client, body).json())
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "done", "planned", "planned"]
    assert done["check"]["state"] == "ready"
    wing = json.loads((FIXTURES.parent / "part-page" / "part-design-wing-done.json").read_text(encoding="utf-8"))["result"]
    assert [r["id"] for r in wing["regions"]] == [r["id"] for r in done["setup"]["regions"]], "the page's design is of this setup"
    assert (wing["target_strength_ratio"], wing["most_plies"]) == (1.5, 16)


@needs_test_database
def test_a_design_whose_sentence_writes_no_most_plies_is_asked_back_once_in_the_servers_words(parts_api, monkeypatch):
    ask = "design the skins and spars to a strength ratio of at least 1.5"
    model = scripted(monkeypatch, plan(step("design", ask, walls=["W1", "W2", "W3", "W4"], target="1.5"), service="layup_design"))
    body = asked(parts_api.client, ask, setup=page_setup("product-wing")).json()
    contract("part-plan-design-question.json", body)
    assert (body["state"], body["writer"], body["steps"], len(model.asked)) == ("question", "anthropic", [], 1)
    assert body["question"] == ("The most plies is the thickest stack the design may choose, and it sets the mesh: at most how many plies may a "
                                "region have?")
    assert approve(parts_api.client, body, setup=page_setup("product-wing")).status_code == 409, "a question is never approved"


def repair_job(state: str = "done", email: str = EMAIL) -> str:
    return solve_job(state, email, PART_REPAIR)


@needs_test_database
def test_the_wing_set_up_and_repaired_in_one_sentence_is_the_pages_repair_contract(parts_api, monkeypatch):
    """The page's browser tests of a repair (`tests/browser/part.spec.ts`) run on these two answers of the server, the plan and its
    approval of the bank's full request on the product's example wing (ADR-0121 amendment 15)."""
    model = scripted(monkeypatch, plan(*WING_PLAN["steps"][:3], step("repair", REPAIR_ASK, walls=["W2"], quantities=REPAIR_VALUES),
                                       service="repair"))
    client = parts_api.client
    body = asked(client, WING_REPAIR_ASK).json()
    assert body["state"] == "proposed", (body.get("reason"), body.get("question"))
    kept = contract("part-plan-repair-wing.json", body)
    has_keys(body, kept)
    assert [(s["role"], s["tool"]) for s in body["steps"]] == [("Setup", "layup"), ("Setup", "hold"), ("Setup", "pressure"), ("Solver", "check"),
                                                              ("Solver", "repair")]
    repair = body["steps"][4]
    assert repair["repair"] == REPAIRED and repair["regions"] == ["W2"] and repair["line"].endswith(REPAIR_BASIS)
    assert [s["n"] for s in body["steps"] if "repair" in s] == [5], "only the repair's step holds the key"
    assert all("design" not in s for s in body["steps"])
    assert len(model.asked) == 1 and model.asked[0]["output_config"]["format"]["schema"] == pp.part_schema(
        pp.read_offer(part_map("product-wing"), empty()))
    done = contract("part-approve-repair-wing.json", approve(client, body).json())
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "done", "planned"] and done["plan"]["state"] == "running"
    assert done["check"]["state"] == "ready" and done["plan"]["steps"][4]["repair"] == REPAIRED
    assert [r["walls"] for r in done["setup"]["regions"] if "W2" in r["walls"]] == [["W1", "W2", "W3", "W4"]], "the wall's region is set up"


@needs_test_database
def test_a_repair_on_the_wing_as_the_page_holds_it_is_checked_at_approval_and_reported_with_its_part_repair_job(parts_api, monkeypatch):
    held = page_setup("product-wing")
    asking = REPAIR_ASK + " and is it strong enough?"
    model = scripted(monkeypatch, plan(step("repair", REPAIR_ASK, walls=["W2"]),
                                       step("answer", "is it strong enough?", question="Is it strong enough?"), service="repair"))
    client = parts_api.client
    body = asked(client, asking, setup=held).json()
    assert (body["state"], body["writer"], len(model.asked)) == ("proposed", "anthropic", 1), body["reason"]
    assert [(s["n"], s["role"], s["tool"]) for s in body["steps"]] == [(1, "Solver", "check"), (2, "Solver", "repair")], "no verdict asked"
    assert body["steps"][1]["line"].endswith(f"{VERDICT} {REPAIR_BASIS}") and body["steps"][1]["repair"] == REPAIRED
    assert client.get(f"{PART_PLANS}/{body['id']}").json()["steps"] == body["steps"], "the repair is kept with the plan"

    done = approve(client, body, setup=held).json()
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "planned"] and done["plan"]["state"] == "running"
    assert done["setup"] == held and done["check"]["state"] == "ready", "a repair changes no setup at its approval"
    plan_id = body["id"]
    for other in (solve_job(), design_job()):
        assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": other}).status_code == 404, "no repair's job"
    named = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done"})
    assert named.status_code == 422 and named.json()["detail"] == "A report of the repair names the part-repair job it was carried by."
    wrong = client.post(f"{PART_PLANS}/{plan_id}/steps/1", json={"state": "done", "job": repair_job()})
    assert wrong.status_code == 422 and wrong.json()["detail"] == "Only the solve, the design, the repair or the damaged part names its job; step 1 is none of them."
    job = repair_job("running")
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "running", "job": job}).status_code == 200
    early = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": job})
    assert early.status_code == 409 and early.json()["detail"] == "The repair's job has not ended done: it is running."
    other = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": repair_job()})
    assert other.status_code == 409 and other.json()["detail"] == f"The plan's repair is job {job}; this report names another."
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": repair_job(email="someone-else@example.com")}
                       ).status_code == 404, "not theirs"
    app.state.coupon_jobs.jobs[uuid.UUID(job)].state = "done"
    finished = client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": job})
    assert finished.status_code == 200 and (finished.json()["state"], finished.json()["job"]) == ("done", job)


DAMAGE_ASK = ("This panel is IM7/8552 [45/-45/0/90]2s, clamped at x = 0 and pulled at the other end. An impact damaged it 24 mm across and 4 plies "
              "deep from side A at x = 100 mm, y = 40 mm. How much load can it still carry, and what step patch would you suggest?")
DAMAGE_STEPS = (step("layup", "This panel is IM7/8552 [45/-45/0/90]2s", walls=["all"], material="im7-8552", layup="[45/-45/0/90]2s"),
                step("hold", "clamped at x = 0", edges=["end-x-low"], holds="clamped"),
                step("force", "pulled at the other end", edges=["end-x-high"], direction="+x", unit="N"),
                step("damage", "An impact damaged it 24 mm across and 4 plies deep from side A at x = 100 mm, y = 40 mm", walls=["W1"],
                     quantities=[{"what": "damage", "text": "24 mm across"}, {"what": "at", "text": "x = 100 mm, y = 40 mm"},
                                 {"what": "depth", "text": "4 plies deep from side A"}]))


@needs_test_database
def test_a_panel_set_up_damaged_and_asked_what_it_carries_is_the_pages_damage_contract(parts_api, monkeypatch):
    """The page's tests of a damaged part run on these two answers of the server, the plan and its approval (ADR-0237), and
    `scripts/make-part-page-fixtures.py --damage` solves what the approval left."""
    scripted(monkeypatch, plan(*DAMAGE_STEPS, service="repair"))
    client = parts_api.client
    body = asked(client, DAMAGE_ASK, "skin-panel-surface").json()
    assert body["state"] == "proposed", (body.get("reason"), body.get("question"))
    kept = contract("part-plan-damage.json", body)
    has_keys(body, kept)
    assert [(s["role"], s["tool"]) for s in body["steps"]] == [("Setup", "layup"), ("Setup", "hold"), ("Setup", "force"), ("Solver", "check"),
                                                              ("Solver", "damage")]
    asking = {"damage": {"wall": "W1", "at_mm": [100.0, 40.0, 0.0], "diameter_mm": 24.0, "depth": {"plies": 4, "from": "side_a"}}, "repaired": True}
    assert body["steps"][4]["damage"] == asking and [s["n"] for s in body["steps"] if "damage" in s] == [5]
    done = contract("part-approve-damage.json", approve(client, body, "skin-panel-surface").json())
    assert [s["state"] for s in done["plan"]["steps"]] == ["done", "done", "done", "done", "planned"] and done["plan"]["state"] == "running"
    assert done["check"]["state"] == "ready" and done["plan"]["steps"][4]["damage"] == asking
    plan_id = body["id"]
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": repair_job()}).status_code == 404, "a repair's job is not its job"
    named = client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done"})
    assert named.status_code == 422 and "names the part-damage job" in named.json()["detail"], named.json()
    finished = client.post(f"{PART_PLANS}/{plan_id}/steps/5", json={"state": "done", "job": solve_job("done", kind=PART_DAMAGE)})
    assert finished.status_code == 200 and finished.json()["state"] == "done"


@needs_test_database
def test_a_repair_asked_with_no_value_is_asked_back_once_in_the_servers_words(parts_api, monkeypatch):
    ask = "can it repair a dent in the upper skin"
    model = scripted(monkeypatch, plan(step("repair", ask, walls=["W1"]), service="repair"))
    body = asked(parts_api.client, ask).json()
    contract("part-plan-repair-question.json", body)
    assert (body["state"], body["writer"], body["steps"], len(model.asked)) == ("question", "anthropic", [], 1)
    assert body["question"] == (
        "Yes, a repair can be worked on the upper skin (W1): the damage is cut out as a hole and repaired in steps. "
        "A repair is worked only from values the sentence writes, and it does not give the damage's diameter with its unit, where the "
        "damage is (a point x, y and z with its unit, or the wall's weakest place), how many steps it has, each step's length with its "
        "unit and the adhesive's shear modulus, thickness and shear strength: what are they?"), "a yes-no is answered yes first"
    assert approve(parts_api.client, body).status_code == 409, "a question is never approved"


@needs_test_database
def test_a_plan_refused_twice_says_why_in_the_checks_words(parts_api, monkeypatch):
    bad = plan(step("layup", "Put IM7/8552 [45/-45/0/90]s on every wall", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"))
    model = scripted(monkeypatch, bad, bad)
    body = asked(parts_api.client, "Put IM7/8552 [45/-45/0/90]s on every wall", "t-joint").json()
    assert body["state"] == "refused" and body["withheld"] and len(model.asked) == 2
    assert body["reason"].startswith("step 1: W1 is drawn 4 mm thick, and R1's layup is 1.46304 mm thick")
    retried = json.loads(model.asked[1]["messages"][0]["content"])
    assert retried["refused"]["plan"] == bad and retried["refused"]["reasons"][0].startswith("step 1: W1 is drawn 4 mm thick")


@needs_test_database
def test_a_map_or_setup_the_check_refuses_and_a_request_too_large_are_refused_before_a_model(parts_api, monkeypatch):
    model = scripted(monkeypatch)
    client = parts_api.client
    unread = part_map("plate-two-holes")
    unread["walls"] = "not a list"
    refused = client.post(PART_PLANS, json={"ask": "solve it", "part_map": unread, "setup": empty()})
    assert refused.status_code == 422 and RUN_ID_HEADER in refused.headers and refused.json()["detail"].endswith(".")
    bad_setup = client.post(PART_PLANS, json={"ask": "solve it", "part_map": part_map("plate-two-holes"), "setup": {"schema": "nope"}})
    assert bad_setup.status_code == 422
    big = client.post(PART_PLANS, content=b'{"ask": "solve it", "part_map": {"x": "' + b"a" * (PART_SETUP_LIMIT_BYTES + 1) + b'"}}',
                      headers={"content-type": "application/json"})
    assert big.status_code == 413
    assert model.asked == []


@needs_test_database
def test_a_plan_is_its_owners_and_a_service_token_is_not_counted(parts_api, monkeypatch):
    scripted(monkeypatch, WING_PLAN)
    client = parts_api.client
    body = asked(client).json()
    with parts_api.engine.connect() as connection:  # the words its model was given (ADR-0185 amendment 4)
        named = connection.execute(text("SELECT planner, planner_version, agents FROM agent_plans WHERE id = :id"), {"id": body["id"]}).one()
    assert tuple(named) == tuple(pp.SPECIALIST.record().values())
    theirs = {access.HEADER: token(email="other@example.com")}
    assert client.get(f"{PART_PLANS}/{body['id']}", headers=theirs).status_code == 404
    assert client.post(f"{PART_PLANS}/{body['id']}/approve", json={"part_map": part_map("product-wing"), "setup": empty(), "base": body["base"]},
                       headers=theirs).status_code == 404
    assert client.get(f"{PART_PLANS}/{uuid.uuid4()}").status_code == 404
    assert client.get(f"/v1/workspace/repair-plans/{body['id']}").status_code == 404, "a part's plan is read at its own route"


@needs_test_database
def test_with_no_model_a_part_plan_is_unavailable_and_past_the_cap_it_is_capped(parts_api, monkeypatch):
    body = asked(parts_api.client).json()
    assert (body["state"], body["writer"], body["model"], body["requests_left"]) == ("unavailable", "template", None, 30)
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, agent_requests_per_user_per_day=1))
    model = scripted(monkeypatch, WING_PLAN, WING_PLAN)
    first, second = asked(parts_api.client).json(), asked(parts_api.client).json()
    assert (first["state"], first["requests_left"], second["state"], second["requests_left"]) == ("proposed", 0, "capped", 0)
    assert len(model.asked) == 1


@needs_test_database
def test_the_checkers_busy_is_429(parts_api, monkeypatch):
    from anisotropy_api.live import LiveBusy

    scripted(monkeypatch, WING_PLAN)

    def busy(self, data):
        raise LiveBusy("busy")

    monkeypatch.setattr(LiveSolver, "check_part_setup", busy)
    answer = parts_api.client.post(PART_PLANS, json={"ask": WING_ASK, "part_map": part_map("product-wing"), "setup": empty()})
    assert answer.status_code == 429 and answer.json()["detail"] == SETUP_BUSY


@needs_test_database
def test_the_migration_takes_a_parts_plan_and_its_downgrade_refuses_while_one_is_kept(parts_api):
    config = alembic_config(TEST_URL)
    insert = text("INSERT INTO agent_plans (id, kind, project_id, actor, ask, state, steps, base, unread, writer, created_at, updated_at) "
                  "VALUES (:id, 'part', NULL, 'browser', 'x', 'proposed', '[]', :base, '[]', 'template', now(), now())")
    with parts_api.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "base": "0" * 64})
    with pytest.raises(RuntimeError, match="1 part plan"):
        command.downgrade(config, "0019")
    with parts_api.engine.begin() as connection:
        connection.execute(text("DELETE FROM agent_plans WHERE kind = 'part'"))
    command.downgrade(config, "0019")
    try:
        with pytest.raises(IntegrityError), parts_api.engine.begin() as connection:
            connection.execute(insert, {"id": str(uuid.uuid4()), "base": "0" * 64})
    finally:
        command.upgrade(config, "head")


@needs_test_database
def test_a_parts_plan_has_no_project(parts_api):
    insert = text("INSERT INTO agent_plans (id, kind, project_id, actor, ask, state, steps, base, unread, writer, created_at, updated_at) "
                  "VALUES (:id, :kind, :project, 'browser', 'x', 'proposed', '[]', :base, '[]', 'template', now(), now())")
    with parts_api.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "kind": "part", "project": None, "base": "0" * 64})
    with pytest.raises(IntegrityError), parts_api.engine.begin() as connection:
        connection.execute(insert, {"id": str(uuid.uuid4()), "kind": "part", "project": str(uuid.uuid4()), "base": "0" * 64})
