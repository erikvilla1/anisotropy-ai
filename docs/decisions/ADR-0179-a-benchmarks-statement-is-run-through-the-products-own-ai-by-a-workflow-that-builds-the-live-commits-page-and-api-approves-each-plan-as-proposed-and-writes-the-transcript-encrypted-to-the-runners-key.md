# ADR-0179: A benchmark's statement is run through the product's own AI by a workflow that builds the live commit's page and API, approves each plan as proposed, and writes the transcript encrypted to the runners' key

- Status: Proposed; a message as long as the assistant takes, and a statement that fits sent whole, since amendment 1; a statement with no STEP file starts in the start box since amendment 2; a run keeps to a budget in dollars and its cost is kept, since amendment 3
- Date: 2026-12-04
- Decided by: Founder, 2026-12-02 ("our Ai in the software needs to be able to solve the benchmarks", on what a benchmark examines; benchmark documentation internal only) and 2026-12-04 ("Both", on a verdict run on the live site and repeat runs on GitHub, the cost accepted); the approval, the build and the encryption chosen by the benchmark runners' rules (rule 15, 2026-12-04) | Drafted by: Claude Code
- Related: [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the Assistant check), [ADR-0138](ADR-0138-a-robot-asks-the-question-banks-on-the-live-site-in-a-browser-as-a-customer-grades-each-answer-by-fixed-checks-then-a-small-model-and-opens-an-issue-only-when-one-fails.md) (the site check's browser and `ask`), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (the day's cap of model calls), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the plan and its approval), [ADR-0172](ADR-0172-a-part-is-worked-on-a-page-of-its-own-its-step-file-held-in-the-pages-memory-each-wall-drawn-by-role-every-sentence-planned-in-the-chat-and-one-approval-that-sets-it-up-and-solves-it.md) (the part page); `.github/workflows/benchmark-run.yml`, `scripts/benchmark-run/run.ts`, `scripts/benchmark-run/transcript.ts`, `scripts/benchmark-run/transcript-recipient.pem`, `scripts/benchmark-run/README.md`, `tests/benchmark-statements/`, `tests/benchmark-run.test.ts`
- Area: process, assistant

## Context

- Each benchmark (B01 to B06) is a published problem with private reference values and pass marks, run by a runner of its own. The founder said on 2026-12-02 that the product's own AI must solve each one, and that benchmark documentation is internal: not on the site, in the product or in the public repository.
- The runners write each benchmark as a customer would state it (`problem-statement.md`, frozen), with a STEP file where the shape needs one. The verdict run gives it to the AI on the live site through the founder's browser, which needs his computer on and his sign-in. On 2026-12-04 he answered "Both": the verdict on the live site, and repeat runs on GitHub after code changes.
- The repository is public: a workflow's inputs, logs and artifacts can be read by anyone.
- The Assistant check (ADR-0121) asks the question banks of the API with the real model; it does not drive the page, drop a file, approve a plan or wait for a solve.
- The chat's box takes 2,000 characters (`maxLength` of its textarea); the planner reads at most 1,000 of one message (`PlanRequest.ask`, `api/src/anisotropy_api/schemas.py`). B01's and B03's frozen statements are 2,094 and 2,027 characters.
- A plan the AI proposes waits for the customer's Approve (ADR-0144). The runners' rule 15 (2026-12-04): pressing Approve is a customer's act, on the plan exactly as proposed; a plan is never edited or rejected to steer it, and every approval is recorded. A question the AI asks back is answered only with facts from the statement.

## Options considered

Where the repeat run happens:

1. **The live site from a workflow.** The real deployment, but behind Cloudflare Access (a service token in a secret), on the production database and its daily caps, and every run's solves on the hosted containers. Rejected.
2. **The API alone, as the Assistant check calls it.** No browser, but the page's own flow (the file's read, the plan card, the approval, the job followed to its end) would be written again in a script and could drift from what a customer uses. Rejected.
3. **The page and the API of the live commit, built in the job with CalculiX, Gmsh and a database, and a real browser** (chosen). The same code the customer meets, the page's own flow, any statement whether or not it has a STEP file; no production data touched; reproducible at a named commit. The hosted queue and containers are not exercised: a fault of theirs shows only on the live site.

Where the transcript goes:

4. **The log in the clear.** Public: breaks the founder's rule. Rejected.
5. **An artifact alone.** Also readable by anyone signed in to GitHub, and the runners' cloud containers cannot download artifacts through their proxy. Rejected as the only copy.
6. **A private bucket.** A write key in a secret and a read key for each runner. More to set up and hold. Rejected for now.
7. **The log, encrypted to a public key in the repository** (chosen): `openssl cms` (installed on the runners; age is not) to a self-signed certificate, AES-256; the private half kept in the project's files, never in the repository or a secret a job can print. The same block is also the artifact.

## Decision

- **The workflow** "Benchmark run" (`.github/workflows/benchmark-run.yml`), started by hand or with `gh api`: inputs `statement` (a folder of `tests/benchmark-statements/`), `replies` (a JSON list of strings), `commit` (empty: the commit of the newest Deploy of main whose deploy job ran; a named one must be on main, so no outside code is built with the model's key), `calls` (the most model calls, 80; passed as `ANISOTROPY_MODEL_CALLS_PER_USER_PER_DAY`, so past it the API answers as the site does past its cap) and `minutes` (240). It checks out the commit, lays the statements and the runner of the workflow's own commit over it, installs CalculiX, Gmsh's library and the embedding model, builds the site against the API in the job, starts the API with the real model (`claude-opus-5-5`, the site's) and Postgres, and runs the conductor. The commit built is recorded in the transcript and the log.
- **A statement** is `statement.md`, split into messages by a line `---` where a customer would send the next one, each at most 1,000 characters so the planner reads it whole (one over 2,000 is refused before anything starts); at most one STEP file of plain geometry, which starts the run on the part page; and an optional `run.json` naming another page. B01 and B03 are split in three, the words unchanged (`tests/benchmark-run.test.ts`).
- **The conductor** (`scripts/benchmark-run/run.ts`) drops the file and waits for the walls to be read, sends each message with the site check's `ask`, then presses Approve on each plan exactly as proposed and waits until every approved step has ended and the page stands still. It never edits, rejects or picks among a plan's options, never presses a design's Apply or Keep, and types nothing the statement and `replies` do not say. It stops when every message is sent and the page stands still, at 12 approvals, or at the time limit. A question back on the last turn ends the run with that reason; the runner answers in the next run's `replies`, and the conversation runs again from the start, so each run is reproducible from its inputs.
- **The record**: `transcript.json` and `transcript.md` (each turn, what was sent or pressed, every chat message and plan card with its steps, the page's text), `network.jsonl` (every request the page made of the API with its answer, long strings cut to their length and digest and lists to 400 items), screenshots, `model-calls.csv`, and the API's and the site's logs, packed and encrypted to `scripts/benchmark-run/transcript-recipient.pem` in the log and the artifact. In the clear: counts, times, the stop reason (a failure's own words only inside the transcript) and the model's cost.
- **What is public.** Only the problem statement, as a customer writes it, and its STEP file of plain geometry live in the repository, and they become public with it. Their source, reference values, pass marks, examiner notes, results, comparisons and anything from a licensed run never go in the repository or in a workflow's log or artifact. The AI's attempt is in the log only encrypted.
- **Nothing judges.** The runner decrypts the transcript and compares it with the reference privately.

## Why (evidence)

- Local run, 2026-12-04, of B01 on this branch with the API, Postgres 16 and the built site, no model key: the STEP file read in 1 s ("Plate, 1 walls", the hole read), three messages sent, the planner answering that plans are not available, `network.jsonl` holding `POST /v1/part-maps` and three `POST /v1/part-plans` with the file's text cut to `<7140 characters, sha256 …>`, the transcript written, then packed, encrypted to the committed certificate, cut out of a log-shaped copy with timestamps and decrypted with the private half.
- `npx tsx --test tests/benchmark-run.test.ts`: 8 pass (the statements' sizes and words, the start page, replies, the cut, the transcript's order).
- A run with the real model: no evidence yet. UNVERIFIED until the first workflow run.

## Consequences

- A runner repeats a benchmark after any change without the founder's computer, at the live commit or any other; the verdict still comes from the live site (rule 15).
- Each run spends model calls (at most `calls`) and up to 330 minutes of a runner; a public repository's minutes are free.
- The conductor depends on the page's test ids (`part-file-input`, `part-read`, `plan-card`, `plan-approve`, the steps' `data-state`) and on the site check's `ask`; renaming them breaks a run, as it breaks the site check.
- The hosted queue, solver containers and Cloudflare Access are not exercised here.
- The statements are public; the transcripts are readable only with the private half, and anyone holding it can read every run.

## How we will know it was wrong

- A statement's run here and on the live site at the same commit differ in what the AI set up or reported, for a reason of the build rather than the AI.
- A runner cannot read a run's transcript from the log, or a transcript misses a tool call the network log of the live site shows.
- A run stops before the AI has finished for a reason of the conductor (a plan it cannot approve, a page it waits on forever) more than once in five runs.
- Words of the transcript are found in the clear in a log or artifact.

## Amendment 1, 2026-12-04 (a message as long as the assistant takes; a statement that fits is sent whole)

**Context.** ADR-0144 amendment 4 lets one message to the assistant hold 6,000 characters (`MAX_MESSAGE`, in the API's schemas and every chat's box), so the box and the planner now take the same size. The run still refused a message over 2,000 characters and named any over 1,000, so a statement longer than 2,000 had to be split although the product reads it whole.

**Options.** (1) Keep 2,000 and 1,000: rejected, the run would split what a customer now sends as one message, and test the product as it no longer is. (2) **Take the product's own limit (chosen):** `BOX_LIMIT` and `PLAN_LIMIT` in `scripts/benchmark-run/transcript.ts` are `MAX_MESSAGE` from `lib/studio-api.ts`, so the run follows the product whenever the limit moves. A statement that fits one message is sent whole, as a customer pastes it; only a longer one is split by `---`. Which statements in `tests/benchmark-statements/` drop their `---` lines is the benchmark runners' choice, each with its words unchanged.

**Decision.** Option 2. Drafted for the benchmark runners, to follow ADR-0144 amendment 4.

**Evidence.** `node_modules/.bin/tsx --test tests/benchmark-run.test.ts`: 9 tests pass, among them one holding both limits to `MAX_MESSAGE`; the statements in the repository are unchanged and still pass.

## Amendment 2, 2026-12-04 (a statement with no STEP file starts in the workspace's start box)

**Context.** A statement with no STEP file started on `/workspace/fea`, while a customer with no file starts on the site at `/workspace`, the start box, which routes the message itself: to a section, to a first draft on a CAD page (ADR-0163), or to a question asked back under the box. The benchmark thread's rule for the exams is that the repeat starts where a customer does. `run.json` could name `/workspace`, but the run then waited five minutes for a chat box that page does not have.

**Options.** Keep `/workspace/fea` and say in the README why: rejected, since the start box's routing is part of what a customer meets. Start in the start box (chosen). Start on the page the start box would open, computed here: rejected, since that copies the page's routing instead of running it.

**Decision.** With no STEP file the run starts at `/workspace`. Each message is typed in the start box until one opens a page, a turn "Typed in the start box" with what the box said under it; that page's chat answers the message it carried, each plan it proposes is approved as before, and the rest of the messages are sent in its chat. A question asked back under the box is answered by the next message there. The run stops, saying why, when the box makes no first draft and says why, or asks which section should take the message: choices the runner never makes. A statement with a STEP file starts on the part page, where the start box's "Bring a part (STEP)" link takes a customer. `run.json` may still name another page. Asked for by the benchmark thread, 2026-12-04; the founder has not confirmed it.

**Evidence.** `npx tsx --test tests/benchmark-run.test.ts`: 10 pass, after amendment 1 merged (the start page of a statement without a STEP file, the start box's turn in the transcript). Local run, 2026-12-04, on a build of this branch with no model key: "a 250 mm tension coupon of IM7/8552 [0/90]2s, pull it 1 mm" typed in the start box opened `/workspace/fea`, whose chat set up the coupon, and the next message went to that chat; "hello, I have something for you" stopped at "Which section should take this?". The draft path (a question under the box, a CAD page opened) needs a model: UNVERIFIED until a run with one.

## Amendment 3, 2026-12-25 (a run is for a benchmark not yet passed, keeps to a budget in dollars, and its cost is kept in the cost table; confirmed by the founder)

**Context.** A run was held to a number of calls, 80 unless changed, whatever they cost, and what it spent was only in its log.

**Decision.** By the founder, 2026-12-25, of a list of the paid tests with what each would change to: "Yes let's do the cuts, fix code, find any bugs etc".
- A run is for a new benchmark. One that has passed is not examined again, unless a change to what the product computes or is told makes its result doubtful and the founder asks (`docs/agents/subagents/benchmark-runner.md`).
- `budget`, 1 US dollar unless changed and at most 3, is the most a run may spend. The API it builds holds it as the live site holds our checks' (`ANISOTROPY_CHECKS_MODEL_USD_PER_MONTH`, ADR-0138 amendment 7): the run's database is new, and its requests have no email. The number of calls stays as a second limit.
- Its calls are written to the cost table with the answer checks', each at the price the API recorded.

**Evidence.** `cd api && uv run pytest tests/test_assistant_guards.py tests/test_model_costs.py` holds the limit and the record. A run of the workflow with them: UNVERIFIED, as none was paid for.
