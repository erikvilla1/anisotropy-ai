# ADR-0155: A coupon's sizes have drag handles on the CAD page, redrawn in the browser while dragged and sent as one typed change on release

- Status: Proposed
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep going", on slice 4 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "Drag handles on the coupon. Length, width, tab length and the hole. The browser redraws while dragging, and the server works on release." The plan's principle: "drag or tell". The words, the guards and every choice below are the drafter's | Drafted by: Claude Code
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
