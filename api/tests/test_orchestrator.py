"""The orchestrator (ADR-0191): an engineer's sentence listed as stages by one call to the model, the checks that keep the list or
refuse it (a stage's words are quotes, never the model's own), a stage that only reads run at once, a stage that works planned by the
project's planner as a plan like any other, the next stage's words quoted from what was found, the limits, the switch, and the trace
every row made for a request names. A scripted client plays the model, as api/tests/test_planner.py does: nothing here calls a model
or a solver."""

import dataclasses
import json
import os
import uuid
from decimal import Decimal
from pathlib import Path

import pytest
from sqlalchemy import text

from anisotropy_api import main as main_module
from anisotropy_api import orchestrator, part_planner, setup_tools, specialists, tool_list, trace_spans
from anisotropy_api import planner_kinds as kinds
from anisotropy_api.assistant import EFFORT, ClaudeAssistant, LimitedAssistant, TemplateAssistant
from anisotropy_api.main import RUN_ID_HEADER, app
from anisotropy_api.records import REQUEST_KINDS, REQUEST_STATES
from anisotropy_api.settings import (DATABASE_VARIABLE, ORCHESTRATOR_COST_CAP_DEFAULT, ORCHESTRATOR_COST_CAP_VARIABLE, ORCHESTRATOR_VARIABLE,
                                     RECORDING_VARIABLE, load_settings)

from access_tokens import EMAIL
from conftest import needs_test_database, instructions
from schema_limits import assert_within_limits
from test_planner import PLATE, Scripted, calls, project, scripted
from test_planner_kinds import args, kinds_api, plan, wing_step  # noqa: F401  (kinds_api is a fixture)
from test_part_plans_api import parts_api  # noqa: F401  (a fixture)
from test_joint_planner import joints_api  # noqa: F401  (a fixture)
from test_wings_api import capped

ROOT = Path(__file__).resolve().parents[2]
CONTRACT = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "orchestrator" / "wing-request.json"
PLATE_CONTRACT = CONTRACT.with_name("plate-request.json")
CHANGE_CONTRACT = CONTRACT.with_name("wing-change.json")
REPAIR_CONTRACT = CONTRACT.with_name("repair-request.json")
PART_CONTRACT = CONTRACT.with_name("part-request.json")
BEFORE_PART_CONTRACT = CONTRACT.with_name("part-request-before-part.json")
OPENS_CONTRACT = CONTRACT.with_name("part-request-opens.json")
JOINT_CONTRACT = CONTRACT.with_name("joint-request.json")
WRITE_CONTRACT = "ANISOTROPY_WRITE_PLANNER_FIXTURES"
WORDS = ROOT / "tests" / "fixtures" / "specialists" / "orchestrator-words.json"
WRITE = "ANISOTROPY_WRITE_SPECIALIST_FIXTURES"

ASK = "Raise the lowest margin for the least added mass, check it with the finite element model and tell me what governs."  # the founder's
CHANGE = "Add 2 0° plies to the spar caps from the root to 25 % span"  # the engine's suggestion on the example wing with caps


def stage(agents, does, words=(), from_result=False) -> dict:
    return {"agents": list(agents), "does": does, "words": list(words), "from_result": from_result}


def listed(*stages, question=None) -> dict:
    return {"stages": list(stages), "question": question}


GOOD = listed(stage(["optimization"], "Ask for the lightest change that raises the lowest margin", ["Raise the lowest margin for the least added mass"]),
              stage(["layup", "fea"], "Make the suggested change, run the finite element check and say what governs",
                    ["check it with the finite element model", "tell me what governs"], from_result=True))
GO = {"action": "go", "quotes": [CHANGE], "because": None}
WING_PLAN = plan(wing_step("add_plies", CHANGE, part="spar_caps", angle="0", count="2", **{"from": "root", "to": "25"}),
                 wing_step("check", "check it with the finite element model"),
                 wing_step("answer", "tell me what governs", question="What governs?"))


# ------------------------------------------------------------------------------------------- the file, and what the model is shown

def test_the_orchestrators_file_is_read_and_its_words_are_the_fixtures():
    spec = specialists.orchestrator()
    assert (spec.name, spec.shown_as, spec.model, spec.effort, spec.rules) == ("orchestrator", "Assistant", "site", EFFORT, ("voice", "decides"))
    assert "orchestrator" not in specialists.agent_names() and "orchestrator" not in specialists.names()
    ours = {"version": spec.version, **{call: spec.instructions(call) for call in specialists.ORCHESTRATOR_CALLS}}
    if os.environ.get(WRITE) == "1":
        WORDS.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    assert json.loads(WORDS.read_text(encoding="utf-8")) == ours, f"the orchestrator's words changed: run with {WRITE}=1 and run its questions"
    for call in specialists.ORCHESTRATOR_CALLS:
        assert spec.instructions(call).endswith(specialists.rule("decides")) and "  " not in spec.instructions(call)
    # a limit the code holds a list to is stated in the words: a line too long was refused twice by a real model that was never told it
    assert f"at most {orchestrator.MAX_DOES} characters" in spec.instructions("stages")


def test_the_model_sees_the_sentence_the_kind_and_the_agents_with_their_tools_and_nothing_of_the_project():
    view = orchestrator.stages_view(ASK, "wing")
    assert set(view) == {"sentence", "project", "most_stages", "agents", "tools_of_any_working_stage"}
    assert (view["sentence"], view["project"], view["most_stages"]) == (ASK, "wing", 6)
    assert [(a["name"], a["only_reads"], [t["name"] for t in a["tools"]]) for a in view["agents"]] == [
        ("fea", False, ["analyze", "check", "answer"]), ("layup", False, ["add_plies", "remove_plies"]),
        ("optimization", True, ["suggest_wing_change"]), ("report", True, ["write_report"])]
    words = tool_list.step_words("wing_planner", kinds.WING_TOOLS, "wing")
    assert view["agents"][1]["tools"][0]["does"] == words["add_plies"][0], "a tool's sentence is the one its planner shows"
    coupon = orchestrator.stages_view("clamp it", "plate")
    assert [(a["name"], a["only_reads"]) for a in coupon["agents"]] == [
        ("composite", False), ("cad", False), ("fea", False), ("layup", False), ("report", True)], \
        "on a plate the one read-only agent offered is the Report agent (ADR-0192 amendment 2), and every row has its agent"
    assert coupon["tools_of_any_working_stage"] == [], "every coupon step has its agent (ADR-0210 amendment 3)"
    schema = orchestrator.stages_schema("wing")
    assert schema["properties"]["stages"]["items"]["properties"]["agents"]["items"]["enum"] == ["fea", "layup", "optimization", "report"]
    for made in (schema, orchestrator.next_schema()):
        assert_within_limits(made)
        assert "minimum" not in json.dumps(made) and "maxItems" not in json.dumps(made)  # structured outputs take neither


def test_every_read_a_stage_may_run_is_a_read_tool_of_its_agent_that_the_api_can_run():
    named = {tool_id for by_agent in orchestrator.READS.values() for tool_id in by_agent.values()}
    assert named == set(main_module.STAGE_READERS)
    for kind, by_agent in orchestrator.READS.items():
        assert kind in orchestrator.KINDS
        for agent, tool_id in by_agent.items():
            tool = tool_list.tool(tool_id)
            assert tool.kind == "reads" and kind in tool.fits and tool_id in specialists.agent(agent).tools
            assert all(tool_list.tool(t).kind == "reads" for t in specialists.agent(agent).tools), "a read-only agent owns only reads"
    assert orchestrator.STATES == REQUEST_STATES and orchestrator.KINDS == REQUEST_KINDS
    assert set(orchestrator.KINDS) <= set(orchestrator.PLANNER_OF) and set(orchestrator.PLANNER_OF) == set(tool_list.PROJECT_KINDS) - {"bolted", "scarf"}, "a bolted joint and a flush scarf are planned in their own conversations alone (ADR-0236, ADR-0243)"


# ------------------------------------------------------------------------------------------- the list's checks

def test_the_founders_wing_sentence_is_two_stages_and_only_the_working_one_needs_approval():
    checked = orchestrator.check_stages(GOOD, ASK, "wing")
    assert checked.ok and checked.question is None
    first, second = checked.stages
    assert (first["n"], first["agents"], first["shown"], first["only_reads"], first["approval"]) == (1, ["optimization"], ["Optimization"], True, "none")
    assert (second["n"], second["agents"], second["shown"], second["only_reads"], second["approval"]) == (2, ["layup", "fea"], ["Layup", "FEA"], False, "engineer")
    assert second["from_result"] and second["words"] == ["check it with the finite element model", "tell me what governs"]
    assert {s["state"] for s in checked.stages} == {"planned"} and all(s["plan"] is None and s["facts"] is None for s in checked.stages)
    assert uuid.UUID(first["id"]) != uuid.UUID(second["id"])


def refused(raw: dict, sentence: str = ASK, kind: str = "wing") -> str:
    checked = orchestrator.check_stages(raw, sentence, kind)
    assert not checked.ok and checked.stages == []
    return "; ".join(checked.reasons)


def test_a_list_is_refused_for_what_code_can_read_in_it():
    one = stage(["layup", "fea"], "Add the plies and run the check", ["check it with the finite element model"])
    assert "has no stage" in refused(listed())
    assert "7 stages; a request has 6 at most" in refused(listed(*[one] * 7))
    assert "names no agent" in refused(listed(stage([], "Do it", ["tell me what governs"])))
    assert "names cad, which is not on offer here" in refused(listed(stage(["cad"], "Draw it", ["tell me what governs"])))
    assert "names one agent twice" in refused(listed(stage(["fea", "fea"], "Run it", ["tell me what governs"])))
    assert "which only reads, with other agents" in refused(listed(stage(["optimization", "layup"], "Suggest and change", ["tell me what governs"])))
    assert "its quote is not words of the sentence" in refused(listed(stage(["fea"], "Run it", ["add 4 plies of 0 degrees to the skin"])))
    assert "its line writes 12, which the sentence does not" in refused(listed(stage(["fea"], "Run the check on 12 plies", ["tell me what governs"])))
    assert "states a verdict" in refused(listed(stage(["fea"], "The part passes", ["tell me what governs"])))
    assert "stage 1 waits on a result, and no stage is before it" in refused(listed(stage(["fea"], "Run it", ["tell me what governs"], True)))
    assert "it waits on no result" in refused(listed(one, stage(["optimization"], "Suggest", [], True)))
    assert "carries no words of the sentence and waits on no result" in refused(listed(stage(["fea"], "Run it")))
    assert "stages 1 and 2 work on the same model with no result between them: they are one stage" in refused(
        listed(stage(["layup"], "Add the plies", ["Raise the lowest margin"]), stage(["fea"], "Run the check", ["check it with the finite element model"])))
    assert "it does one or the other" in refused(listed(one, question="Which part is meant?"))
    assert "not a question" in refused(listed(question="Tell me the part"))
    assert "which the sentence does not" in refused(listed(question="Should it reach a margin of 0.5?"))


def test_a_question_alone_is_kept_and_a_sentence_one_stage_can_carry_is_one_stage():
    asked = orchestrator.check_stages(listed(question="Which part should carry the plies?"), ASK, "wing")
    assert asked.ok and asked.question == "Which part should carry the plies?" and asked.stages == []
    sentence = "add 2 0-degree plies to the spar caps and run the check"
    one = orchestrator.check_stages(listed(stage(["layup", "fea"], "Add the plies and run the check", [sentence])), sentence, "wing")
    assert one.ok and len(one.stages) == 1 and not one.stages[0]["from_result"]
    after = listed(stage(["layup", "fea"], "Add the plies and run the check", ["add 2 0-degree plies to the spar caps and run the check"]),
                   stage(["layup", "fea"], "Change again from what the check finds", [], True))
    assert orchestrator.check_stages(after, sentence, "wing").ok, "a second working stage is kept when it waits on the first one's result"


def test_the_composite_agent_is_left_out_of_a_layup_stage_whose_words_give_it_no_work_and_kept_where_they_do():
    named = "T800/M21 [0/45/-45/90]s on every wall, clamp the end at x = 0 and push 3 kN on the other end, solve"
    out = orchestrator.check_stages(listed(stage(["composite", "layup", "fea"], "Lay the walls up, hold and load the part and solve", [named])),
                                    named, "part")
    assert out.ok and out.stages[0]["agents"] == ["layup", "fea"] and out.stages[0]["shown"] == ["Layup", "FEA"]
    for kept in ("A ply with E1 = 140 GPa, E2 = 9 GPa, G12 = 5 GPa and nu12 = 0.3, [0/90]2s on every wall, solve",
                 "T800/M21 [0/90]2s on every wall, clamp the end at x = 0, push 3 kN on the other end and judge it by Tsai-Wu",
                 "T800/M21 [0/90]2s on every wall with a shear strength F6 = 90 MPa, clamp x = 0, 3 kN at the other end, solve"):
        out = orchestrator.check_stages(listed(stage(["composite", "layup", "fea"], "Set the material, lay up and solve", [kept])), kept, "part")
        assert out.ok and out.stages[0]["agents"] == ["composite", "layup", "fea"], kept
    alone = "Which library materials have a shear strength?"
    assert orchestrator.settled_agents([stage(["composite"], "Answer from the library", [alone])], {"composite", "layup", "fea"}, True)[0][
        "agents"] == ["composite"], "never left out where it is the stage's only agent"


def test_before_a_part_is_held_the_stage_that_solves_names_the_layup_agent_when_no_stage_does():
    tube = "make a glass tube 30 mm across and 600 mm long that carries 150 N at its free end, clamped at the other"
    shape = stage(["cad"], "State the tube's shape", ["30 mm across and 600 mm long"])
    out = orchestrator.check_stages(listed(shape, stage(["fea"], "Hold and load the tube and solve", ["150 N at its free end", "clamped at the other"])),
                                    tube, "part", part_held=False)
    assert out.ok and [s["agents"] for s in out.stages] == [["cad"], ["layup", "fea"]], "the drawn part has no layup yet"
    assert out.stages[1]["shown"] == ["Layup", "FEA"] and not out.stages[1]["only_reads"]
    has = orchestrator.settled_agents([shape, stage(["layup"], "Lay it up", []), stage(["fea"], "Solve", [])], {"cad", "layup", "fea"}, False)
    assert [s["agents"] for s in has] == [["cad"], ["layup"], ["fea"]], "a list that names the Layup agent is left as it is"
    held = orchestrator.settled_agents([stage(["fea"], "Solve", [])], {"cad", "layup", "fea"}, True)
    assert held[0]["agents"] == ["fea"], "a part that is held may already be laid up"
    assert orchestrator.settled_agents(["not a stage", {"agents": "fea"}], {"layup", "fea"}, False) == ["not a stage", {"agents": "fea"}]
    # a stage that named the Composite agent in the Layup agent's place gets the Layup agent, and the Composite agent with no work leaves
    swapped = orchestrator.settled_agents([shape, stage(["composite", "fea"], "Set the glass/epoxy material, hold and load it",
                                                        ["A glass/epoxy channel", "held at one end", "50 N on the other"])],
                                          {"cad", "composite", "layup", "fea"}, False)
    assert [s["agents"] for s in swapped] == [["cad"], ["layup", "fea"]]
    # a pressure is a load, not a material's value (amendment 33): its unit keeps no Composite agent in the stage
    for load in ("under a uniform pressure of 20 kPa", "3 psi pressure", "a pressure of 2 MPa on the top face", "sine pressure with a peak of 4 kPa"):
        pressed = orchestrator.settled_agents([shape, stage(["composite", "layup", "fea"], "Lay it up, load it and solve",
                                                            ["[0/90]s T700/epoxy", "clamped all round", load])],
                                              {"cad", "composite", "layup", "fea"}, False)
        assert [s["agents"] for s in pressed] == [["cad"], ["layup", "fea"]], load
    for work in ("E1 = 130 GPa", "F1t of 2100 MPa", "a pressure of 2 MPa; G12 = 5 GPa"):
        kept = orchestrator.settled_agents([stage(["composite", "layup", "fea"], "Set it", [work])], {"composite", "layup", "fea"}, True)
        assert kept[0]["agents"] == ["composite", "layup", "fea"], work


def test_a_question_back_that_asks_a_second_thing_keeps_the_first_and_one_that_goes_on_with_or_is_kept_whole():
    two = orchestrator.check_stages(listed(question="Which part should carry the plies? And how many should be added?"), ASK, "wing")
    assert two.ok and two.question == "Which part should carry the plies?"
    choice = "Do you mean the upper skin? Or the lower skin?"
    assert orchestrator.check_stages(listed(question=choice), ASK, "wing").question == choice
    assert orchestrator.one_question("Which part is meant?") == "Which part is meant?"
    assert orchestrator.one_question("Nothing here sends a part. What should be done on the model instead?") == (
        "Nothing here sends a part. What should be done on the model instead?"), "a statement before the question is not a question"
    # a second ask joined on as the last clause is dropped too (amendment 33)
    assert orchestrator.one_question("Lighter in what way: fewer plies or a thinner core, and under what supports and load?") == (
        "Lighter in what way: fewer plies or a thinner core?")
    assert orchestrator.one_question("Which wall should change, and by how much?") == "Which wall should change?"
    assert orchestrator.one_question("Should the skin and the spar both change?") == "Should the skin and the spar both change?"


# ------------------------------------------------------------------------------------------- the next stage, from what was found

def ended() -> list[dict]:
    stages = orchestrator.check_stages(GOOD, ASK, "wing").stages
    stages[0].update(state="done", facts={"tool": "suggest_wing_change", "state": "found", "change": CHANGE, "mass_added": 0.0513,
                                          "why": "The lowest margin is longitudinal compression in the upper skin 0° ply, at the root.",
                                          "reason": None, "lowest": {"check": "skin plies", "margin_ultimate": 0.666}})
    return stages


def test_the_next_stage_carries_quotes_of_the_facts_and_then_its_own_words_of_the_sentence():
    stages = ended()
    view = orchestrator.next_view(ASK, stages, 2)
    assert view["sentence"] == ASK and view["ended"][0]["facts"]["change"] == CHANGE and view["next"]["n"] == 2
    assert "id" not in view["ended"][0] and "plan" not in json.dumps(view["ended"])
    chosen = orchestrator.check_next(GO, ASK, stages, 2)
    assert chosen.ok and chosen.action == "go"
    assert chosen.words == [CHANGE, "check it with the finite element model", "tell me what governs"]
    assert orchestrator.sentence_of(chosen.words) == f"{CHANGE}. check it with the finite element model. tell me what governs."
    steps = kinds.check_wing_plan(WING_PLAN, orchestrator.sentence_of(chosen.words), capped())
    assert steps.ok, steps.reasons
    assert [s["tool"] for s in steps.steps] == ["add_plies", "check", "answer"], "the wing's planner reads the stage's words as a sentence"


def test_the_next_stage_is_refused_words_of_the_models_own_and_skips_or_stops_only_on_a_quoted_fact():
    stages = ended()

    def why(raw: dict) -> str:
        chosen = orchestrator.check_next(raw, ASK, stages, 2)
        assert not chosen.ok and chosen.words == []
        return "; ".join(chosen.reasons)

    assert "words of neither the facts nor the sentence" in why({"action": "go", "quotes": ["Add 4 0° plies to the skin"], "because": None})
    assert "no quote is from the facts" in why({"action": "go", "quotes": ["tell me what governs"], "because": None})
    assert "goes on with no quote" in why({"action": "go", "quotes": [], "because": None})
    assert "the action is go, skip or stop" in why({"action": "retry", "quotes": [], "because": None})
    assert "these words are not among the facts" in why({"action": "skip", "quotes": [], "because": "the wing already passes"})
    assert "carries no quotes" in why({"action": "stop", "quotes": [CHANGE], "because": CHANGE})
    skipped = orchestrator.check_next({"action": "skip", "quotes": [], "because": "The lowest margin is longitudinal compression"}, ASK, stages, 2)
    assert skipped.ok and skipped.action == "skip" and skipped.because == "The lowest margin is longitudinal compression"


def test_a_request_is_capped_by_its_calls_and_by_their_cost_and_its_state_follows_its_stages():
    cap = Decimal("0.30")
    assert orchestrator.capped_reason(0, Decimal(0), cap) is None and orchestrator.capped_reason(11, Decimal("0.29"), cap) is None
    assert orchestrator.capped_reason(orchestrator.MAX_CALLS, Decimal(0), cap) == orchestrator.CAPPED_CALLS
    assert orchestrator.capped_reason(3, Decimal("0.30"), cap) == orchestrator.CAPPED_COST
    stages = ended()
    assert orchestrator.state_of(stages) == "working" and orchestrator.current(stages)["n"] == 2
    stages[1]["state"] = "waiting"
    assert orchestrator.state_of(stages) == "waiting"
    stages[1]["state"] = "done"
    assert orchestrator.state_of(stages) == "done" and orchestrator.current(stages) is None
    stages[1]["state"] = "failed"
    assert orchestrator.state_of(stages) == "stopped"


def test_with_no_model_or_past_the_days_calls_there_are_no_stages_and_nothing_is_billed():
    for assistant in (TemplateAssistant(), LimitedAssistant(5)):
        billed: list = []
        made = orchestrator.make_stages(assistant, ASK, "wing", billed)
        assert (made.state, made.stages, made.writer, billed) == ("unavailable", [], "template", [])


# ------------------------------------------------------------------------------------------- the switch

def test_the_orchestrator_is_off_unless_the_deployment_says_on_and_its_cap_is_a_number():
    base = {RECORDING_VARIABLE: "on", DATABASE_VARIABLE: "postgresql://u:p@localhost/db"}
    assert load_settings(base).orchestrator is False and load_settings(base).orchestrator_cost_cap_usd == ORCHESTRATOR_COST_CAP_DEFAULT
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "off"}).orchestrator is False
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on", ORCHESTRATOR_COST_CAP_VARIABLE: "0.12"}).orchestrator_cost_cap_usd == Decimal("0.12")
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: " ON "}).orchestrator is True
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({**base, ORCHESTRATOR_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match="needs run records on"):
        load_settings({RECORDING_VARIABLE: "off", ORCHESTRATOR_VARIABLE: "on"})
    for wrong in ("0", "-1", "ten", "6", "nan"):
        with pytest.raises(RuntimeError, match="US dollars above 0"):
            load_settings({**base, ORCHESTRATOR_COST_CAP_VARIABLE: wrong})


@pytest.fixture
def staged(kinds_api, monkeypatch):  # noqa: F811
    """The wing API with the orchestrator switched on."""
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    return kinds_api


@needs_test_database
def test_with_the_switch_off_the_routes_do_not_exist(kinds_api, monkeypatch):  # noqa: F811
    scripted(monkeypatch, GOOD)
    client = kinds_api.client
    pid = project(client, {"wing": capped()}, kind="wing")
    assert app.state.settings.orchestrator is False
    assert client.get("/v1/workspace/assistant").json()["stages"] is False, "the page is told no sentence is worked as stages here"
    for answered in (client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}), client.get(f"/v1/projects/{pid}/requests/{uuid.uuid4()}"),
                     client.post(f"/v1/projects/{pid}/requests/{uuid.uuid4()}/advance")):
        assert answered.status_code == 404 and answered.json() == {"detail": "Not Found"}
    assert calls(kinds_api.engine) == []


# ------------------------------------------------------------------------------------------- a request, end to end

def trace_tree(engine, request_id: uuid.UUID) -> list:
    """The request's spans, read from its rows as `scripts/trace-export.py` reads them."""
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from anisotropy_api.records import AgentPlanRow, AgentRequestRow, ModelCallRow, Run

    with Session(engine, expire_on_commit=False) as session:
        return trace_spans.spans_of(session.get(AgentRequestRow, request_id), list(session.scalars(select(AgentPlanRow).where(AgentPlanRow.trace_id == request_id))),
                                    list(session.scalars(select(Run).where(Run.trace_id == request_id))),
                                    list(session.scalars(select(ModelCallRow).where(ModelCallRow.trace_id == request_id))))


def read_as_the_trace_reader(engine) -> tuple[list, str]:
    """The latest requests as `scripts/create-trace-reader.py`'s login reads them, and what it was handed as text. The login can call
    the one function: it reads no table, writes nothing, and nobody else may call the function."""
    import importlib.util

    from sqlalchemy import create_engine
    from sqlalchemy.engine import make_url
    from sqlalchemy.exc import DBAPIError

    from conftest import TEST_URL

    spec = importlib.util.spec_from_file_location("create_trace_reader", ROOT / "scripts" / "create-trace-reader.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    role = "trace_reader_test"  # not the hosted name, so a test never touches a real reader on a shared server
    try:
        script.grant_reader(engine, role)
        password = script.grant_reader(engine, role)  # a second run replaces the password and the function
        reader = create_engine(make_url(TEST_URL).set(drivername="postgresql+psycopg", username=role, password=password))
        try:
            with reader.connect() as connection:
                found = connection.execute(text("SELECT agent_traces(5)")).scalar_one()
                assert connection.execute(text("SELECT jsonb_array_length(agent_traces(0)), jsonb_array_length(agent_traces(-3))")).one() == (0, 0)
            for table in ("agent_requests", "agent_plans", "runs", "model_calls", "projects", "model_costs_by_person"):
                with reader.connect() as connection, pytest.raises(DBAPIError, match="permission denied"):
                    connection.execute(text(f"SELECT * FROM {table}"))  # noqa: S608
            for statement in ("CREATE TABLE reader_was_here (a int)", "DELETE FROM agent_requests"):
                with reader.connect() as connection, pytest.raises(DBAPIError, match="read-only transaction|permission denied"):
                    connection.execute(text(statement))
        finally:
            reader.dispose()
        with engine.connect() as connection:
            assert connection.execute(text("SELECT has_function_privilege('public', 'agent_traces(integer)', 'EXECUTE')")).scalar_one() is False
        return found, json.dumps(found)
    finally:
        with engine.begin() as connection:
            if connection.execute(text("SELECT 1 FROM pg_roles WHERE rolname = :role"), {"role": role}).first():
                connection.execute(text(f"DROP OWNED BY {role}"))
                connection.execute(text(f"DROP ROLE {role}"))
            connection.execute(text("DROP FUNCTION IF EXISTS agent_traces(integer)"))


def test_a_request_that_did_not_end_well_is_marked_failed_in_its_trace():
    """A stopped, refused, capped or unavailable request is failed at its root (amendment 13); done, a question back and one still
    going are not. A plan never approved, or read through a function made before the amendment, has no parts."""
    import datetime as dt
    from types import SimpleNamespace

    at = dt.datetime(2026, 12, 9, 3, 12, tzinfo=dt.timezone.utc)

    def root(state: str, plans=()):
        request = SimpleNamespace(id=uuid.uuid4(), kind="coupon", state=state, stages=[], writer="model", model=None, orchestrator_version="1",
                                  cost_cap_usd=Decimal("0.30"), created_at=at, updated_at=at + dt.timedelta(seconds=5))
        return trace_spans.spans_of(request, list(plans), [], [])

    assert {state: root(state)[0].failed for state in orchestrator.STATES} == {
        "staged": False, "working": False, "waiting": False, "question": False, "done": False,
        "stopped": True, "refused": True, "unavailable": True, "capped": True}
    for approved_at in (None, True):
        plan = SimpleNamespace(id=uuid.uuid4(), parent_id=None, kind="coupon", planner="coupon-plate", planner_version="1", state="proposed",
                               model=None, steps=[], approved_at=approved_at, created_at=at, updated_at=at)
        assert [s.name for s in root("waiting", [plan])] == ["request coupon", "plan coupon-plate"]


def rows(engine, table: str, trace: str) -> list:
    with engine.connect() as connection:
        return list(connection.execute(text(f"SELECT * FROM {table} WHERE trace_id = :trace"), {"trace": trace}).mappings())  # noqa: S608


@needs_test_database
def test_the_founders_wing_request_end_to_end(staged, monkeypatch):
    model = scripted(monkeypatch, GOOD, GO, WING_PLAN)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")

    assert client.get("/v1/workspace/assistant").json()["stages"] is True, "the page is told a sentence is worked as stages here"
    asked = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    rid = body["id"]
    assert (body["state"], body["kind"], body["project"], body["ask"], body["writer"], body["model"]) == ("staged", "wing", pid, ASK, "anthropic", "claude-opus-5-5")
    assert (body["calls"], body["most_calls"], body["most_stages"], body["requests_left"]) == (1, 12, 6, 30)
    assert [(s["n"], s["agents"], s["approval"], s["state"]) for s in body["stages"]] == [(1, ["optimization"], "none", "planned"), (2, ["layup", "fea"], "engineer", "planned")]
    [first] = model.asked
    spec = specialists.orchestrator()
    assert instructions(first) == spec.instructions("stages") and first["output_config"]["format"]["schema"] == orchestrator.stages_schema("wing")
    shown = first["messages"][0]["content"]
    assert capped()["title"] not in shown and EMAIL not in shown and pid not in shown and "spar_caps" not in shown  # R-11: nothing of the project
    [call] = calls(staged.engine)
    assert (call.feature, call.user_email, str(call.run_id), str(call.trace_id), str(call.parent_id)) == ("plan_stages", EMAIL, body["run_id"], rid, body["run_id"])
    [run] = rows(staged.engine, "runs", rid)
    assert (run["endpoint"], str(run["id"]), str(run["parent_id"])) == ("/v1/projects/{project_id}/requests", asked.headers[RUN_ID_HEADER], rid)
    assert run["response"]["stages"][1] == {"n": 2, "id": body["stages"][1]["id"], "agents": ["layup", "fea"], "state": "planned", "plan": None, "run": None}
    with staged.engine.connect() as connection:
        kept = connection.execute(text("SELECT orchestrator_version, cost_cap_usd FROM agent_requests WHERE id = :id"), {"id": rid}).one()
    assert tuple(kept) == (spec.version, Decimal("0.300000"))

    # stage 1 only reads: the engine's suggestion, at once, with no call to the model and no tap
    read = client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    assert read.status_code == 200, read.text
    one = read.json()["stages"][0]
    assert read.json()["state"] == "working" and one["state"] == "done" and one["plan"] is None
    assert (one["facts"]["tool"], one["facts"]["state"], one["facts"]["change"]) == ("suggest_wing_change", "found", CHANGE)
    assert one["facts"]["mass_unit"] == "kg" and 0.05 < one["facts"]["mass_added"] < 0.052 and "wing" not in one["facts"]
    assert len(model.asked) == 1 and client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == capped(), "nothing changed"
    suggestion = next(r for r in rows(staged.engine, "runs", rid) if r["endpoint"] == "/v1/wings/suggestion")
    assert str(suggestion["id"]) == one["run"] and str(suggestion["parent_id"]) == one["id"], "the read is a run of the stage"

    # stage 2 waits on that result: the model quotes the suggestion, and the wing's planner plans the quotes
    planned = client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    assert planned.status_code == 200, planned.text
    two = planned.json()["stages"][1]
    assert planned.json()["state"] == "waiting" and two["state"] == "waiting" and planned.json()["calls"] == 3
    assert two["words"] == [CHANGE, "check it with the finite element model", "tell me what governs"]
    sentence = f"{CHANGE}. check it with the finite element model. tell me what governs."
    the_plan = two["plan"]
    assert (the_plan["state"], the_plan["kind"], the_plan["ask"]) == ("proposed", "wing", sentence)
    assert the_plan["steps"] == kinds.check_wing_plan(WING_PLAN, sentence, capped()).steps
    assert two["step_agents"] == {"1": "Layup", "2": "FEA", "3": "FEA"}, "each step is shown under the agent that owns its tool"
    _, chose, wrote = model.asked
    assert instructions(chose) == spec.instructions("next") and CHANGE in chose["messages"][0]["content"]
    assert instructions(wrote) == kinds.WING.instructions and json.loads(wrote["messages"][0]["content"])["sentence"] == sentence
    [plan_row] = rows(staged.engine, "agent_plans", rid)
    assert (str(plan_row["id"]), str(plan_row["parent_id"]), plan_row["planner"]) == (the_plan["id"], two["id"], "wing")
    features = sorted((c.feature, str(c.trace_id)) for c in calls(staged.engine))
    assert features == [("plan_stages", rid), ("plan_stages", rid), ("plan_steps", rid)]
    advance_run = next(r for r in rows(staged.engine, "runs", rid) if r["endpoint"].endswith("/advance") and r["response"]["state"] == "waiting")
    assert str(advance_run["parent_id"]) == two["id"] and advance_run["inputs"] == {"request": rid, "stage": 2}
    assert {str(c.parent_id) for c in calls(staged.engine) if c.feature == "plan_steps"} == {str(advance_run["id"])}

    # nothing moves until the engineer approves the stage's plan, through the plan's own route
    still = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    assert still["state"] == "waiting" and len(model.asked) == 3 and still["requests_left"] == 29
    approved = client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/approve", json={"base": the_plan["base"]})
    assert approved.status_code == 200, approved.text
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] != capped(), "the approval made the change"
    shown_now = client.get(f"/v1/projects/{pid}/requests/{rid}").json()
    assert shown_now["state"] == "waiting" and shown_now["stages"][1]["plan"]["state"] == "running", "a look shows the plan as it stands"
    for n, note in ((2, "lowest margin 0.894 in case 6"), (3, "The upper skin governs, at the root.")):
        reported = client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/steps/{n}", json={"state": "done", "note": note})
        assert reported.status_code == 200, reported.text
    ended_ = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    assert ended_["state"] == "done" and [s["state"] for s in ended_["stages"]] == ["done", "done"]
    assert ended_["stages"][1]["facts"]["plan"] == "done" and ended_["stages"][1]["facts"]["steps"][2]["note"] == "The upper skin governs, at the root."
    again = client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    assert again.status_code == 200 and again.json()["state"] == "done" and len(model.asked) == 3, "an ended request is answered as it stands"
    # the request read back as a tree of spans (ADR-0191 amendment 4): the request, its stages, and each plan, run and call under them
    spans = trace_tree(staged.engine, uuid.UUID(rid))
    by_id = {span.id: span for span in spans}
    names = lambda parent: sorted(s.name for s in spans if s.parent == parent)  # noqa: E731
    root, stage_one, stage_two = spans[0], uuid.UUID(ended_["stages"][0]["id"]), uuid.UUID(ended_["stages"][1]["id"])
    assert (root.id, root.parent, root.name, root.attributes["request.state"]) == (uuid.UUID(rid), None, "request wing", "done")
    assert [s.name for s in spans if s.parent == root.id and s.name.startswith("stage")] == ["stage 1 optimization", "stage 2 layup+fea"]
    assert names(stage_one) == ["run /v1/projects/{project_id}/requests/{request_id}/advance", "run /v1/wings/suggestion"], "the step, and its read"
    assert "plan wing" in names(stage_two) and any(n.endswith("/advance") for n in names(stage_two))
    assert not [s.name for s in spans if s.failed], "a request that ended done has no failed span: a solved run is not a failure"
    the_plan_span = next(s for s in spans if s.name == "plan wing")
    wait, work = (next(s for s in spans if s.parent == the_plan_span.id and s.name == name) for name in (trace_spans.WAIT, trace_spans.WORK))
    assert the_plan_span.start == wait.start <= wait.end == work.start <= work.end == the_plan_span.end, (
        "an approved plan's time is its wait for the approval and then the work on its steps, each a span of its own (amendment 13)")
    models = [s for s in spans if s.name.startswith("model ")]
    assert sorted(s.name for s in models) == ["model plan_stages", "model plan_stages", "model plan_steps"]
    assert all(by_id[s.parent].name.startswith("run ") and s.attributes["llm.model_name"] == "claude-opus-5-5" for s in models)
    assert all(by_id[s.parent].start <= s.start and s.end <= by_id[s.parent].end for s in spans if s.parent), "a span lies inside its parent"
    assert len({trace_spans.span_id_of(s.id) for s in spans}) == len(spans) and trace_spans.trace_id_of(root.id) == uuid.UUID(rid).int
    told = json.dumps([[s.name, s.attributes] for s in spans], default=str)
    assert ASK not in told and EMAIL not in told and CHANGE not in told and "spar" not in told, "no sentence, email or content leaves in a span"
    # the same request read by the login that can only read traces (amendment 12): the same spans, and nothing else of the rows
    read_back, handed = read_as_the_trace_reader(staged.engine)
    assert [r["request"]["id"] for r in read_back] == [rid]
    again_spans = trace_spans.spans_of(*trace_spans.rows_of(read_back[0]))
    assert [dataclasses.astuple(s) for s in again_spans] == [dataclasses.astuple(s) for s in spans], "both ways of reading give the same spans"
    assert ASK not in handed and EMAIL not in handed and CHANGE not in handed and "spar" not in handed and "governs" not in handed, (
        "what the reader is handed holds no sentence, email, stage's words, step or note")

    # the contract the page's tests play (tests/browser/stage-card.spec.ts): each answer of this request, in its keys
    ours = {"staged": body, "read": read.json(), "planned": planned.json(), "approved": approved.json(), "running": shown_now, "done": ended_}
    if os.environ.get(WRITE_CONTRACT) == "1":
        CONTRACT.parent.mkdir(parents=True, exist_ok=True)
        CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(CONTRACT.read_text(encoding="utf-8"))
    assert list(kept) == list(ours), f"run with {WRITE_CONTRACT}=1"
    for name in ("staged", "read", "planned", "running", "done"):
        assert set(kept[name]) == set(ours[name]) and kept[name]["state"] == ours[name]["state"], f"{name}: run with {WRITE_CONTRACT}=1"
        assert [set(stage) for stage in kept[name]["stages"]] == [set(stage) for stage in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(s["agents"], s["state"], s["words"], s["step_agents"]) for s in kept[name]["stages"]] == \
            [(s["agents"], s["state"], s["words"], s["step_agents"]) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"


@needs_test_database
def test_a_list_refused_twice_is_refused_with_the_reasons_and_a_question_is_asked_back(staged, monkeypatch):
    # (a fault of a stage's line alone no longer refuses a second list, amendment 19: this list's words are not the sentence's)
    bad = listed(stage(["fea"], "Run the check", ["tell me which of the 12 plies governs"]))
    model = scripted(monkeypatch, bad, bad, listed(question="Which part should carry the plies?"))
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()
    assert (body["state"], body["stages"], body["withheld"], body["calls"]) == ("refused", [], True, 2)
    assert "is not words of the sentence" in body["reason"]
    told = json.loads(model.asked[1]["messages"][0]["content"])["refused"]["reasons"]
    assert len(told) == 1 and told[0].startswith("stage 1: ") and "is not words of the sentence" in told[0]
    asked = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()
    assert (asked["state"], asked["question"], asked["stages"]) == ("question", "Which part should carry the plies?", [])
    moved = client.post(f"/v1/projects/{pid}/requests/{asked['id']}/advance").json()
    assert moved["state"] == "question" and len(model.asked) == 3


def test_a_quote_is_the_sentences_words_whatever_marks_the_statement_is_laid_out_with():
    """A pasted statement with bold labels and a numbered list (amendment 15): a quote that leaves a mark out, or runs from one item
    into the next, is still its words; words it does not write, and a number it does not write, are still refused."""
    statement = ("# A wing panel\n\n**Layup.** Add 2 plies to the spar caps\n(at 0° along the span).\n\n**What I need:**\n"
                 "1. check it with the finite element model;\n2. tell me what governs.\n- and `how sure` you are")

    def reasons(*words):
        return orchestrator.check_stages(listed(stage(["layup", "fea"], "Add the plies and check", list(words))), statement, "wing").reasons

    assert reasons("Layup. Add 2 plies to the spar caps (at 0° along the span)", "check it with the finite element model; tell me what governs",
                   "What I need: 1. check it", "and how sure you are", "**Layup.** Add 2 plies") == []
    assert reasons("Add 3 plies to the spar caps") == ["stage 1: its quote is not words of the sentence"]
    assert reasons("check it with the finite element model; 3. tell me what governs") == ["stage 1: its quote is not words of the sentence"]
    assert reasons("tell me what fails") == ["stage 1: its quote is not words of the sentence"]


def test_an_answer_is_the_words_after_the_earlier_sentence_and_the_first_working_stage_carries_it():
    earlier = "Solve the plate at total thicknesses of 25 mm, 10 mm and 5 mm."
    assert orchestrator.answer_of(earlier, "Solve the plate at total thicknesses of 25 mm, 10 mm and 5 mm. 25 mm") == "25 mm"
    assert orchestrator.answer_of(earlier + " 25 mm", earlier + " 25 mm. 25 mm") == "25 mm", "a second answer to a second question"
    assert orchestrator.answer_of(earlier, earlier) is None and orchestrator.answer_of(earlier, "Solve the plate.") is None
    assert orchestrator.answer_of("Add 2 plies", "Add 20 plies") is None, "a sentence that only begins alike is not that one continued"
    assert orchestrator.answer_of(earlier, earlier + " " + "x" * 401) is None, "longer than a quote may be"

    def stages():
        return [{"n": 1, "only_reads": True, "words": []}, {"n": 2, "only_reads": False, "words": ["Solve the plate"]},
                {"n": 3, "only_reads": False, "words": ["tell me what governs"]}]

    assert [s["words"] for s in orchestrator.carry_answer(stages(), "25 mm")] == [[], ["Solve the plate", "25 mm"], ["tell me what governs"]]
    assert orchestrator.carry_answer(stages(), None) == stages() and orchestrator.carry_answer(stages(), "the PLATE") == stages(), (
        "no answer, or one a stage already quotes, changes nothing")


@needs_test_database
def test_the_answer_to_a_stages_question_reaches_the_planner_that_asked(staged, monkeypatch):
    """Found on the live site (2026-12-09): a stage's plan asked back, the engineer answered, the sentence was listed again with the
    answer after it, the list left the answer out of the stage's words, and the planner asked the same question again."""
    sentence = "Add 2 0° plies from the root to 25 % span and check it with the finite element model."
    words = ["Add 2 0° plies from the root to 25 % span", "check it with the finite element model"]
    one = listed(stage(["layup", "fea"], "Add the plies and run the finite element check", words))
    asks_back = {**plan(), "question": "Which part do you mean?"}
    answered = plan(wing_step("add_plies", "Add 2 0° plies from the root to 25 % span", part="spar_caps", angle="0", count="2", **{"from": "root", "to": "25"}),
                    wing_step("check", "check it with the finite element model"))
    model = scripted(monkeypatch, one, asks_back, answered, one)  # the answer lists nothing again (amendment 17)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    first = client.post(f"/v1/projects/{pid}/requests", json={"ask": sentence}).json()
    assert first["stages"][0]["words"] == [sentence], "a lone working stage carries the whole sentence (amendment 28)"
    asked = client.post(f"/v1/projects/{pid}/requests/{first['id']}/advance").json()
    assert (asked["state"], asked["question"]) == ("question", "Which part do you mean?")

    again = client.post(f"/v1/projects/{pid}/requests", json={"ask": f"{sentence.rstrip('.')}. the spar caps"}).json()
    assert again["state"] == "staged" and again["stages"][0]["words"] == [sentence, "the spar caps"], "the answer after the words it had"
    assert again["calls"] == 0 and len(model.asked) == 2, "the stages are picked up, not listed again"
    planned = client.post(f"/v1/projects/{pid}/requests/{again['id']}/advance").json()
    assert planned["state"] == "waiting" and planned["stages"][0]["plan"]["state"] == "proposed", planned
    assert "the spar caps." in model.asked[2]["messages"][0]["content"], "the planner that asked is given the answer"

    # a sentence that continues the first one after its question was answered carries nothing: the latest request asked nothing
    other = client.post(f"/v1/projects/{pid}/requests", json={"ask": f"{sentence.rstrip('.')}. the spar caps. and the skins"}).json()
    assert other["stages"][0]["words"] == [f"{sentence.rstrip('.')}. the spar caps. and the skins"], \
        "the earlier question was answered: its request did not end with a question, so the sentence is listed afresh"


def test_an_answer_picks_up_the_stages_of_the_request_that_asked():
    """Amendment 17: the stages before the one that asked are kept as they ended, the one that asked starts again as listed with the
    answer after its words, the ones after it as listed; nothing is picked up when there is no answer or no working stage asked."""
    def earlier():
        return [{"n": 1, "id": "a", "agents": ["optimization"], "shown": ["Optimization"], "does": "Find the change", "words": ["Raise the margin"],
                 "from_result": False, "only_reads": True, "approval": "none", "state": "done", "plan": None, "run": "r1", "facts": {"found": 1},
                 "note": None},
                {"n": 2, "id": "b", "agents": ["layup"], "shown": ["Layup"], "does": "Make the change", "words": [CHANGE], "from_result": True,
                 "only_reads": False, "approval": "engineer", "state": "planned", "plan": "p2", "run": None, "facts": None,
                 "note": "Which caps?", "again": ["the plan stopped"], "replaced": ["p1"], "changes": ["only the root"]},
                {"n": 3, "id": "c", "agents": ["fea"], "shown": ["FEA"], "does": "Check it", "words": ["check it"], "from_result": True,
                 "only_reads": False, "approval": "engineer", "state": "planned", "plan": None, "run": None, "facts": None, "note": None}]

    one, two, three = orchestrator.resume(earlier(), "both")
    assert one == earlier()[0], "a stage that ended stands as it ended"
    assert two["words"] == [CHANGE, "both"] and two["answered"] == "both" and two["id"] != "b"
    assert two["does"] == "Layup works on this part of your sentence, with your answer", "the line written before the answer is not kept"
    assert one["does"] == earlier()[0]["does"] and three["does"] == "Check it", "the other stages keep their lines"
    assert {k: two[k] for k in ("state", "plan", "run", "facts", "note")} == {"state": "planned", "plan": None, "run": None, "facts": None, "note": None}
    assert not {"again", "replaced", "changes"} & set(two), "the stage starts again as it was listed"
    assert three["words"] == ["check it"] and "answered" not in three and three["id"] != "c"
    assert orchestrator.resume(earlier(), "the SPAR caps")[1]["words"] == [CHANGE, "the SPAR caps"], "an answer stands after the words it answers, also where they write it already"
    assert orchestrator.resume(earlier(), CHANGE)[1]["words"] == [CHANGE], "the same words are not added twice"
    assert orchestrator.resume(earlier(), None) is None
    waiting = earlier()
    waiting[1]["state"] = "waiting"
    assert orchestrator.resume(waiting, "both") is None, "a stage whose plan waits for approval asked nothing"
    unplanned = earlier()
    unplanned[1]["plan"] = None
    assert orchestrator.resume(unplanned, "both") is None, "the orchestrator's own question: the sentence is listed afresh"


@needs_test_database
def test_an_answer_to_a_later_stage_keeps_the_stages_before_it_and_plans_the_one_that_asked_at_once(staged, monkeypatch):
    """Amendment 17: the second stage's plan asked after the first stage had read; the answer neither lists the stages again nor works
    the first stage again, and the stage that asked is planned with the answer, not chosen again from what the first one found."""
    asks_back = {**plan(), "question": "Which spar caps do you mean?"}
    model = scripted(monkeypatch, GOOD, GO, asks_back, WING_PLAN)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    asked = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    assert (asked["state"], asked["stages"][0]["state"], len(model.asked)) == ("question", "done", 3), asked

    again = client.post(f"/v1/projects/{pid}/requests", json={"ask": f"{ASK.rstrip('.')}. both"}).json()
    assert again["state"] == "staged" and again["calls"] == 0 and len(model.asked) == 3, "nothing is listed again"
    first, second = again["stages"]
    assert {k: first[k] for k in ("id", "state", "run", "facts")} == {k: asked["stages"][0][k] for k in ("id", "state", "run", "facts")}
    assert second["words"] == [*asked["stages"][1]["words"], "both"] and second["state"] == "planned" and second["plan"] is None
    planned = client.post(f"/v1/projects/{pid}/requests/{again['id']}/advance").json()
    assert planned["state"] == "waiting" and planned["stages"][1]["plan"]["state"] == "proposed" and len(model.asked) == 4, planned
    assert "both." in model.asked[3]["messages"][0]["content"], "planned at once, with the answer"


@needs_test_database
def test_the_same_answer_on_another_project_is_listed_afresh(staged, monkeypatch):
    model = scripted(monkeypatch, GOOD, GO, {**plan(), "question": "Which spar caps do you mean?"}, GOOD)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    assert client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()["state"] == "question"
    elsewhere = project(client, {"wing": capped()}, kind="wing")
    other = client.post(f"/v1/projects/{elsewhere}/requests", json={"ask": f"{ASK.rstrip('.')}. both"}).json()
    assert other["calls"] == 1 and len(model.asked) == 4 and [s["state"] for s in other["stages"]] == ["planned", "planned"], other


@needs_test_database
def test_a_request_past_its_cost_cap_or_its_calls_asks_the_model_no_more(staged, monkeypatch):
    model = scripted(monkeypatch, GOOD, GO, WING_PLAN)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    assert client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()["state"] == "working"
    with staged.engine.begin() as connection:  # the request was made under a cap its first call already reached
        connection.execute(text("UPDATE agent_requests SET cost_cap_usd = 0.000001 WHERE id = :id"), {"id": rid})
    capped_ = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    assert (capped_["state"], capped_["reason"]) == ("capped", orchestrator.CAPPED_COST) and len(model.asked) == 1
    assert capped_["stages"][1]["state"] == "planned" and capped_["stages"][1]["plan"] is None


@needs_test_database
def test_a_stage_whose_plan_is_refused_stops_the_request_and_a_stop_quotes_the_fact(staged, monkeypatch):
    wrong = plan(wing_step("add_plies", CHANGE, part="spar_caps", angle="0", count="4"))
    # refused by its planner's two answers, the stage goes back once more with why (amendment 16), and then the request stops
    model = scripted(monkeypatch, GOOD, GO, wrong, wrong, wrong, wrong, GOOD, {"action": "stop", "quotes": [], "because": CHANGE})
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    stopped = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    assert stopped["state"] == "stopped" and stopped["stages"][1]["state"] == "failed" and stopped["stages"][1]["plan"]["state"] == "refused"
    why = stopped["stages"][1]["plan"]["reason"]
    # the engineer is told plainly that nothing changed, what the check found and what to do; the planner was given the reason alone (am. 30)
    assert stopped["reason"] == stopped["stages"][1]["note"] == orchestrator.refused_words(why) and len(model.asked) == 6
    assert stopped["reason"].startswith(orchestrator.REFUSED_LEAD) and f"What the check found: {why.rstrip('.')}." in stopped["reason"]
    assert stopped["stages"][1]["again"] == [why] and len(stopped["stages"][1]["replaced"]) == 1
    given = json.loads(model.asked[4]["messages"][0]["content"])["refused"]
    assert given["plan"] is None and given["reasons"] == [why], "the planner is first shown why its plan was refused"
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == capped()

    second = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    client.post(f"/v1/projects/{pid}/requests/{second}/advance")
    ended_ = client.post(f"/v1/projects/{pid}/requests/{second}/advance").json()
    assert (ended_["state"], ended_["reason"]) == ("stopped", CHANGE) and ended_["stages"][1]["state"] == "skipped" and ended_["stages"][1]["plan"] is None


@needs_test_database
def test_a_plan_that_stops_at_a_step_goes_back_to_its_planner_once_with_the_step_and_why_and_a_second_stop_ends_the_request(staged, monkeypatch):
    """ADR-0191 amendment 16."""
    model = scripted(monkeypatch, GOOD, GO, WING_PLAN, WING_PLAN)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    waited = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()["stages"][1]
    first = waited["plan"]
    why = "The finite element check stopped: the mesh could not be made"

    def stop(the_plan: dict) -> dict:
        assert client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/approve", json={"base": the_plan["base"]}).status_code == 200
        assert client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/steps/2", json={"state": "failed", "note": why}).status_code == 200
        return client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()

    again = stop(first)
    two = again["stages"][1]
    assert again["state"] == "waiting" and two["state"] == "waiting" and two["plan"]["state"] == "proposed" and two["plan"]["id"] != first["id"]
    assert two["again"] == [why] and two["replaced"] == [first["id"]] and two["words"] == waited["words"], "it carries the words it was planned with"
    assert len(model.asked) == 4, "the planner is asked once more, and the stage's words are not chosen again"
    given = json.loads(model.asked[3]["messages"][0]["content"])["refused"]
    assert given["reasons"] == [f"step 2 failed when it was applied: {why}",
                                "step 1 was applied before it and the model stands as changed: plan what is still to do"]
    assert [(s["tool"], s["state"]) for s in given["plan"]] == [("add_plies", "done"), ("check", "failed"), ("answer", "skipped")]
    assert {str(c.trace_id) for c in calls(staged.engine)} == {rid}, "the call counts in the request"
    # nothing runs until the engineer approves the plan that took its place; when that one stops too, the request stops
    ended_ = stop(two["plan"])
    assert (ended_["state"], ended_["reason"]) == ("stopped", why) and ended_["stages"][1]["state"] == "failed" and len(model.asked) == 4
    assert ended_["stages"][1]["again"] == [why]


@needs_test_database
def test_a_plan_that_stops_only_at_an_answer_after_its_run_is_not_planned_again_and_its_stage_ends(staged, monkeypatch):
    """ADR-0191 amendment 18: a live run of 2026-12-11 answered two of its three questions, could not read the third from the result,
    and the stage was planned again after the run; the plan, which could only repeat the work, was refused twice and the request
    stopped. An answer comes after the run, so a plan whose only failed steps are answers ends its stage with what it found."""
    model = scripted(monkeypatch, GOOD, GO, WING_PLAN)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    client.post(f"/v1/projects/{pid}/requests/{rid}/advance")
    the_plan = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()["stages"][1]["plan"]
    assert client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/approve", json={"base": the_plan["base"]}).status_code == 200
    assert client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/steps/2", json={"state": "done", "note": None}).status_code == 200
    unread = "No answer to read in this result"
    assert client.post(f"/v1/projects/{pid}/plans/{the_plan['id']}/steps/3", json={"state": "failed", "note": unread}).status_code == 200
    ended_ = client.post(f"/v1/projects/{pid}/requests/{rid}/advance").json()
    two = ended_["stages"][1]
    assert two["state"] == "done" and not two.get("again") and len(model.asked) == 3, "no more call: the planner is not asked again"
    assert ended_["state"] == "done", ended_
    assert [(s["tool"], s["state"], s["note"]) for s in two["facts"]["steps"]][-1] == ("answer", "failed", unread), "what it could not answer stays said"
    steps = [{"tool": "check", "state": "done"}, {"tool": "answer", "state": "failed"}, {"tool": "answer", "state": "done"}]
    assert orchestrator.answers_alone_failed(steps)
    assert not orchestrator.answers_alone_failed([{"tool": "check", "state": "failed"}, {"tool": "answer", "state": "skipped"}])
    assert not orchestrator.answers_alone_failed([{"tool": "answer", "state": "done"}]), "nothing failed"


@needs_test_database
def test_a_list_that_leaves_a_stated_quantity_in_no_stage_is_asked_again_with_what_it_left_out_and_refused_when_it_still_does(staged, monkeypatch):
    """ADR-0191 amendment 16, on a made-up statement: a number with a unit and a layup in brackets are looked for; a bare number is not."""
    said = ("Make the skin [0/45/-45/90]2s, pull the tip with 350 N in 3 steps and check it with the finite element model. "
            "Keep the deflection under 12 mm and tell me what governs.")
    report = stage(["report"], "Write the report", ["tell me what governs"])  # two stages: a lone working stage carries it all (am. 28)
    short = listed(stage(["layup", "fea"], "Lay up the skin and check it", ["check it with the finite element model"]), report)
    whole = listed(stage(["layup", "fea"], "Lay up the skin, load the tip and check it",
                         ["Make the skin [0/45/-45/90]2s", "pull the tip with 350 N", "check it with the finite element model",
                          "Keep the deflection under 12 mm"]), report)
    model = scripted(monkeypatch, short, whole, short, short)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    body = client.post(f"/v1/projects/{pid}/requests", json={"ask": said}).json()
    assert body["state"] == "staged" and len(body["stages"][0]["words"]) == 4 and len(model.asked) == 2
    told = json.loads(model.asked[1]["messages"][0]["content"])["refused"]["reasons"]
    assert len(told) == 1 and told[0].startswith("the stages leave out [0/45/-45/90]2s, 350 N, 12 mm: "), "named as written, in order; not the 3"
    refused = client.post(f"/v1/projects/{pid}/requests", json={"ask": said}).json()
    assert refused["state"] == "refused" and refused["stages"] == [] and "[0/45/-45/90]2s, 350 N, 12 mm" in refused["reason"]


def test_a_second_list_whose_only_fault_is_a_stages_line_is_kept_with_a_line_code_writes():
    """ADR-0191 amendment 19: a plain request is not refused for the card's label."""
    said = "clamp the lower edge, push the upper edge with 3 kN and tell me if it holds"
    verdict = listed(stage(["fea"], "Clamp, push and it holds", [said]))
    first = orchestrator.check_stages(verdict, said, "plate")
    assert not first.ok and "states a verdict" in first.reasons[0], "the first list is refused for it, so the model is asked again"
    kept = orchestrator.check_stages(verdict, said, "plate", plain_lines=True)
    assert kept.ok and kept.stages[0]["does"] == "FEA works on this part of your sentence" and kept.stages[0]["words"] == [said]
    both = orchestrator.check_stages(listed(stage(["layup", "fea"], "x" * 200, [said])), said, "plate", plain_lines=True)
    assert both.ok and both.stages[0]["does"] == "Layup and FEA work on this part of your sentence"
    other = orchestrator.check_stages(listed(stage(["fea"], "It holds", ["words not of the sentence"])), said, "plate", plain_lines=True)
    assert not other.ok, "any other fault still refuses the list"


@needs_test_database
def test_a_plain_request_whose_line_states_a_verdict_twice_is_staged_and_not_refused(staged, monkeypatch):
    said = "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds"
    verdict = listed(stage(["fea"], "Clamp, pull and it holds", [said]))
    model = scripted(monkeypatch, verdict, verdict)
    client = staged.client
    body = client.post(f"/v1/projects/{project(client, PLATE)}/requests", json={"ask": said}).json()
    assert body["state"] == "staged" and len(model.asked) == 2 and body["stages"][0]["does"] == "FEA works on this part of your sentence"
    assert "states a verdict" in json.loads(model.asked[1]["messages"][0]["content"])["refused"]["reasons"][0]


# A made-up statement that asks for several results in a numbered list, and a list whose one stage quotes only part of what it asks.
SEVERAL = ("Pull a 300 mm by 200 mm glass-epoxy plate along its length with 5 kN, its short edges gripped. What I need: 1. the largest "
           "strain; 2. the strain at its centre and at each of its four corners; 3. whether any ply fails.")


def test_a_lone_working_stage_carries_the_whole_sentence_and_no_asked_result_is_dropped():
    """Amendment 28. Found on the live site (2026-12-14): a list of one stage quoted a numbered ask by its last words only, and the
    results it asked for before them reached no planner. A lone stage that works is given the whole sentence; a stage that only reads,
    and every stage of a longer list, keeps its quotes."""
    cut = listed(stage(["fea"], "Pull the plate and answer", ["Pull a 300 mm by 200 mm glass-epoxy plate along its length with 5 kN",
                                                              "whether any ply fails"]))
    found = orchestrator.whole_for_one(orchestrator.check_stages(cut, SEVERAL, "plate"), SEVERAL)
    assert found.ok and found.stages[0]["words"] == [SEVERAL], "the centre and the corners reach the planner"
    assert orchestrator.check_carried(found, SEVERAL).ok
    reads = listed(stage(["report"], "Write the report", ["whether any ply fails"]))
    kept = orchestrator.whole_for_one(orchestrator.check_stages(reads, SEVERAL, "plate"), SEVERAL)
    assert kept.ok and kept.stages[0]["words"] == ["whether any ply fails"], "a stage that only reads keeps its quotes"
    two = listed(stage(["fea"], "Pull the plate", ["Pull a 300 mm by 200 mm glass-epoxy plate along its length with 5 kN"]),
                 stage(["report"], "Write the report", ["whether any ply fails"]))
    both = orchestrator.whole_for_one(orchestrator.check_stages(two, SEVERAL, "plate"), SEVERAL)
    assert both.ok and both.stages[0]["words"] == ["Pull a 300 mm by 200 mm glass-epoxy plate along its length with 5 kN"]
    refused = orchestrator.whole_for_one(orchestrator.check_stages(listed(stage(["fea"], "Run it", ["words not of the sentence"])),
                                                                   SEVERAL, "plate"), SEVERAL)
    assert not refused.ok and refused.stages == [], "a refused list is not mended"


def test_a_lone_cad_stage_is_refused_where_the_sentence_writes_a_load_or_a_layup_and_else_carries_the_whole_sentence():
    """Amendment 29, on a made-up statement: a part not yet held, listed as the CAD agent's stage alone. Kept, the request would end
    with the part drawn and the load and the layup worked by no agent, whether the stage quotes them or not."""
    said = ("A flat hatch lid, 500 x 350 mm, hinged along one long side, with 3 kPa on top, [0/90]3s of glass/epoxy. "
            "How far does the middle sag?")
    for words in (["A flat hatch lid, 500 x 350 mm"], [said]):
        found = orchestrator.whole_for_one(orchestrator.check_stages(listed(stage(["cad"], "Draw the lid", words)), said, "part", False), said)
        assert not found.ok and found.stages == [] and "3 kPa" in found.reasons[0] and "[0/90]3s" in found.reasons[0], words
    both = listed(stage(["cad"], "Draw the lid", ["A flat hatch lid, 500 x 350 mm"]),
                  stage(["layup", "fea"], "Lay it up, hold and load it and solve",
                        ["hinged along one long side, with 3 kPa on top, [0/90]3s of glass/epoxy", "How far does the middle sag?"]))
    assert orchestrator.check_carried(orchestrator.whole_for_one(orchestrator.check_stages(both, said, "part", False), said), said).ok
    # a sentence of a shape alone: the lone CAD stage is given all of it, so a clause with no number is not dropped
    shape = "A flat hatch lid, 500 x 350 mm, with its corners rounded at 20 mm and a finger notch on one long side, tapered 5 degrees"
    cut = listed(stage(["cad"], "Draw the lid", ["A flat hatch lid, 500 x 350 mm"]))
    whole = orchestrator.whole_for_one(orchestrator.check_stages(cut, shape, "part", False), shape)
    assert whole.ok and whole.stages[0]["words"] == [shape] and orchestrator.beyond_shape(shape) == []


@needs_test_database
def test_a_request_of_one_stage_gives_its_planner_every_result_the_sentence_asks_for(staged, monkeypatch):
    from test_planner import GOOD as PLATE_PLAN
    # the plan's steps quote another sentence, so its planner is asked again with why: only what it was given is looked at here
    model = scripted(monkeypatch, listed(stage(["fea"], "Pull the plate and answer", ["whether any ply fails"])), *[PLATE_PLAN] * 4)
    client = staged.client
    pid = project(client, PLATE)
    body = client.post(f"/v1/projects/{pid}/requests", json={"ask": SEVERAL}).json()
    assert body["state"] == "staged" and body["stages"][0]["words"] == [SEVERAL] and len(model.asked) == 1, body
    client.post(f"/v1/projects/{pid}/requests/{body['id']}/advance")
    assert "at each of its four corners" in model.asked[1]["messages"][0]["content"], "the planner is given every result asked for"


def test_what_a_list_leaves_out_counts_the_answer_carried_and_not_a_size_of_the_part_held():
    said = "Hold the 2000 mm wing at its root and pull the tip with 40 lbf. 0.25 mm"
    stages = [{"words": ["Hold the 2000 mm wing at its root"]}, {"words": ["and the tip"]}]
    assert orchestrator.left_out(said, stages) == ["40 lbf", "0.25 mm"]
    assert orchestrator.left_out(said, stages, answer="0.25 mm") == ["40 lbf"]
    assert orchestrator.left_out(said, [{"words": ["pull the tip with 40 lbf"]}], "0.25 mm", [Decimal(2000)]) == []
    kept = orchestrator.Checked(stages=[{"words": []}])
    assert orchestrator.check_carried(kept, "Tell me what governs in step 2.").ok, "a sentence that states no quantity leaves none out"


# A made-up statement that lists its values with commas, and the list a model gave for it: each value quoted alone (2026-12-13).
TENSION = ("Tension coupon 250 mm long and 25 mm wide, [0/90]2s, 0.15 mm plies, E1 135 GPa, E2 9 GPa, G12 5 GPa, v12 0.3, "
           "Xt 2000 MPa, Xc 1100 MPa, Yt 60 MPa, Yc 190 MPa, S 90 MPa, pulled to 10 kN. What is the strain and does any ply fail?")
EACH_ALONE = ["250 mm long", "25 mm wide", "[0/90]2s", "0.15 mm plies", "E1 135 GPa", "E2 9 GPa", "G12 5 GPa", "v12 0.3", "Xt 2000 MPa",
              "Xc 1100 MPa", "Yt 60 MPa", "Yc 190 MPa", "S 90 MPa", "pulled to 10 kN", "What is the strain and does any ply fail?"]


def test_a_stage_that_quotes_each_value_of_a_list_alone_carries_the_runs_of_the_sentence_that_hold_them():
    """ADR-0191 amendment 20: more quotes than a stage carries are joined by code into the sentence's own runs, closest first, and the
    list is kept with no second call."""
    found = orchestrator.check_carried(orchestrator.check_stages(listed(stage(["layup", "fea"], "Set up the coupon, pull it and answer",
                                                                              EACH_ALONE)), TENSION, "plate"), TENSION)
    assert found.ok, found.reasons
    assert found.stages[0]["words"] == ["250 mm long", TENSION[TENSION.index("25 mm wide"):]], "a written list becomes one quote"
    assert orchestrator.joined(EACH_ALONE[:8], TENSION, []) == EACH_ALONE[:8], "eight are left as the model gave them"


def test_quotes_written_with_only_a_space_between_are_one_phrase_however_few_the_stage_carries():
    """ADR-0191 amendment 20: a terse request quoted word group by word group carries its phrases whole ("3 kN at x=150"), and a list
    split at commas keeps its quotes; a word another stage quotes between two quotes keeps them apart."""
    terse = "AS4/3501-6 [45/-45]s all walls, clamp x=0, 3 kN at x=150, solve"
    pieces = ["AS4/3501-6", "[45/-45]s", "all walls", "clamp x=0", "3 kN", "at x=150", "solve"]
    assert orchestrator.joined(pieces, terse, []) == ["AS4/3501-6 [45/-45]s all walls", "clamp x=0", "3 kN at x=150", "solve"]
    assert orchestrator.joined(["clamp x=0", "solve"], terse, []) == ["clamp x=0", "solve"]
    assert orchestrator.joined(["AS4/3501-6", "all walls"], terse, ["[45/-45]s"]) == ["AS4/3501-6", "all walls"]
    checked = orchestrator.check_stages(
        {"question": None, "stages": [{"agents": ["layup", "fea"], "does": "Set the layup, the support and the load, then solve",
                                       "words": pieces, "from_result": False}]}, terse, "part")
    assert checked.reasons == []
    assert checked.stages[0]["words"] == ["AS4/3501-6 [45/-45]s all walls", "clamp x=0", "3 kN at x=150", "solve"]


# A made-up pull to failure whose two energies are named once, before the first of them.
PULLED = ("Pull a strip 180 mm long and 20 mm wide to failure, 8 plies of 0.2 mm, [0/60/-60/90]s. The tape has E1 140 GPa, E2 9 GPa, S 70 MPa, "
          "and fracture energies 480 lbf/in for the fibre in tension and in compression and 1.9 lbf/in for the matrix in tension and in "
          "compression. One end is clamped and the other is pulled along the strip.")


def test_a_quote_that_begins_at_a_value_carries_the_words_that_name_it():
    """ADR-0191 amendment 36: a value quoted without its name is no longer known for what it is, so the quote begins where its clause
    does; the fracture energies are then read by their fixed patterns, as they are from the whole sentence."""
    cut = ["E1 140 GPa, E2 9 GPa", "480 lbf/in for the fibre in tension and in compression", "1.9 lbf/in for the matrix in tension and in compression"]
    kept = orchestrator.named(cut, PULLED, ["a strip 180 mm long and 20 mm wide"])
    assert kept == [cut[0], "fracture energies " + cut[1], cut[2]]
    assert part_planner.stated_energies(orchestrator.sentence_of(cut))[0] == {}, "with no name, a force per length is no energy"
    assert part_planner.stated_energies(orchestrator.sentence_of(kept)) == part_planner.stated_energies(PULLED)
    assert len(part_planner.stated_energies(PULLED)[0]) == 4
    found = orchestrator.check_stages({"question": None, "stages": [{"agents": ["layup", "fea"], "does": "Set the layup and pull it",
                                                                    "words": cut, "from_result": False}]}, PULLED, "part")
    assert found.ok and found.stages[0]["words"] == kept, found.reasons


def test_a_quote_is_begun_earlier_only_where_the_words_before_it_name_its_value():
    said = "A plate 300 mm long under a pressure of 0.4 MPa, 2 kN at x=300; and 2 kN at x=0."
    assert orchestrator.named(["0.4 MPa"], said, []) == ["0.4 MPa"], "another number stands in its clause: which words are its own is not known"
    assert orchestrator.named(["0.4 MPa"], said, ["A plate 300 mm long"]) == ["under a pressure of 0.4 MPa"], "no word another stage quotes is taken"
    assert orchestrator.named(["300 mm long"], said, []) == ["300 mm long"], "what a length measures is written after it"
    assert orchestrator.named(["2 kN"], said, []) == ["2 kN"], "written twice: which is meant is not known"
    assert orchestrator.named(["pressure of 0.4 MPa", "0.4 MPa"], said, []) == ["pressure of 0.4 MPa", "0.4 MPa"], "its name is quoted already"
    assert orchestrator.named(["0.5 MPa", 3], said, []) == ["0.5 MPa", 3], "a quote not written is given back, for the checks to refuse"


def test_a_join_takes_in_no_word_another_stage_quotes_nor_makes_a_quote_too_long_nor_reads_a_quote_not_written():
    others = ["v12 0.3"]
    words = [q for q in EACH_ALONE if q not in others]
    kept = orchestrator.joined(words, TENSION, others)
    assert len(kept) <= orchestrator.MAX_QUOTES and all(w in TENSION and "v12 0.3" not in w for w in kept), kept
    two = orchestrator.check_stages(listed(stage(["layup"], "Lay up the coupon", words), stage(["fea"], "Pull it and answer", others,
                                                                                                    from_result=True)), TENSION, "plate")
    assert two.ok and two.stages[1]["words"] == others, two.reasons
    apart = (" " + "x" * 401 + " ").join(f"{n} mm" for n in range(10))
    far = [f"{n} mm" for n in range(10)]
    assert orchestrator.joined(far, apart, []) == far, "no join may be longer than a quote may be"
    refused = orchestrator.check_stages(listed(stage(["fea"], "Run it", far)), apart, "plate")
    assert not refused.ok and "carries 10 quotes; a stage carries 8 at most" in refused.reasons[0]
    unwritten = [*EACH_ALONE[:-1], "what is the strain"]
    assert orchestrator.joined(unwritten, TENSION, []) == unwritten, "a quote not written so is given back, for the checks to refuse"


@needs_test_database
def test_a_list_that_quotes_each_value_alone_is_staged_on_the_first_call(staged, monkeypatch):
    model = scripted(monkeypatch, listed(stage(["layup", "fea"], "Set up the coupon, pull it and answer", EACH_ALONE)))
    client = staged.client
    body = client.post(f"/v1/projects/{project(client, PLATE)}/requests", json={"ask": TENSION}).json()
    assert body["state"] == "staged" and len(model.asked) == 1, body
    assert body["stages"][0]["words"] == [TENSION], "a lone working stage carries the whole sentence (amendment 28)"


@needs_test_database
def test_a_request_is_its_projects_owners_and_a_plate_is_planned_in_one_stage(staged, monkeypatch):
    sentence = "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds"
    from test_planner import GOOD as PLATE_PLAN
    scripted(monkeypatch, listed(stage(["fea"], "Hold the bottom edge, pull the top edge, run and answer", [sentence])), PLATE_PLAN)
    client = staged.client
    pid = project(client, PLATE)
    body = client.post(f"/v1/projects/{pid}/requests", json={"ask": sentence}).json()
    assert (body["state"], body["kind"], len(body["stages"])) == ("staged", "plate", 1)
    moved = client.post(f"/v1/projects/{pid}/requests/{body['id']}/advance").json()
    assert moved["state"] == "waiting" and moved["stages"][0]["plan"]["state"] == "proposed" and moved["stages"][0]["plan"]["ask"] == sentence + "."
    assert set(moved["stages"][0]["step_agents"].values()) <= {"FEA", "Solver", "QA", "Report", "Setup"}
    # the contract the plate's page plays (tests/browser/workspace.spec.ts): the request listed, and its one stage planned and waiting
    ours = {"staged": body, "planned": moved}
    if os.environ.get(WRITE_CONTRACT) == "1":
        PLATE_CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(PLATE_CONTRACT.read_text(encoding="utf-8"))
    for name in ours:
        assert set(kept[name]) == set(ours[name]) and kept[name]["state"] == ours[name]["state"], f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in kept[name]["stages"]] == \
            [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"
    other = project(client, {"wing": capped()}, kind="wing")
    assert client.get(f"/v1/projects/{other}/requests/{body['id']}").status_code == 404, "a request is read under its own project"
    from access_tokens import token
    from anisotropy_api import access
    stranger = {access.HEADER: token(email="someone.else@example.com")}
    assert client.get(f"/v1/projects/{pid}/requests/{body['id']}", headers=stranger).status_code == 404
    assert client.post(f"/v1/projects/{pid}/requests/{body['id']}/advance", headers=stranger).status_code == 404
    assert client.post(f"/v1/projects/{pid}/requests", json={"ask": sentence}, headers=stranger).status_code == 404


@needs_test_database
def test_a_waiting_stage_is_planned_again_with_the_engineers_change_and_the_plan_it_replaced_cannot_be_approved(staged, monkeypatch):
    more = "make it 4 plies instead of 2"
    changed = plan(wing_step("add_plies", more, part="spar_caps", angle="0", count="4", **{"from": "root", "to": "25"}),
                   wing_step("check", "check it with the finite element model"),
                   wing_step("answer", "tell me what governs", question="What governs?"))
    asks_back = {**plan(), "question": "Which part do you mean?"}
    model = scripted(monkeypatch, GOOD, GO, WING_PLAN, asks_back, changed)
    client = staged.client
    pid = project(client, {"wing": capped()}, kind="wing")
    rid = client.post(f"/v1/projects/{pid}/requests", json={"ask": ASK}).json()["id"]
    at = f"/v1/projects/{pid}/requests/{rid}"
    assert client.post(f"{at}/stages/1/change", json={"change": more}).status_code == 409, "a stage not waiting is not changed"
    client.post(f"{at}/advance")
    waiting = client.post(f"{at}/advance").json()
    first = waiting["stages"][1]["plan"]
    assert waiting["state"] == "waiting" and first["state"] == "proposed"
    assert client.post(f"{at}/stages/1/change", json={"change": more}).status_code == 409, "only the stage that waits"
    assert client.post(f"{at}/stages/2/change", json={"change": " "}).status_code == 422 and len(model.asked) == 3, "a change says something"

    # a change the planner asks back on leaves the stage as it was, in the planner's words
    asked = client.post(f"{at}/stages/2/change", json={"change": "more plies there"})
    assert asked.status_code == 422 and asked.json()["detail"] == f"{main_module.CHANGE_NOT_PLANNED} Which part do you mean?"
    same = client.get(at).json()
    assert same["state"] == "waiting" and same["stages"][1]["plan"]["id"] == first["id"] and same["stages"][1]["changes"] == []

    # the change planned: the stage carries the engineer's sentence after its words, and its plan is the new one
    done = client.post(f"{at}/stages/2/change", json={"change": more})
    assert done.status_code == 200, done.text
    two = done.json()["stages"][1]
    assert done.json()["state"] == "waiting" and two["state"] == "waiting"
    assert two["words"] == [CHANGE, "check it with the finite element model", "tell me what governs", more]
    assert (two["changes"], two["replaced"]) == ([more], [first["id"]])
    assert two["plan"]["id"] != first["id"] and two["plan"]["state"] == "proposed"
    assert two["plan"]["steps"][0]["change"]["count"] == 4
    assert json.loads(model.asked[-1]["messages"][0]["content"])["sentence"].endswith(f"{more}.")
    assert client.get(f"/v1/projects/{pid}").json()["content"]["wing"] == capped(), "nothing changed before the approval"
    run = next(r for r in rows(staged.engine, "runs", rid) if r["endpoint"].endswith("/change") and (r["response"] or {}).get("state") == "waiting")
    assert str(run["parent_id"]) == two["id"] and run["inputs"] == {"request": rid, "stage": 2}, "the change's words stay in the request, not the run"

    # the contract the page's test plays (tests/browser/stage-card.spec.ts): the request waiting, and after the change
    ours = {"waiting": waiting, "changed": done.json()}
    if os.environ.get(WRITE_CONTRACT) == "1":
        CHANGE_CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(CHANGE_CONTRACT.read_text(encoding="utf-8"))
    for name in ours:
        assert set(kept[name]) == set(ours[name]) and kept[name]["state"] == ours[name]["state"], f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["state"], s["words"], s["changes"], s["step_agents"]) for s in kept[name]["stages"]] == \
            [(set(s), s["state"], s["words"], s["changes"], s["step_agents"]) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"

    # the plan that was replaced can no longer be approved; the stage's own plan can
    old = client.post(f"/v1/projects/{pid}/plans/{first['id']}/approve", json={"base": first["base"]})
    assert old.status_code == 409 and old.json()["detail"] == main_module.PLAN_REPLACED
    new = client.post(f"/v1/projects/{pid}/plans/{two['plan']['id']}/approve", json={"base": two["plan"]["base"]})
    assert new.status_code == 200, new.text
    assert client.post(f"{at}/stages/2/change", json={"change": more}).status_code == 409, "an approved stage is not changed"


@needs_test_database
def test_a_repairs_sentence_is_worked_as_stages_on_the_description_the_page_sends_and_the_request_is_the_askers(staged, monkeypatch):
    from test_planner_kinds import REPAIR_ASK, REPAIR_GOOD, repair
    words = ["find the smallest repair that stays elastic at 300 N/mm", "then solve it"]
    model = scripted(monkeypatch, listed(stage(["repair"], "Find the smallest repair that stays elastic, then solve it", words)), REPAIR_GOOD)
    client = staged.client
    at = "/v1/workspace/repair-requests"
    asked = client.post(at, json={"ask": REPAIR_ASK, "repair": repair()})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    rid = body["id"]
    assert (body["state"], body["kind"], body["project"], len(body["stages"])) == ("staged", "repair", None, 1)
    assert [a["name"] for a in json.loads(model.asked[0]["messages"][0]["content"])["agents"]] == ["repair"]
    assert set(json.loads(model.asked[0]["messages"][0]["content"])) == {"sentence", "project", "most_stages", "agents", "tools_of_any_working_stage"}, \
        "nothing of the repair is shown to list the stages"

    # the stage is planned on the description sent with the step, as a repair's plan, under the request's trace
    moved = client.post(f"{at}/{rid}/advance", json={"repair": repair()})
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert moved.json()["state"] == "waiting" and one["plan"]["state"] == "proposed" and one["plan"]["kind"] == "repair"
    assert one["plan"]["base"] == kinds.repair_digest(repair()) and set(one["step_agents"].values()) == {"Repair"}
    [plan_row] = rows(staged.engine, "agent_plans", rid)
    assert (str(plan_row["id"]), str(plan_row["parent_id"]), plan_row["project_id"]) == (one["plan"]["id"], one["id"], None)
    assert client.get(f"{at}/{rid}").json()["stages"][0]["plan"]["id"] == one["plan"]["id"]
    # the contract the repair's page plays (tests/browser/stage-card.spec.ts): the request listed, and its one stage planned and waiting
    ours = {"staged": body, "planned": moved.json()}
    if os.environ.get(WRITE_CONTRACT) == "1":
        REPAIR_CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(REPAIR_CONTRACT.read_text(encoding="utf-8"))
    for name in ours:
        assert set(kept[name]) == set(ours[name]) and (kept[name]["state"], kept[name]["project"]) == (ours[name]["state"], None), f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in kept[name]["stages"]] == \
            [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"

    # a description the engine cannot read is refused in its words, and another person has no such request
    assert client.post(f"{at}/{rid}/advance", json={"repair": {"title": "x", "kind": "flush"}}).status_code == 422
    from access_tokens import token
    from anisotropy_api import access
    stranger = {access.HEADER: token(email="someone.else@example.com")}
    assert client.get(f"{at}/{rid}", headers=stranger).status_code == 404
    assert client.post(f"{at}/{rid}/advance", json={"repair": repair()}, headers=stranger).status_code == 404
    assert client.post(f"{at}/{rid}/stages/1/change", json={"repair": repair(), "change": "then solve it"}, headers=stranger).status_code == 404


@needs_test_database
def test_a_repairs_routes_do_not_exist_with_the_switch_off(kinds_api):  # noqa: F811
    from test_planner_kinds import REPAIR_ASK, repair
    client = kinds_api.client
    at = "/v1/workspace/repair-requests"
    for answered in (client.post(at, json={"ask": REPAIR_ASK, "repair": repair()}), client.get(f"{at}/{uuid.uuid4()}"),
                     client.post(f"{at}/{uuid.uuid4()}/advance", json={"repair": repair()})):
        assert answered.status_code == 404 and answered.json() == {"detail": "Not Found"}


# ------------------------------------------------------------------------------------------- a part's request (amendment 11)

@needs_test_database
def test_a_number_the_statement_writes_and_no_stage_or_step_holds_is_listed_beside_the_request_and_a_size_of_the_part_is_the_parts(parts_api, monkeypatch):  # noqa: F811
    """ADR-0206 amendment 3: found by code from the quotes, and nothing is refused or changed on it."""
    from part_check import empty, part_map
    from test_part_planner import WING_ASK, WING_PLAN
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    words = [step["quote"] for step in WING_PLAN["steps"]]
    said = f"{WING_ASK} The wing is 2000 mm long. The tip is also under 37.5 kN."
    # (a list whose stages leave a quantity out is asked again, ADR-0191 amendment 16: the stage carries the second load, and its plan
    # takes no step from it and lists it nowhere)
    scripted(monkeypatch, listed(stage(["layup", "fea"], "Lay up every wall, hold the root, load the lower skin and solve",
                                       [*words, "The tip is also under 37.5 kN"])), WING_PLAN)
    client = parts_api.client
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    asked = client.post("/v1/part-requests", json={"ask": said, **held})
    assert asked.status_code == 200, asked.text
    assert asked.json()["not_placed"] == [], "the stage still to be planned carries the second load; the 2000 mm is the part's own length"
    moved = client.post(f"/v1/part-requests/{asked.json()['id']}/advance", json=held)
    assert moved.status_code == 200 and moved.json()["stages"][0]["plan"]["state"] == "proposed", moved.text
    assert moved.json()["not_placed"] == ["37.5 kN"]
    read = client.get(f"/v1/part-requests/{asked.json()['id']}").json()
    assert read["not_placed"] is None, "read without the part's map, it is not counted"


def test_a_parts_sentence_is_worked_as_stages_on_the_map_and_setup_the_page_sends_and_the_request_is_the_askers(parts_api, monkeypatch):  # noqa: F811
    from part_check import empty, part_map
    from test_part_planner import WING_ASK, WING_PLAN
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    words = [step["quote"] for step in WING_PLAN["steps"]]
    model = scripted(monkeypatch, listed(stage(["layup", "fea"], "Lay up every wall, hold the root, load the lower skin and solve", words)), WING_PLAN)
    client = parts_api.client
    at = "/v1/part-requests"
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    asked = client.post(at, json={"ask": WING_ASK, **held})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    rid = body["id"]
    assert (body["state"], body["kind"], body["project"], len(body["stages"])) == ("staged", "part", None, 1)
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert [a["name"] for a in shown["agents"]] == ["composite", "fea", "layup", "repair", "verification"] and shown["project"] == "part"
    assert "Lower skin" not in json.dumps(shown) and "walls" not in shown, "nothing of the part is shown to list the stages"
    [run] = [r for r in rows(parts_api.engine, "runs", rid) if r["endpoint"] == at]
    assert set(run["inputs"]) == {"ask", "bytes", "sha256"}, "the run keeps the size and the digest of the map and the setup, never them"

    # the stage is planned on the map and the setup sent with the step, as a part's plan, under the request's trace
    moved = client.post(f"{at}/{rid}/advance", json=held)
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert moved.json()["state"] == "waiting" and one["plan"]["state"] == "proposed" and one["plan"]["kind"] == "part"
    assert [s["tool"] for s in one["plan"]["steps"]][:3] == ["layup", "hold", "pressure"]
    under = {s["tool"]: one["step_agents"][str(s["n"])] for s in one["plan"]["steps"]}
    assert (under["layup"], under["hold"], under["pressure"], under["solve"]) == ("Layup", "FEA", "FEA", "FEA"), under  # the server's check stays under its role
    [plan_row] = rows(parts_api.engine, "agent_plans", rid)
    assert (str(plan_row["id"]), str(plan_row["parent_id"]), plan_row["project_id"]) == (one["plan"]["id"], one["id"], None)
    assert client.get(f"{at}/{rid}").json()["stages"][0]["plan"]["id"] == one["plan"]["id"]
    # the contract the part's page plays (tests/browser/part.spec.ts): the request listed, and its one stage planned and waiting
    ours = {"staged": body, "planned": moved.json()}
    if os.environ.get(WRITE_CONTRACT) == "1":
        PART_CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(PART_CONTRACT.read_text(encoding="utf-8"))
    for name in ours:
        assert set(kept[name]) == set(ours[name]) and (kept[name]["state"], kept[name]["project"]) == (ours[name]["state"], None), f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in kept[name]["stages"]] == \
            [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"

    assert body["not_placed"] == [] and moved.json()["not_placed"] == [], "every number of the sentence is in a step's quote or waits in the stage"

    # the stage's plan is approved through the part plan's own route, and the request then reads the stage as its plan stands
    approved = client.post(f"/v1/part-plans/{one['plan']['id']}/approve", json={**held, "base": one["plan"]["base"]})
    assert approved.status_code == 200, approved.text
    after = client.post(f"{at}/{rid}/advance", json={"part_map": held["part_map"], "setup": approved.json()["setup"]})
    assert after.status_code == 200 and after.json()["state"] == "waiting", "the solve is the page's to start and report: the stage stays open"

    # a setup the check refuses is refused in its words, a body past the limit is not read, and another person has no such request
    assert client.post(f"{at}/{rid}/stages/1/change", json={**held, "change": ""}).status_code == 422
    from access_tokens import token
    from anisotropy_api import access
    stranger = {access.HEADER: token(email="someone.else@example.com")}
    assert client.get(f"{at}/{rid}", headers=stranger).status_code == 404
    assert client.post(f"{at}/{rid}/advance", json=held, headers=stranger).status_code == 404
    assert client.get(f"/v1/workspace/repair-requests/{rid}").status_code == 404, "a part's request is not read as a repair's"


@needs_test_database
def test_a_sentence_about_the_patch_is_worked_as_a_stage_on_the_damage_the_page_holds_and_so_is_a_change_of_its_plan(parts_api, monkeypatch):  # noqa: F811
    """ADR-0237: the damaged part the page last ran is sent with the request and each step on it, and a value the words change keeps the rest."""
    from part_check import part_map
    from test_damage_form import item
    from test_part_damage_plan import HELD, PANEL, SETUP
    from test_part_planner import plan as part_plan, step
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    ask = "Make it 8 steps, each 6 mm long, and work the patch again"
    more = "use 6 steps"
    model = scripted(monkeypatch, listed(stage(["repair"], "Work the damaged part with 8 steps of 6 mm", ["Make it 8 steps, each 6 mm long"])),
                     part_plan(step("change_damaged", "Make it 8 steps, each 6 mm long", walls=["W1"], changes=[item("steps", "8 steps", "8 steps"), item("step_length", "6 mm", "6 mm long")]), service="repair"),
                     part_plan(step("change_damaged", more, walls=["W1"], changes=[item("steps", "6 steps", "6 steps")]), service="repair"))
    client, at = parts_api.client, "/v1/part-requests"
    held = {"part_map": part_map(PANEL), "setup": SETUP, "damaged": HELD}
    asked = client.post(at, json={"ask": ask, **held})
    assert asked.status_code == 200, asked.text
    [run] = [r for r in rows(parts_api.engine, "runs", asked.json()["id"]) if r["endpoint"] == at]
    assert set(run["inputs"]) == {"ask", "bytes", "sha256"}, "the damage is kept with the plan, not with the run"
    moved = client.post(f"{at}/{asked.json()['id']}/advance", json=held)
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert one["plan"]["state"] == "proposed", one["plan"]
    [damage] = [s for s in one["plan"]["steps"] if s["tool"] == "damage"]
    assert damage["damage"] == {**HELD, "patch": {"steps": 8, "step_length_mm": 6.0}}, "the damage kept, the patch's sizes the ones just stated"
    assert one["step_agents"][str(damage["n"])] == "Repair"
    assert json.loads(model.asked[1]["messages"][0]["content"])["held_part"]["wall"] == "W1", "the planner is shown the damage held"
    changed = client.post(f"{at}/{asked.json()['id']}/stages/1/change", json={**held, "change": more})
    assert changed.status_code == 200, changed.text
    [again] = [s for s in changed.json()["stages"][0]["plan"]["steps"] if s["tool"] == "damage"]
    assert again["damage"]["damage"] == HELD["damage"] and again["damage"]["patch"]["steps"] == 6
    # a damaged part that is none is refused before a model is asked
    broken = client.post(at, json={"ask": ask, **held, "damaged": {"damage": {"wall": "W1"}}})
    assert broken.status_code == 422, broken.text
    assert len(model.asked) == 3


@needs_test_database
def test_a_size_of_the_patch_said_alone_is_a_stage_the_server_knows_and_the_model_that_lists_stages_is_not_asked(parts_api, monkeypatch):  # noqa: F811
    """ADR-0237: that model is not shown the damaged part the page holds, and asked back what the steps of "use 2 steps" are of."""
    from part_check import part_map
    from test_damage_form import item
    from test_part_damage_plan import HELD, PANEL, SETUP
    from test_part_planner import plan as part_plan, step
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    ask, asks_back = "use 2 steps", {"question": "Two steps of what: two load steps in the analysis, or something else on the part?", "stages": []}
    model = scripted(monkeypatch, part_plan(step("change_damaged", ask, walls=["W1"], changes=[item("steps", "2 steps", "2 steps")]), service="repair"), asks_back)
    client, at = parts_api.client, "/v1/part-requests"
    held = {"part_map": part_map(PANEL), "setup": SETUP, "damaged": HELD}
    asked = client.post(at, json={"ask": ask, **held})
    assert asked.status_code == 200 and asked.json()["state"] == "staged" and asked.json()["calls"] == 0, asked.text
    assert [(s["agents"], s["words"], s["approval"]) for s in asked.json()["stages"]] == [(["repair"], [ask], "engineer")]
    moved = client.post(f"{at}/{asked.json()['id']}/advance", json=held)
    assert moved.status_code == 200, moved.text
    [damage] = [s for s in moved.json()["stages"][0]["plan"]["steps"] if s["tool"] == "damage"]
    assert damage["damage"] == {**HELD, "patch": {"steps": 2}} and len(model.asked) == 1
    # with no damaged part on the page the sentence is listed by the model, and its question stands
    alone = client.post(at, json={"ask": ask, "part_map": held["part_map"], "setup": SETUP})
    assert alone.json()["state"] == "question" and len(model.asked) == 2, alone.text


def test_the_lister_is_told_that_the_part_has_a_worked_damage_and_nothing_else_of_it():
    """ADR-0237 amendment 9: that there is one, and whether it has a patch; never its size, its place, its wall or a name of the file."""
    from test_part_damage_plan import HELD
    ask = "make the damage 30 mm across"
    plain = orchestrator.stages_view(ask, "part")
    for damaged, patched in ((HELD, True), ({**HELD, "repaired": False}, False), ({"damage": HELD["damage"]}, True)):
        view = orchestrator.stages_view(ask, "part", damaged=damaged)
        assert view == {**plain, "part_is_damaged": {"rule": orchestrator.DAMAGED_RULE, "with_a_patch": patched}}
    assert not any(ch.isdigit() for ch in orchestrator.DAMAGED_RULE)
    assert "part_is_damaged" not in plain and "part_is_damaged" not in orchestrator.stages_view(ask, "part", part_held=False, damaged=HELD)


def test_a_stage_is_given_agents_again_only_for_words_its_own_have_no_tool_for():
    """ADR-0237 amendment 9: the agents it had stay, those added are named to its planner, and any other new list leaves it as it was."""
    ask = "The damage is 30 mm across now. Add two more 45 degree plies, one on each face."
    adds = "Add two more 45 degree plies, one on each face."
    refused = {"state": "refused", "unread": [{"quote": adds, "reason": "not_offered"}, {"quote": "now", "reason": "no_value"}]}
    assert orchestrator.left_undone(refused) == [adds]
    assert orchestrator.left_undone({**refused, "state": "proposed"}) == [] == orchestrator.left_undone({"state": "refused", "unread": []})

    def again(answer, left=(adds,), **more) -> tuple[bool, dict, Scripted]:
        model = Scripted(answer)
        held = {**orchestrator.one_stage(["repair"], "Change the damage", ask, "part").stages[0], **more}
        orchestrator.plan_again(held, [], "the plan would run the setup as it stands")
        return orchestrator.agents_again(ClaudeAssistant("claude-opus-5-5", client=model), held, list(left), "part", [], damaged={"repaired": True}), held, model

    done, held, model = again(listed(stage(["layup"], "Add the plies and work the damaged part", [ask])))
    assert done and (held["agents"], held["agents_before"], held["shown"]) == (["layup", "repair"], ["repair"], ["Layup", "Repair"])
    assert held["given_back"]["reasons"][-1].endswith("layup") and held["words"] == [ask]
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert adds in shown["refused"]["reasons"][0] and shown["part_is_damaged"]["with_a_patch"] is True
    for answer in (listed(stage(["repair"], "Work the damaged part", [ask])), listed(question="Which plies?"), listed(stage(["nobody"], "Work it", [ask])),
                   listed(stage(["layup"], "Add the plies", [adds]), stage(["repair"], "Work the damage", ["The damage is 30 mm across now."], True))):
        done, held, model = again(answer)
        assert not done and held["agents"] == ["repair"] and "agents_before" not in held and len(model.asked) == 1
    for spent in (again(listed(), left=()), again(listed(), agents_before=["fea"])):
        assert not spent[0] and spent[2].asked == [], "nothing left undone, or picked again once already: no call"


@needs_test_database
def test_a_stage_whose_agents_cannot_change_the_supports_is_given_the_agent_that_can_and_planned_once_more(parts_api, monkeypatch):  # noqa: F811
    """ADR-0237 amendment 9: the plan of the damage's agent alone is refused, since it has no tool for the supports; the agents are picked again."""
    from part_check import part_map
    from test_part_damage_plan import HELD, PANEL, SETUP
    from test_part_planner import plan as part_plan, step
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True, agents_plan=True))
    adds, works = "Clamp the edge at y = 0 mm too.", "Work the damaged panel and its patch again."
    ask = f"{adds} {works}"
    damage = step("change_damaged", works, walls=["W1"], changes=[])
    alone = part_plan(damage, service="repair", unread=[{"quote": adds, "reason": "not_offered"}])
    both = part_plan(step("hold", adds, edges=["end-y-low"], holds="clamped"), damage, service="repair")
    first = listed(stage(["repair"], "Work the damaged part again", [ask]))
    held = {"part_map": part_map(PANEL), "setup": SETUP, "damaged": HELD}
    client, at = parts_api.client, "/v1/part-requests"

    model = scripted(monkeypatch, first, alone, alone, listed(stage(["fea", "repair"], "Clamp the edge and work the damaged part again", [ask])), both)
    asked = client.post(at, json={"ask": ask, **held})
    assert asked.status_code == 200 and asked.json()["stages"][0]["agents"] == ["repair"], asked.text
    moved = client.post(f"{at}/{asked.json()['id']}/advance", json=held)
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert one["plan"]["state"] == "proposed", one["plan"]
    assert [s["tool"] for s in one["plan"]["steps"]] == ["hold", "check", "damage"] and one["agents"] == ["fea", "repair"]
    assert moved.json()["calls"] == 5 and len(one["again"]) == 1
    assert one["plan"]["steps"][-1]["damage"] == HELD, "the damage and its patch are kept"
    # not picked otherwise: planned once more by its own agent, as before, and stopped with nothing changed
    model = scripted(monkeypatch, first, alone, alone, first, alone, alone)
    asked = client.post(at, json={"ask": ask, **held})
    moved = client.post(f"{at}/{asked.json()['id']}/advance", json=held)
    assert moved.json()["state"] == "stopped" and adds in moved.json()["reason"] and len(model.asked) == 6
    # at the cost cap after the refused plan, the agents are not picked again
    monkeypatch.setattr(orchestrator, "MAX_CALLS", 3)
    model = scripted(monkeypatch, first, alone, alone)
    asked = client.post(at, json={"ask": ask, **held})
    moved = client.post(f"{at}/{asked.json()['id']}/advance", json=held)
    assert moved.json()["state"] == "capped" and len(model.asked) == 3, moved.text


@needs_test_database
def test_which_hole_is_asked_once_with_no_model_and_the_answer_is_listed_with_the_sentence(parts_api, monkeypatch):  # noqa: F811
    from part_check import part_map
    from test_part_damage_plan import HELD, PANEL, SETUP
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    ask, answer = "the hole is 30 mm across now", "the one in between"
    model = scripted(monkeypatch, listed(stage(["repair"], "Work the damage at its new size", [f"{ask}. {answer}"])))
    client, at, held = parts_api.client, "/v1/part-requests", {"part_map": part_map(PANEL), "setup": SETUP, "damaged": HELD}
    asked = client.post(at, json={"ask": ask, **held}).json()
    assert asked["state"] == "question" and asked["question"].startswith("Which hole is it: the damage, 24 mm across") and asked["calls"] == 0 == len(model.asked)
    answered = client.post(at, json={"ask": f"{ask}. {answer}", **held}).json()
    assert answered["state"] == "staged" and answered["stages"][0]["agents"] == ["repair"], answered
    assert json.loads(model.asked[0]["messages"][0]["content"])["part_is_damaged"]["with_a_patch"] is True


@needs_test_database
def test_a_parts_request_asked_on_a_kept_model_goes_with_it_and_is_deleted_with_it_its_plans_too(parts_api, monkeypatch, tmp_path):  # noqa: F811
    from anisotropy_api.storage import FolderStore
    from part_check import empty, part_map
    from test_part_planner import WING_ASK, WING_PLAN
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    monkeypatch.setattr(app.state.uploads, "store", FolderStore(tmp_path / "kept"))
    words = [step["quote"] for step in WING_PLAN["steps"]]
    stages = listed(stage(["layup", "fea"], "Lay up every wall, hold the root, load the lower skin and solve", words))
    scripted(monkeypatch, stages, WING_PLAN, stages)
    client = parts_api.client
    at = "/v1/part-requests"
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    content = {"model": {"schema": "anisotropy.model.v1", **held, "sources": {}, "drawn": None}}
    model, coupon = str(uuid.uuid4()), str(uuid.uuid4())
    assert client.put(f"/v1/projects/{model}", json={"kind": "model", "name": "wing.step", "content": content}).status_code == 201
    assert client.put(f"/v1/projects/{coupon}", json={"kind": "fea", "name": "a coupon", "content": {"form": {}}}).status_code == 201

    # a project that is not a model, or not the asker's, takes no part's request: nothing is listed and no model is asked
    assert client.post(at, json={"ask": WING_ASK, **held, "project": coupon}).status_code == 422
    assert client.post(at, json={"ask": WING_ASK, **held, "project": str(uuid.uuid4())}).status_code == 404

    asked = client.post(at, json={"ask": WING_ASK, **held, "project": model})
    assert asked.status_code == 200, asked.text
    rid = asked.json()["id"]
    assert (asked.json()["project"], asked.json()["kind"]) == (model, "part")
    moved = client.post(f"{at}/{rid}/advance", json=held)  # read, advanced and planned as a part's request with no model is
    assert moved.status_code == 200 and moved.json()["stages"][0]["plan"]["state"] == "proposed", moved.text
    plan = moved.json()["stages"][0]["plan"]["id"]
    assert client.get(f"{at}/{rid}").json()["project"] == model
    assert [str(r["id"]) for r in rows(parts_api.engine, "agent_plans", rid)] == [plan]
    assert client.get(f"/v1/projects/{model}/requests/{rid}").status_code == 404, "a part's request is not read as a kept project's"
    other = client.post(at, json={"ask": WING_ASK, **held})  # one asked on no model stays when the model goes
    assert other.status_code == 200 and other.json()["project"] is None

    assert client.delete(f"/v1/projects/{model}").status_code == 204
    assert client.get(f"{at}/{rid}").status_code == 404
    assert rows(parts_api.engine, "agent_plans", rid) == []
    with parts_api.engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM agent_requests WHERE id = :id"), {"id": rid}).scalar() == 0
    assert client.get(f"/v1/part-plans/{plan}").status_code == 404
    assert client.get(f"{at}/{other.json()['id']}").status_code == 200


@needs_test_database
def test_with_the_setting_on_a_parts_stage_is_planned_by_its_agents_alone_and_without_it_by_the_planner_whole(parts_api, monkeypatch):  # noqa: F811
    """ADR-0206 amendment 11."""
    from anisotropy_api import part_planner, specialists
    from part_check import empty, part_map
    from test_part_planner import WING_ASK, WING_PLAN
    words = [step["quote"] for step in WING_PLAN["steps"]]
    stages = listed(stage(["layup", "fea"], "Lay up every wall, hold the root, load the lower skin and solve", words))
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    at = "/v1/part-requests"
    client = parts_api.client
    alone = specialists.staged("part", ["layup", "fea"])
    assert alone.instructions != part_planner.SPECIALIST.instructions

    def system_of(asked: dict) -> str:
        system = asked["system"]
        return system if isinstance(system, str) else " ".join(block["text"] for block in system)

    for on, spec in ((False, part_planner.SPECIALIST), (True, alone)):
        monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True, agents_plan=on))
        model = scripted(monkeypatch, stages, WING_PLAN)
        rid = client.post(at, json={"ask": WING_ASK, **held}).json()["id"]
        moved = client.post(f"{at}/{rid}/advance", json=held)
        assert moved.status_code == 200 and moved.json()["stages"][0]["plan"]["state"] == "proposed", moved.text
        asked = model.asked[1]
        assert spec.instructions in system_of(asked), f"agents_plan={on}"
        enum = asked["output_config"]["format"]["schema"]["properties"]["steps"]["items"]["properties"]["tool"]["enum"]
        assert ("repair" in enum) is (not on)
        [row] = rows(parts_api.engine, "agent_plans", rid)
        assert (row["planner"], row["planner_version"]) == ("part", part_planner.SPECIALIST.version)
        assert sorted(row["agents"]) == (["fea", "layup"] if on else ["composite", "fea", "layup", "repair"]), "the agents whose words were placed"


@needs_test_database
def test_a_plate_starts_on_the_one_model_only_where_the_deployment_says_on_and_stages_are_worked(staged, monkeypatch):
    from anisotropy_api.settings import PLATES_ON_MODEL_VARIABLE
    base = {"ANISOTROPY_RUN_RECORDS": "on", "DATABASE_URL": "postgresql://u:p@localhost/x"}
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on"}).plates_on_model is False
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on", PLATES_ON_MODEL_VARIABLE: " On "}).plates_on_model is True
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({**base, ORCHESTRATOR_VARIABLE: "on", PLATES_ON_MODEL_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match=f"set {ORCHESTRATOR_VARIABLE}=on"):
        load_settings({**base, PLATES_ON_MODEL_VARIABLE: "on"})
    scripted(monkeypatch, GOOD)  # a model reads, so stages are worked
    client = staged.client
    assert client.get("/v1/workspace/assistant").json() | {"model": None} == {
        "proposes": True, "provider": "anthropic", "model": None, "checked": True, "stages": True, "plates_on_model": False, "start_on_model": False, "readings": True, "repair_readings": False}
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, plates_on_model=True))
    assert client.get("/v1/workspace/assistant").json()["plates_on_model"] is True
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=False))
    assert client.get("/v1/workspace/assistant").json()["plates_on_model"] is False, "no stages, no start on the one model"


@needs_test_database
def test_a_statement_that_names_no_section_starts_on_the_one_model_only_where_the_deployment_says_on_and_stages_are_worked(staged, monkeypatch):
    from anisotropy_api.settings import START_ON_MODEL_VARIABLE
    base = {"ANISOTROPY_RUN_RECORDS": "on", "DATABASE_URL": "postgresql://u:p@localhost/x"}
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on"}).start_on_model is False
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on", START_ON_MODEL_VARIABLE: "off"}).start_on_model is False
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on", START_ON_MODEL_VARIABLE: " On "}).start_on_model is True
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({**base, ORCHESTRATOR_VARIABLE: "on", START_ON_MODEL_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match=f"set {ORCHESTRATOR_VARIABLE}=on"):
        load_settings({**base, START_ON_MODEL_VARIABLE: "on"})
    scripted(monkeypatch, GOOD)  # a model reads, so stages are worked
    client = staged.client
    assert client.get("/v1/workspace/assistant").json()["start_on_model"] is False
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, start_on_model=True))
    assert client.get("/v1/workspace/assistant").json()["start_on_model"] is True
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=False))
    assert client.get("/v1/workspace/assistant").json()["start_on_model"] is False, "no stages, the pick stays"


def test_agents_plan_alone_only_where_the_deployment_says_on_and_the_orchestrator_is_on():
    from anisotropy_api.settings import AGENTS_PLAN_VARIABLE
    base = {RECORDING_VARIABLE: "on", DATABASE_VARIABLE: "postgresql://u:p@localhost/db"}
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on"}).agents_plan is False
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on", AGENTS_PLAN_VARIABLE: "off"}).agents_plan is False
    assert load_settings({**base, ORCHESTRATOR_VARIABLE: "on", AGENTS_PLAN_VARIABLE: " On "}).agents_plan is True
    with pytest.raises(RuntimeError, match="must be 'on' or 'off'"):
        load_settings({**base, ORCHESTRATOR_VARIABLE: "on", AGENTS_PLAN_VARIABLE: "yes"})
    with pytest.raises(RuntimeError, match="plans the stages the orchestrator lists"):
        load_settings({**base, AGENTS_PLAN_VARIABLE: "on"})


SHAPE_LINE = "State the panel and its hole so the part can be drawn"
REST_LINE = "Lay it up, hold one end, pull the other and solve"


def test_before_a_part_is_held_the_cad_agent_is_offered_first_and_its_stage_is_first_and_alone():
    from test_part_start import PANEL
    held, before = orchestrator.stages_view(PANEL, "part"), orchestrator.stages_view(PANEL, "part", part_held=False)
    assert [a["name"] for a in before["agents"]] == ["cad", *[a["name"] for a in held["agents"]]]
    cad = before["agents"][0]
    assert [t["name"] for t in cad["tools"]] == ["panel", "hole", "use_design"] and cad["only_reads"] is False and "template" not in cad["does"]
    assert before["no_part_yet"] == orchestrator.NO_PART_YET and "no_part_yet" not in held
    assert {k: v for k, v in before.items() if k not in ("agents", "no_part_yet", "pages_of_their_own")} == {k: v for k, v in held.items() if k != "agents"}
    assert "cad" in orchestrator.stages_schema("part", False)["properties"]["stages"]["items"]["properties"]["agents"]["items"]["enum"]
    assert "cad" not in orchestrator.stages_schema("part")["properties"]["stages"]["items"]["properties"]["agents"]["items"]["enum"]
    with pytest.raises(ValueError, match="only a part"):
        orchestrator.offer("wing", part_held=False)

    shape = stage(["cad"], SHAPE_LINE, ["panel 320 mm long and 48 mm wide", "8 mm diameter hole at its centre"])
    rest = stage(["layup", "fea"], REST_LINE, ["layup [45/0/-45/90]s of IM7/8552", "clamped at one end and pulled with 12 kN at the other"])
    good = orchestrator.check_stages(listed(shape, rest), PANEL, "part", part_held=False)
    assert good.ok and [s["agents"] for s in good.stages] == [["cad"], ["layup", "fea"]], good.reasons  # the drawn part is between them: two stages
    assert orchestrator.is_shape_stage(good.stages[0]) and not orchestrator.is_shape_stage(good.stages[1])
    for bad, why in ((listed(rest), "stage 1 is the cad agent's alone"), (listed(stage(["cad", "fea"], SHAPE_LINE, shape["words"])), "stage 1 is the cad agent's alone"),
                     (listed(shape, rest, {**shape, "from_result": True}), "stage 3 names cad")):
        assert why in " ".join(orchestrator.check_stages(bad, PANEL, "part", part_held=False).reasons)
    # with the part held the cad agent is not on offer, as before
    assert "cad, which is not on offer here" in " ".join(orchestrator.check_stages(listed(shape, rest), PANEL, "part").reasons)


# A made-up test of a specimen, said with no word the start box reads as a coupon test, and a made-up part with a load (amendment 21).
BEND_TEST = ("Glass/epoxy beam sample, 120 mm by 15 mm, [0/90]2s, resting on pins 100 mm apart and pressed in the middle with 250 N: how far "
             "does the centre move?")
OPEN_PAGE = {"stages": [], "question": None, "opens": "coupon"}
# A made-up bonded joint with no part to draw, said with none of the words the start box reads as a joint (amendment 32).
JOINT_ALONE = ("A brass tongue meets a glass/epoxy strip in two ledges of 12 mm, a 0.15 mm film between them: 70 GPa and 24 GPa, the film "
               "600 MPa in shear and good for 25 MPa. At 90 N/mm, how hard is the film worked at each ledge's ends?")


def test_before_a_part_the_lister_is_shown_the_pages_of_their_own_and_may_open_one_with_no_stage_and_no_question():
    from test_part_start import PANEL
    before, held = orchestrator.stages_view(BEND_TEST, "part", part_held=False), orchestrator.stages_view(BEND_TEST, "part")
    assert before["pages_of_their_own"] == {"rule": orchestrator.OPENS_RULE, "pages": [
        {"page": "coupon", "takes": orchestrator.OPENS["coupon"], "runs": setup_tools.coupon_tests()},
        {"page": "joint", "takes": orchestrator.OPENS["joint"], "runs": []}]}
    assert "three-point bending" in setup_tools.coupon_tests(), "the model is told what the coupon page runs, read from its own list"
    assert "pages_of_their_own" not in held and "opens" not in json.dumps(orchestrator.stages_schema("part"))
    assert "pages_of_their_own" not in orchestrator.stages_view(BEND_TEST, "part", sized=True) and "pages_of_their_own" not in orchestrator.stages_view(ASK, "wing")
    schema = orchestrator.stages_schema("part", part_held=False)
    assert "opens" in schema["required"] and schema["properties"]["opens"] == {"anyOf": [{"type": "string", "enum": ["coupon", "joint"]}, {"type": "null"}]}
    assert_within_limits(schema)

    # a bonded joint asked on its own is the joint page's work (amendment 32), in whatever words the joining is said
    joined = orchestrator.check_stages({**OPEN_PAGE, "opens": "joint"}, JOINT_ALONE, "part", part_held=False)
    assert joined.ok and (joined.opens, joined.stages, joined.question) == ("joint", [], None), joined.reasons
    assert orchestrator.opens_of("done", orchestrator.OPENS_REASON["joint"]) == "joint"
    assert not orchestrator.check_stages({**OPEN_PAGE, "opens": "joint"}, JOINT_ALONE, "part").ok, "never once a part is held"

    for plain_lines in (False, True):  # the second read of a list (amendment 19) holds it to the same
        kept = orchestrator.check_stages(OPEN_PAGE, BEND_TEST, "part", part_held=False, plain_lines=plain_lines)
        assert kept.ok and (kept.opens, kept.stages, kept.question) == ("coupon", [], None), kept.reasons
        # a sentence full of sizes is no reason to refuse it: the page takes the whole sentence (amendment 16 counts stages' words)
        assert orchestrator.check_carried(kept, BEND_TEST).ok
        shape = stage(["cad"], "State the beam", ["120 mm by 15 mm"])
        for raw, why in (({**OPEN_PAGE, "stages": [shape]}, "it does one of the three"), ({**OPEN_PAGE, "question": "Which span?"}, "it does one of the three"),
                         ({**OPEN_PAGE, "opens": "wing"}, "opens names 'wing', which is not a page on offer here"), ({**OPEN_PAGE, "opens": ""}, "opens names no page")):
            refused = orchestrator.check_stages(raw, BEND_TEST, "part", part_held=False, plain_lines=plain_lines)
            assert not refused.ok and refused.opens is None and refused.stages == [] and why in " ".join(refused.reasons)
    # with a part held no page is on offer: the part is worked on, whatever is said of it
    assert "not a page on offer here" in " ".join(orchestrator.check_stages(OPEN_PAGE, BEND_TEST, "part").reasons)
    # and a list with opens null is read as ever
    shape = stage(["cad"], SHAPE_LINE, ["panel 320 mm long and 48 mm wide", "8 mm diameter hole at its centre"])
    assert orchestrator.check_stages({**listed(shape), "opens": None}, PANEL, "part", part_held=False).ok


PAST_FIRST = ("Pull a glass/epoxy coupon 180 mm by 25 mm, [0/45/90/-45]s of 0.15 mm plies, by moving one clamped end 4 mm, and follow the damage "
              "progressively to the peak load.")


def test_a_coupon_followed_past_its_first_ply_failure_is_not_sent_back_to_the_coupon_page_which_stops_there():
    """Amendment 35: the start box sends such a sentence to the part, so the page's own work does not take it back."""
    for asks in (PAST_FIRST, "A 7 in by 1 in tension coupon, fracture energies 480 lbf/in for the fibre and 1.6 lbf/in for the matrix, pulled 0.1 in",
                 "Tensile specimen, 200 x 20 mm: plot load against displacement up to the peak"):
        refused = orchestrator.check_stages(OPEN_PAGE, asks, "part", part_held=False)
        assert not refused.ok and refused.opens is None and "stops at the first ply failure" in " ".join(refused.reasons), asks
    for asks in (BEND_TEST, "Three-point bending of a 120 x 15 mm beam: load against deflection to failure", "Tension test of a 250 x 25 mm coupon at 30 kN"):
        assert orchestrator.check_stages(OPEN_PAGE, asks, "part", part_held=False).opens == "coupon", asks
    assert "is a part worked here" in orchestrator.OPENS["coupon"]


def test_a_sentence_that_opens_a_page_ends_done_with_that_page_and_its_reason_and_a_mixed_answer_is_asked_once_more(monkeypatch):
    shape = stage(["cad"], "State the beam", ["120 mm by 15 mm"])
    model = Scripted({**OPEN_PAGE, "stages": [shape]}, OPEN_PAGE)
    billed: list = []
    made = orchestrator.make_stages(ClaudeAssistant("claude-opus-5-5", client=model), BEND_TEST, "part", billed, part_held=False)
    assert (made.state, made.opens, made.stages, made.question, made.reason) == ("done", "coupon", [], None, orchestrator.OPENS_REASON["coupon"])
    assert len(billed) == 2 and "it does one of the three" in json.dumps(json.loads(model.asked[1]["messages"][0]["content"])["refused"])
    assert orchestrator.opens_of("done", made.reason) == "coupon"
    assert orchestrator.opens_of("stopped", made.reason) is None and orchestrator.opens_of("done", None) is None and orchestrator.opens_of("done", "why") is None
    assert "done" in orchestrator.ENDED and "done" not in trace_spans.FAILED_STATES, "a request that opens a page ends well: no trace marks it failed"


@needs_test_database
def test_a_statement_that_is_a_coupon_test_is_answered_done_with_the_coupon_page_and_read_so_after(parts_api, monkeypatch):  # noqa: F811
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    model = scripted(monkeypatch, OPEN_PAGE)
    client = parts_api.client
    asked = client.post("/v1/part-requests", json={"ask": BEND_TEST})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    assert (body["state"], body["opens"], body["stages"], body["question"], body["reason"]) == ("done", "coupon", [], None, orchestrator.OPENS_REASON["coupon"])
    assert body["calls"] == 1 and len(model.asked) == 1
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert shown["sentence"] == BEND_TEST and shown["pages_of_their_own"]["pages"][0]["page"] == "coupon"
    read = client.get(f"/v1/part-requests/{body['id']}")
    assert read.status_code == 200 and read.json()["opens"] == "coupon" and read.json()["state"] == "done"
    assert len(model.asked) == 1, "nothing more is asked of the model"
    # the contract the part's page plays (tests/browser/part-start.spec.ts): the request answered with the page it opens
    if os.environ.get(WRITE_CONTRACT) == "1":
        OPENS_CONTRACT.write_text(json.dumps({"opened": body}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(OPENS_CONTRACT.read_text(encoding="utf-8"))["opened"]
    assert set(kept) == set(body) and (kept["state"], kept["opens"], kept["ask"]) == ("done", "coupon", BEND_TEST), f"run with {WRITE_CONTRACT}=1"


RIB = "Create a composite UAV wing rib with a 450 mm chord, three holes and interfaces for two spars."
RIB_FOUND = [{"design": "flat-wing-rib", "name": "Flat wing rib", "kind": "plate", "words": "A flat rib of a wing: one web cut to the "
              "wing's airfoil, with round holes for two tube spars.", "why": ["The words name it: \"wing rib\"."], "score": 0.83,
              "yours": False, "named": "wing rib", "sizes": [{"name": "chord_mm", "role": "the chord", "value": 450.0, "unit": "mm"}]}]


def test_before_a_part_is_held_the_library_designs_close_to_the_sentence_are_shown_by_name_with_the_rule_that_the_cad_stage_draws_one():
    """ADR-0215 amendment 3: told only of a flat panel and its holes, the list asked a wing rib's "depth"; shown the designs, a size
    the sentence leaves out is proposed by the design, not asked. Their sizes are the cad agent's own stage's, never this view's."""
    before = orchestrator.stages_view(RIB, "part", part_held=False, designs=RIB_FOUND)
    assert before["library_designs"] == {"rule": orchestrator.LIBRARY_DESIGNS_RULE,
                                         "designs": [{"name": "Flat wing rib", "is": RIB_FOUND[0]["words"]}]}
    assert "450.0" not in json.dumps(before["library_designs"]) and "chord_mm" not in json.dumps(before["library_designs"])
    assert "no reason to ask" in orchestrator.LIBRARY_DESIGNS_RULE and "cad agent's stage" in orchestrator.LIBRARY_DESIGNS_RULE
    # none found, or a part held (its designs are the sized part's, amendment 3 changes nothing there): no such key, the view as before
    assert orchestrator.stages_view(RIB, "part", part_held=False, designs=[]) == orchestrator.stages_view(RIB, "part", part_held=False)
    assert orchestrator.stages_view(RIB, "part", designs=RIB_FOUND) == orchestrator.stages_view(RIB, "part")
    assert "library_designs" not in orchestrator.stages_view(RIB, "part", part_held=False)


@needs_test_database
def test_a_statement_with_no_part_shows_the_list_the_library_designs_its_words_find_and_a_held_part_does_not_look(parts_api, monkeypatch):  # noqa: F811
    """ADR-0215 amendment 3: the requests route finds the designs as the cad agent's stage does (`_designs_for`) and the model that
    lists the stages is shown them by name; with a part held nothing is looked up."""
    from part_check import empty, part_map
    from test_part_planner import WING_ASK, WING_PLAN
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    looked: list[str] = []

    def designs_for(request, actor, statement):
        looked.append(statement)
        return RIB_FOUND, {"flat-wing-rib": {}}

    monkeypatch.setattr("anisotropy_api.main._designs_for", designs_for)
    model = scripted(monkeypatch, listed(stage(["cad"], "Draw the library's flat wing rib with a 450 mm chord and three holes",
                                               ["450 mm chord", "three holes and interfaces for two spars"])))
    asked = parts_api.client.post("/v1/part-requests", json={"ask": RIB})
    assert asked.status_code == 200, asked.text
    assert (asked.json()["state"], [s["agents"] for s in asked.json()["stages"]]) == ("staged", [["cad"]])
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert looked == [RIB] and shown["library_designs"]["designs"] == [{"name": "Flat wing rib", "is": RIB_FOUND[0]["words"]}]

    looked.clear()
    words = [step["quote"] for step in WING_PLAN["steps"]]
    model = scripted(monkeypatch, listed(stage(["layup", "fea"], "Lay up every wall, hold the root, load the lower skin and solve", words)))
    held = parts_api.client.post("/v1/part-requests", json={"ask": WING_ASK, "part_map": part_map("product-wing"), "setup": empty()})
    assert held.status_code == 200, held.text
    assert looked == [] and "library_designs" not in json.loads(model.asked[0]["messages"][0]["content"])


@needs_test_database
def test_a_statement_with_no_part_is_staged_with_the_shape_first_drawn_on_the_engineers_word_and_then_worked_on_the_drawn_part(parts_api, monkeypatch, tmp_path):  # noqa: F811
    from anisotropy_api.schemas import PartDrawingResponse
    from anisotropy_api.storage import FolderStore
    from part_check import empty, part_map
    from test_part_planner import WING_ASK, WING_PLAN
    from test_part_start import PANEL, PANEL_GOOD
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    monkeypatch.setattr("anisotropy_api.main._part_drawer", lambda request: (lambda description: None))
    monkeypatch.setattr(app.state.uploads, "store", FolderStore(tmp_path / "kept"))
    drawn: list[dict] = []

    def draw(actor, request, response, problem):
        drawn.append(problem.description)
        return PartDrawingResponse(run_id=None, state="drawn", description=problem.description, file_base64="SVNP", bytes=3, sha256="0" * 64,
                                   map=part_map("product-wing"), drawing=None, seconds=0.1)

    monkeypatch.setattr("anisotropy_api.main.draw_a_part", draw)
    # the statement states the shape and, in the words the part's planner is scripted for, the rest
    # (without the panel's own ply thickness, which no step of the wing's plan takes: a plan that leaves one out stops, ADR-0171 am. 36)
    ask = f"{PANEL.replace(' plies 0.125 mm thick', '')} {WING_ASK}"
    shape = stage(["cad"], SHAPE_LINE, ["panel 320 mm long and 48 mm wide", "8 mm diameter hole at its centre"])
    # (every quantity of the statement stands in a stage, amendment 16: the shape's own layup and load go with the work on the part)
    rest = stage(["layup", "fea"], "Lay up every wall, hold the root, load the lower skin and solve",
                 [*(step["quote"] for step in WING_PLAN["steps"]), "layup [45/0/-45/90]s of IM7/8552", "pulled with 12 kN at the other"])
    model = scripted(monkeypatch, listed(shape, rest), PANEL_GOOD, WING_PLAN)
    client = parts_api.client
    at = "/v1/part-requests"

    asked = client.post(at, json={"ask": ask})
    assert asked.status_code == 200, asked.text
    rid, body = asked.json()["id"], asked.json()
    assert (body["state"], [s["agents"] for s in body["stages"]], body["not_placed"]) == ("staged", [["cad"], ["layup", "fea"]], None)
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert shown["agents"][0]["name"] == "cad" and shown["no_part_yet"] == orchestrator.NO_PART_YET
    assert client.post(at, json={"ask": ask, "part_map": part_map("product-wing")}).status_code == 422, "a map and a setup come together"
    assert client.post(at, json={"ask": ask, "project": str(uuid.uuid4())}).status_code == 422, "a kept model has its part"

    # the shape's stage is planned with no part, from the whole statement, as a draft with no step that carries the statement on
    moved = client.post(f"{at}/{rid}/advance", json={})
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert (moved.json()["state"], one["state"], one["plan"]["kind"], one["plan"]["state"]) == ("waiting", "waiting", "draft", "proposed")
    assert [s["tool"] for s in one["plan"]["steps"]] == ["panel", "hole"]
    assert set(one["step_agents"].values()) == {"CAD"}
    assert json.loads(model.asked[1]["messages"][0]["content"])["statement"] == ask
    [plan_row] = rows(parts_api.engine, "agent_plans", rid)
    assert (str(plan_row["id"]), str(plan_row["parent_id"]), plan_row["kind"]) == (one["plan"]["id"], one["id"], "draft")
    assert client.post(f"{at}/{rid}/stages/2/draw").status_code == 409, "only the stage that waits is drawn"

    # drawn on the engineer's word: the file and its map answered, the plan ended, and the stage with it at the next step
    answer = client.post(f"{at}/{rid}/stages/1/draw")
    assert answer.status_code == 200 and answer.json()["state"] == "drawn" and answer.json()["map"] == part_map("product-wing"), answer.text
    assert drawn == [one["plan"]["steps"][0]["change"]["description"]]
    assert client.post(f"{at}/{rid}/stages/1/draw").status_code == 409, "a part is drawn once"
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    # the page keeps the drawn part as a model and names it with the next step: the request goes with that model from here on
    kept_as, another, coupon = str(uuid.uuid4()), str(uuid.uuid4()), str(uuid.uuid4())
    content = {"model": {"schema": "anisotropy.model.v1", **held, "sources": {}, "drawn": None}}
    for model_id in (kept_as, another):
        assert client.put(f"/v1/projects/{model_id}", json={"kind": "model", "name": "drawn.step", "content": content}).status_code == 201
    assert client.put(f"/v1/projects/{coupon}", json={"kind": "fea", "name": "a coupon", "content": {"form": {}}}).status_code == 201
    assert client.post(f"{at}/{rid}/advance", json={"project": kept_as}).status_code == 422, "a kept model has its part"
    assert client.post(f"{at}/{rid}/advance", json={**held, "project": coupon}).status_code == 422
    assert client.post(f"{at}/{rid}/advance", json={**held, "project": str(uuid.uuid4())}).status_code == 404
    assert client.get(f"{at}/{rid}").json()["project"] is None
    after = client.post(f"{at}/{rid}/advance", json={**held, "project": kept_as})
    assert after.status_code == 200 and after.json()["project"] == kept_as, after.text
    assert client.post(f"{at}/{rid}/advance", json={**held, "project": another}).status_code == 409, "a request goes with one model"
    assert [s["state"] for s in after.json()["stages"]] == ["done", "planned"] and after.json()["stages"][0]["facts"]["plan"] == "done"

    # the next stage is planned on the drawn part's map, as a part's plan; without the map it is not planned
    assert client.post(f"{at}/{rid}/advance", json={}).status_code == 422
    planned = client.post(f"{at}/{rid}/advance", json=held)
    assert planned.status_code == 200, planned.text
    two = planned.json()["stages"][1]
    assert (two["state"], two["plan"]["kind"], [s["tool"] for s in two["plan"]["steps"]][:3]) == ("waiting", "part", ["layup", "hold", "pressure"])
    assert len(model.asked) == 3, "one call for the stages, one for the shape, one for the part's plan"
    assert planned.json()["project"] == kept_as

    # the contract the part's page plays (tests/browser/part-start.spec.ts): listed, the shape waiting, the shape drawn, the next stage waiting
    ours = {"staged": body, "shape": moved.json(), "drawn": after.json(), "planned": planned.json()}
    if os.environ.get(WRITE_CONTRACT) == "1":
        BEFORE_PART_CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(BEFORE_PART_CONTRACT.read_text(encoding="utf-8"))
    for name in ours:
        assert set(kept[name]) == set(ours[name]) and kept[name]["state"] == ours[name]["state"], f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["agents"], s["state"], s["words"], s["step_agents"], (s["plan"] or {}).get("kind")) for s in kept[name]["stages"]] == \
            [(set(s), s["agents"], s["state"], s["words"], s["step_agents"], (s["plan"] or {}).get("kind")) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"

    # deleted with its model, the shape's plan and the part's plan too
    assert len(rows(parts_api.engine, "agent_plans", rid)) == 2
    assert client.delete(f"/v1/projects/{kept_as}").status_code == 204
    assert client.get(f"{at}/{rid}").status_code == 404 and rows(parts_api.engine, "agent_plans", rid) == []


@needs_test_database
def test_a_parts_routes_do_not_exist_with_the_switch_off(parts_api):  # noqa: F811
    from part_check import empty, part_map
    from test_part_planner import WING_ASK
    client = parts_api.client
    at = "/v1/part-requests"
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    for answered in (client.post(at, json={"ask": WING_ASK, **held}), client.get(f"{at}/{uuid.uuid4()}"),
                     client.post(f"{at}/{uuid.uuid4()}/advance", json=held)):
        assert answered.status_code == 404 and answered.json() == {"detail": "Not Found"}


# ------------------------------------------------------------------------------------------- a joint's request (amendment 11)

@needs_test_database
def test_a_joints_sentence_is_worked_as_stages_on_the_table_the_page_sends_and_the_request_is_the_askers(joints_api, monkeypatch):  # noqa: F811
    from test_joint_planner import GOOD as JOINT_GOOD, WHOLE_ASK, held
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    import re
    words = [w.rstrip(".") for w in re.split(r"(?<=[.?]) (?=[A-Z])", WHOLE_ASK)]  # a quote is at most 400 characters: the sentence in its own sentences
    model = scripted(monkeypatch, listed(stage(["fea"], "Describe the joint as stated and say where the shear stress is highest", words)), JOINT_GOOD)
    client = joints_api.client
    at = "/v1/workspace/joint-requests"
    asked = client.post(at, json={"ask": WHOLE_ASK, "joint": held()})
    assert asked.status_code == 200, asked.text
    body = asked.json()
    rid = body["id"]
    assert (body["state"], body["kind"], body["project"], len(body["stages"])) == ("staged", "joint", None, 1)
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert [a["name"] for a in shown["agents"]] == ["fea"] and "joint" not in {k for k in shown if k != "project"}, "nothing of the joint is shown to list the stages"

    moved = client.post(f"{at}/{rid}/advance", json={"joint": held()})
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert moved.json()["state"] == "waiting" and one["plan"]["state"] == "proposed" and one["plan"]["kind"] == "joint"
    assert [s["tool"] for s in one["plan"]["steps"]] == ["describe", "answer"] and set(one["step_agents"].values()) == {"FEA"}
    [plan_row] = rows(joints_api.engine, "agent_plans", rid)
    assert (str(plan_row["id"]), str(plan_row["parent_id"]), plan_row["project_id"]) == (one["plan"]["id"], one["id"], None)
    # the contract the joint's page plays (tests/browser/joint.spec.ts): the request listed, and its one stage planned and waiting
    ours = {"staged": body, "planned": moved.json()}
    if os.environ.get(WRITE_CONTRACT) == "1":
        JOINT_CONTRACT.write_text(json.dumps(ours, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    kept = json.loads(JOINT_CONTRACT.read_text(encoding="utf-8"))
    for name in ours:
        assert set(kept[name]) == set(ours[name]) and (kept[name]["state"], kept[name]["project"]) == (ours[name]["state"], None), f"{name}: run with {WRITE_CONTRACT}=1"
        assert [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in kept[name]["stages"]] == \
            [(set(s), s["agents"], s["state"], s["words"], s["step_agents"]) for s in ours[name]["stages"]], f"{name}: run with {WRITE_CONTRACT}=1"

    # approved through the joint plan's own route, answered by the page, and the next step closes the stage and the request
    done = client.post(f"/v1/workspace/joint-plans/{one['plan']['id']}/approve", json={"joint": held(), "base": one["plan"]["base"]})
    assert done.status_code == 200, done.text
    left = done.json()["joint"]
    assert client.post(f"{at}/{rid}/advance", json={"joint": left}).json()["state"] == "waiting", "the answer is the page's to give"
    assert client.post(f"/v1/workspace/joint-plans/{one['plan']['id']}/steps/2", json={"state": "done", "note": "at the joint's start"}).status_code == 200
    ended = client.post(f"{at}/{rid}/advance", json={"joint": left})
    assert ended.status_code == 200 and (ended.json()["state"], ended.json()["stages"][0]["state"]) == ("done", "done")

    assert client.post(f"{at}/{rid}/advance", json={"joint": {"units": "mm-MPa"}}).status_code == 422
    from access_tokens import token
    from anisotropy_api import access
    stranger = {access.HEADER: token(email="someone.else@example.com")}
    assert client.get(f"{at}/{rid}", headers=stranger).status_code == 404
    assert client.get(f"/v1/workspace/repair-requests/{rid}").status_code == 404, "a joint's request is not read as a repair's"


@needs_test_database
def test_a_joints_routes_do_not_exist_with_the_switch_off(joints_api):  # noqa: F811
    from test_joint_planner import WHOLE_ASK, held
    client = joints_api.client
    at = "/v1/workspace/joint-requests"
    for answered in (client.post(at, json={"ask": WHOLE_ASK, "joint": held()}), client.get(f"{at}/{uuid.uuid4()}"),
                     client.post(f"{at}/{uuid.uuid4()}/advance", json={"joint": held()})):
        assert answered.status_code == 404 and answered.json() == {"detail": "Not Found"}



@needs_test_database
def test_a_shape_stage_stated_as_a_library_design_is_planned_from_the_librarys_find_and_drawn_from_its_description(parts_api, monkeypatch, tmp_path):  # noqa: F811
    # ADR-0215: the CAD stage's plan is the design at the statement's sizes; its one step is the CAD agent's and holds what is drawn
    from anisotropy_api.schemas import PartDrawingResponse
    from part_check import part_map
    from test_part_start import RIB, RIB_GOOD
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    monkeypatch.setattr("anisotropy_api.main._part_drawer", lambda request: (lambda description: None))
    drawn: list[dict] = []

    def draw(actor, request, response, problem):
        drawn.append(problem.description)
        return PartDrawingResponse(run_id=None, state="drawn", description=problem.description, file_base64="SVNP", bytes=3, sha256="0" * 64,
                                   map=part_map("product-wing"), drawing=None, seconds=0.1)

    monkeypatch.setattr("anisotropy_api.main.draw_a_part", draw)
    shape = stage(["cad"], "Start from the library's wing rib", ["wing rib with a 450 mm chord", "three lightening holes of 1 in diameter"])
    rest = stage(["layup", "fea"], "Lay it up, hold the front spar, load the rear spar", ["8 plies of IM7/8552", "200 N on the rear spar"])
    model = scripted(monkeypatch, listed(shape, rest), RIB_GOOD)
    client, at = parts_api.client, "/v1/part-requests"
    rid = client.post(at, json={"ask": RIB}).json()["id"]
    moved = client.post(f"{at}/{rid}/advance", json={})
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert [s["tool"] for s in one["plan"]["steps"]] == ["use_design"] and set(one["step_agents"].values()) == {"CAD"}
    shown = json.loads(model.asked[1]["messages"][0]["content"])
    assert shown["designs"][0]["design"] == "flat-wing-rib" and "use_design" in shown["tools"]
    change = one["plan"]["steps"][0]["change"]
    assert change["design"]["id"] == "flat-wing-rib" and change["description"]["schema"] == "anisotropy.drawn-part.v2"
    answer = client.post(f"{at}/{rid}/stages/1/draw")
    assert answer.status_code == 200 and answer.json()["state"] == "drawn", answer.text
    assert drawn == [change["description"]]


def test_a_held_part_that_is_a_library_design_is_offered_the_cad_agent_with_the_one_step_that_changes_a_size():
    # ADR-0215: `sized` goes with a part held; without it every view, schema and check is as it was
    from test_part_start import PANEL
    sentence = "Make the chord 500 mm and solve it again."
    held, sized = orchestrator.stages_view(PANEL, "part"), orchestrator.stages_view(PANEL, "part", sized=True)
    # ... and the Optimization agent with the one step that studies a size (ADR-0224 amendment 1), alone and last (test_size_study.py)
    assert [a["name"] for a in sized["agents"]] == ["cad", "optimization", *[a["name"] for a in held["agents"]]]
    assert [t["name"] for t in sized["agents"][0]["tools"]] == ["change_size"] and sized["part_is_a_design"] == orchestrator.PART_IS_A_DESIGN
    assert {k: v for k, v in sized.items() if k not in ("agents", "part_is_a_design")} == {k: v for k, v in held.items() if k != "agents"}
    assert "change_size" not in json.dumps(orchestrator.stages_view(PANEL, "part", part_held=False)), "a part not yet drawn has no size to change"
    assert "cad" in orchestrator.stages_schema("part", sized=True)["properties"]["stages"]["items"]["properties"]["agents"]["items"]["enum"]
    for call in (lambda: orchestrator.offer("part", part_held=False, sized=True), lambda: orchestrator.offer("wing", sized=True),
                 lambda: orchestrator.check_stages({}, sentence, "part", False, True)):
        with pytest.raises(ValueError, match="sized goes with part_held"):
            call()
    cad = stage(["cad"], "Change the chord", ["Make the chord 500 mm"])
    solve = stage(["fea"], "Solve the part again", ["solve it again"])
    good = orchestrator.check_stages(listed(cad, solve), sentence, "part", True, True)
    assert good.ok and [s["agents"] for s in good.stages] == [["cad"], ["fea"]], good.reasons
    assert good.stages[0]["approval"] == "engineer"
    both = orchestrator.check_stages(listed(stage(["cad", "fea"], "Change the chord and solve", ["Make the chord 500 mm"])), sentence, "part", True, True)
    assert both.reasons == ["stage 1 puts cad with other agents: a change of the part's sizes is a stage of its own, and the part is drawn again before the next"]
    assert not orchestrator.check_stages(listed(cad, solve), sentence, "part").ok, "with no design named the cad agent is not on offer"


@needs_test_database
def test_a_sentence_on_a_part_that_is_a_library_design_changes_its_named_sizes_and_the_part_is_drawn_again_with_its_setup(parts_api, monkeypatch):  # noqa: F811
    # ADR-0215: the design comes with the part; the CAD agent's stage is planned on it, and its drawing carries the setup over
    from anisotropy_api import design_library
    from types import SimpleNamespace

    from anisotropy_api.schemas import PartDrawingResponse
    from part_check import empty, part_map
    monkeypatch.setattr(app.state, "settings", dataclasses.replace(app.state.settings, orchestrator=True))
    monkeypatch.setattr("anisotropy_api.main._part_drawer", lambda request: (lambda description: None))
    rib = design_library.design("flat-wing-rib")
    held = {"part_map": part_map("product-wing"), "setup": empty()}
    design = {"id": rib["id"], "sizes": rib["recipe"]["sizes"], "description": rib["recipe"]}
    sentence = "Make the chord 500 mm and solve it again."
    cad = stage(["cad"], "Change the chord", ["Make the chord 500 mm"])
    solve = stage(["fea"], "Solve the part again", ["solve it again"])
    resize = {"steps": [{"tool": "change_size", "args": {"name": "chord_mm", "value": "500", "unit": "mm", "how": "to"}, "quote": "Make the chord 500 mm"}],
              "question": None, "unread": []}
    model = scripted(monkeypatch, listed(cad, solve), resize)
    client, at = parts_api.client, "/v1/part-requests"

    assert client.post(at, json={"ask": sentence, "design": design}).status_code == 422, "a design is of a part held"
    asked = client.post(at, json={"ask": sentence, **held, "design": design})
    assert asked.status_code == 200, asked.text
    rid = asked.json()["id"]
    assert [s["agents"] for s in asked.json()["stages"]] == [["cad"], ["fea"]]
    shown = json.loads(model.asked[0]["messages"][0]["content"])
    assert [t["name"] for t in shown["agents"][0]["tools"]] == ["change_size"] and "part_is_a_design" in shown

    # the stage is planned on the design as the part has it; without the design the part has no named size to change
    assert client.post(f"{at}/{rid}/advance", json=held).status_code == 422
    moved = client.post(f"{at}/{rid}/advance", json={**held, "design": design})
    assert moved.status_code == 200, moved.text
    one = moved.json()["stages"][0]
    assert [s["tool"] for s in one["plan"]["steps"]] == ["change_size"] and one["plan"]["state"] == "proposed"
    seen = json.loads(model.asked[1]["messages"][0]["content"])
    assert seen["part"]["design"] == "flat-wing-rib" and seen["part"]["sizes"][0]["value"] == 450 and list(seen["tools"]) == ["change_size"]
    change = one["plan"]["steps"][0]["change"]
    assert (change["was"], change["becomes"], change["sizes"]) == (450, 500, {"chord_mm": 500}) and change["from"] == rib["recipe"]

    # drawn again on the engineer's word, with the setup the page holds: the tool is sent the description the part was drawn from
    sent: list[dict] = []

    def resized(content):
        sent.append(json.loads(content))
        return SimpleNamespace(state="drawn", seconds=0.2, head={"description": change["description"], "file_base64": "SVNP", "bytes": 3, "sha256": "0" * 64,
                                                                   "map": part_map("product-wing"), "drawing": None, "features": {}, "setup": empty(),
                                                                   "not_found": [{"in": "supports", "id": "S1", "was": "hole H1", "says": "The hole is no longer there."}]})
    monkeypatch.setattr(app.state.live, "resize_part", resized)
    assert client.post(f"{at}/{rid}/stages/1/draw", json={}).status_code == 422, "the setup is carried: it is sent"
    answer = client.post(f"{at}/{rid}/stages/1/draw", json=held)
    assert answer.status_code == 200 and answer.json()["state"] == "drawn", answer.text
    body = answer.json()
    assert sent == [{"description": rib["recipe"], "sizes": {"chord_mm": 500}, "setup": empty()}]
    assert body["design"] == {"id": "flat-wing-rib", "sizes": change["description"]["sizes"]} and body["setup"] == empty()
    assert body["not_found"] == [{"in": "supports", "id": "S1", "was": "hole H1", "says": "The hole is no longer there."}]
    assert client.post(f"{at}/{rid}/stages/1/draw", json=held).status_code == 409, "a part is drawn again once"

    # something set up on a file that is not the design's own drawing is not carried: said, and nothing is drawn
    from anisotropy_api import main
    other = json.loads(json.dumps(part_map("product-wing")))
    other["walls"][0]["centre_mm"][0] += 5
    monkeypatch.setattr(main, "draw_a_part", lambda actor, request, response, problem: PartDrawingResponse(run_id=None, state="drawn", map=other, seconds=0.1))
    busy = {**empty(), "supports": [{"id": "S1"}]}
    refused = main._resize_a_part("browser", SimpleNamespace(app=app, state=SimpleNamespace()), None, change, busy, part_map("product-wing"))
    assert refused.state == "refused" and refused.problem == main.SETUP_NOT_CARRIED and len(sent) == 1
    assert main._same_names(part_map("product-wing"), part_map("product-wing")) and not main._same_names(part_map("product-wing"), other)


def test_a_stage_refused_after_its_tries_says_plainly_that_nothing_changed_and_what_to_do():
    """ADR-0191 amendment 30: the checker's words stay as the cause, after a lead the engineer can act on."""
    said = orchestrator.refused_words("“Six plies of 0.2 mm”: the quote is not words of the sentence.")
    assert said == ("No plan for this stage passed the checks, so nothing was changed. What the check found: “Six plies of 0.2 mm”: "
                    "the quote is not words of the sentence. Say that part again in other words, or set it yourself on the page.")
    assert orchestrator.refused_words(None) == orchestrator.refused_words("  ") == (
        "No plan for this stage passed the checks, so nothing was changed. Say that part again in other words, or set it yourself on the page.")
