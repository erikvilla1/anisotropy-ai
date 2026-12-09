"""The coupon's and plate's MCP tools and the one tool list (ADR-0183 amendment 1): each tool, written here by hand, shows what the list's
entry for it holds (its docstring, whitespace made single spaces, is the entry's words; its schema, titles aside, is the entry's input),
and shows exactly what it showed on main before its words moved into the list (`tests/fixtures/tool-list/coupon-plate-mcp.json`, the
name, description, schema and annotations a client read on main 189683c)."""

import asyncio
import json
from pathlib import Path

import httpx
from mcp import Client

from anisotropy_mcp import tool_list
from anisotropy_mcp.api import Api
from anisotropy_mcp.server import build

REPO = Path(__file__).resolve().parents[2]
BEFORE = json.loads((REPO / "tests" / "fixtures" / "tool-list" / "coupon-plate-mcp.json").read_text(encoding="utf-8"))


def shown() -> dict:
    server = build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(lambda request: httpx.Response(500))))

    async def listed():
        async with Client(server) as client:
            return (await client.list_tools()).tools

    return {tool.name: tool for tool in asyncio.run(listed())}


def untitled(value):
    if isinstance(value, dict):
        return {k: untitled(v) for k, v in value.items() if k != "title"}
    return [untitled(v) for v in value] if isinstance(value, list) else value


def test_each_coupon_and_plate_tool_shows_what_it_showed_on_main_word_for_word():
    tools = shown()
    for before in BEFORE:
        tool = tools[before["name"]]
        assert tool.description == before["description"], before["name"]
        assert tool.input_schema == before["input_schema"], before["name"]
        assert tool.annotations.model_dump(mode="json", exclude_none=True) == before["annotations"], before["name"]


def test_each_coupon_and_plate_tool_shows_its_entry_in_the_list():
    tools = shown()
    entries = [entry for entry in tool_list.tool_list()["tools"] if entry["group"] == "coupon_plate" and "mcp" in entry["doors"]]
    assert [entry["name"] for entry in entries] == [before["name"] for before in BEFORE]
    for entry in entries:
        tool = tools[entry["name"]]
        assert " ".join(tool.description.split()) == tool_list.words(entry["id"]), entry["id"]
        assert untitled(tool.input_schema) == entry["input"], entry["id"]
