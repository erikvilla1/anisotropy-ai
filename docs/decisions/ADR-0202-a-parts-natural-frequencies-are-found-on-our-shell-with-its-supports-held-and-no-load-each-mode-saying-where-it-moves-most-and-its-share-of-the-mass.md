# ADR-0202: A part's natural frequencies are found on our shell with its supports held and no load, each mode saying where it moves most and its share of the mass

- Status: Proposed; slice F6a of the FEA agent (analysis kinds). A new kind of solve: it merges on the founder's word.
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in Abaqus or Ansys; order F4, F8, F3, F6, F5, F7) | Drafted by: Claude Code
- Related: ADR-0182 (our shell), ADR-0193 amendment 1 (a part's mass from its plies' densities), ADR-0186 (standing), ADR-0201 (solid layers)
- Area: fea, api, assistant

## Context

Every solve of a part answered its loads: one linear static step. An analyst's next question on a panel, a bracket or a wing is often how it vibrates: its lowest natural frequency against the frequencies it will be shaken at, and which modes a shake along a direction excites. Abaqus and Ansys answer it with a frequency step (Lanczos or a subspace method) and list each mode's effective mass. The part flow already knew each ply's density, for a load of the part's own weight (ADR-0193 amendment 1), but had no mass matrix and no eigenvalue solve.

## Options considered

1. A frequency step written into CalculiX's deck (`*FREQUENCY`, with `*DENSITY` in each material): the commercial programs' route, but CalculiX answers a part with a hole and our shell the rest, so a mode would come from either, and CalculiX's composite shells with a frequency step would be a new model to prove.
2. Our shell's own mass matrix and an eigenvalue solve (this): one code for every part, the same mesh, laminates and holds as its static solve, proved against closed forms; CalculiX's frequency step can be the second solver later.
3. Stress-stiffened modes (a preload changes the frequencies): needs the geometric stiffness of a static solve first; that is the buckling slice's work and comes with it.

## Decision

- A setup may say `"analysis": "frequencies"`, with `"modes"` 1 to 20 (6 without it). `modes` without a frequencies analysis is refused.
- The check refuses a frequencies setup with a load, a moving support, probes or paths, solid walls, or a wall whose mass is not known. A load that stiffens the part is not taken yet, and the check says so.
- The solve is our shell's, whichever shell would answer the part under loads. The mass matrix is consistent: I0, I1 and I2 of each laminate from its plies' densities, bilinear fields, the 2 by 2 Gauss rule, and I2 on the rotation about the normal. The modes solve K phi = omega^2 M phi on the free freedoms by shift and invert about zero (ARPACK).
- The answer is the part-result with `analysis` "frequencies", `mass_g`, and for each mode:
  - `hz`;
  - `moves_most`: the wall, the place, and whether the motion is "across the wall" or "in the wall's plane";
  - `effective_mass_share` along x, y and z.
  The answer also gives `effective_mass_covered`: the share of the mass the modes found cover along each axis.
- It has no strength ratio, since a mode's size is arbitrary. Its checks: `mass` (the modes move the walls' areal mass times their area) and the mesh beside small features.
- The standing opens with the lowest frequency. It says `mass` in place of `balance`, says neither `singular point` nor `linear`, and says `second solver` "not run".
- No Abaqus or Ansys file is written for a frequencies solve yet.
- The MCP door's setup words name it, and the planner of the part page does not offer it. The FEA exam gains one question on the panel's modes.

## Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_facet_modes.py tests/test_part_modes.py`: 7 passed (2026-12-08).
- A [0/90/90/0] square plate 200 mm wide, 0.5 mm thick, simply supported, against laminated plate theory's Navier frequencies:
  - Its first mode reads 64.77, 64.36 and 64.26 Hz on 12, 24 and 48 elements a side, against 64.23 Hz, so the error falls at the second order.
  - At 24 elements its first three modes are within 1 %, and its fourth is 1.7 % high (8 elements across each of its half waves).
- A cantilever strip 200 by 20 mm:
  - The kernel's first mode is a beam's, 1.8751^2 sqrt(EI / (m L^4)) / (2 pi) with EI = b / d11, within 1 %.
  - The part flow's strip at 2.5 mm reads the same first mode within 1 %, moving most across the wall at its tip.
  - Its effective mass shares across it are 0.613, 0.189 and 0.065 for its three bending modes, as a beam's are (0.613, 0.188, 0.065). A twist between them carries none, and a bend in its plane carries 0.627 of the mass along its width.
  - The mass the modes move is the walls' areal mass times their area.
- The skin panel, clamped at one end with its load taken off, through `/v1/part-solves` (`api/tests/test_part_designs_api.py -k natural_frequencies`):
  - Six modes in about 3.5 s on 4,360 elements; its first is 49.7 Hz across the panel with 61 % of its mass.
  - The six together cover 86 % of the mass across it.

## Consequences

- An agent can answer "what is its lowest natural frequency" and "which mode does a shake that way excite" on any part whose plies state a density.
- The mass matrix is the base for the next slices:
  - frequency response to a shake;
  - stress-stiffened modes;
  - buckling, which needs the geometric stiffness instead.
- A mode's stress, and a part with a load on it while it vibrates, are not answered.
- CalculiX's frequency step as a second solver, and the Abaqus and Ansys files of a frequency step, are owed.
- The mesh is not studied for the modes yet: the plate's numbers show about 8 elements per half wave for 2 %.

## How we will know it was wrong

If CalculiX's frequency step on the same mesh, once added as the second solver, differs from ours by more than the mesh accounts for on a part whose modes are all bending. Or if a customer's measured first frequency of a clamped panel is off by more than its clamp's flexibility explains.
