"""The design library (ADR-0214): our designs are reviewed files read strictly, every kind one our part reader names, every named size used
by its recipe and every size its recipe uses named; the library routes answer ours to everyone and a customer's design to its owner alone;
the tables hold ours as the files state them and never touch a customer's design; a customer's design goes with its project, and is
shared only with a recorded yes."""

import copy
import datetime as dt
import json
import re
import uuid
from pathlib import Path

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from anisotropy_api import design_library
from anisotropy_api.design_library import DesignRefused, read_design
from anisotropy_api.main import app
from anisotropy_api.records import DesignResultRow, DesignRow, DesignSizeRow, ProjectRow, delete_project, write_our_designs
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE

from closed_cases import closed_case
from conftest import TEST_URL, alembic_config, needs_test_database

REPO = Path(__file__).resolve().parents[2]
PART_ROLES = REPO / "fea" / "src" / "anisotropy_fea" / "part_roles.py"
NOW = dt.datetime(2026, 12, 10, 20, 0, tzinfo=dt.timezone.utc)
SHARES = ("camber_percent", "camber_position_percent", "thickness_percent")  # the rib's airfoil (ADR-0215 amendment 4)


def our_file(design_id: str) -> dict:
    return json.loads((design_library.OURS / f"{design_id}.json").read_text(encoding="utf-8"))


# ------------------------------------------------------------------------------------------------------------- our designs, read


def test_our_designs_read_and_each_file_is_named_for_its_design():
    found = design_library.ours()
    assert [d["id"] for d in found] == ["angle-bracket", "box-spar", "c-channel", "double-lap-joint", "doubler-on-skin",
                                        "flat-wing-rib", "hat-stringer", "i-beam", "l-shaped-plate", "lightened-plate",
                                        "single-lap-joint", "t-stiffener", "tube-spar", "wing-rib-box-spar", "wing-rib-spar-caps",
                                        "z-stiffener"]
    for design in found:
        if design["source"] == "ours":
            assert design["licence"] == "ours" and design["model"] is None  # no usual setup until it can be cited
        else:  # a published example's: its licence and credit, and its own setup, cited, with its result and ours (D4)
            assert design["source"] == design_library.EXAMPLE_SOURCE and design["licence"].startswith("MIT, Copyright (c) 2017 Martin Kraska")
            assert set(design["model"]) == set(design_library.EXAMPLE_MODEL_KEYS)
        assert design["recipe"]["schema"] == "anisotropy.drawn-part.v2" and design["reads_as"]["kind"] == design["kind"]
        assert {s["came_from"] for s in design["sizes"]} <= {"rule", "file"}


def test_a_designs_kinds_are_the_ones_our_part_reader_names():
    source = PART_ROLES.read_text(encoding="utf-8")
    named = set()
    for first, second in re.findall(r'_kind\("([A-Za-z ]+)"(?: if \w+ else "([A-Za-z ]+)")?', source):
        named |= {first, second} - {""}
    assert set(design_library.KINDS) == named


def test_the_c_channel_is_the_products_example_file_and_its_sizes_came_from_it():
    channel = design_library.design("c-channel")
    assert channel["has_step"] and (REPO / our_file("c-channel")["step"]).is_file()
    assert [(s["name"], s["value"], s["came_from"]) for s in channel["sizes"]] == [("length_mm", 400, "file"), ("web_mm", 60, "file"),
                                                                                   ("flange_mm", 30, "file")]
    assert channel["reads_as"] == {"kind": "bent strip", "walls": [[400, 60], [400, 30], [400, 30]], "holes": 0, "fills": [1.0, 1.0, 1.0]}


def test_no_design_holds_a_benchmark_a_practice_problem_or_a_course():
    """Library content rules (ADR-0214): our words only. No benchmark id or word, no practice problem's id, no course code."""
    practice = {path.stem for path in (REPO / "tests" / "practice-problems").glob("*.json")}
    for path in design_library.OURS.glob("*.json"):
        words = path.read_text(encoding="utf-8")
        assert not re.search(r"\bB0\d\b|benchmark|practice", words, re.IGNORECASE), path.name
        assert not re.search(r"\b[A-Z]{2,4} ?\d{2,3}[A-Z]?\b", words), path.name  # a course's code, such as a class's number
        assert path.stem not in practice, path.name


@pytest.mark.parametrize("change, says", [
    (lambda d: d.update(extra=1), "keys a design does not hold: extra"),
    (lambda d: d.update(kind="bracket"), "not one our part reader names"),
    (lambda d: d.update(id="0b6d7f9e-1b2c-4d5e-8f90-123456789abc"), "is not lower-case words"),
    (lambda d: d.update(id="C-Channel"), "is not lower-case words"),
    (lambda d: d.update(source="customer-job"), "source 'customer-job' is not one of"),
    (lambda d: d["sizes"][0].update(unit="count"), "length_mm is in mm, not 'count'"),
    (lambda d: d["sizes"][0].update(name="length"), "is not lower-case words ending in _mm"),
    (lambda d: d["sizes"][0].update(value=float("nan")), "length_mm is not a finite number"),
    (lambda d: d["sizes"][0].update(came_from="guess"), "came from 'guess'"),
    (lambda d: d["recipe"]["sizes"].update(web_mm=61), "the recipe's sizes are not the design's named sizes"),
    (lambda d: d["recipe"]["moves"][0].update(length_mm={"size": "span_mm"}), "uses sizes the design does not name: span_mm"),
    (lambda d: d["recipe"]["moves"][0].update(length_mm=400), "names sizes its recipe never uses: length_mm"),
    (lambda d: d["recipe"]["moves"][0].update(length_mm={"size": "length_mm", "scale": 2}), "a reference to a size holds scale"),
    (lambda d: d["recipe"]["moves"][0].update(length_mm={"size": "length_mm", "plus": "ten"}), "the plus of length_mm is not a finite number"),
    (lambda d: d["recipe"].update(schema="anisotropy.drawn-part.v1"), "not anisotropy.drawn-part.v2"),
    (lambda d: d["reads_as"].update(kind="angle"), "its drawing reads as a angle"),
    (lambda d: d.update(reads_as=None), "says what its drawing reads as"),
    (lambda d: d.update(recipe=None), "a design with no recipe names no sizes"),
    (lambda d: d.update(step="channel.stp"), "is not named as a .step file"),
    (lambda d: d.update(called=[]), "what the design is called is not 1 to 16 different names"),
    (lambda d: d.update(called=["Channel"]), "what the design is called is not 1 to 16 different names"),
    (lambda d: d.update(called=["channel", "channel"]), "what the design is called is not 1 to 16 different names"),
])
def test_a_design_is_read_strictly(change, says):
    design = copy.deepcopy(our_file("c-channel"))
    change(design)
    with pytest.raises(DesignRefused, match=re.escape(says)):
        read_design(design)


@pytest.mark.parametrize("change, says", [
    (lambda m: m.update(extra=1), "the example's model has keys a design does not hold: extra"),
    (lambda m: m.pop("cites"), "the example's model lacks cites"),
    (lambda m: m["setup"].update(schema="anisotropy.part-setup.v2"), "the example's setup is not a part setup"),
    (lambda m: m["theirs"].update(values={}), "the example's own values are not named numbers"),
    (lambda m: m["theirs"]["values"].update(lowest_buckling_factor="1.8"), "lowest_buckling_factor is not a finite number"),
    (lambda m: m["ours"]["values"].update({"Lowest factor": 1.8}), "that is not lower-case words joined by underscores"),
    (lambda m: m["ours"]["values"].update(lowest_frequency_hz=63.3), "our values name lowest_frequency_hz, which the example's own"),
    (lambda m: m["ours"].pop("solved_by"), "our result lacks solved_by"),
])
def test_an_examples_model_is_read_strictly(change, says):
    plate = copy.deepcopy(our_file("l-shaped-plate"))
    change(plate["model"])
    with pytest.raises(DesignRefused, match=re.escape(says)):
        read_design(plate)
    plate = copy.deepcopy(our_file("l-shaped-plate"))
    plate["model"] = None  # an example's design without its setup is not one
    with pytest.raises(DesignRefused, match="the example's model is not an object"):
        read_design(plate)


def test_an_examples_result_stays_in_its_file_and_reaches_no_page_or_planner():
    """The model-tree thread's ask (D4): the example's result and ours prove its setup in the file; a page and a planner are answered
    the setup and what it cites, and a find or the start's planner shows no model at all."""
    from anisotropy_api import design_find, part_start
    plate = design_library.design("l-shaped-plate")
    assert set(plate["model"]) == {"setup", "cites"} and plate["model"]["setup"] == our_file("l-shaped-plate")["model"]["setup"]
    assert all(design["id"] != "l-shaped-plate" or set(design["model"]) == {"setup", "cites"} for design in design_library.designs())
    found = design_find.find_designs(words="an L-shaped plate 400 x 200 mm with one corner cut out")
    assert found and found[0]["design"] == "l-shaped-plate"
    shown = part_start.shown_designs(found)
    for said in (found, shown):
        words = json.dumps(said)
        assert '"model"' not in words and "1.807" not in words and "1.808" not in words and "theirs" not in words


def test_a_count_is_a_whole_number_and_a_size_of_one_design_is_named_once():
    rib = copy.deepcopy(our_file("flat-wing-rib"))
    next(size for size in rib["sizes"] if size["name"] == "hole_count")["value"] = rib["recipe"]["sizes"]["hole_count"] = 2.5
    with pytest.raises(DesignRefused, match="hole_count is a count, a whole number of 1 or more, not 2.5"):
        read_design(rib)
    # a share of the chord is a percent from 0 to 100 (ADR-0215 amendment 4), and its unit is its name's ending
    thick = copy.deepcopy(our_file("flat-wing-rib"))
    next(size for size in thick["sizes"] if size["name"] == "thickness_percent")["value"] = thick["recipe"]["sizes"]["thickness_percent"] = 120
    with pytest.raises(DesignRefused, match="thickness_percent is a share in percent, from 0 to 100, not 120"):
        read_design(thick)
    millimetres = copy.deepcopy(our_file("flat-wing-rib"))
    next(size for size in millimetres["sizes"] if size["name"] == "camber_percent")["unit"] = "mm"
    with pytest.raises(DesignRefused, match="camber_percent is in percent, not 'mm'"):
        read_design(millimetres)
    channel = copy.deepcopy(our_file("c-channel"))
    channel["sizes"].append(dict(channel["sizes"][0]))
    with pytest.raises(DesignRefused, match="names one size twice"):
        read_design(channel)


def test_a_nested_reference_names_every_size_it_follows():
    hat = read_design(our_file("hat-stringer"))
    assert design_library.references(hat["recipe"]["moves"]).count("crown_mm") == 3  # foot + crown at two corners, 2 feet + crown at the end
    assert design_library.references({"size": "a_mm", "times": 0.5, "plus": {"size": "b_mm", "times": -0.5, "plus": 3}}) == ["a_mm", "b_mm"]


# ------------------------------------------------------------------------------------------------------------- the routes, no records


@pytest.fixture
def unrecorded(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        yield client


def test_the_library_lists_ours_without_records_and_reads_one_whole(unrecorded):
    listed = unrecorded.get("/v1/designs")
    assert listed.status_code == 200
    assert [d["id"] for d in listed.json()] == [d["id"] for d in design_library.ours()]
    assert all(not d["yours"] and "recipe" not in d and "model" not in d for d in listed.json())
    rib = unrecorded.get("/v1/designs/flat-wing-rib")
    assert rib.status_code == 200
    body = rib.json()
    assert body["kind"] == "plate" and body["recipe"]["moves"][0]["outline"] == {"is": "airfoil", "chord_mm": {"size": "chord_mm"},
                                                                                  "naca": {share: {"size": share} for share in SHARES}}
    assert body["sizes"][0] == {"name": "chord_mm", "role": "the chord, leading edge to trailing edge, along x", "value": 450, "unit": "mm",
                                "came_from": "rule"}
    assert "step" not in body and body["has_step"] is False and body["yours"] is False
    assert unrecorded.get("/v1/designs/no-such-design").status_code == 404
    assert unrecorded.get(f"/v1/designs/{uuid.uuid4()}").status_code == 404  # a customer's id, with no table to read it from


def test_the_library_routes_need_the_actor_header():
    client = TestClient(app)
    assert client.get("/v1/designs").status_code == 422
    assert client.get("/v1/designs/c-channel").status_code == 422


# ------------------------------------------------------------------------------------------------------------- the tables


def customer_design(project_id: uuid.UUID, *, actor: str = "studio", user_email: str | None = None, **more) -> DesignRow:
    return DesignRow(id=str(uuid.uuid4()), name="My bracket", called=["bracket"], kind="angle", words="a bracket of mine", source="customer-job",
                     licence="the customer's own", actor=actor, user_email=user_email, project_id=project_id, created_at=NOW, updated_at=NOW,
                     **more)


def project(engine, *, actor: str = "studio", user_email: str | None = None) -> uuid.UUID:
    pid = uuid.uuid4()
    with Session(engine) as session:
        session.add(ProjectRow(id=pid, kind="model", name="part", actor=actor, user_email=user_email, content={}, created_at=NOW, updated_at=NOW))
        session.commit()
    return pid


@pytest.fixture
def library(empty_runs):
    """The migrated database with an empty library."""
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE designs CASCADE"))
    return empty_runs


@needs_test_database
def test_ours_are_written_as_the_files_state_them_and_written_again_alike(library):
    count = len(design_library.ours())
    assert design_library.write_ours(library, NOW) == (count, 0)
    assert design_library.write_ours(library, NOW + dt.timedelta(hours=1)) == (count, 0)
    with Session(library) as session:
        rows = {row.id: row for row in session.scalars(select(DesignRow))}
        sizes = session.scalars(select(DesignSizeRow).where(DesignSizeRow.design_id == "flat-wing-rib").order_by(DesignSizeRow.position)).all()
    assert set(rows) == {d["id"] for d in design_library.ours()}
    rib = rows["flat-wing-rib"]
    assert rib.kind == "plate" and rib.source == "ours" and rib.actor is None and rib.project_id is None and not rib.consent_shared
    assert rib.created_at == NOW and rib.updated_at == NOW + dt.timedelta(hours=1)
    assert rib.recipe == design_library.design("flat-wing-rib")["recipe"]
    example = rows["l-shaped-plate"]  # an example's row keeps its file's model whole: the setup, the citation and both results
    assert example.source == "calculix-examples" and example.model == our_file("l-shaped-plate")["model"]
    assert [(s.name, s.value, s.unit, s.came_from) for s in sizes][:3] == [("chord_mm", 450, "mm", "rule"), ("camber_percent", 0, "percent", "rule"),
                                                                           ("camber_position_percent", 0, "percent", "rule")]
    assert [s.name for s in sizes] == [s["name"] for s in design_library.design("flat-wing-rib")["sizes"]]


@needs_test_database
def test_one_the_files_no_longer_hold_is_removed_and_a_customers_is_never_touched(library):
    ours = list(design_library.ours())
    write_our_designs(library, ours, NOW)
    pid = project(library)
    mine = customer_design(pid)
    with Session(library, expire_on_commit=False) as session:
        session.add(mine)
        session.add(DesignResultRow(design_id="box-spar", analysis="static", summary={}, solver="ours", made_at=NOW))
        session.commit()
    assert write_our_designs(library, [d for d in ours if d["id"] != "box-spar"], NOW) == (len(ours) - 1, 1)
    with Session(library) as session:
        assert session.get(DesignRow, "box-spar") is None and session.scalars(select(DesignResultRow)).all() == []
        assert session.get(DesignRow, mine.id) is not None
    clash = {**ours[0], "id": mine.id}
    with pytest.raises(ValueError, match="a customer's design holds the id"):
        write_our_designs(library, [clash], NOW)


@needs_test_database
def test_a_customers_design_is_its_owners_alone_and_goes_with_its_project(library, monkeypatch):
    design_library.write_ours(library, NOW)
    pid = project(library)
    mine = customer_design(pid)
    with Session(library, expire_on_commit=False) as session:
        session.add(mine)
        session.add(closed_case(pid))  # read only while its job is closed (ADR-0222)
        session.add(DesignSizeRow(design_id=mine.id, name="flange_h_mm", position=0, role="the flange's height", value=40, unit="mm",
                                  came_from="said"))
        session.commit()
    seen = design_library.design(mine.id, engine=library, actor="studio")
    assert seen["yours"] and seen["source"] == "customer-job" and seen["sizes"] == [
        {"name": "flange_h_mm", "role": "the flange's height", "value": 40.0, "unit": "mm", "came_from": "said"}]
    assert design_library.design(mine.id, engine=library, actor="test") is None  # locally, another actor
    assert design_library.design(mine.id, engine=library, actor="studio", user_email="someone@example.com") is None  # signed in as another
    assert [d["id"] for d in design_library.designs(engine=library, actor="studio")][-1] == mine.id
    assert all(not d["yours"] for d in design_library.designs(engine=library, actor="test"))

    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        assert client.get(f"/v1/designs/{mine.id}").json()["yours"] is True
        assert client.get(f"/v1/designs/{mine.id}", headers={"X-Anisotropy-Actor": "test"}).status_code == 404
        assert mine.id not in [d["id"] for d in client.get("/v1/designs", headers={"X-Anisotropy-Actor": "test"}).json()]
        assert len(client.get("/v1/designs").json()) == len(design_library.ours()) + 1
        example = client.get("/v1/designs/l-shaped-plate").json()  # the row holds the example's result; the view never answers it
        assert example["source"] == "calculix-examples" and set(example["model"]) == {"setup", "cites"}

    delete_project(library, pid)
    with Session(library) as session:
        assert session.get(DesignRow, mine.id) is None
        assert session.scalars(select(DesignSizeRow).where(DesignSizeRow.design_id == mine.id)).all() == []


@needs_test_database
@pytest.mark.parametrize("row, constraint", [
    (lambda pid: customer_design(pid, consent_shared=True), "designs_consent_recorded"),  # shared with no recorded yes
    (lambda pid: customer_design(None), "designs_customer_has_project"),  # a customer's design with no project to go with
    (lambda pid: customer_design(pid, actor=None, user_email="a@example.com"), "designs_customer_has_owner"),
    (lambda pid: DesignRow(id="ours-shared", name="x", called=["x"], kind="plate", words="x", source="ours", licence="ours", consent_shared=True,
                           consent_at=NOW, created_at=NOW, updated_at=NOW), "designs_consent_customers_only"),
])
def test_the_table_refuses_a_design_without_an_owner_or_shared_without_a_yes(library, row, constraint):
    pid = project(library)
    with Session(library) as session:
        session.add(row(pid))
        with pytest.raises(IntegrityError, match=constraint):
            session.commit()


@needs_test_database
def test_the_migration_is_not_undone_over_a_customers_design(library):
    design_library.write_ours(library, NOW)
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0030")  # ours alone: they come back from the files
    command.upgrade(config, "head")
    pid = project(library)
    with Session(library) as session:
        session.add(customer_design(pid))
        session.commit()
    try:
        with pytest.raises(RuntimeError, match="holds 1 customer design"):
            command.downgrade(config, "0030")
    finally:
        with library.begin() as connection:
            connection.execute(text("TRUNCATE designs CASCADE"))
        command.upgrade(config, "head")
