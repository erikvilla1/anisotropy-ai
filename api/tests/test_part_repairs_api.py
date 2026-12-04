"""A repair on one wall of a part as a job (ADR-0176), as a part's layup design is one (ADR-0174): POST /v1/part-repairs checks the setup
and reads the repair in one process of the fea package's own (the studio tool's `part-setup`, which reads the repair by
`part_repair.read_repair`), starts no job for a setup that is not ready or a repair the reader refuses, and runs a ready one in the
background, here and through the job queue; GET /v1/part-repairs/{job} answers it as it stands, the repair once done. The STEP file and
the request go beside the job's row and are removed however the run ends; the job is given the solve's allowlisted environment alone.
Stand-ins play the checker and the repair's tool, so these tests need neither Gmsh nor CalculiX; the test at the end runs the real tools
where both are installed and the fea package holds the repair (`anisotropy_fea.part_repair`, ADR-0175)."""

import base64
import datetime as dt
import hashlib
import json
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access, coupon_jobs
from anisotropy_api.coupon_jobs import PART_INPUT, PART_SOLVE_ENVIRONMENT, CouponJobs, Job, part_repair_command
from anisotropy_api.live import STEP_ENVIRONMENT, LiveSolver
from anisotropy_api.main import (ENQUEUE_HEADER, NO_SUCH_RESULTS, PART_REPAIR_NOT_STARTED, PART_REPAIR_STOPPED, PART_REPAIR_TOO_LARGE,
                                 REPAIR_NOT_READ, REPAIR_REFUSED, app, job_recorder)
from anisotropy_api.records import fetch_job, fetch_run, insert_job, update_job
from anisotropy_api.schemas import STEP_LIMIT_BYTES
from anisotropy_api.settings import AccessSettings
from anisotropy_api.storage import input_key, job_output_key

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import needs_test_database
from memory_store import MemoryStore
from part_check import PAGES, part_map
from test_part_solves_api import SECRETS, STEP

REPAIRS = "/v1/part-repairs"
client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: the jobs and the checker are the test's own
MAP = {"schema": "anisotropy.part-map.v1", "bodies": [], "walls": [{"id": "W1"}, {"id": "W2"}]}
REPAIR = {"wall": "W2", "at": {"point_mm": [200.0, 250.0, -10.0]}, "damage_diameter_mm": 25.0, "kind": "flush", "cut_from": "side_a",
          "steps": 4, "step_length_mm": 12.5, "plies_per_step": 1, "cover": None, "patch": None,
          "adhesive": {"shear_modulus_MPa": 1000.0, "thickness_mm": 0.1, "shear_strength_MPa": 30.0}}
SAYS = "The adhesive stays elastic at the wall's load at the repair: 42.1 N/mm there, and its elastic limit load is 238.5 N/mm."
STAGES = ["check", "mesh", "solve", "site", "repair"]
TWO_MATERIALS = "W2 is laid up with plies of two materials, and a repair is cut from a wall of one ply material and one ply thickness"
PAST_THE_EDGE = "The repair reaches 75 mm from its site, and the wall's edge E3 is 61 mm from it: it would cross the edge"

CHECKER = r'''
"""A stand-in for fea/tools/studio_tool.py part-setup with a repair beside the setup (ADR-0176): the setup's schema says what the check
answers, a repair on W9 is refused in the repair reader's own sentence, and a setup "OLD" answers as a tool that reads no repair."""
import argparse, json, pathlib
parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-setup"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
request = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
word, repair = request["setup"]["schema"], request.get("repair")
out = pathlib.Path(args.out)
out.mkdir(parents=True)
check = {"schema": "anisotropy.part-setup-check.v1", "problems": [], "notes": [], "criterion": "max_stress", "criterion_stated": False,
         "regions": [{"id": "R1", "walls": ["W1", "W2"], "thickness_mm": 1.46304}], "walls": [{"id": "W1", "region": "R1"}, {"id": "W2", "region": "R1"}],
         "mass_g": 46.2, "mass_missing": None, "seen": {"keys": sorted(request)}}
if word == "INCOMPLETE":
    problems = [{"where": "W2", "says": "W2 is in no region, so it has no layup yet: put it in a region"}]
    answer = {"state": "incomplete", "check": {**check, "state": "incomplete", "problems": problems}}
else:
    answer = {"state": "ready", "check": {**check, "state": "ready"}}
if repair is not None and word == "UNAVAILABLE":
    answer["repair"] = {"state": "unavailable", "problem": "The fea package here works no repair on a part"}
elif repair is not None and word not in ("OLD", "INCOMPLETE"):
    answer["repair"] = ({"state": "refused", "problem": "TWO_MATERIALS"} if repair.get("wall") == "W9" else
                        {"state": "read", "wall": repair["wall"], "wall_name": "Lower skin", "region": "R1", "kind": repair["kind"],
                         "cut_from": repair["cut_from"], "steps": repair["steps"], "reach_mm": 75.0})
(out / "part-setup.json").write_text(json.dumps(answer), encoding="utf-8")
'''.replace("TWO_MATERIALS", TWO_MATERIALS)

REPAIRER = r'''
"""A stand-in for anisotropy_fea.part_repair: the setup's `then` chooses what it does, and the answer says what the tool was given."""
import argparse, hashlib, json, os, pathlib, sys, time
parser = argparse.ArgumentParser()
parser.add_argument("request")
for option in ("--out", "--result", "--progress"):
    parser.add_argument(option, required=True)
args = parser.parse_args()
request_path = pathlib.Path(args.request)
request = json.loads(request_path.read_text(encoding="utf-8"))
then, out, result, progress = request["setup"].get("then", "REPAIR"), pathlib.Path(args.out), pathlib.Path(args.result), pathlib.Path(args.progress)
pathlib.Path(__file__).with_name("environment.json").write_text(json.dumps(dict(os.environ)))
stages = STAGES
progress.write_text(json.dumps({"stage": "solve", "step": "solve", "done": ["check", "mesh"], "stages": stages, "outputs": {}}))
if then == "WAIT":
    while not pathlib.Path(__file__).with_name("release").exists():
        time.sleep(0.02)
if then == "CRASH":
    print("Traceback: CalculiX stopped in /srv/jobs/part/model (exit 1)", flush=True)
    sys.exit(1)
if then == "REFUSE":
    result.write_text(json.dumps({"status": "refused", "message": "PAST_THE_EDGE", "coupon": None, "attempt": None, "outputs": {},
                                  "seconds": 0.4, "summary": None}))
    sys.exit(2)
step = request_path.parent / request["step"]
seen = {"step": request["step"], "sha256": hashlib.sha256(step.read_bytes()).hexdigest(), "beside": sorted(p.name for p in request_path.parent.iterdir()),
        "element_size_mm": request.get("element_size_mm"), "repair": request["repair"], "keys": sorted(request)}
out.mkdir(parents=True, exist_ok=True)
answer = {"schema": "anisotropy.part-repair.v1", "state": "checked", "says": SAYS, "elastic": True,
          "not_the_strength": "Not the repair's strength: the adhesive yields before it fails.", "seen": seen}
(out / "part-repair.json").write_text(json.dumps(answer))
progress.write_text(json.dumps({"stage": None, "step": None, "done": stages, "stages": stages, "outputs": {}}))
result.write_text(json.dumps({"status": "done", "message": SAYS, "coupon": None, "attempt": None,
                              "outputs": {"part_repair": str((out / "part-repair.json").resolve())}, "seconds": 2.5,
                              "summary": {"state": "checked", "elastic": True, "elements": 40, "element_size_mm": 10.0, "seconds": 2.1}}))
'''.replace("SAYS", repr(SAYS)).replace("STAGES", repr(STAGES)).replace("PAST_THE_EDGE", PAST_THE_EDGE)


def sent(word: str = "READY", then: str | None = None, step: bytes = STEP, repair: dict | None = None, **more) -> dict:
    setup = {"schema": word, **({} if then is None else {"then": then})}
    return {"file_base64": base64.b64encode(step).decode("ascii"), "part_map": MAP, "setup": setup, "repair": repair or REPAIR, **more}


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
    script = tmp_path / "part_repair_stand_in.py"
    script.write_text(REPAIRER, encoding="utf-8")
    return [sys.executable, str(script)]


@pytest.fixture
def here(tmp_path, monkeypatch, checker, stand_in):
    """The local API: this process runs each repair itself, one at a time, with no table and no store."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    jobs = CouponJobs(None, lambda job, state, outcome: None, tmp_path / "jobs", repair=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)
    return jobs, tmp_path


def ended(job_id: str, through: TestClient = client, **headers) -> dict:
    deadline = time.monotonic() + 30
    while True:
        status = through.get(f"{REPAIRS}/{job_id}", headers=headers).json()
        if status["state"] not in ("queued", "running"):
            return status
        assert time.monotonic() < deadline, f"the repair {job_id} is still {status['state']} after 30 s"
        time.sleep(0.02)


def test_the_repairs_command_is_the_fea_packages_own_module():
    command = part_repair_command()
    if shutil.which("uv") is None:
        assert command is None
    else:
        assert command[1:] == ["run", "--project", str(coupon_jobs.FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.part_repair"]


def test_a_repair_runs_in_the_background_and_its_answer_comes_back_with_its_status(here):
    jobs, _ = here
    answer = client.post(REPAIRS, json=sent(element_size_mm=10))
    assert answer.status_code == 202, answer.text
    body = answer.json()
    assert answer.headers["Location"] == f"{REPAIRS}/{body['job_id']}" and ENQUEUE_HEADER not in answer.headers
    assert body["state"] == "running" and body["result"] is None and body["problem"] is None
    status = ended(body["job_id"])
    assert status["state"] == "done" and status["stages"] == STAGES and status["stages_done"] == STAGES and status["stage"] is None
    assert status["message"] == SAYS and status["problem"] is None and status["run_id"] is None
    result = status["result"]
    assert result["schema"] == "anisotropy.part-repair.v1" and result["state"] == "checked" and result["elastic"] is True
    assert result["not_the_strength"] == "Not the repair's strength: the adhesive yields before it fails."
    # the tool was given the file as sent, as part.step beside its request, the size asked for and the repair as sent
    assert result["seen"] == {"step": "part.step", "sha256": hashlib.sha256(STEP).hexdigest(), "beside": ["part.step", "request.json"],
                              "element_size_mm": 10, "repair": REPAIR, "keys": ["element_size_mm", "part_map", "repair", "setup", "step"]}
    job = jobs.get(uuid.UUID(body["job_id"]))
    repair_digest = hashlib.sha256(json.dumps(REPAIR, separators=(",", ":")).encode("utf-8")).hexdigest()
    assert job.inputs == {"kind": "part_repair", "bytes": len(STEP), "sha256": hashlib.sha256(STEP).hexdigest(),
                          "setup_sha256": job.inputs["setup_sha256"], "element_size_mm": 10.0, "repair_sha256": repair_digest, "walls": 2, "regions": 1}
    assert "point_mm" not in json.dumps(job.inputs) and "Lower skin" not in json.dumps(job.inputs), "the repair is digested, not kept"


def test_the_repair_opens_the_file_with_none_of_the_services_keys(here, monkeypatch):
    """The repair opens someone else's STEP file as the solve does (ADR-0170 amendment 1): it is given what a STEP file's reader is
    given, where CalculiX is and the machine's memory, and nothing else the API process holds."""
    _, tmp_path = here
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("ANISOTROPY_CCX", "/opt/calculix/ccx")
    assert ended(client.post(REPAIRS, json=sent()).json()["job_id"])["state"] == "done"
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    for name, value in SECRETS.items():
        assert name not in given and value not in given.values(), f"{name} reached the repair"
    assert set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}, set(given) - STEP_ENVIRONMENT - PART_SOLVE_ENVIRONMENT
    assert given["ANISOTROPY_CCX"] == "/opt/calculix/ccx" and given["PYTHONIOENCODING"] == "utf-8"


def test_the_file_and_the_request_are_removed_once_the_run_ends_however_it_ends(here):
    jobs, _ = here
    done = ended(client.post(REPAIRS, json=sent()).json()["job_id"])
    refused = ended(client.post(REPAIRS, json=sent(then="REFUSE")).json()["job_id"])
    stopped = ended(client.post(REPAIRS, json=sent(then="CRASH")).json()["job_id"])
    assert (done["state"], refused["state"], stopped["state"]) == ("done", "failed", "stopped")
    assert refused["problem"] == refused["message"] == PAST_THE_EDGE, "a repair past the wall's edge is the tool's own sentence"
    assert stopped["message"] == PART_REPAIR_STOPPED and stopped["problem"] is None, "a stop says what to do, never its cause"
    assert "/srv/jobs" not in json.dumps([done, refused, stopped])
    assert len(jobs.jobs) == 3
    for job in jobs.jobs.values():
        assert not (job.folder / PART_INPUT).exists(), "removed whatever the run's end"
        assert not any(job.folder.rglob("*.step")) and b"ISO-10303-21" not in b"".join(p.read_bytes() for p in job.folder.rglob("*") if p.is_file())


def test_a_setup_not_ready_or_a_repair_the_reader_refuses_is_422_and_no_job_starts(here):
    jobs, _ = here
    incomplete = client.post(REPAIRS, json=sent("INCOMPLETE"))
    assert incomplete.status_code == 422
    assert incomplete.json()["detail"]["state"] == "incomplete"
    assert incomplete.json()["detail"]["problem"] == "The setup is not ready to work the repair: its check lists 1 problem"
    refused = client.post(REPAIRS, json=sent(repair={**REPAIR, "wall": "W9"}))
    assert refused.status_code == 422
    detail = refused.json()["detail"]
    assert detail["state"] == REPAIR_REFUSED and detail["problem"] == TWO_MATERIALS + "." and detail["check"]["state"] == "ready"
    assert detail["check"]["seen"]["keys"] == ["part_map", "repair", "setup"], "the repair is read beside the map and setup, in one check"
    old = client.post(REPAIRS, json=sent("OLD"))
    assert old.status_code == 503 and old.json()["detail"] == REPAIR_NOT_READ, "a check that reads no repair starts nothing"
    unavailable = client.post(REPAIRS, json=sent("UNAVAILABLE"))
    assert unavailable.status_code == 503 and unavailable.json()["detail"] == REPAIR_NOT_READ, "nor one whose fea package has no repair"
    assert jobs.jobs == {}, "no job started"


def test_a_request_that_is_not_one_is_refused_before_anything_is_checked_or_started(here):
    jobs, _ = here
    too_big = client.post(REPAIRS, json=sent(step=b"M" * (STEP_LIMIT_BYTES + 1)))
    assert too_big.status_code == 413 and too_big.json()["detail"] == PART_REPAIR_TOO_LARGE
    no_repair = sent()
    del no_repair["repair"]
    assert client.post(REPAIRS, json=no_repair).status_code == 422
    assert client.post(REPAIRS, json={**sent(), "repair": [25.0]}).status_code == 422
    assert client.post(REPAIRS, json={**sent(), "name": "bracket.step"}).status_code == 422, "the file's name is not asked for"
    infinite = client.post(REPAIRS, content=json.dumps(sent()).replace('"damage_diameter_mm": 25.0', '"damage_diameter_mm": 1e999'),
                           headers={"Content-Type": "application/json"})
    assert infinite.status_code == 422 and infinite.json()["detail"] == "The part map, the setup or the repair holds a number that is not finite"
    assert jobs.jobs == {}


def test_one_job_at_a_time_here_and_a_designs_id_is_not_a_repair(here):
    jobs, tmp_path = here
    first = client.post(REPAIRS, json=sent(then="WAIT")).json()
    second = client.post(REPAIRS, json=sent())
    assert second.status_code == 409 and second.json()["detail"] == "Another analysis is running. Wait for it to finish, then run this one."
    (tmp_path / "release").touch()
    assert ended(first["job_id"])["state"] == "done"
    for kind in ("part_solve", "part_design"):
        other = Job(uuid.uuid4(), "studio", {"kind": kind}, None, dt.datetime.now(dt.timezone.utc), state="done")
        jobs.jobs[other.id] = other
        nothing = client.get(f"{REPAIRS}/{other.id}")
        assert nothing.status_code == 404 and nothing.json()["detail"] == NO_SUCH_RESULTS
    assert client.get(f"/v1/part-solves/{first['job_id']}").status_code == 404, "and a repair's id is not a solve"
    assert client.get(f"/v1/part-designs/{first['job_id']}").status_code == 404, "nor a design"


def test_without_the_repairs_tool_nothing_starts(tmp_path, monkeypatch, checker):
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", repair=None), raising=False)
    answer = client.post(REPAIRS, json=sent())
    assert answer.status_code == 503 and answer.json()["detail"] == PART_REPAIR_NOT_STARTED


def test_a_person_sees_only_their_own_repairs(here, monkeypatch):
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    mine = {access.HEADER: token(email="engineer@example.com")}
    theirs = {access.HEADER: token(email="someone.else@example.com")}
    started = client.post(REPAIRS, json=sent(), headers=mine)
    assert started.status_code == 202, started.text
    assert ended(started.json()["job_id"], **mine)["state"] == "done"
    stranger = client.get(f"{REPAIRS}/{started.json()['job_id']}", headers=theirs)
    assert stranger.status_code == 404 and stranger.json()["detail"] == NO_SUCH_RESULTS


# ------------------------------------------------------------------------------------------- through the job queue (ADR-0056)

@pytest.fixture
def queue(tmp_path, monkeypatch, empty_runs, checker, stand_in):
    """The API's container and one solver container sharing one store and the test database, the stand-in as the repair's tool."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    monkeypatch.setattr(coupon_jobs, "HEARTBEAT_S", 0.05)
    store = MemoryStore()
    monkeypatch.setattr(app.state, "records", empty_runs, raising=False)
    recorder = job_recorder(app)
    front = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "api" / "jobs", store=store, table=empty_runs, role="queue", per_day=10,
                       repair=stand_in)
    solver = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "solver" / "jobs", store=store, table=empty_runs, role="solver",
                        repair=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", front, raising=False)
    return front, solver, store, empty_runs


def finished(table, job, state: str = "done") -> None:
    deadline = time.monotonic() + 30
    while job.state != state or fetch_job(table, job.id).state != state:
        assert time.monotonic() < deadline, f"the repair is {job.state} after 30 s"
        time.sleep(0.02)


@needs_test_database
def test_through_the_queue_the_file_waits_in_the_store_never_the_row_and_the_solver_gives_the_repair_none_of_its_keys(queue, tmp_path, monkeypatch):
    front, solver, store, table = queue
    for name, value in SECRETS.items():  # the solver container's own environment holds the database address and the store's keys
        monkeypatch.setenv(name, value)
    answer = client.post(REPAIRS, json=sent())
    assert answer.status_code == 202 and answer.headers[ENQUEUE_HEADER] == answer.json()["job_id"] and answer.json()["state"] == "queued"
    job_id = uuid.UUID(answer.json()["job_id"])
    row = fetch_job(table, job_id)
    assert row.state == "queued" and front.jobs == {} and row.source == input_key(str(job_id), "request.json")
    written = json.dumps([row.inputs, row.options, row.source, row.message])
    assert "ISO-10303" not in written and "anisotropy.part-map.v1" not in written and "point_mm" not in written and "Lower skin" not in written
    assert set(store.objects) == {input_key(str(job_id), "part.step"), input_key(str(job_id), "request.json")}
    assert json.loads(store.objects[input_key(str(job_id), "request.json")][0])["repair"] == REPAIR
    job = solver.take(job_id)
    finished(table, job)
    assert set(store.objects) == {job_output_key(str(job_id), "part-repair.json")}, "the inputs are gone, the repair's answer stays"
    assert not (job.folder / PART_INPUT).exists()
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    assert [name for name in SECRETS if name in given] == [] and set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}
    status = client.get(f"{REPAIRS}/{job_id}").json()
    assert status["state"] == "done" and status["result"]["seen"]["repair"] == REPAIR
    run = fetch_run(table, uuid.UUID(status["run_id"]))
    assert run.endpoint == REPAIRS and run.status == "solved" and run.inputs == row.inputs
    assert run.response == {"state": "done", "elastic": True, "walls": 2, "regions": 1, "elements": 40, "seconds": 2.5, "job_id": str(job_id)}
    kept = json.dumps([run.inputs, run.response, run.error])
    assert "part.step" not in kept and "ISO-10303" not in kept and "anisotropy.part-map.v1" not in kept and "N/mm" not in kept


@needs_test_database
def test_through_the_queue_a_refusal_is_recorded_with_its_sentence_and_its_file_removed(queue):
    front, solver, store, table = queue
    job_id = uuid.UUID(client.post(REPAIRS, json=sent(then="REFUSE")).json()["job_id"])
    job = solver.take(job_id)
    finished(table, job, "refused")
    status = client.get(f"{REPAIRS}/{job_id}").json()
    assert status["state"] == "failed" and status["problem"] == PAST_THE_EDGE and store.objects == {}
    run = fetch_run(table, uuid.UUID(status["run_id"]))
    assert run.endpoint == REPAIRS and run.response is None and run.error == PAST_THE_EDGE


@needs_test_database
def test_through_the_queue_a_timeout_a_sweep_and_a_stopped_row_each_remove_the_file(queue):
    front, solver, store, table = queue
    job_id = uuid.UUID(client.post(REPAIRS, json=sent(then="WAIT")).json()["job_id"])
    job = solver.take(job_id)
    deadline = time.monotonic() + 30
    while job.process is None:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    solver.stop(job_id, "the job ran longer than the 12 minutes allowed")
    finished(table, job, "stopped")
    assert client.get(f"{REPAIRS}/{job_id}").json()["message"] == PART_REPAIR_STOPPED and store.objects == {}
    lost = uuid.UUID(client.post(REPAIRS, json=sent()).json()["job_id"])
    update_job(table, lost, started_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2))
    assert len(store.objects) == 2 and front.sweep(force=True) == 1
    assert fetch_job(table, lost).state == "stopped" and store.objects == {}, "the sweep removes a stale repair's file, nobody asking"
    kept = uuid.UUID(client.post(REPAIRS, json=sent(), headers={"X-Anisotropy-Actor": "browser"}).json()["job_id"])
    update_job(table, kept, state="stopped", message="no solver took this job up in 60 minutes; start it again")
    assert client.get(f"{REPAIRS}/{kept}").json()["state"] == "stopped" and store.objects == {}, "removed when a stopped one is read"


@needs_test_database
def test_a_repair_left_running_by_a_process_that_stopped_has_its_file_removed_by_the_next_start(empty_runs, tmp_path, monkeypatch):
    import tempfile

    from anisotropy_api.coupon_jobs import JOBS_PREFIX
    from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

    from conftest import TEST_URL

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    job_id = uuid.uuid4()
    insert_job(empty_runs, job_id=job_id, actor="test", user_email=None, inputs={"kind": "part_repair"}, process="an earlier process",
               started_at=dt.datetime.now(dt.timezone.utc))
    folder = tmp_path / f"{JOBS_PREFIX}k3x9q1" / str(job_id) / PART_INPUT
    folder.mkdir(parents=True)
    (folder / "part.step").write_bytes(STEP)
    with TestClient(app, headers={"X-Anisotropy-Actor": "test"}):
        assert fetch_job(empty_runs, job_id).state == "stopped" and not folder.exists()


# ------------------------------------------------------------------------------------------- the real tools behind the route

FEA = Path(__file__).resolve().parents[2] / "fea"
REPAIRS_HERE = (FEA / "src" / "anisotropy_fea" / "part_repair.py").exists()  # ADR-0175's module, in this checkout's fea package
READY = (REPAIRS_HERE and bool(list((FEA / ".venv").glob("lib/python*/site-packages/gmsh*"))) and part_repair_command() is not None
         and coupon_jobs.shutil.which("ccx") is not None)
WRITE_PANEL = (  # the fea test library's public skin panel written as a STEP file, as its own tests write it (never a customer's part)
    "import sys; from pathlib import Path; sys.path[:0] = [str(Path('tests').resolve())]; from part_library import LIBRARY; "
    "from test_part_map import written; from test_plate_step import Drawn; "
    "print(written(Drawn(Path(sys.argv[1])), next(p for p in LIBRARY if p.name == 'skin-panel-surface')))")
# The panel as the part page holds it once a plan's approval set it up (tests/fixtures/part-page/skin-panel-surface.json: [0/90]2s of
# IM7/8552, clamped at x = 0 and pulled 2 kN at x = 200), repaired at its middle, between its two holes: a 10 mm hole, two steps of
# 10 mm, so the repair reaches 25 mm from its site and lies 40 mm from the panel's long edges.
PANEL_REPAIR = {"wall": "W1", "at": {"point_mm": [100.0, 40.0, 0.0]}, "damage_diameter_mm": 10.0, "kind": "flush", "cut_from": "side_a",
                "steps": 2, "step_length_mm": 10.0, "plies_per_step": 1, "cover": None, "patch": None,
                "adhesive": {"shear_modulus_MPa": 1000.0, "thickness_mm": 0.1, "shear_strength_MPa": 30.0}}


@pytest.mark.skipif(not READY, reason="anisotropy_fea.part_repair (ADR-0175) is not in this fea package, or the fea environment with Gmsh "
                                      "(uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panel_is_repaired_as_a_job_by_the_real_tools(tmp_path, monkeypatch):
    """The skin panel of the fea test library, mapped by the real reader and set up as the page holds it, is repaired through this route
    by the repair's own tool, after the real setup check read the repair by the fea package's own reader. A repair that reader refuses
    is refused in its own sentence before any job. The numbers are the fea package's tests' to judge."""
    uv = shutil.which("uv")
    drawn = subprocess.run([uv, "run", "--project", str(FEA), "--no-sync", "python", "-c", WRITE_PANEL, str(tmp_path)], cwd=FEA,
                           capture_output=True, text=True, timeout=120)
    assert drawn.returncode == 0, drawn.stderr
    encoded = base64.b64encode(Path(drawn.stdout.strip().splitlines()[-1]).read_bytes()).decode("ascii")
    page = json.loads((PAGES / "skin-panel-surface.json").read_text(encoding="utf-8"))
    live = LiveSolver([uv, "run", "--project", str(FEA), "--no-sync", "python", str(coupon_jobs.STUDIO), "--root", str(tmp_path / "coupons")],
                      tmp_path / "live", 0, timeout_s=60.0, wait_s=60.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", repair=part_repair_command()), raising=False)
    try:
        mapped = client.post("/v1/part-maps", json={"file_base64": encoded}).json()["map"]
        assert mapped == part_map("skin-panel-surface") == page["read"]["map"]
        request = {"file_base64": encoded, "part_map": mapped, "setup": page["setup"], "repair": PANEL_REPAIR}
        refused = client.post(REPAIRS, json={**request, "repair": {**PANEL_REPAIR, "wall": "W9"}})
        assert refused.status_code == 422 and refused.json()["detail"]["state"] == REPAIR_REFUSED, refused.text
        assert str(tmp_path) not in refused.text, "the reader's own words, which name no folder"
        answer = client.post(REPAIRS, json=request)
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 300
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            time.sleep(0.05)
            status = client.get(f"{REPAIRS}/{status['job_id']}").json()
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    assert result["schema"] == "anisotropy.part-repair.v1" and isinstance(result["elastic"], bool)
    assert result["not_the_strength"] == "Not the repair's strength: the adhesive yields before it fails."
    assert status["stages"] == STAGES
    job = app.state.coupon_jobs.get(uuid.UUID(status["job_id"]))
    assert not (job.folder / PART_INPUT).exists()
