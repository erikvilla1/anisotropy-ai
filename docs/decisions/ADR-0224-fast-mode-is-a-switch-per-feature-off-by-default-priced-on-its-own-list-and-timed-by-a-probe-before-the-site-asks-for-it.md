# ADR-0224: Fast mode is a switch per feature, off by default, priced on its own list, and timed by a probe before the site asks for it

- Status: Proposed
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
