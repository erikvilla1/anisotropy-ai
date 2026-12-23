"""Conversations through the API (ADR-0234): a talk is kept as the page states it with the joint or the patch it is about, under the
signed-in email behind Cloudflare Access or the actor locally; two conversations keep their own values; another's answers as if it did
not exist; an open page with an older copy is refused instead of writing over a newer one."""

import json
import uuid

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access
from anisotropy_api.main import app
from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import TEST_URL, needs_test_database

SAID = {"id": "e1", "page": "joint", "role": "user", "said": [{"kind": "text", "text": "Make the overlap 40 mm"}]}


def body(overlap: float = 0.04, *, kind: str = "joint", name: str = "Lap", base: int | None = None, writer: str = "page-1", entries=None, **more) -> dict:
    content = {"entries": [SAID] if entries is None else entries}
    if kind in ("joint", "repair"):
        content["values"] = {"overlap": overlap}
    return {"kind": kind, "name": name, "content": content, "base": base, "writer": writer, **more}


def url(cid: str) -> str:
    return f"/v1/conversations/{cid}"


def test_without_run_records_the_conversations_answer_503(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        for refused in (client.put(url(str(uuid.uuid4())), json=body()), client.get("/v1/conversations"), client.get(url(str(uuid.uuid4()))),
                        client.delete(url(str(uuid.uuid4())))):
            assert refused.status_code == 503 and refused.headers["x-anisotropy-records"] == "off"


def test_the_routes_need_the_actor_header():
    client = TestClient(app)  # no lifespan: the actor is checked before anything else
    assert client.get("/v1/conversations").status_code == 422
    assert client.put(url(str(uuid.uuid4())), json=body()).status_code == 422
    assert client.delete(url(str(uuid.uuid4()))).status_code == 422


@pytest.fixture
def recording(empty_runs, monkeypatch):
    """The API with run records on, as the studio."""
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        yield client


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
def test_two_conversations_keep_their_own_values(recording):
    first, second = str(uuid.uuid4()), str(uuid.uuid4())
    made = recording.put(url(first), json=body(0.04, name="Lap, 40 mm"))
    assert made.status_code == 201 and made.json()["revision"] == 1 and "content" not in made.json()
    assert recording.put(url(second), json=body(0.05, name="Lap, 50 mm")).status_code == 201
    assert recording.get(url(first)).json()["content"] == {"entries": [SAID], "values": {"overlap": 0.04}}
    assert recording.get(url(second)).json()["content"]["values"] == {"overlap": 0.05}
    changed = recording.put(url(first), json=body(0.045, name="Lap, 45 mm", base=1))
    assert changed.status_code == 200 and changed.json()["revision"] == 2 and changed.json()["created_at"] == made.json()["created_at"]
    assert recording.get(url(second)).json()["content"]["values"] == {"overlap": 0.05}
    listed = recording.get("/v1/conversations").json()
    assert [(c["id"], c["name"]) for c in listed] == [(first, "Lap, 45 mm"), (second, "Lap, 50 mm")]  # last changed first
    assert all(set(c) == {"id", "kind", "name", "revision", "created_at", "updated_at"} for c in listed)  # the list says nothing of the talk
    patch = str(uuid.uuid4())
    assert recording.put(url(patch), json=body(kind="repair", name="Patch")).status_code == 201
    assert [c["id"] for c in recording.get("/v1/conversations", params={"kind": "repair"}).json()] == [patch]
    assert [c["id"] for c in recording.get("/v1/conversations", params={"limit": 1}).json()] == [patch]
    assert recording.get("/v1/conversations", params={"kind": "bracket"}).status_code == 422
    assert recording.put(url(patch), json=body(kind="joint", base=1)).status_code == 422  # a patch does not become a joint


@needs_test_database
def test_a_conversation_about_no_work_yet_is_kept_with_no_values(recording):
    cid = str(uuid.uuid4())
    chat = {**body(kind="chat", name="What is a mesh study?"), "content": {"entries": [SAID]}}
    assert recording.put(url(cid), json=chat).status_code == 201
    assert recording.get(url(cid)).json()["content"] == {"entries": [SAID]}
    assert [c["id"] for c in recording.get("/v1/conversations", params={"kind": "chat"}).json()] == [cid]
    assert recording.delete(url(cid)).status_code == 204 and recording.get("/v1/conversations").json() == []


@needs_test_database
def test_a_conversation_is_read_back_as_it_was_written(recording):
    """A plan is matched to the joint it left by its text (`KindFlow.left`), so a table's keys keep the page's order."""
    cid = str(uuid.uuid4())
    values = {"title": "Lap", "joint": {"units": "mm-MPa", "steps": [{"length": 40, "a": 1e-7}], "adhesives": [], "applied": {"load": 600.5}}}
    assert recording.put(url(cid), json={**body(), "content": {"entries": [SAID], "values": values}}).status_code == 201
    assert json.dumps(recording.get(url(cid)).json()["content"]["values"]) == json.dumps(values)


@needs_test_database
def test_an_older_copy_never_writes_over_a_newer_one(recording):
    cid = str(uuid.uuid4())
    assert recording.put(url(cid), json=body(0.04, writer="page-1")).status_code == 201
    assert recording.put(url(cid), json=body(0.05, writer="page-2", base=1)).json()["revision"] == 2
    stale = recording.put(url(cid), json=body(0.06, writer="page-1", base=1))
    assert stale.status_code == 409 and "another window" in stale.json()["detail"]
    assert recording.put(url(cid), json=body(0.06, writer="page-3")).status_code == 409  # a page that never read it
    assert recording.get(url(cid)).json()["content"]["values"] == {"overlap": 0.05}
    # the page that saved last may save again without having heard the answer: nobody else has written since
    assert recording.put(url(cid), json=body(0.07, writer="page-2", base=1)).json()["revision"] == 3


@needs_test_database
def test_a_conversation_is_its_owners_alone(behind_access):
    mine = {access.HEADER: token()}
    theirs = {access.HEADER: token(email="someone-else@example.com")}
    cid = str(uuid.uuid4())
    assert behind_access.put(url(cid), json=body(), headers=mine).status_code == 201
    assert behind_access.get("/v1/conversations", headers=theirs).json() == []
    unknown = behind_access.get(url(str(uuid.uuid4())), headers=theirs)
    seen = behind_access.get(url(cid), headers=theirs)
    assert seen.status_code == unknown.status_code == 404 and "No conversation" in seen.json()["detail"]
    assert behind_access.put(url(cid), json=body(0.09, base=1), headers=theirs).status_code == 404
    assert behind_access.delete(url(cid), headers=theirs).status_code == 404
    kept = behind_access.get(url(cid), headers=mine).json()
    assert kept["content"]["values"] == {"overlap": 0.04} and kept["revision"] == 1
    assert kept["writer"] == "page-1" and "user_email" not in kept and "actor" not in kept
    assert behind_access.delete(url(cid), headers=mine).status_code == 204
    assert behind_access.get(url(cid), headers=mine).status_code == 404 and behind_access.get("/v1/conversations", headers=mine).json() == []


@needs_test_database
def test_a_projects_conversation_has_its_id_and_goes_with_it(behind_access):
    mine = {access.HEADER: token()}
    theirs = {access.HEADER: token(email="someone-else@example.com")}
    pid = str(uuid.uuid4())
    model = {"model": {"schema": "anisotropy.model.v1", "part_map": {"walls": []}, "setup": {"supports": []}, "sources": {}, "drawn": None}}
    assert behind_access.put(f"/v1/projects/{pid}", json={"kind": "model", "name": "bracket", "content": model}, headers=mine).status_code == 201
    assert behind_access.put(url(pid), json=body(kind="model"), headers=theirs).status_code == 404  # never on another's project
    assert behind_access.put(url(pid), json=body(kind="model"), headers=mine).status_code == 201
    assert behind_access.delete(f"/v1/projects/{pid}", headers=mine).status_code == 204
    assert behind_access.get(url(pid), headers=mine).status_code == 404


@needs_test_database
@pytest.mark.parametrize("bad, reason", [
    (body(kind="bracket"), "kind"),
    (body(name="x" * 201), "200"),
    (body(writer=""), "writer"),
    (body(base=0), "base"),
    (body(owner="me"), "extra"),
    ({**body(), "content": {"values": {}}}, "`entries`"),
    ({**body(), "content": {"entries": [SAID]}}, "holds its `values`"),
    ({**body(), "content": {"entries": [], "values": {}, "owner": "me"}}, "nothing beside them"),
    (body(entries=[{"id": "e1", "said": "words"}]), "as a list"),
    (body(entries=[{**SAID, "id": f"e{n}"} for n in range(2_001)]), "at most 2000"),
    (body(entries=[{**SAID, "state": "x" * 2_000_000}]), "at most 2000000"),
    ({**body(kind="chat"), "content": {"entries": [SAID], "values": {}}}, "only a conversation about a joint or a patch"),
    ({**body(kind="wing"), "content": {"entries": [], "values": {"chord": 1}}}, "to the project"),
])
def test_a_conversation_outside_the_contract_is_refused(recording, bad, reason):
    refused = recording.put(url(str(uuid.uuid4())), json=bad)
    assert refused.status_code == 422 and reason in str(refused.json()["detail"]).lower()
    assert recording.get("/v1/conversations").json() == []
