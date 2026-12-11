"""The Verification agent's two routes (ADR-0221): POST /v1/part-verifications reads an engineer's sentence into a pass rule for a
done solve of theirs, and POST /v1/part-verifications/rounds works one round of the rule sent back. Stand-ins play the setup's checker
and the solve's tool (the tool answers with an exam part's result as the product's own solver made it, tests/fixtures/verification/),
and a stored reading plays the model, so these tests need no solver and no model. They hold the routes to: the rule is proposed and
never compared; a round is code alone and carries the agent's skills; a rule changed since it was proposed, a map or setup other
than the solve's, an unknown solve and an unfinished one are refused with a sentence; and the run record keeps the sentence, the
solve's id and a digest, never the map or the setup."""

from __future__ import annotations

import base64
import copy
import json
import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import coupon_jobs
from anisotropy_api import verification as v
from anisotropy_api.assistant import Reading, TemplateAssistant
from anisotropy_api.coupon_jobs import CouponJobs
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import NO_SUCH_RESULTS, PART_VERIFICATIONS, VERIFICATION_NOT_DONE, VERIFICATION_OTHER_SETUP, app
from anisotropy_api.records import fetch_run
from anisotropy_api.schemas import PartVerificationRequest

from test_part_setup_api import STAND_IN as CHECKER

ROOT = Path(__file__).resolve().parents[2]
CASES = ROOT / "tests" / "fixtures" / "verification"
SOLVES = "/v1/part-solves"
ROUNDS = PART_VERIFICATIONS + "/rounds"
STEP = b"ISO-10303-21;\nHEADER;\n/* a part the test made up */\nENDSEC;\nEND-ISO-10303-21;\n"
client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: the jobs, the checker and the model are the test's own

SOLVER = r'''
"""A stand-in for anisotropy_fea.part_job: it answers with the part-result kept beside it, the study's when a mesh study is asked."""
import argparse, json, pathlib, time
parser = argparse.ArgumentParser()
parser.add_argument("request")
for option in ("--out", "--result", "--progress"):
    parser.add_argument(option, required=True)
args = parser.parse_args()
request = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
here, out = pathlib.Path(__file__).parent, pathlib.Path(args.out)
if request["setup"].get("then") == "WAIT":
    while not (here / "release").exists():
        time.sleep(0.02)
stages = ["check", "mesh", "solve", "read"]
out.mkdir(parents=True, exist_ok=True)
answer = (here / ("study.json" if request.get("mesh_study") else "plain.json")).read_text(encoding="utf-8")
(out / "part-result.json").write_text(answer, encoding="utf-8")
pathlib.Path(args.progress).write_text(json.dumps({"stage": None, "done": stages, "stages": stages, "outputs": {}}))
pathlib.Path(args.result).write_text(json.dumps({"status": "done", "message": "Solved", "coupon": None, "attempt": None, "seconds": 1.0,
                                                 "outputs": {"part_result": str((out / "part-result.json").resolve())},
                                                 "summary": {"elements": 1, "nodes": 4, "walls": 1, "element_size_mm": 10.0, "seconds": 1.0}}))
'''


class Stored:
    """The model, as a reading kept by the test: every call answers it and is counted."""

    def __init__(self, raw: dict | None):
        self.raw, self.asked = raw, []

    def targets(self, view, schema, system):
        self.asked.append((view, schema, system))
        return Reading(copy.deepcopy(self.raw), "claude", "a-model")


def case(name: str) -> dict:
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


@pytest.fixture
def here(tmp_path, monkeypatch):
    """The local API with the setup's checker and the solve's tool as stand-ins; `solve(case)` starts a solve of an exam part and
    answers its id once it is done, with the map and setup it was sent."""
    checker = tmp_path / "studio_stand_in.py"
    checker.write_text(CHECKER, encoding="utf-8")
    live = LiveSolver([sys.executable, str(checker)], tmp_path / "live", 0, timeout_s=5.0, wait_s=5.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    script = tmp_path / "part_job_stand_in.py"
    script.write_text(SOLVER, encoding="utf-8")
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    jobs = CouponJobs(None, lambda job, state, outcome: None, tmp_path / "jobs", part=[sys.executable, str(script)])
    monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)

    def solve(part: dict, study: bool = False, wait: bool = True, **setup_more) -> dict:
        (tmp_path / "plain.json").write_text(json.dumps(part["result"]), encoding="utf-8")
        after = (part.get("after") or {}).get("mesh.study")
        if after is not None:
            (tmp_path / "study.json").write_text(json.dumps(after), encoding="utf-8")
        # the checker's stand-in reads the setup's schema as its word; everything else of the setup is the exam part's own
        sent = {"part_map": part["part_map"], "setup": {**part["setup"], "schema": "READY", **setup_more}}
        answer = client.post(SOLVES, json={"file_base64": base64.b64encode(STEP).decode("ascii"), **sent, **({"mesh_study": True} if study else {})})
        assert answer.status_code == 202, answer.text
        job_id = answer.json()["job_id"]
        deadline = time.monotonic() + 30
        while wait and client.get(f"{SOLVES}/{job_id}").json()["state"] in ("queued", "running"):
            assert time.monotonic() < deadline, "the stand-in solve did not end"
            time.sleep(0.02)
        return {"job_id": job_id, **sent}

    yield solve, tmp_path
    (tmp_path / "release").write_text("go", encoding="utf-8")
    live.close()


def model(monkeypatch, raw: dict | None) -> Stored:
    stored = Stored(raw)
    monkeypatch.setattr(app.state, "assistant", stored, raising=False)
    return stored


def test_a_sentence_becomes_a_rule_to_confirm_and_the_rule_sent_back_is_worked_by_code_alone(here, monkeypatch):
    solve, _ = here
    part = case("exam-sound")
    asked = model(monkeypatch, part["reading"])
    solved = solve(part)
    answer = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "proposed" and body["writer"] == "claude" and body["model"] == "a-model" and body["most_rounds"] == v.MAX_ROUNDS
    assert body["question"] is None and body["problem"] is None and body["run_id"] is None  # recording is off here
    rule = body["rule"]
    assert rule["schema"] == v.RULE_SCHEMA and rule["ask"] == part["ask"] and len(rule["lines"]) == len(part["reading"]["targets"])
    assert "compared" not in rule and "ours" not in json.dumps(rule), "nothing is compared before the engineer confirms the rule"
    assert len(asked.asked) == 1
    view = json.dumps(asked.asked[0][0])
    assert part["ask"] in view and "strength_ratio" not in view.replace("lowest_strength_ratio", ""), "the model is shown names, never the result's values"

    worked = client.post(ROUNDS, json={"rule": rule, **solved})
    assert worked.status_code == 200, worked.text
    assert len(asked.asked) == 1, "a round calls no model"
    found = worked.json()
    assert found["round"]["schema"] == v.ROUND_SCHEMA and found["round"]["n"] == 1 and found["round"]["state"] == "matched"
    assert found["round"]["rule"] == rule["digest"] and all(line["inside"] for line in found["round"]["compared"])
    assert [skill["name"] for skill in found["skills"]] == ["match-is-every-line"]


def test_a_planted_fault_comes_back_as_one_question_with_the_skill_for_it(here, monkeypatch):
    solve, _ = here
    part = case("exam-load-in-newtons")
    model(monkeypatch, part["reading"])
    solved = solve(part)
    rule = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved}).json()["rule"]
    found = client.post(ROUNDS, json={"rule": rule, **solved}).json()
    assert found["round"]["state"] == "ask" and found["round"]["fix"]["key"] == "units" and "unit-factor" in found["round"]["situations"]
    assert "unit-slip" in [skill["name"] for skill in found["skills"]]
    assert all(set(skill) == {"name", "when", "says"} and "Say:" in skill["says"] for skill in found["skills"]), found["skills"]


def test_the_step_a_round_offers_is_run_as_a_solve_and_the_next_round_reads_it(here, monkeypatch):
    """The mesh study a round offers is a solve of the same setup with the study asked: the next round is sent that solve's id and the
    round before, and answers from the study."""
    solve, _ = here
    part = case("exam-load-ten-percent-low")
    model(monkeypatch, part["reading"])
    first = solve(part)
    rule = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **first}).json()["rule"]
    one = client.post(ROUNDS, json={"rule": rule, **first}).json()["round"]
    assert one["state"] == "fix" and one["fix"]["key"] == "mesh.study" and one["fix"]["tool"] == "study"
    studied = solve(part, study=True)
    two = client.post(ROUNDS, json={"rule": rule, **studied, "earlier": [one]})
    assert two.status_code == 200, two.text
    assert two.json()["round"]["n"] == 2 and two.json()["round"]["state"] == "cannot match"
    assert "cannot-match-is-an-answer" in [skill["name"] for skill in two.json()["skills"]]
    ended = client.post(ROUNDS, json={"rule": rule, **studied, "earlier": [one, two.json()["round"]]})
    assert ended.status_code == 422 and "ended" in ended.json()["detail"], ended.text


def test_a_rule_changed_since_it_was_proposed_is_refused(here, monkeypatch):
    solve, _ = here
    part = case("exam-sound")
    model(monkeypatch, part["reading"])
    solved = solve(part)
    rule = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved}).json()["rule"]
    wider = copy.deepcopy(rule)
    wider["targets"][0]["tolerance"] = "within 50 %"
    assert part["ask"].find("within 50 %") < 0
    answer = client.post(ROUNDS, json={"rule": wider, **solved})
    assert answer.status_code == 422, answer.text
    assert "not words of the sentence" in answer.json()["detail"], "a number the engineer's words do not hold is in no rule"
    other = copy.deepcopy(rule)
    other["targets"][0]["source"] = "test" if rule["targets"][0]["source"] != "test" else "reference"  # a reading code can hold, not the one proposed
    changed = client.post(ROUNDS, json={"rule": other, **solved})
    assert changed.status_code == 422 and "changed after it was proposed" in changed.json()["detail"], changed.text
    assert client.post(ROUNDS, json={"rule": {"schema": "another"}, **solved}).status_code == 422
    # a line is what code wrote from the quotes for the engineer to read: a round derives every number again and reads no line
    lines = copy.deepcopy(rule)
    lines["lines"][0] = "Anything passes."
    as_proposed, with_another_line = (client.post(ROUNDS, json={"rule": sent, **solved}).json()["round"] for sent in (rule, lines))
    assert as_proposed == with_another_line and as_proposed["compared"][0]["within"] != "Anything passes."


def test_a_result_is_held_against_a_target_only_with_the_model_that_made_it(here, monkeypatch):
    solve, _ = here
    part = case("exam-sound")
    asked = model(monkeypatch, part["reading"])
    solved = solve(part)
    other = copy.deepcopy(solved)
    other["setup"]["loads"][0]["force_N"] = [0.0, 0.0, 999.0]
    for route, more in ((PART_VERIFICATIONS, {"ask": part["ask"]}), (ROUNDS, {"rule": {"schema": v.RULE_SCHEMA}})):
        answer = client.post(route, json={**more, **other})
        assert answer.status_code == 422 and answer.json()["detail"] == VERIFICATION_OTHER_SETUP, answer.text
        unknown = client.post(route, json={**more, **solved, "job_id": str(uuid.uuid4())})
        assert unknown.status_code == 404 and unknown.json()["detail"] == NO_SUCH_RESULTS, unknown.text
    assert asked.asked == [], "no model is called for a solve that is not the requester's own model"


def test_a_solve_still_running_has_nothing_to_hold_against_a_target(here, monkeypatch):
    solve, tmp_path = here
    part = case("exam-sound")
    asked = model(monkeypatch, part["reading"])
    running = solve(part, wait=False, then="WAIT")
    answer = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **running})
    assert answer.status_code == 409 and answer.json()["detail"] == VERIFICATION_NOT_DONE, answer.text
    assert asked.asked == []
    (tmp_path / "release").write_text("go", encoding="utf-8")


def test_with_no_model_the_answer_is_unavailable_and_a_reading_code_cannot_hold_is_refused_with_why(here, monkeypatch):
    solve, _ = here
    part = case("exam-sound")
    solved = solve(part)
    monkeypatch.setattr(app.state, "assistant", TemplateAssistant(), raising=False)
    body = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved}).json()
    assert body["state"] == "unavailable" and body["rule"] is None and body["writer"] == "template"
    wrong = copy.deepcopy(part["reading"])
    wrong["targets"][0]["value"] = "999 mm"  # a number the sentence does not hold
    asked = model(monkeypatch, wrong)
    refused = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved}).json()
    assert refused["state"] == "refused" and refused["rule"] is None and refused["problem"]
    assert len(asked.asked) == 2 and "reasons" in json.dumps(asked.asked[1][0]), "one more call, with the reasons"
    asks = model(monkeypatch, {"targets": [], "article": [], "question": "Which value should the model match, and where on the part?"})
    question = client.post(PART_VERIFICATIONS, json={"ask": "Is this model right?", **solved}).json()
    assert question["state"] == "question" and question["question"].endswith("?") and question["rule"] is None and len(asks.asked) == 1


def test_the_request_is_bounded_as_the_core_bounds_the_sentence(here, monkeypatch):
    solve, _ = here
    part = case("exam-sound")
    model(monkeypatch, part["reading"])
    solved = solve(part)
    assert PartVerificationRequest.model_fields["ask"].metadata[1].max_length == v.MAX_ASK
    assert client.post(PART_VERIFICATIONS, json={"ask": "x" * (v.MAX_ASK + 1), **solved}).status_code == 422
    assert client.post(PART_VERIFICATIONS, json={"ask": "   ", **solved}).status_code == 422
    assert client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved, "job_id": "not an id"}).status_code == 422
    assert client.post(ROUNDS, json={"rule": {}, **solved, "earlier": [{}] * 9}).status_code == 422


def test_the_run_record_keeps_the_sentence_the_solve_and_a_digest_and_never_the_map_or_the_setup(here, monkeypatch, empty_runs):
    solve, _ = here
    part = case("exam-load-in-newtons")
    model(monkeypatch, part["reading"])
    solved = solve(part)
    monkeypatch.setattr(app.state, "records", empty_runs, raising=False)
    answer = client.post(PART_VERIFICATIONS, json={"ask": part["ask"], **solved})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    run = fetch_run(empty_runs, uuid.UUID(body["run_id"]))
    assert run.endpoint == PART_VERIFICATIONS and run.status == "solved"
    assert run.inputs["ask"] == part["ask"] and run.inputs["job_id"] == solved["job_id"] and len(run.inputs["setup_sha256"]) == 64
    assert run.response == {"state": "proposed", "targets": len(body["rule"]["targets"]), "rule": body["rule"]["digest"], "problem": None}
    worked = client.post(ROUNDS, json={"rule": body["rule"], **solved}).json()
    round_run = fetch_run(empty_runs, uuid.UUID(worked["run_id"]))
    assert round_run.endpoint == ROUNDS and round_run.inputs["rule"] == body["rule"]["digest"] and round_run.inputs["round"] == 1
    assert round_run.inputs.get("ask") is None and round_run.response == {"state": "ask", "n": 1, "fix": "units", "situations": worked["round"]["situations"]}
    refused = client.post(ROUNDS, json={"rule": {"schema": "another"}, **solved})
    assert refused.status_code == 422 and fetch_run(empty_runs, uuid.UUID(refused.headers["X-Anisotropy-Run-Id"])).status == "rejected"
    kept = json.dumps([[r.inputs, r.response, r.error] for r in (run, round_run)])
    assert "anisotropy.part-map.v1" not in kept and "im7-8552" not in kept and "force_N" not in kept and "READY" not in kept
