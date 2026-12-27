# ADR-0251: Before the approval, every plan's card says what its run also uses and what the message says that the run does not use

- Status: Proposed; the second list names numbers and named choices only since amendment 1
- Date: 2026-12-27
- Decided by: Founder, 2026-12-27 ("Go", on the brief that puts both lists on every plan's card, the part page first). The rules by which a value is listed, the two wordings named under "As built" and what is left out are the drafter's | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (a plan is approved before it runs), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (a part's plan), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (what the sentence states and the checks of it), [ADR-0237](ADR-0237-a-damaged-part-is-solved-undamaged-damaged-and-with-a-round-stepped-patch-in-the-part-itself-and-each-state-says-where-damage-starts-and-the-load-its-fibres-or-its-walls-stop-carrying.md) (a damaged part), `api/src/anisotropy_api/run_lists.py`, `api/src/anisotropy_api/part_run_lists.py`, `components/studio/plan-card.tsx`
- Area: api, assistant, website
- Index: Before the approval, every plan's card says what its run also uses (kept from before, an example's, a stand-in; the library's values and the standard settings folded) and what the message says that the run does not use, both worked out by code; the part, the wing, the repair, the first draft, the coupon and the plate pages first (proposed; numbers and named choices only, and the line on what a list can miss, amendment 1)

## Context

- A plan's card lists the steps read from the message. A run takes more than its steps: a load, a support or a layup set earlier, the library's values, a standard criterion and mesh. The card did not say so, and an engineer who approved it could take an answer to be for the message alone.
- A message can also say what no step takes ("wet", "a safety factor of 1.5"). A step that quotes the whole sentence hid it, because the checks of a plan (ADR-0139) count words inside a step's quote as read.
- Both are silent assumptions that can change an answer, and either can make it read safer than it is.

## Options considered

1. **Ask the model to list both.** It reads any wording. It costs a call, differs from one time to the next, and can leave out the very thing it misread. Rejected.
2. **Refuse or ask back wherever a value was not stated or a word was not used.** Nothing is hidden, but the usual way of working, one change after another on the same part, would stop at every message. Rejected; the checks that already stop a plan stay as they are.
3. **Show everything the run is sent.** Nothing is hidden and nothing is read. Rejected.
4. **Two short lists made by code from the message, the plan's steps and what the run is sent, shown on the card and refusing nothing.** Chosen.

## Decision

- Every proposed plan's card carries up to two lists, before the approval. An empty list is not shown.
- **The run also uses**: each value the run takes that the message did not say, in one line with how it got there: kept from before, an example's, a stand-in for something stated that the plan did not take, or a place the message only points at ("this edge"), with what the plan took it as. The library's values and the standard settings are folded under one line that opens, with their count.
- **You said, and the run does not use**: what the message says that the run does not receive, in the engineer's own words.
- Code makes both, from what the run is really sent. No model is asked. Nothing in a plan is changed, asked or refused because of them, so no result moves.
- A number counts as used only where the run receives it, in its own quantity and beside the run's own words. A quote is never proof that a value was used. There is no list of engineering words.
- What the card says elsewhere is not repeated: a step's own line, and what the plan already lists as not read.
- The lists are kept with the plan, so a plan opened again says what it said when it was approved.
- The pages come one at a time: the part page first, then the wing, the repair, the first draft, the coupon and the plate, bonded and bolted joints, the laminate and the flush scarf.

## As built (2026-12-27)

The part page, end to end.

- `run_lists.not_used` makes the second list for every page; `part_run_lists.also_uses` makes the first for a part, from the setup the approval would make. `part_planner.with_run_lists` puts both on a proposed plan.
- What is picked on the model is not sent to the planner, so "this wall" is the plan's own reading; the card says which wall it was taken as (`run_lists.pointed_at`).
- They are kept in the column `agent_plans.run_lists` (migration 0045) and answered as `also_uses` and `not_used`, each left out when empty.
- The card is the one every page uses (`PlanFrame`), so another page has only to fill the lists. A kind of value the page does not know is shown among the kept ones and never dropped.
- A plan with no run in it is headed "You said, and the plan does not use". The folded line reads "And the library's values and standard settings", or "The run also uses the library's values" where nothing stands above it.

Known limits:

- A word with no number, inside the quote of a step that changes the setup, is taken as read by that step ("pull it with 2 kN in the wet"). It is judged all the same where it stands before a noun beside the number the step takes ("a cyclic 2 kN load", "a wet 30 mm strip") or says how a thing is done ("cyclically").
- What the software chose on a step's own line stays on that line and is not repeated in a list.
- A support or a load kept on more than four separate edges is given by their count and their walls, not one by one.
- In a request worked as stages, each card speaks of its own stage's words, so a load an earlier stage set reads "kept from before".

### The wing page (2026-12-27)

- `wing_run_lists` makes both lists for a wing's plan (`planner_kinds.with_wing_lists`). The run is sent the whole wing, so the card gives it in one line for each part of its description: shape, layups, flight loads, gusts, aileron, aerodynamics, factors and criterion, ply material.
- A line whose values are all still the example wing's says so, and any other says "kept from before". `example_wing.EXAMPLE` is the engine's example file, and a test holds it to that file.
- A change of plies takes six things only: a part, an angle, a count, two places and a placement. So the words of its quote are not taken as read, which removes the first known limit above for this page. "Near the root" beside a change along the whole span is said by its stand-in line, the whole span (since amendment 1 it is not listed as well, having no number).
- A value the wing already has is not listed when the message repeats it ("a safety factor of 1.5").
- A wing's description is long, so on this page what the message says that the run does not use stands first, above it (the drafter's choice; the part's card keeps its order).
- Known limit: a wing where only some values of one line differ from the example's says "kept from before" for the whole line.

### The repair page (2026-12-27)

- `repair_run_lists` makes both lists for a repair's plan (`planner_kinds.with_repair_lists`). Every value of the description that the message did not give is listed, one line for each of its tables, and only where a run of this plan reads it: the hand calculation reads no panel, and only the runs past the elastic limit read fracture energies.
- A new shear modulus or a new material starts its table afresh (ADR-0136 amendment 2), so the old one's strengths are not used. The card says so first, with the old values: with no shear strength, no load is given for the adhesive's elastic limit.
- A value a step only restates as the repair held it, and the message never writes, is still listed as the repair's own.
- A repair begun from nothing has nothing "from before", so what its message leaves out is listed as not said.
- What the message says that the run does not use stands first, as on the wing page.
- Known limit: a line where only some values differ from the example's says "kept from before" for the whole line.

### The first draft (2026-12-27)

- `draft_run_lists` makes both lists for a first draft (`draft.with_draft_lists`). A draft runs nothing, so its card says "The draft also has" and "You said, and the draft does not use".
- The first list gives every size of the wing or the repair that the message left to the example, such as damage of 25 mm, a step length, the panel and the cover plies. What is not shape (laminate, adhesive, load, flight loads) stands in one line as "the example's until set in FEA": FEA's own card lists it in full before a run. A coupon and a plate start blank, so they have no such list.
- FEA is given only the words of the message that are its own. So the second list is the last place a word that is in no size and in none of those words can be seen ("wet", "tapered", "both sides of the panel"). A size takes its number and nothing said around it, so here a word is not taken as read for standing beside a number or in a quote.
- What the message says that the draft does not use stands first, as on the wing and the repair page.
- Known limit: a word FEA is given is not listed here, whether or not FEA can use it. FEA's own card says that.

### The coupon and plate page (2026-12-27)

- `coupon_run_lists` makes both lists for a coupon's and a plate's plan (`planner.with_setup_lists`). The first is read from the rows the run is sent (`planner.run_values`, ADR-0144 amendment 43) as the plan's changes leave them: test and sizes, layup, ply thickness, material, load, and each hold and load of a plate. A row the setup holds and the run is not sent is never named as the run's.
- A row takes one value, so on this page a word in a step's quote is no proof that the step took it. It counts only where the step's line, what the step does or the setup holds it.
- A size inside a worked-out force sets the force and not the coupon: a strip said to be 20 mm wide on a coupon 25 mm wide is shown.
- A blank row the software fills and that can change the answer stands open and not folded: no load given, or an own ply without all five strengths, for which no failure is judged.
- A setup whose test is not on offer (four-point bending) is sent as an unnotched tension coupon. The card says so as a stand-in, with the sizes the run leaves out.
- A layup, a material or a total thickness the message repeats and the run has is not listed, however it is written.
- The message's words stand first on the card, as on the wing's and the repair's: what the run keeps is a whole description of the coupon and would push them down.
- What the run chooses for a blank row is worked out in the server (`coupon_chosen`), each with its number: ASTM D3039's sizes, the grip and gauge lengths, the travel with no load given, the overhang, the element size, G13 and G23, and the criteria that judge it. The run's own choice is made in the fea package, whose packages are not the server's; `test_run_lists_coupon.py` holds every number to it.
- A row that holds what the blank form starts with is said to be the form's starting value, never "as the setup has it".
- A pull and a push on a plate's edge never answer for each other: the direction and the edge say which it is.
- Known limits: a number that says how often to run ("50 times") is listed, since no run takes it. The element size of a plate is larger where nonlinear geometry is switched on, which the plan does not know; the line says so.

## Why (evidence)

- `api/tests/test_run_lists_coupon.py` holds both lists on coupons' and plates' plans, and `tests/browser/workspace.spec.ts` the coupon's card.

- `api/tests/test_run_lists_draft.py` holds both lists on drafts, and `tests/browser/draft.spec.ts` the card.

- `api/tests/test_run_lists_repair.py` holds both lists on repairs' plans, and `tests/browser/plan-kinds.spec.ts` the repair's card.

- `api/tests/test_run_lists_wing.py` holds both lists on wings' plans, and `tests/browser/plan-kinds.spec.ts` the wing's card.
- `api/tests/test_run_lists.py` and `api/tests/test_run_lists_also.py` hold both lists on parts' plans. `api/tests/test_part_plans_api.py` approves the same plan with and without the lists and compares what is sent: it is the same. `tests/browser/part.spec.ts` holds the card.
- The rule was made while looking at these cases. A test on requests no builder has seen is not done yet: no evidence yet that the lists are right on a new wording.

## Consequences

- An engineer sees an old load, a missing condition or a stand-in value before the solve and not after it.
- The card is longer. The two kinds that are nearly always there are folded for that reason.
- A new setting a part's setup can hold shows by its key until it is given words, so it is never silent. A new tool's words belong in `part_run_lists.MEANS`, or its request may be listed as not used.
- The lists are no check. A plan that is wrong can still be approved.

## How we will know it was wrong

- A run uses a value, or leaves a stated one out, and its card does not say so.
- A card lists something that is false, or engineers stop reading the lists because most lines on them do not matter.

## Amendment 1, 2026-12-27 (the list of what is not used names numbers and named choices only, every value the software sets has its number, and every card says what the list can miss; not yet confirmed by the founder)

**Context.** On requests no builder had seen, the second list named words the run does take, or words that mean nothing for it. The rule read every word of the message, and no list of words said which of them matter. Some lines of the first list named a value and not its number ("the library's stiffness").

**Options.** Add words to leave out, one fault at a time: each new message brings new ones. Rejected. List nothing but numbers: a "wet" or a "Tsai-Wu" left out would then be silent. Rejected. List numbers and a short set of named choices: chosen.

**Decision.**

- The second list names a value with a number, or a named choice of these kinds: material, layup, load kind, end condition, test condition, failure criterion, kind of analysis (`run_lists.CHOICES`). It names one only when the run holds nothing equal to it, after units are converted. Every other word is left out.
- The run holds what its steps, its own values and the first list say. A quote still proves nothing.
- A temperature keeps its sign. A factor and an element size are held only by a line of the run that speaks of one, because an equal number for something else is common.
- A layup in brackets is held only by the same layup, never by a longer one that holds its angles ("[0/90]" where the run has [0/90]s). "In compression" is a load, except after a strength, a stress or a failure; "the shear in the lower ply" asks for a result.
- Every value the software sets is written with its number: a library material's constants and strengths with the dataset they come from (`library_lines`), the estimated shear stiffnesses, the element size by the solver's own rule. Where the size is settled only as the run starts, the line says so.
- Every plan's card says, under its lists and also where it has none, that a condition written without a number may not be shown, and that a number equal to another one the plan uses may not be either. A list that can be incomplete must not look complete.

**What it gives up.** A stated condition that is no number and none of the named kinds ("after long storage", "interlaminar stress") is not listed. The fixed line is there for that.

**Evidence.** `api/tests/test_run_lists.py`, `api/tests/test_run_lists_also.py` and `api/tests/test_run_lists_coupon.py`; the element size is held to the solver's own rule there. No evidence yet on requests no builder has seen.
