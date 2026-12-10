"""A customer's finished model kept on their own shelf (ADR-0214 amendment 1): a model project with a done solve is kept as a design of
its owner's, its id the project's, read as strictly as ours; private to its owner, never shared without a recorded yes, found beside ours,
written again as the model changes and deleted with the project. An unfinished model, or a part our reader does not name, is not kept."""

import copy
import datetime as dt
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from anisotropy_api import design_find, design_library
from anisotropy_api.main import app
from anisotropy_api.records import DesignRow, ProjectRow
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from conftest import TEST_URL, needs_test_database

NOW = dt.datetime(2026, 12, 10, 21, 0, tzinfo=dt.timezone.utc)
PLATE = design_library.design("lightened-plate")
RECIPE = {**copy.deepcopy(PLATE["recipe"]), "sizes": {**PLATE["recipe"]["sizes"], "length_mm": 300}}
PART_MAP = {"schema": "anisotropy.part-map.v1", "kind": {"is": "plate", "because": "one flat wall"},
            "walls": [{"id": "W1", "size_mm": [150, 300], "holes": [{"id": f"H{n}"} for n in range(1, 4)]}]}
SETUP = {"schema": "anisotropy.part-setup.v1", "regions": [], "supports": [{"id": "S1", "on": [{"wall": "W1", "edge": "E4"}], "holds": "clamped"}],
         "loads": []}
SOLVED = {"schema": "anisotropy.model.v1", "part_map": PART_MAP, "setup": SETUP, "sources": {"S1": {"source": "said", "quote": "clamp one end"}},
          "drawn": RECIPE, "solve": {"job": "job-1", "setup": SETUP}}


def test_a_model_not_yet_solved_or_of_a_part_our_reader_does_not_name_is_not_kept():
    pid = uuid.uuid4()
    assert design_library.kept_design(pid, "Web plate", {**SOLVED, "solve": None}) is None
    assert design_library.kept_design(pid, "Web plate", {**SOLVED, "part_map": {**PART_MAP, "kind": {"is": "spaceship"}}}) is None
    assert design_library.kept_design(pid, "Web plate", {**SOLVED, "part_map": {**PART_MAP, "walls": [{"id": "W1"}]}}) is None
    assert design_library.kept_design(pid, "Web plate", None) is None


def test_a_finished_model_is_kept_as_its_owners_design_with_its_recipe_and_where_each_size_came_from():
    pid = uuid.uuid4()
    started = {"id": "lightened-plate", "sizes": RECIPE["sizes"]}
    sources = {**SOLVED["sources"], "length_mm": {"source": "said", "quote": "300 mm long"}}
    kept = design_library.kept_design(pid, "  Web plate for the cabin floor ", {**SOLVED, "design": started, "sources": sources})
    assert kept["id"] == str(pid) and kept["source"] == "customer-job" and kept["name"] == "Web plate for the cabin floor"
    assert kept["kind"] == "plate" and kept["called"] == PLATE["called"]
    assert kept["words"].startswith("Web plate for the cabin floor: your plate") and "lightened flat plate" in kept["words"]
    assert kept["recipe"] == RECIPE and kept["reads_as"] == {"kind": "plate", "walls": [[150.0, 300.0]], "holes": 3}
    sizes = {size["name"]: size for size in kept["sizes"]}
    assert sizes["length_mm"] == {"name": "length_mm", "role": "the plate's length, along y", "value": 300, "unit": "mm", "came_from": "said"}
    assert sizes["hole_count"]["came_from"] == "agent" and sizes["hole_count"]["value"] == 3  # the model does not say: never claimed as said
    assert kept["model"] == {"setup": SETUP, "sources": sources, "solved_by": "job-1", "started_from": "lightened-plate"}
    assert kept["step"] is None and "part_map" not in kept["model"]


def test_a_part_read_from_a_file_or_drawn_from_a_description_we_cannot_hold_is_kept_by_its_reading_alone():
    pid = uuid.uuid4()
    from_file = design_library.kept_design(pid, "", {**SOLVED, "drawn": None, "file": {"name": "web.step", "bytes": 10, "sha256": "0" * 64}})
    assert from_file["name"] == "Your plate" and from_file["called"] == [] and from_file["sizes"] == [] and from_file["recipe"] is None
    assert from_file["step"] == f"models/{pid}/part.step" and from_file["model"]["started_from"] is None
    unused = {**RECIPE, "sizes": {**RECIPE["sizes"], "spare_mm": 5}}  # a size the moves never use: not a recipe this library holds
    kept = design_library.kept_design(pid, "Web plate", {**SOLVED, "drawn": unused})
    assert kept["recipe"] is None and kept["sizes"] == [] and kept["reads_as"]["holes"] == 3
    unknown_design = design_library.kept_design(pid, "Web plate", {**SOLVED, "design": {"id": "not-ours", "sizes": {}}})
    assert unknown_design["called"] == [] and {s["came_from"] for s in unknown_design["sizes"]} == {"agent"}
    assert unknown_design["sizes"][0]["role"] == "length"


@pytest.fixture
def recording(empty_runs, monkeypatch):
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE designs CASCADE"))
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        yield client, empty_runs


def put(client, pid, model, name="Web plate"):
    return client.put(f"/v1/projects/{pid}", json={"kind": "model", "name": name, "content": {"model": model}})


@needs_test_database
def test_saving_a_finished_model_keeps_it_on_its_owners_shelf_alone_and_deleting_the_project_deletes_it(recording, tmp_path, monkeypatch):
    client, engine = recording
    from anisotropy_api.storage import FolderStore
    monkeypatch.setattr(app.state.uploads, "store", FolderStore(tmp_path / "kept"))
    pid = uuid.uuid4()
    assert put(client, pid, {**SOLVED, "solve": None}).status_code == 201
    assert client.get(f"/v1/designs/{pid}").status_code == 404  # not finished: nothing kept

    assert put(client, pid, SOLVED).status_code == 200
    mine = client.get(f"/v1/designs/{pid}").json()
    assert mine["yours"] is True and mine["source"] == "customer-job" and mine["has_step"] is False and mine["kind"] == "plate"
    assert client.get(f"/v1/designs/{pid}", headers={"X-Anisotropy-Actor": "test"}).status_code == 404
    assert str(pid) not in [d["id"] for d in client.get("/v1/designs", headers={"X-Anisotropy-Actor": "test"}).json()]
    with Session(engine) as session:
        row = session.get(DesignRow, str(pid))
        assert row.project_id == pid and row.actor == "studio" and row.consent_shared is False and row.consent_at is None

    found = design_find.find_designs(part_map=PART_MAP, engine=engine, actor="studio")
    assert [d["design"] for d in found if d["yours"]] == [str(pid)]
    assert all(not d["yours"] for d in design_find.find_designs(part_map=PART_MAP, engine=engine, actor="test"))

    assert put(client, pid, SOLVED, name="Floor web plate").status_code == 200  # written again as the model changes, never a second one
    assert client.get(f"/v1/designs/{pid}").json()["name"] == "Floor web plate"
    assert [d["id"] for d in client.get("/v1/designs").json()].count(str(pid)) == 1

    assert client.delete(f"/v1/projects/{pid}").status_code == 204
    assert client.get(f"/v1/designs/{pid}").status_code == 404
    with Session(engine) as session:
        assert session.get(DesignRow, str(pid)) is None


@needs_test_database
def test_a_design_id_held_by_another_owner_is_never_written_over(recording):
    _client, engine = recording
    pid = uuid.uuid4()
    with Session(engine) as session:
        session.add(ProjectRow(id=pid, kind="model", name="theirs", actor="test", user_email=None, content={}, created_at=NOW, updated_at=NOW))
        session.commit()
    assert design_library.keep(engine, project_id=pid, name="theirs", model=SOLVED, actor="test", user_email=None, now=NOW) == str(pid)
    assert design_library.keep(engine, project_id=pid, name="mine", model=SOLVED, actor="studio", user_email=None, now=NOW) is None
    assert design_library.keep(engine, project_id=pid, name="theirs", model=SOLVED, actor="test", user_email="a@example.com", now=NOW) is None
    with Session(engine) as session:
        assert session.get(DesignRow, str(pid)).name == "theirs"
