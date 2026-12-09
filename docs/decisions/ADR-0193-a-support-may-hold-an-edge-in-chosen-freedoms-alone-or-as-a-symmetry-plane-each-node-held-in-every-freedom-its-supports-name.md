# ADR-0193: A support may hold an edge in chosen freedoms alone, or as a symmetry plane, each node held in every freedom its supports name

- Status: Proposed; slice F4a of the FEA agent (the remaining supports and loads); joined with the simply supported edge, whose held directions are its own, since amendment 1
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

## Amendment 1, 2026-12-09 (held freedoms and a simply supported edge in one rule; not yet confirmed by the founder)

**Context.** This record's supports (an edge held in chosen freedoms, a symmetry plane) were built on the agents' plan branch while the simply supported edge ([ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 8) was built on main. Each side held a node its own way: here by a list of freedoms in the part's axes, there by directions of the edge's own (the wall's normal, the edge's line) put into one `Hold`. Joining the branches needed one rule for a node on supports of both kinds.

**Options.** (1) Keep two paths, freedoms for these supports and directions for a simply supported edge, and refuse a node on both. Rejected: a quarter plate, simply supported on two edges and cut on two symmetry planes, is the commonest use of both. (2) Turn every support into held directions and let one function choose the node's axes and freedoms (chosen).

**Decision.** Every support gives each of its nodes the directions it holds, of displacement and of turning (`part_solve.held_directions`): a clamped, pinned or held edge and a symmetry plane the part's axes its freedoms name, a simply supported edge the wall's normal and the edge's line, and the turning about the wall's in-plane normal to the edge. `part_solve.node_hold` makes one hold of them. Where every held direction lies along an axis of the part, the node is held in exactly the freedoms its supports name, whatever their kinds, as this record decided; otherwise it is held in axes of its own, as ADR-0169 amendment 8 decided, and a combination those axes cannot express is refused in words. A turning held about a direction the displacements are held in is therefore accepted along the part's axes (an edge held in y, z and ry) and refused only along none of them. The reading before a solve (`part_reading`) counts a simply supported edge by its own directions too, so a plate simply supported on its four edges is read as held; on a wall with no one normal the reading says it is not certain. The part agent's tool words list all five kinds.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_supports.py tests/test_part_simple_support.py tests/test_part_reading.py tests/test_part_setup.py tests/test_part_files.py`: passed, 2026-12-09, with this record's own tests (the roller, the quarter plate against the whole plate) and ADR-0169 amendment 8's (Navier's plate, an edge along no axis) unchanged but for one line: the refusal is now tested on an edge along no axis.
