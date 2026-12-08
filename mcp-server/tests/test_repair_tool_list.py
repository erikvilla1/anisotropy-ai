"""The server's repair tools are the tool list's repair group (ADR-0183 amendment 3): each hand-written repair tool's description, its
whitespace made single spaces, is its entry's words, and its input schema, titles aside, is its entry's input, so what a client's model
reads of a repair tool is what the API defines. The server keeps writing their bodies itself until the MCP tools are generated."""

import asyncio
from typing import Any

import httpx

from anisotropy_mcp import tool_list
from anisotropy_mcp.api import Api
from anisotropy_mcp.server import build

REPAIR_TOOLS = ("read_repair", "repair_results", "preview_repair_change", "sweep_repair", "follow_repair_bond", "carry_repair_plies",
                "repair_plies_job", "search_repair_references", "read_repair_shape", "preview_repair_shape_change")


def _untitled(schema: Any) -> Any:
    if isinstance(schema, dict):
        return {key: _untitled(value) for key, value in schema.items() if key != "title"}
    if isinstance(schema, list):
        return [_untitled(value) for value in schema]
    return schema


def _served() -> dict[str, Any]:
    server = build(Api("http://127.0.0.1:8000", transport=httpx.MockTransport(lambda request: httpx.Response(500))))
    return {tool.name: tool for tool in asyncio.run(server.list_tools())}


def test_every_mcp_tool_of_the_repair_group_is_served_with_its_words_and_its_input():
    served = _served()
    listed = [entry for entry in tool_list.tool_list()["tools"] if entry["group"] == "repair" and "mcp" in entry["doors"]]
    assert [entry["name"] for entry in listed] == list(REPAIR_TOOLS)
    for entry in listed:
        tool = served[entry["name"]]
        assert " ".join(tool.description.split()) == tool_list.words(entry["id"]), entry["id"]
        assert _untitled(tool.input_schema) == entry["input"], entry["id"]
        assert entry["route"]["body"] is None and not entry["generated"], entry["id"]  # written here by hand
