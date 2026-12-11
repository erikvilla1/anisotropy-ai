"""A read part held against the design library, through the API (ADR-0215): POST /v1/part-matches lists the designs the requester
may see, passes the part's map and their descriptions to `studio_tool.py part-match` in a process of its own, and answers the first
design whose drawing at the fitted sizes is the part, with its named sizes, or `none`. A stand-in plays the tool for the route's own
rules; the tests at the end run the real tool on parts drawn from the library's own designs at other sizes.
fea/tests/test_part_fit.py holds the fit itself."""

import json
import sys

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import design_library, rebuilt_part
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
    say({"state": "matched", "matches": [{"id": i, **none} for i in ids], "rebuilt": {"rebuilt": False, "sizes": [], "description": None,
         "motion": None, "notes": [], "why_not": ["Its outline has curved edges that are no NACA four-digit airfoil (the nearest, NACA 2412, lies 3.1 mm from it), and an outline is rebuilt from straight edges, rounded corners, whole circles and NACA four-digit airfoils today"]}})
elif play in ("REBUILT", "ODD"):  # no design is the part: it is rebuilt from its own file, when the request asks
    names = ["width_mm", "length_mm", "hole_diameter_mm", "hole_y_mm", "hole_count", "hole_pitch_mm"] + (["web_mm"] if play == "ODD" else [])
    values = [80.0, 250.0, 40.0, 55.0, 3, 70.0, 5.0]
    drawn = {"schema": "anisotropy.drawn-part.v2", "sizes": dict(zip(names, values)), "moves": []}
    say({"state": "matched", "matches": [{"id": i, **none} for i in ids], "rebuilt": {"rebuilt": asked.get("rebuild") is True, "description": drawn,
         "sizes": [{"name": n, "value": v, "unit": "count" if n.endswith("_count") else "mm"} for n, v in zip(names, values)],
         "motion": {"rotation": [[1, 0, 0], [0, 1, 0], [0, 0, 1]], "shift_mm": [0, 0, 0]},
         "notes": ["The file's wall is 3 mm thick. The sizes are its mid-surface's: the layup gives the thickness."], "why_not": []}})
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


def test_a_part_no_design_is_is_rebuilt_from_its_own_file_with_every_size_read_off_it_and_said_in_words(tool):
    # ADR-0226: the route always asks for the rebuild; the tool does it only when no design held is the part
    body = client.post(PART_MATCHES, json={"part_map": {"play": "REBUILT", "kind": {"is": "plate"}}}).json()
    assert body["state"] == "matched" and body["why_not"] == [], body
    match = body["match"]
    assert (match["design"], match["name"], match["kind"], match["source"]) == (rebuilt_part.REBUILT_DESIGN, rebuilt_part.NAME, "plate", "file")
    assert match["notes"] == ["The file's wall is 3 mm thick. The sizes are its mid-surface's: the layup gives the thickness."]
    assert match["sizes"][0] == {"name": "width_mm", "role": "the part's width, across it (x)", "value": 80.0, "unit": "mm", "measured": True}
    assert match["sizes"][4] == {"name": "hole_count", "role": "how many holes in a row", "value": 3.0, "unit": "count", "measured": True}
    assert match["drawn"]["sizes"]["hole_pitch_mm"] == 70.0
    # a library design's match says where it came from too
    assert client.post(PART_MATCHES, json={"part_map": {"play": "SECOND"}}).json()["match"]["source"] == "library"
    # a size whose name no rebuilt part has cannot be said in words: no match, and why
    odd = client.post(PART_MATCHES, json={"part_map": {"play": "ODD"}}).json()
    assert odd["state"] == "none" and odd["match"] is None and odd["why_not"] == ["The part's rebuilt sizes could not be read"]


def test_no_design_that_is_the_part_is_none_and_what_stops_the_tool_is_said(tool):
    none = client.post(PART_MATCHES, json={"part_map": {"play": "NONE"}}).json()
    assert none["state"] == "none" and none["match"] is None and none["held"] >= 2
    assert none["why_not"] == ["Its outline has curved edges that are no NACA four-digit airfoil (the nearest, NACA 2412, lies 3.1 mm from it), and an outline is rebuilt from straight edges, rounded corners, whole circles and NACA four-digit airfoils today"]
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
def test_a_part_that_is_no_design_of_the_library_is_rebuilt_from_its_file_by_the_real_tool(real_tool, monkeypatch):  # noqa: F811
    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    panel = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 120},
             "holes": [{"diameter_mm": 8, "at_mm": [30, 20]}, {"diameter_mm": 12, "at_mm": [90, 150]}, {"diameter_mm": 8, "at_mm": [50, 270]}]}
    drawn = client.post(PART_DRAWINGS, json={"description": panel}).json()
    body = client.post(PART_MATCHES, json={"part_map": drawn["map"]}).json()
    assert body["state"] == "matched" and body["match"]["source"] == "file", body
    sizes = {size["name"]: size["value"] for size in body["match"]["sizes"]}
    # the 12 mm hole halfway along (its place along follows the length) and the two 8 mm holes, a slanting row of two (ADR-0226)
    assert sizes == {"width_mm": 120.0, "length_mm": 300.0, "hole_a_diameter_mm": 12.0, "hole_a_x_mm": 90.0, "hole_b_diameter_mm": 8.0,
                     "hole_b_x_mm": 30.0, "hole_b_y_mm": 20.0, "hole_b_count": 2, "hole_b_pitch_x_mm": 20.0, "hole_b_pitch_y_mm": 250.0}
    # the description answered draws the part again
    again = client.post(PART_DRAWINGS, json={"description": body["match"]["drawn"]}).json()
    assert again["state"] == "drawn" and again["map"]["walls"][0]["area_mm2"] == pytest.approx(drawn["map"]["walls"][0]["area_mm2"], abs=0.5)
    # a cambered airfoil sheet is no design of the library: it is rebuilt as its NACA airfoil and chord (ADR-0226 amendment 3), its
    # digits as the three numbers they stand for, in percent of the chord (amendment 14)
    rib = {"schema": "anisotropy.drawn-part.v2", "sizes": {"chord_mm": 300}, "moves": [
        {"id": "web", "move": "sheet", "outline": {"is": "airfoil", "naca": "2412", "chord_mm": {"size": "chord_mm"}}}]}
    cambered = client.post(PART_DRAWINGS, json={"description": rib}).json()
    body = client.post(PART_MATCHES, json={"part_map": cambered["map"]}).json()
    assert body["state"] == "matched" and body["match"]["source"] == "file", body
    assert body["match"]["sizes"][0] == {"name": "chord_mm", "role": "the chord of the part's airfoil outline, from its nose to its trailing edge (x)",
                                         "value": 300.0, "unit": "mm", "measured": True}
    assert [(s["name"], s["value"], s["unit"]) for s in body["match"]["sizes"][1:]] == [
        ("camber_percent", 2.0, "percent"), ("camber_position_percent", 40.0, "percent"), ("thickness_percent", 12.0, "percent")]
    assert rebuilt_part.naca_digits(body["match"]["drawn"]) == "2412"
    # named from the airfoil shelf: the shelf's NACA 2412 says what its digits mean
    assert body["match"]["notes"] == ["Its outline is the NACA 2412 airfoil, 300 mm chord, as the four-digit formula draws it.",
                                      "NACA 2412: the largest camber is 2 % of the chord, at 40 % of the chord from the leading edge, and the "
                                      "largest thickness is 12 % of the chord."]
    # an outline of curves that is no four-digit airfoil is not rebuilt: none, and why
    plank = {"schema": "anisotropy.drawn-part.v2", "sizes": {"chord_mm": 400}, "moves": [{"id": "web", "move": "sheet", "outline": {
        "is": "airfoil", "chord_mm": {"size": "chord_mm"},
        "points": {"upper": [[0, 0], [0.05, 0.05], [0.3, 0.09], [0.7, 0.07], [1, 0.004]],
                   "lower": [[0, 0], [0.05, -0.02], [0.3, -0.02], [0.7, -0.005], [1, -0.004]]}}}]}
    curved = client.post(PART_DRAWINGS, json={"description": plank}).json()
    none = client.post(PART_MATCHES, json={"part_map": curved["map"]}).json()
    assert none["state"] == "none" and none["match"] is None and "no NACA four-digit airfoil" in none["why_not"][0], none
    assert not any((folder / "live").iterdir())


@needs_gmsh
@pytest.mark.parametrize("holes, source", [
    ([{"diameter_mm": 12, "at_mm": [60, 100]}], "library"),  # the library's lightened plate
    ([{"diameter_mm": 8, "at_mm": [30, 20]}, {"diameter_mm": 12, "at_mm": [90, 150]}, {"diameter_mm": 8, "at_mm": [50, 270]}], "file"),  # rebuilt
])
def test_taking_a_matched_parts_sizes_moves_it_onto_its_drawing_with_what_was_set_up_on_its_file(real_tool, monkeypatch, holes, source):  # noqa: F811
    # ADR-0226 amendment 1: the match says how the file lies in the description's axes; a redraw with that motion and no size moves the
    # part onto its own drawing, the setup stated on the file carried by the proof's pairing, and then any size changes with it
    from anisotropy_api.main import PART_REDRAWINGS, PART_SETUPS

    live, folder = real_tool
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    monkeypatch.setattr(app.state, "records", None, raising=False)
    panel = {"schema": "anisotropy.drawn-part.v1", "panel": {"length_mm": 300, "width_mm": 120}, "holes": holes}
    drawn = client.post(PART_DRAWINGS, json={"description": panel}).json()
    match = client.post(PART_MATCHES, json={"part_map": drawn["map"]}).json()["match"]
    assert match["source"] == source and len(match["motion"]["rotation"]) == 3 and len(match["motion"]["shift_mm"]) == 3
    wall = drawn["map"]["walls"][0]
    end = min(wall["edges"], key=lambda e: e["centre_mm"][1])  # the near short edge
    plies = [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.125} for a in (0, 90, 90, 0)]
    setup = {"schema": "anisotropy.part-setup.v1", "regions": [{"id": "R1", "walls": [wall["id"]], "zero_degrees": [0, 1, 0], "plies": plies}],
             "supports": [{"id": "S1", "holds": "clamped", "on": [{"wall": wall["id"], "edge": end["id"]}]}],
             "loads": [{"id": "L1", "is": "pressure", "on": [wall["id"]], "pressure_kPa": 5, "pushes_on": "side_a"}],
             "refine": [{"id": "F1", "size_mm": 1, "wall": wall["id"], "hole": wall["holes"][0]["id"]}]}
    ask = {"description": match["drawn"], "sizes": {}, "design": match["design"], "part_map": drawn["map"], "setup": setup, "motion": match["motion"]}
    onto = client.post(PART_REDRAWINGS, json=ask)
    assert onto.status_code == 200, onto.text
    body = onto.json()
    assert body["state"] == "drawn" and body["not_found"] == [], body.get("problem")
    assert body["design"] == {"id": match["design"], "sizes": match["drawn"]["sizes"]}
    assert client.post(PART_SETUPS, json={"part_map": body["map"], "setup": body["setup"]}).json()["state"] == "ready"
    # on its drawing, a size changes with its setup carried as any drawn part's is
    wider = client.post(PART_REDRAWINGS, json={**ask, "sizes": {"width_mm": 150}, "part_map": body["map"], "setup": body["setup"],
                                               "motion": None}).json()
    assert wider["state"] == "drawn" and wider["not_found"] == [] and wider["description"]["sizes"]["width_mm"] == 150
    # no size and no motion is no redraw at all
    assert client.post(PART_REDRAWINGS, json={**ask, "motion": None}).status_code == 422
    assert not any((folder / "live").iterdir())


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


def test_a_part_rebuilt_from_its_file_is_shown_to_the_planner_of_sizes_by_what_each_size_is():
    # ADR-0226: `change_size` on a rebuilt part: its sizes said from their names, held to the description's own
    from types import SimpleNamespace

    from fastapi import HTTPException

    from anisotropy_api import main
    from anisotropy_api.schemas import PartDesignHeld
    request = SimpleNamespace(app=app, state=SimpleNamespace())
    sizes = {"width_mm": 80.0, "length_mm": 250.0, "hole_diameter_mm": 40.0, "hole_count": 3.0}
    description = {"schema": "anisotropy.drawn-part.v2", "sizes": sizes, "moves": []}
    part, drawn = main._sized_part(request, "studio", PartDesignHeld(id=rebuilt_part.REBUILT_DESIGN, sizes=sizes, description=description))
    assert part == {"design": rebuilt_part.REBUILT_DESIGN, "name": rebuilt_part.NAME, "is": rebuilt_part.WORDS, "sizes": [
        {"name": "width_mm", "is": "the part's width, across it (x)", "value": 80, "unit": "mm"},
        {"name": "length_mm", "is": "the part's length, along it (y)", "value": 250, "unit": "mm"},
        {"name": "hole_diameter_mm", "is": "the diameter of each hole", "value": 40, "unit": "mm"},
        {"name": "hole_count", "is": "how many holes in a row", "value": 3, "unit": "count"}]}
    assert drawn == {**description, "sizes": {"width_mm": 80, "length_mm": 250, "hole_diameter_mm": 40, "hole_count": 3}}
    for held in (PartDesignHeld(id=rebuilt_part.REBUILT_DESIGN, sizes={"width_mm": 80.0}, description=description),  # not the description's
                 PartDesignHeld(id=rebuilt_part.REBUILT_DESIGN, sizes={"web_mm": 5.0}, description={**description, "sizes": {"web_mm": 5}})):
        with pytest.raises(HTTPException) as refused:
            main._sized_part(request, "studio", held)
        assert refused.value.status_code == 422 and refused.value.detail == main.DESIGN_NOT_SENT
