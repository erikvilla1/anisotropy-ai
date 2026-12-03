# ADR-0170: A part's solve runs as a job through the queue, its STEP file beside the job only while it runs, and a setup that is not ready starts none

- Status: Proposed
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7) | Drafted by: Claude Code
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
2. **In the store under the job's input keys, for the run only (chosen).** The store already carries a coupon job's form to its solver this way. Pros: the row holds a receipt; the solver fetches the file as it fetches a form; the file is removed when the run ends, whatever its end. Cons: a delete that fails, or a job that ends with no solver to end it (swept), leaves the file until something removes it (Consequences).
3. **In the store, kept with the result.** Pros: the part could be solved again, or the result drawn on the part, without the file being sent again. Cons: it keeps a customer's file nobody asked us to keep. Nothing needs the file to read the answer, since the part-result names walls and edges by id. Rejected for now; a later slice that draws the result on the part would decide this with the founder.

How the API runs the solve:

4. **A synchronous route**, held open while a process solves, as `/v1/part-setups` is. Pros: no job and no polling. Cons: a solve of 10,000 elements took 34 to 79 s here, past the 30 s the live readers allow, and up to three minutes at 40,000. On the hosted tier the API's own container would solve it, beside every other request, where every other solve goes to a solver container. Rejected.
5. **The job queue, as a wing's check (chosen).** A tool job (`is_tool_job`) takes no gate and names no coupon. It has the same limits (one at a time here, the hosted tier's per-user limits), the heartbeat, the sweep, the per-job time limit, and a run record at its end. Pros: all of it exists and is tested, and slice 4b's tools poll a `Location` as the wing's page does. Cons: a solve waits for a solver, and the time limit and the container's memory bound the part's size (options 8 to 10).

Where the map and the setup go:

6. **In the row's `inputs`**, as a wing's description is. Rejected: they are read from the customer's file (its names, its sizes) and can be 5,000,000 bytes.
7. **Beside the file, in the job's `request.json` (chosen)**, removed with it; the row keeps their SHA-256.

The largest part a hosted job takes:

8. **No ceiling.** Rejected: a 40,000-element plate of 8 plies peaked at 7.1 GiB here, close to the container's 8 GiB, and a container that runs out of memory ends with no answer.
9. **A ceiling on elements, checked from the part's area before it is meshed and again on the mesh before CalculiX, at 10,000 (chosen).** Refused in the solve's own words, "give a larger element size", in the step the customer can act on.
10. **The same at 20,000.** Rejected for now: 16 plies at 20,000 elements peaked at 4.4 GiB here, and memory grows with the plies, so a thick laminate would come too close to 8 GiB.

What a solve the tool refused is called:

11. **`refused`, as a wing's check answers.** Rejected: the contract shared with slice 4b names `failed`.
12. **`failed`, with the sentence in `problem` (chosen).** The jobs table keeps its own state, `refused`; only the answer maps it.

## Decision

- A part's solve is a coupon job of the kind `part_solve`, run by `python -m anisotropy_fea.part_job` as a wing's check runs `anisotropy_fea.wing_check`. The tool calls `part_solve.solve` and adds nothing to its answer. It writes its progress after every stage (`check`, `mesh`, `solve`, `read`) and its outcome at the end: `done` with `part-result.json`, `refused` with the solve's own sentence, or `stopped` in words that name no folder.
- `POST /v1/part-solves` reads the body up to its limit before it parses it. It then checks the setup against the map exactly as `/v1/part-setups` does (`LiveSolver.check_part_setup`). A setup that is not `ready` is answered 422 with the check's state, a sentence and the check, and no job starts. A ready one is started (202, `Location`). `GET /v1/part-solves/{job_id}` answers the state, the stage and, once ended, the part-result, the sentence, or what to do after a stop.
- The STEP file (`part.step`) and the request (`request.json`: the map, the setup and the element size) go beside the job's row, never in it. With the queue they go to the store under `jobs/<id>/input/`, from which the solver fetches them; otherwise they go to the job's `input/` folder. Both are removed from the disk and the store as the run ends, whatever its end (`CouponJobs.forget_inputs` in `_finish`). The API's `GET` removes them again for a job read back `stopped`, which is how a swept job ends.
- The row's `inputs` and the run record keep a receipt: the file's size and SHA-256, the SHA-256 of the map and setup as checked, the element size, and the counts of walls and regions. A done run's record adds the state, the element count and the seconds; a refused or stopped run's record keeps the sentence. The file's name is not asked for.
- A hosted solve takes at most 10,000 elements (`part_job.MOST_ELEMENTS`). The tool counts them from the part's area at the element size before meshing (`part_solve.expected_elements`), and from the mesh before starting CalculiX.

## As built (2026-12-03)

- `fea/src/anisotropy_fea/part_solve.py`: `solve` gains `most_elements` and `on_stage`, plus `expected_elements` and `too_many_elements`. The tool's `part-solve` and the job read a request through one function (`part_job.read_request`).
- `fea/src/anisotropy_fea/part_job.py`: the job tool, `MOST_ELEMENTS` with its reason, and `STAGES`. `fea/docs/theory.md` 15.1 states the ceiling, with its code marker.
- `api/src/anisotropy_api/coupon_jobs.py`: the kind `PART_SOLVE`, `part_job_command`, `start_part_solve`, `_file_inputs` (to the store, removed again if the row cannot be written), `forget_inputs`, and the solver's fetch in `_solve_wing`.
- `api/src/anisotropy_api/main.py`: the two routes, `_read_part_solve` (the body's limit before parsing), and the recorder's part solve. `api/src/anisotropy_api/schemas.py`: `PartSolveRequest`, `PartSolveReceipt`, `PartSolveOutput` and `PART_SOLVE_BODY_LIMIT`.
- The worker and the image are unchanged. The queue's messages name a job, not its kind (`worker/solver-queue.ts`), and a solver runs whatever kind its row names. The image already installs CalculiX 2.21 (`calculix-ccx`), the libraries Gmsh links (`libglu1-mesa` and others) and the fea environment with `--extra mesh` (`Dockerfile`, lines 23 to 53).
- **Beyond the contract.** The answer also states `started_at` and `finished_at`. A 422's `detail` is `{state, problem, check}`, so a caller gets every problem the check names.

## Why (evidence)

Tests, 2026-12-03, in this development container (CalculiX 2.21, Gmsh 4.15.2, PostgreSQL 16 for the API's database tests):

- `cd fea && uv run pytest -q tests/test_part_solve.py tests/test_part_setup.py tests/test_part_job.py tests/test_theory_markers.py tests/test_coupon_document.py`: 168 passed, 2 skipped in 120.52 s. `test_part_job.py` has 7 tests. The job's part-result equals `part_solve.solve`'s answer for the same request, the seconds aside. A strip at 0.5 mm is refused at the check, never meshed, "about 16,000 elements ... at most 10,000". A 6 mm mesh of 136 elements against a ceiling of 120 is refused after the mesh, CalculiX never started. A stop's words name no folder.
- `cd api && uv run pytest -q tests/test_part_setup_api.py tests/test_part_map_api.py tests/test_part_solves_api.py tests/test_wing_checks_api.py tests/test_job_queue.py tests/test_repair_plies_api.py`: 77 passed in 83.57 s. `test_part_solves_api.py` has 13 tests:
  - A setup that is not ready starts no job.
  - With the queue, the row holds the receipt alone. The store holds the two inputs while the job waits, and only the part-result after it ends, whether done, refused or stopped by the time limit.
  - A swept job's inputs are removed on its `GET`.
  - A stranger gets 404.
  - With the real tools, a surface the test draws is mapped, checked and solved through the routes: 48 elements, every check passed.
- Broken on purpose and put back (2026-12-03): without the ceiling (`most_elements=None`) 1 fea test fails; without `forget_inputs` in `_finish` 5 API tests fail.

Measured here, 2026-12-03, on a 200 mm square plate of IM7/8552 plies 0.18288 mm thick, pinned on its four edges under 3 kPa. The time is the job tool's, from the check to the answer read. The memory is the peak resident size of the job and the processes it started:

| Plies | Elements | Seconds | Peak memory |
| --- | --- | --- | --- |
| 8 | 2,116 | 6.5 | not measured |
| 8 | 10,000 | 34.2 | not measured |
| 8 | 20,164 | 76.8 | 3.4 GiB |
| 16 | 20,164 | 107.2 | 4.4 GiB |
| 32 | 10,000 | 79.3 | 3.7 GiB |
| 8 | 40,000 | 180.1 | 7.1 GiB |

Memory runs out before time does: every run finished well inside 12 minutes, while 40,000 elements came within 1 GiB of the container's 8 GiB. CalculiX's memory grows faster than its elements, and reading the answer grows with elements times plies (the read stage took 37 s of the 79 s at 32 plies), since every ply's faces are read. 10,000 elements of 32 plies left more than half the container free. The hosted solver's time and memory are UNVERIFIED: no part solve has run on the hosted tier.

## Consequences

- Slice 4b's tools start a solve with one call and poll its `Location`. Every limit, the heartbeat, the sweep and the run record are the wing's check's.
- The API depends on the store's deletes. A delete that fails is said on the console, and the file stays. A job swept while it waits loses its inputs only when someone reads it with `GET`; one never read again keeps them in the store. A lifecycle rule on `jobs/*/input/` in the bucket would remove them; none is set (UNVERIFIED that R2's rule fits the key layout).
- A local API process that dies mid-run leaves that job's `input/` folder on its own disk until the folder is cleared.
- A swept job writes no run record, as with every swept job. The record of a refused or stopped solve keeps only the sentence, since a rejected run keeps its error and no response (the `runs` table's constraint).
- Nothing keeps the map or the setup. To solve the part again, the caller sends the request again.
- The ceiling counts elements, not plies. A part of 10,000 elements with far more than 32 plies may come near 8 GiB (UNVERIFIED).

## How we will know it was wrong

- A hosted part solve at or under 10,000 elements peaks above 6 GiB (`jobs.peak_memory_bytes`), or any part solve is stopped by the 12-minute limit: lower the ceiling, or count the plies too.
- Solves near the ceiling peak under 3 GiB on the hosted tier while customers' parts are refused for size: raise it.
- A listing of the bucket finds a key under `jobs/<id>/input/` for a job that ended more than a day ago.
- A customer asks to see a result on their part after the run, which needs the file kept (option 3).
