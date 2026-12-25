# ADR-0157: The patch repair is shaped on its own CAD page, on the same repair, each typed shape change shown over the repair and made the repair's only on Apply

- Status: Accepted (founder, 2026-12-04); a panel said bigger or smaller changes its length and width alike since amendment 1 (proposed); the step length on a slider and a shown change worked by hand since amendment 4 (proposed)
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep going", on slice 5 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "The wing and the patch repair through slices 1 to 4." The plan's principles: "CAD first, then FEA", "drag or tell", "the AI inside". The words, the layout and every choice below are the drafter's; accepted: founder, 2026-12-04 ("Accept all six", on a decision card that named ADR-0155 amendment 1, ADR-0156, ADR-0157, ADR-0163, ADR-0165 and ADR-0063 amendment 5) | Drafted by: Claude Code
- Related: [ADR-0151](ADR-0151-cad-reads-and-changes-a-repairs-shape-through-its-repair-file-by-typed-shape-changes-that-wrap-the-engines-repair-changes-and-the-engine-judges.md) (the repair's shape map and typed shape changes), [ADR-0156](ADR-0156-the-wing-is-shaped-on-its-own-cad-page-on-the-same-wing-project-each-typed-shape-change-shown-over-the-wing-and-kept-as-a-version-on-apply.md) (the wing's CAD page, built the same way), [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md) (the CAD page for a coupon or a plate), [ADR-0154](ADR-0154-the-coupon-goes-from-cad-to-fea-on-one-project-feas-geometry-tab-shows-the-sizes-cad-holds-and-edit-in-cad-goes-back-to-the-same-part.md) (Send to FEA and "From CAD"), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md) (the repair's page), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) (the repair's chat previews a change on a copy), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), [ADR-0001](ADR-0001-deterministic-engine.md), `lib/cad-repair.ts`, `lib/cad-repair-chat.ts`, `components/workspace/cad-repair.tsx`, `components/workspace/cad-repair-context.tsx`, `components/workspace/cad-repair-chat.tsx`, `components/studio/repair-canvas.tsx`, `app/workspace/cad/repair/page.tsx`
- Area: website, assistant

## Context

- Since ADR-0151 the API reads a repair's shape (`POST /v1/repairs/shape-map`) and previews typed changes of it (`POST /v1/repairs/shape-changes`): the panel's length and width, the damage (the deepest cut or the hole), the step length, the overlap past the widest cut (the cover plies') or past the hole (the patch's), the bondline, the number of steps and the plies in each, the cover plies on or off, and a patch on top round or a strip across the panel. The answer carries the repair file after the changes, one line a change, the engine's check (`judged`) and what the engine works out (the depth of the cut, the plies cut and left, the diameters).
- The repair's page (`/workspace/repair`, ADR-0135) held the repair in this browser and worked it by hand on every settled change; its Patch step had typed boxes for the damage, the steps, the step length and the overlap, and its Panel step the panel's sizes. Only the MCP server used the shape routes; the bank `cad-repair-shape.json` held their questions for it.
- The wing has had its own CAD page since ADR-0156; the CAD page's template list offered a coupon, a plate and a wing.

## Options considered

1. The repair's shape stays typed on its FEA page. Rejected: the plan puts shapes in CAD first, and a typed box there changes a size with no preview, no line of what moved and no Apply.
2. A CAD page of its own for the repair, `/workspace/cad/repair`, on the same repair the FEA page holds, built like the wing's: the shape read from the API whenever the repair settles, each typed change previewed and shown over the repair with the repair as it is dashed, made the repair's only on Apply. Chosen.
3. Apply keeps versions of the repair, as a wing's are kept (ADR-0122). Rejected for now: a repair is not yet a project with versions; it is one description kept in this browser (ADR-0135), and Apply replaces it as the FEA page's file and example buttons do.

## Decision

- **The page.** `/workspace/cad/repair`, "CAD · Patch repair", in layout D ([ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md)), on the repair the repair's FEA page holds (the one kept in this browser; the flush example while there is none). The CAD page's template list offers "Patch repair", and its assistant opens it on "a patch repair".
- **The tree.** Template (the kind: flush in a stepped cut or bonded on top over a hole; the API's notes and what the template cannot hold, folded); Sizes (the panel, the damage, the step length, the overlap, the bondline; the cover plies, on with their angles and reach or taken off; a patch on top's outline, round or a strip); Steps (the count and the plies in each, then each step from the widest: how far it reaches, its patch plies and the laminate plies it cuts; a step added or removed); the plies as FEA sets them, read only; what the engine works out; Zones for FEA. Each edit is one typed change, sent as typed with its unit; the engine converts and checks.
- **The kind.** Changing the kind is not a size change: it waits for a change shown, and a kind tried and put back gives back what the repair had as that kind (the cover plies; a patch on top's outline, overlap, material, and its plies while the steps take as many), on the CAD page and on the FEA page alike (`withKindKept`).
- **The 3D view.** The panel seen through; for a flush repair the patch's plies at the heights of the laminate plies each step cuts, and the cover plies over them; for a patch on top the panel's hole and the steps stacked on the face, or strips across the panel. The thickness is drawn a round number of times over so the steps can be seen, and the key says how many. With a change shown, the repair as it is is dashed under the repair as changed.
- **The change's card.** One line a change as the API made it, what the engine works out now and changed (the rows that move), what the check says of the repair as changed, and Apply and Discard. A repair the check refuses cannot be applied.
- **Send to FEA.** Opens the repair's FEA page on the same repair; held, with the reason, while a change is shown and not applied or while the check refuses the repair.
- **FEA's Shape step.** On the repair's FEA page the step that held the patch's shape is "Shape", "From CAD": the panel, the damage, the steps, the step length, the plies in each, the overlap, the outline and the bondline as the repair file holds them, read only, with Edit in CAD. The plies, their materials, the adhesive's properties and the load stay typed there; "Panel and load" becomes "Load".
- **The assistant.** Short sentences read by fixed patterns into typed changes (`routeRepairCadAsk`): "hole 30 mm", "make each step 20 % longer", "add two steps", "panel 400 × 250 mm", "0.2 mm bondline", "two plies in each step", "take the cover plies off", "make the patch a strip across the panel". It answers the sizes, the steps (all of them, or the one named: "what does step 2 cut?"), the plies, what the engine works out and whether the repair can be made; asks back when an amount is missing ("How much bigger?"); refuses what the template cannot hold (a scarf, steps of different lengths, an off-centre or curved repair) and a thickness (the plies give it). "Send it to FEA" opens the repair's FEA page, held as the button is; the bondline's stresses are worked there.
- No size of the repair is worked out on the page (ADR-0001): every value shown is the API's; the drawing only draws them.

## As built (2026-12-02)

- `lib/cad-repair.ts` (the shape map and preview readers, the words, `typedChange`, `typedCount`, `typedAngles`, `workedRows`, `repairSketch`, `thicknessScale`), `lib/cad-repair-chat.ts` (`routeRepairCadAsk`, `repairCadAnswer`, `stepNamed`), `lib/studio-api.ts` (`readRepairShape`, `previewRepairShapeChanges`), `lib/repair.ts` (`withKindKept`), `components/workspace/cad-repair-context.tsx` (`RepairCadProvider`), `components/workspace/cad-repair.tsx` (the columns, tree, stage, change card, status), `components/workspace/cad-repair-chat.tsx`, `components/workspace/cad-value-box.tsx` (the typed box, shared with the wing's page), `components/studio/repair-canvas.tsx`, `app/workspace/cad/repair/page.tsx`; `components/workspace/repair-context.tsx` (`opened`, `changeKind`); `components/workspace/repair-rail.tsx` (`RepairFromCad`); `components/workspace/cad-rail.tsx` and `lib/cad-chat.ts` (the Patch repair card, "a patch repair"); `lib/workspaces.ts` (`REPAIR_CAD_HREF`).
- The bank `tests/assistant-questions/cad-repair-shape.json` now asks its questions of the pages "cad-repair" (the flush example) and "cad-repair-external" (the example bonded on top), every route of the repair's CAD assistant taken; its MCP questions are kept. The site check sets both pages up and asks them (`scripts/site-check`).
- Tests: `tests/cad-repair.test.ts` (6), on the API's own answers written by `scripts/make-repair-cad-fixtures.ts` to `tests/fixtures/cad/repair.json`; `tests/repair.test.ts` (a kind put back loses nothing); `tests/browser/cad-repair.spec.ts` (3: a panel length typed, shown, applied, sent to FEA and read there from CAD; two steps added by asking and applied on "apply"; a bondline the check refuses, the kind changed and put back, and the strip); `tests/browser/repair.spec.ts` reads the shape from "From CAD" where it typed it.
- Not built yet: drag handles on the repair and the wing (the rest of slice 5).

## Why (evidence)

- `npx tsx --test tests/cad-repair.test.ts tests/repair.test.ts tests/assistant-questions.test.ts tests/site-check.test.ts`: 6, 13, 30 and 25 passed, 0 failed, on 2026-12-02. `npx tsc --noEmit`: no error. `cd api && uv run pytest tests/test_repair_shape_tools.py tests/test_assistant_questions.py`: 66 passed, 1 skipped.
- `npx playwright test -c playwright.studio.config.ts cad-repair.spec.ts repair.spec.ts cad.spec.ts` on the preview build: 25 passed on 2026-12-02.
- Seen in a browser against the API run locally on 2026-12-02: the flush example drawn, "Flush: 4 steps of 12.5 mm round a 25 mm cut, 4 plies deep; 125 mm across with the cover plies; in a 300 × 200 mm panel."; the step length typed as 20 shown as "Step length (mm): 12.5 → 20", the widest cut 100 → 145 mm and the repair 125 → 170 mm across; the kind made on top and put back with its cover plies; "what does step 2 cut?" answered "Step 2 cuts laminate ply 7". On a phone the page is no wider than the screen.
- No evidence yet from an engineer using it.

## Consequences

- The repair's shape is changed in one place, CAD, with a preview for each change; its FEA page reads it, and its chat's own previews (ADR-0136) still change it there.
- A repair kept in this browser before this page keeps its values: the description is unchanged, only where its shape is edited moves.
- A change made on the CAD page has no undo beyond Discard before Apply; after Apply the earlier repair is gone, as after a typed box on the FEA page.

## How we will know it was wrong

- Engineers go back to the FEA page to change a step length or a hole, or ask the repair's FEA assistant for shape changes.
- A change shown over the repair differs from the repair after Apply, or the FEA page's From CAD differs from CAD's sizes.
- Engineers ask to undo an applied change: the repair then needs versions, as a wing has.

## Amendment 1, 2026-12-14 (a panel said bigger or smaller, neither size named, changes its length and its width alike)

**Context.** The repair's CAD assistant read "make the panel bigger" as nothing ("I couldn't read that"), because a panel has two sizes
and the sentence names neither. The check names exactly that change when steps or a patch grow past the panel ("the panel must be longer
and wider than that"), and the scarf and near-the-edge refusals now point to it (ADR-0149 amendment 1, the answer checker's sort of the
site check of 2026-12-13).

**Options.** (a) Ask which size, as "make the repair bigger" does: rejected, "the panel" is one thing and both of its sizes bound the
repair. (b) Scale only the length: rejected, arbitrary. (c) Change both alike, by the percent or the amount said, and ask how much
when none is said: chosen.

**Decision.** In `lib/cad-repair-chat.ts` (`panelAlike`), a clause naming the panel, said bigger, larger, smaller, enlarged, grown or
shrunk, and naming neither its length nor its width, becomes the same change to both: a percent scales both, an amount ("50 mm
smaller", "by 2 in") adds it to both, and with no number it asks "How much bigger, in its length and its width alike?" with two
examples that name the panel. "Wider", "longer" and the like keep naming one size. The drafter's choice; not founder-confirmed.

**Evidence.** `tests/assistant-questions/cad-repair-shape.json`, three questions ("make the panel bigger", "make the panel 10% larger",
"the panel 50 mm smaller"), held by `tests/assistant-questions.test.ts`.

## Amendment 2, 2026-12-23 (the page works the repair of the conversation it is opened on; not yet confirmed by the founder)

**Decision.** The page and the repair's FEA page share a conversation ([ADR-0235](ADR-0235-a-conversation-is-kept-on-the-server-with-the-joint-or-patch-it-is-about-and-only-the-person-who-had-it-can-open-it.md)): "Send to FEA" and "Edit in CAD" carry its id in the address, and what was said on one is read on the other in its words. This replaces "the one kept in this browser".

**Evidence.** `tests/browser/cad-repair.spec.ts`.

## Amendment 3, 2026-12-23 (the page in the workspace's one frame; not yet confirmed by the founder)

**Decision.** The patch's CAD page takes the frame of [ADR-0227 amendment 2](ADR-0227-the-part-page-is-docked-panels-as-the-rib-mock-draws-them-and-the-start-screen-is-the-one-approved-on-2026-12-07.md). The shape in words, what the hand calculation gives it, the change with Apply and Send to FEA are in one card at the model's top right. The model can be looked at from three sides.

**Evidence.** `tests/browser/cad-repair.spec.ts`.

## Amendment 4, 2026-12-24 (the step length on a slider, a shown change worked by hand; the step approved by the founder in its brief, the details the drafter's)

**Context.** The step length is the size an engineer tries most, and a change shown over the repair gave its new sizes and not its stress: the stress came only once the change was applied.

**Options.** *The slider changes the repair itself.* Rejected: a change on this page is shown first and made on Apply. *A change for each place the slider stood.* Rejected: the card would list every one of them.

**Decision.** A slider under the drawing sets the step length. Each place it rests is one shown change, in the place of the last; back where it was, no change is left. It stops where the repair would leave the panel, and what the shape's check says stands as before. A shown change, from the slider or not, is worked by hand by `POST /v1/repairs/analyze`, and the card gives its stresses. A slice solved for the repair as it was is said to be out of date.

**Evidence.** `tests/browser/cad-repair.spec.ts` and `tests/repair-view.test.ts`.
