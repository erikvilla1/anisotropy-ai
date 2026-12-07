"""The part agent's seven tools (ADR-0177) in the one list: read from `part_tools.TOOLS`, where they are defined, so `GET /v1/part-tools`,
`lib/part-tool-list.json` and the MCP server's generated part tools stay exactly as they are. Each fits a part read from a STEP file, is
shown by the MCP server alone and is registered there with no code (`generated`). The part planner's own step tools
(`part_planner.TOOL_WORDS`) join the list in their own change."""

from __future__ import annotations

from .. import part_tools
from ..tool_list import Route, Tool

TOOLS: tuple[Tool, ...] = tuple(
    Tool(group="part", name=t.name, kind=t.kind, fits=("part",), doors=("mcp",), words=t.words, input=t.input,
         route=Route(method=t.method, path=t.route, body=t.body), service=t.service, generated=True)
    for t in part_tools.TOOLS
)
