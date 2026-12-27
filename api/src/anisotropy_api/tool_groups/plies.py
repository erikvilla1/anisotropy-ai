"""The tool list's `plies` group (ADR-0247): the steps of the planner of a laminate worked by hand, defined once.

- `describe`: the laminate, or any part of it, stated in values, each under its path; made by the engine's `describe_plies` at the plan's approval
  (`plies_planner.worked`), never by the model.
- `answer`: a question of the result, answered from the engine's answer.
- `compare`: the laminate worked at several values of one of its inputs, by the engine's `compare_plies` at the approval.

All are carried by the server when the plan is approved. `plies_planner.PLIES_TOOL_WORDS` is made from these by `tool_list.step_words`.
"""

from __future__ import annotations

from ..tool_list import Tool

FITS = ("plies",)
PLANNER = ("plies_planner",)

TOOLS: tuple[Tool, ...] = (
    Tool(group="plies", name="describe", kind="changes", fits=FITS, doors=PLANNER, carries="describe",
         words=("State the laminate, or any part of it, in values as the sentence writes them: its layup and ply, its strengths, the strip's width and hole, the load or the strain on it, "
                "the temperature change, and what its plies are checked by. A value the sentence leaves out is kept as the laminate holds it, unless the sentence states a laminate of its own."),
         takes={"stated": "one entry for each value: its path on offer; the value as the sentence writes it (a number, a layup, one of the words on offer, words for a name); and the unit "
                          "written beside a number, or an empty string",
                "whole": "true when the sentence states a laminate of its own, so that nothing of the one that stands is kept; false for a change to the one that stands"}),
    Tool(group="plies", name="answer", kind="reads", fits=FITS, doors=PLANNER,
         words=("Answer a question about the result, after the description: the load the first ply fails at; the stress in each ply; the laminate's strain, stretch or curvature; its moduli "
                "or its matrices; the average stress over its section; and what the calculation assumes and leaves out."),
         takes={"question": "the engineer's question about the result, in one short sentence, with the ply it names",
                "asks": "what the question asks for: strength (the load, the stress or the strength ratio at the first ply's failure, which ply and how, whether a load is held, its margin); "
                        "last (the load carried after the first ply has failed, the last ply's failure or the ultimate load); stress (stresses or strains in the plies, along and across the fibres); "
                        "strain (the laminate's strain, a gauge's reading, its stretch, its curvature, or the load a strain takes); stiffness (its moduli, Poisson's ratio, thermal expansion); matrices (A, B, D "
                        "or their inverses); section (the average, gross or net stress); hole (the stress at the hole's edge, or its concentration); outside (what is assumed or left out); whole (the result as a whole)"}),
    Tool(group="plies", name="compare", kind="reads", fits=FITS, doors=PLANNER,
         words=("Work the laminate at several values of one of its inputs, after the description, and set the answers side by side: two layups, a ply's thickness, a load. For a question of which "
                "of several does better, or of how the result changes with one. The laminate itself is not changed."),
         takes={"stated": "two entries or more, all under the one path that is varied (laminate.layup, laminate.ply_thickness), each value and unit as the sentence writes them",
                "question": "the engineer's question about the comparison, in one short sentence", "asks": "what the comparison is of, one of the words of an answer"}),
)
