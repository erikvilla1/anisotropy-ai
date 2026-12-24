"""The tool list's `repair` group (ADR-0183 amendment 3): a stepped patch repair's tools, each defined once.

- The repair planner's steps (ADR-0144 build step 5, ADR-0136): the engine's changes (`describe`, `set`, the five step changes, and
  `hold`, `gauge` and `weave`, three typed descriptions, ADR-0219), the
  `sweep`, its `use_pick`, the slice's `solve`, the `bond` followed until it lets go, the `plies` carried until plies and bond cannot hold
  the load (a job the page starts and follows, ADR-0141), and the `answer`. Each is carried by its plan's
  approval (`carries`: the engine's `RepairChange` action, or the run the approval starts), so it names no route of its own.
  `planner_kinds.REPAIR_TOOL_WORDS` is made from these words, so the planner shows them as they were before the move, byte for byte.
- Five of those step changes are also the first draft's (`draft.py`), which shows them in its own words today (`words_for["draft"]`):
  one tool each, with both wordings kept until a change proved by both doors' question banks makes them one.
- The MCP server's ten repair tools (ADR-0107 amendment 2, ADR-0151; the bond's and the plies' runs, ADR-0183 amendment 7): their words are each tool's description as a client was shown it
  before the move, with its whitespace made single spaces, and their input is the schema the server's signature gives (its titles
  aside). The server writes each tool's body itself (`route.body` is None), so its code stays until the MCP tools are generated;
  `mcp-server/tests/test_repair_tool_list.py` holds every description and schema of the server to its entry here.

A repair's tools fit the repair page's repair alone: a repair on one wall of a part read from a STEP file is the part group's
`repair_part_wall` (ADR-0176). What a describe step may state (its paths, `planner_kinds.PATH_WORDS`) is the engine's `STATED_PATHS`
in the model's words, not a tool, and stays beside the planner.
"""

from __future__ import annotations

from typing import Any

from ..tool_list import Route, Tool

FITS = ("repair",)
PLANNER = ("repair_planner",)
PLANNER_AND_DRAFT = ("repair_planner", "draft")
MCP = ("mcp",)


def _step(name: str, kind: str, carries: str | None, words: str, takes: dict[str, str], *, draft: str | None = None) -> Tool:
    """One step of the repair planner; with `draft`, also one of the first draft's, in the draft's own words (it takes no argument
    words there: the draft's step words say what it takes)."""
    return Tool(group="repair", name=name, kind=kind, fits=FITS, doors=PLANNER_AND_DRAFT if draft else PLANNER, words=words, takes=takes,
                carries=carries, words_for={"draft": draft} if draft else {}, takes_for={"draft": {}} if draft else {})


STEPS: tuple[Tool, ...] = (
    _step("describe", "changes", "describe",
          "State the repair, or any part of it, as the sentence describes it in values (ADR-0136 amendment 2): its units, whether "
          "the patch is flush or bonded on top, the material and plies of the laminate, of the patch and of the cover plies, the "
          "steps (how many, the plies in each, their lengths), the hole, the panel, the adhesive and the load. A value the sentence "
          "leaves out is kept as the repair holds it, and is asked for where no repair is stated yet; a material stated is a new one, and one typed by its constants states its "
          "ply thickness with them.",
          {"stated": "one entry for each value: its path on offer, the value as the sentence writes it (a number, a count in digits "
                     "or a word, a choice by its name on offer, a library material's name as written, or a typed material's name), "
                     "and the unit written beside a number, or an empty string; a list (a layup's angles, the steps' lengths) is one "
                     "entry for each item, in order"}),
    _step("set", "changes", "set",
          "Set one quantity of the repair to a value: the step length, the bondline's thickness, the load per unit width, the damage's "
          "diameter, the cover plies' overlap or the patch's overlap.",
          {"quantity": "the quantity, by name", "value": "the value as the sentence writes it", "unit": "the unit written beside it, or null"}),
    _step("add_steps", "changes", "add_steps",
          "Add steps to the repair, each one more group of plies cut; a patch whose plies are listed needs the angles of the new "
          "plies.",
          {"count": "how many steps, as written, in digits or a word", "angles": "the angles of the new plies as the sentence writes them, "
                                                                                "one angle alone where it gives every ply the same one (\"all at 0 degrees\"), or null"},
          draft="Steps added to a repair: count; and angles for the new plies where the patch's plies are listed, "
                "one angle alone where the sentence gives every ply the same one (\"all at 0 degrees\")."),
    _step("remove_steps", "changes", "remove_steps", "Take steps away from the repair.",
          {"count": "how many steps, as written, in digits or a word"},
          draft="Steps taken away from a repair: count."),
    _step("set_steps", "changes", "set_steps", "Make the number of steps a given number.",
          {"count": "the number of steps, as written", "angles": "the angles of any new plies as written, "
                                                             "one angle alone where it gives every ply the same one (\"all at 0 degrees\"), or null"},
          draft="A repair's number of steps set: count; and angles as for steps added, where that makes more steps than the template has."),
    _step("regroup", "changes", "regroup", "Group the same plies in steps of a given number of plies each.",
          {"count": "the plies in each step, as written"},
          draft="The repair's plies regrouped so each step has count plies."),
    _step("regroup_steps", "changes", "regroup_steps", "Cut the same plies in a given number of equal steps.",
          {"count": "the number of steps, as written"},
          draft="The repair's plies regrouped into count steps."),
    # How a strip is held, what its gauge reads and how a ply's fibres run, each a typed step (ADR-0219): the engine's own description
    # of those paths, so the one model can call the same three steps later
    _step("hold", "changes", "describe",
          "Say how the panel is held under its load: gripped at its two ends, as in a test machine, free to bend between them (a strip "
          "only), or flat on its back face, as on its structure. With the grips, the length free between them is the panel's length; "
          "held flat again, its gauge goes with the grips.",
          {"choice": "ends (gripped at its two ends) or flat (on its back face)", "value": "the length free between the grips as the "
           "sentence writes it, or null", "unit": "the unit written beside it, or null"}),
    _step("gauge", "changes", "describe",
          "Read the strain over a gauge centred on the repair of a strip gripped at its ends, as its test reads it (an extensometer's or a "
          "strain gauge's length): with it the solve reads the strain over the gauge and the modulus a test reads.",
          {"value": "the gauge's length as the sentence writes it", "unit": "the unit written beside it, or null",
           "choice": "the face it reads: back (the laminate's own face) or front (the repair's side), or null when the sentence names none"}),
    _step("weave", "changes", "describe",
          "Say how the fibres of the laminate's, the patch's or the cover plies' material run: a unidirectional tape or a woven fabric. "
          "A library material's record says its own, and a weave against it is refused; a typed ply's weave changes which fracture "
          "energies it states.",
          {"table": "parent (the laminate), patch or cover", "choice": "tape or woven"}),
    _step("sweep", "starts_run", "sweep",
          "Work the repair by hand over a range of one quantity, or at the values the sentence lists for it (the step length, the bondline's thickness, the cover plies' or the "
          "patch's overlap, or the number of steps the same plies are grouped in). With a load named it picks, by its own rule, the "
          "smallest repair whose adhesive is still elastic at that load.",
          {"quantity": "the quantity to vary, by name: the step length when the sentence names none", "start": "the range's start as written, or null",
           "end": "the range's end as written, or null",
           "values": "the values themselves, each as written, where the sentence lists them in place of a range (8, 10 or 15 mm); or an empty list",
           "unit": "the unit of the range or of the values as written, or null",
           "load": "the load per unit width the adhesive is to stay elastic at, as written, or null",
           "load_unit": "the unit written beside the load, or null"}),
    _step("use_pick", "changes", "use_pick",
          "Make the repair the sweep's pick, right after the sweep: the pick is the sweep's own, so this step takes no value.", {}),
    _step("solve", "starts_run", "solve",
          "Solve the slice of the repair as it then stands (a few seconds), a finite element model of it that checks the hand "
          "calculation: its bondline's shear and peel, its plies and what reaches its limit first; after use_pick, the pick held to "
          "the load the sweep named.",
          {"cut_faces": "whether the adhesive on the cut faces of a flush repair carries load (bonded) or not (open); null for open"}),
    _step("bond", "starts_run", "bond",
          "Follow the repair's bond past its elastic limit until it lets go (up to a minute or so): the load where it first softens "
          "and where it lets go. Not for the elastic limit load itself, which the hand calculation gives.", {}),
    _step("plies", "starts_run", "plies",
          "Carry the repair until its plies and its bond together cannot hold the load (a run of minutes the page follows): the largest "
          "load it holds in this model, the smallest it does not, and what had failed at the largest, a ply's fibres, a ply's matrix or "
          "the bond. For what the whole repair carries or what fails first, plies or bond; the bond alone is the bond step.", {}),
    _step("answer", "reads", None,
          "Answer a question about the result of the sweep, the solve, the bond or the plies' run, from the result's own values, after it.",
          {"question": "the engineer's question about the result, in one short sentence",
           "form": "what the answer should look like to the engineer: number (a value, or a few of them, and where), curve (how a value runs "
                   "along the bond or over a range: along, distribution, profile, plot, against), comparison (two or more cases side by "
                   "side: which is better, one against the other), explanation (why something is so, or what it means)"}),
)

# ------------------------------------------------------------------------------------------------------------- the MCP server's tools

REPAIR_FILE = ("The repair file (.toml) on this machine, by its full path, or example for Anisotropy's example of a flush stepped repair, "
               "or example-external for its example of a patch bonded on top")
REPAIR = {"description": REPAIR_FILE, "type": "string"}
UNIT = {"maxLength": 20, "type": "string"}
COUNT = {"maximum": 40, "minimum": 1, "type": "integer"}
POSITIVE = {"exclusiveMinimum": 0, "type": "number"}
NUMBER = {"type": "number"}


def _or_none(schema: dict[str, Any], description: str) -> dict[str, Any]:
    """An argument a client may leave out, as the server's signature types it (`X | None = None`)."""
    return {"anyOf": [schema, {"type": "null"}], "default": None, "description": description}


def _input(required: list[str], defs: dict[str, Any] | None = None, **properties: dict[str, Any]) -> dict[str, Any]:
    """An MCP tool's input as the server's signature gives it, its titles aside."""
    found: dict[str, Any] = {"$defs": defs} if defs else {}
    return {**found, "properties": properties, "required": required, "type": "object"}


SHAPE_CHANGE = {
    "additionalProperties": False,
    "description": "One change to a repair's shape (ADR-0151), as the API's repair shape tools take it.",
    "properties": {
        "action": {"description": "set: the size set to value. scale: the size times factor. add: value, signed, added to the size. add_steps, "
                                  "remove_steps: count steps more or fewer. set_steps: the number of steps is count. regroup: the same plies "
                                  "in steps of count plies each. regroup_steps: the same plies in count steps. feature: the feature turned on "
                                  "or off",
                   "enum": ["set", "scale", "add", "feature", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"], "type": "string"},
        "size": _or_none({"maxLength": 40, "type": "string"},
                         "For set, scale and add: a size's key as read_repair_shape names it (panel_length, step_length, damage, ...)"),
        "value": _or_none(NUMBER, "For set: the new size; for add: the amount, negative to take away. As the engineer wrote it"),
        "unit": _or_none(UNIT, "The unit the engineer wrote (mm, in, ...); leave out for the repair file's own. Never convert"),
        "factor": _or_none(NUMBER, "For scale: the factor above 0 other than 1 (1.2 for 20 % larger, 0.5 for half)"),
        "count": _or_none(COUNT, "For the steps' actions: how many steps, or plies in each step for regroup"),
        "angles": _or_none({"items": NUMBER, "maxItems": 40, "minItems": 1, "type": "array"},
                           "The angles of new plies, in degrees, as the engineer stated them: a new step's where the patch's plies are "
                           "listed, or the cover plies' (lowest first) when they are turned on"),
        "feature": _or_none({"enum": ["cover", "strip"], "type": "string"},
                            "For feature: cover (a flush repair's cover plies) or strip (a patch bonded on top made a band across the panel)"),
        "on": _or_none({"type": "boolean"}, "For feature: true to turn it on, false to turn it off"),
        "sizes": _or_none({"additionalProperties": NUMBER, "maxProperties": 4, "type": "object"},
                          "For the cover turned on: {\"cover_overlap\": how far they reach past the widest cut}, as the engineer stated it"),
    },
    "required": ["action"],
    "type": "object",
}


def _mcp(name: str, kind: str, path: str, words: str, input: dict[str, Any], method: str = "POST") -> Tool:
    """One of the MCP server's repair tools: written by hand there, so the list names its route and not the body it makes."""
    return Tool(group="repair", name=name, kind=kind, fits=FITS, doors=MCP, words=words, input=input, route=Route(method, path))


MCP_TOOLS: tuple[Tool, ...] = (
    _mcp("read_repair", "reads", "/v1/repairs/analyze",
         "The repair as the engine reads its file: its kind (flush in a stepped cut, or a patch bonded on top), units, the laminate and its "
         "layup, the damage, the steps, the patch, the cover plies, the adhesive, the panel and the load, with the sizes they work out to (the "
         "depth of the cut, the plies removed and left, the patch's and the repair's width). Read it to say what the repair is.",
         _input(["repair"], repair=REPAIR)),
    _mcp("repair_results", "reads", "/v1/repairs/analyze",
         "The repair's bondline worked by hand: the largest shear stress in the adhesive under the load stated, the step and the end it is at, "
         "the force the patch carries at the inner end of each step, and the load at which the adhesive reaches its elastic limit in shear. "
         "With solve, the solved slice beside it: the largest shear and peel stress and where, the first ply to reach a strength, and which "
         "comes first as the load grows; the adhesive's two strengths; and the working, each limit's relation with the numbers put in as the "
         "repair's page writes it (ADR-0160). None of these is the repair's strength or a failure load.",
         _input(["repair"], repair=REPAIR,
                solve={"default": False, "description": "true also solves the slice through the repair (a few seconds): the peel stress, "
                                                        "each ply's check and what reaches its limit first. Leave false for the hand "
                                                        "calculation alone", "type": "boolean"})),
    _mcp("preview_repair_change", "checks", "/v1/repairs/changes",
         "Preview one change to the repair, never applied: the engine makes it on a copy of the repair file and works the repair by hand as it "
         "is and as changed. Returns the change in one sentence and, before and after, the steps, the repair's width, the load, the largest "
         "shear stress in the adhesive and where, and the load at the adhesive's elastic limit.",
         _input(["repair", "action"], repair=REPAIR,
                action={"description": "set: one quantity to a value. add_steps, remove_steps: count steps more or fewer. set_steps: the "
                                       "number of steps is count. regroup: the same plies in steps of count plies each. regroup_steps: the "
                                       "same plies cut in count steps",
                        "enum": ["set", "add_steps", "remove_steps", "set_steps", "regroup", "regroup_steps"], "type": "string"},
                quantity=_or_none({"enum": ["step_length", "bondline", "load", "damage", "cover_overlap", "patch_overlap"], "type": "string"},
                                  "For set: step_length, bondline (the adhesive's thickness), load (per unit width), damage (its "
                                  "diameter), cover_overlap (a flush repair's cover plies) or patch_overlap (a patch bonded on top)"),
                value=_or_none(NUMBER, "For set: the value, as the engineer wrote it"),
                unit=_or_none(UNIT, "The unit the engineer wrote the value in (mm, in, N/mm, lb/in, ...); leave out when none was written "
                                    "and the file's own unit is meant. Never convert"),
                count=_or_none(COUNT, "For the steps' actions: how many steps, or plies per step for regroup"),
                angles=_or_none({"items": NUMBER, "maxItems": 40, "type": "array"},
                                "For add_steps or set_steps where the patch's plies are listed: the angles of a new step's plies, in degrees"))),
    _mcp("sweep_repair", "reads", "/v1/repairs/sweeps",
         "Work the repair by hand at every value of one quantity, about 25 of them: each row is a whole repair, with its width, its largest "
         "shear stress in the adhesive and the load at the adhesive's elastic limit. With a load, the pick is the smallest repair whose "
         "adhesive is still elastic at it (the nearest to the repair as it stands when the quantity leaves the width alone), and that pick is "
         "solved as a slice: `check` says what the slice gives and whether it holds the pick. Nothing is applied.",
         _input(["repair", "quantity"], repair=REPAIR,
                quantity={"description": "What is varied: step_length, bondline (the adhesive's thickness), cover_overlap, patch_overlap, or "
                                         "steps (the same plies cut in every number of steps that divides them)",
                          "enum": ["step_length", "bondline", "cover_overlap", "patch_overlap", "steps"], "type": "string"},
                start=_or_none(POSITIVE, "The range's first value, with end; leave both out for a fifth of the value to twice it"),
                end=_or_none(POSITIVE, "The range's last value"),
                unit=_or_none(UNIT, "The unit the range was written in; leave out for the file's own"),
                load=_or_none(POSITIVE, "The load per unit width the adhesive is to stay elastic at, when the engineer names one: the sweep "
                                        "then picks the smallest repair that does"),
                load_unit=_or_none(UNIT, "The unit the load was written in (N/mm, lb/in, ...); leave out for the file's own"))),
    _mcp("follow_repair_bond", "starts_run", "/v1/repairs/bond",
         "Follow the repair's bond past the adhesive's elastic limit until it lets go, in our own solver of the slice (about ten seconds, at "
         "most two minutes): the load where the bond first softens and where, the load at which it lets go in this model with how much of "
         "it had softened and parted, and the checks of the model. Only when the engineer asks what happens past the elastic limit (where "
         "the bond softens, lets go or fails); the elastic limit load is repair_results' own answer. The plies are not checked for damage, "
         "so the load at which it lets go is not the repair's strength. Nothing is applied.",
         _input(["repair"], repair=REPAIR)),
    _mcp("carry_repair_plies", "starts_run", "/v1/repairs/plies",
         "Start a run that carries the repair until its plies and its bond together cannot hold the load (minutes): each ply may break "
         "across its fibres or crack along them, each over its fracture energy, beside the bond. Returns its job_id at once: follow it with "
         "repair_plies_job until it is done, refused or stopped. Its answer is the largest load the repair holds in this model, the smallest "
         "it does not and what had failed at the largest; read it with the spread a finer run gives. Only when the engineer asks what the "
         "repair carries, or what fails first, plies or bond. Nothing is applied.",
         _input(["repair"], repair=REPAIR,
                finer={"default": 0, "description": "How many steps finer than the run's own mesh (0, 1 or 2; each step's elements four "
                                                   "fifths of the one before): 1 beside a done run of 0 shows how far the load moves with "
                                                   "the mesh", "maximum": 2, "minimum": 0, "type": "integer"})),
    _mcp("repair_plies_job", "polls", "/v1/repairs/plies/{job_id}",
         "A run started by carry_repair_plies as it stands: queued, running with its stage, then done with its answer (the largest load "
         "held in this model, the smallest not held, what had failed, the bond's state), refused with the reason or stopped. Call it again "
         "while it is queued or running; never ask the engineer to ask again.",
         _input(["job_id"], job_id={"description": "The job_id carry_repair_plies gave", "maxLength": 64, "minLength": 1, "type": "string"}),
         method="GET"),
    _mcp("search_repair_references", "reads", "/v1/workspace/theory-sections",
         "The sections of Anisotropy's pages a question about a bonded repair finds: the theory of the stepped lap and of the solved slice, "
         "and the page Bonded repairs, written in our own words, each section ending with its sources. For why, how or what a thing is: why "
         "the shear stress peaks at the ends of a step, why a longer step stops helping, peel stress, why the elastic limit is not the "
         "strength, what a sweep's pick means; and Anisotropy's repair and joint knowledge: each kind of repair and bonded joint, how the "
         "load crosses it, how the repair states it, its usual mistake. A section explains; its numbers are not the repair's.",
         _input(["question"], question={"description": "The engineer's question, in their words", "maxLength": 2000, "minLength": 1,
                                        "type": "string"})),
    _mcp("read_repair_shape", "reads", "/v1/repairs/shape-map",
         "Read a repair's shape as CAD makes it: each size with the names it is asked by, its unit and its value; the counts (steps, plies in "
         "each step) and the changes that change them; the features its kind may have and which it has; the plies; what the sizes work out "
         "to by the engine (the widest cut and the repair across, the cut's depth, the plies cut and left, each step's radius); what the "
         "repair cannot have; and what the engine says of the shape (judged). Nothing is computed by you or kept.",
         _input(["repair"], repair=REPAIR)),
    _mcp("preview_repair_shape_change", "checks", "/v1/repairs/shape-changes",
         "Preview changes to a repair's shape, never applied: a size set, scaled or added to (the engine works the new size out), steps "
         "added, removed or regrouped, or a feature turned on or off, every change made on a copy or none, with the reason for each refused "
         "one. Returns the lines of what changed, what the engine says of the shape after (judged) and the shape after.",
         _input(["repair", "changes"], defs={"RepairShapeChange": SHAPE_CHANGE}, repair=REPAIR,
                changes={"description": "The changes, made in order", "items": {"$ref": "#/$defs/RepairShapeChange"}, "maxItems": 24,
                         "minItems": 1, "type": "array"})),
)

TOOLS: tuple[Tool, ...] = (*STEPS, *MCP_TOOLS)
