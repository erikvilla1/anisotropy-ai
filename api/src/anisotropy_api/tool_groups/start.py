"""The tool list's `start` group (ADR-0206 amendment 1): the steps that state the shape of a part an engineer describes in words.

Shown by `part_start.py` alone (door `start`), which makes its `TOOL_WORDS` from them. Each is a size statement, never a drawing: the
numbers are copied from the sentence, code turns them into a drawn part's description (`anisotropy.drawn-part.v1`), and the fea
package draws it (`POST /v1/part-drawings`). `use_design` (ADR-0215) states the part as a design of the library at the sizes the
sentence gives: code fills the design's description (`anisotropy.drawn-part.v2`) and the same route draws it; it is shown only when the
library holds a design close to the sentence. `change_size` (ADR-0215) changes one named size of a part that is already a library
design, or a part rebuilt from its own file as named sizes (ADR-0226): shown only for such a part, in place of the other three. A kind
of feature joins here when `anisotropy_fea.drawn_part` draws it, for every part.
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
    Tool(group=GROUP, name="use_design", kind="changes", fits=PART, doors=START, carries="design",
         words="A design of the library drawn at the engineer's sizes, when one of the designs shown is the part the sentence describes: "
               "design, its id as shown; sizes, one entry for each of the design's named sizes that the sentence gives: name (the "
               "design's own name of the size), value as written, unit (the unit of length the sentence writes beside it; null for a "
               "count or an angle) and quote, the sentence's own words for that size. A size the sentence does not give is left out: "
               "it stays as the design has it and is shown to the engineer as a proposal. Used alone, in place of panel and hole."),
    Tool(group=GROUP, name="change_size", kind="changes", fits=PART, doors=START, carries="size",
         words="One named size of the part changed, when the part shown has named sizes (a design of the library, or the engineer's "
               "own part rebuilt from its file) and the sentence asks for "
               "another size of it: name (the part's own name of the size), value as written, unit (the unit of length the sentence "
               "writes beside it; null for a count, an angle or a percent) and how: to, when the value is the new size (\"make the chord 500 mm\", "
               "\"four holes instead of three\"); more or less, when the value is how much the size grows or shrinks (\"10 mm wider\", "
               "\"move it 20 mm further back\"). The part is drawn again at the new size and its setup is carried over to it."),
)

TOOLS: tuple[Tool, ...] = STEPS
