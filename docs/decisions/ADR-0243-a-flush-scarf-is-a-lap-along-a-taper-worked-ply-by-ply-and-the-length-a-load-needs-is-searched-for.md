# ADR-0243: A flush scarf is a lap along a taper, worked ply by ply, and the length a load needs is searched for

- Status: Proposed
- Date: 2026-12-26
- Decided by: Founder, 2026-12-26 (chose "Start both now" on the brief "Add flush scarf repairs"; each change waits for his yes before it goes live) | Drafted by: Claude Code
- Related: [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), `engine/src/anisotropy_engine/scarf.py`, `engine/src/anisotropy_engine/repair/taper_lap.py`, `engine/docs/theory.md` Section 20
- Area: engine
- Index: A flush scarf repair or joint is a lap whose adherends' stiffnesses run in straight lines along the slope, one stretch between any two ply ends, the adhesive elastic and then perfectly plastic; the least of the bond's, the laminate's and the patch's load is its strength, and the shortest scarf for a load is searched for (proposed; a stated factor of safety divides the load it carries, amendment 5)

## Context

A repair or a joint could be stated with ledges only. A flush scarf, the most common structural repair of a thin laminate, was named as something the product cannot state. Its bond has no closed form once the two adherends differ, a temperature change is added, or the plies are stated.

## Options considered

1. The textbook scarf, an even shear stress of the load over the length: right for two like adherends only, and on the unsafe side for others.
2. The stepped lap with many short steps: needs no new solver, and comes to the scarf from below, but its elastic limit is still about 7 % low with 96 steps.
3. A lap along the taper, solved by finite elements in one dimension: one more kernel to keep.

For the plies at a section: (a) each stack held by its own compliance, which gives a lone 45 degree ply at a feather edge far too much strain; (b) the section's strains, the plies stretching and contracting together.

## Decision

Option 3 with (b).

- **What is stated.** The laminate and the patch each by one modulus or by plies; the patch left out is the plies removed, put back. The slope as N to 1, an angle, a length or a length for each ply; through the whole thickness, or part of it over a flat bottom.
- **The answer** is the least of three loads: the adhesive's failure, or its elastic limit where no plastic strain is stated, and the laminate's and the patch's strength or first ply. The load that breaks fibres stands beside it. It is said to hold only where both sides' strengths were checked.
- **The length** a load needs is searched from the shortest up, because it does not rise evenly with the load when the adherends or their expansions differ. For the same reason a longer scarf can carry less than the one found, and the answer says so.
- **Temperature** is one free strain a side. The laminate's is that of the plies removed, so a patch of the same plies has no mismatch at any depth.
- **What is left out** is listed in every answer: the pull across the bond (its average is given), bending of a part-depth repair, cover plies, moisture, fatigue, plies that part, and load that goes round a patch. With no shear strength for the adhesive no load is worked, and the answer names the sides' strengths it did not use.
- **An answer is a balanced lap.** The forces left over, summed along the lap, are at most a millionth of what the bond carries, so no load is above the adhesive's strength times the length; a lap that cannot be brought there is refused.

## Why (evidence)

- NASA CR-112238 (1973), Example 4: the length printed is 3.780 in, and the search returns 3.781 in. Example 6: 56,700 psi printed, within 1 % (`engine/tests/test_scarf.py`, `engine/tests/test_taper_lap.py`).
- For Example 4 in tension this gives 35,768 lb/in where NASA prints 29,691. It is the bond's load alone, with neither adherend's strength looked at. NASA's figure turns the sign of the thermal term and is a safe one, not a failure load.
- Two like adherends give the closed form exactly; adherends exchanged give the same loads; a very long scarf takes what the laminate takes.
- Tested repairs: no evidence yet. They carry cover plies and moisture, which this leaves out.

## Consequences

A scarf can be worked before any page shows it: nothing in the product calls this yet. A laminate of 50 plies takes about two seconds with its needed lengths. The page, the chat and the 3D comparison are later changes.

## How we will know it was wrong

The predicted load of a scarf without cover plies, tested to failure in the condition its properties were measured in, lies above the test by more than the test's scatter; or the 3D model of the same scarf puts the bond's elastic limit more than 10 % below this one.

## Amendment 1, 2026-12-26 (a scarf is described value by value; not yet confirmed by the founder)

**Context.** The page and the chat hold a scarf as one table and change it a sentence at a time. A scarf's length has four ways of being stated and its load three, and a new one has to stand in place of the old.

**Options.** Let whoever reads the sentence rewrite the whole table: rejected, since a value nobody typed could then change. Refuse a second way of stating the length until the first is taken off: rejected, since "make it 30 to 1" after a length in inches is one plain request. A path for each value, with the engine converting it and taking off what it stands in place of: chosen, as for a bolted joint (ADR-0236).

**Decision.** `engine/src/anisotropy_engine/scarf_description.py`. The patch is what was removed, put back, while nothing is said of it, and a value said of the laminate alone leads it. A value said of both sides stays the patch's when the laminate's alone is changed, in the same sentence or a later one: the table lists the keys said of both, and a patch that has kept some is marked `as_laminate`, which the engine reads as the plies removed but for those values, and says so among its assumptions. A patch given a material or a layup of its own follows nothing, and starts from what was said of both. A layup or a thickness said of both is the whole laminate's: a patch that holds one has it listed under `both` still, and the engine takes from it what the cut does when the table is read, the top plies or the depth, and says so. So the same facts give one answer whichever is said first and in however many messages; settling it when the patch's value was said was tried first, and a cut said later then met a patch as thick as the laminate. A load given a new size keeps the way it acted, so a repair that is pushed stays pushed until tension is said, and each row of a comparison says its direction, what was assumed and what was not checked; a push and a pull written side by side are each read by their sign. An expansion stated for a side goes with the material or the layup it was stated for. A ply value typed over a library material takes the library's others off, and they are asked for. "Find the length" takes the stated length off. A cure temperature with no service temperature is asked about, not refused.

**Evidence.** `engine/tests/test_scarf_description.py`. For Section "Why": NASA CR-159056's thin 16-ply scarf, cut right through and tested hot and wet, broke at .327 of its undamaged laminate with its patch delaminating, and this calculation, with values at room temperature, gives more. The report blames a taper cut too steep in places. Plies that part, an uneven taper, and values at the service temperature and moisture that nobody states are outside this calculation.

## Amendment 2, 2026-12-26 (a sentence about a scarf is planned by a planner of its own; not yet confirmed by the founder)

**Context.** The engine takes a scarf value by value, and nothing read an engineer's sentence into those values. A slope is written at least six ways, some of them upside down, and its number stands beside ply counts, angles and lengths that look like it.

**Options.** Add the scarf to the bonded joint's or the stepped repair's planner: rejected, since each already shows the model some sixty paths and a scarf shares few of them. A tool of its own for the length a load needs: rejected, since it is the same scarf with its length left open, and one more tool is one more way to choose wrongly. A planner of its own on the bolted joint's pattern (ADR-0236), with three tools: chosen.

**Decision.** `api/src/anisotropy_api/scarf_planner.py`, with `describe`, `answer` and `compare`; `POST /v1/workspace/scarf-plans` and its approval; migration 0043. A slope is taken from "20 to 1", "1:20", "1 in 20", "1/20" and the like as the length over the depth, and refused where the sentence gives that number to plies, degrees or a length, or where it is the wrong way up. A patch that only repeats the laminate is the plies removed, put back. What is missing is asked for by the server, in one question, with what was stated kept. Where the one thing left open is the input compared, the comparison is the whole answer. Typical values are the library's, and only where the sentence asks for them (ADR-0240).

**Evidence.** `api/tests/test_scarf_planner.py`, with a scripted model. No real model has read these instructions yet, and no page uses the planner. Ten questions are in `tests/assistant-questions/scarf.json`; the one paid check of them comes with the page.

**Added with it: the first of equal places.** A scarf the same both ways reaches its strength at two ends of the bond, in the laminate and in the patch at once. Rounding picked the one that was named, so two processors could name different ones. The report now names the first of the places within 1e-7 of the largest; no load, stress or length changes. A scarf with a side stated in plies also says that the plies' shear through their own thickness is left out, which can lower the load the bond fails at by several percent, and, where its bond yields, that each side contracts across the width on its own. Both were measured against our own slice model on made-up scarfs of eight plies at 20 to 1. The slice's plies made a hundred times stiffer in shear raised the bond's load by 2 to 5 % in three of them, so leaving that shear out reads high. This calculation given one width strain for both sides carried 2 % more in a spread layup and 10 % more with the 0 degree plies in one block, so that reads low. No load is changed for either.

## Amendment 3, 2026-12-26 (a flush scarf has a page of its own, whose load is an upper estimate; not yet confirmed by the founder)

**Context.** The planner of amendment 2 had no page. A sentence with the word scarf opened the patch repair's page, which draws ledges and cannot state a slope. And the calculation reads above both published scarf repair tests it was held against, a thin and a thick one, both hot and wet, and names another first failure: those broke in the bond or by plies coming apart. A page that only prints its load would be believed too readily.

**Options.** Put the scarf into the patch repair's page: rejected, since that page holds a panel, a hole and steps, and the scarf's answer is a load and a length by hand. Print the load with the limits folded away: rejected, since the reader who most needs them does not open a fold. A conversation of its own on the bolted joint's pattern (ADR-0236), with what is checked and what is not beside every load: chosen.

**Decision.** `/workspace/scarf` (`lib/scarf.ts`, `components/workspace/scarf-*.tsx`). Every load and length is said to be by hand calculation, then what was checked, what was not (plies coming apart, moisture and heat, cover plies, the plies' shear through their own thickness where a side is stated in plies, and any strength not stated), and, first and right under the number, that a load is an upper estimate and not the load the repair may carry, that the method was compared with only two published repairs, a thin and a thick one from one report, both cut right across and tested hot and wet, that it read above the tested load every time, that the first failure it names matched neither, that a length is therefore the least it needs and can be too short, and that an adhesive's values from dry tests at room temperature read too high for hot, wet service. Ahead of these every answer and every comparison says that no factor of safety is applied and that one in the message may be missed: the plan has no place for a factor, so "the largest load with a factor of safety of 2" is answered with the full load, and "The factor of safety is 2. Will it hold?" is worked without it, both unmarked by the checks of the plan. The line stands on every answer because nothing tells when a factor was missed; counting it is a later change. While the load reads high no line is a plain yes: a load it is worked to carry is said to be carried by what is checked, with the upper estimate in the same sentence, the ratio of the two is said to be no margin, and a scarf longer than the length worked is not said to be enough. A load is never said to be carried where a side's strength is not stated. The length a load needs is said to be the shortest on paper, with the bond's own length beside it where the two differ. Past the length where a side gives out before the bond, the page says that more length can lower the load, and a stated scarf that is longer than needed but carries less is told so. A comparison says which way its load acts. The word scarf, or a flush repair said with its slope, now opens this page from every start; a scarf told in steps, an outside patch and a bolted one keep their pages. A question of why is answered from the scarf's theory and the repair's together.

**How a sentence is read, tightened with it** (`scarf_said.py`). A temperature change's sign is read with what it is said of: "cured 60 °C hotter than it is used" is cooling, which the first form refused while it took the opposite sign, and a wrong sign can make a bond look far stronger. Where the sentence does not say plainly which way, the server asks whether it is colder or warmer in use. A repair said to be pushed is not worked as pulled. A new load with no unit is asked about, since the one it replaces may have been stated as a force on a width.

**Evidence.** `tests/scarf.test.ts`, on the engine's own reports, and `tests/browser/scarf.spec.ts`. The bolted joint's browser tests were in no run list, so they ran nowhere; both are listed now. No real model has read the planner's instructions yet.

## Amendment 4, 2026-12-27 (the cautions of the page are in the calculation's own answer too; not yet confirmed by the founder)

**Context.** The page of amendment 3 says beside every load that no factor of safety is applied and that the load is an upper estimate. The engine's report did not: a program that reads the answer from the API, or a row of a comparison, got a load with neither said.

**Options.** Leave it to each reader: rejected, since the reader who most needs it is the one with no page. A field of its own for the two: rejected, since a reader who does not know the field misses it, and every reader of the report has the list of what was not checked. The first two lines of that list: chosen.

**Decision.** `not_checked` opens with the factor of safety, and, wherever a load is worked, with how the load read against the two published repairs. The page says both already, first and in full, so it leaves these two lines out of its own lists (`notChecked` in `lib/scarf.ts`). No number moves.

**Evidence.** `engine/tests/test_scarf.py` (a report, a searched length, a comparison's rows and an answer with no strength), and `tests/scarf.test.ts` (each is said once on the page).

## Amendment 5, 2026-12-27 (a stated factor of safety is counted on the load; not yet confirmed by the founder)

**Context.** Amendment 3 had no place for a factor of safety. "The largest load with a factor of safety of 2" was answered with the full load, and the page could only say on every answer that a factor may have been missed.

**Options.** Keep the line and count nothing: rejected, since the engineer then divides by hand what was asked for. Multiply the load by the factor in the plan: rejected, since the load on the page would no longer be the one stated, and the bond's stress would be shown at a load nobody gave. Divide the strengths by it: rejected, since a temperature change strains the bond too and is not a load. A value of the scarf, `safety.factor`, that the engine holds against the load alone, as a bolted joint (ADR-0236 amendment 7) and a bonded one (ADR-0184 amendment 50) do: chosen.

**Decision, the calculation.** With a factor stated, `scarf_report` gives the load the factor allows (`allows`, what the repair carries over the factor), the margin of safety with the factor in it (`margin`) and whether the factor is kept (`kept`), for the repair, and for the bond's elastic limit and its failure. `kept` is empty where a side's strength is not stated. A length asked for carries the load times the factor. A temperature change is not multiplied. What the repair carries, what fails first and the stress along the bond stay those of the load stated. A factor of 1 is no factor; one below 1 or above 20 is refused.

**Decision, the sentence.** `scarf_factor.py`. A number is a factor only where the sentence calls it one: by name, as a margin of safety, or as a multiple of or a percentage over the load. One that the plan leaves out is asked of the model once more, then named under the answer as not counted. A load said to have the factor in it already is not multiplied again. Where the words can be read both ways, "the factored load, SF 1.5, is 700 N/mm", a plan may count the factor, which errs on the safe side, or leave it out, and then it is named; a repair that is to have a factor ("a repair that has a factor of safety of 1.5") counts it. "50 % in hand" can be read two ways and a knock-down is on a strength: both are named, neither is counted. "Factored by 1.5" and "multiplied by 1.5" are a factor on the load where a load is what stands nearest before them in their part of the sentence. Said of a strength, a modulus or a size they are none, and the number is named where the plan worked no value with it; where it cannot be told, the plan may count it or leave it out, and then it is named. The factor stays with the scarf for the next message, and a scarf stated anew ends it, which the page says.

**Decision, the page.** Every answer and every comparison says which factor it was worked with, or that none is counted and how to state one. With a factor the load it allows leads, and "no" is said by `kept`, never by the load alone. While a part of the message that may be a factor is not counted, no answer says that the load is kept. No margin is given where a side's strength is not stated, and where no length keeps the factor that is the answer, and the bond's own length does not lead. A comparison names every value the load is not carried with, a factor of 1 too, and every value no length looked at carries. The load is given as a number there only where it is the same in every row: a stress over a laminate whose thickness is compared is another load in each. The limits of amendment 3 stay on every answer: the load is an upper estimate, and a margin worked from it is said not to be relied on.

**Evidence.** `engine/tests/test_scarf_safety.py`, against numbers worked by hand for two alike sides and by tapered bars joined by springs, outside the engine, for unlike sides with a temperature change; `api/tests/test_scarf_factor.py`, with plans written by hand; `tests/scarf.test.ts` and `tests/browser/scarf.spec.ts`. No real model has read the new instructions yet; three questions with a factor are in `tests/assistant-questions/scarf.json`.

## Amendment 6, 2026-12-27 (every number of a message is found in a value its plan uses, or is named; not yet confirmed by the founder)

**Context.** A strength the message lowers ("factored by 0.8", "knocked down to 80 %", "reduced by 20 %") that the plan stated as it stood gave a load that read high. Amendment 5 named it for some of these words, and never where the same number was worked into another strength.

**Options.** A longer list of the words that lower a strength: rejected, since the next wording is missed in silence. The accounting a bolted joint has (ADR-0236 amendment 7), each number matched to one value by its size alone: rejected as it is, since a scarf's bare numbers are often alike, a strain of 0.2 and a factor of 0.2. Every number found in a value the plan uses, a number put on another found by what the value comes to: chosen.

**Decision.** `scarf_unused.py`. A value with a unit is used where the plan states it or works from it. A number put on a value is used where the plan's value is that much of one the message writes, so 80 %, 0.8, 4/5 and "20 % less" are one thing, and a number worked in the wrong way round is not used. The input the message names has to be the one it is worked into: two numbers need two workings, and strengths named as a whole need it in each. A bare number is used by one value. What is left is listed under the answer in the engineer's words as not used. It has a reason of its own, since a factor of safety stated later does not settle a strength that is too high. Nothing is refused, and no value is added or changed.

**It stays said.** An answer after the first is a case of its own: a factor of safety stated in the next message was counted over the strength that had not been lowered, and nothing said so. So what is left out is kept with the conversation and is the first line of every later answer and comparison, whose lead starts "Without part of what you wrote" and gives no yes and no margin. The server says beside each such part what the scarf's values have to be, by path, for the number to be used (`needs`), and only where the words and the values leave one reading. It ends when the scarf has those values, when the scarf is stated anew, or when the engineer says "leave it out". A factor of safety ends only a number above 1 that is put on nothing named, and only if it is that number. Rejected: ending it with any later value, since a slope or a factor stated next lowers no strength; and refusing to answer until it is settled, since the load without it is still of use when it is said to be that.

**Limits.** Two values alike in size and unit are not told apart. A strength lowered in words with no number ("use reduced strengths") is not found. Where a number can be the laminate's or the adhesive's, or a side is a library ply, nothing is said of what it needs, so only the scarf stated anew or the engineer's word ends it.

**Evidence.** `api/tests/test_scarf_unused.py`: eleven wordings, each left out and each worked in, with plans written by hand; and five messages of the question bank of which nothing is named; and what each left-out number needs, in both unit systems and on a scarf that stands. `tests/scarf.test.ts`: the line through a factor of safety, a new slope and a question, and its three ends. No real model has been tried on it yet; a question with a lowered strength is in `tests/assistant-questions/scarf.json`.
