"""The tool list's `memory` group (ADR-0222 amendment 3): the find of the requester's own past jobs, defined once.

- `find_past_jobs` (`POST /v1/past-jobs/find`): the requester's own jobs an engineer closed as verified that are most like a part, a
  sentence or both, each with why, its setup as a starting point, what governed it in words and where the memory came from. Owned by
  the FEA agent, whose sight it is. Shown by the MCP server alone, written there by hand (a part is named by the id the server's
  `read_part` gave it). It reads; it sets, solves and closes nothing, and it answers no value of a past result.
"""

from __future__ import annotations

from ..tool_list import Route, Tool

TOOLS: tuple[Tool, ...] = (
    Tool(group="memory", name="find_past_jobs", kind="reads", fits=("part",), doors=("mcp",),
         words=("The engineer's own past jobs most like a part: jobs of theirs that an engineer closed as verified, found from the "
                "engineer's words and, for a part read from a STEP file, from what our reader read (its kind, its walls by role, their "
                "sizes and its holes). Each job found comes with why, how close (0 to 1), its layups, supports and loads as they were "
                "closed, what limited that part (the wall, ply and failure mode), and who closed it and when. A past job is a starting "
                "point to propose, marked as proposed and named as that past job, never applied: this part has its own sizes and "
                "loads and is solved itself. It gives no strength ratio or displacement, and none of a past job is ever stated as "
                "this part's answer. None found means the engineer has no closed job close to this one: say so, and set the part up "
                "from its own description."),
         input={"type": "object",
                "properties": {"words": {"type": "string", "minLength": 1, "maxLength": 4000,
                                         "description": "The engineer's words about the part and the job, as they wrote them"},
                               "part_id": {"type": "string", "minLength": 1, "maxLength": 40,
                                           "description": "The part_id read_part gave a part read from a STEP file, to compare its map; "
                                                          "leave it out for a part only described in words"}},
                "required": ["words"]},
         route=Route(method="POST", path="/v1/past-jobs/find")),
)
