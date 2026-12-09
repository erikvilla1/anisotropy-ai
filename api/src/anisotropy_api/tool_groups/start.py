"""The tool list's `start` group (ADR-0206 amendment 1): the steps that state the shape of a part an engineer describes in words.

Shown by `part_start.py` alone (door `start`), which makes its `TOOL_WORDS` from them. Each is a size statement, never a drawing: the
numbers are copied from the sentence, code turns them into a drawn part's description (`anisotropy.drawn-part.v1`), and the fea
package draws it (`POST /v1/part-drawings`). A kind of feature joins here when `anisotropy_fea.drawn_part` draws it, for every part.
"""

from __future__ import annotations

from ..tool_list import Tool

GROUP = "start"
PART = ("part",)
START = ("start",)

STEPS: tuple[Tool, ...] = (
    Tool(group=GROUP, name="panel", kind="changes", fits=PART, doors=START, carries="panel",
         words="A flat panel, plate, strip or laminate of rectangular outline: length and width, each as written, with length_unit and "
               "width_unit, the unit of length the sentence writes for each (one unit written once for both sizes is the unit of both)."),
    Tool(group=GROUP, name="hole", kind="changes", fits=PART, doors=START, carries="hole",
         words="One round hole through the panel: diameter as written, with diameter_unit; then where it is: centred true when the "
               "sentence says the centre or the middle of the panel, or across (how far its centre is across the width from one long edge) "
               "and along (how far along the length from one end), each as written, with across_unit and along_unit. Where the sentence "
               "does not say where the hole is, centred is false and across and along are null."),
)

TOOLS: tuple[Tool, ...] = STEPS
