"""The tool list's `design` group (ADR-0214): the design library's find, defined once.

- `find_designs` (`POST /v1/designs/find`): the library's designs closest to an engineer's words, a part read from a STEP file, or both,
  each with why, how close, what it is and its named sizes. Owned by the CAD agent. Shown by the MCP server alone, written there by hand
  (a part is named by the id the server's `read_part` gave it); the CAD stage of a part's request calls `design_find` in its own process
  and shows its planner the designs found (ADR-0215), so no planner shows this tool and no planner's words change.
"""

from __future__ import annotations

from ..tool_list import Route, Tool

TOOLS: tuple[Tool, ...] = (
    Tool(group="design", name="find_designs", kind="reads", fits=("part",), doors=("mcp",),
         words=("The library's designs closest to a part: from the engineer's words (what they call the part and what they say it is) "
                "and, for a part read from a STEP file, from what our reader read (its kind, its walls and holes, and their sizes). Each "
                "design found comes with why, how close (0 to 1), what it is, and its named sizes with their values (lengths in mm, "
                "counts as whole numbers, angles in degrees). A design is a starting point to propose, marked as proposed, never applied: "
                "each of its sizes is an example until the engineer states or confirms it. None found means no design is close: say "
                "so, and build the part from its own description."),
         input={"type": "object",
                "properties": {"words": {"type": "string", "minLength": 1, "maxLength": 4000,
                                         "description": "The engineer's words about the part, as they wrote them"},
                               "part_id": {"type": "string", "minLength": 1, "maxLength": 40,
                                           "description": "The part_id read_part gave a part read from a STEP file, to compare its map; "
                                                          "leave it out for a part only described in words"}},
                "required": ["words"]},
         route=Route(method="POST", path="/v1/designs/find")),
)
