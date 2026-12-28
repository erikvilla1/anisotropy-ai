"""A damaged part and its patch as a job (ADR-0237), as a repair on a wall is one (ADR-0176): POST /v1/part-damages checks the setup and
reads the damage and what is stated of the patch in one process of the fea package's own (the studio tool's `part-setup`, which reads
them by `damaged_part.read_asked`), starts no job for a setup that is not ready or a damage the reader refuses, and runs a ready one in
the background; GET /v1/part-damages/{job} answers it as it stands, and its field route each state's values by element. Stand-ins play
the checker and the damaged part's tool, so these tests need no Gmsh; the test at the end runs the real tools where Gmsh is installed.
What the queue, the store and a process that stopped do with a part's job is one code for every kind (`PART_KINDS`), which
`test_part_repairs_api.py` holds; here a damaged part goes once through the queue."""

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

from anisotropy_api import access, coupon_jobs, main
from anisotropy_api.coupon_jobs import PART_INPUT, PART_KINDS, PART_SOLVE_ENVIRONMENT, CouponJobs, Job, part_damage_command
from anisotropy_api.live import STEP_ENVIRONMENT, LiveSolver
from anisotropy_api.main import (DAMAGE_NOT_READ, NO_SUCH_RESULTS, PART_DAMAGE_FIELD_GONE, PART_DAMAGE_MODEL_GONE, PART_DAMAGE_NOT_STARTED, PART_DAMAGE_STOPPED,
                                 PART_DAMAGE_TOO_LARGE, app, job_recorder)
from anisotropy_api.records import fetch_job, fetch_run
from anisotropy_api.schemas import STEP_LIMIT_BYTES
from anisotropy_api.settings import AccessSettings
from anisotropy_api.storage import input_key, job_output_key

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import needs_test_database
from memory_store import MemoryStore
from part_check import PAGES
from test_part_solves_api import SECRETS, STEP

DAMAGES = "/v1/part-damages"
client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: the jobs and the checker are the test's own
MAP = {"schema": "anisotropy.part-map.v1", "bodies": [], "walls": [{"id": "W1"}, {"id": "W2"}]}
DAMAGE = {"wall": "W2", "at_mm": [200.0, 250.0, -10.0], "diameter_mm": 25.0, "depth": {"plies": 4, "from": "side_a"}}
PATCH = {"steps": 4, "across_mm": 95.0}
STAGES = ["check", "mesh", "undamaged", "damaged", "patch", "repaired"]
CURVED = "Wall W9 is curved, and damage is worked on a flat wall only for now"
AT_THE_EDGE = "The damage reaches 12.5 mm from its middle, and the wall's edge E3 is 9 mm from it"

CHECKER = r'''
"""A stand-in for fea/tools/studio_tool.py part-setup with a damaged part beside the setup (ADR-0237)."""
import argparse, json, pathlib
parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-setup"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
request = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
word, damaged = request["setup"]["schema"], request.get("damaged")
out = pathlib.Path(args.out)
out.mkdir(parents=True)
check = {"schema": "anisotropy.part-setup-check.v1", "problems": [], "notes": [], "criterion": "max_stress", "criterion_stated": False,
         "regions": [{"id": "R1", "walls": ["W1", "W2"], "thickness_mm": 1.46304}], "walls": [{"id": "W1", "region": "R1"}, {"id": "W2", "region": "R1"}],
         "mass_g": 46.2, "mass_missing": None, "seen": {"keys": sorted(request), "damaged": damaged}}
if word == "INCOMPLETE":
    answer = {"state": "incomplete", "check": {**check, "state": "incomplete", "problems": [{"where": "W2", "says": "W2 is in no region"}]}}
else:
    answer = {"state": "ready", "check": {**check, "state": "ready"}}
if damaged is not None and word not in ("OLD", "INCOMPLETE"):
    answer["damaged"] = ({"state": "refused", "problem": "CURVED"} if damaged["damage"].get("wall") == "W9" else
                         {"state": "read", "wall": damaged["damage"]["wall"], "plies_lost": 4})
(out / "part-setup.json").write_text(json.dumps(answer), encoding="utf-8")
'''.replace("CURVED", CURVED)

WORKER = r'''
"""A stand-in for anisotropy_fea.damaged_part: the setup's `then` chooses what it does, and the answer says what the tool was given."""
import argparse, hashlib, json, os, pathlib, sys, time
parser = argparse.ArgumentParser()
parser.add_argument("request")
for option in ("--out", "--result", "--progress"):
    parser.add_argument(option, required=True)
args = parser.parse_args()
request_path = pathlib.Path(args.request)
request = json.loads(request_path.read_text(encoding="utf-8"))
then, out, result, progress = request["setup"].get("then", "WORK"), pathlib.Path(args.out), pathlib.Path(args.result), pathlib.Path(args.progress)
pathlib.Path(__file__).with_name("environment.json").write_text(json.dumps(dict(os.environ)))
progress.write_text(json.dumps({"stage": "damaged", "step": None, "done": ["check", "mesh", "undamaged"], "stages": STAGES, "outputs": {}}))
if then == "WAIT":
    while not pathlib.Path(__file__).with_name("release").exists():
        time.sleep(0.02)
if then == "CRASH":
    print("Traceback: the solve stopped in /srv/jobs/part/model (exit 1)", flush=True)
    sys.exit(1)
if then == "REFUSE":
    result.write_text(json.dumps({"status": "refused", "message": "AT_THE_EDGE", "coupon": None, "attempt": None, "outputs": {},
                                  "seconds": 0.4, "summary": None}))
    sys.exit(2)
step = request_path.parent / request["step"]
seen = {"sha256": hashlib.sha256(step.read_bytes()).hexdigest(), "beside": sorted(p.name for p in request_path.parent.iterdir()),
        "damage": request["damage"], "patch": request.get("patch"), "repaired": request.get("repaired"), "keys": sorted(request)}
out.mkdir(parents=True, exist_ok=True)
(out / "damaged-part.json").write_text(json.dumps({"schema": "anisotropy.damaged-part.v1", "state": "worked", "seen": seen}))
outputs = {"part_damage": str((out / "damaged-part.json").resolve())}
for state in ("undamaged", "damaged", *(["repaired"] if request.get("repaired", True) else [])):
    (out / f"{state}-field.json").write_text(json.dumps({"schema": "anisotropy.part-field.v1", "shows": {"state": state}}))
    outputs[f"field_{state}"] = str((out / f"{state}-field.json").resolve())
    for program, ending in (("abaqus", "inp"), ("ansys", "cdb")):
        (out / f"{state}-{program}.{ending}").write_text(f"the {state} part for {program}")
        outputs[f"{program}_{state}"] = str((out / f"{state}-{program}.{ending}").resolve())
if request.get("repaired", True):
    (out / "patch.step").write_text("the patch")
    outputs["patch_step"] = str((out / "patch.step").resolve())
progress.write_text(json.dumps({"stage": None, "step": None, "done": STAGES, "stages": STAGES, "outputs": {}}))
result.write_text(json.dumps({"status": "done", "message": "The damaged part is worked", "coupon": None, "attempt": None, "outputs": outputs,
                              "seconds": 2.5, "summary": {"state": "worked", "patched": request.get("repaired", True), "elements": 5000, "seconds": 2.1}}))
'''.replace("STAGES", repr(STAGES)).replace("AT_THE_EDGE", AT_THE_EDGE)


def sent(word: str = "READY", then: str | None = None, step: bytes = STEP, damage: dict | None = None, **more) -> dict:
    setup = {"schema": word, **({} if then is None else {"then": then})}
    return {"file_base64": base64.b64encode(step).decode("ascii"), "part_map": MAP, "setup": setup, "damage": damage or DAMAGE, **more}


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
    script = tmp_path / "damaged_part_stand_in.py"
    script.write_text(WORKER, encoding="utf-8")
    return [sys.executable, str(script)]


@pytest.fixture
def here(tmp_path, monkeypatch, checker, stand_in):
    """The local API: this process runs each job itself, one at a time, with no table and no store."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    jobs = CouponJobs(None, lambda job, state, outcome: None, tmp_path / "jobs", damage=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", jobs, raising=False)
    return jobs, tmp_path


def ended(job_id: str, within_s: float = 30, **headers) -> dict:
    deadline = time.monotonic() + within_s
    while True:
        status = client.get(f"{DAMAGES}/{job_id}", headers=headers).json()
        if status["state"] not in ("queued", "running"):
            return status
        assert time.monotonic() < deadline, f"the job {job_id} is still {status['state']} after {within_s} s"
        time.sleep(0.02)


def test_the_command_is_the_fea_packages_own_module_and_the_kind_is_a_parts_job():
    command = part_damage_command()
    if shutil.which("uv") is None:
        assert command is None
    else:
        assert command[1:] == ["run", "--project", str(coupon_jobs.FEA), "--extra", "mesh", "python", "-m", "anisotropy_fea.damaged_part"]
    assert coupon_jobs.PART_DAMAGE in PART_KINDS, "its file goes beside its row and is removed as every part's job's is"


def test_a_damaged_part_runs_in_the_background_and_its_answer_and_fields_come_back(here):
    jobs, _ = here
    answer = client.post(DAMAGES, json=sent(patch=PATCH))
    assert answer.status_code == 202, answer.text
    body = answer.json()
    assert answer.headers["Location"] == f"{DAMAGES}/{body['job_id']}" and body["state"] == "running" and body["result"] is None
    status = ended(body["job_id"])
    assert status["state"] == "done" and status["stages"] == STAGES and status["problem"] is None
    # the tool was given the file as sent beside its request, the damage and the patch as sent, and no size nobody asked for
    assert status["result"]["seen"] == {"sha256": hashlib.sha256(STEP).hexdigest(), "beside": ["part.step", "request.json"], "damage": DAMAGE,
                                        "patch": PATCH, "repaired": True, "keys": ["damage", "part_map", "patch", "repaired", "setup", "step"]}
    for state in ("undamaged", "damaged", "repaired"):
        field = client.get(f"{DAMAGES}/{body['job_id']}/field", params={"state": state})
        assert field.status_code == 200 and field.json()["shows"] == {"state": state} and field.headers["Cache-Control"] == "private, max-age=3600"
    assert client.get(f"{DAMAGES}/{body['job_id']}/field", params={"state": "patched"}).status_code == 422
    job = jobs.get(uuid.UUID(body["job_id"]))
    digest = hashlib.sha256(json.dumps({"damage": DAMAGE, "patch": PATCH, "repaired": True}, separators=(",", ":")).encode("utf-8")).hexdigest()
    assert job.inputs == {"kind": "part_damage", "bytes": len(STEP), "sha256": hashlib.sha256(STEP).hexdigest(),
                          "setup_sha256": job.inputs["setup_sha256"], "element_size_mm": None, "damage_sha256": digest, "walls": 2, "regions": 1}


def test_each_states_model_files_and_the_patchs_step_file_come_back_as_the_job_wrote_them(here, monkeypatch):
    job = ended(client.post(DAMAGES, json=sent(patch=PATCH)).json()["job_id"])["job_id"]
    address = f"{DAMAGES}/{job}/model"
    for state in ("undamaged", "damaged", "repaired"):
        for program, ending in (("abaqus", "inp"), ("ansys", "cdb")):
            file = client.get(address, params={"program": program, "state": state})
            assert file.status_code == 200 and file.text == f"the {state} part for {program}"
            assert file.headers["Content-Disposition"] == f'attachment; filename="{state}-{program}.{ending}"'
    patch = client.get(address, params={"program": "step"})
    assert patch.status_code == 200 and patch.text == "the patch" and patch.headers["Content-Disposition"] == 'attachment; filename="patch.step"'
    assert client.get(address, params={"program": "abaqus"}).status_code == 422 and client.get(address, params={"program": "nastran", "state": "damaged"}).status_code == 422
    monkeypatch.setattr(main, "_ansys_model", lambda request: False)
    assert client.get(address, params={"program": "ansys", "state": "damaged"}).status_code == 403


def test_the_damaged_part_alone_has_no_field_of_a_repaired_one(here):
    status = ended(client.post(DAMAGES, json=sent(repaired=False)).json()["job_id"])
    assert status["result"]["seen"]["repaired"] is False and status["result"]["seen"]["patch"] is None
    gone = client.get(f"{DAMAGES}/{status['job_id']}/field", params={"state": "repaired"})
    assert gone.status_code == 404 and gone.json()["detail"] == PART_DAMAGE_FIELD_GONE
    for asked in ({"program": "step"}, {"program": "abaqus", "state": "repaired"}):  # no patch, so no file of one
        gone = client.get(f"{DAMAGES}/{status['job_id']}/model", params=asked)
        assert gone.status_code == 404 and gone.json()["detail"] == PART_DAMAGE_MODEL_GONE


def test_the_job_is_given_none_of_the_services_keys(here, monkeypatch):
    _, tmp_path = here
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    assert ended(client.post(DAMAGES, json=sent()).json()["job_id"])["state"] == "done"
    given = json.loads((tmp_path / "environment.json").read_text(encoding="utf-8"))
    for name, value in SECRETS.items():
        assert name not in given and value not in given.values(), f"{name} reached the job"
    assert set(given) <= STEP_ENVIRONMENT | PART_SOLVE_ENVIRONMENT | {"PYTHONIOENCODING"}


def test_the_file_and_the_request_are_removed_once_the_run_ends_however_it_ends(here):
    jobs, _ = here
    done = ended(client.post(DAMAGES, json=sent()).json()["job_id"])
    refused = ended(client.post(DAMAGES, json=sent(then="REFUSE")).json()["job_id"])
    stopped = ended(client.post(DAMAGES, json=sent(then="CRASH")).json()["job_id"])
    assert (done["state"], refused["state"], stopped["state"]) == ("done", "failed", "stopped")
    assert refused["problem"] == refused["message"] == AT_THE_EDGE and stopped["message"] == PART_DAMAGE_STOPPED
    assert "/srv/jobs" not in json.dumps([done, refused, stopped])
    assert client.get(f"{DAMAGES}/{refused['job_id']}/field", params={"state": "damaged"}).status_code == 409
    assert client.get(f"{DAMAGES}/{refused['job_id']}/model", params={"program": "step"}).status_code == 409
    for job in jobs.jobs.values():
        # the person's file is gone, and the only STEP file left is the patch's own, which the run wrote
        assert not (job.folder / PART_INPUT).exists() and {p.name for p in job.folder.rglob("*.step")} <= {"patch.step"}
        assert not any(STEP in p.read_bytes() for p in job.folder.rglob("*") if p.is_file())


def test_a_setup_not_ready_or_a_damage_the_reader_refuses_is_422_and_no_job_starts(here):
    jobs, _ = here
    incomplete = client.post(DAMAGES, json=sent("INCOMPLETE"))
    assert incomplete.status_code == 422 and incomplete.json()["detail"]["state"] == "incomplete"
    assert incomplete.json()["detail"]["problem"] == "The setup is not ready to work the damaged part: its check lists 1 problem"
    refused = client.post(DAMAGES, json=sent(damage={**DAMAGE, "wall": "W9"}, patch=PATCH))
    assert refused.status_code == 422
    detail = refused.json()["detail"]
    assert detail["state"] == "damage refused" and detail["problem"] == CURVED + "." and detail["check"]["state"] == "ready"
    assert detail["check"]["seen"] == {"keys": ["damaged", "part_map", "setup"],
                                       "damaged": {"damage": {**DAMAGE, "wall": "W9"}, "patch": PATCH, "repaired": True}}
    old = client.post(DAMAGES, json=sent("OLD"))
    assert old.status_code == 503 and old.json()["detail"] == DAMAGE_NOT_READ, "a check that reads no damage starts nothing"
    assert jobs.jobs == {}, "no job started"


def test_a_request_that_is_not_one_is_refused_before_anything_is_checked_or_started(here):
    jobs, _ = here
    too_big = client.post(DAMAGES, json=sent(step=b"M" * (STEP_LIMIT_BYTES + 1)))
    assert too_big.status_code == 413 and too_big.json()["detail"] == PART_DAMAGE_TOO_LARGE
    no_damage = sent()
    del no_damage["damage"]
    assert client.post(DAMAGES, json=no_damage).status_code == 422
    assert client.post(DAMAGES, json=sent(patch=[4])).status_code == 422
    assert client.post(DAMAGES, json={**sent(), "name": "bracket.step"}).status_code == 422, "the file's name is not asked for"
    infinite = client.post(DAMAGES, content=json.dumps(sent()).replace('"diameter_mm": 25.0', '"diameter_mm": 1e999'),
                           headers={"Content-Type": "application/json"})
    assert infinite.status_code == 422 and infinite.json()["detail"] == "The part map, the setup or the damage holds a number that is not finite"
    assert jobs.jobs == {}


def test_another_jobs_id_is_no_damaged_part_and_without_the_tool_nothing_starts(here, tmp_path, monkeypatch):
    jobs, _ = here
    for kind in ("part_solve", "part_design", "part_repair"):
        other = Job(uuid.uuid4(), "studio", {"kind": kind}, None, dt.datetime.now(dt.timezone.utc), state="done")
        jobs.jobs[other.id] = other
        nothing = client.get(f"{DAMAGES}/{other.id}")
        assert nothing.status_code == 404 and nothing.json()["detail"] == NO_SUCH_RESULTS
    ours = ended(client.post(DAMAGES, json=sent()).json()["job_id"])["job_id"]
    for route in ("part-solves", "part-designs", "part-repairs"):
        assert client.get(f"/v1/{route}/{ours}").status_code == 404
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "none", damage=None), raising=False)
    answer = client.post(DAMAGES, json=sent())
    assert answer.status_code == 503 and answer.json()["detail"] == PART_DAMAGE_NOT_STARTED


def test_a_person_sees_only_their_own(here, monkeypatch):
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    mine = {access.HEADER: token(email="engineer@example.com")}
    theirs = {access.HEADER: token(email="someone.else@example.com")}
    job = ended(client.post(DAMAGES, json=sent(), headers=mine).json()["job_id"], **mine)["job_id"]
    for address in (f"{DAMAGES}/{job}", f"{DAMAGES}/{job}/field?state=damaged", f"{DAMAGES}/{job}/model?program=step"):
        assert client.get(address, headers=mine).status_code == 200
        stranger = client.get(address, headers=theirs)
        assert stranger.status_code == 404 and stranger.json()["detail"] == NO_SUCH_RESULTS


@needs_test_database
def test_through_the_queue_its_file_waits_in_the_store_and_its_record_holds_no_load(tmp_path, monkeypatch, empty_runs, checker, stand_in):
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    monkeypatch.setattr(coupon_jobs, "HEARTBEAT_S", 0.05)
    store = MemoryStore()
    monkeypatch.setattr(app.state, "records", empty_runs, raising=False)
    recorder = job_recorder(app)
    front = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "api" / "jobs", store=store, table=empty_runs, role="queue", per_day=10,
                       damage=stand_in)
    solver = CouponJobs([sys.executable, "-c", "pass"], recorder, tmp_path / "solver" / "jobs", store=store, table=empty_runs, role="solver",
                        damage=stand_in)
    monkeypatch.setattr(app.state, "coupon_jobs", front, raising=False)
    job_id = uuid.UUID(client.post(DAMAGES, json=sent()).json()["job_id"])
    row = fetch_job(empty_runs, job_id)
    assert row.state == "queued" and row.source == input_key(str(job_id), "request.json") and "at_mm" not in json.dumps([row.inputs, row.options])
    job = solver.take(job_id)
    deadline = time.monotonic() + 30
    while fetch_job(empty_runs, job_id).state != "done":
        assert time.monotonic() < deadline, f"the job is {job.state} after 30 s"
        time.sleep(0.02)
    assert set(store.objects) == {job_output_key(str(job_id), name) for name in
                                  ("damaged-part.json", "patch.step", *(f"{state}-{what}" for state in ("undamaged", "damaged", "repaired")
                                                                     for what in ("field.json", "abaqus.inp", "ansys.cdb")))}
    assert client.get(f"{DAMAGES}/{job_id}/model", params={"program": "ansys", "state": "repaired"}).text == "the repaired part for ansys"
    status = client.get(f"{DAMAGES}/{job_id}").json()
    assert status["state"] == "done" and client.get(f"{DAMAGES}/{job_id}/field?state=repaired").json()["shows"] == {"state": "repaired"}
    run = fetch_run(empty_runs, uuid.UUID(status["run_id"]))
    assert run.endpoint == DAMAGES and run.inputs == row.inputs
    assert run.response == {"state": "done", "patched": True, "walls": 2, "regions": 1, "elements": 5000, "seconds": 2.5, "job_id": str(job_id)}


# ------------------------------------------------------------------------------------------- the real tools behind the route

FEA = Path(__file__).resolve().parents[2] / "fea"
READY = bool(list((FEA / ".venv").glob("lib/python*/site-packages/gmsh*"))) and part_damage_command() is not None
WRITE_PANEL = (  # the fea test library's public skin panel written as a STEP file, as its own tests write it (never a customer's part)
    "import sys; from pathlib import Path; sys.path[:0] = [str(Path('tests').resolve())]; from part_library import LIBRARY; "
    "from test_part_map import written; from test_plate_step import Drawn; "
    "print(written(Drawn(Path(sys.argv[1])), next(p for p in LIBRARY if p.name == 'skin-panel-surface')))")


@pytest.mark.skipif(not READY, reason="the fea environment with Gmsh (uv sync --extra mesh in fea/) is not installed")
def test_a_public_panel_is_damaged_and_patched_as_a_job_by_the_real_tools(tmp_path, monkeypatch):
    """The skin panel of the fea test library ([0/90]2s of IM7/8552, clamped at x = 0 and pulled 2 kN at x = 200), damaged through at its
    middle and patched through this route by the damaged part's own tool. The numbers are the fea package's tests' to judge; here the
    three states stand in the order an engineer expects, and a damage the reader refuses is refused in its own sentence."""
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
    monkeypatch.setattr(app.state, "coupon_jobs", CouponJobs(None, lambda *a: None, tmp_path / "jobs", damage=part_damage_command()), raising=False)
    damage = {"wall": "W1", "at_mm": [100.0, 40.0, 0.0], "diameter_mm": 24.0, "depth": "through"}
    try:
        request = {"file_base64": encoded, "part_map": page["read"]["map"], "setup": page["setup"], "damage": damage}
        refused = client.post(DAMAGES, json={**request, "damage": {**damage, "wall": "W9"}})
        assert refused.status_code == 422 and refused.json()["detail"]["problem"] == "The damage's wall W9 is not a wall of the part map."
        answer = client.post(DAMAGES, json=request)
        assert answer.status_code == 202, answer.text
        status = ended(answer.json()["job_id"], within_s=300)
    finally:
        live.close()
    assert status["state"] == "done", (status["problem"], status["message"])
    result = status["result"]
    undamaged, damaged, repaired = (row["carries"]["factor"] for row in result["states"])
    assert damaged < 0.95 * undamaged and repaired > damaged and result["patch"]["plies"] == 8
    field = client.get(f"{DAMAGES}/{status['job_id']}/field", params={"state": "repaired"}).json()
    assert field["schema"] == "anisotropy.part-field.v1" and field["shows"]["state"] == "repaired"
    patch = client.get(f"{DAMAGES}/{status['job_id']}/model", params={"program": "step"})
    assert patch.status_code == 200 and patch.text.count("MANIFOLD_SOLID_BREP") == 8 and "Ply 8, " in patch.text
    for program, says in (("abaqus", "*Element, type=S4"), ("ansys", "ET,1,181")):
        assert says in client.get(f"{DAMAGES}/{status['job_id']}/model", params={"program": program, "state": "repaired"}).text
