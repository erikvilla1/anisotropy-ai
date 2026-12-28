# ADR-0128: A wing's chat reads a change of plies into the engine's form and previews it on a copy, answers from the wing's report and the reference pages, and the wing changes only on the engineer's Apply

- Status: Proposed; a question whether the wing is safe or may fly is answered with its margins and no Yes, by [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md); the criterion and the load it fails at are answered from the report and marked, amendment 1
- Date: 2026-11-20
- Decided by: Founder, 2026-11-19 ("make sure that our MCP and RAG achitecture is good if user asks "Add 2 0 plies to the spar caps from the root to 40% span", or asks sepefici quesitons about the wing being analyzed", his ask for the wing chat; then "Plan order: project, rules, caps, chat", his choice on the plan whose step 5 is the wing chat and the MCP server's wing tools, with no tool that applies a change). The form of a change, the page's patterns, the tools' names and the wording are the drafter's | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md), [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md), [ADR-0122](ADR-0122-a-wing-is-a-project-of-its-own-kind-kept-like-a-coupon-or-a-laminate-with-its-versions-in-the-browser.md), [ADR-0123](ADR-0123-a-layups-design-rules-are-judged-by-the-engine-on-the-stack-alone-as-warnings-with-their-limits-in-the-wing-file-and-change-no-number-of-the-analysis.md), [ADR-0125](ADR-0125-a-spar-cap-is-a-strip-of-each-skin-over-each-web-with-its-own-layup-any-layup-may-change-in-zones-along-the-span-and-the-hand-calculation-works-a-section-per-stretch.md), [ADR-0126](ADR-0126-a-wings-margins-use-the-b-basis-strengths-of-the-materials-public-qualification-report-kept-as-a-dataset-of-their-own-beside-its-means.md), [ADR-0127](ADR-0127-the-wings-references-are-three-pages-in-our-own-words-design-rules-test-methods-and-allowables-searched-by-subject-with-the-wings-theory-each-section-with-the-other-words-it-is-asked-by.md), `engine/src/anisotropy_engine/wing/changes.py`, `api/src/anisotropy_api/main.py` (`POST /v1/wings/changes`), `lib/wing-chat.ts`, `components/workspace/wing-chat.tsx`, `mcp-server/src/anisotropy_mcp/server.py`, `tests/assistant-questions/wing.json`, the wing chat plan (Claude Doc "Wing chat: tools and references plan")
- Area: engine, api, website, assistant
- Index: A wing's chat reads a change of plies ("add 2 0° plies to the spar caps from the root to 40% span") into the engine's form, one part, one angle, one stretch, in pairs; the engine makes it on a copy of the wing file and works the wing before and after; questions are answered from the wing's report and the reference pages; the wing changes only when the engineer taps Apply, as a new version by the assistant; the MCP server reads and previews a wing file and applies nothing (proposed; the criterion and the load it fails at answered from the report and marked, amendment 1; a yes or no is of what is asked, at the load named, amendment 2; a stress not kept is said so, amendment 3; plies go the way their verb says, on the stretch as written, amendment 4; a question of another wing than the one worked is told so, amendment 5)

## Context

- The founder's ask names two things the wing page could not do: a change in words ("Add 2 0 plies to the spar caps from the root to 40% span") and questions about the wing being analysed. The wing now holds what the ask points at: spar caps and zones along the span (ADR-0125), the design rules at each layup and ply drop (ADR-0123), the strengths with their basis and page (ADR-0126) and three reference pages (ADR-0127).
- Every number of the product comes from the engine (ADR-0001). The coupon chat lets a model propose rows only through a guard that keeps what the engineer's words hold, and the engineer ticks a card before anything changes (ADR-0088).
- A wing file's laminates are symmetric and written by their outer half (ADR-0125). A ply added to one half is a pair in the laminate.
- The wing's versions live in the browser, each saying who made it and why (ADR-0122); going back is itself a version.
- The MCP server is read and preview only (ADR-0107); the client's own model writes the words.

## Options considered

1. **A fixed form for a change (`PlyChange`: add or take plies of one angle, one part, a stretch of the half span, in pairs, beside the plies of that angle or at the middle) that the engine makes on a copy of the wing file and works before and after; the page reads the form from the words by its own patterns, every number from the message; questions answered from the report the page holds and the reference pages; Apply makes a new version; the MCP server gets the same reads and the preview, never an apply** (chosen).
2. A model on the hosted site reads every wing message now, with a source guard as for the coupon. Not chosen for this step: the founder's asks are read by patterns exactly and free, the model's reader for the wing is a later step once the banks show the asks patterns miss, and a model is never needed to compute or apply anything.
3. A change written as a whole new half stack or zone table by the page or a model. Rejected: the engineer would have to read a table to see what changed; the engine's own sentence ("Two 0° plies added to the spar caps from the root to 40 % of the half span, beside the 0° plies: [0/0/0/45/-45/0]s there") is what is ticked, and the zones are split and joined by one function the tests pin.
4. A tool that applies a change from the MCP server or the chat. Rejected: the founder's plan has none; a saved wing changes only on the engineer's tap.
5. A ply count of one half. Rejected: engineers count the plies of the laminate ("add 2 plies"); an odd count cannot stay symmetric and is refused with the reason.

## Decision

- **The engine** (`wing/changes.py`): `PlyChange` (action, part of skin, spar or spar_caps, angle from −90° to 180°, an even count of 2 to 40, start before end as fractions of the half span, placement beside or middle). `change_wing` writes the wing file the change gives on a copy: the part's half stack when the change covers the whole span, else zones split at the change's edges and joined where neighbours hold the same stack, no zone repeating the part's own. Plies are added after the first run of plies of their angle (at the middle when there is none, or when asked) and taken from those nearest the middle, so the outside plies run on over the drop. `change_words` says the change in one sentence with the stacks it gives; `preview_change` works the wing as it is and as changed by hand and returns both summaries and the design rules of the part changed.
- **The API**: `POST /v1/wings/changes` (the wing as JSON or as its file's text, and the change) returns the preview; nothing is kept; a change the wing cannot take is refused in the engine's words; the record holds the change, its sentence and both summaries. `POST /v1/workspace/theory-sections` takes `about: "wing"` to search the wing's theory and the reference pages.
- **The page** (`lib/wing-chat.ts`, `wing-chat.tsx`, under the wing assistant's answer): a message is a change, a question of the results, of a design rule (met, or the wing's limit), of the strengths, of a layup, of why, how or which test, a command, or not read. A change is read into `PlyChange` with every number from the words; a stretch not named is the whole span and the card says so; a count, an angle, a part or a place it cannot read is asked once with an example; a rib or two parts at once are declined with where they are set. The preview card shows the engine's sentence, before and after (the lowest margin, each check's lowest margin, mass, the largest tip deflection, the first bending frequency) and the rules the change leaves unmet; Apply makes a new version "by the assistant" with the message, Dismiss leaves the wing as it is, and a preview of a wing changed since is not applied. Answers to questions are the report's numbers in the page's print; a question of why, how or which test shows the first section of our pages the search finds, with the wing's own facts on what it names; a section that names a tool of ours is not shown (ADR-0091).
- **The MCP server**: `read_wing`, `wing_results`, `wing_rules`, `wing_strengths`, `search_wing_references` and `preview_wing_change`, each reading a wing file on the engineer's machine by its path, or `example`; the instructions say where each number comes from and that nothing is applied.
- **The bank**: `tests/assistant-questions/wing.json` is live: 22 questions on the pages "wing" and "wing-caps", ten of them for an MCP client.

## As built (2026-11-20)

- `engine/src/anisotropy_engine/wing/changes.py`, `engine/tests/test_wing_changes.py`.
- `api/src/anisotropy_api/main.py` (`preview_wing_change`, `WING_CHANGES`, `about` on the theory search), `schemas.py` (`WingChangeRequest`, `WingChangePreview`), `api/tests/test_wings_api.py`.
- `lib/wing-chat.ts`, `lib/studio-api.ts` (`previewWingChange`, `wingReferences`), `components/workspace/wing-chat.tsx`, `wing-assistant.tsx`, `app/workspace/workspace.css`, `tests/wing-chat.test.ts`, `tests/browser/wing.spec.ts`.
- `scripts/wing-choices.py` writes `tests/fixtures/wing/caps-preview.json` (the founder's change on the example with caps) and `skin-preview.json` (the MCP stand-in's).
- `mcp-server/src/anisotropy_mcp/server.py`, `mcp-server/tests/conftest.py`, `test_server.py`, `test_questions.py`; `scripts/assistant-live-mcp.py` names the wing for the real-model run (context "wing").
- `tests/assistant-questions/harness.ts` reads the wing pages and routes; `api/tests/test_assistant_questions.py` searches the wing bank's sections among the wing's pages.
- After the first real-model check (run 44676857845, below): the MCP tests' stand-in API searches the wing's pages with the API's own search, not a fixed coupon section; the wing tools give margins to three decimals, as the page prints them; a preview's summaries carry the strengths' basis, which the page shows under the change's sentence ("Margins at ultimate load, on B-basis strengths."); the instructions ask for the answer first in one sentence and never a tool's field.
- Different from the plan: no model reads a wing message on the hosted site yet (option 2); "both caps or only the upper one" is not asked, since one cap layup serves every cap (ADR-0125); a placement not said is beside the plies of the angle, named in the engine's sentence, not asked.

## Why (evidence)

- `cd engine && uv run pytest tests/test_wing_changes.py`: 13 passed (2026-11-20), among them the founder's change giving exactly the zone ADR-0125's test wrote by hand, zones split and joined, removal keeping the outside plies, and the preview's before equal to the report.
- `cd api && uv run pytest tests/test_wings_api.py tests/test_assistant_questions.py tests/test_theory.py`: 63 passed; the preview fixture is the API's answer and gives the zone the caps fixture holds.
- `npx tsx --test tests/wing-chat.test.ts tests/assistant-questions.test.ts`: 29 passed; every wing question takes its route and answer.
- `npx playwright test -c playwright.studio.config.ts tests/browser/wing.spec.ts`: the chat answers the 10 % rule with "No: the skin misses the 10 % rule" and the section that explains it; the founder's ask is refused on a wing with no caps in the engine's words, previewed once caps are added, and applied as a version by the assistant whose change line is the zone root to 40 % [0/0/0/45/-45/0]s.
- `cd mcp-server && uv run pytest tests`: 69 passed.
- The real-model check of the bank's ten MCP questions (ADR-0121, check 2): run 44676857845 on ca825ce, 3 hold, 6 weak, 1 fails, $0.11. After the fixes under As built, run 44678143920 on 6fa7bab, 3 hold, 6 weak, 1 fails, $0.10: "which part fails first" now holds, every margin is given as the page prints it, and "which ASTM test gives the compression allowable?" is answered from our test methods section (ASTM D6641); it still counts as failing because the client searched with the question reworded, which the bank's check of a tool's arguments does not allow. The weak answers are longer than the page's (criterion 8), or are asked for a preview-or-full-run line that a wing's hand calculation does not have.

## Consequences

- The founder's ask works end to end on the page and from an MCP client, with no model on the page: every number is the engine's, every change the engineer's tap.
- A message the patterns cannot read gets examples, not an answer. Which asks they miss is what the bank and the live chat will show; that is when a model reader for the wing is built, held by the same kind of guard as the coupon's.
- A change is one part, one angle, one stretch at a time; a ±45° pair is two messages, each previewed.

## How we will know it was wrong

- Engineers' changes are refused or asked back more often than previewed on the live site: the patterns are too narrow and the model reader is due.
- A preview's sentence and the wing applied differ, or Apply overwrites a change the engineer made after the preview.
- An MCP client applies a change in the file without the engineer, or states a number no tool returned.

## Amendment 1, 2026-12-08 (the criterion and the load the wing fails at are answered from the report and marked; by the founder's word)

**Context.** The founder, 2026-12-08: "in abaqus or ansys or solidworks it is really hard for me to see where the 'ply faiure is at' or what is the tsai wu, where is the max stress ... in our software it is fast, easy and accurate it just tells you what you want", and "yes please start it" on four questions every kind of analysis must answer (ADR-0121 amendment 17). Asked of the example wing, "which failure criterion governs, and what is its value there?" was answered with the governing check and its margin ("Upper skin first: +0.061") and never named the criterion; "what load does the wing fail at?" was read as a verdict ("Yes: passes the 34 cases run").

**Options.** (1) Leave both to the reference pages. Rejected: the report holds the answer (each check's strength ratio on the limit load, ADR-0153) and the description holds the criterion. (2) Work the failing load in the browser (the margin plus one, times the ultimate factor). Rejected: nothing here computes a result (ADR-0001); the engine's strength ratio is that load's factor already. (3) Two topics of the page's own reading, answered from the report (chosen).

**Decision.** `topicOf` in `lib/wing-chat.ts` reads two more topics before the stress and the verdict. `criterion` (a criterion, criteria, a failure index, Tsai-Wu, Tsai-Hill or maximum strain named): the wing's criterion from its description and its strength ratio where the plies come nearest their strength, the lower of the skin's and the spar webs' ply checks, with the place, the case and the margin at ultimate load ("Maximum stress: strength ratio 1.592, upper skin"); a buckling check that governs the wing is said beside it as not a ply criterion; a criterion named that is not the wing's is said so first, with where it is chosen ("Not by Tsai-Wu: this wing is checked by maximum stress", the Loads step). `failure_load` ("what load does it fail at", "at what load", "failure load"): the governing check's strength ratio as the factor on that case's limit load ("First ply failure at 1.592 × limit load", or "Buckles at ..." for a buckling check), against the ultimate factor, with the margin; never a Yes or No. Both mark the place on the 3D wing as the other answers about a check do (ADR-0159).

**Evidence.** `npx tsx --test tests/wing-chat.test.ts`: 11 pass, with the criterion, Tsai-Wu named and the failing load on the example wing. The `core-questions` bank's two wing gaps closed and a Tsai-Wu question added; `tests/browser/wing.spec.ts` asks both on the page.

## Amendment 2, 2026-12-21 (a yes or no is of what is asked, and at the load named; not yet confirmed by the founder)

**Context.** Asked "does the skin buckle?" of a wing whose skin does not, the page answered "Yes: skin buckling +0.366", since Yes meant a positive margin whatever was asked. Asked "does it hold at twice the limit load?" of a wing that fails at 1.592 times it, it answered "Yes: passes the 34 cases run".

**Options.** (1) Drop the Yes and No and give the margin alone. Rejected: a yes-or-no question opens with Yes or No (ADR-0121, criterion 1). (2) Read what the question asks to be so, and the load it names (chosen).

**Decision.** `readWingAsk` gives a question of a verdict or a margin `verdict`: whether it asks that the part holds, fails or goes first (neither, where the words say neither), and the level it names (ADR-0099 amendment 12). The level is judged by the strength ratio of the lowest check, which is on the limit load: limit, proof and ultimate load by the wing's own factors, a factor of safety on the limit load. "The load" alone could be limit or ultimate, so it is answered only where both give one answer. A load of its own ("5 kN", "3 g") is not compared, and the check's ratio on the limit load is given.

**Evidence.** `npx tsx --test tests/wing-chat.test.ts`: all pass; two questions more in the `wing` bank.

## Amendment 3, 2026-12-22 (a stress the wing does not keep is said not to be kept; not yet confirmed by the founder)

**Context.** The hand calculation keeps the three stresses of the ply nearest its strength. Asked for the largest shear in the skin, the chat gave that ply's compression.

**Decision.** The stress is given where it is the one asked: its direction, its sign and its ply's angle. Otherwise the heading says it is not kept, and the lines give that ply's own value of it (ADR-0099 amendment 14).

**Evidence.** `npx tsx --test tests/asked-stress.test.ts`.

## Amendment 4, 2026-12-22 (plies go the way their verb says, on the stretch as written; not yet confirmed by the founder)

**Context.** "Reduce the skin stress by adding 2 0 plies" was read as taking plies out, because one word of taking out decided it. "Between 20 and 60%" was read as the root to 60 %, "from 0.2 to 0.6 of the half span" as the whole span on the page and as 0.2 % to 0.6 % in a plan, and "from 1 m to 3 m" as 1 % to 3 %.

**Options.** (1) Send every change of plies to the model. Rejected: a plain change needs none, and the plan had the same faults. (2) Read the verb of the plies and how each place is written, on the page and in the plan's checks (chosen).

**Decision.**
- The way is the verb whose object is the plies (add, put, remove, take out), nearest before their count. The looser words (reduce, cut, thicken) decide only where there is no such verb. Two changes in one message are asked for one at a time on the page.
- A place along the span is a percentage, a share of the span or a length. The two ends of a range share a sign written once. "The outer 30%" counts from the tip.
- In a plan a length is worked out on the wing's own half span by the server, and one past the tip is refused. The page's patterns do not hold the half span, so they ask for a percentage.
- A planned step whose words put plies in and whose tool takes them out, or the other way, is refused, and so is one sign alone of an angle written with both.

**Evidence.** `npx tsx --test tests/wing-chat.test.ts`; `cd api && uv run pytest tests/test_planner_kinds.py`; four questions more in the `wing` bank.

## Amendment 5, 2026-12-27 (a question of another wing than the one worked is not answered from it; asked for by the founder's rule that a serious fault is fixed before anything else)

**Context.** With a wing worked at a 2 m half span, "what is the lowest margin if the half span is 3 m?" was answered +0.061, where the engine gives -0.293 for that wing, with no word that the number was the shorter wing's. The same held for a chord, a layup, a material, a core, ribs, a weight, a load factor, a speed and a temperature: 19 of 20 wordings.

**Options.** (1) A reader of its own for the wing. Rejected: the coupon has one, and two would drift apart. (2) Send such a question to the planner. Left for later: it changes what the model does, and the fault is live. (3) Chosen: the coupon's reader taken out into `lib/named-case.ts`, which each page gives what its own result holds.

**Decision.**
- `lib/wing-other-case.ts` gives the reader the wing's own values. A number the question states is a value of this wing stated back (within half a percent, any unit), a phrase that names no case ("at 40 % span", "case 6", "the 45 plies"), or another case. So is a change said in words ("without the core", "twice the chord", "hot and wet") and an "if" that is not this wing.
- `wingAnswer` then says which wing the result is for and gives no number of it. A question of why keeps our pages' answer, without this wing's numbers beside it. A change to try and a search are held to the same.
- A yes or no at a load named is still compared at that load (amendment 2). A question in a plan is read on the wing the plan's steps left, so a case the steps dropped is told there too.
- The coupon's answers do not change: `lib/other-case.ts` gives the shared reader what it read before.
- The wing a question is held against, and the one "Solved for" names, is the one the result was worked from. Where the steps state another since, refused or still being worked, the answer says so.

**Limits.** It errs towards saying "another case": a number the page cannot place is not answered over. A case named by a word the rule does not know, with no number, no "if" and no change beside it, can still be answered from the wing shown.

**Evidence.** Three tests in `tests/wing-chat.test.ts` (34 wordings of another wing, 10 that state this one's values back, and a plan's question), `tests/browser/wing.spec.ts`, four questions in the `wing` bank, and `tests/other-case.test.ts` unchanged.

## Amendment 6, 2026-12-27 (a named part is judged on every margin the page has of it; follows the founder's rule that a serious wrong answer is fixed before anything else)

**Context.** On a wing whose skins buckle, "does the skin fail?" was answered "No: skin strength +0.061" and buckling was not named, while "does the skin hold?" said "No: skin margin −0.200". "Fail" and "break" chose the strength check alone. A finding of the finite element check was left out the same way, and a question of the spar caps was answered with the webs' margin.

**Options.** (1) Add buckling to the answer to "fail" alone. Rejected: "break", a finding of the check and the caps would stay wrong. (2) Chosen: one rule for a part, whatever verb asks.

**Decision.**
- A question that names a part (the skin, the web, a spar, the spar caps) reads the lowest of all that part's margins: strength and buckling, by hand and by the finite element check of the same wing. "It does not fail" and "it holds" are said only where all of them are zero or more. At a load the question names, each is judged at that load.
- A spar is its web and, on a wing with caps, its caps.
- The engine checks the skins and the spar caps together and names the lower of the two. Where that margin falls short, the part named fails; of the other the page says "not known for the skin alone", with no yes and no no. The check's core shear is a part's own only where no other part has a core.
- A question of one check ("does the skin buckle?", "is its strength enough?") is answered for that check. Where another of the part's margins falls short, the heading names both ("Skin strength +0.061, but skin buckling −0.200") and gives no Yes.
- Several parts in one question are judged together ("do the skin and the spar hold?" said Yes from the web while the skin buckled). With "and" every part has to hold for a Yes; with "or" one that fails is a Yes to failing. Where the words leave it open ("do both fail?" and one does), each part is named with its lowest margin, the lowest first, with no yes and no no.
- What goes first ("does the skin fail first?", "will the skin fail before the spar?", "is it weaker than the web?") is read from the lowest margins of the whole wing, or of the two things compared, by hand and by the check together, and of the way named: a strength is no Yes to "buckle first". Yes or No is said only where the margins put the order plainly; where a margin is of one of two parts and the page cannot tell which, or the two are level, the lowest are listed in order instead. So are they for "will the web hold after the skin fails?": what one part does once another has gone is not worked. "Is the skin the only part that fails?", "does the web fail last?", "at the same load?" and "in every case?" get the margins alone too, and so does an order asked in one case or at one place, which can differ from the order over all of them.
- The spar's caps are asked of only where they are the thing asked for: "the spar caps", "the caps", "the spar's flanges". A rib's cap, a tip cap, "the wing with the flanges as given" and "what is a cap ply" are answered as before.
- "The web of the spar" and "the spar's shear web" are the web alone. The web and the spar are two things only where a word between them lists or compares them.
- One wall is told from the other. The engine names only the lower of the upper and the lower skin, and of the front and the rear spar, in each case. Where the margin is the other wall's, a question for a number is answered "Not known for the rear spar alone: front spar +0.238", and every such answer says that the wall asked of is no lower. A stress and a working say whose they are the same way.
- A wing without caps says so when asked of them, and the caps' own buckling is said not to be checked.

**Limits.** The margin of the wall that is not the lower in a case is not in the report, so it is not given; the engine would have to report it. The rib has no margin by hand, and a rib beside a named part ("do the skin and the ribs hold?") gets no yes and no no.

**Evidence.** `tests/wing-part.test.ts`: fifteen wings, each made to fail in one way by hand or in the check, asked 22 questions of each part under several names. On `main` 468 of 2,528 such answers were a wrong yes or no, and now none is. Of 14,288 questions of two parts, or of which goes first, on 37 wings made by the reviewer, whose margins were read from the reports by a separate script, none is answered against them. These lists were built with, so they are not unseen.

## Amendment 7, 2026-12-27 (a value asked for a wing changed in words is not answered from the one worked; follows the founder's rule that a serious wrong answer that nobody notices blocks the feature; not yet confirmed by the founder)

**Context.** "What is the smallest margin with cracked caps?" was answered with the margin of the wing worked, and so was the tip deflection with weaker plies: 11 of 11 kinds of change that amendment 5 has no word for.

**Options.** (1) A list of changes for the wing. Left out: each new one is found by a wrong answer. (2) Chosen: the reading of ADR-0099 amendment 26, given the words of a wing.

**Decision.**
- `wingOtherCase` asks `changeSupposed` last, after every value is compared, of every question but a verdict at a load or a factor, which its own reader takes.
- A word of neither the answer nor the wing worked is a change beside a part of the wing ("with cracked caps", "for weaker skins"), or where it names a condition or a defect ("with icing"). The answer says which words it could not take, and which wing was worked.
- A word that is only unknown stops no answer.

**As built beside the ways that are not checked (ADR-0099 amendment 24).** "The effect of voids is not checked for this wing" answers a question of failing. A value asked of the changed wing, "the smallest margin with voids in the skin", is refused by this amendment instead, so no margin of the wing worked stands beside it.

**Limits.** The class stays open, as for the coupon: "with bent caps" is still answered. The wing worked is named under a number once #1073 is in.

**Evidence.** `tests/changed-wing.test.ts`: 89 questions of a changed wing and 71 of the wing worked. One of the banks' 1,834 questions changes, of another part.
