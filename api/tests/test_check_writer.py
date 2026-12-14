"""The insert-only login for the runs that keep what they spent (scripts/create-check-writer.py, ADR-0120 amendment 3), against the
test database: it adds a run's calls as `record-check-spend.py` does, reads and changes nothing, its sessions are not read-only, and a
second run gives it a new password that replaces the old one."""

import datetime as dt
import importlib.util
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import DBAPIError, OperationalError

from anisotropy_api.model_costs import PRICES_AS_OF, ModelCall
from anisotropy_api.records import record_model_calls
from conftest import TEST_URL, needs_test_database

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "create-check-writer.py"
_spec = importlib.util.spec_from_file_location("create_check_writer", SCRIPT)
writer_script = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(writer_script)

ROLE = "check_writer_test"  # not the hosted name, so a test never touches a real writer on a shared server


def _engine(address: str):
    return create_engine(make_url(address).set(drivername="postgresql+psycopg"))


def _call() -> ModelCall:
    return ModelCall(feature="check_reader", answered_at=dt.datetime(2026, 12, 13, 18, tzinfo=dt.timezone.utc), model="claude-opus-5-5",
                     effort=None, input_tokens=2000, output_tokens=400, thinking_tokens=None, cache_read_tokens=0, cache_write_tokens=0,
                     answer_characters=0, stop_reason="end_turn", seconds=4.0, cost_usd=Decimal("0.018000"), prices_as_of=PRICES_AS_OF)


@pytest.fixture
def database(empty_runs):
    yield empty_runs
    with empty_runs.begin() as connection:
        if connection.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": ROLE}).first():
            connection.execute(text(f"DROP OWNED BY {ROLE}"))  # its grants, here and on the database
            connection.execute(text(f"DROP ROLE {ROLE}"))
        connection.execute(text("TRUNCATE model_calls"))


@needs_test_database
def test_the_writer_adds_a_runs_calls_and_can_do_nothing_else(database):
    writer = _engine(writer_script._cost_reader.reader_address(TEST_URL, ROLE, writer_script.grant_writer(database, ROLE)))
    try:
        assert record_model_calls(writer, [_call(), _call()], actor="check", user_email=None, run_id=None, source="check") == 2
        with database.connect() as connection:
            assert connection.execute(text("SELECT source, actor, feature, cost_usd FROM model_calls")).all() == [
                ("check", "check", "check_reader", Decimal("0.018000"))] * 2
        for statement in ("SELECT count(*) FROM model_calls", "SELECT * FROM runs", "SELECT * FROM model_costs_by_person",
                          "UPDATE model_calls SET cost_usd = 0", "DELETE FROM model_calls", "TRUNCATE model_calls",
                          "INSERT INTO runs (id) VALUES (gen_random_uuid())", "CREATE TABLE writer_was_here (a int)"):
            with writer.connect() as connection, pytest.raises(DBAPIError, match="permission denied"):
                connection.execute(text(statement))
        with writer.connect() as connection:
            assert connection.execute(text("SHOW default_transaction_read_only")).scalar_one() == "off"
    finally:
        writer.dispose()


@needs_test_database
def test_a_second_run_gives_a_new_password_and_the_old_one_stops_working(database):
    first = writer_script._cost_reader.reader_address(TEST_URL, ROLE, writer_script.grant_writer(database, ROLE))
    second = writer_script._cost_reader.reader_address(TEST_URL, ROLE, writer_script.grant_writer(database, ROLE))
    assert first != second
    old, new = _engine(first), _engine(second)
    try:
        with pytest.raises(OperationalError, match="password authentication failed"):
            old.connect()
        assert record_model_calls(new, [_call()], actor="check", user_email=None, run_id=None, source="check") == 1
    finally:
        old.dispose()
        new.dispose()


@needs_test_database
def test_a_run_by_an_owner_that_is_not_a_superuser_makes_and_rekeys_the_writer(database):
    # Neon's owner may create roles but is not a superuser, and holds the ADMIN option on the roles it made
    owner = f"{ROLE}_owner"
    with database.begin() as connection:
        connection.execute(text(f"CREATE ROLE {owner} WITH NOLOGIN CREATEROLE"))
    try:
        with database.begin() as connection:
            connection.execute(text(f"SET LOCAL ROLE {owner}"))
            writer_script._cost_reader.set_login(connection, ROLE, "first-password", read_only=False)
            writer_script._cost_reader.set_login(connection, ROLE, "second-password", read_only=False)
            assert connection.execute(text("SELECT rolsuper, rolcreatedb, rolcreaterole, rolcanlogin FROM pg_roles WHERE rolname = :role"),
                                      {"role": ROLE}).one() == (False, False, False, True)
    finally:
        with database.begin() as connection:
            connection.execute(text(f"DROP ROLE IF EXISTS {ROLE}"))
            connection.execute(text(f"DROP ROLE IF EXISTS {owner}"))


@needs_test_database
def test_main_prints_the_address_last_and_nothing_secret_before_it(database, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", TEST_URL)
    assert writer_script.main(["--role", ROLE]) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert lines[-1].startswith(f"postgresql://{ROLE}:") and "CHECK_COST_DATABASE_URL" in lines[-3]
    assert not any("postgresql://" in line for line in lines[:-1])  # the pipe to the clipboard keeps the last line alone


def test_a_role_name_that_is_not_a_plain_name_is_refused():
    with pytest.raises(ValueError, match="lowercase letters"):
        writer_script.grant_writer(None, "x; DROP TABLE runs")  # refused before any connection
