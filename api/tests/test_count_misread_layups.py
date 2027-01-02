"""The count of runs whose layup the page had read wrongly (`scripts/count-misread-layups.py`), on made-up records."""

import datetime as dt
import importlib.util
import uuid
from pathlib import Path

import pytest
from conftest import TEST_URL, needs_test_database
from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session

from anisotropy_api.records import ConversationRow, ModelVersionRow, ProjectRow, Run

_spec = importlib.util.spec_from_file_location("count_misread_layups", Path(__file__).resolve().parents[2] / "scripts" / "count-misread-layups.py")
counting = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(counting)

NOW = dt.datetime(2026, 12, 30, 12, tzinfo=dt.UTC)


@pytest.mark.parametrize("page, message, run, expected", [
    ("fea", "a [0/90]_2s strip", (0, 90), "read otherwise"),
    ("fea", "a [0/90] 2 mm thick", (0, 90, 0, 90), "read otherwise"),
    ("fea", "a [0/90] skin", (0, 90), "read the same"),
    ("laminate", "a [0/90] skin", (0, 90, 90, 0), "read otherwise"),
    ("laminate", "[0/90]2s, 0.125 mm plies", (0, 90, 0, 90, 90, 0, 90, 0), "read the same"),
    ("fea", "[0/90] symmetric", (0, 90), "asked today"),
    ("fea", "[0/90]_2s from x", (90, 0), "read otherwise"),  # turned to the page's count from y
    ("fea", "[0/90]_2s", (0, 90, 0, 90, 90, 0, 90, 0), "read the same"),  # put right by hand
    ("fea", "[+45/-45] skin", (45, -45), "read the same"),
    ("laminate", "[+45/-45] skin", (45, -45, -45, 45), "read otherwise"),
    ("fea", "[+45/-45]_2s", (45, -45), "no message kept"),  # the FEA page refused the plus sign
    ("fea", "100 mm long", (0, 90), "no message kept"),
])
def test_a_run_is_set_beside_its_message(page, message, run, expected):
    assert counting.outcome(tuple(float(a) for a in run), [message], page) == expected


def test_the_last_message_that_could_have_given_the_plies_settles_it():
    assert counting.outcome((0.0, 90.0), ["mesh 2 mm", "use [0/90]", "use [0/90]_2s"], "fea") == "read the same"
    assert counting.outcome((0.0, 90.0), ["use [0/90]_2s", "use [0/90]"], "fea") == "read otherwise"


@needs_test_database
def test_counts_alone_are_printed_and_nothing_is_changed(empty_runs, monkeypatch, capsys):
    engine = create_engine(TEST_URL)

    def version(project, n, why, plies, job, symmetric="no"):
        form = {f"ply_{i + 1}": str(a) for i, a in enumerate(plies)} | {"symmetric": symmetric}
        return ModelVersionRow(project_id=project, n=n, made_by="assistant", why=why, changes=[], content={"form": form, "plate": {}}, digest=f"{n:064d}",
                               job_id=job, created_at=NOW)

    def talk(identity, kind, said, email="secret@example.com"):
        entries = [{"id": str(i), "page": "x", "at": at.isoformat().replace("+00:00", "Z"), "role": "user", "said": [], "state": {"role": "user", "text": words}}
                   for i, (at, words) in enumerate(said)]
        return ConversationRow(id=identity, kind=kind, actor="studio", user_email=email, content={"entries": entries}, revision=1, writer="w",
                               created_at=NOW, updated_at=NOW)

    def run(layup, at, email="secret@example.com", status="solved"):
        return Run(actor="studio", endpoint="/v1/laminates/solve", status=status, inputs={"layup": layup}, inputs_sha256="0" * 64, engine_version="1", api_version="1",
                   response={} if status == "solved" else None, error=None if status == "solved" else "no", user_email=email, created_at=at)

    first, second, third = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    long = "SECRETPART " + "w" * 380 + " [0/90]_2s"
    with Session(engine) as session:
        session.add_all([ProjectRow(id=i, kind="fea", actor="studio", content={}, created_at=NOW, updated_at=NOW) for i in (first, second, third)])
        session.flush()
        session.add_all([
            version(first, 1, "SECRETPART [0/90]_2s", [0, 90], None), version(first, 2, "mesh 2 mm", [0, 90], "a"),  # the run is of a later version
            version(first, 3, "load 5 kN", [0, 90], "b"), version(first, 4, None, [0, 90, 0, 90], "c", "yes"),  # put right by hand
            version(second, 1, "[0/90]s", [0, 90], "d", "yes"), version(second, 2, "x", [], "e"),  # no plies: not counted
            version(third, 1, long[:390].rstrip() + "…", [0, 90], "f"),
            talk(third, "fea", [(NOW, long)]),
            talk(uuid.uuid4(), "laminate", [(NOW, "SECRETPART [45/-45] skin")]), talk(uuid.uuid4(), "laminate", [(NOW, "[0]4")], "other@example.com"),
            run([45, -45, -45, 45], NOW + dt.timedelta(minutes=1)), run([45, -45, -45, 45], NOW + dt.timedelta(minutes=9)),
            run([45, -45, -45, 45], NOW - dt.timedelta(days=1)),  # before the message
            run([45, -45, -45, 45], NOW + dt.timedelta(minutes=1), "other@example.com"),  # another person's
            run([0, 0, 0, 0], NOW + dt.timedelta(minutes=1), "other@example.com"), run([45, -45, -45, 45], NOW, status="rejected"),
        ])
        session.commit()

    def kept():
        with engine.connect() as connection:
            return [connection.execute(text(f"SELECT md5(string_agg(t::text, '' ORDER BY t::text)) FROM {table} t")).scalar_one()
                    for table in ("runs", "model_versions", "conversations", "projects")]

    before = kept()
    monkeypatch.setenv("DATABASE_URL_UNPOOLED", TEST_URL)
    try:
        assert counting.main() == 0
        printed = "".join(capsys.readouterr())
        assert kept() == before
        fea, laminate = printed.split("Laminate calculator")
        assert [int(line.split()[0]) for line in fea.splitlines()[1:]] == [3, 3, 0, 2, 0]
        assert [int(line.split()[0]) for line in laminate.splitlines()[1:]] == [2, 2, 0, 1, 2]
        assert not any(word in printed for word in ("SECRET", "secret", "[", "@", str(first)))

        # the transaction itself cannot write, and an error says its kind alone
        def writes(connection):
            connection.execute(text("DELETE FROM runs"))
        monkeypatch.setattr(counting, "count_fea", writes)
        assert counting.main() == 1
        assert "".join(capsys.readouterr()).strip() == "stopped, nothing was changed: InternalError"
        assert kept() == before
    finally:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM conversations"))
            connection.execute(text("DELETE FROM projects"))
        engine.dispose()
