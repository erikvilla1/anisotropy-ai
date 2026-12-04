# ADR-0155: A coupon's sizes have drag handles on the CAD page, redrawn in the browser while dragged and sent as one typed change on release

- Status: Proposed; the wing and the patch repair have handles too since amendment 1 (confirmed by the founder 2026-12-04)
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep going", on slice 4 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "Drag handles on the coupon. Length, width, tab length and the hole. The browser redraws while dragging, and the server works on release." The plan's principle: "drag or tell". The words, the guards and every choice below are the drafter's; amendment 1 confirmed: founder, 2026-12-04 ("Accept all six", on a decision card that named ADR-0155 amendment 1, ADR-0156, ADR-0157, ADR-0163, ADR-0165 and ADR-0063 amendment 5) | Drafted by: Claude Code
- Related: [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md) (the CAD page: typed changes shown over the part, kept on Apply), [ADR-0148](ADR-0148-cad-reads-and-changes-a-coupons-or-a-plates-shape-through-its-size-rows-by-typed-shape-changes-that-the-fea-setup-check-judges.md) (the shape map and `set`), [ADR-0154](ADR-0154-the-coupon-goes-from-cad-to-fea-on-one-project-feas-geometry-tab-shows-the-sizes-cad-holds-and-edit-in-cad-goes-back-to-the-same-part.md) (Send to FEA waits while a change is shown), [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (the canvas shell and its framing), [ADR-0001](ADR-0001-deterministic-engine.md), `lib/cad-drag.ts`, `components/studio/drag-handles.tsx`, `components/studio/sketch-canvas.tsx`, `components/workspace/cad-stage.tsx`
- Area: website

## Context

- Since ADR-0149 a coupon's size on the CAD page changes in three ways: typed under Sizes, a standard's size class, or a sentence to the assistant. Each is a typed shape change previewed by the API (`/v1/workspace/shape-changes`) and shown over the part, with the part as it is dashed, until Apply.
- The part is drawn in three.js from the rows (`sketchOf`), with the coupon's corner at the origin, x across and y along the load; the view is framed again whenever the part's extent changes (`FitCamera`, ADR-0134).
- A preview takes 0.17 s to 0.31 s on the service warm (ADR-0148, slice 1 timings), longer cold.
- drei's `Html` (one React root per element) unmounted its roots during a render under React 19 in the browser test ("Attempted to synchronously unmount a root while React was already rendering") and the first handle was missing from the page.

## Options considered

1. Ask the API for a preview while the dot moves (throttled). Rejected: the plan says the server works on release, and at 0.2 s to 0.3 s a call the part would lag the pointer.
2. Apply on release, with no preview. Rejected: every change on the CAD page is shown over the part and kept only on Apply (ADR-0149); a drag is a change like a typed size.
3. Handles as three.js meshes taking the scene's pointer events. Rejected: not reachable by keyboard, hard for a browser test to find, and a few pixels wide at the home view.
4. Handles as drei `Html` elements. Tried and rejected: see the last point of Context.
5. Handles as page elements over the canvas, placed after each frame from the camera, the drag read by casting the pointer's ray onto the part's face; the browser redraws the part from the size dragged to; on release one `set` change goes to the API and is shown over the part. Chosen.
6. Grow the coupon about its centre while dragging, as the grips centre it. Rejected for the drag: the dot would move twice as fast as the pointer. The dragged end follows the pointer, the far end stays; the dashed part as it is is centred on the part dragged, as for any change shown (ADR-0149).

## Decision

- **Which handles.** On the CAD page, on a coupon (not a plate, not a dog-bone): a dot at the end of the coupon for the length, on its side for the width, on the bottom tab line for the tab length when tab lines are drawn, and on the hole's edge for the hole's diameter when a hole is drawn. Beside a hole, the width's dot stands higher up the side. A dog-bone's outline comes from sizes no dot stands for, so its sizes stay typed.
- **While dragging.** The part is redrawn in the browser from the rows shown with the size dragged to, the part as it is dashed under it, and the size beside the dot ("Length 293 mm"). Nothing is sent. The view holds still while a dot is dragged, so the dot stays under the pointer, and frames the part again after.
- **The size.** The engineer's own, as if typed: the pointer's move along the dot's axis (twice it for a diameter), snapped to a step of the part's unit (1 mm, half for a hole; 0.001 m; 0.05 in, 0.01 for a hole), held between the least size that keeps the part drawable (a length longer than both tabs, a width wider than the hole, a tab under half the length) and four times the size at the start of the drag. A move under half a step changes nothing. The page works out no size of the part from another (ADR-0001).
- **On release.** One typed change, `{"action": "set", "size": <key>, "value": <size>}`, is previewed by the API on the part as it stands (after any change already shown) and shown over the part as a typed size is, with Apply and Discard. A refusal is said beside the part, and the part goes back as it was.
- **The keyboard.** A dot is a slider: the arrow keys step it, Shift or Page Up and Page Down by ten steps; Enter (or leaving the dot) sends it; Escape puts it back.
- The part card says "Drag a dot to change a size." while no change is shown.

## As built (2026-12-02)

- `lib/cad-drag.ts` (`handlesOf`, `dragged`, `keyed`, `sizeText`, `withDragged`), `components/studio/drag-handles.tsx` (`HandleTracker` inside the scene, `HandleDots` beside the canvas), `components/studio/sketch-canvas.tsx` (`handles`, the view held while dragging), `components/workspace/cad-stage.tsx` (the drag's state and the change on release), `app/workspace/workspace.css`.
- Tests: `tests/cad-drag.test.ts` (6: where each dot sits, the limits, the snap, the keys, the rows redrawn); `tests/browser/cad.spec.ts` (the width dragged from 15 to 25 mm with the mouse, no request while dragging, one `set` on release, shown as "Width (mm): 15 → 25"; then the same with Shift and the arrow key and Enter; Escape puts it back).
- The assistant is unchanged, so no question bank changed.

## Why (evidence)

- `npx tsx --test tests/cad-drag.test.ts tests/cad-shape.test.ts tests/model-tree.test.ts tests/assistant-questions.test.ts tests/changelog.test.ts`: 55 passed, 0 failed, on 2026-12-02. `npx tsc --noEmit`: no error.
- `npx playwright test cad.spec.ts` against `next dev`: 5 passed (57 s) on 2026-12-02.
- Seen in a browser on 2026-12-02 (screenshots of a test run): three dots on a 250 × 15 mm coupon with bonded tabs; the length dragged to 293 mm with its size beside the dot and the part as it was dashed.
- No evidence yet from an engineer using it, or from a touch screen.

## Consequences

- A size can be changed by dragging, as by typing or asking, and every way ends in the same change shown over the part.
- A size dragged lands on the step: 262 mm, not 262.37 mm. A size off the step is typed.
- The plate and the dog-bone have no dots yet.
- The FEA page's sketch is unchanged: it passes no handles.

## How we will know it was wrong

- Engineers take a dot and the part does not follow the pointer (the site check's or a user's session shows drags that end with no change sent, or the same size dragged back and forth).
- A dragged size differs from the size beside the dot, or more than one change is sent for one drag.
- A drag on a touch screen turns the view instead of moving the dot.

## Amendment 1, 2026-12-02 (the wing and the patch repair get handles; while dragged, only the size dragged is drawn; confirmed by the founder 2026-12-04)

**Context.** Slice 5 of the plan brings the wing (ADR-0156) and the patch repair (ADR-0157) through slices 1 to 4, and its words are "Ribs become a list of positions so each one can be dragged". A coupon's sizes move nothing else, so the coupon is redrawn whole from its rows while a dot moves. A wing's or a repair's do: a longer half span may move the ribs, and a larger cut moves every step, by the API's own rules.

**Options.** (1) Redraw the wing or the repair whole while a dot moves, working out on the page what the dragged size moves: rejected, the page would work out sizes from another (ADR-0001), and could draw what the API then does not make. (2) Draw the part as it is, with only the size dragged to drawn over it, and leave what else it moves to the API on release, shown over the part as any change: chosen. (3) No handles on the wing or the repair, sizes typed and asked only: rejected, the plan's "drag or tell" and its words on the ribs.

**Decision.**
- **The wing's dots**, on the chord's plane: the half span at the middle of the tip; the chord at the root's trailing edge; each spar where it meets the root, in % of the chord; each inner rib at the middle of its chord. The root's and the tip's ribs have none. A spar is held between the leading edge and the other spar, a rib between its neighbours. Lengths snap to a centimetre (10 mm, half an inch, 0.05 ft), a spar to 1 % of the chord. On release: `set` the size in the wing's unit, `set` a spar in `%`, or `move_rib` the rib `at` its place, as if typed.
- **The repair's dots**, on the laminate's top face as drawn: the panel's length at its end and its width at its side (each moving twice its edge, the panel held wider than the repair); the damage at the cut's or the hole's edge (a diameter); the step length at the widest step's edge, which moves the steps between it and the innermost one, so a share of it (none with one step); the overlap at the cover plies' edge (flush with cover plies) or the innermost step's (on top). The panel's sizes snap to a millimetre, the rest to half of one (0.05 and 0.01 in). On release: `set` the size, in the repair's own unit.
- **While dragged**, the part as it is stays drawn and the size dragged to is drawn over it in white: the tip, the root and tip outlines at the chord dragged to, a spar or a rib where its dot is; the panel's outline, the cut's edge, the widest step's or the overlap's edge where its dot is. The view holds still, the size is beside the dot, nothing is sent. The keyboard, Escape and a refusal said beside the part work as on the coupon.
- The handle is one module for all three parts (`lib/cad-drag.ts`: a handle's key is any size, its rate any factor, its dot at a height of its own).

**As built.** `lib/cad-drag.ts` (`handle`, `moved`), `lib/cad-wing.ts` (`wingHandles`, `wingDragChange`), `lib/cad-repair.ts` (`repairHandles`, `repairDragChange`), `components/workspace/use-handles.ts`, `components/studio/wing-canvas.tsx` and `components/studio/repair-canvas.tsx` (the dots, the size dragged to, the view held), `components/workspace/cad-wing.tsx` and `components/workspace/cad-repair.tsx` (the stages). Tests: `tests/cad-wing.test.ts` and `tests/cad-repair.test.ts` (one each: where each dot sits, its limits, its change); `tests/browser/cad-wing.spec.ts` (rib 3 dragged with the mouse from 1 to 0.8 m, sent once as `move_rib`; the rear spar stepped to 95 % by the keyboard and refused by the check; Escape); `tests/browser/cad-repair.spec.ts` (the panel's end dragged from 300 to 400 mm; the cut stepped to 30 mm by the keyboard). The assistant is unchanged, so no question bank changed.

**Evidence.** `npx tsx --test tests/cad-wing.test.ts tests/cad-repair.test.ts tests/cad-drag.test.ts`: 21 passed on 2026-12-02. `npx playwright test -c playwright.studio.config.ts cad-repair.spec.ts cad-wing.spec.ts cad.spec.ts` on the preview build: 13 passed. Seen in a browser against the API run locally: the repair's widest step dragged out, "Step length 22 mm" beside the dot and a white ring where it was taken to, then "Step length (mm): 12.5 → 22" shown over the repair; the wing's rib 3 dragged to 0.84 m, then "Rib 3 moved from 1 m (50 % of the half span) to 0.84 m (42 % of the half span)". No evidence yet from an engineer using them.
