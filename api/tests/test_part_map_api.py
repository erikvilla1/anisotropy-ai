"""Any part brought in as a STEP file, read into a part map through the API (ADR-0167): POST /v1/part-maps passes the file to
`studio_tool.py part-map` in a process of its own, exactly as a flat panel is read (ADR-0147), answers the map or what the file holds,
changes nothing and keeps nothing of the file. A stand-in for the tool plays `part-map` in most of these tests, so they need neither the
fea environment nor Gmsh; fea/tests/test_part_map.py reads the shapes themselves. The test at the end runs the real tool behind the route,
where the fea environment holds Gmsh, and is skipped where it does not; CI's fea job runs this file with `ANISOTROPY_TESTS_REQUIRE_GMSH=on`,
where it fails instead of skipping (ADR-0114 amendment 4)."""

import base64
import shutil
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import setup_tools as tools
from anisotropy_api.coupon_jobs import FEA, STUDIO
from anisotropy_api.live import STEP_ENVIRONMENT, STEP_OF_YOURS, STEP_OWN_LIMIT_OVER_S, LiveSolver
from anisotropy_api.main import PART_MAPS, SHAPE_BUILDER_ABSENT, STEP_NOT_READ, app
from anisotropy_api.schemas import STEP_LIMIT_BYTES

from test_coupon_step_api import needs_gmsh

STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py part-map: the file's own text says what it does, and the answer says what the tool was given."""
import argparse, json, os, pathlib, signal, sys, time

parser = argparse.ArgumentParser()
parser.add_argument("--root")
parser.add_argument("--every-test", action="store_true")
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-map"); p.add_argument("file"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
words = pathlib.Path(args.file).read_text(encoding="utf-8").split()
out = pathlib.Path(args.out)
out.mkdir(parents=True)
seen = {"file": pathlib.Path(args.file).name, "folder": str(pathlib.Path(args.file).parent), "limit": args.limit_s,
        "environment": sorted(os.environ)}
say = lambda answer: (out / "part-map.json").write_text(json.dumps(answer), encoding="utf-8")
if words[0] == "MAP":  # MAP walls holes
    walls = [{"id": f"W{n}", "body": "B1", "thickness_mm": 2.0, "holes": [{"id": f"H{k}"} for k in range(int(words[2]) if n == 1 else 0)]}
             for n in range(1, int(words[1]) + 1)]
    drawing = {"walls": [{"id": w["id"], "positions": [0, 0, 0, 1, 0, 0, 0, 1, 0], "triangles": [0, 1, 2]} for w in walls],
               "edges": [{"wall": "W1", "edge": "E1", "points": [0, 0, 0, 1, 0, 0]}], "triangles": len(walls), "size_mm": 5.0, "complete": True}
    say({"state": "read", "map": {"schema": "anisotropy.part-map.v1", "bodies": [{"id": "B1"}], "walls": walls, "file_unit": "inches"},
         "drawing": drawing, "seen": seen})
elif words[0] == "REFUSED":
    say({"state": "refused", "problem": "The file holds no solid, only 3 surfaces. A part is read from its solids: a surface model has no thickness to read"})
elif words[0] == "NOGMSH":
    say({"state": "unavailable", "problem": "Gmsh is not available; from fea/ run `uv sync --extra mesh`"})
elif words[0] == "SLEEPS":
    time.sleep(60)
elif words[0] == "DIES":
    os.kill(os.getpid(), signal.SIGSEGV)
elif words[0] == "STOPS":
    raise OSError(36, "File name too long", str(out / ("A" * 300)))
'''

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing is recorded here


def sent(file: bytes | str) -> dict:
    data = file.encode("utf-8") if isinstance(file, str) else file
    return {"file_base64": base64.b64encode(data).decode("ascii")}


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


def test_a_part_is_answered_with_its_map_and_nothing_of_the_file_is_kept(tool, tmp_path):
    answer = client.post(PART_MAPS, json=sent("MAP 3 2"))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "read" and body["problem"] is None and body["run_id"] is None and body["seconds"] > 0
    assert body["map"]["schema"] == "anisotropy.part-map.v1" and [wall["id"] for wall in body["map"]["walls"]] == ["W1", "W2", "W3"]
    assert body["map"]["file_unit"] == "inches"
    assert nothing_left(tmp_path)


def test_the_drawing_is_answered_beside_the_map_never_in_it_and_the_record_keeps_its_counts_alone(tool, monkeypatch):
    """ADR-0167 amendment 3: the map travels in every setup, plan and solve, so the drawing the page draws the part with is answered
    beside it; the run record keeps how many walls, triangles and edges it has, never a point of the customer's shape."""
    kept = {}

    def recorded(request, actor, problem, *, response=None, error=None, **_):
        kept.update(response=response, error=error)
        return None

    monkeypatch.setattr("anisotropy_api.main._record", recorded)
    body = client.post(PART_MAPS, json=sent("MAP 2 0")).json()
    assert "drawing" not in body["map"]
    assert [wall["id"] for wall in body["drawing"]["walls"]] == ["W1", "W2"]
    assert body["drawing"]["walls"][0] == {"id": "W1", "positions": [0, 0, 0, 1, 0, 0, 0, 1, 0], "triangles": [0, 1, 2]}
    assert body["drawing"]["edges"] == [{"wall": "W1", "edge": "E1", "points": [0, 0, 0, 1, 0, 0]}]
    assert kept["response"]["drawing"] == {"walls": 2, "triangles": 2, "edges": 1, "complete": True}
    assert "positions" not in str(kept["response"]) and "points" not in str(kept["response"])


def test_the_reader_is_given_shape_step_in_a_folder_of_the_apis_and_a_limit_a_little_past_the_apis(tool, tmp_path, monkeypatch):
    answers = []
    read_file = LiveSolver._read_file

    def spy(self, content, beside, arguments, answer_name):
        source, out = tmp_path / "live" / "x" / "shape.step", tmp_path / "live" / "x" / "out"
        answers.append((arguments(source, {}, out), answer_name, beside))
        return read_file(self, content, beside, arguments, answer_name)

    monkeypatch.setattr(LiveSolver, "_read_file", spy)
    assert client.post(PART_MAPS, json=sent("MAP 1 0")).status_code == 200
    ((arguments, answer_name, beside),) = answers
    assert arguments[0] == "part-map" and arguments[1].endswith("shape.step") and answer_name == "part-map.json" and beside == {}
    assert arguments[arguments.index("--limit-s") + 1] == f"{tool.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
    assert "--every-test" not in arguments, "a part map reads no test's rows"
    assert STEP_ENVIRONMENT and "ANTHROPIC_API_KEY" not in STEP_ENVIRONMENT
    assert client.post(PART_MAPS, json={**sent("MAP 1 0"), "name": "../../etc/passwd.step"}).status_code == 422, "a name is no field of the request"


def test_a_refused_file_is_answered_with_what_it_holds(tool, tmp_path):
    body = client.post(PART_MAPS, json=sent("REFUSED")).json()
    assert body["state"] == "refused" and body["map"] is None
    assert body["problem"] == "The file holds no solid, only 3 surfaces. A part is read from its solids: a surface model has no thickness to read."
    assert nothing_left(tmp_path)


def test_no_gmsh_is_a_503_in_the_routes_own_words(tool):
    answer = client.post(PART_MAPS, json=sent("NOGMSH"))
    assert answer.status_code == 503 and answer.json()["detail"] == SHAPE_BUILDER_ABSENT


def test_a_read_that_outlasts_its_time_is_stopped_and_answered_as_a_refusal(tool, tmp_path):
    body = client.post(PART_MAPS, json=sent("SLEEPS")).json()
    assert body["state"] == "refused" and body["problem"].startswith("Reading this file took longer than 5 seconds")
    assert nothing_left(tmp_path)


def test_a_reader_that_dies_or_fails_names_no_folder_of_this_machine(tool, tmp_path):
    body = client.post(PART_MAPS, json=sent("DIES")).json()
    assert body["state"] == "refused" and body["problem"].startswith("This file could not be read: reading it stopped")
    answer = client.post(PART_MAPS, json=sent("STOPS"))
    assert answer.status_code == 503 and answer.json()["detail"] == STEP_NOT_READ and str(tmp_path) not in answer.text


def test_a_file_past_the_size_a_step_file_may_have_is_refused_before_it_is_read(tool):
    answer = client.post(PART_MAPS, json=sent(b"M" * (STEP_LIMIT_BYTES + 1)))
    assert answer.status_code == 413
    assert client.post(PART_MAPS, json={"file_base64": "not base64 at all!"}).status_code == 422


def test_one_file_at_a_time_for_a_signed_in_person(tool, monkeypatch):
    with tool.one_read_of("someone@example.com"):
        monkeypatch.setattr("anisotropy_api.main._email", lambda request: "someone@example.com")
        answer = client.post(PART_MAPS, json=sent("MAP 1 0"))
    assert answer.status_code == 429 and answer.json()["detail"] == STEP_OF_YOURS


# --- the real tool behind the route ---------------------------------------------------------------------------------------------------

ROWS = {"form": {"test": "plate", "units": "mm-MPa", "length": "123.4", "width": "77.7", "hole_diameter": "21.7", "library": "im7-8552",
                 "ply_1": "45", "ply_2": "0", "ply_3": "-45", "ply_4": "90", "symmetric": "yes", "element_size": "5", "date": "2026-12-01"},
        "plate": {"supports": [{"region": "Edge-Left", "dofs": [1, 2, 3, 4, 5, 6]}], "loads": [{"region": "Edge-Right", "kind": "force", "dof": 1, "total": "1000"}],
                  "regions": []}}


@pytest.fixture(scope="module")
def real_tool(tmp_path_factory):
    folder = tmp_path_factory.mktemp("real-tool")
    live = LiveSolver([shutil.which("uv"), "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO), "--root", str(folder / "coupons")],
                      folder / "live", 1, timeout_s=60.0, wait_s=60.0)
    yield live, folder
    live.close()


@needs_gmsh
def test_a_plate_the_product_writes_maps_to_one_flat_wall_of_its_layups_thickness_with_its_hole(real_tool, monkeypatch):
    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    file = client.post("/v1/coupon-jobs/model", params={"program": "step"}, json={"values": tools.plate_values(ROWS)})
    assert file.status_code == 200, file.text
    answer = client.post(PART_MAPS, json=sent(file.content))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "read", body
    (wall,) = body["map"]["walls"]
    assert wall["thickness_mm"] == pytest.approx(1.46304, abs=1e-6) and wall["shape"] == {"is": "flat"}
    assert wall["size_mm"] == pytest.approx([123.4, 77.7], abs=1e-6)
    assert [hole["diameter_mm"] for hole in wall["holes"]] == [pytest.approx(21.7, abs=1e-6)]
    assert body["map"]["file_unit"] == "millimetres"
    (drawn,) = body["drawing"]["walls"]  # the plate drawn beside its map: side A, at the plate's top face (amendment 3)
    assert drawn["id"] == "W1" and drawn["triangles"] and max(drawn["triangles"]) < len(drawn["positions"]) // 3
    assert {round(z, 2) for z in drawn["positions"][2::3]} == {round(wall["centre_mm"][2] + 1.46304 / 2, 2)}
    assert body["drawing"]["complete"] is True and len(body["drawing"]["edges"]) == len(wall["edges"])
    assert not any((Path(folder) / "live").iterdir())
