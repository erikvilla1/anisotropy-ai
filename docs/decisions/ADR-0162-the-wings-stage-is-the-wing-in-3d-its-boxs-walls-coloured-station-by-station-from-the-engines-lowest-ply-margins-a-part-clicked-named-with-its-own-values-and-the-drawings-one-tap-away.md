# ADR-0162: The wing's stage is the wing in 3D, its box's walls coloured station by station from the engine's lowest ply margins, a part clicked named with its own values, and the drawings one tap away

- Status: Proposed; drafted as ADR-0157 and renumbered 0162 on 2026-12-02, when another record took 0157 on main first
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: on the mockup, "the model needs to looks more interactive and not 2D, actual wing analysis, rotate the model where needed", "the wing rotatable, clickable where needed" and "the math should be right"; on the build plan, "ok sounds good, continue". The plan is the Claude Doc "Results through the assistant: build plan for the wing and the patch repair"; this record is its slice 3, on the plan's recommendations that the 3D wing replaces the planform as the stage and starts with the hand calculation's colours. The colour scale, the words and the controls are the drafter's | Drafted by: Claude Code
- Related: [ADR-0153](ADR-0153-a-wings-ply-check-keeps-the-governing-plys-stresses-at-limit-load-and-the-page-gets-each-walls-lowest-ply-margin-along-the-span-with-its-case.md) (the walls' margins), [ADR-0161](ADR-0161-a-wings-and-a-repairs-project-card-carries-a-one-sentence-verdict-under-its-stages-and-the-repairs-names-the-first-limit-of-the-most-complete-run-made.md) (the card's verdict), [ADR-0118](ADR-0118-the-wing-workspace-works-the-engines-hand-calculation-through-the-api-on-every-settled-change-draws-what-the-engine-returns-and-keeps-the-wing-as-its-wing-file.md) (the page draws what the engine returns), [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (layout D), [ADR-0063](ADR-0063-the-viewer-colours-fields-on-the-graphics-card-from-the-packages-values-and-ranges-unlit-for-results-and-lights-the-model-for-presentation-without-external-assets.md) (the 3D viewer), [ADR-0001](ADR-0001-deterministic-engine.md), `lib/wing-model.ts`, `components/workspace/wing-model-3d.tsx`, `components/workspace/wing-stage.tsx`
- Area: website

## Context

- The wing page's stage drew the wing from above (a planform), the margins along the span and the root section, all 2D (ADR-0118). The approved mockup draws the wing in 3D: it turns when dragged, a part clicked gives its numbers, the case's deformed shape shows at true scale, and the wing can be seen inside.
- The engine sends what a 3D wing needs (`WingViews`): the airfoil, the box's walls where the hand calculation places them, the spars, the ribs, the stations, the shear centre, each case's deflection and twist at every station, and, since ADR-0153, each wall's lowest ply margin at every station over every case with its case.
- The hand calculation works the box between the spars. Its docstring lists what it leaves out, among them "ribs as load paths" and "the leading and trailing edge skins". The mockup check of 2026-12-01 found that a drawing can say more than the math: a rib labelled with the root's margins, and colour on skin the calculation never worked.
- The case numbers of the example repeat: each of 17 cases is flown at two altitudes, so a number alone does not name a case.

## Options considered

1. **The 3D wing replaces the planform as the stage, coloured only where the hand calculation works, station by station; a part clicked states its own values; the three drawings one tap away (chosen).**
2. Keep the drawings as the stage and add the 3D wing under Details. Rejected: the founder asked for the model to be the interactive view; the plan recommends 3D as the stage.
3. Colour the whole outer skin, as the mockup did. Rejected: the leading and trailing edge skins have no margin in the hand calculation, so colour there would state a result that does not exist.
4. Colour by margin directly (the planform's warm-to-grey scale). Rejected: the approved mockup reads strength used, 0 to 100 %. Strength used is 1 / (1 + margin), the share of the strength the ultimate load takes, so the scale carries the same order as the margin and no new number is stated.
5. Blend the colours between stations. Rejected: a colour between stations would be a value the engine never sent. Each station's band reaches halfway to its neighbours and carries that station's own colour.
6. The colours from the finite element check's field. Not now: the FE check would have to send its element field (about 28 s a run); the plan keeps it for a later slice.
7. Build the scene on our own painter, as the mockup did. Rejected: the site already draws 3D with three.js and React Three Fiber (ADR-0063), with its camera fitting, its WebGL check and its tests.

## Decision

- **The stage.** On the wing page in layout D, the model area shows the wing in 3D (`WingModel3D`) when the answer carries the walls' margins. "3D wing" and "Charts" in the card switch between it and the three drawings, which are unchanged. An answer made before ADR-0153 shows the drawings, and the 3D button says to work the wing again.
- **The meshes** (`wingMeshes` in `lib/wing-model.ts`). The outer surface follows the airfoil. The box's upper and lower skins run between their walls' chordwise ends as the hand calculation places them (with spar caps, past the webs). The webs stand at the spars. The skin ahead of and behind the box, and the ribs, are separate meshes.
- **The colours.** Each wall of the box is coloured band by band: a band reaches halfway to the stations either side and carries its own station's lowest ply margin over every case (`WingViews.members`), on the mockup's scale of strength used at ultimate load, navy at 0 % to red at 100 %, the critical red past it. A station nothing loads (the tip) is dark. The leading and trailing edge skins and the ribs are grey and carry no value. The legend says the colour is the worst of the cases run at each station's weakest ply, and that grey is not worked by hand.
- **A part clicked** (`partWords`). A wall names the station nearest the click, its lowest ply margin there and the case by number, label and altitude, then its lowest along the span and where. A rib says the hand calculation takes it as the end of a buckling bay and does not work its load, and gives the lowest skin and web buckling margins of its own bays in the case shown. The skin ahead of or behind the box says the hand calculation leaves it out. Margins print to the drawing's four significant digits at most. The four walls can also be picked from the View menu.
- **The shape.** "Deformed shape" draws the chosen case at true scale: each section lifted by its station's deflection and turned by its twist about the line of shear centres, nose up positive, drawn straight between stations. The card says the case's tip rise and twist from the report.
- **See inside** sets the upper surfaces aside (faint, not clickable).
- **The verdict's spot.** The report's lowest margin is marked where the report puts it, on the skin's outer face, with "Lowest margin +0.059".
- **The view.** Drag to turn, scroll to zoom; "Whole wing" and "Above" frame it in the part of the window the panels leave clear (`FitCamera`).

## As built (2026-12-02)

- `lib/wing-model.ts`: `wingMeshes`, `bandEdges`, `stationAt`, `caseShape`, `deformed`, `marginRgb`, `USED_GRADIENT`, `partWords`, `shapeWords`, `governingSpot`, `drawnMargin`.
- `components/workspace/wing-model-3d.tsx`: `WingModel3D`, with React Three Fiber, drei's `OrbitControls`, `Grid` and `Html`, and the studio's `FitCamera` and WebGL check.
- `components/workspace/wing-stage.tsx`: the stage switch, the 3D key and View menu (look from, deformed shape, see inside, case, parts), and the part's numbers over the model. `app/workspace/canvas.css`: `.wing-model*`, `.wing-spot`, `.wing-stage-switch`, `.wing-control-row`, `.wing-parts`, `.wing-part-readout`.
- Not in the plan:
  - the case's altitude beside its number in `WingViews.members` (ADR-0153), since the example flies each number at two altitudes;
  - the verdict's words beside its spot are a page element moved with the view at every frame drawn (`PinSync`), since drei's `Html` drew an empty element on this React;
  - `data-drawn` on the model once its first frame is on the screen. The browser test that types into the wing's inputs right after the page opens now waits for it: under the test runner's software graphics, building the scene's shaders made the gap between two keystrokes longer than the 350 ms the typing takes to settle, and the test read the first keystroke's request. Since ADR-0158 that test types with the charts shown: with three tests at once, frames drawn as the page settles still stretched the gap.

## Why (evidence)

- `tests/wing-model.test.ts`, on the engine's answer to the example wing (`tests/fixtures/wing/example-answer.json`) and the wing with spar caps:
  - colour only between the walls' ends and at the spars; none on the leading and trailing edge skins or the ribs;
  - each band holds its own station only, and the tip, which nothing loads, has no colour;
  - the deformed tip's shear centre rises by the report's tip deflection (207.7 mm for case 6) and the section turns by its twist (1.09°);
  - the upper skin's words at the root are the verdict's +0.059 in case 6 at 0 m; the front web's lowest is the report's spar check, +0.261;
  - a rib at 1 m gives its own bays' buckling margins, not the root's.
- `tests/browser/wing.spec.ts`: the middle of the view is clicked on the page, the part named is the upper skin, and its words are checked against the station's margin and case in the engine's answer. Then the front web from the list, the deformed shape of cases 6 and 8, and see inside.

## Consequences

- The wing's first view is the wing itself, coloured where the hand calculation says something and grey where it says nothing.
- The assistant's answers (plan slice 5) can mark a part on this model, and a part clicked can become the chat's subject.
- The page now draws WebGL for the wing; without it the page says so and shows the drawings.
- The colours are the hand calculation's. The finite element check's field, which covers the leading and trailing edges, is a later slice.

## How we will know it was wrong

- A colour on the model disagrees with the margin the report or the part's words give for that wall, station and case.
- An engineer reads the grey skin as safe, or the colours as one case's when they are the worst over every case.
- The view is slow to turn on a laptop, or the click names a part other than the one under the pointer.
