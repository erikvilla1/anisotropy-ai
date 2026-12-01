"""A flat panel brought in as a STEP file, read into a plate's sizes through the API (ADR-0147): POST /v1/imported-shapes passes the
file and the plate's values to `studio_tool.py step` in a process of its own, answers what the file holds with the typed changes that
would set the size rows, changes nothing, keeps nothing of the file, and treats the file as someone else's: a size limit before it is
parsed, a time limit that stops the reader whole, and refusal words that name no folder of this machine. A stand-in for the tool plays
`step` in most of these tests, so they need neither the fea environment nor Gmsh; fea/tests/test_plate_step.py reads the shapes
themselves. The tests at the end run the real tool behind the route, where the fea environment holds Gmsh, and are skipped where it
does not; CI's fea job runs this file with `ANISOTROPY_TESTS_REQUIRE_GMSH=on`, where they fail instead of skipping (ADR-0114 amendment 4)."""

import base64
import hashlib
import json
import os
import shutil
import sys
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access
from anisotropy_api import live as live_module
from anisotropy_api import setup_tools as tools
from anisotropy_api import coupon_jobs
from anisotropy_api.coupon_jobs import FEA, STUDIO, studio_command
from anisotropy_api.live import STEP_AT_ONCE, STEP_ENVIRONMENT, STEP_OF_YOURS, STEP_OWN_LIMIT_OVER_S, LiveSolver, step_environment
from anisotropy_api.main import IMPORTED_SHAPES, SHAPE_BUILDER_ABSENT, STEP_NOT_READ, app
from anisotropy_api.schemas import FORM_LIMIT_BYTES, STEP_BODY_LIMIT, STEP_LIMIT_BYTES
from anisotropy_api.settings import DATABASE_VARIABLE, LIVE_WORKERS_VARIABLE, RECORDING_VARIABLE, UNPOOLED_DATABASE_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, TEAM, key_for, service_token, token
from conftest import TEST_URL, needs_test_database
from test_coupon_step_api import needs_gmsh  # the mark of a test that needs Gmsh in the fea environment: a skip, or under CI's switch a failure

STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py step: the file's own text says what it does, and the answer says what the tool was given."""
import argparse, json, os, pathlib, signal, sys, time

parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("step"); p.add_argument("file"); p.add_argument("--values", required=True); p.add_argument("--out", required=True)
p.add_argument("--limit-s")
args = parser.parse_args()
words = pathlib.Path(args.file).read_text(encoding="utf-8").split()
values = json.loads(pathlib.Path(args.values).read_text(encoding="utf-8"))
out = pathlib.Path(args.out)
out.mkdir(parents=True)
seen = {"every": args.every_test, "root": args.root, "file": pathlib.Path(args.file).name, "folder": str(pathlib.Path(args.file).parent), "values": values,
        "environment": dict(os.environ), "limit": args.limit_s}
say = lambda answer: (out / "step.json").write_text(json.dumps(answer), encoding="utf-8")
if words[0] == "WAITS":  # WAITS <a file to leave this process's id in> <a file to wait for>, then the panel below
    pathlib.Path(words[1]).write_text(str(os.getpid()), encoding="utf-8")
    for _ in range(600):
        if pathlib.Path(words[2]).exists():
            break
        time.sleep(0.05)
    words = "PANEL 300 150 2.5 none".split()
if words[0] == "PANEL":  # PANEL length width thickness hole|none
    length, width, thickness, hole = words[1:5]
    hole = None if hole == "none" else hole
    say({"state": "read", "units": values.get("units", "mm-MPa"), "unit": "mm",
         "found": {"length": length, "width": width, "thickness": thickness, "hole_diameter": hole},
         "found_mm": {"length": float(length), "width": float(width), "thickness": float(thickness), "hole_diameter": None if hole is None else float(hole)},
         "file_unit": "inches", "length_from": "longer", "rows": {"length": length, "width": width, "hole_diameter": hole or ""},
         "layup": {"thickness": "1.46304", "plies": 8, "difference": "1.03696", "file_is": "thicker"}, "then": None, "seen": seen})
elif words[0] == "REFUSED":
    say({"state": "refused", "problem": "The panel has 2 holes or cut-outs. A plate here has one round hole at its centre; several holes are not read yet"})
elif words[0] == "CHECK":
    say({"state": "refused", "problem": "The file holds a flat panel of 100 by 60 mm, and this plate's own check does not accept those sizes",
         "check": {"state": "fail", "message": "the two tabs, 120 mm, must be shorter than the length, 100 mm", "rows": ["Length (mm)"]}})
elif words[0] == "NOGMSH":
    say({"state": "unavailable", "problem": "Gmsh is not available; from fea/ run `uv sync --extra mesh`"})
elif words[0] == "BLOCKED":
    say({"state": "blocked", "problem": "values.json: form_version '0.1' is not one this tool reads"})
elif words[0] == "SLEEPS":  # SLEEPS <a file to leave this process's id in>
    pathlib.Path(words[1]).write_text(str(os.getpid()), encoding="utf-8")
    time.sleep(60)
elif words[0] == "DIES":  # DIES [the signal's name]
    os.kill(os.getpid(), getattr(signal, words[1]) if len(words) > 1 else signal.SIGSEGV)
elif words[0] == "STOPS":  # an error of the tool's own, which names its folder
    raise OSError(36, "File name too long", str(out / ("A" * 300)))
elif words[0] == "SILENT":
    pass
'''

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing is recorded here
PLATE = {"form": {"test": "plate", "units": "mm-MPa", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "45", "ply_2": "0",
                  "ply_3": "-45", "ply_4": "90", "symmetric": "yes", "element_size": "", "date": "2026-11-26"},
         "plate": {"supports": [{"region": "Edge-Bottom", "dofs": [1, 2, 3, 4, 5, 6]}], "loads": [{"region": "Edge-Top", "kind": "force", "dof": 2, "total": "10000"}],
                   "regions": []}}
COUPON = {"form": {"test": "unnotched tension", "length": "250", "width": "25", "library": "im7-8552", "ply_1": "0", "control": "displacement", "value": "1"},
          "plate": {"supports": [], "loads": [], "regions": []}}


def with_form(content: dict, **rows: str) -> dict:
    return {**content, "form": {**content["form"], **rows}}


def sent(file: bytes | str, content: dict = PLATE) -> dict:
    data = file.encode("utf-8") if isinstance(file, str) else file
    return {"content": content, "file_base64": base64.b64encode(data).decode("ascii")}


def solver(tmp_path, workers: int = 0, **kwargs) -> LiveSolver:
    stand_in = tmp_path / "studio_stand_in.py"
    stand_in.write_text(STAND_IN, encoding="utf-8")
    return LiveSolver([sys.executable, str(stand_in)], tmp_path / "live", workers, **{"timeout_s": 20.0, "wait_s": 20.0, **kwargs})


@pytest.fixture(params=[0, 1], ids=["no warm worker", "a warm worker configured"])
def tool(tmp_path, monkeypatch, request):
    """The stand-in has no `serve`: a read handed to a warm worker would fail, so both cases pass only while each file gets a process of its own."""
    live = solver(tmp_path, request.param)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    yield live
    live.close()


def nothing_left(tmp_path) -> bool:
    return not (tmp_path / "live").exists() or not any((tmp_path / "live").iterdir())


# --- what the file holds, and the changes that would set the size rows -------------------------------------------------------------

def test_a_panel_is_answered_with_its_sizes_and_the_changes_that_would_set_the_plates_rows(tool, tmp_path):
    answer = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35"))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "read" and body["problem"] is None and body["run_id"] is None  # nothing is recorded without the lifespan
    assert body["found"] == {"length": "300", "width": "150", "thickness": "2.5", "hole_diameter": "6.35"}
    assert (body["units"], body["unit"], body["file_unit"], body["length_from"]) == ("mm-MPa", "mm", "inches", "longer")
    assert body["layup"] == {"thickness": "1.46304", "plies": 8, "difference": "1.03696", "file_is": "thicker"}
    assert body["changes"] == [{"action": "row", "key": "length", "value": "300"}, {"action": "row", "key": "width", "value": "150"},
                               {"action": "row", "key": "hole_diameter", "value": "6.35"}]
    assert body["done"] == ["Length (mm): 250 → 300", "Width (mm): 25 → 150", "Hole diameter (mm): blank → 6.35"]
    assert body["digest"] == tools.content_digest(PLATE)
    assert body["content"] == {"form": {**PLATE["form"], "length": "300", "width": "150", "hole_diameter": "6.35"}, "plate": PLATE["plate"]}
    assert "seen" not in body and body["seconds"] > 0
    assert nothing_left(tmp_path), "nothing of the file is kept once it is answered"


def test_the_answer_is_what_a_typed_change_of_the_same_rows_previews(tool):
    """The changes are the workspace's own typed changes (ADR-0143): previewed at their own address they give the same lines and the same
    setup, so applying them is the path every other proposed change takes."""
    body = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35")).json()
    preview = client.post("/v1/workspace/setup-changes", json={"content": PLATE, "changes": body["changes"]}).json()
    assert preview["ok"] and (preview["done"], preview["digest"], preview["content"]) == (body["done"], body["digest"], body["content"])


def test_the_thickness_is_never_a_change_because_a_plates_thickness_is_its_layups(tool):
    body = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none")).json()
    assert body["found"]["thickness"] == "2.5" and body["layup"]["file_is"] == "thicker"
    assert [change["key"] for change in body["changes"]] == ["length", "width"]
    assert not any("thickness" in line.lower() for line in body["done"]) and "thickness" not in body["content"]["form"]


def test_a_row_that_already_holds_the_size_is_left_out_and_a_plate_of_the_files_sizes_changes_nothing(tool):
    body = client.post(IMPORTED_SHAPES, json=sent("PANEL 250 150 2.5 none")).json()
    assert body["changes"] == [{"action": "row", "key": "width", "value": "150"}] and body["done"] == ["Width (mm): 25 → 150"]
    written_otherwise = with_form(PLATE, length="250.0", width="1.5e2")  # the same numbers, written another way
    same = client.post(IMPORTED_SHAPES, json=sent("PANEL 250 150 2.5 none", written_otherwise)).json()
    assert same["state"] == "read" and same["changes"] == [] and same["done"] == []
    assert same["content"] == written_otherwise and same["digest"] == tools.content_digest(written_otherwise)


def test_a_panel_with_no_hole_blanks_the_holes_row_of_a_plate_that_has_one(tool):
    body = client.post(IMPORTED_SHAPES, json=sent("PANEL 250 25 2.5 none", with_form(PLATE, hole_diameter="6"))).json()
    assert body["found"]["hole_diameter"] is None
    assert body["changes"] == [{"action": "row", "key": "hole_diameter", "value": ""}] and body["done"] == ["Hole diameter (mm): 6 → blank"]
    assert body["content"]["form"]["hole_diameter"] == ""


def test_the_tool_is_given_the_plates_values_every_test_and_a_file_named_by_the_api(tool, tmp_path, monkeypatch):
    """The file's name is never asked for, so it cannot be used as a path: the tool reads `shape.step` in a folder the API made."""
    seen = {}
    read_step = LiveSolver.read_step

    def spy(self, content, values, root=None):
        found = read_step(self, content, values, root)
        seen.update(found.head.get("seen", {}))
        return found

    monkeypatch.setattr(LiveSolver, "read_step", spy)
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35")).status_code == 200
    assert seen["every"] is True and seen["file"] == "shape.step" and Path(seen["folder"]).parent == tmp_path / "live"
    assert seen["values"] == tools.plate_values(PLATE) and seen["values"]["input"] == "plate"
    assert client.post(IMPORTED_SHAPES, json={**sent("PANEL 300 150 2.5 6.35"), "name": "../../etc/passwd.step"}).status_code == 422, "a name is no field of the request"


# --- refused: what the file holds, and nothing to apply -----------------------------------------------------------------------------

def test_a_refused_file_is_answered_with_what_it_holds_and_no_change(tool, tmp_path):
    answer = client.post(IMPORTED_SHAPES, json=sent("REFUSED"))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "refused" and body["changes"] == [] and body["done"] == [] and body["content"] is None and body["digest"] is None
    assert body["problem"] == "The panel has 2 holes or cut-outs. A plate here has one round hole at its centre; several holes are not read yet."
    assert nothing_left(tmp_path)


def test_sizes_the_plates_own_check_refuses_come_with_the_checks_words(tool):
    body = client.post(IMPORTED_SHAPES, json=sent("CHECK")).json()
    assert body["state"] == "refused" and body["problem"].endswith("this plate's own check does not accept those sizes.")
    assert body["check"] == {"state": "fail", "message": "the two tabs, 120 mm, must be shorter than the length, 100 mm", "rows": ["Length (mm)"]}


def test_a_setup_that_is_not_a_plates_is_refused_before_any_tool_runs(tmp_path, monkeypatch):
    monkeypatch.setattr(app.state, "live", LiveSolver(["/no/such/tool"], tmp_path / "live", 0), raising=False)
    answer = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none", COUPON))
    assert answer.status_code == 422 and answer.json()["detail"] == ("A flat panel is read into a plate: these are a plate's values, and this "
                                                                     "model is a unnotched tension")
    assert nothing_left(tmp_path)


# --- the file is someone else's: a size limit, a time limit, and words that name nothing of this machine ----------------------------

def test_the_size_limit_is_the_other_base64_files_and_holds_before_the_request_is_parsed(tmp_path, monkeypatch):
    monkeypatch.setattr(app.state, "live", LiveSolver(["/no/such/tool"], tmp_path / "live", 0), raising=False)
    assert STEP_LIMIT_BYTES == FORM_LIMIT_BYTES == 5_000_000
    too_large = "A STEP file read here is at most 5000000 bytes"
    over = client.post(IMPORTED_SHAPES, json=sent(b"A" * (STEP_LIMIT_BYTES + 1)))
    assert over.status_code == 413 and over.json()["detail"] == too_large
    huge = client.post(IMPORTED_SHAPES, content=b'{"content": ' + b" " * STEP_BODY_LIMIT + b"}", headers={"Content-Type": "application/json"})
    assert huge.status_code == 413 and huge.json()["detail"] == too_large

    def chunks():  # no length declared: the body is counted as it arrives
        for _ in range(STEP_BODY_LIMIT // 1_000_000 + 2):
            yield b" " * 1_000_000

    streamed = client.post(IMPORTED_SHAPES, content=chunks(), headers={"Content-Type": "application/json"})
    assert streamed.status_code == 413 and streamed.json()["detail"] == too_large
    assert nothing_left(tmp_path)


def test_a_file_at_the_limit_is_read(tool):
    file = b"PANEL 300 150 2.5 none " + b" " * (STEP_LIMIT_BYTES - 23)
    assert len(file) == STEP_LIMIT_BYTES
    answer = client.post(IMPORTED_SHAPES, json=sent(file))
    assert answer.status_code == 200 and answer.json()["state"] == "read"


@pytest.mark.parametrize("body", [
    {"content": PLATE, "file_base64": "not base64!"}, {"content": PLATE, "file_base64": ""}, {"content": PLATE}, {"file_base64": "QQ=="},
    {"content": {"form": {"test": "plate"}, "plate": {}, "file": "x"}, "file_base64": "QQ=="}, {"content": PLATE, "file_base64": "QQ==", "path": "/etc/passwd"},
], ids=["not base64", "an empty file", "no file", "no setup", "an unknown field of the setup", "an unknown field"])
def test_a_request_that_is_not_a_file_and_a_setup_is_refused_by_field(tmp_path, monkeypatch, body):
    monkeypatch.setattr(app.state, "live", LiveSolver(["/no/such/tool"], tmp_path / "live", 0), raising=False)
    answer = client.post(IMPORTED_SHAPES, json=body)
    assert answer.status_code == 422 and nothing_left(tmp_path)
    assert client.post(IMPORTED_SHAPES, content=b"ISO-10303-21;", headers={"Content-Type": "application/json"}).status_code == 422


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@pytest.mark.skipif(os.name != "posix", reason="a process group is stopped by its id on POSIX")
def test_a_read_that_outlasts_the_time_allowed_is_stopped_whole_and_answered_as_a_refusal(tmp_path, monkeypatch):
    monkeypatch.setattr(app.state, "live", solver(tmp_path, timeout_s=1.0), raising=False)
    marker = tmp_path / "pid.txt"
    started = time.perf_counter()
    answer = client.post(IMPORTED_SHAPES, json=sent(f"SLEEPS {marker}"))
    assert answer.status_code == 200, answer.text
    assert time.perf_counter() - started < 15
    body = answer.json()
    assert body["state"] == "refused" and body["changes"] == []
    assert body["problem"] == "Reading this file took longer than 1 seconds, so it was stopped and nothing was read from it."
    pid = int(marker.read_text(encoding="utf-8"))
    for _ in range(50):
        if not alive(pid):
            break
        time.sleep(0.1)
    assert not alive(pid), "the reader is stopped with the request, not left running"
    assert nothing_left(tmp_path)


def test_the_reader_is_given_a_limit_of_its_own_a_little_past_the_time_allowed_here(tool, monkeypatch):
    """The second review: a reader whose API process died had no limit of its own. It is told to end itself five seconds after the
    time allowed here (studio_tool.py's `hold_to`), so this process stops it first while it lives."""
    seen = {}
    read_step = LiveSolver.read_step

    def spy(self, *args, **kwargs):
        found = read_step(self, *args, **kwargs)
        seen.update(found.head.get("seen", {}))
        return found

    monkeypatch.setattr(LiveSolver, "read_step", spy)
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35")).status_code == 200
    assert STEP_OWN_LIMIT_OVER_S == 5.0 and tool.timeout_s == 20.0
    assert seen["limit"] == "25"


def test_a_folder_a_process_that_died_mid_read_left_is_removed_at_the_start_and_before_each_read(tmp_path, monkeypatch):
    """The second review: an API process that died mid-read left the file's folder on disk, with the file in it. A folder of a STEP read
    untouched for twice the reader's own limit is no read's any longer: it goes when the API starts and before each read. A folder of a
    read under way, and anything that is not a STEP read's, stays."""
    live = tmp_path / "live"
    old = time.time() - 3600

    def left(name: str, when: float | None = None) -> Path:
        folder = live / name
        folder.mkdir(parents=True)
        (folder / "shape.step").write_text("ISO-10303-21;", encoding="utf-8")
        if when is not None:
            os.utime(folder, (when, when))
        return folder

    dead, under_way, other = left("step-dead", old), left("step-under-way"), left("job-old", old)
    started = solver(tmp_path)  # the API's start
    assert not dead.exists() and under_way.exists() and other.exists()
    later = left("step-later", time.time() - 2 * (started.timeout_s + STEP_OWN_LIMIT_OVER_S) - 5)
    monkeypatch.setattr(app.state, "live", started, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35")).status_code == 200
    assert not later.exists() and under_way.exists() and other.exists()
    assert sorted(p.name for p in live.iterdir()) == ["job-old", "step-under-way"], "the read's own folder went with its answer"
    started.close()


@pytest.mark.skipif(os.name != "posix", reason="a symbolic link and a folder's owner are POSIX's here")
def test_a_folder_to_read_in_that_is_a_link_or_another_users_is_neither_swept_nor_read_in(tmp_path, monkeypatch):
    """The third review: the API's folder for reads is a name in the machine's temporary folder that anyone there could take first. Given
    as a link to another folder, the sweep removed that folder's step-* entries. A folder that is a link, or is another user's, is never
    swept, and no file is written into it: the read is the page's 503."""
    victim = tmp_path / "victim"
    old = time.time() - 3600
    for name in ("step-my-notes", "step-1"):
        (victim / name).mkdir(parents=True)
        os.utime(victim / name, (old, old))
    link = tmp_path / "live-link"
    link.symlink_to(victim, target_is_directory=True)
    stand_in = tmp_path / "studio_stand_in.py"
    stand_in.write_text(STAND_IN, encoding="utf-8")
    linked = LiveSolver([sys.executable, str(stand_in)], link, 0, timeout_s=20.0, wait_s=20.0)
    assert sorted(p.name for p in victim.iterdir()) == ["step-1", "step-my-notes"], "the start swept nothing through the link"
    monkeypatch.setattr(app.state, "live", linked, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    answer = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"))
    assert answer.status_code == 503 and answer.json() == {"detail": STEP_NOT_READ}
    assert sorted(p.name for p in victim.iterdir()) == ["step-1", "step-my-notes"], "nothing swept, and no file written there"
    theirs = tmp_path / "theirs"
    (theirs / "step-old").mkdir(parents=True)
    os.utime(theirs / "step-old", (old, old))
    monkeypatch.setattr(os, "getuid", lambda: os.stat(theirs).st_uid + 1)  # the folder is another user's
    LiveSolver(None, theirs, 0)
    assert (theirs / "step-old").exists()


@pytest.mark.skipif(os.name != "posix", reason="a signal ends a process on POSIX")
def test_a_reader_that_dies_on_the_file_is_a_refusal_of_the_file_in_plain_words(tool, tmp_path):
    body = client.post(IMPORTED_SHAPES, json=sent("DIES")).json()
    assert body["state"] == "refused"
    assert body["problem"] == "This file could not be read: reading it stopped before it finished, and nothing was read from it."
    assert nothing_left(tmp_path)


@pytest.mark.skipif(os.name != "posix", reason="a signal ends a process on POSIX")
@pytest.mark.skipif(shutil.which("uv") is None or not (FEA / ".venv").is_dir(), reason="no fea environment here, which `uv run --project fea` would build")
@pytest.mark.parametrize("name", ["SIGSEGV", "SIGBUS", "SIGALRM", "SIGXCPU", "SIGKILL", "SIGABRT"])
def test_a_reader_a_signal_ends_is_a_refusal_through_uv_as_the_service_starts_it(tmp_path, monkeypatch, name):
    """The third review: the service starts the reader through `uv run` (`studio_command`), and uv answers a child a signal ended with
    128 and the signal's number, not with a negative code: a file the kernel fell over on, or a reader its own limit ended (SIGALRM,
    SIGXCPU), was a 503 with no record. It is the same refusal as a reader started directly."""
    stand_in = tmp_path / "studio_stand_in.py"
    stand_in.write_text(STAND_IN, encoding="utf-8")
    monkeypatch.setattr(coupon_jobs, "STUDIO", stand_in)
    monkeypatch.setenv("UV_NO_SYNC", "1")  # the fea environment as it is: the stand-in needs nothing of it
    command = studio_command()
    assert command is not None and command[1:4] == ["run", "--project", str(FEA)] and command[-1] == str(stand_in)
    monkeypatch.setattr(app.state, "live", LiveSolver(command, tmp_path / "live", 0, timeout_s=60.0, wait_s=60.0), raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    answer = client.post(IMPORTED_SHAPES, json=sent(f"DIES {name}"))
    assert answer.status_code == 200, answer.text
    assert answer.json()["state"] == "refused"
    assert answer.json()["problem"] == "This file could not be read: reading it stopped before it finished, and nothing was read from it."
    assert nothing_left(tmp_path)


@pytest.mark.parametrize("file", ["STOPS", "SILENT"], ids=["the tool fails naming its folder", "the tool writes no answer"])
def test_a_tool_that_fails_is_a_503_that_names_no_folder_of_this_machine(tool, tmp_path, capsys, file):
    answer = client.post(IMPORTED_SHAPES, json=sent(file))
    assert answer.status_code == 503 and answer.json() == {"detail": STEP_NOT_READ}
    assert str(tmp_path) not in answer.text and "live" not in answer.text
    assert "a STEP file was not read" in capsys.readouterr().out, "the cause stays in the log"
    assert nothing_left(tmp_path)


def test_no_gmsh_and_no_tool_are_503s_in_the_pages_words(tool, tmp_path, monkeypatch):
    absent = client.post(IMPORTED_SHAPES, json=sent("NOGMSH"))
    assert absent.status_code == 503 and absent.json() == {"detail": SHAPE_BUILDER_ABSENT} and "uv sync" not in absent.text
    blocked = client.post(IMPORTED_SHAPES, json=sent("BLOCKED"))
    assert blocked.status_code == 422 and blocked.json()["detail"].startswith("This plate's rows could not be read, so no file was read into it: ")
    monkeypatch.setattr(app.state, "live", LiveSolver(None, tmp_path / "live", 0), raising=False)
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none")).json() == {"detail": STEP_NOT_READ}


def test_at_most_two_files_are_read_at_one_time_and_the_next_is_told_to_try_again(tmp_path, monkeypatch):
    live = solver(tmp_path, wait_s=0.2)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    assert STEP_AT_ONCE == 2
    for _ in range(STEP_AT_ONCE):
        assert live.steps.acquire(blocking=False)  # two reads under way
    busy = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"))
    assert busy.status_code == 429 and busy.json() == {"detail": "The file reader is busy. Try again in a moment."}
    live.steps.release()
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none")).status_code == 200
    assert client.post(IMPORTED_SHAPES, json=sent("REFUSED")).status_code == 200, "a read gives its place back, whatever it answered"
    live.steps.release()


def test_a_file_waits_a_few_seconds_for_a_reader_and_not_the_live_solves_wait(tmp_path, monkeypatch):
    """A waiting request holds a thread of the server: with both readers busy the next file is told so after `STEP_WAIT_S`, whatever
    the wait of the live solve it shares its settings with."""
    assert live_module.STEP_WAIT_S == 5.0
    monkeypatch.setattr(live_module, "STEP_WAIT_S", 0.3)
    live = solver(tmp_path, wait_s=60.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    for _ in range(STEP_AT_ONCE):
        assert live.steps.acquire(blocking=False)
    started = time.perf_counter()
    busy = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"))
    assert busy.status_code == 429 and busy.json() == {"detail": "The file reader is busy. Try again in a moment."}
    assert 0.25 < time.perf_counter() - started < 20
    for _ in range(STEP_AT_ONCE):
        live.steps.release()


# --- one read at a time for each signed-in person, and a reader that holds none of the service's keys --------------------------------

@pytest.fixture
def behind_access(tmp_path, monkeypatch):
    """The route behind Access, each request with its own token; nothing is recorded. The folder of coupons of whoever asks is a stand-in's."""
    live = solver(tmp_path)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    monkeypatch.setattr(app.state, "coupon_jobs", SimpleNamespace(root_of=lambda email: tmp_path / "coupons"), raising=False)
    yield live
    live.close()


def reading(tmp_path, headers: dict, name: str = "first"):
    """A read under way for whoever `headers` sign in: its thread, where its answer lands, and the file that lets its reader finish."""
    marker, go, answers = tmp_path / f"{name}-pid.txt", tmp_path / f"{name}-go.txt", []
    thread = threading.Thread(target=lambda: answers.append(client.post(IMPORTED_SHAPES, json=sent(f"WAITS {marker} {go}"), headers=headers)))
    thread.start()
    for _ in range(400):  # the reader has started: the read holds its place
        if marker.exists():
            break
        time.sleep(0.05)
    assert marker.exists(), "the stand-in reader did not start"
    return thread, answers, go


def test_one_person_has_one_file_read_at_a_time_and_is_told_so_at_once_while_another_person_is_read(behind_access, tmp_path):
    """Two readers serve everyone (`STEP_AT_ONCE`). One person asking twice would hold both, so a second file of the same person is
    answered 429 at once, in words of its own, and the second reader stays free for someone else."""
    mine, theirs = {access.HEADER: token()}, {access.HEADER: token(email="someone-else@example.com")}
    thread, answers, go = reading(tmp_path, mine)
    try:
        started = time.perf_counter()
        second = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"), headers=mine)
        assert second.status_code == 429 and second.json() == {"detail": STEP_OF_YOURS}
        assert STEP_OF_YOURS == "A file of yours is being read already. Wait for its answer, then read the next file."
        assert time.perf_counter() - started < 10, "told at once, not after the wait for a free reader"
        other = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"), headers=theirs)
        assert other.status_code == 200 and other.json()["state"] == "read", "another person's file is read meanwhile"
    finally:
        go.write_text("go", encoding="utf-8")
        thread.join(timeout=60)
    assert not thread.is_alive() and answers[0].status_code == 200 and answers[0].json()["state"] == "read"
    after = client.post(IMPORTED_SHAPES, json=sent("REFUSED"), headers=mine)
    assert after.status_code == 200 and after.json()["state"] == "refused", "the place is given back with the answer"
    assert client.post(IMPORTED_SHAPES, json=sent("STOPS"), headers=mine).status_code == 503
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"), headers=mine).status_code == 200, "and after a read that failed"
    assert behind_access.reading == set() and nothing_left(tmp_path)


def test_requests_with_no_signed_in_email_share_only_the_two_readers(behind_access, tmp_path, monkeypatch):
    """A service token has no email (the site's own checks), and a local API has no sign-in: neither is one person, so each is held to
    the two readers of the service alone."""
    service = {access.HEADER: service_token()}
    thread, answers, go = reading(tmp_path, service)
    try:
        assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"), headers=service).status_code == 200
    finally:
        go.write_text("go", encoding="utf-8")
        thread.join(timeout=60)
    assert answers[0].status_code == 200
    monkeypatch.setattr(app.state, "access_verifier", None, raising=False)  # no sign-in in front of the API
    thread, answers, go = reading(tmp_path, {}, "local")
    try:
        assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none")).status_code == 200
    finally:
        go.write_text("go", encoding="utf-8")
        thread.join(timeout=60)
    assert answers[0].status_code == 200 and behind_access.reading == set()


def test_a_person_refused_for_the_two_readers_being_busy_holds_no_place_of_their_own(behind_access, tmp_path):
    behind_access.wait_s = 0.2
    mine = {access.HEADER: token()}
    for _ in range(STEP_AT_ONCE):
        assert behind_access.steps.acquire(blocking=False)
    busy = client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"), headers=mine)
    assert busy.status_code == 429 and busy.json() == {"detail": "The file reader is busy. Try again in a moment."}
    for _ in range(STEP_AT_ONCE):
        behind_access.steps.release()
    assert behind_access.reading == set()
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 none"), headers=mine).status_code == 200


SECRETS = {DATABASE_VARIABLE: "postgresql://someone:a-password@db.example/records", UNPOOLED_DATABASE_VARIABLE: "postgresql://someone:a-password@db.example/direct",
           "ANTHROPIC_API_KEY": "a-model-key", "ANTHROPIC_AUTH_TOKEN": "a-model-token", "ANISOTROPY_R2_SECRET_ACCESS_KEY": "a-store-key",
           "AWS_SECRET_ACCESS_KEY": "another-store-key", "HTTPS_PROXY": "http://someone:a-password@proxy.example:3128", "ANISOTROPY_NOT_ON_THE_LIST": "anything"}


def test_the_reader_is_started_with_none_of_the_services_keys(tool, monkeypatch):
    """The file is someone else's and the kernel that reads it is large: the process that reads it is given the few names uv and Python
    need to find the fea environment (`STEP_ENVIRONMENT`), and nothing else the API process holds."""
    for name, value in SECRETS.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("UV_PUBLISH_TOKEN", "a-publishing-token")
    monkeypatch.setenv("UV_FROZEN", "1")
    seen = {}
    read_step = LiveSolver.read_step

    def spy(self, *args, **kwargs):
        found = read_step(self, *args, **kwargs)
        seen.update(found.head.get("seen", {}))
        return found

    monkeypatch.setattr(LiveSolver, "read_step", spy)
    assert client.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35")).status_code == 200
    given = seen["environment"]
    for name, value in {**SECRETS, "UV_PUBLISH_TOKEN": "a-publishing-token"}.items():
        assert name not in given and value not in given.values(), f"{name} reached the reader"
    assert given["PYTHONIOENCODING"] == "utf-8" and given["UV_FROZEN"] == "1" and given.get("PATH") == os.environ.get("PATH")
    kept = step_environment({**SECRETS, "PATH": "/usr/bin", "HOME": "/home/someone", "UV_NO_SYNC": "1", "UV_INDEX_URL": "https://someone:a-password@index.example"})
    assert kept == {"PATH": "/usr/bin", "HOME": "/home/someone", "UV_NO_SYNC": "1", "PYTHONIOENCODING": "utf-8"}
    assert not [name for name in STEP_ENVIRONMENT if any(word in name for word in ("KEY", "TOKEN", "SECRET", "PASSWORD", "URL", "PROXY", "DATABASE"))]


# --- recorded by its digest; applied as a version like any other change -------------------------------------------------------------

@pytest.fixture
def recording(empty_runs, monkeypatch, tmp_path):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(LIVE_WORKERS_VARIABLE, "0")
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as recorded:
        app.state.live = solver(tmp_path)
        yield recorded
        app.state.live.close()


@needs_test_database
def test_a_read_is_recorded_by_the_files_size_and_digest_and_never_the_file(recording):
    file = b"PANEL 300 150 2.5 6.35 a-word-only-the-file-holds"
    answer = recording.post(IMPORTED_SHAPES, json=sent(file))
    assert answer.status_code == 200 and answer.json()["run_id"] == answer.headers["X-Anisotropy-Run-Id"]
    run = recording.get(f"/v1/runs/{answer.json()['run_id']}").json()
    assert run["actor"] == "studio" and run["endpoint"] == IMPORTED_SHAPES
    assert run["inputs"] == {"bytes": len(file), "sha256": hashlib.sha256(file).hexdigest(), "setup_sha256": tools.content_digest(PLATE)}
    assert run["response"]["state"] == "read" and run["response"]["changes"] == 3 and run["response"]["found_mm"]["length"] == 300.0
    assert "a-word-only-the-file-holds" not in json.dumps(run) and base64.b64encode(file).decode("ascii") not in json.dumps(run)

    refused = recording.post(IMPORTED_SHAPES, json=sent("REFUSED"))
    run = recording.get(f"/v1/runs/{refused.json()['run_id']}").json()
    assert run["status"] == "rejected" and run["error"].startswith("The panel has 2 holes") and run["inputs"]["bytes"] == 7


@needs_test_database
def test_the_files_changes_are_applied_to_a_kept_project_as_a_version_like_any_other(recording):
    """What the page does on Apply: the answer's typed changes go to the project's own address with the digest its preview gave and
    `by: you`; the setup is replaced and kept as a version, and a setup that changed since is refused with 409."""
    pid = str(uuid.uuid4())
    kept = {**PLATE, "analysis": "none"}  # a project's content holds more than the setup; the digest to apply on is the project's own
    assert recording.put(f"/v1/projects/{pid}", json={"kind": "fea", "name": "Panel", "content": kept}).status_code == 201
    read = recording.post(IMPORTED_SHAPES, json=sent("PANEL 300 150 2.5 6.35")).json()
    preview = recording.post(f"/v1/projects/{pid}/setup-changes", json={"changes": read["changes"]}).json()
    assert preview["ok"] and preview["done"] == read["done"] and preview["version"] is None
    assert recording.get(f"/v1/projects/{pid}").json()["content"] == kept, "reading a file and previewing its changes keep nothing"
    apply = {"changes": read["changes"], "apply": True, "base": preview["digest"], "by": "you", "why": "Read from a CAD file"}  # the page's fixed words: no file's name
    assert recording.put(f"/v1/projects/{pid}", json={"kind": "fea", "name": "Panel", "content": with_form(kept, symmetric="no")}).status_code == 200
    changed = recording.post(f"/v1/projects/{pid}/setup-changes", json=apply)
    assert changed.status_code == 409 and "changed since" in changed.json()["detail"], "the setup the changes were worked out on is gone"
    assert recording.put(f"/v1/projects/{pid}", json={"kind": "fea", "name": "Panel", "content": kept}).status_code == 200
    applied = recording.post(f"/v1/projects/{pid}/setup-changes", json=apply)
    assert applied.status_code == 200, applied.text
    body = applied.json()
    form = {**PLATE["form"], "length": "300", "width": "150", "hole_diameter": "6.35"}
    assert body["project"]["content"] == {**kept, "form": form}
    assert body["version"] == {"n": 1, "at": body["version"]["at"], "by": "you", "why": "Read from a CAD file", "changes": read["done"], "form": form,
                               "plate": PLATE["plate"], "run": None}
    assert [v["n"] for v in recording.get(f"/v1/projects/{pid}/versions").json()] == [1]


# --- the real tool behind the route ---------------------------------------------------------------------------------------------------

ROWS = {"form": {"test": "plate", "units": "mm-MPa", "length": "123.4", "width": "77.7", "library": "im7-8552", "ply_1": "45", "ply_2": "0",
                 "ply_3": "-45", "ply_4": "90", "symmetric": "yes", "element_size": "5", "date": "2026-12-01"},
        "plate": {"supports": [{"region": "Edge-Left", "dofs": [1, 2, 3, 4, 5, 6]}], "loads": [{"region": "Edge-Right", "kind": "force", "dof": 1, "total": "1000"}],
                  "regions": []}}
OTHER = with_form(ROWS, length="250", width="100")  # the plate the file is read into: another size, and no hole


@pytest.fixture(scope="module")
def real_tool(tmp_path_factory):
    """fea/tools/studio_tool.py itself in the fea environment as it stands: warm for the file it writes, a process of its own for each it reads."""
    folder = tmp_path_factory.mktemp("real-tool")
    live = LiveSolver([shutil.which("uv"), "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO), "--root", str(folder / "coupons")],
                      folder / "live", 1, timeout_s=60.0, wait_s=60.0)
    yield live, folder
    live.close()


@pytest.fixture
def real(real_tool, monkeypatch):
    monkeypatch.setattr(app.state, "live", real_tool[0], raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    return real_tool[1]


def written(content: dict) -> bytes:
    """The plate's own STEP file, as the Download model menu saves it (ADR-0146)."""
    answer = client.post("/v1/coupon-jobs/model", params={"program": "step"}, json={"values": tools.plate_values(content)})
    assert answer.status_code == 200, answer.text
    return answer.content


@needs_gmsh
@pytest.mark.parametrize("sizes", [
    {"length": "123.4", "width": "77.7", "hole_diameter": "21.7"}, {"length": "123.4", "width": "77.7"},
    {"length": "60", "width": "180.25", "hole_diameter": "6.35"},  # wider than long: the side along y is the length, as the workspace draws it
], ids=["a plate with a hole", "a plate", "a plate wider than long, with a hole"])
def test_a_plate_the_product_writes_reads_back_to_the_same_sizes_through_both_routes(real, sizes):
    file = written(with_form(ROWS, **sizes))
    answer = client.post(IMPORTED_SHAPES, json=sent(file, OTHER))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "read", body
    assert body["found"] == {"length": sizes["length"], "width": sizes["width"], "thickness": "1.46304", "hole_diameter": sizes.get("hole_diameter")}
    assert body["file_unit"] == "millimetres" and body["length_from"] == "axes"
    assert body["layup"] == {"thickness": "1.46304", "plies": 8, "difference": "0", "file_is": "the same"}
    after = body["content"]["form"]
    assert {key: after.get(key, "") for key in ("length", "width", "hole_diameter")} == {"hole_diameter": "", **sizes}
    again = client.post(IMPORTED_SHAPES, json=sent(file, body["content"])).json()
    assert again["state"] == "read" and again["changes"] == [], "read into the plate it was written from, the file changes nothing"
    assert not any((real / "live").iterdir())


@needs_gmsh
@pytest.mark.parametrize("sizes, thickness", [
    ({"length": "250", "width": "10", "ply_thickness": "2", "element_size": "2"}, "16"),
    ({"length": "250", "width": "25", "ply_thickness": "3.75", "element_size": "5"}, "30"),
], ids=["16 thick and 10 wide", "30 thick and 25 wide"])
def test_a_plate_thicker_than_it_is_wide_is_refused_through_both_routes_with_its_sizes_and_never_read_with_its_width_for_its_thickness(real, sizes, thickness):
    """The second review: a plate thicker than it is wide came back with its width and its thickness swapped (the width row set to the
    thickness, with no refusal). With no hole its file lies along the axes with its thickness along z, which is then not its smallest
    side, so the file does not show which side is the thickness: it is refused with its sizes and changes nothing."""
    content = with_form(ROWS, **sizes)
    file = written(content)
    said = (f"The file does not show which side of the panel is its thickness: its sides along x, y and z are {sizes['width']} mm, {sizes['length']} mm "
            f"and {thickness} mm, the side along z is not its smallest, and no side is at most a third of each other side. Save the panel with its "
            "thickness along z and no larger than its other sides, or on its edge with its thickness at most a third of each other side.")
    for into in (OTHER, content):
        body = client.post(IMPORTED_SHAPES, json=sent(file, into)).json()
        assert body["state"] == "refused" and body["problem"] == said, body
        assert body["changes"] == [] and body["content"] is None
    assert not any((real / "live").iterdir())


@needs_gmsh
@pytest.mark.parametrize("sizes, thickness", [
    ({"length": "250", "width": "10", "ply_thickness": "2", "element_size": "1", "hole_diameter": "4"}, "16"),
    ({"length": "250", "width": "25", "ply_thickness": "3.75", "element_size": "5", "hole_diameter": "6"}, "30"),
], ids=["16 thick and 10 wide, with a hole", "30 thick and 25 wide, with a hole"])
def test_a_plate_thicker_than_it_is_wide_with_a_hole_reads_back_to_its_own_width_and_thickness_through_both_routes(real, sizes, thickness):
    """The second review refused these, the third found them refused again: the hole runs through the thickness, so its axis, along z,
    tells the thickness whatever the plate's proportions."""
    content = with_form(ROWS, **sizes)
    file = written(content)
    body = client.post(IMPORTED_SHAPES, json=sent(file, OTHER)).json()
    assert body["state"] == "read", body
    assert body["found"] == {"length": sizes["length"], "width": sizes["width"], "thickness": thickness, "hole_diameter": sizes["hole_diameter"]}
    assert body["length_from"] == "axes" and body["done"][0] == f"Width (mm): 100 → {sizes['width']}"
    again = client.post(IMPORTED_SHAPES, json=sent(file, content)).json()
    assert again["state"] == "read" and again["changes"] == [], "read into the plate it was written from, the file changes nothing"
    assert again["layup"] == {"thickness": thickness, "plies": 8, "difference": "0", "file_is": "the same"}
    assert not any((real / "live").iterdir())


@needs_gmsh
def test_a_plate_three_times_as_thick_as_it_is_wide_reads_as_a_panel_on_its_edge_and_the_preview_is_told_the_file_is_thinner_than_its_layup(real):
    """The case a file cannot tell apart (ADR-0147 amendment 1): a plate 4 wide and 12 thick lies in its file as a panel 12 wide standing on
    its 4 mm edge would, and is read so. Read into the plate it was written from, the answer still says the file is 8 mm thinner than the
    layup, which the preview states in so many words, and the width row it would change shows 4 → 12."""
    content = with_form(ROWS, length="100", width="4", ply_thickness="1.5", element_size="1")
    body = client.post(IMPORTED_SHAPES, json=sent(written(content), content)).json()
    assert body["state"] == "read", body
    assert body["found"] == {"length": "100", "width": "12", "thickness": "4", "hole_diameter": None} and body["length_from"] == "longer"
    assert body["layup"] == {"thickness": "12", "plies": 8, "difference": "8", "file_is": "thinner"}
    assert body["done"] == ["Width (mm): 4 → 12"]
    assert not any((real / "live").iterdir())


@needs_gmsh
def test_the_real_tool_reads_the_files_own_unit_and_answers_in_the_plates(real):
    """The same shape stated in centimetres is ten times the size; read into a plate in inches, the sizes are in inches."""
    file = written(with_form(ROWS, hole_diameter="21.7"))
    assert file.count(b"SI_UNIT(.MILLI.,.METRE.)") == 1
    body = client.post(IMPORTED_SHAPES, json=sent(file.replace(b"SI_UNIT(.MILLI.,.METRE.)", b"SI_UNIT(.CENTI.,.METRE.)"), OTHER)).json()
    assert body["state"] == "read" and body["file_unit"] == "centimetres"
    assert body["found"] == {"length": "1234", "width": "777", "thickness": "14.6304", "hole_diameter": "217"}
    inches = with_form(OTHER, units="in-psi", length="10", width="4", element_size="")
    body = client.post(IMPORTED_SHAPES, json=sent(file, inches)).json()
    assert body["state"] == "read" and body["unit"] == "in" and body["file_unit"] == "millimetres"
    assert body["found"]["length"] == "4.85826771654" and float(body["found"]["hole_diameter"]) == pytest.approx(21.7 / 25.4, rel=1e-11)
    assert body["done"][0] == "Length (in): 10 → 4.85826771654"


@needs_gmsh
@pytest.mark.parametrize("file, said", [
    (lambda step: b"*Heading\n** an Abaqus deck is no STEP file\n", "This is not a STEP file: a STEP file begins with ISO-10303-21;."),
    (lambda step: step[: len(step) // 2], "The file states no length unit, so its sizes cannot be read."),  # the unit is stated near the end
    (lambda step: step[: step.index(b"SI_UNIT(.MILLI.,.METRE.)") + 60], "The file could not be read as a STEP file: it begins as one, and its shape could not be read."),
    (lambda step: step.replace(b"SI_UNIT(.MILLI.,.METRE.)", b"SI_UNIT(.MICRO.,.METRE.)"), "The file states its lengths in a unit of 0.001 mm, which is not read."),
], ids=["not a STEP file", "half a STEP file", "a STEP file with its end cut off", "a unit that is not read"])
def test_the_real_tool_refuses_a_file_with_what_it_found_and_names_no_folder_and_no_kernel_error(real, file, said):
    answer = client.post(IMPORTED_SHAPES, json=sent(file(written(ROWS)), OTHER))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "refused" and body["problem"].startswith(said) and body["changes"] == [] and body["content"] is None
    for word in (str(real), "shape.step", "/tmp", "live", "Traceback", "OpenCASCADE", "Exception", "Error"):
        assert word not in body["problem"], body["problem"]
    assert not any((real / "live").iterdir())


@needs_gmsh
def test_the_real_tool_refuses_a_coupon_with_bonded_tabs_as_the_assembly_it_is(real):
    tabbed = {"form_version": "0.9", "filled_by": "A. Tester", "date": "2026-11-27", "material_code": "IM7", "layup_code": "L1", "standard": "none",
              "size_from": "own", "team_model": "not built yet", "test_data": "none", "symmetric": "yes", "library": "im7-8552", "G13": 4688.43,
              "G23": 3000.0, "control": "displacement", "value": 1.0, "element_size": 2.0, "angles": [45, 0, -45, 90], "test": "unnotched tension",
              "length": 237.3, "width": 19.7, "tab_length": 41.9, "tab_thickness": 1.7, "tab_bevel": 11.3, "tab_material": "E-glass ±45°"}
    file = client.post("/v1/coupon-jobs/model", params={"program": "step"}, json={"values": tabbed})
    assert file.status_code == 200, file.text
    body = client.post(IMPORTED_SHAPES, json=sent(file.content, OTHER)).json()
    assert body["state"] == "refused" and body["problem"] == "The file holds 5 solids, an assembly. One panel is read: save the panel alone as its own file."
