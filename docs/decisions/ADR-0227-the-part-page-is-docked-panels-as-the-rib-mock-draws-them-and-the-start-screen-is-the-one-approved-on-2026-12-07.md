# ADR-0227: The part page is docked panels as the rib mock draws them, and the start screen is the one approved on 2026-12-07

- Status: Proposed; its start screen replaced by a conversation, by [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md) amendment 4 (amendment 1 here)
- Date: 2026-12-11
- Decided by: Founder, 2026-12-07 ("Yes, as proposed", on the start screen and stage card of the workspace-for-agents proposal); Founder, 2026-12-11 ("why does the workspace still look like this", "what happened to what we planned" and "what about this", with a picture of the live start page and one of the rib mock) | Drafted by: Claude Code
- Related: [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md), [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md), [ADR-0224](ADR-0224-a-study-of-a-size-draws-the-part-again-at-each-value-solves-and-weighs-each-and-picks-the-lightest-that-passes-the-engineers-rules.md), `components/workspace/canvas-shell.tsx`, `components/workspace/part-workspace.tsx`, `components/workspace/part-stage.tsx`, `components/workspace/chooser.tsx`, `app/workspace/canvas.css`, `app/workspace/workspace.css`
- Area: website

## Context

Two pictures were agreed and not built. The start screen of the workspace-for-agents proposal (one box, a strip to bring a file, the sections as small links, the agents who work on a project) was approved on 2026-12-07; the live start page still had the box, three large section tiles and a text link for a STEP file. The rib mock of 2026-12-11 (a part's study in a CAE-style frame: a bar across the top with the project's name and what it waits for, the model tree docked on the left with the files under it, the 3D view in the middle with a parameters panel, the study's table and chart under the view, the assistant on the right, a status line at the foot) was the target of the rib plan; its pieces built the abilities (values by element, the size study, which sizes may change, any STEP part rebuilt as sizes) but the part page kept layout D of ADR-0134, panels floating over the model.

## Options considered

1. **Keep layout D and only restyle it.** Least change; it does not give the founder the picture he asked about: floating cards over the model, the study's table hidden behind a button over the model, no top bar or status line.
2. **A docked layout as a second mode of the one shell, used by the part page first (chosen).** The shell draws either layout from the same state and the same places (slots), so a stage puts its parts in the same places either way and every test id stays; the other pages keep layout D until each is moved and pictured.
3. **A new shell for the part page only.** Duplicates the tree, chat, details and keyboard rules the shell already holds, and two copies drift.
4. **Projects on the start screen as cards, as the mockup draws them.** Left for later: the list's tests read it as table rows, and the cards need words per kind (what each project is at) that the list does not hold yet.

## Decision

- `CanvasShell` takes `layout: "float" | "docked"`. Docked, at 900 px and wider: a 44 px bar across the top (the tree's button, the logo, the project's name and kind, a badge of what it is at, the stages, home), the model tree docked on the left with the project's files at its foot, the model in the middle over a band of results (the card's three columns), the assistant docked on the right under an "Assistant" tab, and a status line at the foot (how to turn the model and the keys; the units). The details open in the band under the model in the results' place, so the model, the details and the chat stay in sight together. Below 900 px it is layout D's narrow sheet under the bar. Flat near-black panels parted by one-pixel lines, the mock's colours.
- The part page uses it. Its badge says what the project is at in two or three words ("Awaiting your choice" while a design or a study's answer waits to be taken). A study's picked size, its numbers, its result and Take sit in a "Parameters" panel over the model's top right corner on a wide screen; its overview (the table and the chart, side by side where there is room) opens under the model when the study's answer first shows, once per solve.
- The start screen is the approved one: "Say it in a line, or bring a file. The agents set it up and you approve each stage before anything changes."; a dashed "Bring a file" strip with "STEP part"; the example sentences with "Open a section: FEA CAD Laminate" as small links beside them; "Who works on it" with the eight agents by the names their files give them. The Abaqus and Ansys chips of the mockup are not shown: bringing those files is not offered from the start screen today.

## As built (2026-12-11)

- `components/workspace/canvas-shell.tsx`: the docked render beside the floating one, sharing the stages list, the details box, the chat and the sheet's tabs; the free area is the whole model's area when docked; Esc no longer closes a docked tree on a wide screen.
- `app/workspace/canvas.css`: the docked rules under `.cv-shell[data-layout=docked]`, the parameters panel, the files list.
- `components/workspace/part-workspace.tsx`: `layout="docked"`, the badge, `PartFiles`, the units. `components/workspace/part-stage.tsx`: `useWide`, the parameters panel, the study's overview opened once per solve.
- `components/workspace/chooser.tsx`, `app/workspace/workspace.css`: the start screen.
- Tests: `tests/browser/part.spec.ts` (a pictured test of the rib's study at the three sizes; the study test now finds the overview open), `tests/browser/workspace.spec.ts` (the sections as links, the file strip, the agents).

## Why (evidence)

- The founder's own words and pictures of 2026-12-07 and 2026-12-11 (above).
- Pictures beside the mocks at 1440x900, 1568x717 and 390x844, taken by `PART_SHOTS=<folder> npx playwright test tests/browser/part.spec.ts -g "rib's size study"`.
- Test results are listed in the pull request.

## Consequences

- The part page and the other workspace pages look different until each moves; each move is one prop and its pictures.
- The details of a solve, a design or a repair now take the band under the model while open; their "Details" button closes them from the band's own close button.
- The parameters panel can cover the far end of a long part at the home view; the engineer turns or zooms it away.

## How we will know it was wrong

- The founder, shown the pictures beside the mock, says the part page still does not look like it, or that the frame is worse to work in than layout D.
- An engineer cannot find the answer of a solve with the details open (they hide the results band while open).

## Amendment 1, 2026-12-23 (the start screen is a conversation; step 2 of the chat-first workspace, "Approve all five steps")

**Context.** This record made the start screen of 2026-12-07: a box, a strip to bring a file, the sections as small links, and the agents
who work on a project. The founder has since chosen a workspace that opens on a conversation.

**Decision.** `/workspace` is the opening conversation of ADR-0124 amendment 4. The box, the example sentences and the sections as small links
stay on it, a part's file is brought by the clip beside the box, and the projects are the list on its left. "Who works on it" is no longer
shown: the plan's stages already name what each agent does when it does it. The docked part page is as this record decided, with the
views in its bar.

**Evidence.** ADR-0124 amendment 4.

## Amendment 2, 2026-12-23 (one frame for every page of the workspace, in the look of the mockup, the joint and the patch first; not yet confirmed by the founder)

**Context.** The founder chose a mockup for the chat-first workspace and said of its two model views, "i like the FEA dn CAD space as well looks less HTML as well and more AI workspace". Only the part page had docked panels; every other page had panels that float over the model ([ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md)).

**Options.**
- *Where the look lives.* (1) Restyle each page. Rejected: seven pages would drift apart. (2) Restyle the floating panels. Rejected: they cover the model, and the mockup's do not. (3) Restyle the docked frame the part page has and move each page to it (chosen).
- *The choices of how a model is drawn.* (1) Keep them in the View menu of the card. Rejected: two taps for a stress and one of the few things on the page that still looks like a form. (2) Short buttons over the model, each group one choice (chosen).
- *Long words about a value in the tree.* (1) Show them all. Rejected: they are most of the tree's height. (2) Remove them. Rejected: a new engineer needs them. (3) One button in the tree's head shows them; what a value still needs is always said (chosen).

**Decision.** `canvas-shell.tsx`, `layout="docked"`, drawn by `app/workspace/frame.css`:
- A bar with the work's name, its state as a badge, Chat, CAD and FEA, and the conversation's own buttons. The tree and the chat can each be hidden.
- The tree is rows: what a value is, and the value. The value's box shows only while it is used. A value that is needed and missing says "not given".
- The tools and the key are over the model at its top left (`stage-tools.tsx`). The model is framed clear of them.
- Under the model, one band: the answer in a sentence, its values as rows, and its graph beside them. Details take the band's place. A CAD page has no band: its shape and a change to apply are in a card at the model's top right.
- The conversation is the same on every view: the answers are the ones the chat view shows, and the texts that used to stand over it are gone.
- On a phone the model is on top, and one of Chat, Results (Shape on a CAD page) and Model is under it.

The joint's page and the patch's two pages are in it. The other pages keep layout D until they are moved, which is the next change.

**Consequences.** What an answer leaves out is no longer the first thing on the joint's page. It is said in one line beside the values and in full first under Details.

**Evidence.** Pictures beside the mockup at 1440 x 900, 1568 x 717 and 390 x 844, with every difference written down, are kept with the project. `tests/browser/joint.spec.ts`, `repair.spec.ts`, `cad-repair.spec.ts`, `conversation.spec.ts`.

## Amendment 3, 2026-12-23 (the other pages in the one frame, and the floating panels removed; not yet confirmed by the founder)

**Context.** After amendment 2 the coupon, the plate, the coupon's and the wing's CAD pages, the wing, the laminate and the part from a file still had looks of their own: panels floating over the model, three columns under a site header, or the first docked look.

**Options.**
- *The floating layout.* (1) Keep it beside the docked one. Rejected: two layouts in one component, and no page uses the first. (2) Remove it (chosen): the icon rail, its tabs and the fold and show buttons of the chat go with it.
- *The tree after a run.* (1) Close it, as layout D did, because it lay over the model. Rejected: it no longer covers anything, and an engineer who has an answer changes a value next. (2) Leave it open on a wide screen; on a phone the first results still take its place (chosen).
- *What the band's graph shows on each page.* (1) Leave the band to the numbers. Rejected: the graph beside the answer is what the mockup has. (2) Draw what is already in the answer: the largest stress in each ply for a coupon, a plate and a laminate, the strength used in each wall for a part, the lowest margin along the span for a wing (chosen). Each number is the answer's own, or one over its strength ratio.
- *The laminate's page.* (1) Leave it in three columns, since it has no finite element model. Rejected: it was the last page with the site's header and boxes. (2) The same frame, its view called Laminate beside Chat, since it has no CAD and no FEA (chosen).

**Decision.**
- Every workspace page is drawn by `canvas-shell.tsx` and `app/workspace/frame.css`. The property `layout` and `components/workspace/shell.tsx` are gone.
- What an area shows is chosen over the model: short buttons for what is used all the time, and one menu, More, for the rest (`stage-tools.tsx`). The key is under them.
- The graphs are one component, bars from a line at zero (`band-bars.tsx`), and for the wing its own lines.
- A wing's part is picked from one list instead of a button for each. A laminate's result units are over its stack. A part's study keeps its parameters over the model's right.
- The laminate's page draws nothing until the browser's kept problem is read, as the FEA section does.

This replaces what [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (layout D), [ADR-0062](ADR-0062-the-chat-becomes-a-workspace-product-a-solver-independent-project-three-columns-one-panel-per-step-the-assistant-beside-it.md) (three columns, for the laminate), [ADR-0111](ADR-0111-the-fea-workspace-sets-a-model-up-in-a-model-tree-on-the-left-in-the-words-of-any-finite-element-program-and-the-chat-changes-the-same-tabs.md) amendment 3 (the icon rail), [ADR-0162](ADR-0162-the-wings-stage-is-the-wing-in-3d-its-boxs-walls-coloured-station-by-station-from-the-engines-lowest-ply-margins-a-part-clicked-named-with-its-own-values-and-the-drawings-one-tap-away.md) and [ADR-0223](ADR-0223-a-parts-solve-writes-its-values-by-element-and-node-beside-its-answer-their-largest-held-to-the-answers-own-and-the-parts-3d-view-colours-them-in-twelve-bands.md) say of where things are on the page. What each page can do is unchanged.

**Consequences.** With the tree and the chat open the model has less width than under floating panels, and nothing but its tools and key over it; either can be hidden. A long answer scrolls inside its band.

**Evidence.** Pictures of every page at 1440 x 900, 1568 x 717 and 390 x 844 are kept with the project. `tests/band-bars.test.ts`; `tests/browser/studio.spec.ts`, `workspace.spec.ts`, `wing.spec.ts`, `cad.spec.ts`, `cad-wing.spec.ts`, `part.spec.ts`, `import.spec.ts`.

## Amendment 4, 2026-12-24 (four buttons over a model, one place shown everywhere, labels on the model and a shorter tree; the brief is approved by the founder, the result not yet)

**Context.** The founder found the workspace hard to follow for an engineer used to a finite element or CAD program, and approved a brief in three steps on 2026-12-23. This is its first step. The patch's page had eight buttons and a list over the model, the peaks' two labels lay on each other, a number in the answer had no place on the model, and the tree's optional values were most of its height.

**Options.**
- *The choices over the model.* (1) Smaller buttons. Rejected: the same number to read. (2) A panel of settings at the side. Rejected: it takes the model's width. (3) At most four buttons and More, each a short list; the first says the result shown (chosen).
- *The value under the pointer on the graph.* (1) The curve's value at the pointer. Rejected: it is a value between two solved points, which nothing solved. (2) The nearest solved point, marked on the graph and on the model (chosen).
- *What is on the model.* (1) Names drawn in the 3D scene. Rejected: they shrink as the view zooms out and lie on each other. (2) A layer over it, each label placed clear of the others, of the key and of the buttons (chosen).
- *The tree.* (1) Remove what is optional. Rejected: a run needs it. (2) Fold every step but the load and the plies, with its value on the folded line (chosen).

**Decision.**
- `StageMenu` (`stage-tools.tsx`) is the button and its list. It is a menu to a screen reader: arrows, Home, End and Enter work it, and Escape goes back to the button. A choice that cannot be made stays in the list and says why.
- `picked` and `hover` in `model-mark.tsx` are the one place a page points at. The model, the graph, the list of plies, the answer's rows and the chat's marks write them and read them. `lib/repair-links.ts` finds the nearest solved point and the place of each value.
- `model-labels.tsx` draws the labels, the load's arrows and what holds the model, for any page; `lib/model-labels.ts` places them. A label is a value or a condition of the report. The support is shown with a solved slice only, since the hand calculation has none. One peak is labelled, the one the colours show.
- The patch's tree opens with the load and the plies, from the top down with each one's angle and reach.
- The joint, the wing, the part, the coupon and the plate have the same parts: `StageMenu`, `ViewButton`, `ModelLabels`, and `lib/joint-links.ts`, `lib/wing-links.ts` and `lib/part-links.ts` for their places. A joint's graph and model meet at a solved column of bricks, a wing's at a station of the hand calculation, a part's at a wall, a coupon's and a plate's at a ply and the element its largest stress is in. The joint's tree opens with the load and the steps, the wing's with the layup and the loads. The part's and the coupon's trees are as they were: each of their rows is an input the run needs.
- The CAD pages and the laminate's page have the same buttons, for their views and their units.

**Consequences.** Peel takes two presses instead of one. The graph shows the stress the model shows, not both. The colors, the light and the solved mesh are as they were: they are the brief's second step.

**Evidence.** `tests/repair-links.test.ts`, `tests/model-links.test.ts`, `tests/model-labels.test.ts`; `tests/browser/repair.spec.ts` ("at most four buttons and More"), and the browser tests of each page. Pictures at 1440 x 900, 1568 x 717 and 390 x 844 are kept with the project.
