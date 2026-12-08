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
