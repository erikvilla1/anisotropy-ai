# ADR-0100: A model reads a loose question about a result into a fixed request, and the page looks the values up; the model is shown no result and writes none

- Status: Proposed; each ply shown with where its fibres lie since amendment 4; a question of why is answered in words, and no longer read into a request for values, by [ADR-0102](ADR-0102-a-question-of-why-about-a-result-is-answered-in-words-from-the-results-fact-sheet-and-the-matching-sections-of-our-own-theory-pages-named-under-the-answer.md); the kind `failure` since amendment 1; its answers are shown short by ADR-0099 amendment 2; a message that states a setup is read as one before any reading of results since amendment 2; a row named as the setup already holds it changes nothing, so the question goes to the results, since amendment 3
- Date: 2026-11-16
- Decided by: Founder, 2026-11-16 (on the questions the assistant could not read, "which ply carries the most load?", "where is the shear highest?", "compare the 0° and 90° plies", a question with typos: "you said this is next?") | Drafted by: Claude Code
- Related: [ADR-0099](ADR-0099-the-assistant-answers-a-question-about-a-result-by-reading-its-place-with-fixed-patterns-and-looking-the-value-up-in-the-results-the-page-shows.md), whose option 2 this builds over its option 1; [ADR-0001](ADR-0001-deterministic-engine.md); [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md); [ADR-0085](ADR-0085-a-coupons-answer-is-given-per-criterion-in-its-gauge-section-fails-or-holds-the-loading-at-first-ply-failure-and-where-with-the-clamped-edge-reported-apart.md) (the gauge section); [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md) (the model answers in a fixed schema, a guard reads it); [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md); `api/src/anisotropy_api/result_questions.py`, `lib/result-question.ts`, `components/studio/coupon-chat.tsx`
- Area: assistant, api, website

## Context

- ADR-0099 answers a question that names a quantity and a place in a wording its patterns know. It could not answer where a quantity is largest, a comparison of plies, or a question worded loosely or with typing mistakes.
- A model already reads setup messages into rows in a fixed schema, behind a source guard (ADR-0088). A model that explains a result may write only numbers of the fact sheet (ADR-0052).
- The page holds the solved fields; a preview's fields are not stored on the server (ADR-0086).
- The package reports failure and the largest ply stresses on the gauge section, the `Gauge` set less the elements at a gripped node, because stress at a clamped edge grows as the mesh is refined (ADR-0066, ADR-0085).

## Options considered

1. **The model names what is asked for in a fixed schema; the page looks the values up** (chosen). The model sees the message and what a question may name (quantities, plies with their angles, regions, whether an element is clicked) and no result. Its answer holds names from that offer and whole numbers, so it cannot carry a value. One model call per loose question; a wrong reading shows as the wrong place or quantity in the answer's heading, never as a wrong number.
2. **The model is given the results and answers in prose under the number guard.** Reads "why" questions too. Rejected for this step: the fields are megabytes, a fact sheet of them would have to be designed first, and prose with numbers needs the guard of ADR-0052 on every sentence. It stays the way for explanations ("why is ply 4 in compression?"), which this step does not give.
3. **Tool calling on the server: the model calls a lookup tool that reads the stored fields.** Needed for an assistant that works without the page (ADR-0099 option 3). Rejected for now: a preview has no stored fields, and the page can run the same request. The request of option 1 is the tool's arguments, so this can follow.
4. **More patterns only.** Done for the plain wordings of an extreme ("where is the shear stress highest?"), which need no model. Patterns do not read typos, positions ("the outer plies") or "carries the most load".

## Decision

- **Two kinds of request.** `values` reads quantities at one element, for every ply or the plies named. `extreme` finds where a quantity is largest (most tensile), smallest (most compressive) or largest in magnitude over a region, for every ply or the plies named. A shear stress, a shear strain, Mises and Tresca are always read by magnitude.
- **An extreme is a stored value picked out, not a derived number.** The page reads the fields' own value per element and ply and picks one; it sums, averages and derives nothing. The answer gives each ply's own extreme and the plies tied with the largest.
- **The region is the gauge section unless the message names another.** The page reads the gauge section as the package does (the `Gauge` set less the elements at a gripped node); a test holds its extremes equal to the package's `ply_extremes`. For the whole model, the answer says so when the largest sits at a grip edge.
- **The page's patterns read first** (ADR-0099, with the plain wordings of an extreme). The model is asked only when a model is on, results are on the page, and neither the result patterns nor the setup's patterns read the message. When it reads nothing of the results, the setup's reading goes on as before.
- **A question is never read as a row of the setup.** With results on the page, a message that opens with why, what, where, which or compare goes to the model even when the setup's patterns would read a word of it ("why is ply 4 in compression?" names a test); when nothing reads it, the assistant says what can be asked, and no row changes.
- **What the model is shown** (`POST /v1/workspace/result-questions`): the message, the twelve quantities in words, the plies with their angles, the regions `default`, `gauge` (when the model has one) and `whole`, and whether an element is clicked. No value of a result, no file, no name or note, and no region the engineer named. The request schema refuses any other field.
- **What the model answers**: a kind (`values`, `extreme`, `none`), quantities and a region from the offer, ply numbers, an element number, whether it means the clicked element, an end, and one short question back.
- **The guard** keeps the reading only when the quantities and the region are on offer, each ply is one the laminate holds, and an element is a number the message writes. A ply may be named by angle or position, so its number need not be written; the answer shows which plies were read. A question back may hold only the message's numbers and is shown only in the product's own words (ADR-0091). The page judges the place again when it answers.
- **Recorded** as a run with the model's name when one read the message (ADR-0026), like a proposal.

## As built (2026-11-16)

- `lib/result-question.ts`: the typed question is `values` or `extreme`; `gaugeSection`, the extremes, `resultOffer`, `questionFrom`, `extremeSentence`; the patterns read "highest", "largest", "minimum", "peak" with a quantity, and leave "maximum stress criterion" to the setup.
- `api/src/anisotropy_api/result_questions.py` (the offer in words, the schema, the guard), `assistant.py` (`read_question`, one prompt), `schemas.py`, `main.py` (the endpoint).
- `components/studio/coupon-chat.tsx`: the model's reading before the setup's; the `extremes` answer (a sentence and each ply's extreme, or one row per quantity), "Show on the model".
- Not built: "why" questions (option 2), named element sets offered to the model, a lookup on the server (option 3). No model has been called: the tests use a stand-in, and whether the hosted site has a key is unknown.

## Why (evidence)

- `npx tsx --test tests/result-question.test.ts`: 12 tests pass. They hold the page's extremes over the gauge section equal to the package's `ply_extremes` (overall and ply by ply, 130 of the `Gauge` set's 140 elements), each extreme equal to a cell of the fields, and the offer free of any value of the results.
- `cd api && uv run pytest -q tests/test_result_questions.py`: the guard on each way a reading can go wrong, the schema (no decimal number, no free text but the question back), what the model is shown, the endpoint, and that a request carrying results is refused (422).
- `tests/browser/studio.spec.ts`, "with a model on, a loose question…": in Chromium with a stand-in model, "wher is teh shear highest?" gets the same sentence as the plain wording read by patterns, the body sent to the API holds the five offered fields only, and "why is ply 4 in compression?" leaves the test as it was, with a model and without.
- No evidence yet from a real model: how well it reads loose questions is UNVERIFIED until the hosted site has a key and real messages are tried.

## Consequences

- With a model on, loose and misspelt questions about values, extremes and comparisons are answered with the solver's numbers; with none, the plain wordings still are.
- A loose question costs one model call; a message that is neither a result question nor readable by the setup's patterns now costs two (this reading, then ADR-0088's).
- The page repeats the package's rule for the gauge section; the test against `ply_extremes` is what keeps the two together.
- The request is the form a server-side tool or an MCP tool will take.

## How we will know it was wrong

- An answer shows a value that is not a cell of the fields, or the gauge-section extremes differ from the package's card on the same page.
- With a real model, readings are often wrong (the heading names a quantity or plies the engineer did not mean) or often dropped by the guard: the prompt, the offer or the guard needs changing; to be counted from the run records.
- Engineers mostly ask "why" questions: option 2 is needed sooner.

## Amendment 1, 2026-11-16 (the model may read a message as a question of failure, a kind that names nothing; not yet confirmed by the founder)

**Context.** The model's kinds were `values`, `extreme` and `none`, and its instructions said a question about plies in general is an `extreme`. So "what is the the ply that fails" came back as the largest of the three ply stresses ([ADR-0099](ADR-0099-the-assistant-answers-a-question-about-a-result-by-reading-its-place-with-fixed-patterns-and-looking-the-value-up-in-the-results-the-page-shows.md) amendment 1).

**Options.**
1. Keep three kinds and tell the model to answer `none` for a question of failure. Rejected: a loose wording of it ("whats the weakest layer") would then get no answer.
2. Chosen: a fourth kind, `failure`, that carries nothing.
3. A kind that also carries a criterion and a ply. Rejected for now: the page reads a criterion's name from the message itself, and the answer has no row for a ply that is not the first to fail.

**Decision.** The schema's kinds are `values`, `extreme`, `failure`, `none`. The instructions say `failure` is for which ply or layer fails, breaks or goes first, whether or when the coupon fails or holds, and the load, factor or strength ratio at first-ply failure, and that such a question is never an `extreme`. The guard keeps a `failure` as the kind alone: quantities, plies, an element, an end or a region the model wrote beside it are dropped, since nothing of them is read. The page answers it as ADR-0099 amendment 1 says. The model is still shown no result and writes no number.

**Evidence.** `cd api && uv run pytest -q tests/test_result_questions.py`: 36 passed, 1 skipped (the guard keeps the kind alone; the endpoint returns it; the schema lists it). The browser scenario above answers a loose wording through a stand-in model with the same sentence the patterns give. No evidence yet from a real model: whether it now reads such questions as `failure` is UNVERIFIED.


## Amendment 2, 2026-12-04 (a message that states a setup is read as one before it is read as a question of results; not yet confirmed by the founder)

**Context.** The coupon chat's readers run in a fixed order ([`lib/chat-route.ts`](../../lib/chat-route.ts), `routeMessage`), and the readers of results (the card's quantities, first-ply failure, the fixed patterns of ADR-0099) come before the model that reads a message into rows (ADR-0088). A message that states a problem whole and asks for something at its end ("A 250 mm by 25 mm coupon of IM7/8552, [0/90]2s, 0.125 mm plies, pulled with 12 kN. I need the largest stress in each ply.") was therefore read by its last sentence: with no results on the page it was answered "No results to read yet", and with results on the page it was answered from the coupon already solved, the new setup dropped. A real-model run of a long setup message showed the same.

**Options.**
1. Leave the order and tell engineers to set up first and ask after. Rejected: a stated problem with what to report is how engineers write, and the answer from the old coupon is wrong, not only unhelpful.
2. Chosen: before the readers of results, a message that states a setup is sent to the model that reads rows, where a model reads; with none it goes on to the page's own patterns, never to a reading of results.
3. Split the message and answer each part. Rejected: the parts depend on each other, and what to report is read once the setup is solved.

**Decision.** A message states a setup when it holds three values or more with their units, or three rows or more the setup's patterns read (`statesSetup`). With results on the page, a message that opens or ends as a question states none, so "what is the stress at 10 mm, 20 mm and 30 mm from the left grip?" is still a question of the results. A stated setup goes to the model that reads rows when a model reads, the API is there and no other unit system is named (`readsIntoRows`); with no model it skips every reader of results and reaches the patterns; on an imported model or a past run it is said read-only. Nothing else changes: the formula, a why and a suggestion are still answered first, and a plan (ADR-0144) still takes a change with a run. What the stated setup asks of the result ("I need the largest stress in each ply", `askedOfResult`) stays on the proposal card as read once the coupon is solved ("read from the result once the coupon is solved: apply these, then run it", `resultOnceSolved`), whether the reader left it out or kept it as a part it cannot set.

**Evidence.** `npx tsx --test tests/setup-stated.test.ts`: 3 passed. `npx tsx --test tests/assistant-questions.test.ts`: 35 passed, with three new questions in `coupon-setup.json` in an engineer's words, two of which went to a reading of results before the change. The Assistant check of 2026-12-04 (run 47425096908) read each stated setup as a setup; two of the three answers never said the stress asked for is read once solved (criteria 1 and 5), which the sentence above answers, `tests/setup-stated.test.ts` (4 passed); the re-check of the real model is UNVERIFIED until it runs.

## Amendment 3, 2026-12-09 (a row named as the setup already holds it changes nothing, so the question goes to the results; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09: on a solved plate, a question of the deflection that named the plate, a point by its x and y, and a height was not read as a question of the results. The page's patterns read "plate" as the test, so `modelAsksResults` sent the message to the setup's reader; the patterns then said "Got it: test: plate", left the setup as it was and marked the results as an earlier run's. A question without the word went to the results' reader and was answered.

**Options.** (1) Drop "plate" from the test's words. Rejected: "make it a plate" must still change the test. (2) Chosen: a row the patterns read counts only where it changes the setup (`changesRows`): a question of the results is read as one when the message opens as a question or changes no row; and with results shown, rows named as they already are leave the results and the chat as they were.

**Decision.** `changesRows` and `modelAsksResults` in `lib/chat-route.ts` (the suggestion route uses the same test); `readWithPatterns` in `components/studio/coupon-chat.tsx` treats rows that change nothing, with results shown, as nothing read.

**Evidence.** `npx tsx --test tests/setup-stated.test.ts`: 5 passed, with the plate questions above, "make it a plate" on a tension coupon still a change, and a new width on the plate still a change. `npm test`: 1038 run, 1037 passed, 1 skipped.

## Amendment 4, 2026-12-18 (the model is shown where each ply's fibres lie, counted from the length as the page counts; not yet confirmed by the founder)

**Context.** The model was shown each ply's number and stated angle, and nothing of the axis the angle counts from. The page counts a ply's angle from y, the length ([ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md)), so a 0 degree ply has its fibres along y. A question that named a ply by its fibres' direction ("the upper ply with fibres along y") was read on a made-up cross-ply plate as the upper 90 degree ply: the model counted the angle from x, as laminate texts do, and the page answered from the ply across the one asked for. A plan's answer step that turns a stated layup counted from x (ADR-0088 amendment 14) does not reach a question that names fibres and no angle.

**Options.**
1. Turn the question's words before the model reads them. Rejected: the words name a direction, not an angle, and there are many ways to say it.
2. Tell the model the convention in its instructions only. Rejected alone: the model must still work each angle out, the step that went wrong.
3. Chosen: each ply in what the model is shown carries `fibres`, where its fibres lie in words worked out by the page ("along y, the length", "along x, the width", "at 45 degrees from y, the length, turned counterclockwise"), and the instructions say a ply's angle counts from y and a ply named by its fibres is the one whose `fibres` say so, never an angle counted from x.

**Decision.** `result_questions.fibres_of` and `model_view` give each ply its `fibres`; `QUESTION_SYSTEM` holds the sentence. Nothing else the model is shown, the schema and the guard are unchanged; the model still writes ply numbers only. The result-places bank asks one question that names a ply by its fibres.

**Evidence.** `cd api && uv run pytest -q tests/test_result_questions.py tests/test_assistant_questions.py tests/test_specialists.py`: passed, with a test of the words for 0, 90, 45, -45, 135 and 270 degrees and of the instructions; the words fixture is written again (`tests/fixtures/specialists/words.json`). `npx tsx --test tests/assistant-questions.test.ts`: 52 passed. A real model's reading of the bank's new question is UNVERIFIED until the Assistant check runs.
