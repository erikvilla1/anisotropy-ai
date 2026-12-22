"""The wing's tools in the one tool list (ADR-0183 amendment 2): the wing planner shows exactly the list's words for its five steps, in its
own order, and shows a model what it showed on main before the move (`tests/fixtures/tool-list/wing-before.json`, taken on 189683c):
slice 1 changes no behaviour, and the words of a place along the span were written again with ADR-0185 amendment 6. The MCP server's side is held by
`mcp-server/tests/test_wing_tool_list.py`."""

from __future__ import annotations

import json
import typing
from pathlib import Path

from anisotropy_engine.wing.changes import PlyChange

from anisotropy_api import planner_kinds as kinds
from anisotropy_api import tool_list
from anisotropy_api.tool_groups import wing as wing_group

from test_wings_api import capped
from test_wings_api import example as wing_example

ROOT = Path(__file__).resolve().parents[2]
BEFORE = json.loads((ROOT / "tests" / "fixtures" / "tool-list" / "wing-before.json").read_text(encoding="utf-8"))
ASK = "add 2 0-degree plies to the spar caps and run the check"  # the founder's, as test_planner_kinds asks it
MCP_TOOLS = ("read_wing", "wing_results", "wing_rules", "wing_strengths", "search_wing_references", "preview_wing_change", "read_wing_shape",
             "preview_wing_shape_change")


def test_the_wing_planner_shows_the_lists_words_for_its_steps_in_its_own_order():
    steps = tool_list.offered("wing_planner", "wing")
    assert [t.name for t in steps] == list(kinds.WING_TOOLS), "the list holds the planner's steps, and only those, in the planner's order"
    assert all(t.group == "wing" and t.fits == ("wing",) and t.doors == ("wing_planner",) for t in steps)
    assert kinds.WING_TOOL_WORDS == {t.name: (t.words, t.takes) for t in steps}
    view = kinds.wing_view(ASK, wing_example())
    assert view["tools"] == [{"name": t.name, "does": t.words, "takes": t.takes} for t in steps]


def test_the_wing_planner_shows_a_model_what_it_showed_before_the_move():
    """The view's tools and the two schemas (a wing without spar caps and one with them) as they were on main before the move."""
    assert kinds.wing_view(ASK, wing_example())["tools"] == BEFORE["planner"]["tools"]
    assert kinds.wing_view(ASK, capped())["tools"] == BEFORE["planner"]["tools"]
    assert json.loads(json.dumps(kinds.wing_schema(wing_example()))) == BEFORE["planner"]["schema_example"]
    assert json.loads(json.dumps(kinds.wing_schema(capped()))) == BEFORE["planner"]["schema_capped"]


def test_a_step_that_changes_the_wing_is_carried_as_the_engines_change_of_that_action_and_the_runs_call_no_route():
    steps = {t.name: t for t in tool_list.offered("wing_planner", "wing")}
    actions = typing.get_args(PlyChange.model_fields["action"].annotation)
    assert tuple(name for name, t in steps.items() if t.kind == "changes") == kinds.WING_CHANGES
    for name in kinds.WING_CHANGES:
        assert steps[name].carries == name and name in actions, f"{name} is carried as PlyChange(action={name!r})"
    for name in (*kinds.WING_RUNS, "answer"):
        assert steps[name].route is None and steps[name].carries is None, f"{name}: the approval runs it, or the page reports it"
    assert {name for name in kinds.WING_RUNS} == {name for name, t in steps.items() if t.kind == "starts_run"}
    assert set(steps["add_plies"].takes) | set(steps["remove_plies"].takes) | set(steps["answer"].takes) == set(kinds.WING_ARGS), (
        "every argument the schema asks a step for is one a step's words describe")


def test_the_mcp_servers_wing_tools_are_listed_with_the_words_and_input_it_registered_before_the_move():
    """The words are each tool's description as the server sent it, its whitespace made single spaces (the server keeps its docstrings in
    this slice); the input is its schema, titles aside. The server's own test holds what it registers to the list."""
    listed = tool_list.offered("mcp", "wing", group="wing")
    assert tuple(t.name for t in listed) == MCP_TOOLS
    before = {t["name"]: t for t in BEFORE["mcp"]}
    for t in listed:
        assert t.words == " ".join(before[t.name]["description"].split()), t.id
        assert t.input == untitled(before[t.name]["input_schema"]), t.id
        assert t.route is not None and t.route.body is None and not t.generated, f"{t.id}: written by hand, its body the server's own"
        assert t.kind in ("reads", "checks"), f"{t.id}: reads or previews, and changes nothing"


def test_the_shared_wing_inputs_are_the_ones_the_tools_take():
    assert tool_list.tool("wing.read_wing").input["properties"]["wing"] is wing_group.WING_FILE
    assert tool_list.tool("wing.read_wing_shape").input["properties"]["wing"] is wing_group.WING_OR_AFTER
    shape_change = tool_list.tool("wing.preview_wing_shape_change").input["$defs"]["WingShapeChange"]
    assert shape_change is wing_group.WING_SHAPE_CHANGE


def untitled(schema: typing.Any, in_properties: bool = False) -> typing.Any:
    """A schema with the titles the SDK writes taken out (a property named title is kept)."""
    if isinstance(schema, dict):
        return {key: untitled(value, key == "properties" and not in_properties) for key, value in schema.items()
                if in_properties or key != "title"}
    if isinstance(schema, list):
        return [untitled(value) for value in schema]
    return schema
