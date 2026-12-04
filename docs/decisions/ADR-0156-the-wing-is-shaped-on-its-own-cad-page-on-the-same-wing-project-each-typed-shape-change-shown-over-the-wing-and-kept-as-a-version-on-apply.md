# ADR-0156: The wing is shaped on its own CAD page, on the same wing project, each typed shape change shown over the wing and kept as a version on Apply

- Status: Accepted (founder, 2026-12-04)
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep going", on slice 5 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "The wing and the patch repair through slices 1 to 4. Ribs become a list of positions so each one can be dragged." The plan's principles: "CAD first, then FEA", "drag or tell", "the AI inside". The words, the layout and every choice below are the drafter's; accepted: founder, 2026-12-04 ("Accept all six", on a decision card that named ADR-0155 amendment 1, ADR-0156, ADR-0157, ADR-0163, ADR-0165 and ADR-0063 amendment 5) | Drafted by: Claude Code
- Related: [ADR-0150](ADR-0150-cad-reads-and-changes-a-wings-shape-in-its-wing-file-by-typed-shape-changes-with-its-ribs-as-a-list-judged-by-the-engine-the-shape-and-the-hand-calculation.md) (the wing's shape map and typed shape changes), [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md) (the CAD page for a coupon or a plate), [ADR-0154](ADR-0154-the-coupon-goes-from-cad-to-fea-on-one-project-feas-geometry-tab-shows-the-sizes-cad-holds-and-edit-in-cad-goes-back-to-the-same-part.md) (Send to FEA and "From CAD"), [ADR-0118](ADR-0118-the-wing-workspace-works-the-engines-hand-calculation-through-the-api-on-every-settled-change-draws-what-the-engine-returns-and-keeps-the-wing-as-its-wing-file.md) (the wing's page), [ADR-0122](ADR-0122-a-wing-is-a-project-of-its-own-kind-kept-like-a-coupon-or-a-laminate-with-its-versions-in-the-browser.md) (a wing is a project, with versions), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), [ADR-0001](ADR-0001-deterministic-engine.md), `lib/cad-wing.ts`, `lib/cad-wing-chat.ts`, `components/workspace/cad-wing.tsx`, `components/workspace/cad-wing-context.tsx`, `components/workspace/cad-wing-chat.tsx`, `components/studio/wing-canvas.tsx`, `app/workspace/cad/wing/page.tsx`
- Area: website, assistant

## Context

- Since ADR-0150 the API reads a wing's shape (`POST /v1/wings/shape-map`) and previews typed changes of it (`POST /v1/wings/shape-changes`): the half span, the span, the chord, the airfoil, the two spars as shares of the chord, the rib spacing, the spar caps' widths, and each rib added, moved or removed by its number. The answer carries the wing file after the changes, one line a change, notes, the engine's check (`judged`) and the hand calculation before and after.
- The wing's page (`/workspace/wing`, ADR-0118) holds one wing project (ADR-0122); its Geometry step had typed boxes for the half span, chord, airfoil, spars and rib spacing, worked by the hand calculation on every settled change.
- The CAD page (ADR-0149) edits a coupon or a plate; its template list had no wing, and its assistant answered "a wing" with "The wing comes to CAD next".
- The coupon's CAD assistant reads by fixed patterns, with no model (ADR-0149); the bank `cad-wing-shape.json` held the wing's shape questions as known gaps of the wing's page.

## Options considered

1. The wing's shape stays typed on its FEA page, and the API's shape changes are only for the MCP server. Rejected: the plan puts shapes in CAD first, and a typed box there changes a size with no preview, no line of what moved and no Apply.
2. The coupon's CAD page grows a third template, the wing, in the same provider. Rejected: a wing is a project of its own kind (ADR-0122), held in a wing file, not a coupon's rows; one provider for both would hold two kinds of project.
3. A CAD page of its own for the wing, `/workspace/cad/wing`, on the same wing project the wing's FEA page opens, built like the coupon's: the shape read from the API whenever the wing settles, each typed change previewed and shown over the wing with the wing as it is dashed, kept only on Apply as a version of the wing. Chosen.
4. Apply sends the changes to a server route that changes a kept project, as the coupon's does (ADR-0149). Rejected for now: a wing's versions are kept in the browser and the project follows it to the server a moment after each change (ADR-0122); the preview's wing file is the wing after, so Apply makes it the wing, as a version that says who made it and why.

## Decision

- **The page.** `/workspace/cad/wing`, "CAD · Wing", in layout D ([ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md)), on the wing project the wing's FEA page opens (the last one changed or opened in this browser; the example while there is none). The CAD page's template list offers "Wing", and a coupon's template step links to it.
- **The tree.** Template (a straight wing; the API's notes on how the sizes move together, folded); Sizes (half span, span, chord, the airfoil by its four NACA digits, the spars in % of the chord, the spar caps' widths when the wing has caps); Ribs, one by one from the root (the root's and the tip's fixed; each inner rib's place typed, or the rib removed; a rib added at a place; the spacing typed while the ribs are spaced by one, or typed to space a list evenly again; all ribs taken away); Zones for FEA; History (the wing's versions, ADR-0122). Each edit is one typed change, sent as typed with its unit; a bare number for a spar is a percentage of the chord.
- **The 3D view.** The skin seen through, the airfoil swept along the half span (a NACA four-digit outline drawn on the page, a drawing only), the two spar webs, the ribs, and the spar caps' edges when there are caps. With a change shown, the wing as it is is dashed under the wing as changed.
- **The change's card.** One line a change as the API made it, the API's notes, the hand calculation now and changed (lowest margin, mass, tip deflection, first bending frequency), what the check says of the wing as changed, and Apply and Discard. A wing the check refuses cannot be applied. Apply makes the preview's wing file the wing, a version by "you" with "Shape changed in CAD", or by the assistant with the sentence.
- **Send to FEA.** Opens the wing's FEA page on the same wing; held, with the reason, while a change is shown and not applied or while the check refuses the wing.
- **FEA's Geometry.** On the wing's FEA page the Geometry step shows "From CAD": the half span, chord, airfoil, spars and ribs as the wing file holds them, read only, with Edit in CAD. Every other value of the wing (material, layups, loads, aerodynamics, design rules) stays typed there.
- **The assistant.** Short sentences read by fixed patterns into typed changes (`routeWingCadAsk`): "make the wing 20 % longer" (the half span by 1.2), "chord 500 mm", "move the front spar 20 mm aft", "rear spar 5 % forward", "put the rear spar at 95 % chord", "NACA 4415", "add a rib at 0.8 m", "move the third rib to 0.8 m", "move rib 3 100 mm outboard", "remove rib 3", "ribs every 400 mm", "ribs 20 % closer", "take the ribs out and put them back every 0.4 m". It answers the sizes, where the ribs are, the hand calculation's margin, mass, deflection and frequency, and whether the wing can be made; asks back when a size or an amount is missing ("How much longer?", "Is that the half span or the span?"); refuses sweep, taper, dihedral, twist, winglets and the like, a thickness (the plies give it), an airfoil not of the NACA four-digit series, and spar caps the wing has not got (they are added on the Layup step). "Send it to FEA" opens the wing's FEA page, held as the button is.
- No size of the wing is worked out on the page (ADR-0001): every value shown is the API's, and a spar's percentage is the API's share written in %.

## As built (2026-12-02)

- `lib/cad-wing.ts` (the shape map and preview readers, the words, `typedChange`, `typedAt`, `wingSketch`, `nacaOutline`), `lib/cad-wing-chat.ts` (`routeWingCadAsk`, `wingCadAnswer`), `lib/studio-api.ts` (`readWingShape`, `previewWingShapeChanges`), `components/workspace/cad-wing-context.tsx` (`WingCadProvider`), `components/workspace/cad-wing.tsx` (the columns, tree, stage, change card, status), `components/workspace/cad-wing-chat.tsx`, `components/studio/wing-canvas.tsx`, `app/workspace/cad/wing/page.tsx`; `components/workspace/wing-rail.tsx` (`WingFromCad`); `components/workspace/cad-rail.tsx` (the Wing card); `lib/workspaces.ts` (`WING_CAD_HREF`).
- The bank `tests/assistant-questions/cad-wing-shape.json` moved its questions from the wing's FEA page (where they were known gaps) to the page "cad-wing": 41 questions, every route of the wing's CAD assistant taken. The site check sets the page up and asks them (`scripts/site-check`).
- Tests: `tests/cad-wing.test.ts` (7), `tests/browser/cad-wing.spec.ts` (3: a chord typed, shown, applied as a version, sent to FEA and read there from CAD; a rib added by asking and applied on "apply"; a spar the check refuses, and a rib moved by typing its place); `tests/browser/wing.spec.ts` types the gross weight where it typed the half span and the chord.
- Not built yet: drag handles on the wing, and the patch repair on the CAD page (the rest of slice 5).

## Why (evidence)

- `npx tsx --test tests/assistant-questions.test.ts tests/cad-wing.test.ts`: 30 and 7 passed, 0 failed, on 2026-12-02; `npm test`: 747 passed after the site check learned the page. `npx tsc --noEmit`: no error.
- `npx playwright test -c playwright.studio.config.ts wing.spec.ts cad.spec.ts cad-wing.spec.ts` on the preview build: 23 passed on 2026-12-02 (two wing tests rerun after moving them off the geometry boxes).
- Seen in a browser against the API run locally on 2026-12-02: the example wing drawn, "move the front spar to 30%" shown as "Front spar (share of the chord): 0.25 → 0.3 (30 % of the chord)" and applied, the hand calculation's lowest margin then −0.082; "add a rib at 0.8 m" shown as rib 3 of 6, with the ribs dashed where they were.
- No evidence yet from an engineer or the class using it.

## Consequences

- The wing's shape is changed in one place, CAD, with a preview and a version for each change; its FEA page reads it.
- A wing typed by hand on the FEA page before this page keeps its values: the file is unchanged, only where its shape is edited moves.
- A wing file whose airfoil is a list of points is drawn with a NACA 0012 outline in CAD (the drawing only); setting a NACA name replaces it.
- The first change made to the example wing, before it is kept, becomes the wing's first version (as on the FEA page, ADR-0122): its why is not kept.

## How we will know it was wrong

- Engineers go back to the FEA page to change a span or a chord, or ask the wing's FEA assistant for shape changes it cannot make.
- A change shown over the wing differs from the wing after Apply, or the FEA page's From CAD differs from CAD's sizes.
- The class's wings need a shape the template has not got (taper, sweep) before the next slice can add it.
