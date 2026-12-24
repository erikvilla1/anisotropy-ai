# ADR-0198: A probe reads the laminate through its thickness: every ply's stress on both faces, its strength ratio, the lowest, and the force and moment resultants

- Status: Proposed; slice F8a of the FEA agent (results as an analyst reads them)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in a commercial pre- and post-processor; order after F4: F8 results) | Drafted by: Claude Code
- Related: ADR-0168 amendment 1 (probes in the setup), ADR-0169 (the part solve and its ply faces), ADR-0182 (our own shell), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the FEA agent)
- Area: fea

## Context

- A part's result gave the largest displacement, each wall's lowest strength ratio and where it lies, the reactions, and at each probe only its displacement. An analyst asks more of a point: the stress in each ply there, which ply is nearest failing, and the force and moment the laminate carries (Abaqus's section points, SF and SM; Ansys's layered results through the thickness). The agent could not answer "what is the stress in ply 3 at this point?" except by the wall's single lowest value.
- Both shells already compute every ply's stress on both its faces under the four in-plane points of every element (`Points`), in the ply's fibre axes, counted from side A.

## Options considered

- The value at the nearest in-plane point. Rejected: it moves by up to half an element as the probe moves inside one, and a probe at an element's middle would pick one of four points arbitrarily.
- The value averaged at the nodes from the elements round them (Abaqus's averaged contour). Rejected for now: averaging across a ply-drop or a wall join blends two laminates; a value from one element is what the solver computed.
- The bilinear field through the element's four in-plane points, evaluated at the probe's place: it is the value at a point where the probe stands on one, exact on any field that varies linearly across the element, and it is how both programs take an element's value to a place inside it.

## Decision

- `part_solve.probe_reading` takes the probe's element and place (`Placed`, xi and eta) and the solve's ply faces. For every ply and face it weights the four points' stresses by (1 + s xi sqrt 3)(1 + t eta sqrt 3) / 4, s and t the points' signs (xi counted first, at +-1/sqrt 3 on both shells). The strength ratio and mode are the setup's criterion on the stress so found (`failure.scaled_strength_ratios`), never a blend of the points' ratios.
- Each probe in the result gains `plies` (each ply from side A: its number, angle, material, and its face toward side A and toward side B, each with its height from the mid-surface, `stress_MPa` [sigma1, sigma2, tau12] and `strength_ratio` with `mode`), `lowest_strength_ratio` with `lowest_at` (ply and face), `resultants` (`N_N_per_mm` and `M_N_mm_per_mm` in the wall's 0 and 90 degree directions, from the faces by laminate theory's integrals, the same as `part_design.resultants`) and `read_from`, which says how it was taken. The displacement and the rest are unchanged.
- Both shells answer it (CalculiX's S8R and its in-plane deck; our MITC4 shell).
- The MCP door's setup words: probes are added "when the engineer asks how far points move or what the stress is at a point", and solve_part says each probe reads every ply's stress through the thickness. The page's planner and the part page do not change (customer-visible; the founder's call).
- The FEA exam gains one question on a solved run: the panel with a probe at its middle, "what's the stress in each ply at the middle of the panel, and which ply is closest to failing there?" Its answers are the API's real solve (`tests/fixtures/part-page/part-probe-*.json` of the setup in `skin-panel-probed.json`, written by api/tests/test_part_designs_api.py); the MCP stand-in solves that setup into them.

## Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_part_probes.py`: 6 passed (2026-12-08).
  - A 200 by 20 mm [0/90/0/90]s strip of IM7/8552 clamped at one end under 1 N on its tip: a probe inside an element at x = 102.5 mm, off its points, reads Mx = F (L - x) / b = 4.875 N mm/mm on both shells (to 1e-6), My zero and Mxy under 0.02 % of it, and every ply face's stress within 0.01 % of laminate theory's under that moment (19.39 MPa along the fibres on side A's face). Its sign is the bending's, and its lowest ratio is the engine's lowest through the laminate (79.1, the 90 degree ply under side A's).
  - The same strip pinned and pulled by 1 kN on its end reads Nx = F / b = 50 N/mm on both shells (to 1e-6), and every ply's stress laminate theory's.
  - The library's skin panel pulled 2 kN, read by 41 probes across its middle: Nx dips to 17.6 N/mm behind its holes and rises to 26.8 at its free edges; summed across the width, 2000 N within 1 %.
  - A made-up field, bilinear on every face, is met exactly at a point, at a corner and inside, and the ratio there is the criterion's on that stress.
- `cd api && uv run pytest -q tests/test_part_designs_api.py -k probe` (the panel solved through the API with its probe), the fea part tests, `cd mcp-server && uv run pytest -q` and the TS tests: all passed.

## Consequences

- The agent can answer a question about any point and any ply from the run itself, and name the ply nearest failing there; the force and moment per width let it explain how the laminate carries the load (a pull, a bend).
- A probe on a hole's edge reads the element beside it, not the edge value the wall's lowest uses (ADR-0169 amendment 5): the hole's peak stays the wall's own answer.

## How we will know it was wrong

- A team's file's probe value that differs from Abaqus's or Ansys's at the same point by more than the two programs' own averaging: the element value would need the averaged one beside it.
- A curved wall where the four points' fibre axes differ enough that blending their stresses in fibre axes departs from blending them in global axes.

## Amendment 1 (2026-12-08): a path, a value along a straight line on a wall

- Status: Proposed; slice F8b of the FEA agent
- Context: an analyst reads how a value varies along a line (the pull across a section, the moment along a beam, the stress up to a hole) with a path plot. A probe gives one point; asking for twenty probes by hand is not how an engineer asks.
- Decision:
  - A setup may state `paths` (at most 20): `{"id": "A1", "wall": "W1", "from_mm": [x, y, z], "to_mm": [x, y, z], "points"?: 2 to 201, 21 without it, "name"?}`. The check refuses a path whose ends are one point or whose points are out of range, and one whose ends are off its wall's plane, as a probe's point.
  - The solve places each point, evenly spaced from start to end, on the wall's mesh as a probe is (`part_solve.path_places`). A point farther from every element than a probe may lie (in a hole, past an edge) is listed as off the wall, with nothing read; a path with no point on its wall is refused before the solve runs.
  - Each point on the wall reads, as a probe does (`probe_reading`), its displacement, the laminate's lowest strength ratio there with its ply and face, and the force and moment per width (`part_solve.path_reading`). The path's own lines give its length, its largest displacement and its lowest ratio, each with where along it, and how many points were off the wall. Both shells.
  - The MCP door's setup words name paths "only when the engineer asks how a value varies along a line"; solve_part names them. The page's planner and the part page do not change.
  - The panel run the exam answers from gains a path across the middle (`skin-panel-probed.json`), and the FEA exam a question on it.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_paths.py`: 4 passed (2026-12-08).
  - Along the cantilever strip under 1 N on its tip, 18 points from x = 20 to 190 mm: Mx = F (L - x) / b within 1 % and the deflection F x^2 (3L - x) / 6EI (EI = b / d11) within 2 % at every point, on both shells; the lowest ratio lies at the root's end.
  - Across the skin panel at x = 100 mm, 41 points: Nx summed over the width is the 2 kN pull within 1 %. Along its holes' line, the points inside the holes are off the wall and those clear of them on it.
  - The check refuses a path that starts where it ends, one with 500 points and one off its wall's plane; the solve refuses one that misses its wall.
- Consequences: the agent can show how a value varies, and where along a line it peaks, from one run. A path follows a straight line; a path along a curved edge or across walls is not yet possible.

## Amendment 2 (2026-12-08): each wall's places of low strength ratio, and how much of it is highly stressed

- Status: Proposed; slice F8c of the FEA agent
- Context: a wall's answer named only its single lowest ratio. An analyst reads a contour plot for more: the other places near failing (the other side of a hole, a second hole, a corner), and whether the peak is a small local spot or spread over the wall, which decides whether a mesh study, a local fix or a thicker laminate is the answer. A full field per element is a picture for the page (the founder's call) and too long for the agent to read; these few numbers are what it reads off the picture.
- Decision:
  - `part_solve.wall_hot_spots` adds to each wall's entry `hot_spots`: the wall's lowest (as before, a hole's edge included) and then the lowest of its elements' own lowest ratios (every ply face under the four in-plane points) that lie at least 3 element sizes from every place already named, up to 5, each with ratio, ply, angle, mode and place.
  - And `ratio_area`: the wall's area (each element's corners' quadrilateral), and the share of it whose elements' lowest ratio is below 1, 1.5, 2 and 3, and within 1.1, 1.5 and 2 times the wall's lowest.
  - Both shells. The MCP door's solve_part words name them. The page's planner and the part page do not change. The FEA exam gains a question on the solved panel's hot spots.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_hot_spots.py`: 3 passed (2026-12-08).
  - The skin panel at 2.8 mm: its places are its lowest at the 16 mm hole's edge (6.23), the hole's other side (6.92), both sides of the 10 mm hole (7.85 each) and a 0 degree ply in shear beside the big hole (20.2), each at least 8.4 mm from the others; under 0.03 % of the panel lies within 1.5 times its lowest, a local peak.
  - A strip pulled to a uniform stress whose ratio laminate theory puts at 1.75: on both shells nearly all of its area lies within 1.1 times its lowest, none below 1 or 1.5 and all of it below 2 and 3, within 10 % of the area.
- Consequences: the agent can say where else a wall is near failing and whether its peak is local or broad, from one run. Shares are of a wall's area, not of its volume: a peak in one ply counts the element's whole area.

## Amendment 3 (2026-12-08): each wall's largest ply stresses, the face at its lowest ratio, the load at first ply failure, and Tsai-Wu's f12*

- Status: Proposed; slice F8d of the FEA agent
- Context: the core questions an engineer asks of a composite result (the founder approved them for every agent, 2026-12-08) need four things the part-result did not give: each wall's largest stresses along and across the fibres and in shear (an envelope plot of S11, S22 and S12 in Abaqus or Ansys), the stresses at the critical point, the load at which the first ply fails, and Tsai-Wu, which was refused because a setup had no place for its interaction term.
- Decision:
  - `part_solve.wall_stresses` adds to each wall's entry `largest_stress`: `sigma1_tension`, `sigma1_compression`, `sigma2_tension`, `sigma2_compression` and `tau12` (the largest by size, its sign kept), each `{MPa, ply, angle_degrees, face, at_mm, at_hole_edge, value_known}` over every ply face the wall reads, the faces at holes' and free edges' corners included; a key is null where no face has a stress of that sign above a millionth of the wall's largest (the solve's rounding). The face is "toward side A" when it is the higher of its ply's two faces along the normal out of side A.
  - A face within 1.5 element sizes of a singular place (`singular_places`: a point force, an end of the held edges taken together with a symmetry plane's own ends none, a node of a joint at an angle; the standing's places) has `value_known` false and `why` names the place and what to read instead (FEA lesson 4).
  - And `lowest_face`: the face at the wall's lowest ratio, `{ply, angle_degrees, face, height_mm, stress_MPa: [s1, s2, t12], strength_ratio, mode, value_known}`.
  - The answer's `first_ply_failure` (`part_solve.first_ply_failure`): the part's lowest ratio R, its wall, ply, angle and mode, every load with its own setup value times R (`force_N`, `pressure_kPa`, `acceleration_m_s2`, `moment_N_mm`), every moving support's `moves_mm` times R, `value_known` (the governing face's) and a sentence. It is null without a ratio and for a frequencies or buckling answer: only a linear static answer scales with its loads.
  - A setup may state `f12_star`, strictly between -1 and 1, with `"criterion": "tsai-wu"` alone; Tsai-Wu without it is still refused, now saying where to state it. Every strength ratio of the part flow takes it (`scaled_strength_ratios`, `facet_strength_ratios`). The layup design still reads maximum stress or Tsai-Hill only.
  - CalculiX's shell, our shell and solid layers all give them. The MCP door's setup words name `f12_star` "as the engineer states it (ask for it when they do not)"; solve_part names the new readings. The page's planner and the part page do not change. The panel's probed run (`part-probe-*.json`) carries them, and the FEA exam gains a question on it.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_wall_stresses.py`: 8 passed (2026-12-08).
  - A [0/90/0/90]s strip pulled by 1 kN on its end, held along x and z and about y at x = 0 with y = 0 a symmetry plane, so nothing stops it narrowing: on both shells its largest sigma1 in tension (0 degree plies) and in compression (90 degree plies, pressed along their fibres by the 0s' narrowing) and its largest sigma2 in tension are laminate theory's under N = F / b to 1e-3; no ply is pressed across its fibres and nothing shears, and both keys are null. Its lowest face is a 90 degree ply's in transverse tension at laminate theory's ratio to 1e-3, and that face's sigma2 times R is F2t to 1e-4; first ply failure is the pull times R.
  - Tsai-Wu with f12* = -0.5 and 0.5 reads the engine's Tsai-Wu ratio of laminate theory's stresses to 1e-3 on both shells; the check refuses Tsai-Wu without f12*, an f12* of 1 or not a number, and an f12* with maximum stress.
  - The same strip clamped at x = 0: its largest sigma2 lies at an end of the clamped edge and its value is not known, naming support S1, and so is its lowest ratio and the load at first ply failure.
  - Every kind of load and a moving support scale by R; a frequencies or buckling answer has none (unit test).
  - The open-hole plate (CalculiX) and the skin panel (our shell): the 0 degree plies' largest pull is read at a hole's edge, above every point inside the elements.
- Consequences: the agent answers "what is the largest fibre stress", "what are the stresses where it fails first" and "at what load does the first ply fail" from one run, and Tsai-Wu is open to an engineer who states f12*. First ply failure is the onset of damage, not the part's strength; a part with a lowest ratio at a singular point gets a load that is the mesh's and is told so. When the held edges are read at the edge itself (the held-edge fix at the desk), those faces join the ones `wall_stresses` reads.

## Amendment 4 (2026-12-09): a probe reads the stresses at heights through the thickness, in the wall's directions, with the transverse shear

- Status: Proposed; the part planner's point reads (asked of the FEA agent thread after a plate exam marked a stress at a stated point and height "not offered")
- Context: an engineer asks for a stress at a point and a height through the laminate (a face, the mid-plane, a quarter of the thickness), in the plate's own x and y, and the transverse shear on the mid-plane. A probe read every ply's two faces in the fibre axes only, and the part planner offered it as "how far the point moves", so the planner's model marked these asks not offered.
- Decision:
  - A setup's probe may state `heights`, at most 20, each `{"of_thickness": s}` (s from -0.5, side B's face, to 0.5, side A's face) or `{"mm": z}` out of side A from the middle; the setup's check refuses one outside the laminate in words.
  - `part_solve.probe_reading` gives each face's `stress_wall_MPa` (sigma_x, sigma_y, tau_xy in the wall's 0 and 90 degree directions) beside its fibre-axis stress; on our shell each face's `transverse_shear_MPa` (tau_xz, tau_yz) from the element's shear forces by the plies' equilibrium in cylindrical bending (`mesh.shear_through_thickness`, the estimate Abaqus and Nastran print for a composite shell), with `transverse_shear_from` in words; and `at_heights`: per height asked, its words, its height in mm, the ply that holds it (both plies on an interface), their stresses in both axes, and the transverse shear there. CalculiX's shell and solid layers give the in-plane readings; solid layers keep their `interfaces`.
  - The part planner's probe step copies each height as the sentence writes it (`quantities`, what "height") and reads it by fixed patterns (`read_height`): the mid-plane, a face by its side or by up and down, a share of the thickness h ("z = +h/4"), or a length ("z = 0.5 mm"); an axis is the part's, and a flat wall's side A is found along it by its normal; a height along an axis the wall's thickness does not lie along, past half the thickness, or in words it cannot read is refused in words. A second probe step at the same point adds its heights.
  - The part page answers a question asking a stress (not the largest) from the heights read: each height's ply or plies, sigma_x, sigma_y and tau_xy, and tau_xz and tau_yz, with where they come from.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_probes.py`: 7 passed; `cd api && uv run pytest -q tests/test_part_planner.py tests/test_part_plan_questions.py`; `npx tsx --test tests/part-page.test.ts`: 28 passed (2026-12-09).
  - A [0/90/0/90]s cantilever strip with a tip force, probed half way at 17 heights two to a ply: the transverse shear integrates through the thickness to the tip force over the width within 2 %, its value at the middle is the integral of Qbar times z over the lower half worked by hand within 2 %, both free faces read zero, a quarter up reads plies 2 and 3 on their interface, and the top face reads ply 1's face.
- Consequences: "the normal stress at the centre on the top surface", "sigma_y at z = +h/4" and "tau_xz at the middle of an edge on the mid-plane" are planned as one probe and answered after the solve. The transverse shear is an estimate from the element's shear forces, constant over the element; near a support or a free edge it is the mesh's, and the plies' own stresses between them come from solid layers. How far each value can be trusted is a separate reading (the mesh study following the values read).

## Amendment 5, 2026-12-22 (the largest stress a question names; not yet confirmed by the founder)

**Context.** The result keeps each wall's largest of five stresses (amendment 3), and the page gave the fibre stress first whatever was asked: a shear, a compression or the 90 degree plies.

**Options.**
1. Keep the largest of each stress in each ply. Rejected for now: it changes the solver's result; the plies' stresses can be read at a point.
2. Answer from the five kept, and say when the one asked is not among them (chosen).

**Decision.** A question of the largest stress that names a direction, a sign, a wall or plies leads with that one, marked on the part. Asked of a ply, it is answered where that ply holds the largest, since it is then the ply's largest too. Where another ply holds it, the page says the ply's own is not kept and offers a point read.

**Evidence.** `npx tsx --test tests/asked-stress.test.ts tests/part-page.test.ts`.

## Amendment 6, 2026-12-24 (the bending stiffness EI a strip's deflection implies; not yet confirmed by the founder)

**Context.** An engineer checks a strip by beam theory: the EI a beam of its length, supports and loads needs to deflect as much. The solve gave the deflection and no EI, and no part of the product may work one out beside the engine's numbers.

**Options.**
1. The cantilever's formula alone, EI = F L³ / (3 δ). Rejected: right for one support and one load, wrong for the next strip.
2. The laminate's own bending stiffness times the width. Rejected here: a different number, which the deflection does not enter.
3. The beam solved for the strip's own supports and loads with a stiffness of 1, its deflection over the strip's (chosen).

**Decision.** `part_beam.implied_stiffness` adds `implied_stiffness` to the part result of a flat rectangular wall with no hole, held along whole edges at one end or both with its sides free, under loads normal to it: forces on its edges, a uniform pressure, its weight, a force at a point near its middle line, a moment about its width on an end. Any other part has none. The deflection is that of the point read that moves most, or the largest where none is read. The seven textbook cases carry their formula. All of the deflection is counted as bending, so transverse shear makes the value read lower than the laminate's own, and the answer says so. The theory is Section 20.21 of `fea/docs/theory.md`.

**Evidence.** `cd fea && uv run pytest tests/test_part_beam.py`: thirteen closed forms given back to 1 part in 100,000, a strip turned through 90 degrees with two loads, every part refused, and a solved cross-ply strip within 2 % of its laminate's own bending stiffness.
