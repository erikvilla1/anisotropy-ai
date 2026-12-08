# ADR-0187: A setup may name a piece of an edge or a hole, the part inside a box, and hold or load only it; the solve cuts the surfaces where the box crosses it

- Status: Proposed; slice F1a of the FEA agent (regions); amendment 1 (slice F1b: the agent states and reads pieces)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent's order: sight and self-checks first, then partitions and mesh control; "the agents need to be able to recreate the model") | Drafted by: Claude Code
- Related: [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the reading and the standing, which read pieces too), ADR-0168 (the part setup), ADR-0169 (the part solve)
- Area: fea

## Context

- A setup holds or loads whole edges only, and a hole not at all. An analyst's model rarely does: a clamp pad covers part of an edge, a bolt bears on half its bore, a fitting holds a strip of a flange. Abaqus does it with a partition and a set or surface on the piece; Ansys with a named selection on a split face or edge. The FEA deep dive names this F1, "Split a face or edge, name the piece, hold or load only it", and a model from a team's input file cannot be recreated without it.
- The part map keeps each edge's curves, middle and length, and each hole's curves, centre and size. The solve meshes the surfaces after cutting them where they meet (an OpenCASCADE fragment), so a node lies where the cut says.

## Options considered

1. A piece as a parameter range along its curve: exact, but the parameters are the kernel's and mean nothing to an engineer or a model; rejected.
2. A piece as the nodes nearest a range after meshing: the piece's ends fall on whatever nodes lie nearby, so a load's length and a clamp's end move with the mesh; rejected.
3. A piece as the part of an edge or a hole inside a box in the part's axes, cut into the geometry before meshing (the surfaces fragmented with points where the box's faces cross the curves), so the mesh has nodes at the piece's ends; chosen. A box is how an engineer says "the middle 40 mm of the left edge" or "the far half of the bore", and how a model reads one out of an input file's node coordinates.

## Decision

- The setup gains optional `pieces`: each {"id": "C1", "wall": "W1", "edge": "E2" or "hole": "H1", "within_mm": [[x0, y0, z0], [x1, y1, z1]] optional, "name" optional}. With no box a piece is the whole edge or hole, which is how a whole bore is held or loaded. A support's or an edge force's `on` may list {"piece": "C1"} beside edges.
- The check (`part_setup.check_part_setup`) refuses a piece that is not one in a sentence (both or neither of edge and hole, a box whose lower corner is not first) and answers `incomplete` for a piece on a wall, edge or hole the map does not hold, a box farther from the edge's middle than half its length (from the hole's centre than half its span), a piece named that the setup does not state rightly, one listed twice, or held by two supports.
- The solve (`part_solve`) finds, on the drawn curves, where each box's faces cross them (sampled at 512 points a curve, each crossing closed in on by halving), measures the length the box holds, and refuses a box that holds none. It puts a point at each crossing and cuts the surfaces with the points in the one fragment that cuts the seams. A piece's curves are the cut model's curves along its edge or hole whose ends and middle lie in the box, and together they must be that length within 1 %. Supports and edge forces then act on its element edges as on an edge's. A mesh kept for reuse states the pieces it was cut for, and is not reused for others.
- The reading (`part_reading`) lists each piece (`supports_and_loads.pieces`: what it is cut from, its box, its length, and its ends for a piece of a straight edge) and says them in a sentence. A piece of a straight edge is its held line clipped to the box. A piece of a round hole is the points of its circle (72) inside the box. The rigid body check and the loads' sums use those.
- The standing's singular points (`part_standing`) include the ends of a held piece of a straight edge, where the stress rises as the mesh is refined, as at an edge's corner. The ends of a held piece of a hole are not found yet.
- Not in this slice: the planner's and the MCP server's words and a tool to state a piece (F1b), pieces of a face (a pressure on part of a wall), and solid walls.

## Why (evidence)

- `fea/tests/test_part_solve.py`: a plate bored 20 mm, clamped on the middle 60 mm of one edge and pulled by a bolt bearing on the far half of its bore, has the clamp's element edges from y = 20 to y = 80 and the bolt's on the bore from (50, 40) to (50, 60) through (60, 50), their chords half the bore's length within 1 %, balances, and moves where the clamp does not reach. A strip pulled on its end from y = 0 to 7.3 on our own shell balances with the clamp's moment of 1000 N times the piece's middle's 6.35 mm off the clamp's middle. A box that holds none of its edge is refused by name, and a mesh cut for other pieces is not reused.
- `fea/tests/test_part_setup.py`: a held piece of an edge and a loaded piece of a hole are ready, as is a whole hole; each problem says where it is; a piece that is not one is refused in a sentence.
- `fea/tests/test_part_reading.py`: the clamp's piece reads 40 mm between its ends and holds the panel; the bolt's force acts past the hole's centre on its middle line; pinned along a piece the panel turns about it; a box clear of its edge holds nothing.
- `fea/tests/test_part_standing.py`: a governing value at an end of a clamped piece warns, one at the edge's corner the clamp does not reach does not.

## Consequences

- A setup can hold and load what an analyst's model holds and loads along edges and bores, so a team's model with a partition, set or named selection on an edge can be stated. The reading carries an empty `pieces` list for a setup without any: the exam's fixtures were written again for it.
- A curve that crosses a box's face twice within 1/512 of its length has the crossing missed; the length check then refuses the piece rather than guessing.

## How we will know it was wrong

- A team's input file holds a set or named selection on an edge that no box states (a set picked node by node along a curved edge), or a piece's ends land off the box on a real part.

## Amendment 1, 2026-12-08 (slice F1b: the agent states pieces, and the exam asks it to read them)

**Context.** F1a let a setup hold pieces; nothing told a model they exist.

**Decision.**

- The setup's description, as the part tools take it (`part_tools.SETUP`, shown by the MCP server), names `pieces` and `{"piece": "C1"}` in a support's or an edge force's `on`, to be stated only when the engineer holds or loads part of an edge or a hole. The part planner on the page does not offer pieces yet: its steps hold and load edge groups, and a piece shown on the page is the founder's to decide.
- The FEA exam gains a setup, `exam-panel-bolted` (the panel clamped on the middle 40 mm of its x = 0 edge and pulled 3000 N by a bolt bearing on the far half of its 16 mm hole), and two questions on it: read the model back, and whether a clamp on part of the edge still holds the panel.

**Why (evidence).** `mcp-server/tests/test_questions.py`: the stand-in answers both questions with the reading's own words for the pieces. `api/tests/test_specialists.py`: the new setup's reading carries the skills its situations load. `fea/tests/test_part_reading.py`: the fixture is the reader's reading now.

**Consequences.** An outside model (the MCP client) can state a piece; the planner's words and the page change only on the founder's word. The real-model check runs on the fea-exam and part-tools banks.
