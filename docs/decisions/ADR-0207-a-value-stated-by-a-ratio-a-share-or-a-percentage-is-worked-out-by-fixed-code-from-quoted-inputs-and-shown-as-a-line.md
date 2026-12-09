# ADR-0207: A value stated by a ratio, a share or a percentage is worked out by fixed code from quoted inputs and shown as a line; the model never does arithmetic

- Status: Accepted
- Date: 2026-12-09
- Decided by: Founder, 2026-12-09 ("Yes, computed and shown": "The software does the arithmetic and the plan shows it, like h = 100 mm / 4 = 25 mm, for the engineer to approve.", on the benchmark researcher's card) | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md), `api/src/anisotropy_api/derived.py`, `api/src/anisotropy_api/planner.py`, `api/specialists/planners/coupon-plate/specialist.md`, `api/tests/test_derived.py`, `api/tests/test_planner_derived.py`
- Area: api, assistant

## Context

An engineer often states a value by its relation to others instead of writing it: a plate's thickness by its side and a side-to-thickness ratio, a ply's thickness by a laminate's total and its ply count, a load as a percentage of another. The planner copies every value as the sentence writes it and refuses any number the sentence does not write (ADR-0144, step 4; ADR-0139), so such a statement cannot be planned today: the model either leaves the value unread or computes it, and a computed number is refused as one the sentence does not write. Letting the model compute it would break the rule that no model types a number (ADR-0001).

## Options considered

1. Leave it to the engineer: the value is listed unread and the engineer types it. Safe, but every statement written this way needs a second message, and an unread value stops a run (ADR-0144).
2. Let the model compute the value and check it afterwards. The check would need the same arithmetic, so the model's number adds nothing but a chance of a wrong one; and a number of the model's own would stand on the plan.
3. The model names the relation and quotes its inputs; fixed code works the value out and the plan shows the working for approval. Chosen: the model only reads, the code only computes, and the engineer sees the inputs and the result before anything changes.

## Decision

A step whose value the sentence fixes by a relation of values it writes gives no value of its own. It names `derived`: the relation and the quotes of its inputs, in the relation's order. Three relations, no more:

- `ratio`: the ratio's words, which name its two sizes ("L/t = 40", "span-to-depth ratio of 16", "the ratio of length to width of 3", "20:1"), then one of the two sizes ("t = 2 mm", "a span of 480 mm", "a 600 mm span"). With the size on the ratio's top the value is the size divided by the ratio and is named by the bottom; on its bottom, the ratio times the size, named by the top.
- `share`: a total with its unit, then a whole count ("16 plies", "16-ply", "twelve plies"): one of the count's equal parts.
- `percent`: a percentage, then the value it is of.

`derived.derive` works the value out in decimal at 34 digits and returns it with the row's text (exact, or 12 significant digits), its unit (the size's, never converted) and the line the plan shows, "h = 250 mm / 25 = 10 mm", or "≈ 33.3333 mm" for a value that does not end. Each input must be words of the sentence (the planner's own quote check) and write exactly one number. A derived value feeds another only by the name of a line already shown in the plan ("@t"). When the words do not say which size a ratio divides by which ("an aspect ratio of 2"), or which of its two sizes a size is ("a plate 250 mm wide" against "a/h = 10", or a letter of the other case, "A" against "a"), or a size has no unit, the engineer is asked; the software never guesses a direction. The coupon and plate planner fills the step's value and unit from the result and shows the working beside the step's own line; the value check of a copied number does not apply to it, since none of its numbers is the model's.

## Why (evidence)

- `api/tests/test_derived.py` (16 tests, made-up statements): each relation and form; the direction by names, case kept for single letters; the questions asked when words leave it open; inputs named wrong refused for the model to fix; 300 random sizes and ratios give the exact quotient at 34 digits, the line opening with the inputs as written.
- `api/tests/test_planner_derived.py`: the planner keeps a share, a ratio and a percentage as one step each, with the working on the step's line; a value of the model's own beside `derived` is refused, and so is a computed number with no `derived`; an open ratio is asked; a chain needs its earlier line.
- The plan schema stays within what the API compiles (`test_the_schemas_stay_within_what_the_api_compiles_so_no_request_is_refused_for_them`): `derived` is one nullable object with its quotes as a list, one union type more.
- Real-model check: not run yet (UNVERIFIED); one question added to `tests/assistant-questions/planner.json`.

## Consequences

- A statement that gives a size by a ratio, a share or a percentage can be planned in one message, with the working on the card.
- The planner's words grow by one paragraph, and the plan schema by one property; the tool list's words are unchanged.
- The part page's planner (FEA agent) can take the same routine and print the same line; it is not wired there until this record is accepted.
- A relation outside the three (a sum, a difference, a product of two sizes) still cannot be stated; each new one is a change to this record.

## How we will know it was wrong

- A plan whose derived value is not what the engineer meant: a ratio read the wrong way round, or a size taken for the wrong side. Every such case is a direction the names did not decide, and means the reading must ask more often.
- The real-model check shows the model computing values beside `derived`, or naming `derived` for values the sentence writes outright.
