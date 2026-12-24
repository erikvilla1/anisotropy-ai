"""The tool list's `joint` group (ADR-0185 amendment 5): the bonded joint planner's steps (ADR-0184 amendment 2), defined once.

- `describe`: the joint, or any part of it, stated in values, each under its path; carried by the plan's approval as the description
  the engine's `describe_joint` makes (`joint_planner.described`), never by the model.
- `answer`: a question of the joint's result, which the page answers from the engine's answer and reports (`JOINT_REPORTED`).
- `compare`: the joint worked at several values of one of its inputs (ADR-0184 amendment 32); the page runs it on `POST /v1/joints/compare`
  after the approval and reports it (`JOINT_REPORTED`).
- `check`: the hand-worked answer checked by the joint's solid model (ADR-0231 amendment 4), with the width and the Poisson's ratios
  the sentence states; the page runs it on `POST /v1/joints/check` after the approval and reports it (`JOINT_REPORTED`).
- `derive`: the formula of a joint stated in letters (ADR-0184 amendment 38), written by the engine as the plan is made and kept in its step.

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
                "elastic limit load, the load an adhesive that yields fails at, the load the joint is expected to fail at and what breaks first (an adherend, its first ply where it is stated by its plies, or the adhesive) and where, how much of it has yielded, how a load along the joint and a shear load in its plane limit each other, what the adherends' shear through their thickness changes, how the result changes with the bondline's thickness, what a temperature change does alone and with the load in tension and in compression, and what the calculation leaves out."),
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
                        "load each adherend carries at the steps' ends); steps (the load each step passes from one adherend to the "
                        "other); place (the shear stress or an adherend's load at a step's middle or at positions that are not the "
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
    Tool(group="joint", name="derive", kind="reads", fits=FITS, doors=PLANNER,
         words=("Write the formula of a bond of one step in letters, with no value in it: the governing equation and its end conditions, the load in each "
                "adherend and the adhesive's shear stress along the bond, at its ends and at its largest, where the largest is and why, each with the "
                "steps it follows from. For a sentence that states a joint in letters, or that asks for an equation, an expression, a derivation or the "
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
