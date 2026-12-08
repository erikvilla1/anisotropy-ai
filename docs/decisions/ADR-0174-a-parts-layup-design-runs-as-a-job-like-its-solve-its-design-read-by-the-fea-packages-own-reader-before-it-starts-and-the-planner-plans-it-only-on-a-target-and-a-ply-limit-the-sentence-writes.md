# ADR-0174: A part's layup design runs as a job like its solve, its design read by the fea package's own reader before it starts, and the planner plans it only on a target and a ply limit the sentence writes

- Status: Proposed
- Date: 2026-12-04
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7 of the general part agent) | Drafted by: Claude Code
- Related: [ADR-0173](ADR-0173-a-parts-layup-is-designed-region-by-region-from-the-resultants-its-walls-carry-the-lightest-stack-of-a-rule-abiding-family-that-reaches-the-stated-strength-ratio-solved-again-until-it-settles-and-verified-by-the-last-solve.md) (the design and its contract), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (a part's solve as a job, amendment 1: its environment), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (the part planner, amendment 1: its lines), [ADR-0172](ADR-0172-a-part-is-worked-on-a-page-of-its-own-its-step-file-held-in-the-pages-memory-each-wall-drawn-by-role-every-sentence-planned-in-the-chat-and-one-approval-that-sets-it-up-and-solves-it.md) (the part page), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup's check), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the planner), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) amendment 14 (the bank), [ADR-0003](ADR-0003-reject-invalid-input.md), `api/src/anisotropy_api/main.py` (`/v1/part-designs`), `api/src/anisotropy_api/coupon_jobs.py`, `api/src/anisotropy_api/part_planner.py`, `api/src/anisotropy_api/part_services.py`, `fea/tools/studio_tool.py` (`part-setup`), `fea/src/anisotropy_fea/part_design.py` (`read_design`), risk R-11
- Area: api, assistant, fea

## Context

- Slice 5a built a part's layup design (ADR-0173): `python -m anisotropy_fea.part_design request.json --out DIR --result outcome.json --progress progress.json` takes the STEP file, its map, a ready setup and `design {target_strength_ratio, material, dataset?, ply_thickness_mm, most_plies, angles_degrees?, regions?}`, solves and sizes up to four times and answers `anisotropy.part-design.v1`. Slice 5b makes it reachable: the API starts it, and the part planner plans it from a sentence. Slice 5c (the page) is built at the same time on the coordinator's brief of 2026-12-04 for 5b.
- A part's solve already runs as a job (ADR-0170): its STEP file and request beside the row, never in it, removed however the run ends; started with an allowlisted environment and none of the service's keys (amendment 1); its setup checked first by the fea package's own check in a process of its own (`LiveSolver.check_part_setup`, the studio tool's `part-setup`), 422 and no job when not ready.
- The API's environment has the engine and no fea package; the studio tool runs in the fea environment.
- The part planner (ADR-0171) plans setup changes, the server's check, one solve and answers; its catalog listed `layup_design` as not available. Every value a step takes is a number the sentence writes, with its unit beside it, converted by fixed tables.
- A design's target is a lowest strength ratio, the factor on the stated loads at which the first ply fails (ADR-0173). Engineers also say safety factor, margin of safety or reserve factor; a margin of safety is not the same number as a strength ratio, and a safety factor is often a factor on the loads.

## Options considered

How the design is started:

1. **A route of its own run synchronously.** Rejected: a design of the product's wing took 165 to 343 s here (ADR-0173).
2. **A job of its own kind through the queue, mirroring a part's solve (chosen).** Kind `part_design`, the tool `anisotropy_fea.part_design`, the same inputs beside the row, the same allowlisted environment, the same per-person limits and timeout. The worker and the image need nothing new: the queue names a job, and the solver runs whatever kind its row names.
3. **A flag on `POST /v1/part-solves`.** Rejected: the answer, the stages and the record differ, and a page polling a solve would have to tell the two apart.

Where a design is judged before a job starts:

4. **A copy of the fea reader's rules in the API.** Rejected: two readers drift, and the API has no fea package to hold them to.
5. **No check; the job refuses it.** Rejected: an engineer waits for a solver to learn a typing error, and a slot of the day's jobs is spent.
6. **The fea package's own reader, in the setup check's process (chosen).** The studio tool's `part-setup` takes an optional `design` beside the map and setup and answers it read (`part_design.read_design` and its family of stacks, `candidate_stacks`) or refused in the reader's own sentence. The route asks it once with the setup's check. A design's optional key given as null is read as left out, since the plan the page sends writes every key.

How the planner reads a target:

7. **Any number the model gives.** Rejected: "a safety factor of 1.5" would be designed to a strength ratio of 1.5 without anyone deciding so.
8. **A safety factor, margin or reserve factor converted by a rule.** Rejected: a margin of safety is the strength ratio less one only for some definitions, and a safety factor is often a factor on the loads; any rule decides for the engineer.
9. **Only a number the sentence ties to the words strength ratio; otherwise one question back in the server's words (chosen).** The same for the most plies: only a number the sentence ties to at most, no more than, up to or a maximum.

Where the plan's step keeps the design:

10. **In the step's `change`**, as a repair's sweep keeps its request. Rejected for the contract with slice 5c, whose brief names a key `design`.
11. **A key `design` on the design's step alone (chosen),** left out of every other step's answer, so no other kind's contract changes.

## Decision

Options 2, 6, 9 and 11.

- **The job.** `POST /v1/part-designs` takes `{file_base64, part_map, setup, design, element_size_mm?}`, read with the part solve's body limit before it is parsed. The map, the setup and the design go to the setup's check in one request; a setup that is not ready is answered 422 as `/v1/part-solves` answers it (`{state, problem, check}`), and a design the reader refuses 422 with `{state: "design refused", problem: <the reader's sentence>, check}`; no job starts. A ready one is queued as a job of kind `part_design` (202, `Location`). `GET /v1/part-designs/{id}` answers `PartDesignOutput`, the fields of `PartSolveOutput`, `result` the `anisotropy.part-design.v1` document and `stages` the design's nine. The job is given `part_solve_environment()` alone; its STEP file and request (`{step, part_map, setup, design, element_size_mm?}`) go beside the row and are removed however it ends (`forget_inputs`, `forget_ended`). The element ceiling and the 600 s budget are the design's own; the job's timeout is the queue's. The run record keeps a receipt: the file's size and SHA-256, the digest of the map and setup, the digest of the design, the element size, the counts of walls and regions, and, done, what the design came to (`designed` or `fell short`), its solves, whether its layups settled, its elements and seconds; never a layup, a strength ratio or a mass of the part.
- **The catalog.** `layup_design` is available.
- **The planner's step.** A tool `design`: the model copies the target, the most plies, a material, a ply thickness with its unit, the angles and the walls as the sentence writes them; the server checks each:
  - the target is taken only as a strength ratio the sentence writes ("a strength ratio of at least 1.5", "lowest strength ratio 2"), from 1 to 100; a safety factor, margin or reserve factor is asked back once in the server's words for the lowest strength ratio, and a sentence with no target is asked back once;
  - the most plies only as the sentence writes them ("at most 32 plies", "no more than 24 plies"), a whole number from 2 to 64, else asked back once;
  - the material the sentence names, else the one every ply of the designed regions holds in the setup the plan leaves, said so ("IM7 / 8552, the layup's material now"); more than one, or none, asked back once; a material with no strengths is not designed;
  - the ply thickness the sentence writes with its unit, else the library's ply, said so; a material with no ply in the library asked back once;
  - the angles as the sentence names them (0, 45 as ±45, 90), else all four, said so;
  - the walls the step names mapped to the regions of the setup the plan leaves: a region is designed only when every one of its walls is named, and a named wall that shares its region with one not named is asked back once, naming both; no wall named designs every region, said so.
  - A design needs a ready setup: setup steps may come before it, then the server's check, then the design; a design stands in place of a solve (its last solve verifies it), so a plan never holds both; answers may follow it. Its line says the target, material, ply, angles and plies, then the solve's basis and that a region made thinner is not checked for buckling.
  - The step: role `Solver`, tool `design`, `regions` the walls, `change` null, and `design` the ADR-0173 object the page sends (`target_strength_ratio`, `material`, `dataset` null, `ply_thickness_mm`, `most_plies`, `angles_degrees` or null, `regions` as the setup's region ids or null when the sentence names no wall).
  - It is the page's to carry and report, as the solve: `/v1/part-plans/{id}/steps/{n}` takes the requester's own part-design job and is done only once that job is.
- The API changes no setup: the page applies the design's `setup` (slice 5c).

## As built (2026-12-04)

- **The fea side.** `fea/tools/studio_tool.py` `part-setup` reads `{part_map, setup, design?}` (`part_setup.read_request_with_design`) and, with a design, answers `design: {state: "read", target_strength_ratio, material, dataset, named, ply_thickness_mm, most_plies, angles_degrees, angles_stated, regions, regions_stated, stacks}` or `{state: "refused", problem}`. `part_design.read_design` reads `dataset`, `angles_degrees` or `regions` given as null as left out; a required key given as null is still refused.
- **The job.** `api/src/anisotropy_api/coupon_jobs.py`: `PART_DESIGN`, `part_design_command()`, `CouponJobs.start_part_design`; `forget_inputs`, `forget_ended`, the environment and the input fetch take both kinds of a part's job (`PART_KINDS`). `api/src/anisotropy_api/main.py`: `POST`/`GET /v1/part-designs`, the solve's route helpers shared (`_read_part_job`, `_checked_for_a_part_job`, `_start_part_job`, `_part_job_output`). The schemas are `PartDesignRequest`, `PartDesignReceipt` (`design_sha256` beside the solve's receipt) and `PartDesignOutput`.
  - A design refused: 422 `{state: "design refused", problem, check}`. A checker that reads no design (an fea package older than this record): 503 "The design could not be read here", and no job.
  - The run record of a design: `{state: "done", design: "designed" | "fell short", walls, regions, solves, settled, elements, seconds, job_id}`.
- **The planner.** `api/src/anisotropy_api/part_planner.py`: `design` in `TOOLS`, `RUNS = ("solve", "design")`, `REPORTED` with both. `_design_read` holds the values to the sentence; `design_question`, `_design_choice` and `not_ready_question(check, "design")` ask back; `design_line` and `design_request` make the step. `part_services.py`: the layup design is available. `assistant.py`: `PART_PLAN_SYSTEM` holds the design's rules.
  - The check's line before a design is "Check the setup before the design".
  - The step's `regions` are the walls designed. Its `design.regions` is null when the sentence names no wall, so the design's answer says the regions were not stated; otherwise it holds the region ids of the setup the plan leaves.
  - `angles_degrees` is null when the sentence names no angle, and "45" is the pair +45 and -45.
  - `PlanStep` holds `design` on the design's step alone; its serializer leaves the key out of every other step.
- **Differences from the decision.**
  - A design step whose words name a wall but that names none is refused, so it never designs every region by mistake.
  - A ply limit below the thinnest stack of the angles allowed (two plies for each angle, ±45 counted as two) is asked back. `part_design.candidate_stacks` finds no stack there: at 0, ±45 and 90 it refuses 2, 4 and 6 plies and finds one stack at 8.
  - The question for the most plies ends with its question: "The most plies is the thickest stack the design may choose, and it sets the mesh: at most how many plies may a region have?"
  - "SF" and "FoS" are read as a safety factor, "RF" as a reserve factor.
  - The step-report route answers a design reported with another of the requester's design jobs "The plan's design is job …; this report names another."
- **Fixtures for the page (slice 5c).**
  - `tests/fixtures/planner/part-plan-design.json`: the check and the design of W1 to W4 on the wing the page holds set up.
  - `tests/fixtures/planner/part-approve-design.json`: the design planned and the plan running after the approval.
  - `tests/fixtures/planner/part-plan-design-question.json`: the most plies asked back.
  - `tests/fixtures/part-page/part-design-running.json` and `part-design-done.json`: a real design of the fea library's public skin panel, clamped at x = 0 and pulled with 2 kN at x = 200, designed to a strength ratio of 12 with at most 16 plies. It chose [45/-45/0/90/0]s and verified it at 12.98 in its last solve, in about 10 s here.
  - `tests/fixtures/planner/part-plan-unavailable.json` is now the repair's, since the layup design is available.
- **After the first real-model check (2026-12-04).** Run 47275495837 got no answer at all: every request to the model was refused, because the design's three arguments, each nullable, took the answer's schema to 17 parameters of a union type, and the API's structured outputs take at most 16 over a schema (and at most 24 optional ones; https://platform.claude.com/docs/en/build-with-claude/structured-outputs, "Schema complexity limits"). The scripted model of the API tests could not see it. So `target` and `most_plies` are plain strings and `angles` a plain list, empty where a step takes none (`EMPTY_ARGS`), the reader takes an empty string as none, and the system words say so: 14 unions, as before this record. `api/tests/schema_limits.py` counts both limits, and the part, coupon, plate, wing and repair planners' schemas are each tested against them.
- **After the rerun (run 47278753792 on 23e612b: 21 asked, 18 hold, 3 weak, none failing).** A question back for the target keeps the ply limit and the angles the sentence wrote ("..., with at most 24 plies as the sentence writes?"), as ADR-0171 amendment 1 keeps what was read beside a question; a choice between two stated ratios is unchanged. The bank's judge for "tell me which layup it chose" now says the plan can only plan that answer, which the design's result gives after the approval.

## Why (evidence)

- `cd api && uv run pytest -q tests/test_part_designs_api.py tests/test_part_solves_api.py`: 29 passed (2026-12-04). The design's route runs its job through the queue; the job is given the allowlisted environment alone; the STEP file and the request beside it are removed once it ends done, refused, crashed, timed out, swept or stopped; a setup not ready and a design refused are 422 with no job; a solve's id is not a design's. The real-tools test drives the public skin panel with Gmsh and CalculiX and holds the real reader's refusals ("The design's regions name R9, which is not a region of the setup.").
- `cd api && uv run pytest -q tests/test_part_planner.py tests/test_part_plan_questions.py`: 143 passed; `tests/test_part_plans_api.py`: 18 passed (2026-12-04).
  - A safety factor, a factor of safety, FoS, SF, a margin of safety, a reserve factor and an RF are each asked back, never designed.
  - A missing target or ply limit, two targets, a ply limit below the thinnest stack, a shared region, two materials and a material with no ply in the library are each asked back.
  - Fourteen refusals of a design step carry the server's own reasons.
  - The plan's design step is reported only with the requester's own part-design job, and done only once that job is.
- `cd fea && uv run pytest -q tests/test_part_design.py tests/test_part_job.py tests/test_part_setup.py`: 141 passed (2026-12-04).
- A design's family of 64 plies at all four angles, 1050 stacks, was read in 0.64 s here (`read_design` and `candidate_stacks`, 2026-12-04).
- A break on purpose: the planner made to take a number the sentence does not tie to the words strength ratio as the target. `tests/test_part_planner.py` then failed 7 tests, one for each of the seven safety-factor sentences, each designed instead of asked back. The rule was restored and the 143 tests passed again.
- The whole API suite: 1764 passed, 3 skipped, and `test_cost_reader.py`'s second-password test deselected, since the local Postgres accepts any password. `npm test`: 829 tests, 828 pass, 1 skipped, 0 fail; `npm run typecheck` exits 0; `uvx ruff@0.17.5 check .`: all checks passed (2026-12-04).
- The hosted solver's time and memory for a design are UNVERIFIED, as in ADR-0173.

## Consequences

- A design costs one of the day's jobs and a solver for up to ten minutes; the hosted solver's time and memory for a design are UNVERIFIED (ADR-0173).
- The page sends the step's `design` and the setup the approval answered, unchanged; the design's region ids are those of that setup, which the approval makes again on the plan's `base` as the plan did.
- An engineer who writes a safety factor is asked once more; the plan never decides what it means.
- The setup check's process now loads the design reader when a design is sent; a design's family of 64 plies took 0.64 s here.

## How we will know it was wrong

- Engineers answer the question back on a safety factor with the same number more than half the time: the words should say what the number becomes.
- A design the route accepted is refused by the job for its values (not for the part's mesh or time): the two readers drift.
- A hosted design stops at the queue's 12 minutes (ADR-0173's trigger).
