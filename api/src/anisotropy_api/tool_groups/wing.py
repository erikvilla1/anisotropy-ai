"""The tool list's `wing` group (ADR-0183 amendment 2): every tool a model is offered on a wing, defined once.

- The wing planner's five steps (`planner_kinds.WING_TOOLS`, ADR-0144 build step 5): `add_plies` and `remove_plies`, carried by the plan's
  approval as the engine's `PlyChange` of that action (ADR-0128), and `analyze` (the hand calculation, ADR-0115), `check` (the finite
  element check, a job within the day's analyses, ADR-0119) and `answer`, which the approval runs or the page reports. None calls a route
  of its own. `planner_kinds.WING_TOOL_WORDS` is made from these by `tool_list.step_words`, so the planner shows exactly these words.
- The MCP server's eight wing tools (ADR-0128, ADR-0150): `read_wing`, `wing_results`, `wing_rules`, `wing_strengths`,
  `search_wing_references`, `preview_wing_change`, `read_wing_shape` and `preview_wing_shape_change`. They stay written by hand in
  `mcp-server/src/anisotropy_mcp/server.py` (each shapes the API's answer for a client's model), so their routes' bodies are the server's
  own (`body` None) and their inputs keep the defaults and choices of two types they have. The server takes its wing arguments'
  descriptions from this list (`anisotropy_mcp.tool_list.argument`); each tool's words are its docstring with its whitespace made single
  spaces, which keeps its line breaks until the MCP server's tools are generated from the list; its test holds both, and the input it
  registers, to the list, titles aside.

Every word here is the word each door showed on main before the move (189683c), held by `api/tests/test_wing_tool_list.py` and
`mcp-server/tests/test_wing_tool_list.py`: slice 1 changes no behaviour.
"""

from __future__ import annotations

from typing import Any

from ..tool_list import Route, Tool

WING_KINDS = ("wing",)
PLANNER = ("wing_planner",)
MCP = ("mcp",)

# --------------------------------------------------------------------------------------------- the arguments the MCP tools share

# A wing as the wing's reading tools take it: a wing file on the client's machine, or the product's example (`server.wing_text`).
# The suggestion after a wing's result (`materials` group, `/v1/wings/suggestion`) takes a wing the same way and may use this.
WING_FILE: dict[str, Any] = {"description": "The wing file (.toml) on this machine, by its full path, or example for Anisotropy's example wing",
                             "type": "string"}
# A wing as the shape tools take it: a file, the example, or the wing a shape preview answered (`server.wing_sent`).
WING_OR_AFTER: dict[str, Any] = {
    "anyOf": [{"type": "string"}, {"additionalProperties": True, "type": "object"}],
    "description": ("The wing: its wing file (.toml) on this machine by its full path, example for Anisotropy's example wing, or the wing_after "
                    "a preview_wing_shape_change returned, passed back as it came")}
QUESTION: dict[str, Any] = {"description": "The engineer's question, in their words", "maxLength": 2000, "minLength": 1, "type": "string"}

# The step tools' span and count words, the same for adding and taking plies out.
_PART = "the part, by name"
_ANGLE = "the ply angle in degrees, as the sentence writes it"
_COUNT = "the plies of the whole laminate as the sentence writes them, in digits or a word"
_FROM = "where along the half span it starts: root, or the place copied with its unit as the sentence writes it, a percentage of the half span (20%), a share of it (0.2) or a length (1 m), never converted; null for the root"
_TO = "where it ends: tip, or the place copied as from is; null for the tip"


def _wing_only(**properties: dict[str, Any]) -> dict[str, Any]:
    """An input whose arguments are all required, in order: the wing and what follows it."""
    return {"properties": properties, "required": list(properties), "type": "object"}


# One change to a wing's shape (ADR-0150), as `preview_wing_shape_change` takes a list of them: `server.WingShapeChange`'s schema.
_NUMBER_OR_WORDS = [{"type": "number"}, {"type": "string"}, {"type": "null"}]
WING_SHAPE_CHANGE: dict[str, Any] = {
    "additionalProperties": False,
    "description": "One change to a wing's shape (ADR-0150), as the API's wing shape tools take it.",
    "properties": {
        "action": {"description": ("set: the size set to value. scale: the size times factor. add: value, signed, added to the size. feature: the "
                                   "ribs turned on (with sizes {\"rib_spacing\": ...}) or off. add_rib: a rib at a place. remove_rib: rib number rib. "
                                   "move_rib: rib number rib to at, or by a signed amount"),
                   "enum": ["set", "scale", "add", "feature", "add_rib", "remove_rib", "move_rib"], "type": "string"},
        "size": {"anyOf": [{"maxLength": 40, "type": "string"}, {"type": "null"}], "default": None,
                 "description": ("For set, scale and add: a size's key as read_wing_shape names it (half_span, span, chord, airfoil, front_spar, "
                                 "rear_spar, front_cap_width, rear_cap_width, rib_spacing)")},
        "value": {"anyOf": _NUMBER_OR_WORDS, "default": None,
                  "description": ("For set: the new size (the airfoil by its NACA name, naca-4412); for add: the amount, negative to take away. "
                                  "As the engineer wrote it")},
        "unit": {"anyOf": [{"maxLength": 20, "type": "string"}, {"type": "null"}], "default": None,
                 "description": ("The unit the engineer wrote (mm, m, in, ft, or % for a share of the chord or of the half span); leave out for "
                                 "the file's own. Never convert")},
        "factor": {"anyOf": _NUMBER_OR_WORDS, "default": None,
                   "description": "For scale: the factor above 0 other than 1 (1.2 for 20 % larger, 0.5 for half)"},
        "feature": {"anyOf": [{"const": "ribs", "type": "string"}, {"type": "null"}], "default": None, "description": "For feature: ribs"},
        "on": {"anyOf": [{"type": "boolean"}, {"type": "null"}], "default": None,
               "description": "For feature: true to turn the ribs on, false to take them away"},
        "sizes": {"anyOf": [{"additionalProperties": {"anyOf": [{"type": "number"}, {"type": "string"}]}, "maxProperties": 4, "type": "object"},
                            {"type": "null"}], "default": None,
                  "description": ("For feature on, on a wing without ribs: {\"rib_spacing\": the spacing the engineer stated, a number}, its "
                                  "unit in unit; none is chosen for them")},
        "rib": {"anyOf": [{"maximum": 1001, "minimum": 1, "type": "integer"}, {"type": "null"}], "default": None,
                "description": "For remove_rib and move_rib: the rib's number from the root, as read_wing_shape lists it"},
        "at": {"anyOf": _NUMBER_OR_WORDS, "default": None,
               "description": "For add_rib and move_rib: the place, a length from the root with unit, or a share of the half span with %"},
        "by": {"anyOf": _NUMBER_OR_WORDS, "default": None,
               "description": "For move_rib: a signed amount to move the rib by, toward the tip if positive, with unit"},
    },
    "required": ["action"],
    "type": "object",
}

TOOLS: tuple[Tool, ...] = (
    # ------------------------------------------------------------------------------- the wing planner's steps (`planner_kinds.py`)
    Tool(group="wing", name="add_plies", kind="changes", fits=WING_KINDS, doors=PLANNER, carries="add_plies",
         words=("Add plies of one angle to one part of the wing over a stretch of the half span (the whole span when the sentence names "
                "none). A laminate stays symmetric: plies go in pairs, one each side of its middle, or one on each face of a sandwich."),
         takes={"part": _PART, "angle": _ANGLE, "count": _COUNT, "from": _FROM, "to": _TO,
                "placement": "beside the plies of the same angle, or at the middle of the laminate; null for beside"}),
    Tool(group="wing", name="remove_plies", kind="changes", fits=WING_KINDS, doors=PLANNER, carries="remove_plies",
         words=("Take plies of one angle out of one part of the wing over a stretch of the half span (the whole span when the sentence "
                "names none), the ones nearest the middle, in pairs."),
         takes={"part": _PART, "angle": _ANGLE, "count": _COUNT, "from": _FROM, "to": _TO}),
    Tool(group="wing", name="analyze", kind="starts_run", fits=WING_KINDS, doors=PLANNER,
         words=("Work the wing as it then stands by the hand calculation: every flight case, its margins, mass, tip deflection and "
                "frequencies, in a moment.")),
    Tool(group="wing", name="check", kind="starts_run", fits=WING_KINDS, doors=PLANNER,
         words=("Run the finite element check of the wing as it then stands, beside the hand calculation: a background job of a minute or "
                "so, counted among the day's analyses.")),
    Tool(group="wing", name="answer", kind="reads", fits=WING_KINDS, doors=PLANNER,
         words="Answer a question about the result of the hand calculation or the check, from the result's own values, after it.",
         takes={"question": "the engineer's question about the result, in one short sentence"}),
    # ---------------------------------------------------------------------- the MCP server's wing tools (`server.py`, written by hand)
    Tool(group="wing", name="read_wing", kind="reads", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/analyze"),
         words=("The wing as the engine reads its file: its title, units, geometry, material and the strengths' basis, each part's half stack "
                "(the outer half of a symmetric laminate; a sandwich's is one face) and its zones along the span, the design rule limits and the "
                "flight envelope. Read it to say what the wing is before answering about it."),
         input=_wing_only(wing=WING_FILE)),
    Tool(group="wing", name="wing_results", kind="reads", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/analyze"),
         words=("The wing's hand calculation: whether it passes the flight cases run, what governs and where, each check's lowest margin at "
                "ultimate load with its case and place and, for a ply check, its ply's stresses at limit load, the largest tip deflection and twist, "
                "the mass and stiffness, the first bending frequency, divergence and aileron reversal, and the cases that wait for inputs. Margins "
                "are on the strengths wing_strengths lists."),
         input=_wing_only(wing=WING_FILE)),
    Tool(group="wing", name="wing_rules", kind="reads", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/analyze"),
         words=("The design rules judged on each layup of the wing and at each ply drop along the span: the 10 % rule, plies of one angle in a "
                "row, balance, symmetry, plies ending at one place, the ply drop ratio and the outside ply over the drop, each met or not with the "
                "wing's own sentence, and the limits the wing sets."),
         input={"properties": {"wing": WING_FILE,
                               "part": {"anyOf": [{"enum": ["skin", "spar", "cap", "rib"], "type": "string"}, {"type": "null"}], "default": None,
                                        "description": "skin, spar (the webs), cap (the spar caps) or rib; leave out for every part"}},
                "required": ["wing"], "type": "object"}),
    Tool(group="wing", name="wing_strengths", kind="reads", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/analyze"),
         words=("The ply strengths the wing's margins use: the material, the basis (B-basis from the material's public qualification report, or "
                "test means, which are not design values), the dataset, the report, and each strength in the file's stress unit with its basis "
                "(B-basis or B-estimate), its value in the report's unit and the report's page and link. Every part uses the one ply material."),
         input=_wing_only(wing=WING_FILE)),
    Tool(group="wing", name="search_wing_references", kind="reads", fits=WING_KINDS, doors=MCP,
         route=Route("POST", "/v1/workspace/theory-sections"),
         words=("The sections of Anisotropy's pages a question's words find: the wing's theory and three reference pages written in our own "
                "words, design rules for laminates, the test methods behind a strength and allowables, each section ending with its sources. For "
                "why, how, a rule's purpose, a test method or a basis. A section explains; its numbers are not the wing's."),
         input=_wing_only(question=QUESTION)),
    Tool(group="wing", name="preview_wing_change", kind="checks", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/changes"),
         words=("Preview a change of plies on the wing, never applied: the engine makes it on a copy of the wing file (splitting the part into "
                "zones where it covers a stretch) and works the wing as it is and as changed. Returns the change in one sentence with the stacks it "
                "gives, the summary before and after (the lowest margin and where, each check's lowest margin, mass, tip deflection, first bending "
                "frequency, the strengths' basis), the design rules of the part changed, and the part's table as changed."),
         input={"properties": {
             "wing": WING_FILE,
             "action": {"description": "add_plies or remove_plies", "enum": ["add_plies", "remove_plies"], "type": "string"},
             "part": {"description": "skin, spar (the webs) or spar_caps", "enum": ["skin", "spar", "spar_caps"], "type": "string"},
             "angle": {"description": "The plies' angle in degrees from the span, e.g. 0, 45, -45, 90", "maximum": 180, "minimum": -90,
                       "type": "number"},
             "count": {"description": ("Plies of the whole laminate, both halves: 2 is one each side of the middle (one on each face of a sandwich). "
                                       "Always even"), "maximum": 40, "minimum": 2, "type": "integer"},
             "start": {"default": 0.0, "description": "Where the change starts, as a fraction of the half span from the root: 0 is the root",
                       "exclusiveMaximum": 1, "minimum": 0, "type": "number"},
             "end": {"default": 1.0, "description": "Where it ends, as a fraction of the half span: 0.4 is 40 % span, 1 the tip", "exclusiveMinimum": 0,
                     "maximum": 1, "type": "number"},
             "placement": {"default": "beside", "description": ("beside: next to the plies of that angle nearest the outside (the default); middle: "
                                                                "at the middle of the laminate"), "enum": ["beside", "middle"], "type": "string"}},
             "required": ["wing", "action", "part", "angle", "count"], "type": "object"}),
    Tool(group="wing", name="read_wing_shape", kind="reads", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/shape-map"),
         words=("Read a wing's shape as CAD makes it: each size with the names it is asked by, its unit and its value (the span and the spars' "
                "places from the leading edge worked out by the engine), the airfoil, the ribs by number from the root, the spar caps and the zones "
                "the plies fill, the parts the shape is built of, the hand calculation's summary, and what the engine, the shape and the hand "
                "calculation say of it (judged). Nothing is kept."),
         input=_wing_only(wing=WING_OR_AFTER)),
    Tool(group="wing", name="preview_wing_shape_change", kind="checks", fits=WING_KINDS, doors=MCP, route=Route("POST", "/v1/wings/shape-changes"),
         words=("Preview changes to a wing's shape, never applied: a size set, scaled or added to, the airfoil set, a rib added, moved or removed, "
                "or the ribs turned on or off, every change made by the engine on a copy of the wing file or none, with the reason for each refused "
                "one. Returns the lines of what changed, what the engine, the shape and the hand calculation say of the wing after (judged), the "
                "hand calculation's summary before and after, the shape after and the wing after."),
         input={"$defs": {"WingShapeChange": WING_SHAPE_CHANGE},
                "properties": {"wing": WING_OR_AFTER,
                               "changes": {"description": "The changes, made in order", "items": {"$ref": "#/$defs/WingShapeChange"},
                                           "maxItems": 24, "minItems": 1, "type": "array"}},
                "required": ["wing", "changes"], "type": "object"}),
)
