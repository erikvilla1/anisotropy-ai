"""The bonded joint's endpoint (ADR-0184): a joint stated as a JSON object or as its table's text, worked by the engine's hand
calculation on the stepped lap's model (ADR-0130). The engine's own tests check the numbers; these check that the API reads the
table by the engine's rules, passes the answer on unchanged, refuses what the engine refuses in its words, and records the headline
rather than every station."""

import json
from pathlib import Path
import tomllib

import pytest
from fastapi.testclient import TestClient

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_api.main import app
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from conftest import TEST_URL, needs_test_database

ENDPOINT = "/v1/joints/analyze"
client = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing is recorded here

TOML = """units = "mm-MPa"

[adherends.load_in]
name = "glass laminate"
modulus = 24000

[adherends.load_out]
name = "steel strap"
modulus = 200000

[[steps]]
length = 8
load_in_thickness = 2.4
load_out_thickness = 0.4

[[steps]]
length = 12
load_in_thickness = 1.2
load_out_thickness = 0.8

[[adhesives]]
name = "paste"
shear_modulus = 600
thickness = 0.3
shear_strength = 22

[[adhesives]]
name = "film"
shear_modulus = 1100
thickness = 0.12
shear_strength = 40

[applied]
load = 150

[stations]
divisions = 4
"""


def stated(**changed) -> dict:
    """The joint of TOML as a JSON object; a keyword replaces one top-level table, and `None` takes it out."""
    data = tomllib.loads(TOML)
    for key, value in changed.items():
        if value is None:
            data.pop(key)
        else:
            data[key] = value
    return data


def close(a, b, rel=1e-9) -> bool:
    """The same JSON value, numbers within `rel` of each other: a computed float may differ in its last digits from machine to machine."""
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(close(a[k], b[k], rel) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(close(x, y, rel) for x, y in zip(a, b))
    if isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool) and not isinstance(b, bool):
        return a == pytest.approx(b, rel=rel, abs=1e-9)
    return a == b


def test_a_joints_table_is_worked_and_its_answer_is_the_engines():
    answer = client.post(ENDPOINT, json={"toml": TOML})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["joint"] == stated(), "the table as the engine read it, so a page can fill its steps from a file"
    assert close(body["report"], json.loads(json.dumps(joint_report(joint_from_dict(stated())))))
    assert [a["name"] for a in body["report"]["adhesives"]] == ["paste", "film"] and body["engine_version"]
    assert body["report"]["units"] == {"force": "N/mm", "stress": "MPa", "length": "mm", "modulus": "MPa"}
    assert close(client.post(ENDPOINT, json={"joint": stated()}).json()["report"], body["report"]), "the JSON form gives the same answer"


def test_a_joint_with_no_load_is_answered_at_each_adhesives_elastic_limit():
    body = client.post(ENDPOINT, json={"joint": stated(applied=None)}).json()
    for answer in body["report"]["adhesives"]:
        assert answer["at_load"] is None and answer["elastic_limit_load"] > 0
        assert answer["at_limit"]["peak_shear"]["value"] == pytest.approx(22 if answer["name"] == "paste" else 40, rel=1e-9)


@pytest.mark.parametrize(("changed", "words"), [
    ({"units": "furlongs"}, "units must be one of"),
    ({"steps": []}, "A joint needs at least one step"),
    ({"adhesives": [{"shear_modulus": 600, "thickness": 0.3}]}, "State the load, or each adhesive's shear strength"),
    ({"applied": {"load": 0}}, "The load must not be zero"),
    ({"stations": {"divisions": 0}}, "The stations' divisions must be a whole number from 1 to 20"),
    ({"steps": [{"length": 8, "load_in_thickness": 2.4}]}, "Step 1 is missing: load_out_thickness"),
    ({"peel": {"strength": 30}}, "The joint has values this calculation does not read: peel"),
], ids=["units", "no steps", "no load or strength", "zero load", "divisions", "missing thickness", "unknown table"])
def test_what_the_engine_refuses_is_refused_in_its_words(changed, words):
    data = stated(**changed, **({"applied": None} if "adhesives" in changed else {}))
    refused = client.post(ENDPOINT, json={"joint": data})
    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"].startswith(words)


@pytest.mark.parametrize("body", [{}, {"joint": stated(), "toml": TOML}, {"toml": "units = "}],
                         ids=["neither form", "both forms", "unreadable text"])
def test_a_request_that_is_not_one_readable_joint_is_refused(body):
    assert client.post(ENDPOINT, json=body).status_code == 422


def test_a_value_that_must_be_positive_is_refused_in_the_joints_own_words():
    refused = client.post(ENDPOINT, json={"joint": stated(adherends={"load_in": {"modulus": -24000}, "load_out": {"modulus": 200000}})})
    assert refused.status_code == 422
    assert refused.json()["detail"] == "The load-in adherend's modulus must be a positive, finite number, got -24000"
    compressed = client.post(ENDPOINT, json={"joint": stated(applied={"load": -150})})
    assert compressed.status_code == 200, "a load may pull or push: tension is positive"


@pytest.fixture
def recording(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as recorded:
        yield recorded


@needs_test_database
def test_a_joint_is_recorded_by_its_table_and_headline_never_its_stations(recording):
    answer = recording.post(ENDPOINT, json={"joint": stated()})
    run = recording.get(f"/v1/runs/{answer.json()['run_id']}").json()
    assert run["actor"] == "studio" and run["endpoint"] == ENDPOINT and run["status"] == "solved" and run["inputs"]["joint"] == stated()
    response = run["response"]
    assert response["steps"] == 2 and [a["name"] for a in response["adhesives"]] == ["paste", "film"]
    for recorded, given in zip(response["adhesives"], answer.json()["report"]["adhesives"]):
        assert recorded["peak_shear"] == given["at_load"]["peak_shear"]
        assert recorded["elastic_limit_load"] == pytest.approx(given["elastic_limit_load"])
    assert not {"stations", "boundaries", "curve"} & set(json.dumps(response).replace('"', " ").split()), "never every station"
    refused = recording.post(ENDPOINT, json={"joint": stated(applied={"load": 0})})
    run = recording.get(f"/v1/runs/{refused.headers['X-Anisotropy-Run-Id']}").json()
    assert run["status"] == "rejected" and run["error"].startswith("The load must not be zero")


def test_the_pages_fixtures_are_what_the_api_answers_today():
    # tests/fixtures/joint/ is written by scripts/joint-fixtures.py from the page's example (lib/joint-example.json); the page's browser
    # tests draw from it, so it must stay the API's own answer
    root = Path(__file__).resolve().parents[2]
    example = json.loads((root / "lib" / "joint-example.json").read_text(encoding="utf-8"))
    asked = {"example-at": [{"step": 2, "fraction": 0.5}], "example-at-x": [{"x": 0.5, "unit": "in"}]}  # a place the page asks for (amendment 4)
    cases = [("example-answer", example), ("example-limit", {k: v for k, v in example.items() if k != "applied"}),
             *((name, {**example, "stations": {**example.get("stations", {}), "at": at}}) for name, at in asked.items()),
             # a second adhesive, so the page shows every adhesive's forces and steps' loads (amendment 5)
             ("example-two-adhesives", {**example, "adhesives": [*example["adhesives"],
                                                                 {"name": "paste adhesive", "shear_modulus": 1100, "thickness": 0.25, "shear_strength": 30}]})]
    for name, joint in cases:
        stored = json.loads((root / "tests" / "fixtures" / "joint" / f"{name}.json").read_text(encoding="utf-8"))
        body = client.post(ENDPOINT, json={"joint": joint}).json()
        assert stored["joint"] == body["joint"] == joint and stored["run_id"] is None
        assert close(stored["report"], body["report"]), f"{name}: run scripts/joint-fixtures.py again"
