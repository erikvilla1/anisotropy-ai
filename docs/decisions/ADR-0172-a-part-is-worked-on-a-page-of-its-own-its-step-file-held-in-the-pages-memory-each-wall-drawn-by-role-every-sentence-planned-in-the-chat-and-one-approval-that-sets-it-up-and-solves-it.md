# ADR-0172: A part is worked on a page of its own, its STEP file held in the page's memory, each wall drawn by role, every sentence planned in the chat, and one approval that sets it up and solves it

- Status: Proposed; a hole, an edge or a corner picked on the part says what it is, and a hole drawn from named sizes is changed there, since amendment 13; a question asked back on a setup not ready lists the steps read above it, since amendment 1; its `part-agent` bank, which waited, is asked by the free checks and the real-model run since [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) amendment 12; a layup designed on the page, answered in the chat with Apply and Keep and its tables in the results, since amendment 2; a repair on a wall worked by hand on the page, its site ringed on the part, its answer in the chat and opened in the repair page at the wall's load, since amendment 3; a question of rules or theory answered in the chat from our reference pages, not planned, since [ADR-0127](ADR-0127-the-wings-references-are-three-pages-in-our-own-words-design-rules-test-methods-and-allowables-searched-by-subject-with-the-wings-theory-each-section-with-the-other-words-it-is-asked-by.md) amendment 1; points read listed in the model tree, their displacements in the results and the answer, since amendment 5; a material stated by its constants listed, and a result with no strength ratio says why, since amendment 6; a part opened as the open-hole coupon goes to the FEA page with every message said on it, since amendment 7; where it fails first, by which criterion and at what factor on the loads answered from the result and the place marked on the part, since amendment 8; the largest stress and the load at first ply failure answered from the result, and the largest fibre stress marked, since amendment 9; a part followed to failure shows its curve with the stages numbered, the stages in a table and each ply's failures drawn, since amendment 22
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes"; the workspace layout "Chat right", 2026-11-21) | Drafted by: Claude Code
- Related: [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map; the drawing, amendment 3), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup and its check), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (the solve), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (the solve as a job), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (the plans), [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (the canvas shell), [ADR-0162](ADR-0162-the-wings-stage-is-the-wing-in-3d-its-boxs-walls-coloured-station-by-station-from-the-engines-lowest-ply-margins-a-part-clicked-named-with-its-own-values-and-the-drawings-one-tap-away.md) (the wing in 3D and its legend), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the plan card), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md), [ADR-0001](ADR-0001-deterministic-engine.md), `app/workspace/part/page.tsx`, `components/workspace/part-*.tsx`, `lib/part-page.ts`, `tests/browser/part.spec.ts`, `tests/fixtures/part-page/`
- Area: website, api, fea

## Context

- Slices 1 to 4b of the general part agent read any part from a STEP file into a part map and a light drawing of its walls (ADR-0167, amendment 3), check a setup stated on it (ADR-0168), solve it in CalculiX (ADR-0169) as a job (`/v1/part-solves`, ADR-0170), and plan an engineer's sentence into that setup and the solve (`/v1/part-plans`, ADR-0171). No page used them, and the `part-agent` question bank waited for one.
- The wing (ADR-0118, ADR-0162) and the repair (ADR-0135) are worked in the canvas shell of ADR-0134, layout D, "Chat right": the model across the window, the chat full height on the right, a results card under the model, the model tree folded to an icon rail. Their chats plan on the card of ADR-0144.
- A part is not a kept project. The plans take the map and the setup with each request and name no project (ADR-0171, migration 0020), and the STEP file is customer data that the API keeps beside a solve's job only while it runs (ADR-0170).
- The founder asked for a calm, minimal page with an agentic feel, the engineer seeing no verification internals, built from the components that exist.

## Options considered

1. **A page of its own in the canvas shell, the file in the page's memory, the setup made only by approved plans (chosen).** It is built from the wing's and the repair's parts: the shell, the 3D frame, the legend, the plan card. Nothing of the part is stored, so a reload starts again from the file.
2. **A part as a kind of project kept by the service.** A part could then be reopened, but the store would keep a customer's STEP file and its map. ADR-0170 keeps the file only while a solve runs, and no store of a part exists. Rejected for now: reading the file again costs a few seconds.
3. **The part inside the CAD page or the coupon's FEA page.** Their model trees and chats are about a coupon or a wing, and a part's setup is something else. Rejected.
4. **A model tree whose setup can be edited by hand.** Every change would then need a second path to the setup's check, beside the plan's. The setup is shown read-only, and changes are made by planning a sentence (ADR-0171). Rejected for this slice.
5. **Drawing the part from the map alone, or from the solve's mesh.** The map holds no triangles, and the mesh exists only after a solve. The drawing of ADR-0167 amendment 3 is light and comes with the map. Rejected.
6. **Colouring the solved part element by element.** The part-result gives each wall's lowest strength ratio and no field (ADR-0169). Each wall is coloured by the strength it uses, on the wing's scale. Fields wait for a result that holds them.

## Decision

- **The route.** `/workspace/part`, "FEA · Part analysis", runs in the canvas shell. It has one entry, "Bring a part (STEP)", on the projects' chooser and on the FEA start. A file whose name is not `.step` or `.stp` is refused before anything is sent.
- **The file.** A dropped or picked file goes to `POST /v1/part-maps` as `file_base64` alone; its name goes nowhere. The page keeps the file in memory only, to send again with the solve.
- **The model.** Each wall is drawn from the drawing in its role's quiet tone, with its edges as thin lines. Pointing at a wall or picking it names its id, the file's name for it and its role.
- **The chat on the right.** It opens with what the file was read as and what it does not say (`kind.open`). Each message goes to `POST /v1/part-plans` with the map and the setup the page holds, never the drawing. The plan is shown on the card of ADR-0144: its steps, a question back answered by the next message, a service not offered in the catalog's words, a plan capped.
- **One approval.** "Approve and solve" posts the map, the setup and the plan's base. The page then takes the setup and the check that come back, lights the walls and edges the plan touched, and starts `POST /v1/part-solves` with the file. It reads the job every 2 s and says the stage in plain words. The solve step is reported with its job: running after the POST, then done or failed once the job ends (skipped when no job started). Each answer step is given from the result and reported.
- **A refusal.** A part the solve refuses, too large for instance, has its one sentence shown as the chat's answer.
- **The results card.** It shows the verdict, the largest displacement and where, the lowest strength ratio with its wall, ply, angle and mode, each support's force and moment, and the balance checks as one plain line. Details hold the basis, every wall by its ratio and every support. The walls are coloured by strength used under the wing's "Strength used" legend.
- **The model tree.** It lists the part, its walls and, read-only, the setup as plans left it: regions and layups, supports, loads and the criterion.
- **A phone.** The shell's Results and Assistant tabs.
- **No arithmetic.** The page computes no number (ADR-0001). A layup's thickness is the check's; a support's force is shown by its components, as given; strength used is a colour only, never printed. The solver's own checks, whose sentences name the tool, are never shown (ADR-0091).

## As built (2026-12-03)

- **The page:**
  - `app/workspace/part/page.tsx`;
  - `components/workspace/part-workspace.tsx` (the shell, the stages, the status line);
  - `part-context.tsx` (the file, the map, the setup, the check, what was touched, the solve and its polling);
  - `part-stage.tsx` (the drop, the legend, the card's slots, the wall named over the model);
  - `part-model-3d.tsx` (the walls and edges);
  - `part-rail.tsx` (the tree);
  - `part-chat.tsx` and `part-plan.tsx` (the chat and the plan card).
- **Words and readers:**
  - `lib/part-page.ts` holds the page's words and readers: stage words, result rows, the verdict, a wall's colour, the setup's rows, the answer steps' answers.
  - `lib/plan-kinds.ts` follows a part's solve step from the job.
  - `lib/studio-api.ts` holds the part routes' types and calls, with their failure words in `lib/studio-copy.ts`.
- **Entries:**
  - `lib/workspaces.ts` (`PART_HREF`, `PART_ENTRY`), `components/workspace/chooser.tsx`, `fea-start.tsx`;
  - `lib/site-nav.ts`, which hides the site's header on the page.
- **The plan card.** The usual reading's chip in `components/studio/plan-card.tsx` became optional: the part's page has no other reading to fall back on.
- **Checks:**
  - `tests/assistant-questions/plan-faults.ts` knows that a part's `solve` is its run.
  - The `part-agent` bank still waits, with the reason: the harness's talk reads no page `part`, the real-model run posts to a project's planner, and the site check has no STEP file to drop. `scripts/site-check/plan.ts` says the last of these.
- **The browser test.** `tests/browser/part.spec.ts` plays the API from its own answers:
  - the map, the drawing and the polled solves are recorded from a running API on the fea library's public parts (the product's example wing, the skin panel) by `scripts/make-part-page-fixtures.py` into `tests/fixtures/part-page/`;
  - the plans and approvals are the API's contract (`tests/fixtures/planner/part-*.json`, now with `part-approve-answered.json`).
- **Pictures.** With `PART_SHOTS` set to a folder, the test also pictures the page beside the wing's at 1440×900, 1568×717 and 390×844.

## Why (evidence)

- `npx tsx --test tests/part-page.test.ts tests/plan-kinds.test.ts`: 19 pass. These cover the stage words, the result rows in the result's own digits, the verdict, the setup's rows and the answer steps.
- `npm test`: 822 tests, 821 pass, 1 skipped, 0 fail. `npm run typecheck` exits 0.
- `BROWSER_CHANNEL=chromium npx playwright test -c playwright.studio.config.ts tests/browser/part.spec.ts`: 5 scenarios pass, plus 6 pictures when `PART_SHOTS` is set. The scenarios are:
  - the wing dropped, drawn, pointed at, planned, approved, solved stage by stage and reported `5 running <job>` then `5 done <job>`;
  - the panel's answer step reported `6 done`;
  - a refusal for size shown in the chat, reported `5 failed <job>`, `6 skipped`;
  - a question back, then a service not offered;
  - both entries, and a file that is not STEP.
- The pictures beside the wing's page at the same sizes show the same shell, panels and type. Where the two differ, the part's page differs by its content: a shorter card, rows of numbers in the answer column, one view in place of the wing's two. Two defects the pictures showed were fixed: a region's layup squeezed its name into one word a line, and the file's name was set in a label's small capitals instead of the title's type. UNVERIFIED in Firefox and WebKit.

## Consequences

- An engineer can take any part from a STEP file to a solved answer in one page, in sentences, with one approval for each change.
- Nothing of the part outlives the tab. A reload, or another file, starts again from the file, and the plans already made belong to the part before.
- The setup changes only through a plan. Editing a value by hand needs the tree to grow fields and a check path of its own.
- The page depends on the drawing's shape (ADR-0167 amendment 3), the part-result's fields (ADR-0169) and the plans' contract (ADR-0171). The fixtures are written again when any of these change.

## How we will know it was wrong

- Engineers ask to reopen a part they worked on, or lose work to a reload, more than once in a month of use: then a part becomes a kept project (option 2).
- A plan's change takes more than two messages where a field in the tree would take one, in more than a quarter of the plans made on the page: then the tree becomes editable (option 4).
- A part's drawing over 60,000 triangles is coarsened until the walls cannot be told apart on the page.

## Amendment 1, 2026-12-04 (a question back lists what was read above it; not yet confirmed by the founder)

**Context.** The first real-model check of the `part-agent` bank (run 47226619654) found the card of a question asked back on a setup not ready weak (criteria 3 and 5): it showed the question alone, and the layup and the clamp the sentence gave were not on it. Since [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) amendment 1 such a question keeps the steps read. The card of ADR-0144 showed a question with nothing above it.

**Options.**
1. The plan card with its steps and no Approve. Rejected: its heading counts steps to approve, and a question is never approved.
2. The question's card, with the steps read listed above the question. Chosen: the coupon's proposal card shows what it read above its question in the same way ("Read from your message").

**Decision.** `PlanFrame` (`components/studio/plan-card.tsx`) shows a question with steps under "Read from your message:", one line each (`plan-read`), the server's check left out. The solve's line carries its basis. The question follows, then "Answer here, and the plan is made again with your answer." There is no Approve. A question with no step, which is every other page's, shows as before.

**Evidence.**
- The browser test "a solve on a setup not ready is asked back with what was read listed above the question, and nothing is approved" (`tests/browser/part.spec.ts`), on the API's answer `tests/fixtures/planner/part-plan-not-ready.json`, checks that the card holds three lines (the layup, the clamp, the solve with its basis), no setup id, the question and no Approve, and that the tree is unchanged.
- `BROWSER_CHANNEL=chromium npx playwright test -c playwright.studio.config.ts tests/browser/part.spec.ts --trace off`: 6 passed, 6 pictures skipped (2026-12-04). This ran from a copy of the branch with `node_modules` hard-linked in, because Turbopack refuses a `node_modules` symlinked from outside the project.
- A picture of the card, looked at once and not kept, reads as described. UNVERIFIED in Firefox and WebKit.
- `npm test`: 829 tests, 828 pass, 1 skipped, 0 fail. `npm run typecheck` exits 0.

## Amendment 2, 2026-12-04 (a layup designed on the page: its rounds in plain words, its answer with Apply and Keep, its tables in the results; not yet confirmed by the founder)

**Context.** [ADR-0173](ADR-0173-a-parts-layup-is-designed-region-by-region-from-the-resultants-its-walls-carry-the-lightest-stack-of-a-rule-abiding-family-that-reaches-the-stated-strength-ratio-solved-again-until-it-settles-and-verified-by-the-last-solve.md) (slice 5a) designs a part's layup and fixes the contract the API (slice 5b) and this page (slice 5c) build on at once: a plan's `design` step in place of its solve, `POST /v1/part-designs` and its job polled as a solve's is, and the answer `anisotropy.part-design.v1`, whose designed setup the engineer has not taken yet. The founder's direction for the page stands: calm and minimal, the numbers in the results card under the model, the chat answering short and plain first.

**Options.**
1. The designed setup made the part's as soon as the design ends. Rejected: the page's rule is that nothing changes until the engineer says so, and a design that falls short would put on the part a layup that does not reach its target.
2. A second plan, "apply the designed layup", planned and approved in the chat. Rejected: the design's own answer already holds the setup, checked ready by the setup's check (`setup_check`), so a plan would cost a model call and a card for one yes or no.
3. Two buttons under the design's answer, Apply this layup and Keep the current layup (chosen). Apply sets the page's setup to the answer's `setup` and colours the walls by its `part_result`, the verifying solve; Keep changes nothing. No undo: a later plan changes a layup as any plan does.
4. The answer in the design's own sentences (`says`, `short[].says`). Rejected: they name a region by its setup id, the criterion by the engine's name and the material by its dataset. The page words the answer from the fields, walls by their role, as it words a solve's.
5. The design's tables in the chat. Rejected: the chat would carry two tables of numbers. They go in the results card's details, where a solve's tables are.

**Decision.** Option 3, worded as option 4, with the tables of option 5:
- **The plan card.** The design step's line is shown as the server writes it. The approval's button reads "Approve and design".
- **The design.** After the approval, the page sends `POST /v1/part-designs` with the file, the map, the setup the approval left and the step's `design` as the server wrote it, then reads the job every 2 s. The step's note follows the job's stages in plain words: "Checking the setup", "Meshing the walls", "Solving, round 1 of up to 4", "Sizing the layups, round 1". The step is reported with the design's job as it starts and as it ends, as the solve is.
- **A refusal.** A design refused at its start (422), failed or stopped is said as the chat's answer, as a refused solve is. The answer steps after it are skipped.
- **The answer in the chat.** It leads with "Designed: every region reaches 1.5", or "Fell short: the skins and spars (W1 to W4) reach 2.57, below 4" with why. Then come the walls' mass after and before, and one line per designed region: its walls in words, its start → its choice with their plies, and its lowest strength ratio in the verifying solve, with where. The basis follows in two sentences: first ply to fail, not the part's ultimate strength; static and linear only, and a region made thinner is not checked for buckling. A design that fell short still offers Apply, and says above it that the layup does not reach the target and, where it is so, that it is the strongest found within the plies allowed. Answer steps are asked of the verifying solve.
- **The results card.** It shows the verdict, the walls' mass and each designed region's plies and ratio. Its details hold two tables: each region's start → chosen, mass and lowest strength ratio with where; and each round's plies solved, the solve's ratio, laminate theory's on the loads its walls carried, the stack chosen and whether it changed, with how the loop ended in the design's words.
- **Apply.** The tree's regions take the designed setup, with each region's thickness and mass the design's own (`regions[].chosen`). The walls are coloured by the verifying solve under the strength-used legend. Nothing else changes, and the next sentence is planned on the designed setup. Apply is offered only while the page's setup is the one the design started on and no later solve or design has taken its place.
- **Numbers.** A ratio is shown to three figures, with more where three would put it on the other side of the target: 1.4996 is never 1.50 beside 1.5. Nothing is computed (ADR-0001).
- **Where it is built.** `lib/part-design.ts` holds the words and rows, `lib/studio-api.ts` the routes and the reader, `lib/plan-kinds.ts` the design step. On the page: `components/workspace/part-context.tsx`, `part-chat.tsx`, `part-plan.tsx`, `part-stage.tsx` and `part-workspace.tsx`.

**Evidence.**
- `npx tsx --test tests/part-design.test.ts`: 10 pass (2026-12-04, after joining slice 5b). They cover the job and the answer read, the stage words, both answers word for word, the ratio's digits, the two tables, the tree after Apply and the design step's views and reports.
- `npm test`: 839 tests, 838 pass, 1 skipped, 0 fail, after joining slice 5b. `npm run typecheck` exits 0.
- `BROWSER_CHANNEL=chromium npx playwright test -c playwright.studio.config.ts tests/browser/part.spec.ts --trace off`: 10 passed, 9 pictures skipped, twice, and again with 3 workers fully parallel (2026-12-04). The four new scenarios are:
  - a design planned, approved, its rounds ticking, its answer and tables, then Apply changing the tree and the walls' colours and nothing else;
  - Keep, changing nothing;
  - a design that fell short;
  - a design refused at its start (422).
- Broken on purpose and put back (2026-12-04): with the tree after Apply given the start's plies and thickness, `tests/part-design.test.ts` fails on "10 plies, 1.463 mm" where the design gives 1.829 mm.
- The plan and its approval the browser tests run on are the server's own answers: `tests/fixtures/planner/part-plan-design-wing.json` and `part-approve-design-wing.json`, written by `api/tests/test_part_plans_api.py` (`test_the_wing_set_up_and_designed_in_one_sentence_is_the_pages_design_contract`) for the sentence the tests type, which also checks that the page's design is of the setup that approval leaves (its regions, target and most plies).
- The designs the page is shown are real, made by `python -m anisotropy_fea.part_design` on the fea library's public product wing at 8 kPa, allowed 16 plies, in this container (`tests/fixtures/part-page/part-design-wing-running.json`, `part-design-wing-done.json`, `part-design-wing-short.json`). At a target of 1.5 it was designed in 212 s and settled on its second solve. At an unreachable 4 it fell short in 256 s. They were run with the regions named, so their `regions_stated` is true where the server's plan leaves the regions to the design; the page does not read it.
- The API's own answers of a design job, the public panel designed through the route by the real tools (`part-design-running.json`, `part-design-done.json`, ADR-0174), are read by the page's reader in `tests/part-design.test.ts`.
- Pictures at 1440×900, looked at once and not kept, showed two defects, both fixed. The card's rows wrapped to four lines each. The regions table ran past the details beside the open tree.
- UNVERIFIED: Firefox and WebKit.

## Amendment 3, 2026-12-04 (a repair on a wall: its stages in plain words, its answer short first, its site ringed on the part, its tables in the results, Open in the repair page; not yet confirmed by the founder)

**Context.** Slice 6 repairs any wall of a customer's part. Its contract binds three parts at once: the fea method (6a, ADR-0175, `anisotropy.part-repair.v1`), the API and the planner (6b, ADR-0176: `POST /v1/part-repairs` and its job, and a plan's `repair` step in the solve's place), and this page (6c). The part is solved as it is set up, the wall's largest in-plane running load within the repair's reach is found, the engine's stepped patch repair is cut from the wall's own layup along that load, and it is worked by hand: the repair's one description ([ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md)) and its stepped lap's shear-lag hand calculation ([ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md)). The engine gives no strength for a repair ([ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md)): every answer carries "Not the repair's strength: the adhesive yields before it fails." The repair page already solves, sweeps, follows and reports a repair from its file ([ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md)).

**Options.**
1. The repair's answer in its own sentence (`says`). Rejected: the page words a solve's and a design's answers from their fields, and `says` is the fea package's, which this page cannot hold to the product rules (never a ratio of the two loads, "elastic limit load" never "limit load" alone). It is read by no part of the page.
2. The repair page opened in a new tab, or its URL carrying the repair. Rejected: the repair page keeps one repair in this browser (ADR-0135), and a URL would carry the engineer's layup and sizes into history and logs.
3. "Open in the repair page" writes `repair_file` where the repair page keeps its repair (`REPAIR_STORAGE_KEY`) and goes to `/workspace/repair`; the repair page works it at its stated load, the wall's (chosen). When the repair page keeps a different repair, the button first says it will replace it, naming it, with "Replace it and open" and "Keep that repair".
4. The repair's site shown by colouring the wall. Rejected: the wall is already coloured by role or strength used, and the repair is a 100 mm patch on a 2,000 mm wing. A ring of the repair's width at the site, drawn over the part, shows where and how large.

**Decision.** Option 3, worded from the fields, with the ring of option 4:
- **The plan card.** The repair step's line is shown as the server writes it, after "Check the setup before the repair". The approval's button reads "Approve and repair".
- **The repair.** After the approval, the page sends `POST /v1/part-repairs` with the file, the map, the setup the approval left and the step's `repair` as the server wrote it, then reads the job every 2 s. The step's note follows its stages in plain words: "Checking the setup", "Meshing the walls", "Solving the part", "Finding the load at the repair", "Working the repair by hand". The step is reported with the repair's job as it starts and as it ends. A repair refused at its start (422), failed or stopped is said as the chat's answer, as a refused solve is, and the answer steps after it are skipped.
- **The answer in the chat**, short first: whether the adhesive stays elastic at the wall's load at the repair ("The adhesive stays elastic at the lower skin's load at the repair", or "is past its elastic limit"); the two loads ("The load there is 26.28 N/mm; the adhesive's elastic limit load is 228.8 N/mm, by hand."); the repair in one line (kind, steps and length, width, the side by the part map's words); the load's sense and direction from the wall's 0° direction, a compressive one saying the elastic stepped lap gives the same shear either way and the wall's buckling is not checked; then the basis and `NOT_THE_STRENGTH`. Answer steps after a repair: a question about the repair is answered from it, a verdict word ("strong enough", "margin", "will it hold") with the contract's sentence (the check gives the adhesive's elastic limit load beside the wall's load, not a strength or margin), any other from the part solved for it.
- **The part.** A ring of the repair's width (`repair.width_mm`) at the site (`site.at_mm`), in the plane of the wall's nearest drawn triangle, drawn over the part so it shows through the walls in front; its key under the walls' legend names the width and the wall.
- **The results card.** The verdict as the repair page words its own ("The adhesive stays elastic at 26.28 N/mm. By hand, it reaches its elastic limit at 228.8 N/mm."), four rows (the load with its sense and direction, the elastic limit load, the repair, the site) and `NOT_THE_STRENGTH`. Its details hold the site and its load (the point asked, the site, the nearest edge, the reach and the points within it, the load, its direction, the load across it, the resultants there), the repair as cut and turned to the load, and the lap by hand in the repair page's own table.
- **Numbers.** Every number is the answer's own, shown to four figures as the part page and the repair page show theirs (`shown`, `lib/wing.ts`), and kept on one line with its unit in the chat (`keepUnits`). Nothing is computed (ADR-0001); no ratio of the two loads is shown.
- **Where it is built.** `lib/part-repair.ts` holds the types, words and rows; `lib/studio-api.ts` the routes and the reader; `lib/plan-kinds.ts` the repair step; `lib/repair.ts` now holds `REPAIR_STORAGE_KEY` (re-exported by `components/workspace/repair-context.tsx`) and `readKeptRepair`, so a pure test holds the storage write. On the page: `components/workspace/part-context.tsx`, `part-chat.tsx`, `part-plan.tsx`, `part-stage.tsx`, `part-model-3d.tsx` and `part-workspace.tsx`.

**Evidence.**
- `npx tsx --test tests/part-repair.test.ts`: 11 pass (2026-12-04). They cover the job and the answer read, the plan step's request kept, the stage words, both answers and a compressive one word for word, the card's verdict and rows, both tables, that no word of a repair gives a strength, a margin, a ratio of the two loads or "limit load" alone, the answer steps, the repair step's views and reports, the storage write read back as the repair page reads it, and the repair page's verdict and headline of the same file at its stated load.
- Broken on purpose and put back (2026-12-04): with the elastic heading's test turned round in `partRepairAnswer`, `tests/part-repair.test.ts` fails 2 of 11.
- `tests/plan-faults.test.ts`: 9 pass, with the repair's plan and approval among the fixtures and a repair held to a part's contract (one run, after the check, the setup before it).
- `npm test`: 851 tests, 850 pass, 1 skipped, 0 fail. `npm run typecheck` exits 0.
- `BROWSER_CHANNEL=chromium npx playwright test -c playwright.studio.config.ts tests/browser/part.spec.ts --trace off`: 14 passed, 12 pictures skipped (2026-12-04). The four new scenarios: a repair approved, its stages ticking, its answer, its ring, the results and Open in the repair page landing there with the repair and its load worked; a repair past its elastic limit (8 kPa); a kept repair asked before it is replaced, Keep changing nothing; a repair refused at its start (422).
- The fixtures are PROVISIONAL until the join of slice 6 replaces them with the API's own answers: `tests/fixtures/part-page/part-repair-wing-done.json`, `part-repair-wing-past.json`, `part-repair-wing-running.json`, `part-repair-wing-analyze.json` and `tests/fixtures/planner/part-plan-repair-wing.json`, `part-approve-repair-wing.json`. The part's solve and the load at the site are real: `part_solve.solve` and `part_design.resultants` on the fea library's public product wing at 0.5 kPa and 8 kPa in this container, the site the nearest point of the lower skin to the point written and the load the largest principal running load in size within 50 mm, by a script of 6c's, not 6a's method. The repair file is read back by the engine's `repair_from_dict`, and the hand report is its `repair_report` at the stated load. Invented: the job's id and times, the nearest edge's distance (measured on the drawing) and the wording of `says`, `hand.at` and `basis`.
- Pictures at 1440×900 and 1568×717 of the answer with the ring, its details, and the repair page after Open were looked at (2026-12-04, not kept).
- UNVERIFIED: Firefox and WebKit; the answers of 6a's method and 6b's API, which the join compares with these fixtures.

## Amendment 4, 2026-12-04 (an example part offered before a file is brought, and an example request in the chat; not yet confirmed by the founder)

**Context.** The page starts empty: a visitor without a STEP file at hand cannot try it, and the part's flow could not be checked on the live site without one (2026-12-04: a file could not be handed to the live page from a checking session). The founder's direction of 2026-12-01 is templates, not from scratch.

**Options.**
1. Nothing offered (as before). Rejected for the reasons above.
2. A part map kept in the page for the example. Rejected: the page would know a part the service never read, and the example would not prove the reader.
3. A STEP file of our own drawing among the site's files, fetched and handed to the same reader as a dropped file (chosen): `public/examples/c-channel.step`, a C-channel 400 mm long with a 60 mm web and two 30 mm flanges, three surfaces, drawn with gmsh's OpenCASCADE kernel for this record; no customer's or course's part. The service reads it as any file; nothing about it is known ahead.
4. A gallery of examples. Left for when a second example is asked for.

**Decision.** Under "Choose a STEP file" the page offers "Or try an example: a C-channel, 400 mm long" (`PartExampleButton`, `EXAMPLE_PART` of `lib/part-page.ts`). When the example is the part read and nothing has been asked, the chat offers "Write an example request for me", which writes one sentence in the message box (a layup on every wall, the end at x = 0 clamped, 200 N in -z on the end at x = 400, solve: the direction and both ends named outright, since the live run of 2026-12-04 was asked which way "down" is) and sends nothing: the engineer reads it, changes it or sends it, and approves its plan as any other. The founder has not confirmed it.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_map.py -k example`: the file is read as a bent strip of three walls of 24,000, 12,000 and 12,000 mm². Solved once here with [45/-45/0/90]s of the test library's ply on every wall, the x = 0 ends clamped and 200 N down on the other ends at 5 mm elements: solved, the three checks passed, 5.58 mm at most. `tests/browser/part.spec.ts` "the example part is fetched ...": the file sent to `/v1/part-maps` is the site's own, and the tap writes the request. On the live site (2026-12-04) the example was read, and the request with the direction and the ends named was planned in five steps, approved and solved (5.58 mm at most, as here); the first wording, "200 N down on the other end", was asked back, so the request was reworded ([ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) amendment 2).


## Amendment 5, 2026-12-04 (points read on the page: in the model tree, the results and the chat's answer; not yet confirmed by the founder)

**Context.** The planner may now plan a force at a point and points whose displacement is read ([ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) amendment 3), and the solve answers each point's displacement. The page showed a load by the edges it is on and no point read.

**Options.**
1. Show the points only in the chat's answer. Rejected: the model tree is where the setup is read, and a point read is part of it.
2. Mark the points on the drawn part. Left for later: it needs the drawing to place a marker at a point inside a face.
3. The tree, the results card and the answer (chosen): the tree's loads list a point force as "W1 at (200, 80, 0) mm", a new "Points read" list gives each probe; the results card lists each point's displacement along x, y and z; a question about how far a point, the tip or the part moves is answered from the probes first.

**Decision.** Option 3 (`lib/part-page.ts`, `components/workspace/part-rail.tsx`, `components/workspace/part-stage.tsx`). Nothing is computed in the browser: the numbers are the solve's answer. The founder has not confirmed it.

**Evidence.** `npx tsx --test tests/part-page.test.ts`: passed, 2026-12-04 (a new test: the tree's rows of a point force and two probes, the results' rows, and the answers to "how far do the points move?" and "what is the tip deflection"). `npm run typecheck`: passed. The page on the live site is UNVERIFIED until it ships.

## Amendment 6, 2026-12-04 (a material stated by its constants on the page, and a result with no strength ratio says why; not yet confirmed by the founder)

**Context.** A setup may hold ply materials of its own and a solve may answer walls with no strength ratio ([ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) amendment 4). The tree named a ply's material by the library's name or its id, and the card said "No wall has a strength ratio in this result." without the reason.

**Decision.** The layup's row names a material of the setup's own by its name; a "Materials stated" list under the layups gives each one's E1, E2, G12 and nu12 and whether it states strengths; the card adds the solve's own reason (`strength_ratios_missing`). Nothing is computed in the browser. The founder has not confirmed it.

**Evidence.** `npx tsx --test tests/part-page.test.ts`: passed, 2026-12-04 (a new test of the rows and the card). `npm run typecheck`: passed.

## Amendment 7, 2026-12-04 (a part opened as the open-hole coupon goes to the FEA page with every message said on it; not yet confirmed by the founder)

**Context.** The part planner may plan a flat panel with one round hole as the open-hole coupon ([ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) amendment 6). The coupon is worked on the FEA page, which a page opens with a hand-off in the browser's session storage ([ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md)).

**Options.**
1. Carry the last message only. Rejected: an engineer who states the problem over several messages would lose the earlier ones.
2. Carry every message the engineer wrote on the part, in order, after the server's sentence that sets the coupon up (chosen). A question answered from our reference pages is left out: it asked something, it set nothing up.

**Decision.** Option 2. Approving the coupon step reports it done ("Opened on the FEA page") and opens the coupon project with the hand-off (`couponHandoff` in `lib/part-chat.ts`, `goTo("coupon", ...)`). The hand-off's set-up text and its message are the same, so the coupon's chat shows it once, as the message its assistant reads. The part's setup is left as it was. The founder has not confirmed it.

**Evidence.** `npx tsx --test tests/part-chat.test.ts`: the plan read from the API's own answer, the coupon's sentence followed by the messages, and no hand-off for a step without a coupon. How the coupon's chat reads a message that states a whole coupon setup is the coupon chat's own ([ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md)); UNVERIFIED on the live site.

## Amendment 8, 2026-12-08 (the four result questions answered from the result, and where it fails first marked on the part; by the founder's word)

**Context.** The founder, 2026-12-08: "in abaqus or ansys or solidworks it is really hard for me to see where the 'ply faiure is at' or what is the tsai wu, where is the max stress ... in our software it is fast, easy and accurate it just tells you what you want", and "yes please start it" on a fixed set of questions every kind of analysis must answer (ADR-0121 amendment 17). Asked of a part solved, the answer step (`partPlanAnswer`) answered "where does it fail first and in which ply?" with "Yes: the lowest strength ratio is 16.9, on W2 (Lower skin)." and never gave the point the result holds (`at_mm`); "which criterion and its value there?", "what is the Tsai-Wu?" and "where is the max stress?" were "not answered from the result yet"; a question of the load it fails at gave the ratio alone. The 3D part marked nothing.

**Options.** (1) Leave the reading to the model. Rejected: the answer step's words are the page's, every number the result's (ADR-0001), and the model may not write a number. (2) Read the question for what it asks of the result, in fixed patterns, as the coupon's and the wing's chats do (chosen). (3) Compute the failing loads and the largest stress in the browser. Rejected: nothing here computes a result; the result must hold them (asked of the FEA agent's results slice).

**Decision.** The answer step reads, in this order: whether it can be trusted; a criterion named that the result is not by ("Not by Tsai-Wu: this result is by maximum stress", Tsai-Wu needing f12*, which a part's setup cannot state yet, and any other offered criterion asked for by solving again); a question of yes or no, opening with its verb, with the verdict as before; a question of the largest stress, said not to be in a part's result yet, with where a ply's stress is nearest its strength; a question of the criterion ("Maximum stress: strength ratio 16.9, on W2"); a question of the margin or the load it fails at ("First ply failure at 16.9 × every applied load", and no margin of safety without a factor of safety); the lowest strength ratio's own question as before; and a question of where or which ply ("W2 (Lower skin) fails first: ply 4 (90°)", then the ratio, the mode, the criterion and the point, or the hole's edge). The answer's own checks open its lines, as before. Once solved, the 3D part marks the lowest strength ratio's point in the wing's amber, its words beside it ("Fails first: W2, ply 4 (90°), ratio 16.9"); a repair's site takes its place while a repair is shown. Each answer that names the place carries it (`mark`).

**Evidence.** `npx tsx --test tests/part-page.test.ts`: 21 passed, with the four questions and the mark on the example wing part. The `core-questions` bank's part gaps for where, which criterion and the typo'd where closed; the largest stress and the load in newtons stay marked until the part-result holds them (each wall's largest ply stresses and the loads at first ply failure, asked of the FEA agent's results slice F8d).

## Amendment 9, 2026-12-08 (the largest stress and the load at first ply failure, read from the result)

**Context.** Amendment 8 left two of the four result questions marked as gaps: a part's result held no ply stress but at the points read, and no load at failure, so "where is the max stress?" was said not to be in the result and "what load fails it?" was answered as a factor on the loads. The FEA agent's results slice F8d (ADR-0198 amendment 3) now gives each wall's `largest_stress` (along and across the fibres, each sign, and in-plane shear, with ply, face, place and whether its value is known), its `lowest_face` with its three stresses, the answer's `first_ply_failure` (every load in its own kind times the lowest ratio) and a setup's `f12_star` for Tsai-Wu.

**Options.** (1) Lead the largest-stress answer with the largest of all five stresses: rejected, a stress across the fibres and one along them are not compared by size; the engineer's "max stress" of a composite is along the fibres. (2) Lead with the largest value known from the model, leaving one at a singular place aside: rejected, it would name a smaller stress elsewhere as the largest. (3) Lead with the part's largest along the fibres, and where it lies at a singular place say first that its value is not known from this model, at that place, with the mesh's value and what to do instead (FINDINGS lesson 4) (chosen). (4) Give the failing load as a magnitude: rejected, it would be computed here from the solve's components; the load is given as the solve gives it, in its own kind.

**Decision.**
- **The largest stress** answers with the part's largest along the fibres, its sign in words, wall, ply and place ("188.5 MPa along the fibres, in tension, on W1", at the edge of hole H2), then the largest along the fibres of the other sign, across the fibres each way and in-plane shear, each with its place. A value at a singular place opens the answer as not known ("At the joint where W1 meets W5: not known from this model"), with the mesh's value, that it grows as the mesh is refined, and what the solve says to do; the largest away from such places follows when there is one. Asked as von Mises, it says a ply is not judged by it.
- **The load at first ply failure** is the solve's, each load in its own kind ("First ply failure at (12,140, 0, 0) N on L1", "8.625 kPa on L1"), with the factor on the loads stated and each support's movement. Where the lowest ratio lies at a singular place the answer opens "Not known: first ply fails at the joint where W2 meets W3", gives the mesh's load and says it is not the part's.
- **Where it fails first** and **which criterion** add the three stresses of the face there, said to be the mesh's at a singular place.
- **The part's 3D view** marks the largest fibre stress in blue, apart from the amber of where it fails first, with its value or "not known here" beside it; within one element of where it fails first, one mark stands for both.
- **Tsai-Wu** asked of a result by another criterion now says to solve again by Tsai-Wu with the f12* taken.
- A result made before these fields is answered as amendment 8 says.

**Evidence.** The example wing and skin panel solved again with the fields (`tests/fixtures/part-page/product-wing-stresses.json`, `skin-panel-stresses.json`, written by `scripts/make-part-page-fixtures.py` from a running API at the F8d head). `npx tsx --test tests/part-page.test.ts`: 25 passed, 4 new. `npx tsx --test tests/assistant-questions.test.ts`: 40 passed; the `core-questions` bank's largest-stress and failing-load gaps closed, with three new questions. `BROWSER_CHANNEL=chromium npx playwright test tests/browser/part.spec.ts`: 18 passed, 12 skipped (pictures), the two marks among them. `npm test`: 942 passed.

## Amendment 10, 2026-12-09 (the open-hole coupon's test and sizes go to the FEA page as rows, not only as words; not yet confirmed by the founder)

**Context.** Amendment 7 carries the coupon to the FEA page as words: the server's sentence ("An open-hole tension coupon 300 mm long and 60 mm wide, with a 10 mm diameter hole at its centre, ...") followed by the engineer's messages, which the coupon's chat reads. On the live site a panel with one hole, read right from its STEP file and planned as the coupon, arrived with no length and no width: the message also named a unit beside the word "change", so the coupon's chat read it with its fixed patterns rather than a model (a fault of its own, being fixed apart), and the patterns do not read "300 mm long and 60 mm wide". The page then asked for the size and offered a standard's. The server had the sizes as numbers all along: the coupon step's change carries `length_mm`, `width_mm` and `hole_diameter_mm` (ADR-0171 amendment 6).

**Options.**
1. Teach the coupon chat's patterns the server's sentence. Rejected as the fix: it would make the sizes depend again on how the words are read, and the sentence is the server's to reword.
2. Carry the change's numbers as the form's rows with the words, and set them before the message is read (chosen). The words still go, so the chat's assistant reads the rest as before; a size it reads from the same words is the same size.

**Decision.** Option 2. `couponHandoff` (`lib/part-chat.ts`) returns, besides the message, the rows of the coupon in millimetres: Units mm-MPa, the test, no standard, no tabs (tab length 0), the length along the pull, the width and the hole's diameter, each written to six significant figures; none when the change lacks a positive size. The hand-off (`lib/handoff.ts`, ADR-0124) carries `rows` as strings by the form's keys and drops anything else. The coupon's chat (`components/studio/coupon-chat.tsx`) lays the form's own keys on the blank coupon before it reads the message, restating a coupon in other units in the rows' units first (which clears its dimensioned rows, as a switch of units does: the page converts nothing), says the size in its first message ("sized from the part: 300 × 60 mm, with a 10 mm hole"), and asks next for what is still missing. A hand-off with no rows opens the coupon as before. The founder has not confirmed it.

**Evidence.** `npx tsx --test tests/part-chat.test.ts tests/work-intent.test.ts tests/carried-words.test.ts`: the plan read from the API's own answer carries the rows; a missing or zero size carries none; rows survive the hand-off once, and keys or values of another shape are dropped. `npx playwright test tests/browser/workspace.spec.ts -g "sizes as rows"`: a hand-off whose words the patterns read still opens the coupon at 300 × 60 mm with its 10 mm hole, no tabs, under no standard.

## Amendment 11, 2026-12-09 (rows a part's plan carried in are no work of the engineer's: a coupon holding only them is planned as a blank one; not yet confirmed by the founder)

**Context.** Amendment 10 puts the open-hole coupon's test and sizes in as rows before the engineer's message is read. The planner reads a problem stated whole on a blank coupon (ADR-0144 amendments 10 and 11): one that lists what to work out ("Please report: 1. ..."), with no run word. A coupon counted as blank only while it held no row changed from a blank one (`hasWork`), so the carried rows made it a coupon with a setup. On such a coupon a statement with no run word is read into rows, and the answers it asked for were never planned.

**Options.** (1) Carry the rows only after the message is read. Rejected: amendment 10's reason, that the size must not depend on who reads the words. (2) Count the carried rows as no work of the engineer's. Chosen. A row they change afterwards, or any other row, is work as before.

**Decision.** `hasWork(project, carried)` (`lib/project-store.ts`) counts a row as work only when it differs from a blank coupon's and from the row the part carried. The coupon chat keeps the rows it carried (`carriedRows`) from the hand-off until a start over, and passes them where it decides whether the planner sees a kept coupon or a blank one.

**Evidence.** `npx tsx --test tests/project-store.test.ts`: covers a coupon holding only the carried rows, one with a row of the engineer's, one with a carried row changed, and one started over. No real-model evidence.

## Amendment 12, 2026-12-12 (a ratio asked by its criterion's name, a verdict asked as whether a ply fails, and a stated factor of safety; not yet confirmed by the founder)

**Context.** The practice re-score of 2026-12-12 (FINDINGS part 2, public 10 on main 7147e779) found three faults in the part page's answers. "What is the lowest strength ratio by maximum stress?" was read as asking the largest stress, because "maximum ... stress" in the criterion's own name matched the stress question: 3 of 10 problems got the largest fibre stress as the heading. "Does any ply fail by maximum stress with a factor of safety of 1.5?" was answered "Yes: the lowest strength ratio is 16.2": Yes meant it holds, where the question asked whether it fails. And a factor of safety the question states gave no margin; the load answer said "no factor of safety is stated" where one was.

**Decision.**
- A criterion named in its words ("by maximum stress", "the max strain criterion") is taken out of the question before it is read as asking a stress (`CRITERION_NAMED`).
- A verdict is answered as asked: a question whether something fails, breaks or yields is answered Yes when a ply fails and No when none does; one whether it holds the other way round.
- A factor of safety the question states ("a factor of safety of 1.5", "safety factor 2", "FoS = 1.5"), or a least ratio it asks for ("at least 1.5"), is the level the verdict and a ratio question are judged against (`safetyAsked`). The margin of safety, ratio / factor - 1, with the criterion, is given beside it (`marginWords`), and in the load answer in place of "no factor of safety is stated". Headings stay within the banks' 60 characters ("No: no ply fails at a factor of safety of 1.5"); the ratio, its wall and its criterion follow.

**Evidence.** `npx tsx --test tests/*.test.ts` (2026-12-12, 1,129 pass), with a new test in tests/part-page.test.ts on the example wing's result (lowest ratio 16.9 by maximum stress): the ratio asked by the criterion's name, a least ratio of 1.5 and of 20, whether a ply fails at a factor of 1.5 and of 20 with the margins 10.3 and −0.154, and the load answer's margin. "Does it fail?" at 16.9 now opens No (it opened Yes). Three questions are added to the core-questions bank.

## Amendment 13, 2026-12-13 (a hole, an edge or a corner picked on the part says what it is, and a hole drawn from named sizes is changed there; not yet confirmed by the founder)

**Context.** The founder, on the rib drawn from his words (2026-12-13): "say i select the hole and want to change the diameter or change the size ... i like how the pop up shows to tell me what i am selecting and i expect that for any type of part". The page picked walls alone: a click anywhere on a wall named the wall, and a hole's size could be changed only by a sentence in the chat or a study's Take.

**Options.** (1) A list of holes in the model tree with size fields: the engineer picks on the part, not in a list, and a list says nothing of edges and corners. (2) Change a hole by its own number in the file (a new diameter cut into the solid): the part would stop being its description, and every later size change, study and solve would start from a shape no description draws. (3) **Chosen:** pick on the part, from the drawing ADR-0167 amendment 18 answers; say what is picked as the reader found it; and change a hole only through the named sizes that draw it, drawing the part again as a size taken from a study is (ADR-0224, `takeSize`), what the engineer lets change holding as everywhere.

**Decision.**
- A point on a wall picks, within the pointer's reach there (7 pixels at the depth hit), a corner of that wall within half as far again, else the nearest hole's rim or edge, else the wall (`lib/part-pick.ts`, `nearestPick`). A click inside a hole picks it: each rim is filled with a clear face in its own plane. What is pointed at or picked is drawn white over the part.
- Its readout says, from the map and the drawing alone: a hole's shape, size and centre; an edge's curve (straight, an arc and its radius, curved), length, the walls it joins or that it is free, and its middle; a corner's two edges, the angle between them and its point (`pickWords`). A wall's readout is as before.
- A hole clicked on a model that names a design offers each named size its move states as itself (a diameter, a place, a count, a spacing; `holeSizes`), with the design's words, its value and the other holes it sizes too. Which move drew the hole is read from what each move became in the map (`features`, ADR-0213): kept from each drawing again, or read once by drawing the model's description at its sizes (`POST /v1/part-drawings`), and used only when that drawing holds the part's own holes (`sameHoles`), so a file of the engineer's own never moved onto its drawing names no size. Draw draws the part again at the value given (`POST /v1/part-redrawings`); the size is the engineer's own from then on.
- A hole no named size draws says so, and points to the sizes the CAD agent found when it proposed some.

**Evidence.** `tests/part-pick.test.ts` on the API's own answers for the library's flat wing rib (`tests/fixtures/part-page/flat-wing-rib-drawn.json`, `scripts/make-part-page-fixtures.py --drawn`): the drawing's 5 rims and 2 trailing-edge corners read, a malformed one left out; a point picks the corner, the rim, the edge or the wall by its distance; the words of a hole, an edge and a corner; a spar hole's sizes are its diameter (also sizing the other spar hole) and its place, a lightening hole's its diameter, first place, count and spacing (each also sizing the other two); a size stated with a factor or a number added is not offered alone. `tests/browser/part.spec.ts`: on the rib reopened from its project, a lightening hole pointed at names itself, clicked offers its four sizes after one drawing of the description, and 25 mm drawn sends `{"hole_d_mm": 25}` to the redrawing and the tree shows 25 as the engineer's.

## Amendment 14, 2026-12-14 (a largest fibre stress the same in tension and in compression is said once, with both places; not yet confirmed by the founder)

**Context.** The practice loop's third re-score (FINDINGS part 2, "a peak stress equal in tension and compression headed as tension") showed a plate bent by a pressure: its largest fibre stress, 140.4 MPa, is the same in tension on one face and in compression on the other. The page headed it "in tension" and gave only "Along the fibres, in compression: 140.4 MPa" beneath, so a reader saw one number with two signs and two plies and could not tell which was the peak.

**Decision.** In `partPlanAnswer`'s largest-stress answer, where the largest fibre stress in tension and in compression are known and show the same size, the heading is "{value} along the fibres, the same in tension and in compression, on {walls}", followed by "In tension: {place}; marked on the part." and "In compression: {place}." The fibre lines are not said again. Where they differ, the answer is as before.

**Evidence.** `tests/part-page.test.ts`: the example panel's result with its compression peak set to its tension peak's size is said once with both places; at 99 % of it the answer is as before.

## Amendment 15, 2026-12-15 (one reference load at each of several places is said as the load on each; not yet confirmed by the founder)

**Context.** The practice loop's third re-score: a strip pulled from both ends, its failing pull asked with no size, was planned with a
reference pull of 1 N at each end (ADR-0171 amendment 19). `referenceLoad` took one reference only, so the answer was headed "First
ply failure at 71,800 x every applied load", not the pull asked.

**Decision.** References that are all the same (value, unit, per length) are one, with their count: the heading is "The load at which
the first ply fails: {load} on each of its {n} loads" (and the buckling load the same), and the line beneath says the reference is on
each. References that differ, or a count that is not the result's loads', leave the answer the factor on every load.

**Evidence.** `tests/part-page.test.ts`: two 1 N references on a result with two failing loads; one 1 N and one 1 kN stays a factor.

## Amendment 16, 2026-12-15 (stresses on a reference load said to be its, a strength ratio beside a load found to its figures, an interactive mode in words and a part's one nameless wall; not yet confirmed by the founder)

**Context.** The practice loop's re-score of a strip pulled from both ends, its failing pull asked with no size (FINDINGS part 2,
"page words"): the answer gave "Its stresses there: -0.00358 MPa along the fibres ..." with no word that they are the 1 N reference
load's; the strength ratio, 71,800, to three figures beside the load found, 71,770 N, to four, so the two looked to disagree; the
mode "interactive" by Tsai-Wu and the wall "W1" were not explained.

**Decision.** On a plan with a reference load (ADR-0171 amendments 16, 19; several the same, amendment 15), the stresses at the
failing ply's face say "under the reference load of {value} {unit} (on each of n loads) (the strength ratio times them at failure)".
The line beside a load found on a reference load gives the strength ratio to four figures, as the load. An interactive criterion's
mode reads "its stresses acting together (an interactive criterion, no one stress alone)". A wall the file names nothing, where it
is the part's only wall, reads "W1 (the part's one wall)".

**Evidence.** `tests/part-page.test.ts`: the example panel's result with two 1 N references, its wall's name taken off, and its
mode set to interactive.

## Amendment 17, 2026-12-18 (a droop is a displacement asked, a lowest ratio not known leads with not known and gives the lowest away from it, and a ratio on a reference load given to the load's figures in every answer; not yet confirmed by the founder)

**Context.** The practice loop's re-score 5 (FINDINGS part 2, 2026-12-18) found three faults in the part page's answers. "How far does the free end droop?" and "how much does that corner droop?" were answered "This is not answered from the result yet", though the point was read and solved. A sensor bracket's answer led with "W1 (the part's one wall) has the lowest strength ratio, 16.5.", while the line below said that 16.5, beside a point force, is not known from this model, and the lowest away from it was not given. A tie strip solved on 1 N references said "Strength ratio 71,800" in its ply answer beside the load answer's 71,770 N (row 240, left open by amendment 16, which gave the four figures beside the found load only).

**Options.** For the ratio, three figures everywhere and the load to three: rejected, the load is the answer asked and four figures is its precision elsewhere. **Chosen:** where a reference load was solved, the ratio is the load in the reference's unit, so every answer gives it to four figures; with no reference, three as before.

**Decision.**
- `partPlanAnswer` reads a displacement asked in "droop", "sink", "sag", "dip", "drop" and "sway" too, and "how far/much ... go/give".
- A lowest strength ratio asked whose wall is not known there (`not_known`) leads with "Not known from this model: the lowest strength ratio by <criterion>, <r>, is on <wall>, <place>, where the stress has no finite value." and gives "Away from it the lowest is <r>, on <wall>, ply <n> (<angle>°), <where>." (`lowestElsewhere`: the wall's own `away`, [ADR-0182](ADR-0182-a-parts-walls-are-solved-on-our-own-shell-set-in-each-elements-axes-six-freedoms-a-node-the-drilling-rotation-tied-by-a-penalty-so-curved-and-joined-walls-keep-laminate-theory.md) amendment 20, or another wall's lowest, whichever is lower). A "does it hold" answer that is not known gives the same line, and so does the summary's "Not known from this model." line, which gave only another wall's before.
- On a reference load (`referenceLoad(steps)`) every ratio in the plan's answers is given to four figures (`ratioOf`).
- The judge also faulted the tie strip's answers as "dense with model labels and symbols" that "do not state the basis ... in one plain line". So: the load-at-failure answer says its basis in one line ("From the whole part solved, static and linear: the first ply to fail is ply 8 (90°) of W1 (the part's one wall), by Tsai-Wu."); a load along one axis is said as "71,770 N along −y on L1", not "(0, −71,770, 0) N on L1, along x, y and z" (`failingLoad`, `oneAxis`); and a face's stress that is the solver's residue beside the others (below `RESIDUE`, 5 × 10⁻⁵ of the largest) reads 0, with a small stress written as a decimal ("0.0007922 MPa"), not with a power of ten.

**Evidence.** `tests/part-page.test.ts` (45 pass): the droop and sink questions answered with the displacement; a one-wall result beside a point force leads with not known and says "Away from it the lowest is 19.5, on W1 (the part's one wall), ply 4 (0°), at a held edge."; the summary says the same; the ply answer on a 1 N reference says "Strength ratio 6.071", and three figures with no reference. The load answer's basis line, "12,140 N along +x on L1" in place of the vector, and a 7.5 × 10⁻¹⁵ MPa shear beside −0.00358 MPa read as 0. `tests/assistant-questions/core-questions.json`'s load heading follows. Not yet seen on a real model's run.

## Amendment 18, 2026-12-21 (whether a part holds, at the load the question names; not yet confirmed by the founder)

**Context.** "Does it hold at 20 kN?" of a part solved at 2 kN, whose first ply fails at 12.1 kN, was answered "Yes". Only a factor of safety was read.

**Options.** (1) Send every question that holds a number to a model. Rejected: the page already holds the answer, and a model may not write a number (ADR-0051). (2) Give the answer at the load solved and say so. Rejected: the question named another load, so its Yes or No is not that answer (criterion 1). (3) Compare the load named with the load solved, and give no Yes or No where the two are not alike (chosen).

**Decision.** `verdictLevel` in `lib/part-page.ts` compares the level named (ADR-0099 amendment 12) with each load of the solve (its size at first ply failure over the ratio) or as the plan's steps quote it. One load named at another size among several is no multiple of them all, so it is not compared; the loads at first ply failure are given instead. The checks that stand against an answer still come first where no ply fails.

**Evidence.** `npx tsx --test tests/part-page.test.ts`: all pass.

## Amendment 19, 2026-12-23 ("Open in the repair page" replaces nothing; not yet confirmed by the founder)

**Context.** Amendment 3 wrote the wall's repair where the repair page kept its one, and first asked before replacing another.

**Decision.** The button begins a conversation on the repair page ([ADR-0235](ADR-0235-a-conversation-is-kept-on-the-server-with-the-joint-or-patch-it-is-about-and-only-the-person-who-had-it-can-open-it.md)) with the wall's repair as its values and opens it. Nothing is replaced, so the question and its two buttons are gone.

**Evidence.** `tests/browser/part.spec.ts`: opened with another repair held, both are listed and each is as it was.

## Amendment 20, 2026-12-23 (the part's page in the workspace's one look; not yet confirmed by the founder)

**Decision.** The part's page takes the look of [ADR-0227 amendment 3](ADR-0227-the-part-page-is-docked-panels-as-the-rib-mock-draws-them-and-the-start-screen-is-the-one-approved-on-2026-12-07.md). What the colours show is picked over the part (Display, Mesh, Iso, Top) and the key is under it; the View menu of [ADR-0223](ADR-0223-a-parts-solve-writes-its-values-by-element-and-node-beside-its-answer-their-largest-held-to-the-answers-own-and-the-parts-3d-view-colours-them-in-twelve-bands.md) is gone. Whether the part holds heads the band, and the strength used in each wall is drawn beside its numbers.

**Evidence.** `tests/browser/part.spec.ts`.

## Amendment 21, 2026-12-24 (the bending stiffness a deflection implies; not yet confirmed by the founder)

**Context.** "What bending stiffness EI does the tip deflection imply?" was answered with the tip deflection again: the question holds the word deflection, and no answer of the page gave a stiffness.

**Decision.** A question of a bending or flexural stiffness, a flexural rigidity or EI is read before the displacement's. It is answered from `implied_stiffness`, which the solve works ([ADR-0198](ADR-0198-a-probe-reads-the-laminate-through-its-thickness-every-plys-stress-on-both-faces-its-strength-ratio-the-lowest-and-the-force-and-moment-resultants.md) amendment 6): the EI in N·mm² and N·m², the formula with its values, and that all of the deflection is counted as bending. Where the part has none, the answer says which parts one EI describes. The page computes nothing.

**Evidence.** `npx tsx --test tests/part-page.test.ts`.

## Amendment 22, 2026-12-25 (a part followed to failure: its curve in the band, its stages in a table and each ply's failures drawn; not yet confirmed by the founder)

**Context.** A part pulled to failure by a support that moves answers a curve of force against move, its stages and each ply's failures ([ADR-0205](ADR-0205-a-parts-plies-may-be-followed-to-failure-as-its-loads-rise-each-failing-by-hashins-modes-and-discounted-where-it-failed-to-the-ultimate-load.md) amendments 3 and 4), and the page said them in words alone (ADR-0171 amendment 31). The band under the part still showed each wall's strength used, and the labels on the part and the supports' table showed the first solve's reactions, which are at the whole move stated with no ply failed: a force larger than any the part reaches.

**Options.** The curve in the conversation's answer only: lost when the talk scrolls, and not beside the part. A new panel of its own: one more place to look. The curve in the band under the part, where a joint and a repair already draw theirs, and the tables in the details: chosen. For the stages on the curve, their words written at each point: they overlap where two stages are reached at one point, as the largest force and the fibre failure that sets it are. Numbers on the curve and the same numbers in the table: chosen. For the plies, a table of events: it does not show which plies stayed sound. The laminate drawn ply by ply from the setup solved, each ply sound, failed in its matrix alone or in its fibres, its modes in words beside it: chosen.

**Decision.**
- The band holds the moved support's force against its move in place of the walls' bars (`components/workspace/part-pull.tsx`, `pullGraph` in `lib/part-progressive.ts`): the solve's own points joined, solid up to the largest force and dashed past it, each stage's number where it is reached. In N against mm, or in the units the pull's sentence wrote. Pointing at it reads the solve's nearest point (`pullNear`), never a value between two.
- The details lead with the largest force and hold the stages in a table numbered as on the curve, the stiffness at the start and the first ply failure, each region's laminate (`pullStacks`), the largest force on each mesh with what stands against it, and the solve's own account with the fracture energies used. Loads raised have no curve: the laminate and the account are shown.
- The first solve is said as what it is: the moved support is labelled with the largest force it reaches and no support with a reaction, the legend and the supports' table say "at the whole move stated, with no ply failed", the card lists no reaction, and a question of the reactions is answered with that note. The plan's solve step says the largest force, the first ply failure and whether the largest force has settled.

**Evidence.** `npx tsx --test tests/part-progressive.test.ts` (the curve is the solve's points, the marks, the hovered point, the laminate, the labels). `tests/browser/part.spec.ts` "a strip pulled to failure…": the sentence planned, approved and solved, played from `tests/fixtures/planner/part-plan-pull.json` and `part-approve-pull.json` (the API's contract, `api/tests/test_part_plans_api.py`, which holds that the setup they leave is the one the answer played was solved from) and `tests/fixtures/part-page/pulled-strip.json` (the fea package's answer today, `fea/tests/test_part_progressive.py`). A screenshot of the page was compared with a mock-up drawn from the brief; both are kept outside the repository.
