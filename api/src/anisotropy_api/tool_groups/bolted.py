"""The tool list's `bolted` group (ADR-0236): the bolted joint planner's steps, defined once.

- `describe`: the bolted joint or patch, or any part of it, stated in values, each under its path; made by the engine's `describe_bolted`
  at the plan's approval (`bolted_planner.worked`), never by the model.
- `answer`: a question of the result, answered from the engine's answer.
- `compare`: the joint worked at several values of one of its inputs, by the engine's `compare_bolted` at the approval.
- `improve`: every input of the joint tried higher and lower, and ranked by what it does (`improve_bolted`, amendment 1).
- `design`: a joint or patch whose layout is open, laid out by the design rules with each material and size on offer (`design_bolted`).

All are carried by the server when the plan is approved. `bolted_planner.BOLTED_TOOL_WORDS` is made from these by `tool_list.step_words`.
"""

from __future__ import annotations

from ..tool_list import Tool

FITS = ("bolted",)
PLANNER = ("bolted_planner",)

TOOLS: tuple[Tool, ...] = (
    Tool(group="bolted", name="describe", kind="changes", fits=FITS, doors=PLANNER, carries="describe",
         words=("State the bolted joint or patch, or any part of it, in values as the sentence writes them: single or double shear, each plate's thickness, modulus and "
                "strengths, the bolts, the spacings and distances to the edges, the rows, the load, and the hole a patch covers. A value the sentence leaves out is kept as "
                "the joint holds it, unless the sentence states a joint of its own."),
         takes={"stated": "one entry for each value: its path on offer, with inner, outer or all in place of <plate> and the row's number from 1 or all in place of <n>; "
                          "the value as the sentence writes it (a number, a count in digits or a word, one of the words on offer, words for a name); and the unit written "
                          "beside a number, or an empty string. A length written in bolt diameters (5d, 4D, W/D = 5) has that number and the unit D",
                "whole": "true when the sentence states a joint of its own, so that nothing of the joint as it stands is kept; false for a change to the joint as it stands"}),
    Tool(group="bolted", name="answer", kind="reads", fits=FITS, doors=PLANNER,
         words=("Answer a question about the result, after the description: the load the joint fails at, what fails first and where; the load for each way of failing, and its reserve factor or margin; what one bolt can carry; the "
                "load on each bolt; the stresses in a plate at its holes; the layout beside the design rules; the bolts' stiffness and how far the plates move; and what the "
                "calculation assumes and leaves out."),
         takes={"question": "the engineer's question about the result, in one short sentence",
                "asks": "what the question asks for: failure (the load it fails at, how it fails, what fails first, its strength or margin); modes (the load for each way of "
                        "failing); margins (the reserve factor, strength over stress or margin of safety of more than one way of failing, or the lowest of them and which it is, at the load stated); "
                        "per_bolt (the allowable of one bolt, what it can carry in shear and in bearing); bolts (the load or share each bolt or row carries, and which carries most); stress (the largest or each net section stress, the bearing stress, "
                        "or the load a plate carries past a row); rules (edge distance, spacing and the other design rules); movement (the bolts' stiffness, the plates' stiffness "
                        "between rows, the joint's stiffness matrix, displacements: one answer gives them all); outside (what is assumed or left out); whole (the result as a whole)"}),
    Tool(group="bolted", name="compare", kind="reads", fits=FITS, doors=PLANNER,
         words=("Work the joint at several values of one of its inputs, after the description, and set the answers side by side: the number of rows, the spacing, a thickness, "
                "the bolts' diameter, a modulus or a strength. For a question of which of several values does better, or of how the result changes with one; and "
                "of how big one has to be, or how many bolts or rows are needed, for the load stated. Values compared change nothing in the joint; a size found becomes the joint's where it had none."),
         takes={"stated": "two entries or more, all under the one path that is varied (rows.count, layout.pitch, members.outer.thickness, bolt.diameter), or one entry with the value needed where the question is how big or how many it has to be; for the bolts' diameter, bolt.holes may stand beside them; each value and unit as "
                          "the sentence writes them",
                "question": "the engineer's question about the comparison, in one short sentence"}),
    Tool(group="bolted", name="improve", kind="reads", fits=FITS, doors=PLANNER,
         words=("Try every input of the joint higher and lower, one at a time, and rank them by what they do to the load it fails at or to the load on its most loaded bolt. For a "
                "question of what would make the joint stronger, what would lower the load on the outer bolts, how to change it, or which input matters most, where the "
                "sentence gives no values to try. The joint itself is not changed."),
         takes={"question": "the engineer's question, in one short sentence",
                "asks": "failure (to raise the load it fails at) or bolts (to lower the load on the most loaded bolts, or to share it more evenly)"}),
    Tool(group="bolted", name="design", kind="changes", fits=FITS, doors=PLANNER,
         words=("Design a bolted joint or patch whose layout is open: the rows, the bolts across, the spacings and the distances to the edges are laid out by the design rules, and each "
                "material and thickness on offer is worked with every such layout. The best becomes the joint. For a sentence that leaves the size or the layout to be "
                "decided. What it does state, the skin, the bolts, the width and the hole, is the description before it."),
         takes={"cases": "one entry for each material or plate the sentence offers to choose from: name, its words for it; and stated, its values under the description's paths, "
                         "where several values under one path are the sizes on offer (each thickness one entry). One of the skin's own material has an empty stated. "
                         "null where nothing is offered, and in every other step",
                "stated": "what the design is held to, each under one of design_paths, and only what the sentence writes; an empty list where it writes none",
                "question": "the engineer's question, in one short sentence"}),
)
