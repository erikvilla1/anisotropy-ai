"""A part's solve as a job (ADR-0170): POST /v1/part-solves checks the setup against the map first, in a process of its own, exactly as
/v1/part-setups does, and starts no job for a setup that is not ready; a ready one runs in the background like a wing's check (ADR-0119),
one at a time here and through the job queue on the hosted tier, and GET /v1/part-solves/{job} answers it as it stands, the part-result
once done. The STEP file never goes in the job's row: it waits beside it, on the disk here or in the store with the queue, and is removed
from both as the run ends; the run record keeps its size and digest, never the file or a name. Stand-ins play the setup's checker and
the solve's tool, so these tests need neither Gmsh nor CalculiX; fea/tests/test_part_job.py runs the tool itself, and the test at the end
runs both real tools behind the route where Gmsh and CalculiX are installed."""

import base64
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access, coupon_jobs, solver_faults
from anisotropy_api.coupon_jobs import JOBS_PREFIX, PART_INPUT, PART_SOLVE_ENVIRONMENT, CouponJobs, Job, part_job_command, part_solve_environment
from anisotropy_api.live import STEP_ENVIRONMENT, LiveSolver
from anisotropy_api.main import (ENQUEUE_HEADER, NO_SUCH_RESULTS, PART_FIELD_GONE, PART_MODEL_GONE, PART_SOLVE_NOT_STARTED, PART_SOLVE_STOPPED, PART_SOLVE_TOO_LARGE,
                                 SETUP_BUSY, app, job_recorder)
from anisotropy_api.records import fetch_job, fetch_run, insert_job, update_job
from anisotropy_api.schemas import PART_SETUP_LIMIT_BYTES, PART_SOLVE_BODY_LIMIT, STEP_LIMIT_BYTES
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings
from anisotropy_api.storage import input_key, job_output_key

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import TEST_URL, needs_test_database
from memory_store import MemoryStore
from test_part_setup_api import STAND_IN as CHECKER

SOLVES = "/v1/part-solves"
client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: the jobs and the checker are the test's own
STEP = b"ISO-10303-21;\nHEADER;\n/* a part the test made up */\nENDSEC;\nEND-ISO-10303-21;\n"
MAP = {"schema": "anisotropy.part-map.v1", "bodies": [], "walls": [{"id": "W1"}, {"id": "W2"}]}
# what the API process may hold that a part's solve must never be given (ADR-0170 amendment 1, as ADR-0147 for a STEP file's reader)
SECRETS = {"DATABASE_URL": "postgresql://anisotropy:a-password@db.example/anisotropy", "ANTHROPIC_API_KEY": "sk-ant-a-model-key",
           "R2_ACCESS_KEY_ID": "a-store-key-id", "R2_SECRET_ACCESS_KEY": "a-store-secret", "HTTPS_PROXY": "http://someone:a-password@proxy.example:3128",
           "ANISOTROPY_SERVICE_TOKEN": "a-service-token"}
HEADLINE = "Solved: the lowest strength ratio is 37.62 (max_stress) on wall W1, ply 1; the largest displacement is 4.552 mm on wall W1"

SOLVER = r'''
"""A stand-in for anisotropy_fea.part_job: the setup's `then` chooses what it does, and the part-result says what the tool was given."""
import argparse, hashlib, json, os, pathlib, sys, time
parser = argparse.ArgumentParser()
parser.add_argument("request")
for option in ("--out", "--result", "--progress"):
    parser.add_argument(option, required=True)
args = parser.parse_args()
request_path = pathlib.Path(args.request)
request = json.loads(request_path.read_text(encoding="utf-8"))
then, out, result, progress = request["setup"].get("then", "SOLVE"), pathlib.Path(args.out), pathlib.Path(args.result), pathlib.Path(args.progress)
# what it was started with, beside this script, for the test that holds it to the names a STEP file's reader is given (ADR-0170 amendment 1)
pathlib.Path(__file__).with_name("environment.json").write_text(json.dumps(dict(os.environ)))
stages = ["check", "mesh", "solve", "read"]
for done, stage in (([], "check"), (["check"], "mesh"), (["check", "mesh"], "solve")):
    progress.write_text(json.dumps({"stage": stage, "done": done, "stages": stages, "outputs": {}, "coupon": None, "attempt": None}))
if then == "WAIT":
    while not pathlib.Path(__file__).with_name("release").exists():  # beside this script: the solve is given none of the test's names
        time.sleep(0.02)
if then == "CRASH":
    print("Traceback: CalculiX stopped in /srv/jobs/part/model (exit 1)", flush=True)
    sys.exit(1)
if then == "REFUSE":
    result.write_text(json.dumps({"status": "refused", "message": "At 0.3 mm the part's surfaces would take about 44,445 elements, and a solve "
                                  "here takes at most 30,000: give a larger element size", "coupon": None, "attempt": None, "outputs": {},
                                  "seconds": 0.4, "summary": None}))
    sys.exit(2)
step = request_path.parent / request["step"]
seen = {"step": request["step"], "sha256": hashlib.sha256(step.read_bytes()).hexdigest(), "beside": sorted(p.name for p in request_path.parent.iterdir()),
        "element_size_mm": request.get("element_size_mm"), "map": request["part_map"]["schema"]}
out.mkdir(parents=True, exist_ok=True)
answer = {"schema": "anisotropy.part-result.v1", "state": "solved",
          "mesh": {"elements": 40, "nodes": 145, "element_size_mm": 10.0, "element": "S8R", "element_size_from": "the request"},
          "displacement": {"largest_mm": 4.552, "at_mm": [200.0, 10.0, 0.0], "wall": "W1", "vector_mm": [0.0, 0.0, 4.552]},
          "walls": [{"id": "W1", "lowest_strength_ratio": 37.62, "ply": 1, "criterion": "max_stress"}], "supports": [], "loads": [],
          "checks": [{"name": "equilibrium", "passed": True, "says": "balanced"}], "seconds": 0.9, "seen": seen}
if then == "STANDING":  # the answer's own checks read into one standing, as the real job adds it (ADR-0186 amendment 1)
    answer["standing"] = {"schema": "anisotropy.part-standing.v1", "trusted": False, "situations": ["peak-at-singular-point", "unsettled"]}
if then == "EARLY":  # the answer told before the second solver's check ends, as the real job tells it (ADR-0170 amendment 3), then held
    (out / "part-result-early.json").write_text(json.dumps(answer))
    progress.write_text(json.dumps({"stage": "twin", "done": stages, "stages": [*stages, "twin"], "coupon": None, "attempt": None,
                                    "outputs": {"part_result_early": str((out / "part-result-early.json").resolve())}}))
    while not pathlib.Path(__file__).with_name("release").exists():
        time.sleep(0.02)
    answer["checks"].append({"name": "twin", "passed": True, "says": "a second solver agrees"})
(out / "part-result.json").write_text(json.dumps(answer))
outputs = {"part_result": str((out / "part-result.json").resolve())}
if then == "FILES":  # the model as the two files the real tool writes beside its part-result (ADR-0180)
    (out / "part-abaqus.inp").write_text("*Heading\n the made-up part\n")
    (out / "part-ansys.cdb").write_text("/PREP7\n! the made-up part\n")
    outputs.update({"abaqus_model": str((out / "part-abaqus.inp").resolve()), "ansys_model": str((out / "part-ansys.cdb").resolve())})
if then == "FIELD":  # each element's and node's values, as the real tool writes them beside its part-result (ADR-0223)
    (out / "part-field.json").write_text(json.dumps({"schema": "anisotropy.part-field.v1", "analysis": "static", "left_out": []}))
    outputs["result_field"] = str((out / "part-field.json").resolve())
if then == "STUDY":  # a study of a size: the field of each sample solved, as the real tool writes them (ADR-0224); sample 2 was not drawn
    for n in (1, 3):
        (out / f"part-field-sample-{n}.json").write_text(json.dumps({"schema": "anisotropy.part-field.v1", "shows": {"swept": "size", "value": n}}))
        outputs[f"result_field_sample_{n}"] = str((out / f"part-field-sample-{n}.json").resolve())
progress.write_text(json.dumps({"stage": None, "done": stages, "stages": stages, "outputs": {}}))
result.write_text(json.dumps({"status": "done", "message": "Solved: the lowest strength ratio is 37.62 (max_stress) on wall W1, ply 1; the "
                              "largest displacement is 4.552 mm on wall W1", "coupon": None, "attempt": None,
                              "outputs": outputs, "seconds": 1.2,
                              "summary": {"elements": 40, "nodes": 145, "walls": 1, "element_size_mm": 10.0, "seconds": 0.9}}))
'''


def sent(word: str = "READY", then: str | None = None, step: bytes = STEP, **more) -> dict:
    """A request: the file, a map and a setup whose schema tells the checker what to answer and whose `then` tells the solve's tool."""
    setup = {"schema": word, **({} if then is None else {"then": then})}
    return {"file_base64": base64.b64encode(step).decode("ascii"), "part_map": MAP, "setup": setup, **more}


@pytest.fixture
def checker(tmp_path, monkeypatch):
    stand_in = tmp_path / "studio_stand_in.py"
    stand_in.write_text(CHECKER, encoding="utf-8")
    live = LiveSolver([sys.executable, str(stand_in)], tmp_path / "live", 0, timeout_s=5.0, wait_s=5.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    yield live
    live.close()


@pytest.fixture
def stand_in(tmp_path) -> list[str]:
    script = tmp_path / "part_job_stand_in.py"
    script.write_text(SOLVER, encoding="utf-8")
    return [sys.executable, str(script)]


@pytest.fixture
def here(tmp_path, monkeypatch, checker, stand_in):
    """The local API: this process runs each solve itself, one at a time, with no table and no store."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    jobs = CouponJobs(None, lambda job, state, outcome: None, tmp_path / "jobs", part=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)
    return jobs, tmp_path


def ended(job_id: str, through: TestClient = client) -> dict:
    deadline = time.monotonic() + 30
    while True:
        status = through.get(f"{SOLVES}/{job_id}").json()
        if status["state"] not in ("queued", "running"):
            return status
        assert time.monotonic() < deadline, f"the solve {job_id} is still {status['state']} after 30 s"
        time.sleep(0.02)


def test_a_solve_runs_in_the_background_and_its_part_result_comes_back_with_its_status(here):
    jobs, _ = here
    answer = client.post(SOLVES, json=sent(element_size_mm=10))
    assert answer.status_code == 202, answer.text
    body = answer.json()
    assert answer.headers["Location"] == f"{SOLVES}/{body['job_id']}" and ENQUEUE_HEADER not in answer.headers
    assert body["state"] == "running" and body["result"] is None and body["problem"] is None
    status = ended(body["job_id"])
    assert status["state"] == "done" and status["stages_done"] == ["check", "mesh", "solve", "read"] and status["stage"] is None
    assert status["message"] == HEADLINE and status["problem"] is None and status["run_id"] is None  # recording is off here
    result = status["result"]
    assert result["schema"] == "anisotropy.part-result.v1" and result["walls"][0]["lowest_strength_ratio"] == 37.62
    # the tool was given the file as sent, as part.step beside its request, the size asked for and the map
    assert result["seen"] == {"step": "part.step", "sha256": hashlib.sha256(STEP).hexdigest(), "beside": ["part.step", "request.json"],
                              "element_size_mm": 10, "map": "anisotropy.part-map.v1"}
    job = jobs.get(uuid.UUID(body["job_id"]))
    assert job.inputs == {"kind": "part_solve", "bytes": len(STEP), "sha256": hashlib.sha256(STEP).hexdigest(),
                          "setup_sha256": job.inputs["setup_sha256"], "element_size_mm": 10.0, "mesh_study": False, "walls": 2,
                          "regions": 1}


def test_the_solve_opens_the_file_with_none_of_the_services_keys(here, monkeypatch):
    """The file is someone else's and the kernel that opens it is large (ADR-0170 amendment 1): the solve is given what a STEP file's
    reader is given (`step_environment`, ADR-0147) and where CalculiX is and the machine's memory, and nothing else the API process
    holds: no database address, no model key, no store key, no proxy, no token."""
    _, tmp_path = here
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("ANISOTROPY_CCX", "/opt/calculix/ccx")
    monkeypatch.setenv("ANISOTROPY_SOLVER_MEMORY_GIB", "8")
    assert ended(client.post(SOLVES, json=sent()).json()["job_id"])["state"] == "done"
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    for name, value in SECRETS.items():
        assert name not in given and value not in given.values(), f"{name} reached the solve"
    assert set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}, set(given) - STEP_ENVIRONMENT - PART_SOLVE_ENVIRONMENT
    assert given["ANISOTROPY_CCX"] == "/opt/calculix/ccx" and given["ANISOTROPY_SOLVER_MEMORY_GIB"] == "8" and given["PYTHONIOENCODING"] == "utf-8"
    assert given.get("PATH") == os.environ.get("PATH")
    kept = part_solve_environment({**SECRETS, "PATH": "/usr/bin", "UV_FROZEN": "1", "ANISOTROPY_CCX": "/opt/ccx", "UV_INDEX_URL": "https://someone:a-password@index.example"})
    assert kept == {"PATH": "/usr/bin", "UV_FROZEN": "1", "ANISOTROPY_CCX": "/opt/ccx", "PYTHONIOENCODING": "utf-8"}
    assert not [name for name in PART_SOLVE_ENVIRONMENT if any(word in name for word in ("KEY", "TOKEN", "SECRET", "PASSWORD", "URL", "PROXY", "DATABASE"))]

def test_the_file_and_the_request_are_removed_from_the_disk_once_the_run_ends_and_the_result_stays(here):
    jobs, _ = here
    body = client.post(SOLVES, json=sent()).json()
    assert ended(body["job_id"])["state"] == "done"
    job = jobs.get(uuid.UUID(body["job_id"]))
    assert not (job.folder / PART_INPUT).exists()
    assert (job.folder / "model" / "part-result.json").is_file() and ended(body["job_id"])["result"] is not None
    assert not any(job.folder.rglob("*.step")) and b"ISO-10303-21" not in b"".join(p.read_bytes() for p in job.folder.rglob("*") if p.is_file())


def test_a_setup_that_is_not_ready_is_answered_422_with_its_check_and_no_job_starts(here):
    jobs, _ = here
    answer = client.post(SOLVES, json=sent("INCOMPLETE"))
    assert answer.status_code == 422
    detail = answer.json()["detail"]
    assert detail["state"] == "incomplete" and detail["problem"] == "The setup is not ready to solve: its check lists 1 problem"
    assert detail["check"]["problems"] == [{"where": "W2", "says": "W2 (Stiffener) is in no region, so it has no layup yet: put it in a region"}]
    refused = client.post(SOLVES, json=sent("REFUSED"))
    assert refused.status_code == 422
    assert refused.json()["detail"] == {"state": "refused", "problem": "The setup's regions are not a list.", "check": None}
    assert jobs.jobs == {}, "no job started"


def test_a_sweep_goes_to_the_job_as_sent_and_one_with_a_mesh_study_or_one_value_is_refused(here, monkeypatch):
    """ADR-0171 amendment 7: a sweep of listed values travels in the job's request; a mesh study beside it, a single value or a sweep
    of a thickness with no walls is refused 422 before anything is checked or started."""
    jobs, _ = here
    given = []
    start = CouponJobs.start_part_solve

    def spy(self, *args, **kwargs):
        given.append(kwargs.get("sweep"))
        return start(self, *args, **kwargs)

    monkeypatch.setattr(CouponJobs, "start_part_solve", spy)
    sweep = {"what": "total_thickness", "walls": ["W1"], "values": [1.0, 2.0, 4.0]}
    assert ended(client.post(SOLVES, json=sent(sweep=sweep)).json()["job_id"])["state"] == "done"
    assert given == [sweep]
    for wrong in ({"sweep": sweep, "mesh_study": True}, {"sweep": {**sweep, "values": [1.0]}},
                  {"sweep": {"what": "total_thickness", "values": [1.0, 2.0]}}, {"sweep": {"what": "load", "load": "L1", "values": [1.0, 1.0]}},
                  {"sweep": {**sweep, "values": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0]}}, {"sweep": {**sweep, "values": [-1.0, 2.0]}},
                  {"sweep": {**sweep, "size": "hole_d_mm"}}):
        assert client.post(SOLVES, json=sent(**wrong)).status_code == 422, wrong
    assert len(given) == 1


def test_a_study_of_a_size_goes_to_the_job_with_its_description_and_rules_and_a_study_missing_either_is_refused(here, monkeypatch):
    """ADR-0224: a study of a size travels in the job's request as a sweep does, its description and its rules as sent (the rules left
    out stay out); up to ten values, any finite number (an angle may be 0 or below). One with no size or no description, an unknown
    rule, a rule of 0 or eleven values is refused 422 before anything is checked or started."""
    jobs, _ = here
    given = []
    start = CouponJobs.start_part_solve

    def spy(self, *args, **kwargs):
        given.append(kwargs.get("sweep"))
        return start(self, *args, **kwargs)

    monkeypatch.setattr(CouponJobs, "start_part_solve", spy)
    description = {"schema": "anisotropy.drawn-part.v2", "sizes": {"hole_d_mm": 20.0}, "features": []}
    study = {"what": "size", "size": "hole_d_mm", "description": description, "rules": {"least_web_mm": 11.0},
             "values": [-5.0, 0.0, 10.0, 16.0, 22.0, 26.0, 30.0, 32.0, 34.0, 36.0]}
    assert ended(client.post(SOLVES, json=sent(sweep=study)).json()["job_id"])["state"] == "done"
    assert given == [study]
    for wrong in ({key: value for key, value in study.items() if key != "size"}, {key: value for key, value in study.items() if key != "description"},
                  {**study, "rules": {"least_mass_g": 1.0}}, {**study, "rules": {"least_web_mm": 0.0}}, {**study, "values": [*study["values"], 38.0]},
                  {**study, "walls": ["W1"]}):
        assert client.post(SOLVES, json=sent(sweep=wrong)).status_code == 422, wrong
    assert len(given) == 1


def test_the_checker_is_given_the_map_and_the_setup_as_part_setups_gives_them(here, monkeypatch):
    asked = []
    check = LiveSolver.check_part_setup

    def spy(self, content):
        asked.append(json.loads(content))
        return check(self, content)

    monkeypatch.setattr(LiveSolver, "check_part_setup", spy)
    assert ended(client.post(SOLVES, json=sent()).json()["job_id"])["state"] == "done"
    assert asked == [{"part_map": MAP, "setup": {"schema": "READY"}}], "the map and the setup alone: the file is not the check's"


def test_a_request_past_its_size_is_refused_before_anything_is_checked_or_started(here):
    jobs, _ = here
    too_big = client.post(SOLVES, json=sent(step=b"M" * (STEP_LIMIT_BYTES + 1)))
    assert too_big.status_code == 413 and too_big.json()["detail"] == PART_SOLVE_TOO_LARGE
    declared = client.post(SOLVES, content=b"{}", headers={"Content-Type": "application/json", "Content-Length": str(PART_SOLVE_BODY_LIMIT + 1)})
    assert declared.status_code == 413
    padded = client.post(SOLVES, json={**sent(), "part_map": {**MAP, "pad": "M" * PART_SETUP_LIMIT_BYTES}})
    assert padded.status_code == 413
    assert client.post(SOLVES, json={**sent(), "file_base64": "not base64 at all!"}).status_code == 422
    assert client.post(SOLVES, json=sent(element_size_mm=0)).status_code == 422
    assert client.post(SOLVES, json={**sent(), "name": "bracket.step"}).status_code == 422, "the file's name is not asked for"
    assert jobs.jobs == {}


def test_a_refusal_is_failed_with_the_solves_sentence_and_a_stop_says_what_to_do_never_the_cause(here):
    jobs, _ = here
    refused = ended(client.post(SOLVES, json=sent(then="REFUSE")).json()["job_id"])
    assert refused["state"] == "failed" and refused["result"] is None and refused["problem"] == refused["message"] == (
        "At 0.3 mm the part's surfaces would take about 44,445 elements, and a solve here takes at most 30,000: give a larger element size")
    stopped = ended(client.post(SOLVES, json=sent(then="CRASH")).json()["job_id"])
    assert stopped["state"] == "stopped" and stopped["message"] == PART_SOLVE_STOPPED and stopped["problem"] is None
    for job in jobs.jobs.values():
        assert not (job.folder / PART_INPUT).exists(), "removed whatever the run's end"


def test_a_done_solves_result_field_comes_back_as_the_tool_wrote_it_and_never_before_it_is_done(here):
    """ADR-0223: each element's and node's values the solve's tool wrote beside its part-result, read with no model asked; never while
    the solve runs or after it failed, and a solve that kept none says to solve again."""
    jobs, tmp_path = here
    done = ended(client.post(SOLVES, json=sent(then="FIELD")).json()["job_id"])
    assert done["state"] == "done"
    field = client.get(f"{SOLVES}/{done['job_id']}/field")
    assert field.status_code == 200 and field.headers["content-type"].startswith("application/json")
    assert field.json() == {"schema": "anisotropy.part-field.v1", "analysis": "static", "left_out": []}
    older = ended(client.post(SOLVES, json=sent()).json()["job_id"])  # a solve whose tool wrote no field
    gone = client.get(f"{SOLVES}/{older['job_id']}/field")
    assert gone.status_code == 404 and gone.json()["detail"] == PART_FIELD_GONE
    refused = ended(client.post(SOLVES, json=sent(then="REFUSE")).json()["job_id"])
    assert client.get(f"{SOLVES}/{refused['job_id']}/field").status_code == 409
    running = client.post(SOLVES, json=sent(then="WAIT")).json()
    assert client.get(f"{SOLVES}/{running['job_id']}/field").status_code == 409
    (tmp_path / "release").touch()
    ended(running["job_id"])
    assert client.get(f"{SOLVES}/{uuid.uuid4()}/field").json()["detail"] == NO_SUCH_RESULTS


def test_a_studys_sample_field_comes_back_by_its_number_and_a_sample_not_solved_is_gone(here):
    """ADR-0224: `sample` reads the field of that sample of a study, counted from 1; a sample that was not solved kept none (404), and
    a number outside 1 to 10 is refused 422."""
    done = ended(client.post(SOLVES, json=sent(then="STUDY")).json()["job_id"])
    assert done["state"] == "done"
    first = client.get(f"{SOLVES}/{done['job_id']}/field", params={"sample": 3})
    assert first.status_code == 200 and first.json()["shows"] == {"swept": "size", "value": 3}
    gone = client.get(f"{SOLVES}/{done['job_id']}/field", params={"sample": 2})
    assert gone.status_code == 404 and gone.json()["detail"] == PART_FIELD_GONE
    for wrong in (0, 11):
        assert client.get(f"{SOLVES}/{done['job_id']}/field", params={"sample": wrong}).status_code == 422


def test_a_done_solves_model_comes_back_as_the_abaqus_and_ansys_files_the_tool_wrote_and_never_before_it_is_done(here):
    """ADR-0180: the files the solve's tool wrote beside its part-result, as files to save; never a STEP file (the part came as one), never
    while the solve runs or after it failed, and a solve that kept none says to solve again."""
    jobs, tmp_path = here
    done = ended(client.post(SOLVES, json=sent(then="FILES")).json()["job_id"])
    assert done["state"] == "done"
    abaqus = client.get(f"{SOLVES}/{done['job_id']}/model", params={"program": "abaqus"})
    assert abaqus.status_code == 200 and abaqus.text == "*Heading\n the made-up part\n"
    assert abaqus.headers["content-disposition"] == 'attachment; filename="part-abaqus.inp"' and abaqus.headers["content-type"].startswith("text/plain")
    ansys = client.get(f"{SOLVES}/{done['job_id']}/model", params={"program": "ansys"})
    assert ansys.status_code == 200 and ansys.text == "/PREP7\n! the made-up part\n" and ansys.headers["content-disposition"].endswith('"part-ansys.cdb"')
    step = client.get(f"{SOLVES}/{done['job_id']}/model", params={"program": "step"})
    assert step.status_code == 422 and "the STEP file it came from" in step.json()["detail"]
    older = ended(client.post(SOLVES, json=sent()).json()["job_id"])  # a solve whose tool wrote no files
    gone = client.get(f"{SOLVES}/{older['job_id']}/model", params={"program": "abaqus"})
    assert gone.status_code == 404 and gone.json()["detail"] == PART_MODEL_GONE
    refused = ended(client.post(SOLVES, json=sent(then="REFUSE")).json()["job_id"])
    assert client.get(f"{SOLVES}/{refused['job_id']}/model", params={"program": "abaqus"}).status_code == 409
    running = client.post(SOLVES, json=sent(then="WAIT")).json()
    assert client.get(f"{SOLVES}/{running['job_id']}/model", params={"program": "abaqus"}).status_code == 409
    (tmp_path / "release").touch()
    ended(running["job_id"])
    assert client.get(f"{SOLVES}/{uuid.uuid4()}/model", params={"program": "abaqus"}).json()["detail"] == NO_SUCH_RESULTS


def test_one_solve_at_a_time_here_and_another_jobs_id_is_not_a_solve(here):
    jobs, tmp_path = here
    first = client.post(SOLVES, json=sent(then="WAIT")).json()
    second = client.post(SOLVES, json=sent())
    assert second.status_code == 409 and second.json()["detail"] == "Another analysis is running. Wait for it to finish, then run this one."
    (tmp_path / "release").touch()
    assert ended(first["job_id"])["state"] == "done"
    other = Job(uuid.uuid4(), "studio", {"kind": "wing", "wing": "W"}, None, dt.datetime.now(dt.timezone.utc), state="done")
    jobs.jobs[other.id] = other  # a wing's check, by its id, is no part's solve
    nothing = client.get(f"{SOLVES}/{other.id}")
    assert nothing.status_code == 404 and nothing.json()["detail"] == NO_SUCH_RESULTS
    assert client.get(f"{SOLVES}/{uuid.uuid4()}").json()["detail"] == NO_SUCH_RESULTS


def test_without_the_solves_tool_or_while_the_checkers_are_busy_nothing_starts(tmp_path, monkeypatch, checker):
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", part=None), raising=False)
    answer = client.post(SOLVES, json=sent())
    assert answer.status_code == 503 and answer.json()["detail"] == PART_SOLVE_NOT_STARTED
    with checker.one_read_of("someone@example.com"):
        monkeypatch.setattr("anisotropy_api.main._email", lambda request: "someone@example.com")
        busy = client.post(SOLVES, json=sent())
    assert busy.status_code == 429 and busy.json()["detail"] == SETUP_BUSY


@pytest.fixture
def behind_access(here, monkeypatch):
    """Access in front of the API: each request is a signed-in person's."""
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    return here


def test_a_person_sees_only_their_own_solves(behind_access):
    mine = {access.HEADER: token(email="engineer@example.com")}
    theirs = {access.HEADER: token(email="someone.else@example.com")}
    started = client.post(SOLVES, json=sent(), headers=mine)
    assert started.status_code == 202, started.text
    job_id = started.json()["job_id"]
    deadline = time.monotonic() + 30
    while client.get(f"{SOLVES}/{job_id}", headers=mine).json()["state"] in ("queued", "running"):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    assert client.get(f"{SOLVES}/{job_id}", headers=mine).json()["state"] == "done"
    stranger = client.get(f"{SOLVES}/{job_id}", headers=theirs)
    assert stranger.status_code == 404 and stranger.json()["detail"] == NO_SUCH_RESULTS  # the words of an id there is none of
    assert client.get(f"{SOLVES}/{uuid.uuid4()}", headers=theirs).json() == stranger.json()


# ------------------------------------------------------------------------------------------- through the job queue (ADR-0056)

def early_answer(job_id) -> dict:
    """The solve's status once it gives its answer early."""
    deadline = time.monotonic() + 30
    while True:
        status = client.get(f"{SOLVES}/{job_id}").json()
        if status.get("early") is not None:
            return status
        assert status["state"] in ("queued", "running") and time.monotonic() < deadline, status
        time.sleep(0.02)


def test_a_running_solve_gives_its_answer_before_its_second_solvers_check_ends_and_the_result_only_once_done(here):
    """ADR-0170 amendment 3: while the job's last stage runs, its status carries the answer as the solve left it; the result stays
    empty until the job is done, and then the early answer is gone from the status."""
    _, tmp_path = here
    started = client.post(SOLVES, json=sent(then="EARLY")).json()
    assert "early" not in started
    status = early_answer(started["job_id"])
    assert status["state"] == "running" and status["stage"] == "twin" and status["result"] is None
    assert status["early"]["walls"][0]["lowest_strength_ratio"] == 37.62 and [c["name"] for c in status["early"]["checks"]] == ["equilibrium"]
    (tmp_path / "release").touch()
    done = ended(started["job_id"])
    assert done["state"] == "done" and "early" not in done and [c["name"] for c in done["result"]["checks"]] == ["equilibrium", "twin"]


@pytest.fixture
def queue(tmp_path, monkeypatch, empty_runs, checker, stand_in):
    """The API's container (`queue`, with the hosted tier's per-person limit) and one solver container sharing one store and the test
    database, the stand-in as the solve's tool."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    monkeypatch.setattr(coupon_jobs, "HEARTBEAT_S", 0.05)
    store = MemoryStore()
    monkeypatch.setattr(app.state, "records", empty_runs, raising=False)  # the receipts go to the test database
    recorder = job_recorder(app)
    front = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "api" / "jobs", store=store, table=empty_runs, role="queue", per_day=10,
                       part=stand_in)
    solver = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "solver" / "jobs", store=store, table=empty_runs, role="solver", part=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", front, raising=False)
    return front, solver, store, empty_runs


def finished(table, job, state: str = "done") -> None:
    deadline = time.monotonic() + 30
    while job.state != state or fetch_job(table, job.id).state != state:
        assert time.monotonic() < deadline, f"the solve is {job.state} after 30 s"
        time.sleep(0.02)


@needs_test_database
def test_through_the_queue_the_file_waits_in_the_store_never_the_row_and_is_gone_once_the_solver_ends(queue):
    front, solver, store, table = queue
    answer = client.post(SOLVES, json=sent(element_size_mm=10.0))
    assert answer.status_code == 202 and answer.headers[ENQUEUE_HEADER] == answer.json()["job_id"] and answer.json()["state"] == "queued"
    job_id = uuid.UUID(answer.json()["job_id"])
    row = fetch_job(table, job_id)
    assert row.state == "queued" and front.jobs == {} and row.source == input_key(str(job_id), "request.json")
    assert row.inputs == {"kind": "part_solve", "bytes": len(STEP), "sha256": hashlib.sha256(STEP).hexdigest(),
                          "setup_sha256": row.inputs["setup_sha256"], "element_size_mm": 10.0, "mesh_study": False, "walls": 2,
                          "regions": 1}
    written = json.dumps([row.inputs, row.options, row.source, row.message])
    assert "ISO-10303" not in written and base64.b64encode(STEP).decode() not in written and "anisotropy.part-map.v1" not in written
    assert set(store.objects) == {input_key(str(job_id), "part.step"), input_key(str(job_id), "request.json")}
    assert store.objects[input_key(str(job_id), "part.step")][0] == STEP
    assert client.get(f"{SOLVES}/{job_id}").json()["message"] == "queued"
    again = client.post(SOLVES, json=sent())
    assert again.status_code == 429 and "still waiting to start" in again.json()["detail"], "one at a time per person"
    job = solver.take(job_id)
    finished(table, job)
    assert set(store.objects) == {job_output_key(str(job_id), "part-result.json")}, "the inputs are gone, the part-result stays"
    assert not (job.folder / PART_INPUT).exists() and not any(job.folder.rglob("*.step"))
    status = client.get(f"{SOLVES}/{job_id}").json()
    assert status["state"] == "done" and status["message"] == HEADLINE and status["result"]["seen"]["sha256"] == hashlib.sha256(STEP).hexdigest()
    run = fetch_run(table, uuid.UUID(status["run_id"]))
    assert run.endpoint == SOLVES and run.status == "solved" and run.inputs == row.inputs
    # with the solver faults its build has fixed (ADR-0222 amendment 4), by which a job closed on it is told from one solved before a fix
    assert run.response == {"state": "done", "walls": 2, "regions": 1, "elements": 40, "seconds": 1.2, "job_id": str(job_id),
                            "faults_fixed": solver_faults.fixed_here()}
    kept = json.dumps([run.inputs, run.response, run.error])
    assert "part.step" not in kept and "request.json" not in kept and "ISO-10303" not in kept and "anisotropy.part-map.v1" not in kept


@needs_test_database
def test_through_the_queue_the_early_answer_is_read_from_the_store_while_the_solver_runs_and_is_gone_from_it_once_the_run_ends(queue, tmp_path, monkeypatch):
    front, solver, store, table = queue
    monkeypatch.setattr(coupon_jobs, "LOOK_S", 0.05)
    job_id = uuid.UUID(client.post(SOLVES, json=sent(then="EARLY")).json()["job_id"])
    job = solver.take(job_id)
    status = early_answer(job_id)  # the API's container has no file of the job: the row lists the early answer, the store holds it
    assert status["state"] == "running" and status["stage"] == "twin" and status["result"] is None
    assert status["early"]["displacement"]["largest_mm"] == 4.552
    assert input_key(str(job_id), coupon_jobs.PART_EARLY) in store.objects and fetch_job(table, job_id).stored == {
        coupon_jobs.PART_EARLY_KEY: input_key(str(job_id), coupon_jobs.PART_EARLY)}
    (tmp_path / "release").touch()
    finished(table, job)
    assert set(store.objects) == {job_output_key(str(job_id), "part-result.json")}, "the early answer went with the inputs"
    done = client.get(f"{SOLVES}/{job_id}").json()
    assert done["state"] == "done" and "early" not in done and done["result"]["checks"][-1]["name"] == "twin"
    row = fetch_job(table, job_id)
    assert coupon_jobs.PART_EARLY_KEY not in row.stored and coupon_jobs.PART_EARLY_KEY not in row.outputs


@needs_test_database
def test_through_the_queue_the_solver_opens_the_file_with_none_of_the_services_keys(queue, tmp_path, monkeypatch):
    """The solver container holds the database address and the store's keys (worker/routing.ts): the part's solve it starts is given
    none of them (ADR-0170 amendment 1)."""
    _, solver, _, table = queue
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    job_id = uuid.UUID(client.post(SOLVES, json=sent()).json()["job_id"])
    finished(table, solver.take(job_id))
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    assert [name for name in SECRETS if name in given] == [] and [value for value in SECRETS.values() if value in given.values()] == []
    assert set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}

@needs_test_database
def test_through_the_queue_a_refusal_and_the_per_job_timeout_both_remove_the_file(queue):
    front, solver, store, table = queue
    job_id = uuid.UUID(client.post(SOLVES, json=sent(then="REFUSE")).json()["job_id"])
    finished(table, solver.take(job_id), "refused")
    status = client.get(f"{SOLVES}/{job_id}").json()
    assert status["state"] == "failed" and status["problem"].endswith("give a larger element size") and store.objects == {}
    run = fetch_run(table, uuid.UUID(status["run_id"]))
    assert run.status == "rejected" and run.error == status["problem"] and run.response is None and run.inputs == fetch_job(table, job_id).inputs
    job_id = uuid.UUID(client.post(SOLVES, json=sent(then="WAIT")).json()["job_id"])
    job = solver.take(job_id)
    deadline = time.monotonic() + 30
    while job.process is None:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    solver.stop(job_id, "the job ran longer than the 12 minutes allowed")
    finished(table, job, "stopped")
    status = client.get(f"{SOLVES}/{job_id}").json()
    assert status["state"] == "stopped" and status["message"] == PART_SOLVE_STOPPED and store.objects == {}
    assert not (job.folder / PART_INPUT).exists()


@needs_test_database
def test_a_solve_swept_as_stale_has_its_file_removed_by_the_sweep_with_no_one_asking_after_it(queue, tmp_path):
    """A queued job no solver took is swept after an hour, a running one whose solver went silent after two minutes (`sweep_stale`):
    the sweep that stops each row removes its file and its request from the store, though nobody reads the job again. Another kind of
    job's input stays where it is."""
    front, solver, store, table = queue
    lost = uuid.UUID(client.post(SOLVES, json=sent()).json()["job_id"])
    silent = uuid.UUID(client.post(SOLVES, json=sent(), headers={"X-Anisotropy-Actor": "browser"}).json()["job_id"])
    other = uuid.uuid4()
    now = dt.datetime.now(dt.timezone.utc)
    insert_job(table, job_id=other, actor="test", user_email=None, inputs={"kind": "wing"}, process="p", state="queued",
               started_at=now - dt.timedelta(hours=2))
    (tmp_path / "wing.json").write_text("{}", encoding="utf-8")
    store.put(input_key(str(other), "wing.json"), tmp_path / "wing.json", "application/json")
    assert len(store.objects) == 5
    update_job(table, lost, started_at=now - dt.timedelta(hours=2))
    update_job(table, silent, state="running", heartbeat_at=now - dt.timedelta(minutes=5))
    assert front.sweep(force=True) == 3
    assert [fetch_job(table, job_id).state for job_id in (lost, silent, other)] == ["stopped"] * 3
    assert set(store.objects) == {input_key(str(other), "wing.json")}


@needs_test_database
def test_a_stopped_solve_whose_file_is_still_stored_has_it_removed_when_it_is_next_read(queue):
    """A delete the sweep could not make (the store failed then) leaves the file; the next read of the stopped job removes it."""
    front, solver, store, table = queue
    job_id = uuid.UUID(client.post(SOLVES, json=sent()).json()["job_id"])
    assert len(store.objects) == 2
    update_job(table, job_id, state="stopped", message="no solver took this job up in 60 minutes; start it again")
    status = client.get(f"{SOLVES}/{job_id}").json()
    assert status["state"] == "stopped" and status["message"] == PART_SOLVE_STOPPED and store.objects == {}


@needs_test_database
def test_a_solve_left_running_by_a_process_that_stopped_has_its_file_removed_as_the_next_one_starts(empty_runs, tmp_path, monkeypatch):
    """The local API runs each job in a jobs folder of its own process, in the temporary folder. A process that stopped mid-run leaves
    its row running and that folder behind; the next process's start stops the row (`stop_orphans`) and removes the part's file and
    request the stopped one left (`forget_ended`), and nothing of another kind of job."""
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    earlier = tmp_path / f"{JOBS_PREFIX}k3x9q1"
    part, wing = uuid.uuid4(), uuid.uuid4()
    for job_id, kind in ((part, "part_solve"), (wing, "wing")):
        insert_job(empty_runs, job_id=job_id, actor="test", user_email=None, inputs={"kind": kind}, process="an earlier process",
                   started_at=dt.datetime.now(dt.timezone.utc))
        (earlier / str(job_id) / PART_INPUT).mkdir(parents=True)
        (earlier / str(job_id) / PART_INPUT / "part.step").write_bytes(STEP)
    with TestClient(app, headers={"X-Anisotropy-Actor": "test"}):  # the API's start
        assert [fetch_job(empty_runs, job_id).state for job_id in (part, wing)] == ["stopped", "stopped"]
        assert not (earlier / str(part) / PART_INPUT).exists() and (earlier / str(part)).is_dir()
        assert (earlier / str(wing) / PART_INPUT / "part.step").read_bytes() == STEP


# ------------------------------------------------------------------------------------------- the real tools behind the route

FEA = Path(__file__).resolve().parents[2] / "fea"
READY = (bool(list((FEA / ".venv").glob("lib/python*/site-packages/gmsh*"))) and part_job_command() is not None
         and coupon_jobs.shutil.which("ccx") is not None)
DRAW_STRIP = (  # a 120 x 40 mm surface drawn with Gmsh's OpenCASCADE and written as a STEP file, as a CAD program hands one over
    "import sys, gmsh; gmsh.initialize(); gmsh.option.setNumber('General.Terminal', 0); gmsh.model.add('strip'); "
    "gmsh.model.occ.addRectangle(0, 0, 0, 120, 40); gmsh.model.occ.synchronize(); gmsh.write(sys.argv[1]); gmsh.finalize()")


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_surface_part_is_mapped_set_up_and_solved_as_a_job_by_the_real_tools(tmp_path, monkeypatch):
    """A 120 x 40 mm strip drawn as a surface, read into a map by the real reader, given [0/90]s IM7/8552, clamped at one end and pulled
    1000 N along its length at the other, checked ready by the real checker and solved through this route by the solve's own tool: its
    part-result balances, and its clamp holds the load (the numbers are the fea package's tests' to judge)."""
    uv = shutil.which("uv")
    drawn = subprocess.run([uv, "run", "--project", str(FEA), "--no-sync", "python", "-c", DRAW_STRIP, str(tmp_path / "strip.step")],
                           capture_output=True, text=True, timeout=120)
    assert drawn.returncode == 0, drawn.stderr
    encoded = base64.b64encode((tmp_path / "strip.step").read_bytes()).decode("ascii")
    live = LiveSolver([uv, "run", "--project", str(FEA), "--no-sync", "python", str(coupon_jobs.STUDIO), "--root", str(tmp_path / "coupons")],
                      tmp_path / "live", 0, timeout_s=60.0, wait_s=60.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", part=part_job_command()), raising=False)
    try:
        mapped = client.post("/v1/part-maps", json={"file_base64": encoded}).json()["map"]
        (wall,) = mapped["walls"]
        edges = sorted(wall["edges"], key=lambda edge: edge["centre_mm"][0])
        setup = {"schema": "anisotropy.part-setup.v1",
                 "regions": [{"id": "R1", "name": "Strip", "walls": [wall["id"]], "zero_degrees": [1, 0, 0],
                              "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in (0, 90, 90, 0)]}],
                 "supports": [{"id": "S1", "on": [{"wall": wall["id"], "edge": edges[0]["id"]}], "holds": "clamped"}],
                 "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": wall["id"], "edge": edges[-1]["id"]}], "force_N": [1000, 0, 0]}]}
        answer = client.post(SOLVES, json={"file_base64": encoded, "part_map": mapped, "setup": setup, "element_size_mm": 10})
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 300
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            time.sleep(0.5)
            status = client.get(f"{SOLVES}/{status['job_id']}").json()
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    # 40 mm wide at 10 mm, the strip is narrower than 21 elements: our shell lays it in 22 rows across, 12 along (ADR-0182 amendment 9);
    # the whole mesh is then refined until the displacement settles, to 4.44 mm, 48 rows across and 28 along (amendment 10)
    assert result["schema"] == "anisotropy.part-result.v1" and result["state"] == "solved" and result["mesh"]["elements"] == 1344
    assert result["mesh"]["rows_across"] == {wall["id"]: 48} and "displacement" in [c["name"] for c in result["checks"]]
    # our own shell answers a part with no hole, and CalculiX checks it on the same mesh, the last of its checks (ADR-0182 amendment 4)
    assert result["solver"]["name"] == "our shell" and result["checks"][-1]["name"] == "twin"
    # every check passes, the curved walls' estimate among them (ADR-0182 amendment 12): a flat strip lets nothing go
    assert [check["passed"] for check in result["checks"]] == [True] * 7 and {"curved walls", "buckling"} < {c["name"] for c in result["checks"]}, result["checks"]
    assert result["supports"][0]["force_N"] == pytest.approx([-1000, 0, 0], abs=1e-3)
    assert status["stages_done"] == ["check", "mesh", "solve", "read", "refine", "twin"]
    assert status["message"].startswith("Solved: the lowest strength ratio is ")
    job = app.state.coupon_jobs.get(uuid.UUID(status["job_id"]))
    assert not (job.folder / PART_INPUT).exists()
    abaqus = client.get(f"{SOLVES}/{status['job_id']}/model", params={"program": "abaqus"})  # the model solved, for Abaqus and Ansys (ADR-0180)
    assert abaqus.status_code == 200 and abaqus.text.startswith("*Heading") and abaqus.text.count("*Shell Section") == 1
    ansys = client.get(f"{SOLVES}/{status['job_id']}/model", params={"program": "ansys"})
    assert ansys.status_code == 200 and ansys.text.count("SECDATA,") == 4
    field = client.get(f"{SOLVES}/{status['job_id']}/field").json()  # each element's values, on the mesh the answer came from (ADR-0223)
    assert field["schema"] == "anisotropy.part-field.v1" and field["mesh"]["elements"]["shape"] == [1344, 4] and field["left_out"] == []
    assert field["strength_used"]["lowest_ratio"] == result["walls"][0]["lowest_strength_ratio"]
    assert field["displacement"]["largest_mm"] == result["displacement"]["largest_mm"]


def test_a_done_solves_standing_carries_the_fea_agents_skills_for_the_situations_its_checks_found(here):
    """ADR-0186 amendment 2: the API adds to a part-result's standing the FEA agent's skills that load on its situations, each as its file
    says it; a result with no standing is answered as written."""
    body = client.post(SOLVES, json=sent(then="STANDING")).json()
    standing = ended(body["job_id"])["result"]["standing"]
    assert standing["situations"] == ["peak-at-singular-point", "unsettled"]
    assert [skill["name"] for skill in standing["skills"]] == ["settled", "singular-points"]  # in the order the agent's file lists them
    assert all(set(skill) == {"name", "when", "says"} and "Say:" in skill["says"] for skill in standing["skills"])
    plain = ended(client.post(SOLVES, json=sent()).json()["job_id"])["result"]
    assert "standing" not in plain
