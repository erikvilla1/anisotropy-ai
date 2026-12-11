# ADR-0220: Each call to the language model marks its instructions for the provider's prompt cache, and the answer check names a request without the mark

- Status: Proposed
- Date: 2026-12-11
- Decided by: Founder, 2026-12-10 ("yes build it as well", on the plan for prompt caching: one mark in the product's call, the answer store unchanged, a line in the cost report) | Drafted by: Claude Code
- Related: [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md) (the writer and its one call), [ADR-0120](ADR-0120-each-call-to-the-language-model-is-kept-as-a-row-with-who-asked-what-for-the-tokens-billed-and-their-cost-read-through-three-views.md) (each call's tokens and cost, cache tokens among them), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the answer check and its store), `api/src/anisotropy_api/assistant.py`, `scripts/assistant_live_common.py`, `api/src/anisotropy_api/cost_report.py`
- Area: api, assistant, process

## Context

- Every call the product makes to the language model goes through one function, `ClaudeAssistant._ask`: the instructions (an agent's file or a reader's constant), a schema when the answer is JSON (structured outputs), then one message with the view or the engineer's words. The instructions and the schema of a reader are the same in every request; the message differs each time.
- The provider keeps a marked start of a request for five minutes, counted afresh from each reading, and reads it back for a later request that starts with the same bytes ([prompt caching](https://platform.claude.com/docs/en/build-with-claude/prompt-caching)). On the product's model a kept start is written at 1.25 times the input price and read at 0.05 times; a start under 512 tokens is not kept and nothing is said. A request renders tools, then instructions, then messages. With a schema the model "automatically receives an additional system prompt explaining the expected output format", and "changing the `output_config.format` parameter invalidates any prompt cache for that conversation thread" ([structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), read 2026-12-11): what was kept for a reader's instructions with one schema is not read by a request with another.
- Until now the product sent its instructions as plain text with no mark, so every call paid the full price for them.
- The answer check (ADR-0121, check 2) already marks the instructions of each request it sends (`for_sending`), and names each kept answer by a hash of the exact request (`key_of`), so a request answered once is not paid for again. A mark added by the product would change every name: every bank would be asked again.
- `model_calls` (ADR-0120) already keeps each call's tokens read from and written to the cache, and prices them.
- Measured on 2026-12-11 on main 39fde28, by a dry run that sends nothing (the first request of every question of the live banks through the API's readers, the orchestrator and the report agent; tokens estimated from characters): 513 requests; the instructions are about 24 % of what is sent and the schema about 12 %; 110 distinct pairs of instructions and schema; 434 requests share their pair with another; 6 have a pair under 512 tokens.

## Options considered

How the product uses the provider's cache:

1. No mark, as before: nothing to build, and every call pays in full for instructions the provider was sent minutes earlier.
2. The request's own top-level mark (automatic caching): the provider places it on the last block, the message. That block differs in every request, so each request would write an entry no other reads, at a quarter more for the whole prompt. Rejected.
3. One mark on the instructions: the provider keeps what comes up to the mark, one entry for each schema the instructions are sent with, and the message stays after the mark. Chosen.
4. A second mark inside the message, after the part of a view that stays the same through a project (the part's map, its setup): more is kept, but each reader's view would have to put what stays first and the sentence last, which changes what the model is shown and needs the real-model check. Not now.
5. Kept for an hour, not five minutes: written at twice the input price, it pays only where requests of the same reader come 5 to 60 minutes apart. No measurement of those gaps yet. Not now; the cost report will show it.
6. No mark on short instructions or on a reader whose schema is built for each question: saves a quarter of a small write when nobody follows, and loses the reading when the same engineer asks a second question of the same result. One rule for every call is simpler and the cost is under a tenth of a cent a call. Rejected.
7. A store of our own that answers a repeated request without the model (a database or Redis): an engineer's sentence on their own model seldom repeats word for word, and an answer kept from an earlier state of the model would be wrong. Rejected for the product; the answer check has such a store, where the same request does repeat.

How the answer check names a marked request:

1. The exact request, as before: every bank is asked again once (513 first requests and their judges), far over the daily limit on the check's spend.
2. The request without its marks, a single block of instructions named as its text: the names stay as they were. Chosen.
3. Unmarking in the stand-in client only (`StoredModel`): the judge, the MCP client and the site check name requests with the same function and would name a marked one differently. Rejected.

## Decision

- `ClaudeAssistant._ask` sends its instructions as one block of text marked for the provider's prompt cache (`ClaudeAssistant.marked`). The words are unchanged and nothing else in the request changes: the model, the effort, the schema, the message and the fallback on a decline are as before.
- `key_of` names a request by its content without any mark for the cache, and names instructions sent as one block of text as that text. Any change to the model, the instructions, the schema, the tools or the words still gives a new name.
- `for_sending` sends a request the product has marked as it is, and marks a request that states its instructions as text (the judge's, the MCP client's), as before.
- The cost report gains a table, the prompt cache by source: the tokens sent, those read from the cache, those written to it, and the share read.

## As built (2026-12-11)

- `api/src/anisotropy_api/assistant.py`: `CACHE_MARK`, `ClaudeAssistant.marked`, used by `_ask`.
- `scripts/assistant_live_common.py`: `unmarked`, `key_of`, the words of `for_sending`.
- `api/src/anisotropy_api/cost_report.py`: `cache_share` and the table; `api/README.md` says how to read it.
- Tests: `api/tests/conftest.py` `instructions(request)` reads a request's instructions and fails when they are not the one marked block, used by every test that reads them; `test_assistant.py` (the block, one mark, the message after it); `test_assistant_live_batch.py` (a request's name with and without a mark, pinned to the name it had before; what the check sends); `test_model_costs.py` (the table).
- No migration, no setting, no new service. Nothing a person sees changes.

## Why (evidence)

- The store's names do not change. On 2026-12-11 the dry run above was made on main 39fde28 and on this change: 513 requests each, the same 513 names, every request of this change carrying the marked block with the same text, everything else in each request equal, and `for_sending` giving the same bytes for both. Nothing was sent to a model.
- `cd api && TEST_DATABASE_URL=... uv run pytest -q tests ../engine/tests`: the result is in the pull request.
- The provider's documentation, linked in the Context and read on 2026-12-11, for the prices ("1.25 times the base input tokens price" to write for five minutes, "0.05x the base input price" to read on the product's model), the five minutes ("refreshed for no additional cost each time the cached content is used"), the 512 tokens ("processed without caching, and no error is returned" below them) and the order of a request ("`tools`, `system`, then `messages`"). Its own price list in `model_costs.PRICES` has the same factors (5 and 0.20 dollars per million tokens beside 4).
- The answer check has sent the same marked block through the same API since at least 2026-12-07 (`for_sending`), without the fallback on a decline.
- No evidence yet of what the product saves: no call of the product has been sent with the mark. UNVERIFIED until the first requests on the live site show tokens read from the cache in `model_calls`.

## Consequences

- A call within five minutes of another by the same reader, with the same schema, reads its instructions at a twentieth of the price. A call nobody follows pays a quarter more for them: about 0.3 cents for the longest instructions. How many of a schema's tokens are read back with them is not measured.
- A reader's instructions and schema must stay byte for byte the same between requests to be read back: a date, a random id or an unsorted list written into either would end it without an error. The message is where what differs goes.
- Tests read a request's instructions through `instructions(request)`; a comparison with `request["system"]` as text no longer holds.
- The answer check's spend does not change: it marked its requests already.

## How we will know it was wrong

- The report's `live` row shows 0 % read in a month whose requests came within five minutes of each other: the mark is not working, or something in the instructions changes with every request.
- A feature's cost per call rises after this change (the `look` flag of `model_costs_by_feature`): its calls come too far apart for the cache and pay the quarter more each time; drop the mark for it or keep it for an hour.
- An answer check asks again a bank whose pull request changed nothing the model is shown: the store's names moved.
