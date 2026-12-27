# ADR-0124: The workspace has three sections, FEA, CAD and Laminate; FEA opens blank and the chat sets it up for the work asked for

- Status: Proposed; a strip told by its layup and its pull opens the coupon test since amendment 6, and one whose ply is stated in values is worked by hand since [ADR-0247](ADR-0247-a-laminate-stated-in-values-is-worked-by-hand-in-its-own-conversation-and-only-a-value-its-answer-moves-with-is-asked-for.md); a question at the start is looked up in the part's own theory before a gap is said, since amendment 5; its reader of a question in words also answers a question of meaning in a coupon's chat with no result, by [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) amendment 5; a ply named by its angle stands in its answers, and their first sentence fits a heading, by ADR-0121 amendment 6; the wing joined FEA as a kind of its own page and project kind, not by the `analysis` field, by [ADR-0118](ADR-0118-the-wing-workspace-works-the-engines-hand-calculation-through-the-api-on-every-settled-change-draws-what-the-engine-returns-and-keeps-the-wing-as-its-wing-file.md) amendment 1; the CAD section is built for the coupon and the plate, on the project FEA opens, by [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md); CAD asked for from a coupon or a plate opens at once on the same project, by [ADR-0154](ADR-0154-the-coupon-goes-from-cad-to-fea-on-one-project-feas-geometry-tab-shows-the-sizes-cad-holds-and-edit-in-cad-goes-back-to-the-same-part.md); a bending coupon named by its test in any wording or by how it is held and loaded, and a problem stated with its numbers started at the start though it ends by asking, amendment 2; the one library is searched beside the pages, and a published repair is named with its report and page, by [ADR-0242](ADR-0242-published-repairs-are-told-to-an-agent-in-our-own-words-with-their-source-and-no-number-in-places-of-their-own-after-the-pages-and-one-checklist-decides-what-the-library-holds.md)
- Date: 2026-11-20
- Decided by: Founder, 2026-11-19 (asked whether the assistant configures the one workspace to what the user asks for, "instead of having all mixed in one it is more like one workspace but will get configured to what the user wants"; chose "Ask only if work is open" on the card "Should the chat ask before switching to another mode?"; then corrected the mockup: "it should be only FEA, CAD, then Laminate for right now on the bottom 3, the chat on the top", "say one clicks on FEA, the chat assistant is still in the right, the workspace in the middle but the left is not configured to anything so maybe just a blank worktree, the user can talk with the AI inside FEA for any related FEA questions since they are in FEA and they can later say 'you know what I want to start a wing analysis' or 'I want to test some coupons' then the workspace gets configured to that"; "ok yes looks good" on mockup v3; chose "Build it now" on the card "Start building the FEA, CAD, Laminate workspace now?". The words read, the answer endpoint, `?for=coupon` and the CAD page's content are the drafter's) | Drafted by: Claude Code
- Related: [ADR-0062](ADR-0062-the-chat-becomes-a-workspace-product-a-solver-independent-project-three-columns-one-panel-per-step-the-assistant-beside-it.md) (one workspace per kind of work), [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md) amendment 2 (decision D5 removed the CAD tile; this record brings it back), [ADR-0102](ADR-0102-a-question-of-why-about-a-result-is-answered-in-words-from-the-results-fact-sheet-and-the-matching-sections-of-our-own-theory-pages-named-under-the-answer.md) (answers from our theory pages, with the number guard), [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md) (the model's proposals stay per product), `lib/workspaces.ts`, `lib/work-intent.ts`, `lib/project-store.ts`, `components/workspace/chooser.tsx`, `components/workspace/fea-start.tsx`, `components/workspace/cad-workspace.tsx`, `components/studio/coupon-chat.tsx`, `components/studio/laminate-chat.tsx`, `api/src/anisotropy_api/general_answers.py`, [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the question bank `tests/assistant-questions/sections.json`), the mockup the founder approved (a Design canvas artifact, v3)
- Area: website, api, assistant
- Index: The workspace has three sections, FEA, CAD and Laminate, under a box that reads what you want to work on; FEA opens blank and its assistant answers questions from our theory pages (`POST /v1/workspace/questions`) and sets the project up as a coupon in place; a switch to another section goes at once from an empty project and asks once when work is open; CAD is a section being built (proposed; a question at the start is looked up in the part's own theory before a gap is said, amendment 5; its reader also answers a question of meaning in a coupon's chat with no result, ADR-0121 amendment 5; the wing joined FEA as a kind on its own page, ADR-0118 amendment 1; CAD opens at once on the same coupon or plate, ADR-0154; every word typed in the start box goes with the page it opens, or the box says it cannot, amendment 1; a bending coupon named by its test in any wording or by how it is held and loaded, and a problem stated with its numbers started at the start, amendment 2; a joint or a repair stated with its numbers set up though it asks a question, and the page offered under an answer opened with the message, amendment 3; Workspace opens on a conversation that carries on in the work it opens, Chat, CAD and FEA are views of one piece of work, and the box, tiles and tables of the start screen are gone, amendment 4; a strip told by its layup and its pull opens the coupon test, amendment 6; one whose ply is stated in values is worked by hand, ADR-0247)

## Context

- On main (b5f4f3f) `/workspace` showed one tile per kind of work, "Coupon FEA" and "Laminate response" (`lib/workspaces.ts`), each its own page on the shared shell. The coupon chat jumped to the laminate page on fixed words (`CHAT_TOOLS.laminate.words`) without asking, and the laminate chat came back only on a message starting "back" or "coupon". Nothing knew a wing; that lives on the wing branch (PR #244).
- The founder's next projects are a wing for a class and a step repair; FEA, CAD and laminate work will grow side by side. He asked that the one workspace be set up for the work the user asks for rather than show every kind at once.
- The CAD tile and `/workspace/cad` were removed on 2026-11-12 (ADR-0091 amendment 2, D5), when the page was an empty placeholder. Shapes and dimensions belong to a CAD section that does not exist yet.
- A question the FEA chat can answer without a model setup ("what is a mesh convergence study?") had no route: the why answers (ADR-0102) need a solved result's fact sheet.

## Options considered

1. One tile per kind of work (coupon, laminate, wing, ...), as on main: rejected by the founder ("only FEA, CAD, then Laminate").
2. Three sections, FEA, CAD and Laminate; FEA opens blank and is set up as a coupon (a wing later) from the chat or a pick: chosen by the founder.
3. Switching between sections: at once always (the coupon chat's way on main), always with a confirm, or a confirm only when the open project holds work. The founder chose the last.
4. Reading what the user asks for: fixed words only; a model for every message; fixed words first and a model only where they find nothing. Fixed words decide here; a question they place nowhere goes to the answer endpoint, whose model may name a kind of work to set up, offered as one tap and never applied on its own.
5. Where a blank FEA project's state lives: a new project kind (rejected: a project's kind never changes, `KindChanged` in `records.py`, so a blank project could not become a coupon); a field of the FEA project's content (chosen: `analysis`, "none" or "coupon", which the API keeps as part of the page's JSON).

## Decision

1. **Three sections.** `/workspace` opens on a box, "What do you want to work on?", and three tiles in this order: FEA, CAD, Laminate (`WORKSPACES`). A message in the box opens the section it names (`readIntent` in `lib/work-intent.ts`), with the message carried to that section's assistant; a message that names none is offered the three sections as buttons. The projects list says "FEA · Coupon test", "FEA" (not set up) or "Laminate".
2. **FEA opens blank.** The FEA tile starts a project with `analysis: "none"`: the model tree on the left is empty but for what can be set up ("Coupon test"; "Import a model" where it is offered), the middle is empty, and the FEA assistant on the right answers questions about FEA from our theory pages and sets the project up when asked. "I want to test some coupons", "coupon testing" or a coupon's own words set the same project up as a coupon in place; the coupon assistant then carries on, with the message when it states more than the kind of work. A wing answers that it is not here yet, until the wing branch merges. A project saved before this change is a coupon; `?for=coupon` and `?material=` open FEA set for a coupon.
3. **Questions in blank FEA.** `POST /v1/workspace/questions` answers a question asked before anything is set up: the sections of our theory pages the question finds (`find_theory`) go to the model with the question, in a fixed schema (the answer, the sections it rests on, whether they cover it, and a kind of work to set up from those offered, or none). The number guard of ADR-0102 keeps the answer only when every number in it is the question's; the page names the sections. With no model, the page names the sections found. A kind of work the model names is offered as a button; the page never sets the project up on the model's word alone.
4. **Switching asks only when work is open.** From the coupon chat, a request for Laminate or CAD switches at once when the coupon holds no rows of its own, and asks once with one tap when it does ("Your coupon is saved under Projects"). The laminate chat does the same for FEA. The project left stays in the list; the section switched to opens its newest project when that project is empty, else a new one, with the message carried.
5. **CAD** is a section again: the same three columns, an empty feature tree, and an assistant that says CAD is being built and takes the user to FEA or Laminate by the same words. This reverses decision D5 of ADR-0091 amendment 2 on the founder's word.

Not in this change: the wing as a kind of FEA work (after PR #244 merges, by the same `analysis` field); the MCP server's tools named by section and the theory search filtered by section; a model reading the start box.

## As built (2026-11-20)

- Sections: `lib/workspaces.ts` (`WORKSPACES` FEA, CAD, Laminate; `FEA_KINDS` coupon; `COUPON_HREF`). The start screen: `components/workspace/chooser.tsx` (box, the pick card, three tiles, "FEA · Coupon test" in the list).
- Reading a message: `lib/work-intent.ts` (`readIntent`, `saysMore`, `sectionOf`); the carried message: `lib/handoff.ts` (`setUp` heads the next chat, `prompt` is read by it); opening a section: `components/workspace/go-to.ts` (its newest project when that holds no work, else a new one).
- Blank FEA: `analysis` on the FEA project (`lib/project-store.ts`: `newFeaProject`, the `analysis` action, `hasWork`; written to the server only as `analysis: "none"`), `askedFor` in `components/studio/project-context.tsx` (`?for=coupon`, `?material=`), and `components/workspace/fea-start.tsx` (empty model tree, empty centre, the FEA assistant). "Use these inputs" of a past run sets a blank project up as a coupon.
- Questions: `POST /v1/workspace/questions` (`api/src/anisotropy_api/general_answers.py`, `GENERAL_SYSTEM` and `answer_general` in `assistant.py`), `answerGeneral` in `lib/studio-api.ts`.
- Switching: `components/workspace/switch-ask.tsx`, used by `coupon-chat.tsx` (header "FEA assistant" with a "Coupon test" tag) and `laminate-chat.tsx`, which now reads a carried message.
- CAD: `app/workspace/cad/page.tsx`, `components/workspace/cad-workspace.tsx`.
- The home page's coupon box (unused today), the "Describe a coupon" and "Coupon analysis" links open `COUPON_HREF`.
- Questions of this feature (ADR-0121): the coupon chat's route `laminate` became `section` in `lib/chat-route.ts` (Laminate or CAD where they can be opened, a wing anywhere), and the FEA assistant of a blank project answers by `routeStart` in `lib/work-intent.ts` (`set-up`, `not-here`, `open`, `general`). Their questions are the bank `tests/assistant-questions/sections.json` (17 questions, page `start` added to the harness); `/v1/workspace/questions` is reached by its `general` questions (`api/tests/test_assistant_questions.py`). "open the laminate calculator", a marked gap of criterion 10, is now opened.

## Why (evidence)

- The founder's choices and corrections, quoted above; the approved mockup (v3) and its five pictures (`/mnt/project-files/mode-switching/`, outside the repository).
- The coupon chat's jump to Laminate without a question: `components/studio/coupon-chat.tsx` on b5f4f3f, the line `if (onLaminate && toolNamed(text) === "laminate")`.
- The API keeps a project's content as the page's own JSON (`ProjectInput.content`, `api/src/anisotropy_api/schemas.py`), so the `analysis` field needs no migration.
- The tests that cover the change and their output are in the pull request.

## Consequences

- Every link that promised a coupon goes to `/workspace/fea?for=coupon`; `/workspace/fea` alone opens the newest FEA project, or a blank one.
- The browser specs of the coupon workspace open it with `?for=coupon`.
- A section's name is its one name everywhere ("FEA", "CAD", "Laminate"); the coupon assistant is the FEA assistant with a "Coupon test" tag.
- The answer endpoint is one more model call per question in blank FEA, billed per call under the feature `answer_question` (ADR-0120), the one feature for questions answered from the theory pages, so no migration of the table's check is needed; the run records tell the two routes apart.

## How we will know it was wrong

- People type a request into blank FEA that the fixed words miss and the model names no kind for: the questions recorded with no sections found and no kind named grow past a fifth of those asked in a month.
- People switch sections by mistake and come back within a minute, or the one-tap question is answered "Stay here" more often than not.

## Amendment 1, 2026-12-07 (every word typed in the start box goes with the page it opens)

**Context.** A live test on 2026-12-07 typed a whole patch repair, sizes and loads, into the start box. The first draft was refused, and "Open it without a draft" opened FEA, whose assistant read the words as a patch repair and opened the repair's page with nothing carried: the page showed its example and an empty chat, and said nothing of the words. The same happened to a wing: `goTo` pushed the wing's page without the message ("the wing's page has no chat to take a message yet", written before the wing's chat took carried words), and the FEA start opened a wing with none. Each opener chose for itself what to carry, so a new opener could drop the words unseen.

**Options.** (1) Patch the repair's opener alone: the next opener drops them again. (2) One rule every opener of the start box and the FEA start uses, with a test that follows every route to the page it ends on: chosen. (3) Carry every message whole to every page: a message that only asks for the kind ("set up a patch repair") would be read by the page's chat as a request, and with a model reading would spend a plan on nothing.

**Decision.** `carriedTo` in `lib/work-intent.ts` says what a message leaves for the page it opens. FEA's own assistant and CAD's read it whole. The chat of a kind of work (a coupon, a wing, a patch repair, the laminate) shows it at the head of its talk (`setUp`) and reads it as typed there (`prompt`) when it says more than the kind: a coupon's rows its patterns read or a number, a laminate's numbers or layup, a wing's or a repair's anything besides the words that ask for one (`kindOnly`). The start box's `carry` and the FEA start's set-up and open use it; `goTo` leaves the message for the wing's page too; the wing's and the repair's chats show words that only asked for them at the head, answered by the page they opened. Where the tab keeps nothing (`canCarry` false), the start box says the words cannot go with it and opens on a tap, and asks for no draft a page could not be handed. The page still opens on the repair or wing it holds, or the example; what its chat makes of the words is its own (ADR-0136, ADR-0144).

**Evidence.** `tests/carried-words.test.ts` follows thirteen sentences through `routeWorkspace`, the start box's carry and the FEA start's `routeStart` to the page each ends on, every pick of a sentence that names no section included, and finds every word there; the browser tests `tests/browser/repair.spec.ts` (the start box to the repair's chat through the FEA start, a sentence read and a bare ask at the head) and `tests/browser/draft.spec.ts` (a refused draft opened without one, and no model reading, both reach the wing's chat with their words).

## Amendment 2, 2026-12-13 (a bending coupon is named by its test in any wording or by how it is held and loaded, and at the start a problem stated with its numbers starts its work though it ends by asking; not yet confirmed by the founder)

**Context.** This was found on the live site on 2026-12-13, with a bending problem stated whole in the start box. It said the specimen was "bend-test"ed, and that it was cut from a panel and lay on two rollers. No coupon word matched: "bending test" and "three-point bending" did, but "bend-test" and the rollers did not. The word "panel" then made the box draft a flat plate in CAD. FEA got the part and the words on a project that already held it, the words were read into rows, and the questions were dropped (ADR-0144 amendment 19 has since planned such words on a kept coupon too). A statement that ends by asking ("How far does it sag?") is read as a question by `readIntent`'s rule, so it starts nothing, though it is a whole problem to set up.

**Options.**
1. *Leave the start box and rely on the kept coupon's planning.* Rejected: the part is drafted as a plate, not a bending coupon, and the engineer approves a CAD draft that is not what they asked for.
2. *Send every message with a size to a model to name its kind.* Rejected: it spends a call on every sentence, and the routes are fixed words by design (ADR-0124).
3. *Name a bending coupon by more of its words, and let a problem stated with its numbers start at the start (chosen).*

**Decision.**
- `lib/work-intent.ts` reads a coupon by "bend test" in any spelling ("bend-test", "bend tested"), "flexural test", or how it is held and loaded: on, over, across or between two rollers or supports, or a loading nose. The held-and-loaded words come after the wing's, so a spar on two supports stays a wing's.
- `statesValues` reads two or more values written with a unit of length, force, stress or stiffness. The FEA start (`routeStart`) and the start box (`routeWorkspace`, `lib/draft.ts`) start the work such a message names, as a statement does. A section's own chat keeps `readIntent`'s rule, so a question there with numbers in it opens nothing.
- `draftPart`'s other tests (`OTHER_TEST`) take the rollers, the supports and the loading nose too. A coupon said by them is not drafted as the tension coupon's template, nor as a plate from the panel it is cut from.

**Evidence.**
- `npx tsx --test tests/work-intent.test.ts tests/draft.test.ts`: 23 passed. The tests cover seven made-up wordings of a bending coupon, a spar on two supports kept the wing's, "bend" alone naming no test, a stated strip that ends by asking started at the start and not in a section's chat, and two stated strips cut from a panel opened as a coupon, not drafted as a plate.

## Amendment 3, 2026-12-15 (a joint or a repair stated with its numbers is set up though it asks a question, and a page offered under an answer opens with the message; not yet confirmed by the founder)

**Context.** Amendment 2 let a coupon stated with its numbers start its work though the message ends by asking what to expect. A bonded joint and a patch repair were read before that rule and never reached it: a message that stated a whole joint and asked "is the adhesive still elastic?" was sent to the theory pages, which can only say they do not cover it. The button offered under that answer, "Open Bonded joint", opened the page with the page's title for a message, so everything the engineer had typed was dropped. "A bonded stepped joint" was also not among the joint's words, only "a bonded joint" and "a stepped lap".

**Options.** (1) Send every message that names a joint to the joint's page. Rejected: "what is a double lap joint?" is a question, and the page would plan it against the example. (2) Ask a model where the message belongs. Rejected here: the start's reading is fixed words, the same on every page (this record). (3) Amendment 2's own rule for both kinds, and the offered page opening with the message when it states a number. Chosen.

**Decision.** At the start, a message that names a repair or a bonded joint and states two or more values with their units (`statesValues`) is set up on that kind's page with the message (`routeStart`), whether or not it opens or ends as a question. A question that states one value or none is still answered in words. The page offered under such an answer opens with the message when the message says a number, else with its title as before (`offerCarries`). "A bonded stepped joint", "a bonded lap joint" and "a stepped joint" are a joint's words.

**Evidence.** `tests/work-intent.test.ts` (three made-up joints and a repair that end by asking are set up; three questions without a problem stay questions; the offer's hand-over), and two questions in `tests/assistant-questions/sections.json`. The free check of the banks passes. No evidence yet from the live site.

## Amendment 4, 2026-12-23 (Workspace opens on a conversation, and Chat, CAD and FEA are views of one piece of work; step 2 of the chat-first workspace, "Approve all five steps")

**Context.** The start screen had a box over tables of projects and analyses. A message typed there left the page at once, and its answer
was given in a narrow panel beside a model that often did not exist yet. The founder chose a workspace where the engineer and the
assistant talk first and the model is shown when the engineer wants to see it.

**Options.**
1. *A chat page of its own that holds every kind of work.* Rejected: each kind's chat, plans and values live on its own page today, and a
   second copy of them would drift from the first.
2. *The start box as it was, with its answers in a chat under it.* Rejected: the talk would still end when some work opens.
3. *The conversation as a view of the work's own page, and the opening page as a conversation about no work yet (chosen).* The chat, its
   plans and its values are the ones the page has; only what is in sight changes.

**Decision.**
- `/workspace` is a new conversation (`components/workspace/opening.tsx`). What the start box did is done in it by the same rules in the
  same order (`use-start.tsx`): a statement opens its work, a question back, a reading to confirm or the choice of a section is the last
  card of the talk. A question about finite elements is answered there, where it used to open a blank FEA page first.
- Some work opened from a sentence opens on its own page as the conversation (`?view=chat`, `lib/work-view.ts`), with what was said before
  it, and the opening conversation becomes that one. A section asked for by its name opens as itself, and so does a laminate, which has no
  views.
- Chat, CAD and FEA stand at the top of every page of the work. A view's button shows only where the work has it: a joint has no CAD yet,
  and a part from a file has its shape and its analysis on one page, "CAD and FEA".
- The screen changes only when the engineer asks, by a view's button, by words ("send it to FEA") or by a button that opens something on
  the model. A draft applied in the chat goes on in the chat.
- The earlier conversations, the projects and the finished analyses are one list on the left of every conversation, the last changed
  first, each with its kind. A conversation can be deleted from it.
- As the conversation, a joint's, a patch's and a wing's answer of now stays over the talk; the text that explains it is beside the model.

**Consequences.** The start screen's tables, its tiles and its strip for a file are gone (ADR-0227 decided them); "All projects" is now the
list. The model waits behind the conversation and is not loaded again when it is shown. A later step gives the hand calculations their
answer, drawing and graph in the chat, and the pages the mockup's look.

**Evidence.**
- Every stored phrasing opens the same work as before. 447 sentences (the question banks' start and workspace questions, every eighth of the
  coupon rewordings, the practice problems) were typed into the start screen as it was and into the opening conversation: once with no model
  answering and once with one, in a window of 1440 by 900 and on a phone of 390 by 844, and in the window once more with a model that plans
  without stages. That is 2,235 sentences typed into each, and in none did the page, the card, the words shown or the requests to the
  service differ. The answers of the service were played, so this compares the pages and not the model.
- `tests/browser/opening.spec.ts`: a question is answered in the opening chat, and the joint asked for next goes on as the same conversation
  through both views and a reload; a button of the chat that opens a part of the model shows the model; on a phone the chat fills the screen
  and the list opens over it. `tests/browser/workspace.spec.ts` opens and deletes from the list. `tests/work-view.test.ts` and
  `tests/conversation.test.ts` hold the address of a view and the talk that is handed over.
- Beside the mockup at 1440 by 900, 1568 by 717 and 390 by 844, the opening differs in this: the examples are what the workspace does today
  and not the mockup's joint; the three sections stay as links under them; the list also has the finished analyses, and names each entry by
  its kind; there is no line of units along the foot; on a phone a button opens the list. The answer's drawing and graph, and the look of CAD
  and FEA, are later steps.

## Amendment 5, 2026-12-25 (a question at the start is looked up in the part's own theory before a gap is said; not yet confirmed by the founder)

**Context.** A question asked before anything is set up searches the pages of no one subject. The part's own theory (the sections of our
shell and of a part's solve) is of the subjects `our-shell` and `part`, which only the part's chat searched. Two questions of the bank
`part-tools`, asked at the start, "How do I find what load my panel finally carries after its first ply fails" and "How do I get an
ultimate load that settles, and which fracture energies does it use", found the finite element page's list "Not modeled yet", and the
real-model check of pull request 932 read the answers "The theory pages do not cover it yet" and "The analysis uses no fracture energies
yet". Sections 20.18 and 20.19 hold both. The list's own line on plies followed to failure was out of date as well.

**Options.**
1. *Search the part's theory with the other pages for every question at the start.* Rejected: of the banks' 102 questions on this
   route, 62 then find another first section, and "what is a shell element?" finds a part's mesh section ahead of the flat shell's own.
2. *Correct the list's line and change no search.* Rejected: the model is then told the truth about the gap and still not shown how.
3. *Search the part's theory only where the best match of the other pages is a list of what is not modeled, or there is none; its
   two best sections then lead, and everything the other pages found stays behind them (chosen).* 14 of the 102 questions are of this
   kind. A gap is said only after the part's pages were looked in, and a true gap is still in sight. A first form put the part's
   sections in the place of two of the three found: the real-model check then read "can the repair model hot wet conditions or
   fatigue" as worse, since the second list that held its answer no longer reached the model. Nothing found is displaced now.

**Decision.** Option 3: `theory.find_at_start`, called by `POST /v1/workspace/questions`. The reference pages, the wing's and the
repair's stay with their own chats. The line of "Not modeled yet" on plies followed to failure now names Sections 19.14 and 20.19 and
says which mesh study is still missing.

**Evidence.** `cd api && uv run pytest tests/test_general_answers.py tests/test_theory.py`: the two questions find 20.18 and 20.19
first with everything the plain pages found behind them, the question on hot and wet conditions still finds both lists,
"what is a shell element?" finds what it found before, and the endpoint returns them. A real model read the two questions as right
on the first form (run 51736660853); the form as it stands waits for the check to ask them and the question on hot and wet
conditions again.

## Amendment 6, 2026-12-26 (a strip told by its layup and its pull is a coupon; not yet confirmed by the founder)

**Context.** "A 36 mm wide laminate, [45/0/-45/90]2s, with a 6 mm hole, pulled with 10 kN" names no test. The start screen read it as a part, and asked how its edges are held.

**Decision.** A statement with its numbers, a layup in brackets and a pull (or a tension modulus, or the first ply to crack) opens the coupon test. One that speaks of a plate, a panel, walls, ends, supports, bending, shear or a load per unit width keeps the page it had. Such a strip is solved on the coupon's page: it is neither drawn first nor shown as a plate to confirm.

**Evidence.** `tests/work-intent.test.ts`. Of the bank's questions, one more opens the coupon test, a tensile coupon spelled wrongly.
