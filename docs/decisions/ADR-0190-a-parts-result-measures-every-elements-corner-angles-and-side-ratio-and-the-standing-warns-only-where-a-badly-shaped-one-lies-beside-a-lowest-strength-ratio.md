# ADR-0190: A part's result measures every element's corner angles and side ratio, and the standing warns only where a badly shaped one lies beside a lowest strength ratio

- Status: Proposed; slice F2c of the FEA agent (mesh control), reading mesh quality
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent's order: partitions, then mesh control, "refine locally, seed an edge, read mesh quality, run a mesh study"; "the agents need to be able to recreate the model") | Drafted by: Claude Code
- Related: [ADR-0189](ADR-0189-a-part-may-be-solved-on-three-meshes-each-finer-everywhere-by-one-factor-and-each-number-said-settled-not-settling-or-not-known.md) (the mesh study), [ADR-0188](ADR-0188-a-setup-may-make-the-mesh-finer-along-an-edge-a-hole-or-a-piece-alone-by-a-size-field-the-rest-keeping-the-solves-size.md) (local refinement), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the standing), ADR-0169 (the part solve's mesher)
- Area: fea

## Context

- Before reading an answer, an analyst checks the elements' shapes: a commercial pre-processor's mesh verification flags a quadrilateral whose corner is under 10 or over 160 degrees, or whose longest side is more than 10 times its shortest. A stress read in a badly shaped element can be off.
- The part solve's mesher refuses a mesh with any corner nearly flat (`part_solve.LEAST_QUALITY`, Gmsh's minimum scaled Jacobian above 0.1), but nothing reported the shapes, so the agent could not say whether the elements where the answer is read are well shaped. The last of F2's four asks.

## Options considered

- Report Gmsh's own quality numbers (scaled Jacobian, gamma). Rejected: the solve's elements are the quadratic ones made from Gmsh's mesh, our own shell's included, and the numbers an engineer knows are angles and side ratios.
- Judge the whole mesh: warn whenever any element passes a limit. Rejected: a flagged element far from where the answer is read changes nothing an engineer would act on, and the standing would cry wolf.
- Measure every element's corner angles (in three dimensions, so a shell's element on a curved wall is measured as it lies) and its longest side over its shortest; flag at the common limits; say where the worst are; warn only where a flagged element lies beside a wall's lowest strength ratio.

## Decision

- `part_mesh_quality.measures` takes each element's four corners (its first nodes, S8R order) and answers its least and most corner angle, its aspect ratio (longest side over shortest), its longest side and its centre. `poor` flags an element past `ASPECT_RATIO_MOST` (10), `CORNER_ANGLE_LEAST` (10 degrees) or `CORNER_ANGLE_MOST` (160 degrees).
- `part_mesh_quality.mesh_quality` answers the part-result's `mesh.quality`: the least and most corner angle and the largest aspect ratio with their walls (and the latter's place), the limits, how many elements are flagged and on which walls (`poor`, `poor_on`), the walls whose lowest strength ratio lies within `BESIDE_SIDES` (1.5) of a flagged element's longest sides from its centre (`beside_lowest`), and one sentence (`says`). Both shells' results carry it (`part_solve`, `part_shell`); a mesh study's finest mesh carries it too.
- The standing (ADR-0186 amendment 1) gains `mesh quality` (`part_standing.quality_check`): `not run` on a result without the measure; `pass` when no flagged element lies beside a lowest strength ratio, saying the flagged ones all the same; `warn` on the walls in `beside_lowest`, which then keeps the answer from being trusted where one is the governing wall.
- MCP rule 33 says the elements' shapes are known only after a solve, from its result's mesh quality, and are answered in its words and numbers; and that a question about a run's answer is answered from the done run, part_job called again while it is queued or running (the first real-model check found the agent stopping at a running study and asking the engineer to ask again). The FEA exam gains one question on the mesh study's finest mesh.
- Nothing customer-visible changes: the part page shows no standing line it did not show before; the measure rides in the part-result the page already holds.

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_part_mesh_quality.py tests/test_part_standing.py`: 5 and 22 passed (2026-12-08). Elements of known shape: a square reads 90 degrees and 1 to 1, turned anywhere in space; a 20 to 1 strip and a rhombus with an 8 degree corner are flagged; a corner lifted out of the plane is measured as it lies (the corner across from it closes to acos(0.2), 78.5 degrees); a wall's lowest ratio in or beside a flagged element is named and one 40 mm off is not.
- The skin panel at the solve's own 2.8 mm with 64 elements round each hole (4,360 elements): corners between 48.6 and 135 degrees, sides at most 2.58 to 1, nothing flagged. The mesh study's finest mesh (1.24 mm, 144 round each hole, 15,366 elements): 34.5 to 144 degrees and 3.52 to 1, nothing flagged. The strip at 5 mm: 160 near-square elements.
- `cd fea && uv run pytest -q tests/test_part_solve.py tests/test_part_shell.py tests/test_part_job.py tests/test_part_mesh_study.py tests/test_part_reading.py tests/test_part_hole_study.py tests/test_part_design.py tests/test_part_repair.py tests/test_theory_markers.py`: all passed.

## Consequences

- The agent can answer "are my elements well shaped where it matters" from the solve's own numbers, and the standing names a badly shaped element only where it changes the answer.
- The measure costs one pass over the elements' corners (milliseconds on 15,000 elements).
- The limits are lenient: an element at 35 degrees passes. They are the limits an engineer's pre-processor uses, so the agent and the engineer agree on what is flagged.

## How we will know it was wrong

- An answer whose lowest strength ratio moves by more than its mesh study's estimate when the elements beside it are re-shaped without being made smaller: the limits would then be too lenient where stress is read.
- Engineers asking about a measure we do not give (warping, Jacobian ratio, midside node placement): the measure would need it.
