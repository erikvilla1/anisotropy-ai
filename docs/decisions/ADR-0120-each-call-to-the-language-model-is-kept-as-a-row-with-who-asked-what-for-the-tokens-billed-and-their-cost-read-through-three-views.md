# ADR-0120: Each call to the language model is kept as a row with who asked, what for, the tokens billed and their cost, read through three views

- Status: Proposed; a read-only login and a report each month since amendment 1; the report written to Notion since amendment 2; the guards' weekly counts, `assistant_guards_by_feature`, readable by the cost reader, by [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md); how long each call and each request took, read through two views, since amendment 4
- Date: 2026-11-19
- Decided by: Founder, 2026-11-19 ("so essentially the table will have what we are getting billed for then, so we will have a history of the billing and can physically see the acutal cost on what is running in our software using the api key"; then "ok let's do it, this sounds goo dfo rus to monitor costs over tiem as well and what users are using up the costs, create the table make it opimale and easy to udnerstand for someone to read and see who it is what is is etc", choosing to record who asked as well as what for. The columns, the views, the 30% flag, pricing at the time of the call and the report command are the drafter's) | Drafted by: Claude Code
- Related: `api/src/anisotropy_api/model_costs.py`, `api/src/anisotropy_api/assistant.py` (`ClaudeAssistant._ask`), `api/src/anisotropy_api/main.py` (`_deliver`, `_record_calls`), `api/src/anisotropy_api/records.py` (`ModelCallRow`, `record_model_calls`), `api/alembic/versions/0013_model_calls.py`, `api/src/anisotropy_api/cost_report.py`, `api/tests/test_model_costs.py`, [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md) (the assistant and its one provider interface), [ADR-0026](ADR-0026-run-record-contents-and-startup-policy.md) (the run records), [ADR-0104](ADR-0104-behind-the-sign-in-a-run-a-job-its-files-and-a-coupon-are-their-owners-alone-a-stranger-is-answered-as-if-there-were-none-and-the-local-api-narrows-nothing.md) (records by signed-in email)
- Area: api, assistant, hosting

## Context

- Every call the assistant makes goes through `ClaudeAssistant._ask` (ADR-0052): the hosted site names `claude-opus-5-5`, effort `low`, and a cap of 1,000 to 8,000 output tokens per call. Its response carries a `usage` block: input tokens, output tokens, prompt cache reads and writes, `output_tokens_details.thinking_tokens` (the part of the output that was hidden thinking) and, when a refusal was followed by a fallback model, `iterations` with one entry per attempt (`anthropic` 1.17.0, `types/beta/beta_usage.py`). `_ask` read the text and dropped the rest.
- The model's thinking is billed as output tokens whatever is shown of it; the API returns a summary or nothing. The run records (ADR-0026) name the model that wrote an answer, not what it cost.
- On 2026-11-19 the founder read a paper on auditing hidden reasoning tokens (arXiv 2508.00912) and asked how auditing would look in our workflow. It was put to him that the counts are the provider's own and cannot prove the hidden count true, but that a history per call shows what we are billed, by whom and for what, and when that changes. He chose to build it, with who asked.
- Prices per million tokens, from https://platform.claude.com/docs/en/about-claude/pricing.md read on 2026-11-19: Claude Opus 5.5 4 USD input, 5 and 8 for cache writes kept 5 minutes and 1 hour, 0.20 cache read, 20 output; the other current models in `model_costs.PRICES`. Claude Haiku 5.5 pays more above 100,000 prompt tokens; US-only inference is 1.1 times every price; fast mode is priced apart.
- With a fallback, the top-level `usage` covers only the attempt that answered; `iterations` is the per-attempt record, each at its own model's rates. A refusal before any output is billed in some categories only (https://platform.claude.com/docs/en/build-with-claude/refusals-and-fallback, "How refusals are billed").

## Options considered

1. **Read the provider's usage page and nothing more.** Rejected: it splits by key, model and day, never by person, feature or run.
2. **A log line per call.** Rejected: the container's log is not kept or summed, and a person's month cannot be asked of it.
3. **Columns on `runs`.** Rejected: a run is the receipt of a request and is never edited (ADR-0026), and the clearing of trial runs (ADR-0026 amendment 2, proposed) would take the cost history with it.
4. **Pull the provider's usage and cost API on a schedule.** Rejected for now: it needs an admin key and still knows nothing of our people or features. It stays the way to automate the monthly match.
5. **One row per call in a table of its own, read through views.** Chosen.

Within it:

- **Price at the time of the call, with the date of the list** (chosen), over pricing at read time: a later change of price does not rewrite last month. A model not on the list is left unpriced and counted, so the list is brought up to date.
- **Every token the API reports is priced** (chosen), over modelling which refusals are billed: the cost can only be above the bill, by a refusal's input tokens, and the monthly match shows it.
- **A row that cannot be written is named in the log and the answer still goes back** (chosen), over withholding it as a run is withheld: the call was made and paid for, and the provider's usage page holds it.

## Decision

- **Measured where it is made.** `_ask` times the call and turns the response's `usage` into a `ModelCall` (`model_costs.measure`): the feature, the model that answered, the effort, the input and output tokens (every attempt summed), the thinking tokens, the cache reads and writes, the length of the answer received, how it ended, the seconds, and the cost at the list of `PRICES_AS_OF`. A call is measured whatever became of its answer (kept, set aside by a guard, refused, cut short); one that never answered (no network, a rate limit) has nothing to bill and leaves none.
- **Written with who asked.** Each route that asks the assistant passes its calls to `_deliver`, which writes them after the run with the signed-in email Cloudflare Access verified (empty for none), the client (`studio`, `browser`, `assistant` for the MCP server ...) and the run's id, however the request ends. No route returns them: what a call cost is ours to read.
- **The table** `model_calls` (migration 0013): `called_at`, `user_email`, `actor`, `feature`, `model`, `effort`, `input_tokens`, `output_tokens`, `thinking_tokens`, `cache_read_tokens`, `cache_write_tokens`, `answer_characters`, `stop_reason`, `seconds`, `cost_usd`, `prices_as_of`, `run_id`, `attempts`, each with a comment in the database. The features are a fixed list: `explain_setup`, `explain_result`, `explain_laminate`, `propose_changes`, `read_question`, `answer_question`, `choose_tools`. Rows are only added; a cleared run empties the link and keeps the row. The downgrade refuses over a row.
- **Three views, in UTC as the provider's usage and invoices are.** `model_costs_by_person`: each month and person, the calls, what they were for, the tokens and the cost. `model_costs_by_feature`: each week and feature, the share of the output that was hidden thinking and the cost per call, beside the average of the four weeks with calls before, and `flag` says "look" when either is more than 30% above. `model_costs_by_day`: each day and model, the counts and cost to set beside the provider's usage page.
- **The report.** `uv run --project api python -m anisotropy_api.cost_report [--month YYYY-MM] [--weeks N]` prints the three for a month from the database the migrations use, and says how many weeks are flagged. Once a month its total by model is set beside the provider's usage page for the key.
- **Not recorded:** the Abaqus round trip's `choose_tools`, a command on the engineer's own machine with no database; a local API with recording off.

## As built (2026-11-19)

- `api/src/anisotropy_api/model_costs.py` (`FEATURES`, `PRICES`, `measure`, `price`), `api/src/anisotropy_api/cost_report.py`, `api/alembic/versions/0013_model_calls.py`; `Draft` and `Reading` carry `call`; `main._billed` collects a writer's call in the five routes that ask the assistant (explain, laminate, proposals, result questions, result answers).
- `api/README.md`, "What the model costs", says how to read the table.

## Why (evidence)

- `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_model_costs.py`: 14 passed on 2026-11-19 against PostgreSQL 16 in a cloud container. They price a call by hand-worked numbers (3,000 input and 900 output tokens of Claude Opus 5.5 are 0.030000 USD), cache writes by how long they are kept, a refusal followed by a fallback at each model's prices, Haiku's long prompts, US-only inference, fast mode and an unlisted model left unpriced; check that every writer carries its call when its answer is kept, set aside, refused or cut short; write a call through `/v1/laminates/solve` behind Access with the email, the client and the run; add up the views over five weeks and flag a 0.05 USD call against 0.03 USD weeks; and leave a call with its link empty when its run is cleared.
- How the hosted site's counts compare with the provider's usage page: no evidence yet. The first rows come with the deploy that runs migration 0013.

## Consequences

- The cost of the model can be read per person, per feature and per day, from the same database as the runs, and a run's cost found from its id.
- The price list is ours to keep: when a price changes or another model is named, `PRICES` and `PRICES_AS_OF` change in a pull request. The report counts unpriced calls until then.
- A new feature of the assistant is a migration (the table's check), as a new actor is.
- The rows hold the signed-in email as the runs do (ADR-0104). No route serves them; they are read in the database or by the report.
- It depends on the `usage` block of the `anthropic` SDK 1.x; an upgrade to 2.x is checked against `test_model_costs.py`.

## How we will know it was wrong

- A month's total by model differs from the provider's usage page for the key by more than 5%: either the key is used somewhere we do not record, or the pricing here is wrong.
- A week is flagged and no change of model, effort or prompt explains it: that is what this was built to show, and it is taken up with the provider.
- Nobody reads the views or the report in three months: the table is then a cost without a use.

## Amendment 1, 2026-11-20 (a read-only login and a report each month; confirmed by the founder)

**Context.** On 2026-11-19 the founder asked for "a live agent that tells me or send me report on a weekly basis or monthly basis, then creates a summary tel me any flags, suggestions". The rows are in the hosted database (Neon), whose owner's address is a deploy secret. The repository is public, so its Actions logs and artifacts can be read by anyone. The project's cloud environment reaches the web only through an HTTPS proxy (a plain PostgreSQL connection is refused there), and on 2026-11-20 its network policy refused `*.neon.tech`.

**Options.**
- A scheduled GitHub workflow running `cost_report`: rejected. The report names people by email, and a public repository's logs and artifacts are public.
- A scheduled task on the founder's PC, like the weekly coupon check: rejected. The PC must be on, and the report would not reach the project.
- A scheduled session of Claude in the project's cloud environment with the owner's address: rejected. The report only reads, and a leaked owner address could delete the runs.
- A scheduled session with a login that can read the three views and nothing else: chosen.
- Weekly and monthly, or monthly only: the founder chose monthly ("for right now let's leave it at monthly", 2026-11-19).

**Decision.** `scripts/create-cost-reader.py`, run once by the founder with the owner's address, creates the role `cost_reader` in SQL. A role made in Neon's console would join `neon_superuser` and could read and write every table. The role gets a random password, SELECT on `model_costs_by_person`, `model_costs_by_feature` and `model_costs_by_day` alone, and read-only sessions. The script prints the reader's address once. The founder puts it in the cloud environment as `COST_READER_DATABASE_URL`, never in a chat or the repository. A second run gives a new password and the old one stops working. On the 1st of each month a scheduled session reads the last month through Neon's HTTP query endpoint, with the address in the `Neon-Connection-String` header. It posts a short report in the project: the total and the month before, who used most and for what, every flagged week with what changed that week in `git log`, calls of an unpriced model, and suggestions. The network policy must allow `*.neon.tech`.

**Evidence.** `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_cost_reader.py` gave 3 passed on 2026-11-20 against PostgreSQL 16 in a cloud container. The tests check that the reader reads the three views and is refused `model_calls`, `runs`, `jobs` and `projects`, that it cannot create, delete or refresh, and that a second run replaces the password. Neon's HTTP endpoint from the cloud environment: no evidence yet (UNVERIFIED until the first report runs).

## Amendment 2, 2026-11-20 (the report is written to Notion; confirmed by the founder)

**Context.** Amendment 1 had the monthly report posted in the project. On 2026-11-19 the founder asked for it in the company's Notion workspace instead ("how about you send to notion workspace instead or what other type of platform to check this feature calling"). The company already keeps its expenses there.

**Options.**
- Keep it in the project: rejected by the founder's ask. A month's report scrolls away with the conversation.
- A Discord channel: rejected for now. It is good for a ping but keeps no table of months.
- A live dashboard page: the founder wants one "sometime in the future", not now.
- A Notion database with one row per month: chosen ("for right now i think notion is fine", 2026-11-19).

**Decision.** The database "Model cost reports" sits under the Expenses page of the company's Notion workspace. Each month gets one row with the period, total, change against the month before, calls, top user, top feature, flagged weeks and a status ("Normal", "Look" or "Test run"). The row's page holds the report that amendment 1 describes. The scheduled session still posts one line with the link in the project. Everyone in that workspace can read the rows, emails included. Emails still never go into the repository or a GitHub log. The network policy allows the exact Neon host of the address, not `*.neon.tech`: the environment settings take exact host names.

**Evidence.** Test run on 2026-11-20 at 04:01 UTC, from the scheduled session in the cloud environment. Neon's HTTP query endpoint answered for the login `cost_reader` with read-only sessions on. It read the three views, which had no rows yet: the table went live with the deploy at 01:21 UTC and no call had been made since. It was refused `model_calls` ("permission denied for table model_calls"). The row "November 2026 (test, to date)" was written to the Notion database. Amendment 1's UNVERIFIED line is settled by this run. A report with real rows: no evidence yet (the first is due 2026-12-01).

## Amendment 3, 2026-12-09 (the answer checks' calls are rows of `model_calls` too; confirmed by the founder)

**Context.** The real-model Assistant check ([ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md)) spends the founder's second API key, and the table held none of it, so the monthly report could not set the checks beside what people's requests cost. A review of 145 runs found about 6 USD a day in early December. On 2026-12-09 the founder cut the checks' spend ("ok yes lets decrease it of course") and asked for their runs in the cost tables ("ok yes the runs should fit write it into the necessary tables").

**Options.**
- A second table for the checks: rejected. The report and the views would each read two tables, and a total would be a sum the reader makes.
- A new `actor` only, no new column: rejected. `actor` says which client asked; whether a call was for a person or for a check is a question the views answer by day and model, and a column of its own keeps it one word to filter.
- A `source` column and three features of the checks' own: chosen.

**Decision.** Migration 0029 adds `source` to `model_calls` (`live`, the default for every row until now, or `check`), with a check constraint, and three features: `check_reader` (a reader's answer to a bank's question), `check_judge` (the small judge's verdict) and `check_mcp` (a turn of the MCP client). `model_costs_by_day` gains `source` as its last column, so a day and model split by it; `model_costs_by_person` and `model_costs_by_feature` are unchanged (a check's calls have no email, the actor `check` and features of their own). `cost_report` prints a "By source" table. `scripts/assistant-live.py` keeps every billed call's usage in `spend.json`, the MCP client's included; the workflow's step "What the run cost" runs `scripts/record-check-spend.py`, which prices each call at the list (a batch's at half) and writes the rows. The database address is the workflow's secret `CHECK_COST_DATABASE_URL`; without it nothing is written and the run says so, and a database that cannot be reached is a warning, never a failed check. The rows hold no question and no answer: model, tokens, cost and time. The secret should be a login that can only insert into `model_calls` (the owner of the database creates it once), since the repository is public and the check runs on its branches. The `cost_reader` login reads the same views as before, so it needs no new grant.

**Evidence.** `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_model_costs.py tests/test_planner.py tests/test_cost_reader.py` gave 72 passed on 2026-12-09 against PostgreSQL 16: the migration up and down (down refuses over a check's row), a check's rows split by source in the days view and the report, a `source` outside the two refused, and the script's prices (a batch's call at half, a model not on the list unpriced). Not yet exercised: a real run writing to the hosted database, which needs the secret.

## Amendment 4, 2026-12-11 (how long each call and each request took, read through two views; confirmed by the founder)

**Context.** On 2026-12-11 at 08:53 UTC the founder watched a practice attempt on the live site, a flat cantilever panel, take about three and a half minutes and stop before a solve ("holy shit 3 minutes is fucking slow how to make this faster"). Every call already keeps its `seconds`, and inside a request worked as stages its request and stage (`trace_id`, `parent_id`, [ADR-0191](ADR-0191-an-orchestrator-lists-a-request-as-stages-and-each-specialist-plans-its-own-stage.md)). The cost views sum dollars and tokens and drop the times; the trace reader (`agent_traces`, `scripts/create-trace-reader.py`) is a function whose login lives only on the founder's computer. So nobody could say from the records which calls took the three minutes, and the work to make the agents faster had nothing to measure against. The founder approved the plan that starts by measuring ("ok lets start making this fast i like your plan", 2026-12-11).

**Options.**
- Read the times through `agent_traces`: rejected. Its login is not in the cloud environment, and it returns whole traces, more than a timing needs.
- Grant the cost reader the `model_calls` table: rejected. The table holds who asked; amendment 1 kept the reader to views.
- Two views of times, with no email and none of the engineer's words, readable by the cost reader, and a report command: chosen.

**Decision.** Migration 0035 makes `model_call_times` (one row per call: when it started and answered, source, client, feature, model, effort, seconds, tokens, output tokens per second, how it ended, attempts, and the request and stage it was made for) and `agent_request_times` (one row per request worked as stages: kind, state, each stage's agents and state, whether it asked back, when it began and last moved, its seconds overall and before its stages were listed, its calls and the model's seconds, its plans, those asking back and those approved, the engineer's seconds before approving, and its calls in order with when each started). The migration grants both to `cost_reader` where that role exists, and `scripts/create-cost-reader.py` grants them on a new key. `uv run --project api python -m anisotropy_api.speed_report [--days N] [--requests N] [--request ID]` prints each feature's median and slowest tenth of seconds, output tokens per call and per second and the share read from the prompt cache, then the last requests, or one request's calls in order.

**Evidence.** `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_speed_report.py tests/test_cost_reader.py tests/test_model_costs.py tests/test_assistant_guards.py` gave 40 passed on 2026-12-11 against PostgreSQL 16 in a cloud container: a request's seconds overall, before its stages, the model's and the engineer's, its calls in order, no email or words in either view, the report's median and 90th percentile, the migration down to 0034 and up again over kept rows, and the cost reader reading both views. Live numbers: no evidence yet (they follow the deploy).
