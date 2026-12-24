# ADR-0234: Identical plates and parts are solved once, and each person is filed their own copy; switched off until the founder says

- Status: Proposed; a plate's solve is taken while the job that made it still draws since amendment 1; switched on since amendment 2
- Date: 2026-12-23
- Decided by: Founder, 2026-12-23 ("start the many user brieg", the brief that says to solve an identical model once and to ship it switched off until his yes); how it is built is the draft's proposal and not yet confirmed; 2026-12-23 ("After one small improvement", his answer to whether to turn it on for everyone: once amendment 1 is live) | Drafted by: Claude Code
- Related: [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) (the queue and its solvers); [ADR-0104](ADR-0104-behind-the-sign-in-a-run-a-job-its-files-and-a-coupon-are-their-owners-alone-a-stranger-is-answered-as-if-there-were-none-and-the-local-api-narrows-nothing.md) and [ADR-0106](ADR-0106-behind-the-sign-in-each-person-has-a-folder-of-coupons-of-their-own-on-the-disk-and-in-the-store-and-the-coupons-already-saved-stay-where-they-are.md) (each person's jobs and folder are their own); `api/src/anisotropy_api/reuse.py`, `fea/src/anisotropy_fea/kept_solve.py`, `fea/tools/run_coupon.py`, `worker/solver-queue.ts`
- Area: api, fea, hosting

## Context

- The hosted tier has ten solvers. A plate's run holds one for about four minutes: one recorded run took 259 s, of which 167 s were the solvers' own steps (the plate's mesh settled 54 s, our engine 74 s, CalculiX's record 19 s, the mesh study 19 s), 59 s the drawings and the package, and the rest the small steps, the start and the uploads.
- When many people work the same stated problem, each of them files the same model. Thirty such runs are three rounds of ten solvers, all to compute the same numbers.
- A person's job, files and coupon are theirs alone, and nothing about another person's work may show.

## Options considered

1. **Leave it.** Every run solves. Simple, and thirty people wait for three rounds.
2. **Let the later people read the first person's job.** No copy to make. Rejected: a job, its files and its coupon are one person's, and the name, the date and the notes in them would show.
3. **Keep the answers by a few of their inputs** (size, plies, load). Rejected: an input left out of the list gives someone another model's answer, and nobody would see it.
4. **Keep the solve by a digest of every input as sent and of the solver's code, and make each person's own files from it (chosen).** An input that differs in any way, even in how a number is written, is another solve. The cost of a needless difference is minutes; the cost of a wrong match is a wrong answer.

For a job whose identical twin is running now: (a) solve it too; (b) hold a solver while it waits; (c) **leave it in the queue and ask again (chosen)**, so that a waiting job holds no solver.

## Decision

- **The key.** `jobs.solve_key` (migration 0039) is `<build>-<digest>`. For a plate, the digest is of every row of its form as sent but who filled it in, the date and the notes. For a part, of its STEP file's bytes and its whole request. The build is the digest of the solver's code and data, its locked dependencies, the Dockerfile, the CalculiX program and the settings a solver reads. A solver whose own build is not the key's solves for itself and keeps nothing.
- **Always solved fresh:** the founders' and the reviewers' sign-ins, who run the benchmarks; a job with no sign-in; the tests other than a plate; coupons run from their folder or from an Excel form; wings, repairs and layup designs.
- **Waiting.** A solver takes a job up when its solve is kept, or when no other running job has the same key, under a database lock on the key. Otherwise it answers 425, the job stays `queued`, and its message comes back 15 to 45 s later. When the first solve fails, the next job asked about solves. After two failures within an hour, or a solve that ended with nothing kept, the rest stop taking turns.
- **What is kept.** Only the solve of a job that ended done, with the second solver's check run or left out for the model's own reason, never one this run or this machine cut short. It lies in the store under `solves/`, apart from everyone's files, for at most seven days and only while the build is the same. The coupon's name, the digests of its files and CalculiX's clock are taken out before it is kept.
- **A plate's next run** names its own coupon, writes its own specs and decks, and holds what it was handed to those specs: a kept solve of another model is left, and the plate is solved. The solvers' files are laid into its own attempt in its own name. The record, the quality checks, the drawings, the case page and the package are made afresh.
- **A part's next run** is filed the kept files and outcome under its own job.
- **What a person sees.** Their own job, which waits and then ends sooner. No page, answer of the API or console line says a solve was reused. `jobs.solve_reused` says it to us.
- **The switch.** `ANISOTROPY_REUSE_SOLVES`, `off` in `wrangler.jsonc`. With it off no key is filed and nothing is kept.

## Why (evidence)

- `cd fea && uv run pytest tests/test_kept_solve.py`, with real solves: a person's plate laid in from a kept solve ends with the same files, byte for byte but for the clock and the digests of the spec that names who filled it in, as the same plate solved afresh under the same name; the answer, the result and every quality check are the same, with the plate's shape followed too; nothing in the kept files or in the second person's folder, console or progress names the first; a kept solve of the plate under another pressure is not taken.
- `cd api && TEST_DATABASE_URL=... uv run pytest tests/test_reuse.py` (18 passed), with stand-ins for the solvers: thirty people with one plate make one solve and have thirty jobs with files of their own; changing any one of the form's rows, each tried in turn, is another solve; so is any part of a part's request; when the first fails the next solves; a founder's, an unsigned and a switched-off run solve afresh; another build's solve is not taken; the API's answer for a reused job has no word of it.
- On a private copy of the site held to the hosted size, 2026-12-23, with real solves: three people ran one plate and a fourth the same plate under another pressure. Two solves were made. The three people's fields files (278 MB each) were the same to the byte, and the fourth's was another. A job that solved held its solver for 211 s, one that took a kept solve for 81 and 82 s.
- On the same copy, with recorded solves played back at their own pace on ten solvers: thirty people with one plate made one solve. The last had an answer after 517 s and the middle one after 390 s. Thirty people with thirty different plates waited 753 s and 433 s.

## Consequences

- Thirty identical runs cost one solve and thirty shorter runs, not thirty solves.
- A person's own record says the plate was run in their name on their day, as every record does; that the numbers came from a kept solve is known to us alone, by `solve_reused`.
- The first of several identical jobs ends a little later, by the upload of the kept copy.
- A few people with one plate, when solvers stand free, wait longer than if each had solved: in the run with three, the second and third had their answer after 245 s, where one that solved had it after about 120 s. The gain comes when there are more people than solvers. Keeping the solve as soon as it is made, not when the first job has ended, would take about 80 s off that wait; it is not built.
- Every change of the solver's code empties the kept solves. That is intended.
- A new setting that a solver reads must be named in `reuse.SETTINGS`; a test fails until it is.

## How we will know it was wrong

- A job marked `solve_reused` differs in any number from a fresh solve of the same input.
- People whose inputs are the same in meaning are often solved apart because the form states them differently: then the key is taken from the built model.

## Amendment 1, 2026-12-23 (a plate's solve is taken as soon as it is made; not yet confirmed by the founder)

**Context.** The record kept a solve when the first job had ended, drawings, package and uploads included. In the run with three people on one plate, the two who waited had their answer after 245 s, about two minutes after they would have had it by solving for themselves.

**Options.**
1. *Let a waiting job solve for itself when a solver stands free.* Rejected: ten free solvers would then make ten identical solves, and the thirty would again wait for rounds.
2. *File the solve as soon as the tool has left it (chosen).* The run tool leaves it once both solvers and the mesh study have ended, before the drawings.

**Decision.** Option 2. The solver's look at its running job files the solve when the tool has written the last file of it (`reuse.is_whole`), and the job's end files it only if that has not happened. A solve taken this way stands whatever becomes of the first job's drawings: every solver and check it needs has run. A part's solve is still kept at the job's end, because a part has no drawings to wait for.

**Evidence.** `cd api && TEST_DATABASE_URL=... uv run pytest tests/test_reuse.py`: 21 passed; a second person takes the solve while the first job still draws, and also when that job then stops. On the private copy, with real solves, two people waiting for a third's plate had their answer after 205 s, where those who solved had it after 154 and 160 s, and the three fields files were the same to the byte. With recorded solves, thirty people with one plate had it after 298 s for the middle one and 480 s for the last, where they waited 390 s and 517 s before this amendment.

## Amendment 2, 2026-12-23 (switched on; confirmed by the founder)

**Context.** The record shipped with `ANISOTROPY_REUSE_SOLVES` at `off` until the founder's yes. He was shown the load test's numbers and asked whether to turn it on for everyone.

**Options.**
1. *Turn it on as first built.* Rejected by the founder: a person who waited for another's plate had the answer later than by solving for themselves.
2. *Turn it on once amendment 1 is live (chosen).*
3. *Leave it off.* Rejected by the founder.

**Decision.** `ANISOTROPY_REUSE_SOLVES` is `on` in `wrangler.jsonc`. Nothing solved before this deploy is reused, because no solve was kept while it was off. Setting it back to `off` with a deploy brings every run back to its own solve; no data has to be undone.

**Evidence.** Amendment 1's numbers, from the private copy. No evidence yet from the hosted site.
