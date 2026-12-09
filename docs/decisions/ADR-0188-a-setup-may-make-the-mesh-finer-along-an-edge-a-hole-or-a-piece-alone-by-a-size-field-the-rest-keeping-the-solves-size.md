# ADR-0188: A setup may make the mesh finer along an edge, a hole or a piece alone, by a size field, the rest keeping the solve's size

- Status: Proposed; slice F2a of the FEA agent (mesh control); a whole hole made finer is a ring of that size, since amendment 1
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent's order: partitions, then mesh control; "the agents need to be able to recreate the model") | Drafted by: Claude Code
- Related: [ADR-0187](ADR-0187-a-setup-may-name-a-piece-of-an-edge-or-a-hole-the-part-inside-a-box-and-hold-or-load-only-it-the-solve-cuts-the-surfaces-where-the-box-crosses-it.md) (pieces), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the reading and the skills), ADR-0169 amendment 3 (the mesh check at small features)
- Area: fea, assistant

## Context

- The part solve meshes every surface at one size. Its own check (ADR-0169 amendment 3) says when that size is too coarse beside a hole, a curve or a narrow wall, and the reading says so before the solve. The only cure so far has been a smaller size everywhere. The skin panel's 10 mm hole needs 64 elements round it, about 0.49 mm, and that size everywhere is some 65,000 elements where 2,000 do elsewhere.
- An analyst seeds the edges that matter: Abaqus has local seeds, Ansys has edge sizing. The FEA deep dive names this F2: "refine locally, seed an edge, read mesh quality, run a mesh study". A team's model with local seeds cannot be recreated at one size.

## Options considered

1. A smaller size everywhere: what the solve does today, at many times the elements; rejected as the only cure.
2. Seed the refined curves alone (a fixed count of nodes on each curve), leaving the surface mesher to grade away from them: the grading is the mesher's, and quadrilaterals recombined beside a densely seeded curve came out poorly shaped; rejected.
3. A Gmsh size field: a Distance field on the curves and a Threshold field. It gives `size_mm` within two of those elements of the curve, grows back to the solve's size over three of the solve's elements, and the finest field applies where two meet. This is the background mesh every one of the solve's four meshings takes. Chosen.

## Decision

- The setup gains optional `refine`: each {"id": "F1", "size_mm", and "wall" with "edge" or "hole", or "piece"} (`part_setup.read_refine`). A size is from 0.01 to 1000 mm. The check answers `incomplete` for a wall, edge, hole or piece the setup or map does not hold, and for one place made finer twice.
- The solve (`part_solve`) finds each place's curves in the cut model, as a supported edge's are found, and cuts a piece's ends in when only `refine` names the piece. It builds the size field (`_size_fields`) for each meshing it tries, at twice the sizes for the one that splits a coarser mesh. The count a mesh is taken at (`COUNT_WITHIN`) adds the bands' elements (`refined_count`). A place no finer than the solve's size changes nothing. A result's `mesh` lists `refined` (each place's id, where and size) when there is any, so a result of one size everywhere is as it was. A kept mesh is not reused for other refinements.
- The reading's `mesh` says `one_size_everywhere`, lists `refined`, counts a hole's elements at the size there when it judges the mesh too coarse beside it, adds the bands' elements to `elements_about`, and says "finer along ..." in its sentence.
- The skill where-mesh-fine says that a setup's refine makes the mesh finer along one hole, edge or piece alone. The agent offers it there, never adding it for the engineer. The part tools' setup description names `refine`. The page's planner does not offer it yet.

## Why (evidence)

- `fea/tests/test_part_solve.py`: the skin panel at its own 2.8 mm fails the mesh check (12 and 18 elements round its holes). Made finer round them at 0.45 and 0.7 mm, it has 70 and 72 elements, passes, and balances. The elements between the holes keep 2.8 mm (median within 15 %). The mesh holds fewer than three times the one-size count. The strength ratio beside the 16 mm hole falls (9.44 to 7.47 when measured here), as the check warned a coarse mesh there reads it high. A kept mesh is not reused for another refinement.
- `fea/tests/test_part_reading.py`: the reading no longer finds the holes too coarse once they are refined, and says where the mesh is finer. `fea/tests/test_part_setup.py`: each problem and refusal.
- `tests/assistant-questions/fea-exam.json`: a question on the coarse holes asks for the skill's new words.

## Consequences

- The fix for a coarse hole costs about 3,000 elements where a smaller size everywhere cost about 65,000, so the open-hole cases fit under the ceiling.
- The skill's words change, so the exam's fixtures were written again, and the touched banks' real-model check runs on fea-exam and part-tools.
- A mesh study (the same part at two sizes, and whether its answer settled) is the next slice, F2b.

## How we will know it was wrong

- A refined mesh fails to mesh where the one-size mesh meshes (the band's transition too steep for recombination), or the ratio beside a refined hole moves more than the open-hole coupon's mesh study allows when the band is widened.

## Amendment 1, 2026-12-08 (a whole hole made finer is a ring of that size, since main rings every hole; not yet confirmed by the founder)

**Context.** Main now rings every hole of a surface with 64 elements of its own size, laid in layers and growing to the solve's size (ADR-0169 amendments 5 and 6), and studies the rings of a flat sheet until the stress at its holes settles. The skin panel's holes are no longer coarse at the solve's own size, so the example this record was built on (12 and 18 elements round the holes) is gone. Two size fields cannot both be Gmsh's background mesh.

**Options.**
- Keep the refine's own field beside the rings'. Rejected: one background field wins, and a hole would be meshed by two rules.
- Drop a refine on a whole hole. Rejected: an analyst who seeds a hole finer than 64 elements could not recreate that model.
- A whole hole made finer is ringed at that size where it is finer than its ring; an edge or a piece made finer keeps its band, and every field is one least-of field (`_ring_fields`).

**Decision.**
- `part_solve.hole_refined` gives each whole hole a setup makes finer its size. `_mesh_part` rings the hole at the smaller of that size and its ring's own (`ring_edge`); `ring_elements` counts it so. A hole made coarser than its ring keeps the ring.
- `_refined_curves` follows only edges and pieces. `_ring_fields` takes their places beside the rings, each a Threshold field kept `REFINE_BAND` of its elements from the curve and growing over `REFINE_GROWTH` of the solve's, all in one Min field. `_size_fields` is gone.
- The reading (`part_reading._mesh`) says the rings at the refined size, lists every refinement under `refined`, and counts the elements as the solve does.
- The skill `where-mesh-fine` says the solve rings each hole with 64 elements, and its Say line names the element size alone (the check of #453 found the count round a hole and the size mixed in one phrase).

**Evidence.** `cd fea && uv run pytest -q tests/test_part_solve.py -k made_finer_than_its_ring`: the 10 mm hole made finer at 0.3 mm is ringed with about 105 elements (Gmsh lays 106 for 104.7), the 16 mm hole made finer at 2 mm keeps its 64, the pulled edge made finer at 1 mm has elements of about 1 mm, the middle keeps 2.8 mm, and the mesh check passes. `tests/test_part_reading.py` reads the same before the solve.
