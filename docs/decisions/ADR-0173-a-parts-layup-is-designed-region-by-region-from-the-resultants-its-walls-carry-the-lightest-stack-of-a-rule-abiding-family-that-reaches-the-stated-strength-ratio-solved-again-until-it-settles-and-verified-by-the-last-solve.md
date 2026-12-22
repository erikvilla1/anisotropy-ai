# ADR-0173: A part's layup is designed region by region from the resultants its walls carry: the lightest stack of a rule-abiding family that reaches the stated strength ratio, solved again until it settles, and verified by the last solve

- Status: Proposed; a layup sized on the readings that verify it, our shell's edges as well as its Gauss points, since amendment 1
- Date: 2026-12-04
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7); 2026-12-08 ("Yes, merge it", on sizing a part's layup at the same places its answer reads, amendment 1) | Drafted by: Claude Code
- Related: [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (the solve each round runs; amendment 1, the size made larger for a ceiling), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (the job's conventions and the ceiling on elements), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup, its check, the plies from side A and the masses), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0123](ADR-0123-a-layups-design-rules-are-judged-by-the-engine-on-the-stack-alone-as-warnings-with-their-limits-in-the-wing-file-and-change-no-number-of-the-analysis.md) (the design rules), [ADR-0165](ADR-0165-after-a-wings-result-written-rules-offer-ply-changes-for-the-governing-check-each-worked-by-hand-and-a-failing-wing-gets-the-lightest-that-passes-a-passing-wing-the-most-margin-per-kg.md) (a wing's one change, the lightest that passes), [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0004](ADR-0004-sign-and-stacking-conventions.md), `fea/src/anisotropy_fea/part_design.py`, `fea/src/anisotropy_fea/part_solve.py`, `fea/tests/test_part_design.py`, `fea/docs/theory.md` Section 16
- Area: fea, engine

## Context

- The general part agent is built in slices. A STEP file is read into a part map (ADR-0167), a setup gives each region of walls a layup, supports and loads (`anisotropy.part-setup.v1`, checked by ADR-0168), and the part's surfaces are solved in CalculiX as composite S8R shells (`anisotropy.part-result.v1`, ADR-0169), as a job through the queue (ADR-0170). The catalog of the part's services (`api/src/anisotropy_api/part_services.py`) lists `layup_design`, "Which layup each wall should have to carry the loads stated on it", not available yet, coming in slice 5. This record is slice 5a, its finite element core; the API (5b) and the page (5c) are built next on the contract it defines.
- The solve reads every ply's stress on both its faces under each of an element's four in-plane points, in the ply's fibre axes (`part_solve.ply_faces`), and its strength ratio by the engine (`failure.scaled_strength_ratios`). The engine has classical laminate theory (`laminate.abd_matrices`, `response.ply_surface_arrays`), the vectorised ratio helpers (ADR-0073) and the four design rules of a stack (`layup_rules`, ADR-0123: at least 10 % of the plies at each of 0, +45, -45 and 90 degrees, at most 4 of one angle in a row, balance, symmetry).
- A hosted job is stopped after 12 minutes (`worker/solver-queue.ts`, `JOB_TIMEOUT_MS`) and runs in a container of 8 GiB; a part's solve is held to 30,000 elements of 8 plies, fewer for thicker laminates (`part_solve.most_elements_for`, ADR-0170). The product's example wing (`fea/tests/part_library.py`, `product_wing`) at that ceiling solved in 168 s (ADR-0170).

## Options considered

How a region's layup is found:

1. **Fully stressed design from the walls' resultants, checked by solving again (chosen).** Solve the part as set up; take every element's plies through the thickness into its force and moment resultants N and M; for each region give every stack of a family those resultants and keep the lightest whose lowest strength ratio, by laminate theory, reaches the target; solve the chosen layups again, since a stiffer region draws more load, and size again until nothing changes; the last solve verifies. Pros: one solve per round, every stack judged at every point by the engine in a fraction of a second, the classic sizing loop of aerostructures, and an answer each step of which can be checked by hand. Cons: the loop is not proven to settle on the lightest part where regions share their loads; the family is one stacking per mix of angles.
2. **A solve per candidate stack.** Exact for each stack, but a stack is solved in seconds to minutes (ADR-0170) and a region has tens to hundreds of candidates. Rejected.
3. **The thickness scaled by the ratio** (t times (target / R) to the half for bending, to the first for membrane), as the textbook fully stressed design rescales an isotropic skin. Rejected: it gives a thickness, not a stack of plies at allowed angles that meets the design rules, and cannot weigh one mix of angles against another.
4. **A gradient optimisation over the whole part** (lamination parameters, then a stack matched to them). Rejected for now: CalculiX gives no sensitivities, each would cost a solve, and the stack matched afterwards would need the same enumeration.
5. **A genetic search over stacking sequences.** Rejected for now: stochastic, so its answer changes from run to run and is harder to test; the enumeration of a rule-made family is exhaustive within it and deterministic.

Where the resultants are taken:

6. **At each of an element's four in-plane points (chosen)**, where the solve reads its ratios. The solved layup's ratio by laminate theory on these resultants is the solve's own at every point of the tests' strip, and each region's lowest is within 1.1 % of the solve's on the example wing (Why), so sizing and verification read nearly the same thing.
7. **One per element, the mean of its points.** Rejected: it misses the peak beside a clamp by a fifth of an element.

The family of stacks:

8. **Symmetric, written by its half from side A; balanced, +45 and -45 in pairs; one stacking rule per mix of 0, ±45 and 90 (chosen):** a +45/-45 pair on the outside when the angles allow it (±45 outer plies, a common practice for damage tolerance; UNVERIFIED against a source here), then the rest of the half, a pair counted as one, each placed at the angle furthest behind its even share so far, a tie to 0 before ±45 before 90; a stack is kept only when the engine's four rules are met at ADR-0123's default limits, the 10 % rule over the angles the design allows.
9. **Every order of the plies of each mix.** Rejected: thousands of orders at 20 plies, and the in-a-row rule refuses most.
10. **Blocks, [±45/0n/90m]s.** Rejected: more than 4 plies of one angle in a row as soon as a mix grows.
11. **Odd counts**, the middle ply unpaired. Rejected: the wing's ply changes go in pairs (`changes.PlyChange`), and a step of two plies is fine enough when a step of four (one ±45 pair each side) is the other move.

What may default in the request:

12. **The target never (ADR-0003); the material and the ply thickness never** (ADR-0168, option 4: a setup's ply states its thickness); **the most plies never**, since it sets the element size of every round; **the angles to 0, ±45 and 90, and the regions to every region of the setup, each said so in the answer** (`angles_stated`, `regions_stated`) **(chosen).** A default angle set is the family the brief and the industry name; a default region list is the whole part the engineer set up. The criterion is the setup's own (ADR-0168).
13. **The most plies defaulted** (to 32, say). Rejected: a design allowed 64 plies is meshed for 64 (below), and that should be asked for, not assumed.

The element size through the rounds:

14. **One mesh, made once at a size that suits the thickest stack allowed, solved round after round with each round's plies (chosen).** `part_solve.solve` takes the model a first `build_model` made (`model`, a new keyword), and checks that its regions, 0 degree directions, supports and loads are the setup's. The size is the request's or the solve's rule made larger for the ply-aware ceiling at the thickest stack (`size_within_ceiling`), and the mesh is held to that ceiling before CalculiX starts.
15. **A new mesh each round at the round's own ceiling.** Rejected: the element size would change between rounds, so a round's choice would answer another model, and each mesh of the wing costs 10 s.

How long a hosted design may run:

16. **The job's own 12 minutes alone.** Rejected: a design stopped by the queue gives no answer at all.
17. **A ceiling on elements low enough that four solves always fit.** Rejected: it would halve the size of every design for a fourth solve most never need (Why: the strip settles on its second solve).
18. **The hosted solve's ceiling, and a time budget of 600 s within the job's 720 (chosen):** no third or later solve is started that the longest solve so far, and a fifth of it, would take past 600 s; the last solve made verifies the layups it solved, and the answer says the layups had not settled.

## Decision

Options 1, 6, 8, 12, 14 and 18. `fea/src/anisotropy_fea/part_design.py` (theory Section 16):

- `resultants(solved)`: at each in-plane point of every element, each ply face's stress turned from its fibre axes into the element's (the engine's `stress_transformation(-theta)`), and N = sum t (sigma_b + sigma_t) / 2, M = sum t / 6 [sigma_b (2 z_b + z_t) + sigma_t (z_b + 2 z_t)] over the plies, exact for a stress linear through each ply; z out of side A, the engine's z for plies listed side B first.
- `candidate_stacks(design)` (`half_stack`, `rules_met`): the family, fewest plies first, at most `most_plies`.
- `stack_ratios(plies, criterion, loads)`: the ABD matrix inverted once per stack, every point's ply faces by `response.ply_surface_arrays` and their ratios by `failure.scaled_strength_ratios`, the lowest per point with its ply and face; `first_ply_failure` is never called in the loop.
- `size_region`: the fewest plies whose lowest ratio over the region's every point reaches the target, a tie to the higher ratio; when none does, the strongest, a tie to fewer plies. Each stack is first tried at a screen of points (the solve's 32 weakest, each resultant's largest and least, and every point where a stack tried everywhere was weakest), which drops a stack below the target exactly, since a minimum over fewer points is never lower.
- `design_part`: the check (`part_solve.setup_ready`), the design read (`read_design`), the family, the size, one mesh, then rounds: solve, resultants, sizing of every region to design; it stops when no region's layup changes (that solve verifies) or after `MOST_ROUNDS` = 3 sizings (a fourth solve verifies the third's choice), or at its time budget. `designed` only when every designed region's lowest ratio in the verifying solve, the solve's own, reaches the target; otherwise `fell short`, each such region named with why.
- `python -m anisotropy_fea.part_design request.json --out DIR --result outcome.json --progress progress.json [--most N] [--budget S]`: the job, with part_job's conventions; `MOST_ELEMENTS` = 30,000 (part_job's), `BUDGET_S` = 600.
- `part_solve` gains two things: `Points.point`, the in-plane point a face lies under, and `solve(..., model=)`, so a design solves one mesh round after round.

### The contract (for slices 5b and 5c)

The request, `request.json` in a folder of its own:

| Key | Required | What it is |
| --- | --- | --- |
| `step` | yes | the STEP file's name, a file in the request's own folder |
| `part_map` | yes | the file's part map, `anisotropy.part-map.v1` |
| `setup` | yes | `anisotropy.part-setup.v1`, ready by the setup's check; its regions, their walls, names and 0 degree directions, its supports, loads and criterion are kept |
| `element_size_mm` | no | a positive size kept through every round; without it, the solve's rule, made larger for the thickest stack's ceiling |
| `design.target_strength_ratio` | yes | 1 to 100: the lowest strength ratio every designed region must reach in the verifying solve |
| `design.material` | yes | a ply material of the engine's library (not a core) with strengths |
| `design.dataset` | no | a dataset of that material; the library's own when not named |
| `design.ply_thickness_mm` | yes | more than 0, at most 2 |
| `design.most_plies` | yes | a whole number from 2 to 64: the thickest stack a region may have |
| `design.angles_degrees` | no | a subset of 0, 45, -45 and 90, each once, +45 and -45 together; all four when not stated |
| `design.regions` | no | ids of the setup's regions to design; every region when not stated; the others keep their layup |

The answer, `DIR/part-design.json`, `anisotropy.part-design.v1`:

| Key | What it is |
| --- | --- |
| `schema`, `state`, `says` | `designed` or `fell short`, and one sentence |
| `target_strength_ratio`, `criterion` | the target, and the setup's criterion in the engine's name |
| `material` | `{material, dataset, named, ply_thickness_mm}` |
| `angles_degrees`, `angles_stated`, `regions_stated`, `most_plies` | what was designed with, and whether the request stated it |
| `stacking`, `rules`, `stacks` | the stacking rule in words, the design rules' limits `{min_share, max_in_a_row}`, how many stacks the family holds |
| `regions[]` | `id`, `name`, `walls`, `designed`; `start` `{plies` as the setup listed them, `count`, `thickness_mm`, `mass_g`, `lowest_strength_ratio` in the first solve`}`; `chosen` `{angles_degrees` from side A, `stack` ("[45/-45/0/90]s", null when not designed), `count`, `thickness_mm`, `mass_g}`; from the verifying solve `lowest_strength_ratio`, `wall`, `ply` (from side A), `angle_degrees`, `mode`, `at_mm`; `meets_target` (null when not designed) and `short` (why not, or null) |
| `short[]` | `{where, says}` for each designed region that does not reach the target |
| `rounds[]` | `round`, `solve_seconds`, and per designed region `id`, `solved_plies`, `lowest_strength_ratio` (the solve's), `on_resultants` (laminate theory's for the layup solved), `chosen_angles_degrees`, `chosen_stack`, `chosen_plies`, `chosen_ratio`, `chosen_meets_target`, `chosen_at_mm`, `stacks_tried`, `stacks_tried_everywhere`, `changed` |
| `solves`, `settled`, `stopped` | how many solves ran, whether the layups settled, and why the loop stopped, in words |
| `mass_g` | `{before, after, missing}`: the walls' mass by the setup's check, of the setup given and of the one designed |
| `setup`, `setup_check` | the designed setup, `anisotropy.part-setup.v1`, and its check's state, `ready` |
| `part_result` | the verifying solve's `anisotropy.part-result.v1` |
| `seconds` | the design's time |

The job's `outcome.json` is part_job's: `status` `done` (a design that fell short is done, and says so), `refused` with a plain sentence, or `stopped` in words that name no folder; `message`; `outputs.part_design`; `summary` `{state, regions, solves, settled, elements, element_size_mm, mass_before_g, mass_after_g, seconds}`. `progress.json` holds `stage` (one of `STAGES`: `check`, `mesh`, `solve 1`, `size 1`, ... `solve 4`), `step` (the solve's own step within a solve: `check`, `mesh`, `solve`, `read`), `done`, `stages` and `timings`.

## As built (2026-12-04)

- `fea/src/anisotropy_fea/part_design.py`: `read_design`, `resultants`, `half_stack`, `stack_words`, `candidate_stacks`, `rules_met`, `stack_ratios`, `size_region` and `design_part`, as decided, and the job (`read_request`, `main`, `STAGES`, `MOST_ELEMENTS`, `BUDGET_S`). Refusals are `PartDesignRefused`, a `part_solve.PartSolveRefused`, so a caller that catches the solve's refusals catches the design's.
- `fea/src/anisotropy_fea/part_solve.py`: `Points.point` (from `ply_faces`), `solve(..., model=)` and `_same_mesh`, which raises `ValueError` when a model meshed for other regions, 0 degree directions or edges is given; nothing else in the solve or its answer changed.
- `fea/docs/theory.md` Section 16 (16.1 to 16.6) with its code markers; `part_design` is in the markers' modules and the manual's (`fea/tests/test_theory_markers.py`, `docs/manual/build.py`). Its heading names `part_design.py`, so its sections are of the subject "part" and kept out of a coupon's search (ADR-0102 amendment 7); `api/tests/test_theory.py` counts them (15 sections, of Sections 15 and 16).
- The family at `most_plies` 16, 32 and 64 of the four angles holds 21, 133 and 1,050 stacks.
- With no size given, a part whose mesh for the thickest stack allowed would leave its narrowest wall under 2 elements across is refused in the solve's sentence and "A design is meshed for the thickest stack it allows, N plies here: allow fewer plies"; a size given past that stack's ceiling is refused in the solve's sentence ("give a larger element size").
- **Different from the plan.** Only the last solve is kept in memory: the first solve's ratio of each region is kept as a number, and the solve before is let go before the next starts (the wing's first run kept every solve and our own process peaked at 1.95 GiB beside CalculiX).
- **Beyond the contract.** `rounds[].regions[].on_resultants` states laminate theory's ratio for the layup solved on that solve's resultants, beside the solve's own (`lowest_strength_ratio`), so a reader sees that sizing and verification read the same thing. The CLI takes `--most` and `--budget` to change the ceiling and the time, as `part_job` takes `--most`.

## Why (evidence)

Tests, 2026-12-04, in this development container (CalculiX 2.21, Gmsh 4.15.2):

- `cd fea && uv run pytest -q tests/test_part_design.py tests/test_part_solve.py tests/test_part_setup.py tests/test_part_job.py tests/test_theory_markers.py tests/test_coupon_document.py`: 213 passed, 2 skipped in 130.81 s (the two skips are `test_coupon_document.py`'s, as in ADR-0170). `test_part_design.py` has 39 tests, each held to a closed form or to the engine, never to the design itself:
  - The strip 200 by 20 mm clamped at one end and pushed out of side A at its tip by F has M_x within 0.5 % of -F (L - x) / b at all 512 points between a tenth and nine tenths of its length, M_y and M_xy under 0.5 % of F L / b, and N under 1e-5 F / b; pulled, N_x is within 0.5 % of F / b.
  - Laminate theory on each point's resultants gives the solved layup the solve's own ratio at all 640 points to 1e-5 (6e-7 measured), the clamp included.
  - `stack_ratios` is the engine's `first_ply_failure` of each row's loads to 1e-9, with its ply and face, for maximum stress and Tsai-Hill, on a stack of the family, an unsymmetric stack and a stack of two materials.
  - `size_region`'s choice, most stacks tried at a few points only, is the one found by giving all 45 stacks of up to 20 plies all 400 points of random loads, for four targets: 8, 10 and 16 plies met (1, 2 and 4 stacks tried everywhere), and none met (the strongest, 29 tried everywhere).
  - The stacking rule's examples, and every stack of the family symmetric, balanced, within the engine's four rules and fewest plies first; 13 requests that are not a design refused in a plain sentence; what a design may leave out said in its answer.
  - The bent strip at 26 N (260 N m/m at its root) is designed to 12 plies, as a hand sizing with the engine at its root moment gives (the best stack of 12 plies reaches 2.05, of 10 plies 1.11), the verifying solve's ratio at least 1.5, settled on its second solve, the walls' mass 12/8 of the start's. Held to 10 plies it falls short and says so, naming the region, the strongest stack and its ratio.
  - A sizing made to change the layup every round runs four solves, the fourth verifying the third choice; with no time left it starts no third solve; with one sizing allowed, two solves.
  - The designed setup is ready by the setup's check and, solved again at the same size, gives the answer's own part-result; only the regions named are designed (a tee); a size given past the thickest stack's ceiling, and a ceiling too low for the thickest stack's mesh, are refused before meshing; with no size given, the strip allowed 32 plies under a ceiling of 1,000 elements of 8 plies is meshed at 3.2 mm for 446 elements of 32 plies, and every round solves that mesh.
  - The job: a subprocess run writes `part-design.json`, `outcome.json` and its stages as they end; a request with no design, no target, an edge that is not one, or a size past the ceiling is refused at its stage, and no design is written; a stop names no folder.
- Broken on purpose and put back (2026-12-04): with the two faces' weights in the moment integral swapped (`sigma_b (z_b + 2 z_t) + sigma_t (2 z_b + z_t)`), 3 tests fail: the bent strip's M_x is 0.977 of the beam's at all 512 points, laminate theory's ratio on the resultants misses the solve's at all 640 points, and the strip's chosen ratio no longer equals its verifying solve's.
- `cd api && uv run pytest -q tests/test_theory.py`: 14 passed in 0.76 s; Section 16's seven sections are of the subject "part".
- `uvx ruff@0.17.5 check .`: all checks passed.

Measured in this development container on 2026-12-04: 4 processors and 15 GiB with no swap; CalculiX 2.21 as in ADR-0170. The part is the product's example wing (`product_wing`, 9 surfaces: the skins W1 to W4 in region R1, the ribs W5 to W9 in R2), each region [0/45/-45/90]s of IM7/8552 0.18288 mm thick to start, its root clamped and 8 kPa on its lower skin; the design is a strength ratio of 1.5 by maximum stress, IM7/8552 of the same ply, the four angles, under the hosted ceiling of 30,000 elements of 8 plies and no size given. The time is `design_part`'s, from the check to the answer; a round is its solve (CalculiX and the read of its answer) and its sizing. The memory is the peak resident size of our process and of CalculiX, and for 32 plies of the whole process tree, sampled every 0.2 s:

| Most plies | Ceiling | Size | Elements | Across the narrowest wall | Check and mesh | Round 1 | Round 2 | Round 3 | Total | Our process | CalculiX | Process tree |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 16 | 23,455 | 9.6 mm | 22,986 | 3.1 | 8.6 s | 97.5 + 1.6 s | 122.9 + 2.2 s | 108.5 + 1.7 s | 343.2 s | 1.91 GiB | 4.49 GiB | not sampled |
| 32 | 13,407 | 13 mm | 12,940 | 2.3 | 5.3 s | 47.8 + 1.0 s | 57.7 + 1.1 s | 50.9 + 0.9 s | 164.6 s | 1.11 GiB | 2.43 GiB | 2.76 GiB |
| 48 | 8,085 | 17 mm | refused | under 2 | | | | | | | | |
| 64 | 5,280 | 21 mm | refused | under 2 | | | | | | | | |

- Both designs settle on their third solve to the same layups: the skins (R1) from 8 plies at a ratio of 1.07 to 12 plies in sizing 1, back to 10 in sizing 2 as the stiffer skins drew their load, and [45/-45/0/90/0]s, 10 plies, verified at 1.608 (16 plies) and 1.647 (32), at W2 ply 4 (90 degrees) in transverse tension; the ribs (R2) [45/-45/0/90]s, 8 plies, verified at 11.84 and 11.66. The walls weigh 5,554 g, from 4,474 g. `designed`.
- Of a round's solve on the wing at 16 plies, CalculiX took 74 to 82 s and the read of its answer 23 to 40 s; a sizing took 2 s. The time is the solves'.
- A design allowed 48 or 64 plies is refused for the wing before meshing: within the ceiling for that stack the size would leave its narrowest wall (29.7 mm) under 2 elements across.
- Laminate theory on the solve's resultants agrees with the solve's lowest ratio of a region to 5e-5 on the wing's skins and to 1.1 % on its ribs (`on_resultants` beside `lowest_strength_ratio` in each round: 12.24 against 12.37 in the second round at 32 plies), the ribs at a ratio near 12.
- The wing's first run kept every solve in memory: 376.4 s, our process 1.95 GiB; the run above keeps only the last.
- The hosted solver's time and memory are UNVERIFIED: no design has run on the hosted tier. Three solves of the wing at 16 plies took 343 s here, and a fourth would take about 125 s more, within the 600 s budget and the queue's 720.
- The fully stressed design loop, resultants to stack to re-solve until nothing changes, is the classic sizing of aerostructures (UNVERIFIED for any one source here: no source was read for this record); that it is not proven to give the lightest part where regions share their loads is said in theory Section 16.6.

## Consequences

- Slice 5b starts `python -m anisotropy_fea.part_design` as slice 4a starts `part_job` (ADR-0170), with the same environment and conventions, and reads `outputs.part_design`. Its request needs a design that names its target, material, ply thickness and most plies: the planner or the page must ask the engineer for them, or state them in its plan.
- A design's mesh is made for its thickest stack allowed, so the more plies allowed, the coarser the mesh: the wing at 32 plies is meshed at 13 mm, 2.3 elements across its narrowest wall, and at 48 or 64 it is refused. The element size and where it came from are in the part-result.
- The ceiling is held for the thickest stack while the solves carry the plies chosen, so CalculiX's memory stays well under the solver's 8 GiB (4.49 GiB at 16 plies, the most measured); time, not memory, is a design's limit, held by `BUDGET_S`.
- Of each round on the wing, a quarter to a third is the solve's read of its answer (`part_solve.read_answer`); making it faster would shorten every design.
- A region thinner than its start may buckle where it did not, and nothing checks it; the answer says the strength ratio alone.
- The family is one stacking per mix of angles: a stack of the same plies in another order is never tried, so a region may get more plies than the best order would need.

## How we will know it was wrong

- A hosted design is stopped by the queue's 12 minutes, or its budget stops it before its layups settle on more than one part in ten: lower the ceiling for a design, or make the solve's read of its answer faster.
- A designed region falls short in its verifying solve where its sizing met the target ("the solve's ply stresses differ from laminate theory's"): the resultants do not carry the state the plies see there.
- The layups of a part do not settle in three sizings, two stacks taken in turn: the loop needs a move limit or damping.
- A region's choice, solved stack by stack (option 2) on a public test part, is not the lightest of the family that reaches the target.
- Engineers ask for ply drops within a region, a taper between regions, or a buckling or stiffness target before they ask for anything else of the design.

## Amendment 1, 2026-12-08 (a layup is sized on the readings that verify it: our shell's edges as well as its Gauss points; a lowest beside a point with no finite value said not known from this model; confirmed by the founder)

**Context.** Since the part flow answers on our own shell ([ADR-0182](ADR-0182-a-parts-walls-are-solved-on-our-own-shell-set-in-each-elements-axes-six-freedoms-a-node-the-drilling-rotation-tied-by-a-penalty-so-curved-and-joined-walls-keep-laminate-theory.md) amendment 4), a part's lowest strength ratio is read at its Gauss points and at its edges, carried there from the elements behind them: a free edge's corners (amendment 3), a hole's sides (amendment 8) and, since amendment 14, a clamped edge's sides. The design still sized every region on the resultants at the Gauss points alone, so its sizing and its verifying solve read different places: on the strip clamped at its root and bent, the chosen stack's ratio on the sizing's resultants was 2.1645 and the verifying solve's 2.0309 at the root, 6.6 % apart. The design stayed on the safe side there, because it judges `designed` on the verifying solve, but a region could be sized to the target and then fall short in its own verification, and "How we will know it was wrong" names exactly that ("a designed region falls short in its verifying solve where its sizing met the target"). The same reading must print the answer and feed the design.

**Options.** (1) Keep the Gauss points and let the verifying solve catch the difference: rejected, the sizing chooses on a reading the answer does not give, and a region can be sent round the loop again for it. (2) Read the edges into the resultants only where a clamped edge lies: rejected, the free edges and the holes' sides are read by the answer too. (3) Take every place the answer reads at an edge into the resultants, each place a row of its own after the elements' points, and seed the screen with every row's lowest ratio in the solve: chosen.

**Decision.** Option 3, confirmed by the founder on 2026-12-08 ("Yes, merge it", on merging a part's layup sized at the same places its answer reads). `part_shell.read_our_answer` keeps the ply faces it reads at the edges (`part_solve.Solved.edges`, each place read numbered by `point`); `part_design.resultants(solved, edges=True)` takes them through the plies' thickness as it takes a Gauss point's, a row each, `point` -1 less the place's index, and `Resultants.lowest` gives every row's lowest ratio in the solve, the screen's seed. A round's start ratio and its solve's ratio (`rounds[].regions[].lowest_strength_ratio`) are read over the same rows, so they are the answer's own. A repair (ADR-0175) still reads the Gauss points alone (`resultants(solved)`), as before. A region whose lowest in the verifying solve lies beside a point where the model's stress has no finite value (ADR-0182 amendment 14) keeps its number, and the design says so as the solve does: `regions[].not_known` is the wall's `not_known`, the design's sentence adds "the lowest strength ratio of R1, on W1, is not known from this model: it lies beside a point force, where the stress has no finite value", and the page's line for the region says where, in the solve's words (`lib/part-design.ts` `whereWords`). Theory Section 16.1 and 16.6.

**Limits.** A lowest beside such a point is still the reading sized and verified: it falls as the mesh is refined, so the design meets the target there on a number the model cannot settle, and says so rather than sizing elsewhere. CalculiX's shell, kept as the twin, reads no edges, and a design on it sizes on the Gauss points as before.

**Evidence.** Measured 2026-12-08 (`cd fea && uv run pytest -q tests/test_part_design.py`):

- The bent strip at 26 N is designed to 12 plies as before; the last sizing's ratio of its chosen stack is now the verifying solve's lowest, 2.0309 at the root (x = 0), to 1e-5 (2.1645 on the Gauss points before).
- On our shell the strip's edge rows join the resultants after the Gauss points, each place read once; laminate theory on every row gives the solved layup the solve's own ratio to 1e-5; the lowest of every row is the answer's lowest (37.1975 at 1 N), where the Gauss points alone read 1.3 % higher. At the root the edge rows carry the beam's moment, -F L / b, on the width's mean to 0.4 %, 2.1 % more in the middle and 3.1 % less beside the free edges, where the clamp holds the plate's curvature across.
- The strip pinned at one end and simply supported at the other, its plies at 0 and 90 degrees, pushed at its middle by a point force, is designed with its lowest beside the force: the design sizes and verifies on the same reading (2.0879, to 1e-5), names it not known from this model and says why.
- The product's example wing designed as the page's example asks (8 kPa on its lower skin, a strength ratio of 1.5, at most 16 plies, 7.4 mm elements on our shell; `fea/tests/part_library.py` `product_wing`, the request of `tests/fixtures/part-page/part-design-wing-done.json`): the same layups and mass as before, the skins (R1) [45/-45/0/90/0]s at 1.6103 and the ribs (R2) [45/-45/0/90]s at 11.842, the walls 5,554 g from 4,474 g. It takes three solves where it took two (105.5 s against 70.9 s here): sized on the edges as well, the first round chose 12 plies for the skins, and the loads 12 plies drew brought them back to 10. The skins' lowest lies on W2 1.6 mm from the clamped root beside the joint of its spar (W3) and rib (W5), where the solve already said it is not known from this model (ADR-0182 amendment 14); the design now says so too.

## Amendment 2, 2026-12-22 (a question about the design is answered from the design; not yet confirmed by the founder)

**Context.** An answer step after a design was asked of the design's verifying solve alone, which holds no layup. "Which layup did you choose?" was answered "This is not answered from the result yet", beside a design that had just chosen one.

**Decision.** `designPlanAnswer` (`lib/part-design.ts`) answers a question about the layup, the number of plies, the walls' mass or the target from the design's own answer: each designed region's walls, its layup and plies, what it had before, and whether the design reached its target or fell short, with why. Any other question is asked of the verifying solve, as before. A question that names a result before a layup ("what stress is in the laminate", "where does the layup fail first") is a question about the result.

**Evidence.** `npx tsx --test tests/part-design.test.ts`, on a design that reached its target, one that fell short and one of a single region.
