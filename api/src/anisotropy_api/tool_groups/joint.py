"""The tool list's `joint` group (ADR-0185 amendment 5): the bonded joint planner's steps (ADR-0184 amendment 2), defined once.

- `describe`: the joint, or any part of it, stated in values, each under its path; carried by the plan's approval as the description
  the engine's `describe_joint` makes (`joint_planner.described`), never by the model.
- `answer`: a question of the joint's result, which the page answers from the engine's answer and reports (`JOINT_REPORTED`).
- `compare`: the joint worked at several values of one of its inputs (ADR-0184 amendment 32); the page runs it on `POST /v1/joints/compare`
  after the approval and reports it (`JOINT_REPORTED`).
- `check`: the hand-worked answer checked by the joint's solid model (ADR-0231 amendment 4), with the width and the Poisson's ratios
  the sentence states; the page runs it on `POST /v1/joints/check` after the approval and reports it (`JOINT_REPORTED`).
- `cases`: several joints worked side by side (ADR-0238), each the described joint with what differs in it, over a range of one input where the
  sentence asks; the page runs it on `POST /v1/joints/cases` after the approval and reports it (`JOINT_REPORTED`).
- `improve`: every input of the joint tried higher and lower and ranked by what it does (`improve_joint`, ADR-0238 amendment 4), and `design`: a patch or a
  lap whose plies and lengths are open, chosen by working each one (`design_joint`). Both are worked by the engine as the plan is made and kept in their step.
- `derive`: the formula of a joint stated in letters (ADR-0184 amendment 38), or the equations of one of several steps (ADR-0238), written by the engine as the plan is made and kept in its step.

None is carried by the plan's own route. `joint_planner.JOINT_TOOL_WORDS` is made from these by `tool_list.step_words`, so the planner shows
exactly these words, the words it showed before the move (held by `api/tests/test_specialists.py` and the request comparison).
"""

from __future__ import annotations

from ..tool_list import Tool

FITS = ("joint",)
PLANNER = ("joint_planner",)

TOOLS: tuple[Tool, ...] = (
    Tool(group="joint", name="describe", kind="changes", fits=FITS, doors=PLANNER, carries="describe",
         words=("State the joint, or any part of it, in values as the sentence writes them: its units, whether it is a double lap with one adherend in the middle, whether one adherend is a doubler on the other, each adherend's modulus, in-plane shear modulus, transverse shear modulus, coefficient of thermal expansion, strength in tension and in compression, and name, or its layup with its ply's thickness, moduli and strengths, "
                "the steps (how many, each one's length or the positions where it starts and ends, and each adherend's thickness there, as a thickness or as a number of plies with "
                "the adherend's ply thickness), the adhesives (each one's shear modulus, thickness, shear strength, the shear strain it takes past its elastic "
                "limit, and name), the load (per "
                "unit width, or as a total force with the width it acts on), the shear load in the joint's plane, a load held while the other is raised to the elastic limit, a range of bondline thicknesses, a temperature change or the cure and service temperatures, and the stations. A value the sentence leaves out is kept as the joint holds it, unless the sentence states a "
                "joint of its own."),
         takes={"stated": "one entry for each value: its path on offer, with the step's or the adhesive's number from 1 or all in place "
                          "of <n>; the value as the sentence writes it (a number, a count in digits or a word, words for a name, a unit "
                          "system by its name on offer); and the unit written beside a number, or an empty string",
                "whole": "true when the sentence states a joint of its own, so that nothing of the joint as it stands is kept; false "
                         "for a change to the joint as it stands"}),
    Tool(group="joint", name="answer", kind="reads", fits=FITS, doors=PLANNER,
         words=("Answer a question about the joint's result, after the description: the adhesive's shear stress along the joint and its "
                "largest, the shear stress and each adherend's force at one place (a step's start, middle or end, or a position along the "
                "joint as the sentence measures it), or at each of several positions it lists, each adherend's force at every step's end, the load each step passes, each adhesive's "
                "elastic limit load, the load an adhesive that yields fails at, the load the joint is expected to fail at and what breaks first (an adherend, its first ply where it is stated by its plies, or the adhesive) and where, how much of it has yielded, how a load along the joint and a shear load in its plane limit each other, what the adherends' shear through their thickness changes, how the result changes with the bondline's thickness, what a temperature change does alone and with the load in tension and in compression, each step's constants and the equations of the loads where the steps meet, the load at a stated shear strain, each adherend's own average stress and stiffness, the adhesive's average shear stress, and what the calculation leaves out."),
         takes={"question": "the engineer's question about the result, in one short sentence; a question at a place names that place, or "
                            "the positions it lists, each as the sentence writes it",
                "asks": "what the question asks for, whatever words it uses for a step, an adherend or the adhesive: limit (the load "
                        "at which an adhesive reaches its shear strength, whether the load stated is within it, the factor, "
                        "margin or percentage between the two, and, among several adhesives, which stay within it at the load "
                        "stated: which one to keep or choose for that load); failure (the load at which the adhesive or the bond fails, "
                        "breaks or parts, its largest or ultimate load, and that load beside the elastic limit or the load stated); "
                        "breaks (the load the whole joint or repair is expected to fail at, how it fails, and what breaks first: an adherend, "
                        "such as the panel or the patch, or the adhesive; an adherend's own failure; or which ply fails first, its angle and in what way); "
                        "yielded (how much of the adhesive has yielded: the plastic zone's length or size, the length still "
                        "elastic, where it yields, and its shear strain, under the load stated or at failure); combined (how a load along the "
                        "joint and a shear load in its plane act together: either one's elastic limit alone where both are asked, the limit of one "
                        "with the other held or at a share of its own, which end of the overlap the adhesive yields at first in each case, and the "
                        "envelope of the two loads); transverse (what the adherends' shear through their thickness, transverse shear, does to the "
                        "largest stress or to the loads: with it, without it, or the one over the other); bondline (how the largest stress, a load "
                        "or their ratio changes with the bondline's thickness, over a range of thicknesses); temperature (the shear stress a "
                        "temperature change brings alone and where, what it adds to the load's at each end, and the loads the joint takes with it "
                        "in tension and in compression); peak (the largest shear stress and where it is); stations (the "
                        "adhesive's shear stress at the steps' starts and ends, or at every station); forces (the "
                        "load each adherend carries at the steps' ends); stress (each adherend's own average stress along the load where it is largest, such as a patch's over the cut or "
                        "a sheet's away from the bond: its load over its thickness, never the adhesive's stress); average (the adhesive's average shear stress over the bond, and how many times it the "
                        "largest is: the stress concentration); stiffness (each adherend's modulus times its thickness, the ratio of the two, and whether a rule on them is met, the number of "
                        "plies such a rule asks for among them); steps (the load each step passes from one adherend to the "
                        "other); equations (each step's constants, such as its lambda, and the equations of the loads where the steps meet, set up with the joint's "
                        "values, before or beside their solution); design (the load that brings the adhesive to a shear strain the sentence states, and that load "
                        "beside the elastic limit and the failure load); place (the shear stress or an adherend's load at a step's middle or at positions that are not the "
                        "steps' ends); outside (what the calculation leaves out); whole (the result as a whole)",
                "form": "what the answer should look like to the engineer: number (a value, or a few of them, and where), curve (how a "
                        "value runs along the joint or over a range: along, distribution, profile, plot, against), comparison (two or "
                        "more cases side by side: which is better, one against the other), explanation (why something is so, or what "
                        "it means)"}),
    Tool(group="joint", name="compare", kind="reads", fits=FITS, doors=PLANNER,
         words=("Work the joint at several values of one of its inputs, after the description, and set the answers side by side: the overlap "
                "or a step's length, an adherend's thickness or modulus, an adhesive's thickness, shear modulus or shear strength, the load, or the "
                "temperature change. For a question of how long, how thick or how stiff something should be, of what a longer, thicker or "
                "stiffer one brings, of which of several values of one input does better, or of how the result changes with one. The joint "
                "itself is not changed: a change the sentence makes is the description's. Several adhesives with values of their own are "
                "not compared here: they are the joint's adhesives, each described, with one answer."),
         takes={"stated": "one entry for each value compared, all under the one path that is varied (steps.all.length for the overlap of a "
                          "joint of one step, or for every step's length together), each value and unit as the sentence writes them. Where the sentence "
                          "names no values, one entry with that path, an empty value and an empty unit: round values about the joint's own are "
                          "then worked, never chosen by you",
                "between": "true when the sentence gives a range, whose two ends are then the only two entries; false or null for values it lists",
                "question": "the engineer's question about the comparison, in one short sentence",
                "asks": "what the question is after: limit (the load the adhesive yields at), failure (the load it fails at), peak (the largest "
                        "shear stress), or whole when it names none of them"}),
    Tool(group="joint", name="cases", kind="reads", fits=FITS, doors=PLANNER,
         words=("Work two or more joints side by side, after the description: the described joint and others that differ from it in one value or in "
                "several, or in their number of steps. For a sentence that states more than one joint, one joint in two versions (stepped and plain, "
                "as built and with one ply more, thin and thick), or one joint at several values of an input that take two values each, and asks each "
                "one's results, their ratio, or both on one graph; and for how each of them changes over a range of one more input, as one curve each. "
                "It gives for every one the shear stress and both adherends' loads at each step's ends and along the bond, the largest and where, the elastic limit "
                "and where the adhesive yields first, the failure load, each adherend's own load, and the ratios, so what is asked of each of them is this one step. "
                "One value alone, varied for what it should be, is a compare step. The joint described is not changed."),
         takes={"cases": "one entry for each joint: name, the words the sentence calls it by, or an empty string; and stated, one entry for each value in which it "
                         "differs from the joint described, under the same paths as a description, each value and unit as the sentence writes them. The joint "
                         "described itself is the entry with an empty stated. A joint with another number of steps states steps.count and every step's length and "
                         "thicknesses. null or empty in every other step",
                "stated": "only where the sentence asks for the joints over a range of one more input: two entries under that input's one path, the range's two ends "
                          "as the sentence writes them; an empty list otherwise",
                "question": "the engineer's question about the joints, in one short sentence",
                "asks": "what the question is after: peak (the largest shear stress), limit (the load the adhesive yields at), failure (the load it fails at), "
                        "breaks (what fails first, and at what load), transverse (the adherends' shear through their thickness, with it over without it), stations "
                        "(the shear stress along the bond), forces (each adherend's load along it), or whole when it names several or none"}),
    Tool(group="joint", name="improve", kind="reads", fits=FITS, doors=PLANNER,
         words=("Try every input of the joint higher and lower, one at a time, and rank them by what they do to the load the joint fails at, or to the adhesive's largest shear stress. "
                "For a question of what would make the joint stronger, how to raise its failure load, how to lower its peak, or which input matters most, where the sentence gives no "
                "values to try. The joint itself is not changed."),
         takes={"question": "the engineer's question, in one short sentence",
                "asks": "failure (to raise the load it fails at) or peak (to lower the largest shear stress under the load stated)"}),
    Tool(group="joint", name="design", kind="changes", fits=FITS, doors=PLANNER,
         words=("Design a bonded patch, strap or lap whose size is open: how many plies and the length of each step, or the length of the overlap, for each material on offer. Every one "
                "is worked as a whole joint and the best becomes the joint. For a sentence that leaves the patch or the overlap to be decided. What it does state, the part, the "
                "patch's material and ply thickness and the adhesive, is the description before it."),
         takes={"cases": "one entry for each material or layup the sentence offers to choose from: name, its words for it; and stated, its values under the description's paths. "
                         "null where it offers one or none, and in every other step but cases",
                "stated": "what the design is held to, each under one of design_paths, and only what the sentence writes; an empty list where it writes none",
                "question": "the engineer's question, in one short sentence"}),
    Tool(group="joint", name="derive", kind="reads", fits=FITS, doors=PLANNER,
         words=("Write the formula of a bond in letters, with no value in it. Of one step: the governing equation and its end conditions, the load in each "
                "adherend and the adhesive's shear stress along the bond, at its ends and at its largest, where the largest is and why, each with the "
                "steps it follows from. Of several steps: the loads at the joint's ends, each step's constants, and the matrix of the loads where the steps meet, with what each "
                "of its rows says, its entries, and what they come to when the steps are long. For a sentence that states a joint in letters, or that asks for an equation, an expression, a derivation or the "
                "formula used. One step gives all of these for one joint; a sentence of two joints, or of one joint with and without a change of "
                "temperature, has one for each."),
         takes={"stated": "one entry for each letter the sentence writes, under its symbol. path, the value the letter as written (Eo, t_1, 2Nx, ΔT) with an "
                          "empty unit; symbol.ends always, where the sentence states a joint; and the other symbol. paths where the sentence says so. A letter "
                          "the sentence does not write is left out, never made up. An empty list for the formula of the joint as it stands",
                "question": "the engineer's question about the formula, in one short sentence"}),
    Tool(group="joint", name="check", kind="starts_run", fits=FITS, doors=PLANNER,
         words=("Check the hand-worked answer by a finite element model of the joint as a solid, after the description, and only when the "
                "sentence asks for such a check: a finite element or 3D model of the joint, or its answer verified by one. The solid needs "
                "what the joint's table does not state: the width modelled and the Poisson's ratio of each adherend and of the adhesive, "
                "each as the sentence writes it. Where the sentence leaves one of them out and asks something else too, "
                "the step states the ones it writes, and the product says what the check still needs; where the check is all it asks, plan nothing "
                "and ask for it. None is assumed."),
         takes={"stated": "one entry for each of the solid's values: solid.width with the unit written beside it; solid.poisson_load_in, "
                          "solid.poisson_load_out and solid.poisson_adhesive, each a number with an empty unit; and solid.adhesive, the "
                          "number from 1 of the adhesive checked, only when the sentence says which"}),
)
