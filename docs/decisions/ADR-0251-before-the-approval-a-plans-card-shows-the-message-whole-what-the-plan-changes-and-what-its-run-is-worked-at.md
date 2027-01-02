# ADR-0251: Before the approval, a plan's card shows the message whole, what the plan changes and what its run is worked at

- Status: Proposed
- Date: 2027-01-02
- Decided by: Founder, 2027-01-02 (yes to the card's design, for the wing's page and the other pages after it). Which values stand open is the drafter's | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (a plan is approved before it runs), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (what the message states and the checks of it)
- Area: api, website
- Index: Before the approval, a plan's card shows the engineer's message whole, what the plan changes with the value before it, and the loads and conditions its run is worked at, with every other value of the run folded under its count; all of it is read from what the solver is sent, and nothing is said of which words were used; the wing's page first (proposed)

## Context

- A plan's card lists the steps read from the message. A run takes more than its steps: loads, a strength basis or a layup set earlier, the library's values. The card did not say so.
- A plan can also do more than was meant ("the upper skin near the root" becomes both skins along the whole span), or leave a condition out ("hot and wet") without saying so.
- Either can make an answer read safer than it is for the case the engineer had in mind.

## Options considered

1. **Ask the model which words it used.** It reads any wording. It costs a call, differs from one time to the next, and can leave out the very thing it misread. Rejected.
2. **Lists made by code that match the message's words to the run's values**: what the message says and the run does not use, or the message with its used words marked. Built twice and tried on three sets of requests the builder had not seen: 4, 2 and 6 cards of 20 were right. A wording nobody thought of gives a false match, and a false match is worse than none. Rejected.
3. **Show the message beside what the run is really sent, and claim nothing about words.** Nothing on the card can be false unless the run's own values are. The engineer compares. Chosen.

## Decision

- Before the approval the card shows, in this order: the message, whole and unmarked; **This plan changes**, each value the plan moves with the value before it; what the plan itself says it cannot set, as before; **The run is worked at**, its loads, factors, criterion, and the ply with the state it was tested in; **Everything else this run uses**, closed, with its count; and "Check these against your message before you approve."
- All of it is read from the records the solver is given, field by field. A field nobody wrote words for is printed under its own name and never left out.
- A changed layup is given for the whole part with its plies counted and its stretch along the span, so a change that is wider, or larger, than was meant can be seen.
- The loads and conditions stand open, because a message may state one that no step takes and the plan may not say so.
- The card is made once, with the plan, and kept with it (`agent_plans.run_card`, migration 0048). No model is asked, and no plan is changed, asked or refused because of it, so no result moves.
- The pages come one at a time: the wing first, then the repair, the first draft, the coupon and the plate, and the part.

## As built (2027-01-02, the wing's page)

- `run_card` holds what every page shares. `wing_run_card` writes the fields of the engine's `Wing` and `FlightEnvelope` in words, from `wing_from_dict`, which both the hand calculation and the finite element check read.
- The page draws it in `PlanFrame`, so another page has only to send its card. A card with a row the page cannot read is not shown at all.
- A plan that runs nothing shows only what it changes. A wing that no run takes shows the engine's reason.

## Why (evidence)

- `api/tests/wing_card_reader.py` reads each number on the card back with units of its own and compares it with the records a run is given. `test_wing_run_card.py` does so for 40 written plans and 648 pairs of a wing and a change, on three wings in SI and US units; `test_planner_kinds.py` does so for two approvals, against what the check's job and the hand calculation were really given. The reader fails on seven kinds of wrong card made on purpose.
- Every field of the records, changed in turn, changes the card. What does not is the wing's title, the source of a printed strength and the name given to a core typed in values.
- No evidence yet that an engineer sees a difference on the card, nor from plans the live model wrote: the plans above were written by hand or by the test.

## Consequences

- Nothing points at a condition the plan leaves out without saying so. The engineer has to compare the message with the card.
- A new field of a solver's input shows at once under its own name, and a test asks for its words.
