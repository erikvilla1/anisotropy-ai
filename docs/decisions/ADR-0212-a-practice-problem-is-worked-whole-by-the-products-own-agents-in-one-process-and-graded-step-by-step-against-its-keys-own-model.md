# ADR-0212: A practice problem is worked whole by the product's own agents in one process, and graded step by step against its key's own model

- Status: Proposed; steps B and C of the practice loop (the runner and the scorer); no longer run against a real model since amendment 14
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

## Amendment 1, 2026-12-11 (the first score read whole; the scorer's faults and step E's answers)

**Context.** The first score on the ten public problems (0 of 10 whole, $1.32) stopped at its $1 budget in its first run and wrote no report, and its per-step detail sat in an artifact and a job summary that the threads cannot reach from their containers. Reading every attempt, by a replay from the answer store at no cost, showed two faults of the scorer's own and twelve gaps of the product, kept in the findings list with their owners. The founder approved steps D to F of the plan on 2026-12-11 (relayed by the benchmark thread): the set grows to 50 with frequencies and progressive failure among its kinds.

**Options.** Keep the report in the artifact alone (rejected: no thread can read it); print the report and, when asked, each attempt's record to the job log for the public set only (chosen; the held-back workflow never does). For a budget stop, write no report (rejected: the attempts that ended are lost) or grade those that ended and name the rest (chosen). For a question's expected word, match it anywhere (rejected: "ply" was found inside "simply") or at a word's start (chosen). For a mesh study the key does not ask, count it a fault (rejected: it gives the same values and says how far each settled, as the part's page answers "how confident") or not (chosen); one the key asks and the solve leaves out stays a fault.

**Decision.** `--log-report` prints the report to the log, `--log-attempts` (the workflow input `log_attempts`) each attempt's stages, plans, questions and answers; a run stopped at its budget grades what ended, lists the rest as not ended in the report and `scores.json`, and exits 3. A key's `asks` match at a word's start; an unasked mesh study is no fault. Two answers are added: `frequency`, the lowest natural frequency of a key whose setup asks `"analysis": "frequencies"`, and `ultimate_load`, the progressive solve's ultimate factor times each load (and along an edge), of a key that asks `"analysis": "progressive"`, unsettled where the solve says its ultimate has not settled; of a progressive solve the first failure is its own, by Hashin's modes (the first failure factor times each load, the first event's ply and angle, the criterion named Hashin). A frequencies solve is held to its mass check in place of the balance of forces. A model's analysis is compared by its kind, and its count of modes only where the key states one. A failing ply is found named in any case ("Ply 7" opens a sentence). A sweep's answers (the key's `solve.sweep`) are held case by case: each case's displacement (at the key's first point, else the largest), lowest strength ratio and margin, from the cases the solve sets beside its first.

**Evidence.** Replays of the first score: runs 48683245678 (report, $0.00, 38 answers from the store) and 48683997224 (each attempt), on the branch of this amendment. `uv run python -m pytest -q tests/test_practice_bank.py` (api): 19 passed. The score stays 0 of 10 with the two scorer fixes.

## Amendment 2, 2026-12-11 (time per step, reported and never graded)

**Context.** The founder watched a live attempt on the cantilever panel problem take about 3.5 minutes and stop without a solve, and wants the agents faster. The Benchmark Researcher asked the runner to report, for each problem, the seconds of each step (read, build, solve, report) and the model calls made at it, from the runner's own timing, with each score; a separate thread owns the speed fixes and uses these numbers as its yardstick. Before this, the runner timed nothing: answers are replayed from the store in rounds, so a run's wall time says nothing of a customer's wait, and a batch's answers come back together.

**Options.** (a) The run's wall time per attempt (rejected: rounds replay every answer from the start, and in batch mode each round waits on the batch, so it measures the run, not the customer's wait). (b) Time each model call when it is first sent alone, keep the seconds beside its answer in the store, and add up the kept seconds of every call an attempt made at the step it stood at; time a drawing, a STEP file's reading and a solve when they are first made, kept beside them the same way (chosen: a replay or a rerun reports the time the work took when it was fresh, at no cost). (c) Estimate every call from its tokens (rejected as the measure: a call's wait depends on more than its length, but kept as the fallback for a batch's calls, below).

**Decision.** `assistant_live_common.Store` keeps the seconds of each answer sent alone (`times/<key>.json`, retries included, as a page waits); a batch's answers have none. The runner's model (`TimedModel`) tells the attempt working in its thread of each call and its kept seconds, and the tools of each drawing, reading and solve and its kept seconds; the attempt adds them to the step it stands at (`record["time"]`). The report gains a section "Time (reported, not graded)": each problem's seconds and model calls per step and the whole. A call answered in a batch is estimated from its output tokens by a line fitted over the store's timed calls (at least eight), marked ≈; a call with nothing to estimate it from, or a tool made before its time was kept, leaves the known seconds marked "+ ?". The page's own work (the browser's reading of a plan or a result) is not counted. The log and the scores table get one line of medians that names no problem, so the held-back run may print it. Nothing of the grade changes.

**Evidence.** `api/tests/test_practice_bank.py` (time added up, estimated and marked) and `api/tests/test_assistant_live_batch.py` (an answer sent alone keeps its seconds, a batch's none): passed. A scripted attempt through the runner (the step D scratch problem) recorded its calls and tool seconds by step, and a replay from the store reported the same time. A real run's numbers come with the next score.

## Amendment 3, 2026-12-12 (the live site's fast mode and request cap)

**Context.** Since 2026-12-11 the live site asks for fast mode on the stage list and the planners' plans (`ANISOTROPY_FAST_FEATURES` "plan_stages,plan_steps", about 2.5 times faster at twice the price) and stops a request at $0.60 where it stopped at $0.30 (ADR-0225 amendment 1, the founder's "Turn it on, raise cap to $0.60"). The runner still asked every call at standard speed under the $0.30 cap, so its time (amendment 2) was not the customer's wait, and the answer check's budget priced a fast call at half what it costs.

**Options.** (a) Leave the runner at standard speed and scale its time by the probe's factor (rejected: an estimate of what the site does, where the runner can do it). (b) Copy the two values into the runner or its workflow (rejected: they drift the next time the site's change by pull request). (c) Read the two values from the site's own settings, `wrangler.jsonc`, unless the run names others (chosen), and price fast calls at fast prices in the answer check's budget.

**Decision.** `as_the_site` gives a run the site's request cap and fast-mode calls where `--cost-cap` and `--fast-features` are not given (an empty `--fast-features` asks every call at standard speed), checked as the site checks them at startup (`settings.fast_features`); `memory-measure.py` takes them the same way. A batch run asks at standard speed where the site asks for fast mode, with the site's cap at standard prices (half): fast mode changes only how soon the same model answers, a batch's answers have no time to measure, and the scoring runs stay at batch prices; time is measured on runs sent one call at a time. `assistant_live_common.Spend` budgets a request that asks for fast mode, and counts an answer whose usage says fast, at fast prices. A fast request is a new request in the answer store: answers kept at standard speed are not replayed for it. The report's header names the fast calls and the cap.

**Evidence.** `api/tests/test_practice_run_site.py` (a setting read from its own line, not a comment; the site's values taken, the run's own kept, a feature that is not one refused) and `api/tests/test_assistant_live_batch.py` (fast budgeted and counted at twice the standard price): passed.

## Amendment 4, 2026-12-13 (a buckling step solved as the page solves it; an answer the judge did not grade is not passed)

**Context.** Re-score 2 of the public set (runs 49151718665 and 49154154818, main cd14eec7) and the first public memory run (49155152409) showed two faults of the runner's own. (1) The part's chat solves a plan's buckling step with the setup's analysis set to buckling (`part-chat.tsx`, `part_planner.buckling_setup`, ADR-0171 amendment 11) and keeps its own setup static; the runner sent the static setup, so the skin bay's buckling plan was solved and graded as a static answer ("the analysis is static, the key's buckling"). (2) When a run's budget ran out before the small judge was asked, `grades_of` graded every report with no verdict, so an answer whose key asks the judge passed for want of one: the memory run's two "wins" were two new answers the judge never read.

**Options.** For (1): (a) leave it and grade buckling keys by the result alone (rejected: the page's request is what is graded); (b) send the solve step's setup as the page does and grade what was solved (chosen). For (2): (a) pass the report on the automatic checks alone (rejected: the judge is part of the key); (b) fail the report (rejected: a grade the product did not earn either way); (c) leave the attempt not graded, as one stopped at the budget, so the next run asks the judge from the answers kept (chosen).

**Decision.** `solved_setup` sends a buckling step's setup with its analysis set to buckling, as the page does, and the attempt's built setup is the one last solved; the page's own setup stays static. An attempt whose key says what a good answer does, which showed an answer, and which the judge did not grade in the run is marked "not graded: the judge was not asked within the budget" and left out of the score and the memory measure (`not ended`), like one stopped at the budget; the log says so by its id alone.

**Evidence.** `api/tests/test_practice_run_site.py`: a buckling step sent as `part-chat.tsx` sends it, and an answer the judge did not grade left ungraded and reported so (passed). No evidence yet from a real run of a buckling problem.

## Amendment 5, 2026-12-14 (a kept tool answer is kept under the code that made it)

**Context.** The runner keeps each drawing, STEP map, solve, library find and page answer in the store's folder by the digest of what was asked, and each run takes the last run's store. Nothing of the code was in the digest, so a fix to the solver or the page was not seen: re-score 3 (run 49183713956, main 2c6733c9) replayed the inspection plate's mesh study solved at cd14eec7, before PR 745 changed how a study judges the stress at its holes, and graded the old check ("144 elements round a hole are not measured") as if the fix had failed. A page fix met by the same plan and solve would be replayed the same way.

**Options.** (a) Empty the tool folder at every new commit (rejected: a rerun at one commit would solve everything again, and the store's model answers, which are keyed by their prompts, would have to be split from it). (b) Key each tool answer by the whole commit (rejected: a change to the docs would solve every part again). (c) Key each answer by what was asked and by a digest of the files of the code that makes that kind of answer (chosen).

**Decision.** `CODE_BEHIND` names, for each kind of kept answer, the folders and files whose code makes it: the solver and drawing (`fea/src`, `api/src`, and `api/specialists` for a solve's skills), the library's find (`api/src`, `library`, the embedding model's pin) and the page's own answers (`lib`, `scripts/practice-shown.ts`). `code_mark` digests every file git tracks there, by its path and bytes (every file but caches where git cannot say), once a run. A kept answer is found again only under the same code. A rerun at one commit still replays it; a run after a fix to that code makes it again, and the key's own reference is solved again with the same code as the attempt.

**Evidence.** `api/tests/test_practice_run_site.py`: the mark changes with a file's bytes and not with a cache, and a kept answer is made again once its code's mark changes (passed). Marking the five kinds on the repository takes about 0.4 s.

## Amendment 6, 2026-12-14 (the site's switches of the start and of planning, as the site sets them)

**Context.** The site has three switches of how a statement is worked (`settings.py`): a working stage planned by its agents alone (`ANISOTROPY_AGENTS_PLAN`, ADR-0206 amendment 11), a plate stated with its sizes started on the one model in place of a first draft on the plate's page (`ANISOTROPY_PLATES_ON_MODEL`, amendment 16), and a statement that names no section worked there too (`ANISOTROPY_START_ON_MODEL`, amendment 33). The runner took the first only when the run named it and knew nothing of the other two: its start box (`practice-shown.ts`, `start`) read a plate as the site with both off. So a run could not show a plate worked from the start box with its switch on, which the model tree's thread asked to see before the switch goes on, and once the site turns a switch on, a run would go on working the site as it was.

**Options.** (a) A flag for the plates' switch alone (rejected: the same gap stays for the other two, and a run would still not follow the site). (b) Follow the site's `wrangler.jsonc` only (rejected: a pair of runs off and on, as the model tree's step 0 gate asks, needs each side named). (c) Each switch as the site sets it unless the run names it on or off, read as the site reads it at startup (chosen).

**Decision.** `SITE_SWITCHES` names the three. `as_the_site` reads each the run does not name from the site's settings with the site's own readers (`settings.agents_plan`, `plates_on_model`, `start_on_model`, the orchestrator on, as the runner works every statement as its stages), so a word the site would refuse is refused. The runner takes `--agents-plan`/`--no-agents-plan`, `--plates-on-model`/`--no-plates-on-model` and `--start-on-model`/`--no-start-on-model`; the workflow's inputs `agents_plan`, `plates_on_model` and `start_on_model` are each `site`, `on` or `off` (default `site`). The start box's reading carries the deployment's two start switches and gives the way the box takes, by the page's own `startWay`. The front door follows it: a plate started on the one model, and a statement that names no section worked there, go whole to the part's page as the chooser carries them (record `start`: "plate on the one model", "unplaced, on the one model"); a question that names no section goes to the FEA page and ends there. The report's header and the scores table name the switches a run had. On the public set, the plates' switch changes four statements (the drain panel, the fan housing panel, the hole plate mesh study and the inspection plate), each drafted on the plate's page with it off.

**Evidence.** `api/tests/test_practice_run_site.py`: each switch as the site sets it, a switch the run names kept, a word the site refuses refused, a plate with its sizes carried whole with the switch on and drafted with it off (passed). The start box's reading of the 32 public statements without a STEP file, each switch way: four differ, as above (scratch check, 2026-12-14). No evidence yet from a run with the switch on.

## Amendment 7, 2026-12-14 (a round that does not fit the budget whole asks what fits)

**Context.** Each round asks every attempt's next request together, reserved first on its estimate, and a round whose estimate passed what was left of the budget stopped the run. The estimates are on the high side (no prompt cache, an 800-token answer). Re-score 3's top-up (run 49189895898, main 0c997ce3, budget $0.40) sent its first round of 12 requests for $0.14, then stopped: the second round's 11 were estimated at $0.32 with $0.26 left, about two and a half times what the first round cost. Ten attempts were left unscored with most of the budget unspent.

**Options.** (a) Scale the estimates by what the run's answers have cost so far (rejected: a later request can be larger than the first ones, and the budget would then rest on a guess from the run). (b) Change the shared `resolve` the answer checker's runs use as well (rejected: that is the checker's tool, and it asks each feature's questions as one set). (c) In the runner, a round refused whole asks the requests that fit on their estimates, cheapest first, and the attempts left wait for the next round (chosen).

**Decision.** `fitting` takes the round's requests not answered yet, cheapest estimate first, while they fit what is left of the budget; one request alone, which is not batched, is held to its full price; and it returns strictly fewer than were refused, so asking again ends. `attempts` asks that part and goes on to the next round; when nothing fits, the attempts not ended are named and not scored, as before. Each part is reserved on its estimate, so the budget is still never passed.

**Evidence.** `api/tests/test_practice_run_site.py`: the cheapest that fit are asked and never the whole round, one request alone is held to its full price, a round that fits whole is not cut, and in a run the request that fits is answered and its attempt works on while the one that never fits is named (passed). No evidence yet from a real run.

## Amendment 8, 2026-12-15 (a key may name other setups of the same problem, and a load at failure asked alone leaves the loads' size free)

**Context.** The build step compared the attempt's supports and loads exactly with the key's, and the report held the first ply's failure to the key's ratio. Re-score 3's last run (49429183506, main 2b583a52) solved the tie strip, a strip pulled at both ends that nothing else holds, held only against moving as a whole, with a reference pull of 1 N at each end, and its failure load, 71.8 kN, was right. The scorer still failed it: the key holds one end and one long side and pulls the other end with 10 kN, and the ratio on a 1 N reference is not the key's. Both models give the same answers (FINDINGS row 235); a strip held as a whole is the statement's own words, and PR 785 makes the product say that pull.

**Options.** (a) Rewrite the tie strip's key as the free strip (rejected: a key held only against moving as a whole is the kind of setup that fails where it is not balanced, and a model built the key's way, which is right too, would then fail). (b) Compare supports by their effect, any holds that stop rigid motion alone being equal (rejected: it needs the reactions of both models, and it would pass holds that stop a strip narrowing, which change its answer). (c) Let a key name, beside its setup, the other supports and loads that set up the same problem (`same_as`), and, where the answers asked do not change with the loads' size, compare the loads in proportion and the first ply's failure by its ply and criterion (chosen).

**Decision.** `key.same_as` is a list of `{"supports": [...], "loads": [...]}`, each laid over the key's setup with its places named by points, as the setup's are; `problem_faults` refuses one that is not. `build_faults` reads the attempt against the key's setup and each `same_as` setup and keeps the reading with fewest differences. `size_is_free(answers)`: a failure, buckling or ultimate load is asked and nothing whose value changes with the loads' size (a displacement, a stress, a strength ratio or a margin); then the loads are compared in proportion, as a buckling analysis's already were, and where the failure load is asked the first ply's failure is held to its ply and criterion, its factor being that load over the size stated, which the failure load's own check holds. The tie strip's key names the strip pulled at both ends with no support. On the public set this changes two problems: the tie strip, and the splice plate (failure and ultimate load), whose loads are now compared in proportion.

**Evidence.** `api/tests/test_practice_bank.py`: a strip held only as a whole and pulled at both ends fails the key held at one end and passes once the key names it, the key's own setup still passes and a pull at one end alone does not; 1 N references pass where only a load at failure is asked and fail where a ratio or a displacement is asked; a first ply's failure on a reference load passes with its ply and criterion named and fails without them; a broken `same_as` is refused (practice tests 46 passed, 1 skipped). The tie strip's key read against its free twin on a drawn 320 by 60 mm panel: no difference (scratch check, 2026-12-15). No evidence yet from a run.

## Amendment 9, 2026-12-15 (the judge is shown what the scorer checked)

**Context.** The report step checks each number asked against the key's own solve, the ply and the criterion named, and how far the numbers can be trusted. The small judge then grades the answers' words against the key's `judge` words, but it was shown only the statement, the answers and those words. It could work the physics again and get it wrong. The tie strip (run 49450993902, main 1680fd0d) was solved right, with a failure load of 71,770 N on each of its 2 loads, matching the key. The judge failed it for not giving "the total pull (2 × 71,770 N ≈ 143,500 N)", though a strip pulled with F at each end carries F. A judge that recomputes can fail a right answer or pass a wrong one. The benchmark researcher agreed on 2026-12-15 that the judge should be told, on four conditions:
- its own PR;
- only what the scorer checked is shown;
- the change is marked where it starts;
- it is stated in the run's detail.

**Options.**
- (a) Change the judge's instructions in `assistant_live_common.judge_request`. Rejected: the answer checker's runs share them, and its banks would all change.
- (b) Correct each key's `judge` words where the judge misreads. Rejected: it mends one problem at a time and leaves the cause (done for the tie strip only, PR 795).
- (c) Chosen: show the judge, beside the answers, what the scorer checked: each thing asked, the reference's value and whether an answer gives it. Tell it to take these as checked and to grade how the answers say them.

**Decision.** `practice_bank.checked_for_judge` lists what `report_faults` checks, as `{"what", "value", "given"}`:
- each number asked, with its unit (a margin also as a percentage);
- a value that does not settle, which an answer should say cannot be trusted yet;
- the ply that fails first, counted from either face, and the criterion;
- whether the trust is said.

`report_faults` records these as it checks, and its faults are unchanged. `practice-run.judge_item` adds them to the judge's item as "checked by the scorer", with the share a number is held to and words telling the judge to grade wording, completeness, units and honesty about what is not known, and not to work the numbers again. This is added only where the solve ended done and the key's model and reference are given. The memory measure passes them too. Nothing the scorer does not check is shown. Every judge prompt changes, so scores before and after are not comparable: each row of the scores table now carries `judge_item` (2 from this change; rows without it are 1). The attempts a run keeps are its own only, so stored answers of earlier runs cannot be judged again without working them. The judge is new for each problem from its next run, and the next re-score of the whole public set at one commit is the first comparable one.

**Evidence.** `api/tests/test_practice_bank.py` checks that each value is listed with whether it is given, and that the faults are the same as before. `api/tests/test_practice_run_site.py` checks that the item carries the checks only where the solve ended done, and is as before without the key's model and reference. Practice tests: 48 passed, 1 skipped. No evidence yet from a run.

## Amendment 10, 2026-12-18 (a check the key's own model fails is the problem's, not the attempt's)

**Context.** Re-score 5 (2026-12-18, run 50236661586, live 4150c53e) ran the shelf with a 1 kg mass at a front corner. Its solve failed the displacement check, and so did the key's own model. A shell that bends with shear moves without limit under a point force, so the displacement there does not settle on any mesh. The solve step faulted the attempt for this ("check failed", "not settled"), so the problem could never be right. The report step already holds such a value to the number or to the doubt (`flagged`, amendment 1).

**Options.**
- (a) List the displacement under `unsettled` in the shelf's key. Rejected: it mends one problem, and the solve step would still fault the check.
- (b) Chosen: `reference` keeps the checks the key's own model fails (`own_failed`), and whether any of its own checks shows the mesh settled (`own_settled`). `solve_step_faults(job, ref)` does not fault an attempt for a check in `own_failed`, nor for "no check shows the mesh settled" where the key's own solve shows none either. A check the key's model passes still faults an attempt that fails it.

**Decision.** (b), under the founder's word of 2026-12-18 that the practice problems make no mistakes ("Make sure that the problems being solved make no mistakes and goes with software mission").

**Evidence.** `api/tests/test_practice_bank.py::test_a_check_the_keys_own_model_fails_too_is_the_problems_not_the_attempts`. Practice tests: 40 passed. The shelf's key solve: displacement 1.0599, 1.0642, 1.0669 mm away from the force, 1.4 % left, failed; the attempt's solve is the same.

## Amendment 11, 2026-12-24 (a plate's statement goes to its card first, as at the start box; not yet confirmed by the founder)

**Context.** Since 2026-12-23 the start box reads a layered plate stated with its sizes into a card, and an engineer confirms the card before anything is set up (ADR-0233). The run still sent every such statement to the agents, the way the box took before the card. The page's own rule (`readsAsPlate`) sends 15 of the 17 problems scored so far to the card, so a score made without it would be a score of a way the box no longer takes first.

**Options.**
- (a) Keep scoring the agents' way and say so. Rejected: the score is meant to be of the product as it stands.
- (b) Drive the live site in a browser. Rejected for now: it needs a signed-in account, and a rerun could not replay from the store.
- (c) Follow the card, and stand the confirmed plate's solve and answers on the part's, which the run already does. Tried on 2026-12-24 and rejected: the part page does not answer the card's own questions ("What is the largest σ1?"), so the score would mark down a page the customer never sees.
- (d) Chosen: follow the card, the plate's own run and the card's own answers, each with the product's own code.

**Decision.** `practice-shown.ts` says whether a statement reads as a plate, and `Attempt._plate_card` works the card.
- The statement is read by `statement_reader.make_reading`, through the answer store like every other request.
- A choice the card leaves open is picked as the problem's owner would pick it: the pick whose plate is nearest the key's model (`card_ways`, `build_faults`). It is taken by code, so nothing of the key reaches a model, and the record lists it. What the card assumes is not touched: the grade finds it if it is wrong.
- What is missing is said with the problem's next reply, and the statement is read again with it. It counts as a question asked.
- The card is confirmed when nothing is open and it answers everything asked. Otherwise the statement is opened without it, and goes the way it went before, with the problem's replies untouched.
- A confirmed plate is run by the command its page's job runs (`run_coupon.py`, `Tools.run_plate`), with its mesh study and its second solver. Its checks are the page's own (`readQa`), each under the name the scorer knows it by.
- Each question the card lists is answered as `plan-card.tsx` answers it (`plateAnswer` in `practice-shown.ts`): the trust answer, a value read at a place from the stored result, an answer in words from the run's fact sheet, or the verdict beside its number. A place given in words and an answer in words are asked of the model through the answer store, with the API's own view, schema and guard.
- For the grade of what was built, the same values are stated as a part by the fea package's own words (`part_as_plate`, through `scripts/practice-plate.py`). The holds the card puts at the corners against moving as a whole are left out of it. A plate's run works every criterion it has the strengths for, so the criterion built is the key's when the run worked it.

**What the score does not cover.** The page's drawing of the plate and its pictures. Scores before and after this amendment are not comparable for a problem that goes to the card.

**Evidence.** `api/tests/test_practice_run_card.py`, on a made-up plate: a card with nothing open is confirmed, run once and answered with no agent asked; a value the card reads at a place is read from the plate's own result; a run that fails ends there with its reason; a missing ply thickness is settled by the reply; an open choice is picked and recorded; a statement the card cannot answer whole, or that is about no plate, goes on as before with its replies; the plate's values are stated as a part. The fields a run keeps without its arrays gave the same checks, trust answer and answers as the whole file, compared on one real run of 2026-12-24. No evidence yet from a paid run.

## Amendment 12, 2026-12-24 (the card's picks, a reading that breaks and a point read are scored as on the site; not yet confirmed by the founder)

**Context.** The first scored run through the plate's card (amendment 11) marked down two problems for what the run itself did, not the product.
- A statement that says "simply supported" is asked on its card whether the edges can slide along themselves. The run picks the answer that builds the key's model, and it picked the wrong one: the comparison left out the turn along the edge that the key's own solve holds (ADR-0169 amendment 8). The two answers differ by about 2 % in deflection, more than the 1 % an answer is held to.
- A statement whose reading broke in code ended there. The site's box catches the error and goes on without the card.
- The plate's page reads a place from the stored result and marks no point on its model, so a value it did read at the asked place was scored as a point not read.

**Decision.**
- A simply supported edge is compared with the turn it is held in. For the grade, an edge that leaves that turn free is still the key's: engineers state it both ways, and the numbers decide. For a pick, the two are told apart (`build_faults`, `exact`), since the problem's owner knows which one they mean.
- A reading whose code breaks shows no card, and the statement goes on as on the site. The record keeps the error, so the fault is reported and not hidden.
- A point the plate's page read a value at counts as a point the setup marks.

**Checked.** The same plate solved with each answer to the card's question: with the edges held along themselves the lowest strength ratio is the key's to 0.1 %, and with them free it is 1.5 % lower. Tests: `test_practice_bank.py`, `test_practice_run_card.py`.

## Amendment 13, 2026-12-25 (a plate's Tsai-Wu term and a value its page read over the whole plate are graded as the page states them; not yet confirmed by the founder)

**Context.** The second scored run through the plate's card marked down two models that were the key's.
- A plate judged by Tsai-Wu was stated for the grade with its criterion and without its interaction term f12*, so it differed from a key that states the same term.
- A cantilever's tip deflection was given right, read as the largest over the plate. The key marks a point at the tip, and the plate's page marks none on its model (amendment 12), so the grade called the point not read.

**Options.** (a) Count the place of the largest value as a point read. Rejected: the largest value of a tip that twists sits at a corner, not at the key's point, though both answer the question asked. (b) Chosen: hold such a page only to the points it did read.

**Decision.**
- The term the card took is stated with the criterion. It is the card's own, never the key's.
- What is built records whether its page marks points (`marks_points`). A page that marks none is held to the points it did read a value at: one the key has not is still a fault. A key's point it did not read is none, since the report step holds the value given to the key's within its share. A part's page marks its points, and is held to them as before.

**Checked.** `test_practice_bank.py::test_a_page_that_marks_no_points_is_held_only_to_the_points_it_read`, `test_practice_run_card.py::test_a_plate_judged_by_tsai_wu_is_stated_as_a_part_with_its_interaction_term`.

## Amendment 14, 2026-12-25 (the practice set is no longer run against a real model; confirmed by the founder)

**Decision.** By the founder, 2026-12-25, of a list of the paid tests with what each would change to: "Yes let's do the cuts, fix code, find any bugs etc". The "Practice run" workflow is removed, the measure of ADR-0222 amendment 6 that it could run with it, and so are the held-back problems' runs. What holds the agents to whole problems from here is a new benchmark's exam and the real repair and joint problems, which are asked again only where the product missed.

**What stays.** The problems, their keys and the scorer (`tests/practice-problems`, `scripts/practice-run.py`), which the tests read and which cost nothing: `--references` solves the keys alone and `--dry-run` says what a run would send. Bringing the runs back takes the workflow from the repository's history and the founder's word.
