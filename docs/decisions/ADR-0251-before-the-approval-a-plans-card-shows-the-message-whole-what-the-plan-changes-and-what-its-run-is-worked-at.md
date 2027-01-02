# ADR-0251: Before the approval, a plan's card shows the message whole, what the plan changes and what its run is worked at

- Status: Proposed
- Date: 2027-01-02
- Decided by: Founder, 2027-01-02 (yes to the card's design, for the wing's page and the other pages after it). Which values stand open is the drafter's | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (a plan is approved before it runs), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (what the message states and the checks of it)
- Area: api, website
- Index: Before the approval, a plan's card shows the engineer's message whole, what the plan changes with the value before it, and the loads and conditions its run is worked at, with every other value of the run folded under its count; all of it is read from what the solver is sent, and nothing is said of which words were used; on the wing's, the repair's, the coupon's, the plate's and the part's pages and on a first draft (proposed)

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

## Amendment 1, 2027-01-02 (the repair's page)

- Decided by: Founder, 2027-01-02 (the same yes: the card on the other pages). How a value no run uses is shown is the drafter's | Drafted by: Claude Code

**Context.** A wing's two runs read the whole wing. A repair's do not: the hand calculation reads no peel strength, the solve of the slice no fracture energy, and the runs that follow the bond or the plies raise a pull of their own and never read the load on the panel. A card that lists such a value as used would be false.

**Options.** (1) List every value of the file as the run's own: false for those a run does not read. (2) Leave them out: an engineer who stated a peel strength would not see that it was not used. (3) List them in a row that says so. Chosen.

**Decision.** A value that none of the plan's runs reads stands under "..., not used by this run", folded with the rest; where the plan changes one, the change says so too. The load stands open even then, beside the pull the run raises in its place. Standing open with it are the adhesive's strengths, how the panel is held, the plies with their strengths and the state they were tested in, the range and the load of a sweep, the cut faces of a solve, and the low and the high a value is carried at. A repair begun by the plan shows each value it states as a change; what it leaves to the repair's own defaults stands with the rest. A plan that puts the repair in other units moves no value.

**As built.** `repair_run_card.py` reads the engine's `Repair` from `repair_from_dict`. `read_by` holds which run reads which value.

**Evidence.** `fea/tests/test_repair_run_reads.py` makes each number of two repairs another in turn and sees whether what a run builds or reports moves; it writes `tests/fixtures/repair/run-reads.json`, and the card says a value is not used only where no run was seen to use it. The solve of a panel held flat was seen only as the input CalculiX is given; that its answer reads the strengths was seen on a strip gripped at its ends, which our own solver carries. For the hand calculation the engine's own report is compared in the same way. `api/tests/repair_card_reader.py` reads every number on the card back for seven repairs, with every pair of nine changes before each of five runs, and for what an approval really gave the solve and the bond's run. No evidence yet from plans the live model wrote, nor that an engineer sees a difference.

## Amendment 2, 2027-01-02 (the coupon's and the plate's page)

- Decided by: Founder, 2027-01-02 (the same yes: the card on the other pages). Where the software's own choices stand is the drafter's | Drafted by: Claude Code

**Context.** The other pages hand their solver a record with every value in it. This page does not: its run is sent the rows the workspace sends, and the package that runs it chooses the rows left blank. The setup can also hold rows the run is not sent, such as a changed strength beside a library ply.

**Options.** (1) Show the rows of the form: false for a row the run does not take, and silent on what the software chooses. (2) Ask the package for the values it will choose: its libraries are not the server's. (3) Show the rows the run is sent, say of the others that they are not used, and work out the software's choices again on the server, held by a test to the package's own. Chosen.

**Decision.**

- The card is read from `planner.run_values`, the one place that says what a run is sent. A row the setup holds and the run does not take stands under "..., not used by this run".
- Every support and every load of a plate stands open, the ones set before the plan among them: a load left on from before is the unsafe case.
- What the software chooses stands folded under its own heading, each with its number. A load it chooses stands open, and says so.
- The ply's strengths stand open with the state they were tested in, and so does the criterion, or that none is judged because the ply has no whole set of strengths.
- A test the workspace does not run, and a change the setup does not take, stand in place of the values, with the reason.

**As built.** `coupon_run_card.py` and `coupon_chosen.py`. A row that holds the blank form's own value, which nobody set, is not said to be unused.

**Evidence.** `api/tests/test_coupon_run_card.py`: on nine setups, each row of the form is given another value in turn, and wherever what the run is sent moves, the card moves and says it as a change; every number sent is on the card; on 32 setups each number the software chooses, and whether a strength is judged, is the one the package chooses.

## Amendment 3, 2027-01-02 (a first draft)

- Decided by: Founder, 2027-01-02 (the same yes: the card on the other pages). The heading over what is left from the template is the drafter's | Drafted by: Claude Code

**Context.** A first draft (ADR-0163) changes the shape of a template and runs nothing. Its message already stands whole at the head of the talk, and its lines already give each size with the one before it. What it does not say is that the wing and the repair it starts from are examples with loads, a criterion and a ply of their own, which stay until FEA sets others.

**Options.** (1) The card of the other pages as it is: "The run is worked at" is false where nothing runs, and its changes would repeat the draft's lines. (2) Only what the part still holds of its template, in the same two parts. Chosen.

**Decision.** Under the draft's lines stand "Still the template's, until you set it in FEA", open: the loads, the criterion and the ply of the example, or that a blank part has none yet; and "Everything else the part holds", closed, with its count.

**As built.** `draft_run_card.py` makes the part again with the functions that checked the draft, and says it with the words of its page's own card.

**Evidence.** `api/tests/test_draft_run_card.py`, `tests/draft.test.ts` and `tests/browser/draft.spec.ts`.

## Amendment 4, 2027-01-02 (the part's page)

- Decided by: Founder, 2027-01-02 (the same yes: the card on the other pages). How a place, a value without words and a damage kept from before are said is the drafter's | Drafted by: Claude Code

**Context.** A part's setup is a list of entries, not a form: any number of loads, supports, layups, materials of its own, bonded walls and load cases, each on walls and edges the page numbers. A plan adds to what is there, so a load or a support set before the plan is still on the part when it runs. The run's own step carries values the setup does not hold: the cases of a sweep, a design's target, a repair, or a damage and its patch.

**Options.** (1) Show the steps' own lines: silent on what was there before. (2) A card written for each run: a key added to the setup later would be left out without a word. (3) Read the setup as the plan leaves it, entry by entry, with what the run's step adds, and print a key that has no words yet by its own name. Chosen.

**Decision.**

- Every load, load case and support stands open with its size, its direction and its place, the ones set before the plan among them. An end is said in words with its edge beside it.
- The value before a change is the one that stood at the same place, so a load made larger is said with its old size, and one taken away is said as taken away.
- What the run's own step carries stands open: the cases, the design, the repair, the damage and the patch. What the software suggests of a patch is said to be suggested.
- A damage kept from the run before, which a plain solve does not use, and a material no layup uses, are said not to be used.
- A plan that opens the coupon's page has no card here; that page's own plan has one.
- The plan shows under its message with no scrolling, as before; the approval now comes after the card, and a long card is scrolled past to reach it.
- On every page's card, values that list things of their own are set apart by a semicolon.

**As built.** `part_run_card.py`, from `part_planner.change_part_setup` and the checked steps, which are what the approval sends. Names given to a layup, a point or a line are not shown: no number hangs on them.

**Evidence.** `api/tests/test_part_run_card.py`: a setup that holds every key its reader takes, each of its values changed in turn, each place moved and each entry taken away: the card moves every time. The same for each value of a repair, a damage, a design and two sweeps. A card was made for each of the 628 plans the planner's own tests accept, and a sample of each kind of run was read against its steps. No evidence yet from plans the live model wrote.
