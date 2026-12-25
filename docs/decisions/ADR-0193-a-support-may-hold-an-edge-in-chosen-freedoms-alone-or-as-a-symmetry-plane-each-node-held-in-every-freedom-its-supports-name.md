# ADR-0193: A support may hold an edge in chosen freedoms alone, or as a symmetry plane, each node held in every freedom its supports name

- Status: Proposed; slice F4a of the FEA agent (the remaining supports and loads); an acceleration of the part's own mass since amendment 1, a support that moves its edges since amendment 2 and a moment on edges since amendment 3; joined with the simply supported edge, whose held directions are its own, since amendment 4; every held set a name of its own, since amendment 5; a moved support moves a node it shares with a support that holds none of the translations it moves, since amendment 6
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in a commercial pre-processor; "the agents need to be able to recreate the model"; order after F1 and F2: the remaining supports and loads) | Drafted by: Claude Code
- Related: ADR-0168 (the part's setup), ADR-0169 (the part solve), ADR-0182 (our own shell), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the reading and its rigid body check), [ADR-0187](ADR-0187-a-setup-may-name-a-piece-of-an-edge-or-a-hole-the-part-inside-a-box-and-hold-or-load-only-it-the-solve-cuts-the-surfaces-where-the-box-crosses-it.md) (pieces)
- Area: fea

## Context

- A part's support held its edges clamped (all six freedoms) or pinned (the three translations). An analyst's model often holds an edge otherwise: a roller that stops one translation, a guide that stops two, a hinge line that stops the translations and one turn, and above all a symmetry plane, which lets a quarter or a half of a symmetric part be solved. A team's input file with any of these could not be recreated, and the agent had to refuse or change the model.
- The deck held every support's nodes in one of two sets, `HELD` 1 to 6 and `HELD3` 1 to 3; the exported Abaqus and Ansys files did the same.

## Options considered

- Only add rollers and symmetry as named kinds. Rejected: each new kind would need its own word, while every one of them is a set of freedoms.
- Freedoms in a support's own axes (along and across its edge). Rejected for now: the part's axes are what a team's file and the solver use, and a curved edge has no one axis; a skewed hold can follow when a file needs it.
- A support names its freedoms in the part's axes (`held` with `freedoms`, some of x, y, z, rx, ry, rz), or a symmetry plane by its normal (`symmetry` with `normal` x, y or z, holding the translation along it and the turns about the other two, as the common XSYMM, YSYMM and ZSYMM do). Clamped and pinned stay, as six and three freedoms.

## Decision

- `part_setup` reads `holds` as clamped, pinned, held or symmetry. A held support must list `freedoms` (each once, at least one); a symmetry support must give `normal`; any other key is refused in a plain sentence. `held_freedoms` gives a support's freedoms by index (x 0 to rz 5).
- Each node's hold is a mask of six bits, the union of what every support on it holds. `part_solve.held_sets` groups the nodes held alike: `HELD6` (all six), `HELD3` (the translations), and `HELDM<mask>` with the runs of freedoms it holds. CalculiX's deck, the Abaqus file and the Ansys file hold those sets (Ansys: `D,N_<set>,UX,0.` for each freedom, `ALL` where all six). The in-plane deck keeps only the freedoms of its plane. Our own shell holds each node's freedoms from its mask. A curved held edge refuses a hold of turns only where it did before, now where any turn is held.
- The result's supports carry `freedoms` for a held or symmetry support (unchanged for clamped and pinned, so earlier answers are byte for byte the same).
- The reading's rigid body check adds a row for each held freedom alone, so a panel on rollers reads free to slide and turn in its plane; its words say "S1 held in z only on ..." and "as a symmetry plane (held in x, ry, rz)".
- The MCP door's setup words name held and symmetry, each "only when the engineer" holds an edge so or models part of a symmetric part. The page's planner does not offer them (customer-visible; the founder's call). The part page shows such a support as "Held in z" or "Symmetry plane, normal x" when an agent's setup has one. The enough-support skill asks whether the part rests "on a roller". The FEA exam gains one trap: a panel on rollers at both ends.

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_part_supports.py`: 7 passed (2026-12-08). On both shells (CalculiX S8R and ours), a quarter of a pinned 200 mm square cross-ply plate under 3 kPa, its two cut edges held as symmetry planes, deflects at its corner within 1 % of Navier's series at the whole plate's centre, the symmetry planes carrying no vertical force; a 200 by 20 mm strip pinned at one end and held in z alone at the other bends within 1 % of 5qL^4/384 with the laminate's d11, the roller taking half the load and no force along x or y. The decks and both files hold the freedoms named.
- `cd fea && uv run pytest -q tests/test_part_*.py tests/test_theory_markers.py`, `cd api && uv run pytest -q tests/test_specialists.py tests/test_part_tools.py tests/test_tool_list*.py tests/test_theory.py tests/test_part_reading_api.py tests/test_part_setup_api.py tests/test_part_solves_api.py`, `cd mcp-server && uv run pytest -q`, and the TS tests: all passed.

## Consequences

- A team's model held on rollers, guides or symmetry planes can be recreated, and a quarter model solved a quarter of the size.
- A support held in a few freedoms can leave a part free; the reading's rigid body check says so before a solve, as for any support.
- Freedoms are in the part's axes; a hold along a skewed edge's own axes is not yet possible.

## How we will know it was wrong

- A team's file whose support cannot be written as freedoms in the part's axes (a skewed roller, a local system on a curved edge): a support's own axes would be needed.
- A symmetry model whose answer differs from the whole model's by more than the mesh study's estimate: the plane's hold would be wrong for that shell.

## Amendment 1 (2026-12-08): an acceleration of the part's own mass, gravity among them

- Status: Proposed; slice F4b of the FEA agent
- Context: a team's model often carries its own weight (gravity) or an inertia load (a part on an accelerating vehicle). The setup had no load that follows the part's mass; the engineer would have to work out a pressure per wall by hand, which is wrong on a wall not square to gravity.
- Decision:
  - A load `{"is": "acceleration", "on": [walls], "acceleration_m_s2": [x, y, z]}` loads each element of those walls by its region's mass per area (every ply's density times its thickness) times the acceleration.
  - It goes on as the consistent forces of a force per area (`part_solve.acceleration_traction`, `consistent_traction`, three by three Gauss points). On our shell, each element puts a quarter of its share on each corner.
  - The deck, the Abaqus file and the Ansys file carry it as nodal forces, as every load.
  - The setup's check refuses it where a wall's plies' densities are not all known, naming whose is missing. The solve refuses the same.
  - The reading sums it as each wall's mass times the acceleration at the wall's middle.
  - The MCP door's setup words name it "only when the engineer loads the part by its own weight or an acceleration". The page's planner does not offer it. The part page lists it as "Acceleration (0, 0, −9.81) m/s²".
  - The FEA exam gains the panel under its own weight (its sum, 0.356 N, is the reading's).
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_loads.py`: 5 passed (2026-12-08).
  - On a flat strip, gravity's nodal forces equal those of a pressure of its weight per area to 1e-12, and add up to its weight.
  - A cantilever under its own weight moves on both shells as under that pressure, to 1e-6. Its root carries the weight, and equilibrium passes.
  - The check names a stated ply with no density.
  - The reading sums a sideways and downward acceleration to the mass times it.
- Consequences: weight and steady inertia loads are stated as the engineer states them. A rotation's centrifugal load (an acceleration that varies over the part) is not yet possible.

## Amendment 2 (2026-12-08): a support that moves its edges by a set amount

- Status: Proposed; slice F4c of the FEA agent
- Context: a team's model is often loaded by a set displacement: a test fixture pushing an edge down, a part pulled by a set stretch, an assembly's mismatch. The setup held every edge at zero, so such a model could not be recreated, and a model with no force was refused.
- Decision:
  - Any support may give `moves_mm` [x, y, z]: the translations it holds are set to those values instead of zero. A non-zero value along a translation it does not hold is refused in a plain sentence, and so are all-zero values.
  - The decks write each moving support's values in the step (`*BOUNDARY SUPPORTk, d, d, value`), after the held sets' zeros, so they replace them on that support's own nodes. The Abaqus file does the same (`*Boundary` in the step) and the Ansys file adds `D,N_SUPPORTk,UZ,value` after the zeros (`part_solve.moved_lines`). Our shell holds those freedoms at the values.
  - A node two supports share keeps the first-listed support's hold value, as it keeps its set.
  - A setup whose only load is a moving support is solved: the check and the solve accept no loads when a support moves.
  - The result's support carries `moves_mm`. The reading says "S2 held in z only and moved by (0, 0, -2) mm on ..." and "No load is stated: S2 moving its edges loads the part". The part page says "Held in z, moved (0, 0, −2) mm".
  - The MCP door's setup words name `moves_mm`. The page's planner does not offer it. The FEA exam gains the panel whose far edge is pushed 2 mm.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_loads.py`: 10 passed (2026-12-08), on both shells.
  - A cantilever strip whose tip is pushed 2 mm down, with no load stated, takes the cantilever's shape: its middle at 5/16 of the tip, within 1 %. Its tip carries 3EIδ/L³ within 2 %, balanced by the root.
  - A strip pinned at one end and pulled 0.1 mm at the other carries Ex t b δ/L within 2 %.
  - The deck, both files and the reading carry the move, and the check refuses a move along a freedom not held.
- Consequences: a set displacement is a load the agent can state as the engineer does. A turn set to a value (a set rotation) is not yet possible.

## Amendment 3 (2026-12-08): a moment on edges

- Status: Proposed; slice F4d of the FEA agent
- Context: a team's model often carries a moment on an edge: a bracket's bolt line, a cut through a larger structure where the rest is replaced by its forces and moments. The setup had forces and pressures only.
- Decision:
  - A load `{"is": "edge moment", "on": [edges or pieces], "moment_N_mm": [x, y, z]}` is a couple in the part's axes. It is spread along its edges' length as an edge force is (1/6, 4/6, 1/6 of each element edge's share), onto the nodes' rotations.
  - CalculiX's deck and the Abaqus file put it as `*CLOAD` on freedoms 4 to 6 in N mm; the Ansys file uses `F,n,MX|MY|MZ`. Our shell puts half of each segment's share on each end's rotations.
  - The supports' reactions take off a couple put straight onto a held node, and the moment balance counts the loads' couples.
  - The result's load carries `moment_N_mm`. The reading sums it as a couple (no force, the same moment about any point). The part page says "Edge moment (0, 600, 0) N·mm".
  - The MCP door's setup words name it. The page's planner does not offer it. The FEA exam gains the panel bent by a moment on its far edge.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_loads.py`: 13 passed (2026-12-08). A cantilever strip bent by a 2000 N mm moment on its tip edge bends into a circle of curvature d11 M / b on both shells: its middle and its tip are within 1 % of κx²/2. Its root takes back the moment to 1e-4, with no force, and both balances pass. The deck, both files and the reading carry the moment.
- Consequences: an edge moment is stated as the engineer states it. A moment at one point (a concentrated couple) is not yet possible; spread it over a short piece of edge.

## Amendment 4, 2026-12-09 (held freedoms and a simply supported edge in one rule; not yet confirmed by the founder)

**Context.** This record's supports (an edge held in chosen freedoms, a symmetry plane) were built on the agents' plan branch while the simply supported edge ([ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 8) was built on main. Each side held a node its own way: here by a list of freedoms in the part's axes, there by directions of the edge's own (the wall's normal, the edge's line) put into one `Hold`. Joining the branches needed one rule for a node on supports of both kinds.

**Options.** (1) Keep two paths, freedoms for these supports and directions for a simply supported edge, and refuse a node on both. Rejected: a quarter plate, simply supported on two edges and cut on two symmetry planes, is the commonest use of both. (2) Turn every support into held directions and let one function choose the node's axes and freedoms (chosen).

**Decision.** Every support gives each of its nodes the directions it holds, of displacement and of turning (`part_solve.held_directions`): a clamped, pinned or held edge and a symmetry plane the part's axes its freedoms name, a simply supported edge the wall's normal and the edge's line, and the turning about the wall's in-plane normal to the edge. `part_solve.node_hold` makes one hold of them. Where every held direction lies along an axis of the part, the node is held in exactly the freedoms its supports name, whatever their kinds, as this record decided; otherwise it is held in axes of its own, as ADR-0169 amendment 8 decided, and a combination those axes cannot express is refused in words. A turning held about a direction the displacements are held in is therefore accepted along the part's axes (an edge held in y, z and ry) and refused only along none of them. The reading before a solve (`part_reading`) counts a simply supported edge by its own directions too, so a plate simply supported on its four edges is read as held; on a wall with no one normal the reading says it is not certain. The part agent's tool words list all five kinds.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_supports.py tests/test_part_simple_support.py tests/test_part_reading.py tests/test_part_setup.py tests/test_part_files.py`: passed, 2026-12-09, with this record's own tests (the roller, the quarter plate against the whole plate) and ADR-0169 amendment 8's (Navier's plate, an edge along no axis) unchanged but for one line: the refusal is now tested on an edge along no axis.

## Amendment 5, 2026-12-10 (every held set has a name of its own)

**Context.** This record named a set of nodes held in other freedoms `HELDM<mask>`; the join with ADR-0169 amendment 8 named it `HELD<freedoms>`, so nodes held in z alone were `HELD3`, the pinned nodes' name. A practice problem's panel, its edges held in z and two of them in x or y, has a corner held in x, y and z: both sets were written `HELD3`, and CalculiX, which adds a set's second listing to the first, held the edges held in z alone in x, y and z as well. Its buckling twin then read factors thousands of times ours (1.5e4 against 6.59 on a made-up panel), and its static solve put a pull on an edge held in z alone. The Abaqus and Ansys files wrote the same two sets.

**Decision.** `part_solve.held_groups` names any freedoms but the clamped and pinned ones `HELDM<freedoms>` (`HELDM3` z alone, `HELDM34` z and rx), as this record first decided, so no two sets share a name in the deck, the twin's decks or the Abaqus and Ansys files. `HELD6` and `HELD3` keep their meaning. Our own shell, which holds each node from its `Hold`, is unchanged.

**Evidence.** Measured 2026-12-10 on a made-up 400 by 260 mm panel of 16 plies [45/-45/0/90]2s mirrored, held in z on all four edges, in x on one short edge and in y on one long edge, pushed along x on the other short edge: our buckling factors 6.593, 6.914, 9.131 and 13.11; the second solver's before 1.5e4 to 3.1e4, after 6.544, 6.864, 9.049 and 12.94, within 1.3 %. `fea/tests/test_part_supports.py`: a strip pinned at one end and held in z alone at the other, pulled along it, puts the whole pull on the pinned end on both shells (CalculiX before: all of it on the roller), and every set's name its own.

## Amendment 6, 2026-12-25 (a moved support moves a node it shares with a support that holds none of the translations it moves; not yet confirmed by the founder)

**Context.** Amendment 2 decided that a node two supports share keeps the first-listed support's hold value, as it keeps its set. Where the first-listed support holds none of the translations the other moves, that left the node at zero in a translation only the moving support holds: a quarter model whose symmetry edge is listed before its moved end kept the corner where it was while its neighbours moved. Found 2026-12-25 on a made-up strip 200 by 20 mm pulled 4 mm by its end, its long edge a symmetry plane listed first: the end read 25,374 N/mm where the laminate's stiffness is 12,307 N/mm, the corner carried 28 kN of the 101 kN, and its plies read their first failure at 0.045 mm of move where laminate theory says 1.44 mm. Our shell, the second solver's deck and the Abaqus and Ansys files all take a support's own nodes from one place, so all four were the same.

**Options.** (a) Leave the rule and ask for the moved support to be listed first: the answer hangs on the order of a list, and nothing says so. (b) Refuse a moved support that shares a node with any other: a quarter model is the commonest way to state a coupon. (c) Count a shared node with the moving support where no other support at it holds a translation the move sets, and keep the first-listed rule where one does: chosen. (d) Also refuse where another support holds the same translation at zero (a moved clamp meeting a held edge): not now, setups that solve today would stop.

**Decision.** `part_solve.held_nodes` counts a node of a moving support's edges with that support, whichever is listed first, where every other support at the node holds no translation the move sets and the node is held along the part's axes. A node held by another support in a translation the move sets stays with the first that lists it, as amendment 2 decided, and so does a node held along an edge's own axes. The node is still held in every freedom its supports name. Its reaction is counted with the moving support.

**Evidence.** `cd fea && uv run --extra mesh pytest -q tests/test_part_loads.py`: 15 passed (2026-12-25), on both shells. The strip above, its symmetry edge listed first, stretched 0.1 mm: every node moves as its place along the strip to 1e-4 of the stretch, and the moved end carries Ex t b δ/L to 0.1 %. A moved end that meets a pinned edge listed first leaves the corner with the pinned edge, as before.

**Consequences.** A quarter or half model pulled or pushed by a moved edge is right whatever the order of its supports. A setup that had such a corner answered wrong before and answers differently now: the fault is listed in `library/solver-faults/`. A static setup with no moved support, or whose moved support shares no node, is unchanged.
