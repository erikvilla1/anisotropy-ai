# ADR-0172: A part is worked on a page of its own, its STEP file held in the page's memory, each wall drawn by role, every sentence planned in the chat, and one approval that sets it up and solves it

- Status: Proposed; a question asked back on a setup not ready lists the steps read above it, since amendment 1; its `part-agent` bank, which waited, is asked by the free checks and the real-model run since [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) amendment 12; a layup designed on the page, answered in the chat with Apply and Keep and its tables in the results, since amendment 2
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
