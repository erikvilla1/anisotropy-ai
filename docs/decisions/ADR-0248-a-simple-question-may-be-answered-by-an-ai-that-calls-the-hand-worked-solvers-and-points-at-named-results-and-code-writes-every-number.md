# ADR-0248: A simple question may be answered by an AI that calls the hand-worked solvers and points at named results, and code writes every number

- Status: Proposed
- Date: 2026-12-27
- Decided by: Founder, 2026-12-27 ("Go" on the brief "Answer simple questions directly") | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md) (the engine computes), [ADR-0247](ADR-0247-a-laminate-stated-in-values-is-worked-by-hand-and-only-a-value-its-answer-moves-with-is-asked-for.md) (the laminate by hand), `api/src/anisotropy_api/direct_rows.py`, `api/tests/test_direct_rows.py`
- Area: assistant | api
- Index: Behind a switch that is off, a simple question is answered by an AI that calls the bolted, bonded and laminate solvers itself, sees why a call is refused and tries again within a limit; its reply points at named results and code writes their names, values and units (`direct_rows.py`) (proposed)

## Context

The chat reads a message into one plan, all at once. One word it cannot read stops the whole answer, though the solvers can work the problem. The AI also sees no result, so it cannot answer a part that takes one more simple step.

## Options considered

1. Keep adding wordings to the one plan. Each is a fix for the last message; the next message has another.
2. Let the AI write the reply with the numbers it was given, and check afterwards that each number is one of them. A right number may still stand under a wrong name: the whole joint's load called one bolt's.
3. Let the AI call the solvers, and point at their results by id. Code writes name, value and unit.

## Decision

Option 3. Built in steps, behind a setting that is off by default:

- Each solver takes a list of path, value and unit, held to the message by code as a plan's values are. A refusal or a missing value goes back to the AI, which may try again, up to a limit of tries and cost held in code.
- A report comes back as rows (`rows_of`): each an id, a name, a value, a unit and what a load is on (the whole joint, one bolt, each unit of width). A value with no row is not on offer.
- Where a factor of safety is stated, only the margin with the factor counted is on offer; else the name says that none is counted. Where a strength was not stated and could govern, the name of the failure load says that only what was stated is counted.
- What was not checked and what was assumed come back with the rows (`results_of`), and code prints them with every load that can be carried and every margin. A row that reads too strong alone (a bond held flat, where the report also works its bending) names the lower ones, and code shows those with it (`beside`).
- A name says what the value holds true for: which direction of a laminate, two loads that grow together, half of a joint or the whole, a bond held flat or with its bending counted. Two rows of one name are an error.
- The AI's own words hold no number that the message does not.

- A simple step is one of a short fixed list in code (`direct_steps.py`): a number needed, an allowable, a margin, a load with its factor, a total, a share, a ratio. The AI writes no formula, and each input is a result or one number of the message with its unit.
- A factor of safety the message states is counted in every margin, load carried and number needed that is shown, or the reply is refused. Each result is held to this by itself: a factor counted for the bolts does not stand for the bond, and one put on the load alone does not stand for a margin shown beside it.
- A number of the message is not enough: it has to go in as what the message calls it. A value whose own words name another kind of value (an overlap given as a thickness), the adhesive and not a part, or the other of two parts is refused; where the words say nothing it is not. Two values for one thing stop the answer and the engineer is asked which holds, and a load, a strength, a modulus, a thickness, a width or a diameter that nothing used has to be stated before a joint's answer is given.
- No list of words is complete, so every answer also ends with the values used, each under the name it was used as, and says beside its results what each load was taken to be on: "10 kN taken as the load on the whole joint, all 4 bolts together". Both are written from what went into the solver and not from the words, so they hold for a wording nobody thought of.
- What can be carried over what is there is a margin and never a plain ratio, and the two are of the same joint and on the same thing: the whole of it, half of it, one bolt or a unit of width. Both have to say on what they are: a load the message does not put on the whole joint, or on one bolt, is set against neither, here, in a count of bolts or in a load shared out, and a factor put on it changes nothing in this. A load goes into a solver as the whole joint's only where its own sentence lets it be that, and as one bolt's only where its words say one bolt; a load that may be one bolt's, one row's or, in a joint with two bonds or two shear planes, one strap's is refused, and where the words leave it open the engineer is asked which it is (`direct_loads.py`). A load shared alike is not set against a bolt of a joint with more than one row, whose rows need not carry alike.
- Where nothing here works a part, the answer says "This is not calculated here." and no words of the AI's: no list of forbidden words can tell a verdict on the part from a remark.
- Each thing asked has a part of the reply that quotes it. What a quote asks for (a margin, a number, a load on one bolt, an average, a unit) has to be what one of its results is. Values of the message that nothing used, and ways of failing that were not checked, are said under the answer.

As built so far: the rows, the calls of the bonded and the bolted solver, the steps and the reply's check (`direct.py`), with no model in them, and the AI's turns (`direct_loop.py`), which nothing calls yet. The laminate waits for PR 1011's fix. The setting is `ANISOTROPY_DIRECT_ANSWERS`: off unless a deployment sets it, refused at startup with no model or with run records off, and not set on the live site (a test holds this). The chat follows.

The turns: Claude Opus 5.6 at medium effort and standard speed, for this route alone, with three tools, solve, step and reply; its words are in `api/specialists/direct/specialist.md`. The limits are in code: 8 turns, 16 tool calls, 90 seconds and $0.11 a question. Before each turn the room to write is what the dollars left can pay for, by our price list; under 1,200 tokens no turn is asked. A turn that was cut short, declined or out of its schema runs none of its calls. The model's own text is never shown. Each turn is kept as a `direct_answer` row (migration 0046).

What a solver takes by itself where the message states nothing (holes at the bolts' own diameter, which constants, an adhesive's tensile modulus) is one list in the code, `direct_taken.py`, and the answer's text says each one that can move a number it gives. A test holds the list to every setting of the two solvers and to every sentence their reports can write, and leaves each setting out in turn: a result that moves has to say so. It also adds, to joints that state little, whatever a message could say more. How the bolts lie across the width is worked from the message's own numbers where they settle it (`direct_across.py`): a width from the spacing, the count and the distance to the sides, or a count from the width. A count nothing settles, and numbers that cannot all hold, are asked for. A width taken as one spacing for each bolt is said. Whatever is given at the load of the first failure names what was not checked, as that load does.

The page (as built 2026-12-27, behind the switch): `POST /v1/workspace/direct-answers` with `{ask}`. Both joint conversations ask it first, for a problem stated whole and while they hold no joint; the bonded one's FEA view keeps its plan and Approve. No answer, for whatever reason, is `answered: false`, and the message is planned as before with nothing said; why, every tool called with what it gave, the words the model had and the cost are in the run's record. Every result on the card has the same size, because one may read too strong without the other; what was not checked and what was not used stay in sight; the working and the assumptions are one tap deeper, with their number. The joint is handed to the page for the next question only where one solver's call used every value the message states: the bonded page would leave a stated factor of safety out. An answered question counts among the day's planned requests.

Words write no number, so a check of the values does not see them: "the rows are staggered", "threads in the shear plane". The list kept is therefore of what the two solvers and the steps do count (`direct_unread.py`), and not of what they do not. A word outside it, a sentence without a number that says nothing a setting holds, and a word that turns another round are named beside the result as not used, with the sentence that the real strength is lower where any of it makes the joint weaker. Rejected: a list of words that weaken a joint, alone. It is never complete, and what it misses is silent; what this list misses is a line too many.

A number of bolts found from what one bolt carries is put back into the joint (`direct_count.py`), in the width that is stated or that their spacing makes, and raised until the joint carries the load with tension across the holes counted. Where no number does, the answer says so and gives none; where it cannot be worked, tension across the holes is named as not checked. No step works a diameter, a thickness or a width, so a question for one is not answered with another result. The one size a step gives is the overlap of a bonded lap (`direct_overlap.py`): the load for each unit of the joint's width, with the factor, over the adhesive's shear value and the number of bonds the message says. It is named the least length, from the average alone, as the ends carry more. It is refused where the message holds the strength to the stress at the ends, gives a second load or strength or a number that lowers one, and it is asked for where the message does not say if one or two bonds carry the load. Only words of the joint, its bonds or its outer parts say it: a surface that is treated on both faces, a symmetric layup or a double lap that is denied does not. A factor of safety is counted in a step where the message says it, by its place: a second factor of the same size is named as not used, as is any other number of that size.

Every answer also says, in one sentence, which joint was worked: the load straight through the bolts and applied once, every bolt whole, the rows in line, a plain shank in shear, round close holes, plates of one thickness that touch, room temperature (`GRANTED` in `direct_taken.py`; a bonded joint and simple arithmetic have their own). It stands there whatever the words are, so a wording that both lists miss still meets it. The bolted joint's page says the same sentence. The number of bolts carries all that the first failing load of the joint with that many would carry, and why a stress concentration at the holes is counted or not: one joint takes 4 bolts with no distance to the plate's end stated and 16 with it. That no stress concentration at the holes is counted is said of the joint only where no plate had it counted; where one plate alone had, the answer names that plate and by what, and the other, with the reason for each.

## Why (evidence)

`api/tests/test_direct_rows.py`: made-up joints and laminates, each row held to a formula worked in the test. `api/tests/test_direct.py`: hand-written calls and replies on made-up joints, right ones and wrong ones: a factor dropped, taken twice or made up, a value the message does not write, a part left out, a number from the wrong way of failing. `api/tests/test_direct_loop.py`: the turns with a stand-in client, each limit reached, and the cost held under its limit where every turn writes all the room it has. No evidence yet of how the whole route answers unseen problems.

## Consequences

A new kind of result is on offer only once it has a row with a name of its own. Some questions a general AI would answer from memory are answered here with "not calculated".

## How we will know it was wrong

A reply that gives a wrong number, or a right one under another's name, on any problem.
