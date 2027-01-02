"""The part agent's planner (ADR-0171, slice 4b of the general part agent): an engineer's sentence about any part read from a STEP file
(its part map, ADR-0167) becomes a checked plan of typed steps that fill the part's setup (`anisotropy.part-setup.v1`, ADR-0168) and solve
it, by the planner's one call and its checks (ADR-0144), as a coupon's, a plate's, a wing's and a repair's are planned. Nothing here
computes a result (ADR-0001) and nothing here calls the model itself: the caller hands in the writer and the setup's checker.

- `read_offer`: what the planner reads of a map and a setup: the walls, the groups of edges a support or a force may go on, the
  directions 0 degrees may point, the library's ply materials, and a copy of the map with no name in it for the checker.
- The edge groups are the server's (`_edge_groups`), so the model never sees an edge: the ends of the part along x, y and z (the edges
  whose middle lies at the part's lowest or highest coordinate, which lie wholly in that end), and each wall's free edges (those that
  meet no other wall). Two walls' edges along one seam are one edge (`canonical`); a step may keep only the edges of the walls it names.
  Each free edge of a wall's own outline that is not a group alone, and each hole's bore, is a group of its own too (amendment 20); a
  hold on a bore is written as the setup's piece of that whole hole.
- `part_view`: what the model sees: the sentence, the services (`part_services.py`), the part's kind and axes, each wall by its id,
  role, shape, size, position and side A, the edge groups, the directions, the materials, the setup as it stands and the tools. Never a
  name, a note, an email, a source or another project (R-11): a wall's or a body's name the sentence itself writes is matched here
  (`names_in`: all of the name's words, whole, case and marks aside, as `planner.choice_named` reads a choice), and the view says which
  walls those words name.
- `part_schema`: the model's answer: the service the sentence asks for or none, the steps (a tool, its arguments, its quote), a question
  asked back, and the words not read.
- `check_part_plan`: the checks before a plan is kept. Only the tools, walls, edge groups, directions and materials on offer; every
  number one the sentence writes with its unit beside it, converted by a fixed table (`FORCE_UNITS`, `PRESSURE_UNITS`,
  `THICKNESS_UNITS`); a layup the sentence writes, read by a fixed reader (`read_layup`); a support's kind, a direction, a criterion and
  0 degrees only as the sentence names them; every change made by `change_part_setup` on a copy of the setup and the result checked by
  the setup's own check (`check_part_setup`, through `LiveSolver`); a problem on what the plan made refuses it, a solve on a setup that
  is not `ready` is asked back in the server's words with the check's problems, the steps read kept beside the question (amendment 1),
  and an answer states no verdict. A sentence that asks
  for a service not available yet is answered in the catalog's words, with no more try.
- `root_of`: when the sentence says the root or the tip of a wing whose map leaves open which end that is, the plan asks, naming both
  ends in the server's words, and the model is not called.
- `tip_asked` (amendment 15): a sentence asking how far the tip or the free end moves, with no step reading a point, has a probe added
  before the solve at the middle of the free end's longest edge, the end no support holds across from one held whole; with no such
  one end, or two walls' edges there equally long, none is added and the answer is the largest displacement.
- `change_part_setup`: the plan's changes made in order on a copy of a setup, a pure function, for the plan and for its approval.
- A step's line is the engineer's to read, in plain words: the setup's ids a change makes or takes the place of (R1, S1, L1) are kept in
  its change (`effect`), never in its line, which says only that it replaces what was there before. Walls a name of the sentence names
  are written in the sentence's words beside their ids ("the lower skin (W2)"), a side by the face the map says it is ("side A (the
  outer side)"), and a force by the sentence's word for its sense ("up (+z)") (ADR-0171 amendment 1).
- The layup design (ADR-0174): a `design` step stands in place of the solve, after the server's check, its every value the sentence's
  (`_design_read`): a target only as a strength ratio the sentence writes, the most plies only as it writes them, else one question back
  in the server's words (`design_question`); the material, the ply and the regions taken from the setup the plan leaves where the
  sentence names none, each said so in the line (`_design_choice`). The step carries `design`, the request ADR-0173's design reads.
- The repair (ADR-0176): a `repair` step on one wall stands in place of the solve, after the server's check (the repair solves the part
  as set up first). Its values are read only where the sentence's words tie them to what they are (`_repair_read`): the damage's
  diameter, its place (a point with its unit, or the wall's weakest place), the steps and their length and the adhesive's shear
  modulus, thickness and shear strength, each copied by the step as written and held to the server's own reading, else asked back
  once in the server's words (`repair_question`); the kind, the side and the plies a step from the words, else flush, side A and one
  ply, each said so in the line; the outer and the inner side by the map's side A. A verdict the sentence asks for ("strong enough",
  "margin") is answered in the line in the server's words and never read as a number. The step carries `repair`, the request
  ADR-0175's repair reads.
- Two walls bonded face to face (amendment 9, ADR-0204): a `bond_walls` step names the wall bonded to, then the wall bonded on it, and
  writes the setup's own connection. An adhesive layer is bonded only through the values the words tie to what they are (`_bond`,
  `BOND_TIES`, `POISSON`), read without the other steps' quotes; its thickness, shear modulus and Poisson's ratio are asked back
  once in the server's words where the sentence names a layer and leaves one out; with no layer named and no value of one, the walls
  are tied directly. Where the walls lie is the drawing's, so a problem the check finds with a bond is asked back, never refused.
- A part pulled to failure (amendment 31, ADR-0205 amendments 3 and 4): a `move` step states a support that moves its edges a distance
  the sentence writes (`_move`): clamped or pinned only as the sentence names it, else held along the move alone, which leaves the
  part free to narrow. A `progressive` step stands in place of the solve, only on the sentence's own words for a failure past the
  first ply (`PROGRESSIVE_ASKED`); it takes no argument. What it is solved with is the server's (`following`): the crack band where a
  support moves or the sentence asks the plies softened, else the ply discount; the fracture energies are read from the sentence by
  fixed patterns (`stated_energies`: four labels, five units), never copied by the model, and given to the plies' one material; a
  material with none stated or published is asked for once (`energies_question`). The step carries `progressive`: the setup's keys
  the page lays over the setup it solves, and the units the sentence wrote the pull in where they are not N and mm.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from functools import lru_cache, partial
from typing import Any, NamedTuple

from anisotropy_engine.library import find_dataset, library_material, list_datasets, partial_strengths
from anisotropy_engine.units import INCH, LBF, PSI

from . import account, derived, part_clicks, part_services, part_stack, planner, ply_thickness, specialists, tool_list, whole_message
from .layup_asked import LAYUP_BRACKET, thicker_question
from .message_text import ends_at, last_end
from .theory import SUPPORTS_LOADS
from .planner import (MAX_CASES, MAX_NOTE, MAX_STEPS, Checked, Planned, _nullable, _question_reason, _quote_reason, answer_line, material_reason,
                      asked_unplanned, decimal_points, mils_in_inches, plan_with, quotes_of, run_leaves_out, shown, shown_numbers, units_beside)
from .planner_kinds import COUNT_WORDS, _count, _number, _opened, _schema, _step, repair_digest
from .proposals import _BOTTOM_FIRST, _TOP_FIRST, _plain, lost_sign, number_of, _squash, _written, line_load_unit, numbers_written, plies_by_line, unit_named
from .pull_words import HOW_LOADED, TOUGHNESS, past_first_ply
from .setup_tools import LAYUP_WRITTEN, NUMBER_IN_TEXT, UNIT_AFTER, layup_parts, read_listed
from .setup_tools import measures as _measures
from .tool_groups import part as part_group
from .worded_layup import TURNED_ASKED, cut_short, turned_plies, worded_layup

MAP_SCHEMA = "anisotropy.part-map.v1"
SETUP_SCHEMA = "anisotropy.part-setup.v1"
CHANGES = ("material", "layup", "hold", "move", "force", "point_force", "moment", "pressure", "acceleration", "criterion", "free", "unload", "probe",
           "bond_walls", "add_plies", "change_material")
# What a model may name, in the order it is shown them: the part planner's file's (ADR-0185, api/specialists/planners/part/); `check` is the
# server's, before the run.
SPECIALIST = specialists.load("part")
TOOLS = SPECIALIST.tools_offered()
# a plan's one run: the static check's solve, or in its place the layup design, which ends with its own solve, or a repair on one wall,
# which begins with one (ADR-0176)
# a study is the solve on three meshes (ADR-0189 amendment 2), and cases the solve once for each value listed of one quantity (ADR-0171
# amendment 7): the page carries each as its solve
# buckling is the solve with the factors on the loads that buckle the part found after it (ADR-0202 amendment 1, ADR-0171 amendment 11)
# progressive is the solve with the plies followed to failure after it (ADR-0205, ADR-0171 amendment 31): the loads raised, or the part
# pulled by a support a move step moves
# a damaged part is solved undamaged, damaged and with a step patch, in one run of its own (ADR-0237)
RUNS = ("solve", "design", "repair", "damage", "study", "cases", "buckling", "progressive")
STUDY_ASKS = "How far can I trust the values?"  # the answer a study's plan carries when it asks none (ADR-0189 amendment 5)
DESIGN_ASKS = "Which layup did the design choose?"  # the answer a design's plan carries when the sentence asks it and no step does (ADR-0171 amendment 29)
# Whether a sentence asks how far a result can be trusted: the page's own words for that question (`lib/trust-answer.ts`, TRUST), less
# those that only name a study or a convergence. A study asked for by name, such as a verification round's step, gets no answer of it
# (ADR-0189 amendment 5).
TRUST_ASKED = re.compile("|".join((
    r"\bhow\s+(?:far|much|well)\s+(?:can|could|should|do|may|would)\s+(?:i|we|you|one)\s+(?:trust|rely\s+on|believe)",
    r"\b(?:can|could|should|do|may)\s+(?:i|we|you)\s+(?:trust|rely\s+on|believe)\b",
    r"\btrust(?:worthy|ed|ing)?\b",
    r"\b(?:be|is|are)\s+relied\s+(?:up)?on\b",  # as the chat reads it (lib/trust-answer.ts; ADR-0099 amendment 10)
    r"\bhow\s+(?:accurate|reliable|exact|precise|sure|certain|confident)\b",
    r"\bconfidence\b",  # the confidence a value deserves, in any words (ADR-0099 amendment 8)
    # how close the answer sits to the true one, or whether results are good enough (ADR-0099 amendment 9)
    r"\bhow\s+(?:close|near)\b[^.?;]{0,80}?\b(?:true|exact|real|actual|three[- ]dimensional|3-?d)\b",
    r"\b(?:results?|values?|numbers?|answers?|solutions?|model|theory|analysis|approach|method)\b[^.?;]{0,60}?\b(?:good|accurate|reliable|close)\s+enough\b",
    r"\b(?:could|might|may|would|will)\s+(?:be|come\s+out)\s+(?:(?:badly|far|way)\s+(?:off|out|wrong)|very\s+wrong)\b",  # ADR-0099 amendment 11
    # whether the model or its elements suit the part ("is shell theory adequate here?"; ADR-0099 amendment 15)
    r"\b(?:shells?|plates?|membranes?|solids?|2-?d|3-?d|finite[- ]elements?)\s+(?:elements?|theory|models?|solutions?|analys[ie]s|assumptions?)\b[^.?;]{0,40}?"
    r"\b(?:adequate|appropriate|suitable|valid|justified|sufficient|acceptable)\b",
    r"\b(?:be|is|are)\s+believed\b|\bhow\s+(?:large|big|small|great)\b[^.?;]{0,30}?\berrors?\b",
    r"\b(?:adequacy|validity|suitability)\s+of\s+(?:the\s+|a\s+|using\s+)*(?:shells?|plates?|finite[- ]elements?|2-?d|3-?d)\b",
    r"\b(?:accuracy|uncertaint(?:y|ies)|error\s+(?:bars?|left|bounds?|estimates?|margin))\b",
    r"\b(?:has|have|is|are|did)\s+(?:it|they|the\s+(?:mesh|answers?|results?|values?|numbers?))\s+(?:settled|converged)\b",
)), re.IGNORECASE)
REPORTED = (*RUNS, "answer", "coupon")  # the page carries the run (`POST /v1/part-solves`, `/v1/part-designs`,
# `/v1/part-repairs` or `/v1/part-damages`) and the answers
ARGS = ("walls", "edges", "holds", "material", "layup", "value", "unit", "direction", "side", "zero_degrees", "criterion", "question",
        "target", "most_plies", "angles", "quantities", "at", "distribution", "freedoms", "place", "changes", "plies", "plies_words")
# never null in the schema (`part_schema`): empty where a step takes none
EMPTY_ARGS = {"target": "", "most_plies": "", "angles": [], "quantities": [], "at": [], "distribution": "", "freedoms": [], "place": "",
              "changes": [], "plies": [], "plies_words": ""}
CHANGE_KEYS = ("what", "value", "unit", "working", "words", "from")  # one item of a change to the damaged part shown (`damage_form`, ADR-0237 amendment 10)
PLY_PLACES = ("each_face", "side_a", "side_b", "middle")  # where plies are added to a layup (`part_stack`, ADR-0171 amendment 37)
DISTRIBUTIONS = ("uniform", "sine")  # how a pressure varies over its walls (`part_setup.DISTRIBUTIONS`)
MOST_UNIONS = 16  # the structured outputs' limit on parameters of a union type, summed over a schema (anyOf or a list of types)
MOST_WALLS = 200  # a part planned here: its walls are each shown to the model, and offered by id in its answer's schema
MOST_PLIES = 500  # a region's plies, as the setup's check reads them (`part_setup.MOST_PLIES`)
CORE_FAMILY = "Sandwich cores"  # the library's cores, which the setup's check does not take in a layup yet
SIMPLY_FREE = "simply supported, free in plane"  # a simple support free in the wall's plane (`part_setup.SIMPLY_FREE`, ADR-0169 am. 18)
HOLDS = ("clamped", "pinned", "simply supported", SIMPLY_FREE, "held")
FREEDOMS = ("x", "y", "z", "rx", "ry", "rz")  # a support held in chosen freedoms names some of these (`part_setup.FREEDOMS`, ADR-0193)
CRITERIA = ("max_stress", "tsai_hill", "tsai_wu")  # the criteria the setup's check works for a ply's strengths; maximum strain needs
# each ply's strain limits, which a setup has no place for. Tsai-Wu takes its interaction term f12* as the sentence writes it.
CRITERION_WORDS = {"max_stress": "maximum stress", "tsai_hill": "Tsai-Hill", "max_strain": "maximum strain", "tsai_wu": "Tsai-Wu",
                   "hashin": "Hashin"}  # a setup may hold a criterion the planner does not set (the page's `criterionWords`)
DIRECTIONS = ("+x", "-x", "+y", "-y", "+z", "-z")
SIDES = ("side_a", "side_b")
AXES = "xyz"
OWN = "own"  # 0 degrees along each wall's own length (its `along` in the map)
# 0 degrees along the part's first axis, unless that axis stands on a flat wall more steeply than this from its plane: such a wall (a
# wing's rib) takes its own length, the part's own rule when the sentence names no direction (ADR-0171).
STEEPEST_DEGREES = 45.0
ALIGNED_DEGREES = 1.0  # a direction this close to x, y or z is said as that axis
# An edge is at an end of the part when its middle lies within this share of the part's extent along the axis of the part's lowest or
# highest coordinate there (and a micrometre): a middle at the extreme puts the whole edge in that end. The share covers a body's box in
# the map standing a little off its faces, as the kernel's boxes do (0.03 mm on the example wing's ribs, 422 mm across).
END_SHARE = 1e-3
# a part's own outline edges and holes offered one by one (ADR-0171 amendment 20), when it has at most this many of each: past it the
# part's ends and free edges alone, as before, so a part of many walls is not shown a long list
MOST_NAMED_EDGES = 24
MOST_NAMED_HOLES = 24
LINES = {"check": "Check the setup before the solve",
         "check design": "Check the setup before the design",
         "check repair": "Check the setup before the repair",
         "check damage": "Check the setup before the damaged part",
         "solve": "Solve the part: the largest displacement, each wall's lowest strength ratio and the supports' reactions",
         "solve probes": "Solve the part: how far each point read moves and its plies' stresses, then the largest displacement, each "
                         "wall's lowest strength ratio and the supports' reactions",
         # a plan that changes nothing before its solve says so: the setup the page holds is solved as it stands (ADR-0171 amendment 1)
         "solve as it stands": "Solve the part as it is set up, changing nothing: the largest displacement, each wall's lowest strength "
                               "ratio and the supports' reactions",
         "cases": "Solve the part once for each {what}: {listed} ({count} cases), and set each case's lowest strength ratio, "
                  "largest displacement{read} side by side",
         "study": "Solve the part on three meshes, each finer everywhere by 1.5, and say how far each value has settled: the lowest "
                  "strength ratio, the largest displacement{read}, each with the error estimated left, and what the model leaves out "
                  "beside the mesh",
         "buckling": "Solve the part, then find the {modes} lowest factors on its loads that buckle it, each with where its shape moves "
                     "most: the lowest buckling factor (the part buckles under its loads times that factor) and the static answer beside it",
         "pull": "Pull the part to failure by its support that moves: the force against the move from rest until the part has broken, "
                 "the stiffness it starts at, the first damage, the largest force with the move it is at, and each ply's failure in "
                 "order, on three meshes to say whether the largest force has settled",
         "raise": "Raise the loads until the part can carry no more: the factor on them at the first ply failure and at the ultimate "
                  "load, why it stopped and each ply's failure in order, with the static answer beside it"}
# What the solve rests on and what it does not establish, after its line, in the results card's own words (`resultWords` in
# lib/part-page.ts) and what ADR-0169 leaves out: two short sentences of basis, the criterion the setup the plan leaves is checked by
# (ADR-0171 amendment 1).
SOLVE_BASIS = ("Checked by the {criterion} criterion at the first ply to fail, not the part's ultimate strength. Static and linear only: "
               "no buckling, large displacement or mesh study")
# a study's basis: the same, the mesh study being what it is (ADR-0171 amendment 17)
STUDY_BASIS = ("Checked by the {criterion} criterion at the first ply to fail, not the part's ultimate strength. Static and linear only: "
               "no buckling or large displacement")
# What a buckling solve rests on (ADR-0171 amendment 11): linear buckling of the part as drawn, which a real part's imperfections lower.
BUCKLING_BASIS = ("Linear buckling of the part as drawn, with the loads' own stresses before it: no imperfection or large displacement, "
                  "so a real part can buckle at a lower load; a factor below 1 means the loads stated already buckle it")
BUCKLING_MODES = 4  # the factors a buckling solve finds, the lowest first (`part_setup.DEFAULT_MODES`)
# a sentence that asks for buckling: the only words a buckling step stands on (ADR-0171 amendment 11)
BUCKLING_ASKED = re.compile(r"\bbuckl\w*|\bcrippl\w*|\beigen\s*(?:value|buckl)\w*")
# A part followed to failure past its first ply (ADR-0205; ADR-0171 amendment 31): the only words a progressive step stands on. A
# failure load asked with none of them is the load at the first ply failure, found by a solve (`FAILURE_LOAD_ASKED`).
PROGRESSIVE_ASKED = re.compile(
    r"\bprogressive\w*|\bultimate\b|\b(?:peak|maximum|max|largest|highest|greatest)\s+(?:load|force|reaction)\b"
    r"|\bto\s+(?:final\s+|complete\s+|total\s+|ultimate\s+)?failure\b|\b(?:final|last[\s-]+ply|complete)\s+failure\b"
    r"|\b(?:load|force)\s*(?:[-/]|\s+(?:vs\.?|versus|against|and)\s+)\s*(?:displacement|deflection|extension|elongation|stroke)\b"
    r"|\bdamage\s+(?:evolution|progress\w*|growth)\b|\buntil\s+it\s+(?:breaks|fails|has\s+(?:failed|broken))\b|\bbreaking\s+(?:load|force)\b")
# words that ask the plies softened by their fracture energies while loads are raised; a part pulled by a move always is (ADR-0205 am. 3)
CRACK_BAND_ASKED = re.compile(r"\bcrack[\s-]+band\b|\bfracture\s+energ\w+|\bsoften\w*|\benergy[\s-]+based\b|\bdamage\s+evolution\b")
# What following the plies to failure rests on, after its line: the law the solve takes (`part_setup.LAWS`) and what it leaves out
PROGRESSIVE_BASIS = {
    "crack band": "Each ply fails by Hashin's modes and softens by its fracture energy over its element's size (a crack band), {energies}. "
                  "Small displacements, and no delamination between plies",
    "ply discount": "Each ply fails by Hashin's modes and is discounted where it failed (a ply discount), so the ultimate load can hang "
                    "on the element size; stating the plies' fracture energies softens them instead. Small displacements, and no "
                    "delamination between plies"}
# A ply's four fracture energies as an engineer writes them (ADR-0171 amendment 31), each by the label that says which it is, to the
# setup's own keys (`part_setup.FRACTURE_KEYS`): the fibre's in tension and compression, the matrix's in tension (mode I) and in
# shear or compression (mode II). A number after a label counts only with an energy's unit, its own or its list's last.
_G = r"(?<![a-z0-9])g\s*_?\s*[{(]?\s*"
_G_END = r"\s*[})]?(?![a-z0-9*])"
_ENERGY = r"(?:\s+(?:fracture\s+)?(?:energ(?:y|ies)|toughness))?"
_FIBRE = r"\b(?:fib(?:re|er)s?|longitudinal)\s+"
_MATRIX = r"\b(?:matrix|transverse)\s+"
ENERGY_LABELS: dict[str, re.Pattern] = {
    "fibre_tension_kj_m2": re.compile(rf"{_G}(?:ft|1t|xt){_G_END}|{_FIBRE}(?:tensile|tension){_ENERGY}"),
    "fibre_compression_kj_m2": re.compile(rf"{_G}(?:fc|1c|xc){_G_END}|{_FIBRE}(?:compressive|compression){_ENERGY}"),
    "matrix_mode_one_kj_m2": re.compile(rf"{_G}(?:mt|2t|yt|i\s*c){_G_END}|{_MATRIX}(?:tensile|tension){_ENERGY}"
                                        rf"|\bmode[\s-]*(?:i|1|one){_ENERGY}(?![a-z0-9])"),
    "matrix_mode_two_kj_m2": re.compile(rf"{_G}(?:mc|2c|yc|ii\s*c|6){_G_END}|{_MATRIX}(?:compressive|compression|shear){_ENERGY}"
                                        rf"|\bmode[\s-]*(?:ii|2|two){_ENERGY}(?![a-z0-9])"),
}
ENERGY_WORDS = {"fibre_tension_kj_m2": "fibre tension", "fibre_compression_kj_m2": "fibre compression",
                "matrix_mode_one_kj_m2": "matrix tension (mode I)", "matrix_mode_two_kj_m2": "matrix shear (mode II)"}
# an energy per area as written, to kJ/m^2: a force per length is the same quantity (1 N/mm = 1 kJ/m^2)
ENERGY_UNIT = re.compile(r"\s*(?:(?P<kj>kj\s*/\s*m\s*(?:\^?\s*2|²))|(?P<j>j\s*/\s*m\s*(?:\^?\s*2|²))|(?P<nmm>n\s*/\s*mm|mj\s*/\s*mm\s*(?:\^?\s*2|²))"
                         r"|(?P<nm>n\s*/\s*m)|(?P<lbin>(?:in(?:ch)?[\s·.*-]*)?(?:lbf|lbs?)\.?\s*/\s*in(?:ch)?\.?(?:\s*(?:\^?\s*2|²))?))(?![a-z0-9^²])")
ENERGY_UNITS = {"kj": ("kJ/m^2", Decimal(1)), "j": ("J/m^2", Decimal("0.001")), "nmm": ("N/mm", Decimal(1)), "nm": ("N/m", Decimal("0.001")),
                "lbin": ("lbf/in", Decimal(repr(LBF)) / Decimal(repr(INCH)) / 1000)}
ENERGY_UNITS_SAID = "kJ/m^2, J/m^2, N/mm or lbf/in"
# The same energies said of the fibre or the matrix once for more than one way of failing ("480 lbf/in for the fibre in tension and in
# compression", "matrix tension and compression 0.3 kJ/m^2"; ADR-0171 amendment 32): the words before the values, after them, or the
# fibre before and the ways after. One value is every way's said, and as many values as ways are theirs in order.
_OF = r"(?P<of>fib(?:re|er)s?|matrix|resin)"
_WAY = r"(?:tension|tensile|compression|compressive|shear)"
_WAYS = rf"(?P<ways>{_WAY}(?:\s*(?:,\s*(?:and\s+)?|and|or|/|&)\s*(?:(?:in|for|under)\s+)?{_WAY})*)"
_IN = r"(?:,?\s*(?:both\s+)?(?:in|for|under|of)\s+(?:both\s+)?)"
_ENERGY_NAME = r"(?:\s+(?:critical\s+)?(?:fracture\s+)?(?:energ(?:y|ies)|toughness(?:es)?))"
_ENERGY_NUMBER = r"\d+(?:\.\d*)?|\.\d+"
_ENERGY_UNIT_WORDS = re.sub(r"\(\?P<\w+>", "(?:", ENERGY_UNIT.pattern)
_ENERGY_VALUES = (rf"(?P<values>(?<![\w.])(?:{_ENERGY_NUMBER})(?:{_ENERGY_UNIT_WORDS})?"
                  rf"(?:\s*(?:,\s*(?:and\s+)?|and\s+)(?:{_ENERGY_NUMBER})(?:{_ENERGY_UNIT_WORDS})?)*)")
_IS = r"\s*(?:=|:)?\s*(?:is|are|of|has|at|each)?\s*"
SHARED_ENERGIES = (
    re.compile(rf"\b{_OF}{_ENERGY_NAME}?{_IN}?\s*{_WAYS}{_ENERGY_NAME}?{_IS}{_ENERGY_VALUES}"),
    re.compile(rf"{_ENERGY_VALUES}\s+(?:each\s+)?(?:(?:for|in|of)\s+)?(?:the\s+)?{_OF}(?:\s+(?:modes?|direction))?{_IN}?\s*{_WAYS}"),
    re.compile(rf"\b{_OF}{_ENERGY_NAME}?{_IS}{_ENERGY_VALUES}{_IN}{_WAYS}"),
)
_ENERGY_SAID = re.compile(r"\benerg(?:y|ies)\b|\btoughness|kj\s*/\s*m|j\s*/\s*m")
# and what goes on of the same fibre or matrix: ", and 70 kJ/m^2 in compression"
MORE_OF_IT = re.compile(rf"(?:\s*,\s*(?:and\s+)?|\s+and\s+){_ENERGY_VALUES}{_IN}{_WAYS}")
# words that move an edge a set distance: the only words a move step stands on (ADR-0171 amendment 31)
MOVE_SAID = re.compile(r"\b(?:mov\w+|displac\w+|pull\w*|push\w*|stretch\w*|extend\w*|extension|elongat\w+|compress\w*|shorten\w*|stroke|"
                       r"cross[\s-]*head|travel\w*|drawn\s+(?:away|apart|out)|separat\w+)\b")
# An edge left free to change its width, however it is said (ADR-0171 amendment 33): "free to narrow", "both ends may contract across the
# width", "the width is unrestrained", "nothing stops it necking"
_NARROWS = r"(?:narrow|neck|contract|shrink)"
_WIDTH = r"(?:width|sideways|(?:lateral|transverse)(?:ly)?(?!\s+(?:edges?|sides?)))"
FREE_TO_NARROW = re.compile(
    rf"\bfree\s+to\s+{_NARROWS}\w*|\bpoisson\w*\s+contraction\b|\b(?:may|can|allowed\s+to|able\s+to|let|lets|allows?|permits?)\s+"
    rf"(?:(?:it|them|the|to|its|their|ends?|grips?|strip|coupon|specimen|width)\s+){{0,4}}{_NARROWS}\w*"
    rf"|\b{_WIDTH}\s+(?:(?:is|are|stays?|left|kept|remains?)\s+)*(?:free|unrestrained|unconstrained|not\s+(?:held|restrained|constrained|clamped))\b"
    rf"|\b(?:free|unrestrained|unconstrained|not\s+(?:held|restrained|constrained|clamped))\s+(?:(?:in|across|along|over|at|the|its|their)\s+){{0,2}}{_WIDTH}\b"
    rf"|\b(?:not|nothing|nor|never)\s+(?:stops?|prevents?|keeps?|restrains?|holds?)\s+(?:\w+\s+){{0,4}}(?:{_NARROWS}\w*|width)\b"
    rf"|\b(?:no|without(?:\s+any)?)\s+(?:lateral|sideways|transverse|width(?:wise)?)\s+(?:restraint|constraint)\b")
NOT_READY_LISTED = 3  # problems a question asked back before a solve names; past them, how many more
# The layup design (ADR-0174), held to what its reader takes (`anisotropy_fea.part_design.read_design`, ADR-0173): the route reads the
# design again by that reader before any job starts, so a value past these is refused there too.
LARGEST_TARGET = Decimal(100)  # part_design.LARGEST_TARGET
MOST_DESIGN_PLIES = 64  # part_design.MOST_PLIES
THICKEST_PLY_MM = Decimal(2)  # part_setup.THICKEST_PLY_MM
DESIGN_ANGLES = {"0": (0.0,), "45": (45.0, -45.0), "90": (90.0,)}  # what the model names: 45 is the pair, +45 and -45 together
FAMILY = (0.0, 45.0, -45.0, 90.0)  # part_design.FAMILY, in its order
DESIGN_BASIS = "; a region made thinner is not checked for buckling"  # after the solve's basis: what a design adds to what it leaves out
# A repair on one wall (ADR-0176), as its reader takes it (`anisotropy_fea.part_repair.read_repair`, ADR-0175): the route reads it again by
# that reader before any job starts. What the step copies of the sentence, each by what it is (`quantities`), and how a line names each.
REPAIR_QUANTITIES = ("damage", "at", "steps", "step_length", "plies_per_step", "shear_modulus", "adhesive_thickness", "shear_strength",
                     "patch_layup", "patch_overlap", "cover_layup", "cover_overlap")
# A ply material the sentence states by its constants (ADR-0171 amendment 4): each value copied with the label that says what it is
# ("E11 = 20.1 Msi"), the label and the number side by side in the sentence; the name as written. A layup's total thickness likewise.
MATERIAL_QUANTITIES = ("name", "E1", "E2", "G12", "nu12", "G13", "G23", "F1t", "F1c", "F2t", "F2c", "F6", "density")
MATERIAL_SHEAR = ("G13", "G23")  # the transverse shear moduli, taken when written (ADR-0168 amendment 3), else the solve's rule
MATERIAL_NEEDS = ("E1", "E2", "G12", "nu12")
MATERIAL_STRENGTHS = ("F1t", "F1c", "F2t", "F2c", "F6")
# Two walls bonded face to face (ADR-0204, ADR-0171 amendment 9): the adhesive's values, each by what it is, and its name as written.
BOND_QUANTITIES = ("adhesive_thickness", "shear_modulus", "poisson_ratio", "shear_strength", "peel_strength", "adhesive_name")
QUANTITIES = (*REPAIR_QUANTITIES, *MATERIAL_QUANTITIES[:-1], "density", "total_thickness", "height", "load_size", "ratio_size",
              "poisson_ratio", "peel_strength", "adhesive_name", "mass", "depth", "patch_width", "plies_added", "plies_each_face")
MOST_HEIGHTS = 20  # part_setup.MOST_HEIGHTS: the heights one probe reads the plies' stresses at (ADR-0198 amendment 4)
# A height through a wall as an engineer writes it (ADR-0198 amendment 4), read by fixed patterns: the middle, a face by its side or by
# up and down, a share of the thickness h along an axis ("z = +h/4", "-3h/8"), or a length along an axis ("z = 0.5 mm"); an axis is the
# part's, and a wall's side A is found along it by the wall's normal.
HEIGHT_MIDDLE = re.compile(r"^(?:(?:the\s+)?(?:mid[\s-]*(?:plane|surface|thickness|height)|middle(?:\s+(?:plane|surface))?|neutral\s+(?:plane|axis|surface))"
                           r"|([xyz])\s*=\s*0(?:\.0*)?(?:\s*mm)?)$")
HEIGHT_FACE = re.compile(r"^(?:on\s+|at\s+)?(?:the\s+)?(top|upper|bottom|lower|outer|inner|side\s+a(?:'s)?|side\s+b(?:'s)?)\s+(?:surface|face|side|skin)"
                         r"(?:\s*\(([xyz])\s*=\s*([-+])?\s*h\s*/\s*2\))?$")
HEIGHT_SHARE = re.compile(r"^(?:([xyz])\s*=\s*)?([-+])?\s*(\d+(?:\.\d+)?)?\s*\*?\s*h\s*/\s*(\d+(?:\.\d+)?)$")
HEIGHT_LENGTH = re.compile(r"^([xyz])\s*=\s*([-+]?\s*(?:\d+(?:\.\d*)?|\.\d+))\s*(mm|in|inch(?:es)?|millimet(?:re|er)s?)$")
FACE_SIGN = {"top": 1, "upper": 1, "bottom": -1, "lower": -1}
STATED = "stated"  # a layup's material when it is the ply material the sentence states (a material step, or the setup's own)
_LABEL_END = r"\s*[})]?(?![a-z0-9*])"
MATERIAL_LABELS: dict[str, re.Pattern] = {
    "E1": re.compile(rf"(?<![a-z0-9])e\s*_?\s*[{{(]?\s*(?:11|1|l){_LABEL_END}|\blongitudinal\s+(?:young'?s\s+)?modul\w*|"
                     r"\bmodul\w*\s+(?:along|parallel\s+to)\s+the\s+fib\w*"),
    "E2": re.compile(rf"(?<![a-z0-9])e\s*_?\s*[{{(]?\s*(?:22|2|t){_LABEL_END}|\btransverse\s+(?:young'?s\s+)?modul\w*|"
                     r"\bmodul\w*\s+(?:across|perpendicular\s+to|transverse\s+to)\s+the\s+fib\w*"),
    "G12": re.compile(rf"(?<![a-z0-9])g\s*_?\s*[{{(]?\s*(?:12|lt){_LABEL_END}|\b(?:in[\s-]*plane\s+)?shear\s+modul\w*"),
    "G13": re.compile(rf"(?<![a-z0-9])g\s*_?\s*[{{(]?\s*(?:13|31){_LABEL_END}"),
    "G23": re.compile(rf"(?<![a-z0-9])g\s*_?\s*[{{(]?\s*(?:23|32){_LABEL_END}"),
    "nu12": re.compile(rf"(?<![a-z0-9])(?:nu|ν)\s*_?\s*[{{(]?\s*(?:12|lt)?{_LABEL_END}|(?<![a-z0-9])v\s*_?\s*[{{(]?\s*(?:12|lt){_LABEL_END}|"
                       r"\b(?:major\s+)?poisson'?s?\s+ratio"),
    "F1t": re.compile(rf"(?<![a-z0-9])(?:f\s*_?\s*[{{(]?\s*1\s*t|x\s*_?\s*[{{(]?\s*t){_LABEL_END}|"
                      r"\blongitudinal\s+tensile\s+strength|\btensile\s+strength\s+(?:along|parallel\s+to)\s+the\s+fib\w*"),
    "F1c": re.compile(rf"(?<![a-z0-9])(?:f\s*_?\s*[{{(]?\s*1\s*c|x\s*_?\s*[{{(]?\s*c){_LABEL_END}|"
                      r"\blongitudinal\s+compressive\s+strength|\bcompressive\s+strength\s+(?:along|parallel\s+to)\s+the\s+fib\w*"),
    "F2t": re.compile(rf"(?<![a-z0-9])(?:f\s*_?\s*[{{(]?\s*2\s*t|y\s*_?\s*[{{(]?\s*t){_LABEL_END}|"
                      r"\btransverse\s+tensile\s+strength|\btensile\s+strength\s+(?:across|perpendicular\s+to)\s+the\s+fib\w*"),
    "F2c": re.compile(rf"(?<![a-z0-9])(?:f\s*_?\s*[{{(]?\s*2\s*c|y\s*_?\s*[{{(]?\s*c){_LABEL_END}|"
                      r"\btransverse\s+compressive\s+strength|\bcompressive\s+strength\s+(?:across|perpendicular\s+to)\s+the\s+fib\w*"),
    "F6": re.compile(rf"(?<![a-z0-9])(?:f\s*_?\s*[{{(]?\s*6|s\s*_?\s*[{{(]?\s*(?:12|lt)?){_LABEL_END}|\b(?:in[\s-]*plane\s+)?shear\s+strength"),
    "density": re.compile(r"\bdensity\b|(?<![a-z])rho(?![a-z])|ρ"),
}
# The same constants as a material step may copy them (ADR-0171 amendment 33): the names above, and the shorter ones an engineer says
# beside a stress ("fibre tension 2100 MPa", "in-plane shear 90 MPa", "fibre-direction modulus 140 GPa"). A name alone says too little to
# be looked for in a whole sentence, so only a copy a step gives as that constant is read by them.
_ALONG = r"(?:fib(?:re|er)s?(?:[\s-]+direction)?|longitudinal|axial)"
_ACROSS = r"(?:matrix|transverse|cross[\s-]+fib(?:re|er))"
_TO_FIBRES = {"along": r"\s+(?:along|parallel\s+to|in)\s+(?:the\s+)?fib\w*(?:\s+direction)?",
              "across": r"\s+(?:across|perpendicular\s+to|transverse\s+to|normal\s+to)\s+(?:the\s+)?fib\w*(?:\s+direction)?"}


def _strength_said(side: str, way: str) -> str:
    """A strength's names: the side it acts on then the way ("fibre tension", "matrix strength in tension"), or the way then the side
    ("tensile strength across the fibres")."""
    acts = _ALONG if side == "along" else _ACROSS
    return (rf"\b{acts}\s+(?:strength\s+)?(?:(?:in|under|for)\s+)?{way}(?:\s+strength)?\b|\b{way}(?:\s+strength)?{_TO_FIBRES[side]}")


def _strength_symbol(axis: str, way: str) -> str:
    """A strength's symbol as other books write it: F1tu, F11t, S1t, sigma_2c."""
    return rf"(?<![a-z0-9])(?:f|s|σ|sigma)\s*_?\s*[{{(]?\s*{axis}{{1,2}}\s*_?\s*{way}u?{_LABEL_END}"


_MODULUS_SAID = r"\s+(?:young'?s\s+|elastic\s+)?(?:modul\w*|stiffness)"
MATERIAL_SAID: dict[str, re.Pattern] = {
    **MATERIAL_LABELS,
    "E1": re.compile(rf"{MATERIAL_LABELS['E1'].pattern}|\b{_ALONG}{_MODULUS_SAID}|\b(?:modul\w*|stiffness){_TO_FIBRES['along']}"),
    "E2": re.compile(rf"{MATERIAL_LABELS['E2'].pattern}|\b{_ACROSS}{_MODULUS_SAID}|\b(?:modul\w*|stiffness){_TO_FIBRES['across']}"),
    "G12": re.compile(rf"{MATERIAL_LABELS['G12'].pattern}|\b(?:in[\s-]*plane\s+)?shear\s+stiffness"),
    "F1t": re.compile(rf"{MATERIAL_LABELS['F1t'].pattern}|{_strength_symbol('1', 't')}|{_strength_said('along', '(?:tension|tensile)')}"),
    "F1c": re.compile(rf"{MATERIAL_LABELS['F1c'].pattern}|{_strength_symbol('1', 'c')}|{_strength_said('along', '(?:compression|compressive)')}"),
    "F2t": re.compile(rf"{MATERIAL_LABELS['F2t'].pattern}|{_strength_symbol('2', 't')}|{_strength_said('across', '(?:tension|tensile)')}"),
    "F2c": re.compile(rf"{MATERIAL_LABELS['F2c'].pattern}|{_strength_symbol('2', 'c')}|{_strength_said('across', '(?:compression|compressive)')}"),
    # the s of "[0/90]s" or "the ply's" is no shear strength
    "F6": re.compile(r"(?<![\])'])(?:" + MATERIAL_LABELS["F6"].pattern + r")|(?<![a-z0-9])f\s*_?\s*12u?(?![a-z0-9*])(?!\s*\*)"
                     r"|\b(?:in[\s-]*plane\s+)?shear\b(?!\s+(?:modul|stiff|strength))"),
}
MATERIAL_WORDS = {"name": "its name", "E1": "E1", "E2": "E2", "G12": "G12", "nu12": "nu12", "G13": "G13", "G23": "G23", "F1t": "F1t", "F1c": "F1c", "F2t": "F2t",
                  "F2c": "F2c", "F6": "F6", "density": "its density", "total_thickness": "the layup's total thickness",
                  "plies_added": "how many plies are added in all", "plies_each_face": "how many plies each face is given",
                  "load_size": "the load's sizes", "ratio_size": "the size the listed ratios are taken of"}
# a density's unit, as written: kg/m^3, g/cm^3 (or g/cc) and lb/in^3, to kg/m^3
DENSITY_UNIT = re.compile(r"\s*(kg\s*/\s*m\s*(?:\^?\s*3|³)|g\s*/\s*(?:cm\s*(?:\^?\s*3|³)|cc)|lbm?\s*/\s*in\s*(?:\^?\s*3|³))(?![a-z0-9])")
DENSITY_UNITS = {"kg/m^3": Decimal(1), "g/cm^3": Decimal(1000), "lb/in^3": Decimal("0.45359237") / (Decimal(repr(INCH)) ** 3)}
TOTAL_WORDS = re.compile(r"\bthick\w*|\btotal\b|\boverall\b")
# A ply material the sentence states by only some of the four constants a solve needs (ADR-0171 amendment 5): a label with a number just
# after it is a constant stated; the rest, and the layup and its thickness when the sentence writes neither, are asked back at once.
VALUE_AFTER = re.compile(r"\s*(?:=|:|is\b|of\b|at\b)?\s*[-+]?(?:\d|\.\d)")
# any bracket with a number in it: a layup written, for the ask-back only; a repair's layup is read by `setup_tools.LAYUP_WRITTEN`
LENGTH_WRITTEN = re.compile(r"\d\s*(?:mm|in|inch(?:es)?)\b")
NOT_A_PLY = re.compile(r"\b(?:adhesive|bond\w*|glue\w*)\b")  # an adhesive's shear modulus is not a ply's G12 (a repair, ADR-0176)
DESIGN_WORDS = re.compile(r"\bdesign\w*|\boptimi[sz]\w*")  # a design chooses the layup (ADR-0174): not asked
REPAIR_WORDS = {"damage": "the damage's diameter", "at": "where the damage is", "steps": "the steps", "step_length": "each step's length",
                "plies_per_step": "the plies a step", "shear_modulus": "the adhesive's shear modulus",
                "adhesive_thickness": "the adhesive's thickness", "shear_strength": "the adhesive's shear strength",
                "patch_layup": "the patch's layup", "patch_overlap": "the patch's overlap", "cover_layup": "the cover plies' layup",
                "cover_overlap": "the cover plies' overlap"}
REPAIR_ASKS = {"damage": "the damage's diameter with its unit",
               "at": "where the damage is (a point x, y and z with its unit, or the wall's weakest place)",
               "kind": "whether it is a flush repair or an external patch", "steps": "how many steps it has",
               "step_length": "each step's length with its unit", "patch_layup": "layup", "patch_overlap": "overlap past the hole",
               "shape": "shape (round, or a strip across the wall)", "cover_layup": "layup", "cover_overlap": "overlap past the widest cut",
               "shear_modulus": "shear modulus", "adhesive_thickness": "thickness", "shear_strength": "shear strength"}
ADHESIVE = ("shear_modulus", "adhesive_thickness", "shear_strength")
# The answer to a verdict the sentence asks of a repair, and the repair's basis: the engine gives no strength for a repair (ADR-0136).
VERDICT_ANSWER = ("It cannot say whether the repair is strong enough: the check gives the adhesive's elastic limit load beside the wall's "
                  "load at the repair, not a strength or a margin.")
REPAIR_BASIS = ("Worked by hand, elastic, at the wall's largest in-plane load at the repair from a static, linear solve of the part as set "
                "up. Not the repair's strength: the adhesive yields before it fails.")

# Each unit a value may be written in, to the setup's own (N, kPa, mm), by a fixed table with the engine's own factors (ADR-0002).
FORCE_UNITS = {"N": Decimal(1), "kN": Decimal(1000), "lbf": Decimal(repr(LBF)), "kip": Decimal(repr(LBF)) * 1000,
               "kgf": Decimal("9.80665"), "MN": Decimal(10) ** 6}
PRESSURE_UNITS = {"kPa": Decimal(1), "Pa": Decimal("0.001"), "MPa": Decimal(1000), "psi": Decimal(repr(PSI)) / 1000, "bar": Decimal(100),
                  "mbar": Decimal("0.1"), "ksi": Decimal(repr(PSI)), "atm": Decimal("101.325")}  # a bar is 100 kPa and an atmosphere 101.325 kPa, exactly
THICKNESS_UNITS = {"mm": Decimal(1), "in": Decimal(repr(INCH)) * 1000}
LENGTH_UNITS = {"mm": Decimal(1), "cm": Decimal(10), "m": Decimal(1000), "in": Decimal(repr(INCH)) * 1000}  # a repair's (mm)
STRESS_UNITS = {"MPa": Decimal(1), "GPa": Decimal(1000), "kPa": Decimal("0.001"), "psi": Decimal(repr(PSI)) / 10**6,
                "ksi": Decimal(repr(PSI)) / 1000, "Msi": Decimal(repr(PSI))}  # an adhesive's modulus and strength (MPa)

# The words that leave an edge free in its wall's plane, held out of it alone (ADR-0169 amendment 18): "free in its plane", "free to
# slide in the plane", "in-plane free", "out-of-plane only"
FREE_IN_PLANE = (r"\bfree(?:\s+to\s+(?:slide|move|translate|expand|contract))?\s+in[\s-]+(?:its\s+|the\s+|their\s+)?(?:own\s+)?plane\b"
                 r"|\bin[\s-]+plane\s+free\b|\bunrestrained\s+in[\s-]+(?:its\s+|the\s+|their\s+)?plane\b"
                 r"|\bout[\s-]+of[\s-]+(?:its\s+|the\s+|their\s+)?plane[\s-]+only\b|\bonly\s+out[\s-]+of[\s-]+(?:its\s+|the\s+|their\s+)?plane\b")
# The words that name a support's kind, a criterion, a direction along z, a pull and a push. Nothing is set that the sentence does not say.
HOLD_STEMS = {
    # a fastening said solid, rigid or firm ("bolted solidly", "rigidly riveted") holds as a clamp (ADR-0171 amendment 19)
    # a grip, or an edge held fully, holds as a clamp unless the words leave it free to narrow or slide (ADR-0171 amendment 33)
    "clamped": r"\b(?:clamp\w*|grip(?:s|ped|ping)?|(?:fully|completely|rigidly)\s+(?:held|restrained|constrained|supported)"
               r"|(?:hold|held|restrain\w*|constrain\w*)\s+(?:\w+\s+){0,3}(?:fully|completely|rigidly|in\s+(?:all|every)\s+directions?)|fix(?:ed|es|ing)?|built[\s-]*in|encastr\w*|cantilever\w*"
               r"|(?:bolt|rivet|screw|fasten|attach|mount|weld|bond|glu)\w*\s+(?:\w+\s+)?(?:solid|rigid|firm|tight)(?:ly)?\b"
               r"|(?:solid|rigid|firm|tight)ly\s+(?:bolt|rivet|screw|fasten|attach|mount|weld|bond|glu)\w*)",
    "pinned": r"\b(?:pin|pins|pinned|pinning|hinge[ds]?|hinging)\b",
    "simply supported": r"\bsimpl[ey][\s-]*support\w*",
    # a simple support the sentence leaves free in the wall's plane, the two said together in either order (ADR-0169 amendment 18)
    "simply supported, free in plane": (r"\bsimpl[ey][\s-]*support\w*\b(?=.*?(?:" + FREE_IN_PLANE + r"))|(?:" + FREE_IN_PLANE
                                        + r").*?\bsimpl[ey][\s-]*support"),
}


def _library_hold_words() -> dict[str, list[str]]:
    """The words the supports library (ADR-0216, `library/supports-loads/`) gives each support kind a step may set: an entry whose example
    states one support held clamped, pinned or simply supported lends its words ("resting on", "latched", "gripped") to that kind, so the
    planner's guard and the library speak one vocabulary. An entry naming a situation more than a support ("panel on beams") is the
    library's to explain, and lends none."""
    words: dict[str, list[str]] = {holds: [] for holds in HOLD_STEMS}
    for path in sorted(SUPPORTS_LOADS.glob("*.json")):
        try:
            entry = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        states = entry.get("states") if isinstance(entry, dict) else None
        holds = states.get("holds") if isinstance(states, dict) else None
        if entry.get("is") == "support" and holds in words:
            words[holds] += [str(w).lower() for w in entry.get("words") or [] if len(str(w)) > 2]
    return words


def _hold_named() -> dict[str, re.Pattern]:
    library = _library_hold_words()
    out = {}
    for holds, stem in HOLD_STEMS.items():
        phrases = [r"[\s-]+".join(re.escape(part) for part in word.split()) for word in library[holds]]
        out[holds] = re.compile("|".join([stem, *(rf"(?<![\w-]){p}(?![\w-])" for p in phrases)]))
    return out


HOLD_NAMED = _hold_named()  # the words that name each support kind a hold step may set: our stems and the supports library's
# An edge held in chosen freedoms, in words (ADR-0171 amendment 19): the freedoms said held or free ("out-of-plane only", "held in z",
# "built in against rotation but free to slide in the plane"); and the words a step's kind must not go against: a clamp holds every
# freedom, a pin every translation, and a simple support also holds an edge along its own line
HELD_NAMED = re.compile(r"\bonly\b|\b(?:cannot|can't|can\s+not|(?:is|are)\s+not\s+(?:allowed|able)\s+to)\s+(?:move|slide|shift|travel)\b|\bfree\s+to\b|\bfree(?:ly)?\s+(?:in|along|across)\b|\brestrain\w*|\bprevent\w*|\bheld\s+(?:in|along|against)\b"
                        r"|\bagainst\s+(?:rotation|rotating|turning|twisting|moving|movement|sliding|slip\w*|translation)\b"
                        r"|\bout[\s-]+of[\s-]+(?:its\s+|the\s+)?plane\b|\bin[\s-]+(?:its\s+|the\s+)?plane\b|\bnormal\s+to\b"
                        # displacements named by their symbols and held at zero: two symbols with "held at zero", or symbols set equal to 0 (ADR-0171
                        # amendment 28)
                        r"|(?<![a-z0-9])[uvw](?:\s*(?:,\s*and|,|and|&)\s*[uvw])*\s+(?:are\s+|is\s+)?(?:held|set|kept|fixed|restrained|"
                        r"zero)(?:\s+(?:at|to)\s+(?:zero|0))?\b|(?<![a-z0-9])[uvw](?:\s*=\s*[uvw])*\s*=\s*0(?![.\d])")
OUT_OF_PLANE_ONLY = re.compile(r"\bout[\s-]+of[\s-]+(?:its\s+|the\s+|their\s+)?plane[\s-]+only\b|\bonly[\s-]+(?:held\s+|restrained\s+)?"
                               r"out[\s-]+of[\s-]+(?:its\s+|the\s+|their\s+)?plane\b|\b(?:normal|transverse|vertical)(?:\s+direction)?\s+only\b"
                               r"|\b(?:held|restrained|supported)\s+(?:only\s+)?(?:in\s+|along\s+)?[xyz](?:[\s-]+(?:direction|axis))?\s+only\b")
# Words that hold an edge along its own line in the wall's plane, as a simple support of either kind may be asked to (ADR-0169 amendment
# 18): "held along its own line", "cannot slide", "restrained in plane"
ALONG_ITSELF = re.compile(r"\bheld\s+along\s+(?:its|their|the\s+edges?'?s?)\s+(?:own\s+)?(?:line|length)s?\b|\b(?:cannot|can't|can\s+not|not\s+free\s+to)"
                          r"\s+(?:slide|move\s+in[\s-]+(?:its\s+|the\s+|their\s+)?plane)\b|\b(?:restrained|held|fixed)\s+in[\s-]+(?:its\s+|the\s+"
                          r"|their\s+)?plane\b|\bin[\s-]+plane\s+(?:restrained|held|fixed)\b")
FREE_TO_SLIDE = re.compile(r"\b(?:can|may)\s+(?:still\s+)?slide\b|\bfree\s+to\s+(?:slide|move|translate|displace|expand|contract)\b|\b(?:slides?|moves?)\s+freely\b")
FREE_TO_TURN = re.compile(r"\bfree\s+to\s+(?:rotate|turn|twist|hinge|pivot)\b|\b(?:rotates?|turns?)\s+freely\b")
def names_freedoms(said: str) -> bool:
    """Whether words say which freedoms an edge is held in: what it is held against, or what it is left free to do."""
    return any(words.search(said) for words in (HELD_NAMED, FREE_TO_SLIDE, FREE_TO_NARROW))


HELD_TURNS = re.compile(r"\bagainst\s+(?:rotation|rotating|turning|twisting)\b|\b(?:no|prevent\w*|restrain\w*)\s+(?:the\s+)?(?:rotation|turning)\b")
CRITERION_NAMED = {"max_stress": re.compile(r"\bmax(?:imum)?[\s_-]*stress\b"), "tsai_hill": re.compile(r"\btsai[\s_-]*hill\b"),
                   "tsai_wu": re.compile(r"\btsai[\s_-]*wu\b")}
# Tsai-Wu's interaction term as the sentence writes it after its label (ADR-0198 amendment 3): f12*, F12 star, the interaction term or
# coefficient; a number strictly between -1 and 1
F12_LABEL = re.compile(r"\bf\s*_?\s*12\s*(?:\*|star\b)?|\binteraction[\s-]+(?:term|coefficient|factor|parameter)\b")
F12_VALUE = re.compile(r"\s*(?:\(\s*[^)]{0,30}\)\s*)?(?:=|:|is|of|as|equal\s+to|equals|taken\s+as|take[sn]?\s+as|set\s+to)?\s*"
                       r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))(?![\d.])")
# The layup a design chose, asked for in the design's own sentence (ADR-0171 amendment 29): "tell me which layup it chose", "what stack did
# you end up with", "give me the final layup", "how many plies does it need"; "design the layup to ..." alone asks for no more than the design
_STACK = r"(?:lay[\s-]?ups?|stack(?:ing)?(?:\s+sequence)?s?|laminate|plies|ply\s+(?:stack|count))"
LAYUP_WORD = re.compile(rf"\b{_STACK}\b")
LAYUP_CHOSEN_ASKED = re.compile(rf"\b(?:which|what)\s+(?:is\s+the\s+|was\s+the\s+|the\s+)?(?:\w+\s+)?{_STACK}\b|\bhow\s+many\s+(?:plies|layers)\b"
                                rf"|\b(?:tell|show|give|list|report|send|name)\s+(?:me\s+|us\s+)?(?:the\s+|its\s+)?(?:\w+\s+)?{_STACK}\b")
SINE_NAMED = re.compile(r"\bsin(?:e[sd]?|usoid\w*)?\b|\bsin\s*\(")  # a sine, a sinusoidal pressure, sin(pi x / a)
UP = re.compile(r"\b(?:up|upward|upwards|lift\w*)\b")
DOWN = re.compile(r"\b(?:down|downward|downwards)\b")
# An up or a down that belongs to its verb and names no direction (ADR-0171 amendment 29): "lay up", "lay the walls up", "set it up",
# "made up of", "up to 16 plies"; "held down", "bolt it down". Taken out before the sense of a load is read (`_senses`).
# A bare verb is one only with what it is done to beside it, since "the pin", "the clamp" and "the back" are things a load moves.
_LOADED = r"force|load|pull|push|press|lift|direction|moment"
_ITS_OBJECT = rf"(?:\s+(?!and\b|or\b|then\b|to\b|appl|{_LOADED})[\w/\[\]+-]+){{0,4}}?"
_IT = rf"\s+(?:it|this|that|them|everything|(?:the|this|my|our)\s+(?!{_LOADED})[\w-]+)"
UP_OF_ITS_VERB = re.compile(rf"\b(?:lay|lays|laid|laying){_ITS_OBJECT}[\s-]+up\b|\b(?:set|sets|setting|build|builds|built)(?:\s+(?:it|this|that|them|everything"
                            r"|(?:the|this|my|our)\s+(?:part|panel|plate|model|problem|analysis|case|wing|rib|box|solve)))?[\s-]+up\b"
                            r"|\b(?:make|makes|made|add|adds|hold|holds|held|ended)\s+up\b|\b(?:you|we|it)\s+ends?\s+up\b|\bup\s+to\b")
DOWN_OF_ITS_VERB = re.compile(rf"\b(?:held|holding|clamped|bolted|screwed|riveted|pinned|fixed|fastened|tied|strapped|glued|hold)\s+down\b"
                              rf"|\b(?:hold|clamp|bolt|screw|rivet|pin|fix|fasten|tie|strap|glue)s?{_IT}\s+down\b")
VERTICAL = re.compile(r"\bvertical(?:ly)?\b")
PULL = re.compile(r"\b(?:pull\w*|tension|tensile|stretch\w*)\b")
PUSH = re.compile(r"\b(?:push\w*|compress\w*)\b")
ROOT_WORDS = re.compile(r"\b(root|tip)s?\b")
# How far the tip moves, asked in words (ADR-0171 amendment 15): the tip or the free end named as the place that moves ("the tip
# deflection", "the displacement at the free end", "how far does the tip move", "how much will the free end deflect"); a largest
# deflection asked beside a load at the tip is not one
_TIP = r"(?:the\s+|its\s+)?(?:tip|free[\s-]+end)"
_MOVES = r"(?:deflect|displace|move|sag|drop|rotat|droop|dip|flex|bow|sink|deform)"  # ADR-0171 amendment 19: droop, dip, flex, bow
TIP_MOVES = re.compile(rf"\b(?:tip|free[\s-]+end)(?:'s)?\s+(?:will\s+|would\s+)?{_MOVES}\w*"
                       rf"|\b(?:deflection|displacement|movement|sag|drop|droop)s?\s+(?:at|of)\s+{_TIP}\b"
                       rf"|\bhow\s+far\s+(?:does\s+|do\s+|will\s+|would\s+)?{_TIP}\b")
# How far the middle of a panel moves, asked in words (ADR-0171 amendment 19): "the centre deflection", "the deflection at mid-span",
# "how much does it flex in the middle"
_MIDDLE = r"(?:the\s+|its\s+|their\s+)?(?:cent(?:re|er)|mid[\s-]*(?:span|point|dle|length|width)|middle)(?:\s+of\s+(?:the\s+|its\s+)?\w+)?"
MIDDLE_MOVES = re.compile(rf"\b(?:cent(?:re|er)|cent(?:ral|re[\s-]+point|er[\s-]+point)|mid[\s-]*(?:span|point|dle|length|width)|middle)\s+"
                          rf"(?:deflection|displacement|sag|droop|movement|deformation|dip)s?\b"
                          rf"|\b(?:deflection|displacement|movement|sag|droop|dip|deformation)s?\s+(?:at|in|of)\s+{_MIDDLE}\b"
                          rf"|\b{_MOVES}\w*\s+(?:(?:the\s+)?most\s+|by\s+)?(?:at|in)\s+{_MIDDLE}\b"
                          rf"|\bhow\s+far\s+(?:does\s+|do\s+|will\s+|would\s+)?{_MIDDLE}\s+(?:{_MOVES}\w*|go)")
# A design's target and its most plies, only as the sentence writes them (ADR-0174): a number after the words strength ratio, or just
# before them, and a whole number of plies with at most, no more than, up to or a maximum beside it. A safety factor, a margin or a
# reserve factor is not read as a strength ratio: it is asked back.
STRENGTH_RATIO = re.compile(r"strength[\s-]*ratios?")
RATIO_AFTER = re.compile(r"[^\d]{0,40}?(?<![\w.])(\d+(?:\.\d+)?)(?!\d|\.\d)(?!\s*(?:%|mm|in\b|n\b|kn|lbf|pa|kpa|mpa|psi|ply|plies|layers?|deg|°))")
RATIO_BEFORE = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(?:or (?:more|higher|above)\s+)?(?:as\s+)?(?:(?:the|its|a)\s+)?(?:(?:lowest|least|minimum|min)\s+)?$")
SAFETY = re.compile(r"\b(?:safety[\s-]*factors?|factors?[\s-]*of[\s-]*safety|fos|sf|safety[\s-]*margins?|margins?(?:[\s-]*of[\s-]*safety)?|"
                    r"reserve[\s-]*factors?|rf)\b")
MOST_PLIES_SAID = (
    re.compile(r"\b(?:at most|at the most|no more than|not more than|up to|a maximum of|maximum of|max(?:imum)?\.?)\s+(\d+)\s*(?:plies|ply|layers)\b"),
    re.compile(r"\b(\d+)\s*(?:plies|ply|layers)\s+(?:at most|at the most|or fewer|or less|max(?:imum)?)\b"),
    re.compile(r"\b(?:most|max(?:imum)?)\s+(?:number of\s+)?(?:plies|layers)\s*(?:of|is|=|:)?\s*(\d+)\b"),
    re.compile(r"\b(?:plies|ply count|layers)\s+(?:of\s+)?(?:at most|no more than|not more than|up to)\s+(\d+)\b"),
)
_ID_SHAPED = re.compile(r"[a-z]\d+")
# A repair's values, read only where the words tie them to what they are (ADR-0176): each place a keyword is written claims the number with
# a unit of its table nearest to it within `TIE_REACH` characters ("a 25 mm hole", "4 steps 12.5 mm long", "shear modulus 1000 MPa",
# "0.1 mm thick"); a number no word ties is not taken. Overlap is one keyword for a patch's and the cover plies'.
TIE_REACH = 40
REPAIR_TIES: dict[str, tuple[re.Pattern, dict[str, Decimal]]] = {
    "damage": (re.compile(r"\b(?:holes?|damage\w*|dents?|cracks?|impacts?|delamination|puncture|cut[\s-]?out|diam(?:eter)?|dia)\b"),
               LENGTH_UNITS),
    "step_length": (re.compile(r"\bsteps?\b|\blong\b|\blength\w*"), LENGTH_UNITS),
    "overlap": (re.compile(r"\boverlap\w*|\bpast\b|\bbeyond\b"), LENGTH_UNITS),
    "adhesive_thickness": (re.compile(r"\bthick\w*|\bbond[\s-]?line\b|\bglue[\s-]?line\b"), LENGTH_UNITS),
    "shear_modulus": (re.compile(r"\bmodul\w*|(?<![a-z0-9])g\s*="), STRESS_UNITS),
    "shear_strength": (re.compile(r"\bstrength\w*(?![\s-]*ratio)|\ballowable\w*|τ|\btau\b"), STRESS_UNITS),
}
TIED_AS = {"patch_overlap": "overlap", "cover_overlap": "overlap"}
# A bond's adhesive (ADR-0171 amendment 9), its values tied to their words as a repair's are, by its own keywords: a peel strength is
# not a shear strength, so "strength" after "peel" is the peel's. Its Poisson's ratio is a bare number right after its label.
BOND_TIES: dict[str, tuple[re.Pattern, dict[str, Decimal]]] = {
    "adhesive_thickness": REPAIR_TIES["adhesive_thickness"],
    "shear_modulus": REPAIR_TIES["shear_modulus"],
    "shear_strength": (re.compile(r"(?<!peel\s)(?<!peel-)\b(?:strength\w*(?![\s-]*ratio)|allowable\w*)|τ|\btau\b"), STRESS_UNITS),
    # the whole label, so its nearest value is the one after "peel strength", not a shear strength before "peel"
    "peel_strength": (re.compile(r"\bpeel\w*(?:[\s-]+(?:strength|allowable)\w*)?"), STRESS_UNITS),
}
BOND_NEEDS = ("adhesive_thickness", "shear_modulus", "poisson_ratio")  # a layer the solve takes: `part_setup.read_adhesive`
BOND_WORDS = {"adhesive_thickness": "thickness", "shear_modulus": "shear modulus", "poisson_ratio": "Poisson's ratio",
              "shear_strength": "shear strength", "peel_strength": "peel strength", "adhesive_name": "name"}
POISSON = re.compile(r"\bpoisson'?s?\s+ratio\b|(?<![a-z0-9])(?:nu|ν)(?![a-z0-9])")
# an adhesive layer named in words: without one, and with no value of one, two walls are bonded directly (tied)
ADHESIVE_SAID = re.compile(r"\badhesives?\b|\b(?:bond|glue)[\s-]?lines?\b")
MOST_POISSON = Decimal("0.49")  # part_setup.ADHESIVE_LIMITS["poisson_ratio"]
MOST_NAME = 60
_SIGNED = r"([-+]?(?:\d+(?:\.\d*)?|\.\d+))"
_LENGTH_WORD = r"(?:\s*(mm|cm|m|inch(?:es)?|in(?!\s+(?:the|a|an|its|this|that|each|every)\b)|millimet(?:re|er)s?)(?![a-z]))"
POINT_EACH = re.compile(rf"(?<![a-z0-9])x\s*=\s*{_SIGNED}{_LENGTH_WORD}?\s*,?\s*(?:and\s+)?y\s*=\s*{_SIGNED}{_LENGTH_WORD}?\s*,?\s*"
                        rf"(?:and\s+)?z\s*=\s*{_SIGNED}{_LENGTH_WORD}?")
POINT_TRIPLE = re.compile(rf"\(\s*{_SIGNED}\s*,\s*{_SIGNED}\s*,\s*{_SIGNED}\s*\){_LENGTH_WORD}")
COORDINATE = re.compile(rf"{_SIGNED}{_LENGTH_WORD}?")
WEAKEST = re.compile(r"\bweakest\b|\b(?:lowest|least|smallest|minimum)\s+strength[\s-]*ratio|"
                     r"\bstrength[\s-]*ratio\s+is\s+(?:the\s+)?(?:lowest|least|smallest)")
_COUNTED = r"(\d+|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)"
STEPS_SAID = re.compile(rf"(?<![\w.]){_COUNTED}\s*-?\s*steps?\b")
PLIES_PER_STEP = re.compile(rf"(?<![\w.]){_COUNTED}\s*(?:plies|ply|layers?)\s+(?:per|a|an|each|every|in\s+each|to\s+each|for\s+each)\s+"
                            r"step\b")
# The kind, the side and an external patch's shape, only as the words name them: flush (a scarf or a stepped cut filled level) unless
# the words name an external patch; the side by its letter, or the outer or the inner side by what the map says side A is.
FLUSH = re.compile(r"\bflush\b|\bscarf\w*")
STEPPED = re.compile(r"\bstepped\b|\bstep[\s-]?lap\w*")
EXTERNAL = re.compile(r"\bexternal\b(?!\s+(?:side|face|surface))|\bdoubler\w*|\bbonded\s+(?:on\s+top|over|onto)\b|\bon\s+top\b|"
                      r"\bpatch\s+over\b|\boverlay\w*|\bover\s+the\s+hole\b")
SIDE_LETTER = re.compile(r"\bside\s+([ab])\b")
OUTER = re.compile(r"\boutside\b|\bouter\s+(?:side|face|surface)\b|\bexterior\b")
INNER = re.compile(r"\binside\b|\binner\s+(?:side|face|surface)\b|\binterior\b")
# a side named by words the map does not say ("from the top", "the underside"): asked back, never taken for side A
SIDE_OTHER = re.compile(r"\bfrom\s+(?:the\s+)?(?:top|bottom|above|below|upper\s+side|lower\s+side|front|back)\b|\bunderside\b|"
                        r"\b(?:top|bottom)\s+(?:side|face|surface)\b")
ROUND = re.compile(r"\b(?:round|circular|circle|disc|disk)\b")
STRIP = re.compile(r"\b(?:strip|band|full[\s-]?width)\b")
COVER = re.compile(r"\b(?:cover|cap)\s+(?:ply|plies|layers?)\b")
# A verdict asked of a repair: answered in the line in the server's words, never read as a number, and no answer step of it is kept.
VERDICT_ASKED = re.compile(r"\bstrong\s+enough\b|\bhow\s+strong\b|\bmargins?\b|\bsafety[\s-]*factors?\b|\bfactors?\s+of\s+safety\b|"
                           r"\breserve[\s-]*factors?\b|\b(?:fos|sf|rf)\b|\bsafe\b|\bhold\s+up\b|\bhold\s+the\s+load\b|"
                           r"\b(?:will|would|does|can|is)\s+(?:it|the\s+repair|the\s+patch)\s+(?:hold|survive|work|pass|fail)\w*")

# The same verdict asked in other words, as an answer step after a repair: how the wall's load stands to the adhesive's elastic limit load,
# which the repair's own line gives side by side (the real-model check of PR 349: "how far is the skin's load at the repair below the
# adhesive's elastic limit load?"). No answer step of it is kept either.
ELASTIC_ASKED = re.compile(r"\belastic(?:\s+limit|\s+range)?\b|\byield\w*\b")
# Whether a repair can be worked, asked as a yes-no ("can it repair a dent in the upper skin"): the question back opens with the yes.
CAN_ASKED = re.compile(r"^\s*(?:can|could)\s+(?:it|you|we|this|the\s+(?:agent|software|part))\b|\bis\s+it\s+possible\b|"
                       r"\bare\s+you\s+able\b|\bis\s+there\s+a\s+way\b")
CAN_ANSWER = "Yes, a repair can be worked on {where}: the damage is cut out as a hole and repaired in steps."

AT_WORDS = part_group.AT_WORDS
# What each tool does and takes, in the words the model is shown: the one tool list's (ADR-0183, `tool_groups/part.py`), in the order the
# planner offers them.
TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("part_planner", TOOLS, "part")


class PartPlanRefused(ValueError):
    """A part map or a setup the planner cannot plan on, in a plain sentence (the route answers 422)."""


class CheckRefused(ValueError):
    """The setup's check refused the map or the setup it was given, in the check's own sentence."""


class ChangeRefused(ValueError):
    """A change that cannot be made on the setup as the changes before it leave it: `index` is the change's place, from 1."""

    def __init__(self, index: int, reason: str):
        super().__init__(reason)
        self.index, self.reason = index, reason


Checker = Callable[..., dict[str, Any]]  # (map, setup) to the check, and (map, setup, damaged) with what the damaged part was read as (ADR-0237)


# ===================================================================================================== what the planner reads

@dataclass(frozen=True)
class Edge:
    wall: str
    id: str
    length_mm: float
    centre_mm: tuple[float, float, float] | None
    meets: tuple[str, ...] | None  # a surface's edge: the walls it meets; None for a solid's, whose every side face is free
    face: int | None  # a solid's edge: its face in the file
    shape: str | None = None  # line, curve or arc, as the wall's outline loop draws it; None where the map does not say
    hole: bool = False  # a hole's bore (ADR-0171 amendment 20): `id` is the hole's (H1), `length_mm` its rim's, `centre_mm` its centre

    @property
    def key(self) -> tuple[str, str]:
        return self.wall, self.id

    @property
    def free(self) -> bool:
        return not self.meets


@dataclass
class Wall:
    id: str
    name: str | None
    drawn_as: str
    shape: str | None
    role: str | None
    size_mm: list[float]
    thickness_mm: float | None
    along: tuple[float, float, float] | None
    centre_mm: tuple[float, float, float] | None
    normal: tuple[float, float, float] | None  # out of side A, for a flat wall
    side_a: str | None  # outer (a curved wall's) or upward (a flat one's), as the map says
    edges: list[Edge]
    holes: list[Edge] = field(default_factory=list)


@dataclass
class EdgeGroup:
    """Edges a support or a force may go on, as the server found them: `edges` every wall's edge in it (two walls' edges along one seam
    both), `walls` the walls they are of, `lies_in` the walls lying wholly in an end, and `end` the axis, side and coordinate of an end."""

    id: str
    words: str
    edges: list[Edge]
    walls: list[str]
    lies_in: list[str] = field(default_factory=list)
    end: tuple[int, str, float] | None = None
    mirrors: str | None = None  # the end across the part from it, when the part's shape is its own mirror image between them
    out: tuple[int, str] | None = None  # a clicked edge's: the axis and side it faces out of its wall, the way a pull on it goes (ADR-0255)

    @property
    def faces(self) -> tuple[int, str] | None:
        """The axis and side a pull on these edges goes: an end's, or a clicked edge's."""
        return self.end[:2] if self.end is not None else self.out


@dataclass
class Offer:
    """A part map and a setup as the planner reads them."""

    part_map: dict[str, Any]
    setup: dict[str, Any]
    nameless_map: dict[str, Any]
    walls: dict[str, Wall]
    groups: dict[str, EdgeGroup]
    canonical: dict[tuple[str, str], tuple[str, str]]
    directions: dict[str, dict[str, Any]]
    materials: dict[str, dict[str, Any]]
    kind: dict[str, Any]
    axes: list[dict[str, Any]]
    span: int | None  # the global axis a wing's span lies along, when it lies along one
    root_open: bool  # the map says which end is the root is not in the shape
    names: list[tuple[str, list[str]]]  # every wall's and body's name with the walls it names, for `names_in` alone
    panel: "Panel | None" = None  # the part as an open-hole coupon, when it is one flat rectangular panel with one round hole at its middle
    # the tools of the stage being planned, when a stage's agents plan it alone (ADR-0206 amendment 11); None: every tool of the planner
    stage_tools: tuple[str, ...] | None = None
    # the damage and the patch of the damaged part the page holds (ADR-0237, `part_damage_plan.held`): what a sentence that changes one of
    # their values keeps; None before one was run
    damaged: dict[str, Any] | None = None
    clicks: list[part_clicks.Click] = field(default_factory=list)  # the places clicked for the sentence (ADR-0255)
    click_groups: dict[tuple[str, str], str] = field(default_factory=dict)  # the edge group of each edge and hole clicked


def nameless(part_map: Any) -> Any:
    """A copy of a part map with no name in it: the part's, each wall's and each body's (R-11). The setup's check is given this copy, so
    no problem it states names a wall by the file's text, and nothing it says to the model or keeps on a plan does."""
    out = copy.deepcopy(part_map)
    if not isinstance(out, dict):
        return out
    if "name" in out:
        out["name"] = None
    for key in ("walls", "bodies"):
        for entry in out.get(key) if isinstance(out.get(key), list) else []:
            if isinstance(entry, dict) and "name" in entry:
                entry["name"] = None
    return out


def _finite(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(float(value)):
        return None
    return float(value)


def _vec(value: Any) -> tuple[float, float, float] | None:
    """Three finite numbers, or None."""
    if not isinstance(value, list) or len(value) != 3:
        return None
    numbers = [_finite(v) for v in value]
    return None if None in numbers else (numbers[0], numbers[1], numbers[2])


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _unit(vector: tuple[float, float, float]) -> tuple[float, float, float] | None:
    length = math.hypot(*vector)
    return None if length == 0 else (vector[0] / length, vector[1] / length, vector[2] / length)


def _dot(a, b) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _mm(value: float) -> str:
    """A coordinate or a size in the server's words: to a tenth of a millimetre, no trailing zeros."""
    text = f"{value:.1f}".rstrip("0").rstrip(".")
    return "0" if text in ("-0", "") else text


def _axis_of(vector: tuple[float, float, float] | None) -> str | None:
    """The signed axis a direction lies along (`+y`), when it is within `ALIGNED_DEGREES` of one."""
    unit = _unit(vector) if vector is not None else None
    if unit is None:
        return None
    for k, axis in enumerate(AXES):
        if abs(unit[k]) >= math.cos(math.radians(ALIGNED_DEGREES)):
            return ("+" if unit[k] > 0 else "-") + axis
    return None


def _direction_words(vector: tuple[float, float, float]) -> str:
    return _axis_of(vector) or "(" + ", ".join(f"{v:.2f}".rstrip("0").rstrip(".") for v in vector) + ")"


# A part offered as the open-hole coupon (ADR-0089 amendment 9, ADR-0171 amendment 6): one flat wall drawn at its mid-surface, joined to
# nothing, whose outline is a rectangle (its four edges two pairs of its sides, its area the rectangle's less its one round hole) with
# that hole at its middle. The coupon is worked on the FEA page, whose assistant reads the rest of the engineer's words.
PANEL_SHARE = 1e-4  # how far the wall's area, and each edge's length, may lie from the rectangle's, as a share of it
PANEL_MIDDLE_SHARE = 1e-3  # how far the hole's centre may lie from the rectangle's middle, as a share of its diagonal


@dataclass(frozen=True)
class Panel:
    """A part that is an open-hole coupon: its wall, its two sides (each a direction and a length, the wall's `along` first) and the
    hole's diameter, in millimetres."""

    wall: str
    sides: tuple[tuple[tuple[float, float, float], float], tuple[tuple[float, float, float], float]]
    hole_mm: float

    def coupon(self, direction: str | None) -> tuple[float, float] | str:
        """The coupon's length (along the pull) and width, or why the pull is not along a side: along the side `direction` names (a
        signed axis of `DIRECTIONS`), or along the longer side when it names none, as a coupon is pulled along its length."""
        (along, a), (across, b) = self.sides
        if direction is None:
            return (a, b) if a >= b else (b, a)
        axis = tuple(float(k == AXES.index(direction[1])) for k in range(3))
        aligned = math.cos(math.radians(ALIGNED_DEGREES))
        if abs(_dot(axis, along)) >= aligned:
            return a, b
        if abs(_dot(axis, across)) >= aligned:
            return b, a
        return (f"the pull along {direction[1]} is not along a side of the panel; an open-hole coupon is pulled along one of its sides, "
                f"here {_direction_words(along)} or {_direction_words(across)}")


def open_hole_panel(part_map: dict[str, Any]) -> Panel | None:
    """The part as an open-hole coupon, or None when it is not one flat rectangular panel with one round hole at its middle."""
    walls = part_map.get("walls") if isinstance(part_map.get("walls"), list) else []
    bodies = part_map.get("bodies") if isinstance(part_map.get("bodies"), list) else []
    if len(walls) != 1 or len(bodies) != 1 or not isinstance(walls[0], dict):
        return None
    wall = walls[0]
    shape = wall.get("shape") if isinstance(wall.get("shape"), dict) else {}
    holes = wall.get("holes") if isinstance(wall.get("holes"), list) else []
    edges = [e for e in wall.get("edges") or [] if isinstance(e, dict)]
    if (shape.get("is") != "flat" or wall.get("drawn_as") != "mid-surface" or wall.get("joins") or part_map.get("wall_joins")
            or len(holes) != 1 or not isinstance(holes[0], dict) or holes[0].get("is") != "round" or len(edges) != 4):
        return None
    size = wall.get("size_mm") if isinstance(wall.get("size_mm"), list) else []
    sides = [_finite(v) for v in size]
    diameter, area = _finite(holes[0].get("diameter_mm")), _finite(wall.get("area_mm2"))
    along, normal, centre = _vec(wall.get("along")), _vec(wall.get("normal")), _vec(holes[0].get("centre_mm"))
    middles = [_vec(e.get("centre_mm")) for e in edges]
    lengths = [_finite(e.get("length_mm")) for e in edges]
    if (len(sides) != 2 or None in sides or diameter is None or area is None or along is None or normal is None or centre is None
            or None in middles or None in lengths):
        return None
    a, b = sides
    along, normal = _unit(along), _unit(normal)
    if along is None or normal is None or not 0 < diameter < min(a, b):
        return None
    if abs(area - (a * b - math.pi * diameter ** 2 / 4)) > PANEL_SHARE * a * b:
        return None  # an outline other than the rectangle: a notch, a slot, a corner cut
    if any(abs(x - y) > PANEL_SHARE * max(a, b) for x, y in zip(sorted(lengths), sorted([a, a, b, b]), strict=True)):
        return None
    middle = tuple(sum(m[k] for m in middles) / 4 for k in range(3))
    if math.dist(middle, centre) > PANEL_MIDDLE_SHARE * math.hypot(a, b):
        return None
    across = (normal[1] * along[2] - normal[2] * along[1], normal[2] * along[0] - normal[0] * along[2], normal[0] * along[1] - normal[1] * along[0])
    return Panel(wall=str(wall.get("id")), sides=((along, a), (across, b)), hole_mm=diameter)


def coupon_change(length: float, width: float, hole: float) -> dict[str, Any]:
    """What the coupon step carries to the FEA page (ADR-0171 amendment 6): the coupon's test and sizes from the part map, and the
    sentence the coupon's assistant is given first, ahead of the engineer's own words, in the server's words."""
    return {"action": "coupon", "test": "open-hole tension", "length_mm": length, "width_mm": width, "hole_diameter_mm": hole,
            "says": (f"An open-hole tension coupon {_mm(length)} mm long and {_mm(width)} mm wide, with a {_mm(hole)} mm diameter hole at its "
                     "centre, pulled along its length, with no tabs and no test standard")}


def tools_on_offer(offer: "Offer") -> list[str]:
    """The tools a plan on this part may name: every one, or those of the stage's agents when a stage is planned by them alone; the
    coupon step only on a part that is an open-hole coupon."""
    on = [tool for tool in TOOLS if (tool != "coupon" or offer.panel is not None) and (offer.stage_tools is None or tool in offer.stage_tools)]
    if offer.damaged is None or "change_damaged" not in on:
        return [tool for tool in on if tool != "change_damaged"]
    # a damaged part shown is changed by the one form that says what each thing is now, and by no step that copies words (ADR-0237 amendment 10)
    return [tool for tool in on if tool not in (("damage",) if len(offer.walls) > 1 else ("damage", "layup", "add_plies", "change_material"))]


def coupon_line(length: float, width: float, hole: float) -> str:
    """The coupon step's line, in the server's words: the coupon the panel opens as, its sizes from the part map."""
    return (f"Open the panel as an open-hole tension coupon on the FEA page: {_mm(length)} mm long along the pull, {_mm(width)} mm wide, "
            f"with its {_mm(hole)} mm hole at the centre. The coupon's assistant reads the rest of your message there")


def read_offer(part_map: dict[str, Any], setup: dict[str, Any], damaged: Any = None) -> Offer:
    """What the planner reads of a map and a setup that the setup's check has read (so their shape is one): the walls with their edges,
    the edge groups, the directions, the library's ply materials, the names (for matching the sentence's words alone). A value the
    planner reads that the check does not (a position, a direction) is skipped where it is not three finite numbers. PartPlanRefused
    for a map past `MOST_WALLS` walls, or one with no wall. `damaged` is the damage and patch the page last ran (ADR-0237)."""
    from . import part_damage_plan
    raw_walls = part_map.get("walls") if isinstance(part_map.get("walls"), list) else []
    if not raw_walls:
        raise PartPlanRefused("The part map holds no wall, so there is nothing to plan on")
    if len(raw_walls) > MOST_WALLS:
        raise PartPlanRefused(f"The part has {len(raw_walls)} walls; a part is planned here with at most {MOST_WALLS}")
    walls: dict[str, Wall] = {}
    for entry in raw_walls:
        wall_id = entry["id"]
        edges = []
        for edge in entry.get("edges") or []:
            meets = edge.get("meets")
            edges.append(Edge(wall=wall_id, id=edge["id"], length_mm=float(edge["length_mm"]), centre_mm=_vec(edge.get("centre_mm")),
                              meets=tuple(str(m) for m in meets) if isinstance(meets, list) else None,
                              face=edge.get("face") if isinstance(edge.get("face"), int) and not isinstance(edge.get("face"), bool) else None))
        shape = entry.get("shape") if isinstance(entry.get("shape"), dict) else {}
        role = entry.get("role") if isinstance(entry.get("role"), dict) else {}
        side_a = entry.get("side_a") if isinstance(entry.get("side_a"), dict) else {}
        size = entry.get("size_mm") if isinstance(entry.get("size_mm"), list) else []
        drawn = {piece.get("edge"): piece.get("is") for loop in entry.get("loops") or [] if isinstance(loop, dict)
                 for piece in loop.get("pieces") or [] if isinstance(piece, dict) and piece.get("edge")}
        edges = [dataclasses.replace(e, shape=_text(drawn.get(e.id))) for e in edges]
        holes = []
        for hole in entry.get("holes") or []:
            if isinstance(hole, dict) and isinstance(hole.get("id"), str):
                across = _finite(hole.get("diameter_mm"))
                holes.append(Edge(wall=wall_id, id=hole["id"], length_mm=math.pi * across if across else 0.0,
                                  centre_mm=_vec(hole.get("centre_mm")), meets=None, face=None, shape=_text(hole.get("is")), hole=True))
        walls[wall_id] = Wall(id=wall_id, name=_text(entry.get("name")), drawn_as=str(entry.get("drawn_as")), shape=_text(shape.get("is")),
                              role=_text(role.get("is")), size_mm=[v for v in (_finite(s) for s in size) if v is not None],
                              thickness_mm=_finite(entry.get("thickness_mm")), along=_vec(entry.get("along")),
                              centre_mm=_vec(entry.get("centre_mm")), normal=_vec(entry.get("normal")),
                              side_a=_text(side_a.get("is")), edges=edges, holes=holes)
    kind = part_map.get("kind") if isinstance(part_map.get("kind"), dict) else {}
    axes = [{"direction": d, "size_mm": _finite(a.get("size_mm"))} for a in (part_map.get("axes") or []) if isinstance(a, dict)
            for d in [_vec(a.get("direction"))] if d is not None and _unit(d) is not None][:3]
    span_axis = _axis_of(_vec(kind.get("span_axis"))) if kind.get("is") == "wing" else None
    span = AXES.index(span_axis[1]) if span_axis else None
    root_open = any(isinstance(item, str) and re.search(r"\broot\b", item, re.IGNORECASE) for item in kind.get("open") or [])
    groups, canonical = _edge_groups(part_map, walls, span)
    names: list[tuple[str, list[str]]] = [(wall.name, [wall.id]) for wall in walls.values() if wall.name]
    for body in part_map.get("bodies") or []:
        if isinstance(body, dict) and _text(body.get("name")):
            own = [w for w in body.get("walls") or [] if w in walls]
            if own and (body["name"], own) not in names:  # a surface model's body is often its one wall, named the same
                names.append((body["name"], own))
    return Offer(part_map=part_map, setup=setup, nameless_map=nameless(part_map), walls=walls, groups=groups, canonical=canonical,
                 directions=_directions(axes, walls, kind.get("is") == "wing", span), materials=ply_materials(), kind=kind, axes=axes,
                 span=span, root_open=root_open, names=names, panel=open_hole_panel(part_map), damaged=part_damage_plan.held(damaged))


def with_clicks(offer: Offer, clicks: list[part_clicks.Click]) -> Offer:
    """The offer with the places clicked for the sentence (ADR-0255): each clicked edge or hole an edge group of its own, where no group is
    it alone, with the way it faces. A part with a place clicked is planned here, never opened as a coupon, which has no place of its own."""
    if not clicks:
        return offer
    groups, mine = dict(offer.groups), {}
    for click in clicks:
        if click.kind not in ("edge", "hole"):
            continue
        wall = offer.walls[click.wall]
        edge = next(e for e in (wall.holes if click.kind == "hole" else wall.edges) if e.id == click.id)
        alone = next((g.id for g in groups.values() if {offer.canonical[e.key] for e in g.edges} == {offer.canonical[edge.key]}), None)
        ident = alone or f"{click.kind}-{click.wall}-{click.id}"
        group = groups[alone] if alone else EdgeGroup(ident, _hole_words(edge) if edge.hole else _edge_words(edge, wall), [edge], [edge.wall])
        groups[ident] = dataclasses.replace(group, out=part_clicks.outward(offer.part_map, click))
        mine[click.key] = ident
    return dataclasses.replace(offer, groups=groups, clicks=list(clicks), click_groups=mine, panel=None)


def _box(part_map: dict[str, Any], edges: list[Edge]) -> tuple[list[float], list[float]] | None:
    """The part's box: its bodies' boxes together, or where the bodies state none, its edges' middles."""
    lows, highs = [], []
    for body in part_map.get("bodies") or []:
        box = body.get("box_mm") if isinstance(body, dict) else None
        if isinstance(box, list) and len(box) == 2 and _vec(box[0]) and _vec(box[1]):
            lows.append(_vec(box[0]))
            highs.append(_vec(box[1]))
    if not lows:
        lows = highs = [edge.centre_mm for edge in edges if edge.centre_mm is not None]
    if not lows:
        return None
    return [min(low[k] for low in lows) for k in range(3)], [max(high[k] for high in highs) for k in range(3)]


def _mirrored(part_map: dict[str, Any], edges: list[Edge], k: int, twice_middle: float, tol: float) -> bool:
    """Whether the part is its own mirror image across the plane halfway between its two ends along axis k: each edge's middle
    reflected there is the middle of an edge as long, and each hole's centre the centre of a hole of the same kind and size. Then the
    two ends are alike, and either may be the one the words name."""
    holes = []
    for wall in part_map.get("walls") or []:
        for hole in (wall.get("holes") or []) if isinstance(wall, dict) else []:
            centre = _vec(hole.get("centre_mm")) if isinstance(hole, dict) else None
            if centre is None:
                return False
            holes.append((centre, (hole.get("is"), hole.get("diameter_mm"), hole.get("size_mm"))))
    places = [(edge.centre_mm, edge.length_mm) for edge in edges] + holes
    if any(centre is None for centre, _ in places):
        return False
    slack = 10 * tol

    def same(a, b) -> bool:
        return (abs(a - b) <= slack if isinstance(a, (int, float)) and isinstance(b, (int, float))
                else all(same(x, y) for x, y in zip(a, b, strict=True)) if isinstance(a, (list, tuple)) and isinstance(b, (list, tuple))
                and len(a) == len(b) else a == b)

    for centre, size in places:
        image = list(centre)
        image[k] = twice_middle - image[k]
        if not any(same(size, other_size) and same(image, list(other)) for other, other_size in places):
            return False
    return True


def _edge_groups(part_map: dict[str, Any], walls: dict[str, Wall], span: int | None) -> tuple[dict[str, EdgeGroup], dict]:
    """The edge groups (see the module) and each edge's canonical edge: the first one, in the map's order, along the same seam (two
    surfaces' edges with the same middle and length). A solid's edges are each their own: two walls of a solid share a side face, each
    with its own part of it."""
    edges = [edge for wall in walls.values() for edge in wall.edges]
    box = _box(part_map, edges)
    size = max((box[1][k] - box[0][k] for k in range(3)), default=0.0) if box else 0.0
    tol = 1e-3 + 1e-6 * size
    canonical: dict[tuple[str, str], tuple[str, str]] = {}
    buckets: dict[tuple[int, int, int], list[Edge]] = {}
    step = 10 * tol
    for edge in edges:
        found = None
        if edge.meets is not None and edge.centre_mm is not None:  # a solid's walls share a side face, each its own part of it
            cell = tuple(round(c / step) for c in edge.centre_mm)
            for near in ((cell[0] + i, cell[1] + j, cell[2] + k) for i in (-1, 0, 1) for j in (-1, 0, 1) for k in (-1, 0, 1)):
                for other in buckets.get(near, []):
                    if (all(abs(a - b) <= tol for a, b in zip(edge.centre_mm, other.centre_mm, strict=True))
                            and abs(edge.length_mm - other.length_mm) <= tol + 1e-6 * edge.length_mm):
                        found = other
                        break
                if found is not None:
                    break
            if found is None:
                buckets.setdefault(cell, []).append(edge)
                found = edge
        canonical[edge.key] = (found or edge).key

    groups: dict[str, EdgeGroup] = {}
    if box is not None:
        extents = [box[1][k] - box[0][k] for k in range(3)]
        flat = any(extent <= tol for extent in extents)
        for k, axis in enumerate(AXES):
            extent = extents[k]
            if extent <= tol:
                continue  # the part is flat across this axis: its ends would be all of it
            # a flat part's ends lie across its length (its longest axis); across its width it has an edge there (ADR-0171 amendment
            # 14: "the end at y = 80 mm" named a panel's long edge). A part with depth keeps its ends along every axis.
            kind = "edge" if flat and span is None and extent < max(extents) - tol else "end"
            slack = tol + END_SHARE * extent  # a body's box in the map may stand a little off its faces (the kernel's own tolerance)
            for side, extreme in (("low", box[0][k]), ("high", box[1][k])):
                at = [edge for edge in edges if edge.centre_mm is not None and abs(edge.centre_mm[k] - extreme) <= slack]
                if not at:
                    continue
                coord = sum(edge.centre_mm[k] for edge in at) / len(at)
                owners = list(dict.fromkeys(edge.wall for edge in at))
                lies_in = [w for w in owners if all(e.centre_mm is not None and abs(e.centre_mm[k] - extreme) <= slack for e in walls[w].edges)]
                words = f"the {kind} at {axis} = {_mm(coord)} mm" + (", an end of the span" if span == k else "")
                groups[f"end-{axis}-{side}"] = EdgeGroup(f"end-{axis}-{side}", words, at, owners, lies_in, (k, side, coord))
        if span is None:  # a wing's root and tip are told apart by `root_of`, never taken as alike
            for k, axis in enumerate(AXES):
                low, high = groups.get(f"end-{axis}-low"), groups.get(f"end-{axis}-high")
                if low is not None and high is not None and _mirrored(part_map, edges, k, box[0][k] + box[1][k], tol):
                    low.mirrors, high.mirrors = high.id, low.id
    seen = [frozenset(canonical[e.key] for e in group.edges) for group in groups.values()]
    for wall in walls.values():
        free = [edge for edge in wall.edges if edge.free]
        kept = frozenset(canonical[e.key] for e in free)
        if not free or kept in seen:
            continue
        seen.append(kept)
        words = (f"every edge of {wall.id}, none meeting another wall" if len(free) == len(wall.edges) else
                 f"the free edge of {wall.id}, meeting no other wall" if len(free) == 1 else f"the free edges of {wall.id}, meeting no other wall")
        groups[f"free-{wall.id}"] = EdgeGroup(f"free-{wall.id}", words, free, [wall.id])
    # each free edge of a wall's own outline, and each hole's bore, a place of its own (ADR-0171 amendment 20): a rib held at its spar
    # holes, a curved outline held along its lower edge. An edge already a group alone is not offered twice.
    own = [edge for wall in walls.values() for edge in wall.edges if edge.free
           and frozenset([canonical[edge.key]]) not in seen]
    if len(own) <= MOST_NAMED_EDGES:
        for edge in own:
            groups[f"edge-{edge.wall}-{edge.id}"] = EdgeGroup(f"edge-{edge.wall}-{edge.id}", _edge_words(edge, walls[edge.wall]), [edge],
                                                              [edge.wall])
    bores = [hole for wall in walls.values() for hole in wall.holes]
    for hole in bores:
        canonical[hole.key] = hole.key
    if len(bores) <= MOST_NAMED_HOLES:
        for hole in bores:
            groups[f"hole-{hole.wall}-{hole.id}"] = EdgeGroup(f"hole-{hole.wall}-{hole.id}", _hole_words(hole), [hole], [hole.wall])
    return groups, canonical


def _side_of(edge: Edge, wall: Wall) -> str | None:
    """The side of a flat wall an edge of it lies on, as +x, -y, ...: the axis in the wall's plane along which the edge's middle stands
    farthest out from the wall's centre, measured against the farthest any of its edges stands that way; None where no one axis does
    clearly, or the wall is not flat."""
    if wall.normal is None or wall.centre_mm is None or edge.centre_mm is None or _unit(wall.normal) is None:
        return None
    normal = _unit(wall.normal)
    shares = []
    for k in range(3):
        if abs(normal[k]) > 0.5:
            continue
        reach = max((abs(e.centre_mm[k] - wall.centre_mm[k]) for e in wall.edges if e.centre_mm is not None), default=0.0)
        if reach > 1e-9:
            shares.append(((edge.centre_mm[k] - wall.centre_mm[k]) / reach, k))
    shares.sort(key=lambda share: -abs(share[0]))
    if not shares or abs(shares[0][0]) < 0.5 or (len(shares) > 1 and abs(shares[0][0]) - abs(shares[1][0]) < 0.2):
        return None
    share, k = shares[0]
    return ("+" if share > 0 else "-") + AXES[k]


def _edge_words(edge: Edge, wall: Wall) -> str:
    """A wall's own edge in the server's words: its id, how it is drawn, its length, the side of the wall it lies on and, for a straight
    one, its middle (a curve's middle in the map is its centre of length, off the curve)."""
    drawn = {"line": "a straight edge", "curve": "a curved edge", "arc": "an arc"}.get(edge.shape or "", "an edge")
    side = _side_of(edge, wall)
    words = f"edge {edge.id} of {wall.id}, {drawn} {_mm(edge.length_mm)} mm long" + (f", on its {side} side" if side else "")
    if edge.shape == "line" and edge.centre_mm is not None:
        words += f", its middle at ({', '.join(_mm(v) for v in edge.centre_mm)}) mm"
    return words


def _hole_words(hole: Edge) -> str:
    """A hole's bore in the server's words: its id, its kind, its size across and its centre."""
    across = f", {_mm(hole.length_mm / math.pi)} mm across" if hole.shape == "round" and hole.length_mm > 0 else ""
    centre = f", its centre at ({', '.join(_mm(v) for v in hole.centre_mm)}) mm" if hole.centre_mm is not None else ""
    return f"the bore of hole {hole.id} of {hole.wall} ({hole.shape or 'a hole'}{across}{centre})"


def _directions(axes: list[dict[str, Any]], walls: dict[str, Wall], wing: bool, span: int | None) -> dict[str, dict[str, Any]]:
    """The directions 0 degrees may point, by id: x, y and z; the part's own axes in plain words (a wing's span, chord and depth, else its
    length, width and thickness); each wall's own length (`own`); and one wall's own length for every wall of a step (`along-W3`)."""
    out: dict[str, dict[str, Any]] = {}
    for k, axis in enumerate(AXES):
        out[axis] = {"words": f"along {axis}", "short": f"along {axis}", "vector": [1.0 if j == k else 0.0 for j in range(3)]}
    roles = ["the length", "the width", "the thickness"]
    if not wing and walls and all(w.shape == "flat" for w in walls.values()) and any(e.shape == "curve" for w in walls.values() for e in w.edges):
        # a flat part cut to a free curve, a rib's airfoil: its length is the chord an engineer names (ADR-0171 amendment 20)
        roles[0] = "the chord, its length"
    if wing:
        order = sorted(range(len(axes)), key=lambda n: (0 if span is not None and _axis_of(axes[n]["direction"]) in (f"+{AXES[span]}", f"-{AXES[span]}") else 1, n))
        roles = [None] * len(axes)
        for place, n in enumerate(order):
            roles[n] = ["the span", "the chord", "the depth"][place]
    ordinals = ["first", "second", "third"]
    for n, axis in enumerate(axes):
        aligned = _axis_of(axis["direction"])
        role = roles[n] if n < len(roles) else None
        shown_mm = _mm(axis["size_mm"]) if axis["size_mm"] is not None else "0"
        size = f", {shown_mm} mm" if shown_mm != "0" else ""  # a surface's thickness is its layup's: no size of 0
        where = aligned[1] if aligned else _direction_words(axis["direction"])
        out[f"axis-{n + 1}"] = {"words": f"along the part's {ordinals[n]} axis, {role}{size} ({where})", "short": f"along {role} ({where})",
                                "vector": list(_unit(axis["direction"]))}
    out[OWN] = {"words": "along each wall's own length (its runs_along)", "short": "along each wall's own length", "vector": None}
    for wall in walls.values():
        if wall.along is not None and _unit(wall.along) is not None:
            out[f"along-{wall.id}"] = {"words": f"along {wall.id}'s own length, for every wall of the step", "short": f"along {wall.id}'s length",
                                       "vector": list(_unit(wall.along))}
    return out


@lru_cache(maxsize=1)
def _library_plies() -> tuple[tuple[str, str, float | None], ...]:
    """The library's ply materials, as the setup's check takes them with no dataset named: each id, its name and its ply's thickness in
    mm (None when the library states none). A core, and a material whose own dataset makes no ply, are not offered."""
    found: list[tuple[str, str, float | None]] = []
    seen: set[str] = set()
    for dataset in list_datasets():
        material_id = dataset["material_id"]
        if material_id in seen:
            continue
        seen.add(material_id)
        try:
            if find_dataset(material_id, None).get("family") == CORE_FAMILY:
                continue
            material = library_material(material_id, None)
        except (ValueError, KeyError):
            continue
        ply = material.ply_thickness_m
        found.append((material_id, str(dataset.get("name") or material_id), None if ply is None else round(ply * 1000, 9)))
    return tuple(found)


def ply_materials() -> dict[str, dict[str, Any]]:
    return {material_id: {"name": name, "ply_mm": ply} for material_id, name, ply in _library_plies()}


# ===================================================================================================== the sentence's own words

def _id_words(ids: list[str]) -> str:
    """Ids in a sentence, a run of three or more in a row as a range: "W1 to W4", "W1, W3 and W5"."""
    runs: list[list[str]] = []
    for ident in ids:
        match = re.fullmatch(r"([A-Za-z]+)(\d+)", ident)
        last = runs[-1][-1] if runs else None
        previous = re.fullmatch(r"([A-Za-z]+)(\d+)", last) if last else None
        if match and previous and match.group(1) == previous.group(1) and int(match.group(2)) == int(previous.group(2)) + 1:
            runs[-1].append(ident)
        else:
            runs.append([ident])
    parts = [f"{run[0]} to {run[-1]}" if len(run) >= 3 else ", ".join(run) for run in runs]
    flat = ", ".join(parts)
    if len(parts) == 1 and len(runs[0]) != 2:
        return flat
    head, _, tail = flat.rpartition(", ")
    return f"{head} and {tail}" if head else tail


def _walls_words(walls: list[str], sentence: str, offer: Offer) -> str:
    """Walls in a step's line: the sentence's own words for them beside their ids when one name the sentence writes is exactly those
    walls ("the lower skin (W2)"), all of the part's walls counted ("all 9 walls (W1 to W9)"), otherwise their ids (ADR-0171
    amendment 1). Only the sentence's words are ever written, never a name as the file writes it (R-11)."""
    ids = _id_words(walls)
    for named in names_in(sentence, offer):
        if named["walls"] == walls:
            return f"the {named['words']} ({ids})"
    if len(walls) > 1 and walls == list(offer.walls):
        return f"all {len(walls)} walls ({ids})"
    return ids


def _side_words(walls: list[str], side: str, offer: Offer) -> str:
    """Which face a side of the walls is, as the map says, when it says the same for each: "the outer side" or "the inner side" of a
    curved wall, "facing +z" of a flat one; otherwise nothing."""
    said = set()
    for wall_id in walls:
        wall = offer.walls[wall_id]
        if wall.normal is not None:
            normal = wall.normal if side == "side_a" else tuple(-v for v in wall.normal)
            said.add(f"facing {_direction_words(normal)}")
        elif wall.side_a == "outer":
            said.add("the outer side" if side == "side_a" else "the inner side")
        else:
            return ""
    return said.pop() if len(said) == 1 else ""


def names_in(sentence: str, offer: Offer) -> list[dict[str, Any]]:
    """The words of the sentence that name walls: a wall's or a body's name the sentence writes whole (all of its words, in order, as
    whole words, case and marks aside, as `planner.choice_named` reads a choice), with the walls it names. The longest wins where two
    overlap ("upper skin" over "skin"). A name of fewer than three letters or digits, or one shaped like an id (W3, B1), names nothing.
    Only the sentence's own words are given, never the name as the file writes it."""
    text = _plain(sentence)
    found: list[tuple[int, int, str, list[str]]] = []
    for name, walls in offer.names:
        parts = re.findall(r"[a-z0-9]+", _plain(name))
        joined = "".join(parts)
        if len(joined) < 3 or not re.search(r"[a-z]", joined) or _ID_SHAPED.fullmatch(joined):
            continue
        match = re.search(r"(?<![a-z0-9])" + r"[^a-z0-9]*".join(map(re.escape, parts)) + r"(?![a-z0-9])", text)
        if match:
            found.append((match.start(), match.end(), match.group(0), walls))
    kept = [f for f in found if not any(o[0] <= f[0] and f[1] <= o[1] and (o[1] - o[0]) > (f[1] - f[0]) for o in found)]
    merged: dict[str, list[str]] = {}
    for _, _, words, walls in sorted(kept):
        merged.setdefault(words, [])
        merged[words] += [w for w in walls if w not in merged[words]]
    return [{"words": words, "walls": [w for w in offer.walls if w in walls]} for words, walls in merged.items()]


def _wall_named(wall_id: str, sentence: str, offer: Offer) -> bool:
    """Whether the sentence names a wall: by its id, or by words that name it."""
    if re.search(rf"(?<![a-z0-9]){wall_id.lower()}(?![a-z0-9])", _plain(sentence)):
        return True
    return any(wall_id in named["walls"] for named in names_in(sentence, offer))


def _axis_said(axis: str, text: str) -> bool:
    """Whether plain text names an axis as a direction: the letter on its own, not a place on it ("y = 0")."""
    return re.search(rf"(?<![a-z0-9]){axis}(?![a-z0-9])(?!\s*=)", text) is not None


def root_of(sentence: str, offer: Offer) -> tuple[str, str | None] | None:
    """Which end of a wing's span the sentence makes the root, when it says the root or the tip and the map leaves which end that is
    open: ("named", the end's group id) when the sentence also names one end of the span, by its place ("y = 0") or a wall lying in it;
    ("open", None) when it does not; None when the question does not arise. Where it names both ends, the one nearer the word."""
    if not offer.root_open or offer.span is None:
        return None
    text = _plain(sentence)
    said = list(ROOT_WORDS.finditer(text))
    axis = AXES[offer.span]
    low, high = offer.groups.get(f"end-{axis}-low"), offer.groups.get(f"end-{axis}-high")
    if not said or low is None or high is None:
        return None
    mentions: list[tuple[int, str]] = []
    for group in (low, high):
        for match in re.finditer(rf"(?<![a-z0-9]){axis}\s*=\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))", text):
            if abs(float(match.group(1)) - group.end[2]) <= 0.05 + 1e-6 * abs(group.end[2]):
                mentions.append((match.start(), group.id))
        for wall in group.lies_in:
            for match in re.finditer(rf"(?<![a-z0-9]){wall.lower()}(?![a-z0-9])", text):
                mentions.append((match.start(), group.id))
            for named in names_in(sentence, offer):
                if wall in named["walls"]:
                    mentions += [(m.start(), group.id) for m in re.finditer(re.escape(named["words"]), text)]
    if not mentions:
        return "open", None
    word = next((m for m in said if m.group(1) == "root"), said[0])
    nearest = min(mentions, key=lambda mention: abs(mention[0] - word.start()))[1]
    if word.group(1) == "tip":
        nearest = high.id if nearest == low.id else low.id
    return "named", nearest


def root_question(offer: Offer) -> str:
    """The question asked back when the sentence says the root or the tip and the part does not show which end it is: both ends of the
    span, in the server's words, by their place and the walls lying in them."""
    axis = AXES[offer.span]
    ends = []
    for side in ("low", "high"):
        group = offer.groups[f"end-{axis}-{side}"]
        lying = f", where {_id_words(group.lies_in)} {'lies' if len(group.lies_in) == 1 else 'lie'}" if group.lies_in else ""
        ends.append(f"the end at {axis} = {_mm(group.end[2])} mm{lying}")
    return f"Which end of the span is the root: {ends[0]}, or {ends[1]}?"


# ===================================================================================================== what the model sees

def _wall_view(wall: Wall) -> dict[str, Any]:
    side = None
    if wall.normal is not None:
        side = f"faces {_direction_words(wall.normal)}"
    elif wall.side_a == "outer":
        side = "the outer side"
    return {"id": wall.id, "role": wall.role, "shape": wall.shape, "drawn": "at its mid-surface" if wall.drawn_as == "mid-surface" else "solid",
            "thickness_mm": wall.thickness_mm, "size_mm": [round(v, 1) for v in wall.size_mm],
            "centre_mm": None if wall.centre_mm is None else [round(v, 1) for v in wall.centre_mm],
            "runs_along": None if wall.along is None else _direction_words(wall.along), "side_a": side}


def _stack_view(region: dict[str, Any]) -> dict[str, Any]:
    """A region's layup as it stands, its angles from side A and its ply thickness, so that a change of it is planned as what is added or
    swapped (ADR-0171 amendment 37); nothing for a region with a core or a layer of another kind."""
    plies = [p for p in region.get("plies") or [] if isinstance(p, dict)]
    if not plies or any(_finite(p.get("angle_degrees")) is None or not _finite(p.get("thickness_mm")) for p in plies):
        return {}
    sizes = list(dict.fromkeys(round(float(p["thickness_mm"]), 6) for p in plies))
    return {"layup": part_stack.stack_words(plies), "ply_mm": sizes[0] if len(sizes) == 1 else sizes}


def _setup_view(setup: dict[str, Any]) -> dict[str, Any]:
    """The setup as it stands, by ids and numbers: never a region's name."""
    regions = [{"id": r.get("id"), "walls": list(r.get("walls") or []), "plies": len(r.get("plies") or []),
                "materials": sorted({str(p.get("material")) for p in r.get("plies") or [] if isinstance(p, dict)}),
                **_stack_view(r), "zero_degrees": r.get("zero_degrees")} for r in setup.get("regions") or [] if isinstance(r, dict)]
    pieces = _pieces(setup)
    supports = []
    for s in setup.get("supports") or []:
        if not isinstance(s, dict):
            continue
        on = [p for p in s.get("on") or [] if isinstance(p, dict)]
        entry = {"id": s.get("id"), "holds": s.get("holds"), "edges": len(on),
                 "walls": list(dict.fromkeys(w for p in on for w in [p.get("wall") or (pieces.get(p.get("piece")) or {}).get("wall")] if w))}
        bores = [k[1] for p in on for k in [_key(p, pieces)] if k[0] != "piece" and str(k[1]).startswith("H")]
        if bores:
            entry["holes"] = bores  # the bores it holds (ADR-0171 amendment 20)
        if any(s.get("moves_mm") or []):
            entry["moves_mm"] = s.get("moves_mm")  # the edges it moves a set distance (ADR-0171 amendment 31)
        supports.append(entry)
    loads = []
    for load in setup.get("loads") or []:
        if not isinstance(load, dict):
            continue
        if load.get("is") == "pressure":
            loads.append({"id": load.get("id"), "is": "pressure", "walls": list(load.get("on") or []), "pressure_kPa": load.get("pressure_kPa"),
                          "pushes_on": load.get("pushes_on"), **({"distribution": "sine"} if load.get("distribution") == "sine" else {})})
        elif load.get("is") == "point force":
            loads.append({"id": load.get("id"), "is": "point force", "walls": [load.get("wall")], "at_mm": load.get("at_mm"),
                          "force_N": load.get("force_N")})
        elif load.get("is") == "acceleration":  # a load of its own kind, never an edge force with no force (ADR-0193 amendment 1)
            loads.append({"id": load.get("id"), "is": "acceleration", "walls": list(load.get("on") or []),
                          "acceleration_m_s2": load.get("acceleration_m_s2")})
        elif load.get("is") == "edge moment":  # a couple on edges, never an edge force with no force (ADR-0193 amendment 3)
            loads.append({"id": load.get("id"), "is": "edge moment", "edges": len(load.get("on") or []),
                          "moment_N_mm": load.get("moment_N_mm"),
                          "walls": list(dict.fromkeys(p.get("wall") for p in load.get("on") or [] if isinstance(p, dict)))})
        else:
            loads.append({"id": load.get("id"), "is": "edge force", "edges": len(load.get("on") or []), "force_N": load.get("force_N"),
                          "walls": list(dict.fromkeys(p.get("wall") for p in load.get("on") or [] if isinstance(p, dict)))})
    probes = [{"id": p.get("id"), "wall": p.get("wall"), "at_mm": p.get("at_mm")} for p in setup.get("probes") or [] if isinstance(p, dict)]
    owned = [{"id": m.get("id"), "strengths": m.get("strengths_MPa") is not None} for m in setup.get("materials") or [] if isinstance(m, dict)]
    return {"regions": regions, "supports": supports, "loads": loads, "probes": probes, "materials": owned, "criterion": setup.get("criterion")}


def _part_words(sentence: str, offer: Offer) -> dict[str, Any]:
    says = offer.kind.get("says") if isinstance(offer.kind.get("says"), str) else None
    if says and any(re.search(rf"(?<![a-z0-9]){re.escape(_plain(name))}(?![a-z0-9])", _plain(says)) for name, _ in offer.names):
        says = None  # the shape's own words, unless a name found its way into them
    part: dict[str, Any] = {"is": offer.kind.get("is"), "says": says,
                            "axes": [{"id": f"axis-{n + 1}", "direction": [round(v, 3) for v in axis["direction"]],
                                      "size_mm": None if axis["size_mm"] is None else round(axis["size_mm"], 1)}
                                     for n, axis in enumerate(offer.axes)]}
    if offer.panel is not None:  # the coupon step's own offer: the panel's sizes as the coupon would take them
        (_, a), (_, b) = offer.panel.sides
        part["open_hole_coupon"] = (f"this panel, {_mm(max(a, b))} x {_mm(min(a, b))} mm with one {_mm(offer.panel.hole_mm)} mm hole at its "
                                    "middle, can be worked as an open-hole tension coupon pulled along one of its sides")
    root = root_of(sentence, offer)
    if offer.root_open and offer.span is not None:
        part["root"] = (f"the sentence puts it at {offer.groups[root[1]].words} ({root[1]})" if root and root[0] == "named"
                        else "not shown by the shape: it is one end of the span or the other")
    return part


# What the model is told with the engineer's own closed jobs beside a sentence (ADR-0222 amendment 5). It is words in the view, not in
# the planner's file: a request with no past job is the request it always was, byte for byte. The checks below hold what it says
# whatever the model does: a step's value is the sentence's or the step is refused, and a question back writes no number of a job.
PAST_JOBS_RULE = ("These are jobs this engineer closed as verified on parts like this one: for each, what was asked and how it was set "
                  "up. They only show how words like these were read before. Plan this sentence alone: every layup, material, "
                  "support, load, criterion and value of a step is one this sentence writes, never one a past job had. Where the "
                  "sentence says other than a past job, the sentence is right. Where it leaves out something a past job had, leave "
                  "it out too: the software asks the engineer for what is missing. Write nothing of a past job in a step or a question.")
PAST_JOB_KEYS = ("name", "closed", "part", "asked", "set_up", "analysis")


def past_jobs_shown(past_jobs: list[dict[str, Any]] | None) -> list[dict[str, Any]]:
    """The past jobs as the model is shown them: what `past_jobs.start_example` words, without the job's id."""
    return [{key: job.get(key) for key in PAST_JOB_KEYS} for job in past_jobs or [] if isinstance(job, dict)]


# A sentence that leans on a past job (ADR-0222 amendment 8): it points at one by its name ("the same layup as my hatch panel job") or
# back in time ("like last time"). Nothing of a past job is copied onto a part, so what such a sentence comes to is said in the server's
# own words, whatever the model wrote: the model was shown the past job, and its words about it are never the engineer's to read.
PAST_JOB = "past_job"  # the server's own reason for words left unread because they lean on a past job; the model never gives it
_POINTS_BACK = re.compile(r"\blast time\b|\b(?:last|previous|earlier|past|old|other|closed)\s+(?:job|project)s?\b")
_ASKS_ABOUT = re.compile(r"^\W*(?:what|which|how|did|does|do|was|were|is|are|where|when|who|show|tell|list|give me)\b")
_TO_USE = re.compile(r"\b(?:same|like|copy|copied|reuse|use|apply|set (?:it|this|them) up|again)\b")
_CLAUSE = re.compile(r"[,;]|\b(?:then|but)\b")
# what a sentence may want of a past job's setup, by the words of the clause that points at it, and how each is asked for
_PAST_TOPICS = (
    (re.compile(r"\b(?:lay-?ups?|laminates?|pl(?:y|ies)|stack(?:ing)?|materials?)\b"), "its layup (material and angles)"),
    (re.compile(r"\b(?:supports?|supported|hold|holds|held|clamp(?:s|ed)?|pin(?:s|ned)?|fix(?:ed)?|boundary|bcs?|constraints?)\b"),
     "the edges to hold and how (clamped, pinned or simply supported)"),
    (re.compile(r"\b(?:loads?|loaded|loading|forces?|pressures?|pull(?:s|ed)?|push(?:es|ed)?|press(?:es|ed)?|moments?|torques?)\b"),
     "each load's size and where it acts"),
)
NOT_COPIED = "Nothing is copied from a past job onto this part: only what this message writes is planned."
PAST_JOB_NOT_READ_OUT = ("A past job's setup and results are not read out here: open that job from your projects to see them. "
                         "Only what this message writes is planned for this part.")
WRITES_A_NUMBER = "the question back writes "  # how `planner.asked_back_reason` begins the reason for a number the sentence does not write
QUESTION_NOT_KEPT = ("This message could not be planned from its own words. Write out what to set up here (the layup, the edges to hold "
                     "and each load), and it is planned again.")


def _names_past_job(plain: str, jobs: list[dict[str, Any]]) -> re.Match[str] | None:
    """Where plain words point at one of the jobs shown by its name: "as the vent cover", "like my hatch panel", "the vent cover job".
    The name alone points at nothing: a part may be a vent cover itself."""
    for job in jobs:
        name = _plain(job["name"]) if isinstance(job.get("name"), str) else ""
        if not name:
            continue
        named = r"\s+".join(re.escape(word) for word in name.split())
        found = re.search(rf"\b(?:as|like|from)\s+(?:(?:the|my|our|your|that)\s+)?{named}\b|\b{named}(?:'s)?\s+(?:job|project)s?\b", plain)
        if found:
            return found
    return None


def leans_on_past(words: str, jobs: list[dict[str, Any]]) -> bool:
    """Whether words lean on a past job: they point at one of the jobs shown by its name, or back in time at a job."""
    plain = _plain(words)
    return bool(_POINTS_BACK.search(plain) or _names_past_job(plain, jobs))


def past_job_answer(sentence: str, jobs: list[dict[str, Any]]) -> Planned:
    """What a sentence that leans on a past job comes to when no step could be planned from its own words, in the server's words
    (ADR-0222 amendment 8). A sentence that asks about the past job is told where that job is read: nothing of it is read out beside
    another part. One that asks to use it is told nothing is copied and asked for what it pointed at, written out: the layup, the
    supports or the loads by the words of the clause that points, and all three when it names none ("set it up like last time")."""
    plain = _plain(sentence)
    if _ASKS_ABOUT.search(plain) and not _TO_USE.search(plain):
        return Planned("refused", reason=PAST_JOB_NOT_READ_OUT, writer="template")
    pointing = " ".join(clause for clause in _CLAUSE.split(plain) if leans_on_past(clause, jobs))
    asks = [ask for topic, ask in _PAST_TOPICS if topic.search(pointing)] or [ask for _, ask in _PAST_TOPICS]
    return Planned("question", question=f"{NOT_COPIED} What should this part have: {_listed(asks)}?", writer="template")


def beside_past_jobs(made: Planned, sentence: str, jobs: list[dict[str, Any]]) -> Planned:
    """A plan made with past jobs shown, as it is answered (ADR-0222 amendment 8). Where the sentence leans on a past job and no step
    came of it, the server's own words (`past_job_answer`) in place of the model's question or of the checks' reasons, which may
    write what the model read in the past job. Where steps were planned, the words left unread that lean on a past job say so
    (`PAST_JOB`), not that they lean on an earlier message. A sentence that leans on none is answered as it was."""
    if not jobs or not leans_on_past(sentence, jobs):
        return made
    if made.state in ("question", "refused") and not made.steps:
        return past_job_answer(sentence, jobs)
    unread = [{**part, "reason": PAST_JOB} if leans_on_past(part["quote"], jobs) else part for part in made.unread]
    return dataclasses.replace(made, unread=unread)


def part_view(sentence: str, offer: Offer, refused: dict[str, Any] | None = None, past_jobs: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """What the model is shown (see the module). With `refused`, the plan it gave before and why the server refused it. With
    `past_jobs` (ADR-0222 amendment 5), the engineer's own closed jobs on parts like this one and the rule on them."""
    groups = []
    for group in offer.groups.values():
        kept = _one_per_seam(group.edges, offer)
        entry = {"id": group.id, "is": group.words, "walls": group.walls, "edges": len(kept), "length_mm": round(sum(e.length_mm for e in kept), 1)}
        if group.lies_in:
            entry["lying_in_it"] = group.lies_in
        if group.mirrors:
            entry["alike"] = group.mirrors
        groups.append(entry)
    view: dict[str, Any] = {
        "sentence": sentence,
        "services": part_services.catalog(),
        "part": _part_words(sentence, offer),
        "walls": [_wall_view(wall) for wall in offer.walls.values()],
        "named": names_in(sentence, offer),
        "edge_groups": groups,
        "directions": [{"id": ident, "is": d["words"]} for ident, d in offer.directions.items()],
        "materials": [{"id": ident, "name": m["name"], "ply_mm": m["ply_mm"]} for ident, m in offer.materials.items()],
        "setup": _setup_view(offer.setup),
        "tools": [{"name": name, "does": TOOL_WORDS[name][0], "takes": dict(TOOL_WORDS[name][1])} for name in tools_on_offer(offer)],
    }
    if offer.damaged is not None:
        view["held_part" if "change_damaged" in tools_on_offer(offer) else "damaged"] = damage_facts(offer)
    if offer.clicks:
        view["clicked"] = part_clicks.view(offer.clicks, offer.click_groups, {c.key: on for c in offer.clicks if (on := _acts_now(c, offer))})
    shown = past_jobs_shown(past_jobs)
    if shown:
        view["past_jobs"], view["past_jobs_rule"] = shown, PAST_JOBS_RULE
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def damage_facts(offer: Offer) -> dict[str, Any]:
    """The damaged part as the model is shown it: in the numbers a change of it is worked from, where one can be planned."""
    from . import damage_form
    return damage_form.facts(offer) if "change_damaged" in tools_on_offer(offer) else offer.damaged


def part_schema(offer: Offer) -> dict[str, Any]:
    """The model's answer (structured outputs): the service, then steps of the part's tools with every argument (null where a tool takes
    none, or empty for `EMPTY_ARGS`), a question asked back and the words not read. The API compiles the schema into a grammar and takes
    at most `MOST_UNIONS` parameters whose type is a union (here, every nullable one) and at most 24 optional ones, summed over the
    schema; past either it refuses every request, so the design's arguments are never null: an empty string or list stands for none."""
    text = {"type": "string"}
    form: dict[str, Any] = {}
    if "change_damaged" in tools_on_offer(offer):  # only beside a damaged part shown: every other plan's answer is as it was
        from . import damage_form
        known = damage_form.facts(offer)
        what = [w for w in damage_form.WHAT if w in damage_form.OF_PLIES or offer.stage_tools is None or "damage" in offer.stage_tools]
        item = {**{key: text for key in CHANGE_KEYS}, "what": {"type": "string", "enum": what},
                "from": {"type": "string", "enum": ["", *known.get("ends_and_edges", {}), *known.get("drawn_holes", {})]}}
        form = {"changes": {"type": "array", "items": {"type": "object", "properties": item, "required": list(CHANGE_KEYS), "additionalProperties": False}},
                "plies": {"type": "array", "items": text}, "plies_words": text}
    schema = _schema(tools_on_offer(offer), {
        "walls": _nullable({"type": "array", "items": {"type": "string", "enum": [*offer.walls, "all"]}}),
        "edges": _nullable({"type": "array", "items": {"type": "string", "enum": list(offer.groups)}}) if offer.groups else {"type": "null"},
        "holds": _nullable({"type": "string", "enum": list(HOLDS)}),
        "material": _nullable({"type": "string", "enum": [*offer.materials, STATED]}),
        "layup": _nullable(text), "value": _nullable(text), "unit": _nullable(text),
        "direction": _nullable({"type": "string", "enum": list(DIRECTIONS)}),
        "side": _nullable({"type": "string", "enum": list(SIDES)}),
        "zero_degrees": _nullable({"type": "string", "enum": list(offer.directions)}),
        "criterion": _nullable({"type": "string", "enum": list(CRITERIA)}),
        "question": _nullable(text), "target": text, "most_plies": text,  # never null: the API takes at most 16 arguments of two types
        "angles": {"type": "array", "items": {"type": "string", "enum": list(DESIGN_ANGLES)}},
        # a repair's values, by what each is: one plain array of objects whose keys are each required (no union and no optional
        # parameter: the structured outputs' limits on both are near, ADR-0176), and [] for every other tool
        "quantities": {"type": "array", "items": {"type": "object", "properties": {"what": {"type": "string", "enum": list(QUANTITIES)},
                                                                                 "text": text},
                                                  "required": ["what", "text"], "additionalProperties": False}},
        "at": {"type": "array", "items": text},
        "distribution": {"type": "string", "enum": ["", *DISTRIBUTIONS]},
        "freedoms": {"type": "array", "items": {"type": "string", "enum": list(FREEDOMS)}},  # never null: [] for none (ADR-0171 am. 19)
        "place": {"type": "string", "enum": ["", *PLY_PLACES]}, **form})
    schema["properties"]["service"] = _nullable({"type": "string", "enum": list(part_services.SERVICE_IDS)})
    schema["required"] = [*schema["required"], "service"]
    return schema


# ===================================================================================================== the fixed readers

def read_layup(text: str) -> list[float] | None:
    """A layup as an engineer writes it, read by the setup's fixed reader (`setup_tools.layup_parts`, as the page's `parseLayup`): the
    plies listed from side A, mirrored when it is symmetric, or None when the text is not one whole layup."""
    parts = layup_parts(text)
    if parts is None:
        return None
    listed, symmetric = parts
    stack = listed + listed[::-1] if symmetric else listed
    return stack if len(stack) <= MOST_PLIES else None


_ANGLE = r"([-+]?\d+(?:\.\d+)?)\s*(?:°|deg(?:rees?)?)?"
# "10 plies ... all at 0", "ten plies of a fabric at 0/90", "8 layers, each at 45 degrees": one angle (or a fabric's warp and fill) for a
# counted stack, its count first and its angle after "at" within the same words
COUNTED_LAYUP = re.compile(rf"^(\d+|{'|'.join(w for w in COUNT_WORDS if ' ' not in w and len(w) > 2)})\s+(?:plies|ply|layers)\b"
                           rf".*?\b(?:all|each|every\s+one)?\s*(?:at|of)\s+{_ANGLE}(?:\s*/\s*{_ANGLE})?(?:\s+(?:fabric|weave|cloth))?\s*$")
WOVEN = re.compile(r"\b(?:woven|weave|fabric|cloth|plain[\s-]*weave|pw|satin|\d+\s*hs|twill)\b")


def counted_layup(text: str, woven: bool) -> tuple[list[float] | None, str]:
    """A stack the sentence writes as a count of plies at one angle ("10 plies of the fabric, all at 0/90", "eight plies each at 45"):
    every ply at that angle; a woven ply's angle pair ("0/90", "45/-45") is its warp and fill, so the ply lies at the first (its warp).
    For a tape a pair says no stack, so it is refused with why. None and why when the text is not such a stack."""
    match = COUNTED_LAYUP.match(_plain(text).strip().rstrip("."))
    if match is None or len(re.findall(r"\bat\s+[-+±]?\d+(?![\d.]*\s*(?:mm|cm|in|m)\b)", match.group(0))) > 1:  # "two at 45, four at 0": a list
        return None, ""
    count = int(match.group(1)) if match.group(1).isdigit() else COUNT_WORDS[match.group(1)]
    first, second = Decimal(match.group(2)), (Decimal(match.group(3)) if match.group(3) else None)
    if not 0 < count <= MOST_PLIES:
        return None, f"a layup has 1 to {MOST_PLIES} plies"
    if second is not None:
        if not woven:
            return None, (f"{_written(first)}/{_written(second)} for every ply is a woven ply's warp and fill, and the material is a tape: "
                          "write the stack in brackets, such as [0/90]5s")
        if abs(abs(second - first) - 90) > Decimal("1e-9"):
            return None, f"a woven ply's warp and fill lie 90 degrees apart, and {_written(first)}/{_written(second)} do not"
    return [float(first)] * count, ""


@lru_cache(maxsize=512)
def woven_material(material_id: str) -> bool:
    """Whether the library's material is a woven ply (its architecture says woven or a weave), whose one ply holds warp and fill."""
    try:
        architecture = str(find_dataset(material_id, None).get("architecture") or "")
    except (ValueError, KeyError):
        return False
    return WOVEN.search(architecture.lower()) is not None


# what a sentence asks that only a ply's strengths answer: a failure, a strength ratio, a margin, a criterion, also one named by its
# words as what the part is judged by ("is it OK by max stress", "a maximum-stress check"; ADR-0171 amendment 18). Never "maximum
# stress" alone, which a largest stress also is
STRENGTH_ASKED = re.compile(r"\bfail\w*|\bstrengths?\b|\bstrong\b|\bmargins?\b|\bsafety\b|\ballowables?\b|\bcriteri\w*|\btsai\b|"
                            r"\bfirst[\s-]*ply\b|\breserve\s+factors?\b|\bbreaks?\b|\bruptures?\b|"
                            r"\b(?:by|using|with|per|under|to|on|against)\s+(?:the\s+)?max(?:imum)?[\s_-]*st(?:ress|rain)\b(?!\s+(?:of|at|in)\b)|"
                            r"\bmax(?:imum)?[\s_-]*st(?:ress|rain)[\s-]+(?:theory|check|ratios?|index|indices)\b")
STRENGTH_SAID = {"F1t": "longitudinal tensile strength F1t", "F1c": "longitudinal compressive strength F1c", "F2t": "transverse tensile strength F2t",
                 "F2c": "transverse compressive strength F2c", "F6": "in-plane shear strength F6"}


@lru_cache(maxsize=None)
def library_partial(material_id: str) -> tuple[dict[str, float], dict[str, tuple[str, ...]]] | None:
    """A library material that gives some of a ply's five strengths and not all (ADR-0171 amendment 17): the ones it gives, in MPa, and
    for each one missing what its dataset reports near it under another definition, in the source's words and units. None for a
    material with all five or none."""
    try:
        held, near = partial_strengths(material_id, None)
    except (ValueError, KeyError):
        return None
    if not held:
        return None
    return ({role: value.value / 1e6 for role, value in held.items()},
            {role: tuple(f"{item['label'].replace(' · ', ' at ')} ({item['value']:g} {item['unit']})" for item in items)
             for role, items in near.items()})


# a value written just before the label it is given for: "70 MPa for the", "90 MPa as its"
_VALUE_BEFORE = re.compile(r"(?<![\w.])((?:\d+(?:\.\d*)?|\.\d+))\s*([a-z]+)\s+(?:for|as)\s+(?:(?:the|its|a|an)\s+)?(?:ply'?s?\s+)?$")


def stated_strengths(sentence: str, roles: tuple[str, ...] | list[str]) -> tuple[dict[str, tuple[Decimal, str]], list[str]]:
    """Each of these strengths as the sentence itself states it: its label (`MATERIAL_LABELS`), then one number with a stress unit. A
    label an adhesive's words stand just before is the adhesive's, not the ply's. Why not, when the sentence gives one twice with two
    values."""
    plain = _plain(sentence)
    found: dict[str, tuple[Decimal, str]] = {}
    reasons: list[str] = []
    for role in roles:
        values: list[tuple[Decimal, str]] = []
        for label in MATERIAL_LABELS[role].finditer(plain):
            if NOT_A_PLY.search(plain[max(0, label.start() - 60):label.start()]):
                continue
            value = _VALUE.match(plain, label.end())
            after = UNIT_AFTER.match(plain, value.end()) if value else None
            unit = unit_named(after.group(1)) if after else None
            if value is None or unit not in STRESS_UNITS:
                # the value before its label: "use 70 MPa for the in-plane shear strength" (ADR-0171 amendment 23)
                value = ends_at(_VALUE_BEFORE, plain, label.start())
                unit = unit_named(value.group(2)) if value else None
            if value is None or unit not in STRESS_UNITS or not Decimal(value.group(1)) > 0:
                continue
            if (Decimal(value.group(1)), unit) not in values:
                values.append((Decimal(value.group(1)), unit))
        if len(values) > 1:
            reasons.append(f"the sentence gives {MATERIAL_WORDS[role]} more than once: {_listed([f'{_written(n)} {u}' for n, u in values])}")
        elif values:
            found[role] = values[0]
    return found, reasons


def strength_question(material_id: str, name: str, missing: list[str]) -> str:
    """The question asked back, once, in the server's words, for the strengths a library material does not give (ADR-0171 amendment
    12): which it gives, which it lacks, what its source reports near each, and how to state it."""
    held, near = library_partial(material_id)
    lacks = _listed([STRENGTH_SAID[role] for role in missing])
    reported = "; ".join(f"its source reports {_listed(list(near[role]))}, which is not {role}" for role in missing if near.get(role))
    return (f"The library gives {name} {_listed(list(held))} and no {lacks}{' (' + reported + ')' if reported else ''}, and a strength "
            f"ratio needs all five: what {'is its ' + missing[0] if len(missing) == 1 else 'are its ' + _listed(missing)}, with the unit, "
            f"written as \"{missing[0]} = \" and the value?")


def completed_material(material_id: str, name: str, stated: dict[str, tuple[Decimal, str]]) -> tuple[dict[str, Any], str]:
    """A library material made a material of the setup's own, with the library's constants and strengths and the ones the sentence
    states in place of those it lacks; and the words that say so."""
    held, _ = library_partial(material_id)
    found = library_material(material_id, None)
    lamina = found.lamina
    strengths = {**held, **{role: float(number * STRESS_UNITS[unit]) for role, (number, unit) in stated.items()}}
    said = _listed([f"{role} = {_written(number)} {unit}" + ("" if unit == "MPa" else f" ({_number_words(number * STRESS_UNITS[unit])} MPa)")
                    for role, (number, unit) in stated.items()])
    material: dict[str, Any] = {"name": f"{name} with {_listed(list(stated))} as stated"[:MOST_NAME], "E1_MPa": round(lamina.E1 / 1e6, 6),
                                "E2_MPa": round(lamina.E2 / 1e6, 6), "G12_MPa": round(lamina.G12 / 1e6, 6), "nu12": lamina.nu12,
                                "strengths_MPa": {role: round(strengths[role], 6) for role in MATERIAL_STRENGTHS},
                                "source": f"the library's {material_id} ({found.dataset_id}); {_listed(list(stated))} as the engineer stated"[:200]}
    if found.density_kg_per_m3 is not None:
        material["density_kg_m3"] = found.density_kg_per_m3
    return material, f"the library's constants and {_listed(list(held))}, with {said} as the sentence states"


WEAVE_TOKENS = {"pw", "hs", "5hs", "8hs", "4hs", "twill", "satin", "weave", "plain", "fabric", "woven", "cloth"}


def _named_loosely(name: str, sentence: str) -> bool:
    """Whether the sentence names a woven material by its fibre and resin, the weave aside: each word of its name but its weave's is a
    word of the sentence, or a resin's letter-suffixed grade of one ("8552S" for the sentence's "8552")."""
    said = set(re.findall(r"[a-z0-9]+", _plain(sentence)))
    words = [w for w in re.findall(r"[a-z0-9]+", _plain(name)) if w not in WEAVE_TOKENS]
    return bool(words) and all(w in said or (len(w) > 2 and w[-1].isalpha() and w[-2].isdigit() and w[:-1] in said) for w in words)


def _ply_material_reason(material: str, offer: Offer, sentence: str) -> str | None:
    """Why a library material cannot be the one the sentence names (`material_reason`), where a sentence that calls its ply woven (a
    plain weave, a fabric, PW) names the library's one woven ply of the fibre and resin it writes ("AS4/8552 plain weave" names AS4 PW /
    8552S), and not the tape of them."""
    names = {m: d["name"] for m, d in offer.materials.items()}
    reason = material_reason(material, names, sentence)
    said = WOVEN.search(_plain(sentence))
    if said is None or material not in names:
        return reason
    woven = [m for m in names if woven_material(m) and _named_loosely(names[m], sentence)]
    if len(woven) != 1:
        return reason
    if material == woven[0]:
        return None
    if not woven_material(material):
        return f"the sentence calls its ply {said.group(0)}: it names {names[woven[0]]}, the woven ply, not the tape {names[material]}"
    return reason


def _number_words(value: Decimal) -> str:
    """A number the server converted, as a line shows it: plain digits when short, else six significant figures."""
    text = _written(value)
    return text if len(text.replace("-", "").replace(".", "")) <= 6 else f"{float(value):.6g}"


def _blank(value: Any) -> bool:
    """Whether an argument is none: null, or the empty string the schema has in its place for `EMPTY_ARGS`."""
    return value is None or (isinstance(value, str) and not value.strip())


def _measure(value: Any, unit: Any, sentence: str, table: dict[str, Decimal], what: str) -> tuple[Decimal | None, Decimal | None, str, list[str]]:
    """A value a step copies from the sentence, with the unit the sentence writes beside it: the number, the value in the table's first
    unit (by the table's factor alone), and the words a line gives it ("2 kN (2000 N)"); or why it is none of the sentence's."""
    number, reason = _number(value, sentence, what, directed=what in ("force", "pressure"))
    if reason:
        return None, None, "", [reason]
    written = _written(abs(number))
    beside = units_beside(sentence, number)
    if unit is None or not str(unit).strip():
        typed = next((b for b in beside if b), None)
        if typed:
            return None, None, "", [f"the sentence writes {written} {typed}, and the step gives it with no unit"]
        return None, None, "", [f"the sentence writes {written} with no unit beside it; a {what} is taken only with its unit "
                                f"({', '.join(table)})"]
    typed_unit = str(unit).strip()
    if _squash(typed_unit) not in _squash(sentence):
        return None, None, "", [f"the unit {shown(unit, 'given')} is not written in the sentence"]
    named = unit_named(typed_unit)
    if named not in table:
        return None, None, "", [f"{shown(unit, 'the unit given')} is not a unit of a {what}; a {what} is taken in {', '.join(table)}"]
    if beside and named not in beside:
        typed = next((b for b in beside if b), None)
        said = f"{written} {typed}" if typed else f"{written} with no unit"
        return None, None, "", [f"the sentence writes {said}, and the step gives it in {named}"]
    base = number * table[named]
    first = next(iter(table))
    words = f"{written} {named}" + ("" if named == first else f" ({_number_words(abs(base))} {first})")
    return number, base, words, []


# ===================================================================================================== a step's typed change

@dataclass
class Typed:
    """A step's change in the setup's own form, the line the server writes for it (without the ids it makes), and the walls it draws."""

    change: dict[str, Any] | None = None
    line: str = ""
    walls: list[str] = field(default_factory=list)
    groups: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)
    said: dict[str, Any] = field(default_factory=dict)  # a layup step's own words: its layup, its thickness and whether it gives it itself
    ask: str | None = None  # a bond's question back for an adhesive's values the sentence does not give (ADR-0171 amendment 9)


def _walls(value: Any, offer: Offer) -> tuple[list[str] | None, list[str]]:
    """The walls a step names, in the map's order; None when it names none; ["all"] is every wall."""
    if value is None or value == []:
        return None, []
    named = value if isinstance(value, list) else [value]
    if "all" in named:
        return list(offer.walls), []
    unknown = [w for w in named if w not in offer.walls]
    if unknown:
        return None, [f"{shown(unknown[0], 'the wall given')} is not a wall of this part; it has {_id_words(list(offer.walls))}"]
    return [w for w in offer.walls if w in named], []


def _edges(value: Any, walls: list[str] | None, offer: Offer) -> tuple[list[Edge], list[str], str, list[str]]:
    """The edges of the groups a step names, kept to the walls it names when it names some, one per seam: the edges, the groups, the
    words a line gives them, or why there are none."""
    if value is None or value == []:
        return [], [], "", []
    named = value if isinstance(value, list) else [value]
    unknown = [g for g in named if g not in offer.groups]
    if unknown:
        return [], [], "", [f"{shown(unknown[0], 'the edge group given')} is not an edge group of this part"]
    groups = list(dict.fromkeys(named))
    found = [edge for g in groups for edge in offer.groups[g].edges if walls is None or edge.wall in walls]
    if not found:
        return [], groups, "", [f"none of {_id_words(walls or [])}'s edges is in {' or '.join(offer.groups[g].words for g in groups)}"]
    kept = _one_per_seam(found, offer)
    owners = list(dict.fromkeys(edge.wall for edge in kept))
    where = " and ".join(offer.groups[g].words for g in groups)
    count = f"{len(kept)} edge{'' if len(kept) == 1 else 's'}"
    return kept, groups, f"{where}: {count} of {_id_words(owners)}" if walls is None else f"{where}, on {_id_words(owners)}: {count}", []


def _one_per_seam(edges: list[Edge], offer: Offer) -> list[Edge]:
    """The edges, the first of each seam alone (two walls' edges along one seam are one edge)."""
    kept, seen = [], set()
    for edge in edges:
        key = offer.canonical[edge.key]
        if key not in seen:
            seen.add(key)
            kept.append(edge)
    return kept


# An edge named by its own length (ADR-0171 amendment 30): "one of its 80 mm ends", "along its 100 mm back edge", "the two 12 in sides".
# A length of something else beside an edge ("a 5 mm edge distance") names none.
EDGE_BY_LENGTH = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*-?\s*(mm|cm|m|in|inch(?:es)?|ft)\.?[\s-]+(?:(?:long|wide|short|longer|shorter|back|front|rear|left|right|top|"
                            r"bottom|upper|lower|free|loaded|unloaded|far|near|other|opposite|outer|inner|straight)[\s-]+){0,2}(?:ends?|edges?|sides?)\b"
                            r"(?![\s-]+(?:distance|margin|radius|tabs?|flanges?|spacing|offset|walls?|overlap|laps?|steps?))")
_EDGE_UNITS = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "in": INCH * 1000, "inch": INCH * 1000, "inches": INCH * 1000, "ft": INCH * 12000}
SAME_LENGTH = 0.01  # an edge as long as the words say: a size is stated to a figure or two


def _edge_length_reason(quote: str, groups: list[str], edges: list[Edge], offer: Offer) -> str | None:
    """Why a step's edges are not the ones its own words name by their length (ADR-0171 amendment 30): the words say "one of its 80 mm
    ends" and every edge chosen has another length, while the part has edges of that one. None where the words name no edge by its
    length, where an edge chosen has it (or the edges of a group make it together), where the number is the place the end chosen
    stands at ("the 200 mm end" of a strip 200 mm long), or where no edge offered has it."""
    named = [(float(m.group(1)) * _EDGE_UNITS[m.group(2)], f"{m.group(1)} {m.group(2)}", m.group(0).endswith("end"))
             for m in EDGE_BY_LENGTH.finditer(_plain(quote))]
    if not named or not edges or any(edge.hole for edge in edges):
        return None

    def same(length: float, wanted: float) -> bool:
        return abs(length - wanted) <= SAME_LENGTH * wanted

    def fits(ident: str, wanted: float) -> bool:
        group = offer.groups[ident]
        kept = [e for e in _one_per_seam(group.edges, offer) if not e.hole]
        return bool(kept) and (all(same(e.length_mm, wanted) for e in kept) or same(sum(e.length_mm for e in kept), wanted))

    for wanted, _, one_end in named:
        if any(same(e.length_mm, wanted) for e in edges) or any(fits(g, wanted) for g in groups):
            return None
        if one_end and any(offer.groups[g].end is not None and offer.groups[g].words.startswith("the end")
                           and same(offer.groups[g].end[2], wanted) for g in groups):
            return None
    for wanted, words, _ in named:
        right = [g for g in offer.groups if fits(g, wanted)]
        if right:
            lengths = " and ".join(dict.fromkeys(f"{_mm(e.length_mm)} mm" for e in edges))
            return (f"the words name an edge by its length, {words}, and {' and '.join(offer.groups[g].words for g in groups)} is {lengths} long: "
                    f"the edges that long are {_listed([f'{g} ({offer.groups[g].words})' for g in right])}")
    return None


def _pairs(edges: list[Edge]) -> list[dict[str, str]]:
    return [{"wall": edge.wall, "hole" if edge.hole else "edge": edge.id} for edge in edges]


def _senses(text: str) -> tuple[bool, bool]:
    """Whether a plain sentence says up and whether it says down as the way something points, an up or a down of another verb left out
    ("lay up", "set up", "held down"; ADR-0171 amendment 29)."""
    return bool(UP.search(UP_OF_ITS_VERB.sub(" ", text))), bool(DOWN.search(DOWN_OF_ITS_VERB.sub(" ", text)))


def _direction_reasons(direction: str, sign: int, groups: list[str], sentence: str, offer: Offer, what: str = "force") -> list[str]:
    """Why a force's direction is not the sentence's: an axis it does not name (by its letter, by up or down for z, or by a pull or a
    push on an end along that axis), or a sense it contradicts (up, down, a pull outward, a push inward). A move's likewise (`what`)."""
    acts = "acts" if what == "force" else "goes"
    text = _plain(sentence)
    axis = direction[1]
    pointing = (1 if direction[0] == "+" else -1) * sign
    ends = [offer.groups[g].faces for g in groups]
    along_ends = bool(ends) and all(end is not None and AXES[end[0]] == axis for end in ends)
    pulled, pushed = bool(PULL.search(text)), bool(PUSH.search(text))
    up, down = _senses(text)
    said = (_axis_said(axis, text) or (axis == "z" and (up or down or bool(VERTICAL.search(text))))
            or (along_ends and (pulled or pushed)))
    if not said:
        return [f"the sentence does not say which way the {what} {acts}; a {what} {acts} only along a direction the sentence names (x, y "
                "or z, up or down, or a pull or a push on an end)"]
    effective = ("+" if pointing > 0 else "-") + axis
    if axis == "z" and up != down:
        wanted = "+z" if up else "-z"
        if effective != wanted:
            return [f"the sentence says {'up' if up else 'down'}, and the step's {what} points along {effective}"]
    if along_ends and pulled != pushed:
        outward = {1 if end[1] == "high" else -1 for end in ends}
        if len(outward) == 1:
            wanted = ("+" if outward.pop() * (1 if pulled else -1) > 0 else "-") + axis
            if effective != wanted:
                return [f"the sentence {'pulls' if pulled else 'pushes'} on the {'end' if offer.groups[groups[0]].end else 'edge'}, and the step's {what} points along {effective}"]
    return []


# a load already there whose size the words change: its way is kept where they name none (ADR-0255)
CHANGES_A_VALUE = re.compile(r"\b(?:chang\w*|mak(?:e|ing)|set|rais\w*|increas\w*|reduc\w*|lower|decreas\w*|drop|cut|bring|updat\w*|adjust\w*|instead|now|keep\w*|same|rather\s+than|replac\w*|switch\w*|up\s+to|down\s+to)\b")


def _standing(offer: Offer, on: set[tuple[str, str]] | None = None, wall: str | None = None, at: list[float] | None = None) -> list[list[float]]:
    """The forces the setup has on exactly these edges (one per seam), or at this point of a wall."""
    pieces, loads = _pieces(offer.setup), [load for load in offer.setup.get("loads") or [] if isinstance(load, dict)]
    def seams(keys: Any) -> set[tuple[str, str]]:
        return {offer.canonical.get(k, k) for k in keys}
    return [list(load.get("force_N") or []) for load in loads
            if (on and load.get("is") == "edge force" and seams(_keys([p for p in load.get("on") or [] if isinstance(p, dict)], pieces)) == seams(on))
            or (at is not None and load.get("is") == "point force" and load.get("wall") == wall and _same_point(load.get("at_mm"), at))]


def _unsaid_way(reasons: list[str]) -> bool:
    return len(reasons) == 1 and "does not say which way" in reasons[0]


def _way_kept(direction: str, sign: int, sentence: str, standing: list[list[float]]) -> bool:
    """Whether a force with no direction in its words is the one already there with another size: the words change a value, one force stands
    there, along one axis, and the step keeps its way."""
    ways = {("+" if v > 0 else "-") + axis for force in standing for axis, v in zip(AXES, force, strict=False) if v}
    return len(standing) == 1 and ways == {("+" if (direction[0] == "+") == (sign > 0) else "-") + direction[1]} and CHANGES_A_VALUE.search(_plain(sentence)) is not None


def _acts_now(click: part_clicks.Click, offer: Offer) -> list[str]:
    """What the setup already has on a clicked edge, hole or face, in words: what holds it and what loads it."""
    pieces, seam, out = _pieces(offer.setup), offer.canonical, []
    here = seam.get(click.key, click.key)
    for kind in ("supports", "loads"):
        for item in offer.setup.get(kind) or []:
            if not isinstance(item, dict):
                continue
            edges = {seam.get(k, k) for k in _keys([p for p in item.get("on") or [] if isinstance(p, dict)], pieces)}
            walls = {w for w in item.get("on") or [] if isinstance(w, str)} | ({item["wall"]} if isinstance(item.get("wall"), str) else set())
            if here not in edges and not (click.kind == "wall" and click.wall in walls):
                continue
            if kind == "supports":
                out.append(f"held {item.get('holds')}" + (f", moved {item['moves_mm']} mm in x, y, z" if any(item.get("moves_mm") or []) else ""))
            elif item.get("is") == "pressure":
                out.append(f"a pressure of {item.get('pressure_kPa')} kPa pushing on {item.get('pushes_on')}")
            elif item.get("force_N"):
                out.append(f"a force of {item['force_N']} N in x, y, z" + (f" at {item.get('at_mm')} mm" if item.get("at_mm") else ""))
    return out


def _sense_lost(number: Decimal, direction: str, sentence: str) -> str | None:
    """Why a value written only with a minus and given with none is not the sentence's, where its direction did not turn instead: "-2 kN
    in x" is -2 kN along +x or 2 kN along -x, never 2 kN along +x (ADR-0144 amendment 31). A sentence naming a minus axis itself, or a
    sense in words, is judged by those."""
    text = _plain(sentence)
    if direction[0] != "+" or re.search(r"-\s?[xyz]\b", text) or any(_senses(text)) or PULL.search(text) or PUSH.search(text):
        return None
    signed = lost_sign(number, sentence)
    return f"the sentence writes {signed}, and the step gives {_written(number)} along {direction}: copy the value with its sign" if signed else None


def _sense_words(effective: str, groups: list[str], sentence: str, offer: Offer) -> str:
    """A force's direction in its line, with the sentence's own word for it beside the axis when it gave one the checks above hold it
    to: "up (+z)", "down (-z)", "pulling (+x)" on an end; otherwise "along +x" (ADR-0171 amendment 1)."""
    text = _plain(sentence)
    axis = effective[1]
    up, down = _senses(text)
    if axis == "z" and up != down:
        return f"{'up' if up else 'down'} ({effective})"
    ends = [offer.groups[g].faces for g in groups]
    pulled, pushed = bool(PULL.search(text)), bool(PUSH.search(text))
    if ends and all(end is not None and AXES[end[0]] == axis for end in ends) and pulled != pushed:
        outward = {1 if end[1] == "high" else -1 for end in ends}
        if len(outward) == 1 and ("+" if outward.pop() * (1 if pulled else -1) > 0 else "-") + axis == effective:
            return f"{'pulling' if pulled else 'pushing'} ({effective})"
    return f"along {effective}"


def _direction_named(ident: str, sentence: str, offer: Offer) -> bool:
    """Whether the sentence names a direction for 0 degrees: an axis by its letter or its words (a wing's span, chord or depth, another
    part's length, width or thickness), each wall's own length, or a wall's length by the wall."""
    text = _plain(sentence)
    if ident in AXES:
        return _axis_said(ident, text)
    if ident == OWN:
        return re.search(r"\bown\b|\beach wall", text) is not None
    if ident.startswith("along-"):
        return _wall_named(ident.removeprefix("along-"), sentence, offer)
    words = offer.directions[ident]["words"]
    aligned = re.search(r"\(([xyz])\)$", words)
    if aligned and _axis_said(aligned.group(1), text):
        return True
    role = {"the span": r"\bspan\w*", "the chord": r"\bchord\w*", "the depth": r"\bdepth\w*|\bthrough\b",
            "the length": r"\blength\w*|\blong\b|\blongitudinal\w*", "the width": r"\bwidth\w*|\bwide\b|\bacross\b|\btransverse\w*",
            "the thickness": r"\bthickness\b|\bthrough\b"}
    return any(name in words and re.search(pattern, text) for name, pattern in role.items())


def _zero(ident: Any, walls: list[str], sentence: str, offer: Offer) -> tuple[list[dict[str, Any]], str, list[str]]:
    """The regions a layup makes, each with its walls and its 0 degree direction, and the words for it; or why the direction cannot be.
    With none named, the part's own rule: its first axis, and a flat wall that axis stands on more steeply than `STEEPEST_DEGREES` takes
    its own length."""
    def by_own(ids: list[str]) -> list[dict[str, Any]]:
        regions: dict[tuple, list[str]] = {}
        for w in ids:
            regions.setdefault(tuple(round(v, 6) for v in _unit(offer.walls[w].along)), []).append(w)
        return [{"walls": ws, "zero_degrees": list(v)} for v, ws in regions.items()]

    if ident is None:
        first = offer.directions.get("axis-1")
        if first is None:
            return [], "", ["the part has no axes to take 0 degrees from; name a direction for it"]
        steep = math.cos(math.radians(90 - STEEPEST_DEGREES))
        standing = [w for w in walls if offer.walls[w].normal is not None and offer.walls[w].along is not None
                    and abs(_dot(_unit(offer.walls[w].normal), first["vector"])) > steep]
        rest = [w for w in walls if w not in standing]
        regions = ([{"walls": rest, "zero_degrees": first["vector"]}] if rest else []) + by_own(standing)
        words = f"0 degrees {first['short']}" if rest else ""
        if standing:
            stands = f"{_id_words(standing)} {'stands' if len(standing) == 1 else 'stand'} across it, so each takes its own length"
            words = f"{words}; {stands}" if words else f"0 degrees along each wall's own length, the part's first axis standing across {_id_words(standing)}"
        return regions, words, []
    if ident not in offer.directions:
        return [], "", [f"{shown(ident, 'the direction given')} is not a direction on offer for 0 degrees"]
    if not _direction_named(ident, sentence, offer):
        return [], "", [f"the sentence does not say 0 degrees points {offer.directions[ident]['short']}; leave it null for the part's own rule"]
    if ident == OWN:
        missing = [w for w in walls if offer.walls[w].along is None]
        if missing:
            return [], "", [f"{_id_words(missing)} {'has' if len(missing) == 1 else 'have'} no length of its own in the map"]
        return by_own(walls), "0 degrees along each wall's own length", []
    return [{"walls": walls, "zero_degrees": offer.directions[ident]["vector"]}], f"0 degrees {offer.directions[ident]['short']}", []


def stated_f12(sentence: str) -> tuple[list[Decimal], list[str]]:
    """Tsai-Wu's interaction term f12* as the sentence writes it right after its label (`F12_LABEL`: "f12* = -0.5", "the interaction
    term as -0.5"), once each; why it cannot be one (written twice with two values, or not strictly between -1 and 1)."""
    text = _plain(sentence)
    values: list[Decimal] = []
    for label in F12_LABEL.finditer(text):
        value = F12_VALUE.match(text, label.end())
        if value is not None and Decimal(value.group(1)) not in values:
            values.append(Decimal(value.group(1)))
    if len(values) > 1:
        return [], [f"the sentence gives Tsai-Wu's interaction term more than once: {_listed([_written(v) for v in values])}"]
    if values and not Decimal(-1) < values[0] < Decimal(1):
        return [], [f"Tsai-Wu's interaction term f12* is strictly between -1 and 1, and the sentence gives {_written(values[0])}"]
    return values, []


def _typed(tool: str, args: dict[str, Any], sentence: str, offer: Offer, stated: dict[str, Any] | None = None,
           reference: str | None = None, quote: str = "", strengths: bool = False) -> Typed:
    """A step's change in the setup's own form, every value the sentence's; or why it cannot be one. `stated` is the ply material a
    material step before it in the plan states, for a layup of it. With `reference` (a plan that finds the load the sentence asks for:
    "buckling", the load that buckles the part, or "failure", the load at which its first ply fails), a force or a pressure with no
    value is a reference load of 1 in the unit the sentence asks the load in (`_reference`). `quote` is the
    step's own words, which a support held in chosen freedoms is read by (`_hold`). With `strengths`, the plan's run answers only with
    every strength of a ply, so a library material that lacks some is asked for them whatever the sentence asks."""
    out = Typed()
    text = _plain(sentence)
    if tool == "material":
        return _material(args, sentence, out)
    if tool == "criterion":
        criterion = args.get("criterion")
        if criterion not in CRITERIA:
            out.reasons.append(f"{shown(criterion, 'the criterion given') if criterion else 'no criterion'} is not a criterion on offer; "
                               f"they are {_listed(list(CRITERIA))}")
        elif not CRITERION_NAMED[criterion].search(text):
            out.reasons.append(f"the sentence does not name {CRITERION_WORDS[criterion]}; a criterion is set only when the sentence names it")
        elif criterion == "tsai_wu":
            values, reasons = stated_f12(sentence)
            out.reasons += reasons
            if not out.reasons and not values:
                out.ask = ("Tsai-Wu needs its interaction term f12*, measured or assumed, a number between -1 and 1 (-0.5 is a common "
                           "assumption): what is it, or should the strength ratios be by maximum stress or Tsai-Hill instead?")
            elif not out.reasons:
                out.change = {"action": "criterion", "criterion": criterion, "f12_star": float(values[0])}
                out.line = f"Strength ratios by Tsai-Wu, its interaction term f12* = {_written(values[0])} as the sentence gives it"
        else:
            out.change, out.line = {"action": "criterion", "criterion": criterion}, f"Strength ratios by {CRITERION_WORDS[criterion]}"
        return out
    walls, reasons = _walls(args.get("walls"), offer)
    if reasons:
        out.reasons += reasons
        return out
    if tool in ("point_force", "probe"):
        return _at_point(tool, args, walls, sentence, offer, out)
    if tool == "acceleration":
        return _acceleration(args, walls, sentence, quote, offer, out)
    if tool in part_stack.TOOLS:
        if walls is None:
            out.reasons.append("a step that adds plies or changes their material names the walls they are on")
            return out
        return (part_stack.added(args, walls, sentence, offer, quote, out) if tool == "add_plies" else
                part_stack.swapped(args, walls, sentence, offer, out, stated, strengths))
    if tool in ("layup", "pressure"):
        if walls is None:
            out.reasons.append(f"a {tool} names the walls it goes on")
            return out
        out.walls = walls
        if tool == "pressure" and reference and _blank(args.get("value")):
            return _pressure_reference(args, walls, sentence, offer, out, reference)
        return _layup(args, walls, sentence, offer, out, stated, strengths) if tool == "layup" else _pressure(args, walls, sentence, offer, out)
    edges, out.groups, where, reasons = _edges(args.get("edges"), walls, offer)
    if reasons:
        out.reasons += reasons
        return out
    out.walls = list(dict.fromkeys(edge.wall for edge in edges))
    if tool == "unload":
        if not edges and walls is None:
            out.reasons.append("an unload names the edge groups or the walls whose loads go")
            return out
        on_walls = walls if not edges else []
        out.walls = out.walls or list(on_walls)
        out.change = {"action": "unload", "on": _pairs(edges), "walls": list(on_walls)}
        out.line = f"Take the loads off {where}" if edges else f"Take the loads off {_id_words(on_walls)}"
        return out
    if not edges:
        out.reasons.append(f"a {'support' if tool == 'hold' else 'move' if tool == 'move' else 'force' if tool == 'force' else 'moment' if tool == 'moment' else 'step freeing edges'} "
                           "names the edge groups it goes on")
        return out
    bores = [edge.id for edge in edges if edge.hole]
    if bores and tool == "move":
        out.reasons.append(f"a move is not put on a hole's bore here: move an edge, or hold {_id_words(bores)} and put the pin's load on "
                           "a piece of it")
        return out
    if bores and tool in ("force", "moment"):
        out.reasons.append(f"a {tool} is not put on a hole's bore here: a pin's or a bolt's load bears on part of the bore, and one spread "
                           f"evenly round {_id_words(bores)} would not be it; put the {tool} on an edge")
        return out
    other_edge = _edge_length_reason(quote, out.groups, edges, offer)
    if other_edge:
        out.reasons.append(other_edge)
        return out
    if tool == "free":
        out.change, out.line = {"action": "free", "on": _pairs(edges)}, f"Free {where}"
        return out
    if tool == "hold":
        return _hold(args, edges, where, sentence, quote, offer, out)
    if tool == "move":
        return _move(args, edges, where, sentence, quote, offer, out)
    if tool == "moment":
        return _moment(args, edges, where, sentence, offer, out)
    if reference and args.get("value") in (None, "", []):
        return _reference(args, edges, where, sentence, offer, out, reference)
    per_width = line_load_unit(str(args.get("unit") or ""))
    if per_width is not None:  # a load per unit of the edges' length, "150 N per mm of width": the total is it times their length
        number, newtons, words, reasons = _per_width(args.get("value"), per_width, edges, sentence, offer)
    else:
        number, newtons, words, reasons = _measure(args.get("value"), args.get("unit"), sentence, FORCE_UNITS, "force")
    direction = args.get("direction")
    if direction not in DIRECTIONS:
        reasons.append("a force names the direction it acts along: +x, -x, +y, -y, +z or -z")
    if reasons:
        out.reasons += reasons
        return out
    sign = -1 if number < 0 else 1
    said = _direction_reasons(direction, sign, out.groups, sentence, offer) or [r for r in (_sense_lost(number, direction, sentence),) if r]
    if said and not (_unsaid_way(said) and _way_kept(direction, sign, sentence, _standing(offer, {e.key for e in edges}))):
        out.reasons += said
        return out
    k = AXES.index(direction[1])
    force = [0.0, 0.0, 0.0]
    force[k] = float(newtons) * (1 if direction[0] == "+" else -1)
    effective = ("+" if force[k] > 0 else "-") + direction[1]
    out.change = {"action": "force", "on": _pairs(edges), "force_N": force}
    spread = "along it" if len(edges) == 1 else "along them"
    out.line = f"A force of {words} {_sense_words(effective, out.groups, sentence, offer)} on {where}, spread evenly {spread}"
    return out


def units_written(sentence: str) -> list[tuple[str, str] | str]:
    """Every unit of a load the sentence writes, with or without a number: each load per length ("lb/in", "N per mm") by its force and
    length units, and each force unit by its name."""
    found: list[tuple[str, str] | str] = []
    plain = _plain(sentence)
    for match in re.finditer(r"(?<![a-z])([a-z]+)\s*(?:/|per\s+(?:unit\s+of\s+)?)\s*([a-z]+)\b", plain):
        unit = line_load_unit(match.group(0))
        if unit is not None and unit not in found:
            found.append(unit)
    for word in re.findall(r"(?<![a-z/])([a-z]+)(?![a-z]|\s*/|\s+per\b)", plain):
        named = unit_named(word)
        if named in FORCE_UNITS and named not in found:
            found.append(named)
    return found


# The load a plan finds on a reference load of 1 (ADR-0171 amendments 16 and 18), in the line's words: what the factor on it is
FOUND_ON = {"buckling": "the buckling factor on it is the load that buckles the part",
            "failure": "the strength ratio on it is the load at which the first ply fails",
            "carried": "the factor on it is the load the part carries"}
# A load at which the part fails, asked of a static check with no size of it given (ADR-0171 amendment 19): "at what total pull does the
# first ply fail", "how much can it take", "its failure load"; found on a reference load as a buckling load is
_LOAD_WORD = r"(?:load|pull|push|force|tension|compression|pressure|moment|weight)"
FAILURE_LOAD_ASKED = re.compile(
    rf"\b(?:at\s+)?what\s+(?:total\s+|applied\s+|edge\s+|end\s+|uniform\s+|running\s+)?{_LOAD_WORD}\b[^.?!;]*\b(?:fail\w*|break\w*|rupture\w*)"
    rf"|\b(?:fail\w*|break\w*)\b[^.?!;]*\bat\s+what\s+(?:total\s+)?{_LOAD_WORD}\b"
    rf"|\bhow\s+(?:much|big\s+a|large\s+a|heavy\s+a)\s+(?:{_LOAD_WORD}\s+)?(?:can|could|will|would)\s+(?:it|the\s+\w+|this(?:\s+\w+)?)\s+"
    rf"(?:take|carry|hold|withstand|support|bear|stand)"
    rf"|\bhow\s+much\s+(?:it|the\s+\w+|this(?:\s+\w+)?)\s+(?:can|could)\s+(?:take|carry|hold|withstand|support|bear|stand)"
    rf"|\b(?:first[\s-]+ply\s+)?failure\s+{_LOAD_WORD}s?\b|\b{_LOAD_WORD}\s+at\s+(?:first[\s-]+ply\s+)?failure\b"
    rf"|\b{_LOAD_WORD}\s+(?:it|the\s+\w+)\s+(?:can|could)\s+(?:take|carry|withstand|bear)\b|\b(?:load|pressure)[\s-]+(?:carrying\s+)?capacity\b"
    rf"|\b(?:maximum|largest|highest|most)\s+{_LOAD_WORD}\s+(?:it|the\s+\w+)\s+(?:can|could)\b")


def _reference(args: dict[str, Any], edges: list[Edge], where: str, sentence: str, offer: Offer, out: Typed,
               finds: str = "buckling") -> Typed:
    """A reference load for a load the sentence asks for and gives no size of (ADR-0171 amendments 16 and 18): the load that buckles
    the part (`finds` "buckling") or at which its first ply fails ("failure"). 1 of the unit the sentence asks it in, a running load (per
    length, times the edges' length as `_per_width` does) or a force, along the direction given and held to the sentence's words for it;
    where the sentence writes no load's unit at all, 1 N. The factor on it is then that load, in that unit."""
    text = str(args.get("unit") or "")
    per_width = line_load_unit(text)
    unit = per_width if per_width is not None else unit_named(text)
    written = units_written(sentence)
    asked = {"buckling": "a buckling load", "carried": "the load the part carries"}.get(finds, "a load at failure")
    if not written and (unit is None or unit == "N") and not text.strip("N "):
        unit = "N"  # no load's unit written anywhere: the solve's own, said in the line
    elif unit not in written or (per_width is None and unit not in FORCE_UNITS):
        out.reasons.append(f"{asked} the sentence gives no size of is found on a reference load of 1 in the unit the sentence "
                           f"asks it in, and the sentence writes no {shown(text, 'unit given')}"
                           + (f"; it writes {_and_words([u if isinstance(u, str) else '/'.join(u) for u in written])}" if written else ""))
        return out
    direction = args.get("direction")
    if direction not in DIRECTIONS:
        out.reasons.append("a force names the direction it acts along: +x, -x, +y, -y, +z or -z")
        return out
    out.reasons += _direction_reasons(direction, 1, out.groups, sentence, offer)
    if out.reasons:
        return out
    if per_width is not None:
        force_unit, length_unit = per_width
        seen: set[tuple[str, str]] = set()
        length = Decimal(0)
        for edge in edges:
            key = offer.canonical.get(edge.key, edge.key)
            if key not in seen:
                seen.add(key)
                length += Decimal(repr(edge.length_mm))
        newtons = FORCE_UNITS[force_unit] / LENGTH_UNITS[length_unit] * length
        said = f"1 {force_unit}/{length_unit}"
        words = f"{said} over the edges' {_number_words(length)} mm ({_number_words(newtons)} N in all)"
    else:
        newtons = FORCE_UNITS[unit]
        said = f"1 {unit}"
        words = f"{said}" + ("" if unit == "N" else f" ({_number_words(newtons)} N)")
    k = AXES.index(direction[1])
    force = [0.0, 0.0, 0.0]
    force[k] = float(newtons) * (1 if direction[0] == "+" else -1)
    out.change = {"action": "force", "on": _pairs(edges), "force_N": force,
                  "reference": {"value": 1, "unit": said.split(" ", 1)[1], "per_length": per_width is not None}}
    spread = "along it" if len(edges) == 1 else "along them"
    out.line = (f"A reference load of {words} {_sense_words(direction, out.groups, sentence, offer)} on {where}, spread evenly {spread}: "
                f"the sentence gives no size, so {FOUND_ON[finds]}, in {said.split(' ', 1)[1]}")
    return out


def _pressure_reference(args: dict[str, Any], walls: list[str], sentence: str, offer: Offer, out: Typed, finds: str) -> Typed:
    """A reference pressure for a pressure the sentence asks for and gives no size of (ADR-0171 amendment 19): 1 of the pressure unit
    the sentence writes, or 1 kPa where it writes none, on the side given; the factor on it is that pressure, in that unit."""
    text = str(args.get("unit") or "").strip()
    named = unit_named(text) if text else None
    plain = _plain(sentence)
    written = [u for u in PRESSURE_UNITS if re.search(rf"(?<![a-z]){re.escape(u.lower())}(?![a-z])", plain)]
    if named is None and not text and not written:
        named = "kPa"
    if named not in PRESSURE_UNITS or (written and named not in written) or (not written and named != "kPa"):
        out.reasons.append(f"a pressure the sentence gives no size of is found on a reference pressure of 1 in the unit the sentence "
                           f"asks it in, and the sentence writes no {shown(text, 'unit given')}"
                           + (f"; it writes {_and_words(written)}" if written else ""))
        return out
    side = args.get("side")
    if side not in SIDES:
        out.reasons.append("a pressure names the side it pushes on: side_a or side_b")
        return out
    pushed, other = ("A", "B") if side == "side_a" else ("B", "A")
    kpa = PRESSURE_UNITS[named]
    out.change = {"action": "pressure", "on": list(walls), "pressure_kPa": float(kpa), "pushes_on": side,
                  "reference": {"value": 1, "unit": named, "per_length": False}}
    face = _side_words(walls, side, offer)
    face = f" ({face})" if face else ""
    whose = "its" if len(walls) == 1 else "each one's"
    found = FOUND_ON[finds].replace("load", "pressure")
    out.line = (f"A reference pressure of 1 {named}" + ("" if named == "kPa" else f" ({_number_words(kpa)} kPa)")
                + f" on {_walls_words(walls, sentence, offer)}, pushing on {whose} side {pushed}{face} toward side {other}: "
                f"the sentence gives no size, so {found}, in {named}")
    return out


def _per_width(value: Any, unit: tuple[str, str], edges: list[Edge], sentence: str, offer: Offer
               ) -> tuple[Decimal | None, Decimal | None, str, list[str]]:
    """An edge force the sentence writes per unit of width ("150 N per mm of width", "200 lbf/in"): the number the sentence writes with
    that load per length beside it, times the length of the edges it is on (each edge once, a seam two walls share counted once), as
    the total a force step spreads evenly along them; its words say both."""
    force_unit, length_unit = unit
    number, reason = _number(value, sentence, "force", directed=True)
    if reason:
        return None, None, "", [reason]
    if force_unit not in FORCE_UNITS or length_unit not in LENGTH_UNITS:
        return None, None, "", [f"a load per width is taken in a force ({', '.join(FORCE_UNITS)}) per a length ({', '.join(LENGTH_UNITS)})"]
    if f"{force_unit}/{length_unit}" not in units_beside(sentence, number):
        return None, None, "", [f"the sentence does not write {_written(abs(number))} {force_unit} per {length_unit}"]
    seen: set[tuple[str, str]] = set()
    length = Decimal(0)
    for edge in edges:
        key = offer.canonical.get(edge.key, edge.key)
        if key not in seen:
            seen.add(key)
            length += Decimal(repr(edge.length_mm))
    newtons = number * FORCE_UNITS[force_unit] / LENGTH_UNITS[length_unit] * length
    words = (f"{_written(abs(number))} {force_unit} per {length_unit} of width over the edges' {_number_words(length)} mm "
             f"({_number_words(abs(newtons))} N in all)")
    return number, newtons, words, []


def _normal_axis(edges: list[Edge], offer: Offer) -> int | None:
    """The one axis of the part every wall of the edges lies across (its normal along it), or None where they lie across none or several."""
    found = {_axis_of(offer.walls[wall].normal) for wall in dict.fromkeys(edge.wall for edge in edges)}
    return AXES.index(next(iter(found))[1]) if len(found) == 1 and None not in found else None


def _freedom_words(freedoms: list[str]) -> str:
    """Freedoms of the part's axes in words: "along x and z and against turning about y"."""
    moves = [f for f in freedoms if len(f) == 1]
    turns = [f[1] for f in freedoms if len(f) == 2]
    said = [f"along {_and_words(moves)}"] if moves else []
    said += [f"against turning about {_and_words(turns)}"] if turns else []
    return " and ".join(said)


def _hold(args: dict[str, Any], edges: list[Edge], where: str, sentence: str, quote: str, offer: Offer, out: Typed) -> Typed:
    """A support on edges: clamped, pinned, simply supported or simply supported free in plane as the sentence names it (`HOLD_NAMED`),
    or held in the freedoms it names alone (ADR-0171 amendment 19): "built in against rotation but free to slide in the plane" the
    wall's normal and the turns about the two in-plane axes, never the turn about the normal, which a thin wall has not (ADR-0171
    amendment 24; `part_rigid.held_rows`). A kind the step's own words go against is refused, naming what they say: a clamp or a pin
    of an edge they leave free to slide, a clamp of one free to turn, a simple support (which also holds each edge along its own
    line) of edges held out of plane only, and a hold of the walls' normal alone where the words name a simple support out of plane
    only, which is the simple support free in plane: it holds the turn along each edge too (ADR-0169 amendment 18). A flat wall's edges
    simply supported in a sentence that asks for buckling are simply supported free in plane, as the buckling charts mean them, unless
    the words hold them along their own line (`ALONG_ITSELF`): a simple support holding a side that runs along the load would carry it."""
    holds = args.get("holds")
    said = _plain(quote or sentence)
    text = _plain(sentence)
    if holds not in HOLDS:
        out.reasons.append("a support is clamped, pinned, simply supported or held in chosen freedoms, and this one names none of them")
        return out
    normal = _normal_axis(edges, offer)
    if holds in ("simply supported", SIMPLY_FREE) and any(edge.hole for edge in edges):
        out.reasons.append("a hole's bore is clamped, pinned or held in chosen freedoms; a simple support holds an edge along its own line, "
                           "which a bore has not")
        return out
    flat = all(offer.walls[wall].normal is not None for wall in dict.fromkeys(edge.wall for edge in edges))
    # a simple support in a sentence that asks for buckling is named free in plane by the buckling it asks (ADR-0169 amendment 18)
    for_buckling = BUCKLING_ASKED.search(text) is not None and HOLD_NAMED["simply supported"].search(text) is not None
    if holds != "held":
        if not HOLD_NAMED[holds].search(text) and not (holds == SIMPLY_FREE and for_buckling):
            out.reasons.append(f"the sentence does not say the edges are {holds}; a support is set only as the sentence names it")
        elif holds == SIMPLY_FREE and not flat:
            out.reasons.append(f"{SIMPLY_FREE} holds edges of flat walls only: on a curved wall the turn it holds would stop the edge "
                               "sliding along itself, so a curved wall's edge is simply supported")
        elif holds in ("clamped", "pinned") and (FREE_TO_SLIDE.search(said) or FREE_TO_NARROW.search(said)):
            out.reasons.append(f"the words leave the edges free to slide, and a {'clamp' if holds == 'clamped' else 'pin'} holds every "
                               "translation: hold them in the freedoms the words name (held), with the translations they leave free out")
        elif holds == "clamped" and FREE_TO_TURN.search(said):
            out.reasons.append("the words leave the edges free to turn, and a clamp holds every turn: pin them, or hold them in the "
                               "freedoms the words name (held)")
        elif holds == "simply supported" and (OUT_OF_PLANE_ONLY.search(said) or HOLD_NAMED[SIMPLY_FREE].search(said)):
            out.reasons.append("the words leave the edges free in their plane, and a simple support also holds each edge along its own "
                               f"line: hold them {SIMPLY_FREE}")
        elif holds == "simply supported" and for_buckling and flat and not ALONG_ITSELF.search(said):
            out.reasons.append("the sentence asks the part's buckling, and a simple support also holds each edge along its own line, "
                               "so a side running along a load in the wall's plane carries that load and the wall is not squeezed as "
                               f"the sentence means: a flat wall's edges simply supported for buckling are {SIMPLY_FREE}, unless the "
                               "words hold them along their own line")
        else:
            verb = {"clamped": "Clamp", "pinned": "Pin", "simply supported": "Simply support",
                    SIMPLY_FREE: "Simply support, free in plane,"}[holds]
            out.change, out.line = {"action": "hold", "on": _pairs(edges), "holds": holds}, f"{verb} {where}"
        return out
    raw = args.get("freedoms")
    freedoms = [f for f in FREEDOMS if isinstance(raw, list) and f in raw]
    if not isinstance(raw, list) or not raw or len(freedoms) != len(raw):
        out.reasons.append("a support held in chosen freedoms lists some of x, y, z, rx, ry and rz, each once")
        return out
    if not names_freedoms(said):
        out.reasons.append("the words do not say which freedoms the edges are held in (such as \"out-of-plane only\" or \"free to "
                           "slide in the plane\"); a support is held in chosen freedoms only as the sentence names them")
        return out
    in_plane = [AXES[k] for k in range(3) if k != normal] if normal is not None else []
    if HOLD_NAMED[SIMPLY_FREE].search(said) and OUT_OF_PLANE_ONLY.search(said) and normal is not None and freedoms == [AXES[normal]]:
        out.reasons.append(f"the words name a simple support held out of plane only, which is {SIMPLY_FREE}: it holds the turn along "
                           f"each edge too, which {AXES[normal]} alone leaves free and so reads the panel softer")
    elif OUT_OF_PLANE_ONLY.search(said) and normal is not None and freedoms != [AXES[normal]]:
        out.reasons.append(f"the words hold the edges out of plane only, which is along {AXES[normal]} alone for "
                           f"{_id_words(list(dict.fromkeys(e.wall for e in edges)))}")
    elif FREE_TO_SLIDE.search(said) and any(f in in_plane for f in freedoms) and re.search(r"\bin[\s-]+(?:its\s+|the\s+)?plane\b", said):
        out.reasons.append(f"the words leave the edges free to slide in their plane, along {_and_words(in_plane)}, and the step holds "
                           f"{_and_words([f for f in freedoms if f in in_plane])}")
    elif (FREE_TO_SLIDE.search(said) and normal is not None and flat and f"r{AXES[normal]}" in freedoms
          and re.search(r"\bin[\s-]+(?:its\s+|the\s+)?plane\b", said)):
        out.reasons.append(f"the words leave the edges free to slide in their plane, and the step holds r{AXES[normal]}, the turn about "
                           f"the wall's normal, which a thin wall has not: free to slide in its plane, an edge is held in "
                           f"{_and_words([AXES[normal], *(f'r{a}' for a in in_plane)])} alone")
    elif FREE_TO_TURN.search(said) and any(len(f) == 2 for f in freedoms):
        out.reasons.append("the words leave the edges free to turn, and the step holds a turn")
    elif HELD_TURNS.search(said) and not any(len(f) == 2 for f in freedoms):
        out.reasons.append("the words hold the edges against turning, and the step holds no turn")
    if out.reasons:
        return out
    free = [f for f in FREEDOMS if f not in freedoms]
    out.change = {"action": "hold", "on": _pairs(edges), "holds": "held", "freedoms": freedoms}
    out.line = f"Hold {where} {_freedom_words(freedoms)} alone" + (f"; free {_freedom_words(free).replace('against turning', 'to turn')}"
                                                                    if free else "")
    return out


def _move(args: dict[str, Any], edges: list[Edge], where: str, sentence: str, quote: str, offer: Offer, out: Typed) -> Typed:
    """A support that moves its edges a set distance along one direction (ADR-0171 amendment 31; the setup's `moves_mm`, ADR-0193
    amendment 2): the distance as the sentence writes it with its unit of length, the direction as it names it (an axis, or a pull or a
    push on an end), on a move the words themselves make (`MOVE_SAID`). Beside the move the edges are clamped or pinned only as the
    sentence names it, as a support is, or held in chosen freedoms: the moved axis alone needs no more words than the move, any other
    freedom the words that hold it. A clamp or a pin of edges the words leave free to narrow or to slide is refused."""
    holds = args.get("holds")
    said = _plain(quote or sentence)
    text = _plain(sentence)
    if holds not in ("clamped", "pinned", "held"):
        out.reasons.append("edges moved a set distance are clamped, pinned or held in chosen freedoms beside their move, and this step "
                           "names none of them")
        return out
    if not MOVE_SAID.search(said):
        out.reasons.append("the sentence moves no edge a set distance; a move stands on the sentence's own words for it, such as "
                           "\"pulled 2 mm\" or \"displaced 0.05 in along x\"")
        return out
    number, millimetres, words, reasons = _measure(args.get("value"), args.get("unit"), sentence, LENGTH_UNITS, "move")
    direction = args.get("direction")
    if direction not in DIRECTIONS:
        reasons.append("a move names the direction the edges move along: +x, -x, +y, -y, +z or -z")
    if reasons:
        out.reasons += reasons
        return out
    if number == 0:
        out.reasons.append("a move of nothing is a support that holds its edges where they are: a hold step")
        return out
    out.reasons += _direction_reasons(direction, -1 if number < 0 else 1, out.groups, sentence, offer, "move") or [
        r for r in (_sense_lost(number, direction, sentence),) if r]
    if out.reasons:
        return out
    axis = direction[1]
    if holds == "held":
        raw = args.get("freedoms")
        freedoms = [f for f in FREEDOMS if isinstance(raw, list) and f in raw]
        if not isinstance(raw, list) or not raw or len(freedoms) != len(raw):
            out.reasons.append("a move held in chosen freedoms lists some of x, y, z, rx, ry and rz, each once")
        elif axis not in freedoms:
            out.reasons.append(f"the edges move along {axis}, so the support holds {axis}: its freedoms name it")
        elif freedoms != [axis] and not names_freedoms(said):
            out.reasons.append("the words do not say which other freedoms the moved edges are held in; beside its move a support is "
                               f"held in more than {axis} only as the sentence names them")
    elif not HOLD_NAMED[holds].search(text):
        out.reasons.append(f"the sentence does not say the moved edges are {holds}; beside its move a support is {holds} only as the "
                           f"sentence names it, else held along {axis} alone")
    elif FREE_TO_SLIDE.search(said) or FREE_TO_NARROW.search(said):
        out.reasons.append(f"the words leave the moved edges free to narrow or to slide, and a {'clamp' if holds == 'clamped' else 'pin'} "
                           f"holds every translation: hold them along {axis} alone (held)")
    if out.reasons:
        return out
    k = AXES.index(axis)
    moves = [0.0, 0.0, 0.0]
    moves[k] = float(millimetres) * (1 if direction[0] == "+" else -1)
    effective = ("+" if moves[k] > 0 else "-") + axis
    out.change = {"action": "move", "on": _pairs(edges), "holds": holds, "moves_mm": moves, "written": f"{_written(abs(number))} {unit_named(str(args.get('unit')))}"}
    if holds == "held":
        out.change["freedoms"] = freedoms
        free = [f for f in FREEDOMS if f not in freedoms]
        beside = f"held {_freedom_words(freedoms)} alone" + (f"; free {_freedom_words(free).replace('against turning', 'to turn')}" if free else "")
    else:
        beside = f"{holds} beside it: every other translation {'and every turn ' if holds == 'clamped' else ''}held there"
    out.line = f"A move of {words} {_sense_words(effective, out.groups, sentence, offer)} on {where}, {beside}"
    return out


# A moment's units (ADR-0171 amendment 19), by their factor to N·mm: a force unit and a length unit joined, in either order ("in-lb",
# "lbf·in", "N·m", "N m", "Nm", "ft-lb", "inch-pounds")
MOMENT_UNITS = {"N·mm": Decimal(1), "N·m": Decimal(1000), "kN·m": Decimal(10) ** 6, "kN·mm": Decimal(1000),
                "lbf·in": Decimal(repr(LBF)) * Decimal(repr(INCH)) * 1000, "lbf·ft": Decimal(repr(LBF)) * Decimal(repr(INCH)) * 12000}
_JOIN = r"\s*(?:[·.*×x-]|\s)\s*"
_POUND = r"(?:lbf|lbs?|pounds?(?:[\s-]*force)?)"
MOMENT_UNIT = re.compile(
    rf"^(?:(?P<nmm>n{_JOIN}mm|newton[\s-]*mil+imet(?:re|er)s?)|(?P<knmm>kn{_JOIN}mm)|(?P<knm>kn{_JOIN}m|knm|kilonewton[\s-]*met(?:re|er)s?)"
    rf"|(?P<nm>n{_JOIN}m|nm|newton[\s-]*met(?:re|er)s?)"
    rf"|(?P<lbin>{_POUND}{_JOIN}(?:in|inch(?:es)?)|(?:in|inch(?:es)?){_JOIN}{_POUND})"
    rf"|(?P<lbft>{_POUND}{_JOIN}(?:ft|foot|feet)|(?:ft|foot|feet){_JOIN}{_POUND}))(?![a-z])")
_MOMENT_NAMES = {"nmm": "N·mm", "knmm": "kN·mm", "knm": "kN·m", "nm": "N·m", "lbin": "lbf·in", "lbft": "lbf·ft"}
MOMENT_SAID = re.compile(r"\bmoments?\b|\bcouples?\b|\btorques?\b|\btwist\w*|\btorsion\w*")
_A_NUMBER = re.compile(r"(?<![\w.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)")


def moment_unit(text: str) -> str | None:
    """A moment's unit as written ("3 in-lb" -> lbf·in), by `MOMENT_UNITS`'s name; None when the text begins with none."""
    found = MOMENT_UNIT.match(_plain(text).strip())
    return next((_MOMENT_NAMES[k] for k, v in found.groupdict().items() if v), None) if found else None


def moments_beside(sentence: str, number: Decimal) -> list[str | None]:
    """The moment unit the sentence writes right after each place it writes the number, None where it writes none there."""
    plain = _plain(sentence)
    found: list[str | None] = []
    for match in _A_NUMBER.finditer(plain):
        try:
            value = Decimal(match.group())
        except ArithmeticError:
            continue
        if abs(value) == abs(number):
            found.append(moment_unit(plain[match.end():]))
    return found


def _moment(args: dict[str, Any], edges: list[Edge], where: str, sentence: str, offer: Offer, out: Typed) -> Typed:
    """A moment on edges (ADR-0171 amendment 19), spread along them as the setup's edge moment spreads it (ADR-0193 amendment 3): its
    size as the sentence writes it with a moment's unit beside it ("3 in-lb", "2 N·m"), about the axis given by the right-hand rule. The
    sentence must name a moment, a couple or a torque; one it says bends the part out of its plane is not about a wall's own normal."""
    text = _plain(sentence)
    if not MOMENT_SAID.search(text):
        out.reasons.append("the sentence names no moment, couple or torque; a moment is set only as the sentence names it")
        return out
    number, reason = _number(args.get("value"), sentence, "moment", directed=True)
    if reason:
        out.reasons.append(reason)
        return out
    unit = moment_unit(str(args.get("unit") or ""))
    beside = moments_beside(sentence, number)
    if unit is None:
        out.reasons.append(f"{shown(args.get('unit'), 'the unit given')} is not a unit of a moment; a moment is taken in "
                           f"{', '.join(MOMENT_UNITS)} (or in-lb, ft-lb, N m as written)")
        return out
    if unit not in beside:
        typed = next((b for b in beside if b), None)
        out.reasons.append(f"the sentence writes {_written(abs(number))} {typed}, and the step gives it in {unit}" if typed else
                           f"the sentence does not write {_written(abs(number))} with a moment's unit beside it")
        return out
    direction = args.get("direction")
    if direction not in DIRECTIONS:
        out.reasons.append("a moment names the axis it turns about, by the right-hand rule: +x, -x, +y, -y, +z or -z")
        return out
    turned = _sense_lost(number, direction, sentence)
    if turned:
        out.reasons.append(turned)
        return out
    k = AXES.index(direction[1])
    walls = list(dict.fromkeys(edge.wall for edge in edges))
    normals = {_axis_of(offer.walls[w].normal) for w in walls}
    if (re.search(r"\bout[\s-]+of[\s-]+(?:its|the|their)\s+plane\b", text) and None not in normals
            and all(n[1] == direction[1] for n in normals)):
        out.reasons.append(f"the sentence bends the part out of its plane, and a moment about {direction[1]}, the normal of "
                           f"{_id_words(walls)}, turns it in its plane")
        return out
    size = number * MOMENT_UNITS[unit]
    moment = [0.0, 0.0, 0.0]
    moment[k] = float(size) * (1 if direction[0] == "+" else -1)
    words = f"{_written(abs(number))} {unit}" + ("" if unit == "N·mm" else f" ({_number_words(abs(size))} N·mm)")
    out.change = {"action": "moment", "on": _pairs(edges), "moment_N_mm": moment}
    sense = ("+" if moment[k] > 0 else "-") + direction[1]
    out.line = (f"A moment of {words} about {sense} (by the right-hand rule) on {where}, spread evenly along "
                f"{'it' if len(edges) == 1 else 'them'}")
    return out


def coordinate(value: Any, sentence: str) -> tuple[Decimal | None, str, list[str]]:
    """One coordinate of a point, as a step copies it: a number the sentence writes with a unit of length, the unit written right after
    it there or after the brackets of a point "(x, y, z) in" that holds it; 0 needs no unit. The value in mm and its words, or why not."""
    text = str(value).strip() if isinstance(value, (str, int, float)) and not isinstance(value, bool) else ""
    match = COORDINATE.fullmatch(_plain(text))
    if match is None:
        return None, "", [f"{shown(value, 'a coordinate given')} is not one number with its unit of length"]
    number, reason = _number(match.group(1), sentence, "coordinate")
    if reason:
        return None, "", [reason]
    if number == 0:
        return Decimal(0), "0", []
    named = unit_named(match.group(2)) if match.group(2) else None
    if named not in LENGTH_UNITS:
        return None, "", [f"the coordinate {_written(number)} has no unit of length ({', '.join(LENGTH_UNITS)}); a coordinate is taken only "
                          "with the unit the sentence writes"]
    beside = {unit_named(u) if u else None for u in units_beside(sentence, number)}
    for triple in POINT_TRIPLE.finditer(_plain(sentence)):
        if any(Decimal(triple.group(n)).copy_abs() == number.copy_abs() for n in (1, 2, 3)):
            beside.add(unit_named(triple.group(4)))
    if named not in beside:
        typed = sorted(u for u in beside if u)
        said = f"in {typed[0]}" if typed else "with no unit beside it"
        return None, "", [f"the sentence writes {_written(abs(number))} {said}, and the step gives it in {named}"]
    return number * LENGTH_UNITS[named], f"{_written(number)} {named}", []


def _probe_on_edge(args: dict[str, Any], wall: str, sentence: str, offer: Offer, out: Typed) -> Typed:
    """A probe at a place the sentence names in words, by a wall's end or edge ("how far the loaded end of the web moves", ADR-0171
    amendment 12): the middle of the one edge of that wall in the edge group named, as the map gives it. Heights are not read there:
    an edge's middle is a place to read how far it moves."""
    edges, _, _, reasons = _edges(args.get("edges"), [wall], offer)
    if reasons:
        out.reasons += reasons
        return out
    if len(edges) == 1 and (edges[0].hole or edges[0].shape == "curve"):
        out.reasons.append(f"{'a hole' if edges[0].hole else 'a curved edge'} has no middle on the wall in the map: give the probe's point "
                           "as x, y and z")
        return out
    if len(edges) != 1 or edges[0].centre_mm is None:
        out.reasons.append(f"{wall} has {len(edges)} edges in {' or '.join(offer.groups[g].words for g in args['edges'] if g in offer.groups)}: "
                           "a probe at an edge's middle names a group holding one edge of its wall, or gives its point as x, y and z")
        return out
    if any(isinstance(q, dict) and q.get("what") == "height" for q in args.get("quantities") or []):
        out.reasons.append("a probe read at an edge's middle reads how far it moves: a height through the thickness is asked at a point "
                           "given as x, y and z")
        return out
    edge = edges[0]
    point = [float(v) for v in edge.centre_mm]
    group = next(g for g in args["edges"] if g in offer.groups)
    out.walls = [wall]
    out.change = {"action": "probe", "wall": wall, "at_mm": point}
    out.line = (f"Read the middle of {_walls_words([wall], sentence, offer)}'s edge at {offer.groups[group].words} "
                f"({', '.join(_mm(v) for v in point)} mm): how far it moves and every ply's stress through the thickness there")
    return out


def tip_asked(sentence: str) -> str | None:
    """The words of the sentence asking how far the tip or the free end moves, as it writes them; None when none do."""
    found = TIP_MOVES.search(sentence.lower())
    return sentence[found.start():found.end()] if found else None


def _tip_of(sentence: str, offer: Offer) -> list[str] | None:
    """The walls the sentence says the tip is of: those a name or an id names right after it ("the free end of the stiffener") or as
    its owner just before it ("the web's tip"); None when it names none there."""
    found = TIP_MOVES.search(sentence.lower())
    if found is None:
        return None
    after = re.match(r"\s+of\s+(?:the\s+|its\s+)?([^,.;:?!]{1,50})", sentence[found.end():])
    before = re.search(r"([^,.;:?!]{1,40}?)(?:'s|’s)\s+(?:\w+\s+)?$", sentence[:found.start()])
    walls: list[str] = []
    for words in [m.group(1) for m in (after, before) if m is not None]:
        walls += [w for named in names_in(words, offer) for w in named["walls"]]
        walls += [w for w in offer.walls if re.search(rf"(?<![a-z0-9]){w.lower()}(?![a-z0-9])", words.lower())]
    return [w for w in offer.walls if w in walls] or None


def _tip_probe(sentence: str, setup: dict[str, Any], offer: Offer, index: int) -> tuple | None:
    """A probe at the tip, when the sentence asks how far the tip or the free end moves and no step reads a point (ADR-0171 amendment
    15): the middle of the free end's longest edge, of the walls the sentence says the tip is of when it names any. The free end is the
    one end of the part no support holds across from an end whose every edge a support holds (a cantilever's); with no such end, or
    more than one, or two walls' edges there equally long, there is no probe, and the answer is the largest displacement as before. A
    wing's tip is asked about as its root is (`root_of`), so its walls are never read here."""
    quote = tip_asked(sentence)
    if quote is None or "probe" not in tools_on_offer(offer) or offer.span is not None or _quote_reason(quote, sentence):
        return None
    pieces = _pieces(setup)
    held = {offer.canonical.get(_key(p, pieces), _key(p, pieces))
            for s in setup.get("supports") or [] if isinstance(s, dict) for p in s.get("on") or [] if isinstance(p, dict)}

    def held_edges(group: EdgeGroup) -> int:
        return sum(1 for e in group.edges if offer.canonical.get(e.key, e.key) in held)

    free = []
    for group in offer.groups.values():
        if group.end is None or held_edges(group):
            continue
        axis, side, _ = group.end
        other = offer.groups.get(f"end-{AXES[axis]}-{'low' if side == 'high' else 'high'}")
        if other is not None and held_edges(other) == len(other.edges):
            free.append(group)
    if len(free) != 1:
        return None
    end = free[0]
    named = _tip_of(sentence, offer)
    edges = sorted((e for e in end.edges if e.centre_mm is not None and (named is None or e.wall in named)), key=lambda e: -e.length_mm)
    if not edges or (len(edges) > 1 and edges[1].length_mm >= edges[0].length_mm - 1e-6 * edges[0].length_mm):
        return None
    if sum(1 for e in end.edges if e.wall == edges[0].wall) != 1:
        return None
    typed = _probe_on_edge({"edges": [end.id]}, edges[0].wall, sentence, offer, Typed())
    if typed.reasons:
        return None
    typed.line = f"The tip, the end no support holds: {typed.line[0].lower()}{typed.line[1:]}"
    return index, "probe", typed, quote, None


def _middle_of(wall: dict[str, Any]) -> list[float] | None:
    """The middle of a flat wall whose outline is a rectangle (four straight sides, each along the box of its corners), with no hole
    within a hole's own width of it; None for any other wall."""
    if not isinstance(wall, dict) or (wall.get("shape") or {}).get("is") != "flat":
        return None
    outline = next((loop for loop in wall.get("loops") or [] if isinstance(loop, dict) and loop.get("is") == "outline"), None)
    pieces = (outline or {}).get("pieces") or []
    if len(pieces) != 4 or any(not isinstance(p, dict) or p.get("is") != "line" for p in pieces):
        return None
    corners = [_vec(p.get("from_mm")) for p in pieces]
    if any(c is None for c in corners):
        return None
    middle = [sum(c[k] for c in corners) / 4 for k in range(3)]
    a, b, c, d = corners  # a rectangle: its diagonals cross at their middles and are as long as each other
    if (math.dist(a, c) == 0 or abs(math.dist(a, c) - math.dist(b, d)) > 1e-6 * math.dist(a, c)
            or math.dist([(a[k] + c[k]) / 2 for k in range(3)], [(b[k] + d[k]) / 2 for k in range(3)]) > 1e-6 * math.dist(a, c)):
        return None
    for hole in wall.get("holes") or []:
        centre = _vec(hole.get("centre_mm")) if isinstance(hole, dict) else None
        width = hole.get("diameter_mm") if isinstance(hole, dict) else None
        width = width if isinstance(width, (int, float)) else max((hole.get("size_mm") or [0]) if isinstance(hole, dict) else [0])
        if centre is None or math.dist(centre, middle) <= float(width or 0):
            return None
    return middle


def _middle_probe(sentence: str, offer: Offer, index: int) -> tuple | None:
    """A probe at the middle of a panel, when the sentence asks how far its middle moves ("the centre deflection", "how much it flexes
    in the middle") and no step reads a point (ADR-0171 amendment 19): the middle of the one wall the sentence names, or of the part's one
    wall, where it is a flat rectangle with no hole there (`_middle_of`); else no probe, and the answer is the largest displacement."""
    found = MIDDLE_MOVES.search(_plain(sentence))
    if found is None or "probe" not in tools_on_offer(offer) or offer.span is not None:
        return None
    named = [w for entry in names_in(sentence, offer) for w in entry["walls"]]
    named += [w for w in offer.walls if re.search(rf"(?<![a-z0-9]){w.lower()}(?![a-z0-9])", _plain(sentence))]
    walls = list(dict.fromkeys(named)) or list(offer.walls)
    if len(walls) != 1:
        return None
    wall = next((w for w in offer.part_map.get("walls") or [] if isinstance(w, dict) and w.get("id") == walls[0]), None)
    middle = _middle_of(wall) if wall is not None else None
    if middle is None:
        return None
    quote = sentence[found.start():found.end()] if _plain(sentence) == sentence.lower() else found.group(0)
    if _quote_reason(quote, sentence):
        return None
    typed = Typed(walls=[walls[0]], change={"action": "probe", "wall": walls[0], "at_mm": middle})
    typed.line = (f"The middle of {_walls_words([walls[0]], sentence, offer)}, read at ({', '.join(_mm(v) for v in middle)}) mm: how far "
                  "it moves and every ply's stress through the thickness there")
    return index, "probe", typed, quote, None


def _at_point(tool: str, args: dict[str, Any], walls: list[str] | None, sentence: str, offer: Offer, out: Typed) -> Typed:
    """A point force or a probe: one wall, and a point whose three coordinates are each the sentence's (`coordinate`); a point force's
    force read as an edge force's is, its direction held to the sentence's words."""
    what = "a point force" if tool == "point_force" else "a probe"
    if walls is None or len(walls) != 1:
        out.reasons.append(f"{what} names the one wall its point is on")
    at = args.get("at")
    if tool == "probe" and at in (None, []) and args.get("edges") not in (None, []) and walls is not None and len(walls) == 1:
        return _probe_on_edge(args, walls[0], sentence, offer, out)  # a point the sentence names by a wall's end or edge (amendment 12)
    if not isinstance(at, list) or len(at) != 3:
        out.reasons.append(f"{what} gives its point as three values, x, y and z, each with its unit"
                           + (", or the edge group whose edge of its wall it is read at the middle of" if tool == "probe" else ""))
        return out
    mm, words = [], []
    for axis, value in zip(AXES, at, strict=True):
        number, word, reasons = coordinate(value, sentence)
        out.reasons += [f"{axis}: {reason}" for reason in reasons]
        mm.append(number)
        words.append(f"{axis} = {word}")
    if out.reasons:
        return out
    wall = walls[0]
    out.walls = [wall]
    point = [float(v) for v in mm]
    place = ", ".join(words) + (" (" + ", ".join(_number_words(v) for v in mm) + " mm)" if any("mm" not in w and w[-1] != "0" for w in words) else "")
    on = _walls_words([wall], sentence, offer)
    if tool == "probe":
        heights, said = [], []
        for item in args.get("quantities") or []:
            what = item.get("what") if isinstance(item, dict) else None
            text = item.get("text") if isinstance(item, dict) else None
            if what != "height":
                out.reasons.append(f"{shown(what, 'a value given')} is not a value a probe takes: it takes only height")
                continue
            if not isinstance(text, str) or not text.strip():
                continue
            if _squash(text) not in _squash(sentence):
                out.reasons.append(f"its height {shown(text, 'given')} is not words of the sentence: a height is copied as the sentence writes it")
                continue
            height, words, reasons = read_height(text, offer.walls[wall], sentence)
            out.reasons += reasons
            if height is not None and height not in heights:
                heights.append(height)
                said.append(words)
        if len(heights) > MOST_HEIGHTS:
            out.reasons.append(f"a probe reads at most {MOST_HEIGHTS} heights")
        if out.reasons:
            return out
        out.change = {"action": "probe", "wall": wall, "at_mm": point, **({"heights": heights} if heights else {})}
        out.line = (f"Read the point {place} of {on}: how far it moves and every ply's stress through the thickness there"
                    + (f", and the stresses at {_and_words(said)}" if said else ""))
        return out
    hung = _unit_of(str(args.get("unit") or ""), MASS_UNIT) if not FORCE_UNITS.get(unit_named(str(args.get("unit") or "")) or "") else None
    if hung is not None:  # a mass hung or set on there: its weight, down (ADR-0171 amendment 22)
        number, newtons, force_words, reasons = _weight(args.get("value"), hung, args.get("direction"), sentence)
        if reasons:
            out.reasons += reasons
            return out
    else:
        number, newtons, force_words, reasons = _measure(args.get("value"), args.get("unit"), sentence, FORCE_UNITS, "force")
        direction = args.get("direction")
        if direction not in DIRECTIONS:
            reasons.append("a force names the direction it acts along: +x, -x, +y, -y, +z or -z")
        if reasons:
            out.reasons += reasons
            return out
        sign = -1 if number < 0 else 1
        said = _direction_reasons(direction, sign, [], sentence, offer) or [
            r for r in (_sense_lost(number, direction, sentence),) if r]  # as an edge's force (ADR-0144 amendment 31)
        if said and not (_unsaid_way(said) and _way_kept(direction, sign, sentence, _standing(offer, wall=wall, at=point))):
            out.reasons += said
            return out
    direction = args.get("direction")
    k = AXES.index(direction[1])
    force = [0.0, 0.0, 0.0]
    force[k] = float(newtons) * (1 if direction[0] == "+" else -1)
    effective = ("+" if force[k] > 0 else "-") + direction[1]
    out.change = {"action": "point force", "wall": wall, "at_mm": point, "force_N": force}
    out.line = f"A force of {force_words} {_sense_words(effective, [], sentence, offer)} at the point {place} of {on}"
    return out


# An acceleration and a mass as an engineer writes them (ADR-0171 amendment 22): "9 g", "9.81 m/s^2", "32.2 ft/s²"; "0.4 kg", "400 g",
# "2 lb". In an acceleration's unit g is gravity's; in a mass's, a gram. The first unit of each table is the one the setup takes.
STANDARD_GRAVITY = Decimal("9.80665")
ACCELERATION_UNITS = {"m/s^2": Decimal(1), "g": STANDARD_GRAVITY, "ft/s^2": Decimal("0.3048"), "in/s^2": Decimal("0.0254")}
ACCELERATION_UNIT = re.compile(r"\s*(g(?:'?s)?|gees?|m\s*/\s*s\s*(?:\^?\s*2|²)|ft\s*/\s*s\s*(?:\^?\s*2|²)|in\s*/\s*s\s*(?:\^?\s*2|²))(?![a-z0-9])")
MASS_UNITS = {"kg": Decimal(1), "g": Decimal("0.001"), "lb": Decimal("0.45359237")}
MASS_UNIT = re.compile(r"\s*(kg|kilo(?:gram)?s?|g|grams?|lbm?|lbs|pounds?)(?![a-z0-9])")
MASS_TEXT = re.compile(r"^\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+))\s*(kg|kilo(?:gram)?s?|g|grams?|lbm?|lbs|pounds?)\s*$")
NORMAL_WORDS = re.compile(r"\b(?:normal\s+to|straight\s+through|through\s+(?:the|its)\s+(?:thickness|plate|panel|sheet|wall)|"
                          r"out[\s-]+of[\s-]+(?:its|the)\s+plane|perpendicular\s+to)\b")
GRAVITY_WORDS = re.compile(r"\b(?:gravity|own\s+weight|self[\s-]*weight|weighs?|weight)\b")
MOST_MASSES = 4  # masses one acceleration step fastens to its wall


def _unit_of(text: str, pattern: re.Pattern) -> str | None:
    """A unit as written, by its table's name: g's and gees are g, m/s² is m/s^2, kilograms kg, grams g, pounds lb."""
    found = pattern.fullmatch(" " + text.strip().lower()) if text else None
    if found is None:
        return None
    word = re.sub(r"\s+", "", found.group(1)).replace("²", "^2")
    if pattern is ACCELERATION_UNIT:
        return "g" if word[0] == "g" else word if "^" in word else word.replace("/s2", "/s^2")
    return "kg" if word.startswith("k") else "g" if word.startswith("g") else "lb"


def _written_with(number: Decimal, unit: str, sentence: str, pattern: re.Pattern) -> bool:
    """Whether the sentence writes the number with that unit (by its table's name) right after it."""
    text = _plain(sentence)
    for match in re.finditer(r"(?<![\w.])[-+]?(?:\d+(?:\.\d*)?|\.\d+)", text):
        if Decimal(match.group()).copy_abs() != number.copy_abs():
            continue
        after = pattern.match(text, match.end())
        if after is not None and _unit_of(after.group(1), pattern) == unit:
            return True
    return False


def _weight(value: Any, unit: str, direction: Any, sentence: str) -> tuple[Decimal | None, Decimal | None, str, list[str]]:
    """A mass a point force carries as its weight (ADR-0171 amendment 22: "hangs 2 kg at a corner"): the mass as the sentence writes it
    with its unit, times standard gravity, acting down (-z, where z is up); the number, the newtons and the line's words, or why not."""
    number, reason = _number(value, sentence, "mass")
    if reason:
        return None, None, "", [reason]
    if number <= 0 or not _written_with(number, unit, sentence, MASS_UNIT):
        return None, None, "", [f"the sentence does not write {_written(abs(number))} {unit} as a mass above 0"]
    if direction != "-z":
        return None, None, "", ["a mass hung or set on a part is its weight, which acts down: -z, where z is up"]
    newtons = number * MASS_UNITS[unit] * STANDARD_GRAVITY
    return number, newtons, f"{_written(number)} {unit}'s weight ({_number_words(newtons.quantize(Decimal('0.0001')).normalize())} N)", []


def _mass_place(args: dict[str, Any], wall: str, sentence: str, offer: Offer) -> tuple[list[float] | None, str, list[str]]:
    """Where a mass is fastened: the point `at` gives, each coordinate the sentence's, or the middle of the one edge of the wall in the
    edge group `edges` names (the middle of its free end): its point in mm and its words, or why there is none."""
    at = args.get("at")
    if isinstance(at, list) and len(at) == 3:
        mm, words, reasons = [], [], []
        for axis, value in zip(AXES, at, strict=True):
            number, word, said = coordinate(value, sentence)
            reasons += [f"{axis}: {reason}" for reason in said]
            mm.append(number)
            words.append(f"{axis} = {word}")
        return (None, "", reasons) if reasons else ([float(v) for v in mm], "the point " + ", ".join(words), [])
    edges, _, where, reasons = _edges(args.get("edges"), [wall], offer)
    if reasons:
        return None, "", reasons
    if len(edges) != 1 or edges[0].hole or edges[0].shape == "curve" or edges[0].centre_mm is None:
        return None, "", [f"a mass is fastened at a point: three values x, y and z, or the edge group of one straight edge of {wall} "
                          "whose middle it is at"]
    return [float(v) for v in edges[0].centre_mm], f"the middle of {where}", []


def _acceleration(args: dict[str, Any], walls: list[str] | None, sentence: str, quote: str, offer: Offer, out: Typed) -> Typed:
    """An acceleration of walls' own mass (ADR-0171 amendment 22, the setup's acceleration of ADR-0193 amendment 1): gravity, a crash or
    an inertia case, its size as the sentence writes it in g or m/s² and its direction one the sentence names (an axis, up or down, or
    normal to the walls, which lie across that axis; gravity and a weight act down where the sentence gives no sense). Each mass the
    sentence fastens to a wall (a sensor, a box) is a force of that mass times the acceleration, at its point. Its direction is read in
    the step's own quote, so a layup's "lay up" elsewhere in the sentence says nothing of it."""
    if walls is None:
        out.reasons.append("an acceleration names the walls whose own mass it acts on, or all of them")
        return out
    out.walls = walls
    number, reason = _number(args.get("value"), sentence, "acceleration", directed=True)
    if reason:
        out.reasons.append(reason)
        return out
    unit = _unit_of(str(args.get("unit") or ""), ACCELERATION_UNIT)
    if unit is None:
        out.reasons.append(f"{shown(args.get('unit'), 'the unit given')} is not a unit of an acceleration; an acceleration is taken in g "
                           "or m/s^2 (ft/s^2, in/s^2)")
        return out
    if not _written_with(number, unit, sentence, ACCELERATION_UNIT):
        out.reasons.append(f"the sentence does not write {_written(abs(number))} with {unit} beside it")
        return out
    direction = args.get("direction")
    if direction not in DIRECTIONS:
        out.reasons.append("an acceleration names the direction it acts along: +x, -x, +y, -y, +z or -z")
        return out
    turned = _sense_lost(number, direction, sentence)
    if turned:
        out.reasons.append(turned)
        return out
    text = _plain(quote or sentence)
    axis = direction[1]
    (up, down), weight = _senses(text), bool(GRAVITY_WORDS.search(text))
    normals = {(_axis_of(offer.walls[w].normal) or "  ")[1] for w in walls}
    across = bool(NORMAL_WORDS.search(text)) and normals == {axis}
    if not (_axis_said(axis, text) or across or (axis == "z" and (up or down or weight or bool(VERTICAL.search(text))))):
        out.reasons.append("the sentence does not say which way the acceleration acts; it acts only along a direction the sentence names "
                           "(x, y or z, up or down, or normal to the walls it acts on)")
        return out
    size = number * ACCELERATION_UNITS[unit]
    pointing = (1 if direction[0] == "+" else -1) * (-1 if number < 0 else 1)
    if axis == "z" and up != down and (pointing > 0) != up:
        out.reasons.append(f"the sentence says {'up' if up else 'down'}, and the step's acceleration points along {direction[0]}z")
        return out
    if axis == "z" and not up and not down and weight and not across and not _axis_said(axis, text) and pointing > 0:
        out.reasons.append("gravity and a weight act down: the step's acceleration points along +z")
        return out
    acceleration = [0.0, 0.0, 0.0]
    acceleration[AXES.index(axis)] = float(abs(size)) * pointing
    sense = ("+" if pointing > 0 else "-") + axis
    masses: list[tuple[Decimal, str]] = []
    for item in args.get("quantities") or []:
        what = item.get("what") if isinstance(item, dict) else None
        typed = item.get("text") if isinstance(item, dict) else None
        if what != "mass":
            out.reasons.append(f"{shown(what, 'a value given')} is not a value an acceleration takes: it takes only a mass fastened on")
            continue
        found = MASS_TEXT.match(_plain(str(typed or "")))
        if found is None:
            out.reasons.append(f"the mass {shown(typed, 'given')} is not one number with its unit (kg, g or lb)")
            continue
        kg_unit = _unit_of(found.group(2), MASS_UNIT)
        value, reason = _number(found.group(1), sentence, "mass")
        if reason or value is None or value <= 0 or not _written_with(value, kg_unit, sentence, MASS_UNIT):
            out.reasons.append(reason or f"the sentence does not write the mass {shown(typed, 'given')} as a mass above 0")
            continue
        masses.append((value, kg_unit))
    if len(masses) > 1 or (masses and len(walls) != 1):
        out.reasons.append("an acceleration step fastens one mass, on its one wall: a step for each mass")
    if out.reasons:
        return out
    loads, words = [], ""
    if masses:
        value, kg_unit = masses[0]
        point, place, reasons = _mass_place(args, walls[0], sentence, offer)
        if reasons:
            out.reasons += reasons
            return out
        kg = value * MASS_UNITS[kg_unit]
        force = [float(kg) * a for a in acceleration]
        loads.append({"wall": walls[0], "at_mm": point, "mass_kg": float(kg), "force_N": force})
        newtons = Decimal(repr(abs(float(kg) * float(abs(size)))))
        words = (f", and the {_written(value)} {kg_unit} fastened at {place} of {_walls_words(walls, sentence, offer)}, a force of "
                 f"{_number_words(newtons)} N there")
    out.change = {"action": "acceleration", "walls": list(walls), "acceleration_m_s2": acceleration, "masses": loads}
    shown_size = f"{_written(abs(number))} {unit}" + ("" if unit == "m/s^2" else f" ({_number_words(abs(size))} m/s²)")
    along = (f"normal to {_id_words(walls)} ({sense})" if across and not _axis_said(axis, text)
             else f"{'up' if up and not down else 'down'} ({sense})" if axis == "z" and (up != down or (weight and not across))
             else f"along {sense}")
    out.line = f"An acceleration of {shown_size} {along} on the own mass of {_walls_words(walls, sentence, offer)}{words}"
    return out


def _and_words(items: list[str]) -> str:
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]


def read_height(text: str, wall: Wall, sentence: str) -> tuple[dict[str, float] | None, str, list[str]]:
    """One height through a wall as a probe step copies it (ADR-0198 amendment 4), by fixed patterns (`HEIGHT_MIDDLE`, `HEIGHT_FACE`,
    `HEIGHT_SHARE`, `HEIGHT_LENGTH`): the setup's height ({"of_thickness": share} or {"mm": length}, out of side A from the middle), its
    words for the step's line, or why not. Up and down, and an axis, are the part's; a wall's side A is found along them by its normal,
    so a height along an axis is read only on a flat wall square to that axis."""
    plain = _plain(text).strip().rstrip(".")
    plain = re.sub(r"^(?:at|on|in)\s+", "", plain)

    def along(axis: str) -> tuple[int | None, list[str]]:
        if wall.normal is None:
            return None, [f"{text.strip()} is a height along {axis}, and {wall.id} is not a flat wall: give it as a share of the thickness from "
                          "side A, or a face by its side"]
        lying = wall.normal[AXES.index(axis)]
        if abs(lying) < 1 - 1e-6:
            return None, [f"{text.strip()} is a height along {axis}, and {wall.id}'s thickness does not lie along {axis}"]
        return (1 if lying > 0 else -1), []

    def toward(share: float) -> str:
        return "side A" if share > 0 else "side B"

    middle = HEIGHT_MIDDLE.match(plain)
    if middle:
        return {"of_thickness": 0.0}, f"{text.strip()} (the middle of the thickness)", []
    face = HEIGHT_FACE.match(plain)
    if face:
        word = face.group(1).replace("'s", "")
        if word in FACE_SIGN:
            sign, reasons = along("z")
            if sign is None:
                return None, "", [f"{text.strip()}: up and down are along z, and {wall.id}'s thickness does not lie along z"]
            share = 0.5 * FACE_SIGN[word] * sign
        elif word in ("outer", "inner"):
            if wall.side_a != "outer":
                return None, "", [f"{text.strip()}: the part map does not say which side of {wall.id} is its outer side"]
            share = 0.5 if word == "outer" else -0.5
        else:
            share = 0.5 if word.endswith("a") else -0.5
        return {"of_thickness": share}, f"{text.strip()} ({toward(share)}'s face)", []
    shared = HEIGHT_SHARE.match(plain)
    if shared:
        axis, sign_word, times, over = shared.groups()
        share = (float(times) if times else 1.0) / float(over) * (-1 if sign_word == "-" else 1)
        if abs(share) > 0.5 + 1e-9:
            return None, "", [f"{text.strip()} lies outside the laminate: a height is at most half the thickness from its middle"]
        sign = 1
        if axis is not None:
            sign, reasons = along(axis)
            if sign is None:
                return None, "", reasons
        share *= sign
        if share == 0:
            return {"of_thickness": 0.0}, f"{text.strip()} (the middle of the thickness)", []
        return ({"of_thickness": round(share, 9)},
                f"{text.strip()} ({_number_words(Decimal(repr(abs(share))))} of the thickness toward {toward(share)})", [])
    length = HEIGHT_LENGTH.match(plain)
    if length:
        axis, number, unit = length.groups()
        sign, reasons = along(axis)
        if sign is None:
            return None, "", reasons
        value, reason = _number(re.sub(r"\s+", "", number), sentence, "height")
        if reason:
            return None, "", [reason]
        named = unit_named(unit)
        if named not in LENGTH_UNITS:
            return None, "", [f"{text.strip()} has no unit of length"]
        mm = float(value * LENGTH_UNITS[named]) * sign
        return {"mm": mm}, f"{text.strip()} ({_number_words(Decimal(repr(abs(mm))))} mm toward {toward(mm)})" if mm else text.strip(), []
    return None, "", [f"{text.strip()} is not a height the reader reads: the mid-plane, a face (the top surface, side A's face), a share of "
                      "the thickness h such as z = +h/4, or a length such as z = 0.5 mm"]


# the statistical basis a sentence asks a material's strengths on ("B-basis allowables", "A basis"): the library's own word for it
_BASIS_ASKED = re.compile(r"(?<![\w-])([ab])[\s-]?basis\b", re.IGNORECASE)


def basis_asked(text: str) -> str | None:
    """The one strength basis the words name ("B-basis"), as the library names it; None when they name none or more than one."""
    named = {f"{letter.upper()}-basis" for letter in _BASIS_ASKED.findall(text)}
    return named.pop() if len(named) == 1 else None


def basis_dataset(material_id: str, basis: str) -> tuple[str, str] | None:
    """The library's dataset of a material whose strengths are on that basis, its id and its name: the first the library lists that
    makes a ply; None when the library holds none (ADR-0171 amendment 25)."""
    for dataset in list_datasets():
        if dataset["material_id"] == material_id and dataset.get("strength_basis") == basis and dataset.get("elastic_inputs"):
            return str(dataset["dataset_id"]), str(dataset.get("dataset") or dataset["dataset_id"])
    return None


def _basis_read(quote: str, typed: list["Typed | None"]) -> bool:
    """Whether words left unread name the strength basis a kept layup step took its dataset on ("with B-basis allowables")."""
    basis = basis_asked(quote)
    return basis is not None and any(t is not None and t.change and t.change.get("action") in ("layup", "change_material") and t.change.get("basis") == basis
                                     for t in typed)


def _lined_order(lined: list[tuple[str, Decimal | None]], written: str, walls: list[str], sentence: str,
                 offer: Offer) -> tuple[bool, str | None]:
    """Whether a layup listed one ply to a line is turned over to list it from side A, as the part does (ADR-0171 amendment 27), or why
    it cannot be said: a list from the underside is turned over when the walls' side A faces up (+z) and kept when it faces
    down, and from the top the other way. A list the same both ways needs no face; one that is not, on walls not lying flat in z or
    with no face named, is asked, not guessed."""
    if lined == lined[::-1]:
        return False, None
    at = _plain(sentence).find(_plain(written))
    said = (_plain(sentence)[max(0, at - 160):at] if at >= 0 else "") + " " + _plain(written)
    bottom, top = bool(_BOTTOM_FIRST.search(said)), bool(_TOP_FIRST.search(said))
    if bottom == top:
        return False, ("the plies are listed without the face the list starts at" if not bottom else
                      "the words say the plies are listed from the bottom and from the top") + ": say which face the first ply is on"
    ups = {(offer.walls[w].normal[2] > 0.9) if offer.walls[w].normal is not None and abs(offer.walls[w].normal[2]) > 0.9 else None
           for w in walls}
    if len(ups) != 1 or None in ups:
        return False, "the walls do not all lie flat facing up or down, so a list from the bottom or the top has no one side A"
    return bottom == ups.pop(), None


def library_ply(material: Any, sentence: str, offer: Offer, strengths: bool, out: Typed) -> tuple[dict[str, Any], str]:
    """What a step that makes plies of a library material adds to its change, and the words for it. A material that gives some strengths
    and not all (ADR-0171 amendment 17) is completed with the ones the sentence states, asked for when the sentence asks what only
    strengths answer, else laid up with none and said so. One asked on a strength basis (amendment 25) takes the library's dataset on that
    basis, named in the line; where the library holds none, the line says whose values the plies take. Nothing for a stated material."""
    if out.reasons or not isinstance(material, str) or material not in offer.materials:
        return {}, ""
    name, partly = offer.materials[material]["name"], library_partial(material)
    if partly is not None:
        missing = [role for role in MATERIAL_STRENGTHS if role not in partly[0]]
        given, why = stated_strengths(sentence, missing)
        out.reasons += why
        if why:
            return {}, ""
        if len(given) == len(missing):
            completed, words = completed_material(material, name, given)
            return {"material": STATED, "completed": completed}, words
        if strengths or STRENGTH_ASKED.search(_plain(sentence)):
            out.ask = strength_question(material, name, [role for role in missing if role not in given])
            return {}, ""
        return {}, f"the library gives it no {_listed(missing)}, so its plies get no strength ratio"
    basis = basis_asked(sentence)
    if basis is None:
        return {}, ""
    on_basis = basis_dataset(material, basis)
    if on_basis is not None:
        return {"dataset": on_basis[0], "basis": basis}, f"on its {basis} strengths ({on_basis[1]})"
    primary = str(find_dataset(material, None).get("dataset") or "primary dataset")
    return {}, f"the library holds no {basis} strengths for it, so its values are the library's {primary}"


# The plies' material kept, said without its name ("the same prepreg as now", "material unchanged"), beside a new layup.
SAME_MATERIAL = re.compile(r"\b(?:same|current|present|existing|original)\s+(?:(?:ply|plies|laminate|tape)\s+)?(?:materials?|prepregs?|tapes?|fabrics?|plies|ply|stuff)\b|"
                           r"\b(?:materials?|prepregs?)\s+(?:(?:is|are|stays?|remains?|kept?|to\s+(?:stay|be))\s+)*(?:the\s+same|unchanged|as\s+(?:before|now|is|it\s+(?:is|was))|as\b)|"
                           r"\b(?:keep|keeping|don'?t\s+change|do\s+not\s+change|without\s+changing|leave)\s+(?:the\s+|its\s+|that\s+)?(?:same\s+)?(?:materials?|prepregs?)\b")


def material_held(walls: list[str], sentence: str, offer: Offer) -> tuple[str, Decimal] | None:
    """The one library material, with its one ply thickness, that every ply of those walls has now, where the sentence keeps the plies'
    material without naming one (ADR-0237 amendment 9). None where it names a material, or the walls have several: that is asked or
    refused as before, never chosen."""
    if not SAME_MATERIAL.search(_plain(sentence)):
        return None
    if any(material_reason(ident, {i: m["name"] for i, m in offer.materials.items()}, sentence) is None for ident in offer.materials):
        return None
    regions = [r for r in offer.setup.get("regions") or [] if isinstance(r, dict) and set(r.get("walls") or []) & set(walls)]
    if set(walls) - {w for r in regions for w in r.get("walls") or []}:
        return None
    plies = {(p.get("material"), p.get("thickness_mm")) for r in regions for p in r.get("plies") or [] if isinstance(p, dict)}
    if len(plies) != 1:
        return None
    material, thickness = plies.pop()
    return (material, Decimal(repr(thickness))) if material in offer.materials and isinstance(thickness, (int, float)) else None


def _turned(args: dict[str, Any], walls: list[str], sentence: str, offer: Offer, out: Typed) -> Typed | None:
    """The layup a wall has with some of its plies turned ("make the 90 degree plies 45"): worked out from its own plies, each with the material, the thickness and the
    strengths it has, so no model writes the stack out. None where the step's words are no such change (ADR-0237 amendment 9)."""
    written = args.get("layup")
    if not isinstance(written, str) or _squash(written) not in _squash(sentence):
        return None
    held = [part_stack.region_of(offer.setup, w) for w in walls]
    found = turned_plies(written, [float(p.get("angle_degrees") or 0) for p in held[0]], planner._CHANGE.get() or "") if held and held[0] else None
    if found is None:
        if (held and held[0] and args.get("material") in (None, "") and re.search(r"\d", written) and material_held(walls, sentence, offer) is None
                and read_layup(written) is None and worded_layup(written) is None and counted_layup(written, False)[0] is None and plies_by_line(written) is None):
            out.ask = TURNED_ASKED  # some change of the plies the wall has, in words not read: asked, as no material is missing
            return out
        return None
    if isinstance(found, str):
        out.ask = found
        return out
    regions = [r for r in offer.setup["regions"] if set(r.get("walls") or []) & set(walls)]
    kinds = {json.dumps({k: v for k, v in p.items() if k not in ("angle_degrees", "thickness_mm")}, sort_keys=True) for plies in held for p in plies}
    if any(plies != held[0] for plies in held) or len(kinds) != 1:
        out.ask = "Those walls' plies are not all alike. What is the new layup, listed from side A, and which walls is it for?"
        return out
    base = json.loads(next(iter(kinds)))
    named = args.get("material")
    if named not in (None, "", base["material"]) or args.get("value") is not None:
        return None  # more than the angles changes: a layup of its own, or a change of material beside it
    sizes = [float(p["thickness_mm"]) for p in held[0]]
    owned = {str(m.get("id")): str(m.get("name")) for m in offer.setup.get("materials") or [] if isinstance(m, dict)}
    out.change = {"action": "layup", "material": STATED if base["material"] in owned else base["material"], "thickness_mm": sizes[0], "angles": found,
                  "regions": [{"walls": [w for w in r["walls"] if w in walls], "zero_degrees": list(r["zero_degrees"])} for r in regions],
                  **({"thicknesses_mm": sizes} if len(set(sizes)) > 1 else {}), **({"dataset": base["dataset"]} if base.get("dataset") is not None else {})}
    out.walls = list(walls)
    name = owned.get(base["material"]) or (offer.materials.get(base["material"]) or {}).get("name") or base["material"]
    was, now = (part_stack.stack_words([{"angle_degrees": a} for a in angles]) for angles in ([p["angle_degrees"] for p in held[0]], found))
    count = sum(a != float(p["angle_degrees"]) for a, p in zip(found, held[0], strict=True))
    thick = f"{_number_words(Decimal(repr(sizes[0])))} mm" if len(set(sizes)) == 1 else "the thickness each has"
    out.said = {"layup": written, "thickness": thick, "own": True, "turned": True}
    out.line = f"Turn {count} of the {len(found)} plies of {_walls_words(walls, sentence, offer)}: {was} becomes {now} from side A, {name} plies of {thick} kept"
    return out


def _layup(args: dict[str, Any], walls: list[str], sentence: str, offer: Offer, out: Typed, stated: dict[str, Any] | None = None,
           strengths: bool = False) -> Typed:
    turned = _turned(args, walls, sentence, offer, out)
    if turned is not None:
        return turned
    material = args.get("material")
    own_name = None
    kept = material_held(walls, sentence, offer) if material != STATED else None
    if kept is not None and material in (None, "", kept[0]):  # "the same material as now": the walls' own, with their own ply
        material, reason = kept[0], None
    elif material == STATED:  # the ply material the sentence states (ADR-0171 amendment 4): a material step before, or the setup's own
        owned = [m for m in offer.setup.get("materials") or [] if isinstance(m, dict)]
        if stated is not None:
            own_name = stated["name"]
        elif len(owned) == 1:
            own_name = str(owned[0].get("name"))
        else:
            out.reasons.append("a layup of the stated material comes after the material step that states it" if not owned else
                               "the setup states more than one material of its own, so the stated material is not one: state its "
                               "constants again in a material step")
        reason = None
    else:
        reason = _ply_material_reason(str(material), offer, sentence) if material else \
            "a layup names its material, by id from those listed, or stated for the material the sentence states by its constants"
    if reason:
        out.reasons.append(reason)
    written = args.get("layup")
    angles, counted, woven, lined, worded = None, None, False, None, False
    if not isinstance(written, str) or not written.strip():
        out.reasons.append("a layup step copies the layup as the sentence writes it")
    elif _squash(written) not in _squash(sentence):
        out.reasons.append("its layup is not written in the sentence")
    else:
        angles = read_layup(written)
        woven = isinstance(material, str) and woven_material(material)
        counted, why = (None, "") if angles is not None else counted_layup(written, woven)
        lined = plies_by_line(written) if angles is None and counted is None else None
        if angles is None and counted is not None:
            angles = counted
        elif lined is not None:  # one ply to a line by its fibre axis, its own thickness beside it (ADR-0171 amendment 27)
            turned, why = _lined_order(lined, written, walls, sentence, offer)
            if why:
                out.reasons.append(why)
            else:
                lined = lined[::-1] if turned else lined
                angles = [0.0 if axis == "x" else 90.0 for axis, _ in lined]
        elif angles is None and not why and worded_layup(written) is not None and not cut_short(written, sentence):
            angles, worded = worded_layup(written), True  # told ply by ply in words that have one meaning (ADR-0237 amendment 9)
        elif angles is None and not why and "[" not in written and re.search(r"\d", written):
            out.ask = ("I can't tell every ply's angle from those words. What is the layup, listed from side A, written like [45/-45/0/90]s "
                       "or as counted plies, such as two plies at 45, then four at 0?")
        elif angles is None:
            out.reasons.append(why or f"{shown(written, 'its layup')} is not a layup the reader reads: plies between brackets, such as "
                               f"[45/-45/0/90]s, or a count of plies at one angle, such as 10 plies at 0, at most {MOST_PLIES}")
    thickness, words = None, ""
    total = _total_thickness(args.get("quantities"), sentence, out)
    each = [t for _, t in lined] if lined is not None and lined[0][1] is not None else None
    if each is not None and angles is not None:  # every ply's own thickness, as its line gives it; a total given beside must be theirs
        if total is not None and abs(total[0] - sum(each)) > Decimal("1e-6") * max(total[0], Decimal(1)):
            out.reasons.append(f"the plies' own thicknesses add up to {_number_words(sum(each))} mm, not the total given")
        elif args.get("value") is not None:
            out.reasons.append("each ply's thickness is on its own line: give no other ply thickness")
        else:
            thickness = each[0]
            words = f"{' / '.join(_number_words(t) for t in each)} mm, ply by ply"
    elif total is not None and args.get("value") is not None:
        out.reasons.append("a layup gives its ply thickness or its total thickness, not both")
    elif total is not None:
        if angles is not None:
            total_mm, total_words = total
            thickness = total_mm / len(angles)
            words = f"{_number_words(thickness)} mm ({total_words} in total over {len(angles)} plies)"
    elif args.get("value") is not None:
        _, thickness, words, reasons = _measure(args.get("value"), args.get("unit"), sentence, THICKNESS_UNITS, "ply thickness")
        out.reasons += reasons
        if thickness is not None and thickness <= 0:
            out.reasons.append("a ply is thicker than 0 mm")
    elif material == STATED:
        out.reasons.append("the sentence gives no ply thickness for the stated material, which has none of its own: it is set only as "
                           "the sentence writes it, a ply's thickness or the layup's total")
    elif material in offer.materials:
        ply = offer.materials[material]["ply_mm"]
        same = {p.get("thickness_mm") for w in walls for p in part_stack.region_of(offer.setup, w)} if part_stack.keeps_thickness(sentence) else set()
        if kept is None and len(same) == 1 and isinstance(size := next(iter(same)), (int, float)):  # another material at the plies' own thickness, kept as the words say
            thickness, words = Decimal(repr(size)), f"{_written(Decimal(repr(size)))} mm (the plies' own, kept)"
        elif kept is not None and material == kept[0]:
            thickness, words = kept[1], f"{_written(kept[1])} mm (the plies' own, kept)"
        elif ply is None:
            out.reasons.append(f"the sentence gives no ply thickness, and the library states none for {offer.materials[material]['name']}: "
                               "it is set only as the sentence writes it, as 0.125 mm plies")
        else:
            thickness, words = Decimal(repr(ply)), f"{_written(Decimal(repr(ply)))} mm (the library's ply)"
    if lined is not None and angles is not None:  # fibres along x or y: 0 degrees along the part's x, whatever else is named
        regions, zero_words = [{"walls": list(walls), "zero_degrees": offer.directions["x"]["vector"]}], "0 degrees along x, 90 along y"
    else:
        regions, zero_words, reasons = _zero(args.get("zero_degrees"), walls, sentence, offer)
        out.reasons += reasons
    more, strength_words = library_ply(material, sentence, offer, strengths, out)
    if out.ask is not None:
        return out
    if out.reasons:
        return out
    out.change = {"action": "layup", "material": material, "thickness_mm": float(thickness), "angles": angles, "regions": regions}
    out.said = {"layup": written, "thickness": words, "own": each is not None or total is not None or args.get("value") is not None}
    if each is not None:
        out.change["thicknesses_mm"] = [float(t) for t in each]
    out.change.update(more)
    name = f"the stated material, {own_name}," if material == STATED else offer.materials[material]["name"]
    if "basis" in more:
        name, strength_words = f"{name} {strength_words}", ""
    if counted is not None:  # a count the sentence writes in words is not repeated after the name (ADR-0171 amendment 14)
        angle = _written(Decimal(repr(angles[0])))
        warp = f" (a woven ply, its warp at {angle} degrees)" if woven else ""
        out.line = (f"Lay up {_walls_words(walls, sentence, offer)} with {name}: {len(angles)} plies of {words}, each at {angle} "
                    f"degrees{warp}, from side A, {zero_words}" + (f"; {strength_words}" if strength_words else ""))
    elif lined is not None:  # the list as the page lists a part's plies, from side A, each ply's fibres in words (ADR-0171 amendment 27)
        stack = "/".join(_written(Decimal(repr(a))) for a in angles)
        out.line = (f"Lay up {_walls_words(walls, sentence, offer)} with {name} [{stack}] from side A, read ply by ply from the list's fibre "
                    f"axes: {len(angles)} plies of {words}, {zero_words}" + (f"; {strength_words}" if strength_words else ""))
    else:
        told = f"[{'/'.join(_written(Decimal(repr(a))) for a in angles)}]" if worded else written.strip()  # words, in the code they were read as
        out.line = (f"Lay up {_walls_words(walls, sentence, offer)} with {name} {told}: {len(angles)} plies of {words} from "
                    f"side A, {zero_words}" + (f"; {strength_words}" if strength_words else ""))
    return out


def _copied(raw: Any, sentence: str, whats: tuple[str, ...], step: str) -> tuple[dict[str, str], list[str]]:
    """A step's values as it copies them, by what each is: each one it takes, given once, in words of the sentence."""
    given: dict[str, str] = {}
    reasons: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        what = item.get("what") if isinstance(item, dict) else None
        text = item.get("text") if isinstance(item, dict) else None
        if what not in whats:
            reasons.append(f"{shown(what, 'a value given')} is not a value {step} takes; {'they are ' + ', '.join(whats) if len(whats) > 1 else 'it takes ' + whats[0]}")
        elif not isinstance(text, str) or not text.strip():
            continue  # nothing copied: as if not given
        elif what in given:
            reasons.append(f"it gives {MATERIAL_WORDS[what]} twice")
        elif _squash(text) not in _squash(sentence):
            reasons.append(f"its copy of {MATERIAL_WORDS[what]} is not words of the sentence: a value is copied as the sentence writes it")
        else:
            given[what] = text.strip()
    return given, reasons


_VALUE = re.compile(r"\s*(?:=|:|is|of|equal\s+to|equals)?\s*([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?)")


MATERIAL_MODULI = ("E1", "E2", "G12", "G13", "G23")
_LIST_GAP = re.compile(r"\s*(?:[,;]\s*(?:and\s+)?|and\s+)")  # between two values of a list: ", ", "; ", ", and ", " and "


# a constant written equal to another before its value ("E2 = E3 = 9 GPa", "nu12 = nu13 = 0.3"): the value is both's (ADR-0171
# amendment 26); the labels between are passed over to the value
_CHAIN_EQUALS = re.compile(r"\s*=\s*")
_CHAIN_LABEL = re.compile(r"(?:e|g|nu|ν)\s*_?\s*[{(]?\s*(?:\d{1,2}|lt|tt)\s*[})]?(?![a-z0-9])")


def _past_chain(plain: str, end: int) -> int:
    """Where the value of a label ending at `end` starts to be read: past every "= E3" that another "=" follows."""
    while (eq := _CHAIN_EQUALS.match(plain, end)) and (other := _CHAIN_LABEL.match(plain, eq.end())) \
            and _CHAIN_EQUALS.match(plain, other.end()) and "=" in plain[other.end():other.end() + 3]:
        end = other.end()
    return end


def _run_unit(plain: str, end: int, kind: tuple[str, ...]) -> str:
    """The stress unit a value of a material, its number ending at `end`, is written in: the one right after it, else the one after the
    last value of the list it starts, each value of that list a label of the same kind (`kind`: the strengths, or the moduli) and a
    number with no unit; "" when there is none."""
    while True:
        own = UNIT_AFTER.match(plain, end)
        if own and unit_named(own.group(1)) in STRESS_UNITS:
            return unit_named(own.group(1))
        gap = _LIST_GAP.match(plain, end)
        label = next((m for m in (MATERIAL_SAID[w].match(plain, gap.end()) for w in kind) if m), None) if gap else None
        value = _VALUE.match(plain, label.end()) if label else None
        if value is None:
            return ""
        end = value.end()


def _list_unit(what: str, number: Decimal, sentence: str) -> str:
    """The unit the sentence gives a strength or a modulus copied with none (ADR-0171 amendment 13): a list of values of one kind may
    write one unit after its last value, as engineers do ("Xt 2100, Xc 1300, Yt 60, Yc 210, S 90 MPa"), and every value of that list is
    in it. "" when the sentence writes that label and number in no such list, or in two places with different units."""
    kind = MATERIAL_STRENGTHS if what in MATERIAL_STRENGTHS else MATERIAL_MODULI if what in MATERIAL_MODULI else ()
    if not kind:
        return ""
    plain = _plain(sentence)
    units = {_run_unit(plain, value.end(), kind) for label in MATERIAL_SAID[what].finditer(plain)
             if (value := _VALUE.match(plain, _past_chain(plain, label.end()))) is not None and Decimal(value.group(1)) == number}
    return units.pop() if len(units) == 1 else ""


# A constant written value first ("310 ksi fibre tension", "44 GPa for the longitudinal modulus", "68 MPa (S)"): what may stand between
_VALUE_THEN = re.compile(r"\s*[(,]?\s*(?:(?:for|as|in|of|is)\s+)?(?:(?:the|its|a|an)\s+)?(?:ply'?s?\s+)?")
_STRESS_NUMBER = re.compile(r"(?<![\w./\[-])([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[-+]?\d+)?)(?![\w./]*\])")
_SENTENCE_END = re.compile(r"[.;](?=\s|$)")
# the unit of every value of a list said once, in its heading ("Strengths in MPa:", "moduli (GPa)") or after it (", all in MPa")
_UNIT_SAID = re.compile(r"(?:\bin\s+|[(\[]\s*(?:all\s+)?(?:in\s+)?)([a-z]+(?:\s*/\s*[a-z]+(?:\s*\^?\s*2|²)?)?)(?![a-z0-9])")


def _stress_unit(plain: str, end: int) -> tuple[str, int]:
    """The stress unit right after a number that ends at `end`, and where it ends; ("", end) for none."""
    after = UNIT_AFTER.match(plain, end)
    named = unit_named(after.group(1)) if after else None
    return (named, after.end()) if named in STRESS_UNITS else ("", end)


_NAME_AGAIN = re.compile(r"\s*[(\[,]\s*")  # "longitudinal tensile strength (Xt) 2050 MPa", "Xt (fibre tension) = 2050 MPa"
_BY_SLASH = re.compile(r"\s*(?:=|:|is|are|of)?\s*(\d+(?:\.\d*)?|\.\d+)\s*/\s*(\d+(?:\.\d*)?|\.\d+)(?!\s*/)")  # "Xt/Xc = 2050/1320 MPa"


def _past_name(plain: str, what: str, end: int) -> int:
    """Where a constant's name ends when it is said twice over, by its words and its symbol."""
    while (gap := _NAME_AGAIN.match(plain, end)) and (again := MATERIAL_SAID[what].match(plain, gap.end())):
        end = again.end() + (1 if plain[again.end():again.end() + 1] in (")", "]") else 0)
    return end


class Written(NamedTuple):
    """One constant of a ply as plain text writes it: which it is, its number, its stress unit ("" for none) and where it stands."""

    what: str
    number: Decimal
    unit: str
    start: int
    end: int


@lru_cache(maxsize=256)
def _constants_written(plain: str) -> tuple[Written, ...]:
    """Every constant of a ply plain text writes, its name and its number side by side in either order: read from the left, each name and
    each number taken once, so in "310 ksi fibre tension 190 ksi fibre compression" the 190 is the compression's (ADR-0171 amendment 33).
    Two names and two numbers either side of a slash are read in order."""
    names = sorted((m.start(), -m.end(), what) for what, said in MATERIAL_SAID.items() if what != "density" for m in said.finditer(plain))
    numbers = [(m.start(1), m.end(1), Decimal(m.group(1))) for m in _STRESS_NUMBER.finditer(plain)]
    found: list[Written] = []
    taken = 0  # where the last one read ends
    for n, (start, minus_end, what) in enumerate(names):
        if start < taken:
            continue
        end = _past_name(plain, what, -minus_end)
        slash = re.match(r"\s*/\s*", plain[end:])
        other = next(((s, -e, w) for s, e, w in names[n + 1:] if slash and s == end + slash.end() and w != what), None)
        both = _BY_SLASH.match(plain, _past_name(plain, other[2], other[1])) if other else None
        if both:
            unit, taken = _stress_unit(plain, both.end())
            found += [Written(what, Decimal(both.group(1)), unit, start, taken), Written(other[2], Decimal(both.group(2)), unit, start, taken)]
            continue
        before = None
        for at, stops, number in numbers:
            if taken <= at < start:
                unit, stops = _stress_unit(plain, stops)
                if _VALUE_THEN.fullmatch(plain, stops, start):
                    before = Written(what, number, unit, at, end)
        after = _VALUE.match(plain, _past_chain(plain, end))
        if before is not None and not (after and re.match(r"\s*[=:]", plain[end:])):
            found.append(before)
            taken = end
        elif after is not None:
            unit, taken = _stress_unit(plain, after.end())
            found.append(Written(what, Decimal(after.group(1)), unit, start, taken))
    return tuple(sorted((*found, *_split_written(plain, found)), key=lambda one: one.start))


# A name split between the words before its value and the words after it (ADR-0171 amendment 35): "tensile strength 2000 MPa along the
# fibres and 50 MPa across them", "fibre strength: 335 ksi in tension, 205 ksi in compression". The way and the side a strength is said by:
_BY_WAY = {"t": r"(?:tension|tensile)", "c": r"(?:compression|compressive)"}
_BY_SIDE = {"1": r"(?:(?:along|parallel\s+to|with)\s+(?:the\s+)?(?:fib\w*(?:\s+direction)?|them|it)|in\s+the\s+fib\w*(?:\s+direction)?|along"
              r"|longitudinal(?:ly)?|axial(?:ly)?|lengthwise|fib(?:re|er)s?(?:[\s-]+direction)?)",
         "2": r"(?:(?:across|perpendicular\s+to|transverse\s+to|normal\s+to)\s+(?:the\s+)?(?:fib\w*(?:\s+direction)?|them|it)"
              r"|cross[\s-]+fib(?:re|er)|transverse(?:ly)?(?:\s+direction)?|crosswise|across|matrix)"}
_HALVES = re.compile("|".join([*(rf"(?P<w{k}>\b{said}\b)" for k, said in _BY_WAY.items()), *(rf"(?P<s{k}>\b{said}\b)" for k, said in reversed(_BY_SIDE.items()))]))
# what may stand between a value and the half of its name: anything else ends the run
_BETWEEN = re.compile(r"(?:[\s,:=()\[\]–-]|;|\b(?:is|are|of|and|in|for|at|but|only|with|while|when|its?|the|to|under|strengths?|allowables?|values?|loading|direction"
                      r"|modul\w*|young'?s|elastic|stiffness|ksi|psi|msi|mpa|gpa|loaded)\b)*")
# the same between a toughness and the half of its name, with the words a toughness is said by
_BETWEEN_ENERGIES = re.compile(_BETWEEN.pattern.replace(r"strengths?|", r"strengths?|fracture|energ(?:y|ies)|toughness(?:es)?|kj/m\^?2|j/m\^?2|n/mm|lbf/in|", 1))
_STRENGTH_SAID = re.compile(r"\bstrengths?\b|\ballowables?\b")
_MODULUS_ALONE = re.compile(r"(?<!shear )\b(?:young'?s\s+|elastic\s+)?modul(?:us|i|uses)\b|(?<!shear )\bstiffness\b")
_NO_STRENGTH = re.compile(r"\benerg\w*|\btoughness\w*|\bstrains?\b")


def _split_written(plain: str, found: list[Written]) -> list[Written]:
    """The strengths and moduli whose name is split about their values: one half said once ("tensile strength", "along the fibres"), then
    each value beside its other half, all in one order. Nothing is read across another number, another constant or a word that is none of
    these, and nothing a full name has read already."""
    out: list[Written] = []
    begins = 0
    for ended in [m.end() for m in _SENTENCE_END.finditer(plain) if plain[m.start()] == "."] + [len(plain)]:
        lo, hi, begins = begins, ended, ended
        here = plain[lo:hi]
        for kind, heading in (("strength", _STRENGTH_SAID.search(here)), ("modulus", _MODULUS_ALONE.search(here))):
            if not heading:
                continue
            energies = next((m.start() + lo for m in _NO_STRENGTH.finditer(here) if m.start() > heading.start()), hi)
            # tokens: (start, end, "n" with its number and unit | "w" or "s" with its half | "f" a constant read whole, both halves of its name)
            tokens: list[tuple[int, int, str, Any]] = []
            read = [one for one in (*found, *out) if one.start < energies and one.end > lo]
            tokens += [(one.start, one.end, "f", one.what) for one in read]
            for m in _HALVES.finditer(plain, lo, energies):
                if not any(one.start <= m.start() < one.end for one in read):
                    half = str(m.lastgroup)
                    tokens.append((m.start(), m.end(), half[0], half[1]))
            for m in _STRESS_NUMBER.finditer(plain, lo, energies):
                if not any(one.start <= m.start(1) < one.end for one in read):
                    unit, end = _stress_unit(plain, m.end(1))
                    tokens.append((m.start(1), end, "n", (Decimal(m.group(1)), unit)))
            tokens.sort(key=lambda one: one[0])
            out += _split_runs(plain, tokens, kind, heading.start() + lo)
    return [one for one in out if not any(one.what == other.what for other in found)]


_SPLIT_NAMED = ("E1", "E2", "F1t", "F1c", "F2t", "F2c")


def _split_name(one: Written, sentence: str) -> bool:
    """Whether a constant is read by a name split about its value: the words it stands in do not hold its whole name."""
    return MATERIAL_SAID[one.what].search(_plain(sentence)[one.start:one.end]) is None


def _split_runs(plain: str, tokens: list[tuple[int, int, str, Any]], kind: str, said_at: int, between: re.Pattern = _BETWEEN) -> list[Written]:
    """The runs of `_split_written`: a half that heads values, and the values each beside the other half."""
    def joined(a: tuple, b: tuple) -> bool:
        return a[1] <= b[0] and between.fullmatch(plain, a[1], b[0]) is not None

    out: list[Written] = []
    head: dict[str, str] = {}  # the halves said last that head what follows: a way, a side or, after a whole name, either
    n = 0
    while n < len(tokens):
        start, end, what, value = tokens[n]
        if what == "f":
            head = {"s": value[1], "w": value[2]} if value in ("F1t", "F1c", "F2t", "F2c") else {}
            n += 1
            continue
        pair = tokens[n:n + 2]
        if len(pair) == 2 and joined(*pair) and {pair[0][2], pair[1][2]} in ({"n", "s"}, {"n", "w"}):
            (number, unit), half = next(t[3] for t in pair if t[2] == "n"), next(t for t in pair if t[2] != "n")
            other = "w" if half[2] == "s" else "s"
            before = tokens[n - 1] if n else None
            follows = before is not None and joined(before, pair[0])
            if kind == "modulus" and half[2] == "s" and start > said_at and (follows or before is None or before[1] <= said_at):
                out.append(Written(f"E{half[3]}", number, unit, pair[0][0], pair[1][1]))
                n += 2
                continue
            # a value first and its half after it, or the half first: "fibre 335 ksi tension", "fibre tension 335 ksi"
            if kind == "strength" and follows and other in head:
                side, way = (half[3], head["w"]) if other == "w" else (head["s"], half[3])
                out.append(Written(f"F{side}{way}", number, unit, pair[0][0], pair[1][1]))
                n += 2
                continue
        head = {what: value} if what in ("w", "s") else {}
        n += 1
    seen = [one.what for one in out]
    return [one for one in out if seen.count(one.what) == 1]


def _said_unit(what: str, number: Decimal, sentence: str) -> str:
    """The stress unit the sentence says once for the list a constant stands in, in the same sentence: in its heading before it
    ("Strengths in MPa: Xt 1150, ..."), or after it ("..., S 68, all in MPa"). "" for none, or where two are said."""
    plain = _plain(sentence)
    units: set[str] = set()
    for one in _constants_written(plain):
        if one.what != what or one.number != number or one.unit:
            continue
        said = _unit_of_list(plain, one.start, one.end, lambda text: unit_named(text) if unit_named(text) in STRESS_UNITS else None,
                             _STRENGTH_SAID if what in MATERIAL_STRENGTHS else _MODULUS_ALONE)
        units |= {said} if said else set()
    return units.pop() if len(units) == 1 else ""


def _unit_of_list(plain: str, start: int, end: int, named: Callable[[str], str | None], about: re.Pattern) -> str | None:
    """The unit said once for a list in the sentence that holds what stands from `start` to `end`: the last one said before it, else the
    first after it, else the one in the list's own heading, which says what it is `about` ("Strengths (MPa): fibre ...; matrix ...")."""
    begins = last_end(_SENTENCE_END, plain, start)
    ends = next((m.start() for m in _SENTENCE_END.finditer(plain, end)), len(plain))
    heading = [u for m in _UNIT_SAID.finditer(plain, begins, start) if (u := named(m.group(1)))]
    after = [u for m in _UNIT_SAID.finditer(plain, end, ends) if (u := named(m.group(1)))]
    if heading or after:
        return heading[-1] if heading else after[0]
    whole = max((m.end() for m in _SENTENCE_END.finditer(plain, 0, start) if plain[m.start()] == "."), default=0)
    colon = plain.find(":", whole, start)
    over = [u for m in _UNIT_SAID.finditer(plain, whole, colon) if (u := named(m.group(1)))] if colon >= 0 and about.search(plain, whole, colon) else []
    return over[0] if len(over) == 1 else None


def _labelled(what: str, text: str, sentence: str = "") -> tuple[Decimal | None, str, str]:
    """One value of a material as copied: the label that says what it is, then its number and unit, nothing after, or the value and then
    its label (ADR-0171 amendment 33); the number, the unit as written ("" for none) and why not ("" when it is one). A strength or a
    modulus copied with no unit takes the one the sentence writes after the last value of its list (`_list_unit`) or says once for the
    list (`_said_unit`). A copy that pairs a name with a number the sentence gives another name is not taken."""
    plain = _plain(text)
    label = MATERIAL_SAID[what].search(plain)
    if label is None or what in _SPLIT_NAMED:  # half of its name said once for a list: read where the whole sentence writes it (amendment 35)
        whole = [one for one in _constants_written(_plain(sentence)) if one.what == what] if sentence else []
        if len(whole) == 1 and what in _SPLIT_NAMED and _split_name(whole[0], sentence) and whole[0].number in numbers_written(plain):
            return whole[0].number, whole[0].unit or _said_unit(what, whole[0].number, sentence), ""
    if label is None:
        return None, "", (f"its copy of {MATERIAL_WORDS[what]} has no label that says it is {MATERIAL_WORDS[what]}: a constant is copied "
                          "with its label, as the sentence writes it")
    if what != "density":  # its name and its number side by side, in either order, as the whole sentence pairs them
        written = _constants_written(plain)
        own = [one for one in written if one.what == what]
        in_sentence = {one.number for one in _constants_written(_plain(sentence)) if one.what == what} if sentence else set()
        if len(own) == 1 and in_sentence and own[0].number not in in_sentence:
            return None, "", (f"its copy of {MATERIAL_WORDS[what]} takes {_written(own[0].number)}, which the sentence writes for another "
                              "constant: copy the value with the name that is its own")
        # value first, by a slash, or named twice over: nothing else may stand in the copy
        if len(own) == 1 and all(one.start == own[0].start for one in written) and len(numbers_written(
                "".join(" " if own[0].start <= k < own[0].end else c for k, c in enumerate(plain)))) == 0 \
                and (len(written) > 1 or _VALUE.match(plain, _past_chain(plain, label.end())) is None):
            return own[0].number, own[0].unit or (_said_unit(what, own[0].number, sentence) if sentence and what != "nu12" else ""), ""
    value = _VALUE.match(plain, _past_chain(plain, label.end()))
    if value is None:
        return None, "", f"its copy of {MATERIAL_WORDS[what]} gives no number right beside its label"
    number, end, unit = Decimal(value.group(1)), value.end(), ""
    if what == "density":
        named = DENSITY_UNIT.match(plain, end)
        if named:
            unit = re.sub(r"\s+", "", named.group(1)).replace("³", "^3").replace("lbm", "lb")
            unit = {"kg/m3": "kg/m^3", "g/cm3": "g/cm^3", "g/cc": "g/cm^3", "lb/in3": "lb/in^3"}.get(unit, unit)
            end = named.end()
    elif what != "nu12":
        after = UNIT_AFTER.match(plain, end)
        if after and unit_named(after.group(1)) in STRESS_UNITS:
            unit, end = unit_named(after.group(1)), after.end()
    if numbers_written(plain[end:]):
        return None, "", f"its copy of {MATERIAL_WORDS[what]} holds more than one value: copy one label and its value"
    if not unit and sentence:
        unit = _list_unit(what, number, sentence) or ("" if what in ("density", "nu12") else _said_unit(what, number, sentence))
    return number, unit, ""


def _material(args: dict[str, Any], sentence: str, out: Typed) -> Typed:
    """A ply material the sentence states by its constants (ADR-0171 amendment 4): E1, E2, G12 and nu12, G13 and G23 when written
    (ADR-0168 amendment 3: each one not written is the solve's rule, and the line says which), the five strengths or none, and a
    density, each copied with the label that says what it is and converted by the server's tables (MPa, kg/m^3); its name as written.
    A value the sentence does not write is not taken, and nothing is guessed: with no strengths its walls get no strength ratio."""
    given, reasons = _copied(args.get("quantities"), sentence, MATERIAL_QUANTITIES, "a material step")
    out.reasons += reasons
    missing = [MATERIAL_WORDS[what] for what in MATERIAL_NEEDS if what not in given]
    if missing:
        out.reasons.append(f"a ply material stated by its constants gives E1, E2, G12 and nu12 as the sentence writes them, and the step "
                           f"gives no {_listed(missing)}")
    strengths = [what for what in MATERIAL_STRENGTHS if what in given]
    if strengths and len(strengths) < len(MATERIAL_STRENGTHS):
        out.reasons.append(f"strengths are taken all five (F1t, F1c, F2t, F2c and F6) or none, and the step gives {_listed(strengths)}")
    if out.reasons:
        return out
    material: dict[str, Any] = {"name": given.get("name") or "the stated ply material"}
    words = []
    shear = [what for what in MATERIAL_SHEAR if what in given]
    for what in (*MATERIAL_NEEDS, *shear, *strengths, *(["density"] if "density" in given else [])):
        number, unit, reason = _labelled(what, given[what], sentence)
        if reason:
            out.reasons.append(reason)
            continue
        if what == "nu12":
            if unit:
                out.reasons.append("nu12 has no unit")
                continue
            material["nu12"] = float(number)
            words.append(f"nu12 = {_written(number)}")
            continue
        table = DENSITY_UNITS if what == "density" else STRESS_UNITS
        if unit not in table:
            out.reasons.append(f"{MATERIAL_WORDS[what]} is taken only with the unit the sentence writes beside it ({', '.join(table)})")
            continue
        value = number * table[unit]
        first = "kg/m^3" if what == "density" else "MPa"
        words.append(f"{what if what != 'density' else 'density'} = {_written(number)} {unit}" +
                     ("" if unit == first else f" ({_number_words(value)} {first})"))
        if what == "density":
            material["density_kg_m3"] = float(value)
        elif what in MATERIAL_STRENGTHS:
            material.setdefault("strengths_MPa", {})[what] = float(value)
        else:
            material[f"{what}_MPa"] = float(value)
    if out.reasons:
        return out
    out.change = {"action": "material", "material": material}
    strength_words = "" if strengths else "; no strengths, so its plies get no strength ratio"
    rule = ["E3 = E2", *(["G13 = G12"] if "G13" not in shear else []), *(["G23 = E2 / 3"] if "G23" not in shear else [])]
    out.line = (f"The ply material the sentence states, {material['name']}: {', '.join(words)}{strength_words}. Taken as written, not "
                f"checked against a library; through the thickness the solve takes {', '.join(rule)} and nu13 = nu23 = 0")
    return out


def _strengths_alone(args: dict[str, Any]) -> bool:
    """Whether a material step copies strengths and nothing else: no ply material by its constants, which needs E1, E2, G12 and nu12."""
    raw = args.get("quantities")
    names = [q.get("what") for q in raw if isinstance(q, dict) and isinstance(q.get("text"), str) and q["text"].strip()] if isinstance(raw, list) else []
    return bool(names) and all(name in MATERIAL_STRENGTHS for name in names)


def material_question(sentence: str, offer: Offer) -> str | None:
    """The question asked back, once, in the server's words, when the sentence states a ply material by some of the four constants a
    solve needs (E1, E2, G12 and nu12) and not all (ADR-0171 amendment 5): every one missing in one question, with the layup and its
    thickness when the sentence writes neither, and what was read named in it. None when the sentence states none or all four, when
    the setup already holds a material of its own (the sentence may be changing it), or when it speaks of an adhesive, whose shear
    modulus is not a ply's."""
    plain = _plain(sentence)
    if NOT_A_PLY.search(plain) or any(isinstance(m, dict) for m in offer.setup.get("materials") or []):
        return None
    beside = {one.what for one in _constants_written(plain)}
    stated = [what for what in MATERIAL_NEEDS if what in beside
              or any(VALUE_AFTER.match(plain, _past_chain(plain, found.end())) for found in MATERIAL_LABELS[what].finditer(plain))]
    if not stated or len(stated) == len(MATERIAL_NEEDS):
        return None
    asks = [f"its {_listed([MATERIAL_WORDS[what] for what in MATERIAL_NEEDS if what not in stated])}"]
    if not LAYUP_BRACKET.search(plain) and not DESIGN_WORDS.search(plain):
        asks.append("the layup it is laid up in")
    if not (LENGTH_WRITTEN.search(plain) and TOTAL_WORDS.search(plain)):
        asks.append("its ply thickness (or the layup's total thickness)")
    asked = asks[0] if len(asks) == 1 else f"{', '.join(asks[:-1])}, and {asks[-1]}"
    return f"The sentence gives the ply material's {_listed(stated)}, and a solve needs all four of E1, E2, G12 and nu12: what are {asked}?"


def _total_thickness(raw: Any, sentence: str, out: Typed) -> tuple[Decimal, str] | None:
    """A layup's total thickness as the sentence writes it ("0.086 in thick in total"), in mm and its words; None when not given."""
    if not raw:
        return None
    given, reasons = _copied(raw, sentence, ("total_thickness",), "a layup step")
    out.reasons += reasons
    copied = given.get("total_thickness")
    if copied is None:
        return None
    plain = _plain(copied)
    measured = _measures(plain, LENGTH_UNITS)
    if len(measured) != 1 or len(numbers_written(plain)) != 1:
        out.reasons.append("its copy of the layup's total thickness is not one length with its unit (mm, cm, m or in)")
        return None
    if not TOTAL_WORDS.search(plain):
        out.reasons.append("its copy of the layup's total thickness does not say it is the total (thick, total or overall)")
        return None
    _, _, number, unit = measured[0]
    if number <= 0:
        out.reasons.append("a layup is thicker than 0 mm")
        return None
    return number * LENGTH_UNITS[unit], _measure_words(number, unit, LENGTH_UNITS)


def _pressure(args: dict[str, Any], walls: list[str], sentence: str, offer: Offer, out: Typed) -> Typed:
    number, kpa, words, reasons = _measure(args.get("value"), args.get("unit"), sentence, PRESSURE_UNITS, "pressure")
    out.reasons += reasons
    side = args.get("side")
    if side not in SIDES:
        out.reasons.append("a pressure names the side it pushes on: side_a or side_b")
    distribution = "uniform" if _blank(args.get("distribution")) else args.get("distribution")
    if distribution not in DISTRIBUTIONS:
        out.reasons.append("a pressure is uniform or a sine")
    elif distribution == "sine" and not SINE_NAMED.search(_plain(sentence)):
        out.reasons.append("the sentence does not say the pressure varies as a sine; a pressure is uniform unless the sentence says so")
    if out.reasons:
        return out
    if kpa < 0:  # suction: the same pressure pushing on the other side
        side, kpa = SIDES[1 - SIDES.index(side)], -kpa
    pushed, other = ("A", "B") if side == "side_a" else ("B", "A")
    whose = "its" if len(walls) == 1 else "each one's"
    out.change = {"action": "pressure", "on": list(walls), "pressure_kPa": float(kpa), "pushes_on": side}
    face = _side_words(walls, side, offer)
    face = f" ({face})" if face else ""
    where = f"on {_walls_words(walls, sentence, offer)},"
    if distribution == "sine":
        out.change["distribution"] = "sine"
        where = (f"at the middle of {_walls_words(walls, sentence, offer)}, falling as a double half-sine to nothing on "
                 f"{'its' if len(walls) == 1 else 'their'} sides,")
    out.line = f"A pressure of {words} {where} pushing on {whose} side {pushed}{face} toward side {other}"
    return out


# ===================================================================================================== the layup design (ADR-0174)

def stated_ratios(sentence: str) -> list[Decimal]:
    """The strength ratios the sentence writes: each number written just after the words strength ratio ("a strength ratio of at least
    1.5", "lowest strength ratio 2"), the first within a few words and no unit after it, or just before them ("1.5 or more as the lowest
    strength ratio"), once each in the order written."""
    text = _plain(sentence)
    found: list[Decimal] = []
    for words in STRENGTH_RATIO.finditer(text):
        after = RATIO_AFTER.match(text, words.end())
        before = ends_at(RATIO_BEFORE, text, words.start())
        for match in (before, after):
            if match is not None and Decimal(match.group(1)) not in found:
                found.append(Decimal(match.group(1)))
    return found


def safety_words(sentence: str) -> str | None:
    """What the sentence calls a factor it asks for that is not a strength ratio, in plain words: a safety factor, a margin of safety or
    a reserve factor; None when it says none of them."""
    said = SAFETY.search(_plain(sentence))
    if said is None:
        return None
    word = said.group(0)
    return "reserve factor" if word.startswith(("reserve", "rf")) else "margin of safety" if "margin" in word else "safety factor"


def stated_most_plies(sentence: str) -> list[int]:
    """The most plies the sentence allows, as it writes them: a whole number of plies with at most, no more than, up to or a maximum
    beside it ("at most 32 plies", "no more than 24 plies", "32 plies or fewer"), once each."""
    text = _plain(sentence)
    found: list[int] = []
    for pattern in MOST_PLIES_SAID:
        for match in pattern.finditer(text):
            if int(match.group(1)) not in found:
                found.append(int(match.group(1)))
    return found


@dataclass
class CasesRead:
    """A cases step's values as the sentence writes them (`_cases_read`, ADR-0171 amendment 7): what is listed (a total thickness on
    walls, or a load's size, a force or a pressure by its unit), the values in the table's first unit and as written; or why the step is
    not the sentence's (`reasons`)."""

    what: str = ""
    walls: list[str] | None = None
    kind: str = ""  # "thickness", "force" or "pressure"
    values: list[Decimal] = field(default_factory=list)
    words: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


CASE_TABLES = {"thickness": LENGTH_UNITS, "force": FORCE_UNITS, "pressure": PRESSURE_UNITS}




def _cases_read(args: dict[str, Any], sentence: str, offer: Offer, quote: str) -> CasesRead:
    """A cases step read as the sentence writes it (ADR-0171 amendment 7): one quantity listed, copied as written; a total thickness on
    the walls named (its words or the step's quote say it is a thickness), or a load's size, a force or a pressure by its unit; two to
    `MAX_CASES` values, each above 0 and each once."""
    out = CasesRead()
    given, reasons = _copied(args.get("quantities"), sentence, ("total_thickness", "load_size", "ratio_size"), "a cases step")
    out.reasons += reasons
    size = given.pop("ratio_size", None)  # listed ratios of one stated size, each worked out by code (ADR-0207)
    if size is not None and given and "total_thickness" not in given:
        out.reasons.append("a cases step takes a size for listed ratios only with total thicknesses listed as ratios")
        return out
    if len(given) != 1:
        if not reasons:
            out.reasons.append("a cases step lists the values of one quantity, a total thickness or a load's size, copied as written")
        return out
    out.what, text = next(iter(given.items()))
    if out.what == "total_thickness":
        out.kind = "thickness"
        if not (TOTAL_WORDS.search(_plain(text)) or TOTAL_WORDS.search(_plain(quote))):
            out.reasons.append("its total thicknesses are not said to be thicknesses (thick, total or overall) in its words or its quote")
        walls, reasons = _walls(args.get("walls"), offer)
        out.reasons += reasons
        if walls is None and not reasons:
            out.reasons.append("a cases step of total thicknesses names the walls whose layup it makes thicker or thinner")
        out.walls = walls
        if size is not None:
            _ratio_cases(text, size, sentence, out)
            return _cases_counted(out)
        listed, why = read_listed(text, LENGTH_UNITS)
    else:
        if args.get("walls"):
            out.reasons.append("a cases step of a load's sizes names no wall: it changes the size of the load")
        listed, why = read_listed(text, FORCE_UNITS)
        out.kind = "force"
        if why is not None:
            listed, why = read_listed(text, PRESSURE_UNITS)
            out.kind = "pressure"
    if why is not None:
        out.reasons.append(f"its copy of {MATERIAL_WORDS[out.what]} is {why}")
        return out
    table = CASE_TABLES[out.kind]
    out.values = [number * table[unit] for number, unit in listed]
    out.words = [_measure_words(number, unit, table) for number, unit in listed]
    return _cases_counted(out)


def _ratio_cases(text: str, size: str, sentence: str, out: CasesRead) -> None:
    """Total thicknesses listed as ratios of one stated size ("a/h = 4, 10 and 20" with "a = 100 mm"), each worked out by the shared
    fixed code (`derived.derive`, ADR-0207) as the ratio's words with that one value, and shown by its line ("h = 100 mm / 4 = 25 mm").
    The size is not the thickness itself; the thickness is the ratio's other name."""
    if TOTAL_WORDS.search(_plain(size)):
        out.reasons.append("its size for the listed ratios is a thickness: the cases' thicknesses come from the ratios of another size")
        return
    numbers = list(NUMBER_IN_TEXT.finditer(text))
    if not numbers:
        out.reasons.append(f"its copy of {MATERIAL_WORDS['total_thickness']} lists no ratio")
        return
    head = text[:numbers[0].start()]
    for found in numbers:
        each = f"{head}{found.group()}"  # the ratio's words with one listed value, as the coupon's cases read one value of a list

        def quoted(quote: str, said: str, each: str = each) -> bool:
            return quote.strip() == each.strip() or _quote_reason(quote, said) is None

        try:
            made = derived.derive("ratio", {"ratio": each, "size": size}, sentence, quoted=quoted)
        except derived.NotDerived as exc:
            out.reasons.append(f"case {found.group()}: {exc.why}")
            return
        if made.unit not in LENGTH_UNITS:
            out.reasons.append(f"case {found.group()}: {made.line} is not a length")
            return
        out.values.append(made.value * LENGTH_UNITS[made.unit])
        out.words.append(made.line)


def _cases_counted(out: CasesRead) -> CasesRead:
    """The cases' count and values held to what a sweep takes: two to `MAX_CASES`, each above 0, each once."""
    if out.reasons:
        return out
    if not 2 <= len(out.values) <= MAX_CASES:
        out.reasons.append(f"a cases step lists from 2 to {MAX_CASES} values; {len(out.values)} {'was' if len(out.values) == 1 else 'were'} read")
    if any(value <= 0 for value in out.values):
        out.reasons.append("each value of a cases step is above 0")
    if len(set(out.values)) != len(out.values):
        out.reasons.append("a cases step lists each value once")
    return out


LOAD_KINDS = {"force": ("edge force", "point force"), "pressure": ("pressure",)}


def case_sweep(cases: CasesRead, setup: dict[str, Any], effects: list[dict[str, list[str]]]) -> tuple[dict[str, Any] | None, str | None]:
    """The sweep the solve carries (`anisotropy_fea.part_cases.read_sweep` reads it): a total thickness on its walls, or the one load of
    the kind listed, the one the plan made, else the setup's only one. None and why when the setup holds no such load or more than one."""
    if cases.kind == "thickness":
        return {"what": "total_thickness", "walls": list(cases.walls or []), "values": [float(v) for v in cases.values]}, None
    kinds = LOAD_KINDS[cases.kind]
    made = {ident for effect in effects for ident in effect.get("made", [])}
    loads = [load for load in setup.get("loads") or [] if isinstance(load, dict) and load.get("is") in kinds]
    own = [load for load in loads if load.get("id") in made]
    chosen = own if own else loads
    if len(chosen) != 1:
        said = "force" if cases.kind == "force" else "pressure"
        return None, (f"its sizes are of a {said}, and the setup the plan leaves holds {len(chosen) or 'no'} {said}"
                      f"{'s' if len(chosen) != 1 else ''}{' the plan made' if own else ''}: cases change the size of one")
    return {"what": "load", "load": chosen[0]["id"], "values": [float(v) for v in cases.values]}, None


def case_setup(setup: dict[str, Any], sweep: dict[str, Any], value: float) -> dict[str, Any]:
    """The setup with the sweep's one value set, as `anisotropy_fea.part_cases.case_setup` makes it for the solve (ADR-0171 amendment 7):
    a total thickness scales every ply of each region on the walls named by one factor; a force keeps its direction and a pressure its
    side. ChangeRefused (index 1) for a region that holds walls swept and walls not swept, or a wall swept with no layup."""
    new = copy.deepcopy(setup)
    if sweep["what"] == "total_thickness":
        named, found = set(sweep["walls"]), set()
        for region in new.get("regions") or []:
            walls = set(region.get("walls") or [])
            if not walls & named:
                continue
            if walls - named:
                raise ChangeRefused(1, f"region {region.get('id')} holds walls swept and walls not swept ({', '.join(sorted(walls - named))}): "
                                       "give the walls swept a layup of their own first")
            total = sum(float(ply["thickness_mm"]) for ply in region.get("plies") or [])
            for ply in region.get("plies") or []:
                ply["thickness_mm"] = float(ply["thickness_mm"]) * value / total
            found |= walls
        missing = sorted(named - found)
        if missing:
            raise ChangeRefused(1, f"wall{'s' if len(missing) > 1 else ''} {', '.join(missing)} {'have' if len(missing) > 1 else 'has'} "
                                   "no layup to make thicker or thinner")
        return new
    load = next(entry for entry in new.get("loads") or [] if entry.get("id") == sweep["load"])
    if load.get("is") == "pressure":
        load["pressure_kPa"] = value
    else:
        force = [float(v) for v in load.get("force_N") or [0, 0, 0]]
        size = math.sqrt(sum(v * v for v in force)) or 1.0
        load["force_N"] = [v * value / size for v in force]
    return new


def cases_line(cases: CasesRead, sentence: str, offer: Offer, check: dict[str, Any], probed: bool = False) -> str:
    """The cases' line (ADR-0171 amendment 7): the solve once per value, what each case gives, then the solve's basis."""
    if cases.kind == "thickness":
        what = f"total thickness of {_walls_words(list(cases.walls or []), sentence, offer)}"
    else:
        what = f"size of the {cases.kind}"
    listed = (", ".join(cases.words[:-1]) + " and " + cases.words[-1]) if len(cases.words) > 1 else "".join(cases.words)
    criterion = str(check.get("criterion") or "max_stress")
    words = CRITERION_WORDS.get(criterion, criterion.replace("_", " "))
    line = LINES["cases"].format(what=what, listed=listed, count=len(cases.words), read=" and every value read at a point" if probed else "")
    return f"{line}. {SOLVE_BASIS.format(criterion=words)}"


@dataclass
class DesignRead:
    """A design step's values as the sentence writes them, read before the setup is known (`_design_read`): what is asked back for
    (`asks`: "target", "most"), with the sentence's word for a factor that is not a strength ratio (`safety`) or the strength ratios it
    gives when it gives more than one (`targets`); or why the step is not the sentence's (`reasons`)."""

    target: Decimal | None = None
    most: int | None = None
    material: str | None = None
    thickness: Decimal | None = None
    thickness_words: str = ""
    angles: list[float] | None = None
    walls: list[str] | None = None
    asks: list[str] = field(default_factory=list)
    safety: str | None = None
    targets: list[Decimal] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _design_read(args: dict[str, Any], sentence: str, offer: Offer, quote: str = "") -> DesignRead:
    """A design step's values held to the sentence (ADR-0174): every number one the sentence writes; the target only as a strength ratio
    it writes, from 1 to 100, else asked for; the most plies only as it writes them, a whole number from 2 to 64, else asked for; a
    material only as it names one, with the strengths a ratio needs; a ply thickness with its unit, more than 0 and at most 2 mm; angles
    only of 0, 45 (the pair) and 90 as it writes them; walls by id on offer, and some when the step's words name a wall (a design of
    no wall named designs every region)."""
    out = DesignRead()
    out.walls, reasons = _walls(args.get("walls"), offer)
    out.reasons += reasons
    named = [n["words"] for n in names_in(quote, offer)] + [w for w in offer.walls if re.search(rf"(?<![a-z0-9]){w.lower()}(?![a-z0-9])",
                                                                                                    _plain(quote))]
    if out.walls is None and not reasons and named:
        out.reasons.append(f"the step's words name {named[0]}, and the design step names no wall, which would design every one")
    stated = stated_ratios(sentence)
    if _blank(args.get("target")):
        if stated:
            out.reasons.append(f"the sentence states a strength ratio of {_written(stated[0])}, and the design step gives none")
        else:
            out.asks.append("target")
    else:
        number, reason = _number(args.get("target"), sentence, "strength ratio")
        if reason:
            out.reasons.append(reason)
        elif abs(number) in stated:
            if len(stated) > 1:
                out.asks.append("target")
                out.targets = stated
            elif not 1 <= abs(number) <= LARGEST_TARGET:
                out.reasons.append(f"a design reaches a lowest strength ratio from 1 to {LARGEST_TARGET}, and the sentence gives {_written(abs(number))}")
            else:
                out.target = abs(number)
        elif stated:
            out.reasons.append(f"the sentence's strength ratio is {_written(stated[0])}, not {_written(abs(number))}")
        else:  # a number the sentence writes, but not as a strength ratio: never read as one (a safety factor is asked back)
            out.asks.append("target")
    out.safety = safety_words(sentence) if "target" in out.asks and not out.targets else None
    said = stated_most_plies(sentence)
    if _blank(args.get("most_plies")):
        if said:
            out.reasons.append(f"the sentence allows at most {said[0]} plies, and the design step gives no most plies")
        else:
            out.asks.append("most")
    else:
        number, reason = _number(args.get("most_plies"), sentence, "most plies")
        if reason:
            out.reasons.append(reason)
        elif number != number.to_integral_value() or int(number) not in said:
            if said:
                out.reasons.append(f"the sentence allows at most {said[0]} plies, not {_written(abs(number))}")
            else:
                out.asks.append("most")
        elif not 2 <= int(number) <= MOST_DESIGN_PLIES:
            out.reasons.append(f"a design allows a region from 2 to {MOST_DESIGN_PLIES} plies, and the sentence allows {int(number)}")
        else:
            out.most = int(number)
    material = args.get("material")
    if material is not None:
        reason = material_reason(str(material), {m: d["name"] for m, d in offer.materials.items()}, sentence)
        if reason:
            out.reasons.append(reason)
        elif not _has_strengths(str(material)):
            out.reasons.append(f"the library gives {offer.materials[material]['name']} no strengths, so no stack of it has a strength ratio")
        else:
            out.material = str(material)
    if args.get("value") is not None:
        _, thickness, words, reasons = _measure(args.get("value"), args.get("unit"), sentence, THICKNESS_UNITS, "ply thickness")
        out.reasons += reasons
        if thickness is not None and not 0 < thickness <= THICKEST_PLY_MM:
            out.reasons.append(f"a design's ply is more than 0 and at most {THICKEST_PLY_MM} mm thick")
        elif thickness is not None:
            out.thickness, out.thickness_words = thickness, words
    angles = args.get("angles")
    if angles:
        named = angles if isinstance(angles, list) else [angles]
        unknown = [a for a in named if a not in DESIGN_ANGLES]
        written = {abs(n) for n in numbers_written(sentence)}
        if unknown:
            out.reasons.append(f"{shown(unknown[0], 'the angle given')} is not an angle a design takes; they are 0, 45 (as ±45) and 90")
        elif [a for a in named if Decimal(a) not in written]:
            missing = next(a for a in named if Decimal(a) not in written)
            out.reasons.append(f"the sentence does not write {missing} degrees; a design's angles are only the ones the sentence names")
        else:
            allowed = {angle for a in named for angle in DESIGN_ANGLES[a]}
            out.angles = [a for a in FAMILY if a in allowed]
    return out


def _has_strengths(material_id: str) -> bool:
    try:
        return library_material(material_id, None).lamina.strengths is not None
    except (ValueError, KeyError):
        return False


def design_question(read: DesignRead) -> str | None:
    """The question asked back for a design's target or its most plies, once, in the server's words (ADR-0174): a factor the sentence
    names that is not a strength ratio is said to be another number, never converted; strength ratios given more than one are named;
    a ply limit below the thinnest stack of the angles allowed is said to be (`part_design.candidate_stacks` finds no stack there, and
    the route would refuse it). A question for the target keeps the most plies and the angles the sentence wrote, so nothing read is
    lost (ADR-0171 amendment 1's rule for a question back). None when nothing is asked."""
    most = "at most how many plies may a region have"
    if "target" not in read.asks and "most" in read.asks:
        return f"The most plies is the thickest stack the design may choose, and it sets the mesh: {most}?"
    if "target" not in read.asks:
        least = 2 * len(read.angles or FAMILY)  # one ply of each angle on each side of the middle: the thinnest stack of the family
        if read.most is not None and read.most < least:
            return (f"A symmetric, balanced stack at {_angle_words(read.angles)} has at least {least} plies, one of each angle on each side "
                    f"of its middle, and the sentence allows at most {read.most}: should a region have more plies, or fewer angles?")
        return None
    if read.targets:
        listed = " or ".join(_written(t) for t in read.targets)
        head = f"The sentence gives more than one strength ratio, and a design reaches one on every region it designs: is it {listed}"
    elif read.safety:
        head = (f"A design reaches a lowest strength ratio, the factor on the stated loads at which the first ply fails, and a "
                f"{read.safety} is not the same number: what lowest strength ratio should every designed region reach")
    else:
        head = ("A design reaches a lowest strength ratio, the factor on the stated loads at which the first ply fails: what lowest "
                "strength ratio should every designed region reach")
    if "most" in read.asks:
        return f"{head}, and {most}?"
    if read.targets:  # a choice between the sentence's own ratios: nothing else to keep in it
        return f"{head}?"
    kept = f"at most {read.most} plies" if read.most is not None else ""
    if read.angles is not None:
        kept = f"{_angle_words(read.angles)} plies" + (f", at most {read.most} of them" if read.most is not None else "")
    return f"{head}{', with ' + kept + ' as the sentence writes' if kept else ''}?"  # what was read stays in the question (ADR-0171 am. 1)


@dataclass
class DesignChoice:
    """A design resolved on the setup the plan leaves (`_design_choice`): the regions designed and their walls, the material and its ply
    with the words the line gives them; or the question asked back, or why it cannot be."""

    regions: list[dict[str, Any]] = field(default_factory=list)
    walls: list[str] = field(default_factory=list)
    material: str | None = None
    material_words: str = ""
    thickness: Decimal | None = None
    thickness_words: str = ""
    question: str | None = None
    reasons: list[str] = field(default_factory=list)


def _design_choice(read: DesignRead, setup: dict[str, Any], offer: Offer) -> DesignChoice:
    """The regions, the material and the ply of a design on the setup the plan leaves, ready by its check (ADR-0174): a region only when
    the step names every one of its walls (a named wall that shares a region with one not named is asked back, naming both), every
    region when it names none; the material the sentence names, else the one every ply of those regions holds, said so (more than one,
    or none with strengths, asked back); the ply the sentence writes, else the library's, said so (none in the library, asked back)."""
    out = DesignChoice()
    regions = [r for r in setup.get("regions") or [] if isinstance(r, dict)]
    if read.walls is None:
        out.regions = regions
    else:
        out.regions = [r for r in regions if any(w in read.walls for w in r.get("walls") or [])]
        unnamed = [w for r in out.regions for w in r.get("walls") or [] if w not in read.walls]
        if unnamed:
            named = [w for w in offer.walls if w in read.walls]
            shares = "shares" if len(named) == 1 else "share"
            together = [w for w in offer.walls if w in named or w in unnamed]
            out.question = (f"{_id_words(named)} {shares} a layup region with {_id_words(unnamed)}, which the sentence does not name, and a "
                            f"design gives each region one layup: should {_id_words(together)} be designed together?")
            return out
    out.walls = [w for w in offer.walls if any(w in (r.get("walls") or []) for r in out.regions)]
    if read.material is not None:
        out.material, out.material_words = read.material, offer.materials[read.material]["name"]
    else:
        held = sorted({str(p.get("material")) for r in out.regions for p in r.get("plies") or [] if isinstance(p, dict)})
        if len(held) == 1 and held[0] in offer.materials and _has_strengths(held[0]):
            out.material, out.material_words = held[0], f"{offer.materials[held[0]]['name']}, the layup's material now"
        else:
            names = [offer.materials[m]["name"] if m in offer.materials else m for m in held]
            now = f" hold {' and '.join(names)} now" if len(held) > 1 else (f" hold {names[0]}, which has no strengths in the library" if held else " hold no ply")
            out.question = f"The walls to design{now}: which material of the library should the design use?"
            return out
    if read.thickness is not None:
        out.thickness, out.thickness_words = read.thickness, read.thickness_words
    else:
        ply = offer.materials[out.material]["ply_mm"]
        if ply is None:
            out.question = (f"The sentence gives no ply thickness, and the library states none for {offer.materials[out.material]['name']}: "
                            "what ply thickness should the design use?")
            return out
        out.thickness, out.thickness_words = Decimal(repr(ply)), f"{_written(Decimal(repr(ply)))} mm (the library's ply)"
    return out


def _angle_words(angles: list[float] | None) -> str:
    """The angles a design allows in its line: "0, ±45 and 90", or all four said so when the sentence names none."""
    named = [("0" if a == 0 else "±45" if a == 45 else "90") for a in (angles or FAMILY) if a != -45]
    listed = named[0] if len(named) == 1 else f"{', '.join(named[:-1])} and {named[-1]}"
    return listed if angles is not None else f"{listed} (all four, as the sentence names no angle)"


def design_line(read: DesignRead, choice: DesignChoice, check: dict[str, Any], sentence: str, offer: Offer) -> str:
    """A design's line: the walls in the sentence's words beside their ids (every wall, said so, when it names none), one stack for each
    region when there are more, the target, the material, the ply, the angles and the most plies, then the solve's basis and that a
    region made thinner is not checked for buckling."""
    if read.walls is None and len(offer.walls) == 1:
        where = f"the part's one wall ({_id_words(choice.walls)})"
    elif read.walls is None:
        where = f"every wall ({_id_words(choice.walls)}; the sentence names none)"
    else:
        where = _walls_words(choice.walls, sentence, offer)
    groups = [_id_words([w for w in offer.walls if w in (r.get("walls") or [])]) for r in choice.regions]
    each = ""
    if len(groups) == 2:
        each = f", one stack for {groups[0]} and one for {groups[1]}"
    elif len(groups) > 2:
        each = f", one stack each for {'; '.join(groups[:-1])}; and {groups[-1]}"
    criterion = str(check.get("criterion") or "max_stress")
    basis = SOLVE_BASIS.format(criterion=CRITERION_WORDS.get(criterion, criterion.replace("_", " ")))
    return (f"Design the layup of {where} to a lowest strength ratio of {_written(read.target)}{each}: {choice.material_words}, plies of "
            f"{choice.thickness_words} at {_angle_words(read.angles)}, at most {read.most} plies, symmetric and balanced; solved again "
            f"until it settles, and the last solve checks it. {basis}{DESIGN_BASIS}")


def design_request(read: DesignRead, choice: DesignChoice) -> dict[str, Any]:
    """The design the page sends to `POST /v1/part-designs` (ADR-0173's `design`): the target, the material by id with the library's own
    dataset, the ply in mm, the most plies, the angles or null when the sentence names none, and the regions by the ids of the setup the
    plan leaves, or null when the sentence names no wall (the design then designs every region and says it was not stated)."""
    return {"target_strength_ratio": float(read.target), "material": choice.material, "dataset": None,
            "ply_thickness_mm": float(choice.thickness), "most_plies": read.most, "angles_degrees": read.angles,
            "regions": None if read.walls is None else [str(r.get("id")) for r in choice.regions]}


# ===================================================================================================== a repair on one wall (ADR-0176)

def repair_text(sentence: str, quote: str, others: list[str]) -> str:
    """The words a repair is read from: the sentence in plain text without the other steps' quotes (a pressure "pushing on its outer
    side" is no side of the repair, and its 0.5 kPa no value of it); where another quote lies inside the repair's own, it stays."""
    text = _plain(sentence)
    own = _plain(quote)
    for other in others:
        plain = _plain(other)
        if plain and plain not in own:
            text = text.replace(plain, " ", 1)
    return re.sub(r"\s+", " ", text).strip()


@dataclass
class RepairPoint:
    """A point the words write for the damage: in mm, its words as written (in mm beside them when written in another unit), and where
    it lies in the text; or why there is none (`why`: "none", or "no unit" when its numbers are written without one)."""

    mm: list[Decimal] | None = None
    words: str = ""
    span: tuple[int, int] = (0, 0)
    why: str = "none"


def read_point(text: str) -> RepairPoint:
    """A point as plain text writes it: "x = 200 mm, y = 250 mm, z = -10 mm" (each with its unit, or the unit after the last alone) or
    "(200, 250, -10) mm", converted by the fixed table of lengths (`LENGTH_UNITS`)."""
    each = POINT_EACH.search(text)
    triple = POINT_TRIPLE.search(text)
    if each is not None:
        numbers = [Decimal(each.group(n)) for n in (1, 3, 5)]
        units = [each.group(n) for n in (2, 4, 6)]
        if units[2] and not units[0] and not units[1]:
            units = [units[2]] * 3
        span = each.span()
    elif triple is not None:
        numbers = [Decimal(triple.group(n)) for n in (1, 2, 3)]
        units = [triple.group(4)] * 3
        span = triple.span()
    else:
        return RepairPoint()
    named = [unit_named(unit) if unit else None for unit in units]
    if any(unit not in LENGTH_UNITS for unit in named):
        return RepairPoint(span=span, why="no unit")
    mm = [number * LENGTH_UNITS[unit] for number, unit in zip(numbers, named, strict=True)]
    words = ", ".join(f"{axis} = {_written(number)} {unit}" for axis, number, unit in zip(AXES, numbers, named, strict=True))
    if any(unit != "mm" for unit in named):
        words += " (" + ", ".join(_number_words(value) for value in mm) + " mm)"
    return RepairPoint(mm=mm, words=words, span=span, why="")




def tied_measures(text: str, away: tuple[int, int] = (0, 0),
                  ties: dict[str, tuple[re.Pattern, dict[str, Decimal]]] | None = None) -> dict[str, list[tuple[Decimal, str]]]:
    """The values the words tie to what they are ("a 25 mm hole", "4 steps 12.5 mm long", "shear modulus 1000 MPa", "0.1 mm thick"): each
    place a keyword of `REPAIR_TIES` is written claims the number with a unit of its table nearest to it, before or after, within
    `TIE_REACH` characters; a number claimed by two goes to the nearer, and a number of the point (`away`) is none of them. Each value
    once, in the order written; a value with no word that says what it is, is tied to nothing. A bond's adhesive is tied by `BOND_TIES`."""
    ties = REPAIR_TIES if ties is None else ties
    tied: dict[str, list[tuple[Decimal, str]]] = {what: [] for what in ties}
    for table in (LENGTH_UNITS, STRESS_UNITS):
        measures = [m for m in _measures(text, table) if not (away[0] <= m[0] < away[1])]
        claims = []
        for what, (keyword, its_table) in ties.items():
            if its_table is not table:
                continue
            for word in keyword.finditer(text):
                gaps = [(m[0] - word.end() if m[0] >= word.end() else word.start() - m[1] if m[1] <= word.start() else 0, n)
                        for n, m in enumerate(measures)]
                near = [(gap, n) for gap, n in gaps if 0 <= gap <= TIE_REACH]
                if near:
                    claims.append((*min(near), what))
        owner: dict[int, str] = {}
        for _, n, what in sorted(claims):
            owner.setdefault(n, what)
        for n in sorted(owner):
            value = (measures[n][2], measures[n][3])
            if value not in tied[owner[n]]:
                tied[owner[n]].append(value)
    return tied


def _measure_words(number: Decimal, unit: str, table: dict[str, Decimal]) -> str:
    """A value with its unit as written, and in the table's first unit beside it when written in another: "0.004 in (0.1016 mm)"."""
    first = next(iter(table))
    return f"{_written(number)} {unit}" + ("" if unit == first else f" ({_number_words(number * table[unit])} {first})")


def _counts_said(text: str, pattern: re.Pattern) -> list[int]:
    """The whole numbers the words write where the pattern ties them ("4 steps", "two plies a step"), once each, in order."""
    found: list[int] = []
    for match in pattern.finditer(text):
        word = match.group(1)
        value = int(word) if word.isdigit() else COUNT_WORDS.get(word)
        if value is not None and value not in found:
            found.append(value)
    return found


@dataclass
class RepairRead:
    """A repair step's values as the sentence writes them, read before the setup is known (`_repair_read`): each value with the words
    its line gives it, and whether the sentence states the kind, the side and the plies a step (else flush, side A and one ply, said
    so); what is asked back (`asks`), the walls a name fits when it fits more than one (`fits`), whether the sentence asks for a verdict
    (`verdict`, answered in the server's words and never read as a number); or why the step is not the sentence's (`reasons`)."""

    wall: str | None = None
    fits: list[str] = field(default_factory=list)
    at: dict[str, Any] | None = None
    at_words: str = ""
    damage: Decimal | None = None
    damage_words: str = ""
    kind: str = "flush"
    kind_stated: bool = False
    side: str = "side_a"
    side_stated: bool = False
    side_words: str = ""
    steps: int | None = None
    step_length: Decimal | None = None
    step_length_words: str = ""
    plies_per_step: int = 1
    plies_stated: bool = False
    patch_angles: list[float] | None = None
    patch_words: str = ""
    patch_overlap: Decimal | None = None
    patch_overlap_words: str = ""
    shape: str | None = None
    cover_angles: list[float] | None = None
    cover_words: str = ""
    cover_overlap: Decimal | None = None
    cover_overlap_words: str = ""
    adhesive: dict[str, Decimal] = field(default_factory=dict)
    adhesive_words: dict[str, str] = field(default_factory=dict)
    verdict: bool = False
    can: bool = False
    asks: list[str] = field(default_factory=list)
    reasons: list[str] = field(default_factory=list)


def _quantities(raw: Any, sentence: str) -> tuple[dict[str, str], list[str]]:
    """The repair's values as the step copies them, by what each is: each one a repair takes, given once, in words of the sentence."""
    given: dict[str, str] = {}
    reasons: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        what = item.get("what") if isinstance(item, dict) else None
        text = item.get("text") if isinstance(item, dict) else None
        if what not in REPAIR_QUANTITIES:
            reasons.append(f"{shown(what, 'a value given')} is not a value a repair takes; they are {', '.join(REPAIR_QUANTITIES)}")
        elif not isinstance(text, str) or not text.strip():
            continue  # nothing copied: as if not given
        elif what in given:
            reasons.append(f"it gives {REPAIR_WORDS[what]} twice")
        elif _squash(text) not in _squash(sentence):
            reasons.append(f"its copy of {REPAIR_WORDS[what]} is not words of the sentence: a value is copied as the sentence writes it")
        else:
            given[what] = text.strip()
    return given, reasons


def _tied_value(what: str, given: dict[str, str], tied: dict[str, list[tuple[Decimal, str]]], out: RepairRead) -> tuple[Decimal | None, str]:
    """One measured value of a repair held to the sentence: the value its words tie to what it is (`tied_measures`), the step's copy
    agreeing with it; asked back when the words tie none (a number with no word that says what it is, is not taken); the value in the
    table's first unit, and its words."""
    keyword, table = REPAIR_TIES[TIED_AS.get(what, what)]
    values = tied[TIED_AS.get(what, what)]
    copied = given.get(what)
    if copied is not None:
        measured = _measures(_plain(copied), table)
        if len(measured) != 1:
            out.reasons.append(f"its copy of {REPAIR_WORDS[what]} is not one number with its unit ({', '.join(table)})")
            return None, ""
        _, _, number, unit = measured[0]
        if values and (number, unit) not in values:
            out.reasons.append(f"the sentence gives {REPAIR_WORDS[what]} as {_written(values[0][0])} {values[0][1]}, not "
                               f"{_written(number)} {unit}")
            return None, ""
    if not values:
        out.asks.append(what)
        return None, ""
    if len(values) > 1:
        out.reasons.append(f"the sentence gives {REPAIR_WORDS[what]} more than once: {_listed([f'{_written(n)} {u}' for n, u in values])}")
        return None, ""
    number, unit = values[0]
    if number <= 0:
        out.reasons.append(f"{REPAIR_WORDS[what]} is more than 0, and the sentence gives {_written(number)} {unit}")
        return None, ""
    return number * table[unit], _measure_words(number, unit, table)


def _repair_wall(args: dict[str, Any], text: str, offer: Offer, out: RepairRead) -> None:
    """The wall repaired: the one the sentence names, by its id or by a name it writes, or a part's only wall. A name that fits more
    than one wall is asked back (which one); none named on a part of more than one wall is asked back too."""
    walls, reasons = _walls(args.get("walls"), offer)
    out.reasons += reasons
    if reasons:
        return
    ids = [w for w in offer.walls if re.search(rf"(?<![a-z0-9]){w.lower()}(?![a-z0-9])", text)]
    named = names_in(text, offer)
    if len(offer.walls) == 1 and (walls is None or walls == list(offer.walls)):
        out.wall = next(iter(offer.walls))
        return
    if walls is None:
        if ids or named:
            out.reasons.append(f"the sentence names {ids[0] if ids else 'the ' + named[0]['words']}, and the repair step names no wall")
        else:
            out.asks.append("wall")
        return
    covering = [n for n in named if len(n["walls"]) > 1 and set(walls) <= set(n["walls"])]
    if len(walls) > 1:
        if covering and not ids:
            out.fits = covering[0]["walls"]
            out.asks.append("wall")
        else:
            out.reasons.append("a repair is worked on one wall: the step names more than one")
        return
    wall = walls[0]
    if wall in ids or any(n["walls"] == [wall] for n in named):
        out.wall = wall
    elif covering:
        out.fits = covering[0]["walls"]
        out.asks.append("wall")
    else:
        out.reasons.append(f"the sentence does not name {wall}: a repair is on the wall the sentence names, by its id or its name")


def _side_name(side: str) -> str:
    return "side A" if side == "side_a" else "side B"


def _repair_side(args: dict[str, Any], text: str, offer: Offer, out: RepairRead) -> None:
    """The side the repair is made from: side A or B as the sentence names it, or the outer or the inner side by what the map says side
    A of the wall is (a curved wall's outer side); side A, said so, when the words name none. A side named by a face the wall does not
    have (the outer side of a flat wall), or both sides named, is asked back. The step's side must be the sentence's."""
    letters = {f"side_{m.group(1)}" for m in SIDE_LETTER.finditer(text)}
    outer, inner = OUTER.search(text) is not None, INNER.search(text) is not None
    wall = offer.walls[out.wall]
    sides = set(letters)
    if outer or inner:
        if wall.side_a != "outer" or wall.normal is not None:
            out.asks.append("side")
            return
        sides |= ({"side_a"} if outer else set()) | ({"side_b"} if inner else set())
    if len(sides) > 1 or (not sides and SIDE_OTHER.search(text)):
        out.asks.append("side")
        return
    given = args.get("side")
    if sides:
        out.side, out.side_stated = sides.pop(), True
        if given is not None and given != out.side:
            out.reasons.append(f"the sentence makes the repair from {_side_name(out.side)}, and the step gives {_side_name(str(given))}")
    elif given not in (None, "side_a"):
        out.reasons.append("the sentence does not say which side the repair is made from: the side is null, and side A is said so")
    face = _side_words([wall.id], out.side, offer)
    out.side_words = _side_name(out.side) + (f" ({face})" if face else "")


def _repair_place(given: dict[str, str], text: str, point: RepairPoint, out: RepairRead) -> None:
    """Where the damage is: the point the words write with its unit, or the wall's weakest place (where its strength ratio is lowest in
    the solve) as they say it; both, neither or a point with no unit asked back. The step's copy must be the same place."""
    weakest = WEAKEST.search(text) is not None
    if point.mm is not None and not weakest:
        out.at, out.at_words = {"point_mm": [float(v) for v in point.mm]}, point.words
    elif weakest and point.mm is None and point.why != "no unit":
        out.at, out.at_words = {"lowest_strength_ratio": True}, "its weakest place, where its strength ratio is lowest in the solve"
    else:
        out.asks.append("at")
        return
    copied = given.get("at")
    if copied is None:
        return
    if "lowest_strength_ratio" in out.at:
        same = WEAKEST.search(_plain(copied)) is not None
    else:
        same = read_point(_plain(copied)).mm == point.mm
    if not same:
        out.reasons.append(f"its copy of where the damage is is not the place the sentence writes, {out.at_words}")


def _repair_count(what: str, pattern: re.Pattern, given: dict[str, str], text: str, sentence: str, out: RepairRead) -> list[int]:
    """A whole number of the repair as the words write it ("4 steps", "two plies a step"); the step's copy must be one of them."""
    said = _counts_said(text, pattern)
    copied = given.get(what)
    if copied is not None:
        count, reason = _count(copied, sentence, REPAIR_WORDS[what].removeprefix("the "))
        if said and (reason or count not in said):
            out.reasons.append(f"the sentence gives {REPAIR_WORDS[what]} as {_listed([str(s) for s in said])}, not {shown(copied, 'that')}")
    if len(said) > 1:
        out.reasons.append(f"the sentence gives {REPAIR_WORDS[what]} more than once: {_listed([str(s) for s in said])}")
    return said


def _repair_read(args: dict[str, Any], sentence: str, offer: Offer, quote: str, others: list[str]) -> RepairRead:
    """A repair step's values held to the sentence (ADR-0176): the wall it names; the damage's diameter, its place, the steps and their
    length and the adhesive's shear modulus, thickness and shear strength, each only as the words tie it ("a 25 mm hole", "4 steps
    12.5 mm long", "shear modulus 1000 MPa"), the step's copy agreeing, else asked back; the kind, the side and the plies a step from
    the words, else flush, side A and one ply, said so; an external patch's layup, overlap and shape, and a flush repair's cover plies,
    only as written; a verdict word noted, never read as a number."""
    out = RepairRead()
    text = repair_text(sentence, quote, others)
    given, out.reasons = _quantities(args.get("quantities"), sentence)
    _repair_wall(args, text, offer, out)
    out.verdict = VERDICT_ASKED.search(_plain(sentence)) is not None
    out.can = CAN_ASKED.search(_plain(sentence)) is not None
    flush, external = FLUSH.search(text) is not None, EXTERNAL.search(text) is not None
    if flush and external:
        out.asks.append("kind")
    elif external:
        out.kind, out.kind_stated = "external", True
    elif flush or STEPPED.search(text):
        out.kind_stated = True
    point = read_point(text)
    tied = tied_measures(text, point.span)
    out.damage, out.damage_words = _tied_value("damage", given, tied, out)
    _repair_place(given, text, point, out)
    steps = _repair_count("steps", STEPS_SAID, given, text, sentence, out)
    if len(steps) == 1:
        out.steps = steps[0]
    elif not steps:
        out.asks.append("steps")
    out.step_length, out.step_length_words = _tied_value("step_length", given, tied, out)
    plies = _repair_count("plies_per_step", PLIES_PER_STEP, given, text, sentence, out)
    if len(plies) == 1:
        out.plies_per_step, out.plies_stated = plies[0], True
    for what in ADHESIVE:
        value, words = _tied_value(what, given, tied, out)
        if value is not None:
            out.adhesive[what], out.adhesive_words[what] = value, words
    _repair_plies(given, text, tied, out)
    if out.wall is not None:
        _repair_side(args, text, offer, out)
    return out


def _repair_layup(what: str, given: dict[str, str], written: list[str], out: RepairRead) -> tuple[list[float] | None, str]:
    """A patch's or the cover plies' layup as the sentence writes it, read by the fixed reader: the one layup the repair's words write,
    the step's copy the same; asked back when they write none, or more than one and the step copies none."""
    copied = given.get(what)
    if copied is not None:
        angles = read_layup(copied)
        if angles is None or not any(read_layup(w) == angles for w in written):
            out.reasons.append(f"its copy of {REPAIR_WORDS[what]} is not a layup the sentence writes, read as plies between brackets, "
                               "such as [0/90]s")
            return None, ""
        return angles, copied
    if len(written) == 1 and read_layup(written[0]) is not None:
        return read_layup(written[0]), written[0]
    out.asks.append(what)
    return None, ""


def _repair_plies(given: dict[str, str], text: str, tied: dict[str, list[tuple[Decimal, str]]], out: RepairRead) -> None:
    """An external patch's layup, overlap and shape, each only as written (asked back when not); a flush repair's cover plies, their
    layup and their overlap both, when the words name cover plies. A patch's layup on a flush repair, or cover plies on an external one,
    is not the sentence's repair."""
    written = [m.group(0) for m in LAYUP_WRITTEN.finditer(text)]
    if out.kind == "external":
        if "cover_layup" in given or "cover_overlap" in given:
            out.reasons.append("an external patch has no cover plies: its widest ply is bonded on the wall")
            return
        out.patch_angles, out.patch_words = _repair_layup("patch_layup", given, written, out)
        out.patch_overlap, out.patch_overlap_words = _tied_value("patch_overlap", given, tied, out)
        rounded, strip = ROUND.search(text) is not None, STRIP.search(text) is not None
        if rounded != strip:
            out.shape = "round" if rounded else "strip"
        else:
            out.asks.append("shape")
        return
    if "patch_layup" in given or "patch_overlap" in given:
        out.reasons.append("a flush repair is filled with the wall's own plies in the angles cut out: a patch's layup is an external "
                           "repair's")
        return
    if "cover_layup" in given or "cover_overlap" in given or COVER.search(text):
        out.cover_angles, out.cover_words = _repair_layup("cover_layup", given, written, out)
        out.cover_overlap, out.cover_overlap_words = _tied_value("cover_overlap", given, tied, out)


def _listed(items: list[str]) -> str:
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} and {items[-1]}"


def _ask_words(ask: str, read: RepairRead, offer: Offer) -> str:
    """One value a repair asks back, in the server's words."""
    if ask == "wall":
        return f"which of {_id_words(read.fits)} the damage is in" if read.fits else "the wall the damage is in"
    if ask == "side":
        faces = [_side_words([read.wall], side, offer) for side in SIDES]
        return ("which side it is made from, side A" + (f" ({faces[0]})" if faces[0] else "") + " or side B"
                + (f" ({faces[1]})" if faces[1] else ""))
    return REPAIR_ASKS[ask]


def repair_question(read: RepairRead, offer: Offer, sentence: str = "") -> str | None:
    """The question asked back for what a repair needs and the sentence does not give, once, in the server's words (ADR-0176): every
    value missing in one question, a wall a name fits more than once by the walls it fits, a side by the faces the wall has; a verdict
    the sentence asks for answered first. None when nothing is asked."""
    if not read.asks:
        return None
    where = _walls_words([read.wall], sentence, offer) if read.wall else "this part"
    head = (f"{CAN_ANSWER.format(where=where)} " if read.can else "") + (f"{VERDICT_ANSWER} " if read.verdict else "")
    asks = list(dict.fromkeys(read.asks))
    if asks == ["wall"] and read.fits:
        return f"{head}A repair is worked on one wall, and the sentence's words fit {_id_words(read.fits)}: which one is the damage in?"
    if asks == ["side"]:
        return f"{head}Which side is the repair made from: {_ask_words('side', read, offer).removeprefix('which side it is made from, ')}?"
    items = [_ask_words(ask, read, offer) for ask in ("wall", "damage", "at", "kind", "side", "steps", "step_length") if ask in asks]
    for whose, group in (("the patch's ", ("patch_layup", "patch_overlap", "shape")), ("the cover plies' ", ("cover_layup", "cover_overlap")),
                         ("the adhesive's ", ADHESIVE)):
        missing = [REPAIR_ASKS[w] for w in group if w in asks]
        if missing:
            items.append(whose + _listed(missing))
    count = len(asks)
    return (f"{head}A repair is worked only from values the sentence writes, and it does not give {_listed(items)}: "
            f"{'what is it' if count == 1 else 'what are they'}?")


@dataclass
class RepairChoice:
    """A repair resolved on the setup the plan leaves (`_repair_choice`): the region of its wall, the wall's ply material and how many
    plies it has; or the question asked back, or why it cannot be (in the server's words, and settled)."""

    region: str | None = None
    material_words: str = ""
    plies: int = 0
    question: str | None = None
    refused: str | None = None


def _repair_choice(read: RepairRead, setup: dict[str, Any], offer: Offer, sentence: str) -> RepairChoice:
    """The wall's region on the setup the plan leaves, ready by its check: one ply material and one ply thickness throughout, since the
    repair is cut from the wall's own plies and filled with them (refused in the server's words otherwise, settled); a flush repair that
    would cut more plies than the wall has is asked back."""
    out = RepairChoice()
    region = next((r for r in setup.get("regions") or [] if isinstance(r, dict) and read.wall in (r.get("walls") or [])), None)
    wall = _walls_words([read.wall], sentence, offer)
    wall = wall[:1].upper() + wall[1:]
    if region is None:
        out.refused = f"{wall} has no layup in the setup, so there are no plies to cut a repair from."
        return out
    plies = [p for p in region.get("plies") or [] if isinstance(p, dict)]
    materials = list(dict.fromkeys(str(p.get("material")) for p in plies))
    thicknesses = list(dict.fromkeys(p.get("thickness_mm") for p in plies))
    if len(materials) > 1 or len(thicknesses) > 1:
        names = [offer.materials[m]["name"] if m in offer.materials else m for m in materials]
        holds = (f"plies of {_listed(names)}" if len(materials) > 1 else
                 f"plies {_listed([_number_words(Decimal(repr(float(t)))) + ' mm' for t in thicknesses])} thick")
        out.refused = (f"{wall} is laid up with {holds}, and a repair is cut from a wall of one ply material and one ply thickness and "
                       "filled with its plies.")
        return out
    out.region, out.plies = str(region.get("id")), len(plies)
    out.material_words = offer.materials[materials[0]]["name"] if materials[0] in offer.materials else materials[0]
    cut = (read.steps or 0) * read.plies_per_step
    if read.kind == "flush" and cut > len(plies):
        head = f"{VERDICT_ANSWER} " if read.verdict else ""
        out.question = (f"{head}A flush repair of {read.steps} {'step' if read.steps == 1 else 'steps'} of {read.plies_per_step} "
                        f"{'ply' if read.plies_per_step == 1 else 'plies'} cuts {cut} plies, and {_id_words([read.wall])} has "
                        f"{len(plies)}: how many steps should it have?")
    return out


def repair_line(read: RepairRead, choice: RepairChoice, sentence: str, offer: Offer) -> str:
    """A repair's line, in plain words, short first: the wall in the sentence's words beside its id, the hole and its place, the kind
    and the steps; then the side and the plies a step the sentence writes, what the repair is made of and the adhesive; then the server's
    choices the sentence leaves to it (flush, side A, one ply a step), said as the software's; then, when the sentence asks for a verdict,
    what the check gives in its place; then its basis (the real-model check of PR 349 read the one long line as hard to scan)."""
    wall = _walls_words([read.wall], sentence, offer)
    external = read.kind == "external"
    kind = "an external patch" if external else "a flush repair"
    count = f"{read.steps} {'step' if read.steps == 1 else 'steps'} of {read.step_length_words}"
    lead = f"Repair {wall}: a {read.damage_words} hole at {read.at_words}, {kind} in {count}."
    side = f"{'on' if external else 'cut from'} {read.side_words}"
    plies = f"{read.plies_per_step} {'ply' if read.plies_per_step == 1 else 'plies'} a step"
    chosen = [w for w, stated in (("flush", read.kind_stated), (side, read.side_stated), (plies, read.plies_stated)) if not stated]
    if external:
        shape = "round" if read.shape == "round" else "a strip across the wall"
        made = [f"the patch of the wall's own {choice.material_words} plies, {read.patch_words} from the wall up", shape]
        made += [side] if read.side_stated else []
        made += [f"overlapping {read.patch_overlap_words} past the hole"] + ([plies] if read.plies_stated else [])
    else:
        cover = (f", with cover plies {read.cover_words} of the wall's own {choice.material_words} overlapping "
                 f"{read.cover_overlap_words} past the widest cut") if read.cover_angles is not None else ""
        made = [side] if read.side_stated else []
        made += [plies] if read.plies_stated else []
        made += [f"filled with the wall's own {choice.material_words} plies{cover}"]
    glue = read.adhesive_words
    adhesive = (f"bonded with an adhesive of shear modulus {glue['shear_modulus']}, {glue['adhesive_thickness']} thick, with a shear "
                f"strength of {glue['shear_strength']}")
    details = ", ".join(made)
    details = f"{details[0].upper()}{details[1:]}; {adhesive}."
    choices = (f" The software's {'choice' if len(chosen) == 1 else 'choices'}, as the sentence gives "
               f"{'none' if len(chosen) == 1 else 'neither' if len(chosen) == 2 else 'none of them'}: {_listed(chosen)}.") if chosen else ""
    verdict = f" {VERDICT_ANSWER}" if read.verdict else ""
    return f"{lead} {details}{choices}{verdict} {REPAIR_BASIS}"


def repair_request(read: RepairRead) -> dict[str, Any]:
    """The repair the page sends to `POST /v1/part-repairs` (ADR-0175's `repair`): the wall, the place, the damage's diameter, the kind,
    the side, the steps, their length and the plies a step, the cover plies or the patch in the wall's own axes as written, and the
    adhesive's three values, in mm and MPa."""
    cover = None if read.cover_angles is None else {"angles_degrees": read.cover_angles, "overlap_mm": float(read.cover_overlap)}
    patch = None if read.kind != "external" else {"angles_degrees": read.patch_angles, "overlap_mm": float(read.patch_overlap),
                                                  "shape": read.shape}
    return {"wall": read.wall, "at": read.at, "damage_diameter_mm": float(read.damage), "kind": read.kind, "cut_from": read.side,
            "steps": read.steps, "step_length_mm": float(read.step_length), "plies_per_step": read.plies_per_step, "cover": cover,
            "patch": patch, "adhesive": {"shear_modulus_MPa": float(read.adhesive["shear_modulus"]),
                                         "thickness_mm": float(read.adhesive["adhesive_thickness"]),
                                         "shear_strength_MPa": float(read.adhesive["shear_strength"])}}


# ===================================================================================================== the change, a pure function

# ======================================================================================================= two walls bonded

def _bond_value(what: str, given: dict[str, str], text: str, tied: dict[str, list[tuple[Decimal, str]]], out: Typed,
                read: dict[str, Any], words: list[str]) -> None:
    """One value of a bond's adhesive held to the words (ADR-0171 amendment 9): the value they tie to what it is (`tied_measures` by
    `BOND_TIES`, a Poisson's ratio by `POISSON`), the step's copy agreeing; nothing where they tie none, so it is asked back when needed.
    Its value goes into `read` in the setup's units (mm, MPa) and its words into `words`."""
    label = BOND_WORDS[what]
    if what == "poisson_ratio":
        values = []
        for found in POISSON.finditer(text):
            value = _VALUE.match(text, found.end())
            if value is not None and Decimal(value.group(1)) not in values:
                values.append(Decimal(value.group(1)))
        copied = given.get(what)
        if copied is not None:
            numbers = [number_of(m.group()) or Decimal(0) for m in NUMBER_IN_TEXT.finditer(_plain(copied))]
            if len(numbers) != 1 or (values and numbers[0] not in values):
                out.reasons.append(f"its copy of the adhesive's {label} is not the one number the sentence writes after its label")
                return
        if not values:
            return
        if len(values) > 1:
            out.reasons.append(f"the sentence gives the adhesive's {label} more than once: {_listed([_written(v) for v in values])}")
            return
        if not Decimal(0) <= values[0] <= MOST_POISSON:
            out.reasons.append(f"an adhesive's {label} is from 0 to {MOST_POISSON}, and the sentence gives {_written(values[0])}")
            return
        read["poisson_ratio"] = float(values[0])
        words.append(f"{label} {_written(values[0])}")
        return
    keyword, table = BOND_TIES[what]
    values = tied[what]
    copied = given.get(what)
    if copied is not None:
        measured = _measures(_plain(copied), table)
        if len(measured) != 1:
            out.reasons.append(f"its copy of the adhesive's {label} is not one number with its unit ({', '.join(table)})")
            return
        _, _, number, unit = measured[0]
        if values and (number, unit) not in values:
            out.reasons.append(f"the sentence gives the adhesive's {label} as {_written(values[0][0])} {values[0][1]}, not "
                               f"{_written(number)} {unit}")
            return
    if not values:
        return
    if len(values) > 1:
        out.reasons.append(f"the sentence gives the adhesive's {label} more than once: {_listed([f'{_written(n)} {u}' for n, u in values])}")
        return
    number, unit = values[0]
    if number <= 0:
        out.reasons.append(f"the adhesive's {label} is more than 0, and the sentence gives {_written(number)} {unit}")
        return
    key = {"adhesive_thickness": "thickness_mm", "shear_modulus": "shear_modulus_mpa", "shear_strength": "shear_strength_mpa",
           "peel_strength": "peel_strength_mpa"}[what]
    read[key] = float(number * table[unit])
    words.append(f"{label} {_measure_words(number, unit, table)}" if what != "adhesive_thickness"
                 else f"{_measure_words(number, unit, table)} thick")


def _bond(args: dict[str, Any], sentence: str, offer: Offer, quote: str, others: list[str]) -> Typed:
    """A bond of two walls face to face (ADR-0171 amendment 9, ADR-0204): the two walls by id as the step lists them, the wall bonded to
    first; an adhesive layer when the words name one ("adhesive", a bond line) or give any of its values, its thickness, shear modulus
    and Poisson's ratio each as the words tie it (`_bond_value`), its strengths when written and its name as copied, else asked back
    once in the server's words (`ask`); without either, the walls are tied directly. Read from the sentence without the other steps'
    quotes, so a layup's thickness is no adhesive's. Whether the walls lie as bonded walls lie is the setup's check's."""
    out = Typed()
    raw = args.get("walls")
    named = raw if isinstance(raw, list) else [] if raw is None else [raw]
    if len(named) != 2 or "all" in named or named[0] == named[1]:
        out.reasons.append("a bond names its two walls by id: the wall bonded to, then the wall bonded on it")
        return out
    unknown = [w for w in named if w not in offer.walls]
    if unknown:
        out.reasons.append(f"{shown(unknown[0], 'the wall given')} is not a wall of this part; it has {_id_words(list(offer.walls))}")
        return out
    base, on = named
    given, reasons = _copied_bond(args.get("quantities"), sentence)
    out.reasons += reasons
    text = repair_text(sentence, quote, others)
    tied = tied_measures(text, ties=BOND_TIES)
    read: dict[str, Any] = {}
    words: list[str] = []
    for what in BOND_QUANTITIES[:-1]:
        _bond_value(what, given, text, tied, out, read, words)
    name = given.get("adhesive_name")
    if name is not None and (len(name) > MOST_NAME or _measures(_plain(name), STRESS_UNITS) or _measures(_plain(name), LENGTH_UNITS)):
        out.reasons.append(f"its copy of the adhesive's name is its name alone, without its values, in at most {MOST_NAME} characters")
    if out.reasons:
        return out
    out.walls = [base, on]
    pair = f"{_walls_words([on], sentence, offer)} on {_walls_words([base], sentence, offer)}"
    layer = bool(read) or name is not None or ADHESIVE_SAID.search(text) is not None
    if not layer:
        out.change = {"action": "bond", "walls": [base, on]}
        out.line = f"Bond {pair} face to face, tied directly with no adhesive layer between them"
        return out
    missing = [BOND_WORDS[what] for what in BOND_NEEDS if {"adhesive_thickness": "thickness_mm", "shear_modulus": "shear_modulus_mpa",
                                                             "poisson_ratio": "poisson_ratio"}[what] not in read]
    if missing:
        # a value with a unit that no word ties to what it is ("adhesive: 0.2 mm, 800 MPa, 0.35") is never guessed from its unit or
        # its place: the question says so; it ends on its question mark (a question back is a question, plan-faults.ts)
        untied = sum(len(_measures(text, table)) for table in (LENGTH_UNITS, STRESS_UNITS)) > sum(len(v) for v in tied.values())
        said = (f"no word in it says which of its values is the adhesive's {_listed(missing)}" if untied else
                f"it does not give the adhesive's {_listed(missing)}")
        out.ask = (f"An adhesive layer is bonded only with the values the sentence writes, and {said}. "
                   f"{'What is it' if len(missing) == 1 else 'What are they'}, or should {pair} be bonded directly, with no layer?")
        out.walls = []
        return out
    adhesive = {**({"name": name} if name else {}), **read}
    out.change = {"action": "bond", "walls": [base, on], "adhesive": adhesive}
    called = f" ({name})" if name else ""
    out.line = f"Bond {pair} face to face through an adhesive layer{called} {_listed(words)}"
    return out


def _copied_bond(raw: Any, sentence: str) -> tuple[dict[str, str], list[str]]:
    """A bond's values as the step copies them, by what each is: each one a bond takes, given once, in words of the sentence."""
    given: dict[str, str] = {}
    reasons: list[str] = []
    for item in raw if isinstance(raw, list) else []:
        what = item.get("what") if isinstance(item, dict) else None
        text = item.get("text") if isinstance(item, dict) else None
        if what not in BOND_QUANTITIES:
            reasons.append(f"{shown(what, 'a value given')} is not a value a bond takes; they are {', '.join(BOND_QUANTITIES)}")
        elif not isinstance(text, str) or not text.strip():
            continue  # nothing copied: as if not given
        elif what in given:
            reasons.append(f"it gives the adhesive's {BOND_WORDS[what]} twice")
        elif _squash(text) not in _squash(sentence):
            reasons.append(f"its copy of the adhesive's {BOND_WORDS[what]} is not words of the sentence: a value is copied as the "
                           "sentence writes it")
        else:
            given[what] = text.strip()
    return given, reasons


def _next_id(items: list[dict[str, Any]], prefix: str, also: list[str]) -> str:
    numbers = [int(str(item.get("id"))[1:]) for item in items if re.fullmatch(rf"{prefix}\d+", str(item.get("id")))]
    numbers += [int(ident[1:]) for ident in also if re.fullmatch(rf"{prefix}\d+", ident)]
    return f"{prefix}{max(numbers, default=0) + 1}"


def _parallel(a: list[float], b: list[float]) -> bool:
    across = (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])
    return math.hypot(*a) > 0 and math.hypot(*b) > 0 and math.hypot(*across) <= 1e-9 * math.hypot(*a) * math.hypot(*b)


def _same_point(a: Any, b: list[float]) -> bool:
    """Two points within a micrometre of each other."""
    return isinstance(a, list) and len(a) == 3 and math.dist([float(v) for v in a], b) <= 1e-3


def _key(place: dict[str, Any], pieces: dict[str, dict[str, Any]] | None = None) -> tuple[str, str]:
    """Where an `on` entry holds or loads: its wall and its edge's or hole's id; a piece of a whole edge or hole (ADR-0187) as that edge
    or hole, any other piece (part of one, or of a wall's area) by its own id."""
    if "piece" in place:
        piece = (pieces or {}).get(place["piece"]) or {}
        if "within_mm" not in piece and piece.get("wall") and (piece.get("edge") or piece.get("hole")):
            return piece["wall"], piece.get("edge") or piece["hole"]
        return "piece", str(place["piece"])
    return place.get("wall"), place.get("edge") or place.get("hole")


def _keys(on: list[dict[str, str]], pieces: dict[str, dict[str, Any]] | None = None) -> set[tuple[str, str]]:
    return {_key(p, pieces) for p in on}


def _take(items: list[dict[str, Any]], drop: Callable[[dict[str, Any], list], list | None], emptied: list[str],
          changed: list[str]) -> list[dict[str, Any]]:
    """Each item with what `drop(item, on)` leaves of its `on` (None: the whole item goes); an item left with nothing goes. The ids of
    the items that go are added to `emptied`, those that keep a part to `changed`."""
    kept = []
    for item in items:
        before = list(item.get("on") or [])
        after = drop(item, before)
        if after is None or (before and not after):
            emptied.append(item["id"])
            continue
        if after != before:
            changed.append(item["id"])
            item["on"] = after
        kept.append(item)
    return kept


def _off_edges(on: set[tuple[str, str]], pieces: dict[str, dict[str, Any]], item: dict[str, Any], before: list) -> list:
    """A support's edges, holes and pieces without those named."""
    return [p for p in before if _key(p, pieces) not in on]


def _off_pressed_walls(walls: set[str], item: dict[str, Any], before: list) -> list:
    """A pressure's walls without those named; any other load as it was."""
    return before if item.get("is") != "pressure" else [w for w in before if w not in walls]


def _off_accelerated_walls(walls: set[str], item: dict[str, Any], before: list) -> list:
    """An acceleration's walls without those named; any other load as it was."""
    return before if item.get("is") != "acceleration" else [w for w in before if w not in walls]


def _off_loads(on: set[tuple[str, str]], walls: set[str], pieces: dict[str, dict[str, Any]], item: dict[str, Any], before: list) -> list | None:
    """A pressure's or an acceleration's walls without those named (a piece it presses kept); a force that acts on an edge named, or on
    a wall named, goes whole."""
    if item.get("is") in ("pressure", "acceleration"):
        return [w for w in before if not isinstance(w, str) or w not in walls]
    if item.get("is") == "point force":
        return None if item.get("wall") in walls else before
    hit = any(_key(p, pieces) in on or (p.get("wall") or (pieces.get(p.get("piece")) or {}).get("wall")) in walls
              for p in before if isinstance(p, dict))
    return None if hit else before


def _pieces(setup: dict[str, Any]) -> dict[str, dict[str, Any]]:
    return {c["id"]: c for c in setup.get("pieces") or [] if isinstance(c, dict) and isinstance(c.get("id"), str)}


def _hole_pieces(on: list[dict[str, str]], setup: dict[str, Any], made_ids: list[str]) -> list[dict[str, str]]:
    """A step's `on` as a support holds it: each hole's bore as the setup's piece of that whole hole (ADR-0187), the piece the setup
    has already when it has one, else a new one (C1, C2, ...) added to its `pieces`; an edge as it is."""
    out = []
    for place in on:
        if "hole" not in place:
            out.append(dict(place))
            continue
        pieces = setup.setdefault("pieces", [])
        same = next((c for c in pieces if isinstance(c, dict) and c.get("wall") == place["wall"] and c.get("hole") == place["hole"]
                     and "within_mm" not in c), None)
        if same is None:
            same = {"id": _next_id(pieces, "C", made_ids), "wall": place["wall"], "hole": place["hole"]}
            pieces.append(same)
            made_ids.append(same["id"])
        out.append({"piece": same["id"]})
    return out


def change_part_setup(setup: dict[str, Any], changes: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, list[str]]]]:
    """The changes made in order on a copy of a setup (`anisotropy.part-setup.v1`); the setup given is never changed. Each change says
    what it made, what it emptied (a region, support or load left with nothing, which goes) and what it took a part from:

    - `layup`: a region for each of its 0 degree directions, its walls taken out of every other region; with `completed`, a library
      material completed with stated strengths, that material made one of the setup's own first (in place of one of the same name);
    - `hold`: a support, its edges taken out of every other support (an edge is held one way); held in chosen freedoms with its `freedoms`;
    - `move`: a support that moves its edges a set distance (`moves_mm`), made as a hold is (ADR-0171 amendment 31);
    - `force`: an edge force, in place of a force on the same edges along the same axis;
    - `moment`: an edge moment (ADR-0193 amendment 3), in place of a moment on the same edges about the same axis (ADR-0171 amendment 19);
    - `point force`: a force at a point of one wall, in place of a force at the same point along the same axis;
    - `probe`: a point of a wall where the solve reads the displacement and the plies' stresses, at the heights it names too, unless
      the setup reads that point already (then its heights are added to it);
    - `pressure`: a pressure, its walls taken out of every other pressure;
    - `acceleration`: an acceleration of walls' own mass, its walls taken out of every other acceleration, and each mass fastened on a
      force at its point, in place of a force at the same point (ADR-0171 amendment 22);
    - `criterion`: the criterion;
    - `bond`: two walls bonded face to face (ADR-0204), the wall bonded to first, through the adhesive layer stated or tied directly,
      in place of a bond of the same two walls in either order (ADR-0171 amendment 9);
    - `material`: a ply material the sentence states by its constants, in place of the setup's own of the same name; a `layup` of the
      `stated` material after it takes its id (without one, the setup's only material of its own);
    - `free`, `unload`: the edges out of every support; every force on an edge named (or on a wall named) and the walls named out of every
      pressure; every point force on a wall named. Each is refused when it takes nothing off.

    A new id is one past the highest of its kind, so no id is used again. ChangeRefused for a change that cannot be made."""
    new = copy.deepcopy(setup)
    regions, supports, loads = new.setdefault("regions", []), new.setdefault("supports", []), new.setdefault("loads", [])
    made_ids: list[str] = []
    effects: list[dict[str, list[str]]] = []
    def complete(change: dict[str, Any]) -> str:
        """A library material completed with stated strengths, made a material of the setup's own (in place of one of the same name)."""
        owned = new.setdefault("materials", [])
        own = copy.deepcopy(change["completed"])
        same = next((m for m in owned if isinstance(m, dict) and m.get("name") == own["name"]), None)
        if same is not None:
            ident = same["id"]
            same.clear()
            same.update({"id": ident, **own})
            changed.append(ident)
        else:
            ident = _next_id(setup.get("materials") or [], "M", made_ids)
            owned.append({"id": ident, **own})
            made.append(ident)
            made_ids.append(ident)
        return ident

    def next_region() -> str:
        ident = _next_id(setup.get("regions") or [], "R", made_ids)
        made_ids.append(ident)
        return ident

    stated_id: str | None = None
    f12_said = False  # whether a change of this plan gives Tsai-Wu's interaction term itself
    for index, change in enumerate(changes, start=1):
        made, emptied, changed = [], [], []
        used = part_stack.materials_used(new)
        f12_said = f12_said or change.get("f12_star") is not None
        action = change.get("action")
        if action == "material":
            owned = new.setdefault("materials", [])
            stated = copy.deepcopy(change["material"])
            same = next((m for m in owned if isinstance(m, dict) and m.get("name") == stated["name"]), None)
            if same is not None:
                ident = same["id"]
                same.clear()
                same.update({"id": ident, **stated})
                changed.append(ident)
            else:
                ident = _next_id(setup.get("materials") or [], "M", made_ids)
                owned.append({"id": ident, **stated})
                made.append(ident)
                made_ids.append(ident)
            stated_id = ident
        elif action == "layup":
            walls = {w for region in change["regions"] for w in region["walls"]}
            kept_regions = []
            for region in regions:
                before = list(region.get("walls") or [])
                after = [w for w in before if w not in walls]
                if not after and before:
                    emptied.append(region["id"])
                    continue
                if after != before:
                    changed.append(region["id"])
                    region["walls"] = after
                kept_regions.append(region)
            regions[:] = kept_regions
            material = change["material"]
            if change.get("completed") is not None:
                material = complete(change)
            elif material == STATED:
                owned = [m.get("id") for m in new.get("materials") or [] if isinstance(m, dict)]
                material = stated_id or (owned[0] if len(owned) == 1 else None)
                if material is None:
                    raise ChangeRefused(index, "a layup of the stated material comes after the material step that states it")
            each = change.get("thicknesses_mm") or [change["thickness_mm"]] * len(change["angles"])  # a ply's own (ADR-0171 am. 27)
            plies = [{"material": material, "angle_degrees": angle, "thickness_mm": t} for angle, t in zip(change["angles"], each)]
            if change.get("dataset") is not None:  # the library's dataset on the basis the sentence asks (ADR-0171 amendment 25)
                plies = [{**ply, "dataset": change["dataset"]} for ply in plies]
            for group in change["regions"]:
                ident = _next_id(setup.get("regions") or [], "R", made_ids)
                regions.append({"id": ident, "walls": list(group["walls"]), "plies": copy.deepcopy(plies),
                                "zero_degrees": list(group["zero_degrees"])})
                made.append(ident)
                made_ids.append(ident)
        elif action in part_stack.TOOLS:
            material = complete(change) if change.get("completed") is not None else change["material"]
            if material == STATED:
                material = stated_id
                if material is None:
                    raise ChangeRefused(index, "plies of the stated material come after the material step that states it")
            (part_stack.add_plies if action == "add_plies" else part_stack.change_material)(new, change, material, index, next_region, made, changed)
        elif action in ("hold", "move", "free"):
            on = _keys(change["on"])
            supports[:] = _take(supports, partial(_off_edges, on, _pieces(new)), emptied, changed)
            if action == "free":
                if not emptied and not changed:
                    raise ChangeRefused(index, "no support holds those edges, so there is nothing to free")
            else:
                ident = _next_id(setup.get("supports") or [], "S", made_ids)
                supports.append({"id": ident, "on": _hole_pieces(change["on"], new, made_ids), "holds": change["holds"],
                                 **({"freedoms": list(change["freedoms"])} if change["holds"] == "held" else {}),
                                 **({"moves_mm": list(change["moves_mm"])} if action == "move" else {})})
                made.append(ident)
                made_ids.append(ident)
        elif action == "force":
            on = _keys(change["on"])
            gone = [load["id"] for load in loads if load.get("is") == "edge force" and _keys(load.get("on") or []) == on
                    and _parallel(list(load.get("force_N") or [0, 0, 0]), change["force_N"])]
            emptied += gone
            loads[:] = [load for load in loads if load["id"] not in gone]
            ident = _next_id(setup.get("loads") or [], "L", made_ids)
            loads.append({"id": ident, "is": "edge force", "on": [dict(p) for p in change["on"]], "force_N": list(change["force_N"])})
            made.append(ident)
            made_ids.append(ident)
        elif action == "moment":
            on = _keys(change["on"])
            gone = [load["id"] for load in loads if load.get("is") == "edge moment" and _keys(load.get("on") or []) == on
                    and _parallel(list(load.get("moment_N_mm") or [0, 0, 0]), change["moment_N_mm"])]
            emptied += gone
            loads[:] = [load for load in loads if load["id"] not in gone]
            ident = _next_id(setup.get("loads") or [], "L", made_ids)
            loads.append({"id": ident, "is": "edge moment", "on": [dict(p) for p in change["on"]],
                          "moment_N_mm": list(change["moment_N_mm"])})
            made.append(ident)
            made_ids.append(ident)
        elif action == "point force":
            gone = [load["id"] for load in loads if load.get("is") == "point force" and load.get("wall") == change["wall"]
                    and _same_point(load.get("at_mm"), change["at_mm"]) and _parallel(list(load.get("force_N") or [0, 0, 0]), change["force_N"])]
            emptied += gone
            loads[:] = [load for load in loads if load["id"] not in gone]
            ident = _next_id(setup.get("loads") or [], "L", made_ids)
            loads.append({"id": ident, "is": "point force", "wall": change["wall"], "at_mm": list(change["at_mm"]),
                          "force_N": list(change["force_N"])})
            made.append(ident)
            made_ids.append(ident)
        elif action == "acceleration":  # a wall's own mass is accelerated once: its walls out of every other acceleration (am. 22)
            walls = set(change["walls"])
            loads[:] = _take(loads, partial(_off_accelerated_walls, walls), emptied, changed)
            ident = _next_id(setup.get("loads") or [], "L", made_ids)
            loads.append({"id": ident, "is": "acceleration", "on": list(change["walls"]),
                          "acceleration_m_s2": list(change["acceleration_m_s2"])})
            made.append(ident)
            made_ids.append(ident)
            for mass in change.get("masses") or []:  # a mass fastened on: its mass times the acceleration, at its point
                gone = [load["id"] for load in loads if load.get("is") == "point force" and load.get("wall") == mass["wall"]
                        and _same_point(load.get("at_mm"), mass["at_mm"])]
                emptied += gone
                loads[:] = [load for load in loads if load["id"] not in gone]
                ident = _next_id(setup.get("loads") or [], "L", made_ids)
                loads.append({"id": ident, "is": "point force", "wall": mass["wall"], "at_mm": list(mass["at_mm"]),
                              "force_N": list(mass["force_N"])})
                made.append(ident)
                made_ids.append(ident)
        elif action == "probe":
            probes = new.setdefault("probes", [])
            there = next((p for p in probes if p.get("wall") == change["wall"] and _same_point(p.get("at_mm"), change["at_mm"])), None)
            asked = [dict(h) for h in change.get("heights") or []]
            if there is None:
                ident = _next_id(setup.get("probes") or [], "P", made_ids)
                probes.append({"id": ident, "wall": change["wall"], "at_mm": list(change["at_mm"]), **({"heights": asked} if asked else {})})
                made.append(ident)
                made_ids.append(ident)
            elif asked:  # a point read already reads these heights too
                kept = list(there.get("heights") or [])
                kept += [h for h in asked if h not in kept]
                there["heights"] = kept
                changed.append(there["id"])
        elif action == "pressure":
            walls = set(change["on"])
            loads[:] = _take(loads, partial(_off_pressed_walls, walls), emptied, changed)
            ident = _next_id(setup.get("loads") or [], "L", made_ids)
            loads.append({"id": ident, "is": "pressure", "on": list(change["on"]), "pressure_kPa": change["pressure_kPa"],
                          "pushes_on": change["pushes_on"], **({"distribution": "sine"} if change.get("distribution") == "sine" else {})})
            made.append(ident)
            made_ids.append(ident)
        elif action == "bond":
            connections = new.setdefault("connections", [])
            pair = set(change["walls"])
            gone = [c["id"] for c in connections if isinstance(c, dict) and set(c.get("walls") or []) == pair]
            emptied += gone
            connections[:] = [c for c in connections if not (isinstance(c, dict) and c.get("id") in gone)]
            ident = _next_id(setup.get("connections") or [], "J", made_ids)
            connections.append({"id": ident, "is": "bonded", "walls": list(change["walls"]),
                                **({"adhesive": copy.deepcopy(change["adhesive"])} if change.get("adhesive") else {})})
            made.append(ident)
            made_ids.append(ident)
        elif action == "criterion":
            new["criterion"] = change["criterion"]
            new.pop("f12_star", None)  # Tsai-Wu's interaction term goes with it (ADR-0198 amendment 3)
            if change.get("f12_star") is not None:
                new["f12_star"] = change["f12_star"]
        elif action == "unload":
            on, walls = _keys(change.get("on") or []), set(change.get("walls") or [])
            loads[:] = _take(loads, partial(_off_loads, on, walls, _pieces(new)), emptied, changed)
            if not emptied and not changed:
                raise ChangeRefused(index, "no load acts there, so there is nothing to take off")
        else:
            raise ChangeRefused(index, f"{shown(action, 'the change given')} is not a change of a part's setup")
        gone = part_stack.forget_old(new, used, f12_said) if action in ("layup", *part_stack.TOOLS) else []
        effects.append({**({"forgotten": gone} if gone else {}), "made": made, "emptied": list(dict.fromkeys(emptied)), "changed": [c for c in dict.fromkeys(changed) if c not in emptied]})
    return new, effects


REPLACED = {"layup": "the layup", "hold": "the support", "move": "the support", "force": "the force", "point_force": "the force", "moment": "the moment",
            "pressure": "the pressure", "acceleration": "the acceleration of those walls",
            "material": "the stated material of that name", "bond_walls": "the bond of those two walls"}


def _replaced_words(tool: str, effect: dict[str, list[str]]) -> str:
    """What a change takes the place of, after its line, in plain words: the setup's ids (R1, S1, L1) stay in the step's change
    (`effect`), out of the line the engineer reads (ADR-0171 amendment 1). A step that frees or unloads says what goes in its own line."""
    if tool not in REPLACED or not (effect["emptied"] or effect["changed"]):
        return ""
    return f"; it replaces {REPLACED[tool]} there before"


# ===================================================================================================== the checks before a plan is kept

def _unheld_along(setup: dict[str, Any], offer: Offer, planned: list[tuple]) -> list[str]:
    """Why the plan's loads would move the part without bound (ADR-0169 amendment 18): an axis of the part that no support holds a
    translation along, while the plan's forces push the part along it. A panel simply supported free in its plane, or held out of it
    alone, is held along its walls' normal only, so a squeeze on one end must be met on the other: the same load, opposite, there, or
    that end held along the load. A support that holds a translation in a direction of its own (a simple support, a symmetry plane, a
    wall lying along no axis) is taken to hold every axis, so the check never refuses what the solve would take."""
    if not setup.get("supports"):
        return []  # a part held nowhere is the check's to answer (ADR-0169 amendment 17)
    held: set[int] = set()
    for support in setup.get("supports") or []:
        holds = support.get("holds")
        if holds == "held":
            held |= {AXES.index(f) for f in support.get("freedoms") or [] if f in AXES}
        elif holds == SIMPLY_FREE:
            for entry in support.get("on") or []:
                wall = offer.walls.get(entry.get("wall")) if isinstance(entry, dict) else None
                axis = _axis_of(wall.normal) if wall is not None else None
                held |= {AXES.index(axis[1])} if axis is not None else {0, 1, 2}
        else:
            return []
    if len(held) == 3:
        return []
    total = [0.0, 0.0, 0.0]
    size = 0.0
    for load in setup.get("loads") or []:
        if load.get("is") in ("edge force", "point force"):
            force = [float(v) for v in load.get("force_N") or [0, 0, 0]]
            total = [a + b for a, b in zip(total, force)]
            size += math.sqrt(sum(v * v for v in force))
    reasons = []
    for k in sorted({0, 1, 2} - held):
        if size == 0 or abs(total[k]) <= 1e-9 * size:
            continue
        steps = [index for index, tool, typed, _, _ in planned if tool in ("force", "point_force") and typed is not None
                 and typed.change and abs(float((typed.change.get("force_N") or [0, 0, 0])[k])) > 0]
        where = f"step {steps[0]}: " if steps else ""
        reasons.append(f"{where}no support holds the part along {AXES[k]}, and the loads push it {_number_words(Decimal(repr(abs(total[k]))))} N "
                       f"along {'+' if total[k] > 0 else '-'}{AXES[k]} in all, so it would move without bound: a panel squeezed or "
                       f"pulled along {AXES[k]} on one end carries the same load, opposite, on its other end (a second force step on "
                       f"that end, quoting the same words), or that end is held along {AXES[k]} too")
    return reasons


def _owners(planned: list[tuple], effects: list[dict[str, list[str]]]) -> dict[str, int]:
    """Which step a problem of the check is about: the ids each step made (a bond's aside), the walls each layup gives a layup, and the
    criterion."""
    owners: dict[str, int] = {}
    changed = [entry for entry in planned if entry[2] is not None]
    for (index, tool, typed, *_), effect in zip(changed, effects, strict=True):
        if tool == "bond_walls":
            continue  # where two bonded walls lie is the drawing's: a problem of it is asked back before the solve, never refused
        for ident in effect["made"]:
            owners[ident] = index
        if tool in ("layup", *part_stack.TOOLS):
            for wall in typed.walls:
                owners[wall] = index
        if tool == "criterion":
            owners["criterion"] = index
        if tool == "material":
            for ident in effect["changed"]:
                owners[ident] = index
    return owners


def not_ready_question(check: dict[str, Any], run: str = "solve") -> str:
    """The question asked back for a solve (or a design, ADR-0174, or a repair, ADR-0176) the setup is not ready for, in the check's own
    words: its first problems and how many more."""
    problems = [str(p.get("says", "")).rstrip(".") for p in check.get("problems") or [] if isinstance(p, dict)]
    problems = [p[0].lower() + p[1:] if p[:1].isupper() and (p[1:2].islower() or p[:2] == "A ") else p for p in problems]  # "The setup …", not "W1 …"
    listed = "; ".join(problems[:NOT_READY_LISTED])
    more = len(problems) - NOT_READY_LISTED
    if more > 0:
        listed += f"; and {more} more"
    doing = {"design": "design its layup", "repair": "work the repair", "buckling": "find its buckling",
             "damage": "work the damaged part", "progressive": "follow its plies to failure"}.get(run, "solve")
    before = "first" if run == "damage" else f"before the {'solve' if run == 'progressive' else run}"
    return f"The setup is not ready to {doing}: {listed}. What should be added {before}?"


def buckling_setup(setup: dict[str, Any]) -> dict[str, Any]:
    """The setup a buckling step solves (ADR-0171 amendment 11): the setup as the plan leaves it, with its analysis set to buckling and
    the lowest factors found; the page sends it so, and keeps its own setup static."""
    return {**setup, "analysis": "buckling", "modes": BUCKLING_MODES}


_BARE_BEFORE = re.compile(r"(?<![\w./-])(\d+(?:\.\d*)?|\.\d+)\s+$")


def _shared_energies(plain: str) -> dict[str, set[tuple[Decimal, str, float]]]:
    """The fracture energies said once for more than one way the fibre or the matrix fails (`SHARED_ENERGIES`), each by the setup's key.
    A value with no unit takes the last one's of its list. Words with one way only are the labels' own (`ENERGY_LABELS`) where the way
    stands before the value; here they are read where it stands after ("0.3 kJ/m^2 for the matrix in tension")."""
    found: dict[str, set[tuple[Decimal, str, float]]] = {}
    taken: list[tuple[int, int]] = []
    for pattern in SHARED_ENERGIES:
        for first in pattern.finditer(plain):
            if not _ENERGY_SAID.search(plain, 0, first.end()):
                continue  # "100 N/mm for the fibre in compression" is a load across a width unless energies are spoken of
            fibre, said = first["of"].startswith("fib"), first
            while said is not None:
                start, end = said.span("values")
                if any(start < e and b < end for b, e in taken):
                    break  # these values are already another phrase's
                ways = list(dict.fromkeys(("tension" if way.startswith("tens") else "other") for way in re.findall(_WAY, said["ways"])))
                plain_numbers = ENERGY_UNIT.sub(lambda m: " " * len(m.group()), said["values"])  # a unit's own "2" is no value
                values = [(Decimal(n.group()), ENERGY_UNIT.match(said["values"], n.end())) for n in re.finditer(_ENERGY_NUMBER, plain_numbers)]
                if (fibre and "shear" in said["ways"]) or not values or values[-1][1] is None or len(values) not in (1, len(ways)):
                    break
                taken.append((start, end))
                for way, (number, unit) in zip(ways, values if len(values) > 1 else values * len(ways)):
                    name, factor = ENERGY_UNITS[(unit or values[-1][1]).lastgroup]
                    key = ("fibre_tension_kj_m2" if way == "tension" else "fibre_compression_kj_m2") if fibre else (
                        "matrix_mode_one_kj_m2" if way == "tension" else "matrix_mode_two_kj_m2")
                    found.setdefault(key, set()).add((number, name, float(number * factor)))
                said = MORE_OF_IT.match(plain, said.end())
    return found


_ENERGY_OF = {"F1t": "fibre_tension_kj_m2", "F1c": "fibre_compression_kj_m2", "F2t": "matrix_mode_one_kj_m2", "F2c": "matrix_mode_two_kj_m2"}
_BOTH_WAYS = re.compile(r"\b(?:same|equal|identical|alike|both)\s+(?:in|for|under)\s+(?:both\s+)?(?:tension|compression)\s+(?:and|or)\s+(?:in\s+)?(?:tension|compression)\b")
_ENERGIES_SAID = re.compile(r"\benerg(?:y|ies)\b|\btoughness(?:es)?\b")


def _split_energies(plain: str, whole: list[tuple[int, int, str, str]], unit_of_list: Callable[[int, int], tuple[str, Decimal] | None]) -> dict[str, set]:
    """The toughnesses whose name is split about their values, as a strength's is (`_split_runs`, ADR-0171 amendment 35): "fibre 90 kJ/m^2 in
    tension and 70 in compression". `whole` are the ones a full name has read, by where each stands."""
    if not _ENERGIES_SAID.search(plain):
        return {}
    tokens: list[tuple[int, int, str, Any]] = []
    units: dict[int, tuple[str, Decimal] | None] = {}
    for m in _HALVES.finditer(plain):
        half = str(m.lastgroup)
        tokens.append((m.start(), m.end(), half[0], half[1]))
    for m in _STRESS_NUMBER.finditer(plain):
        own = ENERGY_UNIT.match(plain, m.end(1))
        end = own.end() if own else m.end(1)
        units[m.start(1)] = ENERGY_UNITS[own.lastgroup] if own else unit_of_list(m.start(1), end)
        tokens.append((m.start(1), end, "n", (Decimal(m.group(1)), str(m.start(1)))))
    tokens = sorted([t for t in tokens if not any(at <= t[0] < end for at, end, _, _ in whole)] + whole, key=lambda one: one[0])
    out: dict[str, set] = {}
    for one in _split_runs(plain, tokens, "strength", 0, _BETWEEN_ENERGIES):
        unit = units[int(one.unit)]
        if unit is not None:
            out.setdefault(_ENERGY_OF[one.what], set()).add((one.number, unit[0], float(one.number * unit[1])))
    if not out and _BOTH_WAYS.search(plain):  # one value for the fibre and one for the matrix, "the same in tension and compression"
        said_at = min(m.start() for m in _ENERGIES_SAID.finditer(plain))
        for one in _split_runs(plain, [t for t in tokens if t[2] != "w"], "modulus", said_at, _BETWEEN_ENERGIES):
            unit = units[int(one.unit)]
            for way in "tc" if unit is not None else "":
                out.setdefault(_ENERGY_OF[f"F{one.what[1]}{way}"], set()).add((one.number, unit[0], float(one.number * unit[1])))
    return out


def stated_energies(sentence: str) -> tuple[dict[str, tuple[Decimal, str, float]], list[str]]:
    """The plies' fracture energies the sentence writes (ADR-0171 amendment 31), read by fixed patterns and never by the model: each
    by the label that says which it is (`ENERGY_LABELS`), a number right after it and an energy's unit, its own or the one after the
    last value of the list it stands in ("Gft 80, Gfc 100, Gmt 0.3 and Gmc 0.8 kJ/m^2"); the number and the unit as written and the
    value in kJ/m^2 by the fixed table (`ENERGY_UNITS`). And why they are not taken as written: one written twice with two values."""
    plain = _plain(sentence)

    def unit_after(end: int) -> tuple[str, Decimal] | None:
        while True:
            own = ENERGY_UNIT.match(plain, end)
            if own:
                return ENERGY_UNITS[own.lastgroup]
            gap = _LIST_GAP.match(plain, end)
            label = next((m for m in (pattern.match(plain, gap.end()) for pattern in ENERGY_LABELS.values()) if m), None) if gap else None
            value = _VALUE.match(plain, label.end()) if label else None
            if value is None:
                return None
            end = value.end()

    def unit_of_list(start: int, end: int) -> tuple[str, Decimal] | None:
        """An energy's unit said once for the list, in its heading or after it ("Fracture energies in kJ/m^2: ...")."""
        said = _unit_of_list(plain, start, end, lambda text: own.lastgroup if (own := ENERGY_UNIT.fullmatch(text)) else None, _ENERGIES_SAID)
        return ENERGY_UNITS[said] if said else None

    shared = _shared_energies(plain)
    found: dict[str, tuple[Decimal, str, float]] = {}
    reasons: list[str] = []
    reads: dict[str, set] = {}
    whole: list[tuple[int, int, str, str]] = []  # where each one read by its whole name stands
    for key, pattern in ENERGY_LABELS.items():
        read = reads[key] = set(shared.get(key, ()))
        for label in pattern.finditer(plain):
            value = _VALUE.match(plain, label.end())
            unit = (unit_after(value.end()) or unit_of_list(label.start(), value.end())) if value else None
            if value is None:  # "88 fibre tension" under a heading that says the unit
                before = _BARE_BEFORE.search(plain, 0, label.start())
                value, unit = before, unit_of_list(before.start(), label.end()) if before else None
            if unit is not None:
                read.add((Decimal(value.group(1)), unit[0], float(Decimal(value.group(1)) * unit[1])))
                own = ENERGY_UNIT.match(plain, value.end(1))
                whole.append((min(label.start(), value.start(1)), max(label.end(), own.end() if own else value.end(1)), "f",
                              next(short for short, long in _ENERGY_OF.items() if long == key)))
    if any(not read for read in reads.values()):
        for key, split in _split_energies(plain, whole, unit_of_list).items():
            if not reads[key]:
                reads[key] = split
    for key, read in reads.items():
        if len({f"{entry[2]:.6g}" for entry in read}) == 1:  # one value, written in two units or twice
            read = {sorted(read, key=lambda entry: (entry[1], entry[0]))[0]}
        if len(read) > 1:
            reasons.append(f"the sentence writes the {ENERGY_WORDS[key]} fracture energy more than once, with different values")
        elif read:
            found[key] = read.pop()
    return found, reasons


def _ply_materials(setup: dict[str, Any]) -> list[str]:
    """The materials of the setup's plies, each once, a sandwich core's layer aside."""
    return list(dict.fromkeys(str(ply.get("material")) for region in setup.get("regions") or [] if isinstance(region, dict)
                              for ply in region.get("plies") or [] if isinstance(ply, dict) and "core" not in ply and ply.get("material")))


def _material_name(ident: str, setup: dict[str, Any], offer: Offer) -> str:
    """A ply material by the name an engineer knows it by: the library's, or the name the setup's own material was stated with."""
    own = next((m for m in setup.get("materials") or [] if isinstance(m, dict) and m.get("id") == ident), None)
    if own is not None:
        return str(own.get("name") or "the stated ply material")
    return str((offer.materials.get(ident) or {}).get("name") or ident)


def moved_supports(setup: dict[str, Any]) -> list[dict[str, Any]]:
    """The setup's supports that move their edges a set distance."""
    return [s for s in setup.get("supports") or [] if isinstance(s, dict) and any(s.get("moves_mm") or [])]


def following(setup: dict[str, Any], sentence: str, written: str | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """What a progressive step adds to the setup the plan leaves, as the page sends it to the solve (ADR-0171 amendment 31), or the
    question asked back in its place. A part with a support that moves is pulled by it, its plies softened by their fracture energies
    (the crack band; ADR-0205 amendment 3); with loads to raise, the ply discount, or the crack band where the sentence asks for it or
    writes the energies. The energies are the sentence's (`stated_energies`), all four or none, for the plies' one material; with none
    written, the library's published ones, which the setup's check answers for. `shown_in` names the units the answer is also shown
    in where the engineer wrote the move in inches (`written`) or, with no move in the plan, the sentence writes inches or pounds."""
    energies, reasons = stated_energies(sentence)
    if reasons:
        return None, f"{reasons[0][0].upper()}{reasons[0][1:]}: which is it, with its unit ({ENERGY_UNITS_SAID})?"
    missing = [ENERGY_WORDS[key] for key in ENERGY_LABELS if key not in energies]
    if energies and missing:
        return None, (f"The sentence gives the fracture energy of {_listed([ENERGY_WORDS[k] for k in ENERGY_LABELS if k in energies])} and "
                      f"not of {_listed(missing)}: a ply softens by all four. What {'is it' if len(missing) == 1 else 'are they'}, with "
                      f"{'its' if len(missing) == 1 else 'their'} unit ({ENERGY_UNITS_SAID})?")
    pulled = bool(moved_supports(setup))
    law = "crack band" if pulled or energies or CRACK_BAND_ASKED.search(_plain(sentence)) or TOUGHNESS.search(sentence) else "ply discount"
    adds: dict[str, Any] = {"analysis": "progressive"}
    said = "the library's published energies for its material"
    if law == "crack band":
        adds["law"] = "crack band"
        materials = _ply_materials(setup)
        if energies and len(materials) > 1:
            return None, ("The plies are of more than one material, and the sentence writes one set of fracture energies: which material "
                          "are they of?")
        if energies:
            adds["fracture_energies"] = [{"material": materials[0], **{key: energies[key][2] for key in ENERGY_LABELS}}] if materials else []
            said = "as the sentence writes them: " + ", ".join(
                f"{ENERGY_WORDS[key]} {_written(energies[key][0])} {energies[key][1]}"
                + ("" if energies[key][1] in ("kJ/m^2", "N/mm") else f" ({_number_words(Decimal(repr(energies[key][2])))} kJ/m^2)")
                for key in ENERGY_LABELS)
    plain = _plain(sentence)
    inches = written.endswith(" in") if written else bool(re.search(r"\d\s*(?:in\b|inch)|\b(?:lbf|lbs?|kips?|psi|ksi|msi)\b", plain))
    return {"setup": adds, "law": law, "pulled": pulled, "energies": said,
            "shown_in": {"force": "lbf", "length": "in"} if inches else None}, None


def energies_question(check: dict[str, Any], setup: dict[str, Any], offer: Offer) -> str | None:
    """The question asked back where the setup's check finds a ply material with no fracture energies known (its problem on
    `fracture_energies`), in the server's words, naming each material as an engineer knows it; None where it finds none."""
    if not any(isinstance(p, dict) and p.get("where") == "fracture_energies" and "none are known" in str(p.get("says")) for p in check.get("problems") or []):
        return None
    names = _listed([_material_name(m, setup, offer) for m in _ply_materials(setup)])
    return (f"Following the plies to failure softens each ply by its fracture energies, and none are known for {names}. What are its four "
            f"fracture energies, each with its unit ({ENERGY_UNITS_SAID}): fibre tension, fibre compression, matrix tension (mode I) "
            "and matrix shear (mode II)?")


def progressive_line(follows: dict[str, Any]) -> str:
    """A progressive step's line: what it finds, pulled by a move or with its loads raised, then what its law rests on and leaves out."""
    basis = PROGRESSIVE_BASIS[follows["law"]].format(energies=follows["energies"])
    shown = "; forces also in lbf and moves in inches" if follows["shown_in"] and follows["pulled"] else ""
    return f"{LINES['pull' if follows['pulled'] else 'raise']}{shown}. {basis}"


def buckling_line() -> str:
    """A buckling step's line: what it finds, then what linear buckling of the part as drawn does not establish."""
    return f"{LINES['buckling'].format(modes=BUCKLING_MODES)}. {BUCKLING_BASIS}"


def study_line(check: dict[str, Any], probed: bool = False) -> str:
    """The study's line (ADR-0189 amendment 2): the solve on three meshes and how far each value settled, then the solve's basis."""
    criterion = str(check.get("criterion") or "max_stress")
    words = CRITERION_WORDS.get(criterion, criterion.replace("_", " "))
    return f"{LINES['study'].format(read=' and every value read at a point' if probed else '')}. {STUDY_BASIS.format(criterion=words)}"


def solve_line(check: dict[str, Any], changed: bool = True, probed: bool = False) -> str:
    """The solve's line: what it gives, then its basis in two short sentences, the criterion the setup's check says the solve takes (the
    one stated, or the engine's default) and what a static, linear solve does not establish. A plan that changes nothing before it
    says it solves the setup as it stands; one whose setup reads points says it gives how far they move."""
    criterion = str(check.get("criterion") or "max_stress")
    words = CRITERION_WORDS.get(criterion, criterion.replace("_", " "))
    line = LINES["solve probes"] if probed and changed else LINES["solve" if changed else "solve as it stands"]
    return f"{line}. {SOLVE_BASIS.format(criterion=words)}"


def check_note(check: dict[str, Any]) -> str:
    """Why the setup's check stops a plan at its check step, in the check's own words."""
    return ("; ".join(str(p.get("says", "")) for p in check.get("problems") or [] if isinstance(p, dict)) or "the setup is not ready")[:MAX_NOTE]


def _second_run(first: str | None, then: str) -> str:
    """Why a plan holds one run: one solve, one design or one repair, never two of them."""
    if first == then:
        return {"solve": "the plan solves the part once", "design": "the plan designs the layup once", "study": "the plan studies the mesh once",
                "cases": "the plan solves one list of cases; another list is asked in a sentence of its own",
                "repair": "the plan works one repair; another is asked in a sentence of its own",
                "buckling": "the plan finds the part's buckling once",
                "damage": "the plan works one damaged place; another is asked in a sentence of its own",
                "progressive": "the plan follows the part to failure once"}[then]
    if "damage" in (first, then):
        return ("a damaged part is solved undamaged, damaged and with its patch in one run, so the plan holds no other solve, study, design or "
                "repair beside it")
    if "progressive" in (first, then):
        return "a progressive step solves the part and then follows its plies to failure, so the plan holds no other run beside it"
    if "buckling" in (first, then):
        return "a buckling step solves the part and then finds its buckling, so the plan holds no other run beside it"
    if {first, then} == {"solve", "study"}:
        return "a study solves the part on three meshes, so the plan holds no solve beside it"
    if "cases" in (first, then) and "repair" not in (first, then):
        return "cases solve the part once for each value, so the plan holds no other solve, study or design beside them"
    if "repair" in (first, then):
        return "a repair begins with its own solve of the part as set up, so the plan holds no solve or design beside it"
    return "a design ends with its own solve, which checks it, so the plan holds no solve beside it"


ZERO_SAID = re.compile(r"(?<![\d.])0\s*(?:°|º|deg\w*)|\bzero\s+deg\w*")


def _zero_read(quote: str, typed: list["Typed | None"], offer: Offer) -> bool:
    """Whether words left unread name 0 degrees along a direction that a kept layup step set: "with 0 deg along the chord" beside a
    layup whose 0 degrees lie along the part's chord."""
    if not ZERO_SAID.search(_plain(quote)):
        return False
    set_along = [r["zero_degrees"] for t in typed if t is not None and t.change and t.change.get("action") == "layup"
                 for r in t.change.get("regions") or [] if isinstance(r.get("zero_degrees"), list)]
    return any(d["vector"] is not None and any(_parallel(d["vector"], v) and _dot(d["vector"], v) > 0 for v in set_along)
               and _direction_named(ident, quote, offer) for ident, d in offer.directions.items())


_UNIT_ASKED = re.compile(r"\b(?:what|which)\s+units?\b|\b(?:mm|millimet\w+|in|inch\w*|mils?)\s+or\s+(?:in\s+)?(?:mm|millimet\w+|inch\w*|mils?)\b")


def unit_given(question: str, sentence: str) -> str | None:
    """The length a question back asks the unit of, where the sentence writes that number with a unit each time; None otherwise (ADR-0237 amendment 11)."""
    from . import damage_form
    if _UNIT_ASKED.search(_plain(question)) is None:
        return None
    message = damage_form.read_message(sentence)
    return next((f"{m.number} {m.unit}" for m in message.measured if m.unit != "%" and m.number not in message.bare
                 and re.search(rf"(?<![\d.]){m.number}(?![\d.]*\d)", _plain(question))), None)


def check_part_plan(raw: dict[str, Any], sentence: str, offer: Offer, checker: Checker) -> Checked:
    """A part's plan judged against the sentence, the map and the setup it was worked out on (see the module). A question asked back
    stands alone, with no step; otherwise every check must pass, or the plan is not kept and each reason says which step failed and why."""
    service = raw.get("service")
    if service is not None and service not in part_services.BY_ID:
        out = Checked()
        out.reasons.append(f"{shown(service, 'the service given')} is not a service on offer; they are {', '.join(part_services.SERVICE_IDS)}")
        return out
    if service is not None and not part_services.BY_ID[service].available:
        words = part_services.unavailable_words(service)
        return Checked(reasons=[words], said=words, final=True)
    from . import part_damage_plan as damaged_part
    # a question back may name the ends on offer by where the file puts them ("the end at x = 0 mm or the end at x = 400 mm?"), and any
    # number the view showed by the word it names it by ("the hole of 16 mm", ADR-0139 amendment 1)
    # The view read here is the one with no past job in it (ADR-0222 amendment 5): a number only a past job wrote is not one the
    # question may write, so a question back can carry nothing of a past job's setup.
    # (an edge's or a hole's own group, amendment 20, is not text a question may copy: its sizes stand in the view by their words)
    ends = " ".join(group.words for group in offer.groups.values() if not group.id.startswith(("edge-", "hole-")))
    if "change_damaged" in tools_on_offer(offer) and isinstance(raw.get("question"), str):
        from . import damage_form
        ends += " " + damage_form.numbers_to_ask_with(raw["question"], offer)
    out, steps = _opened(raw, sentence, ends, shown_numbers(part_view(sentence, offer)))
    material_asked = material_question(sentence, offer)
    if material_asked is not None:  # in the server's words, whatever the model planned or asked (ADR-0171 amendment 5)
        return Checked(question=material_asked, unread=out.unread)
    if steps is None:
        if out.question and "layup" in tools_on_offer(offer):  # in the server's words where it asks how thick (ADR-0171 amendment 29)
            out.question = thicker_question(sentence, out.question, "design" in tools_on_offer(offer)) or out.question
        if out.question and "change_damaged" in tools_on_offer(offer) and (size := unit_given(out.question, sentence)) is not None:
            out.reasons.append(f"the question back asks the unit of a number the sentence writes with its unit: {size}. Plan it as written, and ask nothing of it")
            out.question = None
            return out
        sizes = damaged_part.patch_alone(sentence, offer) if out.question else None
        if sizes is not None:  # "use 2 steps" beside a damaged part is of its patch: planned, not asked back (ADR-0237)
            out.question = None
            out.reasons.append(f"the question back asks what the page shows: the sentence says only \"{sizes}\", a size of the step patch of the part "
                               "shown as damaged. Plan that change alone, and ask nothing")
            out.asking = f"Should the step patch of the damaged part have {sizes}?"
        return out
    if "coupon" in tools_on_offer(offer) and any(isinstance(step, dict) and step.get("tool") == "coupon" for step in steps):
        return _coupon_plan(out, steps, sentence, offer)
    root = root_of(sentence, offer)
    root_group = root[1] if root and root[0] == "named" else None
    planned: list[tuple[int, str, Typed | None, str, str | None]] = []  # (step, tool, its typed change, its quote, its question)
    solved_at: int | None = None  # the plan's one run: its solve, or the design or the repair in its place (ADR-0174, ADR-0176)
    run_tool: str | None = None
    design: DesignRead | None = None
    repair: RepairRead | None = None
    damage: damaged_part.DamageRead | None = None
    cases: CasesRead | None = None
    quotes = [s.get("quote") if isinstance(s, dict) and isinstance(s.get("quote"), str) else "" for s in steps]
    stated: dict[str, Any] | None = None  # the ply material a material step states, for a layup after it
    bond_asked: str | None = None  # an adhesive's values a bond needs and the sentence does not give, asked back (ADR-0171 amendment 9)
    # a buckling load asked for with no size given is found on a reference load (amendment 16), as is a load at which the first ply
    # fails, asked of a static check (amendment 19)
    tools = {s.get("tool") for s in steps if isinstance(s, dict)}
    # the form of a change to the damaged part shown is the plan's run too, unless another is planned or the stage works no damage (ADR-0237 amendment 10)
    reworks = "change_damaged" in tools and not tools & set(RUNS) and (offer.stage_tools is None or "damage" in offer.stage_tools)
    if "change_damaged" in tools:
        steps = sorted(steps, key=lambda s: {"change_damaged": 1, "answer": 3}.get(s.get("tool"), 2 if s.get("tool") in RUNS else 0) if isinstance(s, dict) else 0)
        quotes = [s.get("quote") if isinstance(s, dict) and isinstance(s.get("quote"), str) else "" for s in steps]
        tools |= {"damage"} if reworks else set()
    form_used: list[Decimal] = []
    warned: list[str] = []  # doubts of the wording of a change to the damaged part, shown on the plan (ADR-0237 amendment 11)
    finds_load = ("buckling" if "buckling" in tools and BUCKLING_ASKED.search(_plain(sentence))
                  else "failure" if tools & {"solve", "study"} and FAILURE_LOAD_ASKED.search(_plain(sentence))
                  else "carried" if "damage" in tools and damaged_part.CARRIES_ASKED.search(_plain(sentence)) else None)
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in tools_on_offer(offer):
            refuse(f"{shown(tool, 'the tool given')} is not a tool on offer here; the tools are {', '.join(tools_on_offer(offer))}")
            continue
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool == "change_damaged":
            from . import damage_form
            form = damage_form.read(args, sentence, offer, stated, reworks)
            for reason in form.reasons:
                refuse(reason)
            if form.reasons:
                out.asking = out.asking or form.asking
                continue
            if form.ask is not None:
                bond_asked = bond_asked or form.ask
                continue
            form_used = form.used
            warned += form.warnings.values()
            planned += [(index, name, typed, quote, None) for name, typed in form.typed]
            if reworks:
                solved_at, run_tool, damage = index, "damage", form.damage
                planned.append((index, "damage", None, quote, None))
            elif not form.typed:
                refuse("it changes no ply, and this plan works no damage")
            continue
        if tool in RUNS:
            if solved_at is not None:
                refuse(_second_run(run_tool, tool))
                continue
            solved_at, run_tool = index, tool
            if tool == "design":
                design = _design_read(args, sentence, offer, quote)
                for reason in design.reasons:
                    refuse(reason)
                if design.reasons:
                    continue
            if tool == "cases":
                cases = _cases_read(args, sentence, offer, quote)
                for reason in cases.reasons:
                    refuse(reason)
                if cases.reasons:
                    continue
            if tool == "buckling" and not BUCKLING_ASKED.search(_plain(sentence)):
                refuse("the sentence asks for no buckling: a buckling step stands on the sentence's own words for it, such as "
                       "\"buckle\" or \"buckling load\"")
                continue
            if tool == "progressive" and not PROGRESSIVE_ASKED.search(_plain(sentence)) and not past_first_ply(sentence):
                refuse("the sentence asks for no failure past the first ply: a progressive step stands on the sentence's own words "
                       "for it, such as \"ultimate load\", \"peak load\", \"progressive failure\" or \"load against displacement\"")
                continue
            if tool == "repair":
                repair = _repair_read(args, sentence, offer, quote, quotes[:index - 1] + quotes[index:])
                for reason in repair.reasons:
                    refuse(reason)
                if repair.reasons:
                    continue
            if tool == "damage":
                damage = damaged_part.read_step(args, sentence, offer, quote, quotes[:index - 1] + quotes[index:])
                for reason in damage.reasons:
                    refuse(reason)
                if damage.reasons:
                    continue
            planned.append((index, tool, None, quote, None))
            continue
        if tool == "answer":
            question = args.get("question")
            if run_tool == "repair" and isinstance(question, str) and (VERDICT_ASKED.search(_plain(question))
                                                                       or ELASTIC_ASKED.search(_plain(question))):
                continue  # a verdict asked of the repair, in its words or in others: its line answers it (ADR-0176), and no step asks it
            if run_tool == "damage" and isinstance(question, str) and damaged_part.ANSWERED.search(_plain(question)):
                continue  # the loads side by side, what fails first and the patch are the run's own answer (ADR-0237)
            reason = _question_reason(question, sentence)
            if reason:
                refuse(reason)
            elif run_tool == "damage":
                refuse("a damaged part's run answers with the loads the part carries undamaged, damaged and repaired, what fails first and "
                       "the patch; another result is read from a solve of its own, asked in a sentence of its own")
            elif solved_at is None:
                refuse("an answer reads the result of the solve, so it comes after the solve (or the design or the repair, which each "
                       "solve the part)")
            else:
                planned.append((index, tool, None, quote, args["question"].strip()))
            continue
        if solved_at is not None:
            refuse("a change after the solve would not be in it: the changes come before the solve")
            continue
        if tool == "material" and _strengths_alone(args) and any(
                isinstance(s, dict) and s.get("tool") in ("layup", "change_material") and isinstance(s.get("args"), dict)
                and isinstance(s["args"].get("material"), str) and library_partial(s["args"]["material"]) is not None for s in steps):
            continue  # the strengths a library material lacks, stated: the layup of that material reads them from the sentence itself
        typed = (_bond(args, sentence, offer, quote, quotes[:index - 1] + quotes[index:]) if tool == "bond_walls"
                 else _typed(tool, args, sentence, offer, stated, reference=finds_load, quote=quote,
                             strengths="damage" in tools))
        if typed.ask is not None and not typed.reasons:
            bond_asked = bond_asked or typed.ask
            continue
        if tool == "material" and not typed.reasons:
            stated = typed.change["material"]
        if not typed.reasons and root_group is not None and typed.groups:
            said = {m.group(1) for m in ROOT_WORDS.finditer(_plain(quote))}
            span_axis = AXES[offer.span]
            tip_group = f"end-{span_axis}-{'high' if root_group.endswith('low') else 'low'}"
            for word, group in (("root", root_group), ("tip", tip_group)):
                if word in said and group not in typed.groups:
                    typed.reasons.append(f"the sentence puts the {word} at {offer.groups[group].words}, and the step's edges are not there")
        if not typed.reasons and typed.said.get("turned") and any(t is not None and t.change["action"] in ("layup", *part_stack.TOOLS) and set(t.walls) & set(typed.walls) for _, _, t, _, _ in planned):
            typed.reasons.append("a layup step that turns some of a wall's plies is worked out from the layup it has now, so it comes before any other step on that wall's plies")
        for reason in typed.reasons:
            refuse(reason)
        if not typed.reasons:
            planned.append((index, tool, typed, quote, None))

    if offer.clicks and not out.reasons and bond_asked is None:  # each step on the place its words point at (ADR-0255)
        off, disagree = _off_clicks(planned, sentence, offer, damage, repair, steps)
        out.reasons += off
        if disagree is not None:  # the words and the click name different places: asked at once, never turned to one of them by a second try
            out.reasons.append("the places clicked and the words name different places")
            out.asking, out.ask_now = disagree, True
        elif out.reasons:
            out.asking = part_clicks.asked_again(offer.clicks)
    elif offer.clicks and any("which way" in reason or "points along" in reason for reason in out.reasons):
        out.asking = part_clicks.asked_again(offer.clicks)
    total = len(planned) + (1 if solved_at is not None else 0)  # the check the software adds before the solve
    if total > MAX_STEPS:
        out.reasons.append(f"the plan has {total} steps with the check the software adds; a plan has at most {MAX_STEPS}")
    listed = list(out.unread)
    # words naming the 0 degree direction a kept layup step set are read, whatever the model listed (ADR-0171 amendment 20)
    out.unread = [u for u in out.unread if not _zero_read(str(u.get("quote") or ""), [entry[2] for entry in planned], offer)]
    # and words naming the strength basis a kept layup step took its dataset on (ADR-0171 amendment 25)
    out.unread = [u for u in out.unread if not _basis_read(str(u.get("quote") or ""), [entry[2] for entry in planned])]
    if run_tool == "progressive":  # the fracture energies the sentence writes are read by the server itself (ADR-0171 amendment 31)
        out.unread = [u for u in out.unread if not stated_energies(str(u.get("quote") or ""))[0]]
    out.reasons += run_leaves_out(out.unread, ran=solved_at is not None, changes=any(entry[2] is not None for entry in planned),
                                  refused=bool(out.reasons))
    if out.reasons:
        return out
    if bond_asked is not None:  # in the server's words, once, as a material's constants are (ADR-0171 amendment 5)
        return Checked(question=bond_asked, unread=out.unread)
    # as a coupon's (ADR-0144 amendment 31): a repair's line answers its verdict and a study's line how far its values can be trusted
    left = asked_unplanned(sentence, quotes_of(steps), listed,
                           {"repair": (VERDICT_ASKED, ELASTIC_ASKED), "study": (TRUST_ASKED,),
                            "damage": (damaged_part.ANSWERED, *([damaged_part.AGAIN] if reworks else [])),
                            # how the end is moved is the move step's (ADR-0171 amendment 34)
                            "progressive": (HOW_LOADED,) if any(entry[1] == "move" for entry in planned) else ()}.get(run_tool or "", ()))
    if left:
        out.reasons.append(left)
        return out

    changes = [(index, typed.change) for index, _, typed, _, _ in planned if typed is not None]
    try:
        setup, effects = change_part_setup(offer.setup, [change for _, change in changes])
    except ChangeRefused as exc:
        out.reasons.append(f"step {changes[exc.index - 1][0]}: {exc.reason}")
        return out
    if solved_at is not None and run_tool in ("solve", "study", "cases") and not any(entry[1] == "probe" for entry in planned):
        tip = _tip_probe(sentence, setup, offer, solved_at) or _middle_probe(sentence, offer, solved_at)
        if tip is not None:  # the tip the sentence asks how far it moves, read where the solve reads it (ADR-0171 amendment 15)
            at = next(n for n, entry in enumerate(planned) if entry[1] == run_tool)
            planned.insert(at, tip)
            changes = [(index, typed.change) for index, _, typed, _, _ in planned if typed is not None]
            try:
                setup, effects = change_part_setup(offer.setup, [change for _, change in changes])
            except ChangeRefused as exc:
                out.reasons.append(f"step {changes[exc.index - 1][0]}: {exc.reason}")
                return out
    try:
        check = checker(offer.nameless_map, setup)
    except CheckRefused as exc:
        out.reasons.append(f"the setup the plan makes is not one the check reads: {exc}")
        return out
    owners = _owners(planned, effects)
    for problem in check.get("problems") or []:
        where = problem.get("where") if isinstance(problem, dict) else None
        if where in owners:
            out.reasons.append(f"step {owners[where]}: {problem.get('says')}")
    if not out.reasons and solved_at is not None and check.get("state") == "ready":
        out.reasons += _unheld_along(setup, offer, planned)
    if out.reasons:
        return out
    if run_tool == "buckling" and check.get("state") == "ready":
        try:  # the setup with its buckling analysis, as the page sends it to the solve (ADR-0171 amendment 11)
            check = checker(offer.nameless_map, buckling_setup(setup))
        except CheckRefused as exc:
            out.reasons.append(f"step {solved_at}: the setup with its buckling is not one the check reads: {exc}")
            return out
    if (cases is None or cases.kind != "thickness") and ("change_damaged" not in tools or tools & {"layup", *part_stack.TOOLS}):  # the form's own is held to the message already
        out.reasons += _thickness_left_out(planned, setup, sentence, offer, design, runs=solved_at is not None)
        if out.reasons:
            return out
    follows: dict[str, Any] | None = None
    follows_asked: str | None = None
    if run_tool == "progressive" and check.get("state") == "ready":
        # the setup with its plies followed to failure, as the page sends it to the solve (ADR-0171 amendment 31)
        written = next((typed.change.get("written") for _, tool, typed, _, _ in planned if tool == "move" and typed is not None), None)
        follows, follows_asked = following(setup, sentence, written)
        if follows is not None:
            try:
                check = checker(offer.nameless_map, {**setup, **follows["setup"]})
            except CheckRefused as exc:
                out.reasons.append(f"step {solved_at}: the setup with its plies followed to failure is not one the check reads: {exc}")
                return out
            follows_asked = energies_question(check, setup, offer)
    sweep: dict[str, Any] | None = None
    if cases is not None:  # every case's setup made and checked before the plan is kept (ADR-0171 amendment 7)
        sweep, why = case_sweep(cases, setup, effects)
        if why is not None:
            out.reasons.append(f"step {solved_at}: {why}")
            return out
        for value, words in zip(sweep["values"], cases.words):
            try:
                each = checker(offer.nameless_map, case_setup(setup, sweep, value))
            except ChangeRefused as exc:
                out.reasons.append(f"step {solved_at}: {exc.reason}")
                return out
            except CheckRefused as exc:
                out.reasons.append(f"step {solved_at}: the case at {words} makes a setup the check does not read: {exc}")
                return out
            if each.get("state") == "ready" or check.get("state") != "ready":
                continue  # a setup not ready as the plan leaves it is asked back in the check's words below
            said = "; ".join(str(p.get("says", "")) for p in each.get("problems") or [] if isinstance(p, dict)) or "it is not ready"
            out.reasons.append(f"step {solved_at}: the case at {words} is not one the solve takes: {said}")
            return out

    kept = []
    effect = iter(effects)
    asked_back: str | None = None
    for _, tool, typed, quote, asked in planned:
        if tool == "solve":
            kept.append(_step(0, "Solver", "check", LINES["check"]))
            changed = any(step["role"] == "Setup" for step in kept)
            kept.append(_step(0, "Solver", "solve", solve_line(check, changed, bool(setup.get("probes"))), quote=quote))
        elif tool == "cases":  # the page carries it as its solve, with the sweep the job solves case by case (ADR-0171 amendment 7)
            kept.append(_step(0, "Solver", "check", LINES["check"]))
            kept.append(_step(0, "Solver", "solve", cases_line(cases, sentence, offer, check, bool(setup.get("probes"))), quote=quote))
            kept[-1]["sweep"] = sweep
        elif tool == "study":  # the page carries it as its solve, asking for the mesh study (`mesh_study`, ADR-0189 amendment 2)
            kept.append(_step(0, "Solver", "check", LINES["check"]))
            kept.append(_step(0, "Solver", "solve", study_line(check, bool(setup.get("probes"))), quote=quote))
            kept[-1]["mesh_study"] = True
            if not any(entry[1] == "answer" for entry in planned) and TRUST_ASKED.search(_plain(sentence)):
                # the sentence asks how far the values can be trusted: answered even when the plan asked it in no step (ADR-0189 am. 5)
                kept.append(_step(0, "Report", "answer", answer_line(STUDY_ASKS), quote=quote, question=STUDY_ASKS))
        elif tool == "buckling":  # the page carries it as its solve, with the setup's analysis set to buckling (ADR-0171 amendment 11)
            kept.append(_step(0, "Solver", "check", LINES["check"]))
            kept.append(_step(0, "Solver", "solve", buckling_line(), quote=quote))
            kept[-1]["analysis"] = "buckling"
        elif tool == "progressive":  # the page carries it as its solve, with what following the plies to failure adds (amendment 31)
            if follows_asked is not None or follows is None or check.get("state") != "ready":
                asked_back = follows_asked or not_ready_question(check, "progressive")
                break  # the setup's steps read stay beside the question (ADR-0171 amendment 1)
            kept.append(_step(0, "Solver", "check", LINES["check"]))
            kept.append(_step(0, "Solver", "solve", progressive_line(follows), quote=quote))
            kept[-1]["analysis"] = "progressive"
            kept[-1]["progressive"] = {"setup": follows["setup"], "shown_in": follows["shown_in"]}
        elif tool == "design":  # asked back, once, in the server's words for what the sentence leaves out; else checked, then designed
            asked_back = design_question(design) or (not_ready_question(check, "design") if check.get("state") != "ready" else None)
            choice = _design_choice(design, setup, offer) if asked_back is None else None
            asked_back = asked_back or choice.question
            if asked_back is not None:
                break  # the setup's steps read stay beside the question (ADR-0171 amendment 1); the design is asked again with its answer
            kept.append(_step(0, "Solver", "check", LINES["check design"]))
            kept.append(_step(0, "Solver", "design", design_line(design, choice, check, sentence, offer), quote=quote, regions=choice.walls))
            kept[-1]["design"] = design_request(design, choice)
            wanted = LAYUP_CHOSEN_ASKED.search(_plain(sentence))
            if wanted and not any(entry[1] == "answer" and LAYUP_WORD.search(_plain(entry[4])) for entry in planned):
                # the sentence asks which layup the design chose: answered even when the plan asked it in no step (ADR-0171 amendment 29)
                kept.append(_step(0, "Report", "answer", answer_line(DESIGN_ASKS), quote=quote, question=DESIGN_ASKS))
        elif tool == "repair":  # asked back, once, in the server's words for what the sentence leaves out; else checked, then repaired
            asked_back = repair_question(repair, offer, sentence) or (not_ready_question(check, "repair") if check.get("state") != "ready" else None)
            mended = _repair_choice(repair, setup, offer, sentence) if asked_back is None else None
            if mended is not None and mended.refused is not None:  # settled in the server's words: no more try would change the wall
                out.reasons.append(mended.refused)
                out.said, out.final = mended.refused, True
                return out
            asked_back = asked_back or mended.question
            if asked_back is not None:
                break  # the setup's steps read stay beside the question (ADR-0171 amendment 1); the repair is asked again with its answer
            kept.append(_step(0, "Solver", "check", LINES["check repair"]))
            kept.append(_step(0, "Solver", "repair", repair_line(repair, mended, sentence, offer), quote=quote, regions=[repair.wall]))
            kept[-1]["repair"] = repair_request(repair)
        elif tool == "damage":  # asked back once for what the sentence leaves out; else read by the job's own reader, then run (ADR-0237)
            asked_back = damaged_part.question(damage, offer) or (not_ready_question(check, "damage") if check.get("state") != "ready" else None)
            if asked_back is not None:
                break
            request = damaged_part.settle(damage, setup, offer)
            asked_back = damaged_part.question(damage, offer)  # a depth told by the plies left sound, against the plies the wall then has
            if asked_back is not None:
                break
            try:
                read = checker(offer.nameless_map, setup, request).get("damaged") or {}
            except CheckRefused as exc:
                read = {"problem": str(exc)}
            if read.get("state") != "read":  # settled in the reader's words: no more try would change the damage or the wall
                out.said, out.final = str(read.get("problem") or "The damage was not read").rstrip(".") + ".", True
                out.reasons.append(out.said)
                return out
            kept.append(_step(0, "Solver", "check", LINES["check damage"]))
            kept.append(_step(0, "Solver", "damage", damaged_part.line(damage, sentence, offer), quote=quote, regions=[damage.wall]))
            kept[-1]["damage"] = request
        elif tool == "answer":
            kept.append(_step(0, "Report", "answer", answer_line(asked), quote=quote, question=asked))
        else:
            made = next(effect)
            if tool in part_stack.TOOLS and not typed.line:
                around = _around(offer.setup, changes, typed.change)
                typed.line = (part_stack.line(typed, *around, sentence, offer)
                              + part_stack.damage_words(typed.change, around[0], offer.damaged, damage))
            kept.append(_step(0, "Setup", tool, typed.line + _replaced_words(tool, made) + part_stack.gone_words(made), quote=quote, regions=typed.walls,
                              change={**typed.change, "effect": made}))
    if asked_back is None and (damage is not None and run_tool == "damage" or tools & {"add_plies", "change_material", "change_damaged"}):  # held to the whole message (ADR-0237 amendment 9)
        asked_back = _whole_message(sentence, setup, offer, damage, planned, kept, out, form_used, warned if "change_damaged" in tools else None)
    if warned and kept:
        next((step for step in kept if step["tool"] == "damage"), kept[0])["warnings"] = list(dict.fromkeys(warned))
    for n, step in enumerate(kept, start=1):
        step["n"] = n
    out.steps = kept
    if asked_back is not None:
        out.question = asked_back
    elif run_tool in ("solve", "study", "cases", "buckling") and check.get("state") != "ready":
        # asked back in the check's words, with the steps read kept beside the question so the card lists them above it (ADR-0171
        # amendment 1): a question is never approved, and the answer plans the whole sentence again with it
        out.question = not_ready_question(check, "buckling" if run_tool == "buckling" else "solve")
    return out


def _whole_message(sentence: str, setup: dict[str, Any], offer: Offer, damage: Any, planned: list, kept: list[dict[str, Any]], out: Checked,
                   form_used: list[Decimal], warned: list[str] | None) -> str | None:
    """What a plan that changes a damaged part or a wall's plies leaves of its message, asked: a value the words keep that the plan changes, and a length or a count no
    step uses. Any other number no step uses, such as a load a question names, is said on the run's card."""
    run = next((step for step in kept if step["tool"] == "damage"), None)
    request = None if run is None else run["damage"]
    walls = dict.fromkeys([*([] if damage is None else [damage.wall]), *(w for _, tool, typed, _, _ in planned if typed is not None and tool in ("layup", *part_stack.TOOLS) for w in typed.walls)])
    for wall in walls:
        changed = whole_message.broken(sentence, wall, offer.setup, setup, offer.damaged, request)
        if changed is not None and warned is not None:
            warned.append(f"Your message may keep something this plan changes: {changed}.")
        elif changed is not None:
            return f"The words keep something the plan changes: {changed}. Should it stay as it is, or change?"
    quote = next((quote for _, tool, _, quote, _ in planned if tool == "damage"), "")
    plies = [part_stack.region_of(one, w) for w in walls for one in (offer.setup, setup)]
    sizes = [Decimal(repr(size)) for p in plies if p for size in (float(p[0].get("thickness_mm") or 0), round(sum(float(q.get("thickness_mm") or 0) for q in p), 6))]
    from . import part_damage_plan as damaged_part
    ask, say = whole_message.unused(damaged_part.standing(sentence), quote, [str(u.get("quote") or "") for u in out.unread], kept, [offer.damaged, [len(p) for p in plies]], form_used if damage is None else damage.used,
                                    account.part_lengths(offer.part_map), sizes)
    if ask:
        two, again = whole_message.two_sizes(sentence, ask)
        if two is not None:
            return two
        ask = [size for size in ask if size not in again]
    if ask:
        return f"The words give {_listed(ask)}, and nothing in the plan uses {'it' if len(ask) == 1 else 'them'}: what is {'it' if len(ask) == 1 else 'each'}?"
    if say and run is not None:
        run["line"] += f" Not used in this run: {_listed(say)}."
    return None


def _off_clicks(planned: list, sentence: str, offer: Offer, damage: Any, repair: "RepairRead | None", steps: list) -> tuple[list[str], str | None]:
    """Why the plan's steps are not on the places clicked (`part_clicks.reasons`), each with its step, and the question to ask when the words
    and the clicks name different places (`part_clicks.disagrees`)."""
    seam = offer.canonical
    placed, others = [], []
    for index, tool, typed, quote, _ in planned:
        change = typed.change if typed is not None and typed.change is not None else {}
        on = change.get("on") or []
        place = part_clicks.Placed(index, tool, quote)
        if tool == "damage" and damage is not None:
            groups = next((s["args"].get("edges") or [] for s in steps if isinstance(s, dict) and s.get("tool") == "damage"),
                          [c.get("from") for s in steps if isinstance(s, dict) and s.get("tool") == "change_damaged" for c in s["args"].get("changes") or [] if isinstance(c, dict)])
            place.walls, place.point = frozenset({damage.wall} - {None}), tuple(damage.at) if damage.at else None
            place.measured = frozenset(seam[e.key] for g in groups if g in offer.groups for e in offer.groups[g].edges)
        elif tool == "repair" and repair is not None:
            place.walls = frozenset({repair.wall} - {None})
        elif not change or tool in ("criterion", "material"):
            others.append(quote)
            continue
        else:
            place.edges = frozenset(seam[(o["wall"], o.get("hole") or o["edge"])] for o in on if isinstance(o, dict))
            place.walls = frozenset([o for o in on if isinstance(o, str)] + list(change.get("walls") or [])
                                    + [w for r in change.get("regions") or [] for w in r["walls"]] + ([change["wall"]] if change.get("wall") else []))
            place.point = tuple(change["at_mm"]) if change.get("at_mm") else None
            place.does = json.dumps({k: v for k, v in change.items() if k not in ("on", "walls", "wall", "regions", "at_mm")}, sort_keys=True, default=str)
            place.zero = tuple(tuple(r["zero_degrees"]) for r in change.get("regions") or [])
        placed.append(place)
    change = _plain(planner.change_words())
    since = max(sentence.lower().rfind(change), 0) if change else 0
    off = [why if step is None else f"step {step}: {why}"
           for step, why in part_clicks.reasons(placed, sentence, offer.clicks, offer.part_map, seam, others, since, tools_on_offer(offer))]
    return off, part_clicks.disagrees(placed, sentence, offer.clicks, offer.part_map, seam)


def _around(setup: dict[str, Any], changes: list[tuple[int, dict[str, Any]]], change: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """The setup as it stood before one of a plan's changes, and after it."""
    at = next(n for n, (_, one) in enumerate(changes) if one is change)
    return tuple(change_part_setup(setup, [one for _, one in changes[:n]])[0] for n in (at, at + 1))


def _thickness_left_out(planned: list, setup: dict[str, Any], sentence: str, offer: Offer, design: DesignRead | None, runs: bool) -> list[str]:
    """Why the plan does not take the ply thickness the sentence states (`ply_thickness`, ADR-0171 amendment 36): a layup step laid up on
    another one, the library's most of all, or a run or a change with no layup step while the plies stay as they were. A stage with no
    layup tool that runs nothing leaves it to the stage that lays up."""
    laid = [ply_thickness.Laid(index, quote, str(typed.said.get("layup") or ""),
                               tuple(Decimal(repr(float(t))) for t in typed.change.get("thicknesses_mm") or [typed.change["thickness_mm"]]),
                               typed.said.get("thickness") or "", len(typed.change["angles"]), typed.said.get("own") is True)
            for index, tool, typed, quote, _ in planned if tool == "layup" and typed is not None]
    changes = [(index, typed.change) for index, _, typed, _, _ in planned if typed is not None]
    laid += [ply_thickness.Laid(index, quote, str(typed.said.get("layup") or ""), tuple(Decimal(repr(t)) for t in sizes),
                                typed.said.get("thickness") or f"{_number_words(Decimal(repr(sizes[0])))} mm", count, typed.said["own"])
             for index, tool, typed, quote, _ in planned if tool in part_stack.TOOLS and typed is not None
             for sizes, count in [part_stack.sizes_set(typed.change, _around(offer.setup, changes, typed.change)[1], setup, [c for i, c in changes if i > index])]]
    if not laid and not runs and "layup" not in tools_on_offer(offer):
        return []
    held = [Decimal(repr(float(p["thickness_mm"]))) for r in setup.get("regions") or [] for p in r.get("plies") or [] if p.get("thickness_mm")]
    if design is not None and design.thickness is not None:
        held.append(design.thickness)
    change = _plain(planner._CHANGE.get())
    after = max(_plain(sentence).rfind(change), 0) if change else 0
    return [f"step {step}: {why}" if step is not None else why for step, why in ply_thickness.left_out(sentence, laid, held, after)]


def _coupon_plan(out: Checked, steps: list, sentence: str, offer: Offer) -> Checked:
    """A plan that opens the part as an open-hole coupon (ADR-0171 amendment 6): its one step, on a part that is one, pulled along one of
    its sides. Nothing of the part's setup changes and nothing is solved here; the words the model did not read go with the rest of the
    message to the coupon's own assistant, so none is listed as not read."""
    if len(steps) != 1:
        out.reasons.append("the coupon step is the plan's only step: the coupon's own assistant reads the rest of the sentence on the FEA page")
        return out
    step = steps[0]
    quote_reason = _quote_reason(step.get("quote"), sentence)
    if quote_reason:
        out.reasons.append(f"step 1: {quote_reason}")
        return out
    args = step.get("args") if isinstance(step.get("args"), dict) else {}
    direction = args.get("direction")
    if direction is not None and direction not in DIRECTIONS:
        out.reasons.append(f"step 1: {shown(direction, 'the direction given')} is not a direction on offer; they are {', '.join(DIRECTIONS)}")
        return out
    sized = offer.panel.coupon(direction)
    if isinstance(sized, str):
        out.reasons.append(f"step 1: {sized}")
        return out
    length, width = sized
    out.unread = []
    out.steps = [_step(1, "Setup", "coupon", coupon_line(length, width, offer.panel.hole_mm), quote=step["quote"].strip(), regions=[offer.panel.wall],
                       change=coupon_change(length, width, offer.panel.hole_mm))]
    return out


def stage_specialist(agents: list[str] | tuple[str, ...] | None) -> specialists.Specialist:
    """The words and tools a stage of those agents is planned with (ADR-0206 amendment 11): the planner's frame with only the words of
    those of its agents placed. None, none of its agents, or all of them: the planner whole, as a part's own plan route plans."""
    mine = [a for a in agents or () if a in SPECIALIST.agents]
    return specialists.staged("part", mine) if mine else SPECIALIST


def make_part_plan(assistant: Any, sentence: str, offer: Offer, checker: Checker, calls: list,
                   agents: list[str] | tuple[str, ...] | None = None, past_jobs: list[dict[str, Any]] | None = None) -> Planned:
    """The plan for a sentence on a part: the root asked back in the server's words when the sentence says the root or the tip and the
    part does not show which end it is (no model is asked), else `planner.plan_with` this module's view, schema and checks. With
    `agents`, a stage's, the model is given the words of those agents alone and their tools, and a step of another's tool is refused.
    With `past_jobs` (ADR-0222 amendment 5), the model is also shown the engineer's own closed jobs on parts like this one; the checks
    are the same, and they read the sentence alone: nothing a past job had passes them unless the sentence writes it too."""
    sentence = mils_in_inches(decimal_points(sentence))
    specialist = stage_specialist(agents)
    if specialist is not SPECIALIST:
        own = specialist.tools_offered("part")
        if offer.damaged is not None and "change_damaged" not in own and {"layup", "change_material"} & set(own):  # its plies' part of the Repair agent's form
            own = tuple(tool for tool in TOOLS if tool in own or tool == "change_damaged")
        offer = dataclasses.replace(offer, stage_tools=own)
    root = root_of(sentence, offer)
    if root is not None and root[0] == "open":
        return Planned("question", question=root_question(offer), writer="template")
    jobs = past_jobs_shown(past_jobs)
    last: list[Checked] = []

    def check(raw: dict[str, Any]) -> Checked:
        judged = check_part_plan(raw, sentence, offer, checker)
        last[:] = [judged]
        # beside past jobs, a question back refused for a number the sentence does not write is not shown with that number: it may be
        # a past job's (ADR-0222 amendment 8). The model's one more try is still given the reason as it is.
        if jobs and any(reason.startswith(WRITES_A_NUMBER) for reason in judged.reasons):
            judged.said = QUESTION_NOT_KEPT
        return judged

    made = plan_with(assistant, calls, view=lambda refused: part_view(sentence, offer, refused, past_jobs), schema=part_schema(offer),
                     check=check, system=specialist.instructions)
    if offer.clicks and made.state == "refused" and last and last[0].said is None and not last[0].final and _CHECKS_OWN.search(re.sub(r"step \d+: ", "", made.reason or "")):
        # the checks' own words are for the planner's second try; the engineer is asked what goes on the places clicked (ADR-0255)
        made = dataclasses.replace(made, state="question", question=part_clicks.asked_again(offer.clicks), reason=None)
    elif offer.clicks and made.state == "question" and made.question and not made.steps:
        made = dataclasses.replace(made, question=part_clicks.with_the_click(made.question, sentence, offer.clicks))
    made = dataclasses.replace(made, question=in_words(made.question, offer), reason=in_words(made.reason, offer))
    return beside_past_jobs(made, sentence, jobs)


# words of a check that speak to the planner of its steps, which the page never shows
_CHECKS_OWN = re.compile(r"\bcoordinate\b|\bsteps?\b|\bquote\b|\bedge groups?\b|\bgives its\b|\bits (?:point|words)\b|\bnot words of\b|\bon offer\b|\bwhich the words name\b|"
                         r"\bnames the (?:one )?(?:wall|edge|direction)|\bwhich the sentence names\b|\bthe sentence (?:writes|gives|does not say)\b|\bthe tools convert\b|\bthe words do not say\b")


def in_words(text: str | None, offer: Offer) -> str | None:
    """Words shown to the engineer with every edge group or direction named by what it is, never by the id the planner's steps use for it
    ("end-x-low"): an id means nothing on the page."""
    if not text:
        return text
    said = {**{g.id: g.words.split(", ")[0] if g.id.startswith("edge-") else g.words for g in offer.groups.values()}}
    return re.sub(r"(?<![\w-])(?:the\s+)?[`'\"“]?((?:end|free|edge|hole)-[A-Za-z0-9-]*[A-Za-z0-9])[`'\"”]?(?![\w-])",
                  lambda m: said.get(m.group(1)) or m.group(), text)


def part_digest(part_map: dict[str, Any], setup: dict[str, Any]) -> str:
    """The plan's `base`: the SHA-256 of the map and the setup the page holds, as a repair's description is digested (keys in order, a
    whole number written as one), so a map and a setup that went through the browser's JSON are the same."""
    return repair_digest({"part_map": part_map, "setup": setup})


def changes_of(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The changes a plan's steps make, as `change_part_setup` takes them: each step's change without the ids it made when the plan was
    worked out (`effect`), which the approval makes again on the same setup."""
    return [{key: copy.deepcopy(value) for key, value in step["change"].items() if key != "effect"}
            for step in steps if step["tool"] in CHANGES and step.get("change") is not None]
