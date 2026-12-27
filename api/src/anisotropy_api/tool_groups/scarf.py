"""The tool list's `scarf` group (ADR-0243 amendment 2): the flush scarf planner's steps, defined once.

- `describe`: the scarf, or any part of it, stated in values, each under its path; made by the engine's `describe_scarf` at the plan's approval
  (`scarf_planner.worked`), never by the model.
- `answer`: a question of the result, answered from the engine's answer.
- `compare`: the scarf worked at several values of one of its inputs, by the engine's `compare_scarf` at the approval.

All are carried by the server when the plan is approved. `scarf_planner.SCARF_TOOL_WORDS` is made from these by `tool_list.step_words`.
"""

from __future__ import annotations

from ..tool_list import Tool

FITS = ("scarf",)
PLANNER = ("scarf_planner",)

TOOLS: tuple[Tool, ...] = (
    Tool(group="scarf", name="describe", kind="changes", fits=FITS, doors=PLANNER, carries="describe",
         words=("State the scarf repair or scarf joint, or any part of it, in values as the sentence writes them: the laminate's layup and ply or its one modulus and thickness, the "
                "patch where it differs, the slope, angle or length, the depth, the adhesive, the temperatures and the load. For a question of how long the scarf has to be, the load "
                "and scarf.find. A value the sentence leaves out is kept as the scarf holds it, unless the sentence states a scarf of its own."),
         takes={"stated": "one entry for each value: its path on offer, with laminate, patch or both in place of <side>; the value as the sentence writes it (a number, a layup, a count in "
                          "digits or a word, one of the words on offer, words for a name); and the unit written beside a number, or an empty string",
                "whole": "true when the sentence states a scarf of its own, so that nothing of the scarf as it stands is kept; false for a change to the scarf as it stands"}),
    Tool(group="scarf", name="answer", kind="reads", fits=FITS, doors=PLANNER,
         words=("Answer a question about the result, after the description: the load the repair carries and what fails first; the scarf length the load needs; the shear stress in the bond; "
                "where the laminate and the patch reach their strength; and what the calculation assumes and leaves out."),
         takes={"question": "the engineer's question about the result, in one short sentence",
                "asks": "what the question asks for: strength (the load it carries, whether it holds, its margin, what fails first, how much of the undamaged strength it gives back); "
                        "length (the length, slope or angle the load needs); bond (the shear stress or strain in the adhesive, its peak and where); plies (which ply of the "
                        "laminate or the patch fails first, where and how); outside (what is assumed or left out); whole (the result as a whole)"}),
    Tool(group="scarf", name="compare", kind="reads", fits=FITS, doors=PLANNER,
         words=("Work the scarf at several values of one of its inputs, after the description, and set the answers side by side: the slope, the length, the bond line's thickness, a "
                "strength, the load. For a question of which of several values does better, or of how the result changes with one. The scarf itself is not changed."),
         takes={"stated": "two entries or more, all under the one path that is varied (scarf.slope, scarf.length, adhesive.thickness), each value and unit as the sentence writes them",
                "question": "the engineer's question about the comparison, in one short sentence"}),
)
