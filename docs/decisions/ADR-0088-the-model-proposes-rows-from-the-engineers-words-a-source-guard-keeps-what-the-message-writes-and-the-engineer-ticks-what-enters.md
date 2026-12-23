# ADR-0088: The model proposes rows from the engineer's words; a source guard keeps only what the message writes, and the engineer ticks what enters

- Status: Proposed; since amendment 2 the page reads the mesh from a message itself: a written element size, and "finer" or "coarser" as half or twice the size held; since amendment 3 each stated ply's angle is a row of its own; since amendment 4 the ply thickness takes one number or one per ply row; since amendment 5 a coupon's force, travel and ply thickness are amounts, so a direction word adds no sign; since amendment 6 a part that names no value is answered in words that fit every page; since [ADR-0061](ADR-0061-a-coupon-is-stated-in-the-unit-system-the-engineer-picks-and-its-decks-stay-in-the-deck-system.md) amendment 2 a value in the other unit system is converted by the engine's constants and shown as written, not dropped; since amendment 10 a count of part of the stack ("the outer N plies") is no check on the layup; since amendment 11 a load per unit of width said in words ("for each mm") is read as one; since amendment 12 a value the message states that its card did not apply keeps the setup from being called ready to run
- Date: 2026-11-10
- Decided by: Founder, 2026-11-10 (asked how the chat should read free text, chose "Model proposes, user confirms (Recommended)": the model reads the message and proposes rows and panels, every value appears in a confirm card before it enters the model, and the engine computes every number; the plan of that day, part 6, approved; "ok sounds good continue") | Drafted by: Claude Code
- Related: `api/src/anisotropy_api/proposals.py` (`source_guard`, `unit_named`, `model_view_of_form`), `api/src/anisotropy_api/assistant.py` (`propose`, `PROPOSE_SYSTEM`, `PROPOSAL_SCHEMA`), `api/src/anisotropy_api/main.py` (`POST /v1/workspace/proposals`, `GET /v1/workspace/assistant`), `lib/proposals.ts`, `components/studio/proposal-card.tsx`, `components/studio/coupon-chat.tsx`, `components/studio/laminate-chat.tsx`, [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0048](ADR-0048-the-assistant-drives-tested-jobs-built-after-one-command-per-job-and-an-api-job.md), [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md), [ADR-0055](ADR-0055-the-studio-opens-on-a-guided-chat-that-fills-the-same-form-rows-and-the-full-form-stays-one-click-away.md), [ADR-0060](ADR-0060-the-chat-solves-laminate-problems-through-the-case-solver-with-every-value-in-its-own-unit.md), [ADR-0061](ADR-0061-a-coupon-is-stated-in-the-unit-system-the-engineer-picks-and-its-decks-stay-in-the-deck-system.md), [ADR-0087](ADR-0087-optional-physics-is-a-condition-the-engineer-calls-up-and-the-first-is-a-temperature-change-in-the-laminate-calculator-which-alone-grows-itself-to-failure.md), risk R-11
- Area: assistant

## Context

- The chats read a message with fixed patterns (`lib/studio-chat.ts` `readMessage`, `lib/laminate-chat.ts` readers). A phrase they do not know changes nothing and sends the engineer to a panel. ADR-0055 rejected a model reading messages (its option 4): "a model's reading of a number is not checkable the way a pattern is".
- The founder wants a chat that understands free wording and offers the panels asked for (ADR-0087's conditions are the first). He chose that the model proposes and the engineer confirms.
- The assistant's model writes only explanations, behind the number guard (ADR-0052). ADR-0048 lists "draft a form or spec" among the assistant's tools, not yet built.
- The Messages API constrains an answer to a JSON schema (`output_config.format`, structured outputs), and the installed SDK (anthropic 1.17.0) takes it on `beta.messages.create`.

## Options considered

1. **The model proposes, the engineer ticks** (chosen by the founder). Every value is shown with the words it came from, and only what is ticked goes in. A guard drops what the words do not hold before the engineer sees it.
2. The model fills the rows directly, with undo. Rejected: a misread number would enter the problem, and the live preview (ADR-0086) would solve it, before anyone looked.
3. Patterns only (ADR-0055 as it stood). Rejected by the founder: wording outside the patterns is lost.
4. The model returns rows and the page parses them. Rejected: the page would have to judge the model. The API owns the guard, as it owns the number guard.

## Decision

- **What the model sees.** The page offers the rows a message may fill:
  - a coupon: its choices, its numbers each in the unit of the coupon's system, the layup as a notation, and the loading as a displacement or a force;
  - a laminate: the system, the material, the constants, the layup, the ply thickness, the six loads, f12*, the temperature change and the expansions, each number with the dimension of its units; and the conditions that are off.

  The model sees those rows, the message, and the filled rows without names, notes, sources, the team's model or data. The page leaves them out and the API takes them out again (R-11). It never sees a file, a deck or a result.
- **What the model answers.** Structured outputs, one fixed schema: proposals `{key, value, unit, quote}`, conditions `{id, quote}` and an optional question. The value is as written, the unit is copied as written, and the quote is the span of the message stating them. The call is the assistant's own (ADR-0052): `beta.messages.create`, effort low, `fallbacks: "default"`. A refusal, a cut answer (`max_tokens`) or text that is not the JSON proposes nothing, with the reason.
- **The source guard** (`proposals.source_guard`), per proposal:
  - the row was offered, and is proposed once;
  - the quote is in the message;
  - a number is one the quote writes. Its sign may be read from the words ("cooled by 150" is -150), and a zero may be written "zero";
  - a written unit is in the quote, and is one the row takes;
  - a choice is one of the row's;
  - a notation is written in the quote.

  A condition must be offered and asked for in its quote. A question may hold only numbers the message holds. What fails is dropped with its reason.
- **Units.**
  - A coupon value in another unit of the coupon's own system (kN for N, GPa for MPa, cm for mm, kip for lbf, ksi for psi) is converted by an exact power of ten.
  - A value in the other system is dropped with a reason that names both systems, as the chat's switch requires (ADR-0061).
  - A laminate value keeps the unit written, and the engine converts it at solve (ADR-0060). With no unit written, the system's unit applies, as with the patterns.
- **The card.** Each kept value shows its row, its value and unit, how it was written when converted, and its quote, ticked by default. Next come the conditions, the question, and "Not taken" with each dropped proposal's reason. Apply puts the ticked values into the rows or the draft and turns ticked conditions on, opening their panels. Ignore changes nothing. Nothing enters before Apply.
- **Fallback.** With no model, or one that proposes nothing or does not answer, the page's patterns read the message as before. A model that does not answer is not asked again in that session, so a wrong setting costs one wait, not one per message. The page learns whether a model reads messages from `GET /v1/workspace/assistant`, asked once.
- **The record.** Each reading is a run record. It holds the request as received, the guard's answer, and the model's name.
- **Amends** ADR-0055 (its option 4 becomes this, with the patterns kept as the fallback), ADR-0052 (the writers gain `propose`, and the call stops on `max_tokens`), and ADR-0048 (step 3's "draft a form", for a message's rows).

## As built (2026-11-10)

- **API:**
  - `proposals.py`: the source guard, the unit reader and the model's view.
  - `assistant.py`: `Reading`, `propose` on both writers, `PROPOSE_SYSTEM` and `PROPOSAL_SCHEMA`. `_ask` takes a schema and stops on `max_tokens`.
  - `schemas.py`: `OfferedRow`, `ProposalRequest`, `ProposalResponse` and `AssistantInfo`.
  - `main.py`: the two endpoints.
- **Page:**
  - `lib/proposals.ts`: `couponOffer`, `couponRowsFrom`, `laminateOffer` and `laminateDraftFrom`.
  - `lib/studio-api.ts`: `proposeRows` and `assistantInfo`.
  - `components/studio/proposal-card.tsx`.
  - Both chats read with the model when one is on, and with the patterns otherwise. A model that fails is set aside for the session.
  - `blankOwn` moved to `lib/laminate-chat.ts`.
- **Differences from the plan:**
  - The pattern readings still apply at once with "Got it", as ADR-0055 decided, rather than through the card. They are tested and deterministic, and the card exists because a model's reading is not.
  - A coupon message that names another unit system goes to the patterns, which own the switch.
  - The plan's "°F to °C" became "°F kept as written": the laminate keeps every value in its own unit, and the engine converts.

## Why (evidence)

- `api/tests/test_proposals.py`, with a stand-in client and no model called:
  - the unit reader;
  - a good reading kept, with kN and GPa converted;
  - a laminate reading kept in °F, with a cooling read negative;
  - eleven ways a proposal is dropped, each with its reason: a quote not in the message, an invented number, a converted number, a row not offered, the other system, a unit not written, a unit of another row, a unit on a pure number, a choice not offered, a notation not written, and a word for a number;
  - a unit of another dimension;
  - a row proposed twice;
  - conditions and the question;
  - what the model sees;
  - the schema asked for;
  - a refusal, a cut answer and text that is not JSON;
  - the endpoints with the template and with the stand-in;
  - a malformed offer;
  - the run record naming the model.
- `tests/proposals.test.ts`: the offers, the rows and draft from ticked proposals, and the answer's reader.
- `tests/browser/studio.spec.ts`:
  - the coupon card, with values ticked and one unticked, and the offer's units;
  - the laminate card, with a temperature change and its condition.
  - a model that does not answer: the patterns read the message, and the model is not asked again.
- No live model was called. The quality of real readings is UNVERIFIED until the hosted assistant runs with a key, and has no evaluation set yet.

## Consequences

- **Easier:** an engineer writes the coupon or the problem in their own words and confirms what was read, with the words beside each value. A new row or condition is offered by adding it to the offer.
- **Harder:** each message costs a model call and a few seconds while a model is on. Every offered row's kind and unit must stay true to the form.
- **We now depend on** structured outputs and the model copying the engineer's words. When it does not, the guard drops the proposal and the card says why.

## How we will know it was wrong

- Engineers untick or retype values the card proposed often enough that the patterns alone would have served them as well (to be measured from run records once the hosted assistant runs).
- A value enters a problem that the engineer's words do not state. That would be a guard failure: add the case to `test_proposals.py`.

## Amendment 1, 2026-11-16 (the model names the words it could not use, each with a reason by name, and the page says why; drafted after the founder's first live message that read nothing, not yet confirmed by the founder)

**Context.** On 2026-11-16 the founder typed "same thing but make it compresion and 16 plys" on the hosted site, with the model on. Nothing in it can become a row: the product's view offers the unnotched tension coupon only (ADR-0089), a count of plies is not a layup's notation, and each message is read on its own. The model proposed nothing, the patterns read nothing, and the page answered "Not sure what to change" with three example phrases. The engineer could not tell a message that was not understood from one that was understood and cannot be entered.

**Options.** (1) Let the model write a sentence that says why. Rejected: free prose from the model would need the number guard (ADR-0052) and the product's words (ADR-0091) checked on every answer, for a sentence the page can write itself. (2) Show the guard's `dropped` list when nothing is kept. Rejected: it lists proposals the model made and the guard refused, in the guard's words; here the model proposed nothing. (3) Have the page guess from its own word lists. Rejected: the patterns already answer a hidden test spelt as the form spells it; the gap is the misspelt and the loosely worded, which only the model reads. (4) Chosen: a fourth list in the fixed schema.

**Decision.** The model's answer gains `unread`: for each change the message asks for and the model proposes nothing for, the words that ask, copied from the message, and one of three reasons by name: `not_offered` (no row or choice on offer covers it), `no_value` (it names a row on offer and writes no value the row takes), `refers_back` (it leans on an earlier message). The guard keeps a part only when its words are in the message, its reason is one of the three, and no kept proposal quotes the same words; five at most. The page writes the sentence for each reason; the model phrases nothing the engineer reads. The patterns still read first: the page lists the unread parts only when the patterns read none of the message, in place of the pointer to the next panel, and a card that holds proposals lists them under its rows. An API from before this amendment sends no list, and the page reads that as an empty one.

**As built.** `api/src/anisotropy_api/assistant.py` (`PROPOSE_SYSTEM`, `PROPOSAL_SCHEMA`), `proposals.py` (`UNREAD_REASONS`, `source_guard`), `schemas.py` (`UnreadPart`, `ProposalResponse.unread`); `lib/studio-api.ts` (`readProposalAnswer`), `lib/proposals.ts` (`unreadLines`), `components/studio/proposal-card.tsx` (`UnreadList`), and both chats (`notUsed`).

**Evidence.** `cd api && uv run pytest -q tests/test_proposals.py`: 58 passed, 1 skipped (the founder's message kept as three parts; a part outside the message, with a phrased reason, already quoted by a kept proposal, or past the fifth is left out). `npx tsx --test tests/proposals.test.ts`: 7 pass. The browser scenario "the assistant says which words it could not use and why" in `tests/browser/studio.spec.ts` passes with a stand-in model, in the product's view. The first live reading by a model: on 2026-11-16 the founder's message "chnage the lenght to 300 mm and make it 30 wide, layup [0/45/-45/90]s" on the hosted site (`claude-opus-5-5`) came back as a card of three rows, each with its quote, and was applied 3 of 3 (the founder's screenshot; not stored in the repository). Whether a real model fills `unread` as asked is UNVERIFIED: no live message has been read since this amendment.

## Amendment 2, 2026-11-16 (the mesh by talking: a written element size, and "finer" or "coarser" as half or twice the size the form holds, read by the page; not yet confirmed by the founder)

**Context.**
- On 2026-11-16 the founder drew the line between the product's sections: shapes and dimensions belong to a CAD section, and the FEA section is "you already have the model and now you want to do an analysis on it and put necessary configuration for the model such as loads, boundary conditions, mesh". The mesh is the FEA assistant's to change.
- The element size is a row, so a model already proposes it when the message writes the number ("2 mm elements"). The page's own patterns (ADR-0055) read nothing about the mesh, so with no model on the message was not understood.
- "Finer mesh" writes no number. The source guard keeps only a number the message writes, so a model can enter nothing for it and names it unread (amendment 1): the assistant answered a plain request with "names no value to enter".
- At "Who is running it?" the assistant took any message with no digit as the engineer's name. "finer mesh" and a question both became the name.

**Options.**
1. **The page reads the mesh by fixed patterns: a written size as written, and a step from the size the form holds, half for finer and twice for coarser (chosen).** No model is needed, the rule is the same every time, and the answer names the size before and after.
2. Let the model work out the new size. Rejected: the guard exists so that a model writes no number the engineer did not; a size it chose would be the first.
3. Ask "what size?" each time. Rejected for a request this plain: the engineer asked for a step, and the size before and after is shown at once, with the next message able to undo it.
4. A step that follows the model's features (elements across the width, around a hole). Left for later: it needs the mesher's own measures, and a rule per kind of coupon.

**Decision.**
- **A written size.** "2 mm elements", "element size 1.5", "mesh of 3 mm", "set the mesh to 2" set the Element size row to the number written, in the coupon's unit system (`studio-chat.readMesh`). A written size wins over a step in the same message.
- **A step.** "finer", "refine", "smaller elements", "more elements", "twice as fine", "halve the element size" give half the size the form holds (`FINER`); "coarser", "coarsen", "bigger elements", "fewer elements", "twice as coarse", "double the element size" give twice it (`COARSER`), to four figures. The assistant says both sizes: "element size 1 mm (half of 2 mm)". A message that says both ways changes nothing. With no size on the form nothing is guessed, and the assistant says to state one.
- **A question changes nothing.** A message that asks ("would a finer mesh change the answer?") is not an edit; "can you make it finer?" is a request.
- **Where it sits.** The mesh is read with the page's other patterns (`applyMessage`), so it applies at once and is listed under "Got it", as a size or a layup is. With a model on, the model reads first, as before: a written size comes back as a card to tick, and a step, which the model cannot turn into a value, is read by the page.
- **The page computes no mesh.** It sends the new size; the package meshes and the setup check judges the mesh, as for a size typed on the panel.
- **A name is not an edit or a question.** At "Who is running it?" a message is the name only when the page's patterns read nothing in it, it does not ask, it has no digit, and, on a plate read by a model, it names no region or action (ADR-0101 amendment 1).

**Evidence.**
- `npx tsx --test tests/studio-mesh.test.ts`: 4 passed. Seven wordings of a written size, in mm and in inches; seven of finer and five of coarser, each with the size before; 6.25 halves to 3.125; no size on the form gives the sentence and no row; a message with both ways, a question, "stress at element 120" and a layup change nothing of the mesh; a size and a finer mesh in one message are both read. `npm test`: 359 tests, 358 pass, 1 skipped; `npm run typecheck` clean.
- The studio browser suite: 44 passed. Two are new. With no model, "finer mesh" typed while "Who is running it?" is open answers "element size 1 mm (half of 2 mm)" and the preview is asked for with 1; "use 4 mm elements" sends 4; "would a finer mesh change the answer?" sends nothing and is not the name. With a stand-in model that returns nothing to enter, "make the mesh coarser" is sent to the model first and then read by the page as 4 mm (twice 2 mm).
- UNVERIFIED: not deployed, so not tried on the live site; whether half and twice are the steps engineers want has no evidence yet.

## Amendment 3, 2026-11-20 (one ply's angle, by its number)

**Context.** In the third real-model run of the question banks (ADR-0121 amendment 5), "change ply 3 to 30 degrees" was read into nothing: the plies were offered only as the layup's notation, which the guard keeps only when the message writes it, and the page's patterns read no single ply.

**Decision.** A coupon offers each stated ply's angle as a row of the kind `angle` (`couponOffer` in `lib/proposals.ts`), labelled "Ply 3 angle, counted from the bottom", with ", its mirror with it" in a symmetric layup. The guard keeps an angle the quoted words write, from -90 to 90, with no unit or a unit of degrees, which it drops (`_row_value` in `api/src/anisotropy_api/proposals.py`); the proposals' instructions say an angle row takes the ply's angle in degrees. With no model, the page reads "change ply 3 to 30 degrees", "ply 2 = -45°" and "ply 3 at 30°" itself (`readPlyAngle` in `lib/studio-chat.ts`), and in a symmetric layup "ply 6" of eight fills the row of ply 3. A number with a length or a force unit after it, a ply the layup does not hold and an angle outside ±90 are not read.

**Evidence.** `tests/proposals.test.ts`, `tests/studio-chat.test.ts` and `api/tests/test_proposals.py` pass (2026-11-20).

## Amendment 4, 2026-12-04 (the ply thickness by talking: one number, or one per ply row when the plies differ)

**Context.** Since [ADR-0046](ADR-0046-coupon-intake-by-an-excel-input-form.md) amendment 10 the Ply thickness row takes one thickness for every ply or one per ply row, bottom first, split by commas. The chat still offered it as one number, so the guard dropped a list as "not a number", and a laminate whose plies differ could be set up only on the form. A laminate stated in words with one ply thicker than the rest showed it.

**Options.**
1. *A row kind for a list of numbers (chosen).* The model writes one number per item, the guard holds each to the quote and to the row's unit.
2. Let the model write the list into a text row. Not chosen: the guard could then not check a number against the words or convert its unit.
3. Leave the list to the form. Not chosen: a customer who states it in words would be asked again.

**Decision.** An offered row may be of the kind `numbers` (`OfferedRow` in `api/src/anisotropy_api/schemas.py`, `lib/studio-api.ts`), a coupon's row with its unit. The coupon offers the Ply thickness as one, labelled "Ply thickness (mm)" (`couponOffer`). What it takes beyond one number goes to the model in the row's `takes`, in the plan's own words (`PLY_THICKNESS_TAKES`, the planner's `ROW_TAKES`): "one thickness for every ply, or, when the plies differ, one per ply row, bottom first, split by commas". The card shows the label alone, and a list as "Ply thickness, each ply row from the bottom" (`proposalLabel`). The guard (`_row_value`) splits the value at commas and keeps it only when every item is a number the quoted words write, in the one unit given, each converted to the row's unit as a number is; an empty item or more than 40 items drops it. The proposals' instructions say a numbers row's value is what the row takes, in its order, and that when the message gives one value to some items and another to the rest, each item's is written. Whether the count matches the ply rows stays the setup check's, as on the form.

**Evidence.**
- `api/tests/test_proposals.py`: a sentence giving every ply one thickness but the fifth is kept as seven thicknesses, one number is kept as before, metres are converted item by item, and a number the words do not write, an empty item or a semicolon are dropped with their reasons.
- `tests/proposals.test.ts`: the row is offered in mm and in inches with its `takes`, a ticked list fills the Ply thickness row, and the card names a list by its ply rows.
- The bank `coupon-setup` adds "every ply is 0.125 mm thick except the third, which is 0.25 mm" for the real model.
- The first real-model check (2026-12-05) kept the right values, but the card showed the model's instruction as the row's name ("Ply thickness: one for every ply, or one per ply row, ...: 0.15 mm"); the judge read it as the answer hedging, and a coupon stated in one sentence went from holds to fails. Hence the short label and `takes`. UNVERIFIED: the re-run.

## Amendment 5, 2026-12-05 (a coupon's force, travel and ply thickness are amounts: a direction word adds no sign)

**Context.** The coupon form takes the loading's value as a positive amount, and the test sets its direction: the grip pulls, a compression coupon is pushed, a bending nose pushes down ([ADR-0046](ADR-0046-coupon-intake-by-an-excel-input-form.md), the Value row, above 0). The proposals' instructions let the model add a minus sign that the words imply ("a cooling or a drop is a negative change"), so a real-model check read "push it down with 100 N" as a force of -100 N, which the setup check then refuses.

**Options.**
1. *Mark the row positive; the guard keeps the amount (chosen).* A minus the model read from a direction word is dropped, since the test already carries the direction; a minus the quoted words write drops the proposal with its reason. The model is told too.
2. Only tell the model. Not chosen: a model's reading can roll either way on a re-ask, and the guard is what holds.
3. Drop every negative value on the row. Not chosen: "push it down with 100 N" states 100, and the engineer would be asked again.

**Decision.** An offered row may be `positive` (`OfferedRow`, only a number or a list of numbers). The coupon offers its force, its displacement and its Ply thickness as positive (`couponOffer`). The guard (`_row_value`) keeps a negative value's amount when the quote writes the number without its minus, and drops the proposal ("is negative, and the row takes an amount: the test sets its direction") when the quote writes the minus. The instructions say a positive row takes an amount whose direction the test sets, so a direction word adds no sign. A row that is not positive keeps the sign the words give, as before (a laminate's loads and temperature change).

**Evidence.**
- `api/tests/test_proposals.py`: a force pressed down by 2 kN is kept as 2000 N and a nose lowered by 1.5 mm as 1.5 mm; "a force of -2 kN" is dropped with its reason; a row that is not positive keeps "cooled by 150" as -150; only a number or a list of numbers may be positive, and `takes` and `positive` reach the model's view.
- `tests/proposals.test.ts`: the coupon offers exactly its force, displacement and Ply thickness as positive.
- UNVERIFIED: the real-model re-run of the bank `three-point-bending`.

## Amendment 6, 2026-12-05 (the words for a part that names no value fit every page; not yet confirmed by the founder)

**Context.** Amendment 1 answered a part that names no value with "names no value to enter; state the value itself, for example a layup as [0/90]2s", written for the founder's "16 plys". The plan card (ADR-0144) shows the same words on a plate. In the real-model check of 2026-12-05 (run 47479763483), a plate sentence's "hold the left edge" was answered with that layup example, and the judge failed the answer as muddled: the example has nothing to do with an edge.

**Options.** (1) An example chosen per page. Rejected for now: `unreadLines` serves the coupon, laminate and plate chats and the plan card, none of which passes its page, and a wrong example misleads more than none. (2) Words that fit every page with no example (chosen): "says what to change but not what to set it to; say that too".

**Decision.** `UNREAD_WORDS.no_value` in `lib/proposals.ts` is "says what to change but not what to set it to; say that too". The reason's name and when the model gives it are unchanged.

**Evidence.** `npx tsx --test tests/proposals.test.ts` and the assistant-question checks pass (2026-12-05); the browser scenario of amendment 1 reads the new words.

## Amendment 7, 2026-12-09 (a layup kept is one the page applies: one whole layup, brackets or none; a stack listed whole is not mirrored; a stated ply count is a check; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09, from a statement that listed its plies bottom first ("0, 90, ..."). The guard kept any notation written in the quote, and the page applied only bracketed notation, so the layup it kept was refused at Apply; the chat then looped. The model also proposed "Symmetric: yes" for a stack listed whole, which would have mirrored it into twice the plies.

**Options.** (1) Tell the model to write brackets. Rejected: a rule the model may miss, and the engineer wrote no brackets. (2) Read a layup the same way in the guard and on both pages, as the setup's tools already read it (`setup_tools.layup_parts`, brackets optional), and keep only what reads whole (chosen). For the mirror: (a) trust the model; (b) keep "Symmetric: yes" only where its quote says the stack is mirrored ("symmetric", "mirrored", a notation ending in s), and apply a layup after the Symmetric row so its own mirror wins (chosen).

**Decision.** `_row_value` keeps a notation only where `layup_parts` reads it whole; `_across_rows` drops a "Symmetric: yes" whose quote says no mirror, a layup that builds another count of plies than the message states ("seven plies", "a 16-ply laminate", `plies_stated`), and one that lists more plies than the form's ply rows. The coupon page reads a kept layup with `parseWrittenLayup` (`lib/studio-chat.ts`), the laminate page with `expandLayup`, which now reads a typeset minus as the API does. The layup row tells the model what it takes (`LAYUP_TAKES`).

**Evidence.** `tests/fixtures/layups/written.json`, a table of layups as a model may write them, read by `api/tests/test_proposals.py` (the guard's reader) and by `tests/proposals.test.ts` (both pages), plus a property over 200 made-up stacks written five ways each: passed. The table found the laminate page's typeset minus. No real-model evidence yet.

## Amendment 8, 2026-12-09 (a coupon's force written per unit of width is made the total with the width, and said so; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09: "a load of N newtons per millimetre of width" was read as a force of N newtons, a width's worth too small. The guard keeps a number the quote writes, and the planner's check takes a force whose unit is written right after the number; "4 N per mm" writes "4 N".

**Options.** (1) Drop a per-width load and ask for the total. Rejected as the only rule: the engineer stated the load as the problem states it. (2) Read it as a line load, and make the total with the width the message gives, or else the coupon's own, saying both (chosen); with no width, drop it and say why.

**Decision.** `line_load_unit`, `line_load_after` and `line_load_total` in `api/src/anisotropy_api/proposals.py`. The guard keeps a coupon force given as a line load, by the unit the model gives or the one the quote writes after the number, as the total, with `written_unit` the line load's and `across` the width; the card says "written 4 N/mm across the 30 mm width". `setup_tools._row_change` takes a line load for Value under force loading, times the coupon's width, and its line says both. The planner's `units_beside` reads "4 N per mm" as N/mm, so a step that gives it in N is refused with what the sentence writes, and one that gives it with its unit is kept. The force row tells the model what it takes (`FORCE_TAKES`).

**Evidence.** `api/tests/test_proposals.py::test_a_force_written_per_unit_of_width_is_kept_as_the_total_across_the_width_given_or_held`, `api/tests/test_setup_tools.py::test_a_load_per_unit_of_width_is_the_force_across_the_coupons_width`, `api/tests/test_planner.py::test_a_load_per_unit_of_width_is_given_as_written_never_as_the_force_it_starts_with`: passed. No real-model evidence yet.

## Amendment 9, 2026-12-09 (a total thickness split over the plies, the chat's own question carried, ply angles counted from another axis turned or asked, and a plate offered by its kind; not yet confirmed by the founder)

**Context.** Found when the product's AI was given a customer-style statement of a laminated plate on the live site, 2026-12-09. Four things went wrong that a guard of rows decides. (1) The statement gave the laminate's total thickness over plies of equal thickness; the Ply thickness row takes one ply's, so nothing was proposed. (2) The chat then asked which total thickness to use, and the engineer answered with a bare length; each message is read on its own, so the model asked back which dimension it was. (3) The statement counted its ply angles from its own x axis ("0 along x"); the page counts from y, the length ([ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md)), and the layup was proposed as written, which turns every ply of an unsymmetric stack by 90 degrees without a word. (4) On a tension coupon the Test row did not offer the plate, although the tree does, so a plate stated in words stayed a tension coupon.

**Options.** For (1): ask for one ply's thickness (rejected: the engineer stated the total, as problems state it); split the total over the plies the layup builds, saying so (chosen). For (2): send the question back joined to the message, as the planner does (rejected: the guard would then take the model's own words as the engineer's quote); send the question beside the message as `asked`, quotes still from the message (chosen). For (3): copy as written (rejected: silent and wrong for any stack that is not symmetric about 45 degrees); always turn (rejected: a coupon's "[0/90]s" counts from the load by the usual convention); turn only where the message names the axis its angles count from, and ask where the message sets its own x and y and names none (chosen). For (4): offer the plate in the Test row wherever the tree offers it, and read the message again once the plate is applied, so its supports and loads find the plate's edges and face (chosen); offer the plate's regions on a coupon (rejected: the plate's instructions would then be given for every coupon message).

**Decision.** In `api/src/anisotropy_api/proposals.py`, after the rows of amendments 7 and 8:
- `thickness_is_total` keeps a ply thickness as the laminate's total where its quoted words call it the whole stack's (`TOTAL_THICKNESS`: "total thickness", "h =", "a 2 mm thick laminate") and not one ply's (`ONE_PLY`); or where they call it neither and the clause of the message they stand in does ("the laminate is 2 mm thick in total" with "2 mm thick" quoted, `_clause_of`: between full stops, semicolons, commas and lines); or where none of these say and the chat's own question asked first for the total. The total is split over the plies the layup beside it builds, else the coupon's layup, else the count the message states; a count the layup does not build, or none, drops it with the reason. The proposal carries `over_plies`, and the card says "written 2 mm, the total over 8 plies of equal thickness". The quotient is kept to 1e-9 of the row's unit.
- `ProposalRequest.asked` carries the question the last card asked; the model is told the message answers it (`PROPOSE_SYSTEM`).
- `angle_reference` reads the axis a message counts its angles from ("0 along x", "angles measured from the x axis", "0 along the length"); a message whose x runs along the length has its axes turned. Angles from x (the layup and each ply row) are turned by `turned_from_x` (the angle less 90 degrees, in (-90, 90]), the proposal carries `from_axis`, and the card says "your angles count from x (written [0/45/90]); this page counts them from y, along the length, so each turns by 90°: 0 becomes 90". From both axes they are dropped; where the message sets its own axes (`OWN_AXES`) and names no reference, they are dropped and the card asks which axis. The page's own patterns read the same words the same way (`lib/angle-axis.ts`, `readMessage`).
- The Test row offers the plate wherever plates are (`couponOffer`'s third argument), with what it takes (`TEST_TAKES`). Applied, the coupon becomes a plate as the tree's Plate makes it (`asPlate`), and the message is read again on the plate (`readOnPlate` in `components/studio/coupon-chat.tsx`); rows the plate already holds are left off that card (`alreadySet`). On the card that makes the plate, the words a coupon has no place for say they are read again once the plate is applied (`plateLater`), not that they cannot be set.
- The FEA page names the plate among what a coupon's page sets up: the coupon kind's words the model reads before anything is set up (`KIND_WORDS` in `api/src/anisotropy_api/general_answers.py`, [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md)) and the kind's line on the page (`FEA_KINDS` in `lib/workspaces.ts`). Before, the model read "coupon" alone and answered that plates were not offered.
- A ply's properties through the thickness that the model could not set (E3, ν13, ν23) are said to be unused, "each ply is taken in plane stress", in place of "not something you can set here yet" (`unreadLines`).

**Evidence.** `api/tests/test_proposal_thickness_and_angles.py`: 40 passed, among them a property over 200 random unsymmetric stacks: the turned layup's A, B and D matrices equal those of the stated fibres to 1e-12, and a silent copy differs on more than 150 of them. `tests/proposals.test.ts` and `tests/angle-axis.test.ts` (the same table of axes as the API's): passed. Bank `plate`: six made-up questions. Whole API suite: 2011 passed, 428 skipped (no test database). No real-model evidence yet. Each row's words must fit the API's limit on them (`ShortText`, 200 characters), or the API refuses the whole request: `tests/proposals.test.ts` checks every row offered for every test a coupon can be, and on a laminate, against the limit read from `schemas.py`.

## Amendment 10, 2026-12-13 (a count of part of the stack is no check on the layup; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-13, from a problem stated whole whose plies had two thicknesses: the message listed every ply's angle and gave the thickness of the thin plies as a group ("the outer N plies are ... mm each"). Amendment 7's check read that group's N as the laminate's count of plies, so the right layup was dropped ("the layup builds M plies and the message says N") and the chat asked for a layup the message had already given.

**Options.** (1) Drop the check. Rejected: it still catches a half read as the whole, or a whole mirrored again. (2) Ask the model which count is the laminate's. Rejected: a count is a word the page can read, and the guard decides nothing by the model's word. (3) Read only a count of the whole laminate as one: a word before the count that picks some plies out (outer, inner, middle, top, bottom, first, last, other, remaining, ...), or words after it that place them or give them one angle ("on each face", "nearest the core", "at 45 degrees", "of ±45"), make it a count of part of the stack, which checks nothing (chosen). "8 plies at 0.125 mm each" is still the laminate's count: a thickness after "at" is no angle.

**Decision.** `plies_stated` (`api/src/anisotropy_api/proposals.py`) skips a count with `PART_BEFORE` in the words just before it or `PART_AFTER` just after it. The check of amendment 7 and the split of a total thickness over the plies (amendment 9) read the same count, so both change together. A count skipped is a check not made: nothing is refused that was kept before.

**Evidence.** `api/tests/test_proposals.py`: the counts a message states, with nine made-up counts of part of a stack, and a seven-ply layup kept beside "the outer six plies are 0.2 mm each" while "a laminate of eight plies" beside it still drops it; the files that use the guard: 449 passed. Bank `coupon-setup`: one made-up question, a count of part of the stack beside a layup listed whole. No real-model evidence yet: the model's words are unchanged, only the guard's.

## Amendment 11, 2026-12-13 (a load per unit of width said in words is read as one; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-13, from a bending problem stated whole: its load was written as a force "for every millimetre" of the specimen's width. Amendment 8 reads a line load written "N/mm", "N per mm" or "N per unit of width", so the row reader's model gave the unit as written and the source guard refused it as "not a unit the engine knows". The stated load was left out, and the run used the form's default loading.

**Options.**
1. *Have the model convert the unit.* Rejected: the model never converts (ADR-0144, step 4); a value and its unit are copied as written.
2. *Read the unit by what its words mean (chosen).* "for every", "for each", "every", "each" and "a" between a force and a length say the same as "per", as the page already read "a" and "each".

**Decision.** Option 2. `line_load_unit` (`api/src/anisotropy_api/proposals.py`) reads a force, then "/", "per", "for every", "for each", "every", "each" or "a", then a length, as a load per unit of width; the planner's unit reader (`units_beside`) uses the same function. The page's own reader (`forceOf`, `lib/studio-chat.ts`) takes "for every" and "for each" too. A word after them that is not a length ("each side", "an hour") is no line load.

**Evidence.**
- `api/tests/test_proposals.py`: five wordings read as a force and a length, five that are not refused, and a made-up strip whose force is written "for each millimetre of its width" kept as the total across its width.
- `tests/studio-chat.test.ts`: three wordings each read as 60 N across a 30 mm width.

## Amendment 12, 2026-12-13 (a value the message states that its card did not apply keeps the setup from being called ready to run; not yet confirmed by the founder)

**Context.** This was found on the live site on 2026-12-13, from a bending problem stated whole. The card read every row but the load and listed the load under "Not applied", folded under the card. After Apply all, every check passed and the chat said "Ready to run", and so did the line under the project's name. The run used the form's default nose travel, a load the engineer never chose, and nothing on the page said so after the card.

**Options.**
1. *Leave the card's "Not applied" list as the only word on it.* Rejected: it is folded, and the next line the engineer reads says the opposite.
2. *Refuse to run while a stated value is unset.* Rejected: the engineer may mean to run at the setup's own value, and the page never blocks a run the checks pass.
3. *Keep what the card did not apply beside the setup, and say it where the page would say ready (chosen).* A run stays one click away, under words that say what it runs with.

**Decision.** Option 3, in `lib/stated-unset.ts`:
- `statedUnset` keeps each row the guard refused that the applied rows do not set, with why and the rows it would have set as they stood. A force or a travel sets the loading's kind and amount, and a layup sets the ply rows. A layup the page could not read is kept too.
- A row the message never stated is not kept: one not on offer, one proposed twice, or one whose quote does not say what the model read into it (the stack's mirror). A quote not found word for word in the message is kept, since a model may have paraphrased a stated value.
- `stillUnset` drops one once any of its rows changes, in the model tree or by a later message.

The run hook keeps the list (`unset`, `use-coupon-run.ts`), and a new coupon clears it. While one stands and the checks pass:
- the chat's check is titled "One value from your message is not set" (`checkTitle`);
- the check lists each value with why, and says a run uses the setup's own value there;
- its first button opens where the value is set ("Set load"), and the run button reads "Run without it";
- the line under the project's name says "Set the load your message states first: a run now uses the setup's own." (`ProjectStatus`, `fea-workspace.tsx`).

**Evidence.**
- `npx tsx --test tests/stated-unset.test.ts`: 6 passed. It covers what is kept and what is not, a mirror ticked alone, the release on a changed row, the names, and the titles.
- `tests/browser/studio.spec.ts`, "a load the message states and its card does not apply …", run on `next dev` in Chromium: passed. A made-up card leaves its load unapplied: the check passes but is not called ready, and the line under the name says so. Said again in words the reader takes, the load is set and the setup is ready to run.
- `npm test`: 1139 tests, 1138 passed, 1 skipped. `npm run typecheck` is clean.

## Amendment 13, 2026-12-15 (a plan's layup step turns angles counted from x as the chat's rows do; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-15, by a cross-ply plate whose ply angles were counted from x. Amendment 9 turns ply angles counted from x into the page's count from y (the length) for the rows the chat proposes. A plan's layup step (ADR-0144 amendment 5) copied the layup as written and never turned it. So the plate was laid up a quarter turn round: each ply's fibres lay across the direction stated, and the stresses along x and y were read on the wrong plies' directions. The deflection of a square cross-ply plate does not change under that turn, so only the stresses showed it.

**Options.**
1. *Tell the model to turn the angles itself.* Rejected: a model writes no number (ADR-0001), and the step quotes the layup as written.
2. *The server turns a layup counted from x, and the step says so in its line and its working, as a worked-out value is shown (ADR-0207) (chosen).* It uses the same reading as the chat (`proposals.angle_reference`, `_turn_layup`). A sentence that counts the angles from both x and y is refused with that reason. A sentence that counts them from the length, or names no axis, keeps the layup as written, as before.

**Decision.** Option 2, in `planner.check_plan`'s layup step. It applies to a coupon's plan as to a plate's: both pages count from y.

**Evidence.** `api/tests/test_planner_layup_axis.py`, all made-up statements. With "0 along x", [0/45/-45/90]s is planned as [90/-45/45/0]s, and the step's line and working say so. "Angles from the x axis" on a coupon turns too. "0 along the length", and no axis named, keep the layup as written. A sentence naming both axes is refused. Three of the four fail without the change. The planner, orchestrator and bank tests pass (402).

## Amendment 14, 2026-12-18 (a ply named by its angle in a plan's answer step is named in the page's count when the sentence counts from x; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-17: a plan turned a layup counted from x into the page's count from y (amendment 13), and then its answer step asked for a stress "in the upper 90 ply", the angle still counted from x. The reader of the result counts ply angles from y, as the page does, so it read the top ply, whose fibres run the other way. Every other value of that case was right.

**Options.** (a) Tell the planner to name plies by number: rejected alone, the model names a ply as the sentence does, and a sentence names it by angle. (b) Read the answer's angles from x in the reader: rejected, the reader sees the page's plies and has no sentence. (c) The planner turns each ply the answer step names by an angle of the sentence's layup into the page's count, the angle as written kept beside it: chosen, as the layup step itself is turned and says so.

**Decision.** `planner.turned_ply_angles` and `layup_angles`. In a sentence that counts angles from x (`angle_reference`), an answer step's "<angle> ply", "<angle>° plies" or "<angle> layer" is written "<page angle> ply (<angle> counted from x)", the question the card shows and the reader reads. Only a number that is an angle of a layup the sentence writes in brackets is turned, so "the outer 2 plies" still counts plies. A sentence counting from y, or naming no axis, keeps the question as written.

**Evidence.** `cd api && uv run pytest tests/test_planner_layup_axis.py`: 5 pass, the new test on made-up statements ("the lower 45 ply" becomes "the lower -45 ply (45 counted from x)"; a count of plies stays; from the length or no axis, kept as written). The planner, orchestrator and proposal tests pass (534). What the reader makes of the turned words on the hosted site: not yet seen.


## Amendment 15, 2026-12-19 (a layup given ply by ply as the axis each ply's fibres run along is read by the server)

**Context.** A plate's statement may give its layup as the direction of each ply's fibres in its own x and y, as a list of words or as a table's column, with no angles at all. A layup step had to copy a bracket or a list of angles as written, so the planner had nothing it could copy: on an unseen plate it fell back to a question back written in angles, which the check refused as numbers the sentence does not write, and the stage stopped with no question shown. On another it asked which of x and y is the length, which the statement could not answer.

**Options.** (a) Let the model write the angles: a number the sentence does not write, the very thing the checks refuse (ADR-0144). (b) Ask the engineer for angles: the words already say it. (c) The server reads the words: the layup step copies the words or the table as written, and `proposals.fibre_layup` reads each ply's axis bottom first, turned into the page's count from y (fibres along the page's x at 90, along its y at 0), the sentence's x and y being the plate's own unless it says its x runs along the length.

**Decision.** (c). A list is read when its words are only axes and their separators ("parallel to y, parallel to x", "x-direction, y-direction"); a table when one column's head names the fibres or their direction and every cell of it is x or y. The list is bottom first when its words or the words just before say so, reversed when they say it starts at the top, and refused with a reason when they say neither and the order matters (a list that reads the same both ways needs no face). The step's line shows the words and how they were read, briefly ("read bottom first: along x is 90, along y is 0, counted from the length"); a table is named as the table's fibre column, never shown raw on the card (after the first real-model check, 2026-12-19). The coupon-plate planner and the layup agent's words say so, and that the sentence's x and y are never asked about.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py`: made-up lists and tables read into the page's angles, top-first lists turned, an unordered unsymmetric list refused, words that are no ply list left to the layup reader. The planner bank holds the questions (`tests/assistant-questions/planner.json`). What a real model makes of the new words: not yet seen; the bank's real-model run is owed.

## Amendment 16, 2026-12-20 (a cross-ply layup said by its outer and inner plies; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-20: a four-ply panel was stated by its "two outside layers" with their fibres across the width and its "two inside layers" with theirs along the length. Amendment 15 reads a ply-by-ply list or a table's column of axes, not groups, so neither page could read the layup and the part page asked for it.

**Options.** (a) Let the model write the angles: rejected, a layup's angles are the server's to read (amendment 15). (b) Read groups: one outer and one inner group, each with its count (or the count from a total the words give, "a four-layer laminate") and one direction, along x or y or along (or across, spanning) the plate's width or length: chosen. The outer plies split evenly over the two faces, so the layup is symmetric by its words. (c) Ask every time: rejected, the words are complete.

**Decision.** `proposals._group_layup`, tried first in `fibre_layup` when the words are no table. The width is the page's x (90), the length its y (0), whatever the sentence calls its axes; an axis word turns with the sentence's x as in amendment 15. It refuses, with the reason, groups with no count and no total, counts that disagree with the total, an odd number of outer plies, and a group whose fibres are not said along one axis or size. The coupon-plate layup specialist says such words are copied whole as the layup step's value.

**Evidence.** `api/tests/test_plate_layer_groups.py`, made-up statements: groups by size and by axis, counts from a total, a sentence whose x runs along the length, every refusal, and a plate plan whose layup step copies the groups. What a real model makes of the bank's new question: UNVERIFIED until the Assistant check runs.

## Amendment 17, 2026-12-21 (0 degrees named by a side's size, and a layup one ply to a line; not yet confirmed by the founder)

**Context.** An unseen plate (PL6, live 5abf198c) named its 0 degrees by the length of one side, having given that length an axis. No reader took the side's size as an axis, so the layup was entered as counted from y, the page's own count, and the plate was built with its plies turned. A second plate (PL5) listed its plies one to a line, each with its fibre axis and its own thickness; the plate page's fibre reader took a word list or a table, not lines with thicknesses.

**Decision.** `proposals.angle_reference` also reads 0 degrees named by a side's or an edge's size ("0 is parallel to the 30 in side", "0 runs along the 400 mm edge") when the message gives that size an axis ("30 in along x", "x runs along its 600 mm edge"); a size no axis is given names none. `proposals.plies_by_line` reads a layup written one ply to a line (or between semicolons), each line its fibre axis and, on every line or on none, its own thickness in mm or in; `fibre_layup` takes its axes, so the plate page reads such a list as it reads a table.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words.py`: made-up statements, the layup counted from the 30 in side turned to the page's count; a list of three plies by line read bottom first.

## Amendment 18, 2026-12-21 (an axis letter given first to a side's size; not yet confirmed by the founder)

**Context.** PL7 named its axes letter first, each for a side's size, and named 0 degrees as a direction lying along one of those sides. Neither form was read by amendment 17, so the layup's reference axis was unknown.

**Decision.** `proposals._SIZE_AXIS` also reads an axis letter followed by for, names, denotes, marks or is, then a size and direction, side, edge, span or dimension. `_SIDE_REFERENCE` also takes "direction", "axis" or "fibre direction" after 0 degrees and "lying" or "pointing" before along.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_4.py`.

## Amendment 19, 2026-12-21 (plies numbered in groups; 0 degree plies running lengthwise; not yet confirmed by the founder)

**Context.** PL9 gave its layup as groups of numbered plies, each group's fibres named by one of the two side lengths, and said which ply is lowest. No reader took it, so a plan could not set the layup. PL10 named 0 degrees as the plies running lengthwise, which the angle reference did not read; and a reference named by the page's length was turned with the message's own axes where the message's x runs along the length.

**Decision.** `proposals.fibre_layup` reads numbered groups (`_NUMBERED`): fibres along x, y, a side by its size, or the long or short side (by the sizes the message gives along x and y, now also as a size with its axis in brackets). The numbers must be 1 to n, each once; ply 1 is the bottom where the words say so (or the top, read reversed), and the face must be said unless the stack reads the same both ways. `angle_reference` reads 0 degree plies or fibres running lengthwise or widthwise (`_LENGTHWISE`), and turns only the message's own x and y where its x runs along the length, never the page's length or width.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_5.py`.

## Amendment 20, 2026-12-21 (the angle said as the one between the fibres and an axis; not yet confirmed by the founder)

**Context.** PL11 said its ply angle is the one between the fibres and its x axis. `angle_reference` read only "from", "relative to" or "with respect to" an axis, so the form reader asked which axis the angles count from although the words said it.

**Decision.** `_REFERENCE` also reads an angle said to be between the fibres (or fibre direction) and an axis, either named first.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_6.py`.

## Amendment 21, 2026-12-22 (the outside plies and the one between; not yet confirmed by the founder)

**Context.** A layup told as a pair of outside layers with one more between was no layup to `_group_layup`: the place of the inner ply stood after its noun, and its count was only the singular. A line of one ply's constants was also read as the laminate's total.

**Decision.** `_GROUP` reads a ply's place after its noun as well (between, in the middle, on the outside), a single ply named with no count is one, and a count of one is never the laminate's total.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_7.py`. The real-model check of the planner and draft banks: no evidence yet.
## Amendment 22, 2026-12-22 (0 degrees along the load is the way the load runs; not yet confirmed by the founder)

**Context.** A plate's layup said "with 0° along the load" was always counted from y, the length. A plate may be pulled across its width: with the right edge pulled along x, [0/90/90/0] was entered as written and its plies lay a quarter turn off. (Amendment 21 is on a branch not merged when this was written.)

**Options.**
1. Ask which axis the load runs along. Rejected: the message says it, by an axis or by the edge pulled.
2. Read the load's direction from the message, and keep y where it says none (chosen).

**Decision.** `proposals.angle_reference` takes whether the setup is a plate. On a plate, 0 degrees along the load, the pull or the loading direction is the axis the message's in-plane load runs along: the one it names with the load, or the one across the straight edge it acts on. Loads along both axes make the reference "both", which is refused as before. On a coupon the load is the length whatever the message calls it, so a coupon pulled along x has its x along the length. `x_along_length` holds the same rule for a message whose x runs along the load. 0 degree plies along the load or an axis, and "0° in the loading direction", are read too. The page's patterns read the same table (`lib/angle-axis.ts`).

**Evidence.** `cd api && uv run pytest tests/test_proposal_thickness_and_angles.py tests/test_planner_layup_axis.py`; `npx tsx --test tests/angle-axis.test.ts`.

## Amendment 23, 2026-12-22 (plies listed with a thickness each, a bare list of angles, and what 0 degrees means; not yet confirmed by the founder)

**Context.** A check on the live site gave a plate's plies as a list, each item a thickness and then the fibres' way. Amendment 17 reads the way first and the thickness after it, so no layup value passed for that statement. A second gave the angles as a bare list with commas, and said what 0 degrees means of the fibres. Read offline, the list was refused, and with brackets round it the plate would have been set a quarter turn off, since the axis was not read. On the laminate's page, "0.2 mm apiece" beside a total was divided by the count of plies.

**Decision.** In `proposals.py`:
- `_ply_items` reads a list of plies, one to a line or between semicolons, each with its thickness before or after its fibres' way. The way is an axis, or the plate's width or length; an axis written beside a size wins, and one list giving a size two axes is refused.
- `listed_angles` reads three or more angles with commas where the words speak of plies or angles. The list must say which face it starts at unless it reads the same both ways, and must have as many plies as the words state.
- `angle_reference` reads what 0 degrees means, said of the fibres.
- `ONE_PLY` takes "apiece" and "each" after a size.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_8.py`. The real-model check of the planner bank: no evidence yet.

## Amendment 24, 2026-12-22 (a plate's plan says where it takes 0 degrees when the sentence does not; not yet confirmed by the founder)

**Context.** A plate has no one load direction, and a sentence that gives a layup may not say where 0 degrees points. The plan counted the angles from y, the length, and did not say so.

**Options.** (1) Ask which direction. Rejected: it stops every plan whose layup names no direction, and the engineer approves the steps before anything runs. (2) Keep the count from y and say it in the step the engineer approves (chosen; easy to change later).

**Decision.** `planner.check_plan` ends the line of a plate plan's first angles, a layup or one ply's, with "0° is taken along y, the length: the sentence does not say where it points". A sentence that names the direction gets no such words, nor does a coupon, whose length is its load's. The chat's own rows still ask where the message sets its own x and y (amendment 9).

**Evidence.** `cd api && uv run pytest tests/test_planner_layup_axis.py`.
