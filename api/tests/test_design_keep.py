"""A customer's closed job kept on their own shelf (ADR-0214 amendments 1 and 2): a model project with a done solve is read as a design
of its owner's, its id the project's, as strictly as ours; an unfinished model, or a part our reader does not name, gives none. It is
written onto the shelf only when an engineer closes the model's job as verified, never when the model is saved, and is private to its
owner, never shared without a recorded yes, found beside ours, written again at each closing and deleted with the project: those are
tested where the job is closed (`test_case_records.py`). Here: what is read of a model, and that a closing never writes over a design
that is not its project's."""

import copy
import datetime as dt
import uuid

import pytest
from sqlalchemy import text
from sqlalchemy.orm import Session

from anisotropy_api import design_library
from anisotropy_api.records import CaseRow, DesignRow, DesignTaken, ProjectRow, close_case

from conftest import needs_test_database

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
    assert kept["recipe"] == RECIPE and kept["reads_as"] == {"kind": "plate", "walls": [[150.0, 300.0]], "holes": 3, "fills": [None]}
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


@needs_test_database
def test_a_closing_never_writes_over_a_design_that_is_not_its_projects_and_then_closes_nothing(empty_runs):
    engine = empty_runs
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE designs CASCADE"))
    theirs, mine = uuid.uuid4(), uuid.uuid4()
    with Session(engine) as session:
        session.add(ProjectRow(id=theirs, kind="model", name="theirs", actor="test", user_email=None, content={}, created_at=NOW, updated_at=NOW))
        session.add(ProjectRow(id=mine, kind="model", name="mine", actor="studio", user_email=None, content={}, created_at=NOW, updated_at=NOW))
        session.commit()

    def close(project, design):
        return close_case(engine, project_id=project, closed_by="founder@example.com", job_id="job-1", model_sha256="0" * 64, solver={}, agents={},
                          design=design, now=NOW)

    kept = design_library.kept_design(theirs, "theirs", SOLVED)
    assert close(theirs, kept).status == "closed"
    for taken in ({**kept, "name": "mine"}, {**design_library.kept_design(mine, "mine", SOLVED), "id": "lightened-plate"}):
        with pytest.raises(DesignTaken):  # another project's design, and one of ours: the id is not this project's to write
            close(mine, taken)
    with Session(engine) as session:
        assert session.get(DesignRow, str(theirs)).name == "theirs" and session.get(DesignRow, str(theirs)).actor == "test"
        assert session.get(CaseRow, mine) is None  # the closing wrote nothing at all
        assert session.get(DesignRow, "lightened-plate") is None  # and no design under an id that is not its project's
    with pytest.raises(LookupError):
        close(uuid.uuid4(), None)
