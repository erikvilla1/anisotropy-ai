"""The memory of the measure of memory (ADR-0222 amendment 6, `scripts/practice_memory.py`, `scripts/memory-measure.py`), held to
made-up problems with no model, no drawing and no solve:

- a practice key is remembered as a closed job is kept, with nothing of a result, and shown by the product's own rule and words
  (`past_jobs.closest_at_start` answers what `past_jobs.jobs_at_start` answers for the same jobs);
- a remembered problem is never shown its own key or a near twin's; a problem from outside the remembered set is shown any;
- the practice runner's attempt shows its planner no past job, and the measuring attempt shows what the memory holds and keeps
  which jobs were shown;
- the measure's arithmetic: only problems shown a job are measured, an attempt stopped at the budget is left out and named, a
  held-back problem is named by a word and a number, and measures are put together only at one commit.

The jobs are the made-up ones of `past_job_exam.py`."""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import importlib.util
import json
import sys
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from anisotropy_api import memory_measure, past_jobs
from anisotropy_api import part_planner as pp
from anisotropy_api.assistant import ClaudeAssistant
from anisotropy_api.records import CaseRow

import past_job_exam as exam
from access_tokens import EMAIL
from conftest import needs_test_database
from part_check import checker, empty, part_map
from past_job_cases import RESULT_NUMBERS, a_map, close_jobs
from test_part_planner import plan
from test_planner import Scripted

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
import practice_memory as pm  # noqa: E402


def script(name: str, file: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


runner = script("practice_run", "practice-run.py")
COMMIT = "0123456789abcdef0123456789abcdef01234567"
DAY = dt.date(2026, 12, 11)
PANEL = "skin-panel-surface"  # a part of the question bank the made-up plates look like
SENTENCE = "IM7/8552 [0/90]2s on the cover, simply support all four edges and press side A with 2 kPa"


def problem(ident: str, name: str, **more) -> dict:
    """A made-up practice problem whose key is one of the exam's jobs: its statement, its part as mapped and its setup."""
    part, ask = exam.JOBS[name]
    setup = exam.setup_of(name)
    setup["regions"][0]["name"] = name
    return {"id": ident, "ask": ask, "replies": [], "map": copy.deepcopy(part), "setup": setup, **more}


def job(p: dict) -> pm.Job:
    return pm.job_of(p, p["map"], p["setup"])


VENT, HATCH, WING = problem("vent-cover", "Vent cover"), problem("hatch-panel", "Hatch panel"), problem("trainer-wing", "Trainer wing")
# a near twin of the vent cover: the same kind of part under the same kind of load, a little larger, asked in other words
TWIN = {**problem("vent-cover-thicker", "Vent cover"), "ask": "The same cover with a thicker layup: is it stiff enough under 4 kPa?",
        "map": a_map("plate", [("panel", 205, 82, 2)], "a flat panel 205 x 82 mm with 2 round holes")}
SET = [VENT, HATCH, WING, TWIN]


def memory() -> pm.Memory:
    return pm.Memory([job(p) for p in SET])


# ------------------------------------------------------------------------------------------------ what is remembered and shown

def test_a_practice_key_is_remembered_as_a_closed_job_is_kept_and_holds_nothing_of_a_result():
    kept = job({**VENT, "replies": ["0.18 mm plies"]})
    record = kept.record
    assert record["schema"] == "anisotropy.case-record.v1" and record["name"] == "Vent cover"
    assert [a["ask"] for a in record["asked"]] == [VENT["ask"], "0.18 mm plies"], "the customer's sentences, the statement first"
    assert record["part"]["kind"] == "plate" and record["layups"][0]["plies"] == 8 and record["analysis"] == "static"
    assert record["governed"] is None and record["displacement"] is None and record["checks"] == [] and record["report"] is None
    assert kept.model == {"part_map": VENT["map"], "setup": VENT["setup"]} and kept.closed_at == pm.CLOSED
    assert kept.family == ("plate", ("pressure",)) and job(HATCH).family == ("plate", ("edge force",))
    held_only = copy.deepcopy(VENT["setup"]) | {"loads": [], "analysis": "frequencies"}
    assert pm.family_of(VENT["map"], held_only) == ("plate", ()), "a part that is only held has no kind of load"


def test_a_problem_is_shown_jobs_in_the_products_own_words_and_never_its_own_key_or_a_near_twins():
    held = memory()
    assert {j.project_id for j in held.for_problem("vent-cover")} == {"hatch-panel", "trainer-wing"}, "not itself, not its twin"
    assert {j.project_id for j in held.for_problem("vent-cover-thicker")} == {"hatch-panel", "trainer-wing"}
    assert {j.project_id for j in held.for_problem("hatch-panel")} == {"vent-cover", "vent-cover-thicker", "trainer-wing"}
    shown = held.shown("vent-cover", VENT["ask"], VENT["map"])
    assert [j["job"] for j in shown] == ["hatch-panel"], "the wing is another kind of part, and the twin is left out"
    assert set(shown[0]) == {"job", "name", "closed", "part", "asked", "set_up", "analysis"} and shown[0]["closed"] == "2026-12-11"
    assert [s["as"] for s in shown[0]["set_up"]] == ["8 plies of im7-8552 at 45/-45/0/90/90/0/-45/45 degrees on 1 wall", "clamped on 1 edge",
                                                      "edge force on 1 edge"]
    text = json.dumps(shown)
    assert not any(str(number) in text for number in RESULT_NUMBERS) and "W1" not in text and "E4" not in text
    assert held.shown("trainer-wing", WING["ask"], WING["map"]) == [], "no other wing is remembered"


def test_a_problem_from_outside_the_remembered_set_is_shown_the_closest_jobs_whatever_their_family():
    held = memory()
    assert len(held.for_problem("a-held-back-problem")) == len(SET)
    shown = held.shown("a-held-back-problem", SENTENCE, part_map(PANEL))
    assert len(shown) == past_jobs.AT_START and {j["job"] for j in shown} <= {"vent-cover", "vent-cover-thicker", "hatch-panel"}
    assert shown[0]["job"] in ("vent-cover", "vent-cover-thicker"), "the job its words and its part are closest to comes first"
    assert held.shown("a-held-back-problem", SENTENCE, {"kind": "plate"}) == [], "a map our reader did not make is shown nothing"


def test_a_problem_is_remembered_once():
    with pytest.raises(ValueError, match="twice"):
        pm.Memory([job(VENT), job(VENT)])


@needs_test_database
def test_jobs_handed_in_are_shown_as_the_same_jobs_read_from_the_records_are(empty_runs):
    with Session(empty_runs) as session:
        close_jobs(session, user_email=EMAIL, jobs=exam.JOBS, setup=exam.setup_of, answer=exam.answer_of, sources=exam.sources_of)
        rows = list(session.scalars(select(CaseRow)))
        for part in exam.LOOK_ALIKE:
            read = past_jobs.jobs_at_start(SENTENCE, part_map(part), engine=empty_runs, actor="browser", user_email=EMAIL)
            assert read and past_jobs.closest_at_start(SENTENCE, part_map(part), rows) == read
    assert past_jobs.closest_at_start(SENTENCE, part_map(PANEL), []) == []


# ------------------------------------------------------------------------------------------------ the attempt

def attempt_on(kind: type, model: Scripted, ident: str = "a-held-back-problem"):
    """An attempt of the practice runner holding a part, as it stands before a sentence is planned on the part's page."""
    made = kind({"id": ident, "ask": SENTENCE}, ClaudeAssistant("claude-opus-5-5", client=model), None, False, Decimal("0.30"))
    made.checker = checker
    made.part, made.setup = {"map": part_map(PANEL), "file": b"", "description": None}, empty()
    return made


def view_sent(model: Scripted) -> dict:
    return json.loads(model.asked[0]["messages"][0]["content"])


def test_the_practice_runners_attempt_shows_its_planner_no_past_job_and_the_measuring_attempt_shows_the_memorys():
    asking = plan(question="Which material should the cover take?")
    off = Scripted(asking)
    plain = attempt_on(runner.Attempt, off)
    assert plain.past_jobs(SENTENCE) is None
    assert plain._plain_plan(SENTENCE, []) == ("Which material should the cover take?", False)
    assert "past_jobs" not in view_sent(off) and "past_jobs_shown" not in plain.record

    on = Scripted(asking)
    remembering = attempt_on(pm.remembering(runner.Attempt, memory()), on)
    assert remembering._plain_plan(SENTENCE, []) == ("Which material should the cover take?", False)
    view = view_sent(on)
    assert [j["name"] for j in view["past_jobs"]] == ["Vent cover", "Vent cover"] and view["past_jobs_rule"] == pp.PAST_JOBS_RULE
    assert all(set(j) == set(pp.PAST_JOB_KEYS) for j in view["past_jobs"]), "no id of a problem is shown to the model"
    assert {k: v for k, v in view.items() if not k.startswith("past_jobs")} == view_sent(off), "the rest is what it was"
    assert on.asked[0]["system"] == off.asked[0]["system"]
    assert remembering.record["past_jobs_shown"] == [["vent-cover", "vent-cover-thicker"]], "which jobs each plan was shown is kept"

    staged = Scripted(asking)  # a stage of a part's request is planned beside the same jobs, on the stage's own sentence
    in_stage = attempt_on(pm.remembering(runner.Attempt, memory()), staged)
    made = in_stage._plan_stage(SENTENCE, {"n": 1, "agents": ["fea"], "words": [SENTENCE], "from_result": False}, [])
    assert made["state"] == "question" and view_sent(staged)["sentence"] == SENTENCE + "."
    assert view_sent(staged)["past_jobs"] == view["past_jobs"] and view_sent(staged)["past_jobs_rule"] == pp.PAST_JOBS_RULE
    assert in_stage.record["past_jobs_shown"] == [["vent-cover", "vent-cover-thicker"]]

    alone = attempt_on(pm.remembering(runner.Attempt, pm.Memory([job(WING)])), Scripted(asking))
    assert alone.past_jobs(SENTENCE) is None and "past_jobs_shown" not in alone.record, "nothing close: the plain request"


def test_the_runner_works_the_kind_of_attempt_it_is_handed_and_grades_no_attempt_stopped_at_the_budget(tmp_path):
    from assistant_live_common import Spend, Store

    class Marked(runner.Attempt):
        def run(self):
            return {"id": self.problem["id"], "marked": True}

    args = argparse.Namespace(model="claude-opus-5-5", cost_cap=0.3, agents_plan=False, jobs=1, dry_run=True, batch=False)
    done, still = runner.attempts([{"id": "one"}, {"id": "two"}], Store(tmp_path), Spend(1.0), None, None, args, Marked)
    assert done == {"one": {"id": "one", "marked": True}, "two": {"id": "two", "marked": True}} and still == {}
    assert runner.grades_of([{"id": "one"}], {"one": {"id": "one", "ungraded": "stopped at the budget"}}, {}, {}, {}) == {}


# ------------------------------------------------------------------------------------------------ the measure

def grade(*passed: bool) -> dict:
    return {"whole": all(passed), "steps": {step: {"passed": ok} for step, ok in zip(pm.STEPS, passed, strict=True)}}


RIGHT, BUILD_WRONG = grade(True, True, True, True), grade(True, False, True, False)


def tried(questions: int = 0, shown: bool = False) -> dict:
    return {"questions": ["?"] * questions, **({"past_jobs_shown": [["hatch-panel"]]} if shown else {})}


def test_one_way_is_passed_whole_the_share_of_the_steps_passed_and_the_times_the_customer_wrote():
    assert pm.way(tried(), RIGHT) == {"passed": True, "grade": 1.0, "rounds": 1}
    assert pm.way(tried(questions=2), RIGHT) == {"passed": True, "grade": 1.0, "rounds": 3}
    assert pm.way(tried(questions=1), BUILD_WRONG) == {"passed": False, "grade": 0.5, "rounds": None}


def test_only_problems_shown_a_job_are_measured_and_what_is_left_out_is_named():
    problems = [{"id": i} for i in ("d-not-shown", "b-better", "a-same", "c-stopped")]
    off = ({"a-same": tried(1), "b-better": tried(1), "c-stopped": tried(), "d-not-shown": tried()},
           {"a-same": RIGHT, "b-better": BUILD_WRONG, "c-stopped": RIGHT, "d-not-shown": RIGHT})
    on = ({"a-same": tried(1, shown=True), "b-better": tried(0, shown=True), "c-stopped": {"ungraded": "stopped"}, "d-not-shown": tried()},
          {"a-same": RIGHT, "b-better": RIGHT, "d-not-shown": RIGHT})
    measure, left = pm.measure(problems, off, on, git_commit=COMMIT, day=DAY)
    assert measure == {"schema": memory_measure.SCHEMA, "measured_at": "2026-12-11", "git_commit": COMMIT, "problems": [
        {"id": "a-same", "off": {"passed": True, "grade": 1.0, "rounds": 2}, "on": {"passed": True, "grade": 1.0, "rounds": 2}},
        {"id": "b-better", "off": {"passed": False, "grade": 0.5, "rounds": None}, "on": {"passed": True, "grade": 1.0, "rounds": 1}}]}
    assert left == {"not shown": ["d-not-shown"], "not ended": ["c-stopped"]}
    assert memory_measure.stays_on(measure) == (False, "only 2 problems were measured, and the rule needs at least 10")

    named, left = pm.measure(problems, off, on, git_commit=COMMIT, day=DAY, name_as="held-back")
    assert [p["id"] for p in named["problems"]] == ["held-back-01", "held-back-02"], "by the order of the ids, which stay where they are"
    assert left == {"not shown": ["held-back-04"], "not ended": ["held-back-03"]} and "a-same" not in json.dumps([named, left])


def test_measures_are_put_together_only_at_one_commit_and_a_problem_once():
    def one(*ids: str, commit: str = COMMIT, day: str = "2026-12-11") -> dict:
        way = {"passed": True, "grade": 1.0, "rounds": 1}
        return {"schema": memory_measure.SCHEMA, "measured_at": day, "git_commit": commit, "problems": [{"id": i, "off": way, "on": way} for i in ids]}

    both = pm.merged([one("a", "b"), one("held-back-01", day="2026-12-12")])
    assert [p["id"] for p in both["problems"]] == ["a", "b", "held-back-01"] and both["measured_at"] == "2026-12-12" and both["git_commit"] == COMMIT
    with pytest.raises(memory_measure.MeasureRefused, match="different commits"):
        pm.merged([one("a"), one("b", commit="f" * 40)])
    with pytest.raises(memory_measure.MeasureRefused, match="listed twice"):
        pm.merged([one("a"), one("a")])
    with pytest.raises(memory_measure.MeasureRefused, match="no measure"):
        pm.merged([])


def test_the_measuring_script_says_what_the_rule_says_of_a_measure():
    measuring = script("memory_measure_script", "memory-measure.py")
    way_off, way_on = {"passed": False, "grade": 0.5, "rounds": None}, {"passed": True, "grade": 1.0, "rounds": 2}
    measure = {"schema": memory_measure.SCHEMA, "measured_at": "2026-12-11", "git_commit": COMMIT,
               "problems": [{"id": f"p{n:02d}", "off": way_off, "on": way_on} for n in range(10)]}
    lines = measuring.lines_of(measure, {"not shown": ["q1", "q2"], "not ended": []})
    assert lines[2] == "| p00 | failed, grade 0.50 | passed, grade 1.00, 2 rounds |"
    assert "Memory at the start stays on by this measure: with memory on, 10 of 10 problems pass whole against 0, and none got worse." in lines
    assert lines[-1] == "Not measured, not shown: q1, q2."
