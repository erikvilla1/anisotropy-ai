"""The Verification agent's stage in a part's request (ADR-0221 amendment 1): the orchestrator lists it, alone and with the words that
state the target; the stage proposes a pass rule and waits; the engineer's word (`/stages/{n}/round`) confirms the rule and works the
first round, by code; a round that offers a step plans it with the part's planner, as a plan the engineer approves and the page
carries, and the round after reads that plan's solve; a round that ends the verification ends the stage. The exam's made-up parts
(tests/fixtures/verification/) are the parts, their kept results the solves, and a scripted client the model."""

from __future__ import annotations

import dataclasses
import datetime as dt
import hashlib
import json
import os
import uuid
from pathlib import Path

import pytest

from anisotropy_api import orchestrator
from anisotropy_api import verification as v
from anisotropy_api.coupon_jobs import PART_SOLVE, Job
from anisotropy_api.main import PART_PLANS, PLAN_REPLACED, VERIFICATION_NO_SOLVE, VERIFICATION_NOT_HERE, VERIFICATION_OTHER_SETUP, app

from access_tokens import EMAIL, token
from conftest import needs_test_database
from test_orchestrator import listed, stage
from test_part_planner import plan, step
from test_part_plans_api import parts_api  # noqa: F401  (a fixture)
from test_planner import calls, scripted

CASES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "verification"
AT = "/v1/part-requests"
STUDY = plan(step("study", "Run a mesh study of the part"))
# The stage as the API answers it at each of its moments, for the page's tests (tests/browser/part.spec.ts, tests/agent-requests.test.ts)
CONTRACT = CASES.parent / "orchestrator" / "part-verification.json"
QUESTION_CONTRACT = CONTRACT.with_name("part-verification-question.json")
WRITE_CONTRACT = "ANISOTROPY_WRITE_PLANNER_FIXTURES"


def contract(path: Path, ours: dict) -> None:
    """The answers kept for the page's tests are the ones the API gives now: the same moments, each in the same state with the same
    keys, its verification at the same round. Written again on purpose with `ANISOTROPY_WRITE_PLANNER_FIXTURES=1`."""
    if os.environ.get(WRITE_CONTRACT) == "1":
        path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(path.read_text(encoding="utf-8"))
    assert list(kept) == list(ours), f"run with {WRITE_CONTRACT}=1"
    for name in ours:
        if "stages" not in ours[name]:  # a plan's approval
            assert set(kept[name]) == set(ours[name]), f"{name}: run with {WRITE_CONTRACT}=1"
            continue
        assert set(kept[name]) == set(ours[name]) and kept[name]["state"] == ours[name]["state"], f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["state"], s["words"], s["facts"], set(s["verification"] or {}), (s["plan"] or {}).get("state")) for s in kept[name]["stages"]] == \
            [(set(s), s["state"], s["words"], s["facts"], set(s["verification"] or {}), (s["plan"] or {}).get("state")) for s in ours[name]["stages"]], \
            f"{name}: run with {WRITE_CONTRACT}=1"


def case(name: str) -> dict:
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def solves(parts_api, monkeypatch, tmp_path):  # noqa: F811
    """`solved(part, result)` registers a done part solve of the signed-in person's, of the part's map and setup, whose part-result
    is the one given (the part's own when none is)."""
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    files: dict[uuid.UUID, Path] = {}
    monkeypatch.setattr(app.state.coupon_jobs, "output_file", lambda job, key: files[job.id])

    def solved(part: dict, result: dict | None = None, email: str = EMAIL, setup: dict | None = None) -> str:
        data = json.dumps({"part_map": part["part_map"], "setup": setup or part["setup"]}, ensure_ascii=False, allow_nan=False,
                          separators=(",", ":")).encode("utf-8")
        job = Job(uuid.uuid4(), "browser", {"kind": PART_SOLVE, "setup_sha256": hashlib.sha256(data).hexdigest()}, None,
                  dt.datetime.now(dt.timezone.utc), state="done", user_email=email, outcome={"message": "Solved"},
                  snapshot={"stage": None, "done": [], "stages": [], "outputs": {}, "coupon": None, "attempt": None, "log_tail": [], "message": None})
        files[job.id] = tmp_path / f"{job.id}.json"
        files[job.id].write_text(json.dumps(result or part["result"]), encoding="utf-8")
        app.state.coupon_jobs.jobs[job.id] = job
        return str(job.id)

    return solved


def staged(client, part: dict, ask: str | None = None) -> dict:
    held = {"part_map": part["part_map"], "setup": part["setup"]}
    answer = client.post(AT, json={"ask": ask or part["ask"], **held})
    assert answer.status_code == 200, answer.text
    return answer.json()


def one_stage(part: dict) -> dict:
    return listed(stage(["verification"], "Hold the result against the value stated", [part["ask"]]))


def test_the_agent_is_offered_on_a_part_alone_in_its_stage_with_the_words_of_its_target_and_waits_for_the_engineer():
    offered = {a["name"]: a for a in orchestrator.offer("part")}
    assert offered["verification"]["only_reads"] and [t["name"] for t in offered["verification"]["tools"]] == ["propose_rule"]
    assert "verification" not in {a["name"] for kind in ("wing", "coupon", "plate", "repair", "joint") for a in orchestrator.offer(kind)}
    ask = "Solve it. The test measured 5.83 mm at the tip P1, match it within 5 %."
    good = orchestrator.check_stages(listed(stage(["fea"], "Solve the part", ["Solve it"]),
                                            stage(["verification"], "Hold the tip's movement against the test",
                                                  ["The test measured 5.83 mm at the tip P1, match it within 5 %"])), ask, "part")
    assert good.ok, good.reasons
    assert [(s["only_reads"], s["approval"]) for s in good.stages] == [(False, "engineer"), (True, "engineer")], "it reads, and the rule is the engineer's to confirm"
    for raw, why in (
            (listed(stage(["fea", "verification"], "Solve and hold it against the test", ["Solve it"])), "has a stage of its own"),
            (listed(stage(["fea"], "Solve the part", ["Solve it"]), stage(["verification"], "Hold it against the test")), orchestrator.NO_TARGET),
            (listed(stage(["fea"], "Solve the part", ["Solve it"]),
                    stage(["verification"], "Hold it against the test", ["match it within 5 %"], from_result=True)), "it waits on no result")):
        refused = orchestrator.check_stages(raw, ask, "part")
        assert not refused.ok and any(why in reason for reason in refused.reasons), refused.reasons
    assert orchestrator.VERIFICATION_ENDED == v.ENDED and orchestrator.confirms(good.stages[1]) and not orchestrator.confirms(good.stages[0])


def test_what_going_on_means_is_read_from_the_stage_and_what_a_later_stage_is_shown_is_the_lines_and_the_answer():
    rule = {"lines": ["The movement of P1 reads within 5 % of 5.83 mm."], "article_lines": ["The article's load, as you state it: 0.5 lbf."]}
    asked = {"n": 1, "state": "ask", "answer": ["Not matched yet."]}
    assert orchestrator.round_asked({}, None) == (None, orchestrator.RULE_NOT_THERE)
    assert orchestrator.round_asked({"rule": rule, "rounds": []}, None) == ("confirm", None)
    assert orchestrator.round_asked({"rule": rule, "rounds": [asked]}, None) == ("go on", None)
    assert orchestrator.round_asked({"rule": rule, "rounds": [{**asked, "state": "fix"}]}, "proposed") == ("decline", None)
    assert orchestrator.round_asked({"rule": rule, "rounds": [{**asked, "state": "fix"}]}, "running") == (None, orchestrator.STEP_RUNNING)
    assert orchestrator.round_asked({"rule": rule, "rounds": [{**asked, "state": "matched"}]}, None) == (None, orchestrator.STAGE_COMPARED)
    assert orchestrator.verification_facts({"rule": rule, "rounds": []}) == {
        "tool": "verification", "state": "rule proposed", "round": None, "lines": [*rule["lines"], *rule["article_lines"]], "answer": [],
        "question": None}
    assert orchestrator.verification_facts({"rule": rule, "rounds": [asked]})["answer"] == ["Not matched yet."]
    assert orchestrator.verification_facts({"question": "Which value?"})["state"] == "question"


@needs_test_database
def test_a_rule_is_proposed_and_waits_the_engineers_word_works_the_round_and_a_match_ends_the_stage(solves, parts_api, monkeypatch):  # noqa: F811
    part = case("exam-sound")
    wider = {**part["reading"], "targets": [{**part["reading"]["targets"][0], "tolerance": "within 5 %"}]}
    model = scripted(monkeypatch, one_stage(part), part["reading"], wider)
    client, held = parts_api.client, {"part_map": part["part_map"], "setup": part["setup"]}
    body = staged(client, part)
    rid, at = body["id"], body["stages"][0]
    assert (body["state"], at["agents"], at["only_reads"], at["approval"], at["verification"]) == ("staged", ["verification"], True, "engineer", None)
    job = solves(part)

    proposed = client.post(f"{AT}/{rid}/advance", json={**held, "job_id": job})
    assert proposed.status_code == 200, proposed.text
    at = proposed.json()["stages"][0]
    assert (proposed.json()["state"], at["state"], at["plan"]) == ("waiting", "waiting", None)
    assert at["verification"]["job"] == job and at["verification"]["rounds"] == [] and at["verification"]["rule"]["schema"] == v.RULE_SCHEMA
    assert at["facts"]["state"] == "rule proposed" and "within 2 % of 1.31 mm" in at["facts"]["lines"][0] and at["facts"]["answer"] == []
    assert len(model.asked) == 2 and "1.311" not in json.dumps(model.asked[1]), "the model is shown no value of the result"
    assert proposed.json()["not_placed"] == [], "the stage's words hold the sentence's numbers"

    # nothing happens until the engineer says so, and no model is asked meanwhile
    again = client.post(f"{AT}/{rid}/advance", json=held)
    assert again.json()["state"] == "waiting" and again.json()["stages"][0]["verification"]["rounds"] == [] and len(model.asked) == 2

    # the engineer's change proposes the rule again from the stage's words and theirs
    changed = client.post(f"{AT}/{rid}/stages/1/change", json={**held, "change": "Make that within 5 %."})
    assert changed.status_code == 200, changed.text
    at = changed.json()["stages"][0]
    assert at["changes"] == ["Make that within 5 %."] and "within 5 % of 1.31 mm" in at["verification"]["rule"]["lines"][0] and len(model.asked) == 3

    done = client.post(f"{AT}/{rid}/stages/1/round", json=held)
    assert done.status_code == 200, done.text
    at = done.json()["stages"][0]
    assert (done.json()["state"], at["state"], at["facts"]["state"], at["facts"]["round"]) == ("done", "done", "matched", 1)
    assert at["facts"]["answer"][0].startswith("Matched") and [s["name"] for s in at["verification"]["skills"]] == ["match-is-every-line"]
    assert len(model.asked) == 3, "a round calls no model"
    assert len(calls(parts_api.engine)) == 3
    assert client.post(f"{AT}/{rid}/stages/1/round", json=held).status_code == 409


@needs_test_database
def test_a_rounds_step_is_a_plan_the_engineer_approves_and_the_round_after_reads_its_solve(solves, parts_api, monkeypatch):  # noqa: F811
    part = case("exam-load-ten-percent-low")
    model = scripted(monkeypatch, one_stage(part), part["reading"], STUDY)
    client, held = parts_api.client, {"part_map": part["part_map"], "setup": part["setup"]}
    shown = {"staged": staged(client, part)}
    rid = shown["staged"]["id"]
    first = solves(part)
    shown["proposed"] = client.post(f"{AT}/{rid}/advance", json={**held, "job_id": first}).json()
    assert shown["proposed"]["state"] == "waiting"

    one = client.post(f"{AT}/{rid}/stages/1/round", json=held)
    shown["fix"] = one.json()
    assert one.status_code == 200, one.text
    at = one.json()["stages"][0]
    assert (one.json()["state"], at["state"], at["facts"]["state"]) == ("waiting", "waiting", "fix")
    assert at["verification"]["rounds"][0]["fix"]["key"] == "mesh.study" and at["plan"]["state"] == "proposed" and at["plan"]["kind"] == "part"
    assert [s["tool"] for s in at["plan"]["steps"]] == ["check", "solve"] and at["plan"]["steps"][1]["mesh_study"] is True
    assert len(model.asked) == 3, "the step is planned by the part's planner, in one call"
    plan_id = at["plan"]["id"]

    # the engineer approves the plan, the page carries the study as a solve and reports it, and the next step reads that solve
    assert client.post(f"{AT}/{rid}/advance", json=held).json()["stages"][0]["verification"]["rounds"][0]["n"] == 1, "nothing until the plan ends"
    approved = client.post(f"{PART_PLANS}/{plan_id}/approve", json={**held, "base": at["plan"]["base"]})
    assert approved.status_code == 200, approved.text
    assert approved.json()["setup"] == part["setup"], "the study changes nothing of the setup"
    shown["approved"] = approved.json()
    studied = solves(part, part["after"]["mesh.study"])
    assert client.post(f"{PART_PLANS}/{plan_id}/steps/2", json={"state": "done", "job": studied}).json()["state"] == "done"
    two = client.post(f"{AT}/{rid}/advance", json=held)
    assert two.status_code == 200, two.text
    at = two.json()["stages"][0]
    assert (two.json()["state"], at["state"], at["facts"]["state"], at["facts"]["round"], at["plan"]) == ("done", "done", "cannot match", 2, None)
    assert at["verification"]["job"] == studied and at["verification"]["plans"] == [plan_id]
    assert "cannot-match-is-an-answer" in [s["name"] for s in at["verification"]["skills"]]
    assert any("The loads as applied" in line for line in at["facts"]["answer"]), at["facts"]["answer"]
    assert len(model.asked) == 3
    shown["ended"] = two.json()
    contract(CONTRACT, shown)


@needs_test_database
def test_a_rounds_question_stays_in_the_stage_and_going_on_checks_further_never_asking_the_same_again(solves, parts_api, monkeypatch):  # noqa: F811
    part = case("exam-load-stated")
    model = scripted(monkeypatch, one_stage(part), part["reading"])
    client, held = parts_api.client, {"part_map": part["part_map"], "setup": part["setup"]}
    shown = {"staged": staged(client, part)}
    rid = shown["staged"]["id"]
    job = solves(part)
    shown["proposed"] = client.post(f"{AT}/{rid}/advance", json={**held, "job_id": job}).json()
    assert shown["proposed"]["state"] == "waiting"

    asked = client.post(f"{AT}/{rid}/stages/1/round", json=held).json()
    at = asked["stages"][0]
    assert (asked["state"], at["state"], at["facts"]["state"], at["plan"]) == ("waiting", "waiting", "ask", None), "the question stays in the stage"
    assert at["verification"]["rounds"][0]["fix"]["key"] == "units" and "unit-slip" in [s["name"] for s in at["verification"]["skills"]]
    assert client.post(f"{AT}/{rid}/stages/1/change", json={**held, "change": "within 80 %"}).status_code == 409, "a rule compared is not changed"
    assert client.post(f"{AT}/{rid}/advance", json=held).json()["stages"][0]["facts"]["round"] == 1, "a step of the request works no round"

    further = client.post(f"{AT}/{rid}/stages/1/round", json=held).json()
    at = further["stages"][0]
    assert (at["facts"]["round"], at["verification"]["rounds"][1]["fix"]["key"], further["state"]) == (2, "loads.stated", "waiting")
    ended = client.post(f"{AT}/{rid}/stages/1/round", json=held).json()
    at = ended["stages"][0]
    assert (ended["state"], at["state"], at["facts"]["state"], at["facts"]["round"]) == ("done", "done", "round limit", 3)
    assert len(model.asked) == 2, "the rounds asked no model"
    contract(QUESTION_CONTRACT, {**shown, "asked": asked, "further": further, "ended": ended})


@needs_test_database
def test_a_step_the_engineer_leaves_out_can_no_longer_be_approved_and_the_verification_goes_on_without_it(solves, parts_api, monkeypatch):  # noqa: F811
    part = case("exam-load-ten-percent-low")
    scripted(monkeypatch, one_stage(part), part["reading"], STUDY)
    client, held = parts_api.client, {"part_map": part["part_map"], "setup": part["setup"]}
    rid = staged(client, part)["id"]
    assert client.post(f"{AT}/{rid}/advance", json={**held, "job_id": solves(part)}).json()["state"] == "waiting"
    left_out = client.post(f"{AT}/{rid}/stages/1/round", json=held).json()["stages"][0]["plan"]
    assert left_out["state"] == "proposed"
    ended = client.post(f"{AT}/{rid}/stages/1/round", json=held)
    assert ended.status_code == 200, ended.text
    at = ended.json()["stages"][0]
    assert at["replaced"] == [left_out["id"]] and at["plan"] is None and at["facts"]["round"] == 2
    assert (ended.json()["state"], at["state"]) == ("done", "done") and at["facts"]["state"] == "cannot match"
    assert any(check["name"] == "mesh" and check["verdict"] == "not run" for check in at["verification"]["rounds"][1]["checks"])
    refused = client.post(f"{PART_PLANS}/{left_out['id']}/approve", json={**held, "base": left_out["base"]})
    assert refused.status_code == 409 and refused.json()["detail"] == PLAN_REPLACED


@needs_test_database
def test_the_stage_reads_the_solve_an_earlier_stage_carried_and_only_the_requesters_own_of_this_model(solves, parts_api, monkeypatch):  # noqa: F811
    part = case("exam-sound")
    ask = "Solve the part. " + part["ask"]
    scripted(monkeypatch, listed(stage(["fea"], "Solve the part", ["Solve the part"]),
                                 stage(["verification"], "Hold the result against the value stated", [part["ask"]])),
             plan(step("solve", "Solve the part")), part["reading"])
    client, held = parts_api.client, {"part_map": part["part_map"], "setup": part["setup"]}
    rid = staged(client, part, ask)["id"]
    solving = client.post(f"{AT}/{rid}/advance", json=held).json()["stages"][0]["plan"]
    assert client.post(f"{PART_PLANS}/{solving['id']}/approve", json={**held, "base": solving["base"]}).status_code == 200
    job = solves(part)
    solve_step = next(s["n"] for s in solving["steps"] if s["tool"] == "solve")
    assert client.post(f"{PART_PLANS}/{solving['id']}/steps/{solve_step}", json={"state": "done", "job": job}).json()["state"] == "done"
    assert client.post(f"{AT}/{rid}/advance", json=held).json()["stages"][0]["state"] == "done"

    # the setup the page sends is not the one that solve was given: nothing is proposed, and the request stays where it was
    other = {**held, "setup": {**part["setup"], "loads": []}}
    moved = client.post(f"{AT}/{rid}/advance", json=other)
    assert moved.status_code == 422 and moved.json()["detail"] == VERIFICATION_OTHER_SETUP, moved.text
    proposed = client.post(f"{AT}/{rid}/advance", json=held)
    assert proposed.status_code == 200, proposed.text
    at = proposed.json()["stages"][1]
    assert at["state"] == "waiting" and at["verification"]["job"] == job, "the solve of the stage before, with no id from the page"
    stranger = {"X-Anisotropy-Actor": "browser", "Cf-Access-Jwt-Assertion": token(email="someone.else@example.com")}
    assert client.post(f"{AT}/{rid}/stages/2/round", json=held, headers=stranger).status_code == 404
    assert client.post(f"{AT}/{rid}/stages/1/round", json=held).status_code == 409
    assert client.post(f"{AT}/{rid}/stages/1/round", json=held).json()["detail"] == VERIFICATION_NOT_HERE


@needs_test_database
def test_with_no_solve_the_stage_stops_with_why_and_a_question_is_kept_in_the_stage_for_the_engineers_answer(solves, parts_api, monkeypatch):  # noqa: F811
    part = case("exam-sound")
    question = {"targets": [], "article": [], "question": "Which value of the result should the model match, and where on the part?"}
    scripted(monkeypatch, one_stage(part), one_stage(part), question, part["reading"])
    client, held = parts_api.client, {"part_map": part["part_map"], "setup": part["setup"]}
    rid = staged(client, part)["id"]
    stopped = client.post(f"{AT}/{rid}/advance", json=held).json()
    assert (stopped["state"], stopped["reason"], stopped["stages"][0]["state"]) == ("stopped", VERIFICATION_NO_SOLVE, "failed")

    rid = staged(client, part)["id"]
    job = solves(part)
    asked = client.post(f"{AT}/{rid}/advance", json={**held, "job_id": job}).json()
    at = asked["stages"][0]
    assert (asked["state"], at["state"], at["note"], at["verification"]["rule"]) == ("waiting", "waiting", question["question"], None)
    assert at["facts"]["state"] == "question"
    not_yet = client.post(f"{AT}/{rid}/stages/1/round", json=held)
    assert not_yet.status_code == 409 and not_yet.json()["detail"] == orchestrator.RULE_NOT_THERE
    answered = client.post(f"{AT}/{rid}/stages/1/change", json={**held, "change": "The movement of the tip, P1."})
    assert answered.status_code == 200, answered.text
    at = answered.json()["stages"][0]
    assert at["note"] is None and at["verification"]["rule"]["schema"] == v.RULE_SCHEMA and at["verification"]["job"] == job
