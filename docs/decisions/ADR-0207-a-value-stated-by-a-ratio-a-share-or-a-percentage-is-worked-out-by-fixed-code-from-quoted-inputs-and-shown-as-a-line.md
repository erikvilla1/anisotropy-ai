# ADR-0207: A value stated by a ratio, a share or a percentage is worked out by fixed code from quoted inputs and shown as a line; the model never does arithmetic

- Status: Accepted; a list's own count, and a sum with its name before it, since amendment 5 (proposed); the start of a part from words takes it, with a ratio written as a multiple, a count's whole and plies counted in a layup, since amendment 1 (proposed); a plan holding a worked-out value is answered with its working on that step, since amendment 2 (proposed); a bonded or bolted joint's value may be written as its working, any sum of the sentence's own numbers, since amendment 3 (proposed); a coupon's or a plate's too since amendment 4 (proposed); each number of a working keeps the unit and the meaning the sentence gives it since amendment 6 (proposed)
- Date: 2026-12-09
- Decided by: Founder, 2026-12-09 ("Yes, computed and shown": "The software does the arithmetic and the plan shows it, like h = 100 mm / 4 = 25 mm, for the engineer to approve.", on the benchmark researcher's card) | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md), `api/src/anisotropy_api/derived.py`, `api/src/anisotropy_api/planner.py`, `api/specialists/planners/coupon-plate/specialist.md`, `api/tests/test_derived.py`, `api/tests/test_planner_derived.py`
- Area: api, assistant
- Index: A value the statement fixes by a ratio, a share or a percentage of values it writes is worked out by fixed code from the model's quotes of its inputs, and the plan shows the working ("h = 250 mm / 25 = 10 mm") for approval; the model never does arithmetic, and a ratio whose direction the words leave open is asked (accepted 2026-12-09; the coupon and plate planner first; the start of a part from words, a ratio written as a multiple, a count's whole and plies counted in a layup, amendment 1, proposed; a plan holding a worked-out value is answered with its working, amendment 2, proposed; a joint's value written as its working, any sum of the sentence's own numbers, amendment 3, proposed; a coupon's or a plate's too, amendment 4, proposed; a list's own count, and a sum with its name before it, amendment 5, proposed; each number of a working keeps the unit and the meaning the sentence gives it, amendment 6, proposed; a least whole number rounded up, amendment 7, proposed)

## Context

An engineer often states a value by its relation to others instead of writing it: a plate's thickness by its side and a side-to-thickness ratio, a ply's thickness by a laminate's total and its ply count, a load as a percentage of another. The planner copies every value as the sentence writes it and refuses any number the sentence does not write (ADR-0144, step 4; ADR-0139), so such a statement cannot be planned today: the model either leaves the value unread or computes it, and a computed number is refused as one the sentence does not write. Letting the model compute it would break the rule that no model types a number (ADR-0001).

## Options considered

1. Leave it to the engineer: the value is listed unread and the engineer types it. Safe, but every statement written this way needs a second message, and an unread value stops a run (ADR-0144).
2. Let the model compute the value and check it afterwards. The check would need the same arithmetic, so the model's number adds nothing but a chance of a wrong one; and a number of the model's own would stand on the plan.
3. The model names the relation and quotes its inputs; fixed code works the value out and the plan shows the working for approval. Chosen: the model only reads, the code only computes, and the engineer sees the inputs and the result before anything changes.

## Decision

A step whose value the sentence fixes by a relation of values it writes gives no value of its own. It names `derived`: the relation and the quotes of its inputs, in the relation's order. Three relations, no more:

- `ratio`: the ratio's words, which name its two sizes ("L/t = 40", "span-to-depth ratio of 16", "the ratio of length to width of 3", "20:1"), then one of the two sizes ("t = 2 mm", "a span of 480 mm", "a 600 mm span"). With the size on the ratio's top the value is the size divided by the ratio and is named by the bottom; on its bottom, the ratio times the size, named by the top.
- `share`: a total with its unit, then a whole count ("16 plies", "16-ply", "twelve plies"): one of the count's equal parts.
- `percent`: a percentage, then the value it is of.

`derived.derive` works the value out in decimal at 34 digits and returns it with the row's text (exact, or 12 significant digits), its unit (the size's, never converted) and the line the plan shows, "h = 250 mm / 25 = 10 mm", or "≈ 33.3333 mm" for a value that does not end. Each input must be words of the sentence (the planner's own quote check) and write exactly one number. A derived value feeds another only by the name of a line already shown in the plan ("@t"). When the words do not say which size a ratio divides by which ("an aspect ratio of 2"), or which of its two sizes a size is ("a plate 250 mm wide" against "a/h = 10", or a letter of the other case, "A" against "a"), or a size has no unit, the engineer is asked; the software never guesses a direction. The coupon and plate planner fills the step's value and unit from the result and shows the working beside the step's own line; the value check of a copied number does not apply to it, since none of its numbers is the model's.

## Why (evidence)

- `api/tests/test_derived.py` (16 tests, made-up statements): each relation and form; the direction by names, case kept for single letters; the questions asked when words leave it open; inputs named wrong refused for the model to fix; 300 random sizes and ratios give the exact quotient at 34 digits, the line opening with the inputs as written.
- `api/tests/test_planner_derived.py`: the planner keeps a share, a ratio and a percentage as one step each, with the working on the step's line; a value of the model's own beside `derived` is refused, and so is a computed number with no `derived`; an open ratio is asked; a chain needs its earlier line.
- The plan schema stays within what the API compiles (`test_the_schemas_stay_within_what_the_api_compiles_so_no_request_is_refused_for_them`): `derived` is one nullable object with its quotes as a list, one union type more.
- Real-model check: not run yet (UNVERIFIED); one question added to `tests/assistant-questions/planner.json`.

## Consequences

- A statement that gives a size by a ratio, a share or a percentage can be planned in one message, with the working on the card.
- The planner's words grow by one paragraph, and the plan schema by one property; the tool list's words are unchanged.
- The part page's planner (FEA agent) can take the same routine and print the same line; it is not wired there until this record is accepted.
- A relation outside the three (a sum, a difference, a product of two sizes) still cannot be stated; each new one is a change to this record.

## How we will know it was wrong

- A plan whose derived value is not what the engineer meant: a ratio read the wrong way round, or a size taken for the wrong side. Every such case is a direction the names did not decide, and means the reading must ask more often.
- The real-model check shows the model computing values beside `derived`, or naming `derived` for values the sentence writes outright.

## Amendment 1, 2026-12-12 (the start of a part from words; a multiple, a count's whole, plies counted in a layup)

**Context.** The practice set's strip ("a strip whose length is 40 times its thickness", the thickness from the plies listed, each at
one thickness) stopped at the start of a part from words: "the panel step: it names no length" (FINDINGS, "Shape planner: a size
given as a multiple", 2026-12-11, re-scored 2026-12-12). The start (`part_start.py`, ADR-0206 amendment 1) copied every size as
written and had no `derived`; and two of the strip's relations were not in this record: "40 times its thickness" names its sizes
around the number, not as "L/t", and a laminate's thickness is a count of plies times each ply's, the inverse of a share. The count
itself was not written: the plies are listed one by one.

**Options.** (1) Let the start leave such a size unread and the engineer type it: one more message for every size stated this way,
and the first reply already asks for nothing else. (2) A separate thickness argument on the panel and arithmetic in the start's own
code: a second place that works values out, with its own words. (3) The same routine and the same rule as the coupon and plate
planner: the model names each value under `derived` and quotes its inputs; `derived.derive` works it out; the step's line shows the
working. Chosen: one place does arithmetic, and the engineer sees the same kind of line on every page.

**Decision.**
- `part_start` answers with `derived`: the values, in order, each a name (a ratio's is its own), a relation and its quotes. A size of
  a panel or a hole that is one is given as "@name" with no unit; it takes the unit of its working, which must be a length. Each
  step's line ends with the working of its own sizes, every earlier value each was worked out from with it
  ("Draw a flat panel 72 mm long and 25 mm wide (thickness = 12 × 0.2 mm = 2.4 mm, 12 plies counted in [0/90]3s; length = 30 × 2.4 mm
  = 72 mm)"), and the quotes of every input are placed. A value no size takes is refused; so is a name given twice, and any value
  beside a library design (a design takes the sizes the statement writes). A value whose words leave it open is refused with "state
  nothing and ask the engineer", and the model's one more try asks.
- A fourth relation, `whole`: a count of equal parts, then the size of each; their whole, named by the model ("16 plies", "each
  0.125 mm": thickness = 16 × 0.125 mm = 2 mm).
- A count (of `share` or `whole`) may be the plies as the statement lists them ("0, 45, -45, 90", "[0/90]2s"): the setup's own
  layup reader (`setup_tools.layup_parts`) counts them, the mirror too, and the line says so ("8 plies counted in [0/90]2s"). One
  number with no bracket stays a count, never one ply at that angle.
- A ratio may be written as a multiple: the size named before the number over the size named after "times" ("length is 40 times
  its thickness", "span = 20 × the depth"; "×" only before its, the or their, so "300 × 200 mm" stays two sizes); or by the words of
  its sizes ("40 times as long as it is thick": length over thickness). "It", "which" or "that" before the number names no size and
  is asked. A size written "2 mm thick" is named a thickness as well, and a value named in words by its last word too ("laminate
  thickness" is a thickness).
- The coupon and plate planner's words still describe three relations, so its schema offers those three (`planner.RELATIONS`); it
  takes `whole` when its words say it, with its own bank's check.

**Evidence.** `api/tests/test_derived.py` (the multiple, the count's whole, plies counted with the mirror, a one-ply bracket, a
value named in words); `api/tests/test_part_start.py` (a strip and its hole worked out, each step's working, the placed quotes;
ten refusals; a worked value in kN is no size; the schema within structured outputs' limits); the part-start bank +4 made-up
questions (78), each plainest answer passing the guards to the description wanted. Real-model check: owed at the merge desk
(part-start bank, the four new questions). The practice strip itself is not in the repo or the bank.

## Amendment 2, 2026-12-15 (a plan holding a worked-out value is answered, its working on that step; not yet confirmed by the founder)

**Context.** On the live site on 2026-12-15, a plate statement gave a ply thickness as the total over a count of equal plies, for several totals. The planner's plan passed every check, and the server worked each ply thickness out as this record decides. Then the request failed with a server error, and the engineer saw "Analysis is unavailable right now". The step kept its working under `derived` (the line it shows beside the value). The plan's step schema (`schemas.PlanStep`) forbids keys it does not name, and it did not name `derived`. So the plan could not be written back to the page. This had been so since the record was built: its tests checked the plan, never the answer the API writes. The start of a part from words (amendment 1) writes the same key.

**Options.**
- (a) Drop the key before the plan is kept. Rejected: the working is the record's own evidence of how the value was made, and the kept plan should hold it.
- (b) Name `derived` on the plan step, written only on a step that has it, as `design`, `repair`, `mesh_study`, `sweep` and `analysis` are. Chosen. No other plan's answer changes. The page already reads the working from the step's line and ignores the key.

**Decision.** `PlanStep.derived`: the working of a value the server worked out from values the sentence writes, on that step alone. It is left out of every other step's answer.

**Evidence.** `cd api && uv run pytest -q tests/test_planner_derived.py` (2026-12-15, passed): a made-up plate statement whose ply thickness is a share of its total is planned through the API. The plan is proposed, the one worked step carries its working (also in its line), and the kept plan reads back the same. Without the change, the test fails with the same validation error as the live request. The page's reader (`lib/studio-api.ts`, `readPlanStep`) is unchanged.


## Amendment 3, 2026-12-26 (a joint's values by their working, and a question back only for what an answer needs; not yet confirmed by the founder)

**Context.** Problems on joints often give a size indirectly: an overlap as two parts and their whole length, a load as a stress on a plate of known thickness, a strength as a share of another. The planners of the bonded and the bolted joint took only numbers written in the sentence, so each of these was asked back for. Fifty problems of our own, in many wordings, were read with the best plan the rules allowed: 8 were answered in full.

**Options.** (1) More relations with a name each, as this record's first ones. Rejected: the ways to give a size are too many to name. (2) Let the model work the value out. Rejected: the model never does arithmetic (ADR-0001). (3) Let the model write the sum, with the sentence's own numbers and units, and let code check and work it (chosen).

**Decision.**

- **A working** stands in the place of a value: `=150 mm + 150 mm - 275 mm`. It takes + - * / ^, brackets, pi, a root, a sine, and the count of a layup's plies. It is read by a small grammar of its own (`worked_values.py`) and never run as code.
- **Every number in it is the sentence's**, with the unit the sentence writes beside it. Only 1, 2 and 4 are free, for halves, two sides and a circle's area. It is worked with its units, and one that gives a load where a length belongs is refused, with why.
- **The working is shown** in the plan's line and under the answer: "150 mm + 150 mm − 275 mm = 25 mm".
- **A question back for a value** is sent back to the model once, where the sentence states a joint in values: plan what is stated, and leave out what is missing. The server then asks by the engine's own list, which holds only what the answers need. A question of which of two readings is meant is asked as before.
- **Words on how an answer is set out** (a small table, units, side by side, three figures) ask for no result of their own.
- The planners' words on it are one shared rule, `api/specialists/rules/workings.md`.

**Evidence.** `api/tests/test_worked_values.py`, `api/tests/test_joint_planner.py`, `api/tests/test_bolted_planner.py`. With [ADR-0236](ADR-0236-a-bolted-joint-or-patch-is-an-analysis-of-its-own-each-bolt-a-spring-by-huths-formula-on-the-whole-joint-and-the-first-bolt-or-hole-to-fail-its-strength.md) amendment 3, 48 of the 50 are answered in full, each number held to a closed form of its own. Every plan the real model had written before gives the numbers it gave. The real model has not been asked with these words yet.

**How we will know it was wrong.** A working that holds the sentence's numbers and joins them wrongly: the line shows it, and a page of answers with one such value means that the shown working is not enough.

## Amendment 4, 2026-12-26 (a working for a coupon's and a plate's value; not yet confirmed by the founder)

**Context.** A coupon's load is often given as a mean stress, and its plies by the whole thickness of a laminate written out. The three relations of a coupon's or a plate's plan cover neither.

**Decision.** `working` is a fourth relation there. Its one input is the sum of amendment 3, read, held to the sentence and worked by the same code, in the kind of value the row takes: `=100 MPa * 25 mm * plies([0/45/-45/90]s) * 0.13 mm` is a force. A result of another kind is refused with why.

**Evidence.** `api/tests/test_planner_derived.py`.

## Amendment 5, 2026-12-26 (a list gives its own count, and a sum may carry its name; not yet confirmed by the founder)

**Context.** "6 kN on the first bolt, 4 kN on the second and 5 kN on the third" lists three rows. The model stated three, the check refused a number the sentence does not write, and the page asked how many rows there are.

**Decision.**

- Rows, steps or adhesives stated one by one, numbered from 1 with none left out, are counted by the software. A count given as that number is taken, and a bolted joint with none given has it.
- A working written with its own name, "F = 100 MPa * ...", is read as the sum after the sign.
- A count that is still missing is asked for as "How many rows of bolts are there?".

**Evidence.** `api/tests/test_bolted_planner.py`, `api/tests/test_planner_derived.py`.

## Amendment 6, 2026-12-26 (each number of a working keeps the unit and the meaning the sentence gives it; not yet confirmed by the founder)

**Context.** A review of this pull request by a second solver developer found workings that were taken and should not have been: "=4" as a count of bolts nobody stated, as 1, 2 and 4 are free; "4" for the "4 %" of the sentence; "2 mm" from "two plates"; the sine or cosine of a plain number, read in radians; and "=60 °C - 20 °C" for a joint cured at 60 and used at 20, which heats a joint that cools.

**Options.** (1) No free numbers. Rejected: a half and two sides are in most of these sums. (2) Hold each number to what the sentence makes of it (chosen).

**Decision.**

- **One number is no working.** "=500 MPa", or "=500 MPa*1", is the value itself, and is held to the sentence as every copied value is.
- **A working has a number of the sentence's own.** A sum of 1, 2 and 4 alone is refused. A count is worked only from numbers that count rows, bolts, steps or plies in the sentence, each used no more often than it is written.
- **A unit is the one the sentence gives the number**: beside it, at the end of its list ("9, 6 and 5 kN"), over its column ("t (mm)"), or after its word ("two millimetres"). A number written with two units must be given with one. A value written only with a minus keeps it.
- **An angle has its degrees** in a sine, a cosine or a tangent, and "º" is read as "°". An angle itself is copied and not worked.
- **Two temperatures are stated as two**, the cure and the service, and the engine takes the change. No difference of them is worked, in one scale or in two.

**Evidence.** `api/tests/test_worked_values.py`, `api/tests/test_joint_planner.py`, `api/tests/test_bolted_planner.py`. The plans that the real model wrote before are read as they were, with the same numbers.

## Amendment 7, 2026-12-27 (a least whole number is rounded up; not yet confirmed by the founder)

**Context.** "Use enough plies that the patch's $`E t`$ is at least that of the panel" fixes the number of plies, 6.991 worked out, and a plan had no way to write 7. A ratio written after a list of stresses ("0.33, 70 GPa") was also given the unit of the value after it.

**Decision.** `ceil( )` may stand once, around a whole working, and only for a count the sentence asks for as a least one ("the fewest", "at least", "how many", "enough"). The line shows both: "= 6.991, rounded up to 7 plies". A Poisson's ratio, a ratio and a factor take no unit from the values beside them.

**Rejected.** Rounding to the nearest: it could give one ply too few. Rounding any count that is not whole: a count that should be whole and is not is a wrong reading, and is refused as before.

**Evidence.** `api/tests/test_worked_values.py`, `api/tests/test_joint_planner.py`.
