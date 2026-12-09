"""The one tool list (ADR-0183) as this server reads it: `lib/tool-list.json`, which the API defines (`api/src/anisotropy_api/tool_list.py`)
and `scripts/export-tool-list.py` writes into the checkout. A tool written here by hand takes its description and its arguments'
descriptions from the list's entry for it, by the entry's id (`<group>.<name>`), so what a client's model reads of a tool is what the API
defines, in one place:

    @server.tool(description=words("coupon_plate.read_plate"), ...)
    def read_plate(setup: Annotated[dict, Field(description=argument("coupon_plate.read_plate", "setup"))]) -> str: ...

An id the file does not hold is a KeyError naming it, when the server is built, so a tool never goes out with no words."""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
LIST = REPO / "lib" / "tool-list.json"  # written by scripts/export-tool-list.py from the API's own module
SCHEMA = "anisotropy.tool-list.v1"


@cache
def tool_list(path: Path = LIST) -> dict[str, Any]:
    """The list as the API wrote it into the checkout."""
    try:
        listed = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"The tool list could not be read at {path}: {exc}. This server runs from a checkout of the repository, where "
                           "scripts/export-tool-list.py writes it.") from exc
    if listed.get("schema") != SCHEMA or not isinstance(listed.get("tools"), list):
        raise RuntimeError(f"{path} is not the tool list ({SCHEMA}); write it again with scripts/export-tool-list.py")
    return listed


@cache
def _by_id(path: Path = LIST) -> dict[str, dict[str, Any]]:
    return {entry["id"]: entry for entry in tool_list(path)["tools"]}


def listed(tool_id: str, path: Path = LIST) -> dict[str, Any]:
    """The list's entry of that id."""
    try:
        return _by_id(path)[tool_id]
    except KeyError:
        raise KeyError(f"the tool list ({path.name}) holds no tool {tool_id}; write it again with scripts/export-tool-list.py") from None


def words(tool_id: str, path: Path = LIST) -> str:
    """The description this server shows: the entry's words for the MCP door."""
    entry = listed(tool_id, path)
    return entry.get("words_for", {}).get("mcp", entry["words"])


def argument(tool_id: str, name: str, path: Path = LIST) -> str:
    """The description of one argument of the entry's input."""
    properties = (listed(tool_id, path).get("input") or {}).get("properties", {})
    if name not in properties or "description" not in properties[name]:
        raise KeyError(f"the tool list's {tool_id} has no argument {name} with a description")
    return properties[name]["description"]
