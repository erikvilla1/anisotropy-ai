"""The part agent's tools, each defined once (ADR-0177; `read_part_model`, ADR-0186): what a model may ask of a part read from a STEP file, as the API serves the list
(`GET /v1/part-tools`) and the MCP server registers it, one MCP tool per entry (`lib/part-tool-list.json`, written by
`scripts/export-part-tools.py`).

Each tool has its `name`, its `words` (one plain sentence a model reads), its `input` (the JSON schema of the arguments a model gives),
the `route` and `method` it calls, its `kind` (`reads`, `checks`, `starts_run`, `polls`) and, where it runs one of the part agent's
services, that `service` (an id of `part_services.SERVICES`).

The input is the outside model's view, and `body` says how the route's JSON body is made from it, key by key: `from` an argument as given;
`file` the file at an argument's path, read on the caller's machine and sent as base64 (never echoed back); `held` what the caller keeps
under the `part_id` that `read_part` answered (the part's map, or its file sent as base64), so a model never pastes a map or a file;
`value` a fixed value. A `{name}` in a route is the argument of that name. Every other key of the body is the route's own and is left out (a solve's
element size: the solve's own). `api/tests/test_part_tools.py` holds each body to its route's request, so the list cannot promise a key the
route does not take or leave out one it needs.

The planner's own step tools (`part_planner.TOOL_WORDS`) are plan steps, not routes, and stay apart: the planner is the API's own guarded
model call, so it is no tool here. A tool's arguments are each required, and none is of a union type (`api/tests/schema_limits.py`).
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from typing import Any, Literal

SCHEMA = "anisotropy.part-tool-list.v1"
KINDS = ("reads", "checks", "starts_run", "polls")
Kind = Literal["reads", "checks", "starts_run", "polls"]
STEP_SUFFIXES = (".step", ".stp")
STEP_MOST_BYTES = 5_000_000  # `schemas.STEP_LIMIT_BYTES`, the most a STEP file read here may have; the test holds the two equal
PART_ID = r"^p[1-9][0-9]{0,5}$"  # the ids the caller gives the parts it holds: p1, p2, ...
JOB_ID = r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$"
JOB_KINDS = ("solve", "design", "repair")  # a run's kind, as `part_job` takes it: /v1/part-solves, /v1/part-designs, /v1/part-repairs
REFERENCES = "part"  # the subject `POST /v1/workspace/theory-sections` searches for a part: its theory and the reference pages
SECTIONS = 3  # how many sections a question gets, as the wing's and the repair's references do

ABOUT = ("The part agent's tools, each defined once. `input` is what a model gives; `body` makes the route's JSON body "
         "from it, key by key: from (an argument as given), file (the file at an argument's path, read on the "
         "caller's machine and sent as base64), held (what the caller keeps under the part_id read_part answered: the part's map, or its "
         "file sent as base64), value (a fixed value). A {name} in a route is the argument of that name.")


@dataclass(frozen=True)
class PartTool:
    """One tool of the part agent, as the API serves it and the MCP server registers it."""

    name: str
    words: str
    kind: Kind
    service: str | None
    method: Literal["GET", "POST"]
    route: str
    input: dict[str, Any]
    body: dict[str, dict[str, Any]]

    def listed(self) -> dict[str, Any]:
        return asdict(self)


def _input(**properties: dict[str, Any]) -> dict[str, Any]:
    """An object of required arguments, none of a union type."""
    return {"type": "object", "properties": properties, "required": list(properties)}


STEP_PATH = {"type": "string", "minLength": 1, "maxLength": 4096,
             "description": "The part's STEP file (.step or .stp) on this machine, by its full path. It is read here and sent to be read; "
                            "its contents are never returned"}
PART = {"type": "string", "pattern": PART_ID, "description": "The part_id read_part returned for the part, such as p1"}
SETUP = {"type": "object", "description": (
    "The setup stated on the part's map, with the ids read_part's map gives (walls W1, W2, ...; an edge by its wall and its own id), and "
    "only what the engineer stated: {\"schema\": \"anisotropy.part-setup.v1\", \"regions\": [{\"id\": \"R1\", \"walls\": [\"W1\", ...], "
    "\"plies\": [{\"material\": a library material's id such as im7-8552, or the id of one of the setup's own materials, \"angle_degrees\": "
    "from -90 to 90, \"thickness_mm\": the ply's thickness}, ... listed from side A to side B], \"zero_degrees\": [x, y, z], the direction "
    "0 degrees points along, in the part's axes}], \"materials\": [{\"id\": \"M1\", \"name\": ..., \"E1_MPa\": ..., \"E2_MPa\": ..., "
    "\"G12_MPa\": ..., \"nu12\": ..., \"G13_MPa\" and \"G23_MPa\": optional, the transverse shear moduli, each left out taken as G12 and E2 / 3, \"strengths_MPa\": {\"F1t\", \"F1c\", \"F2t\", \"F2c\", \"F6\"} or left out, \"density_kg_m3\": "
    "optional, \"source\": optional}] only for a ply material the engineer states by its constants (without strengths the solve gives "
    "displacements and no strength ratio), \"supports\": [{\"id\": \"S1\", \"on\": [{\"wall\": \"W1\", \"edge\": \"E4\"}], \"holds\": "
    "\"clamped\" (every translation and turn), \"pinned\" (the translations) or \"simply supported\", or \"held\" with \"freedoms\": some of [\"x\", \"y\", \"z\", \"rx\", \"ry\", \"rz\"] only "
    "when the engineer holds an edge in some freedoms alone (a roller that only stops z: [\"z\"]), or \"symmetry\" with \"normal\": "
    "\"x\", \"y\" or \"z\" only when the engineer models part of a symmetric part and that edge lies on its plane of symmetry; any of "
    "them with \"moves_mm\": [x, y, z] only when the engineer moves those edges by a set amount, along translations it holds}], "
    "\"loads\": [{\"id\": \"L1\", \"is\": \"edge force\", \"on\": [{\"wall\": \"W1\", \"edge\": \"E2\"}], \"force_N\": [x, y, z], the "
    "total in newtons spread along the edges} or {\"id\": \"L2\", \"is\": \"point force\", \"wall\": \"W1\", \"at_mm\": [x, y, z], a "
    "point of that wall, \"force_N\": [x, y, z]} or {\"id\": \"L3\", \"is\": \"pressure\", \"on\": [\"W2\"], \"pressure_kPa\": the "
    "pressure in kilopascals, \"pushes_on\": \"side_a\" or \"side_b\", and \"distribution\": \"sine\" only for a pressure the "
    "engineer says varies as a sine over flat walls in one plane, the value at their middle} or {\"id\": \"L4\", \"is\": "
    "\"acceleration\", \"on\": [\"W1\", ...], "
    "\"acceleration_m_s2\": [x, y, z]} only when the engineer loads the part by its own weight or an acceleration (gravity [0, 0, -9.81] "
    "where the engineer says z is up; it needs every ply's density) or {\"id\": \"L5\", \"is\": \"edge moment\", \"on\": [{\"wall\": "
    "\"W1\", \"edge\": \"E2\"}], \"moment_N_mm\": [x, y, z], the total in N mm about the part's axes spread along the edges} only "
    "when the engineer puts a moment on edges], \"probes\": [{\"id\": \"P1\", \"wall\": \"W2\", \"at_mm\": "
    "[x, y, z], \"name\": optional, \"heights\": optional [{\"of_thickness\": a share from -0.5 (side B's face) to 0.5 (side A's "
    "face), 0 the middle} or {\"mm\": a height out of side A from the middle}, ...] only where the engineer asks the stress at a height "
    "through the thickness}] only when the engineer asks how far points move or what the stress is at a point (each one reads "
    "the displacement there, every ply's stress and strength ratio on both its faces, in its fibre axes and the wall's 0 and 90 degree "
    "directions, and the transverse shear, the lowest, the force and moment per width, and the stresses at each height asked), "
    "\"paths\": [{\"id\": \"A1\", \"wall\": \"W1\", \"from_mm\": [x, y, z], \"to_mm\": [x, y, z], \"points\": 2 to 201, 21 "
    "when left out, \"name\": optional}] only when the engineer asks how a value varies along a line (each point along it reads the "
    "displacement, the lowest strength ratio and the force and moment per width; a point in a hole reads as off the wall), "
    "\"pieces\": [{\"id\": \"C1\", \"wall\": \"W1\", "
    "\"edge\": \"E4\" or \"hole\": \"H2\", \"within_mm\": [[x0, y0, z0], [x1, y1, z1]], the box in the part's axes whose part of the "
    "edge or hole it is (left out, the whole of it), \"name\": optional}] only when the engineer holds or loads part of an edge or a hole "
    "(a clamp on part of an edge, a bolt bearing on half its hole), each then named in a support's or an edge force's on as "
    "{\"piece\": \"C1\"}, \"refine\": [{\"id\": \"F1\", \"wall\": \"W1\" with \"edge\": \"E2\" or \"hole\": \"H1\", or "
    "\"piece\": \"C1\", \"size_mm\": the element size there}] only when the engineer asks for a finer mesh along that edge, hole or "
    "piece alone, \"elements\": \"solid\" only when the engineer asks for solid elements, the stresses between plies (interlaminar "
    "shear or peel, delamination) or a wall too thick for a shell, and the walls are flat and join no other (each ply becomes a "
    "layer of bricks; for the stresses between plies an element size at most 15 ply thicknesses), \"analysis\": \"frequencies\" "
    "with \"modes\": 1 to 20 (6 when left out) only when the engineer asks for natural frequencies, mode shapes, resonance or "
    "vibration (then \"loads\": [] and no probes, paths or moving supports; it needs every ply's density), \"analysis\": "
    "\"buckling\" with \"modes\": 1 to 20 (4 when left out) only when the engineer asks whether or at what load the part "
    "buckles (the loads as for a static solve; shells only), \"analysis\": \"progressive\" only when the engineer asks "
    "what load the part finally carries, its ultimate or peak load, its load against displacement to failure, or how its plies "
    "fail one after another past the first (shells only; every ply's strengths; either the loads as for a static solve, at least "
    "one, which are raised, or no load at all and a support with \"moves_mm\", which pulls or pushes the part by that support as "
    "a test machine's grip does and needs \"law\": \"crack band\"; never loads and a moving support together), "
    "\"fracture_energies\": "
    "[{\"material\", \"fibre_tension_kj_m2\", \"fibre_compression_kj_m2\", \"matrix_mode_one_kj_m2\", \"matrix_mode_two_kj_m2\"}] "
    "with \"analysis\": \"progressive\" only when the engineer states a ply material's fracture energies (1 kJ/m^2 is 1 N/mm and "
    "1 lbf/in is 0.17513 kJ/m^2; where the check says none are known for a material, ask the engineer for its four), \"law\": "
    "\"crack band\" with \"analysis\": \"progressive\" only when the engineer asks for plies softened by their fracture energies, "
    "an ultimate load that does not hang on the element size, or a part pulled by a support that moves (a library material with "
    "published energies takes those; it runs longer than the default ply discount), \"connections\": [{\"id\": \"J1\", \"is\": \"bonded\", \"walls\": "
    "[the wall bonded to, the wall bonded on it], \"name\": optional, \"adhesive\": optional {\"thickness_mm\", "
    "\"shear_modulus_mpa\", \"poisson_ratio\", \"name\", \"shear_strength_mpa\", \"peel_strength_mpa\"}}] only when the map draws two "
    "flat, parallel walls one over the other, each at its mid-surface half their layups' thicknesses apart (and the adhesive's "
    "thickness), and the engineer says they are bonded (a doubler on a skin, a patch over a hole, a flange laid on a skin): the wall "
    "bonded on moves with the one under it where it lies over it, rigidly or through the adhesive layer stated (its values as the "
    "engineer or the adhesive's data sheet gives them; ask for them when the engineer wants the adhesive's stresses), so no support "
    "holds it, and "
    "\"criterion\": max_stress, max_strain, "
    "tsai_hill or tsai_wu only when the engineer names one (maximum stress without it), with \"f12_star\": Tsai-Wu's interaction term, "
    "a number strictly between -1 and 1, only with tsai_wu and as the engineer states it (ask for it when they do not)}. Every wall is in one region; a setup that "
    "check_part_setup or a run answered is passed back as it came")}
DESIGN = {"type": "object", "description": (
    "The design, each value as the engineer stated it, never chosen for them: {\"target_strength_ratio\": the lowest strength ratio every "
    "region must reach, from 1 to 100 (a safety factor or a margin is not one: ask), \"most_plies\": the most plies a region may have, a "
    "whole number from 2 to 64, \"material\": a library ply material's id such as im7-8552, \"ply_thickness_mm\": its ply's thickness, "
    "more than 0 and at most 2, \"angles_degrees\": the angles allowed of 0, 45, -45 and 90 (45 and -45 together), or null for all four, "
    "\"regions\": the ids of the setup's regions to design, or null for every region, \"dataset\": null for the library's own}")}
REPAIR = {"type": "object", "description": (
    "The repair, each value as the engineer stated it, never chosen for them: {\"wall\": the damaged wall's id, \"at\": {\"point_mm\": "
    "[x, y, z]} in the part's axes or {\"lowest_strength_ratio\": true} for the wall's weakest place, \"damage_diameter_mm\": the hole cut "
    "out, \"kind\": \"flush\" (stepped into the wall) or \"external\" (a patch bonded on top), \"cut_from\": \"side_a\" or \"side_b\", the "
    "side cut from or bonded on, \"steps\": a whole number, \"step_length_mm\": each step's length, \"plies_per_step\": a whole number, "
    "1 when not stated, \"cover\": null or, flush only, {\"angles_degrees\": [...], \"overlap_mm\": ...}, \"patch\": null or, external "
    "only, {\"angles_degrees\": [...], \"overlap_mm\": ..., \"shape\": \"round\" or \"strip\"}, \"adhesive\": {\"shear_modulus_MPa\": ..., "
    "\"thickness_mm\": ..., \"shear_strength_MPa\": ...}}")}

TOOLS: tuple[PartTool, ...] = (
    PartTool(
        name="read_part",
        words="Read a part from its STEP file on this machine into its part map (its bodies, its thin walls with their thickness, shape, "
              "size, edges and holes, how the walls join, and what could not be read), and keep it under a part_id that the other part "
              "tools take in place of the file and the map.",
        kind="reads", service=None, method="POST", route="/v1/part-maps",
        input=_input(step_path=STEP_PATH),
        body={"file_base64": {"file": "step_path", "suffixes": list(STEP_SUFFIXES), "most_bytes": STEP_MOST_BYTES}},
    ),
    PartTool(
        name="check_part_setup",
        words="Check a setup stated on a part that read_part read, without solving it: ready, or incomplete with every problem named "
              "where it is, with each region's thickness, in-plane stiffness and mass per area and each wall's mass.",
        kind="checks", service=None, method="POST", route="/v1/part-setups",
        input=_input(part_id=PART, setup=SETUP),
        body={"part_map": {"held": "map", "by": "part_id"}, "setup": {"from": "setup"}},
    ),
    PartTool(
        name="read_part_model",
        words="Read the whole model of a part that read_part read, with a setup stated on it, before acting on it, as an analyst's first "
              "look: the shape (walls, thicknesses, holes, joins, walls thick for a shell), each layup and the walls with none, the supports "
              "and loads with the total force and moment and whether the part can still move as a rigid body, the mesh the solve will "
              "make and the holes, curves or narrow walls it will be too coarse beside, what stops the solve, and a few plain sentences.",
        kind="reads", service=None, method="POST", route="/v1/part-readings",
        input=_input(part_id=PART, setup=SETUP),
        body={"part_map": {"held": "map", "by": "part_id"}, "setup": {"from": "setup"}},
    ),
    PartTool(
        name="solve_part",
        words="Start the static check of a part that read_part read, with a setup that checks ready: one linear static solve of its "
              "walls under the loads stated, a run of minutes that answers a job_id to follow with part_job, and once done the largest "
              "displacement, at each probe the displacement and every ply's stress through the thickness, along each path the "
              "values at its points, each wall's lowest strength ratio with the ply face there (its stresses along and across the "
              "fibres and in shear), its other low places and how much of its area is highly stressed, each wall's largest ply "
              "stresses (tension and compression along and across the fibres, and in-plane shear, each with its ply and place, and "
              "value_known false where it lies at a point force, a held edge's end or a joint, a singular point), the loads at first "
              "ply failure (every load times the lowest strength ratio), the supports' reactions, and each bond of a setup's connections "
              "(the area bonded, its nodes tied and left free, and that the stress where a rigid bond ends is a singular point; through an "
              "adhesive, the layer's largest shear, peel and press with their places, whether the elements there are fine enough to "
              "hold each peak and the size that would, and with its strengths stated the factor on the loads that brings it to one); a setup solved as solid layers adds, at each probe, the shear and peel between "
              "every two plies, and for each wall its largest stresses between plies, beside a support, a load or a free edge (a "
              "singular point) and away from them; a setup with \"analysis\": \"frequencies\" answers instead the lowest natural "
              "frequencies with the supports held and no load, each mode's frequency in Hz, where it moves most (across the wall or in "
              "its plane) and its effective mass share along x, y and z (the share of the part's mass a shake of the supports that "
              "way excites in it), and how much of the mass the modes found cover; a setup with \"analysis\": \"buckling\" answers "
              "the static answer and, beside it, the lowest factors that the loads times each would buckle the part at (a linear "
              "buckling factor, an upper bound for a real part), each with where it moves most, and the lowest factor of the loads "
              "reversed where one was found; a setup with \"analysis\": \"progressive\" answers the static answer and, beside it, "
              "the loads raised until the part can carry no more: with the crack band, each ply softens "
              "by its fracture energy over its element's size (law \"crack band\", the energies used and where they came from, "
              "whether the ultimate load is settled and, if not, the element size it needs), else each failed ply is discounted where "
              "it failed (law \"ply discount\"): the factor on the loads at the first ply failure (Hashin's) and at the ultimate "
              "load, why it stopped, and each failure in order with its factor, wall, ply, angle, mode (fibre or matrix, tension or "
              "compression) and place; a part pulled by a support that moves (no load, \"raised\": \"moves\") answers instead, for "
              "that support (\"moved\"), the force it puts on the part against its move from rest until the part has broken (the "
              "curve, in N and mm), the stiffness the part starts at, the first ply failure, the largest force and the move it is at, "
              "then the stages of failure in order, the first fibre failure, and whether the largest force settled on three meshes "
              "(and if not, where the break begins): say the largest force and the first damage first, then the curve.",
        kind="starts_run", service="static_check", method="POST", route="/v1/part-solves",
        input=_input(part_id=PART, setup=SETUP),
        body={"file_base64": {"held": "file", "by": "part_id"}, "part_map": {"held": "map", "by": "part_id"}, "setup": {"from": "setup"}},
    ),
    PartTool(
        name="study_part_mesh",
        words="Start a mesh study of a part that read_part read, with a setup that checks ready, when the engineer asks whether its mesh "
              "is fine enough or asks for a mesh or convergence study: the static check solved on three meshes, each finer everywhere "
              "by 1.5, a run of minutes that answers a job_id to follow with part_job as a solve, and once done the finest mesh's answer "
              "with its mesh_study: the lowest strength ratio and the largest displacement on each mesh, and every value read at a "
              "point (how far it moves and the stresses at each height asked), each with whether it settled and the error estimated "
              "left, is not settling as at a singular point, or is not known, and what the model leaves out beside the mesh (the "
              "transverse shear's estimate, what a second solver found).",
        kind="starts_run", service="static_check", method="POST", route="/v1/part-solves",
        input=_input(part_id=PART, setup=SETUP),
        body={"file_base64": {"held": "file", "by": "part_id"}, "part_map": {"held": "map", "by": "part_id"}, "setup": {"from": "setup"},
              "mesh_study": {"value": True}},
    ),
    PartTool(
        name="design_part_layup",
        words="Start a layup design of a part that read_part read, with a setup that checks ready: the lightest symmetric, balanced "
              "stack for each region that reaches the strength ratio stated within the most plies stated, solved again until it settles "
              "and checked by a last solve, a run of minutes that answers a job_id to follow with part_job.",
        kind="starts_run", service="layup_design", method="POST", route="/v1/part-designs",
        input=_input(part_id=PART, setup=SETUP, design=DESIGN),
        body={"file_base64": {"held": "file", "by": "part_id"}, "part_map": {"held": "map", "by": "part_id"}, "setup": {"from": "setup"},
              "design": {"from": "design"}},
    ),
    PartTool(
        name="repair_part_wall",
        words="Start a stepped repair of damage in one wall of a part that read_part read, with a setup that checks ready: one solve of "
              "the part finds the wall's largest in-plane load at the repair, and the repair is worked by hand there, giving the load at "
              "which its adhesive leaves its elastic range beside that load and never the repair's strength, a run of minutes that "
              "answers a job_id to follow with part_job.",
        kind="starts_run", service="repair", method="POST", route="/v1/part-repairs",
        input=_input(part_id=PART, setup=SETUP, repair=REPAIR),
        body={"file_base64": {"held": "file", "by": "part_id"}, "part_map": {"held": "map", "by": "part_id"}, "setup": {"from": "setup"},
              "repair": {"from": "repair"}},
    ),
    PartTool(
        name="part_job",
        words="Follow a run that solve_part, study_part_mesh, design_part_layup or repair_part_wall started, by its kind and its job_id: "
              "queued or running "
              "with its stage, then done with its result, failed with the reason, or stopped with what to do.",
        kind="polls", service=None, method="GET", route="/v1/part-{kind}s/{job_id}",
        input=_input(kind={"type": "string", "enum": list(JOB_KINDS),
                           "description": "solve for solve_part's or study_part_mesh's run, design for design_part_layup's, "
                                          "repair for repair_part_wall's"},
                     job_id={"type": "string", "pattern": JOB_ID, "description": "The job_id the run's start answered"}),
        body={},
    ),
    PartTool(
        name="search_part_references",
        words="Find the sections of Anisotropy's own pages that a question about a part's model, rules or methods finds, each with its "
              "text and its sources (the part's theory, design rules, test methods, allowables and bonded repairs); a section explains "
              "and never gives a number about the part.",
        kind="reads", service=None, method="POST", route="/v1/workspace/theory-sections",
        input=_input(question={"type": "string", "minLength": 1, "maxLength": 2000, "description": "The engineer's question, in their words"}),
        body={"question": {"from": "question"}, "about": {"value": REFERENCES}, "limit": {"value": SECTIONS}},
    ),
)
BY_NAME = {tool.name: tool for tool in TOOLS}


def tool_list() -> dict[str, Any]:
    """The list as `GET /v1/part-tools` answers it and `lib/part-tool-list.json` holds it: the same for everyone, with no secret in it."""
    return {"schema": SCHEMA, "about": ABOUT, "tools": [tool.listed() for tool in TOOLS]}


def starting(service_id: str) -> PartTool | None:
    """The tool that starts the run of a service of `part_services.SERVICES`, if one does (the two agree: the test holds every available
    service to its tool)."""
    return next((tool for tool in TOOLS if tool.kind == "starts_run" and tool.service == service_id), None)


def render() -> str:
    """The list as `lib/part-tool-list.json` holds it, as the coupon form's definition is written (one space of indent, UTF-8, a newline
    at the end)."""
    return json.dumps(tool_list(), indent=1, ensure_ascii=False) + "\n"
