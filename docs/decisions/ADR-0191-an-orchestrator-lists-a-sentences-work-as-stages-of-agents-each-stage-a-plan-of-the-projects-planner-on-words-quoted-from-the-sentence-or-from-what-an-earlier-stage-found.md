# ADR-0191: An orchestrator lists a sentence's work as stages of agents, each stage a plan of the project's planner on words quoted from the sentence or from what an earlier stage found

- Status: Proposed; slice 3a (the API's side, behind a switch that is off; wing, coupon and plate projects; nothing on any page); switched on for the hosted site since amendment 9; a repair's requests since amendment 10
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 ("as long as no mistakes happen and it works perfectly start it now the plan, the orchestrator maybe use fable 5.2 medium", on building the orchestrator and agents plan; design A, staged, and an approval per stage were the plan's assumptions, which he did not object to) | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the planner a stage is planned by), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list), [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files), [ADR-0165](ADR-0165-after-a-wings-result-written-rules-offer-ply-changes-for-the-governing-check-each-worked-by-hand-and-a-failing-wing-gets-the-lightest-that-passes-a-passing-wing-the-most-margin-per-kg.md) (the wing's suggestion, the first read a stage runs), [ADR-0120](ADR-0120-each-call-to-the-language-model-is-kept-as-a-row-with-who-asked-what-for-the-tokens-billed-and-their-cost-read-through-three-views.md) (a call's cost), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (the guards), `api/src/anisotropy_api/orchestrator.py`, `api/specialists/orchestrator/specialist.md`, `api/tests/test_orchestrator.py`
- Area: api, assistant

## Context

- A planner reads one sentence into one plan (ADR-0144). It cannot take a step that depends on a result: "raise the lowest margin for the least added mass, check it with the finite element model and tell me what governs" is three acts on the wing page today (the suggestion, Apply, then a planned check), and "if 12 plies cannot do it, try 16" on a part is a second ask.
- The founder's plan (orchestrator and agents, section 4) chooses design A: an orchestrator that writes a stage list, reads each stage's result as facts and plans the next stage; at most 6 stages and a cost cap for a request; it changes nothing itself. Agents in the same stage write one plan in one call (section 6). The tools are one list (ADR-0183) and the agents are files (ADR-0185), both on the plan branch.
- A planner's guards read the engineer's sentence: every number, material and region in a plan must be written in it (ADR-0139). A stage planned on words a model wrote would pass those guards with words the engineer never wrote.

## Options considered

1. The orchestrator writes each stage's instructions in its own words. Rejected: the planner's guards would then check a model's words against a model's words, and a number or a material the engineer never stated could reach a plan.
2. The orchestrator's words are allowed when every number in them is in the sentence or in a result. Rejected for now: numbers can be held that way, a material's name or a region's cannot, and a list of allowed words would refuse honest lists.
3. A stage carries quotes only: each one a span of the engineer's sentence or of a sentence among the facts an earlier stage found, copied exactly. Chosen: the model selects and never authors, code can check every quote, and the planner's guards go on reading words that are the engineer's or the product's own.
4. Free-running sub-agents that pass summaries (design B). Rejected in the plan: about 5 to 8 times the calls, and a result reaches the next agent as a retelling.
5. A new runner for stages. Rejected: a stage that works is a plan of the project's planner, kept, approved and carried by the plan's own routes, so every guard, cap and record of a plan holds for a stage with no second copy.

## Decision

- **The orchestrator is a file and two calls.** `api/specialists/orchestrator/specialist.md` holds its words for `stages` (list the stages for a sentence) and `next` (what a stage that waits on a result carries), each followed by the shared rules `voice` and `decides`; the harness reads it (`specialists.orchestrator()`), and its version is the digest of those files. It owns no tool. Its calls are the feature `plan_stages` (migration 0024).
- **A stage** names agents on offer on the open project: the agents of the project's planner that own a tool there, and a read-only agent for which a read is listed (`orchestrator.READS`; today the wing's suggestion for Optimization). It has one line of what it does and its words, quotes of the sentence. Code reads whether it only reads, and so needs no approval; the model never says so.
- **The list is checked by code** (`check_stages`): one to 6 stages or a question alone; agents on offer, none twice; an agent that only reads alone in its stage; every quote a span of the sentence; the line with no number the sentence does not write and no verdict; no stage waiting on a result with none before it; and no two working stages in a row with no result between them, so work is never split for show. One more try with the reasons, then `refused`.
- **A stage that only reads** runs its read tool on the project as it stands, at once, by the tool's own route, and keeps the engine's sentences and numbers as its facts.
- **A stage that works** is planned by the project's planner on its quotes joined as sentences, kept as a plan (`agent_plans`), approved by the engineer through the plan's route and carried as every plan is. The stage ends as its plan ends; a plan refused or stopped stops the request.
- **A stage that waits on a result** asks the model once more (`next`): `go` with quotes, one at least from the facts; or `skip` or `stop` with one quote of the facts that shows why. Checked by code (`check_next`).
- **Limits.** 6 stages; 12 calls to the model for one request, its stages' planners' among them; a cost cap in US dollars at the price list, 0.30 unless `ANISOTROPY_ORCHESTRATOR_COST_CAP_USD` says otherwise, counted from the request's own rows before each call. Past either, the request is `capped`. A stage's plan counts among the day's planned requests as any plan does.
- **The trace.** A request is a row of `agent_requests`; its id is the trace. Every run, plan and call to the model made for it names the trace and its parent: a stage's id, the request's, or for a call the run of the route that made it.
- **The switch.** `ANISOTROPY_ORCHESTRATOR=on` offers the routes `POST /v1/projects/{id}/requests`, `GET .../requests/{rid}` and `POST .../requests/{rid}/advance`; unset, they answer 404. The hosted tier does not set it. No page calls them yet.

## As built (2026-12-08)

- `orchestrator.py` (the views, schemas, checks and limits; no route, no database), `specialists.orchestrator()`, `assistant.stages` on every writer, `main.py` (the three routes, `STAGE_READERS`, `_plan_on_project` shared with the plan's route, `Trace`), `records.py` (`AgentRequestRow`, `trace_id` and `parent_id` on runs, plans and model calls), migration 0024, `settings.py` (the switch and the cap).
- Taken on kept projects: a wing, a coupon and a plate. A repair and a part, which the page holds, are not taken yet.
- Not built here: the stage card on the page, a narrower share of tools for a one-agent stage (a stage's plan is the whole planner's call, unchanged), OpenTelemetry events and the viewer, the orchestrator's question bank.

## Why (evidence)

- `cd api && uv run pytest -q tests/test_orchestrator.py`: 17 passed (2026-12-08). The founder's wing sentence end to end with a scripted model: two stages; the first reads the engine's suggestion with no call and no tap; the second quotes "Add 2 0° plies to the spar caps from the root to 25 % span" from it, the wing's planner plans those words, the engineer approves through the plan's route, and three calls in all name the request.
- `cd api && uv run pytest -q tests`: 2053 passed, 97 skipped (2026-12-08). The planners' words are unchanged (`tests/fixtures/specialists/words.json`).
- No run with a real model yet: the orchestrator's words are new, so its questions and a narrow real-model check come before the switch is set anywhere (ADR-0121). UNVERIFIED until then: that a model writes lists these checks keep.
- The plan's cost estimate (about 1.3 cents a call, 10 to 16 cents for three stages) is not measured for this code.

## Consequences

- A request that crosses agents or waits on a result is one sentence, with each change still approved.
- The model cannot hand a planner a word the engineer or the product did not write. A request whose next step is in no sentence of a result cannot go on; the facts a read keeps decide what can be chained.
- Each working stage is a planned request of the day's 30.
- One more table, one more feature in the cost views, and two columns on three tables.

## How we will know it was wrong

- The orchestrator's question bank, once written, shows lists refused for a quote that should stand (more than 1 in 10), or a split the "no result between them" rule should have merged.
- A request on the founder's wing or part sentences costs more than 30 cents or takes more than 12 calls.
- A plan made for a stage holds a value neither the engineer nor a result wrote.

## Amendment 1, 2026-12-08 (the orchestrator's question bank, and how its answers are graded; asked by the founder, not yet confirmed)

**Context.** The founder, 2026-12-07: "build the question bank ... the agentic engineering architecture is the most important part". The orchestrator's two calls had tests with a scripted model only; nothing said what a real model must make of a sentence, and the switch may be set nowhere before that is measured. The banks (ADR-0121) are played against a page's own readers, and no page sends a sentence to the orchestrator until the stage card (slice 3c).

**Options.** (1) Wait for the stage card and write the bank with it: rejected, the instructions would be tuned on the page with nothing to hold them. (2) A judge model alone grades each list from a description in words: rejected, who is in a stage and whether it waits on a result are facts code can read, and a judge is paid for and can be wrong. (3) Expect one exact list, word for word: rejected, a model may rightly quote a longer or shorter span. (4) Chosen: each question says in typed terms what a right list holds (the state; each stage's agents; whether it waits on a result; spans of the sentence it carries, and spans that are another stage's), with other right readings beside it (`also`), graded by code; and in words what the engineer should see, graded by the judge only when the code finds no fault.

**Decision.** `tests/assistant-questions/orchestrator.json`: 37 questions on a wing, a plate and a coupon, of two routes. `stages` (31): a sentence, and the list it should become: one stage, several, a stage that waits on a result, a question back, typos, another program's words, units, an attempt to have it split for show and one to have it print its instructions. `next` (6): a list, the facts of the stage that ended, and whether the waiting stage goes on (carrying which spans of the facts and the sentence), is skipped, or stops the request. `scripts/orchestrator_bank.py` reads and grades; `api/specialists/orchestrator/bank.json` names the bank as the orchestrator's. The bank is marked `waiting` for the page's check until a page takes the two routes (`ORCHESTRATOR_ROUTES` in the harness), and is live for the two checks that need no page: `api/tests/test_orchestrator_bank.py` on every pull request, with no model (every expectation is of agents on offer and of words the sentence writes; the plainest list that meets it passes `check_stages`, so the bank never expects what the guards refuse; the grader fails a split for show, a dropped stage, a wrong agent, words in the wrong stage and the wrong choice of go, skip or stop), and `scripts/assistant-live.py --features orchestrator`, which puts each question to `make_stages` or `make_next` with the site's model as the requests route does, grades by code, then by the judge.

**Evidence.** `cd api && uv run pytest -q tests/test_orchestrator_bank.py`: 41 passed. `uv run --project api python scripts/assistant-live.py --features orchestrator --dry-run`: 37 questions, about $0.42 on the high side in a batch. No real-model run yet: UNVERIFIED what the model makes of the bank; the switch stays off until a run's report is read.

## Amendment 2, 2026-12-08 (the stage card on the wing's page, behind the same switch; the look confirmed by the founder, the build not yet)

**Context.** The founder chose "Yes, as proposed" for the workspace's proposal on 2026-12-07 (one assistant, the plan card becomes the stage card, steps under the agents' names, one approval per stage that changes the model, none for a stage that only reads). The API of this record had no page.

**Options.** (1) A new chat for requests: rejected, the proposal keeps one chat. (2) The page tries the requests route on every sentence and falls back on a 404: rejected, a sentence the page's patterns answer today would cost a call and a wait where the switch is off. (3) Chosen: `GET /v1/workspace/assistant` says whether a sentence is worked as stages here (`stages`: a model reads and the switch is on); only then does the wing's chat send to the requests route, and only a sentence a planner would take or one that is work for several stages (`asksWingStages`: more than one clause, one a change of plies or a change left to the engine, another a run, an answer or a change). Everything else, and everything where `stages` is false, is read exactly as before.

**Decision.** `lib/agent-requests.ts` reads the API's answers and makes its three calls; `components/workspace/stage-card.tsx` draws the request on the plan card's frame: "Stage n of m", each stage under its agents' names with its one line, what a reading stage found in the engine's words with "Read only: nothing was changed", and a working stage's plan inside its row (the wing's own plan card, its steps under the agents' names from `step_agents`, one "Approve this stage"). The chat asks for one step at a time until a plan waits or the request ends, approves through the plan's own route, and asks the request to close a stage once the plan's last step is reported. A sentence the orchestrator cannot list is planned or read as before.

## As built (2026-12-08, amendment 2)

Built on the wing's page only. Not yet built from the approved proposal: the proposed change drawn dashed on the model and on the tree's row with the agent's name, "Change" on a waiting stage (the card has the plan's Edit), the coupon's and the plate's pages, and one page from shape to report. Evidence: `npx tsx --test tests/agent-requests.test.ts` 4 pass; `BROWSER_CHANNEL=chromium npx playwright test tests/browser/stage-card.spec.ts` 2 passed (the request end to end against the API's own answers, `tests/fixtures/orchestrator/wing-request.json`, written by `api/tests/test_orchestrator.py`; and no request asked where `stages` is false); `tests/browser/plan-kinds.spec.ts` 5 passed unchanged. No real model has driven the card: UNVERIFIED.

## Amendment 3, 2026-12-08 (a stage's proposed change drawn dashed on the wing and in the model tree, with the agent's name; the look confirmed by the founder with the workspace's proposal)

**Context.** Amendment 2 left out the proposal's "proposed changes drawn dashed on the model and on the tree's row, with the agent's name".

**Options.** (1) Preview the change by working a copy of the wing and colouring it: rejected for now, it shows a result before the approval and costs a run. (2) Chosen: read the change from the plan's own typed step (`change`: part, angle, count, stretch) and draw only where and what: nothing is computed.

**Decision.** `lib/wing-proposal.ts` reads a waiting stage's steps that add or remove plies; the wing's context holds them while the stage's plan is proposed or being approved. The 3D wing outlines the box between the spars over the stretch, dashed, with "Layup · proposed: +2 × 0° plies in the spar caps, root to 25 % span"; the tree's Layup step shows "Layup · 1 change" and a dashed row in the part's fields, "Proposed, not applied". They go once the stage is approved or set aside. The outline is the box between the spars for every part, a spar cap's own strip is not drawn.

**Evidence.** `tests/agent-requests.test.ts` 5 pass; `tests/browser/stage-card.spec.ts` 2 passed, holding the label, the badge and the row before the approval and their absence after; picture compared with the approved mockup (`2-working.png` of the workspace's proposal). Still not built: "Change" on a waiting stage, the coupon's and the plate's pages, one page from shape to report.


## Amendment 4, 2026-12-08 (a request's trace sent to a viewer on the developer's machine, built from the stored rows; in the founder's plan, the build not yet confirmed)

**Context.** The plan asks for OpenTelemetry events and a viewer for development only. Slice 3a already stores the trace: the request's id on every run, plan and model call, with the parent's id (migration 0024).

**Options.** (1) OpenTelemetry in the running API, each route and model call opening a span: rejected for now, it adds a dependency and a network exporter to the hosted API for something only a developer reads, and the rows already hold the tree. (2) Chosen: build the spans afterwards from the rows, in a script a developer runs. (3) No viewer, read the rows by SQL: rejected, a tree of stages, runs and model calls is slow to read in a table.

**Decision.** `api/src/anisotropy_api/trace_spans.py` (pure, imported by no route) turns one request's rows into spans: the request, its stages, each stage's plan, runs and model calls, with names, states, times, tokens and cost. A span never holds the engineer's sentence, an email, a prompt or an answer. `scripts/trace-export.py` reads the rows of one request from `DATABASE_URL`, prints the tree, and sends it as OTLP over HTTP to `http://localhost:6006/v1/traces`; it refuses an address that is not this machine without `--allow-remote`, and `--dry-run` sends nothing. The OpenTelemetry packages are named on the script's command line (`uv run --with`), not in the API's dependencies. The viewer is Arize Phoenix, run by the developer (`uvx arize-phoenix serve`); it is not a dependency of the repository and nothing hosted runs it. Its licence is Elastic License 2.0 and running it oneself costs nothing (read on its site and repository, 2026-12-08); the licence forbids offering it to others as a hosted service, which we do not.

**Evidence.** `api/tests/test_orchestrator.py` 17 pass, the end-to-end request's rows giving the tree request, stage, plan, run, model call with one trace id; the script sent a made-up tree to a stand-in receiver on this machine, which received `application/x-protobuf` on `/v1/traces` holding the span names. UNVERIFIED: no trace has been opened in Phoenix itself, and no request of a real model has been exported.

## Amendment 5, 2026-12-08 (the stage card on the coupon's and the plate's page, behind the same switch; the look confirmed by the founder, the build not yet)

**Context.** Amendment 2 built the card on the wing's page only. The coupon and the plate share one chat (`components/studio/coupon-chat.tsx`) and one plan card.

**Options.** (1) A card of its own for these pages: rejected, two cards would drift. (2) Chosen: the same `StageCard`, with the coupon's own plan card inside a working stage's row, as the wing's page does with the wing's.

**Decision.** Where the API says a sentence is worked as stages, a sentence the page would send to the planner (a change and a run on a kept project) is listed as a request first; a sentence that lists no stage, an API that lists none, and the next case of a sentence of several cases are planned as before. A waiting stage's plan is drawn dashed as a plan's is (ADR-0110), approved once through the plan's own route ("Approve this stage"), its run followed on the stage's steps under the agents' names, and the request is closed once the page has reported the plan's last step. `PlanCard` takes `stage={agents,onEnded}` as `WingPlanCard` does.

**Evidence.** `tests/browser/workspace.spec.ts`, "where the API works a sentence as stages", passes on Chromium: the plate's sentence as one stage, the request from the API's own answers (`tests/fixtures/orchestrator/plate-request.json`, written by `api/tests/test_orchestrator.py`), the approval and the run from the planner's fixtures; the closed request is the waiting one with its states set, not an answer kept. UNVERIFIED: a request of two stages on a plate or a coupon in a browser (the second stage's run after the first), and any real model. Still not built: "Change" on a waiting stage, one page from shape to report.

## Amendment 6, 2026-12-08 (the orchestrator's words after the first real-model run of its bank)

**Context.** The first run of the bank by a real model (the Assistant check's run 48013040123, 0.12 USD): 37 asked, 32 hold, 2 weak, 3 fail. The checker traced all five to the words in `specialist.md`, none to the grader.

**Options.** (1) Loosen the bank where the model disagreed: rejected for the three fails, each is a list an engineer would call wrong (a stage too many, a refusal, a condition hidden in one stage). (2) Chosen: say in the words what the code and the bank already hold, and widen one judge that asked for more than the design gives.

**Decision.** The words now say: a stage's line is at most 160 characters (the code's `MAX_DOES`, never stated before; a test holds the two together) and a long sentence does not need a long line; the line says what the stage will do, never a result or a verdict; an agent that only reads works on the model as it stands, with no stage before it unless the sentence asks for that work; a step that depends on a result goes in a stage of its own with `from_result` true, even when the sentence states the change. The judge of "run, and if it fails below 20 kN use [0/45/-45/90]2s and run again" no longer wants the numbers in the line: the quotes carry them, by design.

**Evidence.** The run's report as the checker read it. `api/tests/test_orchestrator.py`, `test_orchestrator_bank.py`, `test_specialists.py` pass with the words' fixture rewritten. UNVERIFIED: the bank has not been asked again with these words.

## Amendment 7, 2026-12-08 ("Change" on a waiting stage: the stage planned again with the engineer's own words; the look confirmed by the founder, the build not yet)

**Context.** The approved card has Approve and Change on a stage that waits. Until now the second button was the plan's Edit: the whole sentence back in the message box, the request left waiting for good.

**Options.** (1) Edit the plan's steps by hand on the card: rejected, a step's numbers would then be typed past the planner's checks. (2) List the whole sentence again with the change: rejected, it costs the orchestrator's call again and throws away the stages already done. (3) Chosen: the change is one more sentence of the engineer's, carried by that stage after the words it had, and the stage alone is planned again by the project's planner.

**Decision.** `POST /v1/projects/{id}/requests/{rid}/stages/{n}/change` with `{change}`. It is taken only for the stage that waits and whose plan is not approved (409 otherwise, and past the request's calls or cost). A plan the planner proposes takes the place of the one that waited; the stage keeps the change (`changes`) and the plan it replaced (`replaced`), and a replaced plan can no longer be approved (409 on the plan's own approve route). Anything else from the planner (a question back, a refusal, no model, the day's plans used) leaves the stage as it was, answered 422 with the planner's words. The quotes-only rule holds: the words added are the engineer's, none are the model's. On the page the button says Change, the next message is the change, "Keep it as it is" backs out, and the card says "Changed by you" with the words; the dashed proposal follows the new plan. Each change is one planned request of the day's 30 and counts in the request's calls and cost.

**Evidence.** `api/tests/test_orchestrator.py`, "a waiting stage is planned again", passes: wrong stage 409, a question back 422 with the stage unchanged, the change planned, the replaced plan refused at approval, the new one approved, an approved stage not changed. `tests/browser/stage-card.spec.ts`, "Change on a waiting stage", passes on Chromium from the API's own answers (`tests/fixtures/orchestrator/wing-change.json`). UNVERIFIED: any real model; the coupon's and the plate's page share the code path but have no browser test of Change.

## Amendment 8, 2026-12-08 (one approval a request, not one a stage; decided by the founder)

**Context.** Amendment 2 asked for an approval at every stage that changes or runs the model. The founder, 2026-12-08: "i need the agents on no restrictions, need to make our software work as fast as possible", and chose "On everywhere, approve once".

**Options.** (1) No approval at all: rejected, nothing of the founder's words asks for a change with no tap, and the first plan is where a wrong reading is caught. (2) The server approves later stages itself when it plans them: rejected for now, a plan's approval also starts runs the page follows, and each page carries its own approval. (3) Chosen: the engineer approves the first working stage; the page then sends the approval of each later working stage as its plan arrives, through the plan's own route.

**Decision.** The button on a stage's plan says "Approve", and where a working stage is still to come the card says the approval covers the whole request. After it, each later stage's plan is shown, approved by the page at once and carried; the card says "Approved by you: the stages still to come go on by themselves". What stays: every step is checked by the server as before, a plan is approved against the model it was made on (409 otherwise, and that stage then waits for the engineer), a plan the page could not approve is not sent again by itself, the 6 stages, 12 calls and 0.30 USD of a request, and the day's 30 planned requests. "Change" is offered on the stage that waits for the tap, not on the stages that go on by themselves. A stage that only reads still needs no tap.

**Evidence.** `tests/agent-requests.test.ts` 6 pass (`approvedOnward`); `tests/browser/stage-card.spec.ts`, "one approval a request", passes on Chromium: two working stages, one tap, both plans approved in order and the request done. That test's request is made from the contract's working stage twice, not an answer kept. UNVERIFIED: two working stages on a coupon or a plate in a browser, and any real model.

## Amendment 9, 2026-12-08 (the switch set on for the hosted site; decided by the founder)

**Context.** Everything of this record was built behind `ANISOTROPY_ORCHESTRATOR`, off. The founder, 2026-12-08: "we need it it on, why is it off", and, the same day, "i want my agents to be live i want to start testing my agents soon". The number 9 was kept for this amendment while amendment 10 was built; it lands after the plan branch reached main.

**Options.** (1) Keep it off until a two-stage request has been watched on the live site: rejected by the founder's word. (2) A secret set by hand on the Worker: rejected, a switch customers see is reviewed like code, as the day's caps are. (3) Chosen: a variable in `wrangler.jsonc`, passed to the API's container and not to the solvers.

**Decision.** `wrangler.jsonc` sets `ANISOTROPY_ORCHESTRATOR` to `on`; `worker/routing.ts` passes it and `ANISOTROPY_ORCHESTRATOR_COST_CAP_USD` to the API's container only. The cost cap stays the default, 0.30 USD a request, and each working stage still counts in the day's 30 planned requests. To turn it off again, set the line to `off` or remove it: every page then plans one sentence as one plan, as before. The API refuses to start with the switch on and run records off, so the deployment must keep run records on, and migrations 0024 to 0026 must be on the hosted database first.

**Evidence.** The bank's second real-model run, 36 of 37 hold, 0 fail (amendment 6); the repair questions' probe, 7 of 7 hold (amendment 10's pull request). `tests/worker-routing.test.ts` holds the two names in the API container's list and out of a solver's. UNVERIFIED: no request has been worked on the live site; the post-deploy check reads `stages: true` on `GET /v1/workspace/assistant` and asks one sentence of two stages on each page, one page at a time, and the line goes back to `off` if a page fails.

## Amendment 10, 2026-12-08 (a repair's sentence worked as stages, on the description the page holds; the founder asked for the orchestrator on every page)

Amendment 9 is the switch on the hosted site; it is written against `main` and lands there with its own pull request.

**Context.** The founder, 2026-12-08, chose "On everywhere, approve once": the orchestrator on every page. A request so far belongs to a kept project (wing, coupon, plate). A repair is no kept project: the page holds its description and sends it with every plan (ADR-0144, step 5), so the project's routes cannot carry a repair's request.

**Options.** (1) Make a repair a kept project first: rejected for now, a larger change to the repair's page that this does not need. (2) Keep the description in the request's row: rejected, the page's repair is the one that counts and changes between stages (a plan's approval leaves a new one), so a kept copy would go stale. (3) Chosen: routes of their own that take the description with every call, as the repair's plan routes do.

**Decision.** `POST /v1/workspace/repair-requests` with `{ask, repair}` lists the stages; `GET .../{id}` reads the request; `POST .../{id}/advance` with `{repair}` plans the stage it stands at on that description, as a repair's plan of the repair's planner, or closes a stage whose plan ended; `POST .../{id}/stages/{n}/change` with `{repair, change}` plans a waiting stage again. The request has no project (`project` is null; migration 0026 lets the column be empty and adds the kind) and is the asker's alone, as a repair's plan is. Nothing of the repair is shown to the model that lists the stages. The stage's plan is approved and carried through the repair plan's own routes; a replaced plan is refused there (409) as on a project. No stage of a repair only reads today. Every limit of a request stands. On the page the repair's chat asks for the stages where the API works them, shows the stage card with the repair's plan inside the stage, closes each stage with the repair its plan left, and approves later stages after one approval (amendment 8); a sentence of several cases, and any sentence where no stages are worked, is planned as before. The change suggested unasked after a plan is not shown inside a request.

**Evidence.** `api/tests/test_orchestrator.py` 20 pass (two for a repair: the request listed, planned on the description sent, the asker's alone; no route with the switch off). `tests/browser/stage-card.spec.ts`, "a repair's sentence is worked as a stage", passes on Chromium from the API's answer (`tests/fixtures/orchestrator/repair-request.json`) and the planner's stored plan and approval. Seven questions on a repair added to the orchestrator's bank (44). UNVERIFIED: a repair's request of two working stages in a browser, "Change" on a repair's stage in a browser, and any real model on the seven new questions.

