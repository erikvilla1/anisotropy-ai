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

## Amendment 1 (2026-12-08): a part's buckling, the factors on its loads that buckle it

- Status: Proposed; slice F6b of the FEA agent. A new kind of solve: it merges on the founder's word.
- Context: a thin panel, a skin or a web pressed in its plane fails by buckling long before its plies break, and a static answer says nothing of it. Abaqus and Ansys answer it with a linear buckle step (an eigenvalue buckling analysis) on the stress of a static one. The mass matrix of the decision above did not need it; the geometric stiffness of a static solve's forces does.
- Options considered:
  1. CalculiX's `*BUCKLE` step: the same objection as its frequency step (a part with a hole answers in CalculiX, the rest on our shell; a new model to prove); it can be the second solver later.
  2. Our shell's geometric stiffness on its own static solve (this): the same mesh, laminates, holds and loads, proved against closed forms.
  3. A large deflection solve that follows the part past its buckling load: an analyst's next step for a curved shell or for what the part carries after it buckles; it needs a non-linear solve the part flow does not have.
- Decision:
  - `facet_modes.element_geometric_facet` and `assemble_geometric`: each element's geometric stiffness from its centroid's membrane forces, by the 2 by 2 Gauss rule, on the u, v and w of its plane, turned into the global axes by the links of its stiffness.
  - `facet_modes.buckling_modes` solves K_G phi = mu K phi for the largest |mu| (ARPACK, K factored once, each freedom scaled by its own stiffness), lambda = -1 / mu. A negative mu is a factor of the loads as stated, the lowest first; a positive one a factor of the loads reversed. Where the loads both press and pull, the search widens until it holds as many factors as asked for, or 80 of either sign.
  - A setup's `"analysis": "buckling"` with `"modes"`, 1 to 20, 4 without it, solves its loads on our shell whichever shell would answer the part, and answers the static answer with `buckling`: `lowest_factor` (null where the loads only pull), `modes` (each one's factor and where it moves most, as a natural mode's) and `reversed_lowest_factor`.
  - Its own check, `buckling`, passes where the lowest factor is above 1. At or below 1 the part buckles before its loads are reached; the standing fails it, so the answer is not trusted, and its opening gives the lowest factor after the governing value. The check's words say a linear buckling factor is an upper bound for a real part.
  - The setup's check refuses a buckling setup with solid walls or no load. A moving support's moves are part of the loads the factor multiplies. A pressure is taken as it acts on the flat part, not as it follows the part's turn.
  - The second solver checks the static answer the factors are read on. No Abaqus or Ansys file of a buckle step is written yet, so a buckling solve writes no files.
  - The MCP door's words name it "only when the engineer asks whether or at what load the part buckles". The page's planner does not offer it.
  - The FEA exam gains the panel pressed at its free end with the 2 kN it was pulled with: lowest factor 0.0698, the strip formula's Euler load for its 80 mm width giving 0.0723 without its holes.
- Why (evidence):
  - `cd fea && uv run pytest -q tests/test_facet_buckling.py`: 3 passed. A simply supported [0/90/90/0] square plate pressed along x buckles at laminated plate theory's load, 2.5, 0.59, 0.37 and 0.13 % high on 8, 16, 20 and 32 elements a side (second order); its second mode 1.5 % high at 20; a 2 by 1 plate 0.42 % high on 40 by 20. A clamped strip pressed along its length buckles at Euler's pi^2 EI / (4 L^2), 0.44, 0.13 and 0.05 % high on 10, 20 and 40 elements; pulled, it has only a reversed factor, equal to the pressed one to 1e-6.
  - `cd fea && uv run --extra mesh pytest -q tests/test_part_buckling.py`: 4 passed. The part flow's strip buckles at Euler's load within 0.03 % at 5 and 2.5 mm, its next two modes at 8.98 and 24.8 times it (a column's 9 and 25); pressed at twice Euler's load its factor is 0.5 and the standing fails it; the job's second solver passes the static answer.
- Consequences: an agent can answer "will it buckle, and at what load" on any part solved as shells. The geometric stiffness also gives stress-stiffened natural frequencies (a preloaded part's modes), not offered yet. CalculiX's buckle step as the second solver of the factors, the Abaqus and Ansys files of a buckle step, a follower pressure's load stiffness and a large deflection solve past buckling are owed.
- How we will know it was wrong: if CalculiX's buckle step on the same mesh, once added as the second solver, differs from ours by more than the mesh accounts for; or if a tested panel buckles clearly above the load we give, a load that linear buckling should bound from above.

## Amendment 2 (2026-12-08): CalculiX checks a part's frequencies and buckling factors

- Status: Proposed; slice F6c of the FEA agent. It changes what a frequencies or buckling answer's checks say, so it merges on the founder's word with amendments 0 and 1.
- Context: the decision and amendment 1 left both new answers with our shell alone. Every static answer of our shell has CalculiX's composite shells as its twin (ADR-0182 amendment 4). The modes and the factors had none.
- Decision:
  - `part_solve.write_deck` gains `step`. With "frequency" it writes each material's density (kg/m³ × 1e-12, tonnes per mm³) and one `*FREQUENCY` step of the setup's modes with no load. With "buckle" it writes one `*BUCKLE` step of the setup's modes on the deck's own loads. Nothing else is printed: CalculiX prints the frequencies or the factors itself.
  - `part_modes.modes_twin_check` runs it on the answer's own mesh. It compares the frequencies, or the positive factors, with ours mode by mode in order, within `TWIN_MODES` (3 %).
    - Frequencies: it is the check `twin`, and the standing's second-solver line is its words.
    - Buckling: it is `buckling twin`, beside the static answer's own `twin`. The standing adds it to the second-solver line, which warns where the factors differ.
    - A buckling setup with a moving support is not compared, said with why.
  - CalculiX's buckle step finds the factors nearest 1, not the lowest. This is measured, not documented. Its manual (the buckling section of the CalculiX ccx manual) describes a shifted solve of K − σK_G in ARPACK's buckling mode that starts again with σ = factor/500 when the factor found lies outside 5σ to 50000σ; that alone would not miss a lower factor. On the skin panel pressed with 2 kN, 14 times its buckling load, CalculiX 2.21 found 0.609, 0.948, 1.69 and 2.02 and missed our 0.0698 and 0.401. Pressed with 100 N it found all four of ours within 1 %.
  - The twin therefore solves three buckle steps: the part's loads times our lowest factor, and a tenth and a hundredth of that (`BELOW_SCALES`). Each run's factors are scaled back to the part's loads, the three lists are merged with each mode once (factors within 0.5 % are one mode), and the lowest are compared with ours. Scaling by our factor alone would only look where our solve already looked: a mode below ours that our solve missed would be dropped, and the twin would pass a wrong answer (the benchmark thread's review). At a tenth and a hundredth, a mode below ours lies nearer CalculiX's shift and is found, so the check fails.
  - The job runs the frequency twin where it said "not run", and the factors' twin after the static twin of a buckling answer.
- Why (evidence):
  - `cd fea && uv run --extra mesh pytest -q tests/test_part_modes.py tests/test_part_buckling.py`: 10 passed (CalculiX 2.21).
    - The strip's four lowest frequencies at 5 mm: within 0.1 % on its bends and 1.3 % on its twist.
    - Its buckling factor: within 0.3 %.
    - Pressed at 20 times Euler's load, the scaled buckle steps find 0.05 and 0.45.
    - Handed an answer whose first mode is the strip's second (0.45, the true lowest 0.05 left out), the twin finds 0.05 and fails it. With one run at our factor alone it passed that wrong answer.
  - The skin panel through the API:
    - frequencies within 0.16 % on all six modes;
    - buckling factors 0.06985, 0.3986, 0.6086 and 0.9487 against our 0.06983, 0.4007, 0.6083 and 0.9511 (0.53 % at most).
- Consequences:
  - Both new kinds of answer now have the second solver every static answer has.
  - The twin costs one more CalculiX run per frequencies answer and three per buckling answer, about 2 s each on the panel.
  - The Abaqus and Ansys files of a frequency or a buckle step are still owed. With them, `write_deck`'s step is the model those files state.
- How we will know it was wrong: if a part's modes and CalculiX's differ by more than 3 % where the mesh is fine enough for both, on a part whose shells are thin. Or if a mode below our lowest factor, more than a hundred times lower, is missed by both solvers and found later.
