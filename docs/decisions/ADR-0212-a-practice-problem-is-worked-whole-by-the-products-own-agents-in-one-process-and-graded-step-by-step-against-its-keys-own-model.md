# ADR-0212: A practice problem is worked whole by the product's own agents in one process, and graded step by step against its key's own model

- Status: Proposed; steps B and C of the practice loop (the runner and the scorer)
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("Yes, start steps A to C", on the practice-loop plan: a practice set, a runner that works each problem whole through the agents, and a score kept over time) | Drafted by: Claude Code
- Related: [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the question banks, the answer store and the spend cap), [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) amendment 11 (a request's stages on the part's page), [ADR-0206](ADR-0206-the-model-tree-is-built-by-the-agents-on-one-general-model-no-template-is-picked-first-and-a-part-stated-in-words-is-drawn-as-the-file-a-part-brought-in-is-read-from.md) amendments 9 and 10 (a part stated in words alone), `scripts/practice_bank.py`, `scripts/practice-run.py`, `scripts/practice-shown.ts`, `api/tests/test_practice_bank.py`, `.github/workflows/practice-run.yml`, `tests/practice-problems/` (the problems, from the practice set's own pull request)
- Area: api, assistant, process

## Context

- The question banks (ADR-0121) hold the assistant to one question at a time: a plan's steps, a value placed, an answer's words. None follows a problem from the customer's first message to the answer the page shows, so a fault in the hand-over between two agents, a solve that is refused, or an answer the page cannot give is never scored.
- The practice-loop plan (2026-12-10) adds a practice set of whole problems, each with a key: the part, its setup and the answers asked. A fifth of the set is held back in the private repository. Benchmarks stay paused until practice reaches 90 %.
- A request on the part's page runs through the orchestrator's stages, the start's planner and the CAD drawing, the part's planner, the approval's typed changes and check, the part job's solve, and the page's own code that answers from the result. A part with no file is drawn from the words (ADR-0206 amendment 9).
- Real-model checks are capped at $2 a day and $1 a run, and run in GitHub Actions on the founder's key.

## Options considered

1. **Drive the live site with a browser.** It is the customer's path exactly. It needs a signed-in account, a deployed head and minutes per page, it cannot replay stored answers, and every run spends on the hosted site. Rejected: too slow and too costly to run ten to fifteen problems a day.
2. **Call the API's routes through a test client.** The routes are the routes. They need a database, a signed-in project and the job worker, and the page's decisions (where a message goes, when an answer is given, what a step reports) are in TypeScript the routes never run. Rejected for now: half of the path would still be a copy.
3. **Follow the request in one process with the functions the routes and the page use (chosen).** The orchestrator, the planners, the typed changes and the checker are called as the routes call them; the drawing and the solve are the fea package's own commands; the page's decisions run in the page's own TypeScript (`practice-shown.ts`). No browser, no database. What it risks is the glue: the order of the calls is a copy of `main.py`'s and the page's, and a change there needs the same change here.
4. **Grade only the final answer.** Simplest. Rejected: a wrong answer would not say whether the statement was misread, the model built wrong, the solve refused or the answer worded wrong, and each has a different owner.
5. **Hold the answers to hand-typed numbers in the problem.** Rejected: a number in a problem file can leak into a prompt, and it goes stale when a solver is corrected. The key's own model is solved by the same job instead, and the hand values stay outside the repository as a check on that solve.

## Decision

- **A problem** (`anisotropy.practice-problem.v1`) is the customer's words (`ask`), the replies to a question back, and a key: the drawn part (or a STEP file beside it), the setup with places given by a point (`at_mm`, resolved to the nearest edge or hole), the answers asked (displacement, strength ratio, first ply failure, failure load, margin with a factor, largest stress, buckling load, trust), what the key says may not settle (`unsettled`), and tags. `practice_bank.problems(folder)` refuses a bank with any broken problem, naming every reason.
- **The run** (`scripts/practice-run.py --bank <folder>`) works each problem as option 3 describes, from the message to the answers the page shows. A problem with no file starts where a customer types it, in the workspace's start box: the box's own reading (`routeWorkspace`, `startsAPart`) decides, a template's first draft is asked for where the box asks for one (`draft.make_draft`, read by `draftOutcome`), and a statement that starts a part is carried whole to the part's page and planned as the page plans it, with no second reading. A draft opened on a template's CAD page, a section opened or the three offered ends the attempt at the read step. A problem with a STEP file is brought to the part's page and typed in its chat, where `readPartAsk` decides. Every model request goes through the answer store with replay rounds, so a rerun pays only for what changed. The drawings, solves and the page's answers are kept by digest beside the answers. The request's own limits (12 calls, the cost cap) are the site's.
- **The reference** is the key's own model solved once by the same part job; the answers asked are read from that result (a probe's displacement where the key places one, the lowest strength ratio, the margin as ratio over factor less one, the buckling load as the factor times each key load). A value the key or the reference's own checks call unsettled is not held to its number: the answer must say it cannot be trusted.
- **Four steps, each its own row:** read (every stage planned, nothing asked back that the key states, no number left unplaced), build (the model the agents built against the key's: shape, holes, plies, supports, loads, criterion, analysis), solve (the job ended, its checks passed or said), report (each answer asked, within 1 %, the ply named from either face, the criterion named). A step is graded only where the one before it ran. A flat panel's model is compared under 16 lays (eight in-plane turns, each also turned over), so a part drawn the other way round is the key's; a symmetric stack bent alone is compared on its out-of-plane holds; a buckling model's loads in proportion.
- **The score** is the share of problems solved whole and of each step, with tags grouped; `scores.json` in the store gains one row per run, and the report holds every attempt. The public log prints the score and the problems' ids alone.
- **Where it runs:** the "Practice run" workflow, started by hand, on the public set (`tests/practice-problems`), at most $1 a run, its answers kept as an artifact; the held-back fifth runs from the private repository with its own key, store and artifacts.

## Why (evidence)

- `cd api && uv run pytest -q tests/test_practice_bank.py`: 15 passed (2026-12-10), on made-up keys: a turned, mirrored and turned-over model is the key's; a wrong ply, load, hole, criterion and run is named; a margin given as a percentage is read; an unsettled value is held to "cannot be trusted".
- A smoke attempt with a scripted model (no spend, 2026-12-10) went through the orchestrator's two stages, the drawing, the part's plan, its approval and check, the part job and the page's answer, and was graded: read passed, build named the plies' thickness and direction that differed from the made-up key, solve passed, report named the first ply failure not given.
- The keys of batch 1 solved by the runner (`--references`, 2026-12-10) agree with the data thread's hand solves within 1 % for every answer the keys hold to a number (a file outside the repository holds both). Two keys read the displacement at a point that was not where their statement asked; the data thread moved them. Two solver findings came with it: a displacement called not settled while its last steps move it by 0.03 %, and a buckling twin that disagrees by a factor of thousands; both are with the FEA thread. Where only the solve's own check doubts a value and the key does not, the number or the doubt is accepted.
- That the copy of the routes' order in option 3 matches `main.py` and the page is UNVERIFIED beyond the smoke attempt; no real-model practice run has been made yet.

## Consequences

- A whole problem costs about $0.10 to $0.20 on its first run and nearly nothing on a rerun, so ten to fifteen fit the daily cap.
- A change to a part request's route, the part page's answers or the part job must be followed here, or the practice score drifts from what a customer sees.
- Problems are part problems only today: a coupon, plate, wing or repair stage reached from a part, and a first draft the start box opens on a template's CAD page, are recorded as not followed yet, and the attempt fails at the step it left.
- A fault the practice finds is fixed as a general ability (the founder's 2026-12-08 rule), never for one problem.

## How we will know it was wrong

- A problem the live site answers right is graded wrong here, or the other way round, when the same problem is asked on the site.
- A problem costs more than $0.25 on its first run, or a rerun with no change costs more than $0.02.
- The practice score passes 90 % while the paused benchmarks, restarted, fail at the read or build step.
