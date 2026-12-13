# ADR-0102: A question of why about a result is answered in words from the result's fact sheet and the matching sections of our own theory pages, named under the answer

- Status: Proposed; asked for one to three sentences and its note shortened by ADR-0099 amendment 2; the first sentence shown as the heading since amendment 1, at most nine words since amendment 2; the line under it says where the result is read since amendment 3; a first sentence too long for a heading stands whole under a fixed one, by ADR-0121 amendment 7; the wing's theory sections searched only by their subject since amendment 4; the wing's reference pages searched by subject with them, [ADR-0127](ADR-0127-the-wings-references-are-three-pages-in-our-own-words-design-rules-test-methods-and-allowables-searched-by-subject-with-the-wings-theory-each-section-with-the-other-words-it-is-asked-by.md); the repair's theory sections kept out of a coupon's search since amendment 5; the sections of any part read from a STEP file kept out of it since amendment 7, and searched by the part's chat with its own reference page and the others since [ADR-0127](ADR-0127-the-wings-references-are-three-pages-in-our-own-words-design-rules-test-methods-and-allowables-searched-by-subject-with-the-wings-theory-each-section-with-the-other-words-it-is-asked-by.md) amendment 1; the sections the words find ranked again with their meaning in the wing's and the part's searches since amendment 8, by [ADR-0178](ADR-0178-a-searchs-sections-are-ranked-by-words-and-meaning-together-by-a-small-open-model-in-our-own-api-only-where-the-scored-questions-find-the-right-section-first-as-often-and-lose-none-of-the-first-three.md); an interface named by the plies beside it, counted from the bottom face, and its z, with every sign kept, since amendment 9; an answer cut short or not read where asked set aside and asked for once more since amendment 10; the value asked for given in the first sentence, an answer that gives it later asked once more and kept unless mended, since amendment 11
- Date: 2026-11-16
- Decided by: Founder, 2026-11-16 (chose "Results plus our theory pages" on the question "Choose what a 'why' answer about a result is built from") | Drafted by: Claude Code
- Related: [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md) (the fact sheet and the number guard); [ADR-0099](ADR-0099-the-assistant-answers-a-question-about-a-result-by-reading-its-place-with-fixed-patterns-and-looking-the-value-up-in-the-results-the-page-shows.md) and [ADR-0100](ADR-0100-a-model-reads-a-loose-question-about-a-result-into-a-fixed-request-and-the-page-looks-the-values-up-the-model-is-shown-no-result-and-writes-none.md) (questions about a value); [ADR-0001](ADR-0001-deterministic-engine.md); [ADR-0026](ADR-0026-run-record-contents-and-startup-policy.md); [ADR-0086](ADR-0086-every-edit-is-answered-by-our-kernel-as-a-labelled-preview-from-warm-workers-and-calculix-the-mesh-study-and-the-package-stay-on-the-full-run.md); [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md); `api/src/anisotropy_api/theory.py`, `api/src/anisotropy_api/result_answers.py`, `lib/result-why.ts`, `engine/docs/reasons.md`
- Area: assistant, api, website, docs

## Context

- The assistant answers a question about a value of a result by looking it up (ADR-0099, ADR-0100). A question of why ("why is ply 4 in compression?", "why does the 90 fail first?") was answered with a table of values, or with "Not a question I can read yet". ADR-0100 names "why" answers as not built.
- Before a result was on the page, "why is ply 4 in compression?" was read by the setup's patterns and changed the test to compression.
- Every result carries a fact sheet, the numbers our engine computed for it (`explanation.json`, ADR-0052): about 110 values for a tension coupon. A model may rephrase the template's sentences only when every number it writes is a fact.
- Our own theory is written down in two pages the manual prints, `engine/docs/theory.md` and `fea/docs/theory.md`: 33 sections of equations and conventions, each naming the function that computes it. The hosted image carries both.
- The theory pages hold equations, not reasons. Tried on 2026-11-16: "why is ply 4 in compression along the fibres?" found only the conventions section.

## Options considered

What an answer is built from:

1. The fact sheet alone. No new source and nothing to cite; the answer can say what happened and not why.
2. The fact sheet and the matching sections of our own theory pages, with the sections named. The reason comes from text we wrote and review, and the engineer sees where it is from. Needs the sections found for a question, and reasons written where the pages hold only equations.
3. The fact sheet and the model's own knowledge of mechanics. No pages to write; the reason cannot be checked against anything of ours or cited, and it changes with the model.

How the sections are found:

4. By the words the question and a section share (BM25), in the API's own code. No new service, no stored vectors, the same sections for the same question, so a test can pin them. Misses a question worded with none of the section's words.
5. By embeddings in a vector store. Finds a section worded differently; needs an embedding provider, a store and a rebuild on every change of a page, for 45 sections.

Where the numbers come from:

6. The API reads the fact sheet from the job's files. The numbers never pass through the browser; a live preview (ADR-0086) has no job, and it is what the tension screen shows before a run.
7. The page sends the fact sheet of the result it shows. Works for a preview and a run alike; the API cannot tell that the numbers are the engine's.

Which numbers an answer may hold:

8. The fact sheet's and the question's. The same guard as the explanation's; a constant written in a section may not be said.
9. Those and every number written in the sections shown. Lets a constant be quoted; the sections hold many small numbers, so a ratio or a count the model made up would often pass.

## Decision

Options 2, 4, 7 and 8.

- A message that asks why, or what something means ("why", "how come", "explain", "what causes", "what does … mean"), is answered in words when a result is on the page. With no result the page says so and changes no row. It is read before the patterns of ADR-0099 and before the setup's.
- The page sends the question and the fact sheet of the shown result to `POST /v1/workspace/result-answers`. The API finds up to three sections by the question's words and hands a model the question, the fact sheet as the explanation's writer sees it (no name, note, date or record name) and the sections, each with an id.
- The model answers in a fixed schema: the answer, the ids of the sections it rests on, and whether those sections hold the reason asked for. It is told to give no reason of its own and to say so when the sections do not explain the matter.
- The answer is kept only when every number in it is the fact sheet's or the question's, at the precision written. An answer set aside is not shown. The page names the sections from their ids, by document and title; the model never names one, and an id that was not shown is dropped.
- With no model nothing is written, and the page names the sections the question found.
- Reasons in words live in a third page, `engine/docs/reasons.md`, "Reasons behind a result": twelve short sections, each ending with the theory it rests on, holding no value of a result. It is a draft that the founder reviews with this record.

## As built (2026-11-16)

- `api/src/anisotropy_api/theory.py`: `sections()` splits the three pages at their `##` and `###` headings (45 sections); `find(question, limit)` ranks them by BM25 over words (k1 1.5, b 0.75, a title counted three times), with plurals and a few double spellings brought together; `Section.shown` leaves out the lines that pair an equation with its function.
- `api/src/anisotropy_api/result_answers.py`: `answer_view`, `answer_schema`, `answer_guard`. `assistant.py`: `ANSWER_SYSTEM`, `answer_question` on the three writers' interface.
- `POST /v1/workspace/result-answers` in `main.py`, recorded with the question, the digest of the facts, the ids of the sections found and the model's name when one wrote (ADR-0026).
- The page: `lib/result-why.ts` (`asksWhy`, `factsOf`, `whyLines`), `answerResult` in `lib/studio-api.ts`, the `why` entry of `components/studio/coupon-chat.tsx`.
- Difference from the founder's option as worded ("the matching section"): up to three sections are shown to the model, and the page names those the answer says it rests on.

## Why (evidence)

- The founder's choice on 2026-11-16, quoted above.
- `cd api && uv run pytest -q tests/test_theory.py tests/test_result_answers.py`: 31 passed on 2026-11-16, with a test database. They cover the split, the ranking on a stand-in page, nine questions of why that find their reason first on the real pages, the guard (a number of the model's own is set aside; a section that was not shown is dropped), the Claude writer behind a stand-in client, the endpoint on the public example coupon's fact sheet, and the run record.
- `npx tsx --test tests/result-why.test.ts`: 7 passed. The browser scenario "a question of why is answered in words from the results and our theory pages, the section named, and no row changes (ADR-0102)" passed, with a stand-in for the API and stand-in answers.
- The whole suites on 2026-11-16, in a cloud container: `cd api && uv run pytest -q` with a test database, 626 passed and 1 skipped; `npm test`, 365 passed and 1 skipped; `npm run typecheck`, clean; the studio browser suite, 45 passed; `cd engine && uv run pytest -q`, 525 passed. The fea package is not changed; its document tests (`test_coupon_document.py`, `test_documents_for_the_team.py`, `test_theory_markers.py`) gave 43 passed and 2 skipped.
- No evidence yet that a real model's answers are right or useful: no real model has answered a question here. UNVERIFIED until the founder asks questions on the hosted site.
- The reasons page was written from the theory pages and the example coupon's result (the sign of the shear in the 45-degree ply, the compression along the fibres of the 90-degree ply, the failure index as one over the factor). It has not been reviewed by the founder.

## Consequences

- A question of why gets a short answer with its source named, and never changes a row.
- The answer is as good as the pages. A reason the pages do not hold is said to be missing; adding a section to `reasons.md` is how a gap is closed, and each section is ours to review.
- The fact sheet is the page's copy. A caller who alters it gets an answer about the altered numbers, shown to that caller alone; the run record keeps the digest of what was sent.
- A constant written in a section cannot be quoted as a number in an answer.
- Each answer is one call to the model, with the fact sheet and up to three sections as input.
- The sections are named by document and title. A customer cannot open them yet: the manual is not on the website.

## Not in this record

- A place where a customer can open a named section.
- Follow-up questions that lean on the answer before: each question is read alone.
- Questions of why about the setup check or a laminate problem.
- Finding sections by meaning, and customer documents (later phases of the plan).

## How we will know it was wrong

- The founder's live questions get answers that are wrong, or that he would not put in front of a customer.
- More than one answer in five is set aside by the number guard, or says the pages do not explain the matter, on the questions engineers ask.
- A question finds none of the sections that hold its answer because it shares no word with them, more than rarely: then the sections are found by meaning (option 5).

## Amendment 1, 2026-11-20 (the answer as the heading, the sections folded)

**Context.** In the first real-model run of the question banks (ADR-0121, run 44654876004, 2026-11-20), nine of fourteen answers of why were graded weak and one failed, all for their shape, none for a number: four long sentences of terms and symbols where one to three short ones were asked for, the heading a word ("Why") rather than the answer, and a line under it citing "Reasons behind a result, ...; Finite element theory, 7. First-ply failure" that read as the product's internals. The founder asked for answers that are "simple and fast to the point" with the details folded (2026-11-17).

**Options.** (1) Cut the model's text to three sentences on the page: a cut can drop the sentence that makes the answer true. Rejected. (2) A schema of a one-line answer and its reasons: every stored answer and the guard's tests change for the same effect as a sharper instruction. Rejected for now. (3) Ask the model for at most three sentences of at most 25 words, the first the answer on its own and a quantity named in words with its symbol beside them; show that first sentence as the heading and the rest under it; say in one short line what it rests on ("From the results and our theory pages.", or "From the results only."), and fold the sections' names under Details. Chosen. An answer not shown keeps its line naming the sections the question found, since that is then all there is to read.

**Decision.** Option 3: `ANSWER_SYSTEM` in `api/src/anisotropy_api/assistant.py`; `whyLines` (`heading`, `more`) in `lib/result-why.ts`; `whyMessage` in `components/studio/coupon-chat.tsx`, with the test ids `chat-why-answer` and `chat-why-sources`.

**Evidence.** `tests/result-why.test.ts` 7 of 7 and the browser spec of this record pass (2026-11-20); the screenshot `.local/website/screenshots/studio-why.png` shows "Ply 4 (90 degrees) fails first by tension across its fibres: σ₂ is 60.6 MPa there." as the heading, one sentence under it and the section under Details. How a real model's answers grade after the change: UNVERIFIED until the next real run.

## Amendment 2, 2026-11-20 (the heading at most nine words)

**Context.** The second real-model run (ADR-0121, run 44663842680, 2026-11-20) graded every answer of why a failure, and for one reason: the first sentence, now the heading, ran 112 to 155 characters, where a heading of the chat is 60 at most (`tests/assistant-questions/harness.ts`). The model wrote the answer and its reason in one sentence, as amendment 1 let it.

**Options.** (1) Cut the heading on the page at a comma: a cut can leave half a claim. Rejected. (2) A heading of fixed words ("The reason") over the whole answer: the heading would no longer answer (criterion 8 of the `chat-answer-quality` skill). Rejected. (3) Ask for the first sentence in at most nine words, said to be the heading, the reason in the sentences after it. Chosen; a heading over 60 characters stays a fault the check reports.

**Decision.** Option 3: `ANSWER_SYSTEM` in `api/src/anisotropy_api/assistant.py`; its test in `api/tests/test_result_answers.py`.

**Evidence.** `cd api && uv run pytest tests/test_result_answers.py` passes (2026-11-20). How long the real model's headings are after the change: UNVERIFIED until the next real run.

## Amendment 3, 2026-11-20 (where the result is read)

**Context.** In the third real-model run (ADR-0121 amendment 5), eleven of the fourteen answers of why were graded weak, nine of them for not saying where the result is read (criterion 5 of the `chat-answer-quality` skill): the line under the answer said only "From the results and our theory pages."

**Decision.** The line opens with the fact sheet's own `basis`: "Read in the gauge section. From the results and our theory pages." (`readAt` and `whyLines` in `lib/result-why.ts`). A result whose sheet holds no `basis` keeps the line as it was. No model writes it.

**Evidence.** `tests/result-why.test.ts` and the browser spec of this record pass with the new line (2026-11-20).

## Amendment 4, 2026-11-20 (the wing's theory sections are kept out of the search until the wing has a chat)

**Context.** The wing generator (ADR-0115 to ADR-0125) added 16 sections to the theory pages: the engine's Section 13 (the wing worked by hand) and 15 (spar caps and zones) with their sub-sections, and the finite element page's Section 10 (the wing in CalculiX). The search ranks a section by how few sections hold each word, so the new sections changed how every coupon question ranks: "explain why the coupon holds" no longer found "What the factor at first-ply failure and the failure index mean" among the three a model is shown, because "holds" is common in the wing's text (`api/tests/test_assistant_questions.py`, the why-answers bank). No chat answers a question about a wing yet.

**Options.** (a) Tag a section by the file its `##` heading names, as the pages already do, and search the wing's sections only when asked for by subject: the coupon's questions rank as before, and the wing's chat (step 5 of its plan) will search its own. (b) Mark the question a known gap of the search: rejected, it records a fault this change made. (c) Reword the wing's sections to avoid the coupon's words: rejected, the next section would undo it.

**Decision.** (a). A `##` heading that names a file of the wing (`wing/`, `wing_model.py`) makes it and the sections under it subject "wing"; `find` searches the others unless given `among`, and `of_subject("wing")` gives the wing's. The finite element page's list of the wing's checks moved from "Checks" into its own Section 10.6, with the wing. The design rules of a stack (engine Section 14) stay in the search: they are a laminate's, not the wing's alone.

**Evidence.** `cd api && uv run pytest tests/test_assistant_questions.py tests/test_theory.py tests/test_result_answers.py`: `52 passed, 2 skipped` (the why-answers question finds its section again, at 2.55 against 2.46 for the next); `npx tsx --test tests/assistant-questions.test.ts`: `17` passing; `cd mcp-server && uv run pytest`: `54 passed`.

## Amendment 5, 2026-11-20 (the repair's theory sections are kept out of a coupon's search until the repair has a chat; not yet confirmed by the founder)

**Context.** The repair added two sections to the engine's theory page: Section 16 (the stepped lap, ADR-0130) and Section 17 (the patch repair, [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md)). Section 17 speaks of the 0° ply and the load it carries, and with it in the search the why-answers bank's question "how come the 0 ply carries most of the load" no longer found its reason among the sections a model is shown (`api/tests/test_assistant_questions.py` failed on the branch). Section 16 had been in a coupon's search since it merged and had moved no pinned question. No chat answers a question about a repair yet.

**Options.** (a) Give the repair's sections a subject of their own by the file their `##` heading names, as amendment 4 did for the wing. (b) Reword Section 17: the next section would undo it. (c) Mark the question a known gap: it records a fault this change made.

**Decision.** (a). A `##` heading that names a file of `repair/` makes it and the sections under it subject "repair"; a coupon's question does not search them, and `of_subject("repair")` gives them to the repair's chat when it is built. Section 17's heading names `repair/`, and its first paragraph names its three files.

**Evidence.** `cd api && uv run pytest -q tests/test_assistant_questions.py tests/test_theory.py tests/test_general_answers.py tests/test_result_answers.py`: 89 passed, 3 skipped, where 1 failed before (`test_the_repairs_sections_are_read_but_kept_out_of_a_coupons_search` is new); `cd api && uv run pytest -q`: 671 passed, 172 skipped; `cd mcp-server && uv run pytest -q`: 74 passed.

## Amendment 6, 2026-11-21 (the repair's section of the finite element theory page is of the same subject; not yet confirmed by the founder)

**Context.** The solve of a repair's slice ([ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md)) added Section 18 to the engine's theory page, whose heading names `repair/solid.py`, and Section 11 to the finite element theory page, whose heading names `repair_model.py`, a file of `fea/`. Amendment 5's rule reads a heading that names a file of `repair/` only, so Section 11 and its five sub-sections would have joined a coupon's search, with a bondline's shear and peel stress and a ply's strength ratio among their words.

**Options.** (a) Read a heading that names `repair_model.py` as the repair's too, as amendment 4 reads `wing_model.py` as the wing's. (b) Leave Section 11 in a coupon's search: its words are a coupon's too, the fault amendment 5 was written for.

**Decision.** (a). A `##` heading that names a file whose path starts with `repair/` or `repair_` makes it and the sections under it subject "repair".

**Evidence.** `cd api && uv run pytest -q tests/test_theory.py tests/test_assistant_questions.py tests/test_general_answers.py tests/test_result_answers.py`, run on 2026-11-21: 89 passed, 3 skipped. `test_the_repairs_sections_are_read_but_kept_out_of_a_coupons_search` names the new sections, and the two questions it pinned to Sections 16 and 17 still find them first.

## Amendment 7, 2026-12-03 (the sections of any part read from a STEP file are kept out of a coupon's search until such a part has a chat; not yet confirmed by the founder)

**Context.** The solve of any part's surfaces ([ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md)) added Section 15 and its seven sub-sections to the finite element theory page, whose heading names `part_solve.py`. With them in a coupon's search, the why-answers bank's question "explain why the coupon holds" again no longer found "What the factor at first-ply failure and the failure index mean" among the sections a model is shown (`api/tests/test_assistant_questions.py` failed on the branch of pull request 337), the fault amendment 4 was written for: "holds" (a support holds an edge) is common in the new text. No chat answers a question about such a part yet.

**Options.** (a) Give the part agent's sections a subject of their own by the file their `##` heading names, as amendments 4 to 6 did for the wing and the repair. (b) Reword Section 15: the next section would undo it. (c) Mark the question a known gap: it records a fault this change made.

**Decision.** (a). A `##` heading that names a file whose path starts with `part/` or `part_` makes it and the sections under it subject "part"; a coupon's question does not search them, and `of_subject("part")` gives them to the chat that will answer about a part (slice 4 of the part agent).

**Evidence.** `cd api && uv run pytest -q tests/test_theory.py tests/test_assistant_questions.py tests/test_general_answers.py tests/test_result_answers.py`, run on 2026-12-03: 103 passed, 3 skipped, where the why-answers question failed before. `test_the_sections_of_a_part_read_from_a_step_file_are_read_but_kept_out_of_a_coupons_search` is new: it names the eight sections, finds the reactions' section for a question about them, and keeps two coupon questions off them.

## Amendment 8, 2026-12-04 (the sections the words find are ranked again with their meaning, in the wing's and the part's searches; decided by the founder for [ADR-0178](ADR-0178-a-searchs-sections-are-ranked-by-words-and-meaning-together-by-a-small-open-model-in-our-own-api-only-where-the-scored-questions-find-the-right-section-first-as-often-and-lose-none-of-the-first-three.md))

**Context.** The founder, 2026-12-03, on finding the shelf's sections by meaning as well as words with a small open model in our own API: "ok lets do it". A question worded with none of a section's words misses it (option 5 of this record kept a search by meaning for that).

**Decision.** `find` ranks by words as before; then, where every section searched is of `theory.MEANING_SUBJECTS` (the wing's search and the part's), `fused` ranks the sections the words found again, `2 / (60 + words rank) + 1 / (60 + meaning rank)`, the meaning read by `minishlab/potion-base-32M` inside the API (`meaning.py`). It never adds a section the words did not find, and without the model the ranking is the words'. A coupon's and a repair's search stay words alone. Which search ranks by meaning is decided by the scored questions, `api/tests/fixtures/*-reference-questions.json`, by [ADR-0178](ADR-0178-a-searchs-sections-are-ranked-by-words-and-meaning-together-by-a-small-open-model-in-our-own-api-only-where-the-scored-questions-find-the-right-section-first-as-often-and-lose-none-of-the-first-three.md)'s rule.

**Evidence.** In [ADR-0178](ADR-0178-a-searchs-sections-are-ranked-by-words-and-meaning-together-by-a-small-open-model-in-our-own-api-only-where-the-scored-questions-find-the-right-section-first-as-often-and-lose-none-of-the-first-three.md): the wing's search finds the section first for 40 of 47 questions against 38 by words, the part's 15 of 22 against 13, with none out of the first three and no pinned section changed; `cd api && uv run pytest -q tests/test_theory.py tests/test_assistant_questions.py tests/test_wings_api.py tests/test_result_answers.py tests/test_general_answers.py tests/test_meaning.py tests/test_reference_questions.py tests/test_part_reference_scores.py tests/test_part_plan_questions.py`, 2026-12-04: 187 passed, 1 skipped.

## Amendment 9, 2026-12-09 (an interface is named by the plies beside it, counted from the bottom face, and its z, with every sign kept; not yet confirmed by the founder)

**Context.** A live check of a bending strip asked for the shear at the uppermost ply interface. The answer gave the right number and named plies 1 and 2, the bottom interface: on a laminate that reads the same from both faces the two carry the same value, so the number was right by luck and the place was wrong. The answer's instructions never said how the fact sheet counts plies, and the sheet named each interface by two ply numbers alone. The finite element theory page also still listed the interlaminar shear under "Not modeled yet", although Section 8.6 has computed it from the plies' equilibrium since [ADR-0053](ADR-0053-plate-bending-by-an-mitc4-flat-shell-with-five-dofs-on-the-laminates-a-b-d-and-transverse-shear-stiffness.md) amendment 2, so a question worded "interlaminar shear" found that line before the section that answers it.

**Options.** (1) Leave the answer as it was: rejected, an unsymmetric laminate gets the wrong interface's value. (2) Map "top" and "bottom" to plies in the API before the model reads the question: rejected, it reads one wording, and a question may name an interface in many ways. (3) State the convention where the model reads it and name each interface in the facts: chosen.

**Decision.** `ANSWER_SYSTEM` (`api/src/anisotropy_api/assistant.py`) says that the sheet counts plies from the bottom face, ply 1 the bottom and the highest number the top, z measured up from the mid-plane; that an interface is named by the two plies either side of it and its z, as the sheet prints them, and is the one the question names, with one made-up example (the lowest interface of four plies); and that every value keeps its sign, a value given at two places with opposite signs given at both. The fact sheet (`fea/src/anisotropy_fea/explain.py`, `interface_words`) adds `flex_shear_<k>_where` to an interface that is "under the top ply (N)", "over the bottom ply (1)" or "at the mid-plane". The theory pages list the interlaminar normal stress and the stresses at a free edge as not modelled, and Section 8.6 says it is the interlaminar shear at each interface. A made-up unsymmetric [0/90/0/0] strip, solved by the product's path, is the page "bend-unsymmetric" of the question banks, with two questions whose interfaces carry different shear.

**Evidence.** `npx tsx --test tests/assistant-questions.test.ts`, 2026-12-09: 40 passed. `cd fea && uv run pytest -q tests -k "explain or flex or bend"`, 2026-12-09: 105 passed; `tests/test_three_point_bending.py` pins the interface words. `cd api && uv run pytest -q tests/test_theory.py tests/test_reference_questions.py tests/test_assistant_questions.py tests/test_result_answers.py tests/test_general_answers.py`: both questions find Section 8.6 first and no pinned section moves. The real model's answers to the two questions are not checked yet (UNVERIFIED).

## Amendment 10, 2026-12-13 (an answer cut short or not read where asked is set aside and asked for once more; not yet confirmed by the founder)

**Context.** A planned answer step asked for the shear at "the interface below the top ply" of a bending strip. The model answered in one sentence that trailed off with an ellipsis. It gave the strip's largest shear, which stands at another interface, and named no place. The guard kept it because the number is on the fact sheet, so the page showed a wrong value at an unnamed place as the answer. Other runs of the same plan named the asked interface and gave its value. Amendment 9's words ask the model to name the interface; nothing checked that it did.

**Options.**
- (1) Leave the guard to numbers: rejected, it cannot see a right number given for the wrong place.
- (2) Read the asked interface in the API and hand the model only that interface's values: rejected, for amendment 9's reason. It reads only the wordings the API knows, and a question may name an interface in many ways.
- (3) Check the answer against the place the question names, where the API can read that place, and ask once more with the reason when it fails: chosen. A wording the API cannot read is left to the model, as before, so the check never narrows what the model may answer.

**Decision.** `answer_guard` (`api/src/anisotropy_api/result_answers.py`) now sets an answer aside in three more cases, each marked to be asked again:
- An answer with an ellipsis was cut short.
- A question that asks for a value at a place (a place word after "at", "in", "between", "under" and the like, or "where") must get an answer that names a place, when the answer gives a number.
- A question that names exactly one interface of the sheet must get an answer that names that interface. The question may name it by its two plies, as under the top ply or over the bottom ply, at the mid-plane, or by its z. In the answer, a value of another interface stands only in a sentence that names that other interface. The sheet's interfaces are read from any `<p>_below` and `<p>_above` pair, with their z and values.

The route (`answer_result_question`, `api/src/anisotropy_api/main.py`) asks the model once more, with the set-aside answer and its reason under `refused` beside the same view, and keeps the second answer only if the guard keeps it. A number not on the sheet is not asked again. `ANSWER_SYSTEM` says never to trail off, to say where a value asked at a place is read and give the asked place's value rather than the largest elsewhere, and what `refused` means. The page (`lib/result-why.ts`, `withheldNote`) says an answer was cut short, or did not give the value where it was asked, instead of saying it held a number the results do not.

**Evidence.**
- `cd api && uv run pytest -q tests/test_result_answers.py`, 2026-12-13: 59 passed, 2 skipped (database). The tests cover the made-up unsymmetric strip of amendment 9: eight wordings of an interface, three answers that trail off, four answers read elsewhere or naming no interface, three that stand, and a value asked at a place on the tension sheet. The route asks once more and keeps the mended answer. An answer set aside twice is no answer after two calls, and a number not on the sheet is asked once.
- The API tests around the route (`test_verdict_guard`, `test_general_answers`, `test_assistant_questions`, `test_result_answers`, `test_assistant_guards`, `test_specialists`, `test_theory`): 264 passed.
- `npm test`: 1133 tests, 1132 passed, 1 skipped. `npm run typecheck` is clean.
- The real model's answers to the why-answers bank with these words are not checked yet (UNVERIFIED).

## Amendment 11, 2026-12-13 (the value asked for comes in the first sentence; an answer that gives it later stands and is asked for once more; not yet confirmed by the founder)

**Context.** On the live site a planned answer step asked a bending coupon for the largest shear through the thickness and where it stands. The answer's first sentence, which the page shows as the heading, named the place only. The value, with its two signs either side of the load, sat in the second sentence, which the page folds under Details. The customer had to open Details to see the number asked for. Amendment 9 asks for a value at two places to be given at both, and nothing said which sentence carries it.

**Options.**
- (1) Leave it: rejected. The number asked for is one tap away and easy to miss.
- (2) Show the details unfolded whenever the answer holds a number: rejected. Every answer would grow, and the heading would still not answer.
- (3) Withhold such an answer as amendment 10 does: rejected. The answer is right, so withholding it loses information when the second answer does no better.
- (4) Say in the answer's instructions that the first sentence gives the value, and ask once more when it does not, keeping the first answer unless the second mends it: chosen.

**Decision.** `ANSWER_SYSTEM` (`api/src/anisotropy_api/assistant.py`) says that when the question asks for a value, the first sentence gives it with its unit. Where the value's sign differs between two places, the first sentence gives its size and the next gives each place's value with its sign. `value_late` (`api/src/anisotropy_api/result_answers.py`) finds an answer that gives the value only after its first sentence. A question asks for a value when it asks "what is" or "how large" (and the like) of a quantity: a stress, strain, deflection, force, moment, shear, margin, ratio and so on. The answer then gives a number in a later sentence and none in its first. Coordinates, angles and the numbers that name a ply, an interface's plies, an element, a node or a step are not values. An answer that gives no value at all is not asked again, since a sheet that does not hold the value cannot be mended by asking. `answer_guard` keeps such an answer with `again` set and the reason `VALUE_LATE`. The route (`answer_result_question`, `api/src/anisotropy_api/main.py`) asks once more with it under `refused`. It shows the second answer only when that answer stands with nothing to mend; otherwise the first stands. The model is still asked at most twice.

**Evidence.**
- `cd api && uv run pytest -q tests/test_result_answers.py`, 2026-12-13: all pass, with the new tests on the made-up unsymmetric strip of amendment 9. A value late in an answer stands and is asked again; given first it is not. An answer with no value, a question asking where or why, and ply numbers or coordinates are not read as late values. The route shows a mended second answer, and keeps the first when the second is late again, cut short, or holds a number of its own.
- The API tests around the route all pass: `test_result_answers`, `test_assistant`, `test_general_answers`, `test_verdict_guard`, `test_assistant_questions`, `test_assistant_guards`, `test_specialists` (with `words.json` rewritten), `test_theory`, `test_laminate_problems` and `test_report`.
- The real model's answers to the why-answers bank with these words are not checked yet (UNVERIFIED).
