"""Workspace projects through the API (ADR-0062 part 6): a project is kept as the page states it, under the signed-in email behind
Cloudflare Access or the actor locally; it is created or replaced by its id, listed last-changed first, read with its jobs, renamed;
another's project answers as if it did not exist; without run records there is no table and the routes say so."""

import datetime as dt
import uuid

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access
from anisotropy_api.main import app
from anisotropy_api.records import insert_job
from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, token
from conftest import TEST_URL, needs_test_database

COUPON = {"form": {"test": "unnotched tension", "length": "250", "width": "25"}, "plate": {"supports": [], "loads": [], "regions": []}}
WING = {"wing": {"title": "Example straight wing", "units": "SI", "geometry": {"half_span": 2.0, "chord": 0.45}}}  # the page's object, kept as sent
LAMINATE = {"system": "SI", "material": {"library": "im7-8552"}, "layup": None, "thickness": None, "loads": None, "f12_star": "", "strain_limits": False}


def body(kind: str = "fea", name: str = "OHT study", content: dict | None = None, **more) -> dict:
    return {"kind": kind, "name": name, "content": COUPON if content is None else content, **more}


def test_without_run_records_the_projects_answer_503(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        refused = client.put(f"/v1/projects/{uuid.uuid4()}", json=body())
        assert refused.status_code == 503 and "switched off" in refused.json()["detail"]
        assert refused.headers["x-anisotropy-records"] == "off"  # the page tells "no projects kept here" from an outage by it
        assert client.get("/v1/projects").status_code == 503
        assert client.get(f"/v1/projects/{uuid.uuid4()}").status_code == 503


def test_the_routes_need_the_actor_header():
    client = TestClient(app)  # no lifespan: the actor is checked before anything else
    assert client.get("/v1/projects").status_code == 422
    assert client.put(f"/v1/projects/{uuid.uuid4()}", json=body()).status_code == 422


@pytest.fixture
def recording(empty_runs, monkeypatch):
    """The API with run records on, as the studio."""
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        yield client


@needs_test_database
def test_a_project_is_created_replaced_listed_and_renamed(recording):
    pid = str(uuid.uuid4())
    made = recording.put(f"/v1/projects/{pid}", json=body(form_version="0.7", units="mm-MPa"))
    assert made.status_code == 201
    row = made.json()
    assert row["id"] == pid and row["kind"] == "fea" and row["name"] == "OHT study" and row["content"] == COUPON and row["actor"] == "studio"
    assert row["user_email"] is None and row["form_version"] == "0.7" and row["units"] == "mm-MPa" and row["designation"] is None and row["jobs"] == []
    again = recording.put(f"/v1/projects/{pid}", json=body(name="OHT study, wider", content={**COUPON, "form": {**COUPON["form"], "width": "36"}}))
    assert again.status_code == 200 and again.json()["name"] == "OHT study, wider" and again.json()["content"]["form"]["width"] == "36"
    assert again.json()["created_at"] == row["created_at"] and again.json()["updated_at"] >= row["updated_at"]
    assert [p["id"] for p in recording.get("/v1/projects").json()] == [pid]
    assert recording.get("/v1/projects", headers={"X-Anisotropy-Actor": "test"}).json() == []  # locally, by actor
    assert recording.get(f"/v1/projects/{pid}", headers={"X-Anisotropy-Actor": "test"}).status_code == 404
    assert recording.put(f"/v1/projects/{pid}", json=body(name="taken"), headers={"X-Anisotropy-Actor": "test"}).status_code == 404
    renamed = recording.patch(f"/v1/projects/{pid}", json={"name": "Renamed"})
    assert renamed.status_code == 200 and renamed.json()["name"] == "Renamed" and renamed.json()["content"] == again.json()["content"]
    changed_kind = recording.put(f"/v1/projects/{pid}", json=body(kind="laminate", content=LAMINATE))
    assert changed_kind.status_code == 409 and "does not become a laminate one" in changed_kind.json()["detail"]
    lam = str(uuid.uuid4())
    assert recording.put(f"/v1/projects/{lam}", json=body(kind="laminate", name="ABD check", content=LAMINATE)).status_code == 201
    assert [(p["kind"], p["name"]) for p in recording.get("/v1/projects").json()] == [("laminate", "ABD check"), ("fea", "Renamed")]  # last changed first
    assert recording.get(f"/v1/projects/{uuid.uuid4()}").status_code == 404
    assert recording.patch(f"/v1/projects/{uuid.uuid4()}", json={"name": "x"}).status_code == 404
    assert recording.get("/v1/projects", params={"limit": 1}).json()[0]["id"] == lam


@needs_test_database
def test_a_wing_is_a_project_of_its_own_kind(recording):
    """ADR-0122: a wing's description is kept under `wing`, listed with the other kinds, and never becomes another kind."""
    pid = str(uuid.uuid4())
    made = recording.put(f"/v1/projects/{pid}", json=body(kind="wing", name="Example straight wing", content=WING))
    assert made.status_code == 201 and made.json()["kind"] == "wing" and made.json()["content"] == WING and made.json()["form_version"] is None
    assert [(p["kind"], p["name"]) for p in recording.get("/v1/projects").json()] == [("wing", "Example straight wing")]
    refused = recording.put(f"/v1/projects/{pid}", json=body(kind="laminate", content=LAMINATE))
    assert refused.status_code == 409 and "does not become a laminate one" in refused.json()["detail"]


@needs_test_database
@pytest.mark.parametrize("bad, reason", [
    (body(kind="stl"), "kind"),
    ({"kind": "fea", "name": "x", "content": {}}, "empty"),
    ({"kind": "fea", "name": "x", "content": {"big": "x" * 300_000}}, "far below"),
    ({"kind": "fea", "name": "x", "content": COUPON, "owner": "me"}, "extra"),
    ({"kind": "fea", "name": "x" * 201, "content": COUPON}, "200"),
    ({"kind": "wing", "name": "x", "content": {"title": "Example straight wing"}}, "under `wing`"),  # ADR-0122
    ({"kind": "wing", "name": "x", "content": {"wing": "Example straight wing"}}, "under `wing`"),
])
def test_a_project_outside_the_contract_is_refused(recording, bad, reason):
    refused = recording.put(f"/v1/projects/{uuid.uuid4()}", json=bad)
    assert refused.status_code == 422 and reason in str(refused.json()["detail"]).lower()
    assert recording.get("/v1/projects").json() == []


@needs_test_database
def test_a_projects_jobs_are_listed_with_it(recording, migrated_database):
    pid = uuid.uuid4()
    assert recording.put(f"/v1/projects/{pid}", json=body()).status_code == 201
    job_id = uuid.uuid4()
    insert_job(migrated_database, job_id=job_id, actor="studio", user_email=None, inputs={"coupon": "IM7-UNT-L1"}, started_at=dt.datetime.now(dt.timezone.utc),
               process="p", project_id=pid)
    detail = recording.get(f"/v1/projects/{pid}").json()
    assert [job["job_id"] for job in detail["jobs"]] == [str(job_id)] and detail["jobs"][0]["state"] == "running" and detail["jobs"][0]["run_id"] is None
    assert recording.get(f"/v1/coupon-jobs/{job_id}").json()["project_id"] == str(pid)
    assert recording.get("/v1/projects").json()[0]["jobs"] == []  # the list is light; the jobs come with the detail


@pytest.fixture
def behind_access(empty_runs, monkeypatch):
    """The API with run records on and Access on; each request carries its own token."""
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser"}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        yield client


@needs_test_database
def test_behind_access_a_project_belongs_to_the_signed_in_email(behind_access):
    mine = {access.HEADER: token()}
    theirs = {access.HEADER: token(email="someone-else@example.com")}
    pid = str(uuid.uuid4())
    made = behind_access.put(f"/v1/projects/{pid}", json=body(), headers=mine)
    assert made.status_code == 201 and made.json()["user_email"] == EMAIL and made.json()["actor"] == "browser"
    assert [p["id"] for p in behind_access.get("/v1/projects", headers=mine).json()] == [pid]
    assert behind_access.get("/v1/projects", headers=theirs).json() == []
    assert behind_access.get(f"/v1/projects/{pid}", headers=theirs).status_code == 404
    assert behind_access.put(f"/v1/projects/{pid}", json=body(name="taken"), headers=theirs).status_code == 404  # no taking over
    assert behind_access.patch(f"/v1/projects/{pid}", json={"name": "taken"}, headers=theirs).status_code == 404
    assert behind_access.get(f"/v1/projects/{pid}", headers=mine).json()["name"] == "OHT study"
    # the same actor with no email, locally, is not the owner either: ownership is the email once there is one
    assert behind_access.get("/v1/projects", headers={access.HEADER: token(email="someone-else@example.com")}).json() == []


# ------------------------------------------------------------------------------------------- a model, kept with its file (ADR-0206 amendment 6)

MODEL = {"model": {"schema": "anisotropy.model.v1", "part_map": {"schema": "anisotropy.part-map.v1", "walls": [{"id": "W1"}]},
                   "setup": {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}], "loads": []},
                   "sources": {"S1": {"source": "said", "quote": "clamp the end at y = 0"}}, "drawn": None}}
STEP = b"ISO-10303-21;\nHEADER;\nENDSEC;\nDATA;\nENDSEC;\nEND-ISO-10303-21;\n"


@pytest.fixture
def kept_files(recording, tmp_path, monkeypatch):
    """The store a model's file is kept in, as a folder of this test's own."""
    from anisotropy_api.storage import FolderStore
    store = FolderStore(tmp_path / "kept")
    monkeypatch.setattr(app.state.uploads, "store", store)
    return store


@needs_test_database
def test_a_model_is_a_project_of_its_own_kind_and_its_file_receipt_is_the_servers(recording, kept_files):
    import base64
    import hashlib
    pid = str(uuid.uuid4())
    forged = {"model": {**MODEL["model"], "file": {"name": "x.step", "bytes": 1, "sha256": "0" * 64}}}
    made = recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content=forged))
    assert made.status_code == 201 and made.json()["kind"] == "model"
    assert made.json()["content"] == {"model": {**MODEL["model"], "file": None}}  # a receipt the page sent is not taken
    assert recording.get(f"/v1/projects/{pid}/part-file").status_code == 404

    kept = recording.put(f"/v1/projects/{pid}/part-file", json={"file_base64": base64.b64encode(STEP).decode(), "name": "bracket.step"})
    receipt = {"name": "bracket.step", "bytes": len(STEP), "sha256": hashlib.sha256(STEP).hexdigest()}
    assert kept.status_code == 200 and kept.json()["content"]["model"]["file"] == receipt
    assert kept_files.keys("models/") == [f"models/{pid}/part.step"]
    back = recording.get(f"/v1/projects/{pid}/part-file")
    assert back.status_code == 200 and base64.b64decode(back.json()["file_base64"]) == STEP and back.json()["name"] == "bracket.step"

    # the page saves the model again as plans are approved: the receipt stays
    later = {"model": {**MODEL["model"], "sources": {}}}
    saved = recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content=later))
    assert saved.status_code == 200 and saved.json()["content"]["model"]["file"] == receipt and saved.json()["content"]["model"]["sources"] == {}
    # its last done solve is kept by its job and the setup it was solved on; anything else under `solve` is refused
    solved = {"model": {**MODEL["model"], "solve": {"job": str(uuid.uuid4()), "setup": MODEL["model"]["setup"]}}}
    assert recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content=solved)).json()["content"]["model"]["solve"] == solved["model"]["solve"]
    for bad in ({"job": 3, "setup": {}}, {"job": "x"}, "done"):
        assert recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "solve": bad}})).status_code == 422
    # the damage its part has, with the run that works it (ADR-0237 amendment 2); anything else under `damage` is refused
    asked = {"damage": {"wall": "W1", "at_mm": [1, 2, 0], "diameter_mm": 24, "depth": "through"}, "repaired": True}
    run = {"job": str(uuid.uuid4()), "setup": MODEL["model"]["setup"], "reference": {"value": 1, "unit": "lbf", "per_length": False}}
    for hurt in ({"asked": asked, "inches": True, "run": run}, {"asked": asked, "inches": False, "run": {**run, "reference": None}}, {"asked": asked, "inches": False, "run": None}, None):
        kept = recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "damage": hurt}}))
        assert kept.status_code == 200 and kept.json()["content"]["model"]["damage"] == hurt
    for bad in ({"asked": asked}, {"asked": asked, "inches": "yes", "run": None}, {"asked": asked, "inches": True, "run": {"job": run["job"]}},
                {"asked": asked, "inches": True, "run": {**run, "job": 3}}, {"asked": None, "inches": True, "run": None}, "a hole"):
        assert recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "damage": bad}})).status_code == 422
    # every run that worked it, for the list of changes (ADR-0237 amendment 3): which run and on what, never a load
    listed = {"n": 1, "asked": asked, "inches": True, "sizes": {"width_mm": 100}, "at": "2026-12-27T03:00:00Z", "ask": "work it", **run}
    for runs in ([listed, {**listed, "n": 2, "sizes": None, "at": None, "reference": None}], [], None):
        kept = recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "damage_runs": runs}}))
        assert kept.status_code == 200 and kept.json()["content"]["model"]["damage_runs"] == runs
    for bad in ([{**listed, "n": "1"}], [{**listed, "loads": [1]}], [{k: v for k, v in listed.items() if k != "job"}], [listed] * 21, listed):
        assert recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "damage_runs": bad}})).status_code == 422
    # the library design its part is, by id with its named sizes (ADR-0215); anything else under `design` is refused
    design = {"id": "plate-with-holes", "sizes": {"length_mm": 200, "hole_d_mm": 6.35, "hole_count": 2, "skew_degrees": 0.0}}
    named = recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "design": design}}))
    assert named.status_code == 200 and named.json()["content"]["model"]["design"] == design
    for bad in ({"id": "x"}, {"id": "", "sizes": {}}, {"id": "x", "sizes": {"length": 200}}, {"id": "x", "sizes": {"length_mm": "200"}},
                {"id": "x", "sizes": {"hole_count": True}}, {"id": "x", "sizes": {}, "name": "a plate"}, "plate-with-holes"):
        assert recording.put(f"/v1/projects/{pid}", json=body(kind="model", name="bracket.step", content={"model": {**MODEL["model"], "design": bad}})).status_code == 422
    # the other routes of a project say what a model is not
    assert recording.post(f"/v1/projects/{pid}/setup-changes", json={"changes": [], "base": None}).status_code == 422

    # a file kept that is not the one the model names is not given back
    kept_files.path(f"models/{pid}/part.step").write_bytes(b"another file")
    assert recording.get(f"/v1/projects/{pid}/part-file").status_code == 503

    assert recording.delete(f"/v1/projects/{pid}").status_code == 204
    assert kept_files.keys("models/") == [] and recording.get(f"/v1/projects/{pid}").status_code == 404
    assert recording.get("/v1/projects").json() == []


@needs_test_database
def test_only_a_model_keeps_a_file_or_is_deleted_and_only_by_its_owner(recording, kept_files):
    import base64
    coupon, model = str(uuid.uuid4()), str(uuid.uuid4())
    assert recording.put(f"/v1/projects/{coupon}", json=body()).status_code == 201
    assert recording.put(f"/v1/projects/{model}", json=body(kind="model", content=MODEL)).status_code == 201
    sent = {"file_base64": base64.b64encode(STEP).decode()}
    assert recording.put(f"/v1/projects/{coupon}/part-file", json=sent).status_code == 422
    assert recording.delete(f"/v1/projects/{coupon}").status_code == 422
    assert recording.get(f"/v1/projects/{coupon}").status_code == 200
    stranger = {"X-Anisotropy-Actor": "founder-agent"}
    assert recording.put(f"/v1/projects/{model}/part-file", json=sent, headers=stranger).status_code == 404
    assert recording.get(f"/v1/projects/{model}/part-file", headers=stranger).status_code == 404
    assert recording.delete(f"/v1/projects/{model}", headers=stranger).status_code == 404
    assert recording.put(f"/v1/projects/{model}/part-file", json={"file_base64": "not base64!"}).status_code == 422
    assert recording.get(f"/v1/projects/{model}").status_code == 200
    # the list gives a model without its part's map, which the model read by its id gives whole
    listed = {p["id"]: p for p in recording.get("/v1/projects").json()}
    assert listed[model]["content"]["model"] == {**MODEL["model"], "part_map": None, "file": None}
    assert recording.get(f"/v1/projects/{model}").json()["content"]["model"]["part_map"] == MODEL["model"]["part_map"]


@needs_test_database
@pytest.mark.parametrize("bad, reason", [
    ({"part_map": {}, "setup": {}}, "under `model`"),
    ({"model": {**MODEL["model"], "schema": "anisotropy.model.v0"}}, "schema"),
    ({"model": {**MODEL["model"], "result": {}}}, "not result"),
    ({"model": {**MODEL["model"], "setup": []}}, "each an object"),
    ({"model": {**MODEL["model"], "sources": {"S1": {"source": "guess", "quote": None}}}}, "sources"),
    ({"model": MODEL["model"], "wing": {}}, "nothing beside it"),
])
def test_a_model_outside_its_record_is_refused(recording, bad, reason):
    refused = recording.put(f"/v1/projects/{uuid.uuid4()}", json=body(kind="model", content=bad))
    assert refused.status_code == 422 and reason in str(refused.json()["detail"]).lower()
