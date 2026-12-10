"""The repair and bonded-joint knowledge entries (ADR-0217): every file of `library/repairs-joints/` is an entry of the agreed form
(`anisotropy.repair-joint.v1`), its fragment is the part of its example that states it, and its example is read by the real reader,
the repair's (`repair_from_dict`) or the joint's (`joint_from_dict`), and worked by hand, so a wrong field name, a missing value or a
repair our engines cannot state fails here, not in a customer's chat. An entry that names a solve (peel, the bond followed, the plies)
states what that solve needs. Words are ours: no program named, no benchmark's material, no class name."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from anisotropy_engine.joint import joint_from_dict, joint_report
from anisotropy_engine.repair.repair_file import bond_needs, ply_needs, repair_from_dict, repair_report, solve_needs

FOLDER = Path(__file__).resolve().parents[2] / "library" / "repairs-joints"
KINDS = {"repair", "joint", "damage", "adhesive", "check", "term"}
WORDS = ("name", "means", "carries", "mistake", "when", "check")
KEYS = {"schema", "id", "is", "states", "words", "example", "related", "instead", "source", *WORDS}
GAPS = "not-yet.json"  # what our descriptions cannot state yet, beside the entries
# what an entry's example must state beyond the hand calculation: the solve of the slice, the bond followed, the plies followed
NEEDS = {"peel-stress": solve_needs, "bond-lets-go": bond_needs, "adhesive-fracture-energy": bond_needs, "failure-modes": ply_needs}
# The minimum the field asked for (Erik 2026-12-10): the kinds of repair and of bonded joint, and the terms they are stated in.
ASKED = {"stepped-flush-repair", "scarf-repair", "external-doubler-patch", "ply-by-ply-replacement", "resin-filled-pocket",
         "single-lap-joint", "double-lap-joint", "stepped-lap-joint", "scarf-joint", "taper-ratio", "step-length", "overlap",
         "cover-ply", "bondline-thickness", "film-adhesive", "paste-adhesive", "cut-side"}
NEVER = re.compile(r"\b(?:Abaqus|Ansys|CalculiX|Claude|titanium|SE ?143)\b|benchmark|\bB0\d\b", re.IGNORECASE)


def entries() -> list[tuple[Path, dict]]:
    return [(path, json.loads(path.read_text(encoding="utf-8"))) for path in sorted(FOLDER.glob("*.json")) if path.name != GAPS]


def test_every_entry_is_of_the_agreed_form_names_entries_that_exist_and_covers_what_was_asked():
    found = entries()
    ids = {entry["id"] for _, entry in found}
    assert ASKED <= ids, sorted(ASKED - ids)
    assert {entry["is"] for _, entry in found} == KINDS
    for path, entry in found:
        assert set(entry) == KEYS, (path.name, sorted(set(entry) ^ KEYS))
        assert entry["schema"] == "anisotropy.repair-joint.v1" and entry["id"] == path.stem and entry["is"] in KINDS, path.name
        assert re.fullmatch(r"[a-z]+(?:-[a-z]+)*", entry["id"]), path.name
        for key in WORDS:
            assert isinstance(entry[key], str) and entry[key].strip() == entry[key] and len(entry[key]) >= (5 if key == "name" else 20), (path.name, key)
            assert not NEVER.search(entry[key]), (path.name, key)
        assert entry["words"] and all(isinstance(word, str) and word for word in entry["words"]), path.name
        assert entry["related"] and set(entry["related"]) <= ids - {entry["id"]}, (path.name, sorted(set(entry["related"]) - ids))
        assert entry["instead"] and all(set(other) == {"entry", "when"} and other["entry"] in ids - {entry["id"]} and other["when"]
                                        for other in entry["instead"]), path.name
        assert entry["source"]["by"] == "ours" and entry["source"]["licence"], path.name
        assert set(entry["example"]) == {"says", "setup"} and entry["example"]["says"], path.name
        assert not NEVER.search(entry["example"]["says"]), path.name


def test_what_cannot_be_stated_yet_is_listed_in_words_and_promised_by_no_entry():
    gaps = json.loads((FOLDER / GAPS).read_text(encoding="utf-8"))
    assert gaps["schema"] == "anisotropy.repair-joint-gaps.v1" and gaps["source"]["by"] == "ours" and gaps["gaps"]
    ids = {entry["id"] for _, entry in entries()}
    for gap in gaps["gaps"]:
        assert set(gap) == {"id", "name", "words", "says", "instead"} and gap["id"] not in ids, gap
        assert re.search(r"\bcannot\b|\bnot\b", gap["says"]) and not NEVER.search(gap["says"] + gap["instead"]), gap["id"]


@pytest.mark.parametrize("name", [path.stem for path, _ in entries()])
def test_each_example_is_read_by_the_real_reader_and_worked_by_hand_and_its_fragment_is_what_states_it(name):
    entry = json.loads((FOLDER / f"{name}.json").read_text(encoding="utf-8"))
    example = entry["example"]["setup"]
    assert entry["states"] and all(example[table] == value for table, value in entry["states"].items()), name  # the fragment is the example's
    if "adherends" in example:
        report = joint_report(joint_from_dict(example))
        answer = report["adhesives"][0]
        assert answer["at_load"]["peak_shear"]["value"] > 0 and answer["elastic_limit_load"] > 0, name
        return
    repair, load = repair_from_dict(example)
    report = repair_report(repair, example["units"], load)
    assert report["kind"] == example.get("kind", "flush") and report["lap"]["answer"]["peak_shear"]["value"] > 0, name
    if name in NEEDS:
        assert (solve_needs(repair, load) if NEEDS[name] is solve_needs else NEEDS[name](repair)) == [], name
