# ADR-0163: A first draft of a part is made from one sentence: the model picks a template and writes its sizes as typed shape changes, the CAD page shows them, and Apply sends the part and the rest of the sentence to FEA

- Status: Accepted (founder, 2026-12-04); a blank coupon or plate drafted in inches starts in inches, a share of a blank size is asked back, and no number of the sentence drops out of a draft, amendment 1
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep going", on slice 6 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "The first draft from one sentence. The start box sends the sentence to the planner, which now has CAD tools. Two approvals, then the run and the answer." The plan's principles: "CAD first, then FEA", "templates, not from scratch", "the AI inside". The split into a draft and FEA's own plan, the words and every choice below are the drafter's; accepted with amendment 1: founder, 2026-12-04 ("Accept all six", on a decision card that named ADR-0155 amendment 1, ADR-0156, ADR-0157, ADR-0163, ADR-0165 and ADR-0063 amendment 5) | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the planner, its checks and its daily cap), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (the model's words decide nothing), [ADR-0148](ADR-0148-cad-reads-and-changes-a-coupons-or-a-plates-shape-through-its-size-rows-by-typed-shape-changes-that-the-fea-setup-check-judges.md), [ADR-0150](ADR-0150-cad-reads-and-changes-a-wings-shape-in-its-wing-file-by-typed-shape-changes-with-its-ribs-as-a-list-judged-by-the-engine-the-shape-and-the-hand-calculation.md) and [ADR-0151](ADR-0151-cad-reads-and-changes-a-repairs-shape-through-its-repair-file-by-typed-shape-changes-that-wrap-the-engines-repair-changes-and-the-engine-judges.md) (the typed shape changes), [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md) (the CAD page), [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md) (the start box), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), `api/src/anisotropy_api/draft.py`, `api/alembic/versions/0019_draft_plans.py`, `lib/draft.ts`, `components/workspace/chooser.tsx`, `components/workspace/draft-card.tsx`
- Area: api, assistant, website

## Context

- The start box on `/workspace` reads a sentence by fixed words (ADR-0124): it opens the section or the kind of work it names, with the sentence carried to that page's assistant. "a 5 m wing, carbon skin, check it at 4 g" opened the wing's FEA page on the example wing; the 5 m was not read anywhere.
- Since slices 1 to 5 each template's shape is changed by typed shape changes the API checks and previews (the coupon and the plate, ADR-0148; the wing, ADR-0150; the repair, ADR-0151), on CAD pages that show a change over the part and keep it only on Apply (ADR-0149, ADR-0156, ADR-0157). The CAD assistants read short sentences by fixed patterns; no model reads a message there.
- FEA's planner (ADR-0144) turns a sentence into steps on a project that exists: the coupon's setup, the wing project, the repair the page holds. It asks the model once, and once more with the reasons; it counts each request against 30 a day per person, every kind together; one approval applies the changes and starts the run.

## Options considered

1. The FEA planner gets the CAD tools and plans the part, the plies, the loads and the run in one plan. Rejected: a plan is worked out on a setup that exists and approved once; a part that does not exist yet has no setup to check plies and loads on, and one approval would make the shape and start the run together, where the plan asks for two.
2. Fixed patterns read the sizes out of the sentence on the page, as the CAD assistants do. Rejected: a sentence that names a part and its test mixes sizes, materials, loads and questions; the CAD assistants' patterns read one short change, and the start box has no part to read against.
3. A first draft as its own planned request: the model picks the template and writes the sentence's sizes as typed shape changes, and lists the words that are FEA's; the server checks every number and makes the changes on the template; the template's CAD page shows them (the first approval, Apply); FEA then gets the part and those words, and its own planner plans the plies, supports, loads and run (the second approval). Chosen.

## Decision

- **The route.** `POST /v1/workspace/drafts` takes the sentence. A draft is a planned request (ADR-0144): it asks the model once, and once more with the reasons; it is counted with the day's planned requests and capped with them; its row in `agent_plans` has `kind` "draft" and no project, since the part is made on the CAD page only once applied. With no model it answers "unavailable"; past the cap, "capped".
- **What the model is offered.** The templates as the CAD page starts them: the coupon (the unnotched tension coupon, blank but for the form's defaults), the plate where plates are offered, the example wing, and the two example repairs, flush and on top. For each: what it is, the actions it takes and its sizes as they start. Its system words: pick one template; leave every size the sentence does not give as the template has it, never choosing one; copy numbers and units as written, never converting or computing; a percentage stays a percentage; list FEA's words; ask back when the words fit two templates or two sizes.
- **The checks.** A question back stands alone and decides nothing. The template is one on offer. Each step is an action that template takes, validated by the template's own change model; every number is written in the sentence, with the unit written beside it; a factor comes from a percentage or a fixed table of words ("double", "half"), never from the model; each quote and each of FEA's words is the sentence's own. The changes are made on a copy of the template, every one or none; a wing is then worked by the hand calculation and a repair judged by the engine, and a refusal names the part ("the wing it makes: …"). A size set to what the template already has is listed "as the template has it" and changes nothing.
- **The steps.** The template ("Start from the wing template"); one step per change with the line the preview makes; the words for FEA ("In FEA: “carbon skin, check it at 4 g”").
- **The start box.** With a model reading, a sentence is drafted first when it asks for work (not a question), names a part a template makes (a patch repair, a wing, the unnotched tension coupon, a flat plate where offered) and says more than its name (a number, a layup, or words of what to analyse). A draft opens on its CAD page; a question back or the reason there is none is said under the box, where an answer is sent with the sentence it answers and "Open it without a draft" opens the work as before. No model, the cap reached or the service down: the sentence opens the work as before (ADR-0124).
- **The CAD page.** The coupon's page starts a blank project from the template; the wing's opens the wing project the section opens, the example; the repair's checks that the repair it holds is the draft's example, and otherwise asks whether to start from the example or change the repair held. The sentence heads the chat, then "A first draft" with its lines, then its changes shown over the part as the assistant's, waiting for Apply. Applied, by the chat or the part's card, the part goes on to FEA with the draft's words carried to FEA's assistant; a draft with no change offers "Continue in FEA". The wing's and the repair's FEA chats now read a carried message, as the coupon's did.

## As built (2026-12-02)

- `api/src/anisotropy_api/draft.py` (the templates offered, the view and schema the model is given, the checks, `make_draft`), `DRAFT_SYSTEM` in `api/src/anisotropy_api/assistant.py`, the route in `api/src/anisotropy_api/main.py`, the plan kind "draft" and its steps' tools in `api/src/anisotropy_api/schemas.py` and `records.py`, migration `0019_draft_plans.py` (the downgrade refuses while a draft is kept).
- `lib/draft.ts` (`draftPart`, `routeWorkspace`, `draftOf`, `draftOutcome`, the draft kept in this tab for its page for ten minutes), `askDraft` in `lib/studio-api.ts`, the start box in `components/workspace/chooser.tsx`, `useDraft` and the draft's card in `components/workspace/draft-card.tsx`, the three CAD chats, and the carried message in `wing-chat.tsx` and `repair-chat.tsx`.
- The bank `tests/assistant-questions/draft.json` (13 questions, page "workspace"); the harness sends a draft question to `make_draft` in the real-model run and holds its answer to `draftFaults` (`plan-faults.ts`). The site check leaves the start box out: it answers by opening a page.
- Difference from the plan's words: "the planner, which now has CAD tools" is built as a draft of its own beside the planner, and FEA's existing planner makes the second plan.

## Why (evidence)

- `cd api && TEST_DATABASE_URL=… uv run pytest -q tests/test_draft.py`: 17 passed (the three founder-style sentences, each check, the route kept with no project, the cap, no model, the rule on `kind`), with `tests/test_planner.py`, `tests/test_planner_kinds.py` and `tests/test_model_costs.py`: 99 passed.
- `npx tsx --test tests/draft.test.ts tests/assistant-questions.test.ts`: 36 passed; `npm test`: 761 passed, 0 failed.
- `npx playwright test -c playwright.studio.config.ts draft.spec.ts`: 4 passed (a wing drafted, shown over the wing and applied into FEA with the words; a coupon started from the template, its sizes shown and applied into FEA; a question back answered under the box and a refusal opened without a draft; no model, no draft).
- The plan's own sentence, "a 2 m wing, carbon skin, check it at 4 g", is refused when 2 m is read as the span: the example wing's aileron then no longer lies between the root and the tip (`test_the_plans_own_2_m_wing_is_refused_in_the_engines_words_and_a_size_as_it_is_needs_no_change`). No evidence yet of what a real model makes of the bank's sentences: the real-model Assistant check runs before the merge.

## Consequences

- A sentence of a part and its test now costs one or two model calls and a planned request from the day's 30, where it cost none.
- The CAD page is where the shape is approved; FEA plans the analysis on the part as applied, so neither plan is worked out on a part that does not exist.
- Only the sizes and features each template already takes can be drafted; a part no template makes is said so ("not a template on offer").
- A blank coupon's sizes are blank: a share of one ("20 % wider") cannot be made until it has a value.

## How we will know it was wrong

- The real-model check or the founder's own sentences show drafts refused or asked back for sentences an engineer finds plain (more than one in five of the bank's proposed drafts).
- Engineers edit most drafted sizes again in CAD before FEA, or skip the draft with "Open it without a draft" more often than they apply it.
- The two approvals read as one too many: the founder asks for the run to start from the CAD page's Apply.

## Amendment 1, 2026-12-02 (inches, a share of a blank size, and no number dropped; from the real-model check, confirmed by the founder 2026-12-04)

**Context.** The real-model Assistant check on the draft bank (9 questions asked, run 46828215033 on e1644c2) found two answers that fail:
- "a 10 in coupon, 1 in wide, pull it 0.04 in": the model set the length and the width in inches, as told. The blank coupon is in mm, so the engine refused them ("in belongs to US units (in, lbf, psi), and this model is stated in SI units (mm, N, MPa): give it in mm"). The model's second try left the sizes out, and the draft showed only the template and "In FEA: “pull it 0.04 in”". The engineer's sizes were lost without a word.
- "the coupon template but 20% wider, IM7/8552 [0]8, pull it 1 mm": the template's width is blank, so 20 % wider of it cannot be made. The draft came out as the blank coupon, with no width and no word about it.

**Options.**
1. *Convert inches to mm.* Rejected: the draft never converts (the Decision above).
2. *Refuse a sentence in inches.* Rejected: the coupon form states its rows in in-psi and in-ksi as well, and an engineer working in inches would set its Units row before typing the sizes.
3. *Start a blank coupon or plate in the unit system its sizes are written in.* Chosen: "in-ksi" when the sentence writes ksi, otherwise "in-psi". Nothing is converted. Mixed inches and mm keep the template's mm, where the engine refuses the inches in its own words.
4. *A share of a blank size: let the model pick a width, or refuse.* Rejected: the first chooses a size for the engineer, and the second gives no way on. The draft asks back instead, and the answer goes with the sentence, as any question back does.

**Decision.**
- **Inches.** A blank coupon or plate whose drafted sizes are all in inches starts in in-psi, or in-ksi when the sentence writes ksi. The template step says so ("Start from the coupon template, stated in in, psi and lbf") and carries `units`. The coupon's CAD page starts the template in that system (`startTemplate`, from `blankForm` of those units). The model is shown that a blank part takes inches as written.
- **A share of a blank size.** A scale of, or an addition to, a size the template leaves blank, and the sentence does not set first, is asked back: "The coupon template has no width yet, so “20% wider” has nothing to start from. What width should it have?"
- **No number dropped.** A draft is kept only when every number the sentence writes is in a step's quote or in FEA's words. Otherwise it goes back to the model once with “10 in” is in no step and in none of FEA's words, and then, if still missing, no draft is made and the answer says why. The system words say so too.

**As built (2026-12-02).** `api/src/anisotropy_api/draft.py` (`blank_units`, `blank_share`, `left_out`, `blank_content`'s units, the coupon's view), `DRAFT_SYSTEM` in `assistant.py`, `lib/draft.ts` (`Draft.units`), `components/workspace/cad-context.tsx` and `cad-chat.tsx`. Tests: `api/tests/test_draft.py` (three new), `tests/draft.test.ts` (one new).

**Evidence.** `cd api && uv run pytest -q tests/test_draft.py tests/test_planner.py tests/test_planner_kinds.py tests/test_model_costs.py tests/test_assistant_questions.py`: 136 passed. `npx tsx --test tests/draft.test.ts`: 6 passed. No evidence yet of a real model's answers to the two questions under these checks: the Assistant check runs again before the merge.

## Amendment 2, 2026-12-09 (FEA's words are carried as the sentence writes them, marks and all, and of any length; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09: a problem of about 2,000 characters, written as a list with emphasis, typed in the start box, was refused twice with "No first draft for that: FEA's words its quote is not words of the sentence". FEA's words were checked as a card's quote is: at most 400 characters, and written exactly as the sentence writes them. A model copies a long list without its bullets and emphasis, or as one span longer than a quote, and the customer was told nothing they could act on, in words that do not read.

**Options.** (1) Raise the quote's length. Rejected: it does not mend a span copied without its marks, and a card's quote should stay short. (2) Carry the whole sentence to FEA when its words fail. Rejected: the shape's words would be read again as FEA's. (3) Find the span in the sentence with the marks left out on both sides and carry the sentence's own text for it, of any length (chosen); words the sentence does not write are still refused.

**Decision.** `own_span` and `_fea_words` in `api/src/anisotropy_api/draft.py`: emphasis and code marks and a list's bullets and numbers are left out of both before the span is found, spaces count as one, and the span carried is the sentence's own text. The reason for words the sentence does not write reads "words given to FEA are not words of the sentence".

**Evidence.** `api/tests/test_draft.py::test_feas_words_are_carried_as_the_sentence_writes_them_marks_and_all_and_of_any_length`: passed. No real-model evidence yet.
