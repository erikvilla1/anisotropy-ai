# ADR-0175: A repair on any wall of a part is cut from that wall's own layup along the largest principal running load within its reach, clear of the wall's edges and joints, and worked by hand from one solve without it

- Status: Proposed. The repair file keeps a push below zero, amendment 1.
- Date: 2026-12-04
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes"; the build order's slice 6, repair on any region) | Drafted by: Claude Code
- Related: [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md) and [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md) (the engine's repair and its lap), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md) (the repair page the answer opens), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) (the words a repair's answer may use), [ADR-0004](ADR-0004-sign-and-stacking-conventions.md) (angles and stacking), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (the solve), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (the job and its ceiling), [ADR-0173](ADR-0173-a-parts-layup-is-designed-region-by-region-from-the-resultants-its-walls-carry-the-lightest-stack-of-a-rule-abiding-family-that-reaches-the-stated-strength-ratio-solved-again-until-it-settles-and-verified-by-the-last-solve.md) (the resultants and the first solve this copies); ADR-0176 (slice 6b, the job and the planner) and ADR-0172 amendment 3 (slice 6c, the page), drafted beside this one; `fea/src/anisotropy_fea/part_repair.py`, `fea/tests/test_part_repair.py`, `fea/docs/theory.md` Section 17
- Area: fea, engine
- Index: A repair on any wall of a part is the engine's stepped patch repair cut from that wall's own layup: the part solved once as it is set up, the site the nearest point of the wall's mid-surface (within the larger of 5 mm and one element) or its lowest strength ratio, the load the largest principal in-plane running load within the repair's reach, the stack turned into that load's axes from the side cut from, the repair refused unless it lies clear of the wall's edges, holes and joints, and worked by hand by the engine's elastic stepped lap at the load's size, the file it hands the repair page keeping a push below zero (amendment 1); `python -m anisotropy_fea.part_repair`, `anisotropy.part-repair.v1` (proposed; slice 6a of the general part agent)

## Context

- The general part agent is built in slices (the founder's build order, 2026-12-03): a STEP file read into a part map (ADR-0167), a setup checked against it (ADR-0168), the part's surfaces solved in CalculiX as composite S8R shells (ADR-0169) as a job through the queue (ADR-0170), and a layup designed from the walls' resultants (ADR-0173, ADR-0174). Slice 6 is a repair on any region. It is built in three parts at once: 6a, this record, the method in the fea package; 6b the job and the planner (ADR-0176); 6c the part page (ADR-0172 amendment 3). The three work from one contract; its request and result are below.
- The engine has a stepped patch repair (ADR-0131): one description of a few numbers, a parent laminate of one ply material and thickness, flush in a stepped cut or an external patch bonded on top over a hole, its steps, cover, patch, adhesive and panel, read from a repair file (`anisotropy_engine.repair.repair_file`, the repair page's own) and worked by hand as a shear-lag stepped lap whose answer is the elastic limit load (ADR-0130). The repair page (ADR-0135) opens such a file and solves, sweeps and follows it. The engine's repair lists its laminate from the lowest ply up, cuts its top plies or bonds its patch on top, and takes its angles from x, the load's direction, positive about its upward normal (`repair/description.py`, ADR-0004).
- The part's solve reads every ply's stress on both its faces under each of an element's four in-plane points; `part_design.resultants` gives N and M there in the element's own axes, x along its 0 degree direction and angles positive about the normal out of side A (ADR-0173). A setup lists a region's plies from side A to side B (ADR-0169).
- A repair's answer gives no strength. Every answer holds "Not the repair's strength: the adhesive yields before it fails." and never "carries", "passes", "fails", a margin or a ratio of the two loads; the shorthand is "elastic limit load", never "limit load" alone (ADR-0136).
- A hosted job is stopped after 12 minutes; a part's solve is held to 30,000 elements of 8 plies, fewer for thicker laminates (ADR-0170), and CalculiX is stopped at 600 s (`part_solve.SOLVER_TIMEOUT_S`).

## Options considered

How the repair gets its load:

1. **Solve the part once as it is set up, and work the repair by hand at the load its wall has there (chosen).** One solve, the job's time a solve's. The repair is the engine's own, so the repair page opens the same repair with the wall's load as its stated load and solves, sweeps and follows it with its own tools. The repair's own stiffness does not draw load to the site or shed it; the answer says the part was solved without it.
2. **Solve the part again with the repair modelled** (the cut and the patch's plies as a local layup drawn round the site, or a submodel of the site). Rejected: the part map has no region round a site, so one would have to be cut into the mesh and checked; a second solve doubles the time inside the queue's 12 minutes; and the detailed answer for a repair is the repair page's slice (theory Section 11), which the answer opens.

Where the load is taken:

3. **The largest principal running load, in size, over the wall's points within the repair's reach of the site (chosen).** The engine's lap takes one running load; any point under the repair may be where its steps meet the largest, so a load rising toward an edge, a hole or a joint under the repair is kept.
4. **The load at the site's one point only.** Rejected: a repair covers up to twice its reach (100 mm across on the wing's example), and a load rising within it toward a spar or a clamp is missed; the value also depends on the element the site falls in.
5. **The load's mean over the reach.** Rejected: it averages away the peak beside an edge, a hole or a joint under the repair, and the engine's elastic limit load is reached first where the load is largest.

The load's direction:

6. **The principal direction of that load, the wall's stack turned into it (chosen).** The engine's lap takes its load along x; along the principal direction the running load is the largest there is at that point and the shear across it is zero.
7. **N_x along the wall's 0 degree direction, the stack as it is.** Rejected: on a wall whose principal load lies off its 0 degree direction it misses the largest running load and drops N_xy. On the test strip, whose fibres lie 30 degrees off its length, N_x along the 0 degree direction is cos² 30° = 3/4 of the running load, and N_xy, 0.43 of it, would be lost.

What the repair's laminate is:

8. **The engine's flat repair, the wall taken flat at the site (chosen).** The engine's repair, its lap and the repair page's slice are all flat; the answer says the wall is taken flat there.
9. **A 3D or 2D repair model of the curved wall** (the repair's slice drawn on the wall's own curvature, or the cut and the patch as solids in the part). Rejected for this slice: it needs a new mesh, a new validation and a new answer the repair page cannot open; the curvature of a wall at a repair's size is stated as left out (theory Section 17.7).

Whether it lies on its wall:

10. **Refuse a repair closer to the wall's edge, a hole's edge or a joint than its reach, the edges and holes measured on the file's own curves and the joints on the mesh, by straight-line distance (chosen).** The engine's repair is one flat laminate, so a repair across a joint is not one this check makes; the refusal names the line and the wall it meets, its distance and the reach.
11. **Measure the boundary on the mesh alone.** Rejected: a hole's edge meshed in straight sides lies inside the drawn circle, so the distance to it is overstated by the sides' sagitta. On the curves, the skin panel's 10 mm hole is found exactly 15 mm from a site 20 mm from its centre (Why). Joints stay on the mesh: the mesh is conforming along every seam (ADR-0169), so a node another wall holds is on a joint.
12. **The distance along the wall.** Rejected: it needs a path on the mesh, and a straight line is never longer, so a repair that does not fit is never let through.
13. **A warning, not a refusal, for a repair across a joint.** Rejected: the answer would work a flat repair where the wall is not one laminate.

A compressive load:

14. **Worked at its size, said to be compressive, buckling at the repair not checked (chosen).** The engine's lap is linear and its elastic limit load is the size of the load times the shear strength over the largest shear (`step_lap.elastic_limit_load`), the same for either sign. The repair page compares the stated load with its sign (`lib/repair.ts`, `const elastic = load < first.load`), so a negative stated load would read as elastic at any size: the file states the load's size.
15. **The signed load in the file.** Rejected for the reason in 14.
16. **Refuse a compressive load.** Rejected: an upper skin under lift is in compression, and the lap's adhesive shear answers it; what is not checked, the wall's buckling at the repair, is said.

How far a written point may be from the wall:

17. **The larger of 5 mm and one element (chosen).** A point read off either face of the wall is half a laminate from its mid-surface; a curved wall meshed in straight-sided elements lies off its drawn surface by up to a sagitta of an element; a point on another wall is refused with its distance and the nearest point.
18. **A fixed tolerance, or half the wall's thickness.** Rejected: the first refuses points on a coarsely meshed curved wall, the second a point measured off a drawing to the nearest millimetre.

## Decision

A repair on a part's wall is made in six steps, as theory Section 17 writes them:

1. The part is checked, meshed and solved as it is set up, once, as a layup design's first round (`part_design`, ADR-0173): a ceiling of 30,000 elements of 8 plies lowered for thicker laminates and the size made larger for it (`part_solve.size_within_ceiling`), sized for the setup's own plies; CalculiX's own 600 s is the job's budget.
2. The site is the nearest point of the wall's meshed mid-surface to the point written, refused when farther than the larger of 5 mm and one element, or the place of the wall's lowest strength ratio in the solve, taken to the mid-surface.
3. The repair's reach is the engine's (`Repair.cover_radius_m`); a strip patch, a band across the panel, reaches to its corners, the square root of the radius squared plus half the panel squared. The nearest of the wall's edges and holes (on the file's curves) and its joints (on the mesh) must be at least the reach from the site, or the repair is refused naming the line.
4. The load is the largest principal in-plane running load in size, signed, of the wall's points within the reach, with its direction from the wall's 0 degree direction in (-90, 90] degrees.
5. The wall's stack is turned into the load's axes: cut from side A, the setup's list reversed and each angle wrap(a - theta); cut from side B, the setup's order and wrap(theta - a). A cover's or patch's angles, written in the wall's axes, turn the same way. The contract's rule, checked against the engine's laminate theory (Why); unchanged.
6. The repair file is the engine's, the repair page's own, in mm-MPa, with the load's size as its stated load and a title and source that name no file; the engine reads it back and works it by hand (`repair_report`). The adhesive stays elastic when the load's size is below the elastic limit load.

### The contract (for slices 6b and 6c)

The request is the contract's, read by `read_repair(repair, setup, part_map)` without meshing (the API reads it before it starts a job):

| Key | Meaning |
| --- | --- |
| `wall` | a wall of the part map, in a region of one library material and one ply thickness |
| `at` | `{"point_mm": [x, y, z]}` in the part's own frame, or `{"lowest_strength_ratio": true}` |
| `damage_diameter_mm`, `step_length_mm` | more than 0 |
| `steps`, `plies_per_step` | whole numbers, 1 or more; `plies_per_step` is 1 when not stated |
| `kind`, `cut_from` | `flush` or `external`; `side_a` or `side_b` |
| `cover` | flush only, optional: `{angles_degrees, overlap_mm}` in the wall's own axes, lowest first |
| `patch` | external only, required there: `{angles_degrees, overlap_mm, shape}`, `shape` `round` or `strip` |
| `adhesive` | `shear_modulus_MPa`, `thickness_mm`, `shear_strength_MPa`; optional `poisson`, `peel_strength_MPa` |

An optional key given as null is not stated. Each refusal is a `PartRepairRefused`, a `part_solve.PartSolveRefused`, in a plain sentence that names no file.

The result, `anisotropy.part-repair.v1`, written to `part-repair.json`:

| Key | Meaning |
| --- | --- |
| `schema`, `state` | `anisotropy.part-repair.v1`, `checked` |
| `says` | "The adhesive stays elastic at the lower skin's load at the repair: 26.17 N/mm of tension there, and its elastic limit load is 228.8 N/mm." (or "is past its elastic limit") |
| `elastic` | the load's size below the elastic limit load |
| `wall` | `{id, name, region}` |
| `site` | `asked_mm` (null at the lowest ratio), `lowest_strength_ratio`, `strength_ratio` (the ratio there, or null), `at_mm`, `off_by_mm` (null at the lowest ratio), `within_mm` (the tolerance), `edge_mm` (the nearest line's distance), `edge` |
| `site.edge` | `{is, edge, meets, names, at_mm}`: `is` `edge`, `hole` or `joint`; `edge` the map's edge or hole id, null for a joint; the walls it meets and their names; its point nearest the site |
| `load` | `running_N_per_mm` (signed), `sense`, `direction_degrees`, `at_mm`, `across_N_per_mm`, `N_N_per_mm`, `M_N`, `points`, `reach_mm` |
| `repair` | `kind`, `cut_from`, `damage_diameter_mm`, `steps`, `step_length_mm`, `plies_per_step`, `patch_shape`, `width_mm` (twice the engine's cover radius), `reach_mm`, `panel_mm`, `wall_stack_degrees` (from side A), `stack_in_load_axes_degrees`, `patch_in_load_axes_degrees`, `cover_in_load_axes_degrees` (the engine's, read back) |
| `repair_file` | the engine's repair file, `applied.load` the load's size |
| `hand` | `largest_shear_MPa`, `at` (in words, as "the inner end of the ledge of step 2"), `elastic_limit_load_N_per_mm`, `report` (`repair_report`'s, as `/v1/repairs/analyze` has it) |
| `basis` | what was done and not done, in sentences; with a compressive load, that it is compressive and buckling is not checked |
| `not_the_strength` | "Not the repair's strength: the adhesive yields before it fails." |
| `setup`, `setup_check`, `part_result`, `seconds` | the setup solved, the setup's check, the solve's `anisotropy.part-result.v1`, the time from the check to the answer |

The job: `python -m anisotropy_fea.part_repair request.json --out DIR --result outcome.json --progress progress.json [--most N]`, the request `{step, part_map, setup, repair, element_size_mm?}` with the STEP file beside it; stages `check`, `mesh`, `solve`, `site`, `repair`; `outputs.part_repair`; the outcome's summary `{state, elastic, elements, element_size_mm, seconds}`. A repair that does not fit is refused after the solve, at the stage `site`.

## As built (2026-12-04)

- `fea/src/anisotropy_fea/part_repair.py`: `read_repair` (returning `RepairAsked`, with `.said()` for the planner), `panel_side_mm`, `repair_reach_mm`, `point_tolerance_mm`, `closest_on_triangles`, `site_on_wall`, `lowest_ratio_site`, `nearest_map_edge`, `nearest_line`, `principal_loads`, `load_at_site`, `wrap`, `turned`, `stack_in_load_axes`, `repair_file`, `repair_part`, and the job (`read_request`, `main`, `STAGES`, `MOST_ELEMENTS`, `OUTPUT_KEY`, `REPORT`). It reuses `part_design.resultants` and `_write` and `part_solve`'s check, mesh, ceiling and `solve(..., model=)`; neither changed.
- `fea/docs/theory.md` Section 17 (17.1 to 17.7) with its code markers, a check and a line under "Not modeled yet"; `part_repair` is in the markers' modules and the manual's (`fea/tests/test_theory_markers.py`, `docs/manual/build.py`). Its heading names `part_repair.py`, so its sections are of the subject "part" (ADR-0102 amendment 7); `api/tests/test_theory.py` counts them (23 sections, of Sections 15 to 17).
- **Different from the contract.** `says` names the load's sense ("26.17 N/mm of tension there"). `site.edge` is `{is, edge, meets, names, at_mm}` where the contract had `{edge, meets}`: a hole's edge and a joint are lines too, and a joint has no map id. Beyond the contract: `site.strength_ratio`, `site.within_mm`, `repair.patch_shape`, `repair.reach_mm` and `repair.panel_mm`. `plies_per_step` may be left out (1). There is no `--budget`: one solve, held by CalculiX's own 600 s. The contract's "sized for the thickest stack" is the setup's own thickest laminate: a repair solves only the setup's layups, so the ceiling is lowered for them (`part_solve.most_elements_for`), as a design's first round is.
- **Beyond the contract.** Joints: a repair must also lie clear of every line where another wall joins its wall inside it, found on the mesh, and of its holes' edges, found on the file's curves; the nearest of these and of its edges is named in the answer and in a refusal.

## Why (evidence)

Tests, 2026-12-04, in this development container (4 processors, 15 GiB; CalculiX 2.21, Gmsh 4.15.2):

- `cd fea && uv run --extra mesh pytest -q tests/test_part_repair.py tests/test_part_design.py tests/test_part_solve.py tests/test_part_setup.py tests/test_part_job.py tests/test_theory_markers.py tests/test_coupon_document.py`: 271 passed, 2 skipped in 200.46 s (the two skips are `test_coupon_document.py`'s: Tectonic is not installed, and no coupon model on this machine).
- `fea/tests/test_part_repair.py` has 56 tests. The angle convention is held to the engine itself, never to this module:
  - An unsymmetric, unbalanced [0/30/-60/90/45] wall under N = [120, -40, 70] N/mm and M = [40, -15, 20] N in its own axes, its principal load 20.6 degrees off its 0 degree direction, and the repair's laminate (`stack_in_load_axes`) under the same loads written in the load's axes (`stress_transformation`; seen from side B, N_xy, M_x and M_y change sign) give every ply face the same sigma1 and sigma2 by the engine's laminate theory to 1e-9, tau12 the same cut from side A and of the other sign cut from side B, and the engine's first-ply failure ratio the same to 1e-9, cut from either side.
  - The other side's turn misses the largest ply stress by 15.35 % of it, and the other order by 173 %, cut from either side; a turned ply lies along the same fibre in space for ten angles at seven load directions; the engine's flush repair of 3 steps on that wall removes [0/30/-60] cut from side A and [45/90/-60] from side B, turned, and an external patch comes back turned as the wall.
  - Broken on purpose and put back (2026-12-04): with side B turned as side A (`sign = 1.0`), 5 tests fail; with side A's list not reversed, 2 fail (the laminate check and the plies cut).
  - The principal loads of 200 random rows are the eigenvalues of [[N_x, N_xy], [N_xy, N_y]] to 1e-12, the larger in size first, and `stress_transformation` of the direction gives [N1, N2, 0]; the engine's lap gives the same elastic limit load for a load of either sign and shear of the other sign.
  - A strip 300 by 60 mm, [45/-45/0/90]s IM7/8552, clamped at one end and pulled by 1,200 N at the other, its 0 degree direction 30 degrees off its length, on 5 mm elements (720): the repair at its middle (10 mm damage, 3 steps of 5 mm, reach 15 mm, 112 points within it) takes 20.0257 N/mm against the bar's F/b of 20 N/mm (0.13 %) at -30.0003 degrees, 9.6e-05 N/mm across, and its elastic limit load, 174.742 N/mm, is the engine's lap of the repair a hand cuts (the stack reversed and turned by +30 degrees), 174.743 N/mm; the answer's `hand.report` is `repair_report` of its own `repair_file` read back. Pushed by 1,200 N, the load is -20.0257 N/mm, said compressive, the file states 20.0257 and the elastic limit load is the pull's.
  - The library's stiffened skin: a repair reaching 25 mm from a point 20 mm from the web's joint is refused, "The repair does not fit on wall W1 there: the line where wall W2 joins it is 20 mm from the site at (100, 30, 0) mm, and the repair reaches 25 mm from its middle. …"; one reaching 15 mm from (100, 80) fits, its nearest line the skin's edge E3 at 20 mm. The library's skin panel: refused 15 mm from its hole H1 (the edge of its 10 mm hole, from a site 20 mm from its centre, on the file's curve), 12 mm from its edge E1, and a point 9 mm off the wall, beyond the 5 mm tolerance, with its distance and the nearest point.
  - A [0/90/90/0] plate 200 by 200 mm pinned on its four edges under 10 kPa is weakest at (98.2, 98.2) mm on 10 mm elements, and the repair is put on its mid-surface under that point with the solve's own ratio; a [45/-45]s plate and a [45/-45/0/90]s clamped one are weakest at a corner or an edge, so the test plate is the cross-ply. The strip pulled is weakest beside its clamp, and a repair there is refused naming its edge E4.
  - 30 requests that are not a repair, and a wall of two materials, of two thicknesses or in no region, are refused in plain sentences; the job's command writes `part-repair.json`, its five stages and its outcome, and a repair that does not fit is `refused` after the stage `site`.
  - The example wing at 30 mm elements: the example repair fits, its nearest line the joint with a spar, in tension within 10 degrees of its 0 degree direction; at x = 130 mm it is refused naming the front spar.
- `cd api && uv run pytest -q tests/test_theory.py`: 14 passed in 0.80 s; Section 17's eight sections are of the subject "part".
- `uvx ruff@0.17.5 check .`: all checks passed.

The product's example wing (`product_wing`, its page's default setup in `tests/fixtures/part-page/product-wing.json`: the skins W1 to W4 in region R1, [45/-45/0/90]s IM7/8552 0.18288 mm, the ribs W5 to W9 in R2, the root clamped and the pressure on the lower skin W2 pushing on side A), the job's command with no element size, the hosted ceiling of 30,000 elements: 8.5 mm, 28,464 elements, 84,053 nodes. The repair: on the lower skin at (200, 250, -10) mm, a 25 mm hole, flush, 4 steps of 12.5 mm, 1 ply a step, cut from side A, an adhesive of shear modulus 1000 MPa, 0.1 mm thick, shear strength 30 MPa, no cover: reach 50 mm, panel 200 mm. The time is the command's, start to end, in this container.

| Run | Pressure | Answer | Load at the repair | Elastic limit load | Mesh | Solve | Site | Total |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| a | 0.5 kPa | stays elastic | 26.1747 N/mm, tension, at -0.310885 degrees | 228.845 N/mm | 12.9 s | 155.0 s | 2.7 s | 171.1 s |
| b | 8 kPa | is past its elastic limit | 418.796 N/mm, tension, at -0.310884 degrees | 228.845 N/mm | 14.6 s | 155.6 s | 3.0 s | 173.7 s |
| c | 0.5 kPa, at (130, 250, -10) mm | refused: the front spar's joint 17.62 mm from the site, the reach 50 mm | | | 13.5 s | 151.4 s | 0.1 s | 165.6 s |

- The point (200, 250, -10) mm is 2.54286 mm from the lower skin's mid-surface, within the 8.5 mm tolerance: the site is (200.113834, 250.000015, -12.540308) mm, the mid-surface there at z = -12.54 mm. Its nearest line is the front spar's joint (W3), 87.656 mm away at (112.5, 250, -15.257) mm.
- The load at the repair lies at (163.98, 218.43, -13.96) mm, the largest of 465 points within 50 mm: N = [26.174, 0.149028, -0.141216] N/mm, 0.148262 N/mm across, M = [-0.0830211, -0.283056, -0.128388] N. At 8 kPa every load is 16 times the 0.5 kPa one (418.796 against 16 x 26.1747 = 418.795 N/mm): the solve is linear.
- The stack in the load's axes is [45.310885/-44.689115/0.310885/-89.689115]s; the engine's lap puts the largest shear, 3.43132 MPa at 0.5 kPa and 54.9013 MPa at 8 kPa, at the inner end of the ledge of step 2.
- Run c's site is (130.1, 250, -15) mm, accepted within the tolerance; the repair is refused after the solve, at the stage `site`, in the sentence "The repair does not fit on the lower skin (W2) there: the line where the front spar (W3) joins it is 17.62 mm from the site at (130.1, 250, -15) mm, and the repair reaches 50 mm from its middle. …".
- An earlier run of a, on an earlier draft of the module, gave the same answer, site, load, repair and file in 148.4 s.
- The hosted solver's time is UNVERIFIED: no repair has run on the hosted tier. A repair is one solve, and the wing's took 151 to 156 s here, as a design's first round (ADR-0173).

## Consequences

- Slice 6b starts `python -m anisotropy_fea.part_repair` as it starts `part_design`, reads `outputs.part_repair` and calls `read_repair` before it starts a job; 6c shows the answer and opens `repair_file` in the repair page, whose stated load is the load's size.
- A repair costs one solve of the part: the wing's repair at the hosted ceiling took 166 to 174 s here, the solve 151 to 156 s of it (Why).
- A repair's answer is the hand calculation at the largest load under it. The repair page's slice, sweeps and followed bond are a click away; nothing here solves them.
- A repair whose stiffness differs much from the wall's, or that lies where the load changes quickly, may see a load the one solve without it does not show; the basis says the part was solved without the repair.
- Only a wall of one ply material and thickness can be repaired, and the patch is of the wall's own material.

## How we will know it was wrong

- The repair page's solved slice of a repair opened from a part disagrees with this answer's hand calculation by more than it does for the same repair written by hand on that page: the load or the stack handed over is wrong.
- A repair the check lets through crosses a joint or an edge when drawn on the part (an engineer reports it, or a test of a curved part shows it).
- A part solved again with a repair modelled (option 2), on a public test part, gives the wall a load under the repair more than a tenth above this answer's.

## Amendment 1 (2026-12-26): a repair cut from a pushed wall keeps its push

**Context.** Decision 14 stated the load's size in the repair file, since the repair page then compared a stated load with its sign and would have read a push as elastic at any size. The page now holds a push to the limit by its size (ADR-0141 amendment 11), and it refuses to follow a push to the repair's end, since those runs raise a pull alone. A repair cut from a pushed wall reached it as a pull, so the page followed it and gave the load a pull carries: plies can crush, and the panel can buckle, well below that.

**Options considered.**

1. Keep the size and add a second field that says the load is a push. Rejected: every reader of a repair file would have to know the field, and the file already says tension is positive.
2. State the load with its sign (chosen).

**Decision.** `applied.load` of the `repair_file` is the load at the repair with its sign, a push below zero. The hand calculation, its elastic limit load and the answer's sentences are unchanged. The site gives a repair cut before this change its push back when it reads it, from the answer's `load.sense`.

**Evidence.** A strip pushed and pulled by the same force: the same elastic limit load, and only the pushed one's file is refused by the runs that follow the plies and the bond (`fea/tests/test_part_repair.py`). A stored answer read by the page: `tests/part-repair.test.ts`.
