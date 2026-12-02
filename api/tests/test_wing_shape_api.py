"""A wing's shape as CAD reads and changes it (ADR-0150): the routes that read a wing's shape and preview typed changes of it, and how
the engine's reading, the fea package's shape and the hand calculation judge it (`wing_shape_tools`).

Most tests stand a fake in for the live solver, so they run anywhere: what the shape build answers is then given, and the routes are
tried on each answer. The tests marked `needs_gmsh` ask the fea package's own tool (`studio_tool.py`, warm) to build the shape in
Gmsh's OpenCASCADE: CI's fea job runs them, where Gmsh is installed, and a missing Gmsh fails there (ANISOTROPY_TESTS_REQUIRE_GMSH)."""

import json
import math
import shutil
import statistics
import time
import tomllib
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import wing_shape_tools as tools
from anisotropy_engine.wing.shape_changes import wing_digest
from anisotropy_api.coupon_jobs import FEA
from anisotropy_api.live import LiveBusy, LiveRefused, LiveSolver, LiveTimedOut
from anisotropy_api.main import app
from anisotropy_api.settings import RECORDING_VARIABLE

from test_coupon_step_api import gmsh_was_required, needs_gmsh  # noqa: F401  (the fixture a required Gmsh that is missing fails with)

REPO = Path(__file__).resolve().parents[2]
EXAMPLE = (REPO / "engine" / "examples" / "example-wing.toml").read_text(encoding="utf-8")
STUDIO = FEA / "tools" / "studio_tool.py"
HELD = REPO / "mcp-server" / "tests" / "fixtures" / "wing-shape.json"
MAP, CHANGES = "/v1/wings/shape-map", "/v1/wings/shape-changes"
VOLATILE = ("seconds", "timings", "engine_version", "run_id")  # what changes from one answer to the next, or with the engine's release
LONGER = [{"action": "scale", "size": "half_span", "factor": 1.2}]
client = TestClient(app, headers={"X-Anisotropy-Actor": "assistant"})  # no lifespan: nothing is recorded


def built(parts: int = 9, waiting_on: list[str] | None = None) -> dict:
    """An answer of the fea package's shape build, as `LiveSolver.wing_shape` passes it on."""
    return {"state": "built", "wing": "Example straight wing", "units": {"thickness": "mm", "area": "m^2", "mass": "kg", "step": "mm"},
            "parts": [{"name": f"Part {n}", "layup": "skin", "thickness": 1.0, "offset": 0.0, "area": 0.1, "mass": 0.2} for n in range(parts)],
            "mass": 1.8, "waiting_on": waiting_on or [], "seconds": 0.05, "built_in": 0.04, "warm": True}


class FakeLive:
    """Stands in for the live solver: answers each wing with `answer` (or raises it), and keeps the wings it was asked to build."""

    def __init__(self, answer) -> None:
        self.answer = answer
        self.asked: list[dict] = []

    def wing_shape(self, wing: dict) -> dict:
        self.asked.append(wing)
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


@pytest.fixture
def live(monkeypatch):
    """The fake solver on the app, a shape built by default; nothing recorded."""
    fake = FakeLive(built())
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.setattr(app.state, "live", fake, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    return fake


def stripped(answer):
    """An answer without what changes from one answer to the next."""
    if isinstance(answer, dict):
        return {k: stripped(v) for k, v in answer.items() if k not in VOLATILE}
    if isinstance(answer, list):
        return [stripped(v) for v in answer]
    return answer


def same(held, found, where: str = "") -> None:
    """Two answers alike: every text and key the same, every number to nine figures (OpenCASCADE's areas may differ in the last bits
    from one build of it to another)."""
    if isinstance(held, dict):
        assert isinstance(found, dict) and set(held) == set(found), (where, set(held) ^ set(found or {}))
        for key in held:
            same(held[key], found[key], f"{where}.{key}")
    elif isinstance(held, list):
        assert isinstance(found, list) and len(held) == len(found), where
        for n, (a, b) in enumerate(zip(held, found)):
            same(a, b, f"{where}[{n}]")
    elif isinstance(held, float) or isinstance(found, float):
        assert math.isclose(held, found, rel_tol=1e-9, abs_tol=1e-12), (where, held, found)
    else:
        assert held == found, (where, held, found)


# ------------------------------------------------------------------------------------------- judged

def test_a_built_shape_with_every_margin_at_zero_or_more_passes():
    summary, refused = tools.worked(tomllib.loads(EXAMPLE))
    assert refused is None and summary["passes"] and summary["units"] == {"mass": "kg", "deflection": "mm"}
    assert tools.judged(None, built(), summary) == {"state": "pass", "problems": [], "waiting_on": []}


def test_what_the_shape_waits_on_makes_it_incomplete_and_a_margin_below_zero_still_warns():
    summary = {"passes": False, "governing": {"margin_ultimate": -0.1184, "check": "skin plies", "case": 6, "label": "Positive high angle of attack"}}
    waiting = tools.judged(None, built(waiting_on=["The wing has ribs but no rib layup: add a [rib] table with its half_stack"]), summary)
    assert waiting["state"] == "incomplete" and waiting["waiting_on"] == [
        {"item": "The finite element check", "message": "The wing has ribs but no rib layup: add a [rib] table with its half_stack"}]
    assert waiting["problems"] == [{"item": "The hand calculation", "state": "warn", "message":
                                    "The hand calculation finds a margin below zero: −0.118 at ultimate load, skin plies, case 6 (Positive high angle of attack)"}]
    assert tools.judged(None, built(), summary)["state"] == "warn"
    for not_here in (None, {"state": "unavailable", "reason": "Gmsh is not available here"}):
        assert tools.judged(None, not_here, {"passes": True})["waiting_on"] == [{"item": "The shape", "message": tools.NOT_BUILT_HERE}]


def test_a_refusal_fails_by_what_refused_it_and_nothing_changed_is_unchecked():
    by_description = tools.judged(tools.Refusal("Spar positions must satisfy 0 < front < rear < 1", "The wing's description"), None, None)
    assert by_description == {"state": "fail", "waiting_on": [], "problems": [
        {"item": "The wing's description", "state": "fail", "message": "Spar positions must satisfy 0 < front < rear < 1"}]}
    by_shape = tools.judged(None, {"state": "refused", "reason": "The rear spar is aft of where the skins' mid-surfaces meet"}, {"passes": True})
    assert by_shape["state"] == "fail" and by_shape["problems"][0]["item"] == "The shape"
    assert tools.judged(None, None, None, worked_out=False) == {"state": "unchecked", "problems": [], "waiting_on": []}


def test_the_hand_calculation_names_itself_when_it_cannot_work_a_wing_the_description_reads():
    data = tomllib.loads(EXAMPLE)
    data["geometry"]["rear_spar"] = 0.95  # inside the chord, but the skins meet ahead of it: the web has no height
    summary, refused = tools.worked(data)
    assert summary is None and refused.by == "The hand calculation" and "no height" in refused
    data["geometry"]["rear_spar"] = 1.2
    assert tools.worked(data)[1].by == "The wing's description"


# ------------------------------------------------------------------------------------------- the routes, the shape build stood in for

def test_the_shape_is_read_with_its_parts_and_judged(live):
    read = client.post(MAP, json={"toml": EXAMPLE})
    assert read.status_code == 200, read.text
    body = read.json()
    assert body["template"] == "wing" and [s["key"] for s in body["sizes"]][:3] == ["half_span", "span", "chord"]
    assert body["judged"] == {"state": "pass", "problems": [], "waiting_on": []} and len(body["parts"]["parts"]) == 9
    assert body["summary"]["passes"] and set(body["timings"]) == {"hand_calculation", "shape"} and len(live.asked) == 1
    assert live.asked[0]["geometry"]["half_span"] == 2.0  # the wing file as JSON, as the fea package's tool reads it


def test_a_change_is_previewed_on_a_copy_and_judged_after_beside_the_wing_as_it_was(live):
    longer = client.post(CHANGES, json={"toml": EXAMPLE, "changes": LONGER})
    assert longer.status_code == 200, longer.text
    body = longer.json()
    assert body["ok"] and body["done"] == ["Half span (m): 2 → 2.4 (2 × 1.2)"] and body["refused"] == []
    assert body["wing"]["geometry"]["half_span"] == 2.4 and live.asked == [body["wing"]]  # the shape built is the wing after
    assert body["judged"]["state"] == "warn" and "−0.116 at ultimate load" in body["judged"]["problems"][0]["message"]
    assert body["before"]["passes"] and not body["after"]["passes"] and body["after"]["governing"]["margin_ultimate"] < 0
    assert body["shape"]["sizes"][0]["value"] == 2.4 and body["digest"] == wing_digest(tomllib.loads(EXAMPLE))
    assert set(body["timings"]) == {"before", "hand_calculation", "shape"}


def test_a_wing_after_a_preview_is_changed_again_as_json(live):
    first = client.post(CHANGES, json={"toml": EXAMPLE, "changes": LONGER}).json()
    again = client.post(CHANGES, json={"wing": first["wing"], "changes": [{"action": "move_rib", "rib": 3, "at": 40, "unit": "%"}]}).json()
    assert again["ok"] and again["done"] == ["Rib 3 moved from 1 m (41.6666666667 % of the half span) to 0.96 m (40 % of the half span); "
                                             "the ribs every 0.5 m are now listed one by one"]
    assert again["before"] == first["after"] and again["digest"] != first["digest"]


def test_a_refused_change_leaves_the_wing_unchecked_and_asks_for_no_shape(live):
    body = client.post(CHANGES, json={"toml": EXAMPLE, "changes": [{"action": "remove_rib", "rib": 1}]}).json()
    assert not body["ok"] and body["judged"]["state"] == "unchecked" and body["after"] is None and body["parts"] is None
    assert body["wing"] == tomllib.loads(EXAMPLE) and body["refused"][0]["reason"].startswith("rib 1 is the root's")
    assert live.asked == [] and body["before"]["passes"]


def test_a_wing_the_engine_refuses_fails_without_asking_for_its_shape(live):
    crossed = client.post(CHANGES, json={"toml": EXAMPLE, "changes": [{"action": "set", "size": "front_spar", "value": 0.8}]}).json()
    assert crossed["ok"] and crossed["judged"]["state"] == "fail" and crossed["after"] is None and live.asked == []
    assert crossed["judged"]["problems"] == [{"item": "The wing's description", "state": "fail",
                                              "message": "Spar positions must satisfy 0 < front < rear < 1 as fractions of the chord"}]
    aft = client.post(CHANGES, json={"toml": EXAMPLE, "changes": [{"action": "set", "size": "rear_spar", "value": 95, "unit": "%"}]}).json()
    assert aft["judged"]["problems"][0]["item"] == "The hand calculation" and "no height" in aft["judged"]["problems"][0]["message"]


def test_a_shape_the_fea_package_refuses_fails_and_one_it_could_not_build_is_incomplete(live):
    live.answer = {"state": "refused", "reason": "The rear spar is aft of where the skins' mid-surfaces meet (0.948 of the chord)", "seconds": 0.01}
    refused = client.post(MAP, json={"toml": EXAMPLE}).json()
    assert refused["judged"]["state"] == "fail" and refused["judged"]["problems"][0]["item"] == "The shape" and refused["parts"] is None
    live.answer = {"state": "unavailable", "reason": "Gmsh is not available here", "seconds": 0.01}
    assert client.post(MAP, json={"toml": EXAMPLE}).json()["judged"]["waiting_on"] == [{"item": "The shape", "message": tools.NOT_BUILT_HERE}]


def test_without_a_solver_the_wing_is_judged_by_the_engine_alone_and_the_cause_goes_to_the_log(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(app.state, "live", LiveSolver(None, tmp_path / "live", 0), raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    body = client.post(CHANGES, json={"toml": EXAMPLE, "changes": [{"action": "move_rib", "rib": 3, "at": 0.8}]}).json()
    assert body["ok"] and body["judged"] == {"state": "incomplete", "problems": [], "waiting_on": [{"item": "The shape", "message": tools.NOT_BUILT_HERE}]}
    assert "the wing's shape was not built: uv is not on PATH" in capsys.readouterr().out
    assert "uv" not in json.dumps(body["judged"])  # no program or folder is named to the engineer


@pytest.mark.parametrize(("error", "status"), [(LiveBusy("every worker is busy"), 429), (LiveTimedOut("no answer in 30 s"), 504)])
def test_a_busy_or_stalled_solver_answers_as_the_live_solve_does(live, error, status):
    live.answer = error
    assert client.post(MAP, json={"toml": EXAMPLE}).status_code == status


def test_a_refused_build_request_is_judged_as_not_built_here(live):
    live.answer = LiveRefused("the live solver could not build this wing's shape: KeyError 'units'")
    assert client.post(MAP, json={"toml": EXAMPLE}).json()["judged"]["state"] == "incomplete"


def test_the_routes_refuse_a_malformed_request():
    for change in ({"action": "stretch", "size": "chord"}, {"action": "set", "size": "x" * 41}, {"action": "set", "size": "chord", "colour": "red"},
                   {"action": "remove_rib", "rib": 0}, {"action": "feature", "feature": "hole", "on": True}):
        assert client.post(CHANGES, json={"toml": EXAMPLE, "changes": [change]}).status_code == 422, change
    assert client.post(CHANGES, json={"toml": EXAMPLE, "changes": []}).status_code == 422
    assert client.post(CHANGES, json={"toml": EXAMPLE, "changes": LONGER * 25}).status_code == 422
    assert client.post(CHANGES, json={"toml": EXAMPLE, "wing": {}, "changes": LONGER}).status_code == 422  # one form of the wing
    infinite = json.dumps({"toml": EXAMPLE, "changes": [{"action": "set", "size": "chord", "value": float("inf")}]})  # JSON's Infinity
    assert client.post(CHANGES, content=infinite, headers={"Content-Type": "application/json"}).status_code == 422
    assert TestClient(app).post(MAP, json={"toml": EXAMPLE}).status_code == 422  # no actor


def test_a_wing_file_that_does_not_read_is_refused_in_its_own_words(live):
    broken = client.post(MAP, json={"toml": "[geometry\nhalf_span = 2"})
    assert broken.status_code == 422 and "line 1" in broken.json()["detail"].lower()


# ------------------------------------------------------------------------------------------- the routes, with the fea package's own tool

@pytest.fixture(scope="module")
def real_tool(tmp_path_factory):
    """fea/tools/studio_tool.py itself, warm, in the fea environment as it stands."""
    folder = tmp_path_factory.mktemp("wing-shape")
    live = LiveSolver([shutil.which("uv"), "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO), "--root", str(folder / "coupons")],
                      folder / "live", 1, timeout_s=60.0, wait_s=60.0)
    yield live
    live.close()


@pytest.fixture
def real(real_tool, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.setattr(app.state, "live", real_tool, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    return real_tool


@needs_gmsh
def test_the_example_is_built_of_its_skins_spars_and_ribs_and_passes(real):
    body = client.post(MAP, json={"toml": EXAMPLE}).json()
    assert body["judged"] == {"state": "pass", "problems": [], "waiting_on": []}
    assert [p["name"] for p in body["parts"]["parts"]] == ["Upper skin", "Lower skin", "Front spar", "Rear spar"] + [f"Rib {n}" for n in range(1, 6)]
    assert body["parts"]["units"]["mass"] == "kg" and body["parts"]["mass"] > 0


@needs_gmsh
def test_the_real_shape_judges_each_change_as_the_engine_and_the_hand_calculation_do(real):
    for changes, state in ((LONGER, "warn"), ([{"action": "move_rib", "rib": 3, "at": 0.8}], "pass"),
                           ([{"action": "feature", "feature": "ribs", "on": False}], "pass"),
                           ([{"action": "feature", "feature": "ribs", "on": False}, {"action": "feature", "feature": "ribs", "on": True,
                                                                                      "sizes": {"rib_spacing": 0.4}}], "incomplete")):
        body = client.post(CHANGES, json={"toml": EXAMPLE, "changes": changes}).json()
        assert body["ok"] and body["judged"]["state"] == state, (changes, body["judged"])
    assert body["judged"]["waiting_on"] == [{"item": "The finite element check",
                                             "message": "The wing has ribs but no rib layup: add a [rib] table with its half_stack"}]
    assert [p["name"] for p in body["parts"]["parts"]][-1] == "Rib 6"  # every 0.4 m from the root, and at the tip


@needs_gmsh
def test_a_warm_preview_answers_in_under_a_second(real):
    """The CAD page previews a change as the engineer types (ADR-0150): the hand calculation twice and the shape built once."""
    client.post(CHANGES, json={"toml": EXAMPLE, "changes": LONGER})  # the worker's first build warms Gmsh
    seconds = []
    for _ in range(5):
        started = time.perf_counter()
        client.post(CHANGES, json={"toml": EXAMPLE, "changes": [{"action": "move_rib", "rib": 3, "at": 0.8}]})
        seconds.append(time.perf_counter() - started)
    assert statistics.median(seconds) < 1.0, seconds


@needs_gmsh
def test_the_shape_is_built_once_without_warm_workers_and_its_folder_removed(tmp_path, monkeypatch):
    live = LiveSolver([shutil.which("uv"), "run", "--project", str(FEA), "--no-sync", "python", str(STUDIO)], tmp_path / "live", 0,
                      timeout_s=120.0, wait_s=120.0)
    monkeypatch.setattr(app.state, "live", live, raising=False)
    monkeypatch.setattr(app.state, "settings", None, raising=False)
    assert client.post(MAP, json={"toml": EXAMPLE}).json()["judged"]["state"] == "pass"
    assert not any((tmp_path / "live").iterdir()), "each build's folder is removed"


@needs_gmsh
def test_the_mcp_servers_stand_in_holds_the_apis_own_answers(real):
    """`mcp-server/tests/fixtures/wing-shape.json` is what the MCP server's tests and its questions are answered with; it must be what the
    API answers, with the fea package's own shape and the engine's hand calculation."""
    held = json.loads(HELD.read_text(encoding="utf-8"))
    same(held["read"], stripped(client.post(MAP, json={"toml": EXAMPLE}).json()), "read")
    answers = {}
    for n, preview in enumerate(held["previews"]):
        wing = {"toml": EXAMPLE} if preview["wing"] == "example" else {"wing": answers[preview["wing"]]["wing"]}
        found = client.post(CHANGES, json={**wing, "changes": preview["changes"]}).json()
        same(preview["answer"], stripped(found), f"previews[{n}]")
        answers[preview["name"]] = found


def test_the_mcp_servers_stand_in_holds_the_apis_refusals(live):
    """The stand-in's refused previews (the ribs turned on where the wing has them, a spacing written with its unit) are the API's too: a
    refused change builds nothing, so they are held here where Gmsh is missing as well. A client's model that sends one reads the API's
    reason and can send the change again as the API takes it (ADR-0121)."""
    held = json.loads(HELD.read_text(encoding="utf-8"))
    refused = [preview for preview in held["previews"] if preview["wing"] == "example" and not preview["answer"]["ok"]]
    assert {preview["name"] for preview in refused} >= {"ribs-again", "ribs-spacing-in-words"}
    for preview in refused:
        same(preview["answer"], stripped(client.post(CHANGES, json={"toml": EXAMPLE, "changes": preview["changes"]}).json()), preview["name"])
    assert not live.asked, "a refused change builds nothing"


def test_the_wing_request_is_named_in_the_tools_own_serve_docs():
    """The API asks the warm worker for `"wing"`; the tool must say it takes that request (fea/tools/studio_tool.py)."""
    studio = STUDIO.read_text(encoding="utf-8")
    assert '{"wing": <path>, "out": <folder>}' in studio and 'if "wing" in request' in studio
