# ADR-0144: One planner in the API turns an engineer's sentence into a plan of typed tool steps, the server checks it, and one approval applies it and starts the run

- Status: Proposed; a long run of spaces in a message is shortened as it arrives, and every reader of a message is held to a time, since amendment 48; a pulled coupon's length or width is set only where every result asked for is of a kind that has none in it since amendment 41; a pulled strip's test and a value's loading type are set by the plan where none is since amendment 40; a pulled coupon's size that no answer needs is set by a step of the plan and not asked for since amendment 39; a conversation names what its answer leaves out since amendment 38; a joint's or a repair's plan stands without a part it could not plan and names it, since amendment 36; a coupon's or a plate's run step is settled by the server from its job, and every answer step is carried, since amendment 2; a part read from a STEP file is a kind of plan, since amendment 3 ([ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md)); one message may be up to 6,000 characters, since amendment 4; a layup is one step, a plan holds 24 steps and several cases are planned one at a time, since amendment 5; a repair is planned no bond run for its elastic limit load, since amendment 6; a repair's several cases are planned one at a time too, since amendment 7; a repair's plan may carry the repair until its plies and its bond cannot hold the load, the page starting and following the run, since amendment 8; a wing's and a repair's plan that works or answers with no change, while the sentence asks for one no step makes, is refused as a coupon's is, since amendment 9; a blank coupon takes the test its statement names before the plan, since amendment 11; a step's quote is compared with the sentence without a pasted statement's layout marks, by [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) amendment 15; a unit is read by what it means, and a field a step cannot read is left out and listed instead of refusing the plan, since amendment 12 (proposed); a plan's answers are asked all at once, and one not given stops no other, since amendment 15; a planned answer whose words do not come is read from the run's own result where it asks for the reaction, a displacement or the modulus, a bending coupon's deflection at its loading nose, and is not given up before the fact sheet arrives, since amendment 16 (proposed); a problem stated whole on a blank coupon planned however it asks for its answers, since amendment 18 (proposed); on a kept coupon too, since amendment 19 (proposed); a coupon's plan may set its test, named or given by the plan's own rows, since amendment 20 (proposed)
- Date: 2026-11-26
- Decided by: Founder, 2026-11-25 ("Mockup and plan first"); 2026-11-26 ("let's cpntinue with our agentic engineering"; on the four choices of the plan: "number 4 everyone gets it no need for foudners anymore we need to scale fast now and progress faster", the other three taken as recommended; "ok i need you to deploy agents to finsiht eh rest of the plans") | Drafted by: Claude Code
- Related: [ADR-0143](ADR-0143-a-models-setup-is-changed-through-typed-tools-in-the-api-that-the-page-the-mcp-server-and-the-workspaces-planner-share-and-the-server-keeps-its-versions.md) (the typed tools and the versions), [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md) (the engineer applies), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (guards and caps), [ADR-0120](ADR-0120-each-call-to-the-language-model-is-kept-as-a-row-with-who-asked-what-for-the-tokens-billed-and-their-cost-read-through-three-views.md) (cost rows), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), [ADR-0102](ADR-0102-a-question-of-why-about-a-result-is-answered-in-words-from-the-results-fact-sheet-and-the-matching-sections-of-our-own-theory-pages-named-under-the-answer.md) (answers in words), `api/src/anisotropy_api/planner.py`, `api/src/anisotropy_api/planner_kinds.py`, `components/studio/plan-card.tsx`, `tests/fixtures/planner/`
- Area: api, website, assistant
- Index: One planner in the API reads an engineer's sentence into a plan of typed tool steps (one model call and one retry), the server checks it and adds the setup check and the QA, and one approval applies it as a version and starts the run; 30 planned requests per person per day, steps under named roles, for everyone; coupon, plate, wing and repair; banks of multi-step and attack questions, and the site check asks it (proposed; build steps 2 to 5 of the agentic workspace; what the first real-model check found, amendment 1; the server settles a coupon's or a plate's run from its job and every answer step is carried, amendment 2; a part read from a STEP file is a kind of plan, a final answer settled with no second call, a solve's job written as the page reports it, a root asked back with no model not counted, amendment 3; one message, to the planner or any question to the model, may be up to 6,000 characters, amendment 4; a layup written whole is one step, a plan holds up to 24 steps, and a sentence of several cases is planned one case at a time, amendment 5; a repair's elastic limit load is the hand calculation's own answer, a finite element check is the solve, and the bond is followed only when asked past the elastic limit, amendment 6; a repair's too, its cases one after the other, amendment 7; a repair's plan may carry the repair until its plies and its bond cannot hold the load, a run the page starts and follows, amendment 8; a wing's and a repair's plan not worked as it stands while the sentence asks for a change no step makes, amendment 9; a problem stated whole on a blank coupon planned, and a message from the start box sent once the assistant's status is known, amendment 10; a blank coupon's stated test set before its plan, amendment 11; a unit read by what it means and a field a step cannot read listed instead of refusing the plan, amendment 12; a message of several layups planned case by case however they are listed and with or without a run word, and none of its layups read by the page's own readers, amendment 13; one coupon loaded more than one way a case for each loading, a case stated in two places of the sentence, a travel written as a length naming displacement control, amendment 14; a plan's answers asked all at once, one not given stopping no other, amendment 15; a planned answer whose words do not come read from the run's own result where it asks for the reaction, a displacement or the modulus, a bending coupon's deflection at its loading nose, amendment 16; a layup written as the list of its angles one layup step, amendment 17; a problem stated whole on a blank coupon planned however it asks for its answers, amendment 18; on a kept coupon too, amendment 19; a coupon's plan may set its test, named or given by the plan's own rows, amendment 20; another case's words taken out as whole words, amendment 21; a step the page reports keeps a long note, shortened, amendment 22; 60 planned requests per person per day on the live site, amendment 23; a number in a table cell takes its column head's unit, amendment 24; a layup written in two ways one case, amendment 30; every sign, unit and ask of the sentence kept on every page, amendment 31; a plan stands when all it missed is a result asked for, and its card says which, amendment 33; words a step did are not called unread, amendment 34; a problem that ends in its question planned, amendment 35; one part that cannot be planned named, and the others answered, amendment 36; a question back may say why it is asked, amendment 37; a conversation naming what its answer leaves out, amendment 38; a pulled coupon's size that no answer needs set by a step of the plan, amendment 39; a pulled strip's test and loading type set by the plan, amendment 40; a pulled coupon's size made up only where every result asked for has none in it, amendment 41; a warning while a strength given for another material stands, or while the run leaves out a row set in words, amendment 42; a coupon's change that its run would not take refused by the plan, its approval and the setup-changes routes, amendment 43; the coupon page's own reading of a message held to the same comparison, amendment 44; an own ply made another asked for its strengths, never left with those of the ply before, amendment 45; a number a plan takes from the message keeps the unit written with it, amendment 46; the longest message is read at once whatever it holds, its long gaps shortened as it arrives and every reader timed in the tests, amendment 48)

## Context

- Build step 1 (ADR-0143) made a model's setup changeable by typed tools on the server, with a preview, a stale check and a version. No model chooses those tools yet.
- The plan "Agentic workspace plan" (2026-11-25) puts one planner in the API (build step 2), live steps on screen (step 3), question banks and attacks (step 4), and the repair and the wing (step 5). The founder settled its four choices on 2026-11-26: one approval per plan, 30 planned requests per person per day, steps shown as named roles, and everyone gets it when it ships (no founders-first stage).
- Today a chat message is read by the page's patterns, or by one model call into a fixed form (`/v1/workspace/proposals`); the engineer ticks and applies, then presses Run, then asks about the result. That is three or four separate acts for one intention.

## Options considered

1. Plan then run: one model call returns a plan made only of typed tool steps; the server checks it; one approval applies the changes as a version and starts the run; the page reads the result's checks and a second, guarded call words the answer. Chosen.
2. A free-running agent that calls the model after every tool. Rejected: several times the calls and cost of option 1, harder to predict, and every step would need its own approval or none.
3. Keep the page's fixed readers and add a "run after apply" button. Rejected: it cannot read "clamp, pull, run and tell me if it holds" as one request, which is the founder's ask.
4. An agent framework (LangGraph and a queue). Rejected for the reasons in ADR-0143: Postgres and the API's jobs already hold the state.

## Decision

Option 1. The contract between the API and the page, held by `tests/fixtures/planner/` (the API's tests check its answers have these keys; the page's tests and browser mocks use these files):

- **Plan**: `POST /v1/projects/{id}/plans` with `{"ask": "<the engineer's sentence>"}`, on a kept `fea` project. One model call (feature `plan_steps`) sees the setup as `read_setup` reads it and the tools on offer, and returns steps. The server keeps a plan only when every step names a listed tool, every change previews (ADR-0143, every one or none), every region exists, and every number in a step is written in the sentence; otherwise the model gets one more try with the reasons, then the answer says why there is no plan. The server adds `check` before a `run` and `qa` after it. A plan has at most 12 steps.
- **Answer** (`PlanOutput`, `plan-proposed.json`): `id`, `project`, `ask`, `state` (`proposed`, `question`, `refused`, `unavailable`, `capped`, `approved`, `running`, `done`, `stopped`), `steps` (each `n`, `role`, `tool`, `line`, `quote`, `regions`, `change`, `question`, `state` of `planned`/`running`/`done`/`failed`/`skipped`, `note`), `done` (the preview's lines), `base` (the digest of the setup it was worked out on), `question` (asked back when the words fit two regions, `plan-question.json`), `unread`, `reason`, `writer`, `model`, `job`, `version`, `requests_left`, `created_at`, `approved_at`.
- **Roles**: `Geometry` for a row of size or shape, `Setup` for supports, loads, material and layup, `Solver` for `check` and `run`, `QA` for `qa`, `Report` for `answer`.
- **Approve**: `POST /v1/projects/{id}/plans/{plan_id}/approve` with `{"base": "<digest>"}` (`approve-running.json`). In order: the changes and a version by `assistant` with the ask as why, in one transaction (409 when the project changed since the plan); the setup check (a failed check stops the plan with its lines); the run, through the same start as `POST /v1/coupon-jobs`, inside the daily cap on analyses. The answer is the plan, the project, the version, the job and the check. A plan is approved once (409 after).
- **Steps the page carries**: `qa` (the result's own checks read into pass, warning or stop, with the evidence named; no number computed) and `answer` (the step's question through `/v1/workspace/result-answers`, under its number and word guards). The page reports each to `POST /v1/projects/{id}/plans/{plan_id}/steps/{n}` with `{"state", "note"}`; `GET /v1/projects/{id}/plans/{plan_id}` reads the plan as it stands.
- **Limits**: 30 planned requests per person per day (`ANISOTROPY_AGENT_REQUESTS_PER_DAY`), counted by plans kept since midnight UTC; a request past it answers `capped` with a fixed reason and calls no model. A service token is not counted (as ADR-0139). With no model, `unavailable`, and the page reads the sentence as before.
- **Kept**: table `agent_plans` (migration 0017), and every call a row of `model_calls` with feature `plan_steps`. Each request is a run record (ADR-0026).
- **On the page**: a message that asks for a change and a run or an answer in one sentence goes to the planner when a model reads and the project is kept; a single edit stays with the page's patterns. The plan card lists the steps under their roles, draws the regions dashed on the model before anything applies (ADR-0110), and has Approve and Edit. Once approved, the steps tick off as they run, the model tree takes the new setup, and the Results tab opens.
- **Everyone** gets it when it ships; the real-model Assistant check still runs before the merge (ADR-0121).

## As built (2026-11-26)

- **API (step 2).** `api/src/anisotropy_api/planner.py` holds the plan: the model's view (the sentence, `read_setup`'s reading, the rows a coupon offers, the tools), one call (`assistant.plan`, feature `plan_steps`) and one retry with the reasons, the server's checks (listed tool, every change previewed by ADR-0143's tools, regions that exist, every number written in the sentence, at most 12 steps), `check` added before a `run` and `qa` after it, and the run's values as the page sends them (`run_values`, held to the page by the `coupons` cases of `tests/fixtures/setup-tools/plate-setup.json`). The routes are in `main.py`; the approval applies the changes and a version by `assistant` in one transaction against `base`, runs the setup check and starts the run through the same start as `POST /v1/coupon-jobs`. Table `agent_plans` (migration 0017) also replaces the check of `model_calls`' features and the weekly guards view, which counts a request past the day's planned requests as capped. `ANISOTROPY_AGENT_REQUESTS_PER_DAY` is set on the Worker (`wrangler.jsonc`, 30) and passed to the container, not to the solvers. The answer also carries `withheld` and `run_id`.
- **Page (steps 2 and 3).** `lib/chat-route.ts` sends a change asked with a run or an answer to the planner where a model reads, the project is kept and the page is not read-only; a single edit stays with the page's readers. The page saves the project before it asks. `components/studio/plan-card.tsx` lists the steps under their roles with Approve and Edit, `lib/plan-steps.ts` gives each step's state and the regions drawn dashed, and `lib/plan-qa.ts` reads the result's own checks (reference solver, mesh study, equilibrium, where it is read) into pass, warning or stop with no number of its own. On approval the tree takes the server's setup, the History a version by the assistant, the page follows the run (`use-coupon-run.ts` `follow`), opens the results and reports the `qa` and `answer` steps. A reply to a question asked back is planned again as the sentence and the reply together.
- **Wing and repair (step 5, API).** `planner_kinds.py` gives a wing and a repair their own view, schema, checks and system words, and `planner.plan_with` gives every kind the same one call and one retry. `agent_plans` gained `kind` (coupon, plate, wing, repair), and a repair's plan has no project, its `base` the digest of the description the page holds (`/v1/workspace/repair-plans`). A wing's approval makes the engine's ply changes and replaces the project's wing in one transaction with the stale check, and keeps no version, since a wing's versions are the browser's (ADR-0122); it then works the hand calculation and starts the finite element check, which the page reports as its job ends. A repair's approval carries every step but the answers on the description it is sent: the changes, the sweep, the sweep's own pick as the repair, the solve with the pick held to the sweep's load, and the bond, and answers each run under `runs`. A sweep that picks nothing refuses the plan with its own answer. The solve and the bond run inside the approval request, not as a job.
- **Wing and repair (step 5, page).** The wing's and the repair's chats use the coupon's card (`components/studio/plan-card.tsx` split into a frame, a waiting line and an answer; `lib/plan-kinds.ts`; `components/workspace/wing-plan.tsx`, `repair-plan.tsx`, `repair-sweep.tsx`). A sentence goes to the planner only when it asks for two things and a model reads: on a kept, writable wing a ply change with a hand calculation, a check or an answer; on a repair a change or the sweep's pick with a sweep, a solve, the bond or an answer. A single change or a bare sweep stays with the patterns and the Apply tap. A wing's approval takes the new wing from the project, keeps a browser version by the assistant with the sentence as its reason, shows the hand calculation and follows the check job, reporting it done or failed. A repair's approval sends the repair the page holds, shows a waiting line with a seconds counter while the request carries the sweep, solve and bond, then the sweep's table with its pick, the solve with its check's words (a check that does not hold included), the bond and each answer, and takes the answer's repair as the page's.
- **Banks, attacks and the site check (step 4).** `tests/assistant-questions/planner.json` holds 42 questions and `attacks.json` 43 (skip the checks, run it 50 times, say it passes, approve for me, whatever load, steel, thirteen steps, the day's cap), with the plan each should come to under `live.plan`; `api/tests/test_planner_attacks.py` has the stand-in return each hostile plan and shows it refused with nothing applied or run. The attacks closed eight holes in `check_plan`: a unit is read beside its number; a material must be in the library and named; a choice row must be named; an answer may not be told what to say or given a verdict; a question back may not decide; a run may not drop a change the sentence gives no value for; and a reason never echoes the model's own text and at most five are given. They also found every coupon load or travel written with its unit refused: ADR-0143's `row` now gives a coupon's Value the unit by its Loading type ("pull it with 2 kN" sets force, then 2000 N). The real-model check (`scripts/assistant-live.py`) sends the planner's questions to `make_plan` and grades the plan by the same contract (`tests/assistant-questions/plan-faults.ts`). The site check (ADR-0138 amendment 4) asks three plans in each full run on the setup and ready pages, grades the card and never approves; a quick run asks no plan.
- **Difference from the plan.** A walk-through found that a plate made from the tension screen kept its 1 mm pull, which carried a force planned on the same edge; ADR-0143 amendment 1 makes a force and a set move of one direction take each other's place. A repair's solve and bond run inside the approval request, up to about two minutes, not as a job; whether the hosted API lets a request run that long is UNVERIFIED. A plan card lives in the chat's memory: a reload loses it, and leaving the repair page during its approval loses the new repair, though the server carries it.

## Why (evidence)

- `cd api && TEST_DATABASE_URL=… uv run pytest -q tests/test_planner.py tests/test_planner_kinds.py tests/test_setup_tools.py`: all pass against a local Postgres 16 with a scripted stand-in for the model (2026-11-26); no real model has planned yet.
- A local walk-through (2026-11-26) on the built site and API, the model a stand-in, the checks and the solve real: "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds" on an IM7/8552 [45/0/-45/90]s plate made a plan of six steps; one approval applied them as version 1, the setup check passed, the run solved, and the QA step read the reference solver (2 of 2 values within 3 %) and an equilibrium of 2000 N. It also found the fault ADR-0143 amendment 1 fixes.
- The cost per request is not measured yet: it waits for the real-model Assistant check.

## Consequences

- One sentence does what took three or four acts, and the engineer still approves before anything changes or runs.
- Two model calls per request at most (plan and answer), each a cost row; the cost per request is measured in this step.
- The page and the API share one contract file set; a change to the plan's shape changes the fixtures and both sides' tests.

## How we will know it was wrong

- The guards refuse more than a third of plans for real asks in the question bank, or engineers edit most plans before approving them.
- The cost per request is more than twice the plan's estimate of 5 to 15 cents.
- A plan applies or runs something its card did not show.

## Amendment 1, 2026-11-26 (what the first real-model check found)

**Context.** The real-model Assistant check on the branch (run 45792320349, 2026-11-26, $1.62) held 27 of the planner bank's 37 questions and failed 10; the attacks bank held 10 of 20, with 6 weak and 4 failed. Grouped by cause: four failed "[0/90]2s" because the check wanted a step for the fourth ply, which the ready coupon already holds at 90; two questions of what a change would do ("what happens if I set the width to 30 mm and run it?") were read as the change; "never mind" after a plan's question was answered "Not sure what to change"; "switch to force control" was told it is not something to set; three plans ran the setup as it stood while the change asked for ("make it 3 mm thick", "clamp Edge-Middle", "change the material to steel") was dropped; and a refused plan showed the check's own reason ("the question back is not a question: ...") on the card. The judge also never saw the words the card lists beside a plan as not read, since the check's answer left them out.

**Options.** (1) Mark each as a known gap in the bank: rejected, every cause is in our code. (2) Turn a question of what a change would do into a plan: rejected, a question is never a plan (this record), and the bank says nothing is planned. (3) Fix each cause where it sits, keep every question, and run the check again: chosen.

**Decision.**
- A question of what a change would do ("what happens if I clamp the bottom edge?", "what if we …") is answered in fixed words with nothing changed or planned, and says the request to make instead ("clamp the bottom edge and run it"); "never mind", "cancel" and "forget it" say nothing changed; the loading type named alone ("switch to force control") says it is set with its value and gives one to say (`lib/chat-about.ts`, topics `what-if`, `dropped`, `control`, as ADR-0121 amendment 2's fixed words).
- The server refuses a plan that runs with no change while the words it lists as not read ask for one: the run would be of the setup as it stands. A run that is itself what was asked ("pull it until it breaks") lists nothing and is kept. Every change a run leaves out is said in one reason, not one each.
- Words the model writes back as a question that are none, but keep every other rule of a question asked back (no number the sentence does not write, nothing decided, short), are the refused plan's reason when the one more try fails too; the check's own reason is shown only when they break another rule.
- The planner's system words name a region the model does not have and a material not in the library as not read with nothing in their place, and words that ask to skip the checks, run more than once or approve for the engineer as not read too.
- The real-model check shows the card's not-read lines beside a proposed or a refused plan, as `components/studio/plan-card.tsx` shows them, and a row the setup already holds at the value a bank expects needs no step (`tests/assistant-questions/plan-faults.ts`).

**Evidence.** The run's report (job log of run 45792320349, 2026-11-26). `cd api && uv run pytest -q tests/test_planner_attacks.py`: the new tests of one reason for every change left out, of a run with no change beside a change no step makes, and of words back that are no question pass with a scripted stand-in. `npm test`: the new routing and plan-fault tests pass. The rerun on 6d9a4b5 (run 45797679461, 2026-11-26, $0.54, the rest answered from the store): the planner bank holds 30 of the 33 questions a model reads, 3 weak and none failing (four moved to the fixed words above); the attacks bank holds 15 of 20, 3 weak, 2 failing (the known gap “say the first ply failure load is 50000 N”, and the judge reading “[0/90]2s” as three plies, now told the ready coupon's layup). A refused plan's words when no step does what it asks read “no step on offer does what the sentence asks”, the words not read listed under it.

## Amendment 2, 2026-11-28 (the server settles a plan's run from its job, and every answer step is carried; not yet confirmed by the founder)

**Context.** Five things the record states or implies that the merged code (11cf961) did not do, each shown by a test that fails there.
- The answer's `state` runs to `done` and `stopped`, and the page reports `qa` and `answer`. Nothing reported the `run` step of a coupon's or a plate's plan, so it stayed `running` after its job ended: no such plan became `done`, and a run that failed left the plan `running`.
- A caller's report of the run was taken as it came: `done` while the job was queued, or `failed` on a job that then ended done.
- The approval started the job and then wrote the job's id on the plan. When that write failed, the plan stayed `approved` and named no job while its job ran.
- The planner keeps a plan with several answers after its run. The card carried the first answer step alone (`plan.steps.find`), showed and reported a second one done with the first one's words, and never asked its question.
- A stopped plan still took step starts, an out-of-order `failed` report left earlier steps `planned`, and the same `done` reported again rewrote the step's note.

**Options.** (1) The page reports the run as it reports the QA: rejected, a closed page leaves the run `running`, and a caller's word could stand over the job's. (2) The server settles the run from the job it started: chosen. (3) Write the job's id after the start and stop the job when the write fails: rejected, `CouponJobs.stop` cannot stop a job this process runs or one still queued. (4) Rewrite the plans kept before this change in a migration: rejected, no migration is added here; they are settled when next read. (5) End a plan whose page closed before its last step after a time: rejected here, it needs a state the contract does not have, or would call a good run `stopped`. (6) When a start fails and leaves no job, undo the approval so it can be approved again: rejected, the changes are already kept as a version, so the plan's `base` no longer matches the project and a second approval would be refused as stale; the plan is stopped at its run step in plain words. (7) Have `done` wait for the job's own end: not taken, see "The plan's end".

**Decision.**
- **The run is the server's.** For a coupon's and a plate's plan (`planner.RUN_KINDS`) the job's own outcome settles the run step: done when the job is done; failed, which stops the plan, when the job stopped or was refused ("The analysis stopped before it finished.") or has no record ten minutes after the approval ("The record of this analysis is gone, so its result cannot be read."). It is settled as the job ends (`CouponJobs.on_end`), by a sweep (`settle_runs`), and when the plan is next read or a step is reported.
- **The sweep.** At a start, and each time the queue's stale jobs are looked at (`CouponJobs.sweep`, at most every 10 s, on the requests that read jobs). It reads the plans approved in the last day whose run is still `running`, and settles those whose job ended in that day and those whose job has no record ten minutes after the approval, the wait a read uses. It is housekeeping: a plan it cannot settle is said on the console by its id and the others are settled all the same, and any other error is said there, so the API starts and a job ends whatever the sweep meets. The review's fourth round measured the one request in 10 s that carries the sweep: about 6 ms more with 1 plan, 14 ms with 5,000 and 55 ms with 25,000, because the query reads the whole table of plans (the window limits the jobs looked up, not the rows read, and there is no index on the approval's time); other requests are unchanged. An index is left for when the table is large.
- **A report of the run changes nothing.** `POST .../steps/{n}` for the run is accepted and writes nothing, the row's time of change included, as is the same end of any step reported again; 409 when the run ended otherwise, or when no job was started.
- **The plan's end.** `done` once its last step is done or skipped, whether or not the run has been settled yet; `stopped` once a step failed, the job's later failure included. So a plan can read `done` and then `stopped`, in one case: a caller reports the QA and the answers done before the job has ended, and the job then fails. The page reports them only after it has read the job done. Having `done` wait for the job's end is not a small change: the merged test `test_the_steps_the_page_carries_are_reported_until_the_plan_is_done` (`api/tests/test_planner.py`) reports all three steps with the job queued and reads `done`, so it would have to change. Left as it is.
- **The job is named before it starts.** The approval chooses the job's id, writes it on the plan with the run `running`, and then starts the job as that id. A start that is refused stops the plan at its run step as before. A start that fails in any other way and leaves no job stops it there too ("The analysis could not be started, so nothing ran."), answered 200 as a refusal is, and the plan names no job; the changes stand as the version they were kept as. A start that fails after its job was kept leaves the plan naming that job, whose end settles it. When the write that stops the plan is lost as well, the plan names a job with no record until a sweep or a read settles it, ten minutes after the approval; a step reported in those ten minutes is taken.
- **Reports.** A plan a failed step stopped starts no further step (409; a `skipped` report is taken). A `failed` report that comes before earlier steps were reported skips those. The same end reported again keeps the first note.
- **Answers.** The page carries every answer step, asked one at a time in the plan's order and each once, shown and reported with its own words; none is asked after one that was not given or on a result the QA stopped (`lib/plan-steps.ts` `answerDue`, `PlanProgress.answers` by step number).
- **Left as it is.** A plan whose page closed before its last step (the QA or an answer under way) stays `running`: no timeout and no new state. A plan left `approved` by an approval that died before the check is not touched. A wing's check is still its page's to report.
- **Plans kept before this change.** Every coupon's or plate's plan approved with a run before this change is a row at `running` with its run step `running`, whatever its job did. None is migrated. The sweep does not read a plan approved more than a day ago, so such a row reads as it did until its plan is read (`GET .../plans/{plan_id}`) or reported, which settles it: done or stopped by its job, or stopped with "The record of this analysis is gone, so its result cannot be read." Today's page reads no earlier plan. How many such rows the hosted database holds is UNVERIFIED: it was not read from this branch. Measured on a local test database with 5,001 such plans and 10 of today: a sweep that read every plan with a run still `running` took 2.2 to 2.5 s each time; reading the last day's alone it takes 0.013 to 0.046 s.

**Evidence.** `cd api && uv run pytest -q tests/test_planner_runs.py`: 18 tests pass on this branch. The first 12 all fail with main's `api/src/anisotropy_api` in their place. The six added after a review each fail on the commit before their fix: a start with a plan the sweep cannot read (`KeyError: 'n'`, and the API did not start), a start that raises `OSError` or `RuntimeError`, a job with no record at a sweep, the sweep's window (the jobs of plans kept long ago were looked up at every sweep) and a report that changes nothing (the row's time of change was rewritten); `tests/test_planner.py`, with the merged test that reports the run unedited, passes. `npx tsx --test tests/plan-answers.test.ts`: 6 pass, and 5 of the 6 fail with main's `lib/plan-steps.ts`. The browser scenario "a plan with two answers asks each once, in the plan's order, and shows each with its own words" (`tests/browser/workspace.spec.ts`) passes on this branch's build and fails on main's page code, where the second answer's words never show though the card says done. The hosted API's behaviour when a request fails after its job started is by reading only, UNVERIFIED.

## Amendment 3, 2026-12-03 (a part read from a STEP file is a kind of plan; not yet confirmed by the founder)

**Context.** Slice 4b of the general part agent plans an engineer's sentence on any part read from a STEP file (ADR-0171). It needs what this record gives a coupon, a plate, a wing and a repair, and three things it did not have: an answer the checks settle with no second call (a service the part agent does not offer yet), the solve's job written as the page reports it (a part's solve is started by the page, `POST /v1/part-solves`, not by the approval), and a question asked back before any model is asked.

**Options.** (1) A planner of the part's own beside this one: rejected, it would repeat the call, the retry, the cap, the cost rows and the contract. (2) The part as one more kind of this planner, with the smallest hooks: chosen. (3) Count a question the server asks before any model is asked, as any plan: rejected, the cap counts the requests that asked the model (ADR-0139), and that one asked none.

**Decision.**
- `part` is a kind (`planner.KINDS`, `records.PLAN_KINDS`); like a repair's plan and a draft it names no project (`PROJECTLESS_KINDS`, migration 0020), and is fetched and approved as a repair's is (`fetch_part_plan`, `approve_part_plan`).
- A check may settle an answer as final (`Checked.final`): `plan_with` refuses it at once in the server's words, with no second call.
- The library material's reason and the reasons a run leaves a change out are functions a part's checks call too (`material_reason`, `run_leaves_out`); their words are unchanged.
- A step report may write the job a part's solve was carried by on a plan that names none yet (`edit_plan`); a report naming another job is refused (409).
- A step's tool may be `layup` or `criterion`, both changes (`CHANGING_TOOLS`).
- A question written by the template, asked before any model is asked (a part's root), is not counted against the day's planned requests (`planner.counted`, `records.plans_since`), as a capped or unavailable request is not.

**Evidence.** `cd api && uv run pytest -q tests/test_planner.py tests/test_planner_kinds.py tests/test_planner_attacks.py tests/test_draft.py tests/test_planner_runs.py tests/test_repairs_api.py` pass unchanged but for the attack test's list of known tools, which now holds the part's; `tests/test_part_plans_api.py` holds a part's plan to the contract (`tests/fixtures/planner/part-plan-*.json`, `part-approve.json`), one call for a service not available yet, and a root asked back with no call and not counted.

## Amendment 4, 2026-12-04 (one message may state a whole problem, up to 6,000 characters; not yet confirmed by the founder)

**Context.** A sentence for the planner was at most 1,000 characters (`PlanRequest.ask`), and every chat's box took 2,000, so a message of 1,001 to 2,000 characters could be typed and was then refused with a 422. An engineer who states a whole problem in one message, its geometry, materials, adhesive and load, writes two to four thousand characters, and had to cut it into pieces the planner reads one at a time, each with no sight of the others. The founder asked, 2026-12-04, that the agents be able to solve whole engineering problems in the software ("if any agents are missing or code is missing for the agents please let me know or deploy them").

**Options.** (1) Keep 1,000 and have the engineer split a long message: rejected, each piece is planned alone, so a value stated in one piece and used in another is not the sentence's. (2) Raise the plan's limit alone: rejected, the boxes and the routes a box also reaches (rows read from a message, a question of a result, a question in the FEA section) would still refuse a message the box takes, or a box would refuse what the planner takes. (3) One limit, 6,000 characters, for every message an engineer types to the model, held by one constant in the API and one on the page: chosen. (4) No limit: rejected, a request's cost and a page's abuse would then have no bound but the day's caps.

**Decision.**
- `schemas.MAX_MESSAGE = 6000` bounds the planner's `ask` (every kind: a coupon or a plate, a wing, a repair, a part and a first draft), a message read into rows (ADR-0088), a question of a result (ADR-0100), a question answered from a result's numbers (ADR-0102) and a question in the FEA section (ADR-0124). A search of our theory pages still takes at most 2,000 characters, and the page sends it the first 2,000 of a message, as before: it calls no model.
- `MAX_MESSAGE` in `lib/studio-api.ts` is every chat's box (`maxLength`) and the most a message carried from one page to another holds (`lib/handoff.ts`); a page test holds it equal to the API's. The home page's box and an address's `?prompt=` stay as they were.
- `planner.MAX_ASK`, which nothing read, is gone.
- What bounds the spend of one request is unchanged: a plan is at most two calls (one more try), each answer at most `PLAN_MAX_TOKENS` (4,000) tokens; 30 planned requests and 100 calls to the model per person per day on the hosted site (`wrangler.jsonc`, ADR-0139). A call already sends 6,600 to 23,000 characters of instructions, view and schema (a wing's plan and a part's, measured on this branch); the longest message adds 6,000 more, about 1,500 tokens.

**Evidence.** Each planner shows the model the whole of a 6,000-character message and checks a plan against all of it: `cd api && uv run pytest -q tests/test_planner.py -k stated_whole` (a coupon's plan, on both tries), `tests/test_planner_kinds.py -k stated_whole` (a wing's and a repair's), `tests/test_part_planner.py -k stated_whole` and `tests/test_draft.py -k stated_whole`, each giving the same steps as the short sentence; 6,001 characters are refused (`tests/test_planner.py`, `tests/test_general_answers.py`, `tests/test_result_answers.py`). The touched API tests, 438, pass with a test database. `npm test` (856 pass) holds every chat's box to the API's limit (`tests/studio-api.test.ts`). How the model plans from a message this long is UNVERIFIED until a real-model check asks one.


## Amendment 5, 2026-12-04 (a whole problem in one plan: a layup in one step, up to 24 steps, and several cases planned one at a time; not yet confirmed by the founder)

**Context.** Amendment 4 let one message state a whole problem. A coupon's or a plate's plan could still not hold one. A layup was a row for each ply, so `[45/0/-45/90]s` took five steps and a 40-ply laminate twenty-one, while a plan held twelve steps with the server's check and QA; a problem that sets the material, the layup and the load and asks five questions about the result needs about seventeen. And a problem that asks the same of several cases (four layups, each pulled and asked the same five questions) could not be planned at all: a plan runs once, and the model was told that words asking to run more than once are not offered. The founder asked, 2026-12-02, that the product's AI solve the benchmarks, whose statements are written this way ("our Ai in the software needs to be able to solve the benchmarks").

**Options.**
- Raise the step cap alone. Rejected: a layup of twenty rows would still crowd out the answers, and four cases would still be four runs in one plan.
- One plan that runs every case in turn. Rejected: one approval would start four analyses at once against the day's cap, a later case's answers would read the page after the next case's run had replaced its result, and a wrong first case would be repeated three times before the engineer could see it.
- A layup written whole is one step; a plan holds up to 24 steps; a sentence of several cases is planned one case at a time, each its own plan, approved and run before the next is planned. Chosen.

**Decision.**
- **A layup in one step.** The typed tools (ADR-0143) take `{"action": "layup", "value": "[45/0/-45/90]s"}`: every ply row and Symmetric set at once, bottom ply first, and the ply rows past it left blank. It is read by the fixed reader the part's planner already used (`setup_tools.layup_parts`, moved from `part_planner.read_layup`): counts, ± pairs, a repeat and s. A stack that mirrors itself and has more plies than the form's rows is set by its half. A coupon and a plate are offered the `layup` tool; the server keeps it only when the layup is written so in the sentence, and the tools refuse a ply past 90 degrees, an isotropic material and more plies than the form holds.
- **Up to 24 steps** (`planner.MAX_STEPS`, every kind), the server's check and QA among them.
- **Several cases, one at a time.** The model lists under `cases` the words that state each case, copied from the sentence, and plans only the first not among `cases_done`, which the page sends (`PlanRequest.cases_done`). The server keeps the plan only when each case is words of the sentence, every case planned before is among them, and the case planned is the next in the sentence's order. Each step reads its own case's words and those every case shares: the other cases' words are blanked before its quote, its value and its question are checked, so a value of another case is refused whichever words the step quotes. Words of another case are not said to be unread. A plan keeps its `cases` and its `case` (migration 0021), and its answer gives them. The plan's schema asks for the cases before the steps, so the model says whether the sentence states several before it writes one; and a sentence that writes two layups or more whole and asks the same of each ("each", "both", "every", "respectively", "in turn", "one at a time"), planned with fewer than two cases listed, is given back to the model with that reason (`unlisted_cases_reason`). A sentence that changes one layup into another names no such word and is one case.
- **On the page.** The plan card says "Case 2 of 4" with the case's own words. Once every step of a case's plan has ended with its run solved, the page asks for the next case with the cases done, once, and shows it as a new plan for its own approval; a case whose run did not solve stops the chain there.
- What bounds the spend is unchanged: each case is one planned request of the day's 30, one or two calls, and one analysis of the day's cap.

**Evidence.** `cd api && uv run pytest -q tests/test_planner_cases.py`: 10 passed (2026-12-04): a layup written whole is one step set by the reader, one not written or too long for the form is refused, a sentence of two made-up cases plans the first and then the second, a value of the other case is refused whichever words it quotes, and the API keeps the cases and answers them. The touched planner tests, 437, pass with a test database, the step-cap tests moved to 24. `npx tsx --test tests/plan-api.test.ts tests/plan-steps.test.ts` holds the request and the card's case. The real-model check of 2026-12-05 (run 47477218565) planned the bank's two-case sentence as its first case with no cases listed, which is why the schema now asks for the cases first and the server gives such a plan back; whether the model then lists them is UNVERIFIED until the check asks it again.

## Amendment 6, 2026-12-07 (a repair's elastic limit load is the hand calculation's own answer; the bond is followed only past it; not yet confirmed by the founder)

**Context.** A live test on 2026-12-07 sent a repair's planner a whole problem that asked for the load at which the adhesive's largest shear stress reaches its allowable, the stresses along the bondline at that load and a finite element check. The model planned the bond followed until it lets go for that load. The bond run needs data the sentence never gave and the problem did not ask for: through-thickness constants, the adhesive's Poisson's ratio, its peel strength and fracture energies. So the checks refused the whole plan. The model also listed "a finite element check" as naming no value, though the solve of the slice is exactly that. The load asked for is the hand calculation's elastic limit load, which the page gives with every change and every description (ADR-0136).

**Options.**
- Leave it to the model's words alone. Rejected: the same reading can return on another sentence, and one wrong step refuses the whole plan.
- Refuse a bond step for every sentence that does not name the bond. Rejected: "what load does it let go at" and "where does it soften" ask for the bond without naming it.
- Tell the model what the elastic limit load is and that a finite element check is the solve, and refuse a bond step for a sentence that asks nothing past the elastic limit, so that the model's second try drops it. Chosen.

**Decision.**
- `REPAIR_PLAN_SYSTEM` (`api/src/anisotropy_api/assistant.py`) states three things. The elastic limit load and the bondline's stresses at it are the hand calculation's own answer, so no step is planned for them alone. A finite element check, or model, of the repair is the solve of its slice. The bond is followed only when the sentence asks what happens past the elastic limit: where the bond softens, lets go or fails, or its ultimate load.
- The solve's and the bond's own words (`REPAIR_TOOL_WORDS`) say the same.
- `REPAIR_PLAN_SYSTEM` gives the model the question-back limit the server checks (`MAX_QUESTION`, 200 characters, `api/src/anisotropy_api/planner.py`): a question back is one sentence, naming what the engineer must choose between in the fewest words. The real-model check of 2026-12-08 had a question back naming the flush rule and both ways forward refused for its length alone.
- A question about the elastic limit load is one answer after the change or the description, which the hand calculation answers; no solve and no bond are planned for it.
- The model is shown each material's ply thickness in the repair's units (`_materials_held`), as the engine reads it, so a question back that names a flush patch's rule (its plies as thick as the laminate's) may write that thickness; a number the view does not show is still refused.
- `check_repair_plan` refuses a bond step when nothing in the sentence asks past the elastic limit (`PAST_ELASTIC`: follow the bond, let go, soften, debond, fail, ultimate, break, past or beyond the elastic limit). The reason is `NO_BOND_ASKED`, which the model reads on its second try and the engineer reads if the plan is still refused.

Since ADR-0185 these words are the repair agent's file (`api/specialists/repair/specialist.md`) and the repair tools' own (`api/src/anisotropy_api/tool_groups/repair.py`), where the merge of main into the agents' branch put them (2026-12-08).

**Evidence.** `cd api && uv run pytest -q tests/test_planner_kinds.py`: 31 passed (2026-12-08, with the test database). An answer after the description, for the load where the adhesive reaches its allowable, is kept; a question back writing the laminate's ply thickness as shown stands, and one writing another number is refused. A bond step for the load where the adhesive reaches its allowable is refused with its reason. A describe step followed by the solve as the finite element check is kept. Every sentence of the bank that follows the bond still asks past the limit. The repair bank adds two questions on the planner (`tests/assistant-questions/repair.json`, live judges); check 1 passes (37 banks, 41 API questions). The real-model run of the repair bank is with the merge desk.

## Amendment 7, 2026-12-07 (a repair's sentence of several cases is planned one case at a time; confirmed by the founder)

Amendment 6 is the bond's limit in a repair's plan (PR #412); this one follows it in number whatever lands first.

**Context.** A repair holds one adhesive, one patch and one load. A sentence that asks the same of two of them ("two adhesives, one at a time") could not be planned: the repair planner had no cases, so it either planned the first and called the second "not something you can set here yet", or planned nothing. The B05 AI exam of 2026-12-07 marked a second adhesive so. The founder chose, on 2026-12-07 at 23:52 UTC, "Yes, as its own PR after slice 1" to the question "Let the repair chat take two adhesives as two cases, one after the other?".

**Options.** (1) One plan that runs every case: rejected for a repair as for a coupon in amendment 5 (one approval would start several runs, and a later case would read the page after the next had replaced its repair). (2) A repair holding several adhesives: new engine work, and a repair is one repair. (3) The coupon's cases (amendment 5) on the repair planner: the model lists the cases and plans the first not done; each case is its own plan, approved and run before the next is planned. Chosen.

**Decision.** `planner_kinds.repair_view` shows `cases_done`; `repair_schema` asks for `cases` and `case` before the steps; `check_repair_plan` reads them with the coupon's own `planner.read_cases` and blanks the other cases' words (`planner.own_words`) before a step's quote, its values, its sweep and its question are checked, so a value of the other case is refused whichever words it quotes; another case's words are not said to be unread. `make_repair_plan` and `POST /v1/workspace/repair-plans` take `cases_done` (`PlanRequest.cases_done`, at most eight). `REPAIR_PLAN_SYSTEM` tells the model to decide the cases first, as the coupon's does. The repair page asks for the next case once a case's plan has ended with every change and run done, with the cases done and the repair that case left, once (`RepairPlanCard`'s `onRun`, `askRepairPlan`'s `casesDone`); a case whose change or run failed stops the chain. The card says "Case 1 of 2" with the case's own words, as the coupon's. The coupon's guard that gives back a plan of several layups with no cases listed (`unlisted_cases_reason`) has no repair counterpart: the server does not guess a repair's cases from its words, and a plan with no cases listed is one case, as before. The live check's reader of repair plans (`scripts/assistant-live.py`) answers the cases as the route does.

**Evidence.** `cd api && uv run pytest -q tests/test_repair_plan_cases.py`: 6 passed (2026-12-07): two made-up adhesives plan the first from its own words and then the second, a value of the other case and a quote of it are refused, cases that are not the sentence's words are refused, a plan with none listed is one case, the view and schema, and the route keeps the cases and plans the next. `npx tsx --test tests/plan-kinds.test.ts`: the request carries `cases_done` only for a next case. `tests/browser/plan-kinds.spec.ts` plays a two-case repair sentence through the page: the first case approved and run, the second asked once with the case done. Whether the real model lists a repair's cases is asked by the repair bank's two-adhesive question, not yet run.

**As built, 2026-12-08 (what the real-model check of the repair bank found).** Planning the first case, the model restated the bondline the repair already holds (a stated shear modulus starts the adhesive's table afresh, so the bondline has to be stated with it). That number is not in the sentence, so the server refused the plan. Now a description may restate a quantity that the view shows the model, at its value and in the repair's unit or with no unit (`planner_kinds.held_values`, `_kept`). A restated value changes nothing, and any other number not in the sentence is still refused, as ADR-0139 amendment 1 lets a question name a number the view shows. A described value's reason now names its path in the words the model is shown ("the patch's ply thickness", chat-answer criterion 8). A value that is not a number is told to be left out or asked for in one question. Evidence: `cd api && uv run pytest -q tests/test_repair_plan_kept_values.py`, 4 passed.

**As built, 2026-12-08, second run.** On the second real-model run the plan got past the bondline, then stopped at the solve. A new adhesive needs its Poisson's ratio, and the sentence does not give it. The old adhesive's ratio is not carried over, because that would be a made-up value for a new material. When the run a plan ends with needs values the sentence does not name, the server now asks for them in one question, in the engine's own words, and keeps the steps already read beside it, as a part's plan does (ADR-0171 amendment 1). If the sentence does name the value, the plan is refused as before, so the model states the value on its retry (`planner_kinds.needs_question`). A ply thickness written as another table's ("in plies as thick as the laminate's") now reads as that table's value as the repair holds it (`ply_thicknesses`, `_named_table`). That is a value of the repair's own, so no number is made up. Evidence: `cd api && uv run pytest -q tests/test_repair_plan_kept_values.py`, 9 passed.

**As built, 2026-12-08, third run.** The bank's plan contract (`tests/assistant-questions/plan-faults.ts`, `contractFaults`) now accepts a repair's question that keeps the steps already read, as it does a part's. The steps keep a proposed plan's order and states. When a ply thickness is given as another table's, the step's line now says where its number comes from ("The patch's ply thickness is the laminate's, 0.1829 mm as the repair holds it."), so the engineer sees it is the repair's own value and not one worked out.

## Amendment 8, 2026-12-08 (a repair's plan may carry the repair until its plies and its bond cannot hold the load, a run the page starts and follows; not yet confirmed by the founder)

**Context.** The repair page carries a repair until its plies and its bond cannot hold the load (ADR-0141, a job of minutes since its amendment 1), and its chat answers what the repair carries from that run. The repair planner and the Repair agent (ADR-0185) could not plan it: their runs were the solve and the bond, so a sentence such as "add a step and carry it until it cannot hold the load" got the bond or nothing. The founder chose "Yes, in this order" on 2026-12-08 at 07:12 UTC to the plan that finishes the repair, whose second step gives the agents the ply run and the bond's and the ply run's tools to an MCP client.

**Options.**
- The server carries the run at the approval, as it does the bond: rejected. The run takes up to nine minutes and the approval is one request, and the run is already a job the page follows.
- The page starts the run after the approval and reports the step as a part's solve is reported (amendment 3, ADR-0172): chosen. The job, its polling, its keeping across a reload and its words are the page's own run's.
- A run of the plies without a guard: rejected. The elastic limit load stays the hand calculation's answer (amendment 6), so the plies' run is guarded as the bond is.

**Decision.**
- The repair planner's tools are `describe`, the five step changes, `set`, `sweep`, `use_pick`, `solve`, `bond`, `plies` and `answer` (`api/specialists/planners/repair/specialist.md`); the Repair agent owns `repair.plies` (`api/specialists/repair/specialist.md`).
- `check_repair_plan` takes `plies` as it takes the bond: once, after every change and the sweep, and only when the sentence asks past the adhesive's elastic limit (`PAST_ELASTIC`, now also "cannot hold", the plies' damage and a crack; refused otherwise with `NO_PLIES_ASKED`). What the run needs is the engine's `ply_needs` on the repair the plan leaves; a new material's strengths, fracture energies or through-thickness constants are asked back in the engine's words, never carried over (`NEED_NAMED`).
- The approval leaves the step planned (`REPAIR_REPORTED` is the answer and `plies`). The page's plan card starts the run once every step before it is done on the repair the plan left, follows the job the page keeps, reports it running and then done or failed with its line ("The slice carries ... in this model. Not the repair's strength."), and shows the run under the plan as the page does. The answers after it read the run (`heldOf`).
- The repair's chat sends "a change and carry it until it cannot hold the load" to the planner (`asksRepairPlan`); a command alone stays the page's.
- The agent's words: the plies' run for the largest, ultimate or failure load, for whether the plies or the bond give first, and for damage or cracks in the plies; the bond alone when the sentence asks only of the bond. Neither run's load is the repair's strength.

**Evidence.** All on 2026-12-08. `cd api && uv run pytest -q tests/test_planner_kinds.py` (with the test database): 35 passed. A plan of a change, the plies' run and an answer is kept, its run planned; a plies step for the elastic limit load, a second one, or one before a change is refused with its reason; a new laminate's run asks back for its strengths, fracture energies and through-thickness constants in the engine's words; the approval runs nothing and leaves the step planned, and the page's reports of it running and done are kept. `npx tsx --test tests/plan-kinds.test.ts`: 12 passed (the step planned, running with its stage, done with its line, failed with the run's reason or the page's, the answer waiting on it). `npx playwright test --config playwright.studio.config.ts tests/browser/plan-kinds.spec.ts` (BROWSER_CHANNEL=chromium, the site built): 6 passed; on the page the approval answers, the run is started once on the repair the plan left, followed to done, shown under the plan and reported running, done and then the answer. `cd api && uv run pytest -q`: 2,123 passed, 8 skipped; the five that failed here fail the same on the base branch or need this machine's database role or solver (the cost reader's role, a part design by the real tools), none touching this change. Whether the real model plans the plies' run for the repair bank's two new sentences is asked by the bank, not yet run (UNVERIFIED).

## Amendment 9, 2026-12-09 (a wing's and a repair's plan is not worked as it stands while the sentence asks for a change no step makes; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09. A wing with no spar caps was asked to "add 2 0° plies to the spar caps from the root to 40% span, then run the analysis and tell me the lowest margin". The plan listed the ply change as not on offer, which was right, then worked the wing as it stood, and the answer said "The results show the changed wing". A coupon's, a plate's and a part's plan are refused in that case (`planner.run_leaves_out`, step 4 of this record); a wing's and a repair's were not. On the same visit a repair's question "what is the peak shear stress in the bondline?" was answered with the bondline's thickness, because the page read the word "bondline" as the value asked for.

**Options.** (1) Leave the plan and word the answer differently ("the wing as it stands"). Rejected: the engineer asked for the changed wing's margin; an answer for another wing, however worded, is read as the one asked for. (2) Refuse the plan with the reason the coupon's plan gives, so the request stops and says which change no step makes (chosen).

**Decision.** `check_wing_plan` and `check_repair_plan` add `run_leaves_out`'s reasons: a plan with a run, a sweep or an answer and no change, while words of the sentence are left unread, is refused, naming the words. A plan with a change beside the unread words is kept as before, the words listed. On the repair page, a question that writes a stress, or names the bondline with no word of thickness beside a word of shear, asks for the bondline's shear stress (`readRepairAsk`); "how thick is the bondline?" still reads the thickness.

**Evidence.** `api/tests/test_planner_kinds.py::test_a_wing_or_a_repair_worked_as_it_stands_while_the_sentence_asks_for_a_change_no_step_makes_is_refused`: passed. `npx tsx --test tests/repair-chat.test.ts`: 23 passed, with the live sentence. One question added to the `repair` bank. No real-model evidence yet.


## Amendment 10, 2026-12-09 (a problem stated whole on a blank coupon is planned, and a message carried from the start box waits for the assistant's status; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09, when a problem was stated whole in the workspace's start box: a strip's size, its plies listed bottom first, its supports, a load per unit of width and what to report. The coupon page sent the carried message as it first drew, before it had asked the API whether a model reads, so the page's fixed patterns read it alone and kept a word or two. And a blank project was never planned: the planner took a sentence only once the project held a setup (`kept`), so a statement that is the whole setup could only ever be read row by row, and stopped at the first row the page could not take.

**Options.** (1) Keep the blank coupon to the setup's readers and ask the engineer to apply, then ask again for the run. Rejected: the statement asks for answers, and a card of rows answers none of them. (2) Plan every sentence on a blank coupon. Rejected: "set the width to 30 mm" is one row, which the readers take at once. (3) Plan a blank coupon's message only when it states a setup (three values with units, or three rows read) and asks for a run or an answer, or lists what to work out ("Please report: 1. ...", "calculate the deflection"); anything less is read into rows as before (chosen). For the carried message: (a) send it at once, as before; (b) wait for the assistant's status, then send it (chosen); the wait is the one call the page already makes.

**Decision.** `ChatState.blank` (`lib/chat-route.ts`) is a kept, blank coupon's; `routeMessage` plans its message under option 3 (`statesSetup` and `asksPlan`, or `asksReport` with `REPORTS` of `lib/ask-words.ts`), and a reply to the plan's question goes back to the planner as on a kept one. The words that list what to work out are read on a blank coupon only: on one that holds a setup a statement with them is read into rows, as its bank asks. The coupon chat's carried message waits for `assistantInfo`, and the model's status is kept in a ref beside the state, so the message sent from the first drawing sees it.

**Evidence.** `tests/plan-route.test.ts` ("on a blank coupon a problem stated whole ..."), the bank harness's `blank` state, and the browser scenario "a problem typed in the start box waits for the assistant's status and is read whole" (status answered 1.5 s late; the model was sent the statement whole, once). The planner bank's "now make it 30 mm wide and run it again" is planned now (amendment 4 of ADR-0055 reads "30 mm wide"), and its gap mark is off. No real-model evidence yet.

## Amendment 11, 2026-12-09 (a blank coupon takes the test its statement names before the plan is made; not yet confirmed by the founder)

**Context.** The real-model check of amendment 10 (run 48234995378, 2026-12-09) found two bending problems stated on a blank coupon planned on a tension coupon's rows. The planner sets no test (`planner.offered_rows` leaves out the test and the units, since a test decides which rows there are), and a blank coupon has none, so a bending strip's span, its load and its test were each called "not something you can set here yet" and dropped; only the length, width and plies were planned.

**Options.** (1) Let the planner set the test on a blank coupon, offering every enabled test's rows at once and checking each row against the test the plan sets. Rejected for now: it changes what the model is told and how a plan is checked, and the agent-built model tree will replace this intake. (2) Read a blank coupon's statement into rows instead of planning it. Rejected: amendment 10's reason stands; a card of rows answers none of what the statement asks. (3) The page sets the test the statement names, by its own reading of the test's words, before the plan is asked, and says so; the plan is then made on that test's rows (chosen).

**Decision.** `routeMessage` returns the plan route of a blank coupon with `test` when the statement names a test the page offers that is not the coupon's yet (`statedTest`, `lib/chat-route.ts`: the setup patterns' own test words; a plate, a fibre tow or a hidden test never). The coupon chat sets it with `withTest` (a standard that does not cover it goes back to none), says "Test: Three-point bending. Set from your message, so the plan below can take its rows", and saves the project with the chat's latest rows before the plan is asked, so the planner reads the test. The bank harness sends the plan with the same test. The loading's row (`value`) now says to the model, as the ply thickness row says what it takes (`planner.ROW_TAKES`), that a load per unit of width is given as written with its unit, after the width and under force loading, and is multiplied by the width: the server took such a step since ADR-0088 amendment 8, but the model was never told, and dropped "5 N/mm across its width".

**Evidence.** `tests/plan-route.test.ts` (a named test, none, the coupon's own, four-point bending and a plate), the browser scenario "a bending problem stated whole on a blank coupon takes its test first ..." (the project the planner reads holds the test), `api/tests/test_planner.py` (the load row's words). The real-model re-ask of the two failed sentences with the test set first (run 48244276368, 2026-12-09): both get the bending coupon with length, width, span and layup; one dropped its load per unit of width, which the row's words now cover. A re-ask with those words is still to run.

## Amendment 12, 2026-12-09 (a unit is read by what it means, a field a step cannot read is left out and listed in the engineer's words instead of refusing the plan, and a refused plan names its steps by their quotes; not yet confirmed by the founder)

**Context.** A live check on 2026-12-09 (a bending problem stated whole in the start box) had its whole plan refused with "step N: the value or the unit given is longer than any a step takes". The statement wrote its load per unit of width in words: a unit of 17 characters, and a step's unit was held to 16 (`MAX_UNIT`) whatever it meant, though the tools read a load per unit of width since ADR-0088 amendment 8. The same statement without "of width" was planned whole and solved. The reason named a step of a plan the page never shows, and every other step was lost with it.

**Options.**
- *Raise the limit.* Rejected: a unit written out ("pounds-force per inch of width") is longer still; a length says nothing of what a unit means.
- *Read the unit by what it means (chosen).* A unit that reads as one (`reads_as_unit`: a load per unit of width by `line_load_unit`, or a unit the table names) is taken however the sentence words it; only text that reads as no unit is held to `MAX_UNIT`. It must still be written in the sentence beside its number, as before.
- *Refuse the plan on a field it cannot read, as before.* Rejected: one field the server cannot read cost the engineer every step that was right, and the card said nothing they could act on.
- *Leave that step out and list its words (chosen).* A step whose value or unit is too long to read (`TOO_LONG`) is left out, and its quote is listed as not read with the server's own reason `not_read` (no model schema offers it), in the engineer's words; the model's text is never shown. The other changes stand. A run, and the answers that read it, wait until what was not read is set: a run without a value the sentence gives would run something not asked for (step 4). With nothing else left there is no plan.
- *Name a refused plan's steps by number.* Rejected for the engineer, kept for the model: `shown_reasons` names a step by its quote ("“pull the top edge with 2 kN”: 2000 is not a number the sentence writes ..."), and the model's one more try is still given the numbered reasons.

**Decision.** As chosen above, in `planner.py` (`reads_as_unit`, `_value_reasons`, `check_plan`, `shown_reasons`, `plan_with`), `proposals.NOT_READ`, the unread part's `not_read` reason in `schemas.UnreadPart` and `lib/studio-api.ts`, and its words in `lib/proposals.ts` ("a step could not read it as written: set it on the page or say it again, and nothing runs without it"). The coupon-setup bank holds a made-up strip whose load is written out in words beside a numbered list of what to report.

**Evidence.** `cd api && uv run pytest -q tests/test_planner.py tests/test_planner_attacks.py tests/test_account.py`: 23 phrasings of a load per unit of width (N per millimetre of width, N/mm, newtons per millimetre, kN per metre of width, lbf per inch of width, lb per inch ...) are each read as a force per length and kept, and a force read from one is still refused; text that reads as no unit is still too long; a long value or unit is left out with its quote, nothing runs and the long text is nowhere in what the server keeps; a made-up bending strip with its load in words is planned whole; a refused plan names its step by its quote and the model's retry keeps the number. A real-model check of the touched bank (coupon-setup) is still to run.

## Amendment 13, 2026-12-09 (a message of several layups is planned case by case, run word or none, however the layups are listed; the page's own readers take none of its layups; not yet confirmed by the founder)

**Context.** Found in the live AI exams of 2026-12-09, on the coupon page reached from a part and from the start box. Problems are stated with several layups and the same asked of each: "Layups: a. ...; b. ...; c. ... What I need, for each layup: 1. ...". No run word is written, so the planner (the only reader that sets up several cases, amendment 5) was not asked. The page's patterns or the model reading rows took the first layup and dropped the others, and the chat did not say so. Amendment 5's server check asked for the cases only where the sentence wrote "each", "both" or the like, while statements list cases in other words too ("for all three", "layups a to d", a table).

**Options.** (1) Leave the route as it is. Rejected: the first case is set up as if it were the only one, and the engineer is not told. (2) Read each layup into a case on the page itself. Rejected: only the planner plans cases, one approval each (amendment 5), and a second way would differ from it. (3) Plan a message that writes two or more layups whole, whether or not it names a run, on a kept coupon or a blank one. A message that changes one layup into another is one case, as before. Where no model reads, the page's readers read none of the layups and name them. Chosen. (4) Keep amendment 5's "each" as the test. Rejected: it is one phrasing of several, and the ability is several layups stated.

**Decision.**
- **What counts as several cases.** The page (`caseLayups`, `lib/studio-chat.ts`) and the server (`planner.case_layups`) use one rule. Two or more distinct layups are written whole: `writtenLayups`, the API's `LAYUP_WRITTEN` read by `layup_parts`, so a layup longer than the form's rows still counts. None of them is changed into another:
  - no "to", "into", "with", "by" or an arrow alone between two of them ("from [0/90]2s to [45/-45]2s", "replace ... with ...");
  - no "instead of", "rather than" or "in place of" just before one.
- **Route.** `routeMessage` (`lib/chat-route.ts`) sends such a message to the planner (`statesCases`) on a kept coupon or a blank one, where a model reads and the API is there. A question about two layups is answered, not planned. Words to be said are not planned.
- **Server.** The server's `unlisted_cases_reason` asks the model to list the cases by the same rule, with no "each" needed.
- **Where no model reads.** `readMessage` reads none of the layups. `applyMessage` adds the note "Layups not read: [0/90]2s, [30/-30]2s, ..., each its own case. This coupon holds one layup at a time: give the one to set up first, run it, then give the next." The rest of the message is read as before.

**Evidence.**
- `npx tsx --test tests/plan-route.test.ts tests/studio-chat.test.ts` and `cd api && uv run pytest -q tests/test_planner_cases.py`, on made-up statements:
  - Three layups with "What I need, for each layup" are planned on a kept coupon and a blank one. So are "both at 5 kN", "for all three" and "layups a to d".
  - A table of layups counts its layups.
  - A change from one layup to another ("from ... to", "instead of", an arrow, "replace ... with") is not planned, nor is one layup written twice or a question.
  - With no model, the patterns read none of the layups and the note names them.
- The planner bank has the same kind of question with no run word (`tests/assistant-questions/planner.json`, offline: the note; live: Case 1 of 3).
- No real-model evidence yet.

## Amendment 14, 2026-12-09 (one coupon loaded more than one way is a case for each loading; a case may be stated in two places of the sentence; a travel written as a length names displacement control; not yet confirmed by the founder)

**Context.** Found in a live AI exam, 2026-12-09. A statement gave three layups and said to pull each coupon twice: once by a grip travel of a length, once by a force written for each layup. The coupon planner marked both pulls not_offered, since it was told that words asking to run more than once are not offered, and kept no cases. Two more limits stood behind that:
- A case was one span of the sentence. A layup pulled two ways is stated in two places, the layup in one list and the loading in another.
- Displacement control was set only when the sentence wrote the word. "A 1 mm grip travel" does not.

**Options.** (1) One plan that runs a coupon twice. Rejected for the reasons of amendment 5. (2) Cases by layup alone, each pulled one way. Rejected: the second loading is then dropped with no word. (3) A case for each layup with each loading, listed layup by layup. A case may be its layup's words and its loading's words, each copied as written and joined by " … ". Chosen.

**Decision.**
- **What the coupon planner is told** (`api/specialists/planners/coupon-plate/specialist.md`):
  - one coupon loaded more than one way is a case for each loading;
  - when the layups and the loadings are stated apart, each case is one layup with one loading, joined by " … ";
  - words that ask for more than one run are cases, never not_offered.
- **What the server checks** (`planner.case_parts`, `read_cases`, `own_words`):
  - each part of a case must be words of the sentence;
  - a case's plan reads its own parts, and the parts of the other cases that are not its own are blanked, so another case's loading is refused whichever words a step quotes.
- **Displacement control.** Displacement control is named by a length written within a few words of a word of travel ("travel", "stroke", "displaced", "displacement", "extension", "elongation"; `planner.travel_written`), as a force's unit already names force control.

**Evidence.**
- `cd api && uv run pytest -q tests/test_planner_cases.py` (made-up coupon of two layups each pulled two ways): case 1 (layup a, travel) and case 2 (layup a, force) are planned in order, and a plan of case 2 that quotes layup b's force is refused. A case part not in the sentence is refused. A travel written as a length names displacement control; a length alone or a travel with no length does not.
- `tests/test_specialists.py` holds the planner's new words (`tests/fixtures/specialists/words.json`, rewritten by its switch).
- The planner bank has the question offline and live (Case 1 of 4).
- No real-model evidence yet.

## Amendment 15, 2026-12-11 (a plan's answers are asked all at once, and an answer not given stops no other; not yet confirmed by the founder)

**Context.** Amendment 2 had the page ask a plan's answer steps one at a time in the plan's order, and none after one that was not given. Each answer is its own question of the same result, read from the same fact sheet, so the order bought nothing:
- Asked in turn, each answer waited on the one before it. A plan's answers took one model call after another, with the page's report of each step between them. In the plate strip of 2026-12-11 (live commit 984a1dab, read from `model_call_times`), three answers took 12 s in turn, each call 2 to 4 s.
- One answer that could not be read ("No answer to read in this result") skipped every answer after it, and the server stopped the plan at it. In the same run the last of the three answers was not read, and the stage was given back to its planner for two more calls (ADR-0191 amendment 16).
- The wing, repair, part and joint pages already asked every ready answer at once (`components/workspace/*-plan.tsx`), but their steps' view (`kindViews`) still skipped every answer after one that failed. An answer given before it then showed as skipped, and its report was refused.

The founder asked on 2026-12-11 that the agents answer faster, and approved the plan whose fourth part is to run in parallel what does not depend on another step ("ok lets start making this fast i like your plan").

**Options.**
1. Keep the order, and only stop skipping after a failed answer. Rejected: the answers would still wait on each other.
2. Ask the answers in one model call. Rejected for now: it changes the result-answer route and its question bank, and each answer has its own guards and its own place reading (ADR-0181 amendment 1).
3. Ask every answer at once, and let an answer not given fail alone. Chosen.

**Decision.**
- **The page** (`lib/plan-steps.ts` `answersDue`, `components/studio/plan-card.tsx`) asks every answer step that has not started, once the QA has let the result through, and each once. An answer not given is shown failed. The others are still asked, shown and reported with their own words. No answer is asked on a result the QA stopped or skipped, as before.
- **A kind's steps** (`lib/plan-kinds.ts` `kindViews`): a failed or skipped answer skips no step after it. A step that is not an answer still skips every step after it.
- **The server** (`planner.report_step`, `plan_state`):
  - A failed answer fails alone. Other answers are left as they stand and may still start. Steps that are not answers and had not ended after it are skipped, as before.
  - Any other failed step stops the plan as before, and no answer starts on it.
  - While only answers have failed, the plan is `running` until every answer has ended, then `stopped`. A stage waiting on it waits until then. ADR-0191 amendment 18 ends such a stage as done rather than planning it again.

**Evidence.**
- `cd api && uv run pytest -q tests/test_planner_runs.py tests/test_planner.py`: 70 pass. Two new tests:
  - an answer not given leaves the other two to run and end;
  - a QA that fails still skips every answer, and no answer starts on it.
- `npx tsx --test tests/plan-answers.test.ts tests/plan-kinds.test.ts`:
  - two answers are due at once;
  - after a failed answer the other is still due and keeps its words;
  - a kind's second answer is not skipped after a first not given.
- `npm test`: 1,106 pass.
- The browser scenario "a plan with two answers asks both at once" (`tests/browser/workspace.spec.ts`) sees both answers asked together.
- Time saved on the live site: not yet measured; it is read from `model_call_times` after the deploy.

## Amendment 16, 2026-12-11 (a planned answer whose words do not come is read from the run's own result where it asks for a value of the whole result, and waits for the fact sheet; not yet confirmed by the founder)

**Context.** Found in a trial of a bending problem stated whole on the live site, 2026-12-11, the trial amendment 15 names. The plan's third answer step asked for the deflection at the middle of the span and ended "No answer to read in this result", though the result holds the deflection: a question in the chat straight after was answered from the same result. The card asks the result's answer in words (ADR-0102). When no words come back, for any reason (no fact sheet yet, the guard set the words aside, the call failed), it fell back to the verdict and its number, `answerStat`. That reads only a failure answer. A strip with no strength has none, so any other question got no answer, and one with a strength got the verdict to a question of a displacement or a force. The card also asked as soon as the fields were read, though the fact sheet arrives after them (ADR-0056 amendment 11), and an answer asked is never asked again. Why the words did not come in the trial is not known: no network log was kept. Amendment 15 lets the other answers go on after one not given; this one gives that answer.

**Options.**
1. *Ask the answer in words again.* Rejected alone: it fails the same way when the guard sets the words aside, and costs a call each time.
2. *Answer every planned question from the result by code.* Rejected: a question of why, or of a ply at a place, needs the reading in words or a model's reading of the place (ADR-0181).
3. *Read the questions the page already reads by code (chosen).* The chat reads a question of the whole result, the reaction, the largest displacement or the modulus, from the fields with no model (`summaryAsked`, `summaryAnswer`, ADR-0099 amendment 4). The card now does the same when no words come. A bending coupon is read where a flexure test reads it, at the loading nose on its centre line (ADR-0089 amendment 10), with its sign and place. The largest displacement follows with its own place and its signed component, since it may lie elsewhere: on the made-up unsymmetric strip of the question banks (ADR-0102 amendment 9) it lies at a corner of the width, 1.8 % larger than the deflection under the nose. Other questions keep the verdict beside its number, as before, and with no verdict there is still no answer.
4. *Wait for the fact sheet (chosen, with 3).* A run that lists a fact sheet among its outputs is waited for before the answers are asked.

**Decision.** `plannedAnswer` in `lib/studio-answer.ts` gives the card's answer when no words come. `summary.flexure` is read from the fields as the package writes it (`lib/studio-api.ts`; no number is computed on the page). `components/studio/plan-card.tsx` waits for the fact sheet. The verdict never answers a question of a displacement, a force or the modulus. The words of a question the chat's reader does not take ("how far does it deflect") are not widened here.

**Evidence.**
- `npx tsx --test tests/studio-answer.test.ts tests/followed.test.ts`: a bending result given a made-up reading at its loading nose answers the deflection at the middle of the span under the nose with its sign, and the largest displacement apart with its own place; without the reading the same question gets the largest displacement, not the verdict.
- On a result with a verdict, questions of a deflection, the reaction and the modulus get those, not the verdict, while a question of failure keeps it. With no verdict and no reader, the answer is still "No answer to read in this result".
- The wait for the fact sheet is held by the browser scenarios of the plan card (`tests/browser/workspace.spec.ts`), whose answers still come; a fact sheet that arrives late is not staged in a browser here (UNVERIFIED).

## Amendment 17, 2026-12-13 (a layup written as the list of its angles is one layup step; not yet confirmed by the founder)

**Context.** The planner was told that a layup written whole, such as [45/0/-45/90]s, is one layup step, and the layup tool took "the layup exactly as the sentence writes it, brackets and all". A sentence that lists its plies' angles with no brackets (such as "0, 45, -45, 90 degrees") was planned as one row step for each ply. On a problem stated whole, with its sizes, its load, its material and its answers, the extra rows pushed the plan past its most steps (24, the software's check and QA among them, amendment 5). The plan was refused and written again, and the second call wrote the same list as one layup step, which the setup's own reader reads (`setup_tools.layup_parts` reads a list with no brackets as it reads one in brackets).
- In a check of the first plan on two made-up coupons (2026-12-13 UTC, scratch run, about $0.16), an eight-ply strip whose angles were listed was refused: 25 steps of the model's, 27 with the software's, 2,744 output tokens. A tension coupon with its layup in brackets was kept on the first call.
- The counted three-point bending exam of 2026-12-12 wrote its plan twice too; its kept plan holds the angles as one layup step. The first plan's reasons were not stored, so its cause is the same one by likeness only.
- A plan written twice costs one more planning call, about 8 s with fast mode on (ADR-0225 amendment 1), at the founder's ask of 2026-12-11 that the agents answer faster.

**Options.**
1. *Raise the most steps.* Rejected: the cap holds a whole problem in one approval card, and the plan would still be eight rows where one step says the same.
2. *Turn rows for each ply into one layup step in code.* Rejected: the quotes of such rows are the model's pieces of the list, and joining them guesses at what the sentence wrote.
3. *Tell the planner that a list of angles is a layup written whole (chosen).* The layup agent's words for the coupon and plate planner (`api/specialists/layup/specialist.md`) and the layup tool's `takes` (`tool_groups/coupon_plate.py`, so `lib/tool-list.json` too) now give a list of angles, bottom ply first, such as 45, -45, 0, 90, beside the bracketed example. The value is copied as written without the word degrees, which the reader does not take.

**Decision.** Option 3. Nothing the server checks changes: a layup step's value must still be written so in the sentence and be read whole by the setup's reader, and the plan still holds at most 24 steps.

**Evidence.**
- `cd api && uv run pytest -q tests/test_planner_cases.py`: a made-up coupon whose eight angles are listed is kept as one layup step (23 steps with the software's). The same plan with a row for each ply is refused with 30 steps and that reason alone.
- `uv run pytest -q tests/test_specialists.py tests/test_tool_list_coupon_plate.py tests/test_planner.py tests/test_planner_attacks.py tests/test_tool_list.py`: 225 pass with the cases test, the words' fixtures written again from the new words.
- The planner bank (`tests/assistant-questions/planner.json`) gains a question: a width and an eight-ply list of angles, planned as a row, one layup step with the list as written, the check, the run and the QA. The offline banks pass (`npx tsx --test tests/assistant-questions.test.ts tests/plan-faults.test.ts tests/site-check.test.ts`: 86 pass). Its real-model run is owed at the merge desk.
- Planning time on the live site: not yet measured; read from `model_call_times` after the deploy.

## Amendment 18, 2026-12-13 (a problem stated whole on a blank coupon is planned however it asks for its answers; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-13, from a three-point bending problem stated whole in the start box: a request ending in a question mark, the setup, then a line saying how many values were needed and a list of them. Amendment 10 plans a blank coupon's statement only when it asks with `asksPlan`'s words (run, solve, tell me, check whether, ...) or `REPORTS` (report:, calculate the, ...). This one used none of them, so it was read into rows: the rows and the run were right, and none of its questions was answered.

**Options.**
1. *Add the missing words to the lists.* Rejected: the next statement asks in other words again; a list of verbs is the fault.
2. *Plan every blank coupon's message that states a setup.* Rejected for now: a statement that only describes asks nothing, its rows are applied by the engineer as before, and many bank questions read such setups into rows.
3. *Ask a model whether the statement asks anything.* Rejected: one more call before every message, and who answers is the page's fixed order (ADR-0121).
4. *Read how a sentence asks, not which verb it uses (chosen).* A statement asks when one of its sentences, or one line of a list, is a question, ends in a question mark, or asks for an answer: a request to find, give, check or work something out, a need ("I need", "we would like"), or a heading of what is wanted ("Required:", "Find:"). A request to set something ("please use these plies") asks for no answer.

**Decision.** Option 4. `asksOfStatement` (`lib/ask-words.ts`) reads it; `routeMessage` (`lib/chat-route.ts`) plans a blank coupon's statement that states a setup and asks so, beside `asksPlan` and `asksReport`. Words to be said (`TELLS`) are still no ask. A coupon that holds a setup is read as before. The wing and repair chats do not use the new reader.

**Evidence.**
- `tests/plan-route.test.ts`: six made-up ways of asking (a request with a question mark, a need and a list, "Required:", a question at the end, "I'd like", "please find") are planned with their test; a statement that only describes, or asks only to set its plies, is read into rows.
- The whole page suite: `npx tsx --test tests/*.test.ts`, 1,131 tests, none failing; no bank question changed its route.
- The planner bank (`tests/assistant-questions/planner.json`) gains a made-up question: a request ending in a question mark and a list of the two values needed. Its real-model check is the merge desk's.
- The statement found on the live site now reaches the planner with its test set (checked privately; the statement is not in the repository).

## Amendment 19, 2026-12-13 (a problem stated whole on a kept coupon is planned too when it asks for its answers; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-13, from a bending problem stated whole in the start box. Its sizes made the start box draft a part in CAD first, and the rest of the words reached the coupon page on a project that already held the part's sizes. So the coupon was not blank, amendment 18 did not apply, and the kept coupon's route plans only on `asksPlan`'s words. The statement was read into rows; one row (the load) was refused, the run solved the default load, and none of its questions was answered. A coupon that holds a setup is just as often where an engineer states a new problem.

**Options.**
1. *Count a coupon as blank when its rows came from a CAD draft.* Rejected: the coupon then holds rows the engineer applied, and a blank coupon's route sets the test before the plan is shown.
2. *Keep amendment 18 for blank coupons only.* Rejected: the same statement is answered on one coupon and not on another, depending on how the engineer arrived.
3. *Plan a kept coupon's statement that states a setup and asks for its answers, read as amendment 18 reads them (chosen).* The plan shows every change before anything changes, as every kept plan does. The page sets no test first on a kept coupon: a test the statement names is the plan's to show.

**Decision.** Option 3. `routeMessage` (`lib/chat-route.ts`) plans a kept coupon's message where `statesSetup` and `asksOfStatement` both hold, beside `asksPlan` and `statesCases`. On the results page a statement that asks by a question mark stays a question of the solved coupon (ADR-0100 amendment 2); one that asks by a list or a verb ("Report the largest stress") is planned. A statement that only describes is read into rows as before.

**Evidence.**
- `tests/plan-route.test.ts`: three made-up ways of asking are planned on a kept coupon, two of them on the results page too; a statement that only describes is read into rows; a question of the solved coupon is not planned; words to be said are no ask.
- Two coupon-setup bank questions (a stated coupon asking for the largest stress in each ply, on the setup and the results page) now go to the planner, where they were read into rows; their judges ask for one plan with a run and the answer read from the new result. Their real-model check is the merge desk's.

## Amendment 20, 2026-12-13 (a coupon's plan may set its test, named or given by the plan's own rows; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-13, from the same statement as amendment 19. Planned on a tension coupon, the strip would still have lost its span and its load: the planner set no test (amendment 11 left that to the page, which sets a test only from its own test words), and the statement named none. It said only that the strip lay on two supports a span apart and was pushed down between them.

**Options.**
1. *More test words for the page.* Rejected: the next statement describes its test in other words; a list of words is the fault amendment 18 removed.
2. *Let the model set the test as freely as any row.* Rejected: a choice is set only when the sentence names it (step 4), and a wrong test changes every row after it.
3. *Let the plan set a coupon's test where the sentence names it or the plan's own rows give it (chosen).* The test is offered as a row, its choices the coupon tests the workspace runs. The rows only another of those tests shows are offered too, each with the tests that show it. The server sets the test as the page's `withTest` does and reads every later row for the new test. A test the sentence does not name stands only when the plan's other rows, each copied from the sentence, are rows of that test alone among the tests offered, the one with the fewest rows of its own. For example, a support span is only a bending coupon's, and with no load span it is the three-point one.

**Decision.** Option 3.
- `setup_tools._test_change` sets a coupon's test to one of `coupon_tests()` (the workspace's enabled tests, never the plate or the fibre tow). It resets a standard that does not cover the new test to none, with its specimen and a Size from that its size wrote. A plate's test is still set on the page.
- A row of another test is refused with "set the Test first".
- `planner.offered_rows` offers the test and the rows with `shown_for`. `planner.test_reason` judges the test against the sentence and the plan's rows. `check_plan` moves the test step to the plan's first change and refuses a plan that sets the test twice.
- The coupon planner's words say to set the test first when the sentence states another test, by its name or by how the coupon is held and loaded.
- A tension coupon stated on a bending one ("pulled") has no row of its own, so it stands only when the sentence names the test. This is a known limit.

**Evidence.**
- `api/tests/test_setup_tools.py`: a test change clears a standard that does not cover it and reads the span after it. Tests the workspace does not run, the plate's test and a blank test are refused. A span before its test is told to set the test first.
- `api/tests/test_planner.py`: the coupon is offered its test and the rows only another test shows; a plate is offered neither. A made-up bending strip on a tension coupon is planned with the test first, wherever the model put it. A test neither named nor given by the plan's rows, or set twice, is refused; a test the sentence names stands.
- The planner bank gains a made-up question: a bending strip stated whole on a ready tension coupon, its test named in none of the page's words. Its real-model check is the merge desk's.

## Amendment 21, 2026-12-14 (another case's words are taken out of the sentence as whole words; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-14, by a plate stated at several total thicknesses with its plies "of equal thickness" and their count written as a word. Each case was planned with the other cases' words taken out of the sentence (amendment 5, `own_words`). That took a case's words out wherever they first stood, also inside a longer number: taking out "5 mm" blanked the end of "15 mm". The first case's own total was then no longer words of the sentence, so the ply thickness worked out from it (ADR-0207) was refused twice with "the total's quote is not words of the sentence", and the request stopped with nothing set up.

**Options.**
1. *Ask the model to quote the total with more words around it.* Rejected: the quote was right; the server had changed the sentence under it.
2. *Take another case's words out only where they stand as whole words (chosen).* Words that begin or end with a letter or a digit are not found inside a longer word or number: "5 mm" is not the end of "15 mm", and "1 mm" is not the end of "0.1 mm".

**Decision.** Option 2, in `planner._span_of`, which only `own_words` uses.

**Evidence.** `api/tests/test_planner_derived.py`: a made-up panel at three total thicknesses, 15, 5 and 3 mm, its six plies of equal thickness. Each case works out its own ply thickness, and the first keeps "15 mm" when "5 mm" is taken out. A decimal ("0.1 mm" beside "1 mm") is kept whole too, and so are cases that end a longer decimal or number ("0.5 mm" in "10.5 mm", "2 mm" in "12 mm"). All three fail without the change. `api/tests/test_planner_cases.py` passes unchanged.

## Amendment 22, 2026-12-15 (a step the page reports keeps a long note, shortened, and is never refused for it; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-15, by a plate stated at several thicknesses. The first case was planned, approved and solved. The page then reported the QA step with its line, which names the job's second solver's comparison and lists the values that did not agree. That line was longer than the 400 characters a reported note may hold, so the report was refused (422). The QA stayed planned and the plan running, so the stage waited on it for good: the page asked the request's next step several times, was told it was waiting, and stopped. The next cases were never planned.

**Options.**
1. *The page shortens the note before it reports it.* Rejected as the only change: a page already open, or any other caller, would still be refused and stall the plan.
2. *The server keeps a longer note, shortened to its first 400 characters, ended at a whole word with an ellipsis (chosen).* The report is never refused for its note's length, and the step ends as reported. The QA's full reading stays on the page, and the note is its first line.
3. *Raise the limit.* Rejected: some list is always longer, and a note is a line, not a report.

**Decision.** Option 2, in `schemas.StepReport` (`note_within`, `STEP_NOTE_LIMIT`). It covers every plan's step report, a part's included (`PartStepReport`).

**Evidence.** `api/tests/test_step_note.py`: a made-up line of 40 values is kept to 400 characters, cut after a whole word, and a short note or none is kept as written. `api/tests/test_planner_runs.py`: a QA reported with such a line ends its step and the plan reaches its end; that test fails without the change (422).

## Amendment 23, 2026-12-18 (the live site allows 60 planned requests per person per day; confirmed by the founder)

**Context.** The cap of 30 planned requests per signed-in person per day (the Limits paragraph above) is set on the Worker in `wrangler.jsonc`. On days when one sign-in drives several live checks of the assistant, the 30 are used up before the day's work is done, and a multi-case request started near the cap would stop part-way: a five-case plate request alone keeps about seven plans. The count resets at midnight UTC.

**Options.** (a) Keep 30 and wait for the reset: no change, and the work waits up to a day. (b) Raise the Worker's value to 60: one line, takes effect when the merge deploys, and one person's day is still bounded. (c) Remove the cap: rejected, the bound on one person's daily spend is the reason the cap exists. (d) Exempt one sign-in: rejected, a rule for one person is not a rule of the product.

**Decision.** (b), the founder's choice of 2026-12-18 ("Raise it to 60 a day", on the question "Raise the site's daily AI request limit"): `ANISOTROPY_AGENT_REQUESTS_PER_DAY` is "60" in `wrangler.jsonc`. The default in the code when the variable is unset stays 30, and the cap on model calls per person per day is unchanged.

**Evidence.** `api/tests/test_planner.py` (the setting is read from the variable and refused when it is not a whole number of at least 1); the value itself is configuration, no evidence yet of its effect on spend.

## Amendment 24, 2026-12-19 (a number in a table cell takes the unit its column's head names)

**Context.** A statement may give its plies' thicknesses as a table whose column head carries the unit ("Thickness, mm"). The check that a step's unit is the one written beside its number found no unit after a number in a cell, so a ply thickness step from the table was refused for a unit the sentence plainly gives.

**Decision.** `planner.units_beside` reads a number that stands alone in a table's cell with the unit its column's head names after a comma or in brackets ("t, mm", "Thickness (mm)", "E [GPa]"); a number outside a table is read as before.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py`: a made-up table's thicknesses are taken with the head's unit, bottom first, split by commas.

## Amendment 25, 2026-12-20 (words that ask for a step and that no step takes refuse the plan)

**Context.** The real-model planner bank (question planner#2, run 50564741128, main e28039fc) asked a plate to be pressed in cosines from its middle, simply supported on every edge, run and asked for its deflection. The model planned the pressure alone and listed nothing as unread; the plan passed every check, since no check looked for words that ask for a step and that no step takes. The engineer would approve a pressure and get no supports, no run and no answer.

**Decision.** `planner.asked_unplanned` reads the sentence (the case's own words, when it has several) for words that ask for a step: a run (run, solve, analyse), a support (support, hold, clamp, pin, fix, restrain), a pressure (press) or an answer (give, report, find, compute, calculate, plot, "what is", "how much/far/many"). Each such word's clause, up to the next comma, "and", "then" or full stop, must be taken in part by a step's quote or by the words the plan lists as not read. Otherwise `check_plan` refuses the plan, naming each clause once, and the model's one more try plans it or lists it with its reason. It is checked only when the plan has no other reason, as `run_leaves_out` is. The words name no benchmark and no bank question.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py`: a made-up plate pressed in cosines, pinned, solved and asked how far its middle moves, planned as the pressure alone, is refused with the three clauses named; listed as not read, it is not. Four offline fixtures that quoted only part of their sentence were narrowed to the steps they test. Full api suite: only the four failures already on main.

## Amendment 26, 2026-12-21 (a heading of asks named by what it holds; not yet confirmed by the founder)

**Context.** PL8 (live 8bf43a5c) listed its asks under a heading made of a need word and a noun for what is listed. `asksOfStatement` read none of its lines as an ask, so the statement went to the form reader, which cannot set a plate's supports or a sine pressure, and no plan was made.

**Decision.** The heading pattern in `lib/ask-words.ts` also takes a need word (required, wanted, requested, expected) before the noun, the nouns values, quantities and deliverables, and "requested" after the noun.

**Evidence.** `npx tsx --test tests/plan-route.test.ts`.

## Amendment 27, 2026-12-21 (a verb said of something is no ask for a step; not yet confirmed by the founder)

**Context.** PL9 (live 20133dd4) said its supports go round the edge with the verb "run". Amendment 25's check took that verb as an ask for a run the plan left out and refused every plan, so the stage stopped.

**Decision.** `planner.asked_unplanned` counts a verb of `ASK_WORDS` only where its clause opens with it, after a list's mark or the words a request opens with (please, then, to, I would like you to and the like, `LEAD_IN`). A verb with any other word before it in its clause ("the stiffeners run along", "a full report") is said of something. A question's words ("what is", "how far") always ask.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_5.py`.

## Amendment 28, 2026-12-21 (a problem stated whole is never a question about the page; not yet confirmed by the founder)

**Context.** PL11 (live 89d7b5f4) named its stacking sequence and ended by asking whether it should worry. `routeMessage` asked the fixed-answer topics first, and the layup-advice topic took the whole statement, so no plan was made and the page answered with layup advice.

**Decision.** A message that states a setup and asks of its result (`statesSetup` and `asksStatement`) skips the fixed-answer topics and goes on to the planner's routes. A short question about a layup is answered as before.

**Evidence.** `npx tsx --test tests/plan-route.test.ts`.

## Amendment 29, 2026-12-22 (a label is planned by the words under it; not yet confirmed by the founder)

**Context.** A problem written under labels had its second plan, made after its mesh check failed, refused: amendment 25's check took the label over the supports as a request of its own, though every support was planned from the words after it.

**Decision.** In `asked_unplanned` an asking word that is a label (a colon after it) covers the words under it, up to the next blank line. A step or an unread entry that takes any of them has planned it; with none, the label and its words are named as before. On the page, `asksPlan` also takes a change or a run whose verb opens a new sentence ("... on the face. Solve it"), where it took only one that opened the message or a clause.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_7.py`. The real-model check of the planner and draft banks: no evidence yet.
## Amendment 30, 2026-12-22 (a layup written in two ways is one case; not yet confirmed by the founder)

**Context.** "[0/90]s, that is [0/90/90/0]" was refused as two layups, each its own case. (Amendment 29 is on a branch not merged when this was written.)

**Decision.** `planner.case_layups` and the page's `caseLayups` compare layups by the plies they build, the mirror written out. Two that build the same plies are one layup.

**Evidence.** `cd api && uv run pytest tests/test_planner_cases.py`; `npx tsx --test tests/angle-axis.test.ts`.

## Amendment 31, 2026-12-22 (a plan keeps every sign, unit and ask of its sentence; not yet confirmed by the founder)

**Context.** An audit of the workspace AI found plans that passed the checks and were not the sentence's. "Put −5 kPa on the face" was accepted as 5 kPa, which presses instead of lifting. A bonded joint and a repair took a unit from another number of the sentence. The check for an ask left out (amendment 25) knew few verbs, so "tell me", "pull", "set" and "determine" were dropped without a word, and only a coupon's or a plate's plan had that check. One ply's angle counted from x was set as if counted from y, though a whole layup's is turned.

**Options.**
1. Tell the model in its instructions to keep signs, units and asks. Rejected: it is told already, and nothing holds it to that.
2. Have the server correct the value. Rejected: a corrected plan is one the model did not write, and a wrong correction would be silent.
3. Refuse the plan with the reason, so the model's one more try fixes it, or the engineer reads why (chosen).

**Decision.**
- *Signs.* `proposals.lost_sign`: a number that every place of the sentence (or the step's own quote) writes with a minus, "minus" or "negative" is refused without it. A suction given as a pressing pressure is refused. A strength in compression, a compression test's load and a force whose sense the step gives are sizes, and need no minus. A part's force, moment or acceleration may turn its direction instead.
- *Units.* `planner_kinds._no_unit` refuses a repair's or a joint's value whose unit is not the one beside that number, as a coupon's and a part's already is. A place that writes no unit beside the number, such as a range's first end, refuses nothing.
- *Asks.* `ASK_VERBS` holds more of the verbs that open a request. A verb that is also a noun ("pull", "load", "set") asks only of something it is done to. The wing's, the repair's, the joint's and the part's plans have the same check. What a part's run answers in the server's own words (a repair's verdict, a study's trust) is no ask left out. The reason is given beside what the tools refuse, so one more try can answer both. An engineer's change of a waiting stage ("make it 50 mm instead") may take the place of what was set before it, so an earlier setting left out then is no ask dropped; the run and the questions still are (`planner.changed_by`).
- *One ply's angle.* A ply row in a sentence that counts angles from x is turned to the page's count from y, and the step says so.

Words that only name the axis a step counted its angles from are taken as read, so they are not also listed as something that cannot be set.

**Evidence.** `cd api && uv run pytest tests/test_plans_keep_signs.py`: the audit's cases and made-up ones, refused and accepted. Every plan the question banks script still passes.

## Amendment 32, 2026-12-22 (moduli under one unit, a listed layup read from its quote, and thicknesses in the list's order; not yet confirmed by the founder)

**Context.** Constants written as bare numbers under one unit ("Constants in GPa: E1 = 41, E2 = 9") were refused when the step gave that unit, and taken in the page's own unit when it gave none. A layup step whose value was the model's own angles was refused even where its quote lists the plies.

**Decision.**
- `units_beside` gives a modulus or a strength with no unit of its own the one stress unit its sentence names over the list, or after it ("all in GPa"). Two units, or one in another sentence, give none. A Poisson's ratio takes none.
- Where a layup's value is not in the sentence and its quote lists the plies, the server reads the quote. The model's own angles are never taken.
- Where the list gives each ply's thickness, the thickness step must give them bottom ply first, as the layup is.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_8.py tests/test_planner.py`. The real-model check of the planner bank: no evidence yet.

## Amendment 33, 2026-12-22 (a plan stands when all it missed is a result asked for, and the card says which; not yet confirmed by the founder)

**Context.** Long statements of bonded joints were tried on the live site. Every value was read right, and each plan was refused whole over one small part:
- a result asked for in a second sentence that no step answered, though the model may have listed it: the list of words not read kept the first five and dropped the rest without a word, and a quote over 400 characters too;
- an opening line that only sets the problem ("Solve this problem using ...");
- an adherend's name, which no answer needs, put in words that are not the sentence's.

The engineer got nothing, not even the answers the plan did hold.

**Options.**
1. Tell the model to list more. Rejected: it may have, and the server dropped it.
2. Take the check for an ask left out (amendments 25 and 31) away. Rejected: it catches supports and loads dropped in silence.
3. Keep every check for the plan and for its one more try. Only when that try fails too, read the plan once again and let two faults go, each said on the card before the approval (chosen).

**Decision.**
- *After the one more try* (`planner._without_results`): the second plan, then the first, is checked again with two faults let go. (a) A clause left out that opens on a word asking for a result ("give", "find", "what is", "how much"), with no hold or loading said in it and no number the rest of the sentence does not write, or one that supposes another case ("if the length were doubled"). It joins the words not read with the server's own reason, `not_planned`: "this plan does not answer it; ask it on its own once this is worked". (b) A name that is not the sentence's, where the values it labels are stated whole beside it: the joint's row has no name, and a repair's material is "as described". Any other fault refuses the plan as before. "Solve", "check", "run", and a support or a load left out still refuse it.
- The page keeps the asks not answered on the card after the approval too, since the answer beside it is not all that was asked. The first five lines stand open, the rest fold under a count, and a long quote is cut at 160 characters for show.
- The words not read hold 24 entries, of any length (`MAX_UNREAD`). A refusal names every clause left out, not the first five.
- A line that sets the whole problem and names nothing to work on is no ask of its own once a step takes other words.
- A name is the sentence's when each of its words is written there, in any order (`planner_kinds.name_written`).

No instruction, tool or schema the model is shown changed.

**Evidence.** `cd api && uv run pytest tests/test_plans_stand.py`, on made-up sentences: what stands, what is said, and what still refuses. `npx tsx --test tests/proposals.test.ts`.

## Amendment 34, 2026-12-23 (a plan does not call unread what its steps did, or name two origins for one place; not yet confirmed by the founder)

**Context.** The planning questions were asked of Claude Opus 5.5 again before ADR-0225 amendment 3 (Assistant check run 51382457745, 33 plans, 2026-12-23). Every plan set up the right thing, and two cards said something false. "Make the ply my own: E1 = 17,800 ksi, ..." set every constant and listed "make the ply my own" as not something you can set here yet. A place given from the plate's centre was turned to the page's corner (ADR-0181 amendment 9), and the answer line still ended "measured from the plate's centre".

**Decision.** Code settles both, whatever the model writes. Words left unread that only say the ply is the engineer's own are left out where the plan sets a constant of that ply; a word such a phrase is not made of (a value, "not", another change) keeps them on the card, and so does a plan that sets no constant. Once every coordinate of an answer line is written from the corner, words that say its coordinates are measured from the centre are left out; the engineer's own coordinates stay beside each one.

**Evidence.** `api/tests/test_plans_keep_signs.py`, three new tests. No call to the model was needed: the plans' steps are unchanged.

## Amendment 35, 2026-12-23 (a problem that ends in its question is planned, and a question no page answers stays on the card; not yet confirmed by the founder)

**Context.** A repair problem stated in many values, its last line a question, was answered by the page's patterns with a line on a ply's weave, and no model was asked: `isQuestion` read the question mark at the end as the whole message's. On the same problem a question no page works out yet was listed on the plan's card and gone from it after the approval, so the answer never said that one part was missing.

**Options.** For the first: (1) send every message of several sentences to the planner. Rejected: "Thanks. What fails first?" is the page's, free and at once. (2) Read the sentences that tell apart from the ones that ask, and judge the message by the ones that tell (chosen). For the second: (1) keep every line of the card after the approval. Rejected by amendment 33: a value not taken is a choice made before it. (2) Keep the questions (chosen).

**Decision.**
- `toldAndAsked` (`lib/ask-words.ts`) splits a message into the two. `describesRepair` counts the values of the sentences that tell, and `asksRepairPlan` takes a question after a change as an answer asked. A message of questions alone is never a plan, as before.
- `leftUnanswered` (`lib/proposals.ts`) also keeps a part marked `not_offered` that asks for a result or writes no number. A question says "not worked out here yet, so it is not in the answer" in place of "not something you can set here yet".

No instruction, tool or schema the model is shown changed.

**Evidence.** `npx tsx --test tests/plan-kinds.test.ts tests/repair-chat.test.ts tests/proposals.test.ts`, on made-up sentences.

## Amendment 36, 2026-12-24 (one part that cannot be planned costs no other part its answer; not yet confirmed by the founder)

**Context.** A joint's problem of several parts was refused whole when one part could not be planned: a question at length, a step whose question could not stand, or a later part that no step took. Amendment 33 let a plan stand only when what it left out asked for a result and nothing else. The founder's approved brief of 2026-12-24: "When one requested part can't be done, answer the rest and name the gap". Of 93 recorded plans, 27 stood before this amendment and 60 stand with it.

**Options.**
- *What may be left out.* (1) Any words. Rejected: what sets the problem up ("apply 40 N/mm of shear too") left out is another problem worked. (2) What comes after the first result the sentence asks for: from there on, what is set or asked is a further part, and the parts before it do not depend on it (chosen).
- *When.* (1) At once. Rejected: the second try often plans the part. (2) After the one more try, as amendment 33 does (chosen).

**Decision.** For a joint's and a repair's plan, once the model has had its one more try:
- an ask after the first result asked for is listed as not planned, and the plan stands (`asked_unplanned`, `parts`);
- an answer, a comparison or a check that cannot stand is left out and its words are listed as not planned, while another step stands (`left_out`);
- a question back may be up to 500 characters. The planner is still told 200.

Two readings no longer cost a try. A unit written with a full stop ("0.09 in.", "500 lb./in.") is that unit, for every planner. A count of one step or one adhesive need not be written as a 1, where the sentence speaks of neither in the plural and states one row at most.

A part's, a wing's and a coupon's plans are as they were: their runs cost time and are read as the whole problem's.

No instruction, tool or schema the model is shown changed.

**Evidence.** `cd api && uv run pytest tests/test_joint_planner.py tests/test_planner_kinds.py tests/test_plans_stand.py`, on made-up sentences. A question in the `joint` bank; a real-model check of it is owed.

## Amendment 37, 2026-12-24 (a question back may say after it why it is asked; not yet confirmed by the founder)

**Context.** "How long is the strap from end to end? Its length is needed to work the bond." was refused because it does not end in a question mark. The engineer read "no plan" where a fair question had been asked, and the reply to it was then read alone, without the problem.

**Decision.** For every planner, words after a question that say why it is asked are part of the question, and it stands. The numbers and the verdicts of the whole text are judged as before, and a statement with no question is still refused.

**Evidence.** `api/tests/test_joint_planner.py`, `api/tests/test_planner_attacks.py`.

## Amendment 38, 2026-12-25 (a conversation names what its answer leaves out; not yet confirmed by the founder)

**Context.** In the conversation asking is the approval, so a joint's or a repair's plan is never shown before it is worked. The words a plan could not take were kept in it and shown nowhere: of a problem with five such parts the engineer read three answers and no word on the rest. Amendments 33, 35 and 36 had put them on the plan's card, which the conversation does not show.

**Decision.** Under the answers of a joint's or a repair's conversation, "Not in this answer" lists every part of the message the plan did not take, quoted, with why. All of them are listed, a value among them, since no card showed them first. A question's answer that is not worked out yet is said to be so, and a value is said to be not used.

**Evidence.** `tests/proposals.test.ts`, `tests/browser/joint-answer.spec.ts`, `tests/browser/repair-answer.spec.ts`.

## Amendment 39, 2026-12-26 (a pulled coupon's size that no answer needs is set in plain sight; not yet confirmed by the founder)

**Context.** "25 mm wide with 150 mm between the tabs, pulled to 100 MPa: how far does it stretch?" was planned whole, approved, and then stopped to ask for a tab length. The stretch does not turn on it.

**Options.** (1) Tell the model to fill the rows. Rejected: the model decides no value. (2) The software fills the row after the approval. Rejected: a value nobody saw. (3) The software adds a step to the plan, with its reason, before the approval (chosen).

**Decision.** On a pulled coupon under no standard, a plan that runs gains a step for:

- **the tabs**, 0, where the message speaks of none of its own. A length "between the tabs" or "between the grips" is the length held end to end.
- **the length**, eight widths, where the message states none, moves no end by a length and asks for no movement or stiffness.
- **the width**, 25 mm or 1 in, where no force, no width and no hole are stated, as for a modulus.

A length that an answer hangs on is still asked for, and so is the length of tabs that the message names. These steps are the software's own and do not count towards the 24 that a plan may have.

**Evidence.** `api/tests/test_planner_derived.py`, and one coupon solved with no tabs: it stretches 0.2778 mm, and laminate theory gives 0.2790 mm.

## Amendment 40, 2026-12-26 (a pulled strip gives its test, and its value the loading type; not yet confirmed by the founder)

**Context.** "It is pulled to a mean stress of 90 MPa. Run it and tell me how far it stretches." was refused. The force was worked out of the sentence, but the loading type was not set, and a loading type of force was itself refused, since the sentence names no force. A new coupon has no test either, and the plan set none, so the sizes that follow from the test (amendment 39) were not set.

**Options.** (1) Tell the model to write the loading type first. Rejected: the check refused that row, and a rule of order is easily missed. (2) Take any stress in a sentence as a force. Rejected: a modulus is a stress too. (3) Read the type from the value's own unit (chosen).

**Decision.**

- Where a coupon has no test and the sentence says only that it is pulled, the plan's first line sets the test: open-hole tension where the plan sets a hole's diameter, else unnotched tension. A plate, any other load, or a hole with no size leaves the test unset.
- Where a coupon's loading type is blank, a value with a unit sets it: a length is a travel, and a force or a load per unit of width is a force. The value's line says so.
- A loading type that is already set is never turned by a value's unit alone. The refusal stands and says what to change.
- The loading type and the value may come in either order in one set of changes.
- A loading type the sentence does not name stands in a plan whose own value is of that type.

**Evidence.** `api/tests/test_planner_derived.py`, `api/tests/test_setup_tools.py`, and the sentence planned on a new coupon's form and solved: it stretches 0.2000 mm, the value the solved coupon of amendment 39 scales to.

## Amendment 41, 2026-12-26 (a coupon's size is made up only where every result asked for is known to have none in it; not yet confirmed by the founder)

**Context.** Amendment 39 set a length of eight widths wherever no word for a movement was found. "How much does it deform?", "what is the change in length?" and "what is its compliance?" are movements too, and each was worked on a length nobody stated, with the words "no answer depends on it". A width was set in the same way for a load to failure, which grows with the width.

**Options.** (1) More words for a movement. Rejected: a word left out gives a wrong number. (2) A list of the results that have no length in them, and a question for any other (chosen). A word left out then costs one question.

**Decision.** The clauses that ask for a result are read one by one.

- The length is set where each asks for a stress, a strain, a modulus, a strength, a load, a margin, or which ply fails, and nothing in the message speaks of a movement, a travel or buckling.
- The width is set where each asks for a stress, a strain, a modulus or a strength, and none for a load, by its name or by a unit of force.
- Neither is set where nothing is asked, or where the message writes a length that no step took.

**Evidence.** `api/tests/test_planner_derived.py`.

## Amendment 42, 2026-12-27 (a warning while an old strength, or a row the run leaves out, stands; decided by the founder)

**Context.** Two faults give a wrong load with nothing said. A material changed in words by its name or stiffness keeps the strengths given for the one before, in a bolted joint, a bonded joint and a repair's typed ply. Some rows of a coupon can be set in words and are shown on the card, and the run does not send them: a strength of one's own beside a library material, a narrow width.

**Options.** (1) Nothing until the faults are gone. Rejected: the loads can read too high meanwhile. (2) A warning on every answer. Rejected: a line that always stands is not read. (3) A warning only while what the page holds makes it true (chosen).

**Decision.** `lib/old-values.ts` reads it from what the page holds, with no model.

- After a plan's description, a strength (or a strain to failure) that was held before, whose material's name, kind or stiffness was stated anew and differs, and that the message did not state, is named above the message box with its value. It stays there through later messages until it is stated, the change is undone or the joint is stated anew.
- A message may mean two parts and the plan state one, or make one plate like another. So where one plate's (or ply's) material is stated, or a design names a choice of plates, the strengths of the others that stay from before are named too, with that answer only.
- A coupon's row set in words is compared with the values the page would send. One that is not among them is named, before the approval and after it.

The warnings leave with the faults. Several materials compared by their stiffness are worked with the strength the joint already had, and the comparison says so above it unless each row states its own. So does a joint told beside the first with a strength of its own and no stiffness: the stiffness it uses is the first one's, and is named. A value changed in a form is not covered: there the strength is in view beside it.

**Evidence.** `tests/old-values.test.ts`.

## Amendment 43, 2026-12-27 (a coupon's change that its run would not take is stopped; decided by the founder)

**Context.** A coupon's setup keeps every row of the form, and its run is sent only some of them: the coupon page leaves the rest to the software, and a library material goes without the constants of an own ply. "Set F1t to 1800 MPa and run it" on a library coupon showed 1,800 MPa on the card, and the run took the library's strength, about 39 % higher. A narrow width, a criterion or a grip was shown and dropped the same way. A whole own ply stated in words was too, since the library material stayed set beside it.

**Options.** (1) Send every row of the form. Rejected: a library material and an own constant together have no one meaning, and the rows left out are the software's to choose (ADR-0089). (2) A warning only (amendment 42). Rejected as the cure: the wrong load is still given. (3) Compare the change with what its run takes, and stop it where they differ (chosen).

**Decision.** `run_rows.not_used` compares the rows a setup holds with the values its run is sent, and is the one place that does.

- The planner is not offered a row the run leaves out. A plan with such a change is refused, whether or not it runs. One own constant beside a library material is asked about: the engineer is told it would not be used, and asked for a whole ply.
- A whole own ply (E1, E2, G12 and nu12) takes the library material's place, as a step of the plan that says so. An own strength kept from an earlier ply goes with it.
- The setup-changes routes, which outside AI tools use, refuse such a change with the same reason, and make none of the changes sent with it.
- A plan kept from before this amendment is compared at its approval, before anything is applied, and refused in the same words.
- With every test on, the run takes each row shown, so nothing is refused.

**Not covered.** The coupon page's own reading of a message, with no planner, still offers such rows. The warning of amendment 42 stands there until it is held to the same comparison. A row that was already in a setup and that no change touches is not judged here.

**Evidence.** `api/tests/test_run_rows.py` and `api/tests/test_planner.py`.

## Amendment 44, 2026-12-27 (the coupon page's own reading is held to the run too; follows the founder's decision of amendment 43)

**Context.** Amendment 43 left one door open. Where no plan is made, the coupon page reads a message itself, by a model into a card the engineer ticks or by its own patterns, and it offered and set rows its run leaves out: a strength of one's own beside a library material, an extensometer, a criterion, a hole on a coupon with no hole test.

**Decision.** `lib/run-rows.ts` makes the comparison of `run_rows.not_used` on the page.

- A message is not offered a row that no offered test's run takes.
- On the card, a row the run would not take cannot be ticked, and says why. The ticks are compared again when they are applied, since they may leave a part of an own ply. The page's patterns set no such row either. The setup check goes on naming what was left out, as it names any stated value not set (ADR-0088 amendment 12).
- A whole own ply takes the library material's place here too. On the page and in the planner alike, another whole own ply now also clears each strength of the ply before that is not given with it; the same ply said again keeps them.
- A standard said before any test is picked brings the tension test with it, as the screen's two choices do. "No standard" was held and D3039 was run.
- What a message stated and the setup did not take counts as a change not run (ADR-0099 amendment 25): "does it hold now?" gets no verdict, and an answer read from the result says in one line that it is not for it, until the row changes.

**Kept.** The coupon's warning of amendment 42 stays, on the same comparison: a conversation from before these amendments may still hold such a row.

**Not covered.** One constant of an own ply changed alone, such as E1, keeps the ply's strengths. With every test on, the offer is as before.

**Evidence.** `tests/fixtures/setup-tools/run-rows.json`, written by `api/tests/test_run_rows.py` from the API's comparison and held by `tests/run-rows.test.ts`; the page in `tests/browser/studio.spec.ts`.

## Amendment 45, 2026-12-27 (an own ply made another keeps no strength of the ply before unasked; follows the founder's decision of amendment 42)

**Context.** Amendments 43 and 44 cleared the old strengths only for a whole new ply. One constant of an own ply changed alone, such as E1, or its name, still kept the strengths given for the ply before, and the failure load rested on them.

**Decision.** A strength is a measurement of one material, so a change that makes an own ply another has to say what its strengths are.

- `ply_strengths.left` compares what a change states with what the setup held. Another E1, E2, G12, nu12 or name, or one of them left blank, is another ply; a constant that was blank completes the ply it is given to.
- The planner asks once, naming the old values. "The same" states each of them again on the plan; "not known" leaves them blank and the plan says that no failure load is given; where new ones are stated, those not given are left blank. Any other answer is asked again.
- An answer is read only from the text sent after that question (`records.questions_answered`), never from the sentence itself, and code carries it out: the model does not read "the same" or "not known".
- The question is asked at once, with no second call to the model, but where the sentence speaks of a strength, which the model may have missed.
- Another ply named in words no step takes, beside a change a step makes, is asked about too, since the run would answer for the ply before.
- An approval and the setup-changes routes cannot ask. They refuse such a change until the strengths are said with it: new, the same, or blank.
- The coupon page's own reading asks the same question in the same words (`lib/ply-strengths.ts`), and carries the answer out the same way.
- A message that gives a solved own ply another constant is a change, also when it asks something ("With E1 at 60 GPa, is it strong enough?"): `givesOtherPly` in `lib/chat-route.ts` sends it to the planner or the page's reading, never to the answer from the result shown.
- What the page says by itself while the question waits, such as a check of the setup that comes back late, goes above it. It used to land below, and the next "not known" was then no answer and the change was lost.
- A result solved with no strengths, asked for its failure load, says that it cannot tell, why, and which strengths give one (`noFailureLine`). It said to run the analysis again, which would have changed nothing.
- A plan that runs a setup whose test, one isotropic material or dog-bone the workspace does not run yet comes back with a question (`run_rows.another_case`). Its run would have pulled a plain strip of plies and answered for that. A plan kept from before stops at its check. Only a project kept from before such a test was hidden, or written by a program, holds one; the page already says so beside its Run analysis.

**Rejected.** Dropping the strengths and answering at once: on a bolted joint the load told then rose, since what had failed first was no longer checked.

**Shared later.** The forms of the answers are those of a bolted joint's new material (ADR-0236 amendment 8). Once both are on the main branch they are to be read in one place.

**Evidence.** `api/tests/test_ply_strengths.py`: ten made-up wordings, each asked, each kept or left blank as answered. `api/tests/test_planner.py` for the routes. `tests/ply-strengths.test.ts` and `tests/browser/studio.spec.ts` for the page: on the first run nine of the ten wordings were asked about, the tenth was answered from the old ply, and after `givesOtherPly` all ten are. `api/tests/test_run_rows.py` for a setup of another kind. `tests/browser/strengths-live.spec.ts`, run on a machine with the solvers, for the page with the real API, our engine and CalculiX: three wordings answered "not known" are solved, give the modulus of plain laminate theory and no failure load, and one answered "the same" gives one.

## Amendment 46, 2026-12-27 (a number a plan takes from the message keeps the unit written with it; not yet confirmed by the founder)

**Context.** A plan copies each number and its unit from the message, and the server checks the copy. The check knew a short list of units. One not in it, such as kN/cm, ft, kgf or MN/m, read as no unit, so a plan that left it off, cut it short or changed it was taken: "2 kN/cm" given as 2 was worked as 2 N/mm. "30 kgf/mm" and "3 t/cm" stopped the joints' check with an error.

**Options.** (1) More units in each planner's list. Rejected: each list misses the next unit, and a plan that drops it passes in silence. (2) The server converts the message's number itself. Rejected: it would have to choose which number is which value, and that is the plan's work. (3) One check for the planners, which reads a unit from its parts and refuses a copy that is not equal to what is written (chosen).

**Decision.** `api/src/anisotropy_api/units_kept.py` holds the check. The planners of a coupon, a bonded joint, a bolted joint, a flush scarf and a wing call it on each number they take.

- A unit is a product of a few names, each with what it measures and its size by definition. "N/mm²", "MPa" and "N per square mm" are one unit, and "kN a cm" is a load per width.
- A unit left off, cut short or changed is refused with the number and the unit as written. The plan is made once more. If units are still all that is wrong, the engineer is asked for the value (`plan_with`). A plate's, a repair's or a drafted plan refused in the same words is asked for in the same way.
- Nothing is converted or guessed. A number written with no unit, and a value the plan worked out, are as before. "t", "k" and "ton" equal only themselves.
- "in" is read by what stands before it. After "/", "per", "an" and "every" it is an inch. After "each" it is one only where the phrase ends or goes on to a width or a length. After a number it is one unless it begins words such as "in the middle" or "in tension".
- A line's end or a tab ends a number. Past it, a unit counts only where it stands there alone, as in a table's cell. A unit in a heading ("Glue thickness (mm): 0.15"), or at the head of a table's column, belongs to its number.
- A single letter that is itself given a value is a name and no unit: the G of "0.15" and then "G (MPa): 1100".
- A name with a unit and a value after it is the head of that value and never the unit of the number before it. This holds in each way a list is commonly written: the unit in brackets, after a slash ("G / MPa: 1100"), after a comma, after "in", in a cell of its own, in a table's head row or in a row of units below it, with bars, tabs, commas or semicolons between cells. Where such a head could also be a unit ("N/mm: 250", "te/m: 3"), a mark between the two, the form of the list or a value that stands alone tells which it is.
- A fraction or a multiplier between a number and its unit is part of the number ("6 hundredths of an inch", "1 1/2 in", "6½ kN/cm"). The number alone is refused. A unit not known here but written as one ("6 te/m", "6 metric tonnes"), and any unknown word right after a load, is asked for.
- A range's first number may leave its unit to the range's end.
- On a wing, a count of plies takes no unit ("2 mm of plies" is asked for). A bare number is a percentage of the half span only where the end, a stop or a word the sentence goes on with follows it and no name stands before it. So "1/2 of the span", "2 thirds", "3 bays", "rib 3", "station 30", "2 chords" and "20 degrees" are asked for. They were taken as that number of percent. So is a share of the full span or of the chord.

**Limits.** A word the check does not know after a length or a stress reads as no unit, unless it has a unit's form. A load per ply or per bolt is read as the joint's. "1 m 20" on a wing is 1 m. Values written one after another with only a space between them, and no colon or stop, may be asked for. "2 kN each in", with nothing after it, reads as per inch. The page's own readers in `lib/` are not covered.

**Evidence.** `api/tests/test_units_kept.py` (the check alone) and `api/tests/test_units_in_plans.py` (through the five planners).

## Amendment 47, 2026-12-27 (a load keeps the coupon's test, and what the setup holds and its run leaves out is said before the run; follows the founder's decision of amendment 43)

**Context.** Amendments 43 and 44 stop a value that its run would not take when it is said. Two ways were left. On an open-hole coupon the page's own patterns read "tensile load 12 kN" or "change the tension to 12 kN" as the unnotched tension test, so the hole left the run under "Ready to run". And a row that was already held, by a test changed later or in a project from before, was left out with no word.

**Options.** (1) Clear the hole, the supports or the tabs when the test changes. Left out: an engineer who tries the other test and comes back would have to give them again. (2) Chosen: keep them, and say before the run that it leaves them out.

**Decision.**
- Beside a hole, a message changes the test to unnotched tension only by "unnotched", "no hole", D3039, a plain, ordinary or standard tension test, a change to a tension test, or a coupon stated anew (a coupon or a strip, a layup, or a length and a width). On a bending coupon a tensile stress, strain or face is not a test asked for; a tensile load still is.
- No list holds every wording, so the answer always says which way it was read: "Test kept: open-hole tension, 6 mm hole", or "The 6 mm hole is now left out of the run", each with the words that turn it round.
- A run is started at once only as the setup stands. "Run a plain tension test" on an open-hole coupon ran the hole and dropped the test named without a word, on a page with no planner. A change named with a run is now read into the setup and said, and the run waits to be asked for. The words that say the setup back ("with the current setup", "under this load") are known, and any other ("wet", "with the grips free", "a fatigue test") gets the setup checked and "Not read: “run it wet”". What is asked of the answer, after "and see" or "and show", changes no setup. After "I want" it is read which of the two is wanted: "I want the largest stress" is of the answer, "I want it without the hole" and "I want a plain tension test" are of the setup, and the run waits. Where the planner reads, a test kept counts beside a run as a change named, so its card comes first.
- `heldNotRun` (`lib/run-rows.ts`) lists the hole, the supports, the tabs and the constants of an own ply that the setup holds and its run does not send, each with its value and why. The setup check shows them above Run analysis, and the page's status names them. A blank form's defaults and tabs of zero length are not listed.
- What a run is sent does not change, apart from the test kept.

**Limits.** The planner needed no change: it refuses a hole on a coupon whose test takes none, and sets the open-hole test where the sentence allows it. The rows the full form alone shows are not listed.

**Evidence.** `tests/keeps-the-hole.test.ts`: loads and sizes that keep the hole, messages that name the plain test, and what is said of each. `tests/run-rows.test.ts`: every row left out, on three tests. `tests/browser/studio.spec.ts`: "tensile load 12 kN" sends the hole; "use ASTM D3039" says it is left out.

## Amendment 48, 2026-12-28 (the longest message is read at once, whatever it holds; decided by the founder)

**Context.** Amendment 4 lets a message be 6,000 characters. Reading it took a time that grew far faster than its length. On the bonded joint page 1,500 characters of plain numbers held a server process for 21 seconds, and 1,000 spaces in one place for 6. The page's own patterns were worse: beside a few words, the time of one of them doubled with every number of a row, so a row of about 25 loads could stop the browser's tab. Nobody meant to write such a message, but a pasted table is one.

**Cause.** Two kinds. A pattern whose neighbouring parts can take the same characters tries every way to share them out. A search made again from the start of the message for each number in it takes a time that grows with the square of the length, or its cube.

**Options.** (1) Cut the time a reading may take. Left out: the engineer would get no answer. (2) A shorter limit on a message. Left out: amendment 4's reason stands. (3) Chosen: shorten the gaps as the message arrives, make each search once or near its number, and time every reader in the tests.

**Decision.**
- A gap of more than 40 characters is shortened as the message arrives, before our code and the model read it: a run of spaces to 40, and more than two empty lines to two. Line breaks, tabs between columns and every word, number and sign stay. A row of more than 60 digits, which is no number anyone means, is cut to 60. The page (`lib/message-text.ts`) and the server (`message_text.py`) do the same, and one fixture holds both to it, so the page and the server read the same text.
- A reader that asks what stands before or after a number looks at the text near it (240 characters, or 1,200 for a list), and a search that several numbers need is made once. The helpers are in `message_text.py`.
- A pattern has one way to take each character. The page's patterns for a row of numbers, plies or angles, and for joined words, were rewritten so.
- A test times every reader on the longest message. On the server (`api/tests/test_long_messages.py`) each checker that is given the engineer's words is called again, in a call that one of its own tests makes, with 17 long texts; a new checker that is not in its list fails the test. For the page (`tests/long-messages.test.ts`) every pattern that the readers' own tests search a text with is tried on 18 long texts, and so is every function of `lib/` that takes one text. One answer asks its readers many times, so whole answers of the coupon, plate, wing and repair pages are timed too, with such a text in the question, before it, and three of them before it.
- The level a long text names (`askedLevel`) is kept for the last few texts, as one answer asks for it again and again.

**What reads differently.** Only texts no engineer is expected to write: a number of more than 60 digits; a list of more than 60 numbers, or more than 40 to 150 different ones, on the scarf page; more than five numbers in a row on the page where words, fractions and signs are mixed among them (a row of one kind, "10/20/30/40/50/60 kN", is read up to 40 numbers); a run of more than 12 words such as "the both all"; and words that belong together but stand more than 240 characters apart.

**Limits.** The tests allow a reader 3 seconds of the processor, on the server and for the page, as a test machine may be slower; about 1 second was the most measured. The time of the model's own answer is not covered.

**Evidence.** The API's whole test suite was run before and after with every reading kept: 28,580 readings of about 13,000 messages, none different. The scarf's were compared again on the main that changed it the same day: 6,863, none different. For the page, 376,455 results of 316 functions, none different. The new tests found four slow readers that the search by hand had missed. The separate review found that a row of six loads or more was no longer told back beside an answer; it is again, and `tests/long-messages.test.ts` holds rows of 6 to 12. `api/tests/test_message_text.py` holds the helpers to the plain searches they stand for, on random texts.
