"""The find of similar past jobs (ADR-0222 amendment 3): the right earlier job comes first for every known pair, with the meaning
model and without it; only a job an engineer closed is found, and only by its owner; what is found says where it came from; and no
value of a past result ever leaves (the plan's gates 1, 2, 3 and 6). The MCP stand-in's answers
(`tests/fixtures/past-jobs/find.json`) are the find's own over the made-up jobs of `past_job_cases.py`, written here with
ANISOTROPY_WRITE_PAST_JOB_FIXTURES=1."""

import datetime as dt
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from anisotropy_api import access, meaning, past_jobs, tool_list
from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.main import PAST_JOBS, app
from anisotropy_api.records import CaseRow
from anisotropy_api.settings import ACCESS_AUDIENCE_VARIABLE, ACCESS_TEAM_DOMAIN_VARIABLE, DATABASE_VARIABLE, RECORDING_VARIABLE, AccessSettings

from access_tokens import AUDIENCE, EMAIL, TEAM, key_for, token
from conftest import TEST_URL, needs_test_database
from past_job_cases import ANSWER, CLOSER, JOBS, NOW, PAIRS, RESULT_NUMBERS, SETUPS, a_map, close_jobs
from test_result_answers import StubClient

REPO = Path(__file__).resolve().parents[2]
BANK = REPO / "tests" / "assistant-questions" / "past-jobs.json"
FIXTURE = REPO / "tests" / "fixtures" / "past-jobs" / "find.json"
PARTS = REPO / "tests" / "fixtures" / "part-agent"
OWNER = "engineer@example.com"
STRANGER = "another.engineer@example.org"  # another sign-in: a customer of ours who owns none of these jobs
assert OWNER == EMAIL != STRANGER
needs_meaning = pytest.mark.skipif(meaning.model() is None, reason="the meaning model's files are not here (CI fetches them)")


@pytest.fixture
def remembered(empty_runs):
    """Every made-up job closed for one owner: (the engine, the project ids by name)."""
    with Session(empty_runs) as session:
        made = close_jobs(session, user_email=OWNER)
    return empty_runs, made


def first(engine, part_map, words, **owner):
    found = past_jobs.find_past_jobs(words, part_map, engine=engine, **({"user_email": OWNER, "actor": "browser"} | owner))
    return found[0]["name"] if found else None


# ----------------------------------------------------------------------------------------------------- the known pairs


@needs_test_database
@pytest.mark.parametrize("with_meaning", [False, pytest.param(True, marks=needs_meaning)], ids=["by words alone", "with the meaning model"])
def test_for_every_known_pair_the_right_earlier_job_comes_first(remembered, monkeypatch, with_meaning):
    engine, _ = remembered
    if not with_meaning:
        monkeypatch.setattr(meaning, "model", lambda: None)
    wrong = [(what, expected, first(engine, part_map, words)) for what, part_map, words, expected in PAIRS
             if first(engine, part_map, words) != expected]
    assert len(PAIRS) >= 20 and not wrong, f"the find put another job first, as (the pair, expected, found): {wrong}"


@needs_test_database
def test_a_job_found_says_why_how_close_and_gives_its_setup_as_a_starting_point(remembered):
    engine, made = remembered
    (found,) = past_jobs.find_past_jobs(None, a_map("plate", [(None, 160, 320, 3)], ""), engine=engine, user_email=OWNER, limit=1)
    assert found["job"] == str(made["Floor web plate"]) and found["name"] == "Floor web plate" and 0.6 < found["score"] <= 1
    assert found["why"][0] == "Our reader reads both parts as a plate." and "3 holes, as that part." in found["why"]
    assert found["part"] == {"kind": "plate", "says": "a flat plate 300 mm by 150 mm with 3 round holes", "walls": 1, "roles": {}}
    assert found["asked"] == [JOBS["Floor web plate"][1]]
    start = found["start"]
    assert start["layups"][0]["angles_degrees"] == [45.0, -45.0, 0.0, 90.0, 90.0, 0.0, -45.0, 45.0] and start["supports"][0]["holds"] == "clamped"
    assert start["loads"][0]["force_N"] == [0.0, 2000.0, 0.0] and start["analysis"] == "static"  # the engineer's own load: a setup, no result
    several = past_jobs.find_past_jobs(None, a_map("plate", [(None, 160, 320, 3)], ""), engine=engine, user_email=OWNER, limit=5)
    assert [job["score"] for job in several] == sorted((job["score"] for job in several), reverse=True)
    assert {job["part"]["kind"] for job in several} == {"plate"}  # a job of another kind of part is never offered for a part map


# ----------------------------------------------------------------------------------------------------- gate 2: a starting point, never an answer


def numbers_in(value) -> set:
    if isinstance(value, bool):
        return set()
    if isinstance(value, (int, float)):
        return {value}
    if isinstance(value, dict):
        return set().union(*map(numbers_in, value.values())) if value else set()
    if isinstance(value, list):
        return set().union(*map(numbers_in, value)) if value else set()
    return set()


def keys_in(value) -> set:
    if isinstance(value, dict):
        return set(value) | (set().union(*map(keys_in, value.values())) if value else set())
    if isinstance(value, list):
        return set().union(*map(keys_in, value)) if value else set()
    return set()


@needs_test_database
def test_no_value_of_a_past_result_ever_leaves_a_find(remembered):
    engine, made = remembered
    with Session(engine) as session:
        kept = session.get(CaseRow, made["Floor web plate"]).record
    assert kept["governed"]["lowest_strength_ratio"] == 6.2831 and kept["displacement"]["largest_mm"] == 7.7731  # the record keeps them
    found = [job for what, part_map, words, expected in PAIRS if expected
             for job in past_jobs.find_past_jobs(words, part_map, engine=engine, user_email=OWNER, limit=5)]
    assert len(found) > 20
    for job in found:
        assert not numbers_in(job) & set(RESULT_NUMBERS), f"a past result's value left with {job['name']}"
        # no key of a result's value anywhere in what the past answer gave (the setup's own loads are the engineer's, not a result)
        assert "displacement" not in job and "mesh" not in job and "record" not in job
        assert not keys_in({"governed": job["governed"], "checks": job["checks"]}) & past_jobs.RESULT_VALUES
        # what governed is told in words: which wall, ply and mode; each check by its name
        wall, called = SETUPS[job["name"]][2]
        assert job["governed"] == {"id": wall, "name": called, "ply": 1, "angle_degrees": 45.0, "criterion": "max_stress", "mode": "in-plane shear",
                                   "region": "R1"}
        assert job["checks"] == [{"name": "equilibrium", "passed": True}, {"name": "displacement", "passed": True}]
    assert past_jobs.RESULT_VALUES >= {"lowest_strength_ratio", "largest_mm", "at_mm", "force_N", "moment_N_mm", "vector_mm"}
    assert set(ANSWER["displacement"]) - {"wall"} <= past_jobs.RESULT_VALUES  # every number of a displacement is one left out


# ----------------------------------------------------------------------------------------------------- gate 3: where a memory came from


@needs_test_database
def test_a_job_found_says_who_closed_it_when_and_which_versions_solved_it(remembered):
    engine, _ = remembered
    (found,) = past_jobs.find_past_jobs("hat stringer under compression", None, engine=engine, user_email=OWNER, limit=1)
    came = found["came_from"]
    assert came["closed_by"] == CLOSER and dt.datetime.fromisoformat(came["closed_at"]) > NOW
    assert came["solver"] == {"engine_version": "0.1.0", "api_version": "0.1.0", "git_commit": "c" * 40}
    assert dt.datetime.fromisoformat(came["solved_at"]) < dt.datetime.fromisoformat(came["closed_at"])
    assert came["agents"] == {"orchestrator": ["o" * 12], "planners": {}, "agents": {"fea": ["f1"]}, "models": ["model-a"]}


# ----------------------------------------------------------------------------------------------------- gates 1 and 6: closed, and the owner's alone


@needs_test_database
def test_only_a_closed_job_that_keeps_its_record_is_found_and_only_by_its_owner(remembered):
    engine, made = remembered
    plate, words = a_map("plate", [(None, 160, 320, 3)], ""), "a web plate with lightening holes"
    assert first(engine, plate, None) == "Floor web plate" and first(engine, None, words) == "Floor web plate"
    # gate 6: another sign-in, no sign-in, and a local actor of the same name find nothing of it, by a map or by words
    for owner in ({"user_email": STRANGER}, {"user_email": None, "actor": "browser"}, {"user_email": None, "actor": "studio"}):
        for part_map, said in ((plate, None), (None, words), (plate, words)):
            assert past_jobs.find_past_jobs(said, part_map, engine=engine, limit=5, **({"actor": "browser"} | owner)) == []
    # gate 1: withdrawn, it is found no more; so is a job closed before a record was kept; an open job has no row at all
    with Session(engine) as session:
        row = session.get(CaseRow, made["Floor web plate"])
        row.status, row.withdrawn_by, row.withdrawn_at, row.withdrawn_why = "withdrawn", OWNER, NOW, "the test broke lower"
        session.get(CaseRow, made["Access cover"]).record = None
        session.commit()
    names = {job["name"] for job in past_jobs.find_past_jobs(None, plate, engine=engine, user_email=OWNER, limit=5)}
    assert names == set()  # neither plate close to this one is remembered any more
    assert first(engine, a_map("plate", [(None, 70, 850, 0)], ""), None) == "Long doubler strip"  # the others still are
    assert first(engine, None, words) != "Floor web plate"
    assert past_jobs.find_past_jobs(words, plate, engine=None, user_email=OWNER) == []  # where no records are kept there is no memory


@needs_test_database
def test_the_owner_locally_is_the_actor_as_a_projects_is(empty_runs):
    with Session(empty_runs) as session:
        close_jobs(session, user_email=None, actor="studio", jobs={"Hat stringer": JOBS["Hat stringer"]})
    assert first(empty_runs, None, "a hat stringer", user_email=None, actor="studio") == "Hat stringer"
    assert first(empty_runs, None, "a hat stringer", user_email=None, actor="browser") is None
    assert first(empty_runs, None, "a hat stringer", user_email=OWNER, actor="studio") is None


def test_a_find_is_refused_without_words_or_a_map_and_past_its_limits():
    for words, part_map, limit in ((None, None, 3), ("x" * 4001, None, 3), (None, {"kind": "plate"}, 3), ("a plate", None, 0), ("a plate", None, 6),
                                   ("a plate", None, True)):
        with pytest.raises(ValueError):
            past_jobs.find_past_jobs(words, part_map, engine=None, limit=limit)


# ----------------------------------------------------------------------------------------------------- the route and the tool


@pytest.fixture
def hosted(remembered, monkeypatch):
    engine, made = remembered
    monkeypatch.setenv(RECORDING_VARIABLE, "on")
    monkeypatch.setenv(DATABASE_VARIABLE, TEST_URL)
    monkeypatch.setenv(ACCESS_TEAM_DOMAIN_VARIABLE, TEAM)
    monkeypatch.setenv(ACCESS_AUDIENCE_VARIABLE, AUDIENCE)
    with TestClient(app, headers={"X-Anisotropy-Actor": "browser"}) as client:
        app.state.access_verifier = access.verifier(AccessSettings(TEAM, AUDIENCE), key_for=key_for)
        yield client, engine, made


@needs_test_database
def test_the_route_answers_the_signed_in_owners_jobs_and_records_the_find_without_the_parts_sizes(hosted):
    client, engine, made = hosted
    mine = {access.HEADER: token(email=OWNER)}
    asked = {"part_map": a_map("wing", [("skin", 1800, 400, 0), ("skin", 1800, 400, 0), ("spar", 1800, 55, 0), ("spar", 1800, 55, 0),
                                        *[("rib", 400, 55, 0)] * 5], ""), "words": "a wing box, root clamped", "limit": 2}
    answered = client.post(PAST_JOBS + "/find", json=asked, headers=mine)
    assert answered.status_code == 200, answered.text
    body = answered.json()
    assert [job["name"] for job in body["jobs"]] == ["UAV wing box", "Tail fin box"] and body["jobs"][0]["job"] == str(made["UAV wing box"])
    assert body["jobs"][0]["came_from"]["closed_by"] == CLOSER and not numbers_in(body) & set(RESULT_NUMBERS)
    with engine.connect() as connection:
        inputs, response = connection.execute(text("SELECT inputs, response FROM runs WHERE id = :id"), {"id": body["run_id"]}).one()
    assert inputs == {"words": "a wing box, root clamped", "part_kind": "wing", "part_walls": 9, "limit": 2}  # the kind and a count, never a size
    assert response == {"jobs": [str(made["UAV wing box"]), str(made["Tail fin box"])]}
    # another sign-in is answered none, in the same shape; neither words nor a map is refused
    theirs = client.post(PAST_JOBS + "/find", json=asked, headers={access.HEADER: token(email=STRANGER)})
    assert theirs.status_code == 200 and theirs.json()["jobs"] == []
    assert client.post(PAST_JOBS + "/find", json={"limit": 2}, headers=mine).status_code == 422
    assert client.post(PAST_JOBS + "/find", json={"words": "a wing", "limit": 6}, headers=mine).status_code == 422


def test_the_find_is_one_tool_that_only_reads_and_its_words_say_a_past_job_is_no_answer():
    tool = tool_list.tool("memory.find_past_jobs")
    assert tool.kind == "reads" and tool.route.path == PAST_JOBS + "/find" and tool.route.method == "POST" and tool.fits == ("part",)
    assert [t.id for t in tool_list.every() if t.group == "memory"] == ["memory.find_past_jobs"]  # one read tool, and nothing that writes memory
    for said in ("closed as verified", "starting point", "marked as proposed", "solved itself", "no strength ratio or displacement",
                 "never", "who closed it and when"):
        assert said in tool.words, said
    # no tool reaches a job's sign-off, and none writes a past job: an agent reads memory and never makes it
    paths = {t.route.path for t in tool_list.every() if t.route is not None}
    assert not any(path.endswith("/case") or "/case/" in path for path in paths)
    assert [t.id for t in tool_list.every() if t.route is not None and t.route.path.startswith(PAST_JOBS)] == ["memory.find_past_jobs"]


# ------------------------------------------------- a question about past jobs on a page of the site (ADR-0222 amendment 8)

QUESTIONS = json.loads(BANK.read_text(encoding="utf-8"))["questions"]


@pytest.mark.parametrize("question, about_a_past_job", [
    *[(q["ask"], True) for q in QUESTIONS],
    ("have we already analysed a hat stringer", True),
    ("the floor beam we closed, what governed it", True),
    ("did I do this bracket befor", True),
    ("does the bond fail before the plies?", False),
    ("Why would a thin skin fail across its fibres before it fails along them?", False),
    ("is a closed section stiffer in torsion than an open one", False),
    ("did I set the units right before I run", False),
    ("have I got enough plies", False),
    ("my last question was about buckling", False),
    ("what is the last ply failure load", False),
    ("what is a shell element?", False),
])
def test_a_question_about_the_engineers_own_past_jobs_is_read_as_one(question, about_a_past_job):
    assert past_jobs.asks_about_past_jobs(question) is about_a_past_job


def test_no_question_of_another_bank_is_taken_for_one_about_past_jobs():
    taken = []
    for path in sorted(BANK.parent.glob("*.json")):
        bank = json.loads(path.read_text(encoding="utf-8"))
        if bank["feature"] not in ("past-jobs", "past-jobs-at-start"):
            taken += [(bank["feature"], q["ask"]) for q in bank["questions"] if past_jobs.asks_about_past_jobs(q["ask"])]
    assert not taken, taken


def test_a_page_asked_about_past_jobs_says_it_cannot_look_them_up_and_asks_no_model(monkeypatch):
    stub = StubClient(json.dumps({"answer": "The theory pages do not cover that yet.", "covered": False, "start": "none"}))
    monkeypatch.setattr(app.state, "assistant", ClaudeAssistant("claude-opus-5-5", client=stub), raising=False)
    page = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded
    for question in QUESTIONS:
        body = page.post("/v1/workspace/questions", json={"question": question["ask"], "kinds": ["coupon"]}).json()
        assert body["prose"] == list(past_jobs.NOT_LOOKED_UP_HERE) and (body["writer"], body["model"]) == ("template", None), question["ask"]
        assert body["sources"] == [] and body["covered"] is False and body["start"] is None and body["withheld"] is False
    assert stub.calls == [], "the server's own words: no model is asked, and none is paid for"
    said = " ".join(past_jobs.NOT_LOOKED_UP_HERE)
    assert "cannot be looked up on this page yet" in said and "your projects" in said and not any(ch.isdigit() for ch in said)
    other = page.post("/v1/workspace/questions", json={"question": "does the bond fail before the plies?", "kinds": ["coupon"]}).json()
    assert len(stub.calls) == 1 and other["prose"] == ["The theory pages do not cover that yet."], "any other question is the model's, as before"


# words a client's model may send a find where the engineer wrote a whole sentence: the part's words alone (the first two are what the
# real-model check of 2026-12-13 sent)
PARTS_WORDS = {
    "Have I solved a web plate with lightening holes before?": "web plate with lightening holes",
    "Is there a past job like a gearbox housing casting for a lathe?": "gearbox housing casting for a lathe",
    "any closed job like a hat stringer in compression": "hat stringer in compression",
    "Find a past job like a round tube spar for a drone motor arm.": "round tube spar for a drone motor arm",
    "who closed the vertical tail fin job, and when": "vertical tail fin",
    "past job, short channel bracket, bolted web": "short channel bracket, bolted web",
}


@needs_meaning
@needs_test_database
def test_the_parts_words_alone_find_the_same_first_job_as_the_whole_sentence(remembered):
    # what the MCP stand-in rests on when it answers the part's words with the sentence's answer (mcp-server/tests/conftest.py)
    engine, _ = remembered
    assert set(PARTS_WORDS) <= {q["ask"] for q in QUESTIONS}
    for sentence, words in PARTS_WORDS.items():
        assert first(engine, None, words) == first(engine, None, sentence), (sentence, words)


# ----------------------------------------------------------------------------------------------------- the bank's answers


# a part read and compared, as the MCP server's own test asks it (mcp-server/tests/test_part_tools.py): no bank question is asked on a
# part, since a part page's questions are the part planner's, which does not show this tool yet
ON_A_PART = [{"words": "have I closed a job on a part like this one?", "part": "skin-panel-surface"}]


@needs_meaning
@needs_test_database
def test_the_mcp_stand_ins_answers_are_what_the_find_answers_the_banks_questions(remembered):
    engine, _ = remembered
    bank = json.loads(BANK.read_text(encoding="utf-8"))
    asked = [{"words": q["mcp"]["args"]["words"], "part": None} for q in bank["questions"] if q.get("mcp", {}).get("tool") == "find_past_jobs"]
    assert len(asked) >= 10 and all(q["mcp"]["args"] == {"words": q["ask"]} for q in bank["questions"])  # the engineer's words as written
    answers = []
    for ask in [*asked, *ON_A_PART]:
        part_map = json.loads((PARTS / f"{ask['part']}.json").read_text(encoding="utf-8")) if ask["part"] else None
        answers.append({**ask, "jobs": past_jobs.find_past_jobs(ask["words"], part_map, engine=engine, user_email=OWNER)})
    assert not numbers_in(answers) & set(RESULT_NUMBERS)
    if os.environ.get("ANISOTROPY_WRITE_PAST_JOB_FIXTURES") == "1":
        FIXTURE.parent.mkdir(parents=True, exist_ok=True)
        FIXTURE.write_text(json.dumps({"about": "The find of similar past jobs (ADR-0222 amendment 3) as the API answers the questions of "
                                                "tests/assistant-questions/past-jobs.json for an engineer whose closed jobs are the made-up "
                                                "ones of api/tests/past_job_cases.py (no real part, customer or result); written by "
                                                "api/tests/test_past_jobs.py with ANISOTROPY_WRITE_PAST_JOB_FIXTURES=1; read by the MCP "
                                                "server's stand-in API.",
                                       "answers": answers}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(FIXTURE.read_text(encoding="utf-8"))["answers"] == answers
