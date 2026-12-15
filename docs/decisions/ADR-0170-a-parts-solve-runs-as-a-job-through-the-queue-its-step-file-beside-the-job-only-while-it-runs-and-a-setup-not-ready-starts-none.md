# ADR-0170: A part's solve runs as a job through the queue, its STEP file beside the job only while it runs, and a setup that is not ready starts none

- Status: Proposed
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7); Founder, 2026-12-14 (the decision card's "Build the job record, our jobs only", on amendment 4) | Drafted by: Claude Code
- Related: [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (the solve this runs), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup's check, run before a job starts), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0119](ADR-0119-a-wings-finite-element-check-runs-from-the-wing-workspace-as-a-background-job-like-a-coupon-run-and-sets-the-model-beside-the-hand-calculation.md) (a wing's check as a job, the pattern), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md) amendment 1 (a repair's ply run as a job), [ADR-0050](ADR-0050-coupon-jobs-through-the-api-run-the-tool-in-the-background-one-at-a-time.md) (coupon jobs; amendment 2, the store), [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) (the queue, the solvers, the per-user limits), [ADR-0104](ADR-0104-behind-the-sign-in-a-run-a-job-its-files-and-a-coupon-are-their-owners-alone-a-stranger-is-answered-as-if-there-were-none-and-the-local-api-narrows-nothing.md) (a stranger's 404), [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md) (a customer's file is not kept), [ADR-0026](ADR-0026-run-record-contents-and-startup-policy.md) (run records), [ADR-0001](ADR-0001-deterministic-engine.md), `fea/src/anisotropy_fea/part_job.py`, `fea/src/anisotropy_fea/part_solve.py`, `api/src/anisotropy_api/coupon_jobs.py`, `api/src/anisotropy_api/main.py` (`/v1/part-solves`), `fea/tests/test_part_job.py`, `api/tests/test_part_solves_api.py`
- Area: api, fea, hosting

## Context

- Slice 3 solves a part's surfaces in CalculiX (ADR-0169): `part_solve.solve` takes the STEP file, its part map and a setup that slice 2's check answers `ready`, and answers the part-result (`anisotropy.part-result.v1`). Only the studio tool's `part-solve` command runs it; the API does not. Slice 4 makes it reachable from the API, which slice 4b's agent tools call. The coordinating agent wrote the route contract on 2026-12-03: `POST /v1/part-solves` with `file_base64`, `part_map`, `setup` and optionally `element_size_mm`; `GET /v1/part-solves/{job_id}` answering `job_id`, `state` (queued, running, done, failed, stopped), `stage`, `stages_done`, `stages`, `message`, `run_id`, and `result` or `problem`.
- A solve takes seconds to minutes. Here a pinned plate of 8 plies took 6.5 s at 2,116 elements and 180 s at 40,000 (Why). `/v1/part-maps` and `/v1/part-setups` answer while the request waits, in a process of their own with a 30 s limit (`live.LIVE_TIMEOUT_S`), two at a time per API process.
- The API computes nothing (ADR-0001): it starts tools and reads their files. A wing's check (ADR-0119) and a repair's ply run (ADR-0141 amendment 1) are tool jobs of the coupon jobs. On the hosted tier the API's container files them in the jobs table, and the queue gives each to a solver container (ADR-0056). A solver container is standard-3 with 8 GiB (`wrangler.jsonc`), runs one job, and is stopped after 12 minutes (`worker/solver-queue.ts`, `JOB_TIMEOUT_MS`). Those jobs' input is a description small enough for the row's `inputs`. The solver cannot see the API container's disk: a coupon job's form travels through the store under the job's input key (`storage.input_key`).
- A part's input is a customer's CAD file of up to 5,000,000 bytes (`STEP_LIMIT_BYTES`), with a map and a setup of up to 5,000,000 bytes together. `/v1/imported-shapes` and `/v1/part-maps` read such a file in a folder of their own and keep none of it (ADR-0147, ADR-0167); their run records keep its size and SHA-256.

## Options considered

Where the STEP file waits and is read while the job runs:

1. **In the job's row**, as base64 in `inputs` or a column of its own. Pros: one write, and the solver reads it with the row. Cons: the row stays after the run with the job's status, so the file would outlive the run, against ADR-0147's rule that a customer's file is not kept. Removing it would mean rewriting a row the run record names, and every read of the jobs table (the list, the sweep, the per-user limits) would carry up to 6.7 MB of base64. Rejected.
2. **In the store under the job's input keys, for the run only (chosen).** The store already carries a coupon job's form to its solver this way. Pros: the row holds a receipt; the solver fetches the file as it fetches a form; the file is removed when the run ends, whatever its end, or when the row is stopped with no run to end it. Cons: a delete that fails leaves the file until the job is next read (Consequences).
3. **In the store, kept with the result.** Pros: the part could be solved again, or the result drawn on the part, without the file being sent again. Cons: it keeps a customer's file nobody asked us to keep. Nothing needs the file to read the answer, since the part-result names walls and edges by id. Rejected for now; a later slice that draws the result on the part would decide this with the founder.

How the API runs the solve:

4. **A synchronous route**, held open while a process solves, as `/v1/part-setups` is. Pros: no job and no polling. Cons: a solve of 10,000 elements took 34 to 79 s here, past the 30 s the live readers allow, and up to three minutes at 40,000. On the hosted tier the API's own container would solve it, beside every other request, where every other solve goes to a solver container. Rejected.
5. **The job queue, as a wing's check (chosen).** A tool job (`is_tool_job`) takes no gate and names no coupon. It has the same limits (one at a time here, the hosted tier's per-user limits), the heartbeat, the sweep, the per-job time limit, and a run record at its end. Pros: all of it exists and is tested, and slice 4b's tools poll a `Location` as the wing's page does. Cons: a solve waits for a solver, and the time limit and the container's memory bound the part's size (options 8 to 12).

Where the map and the setup go:

6. **In the row's `inputs`**, as a wing's description is. Rejected: they are read from the customer's file (its names, its sizes) and can be 5,000,000 bytes.
7. **Beside the file, in the job's `request.json` (chosen)**, removed with it; the row keeps their SHA-256.

The largest part a hosted job takes:

8. **No ceiling.** Rejected: a 40,000-element plate of 8 plies peaked at 7.2 GiB here and one of 25,600 elements and 32 plies at 9.8 GiB, and a container that runs out of memory ends with no answer.
9. **A ceiling on elements alone, at 10,000 (the first draft).** Rejected on review: it refuses parts of 8 plies that peak well under 8 GiB, such as the product's wing at 8.2 mm (29,855 elements, 5.45 GiB).
10. **A ceiling on elements alone, at 30,000 to 35,000.** Rejected: plies weigh as much as elements. 32 plies at 25,600 elements peaked at 9.8 GiB and 64 plies at 8,100 at 7.9 GiB, so no count of elements alone holds every laminate under 8 GiB without refusing thin ones that fit.
11. **Elements times (plies + 14), a fit of the first eight runs here.** Rejected: it put 64 plies at 8,100 elements at 5.2 GiB, and the run peaked at 7.9. CalculiX's memory grows with the square of the plies.
12. **30,000 elements of 8 plies or fewer, and for thicker laminates as many as CalculiX's estimated memory allows at that (chosen).** The estimate is the fit ADR-0064 amendment 5 made of CalculiX's peak on composite shells (`calculix.TWIN_MEMORY_FIT`: a + b plies + c plies² an element, times (elements / 20,000)^d), which every part solve measured here followed within 0.5 GiB, 64 plies and the product's wing included. It allows 23,455 elements of 16 plies, 13,407 of 32 and 5,280 of 64, each estimated at 5.1 GiB. The rule is checked from the part's area before it is meshed and again on the mesh before CalculiX, and a part past it is refused in the solve's own words, "give a larger element size". 35,000 at 8 plies was rejected: it measured 6.4 GiB, 1.6 GiB under 8 before the API's own process in the same container (ADR-0064 amendment 5 allows 0.5 GiB for it), so it would leave less than the 1.5 GiB asked.

What a solve the tool refused is called:

13. **`refused`, as a wing's check answers.** Rejected: the contract shared with slice 4b names `failed`.
14. **`failed`, with the sentence in `problem` (chosen).** The jobs table keeps its own state, `refused`; only the answer maps it.

## Decision

- A part's solve is a coupon job of the kind `part_solve`, run by `python -m anisotropy_fea.part_job` as a wing's check runs `anisotropy_fea.wing_check`. The tool calls `part_solve.solve` and adds nothing to its answer. It writes its progress after every stage (`check`, `mesh`, `solve`, `read`) and its outcome at the end: `done` with `part-result.json`, `refused` with the solve's own sentence, or `stopped` in words that name no folder.
- `POST /v1/part-solves` reads the body up to its limit before it parses it. It then checks the setup against the map exactly as `/v1/part-setups` does (`LiveSolver.check_part_setup`). A setup that is not `ready` is answered 422 with the check's state, a sentence and the check, and no job starts. A ready one is started (202, `Location`). `GET /v1/part-solves/{job_id}` answers the state, the stage and, once ended, the part-result, the sentence, or what to do after a stop.
- The STEP file (`part.step`) and the request (`request.json`: the map, the setup and the element size) go beside the job's row, never in it. With the queue they go to the store under `jobs/<id>/input/`, from which the solver fetches them; otherwise they go to the job's `input/` folder. Both are removed from the disk and the store as the run ends, whatever its end (`CouponJobs.forget_inputs` in `_finish`). A row stopped with no run to end it has them removed by whoever stops it (`CouponJobs.forget_ended`): the sweep of a job queued an hour or silent two minutes (`records.sweep_stale`), and the start of a local API that finds a job its stopped process left running (`records.stop_orphans`). The API's `GET` asks once more for a job read back `stopped`, in case a delete failed.
- The row's `inputs` and the run record keep a receipt: the file's size and SHA-256, the SHA-256 of the map and setup as checked, the element size, and the counts of walls and regions. A done run's record adds the state, the element count and the seconds; a refused or stopped run's record keeps the sentence. The file's name is not asked for.
- A hosted solve takes at most 30,000 elements of 8 plies or fewer (`part_job.MOST_ELEMENTS`), and fewer for thicker laminates, as many as CalculiX's estimated memory allows at 30,000 of 8 (`part_solve.most_elements_for`). The tool counts the elements from the part's area at the element size before meshing (`part_solve.expected_elements`), each wall weighed by its plies and area, and again from the mesh, each element by its plies, before starting CalculiX. A refusal past 8 plies names them.

## As built (2026-12-03)

- `fea/src/anisotropy_fea/part_solve.py`: `solve` gains `most_elements` and `on_stage`, plus `expected_elements`, `most_elements_for` (`CEILING_PLIES`, on `calculix.TWIN_MEMORY_FIT`) and `too_many_elements`. The tool's `part-solve` and the job read a request through one function (`part_job.read_request`).
- `fea/src/anisotropy_fea/part_job.py`: the job tool, `MOST_ELEMENTS` with its reason, and `STAGES`. `fea/docs/theory.md` 15.1 states the ceiling and its plies, with their code markers.
- `api/src/anisotropy_api/coupon_jobs.py`: the kind `PART_SOLVE`, `part_job_command`, `start_part_solve`, `_file_inputs` (to the store, removed again if the row cannot be written), `forget_inputs`, `forget_ended` (called by `sweep` and by the API's start), and the solver's fetch in `_solve_wing`. `api/src/anisotropy_api/records.py`: `sweep_stale` and `stop_orphans` return the id and inputs of each job they stop, read in the statement that stops it.
- `api/src/anisotropy_api/main.py`: the two routes, `_read_part_solve` (the body's limit before parsing), and the recorder's part solve. `api/src/anisotropy_api/schemas.py`: `PartSolveRequest`, `PartSolveReceipt`, `PartSolveOutput` and `PART_SOLVE_BODY_LIMIT`.
- The worker and the image are unchanged. The queue's messages name a job, not its kind (`worker/solver-queue.ts`), and a solver runs whatever kind its row names. The image already installs CalculiX 2.21 (`calculix-ccx`), the libraries Gmsh links (`libglu1-mesa` and others) and the fea environment with `--extra mesh` (`Dockerfile`, lines 23 to 53).
- **Beyond the contract.** The answer also states `started_at` and `finished_at`. A 422's `detail` is `{state, problem, check}`, so a caller gets every problem the check names.

## Why (evidence)

Tests, 2026-12-03, in this development container (CalculiX 2.21, Gmsh 4.15.2, PostgreSQL 16 for the API's database tests):

- `cd fea && uv run pytest -q tests/test_part_solve.py tests/test_part_setup.py tests/test_part_job.py tests/test_theory_markers.py tests/test_coupon_document.py`: 170 passed, 2 skipped in 113.24 s (Tectonic is not installed, and no coupon model is on this machine). `test_part_job.py` has 9 tests:
  - The job's part-result equals `part_solve.solve`'s answer for the same request, the seconds aside.
  - A strip of 8 plies at 0.3 mm is refused at the check, never meshed: "about 44,445 elements ... at most 30,000".
  - The same strip of 32 plies at 0.5 mm is refused at the check: "about 16,000 elements ... at most 13,407 elements of 32 plies".
  - A 6 mm mesh of 136 elements against a ceiling of 120 is refused after the mesh, CalculiX never started.
  - `most_elements_for` gives 30,000 for 2 and 8 plies, 23,455, 13,407 and 5,280 for 16, 32 and 64, and between them for a part of two layups.
  - A stop's words name no folder.
- `cd api && uv run pytest -q tests/test_part_setup_api.py tests/test_part_map_api.py tests/test_part_solves_api.py tests/test_wing_checks_api.py tests/test_job_queue.py tests/test_repair_plies_api.py`: 79 passed in 79.77 s. `test_part_solves_api.py` has 15 tests:
  - A setup that is not ready starts no job.
  - With the queue, the row holds the receipt alone. The store holds the two inputs while the job waits, and only the part-result after it ends, whether done, refused or stopped by the time limit.
  - A part's solve swept as stale, queued an hour or silent two minutes, has its inputs removed from the store by the sweep, with no `GET`; another kind of job's input stays.
  - A local API's start removes the input folder a stopped process left for a part's solve, and nothing of another kind of job.
  - A stopped solve whose file is still stored has it removed on its `GET`.
  - A stranger gets 404.
  - With the real tools, a surface the test draws is mapped, checked and solved through the routes: 48 elements, every check passed.
- Broken on purpose and put back (2026-12-03):
  - Without the ceiling (`most_elements=None`), 1 fea test fails.
  - With `most_elements_for` ignoring the plies, 2 fea tests fail.
  - Without `forget_inputs` in `_finish`, 5 API tests fail.
  - Without `forget_ended` in the sweep and at the start, 2 API tests fail.

Measured in this development container on 2026-12-03: 4 processors and 15 GiB with no swap; CalculiX 2.21 with 4 threads for its assembly and one for SPOOLES (`part_solve.SOLVER_THREADS`). The part is a 200 mm square plate of IM7/8552 plies 0.18288 mm thick, pinned on its four edges under 3 kPa, and the product's wing (`product_wing`, 9 surfaces), 8 plies, its root clamped under 1 kPa on its lower skin.

The time is the job tool's, from the check to the answer read. The memory is the peak resident size of the job's largest process and, for the later runs, of its whole process tree, sampled every 0.2 s. The fit is CalculiX's estimate (`calculix.twin_memory_gib`):

| Part | Plies | Elements | Seconds | Largest process (GiB) | Process tree (GiB) | Fit (GiB) | Within the ceiling |
| --- | --- | --- | --- | --- | --- | --- | --- |
| plate | 8 | 2,116 | 6.5 | not measured | not measured | 0.32 | yes |
| plate | 8 | 10,000 | 34.2 | not measured | not measured | 1.62 | yes |
| plate | 8 | 20,164 | 76.8 | 3.45 | not measured | 3.36 | yes |
| plate | 8 | 25,600 | 107.7 | 4.44 | 4.54 | 4.31 | yes |
| wing | 8 | 29,855 | 167.9 | 5.31 | 5.45 | 5.06 | yes |
| plate | 8 | 35,344 | 163.1 | 6.26 | 6.40 | 6.03 | no |
| wing | 8 | 36,456 | 209.9 | 6.58 | 6.74 | 6.23 | no |
| plate | 8 | 40,000 | 180.1 | 7.15 | not measured | 6.86 | no |
| plate | 16 | 20,164 | 107.2 | 4.41 | not measured | 4.34 | yes |
| plate | 16 | 30,284 | 190.2 | 6.77 | 6.91 | 6.63 | no |
| plate | 32 | 10,000 | 79.3 | 3.70 | not measured | 3.75 | yes |
| plate | 32 | 17,956 | 159.0 | 6.73 | 6.84 | 6.89 | no |
| plate | 32 | 25,600 | 250.3 | 9.69 | 9.81 | 9.97 | no |
| plate | 64 | 8,100 | 148.7 | 7.76 | 7.85 | 7.94 | no |

- The largest peak within the ceiling is the wing's 5.45 GiB at 29,855 elements, 2.55 GiB under 8. At the ceiling itself the fit gives 5.08 GiB for every ply count (30,000 of 8, 23,455 of 16, 13,407 of 32, 5,280 of 64); with the 0.5 GiB the fit missed by and the API's 0.5 GiB beside it (ADR-0064 amendment 5), that is about 6.1 GiB, 1.9 under 8.
- Memory runs out long before time: the slowest run took 250 s of the 12 minutes, and no run within the ceiling took more than 168 s.
- 35,000 elements of 32 plies was not run. The fit puts it at 13.95 GiB, beyond any solver container and near the 15 GiB of this one, which other work shares. 32 plies at 17,956 elements, 16 at 30,284 and 64 at 8,100 were run in its place. They place the limit of 32 plies and test the fit between the ply counts it was made on and past them.
- The plate's and the fit's numbers agree within 0.37 GiB, the wing's within 0.51, our own process included. CalculiX holds the memory, and an element's share grows with the square of its plies.
- The hosted solver's time and memory are UNVERIFIED: no part solve has run on the hosted tier.

## Consequences

- Slice 4b's tools start a solve with one call and poll its `Location`. Every limit, the heartbeat, the sweep and the run record are the wing's check's.
- The API depends on the store's deletes. A delete that fails is said on the console, and the file stays until the job is next read with `GET`. A lifecycle rule on `jobs/*/input/` in the bucket would remove such a file in any case; none is set (UNVERIFIED that R2's rule fits the key layout).
- A local API process that dies mid-run leaves that job's `input/` folder in its own jobs folder; the next start removes it when run records are on. With them off there is no row to find it by, and the folder stays until the temporary folder is cleared.
- A swept job writes no run record, as with every swept job. The record of a refused or stopped solve keeps only the sentence, since a rejected run keeps its error and no response (the `runs` table's constraint).
- Nothing keeps the map or the setup. To solve the part again, the caller sends the request again.
- The ceiling rests on CalculiX's memory fit, made on coupons of 4 to 32 plies; past 32 plies it is extrapolated, checked here by one run of 64 plies (7.85 GiB measured, 7.94 estimated). It weighs each element by its own plies, so a part of several layups takes what their mix allows: an even mix of 4 and 12 plies takes 29,484, since the 12-ply half weighs more than the 4-ply half saves.
- The product's example wing (`fea/tests/part_library.py`, `product_wing`) at its rule's default size, 7.4 mm (4 elements across its narrowest wall, ADR-0169), would take 36,456 elements, which peaked at 6.74 GiB, 1.26 GiB under 8: past the ceiling. With no size asked for, the solve now makes the size larger to stay within the ceiling (ADR-0169 amendment 1): 8.5 mm, 28,464 elements, 3.5 across its narrowest wall. A size the request gives is still refused past it.

## How we will know it was wrong

- A hosted part solve within its ceiling peaks above 6.5 GiB (`jobs.peak_memory_bytes`), or any part solve is stopped by the 12-minute limit: lower the ceiling.
- Solves near the ceiling peak under 4 GiB on the hosted tier while customers' parts are refused for size: raise it.
- A listing of the bucket finds a key under `jobs/<id>/input/` for a job that ended more than a day ago.
- A customer asks to see a result on their part after the run, which needs the file kept (option 3).

## Amendment 1, 2026-12-03 (a part's solve is started with none of the service's keys)

**Context.** The merge desk's security read of PR #340 found that the job started `anisotropy_fea.part_job` with the whole environment of the process that runs it (`CouponJobs._tool_env`, `{**os.environ, ...}`). On the hosted tier that process is a solver container, whose environment holds the database address and the store's keys (`worker/routing.ts`, `solverEnvironment`, which drops only `NOT_FOR_SOLVERS`). The job opens someone else's STEP file in OpenCASCADE, through Gmsh. [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md)'s rule is that a process reading a STEP file from outside gets none of the service's keys: no database address, no model key, no store key, no proxy. `/v1/part-maps` and `/v1/part-setups` keep it through `live.step_environment`; this job did not, and this record did not say so.

**Options.**
1. Leave it, since the file is read inside the solver's own container. Rejected: a file aimed at the kernel would run beside the database address and the store's keys, which is what ADR-0147 rules out.
2. Drop the known secret names from the environment. Rejected: a list of what to remove misses the next key added to the container.
3. Start the job with an allowlist: what a STEP file's reader is given (`STEP_ENVIRONMENT`), and the names the solve itself reads. Chosen.

**Decision.** A part's solve is started with `coupon_jobs.part_solve_environment()`: the names of `live.STEP_ENVIRONMENT` this process holds, `PYTHONIOENCODING`, and `PART_SOLVE_ENVIRONMENT`, which holds `ANISOTROPY_CCX` (where CalculiX is) and `ANISOTROPY_SOLVER_MEMORY_GIB` (the machine's memory). Nothing else. `CouponJobs._env_of` gives it to a part's solve both where it runs here (`_run`) and on a solver of the queue (`_solve_wing`); every other job keeps `_tool_env`. A name is added to `PART_SOLVE_ENVIRONMENT` only when the solve cannot run without it, and never one whose value is a key or an address with a password in it. CalculiX's own thread settings are set by the solve itself (`calculix.solver_environment`).

**Evidence.** `cd api && uv run pytest -q tests/test_part_solves_api.py` with a test database: 17 passed, the real tools' test among them (Gmsh and CalculiX run with the allowlisted environment). Two new tests start a solve here and through the queue with a database address, a model key, the store's keys, a proxy with a password and a service token in the API's environment, and hold what the solve was given to the allowlist. Without the fix both fail ("DATABASE_URL" reached the solve).

## Amendment 2, 2026-12-12 (a job files what its seconds were spent on, and two pieces of a solve are read faster with the same numbers)

**Context.** The founder asked (2026-12-11) for a record of what takes long in a solve: geometry, mesh, solver, reading results, files. A job files its stages' seconds (`check_s`, `mesh_s`, `solve_s`, `read_s`, `refine_s`, `twin_s`), but `refine_s` holds several solves and `twin_s` holds the second solver's run, the reading of what it printed and the files written after it. Five part jobs of the public practice set were timed in a cloud container (4 cores, main a8cda08): 67 to 188 s each. On a clamped panel of 16 plies under a pressure (finest mesh 21,684 elements): the first answer 1.7 s; two finer meshes 48 s; the corners' check, one more solve of the finest mesh, 22 s; CalculiX's run 62 s; reading the 278 MB it printed 40 s, of which `calculix.parse_dat` 26 s; the files 3 s. A profile of that job showed 15 s inside `part_rigid.free_motions`, whose singular value decomposition formed a square of left vectors as large as the held freedoms and read none of it.

**Options.**
1. More stages (`files`, `corners`). Rejected: the page lists a job's stages, so a new one changes what a customer sees, and a stage still cannot say which of several solves' seconds went on the mesh and which on the equations.
2. A profiler on hosted jobs. Rejected: a sampling profiler does not count the seconds spent waiting on CalculiX, and a tracing one slows what it measures.
3. Named pieces timed around the calls themselves and filed with the stages' seconds. Chosen.
4. Read CalculiX's `.frd` file in place of its printed `.dat`. Not taken here: it would change which numbers the second solver's check reads (the `.frd` holds nodal values, the `.dat` each integration point's).

**Decision.**
- `anisotropy_fea.stopwatch`: `timed(piece)` adds a block's seconds to one of `PIECES` (`geometry_mesh_s`, `assemble_s`, `equation_solve_s`, `read_answer_s`, `corner_check_s`, `calculix_deck_s`, `calculix_run_s`, `calculix_read_s`, `twin_compare_s`, `standing_s`, `model_files_s`, `result_field_s`), with `time.perf_counter`. A piece opened inside another is the outer one's, so no second is counted twice. `part_job` files the pieces in its progress' `timings` beside the stages', which the job's row keeps (`jobs.timings`). Every name ends `_s`: the page's steps leave such names out (`lib/studio-copy.ts`, `stepSeconds`), so nothing a customer sees changes.
- `calculix.parse_dat` reads a block whose rows are numbers alone, the same count in each, as one table (`_plain_rows`, NumPy's reader); any other block row by row as before, with the same refusals. The blocks are the same to the last bit.
- `part_rigid.free_motions` forms only the six right vectors once six rows or more are held. The basis is the same to the last bit.
- Nothing a solve computes changes: no mesh, no setting, no check.

**Evidence.**
- The same two jobs before and after (`python -m anisotropy_fea.part_job`, the practice keys' cantilever panel and clamped panel): `part-result.json` equal apart from its `seconds` fields; `part-abaqus.inp`, `part-ansys.cdb` and `part-field.json` byte for byte the same; 66.7 s to 60.6 s and 188 s to 162 s (one run each; CalculiX's own run varied between 62 and 75 s on the larger).
- `parse_dat` on that job's 278 MB file, old and new in one process: 2,842,393 rows in 3 blocks, every array equal as bytes, 25.9 s to 3.7 s.
- `cd fea && uv run pytest -q tests/test_calculix.py tests/test_part_rigid.py tests/test_part_job.py`: 46 passed. New tests hold the table reading to the row by row reading on a real file and a made one (signs, exponents, the smallest and largest numbers), the decomposition to the whole one for 1 to 3,000 rows, and the pieces a job files.
- UNVERIFIED: the hosted solvers (2 cores); a job's pieces read back from the hosted jobs table.

## Amendment 3, 2026-12-12 (a running solve gives its answer before its second solver's check ends)

**Context.** A part our shell answers is checked by a second solver on the same mesh as the job's last stage (ADR-0182 amendment 4). The answer is complete before that check starts: the job already wrote the part-result then, so that a job stopped during the check leaves it. But the status gave a result only once the job was done, so the page showed nothing until the check ended. On five part jobs timed on 2026-12-12 (amendment 2, then ADR-0182 amendments 18 and 19) the check is 6 to 97 s of jobs of 9 to 167 s: about half to 70 % of each. The founder asked for faster solves and chose this change on a card ("All three changes", 2026-12-11).

**Options.**
1. End the job at the answer and run the second solver's check as a job of its own. Rejected: one answer would live in two jobs, and the receipt, the per-person limit and the files all hang on the one job.
2. Show a result in `result` while the job runs. Rejected: every reader of `result` (the plan's steps, the agents' tools, the verification, the kept solve) takes it as the done job's answer, checked and with its standing.
3. A field of its own, `early`, read only while the job runs. Chosen.

**Decision.** Before its second solver's check starts, the job writes the answer as it stands to a file of its own (`part-result-early.json`, never written again) and lists it in its progress under `part_result_early`; its outcome never lists it. `GET /v1/part-solves/{id}` answers `early`, that file's part-result, while the job is `running` and the file is listed; `result` stays empty until the job is `done`, and `early` is then gone. The early answer holds the numbers the result will hold and has no second solver's check and no standing yet. Through the queue the solver files it in the store beside the job's inputs as soon as the tool lists it, and it is removed with them at every end of a run (`forget_inputs`: done, refused, stopped, swept or left by a process that stopped). The part's page shows the early answer in its results card with the line "A second solver is still checking this answer."; the plan's step stays running, no answer is given in the chat from it, and the model files and the values by element come once the job is done, as before. Nothing an agent's tool reads changes: `part_job` gives `result` once done.

**Evidence.**
- `fea/tests/test_part_job.py`: the early file equals the final part-result without its second solver's check and its standing; the progress lists it and the outcome does not.
- `api/tests/test_part_solves_api.py`: a running solve gives `early` and no `result`, a done one `result` and no `early`; through the queue the API's container reads it from the store while the solver runs, and once the run ends the store holds the part-result alone. 25 passed with a test database.
- `tests/part-page.test.ts` and `tests/browser/part.spec.ts`: the reader takes `early` only from a running solve and only when it is a part-result; the page shows the card with the line, no second solver's line, no answer in the chat and the step still running.
- Times: with the early answer, the five parts' answers are on the page after about 3, 2, 29, 21 and 68 s of jobs of 9, 11, 104, 42 and 167 s (each job's stages before `twin`, from its filed timings).
- UNVERIFIED: not yet seen on the hosted site; the page asks the job every few seconds, so the answer shows within one look of the solver filing it.

## Amendment 4, 2026-12-14 (a solved part's job writes a record of derived numbers into its outcome, stored nowhere by the service)

**Context.** Since amendment 2 a job files where its seconds went, and since ADR-0182 amendment 19 it answers on the mesh it was first solved on where coarser meshes prove it. Two of five parts measured there still had to refine, because the first element size was too coarse for them. Choosing a better first size for a new part from what past parts needed takes a table of past parts: what kind of part each was, which mesh settled it, how long each piece took. Nothing keeps that today: a part's result is read by the page and its request is forgotten when the job ends. The founder asked on 2026-12-13 to start the plan whose step this is, and on 2026-12-14 chose "Build the job record, our jobs only" on the decision card.

**Options.** (1) Keep the request and the result of every job: everything a model could want, and a customer's geometry, materials and loads kept past the job, which nobody was asked. (2) A record of derived numbers written by the job, stored by the service for every job: no geometry kept, but still a row for each customer's part, and the founder chose our own jobs only. (3) A record of derived numbers written by the job into its outcome, which the service does not store; our own runs (the practice set's reference solves, a benchmark's control solves) keep their outcomes in their own folders, and a tool gathers the records from there: chosen. (4) Nothing until a model is built: the data only comes with time, so the table would be empty when it is wanted.

**Decision.** Option 3, proposed. `anisotropy_fea.part_record.record_of` reads the part map, the setup and the answer the job has already written and gives one record (`anisotropy.part-job-record.v1`): the part's shape in counts and sizes (its kind as the reader called it, walls, flat walls, joins and their angles, holes, its longest size, the narrowest span of any wall, its area); its layups in counts (regions, fewest and most plies, least and greatest thickness, each angle family's share of the thickness, whether every stack mirrors); what holds and loads it by kind; two ratios (narrowest span over thickness, longest size over narrowest span); the mesh that answered (element, the size asked, the size answered on, elements, elements across the narrowest wall, element size over thickness, poor elements); the displacement study (each mesh's size, elements and seconds, settled, the error left, the order, whether it ended on coarser meshes, whether the corners were solved again, the tie's share); each check's verdict and the standing's; the solver and the library that took its factors; the job's seconds and every stage's and piece's. It names no material, wall, region, support, load or point, and holds no coordinate, load value or stress. The job puts it in its outcome as `record`, never among its `outputs`, which are what a job files. A job whose record cannot be written is still a solve. The service reads an outcome by key and stores none of this: no customer's job is recorded. `python -m anisotropy_fea.part_record <folder> --out records.jsonl` gathers the records of the done jobs under a folder of outcomes, a record a line.

**Evidence.** `fea/tests/test_part_record.py` (6): an angle's family; the layups counted; the shape counted; the record of a made-up two-wall part tying the answering mesh to the part (six elements across a 30 mm wall at 5 mm) with none of the made-up names, coordinates, load values or ratios in its text; an answer with no study; records gathered from done jobs' outcomes only. `fea/tests/test_part_job.py`: the real job on the bent strip gives the record in its outcome, not in its outputs, with the study's three meshes, the size asked (10 mm) and answered (4.44 mm), and the same timings as the progress. No model is built on the records and nothing reads them yet.

**Consequences.** A practice run's or a benchmark's part solves now leave a record beside each outcome, at no cost to the solve. Storing records for customers' jobs is a later decision of the founder's, with its own record; so is what is learned from them.

**How we will know it was wrong.** A record is found to let a part be recognised (a size or count rare enough to name a customer's part); the features kept do not predict the mesh a part needs, so the table has to be gathered again with others.

