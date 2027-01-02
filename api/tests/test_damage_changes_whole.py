"""Whole messages that change a worked damaged panel, each with an answer as the model gives it (ADR-0237 amendment 10): what the plan comes to
is held to values worked from the message by hand, never only to its words."""

import copy
import json
import math
from pathlib import Path

import pytest
from part_check import checker, part_map
from test_part_damage_plan import PANEL
from test_planner import Scripted

from anisotropy_api import part_planner as pp
from anisotropy_api import part_stack
from anisotropy_api.assistant import ClaudeAssistant

PAGES = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "part-page"
PAGE = json.loads((PAGES / "part-damage.json").read_text(encoding="utf-8"))
MESSAGES = json.loads((PAGES / "damage-changes.json").read_text(encoding="utf-8"))["messages"]
HELD = {"across": 24, "at": [100, 40], "deep": 4, "side": "side_a", "angles": [45, -45, 0, 90, 45, -45, 0, 90, 90, 0, -45, 45, 90, 0, -45, 45],
        "ply": 0.18288, "material": "im7-8552", "patch": {}}


def planned(message):
    raw = {"question": None, "unread": [], "service": None, **copy.deepcopy(message["plan"])}
    for step in raw["steps"]:
        step["args"] = {name: step["args"].get(name, pp.EMPTY_ARGS.get(name)) for name in pp.ARGS}
    offer = pp.read_offer(part_map(PANEL), copy.deepcopy(PAGE["setup"]), {k: PAGE["asked"][k] for k in ("damage", "patch", "repaired") if k in PAGE["asked"]})
    return pp.make_part_plan(ClaudeAssistant("model", client=Scripted(raw)), message["sentence"], offer, checker, [], message["agents"]), offer


@pytest.mark.parametrize("message", MESSAGES, ids=[m["sentence"][:60] for m in MESSAGES])
def test_the_first_answer_comes_to_what_the_message_says(message):
    plan, offer = planned(message)
    if "asks" in message:
        assert plan.state == "question" and message["asks"].lower() in plan.question.lower()
        return
    assert plan.state == "proposed", plan.question or plan.reason
    warned = " ".join(w for step in plan.steps for w in step.get("warnings") or [])
    assert message["warns"] in warned if "warns" in message else not warned, warned
    setup = pp.change_part_setup(offer.setup, pp.changes_of(plan.steps))[0]
    request = next(step["damage"] for step in plan.steps if step["tool"] == "damage")
    plies, depth = part_stack.region_of(setup, "W1"), request["damage"]["depth"]
    through = depth == "through"
    want = {**HELD, **message["gives"]}
    assert request["damage"]["diameter_mm"] == pytest.approx(want["across"], abs=0.01)
    assert request["damage"]["at_mm"][:2] == pytest.approx(want["at"], abs=0.01)
    assert ("through" if through else depth.get("plies") or math.ceil(depth["mm"] / plies[0]["thickness_mm"] - 1e-6)) == want["deep"]
    assert through or depth.get("from", "side_a") == want["side"]
    assert [p["angle_degrees"] for p in plies] == want["angles"]
    assert all(p["thickness_mm"] == pytest.approx(want["ply"], abs=1e-6) and p["material"] == want["material"] for p in plies)
    assert ({k: v for k, v in (request.get("patch") or {}).items() if k != "cut_from"} if request.get("repaired", True) else "none") == want["patch"]
    assert setup["supports"] == PAGE["setup"]["supports"] and setup["loads"] == PAGE["setup"]["loads"]
