"""The runs table against a real PostgreSQL (ADR-0025, ADR-0026). Fixtures and the skip rule are in conftest.py."""

import uuid

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from anisotropy_api.main import app
from anisotropy_api.records import ACTORS, CONNECT_TIMEOUT_S, KEEPALIVE, Run, check_ready, connect
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE
from conftest import TEST_URL, alembic_config, needs_test_database

pytestmark = needs_test_database


@pytest.fixture
def engine(empty_runs):
    return empty_runs


def solved_row(**overrides) -> Run:
    fields = dict(
        actor="test", endpoint="/v1/cases/solve", status="solved", inputs={"case": {"units": "SI", "title": "t"}}, inputs_sha256="0" * 64,
        engine_version="0.1.0", api_version="0.1.0", response={"results": {"A": [[1.0]]}, "problems": []},
    )
    fields.update(overrides)
    return Run(**fields)


def test_migration_creates_the_table_with_every_column(engine):
    columns = {column["name"] for column in inspect(engine).get_columns("runs")}
    assert columns == {
        "id", "created_at", "actor", "endpoint", "status", "inputs", "inputs_sha256", "engine_version", "api_version",
        "git_commit", "response", "error", "supersedes_run_id", "llm_provider", "llm_model_version", "user_email",
        "trace_id", "parent_id",  # the request worked as stages a run is part of (migration 0024, ADR-0191)
    }
    assert {index["name"] for index in inspect(engine).get_indexes("runs")} == {
        "runs_created_at_idx", "runs_actor_idx", "runs_endpoint_idx", "runs_trace_idx",
    }


def test_a_solved_run_round_trips(engine):
    with Session(engine) as session:
        run = solved_row()
        session.add(run)
        session.commit()
        run_id = run.id
    with Session(engine) as session:
        stored = session.get(Run, run_id)
        assert stored.created_at.tzinfo is not None
        assert stored.inputs == {"case": {"units": "SI", "title": "t"}}
        assert stored.response == {"results": {"A": [[1.0]]}, "problems": []}
        assert stored.error is None and stored.llm_provider is None


def test_a_rejected_run_stores_the_error_and_no_response(engine):
    with Session(engine) as session:
        session.add(solved_row(status="rejected", response=None, error="laminate: plies must not be empty"))
        session.commit()
        stored = session.scalars(select(Run)).one()
        assert stored.status == "rejected" and stored.response is None


@pytest.mark.parametrize("bad", [
    dict(actor="somebody"),
    dict(status="pending"),
    dict(status="solved", response=None),
    dict(status="rejected", error=None),
    dict(status="rejected", error="x"),  # a rejected run must not carry a response
])
def test_constraints_reject_inconsistent_rows(engine, bad):
    with Session(engine) as session:
        session.add(solved_row(**bad))
        with pytest.raises(IntegrityError):
            session.commit()


def test_rows_are_never_edited_or_deleted(engine):
    with Session(engine) as session:
        run = solved_row()
        session.add(run)
        session.commit()
        run.actor = ACTORS[0]
        with pytest.raises(DBAPIError, match="never edited or deleted"):
            session.commit()
        session.rollback()
        session.delete(session.get(Run, run.id))
        with pytest.raises(DBAPIError, match="never edited or deleted"):
            session.commit()
        session.rollback()
        assert session.scalars(select(Run)).one().actor == "test"


def test_a_correction_is_a_new_run_naming_the_old_one(engine):
    with Session(engine) as session:
        first = solved_row()
        session.add(first)
        session.commit()
        session.add(solved_row(supersedes_run_id=first.id))
        session.commit()
        session.add(solved_row(supersedes_run_id=uuid.uuid4()))
        with pytest.raises(IntegrityError):
            session.commit()


def test_migration_0003_renames_hermes_rows_and_keeps_the_trigger(engine):
    """A row written under the old actor name reads back under the new one; the old name is refused; rows stay immutable."""
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0002")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "INSERT INTO runs (id, actor, endpoint, status, inputs, inputs_sha256, engine_version, api_version, response) "
                "VALUES (:id, 'hermes', '/v1/cases/solve', 'solved', '{}'::jsonb, :sha, '0.1.0', '0.1.0', '{}'::jsonb)"
            ), {"id": uuid.uuid4(), "sha": "0" * 64})
        command.upgrade(config, "head")
        with Session(engine) as session:
            stored = session.scalars(select(Run)).one()
            assert stored.actor == "founder-agent"
            session.add(solved_row(actor="hermes"))
            with pytest.raises(IntegrityError):
                session.commit()
            session.rollback()
            stored = session.scalars(select(Run)).one()
            stored.actor = "test"
            with pytest.raises(DBAPIError, match="never edited or deleted"):
                session.commit()
            session.rollback()
    finally:
        command.upgrade(config, "head")


def test_check_ready_needs_the_table(engine):
    check_ready(engine)
    command.downgrade(alembic_config(TEST_URL), "base")
    try:
        with pytest.raises(RuntimeError, match="alembic upgrade head"):
            check_ready(engine)
    finally:
        command.upgrade(alembic_config(TEST_URL), "head")


def test_the_pool_connects_with_the_keepalive_parameters(engine):
    """libpq takes the keepalive parameters (ADR-0056 amendment 5) and the pool's connections carry them."""
    pool = connect(TEST_URL)
    try:
        with pool.connect() as connection:
            assert connection.execute(text("SELECT 1")).scalar() == 1
            parameters = connection.connection.dbapi_connection.info.get_parameters()
        assert parameters.get("connect_timeout") == str(CONNECT_TIMEOUT_S)
        assert {key: parameters.get(key) for key in KEEPALIVE} == {key: str(value) for key, value in KEEPALIVE.items()}
    finally:
        pool.dispose()


def test_check_ready_names_an_unreachable_server_without_the_password():
    engine = connect("postgresql+psycopg://anisotropy:secret-word@127.0.0.1:1/anisotropy")
    with pytest.raises(RuntimeError, match="Cannot reach") as excinfo:
        check_ready(engine)
    assert "secret-word" not in str(excinfo.value)


def test_api_starts_with_records_on_and_a_migrated_database(engine, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app) as client:
        assert client.get("/v1/materials").status_code == 200
        assert app.state.settings.run_records is True
        assert app.state.records is not None
    assert app.state.records is None  # released at shutdown


def test_api_starts_with_records_explicitly_off(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "off")
    monkeypatch.delenv(DATABASE_VARIABLE, raising=False)
    with TestClient(app) as client:
        assert client.get("/v1/materials").status_code == 200
        assert app.state.records is None


def test_api_refuses_to_start_when_the_database_is_unreachable(monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, "postgresql+psycopg://anisotropy:x@127.0.0.1:1/anisotropy")
    with pytest.raises(RuntimeError, match="Cannot reach"):
        with TestClient(app):
            pass


def test_migration_0005_undoes_cleanly_when_empty_and_refuses_over_an_email_or_the_browser_actor(engine):
    """The signed-in email and the actor `browser` (ADR-0026 amendment 1): the column goes and comes back on an empty table; with a
    row that carries either, the downgrade refuses, since rows are never rewritten."""
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0004")
    assert "user_email" not in {column["name"] for column in inspect(engine).get_columns("runs")}
    command.upgrade(config, "head")
    assert "user_email" in {column["name"] for column in inspect(engine).get_columns("runs")}
    with Session(engine) as session:
        session.add(solved_row(user_email="engineer@example.com"))
        session.commit()
    with pytest.raises(RuntimeError, match="signed-in email"):
        command.downgrade(config, "0004")
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE runs CASCADE"))
    with Session(engine) as session:
        session.add(solved_row(actor="browser"))
        session.commit()
    with pytest.raises(RuntimeError, match="browser"):
        command.downgrade(config, "0004")
    assert "user_email" in {column["name"] for column in inspect(engine).get_columns("runs")}  # nothing was dropped
    with Session(engine) as session:
        assert session.scalar(select(Run.actor)) == "browser"  # and the row is as inserted


# ------------------------------------------------------------------------------------------ the jobs table (ADR-0050 amendment 2)

import datetime as _dt

from anisotropy_api.records import fetch_job, insert_job, list_jobs, stop_orphans, update_job, upsert_project


def _started(engine, job_id, process="p1", **fields):
    insert_job(engine, job_id=job_id, actor="test", user_email=fields.get("user_email"), inputs={"coupon": "IM7-UNT-L1", "run_by": "A. Engineer"},
               started_at=_dt.datetime.now(_dt.timezone.utc), process=process)


def test_migration_0006_creates_the_jobs_table_and_refuses_to_drop_it_over_rows(engine):
    assert {column["name"] for column in inspect(engine).get_columns("jobs")} == {
        "id", "actor", "user_email", "state", "stage", "stages_done", "stages", "coupon", "attempt", "message", "inputs", "outputs", "stored",
        "started_at", "finished_at", "run_id", "log_tail", "process", "project_id",  # project_id since migration 0007
        "source", "options", "heartbeat_at", "peak_memory_bytes",  # since migration 0008
        "claimed_at", "timings",  # since migration 0009 (ADR-0056 amendment 6)
        "answer",  # since migration 0012 (ADR-0109)
        "solve_key", "solve_reused",  # since migration 0039 (ADR-0234)
    }
    assert {index["name"] for index in inspect(engine).get_indexes("jobs")} == {"jobs_started_at_idx", "jobs_state_idx", "jobs_solve_key_idx",
                                                                                "jobs_one_running_job_per_persons_coupon"}  # since 0008, by its owner too since 0038
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0005")
    assert not inspect(engine).has_table("jobs")
    command.upgrade(config, "head")
    _started(engine, uuid.uuid4())
    with pytest.raises(RuntimeError, match="holds 1 job"):
        command.downgrade(config, "0005")
    assert inspect(engine).has_table("jobs")


def test_migration_0007_creates_the_projects_table_and_refuses_to_drop_it_over_rows(engine):
    assert {column["name"] for column in inspect(engine).get_columns("projects")} == {
        "id", "kind", "name", "actor", "user_email", "content", "form_version", "units", "designation", "last_check_run_id", "created_at", "updated_at",
    }
    assert {index["name"] for index in inspect(engine).get_indexes("projects")} == {"projects_owner_idx", "projects_actor_idx"}
    assert "project_id" in {column["name"] for column in inspect(engine).get_columns("jobs")}
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0006")
    assert not inspect(engine).has_table("projects") and "project_id" not in {column["name"] for column in inspect(engine).get_columns("jobs")}
    command.upgrade(config, "head")
    now = _dt.datetime.now(_dt.timezone.utc)
    row, created = upsert_project(engine, project_id=uuid.uuid4(), kind="fea", name="OHT study", actor="studio", user_email=None, content={"form": {}},
                                  form_version="0.6", units="mm-MPa", now=now)
    assert created and row.name == "OHT study" and row.created_at == now
    with pytest.raises(RuntimeError, match="holds 1 project"):
        command.downgrade(config, "0006")
    assert inspect(engine).has_table("projects")
    with pytest.raises(DBAPIError):
        upsert_project(engine, project_id=uuid.uuid4(), kind="stl", name="", actor="studio", user_email=None, content={}, form_version=None, units=None, now=now)


def test_migration_0014_admits_a_wing_project_and_refuses_to_be_undone_over_one(engine):
    """ADR-0122: the projects table knows the kind `wing`; undone, the old constraint would refuse the row, so the downgrade refuses."""
    config = alembic_config(TEST_URL)
    now = _dt.datetime.now(_dt.timezone.utc)
    command.downgrade(config, "0013")
    with pytest.raises(DBAPIError):
        upsert_project(engine, project_id=uuid.uuid4(), kind="wing", name="", actor="studio", user_email=None, content={"wing": {}},
                       form_version=None, units=None, now=now)
    command.upgrade(config, "head")
    row, created = upsert_project(engine, project_id=uuid.uuid4(), kind="wing", name="Example straight wing", actor="studio", user_email=None,
                                  content={"wing": {"title": "Example straight wing"}}, form_version=None, units="SI", now=now)
    assert created and row.kind == "wing"
    with pytest.raises(RuntimeError, match="holds 1 wing project"):
        command.downgrade(config, "0013")


def test_migration_0008_adds_the_queue_and_one_running_job_per_coupon(engine):
    """The job queue (ADR-0056 amendment 3): a `queued` state with what a solver needs, and the unique index that lets one running job
    hold a coupon; the downgrade refuses over a queued row."""
    from anisotropy_api.records import claim_coupon, claim_job

    config = alembic_config(TEST_URL)
    command.downgrade(config, "0007")
    assert "heartbeat_at" not in {column["name"] for column in inspect(engine).get_columns("jobs")}
    command.upgrade(config, "head")
    now = _dt.datetime.now(_dt.timezone.utc)
    first, second, third = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    for job_id in (first, second, third):
        insert_job(engine, job_id=job_id, actor="test", user_email=None, inputs={"coupon": "IM7-UNT-L1"}, started_at=now, process="api", state="queued",
                   source="IM7-UNT-L1", options=["--run-by", "A. Engineer"])
    queued = fetch_job(engine, first)
    assert queued.state == "queued" and queued.source == "IM7-UNT-L1" and queued.options == ["--run-by", "A. Engineer"] and queued.heartbeat_at is None
    with pytest.raises(RuntimeError, match="holds 3 queued job"):
        command.downgrade(config, "0007")
    claimed = claim_job(engine, first, "solver-1", now)
    assert claimed.state == "running" and claimed.process == "solver-1" and claimed.heartbeat_at == now
    assert claim_job(engine, first, "solver-2", now) is None  # a second delivery of the same message takes nothing
    claim_job(engine, second, "solver-2", now)
    assert claim_coupon(engine, first, "IM7-UNT-L1") is None
    holder = claim_coupon(engine, second, "IM7-UNT-L1")  # the index refuses a second running job on the coupon and names the holder
    assert holder is not None and holder.id == first and fetch_job(engine, second).coupon is None
    update_job(engine, first, state="done", finished_at=now)
    assert claim_coupon(engine, second, "IM7-UNT-L1") is None  # an ended job lets the coupon go
    update_job(engine, third, state="done", coupon="IM7-UNT-L1", finished_at=now)  # ended rows may share a coupon, as every job's row does


def test_migration_0038_lets_two_people_solve_coupons_of_one_name_at_once(engine):
    """ADR-0106 amendment 1: a coupon is held for its owner's jobs alone. Everyone's first plate has the same name, so by the name alone
    thirty people's first plates ran one after the other. The jobs with no email share one folder and one claim, as before."""
    from anisotropy_api.records import claim_coupon, claim_job

    now = _dt.datetime.now(_dt.timezone.utc)
    rows = [(uuid.uuid4(), email) for email in ("a@example.com", "b@example.com", "a@example.com", None, None)]
    for n, (job_id, email) in enumerate(rows):
        insert_job(engine, job_id=job_id, actor="test", user_email=email, inputs={}, started_at=now, process="api", state="queued", source="x", options=[])
        claim_job(engine, job_id, f"solver-{n}", now)
    (first, _), (second, _), (again, _), (shared, _), (shared_again, _) = rows
    assert claim_coupon(engine, first, "M1-PLT-L1") is None and claim_coupon(engine, second, "M1-PLT-L1") is None  # two people, at once
    assert claim_coupon(engine, shared, "M1-PLT-L1") is None
    assert claim_coupon(engine, again, "M1-PLT-L1").id == first  # the same person's second job waits for their own first, and is told of no other's
    assert claim_coupon(engine, shared_again, "M1-PLT-L1").id == shared
    config = alembic_config(TEST_URL)
    with pytest.raises(RuntimeError, match="held by two people's running jobs"):
        command.downgrade(config, "0037")
    for job_id in (second, shared):
        update_job(engine, job_id, state="done", finished_at=now)
    command.downgrade(config, "0037")
    assert "jobs_one_running_job_per_coupon" in {index["name"] for index in inspect(engine).get_indexes("jobs")}
    command.upgrade(config, "head")


def test_a_silent_solver_and_a_lost_queued_job_are_swept_and_nothing_else(engine):
    from anisotropy_api.records import queue_position, running_job_of, sweep_stale

    now = _dt.datetime.now(_dt.timezone.utc)
    minutes = _dt.timedelta(minutes=1)
    rows = {name: uuid.uuid4() for name in ("silent", "beating", "local", "lost", "waiting")}
    for name, job_id in rows.items():
        insert_job(engine, job_id=job_id, actor="test", user_email=None, inputs={}, process="p", state="queued" if name in ("lost", "waiting") else "running",
                   started_at=now - (90 * minutes if name == "lost" else 5 * minutes if name == "waiting" else minutes))
    update_job(engine, rows["silent"], heartbeat_at=now - 3 * minutes)
    update_job(engine, rows["beating"], heartbeat_at=now - _dt.timedelta(seconds=10))
    assert queue_position(engine, rows["waiting"], now - 5 * minutes) == 1  # the lost one was queued before it
    assert sorted(sweep_stale(engine, now, silent_after=2 * minutes, queued_after=60 * minutes)) == sorted([(rows["silent"], {}), (rows["lost"], {})])
    states = {name: fetch_job(engine, job_id).state for name, job_id in rows.items()}
    assert states == {"silent": "stopped", "beating": "running", "local": "running", "lost": "stopped", "waiting": "queued"}  # no heartbeat: a local job
    assert "stopped answering" in fetch_job(engine, rows["silent"]).message and "no solver took" in fetch_job(engine, rows["lost"]).message
    for job_id in rows.values():
        update_job(engine, job_id, state="done")
    insert_job(engine, job_id=uuid.uuid4(), actor="studio", user_email="a@example.com", inputs={}, started_at=now, process="p", state="queued")
    assert running_job_of(engine, "a@example.com", "studio").state == "queued"  # a queued job counts as the person's one job


def test_the_naming_lock_lets_one_holder_in_at_a_time(engine):
    import threading
    import time

    from anisotropy_api.records import naming_lock

    inside, order = threading.Event(), []

    def second():
        inside.wait(5)
        with naming_lock(engine):
            order.append("second")

    other = threading.Thread(target=second)
    other.start()
    with naming_lock(engine):
        inside.set()
        time.sleep(0.5)
        order.append("first")
    other.join(10)
    assert order == ["first", "second"]



def test_a_solvers_job_past_the_most_a_job_may_run_is_swept_however_fresh_its_heartbeat(engine):
    """ADR-0056 amendment 16: with `overran_after`, a running row claimed longer ago than that is stopped even while its solver beats;
    one claimed later is not, nor a local job's row (no heartbeat), and a row with no claim's time counts from its start."""
    from anisotropy_api.records import claim_job, sweep_stale

    now = _dt.datetime.now(_dt.timezone.utc)
    minutes = _dt.timedelta(minutes=1)
    rows = {name: uuid.uuid4() for name in ("overran", "young", "local", "unclaimed")}
    for name, job_id in rows.items():
        insert_job(engine, job_id=job_id, actor="test", user_email=None, inputs={"coupon": name}, process="p", state="queued" if name != "local" else "running",
                   started_at=now - 30 * minutes)
    for name in ("overran", "young", "unclaimed"):
        assert claim_job(engine, rows[name], "solver-1", now).claimed_at == now  # the claim's time is kept on the row
    update_job(engine, rows["overran"], claimed_at=now - 20 * minutes, heartbeat_at=now - _dt.timedelta(seconds=3))
    update_job(engine, rows["young"], claimed_at=now - 5 * minutes, heartbeat_at=now - _dt.timedelta(seconds=3))
    update_job(engine, rows["unclaimed"], claimed_at=None, heartbeat_at=now - _dt.timedelta(seconds=3))  # a row from before the column
    assert sweep_stale(engine, now, silent_after=2 * minutes, queued_after=60 * minutes) == []  # without the bound, as before
    swept = sweep_stale(engine, now, silent_after=2 * minutes, queued_after=60 * minutes, overran_after=14 * minutes)
    assert sorted(swept) == sorted([(rows["overran"], {"coupon": "overran"}), (rows["unclaimed"], {"coupon": "unclaimed"})])
    states = {name: fetch_job(engine, job_id).state for name, job_id in rows.items()}
    assert states == {"overran": "stopped", "young": "running", "local": "running", "unclaimed": "stopped"}
    assert "ran for more than 14 minutes" in fetch_job(engine, rows["overran"]).message
    for job_id in rows.values():
        update_job(engine, job_id, state="done")


def test_a_solver_writes_only_the_row_of_a_job_still_its_own(engine):
    """ADR-0056 amendment 16: `write_own_job` writes while the row is `running` under the solver's process and refuses, writing nothing,
    once the row was stopped or taken by another; `owns_job` says which."""
    from anisotropy_api.records import claim_job, owns_job, write_own_job

    now = _dt.datetime.now(_dt.timezone.utc)
    job_id = uuid.uuid4()
    insert_job(engine, job_id=job_id, actor="test", user_email=None, inputs={}, process="p", state="queued", started_at=now)
    claim_job(engine, job_id, "solver-1", now)
    assert owns_job(engine, job_id, "solver-1") and not owns_job(engine, job_id, "solver-2")
    assert write_own_job(engine, job_id, "solver-1", stage="CalculiX") and fetch_job(engine, job_id).stage == "CalculiX"
    assert not write_own_job(engine, job_id, "solver-2", stage="taken") and fetch_job(engine, job_id).stage == "CalculiX"
    update_job(engine, job_id, state="stopped", message="swept")
    assert not owns_job(engine, job_id, "solver-1")
    assert not write_own_job(engine, job_id, "solver-1", state="done", message="done") and fetch_job(engine, job_id).message == "swept"
    assert not write_own_job(engine, uuid.uuid4(), "solver-1", stage="x")  # no such row


def test_a_bounded_wait_for_the_naming_lock_fails_with_the_lock_timeout(engine):
    """ADR-0056 amendment 16: `naming_lock(engine, wait_s)` waits at most that long for a holder; past it the statement fails and
    `lock_timed_out` says so. Without `wait_s` it waits as before, and the timeout does not outlive the transaction."""
    import threading
    import time

    from sqlalchemy.exc import OperationalError

    from anisotropy_api.records import lock_timed_out, naming_lock

    held, release = threading.Event(), threading.Event()

    def holder():
        with naming_lock(engine):
            held.set()
            release.wait(10)

    other = threading.Thread(target=holder)
    other.start()
    assert held.wait(5)
    started = time.monotonic()
    try:
        with pytest.raises(OperationalError) as refused:
            with naming_lock(engine, 0.2):
                pass
    finally:
        release.set()
        other.join(10)
    assert lock_timed_out(refused.value) and time.monotonic() - started < 5
    assert not lock_timed_out(DBAPIError("x", {}, Exception("another fault")))
    with naming_lock(engine, 0.2):  # free now: taken at once
        pass
    with engine.connect() as connection:
        assert connection.scalar(text("SHOW lock_timeout")) == "0"  # set for the lock's transaction only

def test_the_jobs_table_keeps_each_status_and_a_new_process_marks_the_jobs_a_stopped_one_left(engine):
    first, second = uuid.uuid4(), uuid.uuid4()
    _started(engine, first, user_email="engineer@example.com")
    _started(engine, second)
    assert fetch_job(engine, first).state == "running" and fetch_job(engine, first).user_email == "engineer@example.com"
    update_job(engine, first, state="done", stage="the outputs", stages_done=["the setup check"], stages=["the setup check", "the outputs"],
               coupon="IM7-UNT-L1", attempt=".local/fea/IM7-UNT-L1/ours/runs/attempt-02_2026-10-30", message="57 of 57", outputs={"fields": "x.json"},
               stored={"fields": "coupons/IM7-UNT-L1/attempt-02_2026-10-30/files/fields/x.json"}, finished_at=_dt.datetime.now(_dt.timezone.utc), log_tail=["Done"])
    assert stop_orphans(engine, "the API stopped while this job ran") == [(second, {"coupon": "IM7-UNT-L1", "run_by": "A. Engineer"})]  # only the one still running
    done, stopped = fetch_job(engine, first), fetch_job(engine, second)
    assert done.state == "done" and done.stored["fields"].startswith("coupons/") and done.log_tail == ["Done"] and done.finished_at is not None
    assert stopped.state == "stopped" and stopped.message == "the API stopped while this job ran" and stopped.finished_at is not None
    assert [row.id for row in list_jobs(engine)] == [second, first]  # newest first
    with pytest.raises(LookupError):
        update_job(engine, uuid.uuid4(), state="done")
    with pytest.raises(DBAPIError):
        update_job(engine, first, state="weird")
    assert fetch_job(engine, uuid.uuid4()) is None


def test_the_api_marks_a_stopped_processs_job_at_startup_and_serves_it_from_the_table(engine, monkeypatch):
    orphan = uuid.uuid4()
    _started(engine, orphan, process="an earlier process")
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "test"}) as client:
        status = client.get(f"/v1/coupon-jobs/{orphan}").json()
        assert status["state"] == "stopped" and "stopped while this job ran" in status["message"] and status["outputs"] == {}
        assert status["actor"] == "test" and status["log_tail"] == [] and status["finished_at"] is not None
        assert [job["job_id"] for job in client.get("/v1/coupon-jobs").json()] == [str(orphan)]
        assert client.get(f"/v1/coupon-jobs/{orphan}/package").status_code == 409
        assert client.get(f"/v1/coupon-jobs/{uuid.uuid4()}").status_code == 404


def test_a_persons_running_job_and_todays_count_by_email_or_by_actor(engine):
    """The per-user limits read the jobs table (ADR-0056, stage 5): a signed-in email is the person; without one, the actor is."""
    from anisotropy_api.records import jobs_started_since, running_job_of

    midnight = _dt.datetime.now(_dt.timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    mine, done, theirs, local = (uuid.uuid4() for _ in range(4))
    _started(engine, mine, user_email="engineer@example.com")
    _started(engine, done, user_email="engineer@example.com")
    update_job(engine, done, state="done", finished_at=_dt.datetime.now(_dt.timezone.utc))
    _started(engine, theirs, user_email="other@example.com")
    _started(engine, local)  # no email: the local API, or a service token
    assert running_job_of(engine, "engineer@example.com", "test").id == mine
    assert running_job_of(engine, "nobody@example.com", "test") is None
    assert running_job_of(engine, None, "test").id == local and running_job_of(engine, None, "studio") is None
    assert jobs_started_since(engine, "engineer@example.com", "test", midnight) == 2  # the done one counts: it was started today
    assert jobs_started_since(engine, "other@example.com", "test", midnight) == 1
    assert jobs_started_since(engine, None, "test", midnight) == 1 and jobs_started_since(engine, None, "studio", midnight) == 0
    assert jobs_started_since(engine, "engineer@example.com", "test", midnight + _dt.timedelta(days=1)) == 0
