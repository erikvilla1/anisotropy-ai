"""The tool list's repair group (ADR-0183 amendment 3): the repair planner shows its model exactly the steps and words it showed before they
moved into the list (`tests/fixtures/tool-list/repair-planner-tools.json`, written from main at the move), each step is carried by its
approval as the engine's own change or run, the first draft's five repair steps are the same tools in the draft's own words, and every
MCP repair tool names the route its code calls. `mcp-server/tests/test_repair_tool_list.py` holds the server's descriptions and
schemas to the list."""

from __future__ import annotations

import json
from pathlib import Path
from typing import get_args

from anisotropy_engine.repair import RepairChange
from anisotropy_api import draft, planner_kinds as kinds, tool_list
from anisotropy_api.tool_groups import repair as group

from test_repairs_api import example

ROOT = Path(__file__).resolve().parents[2]
BEFORE = json.loads((ROOT / "tests" / "fixtures" / "tool-list" / "repair-planner-tools.json").read_text(encoding="utf-8"))
MCP_SERVER = (ROOT / "mcp-server" / "src" / "anisotropy_mcp" / "server.py").read_text(encoding="utf-8")


def test_the_repair_planner_shows_its_model_the_steps_it_showed_before_the_move_word_for_word():
    shown = kinds.repair_view("add a step", example())["tools"]
    assert shown == BEFORE["tools"]
    assert json.dumps(shown, ensure_ascii=False) == json.dumps(BEFORE["tools"], ensure_ascii=False)  # in order, key by key
    assert kinds.repair_schema()["properties"]["steps"]["items"]["properties"]["tool"]["enum"] == [tool["name"] for tool in BEFORE["tools"]]


def test_the_planners_changes_and_runs_are_read_from_the_list_as_they_were():
    assert kinds.REPAIR_TOOLS == ("describe", "set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps", "hold", "gauge",
                                  "weave", "sweep", "use_pick", "solve", "bond", "plies", "answer")
    assert kinds.REPAIR_CHANGES == ("describe", "set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps", "hold", "gauge", "weave")
    assert kinds.REPAIR_RUNS == ("sweep", "solve", "bond", "plies")
    assert [t.id for t in tool_list.offered("repair_planner")] == [f"repair.{name}" for name in kinds.REPAIR_TOOLS]


def test_each_step_is_carried_as_the_engines_own_change_or_the_run_its_approval_starts():
    actions = set(get_args(RepairChange.model_fields["action"].annotation))
    for t in group.STEPS:
        assert t.route is None and t.fits == ("repair",), t.id
        if t.kind == "changes":
            assert t.carries in actions or t.carries == "use_pick", t.id
        elif t.kind == "starts_run":  # carried by the approval, or (the plies' run) started by the page and reported (ADR-0144 am. 8)
            assert t.carries == t.name and t.name in kinds.REPAIR_RUNS, t.id
        else:
            assert (t.kind, t.carries) == ("reads", None) and t.name in kinds.REPAIR_REPORTED, t.id
    assert {t.carries for t in group.STEPS if t.kind == "changes"} == actions | {"use_pick"}  # every change the engine makes is offered


def test_the_drafts_repair_steps_are_the_same_tools_in_the_drafts_own_words():
    drafted = [t for t in group.STEPS if "draft" in t.doors]
    assert [t.name for t in drafted] == ["add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"]
    for t in drafted:
        assert t.words_at("draft") == draft.TOOL_WORDS[t.name], t.name  # the draft's prompt is unchanged
        assert t.takes_at("draft") == {} and t.words_at("repair_planner") == t.words, t.name


def test_every_mcp_repair_tool_names_the_route_its_code_calls():
    for t in group.MCP_TOOLS:
        assert t.doors == ("mcp",) and not t.generated and t.route.body is None, t.id
        assert f'"{t.route.path}"' in MCP_SERVER, f"{t.id}: the server calls no {t.route.path}"
        named = next(name for name in ("repair", "job_id", "question") if name in t.input["properties"])  # what the tool is about
        assert t.input["properties"][named]["description"], t.id
