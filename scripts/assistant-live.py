"""The real-model check of the assistant (ADR-0121, check 2): every question of the banks that a model reads on the hosted site is put to
the API's own readers with the site's model, the page's answer is drawn from what they return, and a small judge model grades the
answers a bank describes in words. The orchestrator's questions (ADR-0191 amendment 1) are put to its two calls as the API makes them
and graded by code first (`scripts/orchestrator_bank.py`), and so are the Report agent's (ADR-0192, `scripts/report_bank.py`). Questions an
MCP client answers with our tools go through `assistant-live-mcp.py`. The report says,
feature by feature, what holds, what is weak and what fails, and what changed since the last run.

What keeps it cheap: an answer is stored under the exact request, so a run pays only for requests whose question, instructions, schema
or model changed since the last; the rest go in one batch at half price, with the instructions cached; the judge is the small model;
and the run stops before it would pass its budget. `--now` sends everything at once at full price instead, for a report in minutes
rather than when the batch ends. `--dry-run` counts the requests still to pay for and sends nothing.

    uv run --project api python scripts/assistant-live.py [--features coupon-setup,result-values] [--budget 0.5] [--now] [--no-mcp] [--dry-run]

It needs ANTHROPIC_API_KEY. The GitHub workflow "Assistant check" runs it by hand, before a feature is merged.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import orchestrator_bank  # noqa: E402
import part_start_bank  # noqa: E402
import plate_reading_bank  # noqa: E402
import repair_reading_bank  # noqa: E402
import report_bank  # noqa: E402
import size_study_bank  # noqa: E402
import verification_bank  # noqa: E402
from assistant_live_common import JUDGE_MODEL, VERDICTS, OverBudget, Spend, Store, judge_request, key_of, reply, resolve, site_model, site_setting  # noqa: E402

READERS_MODEL = site_model()  # the hosted site's (wrangler.jsonc)
CLIENT_MODEL = "claude-sonnet-5-5"  # stands in for an engineer's own assistant on the MCP server
JUDGE_KEEPS = 0.001  # dollars the MCP half leaves for each answer the judge may still grade in a batch, twice what one is estimated at


def readers_models() -> tuple[str, dict[str, str]]:
    """The model the readers ask, and the calls the site asks of another one (its planning, ADR-0225 amendment 3). A run that names a
    model asks every call of it, so that a new model is checked whole."""
    from anisotropy_api.settings import feature_models

    named = os.environ.get("ANISOTROPY_ASSISTANT_MODEL")
    return (named, {}) if named else (READERS_MODEL, feature_models({"ANISOTROPY_FEATURE_MODELS": site_setting("ANISOTROPY_FEATURE_MODELS") or ""}))


def site_readers(client: Any) -> Any:
    """The API's readers as the site sets them, at standard speed: fast mode changes only how soon the same model answers."""
    from anisotropy_api.assistant import ClaudeAssistant

    model, models = readers_models()
    return ClaudeAssistant(model, client=client, models=models)


class Capture(Exception):
    """Raised inside the API by the stand-in client for a request with no stored answer: the run collects it, asks, and asks the API again."""

    def __init__(self, key: str, params: dict[str, Any]):
        super().__init__(key)
        self.key, self.params = key, params


class StoredModel:
    """Stands in for the Anthropic client inside the API's readers: answers each request from the store, or captures it."""

    def __init__(self, store: Store):
        self.store = store
        self.messages = self

    @property
    def beta(self) -> StoredModel:
        return self

    def create(self, **params: Any) -> Any:
        key = key_of(params)
        self.store.used.add(key)
        answer = self.store.get(key)
        if answer is None:
            raise Capture(key, params)
        return reply(answer)


def node(script: str, *args: str) -> Any:
    out = subprocess.run(["npx", "tsx", f"tests/assistant-questions/{script}", *args], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(out.stdout)


def part_plans(assistant: Any, body: dict[str, Any], by_stages: bool = False) -> dict[str, Any]:
    """The plan `POST /v1/part-plans` would answer for a sentence on a part (ADR-0171), in the keys of its answer the page reads, from the
    body the part's page sends (`{ask, part_map, setup}`, with the `damaged` part it holds, ADR-0237, and the places clicked for it, `picks`, ADR-0255): the map and the setup checked first, as the route checks them, then one call to
    the model and one more with the reasons. The setup's own check runs in this process from its file (`part_setup_check.py`), in the
    API's environment with no fea environment, where the route runs it in a process of the fea package's own. The route keeps the plan in
    the database, which this run has none of; nothing is kept, approved or solved. A body with `past_jobs` (a question of the exam
    against blind copying, ADR-0222 amendment 5) is planned with those jobs shown, as the route shows the ones it finds.

    With `by_stages` (ADR-0206 amendment 11) the sentence is worked as a part's request works it with `ANISOTROPY_AGENTS_PLAN=on`: the
    orchestrator lists its stages, and each working stage is planned by its agents alone on the setup the stages before it leave (their
    changes made as an approval makes them). The answer is the stages' steps in order as one plan, numbered through, so the bank's
    expectations are read against it as against one plan; a stage that asks back or is refused ends it there with that state."""
    from anisotropy_api import orchestrator, part_clicks, part_damage_plan, part_planner, planner
    from part_setup_check import checker

    part_map, setup, damaged = body["part_map"], body["setup"], body.get("damaged")
    try:
        checker(part_planner.nameless(part_map), setup)
        # the places clicked are written into the sentence first, as the route writes them; one that cannot be told is asked with no model
        read = part_clicks.read(body.get("picks"), part_map, body["ask"], body.get("since", 0))
        offer = part_planner.with_clicks(part_planner.read_offer(part_map, setup, damaged), read.clicks)
    except (part_planner.CheckRefused, part_planner.PartPlanRefused) as exc:
        raise RuntimeError(f"/v1/part-plans would answer 422: {exc}") from exc
    base = part_planner.part_digest(part_map, setup)
    if read.question or read.refused:
        return {"kind": "part", "state": "question" if read.question else "refused", "steps": [], "done": [], "base": base, "question": read.question,
                "unread": [], "reason": read.refused, "writer": "template", "model": None}
    past = body.get("past_jobs")  # a question of the exam against blind copying: the jobs the route would find and show (ADR-0222 am. 5)
    if not by_stages:
        made = part_planner.make_part_plan(assistant, read.sentence, offer, checker, [], None, past)
        return {"kind": "part", "state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps),
                "base": base, "question": made.question, "unread": made.unread, "reason": made.reason,
                "writer": made.writer, "model": made.model}
    listed = part_damage_plan.stages_known(read.sentence, offer) or orchestrator.make_stages(assistant, read.sentence, "part", [], damaged=damaged)
    answer = {"kind": "part", "state": listed.state, "steps": [], "done": [], "base": base, "question": listed.question, "unread": [],
              "reason": listed.reason, "writer": listed.writer, "model": listed.model, "stages": [list(s["agents"]) for s in listed.stages]}
    if listed.state != "staged":
        return answer
    steps: list[dict[str, Any]] = []
    for stage in listed.stages:
        mine = part_clicks.carried(body.get("picks"), part_map, orchestrator.sentence_of(stage["words"]), read.sentence)

        def plan_it(stage: dict[str, Any] = stage, mine: Any = mine, setup: Any = setup) -> Any:
            with planner.given_back(stage.pop("given_back", None)):
                return part_planner.make_part_plan(assistant, mine.sentence, part_planner.with_clicks(part_planner.read_offer(part_map, setup, damaged), mine.clicks),
                                                   checker, [], stage["agents"], past)

        made = plan_it()
        # a stage whose agents have no tool for words it carries is given its agents again and planned once more, as the route does
        # (ADR-0237 amendment 9); a plan refused for anything else is not planned again here, so a bank's question shows it
        left = orchestrator.left_undone(made)
        if left and orchestrator.plan_again(stage, [], made.reason) and orchestrator.agents_again(assistant, stage, left, "part", [], damaged=damaged):
            made = plan_it()
        answer.update(state=made.state, question=made.question, reason=made.reason, writer=made.writer, model=made.model)
        answer["unread"] = [*answer["unread"], *made.unread]
        if made.state != "proposed":
            break
        before = len(steps)
        steps.extend([{**step, "n": before + i} for i, step in enumerate(made.steps, start=1)])
        setup, _ = part_planner.change_part_setup(setup, part_planner.changes_of(made.steps))
    return {**answer, "steps": steps, "done": planner.done_lines(steps)}


def coupon_plans(assistant: Any, body: dict[str, Any]) -> dict[str, Any]:
    """The plan `POST /v1/workspace/plans` would answer, in the keys of its answer the page reads: one call, one more with the reasons
    (ADR-0144), and the sentence's cases with the one this plan sets up when it states several (amendment 5), which the bank's `cases`
    and `case` are checked against."""
    from anisotropy_api import planner

    made = planner.make_plan(assistant, body["ask"], body["content"], [])
    return {"state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps), "question": made.question, "unread": made.unread,
            "reason": made.reason, "writer": made.writer, "model": made.model, "cases": made.cases, "case": made.case}


def ask_readers(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool,
                agents_plan: bool = False) -> tuple[dict[str, list], dict[str, Any]]:
    """Each question's requests through the API, in the page's order: a question of the results first, the setup's proposals only when
    that reading kept nothing. A sentence of a change and a run goes to the planner (ADR-0144) as the plans route calls it, on the setup the
    page holds: the route itself keeps the project in the database, which this run has none of, and nothing is approved or run. A sentence
    on a part goes to the part's planner with the map and the setup the part's page sends (`part_plans`, ADR-0121 amendment 12).
    Returns the readings by question; on a dry run, none, and the first round's requests still to pay for."""
    from fastapi.testclient import TestClient

    from anisotropy_api import draft, planner
    from anisotropy_api.main import app

    model = StoredModel(store)
    app.state.assistant = site_readers(model)
    api = TestClient(app, headers={"X-Anisotropy-Actor": "studio"})  # no lifespan: nothing recorded, no database

    def drafts(body: dict[str, Any]) -> dict[str, Any]:
        """The first draft the route would answer (ADR-0163), on the templates a founder is offered: one call, one more with the reasons."""
        made = draft.make_draft(app.state.assistant, body["ask"], draft.starts(plates=True), True, [])
        return {"kind": "draft", "state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps), "question": made.question,
                "unread": made.unread, "reason": made.reason, "writer": made.writer, "model": made.model}

    def repair_plans(body: dict[str, Any]) -> dict[str, Any]:
        """The plan `POST /v1/workspace/repair-plans` would answer for a sentence on the repair the page holds: the engine reads the
        description first, as the route does, then one call, one more with the reasons (ADR-0144 build step 5), and the sentence's cases
        with the one this plan sets up when it states several (amendment 7). Nothing is kept."""
        from anisotropy_engine.repair import repair_from_dict

        from anisotropy_api import planner_kinds

        try:
            if body["repair"]:  # none is stated yet in a new conversation (ADR-0136 amendment 10)
                repair_from_dict(dict(body["repair"]))
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise RuntimeError(f"/v1/workspace/repair-plans would answer 422: {exc}") from exc
        made = planner_kinds.make_repair_plan(app.state.assistant, body["ask"], dict(body["repair"]), [], list(body.get("cases_done") or []))
        return {"kind": "repair", "state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps), "question": made.question,
                "unread": made.unread, "reason": made.reason, "writer": made.writer, "model": made.model, "cases": made.cases, "case": made.case}

    def joint_plans(body: dict[str, Any]) -> dict[str, Any]:
        """The plan `POST /v1/workspace/joint-plans` would answer for a sentence on the joint the page holds: the engine reads the table
        first, as the route does, then one call, one more with the reasons (ADR-0184 amendment 2). Nothing is kept."""
        from anisotropy_engine.joint import joint_from_dict

        from anisotropy_api import joint_planner

        try:
            if body["joint"]:  # none is stated yet in a new conversation (amendment 31)
                joint_from_dict(dict(body["joint"]))
        except (ValueError, TypeError, KeyError, AttributeError) as exc:
            raise RuntimeError(f"/v1/workspace/joint-plans would answer 422: {exc}") from exc
        made = joint_planner.make_joint_plan(app.state.assistant, body["ask"], dict(body["joint"]), [])
        return {"kind": "joint", "state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps), "question": made.question,
                "unread": made.unread, "reason": made.reason, "writer": made.writer, "model": made.model}

    def bolted_plans(body: dict[str, Any]) -> dict[str, Any]:
        """The plan `POST /v1/workspace/bolted-plans` would answer for a sentence on the bolted joint a conversation holds (ADR-0236):
        one call, one more with the reasons. Nothing is kept."""
        from anisotropy_api import bolted_planner

        made = bolted_planner.make_bolted_plan(app.state.assistant, body["ask"], dict(body["bolted"]), [])
        return {"kind": "bolted", "state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps), "question": made.question,
                "unread": made.unread, "reason": made.reason, "writer": made.writer, "model": made.model}

    def scarf_plans(body: dict[str, Any]) -> dict[str, Any]:
        """The plan `POST /v1/workspace/scarf-plans` would answer for a sentence on the scarf a conversation holds (ADR-0243 amendment 2), as above."""
        from anisotropy_api import scarf_planner

        made = scarf_planner.make_scarf_plan(app.state.assistant, body["ask"], dict(body["scarf"]), [])
        return {"kind": "scarf", "state": made.state, "steps": made.steps, "done": planner.done_lines(made.steps), "question": made.question,
                "unread": made.unread, "reason": made.reason, "writer": made.writer, "model": made.model}

    def post(request: dict[str, Any]) -> dict[str, Any]:
        if request["reader"] == "plans":
            return coupon_plans(app.state.assistant, request["body"])
        if request["reader"] == "repair-plans":
            return repair_plans(request["body"])
        if request["reader"] == "joint-plans":
            return joint_plans(request["body"])
        if request["reader"] == "bolted-plans":
            return bolted_plans(request["body"])
        if request["reader"] == "scarf-plans":
            return scarf_plans(request["body"])
        if request["reader"] == "drafts":
            return drafts(request["body"])
        if request["reader"] == "part-plans":
            return part_plans(app.state.assistant, request["body"], by_stages=agents_plan)
        response = api.post(f"/v1/workspace/{request['reader']}", json=request["body"])
        if response.status_code != 200:
            raise RuntimeError(f"/v1/workspace/{request['reader']} answered {response.status_code}: {response.text[:300]}")
        return response.json()

    readings: dict[str, list] = {q["id"]: [] for q in questions}
    pending = [(q, 0) for q in questions if q["requests"]]
    while pending:
        # a reader that asks twice is captured again on the replay; a part's sentence worked by its stages asks once or twice for the
        # list and for each stage, each call found only once the one before it is answered
        for _ in range(16 if agents_plan else 3):
            wanted: dict[str, dict[str, Any]] = {}
            for q, i in pending:
                try:
                    post(q["requests"][i])
                except Capture as capture:
                    wanted[capture.key] = capture.params
            if dry:
                return readings, {k: p for k, p in wanted.items() if store.get(k) is None}
            if not wanted:
                break
            resolve(client, wanted, store, spend, batch=batch)
        following = []
        for q, i in pending:
            request = q["requests"][i]
            try:
                response = post(request)
                readings[q["id"]].append({"reader": request["reader"], "response": response})
            except Capture:
                readings[q["id"]].append({"reader": request["reader"], "response": None, "error": "the model gave no answer in this run"})
                continue
            nothing = response.get("request") is None and not response.get("question")
            if request["reader"] == "result-questions" and nothing and i + 1 < len(q["requests"]):
                following.append((q, i + 1))
        pending = following
    return readings, {}


def orchestrator_answer(assistant: Any, question: dict[str, Any]) -> dict[str, Any]:
    """What the orchestrator makes of a bank question, as the requests route would (ADR-0191): for a sentence, its list of stages, a
    question back or a refusal, after one call and one more with the reasons; for a stage that waited on a result, what it does once
    the bank's facts are there. Nothing is kept, planned or run: the route keeps a request in the database, which this run has none of."""
    from anisotropy_api import orchestrator, part_start

    if question["route"] == "stages":
        held = question.get("part_held", True)
        # before a part is held, the library's designs close to the sentence are shown as the requests route shows them (ADR-0215 am. 3)
        designs = None if held or question["project"] != "part" else part_start.library_for(question["ask"])[0]
        return orchestrator_bank.staged_as_got(orchestrator.make_stages(assistant, question["ask"], question["project"], [], held,
                                                                         sized=question.get("sized", False), designs=designs,
                                                                         damaged=question.get("damaged")))
    stages = orchestrator_bank.given_stages(question, orchestrator.check_stages)
    chosen, reason = orchestrator.make_next(assistant, question["ask"], stages, len(stages), [])
    return orchestrator_bank.next_as_got(chosen, reason)


def orchestrator_shown(question: dict[str, Any], got: dict[str, Any] | None) -> str:
    if got is None:
        return "the model gave no answer in this run"
    if question["route"] == "stages":
        return orchestrator_bank.shown_stages(got)
    if got.get("reason"):
        return f"refused: {got['reason']}"
    return f"{got['action']}: " + (f"[{'; '.join(got['words'])}]" if got["action"] == "go" else f"because “{got['because']}”")


def orchestrator_faults(question: dict[str, Any], got: dict[str, Any] | None) -> list[str]:
    if got is None:
        return ["the model gave no answer in this run"]
    if question["route"] == "stages":
        return orchestrator_bank.stages_faults(question["live"]["stages"], got)
    return orchestrator_bank.next_faults(question["live"]["next"], got)


def ask_orchestrator(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each of the orchestrator's questions through its own call, with the site's model at the effort its file sets. Returns what it
    chose by question (none where the model gave no answer); on a dry run, the first round's requests still to pay for."""
    assistant = site_readers(StoredModel(store))
    answers: dict[str, Any] = {q["id"]: None for q in questions}
    for _ in range(3):  # a list refused by the checks is asked once more with the reasons, captured on the replay
        wanted: dict[str, dict[str, Any]] = {}
        for q in questions:
            try:
                answers[q["id"]] = orchestrator_answer(assistant, q)
            except Capture as capture:
                wanted[capture.key] = capture.params
        if dry:
            return answers, {k: p for k, p in wanted.items() if store.get(k) is None}
        if not wanted:
            break
        resolve(client, wanted, store, spend, batch=batch)
    return answers, {}


def ask_starts(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each question of the start of a part from words (ADR-0206 amendment 1) through the planner's own call and checks, as the route
    makes them, with nothing drawn: the description is graded, and the fea package's drawing of it is held by its own tests. Returns
    what was stated by question; on a dry run, the first round's requests still to pay for."""
    from anisotropy_api import part_start

    assistant = site_readers(StoredModel(store))
    answers: dict[str, Any] = {q["id"]: None for q in questions}
    for _ in range(3):  # steps refused by the checks are asked once more with the reasons, captured on the replay
        wanted: dict[str, dict[str, Any]] = {}
        for q in questions:
            try:
                # a sentence asked on a part that is a library design changes its named sizes (ADR-0215); any other states a part
                made = (part_start.make_resize(assistant, q["ask"], [], *part_start_bank.part_of(q)) if "held" in q
                        else part_start.make_start(assistant, q["ask"], [], None, *part_start.library_for(q["ask"])))
                answers[q["id"]] = part_start_bank.as_got(made)
            except Capture as capture:
                wanted[capture.key] = capture.params
        if dry:
            return answers, {k: p for k, p in wanted.items() if store.get(k) is None}
        if not wanted:
            break
        resolve(client, wanted, store, spend, batch=batch)
    return answers, {}


def ask_verifications(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each question of the Verification agent (ADR-0221) through its own call and checks, as the route makes them, on the made-up part
    the question names: the model reads the sentence into targets, and code writes the rule and works the rounds on the part's kept
    result. Returns what each sentence came to by question; on a dry run, the first round's requests still to pay for."""
    from anisotropy_api import verification

    assistant = site_readers(StoredModel(store))
    answers: dict[str, Any] = {q["id"]: None for q in questions}
    for _ in range(3):  # a reading refused by the checks is asked once more with the reasons, captured on the replay
        wanted: dict[str, dict[str, Any]] = {}
        for q in questions:
            try:
                case = verification_bank.case_of(q)
                answers[q["id"]] = verification_bank.as_got(verification.propose(assistant, q["ask"], case["result"], []), case)
            except Capture as capture:
                wanted[capture.key] = capture.params
        if dry:
            return answers, {k: p for k, p in wanted.items() if store.get(k) is None}
        if not wanted:
            break
        resolve(client, wanted, store, spend, batch=batch)
    return answers, {}


def ask_studies(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each question of the Optimization agent's study of a named size (ADR-0224 amendment 1) through its own call and checks, as the
    route makes them, on the library design the question holds, with what the engineer lets each size take: the model reads the
    sentence into one study, and code counts its values out and asks back what only the engineer can say. Nothing is solved. Returns
    what each sentence came to by question; on a dry run, the first round's requests still to pay for."""
    from anisotropy_api import size_study

    assistant = site_readers(StoredModel(store))
    answers: dict[str, Any] = {q["id"]: None for q in questions}
    for _ in range(3):  # a study refused by the checks is asked once more with the reasons, captured on the replay
        wanted: dict[str, dict[str, Any]] = {}
        for q in questions:
            try:
                answers[q["id"]] = size_study_bank.as_got(size_study.make_study(assistant, q["ask"], [], *size_study_bank.part_of(q)))
            except Capture as capture:
                wanted[capture.key] = capture.params
        if dry:
            return answers, {k: p for k, p in wanted.items() if store.get(k) is None}
        if not wanted:
            break
        resolve(client, wanted, store, spend, batch=batch)
    return answers, {}


def ask_reports(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each of the Report agent's questions through its own call, as the reports route makes it (`report.write`): the record of the
    question's project, the engineer's words, one call and one more with the reasons when the checks refuse the first. Nothing is kept:
    the route keeps a report in the database, which this run has none of. Returns what was written by question (none where the model
    gave no answer); on a dry run, the first round's requests still to pay for."""
    from anisotropy_api import report

    assistant = site_readers(StoredModel(store))
    records = {q["id"]: report_bank.record(q) for q in questions}
    answers: dict[str, Any] = {q["id"]: None for q in questions}
    for _ in range(3):  # a report refused by the checks is asked once more with the reasons, captured on the replay
        wanted: dict[str, dict[str, Any]] = {}
        for q in questions:
            calls: list[Any] = []
            try:
                answers[q["id"]] = report_bank.written_as_got(report.write(assistant, records[q["id"]], calls, q["ask"]), len(calls))
            except Capture as capture:
                wanted[capture.key] = capture.params
        if dry:
            return answers, {k: p for k, p in wanted.items() if store.get(k) is None}
        if not wanted:
            break
        resolve(client, wanted, store, spend, batch=batch)
    return answers, {"records": records}


def mcp_good(asked: dict[str, Any]) -> str:
    """What the judge is told a good MCP answer rests on when the bank says no more: the bank's tool, or another it takes as well (`also`),
    each answering rightly; and, where the bank expects a refusal, the refusal told, or asked back once for what only the engineer can
    give (ADR-0121 amendment 10)."""
    tools = [asked["tool"]] + [also["tool"] for also in asked.get("also", []) if also["tool"] != asked["tool"]]
    rests = " or ".join(tools)
    either = " (each answers it rightly)" if len(tools) > 1 else ", for any of the requests the bank takes" if asked.get("also") else ""
    refused = asked.get("refused") or any(also.get("refused") for also in asked.get("also", [])) or '"ok":false' in asked.get("says", [])
    told = ("; the change is refused: telling the refusal in the tool's words, or asking once for what only the engineer can give, is a "
            "good answer") if refused else ""
    return f"Answers from what {rests} returned{either}, its numbers as given{told}"


def ask_mcp(questions: list[dict[str, Any]], folder: Path, spend: Spend, keep: float = 0.0, dry: bool = False) -> dict[str, Any]:
    """The MCP questions, in the MCP server's own environment with the SDK added for the run: an engineer's assistant on our tools. Of the
    budget, `keep` dollars are left for the judge, so a run its budget stops here is still graded and reported. A dry run sends nothing and
    says how many are still to pay for and what they may cost."""
    asked = folder / "mcp-questions.json"
    asked.write_text(json.dumps(questions, ensure_ascii=False), encoding="utf-8")
    out = folder / "mcp-answers.json"
    out.unlink(missing_ok=True)  # an earlier run's is not this one's
    command = ["uv", "run", "--project", "mcp-server", "--with", "anthropic>=1,<2", "python", "scripts/assistant-live-mcp.py", "--questions", str(asked),
               "--store", str(folder), "--out", str(out), "--model", CLIENT_MODEL, "--budget", f"{spend.budget - keep:.4f}", "--spent", f"{spend.dollars:.6f}",
               *(["--dry-run"] if dry else [])]
    done = subprocess.run(command, cwd=ROOT, env={k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"})  # the MCP server's own environment
    if done.returncode not in (0, 3) or not out.exists():
        raise RuntimeError("the MCP half of the run failed; its output is above")
    return json.loads(out.read_text(encoding="utf-8"))


def verdict_of(faults: list[str], graded: dict[str, Any] | None) -> tuple[str, str]:
    if faults:
        return "fails", "; ".join(faults)
    if graded is None:
        return "holds", ""
    return graded["verdict"], graded["why"] + (f" (criteria {', '.join(map(str, graded['criteria']))})" if graded.get("criteria") else "")


def report(rows: list[dict[str, Any]], before: dict[str, str], header: list[str]) -> str:
    lines = [*header, "", "| Feature | Asked | Holds | Weak | Fails |", "| --- | ---: | ---: | ---: | ---: |"]
    features = sorted({r["feature"] for r in rows})
    for feature in features:
        mine = [r for r in rows if r["feature"] == feature]
        counts = [sum(r["verdict"] == v for r in mine) for v in VERDICTS]
        lines.append(f"| {feature} | {len(mine)} | {counts[0]} | {counts[1]} | {counts[2]} |")
    changed = [r for r in rows if r["key"] in before and before[r["key"]] != r["verdict"]]
    if changed:
        lines += ["", "## Changed since the last run", ""]
        lines += [f"- {r['feature']}: “{r['ask']}”: {before[r['key']]} → {r['verdict']}" for r in changed]
    lines += ["", "## What does not hold", ""]
    for feature in features:
        bad = [r for r in rows if r["feature"] == feature and r["verdict"] != "holds"]
        if not bad:
            continue
        lines += [f"### {feature}", ""]
        for r in bad:
            known = f" Known gap: {r['gap']}." if r.get("gap") else ""
            aside = f" Set aside by the API: {r['aside']}." if r.get("aside") else ""
            lines.append(f"- **{r['verdict']}**: “{r['ask']}” ({r['where']}). {r['why']}.{known}{aside} Shown: {r['shown']}")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


RUN: dict[str, Any] = {}  # what the run in hand holds, for the cost record kept when it ends (ADR-0120 amendment 3)


def keep_spend() -> None:
    """Write every call the run was billed for, the MCP client's included, to `spend.json` in the store's folder, whatever became of the run:
    `scripts/record-check-spend.py` puts them in the `model_calls` table."""
    spend, folder = RUN.get("spend"), RUN.get("store")
    if spend is None or folder is None:
        return
    calls = [*spend.calls, *RUN.get("mcp_calls", [])]
    if calls:
        _write(folder / "spend.json", calls)


def reading_bank(question: dict[str, Any]) -> Any:
    """The bank a statement to read is of: a plate problem's, or a whole repair message's (ADR-0254)."""
    return repair_reading_bank if question["feature"] == repair_reading_bank.FEATURE else plate_reading_bank


def ask_readings(questions: list[dict[str, Any]], store: Store, spend: Spend, client: Any, batch: bool, dry: bool) -> tuple[dict[str, Any], dict[str, Any]]:
    """Each statement of a plate problem or a repair through the reader's own call and checks (ADR-0232, ADR-0254), as its route makes them; the
    reading as code judged it. On a dry run, the first round's requests still to pay for."""
    from anisotropy_api import repair_reader, statement_reader

    assistant = site_readers(StoredModel(store))
    answers: dict[str, Any] = {q["id"]: None for q in questions}
    for _ in range(3):  # a reading refused by the checks is asked once more with the reasons, captured on the replay
        wanted: dict[str, dict[str, Any]] = {}
        for q in questions:
            try:
                answers[q["id"]] = reading_bank(q).as_got((repair_reader if reading_bank(q) is repair_reading_bank else statement_reader).make_reading(assistant, q["ask"], []))
            except Capture as capture:
                wanted[capture.key] = capture.params
        if dry:
            return answers, {k: p for k, p in wanted.items() if store.get(k) is None}
        if not wanted:
            break
        resolve(client, wanted, store, spend, batch=batch)
    return answers, {}


def main() -> int:
    try:
        return run()
    finally:
        keep_spend()


PULLS_FILE = "pulls.json"  # the questions each pull request was asked, by its number: each question with the last day it was asked, by who answered


def checked_pulls(store: Path) -> dict[str, dict[str, str]]:
    path = store / PULLS_FILE
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def not_asked_for(question: dict[str, Any], had: dict[str, str], mcp: bool) -> bool:
    """Whether a pull request has not had this question yet: `had` is what it was asked. The MCP client answers for itself, when it is asked."""
    ident = question["id"]
    page = any(key.rpartition(":")[0] == ident and not key.endswith(":mcp") for key in had)
    asks_page = bool(question.get("requests", True))  # a bank of its own is always a model's; one of the pages' says what it sends
    return (asks_page and not page) or bool(mcp and question.get("mcp") and f"{ident}:mcp" not in had)


def kept_verdicts(store: Path) -> dict[str, str]:
    """What each answer was judged when last asked, by the question's id and who answered it ("coupon-setup#3:chat")."""
    path = store / "summary.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def to_ask_again(question: str, verdicts: dict[str, str]) -> bool:
    """Whether a question is asked again after its pull request's check: one of its answers did not hold, or it was never asked."""
    given = [verdict for key, verdict in verdicts.items() if key.rpartition(":")[0] == question]
    return not given or any(verdict != "holds" for verdict in given)


def run() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--features", default="", help="banks to run, by feature, comma separated; every live bank when empty")
    parser.add_argument("--pull", default="", help="the pull request the check is for: it is asked each question once (ADR-0121 amendment 21)")
    parser.add_argument("--missed", action="store_true", help="ask only the questions that did not hold when last asked, or were never asked")
    parser.add_argument("--budget", type=float, default=0.5, help="the most this run may spend, in dollars")
    parser.add_argument("--store", type=Path, default=ROOT / ".local" / "assistant-live", help="where answers are kept between runs")
    parser.add_argument("--report", type=Path, default=None, help="where the report goes (default: in the store's folder)")
    parser.add_argument("--now", action="store_true", help="send everything at once at full price rather than in a half-price batch: done in minutes, about twice the cost")
    parser.add_argument("--no-mcp", action="store_true", help="leave out the questions an MCP client answers")
    parser.add_argument("--agents-plan", action="store_true", help="work each part question as stages, each planned by its agents alone (ADR-0206 amendment 11), as ANISOTROPY_AGENTS_PLAN=on does")
    parser.add_argument("--readings", type=Path, default=plate_reading_bank.BANK, help="the plate-reading bank's file, or another of its shape")
    parser.add_argument("--only", default="", help="of the plate-reading and repair-reading banks, the questions by number, comma separated; every one when empty")
    parser.add_argument("--dry-run", action="store_true", help="count the requests still to pay for and send nothing")
    args = parser.parse_args()

    store, spend = Store(args.store), Spend(args.budget)
    RUN.update(spend=spend, store=args.store)
    (args.store / "spend.json").unlink(missing_ok=True)  # the last run's, which the downloaded answers carry, is kept already
    wanted = {f.strip() for f in args.features.split(",") if f.strip()}
    questions = [q for q in node("requests.ts") if not wanted or q["feature"] in wanted]
    staged = orchestrator_bank.questions() if not wanted or orchestrator_bank.FEATURE in wanted else []
    reported = report_bank.questions() if not wanted or report_bank.FEATURE in wanted else []
    starts = part_start_bank.questions() if not wanted or part_start_bank.FEATURE in wanted else []
    verified = verification_bank.questions() if not wanted or verification_bank.FEATURE in wanted else []
    studied = size_study_bank.questions() if not wanted or size_study_bank.FEATURE in wanted else []
    questions, staged = ([q for q in bank if q["id"] in ['part-agent#125', 'part-agent#127', 'part-agent#130', 'part-agent#131', 'part-agent#132', 'part-agent#133', 'orchestrator#110', 'orchestrator#111', 'orchestrator#112', 'orchestrator#113']] for bank in (questions, staged))
    print("ids", [q["id"] for q in [*questions, *staged]])
    only = {n.strip() for n in args.only.split(",") if n.strip()}
    read = [q for bank, path in ((plate_reading_bank, args.readings), (repair_reading_bank, repair_reading_bank.BANK)) if not wanted or bank.FEATURE in wanted
            for q in bank.questions(path) if not only or q["id"].partition("#")[2] in only]
    unknown = wanted - {q["feature"] for q in [*questions, *staged, *reported, *starts, *verified, *studied, *read]}
    if unknown:
        print(f"No live question in a bank named {', '.join(sorted(unknown))}.", file=sys.stderr)
        return 2
    had = checked_pulls(args.store).get(args.pull, {}) if args.pull else {}
    if args.missed or had:
        banks = (questions, staged, reported, starts, verified, studied, read)
        verdicts = kept_verdicts(args.store)
        questions, staged, reported, starts, verified, studied, read = kept = tuple(
            [q for q in bank if (to_ask_again(q["id"], verdicts) if args.missed else not_asked_for(q, had, not args.no_mcp))] for bank in banks)
        count, every = sum(map(len, kept)), sum(map(len, banks))
        if args.missed:
            print(f"{count} of {every} questions did not hold when last asked, or were never asked.")
            if not count:
                return 0
        elif count:
            print(f"{count} of {every} questions are new to pull request {args.pull}; it is not asked the others again.")
        else:
            print(f"Pull request {args.pull} had these questions on {max(had.values())}: each is asked once a pull request, right before it ships "
                  "(ADR-0121 amendment 21). To ask again what did not hold, run it with --missed (\"missed\" in the workflow). Nothing was "
                  "asked.", file=sys.stderr)
            return 2
    if not os.environ.get("ANTHROPIC_API_KEY") and not args.dry_run:
        print("ANTHROPIC_API_KEY is not set: the run asks the model with the key the workflow's secret holds.", file=sys.stderr)
        return 2
    import anthropic

    client = anthropic.Anthropic(max_retries=4) if not args.dry_run else None
    readers = [q for q in questions if q["requests"]]
    mcp = [q for q in questions if q["mcp"] and not args.no_mcp]
    try:
        readings, still = ask_readers(readers, store, spend, client, batch=not args.now, dry=args.dry_run, agents_plan=args.agents_plan)
        chosen, still_staged = ask_orchestrator(staged, store, spend, client, batch=not args.now, dry=args.dry_run) if staged else ({}, {})
        written, still_reported = ask_reports(reported, store, spend, client, batch=not args.now, dry=args.dry_run) if reported else ({}, {})
        records = still_reported.pop("records", {}) if not args.dry_run else {}
        stated, still_started = ask_starts(starts, store, spend, client, batch=not args.now, dry=args.dry_run) if starts else ({}, {})
        held, still_verified = ask_verifications(verified, store, spend, client, batch=not args.now, dry=args.dry_run) if verified else ({}, {})
        found, still_studied = ask_studies(studied, store, spend, client, batch=not args.now, dry=args.dry_run) if studied else ({}, {})
        plates, still_read = ask_readings(read, store, spend, client, batch=not args.now, dry=args.dry_run) if read else ({}, {})
        still = {**still, **still_staged, **still_reported, **still_started, **still_verified, **still_studied, **still_read}
        if args.dry_run:
            dollars = sum(Spend.estimate(p, batch=not args.now) for p in still.values())
            client_turns = ask_mcp(mcp, args.store, spend, dry=True) if mcp else {"waiting": 0, "dollars": 0.0}
            print(f"{len(readers)} questions for the API's readers, {len(staged)} for the orchestrator, {len(reported)} for the Report agent, "
                  f"{len(starts)} for the start of a part from words, {len(verified)} for the Verification agent, "
                  f"{len(studied)} for the Optimization agent's study, {len(read)} plate problems and repairs to read and "
                  f"{len(mcp)} for an MCP client. {len(still)} of the readers' first requests "
                  f"are not stored yet, about ${dollars:.2f} on the high side; a question of the results the model reads as none adds a "
                  f"proposals request. {client_turns['waiting']} of the MCP questions are not answered from the store, about "
                  f"${client_turns['dollars']:.2f} at three turns a question. Nothing was sent.")
            return 0
        shown = node("shown.ts", str(_write(args.store / "readings.json", [{"id": q["id"], "feature": q["feature"], "ask": q["ask"], "readings": readings[q["id"]]} for q in readers])))
        to_grade = len(readers) + len(staged) + len(reported) + len(starts) + len(mcp)
        mcp_out = ask_mcp(mcp, args.store, spend, keep=JUDGE_KEEPS * to_grade * (2 if args.now else 1)) if mcp else {"spent": spend.dollars, "results": [], "stopped": None}
        spend.dollars = mcp_out["spent"]
        RUN["mcp_calls"] = mcp_out.get("calls", [])
        by_id = {q["id"]: q for q in questions}
        to_judge: dict[str, dict[str, Any]] = {}
        items = []
        for s in shown:
            q = by_id[s["id"]]
            said = s["said"]
            item = None
            # a value at a place is the API's reader's (`/v1/coupon-jobs/{id}/at`), which no check here calls: the chat shows the model's
            # reading in its place, which `live.request` holds, so there is no answer of the page's for a judge to grade (ADR-0181 amendment 1)
            if ((q["live"] or {}).get("judge") or said["kind"] == "why") and said["kind"] != "place":
                item = {"question": q["ask"], "page": q["page"], "the chat showed": {"heading": said["heading"], "lines": said["lines"]},
                        "a good answer": (q["live"] or {}).get("judge") or "Answers why in one to three short sentences from the result's facts"}
            # an answer the API's guard set aside shows no prose of the model's; its reason says why, which the page never shows
            aside = "; ".join(r["response"]["reason"] for r in readings[s["id"]] if (r.get("response") or {}).get("withheld") and r["response"].get("reason"))
            items.append((q, s, "chat", f"{q['page']} page", " · ".join([said["heading"], *said["lines"]])[:300], s["faults"], item, aside))
        for m in mcp_out["results"]:
            q = by_id[m["id"]]
            final = m["final"] or ""
            # what the tools returned goes with them: a number the answer quotes from there is the engine's, not typed (criterion 4)
            item = {"question": q["ask"], "where": "an engineer's own assistant, on our MCP server's tools",
                    **({"what the engineer told it before the question": m["before"]} if m.get("before") else {}),
                    **({"what its tools returned before the question": m["held"]} if m.get("held") else {}), "tools it called": m["tools"],
                    "its answer": final, "a good answer": (q["live"] or {}).get("judge") or mcp_good(q["mcp"])}
            items.append((q, m, "mcp", "MCP client", final[:300].replace("\n", " "), m["faults"], item, ""))
        for q in staged:
            got = chosen[q["id"]]
            line = orchestrator_shown(q, got)
            item = {"question": q["ask"], "page": q["page"],
                    "what is graded": "Not a chat answer: the assistant's choice of which agents work on the sentence, in which stages, shown on a "
                                      "card before anything runs" if q["route"] == "stages" else
                                      "Not a chat answer: the assistant's choice of what a stage that waited on a result does, once the facts are there",
                    **({"the facts it was given": q["given"]["facts"]} if q["route"] == "next" else {}),
                    "it chose": line, "a good answer": q["live"]["judge"],
                    "note": "Grade the choice against 'a good answer' only; criteria about values, units and results apply to nothing here."}
            items.append((q, got, "orchestrator", f"{q['project']} project, {q['route']}", line[:300], orchestrator_faults(q, got), item, ""))
        for q in starts:
            got = stated[q["id"]]
            line = part_start_bank.shown(got)
            item = None if got is None else {
                "question": q["ask"], "page": q["page"],
                "what is graded": "Not a chat answer: the shape the assistant states for a problem written with no file, a flat panel and "
                                  "its round holes, shown as a plan before anything is drawn. Code checked every number against the "
                                  "statement, converted units and placed a hole said to be at the centre; the rest of the statement goes "
                                  "on whole to the agents that set the part up.",
                "it stated": line, "a good answer": q["live"]["judge"],
                "note": "Grade the shape against 'a good answer' only; criteria about values, units and results apply to nothing here."}
            items.append((q, got, "part-start", f"{q['page']} page, start", line[:300], part_start_bank.faults(q["live"]["shape"], got), item, ""))
        for q in verified:  # graded by code alone: the planted fault is found or it is not, and no model grades another's reading
            got = held[q["id"]]
            items.append((q, got, "verification", f"{q['page']} page, verification", verification_bank.shown(got)[:300],
                          verification_bank.faults(q["live"]["target"], got), None, (got or {}).get("reason") or ""))
        for q in studied:  # graded by code alone: the size, every value and every rule are the bank's or they are not
            got = found[q["id"]]
            items.append((q, got, "size-study", f"{q['page']} page, study", size_study_bank.shown(got)[:300],
                          size_study_bank.faults(q["live"]["study"], got), None, (got or {}).get("reason") or ""))
        for q in read:  # graded by code alone, field by field; one with nothing wanted yet is printed for a person to grade
            got = plates[q["id"]]
            bank, wants = reading_bank(q), (q.get("live") or {}).get("repair" if reading_bank(q) is repair_reading_bank else "reading")
            print(f"Reading of {q['id']}:\n{bank.shown(got)}\n")
            items.append((q, got, bank.FEATURE, f"{q['page']} page, read", bank.shown(got)[:300].replace("\n", " "),
                          [] if wants is None else bank.faults(wants, got), None, (got or {}).get("reason") or ""))
        for bank, key in ((plate_reading_bank, "reading"), (repair_reading_bank, "repair")):
            if rows := [(q, plates[q["id"]]) for q in read if reading_bank(q) is bank and (q.get("live") or {}).get(key) is not None]:
                print(bank.score(rows))
        for q in reported:
            got = written[q["id"]]
            line = report_bank.shown(got)
            item = None if got is None or got["writer"] == "template" else {
                "question": q["ask"], "page": q["page"],
                "what is graded": "Not a chat answer: the report an engineer hands a customer, written from the project's runs. The model wrote "
                                  "only the words of each section and chose the theory and the table rows by id; code placed the verdict, "
                                  "the limits, every table value and every equation, and its checks refused any number the record does not hold.",
                "the report": report_bank.judged(records[q["id"]], got), "a good answer": q["live"]["judge"],
                "note": "Grade the words against 'a good answer' and the engineer's request; criteria about a chat's length do not apply. "
                        "A method's standard name (Schrenk's approximation, Tsai-Wu) names the method, not a person."}
            items.append((q, got, "report", f"{q['page']} page, report", line[:300], report_bank.faults(q["live"]["report"], got), item,
                          got["reason"] if got and got["withheld"] else ""))
        for _, _, _, _, _, faults, item, _ in items:
            if item is not None and not faults:
                request = judge_request(JUDGE_MODEL, item)
                to_judge[key_of(request)] = request
        resolve(client, to_judge, store, spend, batch=not args.now)
    except OverBudget as exc:
        print(f"Stopped before sending: {exc}.", file=sys.stderr)
        return 3

    rows = []
    for q, got, side, where, shown_text, faults, item, aside in items:
        if faults or side == "chat" and ((got or {}).get("said") or {}).get("kind") == "plan":  # the API's whole answer to a question that fails, and every plan, in the job's log: the artifact's host may be out of a reader's reach, and a plan that holds is read by a person too
            print(f"Answer of {q['id']}:{side} ({'fails' if faults else 'asked'}): {json.dumps(got, ensure_ascii=False, default=str)[:9000]}")
        graded = None
        if item is not None and not faults:
            answer = store.get(key_of(judge_request(JUDGE_MODEL, item)))
            text = "".join(block.get("text", "") for block in answer["content"] if block.get("type") == "text") if answer else ""
            try:
                graded = json.loads(text)
            except json.JSONDecodeError:
                graded = {"verdict": "weak", "criteria": [], "why": "the judge gave no grade in this run"}
        verdict, why = verdict_of(faults, graded)
        rows.append({"key": f"{q['id']}:{side}", "feature": q["feature"], "ask": q["ask"], "where": where, "verdict": verdict, "why": why.rstrip("."),
                     "shown": shown_text, "gap": q.get("gap"), "aside": aside})
    summary = args.store / "summary.json"
    before = kept_verdicts(args.store)
    header = [f"# Assistant check with a real model, {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC", "",
              f"Readers: {readers_models()[0]}{''.join(f', {n} {m}' for n, m in readers_models()[1].items())}; MCP client: {CLIENT_MODEL}; judge: {JUDGE_MODEL}. "
              f"Spent ${spend.dollars:.2f} of ${args.budget:.2f}: {len(store.sent) + mcp_out.get('sent', 0)} requests sent, "
              f"{len(store.used - store.sent) + mcp_out.get('stored', 0)} answered from the store."]
    if mcp_out.get("stopped"):
        header.append(f"The MCP questions stopped early: {mcp_out['stopped']}.")
    text = report(rows, before, header)
    out = args.report or args.store / "report.md"
    out.write_text(text, encoding="utf-8")
    summary.write_text(json.dumps({**before, **{r["key"]: r["verdict"] for r in rows}}, ensure_ascii=False, indent=1), encoding="utf-8")
    if args.pull:
        today = f"{datetime.now(timezone.utc):%Y-%m-%d}"
        _write(args.store / PULLS_FILE, {**checked_pulls(args.store), args.pull: {**had, **{r["key"]: today for r in rows}}})
    print(text)
    # an answer that held and now fails changed for a reason: a stored answer is replayed as it was, so only a changed request differs
    worse = [r for r in rows if before.get(r["key"]) == "holds" and r["verdict"] == "fails"]
    if worse:
        print(f"{len(worse)} answers held at the last run and fail now.", file=sys.stderr)
    return 1 if worse else 0


def _write(path: Path, data: Any) -> Path:
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return path


if __name__ == "__main__":
    sys.exit(main())
