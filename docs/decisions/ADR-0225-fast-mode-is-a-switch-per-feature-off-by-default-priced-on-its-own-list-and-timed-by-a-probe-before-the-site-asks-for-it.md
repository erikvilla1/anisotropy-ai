# ADR-0225: Fast mode is a switch per feature, off by default, priced on its own list, and timed by a probe before the site asks for it

- Status: Proposed; on the hosted site for the stage list and the planners' plans, with one request's cap at 0.60 USD, since amendment 1 (the founder's choice, 2026-12-11); off on the hosted site, which asks Claude Opus 5.6, since amendment 2 (the founder's choice, 2026-12-22); on again for the same calls, asked of Claude Opus 5.5, since amendment 3 (the founder's choice, 2026-12-23); the probe runs only when a model changes, since amendment 4
- Date: 2026-12-11
- Decided by: Founder, 2026-12-11 ("ok lets start making this fast i like your plan", on the plan to make the agents answer faster; then "Try it, then ask me" on the card "Try fast mode on the agents' planning calls?": build the switch off, time the practice problems both ways for under $1, and bring the numbers before anything goes live. The setting's shape, the price list, the fallback on a rate limit and the probe are the drafter's) | Drafted by: Claude Code
- Related: `api/src/anisotropy_api/assistant.py` (`ClaudeAssistant._ask`, `fast`), `api/src/anisotropy_api/model_costs.py` (`FAST_PRICES`, `price`, `measure`), `api/src/anisotropy_api/settings.py` (`FAST_FEATURES_VARIABLE`, `fast_features`), `scripts/speed-probe.py`, `.github/workflows/speed-probe.yml`, `scripts/record-check-spend.py`, [ADR-0120](ADR-0120-each-call-to-the-language-model-is-kept-as-a-row-with-who-asked-what-for-the-tokens-billed-and-their-cost-read-through-three-views.md) (each call's cost), [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) (the orchestrator, its cost cap), [ADR-0220](ADR-0220-each-call-to-the-language-model-marks-its-instructions-for-the-providers-prompt-cache-and-the-answer-check-names-a-request-without-the-mark.md) (the prompt cache)
- Area: api, assistant, hosting

## Context

- On 2026-12-11 the founder watched a practice attempt on the live site take about three and a half minutes and stop before a solve. The time is the model's calls one after another: the orchestrator lists the stages (`plan_stages`, up to 2,000 tokens back), then each stage is planned (`plan_steps`, up to 4,000), with one more call of each when the checks refuse an answer. The week of 2026-12-07 averaged about 1,060 output tokens per `plan_steps` call and 510 per `plan_stages` call on the hosted site (the cost views, ADR-0120).
- Fast mode asks the same model to write its output up to 2.5 times faster, set per request (`speed: "fast"`, no beta flag), for Claude Opus 5.5 and Claude Fable 5.2 among others. Claude Opus 5.5 costs $8 and $40 per million tokens in and out in fast mode, twice the standard $4 and $20, with the prompt cache's multipliers on top (https://platform.claude.com/docs/en/about-claude/pricing, read 2026-12-11). It has a rate limit of its own; falling back from fast to standard speed misses the prompt cache. It does not change the first token's time, only how fast the rest is written.
- `model_costs.measure` left a fast call unpriced, so its cost would not count toward a request's cap (ADR-0191, $0.30 a request).
- The founder cut the API spend on 2026-12-07 and keeps answer checks to $2 a day. Nobody had timed our own requests at each speed.

## Options considered

1. Ask for fast mode on every call: rejected. It doubles the price of calls whose wait matters little (an explanation after a solve), before anyone has timed the gain.
2. Turn it on for the planning calls now: rejected by the founder's choice ("Try it, then ask me").
3. A switch per feature, off by default, fast calls priced on their own list, and a probe that times our own requests at both speeds for the founder to decide on: chosen.
4. A smaller model for the planning calls: not this record. It changes what answers, so it needs the question banks before and after; this one changes only how fast the same model writes.

## Decision

- `ANISOTROPY_FAST_FEATURES` names the features, by their names in `model_costs.FEATURES`, separated by commas, whose calls ask for fast mode; unset or blank, none. A name that is not a feature, or a model the fast list does not price, stops the start. The hosted tier does not set it until the founder decides.
- `ClaudeAssistant` sends `speed: "fast"` on those features' calls, asked once with no SDK retries; past fast mode's rate limit the same request is asked at once at standard speed. Every other call is unchanged, and no call's words, schema or model change.
- `model_costs.FAST_PRICES` prices a call the API reports answered in fast mode (`usage.speed`), dated `FAST_PRICES_AS_OF`; a model not on it stays unpriced. So a fast call counts toward a request's cost cap at what it costs. `scripts/record-check-spend.py` prices a check's fast calls the same way.
- `scripts/speed-probe.py` builds the orchestrator's and the part planner's first requests for a sentence exactly as the API builds them, sends each a few times at each speed, alternating which goes first, and reports seconds, output tokens per second and cost; the workflow "Speed probe" runs it by hand with the answer-check key, at most $1 a run, and keeps what it cost in `model_calls` (source `check`).

## Why (evidence)

- `cd api && uv run pytest -q tests/test_assistant.py tests/test_settings.py tests/test_model_costs.py tests/test_cost_reader.py tests/test_speed_probe.py` passed on 2026-12-11: only the named features' calls send `speed: "fast"`; a fast rate limit is asked again at standard speed, with no SDK retry first; a fast Opus 5.5 call is priced at twice the standard ($0.060 for 3,000 tokens in and 900 out); a fast call of a model with no fast price stays unpriced; the setting refuses a wrong name and a model with no fast price; the probe builds the API's own two requests and sends nothing on a dry run.
- How much faster our own requests are: no evidence yet. The probe's first run gives it, before the founder decides.

## Consequences

- Turning it on is one variable in `wrangler.jsonc`, and off again the same way; the founder decides from the probe's numbers.
- With it on, those calls cost twice as much; the request's cost cap then stops a request sooner, which the founder weighs with the numbers.
- A fast call that falls back to standard speed pays for its prompt again (a cache miss).

## How we will know it was wrong

- The probe shows fast mode takes more than 70 % of the standard time on our planning requests: then it is not worth twice the price, and the switch stays off.
- With it on, the timing view (`model_call_times`, ADR-0120 amendment 4) shows the planning calls' median seconds no lower than the week before, or fast calls answered at standard speed more than one time in ten.

## Amendment 1, 2026-12-11 (the hosted site asks for fast mode on the stage list and the planners' plans, and a request may cost 0.60 USD; confirmed by the founder)

**Context.** The probe ran on 2026-12-11 (run 48769529223, $0.58): the part planner's plan on the made-up flat panel took a median 12.2 s at standard speed and 4.4 s in fast mode (36 % of the time; about 122 and 337 output tokens a second), and the stage list 3.1 s and 1.7 s (54 %); each costs twice as much. The timing views (ADR-0120 amendment 4) then showed that the practice attempt of 2026-12-11 spent 127 s of its 3.5 minutes in 12 calls to the model, 9 of them plans of 11 to 18 s each. In fast mode a request of a stage list and three plans costs about 0.41 to 0.55 USD, past the orchestrator's cap of 0.30 USD (ADR-0191), which stops a request at its cap.

**Options.**
- Keep fast mode off: rejected by the founder. Each plan stays at 11 to 18 s.
- Turn it on and keep the cap at 0.30 USD: rejected. A request of three stages would be stopped by its cap before it ends.
- Turn it on for `plan_stages` and `plan_steps` and set the hosted cap to 0.60 USD: chosen. The planning calls of the site cost about 3 USD a week at standard speed (the week of 2026-12-07), so about 6 USD in fast mode.

**Decision.** The founder chose "Turn it on, raise cap to $0.60" on the card "Turn fast mode on for the agents' planning calls on the live site?" (2026-12-11, 1:44 PM PT). `wrangler.jsonc` sets `ANISOTROPY_FAST_FEATURES` to `plan_stages,plan_steps` and `ANISOTROPY_ORCHESTRATOR_COST_CAP_USD` to `0.60`, and the Worker hands `ANISOTROPY_FAST_FEATURES` to the API's container and never to a solver's (`worker/routing.ts`); the API's own default cap stays 0.30 USD. The hosted model must be one with a fast price (`claude-opus-5-5`): the API refuses to start otherwise, so a start refused after this deploy means the line comes out. Fast mode falls back to standard speed when it is busy, as decided above.

**Evidence.** `npx tsx --test tests/worker-routing.test.ts`: 8 passed (2026-12-11), one new: the switch reaches the API's container and never a solver's, and the site sets it with the 0.60 cap. The probe's numbers above are from its job log. Whether the live planning calls get faster is read from `model_call_times` after the deploy: no evidence yet.

## Amendment 2, 2026-12-22 (fast mode comes off the hosted site with Claude Opus 5.6; confirmed by the founder)

**Context.** The site moves to Claude Opus 5.6 (ADR-0121 amendment 19). The Claude API, which we call, offers fast mode on Claude Opus 5.5 and Claude Fable 5.2 and not on Claude Opus 5.6, where asking for it is an error (the provider's fast mode page, read 2026-12-22). The API refuses to start when `ANISOTROPY_FAST_FEATURES` stands with a model that has no fast price, so the two lines have to change together.

**Options.** (1) Everything on Claude Opus 5.6 at standard speed (chosen). (2) The planning calls stay on Claude Opus 5.5 in fast mode and the others move: it keeps the shorter wait, and leaves the calls where reasoning matters most on the older model, at twice the price. It would need a model per feature. Rejected by the founder.

**Decision.** The founder chose "Yes, everything on Opus 5.6" on the card "Move the planning calls to Opus 5.6, though it has no fast mode?" (2026-12-22). `wrangler.jsonc` sets no `ANISOTROPY_FAST_FEATURES`. `ANISOTROPY_ORCHESTRATOR_COST_CAP_USD` stays `0.60`. The switch, its prices and the probe stay, so fast mode comes back by one line when the provider offers it on the site's model and `FAST_PRICES` has its price.

**Evidence.** The planning calls' price per token halves, from $8 and $40 to $4 and $20 per million in and out. On Claude Opus 5.5 the probe of 2026-12-11 (amendment 1) timed a plan at a median 12.2 s at standard speed against 4.4 s in fast mode, and the stage list at 3.1 s against 1.7 s. Claude Opus 5.6's own times on our requests: no evidence yet; `model_call_times` shows them after the deploy.

## Amendment 3, 2026-12-23 (the planning calls ask Claude Opus 5.5 in fast mode, and a feature may have a model of its own; confirmed by the founder)

**Context.** Amendment 2 moved every call to Claude Opus 5.6 before its times on our requests were known. `model_call_times`, read 2026-12-23 01:00 UTC, has them for the hosted site:

| Plans (`plan_steps`) | Claude Opus 5.6, standard, since 2026-12-22 03:55 UTC | Claude Opus 5.5, fast, 2026-12-15 to the switch |
| --- | --- | --- |
| Calls | 19 | 190 |
| Median, longest | 16.2 s, 29.5 s | 5.4 s, 12.3 s |
| Median tokens written | 2,215 | 1,569 |
| Whole planning of a request, median | 63.0 s (4 requests, 2 to 4 plans each) | 7.0 s (78 requests, 57 of them one plan) |

The four requests are few, and at least one was a hard test plate, so the last row says little about an everyday request. The comparison of ADR-0121 amendment 19 found Claude Opus 5.6 no worse at planning, and did not show it better.

**Options.** (1) The planning calls (`plan_stages`, `plan_steps`) ask Claude Opus 5.5 in fast mode and every other call stays on Claude Opus 5.6 (chosen). (2) Everything stays on Claude Opus 5.6. (3) Claude Opus 5.6 in fast mode: the provider offers it through Google Cloud and not on the Claude API we call (its fast mode page, read 2026-12-23), so it needs another account and another client.

**Decision.** The founder chose "Planning back to 5.5 fast" on the card "Move planning back to Opus 5.5 in fast mode, now we have real times?" (2026-12-23). The shape is the drafter's:

- `ANISOTROPY_FEATURE_MODELS` holds `feature=model` pairs. A call of a feature named there asks that model; every other asks `ANISOTROPY_ASSISTANT_MODEL`. The API refuses to start on a name that is not a feature, a feature named twice, or a model with no price, since an unpriced call would not count toward a request's cap.
- Fast mode is refused or allowed by the model each feature asks, no longer by the assistant's alone.
- The reading of a stated plate or laminate problem (ADR-0232) was asked as a plan. It is asked as a reading now (`read_statement`, billed as `read_question`), so it stays on Claude Opus 5.6, the model its bank was asked of.
- `wrangler.jsonc` names both lines for `plan_stages` and `plan_steps`. A test holds every model named there to `CHECKED_MODELS`, and the check after a deploy reads them all.
- The Assistant check, the practice run and the benchmark run plan with the site's planning model. A check or a practice run given a model by name asks every call of it, so that a new model is still checked whole.
- The planning calls cost $8 and $40 per million tokens in and out again, twice Claude Opus 5.6's price. The request's cap stays 0.60 USD.

When the Claude API offers fast mode on Claude Opus 5.6, its price goes in `FAST_PRICES` and the `ANISOTROPY_FEATURE_MODELS` line comes out.

**Evidence.** `api/tests/test_settings.py`, `test_assistant.py` and `test_practice_run_site.py` each have a new test, and `tests/worker-routing.test.ts` holds the two lines. The planners' words changed after Claude Opus 5.5 was last asked (the hold tool's among them, ADR-0121 amendment 19), so 33 of the planning questions were asked of it again (Assistant check run 51382457745, 2026-12-23, $0.90): 8 hold, 20 weak, 5 fail as graded, and every plan, read by hand, sets up the right thing. One fail was new with Claude Opus 5.5, a false line on a right plan, and code now leaves it out (ADR-0144 amendment 34). The check asks in batches at standard speed, so it says nothing of fast mode itself. Live times after the change: no evidence yet.

## Amendment 4, 2026-12-25 (the speed probe runs only when a model changes; confirmed by the founder)

**Decision.** By the founder, 2026-12-25, of a list of the paid tests with what each would change to: "Yes let's do the cuts, fix code, find any bugs etc". The "Speed probe" workflow compares `ANISOTROPY_SITE_MODEL`, `ANISOTROPY_FEATURE_MODELS` and `ANISOTROPY_FAST_FEATURES` of its branch's `wrangler.jsonc` with `main`'s, and stops before it asks anything when they are the same. The times customers wait are in `model_call_times` (ADR-0120 amendment 4), which costs nothing to read.

**Evidence.** The comparison run on this branch's file and `main`'s says they are the same; with another model named, that they differ.
