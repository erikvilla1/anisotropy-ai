# ADR-0161: A wing's and a repair's project card carries a one-sentence verdict under its stages, and the repair's names the first limit of the most complete run made

- Status: Proposed; drafted as ADR-0156 and renumbered 0161 on 2026-12-02, when another record took 0156 on main first
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: "keep the math out of the workspace", with the numbers on the bottom project card and the AI answering the rest. On the mockup, "that looks cleaner" and "the math should be right". To leading the repair card with the bond model's 184 N/mm, "ok sounds good, continue". The plan is the Claude Doc "Results through the assistant: build plan for the wing and the patch repair"; this record is its slice 2. The wording, the order of the repair's runs and the tones are the drafter's | Drafted by: Claude Code
- Related: [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (the card), [ADR-0118](ADR-0118-the-wing-workspace-works-the-engines-hand-calculation-through-the-api-on-every-settled-change-draws-what-the-engine-returns-and-keeps-the-wing-as-its-wing-file.md) (the wing page), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md) (the repair page), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md) (the solved slice), [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md) (the bond followed), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md) (the repair carried), [ADR-0153](ADR-0153-a-wings-ply-check-keeps-the-governing-plys-stresses-at-limit-load-and-the-page-gets-each-walls-lowest-ply-margin-along-the-span-with-its-case.md) (slice 1), `lib/wing.ts`, `lib/repair.ts`, `components/workspace/card-verdict.tsx`, `components/workspace/wing-stage.tsx`, `components/workspace/repair-stage.tsx`
- Area: website

## Context

- In layout D (ADR-0134) the card under the model has three columns:
  - the project, with its name, kind and stages;
  - the View menu and legend;
  - the short answer.
- On the wing, the short answer was a heading ("Passes the 34 cases run") and one long sentence. That sentence gave the margin, its basis, the check, the part, the station, the ply, the mode, the point and the case.
- On the repair, the short answer led with the hand calculation's largest bondline shear. It did so even after the slice was solved or the bond followed, which find a lower first limit (for the example, 184 N/mm when the bond is followed, against 238.5 by hand).
- The approved mockup puts one sentence under the stages:
  - "Holds. Lowest margin +0.059, upper skin at the root."
  - "Elastic at 100 N/mm. The bond starts to soften first, at 184 N/mm."
  The rest is with the assistant and under Details.

## Options considered

1. **One sentence under the stages from a pure function of the engine's reports, the full answer under Details (chosen).** The repair's sentence takes the first limit of the most complete run made for the repair as it is now. That is the repair carried with its plies damaging, else the bond followed, else the solved slice, else the hand calculation. Each is named for its model ("on the linear slice", "By hand").
2. Keep the answer column's heading and shorten it. Rejected: the card keeps two places that say the result, and the mockup Erik approved has one.
3. The repair always leads with the lowest load of every run ever made. Rejected: a run made for the repair as it was is not this repair's answer. And the linear slice's adhesive limit is not comparable with the bond model's onset: the bond model replaces it.
4. Let the assistant write the card's sentence. Rejected: the card is read before anything is asked, and ADR-0001 keeps the numbers the engine's. A function can be tested sentence by sentence.

## Decision

- **The verdict sentence.** `wingVerdict` (`lib/wing.ts`) and `repairVerdict` (`lib/repair.ts`) return the card's sentence: a lead, the words, one number and a tone (holds, past or none). `CardVerdictLine` draws it under the stages, with a dot for the tone and the number in bold. While a change is being worked, it adds "Updating for your last change."
- **The wing's sentence.** It says "Holds." when the report passes, or "Holds in the N cases run." when cases wait for inputs, since those are not judged. Otherwise it says "Fails.". Then it gives the lowest margin at ultimate load, the part, and "at the root" or how far from the root. When every ultimate margin holds but the wing fails, it names the lowest margin of all, a proof margin, as such.
- **The repair's sentence.** It says "Elastic at {load}." when the stated load is below the first limit, else "Past its first limit at {load}." Then it names the first limit:
  - the repair carried with its plies damaging: its first softening (the bond, or a crack or break in a named ply);
  - the bond followed: its onset, unless a ply of the solved slice reaches its strength first, since the bond's run leaves the plies' damage out;
  - the solved slice: its first limit (the adhesive in shear or peel, or a ply), "on the linear slice";
  - the hand calculation: the adhesive's elastic limit, "By hand", and the lead says only the adhesive is elastic.
  A run made for the repair as it was is left out. A repair with no load, or an adhesive with no strength, says so.
- **The answer column.** It keeps only what acts or reports on a run: problem alerts, the finite element check's headline, the solved slice, the bond and the carried repair, their buttons, and Details. The hand calculation's answer in full (wing: the verdict heading and its long sentence; repair: the largest bondline shear) opens at the top of Details.

## As built (2026-12-02)

- `lib/wing.ts`: `CardVerdict`, `wingVerdict`. `lib/repair.ts`: `repairVerdict`. `components/workspace/card-verdict.tsx`: `CardVerdictLine`. `app/workspace/canvas.css`: `.cv-card-verdict`.
- `components/workspace/wing-stage.tsx`: the verdict in the card's project slot. The answer column is `wing-card-answer`, and the full answer (`wing-answer`) is in Details.
- `components/workspace/repair-stage.tsx`: the verdict from the fresh runs. The hand answer (`repair-answer-full`, `repair-headline`, `repair-detail`) is in Details.
- Tests: `tests/wing.test.ts`, `tests/repair.test.ts`. The browser specs `tests/browser/wing.spec.ts`, `repair.spec.ts` and `plan-kinds.spec.ts` read the card's sentence at each run.

## Why (evidence)

- `tests/wing.test.ts` ("the project card's verdict") checks the example's sentence against the report's governing margin, a failing wing, a proof-margin failure, cases waiting and no case.
- `tests/repair.test.ts` ("the project card's verdict") checks the example's sentence for each run on the fixtures written by `scripts/repair-choices.py`:
  - by hand, 238.5 N/mm;
  - the slice, 260.8 N/mm, adhesive;
  - the bond, 184 N/mm;
  - the carried repair, 184.4 N/mm;
  - a ply of the slice before the bond, a load past the limit, and no load.
- The browser specs read the same sentences on the page after each run, and the hand calculation's sentence again once a solve goes stale.

## Consequences

- The card says the result in one line that changes as more complete runs are made. The long sentence and the hand calculation's numbers are one tap away under Details.
- A test that looked for the answer column's heading to know the answer had come now looks for the card's sentence.
- The repair's lead now depends on which runs are fresh. A stale run silently gives way to the next one down, and its own line in the answer column says it is stale.

## How we will know it was wrong

- An engineer reads the card's limit as the repair's strength, or the wing's "Holds" as covering cases that did not run.
- The sentence names a limit that a fresher, more complete run on the page contradicts.
