# ADR-0233: A confirmed reading is set up by code, and one yes on its card approves the plan that solves it

- Status: Proposed
- Date: 2026-12-22
- Decided by: Founder, 2026-12-21 (a card that shows the reading before it solves, with what is unsure marked and never guessed) and 2026-12-22 ("pause them until rebuilt notify me when ready") | Drafted by: Claude Code
- Related: [ADR-0232](ADR-0232-a-stated-plate-problem-is-read-into-fields-that-code-checks-and-an-engineer-confirms-before-anything-is-solved.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), [ADR-0163](ADR-0163-a-first-draft-of-a-part-is-made-from-one-sentence-the-model-picks-a-template-and-writes-its-sizes-as-typed-shape-changes-the-cad-page-shows-them-and-apply-sends-the-part-and-the-rest-of-the-sentence-to-fea.md), [ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md), [ADR-0181](ADR-0181-a-stored-results-value-at-a-place-named-in-words-is-read-by-one-rule-in-the-fea-package-and-asked-of-the-api-by-the-run.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `api/src/anisotropy_api/reading_setup.py`, `components/workspace/reading-card.tsx`, `lib/reading.ts`
- Area: api, website, assistant

## Context

ADR-0232 reads a stated plate problem into fields that code checks. A reading serves nobody until it is shown, agreed and solved. The
start box sends such a statement to the drafter and then to the planner, which read the sentence again, each in its own way, so a
field an engineer had confirmed could still be read wrongly after the yes.

## Options considered

1. Show the reading, then send the statement to the drafter and planner as before. The card would promise what the later steps do not keep.
2. Show the reading, then ask a model to write the setup from the fields. A second model call that can be wrong after the engineer has checked.
3. Show the reading; on the yes, code turns the fields into the plate page's setup and a plan, and the plan is approved with the same yes.
4. As 3, with the plan shown for a second yes. Two approvals of one thing: the card already says everything the plan would.

## Decision

Option 3.

- **The card comes first.** At the start box, words that state a layered plate with its sizes are read (`POST /v1/workspace/readings`)
  and shown: the plate drawn with its supports, loads and 0° arrow, the plies from bottom to top, and one row a field with the words it
  was read from. What is assumed, in doubt or missing is marked on its row. Words about no plate go on as before.
- **What is open is settled on the card.** A pick is taken by code (`/choices`). Words typed on the card are added to the statement as the
  engineer's own and it is read again. The yes stays closed while something needed is open.
- **Code makes the setup** (`reading_setup.built`). The statement's x and y are the page's; angles counted from x are turned to the
  page's (ADR-0065); an edge's four answers become the directions it holds. A plate nothing holds in its plane has corners held just
  enough that it cannot drift, found by the rank of its six drifts, which adds no force in the plane.
- **What the page cannot take is said, never dropped**: the card lists it and the yes stays closed. What is asked and not answered
  there is listed as not answered, and the rest can go on.
- **One yes.** Confirming keeps the setup as a project and a plan of checks, run, quality checks and answers (`/confirm`), and approves
  it. No model is asked after the card.
- **An answer carries its place.** A question whose place and quantity were read holds them in its step (`read`), and the page reads the
  stored result there with no model (ADR-0181).
- **The way back stays**: "Open it without this" opens the statement as before.

## As built (2026-12-22)

The three routes, the setup, the card and the plate's picture are built for a flat rectangular plate with its size: pressure (even or a
half sine each way), pulls and shear along the edges, and supports on whole edges. A patch, a point load, a moment, a temperature
change and buckling are read and said to be outside it. A laminate with no edges goes to its own page as before.

## Why (evidence)

- `fea/tests/test_confirmed_reading.py`: two setups made from readings, solved by the plate solver. A sine pressure on simply supported
  edges gives the closed form's deflection within 0.5 % and its surface stress a third of the way along y within 1 %; a shear flow in
  pounds and inches gives the stress applied within 0.1 %.
- `api/tests/test_reading_setup.py`: each field to its row, support, load and place, and what stops a setup.
- `tests/browser/reading.spec.ts`: the card, a pick, words added, the yes, the run and the answer at its place, and a phone's width.
- One statement run from words to answers on a local copy with CalculiX (2026-12-22): 53 of 53 values agree with the reference solver
  and the mesh study passes. The model's reading was scripted there; the reader's own score is in ADR-0232.

## Consequences

- After the card, nothing between the words and the solve can misread them.
- A plate statement costs one longer call and one more look before it runs.
- The drafter and planner still serve every sentence that states no plate, and changes to a plate already open.

## How we will know it was wrong

Engineers press "Open it without this" more often than Confirm, or a confirmed card is solved as something other than what it showed.
