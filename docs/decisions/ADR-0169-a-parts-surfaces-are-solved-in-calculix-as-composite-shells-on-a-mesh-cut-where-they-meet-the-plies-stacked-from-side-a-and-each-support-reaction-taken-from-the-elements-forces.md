# ADR-0169: A part's surfaces are solved in CalculiX as composite shells on a mesh cut where they meet, the plies stacked from side A, and each support's reaction taken from the elements' forces

- Status: Proposed; the default element size is made larger, when a solve's ceiling on elements would refuse it, since amendment 1; a point force goes on its element by the shape functions, and probes are read the same way, since amendment 2; a material the setup states solved as the library's, and a ply with no strengths answered with no strength ratio, since amendment 3
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("we need to develop code for what we have been talking about", on building the general part agent's slices; "continue with the slices, deploy parallel agents", the same day) | Drafted by: Claude Code
- Related: [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map, its amendment 1 the surfaces), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup's check, which the solve runs first), [ADR-0067](ADR-0067-we-build-on-open-source-solvers-our-kernel-stays-the-fast-path-for-flat-linear-laminates-and-new-physics-comes-from-calculix-under-our-composite-layer.md), [ADR-0030](ADR-0030-models-from-a-spec-calculix-as-reference-solver.md) (S8R composite shells; amendment 9, global axes), [ADR-0117](ADR-0117-a-wing-is-checked-in-calculix-with-composite-shells-under-superposed-load-patterns-its-panels-buckle-as-the-engines-ritz-plates-on-the-models-loads-and-flutter-is-a-typical-section-estimate.md) (the wing in CalculiX, whose fibre axes and grouping this reuses), [ADR-0090](ADR-0090-a-tension-coupon-is-built-from-its-material-and-layup-and-the-standard-and-the-software-choose-the-rest-and-say-so.md) (a ply's out-of-plane constants), [ADR-0004](ADR-0004-sign-and-stacking-conventions.md), [ADR-0002](ADR-0002-si-units-inside-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `fea/src/anisotropy_fea/part_solve.py`, `fea/tests/test_part_solve.py`, `fea/tools/studio_tool.py` (`part-solve`), `fea/docs/theory.md` Section 15
- Area: fea

## Context

- The general part agent is built in slices (the founder's plan of 2026-12-02 and 2026-12-03). Slice 1 reads any part from a STEP file into a part map (ADR-0167): walls with ids, each surface wall drawn at its mid-thickness with a side A, its edges by id within the wall, and the seams where surfaces meet. Slice 2 checks a setup against a map: each wall's layup, supports on edges, loads on edges and walls, a failure criterion (`anisotropy.part-setup.v1`). This slice solves a setup slice 2 accepts and answers `anisotropy.part-result.v1`. The two schemas are the slices' contract, written by the coordinating agent on 2026-12-03.
- The contract fixes the conventions: plies are listed from side A to side B; a ply's angle turns from the 0 degree direction, projected onto the wall, about the normal out of side A; a direction within 10 degrees of a wall's normal is refused; edges are named by wall and edge; mm, N, kPa and degrees at the boundary, SI inside.
- CalculiX 2.21 is the solver of every model of ours that the kernel does not solve (ADR-0067). Its composite shell is the S8R, which it expands into one twenty-node brick through the laminate's thickness (ADR-0030); its layers stack from the element's negative-normal face (`fea/checks/calculix-conventions.toml`, `layer_order`); its pressure P pushes along the normal (`pressure_direction`).
- Measured here on CalculiX 2.21 (2026-12-03): a composite shell node prints no reaction moment, and its result file's nodal forces are zero; a clamped node's turning is held through the brick's nodes above and below it; `*EL PRINT` prints in each layer's own axes unless told `GLOBAL=YES`; two flat S8R elements folded by 19 degrees share one pair of expanded nodes and by 20 degrees get a knot; on a clamped curved edge the printed reactions do not balance the loads (a tube 40 mm across clamped at one end and pushed sideways at the other: the printed reactions miss the 10 N load by 3.1 %, 1.6 % and 0.9 % on 10, 5 and 2.5 mm elements), while on a flat or pinned edge they balance it to a part in ten million.

## Options considered

1. **Composite S8R shells on the surfaces as drawn, cut where they meet so the mesh shares nodes along every seam (chosen).** The OpenCASCADE fragment cuts a skin where a web stands on it; Gmsh meshes the pieces with quadrilaterals; each piece knows its wall by lying on the wall's face. Pros: exact joints with no constraint equations, any number of surfaces, the solver already in use. Cons: a seam drawn a little off another surface is not cut (it must touch within the kernel's tolerance), and laminates offset from the drawn surface are not offered yet.
2. **Solid elements through each wall (C3D20R, a layer or a ply each).** Rejected for this slice: a surface has no thickness to mesh, and a thin skin needs many elements through it; solids are solved in a later slice, with the parts the map reads as solids.
3. **Our own kernel (ADR-0067's fast path).** Rejected: it solves one flat plate's laminate with its own shell; it has no curved surfaces, no joints between walls and no knots, and building them would be a second CalculiX.
4. **Each wall meshed alone and joined to its neighbours by tie constraints.** Rejected: a tie of a shell's edge to another shell's face must carry the rotations too, which CalculiX's `*TIE` of expanded shells does through its own equations, untested here; a fragment gives the same joint with shared nodes and nothing to check.
5. **The supports' reactions as CalculiX prints them (`*NODE PRINT` RF).** Rejected as the stated value: no moment is printed, and on a clamped curved edge the printed forces do not balance the loads (Context). Kept as a check.
6. **A ply's strength ratio at the two integration points CalculiX prints in each layer, as the wing model reads its own.** Rejected: the points lie 21 % of a ply's thickness inside its faces, so in bending they miss part of the outer face's stress, and the engine's laminate check (`failure.first_ply_failure`) reads a ply at its faces. The two points give the faces exactly, the stress varying linearly through a layer.
7. **A pressure as CalculiX's own shell pressure (`*DLOAD` P).** Rejected on review, 2026-12-03: on the product's example wing, clamped at its root with 0.5 kPa on its lower skin (422.75 N over the skin's mid-surface), CalculiX put on 422.40 N, so the answer balanced the load it stated only to 1.3e-5 of the forces and 2.2e-5 of the moments added up, failing both balance checks; written as the consistent nodal forces, the same wing balanced to 3.3e-9 and 1.5e-8. On the tests' flat plate both ways balanced.

## Decision

- Solve the surface walls of a mapped part in CalculiX as composite S8R shells on a quadrilateral mesh cut where the surfaces meet (`part_solve.solve_part`); refuse a part with solid walls, a core ply, or anything the setup or the file does not support, in a plain sentence.
- Have slice 2's check pass the setup first (`part_setup.check_part_setup`, ADR-0168): a setup it does not answer `ready` is refused with its first three problems, in the check's words, and a count of the rest; a map that is not of surfaces is refused before its setup is read. The solve then refuses only what the check cannot see, such as a 0 degree direction standing on a curved wall somewhere.
- Read the file again and hold every wall's face to the map's area and every edge's curves to its length; refuse a map that does not match.
- Order each element's nodes so its normal points out of its wall's side A. List each wall's plies to CalculiX, and to the engine for every closed form, reversed: CalculiX's layer k and the engine's ply k are the setup's ply N + 1 - k, the angles unchanged (slice 2's `part_setup.engine_plies`, one function for both slices).
- Give fibre axes per group of elements whose normals agree within 1 degree: the region's 0 degree direction projected onto the group's plane, a ply turning from it about the normal out of side A.
- Clamped edges hold six freedoms, pinned edges three. An edge force goes on as the consistent forces of a uniform line load over the listed edges' total length, and a pressure as the consistent forces of a uniform pressure on each element's mid-surface; every load is written as these nodal forces (`*CLOAD`), so the load CalculiX solves is the load the answer states.
- Read each ply's stress on both faces from the two printed levels, in the ply's fibre axes, and its strength ratio by the engine: R is the factor on every load at which the criterion is reached, 1 at first-ply failure, so a wall's governing point is its lowest R (`lowest_strength_ratio`). Without a criterion in the setup, maximum stress (the engine's default and the example wing's); Tsai-Wu is refused, as slice 2 refuses it, the setup having no place for f12*, and maximum strain while the library states no strain limits.
- State each support's force and moment from the forces the elements put on its brick nodes, less the loads put straight onto its nodes, about the length-weighted middle of its edges; check on every answer that they balance the loads' forces and moments, and that they agree with CalculiX's printed reactions (a clamped curved edge's disagreement is reported, not hidden).
- Without a size in the request, an element size from the part's area over 2000 elements, at most a quarter of its narrowest wall, to two figures; the result says where the size came from.

## As built (2026-12-03)

- `fea/src/anisotropy_fea/part_solve.py`: `solve_part` (the part-result) and `solve` (the same, keeping the model, the displacements and every ply face), `surface_walls`, `setup_ready` (slice 2's check), `read_setup`, `build_model` (re-import, check against the map, fragment, `_generate`'s four meshing ways, orientation), `orientation_groups`, `applied_forces`, `write_deck`, `ply_faces`, `read_answer`, `support_reactions`, `expanded_node_forces`, `node_normals`; `PartSolveRefused`.
- `fea/tests/test_part_solve.py`: 30 tests, every physics test against the engine's closed forms (Why), the refusals, and the studio tool's command.
- `fea/tools/studio_tool.py part-solve <request.json> --out <dir>`: the request {step, part_map, setup, element_size_mm}, part-result.json with `solved`, `refused` or `unavailable`.
- `fea/docs/theory.md` Section 15 states the equations with their code markers.
- **Where the result goes beyond the contract.** Each support also states `holds` and `about_mm`, the point its moment is taken about, which the contract does not name; each wall `mode` (the criterion's governing mode) and `region`; the displacement `vector_mm`; the mesh `element_size_from`; the result `loads` (each load's total force as applied) and `seconds`; the checks a third, `printed reactions`. The criterion is named as the engine and slice 2's check name it (`max_stress`); a setup may write it with a hyphen or an underscore.
- **Flaws found in the contract.** (1) The contract named a wall's governing ratio `largest_strength_ratio`, though it is the lowest R; the result names it `lowest_strength_ratio`. (2) Tsai-Wu needs f12*, which the setup cannot state, so it is refused in both slices. (3) The point a support's `moment_N_mm` is taken about was unstated (now `about_mm`). (4) "The engine's and the wing model's convention" holds for the meaning of R, but the two read a ply at different places: the engine at its faces, the wing at its integration points; this slice reads the faces. (5) The 10 degree rule is checked at every element's normal, and the projection is made per group of elements within 1 degree, so the fibre lies within a degree of the contract's pointwise rule.

## Why (evidence)

`cd fea && uv run --no-sync pytest -q tests/test_part_solve.py`: 30 passed in 20.5 s (CalculiX 2.21, Gmsh 4.15.2), 2026-12-03, with the setup's check run first (slice 2 joined) and every load written as nodal forces; the example wing's pressure test fails with `*DLOAD` (run here by putting the earlier code back). Each physics check against a closed form computed with the engine's IM7/8552 (`fea/tests/test_part_solve.py`):

| Check | Here | Closed form | Difference |
| --- | --- | --- | --- |
| Strip 200 x 20 mm, [0/90/0/90]s, clamped, 1 N at the tip, 5 mm elements: tip deflection | 4.55228 mm | F L^3 d11 / (3 b) = 4.55093 mm | +0.030 % |
| The same strip at mid-span: every ply face's strength ratio, maximum stress | 74.20503 (lowest) | `first_ply_failure` of the moment there: 74.20503 | at most 3e-7 |
| The same strip at the clamp, which holds its bending across: the wall's lowest ratio | 37.62 | the free strip's at that place: 38.77 | -3.0 % |
| Strip [45/0/-30/90] pulled by 1000 N, the 0 degree direction stated leaning out of the strip: every ply face's stress in its fibre axes at mid-length, away from the free edges | | laminate theory | at most 0.53 %, side A up and turned over |
| The same strip's twist from x = 50 to 150 mm | 0.199870 | -kappa_xy dx / 2 = 0.199769 | +0.05 %, side A up and turned over |
| Strip [0/90] pulled by 100 N: tip deflection out of side A | 59.3223 mm | -b11 N_x L^2 / 2 = 59.3243 mm | -0.004 %; -59.3222 mm along z with side A turned over |
| Plate 200 x 200 mm, [0/90/0/90]s, pinned, 3 kPa on side A or side B, 10 mm elements: deflection at the middle | -1.563531 / +1.563531 mm | Navier's series (Kirchhoff): -1.559078 / +1.559078 mm | +0.29 % (Navier's plate has no transverse shear) |
| Tee, the web's top edge pulled (0, 50, 100) N, only the skin clamped: the clamp's force and moment about its edge's middle | (0, -50, -100) N; (1500, 10000, -4999.99) N mm | -F and -(r x F) | 41 seam nodes shared, as the 10 mm mesh puts them |

Every solved answer balanced its supports' forces against its loads to between 2.7e-9 and 2e-8 of the forces added up, and its moments to between 2.3e-9 and 4.2e-8; the forces from the elements agreed with CalculiX's printed reactions to between 4.3e-9 and 1.4e-6 of a node's forces. With the deck's layers listed from side A instead of reversed, the two coupling tests and the two tension tests fail; with the angles turned about the other normal, the two tension tests fail on the twist (run here on 2026-12-03 by changing the code and putting it back).

Other parts run once by hand (not in the tests): the angle of two surfaces meeting edge to edge (ADR-0167's `angle_surfaces`), every check passed; the skin panel with two holes under a pressure, passed; a tube clamped at one end and pushed sideways at the other, 1180 elements by frontal-Delaunay (the first two meshing ways leave elements wrapped round a closed surface), forces and moments balanced to 8.1e-9 and 6.8e-9, and the printed reactions 2.2 % apart at a node; a 16-ply strip in global axes solved.

## Consequences

- A part map and a setup now give a solved answer; the agent can put any surface part through a static check. The answer is read where the engine reads a laminate, so a hand check with the engine agrees with it.
- We depend on the fragment cutting surfaces that touch, on Gmsh's quadrilateral meshing, and on our integration of CalculiX's brick matching CalculiX's own (checked on every answer by the printed-reactions check).
- The part's ratios are read at ply faces, the wing's at integration points: on the same laminate in bending the wing's ratio is the higher, by 27 % for two plies and 5.6 % for eight (the outer ply's level over its face). Whether the wing should read the faces too is open.
- Not done: solid walls, sandwich cores, offsets, a mesh study, large displacement, buckling, temperature. CalculiX's SPOOLES solver stops on some large composite models (`calculix.KNOWN_FATALS`); such a stop is refused with a request for a larger element size.

## How we will know it was wrong

- A part whose surfaces touch but are not cut, so a seam is not shared (a web that moves apart from its skin), or a surface Gmsh cannot mesh well at any sensible size.
- An equilibrium or a printed-reactions check that fails on a flat or pinned support, or an equilibrium check that fails on any part.
- A closed form of the tests moving past its tolerance after a change of CalculiX or Gmsh.
- The default size giving answers that move by more than a few percent when the size is halved on a customer's part.

## Amendment 1, 2026-12-03 (a default element size past a solve's ceiling is made larger to stay within it)

**Context.** A solve run as a hosted job is held to a ceiling on its elements (ADR-0170): 30,000 for laminates of 8 plies or fewer, and fewer for thicker ones (`part_solve.most_elements_for`). The default element size of this record (the area over 2000 elements, at least 4 across the narrowest wall) can pass that ceiling. The product's example wing (`fea/tests/part_library.py`, `product_wing`) has a narrowest wall 29.7 mm wide, so its default is 7.4 mm, about 35,347 elements by its area. The job refused it at its own default size, which the customer had not chosen.

**Options.**
1. Refuse the default size, as before, and ask for a larger one. Rejected: the customer gave no size, and a size the solve chose itself should not be the reason it refuses.
2. When a ceiling holds the solve and no size is asked for, make the rule's size larger, to the smallest size of two figures whose count by area is a tenth under the ceiling, then hold the finished mesh to the ceiling as before (chosen). The narrowest wall may then have fewer than four elements across, so the result says how many.
3. The same without the tenth to spare. Rejected: a mesh holds a few percent more elements than its area over the size squared (the wing 3.1 % more at 7.4 mm, 3.7 % at 8.2 mm, 6.2 % at 8.5 mm), so a size aimed at the ceiling itself would often be refused after its mesh.
4. Mesh, count, and make the size larger again while the mesh passes the ceiling. Rejected: each mesh of the wing takes 10 to 15 s, and a size a tenth under the ceiling fits.
5. Change the rule itself for every solve. Rejected: the studio tool's solve, run locally, has no ceiling and keeps 4 elements across the narrowest wall.

**Decision.** Option 2, asked for by the coordinating agent's review of slice 4a on 2026-12-03, under the founder's instruction of the same day ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7). `part_solve.size_within_ceiling` gives the rule's size when its count is within the ceiling. Otherwise it gives the smallest two-figure size, rounded up, whose area count is `GROWN_SPARE` (1.1) times under it. The part-result's `element_size_from` then says the rule's size and count, that the size was made larger to stay within the most elements a solve here takes, the new size, and the elements across the narrowest wall. A grown size that would leave the narrowest wall fewer than two elements across (`FEWEST_ACROSS`), which could not bend it, refuses the part as too large to solve here, in words that give the size and the wall. A size the request gives is never changed: past the ceiling it is refused, as before. Without a ceiling nothing changes.

**Evidence.** `fea/tests/test_part_job.py`, 2026-12-03 (CalculiX 2.21, Gmsh 4.15.2):
- The wing with no size asked for, under the job's 30,000, is made 8.5 mm (26,790 elements by its area). Its mesh holds 28,464 and passes the ceiling, and its sentence ends "the size was made larger to stay within the 30,000 elements a solve here takes, to 8.5 mm, so the narrowest wall is 3.5 elements across". The test stops it where CalculiX would start.
- Asked for 7.4 mm, the wing is refused at the check, as before.
- The strip under a ceiling of 1,000 is made 2.1 mm from its rule's 1.4 mm and solved, and its result says why. Without a ceiling, or within one, it keeps 1.4 mm and the rule's sentence.
- The wing at 8.2 mm (29,855 elements, 8 plies) was solved as a job in 168 s and peaked at 5.45 GiB (ADR-0170's measurements). 8.5 mm holds fewer elements; its solve is not timed (UNVERIFIED).
- Whether 3.5 elements across the narrowest wall changes the wing's answer by more than a few percent is not measured; the record's last trigger, a default size whose answer moves when halved, covers it.

## Amendment 2, 2026-12-04 (a point force and probes on the mesh)

**Context.** A setup may now state a point force on one wall and probes, points where the displacement is read (ADR-0168 amendment 1). The solve has to put the force on the mesh at its point and read each probe there, wherever the nodes happen to fall.

**Options.**
1. The element of the wall that holds the point, found on the mesh, and its eight shape functions there: each node gets N_a(xi, eta) times the force, and a probe's displacement is the sum of N_a times the nodes' displacements. Chosen.
2. A node made at each point (the point embedded in the mesh). Rejected: the mesh would depend on the loads and the probes, so a layup design could not solve one mesh round after round (ADR-0173), and a point on a seam needs the seam's curve split.
3. The nearest node. Rejected: up to half an element from the point, so the answer moves with the mesh.

**Decision.** Option 1. `place_on_wall` takes the wall's elements whose box, grown by the reach below, holds the point and, in each, the place (xi, eta) nearest it by Gauss-Newton steps on the element's eight-node map, kept within the element; the nearest wins. The point is on the wall when it lies within the reach of that place: half the wall's laminate thickness and a tenth of the element size (`POINT_REACH`), since a curved wall's straight-edged element stands up to h²/8R off the surface drawn, under h/10 for a radius of 1.25 h or more. Farther, the solve is refused before CalculiX runs, in words that give the point, the wall, how far it lies from the wall's mesh and the reach. The nodal forces add up to the force and their moment about any point is the force's at its point, because the element maps its nodes' places with the same functions. The answer gives each point force's place on the mesh (`at_mm`) and how far the stated point lies from it (`off_mm`) beside its force, and each probe's id, name, wall, place, `off_mm` and `displacement_mm`. A point force puts some force on a held node when its element touches a support; the reactions subtract it there, as they do any load put straight onto a node.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_solve.py` (2026-12-04, CalculiX 2.21, Gmsh 4.15.2):
- A cross-ply strip 200 x 20 mm clamped at x = 0, pushed at (124, 7) mm, between nodes: one element's eight nodes are loaded, their forces add up to the force and their moment is the force's at the point to 1e-12. The tip's probe reads F a²(3L - a) d11 / 6b to 0.044 % at 10, 5 and 2.5 mm elements, and equals the node's own displacement there; a probe inside an element beyond the load reads the cantilever's F a²(3x - a) d11 / 6b to 0.13 % (the strip twists a little under the off-centre load).
- A point force 30 mm past the strip's end and a probe 2.5 mm beside its edge are refused before the solve with those distances.


## Amendment 3, 2026-12-04 (a material the setup states, and a ply with no strengths answered with no strength ratio)

**Context.** The setup may state a ply material by its constants, and a ply with no strengths no longer stops the check ([ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) amendment 2). The solve refused any ply whose material states no strengths.

**Options.**
1. Keep the refusal. Rejected: a question of stiffness has its answer without strengths.
2. Solve, and answer the walls of plies with no strengths with no strength ratio (`lowest_strength_ratio` null), saying why in `strength_ratios_missing`. Chosen.

**Decision.** Option 2. `read_setup` makes a material of the setup's own with `part_setup.own_material`, the check's own maker; the deck names it as it names a library material. The ratios are worked for plies whose material states strengths only; the job's headline says why none is given. A repair on a wall of the setup's own material is refused in plain words: the engine's repair takes its ply's strengths and repair values from the library.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_setup.py tests/test_part_solve.py tests/test_part_design.py tests/test_part_repair.py tests/test_part_job.py tests/test_theory_markers.py`: 265 passed, 1 skipped (2026-12-04). The strip with IM7/8552's constants typed as M1 deflects as with the library's material to 1e-6; with no strengths its wall has no strength ratio and the answer says "M1 states no strengths, so its plies have no strength ratio".
