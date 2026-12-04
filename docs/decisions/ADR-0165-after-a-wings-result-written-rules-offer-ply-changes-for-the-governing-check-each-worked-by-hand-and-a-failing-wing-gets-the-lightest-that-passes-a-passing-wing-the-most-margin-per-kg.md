# ADR-0165: After a wing's result, written rules offer ply changes for the check that governs, each is worked by hand on a copy, and a failing wing gets the lightest change that passes, a passing wing the most margin per kilogram

- Status: Accepted (founder, 2026-12-04; 2026-12-01: the founder chose "Pass first, then per kg" for how the one change is picked; the rules, the stretches, the 1 % threshold and every wording are the drafter's); a repair's suggestion, a thicker bondline allowed up to 0.25 mm by the founder, amendment 1
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01 ("yess" to the plan "CAD first, AI inside", whose flow ends with "answers with lowest margin + one suggestion"); how a wing's one change is picked: founder, 2026-12-01 11:12 PM PT ("Pass first, then per kg", chosen on a decision card among "Largest margin rise (as the coupon)", "Most margin per kg added" and "Pass first, then per kg"); accepted with amendment 1: founder, 2026-12-04 ("Accept all six", on a decision card that named ADR-0155 amendment 1, ADR-0156, ADR-0157, ADR-0163, ADR-0165 and ADR-0063 amendment 5) | Drafted by: Claude Code
- Related: [ADR-0152](ADR-0152-after-a-result-written-rules-offer-a-few-changes-each-is-previewed-on-a-copy-and-the-one-that-raises-r-the-most-is-offered-for-the-engineer-to-apply.md) (the coupon's and the plate's suggestion), [ADR-0115](ADR-0115-a-wing-is-one-description-worked-first-as-a-beam-by-the-engine-over-every-flight-case-at-once-and-the-finite-element-model-of-the-same-description-is-its-check.md) (the wing's hand calculation), [ADR-0125](ADR-0125-a-spar-cap-is-a-strip-of-each-skin-over-each-web-with-its-own-layup-any-layup-may-change-in-zones-along-the-span-and-the-hand-calculation-works-a-section-per-stretch.md) (zones and ply drops), [ADR-0128](ADR-0128-a-wings-chat-reads-a-change-of-plies-into-the-engines-form-and-previews-it-on-a-copy-answers-from-the-wings-report-and-the-reference-pages-and-the-wing-changes-only-on-the-engineers-apply.md) (a change of plies previewed), [ADR-0001](ADR-0001-deterministic-engine.md); `engine/src/anisotropy_engine/wing/suggestion.py`, `api/src/anisotropy_api/main.py` (`POST /v1/wings/suggestion`)
- Area: engine, api, assistant

## Context

- Slice 7 of the plan (ADR-0152) offers one change after a coupon's or a plate's result. A wing's result says its lowest margin at ultimate load, the check, the case and where (ADR-0115, ADR-0161), and nothing about what to change.
- A wing is worked by hand in 0.1 to 0.2 s (`analyze_wing`), so every change can be worked as the page works the wing itself. A change of plies is already typed and previewed (`PlyChange`, `preview_change`, ADR-0128), over a stretch of the half span written as zones (ADR-0125).
- Adding plies always raises a wing's margins and always adds mass. Measured on the example wing (skin plies govern, +0.059, case 6): two 0° plies on the skin from the root to 25, 50, 75 % or along the whole span all give +0.483, for 0.103, 0.207, 0.310 and 0.413 kg. "The largest rise" alone cannot tell them apart, and the coupon's rule (ADR-0152) would leave the choice to the order of the list.

## Options considered

How the one change is picked:

1. **Largest margin rise, as the coupon.** The lighter breaks a tie. On the example with spar caps (+0.891) it picks two skin plies from the root to 25 % (+1.155, 0.078 kg) over two cap plies there (+1.111, 0.051 kg). Simple and the same rule everywhere, but blind to mass, which is what a wing designer trades margin against.
2. **Most margin per kilogram added.** Light, local changes win: the caps above (4.29 per kg, against 3.38 for the skin). It may offer a change that leaves a failing wing failing when a heavier one would pass.
3. **Pass first, then per kilogram (chosen).** A wing that fails gets the lightest change that brings every margin to zero or more; when none tried does, the one that raises the lowest margin most, said as the closest. A wing that passes gets the most margin per kilogram added.

Smaller choices the drafter made: the measure is the lowest margin at ultimate load over every case run (`wing_summary`'s governing check), and "passes" is the report's (every margin at ultimate and proof load zero or more); a change counts when it raises the lowest strength ratio (1 + the margin) by more than 1 %, as ADR-0152; plies go in pairs (`count` 2: one each side of the middle, or one on each face of a sandwich), ±45° as two pairs; each change runs from the root to 25, 50, 75 % or the whole half span, past the governing station; a change that breaks a design rule the part met before (ADR-0123, ADR-0125: share of each direction, plies in a row, ply drops) is refused in that rule's words; the rules never take plies away, change a material, the shape (ribs, spars) or the envelope.

## Decision

Option 3, chosen by the founder on 2026-12-01. `suggest(data)` in `engine/src/anisotropy_engine/wing/suggestion.py` works the wing as it is, reads the check that governs with its case, member, station, ply and mode (`lowest_margin`), and asks the written rules (`offers`):

| Governing check | Mode | Plies offered |
| --- | --- | --- |
| Skin plies | longitudinal tension or compression | 0° on the skin; 0° on the spar caps where the wing has them |
| Skin plies | in-plane shear | ±45° on the skin |
| Skin plies | transverse | 0° and ±45° on the skin |
| Spar plies | in-plane shear | ±45° on the webs |
| Spar plies | longitudinal | 0° on the webs; 0° on the spar caps where the wing has them |
| Spar plies | transverse | ±45° and 0° on the webs |
| Skin buckling | compression | 0° and ±45° on the skin |
| Web buckling | shear | ±45° on the webs |

Each offer is made at each stretch from the root that reaches past the governing station, on a copy (`change_wing`), and worked by hand. The founder's rule picks one, or none with the reason: no case ran; no rule covers the check; no change rises past 1 %. `POST /v1/wings/suggestion` takes the wing as `/v1/wings/analyze` does and answers the state, the basis (`passes`, `closest`, `per_mass`), the lowest margin, the summary before, the change (its title, its reason, the typed changes, their sentences, the wing file they give, the summary after, the margin and mass added, the margin per unit of mass and the part's design rules) and what else was tried, with each refusal's reason. It is recorded with its actor: the state, the basis, the title, the margins, the mass added, the count tried and the seconds, never the wing.

Not decided here: the MCP server's tool. A repair's suggestion is amendment 1; the pages' cards are under As built.

## As built (2026-12-02)

- **Engine and API** as decided, for the wing and (amendment 1) the repair. A change's title is its heading, 60 characters at most as every chat heading (`tests/assistant-questions/harness.ts`): "Add 2 0° plies to the spar caps from the root to 25 % span", a ±45° pair on each face "Add 4 ±45° plies to …"; the engine's own sentence of the change, with the stack it gives, is the preview's first line.
- **The chats.** The wing's (`components/workspace/wing-chat.tsx`) and the repair's (`components/workspace/repair-chat.tsx`) ask the API when the engineer asks for a change in words, and unasked after a plan they approved has run (ADR-0144), as the coupon's chat does after a result (ADR-0152). The words are `asksChangeToTry` in `lib/wing-suggestion.ts`: the coupon's, with the wing, the repair or the patch read as "it" ("how do I make the wing pass"), and the wing's and the repair's own ("where should I add plies?", "what's the best change", "how do I raise the first limit", "MoS"). A message that names a whole change ("add 2 0° plies to the spar caps from the root to 25% span") stays a change (ADR-0128, ADR-0136); "where should I add plies?" names none, and is a change to try.
- **The card** (`lib/wing-suggestion.ts`, `lib/repair-suggestion.ts`): the change as the heading; one bold line, the lowest margin before and after with the mass added on one side, or the first limit by hand before and after with the load; the basis of the pick in one line; the reason in one sentence; then the chat's own preview of the change, with its table and Apply (ADR-0136), so nothing changes until the engineer applies it; under Details each other change tried with its margin and mass or its limit, or why it was not offered, and what confirms it: the finite element check for a wing, the solved slice or the bond followed for a repair. No change to suggest says why.
- **Questions**: `tests/assistant-questions/change-to-try.json`, 15 questions on the wing with spar caps and on the flush and on-top repairs, two of which are changes and values the suggestion must leave alone. The page reads them itself; none goes to a model.
- **Browser**: `tests/browser/wing.spec.ts` and `tests/browser/repair.spec.ts`, "one change to try is asked in words": the card from the API's answer, the wing or repair sent as it stands, nothing changed before Apply, and Apply working the wing or repair the engine gave.
- **After ADR-0164** (IM7/8552 on NCAMP's normalized means, merged the same day) the numbers moved a little and the picks on the examples did not: the example wing +0.0612 to +0.4852 for 0.103 kg; with the page's spar caps (a cap zone to 40 %) +0.894 to +1.114 for 0.0513 kg, against the skin's +1.115 for 0.0781 kg (4.29 against 2.82 per kg); the flush repair 237.1 to 290.3 N/mm by hand, and the bond followed first softens at 182.8 and 226.4 N/mm and lets go at 1330 and 1342 N/mm. The tests' failing wing with one 0° ply a face is now [0/45/−45]s (−0.3791 to +0.0611, the lightest that passes): [45/−45/0]s now governs in in-plane shear, where only ±45° plies are offered, and the closest is −0.3197.

## Why (evidence)

- Picks on the wings of `engine/tests/test_wing_suggestion.py` (10 passed, 2026-12-02, with every title 60 characters at most; `cd engine && uv run pytest -q tests/test_wing_suggestion.py`):
  - The example (passes, skin plies in longitudinal compression at the root, +0.05896): two 0° skin plies from the root to 25 %, +0.4830 for 0.103 kg (per kg 4.10); the longer stretches give the same margin for more mass.
  - The example with spar caps (+0.8914): two 0° cap plies from the root to 25 %, +1.1114 for 0.051 kg (4.29 per kg); the skin's +1.155 for 0.078 kg (3.38 per kg) is the larger rise and is not picked.
  - The example with one 0° ply a face (fails, −0.3729): two 0° skin plies from the root to 25 % make it pass (+0.0734) and are the lightest that do.
  - The example with webs of 0° plies alone (fails, web buckling −0.9044): no change tried makes it pass; ±45° pairs along the whole span come closest (−0.0592). The shorter stretches are refused: four plies would end at one place, against the rule of at most two (ADR-0123).
- The mass of a change checked outside it: two plies a skin over the box's two skin widths (0.3606 m), the stretch and the library's ply thickness (0.18288 mm) and density (1580 kg/m³) give the skins' added mass to a relative 10⁻⁵; the webs grow shorter by the plies' thickness and the wing gains a little less (0.4134 against 0.4168 kg along the whole span).
- A rough check of the rise: the face's 0° plies go from two to three, and the face's axial stiffness by laminate theory from about 2.2 to 3.2 times a 0° ply's (±45° plies carry about a tenth), so the root's fibre stress falls by about 1.45; the strength ratio rises by 1.40 (1.4830 / 1.05896). The webs share the bending, so the two are close but not equal.
- The API passes on the engine's answer (`api/tests/test_wings_api.py`, 3 tests, 2026-12-02): the same pick, the wing sent unchanged, a wing the engine refuses in its words, and the record without the wing.
- Seconds in a 4-core cloud container: 0.8 s for the example (four changes), 2.1 s with spar caps (eight). Hosted: not measured (UNVERIFIED).

## Consequences

- Every number on a suggestion is the hand calculation's, at the file's own stations; the finite element check (ADR-0119) of the changed wing is the engineer's next run, and the card says so.
- The rules only add plies. A wing with large margins is offered more margin per kilogram, never a lighter wing; taking plies away is a later rule.
- Two ±45° pairs over part of the span break the rule of at most two plies ending at one place, so they are offered along the whole span only.
- A new check, mode or part (ribs, a material) is a new row of `offers`, with a test.

## How we will know it was wrong

- The finite element check of a wing changed by a suggestion moves its lowest margin the other way from the hand calculation, or by more than the hand calculation's rise.
- Engineers ask for lighter wings more than for stronger ones: the rules need to take plies away where the margin is large.
- The suggestion takes more than 3 s on the hosted site: fewer stretches, or the stretches worked only when asked.

## Amendment 1, 2026-12-02 (a repair's suggestion; the founder allowed a thicker bondline up to 0.25 mm)

**Context.** A stepped patch repair's result names its first limit (ADR-0161): by hand, the load per unit width at which the adhesive reaches its elastic limit at a step's end (ADR-0130). On the example flush repair (12.5 mm steps, a 0.1 mm bondline, 100 N/mm) that limit hardly moves with the steps: 3 mm steps give 228.1 N/mm, 5 mm 236.1, 7.5 mm 238.1, 12.5 mm 238.5, 18.75 mm 238.6; a fifth step and a longer cover change nothing; a 0.15 mm bondline gives 292.1. The bond followed until it lets go (ADR-0140, `python -m anisotropy_fea.repair_bond`, about 35 s each in a 4-core container) ranks them alike: onset 184.0 and let-go 1339.8 N/mm as it is, 183.7 and 1341.7 with 18.75 mm steps, 184.0 and 1339.8 with five steps, 228.0 and 1349.6 with a 0.15 mm bondline. So a suggestion that leaves the bondline out has nothing to offer the example, and one that weighs it alone always offers it.

**Options.** Asked of the founder on a card, 2026-12-01 11:22 PM PT, "For the repair, may the suggestion offer a thicker bondline?": (1) yes, up to 0.25 mm, with longer steps or overlap offered when they help; (2) no, steps and overlap only, so the example is offered nothing and told its steps are long enough; (3) the wing only, until the run with the plies damaging (about 5 minutes) can be the measure.

**Decision.** Option 1, the founder's ("Yes, up to 0.25 mm"). `suggest(data)` in `engine/src/anisotropy_engine/repair/suggestion.py` works the repair by hand and offers, in the file's units: each step half as long again; one more step where the patch takes the angles of the plies removed (a patch whose plies are listed would need a new step's angles, which no rule guesses, ADR-0003); the patch's or the cover's overlap half as long again; the bondline half as thick again, never past 0.25 mm. Each is worked on a copy (`preview_change`, ADR-0136); one the engine refuses (a bondline as thick as one step's plies, a repair wider than its panel) is said in its words. The pick follows the wing's, pass first, with the repair's width across in place of mass (the drafter's): a repair past its first limit at its load gets the change that carries the load with the smallest repair, or, when none does, the one that raises the limit most, said as the closest; an elastic repair gets the largest rise, the smaller repair breaking a tie. A change counts when it raises the first limit by more than 1 %. `POST /v1/repairs/suggestion` takes the repair as `/v1/repairs/analyze` does and is recorded by its state, basis, title and the limit before and after, never the repair.

**Evidence.** `cd engine && uv run pytest -q tests/test_repair_suggestion.py`, 10 passed, 2026-12-02: the example flush repair is offered a 0.15 mm bondline (238.54 to 292.08 N/mm), the other three changes each move the limit by less than 1 %; under 260 N/mm the same change carries the load at the same width; under 400 N/mm none does and it is the closest; 4 mm steps are offered 6 mm (a rise past 1 %), the bondline still rises more; a 0.18 mm bondline half as thick again is refused, being thicker than one step's plies (0.1829 mm). `api/tests/test_repairs_api.py`, 2 tests: the API's pick is the engine's and the record holds no repair. The hand calculation works a repair in about 10 ms, so every change is worked in well under 0.1 s. That a thicker bondline makes a stronger repair in service (voids, a second film) is not checked here: the cap is the founder's.
