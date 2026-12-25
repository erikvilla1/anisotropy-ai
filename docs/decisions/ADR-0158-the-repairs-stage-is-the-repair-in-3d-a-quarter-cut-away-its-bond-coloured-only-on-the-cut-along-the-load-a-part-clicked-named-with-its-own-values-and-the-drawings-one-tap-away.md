# ADR-0158: The repair's stage is the repair in 3D, a quarter cut away, its bond coloured only on the cut along the load, a part clicked named with its own values, and the drawings one tap away

- Status: Proposed; the repair cut in half along the load as plain solids, with the solved mesh and any of five results on the cut, since amendment 1; the cut moved by a slider and the parts pulled apart, since amendment 2
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: on the mockup, "the model needs to looks more interactive and not 2D, actual wing analysis, rotate the model where needed" and "the math should be right"; on the build plan, "ok sounds good, continue". The plan is the Claude Doc "Results through the assistant: build plan for the wing and the patch repair"; this record is its slice 4, "the panel with its stepped hole and a quarter cut away; the slice's shear and peel only on the cut along the load; thickness drawn larger, and the page says how much". The colour scales, the words, the plain colours and the controls are the drafter's | Drafted by: Claude Code
- Related: [ADR-0162](ADR-0162-the-wings-stage-is-the-wing-in-3d-its-boxs-walls-coloured-station-by-station-from-the-engines-lowest-ply-margins-a-part-clicked-named-with-its-own-values-and-the-drawings-one-tap-away.md) (the wing's, the same rules), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md) (the rectangles), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md) (the solved slice), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md) (the repair's page), [ADR-0161](ADR-0161-a-wings-and-a-repairs-project-card-carries-a-one-sentence-verdict-under-its-stages-and-the-repairs-names-the-first-limit-of-the-most-complete-run-made.md) (the card's verdict), [ADR-0063](ADR-0063-the-viewer-colours-fields-on-the-graphics-card-from-the-packages-values-and-ranges-unlit-for-results-and-lights-the-model-for-presentation-without-external-assets.md) (the 3D viewer), `lib/repair-model.ts`, `components/workspace/repair-model-3d.tsx`, `components/workspace/repair-stage.tsx`
- Area: website

## Context

- The repair's page drew the half slice as the engine's rectangles and the bond's stresses along it, both 2D (ADR-0135). The approved mockup draws the repair in 3D: the panel with its stepped cut, a quarter cut away, the bond coloured on the cut, the peaks marked, a part clicked giving its numbers.
- The answer carries what a 3D repair needs: the rectangles of the half slice (`RepairReport.regions`), the panel's size (the description), and the hand calculation's shear along the lap (`RepairViews.lap`, 41 points a step, both ends). A solved slice adds, along each flat stretch of adhesive, the shear and the peel at every point (`SliceReport.bond.lines`), the peaks as means over a square of adhesive, and each ply's strength ratio.
- The slice is one plane through the repair's middle, along the load (ADR-0132, the page's limits). Nothing is solved off it: a colour round the ring would state a value nobody computed.
- The engine sweeps a rectangle into a solid in two ways (`repair/section.py`, `volumes`): a ring about the middle for the patch, the cover and a round patch's adhesive; a band across the panel's width less the disc of its r0 for a laminate ply and the parts of a strip patch.

## Options considered

1. **The 3D repair replaces the drawings as the stage, coloured only on the cut along the load, point by point; a part clicked states its own values; the drawings one tap away (chosen).**
2. Colour a strip of the ledges beside the cut, as the mockup did, so the colour shows from above. Rejected: the strip is off the plane the slice is; its colour would be a value nobody computed.
3. Colour the plies by their strength ratio. Not now: the slice gives one ratio a ply, at one place; the plan keeps the bond's stresses as this slice's colour.
4. Blend between points. Rejected as for the wing: each band reaches halfway to its neighbours and carries its own point's value.
5. Shear and peel as a share of the adhesive's strengths. Rejected: both strengths are optional; the approved mockup reads MPa, 0 to a round top.
6. The patch and cover in blue, as the mockup. Rejected: blue is on the shear scale; plies stay in greys so only a worked value is in colour.
7. Our own painter, as the mockup. Rejected as for the wing (ADR-0162): the site draws 3D with three.js and React Three Fiber.

## Decision

- **The stage.** On the repair page in layout D the model area shows the repair in 3D (`RepairModel3D`). "3D repair" and "Drawings" in the card switch between it and the two drawings, which are unchanged.
- **The parts** (`repairMeshes`). Each rectangle of the slice is a closed solid: a ring for the patch, the cover and a round patch's adhesive, a band across the width less the disc of its r0 for a laminate ply and a strip patch's parts, clipped to the panel. The quarter from 270° to 360° is cut away: the cut at 0° runs along the load and is the slice's plane. The thickness is drawn larger by a power of two that makes it about a fifth of the half length, and the legend says how much ("Thickness drawn 16 times").
- **The colours.** Only the adhesive's face on the cut along the load carries values, point by point (`bondValues`): the solved slice's when it is of the repair as it is, else the hand calculation's shear, each step's points on its own ledge. Shear is drawn by its size on the mockup's scale (navy to red), 0 to a round top at or above the largest drawn (12 MPa for the example's slice); peel both ways, compression blue, tension orange to red, to its own round top. Everything else is plain: the laminate's plies in two greys, the patch's and the cover's lighter, the adhesive off the cut in tan. The legend names the source, the load, where colour is and the thickness's factor.
- **A part clicked** (`partWords`). The adhesive on the cut names its own point's shear and peel and where it is, then the slice's peak if it holds it (the mean over 0.1 mm the report gives) or its own largest; by hand, the lap's shear, the hand calculation's peak where it is, and that peel needs the slice. A ply names its angle, thickness and reach and, in the solved slice, the load at which it reaches a strength (its ratio times the load, the slice being linear) and whether it is the first. The adhesive on a cut face left open says it carries nothing in the slice. Every part can also be picked from the View menu.
- **The peaks.** The slice's largest shear and peel, or the hand calculation's largest shear, are marked on the cut where the report puts them, mid-way through their adhesive, with their words.
- **The view.** It opens framed on the repair, with the patch and cover set aside (faint, not clickable) so the bond shows, as the mockup opens. "The repair", "Above" (the whole panel) and "The cut" (square on to the cut along the load) frame it in the part of the window the panels leave clear (`FitCamera`, a third view).

## As built (2026-12-02)

- `lib/repair-model.ts`: `bondValues`, `bandEdges`, `repairFrame`, `isRound`, `outerAt`, `sweepAngles`, `repairMeshes`, `scaleTop`, `scaleTops`, `shearRgb`, `peelRgb`, `plainRgb`, `partWords`, `peakSpots`, `legendWords`.
- `components/workspace/repair-model-3d.tsx`: `RepairModel3D`. `components/workspace/model-3d-parts.tsx`: `PinSync`, `Drawn` and `niceStep`, moved out of the wing's 3D view to be shared. `components/studio/fit-camera.tsx`: the "section" view.
- `components/workspace/repair-stage.tsx`: the stage switch, the legend, the View menu (look from, colour, see through the patch, part) and the part's numbers over the model.
- Not in the plan:
  - the patch and cover set aside when the page opens, as the mockup opens;
  - the 3D view is not drawn again while the engineer types (the stage's pick is the same function on every render). The two browser tests that type twice and check that one request is sent now type with the drawings shown, the wing's and the repair's: under the test runner's software graphics each frame of a 3D view takes about a seventh of a second, and frames drawn as the page settles stretched the gap between two keystrokes past the 350 ms the typing takes to settle. Waiting for the first frame (ADR-0162) was not enough with three tests at once.

## Why (evidence)

- `tests/repair-model.test.ts`, on the engine's and the solver's answers to the two examples (`tests/fixtures/repair/example-answer.json`, `external-answer.json`, `example-solve.json`):
  - every part lies inside the panel and out of the quarter cut away, between its own faces;
  - each kind's parts hold three quarters of the engine's volume for the whole panel (`report.volumes`), within a part in 1,000 (arcs are chords of 2.5°);
  - colour only on the adhesive's face on the cut along the load, every point of a line its own band, and none on the cut faces left open;
  - by hand, each step of the lap on its own ledge's adhesive, every point of the engine's lap once; the patch bonded on top has one line through its three steps;
  - the words of the ledge of step 2 at a point are the solver's values there, its peak the report's 11.5 MPa at 37.29 mm; the hand calculation's 12.58 MPa at the inner end of the ledge of step 1; laminate ply 6 at 466.1 N/mm and the first ply;
  - the peaks marked at the report's places.
- `tests/browser/repair.spec.ts`: the middle of the view clicked names a part of the report; the ledges picked from the list, by hand and solved; peel, see through, the cut, and a click on the cut. The other repair tests switch to the drawings where they read them.
- Screenshots beside the mockup: `beside-mockup.png` in the project's files, `results-panel/slice4/`.

## Consequences

- The repair's first view is the repair itself, its bond coloured where it is worked and plain where it is not.
- The assistant's answers (plan slice 5) can mark a part or a point on the cut.
- The page now draws WebGL for the repair; without it the page says so, and the drawings are one tap away.
- Colour on the ring round the cut, or on the plies, waits for a model that solves them.

## How we will know it was wrong

- A colour on the cut disagrees with the value the chart or the part's words give at that point.
- An engineer reads the plain adhesive round the ring as unloaded, or the colours as a value off the slice's plane.
- The view is slow to turn on a laptop, or a click names a part other than the one under the pointer.

## Amendment 1, 2026-12-24 (the repair cut in half, its solved mesh on the cut, and five results; the step approved by the founder in its brief, the details the drafter's)

**Context.** A quarter cut away left two faces, of which one is solved, and coloured only the adhesive, a layer a tenth of a millimetre thick. The founder approved the brief's three steps ("Approve all three steps", 2026-12-23) after a mockup of the whole cut coloured.

**Options.**

1. *Colours carried round the patch.* Rejected again: only the cut along the load is solved.
2. *The quarter cut, with the plies coloured on one of its faces.* Rejected: the other face, plain, reads as a result of nothing.
3. *Cut in half along the load, the whole cut drawn from the solved mesh.* Chosen.

**Decision.**

- `lib/cut-face.ts` makes each rectangle of the slice a solid, its edges and its face on the cut from one function, so that a cut anywhere is made the same way. Each face is drawn once.
- Five results: the stress along the load, the adhesive's shear and its peel, the stress along each ply's fibres, and the strength used; or none, in the parts' own colours. A result that is not there names its reason on its button. By hand there is the shear alone, and no mesh lines (`lib/repair-field.ts`).
- Each element is one flat colour, or each ply at each station. The peak's label gives the solver's own reading, a mean over a square of adhesive, and the legend says a single element reads higher.
- The thickness is drawn a stated power of two times over, or true.
- The pointer reads the element or the solved point it is on, and the graph is of the same result.

**Evidence.** `tests/cut-face.test.ts` and `tests/repair-field.test.ts` against the example's own solve; `tests/browser/repair.spec.ts`, where the colour on the picture is the band of the value the pointer reads for three results.

## Amendment 2, 2026-12-24 (the cut moved, the parts pulled apart; the step approved by the founder in its brief, the details the drafter's)

**Context.** One cut shows the middle of the repair only, and the parts of a flush patch hide each other. The mockup the founder approved moves the cut and lifts the parts.

**Options.**

1. *Values carried to a cut off the middle.* Rejected: only the cut through the middle is solved.
2. *Every part's shape made again at each place of the cut.* Rejected: the outside is left out in front of the cut by the graphics card, so only the faces on the cut and the edges need it.
3. *The faces drawn again at each place, plain anywhere but the middle.* Chosen.

**Decision.**

- A slider under the model moves the cut from the whole panel to near its far side, in forty steps each way from the middle, so the solved cut is always one of its places. Off the middle there is no value, no peak and no mesh line, and the legend says which cut is solved. A result picked, a solved point, a row of the answer or the chat's mark brings the cut back to the middle.
- Pull apart lifts each part by its order in the stack (`liftsOf` in `lib/repair-view.ts`): the laminate stays, and the adhesive of one step goes as one. A label, the picked point and what the pointer is on go with their part. A slider sets how far.
- The faces of the cut before are given back to the graphics card at each place.

**Evidence.** `tests/repair-view.test.ts` on both examples and on a patch of 66 plies; `tests/browser/repair.spec.ts`, which counts the buffers the page holds as the cut goes back and forth: no more after four rounds than after one.
