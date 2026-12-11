"""The private airfoil store (ADR-0218 amendment 1): airfoils we may read but not republish are kept in the `airfoils` table, loaded from
the private repository all or nothing, proved when loaded and again when read, and found by name and by the one search beside the public
shelf, whose files are Public domain alone. The entries here are made up: the NACA 2412 outline our own formula draws, renamed, so no
publisher's coordinates are in this public repository."""

import copy
import datetime as dt
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text, update
from sqlalchemy.orm import Session

from anisotropy_api import airfoil_library, theory
from anisotropy_api.airfoil_library import AirfoilRefused, by_name, checked, points, shelf, stored
from anisotropy_api.main import app
from anisotropy_api.records import AirfoilRow, stored_airfoils, write_airfoils
from anisotropy_api.settings import DATABASE_VARIABLE, RECORDING_VARIABLE
from conftest import TEST_URL, needs_test_database

REPO = Path(__file__).resolve().parents[2]
NOW = dt.datetime(2026, 12, 10, 22, 0, tzinfo=dt.timezone.utc)


def sample(n: int = 1, *, word: str | None = None) -> dict:
    """A made-up entry of the store's form: NACA 2412's outline as our formula draws it, given by its points under a new name."""
    found = copy.deepcopy(next(e for e in shelf() if e["naca"] == "2412"))
    outline = points(found)
    found.update(id=f"sample-foil-{n}", name=f"Sample foil {n}", words=[f"sample foil {n}", f"samplefoil{n}", *([word] if word else [])],
                 family="other", naca=None, rights="Open publisher data",
                 points={side: [[round(x, 6), round(z, 6)] for x, z in outline[side]] for side in ("upper", "lower")},
                 means=f"Sample foil {n}: a made-up entry for the store's tests, 12 % thick.")
    found["source"] = {"report": "Made up for these tests from our own NACA 2412 formula", "table": f"sample{n}.dat",
                       "page": "https://example.org/sample", "ntrs": None, "drawn_by": None}
    return found


@pytest.fixture(autouse=True)
def fresh_store():
    """Every test starts with the store unread and the one search holding none of it, and leaves them so."""
    airfoil_library._store.update(at=-math.inf, digest=None, entries=())
    theory.hold_stored_airfoils(())
    yield
    airfoil_library._store.update(at=-math.inf, digest=None, entries=())
    theory.hold_stored_airfoils(())


# ------------------------------------------------------------------------------------------------------------- no database


def test_every_file_of_the_public_shelf_is_public_domain_and_any_other_is_refused_from_it(tmp_path, monkeypatch):
    assert {e["rights"] for e in shelf()} == {"Public domain"}
    (tmp_path / "sample-foil-1.json").write_text(json.dumps(sample()), encoding="utf-8")
    monkeypatch.setattr(airfoil_library, "SHELF", tmp_path)
    shelf.cache_clear()
    try:
        with pytest.raises(AirfoilRefused, match="holds Public domain airfoils alone"):
            shelf()
    finally:
        monkeypatch.undo()
        shelf.cache_clear()
    assert len(shelf()) == 12


def test_a_load_is_proved_whole_and_refused_whole_with_every_reason():
    assert [e["id"] for e in checked([sample(1), sample(2)], beside=shelf())] == ["sample-foil-1", "sample-foil-2"]
    bent = sample(3)
    bent["points"]["upper"][20][1] += 0.01
    twin = sample(4, word="sample foil 1")
    ours = sample(5)
    ours["id"] = "naca-2412"
    with pytest.raises(AirfoilRefused) as refused:
        checked([sample(1), bent, twin, ours], beside=shelf())
    said = str(refused.value)
    assert "'sample-foil-3'" in said and "kinks" in said
    assert "'sample-foil-4': answers to 'samplefoil1', as sample-foil-1 does" in said
    assert "'naca-2412'" in said
    with pytest.raises(AirfoilRefused, match="no airfoils were found"):
        airfoil_library.load(None, [], NOW)


def test_the_one_search_finds_a_stored_airfoil_by_its_name_and_never_shows_its_points():
    assert not [s for s, _ in theory.find("sample foil 1 airfoil", among=theory.shelf_sections()) if s.id == "airfoils:sample-foil-1"]
    theory.hold_stored_airfoils((sample(1, word="e387"),))
    found = [s for s, _ in theory.find("sample foil 1 airfoil", among=theory.shelf_sections())]
    assert found[0].id == "airfoils:sample-foil-1"
    shown = found[0].shown
    assert "held for our agents alone and never republished" in shown and "open publisher data" in shown
    assert "The store checks this entry when it is loaded and again when it is read" in shown
    assert str(sample()["points"]["upper"][5][1]) not in shown
    gap = next(s for s in theory.shelf_sections() if s.id == "airfoils:not-held")
    assert "and 1 more sections of the UIUC Airfoil Coordinates Database (1 other), each found by its name" in gap.text
    assert "e387" not in gap.also and "s1223" in gap.also  # a held name no longer finds the gap; one still not held does
    theory.hold_stored_airfoils(())
    gap = next(s for s in theory.shelf_sections() if s.id == "airfoils:not-held")
    assert "holds these airfoils alone" in gap.text and "e387" in gap.also


def test_a_stored_airfoil_is_found_by_its_name_alone_and_holding_the_store_moves_no_other_ranking():
    from reference_questions import entries
    asked = [entry["question"] for entry in entries()][::4]
    before = [[s.id for s, _ in theory.find(q, theory.shelf_sections(), limit=3)] for q in asked]
    theory.hold_stored_airfoils(tuple(sample(n, word=f"sf {n}0{n}") for n in range(1, 9)))
    assert [[s.id for s, _ in theory.find(q, theory.shelf_sections(), limit=3)] for q in asked] == before
    for question in ("a 12 % thick airfoil", "an airfoil outline for my rib", "a sample foil"):  # words every airfoil shares
        assert not [s for s, _ in theory.find(question, theory.shelf_sections(), limit=20) if s.id.startswith("airfoils:sample")]
    assert theory.find("can I use the SF 303 for my rib", theory.shelf_sections(), limit=1)[0][0].id == "airfoils:sample-foil-3"
    assert theory.find("sample foil 7 please", theory.shelf_sections(), limit=1)[0][0].id == "airfoils:sample-foil-7"


def test_without_a_database_the_store_is_empty_and_a_name_finds_the_public_shelf_alone():
    assert stored(None) == ()
    assert by_name("NACA 2412")["id"] == "naca-2412"
    assert by_name("Sample foil 1") is None


def test_the_loader_proves_a_folder_and_writes_nothing_with_check(tmp_path):
    for n in (1, 2):
        (tmp_path / f"sample-foil-{n}.json").write_text(json.dumps(sample(n)), encoding="utf-8")
    script = [sys.executable, str(REPO / "scripts" / "load-airfoils.py"), "--from", str(tmp_path), "--check"]
    done = subprocess.run(script, capture_output=True, text=True, cwd=REPO)
    assert done.returncode == 0 and done.stdout.strip() == "2 airfoil(s) read and proved; nothing written"
    (tmp_path / "sample-foil-3.json").write_text(json.dumps(sample(2)), encoding="utf-8")  # a file named for another id
    done = subprocess.run(script, capture_output=True, text=True, cwd=REPO)
    assert done.returncode == 1 and "nothing loaded: sample-foil-3.json does not hold the airfoil it is named for" in done.stderr


# ------------------------------------------------------------------------------------------------------------- the table


@pytest.fixture
def store(empty_runs):
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE airfoils"))
    return empty_runs


@needs_test_database
def test_a_load_adds_changes_keeps_and_removes_and_the_store_reads_back_proved(store):
    assert airfoil_library.load(store, [sample(1), sample(2)], NOW) == {"added": 2, "changed": 0, "same": 0, "removed": 0}
    assert [e["id"] for e in stored(store)] == ["sample-foil-1", "sample-foil-2"]
    assert by_name("samplefoil2", store)["name"] == "Sample foil 2" and by_name("Sample foil 2") is None
    changed = sample(1)
    changed["means"] = "Sample foil 1, said again."
    assert airfoil_library.load(store, [changed], NOW) == {"added": 0, "changed": 1, "same": 0, "removed": 1}
    assert airfoil_library.load(store, [changed], NOW) == {"added": 0, "changed": 0, "same": 1, "removed": 0}
    assert [e["means"] for e in stored(store)] == ["Sample foil 1, said again."]
    with pytest.raises(AirfoilRefused):
        airfoil_library.load(store, [changed, sample(3, word="sample foil 1")], NOW)
    assert [e["id"] for e in stored_airfoils(store)] == ["sample-foil-1"]  # a refused load wrote nothing


@needs_test_database
def test_a_stored_entry_that_no_longer_proves_is_left_out_when_read(store, capsys):
    write_airfoils(store, [sample(1), sample(2)], NOW)
    bent = sample(2)
    bent["points"]["lower"][30][1] += 0.05
    with Session(store) as session, session.begin():
        session.execute(update(AirfoilRow).where(AirfoilRow.id == "sample-foil-2").values(entry=bent, digest="changed by hand"))
    assert [e["id"] for e in stored(store)] == ["sample-foil-1"]
    assert "the airfoil store's 'sample-foil-2' is not served" in capsys.readouterr().out


@needs_test_database
def test_the_one_search_route_holds_the_store_as_it_is(store, monkeypatch):
    write_airfoils(store, [sample(7)], NOW)
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        answer = client.post("/v1/workspace/theory-sections", json={"question": "the sample foil 7 airfoil", "about": "all"})
    assert answer.status_code == 200
    assert answer.json()["sections"][0]["id"] == "airfoils:sample-foil-7"
