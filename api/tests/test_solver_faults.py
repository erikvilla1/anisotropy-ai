"""Solver faults (ADR-0222 amendment 4): a fault file is held strictly, a fault touches a job by what the job's model states, and a
job is pulled back by each fault its solve does not list as fixed. The flow through closing, the case's view and the find is in
`test_case_records.py`."""

import json
import re

import pytest

from anisotropy_api import solver_faults
from anisotropy_api.solver_faults import FaultRefused, checked, faults, features, touches, touching

GOOD = {"schema": solver_faults.SCHEMA, "id": "clamped-edge-free-to-turn", "found": "2026-12-11",
        "what": "A made-up fault: a clamped edge was left free to turn about its own line, so the part read too soft.",
        "touches": {"supports": ["clamped"], "analysis": ["static", "buckling"]}, "record": "ADR-0000 amendment 1"}
NOT_SAID = re.compile(r"benchmark|abaqus|ansys|\bB\d{2}\b", re.IGNORECASE)
MODEL = {"part_map": {"kind": {"is": "plate"}, "walls": []},
         "setup": {"supports": [{"id": "S1", "holds": "clamped"}, {"id": "S2", "holds": "held"}], "loads": [{"id": "L1", "is": "pressure"}]}}


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setattr(solver_faults, "FOLDER", tmp_path)
    solver_faults._read.cache_clear()
    yield tmp_path
    solver_faults._read.cache_clear()


def write(folder, fault: dict, name: str | None = None):
    (folder / f"{name or fault['id']}.json").write_text(json.dumps(fault), encoding="utf-8")
    solver_faults._read.cache_clear()


@pytest.mark.parametrize("change, says", [
    ({"extra": 1}, "nothing else"),
    ({"schema": "anisotropy.solver-fault.v2"}, "schema"),
    ({"id": "Clamped Edge"}, "id is lower-case words"),
    ({"id": "a" * 61}, "id is lower-case words"),
    ({"found": "last week"}, "YYYY-MM-DD"),
    ({"what": "Too short."}, "what is one line"),
    ({"what": "A fault said over\ntwo lines of words, which a page cannot show as one sentence."}, "what is one line"),
    ({"touches": {"load": ["pressure"]}}, "touches may narrow by"),  # a mistyped key is refused, never ignored
    ({"touches": {"loads": []}}, "leave the key out"),
    ({"touches": {"loads": ["pressure", "pressure"]}}, "each once"),
    ({"touches": ["pressure"]}, "touches may narrow by"),
    ({"record": " "}, "record names"),
])
def test_a_fault_file_is_held_strictly(change, says):
    with pytest.raises(FaultRefused, match=says):
        checked({**GOOD, **change}, "a.json")
    assert checked(dict(GOOD), "a.json") == GOOD
    with pytest.raises(FaultRefused, match="nothing else"):
        checked({key: value for key, value in GOOD.items() if key != "what"}, "a.json")


def test_a_folders_faults_are_read_by_id_and_a_file_is_named_for_its_fault(folder):
    assert solver_faults.faults() == () and solver_faults.fixed_here() == []  # an empty folder: no fault known, none fixed
    write(folder, GOOD)
    write(folder, {**GOOD, "id": "a-first-fault", "touches": {}})
    assert solver_faults.fixed_here() == ["a-first-fault", "clamped-edge-free-to-turn"]
    write(folder, GOOD, name="another-name")
    with pytest.raises(FaultRefused, match="a file is named for its fault"):
        solver_faults.faults()
    (folder / "another-name.json").write_text("{not json", encoding="utf-8")
    solver_faults._read.cache_clear()
    with pytest.raises(FaultRefused, match="not JSON"):
        solver_faults.faults()


def test_the_repositorys_own_faults_are_readable_and_its_folder_says_how_to_write_one():
    solver_faults._read.cache_clear()
    assert solver_faults.FOLDER.is_dir() and (solver_faults.FOLDER / "README.md").is_file()
    for fault in solver_faults.faults():  # every file held strictly (`_read` raises otherwise)
        assert fault["id"] in solver_faults.fixed_here()
        # `what` is read by a job's owner on their page: our own words about our own solver, and nothing of where a fault was found
        assert not NOT_SAID.search(fault["what"]), f"{fault['id']}: what names where the fault was found; say only what was wrong in our solver"
    assert NOT_SAID.search("The benchmark of the plate showed it") and NOT_SAID.search("Ansys gave another value") and NOT_SAID.search("found in B03")
    assert not NOT_SAID.search(GOOD["what"])


def test_a_fault_touches_a_job_by_what_its_model_states():
    of = features(MODEL)
    assert of == {"analysis": ["static"], "loads": ["pressure"], "supports": ["clamped", "held"], "part_kinds": ["plate"]}
    assert touches(GOOD, of)
    assert not touches({**GOOD, "touches": {"supports": ["pinned"]}}, of)
    assert not touches({**GOOD, "touches": {"supports": ["clamped"], "loads": ["acceleration"]}}, of)  # every key it narrows by must fit
    assert not touches({**GOOD, "touches": {"part_kinds": ["tube"]}}, of)
    assert not touches({**GOOD, "touches": {"analysis": ["buckling"]}}, of)
    assert touches({**GOOD, "touches": {}}, of)  # a fault that narrows by nothing touches every job
    assert touches({**GOOD, "touches": {"part_kinds": ["tube"]}}, None)  # a job that keeps no model is touched by every fault
    assert features(None) is None and features({"setup": None}) == {"analysis": ["static"], "loads": [], "supports": [], "part_kinds": []}
    # a support that moves its edges is also of the kind "moved" (amendment 10), so a fault of moved supports touches no other job
    pulled = {"setup": {"supports": [{"id": "S1", "holds": "clamped"}, {"id": "S2", "holds": "held", "moves_mm": [0.0, 1.5, 0.0]}]}}
    assert features(pulled)["supports"] == ["clamped", "held", "moved"] and touches({**GOOD, "touches": {"supports": ["moved"]}}, features(pulled))
    assert not touches({**GOOD, "touches": {"supports": ["moved"]}}, of)
    still = {"setup": {"supports": [{"id": "S1", "holds": "held", "moves_mm": [0.0, 0.0, 0.0]}, {"id": "S2", "holds": "pinned", "moves_mm": None}]}}
    assert features(still)["supports"] == ["held", "pinned"]


def test_the_fault_of_a_moved_support_touches_only_jobs_with_a_support_that_moves():
    """The repository's own file (ADR-0193 amendment 6): a job with no moved support was never affected, and stays remembered."""
    (fault,) = [f for f in faults() if f["id"] == "a-moved-support-left-a-shared-corner-behind"]
    plain = {"setup": {"supports": [{"id": "S1", "holds": "simply supported"}, {"id": "S2", "holds": "symmetry"}], "loads": [{"id": "L1", "is": "pressure"}]}}
    moved = {"setup": {"supports": [{"id": "S1", "holds": "symmetry"}, {"id": "S2", "holds": "held", "moves_mm": [2.0, 0.0, 0.0]}]}}
    assert not touches(fault, features(plain)) and touches(fault, features(moved))


def test_a_job_is_pulled_back_by_each_fault_its_solve_does_not_list_as_fixed(folder):
    write(folder, GOOD)
    write(folder, {**GOOD, "id": "pressure-turned-with-the-wall", "touches": {"loads": ["pressure"]}})
    write(folder, {**GOOD, "id": "tube-seam", "touches": {"part_kinds": ["tube"]}})
    of = features(MODEL)
    both = ["clamped-edge-free-to-turn", "pressure-turned-with-the-wall"]
    assert [f["fault"] for f in touching(of, [])] == both
    assert [f["fault"] for f in touching(of, None)] == both and [f["fault"] for f in touching(of, "all")] == both  # no list: none fixed
    assert [f["fault"] for f in touching(of, ["clamped-edge-free-to-turn"])] == ["pressure-turned-with-the-wall"]
    assert touching(of, [*both, "a-fault-this-build-does-not-know"]) == []
    assert touching(of, [])[0] == {"fault": "clamped-edge-free-to-turn", "found": "2026-12-11", "what": GOOD["what"], "record": "ADR-0000 amendment 1"}
    assert [f["fault"] for f in touching(None, [])] == [*both, "tube-seam"]
