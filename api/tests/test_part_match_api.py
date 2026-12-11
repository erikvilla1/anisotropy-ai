"""A read part held against the design library, through the API (ADR-0215): POST /v1/part-matches lists the designs the requester
may see, passes the part's map and their descriptions to `studio_tool.py part-match` in a process of its own, and answers the first
design whose drawing at the fitted sizes is the part, with its named sizes, or `none`. A stand-in plays the tool for the route's own
rules; the tests at the end run the real tool on parts drawn from the library's own designs at other sizes.
fea/tests/test_part_fit.py holds the fit itself."""

import json
import sys

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import design_library
from anisotropy_api.live import LiveSolver
from anisotropy_api.main import PART_DRAWINGS, PART_MATCHES, PART_NOT_DRAWN, SHAPE_BUILDER_ABSENT, app

from test_coupon_step_api import needs_gmsh
from test_part_map_api import real_tool  # noqa: F401  # the real tool behind the route, once a module

STAND_IN = r'''
"""A stand-in for fea/tools/studio_tool.py part-match: the map's own `play` says what it does."""
import argparse, json, pathlib, time

parser = argparse.ArgumentParser()
commands = parser.add_subparsers(dest="command", required=True)
p = commands.add_parser("part-match"); p.add_argument("request"); p.add_argument("--out", required=True); p.add_argument("--limit-s")
args = parser.parse_args()
asked = json.loads(pathlib.Path(args.request).read_text(encoding="utf-8"))
out = pathlib.Path(args.out)
out.mkdir(parents=True)
say = lambda answer: (out / "part-match.json").write_text(json.dumps(answer), encoding="utf-8")
play = asked["part_map"].get("play")
ids = [design["id"] for design in asked["designs"]]
none = {"fits": False, "sizes": None, "measured": [], "kept": [], "changeable": False, "description": None, "why_not": ["no"], "drawn": False}
if play == "SECOND":  # the first fits and is another part, the second is the part
    plate = next(design for design in asked["designs"] if design["id"] == "lightened-plate")
    sizes = {**plate["description"]["sizes"], "length_mm": 400.0}
    say({"state": "matched", "matches": [
        {"id": i, **none, **({"fits": True, "sizes": sizes, "drawn": True} if i == ids[0] else {}),
         **({"fits": True, "sizes": sizes, "measured": ["length_mm"], "kept": ["hole_count"], "changeable": True, "drawn": True,
             "description": {**plate["description"], "sizes": sizes}} if i == "lightened-plate" else {})} for i in ids],
         "seen": ids})
elif play == "NONE":
    say({"state": "matched", "matches": [{"id": i, **none} for i in ids]})
elif play == "REFUSED":
    say({"state": "refused", "problem": "The part map could not be read as one: KeyError"})
elif play == "NOGMSH":
    say({"state": "unavailable", "problem": "Gmsh is not available"})
elif play == "SLEEPS":
    time.sleep(60)
'''

client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing is recorded here


@pytest.fixture
def tool(tmp_path, monkeypatch):
    script = tmp_path / "stand_in.py"
    script.write_text(STAND_IN, encoding="utf-8")
    live = LiveSolver([sys.executable, str(script)], tmp_path / "live", 1, timeout_s=3.0, wait_s=3.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    yield live
    live.close()


def test_the_first_design_whose_drawing_is_the_part_is_answered_with_its_sizes_as_the_part_has_them(tool):
    answer = client.post(PART_MATCHES, json={"part_map": {"play": "SECOND"}})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    # every design of ours is held, whatever moves build it (a design of several walls is fitted by drawing it)
    assert body["state"] == "matched" and body["held"] == len(design_library.ours()) and body["problem"] is None and body["run_id"] is None
    match = body["match"]
    plate = design_library.design("lightened-plate")
    assert (match["design"], match["name"], match["kind"]) == ("lightened-plate", plate["name"], plate["kind"])
    assert [size["name"] for size in match["sizes"]] == [size["name"] for size in plate["sizes"]]  # in the design's own order, with its roles
    by_name = {size["name"]: size for size in match["sizes"]}
    assert by_name["length_mm"] == {"name": "length_mm", "role": plate["sizes"][0]["role"], "value": 400.0, "unit": "mm", "measured": True}
    assert by_name["hole_count"]["measured"] is False and by_name["hole_count"]["unit"] == "count"
    assert match["drawn"]["schema"] == "anisotropy.drawn-part.v2" and match["drawn"]["sizes"]["length_mm"] == 400.0


def test_no_design_that_is_the_part_is_none_and_what_stops_the_tool_is_said(tool):
    none = client.post(PART_MATCHES, json={"part_map": {"play": "NONE"}}).json()
    assert none["state"] == "none" and none["match"] is None and none["held"] >= 2
    refused = client.post(PART_MATCHES, json={"part_map": {"play": "REFUSED"}}).json()
    assert refused["state"] == "refused" and refused["problem"] == "The part map could not be read as one: KeyError."
    slow = client.post(PART_MATCHES, json={"part_map": {"play": "SLEEPS"}}).json()
    assert slow["state"] == "refused" and "took longer than 3 seconds" in slow["problem"]
    absent = client.post(PART_MATCHES, json={"part_map": {"play": "NOGMSH"}})
    assert absent.status_code == 503 and absent.json()["detail"] == SHAPE_BUILDER_ABSENT
    assert client.post(PART_MATCHES, json={}).status_code == 422
    assert client.post(PART_MATCHES, json={"part_map": {}, "designs": []}).status_code == 422  # the designs are the library's, never the request's
    assert client.post(PART_MATCHES, content=b'{"part_map": {"x": NaN}}', headers={"content-type": "application/json"}).status_code == 422


def test_a_tool_that_cannot_run_is_a_503_that_names_no_folder(tmp_path, monkeypatch):
    live = LiveSolver(None, tmp_path / "live", 1, timeout_s=3.0, wait_s=3.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    answer = client.post(PART_MATCHES, json={"part_map": {"play": "NONE"}})
    assert answer.status_code == 503 and answer.json()["detail"] == PART_NOT_DRAWN
    live.close()


@needs_gmsh
@pytest.mark.parametrize("design_id", ["lightened-plate", "flat-wing-rib", "c-channel", "hat-stringer", "tube-spar", "angle-bracket"])
def test_a_library_design_drawn_at_other_sizes_is_matched_by_the_real_tool(real_tool, monkeypatch, design_id):  # noqa: F811
    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    recipe = json.loads(json.dumps(design_library.design(design_id)["recipe"]))
    asked = {name: (value if not name.endswith("_mm") else round(value * 1.2, 3)) for name, value in recipe["sizes"].items()}
    drawn = client.post(PART_DRAWINGS, json={"description": {**recipe, "sizes": asked}}).json()
    assert drawn["state"] == "drawn", drawn
    body = client.post(PART_MATCHES, json={"part_map": drawn["map"]}).json()
    assert body["state"] == "matched" and body["match"]["design"] == design_id, body
    assert {size["name"]: size["value"] for size in body["match"]["sizes"]} == pytest.approx({name: float(value) for name, value in asked.items()}, abs=2e-3)
    # the description answered draws the same part again
    again = client.post(PART_DRAWINGS, json={"description": body["match"]["drawn"]}).json()
    assert again["state"] == "drawn" and again["map"]["walls"][0]["area_mm2"] == pytest.approx(drawn["map"]["walls"][0]["area_mm2"], abs=0.5)
    assert not any((folder / "live").iterdir())


@needs_gmsh
def test_a_part_that_is_no_design_of_the_library_is_none_by_the_real_tool(real_tool, monkeypatch):  # noqa: F811
    live, _ = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    panel = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 120},
             "holes": [{"diameter_mm": 8, "at_mm": [30, 20]}, {"diameter_mm": 12, "at_mm": [90, 150]}, {"diameter_mm": 8, "at_mm": [50, 270]}]}
    drawn = client.post(PART_DRAWINGS, json={"description": panel}).json()
    body = client.post(PART_MATCHES, json={"part_map": drawn["map"]}).json()
    assert body["state"] == "none" and body["match"] is None, body


@needs_gmsh
def test_the_real_tool_draws_a_design_again_at_another_size_and_answers_what_the_stages_drawing_reads(real_tool):  # noqa: F811
    # what `main._resize_a_part` reads of `studio_tool.py part-resize` (ADR-0215): the file, the map, the setup carried and what was not
    live, folder = real_tool
    recipe = design_library.design("flat-wing-rib")["recipe"]
    setup = {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [], "loads": []}
    found = live.resize_part(json.dumps({"description": recipe, "sizes": {"hole_count": 2}, "setup": setup}).encode("utf-8"))
    assert found.state == "drawn", found.head
    head = found.head
    assert isinstance(head["file_base64"], str) and head["description"]["sizes"]["hole_count"] == 2 and head["setup"]["supports"] == [] and head["not_found"] == []
    assert sum(len(wall["holes"]) for wall in head["map"]["walls"]) == 4, "two spar holes and two lightening holes"
    refused = live.resize_part(json.dumps({"description": recipe, "sizes": {"hole_d_mm": 200}, "setup": setup}).encode("utf-8"))
    assert refused.state == "refused" and refused.head["problem"]
    assert not any((folder / "live").iterdir())
