# ADR-0154: The coupon goes from CAD to FEA on one project; FEA's Geometry tab shows the sizes CAD holds, and Edit in CAD goes back to the same part

- Status: Proposed
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep going", on slice 3 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "Send to FEA, for the coupon. One project goes from CAD to FEA. FEA's Geometry tab becomes "From CAD" with an "Edit in CAD" link. FEA fills the laminate and the tabs with plies and material." and "CAD comes first: You make the part in CAD, then send it to FEA to analyse it. FEA no longer holds the part's sizes." One project for both was the plan's default (its open choice 2). The words, the guards and every choice below are the drafter's | Drafted by: Claude Code
- Related: [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md) (the CAD page, on the project FEA opens), [ADR-0148](ADR-0148-cad-reads-and-changes-a-coupons-or-a-plates-shape-through-its-size-rows-by-typed-shape-changes-that-the-fea-setup-check-judges.md) (the shape map and its zones), [ADR-0111](ADR-0111-the-fea-workspace-sets-a-model-up-in-a-model-tree-on-the-left-in-the-words-of-any-finite-element-program-and-the-chat-changes-the-same-tabs.md) (the model tree), [ADR-0090](ADR-0090-a-tension-coupon-is-built-from-its-material-and-layup-and-the-standard-and-the-software-choose-the-rest-and-say-so.md) (the standard's sizes for blank rows), [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md) (a switch to another section asks first when work is open), [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md) (a plate's sizes from a STEP file), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the question banks), `components/workspace/from-cad.tsx`, `components/workspace/cad-stage.tsx`, `components/workspace/tension-screen.tsx`
- Area: website, assistant

## Context

- Since ADR-0149 the CAD page and the FEA page open the same project (the newest coupon project in this browser), so a part made in CAD is the part FEA analyses. CAD reached FEA by a text button, "Analyse it in FEA", that went whether or not a change was still shown over the part, and the CAD assistant carried every message it sent to FEA, where "send it to FEA" was then read by a model.
- FEA's Geometry tab on the model tree (the tension screen, which every customer and the founders see on the hosted site; ADR-0089) still edited the coupon's length, width and tab length, so a coupon's sizes had two places to be changed.
- From FEA, the chat's "CAD please" asked "Open CAD? Your coupon is saved under Projects" and then opened CAD on a new blank project (ADR-0124, `projectFor`), not on the coupon being analysed.
- A tension coupon has one zone for FEA to fill, the laminate (`shape_tools.shape_map`, `zones`); bonded tabs, which add four tab zones, are offered only where every test is (ADR-0089), on the column of steps (`FeaRail`), not on the tension screen.

## Options considered

1. Send a copy of the part from CAD to a project of FEA's own. Rejected for the reason ADR-0149 gave: two copies of the same rows, and every later change would have to be merged one way.
2. One project; FEA's Geometry tab shows the sizes read only, with Edit in CAD, and Send to FEA opens FEA on the same project. Chosen.
3. One project, and FEA keeps its size rows beside an "Edit in CAD" link. Rejected: two places to change a size is what the plan removes ("FEA no longer holds the part's sizes").
4. Send to FEA always goes, and FEA says what is missing. Rejected for two cases: a change shown and not applied would be left behind without a word, and a part the check refuses cannot be drawn, so FEA could only send the engineer back. Both are said on the button and by the assistant.
5. The plate in this slice too. Left for a later step: the plate's Geometry tab also holds the STEP file's control (ADR-0147) and the regions drawn for its boundary conditions, so its sizes move to CAD together with the STEP file.

## Decision

- **Send to FEA.** The CAD page's card has a "Send to FEA" button where "Analyse it in FEA" was. It opens FEA on the same project; nothing is copied and no version is made. It waits, with the reason on the button and beside it, while a change is shown over the part and not applied ("Apply or discard the change first.") and while the setup check refuses the part ("The part can't go to FEA yet. Length (mm): required ..."). A part not read yet, or one the service could not read, goes: FEA checks it itself. `sendHeld` in `lib/cad-shape.ts` gives the one reason for both the button and the assistant.
- **The CAD assistant** answers "send it to FEA", "run it in fea", "set up the loads" and the like with the same guard: a question back ("Apply the change shown first") while a change is shown, a refusal while the check refuses the part, otherwise FEA opened on the same part. It carries the message to FEA's assistant only when it says more than "FEA" (a number or a layup) or asks to run, so "send it to FEA" is not read again there by a model.
- **FEA's Geometry tab, for a coupon on the tension screen,** shows "From CAD": the length, width and tab length as written in CAD or, marked "std.", as the standard chose them in the latest check; "standard" before any check under D3039; "No size yet: give the part its length and width in CAD." with no standard and no size. "Edit in CAD" opens CAD on the same project (held back while a run is going). The tab says the zone FEA fills: "The part is one zone, the laminate: FEA fills it with the material and the layup below." The tab's one line stays the size ("250 × 15 mm, 56 mm tabs"); "set in CAD" replaces "your own size" when no size is given, and the Test tab's "No standard" reads "Your own size, set in CAD". What the software chose and why stays under the tab, as before.
- **FEA's assistant opens CAD on the same part.** "edit the shape in CAD", "CAD please" or "make it 300 mm long in CAD" on a coupon or a plate opens CAD at once on the project open, carrying the message when it says more than "CAD" (CAD's own reader then shows "make it 300 mm long" over the part), with no question first: nothing is left behind. While a run is going, it still asks first, and a fibre tow record, which has no CAD template, keeps ADR-0124's switch. Laminate and the wing keep ADR-0124's question.
- **Unchanged.** The plate's Geometry tab; the column of steps where every test is offered (`FeaRail`), which keeps its size rows and its Tab material row until each of its tests has a CAD template; FEA's assistant, which still changes a size when asked in FEA ("make it 300 mm long"), on the same rows CAD reads, until slice 6 gives the planner CAD's tools.

## As built (2026-12-02)

- `lib/cad-shape.ts` (`sendHeld`), `lib/cad-chat.ts` (the guard on the FEA route), `lib/model-tree.ts` (`fromCadRows`), `components/workspace/from-cad.tsx` (the Geometry tab's block), `components/workspace/cad-stage.tsx` (`CadStatus`: Send to FEA), `components/workspace/cad-chat.tsx` (what is carried to FEA), `components/workspace/tension-screen.tsx` (the coupon's Geometry tab), `components/workspace/fea-workspace.tsx` and `components/studio/coupon-chat.tsx` (CAD on the same part), `app/workspace/workspace.css`.
- Banks: `cad-page` (46 questions: "send it to FEA" and "run it in fea" go, "analyse it in fea" and "ok send to fea pls" on a part with no size are refused), `sections` ("edit the shape in CAD" and "make it 300 mm long in CAD" open CAD at once), `step-in` ("open CAD" on a plate and "import a step file" on a coupon open CAD at once; the harness follows the chat).
- Tests: `tests/cad-shape.test.ts` (the guard, the button's words and the assistant's route), `tests/model-tree.test.ts` (`fromCadRows`), `tests/browser/cad.spec.ts` (a coupon made in CAD, held while a change is shown, sent, read in FEA's Geometry tab with no field to type in, and back to CAD on the same part; FEA's assistant opening CAD on a kept coupon with its message); two version tests of `tests/browser/workspace.spec.ts` now edit the element size, as a coupon's size is no longer typed in FEA.
- Different from the plan: "the tabs" are filled only where bonded tabs exist, on the every-test column, whose Tab material row is unchanged; the tension screen's coupon has one zone.

## Why (evidence)

- `npx tsx --test tests/*.test.ts`: 733 tests, 732 passed, 0 failed, on 2026-12-02 (the question banks among them). `npx tsc --noEmit`: no error.
- `npx playwright test cad.spec.ts` against `next dev`: 4 passed (28 s); `workspace.spec.ts -g "kept project opened again|version the server says|switch to another section"`: 3 passed; `portfolio.spec.ts -g "keeps a coupon"`: passed. The full browser suites run in CI on the pull request.
- Seen in a browser on 2026-12-02 (screenshots of the test run): the CAD card's Send to FEA, and FEA's Geometry tab with "From CAD", the three sizes and "Edit in CAD" above the Material and Layup tabs.
- No evidence yet from an engineer using it.

## Consequences

- A coupon's sizes are changed in one place, CAD, from the page; FEA reads them, and the way back is one tap.
- The FEA assistant still changes a size, so the "one place" holds for the page and not yet for the chat; slice 6 moves that to CAD's tools.
- A customer who wants their own size goes to CAD for it, a page more than before.
- The plate keeps its size rows in FEA until its STEP file moves to CAD.

## How we will know it was wrong

- An engineer looks for the size in FEA and does not find how to change it (the site check's or a user's session shows them leaving FEA's Geometry tab with no change made and no visit to CAD).
- A part reaches FEA with a change still shown in CAD, or FEA shows a size CAD does not.
- Send to FEA held back for a part FEA would have analysed (a refusal the setup check would not make).
