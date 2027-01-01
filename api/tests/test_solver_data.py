"""Places, requests that name them and solver runs kept as rows (ADR-0252): a place is a design's or a project's and goes with it, a customer's
request is never saved without a recorded yes, a run says what is not known and why, and the same run cannot be held with two answers."""

import datetime as dt
import uuid

import pytest
from alembic import command
from sqlalchemy import create_engine, func, inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from anisotropy_api import design_library, solver_data
from anisotropy_api.records import Base, PlaceRequestRow, PlaceRow, ProjectRow, SolverRunRow, delete_project, write_our_designs

from conftest import TEST_URL, alembic_config, needs_test_database

NOW = dt.datetime(2026, 12, 30, 23, 0, tzinfo=dt.timezone.utc)
TABLES = ("places", "place_requests", "solver_runs")
EDGE = {"is": "edge", "wall": "W1", "id": "E2", "size": 50.0, "centre_mm": [200.0, 25.0, 0.0]}
HOLE = {"is": "hole", "wall": "W1", "id": "H1", "size": 6.5, "centre_mm": [40.0, 25.0, 0.0]}
WALL = {"is": "wall", "wall": "W1", "id": None, "size": 10000.0, "centre_mm": [100.0, 25.0, 0.0]}


def made(**changes):
    """A made run's record, as `anisotropy_fea.made_runs` writes it: a solved one, `changes` put over it."""
    plies = [{"material": "im7-8552", "angle_degrees": a, "thickness_mm": 0.125} for a in (0, 90, 90, 0)]
    mesh = {"element_mm": 4.0, "elements": 1000}
    return {"schema": "anisotropy.made-run.v1", "id": uuid.uuid4().hex * 2, "made_by": "made_runs", "seed": 1, "number": 5, "design": "c-channel",
            "sizes": {"length_mm": 400.0}, "changed": {}, "layup": "cross-ply", "plies": plies, "way": "pulled", "straight_pull": True,
            "setup": {"schema": "anisotropy.part-setup.v1", "regions": [{"id": "R1", "walls": ["W1"], "plies": plies}], "supports": [],
                      "loads": [{"id": "L1", "is": "edge force", "on": [], "force_N": [900.0, 0.0, 0.0]}]},
            "held_at": [EDGE], "loaded_at": [EDGE], "part": {"kind": "bent strip", "walls": 3, "holes": 0, "longest_mm": 400.0, "area_mm2": 48000.0},
            "by_hand": {"along_load_mm": 0.5, "strength_ratio": 4.0}, "solver": {"name": "our shell", "version": "0.1.0"}, "commit": "a" * 40,
            "state": "solved", "why_not": None, "settled": True, "movement_mm": 0.51, "along_load_mm": 0.5, "movement_change": 0.001, "small_movement": True, "shear_share": 0.02,
            "strength_ratio": 4.0, "strength_why": None, "strength_away_ratio": None, "strength_away_why": "no ply is read that far away", "strength_away_change": None, "small_at_strength": True, "failure_mode": "transverse tension", "buckling_not_checked": False,
            "meshes": [mesh, {**mesh, "elements": 2250}], "checks": [{"name": "equilibrium", "passed": True}], "seconds": 9.0, **changes}


REFUSED = {"state": "refused", "why_not": "The holes meet", "way": None, "setup": None, "part": None, "by_hand": None, "straight_pull": False, "settled": None,
           "movement_mm": None, "along_load_mm": None, "movement_change": None, "small_movement": None, "shear_share": None, "strength_ratio": None, "strength_why": None,
           "strength_away_ratio": None, "strength_away_why": None, "strength_away_change": None, "small_at_strength": True, "failure_mode": None, "buckling_not_checked": None, "meshes": [], "checks": []}


@pytest.fixture()
def engine(migrated_database):
    engine = create_engine(TEST_URL)
    write_our_designs(engine, design_library.ours(), NOW)
    yield engine
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE places, place_requests, solver_runs"))
        connection.execute(text("DELETE FROM projects WHERE name = 'solver data test'"))
    engine.dispose()


@pytest.fixture()
def project(engine):
    ident = uuid.uuid4()
    with Session(engine) as session:
        session.add(ProjectRow(id=ident, kind="model", name="solver data test", actor="test", content={}, created_at=NOW, updated_at=NOW))
        session.commit()
    return ident


def held(engine, table) -> int:
    with Session(engine) as session:
        return session.scalar(select(func.count()).select_from(table))


# ------------------------------------------------------------------------------------------------------------------ with no database


def test_a_place_states_its_five_things_and_nothing_else():
    assert solver_data.place_values(HOLE) == {"kind": "hole", "wall": "W1", "place": "H1", "size": 6.5, "size_unit": "mm", "centre_x_mm": 40.0,
                                              "centre_y_mm": 25.0, "centre_z_mm": 0.0}
    for wrong in ({**EDGE, "at_mm": [0, 0, 0]}, {**EDGE, "is": "face"}, {k: v for k, v in EDGE.items() if k != "size"}):
        with pytest.raises(solver_data.DataRefused):
            solver_data.place_values(wrong)


def test_a_runs_row_states_its_plies_once_and_its_loads_in_their_units():
    row = solver_data.run_values(made(), NOW)
    assert (row["force_x_n"], row["pressure_kpa"], row["plies"], row["laminate_mm"], row["material"]) == (900.0, None, 4, 0.5, "im7-8552")
    assert "plies" not in row["setup"]["regions"][0] and [p["angle_degrees"] for p in row["stack"]] == [0, 90, 90, 0]
    assert (row["coarse_elements"], row["fine_elements"], row["hand_along_load_mm"]) == (1000, 2250, 0.5)
    pressed = made(setup={"regions": [], "supports": [], "loads": [{"id": "L1", "is": "pressure", "on": ["W1"], "pressure_kPa": 7.5}]})
    assert solver_data.run_values(pressed, NOW)["pressure_kpa"] == 7.5
    with pytest.raises(solver_data.DataRefused):
        solver_data.run_values(made(schema="something else"), NOW)


def test_a_customers_request_with_no_recorded_yes_never_reaches_the_database():
    asked = dict(written="Pull this edge", picks=[EDGE], of_team=False, now=NOW)
    assert solver_data.keep_request(None, uuid.uuid4(), yes_at=None, **asked) is None  # no engine: nothing is even opened
    assert solver_data.keep_request(None, uuid.uuid4(), yes_at=NOW + dt.timedelta(days=1), **asked) is None


def test_loading_refuses_a_database_on_another_host_than_the_one_named(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://someone@live.example/data")
    with pytest.raises(SystemExit):
        solver_data.main(["--host", "localhost"])


# --------------------------------------------------------------------------------------------------------------------- in the tables


@needs_test_database
def test_the_tables_are_as_the_code_states_them(engine):
    for name in TABLES:
        columns = {c["name"]: c["nullable"] for c in inspect(engine).get_columns(name)}
        assert columns == {c.name: c.nullable for c in Base.metadata.tables[name].columns}


@needs_test_database
def test_a_designs_places_are_written_over_and_go_with_it(engine):
    assert solver_data.write_places(engine, "c-channel", [WALL, EDGE, HOLE], NOW) == 3
    assert solver_data.write_places(engine, "c-channel", [WALL, EDGE], NOW) == 2
    assert held(engine, PlaceRow) == 2
    with pytest.raises(IntegrityError):  # one place twice
        solver_data.write_places(engine, "c-channel", [WALL, WALL], NOW)
    assert held(engine, PlaceRow) == 2
    with engine.begin() as connection:
        connection.execute(text("DELETE FROM designs WHERE id = 'c-channel'"))
    assert held(engine, PlaceRow) == 0


@needs_test_database
def test_a_place_is_a_designs_or_a_projects_and_never_both_or_neither(engine, project):
    values = solver_data.place_values(EDGE)
    for owners in ({}, {"design_id": "c-channel", "project_id": project}):
        with pytest.raises(IntegrityError), Session(engine) as session:
            session.add(PlaceRow(read_at=NOW, **owners, **values))
            session.commit()


@needs_test_database
def test_a_request_is_the_teams_or_a_customers_with_a_yes_and_goes_with_its_project(engine, project):
    said = dict(written="Pull this edge with 2 kN", picks=[{**EDGE, "at_mm": [200.0, 20.0, 0.0]}], now=NOW)
    assert solver_data.keep_request(engine, project, of_team=False, yes_at=None, **said) is None
    assert held(engine, PlaceRequestRow) == 0
    team = solver_data.keep_request(engine, project, of_team=True, yes_at=None, plan={"steps": []}, approved=True, **said)
    theirs = solver_data.keep_request(engine, project, of_team=False, yes_at=NOW - dt.timedelta(days=2), **said)
    with Session(engine) as session:
        assert session.get(PlaceRequestRow, team).picks[0]["at_mm"] == [200.0, 20.0, 0.0]
        assert (session.get(PlaceRequestRow, theirs).whose, session.get(PlaceRequestRow, theirs).yes_at) == ("customer", NOW - dt.timedelta(days=2))
    delete_project(engine, project)
    assert held(engine, PlaceRequestRow) == 0


@needs_test_database
def test_the_table_itself_refuses_a_customers_request_with_no_yes(engine, project):
    with pytest.raises(IntegrityError, match="place_requests_customers_yes"), Session(engine) as session:
        session.add(PlaceRequestRow(project_id=project, written="Pull this", picks=[], whose="customer", asked_at=NOW))
        session.commit()


@needs_test_database
def test_runs_are_written_once_refused_ones_too(engine):
    records = [made(), made(number=6, **REFUSED), made(number=7, settled=False, strength_ratio=None, strength_why="it moved 9 %",
                                                       failure_mode=None)]
    assert solver_data.write_runs(engine, records, NOW) == 3
    assert solver_data.write_runs(engine, records, NOW) == 0
    assert solver_data.counts(engine) == {"runs": 3, "solved": 2, "settled": 1, "strength_known": 1, "strength_away_known": 0}
    with Session(engine) as session:
        refused = session.scalar(select(SolverRunRow).where(SolverRunRow.state == "refused"))
        assert refused.why_not == "The holes meet" and refused.setup is None and refused.movement_mm is None


@needs_test_database
def test_the_same_run_with_other_numbers_is_refused_whole(engine):
    record = made()
    solver_data.write_runs(engine, [record], NOW)
    assert solver_data.write_runs(engine, [{**record, "movement_mm": record["movement_mm"] * 1.00005}], NOW) == 0  # the last digits of another machine
    with pytest.raises(solver_data.DataRefused, match="answered twice differently"):
        solver_data.write_runs(engine, [{**record, "movement_mm": 0.6}, made(number=8)], NOW)
    assert held(engine, SolverRunRow) == 1


@needs_test_database
@pytest.mark.parametrize("wrong", [
    {"straight_pull": False},  # a strength of the whole part where the stress is not even
    {"strength_ratio": None},  # none, and no reason
    {"strength_away_why": None},
    {"small_movement": False},  # a strength from a linear answer that no longer holds
    {"strength_away_ratio": 5.0},  # one, and a reason for none
    {"straight_pull": False, "strength_ratio": None, "strength_why": "a peak", "strength_away_ratio": 5.0, "strength_away_why": None},  # on two meshes alone
    {"why_not": "refused after all"},  # solved with a reason why not
    {"movement_mm": None},  # solved with no answer
    {"movement_mm": float("nan")},
    {**REFUSED, "movement_mm": 0.4},  # refused with an answer
    {**REFUSED, "why_not": None},  # refused with no reason
])
def test_the_table_refuses_a_run_that_says_two_things(engine, wrong):
    with pytest.raises(IntegrityError):
        solver_data.write_runs(engine, [made(**wrong)], NOW)
    assert held(engine, SolverRunRow) == 0


@needs_test_database
def test_the_migration_is_undone_only_with_no_request_kept(engine, project):
    config = alembic_config(TEST_URL)
    solver_data.keep_request(engine, project, "Hold this", [HOLE], of_team=True, yes_at=None, now=NOW)
    with pytest.raises(RuntimeError, match="would be lost"):
        command.downgrade(config, "0043")
    delete_project(engine, project)
    try:
        command.downgrade(config, "0043")
        assert not set(TABLES) & set(inspect(engine).get_table_names())
    finally:
        command.upgrade(config, "head")
