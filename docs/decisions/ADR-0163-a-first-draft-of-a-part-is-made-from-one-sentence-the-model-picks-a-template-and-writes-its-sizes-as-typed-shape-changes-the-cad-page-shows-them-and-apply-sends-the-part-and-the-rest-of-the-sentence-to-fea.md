# ADR-0163: A first draft of a part is made from one sentence: the model picks a template and writes its sizes as typed shape changes, the CAD page shows them, and Apply sends the part and the rest of the sentence to FEA

- Status: Accepted (founder, 2026-12-04); a blank coupon or plate drafted in inches starts in inches, a share of a blank size is asked back, and no number of the sentence drops out of a draft, amendment 1; that a part starts from a template is replaced by [ADR-0206](ADR-0206-the-model-tree-is-built-by-the-agents-on-one-general-model-no-template-is-picked-first-and-a-part-stated-in-words-is-drawn-as-the-file-a-part-brought-in-is-read-from.md) (founder, 2026-12-08), and this record's routes stay until their flow moves onto the one model; FEA's words in a draft carried as the sentence writes them, marks and all, and of any length, amendment 2; a number that is no size goes to FEA in the piece of the sentence that writes it, and a list's markers are no numbers, amendment 3 (proposed)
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

## Amendment 3, 2026-12-09 (a number that is no size goes to FEA in the sentence's own words, and a list's markers are no numbers; not yet confirmed by the founder)

**Context.** A live check of a plate stated whole in the start box, 2026-12-09, got "No first draft for that" three times. The reasons named the digits of a layup in brackets, the numbers of the ply axes ("direction 1 is the fibre") and a numbered list's items as sizes no step took: “0” is in no step and in none of FEA's words. Amendment 1 keeps a draft only when every number the sentence writes is in a step's quote or in FEA's words, and the model chose FEA's spans. On a long statement it left out a parenthesis that restates the layup and the line that names the axes, and a second try did the same. A list's marker ("1.") was never held either, since FEA's words are found with the list's numbers left out (amendment 2).

**Options.**
1. *Count only sizes.* Rejected: a modulus or a load left out of FEA's words would then be dropped without a word, which amendment 1 forbids.
2. *Carry the whole sentence to FEA when a number is left out.* Rejected in amendment 2: the shape's words would be read again as FEA's.
3. *Leave the model to place every number, with one more try.* Rejected: it failed twice on the same statement, and the engineer was given the digits of a layup as the reason.
4. *Code carries a number that is no size to FEA in the piece of the sentence that writes it (chosen).* A piece is a line of the sentence, cut after a full stop, a semicolon or a colon that stands outside brackets. A length is a size and is still drafted or asked about, unless a step drafts that same length (a size written twice) or it is a place on the part ("x = 50 mm"). A list's markers, counting up from 1, are no numbers, as on the stage card (ADR-0206 amendment 28).

**Decision.** `carried_to_fea`, `_pieces` and `_left_out` in `api/src/anisotropy_api/draft.py`, with `account.list_markers` shared with the stage card. A carried piece stands in for any span of FEA's it holds, and FEA's words stay in the sentence's order. A size no step drafts keeps amendment 1's reason. The draft bank gains a made-up plate stated with a bracket layup, numbered axes and a numbered list.

**Evidence.** `cd api && uv run pytest -q tests/test_draft.py` with a test database: 24 passed. A made-up plate whose model spans leave out the layup's parenthesis and the axes is kept, and its words hold both once, in order. A length no step drafts is still refused with amendment 1's reason. "Please report: 1. ...; 2. ..." lists no number, and "set the load: 5. Then run it" still lists 5. The real model's draft of the new bank question has not been checked yet (UNVERIFIED).

## Amendment 4, 2026-12-14 (FEA is handed the engineer's own text from its first span to its last; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-14: a plate stated whole in the start box, in paragraphs with bold labels and a numbered list, was drafted on the CAD page and handed to FEA as its spans joined by commas (`fea_message`). The sentences ran into one, the end of one glued to the start of the next by a comma, the labels went, and the lead-in that said the numbered list was asked for each of several thicknesses was not handed on at all, since no span held it. FEA's planner then read a run-on text that no longer said what the list was for.

**Options.**
1. *Ask the model to choose longer spans.* Rejected: a lead-in between two spans is no number, so amendment 3's check cannot see it is missing, and a model drops it again.
2. *Hand FEA the whole sentence.* Rejected in amendment 2: the shape's words, before FEA's, would be read again as FEA's.
3. *Hand FEA the engineer's text from the start of FEA's first span to the end of its last, as written (chosen).* Line breaks, headings, emphasis, list markers and every word between the spans stay. What comes before the first span (the shape's words) is not carried. A shape's words written between two of FEA's spans are handed on with them, as the engineer wrote them; the shape already holds them.

**Decision.** Option 3, in `draft.fea_message(spans, sentence)`. Without the sentence, or where a span is not found in it, the spans are joined as a list as before.

**Evidence.** `api/tests/test_draft.py::test_feas_words_are_the_engineers_own_text_from_its_first_span_to_its_last`: a made-up lid in paragraphs with a list. FEA gets the text from its first span on, with the lead-in "For each of the two total thicknesses ..." and the numbered items, and not the size sentence before. A coupon's one-line sentence keeps its "and" ("pull it 1 mm and tell me if it holds"). Both fail without the change; 20 passed, 5 skipped (a database).

## Amendment 5, 2026-12-19 (a size given along x is the width and along y the length)

**Context.** A statement that gave a plate as so many millimetres in x by so many in y was drafted with the larger size as the length, which runs along the page's y: the plate was built turned, the sentence's x becoming the page's y, and every later reading of x and y (layup, places, stresses) was off by the turn.

**Options.** (a) Leave it to the planner to turn everything after: every reader would need to know. (b) Draft the sizes along the axis the sentence names, and check it on the server.

**Decision.** (b). The CAD agent's words for a first draft and for a part's start say that on a coupon or a plate x runs across the width and y along the length, so a size given in or along x is the width and one in or along y the length, unless the sentence says its x runs along the length. `draft.size_axis_reason` refuses a set step whose quote gives the size along the other axis, with the reason, so the model's one more try puts it right.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py tests/test_draft.py`: a made-up plate drafted with its sizes swapped is refused with the reason and drafted as written passes; a sentence whose x runs along the length is turned with it; a quote with no axis, or another template, is untouched. The draft bank holds the question (`tests/assistant-questions/draft.json`).

## Amendment 6, 2026-12-20 (a flat plate stated with its numbers is drafted though the statement ends by asking; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-20: a rectangular panel stated whole, with its sizes, layup, supports and pressure, ended by asking whether a shell analysis could be trusted. The start box read the closing question mark as a question about the work, so no first draft was made; the statement went to the part page, whose stages asked for constants the sentence gave. The same panel with a full stop is drafted on the plate's page.

**Options.** (a) Read every statement with numbers as a request: rejected, a bending or open-hole coupon asked about must keep its own page (`tests/rewordings.test.ts`). (b) Only a flat plate stated with two values or more with their units (ADR-0124 amendment 2's rule), where plates are offered and no repair, joint, coupon or wing is named, is drafted though it asks: chosen. (c) Send such plates to the part page and make it read them: rejected for now, the plate's page is the one that sets a plate up and reads its places.

**Decision.** `lib/draft.ts` `draftPart`: a statement that `asksToStart` rejects is still drafted as a plate when `statesValues` holds, plates are offered, the plate's words are there and no other kind of work is read.

**Evidence.** `tests/draft.test.ts` (made-up panel ending with a question is drafted; one value, or plates not offered, is not), `tests/rewordings.test.ts` (every coupon phrasing keeps its page), `tests/part-start.test.ts`; the draft bank's new question.

## Amendment 7, 2026-12-21 (a flat skin or sheet is a plate; a size's axis in brackets; not yet confirmed by the founder)

**Context.** PL10 (live 20133dd4) named its plate a flat, rectangular skin, never a plate or a panel, so the start box sent it to the part page. PL9 gave each side's size with its axis in brackets after it, which the draft did not read, so its x size was drafted as the length.

**Decision.** `lib/draft.ts` PLATE also takes a skin, sheet or laminate said to be flat, rectangular or square. `draft.size_axis_reason` reads the axis named in brackets just after the size its quote gives, and `SIZE_AXIS` takes "x axis" as well as "x direction".

**Evidence.** `npx tsx --test tests/draft.test.ts`; `cd api && uv run pytest tests/test_plate_unseen_words_5.py`.

## Amendment 8, 2026-12-22 (a flat rectangular part of plies is a plate whatever its use calls it; not yet confirmed by the founder)

**Context.** A statement of a flat rectangular laminate named only by its use went to the part page, as two before it had. There the request spent its cost limit before the layup was planned. Amendment 7 added names one at a time, and a use can have any name.

**Decision.** `isPlate` in `lib/draft.ts` drafts a plate from its shape: one sentence says two of flat, rectangular or square, and a size by a size; the statement names plies; and it names nothing the template does not draw (a stiffener, a bend, a duct, several holes) nor a specimen. The first draft's template says a plate may go by any name. `statesValues` counts a pressure in Pa or kPa as a value.

**Evidence.** `npx tsx --test tests/draft.test.ts`. Asked offline of the plate statements of the earlier checks with their nouns taken out, about half are now drafted; the rest give their size and shape in separate sentences and are offered the sections as before. The real-model check of the planner and draft banks: no evidence yet.

## Amendment 9, 2026-12-22 (a plate that bends is FEA's though it checks a hand calculation, and an axis letter in brackets; not yet confirmed by the founder)

**Context.** The start box sent a whole plate problem to the laminate's page because it named a hand calculation it was checked against. That page has no supports and no face pressure, so nothing could be solved. A second statement gave each size its axis as a letter in brackets; the draft did not read it and set the two sizes the wrong way round.

**Decision.** `draftPart` in `lib/draft.ts` drafts a plate that is pressed, supported or asked for its deflection though the statement speaks of homework, a hand calculation or a laminate. Laminate theory asked for by name (CLT, ABD, the laminate calculator) still opens its page. `draft.SIZE_AXIS` takes a letter alone in brackets, and a quote that gives both sizes is read by the axis written after the size being set.

**Evidence.** `npx tsx --test tests/draft.test.ts`; `cd api && uv run pytest tests/test_plate_unseen_words_8.py`. The real-model check of the draft bank: no evidence yet.

## Amendment 10, 2026-12-22 (a size is put on the side its axis names; not yet confirmed by the founder)

**Context.** Amendment 9 made the draft refuse a size set on the wrong side when an axis letter stands beside it. On the live model the refusal did not help: the model followed "long" and "wide", was refused, answered the same again, and a plate stated in full got no draft.

**Decision.** Code already knows the side from the letter, so `draft.put_on_axis` sets the size there itself and the step's line ends with the reason ("because the words give it along x"). The refusal stays where the move would change one side twice, because then the words disagree and code does not choose. This replaces the refusal of amendment 5 in every other case.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py`. The question that failed is in `tests/assistant-questions/draft.json`, unchanged; asked of the real model again: no evidence yet.

## Amendment 11, 2026-12-23 (a repair's first draft begins a conversation of its own; not yet confirmed by the founder)

**Context.** A draft starts from the example repair. The CAD page held one repair, so it asked whether to start from the example or change the one held.

**Decision.** A draft begins a new conversation ([ADR-0234](ADR-0234-a-conversation-is-kept-on-the-server-with-the-joint-or-patch-it-is-about-and-only-the-person-who-had-it-can-open-it.md)), which starts on the example. The repair held before stays in its own, so the question is gone.

**Evidence.** `tests/browser/draft.spec.ts`.
