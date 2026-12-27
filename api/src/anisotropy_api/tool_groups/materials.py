"""The tool list's `materials` group (ADR-0183 amendment 1): the material library's tools, laminate theory's, the first draft's steps and the
suggestions, each defined once.

- The library (`GET /v1/materials`, `GET /v1/materials/{material_id}`): the MCP server's `list_materials` and `material_values`, written
  there by hand (`list_materials` adds what the coupon form's library takes, which no route answers), with their words here.
- The one search (`POST /v1/workspace/theory-sections`, `about="all"`, ADR-0211): `search_references`, the MCP server's by hand, for any
  project, the bonded and the bolted joint's too: every page of every subject, the library's materials in words only and our own worked examples, each
  with its source. A material found is described, never valued: its values stay with `material_values`.
- Laminate theory (`/v1/laminates/response`, `/v1/laminates/solve`, `/v1/laminates/prescribed-curvature`): called by the calculator and the
  chat's laminate mode, and listed so an agent's file can name them (slice 2); `solve_laminate` is the MCP server's too (ADR-0210), its
  answer carrying the Composite agent's self-checks and the skills they load. Each input names the keys
  its route's request takes and needs (`api/tests/test_tool_group_materials.py` holds the two equal) and its body sends each as given.
- The suggestions: a coupon's or a plate's (`/v1/workspace/suggestion`, the MCP server's `suggest_change`, by hand), a wing's and a
  repair's (`/v1/wings/suggestion`, `/v1/repairs/suggestion`, the pages' alone today, offered by no door yet).
- The first draft's steps (`draft.TOOL_WORDS`, ADR-0163): the typed shape changes the draft's model may write on a template, each carried
  as the change of that action the template's own shape route takes (`draft.change_of`). The repair's step changes (`add_steps`, ...) are
  the repair group's tools, shown by the draft in its own words (`words_for["draft"]`).

Every word is as its door showed it before the move (slice 1 changes no behaviour); `material_values` keeps "the engine", a word the
product never names (ADR-0091), where it stands (`tests/fixtures/tool-list/allowed-words/materials.json`) until the tool is generated.
"""

from __future__ import annotations

from typing import Any

from anisotropy_engine.units import units_of

from ..tool_list import Route, Tool
from .repair import REPAIR as REPAIR_FILE  # the searches' files, as the MCP server's repair and wing tools take them
from .wing import WING_FILE

ALL = ("coupon", "plate", "wing", "repair", "part")

# ------------------------------------------------------------------------------------------------- the material library

MATERIAL_ID = {"type": "string", "description": "A material_id from list_materials, e.g. im7-8552"}
DATASET = {"type": "string", "description": ("A dataset_id of that material; leave out for its primary dataset. A material tested cold, hot "
                                              "or hot and wet has a dataset for each environment (list_materials gives each one's environment)")}

LIBRARY: tuple[Tool, ...] = (
    Tool(group="materials", name="list_materials", kind="reads", fits=ALL, doors=("mcp",),
         words="The materials of Anisotropy's library, each with its dataset, the test environment its source measured it in (cold, room "
               "temperature, hot, or hot and wet after moisture uptake), its source's rights class, and whether a coupon setup can name it "
               "(the `library` row takes that id). Use material_values for a material's constants; for a part that runs hot and wet, name "
               "the dataset measured hot and wet.",
         input={"type": "object", "properties": {}, "required": []},
         route=Route(method="GET", path="/v1/materials")),
    Tool(group="materials", name="material_values", kind="reads", fits=ALL, doors=("mcp",),
         words="The values the engine would use for a library material, in SI units, each with the page of its source.",
         input={"type": "object", "properties": {"material_id": MATERIAL_ID, "dataset": DATASET}, "required": ["material_id"]},
         route=Route(method="GET", path="/v1/materials/{material_id}")),
    Tool(group="materials", name="search_references", kind="reads", fits=(*ALL, "joint", "bolted", "scarf", "plies"), doors=("mcp",),
         words=("One search of everything Anisotropy has written, for any project: the theory and reference pages of every subject, the "
                "library's materials described in words, our own worked examples, published finite element examples set up in our form, "
                "what each support and load means and how a part's setup states it, each kind of bonded repair and joint, published repairs "
                "worked or tested by others, and the named airfoils we hold, each result ending with its source. "
                "For why, how, what a thing is, a rule, a method, a test or a basis, which library material suits a use, how a like problem "
                "was worked, which support or load fits a part, which repair or joint fits and its usual mistake, or whether an airfoil is "
                "held. A material is described, never valued: its values come from material_values by its id. A result explains; its "
                "numbers are never the project's."),
         input={"type": "object", "properties": {"question": {"type": "string", "minLength": 1, "maxLength": 2000,
                                                              "description": "The engineer's question, in their words"}},
                "required": ["question"]},
         route=Route(method="POST", path="/v1/workspace/theory-sections")),
)

# ------------------------------------------------------------------------------------------------- laminate theory

SI_MATERIAL = {"type": "object", "description": (
    "The ply material: {\"library_id\": a library material's id such as im7-8552, \"dataset_id\": one of its datasets, or left out for "
    "its primary one} or its constants {\"E1_pa\", \"E2_pa\", \"G12_pa\": in pascals, \"nu12\", \"source_reference\": where they come "
    "from}")}
SI_PLIES = {"type": "array", "description": "The plies from the bottom face up, each {\"angle_deg\": counterclockwise from x to the fibres, "
                                            "\"thickness_m\": in metres}",
            "items": {"type": "object"}}


def _sent(input_: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """A body that sends each argument of the input as given, under its own key."""
    return {key: {"from": key} for key in input_["properties"]}


LAMINATE_RESPONSE_INPUT = {"type": "object", "properties": {
    "unit_system": {"type": "string", "enum": ["SI_BASE"], "description": "SI_BASE: pascals, metres, N/m and N*m/m"},
    "material": SI_MATERIAL,
    "plies": SI_PLIES,
    "loads": {"type": "object", "description": "The six resultants per unit width, every one given, zeros too: {\"Nx\", \"Ny\", \"Nxy\": in "
                                               "N/m, \"Mx\", \"My\", \"Mxy\": in N*m/m}"},
}, "required": ["unit_system", "material", "plies", "loads"]}

QUANTITY = "{\"value\": the number, \"unit\": the unit it was written in}"
LAMINATE_PROBLEM_INPUT = {"type": "object", "properties": {
    "title": {"type": "string", "maxLength": 200, "description": "A title for the problem, when the engineer gives one"},
    "material": {"type": "object", "description": (
        "The ply material: {\"library\": a library material's id, \"dataset\": one of its datasets or left out, \"strain_limits\": "
        "\"from-strengths\" only to ask for maximum strain} or the engineer's own {\"name\", \"E1\", \"E2\", \"G12\": each " + QUANTITY +
        ", \"nu12\": a number, \"F1t\", \"F1c\", \"F2t\", \"F2c\", \"F6\": all five strengths or none, \"source\": where the numbers come "
        "from, \"alpha1\", \"alpha2\": thermal expansion, together or not at all}")},
    "layup": {"type": "array", "description": "Every ply's angle in degrees, bottom face first, mirrored plies written out",
              "items": {"type": "number"}},
    "layup_notation": {"type": "string", "maxLength": 120, "description": "The layup as the engineer wrote it, such as [0/45/-45/90]s"},
    "ply_thickness": {"type": "object", "description": "Each ply's thickness, " + QUANTITY + "; left out only when the library dataset "
                                                       "records one"},
    "loads": {"type": "object", "description": "The six resultants per unit width, every one given, zeros too: {\"Nx\", \"Ny\", \"Nxy\", "
                                               "\"Mx\", \"My\", \"Mxy\"}, each " + QUANTITY + ". Nx, Ny and Nxy are forces per width, in "
                                               + ", ".join(units_of("N")) + "; Mx, My and Mxy are moments per width, in "
                                               + ", ".join(units_of("M")) + " (a zero moment too: N alone is no moment's unit)"},
    "f12_star": {"type": "number", "description": "Tsai-Wu's normalised interaction term, only when the engineer gives one"},
    "delta_T": {"type": "object", "description": "A uniform temperature change, " + QUANTITY + " (degC, K or degF); the material needs "
                                                 "alpha1 and alpha2"},
    "report_units": {"type": "string", "enum": ["SI", "mm-MPa", "US", "psi"], "description": "The units the answer is given in"},
}, "required": ["material", "layup", "loads", "report_units"]}

CURVATURE_INPUT = {"type": "object", "properties": {
    "unit_system": {"type": "string", "enum": ["SI_BASE"], "description": "SI_BASE: pascals, metres and N/m"},
    "stacking_order": {"type": "string", "enum": ["bottom_to_top"], "description": "The plies are listed from the bottom face up; reversing "
                                                                                    "the stack reverses the moments' signs"},
    "material": SI_MATERIAL,
    "plies": SI_PLIES,
    "forces": {"type": "object", "description": "The known in-plane resultants per unit width: {\"Nx\", \"Ny\", \"Nxy\": in N/m}"},
    "prescribed_curvature_per_m": {"type": "array", "description": "[kappa_x, kappa_y, kappa_xy] in 1/m, twist as engineering curvature; "
                                                                   "[0, 0, 0] holds the laminate flat",
                                   "items": {"type": "number"}},
}, "required": ["unit_system", "stacking_order", "material", "plies", "forces", "prescribed_curvature_per_m"]}

LAMINATES: tuple[Tool, ...] = (
    Tool(group="materials", name="laminate_response", kind="reads", fits=ALL, doors=(),
         words="Work a laminate by classical laminate theory in SI base units, from its ply material, its plies from the bottom face up "
               "and its six force and moment resultants per unit width: its A, B and D matrices, its mid-plane strains and curvatures, "
               "its stack described and its first ply to fail by each criterion its material's strengths allow.",
         input=LAMINATE_RESPONSE_INPUT,
         route=Route(method="POST", path="/v1/laminates/response", body=_sent(LAMINATE_RESPONSE_INPUT))),
    Tool(group="materials", name="solve_laminate", kind="reads", fits=ALL, doors=("mcp",),
         words="Solve a laminate problem stated with each value in the unit it was written in (the ply material from the library or by "
               "its constants, the angles from the bottom face up, the ply thickness, the six resultants per unit width and a temperature "
               "change when given): everything it determines in the units asked for, the stack described, the strength ratio by each "
               "criterion and the answer in words made from those numbers.",
         input=LAMINATE_PROBLEM_INPUT,
         route=Route(method="POST", path="/v1/laminates/solve", body=_sent(LAMINATE_PROBLEM_INPUT))),
    Tool(group="materials", name="laminate_moments_for_curvature", kind="reads", fits=ALL, doors=(),
         words="Find the three moments per unit width that hold a laminate at a curvature given, flat when all three are zero, under "
               "known in-plane resultants, in SI base units, with its mid-plane strains and a check that solving forward gives the "
               "curvature back.",
         input=CURVATURE_INPUT,
         route=Route(method="POST", path="/v1/laminates/prescribed-curvature", body=_sent(CURVATURE_INPUT))),
)

# ------------------------------------------------------------------------------------------------- the suggestions

# The coupon's and the plate's model as the MCP server takes it (its SHAPE_SETUP, the words of `suggest_change`'s argument).
SHAPE_SETUP = ("The model as the workspace keeps it: {\"form\": the coupon form's rows by key, each as text (\"length\": \"250\", "
               "\"ply_1\": \"0\", ..., one row a ply; a blank size is left to the standard and the software), \"plate\": {\"supports\": "
               "[...], \"loads\": [...], \"regions\": [...]}}; a coupon's lists are empty, and a setup_after from preview_shape_change is "
               "passed back as it came")
WING = {"type": "object", "description": "The wing, as the JSON object of a wing file in the file's own units, as the wing's page keeps it"}
REPAIR = {"type": "object", "description": "The repair, as the JSON object of a repair file in the file's own units, as the repair's page "
                                           "keeps it"}

SUGGESTIONS: tuple[Tool, ...] = (
    Tool(group="materials", name="suggest_change", kind="reads", fits=("coupon", "plate"), doors=("mcp",),
         words="The lowest margin of a coupon's or a plate's setup (the criterion that fails first, its R, the ply, its angle and mode, "
               "where) and one change to try next, which written rules offer and preview solves judge: plies added at the angle that "
               "carries the load, a weak ply turned, or the part made wider. The setup is solved as a preview first, so no result is "
               "needed; it needs the layup, the material and the load, and blank sizes are the standard's. Each candidate is solved as a "
               "preview on a copy, and the one that raises R the most is offered, or none with the reason. Nothing is applied.",
         input={"type": "object", "properties": {"setup": {"type": "object", "description": SHAPE_SETUP}}, "required": ["setup"]},
         route=Route(method="POST", path="/v1/workspace/suggestion")),
    Tool(group="materials", name="suggest_wing_change", kind="reads", fits=("wing",), doors=(),
         words="One change to try after a wing's result: pairs of plies added to the part of the wing whose check governs, over a stretch "
               "from the root, each worked on a copy by the hand calculation, and one offered (the lightest that makes a failing wing pass, "
               "else the most margin for each unit of mass added) or none with the reason; nothing is applied.",
         input={"type": "object", "properties": {"wing": WING}, "required": ["wing"]},
         route=Route(method="POST", path="/v1/wings/suggestion", body={"wing": {"from": "wing"}})),
    Tool(group="materials", name="suggest_repair_change", kind="reads", fits=("repair",), doors=(),
         words="One change to try after a repair's result: longer steps, one more step, a longer overlap or a thicker bondline (never past "
               "0.25 mm), each worked by hand on a copy, and one offered (past its first limit, the change that carries the load with the "
               "smallest repair; elastic, the largest rise) or none with the reason; nothing is applied.",
         input={"type": "object", "properties": {"repair": REPAIR}, "required": ["repair"]},
         route=Route(method="POST", path="/v1/repairs/suggestion", body={"repair": {"from": "repair"}})),
    # the bounded searches (ADR-0209): the MCP server's, written by hand there, so the list names its route and not the body it makes
    Tool(group="materials", name="search_repair_designs", kind="reads", fits=("repair",), doors=("mcp",),
         words="Search for better repairs within set bounds: the written rules of one suggestion (longer steps, one more step, a longer "
               "overlap, a thicker bondline up to 0.25 mm) applied round after round to the best repairs found, at most 40 worked by hand "
               "in at most 3 rounds, and the 3 best offered in rank (with a load, those still elastic at it first, the smallest across "
               "first), each with its changes in sentences, its first limit and its width; or none with the reason. Nothing is applied.",
         input={"type": "object", "properties": {"repair": REPAIR_FILE}, "required": ["repair"]},
         route=Route(method="POST", path="/v1/repairs/search")),
    Tool(group="materials", name="search_wing_designs", kind="reads", fits=("wing",), doors=("mcp",),
         words="Search for better wings within set bounds: pairs of plies at the angle the governing check needs, on the part it names, "
               "over a stretch from the root, applied round after round to the best wings found (each round reads its own governing "
               "check), at most 40 worked by the hand calculation in at most 3 rounds, and the 3 best offered in rank (a failing wing: "
               "those that pass first, the lightest first; a passing wing: the most margin per unit of mass), each with its ply changes in "
               "sentences, the mass and margin it adds; or none with the reason. Several seconds. Nothing is applied.",
         input={"type": "object", "properties": {"wing": WING_FILE}, "required": ["wing"]},
         route=Route(method="POST", path="/v1/wings/search")),
    Tool(group="materials", name="search_setup_designs", kind="reads", fits=("coupon", "plate"), doors=("mcp",),
         words="Search for better coupons or plates within set bounds: the written rules of one suggestion (plies added at the angle "
               "that carries the load, a weak ply turned, the part made 25 % wider) applied round after round to the best setups found, "
               "each judged by a preview solve, at most 40 in at most 3 rounds, and the 3 best offered in rank (a setup that fails at its "
               "load: those that hold first, the lightest first; one that holds: the most R per unit of mass added), each with its "
               "changes in lines, its R and the mass it adds; or none with the reason. A try is a preview solve, so a search takes from "
               "half a minute to minutes: it starts a search and answers it when done, or its id to ask again with. Nothing is applied.",
         input={"type": "object", "properties": {"setup": {"type": "object", "description": SHAPE_SETUP},
                                                 "search": {"type": "string", "description": "The id of a search started before, to ask "
                                                                                             "for it again; leave setup out then"}},
                "required": []},
         route=Route(method="POST", path="/v1/workspace/searches")),
)

# ------------------------------------------------------------------------------------------------- the first draft's steps

# The kinds of project a template is one of (`draft.PAGES`, with both repairs a repair), by the steps each template takes (`draft.ACTIONS`).
SHAPED = ("coupon", "plate", "wing", "repair")


def _step(name: str, fits: tuple[str, ...], words: str) -> Tool:
    """A step the first draft's model may write: a typed shape change, carried as the change of that action the template's own shape
    route takes (`draft.change_of`). The draft shows a step by its sentence alone; what it takes is the draft's one schema of arguments."""
    return Tool(group="materials", name=name, kind="changes", fits=fits, doors=("draft",), words=words, carries=name)


DRAFT_STEPS: tuple[Tool, ...] = (
    _step("set", SHAPED, "Set a size to a value: size, value as written and its unit as written beside it."),
    _step("scale", SHAPED, "Make a size a share larger or smaller: size and either percent (the percentage as written, with grow true for "
                           "longer, wider or bigger and false for shorter, narrower or smaller) or times (a multiple as written: a number, "
                           "or double, twice, triple or half)."),
    _step("add", SHAPED, "Add an amount to a size, or take it away: size, value as written (a minus sign to take away, when the words say "
                         "shorter, narrower or smaller) and its unit."),
    _step("feature", SHAPED, "Turn a feature of the template on or off: feature, on, and to turn one on its sizes, each as a size and a "
                             "value as written, with unit; the repair's cover plies take their angles too."),
    _step("add_rib", ("wing",), "A wing's rib added at a place along the half span: at, as written, with unit (a length from the root, or %)."),
    _step("remove_rib", ("wing",), "A wing's rib taken away: rib, its number counted from the root (the root's is 1)."),
    _step("move_rib", ("wing",), "A wing's rib moved: rib, and at (where to) or by (how far, signed), with unit."),
)

TOOLS: tuple[Tool, ...] = (*LIBRARY, *LAMINATES, *SUGGESTIONS, *DRAFT_STEPS)
