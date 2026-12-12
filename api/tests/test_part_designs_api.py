"""A part's layup design as a job (ADR-0174), as a part's solve is one (ADR-0170): POST /v1/part-designs checks the setup and reads the
design in one process of the fea package's own (the studio tool's `part-setup`, which reads the design by `part_design.read_design`),
starts no job for a setup that is not ready or a design the reader refuses, and runs a ready one in the background, here and through the
job queue; GET /v1/part-designs/{job} answers it as it stands, the design once done. The STEP file and the request go beside the job's
row and are removed however the run ends; the job is given the solve's allowlisted environment alone. Stand-ins play the checker and
the design's tool, so these tests need neither Gmsh nor CalculiX; the test at the end runs the real tools where both are installed,
and writes the page's fixtures (`tests/fixtures/part-page/part-design-*.json`) with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""

import base64
import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access, coupon_jobs
from anisotropy_api.coupon_jobs import PART_INPUT, PART_SOLVE_ENVIRONMENT, CouponJobs, Job, part_design_command
from anisotropy_api.live import STEP_ENVIRONMENT, LiveSolver
from anisotropy_api.main import (DESIGN_NOT_READ, DESIGN_REFUSED, ENQUEUE_HEADER, NO_SUCH_RESULTS, PART_DESIGN_NOT_STARTED,
                                 PART_DESIGN_STOPPED, PART_DESIGN_TOO_LARGE, app, job_recorder)
from anisotropy_api.records import fetch_job, fetch_run, insert_job, update_job
from anisotropy_api.schemas import STEP_LIMIT_BYTES
from anisotropy_api.settings import AccessSettings
from anisotropy_api.storage import input_key, job_output_key

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import needs_test_database
from memory_store import MemoryStore
from part_check import PAGES, part_map
from test_part_solves_api import SECRETS, STEP
from test_planner_kinds import WRITE

DESIGNS = "/v1/part-designs"
client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: the jobs and the checker are the test's own
MAP = {"schema": "anisotropy.part-map.v1", "bodies": [], "walls": [{"id": "W1"}, {"id": "W2"}]}
DESIGN = {"target_strength_ratio": 1.5, "material": "im7-8552", "dataset": None, "ply_thickness_mm": 0.18288, "most_plies": 16,
          "angles_degrees": None, "regions": ["R1"]}
SAYS = "Designed: every region reaches the lowest strength ratio of 1.5 in the verifying solve"
STAGES = ["check", "mesh", "solve 1", "size 1", "solve 2", "size 2", "solve 3", "size 3", "solve 4", "settle"]
MOST_PLIES_WORDS = "The design's most_plies is a whole number from 2 to 64, the thickest stack a region may have"

CHECKER = r'''
"""A stand-in for fea/tools/studio_tool.py part-setup with a design beside the setup (ADR-0174): the setup's schema says what the check
answers, and a design of 99 plies is refused in the design reader's own sentence; a setup "OLD" answers as a tool that reads no design."""
import argparse, json, pathlib
parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-setup"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
request = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
word, design = request["setup"]["schema"], request.get("design")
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
if design is not None and word != "OLD":
    answer["design"] = ({"state": "refused", "problem": "MOST_PLIES_WORDS"} if design.get("most_plies") == 99 else
                        {"state": "read", "target_strength_ratio": design["target_strength_ratio"], "stacks": 21})
(out / "part-setup.json").write_text(json.dumps(answer), encoding="utf-8")
'''.replace("MOST_PLIES_WORDS", MOST_PLIES_WORDS)

DESIGNER = r'''
"""A stand-in for anisotropy_fea.part_design: the setup's `then` chooses what it does, and the answer says what the tool was given."""
import argparse, hashlib, json, os, pathlib, sys, time
parser = argparse.ArgumentParser()
parser.add_argument("request")
for option in ("--out", "--result", "--progress"):
    parser.add_argument(option, required=True)
args = parser.parse_args()
request_path = pathlib.Path(args.request)
request = json.loads(request_path.read_text(encoding="utf-8"))
then, out, result, progress = request["setup"].get("then", "DESIGN"), pathlib.Path(args.out), pathlib.Path(args.result), pathlib.Path(args.progress)
pathlib.Path(__file__).with_name("environment.json").write_text(json.dumps(dict(os.environ)))
stages = STAGES
progress.write_text(json.dumps({"stage": "solve 1", "step": "solve", "done": ["check", "mesh"], "stages": stages, "outputs": {}}))
if then == "WAIT":
    while not pathlib.Path(__file__).with_name("release").exists():
        time.sleep(0.02)
if then == "CRASH":
    print("Traceback: CalculiX stopped in /srv/jobs/part/model (exit 1)", flush=True)
    sys.exit(1)
if then == "REFUSE":
    result.write_text(json.dumps({"status": "refused", "message": "A design is meshed for the thickest stack it allows, 64 plies here: allow fewer plies",
                                  "coupon": None, "attempt": None, "outputs": {}, "seconds": 0.4, "summary": None}))
    sys.exit(2)
step = request_path.parent / request["step"]
seen = {"step": request["step"], "sha256": hashlib.sha256(step.read_bytes()).hexdigest(), "beside": sorted(p.name for p in request_path.parent.iterdir()),
        "element_size_mm": request.get("element_size_mm"), "design": request["design"], "keys": sorted(request)}
out.mkdir(parents=True, exist_ok=True)
answer = {"schema": "anisotropy.part-design.v1", "state": "designed", "says": SAYS, "seen": seen}
(out / "part-design.json").write_text(json.dumps(answer))
progress.write_text(json.dumps({"stage": None, "step": None, "done": stages[:4], "stages": stages, "outputs": {}}))
result.write_text(json.dumps({"status": "done", "message": SAYS, "coupon": None, "attempt": None,
                              "outputs": {"part_design": str((out / "part-design.json").resolve())}, "seconds": 2.5,
                              "summary": {"state": "designed", "regions": 1, "solves": 2, "settled": True, "elements": 40, "element_size_mm": 10.0,
                                          "mass_before_g": 46.2, "mass_after_g": 69.3, "seconds": 2.1}}))
'''.replace("SAYS", repr(SAYS)).replace("STAGES", repr(STAGES))


def sent(word: str = "READY", then: str | None = None, step: bytes = STEP, design: dict | None = None, **more) -> dict:
    setup = {"schema": word, **({} if then is None else {"then": then})}
    return {"file_base64": base64.b64encode(step).decode("ascii"), "part_map": MAP, "setup": setup, "design": design or DESIGN, **more}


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
    script = tmp_path / "part_design_stand_in.py"
    script.write_text(DESIGNER, encoding="utf-8")
    return [sys.executable, str(script)]


@pytest.fixture
def here(tmp_path, monkeypatch, checker, stand_in):
    """The local API: this process runs each design itself, one at a time, with no table and no store."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    jobs = CouponJobs(None, lambda job, state, outcome: None, tmp_path / "jobs", design=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)
    return jobs, tmp_path


def ended(job_id: str, through: TestClient = client, **headers) -> dict:
    deadline = time.monotonic() + 30
    while True:
        status = through.get(f"{DESIGNS}/{job_id}", headers=headers).json()
        if status["state"] not in ("queued", "running"):
            return status
        assert time.monotonic() < deadline, f"the design {job_id} is still {status['state']} after 30 s"
        time.sleep(0.02)


def test_a_design_runs_in_the_background_and_its_answer_comes_back_with_its_status(here):
    jobs, _ = here
    answer = client.post(DESIGNS, json=sent(element_size_mm=10))
    assert answer.status_code == 202, answer.text
    body = answer.json()
    assert answer.headers["Location"] == f"{DESIGNS}/{body['job_id']}" and ENQUEUE_HEADER not in answer.headers
    assert body["state"] == "running" and body["result"] is None and body["problem"] is None
    status = ended(body["job_id"])
    assert status["state"] == "done" and status["stages"] == STAGES and status["stages_done"] == STAGES[:4] and status["stage"] is None
    assert status["message"] == SAYS and status["problem"] is None and status["run_id"] is None
    result = status["result"]
    assert result["schema"] == "anisotropy.part-design.v1" and result["state"] == "designed"
    # the tool was given the file as sent, as part.step beside its request, the size asked for and the design as sent
    assert result["seen"] == {"step": "part.step", "sha256": hashlib.sha256(STEP).hexdigest(), "beside": ["part.step", "request.json"],
                              "element_size_mm": 10, "design": DESIGN, "keys": ["design", "element_size_mm", "part_map", "setup", "step"]}
    job = jobs.get(uuid.UUID(body["job_id"]))
    design_digest = hashlib.sha256(json.dumps(DESIGN, separators=(",", ":")).encode("utf-8")).hexdigest()
    assert job.inputs == {"kind": "part_design", "bytes": len(STEP), "sha256": hashlib.sha256(STEP).hexdigest(),
                          "setup_sha256": job.inputs["setup_sha256"], "element_size_mm": 10.0, "design_sha256": design_digest, "walls": 2, "regions": 1}
    assert "im7-8552" not in json.dumps(job.inputs), "the design is digested, not kept"


def test_the_design_opens_the_file_with_none_of_the_services_keys(here, monkeypatch):
    """The design opens someone else's STEP file as the solve does (ADR-0170 amendment 1): it is given what a STEP file's reader is
    given, where CalculiX is and the machine's memory, and nothing else the API process holds."""
    _, tmp_path = here
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("ANISOTROPY_CCX", "/opt/calculix/ccx")
    assert ended(client.post(DESIGNS, json=sent()).json()["job_id"])["state"] == "done"
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    for name, value in SECRETS.items():
        assert name not in given and value not in given.values(), f"{name} reached the design"
    assert set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}, set(given) - STEP_ENVIRONMENT - PART_SOLVE_ENVIRONMENT
    assert given["ANISOTROPY_CCX"] == "/opt/calculix/ccx" and given["PYTHONIOENCODING"] == "utf-8"


def test_the_file_and_the_request_are_removed_once_the_run_ends_however_it_ends(here):
    jobs, _ = here
    done = ended(client.post(DESIGNS, json=sent()).json()["job_id"])
    refused = ended(client.post(DESIGNS, json=sent(then="REFUSE")).json()["job_id"])
    stopped = ended(client.post(DESIGNS, json=sent(then="CRASH")).json()["job_id"])
    assert (done["state"], refused["state"], stopped["state"]) == ("done", "failed", "stopped")
    assert refused["problem"] == refused["message"] == "A design is meshed for the thickest stack it allows, 64 plies here: allow fewer plies"
    assert stopped["message"] == PART_DESIGN_STOPPED and stopped["problem"] is None, "a stop says what to do, never its cause"
    assert len(jobs.jobs) == 3
    for job in jobs.jobs.values():
        assert not (job.folder / PART_INPUT).exists(), "removed whatever the run's end"
        assert not any(job.folder.rglob("*.step")) and b"ISO-10303-21" not in b"".join(p.read_bytes() for p in job.folder.rglob("*") if p.is_file())


def test_a_setup_not_ready_or_a_design_the_reader_refuses_is_422_and_no_job_starts(here):
    jobs, _ = here
    incomplete = client.post(DESIGNS, json=sent("INCOMPLETE"))
    assert incomplete.status_code == 422
    assert incomplete.json()["detail"]["state"] == "incomplete"
    assert incomplete.json()["detail"]["problem"] == "The setup is not ready to design its layup: its check lists 1 problem"
    refused = client.post(DESIGNS, json=sent(design={**DESIGN, "most_plies": 99}))
    assert refused.status_code == 422
    detail = refused.json()["detail"]
    assert detail["state"] == DESIGN_REFUSED and detail["problem"] == MOST_PLIES_WORDS + "." and detail["check"]["state"] == "ready"
    assert detail["check"]["seen"]["keys"] == ["design", "part_map", "setup"], "the design is read beside the map and setup, in one check"
    old = client.post(DESIGNS, json=sent("OLD"))
    assert old.status_code == 503 and old.json()["detail"] == DESIGN_NOT_READ, "a check that reads no design starts nothing"
    assert jobs.jobs == {}, "no job started"


def test_a_request_that_is_not_one_is_refused_before_anything_is_checked_or_started(here):
    jobs, _ = here
    too_big = client.post(DESIGNS, json=sent(step=b"M" * (STEP_LIMIT_BYTES + 1)))
    assert too_big.status_code == 413 and too_big.json()["detail"] == PART_DESIGN_TOO_LARGE
    no_design = sent()
    del no_design["design"]
    assert client.post(DESIGNS, json=no_design).status_code == 422
    assert client.post(DESIGNS, json={**sent(), "design": [1.5]}).status_code == 422
    assert client.post(DESIGNS, json={**sent(), "name": "bracket.step"}).status_code == 422, "the file's name is not asked for"
    assert jobs.jobs == {}


def test_one_job_at_a_time_here_and_a_solves_id_is_not_a_design(here):
    jobs, tmp_path = here
    first = client.post(DESIGNS, json=sent(then="WAIT")).json()
    second = client.post(DESIGNS, json=sent())
    assert second.status_code == 409 and second.json()["detail"] == "Another analysis is running. Wait for it to finish, then run this one."
    (tmp_path / "release").touch()
    assert ended(first["job_id"])["state"] == "done"
    solve = Job(uuid.uuid4(), "studio", {"kind": "part_solve"}, None, dt.datetime.now(dt.timezone.utc), state="done")
    jobs.jobs[solve.id] = solve
    nothing = client.get(f"{DESIGNS}/{solve.id}")
    assert nothing.status_code == 404 and nothing.json()["detail"] == NO_SUCH_RESULTS
    assert client.get(f"/v1/part-solves/{first['job_id']}").status_code == 404, "and a design's id is not a solve"


def test_without_the_designs_tool_nothing_starts(tmp_path, monkeypatch, checker):
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", design=None), raising=False)
    answer = client.post(DESIGNS, json=sent())
    assert answer.status_code == 503 and answer.json()["detail"] == PART_DESIGN_NOT_STARTED


def test_a_person_sees_only_their_own_designs(here, monkeypatch):
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    mine = {access.HEADER: token(email="engineer@example.com")}
    theirs = {access.HEADER: token(email="someone.else@example.com")}
    started = client.post(DESIGNS, json=sent(), headers=mine)
    assert started.status_code == 202, started.text
    assert ended(started.json()["job_id"], **mine)["state"] == "done"
    stranger = client.get(f"{DESIGNS}/{started.json()['job_id']}", headers=theirs)
    assert stranger.status_code == 404 and stranger.json()["detail"] == NO_SUCH_RESULTS


# ------------------------------------------------------------------------------------------- through the job queue (ADR-0056)

@pytest.fixture
def queue(tmp_path, monkeypatch, empty_runs, checker, stand_in):
    """The API's container and one solver container sharing one store and the test database, the stand-in as the design's tool."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    monkeypatch.setattr(coupon_jobs, "HEARTBEAT_S", 0.05)
    store = MemoryStore()
    monkeypatch.setattr(app.state, "records", empty_runs, raising=False)
    recorder = job_recorder(app)
    front = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "api" / "jobs", store=store, table=empty_runs, role="queue", per_day=10,
                       design=stand_in)
    solver = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "solver" / "jobs", store=store, table=empty_runs, role="solver",
                        design=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", front, raising=False)
    return front, solver, store, empty_runs


def finished(table, job, state: str = "done") -> None:
    deadline = time.monotonic() + 30
    while job.state != state or fetch_job(table, job.id).state != state:
        assert time.monotonic() < deadline, f"the design is {job.state} after 30 s"
        time.sleep(0.02)


@needs_test_database
def test_through_the_queue_the_file_waits_in_the_store_never_the_row_and_the_solver_gives_the_design_none_of_its_keys(queue, tmp_path, monkeypatch):
    front, solver, store, table = queue
    for name, value in SECRETS.items():  # the solver container's own environment holds the database address and the store's keys
        monkeypatch.setenv(name, value)
    answer = client.post(DESIGNS, json=sent())
    assert answer.status_code == 202 and answer.headers[ENQUEUE_HEADER] == answer.json()["job_id"] and answer.json()["state"] == "queued"
    job_id = uuid.UUID(answer.json()["job_id"])
    row = fetch_job(table, job_id)
    assert row.state == "queued" and front.jobs == {} and row.source == input_key(str(job_id), "request.json")
    written = json.dumps([row.inputs, row.options, row.source, row.message])
    assert "ISO-10303" not in written and "anisotropy.part-map.v1" not in written and "im7-8552" not in written
    assert set(store.objects) == {input_key(str(job_id), "part.step"), input_key(str(job_id), "request.json")}
    assert json.loads(store.objects[input_key(str(job_id), "request.json")][0])["design"] == DESIGN
    job = solver.take(job_id)
    finished(table, job)
    assert set(store.objects) == {job_output_key(str(job_id), "part-design.json")}, "the inputs are gone, the design stays"
    assert not (job.folder / PART_INPUT).exists()
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    assert [name for name in SECRETS if name in given] == [] and set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}
    status = client.get(f"{DESIGNS}/{job_id}").json()
    assert status["state"] == "done" and status["result"]["seen"]["design"] == DESIGN
    run = fetch_run(table, uuid.UUID(status["run_id"]))
    assert run.endpoint == DESIGNS and run.status == "solved" and run.inputs == row.inputs
    assert run.response == {"state": "done", "design": "designed", "walls": 2, "regions": 1, "solves": 2, "settled": True, "elements": 40,
                            "seconds": 2.5, "job_id": str(job_id)}
    kept = json.dumps([run.inputs, run.response, run.error])
    assert "part.step" not in kept and "ISO-10303" not in kept and "anisotropy.part-map.v1" not in kept and "im7-8552" not in kept


@needs_test_database
def test_through_the_queue_a_timeout_a_sweep_and_a_stopped_row_each_remove_the_file(queue):
    front, solver, store, table = queue
    job_id = uuid.UUID(client.post(DESIGNS, json=sent(then="WAIT")).json()["job_id"])
    job = solver.take(job_id)
    deadline = time.monotonic() + 30
    while job.process is None:
        assert time.monotonic() < deadline
        time.sleep(0.02)
    solver.stop(job_id, "the job ran longer than the 12 minutes allowed")
    finished(table, job, "stopped")
    assert client.get(f"{DESIGNS}/{job_id}").json()["message"] == PART_DESIGN_STOPPED and store.objects == {}
    lost = uuid.UUID(client.post(DESIGNS, json=sent()).json()["job_id"])
    update_job(table, lost, started_at=dt.datetime.now(dt.timezone.utc) - dt.timedelta(hours=2))
    assert len(store.objects) == 2 and front.sweep(force=True) == 1
    assert fetch_job(table, lost).state == "stopped" and store.objects == {}, "the sweep removes a stale design's file, nobody asking"
    kept = uuid.UUID(client.post(DESIGNS, json=sent(), headers={"X-Anisotropy-Actor": "browser"}).json()["job_id"])
    update_job(table, kept, state="stopped", message="no solver took this job up in 60 minutes; start it again")
    assert client.get(f"{DESIGNS}/{kept}").json()["state"] == "stopped" and store.objects == {}, "removed when a stopped one is read"


@needs_test_database
def test_a_design_left_running_by_a_process_that_stopped_has_its_file_removed_by_the_next_start(empty_runs, tmp_path, monkeypatch):
    import tempfile

    from anisotropy_api.coupon_jobs import JOBS_PREFIX
    from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

    from conftest import TEST_URL

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    job_id = uuid.uuid4()
    insert_job(empty_runs, job_id=job_id, actor="test", user_email=None, inputs={"kind": "part_design"}, process="an earlier process",
               started_at=dt.datetime.now(dt.timezone.utc))
    folder = tmp_path / f"{JOBS_PREFIX}k3x9q1" / str(job_id) / PART_INPUT
    folder.mkdir(parents=True)
    (folder / "part.step").write_bytes(STEP)
    with TestClient(app, headers={"X-Anisotropy-Actor": "test"}):
        assert fetch_job(empty_runs, job_id).state == "stopped" and not folder.exists()



# ------------------------------------------------------------------------------------------- the real tools behind the route

FEA = Path(__file__).resolve().parents[2] / "fea"
READY = (bool(list((FEA / ".venv").glob("lib/python*/site-packages/gmsh*"))) and part_design_command() is not None
         and coupon_jobs.shutil.which("ccx") is not None)
WRITE_PANEL = (  # the fea test library's public skin panel written as a STEP file, as its own tests write it (never a customer's part)
    "import sys; from pathlib import Path; sys.path[:0] = [str(Path('tests').resolve())]; from part_library import LIBRARY; "
    "from test_part_map import written; from test_plate_step import Drawn; "
    "print(written(Drawn(Path(sys.argv[1])), next(p for p in LIBRARY if p.name == 'skin-panel-surface')))")
# The panel as the part page holds it once a plan's approval set it up (tests/fixtures/part-page/skin-panel-surface.json: [0/90]2s of
# IM7/8552, clamped at x = 0 and pulled 2 kN at x = 200), designed to a strength ratio of 12 with at most 16 plies: its start reaches
# about 9.4, so the design adds plies, and the panel solves in seconds.
PANEL_DESIGN = {"target_strength_ratio": 12, "material": "im7-8552", "dataset": None, "ply_thickness_mm": 0.18288, "most_plies": 16,
                "angles_degrees": None, "regions": None}


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panel_is_designed_as_a_job_by_the_real_tools_and_the_pages_fixtures_are_its_answers(tmp_path, monkeypatch):
    """The skin panel of the fea test library, mapped by the real reader and set up as the page holds it, is designed through this route
    by the design's own tool, after the real setup check read the design by the fea package's own reader. A design that reader refuses
    is refused in its own sentence before any job. The page's fixtures (`part-design-running.json`, `part-design-done.json`) are this
    test's answers, written again with ANISOTROPY_WRITE_PLANNER_FIXTURES=1; the numbers are the fea package's tests' to judge."""
    from test_planner_kinds import fixed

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
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", design=part_design_command()), raising=False)
    polls = []
    try:
        mapped = client.post("/v1/part-maps", json={"file_base64": encoded}).json()["map"]
        assert mapped == part_map("skin-panel-surface") == page["read"]["map"]
        request = {"file_base64": encoded, "part_map": mapped, "setup": page["setup"], "design": PANEL_DESIGN}
        refused = client.post(DESIGNS, json={**request, "design": {**PANEL_DESIGN, "most_plies": 99, "regions": ["R9"]}})
        assert refused.status_code == 422 and refused.json()["detail"]["problem"] == MOST_PLIES_WORDS + ".", "the fea reader's own words"
        assert client.post(DESIGNS, json={**request, "design": {**PANEL_DESIGN, "regions": ["R9"]}}).json()["detail"]["problem"] == (
            "The design's regions name R9, which is not a region of the setup.")
        answer = client.post(DESIGNS, json=request)
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 300
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            polls.append(status)
            time.sleep(0.05)
            status = client.get(f"{DESIGNS}/{status['job_id']}").json()
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    assert result["schema"] == "anisotropy.part-design.v1" and result["state"] == "designed" and result["setup_check"] == "ready"
    assert [r["chosen"]["stack"] for r in result["regions"]] == ["[45/-45/0/0/90/0]s"] and result["regions"][0]["meets_target"] is True
    assert status["stages"] == STAGES and status["stages_done"][:3] == ["check", "mesh", "solve 1"]
    running = [poll for poll in polls if poll["state"] == "running" and poll["stage"] and poll["stage"].startswith("solve")][-1]
    job = app.state.coupon_jobs.get(uuid.UUID(status["job_id"]))
    assert not (job.folder / PART_INPUT).exists()
    for name, body in (("part-design-running.json", running), ("part-design-done.json", status)):
        ours = fixed(body)
        path = PAGES / name
        if os.environ.get(WRITE) == "1":
            path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = json.loads(path.read_text(encoding="utf-8"))
        assert set(kept) == set(ours) and kept["state"] == ours["state"] and kept["stages"] == ours["stages"], name
    kept = json.loads((PAGES / "part-design-done.json").read_text(encoding="utf-8"))["result"]
    assert [(r["id"], r["chosen"]["stack"]) for r in kept["regions"]] == [(r["id"], r["chosen"]["stack"]) for r in result["regions"]]


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panels_mesh_study_runs_as_a_solve_by_the_real_tools_and_its_fixtures_are_its_answers(tmp_path, monkeypatch):
    """ADR-0189: the skin panel set up as the page holds it, solved through /v1/part-solves with `mesh_study`: true by the solve's own
    tool, is solved on three meshes, each finer everywhere by 1.5, in the `study` stage; its part-result is the finest mesh's with the
    study, and its standing reads it. The MCP server's stand-in answers study_part_mesh with this test's answers
    (`part-study-running.json`, `part-study-done.json`), written again with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    from anisotropy_api.coupon_jobs import part_job_command
    from test_planner_kinds import fixed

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
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", part=part_job_command()), raising=False)
    polls = []
    try:
        answer = client.post("/v1/part-solves", json={"file_base64": encoded, "part_map": page["read"]["map"], "setup": page["setup"],
                                                      "mesh_study": True})
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 600
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            polls.append(status)
            time.sleep(0.05)
            status = client.get(f"/v1/part-solves/{status['job_id']}").json()
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    study = result["mesh_study"]
    assert study["schema"] == "anisotropy.part-mesh-study.v1" and len(study["meshes"]) == 3
    assert result["mesh"]["elements"] == study["meshes"][-1]["elements"] and "study" in status["stages_done"]
    assert any(c["name"] == "mesh study" for c in result["standing"]["checks"])
    running = [poll for poll in polls if poll["state"] == "running" and poll["stage"] == "study"][-1]
    for name, body in (("part-study-running.json", running), ("part-study-done.json", status)):
        ours = fixed(body)
        path = PAGES / name
        if os.environ.get(WRITE) == "1":
            path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = json.loads(path.read_text(encoding="utf-8"))
        assert set(kept) == set(ours) and kept["state"] == ours["state"] and kept["stages"] == ours["stages"], name
    kept = json.loads((PAGES / "part-study-done.json").read_text(encoding="utf-8"))["result"]["mesh_study"]
    assert [round(m["element_size_mm"], 4) for m in kept["meshes"]] == [round(m["element_size_mm"], 4) for m in study["meshes"]]


# A probe at the middle of the panel, between its holes, where the engineer asks the stress through its thickness (ADR-0198).
PANEL_PROBE = [{"id": "P1", "wall": "W1", "at_mm": [100.0, 40.0, 0.0], "name": "Middle of the panel"}]
# And a path across it there, from edge to edge, where the engineer asks how the pull per width varies (ADR-0198 amendment 1).
PANEL_PATH = [{"id": "A1", "wall": "W1", "from_mm": [100.0, 0.0, 0.0], "to_mm": [100.0, 80.0, 0.0], "points": 9, "name": "Across the middle"}]


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panel_solved_with_a_probe_reads_its_plies_through_the_thickness_and_its_fixtures_are_its_answers(tmp_path, monkeypatch):
    """ADR-0198: the skin panel set up as the page holds it, with a probe at its middle and a path across it there, solved through /v1/part-solves by the solve's own
    tool: the probe reads every ply's stress on both faces and the laminate's resultants there, less than the pull of 2 kN over the
    80 mm width, the middle lying in the holes' shadow (fea/tests/test_part_probes.py sums the section). The MCP server's stand-in answers a solve of that setup with this test's answers
    (`part-probe-running.json`, `part-probe-done.json`, of the setup in `skin-panel-probed.json`), written again with
    ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    from anisotropy_api.coupon_jobs import part_job_command
    from test_planner_kinds import fixed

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
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", part=part_job_command()), raising=False)
    polls = []
    try:
        answer = client.post("/v1/part-solves", json={"file_base64": encoded, "part_map": page["read"]["map"],
                                                      "setup": {**page["setup"], "probes": PANEL_PROBE, "paths": PANEL_PATH}})
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 300
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            polls.append(status)
            time.sleep(0.05)
            status = client.get(f"/v1/part-solves/{status['job_id']}").json()
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    probe = status["result"]["probes"][0]
    assert probe["id"] == "P1" and len(probe["plies"]) == 8 and all(len(ply["faces"]) == 2 for ply in probe["plies"])
    assert 0.5 * 2000 / 80 < probe["resultants"]["N_N_per_mm"][0] < 2000 / 80  # in the holes' shadow: the pull runs round them
    across = status["result"]["paths"][0]
    assert across["id"] == "A1" and len(across["points"]) == 9 and across["off_wall"] == 0
    assert across["points"][4]["N_N_per_mm"][0] == pytest.approx(probe["resultants"]["N_N_per_mm"][0], rel=1e-6)  # the probe's point
    # the page's fixture of a running solve is one that has no answer yet; once the solve has it, a running poll carries it (ADR-0170 amendment 3)
    running = [poll for poll in polls if poll["state"] == "running" and "early" not in poll][-1]
    assert all(poll["state"] == "running" and poll["result"] is None and poll["early"]["schema"] == "anisotropy.part-result.v1"
               for poll in polls if "early" in poll)
    probed = {"about": "The skin panel as its page holds it, with a probe at its middle and a path across it there: the setup the MCP server's stand-in solves "
                       "into part-probe-running.json and part-probe-done.json (ADR-0198)", "read": {"map": page["read"]["map"]},
              "setup": {**page["setup"], "probes": PANEL_PROBE, "paths": PANEL_PATH}}
    for name, body in (("skin-panel-probed.json", probed), ("part-probe-running.json", running), ("part-probe-done.json", status)):
        ours = fixed(body)
        path = PAGES / name
        if os.environ.get(WRITE) == "1":
            path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = json.loads(path.read_text(encoding="utf-8"))
        assert set(kept) == set(ours) and kept.get("state") == ours.get("state") and kept.get("stages") == ours.get("stages"), name
    kept = json.loads((PAGES / "part-probe-done.json").read_text(encoding="utf-8"))["result"]["probes"][0]
    assert [ply["angle_degrees"] for ply in kept["plies"]] == [ply["angle_degrees"] for ply in probe["plies"]]



@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panel_solved_as_solid_layers_reads_the_stresses_between_its_plies_and_its_fixtures_are_its_answers(tmp_path, monkeypatch):
    """ADR-0201: the skin panel set up as the page holds it, its walls solved as solid layers (one brick through each ply) with a
    probe at its middle, solved through /v1/part-solves by the solve's own tool: the probe reads the stresses between every two plies
    as well as their own, and the wall its largest stresses between plies, beside the holes and supports and away from them. The
    numbers are fea/tests/test_part_solid.py's to judge. The MCP server's stand-in answers a solve of that setup with this test's
    answers (`part-solid-running.json`, `part-solid-done.json`, of the setup in `skin-panel-solid.json`), written again with
    ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    from anisotropy_api.coupon_jobs import part_job_command
    from test_planner_kinds import fixed

    uv = shutil.which("uv")
    drawn = subprocess.run([uv, "run", "--project", str(FEA), "--no-sync", "python", "-c", WRITE_PANEL, str(tmp_path)], cwd=FEA,
                           capture_output=True, text=True, timeout=120)
    assert drawn.returncode == 0, drawn.stderr
    encoded = base64.b64encode(Path(drawn.stdout.strip().splitlines()[-1]).read_bytes()).decode("ascii")
    page = json.loads((PAGES / "skin-panel-surface.json").read_text(encoding="utf-8"))
    live = LiveSolver([uv, "run", "--project", str(FEA), "--no-sync", "python", str(coupon_jobs.STUDIO), "--root", str(tmp_path / "coupons")],
                      tmp_path / "live", 0, timeout_s=600.0, wait_s=60.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", part=part_job_command()), raising=False)
    polls = []
    try:
        answer = client.post("/v1/part-solves", json={"file_base64": encoded, "part_map": page["read"]["map"],
                                                      "setup": {**page["setup"], "probes": PANEL_PROBE, "elements": "solid"}})
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 600
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            polls.append(status)
            time.sleep(0.05)
            status = client.get(f"/v1/part-solves/{status['job_id']}").json()
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    assert result["mesh"]["element"] == "C3D20R" and result["mesh"]["elements"] == 8 * result["mesh"]["in_plane_elements"]
    probe = result["probes"][0]
    assert len(probe["plies"]) == 8 and [i["between_plies"] for i in probe["interfaces"]] == [[k, k + 1] for k in range(1, 8)]
    between = result["walls"][0]["interlaminar"]
    assert between["tau_xz"]["largest"]["beside"] is not None and between["tau_xz"]["largest_away"] is not None
    assert any(c["name"] == "bricks through the plies" for c in result["checks"])
    # the page's fixture of a running solve is one that has no answer yet; once the solve has it, a running poll carries it (ADR-0170 amendment 3)
    running = [poll for poll in polls if poll["state"] == "running" and "early" not in poll][-1]
    assert all(poll["state"] == "running" and poll["result"] is None and poll["early"]["schema"] == "anisotropy.part-result.v1"
               for poll in polls if "early" in poll)
    solid = {"about": "The skin panel as its page holds it, its walls solved as solid layers with a probe at its middle: the setup the MCP server's "
                      "stand-in solves into part-solid-running.json and part-solid-done.json (ADR-0201)", "read": {"map": page["read"]["map"]},
             "setup": {**page["setup"], "probes": PANEL_PROBE, "elements": "solid"}}
    for name, body in (("skin-panel-solid.json", solid), ("part-solid-running.json", running), ("part-solid-done.json", status)):
        ours = fixed(body)
        path = PAGES / name
        if os.environ.get(WRITE) == "1":
            path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = json.loads(path.read_text(encoding="utf-8"))
        assert set(kept) == set(ours) and kept.get("state") == ours.get("state") and kept.get("stages") == ours.get("stages"), name
    kept = json.loads((PAGES / "part-solid-done.json").read_text(encoding="utf-8"))["result"]
    assert kept["mesh"]["element"] == "C3D20R" and len(kept["probes"][0]["interfaces"]) == 7


MODES = {"analysis": "frequencies", "modes": 6, "loads": []}  # the panel's six lowest modes, its load taken off (ADR-0202)


def solved_panel(tmp_path, monkeypatch, more: dict) -> tuple[dict, list, dict]:
    """The skin panel as the page holds it, its setup with `more`, solved through /v1/part-solves by the solve's own tool: the last
    status, the polls and the page."""
    from anisotropy_api.coupon_jobs import part_job_command

    uv = shutil.which("uv")
    drawn = subprocess.run([uv, "run", "--project", str(FEA), "--no-sync", "python", "-c", WRITE_PANEL, str(tmp_path)], cwd=FEA,
                           capture_output=True, text=True, timeout=120)
    assert drawn.returncode == 0, drawn.stderr
    encoded = base64.b64encode(Path(drawn.stdout.strip().splitlines()[-1]).read_bytes()).decode("ascii")
    page = json.loads((PAGES / "skin-panel-surface.json").read_text(encoding="utf-8"))
    live = LiveSolver([uv, "run", "--project", str(FEA), "--no-sync", "python", str(coupon_jobs.STUDIO), "--root", str(tmp_path / "coupons")],
                      tmp_path / "live", 0, timeout_s=300.0, wait_s=60.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", part=part_job_command()), raising=False)
    polls = []
    try:
        answer = client.post("/v1/part-solves", json={"file_base64": encoded, "part_map": page["read"]["map"],
                                                      "setup": {**page["setup"], **more}})
        assert answer.status_code == 202, answer.text
        deadline = time.monotonic() + 300
        status = answer.json()
        while status["state"] in ("queued", "running"):
            assert time.monotonic() < deadline
            polls.append(status)
            time.sleep(0.05)
            status = client.get(f"/v1/part-solves/{status['job_id']}").json()
    finally:
        live.close()
    return status, polls, page


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panels_natural_frequencies_are_found_with_its_clamp_held_and_its_fixtures_are_its_answers(tmp_path, monkeypatch):
    """ADR-0202: the skin panel as the page holds it, clamped at one end, its load taken off and its six lowest natural frequencies
    asked for, solved through /v1/part-solves by the solve's own tool: each mode's frequency, where it moves most and its share of the
    mass, and a standing that opens with the lowest. The numbers are fea/tests/test_part_modes.py's to judge. The MCP server's
    stand-in answers a solve of that setup with this test's answers (`part-modes-running.json`, `part-modes-done.json`, of the setup in
    `skin-panel-modes.json`), written again with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    from test_planner_kinds import fixed

    status, polls, page = solved_panel(tmp_path, monkeypatch, MODES)
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    assert result["analysis"] == "frequencies" and len(result["modes"]) == 6
    hz = [mode["hz"] for mode in result["modes"]]
    assert hz == sorted(hz) and hz[0] > 0
    assert result["standing"]["opening"].startswith("Lowest natural frequency")
    assert {c["name"]: c["passed"] for c in result["checks"]}["mass"]
    # the page's fixture of a running solve is one that has no answer yet; once the solve has it, a running poll carries it (ADR-0170 amendment 3)
    running = [poll for poll in polls if poll["state"] == "running" and "early" not in poll][-1]
    assert all(poll["state"] == "running" and poll["result"] is None and poll["early"]["schema"] == "anisotropy.part-result.v1"
               for poll in polls if "early" in poll)
    modes = {"about": "The skin panel as its page holds it, clamped at one end with its load taken off, its six lowest natural frequencies "
                      "asked for: the setup the MCP server's stand-in solves into part-modes-running.json and part-modes-done.json (ADR-0202)",
             "read": {"map": page["read"]["map"]}, "setup": {**page["setup"], **MODES}}
    for name, body in (("skin-panel-modes.json", modes), ("part-modes-running.json", running), ("part-modes-done.json", status)):
        ours = fixed(body)
        path = PAGES / name
        if os.environ.get(WRITE) == "1":
            path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = json.loads(path.read_text(encoding="utf-8"))
        assert set(kept) == set(ours) and kept.get("state") == ours.get("state") and kept.get("stages") == ours.get("stages"), name
    kept = json.loads((PAGES / "part-modes-done.json").read_text(encoding="utf-8"))["result"]
    assert kept["analysis"] == "frequencies" and len(kept["modes"]) == 6


BUCKLING = {"analysis": "buckling", "modes": 4, "loads": [{"id": "L1", "is": "edge force", "on": [{"edge": "E2", "wall": "W1"}],
                                                           "force_N": [-2000.0, 0.0, 0.0]}]}  # its free end pressed, not pulled (amendment 1)


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) and CalculiX are not both installed")
def test_a_public_panel_pressed_at_its_free_end_buckles_at_a_factor_of_its_load_and_its_fixtures_are_its_answers(tmp_path, monkeypatch):
    """ADR-0202 amendment 1: the skin panel as the page holds it, clamped at one end, its free end pressed with the 2 kN it was pulled
    with, its four lowest buckling factors asked for: the static answer, each factor and where it moves most, and a standing that fails
    it, a thin panel cantilevered that far buckling long before 2 kN. The numbers are fea/tests/test_part_buckling.py's to judge. The
    MCP server's stand-in answers a solve of that setup with this test's answers (`part-buckling-running.json`,
    `part-buckling-done.json`, of the setup in `skin-panel-buckling.json`), written again with ANISOTROPY_WRITE_PLANNER_FIXTURES=1."""
    from test_planner_kinds import fixed

    status, polls, page = solved_panel(tmp_path, monkeypatch, BUCKLING)
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    assert result["analysis"] == "buckling" and len(result["buckling"]["modes"]) == 4
    factors = [mode["factor"] for mode in result["buckling"]["modes"]]
    assert factors == sorted(factors) and 0 < factors[0] < 1
    assert result["walls"][0]["lowest_strength_ratio"] is not None
    verdicts = {c["name"]: c["verdict"] for c in result["standing"]["checks"]}
    assert verdicts["buckling"] == "fail" and result["standing"]["trusted"] is False
    assert f"Lowest buckling factor {factors[0]:.4g}" in result["standing"]["opening"]
    # the page's fixture of a running solve is one that has no answer yet; once the solve has it, a running poll carries it (ADR-0170 amendment 3)
    running = [poll for poll in polls if poll["state"] == "running" and "early" not in poll][-1]
    assert all(poll["state"] == "running" and poll["result"] is None and poll["early"]["schema"] == "anisotropy.part-result.v1"
               for poll in polls if "early" in poll)
    buckling = {"about": "The skin panel as its page holds it, clamped at one end, its free end pressed with 2 kN instead of pulled, its "
                         "four lowest buckling factors asked for: the setup the MCP server's stand-in solves into part-buckling-running.json "
                         "and part-buckling-done.json (ADR-0202 amendment 1)",
                "read": {"map": page["read"]["map"]}, "setup": {**page["setup"], **BUCKLING}}
    for name, body in (("skin-panel-buckling.json", buckling), ("part-buckling-running.json", running), ("part-buckling-done.json", status)):
        ours = fixed(body)
        path = PAGES / name
        if os.environ.get(WRITE) == "1":
            path.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        kept = json.loads(path.read_text(encoding="utf-8"))
        assert set(kept) == set(ours) and kept.get("state") == ours.get("state") and kept.get("stages") == ours.get("stages"), name
    kept = json.loads((PAGES / "part-buckling-done.json").read_text(encoding="utf-8"))["result"]
    assert kept["analysis"] == "buckling" and len(kept["buckling"]["modes"]) == 4
