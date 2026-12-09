# ADR-0168: A part's setup is checked against its part map: refused when it is not one, incomplete with every problem named where it is, and each layup's numbers from the engine

- Status: Proposed; a load may be a point force on one wall, and a setup may name probes, points where the solve reads the displacement, since amendment 1; a ply material stated by its constants, and a ply with no strengths noted rather than a problem, since amendment 2; a support may also hold its edges simply supported, by [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 8; a pressure may be shaped as a sine, by [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 9; such a material may state its transverse shear moduli G13 and G23, since amendment 3
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("we need to develop code for what we have been talking about", on building the general part agent's slices; "continue with the slices, deploy parallel agents", the same day) | Drafted by: Claude Code
- Related: [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map this reads), [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md) (the process a file from outside is read in), [ADR-0164](ADR-0164-im7-8552-defaults-to-ncamps-normalized-means-fibre-dominated-values-normalized-to-the-nominal-ply-the-measured-means-kept-as-a-dataset.md), `fea/src/anisotropy_fea/part_setup.py`, `fea/tests/test_part_setup.py`, `fea/tools/studio_tool.py` (`part-setup`), `api/src/anisotropy_api/main.py` (`check_part_setup`), `api/src/anisotropy_api/live.py` (`LiveSolver.check_part_setup`), `api/tests/test_part_setup_api.py`
- Area: fea, api

## Context

- Slice 1 (ADR-0167) reads any STEP file into a part map: walls with ids `W1`, `W2`, ..., each with its side A, its edges (ids unique only within the wall) and, for a wall drawn solid, its thickness. A customer's file holds no plies and no material.
- Slice 2 of the general part agent is the step after it: the engineer, our consultant or the agent states a layup on the part's walls, where the part is held and how it is loaded, and the product says whether that is enough to solve, before slice 3 solves it in CalculiX. The two slices share a written contract (`anisotropy.part-setup.v1`, kept with the plan, not in the repository): its fields, plies listed from side A to side B, angles about the normal out of side A from `zero_degrees` projected on the wall, an edge named `{wall, edge}`, units mm, N, kPa and degrees, and that slice 2 checks ids, regions, materials, ranges, a solid wall's thickness, supports and loads and answers the engine's numbers for each layup.
- The engine lists plies from the bottom face up, its first ply at z = -h/2, angles counterclockwise about +z (ADR-0004). The library states density for most ply materials, but not all (HTS40/TC250, IM7/8552's B-basis datasets), and strain limits for none; the engine's Tsai-Wu needs an interaction term f12* that no library record states (`failure.check_criterion`).
- Over the API the part map comes from the page, not from the reader: its shape cannot be assumed.

## Options considered

1. **One check in the fea package with two outcomes (chosen).** A setup or a map that is not one (a wrong type, a key it does not take or lacks, a number that is not finite, a list or a word past its limit, an id not of its form or given twice) is refused with one plain sentence. A setup that is one but is not right for this part yet is answered `incomplete` with every problem found, each with where it is. Pros: an agent fixes all it is told in one round; a malformed request never reaches the engine. Cons: two kinds of answer for the page to show.
2. **Refuse at the first problem**, as most of the product's checks do. Rejected: an agent setting up a part of twelve walls would learn of its problems one round trip at a time, and a wall left without a layup is a step not yet taken, not an error.
3. **Check in the API with its schemas.** Rejected: the check needs the engine's library and the map's meaning, and the API depends on the engine alone while the fea package runs in processes of its own (ADR-0051); the API checks only that the body is two objects within its size.
4. **A ply's thickness from the library's cured ply thickness when none is stated.** Rejected: ADR-0003, nothing defaulted; the setup states it.
5. **A wall's mass from a new engine function.** Rejected for now: it is one product, the engine's mass per area (`summary.laminate_summary`) times the map's area, as the engine's wing works its masses (width times thickness times density, `wing/section.py`); a function would add no physics. The product is taken here and said so (see Consequences).
6. **How close a layup's thickness must be to a solid wall's drawn thickness.** A nanometre (the map's size tolerance): rejected, a CAD thickness is drawn to a round figure, not to a stack of cured plies. 5 %, a cured ply's spread: rejected, it lets a ply too many or too few pass on a thin wall. 1 % of the larger, as the map itself takes two thicknesses to be one wall's (`part_map.SAME_THICKNESS`), plus a nanometre: chosen.
7. **Tsai-Wu**: add an `f12_star` field to the setup, or answer it as a problem. A field is not in the contract both slices build to; it is a problem that says so (see Consequences).
8. **Check in a warm worker (`serve`)** rather than a fresh process. Rejected for now: the request is from outside, as a part's file is, and is held to the same process, environment and time limit; a cold check takes about 0.7 s.

## Decision

Option 1, with 6 at 1 %. `check_part_setup(part_map, setup)` (`fea/src/anisotropy_fea/part_setup.py`) answers `anisotropy.part-setup-check.v1`:

- `state`: `ready` (nothing stops the solve) or `incomplete`; `problems`: each `{where, says}`, `where` the id of the region, wall, support or load, or `supports`, `loads`, `criterion`, `walls` for the setup as a whole; `notes`: what the solve leaves out without being stopped (a block, faces no wall explains), in the same form.
- `criterion`: the engine's name (`max_stress`, `max_strain`, `tsai_hill`, `tsai_wu`), read in either spelling (`tsai-hill`, `tsai_hill`), and `criterion_stated`; without one, `max_stress`, the engine's own default (`failure.first_ply_failure`) and the example wing's.
- `regions`: `id`, `name`, the `walls` it gives its layup, `plies` (a count), `thickness_mm`, `symmetric`, `balanced`, `Ex_MPa`, `Ey_MPa`, `Gxy_MPa`, `nu_xy`, `nu_yx` (the laminate free to bend as it stretches, `engineering.engineering_constants`; x along the 0 degree direction, y 90 degrees from it about the normal out of side A), `areal_mass_kg_per_m2` with `areal_mass_missing`, and `mass_g`; null numbers for a region whose plies have a problem.
- `walls`: every wall of the map, in its order: `id`, `name`, `region`, `area_mm2`, `mass_g`. `mass_g`: the walls' together, or null with `mass_missing` saying why.

Ply order: the engine's first ply is the setup's last, on side B (`engine_plies`): in a wall's axes z points out of side A, so side A is the engine's top face, and the angles are unchanged, since both turn about that z. None of the numbers answered depends on the order: reversing a stack changes the sign of B alone, and the thickness, the mass and the in-plane block of the inverted ABD do not change.

Problems: a wall in no region (named by its id and name), a wall in two, an id the map does not hold, an edge its wall does not have (with the wall's edges), an edge held by two supports, an entry listed twice; a material the library does not hold (with its ply materials), a dataset it does not hold, a sandwich core (not offered in a layup yet), one the library cannot make a ply of (its words); an angle outside -90 to 90 degrees (with the same fibre direction inside), a ply not more than 0 and at most 2 mm thick; `zero_degrees` of no length, or within 10 degrees of a flat wall's normal (named by the wall); a solid wall whose drawn thickness, or either end of a taper, differs from its layup's by more than 1 % (both numbers named); no support, no load, a zero force, a force past 1e9 N on an axis, a pressure not above zero or past 1e7 kPa, a support or load on nothing, edges of no length; Tsai-Wu (no f12*), maximum strain (no strain limits in the library), a material with no strengths under the other criteria.

Refusals (`PartSetupRefused`): the setup's and the map's schemas (`anisotropy.part-setup.v1`, `anisotropy.part-map.v1`), unknown or missing keys at every level of the setup, ids by their forms (`R1`, `S1`, `L1`, `W1`, `E1`, `B1`), numbers finite and not booleans, `holds` clamped or pinned, a load an `edge force` (`force_N`) or a `pressure` (`pressure_kPa`, `pushes_on` side_a or side_b), at most 500 regions, 500 plies a region, 200 supports, 200 loads, 4000 entries a list, names 120 characters and ids of materials 200, no unprinted characters. In the map: its walls' ids, kinds, areas, unit normals, a solid's thickness range and constancy, a surface's lack of thickness, each edge's id once in its wall and its length, its bodies' ids and kinds; its other keys are not read. A request to the tool is JSON with no NaN or infinity, no key twice in an object and no nesting past Python's own limit.

The studio tool's `part-setup` command reads `{part_map, setup}` and writes `part-setup.json`: the state with the check, or `refused` with the sentence. `POST /v1/part-setups` takes the same body, at most 5,000,000 bytes, and has `LiveSolver.check_part_setup` run the command as a part's file is read (a fresh process in a folder of its own, removed after, none of the service's keys, the same time limit and its own end, two at a time, one per signed-in person); it answers `ready` or `incomplete` with the check, or `refused`; nothing is kept. The run record holds the request's size and SHA-256 and the state and counts, or the refusal's sentence.

## As built (2026-12-03)

- `fea/src/anisotropy_fea/part_setup.py`: `check_part_setup`, `read_request`, `engine_plies`, `PartSetupRefused`.
- `fea/tools/studio_tool.py`: `part-setup` (`part_setup_check`).
- `api/src/anisotropy_api/main.py` (`PART_SETUPS`, `check_part_setup`), `schemas.py` (`PartSetupRequest`, `PartSetupReceipt`, `PartSetupResponse`, `PART_SETUP_LIMIT_BYTES`), `live.py` (`check_part_setup`; `_read_file` takes the name the request is written under).
- `.github/workflows/tests.yml`: the fea job's step with Gmsh runs `api/tests/test_part_setup_api.py` too, so its real-tool test cannot skip there.
- Differences from the contract: every wall, solid or surface, must be in a region (the contract says "every surface wall"; a solid wall needs a layup as much); at least one load is required (the contract asks only that loads be finite and non-zero); a 0 degree direction standing on a flat wall is a problem of the check, not a refusal, so it is listed with the others; curved walls are not judged for it here (the map gives them no normal).

## Why (evidence)

- `cd fea && uv run --no-sync pytest -q tests/test_part_setup.py`: 87 passed in 3.0 s (2026-12-03, Linux, Gmsh 4.15.2). The maps are the reader's own of six library parts. A quasi-isotropic skin's Ex, Ey, Gxy and nu_xy equal the engine's own call on the plies as stated to 1e-12, Ex = Ey and Gxy = Ex / 2(1 + nu) to 1e-9; a [0]8 web's constants are IM7/8552's E1, E2, G12 and nu12; the masses are 1580 kg/m3 times thickness times area by hand; [0/90] from side A goes to the engine 90 first, its B11 positive, and its constants are the engine's for either order (with the reversal removed that test fails); a 3 mm plate takes 16 plies of 0.1875 or 0.1872 mm and names 16 of 0.18288 (2.92608 mm); the closed box's ends take a 0 degree direction 11 degrees from their normal and not 9; HTS40/TC250 leaves the mass null with the reason; 25 malformed setups, 15 malformed maps and 7 malformed requests are refused in the sentences the tests hold.
- `cd api && uv run --no-sync pytest -q -rs tests/test_part_setup_api.py tests/test_part_map_api.py`: 18 passed (2026-12-03), the last of this file with the real tools: the plate the product writes, [45/0/-45/90]s of IM7/8552, read into a map and given that layup from side A, is ready, its layup 1.46304 mm thick as the wall is drawn.
- `studio_tool.py part-setup` on the example wing's map (12 walls, 12 KB) answers in 0.66 to 0.70 s cold (three runs, this container).
- No evidence yet on a customer's part or on what the agent sends.

## Consequences

- The agent and the page can say, before any solve, what a part still needs, wall by wall, and what each layup weighs and how stiff it is in its plane.
- Slice 3 solves only what this answers `ready`, and at integration calls this first. It must give the engine the plies side B first, as `engine_plies` does, and judge `zero_degrees` on curved walls itself.
- Tsai-Wu cannot be chosen until a setup can state f12* (the contract's example names it): a field the contract gains, or a value the library states. Maximum strain waits for strain limits the same way.
- A wall's mass is multiplied here from the engine's mass per area, not computed by the engine (option 5). If the founder reads ADR-0001 as covering it, it moves into the engine.
- 1 % may be too tight for files drawn to a nominal thickness: a 1.5 mm drawing of eight 0.183 mm plies (1.463 mm) is a problem.

## How we will know it was wrong

- Engineers or the agent are told of thickness mismatches they consider the same part on most files they bring (the 1 % is too tight).
- A setup answered `ready` fails in the solve for a reason this could have named.
- The agent needs more than two rounds to make a part's setup ready on the founder's blind set.

## Amendment 1, 2026-12-04 (a point force, and probes where the displacement is read)

**Context.** A test article is often loaded by an actuator at one point and measured by displacement gauges at others: a box beam pushed at one corner of its tip, its tip's deflection read above each web. A setup could state only a force spread along whole edges or a pressure, and the solve answered only the largest displacement and where. The engineer's question, how far these points move under that force, could not be set up or answered. The founder asked on 2026-12-04 that the product's own assistant solve such problems from the engineer's words ("our Ai in the software needs to be able to solve the benchmarks").

**Options.**
1. A `point force` load, `{"id", "is": "point force", "wall", "at_mm", "force_N"}`, on one wall named by its id, and an optional list of `probes`, `{"id": "P1", "wall", "at_mm", "name"?}`, in the setup. Chosen.
2. A point force with no wall, the solve finding the nearest. Rejected: a point where two walls join is on both, and a wall typed wrong would load another part of the model without a word; naming the wall lets the check refuse an id the map does not hold.
3. A point force put on the nearest node. Rejected: it moves the load by up to half an element, so the answer changes with the mesh.
4. Probes as an option of the solve request, outside the setup. Rejected: every route and tool that carries a setup (the check, the solve, the layup design, the repair, the outside model's tools) would need a second field; the points read are part of the question the engineer states.

**Decision.** Option 1. The check refuses a point force or a probe whose keys or numbers are not one (an id other than `P1`, `P2`, ..., an id twice, a point not three numbers). It names as a problem a wall the map does not hold, a zero force, and a point of a flat wall drawn at its mid-surface lying off the wall's plane by more than half its layup's thickness (the most a point on the laminate's face is off its mid-surface) and a micrometre, as a drawing's point is typed. Whether the point lies inside the wall's outline, and on a curved wall at all, the map cannot say: the solve judges it on the mesh (ADR-0169 amendment 2).

**Evidence.** `cd fea && uv run pytest -q tests/test_part_setup.py`: 103 passed, 1 skipped (2026-12-04). The stiffened skin with a point force on its web and probes on the skin's corner (0.73 mm off its plane, the layup 1.463 mm thick) and on the web is ready; a point 3 mm and a probe 2 mm off the skin's plane, a wall the map does not hold and a zero point force are each named where they are; seven malformed point forces and probes are refused in the sentences the tests hold.


## Amendment 2, 2026-12-04 (a ply material stated by its constants, and a ply with no strengths stops nothing)

**Context.** An engineer often has a ply material the library does not hold: a supplier's prepreg, or a test article's own tape, given by its elastic constants (E11, E22, G12, nu12) and sometimes no strengths at all. A setup's plies could name only a library material, and a ply whose material stated no strengths was a problem that stopped the solve, so a question of stiffness alone (how far does it deflect, how much does it twist) could not be answered without inventing strengths.

**Options.**
1. Add the engineer's material to the library. Rejected: the library holds cited public data with its rights (ADR-0018, ADR-0020); a customer's material is the customer's, held in their setup.
2. A list of the setup's own `materials`, `{"id": "M1", "name", "E1_MPa", "E2_MPa", "G12_MPa", "nu12", "strengths_MPa"?: {F1t, F1c, F2t, F2c, F6}, "density_kg_m3"?, "source"?}`, named by a ply's `material` by its id. Chosen: the values are the engineer's, in the units an engineer types (MPa), and the engine makes the ply as it makes the library's (`own_material`, the same `Lamina` and `LibraryMaterial`).
3. Guess strengths for a material that states none. Rejected: a number the engineer did not give, against the rule that nothing is defaulted but the criterion.

**Decision.** Option 2. The check refuses a material that is not one (an id other than `M1`, `M2`, ..., given twice, a key it lacks, strengths that are not all five). It names as a problem of the material a modulus or a strength not above zero, a density not above zero, and nu12 past what E1 and E2 allow (nu12 squared below E1 / E2), and as a problem of the ply a material id the setup does not state, or a dataset named with it. A region whose plies' material states no strengths, the setup's own or the library's, is no longer a problem: a note says its walls get displacements and no strength ratio (ADR-0169 amendment 4). The out-of-plane constants follow the solve's rule, as for a library material.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_setup.py`: 114 passed, 1 skipped (2026-12-04). IM7/8552's constants typed as M1 give the stiffened skin's regions the library material's thickness and in-plane constants to 1e-12, and its mass once the density is typed; without strengths the setup is ready with a note per region; five materials whose constants make no ply and two plies naming one wrongly are each named where they are.

## Amendment 3, 2026-12-07 (a material of the setup's own may state G13 and G23)

**Context.** A material of the setup's own (amendment 2) gave E1, E2, G12 and nu12; through the thickness the solve took the rule the wing uses (ADR-0090): G13 = G12 and G23 = E2 / 3. A shell's transverse shear stiffness rests on G13 and G23, and on a thick wall the deflection rests on it: an engineer who has measured G23 could not state it, and a plate of a published problem whose ply has G23 = 0.2 E2 was solved with E2 / 3 instead. Found while running a thick simply supported cross-ply plate through the part flow.

**Options.**
1. Optional `G13_MPa` and `G23_MPa` on a material of the setup's own, each one stated replacing the rule's value and each one left out keeping it. Chosen: the engineer states what they have, nothing is guessed, and a setup without them solves as before.
2. Both or neither. Rejected: a datasheet often gives G13 (equal to G12 for a transversely isotropic ply) and no G23, or the reverse; a missing one has a rule already.
3. Also E3, nu13 and nu23. Rejected for now: a shell takes none of them (our shell's laminate is A, B, D and H; CalculiX's composite shell uses them only in the brick it expands the shell into), so the answer would not change with them.

**Decision.** Option 1. The check takes `G13_MPa` and `G23_MPa` and names one not above zero as a problem of the material, as it names E1, E2 and G12. The solve takes each ply's pair from `part_solve.out_of_plane`: our shell's transverse shear stiffness from the plies' equilibrium, the CalculiX deck's engineering constants, and the Abaqus (`*Elastic, type=LAMINA`) and Ansys (`GXZ`, `GYZ`) files all use it. The part page lists them with the material's constants when stated. The part planner (ADR-0171 amendment 4) copies G13 and G23 with their labels when the sentence writes them, and its line names the out-of-plane rule only for what the sentence leaves out; the part agent's bank has one more question.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_shear_moduli.py` (2026-12-07): a [0/90/90/0] plate 20 mm square and 2 mm thick, of a ply with E1 = 25 E2, G12 = G13 = 0.5 E2, G23 = 0.2 E2 and nu12 = 0.25, simply supported on its four edges under a double half-sine pressure, deflects on our shell as the one-term Navier solution of first-order shear deformation theory with the plies' H to 0.45 % on 400 elements (0.11 % on 1,600); with G23 left to the rule it deflects 0.870 times as much. The deck and both files carry the stated values. `cd api && uv run pytest -q tests/test_part_planner.py -k transverse_shear`: the planner's copy and line.
