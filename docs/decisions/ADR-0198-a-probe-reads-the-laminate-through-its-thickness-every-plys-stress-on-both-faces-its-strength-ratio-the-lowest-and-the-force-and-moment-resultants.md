# ADR-0198: A probe reads the laminate through its thickness: every ply's stress on both faces, its strength ratio, the lowest, and the force and moment resultants

- Status: Proposed; slice F8a of the FEA agent (results as an analyst reads them)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in a commercial pre- and post-processor; order after F4: F8 results) | Drafted by: Claude Code
- Related: ADR-0168 amendment 1 (probes in the setup), ADR-0169 (the part solve and its ply faces), ADR-0182 (our own shell), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the FEA agent), [ADR-0193](ADR-0193-a-support-may-hold-an-edge-in-chosen-freedoms-alone-or-as-a-symmetry-plane-each-node-held-in-every-freedom-its-supports-name.md) (the supports and loads the proofs use)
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
  - A 200 by 20 mm [0/90/0/90]s strip clamped at one end and bent by 2000 N mm on its tip: a probe inside an element, off its points, reads Mx = M / b = 100 N mm/mm within 1e-6 on both shells, My and Mxy zero, and every ply face's stress equal to laminate theory's under that moment (397.66 MPa along the fibres on side A's face). Its sign is the bending's, and its lowest ratio is the engine's lowest through the laminate (3.857, the 90 degree ply under side A's).
  - The same strip pulled 0.1 mm at its end reads Nx equal to the reaction over the width (61.533 N/mm) on both shells, and every ply's stress laminate theory's.
  - The library's skin panel pulled 2 kN, read by 41 probes across its middle: Nx dips to 17.6 N/mm behind its holes and rises to 26.8 at its free edges; summed across the width, 2000 N within 1 %.
  - A made-up field, bilinear on every face, is met exactly at a point, at a corner and inside, and the ratio there is the criterion's on that stress.
- `cd api && uv run pytest -q tests/test_part_designs_api.py -k probe` (the panel solved through the API with its probe), the fea part tests, `cd mcp-server && uv run pytest -q` and the TS tests: all passed.

## Consequences

- The agent can answer a question about any point and any ply from the run itself, and name the ply nearest failing there; the force and moment per width let it explain how the laminate carries the load (a pull, a bend).
- A probe on a hole's edge reads the element beside it, not the edge value the wall's lowest uses (ADR-0169 amendment 5): the hole's peak stays the wall's own answer.

## How we will know it was wrong

- A team's file's probe value that differs from Abaqus's or Ansys's at the same point by more than the two programs' own averaging: the element value would need the averaged one beside it.
- A curved wall where the four points' fibre axes differ enough that blending their stresses in fibre axes departs from blending them in global axes.
