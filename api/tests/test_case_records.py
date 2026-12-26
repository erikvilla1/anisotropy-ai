"""The gate on what is remembered (ADR-0222): a model project is a job, open until an engineer named to do so closes it as verified; only
a closed job is ever found as memory, for its owner alone; an agent can never close one; a closed job says who closed it, when, on which
solve and by which versions; it can be closed only as it was solved; and it can be withdrawn, after which it is found no more."""

import base64
import copy
import datetime as dt
import hashlib
import json
import uuid

import pytest
from alembic import command
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from anisotropy_api import access, case_records, design_find, design_library, past_jobs, solver_faults, tool_list
from anisotropy_api.main import PROJECT_CASE, _part_solve_record, app
from anisotropy_api.records import (AgentPlanRow, AgentReportRow, AgentRequestRow, CaseRow, DesignResultRow, DesignRow, ProjectRow, agents_of_project,
                                    fetch_owners_design, insert_job, owners_designs, record_run, update_job)
from anisotropy_api.settings import (ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, FOUNDER_EMAILS_VARIABLE,
                                     RECORDING_VARIABLE, REVIEWER_EMAILS_VARIABLE, AccessSettings)
from anisotropy_api.storage import FolderStore

from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, service_token, token
from closed_cases import closed_case
from conftest import TEST_URL, alembic_config, needs_test_database
from test_design_keep import PART_MAP, SETUP, SOLVED

NOW = dt.datetime(2026, 12, 11, 3, 0, tzinfo=dt.timezone.utc)
FOUNDER = "founder@example.com"
REVIEWER = "reviewer@example.com"  # one of the team's engineers, named to close a job (ANISOTROPY_REVIEWER_EMAILS)
STEP = b"ISO-10303-21;\nHEADER;\nENDSEC;\nEND-ISO-10303-21;\n"
OTHER_STEP = STEP + b"/* drawn again */\n"
# a solve's answer as the solver prints it (`anisotropy.part-result.v1`): two walls, the second the lower; a displacement check that
# did not settle
ANSWER = {"schema": "anisotropy.part-result.v1", "state": "solved",
          "mesh": {"elements": 1200, "nodes": 3700, "element_size_mm": 5.0, "element": "S8R"},
          "displacement": {"largest_mm": 1.2345, "at_mm": [75.0, 300.0, 0.0], "wall": "W1", "vector_mm": [0.0, 0.0, -1.2345]},
          "walls": [{"id": "W1", "name": "Web", "lowest_strength_ratio": 2.3456, "ply": 3, "angle_degrees": 0.0, "at_mm": [10.0, 0.0, 0.0],
                     "criterion": "max_stress", "mode": "longitudinal tension", "region": "R1"},
                    {"id": "W2", "name": "Flange", "lowest_strength_ratio": 1.8765, "ply": 1, "angle_degrees": 45.0, "at_mm": [0.0, 12.5, 0.0],
                     "criterion": "max_stress", "mode": "in-plane shear", "region": "R1"}],
          "supports": [{"id": "S1", "holds": "clamped", "force_N": [0.0, 0.0, 100.0], "moment_N_mm": [0.0, 0.0, 0.0], "about_mm": [0.0, 0.0, 0.0]}],
          "loads": [], "checks": [{"name": "equilibrium", "passed": True, "says": "the supports' reactions balance the applied loads"},
                                  {"name": "displacement", "passed": False, "says": "the displacement had not settled on the finest mesh"}],
          "solver": {"name": "CalculiX", "version": "2.21", "seconds": 3.2}, "seconds": 5.0}


def signed(email: str = FOUNDER) -> dict:
    return {access.HEADER: token(email=email)}


@pytest.fixture
def hosted(empty_runs, monkeypatch, tmp_path):
    """The API behind Cloudflare Access with run records on and one founder named; each request carries its own token."""
    with empty_runs.begin() as connection:
        connection.execute(text("TRUNCATE designs CASCADE"))
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    monkeypatch.setenv(FOUNDER_EMAILS_VARIABLE, FOUNDER)
    monkeypatch.setenv(REVIEWER_EMAILS_VARIABLE, REVIEWER)
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser"}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        monkeypatch.setattr(app.state.uploads, "store", FolderStore(tmp_path / "kept"))
        monkeypatch.setattr(app.state.coupon_jobs, "store", FolderStore(tmp_path / "answers"))  # where a solve read from its row finds its answer
        yield client, empty_runs


def a_solve(engine, *, email: str | None = FOUNDER, actor: str = "browser", step: bytes = STEP, state: str = "done", receipt: bool = True,
            kind: str = "part_solve", answer: dict | None = ANSWER, faults_fixed: list | str | None = "today") -> str:
    """A part's solve as its row and its run record stand once it has ended, its answer in the store as the solver left it (none
    with `answer` None): the job's id. `faults_fixed` is the list of solver faults its build had fixed, as its run record keeps it:
    every one of the repository's by default, a solve of today's build; with None the solve is older than those lists."""
    if faults_fixed == "today":
        faults_fixed = solver_faults.fixed_here()
    job_id = uuid.uuid4()
    inputs = {"kind": kind, "bytes": len(step), "sha256": hashlib.sha256(step).hexdigest(), "setup_sha256": "1" * 64, "walls": 1, "regions": 0}
    insert_job(engine, job_id=job_id, actor=actor, user_email=email, inputs=inputs, started_at=NOW, process="test")
    run_id = record_run(engine, actor=actor, endpoint="/v1/part-solves", inputs=inputs, engine_version="0.1.0", api_version="0.1.0",
                        git_commit="a" * 40, user_email=email,
                        response={"state": "done", **({} if faults_fixed is None else {"faults_fixed": faults_fixed})}) if receipt else None
    update_job(engine, job_id, state=state, finished_at=NOW + dt.timedelta(minutes=2), run_id=run_id)
    if answer is not None:
        key = f"jobs/{job_id}/part-result.json"
        kept = app.state.coupon_jobs.store.path(key)
        kept.parent.mkdir(parents=True, exist_ok=True)
        kept.write_text(json.dumps(answer), encoding="utf-8")
        update_job(engine, job_id, outputs={"part_result": "part-result.json"}, stored={"part_result": key})
    return str(job_id)


def put(client, pid, model, *, headers, name="Web plate"):
    return client.put(f"/v1/projects/{pid}", json={"kind": "model", "name": name, "content": {"model": model}}, headers=headers)


def a_solved_model(client, engine, *, email: str = FOUNDER, step: bytes = STEP, name: str = "Web plate", **solve) -> tuple[uuid.UUID, str]:
    """A model project of `email`'s with its part's file kept and a done solve of that file named: (the project, the solve's job)."""
    pid, headers = uuid.uuid4(), signed(email)
    assert put(client, pid, {**SOLVED, "solve": None}, headers=headers, name=name).status_code == 201
    kept = client.put(f"/v1/projects/{pid}/part-file", json={"file_base64": base64.b64encode(step).decode(), "name": "web.step"}, headers=headers)
    assert kept.status_code == 200, kept.text
    job = a_solve(engine, email=email, step=step, **solve)
    assert put(client, pid, {**SOLVED, "solve": {"job": job, "setup": SETUP}}, headers=headers, name=name).status_code == 200
    return pid, job


def case(client, pid, headers=None):
    return client.get(f"/v1/projects/{pid}/case", headers=headers or signed())


def close(client, pid, headers=None):
    return client.post(f"/v1/projects/{pid}/case/close", headers=headers or signed())


def yours(engine, email=FOUNDER) -> list[str]:
    return [d["design"] for d in design_find.find_designs(part_map=PART_MAP, engine=engine, actor="browser", user_email=email, limit=8) if d["yours"]]


# ----------------------------------------------------------------------------------------------------- gate 1: only closed jobs enter


@needs_test_database
def test_a_solved_model_is_on_no_shelf_and_is_never_found_until_its_job_is_closed(hosted):
    client, engine = hosted
    pid, job = a_solved_model(client, engine)
    opened = case(client, pid).json()
    assert opened["status"] == "open" and opened["ready"] is True and opened["not_ready"] is None and opened["may_close"] is True
    assert opened["closed_by"] is None and opened["remembered"] is False and opened["changed_since"] is None
    # saved with a done solve, and saved again: nothing is kept (ADR-0214 amendment 1's keep-on-save is gone)
    assert put(client, pid, {**SOLVED, "solve": {"job": job, "setup": SETUP}}, headers=signed()).status_code == 200
    with Session(engine) as session:
        assert session.scalars(select(DesignRow).where(DesignRow.source == "customer-job")).all() == []
    assert client.get(f"/v1/designs/{pid}", headers=signed()).status_code == 404
    assert str(pid) not in [d["id"] for d in client.get("/v1/designs", headers=signed()).json()]
    assert yours(engine) == []


@needs_test_database
def test_a_closed_job_is_found_by_its_owner_alone_and_says_who_closed_it_on_which_solve_and_by_which_versions(hosted):
    client, engine = hosted
    pid, job = a_solved_model(client, engine)
    closed = close(client, pid)
    assert closed.status_code == 200, closed.text
    body = closed.json()
    assert body["status"] == "closed" and body["closed_by"] == FOUNDER and body["job"] == job and body["remembered"] is True
    assert body["design_kept"] is True
    assert body["changed_since"] is False and body["withdrawn_at"] is None
    assert body["solver"] == {"engine_version": "0.1.0", "api_version": "0.1.0", "git_commit": "a" * 40, "run": body["solver"]["run"],
                              "solved_at": (NOW + dt.timedelta(minutes=2)).isoformat(), "faults_fixed": solver_faults.fixed_here()}
    assert body["pulled_back"] == []
    assert body["agents"] == {"orchestrator": [], "planners": {}, "agents": {}, "models": []}  # set up by hand: no agent took part
    assert case(client, pid).json() == body
    mine = client.get(f"/v1/designs/{pid}", headers=signed()).json()
    assert mine["yours"] is True and mine["source"] == "customer-job" and mine["kind"] == "plate" and mine["has_step"] is True
    assert yours(engine) == [str(pid)]
    with Session(engine) as session:
        row, design = session.get(CaseRow, pid), session.get(DesignRow, str(pid))
        assert row.user_email == FOUNDER and row.actor == "browser" and len(row.model_sha256) == 64
        assert [(event["did"], event["by"], event["job"]) for event in row.history] == [("closed", FOUNDER, job)]
        assert design.project_id == pid and design.consent_shared is False and design.consent_at is None
    # gate 6: a customer's memory is theirs alone; another sign-in reads none of it, by any door
    stranger = signed(EMAIL)
    assert client.get(f"/v1/designs/{pid}", headers=stranger).status_code == 404
    assert str(pid) not in [d["id"] for d in client.get("/v1/designs", headers=stranger).json()]
    assert case(client, pid, stranger).status_code == 404 and close(client, pid, stranger).status_code == 404
    assert client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": "not mine"}, headers=stranger).status_code == 404
    assert yours(engine, EMAIL) == [] and yours(engine, None) == []
    found = client.post("/v1/designs/find", json={"part_map": PART_MAP, "limit": 8}, headers=stranger).json()["designs"]
    assert all(not d["yours"] and d["design"] != str(pid) for d in found)


@needs_test_database
def test_only_an_engineer_named_to_close_closes_a_job_and_only_their_own(hosted):
    client, engine = hosted
    theirs, _ = a_solved_model(client, engine, email=EMAIL)  # a customer's own solved model
    refused = close(client, theirs, signed(EMAIL))
    assert refused.status_code == 403 and "reviewing engineer" in refused.json()["detail"]
    assert case(client, theirs, signed(EMAIL)).json()["may_close"] is False
    assert close(client, theirs).status_code == 404  # a founder does not reach a customer's project, so closes none of theirs
    assert close(client, theirs, signed(" Founder@Example.COM ".strip())).status_code == 404
    # one of the team's reviewing engineers closes their own job, as a founder does, and it is theirs alone
    reviewed, _ = a_solved_model(client, engine, email=REVIEWER)
    by_reviewer = close(client, reviewed, signed(REVIEWER))
    assert by_reviewer.status_code == 200 and by_reviewer.json()["closed_by"] == REVIEWER and by_reviewer.json()["may_close"] is True
    assert yours(engine, REVIEWER) == [str(reviewed)] and yours(engine) == [] and yours(engine, EMAIL) == []
    # a machine's token carries no email: it is nobody's sign-in, and closes nothing, its own project included
    machine = {access.HEADER: service_token()}
    own = uuid.uuid4()
    assert put(client, own, SOLVED, headers=machine).status_code == 201
    assert close(client, own, machine).status_code == 403
    with Session(engine) as session:
        assert [row.project_id for row in session.scalars(select(CaseRow))] == [reviewed]
        assert [row.id for row in session.scalars(select(DesignRow).where(DesignRow.source == "customer-job"))] == [str(reviewed)]


@needs_test_database
def test_with_no_sign_in_in_front_of_the_api_nobody_closes_a_job(empty_runs, monkeypatch):
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    with TestClient(app, headers={"X-Anisotropy-Actor": "studio"}) as client:
        pid = uuid.uuid4()
        assert put(client, pid, SOLVED, headers={}).status_code == 201
        assert client.get(f"/v1/projects/{pid}/case").json()["may_close"] is False
        assert client.post(f"/v1/projects/{pid}/case/close").status_code == 403


def test_closing_and_withdrawing_are_no_tools_so_no_agent_reaches_them():
    """Gate 1's other half: an agent acts only through the one tool list (ADR-0183), so a route no tool names is one no agent calls."""
    routes = {route.path for route in app.routes if getattr(route, "path", "").startswith(PROJECT_CASE)}
    assert routes == {PROJECT_CASE, PROJECT_CASE + "/close", PROJECT_CASE + "/withdraw"}
    for tool in tool_list.every():
        assert tool.route is None or not (tool.route.path.endswith("/case") or "/case/" in tool.route.path), tool.id
    listed = tool_list.render()
    assert "/case/close" not in listed and "/case/withdraw" not in listed


# ----------------------------------------------------------------------------------------------------- a job is closed only as it was solved


@needs_test_database
def test_a_job_is_closed_only_on_a_finished_solve_of_its_owner_of_the_setup_and_the_part_it_holds_now(hosted):
    client, engine = hosted
    headers = signed()

    def refused(pid) -> str:
        answer = close(client, pid)
        assert answer.status_code == 422, answer.text
        assert case(client, pid).json()["not_ready"] == answer.json()["detail"] and case(client, pid).json()["ready"] is False
        return answer.json()["detail"]

    pid, job = a_solved_model(client, engine)
    solved = {**SOLVED, "solve": {"job": job, "setup": SETUP}}
    assert put(client, pid, {**solved, "solve": None}, headers=headers).status_code == 200
    assert refused(pid) == case_records.NO_SOLVE
    moved = copy.deepcopy(SETUP)
    moved["supports"][0]["holds"] = "pinned"
    assert put(client, pid, {**solved, "setup": moved}, headers=headers).status_code == 200  # the setup changed after its solve
    assert refused(pid) == case_records.SETUP_CHANGED
    assert put(client, pid, solved, headers=headers).status_code == 200
    again = client.put(f"/v1/projects/{pid}/part-file", json={"file_base64": base64.b64encode(OTHER_STEP).decode()}, headers=headers)
    assert again.status_code == 200  # the part drawn again on the same project: the earlier solve is of another part
    assert refused(pid) == case_records.PART_CHANGED

    for words, solve in ((case_records.NOT_A_SOLVE, {"state": "stopped"}), (case_records.NOT_A_SOLVE, {"kind": "part_design"}),
                         (case_records.NO_RECEIPT, {"receipt": False})):
        other, _ = a_solved_model(client, engine, **solve)
        assert refused(other) == words
    other, _ = a_solved_model(client, engine)
    for named in (a_solve(engine, email=EMAIL), str(uuid.uuid4()), "not a job"):  # someone else's solve, none, and no id at all
        assert put(client, other, {**SOLVED, "solve": {"job": named, "setup": SETUP}}, headers=headers).status_code == 200
        assert refused(other) == case_records.NOT_A_SOLVE
    nofile = uuid.uuid4()
    assert put(client, nofile, {**SOLVED, "solve": {"job": a_solve(engine), "setup": SETUP}}, headers=headers).status_code == 201
    assert refused(nofile) == case_records.NO_FILE
    coupon = uuid.uuid4()  # a project of another kind is no job that can be closed yet
    with Session(engine) as session:
        session.add(ProjectRow(id=coupon, kind="laminate", name="x", actor="browser", user_email=FOUNDER, content={}, created_at=NOW, updated_at=NOW))
        session.commit()
    assert refused(coupon) == case_records.NOT_A_MODEL
    with Session(engine) as session:
        assert session.scalars(select(CaseRow)).all() == []


@needs_test_database
def test_a_closed_job_stays_as_it_was_closed_when_its_model_changes_and_closing_again_records_it_as_it_stands(hosted):
    client, engine = hosted
    headers = signed()
    pid, job = a_solved_model(client, engine)
    assert close(client, pid).status_code == 200
    first = client.get(f"/v1/designs/{pid}", headers=headers).json()
    moved = copy.deepcopy(SETUP)
    moved["supports"][0]["holds"] = "pinned"
    assert put(client, pid, {**SOLVED, "setup": moved, "solve": {"job": job, "setup": SETUP}}, headers=headers, name="Floor web plate").status_code == 200
    after = case(client, pid).json()
    assert after["status"] == "closed" and after["changed_since"] is True and after["ready"] is False
    assert client.get(f"/v1/designs/{pid}", headers=headers).json() == first  # what is remembered is what was verified
    assert close(client, pid).status_code == 422  # not on an answer of another setup
    job2 = a_solve(engine)
    assert put(client, pid, {**SOLVED, "setup": moved, "solve": {"job": job2, "setup": moved}}, headers=headers, name="Floor web plate").status_code == 200
    again = close(client, pid).json()
    assert again["status"] == "closed" and again["job"] == job2 and again["changed_since"] is False
    assert client.get(f"/v1/designs/{pid}", headers=headers).json()["name"] == "Floor web plate"
    with Session(engine) as session:
        assert [event["job"] for event in session.get(CaseRow, pid).history] == [job, job2]
        assert len(session.scalars(select(DesignRow).where(DesignRow.project_id == pid)).all()) == 1


@needs_test_database
def test_a_withdrawn_job_is_found_no_more_keeps_who_and_why_and_can_be_closed_again(hosted):
    client, engine = hosted
    pid, job = a_solved_model(client, engine)
    assert client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": "nothing to withdraw yet"}, headers=signed()).status_code == 409
    assert close(client, pid).status_code == 200 and yours(engine) == [str(pid)]
    assert client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": "   "}, headers=signed()).status_code == 422
    gone = client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": " The test coupon broke lower than this answer. "}, headers=signed())
    assert gone.status_code == 200, gone.text
    body = gone.json()
    assert body["status"] == "withdrawn" and body["withdrawn_by"] == FOUNDER and body["withdrawn_why"] == "The test coupon broke lower than this answer."
    assert body["closed_by"] == FOUNDER and body["remembered"] is False and body["ready"] is True
    assert yours(engine) == [] and client.get(f"/v1/designs/{pid}", headers=signed()).status_code == 404
    with Session(engine) as session:
        assert session.get(DesignRow, str(pid)) is None
    assert client.get(f"/v1/projects/{pid}", headers=signed()).status_code == 200  # the project itself is untouched
    assert client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": "twice"}, headers=signed()).status_code == 409
    back = close(client, pid).json()
    assert back["status"] == "closed" and back["withdrawn_at"] is None and back["withdrawn_why"] is None and yours(engine) == [str(pid)]
    with Session(engine) as session:
        assert [event["did"] for event in session.get(CaseRow, pid).history] == ["closed", "withdrawn", "closed"]


@needs_test_database
def test_a_closed_job_goes_with_its_project(hosted):
    client, engine = hosted
    pid, _ = a_solved_model(client, engine)
    assert close(client, pid).status_code == 200
    assert client.delete(f"/v1/projects/{pid}", headers=signed()).status_code == 204
    with Session(engine) as session:
        assert session.get(CaseRow, pid) is None and session.get(DesignRow, str(pid)) is None
    assert yours(engine) == []


@needs_test_database
def test_a_part_our_reader_does_not_name_is_closed_with_no_design_on_the_shelf(hosted):
    client, engine = hosted
    pid, job = a_solved_model(client, engine)
    assert close(client, pid).json()["remembered"] is True
    unnamed = {**SOLVED, "part_map": {**PART_MAP, "kind": {"is": "spaceship"}}, "solve": {"job": job, "setup": SETUP}}
    assert put(client, pid, unnamed, headers=signed()).status_code == 200
    closed = close(client, pid).json()
    assert closed["status"] == "closed" and closed["design_kept"] is False and yours(engine) == []
    assert closed["remembered"] is True and closed["record"]["part"]["kind"] == "spaceship"  # the job is remembered by its record


# ----------------------------------------------------------------------------------------------------- the gate where the shelf is read


def a_project(engine, *, actor="studio", user_email=None) -> uuid.UUID:
    pid = uuid.uuid4()
    with Session(engine) as session:
        session.add(ProjectRow(id=pid, kind="model", name="part", actor=actor, user_email=user_email, content={}, created_at=NOW, updated_at=NOW))
        session.commit()
    return pid


def a_design(pid: uuid.UUID, **more) -> DesignRow:
    fields = {"actor": "studio", "user_email": None, **more}
    return DesignRow(id=str(pid), name="My plate", called=["web plate"], kind="plate", words="a web plate of mine", source="customer-job",
                     licence="the customer's own", project_id=pid, reads_as={"kind": "plate", "walls": [[150, 300]], "holes": 3},
                     created_at=NOW, updated_at=NOW, **fields)


@needs_test_database
def test_a_customers_design_is_read_only_while_its_job_is_closed_however_the_row_got_there(empty_runs):
    engine = empty_runs
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE designs CASCADE"))
    never, withdrawn, closed = a_project(engine), a_project(engine), a_project(engine)
    with Session(engine) as session:
        session.add_all([a_design(never), a_design(withdrawn), a_design(closed)])
        session.add(closed_case(withdrawn, status="withdrawn", withdrawn_by="studio", withdrawn_at=NOW, withdrawn_why="wrong"))
        session.add(closed_case(closed))
        session.commit()
    assert [row.id for row, _ in owners_designs(engine, actor="studio", user_email=None)] == [str(closed)]
    assert fetch_owners_design(engine, str(never), actor="studio", user_email=None) is None
    assert fetch_owners_design(engine, str(withdrawn), actor="studio", user_email=None) is None
    assert fetch_owners_design(engine, str(closed), actor="studio", user_email=None) is not None
    assert fetch_owners_design(engine, str(closed), actor="test", user_email=None) is None
    assert design_library.design(str(never), engine=engine, actor="studio") is None
    assert [d["id"] for d in design_library.designs(engine=engine, actor="studio") if d["yours"]] == [str(closed)]
    found = design_find.find_designs("a web plate", PART_MAP, engine=engine, actor="studio", limit=8)
    assert [d["design"] for d in found if d["yours"]] == [str(closed)]


@needs_test_database
def test_a_case_record_holds_a_withdrawal_whole_or_not_at_all(empty_runs):
    pid = a_project(empty_runs)
    for wrong, constraint in (({"status": "withdrawn"}, "case_records_withdrawn_dated"),
                              ({"withdrawn_at": NOW, "withdrawn_by": "studio", "withdrawn_why": "x"}, "case_records_withdrawn_dated"),
                              ({"status": "withdrawn", "withdrawn_at": NOW, "withdrawn_by": "studio"}, "case_records_withdrawal_whole"),
                              ({"status": "open"}, "case_records_status_known"), ({"closed_by": ""}, "case_records_closed_by_someone")):
        with Session(empty_runs) as session:
            session.add(closed_case(pid, **wrong))
            with pytest.raises(IntegrityError, match=constraint):
                session.commit()


# ----------------------------------------------------------------------------------------------------- gate 3: where a memory came from


@needs_test_database
def test_a_closing_records_the_versions_of_the_agents_that_worked_on_the_project(hosted):
    client, engine = hosted
    pid, _ = a_solved_model(client, engine)
    other, _ = a_solved_model(client, engine)
    with Session(engine) as session:
        asked = [AgentRequestRow(id=uuid.uuid4(), project_id=project, kind="part", user_email=FOUNDER, actor="browser", ask="size it", state="done",
                                 stages=[], writer="model", model=model, orchestrator_version=version, cost_cap_usd=1, created_at=NOW, updated_at=NOW)
                 for project, model, version in ((pid, "model-a", "aaaaaaaaaaaa"), (pid, "model-a", "bbbbbbbbbbbb"), (other, "model-z", "zzzzzzzzzzzz"))]
        session.add_all(asked)
        session.flush()
        for request, planner, version, agents in ((asked[0], "part", "111111111111", {"fea": "f1", "cad": "c1"}),
                                                  (asked[1], "part", "222222222222", {"fea": "f2", "cad": "c1"}),
                                                  (asked[2], "part", "999999999999", {"fea": "f9"})):
            session.add(AgentPlanRow(id=uuid.uuid4(), project_id=None, kind="part", user_email=FOUNDER, actor="browser", ask="size it", state="done",
                                     steps=[], base="0" * 64, unread=[], writer="model", model="model-b", planner=planner, planner_version=version,
                                     agents=agents, trace_id=request.id, created_at=NOW, updated_at=NOW))
        session.commit()
    expected = {"orchestrator": ["aaaaaaaaaaaa", "bbbbbbbbbbbb"], "planners": {"part": ["111111111111", "222222222222"]},
                "agents": {"cad": ["c1"], "fea": ["f1", "f2"]}, "models": ["model-a", "model-b"]}
    assert agents_of_project(engine, pid) == expected
    assert close(client, pid).json()["agents"] == expected  # and none of another project's


# ----------------------------------------------------------------------------------------------------- what a closed job keeps (amendment 2)


def test_what_governed_is_one_of_the_answers_own_rows_and_a_record_copies_and_never_works_out():
    assert case_records.governed(ANSWER) == ANSWER["walls"][1]  # the lowest of the ratios printed, as that wall was printed
    assert case_records.governed({**ANSWER, "walls": [{"id": "W1", "lowest_strength_ratio": None}, {"id": "W2"}]}) is None  # no ratio printed
    assert case_records.governed({"schema": "anisotropy.part-result.v1"}) is None
    equal = [{"id": "W1", "lowest_strength_ratio": 1.5}, {"id": "W2", "lowest_strength_ratio": 1.5}]
    assert case_records.governed({"walls": equal})["id"] == "W1"  # the first of equals
    model = {**SOLVED, "setup": {**SETUP, "regions": [{"id": "R1", "walls": ["W1"], "plies": [
        {"material": "im7-8552", "angle_degrees": 45.0, "thickness_mm": 0.18288}, {"material": "im7-8552", "angle_degrees": -45.0, "thickness_mm": 0.18288}]}]},
        "design": {"id": "lightened-plate", "sizes": {"length_mm": 300}}}
    asked = [{"at": NOW.isoformat(), "ask": "clamp one end and solve", "state": "done", "stages": []}]
    record = case_records.case_record("Web plate", model, ANSWER, asked=asked, report=None)
    assert record["schema"] == "anisotropy.case-record.v1" and record["name"] == "Web plate" and record["asked"] == asked
    assert record["part"] == {"name": None, "kind": "plate", "says": None, "walls": 1, "roles": {}, "drawn": True,
                              "design": {"id": "lightened-plate", "sizes": {"length_mm": 300}}}
    assert record["layups"] == [{"id": "R1", "walls": ["W1"], "plies": 2, "materials": ["im7-8552"], "angles_degrees": [45.0, -45.0],
                                 "thicknesses_mm": [0.18288, 0.18288]}]
    assert record["supports"] == SETUP["supports"] and record["loads"] == [] and record["analysis"] == "static"
    assert record["stated"] == [{"id": "S1", "source": "said", "quote": "clamp one end"}]
    assert record["governed"] == ANSWER["walls"][1] and record["displacement"] == ANSWER["displacement"]
    assert record["checks"] == ANSWER["checks"] and record["mesh"] == ANSWER["mesh"] and record["solver"] == ANSWER["solver"]
    assert record["report"] is None
    # every number in the record is one the model or the answer printed: none is worked out here
    def numbers(value):
        if isinstance(value, bool):
            return set()
        if isinstance(value, (int, float)):
            return {value}
        if isinstance(value, dict):
            return set().union(*map(numbers, value.values())) if value else set()
        if isinstance(value, list):
            return set().union(*map(numbers, value)) if value else set()
        return set()
    counted = {record["part"]["walls"], *(layup["plies"] for layup in record["layups"])}  # the counts of walls and of plies
    assert numbers(record) <= numbers(model) | numbers(ANSWER) | counted
    assert case_records.case_record("x", {}, {}, asked=[], report=None)["governed"] is None  # an empty model and answer give an empty record, no error


@needs_test_database
def test_a_closing_keeps_the_model_as_it_was_closed_and_the_record_read_from_it_and_from_the_solves_answer(hosted):
    client, engine = hosted
    pid, job = a_solved_model(client, engine)
    other, _ = a_solved_model(client, engine, name="Another plate")
    with Session(engine) as session:
        for n, (project, ask, state) in enumerate(((pid, "Clamp one end and solve it.", "done"), (pid, "Make the clamp a pin instead.", "refused"),
                                                    (other, "Something else of another job.", "done"))):
            session.add(AgentRequestRow(id=uuid.uuid4(), project_id=project, kind="part", user_email=FOUNDER, actor="browser", ask=ask, state=state,
                                        stages=[{"n": 1, "id": "s", "agents": ["fea"], "does": "set the supports", "state": state, "facts": ["not kept"]}],
                                        writer="model", model="model-a", orchestrator_version="a" * 12, cost_cap_usd=1,
                                        created_at=NOW + dt.timedelta(minutes=n), updated_at=NOW))
        session.commit()
    body = close(client, pid).json()
    record = body["record"]
    assert body["remembered"] is True and record["schema"] == "anisotropy.case-record.v1" and record["name"] == "Web plate"
    # what was asked, in the engineer's own sentences and in order, with how each ended; nothing of another project's
    assert [(a["ask"], a["state"]) for a in record["asked"]] == [("Clamp one end and solve it.", "done"), ("Make the clamp a pin instead.", "refused")]
    assert record["asked"][0]["stages"] == [{"agents": ["fea"], "does": "set the supports", "state": "done"}]
    assert record["part"]["kind"] == "plate" and record["part"]["walls"] == 1 and record["supports"] == SETUP["supports"]
    assert record["stated"] == [{"id": "S1", "source": "said", "quote": "clamp one end"}]
    assert record["governed"] == ANSWER["walls"][1] and record["displacement"] == ANSWER["displacement"] and record["checks"] == ANSWER["checks"]
    assert record["report"] is None
    assert case(client, pid).json()["record"] == record
    with Session(engine) as session:
        row = session.get(CaseRow, pid)
        kept = {**SOLVED, "solve": {"job": job, "setup": SETUP}}
        assert {key: row.model[key] for key in kept} == kept and row.model["file"]["sha256"] == hashlib.sha256(STEP).hexdigest()
        assert case_records.model_digest(row.model) == row.model_sha256  # the model kept is the one the digest is of
        # the design's one result is the closed solve's answer as printed, and says the displacement had not settled
        (result,) = session.scalars(select(DesignResultRow).where(DesignResultRow.design_id == str(pid))).all()
        assert result.job_id == job and result.analysis == "static" and result.solver == "CalculiX 2.21" and result.settled is False
        assert result.summary == {"governed": ANSWER["walls"][1], "displacement": ANSWER["displacement"]}
        assert result.made_at == NOW + dt.timedelta(minutes=2)
    # the model changes after the closing: what is kept of the job does not
    moved = copy.deepcopy(SETUP)
    moved["supports"][0]["holds"] = "pinned"
    assert put(client, pid, {**SOLVED, "setup": moved, "solve": {"job": job, "setup": SETUP}}, headers=signed()).status_code == 200
    after = case(client, pid).json()
    assert after["changed_since"] is True and after["record"] == record
    with Session(engine) as session:
        assert session.get(CaseRow, pid).model["setup"] == SETUP
    # closed again on a new solve with a report written since: the record is read again, and one result replaces the other
    settled = {**ANSWER, "checks": [{"name": "displacement", "passed": True, "says": "the displacement settled"}]}
    job2 = a_solve(engine, answer=settled)
    with Session(engine) as session:
        for title, withheld, writer in (("How the web plate was analysed", False, "model"), ("A report set aside", True, "template")):
            session.add(AgentReportRow(id=uuid.uuid4(), project_id=pid, kind="plate", user_email=FOUNDER, actor="browser", title=title, record={},
                                       record_sha256="0" * 64, sections=[], writer=writer, withheld=withheld, agent_version="r" * 12,
                                       created_at=NOW + dt.timedelta(minutes=5 if not withheld else 9)))
        session.commit()
    assert put(client, pid, {**SOLVED, "setup": moved, "solve": {"job": job2, "setup": moved}}, headers=signed()).status_code == 200
    again = close(client, pid).json()["record"]
    assert again["supports"][0]["holds"] == "pinned" and again["report"]["title"] == "How the web plate was analysed" and again["report"]["writer"] == "model"
    with Session(engine) as session:
        (result,) = session.scalars(select(DesignResultRow).where(DesignResultRow.design_id == str(pid))).all()
        assert result.job_id == job2 and result.settled is True
    # gate 6: the record is its owner's alone, and a withdrawn job shows none
    assert case(client, pid, signed(EMAIL)).status_code == 404
    gone = client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": "The test broke lower."}, headers=signed()).json()
    assert gone["record"] is None and gone["remembered"] is False
    with Session(engine) as session:
        assert session.scalars(select(DesignResultRow).where(DesignResultRow.design_id == str(pid))).all() == []


@needs_test_database
def test_a_job_is_closed_only_with_its_solves_answer_in_hand(hosted):
    client, engine = hosted
    for answer in (None, {"schema": "anisotropy.part-result.v1", "state": "failed"}, {"schema": "something-else", "state": "solved"}, ["not", "an", "answer"]):
        pid, _ = a_solved_model(client, engine, answer=answer)
        assert case(client, pid).json()["ready"] is True  # the model can be closed; the answer is read at the closing
        refused = close(client, pid)
        assert refused.status_code == 422 and refused.json()["detail"] == case_records.NO_ANSWER
    with Session(engine) as session:
        assert session.scalars(select(CaseRow)).all() == [] and session.scalars(select(DesignRow).where(DesignRow.source == "customer-job")).all() == []


@needs_test_database
def test_the_records_migration_is_not_undone_over_a_job_that_keeps_its_record(empty_runs):
    engine = empty_runs
    config = alembic_config(TEST_URL)
    pid = a_project(engine)
    try:
        with Session(engine) as session:
            session.add(closed_case(pid, record={"schema": "anisotropy.case-record.v1"}, model={"schema": "anisotropy.model.v1"}))
            session.commit()
        with pytest.raises(RuntimeError, match="holds the record of 1 closed job"):
            command.downgrade(config, "0033")
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE case_records"))
        command.downgrade(config, "0033")
        with engine.begin() as connection:
            columns = {row[0] for row in connection.execute(text("SELECT column_name FROM information_schema.columns WHERE table_name = 'case_records'"))}
        assert "record" not in columns and "model" not in columns and "history" in columns
    finally:
        with engine.begin() as connection:
            if connection.execute(text("SELECT to_regclass('case_records')")).scalar():
                connection.execute(text("TRUNCATE case_records"))
        command.upgrade(config, "head")


# ----------------------------------------------------------------------------------------------------- the migration


@needs_test_database
def test_the_migration_removes_the_designs_no_engineer_closed_and_is_not_undone_over_a_closed_job(empty_runs):
    engine = empty_runs
    with engine.begin() as connection:
        connection.execute(text("TRUNCATE designs CASCADE"))
    design_library.write_ours(engine, NOW)
    config = alembic_config(TEST_URL)
    command.downgrade(config, "0032")
    pid = a_project(engine)
    try:
        with Session(engine) as session:
            session.add(a_design(pid))  # as amendment 1 kept it: saved with a done solve, closed by no one
            session.commit()
        command.upgrade(config, "head")
        with Session(engine) as session:
            assert session.get(DesignRow, str(pid)) is None and session.get(ProjectRow, pid) is not None
            assert len(session.scalars(select(DesignRow)).all()) == len(design_library.ours())  # ours are untouched
            session.add(closed_case(pid))
            session.commit()
        with pytest.raises(RuntimeError, match="holds 1 closed or withdrawn job"):
            command.downgrade(config, "0032")
    finally:
        with engine.begin() as connection:
            connection.execute(text("TRUNCATE designs CASCADE"))
            if connection.execute(text("SELECT to_regclass('case_records')")).scalar():
                connection.execute(text("TRUNCATE case_records"))
        command.upgrade(config, "head")


# ----------------------------------------------------------------------------------------------------- gate 4: a fault pulls memories back


@pytest.fixture
def faults(tmp_path, monkeypatch):
    """A folder of solver faults in place of the repository's own, empty until the test writes one: `faults(id, touches)` adds a file."""
    folder = tmp_path / "solver-faults"
    folder.mkdir()
    monkeypatch.setattr(solver_faults, "FOLDER", folder)

    def add(fault: str, touches: dict) -> dict:
        content = {"schema": solver_faults.SCHEMA, "id": fault, "found": "2026-12-11", "touches": touches,
                   "what": "A made-up fault for this test: a clamped edge was left free to turn about its own line."}
        (folder / f"{fault}.json").write_text(json.dumps(content), encoding="utf-8")
        solver_faults._read.cache_clear()
        return {"fault": fault, "found": "2026-12-11", "what": content["what"], "record": None}
    yield add
    solver_faults._read.cache_clear()


def found(engine, email=FOUNDER) -> list[str]:
    return [job["name"] for job in past_jobs.find_past_jobs("web plate", PART_MAP, engine=engine, actor="browser", user_email=email)]


@needs_test_database
def test_a_solver_fault_fixed_since_a_jobs_solve_pulls_the_job_back_until_it_is_solved_and_closed_again(hosted, faults):
    client, engine = hosted
    pid, job = a_solved_model(client, engine, faults_fixed=[])  # solved by a build that lists the faults it has fixed: none yet
    assert close(client, pid).status_code == 200
    assert case(client, pid).json()["solver"]["faults_fixed"] == [] and found(engine) == ["Web plate"]
    # a fault is fixed that does not touch this job (it has no pressure): nothing changes
    faults("pressure-turned-with-the-wall", {"loads": ["pressure"]})
    stands = case(client, pid).json()
    assert stands["pulled_back"] == [] and stands["remembered"] is True and stands["ready"] is True and found(engine) == ["Web plate"]
    # a fault is fixed that touches it (a clamped support, a plate): the job stays closed, and is pulled back out of memory
    said = faults("clamped-edge-free-to-turn", {"supports": ["clamped", "pinned"], "part_kinds": ["plate"]})
    back = case(client, pid).json()
    assert back["status"] == "closed" and back["pulled_back"] == [said] and back["remembered"] is False
    assert found(engine) == [] and found(engine, REVIEWER) == []
    # it cannot be closed again on the same solve: that solve was made before the fix
    assert back["ready"] is False and back["not_ready"] == case_records.FAULT_SINCE.format(what=said["what"])
    again = close(client, pid)
    assert again.status_code == 422 and again.json()["detail"] == back["not_ready"]
    with Session(engine) as session:
        assert session.get(CaseRow, pid).job_id == job  # and the refused closing changed nothing
    # solved again by a build that has the fix, and closed again by an engineer: it is remembered once more
    fixed = a_solve(engine, faults_fixed=["clamped-edge-free-to-turn", "pressure-turned-with-the-wall"])
    assert put(client, pid, {**SOLVED, "solve": {"job": fixed, "setup": SETUP}}, headers=signed()).status_code == 200
    assert case(client, pid).json()["pulled_back"] == [said]  # the row still stands on the old solve until an engineer closes the new one
    closed = close(client, pid)
    assert closed.status_code == 200, closed.text
    assert closed.json()["pulled_back"] == [] and closed.json()["remembered"] is True and closed.json()["job"] == fixed
    assert found(engine) == ["Web plate"]


@needs_test_database
def test_a_solve_older_than_the_lists_is_pulled_back_by_every_fault_that_touches_it_and_can_be_withdrawn(hosted, faults):
    client, engine = hosted
    pid, _ = a_solved_model(client, engine, faults_fixed=None)  # its run record lists no faults at all: solved before the lists were kept
    assert close(client, pid).status_code == 200 and found(engine) == ["Web plate"]
    said = faults("every-static-solve", {})  # a fault that narrows by nothing touches every job
    back = case(client, pid).json()
    assert back["pulled_back"] == [said] and back["remembered"] is False and found(engine) == []
    # an open model whose last solve is that old cannot be closed on it either
    other, _ = a_solved_model(client, engine, name="Second plate", faults_fixed=None)
    assert close(client, other).status_code == 422 and case(client, other).json()["status"] == "open"
    # the other way out: the engineer withdraws it, and it is then a withdrawn job like any other
    gone = client.post(f"/v1/projects/{pid}/case/withdraw", json={"why": "solved before the clamped edge was fixed"}, headers=signed())
    assert gone.status_code == 200 and gone.json()["status"] == "withdrawn" and gone.json()["pulled_back"] == []
    assert found(engine) == []


def test_a_parts_solve_writes_the_faults_its_build_has_fixed_into_its_run_record(faults, tmp_path):
    job = type("Job", (), {"id": uuid.uuid4(), "inputs": {"walls": 1, "regions": 1}})()
    assert _part_solve_record(job, {"summary": {"elements": 10}, "seconds": 1.0})["faults_fixed"] == []
    faults("clamped-edge-free-to-turn", {"supports": ["clamped"]})
    faults("a-second-fault", {})
    assert _part_solve_record(job, {})["faults_fixed"] == ["a-second-fault", "clamped-edge-free-to-turn"]
