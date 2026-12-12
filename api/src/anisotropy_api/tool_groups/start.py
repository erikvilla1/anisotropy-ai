"""The tool list's `start` group (ADR-0206 amendment 1): the steps that state the shape of a part an engineer describes in words.

Shown by `part_start.py` alone (door `start`), which makes its `TOOL_WORDS` from them. Each is a size statement, never a drawing: the
numbers are copied from the sentence, code turns them into a drawn part's description (`anisotropy.drawn-part.v1`), and the fea
package draws it (`POST /v1/part-drawings`). `use_design` (ADR-0215) states the part as a design of the library at the sizes the
sentence gives: code fills the design's description (`anisotropy.drawn-part.v2`) and the same route draws it; it is shown only when the
library holds a design close to the sentence. `change_size` (ADR-0215) changes one named size of a part that is already a library
design, or a part rebuilt from its own file as named sizes (ADR-0226): shown only for such a part, in place of the other three. A kind
of feature joins here when `anisotropy_fea.drawn_part` draws it, for every part.

`size_study` (ADR-0224 amendment 1) is the Optimization agent's, offered by no door: no planner shows it, and it calls `POST /v1/part-solves`
with a study of a size as the solve's sweep (ADR-0224). The orchestrator gives the agent a stage of its own on a held part with named
sizes (a library design, or rebuilt from its file), planned in a call of the agent's own (`size_study.py`). It only reads: each value is drawn and solved on a copy, and
nothing in the model changes until the engineer takes a value.
"""

from __future__ import annotations

from ..tool_list import Route, Tool

GROUP = "start"
PART = ("part",)
START = ("start",)

STEPS: tuple[Tool, ...] = (
    Tool(group=GROUP, name="panel", kind="changes", fits=PART, doors=START, carries="panel",
         words="A flat panel, plate, strip or laminate of rectangular outline: length and width, each as written, with length_unit and "
               "width_unit, the unit of length the sentence writes for each (one unit written once for both sizes is the unit of both)."),
    Tool(group=GROUP, name="hole", kind="changes", fits=PART, doors=START, carries="hole",
         words="One round hole through the panel: diameter as written, with diameter_unit (a fraction of an inch as written, \"1/4\"); "
               "then where it is: centred true when the "
               "sentence says the centre or the middle of the panel, or across (how far its centre is across the width from one long edge) "
               "and along (how far along the length from one end), each as written, with across_unit and along_unit; across is middle, "
               "with no unit, for a hole on the centreline that runs along the length, and along is middle for one at mid-length. Where "
               "the sentence does not say where the hole is, centred is false and across and along are null."),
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

STUDY = Tool(group=GROUP, name="size_study", kind="reads", fits=PART, doors=(), route=Route(method="POST", path="/v1/part-solves"),
             words="One named size of the part's design studied over values the sentence gives, when the part shown is a design of the "
                   "library and the sentence asks which value of that size is lightest, or best, within rules it states: name (the "
                   "design's own name of the size); values, each as written when the sentence lists them, or from, to and step as "
                   "written when it gives a range; unit (the unit of length the sentence writes beside them; null for an angle); and the "
                   "rules each value must pass, each as written or null: strength_ratio (the least strength ratio), buckling_factor "
                   "(the least buckling factor), web and web_unit (the least web of material left between holes and edges). The part is "
                   "drawn again and solved at each value, and the lightest that passes every rule is offered; nothing changes until the "
                   "engineer takes a value.")

TOOLS: tuple[Tool, ...] = (*STEPS, STUDY)
