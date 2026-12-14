"""The coupon's and plate's tools in the one tool list (ADR-0183 amendment 1, `tool_groups/coupon_plate.py`): the planner shows exactly
the list's steps, as it showed them on main before the move, and each step is carried by a change the workspace's tools take.

`tests/fixtures/tool-list/coupon-plate-planner.json` is what the planner showed on main (189683c) before its words moved into the list:
its `TOOL_WORDS`, and for a coupon and a plate the tools it offers and its plan's schema, the regions and rows (which come from the model,
not from a tool) set aside. A change here changes what the model reads: make it on purpose, write the fixture again from the new words,
and run the planner's banks (ADR-0121)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

from anisotropy_api import planner, setup_tools, shape_tools, tool_list
from anisotropy_api.tool_groups import coupon_plate

from test_planner import COUPON, PLATE

ROOT = Path(__file__).resolve().parents[2]
BEFORE = json.loads((ROOT / "tests" / "fixtures" / "tool-list" / "coupon-plate-planner.json").read_text(encoding="utf-8"))
MCP_BEFORE = json.loads((ROOT / "tests" / "fixtures" / "tool-list" / "coupon-plate-mcp.json").read_text(encoding="utf-8"))


def _schema_of_tools(content: dict) -> dict:
    schema = copy.deepcopy(planner.plan_schema(content))
    args = schema["properties"]["steps"]["items"]["properties"]["args"]["properties"]
    args["region"], args["key"] = "(the model's regions)", "(the form's rows)"
    step = schema["properties"]["steps"]["items"]  # a derived value is the plan's, no tool's word (ADR-0207, after the move)
    step["properties"].pop("derived")
    step["required"].remove("derived")
    return schema


def test_the_planner_shows_the_lists_steps_word_for_word_as_it_did_before_the_move():
    assert {name: [does, takes] for name, (does, takes) in planner.TOOL_WORDS.items()} == BEFORE["TOOL_WORDS"]
    assert list(planner.TOOL_WORDS) == list(BEFORE["TOOL_WORDS"])  # in the same order, as the model reads them
    for name, content in (("coupon", COUPON), ("plate", PLATE)):
        assert planner.tools_for(content) == BEFORE[name]["tools_for"], name
        assert _schema_of_tools(content) == BEFORE[name]["plan_schema"], name


def test_the_planner_offers_on_each_kind_exactly_the_steps_the_list_fits_to_it():
    for kind, content in (("coupon", COUPON), ("plate", PLATE)):
        assert planner.tool_names(content) == [t.name for t in tool_list.offered("planner", kind)], kind
        assert set(planner.tool_names(content)) <= set(planner.OFFERED)
    assert [t.name for t in coupon_plate.STEPS] == list(planner.OFFERED)


def test_every_step_is_carried_by_a_change_the_workspaces_tools_take_or_by_the_run_or_the_answer():
    for step in coupon_plate.STEPS:
        # a row of the form is set by its owner's step, each carried as the row change (ADR-0210 amendment 3)
        assert step.carries == ("row" if step.name in planner.ROW_TOOLS else step.name) and step.route is None, step.id
        if step.kind == "changes":
            assert step.carries in setup_tools.ACTIONS and step.carries in planner.CHANGE_TOOLS, step.id
            assert set(step.takes) <= set(planner.ARGS), f"{step.id} takes {sorted(set(step.takes) - set(planner.ARGS))}, no argument of the plan"
        else:
            assert step.carries in planner.REPORTED, step.id
    # every change the workspace's tools take is a step the planner can plan
    assert set(setup_tools.ACTIONS) == {s.carries for s in coupon_plate.STEPS if s.kind == "changes"}


def test_the_mcp_tools_are_listed_with_the_words_and_the_schema_the_server_showed_before_the_move():
    """The server's own test holds what it shows to the list; this holds the list to what it showed on main, so the two together hold the
    server to main. A word is the docstring with its whitespace made single spaces; a schema is the server's, titles aside."""

    def untitled(value):
        if isinstance(value, dict):
            return {k: untitled(v) for k, v in value.items() if k != "title"}
        return [untitled(v) for v in value] if isinstance(value, list) else value

    listed = {t.name: t for t in coupon_plate.MCP_TOOLS}
    assert list(listed) == [tool["name"] for tool in MCP_BEFORE]
    for tool in MCP_BEFORE:
        entry = listed[tool["name"]]
        assert entry.words == " ".join(tool["description"].split()), entry.id
        assert entry.input == untitled(tool["input_schema"]), entry.id
        assert entry.doors == ("mcp",) and not entry.generated, entry.id


def test_the_shape_tools_actions_and_features_are_the_ones_the_mcp_shape_change_names():
    shape_change = coupon_plate.SHAPE_CHANGE["properties"]
    assert shape_change["action"]["enum"] == list(shape_tools.SHAPE_ACTIONS)
    assert shape_change["feature"]["anyOf"][0]["enum"] == list(shape_tools.FEATURE_IDS)


def test_the_mcp_plate_change_takes_every_change_the_workspaces_tools_take_but_the_layup_a_known_gap():
    """Found by the move: the MCP server's plate change was written before a whole layup became a change (`layup`, ADR-0144), and offers
    every change of `setup_tools.ACTIONS` but that one. Slice 1 changes no word a model reads, so the gap is held here as it stands; the
    change that closes it changes what a client's model reads and is proved by the MCP banks."""
    enum = coupon_plate.PLATE_CHANGE["properties"]["action"]["enum"]
    assert enum == [action for action in setup_tools.ACTIONS if action != "layup"]
