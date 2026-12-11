"""A part stated in sizes drawn as the file the part flow reads, through the API (ADR-0206): POST /v1/part-drawings passes the
description to `studio_tool.py part-draw` in a process of its own, as a part's setup is checked, and answers the file, its map and its
drawing, or what cannot be drawn; nothing is kept. A stand-in plays the tool in most of these tests; fea/tests/test_drawn_part.py draws
the shapes themselves. The tests at the end run the real tool behind the route, where the fea environment holds Gmsh."""

import base64
import hashlib
import json
import sys

import pytest
from fastapi.testclient import TestClient

from anisotropy_api.live import STEP_OWN_LIMIT_OVER_S, LiveSolver
from anisotropy_api.main import PART_DRAWINGS, PART_MAPS, PART_NOT_DRAWN, PART_SETUPS, SHAPE_BUILDER_ABSENT, app
from anisotropy_api.schemas import DRAWN_PART_LIMIT_BYTES

from test_coupon_step_api import needs_gmsh
from test_part_map_api import real_tool  # noqa: F401  # the real tool behind the route, once a module

STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py part-draw: the description's own `play` says what it does."""
import argparse, base64, json, os, pathlib, signal, time

parser = argparse.ArgumentParser()
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-draw"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
asked = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
out = pathlib.Path(args.out)
out.mkdir(parents=True)
say = lambda answer: (out / "part-drawn.json").write_text(json.dumps(answer), encoding="utf-8")
play = asked.get("play")
if play == "DRAWN":
    say({"state": "drawn", "description": {"schema": "anisotropy.drawn-part.v1", "panel": asked["panel"], "holes": []},
         "file_base64": base64.b64encode(b"ISO-10303-21; the file").decode("ascii"), "bytes": 22, "sha256": "ab" * 32,
         "map": {"schema": "anisotropy.part-map.v1", "bodies": [{"id": "B1"}], "walls": [{"id": "W1", "holes": [{"id": "H1"}]}]},
         "drawing": {"walls": [{"id": "W1", "positions": [0, 0, 0, 1, 0, 0, 0, 1, 0], "triangles": [0, 1, 2]}], "edges": []},
         "seen": {"file": pathlib.Path(args.request).name, "limit": args.limit_s, "environment": sorted(os.environ)}})
elif play == "REFUSED":
    say({"state": "refused", "problem": "The hole, 10 mm across at 3 mm across the width and 150 mm along the length, does not lie inside the panel"})
elif play == "NOGMSH":
    say({"state": "unavailable", "problem": "Gmsh is not available; from fea/ run `uv sync --extra mesh`"})
elif play == "SLEEPS":
    time.sleep(60)
elif play == "DIES":
    os.kill(os.getpid(), signal.SIGSEGV)
elif play == "STOPS":
    raise OSError(36, "File name too long", str(out / ("A" * 300)))
'''

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing is recorded here


def sent(play: str, **more) -> dict:
    return {"description": {"play": play, "panel": {"length_mm": 300, "width_mm": 60}, **more}}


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


def test_a_part_is_answered_with_its_file_its_map_and_its_drawing_and_nothing_is_kept(tool, tmp_path, monkeypatch):
    kept = {}

    def recorded(request, actor, problem, *, response=None, error=None, **_):
        kept.update(inputs=problem.model_dump(), response=response, error=error)
        return None

    monkeypatch.setattr("anisotropy_api.main._record", recorded)
    answer = client.post(PART_DRAWINGS, json=sent("DRAWN"))
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "drawn" and body["problem"] is None and body["run_id"] is None and body["seconds"] > 0
    assert base64.b64decode(body["file_base64"]) == b"ISO-10303-21; the file" and body["bytes"] == 22 and body["sha256"] == "ab" * 32
    assert body["description"]["panel"] == {"length_mm": 300, "width_mm": 60}
    assert body["map"]["walls"][0]["id"] == "W1" and "drawing" not in body["map"] and body["drawing"]["walls"][0]["id"] == "W1"
    data = json.dumps(sent("DRAWN")["description"], separators=(",", ":")).encode("utf-8")
    assert kept["inputs"] == {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}, "the record keeps no size of the part"
    assert kept["response"] == {"state": "drawn", "file_bytes": 22, "file_sha256": "ab" * 32, "walls": 1, "holes": 1, "seconds": body["seconds"]}
    assert "positions" not in str(kept) and "ISO" not in str(kept)
    assert nothing_left(tmp_path)


def test_the_tool_is_given_the_description_in_a_folder_of_the_apis_with_no_key_and_a_limit(tool, tmp_path, monkeypatch):
    answers = []
    read_file = LiveSolver._read_file

    def spy(self, content, beside, arguments, answer_name, source_name="shape.step"):
        source, out = tmp_path / "live" / "x" / source_name, tmp_path / "live" / "x" / "out"
        answers.append((arguments(source, {}, out), answer_name, beside, json.loads(content)))
        return read_file(self, content, beside, arguments, answer_name, source_name)

    monkeypatch.setattr(LiveSolver, "_read_file", spy)
    assert client.post(PART_DRAWINGS, json=sent("DRAWN")).status_code == 200
    ((arguments, answer_name, beside, content),) = answers
    assert arguments[0] == "part-draw" and arguments[1].endswith("request.json") and answer_name == "part-drawn.json" and beside == {}
    assert arguments[arguments.index("--limit-s") + 1] == f"{tool.timeout_s + STEP_OWN_LIMIT_OVER_S:g}"
    assert content == sent("DRAWN")["description"], "the description goes to the fea package as sent: nothing is read or added here"


def test_what_cannot_be_drawn_is_answered_in_the_tools_sentence(tool, tmp_path):
    body = client.post(PART_DRAWINGS, json=sent("REFUSED")).json()
    assert body["state"] == "refused" and body["map"] is None and body["file_base64"] is None
    assert body["problem"] == "The hole, 10 mm across at 3 mm across the width and 150 mm along the length, does not lie inside the panel."
    assert nothing_left(tmp_path)


def test_no_gmsh_is_a_503_in_the_routes_own_words(tool):
    answer = client.post(PART_DRAWINGS, json=sent("NOGMSH"))
    assert answer.status_code == 503 and answer.json()["detail"] == SHAPE_BUILDER_ABSENT


def test_a_drawing_that_outlasts_its_time_or_dies_is_a_refusal_and_a_failure_names_no_folder(tool, tmp_path):
    body = client.post(PART_DRAWINGS, json=sent("SLEEPS")).json()
    assert body["state"] == "refused" and body["problem"].startswith("Drawing this part took longer than 5 seconds")
    body = client.post(PART_DRAWINGS, json=sent("DIES")).json()
    assert body["state"] == "refused" and body["problem"].startswith("This part could not be drawn: drawing it stopped")
    answer = client.post(PART_DRAWINGS, json=sent("STOPS"))
    assert answer.status_code == 503 and answer.json()["detail"] == PART_NOT_DRAWN and str(tmp_path) not in answer.text
    assert nothing_left(tmp_path)


def test_a_request_past_its_size_or_of_another_shape_is_refused_before_anything_runs(tool, tmp_path):
    assert client.post(PART_DRAWINGS, json=sent("DRAWN", pad="x" * DRAWN_PART_LIMIT_BYTES)).status_code == 413
    assert client.post(PART_DRAWINGS, json={}).status_code == 422
    assert client.post(PART_DRAWINGS, json={"description": "a panel 300 by 60"}).status_code == 422
    assert client.post(PART_DRAWINGS, json={**sent("DRAWN"), "name": "../x.step"}).status_code == 422, "a name is no field of the request"
    assert client.post(PART_DRAWINGS, content=b'{"description": {"panel": {"length_mm": NaN}}}',
                       headers={"content-type": "application/json"}).status_code == 422
    assert nothing_left(tmp_path)


DESCRIPTION = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 60},
               "holes": [{"diameter_mm": 10, "at_mm": [30, 150]}]}


@needs_gmsh
def test_a_drawn_part_is_the_part_its_own_file_maps_to_and_takes_a_setup(real_tool, monkeypatch):  # noqa: F811
    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    answer = client.post(PART_DRAWINGS, json={"description": DESCRIPTION})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "drawn", body
    (wall,) = body["map"]["walls"]
    assert wall["thickness_mm"] is None and wall["size_mm"] == pytest.approx([300.0, 60.0], abs=1e-6)
    (hole,) = wall["holes"]
    assert hole["diameter_mm"] == pytest.approx(10.0, abs=1e-6) and hole["centre_mm"] == pytest.approx([30.0, 150.0, 0.0], abs=1e-6)
    brought_in = client.post(PART_MAPS, json={"file_base64": body["file_base64"]}).json()
    assert brought_in["state"] == "read" and brought_in["map"] == body["map"] and brought_in["drawing"] == body["drawing"]
    ends = [edge["id"] for edge in wall["edges"] if edge["length_mm"] == pytest.approx(60.0)]
    ply = {"material": "im7-8552", "thickness_mm": 0.125}
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "walls": ["W1"], "zero_degrees": [0, 1, 0],
                          "plies": [{**ply, "angle_degrees": angle} for angle in (0, 45, -45, 90, 90, -45, 45, 0)]}],
             "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": ends[0]}], "holds": "clamped"}],
             "loads": [{"id": "L1", "is": "edge force", "on": [{"wall": "W1", "edge": ends[1]}], "force_N": [0, 1000, 0]}]}
    checked = client.post(PART_SETUPS, json={"part_map": body["map"], "setup": setup})
    assert checked.status_code == 200, checked.text
    assert checked.json()["state"] == "ready", checked.json()
    assert not any((folder / "live").iterdir())


@needs_gmsh
def test_the_real_tool_refuses_a_hole_that_leaves_the_panel_and_a_description_of_another_kind(real_tool, monkeypatch):  # noqa: F811
    live, _ = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    outside = {**DESCRIPTION, "holes": [{"diameter_mm": 10, "at_mm": [3, 150]}]}
    body = client.post(PART_DRAWINGS, json={"description": outside}).json()
    assert body["state"] == "refused" and "does not lie inside the panel" in body["problem"] and body["file_base64"] is None
    body = client.post(PART_DRAWINGS, json={"description": {**DESCRIPTION, "layup": "[0/90]s"}}).json()
    assert body["state"] == "refused" and "states layup, which a drawn part does not have" in body["problem"]


@needs_gmsh
def test_a_part_of_building_moves_is_drawn_with_its_features_and_judged_by_its_map(real_tool, monkeypatch):  # noqa: F811
    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    described = {"schema": "anisotropy.drawn-part.v2", "sizes": {"slot_mm": 40},
                 "moves": [{"id": "plate", "move": "sheet", "outline": {"is": "rectangle", "length_mm": 200, "width_mm": 120}},
                           {"id": "slot", "move": "cutout", "in": "plate", "at_mm": [60, 100],
                            "shape": {"is": "slot", "length_mm": {"size": "slot_mm"}, "width_mm": 10, "angle_degrees": 90}},
                           {"id": "notch", "move": "cutout", "in": "plate", "at_mm": [120, 100],
                            "shape": {"is": "rectangle", "width_mm": 30, "height_mm": 20}}]}
    answer = client.post(PART_DRAWINGS, json={"description": described})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["state"] == "drawn" and body["description"] == described
    assert body["features"]["slot"]["is"] == "hole" and body["features"]["notch"]["is"] == "notch"
    assert body["shape"] is not None and "situations" in body["shape"]
    brought_in = client.post(PART_MAPS, json={"file_base64": body["file_base64"]}).json()
    assert brought_in["map"] == body["map"]
    refused = client.post(PART_DRAWINGS, json={"description": {**described, "sizes": {"slot_mm": 400}}}).json()
    assert refused["state"] == "refused" and "slot" in refused["problem"] and refused["features"] is None
    assert not any((folder / "live").iterdir())


@needs_gmsh
def test_a_lap_joint_is_drawn_again_at_the_gap_its_bond_asks_for_with_its_setup_carried(real_tool, monkeypatch):  # noqa: F811
    """The page's own redraw (ADR-0206 amendment 26): the library's single lap joint drawn at its own gap, set up with layups and a
    bond, then drawn again at the gap the setup's check asks for: the setup is carried, the design answers every size as drawn, and
    the setup is ready on the new part."""
    from pathlib import Path

    from anisotropy_api.main import PART_REDRAWINGS

    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    recipe = json.loads((Path(__file__).parents[2] / "library" / "designs" / "single-lap-joint.json").read_text(encoding="utf-8"))["recipe"]
    drawn = client.post(PART_DRAWINGS, json={"description": recipe}).json()
    assert drawn["state"] == "drawn", drawn
    lower, upper = sorted(drawn["map"]["walls"], key=lambda wall: wall["centre_mm"][2])
    ply = {"material": "im7-8552", "thickness_mm": 0.125}
    plies = [{**ply, "angle_degrees": angle} for angle in (0, 90, 90, 0)]
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "walls": [lower["id"]], "zero_degrees": [0, 1, 0], "plies": plies},
                         {"id": "R2", "walls": [upper["id"]], "zero_degrees": [0, 1, 0], "plies": plies}],
             "supports": [{"id": "S1", "holds": "clamped", "on": [{"wall": lower["id"], "edge": min(lower["edges"], key=lambda e: e["centre_mm"][1])["id"]}]}],
             "loads": [{"id": "L1", "is": "edge force", "force_N": [0, 500, 0],
                        "on": [{"wall": upper["id"], "edge": max(upper["edges"], key=lambda e: e["centre_mm"][1])["id"]}]}],
             "connections": [{"id": "J1", "is": "bonded", "walls": [lower["id"], upper["id"]],
                              "adhesive": {"thickness_mm": 0.2, "shear_modulus_mpa": 800.0, "poisson_ratio": 0.35}}]}
    first = client.post(PART_SETUPS, json={"part_map": drawn["map"], "setup": setup}).json()
    (bond,) = first["check"]["connections"]
    assert first["state"] != "ready" and bond["gap_mm"] == pytest.approx(2.2) and bond["bonded_gap_mm"] == pytest.approx(0.7)
    ask = {"description": recipe, "sizes": {"bond_gap_mm": 0.7}, "design": "single-lap-joint", "part_map": drawn["map"], "setup": setup}
    again = client.post(PART_REDRAWINGS, json=ask)
    assert again.status_code == 200, again.text
    body = again.json()
    assert body["state"] == "drawn" and body["not_found"] == [], body.get("problem")
    assert body["design"] == {"id": "single-lap-joint", "sizes": {**recipe["sizes"], "bond_gap_mm": 0.7}}
    assert body["description"]["sizes"]["bond_gap_mm"] == 0.7
    ready = client.post(PART_SETUPS, json={"part_map": body["map"], "setup": body["setup"]}).json()
    assert ready["state"] == "ready", ready
    # a size the description does not hold, and a size that draws no part
    assert client.post(PART_REDRAWINGS, json={**ask, "sizes": {"gap_mm": 1.0}}).status_code == 422
    assert client.post(PART_REDRAWINGS, json={**ask, "sizes": {}}).status_code == 422
    none = client.post(PART_REDRAWINGS, json={**ask, "sizes": {"bond_gap_mm": 0.0}}).json()
    assert none["state"] == "refused" and "gap" in none["problem"]
    assert not any((folder / "live").iterdir())
