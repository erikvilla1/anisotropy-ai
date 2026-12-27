# ADR-0101: On a plate the model proposes supports and loads from the engineer's words and the element clicked, and a guard keeps what the words or the click hold

- Status: Proposed; since amendment 1 a plate that states no support or no load yet shows its shape, so its first hold can be the edge clicked; since amendment 2 Abaqus's names for a boundary condition and a force (encastre, pinned, XSYMM, U1, CF2) fix their directions; since amendment 4 the page reads a plain sentence that holds or loads a region and applies it at once, on a plate and on a tension coupon carried over to one (drafted); since amendment 5 a coupon never built is carried over with the test's usual pull and the step says what was kept (drafted); since amendment 7 a sine pressure stands when the sentence its quote stands in writes the sine (drafted)
- Date: 2026-11-16
- Decided by: Founder, 2026-11-16 ("right now i can't edit the model click on an edge and tell the AI to make edits, or change boundary conditions or change load really fast", on what the assistant lacks; the same day, on the card asking where "hold this, add a 10 kN load here" should work first, he chose "The plate, only you see it live") | Drafted by: Claude Code
- Related: [ADR-0054](ADR-0054-a-plate-kind-states-supports-and-loads-as-lists-over-named-regions-and-the-studio-lets-the-user-click-a-region.md) (the plate, its regions and the click); [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md), which this extends from rows to a plate's lists; [ADR-0099](ADR-0099-the-assistant-answers-a-question-about-a-result-by-reading-its-place-with-fixed-patterns-and-looking-the-value-up-in-the-results-the-page-shows.md) (the clicked element as "here"); [ADR-0089](ADR-0089-only-unnotched-tension-under-d3039-or-no-standard-is-offered-until-its-abaqus-comparison-is-validated.md) (the plate is hidden on the hosted tier); [ADR-0001](ADR-0001-deterministic-engine.md); `api/src/anisotropy_api/plate_proposals.py`, `lib/proposals.ts`, `lib/studio-plate.ts`, `components/studio/coupon-chat.tsx`
- Area: assistant, api, website
- Index: On a plate the model proposes supports and loads over the plate's own regions from the engineer's words and the element clicked ("here"); a guard keeps a proposal only when the words name its region or the click holds it, takes a tension's direction and sign from the edge, and the engineer ticks what enters the plate (proposed; a plate with nothing held shows its shape to be clicked, amendment 1; Abaqus's names for a boundary condition and a force fix their directions, amendment 2; a side typed with one slip names its edge, and "pin" is pinned, amendment 3; a plain sentence that holds or loads a region is read by the page and applied at once, on a plate and on a tension coupon carried over to one, amendment 4); a coupon never built keeps the test's usual pull, and the step says what was kept, amendment 5; an edge named by where it lies, a pressure spread as a sine, and every support refused said, amendment 6; a sine whose sentence writes it, amendment 7; a sine's peak named by a symbol read from its sentence, amendment 8; an edge held along itself through its full thickness holds its tilt, amendment 9; a pressure's area named by its quote's sentence, amendment 10; a hold's height said after its quote in the same sentence, amendment 11; a load's number read whole, amendment 18; its unit read whole by the page and held in what the model writes, a load per length made the total over its edge with the working said, amendment 20)

## Context

- A plate is held and loaded over named regions: its four edges, its face, its tabs and a hole's ring (ADR-0054). The engineer adds a row on the Loads and supports panel, or clicks an element on the checked model and presses hold or load on one of its regions.
- The assistant column did nothing for a plate. It said "Plates are set up on the model", and its own check of a plate sent no supports and no loads.
- A model already reads a message into rows the engineer ticks, behind a source guard that keeps only what the message writes (ADR-0088). It was offered rows, and a plate's supports and loads are lists, not rows.
- The clicked element is shared between the viewer and the assistant (ADR-0099), on the results only.
- A force "in tension" on an edge has a direction and a sign that follow from the edge, not from the words.
- The mesh that can be clicked exists only once the setup builds a model: a plate with no support has no preview (`studio_tool.py check` writes `checklist.json` alone).

## Options considered

1. **Offer a plate's supports and loads to the model as lists in the same reading, with the regions on offer and the regions clicked (chosen).**
2. **Fixed patterns only ("hold the left edge", "10 kN on the top edge").** Rejected as the first step: the wordings of a support (held, fixed, clamped, pinned, simply supported) and of a load's direction are many, and the hosted assistant has a model on. Patterns can follow for the plainest wordings, as they did for results (ADR-0099, ADR-0100).
3. **Let the model call tools that change the plate (set a support, add a load).** Rejected: a change would enter the problem before the engineer saw it. ADR-0088's card already holds a change until it is ticked.
4. **Let the model work out the direction and sign of a force in tension.** Rejected: it is geometry, the same for every message, and a wrong sign is a wrong problem. The code knows each edge's outward normal.
5. **Offer the boxes the engineer drew, by their names.** Rejected for now: the names are the engineer's own words, which the model is not shown (R-11; ADR-0100 left named regions out for the same reason).

## Decision

**The offer.** On a plate, with every test offered, the page sends with the message: the plate's own regions with their kind (edge or area), the regions the clicked element belongs to (`here`), the units a force and a pressure are stated in, and the names of the regions already held and loaded. No value, no box the engineer drew.

**The reading.** The model answers in the rows' schema with two lists added. A support: a region on offer, the directions it holds (x, y, z, the two tilts, the turn about z), and the quoted words. A load: a region, a force or a pressure, the value and unit as written, the quoted words, and for a force either a direction (x, y, z) or the word tension or compression. The schema lists the regions on offer and no other can be named.

**The guard** (`plate_guard`) keeps a support or a load only when:
- its region is on offer, and the quoted words name it ("the left edge", "the face", "the hole", "the top tab") or it is one of the regions clicked;
- its quote is in the message;
- a support names at least one of the six directions; a region is held once per message;
- a load's number is one the quote writes, in a unit of the plate's own system, converted to the list's unit as a coupon's row is (kN to N);
- a pressure acts on an area; a force names a direction.

**Tension and compression.** For a force stated as tension or compression the guard takes the direction and the sign from the edge: tension pulls along the edge's outward normal (Edge-Right +x, Edge-Left −x, Edge-Top +y, Edge-Bottom −y), compression pushes against it, whatever sign and direction the model wrote. On a region with no one outward normal (the face, a tab, the hole) it is refused with the reason.

**The card and the tick.** What is kept is shown in ADR-0088's card, one line per support and load in the plate's words ("Force on Edge-Top 10000 N along y", how it was written, that tension pulls outward), with what was dropped and why. Nothing enters the plate until the engineer applies it. Applied, the lines become rows of the Loads and supports panel, and the setup is checked with them, so the model on the page shows what is now held and loaded.

**"Here".** The element clicked on a plate's checked model is the project's, as one clicked on the results is. The page says under the conversation which regions "here" is. A new model lets the click go.

**The assistant's own check of a plate** now sends the plate's supports and loads.

**Not in this record.** A support that moves by a stated travel; a moment; a load on a drawn box; fixed patterns for a plate with no model on; picking before a model exists (a plate with no support has nothing to click, so the first support and load are named in words); the plate on the hosted tier (ADR-0089 keeps it hidden; its amendment 5 offers it to founder sign-ins).

## As built (2026-11-16)

- API: `api/src/anisotropy_api/plate_proposals.py` (`REGION_KINDS`, `DIRECTIONS`, `EDGE_NORMAL`, `PLATE_SYSTEM`, `plate_schema`, `plate_view`, `plate_guard`); `schemas.py` (`PlateOffer`, `OfferedRegion`, `SupportProposal`, `LoadProposal`, `ProposalRequest.plate`, `ProposalResponse.supports` and `.loads`); `assistant.py` (`propose` takes a schema and added instructions); `main.py` (`propose_rows`).
- Page: `lib/studio-plate.ts` (`ownRegions`, `regionsHere`); `lib/proposals.ts` (`plateOffer`, `plateLines`, `plateWith`); `lib/studio-api.ts` (`PlateOffer`, `SupportProposal`, `LoadProposal`, `readProposalAnswer`); `components/studio/coupon-chat.tsx` (the offer, the card's lines, the apply and its check, the "here" line); `components/studio/coupon-studio.tsx` (the preview's clicked element is the project's `picked`).
- Different from a first sketch: the model names directions by word (x, tilt_x) and the guard turns them into the plate's numbers, so the schema holds no number but a load's value.

## Why (evidence)

- `cd api && uv run pytest -q tests/test_plate_proposals.py`: 34 passed. The founder's sentence "hold this edge and add a 10 kN load in tension here", clicked on the top edge, is kept as a support on Edge-Top in x, y, z and a force of 10000 N along y; tension and compression on each of the four edges give the eight signs whatever the model wrote; each way a support or load can fail the guard is dropped with its reason; the regions, their kinds and the directions equal the form definition's `plate` block; a malformed offer is refused.
- `npx tsx --test tests/studio-plate.test.ts`: the offer holds the plate's own regions and no drawn box or value; the card's lines and the lists after a tick; the answer's shape.
- The browser scenario "a plate is held and loaded by talking" in `tests/browser/studio.spec.ts` passes with a stand-in model: regions named in words, the card, the apply, the check sent with the lists, an element clicked on the model, "here" sent with the next message.
- The real package, no stand-in: `ANISOTROPY_ALL_TESTS=on uv run python tools/studio_tool.py live` on a 100 × 100 mm plate with the lists the assistant enters (Edge-Bottom held in x, y, z; Edge-Top, 10000 N along y) solved with our kernel: the top edge moves +0.14 mm in y and the reactions sum to −10000 N in y, so the plate is pulled as "tension on the top edge" says. The same plate with no support wrote no preview.
- Whole suites at this commit: `npm test` 353 tests, 352 pass, 1 skipped; `npm run typecheck` clean; `cd api && uv run pytest -q` 478 passed, 112 skipped; the studio browser suite 41 passed.
- UNVERIFIED: no real model has read a plate's message. How well one reads supports, directions and "here" has no evidence yet.

## Consequences

- **Easier:** a plate's supports and loads are stated in a sentence, with a click for the place, and confirmed line by line. The same offer, guard and card can take the next kind of edit (a dimension from a picked edge).
- **Harder:** the plate's regions and directions are now named in three places that must agree (the form definition, the API's schema and guard, the page); a test ties the API's to the form definition's.
- **We now depend on** the model choosing the right region among those clicked. The card names the region on every line, and the engineer unticks a wrong one.

## How we will know it was wrong

- Engineers untick or correct the region or the direction on the card often (to be seen in run records once a real model reads plates).
- A support or a load enters a plate that neither the engineer's words nor the click hold. That would be a guard failure: add the case to `test_plate_proposals.py`.
- A force stated as tension pushes. `test_tension_pulls_along_the_edges_outward_normal_whatever_sign_the_model_wrote` and the real solve above are the checks.

## Amendment 1, 2026-11-16 (a plate that states no support or no load yet shows its shape to be clicked; not yet confirmed by the founder)

**Context.**
- This record left one gap: a plate with nothing held had no model on the page, so "hold this edge" could not be the first thing said. The founder's wish was to click an edge and tell the assistant what to do with it.
- The setup check built no model for such a plate: `intake.check_form` refuses a plate with no support, and `spec.py` requires at least one support and a load, so nothing reached the mesher.
- A plate's mesh follows its size, hole, tabs, drawn boxes and element size. No support and no load moves a node.
- Two things on the page stood in the way. The live preview was asked for only once a plate's tab length and loading rows were filled, and a plate has no loading rows and may have no tabs. And the assistant's open question "Who is running it?" took any message with no digit as the name, so "hold this edge" became the engineer's name.

**Options.**
1. **Build the plate's mesh with a stand-in for the list that is missing, and show it as a shape: nothing drawn for the stand-in, the setup still blocked (chosen).**
2. Let the spec and the form accept a plate with no support. Rejected: the rule that a plate is held and loaded is what keeps an unheld plate from being solved (ADR-0054, ADR-0003), and every reader of a spec would have to learn the exception.
3. Draw the plate in the page from its length and width, and find the clicked region there. Rejected: a hole's ring and a drawn box's elements come from the mesher, and the page would hold a second mesh that must agree with the first.
4. Leave it: the first hold and load are named in words. Rejected: it is the wish this record was written for.

**Decision.**
- **The shape.** For a plate whose supports or loads are not stated, `checks.plate_shape` builds the model with a stand-in for each missing list (`SHAPE_SUPPORT`: Edge-Bottom held; `SHAPE_LOAD`: a pressure on the Face), and only when nothing else about the plate is refused. `preview.shape_data` writes it as the preview with nothing drawn for a stand-in, `loaded` null when no load is stated, and `shape` naming the missing lists. A list the plate does state is drawn as stated.
- **Nothing else changes.** The checklist is the real form's: blocked, with its own reason. A shape is never solved, kept, recorded or written to a deck. A hidden plate (ADR-0089) shows no shape.
- **The page.** `readPreview` takes a preview with no load only when it is a shape. Under the model the page says what is still missing ("Nothing is held or loaded yet. This is the plate's shape: it cannot be solved until it is held and loaded."). A click on the shape is "here", as on the checked model.
- **When it is asked for.** On a plate the live preview no longer waits for a tab length or for loading rows (`missingIn`), so the shape appears once the size, material and layup are stated, and again after each hold or load.
- **A plate edit is not a name.** At "Who is running it?", on a plate read by a model, a message that names an action on a region, a kind of region, a load or the place clicked goes on to be read (`studio-plate.namesPlateEdit`); any other message with no digit is the name, as before.

**Evidence.**
- `cd fea && uv run pytest -q tests/test_plate_shape.py`: 9 passed. A plate with nothing held or loaded stays blocked and shows its mesh and regions with nothing held and no load; its mesh, node sets and element sets equal those of the same plate with its lists stated; a stated list is drawn and only the missing one is stood in; no shape for another test, for a plate refused for another reason, or for a hidden plate; `studio_tool.py check` and `live`, each as its own process, write the shape as the preview and no result file. The whole suite (`uv run pytest -q tests ../engine/tests`): 1574 passed, 43 skipped, 3 failed and 1 error, the four that need Gmsh, which this machine does not have (they fail the same way without this change).
- `npm test`: 355 tests, 354 pass, 1 skipped; `npm run typecheck` clean. `tests/studio-plate.test.ts`: a shape is read with no load and a model with no load is refused; the element clicked on the shape names the same regions as on the checked model; a plate edit is told from a name. `tests/studio-live.test.ts`: a plate is complete without a tab length or loading rows, and a strip is not.
- The studio browser suite: 42 passed. New: "a plate with nothing held shows its shape, and the first hold is the edge clicked", with a stand-in model and the package's answer played: the shape appears with its line, an element on an edge is clicked, "hold this edge" is sent with that edge as `here` while "Who is running it?" is open, the card holds that edge, and applying sends the check with it. The older plate scenario's click now waits for the scene to draw.
- By hand on 2026-11-16, the real tool: `studio_tool.py check` and `live` on a 100 × 100 mm plate with no support and no load wrote `preview.json` with 256 elements, `shape: ["supports", "loads"]`, nothing held and no load, the checklist blocked on "Supports: required for a plate"; with the switch off, no preview.
- UNVERIFIED: not deployed, so not tried on the live site; no real model has read "hold this edge" with a click.


## Amendment 2, 2026-11-18 (Abaqus's names for a boundary condition and a force fix their directions; not yet confirmed by the founder)

**Context.**
- An engineer who sets models up in Abaqus says "YSYMM on the bottom edge", "encastre the left edge", "hold U1 and UR3" or "CF2 = 500 N on the right edge" (ADR-0110). The guard knew "fixed", "clamped" and "simply supported" only, so the directions of a named boundary condition were the model's guess, and a guess on a symmetry is easy to get wrong.

**Options.**
1. **The guard reads the names and codes in the quoted words and fixes the directions from them, whatever the model wrote; the model is told the names (chosen).** Each name has one meaning, so nothing is guessed.
2. Tell the model the names and leave the guard as it was. Rejected: a model's directions are what the guard exists to check, and a quoted "XSYMM" would still be held in the model's directions.
3. Read the names on the page and send the directions to the model. Rejected: the page does not read a plate's message into regions; the model does (this record).

**Decision.**
- `written_directions(quote)`: encastre holds all six; pinned x, y and z; XSYMM x, the tilt about y and the turn about z; YSYMM y, the tilt about x and the turn about z; ZSYMM z and the two tilts; U1 to U3 the moves along x, y and z, UR1 to UR3 the turns about them. A support whose quote names any of them is held in those directions, and one with no directions from the model is kept.
- A roller with no direction written (no x, y, z or code) is dropped with "a roller holds one direction: say which, x, y or z".
- `written_force_direction(quote)`: CF1, CF2 or CF3 points a force along x, y or z, signed as written ("CF2 = -500 N" acts against y), in place of a tension's or a compression's sign from the edge. Two codes in one quote fix nothing.
- `PLATE_SYSTEM` tells the model the same names, to ask which way a roller holds, and to quote the words that hold a name.

**Evidence.**
- `cd api && uv run pytest -q tests/test_plate_proposals.py`: see ADR-0110, Why (evidence). Not yet read by a real model.

## Amendment 3, 2026-11-20 (a side typed with a slip, and "pin")

**Context.** The first real-model run of the question banks (ADR-0121, run 44654876004, 2026-11-20) asked a plate "fix the lefft edge" and "pin the hole", and neither held anything. The guard took a region only when the quoted words held its side's name exactly, so a slip of the keys dropped what the model had read; and the plate the banks asked about had no hole, so the model rightly said the hole could not be set.

**Options.** (1) A list of misspellings: it never ends. Rejected. (2) A side's name typed with one slip names it: a letter doubled, dropped or struck for another, or two letters swapped; a three-letter name ("top") by a swap alone, so "tip" and "to" do not. The model still chooses the region; the guard only asks that the words point at it. Chosen. "pin" is "pinned", x, y and z, in the guard's named supports and in the model's instructions. The banks' plate gets a hole of 6 mm, so "pin the hole" asks about a hole that exists.

**Decision.** Option 2: `_one_slip` and `_names` in `api/src/anisotropy_api/plate_proposals.py`, `NAMED_SUPPORTS["pin"]`, `PLATE_SYSTEM`; the plate scene in `tests/assistant-questions/harness.ts`.

**Evidence.** `api/tests/test_plate_proposals.py`, 55 passed (2026-11-20): "lefft", "rigth", "botom" and "tpo" name their edges; "lift", "tip" and "bottom" for the top edge do not; "pin the hole" holds x, y and z. What a real model does with them: UNVERIFIED until the next real run.

## Amendment 4, 2026-11-25 (a plain sentence that holds or loads a region is read by the page and applied at once, on a plate and on a tension coupon; asked for by the founder, drafted, not yet confirmed by the founder)

**Context.** The founder, 2026-11-25: "need to make the AI in our sfotware possible to change boundary conditions fast". Until now every such sentence went to a model, came back as a proposal, and waited for a tick: two waits for "fix the left edge". Where no model is set the chat could not hold or load anything. And on a tension coupon the chat answered that the test sets the grips, where his team asked to apply boundary conditions of their own ([ADR-0089](ADR-0089-only-unnotched-tension-under-d3039-or-no-standard-is-offered-until-its-abaqus-comparison-is-validated.md) amendment 8).

**Options.**
1. *The page's own patterns read a sentence that names its region, its support or its load in words this record already fixes, and apply it at once; anything looser stays with the model and its tick (chosen).* No model call, no wait, the same answer every time; the change is listed in a card and under History, and is undone there.
2. Keep the model for every sentence and drop the tick. Rejected: a model's reading is not certain, and the tick is what keeps a wrong reading out of the model ([ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md)).
3. A faster model. Rejected: still a wait and a cost for a sentence that needs neither.

**Decision.** `lib/plate-edits.ts` (`readPlateEdit`) reads one message into changes to a plate's two lists: a support by its name (held, fixed, clamped, encastre, pinned, simply supported, XSYMM, YSYMM, ZSYMM, frictionless, U1 to UR3), a moved support, a force (a total, by direction, by "tension" or "compression", or CF1 to CF3), a pressure on an area, and a removal ("free the left edge", "remove the pressure"). Regions are the sides, "all edges", the hole, the face, the tabs and "here" (the element clicked); units are read and converted. The words keep the directions of amendment 2 and of [ADR-0110](ADR-0110-abaqus-setup-words-are-answered-from-a-fixed-glossary-on-the-page-and-every-boundary-condition-and-load-is-drawn-on-the-model-and-listed-under-it-before-and-after-a-run.md). A message is applied whole or not at all: a question, a negation, a clause that names two regions without plainly joining them, or a word the patterns do not hold returns nothing and the message goes on to the next reader, the model's proposals where one is set. What cannot be done is said in the card, not guessed: a pressure on an edge, a region the plate does not have, a roller without a direction, and a moment ("A moment is not offered yet"). The chat's order (`lib/chat-route.ts`) gains the route `plate-edit`, after the questions about readiness and before the setup's own rows.

On a tension coupon the same sentence first carries the coupon over to a plate (`plateFromCoupon`): the same laminate, sizes and mesh, the test's grips as supports on the two tab regions and the pull as a moved support or a force, each said in the card ("Kept from the test"). It is done only when the sentence names an edge, side, tab or face a test does not set, so "hold the top" on a coupon is still the test's. The tree's Boundary conditions step has a button for the same, "Apply my own boundary conditions". Two supports that give one node two values for a direction are refused by name (ADR-0054 amendment 1).

**Evidence.** `npm test`: 560 passed, 1 skipped (2026-11-25), with `tests/plate-edits.test.ts` (11 tests) and the banks `tests/assistant-questions/plate.json` (31 questions: sentences applied by the page, refusals, two loose ones left to a model, a coupon carried over) and `fea-words.json`. `fea/tests/test_tension_input.py`: the coupon's grips stated as a plate's supports hold the same nodes in the same directions; `fea/tests/test_plate_kind.py` already holds that a coupon stated as a plate gives the coupon's answer on one mesh. The library's IM7/8552 [45/0/-45/90]s coupon and its carried-over plate, each on its own mesh: 16,211.23 N and 16,211.20 N at the grip. Browser (`tests/browser/studio.spec.ts`, chromium): a plate held and loaded by one sentence with no proposal card; a coupon carried over by a sentence and by the button. Not built: a moment, a remote displacement, an elastic support and an initial velocity, which his team's list also names. The first real-model run of the bank (run 45569608047, 2026-11-25) asked the two loose sentences: "stop the bottom edge from moving up or down" was proposed as z with no word that z was a choice (graded weak), and "the left side is bolted to a wall" was answered with a question, clamped or held, and nothing to tick (graded a failure against the bank). Since the engineer ticks what a model proposes, the model's instructions (`PLATE_SYSTEM`) now say to propose rather than ask where the region is clear: a fastening in everyday words (bolted, welded, glued, screwed, riveted, built into a wall) is proposed clamped with one sentence that says so and names pinned as the other reading, and a direction left open between two readings is proposed as the likelier with the same sentence. `api/tests/test_plate_proposals.py`: 55 passed. The run after the change (45570524338, 2026-11-25): the two banks, 7 questions a model reads, 6 hold, 1 weak, none fails; "bolted to a wall" is proposed clamped, and "up or down" is proposed as z with the sentence "I took up or down as out of the plate (z)" and how to ask for y (still graded weak: it chose without asking). UNVERIFIED: not deployed.

## Amendment 5, 2026-11-25 (a coupon whose setup was never built is carried over with the pull the test is given when none is written, and the step says what was kept; found by the founder on the live site, drafted, not yet confirmed by the founder)

**Context.** Minutes after amendment 4 went live the founder typed his own length and width on a tension coupon, left the tab length blank and pressed "Apply my own boundary conditions". The coupon's check asks for a tab length with a size of the engineer's own, so nothing had been built; the Loads step showed "1 mm pull", the pull the package gives when none is written, but the rows held no pull. The plate came across with its two ends held and no load, and said "Still needed: a load". The button also said nothing of what it had kept; only the chat's card did. Two hints on the plate's tree named the length axis x; the model's length runs along y ([ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md)).

**Options.** (1) Refuse to carry a coupon over until its own setup checks. Rejected: the missing row (a tab length) is one a plate does not need, and the engineer asked for boundary conditions, not for a tension test. (2) Carry it over with what the Loads step shows: the pull the check chose, or, where nothing was checked, the pull the test is given when none is written (`formDefinition.tension`, the same value the step shows); with no tab length the ends are held along their edges, and the words say so. Chosen. (3) Carry it over with no load, as before. Rejected: what the engineer saw is not what came across.

**Decision.** Option 2: `usual_pull` in `lib/plate-edits.ts`; `ownWords` adds "No tab length is set, so the ends are held along their edges." where the kept lines name an edge; the tree's Boundary conditions step shows the same words after the button (`own-kept`), until another kind is picked. The plate's two hints read "Length along y, bottom to top; width along x, left to right" and "0° runs along the plate's length, y".

**Evidence.** `npm test`: 560 passed, 1 skipped (2026-11-25), with the case in `tests/plate-edits.test.ts`. Browser (`tests/browser/studio.spec.ts`, chromium): the founder's case, 150 by 20 mm with no tab length, comes across held at Edge-Bottom and moved 1 mm at Edge-Top with nothing "Still needed", and the step says what was kept; the two specs beside it pass. UNVERIFIED: not deployed.


## Amendment 6, 2026-12-09 (an edge named by where it lies, a pressure spread as a sine, and every support read and refused said; not yet confirmed by the founder)

**Context.** Found when the product's AI was given a customer-style statement of a laminated plate on the live site, 2026-12-09. The statement named its edges as an engineer does, "all four edges" and the edges at x = 0 and at x equal to the plate's width; the model proposed a support on each edge and the guard dropped all four, since the quoted words name no side ("the quoted words do not name Edge-Left, and it is not where you clicked"). When the guard kept nothing the page then read the message with its own patterns and said nothing of the four supports it had dropped. The pressure, written as p0 sin(pi x / a) sin(pi y / b), had no place in the loads' schema, although the page's own patterns read a sine (`lib/plate-edits.ts`).

**Options.** (1) Leave edges by coordinate to the page's patterns. Rejected: a statement that holds them is read by the model, and the patterns would have to read the whole statement. (2) The guard places an edge by where it lies: "all four edges", "every edge" and "all round" name the four straight edges; "x = 0" the left edge and "x = the width" the right, "y" and the length likewise, in the plate's own length unit, the size this message sets or the form holds (chosen). A number in another length unit names none, and so does any coordinate where the message runs its x along the length ([ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md) amendment 9).

**Decision.** `_placed_at` and `plate_size` in `api/src/anisotropy_api/plate_proposals.py`; `PLATE_SYSTEM` tells the model how an edge is placed, that an edge held from sliding along itself through the whole thickness also holds the tilt that slides its faces (tilt_x on Edge-Left and Edge-Right, tilt_y on Edge-Bottom and Edge-Top), and what a sine is. A load carries `distribution` ("uniform" or "sine"); a sine is kept only on a pressure whose quoted words write it, its value the one at the area's middle, and the card says so. A pressure on a plate whose only area is the face is on the face whatever its words. The page lists what the guard refused, with why, whenever it refused anything, also when nothing was kept (`notApplied` in `components/studio/coupon-chat.tsx`).

**Evidence.** `api/tests/test_plate_proposals.py`: the edges placed by where they lie, the places that are not the edge refused with the reason, the size taken from the message or the form, the sine kept and refused; passed. Bank `plate`: "hold x = 0 and x = 25 mm in z". No real-model evidence yet.

## Amendment 7, 2026-12-09 (a pressure spread as a sine whose sentence writes the sine; not yet confirmed by the founder)

**Context.** Found when the product's AI was given a customer-style statement of a laminated plate on the live site, 2026-12-09. Its load paragraph wrote the pressure as a double sine over the plate in one sentence, with the amplitude and where it peaks in a clause of its own at the end. Read with the whole statement, the model quoted the words that hold the value and not the sine, and the guard of amendment 6 dropped the load ("a sine spreads a pressure whose quoted words write the sine"); the same sentence sent alone was read right. The plate stood with no load.

**Options.** (1) Ask the model to quote the sine. Rejected: the quote is also checked for the value, and one quote rarely holds both a formula and its amplitude. (2) Chosen: the sine stands when the quote writes it, or the sentence the quote stands in writes it and calls no pressure even (uniform, constant, evenly). (3) Read the whole message for a sine. Rejected: a sine named elsewhere ("a sine-shaped panel", the sine of an angle) would make an even pressure a sine.

**Decision.** `sentence_of` and `writes_sine` in `api/src/anisotropy_api/plate_proposals.py`: the sentence runs from the last full stop, semicolon or blank line before the quote to the first after it; a decimal point is no full stop and one line break does not end it.

**Evidence.** `api/tests/test_plate_proposals.py`: a quote with the value and not the sine kept as a sine where its sentence writes one, and refused where the sentence writes none or calls the pressure uniform; passed. No real-model evidence yet: the plate bank's next Assistant check.

## Amendment 8, 2026-12-15 (a sine pressure's peak, named by a symbol, read from its sentence; not yet confirmed by the founder)

**Context.** The real-model Assistant check of 2026-12-15 asked the plate page to press its upper face down with a sine whose peak is a symbol, given further on in the same sentence ("q = q0 sin(...) sin(...), where q0 = ... kPa"). No load was kept. What the model proposed could not be seen, because the check's harness did not show what the guard refused. One reading the guard refuses, and that a model gives naturally, quotes the words that place the load and write the sine and gives the peak's value from later in the sentence. The guard then dropped it, because the value is not in the quote.

**Options.**
- (a) Tell the model to quote the peak's value too. Rejected on its own: it is a sentence, not a check.
- (b) Read the value of any load from its whole sentence. Rejected: a uniform pressure or a force would then take any number the sentence writes.
- (c) Read the value from the quote's sentence only for a pressure spread as a sine whose sentence writes the sine. Chosen. It is the same sentence amendment 7 reads the sine from, so the load's words are read as one.

**Decision.** In `plate_guard`, a pressure spread as a sine whose value is not written in its quote keeps that value when the quote's sentence (`sentence_of`) writes it, whole. A uniform pressure, a force and a value only another sentence writes are dropped as before. The check's harness now shows what the guard refused, as the page does ("Read, but not applied"), so the next run says why a load was dropped if one still is.

**Evidence.** `api/tests/test_plate_proposals.py` (2026-12-15, passed): a made-up sine with its peak as a symbol keeps the value its sentence writes; a value the sentence does not write, a number inside a longer one, a uniform pressure and a value from the next sentence are dropped. Without the change, the new test fails. No real-model evidence yet: the plate bank's next Assistant check.


## Amendment 9, 2026-12-15 (an edge held along itself through its full thickness also holds the matching tilt; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-15, by a plate whose edges were held at their full depth: each edge could neither move out of plane nor slide along itself at any height. A shell's node holds a slide at its mid-surface only. The slide at other heights is the mid-surface slide plus the height times the tilt, so holding it at every height also holds the tilt (about x for a slide along y, about y for a slide along x). The plan's holds took the slide and the out-of-plane direction and left the tilt free. The edge was then held more softly than stated, and on a thick plate the deflection came out about one percent larger.

**Options.**
1. *Tell the model to add the tilt.* Rejected: the model chose the directions the words name. The tilt follows from them by mechanics, which is the software's to apply, as a worked-out value is (ADR-0207).
2. *The server adds the tilt of each slide held on a straight edge whose words hold it through the thickness (chosen).* The words count when they are in the hold's quote, or before it in the same sentence with no full stop between ("held across the full thickness: the left edge ...; the bottom edge ..."). The step's line and working say so. Only the tilt of a slide held is added. A hold out of plane alone, the bending tilt about the edge's own line and any other edge are left as written.
3. *Make every simply supported edge hold the tilt.* Rejected: a support's words decide it, and a plate's simple support on this page holds z alone (the chat's rule).

**Decision.** Option 2, in `planner.thickness_tilts`, applied to a plan's hold steps.

**Evidence.** `api/tests/test_planner_hold_thickness.py`, all made-up statements. Two edges held across the full thickness gain the tilt about x (slide along y) and the tilt about y (slide along x), and their lines say so. The same holds without the words, or with "through the thickness" in another sentence, are kept as written. A hold out of plane alone gains nothing. The planner, orchestrator, plate-proposal and bank tests pass (479).

## Amendment 10, 2026-12-17 (a pressure's area named by the sentence its quote stands in; not yet confirmed by the founder)

**Context.** Found by the real-model check of the plate bank, 2026-12-17: a sine pressure stated as "press the upper face down with q = q0 sin(...) sin(...), where q0 = ..." was read with its formula as the quote. On a plate with tabs the face is not the only area, so the rule that a pressure on the plate's only area stands (amendment 6) did not apply, and the load was dropped: "the quoted words do not name Face". The sentence names the face; the quote only starts after it.

**Options.** (a) Tell the model to quote from the region's name on: rejected alone, the model already quotes what writes the value, and a quote with the sine's whole formula is what amendment 7 asks for. (b) A pressure on an area stands where the sentence its quote stands in names that area and no other area on offer: chosen. It follows amendments 7 and 8, which read a sine and its peak from the same sentence. A force is not read this way: its region and direction are words of its own quote.

**Decision.** `plate_proposals.plate_guard`: a pressure whose quote does not name its area, on no click, stands when `sentence_of(message, quote)` names the area (`_names`) and names no other area on offer. A sentence that names no area, or names a tab too, still drops it with the reason as before.

**Evidence.** `cd api && uv run pytest tests/test_plate_proposals.py`: 79 pass; the new test (a made-up plate with tabs, a sine pressure on "the top surface") fails without the change. What a real model makes of the bank's question: UNVERIFIED until the Assistant check runs again.


## Amendment 11, 2026-12-20 (a hold's height said after the words that name it, in the same sentence; not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-20, by a square plate whose four edges were "simply supported" with the way each was held written after those words, in brackets in the same sentence, "through the full thickness" among them. The plan quoted the first words for each hold. Amendment 9 reads the height only in the quote or before it, so the holds took the slide at the mid-surface and left the tilt free. The edges were held more softly than stated: the deflection and the stresses at the middle stayed within 0.1 % of the exact 3D solution, but the shear through the thickness at the edges' middles was 3 % and 30 % off.

**Options.** (a) Tell the model to quote the bracket too: rejected alone, a quote of the first words names the hold and is right. (b) Read the words after the quote too, to the end of its sentence, stopping where they turn to another edge ("..., and the bottom edge along x across its full thickness"): chosen. (c) Hold the tilt on every simply supported edge: rejected as in amendment 9.

**Decision.** `planner.thickness_tilts` reads the quote, the words before it in its sentence (as before) and now the words after it in its sentence up to a word naming another edge (`OTHER_EDGE`: left, right, bottom, top, other, opposite and the like before edge or side, or an edge placed by "x =" or "y ="). A full stop ends it. "Across its full thickness" now reads as "across the full thickness".

**Evidence.** `api/tests/test_planner_hold_thickness.py`, made-up statements: a height in brackets after the quote holds the tilt; the same after a full stop does not; words that turn to the bottom edge are not the left edge's. A hand-set run of the same plate with the tilts free gives the live run's two edge shears (`.local` control notes, not public).

## Amendment 12, 2026-12-21 (a hold through the thickness said by the faces it runs between or by every height; not yet confirmed by the founder)

**Context.** PL6 (live 5abf198c) held its sides between its two faces in words, and PL5 at every height, also in words. Neither was read as through the thickness, so the edges were held at the mid-surface only (proved: control I hand-set so reproduces the live numbers to 0.03 %).

**Decision.** `planner.THROUGH_THICKNESS` also reads a hold said to run from the bottom (lower, under) face, side, surface or skin to the top (upper) one, either way round, and one said to hold at every (any, each, all) height through the laminate, thickness, plate or section and "through the laminate's thickness or depth". The tilt of each slide held is added as before.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words.py`.

## Amendment 13, 2026-12-21 (a plate offer in in-ksi or m-Pa; not yet confirmed by the founder)

**Context.** PL8 (live 8bf43a5c) was stated in inches and ksi. The form's units were set to in-ksi, and every later proposals request answered 422 because `PlateOffer.stress_unit` took only MPa or psi. The page reported it as free-text reading being unavailable.

**Decision.** `PlateOffer.stress_unit` takes each model system's own stress unit (MPa, Pa, psi, ksi); the check that force and pressure share one system pairs N with MPa or Pa and lbf with psi or ksi.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_4.py tests/test_plate_proposals.py`.

## Amendment 14, 2026-12-21 (a hold said to cover the span between the faces or every z; not yet confirmed by the founder)

**Context.** PL7 held its boundary at every point between its two surfaces and PL8 at every z, in words that amendment 12 does not read, so each would have been held at its mid-surface only.

**Decision.** `planner.THROUGH_THICKNESS` also reads "between" the bottom (lower, under) and top (upper) face, side, surface or skin, either first, and a hold at or for every (any, each, all) z or value of z, not followed by "=".

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_4.py`.

## Amendment 15, 2026-12-21 (a support named, then spelled out for every edge in the next sentence; not yet confirmed by the founder)

**Context.** PL8 named its supports in one short sentence and said in the next how every edge is held, through its thickness. Amendment 11 ends the reach of thickness words at a full stop, so a plan quoting the first sentence would hold the edges at the mid-surface only.

**Decision.** Where the sentence after the quoted one opens on every edge (each, every, all, all four, both edges, sides or boundaries) and holds through the thickness before it turns to one other edge, the tilts are held too. A next sentence about one edge says nothing of the others.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_4.py`.

## Amendment 16, 2026-12-21 (a hold over a panel's depth; not yet confirmed by the founder)

**Context.** PL9 held its sides through the depth of the part, called by its own name, which `THROUGH_THICKNESS` read only for a plate or a laminate.

**Decision.** The thickness or depth may be a panel's, skin's, sheet's, section's or wall's as well.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_5.py`.

## Amendment 17, 2026-12-22 (a hold for the whole thickness, said of any side; not yet confirmed by the founder)

**Context.** A support told as what a side may not do, for the full thickness, was held at the mid-surface only: the words before the thickness were read as through, across or over, and the next sentence only when it opened with each, every or all edges.

**Decision.** `THROUGH_THICKNESS` also reads for, along, in or throughout the whole, full, entire or complete thickness, and `EVERY_EDGE` a sentence that opens with a, an or any edge or side.

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_7.py`. The real-model check of the planner and draft banks: no evidence yet.
## Amendment 18, 2026-12-22 (a load's number is read whole; not yet confirmed by the founder)

**Context.** "Pull the right edge with 1,200 N" was read by the page's own patterns as 1.2 N, or split at the comma.

**Decision.** `lib/plate-edits.ts` reads numbers with the one reader the other pages use (`lib/numbers.ts`), and never splits a message inside a number. Three figures after a comma are thousands; one or two are a decimal.

**Evidence.** `npx tsx --test tests/plate-edits.test.ts`.

## Amendment 19, 2026-12-22 (a hold at every level, or whatever the height; not yet confirmed by the founder)

**Context.** Two statements held their edges at each level of the laminate, and at any height said not to matter. Neither was read as a hold through the thickness, so the edges' tilt would have been left free and the plate solved softer than stated.

**Decision.** `planner.THROUGH_THICKNESS` also takes a level, depth or point of the laminate after at, for or on every, and a height said not to matter ("regardless of height").

**Evidence.** `cd api && uv run pytest tests/test_plate_unseen_words_8.py`.

## Amendment 20, 2026-12-27 (a load's unit is read whole, by the page and by the check of what the model writes; not yet confirmed by the founder)

**Context.** "Pull the right edge with 2 kN/cm" was read by the page as 2 kN and applied as 2000 N in total, with no word that "per cm" was dropped. "200 kg" was taken as 200 N, and "3 kN/m²" on an edge as 3 kN. A plan or a proposal the model wrote was no better held: a proposal of "2 kN/cm" entered the plate as 2 N.

**Decision.**

- `lib/load-units.ts` reads all of what stands after a number: a force, a force over a length, a pressure, a length, an angle, a moment, no unit, or a unit the page does not know. After "each", an "in" is the word and no inch, unless the edge's own length follows it ("each in of the edge"). "Push the left and right edges with 2 kN each in" is 2 kN on each edge, and the line says "each in" was read as inward and not per inch. With one edge or with a pull it is asked about, and so is "every in" at the end of the words.
- A load per length on a straight edge is multiplied by that edge's length (the plate's length for the left and right edges, its width for the top and bottom ones). The total is what the plate keeps, and the line says the working and that: "2 kN/cm on 250 mm = 50 kN in total, kept as it is if the plate's size changes later".
- The page asks, and changes nothing, for a load per length on a region with no one length (the hole, the face, a tab, a box), on part of an edge, changing along it, or with only one of its two units; for a pressure on an edge; and for a unit it does not know. A mass is said back with its weight.
- Beside a load per length, any word the page does not know is asked about. A plain total is asked about only where a word near it hints at a length ("a running tension of 40 N", "a force intensity of 2 kN"), at a share of many ("at every node"), or at a part of the edge or a change along it ("over half of it"). Any other word leaves it the total it says.
- A message that says to move or displace by an amount is never made a force. "0.05 in tension" can be a distance or a force, so it is asked about; "move the edge 0.05 in x" is asked about on a plate stated in mm, and is 0.05 in on one stated in inches.
- On the server `api/src/anisotropy_api/plate_loads.py` holds the same rules for a plan's steps (`planner.check_plan`, `setup_tools.change_setup`) and for proposals (`plate_guard`). It uses the shared unit check `units_kept.py` (ADR-0144). A load whose unit was left off, cut short or changed is refused; the plan is made again once, and then the engineer is asked for the value with its unit. "Each in" on one edge, or with a pull, is asked about there too. Numbers are taken by list, as words are: a percent, a fraction, a factor, a coordinate or a length that is not the plate's own, said with a load, is asked about, and so is a load called one per length anywhere else in the message. With a load per length, any other part of the message that is not a known other matter (a hold, another load, the plate, a question, a run) is asked about, and a length said with it must be its own edge's. A plate's size said after a load per length is set before it.
- A hold, a move, a turn and a pressure are put on the whole of their region too, so one said of a part of it, or changing along it ("clamp the lower third of the left edge", "move the edge 0.4 mm at the top and 0.2 mm at the bottom"), is asked about, on the page and on the server. It asks at the words of a part or a place that stand with that region: a share, a length along it, an end or a side of it, a thing the load stands under or over, a value that changes along it. Any other word leaves it on the whole region, for asking at every unknown word was tried first and stopped 13 of 18 published plate statements. So that no wording is missed in silence, the line of every hold, move, turn and load says where it was put, "on the whole left edge (350 mm)", and so do the lines of what is applied beside the result. The question says how to load a part, by a box drawn on the plate; a drawn box takes a load only where the load's own words name it, never where it is named for a result or as what is left out, and the plate named beside it is asked about. The patterns are the server's (`plate_words.py`), and the page reads them from `lib/plate-part-words.json`, written from them. In a trial solve a move of half an edge gave 194 MPa where the move of the whole edge, which was shown, gave 156 MPa.
- A refused load of a proposal is shown open on the card, not folded away, and with no card the page's patterns no longer read the message again as a plain force.

**Consequences.** The load kept is the total, so a later change of the plate's size does not change it. The server takes a load only in words it knows (`plate_words.py`): each step is held to the part of the message that names its own region, so one number with two units in one message is no longer taken in either; and a word nobody listed is asked about, which some right messages will meet. A total said to act over part of an edge is asked about there. `repair_load.py` comes in with `units_kept.py`, which uses three of its patterns.

**Evidence.** `npx tsx --test tests/plate-load-units.test.ts tests/plate-part-of-region.test.ts tests/setup-tools.test.ts tests/studio-plate.test.ts`, `cd api && uv run pytest tests/test_plate_loads.py tests/test_plate_part_of_region.py tests/test_setup_tools.py tests/test_plate_proposals.py tests/test_units_kept.py`, and the plate's scenario in `tests/browser/studio.spec.ts`. No real-model check yet.
