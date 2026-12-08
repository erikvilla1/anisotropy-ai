"""A part's whole model read at once through the API (ADR-0186): POST /v1/part-readings passes the map, the setup and an element size to
`studio_tool.py part-reading` in a process of its own, as a setup is checked (ADR-0168), answers the reading or why it was refused,
changes nothing and keeps nothing of the request. A stand-in for the tool plays `part-reading` in most of these tests, so they need
neither the fea environment nor Gmsh; fea/tests/test_part_reading.py holds the reading itself. The test at the end runs the real tool
on the part agent's skin panel, where the fea environment is synced."""

import json
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.coupon_jobs import FEA, STUDIO
from anisotropy_api.live import STEP_OWN_LIMIT_OVER_S, LiveSolver
from anisotropy_api.main import PART_READINGS, SETUP_BUSY, SETUP_NOT_CHECKED, app
from anisotropy_api.schemas import PART_SETUP_LIMIT_BYTES

STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py part-reading: the setup's schema says what it does, and the reading says what it was given."""
import argparse, json, os, pathlib, signal, sys, time

parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-reading"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
request = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
word = request["setup"]["schema"]
out = pathlib.Path(args.out)
out.mkdir(parents=True)
seen = {"file": pathlib.Path(args.request).name, "limit": args.limit_s, "environment": sorted(os.environ), "keys": sorted(request),
        "size": request.get("element_size_mm")}
say = lambda answer: (out / "part-reading.json").write_text(json.dumps(answer), encoding="utf-8")
reading = {"schema": "anisotropy.part-reading.v1", "state": "ready", "shape": {"walls": [{"id": "W1"}]},
           "missing": {"stops_the_solve": [], "to_say": [{"where": "W1", "says": "hole H1 of W1 gets about 11 elements"}]},
           "says": "The part is a plate.", "seen": seen, "situations": ["free-to-move", "point-force"]}
if word == "READ":
    say({"state": "read", "reading": reading})
elif word == "REFUSED":
    say({"state": "refused", "problem": "The setup's regions are not a list"})
elif word == "SLEEPS":
    time.sleep(60)
elif word == "DIES":
    os.kill(os.getpid(), signal.SIGSEGV)
elif word == "STOPS":
    raise OSError(36, "File name too long", str(out / ("A" * 300)))
'''

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing is recorded here
MAP = {"schema": "anisotropy.part-map.v1", "bodies": [], "walls": []}


def sent(word: str, part_map: dict = MAP, **more) -> dict:
    return {"part_map": part_map, "setup": {"schema": word}, **more}


@pytest.fixture
def tool(tmp_path, monkeypatch):
    stand_in = tmp_path / "studio_stand_in.py"
    stand_in.write_text(STAND_IN, encoding="utf-8")
    live = LiveSolver([sys.executable, str(stand_in)], tmp_path / "live", 0, timeout_s=5.0, wait_s=5.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    yield live
    live.close()


def nothing_left(tmp_path) -> bool:
    return not (tmp_path / "live").exists() or not any((tmp_path / "live").iterdir())


def test_a_model_is_answered_with_its_reading_and_nothing_of_the_request_is_kept(tool, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-the-reader-must-not-see")
    answer = client.post(PART_READINGS, json=sent("READ"))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "read" and body["problem"] is None and body["run_id"] is None and body["seconds"] > 0
    reading = body["reading"]
    assert reading["schema"] == "anisotropy.part-reading.v1" and reading["says"] == "The part is a plate."
    # the FEA agent's skills for the situations the reading names, as its files say them (ADR-0186 amendment 2)
    assert [s["name"] for s in reading["skills"]] == ["enough-support", "how-a-load-arrives"]
    assert reading["skills"][0]["says"].startswith("A part must be held against every rigid motion")
    seen = reading["seen"]
    assert seen["file"] == "request.json" and seen["keys"] == ["part_map", "setup"] and seen["size"] is None
    assert seen["limit"] == f"{tool.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
    assert "ANTHROPIC_API_KEY" not in seen["environment"]
    assert nothing_left(tmp_path)


def test_an_element_size_given_reaches_the_reader(tool, tmp_path):
    body = client.post(PART_READINGS, json=sent("READ", element_size_mm=1.5)).json()
    assert body["reading"]["seen"]["size"] == 1.5 and body["reading"]["seen"]["keys"] == ["element_size_mm", "part_map", "setup"]
    assert client.post(PART_READINGS, json=sent("READ", element_size_mm=0)).status_code == 422
    assert nothing_left(tmp_path)


def test_a_refusal_a_reader_that_outlasts_its_time_or_dies_is_answered_in_plain_words(tool, tmp_path):
    body = client.post(PART_READINGS, json=sent("REFUSED")).json()
    assert body["state"] == "refused" and body["reading"] is None and body["problem"] == "The setup's regions are not a list."
    body = client.post(PART_READINGS, json=sent("SLEEPS")).json()
    assert body["state"] == "refused" and body["problem"] == "Reading this model took longer than 5 seconds, so it was stopped."
    body = client.post(PART_READINGS, json=sent("DIES")).json()
    assert body["state"] == "refused" and body["problem"] == "This model could not be read: the reading stopped before it finished."
    answer = client.post(PART_READINGS, json=sent("STOPS"))
    assert answer.status_code == 503 and answer.json()["detail"] == SETUP_NOT_CHECKED and str(tmp_path) not in answer.text
    assert nothing_left(tmp_path)


def test_a_request_past_its_size_or_not_the_map_and_the_setup_is_refused_before_it_is_read(tool, tmp_path):
    assert client.post(PART_READINGS, json=sent("READ", {"schema": "x", "pad": "M" * PART_SETUP_LIMIT_BYTES})).status_code == 413
    assert client.post(PART_READINGS, json={"part_map": MAP}).status_code == 422
    assert client.post(PART_READINGS, json={**sent("READ"), "name": "skin"}).status_code == 422
    assert nothing_left(tmp_path)


def test_one_reading_at_a_time_for_a_signed_in_person(tool, monkeypatch):
    with tool.one_read_of("someone@example.com"):
        monkeypatch.setattr("anisotropy_api.main._email", lambda request: "someone@example.com")
        answer = client.post(PART_READINGS, json=sent("READ"))
    assert answer.status_code == 429 and answer.json()["detail"] == SETUP_BUSY


# --- the real tool behind the route ------------------------------------------------------------------------------------------------

def test_the_real_reader_reads_the_skin_panel_pinned_along_one_edge_free_to_turn_about_it(tmp_path, monkeypatch):
    """The part agent's skin panel (a surface, 200 x 80 mm with two holes) given a [0/90]s layup, pinned along its x = 0 edge and pushed
    down at the far one: read, the push turning it about the pinned edge, which the reading says stops the solve."""
    if shutil.which("uv") is None:
        pytest.skip("uv is not on PATH")
    panel = json.loads((Path(__file__).parents[2] / "tests" / "fixtures" / "part-agent" / "skin-panel-surface.json").read_text("utf-8"))
    live = LiveSolver([shutil.which("uv"), "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO), "--root", str(tmp_path / "c")],
                      tmp_path / "live", 1, timeout_s=60.0, wait_s=60.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in (0, 90, 90, 0)]}],
             "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "pinned"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": "E2"}], "force_N": [0, 0, -50]}]}
    try:
        answer = client.post(PART_READINGS, json={"part_map": panel, "setup": setup})
    finally:
        live.close()
    if answer.status_code == 503:
        pytest.skip("the fea environment is not synced here")
    body = answer.json()
    assert body["state"] == "read", body
    rigid = body["reading"]["supports_and_loads"]["rigid_body"]
    assert rigid["free"] == [{"is": "turn", "about": "+y", "through_mm": [0.0, 40.0, 0.0]}] and rigid["loads_push_it"]
    assert "free-to-move" in body["reading"]["situations"] and "enough-support" in [s["name"] for s in body["reading"]["skills"]]
    assert "Skin panel" not in answer.text  # the file's name for the part is never said
