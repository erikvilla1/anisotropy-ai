"""Shared fixtures: the migrated test database (ADR-0025).

TEST_DATABASE_URL names a database the tests may empty, from the environment or the nearest .env.
Tests marked `needs_test_database` are skipped, with the reason shown, when it is absent; CI sets it.
"""

import os
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dotenv import find_dotenv, load_dotenv
from sqlalchemy import create_engine, inspect, text

from anisotropy_api.settings import ASSISTANT_PROVIDER_VARIABLE, CREDENTIAL_VARIABLES, sqlalchemy_url

API_DIR = Path(__file__).resolve().parents[1]

load_dotenv(find_dotenv(usecwd=True), override=False)
# The developer's .env may switch the assistant on (ADR-0052). The tests never call a model: a call costs money, its words are not
# the template's, and the engine's numbers are what is tested. A test that wants a writer sets it on the app's state or the environment.
os.environ[ASSISTANT_PROVIDER_VARIABLE] = ""
for _credential in CREDENTIAL_VARIABLES:
    os.environ.pop(_credential, None)
TEST_URL = os.environ.get("TEST_DATABASE_URL", "").strip()
if TEST_URL:
    TEST_URL = sqlalchemy_url(TEST_URL, "TEST_DATABASE_URL")  # a hosted branch's plain postgresql:// address works too
needs_test_database = pytest.mark.skipif(not TEST_URL, reason="TEST_DATABASE_URL not set: no test database to run against")


def instructions(request: dict) -> str:
    """The instructions a request to the model carries. They go as one block of text marked for the provider's prompt cache
    (ADR-0220), and a request sent any other way fails the test that reads it."""
    (block,) = request["system"]
    assert block == {"type": "text", "text": block["text"], "cache_control": {"type": "ephemeral"}}
    return block["text"]


def alembic_config(url: str) -> Config:
    config = Config(str(API_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(API_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", url)
    return config


@pytest.fixture(scope="session")
def migrated_database():
    """Everything down, then everything up, once per test session. The table is emptied first: the rows a previous session left
    (every run the tests record) would make a downgrade refuse, since rows are never rewritten (migrations 0004 and 0005)."""
    engine = create_engine(TEST_URL)
    with engine.begin() as connection:
        if inspect(connection).has_table("runs"):
            connection.execute(text("TRUNCATE runs CASCADE"))  # and the jobs that point at runs (migration 0006)
        if inspect(connection).has_table("upload_tokens"):
            connection.execute(text("TRUNCATE upload_tokens CASCADE"))  # and the uploads that name a token (migration 0010)
        if inspect(connection).has_table("conversations"):
            connection.execute(text("TRUNCATE conversations"))  # migration 0040
    command.downgrade(alembic_config(TEST_URL), "base")
    command.upgrade(alembic_config(TEST_URL), "head")
    yield engine
    engine.dispose()


@pytest.fixture
def empty_runs(migrated_database):
    """The migrated database with empty runs and jobs tables, and no uploads, upload tokens or conversations."""
    with migrated_database.begin() as connection:
        connection.execute(text("TRUNCATE runs, upload_tokens, conversations CASCADE"))
    return migrated_database


@pytest.fixture(autouse=True)
def _every_direct_answer_says_what_it_stands_on(request, monkeypatch):
    """No answer of the direct route leaves without the line that says which factor of safety is in its numbers, nor one of a bonded joint without how many bonds it counts, nor a number of bolts
    without that each is counted as whole (ADR-0248).
    Every answer that any test of the route makes is held to it here, so a new step or a new test can't pass without it."""
    if not request.node.path.name.startswith("test_direct"):
        return
    from anisotropy_api.direct import Answer, Direct
    reply = Direct.reply

    def held(self, parts):
        out = reply(self, parts)
        if isinstance(out, Answer) and any(part.get("rows") for part in parts):
            behind = self._behind([str(one) for part in parts for one in part.get("rows") or []])
            lines = out.text.split("\n")
            assert sum("No factor of safety is counted" in line or "is counted once, " in line and line.endswith("No other factor is counted.") for line in lines) == 1, out.text
            assert any(self.calls[one].kind in ("bonded_joint", "overlap") for one in behind) == any("Counted as one bond" in line or "Counted as two bonds" in line for line in lines), out.text
            if any(self.rows[str(one)].kind == "count" for part in parts for one in part.get("rows") or []):
                assert sum(line.startswith("The number needed is counted with every ") and " in place and whole: none is added" in line for line in lines) == 1, out.text
        return out

    monkeypatch.setattr(Direct, "reply", held)
