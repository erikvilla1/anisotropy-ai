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

## Amendment 2, 2026-12-13 (a piece of a wall's area: a support over a band, a pad or a whole face, and a pressure on part of a wall)

**Context.** A support held edges, holes and pieces of them only. A tension coupon's grips hold its tabs over a grip length, a pad holds a face over a patch, and a plate statement may hold a whole face in some freedoms; the plate and coupon pages state these as boxes of the face (their Tab and Face regions), and the one model could not, which kept them off it (ADR-0206 amendment 31's order for retiring the separate planners). The supports and loads library listed it as a gap (`area-support`).

**Decision.**

- A piece with a `wall` and neither `edge` nor `hole` is a piece of that wall's area: the part of the wall inside its `within_mm` box, or the whole wall without one, as an Abaqus face partition with its set or an Ansys named selection of areas. A support names it as any piece, `{"piece": "C1"}` in its `on`, and holds it clamped, pinned or in chosen freedoms, and may move it (`moves_mm`).
- The solve cuts the wall along the box's outline: the part of the wall's face inside the box (thickened across a side the box has none along, so a box drawn in the wall's plane holds it) is fragmented with the part's surfaces, so every element lies wholly in the area or out of it. The area's elements are its wall's elements whose middle lies in the box; their area must be the box's part of the wall to a percent, or the piece "could not be followed through the mesh". The support holds every node of those elements: the piece's `edge_lines` are every side of its elements, end, middle, end, so everything that holds an edge's nodes (our shell, the CalculiX twin and its deck, the files for other programs, the reactions, the checks) holds the area's without a change.
- A pressure's `on` may name a piece of a wall's area, `{"piece": "C2"}`, beside or in place of whole walls, and pushes on that piece's elements alone, uniform, along a line (`varies`) or along a direction (`acts`) as on a wall (`part_solve.pressed`, used by our shell, the CalculiX deck, the solid and the rigid-motion check alike). Not as a sine, which falls to nothing on whole walls' sides; not on a piece and its own wall both, which would push there twice; not on a piece of an edge or a hole. The reading adds it up from the box on a flat wall square to an axis with no hole reaching into the box, and leaves it to the solve elsewhere.
- The stress has no finite value at a corner of a held area inside the part, a node of one of the area's elements and of others beside it (`singular_places`, "a corner of support S1's area"); at a band's end on the wall's free edge it is the clamp's end already (`part_shell.held_edge_nodes`).
- Refused, by the check and the solve alike: a piece of a wall's area simply supported or a symmetry plane (they hold a line), an edge force or edge moment on one, a mesh made finer along one, a box off the wall's plane or clear of its edges, a box that holds none of the drawn surface; solid walls refuse a held area for now.
- The reading lists it as "the part of the area of W1 within x … mm" and holds the part's rigid motions at the box's corners laid on the wall's plane (three corners not in a line hold all a held area holds).
- The library gains `held-area` (a grip's band, a pad, a face held down) and drops the `area-support` gap.
- Not in this amendment: a force spread over a piece of a wall's area (a traction), a tied grip (moving as one body), and the setup's description as the part tools show it to a model: an agent states an area piece only once its words change, with a real-model check.

**Why (evidence).** `fea/tests/test_part_area_pieces.py`, on made-up strips: a strip 200 x 20 mm clamped over the band x ≤ 32 mm (not a whole number of 5 mm elements) has the band's nodes end at x = 32 mm and its tip move as the 168 mm strip clamped at its end does (measured 2e-11 apart) and as the beam's F L^3 d11 / (3 b) (0.04 %), the support taking the whole force and the band's two inner corners singular; the strip gripped over both 32 mm bands, one moved 0.1 mm, carries b / a11 times 0.1 / 136 mm (0.003 %), the fixed grip the same opposite; held down in z over its whole face, it does not move under 10 kPa and the support carries the 40 N; clamped at x = 0 with 10 kPa on its part x ≥ 100 mm alone, the clamp carries 20 N at 150 mm and the tip moves as a cantilever under a line load over that part, w d11 / (24 b) (3 L^4 - 4 a^3 L + a^4), to half a percent, and the reading adds up the same 20 N; a pressure on a piece and its wall both, as a sine on a piece, or on a piece of an edge each make the setup incomplete in a sentence; a box beside the strip is refused, a mesh cut for another band is not reused, a solid wall refuses it; the check answers a band, a pad and a whole face ready and each refusal in a sentence; the reading lists the band and finds the strip held, and held in z alone free to slide and turn in its plane. `fea/tests/test_supports_loads_library.py`: the new entry's example (both grips of a strip, one moved) is ready.

**Consequences.** The plate's Tab and Face supports, a pressure on a box of a plate's face and a coupon's gripped tabs can be stated on the one model (`part_as_plate`'s mapping is the model-tree's to extend). It changes what the solver models, so it merges on the founder's yes.
