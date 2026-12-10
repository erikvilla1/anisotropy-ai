"""The materials group's tools that this server writes by hand (ADR-0183 amendment 1): `list_materials`, `material_values` and
`suggest_change` keep their docstrings this slice, and each is held here to its entry of the one tool list: its description is the entry's
words (the docstring's line breaks aside), and each argument's description is the entry's. So a change to either side fails here."""

from __future__ import annotations

import asyncio

import pytest
from mcp import Client

from anisotropy_mcp import tool_list
from anisotropy_mcp.api import Api
from anisotropy_mcp.server import build

HAND_WRITTEN = {"list_materials": "materials.list_materials", "material_values": "materials.material_values",
                "suggest_change": "materials.suggest_change", "search_repair_designs": "materials.search_repair_designs",
                "search_wing_designs": "materials.search_wing_designs", "search_setup_designs": "materials.search_setup_designs"}


def _tools() -> dict:
    async def listed():
        async with Client(build(Api("http://127.0.0.1:8000"))) as client:
            return (await client.list_tools()).tools
    return {t.name: t for t in asyncio.run(listed())}


@pytest.mark.parametrize("name", list(HAND_WRITTEN))
def test_a_hand_written_tool_says_its_entrys_words_and_its_arguments_descriptions(name):
    shown, entry = _tools()[name], tool_list.listed(HAND_WRITTEN[name])
    assert entry["name"] == name and "mcp" in entry["doors"] and not entry["generated"]
    assert " ".join(shown.description.split()) == tool_list.words(HAND_WRITTEN[name])
    properties = shown.input_schema.get("properties", {})
    assert set(properties) == set(entry["input"]["properties"]), name
    for argument in properties:
        assert properties[argument]["description"] == tool_list.argument(HAND_WRITTEN[name], argument), f"{name}.{argument}"
    assert set(shown.input_schema.get("required", [])) == set(entry["input"]["required"]), name

