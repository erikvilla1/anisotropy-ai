"""The supports and loads library (`library/supports-loads/`, ADR-0216) held to the part setup it explains: every entry's example is a
made-up part drawn from its sizes (`drawn_part`), read by our own reader (`part_map`), and its supports, loads and pieces put on it with
a layup are checked by our own setup check (`part_setup.check_part_setup`), which must answer it ready. What an entry says a part's
setup states is part of its example, so a field, a kind or a freedom the setup does not take fails here, not in a customer's chat.
The gaps the library lists are kinds no setup takes. Nothing here is a benchmark or a practice problem."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from anisotropy_fea.drawn_part import draw_part, read_drawn_part
from anisotropy_fea.mesher import gmsh_available
from anisotropy_fea.part_map import read_part_map
from anisotropy_fea.part_setup import HOLDS, LOAD_KINDS, check_part_setup

LIBRARY = Path(__file__).resolve().parents[2] / "library" / "supports-loads"
ENTRIES = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(LIBRARY.glob("*.json")) if path.name != "not-yet.json"]
GAPS = json.loads((LIBRARY / "not-yet.json").read_text(encoding="utf-8"))
KINDS = {"support", "load", "support or load", "situation"}
KEYS = {"schema", "id", "is", "name", "means", "states", "words", "when", "instead", "example", "check", "mistake", "related", "source"}
OPTIONAL = {"holds", "findings"}
LAYUP = [{"material": "im7-8552", "angle_degrees": angle, "thickness_mm": 0.18288} for angle in (0, 45, -45, 90, 90, -45, 45, 0)]


@pytest.fixture(scope="module")
def maps(tmp_path_factory) -> dict[str, dict]:
    """Each distinct example part, drawn once and read back."""
    if gmsh_available() is None:
        pytest.skip("Gmsh is not available")
    folder = tmp_path_factory.mktemp("supports-loads")
    found: dict[str, dict] = {}
    for k, entry in enumerate(ENTRIES):
        key = json.dumps(entry["example"]["part"], sort_keys=True)
        if key not in found:
            path = draw_part(read_drawn_part(entry["example"]["part"]), folder / f"part-{k}.step")
            found[key] = read_part_map(path)
    return found


def test_every_entry_has_its_fields_and_names_only_entries_that_exist():
    ids = [entry["id"] for entry in ENTRIES]
    assert len(ids) == len(set(ids)) >= 19
    gap_ids = {gap["id"] for gap in GAPS["gaps"]}
    assert not gap_ids & set(ids), "a gap and an entry share an id"
    for entry, path in zip(ENTRIES, sorted(p for p in LIBRARY.glob("*.json") if p.name != "not-yet.json")):
        assert path.stem == entry["id"] and entry["schema"] == "anisotropy.support-load.v1"
        assert KEYS <= entry.keys() <= KEYS | OPTIONAL, f"{entry['id']}: {sorted(entry.keys() ^ KEYS)}"
        assert entry["is"] in KINDS and entry["words"] and entry["source"]["by"] == "ours"
        named = {e["entry"] for e in entry["instead"]} | set(entry["related"])
        assert named <= set(ids) and entry["id"] not in named, f"{entry['id']} names {sorted(named - set(ids))}"
        if entry["is"] == "support":
            assert entry.get("holds"), f"{entry['id']}: a support says what it holds"


def test_the_entries_cover_every_kind_of_support_and_load_the_setup_takes():
    supports = {s["holds"] for entry in ENTRIES for s in entry["example"]["setup"].get("supports", [])}
    loads = {load["is"] for entry in ENTRIES for load in entry["example"]["setup"].get("loads", [])}
    assert supports == set(HOLDS) and loads == set(LOAD_KINDS)
    assert any(s.get("moves_mm") for entry in ENTRIES for s in entry["example"]["setup"].get("supports", []))
    assert any(entry["example"]["setup"].get("pieces") for entry in ENTRIES)


@pytest.mark.parametrize("entry", ENTRIES, ids=lambda entry: entry["id"])
def test_each_example_is_a_setup_our_check_answers_ready_and_holds_what_the_entry_states(maps, entry):
    example = entry["example"]
    part_map = maps[json.dumps(example["part"], sort_keys=True)]
    setup = {"schema": "anisotropy.part-setup.v1",
             "regions": [{"id": "R1", "walls": [w["id"] for w in part_map["walls"]], "zero_degrees": [0, 1, 0], "plies": LAYUP}],
             "supports": [], "loads": [], **example["setup"]}
    checked = check_part_setup(part_map, setup)
    assert checked["state"] == "ready", f"{entry['id']}: {checked.get('problems')}"
    states = entry["states"]
    stated = states if "id" in states else None
    if stated is not None:  # one support or one load: the same kind, keys and fields as the example's own
        listed = setup["supports"] if "holds" in stated else setup["loads"]
        twin = next((item for item in listed if item.get("holds", item.get("is")) == stated.get("holds", stated.get("is"))
                     and item.keys() == stated.keys()), None)
        assert twin is not None, f"{entry['id']}: its example has no {stated.get('holds', stated.get('is'))} like the one it states"
    else:  # a situation's lists: each item is in the example as written
        for key, items in states.items():
            for item in items:
                assert item in setup[key], f"{entry['id']}: {item} is not in its example's {key}"


def test_no_gap_is_a_kind_the_setup_takes_and_none_is_promised_by_an_entry():
    names = {gap["id"] for gap in GAPS["gaps"]}
    assert names == {"hydrostatic-pressure", "thermal-load", "contact", "bolt-preload", "elastic-foundation", "area-support"}
    taken = {kind.replace(" ", "-") for kind in (*HOLDS, *LOAD_KINDS)}
    assert not names & taken
    for gap in GAPS["gaps"]:
        assert {"id", "name", "words", "says", "instead"} == gap.keys() and "cannot" in gap["says"]
