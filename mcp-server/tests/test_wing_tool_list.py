"""The server's eight wing tools and the one tool list (ADR-0183 amendment 2): each is listed under `wing.<name>`; its arguments'
descriptions are read from the list's entry; its docstring is the entry's words with the line breaks kept (the tools stay written by hand
in this slice); the input schema it registers is the entry's, titles aside; and what a client is shown of the eight is what it was shown on
main before the move (`tests/fixtures/tool-list/wing-before.json`, taken on 189683c)."""

import asyncio
import json
from pathlib import Path

import httpx
from mcp import Client

from anisotropy_mcp import tool_list
from anisotropy_mcp.api import Api
from anisotropy_mcp.server import build

BEFORE = json.loads((Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "tool-list" / "wing-before.json").read_text(encoding="utf-8"))
WING_TOOLS = ("read_wing", "wing_results", "wing_rules", "wing_strengths", "search_wing_references", "preview_wing_change", "read_wing_shape",
              "preview_wing_shape_change")


def untitled(schema, in_properties=False):
    """A schema with the titles the SDK writes taken out (a property named title is kept)."""
    if isinstance(schema, dict):
        return {key: untitled(value, key == "properties" and not in_properties) for key, value in schema.items()
                if in_properties or key != "title"}
    if isinstance(schema, list):
        return [untitled(value) for value in schema]
    return schema


def registered() -> dict:
    server = build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(lambda request: httpx.Response(500))))

    async def listed():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return {tool.name: tool.model_dump(mode="json", exclude_none=True) for tool in asyncio.run(listed())}


def test_the_lists_wing_tools_for_this_server_are_the_eight_it_writes():
    entries = [entry for entry in tool_list.tool_list()["tools"] if entry["group"] == "wing" and "mcp" in entry["doors"]]
    assert tuple(entry["name"] for entry in entries) == WING_TOOLS
    assert all(entry["id"] == f"wing.{entry['name']}" and entry["fits"] == ["wing"] and not entry["generated"] for entry in entries)


def test_each_wing_tool_shows_the_lists_words_and_input():
    tools = registered()
    for name in WING_TOOLS:
        entry = tool_list.listed(f"wing.{name}")
        assert " ".join(tools[name]["description"].split()) == tool_list.words(entry["id"]), name
        assert untitled(tools[name]["input_schema"]) == entry["input"], name
        for argument in entry["input"]["properties"]:
            assert tools[name]["input_schema"]["properties"][argument]["description"] == tool_list.argument(entry["id"], argument)


def test_a_client_is_shown_the_wing_tools_as_before_the_move():
    tools = registered()
    for before in BEFORE["mcp"]:
        assert tools[before["name"]] == before, before["name"]
