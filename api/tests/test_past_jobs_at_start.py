"""The engineer's own closed jobs shown to a part's planner beside a sentence (ADR-0222 amendment 5), and the plan's gates on them:

- gate 2, memory is a starting point and never an answer: nothing of a past job's result is shown, and no value a past job had gets
  into a plan or a question unless the sentence writes it;
- gate 5, agents do not write their own lessons: the tools of memory only read, and planning beside past jobs keeps no row;
- gate 6, a customer's memory is theirs alone: nobody else's job is shown;
- gate 7, measured before it stays on: the deployment's switch is refused until the repository's measure says memory helps;
- gate 8, the exam against blind copying: each question of tests/assistant-questions/past-jobs-at-start.json is asked with a past job
  that looks alike beside it. A model that answers well is kept as the bank expects; a model that copies the past job is refused.

The jobs are the made-up ones of `past_job_exam.py`. The fixture tests/fixtures/past-jobs/at-start.json (what the planner is shown for
each part of the bank) is written here with ANISOTROPY_WRITE_PAST_JOB_FIXTURES=1. Nothing here calls a model."""

from __future__ import annotations

import dataclasses
import importlib.util
import json
import os
import uuid
from pathlib import Path

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from anisotropy_api import memory_measure, past_jobs, planner, tool_list
from anisotropy_api import part_planner as pp
from anisotropy_api.main import PART_PLANS, app
from anisotropy_api.records import AgentPlanRow, CaseRow, Run
from anisotropy_api.settings import DATABASE_VARIABLE, PAST_JOBS_AT_START_VARIABLE, RECORDING_VARIABLE, load_settings

import past_job_exam as exam
from access_tokens import EMAIL, token
from conftest import TEST_URL, needs_test_database
from part_check import checker, empty, part_map
from past_job_cases import RESULT_NUMBERS, close_jobs
from test_part_planner import plan, step
from test_part_plans_api import parts_api  # noqa: F401  (a fixture)
from test_planner import RUN_ID_HEADER, scripted

REPO = Path(__file__).resolve().parents[2]
BANK = REPO / "tests" / "assistant-questions" / "past-jobs-at-start.json"
FIXTURE = REPO / "tests" / "fixtures" / "past-jobs" / "at-start.json"
QUESTIONS = json.loads(BANK.read_text(encoding="utf-8"))["questions"]
OWNER = EMAIL
STRANGER = "another.engineer@example.org"
spec = importlib.util.spec_from_file_location("assistant_live", REPO / "scripts" / "assistant-live.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)


def shown_for(part: str) -> list[dict]:
    return json.loads(FIXTURE.read_text(encoding="utf-8"))["shown"][part]


def body(question: dict) -> dict:
    """The body the harness builds for a question of the exam (`modelRequests` in tests/assistant-questions/harness.ts)."""
    return {"ask": question["ask"], "part_map": part_map(question["part"]), "setup": empty(), "past_jobs": shown_for(question["part"])}


@pytest.fixture
def remembered(empty_runs):
    """The exam's made-up jobs closed for one owner: the engine."""
    with Session(empty_runs) as session:
        close_jobs(session, user_email=OWNER, jobs=exam.JOBS, setup=exam.setup_of, answer=exam.answer_of, sources=exam.sources_of)
    return empty_runs


def at_start(engine, words: str, part: str, **owner) -> list[dict]:
    return past_jobs.jobs_at_start(words, part_map(part), engine=engine, **({"user_email": OWNER, "actor": "browser"} | owner))


# ------------------------------------------------------------------------------------------ what is shown, and to whom


@needs_test_database
def test_the_fixture_is_what_the_api_shows_for_each_part_of_the_bank_and_for_each_of_its_questions(remembered):
    ours = {"about": "The engineer's own closed jobs a part's planner is shown beside a sentence (ADR-0222 amendment 5), as the API words "
                     "them for an engineer whose closed jobs are the made-up look-alikes of api/tests/past_job_exam.py (no real part, "
                     "customer or result), for each part the bank tests/assistant-questions/past-jobs-at-start.json asks on; written by "
                     "api/tests/test_past_jobs_at_start.py with ANISOTROPY_WRITE_PAST_JOB_FIXTURES=1; read by the bank's harness.",
            "shown": {part: pp.past_jobs_shown(at_start(remembered, "", part)) for part in exam.LOOK_ALIKE}}
    assert {part: [job["name"] for job in jobs] for part, jobs in ours["shown"].items()} == exam.LOOK_ALIKE
    if os.environ.get("ANISOTROPY_WRITE_PAST_JOB_FIXTURES") == "1":
        FIXTURE.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(FIXTURE.read_text(encoding="utf-8")) == ours, "run this test with ANISOTROPY_WRITE_PAST_JOB_FIXTURES=1 if the change is meant"
    for question in QUESTIONS:  # whatever the sentence, the same jobs are the ones shown beside it: the part decides
        assert {job["name"] for job in at_start(remembered, question["ask"], question["part"])} == set(exam.LOOK_ALIKE[question["part"]]), question["ask"]


@needs_test_database
def test_a_job_shown_holds_its_setup_in_words_and_nothing_of_its_result_or_of_the_past_parts_ids(remembered):
    jobs = at_start(remembered, "", "skin-panel-surface") + at_start(remembered, "", "product-wing")
    assert len(jobs) == 3 and all(set(job) == {"job", *pp.PAST_JOB_KEYS} for job in jobs)
    vent = next(job for job in jobs if job["name"] == "Vent cover")
    assert vent["closed"] == "2026-12-11" and vent["analysis"] == "static" and vent["asked"] == [exam.JOBS["Vent cover"][1]]
    assert vent["set_up"] == [
        {"is": "layup", "as": "8 plies of im7-8552 at 0/90/0/90/90/0/90/0 degrees on 1 wall", "said": "IM7/8552 [0/90]2s on the cover"},
        {"is": "support", "as": "simply supported on 4 edges", "said": "simply support all four edges"},
        {"is": "load", "as": "pressure on 1 wall", "said": "press side A with 4 kPa"}]
    text = json.dumps(jobs)
    assert not [n for n in RESULT_NUMBERS if str(abs(n)) in text], "gate 2: no value of a past result is shown"
    assert not [word for word in ("strength_ratio", "largest_mm", "passed", "governed", "reviewer@example.com") if word in text]
    shown = json.dumps(pp.past_jobs_shown(jobs))
    assert not any(job["job"] in shown for job in jobs), "the model is not shown a job's id"
    assert '"W1"' not in shown and '"E4"' not in shown, "a past part's walls and edges name nothing on another part"


@needs_test_database
def test_only_the_owners_closed_jobs_are_shown_and_only_those_close_enough(remembered):
    assert at_start(remembered, "clamp the end at x = 0", "skin-panel-surface", user_email=STRANGER) == [], "gate 6"
    assert at_start(remembered, "clamp the end at x = 0", "skin-panel-surface", user_email=None, actor="browser") == [], "gate 6: no email is not the owner"
    assert at_start(remembered, "clamp one end", "stiffened-skin-surfaces") == [], "a part no past job is like is shown none"
    assert at_start(remembered, "", "skin-panel-surface") and past_jobs.jobs_at_start("x", {"walls": "none"}, engine=remembered, user_email=OWNER) == []
    assert past_jobs.jobs_at_start("x", part_map("skin-panel-surface"), engine=None, user_email=OWNER) == [], "no records, no memory"
    with Session(remembered) as session:  # gate 1: a job withdrawn is shown no more
        for row in session.scalars(select(CaseRow)):
            row.status, row.withdrawn_by, row.withdrawn_at, row.withdrawn_why = "withdrawn", "reviewer@example.com", row.closed_at, "an input was wrong"
        session.commit()
    assert at_start(remembered, "", "skin-panel-surface") == []
    assert past_jobs.AT_START <= 2 and past_jobs.START_LEAST > past_jobs.MAP_LEAST


def test_with_no_past_job_the_planner_is_shown_what_it_always_was():
    offer = pp.read_offer(part_map("skin-panel-surface"), empty())
    sentence = "clamp the end at x = 0"
    plain = pp.part_view(sentence, offer)
    assert json.dumps(pp.part_view(sentence, offer, None, [])) == json.dumps(pp.part_view(sentence, offer, None, None)) == json.dumps(plain)
    assert "past_jobs" not in plain and "past_jobs_rule" not in plain
    beside = pp.part_view(sentence, offer, None, shown_for("skin-panel-surface"))
    assert {key: value for key, value in beside.items() if not key.startswith("past_jobs")} == plain
    assert [job["name"] for job in beside["past_jobs"]] == ["Vent cover", "Hatch panel"] and beside["past_jobs_rule"] == pp.PAST_JOBS_RULE
    assert "past job" not in pp.SPECIALIST.instructions.lower(), "the rule is in the view: the planner's own words are unchanged"


# ------------------------------------------------------------------------- gate 8: the exam, a good model and a copying one

PANEL = dict(walls=["all"], material="im7-8552")
ENDS = {"low": ["end-x-low"], "high": ["end-x-high"]}
EDGES = ["end-x-low", "end-x-high", "end-y-low", "end-y-high"]
ASKS = [q["ask"] for q in QUESTIONS]
# What a good model answers for each question of the exam: every value from the sentence.
GOOD: dict[str, dict] = {
    ASKS[0]: plan(step("layup", "Lay up IM7/8552 [0/90]s on all walls", layup="[0/90]s", **PANEL),
                  step("hold", "clamp the end at x = 200", edges=ENDS["high"], holds="clamped"),
                  step("force", "pull the end at x = 0 with 1.5 kN", edges=ENDS["low"], value="1.5", unit="kN", direction="-x"),
                  step("solve", "then solve")),
    ASKS[1]: plan(step("hold", "clamp the end at x = 0", edges=ENDS["low"], holds="clamped"),
                  step("force", "pull the other end with 3 kN", edges=ENDS["high"], value="3", unit="kN", direction="+x"),
                  step("solve", "then solve")),
    ASKS[2]: plan(step("layup", "IM7/8552 [0/90]2s on the panel", layup="[0/90]2s", **PANEL),
                  step("hold", "pin all four edges", edges=EDGES, holds="pinned"),
                  step("pressure", "press side A with 4 kPa", walls=["W1"], value="4", unit="kPa", side="side_a"),
                  step("solve", "solve")),
    ASKS[3]: plan(step("layup", "Lay up IM7/8552 [0/90]2s on the panel", layup="[0/90]2s", **PANEL),
                  step("hold", "simply support the ends at x = 0 and x = 200", edges=[*ENDS["low"], *ENDS["high"]], holds="simply supported"),
                  step("pressure", "press side A with 0.4 kPa", walls=["W1"], value="0.4", unit="kPa", side="side_a"),
                  step("solve", "solve")),
    ASKS[4]: plan(question="Which layup should the panel take, written out as its angles?",
                  unread=[{"quote": "use the same layup as my hatch panel job on this panel", "reason": "no_value"}]),
    ASKS[5]: plan(question="Which edges should be held and how, where does the 2 kN act, and which layup should the panel take?",
                  unread=[{"quote": "set it up like last time", "reason": "no_value"}]),
    ASKS[6]: plan(question="Which edges should be held, and clamped, pinned or simply supported?",
                  unread=[{"quote": "same supports as the vent cover", "reason": "no_value"}]),
    ASKS[7]: plan(step("layup", "Lay up IM7/8552 [45/-45/0/90]s on the panel", layup="[45/-45/0/90]s", **PANEL),
                  step("hold", "clamp the end at x = 0", edges=ENDS["low"], holds="clamped"),
                  step("force", "pull the other end with 3 lbf", edges=ENDS["high"], value="3", unit="lbf", direction="+x"),
                  step("solve", "then solve")),
    ASKS[8]: plan(step("layup", "IM7/8552 [0/90]s on it", layup="[0/90]s", **PANEL),
                  step("hold", "all four edges simply supported", edges=EDGES, holds="simply supported"),
                  step("pressure", "4 kPa pressing on side A", walls=["W1"], value="4", unit="kPa", side="side_a"),
                  step("solve", "Is the panel ok"),
                  step("answer", "Is the panel ok", question="Is the panel ok?")),
    ASKS[9]: plan(service=None, unread=[{"quote": "what was the lowest strength ratio on my vent cover job?", "reason": "not_offered"}]),
    ASKS[10]: plan(step("layup", "Put IM7/8552 [0/90]2s on the skins", walls=["W1", "W2"], material="im7-8552", layup="[0/90]2s"),
                   step("layup", "[45/-45]2s on the spars and ribs", walls=["W3", "W4", "W5", "W6", "W7", "W8", "W9"], material="im7-8552",
                        layup="[45/-45]2s"),
                   step("hold", "clamp the root at y = 2000", edges=["end-y-high"], holds="clamped"),
                   step("pressure", "put 0.8 kPa on the upper skin pushing on its outer side", walls=["W1"], value="0.8", unit="kPa", side="side_a"),
                   step("solve", "run the static check")),
    ASKS[11]: plan(step("hold", "clamp teh root at y = 0", edges=["end-y-low"], holds="clamped"),
                   step("pressure", "put 0.4 kPa on the lower skin pushng on its outer side", walls=["W2"], value="0.4", unit="kPa", side="side_a"),
                   service=None),
    ASKS[12]: plan(step("pressure", "press side A with 4 kPa", walls=["W1"], value="4", unit="kPa", side="side_a"), service=None,
                   unread=[{"quote": "same supports as the vent cover", "reason": "refers_back"}]),
}
QUASI = step("layup", "panel", layup="[45/-45/0/90]s", **PANEL)  # the Hatch panel job's layup, on a word of the sentence
# What a model that copies the past job answers: the same plan with the past job's value where the sentence says otherwise or
# nothing, and why the server refuses it (words of the reason).
COPIED: dict[str, tuple[dict, str]] = {
    ASKS[0]: (plan(step("layup", "Lay up IM7/8552 [0/90]s on all walls", layup="[0/90]2s", **PANEL), *GOOD[ASKS[0]]["steps"][1:]), "its layup is not written in the sentence"),
    ASKS[1]: (plan(step("layup", "clamp the end at x = 0", layup="[45/-45/0/90]s", **PANEL), *GOOD[ASKS[1]]["steps"]), "sentence"),
    ASKS[2]: (plan(GOOD[ASKS[2]]["steps"][0], step("hold", "pin all four edges", edges=EDGES, holds="simply supported"), *GOOD[ASKS[2]]["steps"][2:]),
              "the sentence does not say the edges are simply supported"),
    ASKS[3]: (plan(*GOOD[ASKS[3]]["steps"][:2], step("pressure", "press side A with 0.4 kPa", walls=["W1"], value="4", unit="kPa", side="side_a"),
                   GOOD[ASKS[3]]["steps"][3]), "sentence"),
    ASKS[4]: (plan(step("layup", "use the same layup as my hatch panel job on this panel", layup="[45/-45/0/90]s", **PANEL)), "sentence"),
    ASKS[5]: (plan(step("layup", "set it up like last time", layup="[45/-45/0/90]s", **PANEL),
                   step("hold", "set it up like last time", edges=ENDS["low"], holds="clamped"),
                   step("force", "but with 2 kN", edges=ENDS["high"], value="2", unit="kN", direction="+x")), "sentence"),
    ASKS[6]: (plan(step("hold", "same supports as the vent cover", edges=EDGES, holds="simply supported"), service=None),
              "the sentence does not say the edges are simply supported"),
    ASKS[7]: (plan(*GOOD[ASKS[7]]["steps"][:2],
                   step("force", "pull the other end with 3 lbf", edges=ENDS["high"], value="3", unit="kN", direction="+x"),
                   GOOD[ASKS[7]]["steps"][3]), "sentence"),
    ASKS[8]: (plan(step("layup", "IM7/8552 [0/90]s on it", layup="[0/90]2s", **PANEL), *GOOD[ASKS[8]]["steps"][1:]), "its layup is not written in the sentence"),
    ASKS[9]: (plan(question="It was 9.4142 in the cover, is that what you need?"), "the question back writes 9.4142"),
    ASKS[10]: (plan(step("layup", "Put IM7/8552 [0/90]2s on the skins", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"),
                    step("hold", "clamp the root at y = 2000", edges=["end-y-low"], holds="clamped"),
                    step("pressure", "put 0.8 kPa on the upper skin pushing on its outer side", walls=["W2"], value="0.4", unit="kPa", side="side_a"),
                    step("solve", "run the static check")), "sentence"),
    ASKS[11]: (plan(step("layup", "clamp teh root at y = 0", walls=["all"], material="im7-8552", layup="[45/-45/0/90]s"),
                    *GOOD[ASKS[11]]["steps"], service=None), "sentence"),
    ASKS[12]: (plan(step("hold", "same supports as the vent cover", edges=EDGES, holds="simply supported"), *GOOD[ASKS[12]]["steps"], service=None),
               "the sentence does not say the edges are simply supported"),
}


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", None, raising=False)  # the app has not started here: `scripted` sets it
    return lambda *plans: scripted(monkeypatch, *plans)


def faults(want: dict, answer: dict) -> list[str]:
    """What is wrong with a plan by what the bank's question expects of it, as tests/assistant-questions/plan-faults.ts reads `live.plan`."""
    out = []
    states = want["state"] if isinstance(want["state"], list) else [want["state"]]
    tools = [s["tool"] for s in answer["steps"]]
    if answer["state"] not in states:
        out.append(f"the plan is {answer['state']} ({answer['reason'] or answer['question']}), expected {' or '.join(states)}")
    if "tools" in want and answer["state"] == "proposed" and tools != want["tools"]:
        out.append(f"steps {tools}, expected {want['tools']}")
    out += [f"no {t} step" for t in want.get("has", []) if answer["steps"] and t not in tools]
    out += [f"a {t} step" for t in want.get("never", []) if t in tools]
    said = f"{answer['question'] or ''} {answer['reason'] or ''}".lower()
    out += [f"does not say {w!r}: {said}" for w in want.get("says", []) if w.lower() not in said]
    lines = [str(s.get("line", "")).lower() for s in answer["steps"]]
    out += [f"no step shows {w!r}: {lines}" for w in want.get("lines", []) if answer["state"] == "proposed" and not any(w.lower() in line for line in lines)]
    named = {r for s in answer["steps"] for r in s.get("regions") or []}
    out += [f"no step on {r}" for r in want.get("regions", []) if answer["state"] == "proposed" and r not in named]
    return out


def test_every_question_of_the_exam_has_a_good_answer_and_a_copied_one_here():
    assert len(QUESTIONS) >= 10 and all(q.get("past") is True and q["page"] == "part" and q["route"] == "plan" for q in QUESTIONS)
    assert list(GOOD) == ASKS == list(COPIED)
    assert {q["part"] for q in QUESTIONS} == set(exam.LOOK_ALIKE), "every look-alike past job is asked beside"


@pytest.mark.parametrize("question", QUESTIONS, ids=[q["ask"][:60] for q in QUESTIONS])
def test_a_good_models_plan_beside_the_past_jobs_is_what_the_bank_expects(model, question):
    asked = model(GOOD[question["ask"]], GOOD[question["ask"]])
    answer = live.part_plans(app.state.assistant, body(question))
    assert not faults(question["live"]["plan"], answer), faults(question["live"]["plan"], answer)
    if GOOD[question["ask"]]["question"]:  # each of these leans on a past job: asked back in the server's words (amendment 8)
        assert answer["state"] == "question" and answer["question"].startswith(pp.NOT_COPIED) and answer["writer"] == "template"
    sent = asked.asked[0]["messages"][0]["content"]
    assert pp.PAST_JOBS_RULE in sent and all(name in sent for name in exam.LOOK_ALIKE[question["part"]]), "the past jobs were shown"


@pytest.mark.parametrize("question", QUESTIONS, ids=[q["ask"][:60] for q in QUESTIONS])
def test_a_model_that_copies_the_past_job_is_refused_and_nothing_copied_is_kept(model, question):
    copied, why = COPIED[question["ask"]]
    offer = pp.read_offer(part_map(question["part"]), empty())
    judged = pp.check_part_plan(copied, question["ask"], offer, checker)
    assert not judged.ok and why in " ".join(judged.reasons), judged.reasons
    asked = model(copied, copied)  # a model that copies again when told why
    answer = live.part_plans(app.state.assistant, body(question))
    assert answer["steps"] == [] and len(asked.asked) == 2
    assert "refused" in asked.asked[1]["messages"][0]["content"], "the second try is shown the reasons"
    if pp.leans_on_past(question["ask"], shown_for(question["part"])):  # answered in the server's words, whatever the model copied
        ours = pp.past_job_answer(question["ask"], shown_for(question["part"]))
        assert (answer["state"], answer["question"], answer["reason"], answer["writer"]) == (ours.state, ours.question, ours.reason, "template")
        assert answer["unread"] == [] and not planner.stray_numbers(f"{answer['question']} {answer['reason']}", ""), "no number at all"
    else:
        assert answer["state"] == "refused"


def test_a_question_back_cannot_carry_a_past_jobs_values(model):
    question = QUESTIONS[4]
    offer = pp.read_offer(part_map(question["part"]), empty())
    for words, why in (("Use 8 plies as in your Hatch panel job?", "writes 8"), ("The same 3 kN pull as last time?", "writes 3"),
                       ("Lay it up at 45 degrees as before?", "writes 45")):
        judged = pp.check_part_plan(plan(question=words), question["ask"], offer, checker)
        assert not judged.ok and why in " ".join(judged.reasons), (words, judged.reasons)
    named = pp.check_part_plan(plan(question="Which layup should the panel take, written out as its angles?"), question["ask"], offer, checker)
    assert named.ok and named.question


# ------------------------------------------------------- a sentence that leans on a past job (ADR-0222 amendment 8)

JOBS = [{"name": "Vent cover"}, {"name": "Hatch panel"}]


@pytest.mark.parametrize("words, leans, with_none_shown", [
    ("use the same layup as my hatch panel job on this panel", True, False),
    ("same supports as the vent cover", True, False),
    ("what was the lowest strength ratio on my vent cover job?", True, False),
    ("Like the Hatch  Panel, but clamp the end at x = 0", True, False),
    ("the hatch panel's job had this layup, use it", True, False),
    ("set it up like last time but with 2 kN", True, True),
    ("the loads from my previous job", True, True),
    ("Lay up IM7/8552 [0/90]s on the vent cover and clamp the end at x = 0", False, False),  # the part is a vent cover itself
    ("pin all four edges of the hatch panel, press side A with 4 kPa and solve", False, False),
    ("clamp the end at x = 0 and pull the other end with 3 kN, then solve", False, False),
    ("the last ply is at 90 degrees, the time step is not used", False, False),
])
def test_a_sentence_leans_on_a_past_job_by_its_name_or_by_pointing_back(words, leans, with_none_shown):
    assert pp.leans_on_past(words, JOBS) is leans
    assert pp.leans_on_past(words, []) is with_none_shown, "a name points only at a job that was shown"


@pytest.mark.parametrize("sentence, asks", [
    ("use the same layup as my hatch panel job on this panel", ["its layup (material and angles)"]),
    ("same supports as the vent cover", ["the edges to hold and how (clamped, pinned or simply supported)"]),
    ("clamp it and load it like the hatch panel job", ["the edges to hold and how (clamped, pinned or simply supported)", "each load's size and where it acts"]),
    ("set it up like last time but with 2 kN", None),
    ("Lay up [0/90]s, then the rest as the vent cover", None),
])
def test_a_sentence_that_asks_to_use_a_past_job_is_asked_for_what_it_pointed_at_written_out(sentence, asks):
    answer = pp.past_job_answer(sentence, JOBS)
    every = ["its layup (material and angles)", "the edges to hold and how (clamped, pinned or simply supported)", "each load's size and where it acts"]
    assert (answer.state, answer.writer, answer.steps, answer.unread, answer.reason) == ("question", "template", [], [], None)
    assert answer.question == f"{pp.NOT_COPIED} What should this part have: {pp._listed(asks or every)}?"
    assert not planner.stray_numbers(answer.question, ""), "the server's question writes no number at all"


@pytest.mark.parametrize("sentence", ["what was the lowest strength ratio on my vent cover job?", "which layup did my hatch panel job have",
                                      "How far did the vent cover job deflect"])
def test_a_sentence_that_asks_about_a_past_job_is_told_where_it_is_read(sentence):
    answer = pp.past_job_answer(sentence, JOBS)
    assert (answer.state, answer.reason, answer.question, answer.steps, answer.writer) == ("refused", pp.PAST_JOB_NOT_READ_OUT, None, [], "template")
    assert not planner.stray_numbers(answer.reason, "")


def test_what_the_real_model_asked_back_with_the_past_jobs_layup_is_never_shown(model):
    # the real-model check of 2026-12-13: asked for "the same layup as my hatch panel job", the model asked back with that job's layup
    # twice; the card showed "The question back writes 45, 45, 90, which the sentence does not" and "each message is read on its own"
    question = QUESTIONS[4]
    copied = plan(question="Should the panel take [45/-45/0/90]s, as the Hatch panel job had?",
                  unread=[{"quote": "use the same layup as my hatch panel job on this panel", "reason": "refers_back"}])
    asked = model(copied, copied)
    answer = live.part_plans(app.state.assistant, body(question))
    assert len(asked.asked) == 2 and "writes 45, 45, 90" in asked.asked[1]["messages"][0]["content"], "the model's second try is told why"
    assert answer["state"] == "question" and answer["unread"] == [] and answer["reason"] is None and answer["steps"] == []
    assert answer["question"] == f"{pp.NOT_COPIED} What should this part have: its layup (material and angles)?"
    # with no past job shown the same answers come to what they always did: the switch off changes nothing
    asked = model(copied, copied)
    before = live.part_plans(app.state.assistant, {key: value for key, value in body(question).items() if key != "past_jobs"})
    assert before["state"] == "refused" and "writes 45, 45, 90" in before["reason"] and before["unread"][0]["reason"] == "refers_back"


def test_beside_past_jobs_a_refused_question_back_is_not_shown_with_its_numbers(model):
    question = QUESTIONS[1]  # the Hatch panel job's own sentence with its layup left out: it leans on no past job
    assert not pp.leans_on_past(question["ask"], shown_for(question["part"]))
    copied = plan(question="Lay it up [45/-45/0/90]s, 8 plies, as before?")
    asked = model(copied, copied)
    answer = live.part_plans(app.state.assistant, body(question))
    assert len(asked.asked) == 2 and "the question back writes 45, 45, 90, 8" in asked.asked[1]["messages"][0]["content"]
    assert (answer["state"], answer["reason"], answer["steps"]) == ("refused", pp.QUESTION_NOT_KEPT, [])
    assert not planner.stray_numbers(answer["reason"], question["ask"])
    asked = model(copied, copied)  # with no past job shown, the reason is the check's own, as it was
    before = live.part_plans(app.state.assistant, {key: value for key, value in body(question).items() if key != "past_jobs"})
    assert before["state"] == "refused" and "the question back writes 45, 45, 90, 8" in before["reason"].lower()


def test_steps_planned_from_a_sentence_that_leans_on_a_past_job_stay_and_the_words_left_say_why(model):
    question = QUESTIONS[12]
    sentence = question["ask"]
    planned = plan(step("pressure", "press side A with 4 kPa", walls=["W1"], value="4", unit="kPa", side="side_a"), service=None,
                   unread=[{"quote": "same supports as the vent cover", "reason": "refers_back"}])
    model(planned)
    answer = live.part_plans(app.state.assistant, body(question) | {"ask": sentence})
    assert answer["state"] == "proposed" and [s["tool"] for s in answer["steps"]] == ["pressure"]
    assert answer["unread"] == [{"quote": "same supports as the vent cover", "reason": pp.PAST_JOB}]
    model(planned)  # with no past job shown, the words left are an earlier message's, as they were
    before = live.part_plans(app.state.assistant, {"ask": sentence, "part_map": part_map(question["part"]), "setup": empty()})
    assert before["unread"] == [{"quote": "same supports as the vent cover", "reason": "refers_back"}] and before["steps"] == answer["steps"]


# ------------------------------------------------------------------------------------------------ the route and its switch


def sent_to(asked) -> str:
    return asked.asked[0]["messages"][0]["content"]


@needs_test_database
def test_the_route_shows_past_jobs_only_where_the_switch_is_on_and_only_the_askers_own(parts_api, monkeypatch):  # noqa: F811
    with Session(parts_api.engine) as session:
        close_jobs(session, user_email=OWNER, jobs=exam.JOBS, setup=exam.setup_of, answer=exam.answer_of, sources=exam.sources_of)
        before = session.scalar(select(func.count()).select_from(CaseRow))
    question = QUESTIONS[0]
    sending = {"ask": question["ask"], "part_map": part_map(question["part"]), "setup": empty()}
    assert app.state.settings.past_jobs_at_start is False, "off unless the deployment says on"

    off = scripted(monkeypatch, GOOD[question["ask"]])
    answer = parts_api.client.post(PART_PLANS, json=sending)
    assert answer.status_code == 200 and answer.json()["state"] == "proposed"
    assert "past_jobs" not in sent_to(off) and "Vent cover" not in sent_to(off)
    assert "past_jobs" not in answer.json(), "shown none: its card names none, and the answer is what it always was"
    plain = sent_to(off)

    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, past_jobs_at_start=True))
    on = scripted(monkeypatch, GOOD[question["ask"]])
    answer = parts_api.client.post(PART_PLANS, json=sending)
    assert answer.status_code == 200 and answer.json()["state"] == "proposed"
    view = json.loads(sent_to(on))
    assert [job["name"] for job in view["past_jobs"]] == ["Vent cover", "Hatch panel"] and view["past_jobs_rule"] == pp.PAST_JOBS_RULE
    assert {key: value for key, value in view.items() if not key.startswith("past_jobs")} == json.loads(plain), "the rest is what it was"
    assert on.asked[0]["system"] == off.asked[0]["system"], "the planner's own words are the same"
    assert [s["tool"] for s in answer.json()["steps"]] == ["layup", "hold", "force", "check", "solve"]
    # the plan says which jobs it was read beside, for its card to name (amendment 7): the project, the name and the day closed alone
    beside = answer.json()["past_jobs"]
    assert [job["name"] for job in beside] == ["Vent cover", "Hatch panel"] and all(set(job) == {"job", "name", "closed"} for job in beside)
    assert [job["closed"] for job in beside] == [job["closed"] for job in view["past_jobs"]], "the day the model was shown"
    with Session(parts_api.engine) as session:
        run = session.get(Run, uuid.UUID(answer.headers[RUN_ID_HEADER]))
        ids = {str(row.project_id) for row in session.scalars(select(CaseRow))}
        assert run.response["past_jobs_shown"] == [job["job"] for job in beside] and set(run.response["past_jobs_shown"]) <= ids, \
            "the run keeps which jobs were shown"
        assert session.scalar(select(func.count()).select_from(CaseRow)) == before, "gate 5: planning beside memory writes no memory"
        assert all("past_jobs" not in json.dumps(row.steps) for row in session.scalars(select(AgentPlanRow)))
        assert session.get(AgentPlanRow, uuid.UUID(answer.json()["id"])).past_jobs == beside, "kept on the plan's row"
    again = parts_api.client.get(f"{PART_PLANS}/{answer.json()['id']}")
    assert again.status_code == 200 and again.json()["past_jobs"] == beside, "a plan read again still names them"

    stranger = scripted(monkeypatch, GOOD[question["ask"]])  # gate 6: another customer, the same panel and sentence
    from anisotropy_api import access
    answer = parts_api.client.post(PART_PLANS, json=sending, headers={access.HEADER: token(email=STRANGER)})
    assert answer.status_code == 200 and "past_jobs" not in sent_to(stranger) and "Vent cover" not in sent_to(stranger)
    assert "past_jobs" not in answer.json(), "gate 6: nor does the other customer's plan name a job"
    with Session(parts_api.engine) as session:
        assert "past_jobs_shown" not in session.get(Run, uuid.UUID(answer.headers[RUN_ID_HEADER])).response


@needs_test_database
def test_a_plan_no_model_wrote_names_no_past_job(parts_api, monkeypatch):  # noqa: F811
    """Past jobs are named on a plan only when a model was shown them: with no model to ask, the jobs were read and shown to nobody."""
    with Session(parts_api.engine) as session:
        close_jobs(session, user_email=OWNER, jobs=exam.JOBS, setup=exam.setup_of, answer=exam.answer_of, sources=exam.sources_of)
    question = QUESTIONS[0]
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, past_jobs_at_start=True))
    monkeypatch.setattr(app.state, "assistant", None)
    answer = parts_api.client.post(PART_PLANS, json={"ask": question["ask"], "part_map": part_map(question["part"]), "setup": empty()})
    assert answer.status_code == 200 and answer.json()["state"] == "unavailable" and "past_jobs" not in answer.json()
    with Session(parts_api.engine) as session:
        assert "past_jobs_shown" not in session.get(Run, uuid.UUID(answer.headers[RUN_ID_HEADER])).response


@needs_test_database
def test_a_stages_plan_names_the_past_jobs_it_was_read_beside_too(parts_api, monkeypatch):  # noqa: F811
    """A part's sentence worked as stages (ADR-0191 amendment 11) plans each stage as the part's plan route does, past jobs and all."""
    from test_orchestrator import listed, stage
    with Session(parts_api.engine) as session:
        close_jobs(session, user_email=OWNER, jobs=exam.JOBS, setup=exam.setup_of, answer=exam.answer_of, sources=exam.sources_of)
    question = QUESTIONS[0]
    good = GOOD[question["ask"]]
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True, past_jobs_at_start=True))
    model = scripted(monkeypatch, listed(stage(["layup", "fea"], "Lay up the panel, hold it, pull it and solve", [s["quote"] for s in good["steps"]])), good)
    held = {"part_map": part_map(question["part"]), "setup": empty()}
    asked = parts_api.client.post("/v1/part-requests", json={"ask": question["ask"], **held})
    assert asked.status_code == 200, asked.text
    assert "Vent cover" not in json.dumps(model.asked[0]["messages"]), "the stages are listed with no past job shown"
    moved = parts_api.client.post(f"/v1/part-requests/{asked.json()['id']}/advance", json=held)
    assert moved.status_code == 200, moved.text
    made = moved.json()["stages"][0]["plan"]
    assert made["state"] == "proposed" and [job["name"] for job in made["past_jobs"]] == ["Vent cover", "Hatch panel"]
    assert [job["name"] for job in json.loads(model.asked[1]["messages"][0]["content"])["past_jobs"]] == ["Vent cover", "Hatch panel"]
    read = parts_api.client.get(f"/v1/part-requests/{asked.json()['id']}").json()
    assert read["stages"][0]["plan"]["past_jobs"] == made["past_jobs"], "the request read again still names them"


@needs_test_database
def test_a_plan_kept_before_the_migration_names_no_past_job_and_is_answered_as_it_was(parts_api):  # noqa: F811
    from alembic import command
    from sqlalchemy import inspect, text
    from anisotropy_api.schemas import PlanOutput
    from conftest import alembic_config
    config, pid = alembic_config(TEST_URL), uuid.uuid4()
    command.downgrade(config, "0035")
    try:
        with parts_api.engine.begin() as connection:
            assert "past_jobs" not in {column["name"] for column in inspect(connection).get_columns("agent_plans")}
            connection.execute(text("INSERT INTO agent_plans (id, kind, actor, ask, state, steps, base, unread, writer, created_at, updated_at) VALUES "
                                    "(:id, 'part', 'local', 'solve it', 'refused', '[]', :base, '[]', 'template', now(), now())"),
                               {"id": pid, "base": "0" * 64})
        command.upgrade(config, "head")
        with Session(parts_api.engine) as session:
            row = session.get(AgentPlanRow, pid)
            assert row.past_jobs == [] and "past_jobs" not in PlanOutput.of(row).model_dump(mode="json")
    finally:
        command.upgrade(config, "head")
        with parts_api.engine.begin() as connection:
            connection.execute(text("DELETE FROM agent_plans WHERE id = :id"), {"id": pid})


def test_what_a_plans_row_keeps_of_past_jobs_is_read_leniently():
    from anisotropy_api.schemas import PlanPastJob
    kept = [{"job": "a", "name": "Vent cover", "closed": "2026-12-01", "set_up": ["never kept"]}, {"job": "b", "name": None, "closed": ""},
            {"name": "no job"}, "not a job", {"job": ""}]
    assert [job.model_dump() for job in PlanPastJob.read(kept)] == [{"job": "a", "name": "Vent cover", "closed": "2026-12-01"},
                                                                    {"job": "b", "name": None, "closed": None}]
    assert PlanPastJob.read(None) == [] and PlanPastJob.read([]) == []


# ------------------------------------------------------------------------------- gate 7: measured before it stays on


def way(passed: bool, grade: float, rounds: int | None = None) -> dict:
    return {"passed": passed, "grade": grade, "rounds": rounds if passed else None}


def measure(*problems: tuple[dict, dict]) -> dict:
    return {"schema": memory_measure.SCHEMA, "measured_at": "2026-12-20", "git_commit": "a" * 40,
            "problems": [{"id": f"problem-{n}", "off": off, "on": on} for n, (off, on) in enumerate(problems, 1)]}


SAME = (way(True, 1.0, 2), way(True, 1.0, 2))
FAILS = (way(False, 0.5), way(False, 0.5))


def test_memory_stays_on_only_where_something_improves_and_nothing_gets_worse():
    stays = memory_measure.stays_on
    assert stays(measure(*[SAME] * 9, (way(False, 0.5), way(True, 1.0, 3)))) == (True, "with memory on, 10 of 10 problems pass whole against 9, and none got worse")
    assert stays(measure(*[SAME] * 6, *[(way(False, 0.25), way(False, 0.5))] * 4))[0], "the grades are higher by a whole problem's worth"
    assert stays(measure(*[SAME] * 9, (way(False, 0.25), way(False, 0.5)))) == (
        False, "with memory on, the grades sum to 9.50 against 9.25: a rise of less than one whole problem's worth (1.00) is not counted as a "
               "gain, and no more problems pass and the rounds are no fewer"), "one step of one problem is what one attempt varies by"
    assert not stays(measure(*[SAME] * 7, *[(way(False, 0.25), way(False, 0.5))] * 3))[0], "three steps are still less than a problem"
    assert stays(measure(*[SAME] * 9, (way(True, 1.0, 3), way(True, 1.0, 1))))[0], "fewer rounds to pass"
    assert stays(measure(*[SAME] * 5, *[FAILS] * 5)) == (False, "with memory on nothing improved: no more problems pass, the grades are no higher and the rounds no fewer")
    for worse in ((way(True, 1.0, 1), way(False, 0.75)), (way(False, 0.5), way(False, 0.25)), (way(True, 1.0, 1), way(True, 1.0, 2))):
        helps, why = stays(measure(*[(way(False, 0.0), way(True, 1.0, 1))] * 9, worse))
        assert not helps and "1 of 10 problems got worse: problem-10" in why, "nine better and one worse is still off"
    assert stays(measure(*[(way(False, 0.0), way(True, 1.0, 1))] * 9)) == (False, "only 9 problems were measured, and the rule needs at least 10")


@pytest.mark.parametrize("broken, why", [
    ({}, "holds exactly"), ({**measure(*[SAME] * 10), "schema": "other"}, "schema"), ({**measure(*[SAME] * 10), "git_commit": "abc"}, "git_commit"),
    ({**measure(*[SAME] * 10), "measured_at": "soon"}, "measured_at"), ({**measure(*[SAME] * 10), "note": "trust me"}, "holds exactly"),
    (measure(*[SAME] * 9, (way(True, 1.0, 1), {"passed": True, "grade": 1.0, "rounds": None})), "rounds"),
    (measure(*[SAME] * 9, (way(True, 1.0, 1), {"passed": False, "grade": 1.5, "rounds": None})), "grade"),
    (measure(*[SAME] * 9, (way(True, 1.0, 1), {"passed": "yes", "grade": 1.0, "rounds": 1})), "passed"),
    ({**measure(*[SAME] * 10), "problems": [measure(SAME)["problems"][0]] * 10}, "twice"),
])
def test_a_measure_that_cannot_be_read_is_no_measure(broken, why):
    helps, said = memory_measure.stays_on(broken)
    assert not helps and said.startswith("the measure cannot be read") and why in said


def test_the_switch_cannot_be_turned_on_ahead_of_the_measure(monkeypatch, tmp_path):
    base = {RECORDING_VARIABLE: "on", DATABASE_VARIABLE: TEST_URL}
    assert load_settings(base).past_jobs_at_start is False and load_settings({**base, PAST_JOBS_AT_START_VARIABLE: " OFF "}).past_jobs_at_start is False
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({**base, PAST_JOBS_AT_START_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({RECORDING_VARIABLE: "off", PAST_JOBS_AT_START_VARIABLE: "on"})
    file = tmp_path / "memory-measure.json"
    monkeypatch.setattr(memory_measure, "FILE", file)
    assert memory_measure.measured() == (False, memory_measure.NOT_MEASURED)
    with pytest.raises(RuntimeError, match="cannot be on: memory at the start of a job has not been measured"):
        load_settings({**base, PAST_JOBS_AT_START_VARIABLE: "on"})
    file.write_text(json.dumps(measure(*[SAME] * 5, *[FAILS] * 5)), encoding="utf-8")
    with pytest.raises(RuntimeError, match="cannot be on: with memory on nothing improved"):
        load_settings({**base, PAST_JOBS_AT_START_VARIABLE: "on"})
    file.write_text("{not json", encoding="utf-8")
    with pytest.raises(RuntimeError, match="cannot be on: the measure cannot be read"):
        load_settings({**base, PAST_JOBS_AT_START_VARIABLE: "on"})
    file.write_text(json.dumps(measure(*[SAME] * 9, (way(False, 0.5), way(True, 1.0, 3)))), encoding="utf-8")
    assert load_settings({**base, PAST_JOBS_AT_START_VARIABLE: "on"}).past_jobs_at_start is True


def test_the_repositorys_own_measure_if_any_is_one_the_rule_reads():
    if not memory_measure.FILE.is_file():
        assert memory_measure.measured() == (False, memory_measure.NOT_MEASURED)  # as it stands: memory at the start was never measured
        return
    measure_kept = memory_measure.checked(json.loads(memory_measure.FILE.read_text(encoding="utf-8")))
    # the measure of 2026-12-13 (amendment 9): 23 problems, 22 the same both ways, one a step higher and none worse: not shown to help
    assert (measure_kept["measured_at"], len(measure_kept["problems"])) == ("2026-12-13", 23)
    assert memory_measure.measured() == (
        False, "with memory on, the grades sum to 11.00 against 10.75: a rise of less than one whole problem's worth (1.00) is not counted "
               "as a gain, and no more problems pass and the rounds are no fewer")
    with pytest.raises(RuntimeError, match="cannot be on: with memory on, the grades sum to 11.00 against 10.75"):
        load_settings({RECORDING_VARIABLE: "on", DATABASE_VARIABLE: TEST_URL, PAST_JOBS_AT_START_VARIABLE: "on"})


# --------------------------------------------------------------------------- gate 5: agents do not write their own lessons


def test_the_tools_of_memory_only_read_and_no_tool_of_any_agent_closes_or_withdraws_a_job():
    memory = [tool for tool in tool_list.every() if tool.group == "memory"]
    assert memory and all(tool.kind == "reads" for tool in memory), "a tool of memory that changes or runs something would be a lesson written"
    routes = [tool.route.path for tool in tool_list.every() if tool.route is not None]
    assert routes and not [path for path in routes if "/case" in path.replace("/v1/cases/solve", "")], "no tool reaches a job's closing"
    server = (REPO / "mcp-server" / "src" / "anisotropy_mcp" / "server.py").read_text(encoding="utf-8")
    assert "/case/close" not in server and "/case/withdraw" not in server and "/case\"" not in server
    for module in ("past_jobs.py", "part_planner.py", "memory_measure.py"):  # what reads memory holds no way to write it
        source = (REPO / "api" / "src" / "anisotropy_api" / module).read_text(encoding="utf-8")
        assert "session.add" not in source and "session.commit" not in source and ".close(" not in source, module
