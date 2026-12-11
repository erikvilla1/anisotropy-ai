"""A part's setup checked against its part map through the API (ADR-0168): POST /v1/part-setups passes the map and the setup to
`studio_tool.py part-setup` in a process of its own, as a part's file is read (ADR-0167), answers the check or why it was refused, changes
nothing and keeps nothing of the request. A stand-in for the tool plays `part-setup` in most of these tests, so they need neither the fea
environment nor Gmsh; fea/tests/test_part_setup.py holds the check itself. The test at the end runs the real tools behind the routes,
where the fea environment holds Gmsh: a plate the product writes is read into a map, given a layup, held and loaded, and checked ready.
It is skipped where Gmsh is not; CI's fea job runs this file with `ANISOTROPY_TESTS_REQUIRE_GMSH=on`, where it fails instead of skipping
(ADR-0114 amendment 4)."""

import base64
import json
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import setup_tools as tools
from anisotropy_api.coupon_jobs import FEA, STUDIO
from anisotropy_api.live import STEP_ENVIRONMENT, STEP_OWN_LIMIT_OVER_S, LiveSolver
from anisotropy_api.main import NO_BOND, PART_JOINTS, PART_MAPS, PART_PLATES, PART_SETUPS, SETUP_BUSY, SETUP_NOT_CHECKED, app
from anisotropy_api.schemas import PART_SETUP_LIMIT_BYTES

from test_coupon_step_api import needs_gmsh
from test_part_map_api import ROWS

STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py part-setup: the setup's schema says what it does, and the answer says what the tool was given."""
import argparse, json, os, pathlib, signal, sys, time

parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-setup"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
request = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
word = request["setup"]["schema"]
out = pathlib.Path(args.out)
out.mkdir(parents=True)
seen = {"file": pathlib.Path(args.request).name, "limit": args.limit_s, "environment": sorted(os.environ), "map": request["part_map"]["schema"]}
say = lambda answer: (out / "part-setup.json").write_text(json.dumps(answer), encoding="utf-8")
check = {"schema": "anisotropy.part-setup-check.v1", "problems": [], "notes": [], "criterion": "max_stress", "criterion_stated": False,
         "regions": [{"id": "R1", "walls": ["W1", "W2"], "thickness_mm": 1.46304}],
         "walls": [{"id": "W1", "region": "R1"}, {"id": "W2", "region": "R1"}], "mass_g": 46.2, "mass_missing": None,
         "seen": seen}  # what the tool was given, passed on inside the check for the tests to read
if word == "READY":
    say({"state": "ready", "check": {**check, "state": "ready"}, "plate": {"is": False, "reasons": ["The part has 2 walls, and a plate is one flat wall"], "left_out": []}})
elif word == "PLATE":
    say({"state": "ready", "check": {**check, "state": "ready"}, "plate": {"is": True, "values": {"test": "plate", "length": 200.0}, "left_out": ["its probes"]}})
elif word == "JOINT":
    lap = {"is": bool(request["setup"].get("supports")), "left_out": ["the adhesive's Poisson's ratio"]}
    lap.update({"values": {"units": "mm-MPa", "steps": [{"length": 30.0}]}} if lap["is"] else {"reasons": ["No support holds W1's far end along the load"]})
    say({"state": "ready", "check": {**check, "state": "ready"}, "plate": {"is": False, "reasons": [], "left_out": []}, "joint": lap})
elif word == "HALF":
    say({"state": "ready", "check": {**check, "state": "ready"}})
elif word == "INCOMPLETE":
    problems = [{"where": "W2", "says": "W2 (Stiffener) is in no region, so it has no layup yet: put it in a region"}]
    say({"state": "incomplete", "check": {**check, "state": "incomplete", "problems": problems, "mass_g": None}})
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


def sent(word: str, part_map: dict = MAP) -> dict:
    return {"part_map": part_map, "setup": {"schema": word}}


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


def test_a_ready_setup_is_answered_with_its_check_and_nothing_of_the_request_is_kept(tool, tmp_path):
    answer = client.post(PART_SETUPS, json=sent("READY"))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "ready" and body["problem"] is None and body["run_id"] is None and body["seconds"] > 0
    assert body["check"]["schema"] == "anisotropy.part-setup-check.v1" and body["check"]["regions"][0]["thickness_mm"] == 1.46304
    assert body["check"]["seen"]["map"] == "anisotropy.part-map.v1"  # the map reached the checker as sent
    assert "plate" not in body  # the check's own answer is what it was: the plate is asked for by its own route
    assert nothing_left(tmp_path)


def test_a_parts_model_is_answered_as_the_plate_it_is_or_with_why_it_is_none(tool, tmp_path):
    """`POST /v1/part-plates` (ADR-0206 amendment 13) asks the same checker and answers the plate beside its check, in one of four
    states; nothing of the request is kept."""
    def asked(word: str) -> dict:
        answer = client.post(PART_PLATES, json=sent(word))
        assert answer.status_code == 200, answer.text
        return {key: value for key, value in answer.json().items() if key not in ("seconds", "run_id")}

    nothing = {"values": None, "reasons": [], "left_out": [], "problem": None, "check": None}
    assert asked("PLATE") == nothing | {"state": "plate", "values": {"test": "plate", "length": 200.0}, "left_out": ["its probes"]}
    assert asked("READY") == nothing | {"state": "no plate", "reasons": ["The part has 2 walls, and a plate is one flat wall"]}
    incomplete = asked("INCOMPLETE")
    assert incomplete["state"] == "incomplete" and incomplete["check"]["problems"][0]["where"] == "W2" and incomplete["values"] is None
    assert asked("REFUSED") == nothing | {"state": "refused", "problem": "The setup's regions are not a list."}
    # a checker that answers a ready setup with no plate beside it (an older tool) is said not to have finished, never read as no plate
    assert asked("HALF") == nothing | {"state": "refused", "problem": "This setup could not be read as a plate: the check stopped before it finished."}
    assert client.post(PART_PLATES, json={"part_map": MAP}).status_code == 422
    assert nothing_left(tmp_path)


def test_an_incomplete_setup_is_answered_with_its_problems(tool, tmp_path):
    body = client.post(PART_SETUPS, json=sent("INCOMPLETE")).json()
    assert body["state"] == "incomplete" and body["check"]["mass_g"] is None
    assert body["check"]["problems"] == [{"where": "W2", "says": "W2 (Stiffener) is in no region, so it has no layup yet: put it in a region"}]
    assert nothing_left(tmp_path)


def test_the_checker_is_given_request_json_in_a_folder_of_the_apis_with_no_keys_and_a_limit_a_little_past_the_apis(tool, tmp_path, monkeypatch):
    answers = []
    read_file = LiveSolver._read_file

    def spy(self, content, beside, arguments, answer_name, source_name="shape.step"):
        source, out = tmp_path / "live" / "x" / source_name, tmp_path / "live" / "x" / "out"
        answers.append((arguments(source, {}, out), answer_name, beside, source_name, content))
        return read_file(self, content, beside, arguments, answer_name, source_name)

    monkeypatch.setattr(LiveSolver, "_read_file", spy)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "a-key-the-checker-must-not-see")
    body = client.post(PART_SETUPS, json=sent("READY")).json()
    ((arguments, answer_name, beside, source_name, content),) = answers
    assert arguments[0] == "part-setup" and arguments[1].endswith("request.json") and answer_name == "part-setup.json" and beside == {}
    assert source_name == "request.json" and json.loads(content) == sent("READY")
    assert arguments[arguments.index("--limit-s") + 1] == f"{tool.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
    assert "--every-test" not in arguments, "a part's setup reads no test's rows"
    assert body["check"]["seen"]["file"] == "request.json"
    assert "ANTHROPIC_API_KEY" not in body["check"]["seen"]["environment"] and "ANTHROPIC_API_KEY" not in STEP_ENVIRONMENT


def test_a_refused_setup_is_answered_with_the_checkers_sentence(tool, tmp_path):
    body = client.post(PART_SETUPS, json=sent("REFUSED")).json()
    assert body["state"] == "refused" and body["check"] is None and body["problem"] == "The setup's regions are not a list."
    assert nothing_left(tmp_path)


def test_a_check_that_outlasts_its_time_is_stopped_and_answered_as_a_refusal(tool, tmp_path):
    body = client.post(PART_SETUPS, json=sent("SLEEPS")).json()
    assert body["state"] == "refused" and body["problem"] == "Checking this setup took longer than 5 seconds, so it was stopped."
    assert nothing_left(tmp_path)


def test_a_checker_that_dies_or_fails_names_no_folder_of_this_machine(tool, tmp_path):
    body = client.post(PART_SETUPS, json=sent("DIES")).json()
    assert body["state"] == "refused" and body["problem"] == "This setup could not be checked: the check stopped before it finished."
    answer = client.post(PART_SETUPS, json=sent("STOPS"))
    assert answer.status_code == 503 and answer.json()["detail"] == SETUP_NOT_CHECKED and str(tmp_path) not in answer.text


def test_a_request_past_its_size_or_not_two_objects_is_refused_before_it_is_checked(tool, tmp_path):
    assert client.post(PART_SETUPS, json=sent("READY", {"schema": "x", "pad": "M" * PART_SETUP_LIMIT_BYTES})).status_code == 413
    assert client.post(PART_SETUPS, json={"part_map": MAP}).status_code == 422
    assert client.post(PART_SETUPS, json={**sent("READY"), "name": "skin"}).status_code == 422, "nothing but the map and the setup"
    assert client.post(PART_SETUPS, json={"part_map": [MAP], "setup": {"schema": "READY"}}).status_code == 422
    answer = client.post(PART_SETUPS, content=b'{"part_map": {"walls": NaN}, "setup": {"schema": "READY"}}',
                         headers={"Content-Type": "application/json"})
    assert answer.status_code == 422, answer.text
    assert nothing_left(tmp_path)


def test_one_check_at_a_time_for_a_signed_in_person(tool, monkeypatch):
    with tool.one_read_of("someone@example.com"):
        monkeypatch.setattr("anisotropy_api.main._email", lambda request: "someone@example.com")
        answer = client.post(PART_SETUPS, json=sent("READY"))
    assert answer.status_code == 429 and answer.json()["detail"] == SETUP_BUSY


# --- the real tools behind the routes ----------------------------------------------------------------------------------------------

def test_a_parts_model_is_answered_as_the_joint_it_is_or_with_why_it_is_none(tool, tmp_path):
    """`POST /v1/part-joints` (ADR-0206 amendment 18) asks the same checker and answers the joint's table beside its check; a setup
    that bonds no walls is told so, and one that bonds walls and comes back with no joint was not read to the end."""
    def asked(word: str, **setup) -> dict:
        answer = client.post(PART_JOINTS, json={"part_map": MAP, "setup": {"schema": word, **setup}})
        assert answer.status_code == 200, answer.text
        return {key: value for key, value in answer.json().items() if key not in ("seconds", "run_id")}

    nothing = {"values": None, "reasons": [], "left_out": [], "problem": None, "check": None}
    bond = [{"id": "J1", "is": "bonded", "walls": ["W1", "W2"]}]
    left = ["the adhesive's Poisson's ratio"]
    assert asked("JOINT", connections=bond, supports=[{"id": "S1"}]) == nothing | {
        "state": "joint", "values": {"units": "mm-MPa", "steps": [{"length": 30.0}]}, "left_out": left}
    assert asked("JOINT", connections=bond) == nothing | {"state": "no joint", "reasons": ["No support holds W1's far end along the load"],
                                                          "left_out": left}
    assert asked("READY") == nothing | {"state": "no joint", "reasons": [NO_BOND]}
    assert asked("HALF", connections=bond) == nothing | {
        "state": "refused", "problem": "This setup could not be read as a joint: the check stopped before it finished."}
    assert asked("INCOMPLETE")["state"] == "incomplete"
    assert asked("REFUSED") == nothing | {"state": "refused", "problem": "The setup's regions are not a list."}
    assert nothing_left(tmp_path)


@pytest.fixture(scope="module")
def real_tool(tmp_path_factory):
    folder = tmp_path_factory.mktemp("real-tool")
    live = LiveSolver([shutil.which("uv"), "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO), "--root", str(folder / "coupons")],
                      folder / "live", 1, timeout_s=60.0, wait_s=60.0)
    yield live, folder
    live.close()


@needs_gmsh
def test_a_plate_the_product_writes_read_into_a_map_and_given_its_own_layup_is_ready(real_tool, monkeypatch):
    """The plate of `ROWS` ([45/0/-45/90]s of IM7/8552, 123.4 x 77.7 mm with a 21.7 mm hole) as the product writes it, read into a
    part map, given that layup from side A, pinned at one short edge and pulled at the other: ready, its layup as thick as the wall is
    drawn, the engine's quasi-isotropic moduli one, and its mass the library's density times its thickness and its area."""
    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    file = client.post("/v1/coupon-jobs/model", params={"program": "step"}, json={"values": tools.plate_values(ROWS)})
    assert file.status_code == 200, file.text
    mapped = client.post(PART_MAPS, json={"file_base64": base64.b64encode(file.content).decode("ascii")}).json()["map"]
    (wall,) = mapped["walls"]
    edges = sorted(wall["edges"], key=lambda edge: edge["centre_mm"][0])  # the plate lies in x and y: its ends are its first and last
    near, far = edges[0], edges[-1]
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "name": "Plate", "walls": [wall["id"]], "zero_degrees": [1, 0, 0],
                          "plies": [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.18288} for a in (45, 0, -45, 90, 90, -45, 0, 45)]}],
             "supports": [{"id": "S1", "on": [{"wall": wall["id"], "edge": near["id"]}], "holds": "pinned"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": wall["id"], "edge": far["id"]}], "force_N": [1000, 0, 0]}],
             "criterion": "tsai-hill"}
    answer = client.post(PART_SETUPS, json={"part_map": mapped, "setup": setup})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "ready", body
    check = body["check"]
    (region,) = check["regions"]
    assert region["thickness_mm"] == pytest.approx(wall["thickness_mm"], abs=1e-6) == pytest.approx(1.46304, abs=1e-6)
    assert region["Ex_MPa"] == pytest.approx(region["Ey_MPa"], rel=1e-9) and check["criterion"] == "tsai_hill"
    assert check["mass_g"] == pytest.approx(1580 * 1.46304e-3 * wall["area_mm2"] * 1e-6 * 1e3, rel=1e-9)
    # and back again (ADR-0206 amendment 13): the model is the plate it was drawn from, its size, hole, edges and load in the plate's
    # own words, the plies' angles counted from the plate's length where the setup counts them from x
    plate = client.post(PART_PLATES, json={"part_map": mapped, "setup": setup}).json()
    assert {key: plate[key] for key in ("state", "left_out", "values")} == {"state": "plate", "left_out": [], "values": {
        "form_version": tools.plate_values(ROWS)["form_version"], "input": "plate", "test": "plate",
        "length": 123.4, "width": 77.7, "hole_diameter": 21.7, "angles": [-45.0, 90.0, 45.0, 0.0], "symmetric": "yes",
        "ply_thickness": 0.18288, "library": "im7-8552", "criteria": "tsai-hill",
        "supports": [{"region": "Edge-Left", "dofs": [1, 2, 3]}], "loads": [{"region": "Edge-Right", "dof": 1, "total": 1000.0}], "regions": []}}
    # and the plate's own door takes those values: the same plate is drawn from them again, the file it was read from
    again = client.post("/v1/coupon-jobs/model", params={"program": "step"}, json={"values": plate["values"]})
    assert again.status_code == 200, again.text
    remapped = client.post(PART_MAPS, json={"file_base64": base64.b64encode(again.content).decode("ascii")}).json()["map"]
    assert remapped["walls"][0]["size_mm"] == wall["size_mm"] and remapped["walls"][0]["holes"][0]["diameter_mm"] == 21.7
    assert not any((Path(folder) / "live").iterdir())
