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
    # the example's film with the shear strain it takes past its yield, under its load, past the elastic limit and past its failure (amendment 21)
    film = {**example, "adhesives": [{**example["adhesives"][0], "plastic_strain": 0.12}]}
    cases += [("example-ductile", film), *((name, {**film, "applied": {**example["applied"], "load": load}}) for name, load in (("example-yields", 700), ("example-past-failure", 5000)))]
    # the example sheared in its plane, alone, with the pull, and with one load held (amendment 22)
    unloaded = {key: value for key, value in example.items() if key != "applied"}
    unloaded["adherends"] = {side: {**row, "shear_modulus": {"load_in": 12000, "load_out": 24000}[side]} for side, row in example["adherends"].items()}
    cases += [("example-shear", {**unloaded, "applied": {"shear": 120}}), ("example-both", {**unloaded, "applied": {"load": 250, "shear": 120}, "stations": {"at": [{"step": 2, "fraction": 0.5}]}}),
              ("example-held", {**unloaded, "adherends": {side: {**row, "modulus": {"load_in": 90000, "load_out": 45000}[side]} for side, row in unloaded["adherends"].items()}, "applied": {"load": 250}, "held": [{"load_share": 0.25}, {"load_share": 0.85}]})]
    # and with its laminates' transverse shear moduli, over a range of bondline thicknesses, and that range alone (amendment 23)
    thick = {side: {**row, "transverse_shear_modulus": {"load_in": 4000, "load_out": 3500}[side]} for side, row in example["adherends"].items()}
    cases += [("example-transverse", {**example, "adherends": thick, "bondline": {"from": 0.05, "to": 1}}), ("example-bondlines", {**example, "bondline": {"from": 0.05, "to": 1}})]
    # and with laminates that differ, cooled from its cure: under its load, with none and a plastic strain, and past the film's limit (amendment 24)
    laid = {**{key: value for key, value in example.items() if key != "applied"}, "adherends": {side: {**row, "modulus": {"load_in": 90000, "load_out": 45000}[side],
            "thermal_expansion": {"load_in": 2e-6, "load_out": 9e-6}[side]} for side, row in example["adherends"].items()}}
    cases += [("example-cooled", {**laid, "applied": {"load": 250}, "temperature": {"cure": 120, "service": -20}}),
              ("example-cooled-alone", {**laid, "adhesives": [{**example["adhesives"][0], "plastic_strain": 0.12}], "temperature": {"cure": 120, "service": -20}}),
              ("example-cooled-past", {**laid, "applied": {"load": 250}, "temperature": {"change": -600}})]
    # and a double lap stated whole, with a longer overlap, and a double strap joint in two steps (amendment 34)
    double = {"units": "mm-MPa", "middle": "load_in", "adherends": {"load_in": {"name": "inner plate", "modulus": 70000}, "load_out": {"name": "outer plates", "modulus": 70000}},
              "steps": [{"length": 40, "load_in_thickness": 6, "load_out_thickness": 3}], "adhesives": [{"shear_modulus": 800, "thickness": 0.2, "shear_strength": 35}], "applied": {"load": 600}}
    cases += [("double-lap", double), ("double-lap-longer", {**double, "steps": [{**double["steps"][0], "length": 50}]}),
              ("double-strap", {**double, "middle": "load_out", "steps": [{"length": 15, "load_in_thickness": 3, "load_out_thickness": 4}, {"length": 15, "load_in_thickness": 1.5, "load_out_thickness": 8}]})]
    for name, joint in cases:
        stored = json.loads((root / "tests" / "fixtures" / "joint" / f"{name}.json").read_text(encoding="utf-8"))
        body = client.post(ENDPOINT, json={"joint": joint}).json()
        assert stored["joint"] == body["joint"] == joint and stored["run_id"] is None
        assert close(stored["report"], body["report"]), f"{name}: run scripts/joint-fixtures.py again"


# ---------------------------------------------------------------- one input compared at several values (ADR-0184 amendment 32)

def test_a_joint_is_compared_at_several_values_as_the_engine_works_each_and_a_wrong_one_is_refused_in_its_words():
    joint = json.loads((Path(__file__).parents[2] / "lib" / "joint-example.json").read_text(encoding="utf-8"))
    ask = {"joint": joint, "path": "steps.2.length", "values": [{"value": 5}, {"value": 0.5, "unit": "in"}]}
    done = client.post("/v1/joints/compare", json=ask)
    assert done.status_code == 200, done.text
    found = done.json()["comparison"]
    assert done.json()["joint"] == joint and [row["value"] for row in found["rows"]] == [5, 8, 12.7]
    for row in found["rows"]:
        alone = {**joint, "steps": [{**one, "length": row["value"]} if k == 1 else one for k, one in enumerate(joint["steps"])]}
        report = client.post(ENDPOINT, json={"joint": alone}).json()["report"]["adhesives"][0]
        assert row["adhesives"][0]["elastic_limit_load"] == pytest.approx(report["elastic_limit_load"], rel=1e-12)
        assert row["adhesives"][0]["peak_shear"] == pytest.approx(abs(report["at_load"]["peak_shear"]["value"]), rel=1e-12)
    for wrong, status, words in ((ask | {"path": "steps.count"}, 422, "not a value of the joint a comparison varies"), (ask | {"path": "steps.9.length"}, 422, "step 9 is not one of them"),
                                 (ask | {"values": [{"value": 1}] * 13}, 422, "at most 12"), (ask | {"joint": {"units": "mm-MPa"}}, 422, "missing")):
        refused = client.post("/v1/joints/compare", json=wrong)
        assert refused.status_code == status and words in json.dumps(refused.json()["detail"]), refused.text


# ---------------------------------------------------------------- the hand-worked answer checked by the solid model (ADR-0231 amendment 3)

CHECK = "/v1/joints/check"
SOLID = {"width": 10, "poisson_load_in": 0.3, "poisson_load_out": 0.3, "poisson_adhesive": 0.35}
FAKE_CHECK = '''import json, pathlib, sys, time
table = json.load(open(sys.argv[1], encoding="utf-8"))
mode = table["adherends"]["load_in"].get("name")
out = pathlib.Path(sys.argv[sys.argv.index("--out") + 1])
said = {name: sys.argv[sys.argv.index(name) + 1] for name in ("--adhesive", "--width", "--poisson-load-in", "--poisson-load-out", "--poisson-adhesive")}
if mode == "refuse":
    print("refused: The model would have 61000 bricks, more than the 40000 it solves")
    sys.exit(2)
if mode == "crash":
    print("ccx at /secret/path ended with status 1", file=sys.stderr)
    sys.exit(3)
if mode == "slow":
    time.sleep(30)
out.mkdir(parents=True, exist_ok=True)
json.dump({"headline": "Under the hand calculation's assumptions the solid agrees with it within 0.1 %.", "adhesive": {"number": int(said["--adhesive"]), "name": None},
           "load": 200.0, "stated": said, "hand_assumptions": {"agrees": True, "largest_shear_difference": 0.001}, "solid": {"settled": False, "meshes": [{"elements": 500}]},
           "beside": {"largest_difference_inside": 0.02}}, open(out / "joint-check.json", "w", encoding="utf-8"))
'''


@pytest.fixture
def fake_check(monkeypatch, tmp_path):
    import sys
    import anisotropy_api.main as main_module
    script = tmp_path / "fake_joint_check.py"
    script.write_text(FAKE_CHECK, encoding="utf-8")
    monkeypatch.setattr(main_module, "joint_check_command", lambda: [sys.executable, str(script)])
    return main_module


def named(mode: str) -> dict:
    table = tomllib.loads(TOML)
    table["adherends"]["load_in"]["name"] = mode
    return table


def test_the_check_comes_back_as_the_tools_report_with_its_headline_apart_and_what_was_stated_passed_on(fake_check):
    answer = client.post(CHECK, json={"joint": tomllib.loads(TOML), **SOLID, "adhesive": 2})
    assert answer.status_code == 200, answer.text
    body = answer.json()
    assert body["headline"].startswith("Under the hand calculation's assumptions") and "headline" not in body["report"]
    assert body["report"]["stated"] == {"--adhesive": "2", "--width": "10.0", "--poisson-load-in": "0.3", "--poisson-load-out": "0.3", "--poisson-adhesive": "0.35"}
    assert client.post(CHECK, json={"toml": TOML, **SOLID}).json()["report"]["adhesive"]["number"] == 1, "the first adhesive unless another is named"


def test_what_a_solid_needs_must_be_stated_and_a_joint_the_engine_refuses_is_refused_before_the_tool(fake_check, monkeypatch):
    for left_out in SOLID:
        assert client.post(CHECK, json={"toml": TOML} | {key: value for key, value in SOLID.items() if key != left_out}).status_code == 422, left_out
    assert client.post(CHECK, json={"toml": TOML, **SOLID, "poisson_adhesive": 0.5}).status_code == 422
    assert client.post(CHECK, json={"toml": TOML, **SOLID, "width": 0}).status_code == 422
    monkeypatch.setattr(fake_check, "joint_check_command", lambda: pytest.fail("a joint that cannot be read is not handed to the tool"))
    table = tomllib.loads(TOML)
    unread = client.post(CHECK, json={"joint": table | {"steps": []}, **SOLID})
    assert unread.status_code == 422 and unread.json()["detail"] == "A joint needs at least one step"
    beyond = client.post(CHECK, json={"joint": table, **SOLID, "adhesive": len(table["adhesives"]) + 1})
    assert beyond.status_code == 422 and "is not one of them" in beyond.json()["detail"]


def test_the_tools_refusal_is_passed_on_a_failure_says_nothing_of_itself_and_a_long_check_is_ended(fake_check, monkeypatch, capsys):
    refused = client.post(CHECK, json={"joint": named("refuse"), **SOLID})
    assert refused.status_code == 422 and refused.json()["detail"] == "The model would have 61000 bricks, more than the 40000 it solves"
    failed = client.post(CHECK, json={"joint": named("crash"), **SOLID})
    assert failed.status_code == 503 and failed.json()["detail"] == fake_check.JOINT_CHECK_NOT_NOW
    assert "ccx at /secret/path ended with status 1" in capsys.readouterr().out, "the cause is in the log"
    monkeypatch.setattr(fake_check, "JOINT_CHECK_TIMEOUT_S", 0.5)
    late = client.post(CHECK, json={"joint": named("slow"), **SOLID})
    assert late.status_code == 504 and late.json()["detail"] == "The joint's check took too long"
    monkeypatch.setattr(fake_check, "joint_check_command", lambda: None)
    assert client.post(CHECK, json={"toml": TOML, **SOLID}).status_code == 503


# ---------------------------------------------------------------- several joints side by side (ADR-0238)

def test_several_joints_are_worked_side_by_side_as_each_is_alone_and_a_wrong_one_is_refused_in_the_engines_words():
    joint = json.loads((Path(__file__).parents[2] / "lib" / "joint-example.json").read_text(encoding="utf-8"))
    thicker = {"path": "adhesives.1.thickness", "value": 0.02, "unit": "in"}
    ask = {"joint": joint, "cases": [{"name": "as it is", "stated": []}, {"stated": [thicker]}], "against": {"path": "steps.2.length", "from": {"value": 4}, "to": {"value": 0.8, "unit": "in"}}}
    done = client.post("/v1/joints/cases", json=ask)
    assert done.status_code == 200, done.text
    found = done.json()["found"]
    assert done.json()["joint"] == joint and [(case["name"], case["refused"]) for case in found["cases"]] == [("as it is", None), (None, None)]
    for case in found["cases"]:
        report = client.post(ENDPOINT, json={"joint": case["joint"]}).json()["report"]["adhesives"][0]
        assert case["adhesives"][0]["elastic_limit_load"] == pytest.approx(report["elastic_limit_load"], rel=1e-12) and case["adhesives"][0]["curve"] == report["at_load"]["curve"]
    assert found["against"]["rows"][0]["value"] == 4 and found["against"]["rows"][-1]["value"] == pytest.approx(20.32)
    for wrong, words in ((ask | {"cases": [{"stated": []}, {"stated": []}]}, "they are one joint"), (ask | {"cases": [{"stated": []}] * 9}, "at most 8"), (ask | {"cases": []}, "at least 1"),
                         (ask | {"joint": {"units": "mm-MPa"}}, "missing"), (ask | {"against": ask["against"] | {"path": "steps.count"}}, "worked over")):
        refused = client.post("/v1/joints/cases", json=wrong)
        assert refused.status_code == 422 and words in json.dumps(refused.json()["detail"]), refused.text
