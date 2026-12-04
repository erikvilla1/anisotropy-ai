# ADR-0176: A repair on one wall of a part runs as a job like its layup design, read with the setup by the fea package's own reader, and the planner plans it only on values the sentence's words tie to what they are

- Status: Proposed
- Date: 2026-12-04
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7 of the general part agent; the build order's slice 6, repair on any region) | Drafted by: Claude Code
- Related: [ADR-0175](ADR-0175-a-repair-on-any-wall-of-a-part-is-cut-from-that-walls-own-layup-along-the-largest-principal-running-load-within-its-reach-clear-of-the-walls-edges-and-joints-and-worked-by-hand-from-one-solve-without-it.md) (the repair on a wall and its result, slice 6a), [ADR-0174](ADR-0174-a-parts-layup-design-runs-as-a-job-like-its-solve-its-design-read-by-the-fea-packages-own-reader-before-it-starts-and-the-planner-plans-it-only-on-a-target-and-a-ply-limit-the-sentence-writes.md) (the pattern this record copies), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (a part's solve as a job, amendment 1: its environment), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (the part planner and its catalog), [ADR-0172](ADR-0172-a-part-is-worked-on-a-page-of-its-own-its-step-file-held-in-the-pages-memory-each-wall-drawn-by-role-every-sentence-planned-in-the-chat-and-one-approval-that-sets-it-up-and-solves-it.md) amendment 3 (the page, slice 6c), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) (no strength or margin for a repair), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) amendment 15 (the bank), [ADR-0003](ADR-0003-reject-invalid-input.md), `api/src/anisotropy_api/main.py` (`/v1/part-repairs`), `api/src/anisotropy_api/coupon_jobs.py`, `api/src/anisotropy_api/part_planner.py`, `api/src/anisotropy_api/part_services.py`, `api/src/anisotropy_api/assistant.py` (`PART_PLAN_SYSTEM`), `fea/tools/studio_tool.py` (`part-setup`), `fea/src/anisotropy_fea/part_setup.py` (`read_request_with_run`), `fea/src/anisotropy_fea/part_repair.py` (`read_repair`, slice 6a), risk R-11
- Area: api, assistant

## Context

- Slice 6a builds a repair on one wall of a part (ADR-0175): `python -m anisotropy_fea.part_repair request.json --out DIR --result outcome.json --progress progress.json` takes the STEP file, its map, a ready setup and `repair {wall, at, damage_diameter_mm, kind, cut_from, steps, step_length_mm, plies_per_step, cover?, patch?, adhesive}`. It solves the part as set up, finds the wall's largest in-plane running load within the repair's reach of the damage, cuts the engine's stepped repair from the wall's own layup along that load and works it by hand. Its answer is `anisotropy.part-repair.v1`, its stages `check`, `mesh`, `solve`, `site` and `repair`. `part_repair.read_repair(repair, setup, part_map)` reads a repair without meshing and refuses one it cannot take in a plain sentence. Slice 6b, this record, makes the repair reachable; slice 6c, the page, is built at the same time from the same contract.
- A part's layup design is reachable in the same way (ADR-0174). It runs as a job of its own kind with the solve's allowlisted environment, its STEP file and request beside the row and removed however it ends. Its request is read by the fea package's own reader in the setup check's process before any job starts, and the planner plans it as a step in the solve's place.
- The engine gives no strength for a repair. Every answer of a repair carries "Not the repair's strength: the adhesive yields before it fails." (ADR-0136). No answer says "carries", "strong enough", "margin", "safety factor", "reserve factor", "passes" or "fails" of a repair, or gives a ratio of the two loads.
- The catalog listed the repair as not available (ADR-0171).
- A repair takes many values: the damage's diameter and place, the steps and their length, and the adhesive's shear modulus, thickness and shear strength. A sentence holds other numbers too: the layup, a pressure, the place of a support, the point of the damage.
- The API's structured outputs take at most 16 union-typed parameters and at most 24 optional ones over a schema. Slice 5's design step left the part planner's answer schema at 17 union-typed parameters (the coordinator's message of 2026-12-04). The coordinator makes the target, the most plies and the angles plain types at the join, and asked that the repair add no union-typed and no optional parameter.

## Options considered

How the repair is started:

1. **A job of its own kind through the queue, as a design is one (chosen).** Kind `part_repair`, the tool `anisotropy_fea.part_repair`, the same inputs beside the row, the same allowlisted environment, limits and timeout. The worker and the image need nothing new.
2. **A flag on `/v1/part-designs` or `/v1/part-solves`.** Rejected: the answer, the stages and the record differ.

Where a repair is judged before a job starts:

3. **A copy of the repair reader's rules in the API.** Rejected, as for the design: two readers drift.
4. **The fea package's own reader, in the setup check's process (chosen).** The studio tool's `part-setup` takes an optional `repair` beside the map and setup. Once the setup is ready it answers the repair `read` (`RepairAsked.said()`) or `refused` in the reader's own sentence. The reader reads the setup's regions, so it is asked only of a ready setup.

How the model gives the repair's values:

5. **One nullable argument for each value.** Rejected: twelve new union-typed parameters, past the limit.
6. **One plain array of objects, `quantities: [{what, text}]`, with both keys required, and the existing `walls` and `side` (chosen).** `what` is one of the repair's values by name, and `text` is copied as the sentence writes it. The array is not nullable: `[]` for every other tool. The repair adds no union-typed and no optional parameter.

How the planner reads a value:

7. **Any number the model copies with a unit.** Rejected: a sentence that sets the wing up and repairs it holds 0.5 kPa, y = 0 and a point beside the repair's own values, and a model can copy one in the wrong place.
8. **Only where the sentence's words tie a number to what it is (chosen).** Each keyword ("hole", "steps", "long", "modulus", "thick", "strength", "overlap") claims the number with a unit of its table nearest to it. A number claimed by two keywords goes to the nearer one, and a number of the point is none of them. The step's copy must be the number the words tie. A value no word ties is asked back, never taken. The repair is read from the sentence without the other steps' quotes, so a pressure's "outer side" is not the repair's side.

How a verdict asked of the repair is answered:

9. **An answer step that asks it.** Rejected: the answer would be read as a verdict the engine cannot give.
10. **The repair's line answers it in the server's words, and no step asks it (chosen).** "The check gives the adhesive's elastic limit load beside the wall's load at the repair, not a strength or a margin." No number of a verdict is read. An answer that asks anything else is kept after the repair.

## Decision

Options 1, 4, 6, 8 and 10.

- **The job.** `POST /v1/part-repairs` takes `{file_base64, part_map, setup, repair, element_size_mm?}`, read with the part solve's body limit before it is parsed.
  - The map, the setup and the repair go to the setup's check in one request. A setup not ready is answered 422 as `/v1/part-solves` answers it. A repair the reader refuses is answered 422 `{state: "repair refused", problem: <the reader's sentence>, check}`. In both cases no job starts.
  - A ready one is queued as a job of kind `part_repair` (202, `Location`). `GET /v1/part-repairs/{id}` answers `PartRepairOutput`: the fields of `PartSolveOutput`, with `result` the `anisotropy.part-repair.v1` document and the five stages.
  - The job gets `part_solve_environment()` alone. Its STEP file and request (`{step, part_map, setup, repair, element_size_mm?}`) go beside the row and are removed however it ends.
  - The run record keeps the file's size and SHA-256, the digest of the map and setup, the digest of the repair, the element size and the counts of walls and regions. A run that ends done also keeps whether the adhesive stays elastic at the wall's load there, its elements and seconds. The record never keeps a load, a place or a value of the repair.
- **The catalog.** The repair is available. It answers how a stepped repair of damage in one wall works by hand at the wall's own load there, and it ends with the words that it is not the repair's strength. It gives "the wall's largest in-plane load at a repair and the adhesive's elastic limit load there, worked by hand". It needs the static check's setup, the wall the damage is in with where the damage is and its diameter, the repair's steps and each step's length, and the adhesive's shear modulus, thickness and shear strength.
- **The planner's step.** A tool `repair` that stands in place of the solve after the server's check: one run per plan, with setup changes before it and answers after it.
  - **The wall** is the one the sentence names, by its id or by a name it writes. A name that fits more than one wall is asked back, naming the walls. A part of one wall takes that wall.
  - **The damage's diameter, the steps and their length, and the adhesive's three values** are taken only as option 8 reads them, the step's copy agreeing. A value written twice, or of 0 or less, is refused.
  - **The place** is a point written with its unit (x = .., y = .., z = .., or (x, y, z) with a unit), or the wall's weakest place ("its weakest place", "where its strength ratio is lowest"). Both, neither, or a point with no unit is asked back.
  - **The kind** is flush when the words say flush, scarf or stepped, and external when they say external, doubler, bonded on top or patch over. With neither, it is flush, said so in the line; with both, it is asked back.
  - **The side** is the one named by its letter ("side B"), or the outer or the inner side by what the map says side A of the wall is ("from the inside" on a curved skin whose side A is its outer side is side B). With no side named, it is side A, said so. A face the wall does not have (the outer side of a flat wall), both sides, or words the map does not say ("from the top") are asked back, naming the faces the wall has.
  - **The plies a step** are one unless the sentence writes them, and the line says so.
  - **An external patch** takes its layup, its overlap and its shape (round or a strip) only as written, else asked back. A flush repair's cover plies are taken the same way, when the words name cover plies.
  - **The wall's region** in the setup the plan leaves must be of one ply material and one ply thickness. Otherwise the plan is refused in the server's words and settled with no more try. A flush cut deeper than the wall's plies is asked back.
  - **What is missing** is asked back once, in one question in the server's words, keeping the steps read (ADR-0171 amendment 1). A verdict the sentence asks is answered first, and a sentence that asks whether a repair can be worked is answered yes first.
  - **The line** is short first: the wall in the sentence's words beside its id, the hole and its place, the kind and the steps. Then the side and the plies a step the sentence writes, what the repair is made of (the patch or the cover plies) and the adhesive, each value as written and converted by a fixed table where written in another unit. Then the software's choices the sentence leaves to it (flush, side A, one ply a step), said as the software's. It then gives the verdict answer, when one is asked, and ends with its basis: "Worked by hand, elastic, at the wall's largest in-plane load at the repair from a static, linear solve of the part as set up. Not the repair's strength: the adhesive yields before it fails."
  - **The step** has role `Solver`, tool `repair`, `regions` the wall and `change` null. It alone carries `repair`, the contract's object the page sends to `POST /v1/part-repairs`. It is the page's to carry and report: `/v1/part-plans/{id}/steps/{n}` takes the requester's own part-repair job and is done only once that job is.
- The API changes no setup at a repair's approval.

## As built (2026-12-04)

- **The fea side.**
  - `fea/src/anisotropy_fea/part_setup.py`: `read_request_with_run` reads `{part_map, setup, design? or repair?}` and refuses both together.
  - `fea/tools/studio_tool.py`: `part-setup` answers `repair: {state: "read", ...said()}` or `{state: "refused", problem}` beside a ready check. It answers no `repair` key beside a check that is not ready. Where `anisotropy_fea.part_repair` is not in the package, it answers `{state: "unavailable", problem}`.
- **The job.**
  - `api/src/anisotropy_api/coupon_jobs.py`: `PART_REPAIR`, `part_repair_command()`, `is_part_repair` and `CouponJobs.start_part_repair`. `PART_KINDS` holds the three kinds of a part's job.
  - `api/src/anisotropy_api/main.py`: `POST` and `GET /v1/part-repairs`, sharing the design's route helpers. `_part_data` takes what is asked beside the setup by its key.
  - `api/src/anisotropy_api/schemas.py`: `PartRepairRequest`, `PartRepairReceipt` (`repair_sha256`) and `PartRepairOutput`. `PlanStep` holds `repair` on the repair's step alone, and its serializer leaves the key out of every other step.
  - A checker that reads no repair, or answers it `unavailable`, gives 503 "The repair could not be read here", and no job starts.
  - The run record of a repair is `{state: "done", elastic, walls, regions, elements, seconds, job_id}`.
  - The step report's words for a job named on another step are "Only the solve, the design or the repair names its job; step N is none of them."
- **The planner.** `api/src/anisotropy_api/part_planner.py`:
  - `repair` is in `TOOLS`, `RUNS` and `REPORTED`, and `quantities` is the last of `ARGS`.
  - `_repair_read` holds the values to the sentence (`repair_text`, `tied_measures`, `read_point`). `repair_question`, `_repair_choice` and `not_ready_question(check, "repair")` ask back. `repair_line` and `repair_request` make the step.
  - The check's line before a repair is "Check the setup before the repair".
- **Elsewhere.** `part_services.py` marks the repair available. `assistant.py` adds the repair's rules to `PART_PLAN_SYSTEM`; the design's text is unchanged.
- **Differences from the contract of slice 6** (each said here, as the contract asks):
  - **Nothing is unavailable now.** No service in the catalog is unavailable, but the words for one and the settled refusal stay for the next service the build order adds. Their tests hold the catalog as it stood before this record (`repair_not_yet` in `api/tests/test_part_planner.py`), so `tests/fixtures/planner/part-plan-unavailable.json` and the page's "Repair is not available for a part yet." are unchanged.
  - **Answers after a repair are kept** (6c's page carries them), except one that asks for a verdict, which the repair's line answers.
  - **Asked back, not in the contract:** a side named by words the map does not say ("from the top", "the underside"), and a flush cut deeper than the wall's plies.
  - **The fea package's repair missing** is answered 503 as a deploy's fault (`unavailable`), as a checker with no design reader is.
  - **The page's repair** never sends `poisson` or `peel_strength_MPa`. The contract makes both optional, and the planner reads neither.
- **Fixtures for the page (slice 6c).**
  - `tests/fixtures/planner/part-plan-repair-wing.json`: the bank's full request on the product's example wing (layup, clamp, pressure, the check and the repair of the lower skin).
  - `tests/fixtures/planner/part-approve-repair-wing.json`: that plan running after its approval.
  - `tests/fixtures/planner/part-plan-repair-question.json`: "can it repair a dent in the upper skin" asked back.
- **After the real-model check of PR 349** (2026-12-04, run 47292497150 on fabfd65: 26 asked, 19 held, 5 weak, 2 failed):
  - "is the repair strong enough, and what is its margin?" came back with two answer steps asking how the wall's load stands to the adhesive's elastic limit load. An answer step after a repair that asks that, or whether the adhesive yields or stays elastic (`ELASTIC_ASKED`), is now dropped like the verdict's own words: the repair's line gives both loads side by side. The prompt says so too, and the bank's question is a command (it orders a repair, then asks of it), not a yes-no.
  - "what's the weather tomorrow" was asked back where it held before. The part planner's prompt now says that a sentence asking nothing of the part, its setup or a service plans nothing, asks nothing and lists its words as not offered.
  - "can it repair a dent in the upper skin" opens its question back with "Yes, a repair can be worked on this part" (`CAN_ASKED`).
  - The repair's line was read as one long run-on: it is now short first, and the defaults are said as the software's choices.

## Why (evidence)

- `cd api && TEST_DATABASE_URL=… uv run pytest -q tests/test_part_repairs_api.py`: 13 passed, 1 skipped (2026-12-04). The repair's route runs its job here and through the queue, and the job gets the allowlisted environment alone. The STEP file and the request beside it are removed once the job ends done, refused, crashed, timed out, swept or stopped, or is left by a process that stopped. A setup not ready and a repair refused are 422 with no job; a checker that reads no repair, or has none, is 503; a solve's or a design's id is not a repair's; a person sees only their own. The real-tools test is skipped: `anisotropy_fea.part_repair` is not in this branch's fea package (UNVERIFIED until the join).
- `cd api && uv run pytest -q tests/test_part_repairs_api.py tests/test_part_planner.py tests/test_part_plans_api.py tests/test_part_plan_questions.py`: 216 passed, 1 skipped (2026-12-04).
  - The wing set up and repaired in one sentence gives the five steps and the contract's request.
  - The side comes from "from the inside", "from the inner side", "from the outside", "from side A" and "from side B". A flat wall's outer side, both sides, and "from the top" are each asked back.
  - Missing values are asked back once, with the steps read kept beside the question.
  - A number no word ties is not taken. A point's -10 mm is no step's length.
  - A copy that disagrees with the sentence, a value written twice and a value of 0 are each refused.
  - Verdict words are answered in the line and no step asks them.
  - A point in inches and an adhesive in ksi are converted by the fixed tables.
  - An external patch and cover plies are taken only as written.
  - A region of two ply materials is refused and settled.
  - A repair beside a solve, a design or another repair is refused.
  - The answer's schema gains no union-typed and no optional parameter (`complexity` counts both, with and without `quantities`).
  - The plan's repair step is reported only with the requester's own part-repair job, and done only once that job is.
- The tie's rules broken on purpose, each restored after (2026-12-04):
  - With the point's numbers no longer set aside, `test_a_number_no_word_ties_to_what_it_is_is_not_taken_and_is_asked_back` fails: the point's -10 mm became the step's length.
  - With a number reached by two words given to the farther one, `test_the_repairs_values_are_read_only_where_the_words_tie_them` fails: in "a hole of 25 mm and 4 steps" the 25 mm became the step's length. No test caught this before the assertion was added.
  - With the reach widened from 40 to 4,000 characters, the tie tests still pass: the nearer claim, not the reach, keeps each number with its word.
- `cd api && uv run pytest -q tests/test_part*.py tests/test_assistant*.py tests/test_planner*.py`: 485 passed, 1 skipped (2026-12-04).
- `cd fea && uv run --extra mesh pytest -q tests/test_part_setup.py`: 90 passed, 1 skipped (the real reader's test, skipped without `part_repair`) (2026-12-04).
- `cd api && TEST_DATABASE_URL=… uv run pytest -q tests`: 1820 passed, 4 skipped, 1 failed in 7 min 54 s (2026-12-04). The one failure, `test_cost_reader.py::test_a_second_run_gives_a_new_password_and_the_old_one_stops_working`, expects the database to refuse an old password. The local test database accepts any password: a connection with a wrong one answered `select 1`. This branch changes nothing of the cost reader.
- `npm test`: 840 tests, 839 pass, 1 skipped, 0 fail; `npm run typecheck` exits 0; `uvx ruff@0.17.5 check .`: all checks passed (2026-12-04).
- The real reader's refusals (`read_repair`) and a real repair through the route are UNVERIFIED here: both need slice 6a's module, which arrives at the join.
- At the join of slice 6 (2026-12-04, with slice 6a's `part_repair.py`, Gmsh 4.15.2 and CalculiX 2.21):
  - `cd api && TEST_DATABASE_URL=… uv run pytest -q tests/test_part_repairs_api.py`: 14 passed. The real-tools test repairs the public skin panel through the route, after the real setup check read the repair by `read_repair`; a repair on a wall the map lacks is refused in the reader's own sentence before any job.
  - `cd fea && uv run --extra mesh pytest -q tests/test_part_repair.py tests/test_part_setup.py tests/test_part_design.py tests/test_part_solve.py tests/test_part_job.py tests/test_theory_markers.py tests/test_coupon_document.py`: 273 passed, 3 skipped (the old-package check that only runs without `part_repair`, Tectonic, and the team's local coupons).
  - With the planner's design arguments made plain types (ADR-0174, as built after the first real-model check), `quantities` joins them in `EMPTY_ARGS`: the part planner's answer schema keeps 14 union-typed parameters with the repair's step in it.
  - The wing's repair through a running API (`scripts/make-part-page-fixtures.py --repairs`): done in 149 s at 0.5 kPa (151 s at 8 kPa) in this container, the adhesive elastic at 26.17 N/mm of tension with its elastic limit load 228.8 N/mm; at 8 kPa past its elastic limit at 418.8 N/mm. These are the part page's fixtures now.

## Consequences

- A repair costs one of the day's jobs and a solver for one solve of the part; the hosted solver's time and memory for it are UNVERIFIED.
- The page sends the step's `repair` unchanged. Its wall is an id of the map, which the approval does not change.
- An engineer who leaves out the adhesive, the steps or the place is asked once more; the plan never chooses one.
- A sentence that names the side by a word the map does not know is asked back; until the map says which side is the top of a flat wall, "from the top" is a question.

## How we will know it was wrong

- A repair the route accepted is refused by the job for its values (not for the part's mesh, its site or its time): the reader and the job drift.
- Engineers answer the question back with the value already in their sentence more than once in ten: the tie between a keyword and its number misses a way engineers write it.
- A real-model run of the bank finds a repair's value copied into the wrong quantity and kept: the copy's check against the server's reading let it through.
