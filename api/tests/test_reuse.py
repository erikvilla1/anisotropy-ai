"""Identical solves made once (ADR-0234): what makes two solves identical, who waits for whom, what is kept and for how long, and that a
person sees their own job and nothing of anyone else's. The queue runs as in test_job_queue.py, with stand-ins for the two tools that count
the solves they make; fea/tests/test_kept_solve.py holds the run tool's own side against real solves."""

import copy
import datetime as dt
import json
import re
import sys
import time
import uuid

import pytest
from fastapi.testclient import TestClient

from anisotropy_api import access, coupon_jobs, reuse
from anisotropy_api.coupon_jobs import CouponJobs
from anisotropy_api.main import CouponJobOutput, app, job_recorder
from anisotropy_api.records import SolveHeld, claim_job, fetch_job, insert_job, update_job
from anisotropy_api.settings import AccessSettings, reuse_solves

from access_tokens import AUDIENCE, TEAM, key_for, token
from conftest import needs_test_database
from memory_store import MemoryStore

# a plate's form as the page sends it, with rows of every kind: identity, laminate, material, size, mesh, supports, loads and method
PLATE = {"form_version": 3, "input": "plate", "test": "plate", "filled_by": "workspace", "date": "2026-12-23", "notes": "mine", "units": "mm-MPa",
         "angles": [90, -45, 45, 0], "angles_from": "length", "symmetric": "yes", "ply_thickness": 0.125, "material_code": "M1", "E1": 140000.0,
         "E2": 10000.0, "G12": 5000.0, "nu12": 0.3, "G13": 5000.0, "G23": 3333.33333, "Xt": 1500.0, "length": 200.0, "width": 400.0,
         "element_size": 8.0, "mesh_nx": None, "criteria": "all", "nonlinear_geometry": False,
         "supports": [{"region": "Edge-Left", "dofs": [3]}, {"region": "Edge-Right", "dofs": [3]}], "loads": [{"region": "Face", "pressure": 0.00205}]}
PART = {"part_map": {"walls": [{"id": "W1", "faces": [1]}]}, "setup": {"plies": [0, 90], "load_n": 100.0}}

STAND_IN = r'''
"""The run tool with its two holds: it solves (one line in solves.txt), or answers from the kept solve it was handed."""
import argparse, json, os, pathlib, sys, time
parser = argparse.ArgumentParser()
parser.add_argument("source")
for option in ("--run-by", "--result", "--progress", "--gate", "--keep", "--kept"):
    parser.add_argument(option)
for flag in ("--replace", "--no-pdf", "--no-theory", "--every-test"):
    parser.add_argument(flag, action="store_true")
args = parser.parse_args()
base = pathlib.Path(__file__).parent
rows = json.loads(pathlib.Path(args.source).read_text(encoding="utf-8"))
gate, root = pathlib.Path(args.gate), pathlib.Path(os.environ["ANISOTROPY_COUPONS_ROOT"])

def hold(coupon):
    pathlib.Path(args.progress).write_text(json.dumps({"stage": "the input", "done": [], "stages": [], "coupon": coupon, "held": True, "attempt": None, "outputs": {}}))
    while not gate.is_file():
        time.sleep(0.01)
    word = gate.read_text()
    gate.unlink()
    if word != "go":
        sys.exit(1)

def end(**outcome):
    pathlib.Path(args.result).write_text(json.dumps({"coupon": None, "attempt": None, "outputs": {}, **outcome}))
    sys.exit(0)

hold(None)
run = root / "M1-PLT-L1" / "ours" / "runs" / "attempt-02_2026-12-23" / "run"
run.parent.parent.mkdir(parents=True, exist_ok=True)
hold("M1-PLT-L1")
run.mkdir(parents=True, exist_ok=True)
if args.kept:
    answer = json.loads((pathlib.Path(args.kept) / "fields.json").read_text())["answer"]
    (pathlib.Path(args.kept) / "used").touch()
else:
    with (base / "solves.txt").open("a") as made:
        made.write(rows["filled_by"] + "\n")
    while (base / "wait").exists():
        time.sleep(0.01)
    if (base / "fail").exists():
        (base / "fail").unlink()
        end(status="stopped", message="the solver stopped")
    answer = rows["loads"][0]["pressure"] * 1000
(run / "fields.json").write_text(json.dumps({"answer": answer}))
if args.keep and not (base / "keep-nothing").exists():
    pathlib.Path(args.keep).mkdir()
    (pathlib.Path(args.keep) / "fields.json").write_text(json.dumps({"answer": answer}))
    (pathlib.Path(args.keep) / "kept.json").write_text(json.dumps({"model": "a digest"}))
while (base / "drawings").exists():  # the drawings and the package, after the solve is left
    time.sleep(0.01)
if (base / "fail-late").exists():
    end(status="stopped", message="the drawings stopped")
end(status="done", message=f"answer {answer}", coupon="M1-PLT-L1", attempt=str(run.parent), outputs={"fields": str(run / "fields.json")})
'''

PART_STAND_IN = r'''
"""The part's solve, whose answer is the load it was given."""
import argparse, json, pathlib
parser = argparse.ArgumentParser()
parser.add_argument("request", type=pathlib.Path)
for option in ("--out", "--result", "--progress"):
    parser.add_argument(option, type=pathlib.Path)
args = parser.parse_args()
base = pathlib.Path(__file__).parent
with (base / "solves.txt").open("a") as made:
    made.write("part\n")
args.out.mkdir(parents=True, exist_ok=True)
(args.out / "part-result.json").write_text(json.dumps({"answer": json.loads(args.request.read_text())["setup"]["load_n"]}))
args.progress.write_text(json.dumps({"stage": None, "done": ["check", "solve"], "stages": ["check", "solve"], "outputs": {}, "coupon": None,
                                     "attempt": None, "timings": {"solve_s": 9.0}}))
args.result.write_text(json.dumps({"status": "done", "message": "Solved", "result": "Solved", "coupon": None, "attempt": None, "documents": None,
                                   "seconds": 9.0, "summary": {"walls": 1}, "repeatable": not (base / "not-repeatable").exists(),
                                   "outputs": {"part_result": str((args.out / "part-result.json").resolve())}}))
'''


@pytest.fixture
def site(tmp_path, monkeypatch, empty_runs):
    """The API's container with the switch on and ten solvers sharing one store and the test database, their tools the stand-ins."""
    monkeypatch.setattr(coupon_jobs, "REPO", tmp_path)
    monkeypatch.setattr(coupon_jobs, "HEARTBEAT_S", 0.2)
    (tmp_path / "plate.py").write_text(STAND_IN, encoding="utf-8")
    (tmp_path / "part.py").write_text(PART_STAND_IN, encoding="utf-8")
    store, recorder = MemoryStore(), job_recorder(app)

    def container(name, role):
        return CouponJobs([sys.executable, str(tmp_path / "plate.py")], recorder, tmp_path / name / "jobs", store=store, table=empty_runs,
                          local_root=tmp_path / name / "coupons", role=role, part=[sys.executable, str(tmp_path / "part.py")], reuse=True,
                          solve_fresh=frozenset({"founder@example.com"}))

    class Site:
        table, folder = empty_runs, tmp_path

    Site.store, Site.front, Site.solvers = store, container("api", "queue"), [container(f"solver-{n}", "solver") for n in range(10)]
    return Site


def plate(site, who: str | None, **changes) -> uuid.UUID:
    rows = {**PLATE, "filled_by": who or "nobody", **changes}
    return site.front.start("studio", {"values": "a digest"}, ["--run-by", "someone", "--no-pdf", "--every-test"], values=json.dumps(rows).encode(), user_email=who).id


def part(site, who: str, step: bytes = b"ISO-10303-21;", **changes) -> uuid.UUID:
    asked = {**PART, **changes}
    return site.front.start_part_solve("studio", {"kind": coupon_jobs.PART_SOLVE}, step, asked["part_map"], asked["setup"], user_email=who).id


def solves(site) -> list[str]:
    path = site.folder / "solves.txt"
    return path.read_text().split() if path.exists() else []


def run_all(site, ids) -> int:
    """The queue's consumers: each waiting job offered, in order, to a free solver, until every one has ended; how many offers were held."""
    waiting, held, deadline = list(ids), 0, time.monotonic() + 60
    while waiting or any(solver.busy() for solver in site.solvers):
        assert time.monotonic() < deadline, f"{len(waiting)} jobs still wait"
        for job_id in list(waiting):
            free = next((solver for solver in site.solvers if not solver.busy()), None)
            if free is None:
                break
            try:
                assert free.take(job_id) is not None
                waiting.remove(job_id)
            except SolveHeld:
                held += 1
        time.sleep(0.02)
    return held


def answers(site, ids, key="fields") -> list:
    """Each job's answer, from the file its own row says the store keeps."""
    rows = [fetch_job(site.table, job_id) for job_id in ids]
    assert [row.state for row in rows] == ["done"] * len(rows), [row.message for row in rows]
    return [json.loads(site.store.objects[row.stored[key]][0])["answer"] for row in rows]


def kept(site) -> dict[str, bytes]:
    return {key: held[0] for key, held in site.store.objects.items() if key.startswith("solves/")}


# --- what makes two solves identical ---------------------------------------------------------------------


def test_every_row_of_the_form_but_who_when_and_the_notes_makes_another_solve():
    def key(rows):
        return reuse.plate_key(json.dumps(rows).encode())

    first = key(PLATE)
    assert reuse.KEY.fullmatch(first) and all(key({**PLATE, row: "another"}) == first for row in ("filled_by", "date", "notes"))
    others = {"units": "in-psi", "angles": [90, -45, 45, 1], "angles_from": "width", "symmetric": "no", "criteria": "tsai_wu", "nonlinear_geometry": True,
              "input": "coupon", "material_code": "M2", "mesh_nx": 50, "form_version": 4, "loads": [{"region": "Face", "pressure": 0.00206}],
              "supports": [{"region": "Edge-Left", "dofs": [3]}, {"region": "Edge-Right", "dofs": [2, 3]}]}
    numbers = {row: value * 1.0000001 for row, value in PLATE.items() if isinstance(value, float)}
    assert {row for row in PLATE if row not in reuse.OWN_ROWS and row != "test"} == {*others, *numbers}, "every row is tried"
    keys = [key({**PLATE, row: value}) for row, value in {**others, **numbers}.items()]
    keys += [key({**PLATE, "a_row_of_a_later_form": 1}), key({row: value for row, value in PLATE.items() if row != "Xt"})]
    assert first not in keys and len(set(keys)) == len(keys)
    assert key({**PLATE, "test": "tension"}) is None and reuse.plate_key(b"no form") is None


def test_every_part_of_a_parts_request_and_its_file_makes_another_solve():
    request = {"step": "part.step", **PART, "element_size_mm": 4.0}
    first = reuse.part_key("part_solve", b"file", request)
    changed = [reuse.part_key("part_solve", b"filE", request), *(reuse.part_key("part_solve", b"file", {**request, **more}) for more in (
        {"mesh_study": True}, {"element_size_mm": 4.1}, {"sweep": {"what": "load", "values": [1, 2]}}))]
    for block, row in (("setup", "plies"), ("setup", "load_n"), ("part_map", "walls")):
        other = copy.deepcopy(request)
        other[block][row] = [0, 45]
        changed.append(reuse.part_key("part_solve", b"file", other))
    assert len({first, *changed}) == len(changed) + 1


def test_the_build_is_the_code_the_second_solver_and_the_settings(tmp_path):
    for name in ("fea/src/a.py", "fea/tools/b.py", "engine/src/data/units.json", "fea/uv.lock", "ccx"):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text("as it was")
    environ = {"ANISOTROPY_CCX": str(tmp_path / "ccx")}
    builds = [reuse.build_of(tmp_path, environ)]
    assert reuse.build_of(tmp_path, {**environ, "UNRELATED": "1"}) == builds[0]
    builds += [reuse.build_of(tmp_path, {**environ, setting: "7"}) for setting in reuse.SETTINGS if setting != "ANISOTROPY_CCX"]
    for name in ("fea/src/a.py", "engine/src/data/units.json", "fea/uv.lock", "ccx", "Dockerfile"):
        (tmp_path / name).write_text("changed")
        builds.append(reuse.build_of(tmp_path, environ))
    assert len(set(builds)) == len(builds)
    code = "".join(path.read_text(encoding="utf-8") for path in (reuse.ROOT / "fea" / "src").rglob("*.py"))
    assert set(re.findall(r"\bANISOTROPY_(?:CCX|FACTOR|SOLVER)[A-Z_]*\b", code)) == set(reuse.SETTINGS), "a setting the solvers read is part of the build"


def test_the_switch_is_off_unless_it_says_on():
    assert not reuse_solves({}) and [reuse_solves({"ANISOTROPY_REUSE_SOLVES": word}) for word in ("", "off", "on", " ON ")] == [False, False, True, True]
    with pytest.raises(RuntimeError):
        reuse_solves({"ANISOTROPY_REUSE_SOLVES": "yes"})


# --- the queue -------------------------------------------------------------------------------------------


@needs_test_database
def test_thirty_people_with_one_plate_make_one_solve_and_each_has_their_own_job(site):
    people = [f"person{n:02d}@example.com" for n in range(30)]
    ids = [plate(site, who) for who in people]
    assert run_all(site, ids) > 0, "the others waited while the first solved"
    assert solves(site) == [people[0]] and set(answers(site, ids)) == {PLATE["loads"][0]["pressure"] * 1000}
    rows = [fetch_job(site.table, job_id) for job_id in ids]
    assert [row.solve_reused for row in rows] == [False] + [True] * 29 and len({row.solve_key for row in rows}) == 1
    assert len({row.stored["fields"] for row in rows}) == 30 and not [row for row in rows if "solves/" in json.dumps(row.stored)]
    assert len(kept(site)) == 3 and not [who for who in people if who.encode() in b"".join(kept(site).values()) or who in "".join(kept(site))]


@needs_test_database
@pytest.mark.parametrize("ending", ["done", "stopped"])
def test_a_solve_is_taken_while_the_job_that_made_it_still_draws(site, ending):
    """ADR-0234 amendment 1: whoever waits takes the solve once it is made, and it stands whatever becomes of the first job's drawings."""
    (site.folder / "drawings").touch()
    first, second = plate(site, "a@example.com"), plate(site, "b@example.com")
    assert site.solvers[0].take(first) is not None
    deadline = time.monotonic() + 30
    while not reuse.is_kept(site.store, fetch_job(site.table, first).solve_key):
        assert time.monotonic() < deadline
        time.sleep(0.02)
    if ending == "stopped":
        (site.folder / "fail-late").touch()
    assert site.solvers[1].take(second) is not None and fetch_job(site.table, first).state == "running"
    (site.folder / "drawings").unlink()
    run_all(site, [])
    assert solves(site) == ["a@example.com"] and fetch_job(site.table, first).state == ending and fetch_job(site.table, second).solve_reused


def test_the_run_tool_and_the_api_name_a_whole_solve_alike():
    tool = (reuse.ROOT / "fea/src/anisotropy_fea/kept_solve.py").read_text(encoding="utf-8")
    assert f'MANIFEST = "{reuse.WHOLE}"' in tool and f'USED = "{reuse.USED}"' in tool


@needs_test_database
def test_a_plate_run_as_the_page_runs_it_is_filed_with_its_key(site, monkeypatch):
    """Through the route a person's run takes, with the options it adds: the key is on the row, so the solve is one that is reused."""
    monkeypatch.setattr(app.state, "coupon_jobs", site.front, raising=False)
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    client, ids = TestClient(app, headers={"X-Anisotropy-Actor": "test"}), []
    for who in ("a@example.com", "b@example.com", "founder@example.com"):
        filed = client.post("/v1/coupon-jobs", json={"values": PLATE, "run_by": "studio", "pdf": False}, headers={access.HEADER: token(email=who)})
        assert filed.status_code == 202, filed.text
        ids.append(uuid.UUID(filed.json()["job_id"]))
    rows = [fetch_job(site.table, job_id) for job_id in ids]
    assert rows[0].solve_key == rows[1].solve_key == reuse.plate_key(json.dumps(PLATE).encode()) and rows[2].solve_key is None
    run_all(site, ids[:2])
    assert len(solves(site)) == 1 and [fetch_job(site.table, job_id).solve_reused for job_id in ids[:2]] == [False, True]


@needs_test_database
def test_any_changed_input_is_solved_and_different_plates_run_at_once(site):
    ids = [plate(site, "a@example.com"), plate(site, "b@example.com", loads=[{"region": "Face", "pressure": 0.004}]), plate(site, "c@example.com", E1=140001.0)]
    assert run_all(site, ids) == 0
    assert sorted(solves(site)) == ["a@example.com", "b@example.com", "c@example.com"] and answers(site, ids) == answers(site, ids[:1]) + [4.0] + answers(site, ids[:1])


@needs_test_database
def test_when_the_first_solve_fails_the_next_in_line_solves_and_the_rest_take_that(site):
    (site.folder / "fail").touch()
    ids = [plate(site, f"p{n}@example.com") for n in range(4)]
    run_all(site, ids)
    assert [fetch_job(site.table, job_id).state for job_id in ids] == ["stopped", "done", "done", "done"] and len(solves(site)) == 2
    answers(site, ids[1:])


@needs_test_database
def test_identical_jobs_stop_taking_turns_when_waiting_is_of_no_use(site):
    """A solve that ended done with nothing kept of it: the rest are let go together, each solving for itself. The same after two failures
    within the hour, and not for one, for an older one or for a job no solver took up."""
    (site.folder / "keep-nothing").touch()
    ids = [plate(site, f"p{n}@example.com") for n in range(4)]
    run_all(site, ids)
    assert len(solves(site)) == 4 and len(answers(site, ids)) == 4
    key, now = "0" * 16 + "-" + "1" * 64, dt.datetime.now(dt.timezone.utc)

    def row(state, **fields):
        job_id = uuid.uuid4()
        insert_job(site.table, job_id=job_id, actor="studio", user_email=None, inputs={}, started_at=now, process="p", state=state, solve_key=key)
        update_job(site.table, job_id, state=state, **fields)
        return job_id

    row("running", claimed_at=now)
    row("stopped", claimed_at=now, finished_at=now)
    row("stopped", claimed_at=now, finished_at=now - dt.timedelta(hours=2))
    row("stopped", finished_at=now)
    waiting = row("queued")
    with pytest.raises(SolveHeld):
        claim_job(site.table, waiting, "q", now, key)
    assert fetch_job(site.table, waiting).state == "queued"
    row("refused", claimed_at=now, finished_at=now)
    assert claim_job(site.table, waiting, "q", now, key).state == "running"


@needs_test_database
def test_a_founder_a_job_with_no_sign_in_and_a_switch_that_is_off_always_solve_fresh(site):
    for who in ("a@example.com", "Founder@example.com", None):
        run_all(site, [plate(site, who)])
    site.front.reuse = False
    run_all(site, [plate(site, "b@example.com")])
    assert solves(site) == ["a@example.com", "Founder@example.com", "nobody", "b@example.com"]
    site.front.reuse = True
    for solver in site.solvers:
        solver.reuse = False
    last = plate(site, "c@example.com")
    run_all(site, [last])
    assert solves(site)[-1] == "c@example.com" and fetch_job(site.table, last).solve_key and not fetch_job(site.table, last).solve_reused


@needs_test_database
def test_a_solver_of_another_build_solves_for_itself_and_another_builds_solves_go(site, monkeypatch):
    run_all(site, [plate(site, "a@example.com")])
    old, waiting = list(kept(site)), plate(site, "b@example.com")
    monkeypatch.setattr(reuse, "build", lambda: "f" * 16)
    run_all(site, [waiting])
    assert len(solves(site)) == 2 and list(kept(site)) == old, "a job filed by another build leaves nothing"
    run_all(site, [plate(site, "c@example.com"), plate(site, "d@example.com")])
    assert solves(site)[2:] == ["c@example.com"]
    assert kept(site) and all(key.startswith("solves/" + "f" * 16 + "/") for key in kept(site))


@needs_test_database
def test_a_kept_solve_that_cannot_be_read_whole_is_solved_again(site):
    run_all(site, [plate(site, "a@example.com")])
    del site.store.objects[next(key for key in kept(site) if key.endswith("fields.json"))]
    second = plate(site, "b@example.com")
    run_all(site, [second])
    assert solves(site) == ["a@example.com", "b@example.com"] and len(answers(site, [second])) == 1


def test_a_solve_is_kept_for_a_week_and_found_only_whole(tmp_path):
    store, day = MemoryStore(), dt.date(2026, 12, 23)
    first, second = ("a" * 16 + "-" + digit * 64 for digit in "12")
    (tmp_path / "solve").mkdir()
    (tmp_path / "solve" / "x.json").write_text("{}")
    reuse.keep(store, first, tmp_path / "solve", day)
    assert reuse.is_kept(store, first) and not reuse.is_kept(store, second)
    reuse.keep(store, second, tmp_path / "solve", day + dt.timedelta(days=reuse.KEPT_DAYS))
    assert reuse.is_kept(store, first) and reuse.is_kept(store, second)
    reuse.keep(store, second, tmp_path / "solve", day + dt.timedelta(days=reuse.KEPT_DAYS + 1))
    assert not [key for key in store.objects if "1" * 64 in key], "the first is a day too old, its files gone with it"
    assert reuse.fetch(store, second, tmp_path / "back") and (tmp_path / "back" / "x.json").read_text() == "{}"
    for key in [key for key in store.objects if "/kept-" in key]:
        store.delete(key)
    assert not reuse.is_kept(store, second) and not reuse.fetch(store, second, tmp_path / "half") and not (tmp_path / "half").exists()


@needs_test_database
def test_identical_parts_are_solved_once_and_filed_under_each_persons_job(site):
    ids = [part(site, f"p{n}@example.com") for n in range(5)]
    run_all(site, ids)
    assert solves(site) == ["part"] and answers(site, ids, "part_result") == [100.0] * 5
    rows = [fetch_job(site.table, job_id) for job_id in ids]
    assert all(str(row.id) in row.stored["part_result"] for row in rows) and {row.message for row in rows} == {"Solved"}
    assert [row.solve_reused for row in rows] == [False, True, True, True, True] and {tuple(row.stages_done) for row in rows} == {("check", "solve")}
    held = b"".join(kept(site).values())
    assert held and not [said for said in (str(ids[0]), str(site.folder), "example.com") if said.encode() in held]
    other = [part(site, "q@example.com", step=b"ISO-10303-21; another"), part(site, "r@example.com", setup={**PART["setup"], "load_n": 101.0})]
    run_all(site, other)
    assert len(solves(site)) == 3 and answers(site, other, "part_result") == [100.0, 101.0]


@needs_test_database
def test_a_part_whose_check_was_cut_short_is_not_kept(site):
    (site.folder / "not-repeatable").touch()
    run_all(site, [part(site, "a@example.com"), part(site, "b@example.com")])
    assert len(solves(site)) == 2 and not kept(site)


@needs_test_database
def test_a_solver_answers_425_for_a_job_whose_solve_runs_elsewhere_and_stays_free(site, monkeypatch):
    (site.folder / "wait").touch()
    first, second = plate(site, "a@example.com"), plate(site, "b@example.com")
    assert site.solvers[0].take(first) is not None
    monkeypatch.setattr(app.state, "coupon_jobs", site.solvers[1], raising=False)
    client = TestClient(app, headers={"X-Anisotropy-Actor": "test"})
    assert client.post(f"/v1/solver/jobs/{second}").status_code == 425
    assert fetch_job(site.table, second).state == "queued" and not site.solvers[1].busy()
    (site.folder / "wait").unlink()
    deadline = time.monotonic() + 30
    while fetch_job(site.table, first).state != "done":
        assert time.monotonic() < deadline
        time.sleep(0.02)
    assert client.post(f"/v1/solver/jobs/{second}").status_code == 202
    run_all(site, [])
    assert len(solves(site)) == 1


@needs_test_database
def test_no_answer_of_the_api_says_a_solve_was_reused_or_names_the_other_job(site):
    first, second = plate(site, "a@example.com"), plate(site, "b@example.com")
    run_all(site, [first, second])
    ours, theirs = (CouponJobOutput.of(site.front.get(job_id)).model_dump() for job_id in (second, first))
    said = json.dumps(ours, default=str)
    assert "a@example.com" not in said and str(first) not in said
    assert not [word for word in ("solve_key", "solve_reused", "reuse", "kept", "identical", "solves/") if word in said]
    assert set(ours["timings"]) == set(theirs["timings"]), "nor by a stage or a time the other does not have"


@needs_test_database
def test_people_who_share_a_solve_open_their_own_job_and_not_each_others(site, monkeypatch):
    people = ["a@example.com", "b@example.com"]
    ids = [plate(site, who) for who in people]
    run_all(site, ids)
    assert len(solves(site)) == 1
    monkeypatch.setattr(app.state, "coupon_jobs", site.front, raising=False)
    monkeypatch.setattr(app.state, "access_verifier", access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for), raising=False)
    client = TestClient(app, headers={"X-Anisotropy-Actor": "test"}, follow_redirects=False)  # a file's answer is a link to the store
    for who in people:
        for job_id, owner in zip(ids, people, strict=True):
            for path, given in ((f"/v1/coupon-jobs/{job_id}", 200), (f"/v1/coupon-jobs/{job_id}/files/fields", 307)):
                answer = client.get(path, headers={access.HEADER: token(email=who)})
                assert answer.status_code == (given if who == owner else 404), f"{who} asks for {owner}'s {path}"
