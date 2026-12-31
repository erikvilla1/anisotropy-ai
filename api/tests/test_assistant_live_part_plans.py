"""The real-model run's reader of a part's plans (`part_plans` in `scripts/assistant-live.py`, ADR-0121 amendment 12): it plans the
body the part's page sends (`{ask, part_map, setup}`) as `POST /v1/part-plans` does, with the setup's own check run in this process from
its file, in the API's environment with no fea environment, and answers the keys of the route's answer the page reads. A model scripted
as in `test_part_plan_questions.py` answers; on a dry run nothing is sent and the model's request is only counted. Nothing here calls a
model."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from anisotropy_api import part_planner as pp
from anisotropy_api.main import app
from conftest import instructions

from part_check import empty, page_setup, part_map
from test_part_plan_questions import ANSWERS, QUESTIONS
from test_planner import scripted

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("assistant_live", ROOT / "scripts" / "assistant-live.py")
live = importlib.util.module_from_spec(spec)
spec.loader.exec_module(live)
ROUTE_ANSWER = json.loads((ROOT / "tests" / "fixtures" / "planner" / "part-plan-proposed.json").read_text(encoding="utf-8"))
WING_ASK = QUESTIONS[0]["ask"]


def body(question: dict) -> dict:
    """The body the harness builds for a bank question (`modelRequests` in tests/assistant-questions/harness.ts)."""
    return {"ask": question["ask"], "part_map": part_map(question["part"]),
            "setup": page_setup(question["setup"]) if "setup" in question else empty()}


def asked(ask: str) -> dict:
    return next(q for q in QUESTIONS if q["ask"] == ask)


@pytest.fixture
def model(monkeypatch):
    monkeypatch.setattr(app.state, "assistant", None, raising=False)  # the app has not started here: `scripted` sets it
    return lambda *plans: scripted(monkeypatch, *plans)


def test_a_sentence_on_a_part_is_planned_as_the_route_plans_it_in_the_keys_the_page_reads(model):
    scripted_model = model(ANSWERS[WING_ASK])
    sent = body(asked(WING_ASK))
    answer = live.part_plans(app.state.assistant, sent)
    assert set(answer) <= set(ROUTE_ANSWER), "every key the reader answers is a key of the route's answer"
    assert (answer["kind"], answer["state"], answer["question"], answer["reason"]) == ("part", "proposed", None, None)
    assert [s["tool"] for s in answer["steps"]] == [s["tool"] for s in ROUTE_ANSWER["steps"]] == ["layup", "hold", "pressure", "check", "solve"]
    assert answer["done"] == [s["line"] for s in answer["steps"] if s.get("change") is not None]
    assert answer["base"] == pp.part_digest(sent["part_map"], sent["setup"])
    assert len(scripted_model.asked) == 1


def test_the_setup_the_page_holds_goes_into_the_plan(model):
    again = asked("use Tsai-Hill and solve it again")
    model(ANSWERS[again["ask"]], ANSWERS[again["ask"]])
    assert [s["tool"] for s in live.part_plans(app.state.assistant, body(again))["steps"]] == ["criterion", "check", "solve"]
    # the same sentence on the part just read: nothing loads it, so the solve is asked back in the check's words
    on_nothing = live.part_plans(app.state.assistant, {**body(again), "setup": empty()})
    assert on_nothing["state"] == "question" and "not ready to solve" in on_nothing["question"]


def test_the_root_the_shape_leaves_open_is_asked_back_with_no_model(model):
    scripted_model = model()
    answer = live.part_plans(app.state.assistant, body(asked("clamp the root and solve")))
    assert answer["state"] == "question" and answer["question"].startswith("Which end of the span is the root")
    assert scripted_model.asked == []


def test_a_setup_the_check_refuses_is_the_routes_422_not_a_plan(model):
    model()
    refused = {**empty(), "schema": "anisotropy.part-setup.v0"}
    with pytest.raises(RuntimeError, match="would answer 422: This is not a part setup this check reads"):
        live.part_plans(app.state.assistant, {**body(asked(WING_ASK)), "setup": refused})


def test_a_dry_run_counts_a_part_plans_request_and_sends_nothing(tmp_path):
    question = {"id": "part-agent#1", "requests": [{"reader": "part-plans", "body": body(asked(WING_ASK))}]}
    readings, still = live.ask_readers([question], live.Store(tmp_path), live.Spend(1.0), None, batch=True, dry=True)
    assert readings == {"part-agent#1": []}
    [request] = still.values()
    assert instructions(request) == pp.SPECIALIST.instructions
    assert json.loads(request["messages"][0]["content"])["sentence"] == WING_ASK
    assert "anisotropy_fea" not in sys.modules, "the setup's check runs from its file, with no fea package"


def test_by_stages_the_sentence_is_listed_and_its_stage_planned_by_its_agents_alone(model):
    """ADR-0206 amendment 11: the run's reader with `--agents-plan`. Work on the same model with no result between is one stage
    (the orchestrator's own check), so a sentence that sets a part up and solves it is one stage of the agents it needs."""
    from anisotropy_api import specialists
    plan = ANSWERS[WING_ASK]
    stages = {"stages": [{"agents": ["layup", "fea"], "does": "Lay up every wall, hold it, load it and solve",
                          "words": [s["quote"] for s in plan["steps"]], "from_result": False}], "question": None}
    scripted_model = model(stages, plan)
    sent = body(asked(WING_ASK))
    answer = live.part_plans(app.state.assistant, sent, by_stages=True)
    assert (answer["state"], answer["stages"], answer["question"]) == ("proposed", [["layup", "fea"]], None), answer
    # one plan, numbered through, with the tools the whole sentence planned at once has
    assert [s["tool"] for s in answer["steps"]] == ["layup", "hold", "pressure", "check", "solve"]
    assert [s["n"] for s in answer["steps"]] == [1, 2, 3, 4, 5] and answer["done"] == [s["line"] for s in answer["steps"] if s.get("change") is not None]
    one, two = scripted_model.asked
    assert instructions(one) == specialists.orchestrator().instructions("stages")
    alone = specialists.staged("part", ["layup", "fea"])
    assert instructions(two) == alone.instructions != pp.SPECIALIST.instructions
    assert "repair" not in two["output_config"]["format"]["schema"]["properties"]["steps"]["items"]["properties"]["tool"]["enum"]
    # a list the orchestrator's check refuses ends there, with no stage planned
    split = {"stages": [{**stages["stages"][0], "agents": ["layup"], "words": stages["stages"][0]["words"][:1]},
                        {**stages["stages"][0], "agents": ["fea"], "words": stages["stages"][0]["words"][1:]}], "question": None}
    refused = model(split, split)
    assert live.part_plans(app.state.assistant, sent, by_stages=True)["state"] == "refused" and len(refused.asked) == 2
    # the sentence asked whole is planned with the planner whole, as before
    whole = model(plan)
    assert live.part_plans(app.state.assistant, sent)["state"] == "proposed" and instructions(whole.asked[0]) == pp.SPECIALIST.instructions


def test_by_stages_a_size_of_the_patch_said_alone_goes_to_the_part_planner_as_the_route_sends_it(model):
    """ADR-0237: with a damaged part held, the orchestrator, which is not shown it, is not asked what "2 steps" are of."""
    from test_damage_form import item
    from test_part_damage_plan import HELD, PANEL, SETUP
    from test_part_planner import plan, step
    only = model(plan(step("change_damaged", "use 2 steps", walls=["W1"], changes=[item("steps", "2", "2 steps")]), service="repair"))
    answer = live.part_plans(app.state.assistant, {"ask": "use 2 steps", "part_map": part_map(PANEL), "setup": SETUP, "damaged": HELD}, by_stages=True)
    assert (answer["state"], answer["stages"], len(only.asked)) == ("proposed", [["repair"]], 1), answer
    assert [s["tool"] for s in answer["steps"]] == ["check", "damage"] and answer["steps"][-1]["damage"]["patch"] == {"steps": 2}
