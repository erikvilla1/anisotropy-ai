# ADR-0099: The assistant answers a question about a result by reading its place with fixed patterns and looking the value up in the results the page shows

- Status: Proposed; extended by [ADR-0100](ADR-0100-a-model-reads-a-loose-question-about-a-result-into-a-fixed-request-and-the-page-looks-the-values-up-the-model-is-shown-no-result-and-writes-none.md) (where a quantity is largest, several plies at once, and a model reading loose questions into the same typed question); a question of failure is answered with the package's own first-ply failure since amendment 1; every answer about a result is said short, with the rest folded, since amendment 2; a missing place is the gauge centre, a fragment follows the question before it, what an element is gets an answer, and a statement of the failure answer back gets a yes or the two loadings, since amendment 3; the reaction, the largest displacement and the modulus are answered, a yes-or-no question opens with Yes or No, a margin of safety is said not to be worked out, and common typos are read, since amendment 4; a question of safety, airworthiness or sign-off is answered with the verdict and no Yes, with a line that the engineer decides, by [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md); a Tsai-Wu asked of a result without it says it needs f12* and where it is given, amendment 5; a question of how far a result can be trusted is answered from the run's own mesh study, value by value, and the model's limits beside it, in the part page's shape, amendment 6
- Date: 2026-11-16
- Decided by: Founder, 2026-11-16 ("ok lets start to create this awesome software, i can't wait", on building the assistant he had described the same day: "what is the stress on ply 5 at element 1212 somethng like that and the AI should also know the value of that") | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md) (the engine computes every number); [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md) (the number guard); [ADR-0055](ADR-0055-the-studio-opens-on-a-guided-chat-that-fills-the-same-form-rows-and-the-full-form-stays-one-click-away.md) (the chat reads by fixed patterns); [ADR-0066](ADR-0066-solver-results-are-compared-as-one-set-of-quantities-in-the-ply-axes-at-stated-places-and-peaks-are-reported-apart.md), amendment 2 (the probe table); [ADR-0086](ADR-0086-every-edit-is-answered-by-our-kernel-as-a-labelled-preview-from-warm-workers-and-calculix-the-mesh-study-and-the-package-stay-on-the-full-run.md) (the preview); [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md) (the model proposes rows); [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md) (the product's words); `lib/result-question.ts`, `components/studio/coupon-chat.tsx`, `components/studio/results-view.tsx`
- Area: website, assistant
- Index: The assistant answers a question about a result ("stress in ply 5 at element 120", "strain here") by reading the place with fixed patterns and looking the value up in the results the page shows; no model reads it and none writes a number (proposed; extended by ADR-0100; which ply fails first is answered with the package's own first-ply failure, amendment 1; every answer is said short with the rest folded, amendment 2; a missing place is the gauge centre, a fragment follows the question before it, what an element is gets an answer, and a statement of the failure answer back gets a yes, amendment 3; the reaction, the displacement and the modulus answered, yes or no first, the margin said not worked out, typos read, amendment 4); a Tsai-Wu asked without f12* says where f12* is given, amendment 5; how far a result can be trusted answered from its mesh study and the model's limits, amendment 6; a plan's answer step of trust answered the same way, amendment 7; a trust question in words of confidence, amendment 8; a verdict is judged at the load the question names, amendment 12; a limit read whole and in its own unit, amendment 13; the stress asked is the one answered, amendment 14; a plan's step of the first ply to fail answered with its criterion and margin, and the load's own way told from the supports' push, amendment 17; a question of another size, load, layup or material than the one solved is told which case the result is for, never answered from it, amendment 18; every answer read from a result says by code which case it was solved for, amendment 19; a number said with a half, as a factor of safety of two and a half, is read whole or asked for, never as half the load, amendment 21; every verdict and margin says which ways of failing the result checked and that no other was, amendment 23)

## Context

- The assistant column (ADR-0055, ADR-0062) reads a typed line into the setup's rows. It could not answer a question about a result: "stress in ply 5 at element 120" fell through to "Not sure what to change".
- The values are already on the page. A solved model's fields hold every ply's stress and strain in the fibre axes at every element centroid (`element.ply.stress_12`, `strain_12`, the invariants), and the probe table (ADR-0066 amendment 2) prints them for a clicked element. The viewer already knows which element was clicked.
- A model that reads a message may propose rows but writes no number of a result (ADR-0052, ADR-0088). No model has been called on the hosted site yet (ADR-0088: UNVERIFIED).
- The founder's plan for the assistant, agreed on 2026-11-16, starts with asking a result and continues with edits by tools that receive the viewer's selection.

## Options considered

1. **The page reads the question by fixed patterns and looks the value up in the fields it shows** (chosen). Works with no model and no key, answers at once, and the number is the same cell the probe table prints. It reads only the phrasings its patterns know.
2. **A model reads the question and proposes the address (element, ply, quantity); code fetches the value.** Reads any phrasing. Needs the model on and tested live first, costs a call per question, and adds nothing to the lookup itself. It can be laid over option 1 later: the typed question is the address a model would propose.
3. **An API endpoint that looks the value up in the stored fields file and writes a run record.** Needed once an assistant on the server, or an outside program, asks. For the browser it repeats a lookup the page can already do, and a preview's fields (ADR-0086) are not stored on the server.
4. **A model answers with the number in its own words.** Rejected: ADR-0001 and ADR-0052; a number typed by a model can be wrong and cannot be traced.

## Decision

- A message is a question about a result when it names a quantity (a stress or a strain, in words or by code or symbol) and a place (an element by its number, a ply, or "here"). `readResultQuestion` reads it into a typed question that holds the place and the probe table's column names, and no number. A message that opens by setting something ("make", "set", "apply") stays the setup's.
- `answerResultQuestion` reads the rows from the fields the page shows through `probeTable`: nothing is computed, converted or rounded. The page prints them as the probe table does.
- "Here" is the element clicked on the model. With none clicked, the assistant asks for one and gives no number.
- An element or a ply the model does not hold is refused with what it holds (the numbering range, the ply count). With no solved model on the page, the assistant says to run first.
- The answer says where and how the value is taken: the element's number, its centroid, the element sets it is in, the probe table's own note (centroid, no averaging, fibre axes), and "from the preview" when the fields are a preview's. One value is a sentence; more are a table.
- The viewer frames the place: the element is outlined and read out, and the model is coloured by the first quantity asked for on the ply named. "Show on the model" on an earlier answer works while the results it was read from are still the page's.
- A question changes no row and calls no service.

## As built (2026-11-16)

- `lib/result-question.ts`: `readResultQuestion`, `answerResultQuestion`, `resultSentence`, `resultUnit`, `RESULT_COLUMNS`.
- `components/studio/project-context.tsx` shares the clicked element (`picked`) and a place to frame (`place`, `showPlace`); `results-view.tsx` reports the one and follows the other; `use-coupon-run.ts` has `shownResults`, the one rule for which fields the page shows, used by the stage and the assistant.
- `components/studio/coupon-chat.tsx`: the question is read before the setup's patterns and before any model; the answer is a `values` entry; the results message gives an example question with an element and a ply of the model.
- Differences from the build plan in the learning guide of 2026-11-16: no API tool and no run record in this step (option 3 waits for the assistant on the server), no flag for a value at a grip edge, and Pressure is not read from words.

## Why (evidence)

- `npx tsx --test tests/result-question.test.ts`: 6 tests pass. They hold the answers equal to the fixture's `element.ply.stress_12`, `strain_12` and `mises` cells and to the probe table's rows, the refusals' words, and that setup messages ("make it [0/90]2s", "10 kN", "strain gauge length 50 mm") are not read as questions.
- `tests/browser/studio.spec.ts`, "the assistant answers a question about a ply's stress…": in Chromium against the recorded fixtures, the answer's cells equal the fixture's numbers as printed, the viewer shows σ₁ of ply 5 at element 125, "here" reads the clicked element, the refusals are shown, and no check or solve is called by a question.
- No evidence yet on how engineers phrase such questions; the patterns come from the founder's examples.

## Consequences

- Asking a value is available to every user with no model, on a preview and on a full run.
- The patterns are a list to maintain; a phrasing they miss gets the setup's "Not sure what to change".
- The typed question (element, ply, columns) and `answerResultQuestion` are the lookup a tool-calling assistant and an MCP server can reuse; the server-side lookup and its run record are still to build.
- The assistant column now reads the clicked element, which the edits planned next ("add a load here") need too.

## How we will know it was wrong

- An answer differs from the probe table's cell for the same element and ply: the lookup is wrong, and the tests failed to hold it.
- Engineers' real questions are mostly missed by the patterns (to be counted once messages are recorded): the model should read the address (option 2).
- A setup message is read as a question in use: the reader's rule for what a question is needs narrowing.

## Amendment 1, 2026-11-16 (a question of which ply fails is answered with the package's own first-ply failure; not yet confirmed by the founder)

**Context.** On the hosted site the founder asked "what is the the ply that fails" of a solved tension coupon and was shown "Extremes in the gauge section": the largest σ₁, σ₂ and τ₁₂ with their plies. No ply was named as the one that fails. The patterns here read a quantity and a place, so the message was no question of theirs; with a model on it went to [ADR-0100](ADR-0100-a-model-reads-a-loose-question-about-a-result-into-a-fixed-request-and-the-page-looks-the-values-up-the-model-is-shown-no-result-and-writes-none.md)'s reading, whose kinds were `values`, `extreme` and `none`, and the model chose `extreme`. The package already writes the answer (ADR-0085): per criterion the first ply to fail, its mode, element, load factor and the loading at failure, in the gauge section (ADR-0108). The founder's words on it: "didn't really tell me which is the ply that fails".

**Options.**
1. Leave it to the model and widen its instructions only. Rejected: with no model the question stays unread, and a plain wording should not cost a model call.
2. Send it to the answer in words of ADR-0102. Rejected: a model would write sentences for an answer the package already holds as values, and the answer would be withheld whenever the model's numbers drift.
3. Chosen: a third kind of question, read by fixed patterns before any model, answered with the package's own first-ply failure.

**Decision.** A message that asks which ply fails, breaks or goes first, whether the coupon fails or holds, or for the load, factor or strength ratio at first-ply failure is a question of failure (`lib/result-failure.ts`, `asksFailure`). It is read after a request for the working (ADR-0103), a question of why (ADR-0102) and a question that names a quantity, and before the setup's reading; a line that opens by setting something, a question of which criteria there are, and a run, check or file that failed are not it. The answer is `answerOf`'s (the answer card's), for the criterion the message names, else the one that governs. It is three short lines (`failureLines`): the ply as the heading ("Ply 4 (90°) fails first"), the loading with the verdict ("At 1.032 × the applied load (1.032 mm, 16740 N). The coupon holds."), and one line of labels for what it rests on (the criterion, the mode, the element, where it is read, the plies tied). Each criterion's row, where the gauge section is read and the earlier failure at a grip are folded under "Details". The first build said all of it in sentences with the table and a long note open; the founder, on seeing it: "There is too much wording ... simple and fast to the point". "Show on the model" frames the element and colours the model by that ply's failure index in that criterion. With no result, or a result solved before the answer was written, the page says so. No model writes a word of the answer and the page computes nothing (ADR-0051).

**Evidence.** `npx tsx --test tests/result-failure.test.ts`: 4 tests pass (22 wordings read, the founder's among them; 18 setup lines, value questions and software failures left alone; the three lines equal to the package's numbers of the stored result). `tests/browser/studio.spec.ts`, "with a model on, a loose question…": in Chromium the founder's wording gets the first ply to fail with no model asked. UNVERIFIED on the hosted site.

## Amendment 2, 2026-11-17 (every answer about a result is said short, the answer first, with the rest folded under "Details"; not yet confirmed by the founder)

**Context.** The founder, on the first build of amendment 1's answer (2026-11-16): "There is too much wording it looks like need it to be more simple and less AI generated, make it more trustworthy and user friendly response simple and fast to the point". That answer was cut to three lines. The other answers kept their form: a value as a sentence ("σ₁ in ply 2 (0°) at element 125 is … MPa."), an extreme as a sentence with every ply's row and a note of up to four sentences open under it, a why with a note of two sentences, the working with a note of two.

**Options.**
1. Leave the older answers as they were. Rejected: the same conversation would then answer in two voices.
2. Drop what is not the answer (how the values are taken, each ply's row, the sections). Rejected: an engineer who checks the answer needs them.
3. Chosen: one form for every answer, with the rest kept and folded.

**Decision.** An answer about a result is, in order: the answer itself as the heading; one muted line of short labels joined by " · " for what it is of (the ply, the element, the region, the plies tied, "preview" when it is one); a table only where the answer is several values; and "Details", closed, for the rest. So:
- **One value** (`valueLines`): "σ₁ = 1182 MPa", then "ply 2 (0°) · element 125". Details: the element's position and how the value is taken.
- **Several values at an element**: the table, as before. Details as above.
- **Where a quantity is largest** (`extremeLines`, [ADR-0100](ADR-0100-a-model-reads-a-loose-question-about-a-result-into-a-fixed-request-and-the-page-looks-the-values-up-the-model-is-shown-no-result-and-writes-none.md)): "Largest |τ₁₂|: −45.86 MPa", then "ply 1 (45°) · element 73 · gauge section · tied with plies 3, 6, 8". Several quantities are three columns (quantity, value, ply). Details: each ply's own extreme or each quantity's element and ties, and the count of elements read. A largest value at a grip edge keeps one open line, "At a grip edge, so it grows with a finer mesh. Ask for the gauge section.", because it is a value not to rely on.
- **Why** ([ADR-0102](ADR-0102-a-question-of-why-about-a-result-is-answered-in-words-from-the-results-fact-sheet-and-the-matching-sections-of-our-own-theory-pages-named-under-the-answer.md)): the model is asked for one to three short sentences (it was two to five), and the line under them is "Based on the results and: <sections>." or "Based on the results only.".
- **The working** ([ADR-0103](ADR-0103-the-working-behind-an-answer-is-written-by-the-fea-package-when-it-solves-and-shown-by-the-page-when-asked-no-model-writes-a-formula-or-a-number.md)): its steps are what was asked for and stay open; its note is one sentence.
No value, place or source is taken away, and nothing new is computed.

**Evidence.** `npm test`: 382 pass, 1 skipped (`tests/result-question.test.ts`, `tests/result-why.test.ts` hold the new lines equal to the stored result's numbers). The browser scenarios of ADR-0099, ADR-0100, ADR-0102 and ADR-0103 assert the headings, the labels and that the tables are hidden until "Details" is opened. No evidence yet that engineers find the short form clearer: the founder has seen one answer in it.


## Amendment 3, 2026-11-17 (the chat keeps the thread: a missing place is the gauge centre, a fragment follows the question before it, what an element is gets an answer, a comparison stress says what it is not, and a statement of the failure answer back gets a yes; not yet confirmed by the founder)

**Context.** The founder asked the hosted chat a run of questions on 2026-11-17 and asked for them to be reviewed ("analyze if these are right, if the questions are holding right if they make sense, if the output makes sense"). Every number given was the stored result's, and a hand calculation by laminate theory from the library values agreed with the page's Verification table. Five answers still did not hold:
- "what is the stress at ply 7", with nothing clicked, got "Which element?", though the page's own Verification table reads the gauge centre.
- "now in ply 5" got a question back and "sigma 1" got σ₁ of every ply: each message was read alone.
- "what does element 376 represent", asked twice, got "which result would you like?" twice.
- "von misses" got the ply's von Mises stress with no word that it is no failure measure of a composite ply.
- "does it mean that once it reaches 1 mm it got 22740 N, but for the first ply failure its 23450 N" got the "which ply fails first" card again. The statement was right, and the card showed the loading at first-ply failure without the applied loading beside it, which is what the question was about.
The criteria the review used are kept as a skill, `docs/agents/skills/chat-answer-quality/`.

**Options.**
1. Send every such message to the model. Rejected: the model is shown no result (ADR-0100), each of these has one reading the page can make itself, and a model's reading costs a call and can vary.
2. Give the model the conversation. Rejected for now: it would settle the fragments only, and only where a model is on; the page's patterns are what every visitor has.
3. A "Yes" from a model's judgement of the statement. Rejected: a wrong yes on a failure load is the worst answer the chat could give, and no model writes a number or a verdict here (ADR-0001, ADR-0051).
4. Chosen: five small rules in the page, each read by fixed patterns and answered from what the package wrote.

**Decision.**
- **A missing place is the gauge centre.** The package names the element the Verification table reads (`summary.gauge_centre`: its index, label, centre and how it was chosen, from `report.gauge_element`; null for a model with no gauge section or whose centre is in a hole). A question that names a ply or a quantity and no element is answered at the element clicked, else at that element, with the label "gauge centre" and one line, "No element was named, so this is the gauge centre. Click an element, or ask “where is it highest?”, for another place." "Here" with nothing clicked still asks, and so does a model with no gauge centre.
- **A fragment follows the question before it** (`readFollowUp`). A message made only of a ply, an element, a quantity and small words ("now in ply 5", "sigma 1", "and at element 400") takes what it leaves unsaid from the last question answered; after "where is it highest", a ply or a quantity asks where again. Any other word or number in the message and it is not a fragment, and the chat reads it only when the setup's own patterns read nothing in it, so a row is never changed by one.
- **What an element is** (`asksElement`, `describeElement`). "What does element 183 represent", "what is this element", "what is an element": the card says an element is one of the model's N four-sided pieces, where this one sits, and whether that is in the gauge section, at a grip's clamped edge or neither, with "Show on the model" and "Stress here". "It" is the element only straight after such an answer. A message with a quantity, a ply or any word outside such a question is not read as one.
- **A comparison stress says what it is not.** An answer that holds Mises, Tresca or a principal stress carries the probe table's own sentence: "Mises, Tresca and the principal stresses are for comparison, not composite failure criteria. Ask “which ply fails first?” for that." "Von misses" is read as von Mises.
- **The applied loading stands beside the loading at first-ply failure** (`appliedLoading`): "Applied: 1 mm, 22740 N." under "At 1.031 × the applied load (1.031 mm, 23450 N)", both the package's numbers. Where several loads are scaled together there is no one applied loading, and the line is left out.
- **A statement of the answer back gets "Yes" only when it can be checked by its printed numbers** (`confirmsFailure`). The message must open as a statement back ("so", "does it mean", "you mean"), every number before its word of failure must be the applied loading's as the page prints it, every number after it the loading's at first-ply failure or the factor, at least one must stand after it, a ply it names must be the one that fails or one tied with it, and it must deny nothing ("not", "already", "before"). Then the answer is "Yes" and one sentence with both loadings. Anything else gets the usual card with both loadings and no yes or no. The page reads no meaning into the words; a statement it cannot check this way is never confirmed or denied.
No number is computed in the page, and no model reads or writes any of this.

**Evidence.** `npm test`: 397 tests, 396 pass, 1 skipped (`tests/result-question.test.ts`, `tests/result-failure.test.ts`, `tests/studio-answer.test.ts` hold each rule, with the messages that must not be read as a fragment, an element question or a yes). `fea/tests/test_fields.py` holds that the package writes the gauge centre and that the page's fixtures carry the package's own; the finite element suite passes but for the three tests and one error that need Gmsh, which this container does not have (after the imported model's fixture was given the new key, `tests/test_imported.py tests/test_fields.py`: 68 passed). API: 666 passed, 1 skipped. MCP server: 39 passed. Browser suite: 50 passed; its scenario "the assistant keeps the thread" runs the founder's questions in order against the fixture. Not yet seen on the hosted site. No evidence yet that the strict yes is read often enough to matter: one question of the founder's is the only case.

## Amendment 4, 2026-11-20 (the whole result's values, yes or no, the margin, a criterion named, typos; from the first real-model run of ADR-0121)

**Context.** The first real-model run of the question banks (ADR-0121, run 44654876004) graded the answers to questions of a result. "What is the reaction force" was told the reaction is not on offer though the result card prints it; "what is the modulus" was asked back for ply stresses; "what is the margin of safety" got the failure card with no word on the margin; "is ply 2 above 1000 MPa?" got a value with no yes or no. The banks also held, as known gaps, "does it fail?" and "will the coupon hold?" answered with the ply alone, a wrong loading stated back answered with no "No", "which ply fails first by max stress" read as a table of the largest stresses, and "strss in ply 3", "wher is the max shear", "whcih ply fails first" not read with no model.

**Decision.** (1) A question of the whole result (`lib/result-summary.ts`, the route `summary`): the reaction at the grip and the largest displacement as the result prints them; the modulus is the chord modulus the test standard reduces the result to, beside laminate theory's, and a result solved under no standard says so and how to get one. A ply's or an element's value stays a lookup, and the load at failure stays the failure answer's. (2) A yes-or-no question opens with Yes or No: "does it fail?" with "No, the coupon holds" (`failureVerdict`); a loading stated back with a number that is not the result's with "No" and the loadings as they are (`contradictsFailure`); a value against a number, "is ply 2 above 1000 MPa in σ₁ at element 125?", with "Yes, 1182 MPa is above 1000 MPa" from the one value the answer gives, a shear by its size, and only in the value's own unit, since the page converts nothing (`thresholdVerdict`). (3) A margin of safety is read as a question of failure, answered with the load factor and a line that no margin is worked out here (`marginNote`): a margin computed on the page would be a number the package did not write (ADR-0001). (4) A criterion named with a word of failure asks its first ply. (5) "Strss", "stres" and the like are read as stress, a bare "shear" with an extreme as the shear stress, and "whcih", "wher", "waht", "fial", "frist" as meant, in the reading only (`spelled` in `lib/chat-route.ts`). (6) The largest σ₁ of a ply in compression everywhere is said "all in compression", so "the most tension" is not answered with a compressive number alone.

**Evidence.** The banks: 12 questions answered as the bank says where they were not, 10 of them known gaps closed, and 5 questions added; `npx tsx --test tests/assistant-questions.test.ts` passes, and the browser spec of ADR-0121 amendment 2 asks the reaction, "does it fail?", the margin and a value against 1000 MPa on the page; the studio's browser suite, 57 passed (2026-11-20). "wher is teh shear highest?" is now read by the page's own patterns, so the spec of ADR-0100 sends the model a looser wording. Every number in these answers is the package's, printed as the result prints it. What a real model's run grades: UNVERIFIED until it runs.

## Amendment 5, 2026-12-08 (a Tsai-Wu asked of a result without it says it needs f12* and where it is given; by the founder's word)

**Context.** The founder, 2026-12-08: "in abaqus or ansys or solidworks it is really hard for me to see where the 'ply faiure is at' or what is the tsai wu, where is the max stress ... in our software it is fast, easy and accurate it just tells you what you want", and "yes please start it" on four questions every kind of analysis must answer (ADR-0121 amendment 17). "Which ply fails first by tsai wu" of a coupon solved without the interaction term f12* was told "Tsai-Wu is not in this result, so the governing criterion is shown", with no word of why or how to have it.

**Decision.** `missingLine` in `lib/result-failure.ts`, used by the chat and the harness: for Tsai-Wu, "it is worked when the interaction term f12* is given under Layup and material, with every criterion or Tsai-Wu chosen"; for another criterion, the line as before. Never an f12* of the page's own (ADR-0003).

**Evidence.** `npx tsx --test tests/result-failure.test.ts`: 9 pass. The `core-questions` bank's coupon Tsai-Wu gap closed.

## Amendment 6, 2026-12-09 (a question of how far a result can be trusted is answered from the run's own mesh study and the model's limits; not yet confirmed by the founder)

**Context.** "How far can I trust these values?", "has the mesh converged?" and "how accurate is this?", asked of a coupon or plate result, were not read: the chat said what it can change. The run already holds what answers them: the plate's, the bend's and the open hole's mesh study (each value's series over its meshes, whether it settled, the error estimated left in the last), the line on a laminate thick for a shell, a deflection past the linear range, and the second solver's check. The part page answers the same question per value in one shape (ADR-0189 amendment 2, in its own pull request).

**Options.** (a) A model words the answer from the page: rejected, a model may not word a verdict or type a number (ADR-0001, ADR-0139). (b) Answer the mesh alone: rejected, a settled mesh on a model that leaves something out reads as trust the model has not earned, and a thick laminate's shell limit can outweigh every mesh. (c) The page answers from the run's own facts, in the part page's shape, the mesh first and the model's limit beside it: chosen.

**Decision.** `lib/trust-answer.ts`. `asksTrust` reads the question (trust, rely on, how accurate, the error left, the mesh converged or settled), on the chat's route `trust` (`lib/chat-route.ts`), taken only where the message edits nothing and asks no change, so "trust me, set the width to 30 mm" stays a change. `trustOf` gathers each value the run's study followed (`StudiedValue`, the part page's shape: name, where, unit, values, settled, singular, left, says) and the model's limits (`ModelLimit`: a theory limit with the share it is judged by, the second solver with its differences). `trustAnswer` says it: the heading is the study's verdict ("Every value followed has settled over 3 meshes."; to a yes-or-no question "Yes: ...", or "Yes for the mesh: ..." where the model has a limit of its own, or "No: ..." where a value has not settled), the model's limit first under it, then a line per value, then the model's and the second solver's lines. A value that keeps moving at a corner of the supports is said not settling because the model's stress there has no finite value (ADR-0108 amendment 8). A run with no study says so with the result's own line on its mesh (`readQa`) and how to ask for a study; a preview is said not known from a preview; a page with no result says to run first. Every number is the package's; the page only compares the study's own estimate with the study's own mark.

**Evidence.** `npx tsx --test tests/trust-answer.test.ts`: 6 pass. The bank `result-trust` (14 questions on a settled plate, a plate unsettled at a corner, a settled bend, an open hole settled and not, a result with no study, a shear plate and a page with no result) passes in `npx tsx --test tests/assistant-questions.test.ts`. What a real model makes of the bank's change question: UNVERIFIED until the Assistant check runs.

## Amendment 7, 2026-12-15 (a plan's answer step that asks how far the result can be trusted is answered as the chat answers it; not yet confirmed by the founder)

**Context.** A plan's last step may ask how far the values can be trusted, in the words of the plan ("How far can each of these values be trusted at this thickness?"). The plan card sent every answer step to the model's answer of a result (ADR-0144 amendment 16), which said little of the mesh study and nothing of the model's own limit; the chat, asked the same words, answers from the run's facts (amendment 6). The same question had two answers, and the weaker one was in the plan.

**Options.** (a) Keep the model's answer: rejected, it may not word a verdict (ADR-0139) and it left out the laminate thick for a shell. (b) Answer the step with the chat's own trust answer, no model: chosen. "be relied on" is now read as a question of trust too.

**Decision.** `components/studio/plan-card.tsx`: where the answer step's question `asksTrust`, the step's heading and lines are `trustAnswer(trustOf(...))` with the run's mesh line (`readQa`), the same words the chat gives; every other answer step is as before.

**Evidence.** `npx tsx --test tests/trust-answer.test.ts` (a plan's words read, a thick laminate's limit said first) with the plan and chat tests: 67 pass; the bank `result-trust` gains the question in those words (15 questions, 59 pass with the trust tests), which fails without the new reading; `npx tsc --noEmit -p .` clean. Not yet seen on the hosted site.

## Amendment 8, 2026-12-20 (a trust question asked in words of confidence; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-20: a plate statement asked how much confidence its numbers deserved. The plan's answer step asked it in those words, which the trust reader (`asksTrust`, the part planner's `TRUST_ASKED`) did not take, so the answer said only that the values had settled with the mesh, with no word on what the model leaves out.

**Options.** (a) List more phrasings: rejected, any phrasing of confidence is this question. (b) Take the word "confidence" itself: chosen; a page of results has no other confidence to ask about.

**Decision.** `lib/trust-answer.ts` TRUST and `part_planner.TRUST_ASKED` take `\bconfidence\b`.

**Evidence.** `tests/trust-answer.test.ts`, `api/tests/test_plate_layer_groups.py` (made-up phrasings; a stress question is not taken).

## Amendment 9, 2026-12-21 (a trust question asked as how close the answer comes to the true one, or whether results are good enough; not yet confirmed by the founder)

**Context.** PL6 asked for an opinion on how near a shell's answer comes to the exact solid one; PL5 asked whether a shell's results suffice for its thin floor. The first was sent to the theory pages and not answered.

**Decision.** The trust question's words (`lib/trust-answer.ts` TRUST, `part_planner.TRUST_ASKED`) also take "how close (near) ... true / exact / real / actual / three-dimensional / 3D" within one clause, and results, values, numbers, answers, solutions or a model "good / accurate / reliable / close enough". "Strong enough" and "how close is the load to the edge" are not the trust question.

**Evidence.** `npx tsx --test tests/trust-answer.test.ts`; `cd api && uv run pytest tests/test_plate_unseen_words.py`.

## Amendment 10, 2026-12-21 (values to be relied on, on the part page too; not yet confirmed by the founder)

**Context.** PL8 asked how far its results can be relied on. The chat reads that as the trust question (`lib/trust-answer.ts`); the part planner's copy of the pattern did not.

**Decision.** `part_planner.TRUST_ASKED` also reads "be, is or are relied (up)on", as the chat does.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_4.py`.

## Amendment 11, 2026-12-21 (whether the theory is good enough, or the values could be far off; not yet confirmed by the founder)

**Context.** PL10 asked whether its kind of theory suffices, in "good enough" words, or whether its values could be far from the truth. Neither the chat nor the part planner read it as the trust question.

**Decision.** The "good enough" pattern also takes theory, analysis, approach and method, and a new one reads values that could, might or may be badly, far or way off (or out, or wrong). `lib/trust-answer.ts` and `part_planner.TRUST_ASKED` alike.

**Evidence.** `npx tsx --test tests/trust-answer.test.ts`; `cd api && uv run pytest tests/test_plate_unseen_words_5.py`.

## Amendment 12, 2026-12-21 (a verdict asked at a load, a multiple of it or a safety factor; not yet confirmed by the founder)

**Context.** "Will it hold at 50 kN?" of a coupon whose first ply fails at 16.7 kN was answered "Yes, the coupon holds", the verdict at the applied load. So was "with a safety factor of 1.5", and "does it hold at twice the load?" was read as a question of scaling and answered "Yes".

**Options.** (1) Send every question that holds a number to a model. Rejected: the page already holds the answer, and a model may not write a number (ADR-0051). (2) Give the answer at the load solved and say so. Rejected: the question named another load, so its Yes or No is not that answer (criterion 1). (3) Compare the load named with the load solved, and give no Yes or No where the two are not alike (chosen).

**Decision.** `lib/asked-level.ts` reads the level a question names: a multiple of the load, a factor of safety, or a load with its unit; `lib/numbers.ts` reads the number whole ("1,200", "1 1/2"). `failureLevel` compares it with the applied value or its reaction, of the same kind of unit, and `failureVerdict` judges the load factor against it: "No, it fails at 50 kN". The line below then says its verdict is at the applied load. Where the two cannot be compared (a pressure beside a pull, nonlinear geometry, several loads) the heading is "Not compared at ...", with the load at first ply failure below. `followedAsked` leaves a question of holding or failing to this answer.

**Evidence.** `npx tsx --test tests/asked-level.test.ts tests/result-failure.test.ts`: all pass; two questions more in the `which-ply-fails` bank.

## Amendment 13, 2026-12-22 (a limit is read whole and in its own unit; not yet confirmed by the founder)

**Context.** "Is it above 2,000 MPa?" was answered against 2 MPa, and "is the strain above 0.5%?" against 0.5, so the Yes or No was wrong.

**Options.**
1. Answer nothing where the limit is not a plain number in the value's unit. Rejected: the engineer's question is plain and the conversion is exact.
2. Read the number whole and take it in the value's unit (chosen; amendment 4 converted nothing).

**Decision.** `thresholdVerdict` reads the limit with `lib/numbers.ts`. A stress may be set against another unit of stress, and a strain against percent, microstrain or millistrain; the line keeps the limit as the engineer wrote it. A limit of another quantity, or a share of another value ("half of the strength"), gets no Yes or No.

**Evidence.** `npx tsx --test tests/result-question.test.ts`.

## Amendment 14, 2026-12-22 (the stress asked is the one answered; not yet confirmed by the founder)

**Context.** "The largest compressive stress" was answered with the largest tension, and "the largest stress in the 90 degree plies" with a 0 degree ply's. The part, the wing, the repair and the joint did the same: each gave its one leading stress whatever stress, ply or step was named.

**Options.**
1. Send every such question to the model. Rejected: the values are in the result the page shows, and a page with no model would still be wrong.
2. Read what the question names with one reader, and answer with it or say it is not kept (chosen).

**Decision.** `lib/asked-stress.ts` reads the direction, the sign, the plies by number or by angle, and the step. A compression asked for is the most negative value, and is said to be none where no value is negative. An unsigned 45 is both +45 and -45; a bare number is an angle only where it is 0, 30, 45, 60 or 90. An angle the laminate does not have is refused with those it has.

**Evidence.** `npx tsx --test tests/asked-stress.test.ts tests/result-question.test.ts`.
## Amendment 15, 2026-12-22 (whether the elements or the theory suit the part is the trust question; not yet confirmed by the founder)

**Context.** A problem ended by asking whether its elements suit so thin a part, and an earlier one whether to believe the model and what error to expect. Neither was read as the trust question.

**Decision.** `TRUST` in `lib/trust-answer.ts` and `TRUST_ASKED` in the part planner also read whether shell, plate, solid or finite elements, their theory or model are adequate, suitable, valid and the like, whether something can be believed, and how large an error is.

**Evidence.** `npx tsx --test tests/trust-answer.test.ts`, `cd api && uv run pytest tests/test_plate_unseen_words_7.py`. The real-model check of the planner and draft banks: no evidence yet.

## Amendment 16, 2026-12-23 (a plate thin for a shell is told how well shell theory holds; not yet confirmed by the founder)

**Context.** Asked on the live site whether a shell model could be trusted for a thin plate, the page answered only that every value it followed had settled over its meshes. The mesh is half of that question. On a thick laminate the answer already names the theory's own error (amendment 6, ADR-0053 amendments 5 and 9); on a thin one it said nothing, though the result holds the figure that tells.

**Options.** (1) Print an error worked out from the share. Rejected as in ADR-0053 amendment 9: it reads as measured on this plate. (2) Say "thin, so fine". Rejected: it gives no size. (3) Chosen: two phrases by the share of its bending energy a laminate stores in shear through its thickness, with the size each was checked to.

**Decision.** Below a share of 0.5 % (`CLOSE_TO_SOLID`) shell theory "holds to about 1 %"; from there to the 5 % where a laminate is called thick, "to a few percent". `trustAnswer` says it in the heading with the mesh's verdict, where everything followed has settled, the deflection is in the linear range and the question is not of the mesh alone. The line under it gives the share and what the figure leaves out: edges, corners, concentrated loads, the material constants and the supports. A plate with a hole, a bend over noses, a coupon, a preview and a laminate thick for a shell keep their answers.

**Evidence.** Shell theory with this product's own shear stiffness beside exact three-dimensional elasticity, under one half sine wave of pressure, with made-up laminates and constants drawn at random (glass to stiff carbon, one to ten plies of unequal thickness):

| Set | Share | Laminates | Deflection off by | Largest in-plane stress of each kind off by |
| --- | --- | --- | --- | --- |
| Rectangular plates, plies at 0 and 90 | under 0.5 % | 312 | up to 0.05 % | up to 0.46 % |
| | 0.5 % to 3 % | 175 | up to 0.17 % | up to 2.3 % |
| | 3 % to 5 % | 44 | up to 0.25 % | up to 7.1 % |
| Long strips, plies at any angle | under 0.5 % | 1,465 | up to 0.11 % | up to 1.3 % |
| | 0.5 % to 5 % | 1,222 | up to 1.4 % | up to 1.7 %, and up to 9.3 % in the small stress along the strip |

Measured against the laminate's largest stress, every error in the strips is under 0.4 % below a share of 0.5 % and under 1.3 % up to 5 %, so the words speak of the largest ply stresses. The shear stress at mid-height, checked on the rectangular plates, is within 0.7 % up to a share of 5 %. Plates of other shapes, clamped edges and other loads: no evidence yet. `npx tsx --test tests/trust-answer.test.ts`.

## Amendment 17, 2026-12-25 (a plan's answer step of the first ply to fail is answered as the chat answers it, and a load's own way is told from the supports' push; not yet confirmed by the founder)

**Context.** The practice problems run on the live site on 2026-12-25 read every statement right and still showed three faults in the answers under a confirmed plate's plan. A step that asked for the first ply to fail by Tsai-Wu was answered with the ply and the pressure and no criterion. One that wanted a factor of safety of 1.5 got the load factor and no margin of safety. A deflection's answer said that a downward force was "pushing the plate up": the fact sheet gave the supports' push as `sense`, and gave the load only the axis it lies along.

**Options.** (1) Ask the model for the criterion and the margin in its instructions. Rejected: a sentence in the instructions is followed most of the time, and the model may write no number the fact sheet does not hold, so it could not give the margin. (2) Set aside an answer that names no criterion and ask again. Rejected: a second paid call for what the page already holds. (3) Chosen: the chat answers this question from the package's own first-ply failure with no model (amendment 1), so the step does too, as a step of trust has since amendment 7.

**Decision.** A step that asks which ply fails first and nothing more, in the words a confirmed reading or a planner writes it in, is answered by `failureStepAnswer`: the ply, the criterion and the load in the heading, then the verdict at the applied load, whether a stated factor of safety is kept with the margin at it (R / factor - 1, worked as on the part's page), and a criterion reached earlier than the one named. With nonlinear geometry, or where the mesh leaves the answer unknown, no margin is given. A criterion the result does not hold is said to be missing and is never named as the one the answer was judged by. Any other question goes on as before. In the chat, a margin asked with its factor of safety is worked too, where it was said not to be.

The fact sheet names the supports' or grip's push `reaction_sense`, and `applied_direction` says which way a plate's load runs: "along z, down onto the plate", "pressing it down (along -z)", "along -x". A result solved before this keeps `sense` in its file; the API shows it to the model under the new name.

**Evidence.** `tests/result-failure.test.ts` (both criteria, a factor kept and not kept, Tsai-Wu not in the result, nonlinear geometry, questions left as they were), `fea/tests/test_confirmed_reading.py` (a cantilever solved with its end load down and up), `api/tests/test_result_answers.py` (an older result). The deflection's answer has not been asked again of the real model.

## Amendment 18, 2026-12-27 (a question of another case than the one solved is not answered from the result shown; asked for by the founder's rule that a serious fault is fixed before anything else)

**Context.** With a coupon solved at 25 mm wide, "what is the failure load if the width is 15 mm?" was answered with the 25 mm coupon's load, 1.67 times too high, with no word of it. The readers of a result ran before anything read the size. The same held for a length, a thickness, a hole, a span, tabs, a load, a pull, a layup, a material and an element size, and for a past run.

**Options.** (1) Plan the change and answer from the new run. Left for later: it needs a model's check before it ships, and the fault is live. (2) Scale the answer where the solve is linear. Rejected: right for a load alone, and a second way to work a number on the page. (3) Chosen: fixed words that say which case the result is for and the change to say.

**Decision.** `routeMessage` keeps its order of readers. Where the reader it picks would answer from the result shown, `otherCase` (`lib/other-case.ts`) compares what the question names with what was solved: the sizes in use from the setup check, the plies of the result's own mesh, its load and its reaction, and the material. A value that differs by more than half a percent, a size changed in words ("10 % narrower"), or a condition nothing read ("if ...") makes it another case. The chat then says "This result is for a width of 25 mm" and the change to say, in words the setup's own reader reads. A model that reads questions of a result is not asked either (`modelAsksResults`); it reads the message as a change. Values stated back as solved, a threshold ("above 900 MPa") and a load in a question of failure (amendment 12) are answered as before.

**Limits.** A case named in words the rule does not know, with no "if", "instead" or size beside it, can still be answered from the result shown. The wing, repair and joint pages have readers of their own and are not changed here.

**Evidence.** `tests/other-case.test.ts` (20 wordings of another case and 16 of the case solved, then 10 of each by a reader who had not seen the code), five questions in `tests/assistant-questions/follow-ups-and-elements.json`, and `tests/browser/studio.spec.ts`. One older test expected the full load's deflection for "at half the load" on a linear plate; it now expects the new answer.

## Amendment 19, 2026-12-27 (every answer read from a result says which case it was solved for; follows the founder's rule that a serious fault is fixed before anything else)

**Context.** Amendment 18 recognises a question of another case by its words, and words run out. On ten wordings unseen by its author it missed its mark: a pull of 0.4 mm was answered with the stress at 1 mm, and four more went to the model that reads questions of a result, with nothing in the code to stop an answer from the present one.

**Options.** (1) Read more wordings. Rejected as the only guard: the next one is always missing. (2) Ask the model to name the case in its answer. Rejected: a sentence in the instructions is followed most of the time. (3) Chosen: the page itself puts the case under the answer, from the stored result.

**Decision.** An entry of the chat that is read from a result holds that result, and the one place that draws entries says under it what it was solved for: the material, layup, hole, grips and load as the package titled the run, then the width, length and thickness of its own mesh (`lib/solved-for.ts`). It stands under values, extremes, failure, why, working, trust, an element, a place, the reaction and modulus, a run's own card and a plan's answers, for a past run and an imported model too, and whoever read the question or worded the answer. The form is not read, since it may have changed. `solvedForLine` takes any page's parts, so the wing, repair and joint pages use the same line.

**Limits.** The line says which case a number is for; it does not stop the answer. That a question holding any other value is not answered at all is the next step, on the strict reader shared with the other pages (amendment 20).

**Evidence.** `tests/solved-for.test.ts` (a coupon, bending, two plates, an imported model), and `tests/browser/studio.spec.ts` (seven kinds of answer, among them one read and one worded by a model that names no case).

## Amendment 20, 2026-12-27 (a value the result was not solved with is never answered from it; follows the founder's rule that a serious fault is fixed before anything else)

**Context.** Amendment 18 let a question through unless it recognised the other case. On ten wordings unseen by its author it missed five, one of them answered with a wrong number. It also compared a past run with the material on the form, and knew none of its sizes.

**Options.** (1) Add the missed wordings. Rejected: the next one is missing too. (2) Chosen: turn the rule round, as the wing's page did (ADR-0128 amendment 5). Every number, material and word of change in a question counts as another case, save what is the result's own or on a written list of phrases that name no case.

**Decision.** `otherCase` turns on the `strict` reading of `lib/named-case.ts`. Its list holds: plies, elements, nodes, directions and components by number; the angles and the count of the result's own plies; a place; a number the answer is compared with; a number of the answer said back; how the answer is given. A length beside a pull is compared with the pull alone, so a 25 mm pull is not the 25 mm width. A load in a question of failure is compared by its own answer (amendment 12); in a question of why or of the working only the result's own load passes, within 3 %. `solvedCase` reads the width and length from the result's own mesh and its material, tabs, span and hole from its title, so a past run and an imported model are compared with themselves; what they do not say is not known, never the form's.

**Limits.** A harmless wording the list lacks is told what the result is for, and how to solve another, where it could have been answered: a refusal, not a wrong number. "The first ply to fail in compression" beside a pull is read as the way a ply fails and answered from the pull, with the case under it (amendment 19). A result whose plies differ in thickness is compared by its whole thickness.

**Evidence.** `tests/other-case.test.ts` (wordings of another case and of the case solved, and the past run and imported model beside a different form) and every question bank through the page's own readers, now given what the stored result was solved with. The author wrote these wordings; the mark on unseen ones is set by a second reader, in the register.

**As built, later the same day.** On a second set of ten unseen wordings of another case, nine got no number; the tenth, a load said as a fraction, was answered from the load solved with only the line of amendment 19 beside it. Two of ten questions about the case solved were refused. Both kinds are read now. `lib/asked-level.ts`, for every page: a share of the load in words ("two thirds of the load", "one and a half times"), a change of the load by a share or a percentage ("the load goes up by 20%"), and a movement in words ("half a millimetre"); a change of anything else is no load. A share it cannot read is another case. On the coupon page a length beside a word of movement is the pull ("the force for 1 mm of pull", "the end moves 1 mm"), while a 1 mm crack is not. The wordings are the author's; a third unseen set has not been run.

**As built, joined with amendment 21.** Numbers in words have one reader, that of amendment 21 (`readWorded`, which now reads a share alone, "three quarters", too). The guard reads a level in words as the same level in figures, so "a factor of safety of seven" is no longer passed over. A figure with no unit beside the load ("1.5 load") is asked about, not read as a multiple. "Cut in half" is the load's only where the load, or "it", is what is cut.

**As built, the verdict names its case.** On a set of unseen wordings the guard still let some through: another kind of loading asked as a yes or no got the present verdict, with only the line of amendment 19 under it to say so. A guard by wording always has a next wording, so the verdict no longer depends on one. `failureVerdict` says the loading, from the test the result itself names, and the load, its own or the one judged: "Yes, the coupon holds in tension at 1 mm, 16,220 N". A plate or an imported model has no one kind of loading and says its load alone.

**As built, every value opens with its case.** A stress, a reaction or the ply that fails first has no verdict in its heading, so the same rule is kept by a first sentence: "In tension at 1 mm, 16,220 N." (`caseSentence` in `lib/solved-for.ts`). It is made from the stored result alone and stands before every answer read from one, whoever chose or worded the answer; a verdict that says its loading and load in its heading is not told twice. An imported model followed to failure has no one load, so its answers keep only the line of amendment 19. A level the question names is read, compared and said by the reader of amendment 22.

**As built, the loading named is compared too.** "Does it hold in compression?" beside a pull got a Yes, of the pull. `lib/other-loading.ts` reads the kind of loading a question names (tension, compression, bending, shear, torsion, an impact, a repeated load, a pressure, buckling, a load across the part) and compares it with the result's own test, never with the setup, which may have changed since. Another one is told what the result is for; one the page has no run for is told so. A word of loading that says how a ply fails ("does it fail in shear?"), which stress is meant or what state a ply is in is answered as before, under the sentence that says the case. The words of the level a question of failure was read at are now taken out by the reader that read them (`withoutLevel`), so a level read is never refused for its wording, and whatever stands beside it is still another case. That reader also knows tonnes, kilograms in words, daN, an overload, an increase in load, "115 % load" and "pull it 2 mm". A mass is compared as its weight, which the answer says: "2 tonnes (19.61 kN)". Limits: a "ton" is one of three units and is not read; "is 30 kN ok?" is told what the result is for; a plate's or an imported model's result has no one loading to compare, so only the narrower rule of amendment 18 holds there.

**As built, a load per width is worked over the width.** "Does it fail at 50 kN/cm?" was answered at the load solved, because the unit was not read (register VR-428 to VR-433), and "1 kN per cm" was read as 1 kN. N/cm, kN/cm and lbf/ft are now read, and "per" is the stroke. A question of failure multiplies the load per width by the coupon's own width, from its mesh, and says so: "50 kN/cm (125 kN over the 25 mm width)". Where a part has no one width (a dog-bone, a plate, an imported model) it is not compared, and a force per anything else ("2 kN per ply") is never taken as the force alone. A question of a stress at such a load is told what the result is for.

**As built, a level beside a check, a run, a why or a question of trust.** "Check it at 3/4 of the load" was taken as a check of the setup and answered "Ready to run", and "is it ok at 0.75P?" got a Yes, of the load solved. `atLevel` in `lib/chat-route.ts` now looks at every route that compares no load. Beside a result, a level it can read is judged where a question of failure is ("The coupon holds in tension at 0.75 × the load"), and any other is told what the result is for. A check of the setup says what it judged nothing at and gives no Yes. A fraction is a share of the load ("3/4 load"), "three halves" is 1.5 on every page (it was read as half), "2 in tension" is a factor and not two inches, and a load written with a letter ("0.75P") is said back as one nothing is solved for. A question of why it fails may say the load the first ply fails at.

**Still open.** On 40 wordings unseen by any builder, model off, the guard did not meet its mark (register VR-472): 18 were right, against 12 on main, and one answer was still silent on its case, against seven. Most misses are a reply that the page cannot read the question, which the live page passes to the model. This amendment is a partial fix. "What is the margin at twice the load?" gives the right margin first and then also asks for the factor as a number. A letter is read only as a capital P after a figure ("0.75P"); another ("0.75 Pmax", "3P/4") is refused without being named.

**Added the same day: questions the result covers are answered again.** The strict reading refused some questions that name no other case. A range of loads ("1.5 to 2 times the load", in either order) is judged at its larger end, since the part has to bear all of it, and the answer also says what holds at the smaller one; before, the number written last was taken, so the repair page said "still elastic" at 120 N/mm to "3 to 1.2 times the load", where at 300 N/mm it is not. Every page reads the larger end now. Two ways a ply fails in its plane named together ("does it fail in tension or shear?") are read as each is alone. "Without the bending" of a symmetric laminate that is pulled or pushed along it is the case solved; a laminate that is not symmetric bends as it is pulled, so there the question stays refused. Asking which end of a range is meant was left out, because the two verdicts together answer the question. A push, a bend by hand, bolts and peel stay refused. Evidence: `tests/level-range.test.ts`; the 2,245 questions of the banks and the probes are answered as before. However a second multiple is joined ("300% to 120%", "3 and 1.2 times", "0.5 times the load and also at 3 times the load"), it counts, and the verdict is at the largest; a number that measures something else ("a width of 20 and 2 times the load") does not. Where the way it is joined is not read ("3 through 1.2 times", "from triple to 1.2 times"), the page gives no verdict instead of one at the number it could read. A load said to be changed ("lower the load from 3 to 1.2 times") is one load, the second, and the coupon and the plate say the first one too; only a word of change said of the load itself, right before "from", reads so, since a load that goes or is ramped from one to another passes through both. "Without the bending" beside another case ("without the bending but in shear") stays another case.

**Added the same day: "if I pull it harder" is another case.** Amendment 20 read "if I pull it" and "if it is loaded" as the case solved and took them out of the question, and nothing read the words left behind. So "does it hold if I pull it harder?", "with a notch", "at 30 degrees to the fibres" and "if the load is off centre" got a yes from the present result, which the code before refused. Now those words are the case solved only where nothing is left after them but the load or the level that was read; any other word there makes the question one of another case. A page that says no loading of its own, as a plate's, gives no verdict on "if I pull it" or "if I push it" without a level. Evidence: `tests/pulled-otherwise.test.ts`.

**Added the same day: a plate and an imported model answer only for the loading they were solved with.** Beside a plate pulled along y, "does it hold when it is pushed?" and "does it hold in bending?" got "Yes, the plate holds". A coupon says its loading by its test and a plate does not, so it is read from the result: the axis of its one load, and which way the mean forces of the solve point (`lib/plate-loading.ts`). Another kind of loading, another axis than the load's, or the load turned round is told so, as on a coupon; a plate that was pressed is still answered in bending. Reading the setup's lists instead was left out, since they may have changed since the run. Limits: with several loads the result does not say which is a pressure, so each may be, and no axis is compared; a result that kept no forces is answered as before. Evidence: `tests/plate-loading.test.ts`. What is pulled and what is pushed are both the loading only where the mean is nought beside them, as between two held ends; elsewhere the sign of the mean is, since a part beside a loaded hole is always pressed. An axis ("along x") or "the other way" names another load only where it stands right behind the load or the pulling; a support, a size, a movement or a reaction "in x" does not. Its own axis is passed over only beside one load or one moved edge, with the same sign where one is written, and with nothing left behind it: "along y off centre" is another case.

## Amendment 21, 2026-12-27 (half is half the load only where it stands alone; a fix of a wrong Yes on the live pages, not yet confirmed by the founder)

**Context.** The reader of the level a question names (amendment 12, `lib/asked-level.ts`) knew figures and the word "half". Of "does it hold with a factor of safety of two and a half?" it kept the "half" and judged at half the load: the example coupon, whose first ply fails at 1.032 times its load, was answered "Yes, the coupon holds at 0.5 × the load". Every page that judges at a level uses that reader: the coupon, the plate, the part, the wing, the joint and the repair. No part of the API reads a level this way.

**Decision.**

- "Half" is half the load only where it stands alone as the share: "half the load", "at half load", "cut by half". After a number word, a figure or "and" it belongs to that number.
- That number is read whole: "two and a half", "2 and 3/4", "one point five", "fifty kN" and "a hundred and fifty percent" are figures before the level is read (`readWorded` in `lib/numbers.ts`, which any page's reader can use). "Half again as much", "half as much again", "a load and a half" and "increased by half" are 1.5 times the load.
- Where the number can't be read ("a couple and a half times the load", "two and a half the load"), `AskedLevel.unread` holds its words. No page then says Yes or No: it says it is not compared at those words and asks for the load in figures.
- A figure right before the load with no unit ("at 1.5 load") was answered at the full load. It is now a multiple where the words make it one ("1.5 limit load", "0.9 of the load"), and is asked for otherwise, since it may be a load whose unit was left out.
- "The top half" and "break in half" name no level.

**Considered.** Refusing every "half" beside a number was simpler, but an engineer writes "a factor of safety of two and a half" often, and the number is plain. A reader for the factor alone would have left "one and a half times the load" wrong.

**Limits.** Of a range ("one and a half to two times the load") one multiple is judged, and the answer says which.

**Evidence.** `tests/asked-level.test.ts`: 172 phrases with the value each must be read as, or that the page must ask, the same for a figure beside the load, and the answer of each page for a number with a half, for half the load and for one that can't be read. Every question of the banks is answered as before, and of 34,715 sentences in the tests, the recorded plans and the practice problems no question that was answered rightly is now asked about or refused.

## Amendment 22, 2026-12-27 (the factor of safety asked for is the one answered; a fix of a wrong Yes on the live wing page, not yet confirmed by the founder)

**The fault.** On the wing, "we want a safety factor of three and a half, does it pass" got "Yes: passes", though the wing was worked at a factor of 1.5. The level was read and then dropped, since the sentence did not begin as a question. "A safety factor of three is required. Does it fail?" got a Yes to the wrong question. A tip deflection, a stress or a margin asked for at a factor in words was given at the present load.

**Decided.** A verdict is compared at the level its message names, wherever in the message it stands, and its Yes or No is that of the question's own words. Every other answer of the wing whose number is a load's says it is not worked at the level named, in figures and in words alike, before it gives a number. The tip's deflection and twist say that they are at limit load.

**Considered.** Scaling the deflection or the stress to the level asked for was left out: the page computes no result.

**Evidence.** `tests/asked-factor.test.ts`: twelve levels in figures and words, in six ways of asking for a verdict and seven of asking for a number, and thirteen plain questions that keep their answers. Every question of the banks is answered as before, but for the words "at limit load" beside a tip deflection or twist.

**Added the same day: every Yes says what it was judged at.** An unseen set found a plain "Yes" where the factor had been named in the message before, or in words no pattern knew. Chasing wordings cannot close that, so the answer carries its level instead: every Yes, No and margin of the wing's chat leaves by one function (`judgedAt` in `lib/wing-chat.ts`), which says the factor of safety and the load the wing was worked at. A factor or a load named in an earlier message, which the wing was not judged at, is said first beside the answer. A Yes thus stays true of what it says when a wording is not read. `tests/asked-factor.test.ts` asks every wing question of the banks and fails on any that judges without its factor.

**Added the same day: the coupon and the plate, and a requirement said in ordinary words.** On both pages "we need twice the load, is it ok?" got "Yes: the solve is linear", "is the coupon ok under three times the load?" got "Yes, ready to run", and "which ply fails first with a safety factor of 3?" dropped the factor. A question of holding is now read wherever in the message it stands, and compared at the level the message names; a value asked for at a factor of safety is another case, as one at a multiple of the load already was. Every Yes, No and margin of failure leaves through `judged` in `lib/result-failure.ts`, which says the load and that no factor of safety is in it. A second unseen run of the wing found that a factor of an earlier message was still not said: the tests had stated it only as "a factor of safety of 3", the words the reader knows. `lib/stated-level.ts` now serves the three pages: a level that is read is answered or said not to be judged, and a requirement that is not read ("a factor of 3 on everything", "three against failure") is told back in the engineer's own words. **Considered:** reading "a factor of 3" as a factor of safety was left out, since it may be another factor; quoting it is true either way. **Not covered:** a suggested change says the load its margins are at, but not a factor named before. `tests/asked-factor-plate.test.ts`.

**Added 2026-12-27: a load said before is always named, and an earlier level is told back in the engineer's own words.** A second unseen set, on the wing, the coupon and the plate, was not met: 50 of 60 right against 33 on `main` (mark 54), and 2 of 60 untrue with nothing said, both a load given as a figure in an earlier message ("the flange sees 40 kN", then "does it hold?"). The rule is now the other way round. A figure in a unit of force is a load whatever stands beside it, and every load of an earlier message that is not the one solved is named beside the verdict. A load told to the model ("pull it with 5 kN") is dropped only once another one told later is the one solved. A level is never restated from our reading, since "limit" was once told back as "ultimate": the answer quotes the sentence, "You said before: “…”", and gives the multiple of the applied load it compared at. Where the page can't compare it, it says what load the answer is at, which stays true for a load that may be the one solved. The wing names its gross weight and its limit load factor there.

**Limits.** The set stays recorded as not met. Some wing questions that name a load or a factor still get reference pages and no answer about the result; a few multiples and margin asks are not read. An answer of a stress or a displacement does not name an earlier load: the line of what it was solved for is PR 1041's. Loads whose unit is written another way than those tested are not found.

## Amendment 23, 2026-12-27 (every verdict and margin says what was checked; the first step of a fix of a wrong answer on the live pages, not yet confirmed by the founder)

**The fault.** "Does it fail in peel?" got "No, the coupon holds". The result judges each ply's strength in its own plane and nothing else, so it cannot say. The plate did the same, and the wing answered "No: passes the 34 cases run" to peel and to wrinkling alike. Nothing in the answer said what the verdict was of.

**Decided.** One line stands under every answer of the coupon, plate and wing pages that says holds, fails or passes, or gives a margin: "Checked: each ply's strength in the gauge section, along its fibres, across them and in in-plane shear. Not checked: any other way of failing, such as plies coming apart (delamination), peel, buckling or fatigue."

- The first half is read from the result (`lib/ways-of-failing.ts`): for a ply check the failure modes the package worked and where the answer was read, for a wing the checks its report holds and what a finite element check of the same wing adds. A wing's report or check that holds one more margin says so with no word changed on the page. The failure modes of a ply are one fixed list the package writes in every result. A way that was checked is never named as one that was not.
- The buckling of a wing's skins is worked in compression and of its webs in shear, and the line says so.
- Both the hand calculation and the finite element check work the skins between the spars only. The line says "the skins between the spars", and names the skin ahead of and behind them as not checked. A rib is named only where the wing has ribs.
- A core counts as checked in shear only where the check stands by its margin, or finds one below zero. The line names whose core it was, and leaves out the clamped root and the points where a web crosses a rib. A core the check itself says is not shown to hold is said so apart: "Not shown to hold: the core of the skins in shear."
- A part clicked on the wing, the chat and the stage use the same check, and none of them one of an earlier wing.
- Divergence, aileron reversal and flutter are speeds. No margin and no verdict of the wing holds them, so the line does not list them as checked by the verdict. It says they have their own answer, and names them as not checked where they were not worked.
- It is made by code where the verdict is: the failure card, the message after a run, the short answer under the model, a plan's answer step, a suggested change, a preview of a wing's change and the wing's stage. The working of an answer has it too, and so has every answer a model worded from a coupon's or a plate's result: no list of words tells which of a model's sentences judge, and the line is true beside any of them. The wing's chat finds a margin by how it is printed, a sign and a number, not by the word alone.

**Considered.** Reading the way of failing from the question comes next, in its own change, but a reader of words misses some. The line does not depend on the question, so it goes first. A list written by hand for each page was left out: it would go stale the first time a run checked more.

**Limits.** The answer to "does it fail in peel?" still opens with "No" until the next step; the line under it says peel was not checked. A model followed to its largest force says in its own words what its law leaves out. The Results row of the model tree ("Holds, R = ...") and the one line of a request's stage have no line, since neither answers a question. An answer kept from before this change comes back in the words it had. The repair, bonded joint and bolted joint pages have their own lines.

**Evidence.** `tests/ways-of-failing.test.ts`, and every question of the banks answered word for word as before but for the line.

## Amendment 25, 2026-12-27 (which case is asked is read from the case solved, never from the setup on the page; follows the founder's rule that a serious fault is fixed before anything else)

**Context.** `otherCase` filled what the result does not state from the setup on the page: the sizes, the plies, the material and the kind of test. A coupon solved with no hole states no hole. "Use a 6 mm hole" was said and not run, the page took the hole for the result's, and "Does it hold with the 6 mm hole?" got "Yes, the coupon holds", at a load at least twice too high. A plate with a 20 mm hole or 1 mm elements typed did the same.

**Options.** (1) Keep the setup each result was solved with beside it, and compare with that. Left out as the source: after a reload the page holds only the result, so there would be two rules. (2) Chosen: the result alone says what it was solved with, and what it does not say is not known.

**Decision.**
- `solvedCase` takes the result and nothing else. A title that names no hole says there is none, so a question of a hole, a notch or a cut-out is of another case, with a size or without. "With no hole" is then the case solved. An imported file's heading is its author's, so nothing is read from it.
- "With a hole" of a result that has one is the case solved only where the whole rest of the message is a plain question, so nothing more is said of the hole, in a later sentence either. Another hole, one near an edge, or one filled, patched, bolted or loaded, is another case, with its size or without: the hole solved is an open one at the centre.
- The element size is read from the mesh solved: a size asked is the one solved where it cuts each edge into the count of elements the mesh has. After a run that refined its mesh, that is the refined size.
- `notRun` (`lib/not-run.ts`) lists what the setup says that the result was not solved with: by the rows the result was asked with where the page holds them, else by the result's own words. It stands under every answer read from the result on the page: "The setup on the page now says a hole of 6 mm. That has not been run."
- While something was not run, "does it hold now?", "with the change" and "is it still safe?" ask of the change, and get no number.
- The change offered for a hole on a pulled coupon names the open-hole test. Said alone, the hole stays on the page and out of the run, since an unnotched test takes none.

**Limits.** A constant named in a question ("with E1 of 100 GPa"), a clamped edge or "once drilled" is still answered from the coupon solved, as before; the constants come next. After a reload a change of an own material's constant, of a plate's supports or loads, or of the element size is not listed, as the result does not state them. An imported model does not say whether it has a hole. "With 2 mm elements" is refused after a run that refined its mesh past 2 mm. Beside a hole the element size is read at the coupon's ends alone, so a size near the one solved can pass for it. The chat's own reading of "use a 6 mm hole" still sets no open-hole test; the page now says that the hole was not run.

**Evidence.** `tests/solved-case.test.ts`: 69 questions of each of four results read the same whichever of seven setups is typed, 16 questions of a hole beside results with none, the element sizes of four meshes, and the change listed with and without the rows. `tests/browser/studio.spec.ts`: a hole said, its preview refused, and six questions of it. One question of the banks, "what's the Kt at the hole?" of a coupon with no hole, is now told so without a model.

## Amendment 26, 2026-12-27 (a value asked for a part changed in words is not answered from the one solved; follows the founder's rule that a serious wrong answer that nobody notices blocks the feature; not yet confirmed by the founder)

**Context.** "What is the largest stress with weaker plies?" was answered with the stress of the coupon solved, and so were worse grips, voids, a lower E2 and a failed ply. Amendment 20 looks for words of change, and no list holds them all.

**Options.** (1) More words of change alone. Left out: each new one is found by a wrong answer. (2) Take every word the page does not know as a change. Tried, and left out: it refused 64 of 212 plain questions ("with my inputs", "using FEA"). (3) Chosen: read what a question puts after "with", "using", "when", "after" or "for", and refuse it where a word that is of neither the answer nor the case solved stands beside a thing of the part, or names a condition or a defect.

**Decision.**
- `changeSupposed` (`lib/changed-part.ts`) knows the words of an answer ("with its sign", "with the ply it is in") and of the case solved ("with the current mesh", "with the load I gave"). Another word beside plies, resin, grips, the load or another thing of the part gets no number ("with weaker plies", "with the tabs debonded"), and so does a condition or a defect ("with voids", "after ageing").
- Known words put together into another case are named: "only one ply", "lower E2", "with the top ply failed".
- A word that is only unknown stops no answer. The number is given, and the case solved stands under it (amendment 19).
- The answer says which words it could not take: "“with weaker plies” could not be read as part of a question about the case solved, so no number is given: it may describe another one."
- It is asked last, after every value is compared, of values, whys and workings on the coupon and plate pages. A question of failure keeps its own reader.

**Limits.** The class stays open: a change in a word of no list, beside no thing of the part, is answered with the case solved named under it ("in a real aircraft skin"). "The weaker plies" is read as plies of this laminate. "If I ignore the edges" is refused, as before.

**Evidence.** `tests/changed-part.test.ts`: 174 changes on three results, with three setups typed, and 172 questions of the case solved. Of 16,506 readings of the banks' questions, 9 change, of two questions about another part.
