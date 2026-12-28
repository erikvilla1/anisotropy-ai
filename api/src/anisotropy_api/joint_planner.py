"""The workspace's planner for a bonded joint (ADR-0184 amendment 2): an engineer's sentence on the joint's page read by one call to the
model into a plan of the joint's own tools, the same checks before a plan is kept and the same one approval as a repair's (ADR-0144). A
joint is not a kept project: the page holds its table and sends it with the sentence, and the plan's `base` is its digest.

- The tools: `describe` (the joint, or any part of it, stated in values: each value under its path, with the unit written beside it,
  converted and multiplied out by the engine's `describe_joint`, never by the model) and `answer` (a question of the joint's result,
  which the page answers from the engine's answer and reports, `JOINT_REPORTED`), `compare` (the joint worked at several values of one of
  its inputs, amendment 32, which the page runs on `POST /v1/joints/compare` and reports) and `check` (the hand-worked answer checked by the
  joint's solid model, ADR-0231 amendment 4: the width and the Poisson's ratios the sentence states, which the page runs and reports) and `cases`
  (several joints side by side, ADR-0238: each the described joint with what differs in it, over a range of one input where the sentence asks,
  which the page runs on `POST /v1/joints/cases` and reports).
- `derive` (amendment 38): the formula of a joint of one step in the sentence's letters, or the equations of one of several (ADR-0238), written by
  the engine (`joint_formula`, `stepped_formula`) as the plan is made and kept in its step, so nothing is worked at the approval and no joint in values is needed.
- `joint_view`: what the model is shown, never a name the joint holds (R-11). `joint_schema`: its answer in a fixed schema.
  `check_joint_plan`: the checks a plan passes before it is kept. `make_joint_plan`: one call and one more try (`planner.plan_with`).
- `described`: a plan's description made by the engine, for its approval.

Nothing here computes a result (ADR-0001): every number in a step is one the sentence writes, with its unit as written.
"""

from __future__ import annotations

import re
from typing import Any

from anisotropy_engine.joint import (joint_from_dict, AXIS_ENDS, ADHEREND_KEYS, ADHESIVE_KEYS, BONDLINE_KEYS, CHECK_KEYS, DOUBLER, DROPPED_AT, HELD_KEYS, JOINT_CRITERIA, LONG, MAX_ADHESIVES, MIDDLES, PLY_KEYS,
                                      SINGLE, STEP_KEYS, STEP_LAYUPS, TEMPERATURE_KEYS, MissingValues, describe_joint, described_words, joint_missing, stated_path)
from anisotropy_engine.joint_cases import MAX_CASES, joint_cases
from anisotropy_engine.joint_compare import MAX_COMPARED, compare_joint, compared_kind, compared_name
from anisotropy_engine.joint_design import AIMS, BOTH_LOADS, DESIGN_PATHS, GOALS, design_joint, improve_joint
from anisotropy_engine.joint_formula import ALIKE, AT, ENDS, LOADINGS, MIDDLES as MIDDLE_SIDES, ORIGINS, SYMBOLS, adherend_shear_effect, joint_formula, symbol, symbol_in
from anisotropy_engine.joint_formula_steps import stepped_formula
from anisotropy_engine.units import UNIT_SYSTEMS, UNITS, to_si, units_of

from .load_part import loads
from .planner import CHECK_VALUES, MAX_STEPS, VALUES_FIRST, Checked, Planned, asks_a_value, _nullable, _question_reason, _quote_reason, answer_line, asked_unplanned, asks_for, decimal_points, left_out, plan_with, quotes_of, settling, shown_numbers
from .planner_kinds import REFUSALS, REPAIR_UNITS, _count, _no_unit, _number, _opened, _schema, _step, _unit, name_written, repair_digest, rows_listed
from .proposals import _NUMBER as NUMBER, line_load_unit, number_of, unit_named
from . import joint_alike, joint_factor, joint_load_kind, joint_materials, joint_second, joint_words, specialists, tool_list, typical_values
from .bolted_words import factor_tried, factored_values, said_left, sets_a_factor
from .joint_parts import Parts
from .numbers_read import worded_inches
from .units_kept import unit_reason as kept_reason
from .worked_values import is_working, plain_value, worked_entry, workings_said
from .written_layup import dropped_side_written, layup_written

# The planner of api/specialists/planners/joint (ADR-0185 amendment 5): its instructions, and its tools from the one tool list.
SPECIALIST = specialists.load("joint")
JOINT_TOOLS = SPECIALIST.tools_offered("joint")
JOINT_ARGS = ("stated", "whole", "question", "asks", "form", "between", "cases")
# What a design step is held to, beside the materials on offer (ADR-0238 amendment 4), each under a path of its own.
DESIGN_WORDS = {"design.damage": "how long the damage, the hole or the cut is along the load, which the patch covers", "design.longest": "how long the whole patch, or the overlap of a lap, may be at most, along the load",
                "design.width": "how wide the patch is, across the load", "design.ledge": "how far the smallest ply reaches past the damage at least, or the least overlap of a lap, as a length",
                "design.ledge_thicknesses": "the same as so many thicknesses of the part repaired, a number with no unit", "design.drop": "how much longer each ply is than the next on each side, at least: a ply drop's length",
                "design.transfer_lengths": "the elastic part of a design rule the sentence gives for the shortest overlap or doubler, as so many 1/lambda (3 for 3/lambda): the plastic zone "
                                           "is worked out and added to it, never by you", "design.load": "the load per unit width it has to carry at least", "design.aim": "strongest where the sentence wants the most load it can hold, lightest where it wants the least weight; left out where it says neither"}
# What an answer's question asks for, as the model that read the sentence says it (ADR-0184 amendment 15): the page answers by this,
# so a question is answered for what it asks however it is worded. The page's own names for its answers (`lib/joint-chat.ts`).
JOINT_ASKS = ("limit", "failure", "breaks", "yielded", "combined", "transverse", "bondline", "temperature", "peak", "stations", "forces", "steps", "equations", "design", "place", "outside", "whole")
# How the question was read, said after it in the answer step's line, so the engineer sees it before approving.
ASKS_WORDS = {"limit": "the elastic limit load", "failure": "the load the adhesive fails at", "breaks": "the load the joint is expected to fail at, and what breaks first",
              "yielded": "the plastic zone's length and the adhesive's shear strain",
              "combined": "the load along the joint and the shear load in its plane together",
              "transverse": "the adherends' shear through their thickness, with it and without it", "bondline": "against the bondline's thickness",
              "temperature": "the temperature change alone, and with the load in tension and in compression",
              "peak": "the largest shear stress", "stations": "the adhesive's shear stress along each step, its start and end included",
              "forces": "each adherend's load at the steps' ends", "steps": "the load each step passes", "equations": "each step's constants and the equations of the loads between the steps",
              "design": "the load at the shear strain stated", "place": "at the place asked",
              "outside": "what the calculation leaves out", "whole": "the result as a whole"}
# The form of an answer (amendment 31), as the model that read the question says it: a number, a curve, an explanation or a comparison. A form
# the thing asked cannot take is no reason to refuse the plan: the answer then takes that thing's own, the first of its row here.
JOINT_FORMS = ("number", "curve", "explanation", "comparison")
FORMS_OF = {"limit": ("number", "comparison", "explanation"), "failure": ("number", "comparison", "explanation"), "breaks": ("number", "comparison", "explanation"), "yielded": ("number", "curve", "explanation"),
            "combined": ("comparison", "number", "explanation"), "transverse": ("comparison", "number", "explanation"), "bondline": ("curve", "number", "comparison", "explanation"),
            "temperature": ("number", "comparison", "curve", "explanation"), "peak": ("number", "curve", "comparison", "explanation"), "stations": ("curve", "number"),
            "forces": ("curve", "number"), "steps": ("comparison", "number"), "equations": ("number", "explanation"), "design": ("number", "curve", "comparison", "explanation"), "place": ("number",), "outside": ("explanation",), "whole": ("number", "curve", "comparison", "explanation")}


def form_of(asks: str, form: Any) -> str:
    return form if form in FORMS_OF[asks] else FORMS_OF[asks][0]


JOINT_REPORTED = ("answer", "compare", "cases", "check")  # the server makes the description at the approval; the page answers each question and runs the comparisons and the check
FORMULA_KEPT = ("ends", "lead", "peak", "why", "results", "steps", "given", "notes", "assumed")  # a formula as its step keeps it (amendment 38), made whole with the plan
COMPARE_ASKS = ("whole", "peak", "limit", "failure")  # what a comparison leads with, the first where its question asks something else
CASES_ASKS = ("whole", "peak", "limit", "failure", "breaks", "transverse", "stations", "forces")  # what joints side by side lead with, the first the same way (ADR-0238)

# What each path is, in the model's words: `<n>` is a step or an adhesive by its number from 1, or `all` for every one.
PATH_WORDS = {
    "units": "the unit system the joint is stated in from now on: " + ", ".join(
        f"{name} ({', '.join(dict.fromkeys(system[kind][1] for kind in ('length', 'modulus', 'stress', 'N')))})" for name, system in UNIT_SYSTEMS.items()),
    "middle": "a double lap stated whole: which adherend is in the middle, bonded on both its faces to two of the other, load_in or load_out. Its "
              "thickness is then the whole of it, the other's is one outer one's, and the load is the whole joint's, each as written and never "
              f"halved. Not stated for a single bond between two adherends; {SINGLE} makes a double lap a single bond again",
    "doubler": f"{DOUBLER} where the load-out adherend is a doubler: it is bonded on an adherend that is not cut or ended at the bond, and both the doubler's "
               "ends are free. The load-in adherend is then the one under it, which runs on past both ends and carries the load at each, and the steps are "
               f"the whole doubler's, from one end to the other; with middle load_in where a doubler is on each face. {SINGLE} where a sentence that says "
               "doubler has the one adherend end at the bond and hand its whole load over",
    "adherends.load_in.modulus": "the modulus along the load of the adherend the load comes in through, which carries the whole load at "
                                 "the joint's start and runs to its far end: a metal's Young's modulus, a laminate's in-plane modulus as a whole",
    "adherends.load_out.modulus": "the modulus along the load of the adherend the load leaves through, whose tip is at the joint's start "
                                  "and which carries the whole load at its far end",
    "adherends.load_in.shear_modulus": "the load-in adherend's in-plane shear modulus (Gxy), where the sentence gives one: a shear load in the "
                                       "joint's plane is worked with it. A sentence with a shear load alone states these and no modulus",
    "adherends.load_out.shear_modulus": "the load-out adherend's in-plane shear modulus (Gxy)",
    "adherends.load_in.transverse_shear_modulus": "the load-in adherend's transverse shear modulus, through its thickness (Gxz, G13, an interlaminar "
                                                  "shear modulus), where the sentence has the adherends shear through their thickness; both adherends state one",
    "adherends.load_out.transverse_shear_modulus": "the load-out adherend's transverse shear modulus, through its thickness",
    "adherends.load_in.thermal_expansion": "the load-in adherend's coefficient of thermal expansion along the joint (CTE, alpha), where the sentence works a "
                                           "temperature change: the value with its power of ten as written (5 x 10^-6), the unit per degree as written (per °F, "
                                           "in/in/°F, ppm/°C); both adherends state one, and one may be negative",
    "adherends.load_out.thermal_expansion": "the load-out adherend's coefficient of thermal expansion along the joint, the same way",
    **{f"adherends.{side}.{key}": words.format(side=side.replace("_", "-")) for side in ("load_in", "load_out") for key, words in {
        "tension_strength": "the {side} adherend's strength along the load in tension (its tensile or ultimate strength, the stress it breaks at, or a yield "
                            "stress the sentence says it is not to pass), as a stress; never the adhesive's shear strength. A strength the sentence gives with no "
                            "direction is the one of the load's direction, tension where it names none",
        "compression_strength": "the {side} adherend's strength along the load in compression, a positive stress",
        "free_length": "how far the {side} adherend runs on alone outside the overlap, to where it is held or gripped, only where the sentence gives it; never the overlap"}.items()},
    **{f"adherends.{side}.{key}": words.format(side=side.replace("_", "-")) for side in ("load_in", "load_out") for key, words in {
        "layup": "the {side} adherend's layup where the sentence gives its plies' angles, exactly as written ([0/45/-45/90]s); the whole adherend's where it is "
                 "thickest. Where the sentence gives every ply one angle, that angle alone (0), and never a count. With its ply_thickness and its ply's E1, E2, G12 and "
                 "nu12, in place of its modulus and its one strength",
        "plies_dropped_at": "where the {side} adherend's plies end from step to step, only where the sentence says: bond when the plies next to the adhesive are the "
                            "ones that end, outside when the ones at its outer face are",
        "E1": "the {side} adherend's ply modulus along its fibres", "E2": "the {side} adherend's ply modulus across its fibres",
        "G12": "the {side} adherend's ply in-plane shear modulus", "nu12": "the {side} adherend's ply major Poisson's ratio",
        "F1t": "the {side} adherend's ply strength in tension along its fibres (Xt)", "F1c": "the same in compression (Xc), a positive stress",
        "F2t": "the {side} adherend's ply strength in tension across its fibres (Yt)", "F2c": "the same in compression (Yc), a positive stress",
        "F6": "the {side} adherend's ply in-plane shear strength (S, S12)"}.items()},
    "adherends.load_in.name": "the load-in adherend's name, words of the sentence", "adherends.load_out.name": "the load-out adherend's name",
    "adherends.load_in.ply_thickness": "one ply's thickness of the load-in adherend, for its thicknesses counted in plies",
    "adherends.load_out.ply_thickness": "one ply's thickness of the load-out adherend, for its thicknesses counted in plies",
    **{f"adherends.{side}.{key}": words.format(side=side.replace("_", "-")) for side in ("load_in", "load_out") for key, words in {
        "plies_per_step": "how many plies each step adds to the {side} adherend where it takes the same number in every one (\"5 steps of 2 plies each\"): a "
                          "patch or a laminate that tapers to its tip. With its ply_thickness, and in place of its thickness in each step, which is "
                          "counted from it, never by you",
        "plies": "all the plies of the {side} adherend where the sentence writes them too (\"10 plies\"), only with its plies_per_step"}.items()},
    "steps.count": "the number of steps",
    "steps.<n>.length": "a step's length along the joint; the steps are numbered from the joint's start",
    "steps.<n>.half_length": "half of a step's length, where the sentence gives half: the c of an overlap or a step written 2c, a half "
                             "length, or a value from the middle to the end; in place of its length, which is worked out from it, never by you",
    "steps.<n>.from": "where a step starts, as a position along the joint the sentence writes (x = 6, from 6 to 16) in place of its "
                      "length; with steps.<n>.to. The length is worked out from the two positions, never by you",
    "steps.<n>.to": "where a step ends or finishes, as a position the sentence writes. A step the sentence gives only by where it ends "
                    "is stated by that alone: it starts where the step before it along the positions ends, the first at 0",
    "axis.from": "which end the sentence's positions are measured from, stated whenever it gives positions: load_in when its zero is "
                 "where the load-in adherend still carries the whole load (the joint's start), load_out when its zero is where the "
                 "load-out adherend carries the whole load. The steps are numbered from the joint's start either way, so with load_out "
                 "the step at the largest positions is step 1; the answers are then given at the sentence's own positions",
    "steps.<n>.load_in_thickness": "the load-in adherend's thickness in that step",
    "steps.<n>.load_out_thickness": "the load-out adherend's thickness in that step",
    "steps.<n>.load_in_half_thickness": "half of the load-in adherend's thickness in that step, where the sentence gives half: a middle plate it writes as 2t or as twice "
                                        "another thickness, or half of it on one side of the plane of symmetry; in place of its thickness, which is worked out from it, never by you",
    "steps.<n>.load_out_half_thickness": "half of the load-out adherend's thickness in that step, the same way",
    "steps.<n>.load_in_plies": "the load-in adherend's thickness in that step as a number of its plies",
    "steps.<n>.load_out_plies": "the load-out adherend's thickness in that step as a number of its plies",
    "steps.<n>.load_in_modulus": "the load-in adherend's own modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_out_modulus": "the load-out adherend's own modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_in_shear_modulus": "the load-in adherend's own in-plane shear modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_out_shear_modulus": "the load-out adherend's own in-plane shear modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_in_transverse_shear_modulus": "the load-in adherend's own transverse shear modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_out_transverse_shear_modulus": "the load-out adherend's own transverse shear modulus in that step, only where the sentence gives one for it",
    "steps.<n>.load_in_thermal_expansion": "the load-in adherend's own coefficient of thermal expansion in that step, only where the sentence gives one for it",
    "steps.<n>.load_out_thermal_expansion": "the load-out adherend's own coefficient of thermal expansion in that step, only where the sentence gives one for it",
    "steps.<n>.load_in_layup": "the load-in adherend's own layup in that step, exactly as written, only where the sentence gives one for that step",
    "steps.<n>.load_out_layup": "the load-out adherend's own layup in that step, exactly as written, only where the sentence gives one for that step",
    "check.criterion": f"the criterion the plies are checked by, only where the sentence names one: {', '.join(JOINT_CRITERIA)}",
    "check.f12_star": "the Tsai-Wu interaction term (F12*, f12*), only where the sentence writes it",
    "temperature.cure": "the temperature the joint was cured or bonded at, where it is free of stress, with its degrees: only with temperature.service, in a sentence that "
                        "works the stress of cooling from it. The change is worked out from the two, never by you",
    "temperature.service": "the temperature the joint is at when it is loaded or examined (its final, operating or service temperature), with its degrees",
    "temperature.change": "the temperature change itself where the sentence gives it as one number and not as two temperatures: negative where the joint is cooled, "
                          "whichever way the sentence writes it (cooled by 200 °F is -200), positive where it is heated; in place of the two temperatures",
    "transverse.share": "the share of each adherend's thickness taken to shear with the bond, only where the sentence writes one; a third when it does not",
    "transverse.divisor": "the same share where the sentence writes it as a divisor, the 3 or the 4 its formula divides each thickness by, in place of transverse.share",
    "bondline.from": "the thinnest bondline of a range the sentence asks the answer over", "bondline.to": "the thickest bondline of that range",
    "bondline.count": "how many thicknesses between the two, only where the sentence writes how many",
    "adhesives.count": f"the number of adhesives the joint is worked for, one at a time, at most {MAX_ADHESIVES}",
    "adhesives.<n>.shear_modulus": "an adhesive's shear modulus", "adhesives.<n>.thickness": "the bondline's thickness",
    "adhesives.<n>.shear_strength": "the adhesive's shear strength or allowable shear stress, where its elastic limit is reached",
    "adhesives.<n>.peel_strength": "the stress across the bondline the adhesive takes: its peel strength, flatwise or tensile strength, as a stress; never a peel strength "
                                   "given as a force per width (N/mm, lbf/in), which is not one, and never its shear strength",
    "adhesives.<n>.tensile_modulus": "the adhesive's own Young's modulus, its modulus in tension, where the sentence gives one beside its shear modulus",
    "adhesives.<n>.plastic_strain": "the shear strain the adhesive takes past its elastic limit before it fails (its plastic shear strain, "
                                    "gamma_p), where the sentence gives one: a ratio as written, or with % where it writes a percentage; 0 where the sentence says "
                                    "the adhesive is linear or elastic to failure, or brittle",
    "adhesives.<n>.plastic_ratio": "the plastic shear strain where the sentence gives it as so many times the elastic one (gamma_p / gamma_e "
                                   "= 20, a ductility ratio): that number, in place of plastic_strain, which is worked out from it, never by you",
    "adhesives.<n>.failure_strain": "the whole shear strain the adhesive fails at, elastic and plastic together (gamma_e + gamma_p, a shear "
                                    "strain at failure or at break, an ultimate or largest shear strain), in place of plastic_strain, which is "
                                    "worked out from it, never by you",
    "adhesives.<n>.design_strain": "a shear strain the sentence asks the load at, or designs the bond to (the load that brings the adhesive to 12 %, an allowable or "
                                   "design shear strain): the whole strain, elastic and plastic together, as written",
    "adhesives.<n>.design_share": "the same where the sentence gives it as the elastic strain and a share of the plastic one (gamma_e + 0.25 gamma_p, a quarter of the "
                                  "plastic strain): that share, 0.25 or 25 with %, in place of design_strain, which is worked out from it, never by you",
    "adhesives.<n>.name": "the adhesive's name, words of the sentence",
    "applied.load": "the load along the joint per unit width (Nx), tension positive, where the sentence writes it per unit width",
    "applied.shear": "the shear load in the joint's plane per unit width (Nxy, a shear flow), which shears one adherend past the other along the bond's "
                     "own length; never a load along the joint, which pulls the bond in shear too. 0 takes off the one the joint holds",
    "applied.force": "the load as a total force, tension positive, where the sentence writes a force and not a load per unit width; "
                     "with applied.width, and the joint's load per unit width is worked out from the two",
    "applied.sense": "push or pull: which way the load goes, stated only where the sentence speaks of a push or of something compressed",
    "safety.factor": "the factor of safety the joint has to keep on its load, by whatever name, as a number of 1 or more; 1 to take it off. It is kept with the joint",
    "applied.width": "the width the load acts on (the joint's width across the load), where the sentence writes it",
    "held.<n>.load": "a load along the joint (Nx) held while the shear load is raised to the elastic limit, where the sentence asks the limit of one "
                     "with the other held at a value; one held load for each case it asks, numbered from 1, each a single value",
    "held.<n>.load_share": "the same held load where the sentence gives it as a share of its own elastic limit (Nx = 0.25 of (Nx) at its elastic "
                           "limit, 85 % of it): that share, never the load worked out by you",
    "held.<n>.shear": "a shear load in the plane (Nxy) held while the load along the joint is raised to the elastic limit",
    "held.<n>.shear_share": "the same held shear load as a share of its own elastic limit",
    "stations.divisions": "how many equal parts each step is divided into for the shear stress reported along it, only when the sentence "
                          "asks for places along each step: the count it writes for each step's parts, or the word it writes for "
                          "the places themselves, " + ", ".join(f"{word} ({parts} parts)" for word, parts in (("middle, mid-length or halfway", 2), ("thirds", 3), ("quarter points", 4))),
}

# What a check of the hand answer by the solid model states (ADR-0231 amendment 4): what the joint's table does not hold and a solid
# needs. A check step's paths, never a description's; every one but the adhesive's number is required, and none is assumed (ADR-0003).
SOLID_WORDS = {
    "solid.width": "a check step's: the width of the joint the solid models, with its unit",
    "solid.poisson_load_in": "a check step's: the load-in adherend's Poisson's ratio",
    "solid.poisson_load_out": "a check step's: the load-out adherend's Poisson's ratio",
    "solid.poisson_adhesive": "a check step's: the adhesive's Poisson's ratio",
    "solid.adhesive": "a check step's: which adhesive is checked, by its number from 1, where the sentence says; the first otherwise",
}
SOLID_NEEDS = {"solid.width": "the width modelled", "solid.poisson_load_in": "the load-in adherend's Poisson's ratio",
               "solid.poisson_load_out": "the load-out adherend's Poisson's ratio", "solid.poisson_adhesive": "the adhesive's Poisson's ratio"}
PATH_WORDS |= SOLID_WORDS
# A derivation's own (amendment 38): each letter as the sentence writes it, and how the joint they are of is made. None is a value.
SYMBOL_CHOICES = {"symbol.ends": ENDS, "symbol.load_at": AT, "symbol.origin": ORIGINS, "symbol.middle": MIDDLE_SIDES, "symbol.loading": LOADINGS, "symbol.alike": ALIKE}
SYMBOL_STEPS = {"symbol.steps": "count", "symbol.places": "places"}  # of a joint of several steps (ADR-0238)
SYMBOL_NAMES = {"symbol.load_in.name": "load_in", "symbol.load_out.name": "load_out"}
SYMBOL_WORDS = {
    "symbol.ends": "a derive step's: lap where each adherend ends at one end of the bond and the load goes over whole; doubler where the load-out one is bonded on one that runs on past both its ends; "
                   "anchor where one adherend is pulled and the other held at the same end of the bond, and both are free at the other end",
    **{f"symbol.{key}": f"a derive step's: the letter the sentence writes for {words}" for key, words in SYMBOLS.items()},
    "symbol.load_in.name": "a derive step's: what the sentence calls the load-in adherend, in its words", "symbol.load_out.name": "a derive step's: what it calls the load-out adherend",
    "symbol.load_at": "a derive step's: the end of the bond the load comes in at, start (the smallest x) or end; start where the sentence does not say",
    "symbol.origin": "a derive step's: where x is measured from, middle or start of the bond; middle where the sentence does not say",
    "symbol.middle": "a derive step's: the adherend with one of the other bonded on each of its faces, load_in or load_out, its letters and the load the whole joint's; left out for one bond",
    "symbol.loading": "a derive step's: along for a load along the joint, shear for a shear load in its plane; along where the sentence does not say",
    "symbol.alike": "a derive step's: modulus, thickness or both, where the sentence says in words that the two adherends have the same",
    "symbol.steps": "a derive step's: how many steps the joint in letters has, where it has more than one; its answer is then the loads at the joint's ends and the equations of the "
                    "loads where the steps meet, a row of a matrix each, with what each row says",
    "symbol.places": "a derive step's of a joint of several steps: the letters the sentence gives the places at the steps' ends, in order from the joint's start and one more than the "
                     "steps, with commas between them (A, B, C, D), only where it writes them",
}
PATH_WORDS |= SYMBOL_WORDS

# Offered only where the sentence asks for typical or published values (ADR-0240): each names a record of the library, and code fills in its values.
TYPICAL_WORDS = {
    "adhesives.<n>.library": "the library's adhesive whose published values fill what the sentence leaves out of that adhesive, by its id in the list of typical, with no unit; "
                             "with every value the sentence does write for it under its own path",
    "adherends.load_in.library": "the library's ply whose published values fill what the sentence leaves out of the load-in adherend's ply, by its id in the list of typical, with no "
                                 "unit; with its layup as the sentence writes it", "adherends.load_out.library": "the same for the load-out adherend"}
_TYPICAL_PATH = re.compile(r"(?P<row>adhesives\.(?:[1-9]\d?|all)|adherends\.load_(?:in|out))\.library")

JOINT_TOOL_WORDS: dict[str, tuple[str, dict[str, str]]] = tool_list.step_words("joint_planner", JOINT_TOOLS, "joint")


def joint_digest(joint: dict[str, Any]) -> str:
    """The SHA-256 of the joint's table as the page holds it, the plan's `base`: as a repair's (`repair_digest`)."""
    return repair_digest(joint)


NOT_A_NAME = frozenset("a an and at by for from in into is it its joint load of off on one or out over that the this to under with".split())


def _called(names: list[str | None], sentence: str) -> list[list[str]]:
    """For each row, the sentence's own words that are in that row's name and in no other row's: "left" of the left and the right
    laminate. They tell the model which row the sentence means and hold nothing the sentence does not (R-11, amendment 25). A
    letter or a number is only one with the word before it ("plate B", "film 73"), or "a plate" would name plate A."""
    split = [re.findall(r"\w+", (name or "").lower()) for name in names]
    said = re.findall(r"\w+", sentence.lower())
    text = f" {' '.join(said)} "
    out: list[list[str]] = []
    for at, words in enumerate(split):
        others = {word for other, row in enumerate(split) if other != at for word in row}
        found = []
        for n, word in enumerate(words):
            short = len(word) == 1 or word.isdigit()
            if word in others or not short and word in NOT_A_NAME or short and n == 0:
                continue
            phrase = f"{words[n - 1]} {word}" if short else word
            if f" {phrase} " in text and phrase not in found:
                found.append(phrase)
        out.append(found)
    return out


def _held(joint: dict[str, Any], sentence: str = "") -> dict[str, Any]:
    """The joint as it stands, each value written with its unit ("0.25 mm", so a question back may name it as it was shown, ADR-0139
    amendment 1), whether each adherend and adhesive is named, and the words the sentence calls it by, never the name (R-11)."""
    system = UNIT_SYSTEMS.get(joint.get("units"), UNIT_SYSTEMS["mm-MPa"])

    def written(row: dict[str, Any], kinds: dict[str, str | None]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in row.items():
            if key == "name":
                continue
            kind = kinds.get(key)
            if key in ("library", "dataset"):
                out["ply_from_the_library"] = True
                continue
            out[key] = f"{value:g} {system[kind][1]}" if kind and kind not in ("strain", "share", "portion", "count", "poisson", "layup") and isinstance(value, (int, float)) and not isinstance(value, bool) else value
        return out | ({"named": "name" in row} if "name" in kinds else {})

    adherends = joint.get("adherends") if isinstance(joint.get("adherends"), dict) else {}
    rows = lambda table: [row for row in joint.get(table) or [] if isinstance(row, dict)]  # noqa: E731
    load = (joint.get("applied") or {}).get("load")
    name = lambda row: row["name"] if isinstance(row.get("name"), str) else None  # noqa: E731
    sides = [side for side in ("load_in", "load_out") if isinstance(adherends.get(side), dict)]
    called = dict(zip(sides, _called([name(adherends[side]) for side in sides], sentence), strict=True))
    glues = _called([name(row) for row in rows("adhesives")], sentence)
    known = lambda row, words: row | ({"called_in_the_sentence": words} if words else {})  # noqa: E731
    return {"units": joint.get("units"),
            **({"middle": joint["middle"]} if joint.get("middle") in MIDDLES else {}),
            **({"doubler": DOUBLER} if joint.get("doubler") == DOUBLER else {}),
            "adherends": {side: known(written(row, ADHEREND_KEYS | PLY_KEYS), called.get(side)) for side, row in adherends.items() if isinstance(row, dict)},
            "steps": [written(row, STEP_KEYS | STEP_LAYUPS) for row in rows("steps")],
            "adhesives": [known(written(row, ADHESIVE_KEYS), words) for row, words in zip(rows("adhesives"), glues, strict=True)],
            "load": None if not isinstance(load, (int, float)) else f"{load:g} {system['N'][1]}",
            **({"safety_factor": factor} if isinstance(factor := (joint.get("safety") or {}).get("factor"), (int, float)) else {}),
            **({"shear_load": f"{shear:g} {system['N'][1]}"} if isinstance(shear := (joint.get("applied") or {}).get("shear"), (int, float)) else {}),
            **({"transverse_share": share} if isinstance(share := (joint.get("transverse") or {}).get("share"), (int, float)) else {}),
            **({"temperature": {key: f"{value:g} {DEGREES[system['delta_T'][1]]}" for key, value in joint["temperature"].items() if isinstance(value, (int, float))}}
               if isinstance(joint.get("temperature"), dict) else {}),
            **({"bondline_thicknesses": written(joint["bondline"], BONDLINE_KEYS)} if isinstance(joint.get("bondline"), dict) else {}),
            **({"held": [written(row, HELD_KEYS) for row in rows("held")]} if joint.get("held") else {}),
            **({"load_width": f"{width:g} {system['length'][1]}"} if isinstance(width := (joint.get("applied") or {}).get("width"), (int, float)) else {}),
            # the end the engineer's positions are measured from, where it is not the joint's start at 0 (amendment 12)
            **({"positions": {"measured_from": axis.get("from", "load_in"),
                              **({"zero_at": f"{axis['offset']:g} {system['length'][1]}"} if isinstance(axis.get("offset"), (int, float)) else {})}}
               if isinstance(axis := joint.get("axis"), dict) and axis else {}),
            **({"plies_checked": written(joint["check"], CHECK_KEYS)} if isinstance(joint.get("check"), dict) and joint["check"] else {}),
            "divisions": (joint.get("stations") or {}).get("divisions", 1)}


DEGREES = {"degC": "°C", "degF": "°F", "K": "K"}


def joint_view(ask: str, joint: dict[str, Any], refused: dict[str, Any] | None = None) -> dict[str, Any]:
    """What the model is shown: the sentence; the joint as it stands, null where none is stated yet (amendment 31); the paths a
    description states; and the tools."""
    view: dict[str, Any] = {
        "sentence": ask, "joint": _held(joint, ask) if joint else None, "paths": [{"path": path, "is": words} for path, words in PATH_WORDS.items()],
        "tools": [{"name": name, "does": JOINT_TOOL_WORDS[name][0], "takes": dict(JOINT_TOOL_WORDS[name][1])} for name in JOINT_TOOLS]}
    if typical_values.asked(ask):  # published values stand in for what the sentence leaves out only where it asks for them (ADR-0240)
        view["paths"] += [{"path": path, "is": words} for path, words in TYPICAL_WORDS.items()]
        view["typical"] = typical_values.shown()
    view["design_paths"] = [{"path": path, "is": words} for path, words in DESIGN_WORDS.items()]
    if refused is not None:
        view["refused"] = {"plan": refused["plan"], "reasons": list(refused["reasons"])}
    return view


def joint_schema() -> dict[str, Any]:
    text = {"type": "string"}
    entry = {"type": "object", "properties": {"path": text, "value": text, "unit": text}, "required": ["path", "value", "unit"],
             "additionalProperties": False}
    return _schema(list(JOINT_TOOLS), {"stated": {"type": "array", "items": entry}, "whole": _nullable({"type": "boolean"}),
                                       "question": _nullable(text), "asks": _nullable({"type": "string", "enum": list(JOINT_ASKS)}),
                                       "form": _nullable({"type": "string", "enum": list(JOINT_FORMS)}), "between": _nullable({"type": "boolean"}),
                                       "cases": _nullable({"type": "array", "items": {"type": "object", "properties": {"name": text, "stated": {"type": "array", "items": entry}},
                                                                                      "required": ["name", "stated"], "additionalProperties": False}})})


def _design_held(entries: Any, sentence: str) -> tuple[list[dict[str, Any]], list[str]]:
    """What a design is held to, in the engine's form: every value the sentence's with its unit as written; or why not."""
    out: list[dict[str, Any]] = []
    reasons: list[str] = []
    for n, entry in enumerate(entries if isinstance(entries, list) else [], start=1):
        path = entry.get("path") if isinstance(entry, dict) else None
        if path not in DESIGN_PATHS:
            reasons.append(f"its value {n} is under {path!r}; a design is held to {', '.join(DESIGN_PATHS)}")
            continue
        written, unit = plain_value(str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None)
        kind = DESIGN_PATHS[path]
        if kind is AIMS:
            if unit is not None or written not in AIMS:
                reasons.append(f"{path} is one of {', '.join(AIMS)}, with no unit, not {written!r}")
            else:
                out.append({"path": path, "value": written, "unit": None})
            continue
        if is_working(written):
            entry, reason = worked_entry(path, written, unit, kind, sentence)
            if reason:
                reasons.append(reason)
            else:
                out.append(entry)
            continue
        value, reason = _number(written, sentence, path)
        if reason:
            reasons.append(reason)
            continue
        if kind == "times":
            out.append({"path": path, "value": float(value), "unit": None})  # "20X the thickness": the model may write the X as its unit
            continue
        converted, unit_reason = _unit(unit, sentence)
        converted = converted if unit_reason else _spelled(converted, kind)
        missing = None if unit_reason else _no_unit(value, converted, sentence) or kept_reason(value, converted, sentence, takes=kind)
        if unit_reason or missing:
            reasons.append(f"{path}: {unit_reason or missing}")
        else:
            out.append({"path": path, "value": float(value), "unit": converted})
    return out, reasons


IMPROVE_LINE = {"failure": "Try each input higher and lower, and rank what raises the load the joint fails at", "peak": "Try each input higher and lower, and rank what lowers the largest shear stress"}


def _design_line(options: list[dict[str, Any]], held: list[dict[str, Any]]) -> str:
    """A design step in words: what is chosen from, and what it is held to, as the sentence wrote them."""
    said = {"damage": "over damage {} long", "longest": "no longer than {}", "width": "{} wide", "ledge": "at least {} past the damage", "ledge_thicknesses": "at least {} thicknesses past the damage",
            "drop": "at least {} for each ply dropped", "load": "to carry at least {}", "shear": "to carry at least {} of in-plane shear", "aim": "the {} of them", "transfer_lengths": "the plastic zone and {}/λ long"}
    named = [option["name"] for option in options if option["name"]]
    limits = [said[entry["path"].rpartition(".")[2]].format(f"{entry['value']:g} {entry['unit'] or ''}".strip() if isinstance(entry["value"], (int, float)) else entry["value"]) for entry in held]
    ruled = any(entry["path"] == "design.transfer_lengths" for entry in held)
    return "; ".join(["Size the shortest overlap by the rule stated" if ruled else "Choose the plies and the lengths of the bond by working each one", *([f"choose from {', '.join(named)}"] if named else []), *limits])


def _kind(found: tuple[str, Any, str]) -> str | None:
    """What a path's value is: "units", "count", a quantity converted as, or None for words."""
    table, _, key = found
    if table == "units":
        return "units"
    if table in ("axis", "middle", "doubler"):
        return table
    if table == "steps" and (key in ("from", "to") or key.startswith("half_") or "_half_" in key):
        return "length"
    if key in ("count", "load_in_plies", "load_out_plies", "plies_per_step", "plies") or table == "stations":
        return "count"
    if table == "applied":
        return {"load": "N", "shear": "N", "force": "force", "width": "length"}[key]
    if table == "held":
        return HELD_KEYS[key]
    if table == "bondline":
        return BONDLINE_KEYS[key]
    if table == "temperature":
        return TEMPERATURE_KEYS[key]
    if table == "check":
        return CHECK_KEYS[key]
    if table == "safety":
        return "ratio"
    if table == "transverse":
        return "share" if key == "share" else "ratio"
    if key == "ply_thickness":
        return "length"
    if key in ("plastic_ratio", "failure_strain"):
        return "ratio" if key == "plastic_ratio" else "strain"
    return {"adherends": ADHEREND_KEYS | PLY_KEYS, "steps": STEP_KEYS | STEP_LAYUPS, "adhesives": ADHESIVE_KEYS}[table][key]


# Where a name ends and what the sentence says of it begins: "Adhesive A is a film", "film FM, 0.12 mm thick", "paste (two-part)".
_NAME_ENDS = re.compile(r"\s+(?:is|are|was|were)\s+|\s*[,:;(]")


def _name_only(written: str) -> str:
    """A name without the clause that describes it (amendment 11): a model that quotes "Adhesive A is a film" as the name gives every
    answer that reads "Adhesive A is a film has the highest limit". The words before the clause are still the sentence's."""
    return _NAME_ENDS.split(written, maxsplit=1)[0].strip() or written


def _row_whole(found: tuple[Any, Any, Any], entries: list[Any]) -> bool:
    """Whether a name's own row is stated whole beside it, so the engine puts a new row there and no name of the one before is left."""
    table, index, _ = found
    paths = {entry.get("path") for entry in entries if isinstance(entry, dict)}
    if table == "adherends" and all(f"{table}.{index}.{key}" in paths for key in ("layup", "E1", "E2", "G12", "nu12")):
        return True  # stated by its plies (amendment 29)
    return all(f"{table}.{index}.{key}" in paths for key in (("modulus",) if table == "adherends" else ("shear_modulus", "thickness")))


# a joint said in words to have no steps: "the same patch without the steps", "a non-stepped joint", "a plain lap", "a 6-ply patch of uniform thickness"
_UNSTEPPED = re.compile(r"\b(?:without|no|non|not|un|zero)[\s-]*(?:(?:any|the|its|these|those|such|being)\s+)*step(?:s|ped|ping)?\b"
                        r"|\b(?:plain|simple|straight|ordinary|regular|conventional|uniform|constant)\s+(?:[\w-]+\s+){0,3}?(?:one|laps?|joints?|patch|strap|splice|bond|overlap|doubler|repair)\b"
                        r"|\b(?:uniform|constant|full|equal)[\s-]+thickness\b|\bsingle[\s-]+(?:step|lap|overlap)\b", re.I)


def _one_of(path: str, entries: list[Any], sentence: str) -> bool:
    """Whether a count of one is the sentence's though it writes no 1, and one row at most is stated: it speaks of no steps, or adhesives, in the plural,
    or of a joint with no steps beside a stepped one (ADR-0238 amendment 3)."""
    if path.endswith(".plies_per_step"):  # "every ply runs 12 mm further than the one above it"
        return bool(re.search(r"\b(?:each|every|one|single)\s+(?:\w+\s+)?(?:ply|layer)\b", sentence, re.I))
    table = path.partition(".")[0]
    rows = {str(entry.get("path")).split(".")[1] for entry in entries if isinstance(entry, dict) and str(entry.get("path")).startswith(f"{table}.")}
    said = not re.search(rf"\b{table}\b", sentence, re.I) or table == "steps" and bool(_UNSTEPPED.search(sentence))
    return table in ("steps", "adhesives") and rows <= {"count", "all", "1"} and said


def _written_word(path: str, written: str, kind: str, sentence: str) -> tuple[str, str | None]:
    """A layup, the side an adherend's plies end at, or a criterion as the engine takes it (amendment 29), or why it is not the sentence's."""
    if kind == "layup":
        return written, layup_written(written, sentence, path)
    if kind == "face":
        if written not in DROPPED_AT:
            return written, f"{path} is one of {', '.join(DROPPED_AT)}, not {written!r}"
        return written, None if dropped_side_written(sentence) else f"the sentence does not say on which side the plies end from step to step: {path} is not stated, or the plan asks"
    named = re.sub(r"[\s-]+", "_", written.lower())
    if named not in JOINT_CRITERIA:
        return written, f"{path} is one of {', '.join(JOINT_CRITERIA)}, not {written!r}"
    return named, None if CRITERION_WRITTEN[named].search(sentence) else f"the sentence does not name {named}: a criterion is stated only where it is named"


CRITERION_WRITTEN = {"max_stress": re.compile(r"\bmax(?:imum)?[\s_-]*stress\b", re.I), "tsai_hill": re.compile(r"\btsai[\s_-]*hill\b", re.I),
                     "tsai_wu": re.compile(r"\btsai[\s_-]*wu\b", re.I)}


_MEASURED = {name for kind in ("modulus", "length", "N") for name in units_of(kind)}  # what says which units a joint is stated in
_INCH_POUND = {"in", "psi", "ksi", "Msi", "lb/in", "kip/in"}
_PER_METRE = re.compile(r"\bSI\b|\b[kM]?N\s*/\s*m\b|\b[kM]?N\s+per\s+met(?:re|er)\b")


def _typical(entries: Any, sentence: str) -> tuple[Any, list[dict[str, Any]], list[str], list[str]]:
    """A description's entries with those that name a library record taken out, the record's published values they stand for (ADR-0240), what the step
    says of them, and why one is not taken. What the sentence states of the same row stays the sentence's."""
    named = [entry for entry in entries if isinstance(entry, dict) and _TYPICAL_PATH.fullmatch(str(entry.get("path")))] if isinstance(entries, list) else []
    if not named:
        return entries, [], [], []
    rest, filled, said, reasons = [entry for entry in entries if entry not in named], [], [], []
    stated = {str(entry.get("path")) for entry in rest if isinstance(entry, dict)}
    stated |= {f"adhesives.{number}.{path.split('.')[2]}" for path in stated if path.startswith("adhesives.all.") for number in range(1, MAX_ADHESIVES + 1)}
    for entry in named:
        row = _TYPICAL_PATH.fullmatch(entry["path"])["row"]
        kind = typical_values.ADHESIVE if row.startswith("adhesives.") else typical_values.PLY
        record, reason = typical_values.record(str(entry.get("value") or "").strip(), kind, sentence)
        if reason:
            reasons.append(reason)
            continue
        values = typical_values.filled(record, kind, row, stated)
        filled += values
        roles = {"ply_thickness": "tply"}
        used = [roles.get(key, key) for key in (value["path"].rpartition(".")[2] for value in values) if key != "name"]
        note = typical_values.words(record, kind, sentence, used) if used else None
        said += [note] if note and note not in said else []
    return rest, filled, said, reasons


def _own_units(entries: list[dict[str, Any]], whole: bool, sentence: str, held: str | None = None) -> list[dict[str, Any]]:
    """A joint stated whole with every length, modulus and load in inches and pounds, and no unit system named, is answered in those: with none
    named the engine's own millimetres would answer it (amendment 41). So is one in millimetres whose plan names SI, which neither
    the sentence nor the joint on the page does: SI's loads here are in N/m, and a joint of millimetres is asked for in N/mm (ADR-0238 amendment 2)."""
    carried = {entry["unit"] for entry in entries if entry["unit"] in _MEASURED}
    if whole and held != "SI" and "mm" in carried and not _PER_METRE.search(sentence):
        return [{**entry, "value": "mm-MPa"} if entry["path"] == "units" and entry["value"] == "SI" else entry for entry in entries]
    if not whole or any(entry["path"] == "units" for entry in entries) or not carried or not carried <= _INCH_POUND:
        return entries
    return [{"path": "units", "value": "US", "unit": None}, *entries]


# a bond with no length given and none needed: "a very long overlap", "long enough that more adds nothing", "an infinitely long joint"
_LONG_BOND = re.compile(r"\b(?:very|infinite(?:ly)?|sufficiently|semi-?infinite(?:ly)?|extremely|really|arbitrarily)[\s-]+long\b|\binfinite\s+(?:overlap|length|lap|bond|joint)|\blong\s+enough\s+(?:that|for|so)\b"
                        r"|(?<!mm\s)(?<!in\s)(?<!cm\s)(?<!\dm\s)(?<!inch\s)(?<!inches\s)(?<!mm-)(?<!in-)(?<!inch-)(?<!\")(?<!as\s)(?<!how\s)\blong[\s-]+(?:overlap|lap|bond|bondline|joint)\b|\b(?:overlap|lap|bond\w*|joint)\s+is\s+long\b|\bhowever\s+long\b|\bregardless\s+of\s+(?:the\s+)?(?:overlap|length)", re.I)


def _stated(entries: Any, sentence: str, held: float | None = None, apart: bool = False) -> tuple[list[dict[str, Any]], list[str]]:
    """A description's entries in the engine's form (`describe_joint`'s): every path on offer, every number and count the sentence's
    with its unit as written, every name words of the sentence, a unit system one on offer; or why not. `held` is the joint's
    factor of safety, and `apart` says that joints side by side each state their own."""
    if not isinstance(entries, list) or not entries:
        return [], ["a description states at least one value"]
    out, reasons = [], []
    for n, entry in enumerate(entries, start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, (written, unit) = entry.get("path"), plain_value(str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None)
        found = stated_path(path)
        if found is None:
            reasons.append(f"{path!r} is not a path a description states")
            continue
        kind = _kind(found)
        if path == "safety.factor":  # stated once, as the sentence writes it; a value with the factor worked into it is refused (`factored_values`)
            factor, unsettled = joint_factor.stated_factor(written, unit, sentence, held, apart)
            if unsettled:
                reasons.append(f"{path}: {joint_factor.UNSETTLED}")
            elif factor is None:
                reasons.append(f"{path}: {written} is not a number the sentence writes")
            else:
                out.append({"path": path, "value": factor, "unit": None})
            continue
        if kind == "count" and unit is None and written.lstrip("= ") == "1" and _one_of(path, entries, sentence):
            out.append({"path": path, "value": 1, "unit": None})
            continue
        if path in ("steps.1.length", "steps.all.length") and written.lower() == LONG and unit is None:
            if _LONG_BOND.search(sentence):
                out.append({"path": "steps.1.length", "value": LONG, "unit": None})
            else:
                reasons.append(f"{path} is {LONG} only where the sentence says that the bond is long, or that a longer one changes nothing")
            continue
        if is_working(written):
            entry, reason = worked_entry(path, written, unit, kind, sentence)
            if not reason and kind == "delta_T" and (turned := _cooling(entry["value"], sentence)):
                reason = f"{path}: {turned}"
            if reason:
                reasons.append(reason)
            else:
                out.append(entry)
            continue
        if kind == "axis":
            if unit is not None or written not in AXIS_ENDS:
                reasons.append(f"axis.from is one of {', '.join(AXIS_ENDS)}, with no unit, not {written!r}")
            else:
                out.append({"path": path, "value": written, "unit": None})
            continue
        if kind == "middle":
            if unit is not None or written not in (*MIDDLES, SINGLE):
                reasons.append(f"middle is one of {', '.join(MIDDLES)} or {SINGLE}, with no unit, not {written!r}")
            else:
                out.append({"path": path, "value": written, "unit": None})
            continue
        if kind == "doubler":
            if unit is not None or written not in (DOUBLER, SINGLE):
                reasons.append(f"doubler is {DOUBLER} or {SINGLE}, with no unit, not {written!r}: the doubler is stated as the load-out adherend")
            else:
                out.append({"path": path, "value": written, "unit": None})
            continue
        if kind in ("layup", "face", "criterion"):
            named, reason = _written_word(path, written, kind, sentence)
            reason = f"{path} is written with no unit" if unit is not None else reason
            if reason:
                reasons.append(reason)
            else:
                out.append({"path": path, "value": named, "unit": None})
            continue
        if kind in ("units", None):
            if unit is not None:
                reasons.append(f"{path} is stated in words, and takes no unit")
            elif kind == "units" and written not in UNIT_SYSTEMS:
                reasons.append(f"units is one of {', '.join(UNIT_SYSTEMS)}, not {written!r}")
            elif kind is None and not name_written(written, sentence) and settling() and _row_whole(found, entries):
                continue  # the row's values are the sentence's, and no answer needs the name: the row has none
            elif kind is None and not name_written(written, sentence):
                reasons.append(f"{path} {written!r} is not words the sentence writes")
            else:
                out.append({"path": path, "value": written if kind == "units" else _name_only(written), "unit": None})
            continue
        if kind == "count":
            listed = rows_listed(path.partition(".")[0], entries) if path in ("steps.count", "adhesives.count") else None
            count, reason = (listed, None) if listed and written.lstrip("= ") == str(listed) else _parts(written, sentence) if path == "stations.divisions" else _count(written, sentence, path)
            if reason or unit is not None:
                reasons.append(reason or f"{path} is a count, and takes no unit")
            else:
                out.append({"path": path, "value": count, "unit": None})
            continue
        if path == "applied.load" and re.fullmatch(r"[-+]?0(?:\.0*)?", written) and _NO_LOAD.search(sentence):
            out.append({"path": path, "value": 0.0, "unit": None})  # "with no load applied": the nought is the words'
            continue
        if kind == "strain" and path.endswith(".plastic_strain") and unit is None and re.fullmatch(r"0(?:\.0*)?", written) and _BRITTLE.search(sentence):
            out.append({"path": path, "value": 0.0, "unit": None})  # "linear to failure": the nought is the words'
            continue
        value, reason = _number(written, sentence, path)
        if reason:
            reasons.append(reason)
            continue
        if kind == "poisson":
            if unit is not None:
                reasons.append(f"{path} is a ratio, and takes no unit")
            else:
                out.append({"path": path, "value": float(value), "unit": None})
            continue
        if kind in ("alpha", "delta_T", "temperature"):
            named, reason = _degree_unit(value, unit, kind, sentence)
            reason = reason or (_cooling(value, sentence) if kind == "delta_T" else None)
            if reason:
                reasons.append(f"{path}: {reason}")
            else:
                out.append({"path": path, "value": float(value), "unit": named})
            continue
        converted, unit_reason = _unit(unit, sentence)
        converted = converted if unit_reason else _spelled(converted, kind)
        missing = None if unit_reason else _percent_left(value, converted, sentence) if kind in ("strain", "ratio", "share", "portion") else (
            _no_unit(value, converted, sentence) or kept_reason(value, converted or _other_ends_unit(path, entries), sentence, takes=kind))
        if unit_reason or missing:
            reasons.append(unit_reason or missing)
            continue
        out.append({"path": path, "value": float(value), "unit": converted})
    return out, reasons


def _other_ends_unit(path: str, entries: Any) -> str | None:
    """The unit the other end of a range is given in, which stands for both ("0.001 to 0.05 in": from 0.001, to 0.05 in); None where the path is no end of one."""
    head, _, end = path.rpartition(".")
    other = {"from": "to", "to": "from"}.get(end)
    return next((str(entry.get("unit")).strip() or None for entry in entries if isinstance(entry, dict) and entry.get("path") == f"{head}.{other}" and entry.get("unit")), None) if other else None


# a temperature's scale where a sentence writes one: "°F", "deg C", "degrees Fahrenheit", "300 F", "per K", "177C"
_SCALE = r"(?:(?:°|º|deg(?:rees?)?\b\.?)\s*(?P<a>[cfk]|celsius|fahrenheit|kelvin)\b|(?P<b>celsius|fahrenheit|kelvin)\b|(?<=[\d/])\s*(?P<c>[cfk])\b|(?<=per)\s+(?P<d>[cfk])\b)"
_COOLED = re.compile(r"\b(?:cool\w*|chill\w*|cold\w*|drop\w*|fall\w*|fell|decreas\w*|below\s+(?:that|it|this|(?:the\s+|its\s+)?(?:cur|bond)\w*))\b", re.I)
_BESIDE_CHANGE = r"\s*(?:(?:°|deg(?:rees?)?\b\.?)\s*(?:[CFK]\b|celsius\b|fahrenheit\b)?|[CFK]\b|celsius\b|fahrenheit\b|kelvin\b)\s*"
_UNDER = re.compile(_BESIDE_CHANGE + r"(?:lower|less|below|under|beneath|colder|cooler|down)\b(?!\s+(?:zero|freezing|0))", re.I)  # "40 °C lower than when bonded" (amendment 48)
_OVER = re.compile(_BESIDE_CHANGE + r"(?:higher|more|above|over|hotter|warmer|up)\b(?!\s+(?:zero|freezing|0))", re.I)
# what is done at the cure or said of it, and not the cured joint, which has its temperatures in use as well
_CURE = re.compile(r"\b(?:cures?|curing|stress[\s-]free|(?:cured|bond(?:ed|ing)?|glued)\b(?!\s+(?:\w+\s+){0,2}(?:joints?|laps?|plates?|patch|repair|assembly|parts?|doublers?|straps?|specimens?|coupons?|area|length)\b))\b(?<!after curing)(?<!once cured)", re.I)
_SERVICE = re.compile(r"\b(?:services?|works?|working|operat\w+|used?|in\s+use|uses|using|runs?|running|flies|flight|room|ambient|loaded)\b", re.I)
_CHANGE_TOLD = "asked, the engineer says that the joint is"
CHANGE_ASKED = 'Is the joint colder or warmer in use than when it was bonded? Answer "colder" or "warmer".'
_DEGREES_OF = r"\d+(?:\.\d+)?(?: ?(?:°|deg(?:rees?)?\.?)? ?(?:c|f|k|celsius|fahrenheit|kelvin)?)"
# the whole of an answer, and nothing beside it: "Colder.", "No, it is warmer in use.", "60 °C colder", "-60 °C" (amendment 48)
_CHANGE_ANSWER = re.compile(rf"(?:yes\W+|no[,.;] ?)?(?:(?:it|the (?:bonded |cured )?joint)(?:'s| is| will be) )?(?:(?P<size>{_DEGREES_OF}) )?(?:(?P<cold>colder|cooler)|warmer|hotter)(?: by (?P<by>{_DEGREES_OF}))?(?: in (?:use|service))?(?: than when (?:it was )?bonded)?")
_SIGNED_CHANGE = re.compile(rf"(?:(?:it is|it's|the change is) )?(?P<sign>[-+]) ?(?P<size>{_DEGREES_OF})")


def _side_told(value: Any, sentence: str) -> str | None:
    """Which way the words beside a temperature change say it goes: "cooled", "heated", "unclear" where they compare two temperatures and not which is the cure's,
    or None where they compare none. The change is the one in use less the one of the cure, so "cured 60 °C above the service temperature" is cooled."""
    told = set()
    for found in NUMBER.finditer(sentence):
        if (number := number_of(found.group())) is None or abs(number) != abs(value):
            continue
        after = sentence[found.end():]
        under, over = _UNDER.match(after), _OVER.match(after)
        if not (word := under or over):
            continue
        before = re.split(r"[.;?!]\s|,|\band\b|\bbut\b", sentence[:found.start()])[-1]
        beyond = re.split(r"[.;?!](?:\s|$)|,|\band\b|\bbut\b", after[word.end():])[0]
        cured, used = bool(_CURE.search(beyond)), bool(_SERVICE.search(beyond))
        subject_cured, subject_used = bool(_CURE.search(before)), bool(_SERVICE.search(before))
        if cured == used:  # what it is compared with is not named: plain only of a joint in use
            cured, used = subject_used and not subject_cured and not cured, False
        elif cured and subject_cured and not subject_used or used and (subject_used or not subject_cured):
            cured = used = False  # "used 40 °C below room temperature" compares with neither
        told.add("unclear" if cured == used else "cooled" if bool(under) == cured else "heated")
    return None if not told else told.pop() if len(told) == 1 else "unclear"


_HEATED = re.compile(r"\b(?:heat\w*|warm\w*|hot\w*|ris(?:es?|ing)|rose|increas\w*)\b", re.I)


# a joint asked about under its temperature alone, in words and with no nought written
_NO_LOAD = re.compile(r"\b(?:no|without\s+(?:any|a|an)?|zero|un)\s*[- ]?(?:\w+\s+){0,2}load(?:s|ed|ing)?\b|\b(?:thermal|temperature)[\s-]+(?:change\s+|effects?\s+|stress(?:es)?\s+)?(?:only|alone)\b|\bonly\s+(?:the\s+|a\s+)?(?:thermal|temperature)\b", re.I)


# an adhesive said to take no strain past its elastic one, in words and with no nought written (ADR-0238)
_BRITTLE = re.compile(r"\b(?:linear(?:ly)?|elastic(?:ally)?)(?:[\s,-]+(?:linear(?:ly)?|elastic(?:ally)?|right|all\s+the\s+way|up|until|til?l?))*\s+(?:to|until|till)\s+(?:its\s+|the\s+|final\s+)*(?:failure|fracture|rupture|break(?:ing|s)?|it\s+(?:fails|breaks|fractures))\b"
                      r"|\bbrittle\b|\bno\s+(?:plastic\w*|yield\w*|ductil\w*)\b", re.I)


def _scale(found: re.Match[str]) -> str:
    return {"c": "degC", "f": "degF", "k": "K"}[next(word for word in found.groupdict().values() if word)[0].lower()]


def _degree_unit(value: Any, unit: str | None, kind: str, sentence: str) -> tuple[str | None, str | None]:
    """The unit of a temperature, of its change or of a thermal expansion in the engine's spelling, from the ways each is written ("per °F",
    "in/in/°F", "°C", "degrees F"); or why it is not the sentence's: a scale it does not write, or another than it writes beside the number.
    A millionth the unit names is the number's own where the value has its power of ten already ("5 x 10^-6" with "x 10^-6 per °F")."""
    text = sentence.replace("º", "°")
    scales = {_scale(found) for found in re.finditer(_SCALE, text, re.I)}
    if unit is None:
        return (None, None) if not scales else (None, f"it is given with no unit, and the sentence writes its degrees: {', '.join(DEGREES[s] for s in sorted(scales))}")
    named = unit_named(unit)
    of = None if named is None else named.split("/")[-1]
    wanted = "per degree, as the sentence writes it (per °F)" if kind == "alpha" else "its degrees, as the sentence writes them (°F)"
    if of not in DEGREES or ("/" in named) != (kind == "alpha"):
        return None, f"{unit!r} is not a unit it takes: {wanted}"
    if of not in scales:
        return None, f"the sentence writes no {DEGREES[of]}"
    beside = [_scale(after) if (after := re.compile(r"\s*" + _SCALE, re.I).match(text, found.end())) else None
              for found in NUMBER.finditer(text) if (number := number_of(found.group())) is not None and abs(number) == abs(value)]
    if kind != "alpha" and beside and all(beside) and of not in beside:
        return None, f"the sentence writes {abs(value):g} {DEGREES[beside[0]]}, and the step gives it in {DEGREES[of]}"
    if kind == "alpha" and named.startswith("1e-6") and abs(value) < 0.001:
        named = f"1/{of}"
    return named, None


def _change_told(value: Any) -> str | None:
    """What the engineer, asked whether the joint is colder or warmer in use, has answered of this change: "cooled", "heated", or "unread" where the text is no
    answer to that question or writes another size, so it is asked again; None where it was not asked."""
    if not (answer := joint_words.answer_text(joint_words.told(CHANGE_ASKED))):
        return None
    found, signed = _CHANGE_ANSWER.fullmatch(answer), _SIGNED_CHANGE.fullmatch(answer)
    sizes = [size for size in ((found["size"], found["by"]) if found else (signed["size"],) if signed else ()) if size]
    if not (found or signed) or any(float(re.match(r"[\d.]+", size)[0]) != abs(value) for size in sizes):
        return "unread"
    return "cooled" if (found["cold"] if found else signed["sign"] == "-") else "heated"


def _cooling(value: Any, sentence: str) -> str | None:
    """Why the sign of a temperature change is not taken: the sentence only cools the joint and the step heats it, or the other way round, or its words compare
    two temperatures and leave open which is the cure's. The engineer is asked, and neither sign is offered to the plan in place of the other (amendment 48)."""
    if (said := _change_told(value)) == "unread":
        return f"the engineer's words after the question are no answer to it, so ask again: {CHANGE_ASKED}"
    if said:
        return None if (value < 0) == (said == "cooled") else f"{_CHANGE_TOLD} {'colder' if said == 'cooled' else 'warmer'} in use, so its change is {'negative' if said == 'cooled' else 'positive'}: {-value:g}, not {value:g}"
    side = _side_told(value, sentence)
    if side == "unclear":
        return f"whether the change of {abs(value):g} cools or heats the joint is not plain from the sentence, so ask: {CHANGE_ASKED}"
    cooled, heated = bool(_COOLED.search(sentence)), bool(_HEATED.search(sentence))
    if side is None and (cooled or heated) and re.search(r"\b(?:cured|bonded|glued)\s+(?:\w+\s+)?(?:hot|cold|warm|cool)\w*\s+(?:by|than)\b|\b(?:hotter|colder|warmer|cooler|higher|lower)\s+(?:cure|bonding|curing)\b", sentence, re.I):
        return f"the sentence compares the cure with the service temperature by {abs(value):g}, so ask: {CHANGE_ASKED}"
    if side is not None:
        cooled, heated = side == "cooled", side == "heated"
    size = re.escape(f"{abs(value):g}")
    equal = re.search(rf"=\s*\+?\s*{size}(?![\d.])", sentence)  # "dT = 40 °C" says its own sign
    if value > 0 and cooled and not heated and not equal or value < 0 and heated and not cooled and f"{abs(value):g}" in sentence and not re.search(rf"[-−–]\s*{size}", sentence):
        return f"the sentence's words {'cool' if cooled else 'heat'} the joint, and a change of {value:g} {'heats' if value > 0 else 'cools'} it, so ask: {CHANGE_ASKED}"
    return None


def _percent_left(value: Any, unit: str | None, sentence: str) -> str | None:
    """Why a strain or a share given with no unit is not the sentence's: it writes the number as a percentage everywhere it writes it ("40 %"),
    which read as a ratio is a hundred times too much."""
    beside = [bool(match.group(2)) for match in re.finditer(r"(?<![\d.])(\d+(?:\.\d+)?|\.\d+)\s*(%|per\s?cent\b)?", sentence, re.I) if float(match.group(1)) == float(value)]
    if unit is None and beside and all(beside):
        return f"the sentence writes {value} as a percentage, and the step gives it with no unit: its unit is %"
    return None


# A total force's unit as the engine spells it (its `FORCE_UNITS`), from the ways it is written.
FORCE_SPELLED = {"n": "N", "newton": "N", "newtons": "N", "kn": "kN", "kilonewton": "kN", "kilonewtons": "kN", "lb": "lb", "lbs": "lb",
                 "lbf": "lb", "pound": "lb", "pounds": "lb", "kip": "kip", "kips": "kip"}


def _spelled(unit: str | None, kind: str | None) -> str | None:
    """A load's unit in the engine's spelling where the sentence writes it in words (amendment 9): a load per unit width as "N per mm",
    "N per mm of width", "lb per inch", "kN for every metre" (`proposals.line_load_unit`, as a coupon's load is read), and a total
    force as "lbf" or "pounds". Any other unit goes on as it is, and the engine refuses one it has no name for in its words."""
    if unit is None:
        return None
    if kind in ("strain", "share", "portion"):
        plain = re.sub(r"[\s.]", "", unit).lower()
        return "%" if plain in ("%", "percent") else None if plain in ("in/in", "inch/inch", "mm/mm", "m/m", "strain") else unit
    if kind == "force":
        return FORCE_SPELLED.get(unit.lower(), unit)
    if kind == "N" and unit not in units_of("N") and (line := line_load_unit(unit)):
        return REPAIR_UNITS.get(f"{line[0]}/{line[1]}".lower(), unit)
    return unit


# Places along every step named by the word for them, each the number of equal parts it divides a step into (amendment 7): "the middle of
# every step" is each step in two, as "each step in two" is. The word is the sentence's; the table turns it into the count, as
# `COUNT_WORDS` turns "five" into 5.
PLACE_PARTS = {"middle": 2, "middles": 2, "mid-length": 2, "mid length": 2, "midlength": 2, "mid-lengths": 2, "midway": 2, "mid-way": 2,
               "half-way": 2, "half way": 2, "mid-point": 2, "mid-points": 2, "midpoint": 2, "midpoints": 2, "halfway": 2, "centre": 2,
               "center": 2, "half": 2, "halves": 2, "third": 3, "thirds": 3, "third points": 3, "third-points": 3, "quarter": 4,
               "quarters": 4, "quarter points": 4, "quarter-points": 4}


def _parts(written: str, sentence: str) -> tuple[int | None, str | None]:
    """The stations' parts of each step: a word the sentence writes for the places along every step (`PLACE_PARTS`), or a count it
    writes; or why not."""
    word = re.sub(r"\s+", " ", written).strip().lower()
    if word in PLACE_PARTS:
        if re.search(rf"(?<![\w-]){re.escape(word)}(?![\w-])", sentence.lower()):
            return PLACE_PARTS[word], None
        return None, f"stations.divisions {written!r} is not written in the sentence"
    count, reason = _count(written, sentence, "stations.divisions", named=True)
    if reason:
        return None, (f"stations.divisions: {reason}; the parts of each step are a count the sentence writes, or its word for the places along every step "
                      f"({', '.join(sorted({w for w in PLACE_PARTS if ' ' not in w and '-' not in w}))})")
    return count, None


CHECK_NEEDS = "a check by the solid model needs"  # how the reason for a check without all its values begins


def _solid(entries: Any, sentence: str) -> tuple[dict[str, Any], list[str]]:
    """A check's values as the sentence writes them: each under a path of `SOLID_WORDS`, once; the width a number with its unit as
    written, a Poisson's ratio a number with none, from 0 to less than 0.5, the adhesive a count; every needed one there. Or why not."""
    found: dict[str, Any] = {}
    reasons: list[str] = []
    for n, entry in enumerate(entries if isinstance(entries, list) else [], start=1):
        if not isinstance(entry, dict):
            reasons.append(f"its value {n} is not a path and a value")
            continue
        path, (written, unit) = entry.get("path"), plain_value(str(entry.get("value") or "").strip(), str(entry.get("unit") or "").strip() or None)
        if path not in SOLID_WORDS:
            reasons.append(f"{path!r} is not a value a check states; they are {', '.join(SOLID_WORDS)}")
            continue
        if path in found:
            reasons.append(f"{path} is stated twice")
            continue
        if path == "solid.adhesive":
            count, reason = _count(written, sentence, path)
            if reason or unit is not None:
                reasons.append(reason or f"{path} is a count, and takes no unit")
            else:
                found[path] = count
            continue
        if path == "solid.width" and is_working(written):
            entry, reason = worked_entry(path, written, unit, "length", sentence)
            if reason:
                reasons.append(reason)
            else:
                found[path] = (entry["value"], entry["unit"])
            continue
        value, reason = _number(written, sentence, path)
        if reason:
            reasons.append(reason)
            continue
        if path == "solid.width":
            converted, unit_reason = _unit(unit, sentence)
            missing = None if unit_reason else _no_unit(value, converted, sentence) or kept_reason(value, converted, sentence, takes="length")
            if unit_reason or missing:
                reasons.append(unit_reason or missing)
            elif value <= 0:
                reasons.append("the width modelled must be greater than zero")
            else:
                found[path] = (float(value), converted)
            continue
        if unit is not None:
            reasons.append(f"{path} is a ratio, and takes no unit")
        elif not 0 <= value < 0.5:
            reasons.append(f"{SOLID_NEEDS[path]} must be from 0 to less than 0.5, and the sentence writes {written}")
        else:
            found[path] = float(value)
    left_out = [words for path, words in SOLID_NEEDS.items() if path not in found]
    if left_out and not reasons:
        reasons.append(f"{CHECK_NEEDS} {', '.join(left_out)}, which the sentence does not state: ask for {'it' if len(left_out) == 1 else 'them'}, "
                       "none is assumed")
    return found, reasons


def _check_change(found: dict[str, Any], table: dict[str, Any]) -> tuple[dict[str, Any], str]:
    """A check's request in the table's own units, as `POST /v1/joints/check` takes it beside the joint, and the line that shows it;
    a ValueError when the adhesive named is not one of the joint's or the width's unit is not a length."""
    system = UNIT_SYSTEMS[table["units"]]
    value, unit = found["solid.width"]
    width = value if unit is None else to_si(value, unit, "length") / system["length"][0]
    adhesives = table.get("adhesives") or []
    number = found.get("solid.adhesive", 1)
    if not 1 <= number <= len(adhesives):
        raise ValueError(f"the joint states {len(adhesives)} adhesive(s); adhesive {number} is not one of them")
    name = adhesives[number - 1].get("name")
    change = {"action": "check", "adhesive": number, "width": float(f"{width:.12g}"), "poisson_load_in": found["solid.poisson_load_in"],
              "poisson_load_out": found["solid.poisson_load_out"], "poisson_adhesive": found["solid.poisson_adhesive"]}
    which = f"adhesive {number}" + (f", “{name}”" if name else "") if len(adhesives) > 1 else "the adhesive"
    line = (f"Check the hand answer by a solid finite element model of the joint: {which}; width {change['width']:g} {system['length'][1]}; Poisson's ratios "
            f"{change['poisson_load_in']:g} (load-in adherend), {change['poisson_load_out']:g} (load-out adherend), {change['poisson_adhesive']:g} (adhesive)")
    return change, line


def _compared(args: dict[str, Any], sentence: str) -> tuple[dict[str, Any], list[str]]:
    """A comparison's request as `compare_joint` takes it (amendment 32): one path, the values the sentence writes for it, or none, and
    whether two of them are the ends of a range; or why not. An entry with no value says which value is compared, and the engine then
    looks about the one the joint has."""
    entries = args.get("stated")
    paths = {entry.get("path") for entry in entries if isinstance(entry, dict)} if isinstance(entries, list) else set()
    if len(paths) != 1:
        return {}, ["a comparison varies one value of the joint: every entry of its stated has the same path"]
    path, = paths
    if compared_kind(path) is None:
        return {}, [f"{path!r} is not a value a comparison varies: it is one the joint states as a number, such as steps.all.length or adhesives.1.thickness"]
    written = [entry for entry in entries if isinstance(entry, dict) and str(entry.get("value") or "").strip()]
    values, reasons = _stated(written, sentence) if written else ([], [])
    between = args.get("between") is True
    if between and len(written) != 2:
        reasons.append("a range is compared between its two ends, each an entry")
    if len(written) > MAX_COMPARED:
        reasons.append(f"at most {MAX_COMPARED} values are compared at once")
    asks = args.get("asks") if args.get("asks") in COMPARE_ASKS else COMPARE_ASKS[0]
    return {"action": "compare", "path": path, "values": [{key: entry[key] for key in ("value", "unit", "worked") if key in entry} for entry in values], "between": between, "asks": asks}, reasons


SIDE_BY_SIDE = 4  # the most values a comparison is worked at as joints of their own


def _each_worked(change: dict[str, Any]) -> dict[str, Any] | None:
    """A comparison at two to four values the sentence lists, as joints side by side (ADR-0238 amendment 1): where the sentence asks how each runs along its
    bond, or how much of it has yielded, the load at each value alone does not answer it. None for a range, or values nobody gave."""
    if change["between"] or not 2 <= len(change["values"]) <= SIDE_BY_SIDE:
        return None
    return {"action": "cases", "cases": [{"name": None, "stated": [{"path": change["path"], **value}]} for value in change["values"]], "against": None, "asks": change["asks"],
            "of": {"path": change["path"], "values": change["values"]}}


def _named_by_value(change: dict[str, Any], joint: dict[str, Any], filled: bool = False) -> dict[str, Any]:
    """Joints that differ in one value, each called by it: "45 mm overlap". Those of several materials stand beside the joint as described, but where it is
    `filled` with the first of them, and none is called by the name of the material there was."""
    of, unit = change["of"], UNIT_SYSTEMS[joint["units"]]
    called = compared_name(joint if not of.get("materials") else joint_materials.without_names(joint), of["path"])
    kind = compared_kind(of["path"])
    path = re.sub(r"^steps\.all\.", "steps.1.", of["path"]) if len(joint["steps"]) == 1 else of["path"]  # "step 1: 45 mm long" of a joint of one step
    names = [" ".join(part for part in (f"{value['value']:g}", value["unit"] or (unit[kind][1] if kind in unit else ""), called) if part) for value in of["values"]]
    first = [{"name": None, "stated": []}] if of.get("beside") and not filled else []
    return {key: kept for key, kept in change.items() if key != "of"} | {"cases": [*first, *({"name": name, "stated": [{**value, "path": path}]} for value, name in zip(of["values"], names, strict=True))]}


def _compare_line(change: dict[str, Any], joint: dict[str, Any]) -> str:
    """The comparison as its step shows it, worked once here so one the engine refuses is no plan: "Compare the overlap at 20, 30, 40 and 60 mm",
    and the joint's own value, where it is none of them, apart."""
    found = compare_joint(joint, change["path"], change["values"], change["between"])
    values = [f"{row['value']:.6g}{f' ({typed})' if (typed := row.get('typed')) else ''}" for row in found["rows"]]
    # the value the joint has is worked beside those asked for, and the line says it is the joint's own and no value the sentence gave
    present, asked = found["present"], [row for row in found["rows"] if not row["current"]]
    if found["stated"] and present is not None and not change["between"] and len(asked) == len(change["values"]) > 1:
        values = [text for text, row in zip(values, found["rows"], strict=True) if not row["current"]]
        return f"Compare the {found['name']} at {', '.join(values[:-1])} and {values[-1]}{' ' if found['unit'] else ''}{found['unit']}, beside the joint's own {present:.6g}{' ' if found['unit'] else ''}{found['unit']}"
    about = "" if found["stated"] else ", values about its own"
    return f"Compare the {found['name']} at {', '.join(values[:-1])} and {values[-1]}{' ' if found['unit'] else ''}{found['unit']}{about}"


def _range_of(stated: Any) -> Any:
    """A range's two ends as the entries of one path: the description's own words for a range of the bondline's thickness (bondline.from and bondline.to) say the
    same, and a first end written with no unit ("0.1 to 0.5 mm") has the second's (ADR-0238 amendment 1)."""
    if not isinstance(stated, list) or len(stated) != 2 or not all(isinstance(entry, dict) for entry in stated):
        return stated
    ends = sorted(stated, key=lambda entry: entry.get("path") == "bondline.to") if {entry.get("path") for entry in stated} == {"bondline.from", "bondline.to"} else None
    first, last = ends or stated
    if ends:
        first, last = ({**entry, "path": "adhesives.all.thickness"} for entry in ends)
    return [first if str(first.get("unit") or "").strip() else {**first, "unit": last.get("unit")}, last]


def _cased(args: dict[str, Any], sentence: str, held: float | None = None, apart: bool = False) -> tuple[dict[str, Any], list[str]]:
    """Several joints' request as `joint_cases` takes it (ADR-0238): each case's name words of the sentence, or none, with every value that differs in it
    one the sentence writes; and the range of one input they are worked over, its two ends the step's own `stated`; or why not."""
    given, reasons, cases = args.get("cases"), [], []
    if not isinstance(given, list) or not given:
        return {}, ["joints side by side are its cases, each with the values that differ from the joint described; the joint described itself is a case with none"]
    if len(given) > MAX_CASES:
        reasons.append(f"at most {MAX_CASES} joints are set side by side at once")
    for number, case in enumerate(given, start=1):
        case = case if isinstance(case, dict) else {}
        entries, wrong = _stated(case["stated"], sentence, held, apart) if case.get("stated") else ([], [])
        reasons += [f"its case {number}: {reason}" for reason in wrong]
        name = str(case.get("name") or "").strip()
        cases.append({"name": _name_only(name) if name and name_written(name, sentence) else None, "stated": entries})
    against, stated = None, _range_of(args.get("stated") or [])
    if stated:
        ends, wrong = _stated(stated, sentence)
        paths = {entry["path"] for entry in ends}
        if wrong:
            reasons += [f"its range: {reason}" for reason in wrong]
        elif len(ends) != 2 or len(paths) != 1 or compared_kind(ends[0]["path"]) is None:
            reasons.append("its own stated is a range of one more input the joints are worked over: that input's path twice, with the two ends the sentence writes; or empty where it asks for none")
        else:
            against = {"path": ends[0]["path"], "from": {key: ends[0][key] for key in ("value", "unit")}, "to": {key: ends[1][key] for key in ("value", "unit")}}
    asks = args.get("asks") if args.get("asks") in CASES_ASKS else CASES_ASKS[0]
    return {"action": "cases", "cases": cases, "against": against, "asks": asks}, reasons


def _cases_line(change: dict[str, Any], joint: dict[str, Any]) -> str:
    """The joints as the step shows them, worked once here so one the engine refuses is no plan: each by its name and what differs in it."""
    found = joint_cases(joint, change["cases"], change["against"])
    refused = next((case for case in found["cases"] if case["refused"]), None)
    if refused:
        raise ValueError(f"case {refused['number']} cannot be worked: {refused['refused']}")
    said = []
    for case in found["cases"]:
        differs = "; ".join(case["differs"]) or "as described"
        said.append(f"“{case['name']}” ({differs})" if case["name"] else differs)
    over = found["against"]
    if len(said) == 1:
        said = ["the joint" if said[0] == "as described" else said[0]]
    unit = "" if not over or not over["unit"] else f" {over['unit']}"
    ends = "" if not over else f", over the {over['name']} from {over['rows'][0]['value']:.6g} to {over['rows'][-1]['value']:.6g}{unit}"
    return f"Work {said[0]}{ends}" if len(said) == 1 else f"Work {len(said)} joints side by side: {'; '.join(f'{n}. {one}' for n, one in enumerate(said, start=1))}{ends}"


def _plies_carried(cases: list[dict[str, Any]], described: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The cases with the plies their description states, which the joint keeps as thicknesses and a sentence says once: the ply's thickness, for a case
    counted in the same plies ("the same with five plies"), and the plies gained in each step, for one with more steps or more plies in all."""
    held = {entry["path"]: entry for entry in described if entry["path"].endswith((".ply_thickness", ".plies_per_step"))}
    for side in ("load_in", "load_out"):  # plies counted step by step, as many more in each: 1, 2 and 3, or 2, 4 and 6
        plies = {int(stated_path(entry["path"])[1]): entry["value"] for entry in described if re.fullmatch(rf"steps\.\d+\.{side}_plies", entry["path"])}
        if len(plies) > 1 and all(plies.get(n) == n * plies.get(1, 0) for n in range(1, len(plies) + 1)):
            held.setdefault(f"adherends.{side}.plies_per_step", {"path": f"adherends.{side}.plies_per_step", "value": plies[1], "unit": None})
    out = []
    for case in cases:
        if any(entry["path"] == "steps.count" and entry["value"] == 1 for entry in case["stated"]):  # with no steps left, the plies in all are that step's
            of = {f"adherends.{side}.plies": f"steps.1.{side}_plies" for side in ("load_in", "load_out")}
            case = case | {"stated": [entry | {"path": of.get(entry["path"], entry["path"])} for entry in case["stated"]]}
        paths = {entry["path"] for entry in case["stated"]}
        carried = []
        for side in ("load_in", "load_out"):
            at, steps = f"adherends.{side}.", [path for path in paths if path.startswith("steps.")]
            counted = any(path.endswith(f".{side}_plies") for path in steps)
            thick = any(path.endswith((f".{side}_thickness", f".{side}_half_thickness")) for path in steps)
            more = f"{at}plies" in paths or any(entry["path"] == "steps.count" and entry["value"] > 1 for entry in case["stated"])
            grows = not counted and not thick and more and f"{at}plies_per_step" in held | dict.fromkeys(paths)
            carried += [*([f"{at}ply_thickness"] if counted or grows else []), *([f"{at}plies_per_step"] if grows else [])]
        out.append(case | {"stated": [*(held[path] for path in carried if path in held and path not in paths), *case["stated"]]})
    return out


# A question back that asks for a ply's values comes after a line on where the page has them (amendment 29), so it still ends as a question: the model only asks.
PLY_ASKED = re.compile(r"\b(?:G12|nu12|ν12)\b|\bpl(?:y|ies)\b(?:'s|’s)?[^?]*\b(?:modul\w*|strengths?|constants?|properties|values?)\b", re.I)
# A question back that asks only for what a finite element check needs, of a sentence that states a joint of its own (amendment 39): the hand answer needs none of it.
CHECK_ASKED = re.compile(r"^(?=[^?]*\b(?:finite[ -]element|FE|FEA|FEM|solid|3-?D)\b)(?=[^?]*\b(?:width|Poisson\S*)\b)(?![^?]*\b(?:thick\w*|length|overlap|load|modul\w*|strength)\b)", re.I)
CHECK_ALONE = ("the question back asks only for what the finite element check needs, and no answer waits for that: describe the joint and answer what the sentence asks of it, "
               "with the check step stating only the values the sentence writes; the product says itself what the check still needs")
PLY_ON_THE_PAGE = "The joint's adherends panel can take a ply from the library."


def _formula(args: dict[str, Any], sentence: str, joint: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """A derivation's request as `joint_formula` takes it (amendment 38): every letter one the sentence writes, every name its words, the rest a word on
    offer; or why not. With no letter it is the formula of the joint as it stands, in the usual letters, whose ends and middle are the joint's."""
    entries = args.get("stated")
    symbols, names, made, reasons = {}, {}, {}, []
    for n, entry in enumerate(entries if isinstance(entries, list) else [], start=1):
        path, written = (entry.get("path"), str(entry.get("value") or "").strip()) if isinstance(entry, dict) else (None, "")
        if path not in SYMBOL_WORDS:
            reasons.append(f"its value {n} is not one of a derivation's own, which begin with symbol.")
        elif str(entry.get("unit") or "").strip():
            reasons.append(f"{path} takes no unit")
        elif path in SYMBOL_CHOICES:
            if written not in SYMBOL_CHOICES[path]:
                reasons.append(f"{path} is one of {', '.join(SYMBOL_CHOICES[path])}, not {written!r}")
            made[path.partition(".")[2]] = written
        elif path == "symbol.steps":
            count, reason = _count(written, sentence, path)
            if reason:
                reasons.append(reason)
            elif count != 1:  # one step has its formula, below
                made["count"] = count
        elif path == "symbol.places":
            places = tuple(part for part in re.split(r"[\s,;]+", re.sub(r"\band\b", " ", written)) if part)
            missing = [part for part in places if not re.search(rf"(?<!\w){re.escape(part)}(?!\w)", sentence)]
            if missing and not settling():  # the equations need no letter for a place
                reasons.append(f"{path} names {', '.join(missing)}, which the sentence does not write: leave it out where it gives the places no letters")
            elif not missing:
                made["places"] = places
        elif path in SYMBOL_NAMES:
            if name_written(written, sentence):
                names[SYMBOL_NAMES[path]] = _name_only(written)
            elif not settling():  # no formula needs a name: it then has the usual one
                reasons.append(f"{path} {written!r} is not words the sentence writes")
        else:
            try:
                symbol(written)
                if symbol_in(written, sentence):
                    symbols[path.partition(".")[2]] = written
                else:
                    reasons.append(f"{path} {written!r} is not a letter the sentence writes: leave it out, and the formula's own usual letter is used and said to be ours")
            except ValueError as exc:
                reasons.append(f"{path}: {exc}")
    if symbols and "ends" not in made and not reasons:
        reasons.append("a derivation says how the joint's adherends end: symbol.ends is lap, doubler or anchor, or the plan asks which")
    if not symbols and not joint and "ends" not in made and not reasons:
        reasons.append("no joint is stated yet, and the sentence states none in letters: symbol.ends says which joint's formula is asked for, or the plan asks")
    if not symbols and joint and "ends" not in made:  # the joint as it stands
        if len(joint.get("steps") or []) > 1:
            made["count"] = len(joint["steps"])
        made |= {"ends": "doubler" if joint.get("doubler") == DOUBLER else "lap", **({"middle": joint["middle"]} if joint.get("middle") in MIDDLES else {})}
    if "places" in made and len(made["places"]) != made.get("count", 1) + 1:
        if "count" in made and not settling():
            reasons.append(f"symbol.places has {len(made['places'])} letters, and {made['count']} steps have {made['count'] + 1} ends: one letter for each, in order, or none")
        del made["places"]
    return {"symbols": symbols, "names": names, **made}, reasons


def _derived(asked: dict[str, Any], sentence: str) -> dict[str, Any]:
    """The formula of a joint of one step, or the equations of one of several, which have no choice of where x is measured from."""
    return stepped_formula(**{key: value for key, value in asked.items() if key != "origin"}, taken=sentence) if "count" in asked else joint_formula(**asked, taken=sentence)


def _derive_line(formula: dict[str, Any], asked: dict[str, Any]) -> str:
    """The derivation as its step shows it: which joint, and which of the sentence's letters is what, so a letter misread is seen."""
    which = {"lap": "a lap", "doubler": "a doubler on a part that runs on past both its ends", "anchor": "a bond pulled and held at the same end"}[formula["ends"]]
    letters = "; ".join(f"{asked['symbols'][key]} is {words}" for key in asked["symbols"] if (words := formula["said"].get(key)))
    what = f"the equations of the loads where the steps meet, for {asked['count']} steps," if "count" in asked else "the formula for the shear stress and the loads"
    return f"Write {what} in {which}{', with an adherend on each face' if asked.get('middle') else ''}{f': {letters}' if letters else ', in the usual letters'}"


_DOUBLER, _LAP = re.compile(r"\bdoublers?\b", re.I), re.compile(r"\blaps?\b", re.I)


def _doubler_unsaid(entries: list[dict[str, Any]], sentence: str) -> list[str]:
    """A joint stated whole from a sentence that says doubler, with nothing on whether it is one (ADR-0184 amendment 40): a lap hands the whole load
    over and a doubler only its share, so which of the two it is is always said, by the sentence's own "lap" or by the description."""
    if not _DOUBLER.search(sentence) or _LAP.search(sentence) or any(entry["path"] == "doubler" for entry in entries):
        return []
    return [f"the sentence says doubler, and the description does not say whether the adherend under it runs on past both its ends: state doubler as {DOUBLER}, with "
            f"the doubler the load-out adherend, or as {SINGLE} where that adherend ends at the bond and hands its whole load over"]


def _from_its_tip(entries: list[dict[str, Any]], sentence: str) -> list[dict[str, Any]]:
    """A description that states a doubler and the plies it gains in each step, from a sentence that never says doubler, without the doubler (ADR-0238 amendment 2):
    a patch of so many plies in each step is built up from its tip to its full thickness, and takes the whole load over there. A doubler has two tips."""
    if _DOUBLER.search(sentence) or not any(entry["path"] == "adherends.load_out.plies_per_step" for entry in entries):
        return entries
    return [entry for entry in entries if (entry["path"], entry["value"]) != ("doubler", DOUBLER)]


# How an answer is to be set out ("show all derivation steps clearly", "show your work"): every answer and every formula gives its steps
SHOWN_HOW = re.compile(r"^(?:clearly\s+)?(?:show|give|include|list|state)\s+(?:all\s+|each\s+|every\s+|your\s+|the\s+|of\s+)*(?:(?:derivation|calculation|solution|intermediate|working)\s+)?(?:work|working|steps?|derivations?)\b(?!\s*\d)", re.I)


# What the equations of a joint of several steps in letters give of themselves, each part of a problem in its own words (ADR-0238): the loads at its ends and
# between its steps, what a row says, its entries. A temperature, a value past the elastic limit or a graph is none of them.
ROWS_ASKED = re.compile(r"^(?!.*(?:\b(?:temperature|thermal\w*|plot\w*|graph\w*|yield\w*|plastic|fail\w*|bend\w*|peel)\b|Δ_?T))"
                        r".*\b(?:resultants?|loads?|forces?|matrix|rows?|coefficients?|entries|equations?|conditions?|expressions?)\b", re.I | re.S)


def _taken(steps: list[Any]) -> tuple[re.Pattern[str], ...]:
    """The words that ask for no step beside the plan's own (amendment 41): how an answer is set out, what a stepped joint's equations give, a load a description states being put
    on ("add to this a load of 500 lb/in"), whose question is asked in the words after it, and how a joint set beside another is built ("I could make it in
    three steps of 15 mm"), which its case states."""
    loads = [str(entry.get("value") or "").strip() for step in steps if isinstance(step, dict) and step.get("tool") == "describe" and isinstance(step.get("args"), dict)
             for entry in step["args"].get("stated") or [] if isinstance(entry, dict) and str(entry.get("path") or "").startswith("applied.")]
    stepped = any(isinstance(step, dict) and step.get("tool") == "derive" and isinstance(step.get("args"), dict)
                  and any(isinstance(entry, dict) and entry.get("path") == "symbol.steps" for entry in step["args"].get("stated") or []) for step in steps)
    built = {str(entry.get("value") or "").strip() for step in steps if isinstance(step, dict) and step.get("tool") == "cases" and isinstance(step.get("args"), dict)
             for case in step["args"].get("cases") or [] if isinstance(case, dict) for entry in case.get("stated") or [] if isinstance(entry, dict)}
    return (SHOWN_HOW, *([ROWS_ASKED] if stepped else []), *(re.compile(rf"^(?:add|apply|include|put)\b.*(?<![\d.,]){re.escape(load)}(?![\d]|[.,]\d)", re.I) for load in loads if load),
            *(re.compile(rf"^(?:make|build|change|replace|swap|use|add|increase|reduce|cut|set)\b(?!.*\b(?:model|mesh|plot|graph|report|elements?)\b).*(?<![\w.,]){re.escape(value)}(?!\w|[.,]\d)", re.I | re.S)
              for value in sorted(built) if value))


def _shear_effect(table: dict[str, Any], planned: list[tuple[int, str, Any, str]]) -> dict[str, Any] | None:
    """A joint with values missing, asked only what the adherends' shear through their thickness does to the largest stress (amendment 41): of
    a long bond that ratio needs the thicknesses and the shear moduli alone, so it is given as its formula with the values stated in it. None
    where anything else is asked, or a value the ratio needs is missing too."""
    asked = [step for step in planned if step[1] != "describe"]
    if not asked or any(tool != "answer" or typed[1] != "transverse" for _, tool, typed, _ in asked):
        return None
    formula = adherend_shear_effect(table)
    if formula is None:
        return None
    _, _, (question, _, _), quote = asked[0]
    change = {"action": "derive"} | {key: formula[key] for key in (*FORMULA_KEPT, "method")}
    return _step(0, "Report", "derive", f"Work what the adherends' shear through their thickness does to the largest shear stress of a long bond, from {formula['from']}", quote=quote, question=question, change=change)


# A joint's quantities as letters: "Eo", "E_1", "Ga", "t_i", "thickness to", "2c", "Nx", "τa"; and a number with a joint's unit beside it.
_SYMBOL = re.compile(r"(?<![\w^])(?:E_?(?:[a-z]{1,2}|\d)?|G_?(?:[a-z]{1,2}|\d)|t_?[ias\d]|t_o|(?<=thickness )(?:t|to|h|η)(?=\s*[,.;)]|\s+and\b)|2?[cLlℓ]|N_?[xoi]y?|τ_?\w*|tau_?\w*|λ|η|[αγ]_?\w?|Δ_?T)(?![\w'’])")
_VALUED = re.compile(r"\d\s*(?:[- ]?(?:in|inch|inches|mm|cm|m|ft|mil|mils|psi|ksi|msi|pa|kpa|mpa|gpa|lbf?|lbs|kips?|n|kn|plies)\b|\")", re.I)


def symbols_only(sentence: str) -> bool:
    """Whether a sentence states a joint of its own in letters alone (amendment 40): three quantities or more, and no number with a unit."""
    return not _VALUED.search(sentence) and len({found.group() for found in _SYMBOL.finditer(sentence)}) >= 3


def check_joint_plan(raw: dict[str, Any], sentence: str, joint: dict[str, Any], asked: list[tuple[str, str]] | None = None, tried: str | None = None) -> Checked:
    """`_check_joint_plan`, with the questions the page has asked of this sentence, each with the text the engineer sent after it (amendment 48).
    `tried`: a factor of safety the model stated on its first try, not to be lost on the next (amendment 50)."""
    with joint_words.answers_to(asked):
        return _check_joint_plan(raw, sentence, joint, tried)


def _check_joint_plan(raw: dict[str, Any], sentence: str, joint: dict[str, Any], tried: str | None = None) -> Checked:
    """A joint's plan judged against the sentence and the joint it was worked out on: only the tools on offer; every quote words of the
    sentence; one description at most, first, every number in it the sentence's with its unit as written, every name the sentence's
    words; then the answers, the comparisons (one value of the joint each, at values the sentence writes, or none), the joints side by side (each with the sentence's own values), and one check at most, its width and Poisson's ratios the sentence's, every one stated; at most
    `MAX_STEPS` steps. Then the description made by the engine on the joint as it stands, which refuses
    it in its words when a value is missing or cannot be read."""
    out, steps = _opened(raw, sentence, shown=shown_numbers(joint_view(sentence, joint)))
    if steps is None:
        if out.question and PLY_ASKED.search(out.question):
            out.question = f"{PLY_ON_THE_PAGE} {out.question}"
        if out.question and not joint and not settling() and CHECK_ASKED.search(out.question):
            out.question, out.reasons = None, [CHECK_ALONE]
        elif out.question and not settling() and not PLY_ASKED.search(out.question) and asks_a_value(out.question, sentence):
            out.question, out.reasons = None, [VALUES_FIRST]
        return out
    sense: str | None = None  # which way the plan says the load goes, where the sentence speaks of a push (amendment 48)
    given: list[Any] = []  # every entry the plan states, for the values of the sentence that no step uses (amendment 48)
    planned: list[tuple[int, str, Any, str]] = []  # (step, tool, its description or its question, its quote)
    over = False  # whether the description's patch is built up from its tip, and so no doubler
    unsettled: str | None = None  # the question on what a load is on, where its words leave that open (amendment 53)
    counted: set[str] = set()  # the loads whose working is held to be one strap's times two, of the entries read last; and of any
    parts_counted: set[str] = set()
    published: list[str] = []  # what the library filled in, said on the description's line (ADR-0240)
    stand: list[Any] = []  # what the description states of the values given before: the sentence does not write them
    carried = joint_materials.carried(steps, sentence, joint) if joint else ""  # the materials of a comparison, of joints side by side and of a design's options (amendment 49)
    seen: set[str] = set()  # the tools of the steps before, kept or refused: a description comes first
    factor_held, apart = (joint.get("safety") or {}).get("factor"), joint_factor.several(steps)
    if doubted := joint_factor.unsettled(steps, sentence, factor_held):  # a factor named as a range, or as two: none is counted, whatever the plan states (amendment 50)
        out.reasons.append(doubted[0])
        if doubted[1]:
            out.asking, out.ask_now = joint_factor.FACTOR_ASKED, True
        return out
    for index, step in enumerate(steps, start=1):
        def refuse(reason: str, index: int = index) -> None:
            out.reasons.append(f"step {index}: {reason}")

        def one_parts(path: str | None, entries: list[dict[str, Any]], beside: list[dict[str, Any]] | None = None, held: dict[str, Any] | None = None) -> list[str]:
            """Why a load among the entries is not the whole joint's by its own words, where it has two bonds; what its words leave open is asked at the end. `path`: the one a comparison varies."""
            nonlocal unsettled, counted, parts_counted
            told = next((typed["stated"] for _, tool, typed, _ in planned if tool == "describe"), [])
            found = loads([entry | {"path": path} for entry in entries] if path else entries, sentence, joint if held is None else held, bonded=True, beside=[*told, *(beside or [])])
            counted, parts_counted = found.counted, parts_counted | found.counted
            out.asking = found.asking or out.asking
            unsettled = unsettled or (found.asking if found.open else None)
            return found.reasons

        if not isinstance(step, dict):
            refuse("it is not a step")
            continue
        tool, args = step.get("tool"), step.get("args") if isinstance(step.get("args"), dict) else {}
        if tool not in JOINT_TOOLS:
            refuse(f"{tool!r} is not a tool on offer here; the tools are {', '.join(JOINT_TOOLS)}")
            continue
        before = set(seen)
        seen.add(tool)
        quote_reason = _quote_reason(step.get("quote"), sentence)
        if quote_reason:
            refuse(quote_reason)
            continue
        quote = step["quote"].strip()
        if tool == "answer":
            reason = "only a description states values; an answer's are an empty list" if args.get("stated") else \
                _question_reason(args.get("question"), sentence)
            if not reason and args.get("asks") not in JOINT_ASKS:
                reason = f"an answer says what its question asks for: asks is one of {', '.join(JOINT_ASKS)}"
            if reason and left_out(quote):
                continue
            if reason:
                refuse(reason)
            else:
                planned.append((index, tool, (args["question"].strip(), args["asks"], form_of(args["asks"], args.get("form"))), quote))
            continue
        if tool == "compare":
            reason = _question_reason(args.get("question"), sentence)
            found, reasons = _compared(args, sentence)
            reasons = [*([reason] if reason else []), *reasons, *(one_parts(found["path"], found["values"]) if found else [])]
            if reasons and left_out(quote):
                continue
            for reason in reasons:
                refuse(reason)
            if not reasons:
                several, wrong = joint_materials.as_materials(found, quote, sentence, joint or {}, steps)
                if wrong:
                    refuse(wrong)
                    continue
                several = several or (_each_worked(found) if Parts([], sentence).along(quote) else None)
                planned.append((index, "cases" if several else tool, (args["question"].strip(), several or found), quote))
            continue
        if tool == "cases":
            reason = _question_reason(args.get("question"), sentence)
            found, reasons = _cased(args, sentence, factor_held, apart)
            reasons = [*([reason] if reason else []), *reasons, *(f"its case {n}: {why}" for n, case in enumerate(found.get("cases") or [], start=1) for why in one_parts(None, case["stated"]))]
            if reasons and left_out(quote):
                continue
            for reason in reasons:
                refuse(reason)
            if not reasons:
                planned.append((index, tool, (args["question"].strip(), found), quote))
            continue
        if tool == "improve":
            reason = _question_reason(args.get("question"), sentence)
            if reason and not left_out(quote):
                refuse(reason)
            elif not reason:
                planned.append((index, tool, (args["question"].strip(), args.get("asks") if args.get("asks") in GOALS else GOALS[0]), quote))
            continue
        if tool == "design":
            if "design" in before:
                refuse("a joint is designed once, in one step, with every material on offer as its cases")
                continue
            held, reasons = _design_held(args.get("stated"), sentence)
            reasons += one_parts(None, held)
            options = []
            for n, case in enumerate(args.get("cases") or [], start=1):
                name = str((case if isinstance(case, dict) else {}).get("name") or "").strip()
                entries, wrong = _stated(case.get("stated"), sentence, factor_held, apart) if isinstance(case, dict) and case.get("stated") else ([], [])
                reasons += [f"option {n}: {reason}" for reason in [*wrong, *one_parts(None, entries, held)]]
                options.append({"name": _name_only(name)[:80] if name and name_written(name, sentence) else f"choice {n}", "stated": entries})
            if reasons:
                if not left_out(quote):
                    for reason in reasons:
                        refuse(reason)
                continue
            planned.append((index, tool, (str(args.get("question") or "").strip() or None, options, held), quote))
            continue
        if tool == "derive":
            reason = _question_reason(args.get("question"), sentence)
            asked, reasons = _formula(args, sentence, joint)
            formula: dict[str, Any] = {}
            if not reasons:
                try:
                    formula = _derived(asked, sentence)
                except ValueError as exc:
                    reasons = [str(exc)]
            reasons = [*([reason] if reason else []), *reasons]
            if reasons and left_out(quote):
                continue
            for reason in reasons:
                refuse(reason)
            if not reasons:
                line = _derive_line(formula, asked)
                change = {"action": "derive"} | {key: formula[key] for key in (*FORMULA_KEPT, "free_body") if key in formula}
                planned.append((index, tool, (args["question"].strip(), change, line), quote))
            continue
        if tool == "check":
            if args.get("question"):
                refuse("a check asks no question: an answer step asks it")
            elif "check" in before:
                refuse("the joint is checked once, in one step")
            else:
                found, reasons = _solid(args.get("stated"), sentence)
                if reasons and reasons[0].startswith(CHECK_NEEDS) and any(isinstance(s, dict) and s.get("tool") in ("answer", "compare", "cases", "derive") for s in steps):
                    out.unread.append({"quote": quote, "reason": CHECK_VALUES})  # the answers do not wait for the check (amendment 39)
                    continue
                if reasons and left_out(quote):
                    continue
                for reason in reasons:
                    refuse(reason)
                if not reasons:
                    planned.append((index, tool, found, quote))
            continue
        if args.get("question"):
            refuse("a description asks no question: an answer step asks it, after the description")
            continue
        if before - {"derive"}:  # a formula in letters is of no joint in values, so one written before the description takes nothing from it (amendment 41)
            refuse("the joint is described once, in one step, before any answer, comparison or check")
            continue
        whole = args.get("whole") is True or not joint  # with none stated yet, the sentence states one of its own
        own = args.get("stated")
        if isinstance(own, list) and (way := [entry for entry in own if isinstance(entry, dict) and entry.get("path") == joint_words.SENSE]):
            sense, args = str(way[-1].get("value")).strip().lower(), args | {"stated": [entry for entry in own if entry not in way]}
            if sense not in ("push", "pull"):
                refuse(f"{joint_words.SENSE} is push or pull, not {sense!r}")
                continue
        written, typical, notes, reasons = _typical(args.get("stated"), sentence)
        entries = []
        if written or not typical:
            entries, wrong = _stated(written, sentence, factor_held, apart)
            reasons = [*reasons, *wrong]
        if whole and not any(entry["path"] in ("applied.load", "applied.shear", "applied.force", "applied.shear_force") for entry in entries):
            given += [entry for entry in entries if entry["path"] == "applied.width"]
            entries = [entry for entry in entries if entry["path"] != "applied.width"]  # a width with no load on it turns nothing here
        if len(built := _from_its_tip(entries, sentence)) < len(entries):
            entries, over = built, True
        if not reasons:
            reasons = [*one_parts(None, entries, held={} if whole else joint), *(_doubler_unsaid(entries, sentence) if whole else [])]
        if not reasons:  # what the sentence's own words say of each value (amendment 48)
            against = [(reason, None) for reason in factored_values(entries, sentence, counted)] or joint_words.misread(entries, sentence, whole, joint, sense) or [
                doubt for doubt in (joint_words.rare_values(entries, sentence, whole, joint),) if doubt]
            reasons, out.asking = [reason for reason, _ in against], against[0][1] if against else out.asking
            if any(ask == joint_words.SENSE_ASKED for _, ask in against) and (sense != "push" and not joint_words.sense_told() or joint_words.sense_told() == "unread"):  # a plan that says push and writes its size alone only owes the sign
                out.asking, out.ask_now = joint_words.SENSE_ASKED, True
        elif any(CHANGE_ASKED in reason or _CHANGE_TOLD in reason for reason in reasons):
            out.asking, out.ask_now = CHANGE_ASKED, any(CHANGE_ASKED in reason for reason in reasons)
        if not reasons and (bare := joint_words.bare_values(entries, sentence, whole, joint)):
            reasons = [f"the sentence writes no unit for {', '.join(entry['path'] for entry in bare)}: ask which it is"]
            out.asking = joint_words.units_asked(bare)
        if any(joint_factor.UNSETTLED in reason for reason in reasons):
            out.asking, out.ask_now = joint_factor.FACTOR_ASKED, True
        for reason in reasons:
            refuse(reason)
        if not reasons:
            entries = [*_own_units(joint_words.whose_width(entries, sentence, joint), whole, sentence, joint.get("units")), *typical]
            note, doubt = "", None
            try:
                if joint and not whole:
                    others, doubt = joint_alike.told_of_the_other(sentence, entries, joint, steps)
                    if doubt:
                        refuse(doubt.reason)
                        out.asking, out.ask_now = doubt.question, doubt.at_once
                        continue
                    entries = [*(entry for entry in entries if entry["path"] not in {one["path"] for one in others}), *others]
                    if doubt := joint_materials.one_of_both(entries, sentence, joint):
                        refuse(doubt.reason)
                        out.asking, out.ask_now = doubt.question, doubt.at_once
                        continue
                settled, note, doubt = joint_materials.settled(entries, sentence if whole or not joint else joint_alike.without(sentence, steps, bool(others)), joint, whole, steps, carried)
            except REFUSALS:
                settled = entries  # the engine says why where the joint is described
            if doubt:
                refuse(doubt.reason)
                out.asking, out.ask_now = doubt.question, doubt.at_once
                continue
            stand = [entry for entry in settled if entry not in entries]
            planned.append((index, tool, {"action": "describe", "stated": settled, "whole": whole}, quote))
            published = [*notes, *([note.removeprefix(". ")] if note else [])]

    parts = Parts([steps[index - 1] | {"tool": tool} for index, tool, _, _ in planned], sentence)  # a comparison worked as joints side by side is read as that
    planned.sort(key=lambda step: (step[1] != "describe", step[1] != "design"))  # described first, whatever formula was written before it, then designed: every answer is the chosen joint's
    left = None if out.reasons else asked_unplanned(sentence, quotes_of(steps), out.unread, _taken(steps), parts=True, given=lambda start, stop: parts.given(start, stop) or sets_a_factor(sentence, start, stop + 1))  # as a coupon's (ADR-0144 amendment 31)
    if left:
        out.reasons.append(left)
    if len(planned) > MAX_STEPS:
        out.reasons.append(f"the plan has {len(planned)} steps; a plan has at most {MAX_STEPS}")
    if "describe" not in seen and any(tool == "derive" for _, tool, _, _ in planned) and settling() and (not joint or symbols_only(sentence)):
        for _, tool, _, quote in planned:  # the formula stands on its own, and no joint in values does
            if tool != "derive":
                left_out(quote)
        planned = [step for step in planned if step[1] == "derive"]
    elsewhere = joint and any(tool != "derive" for _, tool, _, _ in planned) and "describe" not in seen and symbols_only(sentence)
    if elsewhere:  # its joint is one of letters, and the values held are another's
        out.reasons.append("the sentence states a joint of its own, in letters and with no values, and the joint as it stands is another: nothing is answered from that one. "
                           "Its formula is a derive step, in the sentence's letters, and that one step gives the loads, the shear stress and the largest of it")
        out.asking = asks_for(joint_missing({}))
    if not joint and any(tool != "derive" for _, tool, _, _ in planned) and "describe" not in seen:  # a description that was refused has its own reason, and is not one that was never made
        out.reasons.append("no joint is stated yet, so there is no result to answer from: describe the one the sentence states, or ask for it")
        out.asking = asks_for(joint_missing({}))
    if not planned and not out.reasons:
        out.reasons.append("no step of the plan stands")
    if (outside := joint_words.not_worked(sentence)) and any(tool != "derive" and not (tool == "answer" and typed[1] == "outside") for _, tool, typed, _ in planned):
        out.reasons.append(outside[0])
        out.asking = outside[1]
    standing = ""  # the strengths that an answer from the joint as it stands is worked with, of each part its question speaks of
    if joint and planned and "describe" not in seen and not out.reasons and any(tool != "derive" for _, tool, _, _ in planned):  # a material that the sentence's words change, and no step states (amendment 49)
        others, doubt = joint_alike.told_of_the_other(sentence, [], joint, steps)
        stand, note, doubt = ([], "", doubt) if doubt else joint_materials.settled(others, joint_alike.without(sentence, steps, bool(others)), joint, False, steps, carried)
        if doubt:
            out.reasons.append(doubt.reason)
            out.asking, out.ask_now = doubt.question, doubt.at_once
        elif stand:
            planned.insert(0, (1, "describe", {"action": "describe", "stated": stand, "whole": False}, planned[0][3]))
            published = [note.removeprefix(". ")] if note else []
            seen.add("describe")
        else:
            standing = note
    if out.reasons:
        return out
    if unsettled:  # asked at once: no second try of the model settles what the message leaves open
        out.question = unsettled
        return out

    kept = []
    stands = joint  # the joint a check is made of: the one the description leaves
    described = next((typed["stated"] for _, tool, typed, _ in planned if tool == "describe"), [])
    # the steps the sentence speaks of are another joint's, where one set beside the joint described states how many it has: this one has its overlap alone
    beside = any(entry["path"] == "steps.count" for _, tool, typed, _ in planned if tool == "cases" for case in typed[1]["cases"] for entry in case["stated"])
    spoken = "" if beside else sentence
    design = next(((typed, quote) for _, tool, typed, quote in planned if tool == "design"), None)
    first: list[str] = []  # the values of the joint itself that are the first of those it is compared at
    chosen = None  # the bond a design step chose, made before the description it belongs to
    for index, tool, typed, quote in planned:
        if design and chosen is None and (tool == "describe" or "describe" not in seen):
            whole, stated = (typed["whole"], typed["stated"]) if tool == "describe" else (False, [])
            options = design[0][1]
            if whole:  # an option of another material than the one described has only its own values (amendment 49)
                options, wrong = joint_materials.with_own_values(options, design[1], quote, joint_materials.sketched(stated))
                if wrong:
                    out.reasons.append(f"step {index}: {wrong}")
                    return out
            if whole or joint:
                options, doubt = joint_alike.with_the_others(options, joint_materials.sketched(stated) if whole else joint, sentence, stated if whole else None)
                doubt = doubt or joint_materials.one_of_both_in(options, sentence, joint_materials.sketched(stated) if whole else joint, stated if whole else None)
                if doubt:
                    out.reasons.append(doubt.reason)
                    out.asking, out.ask_now = doubt.question, doubt.at_once
                    return out
            held, doubt = joint_load_kind.settled(design[0][2], sentence, {} if whole else joint or {}, stated)  # a load asked of a bond is held against a limit of its own kind alone (amendment 60)
            if doubt:
                out.reasons.append(f"step {index}: {doubt.reason or BOTH_LOADS}")
                out.asking = doubt.question
                return out
            design = ((*design[0][:2], held), design[1])
            try:
                chosen = design_joint(joint or None, stated, options, held, whole)
            except MissingValues as exc:
                out.reasons.append(f"step {index}: {exc}. The design still needs {', '.join(exc.missing)}: state each one the sentence writes, or ask for it")
                out.asking = typical_values.none_held(asks_for(exc.missing), exc.missing, sentence)
                return out
            except REFUSALS as exc:
                out.reasons.append(f"step {index}: {exc}")
                return out
            stands, made = chosen["table"], {"action": "describe", "stated": chosen["stated"], "whole": whole}
            kept.append(_step(0, "Setup", "describe", f"{'State the joint' if whole else 'Describe the joint'}: {'; '.join(described_words(stands, chosen['stated']))}" + workings_said(stated) + "".join(f". {note}." for note in published),
                              quote=quote, change=made))
            if tool == "describe":
                continue
        if tool == "design":
            found = {key: value for key, value in (chosen or {}).items() if key not in ("table", "report", "stated")}
            if factor := ((chosen or {}).get("table", {}).get("safety") or {}).get("factor"):
                found["factor"] = factor  # said with the load of the bond chosen, also where no load is asked of it (ADR-0184 amendment 50)
            kept.append(_step(0, "Solver", tool, _design_line(typed[1], design[0][2]) + workings_said([*(entry for option in typed[1] for entry in option["stated"]), *typed[2]]), quote=quote, question=typed[0], change={"action": "design", "found": found}))
            continue
        if tool == "improve":  # worked as the plan is made and kept in its step, as a formula is
            try:
                worked = improve_joint(stands, typed[1])
            except MissingValues as exc:
                worked = {"goal": typed[1], "refused": f"{exc}. State {', '.join(exc.missing)}."}
            except REFUSALS as exc:
                worked = {"goal": typed[1], "refused": str(exc)}
            kept.append(_step(0, "Solver", tool, IMPROVE_LINE[typed[1]], quote=quote, question=typed[0], change={"action": "improve", "found": {"kind": "improve", **worked}}))
            continue
        if tool == "answer":
            says, standing = (standing, "") if typed[1] not in joint_materials.NO_STRENGTH else ("", standing)
            kept.append(_step(0, "Report", tool, f"{answer_line(typed[0])} (read as: {ASKS_WORDS[typed[1]]}){says}", quote=quote, question=typed[0],
                              change={"asks": typed[1], "form": typed[2]}))
            continue
        if tool in ("compare", "cases"):
            if tool == "cases":
                typed = (typed[0], typed[1] | {"cases": _plies_carried(typed[1]["cases"], described)})
                if "of" in typed[1]:
                    typed = (typed[0], _named_by_value(typed[1], stands, bool(first)))
                elif (told := next((one for one in planned if one[1] == "describe" and one[2]["whole"]), None)) and stands:
                    own, wrong = joint_materials.with_own_values(typed[1]["cases"], quote, told[3], stands)
                    if wrong:
                        out.reasons.append(f"step {index}: {wrong}")
                        return out
                    try:
                        for case in (one for one in own if one not in typed[1]["cases"]):  # those that are of another material
                            joint_from_dict(describe_joint(stands, case["stated"]))
                    except MissingValues as exc:
                        out.reasons.append(f"step {index}: {exc}. It is of another material than the joint described: state {', '.join(exc.missing)} in its case, or ask for it")
                        out.asking = asks_for(exc.missing)
                        return out
                    except REFUSALS:
                        pass  # said below, in the words of the joints set side by side
                    typed = (typed[0], typed[1] | {"cases": own})
                if stands and "of" not in typed[1]:
                    own, doubt = joint_alike.with_the_others(typed[1]["cases"], stands, sentence)
                    doubt = doubt or joint_materials.one_of_both_in(own, sentence, stands)
                    if doubt:
                        out.reasons.append(doubt.reason)
                        out.asking, out.ask_now = doubt.question, doubt.at_once
                        return out
                    typed = (typed[0], typed[1] | {"cases": own})
            try:
                line = (_compare_line if tool == "compare" else _cases_line)(typed[1], stands)
            except REFUSALS as exc:
                if left_out(quote):
                    continue
                out.reasons.append(f"step {index}: {exc}")
                return out
            line += joint_materials.strengths_of_a_comparison(typed[1], stands, any(one[1] == "describe" and one[2]["whole"] for one in planned)) if stands else ""
            line += workings_said(typed[1]["values"] if tool == "compare" else [entry for case in typed[1]["cases"] for entry in case["stated"]])
            kept.append(_step(0, "Solver", tool, line, quote=quote, question=typed[0], change=typed[1]))
            continue
        if tool == "derive":
            kept.append(_step(0, "Report", tool, typed[2], quote=quote, question=typed[0], change=typed[1]))
            continue
        if tool == "check":
            try:
                change, line = _check_change(typed, stands)
            except (ValueError, KeyError, TypeError) as exc:
                if left_out(quote):
                    continue
                out.reasons.append(f"step {index}: {exc}")
                return out
            kept.append(_step(0, "Solver", tool, line, quote=quote, change=change))
            continue
        typed, compared = typed | {"stated": _one_overlap(typed["stated"], [] if typed["whole"] else (joint or {}).get("steps") or [], spoken)}, []
        try:
            table = describe_joint(joint, typed["stated"], typed["whole"])
            stands = table
        except MissingValues as exc:
            effect = _shear_effect(exc.table, planned) if typed["whole"] else None
            if effect:  # the ratio asked for needs none of what is missing (amendment 41)
                kept = [effect]
                break
            filled = _with_the_first_compared(joint, typed, planned, spoken)
            if filled is None:
                out.reasons.append(f"step {index}: {exc}. The joint still needs {', '.join(exc.missing)}: state each one the sentence writes, or ask for it")
                out.asking = typical_values.none_held(asks_for(exc.missing), exc.missing, sentence)
                return out
            typed, stands, compared = filled
            first = compared
            table = stands
        except REFUSALS as exc:
            out.reasons.append(f"step {index}: {exc}")
            if found := re.match(r"(The adherend[\w\s]*?) is missing: transverse_shear_modulus\b", str(exc)):  # dropped with the material before, where the other still has its own (amendment 49)
                out.asking = f"What is the transverse shear modulus of {found[1][0].lower()}{found[1][1:]}?"
            return out
        words = "; ".join([*described_words(table, typed["stated"]), *(f"the {name} is given as values to compare, and stands at the first" for name in compared),
                           *(["the load-out adherend is built up from its tip and takes the whole load over"] if over else [])]) + workings_said(typed["stated"]) + "".join(f". {note}." for note in published)
        kept.append(_step(0, "Setup", tool, f"{'Describe the joint' if not typed['whole'] else 'State the joint anew' if joint else 'State the joint'}: {words}", quote=quote,
                          change=typed))
    if any(step["tool"] not in ("derive", "design") for step in kept) and joint_words.push_unstated(stands, sentence, sense):
        out.reasons.append("the sentence pushes the joint and gives no load, and its answers would be a pulled joint's: ask how large the push is")
        out.asking = joint_words.PUSH_ASKED
        return out
    for n, step in enumerate(kept, start=1):
        step["n"] = n
    out.steps = kept
    out.unread = [left for left in out.unread if not _asks_units_held(left["quote"], stands.get("units")) and not parts.met(left["quote"])]
    given += [typed if isinstance(typed, dict) else list(typed[1:]) for _, tool, typed, _ in planned if tool not in ("answer", "improve", "check")]
    given = [[entry for entry in one["stated"] if entry not in stand] if isinstance(one, dict) and one.get("action") == "describe" else one for one in given]  # a value that stays is none the sentence's was used for
    given += [{"value": width[0], "unit": width[1]} for _, tool, typed, _ in planned if tool == "check" and (width := typed.get("solid.width"))]
    out.unread += [{"quote": quote, "reason": joint_words.NOT_USED} for quote in
                   joint_words.unused(sentence, given, [step["question"] for step in kept if step.get("question")], stands, [_held(joint), _held(stands)],
                                      [part["quote"] for part in out.unread] + [said for part in out.unread if part["reason"] == CHECK_VALUES for said in re.split(r"(?<=[.?!])\s+", sentence) if part["quote"] in said])]
    if any(tool == "describe" and typed["whole"] for _, tool, typed, _ in planned):  # a joint and another one in the same message: what is said of the other and not stated is asked for (amendment 49)
        worked = [*((tool, typed) for _, tool, typed, _ in planned if tool == "design"), *((step["tool"], step["change"]) for step in kept if step["tool"] in ("cases", "compare"))]
        if doubt := joint_second.unheard(joint_alike.without(sentence, steps, False), described, joint_materials.sketched(described), worked, [part["quote"] for part in out.unread if part["reason"] == joint_words.NOT_USED]):
            out.reasons.append(doubt.reason)
            out.asking, out.ask_now = doubt.question, doubt.at_once
            out.steps = []
    if any(step["tool"] != "derive" for step in kept):  # a formula in letters judges no load
        _factor_left(out, raw, sentence, joint, stands, [typed for _, _, typed, _ in planned], tried, parts_counted)
    return out


def _factor_left(out: Checked, raw: dict[str, Any], sentence: str, joint: dict[str, Any], stands: dict[str, Any], planned: list[Any], tried: str | None, counted: set[str]) -> None:
    """What of the message may be a factor of safety and is not counted, listed as that alone: no answer then says that a load is carried (amendment 50)."""
    quoted = {step["quote"] for step in out.steps}
    written = _entries_of([step for step in raw["steps"] if isinstance(step, dict) and str(step.get("quote") or "").strip() in quoted])
    kept = [entry for typed in planned if isinstance(typed, dict) and typed.get("action") == "describe" for entry in typed["stated"]]
    left = joint_words.factors_left(sentence, written, kept, [step["question"] for step in out.steps if step.get("question")], _held(joint), factor := (stands.get("safety") or {}).get("factor"), tried, _numbers_of([step.get("change") for step in out.steps]), counted)
    left = joint_factor.settled_by_answer(sentence, left, factor, (joint.get("safety") or {}).get("factor"))
    out.unread = [part for part in out.unread if (at := sentence.find(part["quote"])) < 0 or not any(at <= place.start < at + len(part["quote"]) for place, _ in left)]
    out.unread += said_left(sentence, left, [])


def _numbers_of(value: Any) -> list[float]:
    """Every number that steps hold, however deep."""
    if isinstance(value, dict | list | tuple):
        return [number for each in (value.values() if isinstance(value, dict) else value) for number in _numbers_of(each)]
    return [float(value)] if isinstance(value, int | float) and not isinstance(value, bool) else []


def _entries_of(steps: list[Any]) -> list[dict[str, Any]]:
    """Every value steps state, as the model wrote them, those of their cases too."""
    args = [step["args"] if isinstance(step.get("args"), dict) else step for step in steps if isinstance(step, dict)]
    return [entry for each in args for stated in (each.get("stated"), *(case.get("stated") for case in each.get("cases") or [] if isinstance(case, dict))) if isinstance(stated, list) for entry in stated if isinstance(entry, dict)]


UNITS_ASKED = frozenset("a all and answer answers both each every express force forces for give in lengths list load loads of our per please positions present "
                        "quote report result results shear show state stress stresses the them these use using value values width with your".split())


def _asks_units_held(quote: str, units: str | None) -> bool:
    """Whether words left unread only say which units the answers are wanted in ("give the stresses in psi and the loads in lbf/in") and
    those are the ones the joint is worked and answered in: they are met, so no card says they were left out (ADR-0184 amendment 26)."""
    system = UNIT_SYSTEMS.get(units or "")
    named = [] if system is None else re.findall(r"\bin\s+(?:units\s+of\s+)?([a-z][a-z0-9/*^]*(?:\s+per\s+[a-z]+)?)", quote.lower())
    canonical = [unit_named(unit) for unit in named]
    held = [UNITS[system[kind][1]] for kind in ("stress", "length", "N")] if system else []
    if not named or any(unit is None or UNITS.get(unit) not in held for unit in canonical):
        return False
    rest = quote.lower()
    for unit in named:
        rest = rest.replace(unit, " ", 1)
    return set(re.findall(r"[^\W\d_]+|\d+", rest)) <= UNITS_ASKED


_STEPS = re.compile(r"\bstep(?:s|ped)\b|\b(?:all|each|every|per)\s+step\b", re.I)


def _one_overlap(stated: list[dict[str, Any]], steps: list[Any], sentence: str) -> list[dict[str, Any]]:
    """A joint of one overlap whose values the plan writes for every step ("steps.all.length") with no step there yet: the overlap is the
    first step (ADR-0184 amendment 31). Where the sentence speaks of steps it is left as it is, and their number is asked for."""
    paths = [str(entry["path"]) for entry in stated]
    if steps or any(path == "steps.count" or re.match(r"steps\.\d", path) for path in paths) or _STEPS.search(sentence):
        return stated
    return [entry | {"path": re.sub(r"^steps\.all\.", "steps.1.", str(entry["path"]))} for entry in stated]


def _with_the_first_compared(joint: dict[str, Any] | None, typed: dict[str, Any], planned: list[tuple], sentence: str) -> tuple[dict[str, Any], dict[str, Any], list[str]] | None:
    """A joint that lacks a value the sentence gives only as the ones to compare, or as a range ("how does the limit change for overlaps of 20, 30 and
    40 mm?"), with the first of them for its own (ADR-0238): what its description states, its table, and what such a value is called. None where it
    lacks another value too, or where an answer is asked of the joint itself, which would be worked at a value nobody gave it."""
    if any(tool not in ("describe", "compare", "cases", "derive") for _, tool, _, _ in planned):
        return None
    kinds = {(path.partition(".")[0], path.rpartition(".")[2]) for entry in typed["stated"] if (path := str(entry["path"]))}
    first: dict[str, dict[str, Any]] = {}
    for _, tool, asked, _ in planned:
        over = (asked[1]["path"], asked[1]["values"]) if tool == "compare" else (asked[1]["of"]["path"], asked[1]["of"]["values"]) if tool == "cases" and "of" in asked[1] else (asked[1]["against"]["path"], [asked[1]["against"]["from"]]) if tool == "cases" and asked[1]["against"] else (None, [])
        if over[0] and over[1] and (over[0].partition(".")[0], over[0].rpartition(".")[2]) not in kinds:
            first.setdefault(over[0], {"path": over[0], **over[1][0]})
    stated = _one_overlap([*typed["stated"], *first.values()], [] if typed["whole"] else (joint or {}).get("steps") or [], sentence)
    try:
        table = describe_joint(joint, stated, typed["whole"])
    except REFUSALS:
        return None
    return typed | {"stated": stated}, table, [compared_name(table, path) for path in first]


def make_joint_plan(assistant: Any, sentence: str, joint: dict[str, Any], calls: list, asked: list[tuple[str, str]] | None = None) -> Planned:
    sentence = worded_inches(decimal_points(sentence))
    tried: list[str] = []  # a factor of safety the model once stated is not lost where its next try leaves it out

    def check(raw: dict[str, Any]) -> Checked:
        out = check_joint_plan(raw, sentence, joint, asked, tried[0] if tried else None)
        tried.extend(filter(None, [factor_tried(raw)]))
        return out

    return plan_with(assistant, calls, view=lambda refused: joint_view(sentence, joint, refused), schema=joint_schema(), check=check, system=SPECIALIST.instructions)


def described(joint: dict[str, Any], steps: list[dict[str, Any]]) -> dict[str, Any]:
    """The joint a plan's description leaves, made by the engine on the joint the page holds; the joint as it was with none."""
    for step in steps:
        if step["tool"] == "describe" and step["state"] == "planned":
            joint = describe_joint(joint, step["change"]["stated"], step["change"]["whole"])
    return joint
