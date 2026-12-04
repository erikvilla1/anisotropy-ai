# ADR-0064: A coupon job reports its result before it draws and builds the package

- Status: Proposed; the drawings in the report's step, the run's study printed by the package and every step's seconds on the page, amendment 1 (2026-11-14); Report ready only with the PDF and files once the run has ended, amendment 2 (2026-11-14); the mesh study after the result and the PDF written when it is asked for, amendment 3 (2026-11-17); a second solver that fails leaves the result standing, its check open, amendment 4 (2026-12-02, not yet confirmed by the founder); the check not started past an estimate of its memory and our engine's on its machine, said before the run, amendment 5 (chosen by the founder 2026-12-03); the memory measured on 40 plies and fitted again, the check to 40 plies, amendment 6 (2026-12-04, for the founder to confirm)
- Date: 2026-11-07
- Decided by: Erik Villa (asked for "point 2": plots, the package and the PDF out of the job's critical path) | Drafted by: Claude
- Related: ADR-0049 (one command per coupon), ADR-0050 (coupon jobs), ADR-0051 (the studio), ADR-0056 amendment 3 (the job queue); `fea/tools/run_coupon.py`, `fea/examples/build_model.py`, `api/src/anisotropy_api/coupon_jobs.py`, `api/src/anisotropy_api/schemas.py`; tests `fea/tests/test_run_coupon.py`, `fea/tests/test_build_model_script.py`, `api/tests/test_coupon_jobs_api.py`, `api/tests/test_job_queue.py`, `tests/browser/studio.spec.ts`
- Area: fea

## Context

A coupon job told the studio its result (how many recorded values agree with CalculiX, our reaction against CalculiX's) only when
the whole run ended: our engine with its two pictures and the ParaView file, CalculiX, the record, then the package and its PDF.
On the public IM7/8552 coupon in a cloud container, without the PDF, the run took 14.9 s and 15.9 s; the package was 5.3 s of it,
the drawings and the ParaView file about 2 s of the engine's 4.9 to 6.0 s. With the PDF the founder's machine took 80 s. None of
the drawings, the package or the PDF changes a number in the result.

## Options considered

1. Keep the order: the result with the package. Simple; the engineer waits for documents nobody reads first.
2. Report the result as soon as the record is written, then draw and build the package in the same run, the job still `running`
   until they end (chosen). One process, one attempt, one receipt; the coupon stays claimed while its package is written, so a
   second job on the coupon cannot number an attempt under it, and the queue's consumer keeps the solver awake until the end.
3. End the job `done` at the result and build the documents as a follow-on. The person could start the next job sooner, but the
   one-running-job-per-coupon index (migration 0008), the one-running-job-per-person limit and the queue's consumer all key on
   `running`; a follow-on would need a new state or table, a migration and a consumer change. Deferred.
4. Build the documents only on request. Saves their time when nobody wants them, but the package is the delivery the team keeps
   (ADR-0043) and a request needs a route, a state and a button. Deferred.
5. Draw in a thread beside CalculiX. Saves wall time too, but matplotlib in a thread of a script that also writes the result
   files is harder to reason about than a later step. Rejected.

## Decision

`run_coupon.py` gains two stages: **the result** after the CalculiX record and **the drawings** before the package. Our engine
runs `build_model.py --drawings without` (the fields, the explanation and the summary; matplotlib is no longer imported);
at the result the tool checks the result's files, computes the line from the record and writes it to the progress file
(`result`). Then `build_model.py --drawings only` draws the deck that run wrote (the model, the solution, the `.vtu`), and the
package is built. A drawing or package that fails after the result no longer stops the run: the attempt's row, the outcome's
`documents` and its message say what is missing and why, and the outcome is `done` with `result` kept apart.

The API's job status gains `result` (the line as soon as the tool reports it) and `documents` (`building` until the job ends,
then `written` or what is missing). Under the job queue the solver's heartbeat writes the result to the row's `message`, so the
API's container reads it back; the record and the engine's summary join the files filed while a job runs. The studio's job panel
and the chat show the result line while the drawings and the package are made.

## Why (evidence)

Measured in this container (Linux, CalculiX 2.21 from apt, no Tectonic, so without the PDF), public IM7/8552 coupon, three runs
each, timed from the tool's own stages:

| | before | after |
| --- | --- | --- |
| our engine | 4.9, 6.0 s | 2.3 to 2.6 s |
| result reported at | 14.9, 15.9 s (with everything) | 6.4 to 6.7 s |
| the drawings | inside the engine | 3.6 to 4.1 s, after the result |
| the package | 5.3 s | 5.4 to 5.8 s, after the result |
| whole run | 14.9, 15.9 s | 16.1 to 17.2 s |

The run is about a second longer, since `--drawings only` reads and solves the deck again (about 0.6 s) and loads matplotlib in a
second process. With the PDF the gain should be larger, since the PDF follows the result; that is UNVERIFIED here (no Tectonic).

## Consequences

- The engineer sees the full result, CalculiX comparison included, in under half the time on this coupon; the files follow.
- The job is `running` until its documents end, so the per-person limit and a second job on the same coupon still wait for the
  package and its PDF, as before.
- A package that fails no longer hides the result; whoever reads the row or the outcome must read `documents` too.
- `build_model.py` without `--drawings` behaves as before.

## How we will know it was wrong

If the hosted tier's measurements show people waiting on the per-person limit while a PDF builds (a second job refused while the
first job's `documents` is `building`), take option 3. If the drawings' second solve grows past a few seconds on a large mesh,
write the solution once and draw from it.

## Amendment 1, 2026-11-14 (the drawings count in the report's step, the package prints the run's study, every step shows its seconds; asked for by the founder: "the meshing to the solving to post processign takes wayyyy to long")

**Context.** The page showed the result while the strip still said Post-processing: `lib/studio-copy.ts` put the drawings, which come after the result, in that step. The package solved the three-mesh convergence study again, 4.3 s of its 32.1 s on the founder's machine, though the run had just written it to `<coupon>-convergence.json`. The stage timings (ADR-0056 amendment 6) stayed in the job's record, so the page could not say where a run's time went.

**Options.**
- The drawings: in the report's step (chosen); left in Post-processing (rejected: the step says the result is not ready when it is).
- The study: the run's file passed to the package, `build_document(study=...)`, solved there only when none is given (chosen); a cache inside the convergence module (rejected: state hidden across runs).
- The times: each finished step's seconds under it and "Finished in N s." once done (chosen); nothing (rejected: the founder asked why the run is slow and the page could not say); the pipeline's stage names (rejected: ADR-0091).
- The Abaqus build script, written twice by the package: left as is (0.11 s, measured).

**Decision.** As chosen. A step's seconds are the sum of its stages and of the solver's phases in it, the coupons' fetch in Meshing and the upload in Report; the waits for the naming lock and at the gate fall inside the first stages and are not added again; Queued runs from filed to taken up.

**Evidence.** `tests/studio-copy.test.ts` reads the 2026-11-14 job's row: queued 10.2 s, meshing 18.0 s, solving 16.2 s, post-processing 5.0 s, report 51.1 s, finished in 106 s. `fea/tests/test_run_coupon.py` asserts that the package receives the run's study. The package's LaTeX of that coupon matches main's in its convergence section; it differs only in the build line and in CalculiX's numbers, which differ between two runs of main too.

## Amendment 2, 2026-11-14 ("Report ready" means the PDF exists, and files are offered once the run has ended; the founder asked "once it checks report is ready where are the report where are the files?")

**Context.** The report is "Report (PDF)" under Files at the foot of the left column, where the founder chose to keep it. Reading the code for his question showed two faults. A job read back from its row in the jobs table, as every hosted job is, had its documents "written" whenever the package was there (`Job.from_row`), and the page's fallback checked the package too, so a PDF that failed to compile still ticked Report ready with no Report (PDF) to download. And Files listed a running job's files: on the hosted tier they are stored only when the job ends, so a link could fail, and the package asked for by its file key before the end reached `package_archive` with no outcome and raised.

**Options.**
1. *Documents "written" only with the PDF, unless the job asked for none; files listed once the job has ended; the package by its key while the job runs answers 409* (chosen).
2. *Keep ticking Report ready for the package and add a separate line for the PDF.* Rejected: "Report ready" with no report is the fault.
3. *List the files that are already stored while the job runs.* Rejected: on the hosted tier that is a few of them for a few seconds, and the customer's two files come last.

**Decision.** Option 1: `documents_of_row` in `api/src/anisotropy_api/coupon_jobs.py`, `reportMissing` and `downloadable` in `lib/studio-copy.ts`, `JobNotDone` mapped to 409 in `main.py`. A run whose PDF failed shows "Done, report not written", its Report ready step crossed out and the sentence asking to run it again, as a local run already did.

**Evidence.** `api/tests/test_job_queue.py`: a job read back from its row with the PDF is "written" and one without it is not (both pass; the file's 15 tests passed twice). `api/tests/test_coupon_jobs_api.py`: the package asked for while the job runs is 409. `tests/studio-copy.test.ts`: a package without its PDF crosses the step out, and no file is offered while the run goes.

## Amendment 3, 2026-11-17 (the mesh study runs after the result, and the report's PDF is written when someone asks for it; the founder chose "Both: PDF on request, wake early" on a card)

**Context.** The founder, 2026-11-17, of a user's run: "Takes too long". In nine finished hosted runs of his, read that day, the result came after 29 s of timed work (18 to 42 s), 7 s of it the mesh convergence study, and the package with its PDF then took 35 s (21 to 44 s), nearly all of it Tectonic typesetting a report that most runs never open. The study changes no number of the result: it is a reading beside it ([ADR-0068](ADR-0068-every-coupon-result-carries-a-mesh-convergence-study-by-the-kernel-on-two-refinements-of-its-mesh.md), whose "How we will know it was wrong" names this move). Option 4 of this record, documents on request, was deferred for want of a route, a state and a button. What makes the result itself come sooner on the hosted tier is [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) amendment 11.

**Options.**

- The mesh study: (1) *before the result* (as it was); (2) **after it, as the first step of the documents** (chosen): the result's table is on the page and the study's table joins it a few seconds later; (3) *on request*: rejected, the package and the PDF print it and the page shows it with every result.
- The PDF: (1) *typeset in every run* (as it was); (2) **written when someone asks for it, from what the run kept** (chosen, the founder's "PDF on request"); (3) *typeset by a solver through the queue*: rejected, a second kind of job with its own states for half a minute of work; (4) *no PDF on the hosted tier*: rejected, the report is the delivery.
- What the run keeps for it: (1) *the LaTeX folder as it lies in the coupon's folder*: rejected, the next attempt writes over it; (2) **one zip per attempt, the report's `.tex` and its figures, filed with the job's files as `document_source`** (chosen).
- Where it is typeset: (1) **the API's container** (chosen): it is the solver's image, Tectonic and its warmed cache included, and it is awake while a page is open; one report at a time; (2) *a solver*: rejected with option 3 above.

**Decision.** As chosen.
- `fea/tools/run_coupon.py`: the stages read "the CalculiX record", "the result", "the mesh study", "the drawings", "the package", "the outputs"; the study's old name, "the convergence study", is kept by the page for runs of before this. `mesh_study` writes the study into the fields after the result is reported and never stops the run. A run with `--no-pdf` whose package was written reports `document_source` (`report_source`). A run with its PDF is unchanged: the command line and a local machine still write the PDF into the package.
- `api/src/anisotropy_api/coupon_jobs.py`: `write_document` typesets the job's own source in a folder of the job's (`_typeset`, Tectonic with a limit of 300 s, one at a time) and files the PDF as the job's `document`, in the store beside its other files or, with no store, in the package folder (`_file_document`). `POST /v1/coupon-jobs/{id}/document` answers 202 with `report: "writing"`, 200 when the PDF is already there, 409 for a run that has not finished or kept no source, 503 without Tectonic; the status carries `report` (`writing`, `failed` or null), kept in the API's process, so after a restart the report is simply asked for again. `documents_of_row`: a job that asked for no PDF has its documents "written" once its source is filed.
- The page: a run is asked for without its PDF (`startSolve` sends `pdf: false`). Under Files, "Report (PDF)" is a button that asks, says "Writing the report. It downloads when it is ready, in about half a minute.", downloads the PDF when it is there and is from then on the usual link (`components/studio/job-files.tsx`, `askReport`, `reportOnRequest` and `REPORT_WORDS` in `lib/studio-copy.ts`). A report that failed says so and can be asked for again.

**What it changes.** Amendment 2's "Report ready means the PDF exists" becomes: the step is ticked when the PDF exists or can be had by asking, and a run that kept neither is still crossed out. The package's zip of a hosted run no longer holds the PDF; the report is a file of its own beside it. The mesh study's seconds count in the report's step on the page, not in the solving.

**Evidence.** The public T650 tension coupon at 2 mm in a cloud container, no PDF, 2026-11-17: the result 3.4 s after the attempt was numbered with the study after it, 7.0 s with the study before it (the same two runs as ADR-0056 amendment 11); the study itself 3.0 s and 2.7 s. Tests: `fea/tests/test_run_coupon.py` (a real run ends with `document_source`, a zip of the `.tex` and the figures; the study is in the fields after the result), `api/tests/test_job_queue.py` (a report is written on request from the job's own attempt's source and filed with its files; one under way is not started twice and a failed one can be asked again; the refusals in the page's words; Report ready without a PDF needs the source), `api/tests/test_coupon_jobs_api.py` (with no store the report lands in the package), `tests/studio-copy.test.ts` and `tests/studio-api.test.ts` (the button's states, the ask), `tests/browser/studio.spec.ts` (a run ends without its PDF; the button writes it, says so, and it downloads). The API's tests stand in a script for Tectonic. UNVERIFIED: a real report typeset by Tectonic from a `document_source` (no Tectonic in the cloud container the tests ran in), the half minute the page names for it, and all of it on the hosted tier.

## Amendment 4, 2026-12-02 (a second solver that fails leaves our engine's result standing: the run ends done with that check marked not run and why, and writes its quality checks and its report with the check open; chosen by the benchmark thread, not yet confirmed by the founder)

**Context.**
- CalculiX solves beside our engine as the check of its result ([ADR-0030](ADR-0030-models-from-a-spec-calculix-as-reference-solver.md)); it is not part of the result.
- Measured in a cloud container on 2026-12-02, as the product runs CalculiX (two threads for the assembly, one for SPOOLES), the largest models need more memory than the hosted solver's 8 GiB (`standard-3`, [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md)):
  - a 24-ply plate with a 6 mm hole, 36,288 elements, peaked at 10.5 GiB;
  - a 10-ply open hole, 39,952 elements, peaked at 7.4 GiB, beside our engine's 1.3 GiB.
- Both are under the 40,000-element limit, so a customer can ask for either.
- A run whose CalculiX is killed was tried locally, with a stand-in solver sent SIGKILL 3 s in. The job ended `stopped` at CalculiX, and the page said "Analysis: Stopped" and "contact us". Yet our engine's finished result was shown beside it. No check line, quality record, mesh study or report was written, and running it again would stop the same way.

**Options.**
- (1) **Finish the run when only the check fails** (chosen). It is needed whatever else is chosen, since a solver can fail for reasons other than memory.
- (2) Skip or coarsen the check above an estimate of CalculiX's memory, and say so before the run. This changes what a customer gets, so it is put to the founder.
- (3) A larger instance for large jobs. This changes what we pay, so it is put to the founder. Even `standard-4`'s 12 GiB does not hold the 24-ply plate beside our engine.
- (4) Measure on the host first. This runs on the live service, so it is put to the founder.

**Decision.**

The run, in `fea/tools/run_coupon.py`:
- A failure of the step "CalculiX" or "the CalculiX record" no longer stops a linear run. The run skips the record step and ends `done`.
- Its result line is `the second solver's check not run: <why>` (`NOT_RUN`, `not_run_why`). The reasons, in words that name no solver ([ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md)):

| How CalculiX ended | Why |
| --- | --- |
| Killed (exit -9, SIGKILL) | "it was stopped before it finished, most likely because this model needs more memory than its machine has" |
| A timeout | "it did not finish in the time a run is given" |
| Any other failure | "it stopped with an error on this model" |
| The record failed | "its results could not be read" |

- The run offers no record and no CalculiX results. It offers the solver's console, which says why it stopped.
- The coupon's record, when there is one, is an earlier attempt's, written from decks this attempt has rewritten. It is removed, so that nothing reads it as this attempt's.
- `fea/examples/run_calculix.py` ends a failure with the solver's own first line, which carries the exit code the run reads.
- A plate followed by CalculiX ([ADR-0142](ADR-0142-a-plate-that-deflects-far-is-followed-by-calculix-alone-under-our-composite-layer-proven-first-on-problems-with-exact-or-published-answers-and-the-tension-coupon-stays-linear.md)) still stops: its answer is CalculiX's own.

The quality checks ([ADR-0137](ADR-0137-every-coupon-run-writes-its-quality-checks-into-a-qa-record-never-edited-and-gets-one-verdict-from-them.md)):
- `FEA-SECOND-SOLVER` warns "The second solver's check was not run: <why>. This result is not cross-checked; an engineer should look at it before it is used."
- Its evidence is `{"run": false, "why": ...}` and its basis this record. The run's verdict is then "needs engineer".

The report, `docs/models/coupon.py` (`sources(..., not_run=...)`), is built without a record:
- The cover says "Not checked by a second solver." and why, and the footer says the attempt was not compared.
- Chapter 6 says the check was not run. It keeps the mesh study and points to the CalculiX deck in the package, to run on a larger machine.
- The hand check's CalculiX column is empty and says so, and the reading chapter says there is no comparison to read.
- The appendices on the record and on how it was judged are left out.
- A team comparison needs the record and is refused without it.

The page, `lib/studio-copy.ts` (`verificationOf`):
- The product's view says "Not checked by a second solver: <why>"; the development view says "Reference solver check not run: <why>".
- Neither is shown as a pass.

**Evidence.**
- `fea/tests/test_run_coupon.py`:
  - a real run with a `ccx` that is killed as it starts (SIGKILL) ends done, with the result line, the quality checks, no record, and the report's source with the open check;
  - stand-in steps cover a kill, a timeout, an error and an unreadable record;
  - a followed plate still stops.
- `fea/tests/test_qa.py` covers the warning and its words.
- `fea/tests/test_coupon_document.py` builds the document without a record: every chapter is there, every pointer lands, and Chapter 5 is the same as with the record.
- `tests/studio-copy.test.ts` covers the two lines.
- UNVERIFIED: what the hosted container does at its ceiling. The out-of-memory killer may stop another process than CalculiX, or the whole instance may be stopped; this amendment covers only CalculiX being stopped. Nothing was run on the host.

## Amendment 5, 2026-12-02 (the second solver's check is not started on a model whose estimated memory, with our engine's beside it, is past its machine's, and the setup check says so before the run; chosen by the founder on 2026-12-03 among the options of amendment 4, the machine's memory proposed)

**Context.**
- Amendment 4 lets a run stand when CalculiX fails. On the hosted solver, a twin past 8 GiB may never fail cleanly: the out-of-memory killer may stop another process, or the whole instance. A customer also learns only after the run that the check was not made.
- CalculiX and our engine solve at the same time (ADR-0056 amendment 11), on the same machine, beside the run's own process. Each peak follows the elements and the plies. Fourteen runs on 2026-12-02 in a cloud container, as the product runs them, a 360 by 120 mm plate with a 6 mm hole; each cell is CalculiX's peak, our engine's peak (`examples/build_model.py`, the whole process) and CalculiX's seconds:

| Plies | 9,872 elements (2.5 mm) | 18,442 (1.75 mm) | 36,288 (1.25 mm) |
| --- | --- | --- | --- |
| 4 | 1.43, 0.26 GiB, 17 s | 2.76, 0.42 GiB, 38 s | 5.68, 0.71 GiB, 97 s |
| 8 | 1.60, 0.37 GiB, 20 s | 3.08, 0.58 GiB, 45 s | 6.31, 1.01 GiB, 103 s |
| 16 | 2.06, 0.53 GiB, 28 s | 3.95, 0.90 GiB, 60 s | 8.09, 1.62 GiB, 142 s |
| 24 | 2.80, 0.71 GiB, 34 s | 5.19, 1.20 GiB, 69 s | 10.47, 2.24 GiB, 152 s |
| 32 | 3.76, 0.85 GiB, 40 s | 7.11, 1.52 GiB, 82 s | not run |

- 32 plies is the most the coupon form holds (16 ply rows, mirrored). A fit to the 24-ply runs alone gave 3.4 to 5 % less than the 32-ply runs measured, so they are in the fit.

**Options.** Those of amendment 4: (2) this one; (3) a larger instance for large jobs; (4) measure on the host first. Within (2): a bound on CalculiX alone (drafted first, at 6 GiB; rejected, since our engine's 1.3 to 2.2 GiB on the largest models is not CalculiX's to give up); a bound on the sum (drafted); run the check on a coarser twin (rejected for now: a coarser twin checks another model, and the comparison's probes move).

**Decision.** The founder chose "Skip the check above a size" on 2026-12-03, among: skip the check above a size; lower the element limit; a bigger machine for big jobs. The machine's memory, 8 GiB, is proposed; the founder sets it.
- `calculix.twin_memory_gib(elements, plies)`: `elements × (a + b·plies + c·plies²) × (elements / 20,000)^d` MiB, `TWIN_MEMORY_FIT`. Every one of the fourteen runs is within 2.4 %. A 10-ply open hole of 39,952 elements, left out of the fit, measured 7.44 GiB; the fit gives 7.26.
- `calculix.engine_memory_gib(elements, plies)`: `base + elements × (a + b·plies)` MiB, `ENGINE_MEMORY_FIT`. Every run is within 4.5 %; the open hole measured 1.28 GiB, and the fit gives 1.28.
- The rule (`calculix.twin_too_large`): the check is started when 1.05 × CalculiX's estimate + our engine's + 0.5 GiB is at most the machine's memory. The 1.05 is twice the fit's largest miss; the 0.5 GiB is the API's process (0.12 GiB measured after two runs) and the run's own. Past 32 plies nothing was measured, and the check is not started.
- `ANISOTROPY_SOLVER_MEMORY_GIB`, the machine's memory. Unset, there is no bound, so a machine of our own runs every check. A value that is not a positive number is refused. The Worker hands it to the API's and the solvers' containers (`worker/routing.ts`); `wrangler.jsonc` proposes 8, `standard-3`'s memory. The founder sets the value.
- The setup check (`checks.note_twin_memory`): past the rule, "Reference solver ready" warns that the second solver's check needs about N GB, more than the R GB its machine has left for it, that the run gives our engine's result without it, and the element size that keeps it. It never blocks.
- The run (`run_coupon.py`): past the rule CalculiX is not started; the run goes on as amendment 4's, the reason "this model needs about N GB of memory for it, more than the R GB its machine has left for it, so it was not started".
- A plate followed by CalculiX keeps its own limits ([ADR-0142](ADR-0142-a-plate-that-deflects-far-is-followed-by-calculix-alone-under-our-composite-layer-proven-first-on-problems-with-exact-or-published-answers-and-the-tension-coupon-stays-linear.md)).

**What it changes, at 8 GiB.** The most elements a model may have and keep the check: 4 plies, any under the 40,000 limit (40,990); 8 plies, 36,151; 10, 33,772; 16, 27,243; 24, 20,395; 32, 15,490. Checked: every coupon of the B02 benchmark and the study (CalculiX under 0.5 GiB), B01's open holes up to their M2 mesh (31,216 elements, 7.4 GiB in all). Not checked, said before the run: B01's M3 mesh (39,552 elements, 8.7 to 9.3 GiB in all), the 10-ply open hole of 39,952 elements, a 24-ply plate past about 20,400 elements.

**Evidence.** `fea/tests/test_calculix.py` (both fits against the measured runs; the rule at each ply count and its edge; past 32 plies; the machine's memory read and a slip refused), `fea/tests/test_checks.py` (the warning, its words and the size it names; nothing at 8 GiB for the public coupon, nothing unset), `fea/tests/test_run_coupon.py` (past the rule CalculiX is not started and the result stands), `tests/worker-routing.test.ts`. UNVERIFIED: the host's own figures; the fits were measured in a 4-vCPU, 15 GiB cloud container, and the host has 2 vCPU.

## Amendment 6, 2026-12-04 (the second solver's memory measured on 40 plies and fitted again, so a coupon of the form's twenty ply rows, mirrored, keeps the check where it fits; for the founder to confirm with ADR-0046 amendment 11)

**Context.** ADR-0046 amendment 11 raises the coupon form to twenty ply rows, 40 plies mirrored, so a published 40-ply laminate is entered as printed. Amendment 5 starts the check on no model past 32 plies, the most it measured, so without new runs a 40-ply coupon would never have its second check. Measured 2026-12-04 in the same kind of cloud container as amendment 5 (4 vCPU, 15 GiB), CalculiX as the product runs it, the same 360 by 120 mm plate with a 6 mm hole, [45/0/-45/90]5s cut to 40 plies of IM7/8552: 5.21 GiB and 55 s at 9,872 elements, 9.58 GiB and 111 s at 18,442; our engine 1.04 and 1.84 GiB. The 32-ply run on 9,872 elements, made again, took 3.75 GiB against 3.76, so the container measures as before. The fit of amendment 5 gives 6.7 % and 2.7 % less than the two 40-ply runs, more than its margin.

**Options.** (1) Keep the check to 32 plies: rejected, a 40-ply coupon the form now takes would get no second check at any size. (2) Fit again on the sixteen runs and widen the margin to twice the new fit's largest miss (chosen). (3) Add a cubic term for the plies: rejected, four parameters already hold every run within 2.7 %, and two points at 40 plies cannot fix a fifth. (4) Measure 40 plies on 36,288 elements too: not done, it needs about 19 GiB, past the container's 15.

**Decision.** Option 2. `TWIN_MEMORY_FIT` is fitted again on the sixteen runs for the smallest largest miss: every run within 2.7 %; the 10-ply open hole, still left out of the fit, 7.44 GiB measured and 7.17 by the fit (3.7 % under). `TWIN_MARGIN` is 1.06, twice the largest miss rounded up (1.05 before). `ENGINE_MEMORY_FIT` holds the 40-ply runs within 0.6 % and is kept. `FITTED_PLIES` is 40; past it nothing is measured and the check is not started, as before.

**What it changes, at 8 GiB.** The most elements a model may have and keep the check: 4 plies, 40,626 (40,990 before); 8 plies, 36,151 (the same); 10, 33,834 (33,772); 16, 27,242 (27,243); 24, 20,154 (20,395); 32, 15,081 (15,490); 40, 11,532 (none before). A part's solve holds its elements by the same fit ([ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md), `part_solve.most_elements_for`): of a ceiling of 30,000 elements of 8 plies, 16 plies take 23,460 (23,455 before), 32 take 12,993 (13,407) and 64 take 4,853 (5,280).

**Evidence.** `cd fea && uv run pytest -q tests/test_calculix.py tests/test_checks.py tests/test_run_coupon.py` (80 passed, 2026-12-04) and `tests/test_part_job.py tests/test_part_design.py tests/test_values_input.py` (133 passed): the fit within 2.8 % of each of the sixteen fitted runs and the open hole within 4 % under it, the rule at 4 to 40 plies and its edge, not started past 40 plies. The runs' scripts and logs are kept with the benchmark's private results (B01 run 3), not in this repository. UNVERIFIED, as amendment 5: the host's own figures.

