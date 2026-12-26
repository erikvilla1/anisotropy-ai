# ADR-0202: A part's natural frequencies are found on our shell with its supports held and no load, each mode saying where it moves most and its share of the mass

- Status: Proposed; slice F6a of the FEA agent (analysis kinds). A new kind of solve: it merges on the founder's word. A part's buckling is refined until its lowest factor settles, amendment 4. An answer on a pushed wall says its buckling was not checked, amendment 5 (confirmed by the founder), and every such answer finds whether the part buckles before its plies fail, amendment 7.
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in Abaqus or Ansys; order F4, F8, F3, F6, F5, F7) | Drafted by: Claude Code
- Related: ADR-0182 (our shell), ADR-0193 amendment 1 (a part's mass from its plies' densities), ADR-0186 (standing), ADR-0201 (solid layers)
- Area: fea, api, assistant
- Index: A part's natural frequencies are found on our shell with its supports held and no load, each mode saying where it moves most and its share of the mass (proposed; slice F6a of the FEA agent; am. 1 a part's buckling factors, F6b; am. 2 CalculiX checks both, F6c; am. 3 the buckling twin's close modes and nineteen panels held to printed buckling loads; am. 4 a part's buckling refined until its lowest factor settles; am. 5 an answer on a pushed wall says its buckling was not checked; am. 6 a part mostly pulled searched for its buckling until there is none for certain; am. 7 every answer that judges plies finds whether the part buckles first)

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

## Amendment 3 (2026-12-14): the buckling twin compares the modes of its run at our factor, and nineteen idealized aerospace panels hold the factors to printed loads

- Status: Proposed. It changes what the buckling twin says of a right answer, a solver check's reading, so it merges on the founder's word; the panels are tests.
- Context:
  - The founder asked on 2026-12-14 ("Do we have panel buckling and rib/spar idealized cases, eigenvalue buckling solver or geometric nonlinearity. For aerospace structures, this is significant — skin panels between stiffeners, spar webs, and rib flanges often fail by buckling before material failure"), then said to go ahead ("This will improve our software of course"). The part's buckling (amendment 1) had been held to one strip and one panel, and no case stated a load printed by a source.
  - Nineteen panels solved by the part solve, each against a printed load (below), all came within their marks. The twin failed two of them that were right: shear webs twice and three times as long as deep. TN 1222 prints their two lowest modes 0.3 % and 2.5 % apart, and ours found them 0.4 % and 1.9 % apart.
  - Each of CalculiX's three runs, scaled back, on the web twice as long as deep: at our factor's loads 6.5373, 6.5631 and 9.9027; at a tenth 6.5373, 6.5631 and 11.2809; at a hundredth 6.5374, 6.5631 and 11.2858. On the web three times as long as deep its second mode came back 5.9426, 6.0208 and 6.2135. Joining factors within 0.5 % as one mode joined the close pair, so mode 2 was compared with 9.90 (50 %); the unsettled factors of the smaller runs entered as modes of their own (21 %).
- Options:
  - Join factors within a smaller tolerance. Rejected: the smaller runs' unsettled factors, 1 to 4 % from the settled ones, would still enter as modes.
  - Compare the run at our factor's loads alone. Rejected: a mode below ours, which our solve missed, is what the smaller runs exist to find (amendment 2's evidence: one run at our factor passed a wrong answer).
  - Chosen: the run at our factor's loads gives the modes compared, each as found, and the smaller runs add only a factor below its lowest, each such mode once.
- Decision:
  - `part_modes.twin_factors` merges the runs as chosen; `_modes_twin` keeps each run's factors apart and calls it. `SAME_MODE`, `BELOW_SCALES` and `TWIN_MODES` are unchanged.
  - `fea/checks/buckling_cases/` holds nineteen panels, one file each: the panel, its edges and its load as a user sets them on the part, the printed number with its table and page, a mark from the accuracy the source states (0.5 % for exact solutions, 1.5 % for series the reports put within 1 to 1.5 %, and for the stiffened panel), and the factor found when the file was set. `fea/tests/test_buckling_cases.py` solves each on every change and fails when it leaves the mark or moves more than 0.2 % from the factor set; the web twice as long as deep is also checked by the twin. The folder is in `paths.NOT_TESTS` and is `paths.BUCKLING_CASES`.
    - Skin panels: simply supported, square and three times as long as deep, k = 4.00 (NACA TN 3781, equation 48 and Table 7); sides clamped, k = 7.304 at lambda / b = 0.8 (NACA Report 733, Table II).
    - Spar webs in shear: simply supported at a / b = 1, 2 and 3, k_s = 9.35, 6.59 and 5.89 (NACA TN 1222, Table 1); clamped at a / b = 1 and 2, 14.71 and 10.34 (NACA TN 1559, Table 1).
    - Flanges with a free tip: base hinged, k = 0.533 at lambda / b = 3; base clamped, 1.287 at 1.75 (NACA Report 734, Table I).
    - Compression with shear: k_x = 2 with k_s = 6.62 at a / b = 1 and 4.66 at 2 (NACA TN 1223, Table 1).
    - Orthotropic carbon-epoxy webs: simply supported at theta = 2.5 and 5 with B = 1, k_s = 6.65 and 5.74 (NASA TN D-7996, Table 1); clamped square with the filaments across, N-bar_xy = 42.84 (Table 4).
    - A metal blade-stiffened panel, NASA TP-2215's Example 2: compression, shear and both at 400 and 1000 lb/in of compression, EAL's factors 0.9759, 0.8138, 0.7195 and 0.6061 (Table VI).
  - How the cases are held (`fea/docs/theory.md`, Section 20.15): a simply supported edge holds the motion out of the wall and the turn along the edge, and the panel's plane is held only against moving as a whole, so the balanced edge loads leave uniform membrane forces.
- Why (evidence):
  - `cd fea && uv run pytest -q tests/test_part_buckling.py tests/test_buckling_cases.py`: 29 passed (CalculiX 2.21). With `part_modes.py` as it was, the web's twin fails ("difference" 0.487).
  - Our factors at 2.5 mm on panels 100 mm deep and 1 mm thick, against the printed load: compression +0.04, +0.04 and +0.03 %; flanges -0.07 and -0.15 %; shear +0.03, -0.39, -0.61, -0.01 and -0.53 %; compression with shear -0.20 and -0.29 %; orthotropic +0.31, +0.07 and -0.40 % (the clamped one 0.5 mm thick, as its plate theory is Kirchhoff's). The stiffened panel at 12.7 mm: -1.19, -0.70, -0.83 and -0.96 % against EAL; -0.69 % against VIPASA in compression; 0.9641 at 6.35 mm against 0.9643, so its mesh has settled.
- Consequences:
  - The twin passes right answers with close modes, and still fails an answer that missed a lower mode (`test_part_buckling.py`).
  - Found while setting the cases, and not built: holding only the motion out of the wall leaves this shell a softer edge than the plate theory's simple support (0.6 % low at b / t = 100, 1.7 % at 50, lower as the mesh is refined; CalculiX's shells the same); a hold that stops a panel widening under compression changes its factor (the stiffened panel's compression factor 0.964 became 0.711 when the blades were held sideways at its ends); a clamped web twice as long as deep in shear settles about 1 % below the printed 10.34, under the report's lower limit, in both solvers. A hold that acts on the buckled shape alone, a crippling load and the load after buckling are listed as not modeled (`theory.md`).
- How we will know it was wrong: if a mode below our lowest factor is missed by the twin and found later; or if a panel of these kinds, set up as the cases are, buckles in a test or a trusted solver more than its case's mark from our factor.

## Amendment 4 (2026-12-15): a part's buckling is refined until its lowest factor settles

- Status: Proposed. It changes which mesh a buckling answer comes from and what its checks say, a solver's behaviour, so it merges on the founder's word.
- Context:
  - A practice problem's skin bay was read, built and answered right, its lowest factor within 1 % of the key, but its solve showed nothing of the mesh: the study of the whole mesh refined a static answer only ([ADR-0182](ADR-0182-a-parts-walls-are-solved-on-our-own-shell-set-in-each-elements-axes-six-freedoms-a-node-the-drilling-rotation-tied-by-a-penalty-so-curved-and-joined-walls-keep-laminate-theory.md) amendment 16, item 2: a part's buckling factors keep their one mesh), and a buckling answer said nothing of it. Amendment 3's panels move 0.3 to 1 % between meshes of 10 and 1.25 mm.
  - Solved on five meshes from 5.6 to 1.1 mm (each 1.5 times finer), five published flat panels' lowest factors fall at an order of 1.5 to 1.8 over the coarser three and 2.00 to 2.02 over the finest three; a flange with a free tip falls 0.04 % a step without its steps shrinking.
- Options:
  - Say the factor is one mesh's and leave it. Rejected as the answer: it is honest, but the engineer is left to refine by hand what the study already does for a displacement. Kept for the solves the study does not refine.
  - A study of its own for buckling. Rejected: a second rule and a second series where one rule, one series and one table of orders exist (`hole_study.FORMAL_ORDERS`).
  - Chosen: the study of the whole mesh (`part_settle.settle`) refines a buckling answer too, judging its lowest factor instead of its displacement.
- Decision:
  - `part_settle.applies` takes a buckling answer with a lowest factor. The series, the coarser meshes first, the ceiling, the four meshes at most and the rule are the displacement's; what is judged is the lowest factor and the lowest of the loads reversed where all three meshes found one, each against itself (`judged_factors`), at order 2 (`"part lowest buckling factor"` in `hole_study.FORMAL_ORDERS`: an eigenvalue's error is the square of its mode's in the energy norm, which a bilinear element closes at order 1). The factor alone ends the series, from the answer's own mesh on; `steady` is not asked. The answer is the finest mesh's.
  - Its check, `buckling factor` (`factor_check`), says whether the factor settled, the error left, or that it is not known from this mesh. The corners' check asks the same of the factor (`factor_corner_check`): nothing is solved again where the tie's share is at round-off in the static solution and in mode 1's shape (`tie_share_of`; `Solved.mode_facet` keeps the mode as our shell's solution, and `solve_buckling` takes the drilling penalty).
  - The standing says it (`part_standing`): pass, a warning on every wall where it did not settle, and `not run` where the mesh was not refined, so the factor is one mesh's. The job's line says what may remain. The practice scorer counts it as the mesh's settle check, and a factor that did not settle as an answer to doubt (`scripts/practice_bank.py`). The page's stage line says the whole mesh is refined until the answer settles.
- As built (2026-12-15): `fea/src/anisotropy_fea/part_settle.py`, `part_modes.py`, `part_solve.py`, `hole_study.py`, `part_standing.py`, `part_job.py`; `scripts/practice_bank.py`; `lib/part-page.ts`; `fea/docs/theory.md`, Sections 20.11 and 20.15; the FEA exam's buckling question asks for the check (`tests/assistant-questions/fea-exam.json`), its fixtures written again by the real tools.
- Why (evidence):
  - `part_settle.settle` on six of amendment 3's panels held by the named supports, 2026-12-15: the simply supported square in compression settled on the two coarser meshes and its own (0.22 % left, 1,600 elements, 1.7 s); webs in shear simply supported and clamped, a skin in compression and shear and the clamped carbon-epoxy web settled two steps finer (0.13 to 0.32 % left, 8,100 elements, 11 to 13 s); the flange hinged at its base settled on its own mesh by the rule's bound for steps that do not shrink (0.49 %), 0.08 % above the 1.1 mm mesh's factor. No corners' solve: tie shares 1e-15 to 2e-13. Settled against the printed loads: -0.36, -0.68, -0.47 and -1.31 % (the last within its mark of 1.5 %), where at 2.5 mm they were +0.07 to -0.29 %.
  - The public skin panel pressed at its free end (the page's fixture) settled on its own mesh, 0.06983 unchanged, 0.073 % left.
  - `cd fea && uv run pytest -q tests/test_part_settle.py tests/test_buckling_cases.py tests/test_part_standing.py tests/test_part_buckling.py tests/test_part_job.py`, `cd api && uv run pytest -q tests/test_practice_bank.py`, `cd mcp-server && uv run pytest -q tests/test_questions.py` (the pull request lists the runs).
- Consequences:
  - A buckling job solves up to six meshes and its twin solves the finest: on panels of amendment 3's size, seconds; a part at the ceiling of 30,000 elements, about 25 s a buckling solve.
  - The clamped panels in shear settle 0.7 % and 1.3 % below their printed loads, a step below where one 2.5 mm mesh put them.
  - A mesh study (ADR-0189) still follows the strength ratio and the displacement, not the factor: its buckling factor is one mesh's, and the standing says so.
- How we will know it was wrong: if a buckling answer said settled moves by more than the mark on a finer mesh or in a trusted solver; or if a part's buckling job runs out of its time on the refinement.

## Amendment 5 (2026-12-26): an answer on a pushed wall says that its buckling was not checked

- Status: Confirmed by the founder, 2026-12-26 ("Go" on the plan to fix the answers that read too strong: "Pushed parts: check buckling, or say it wasn't checked").
- Context: a static answer judges a part's plies at its loads, and a progressive one follows them to failure (ADR-0205). Neither looks at buckling. A thin wall that is pushed bends away at a small share of the load its plies can carry: a made-up thin strip pushed to failure was answered with its crushing load, over a hundred times Euler's, with no word that it may buckle first. The analysis that finds the load, amendment 1's, has to be asked for.
- Options:
  - Refuse a pushed part. Rejected: the plies' answer is right and wanted, and a thick or short part does not buckle.
  - A line on every answer that buckling is not looked at. Rejected: a pulled part does not need it, and a line that is always there is not read.
  - Find the lowest factor in every solve of a pushed part. The right end, and the next step: the same solution holds all it needs. Not first, since it changes what every such answer computes and how long it takes, and the word is needed today.
  - Chosen: the answer names the walls its loads push and says their buckling was not checked.
- Decision:
  - `part_pressed.pressed_walls` adds each ply's stresses through the thickness to the membrane force $`N`$ and takes its smallest principal value. Against the wall's own mean force, a wall counts as pushed where that is a push of more than three tenths over more than a twentieth of its area, or of more than a tenth over more than a third. Shear counts, since it pushes along one diagonal. The limits leave out what every pulled wall has, a push beside a hole and the squeeze near a grip: on pulled strips with holes from 10 to 24 mm in 36 mm, a push past three tenths covers 0.6 to 4 % of the wall, and on a pushed one 99 %. They decide a word; no stress, ratio or load changes with them.
  - The answer carries the check `buckling`, not run, with the walls and why it matters. A buckling solve keeps its own check by that name. With several load cases a wall pushed in any one of them is named.
  - The standing says it: a static answer is given with a warning beside it, and an ultimate load of a pushed part is not to be trusted until its buckling is checked.
  - The page leads with it. "Does it hold?" is answered "Not known yet" where no ply fails and a wall is pushed, and never "yes".
  - A solver's input file followed to failure by a push says the same (ADR-0105 amendment 2). Push or pull is read from the forces the file's own moves make in the model before any ply fails, by these limits, and never from the mode its plies fail in: in plies at 20 to 40 degrees the matrix is crushed when the strip is pulled and opened when it is pushed.
- As built (2026-12-26): `fea/src/anisotropy_fea/part_pressed.py`, `part_shell.py`, `part_solid.py`, `part_solve.py`, `part_standing.py`, `imported_pull.py`; `lib/part-page.ts`, `lib/part-progressive.ts`; `fea/docs/theory.md`, Section 20.23.
- Why (evidence): `cd fea && uv run pytest -q tests/test_part_pressed.py`, 10 passed with the imported file's, 2026-12-26 (`tests/test_imported_pull.py` holds six layups pulled and pushed, free and clamped): on both shells a strip pushed by 100 N over 20 mm is named with -5,000 N/m, its force by equilibrium; pulled, bent out of its plane or pulled past a hole it is not; a solid-ply answer and a push in one of two load cases are.
- Consequences: a pushed part's answer reads weaker than it did, with every number unchanged. A wall sheared by a sideways load is named, and one side of a wall bent in its own plane is pushed, so it is named too: both can buckle.
- How we will know it was wrong: if a part that buckles in a trusted solver below its answered load carries no such word; or if engineers see the word on parts that are only pulled.

## Amendment 6 (2026-12-26): a part mostly pulled is searched for its buckling until there is none for certain

- Status: proposed (a fault found by an independent review of the solver; the fix covered by the founder's go of 2026-12-26 on answers that read too strong)
- Context: the search takes the modes whose factors lie nearest nothing, of either sign, and widens to eighty. Where a pull dominates, all eighty are the loads' reversed, and the answer was "no factor: they pull more than they press". A panel 800 by 400 by 1 mm pulled by 200 N/mm and sheared by 60 was told so, and it buckles at 0.38 of those loads. Amendment 5 sends the engineer to this very solve.
- Options: (a) search more than eighty modes: rejected, since the count of reversed modes in front has no bound (it grows as the mesh is refined), and a "none" would still be only a search that ended. (b) Ask the eigenvalue solver for the most negative value alone: it finds the panel's mode, but where there is none it runs without closing, and its silence proves nothing. (c) Ask the stiffness with the loads on it (chosen).
- Decision: `facet_modes.buckling_modes`. Where the first search holds only the loads' reversed, K + lambda K_G is factored at the furthest factor asked, a thousand times the loads or a thousand times the lowest factor of the loads reversed, whichever is more. It is positive definite exactly where no factor has been passed (Sylvester's law of inertia, `factoring.positive_definite`), so one factorization proves there is none up to there, and the answer says how far (`searched_to_factor`). Otherwise the lowest factor is closed in on by halving, by the same question, to within a ratio of 1.4, and the search is run again from just under it, where the lowest mode is the largest of all in size. An answer whose first search found a mode of the loads as stated is as it was, to the last digit. A search result kept from before that says "none" is no longer worded as a proof, and a remembered job of a buckling solve is pulled back (`library/solver-faults/a-pulled-parts-buckling-was-said-to-be-none.json`).
- Evidence: `fea/tests/test_facet_buckling.py`: a plate pulled along and pressed across by a thirtieth and by a fortieth of it, whose factors are laminated plate theory's in closed form, within 2 %; before, the solve found none on each. K + lambda K_G is positive definite at 0.999 of the factor found and not at 1.001. MEASURED on made-up panels at 20 mm elements against a sine series worked apart from the solver: 0.396 (0.377 at 10 mm) against 0.371 pulled and sheared, 1.85 against 1.57 and 1.26 against 1.14 with less shear, 0.169 against 0.152 on a thinner one, where each was "none"; and 0.0590 against 0.0590 pulled along and pressed across, as before. The shear's short waves need a finer mesh than 20 mm, which a job's refinement gives them (amendment 4). A flat panel only pulled is still "none", now to a thousand times its loads, for one factorization more.
- Consequences: buckling solves that said "none" may now give a factor. The second solver's check (amendment 2) compares it as any other. The lowest factor of the loads reversed is still the one the search holds, and is not looked for further.
- How we will know it was wrong: a part whose buckling solve says there is no factor up to a number buckles below it, in the second solver or in a series worked by hand.

## Amendment 7 (2026-12-26): every answer that judges plies finds whether the part buckles first

- Status: Confirmed by the founder, 2026-12-26 ("Go" on the plan to fix the answers that read too strong: "Pushed parts: check buckling, or say it wasn't checked").
- Context: amendment 5 names a wall its loads push, by the share of its force that is a push. An independent review found parts it does not name that buckle at 3 to 17 % of the strength reported: a panel pulled at 200 N/mm and sheared at 60, one pulled along and pressed a tenth as much across, a pulled plate with one pushed tongue, a thin sheet pulled past a wide hole. What buckles a wall is the push against its thickness and width, which no share of its force holds, and the word turned on and off with the mesh. It also named an idle rib across a pulled skin that buckles at 55 times the loads.
- Options:
  - Move the limits. Rejected: a panel in one uniform state cannot be told from a safe one by any share.
  - Compare each wall's push with a plate formula's critical force. Rejected: walls are of any outline, with holes, folds and mixed loads; a formula would be right for few and quietly wrong for the rest.
  - Run the buckling solve as a second job beside each answer. Rejected: it solves the loads again, and the person would have to know to look.
  - Chosen: ask the answer's own solution, which already holds the stiffness and the forces.
- Decision:
  - `part_beside.put_beside`, run by the job after the answer has settled, finds the lowest factor on the loads that buckles the part, up to ten times the factor its plies carry, for a static answer, one followed to failure and every load case, wherever our shell holds the solution. The check `buckling` then says which comes first. It replaces amendment 5's words there; they stay for walls solved in CalculiX or as solid layers, where a wall mostly pulled is still not named.
  - No factor is said, and no part cleared, on the word of one mesh. A mesh too coarse for a wave gives its factor high or not at all. How far a mesh can be asked is worked out from the wall itself: under its own force it buckles in no wave shorter than one its bending stiffness gives, so the factor up to which every such wave has two elements to its half length is known for each element (`facet_modes.reach`), asked in directions spread over those the element is pressed in, however narrow they are. None found clears the part only up to there. The error left in a factor is estimated on two coarser meshes: those the displacement's study solved, or solved for it. Where either does not hold, the loads are solved again on finer meshes for this question alone, up to 12,000 elements and for up to four minutes (`LIMIT_S`); what is still not shown is said: the factor is "no more than", or which comes first is not known, or, for a load case not reached, that the check's time ran out. The answer waits for the check: a job stopped before its end shows nothing, so the check is bounded in place of written after.
  - With load cases the part fails at the first of them: each case's factor is set against the lowest factor any case's plies carry. A case that buckles the part before its own plies fail, though another case fails the plies sooner, is said beside the answer and does not lead it.
  - A buckling solve asked for by itself that finds none says so only as far as its mesh holds the waves.
  - The standing: `buckling` fails where the loads as stated buckle the part, since the answer does not follow it past that; it warns where the part buckles later but before its plies fail, or where that is not known. The opening, the job's line and the page's answers give the buckling first, and the load the plies carry under it.
  - It is not said to be the most the part carries: a thin sheet pulled past a hole wrinkles beside it and carries on.
  - The search (`facet_modes.buckling_modes`): one that holds no mode of the loads as stated no longer widens to eighty before closing in as amendment 6 does, which took 52 of 61 seconds on one panel; a mode under a thousand-millionth of the largest is round-off (a panel only pulled was once given a factor of 9e16); and closing in widens until it holds the modes asked for. Asked beside an answer, it finds where the lowest factor lies by factorizations alone (`_started`), whose time is known, and never looks among the modes nearest nothing, where those of the loads reversed can lie so close that the search does not end. That search alone is stopped at `RESTARTS`, its time being the answer's; a buckling analysis, which asks several modes that lie close together in a wall pulled and sheared a little, runs until each is closed (with the limit on both, a 1,000 mm panel was refused at 8 modes of 10, whose factors are 6.30, 6.31, 7.03 and 7.08).
  - Remembered static answers and parts followed to failure are pulled back (`library/solver-faults/a-parts-buckling-was-not-found-beside-its-answer.json`).
- Evidence: `fea/tests/test_part_beside.py`, against laminated plate theory in closed form within 3 %. MEASURED on the review's made-up parts, each silent before: the panel pulled and sheared 0.158 against its sine series' 0.158 (strength 2.35); pulled along and pressed across 0.0589 against 0.0590; the plate with a pushed tongue 0.079 and 0.078 at 10 and 5 mm; the sheet with a 60 mm hole 0.177; the panel whose word turned with the mesh 0.126 and 0.121 at 40 and 20 mm. The solver review of the first form then found two coarse meshes, asked for at 50 mm, that cleared a panel or gave 1.85 for a factor of 0.77, and a load case that buckled at 1.75 put before another whose plies fail at 0.37: the three rules above close them. MEASURED on its panels, 300 by 300 mm pulled and sheared, asked at 50 mm: 3.22 against its sine series' 3.14 (none was found before), 0.788 against 0.767 (1.85 before), 5.70 against 5.66 (none before). A second review then found panels of 1 to 2 m, thin and pulled hard with 4 % of that in shear: cleared to 72.9 times loads that buckle them at 3.84 to 3.90, because the directions a wave was asked in, 5 degrees apart, all missed the 4.6 degrees the wall is pressed in; and a search on a coarser mesh that had not ended in a quarter of an hour. Now the first is answered "no more than 5.29" in 14 s, before its plies fail at 7.29, and the second in 13 s. A coupon, a [45/-45]s strip, an off-axis strip and clamped sheets, all pulled, are still cleared, in 4 to 8 s. The idle rib is cleared up to 28 times its loads. The example wing, clamped and under 0.5 kPa, buckles on its skin at 2.17 times the load its plies carry 17.7 times. TIME: 4 to 16 s on 11,400 elements beside 11 s of study, 30 s on the wing's 28,464 beside 72.
- Consequences: some answers that were trusted no longer are, where the loads stated buckle the part. A job takes up to about half as long again before its second solver starts. The factor is our shell's alone: asked for as its own analysis, it is refined until it settles and checked by CalculiX (amendments 2 and 4). A study of a size still picks its lightest sample by its own rules; the sample answered says whether it buckles first.
- How we will know it was wrong: a part whose answer says its plies fail first buckles below that load in its own buckling analysis.
