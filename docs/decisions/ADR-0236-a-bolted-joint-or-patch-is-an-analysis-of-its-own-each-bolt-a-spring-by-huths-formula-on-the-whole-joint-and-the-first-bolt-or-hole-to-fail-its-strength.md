# ADR-0236: A bolted joint or patch is an analysis of its own: each bolt a spring by Huth's formula on the whole joint, and the first bolt or hole to fail its strength

- Status: Proposed; a joint's stiffness matrix, its loads on half of it, what would make it stronger and a layout designed by the rules since amendment 1; a value said of all of it, or of the patch by the skin, is taken as said since amendment 2; only what the answer turns on is asked for since amendment 3; one size is found from the load since amendment 4; what is not checked is said with the load, a total force stays one, and each plate may have an end distance of its own since amendment 5; a relief is a composite's and goes with a stated Kte, a hole follows its bolt, and a design carries a total force since amendment 6; a question of another joint than the one worked is not answered from it since amendment 13; the width comes from the spacing and the sides, and every yes says what it stands on, since amendment 14; another width in a later message is asked about since amendment 15
- Date: 2026-12-24
- Decided by: Founder, 2026-12-24 ("yes to all", on the brief that asks for one row of bolts, several rows, a bolted patch with design-rule checks, and all of it in the chat). The table, the formulas and what is left out are the drafter's; that the whole-joint loads lead and the half-joint method stands second is the project coordinator's word of the same day, easily changed | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), `engine/src/anisotropy_engine/bolted.py`, `engine/tests/test_bolted.py`, `engine/docs/theory.md` Section 19
- Area: engine, api, assistant, website
- Index: A bolted joint or patch is an analysis of its own: each bolt a spring by Huth's formula on the whole joint, with the half-joint method beside it, and the first bolt or hole to fail its strength (proposed; its stiffness matrix, its loads on half of it, what would make it stronger and a layout designed by the rules, amendment 1; a value said of all of it, and a patch like the skin, amendment 2; only what the answer turns on is asked for, amendment 3; one size found from the load, amendment 4; what is not checked is said with the load, a total force stays one, and an end distance for each plate, amendment 5; a relief beside a stated Kte, a hole that follows its bolt and a design for a total force, amendment 6; bolt sizes read by name, values held to the words beside them and values not used listed, amendment 7; a question of another joint is not answered from the one worked, amendment 13; the width from the spacing and the sides, and a yes that says what it stands on, amendment 14; another width in a later message is asked about, amendment 15)

## Context

- A joint held by bolts, or a patch bolted over a hole, could not be stated in the product. It was the largest gap among the repair problems tried in December 2026.
- A bonded joint is an analysis of its own (ADR-0184). A bolted one shares its plates and its load with it and nothing else: no adhesive, no steps, and strengths a bonded joint does not have.
- Out of the brief: bolts and adhesive sharing the load, fatigue, and full 3D contact at the bolts.

## Options considered

1. **More values in the bonded joint's table.** Rejected: the two have few values in common, every rule of the bonded table would need an exception, and the words given to the assistant would grow for both.
2. **A table and a calculation of their own (chosen)**, reached by the same way of working: the words a sentence states are checked by the server, the engine works the numbers, a value left out is asked for.
3. **Bolts' loads by a finite element model.** Not now: the published hand method agrees with the measured loads, and it answers at once.

How stiff a bolt is, in several rows:

1. **Huth's formula on the whole joint (chosen, leads).** Within 5 % of the end bolts' loads NACA measured in three joints (TN 1051).
2. **The half-joint method**, the same formula on half the middle plate and one outer plate. 4 to 9 % above the same measurements, so on the safe side for the end bolts. It is taught and used, so it stands beside the first in double shear, by its name, and leads where the engineer states it.
3. **NACA's own formula** (TN 1051). The best on its own tests, but for steel bolts in aluminium alone. An engineer can state a bolt's stiffness.

The stress concentration at a loaded hole, where none is stated:

1. **NASA CR-144899's formula (chosen)**, printed there and in CR-3711, with the plate's end in it.
2. **W/d + d/W**, worked where the engineer asks for it.
3. **A composite's relief** of the elastic value (1 + C (Kte - 1)): worked where C is stated. C is a laminate's own, so it is not assumed; without it the net section is on the safe side, and the answer says so.

## Decision

- **The table** (`anisotropy_engine.bolted`): the shear, single or double; the inner and the outer member, each a thickness and, where stated, a modulus, its strengths in tension, bearing and in-plane shear, its own Kte and whether it is metal or composite; the bolt's diameter, its hole's, modulus, shear strength or stiffness; the spacing across the load or the width, the distances to the end and the side; the rows, each its bolts and the spacing to the next; the load.
- **The answer** (`bolted_report`): the failure load per width, and in all where the width is stated, with what fails first and where; every other check's load; each row's share, the load on one bolt and the stresses at its holes; the layout beside the published design rules; what was assumed and what was not checked.
- **A strength is asked for, never assumed.** Without one its check is left out and named. Single or double shear, the sizes and, in several rows, the moduli are needed before anything is worked.
- **The first bolt or hole to fail ends the joint.** Metal plates that yield even the bolts' loads out; a composite does not (MIL-HDBK-17-3F, volume 3, 6.3.2.3), so it is not counted for either.
- **A bolted patch** is the strip through the middle of the hole, one side of it worked as a joint with the skin as its inner member. The answer says that no published test of a bolted patch stands behind it.
- **Per bolt and per width, hole and bolt** are kept apart in the table, the answer and its words: a load on one bolt is never given without saying so, and a size in bolt diameters is multiplied out by the engine.
- **Slices.** 1, this record: the engine. 2, the API, the assistant's words and the conversation: the answer, the drawing and the bolts' loads as a graph.

## As built, 2026-12-24 (slice 2, the API and the conversation)

- **The plan.** `bolted_planner.py` with three tools (`tool_groups/bolted.py`: describe, answer, compare) reads a sentence into the table's values, each quoted from the sentence; the engine writes the table. `POST /v1/workspace/bolted-plans` plans, and `/{plan_id}/approve` makes the changes, works the joint and carries every step at once, so the page reports none. A joint with a value missing comes back with its names and one question, and nothing half-stated is kept. Migration 0042 lets a plan and a conversation be about a bolted joint.
- **The page.** `/workspace/bolted` is a conversation alone (`components/workspace/bolted-*.tsx`, `lib/bolted.ts`): asking is the approval, as in the bonded joint's (ADR-0184 amendment 31). It has no CAD or FEA view, since the hand calculation has no model to show; each answer carries its own drawing instead.
- **The answer.** The load it fails at and by what comes first; the joint is drawn from its side and from above with its rows numbered; several rows show a bar for the load on each bolt with the half-joint method as a line across it, one row a bar for each way of failing. The values, every row, the design rules and the assumptions fold under it. What can be asked next is answered from the same report, with no model.
- **Said beside the number, never folded:** that a metal's tension across the holes counts the full elastic stress concentration and so reads low, and that no published test of a bolted patch stands behind a patch's answer.
- **The way there.** A bolted joint's, patch's or repair's words, rows of bolts, and plates bolted together open it from the start, FEA and CAD (`readBolted`), before a bonded repair's words are read. A bracket's, a wing's or a coupon's bolts do not.
- **Its questions** are in `tests/assistant-questions/bolted.json`; the real model has not been asked them yet.

- **After the first whole problems were typed in (2026-12-25).** One bolt, or bolts in one line along the load, is read as one across, and where the width is stated only the bolts in each row are asked for. An open design part beside parts that can be worked is listed as not read; it is asked back about only where it is all that is asked. A strength said to equal another is stated with that number. A joint in double shear also gives its load on half of it, since a hand calculation often works half. How to lower a bolt's load, with no value to try, is answered in words from the theory pages.

## Why (evidence)

- `cd engine && uv run pytest -q tests/test_bolted.py`: 40 passed.
- One row: eleven of NASA CR-144899's single-bolt tests (https://ntrs.nasa.gov/citations/19770008495, table II), three widths, all fail the way the calculation says and within 9 % of its load. The laminate's strength is the report's own, the relief 0.26 another programme's (CR-3711, https://ntrs.nasa.gov/citations/19870001542), the bearing strength the mean of the widest specimens'.
- Several rows: NACA TN 1051 (https://ntrs.nasa.gov/citations/19930081668), its five-bolt example within 0.002 of the load and its measured end bolts within 5 %. AIAA 2004-1703 (https://ntrs.nasa.gov/citations/20040070823), its three- and four-bolt joints within 0.035 of the load.
- Huth's constants: Altair Inspire's documentation of the method; the original paper (1986) was not read. UNVERIFIED against it.
- Design rules: MIL-HDBK-17-3F, volume 3, 8.3.4.3.4 and 12.3.1.2 rule C-23; NASA CR-3710 for the bolt's diameter.
- A bolted patch: no evidence yet. The one public test found (NASA, https://ntrs.nasa.gov/citations/20140010013) failed away from its patch, in a stiffened panel.

## Consequences

- Bolted joints and patches can be answered in the chat, at once and with no solver.
- A joint in single shear bends, and that is left out and said. It lowers the real strength.
- A laminate is stated by its modulus and strengths, not by its plies.

## How we will know it was wrong

- A published joint of this kind whose bolt loads are more than 10 % from ours, or that fails in another way than the one named.
- A published bolted patch that fails below the load given.

## Amendment 1, 2026-12-25 (the stiffness matrix, half of the joint, what makes it stronger, and a layout left open)

**Context.** Whole engineering problems on bolted joints were asked of the real model on the site. No value it gave was wrong. What it left out was: the joint's stiffness matrix and the movements at each row; the loads counted on half of a joint in double shear, which it gave beside the whole joint's instead of first; how to change the joint so that its outer bolts carry less; and a patch whose rows, spacings and size were for the answer to choose, for which it asked the engineer for the rows.

**Options.** For what makes a joint stronger: (1) a rule of thumb in words, rejected, it gives no size of the gain and is not always so; (2) the slope of the answer with each input, rejected, a number of rows has none and a slope says nothing of where another way of failing takes over; (3) each input tried at values that a designer would try, each a whole joint worked anew (chosen). For an open layout: (1) an optimizer over continuous sizes, rejected, rows and bolts are whole numbers and the design rules fix the sizes at once; (2) every layout at the rules' least distances worked and the best taken (chosen).

**Decision.**

- **The stiffness matrix** (`stiffness_matrix`, up to 8 rows) is in the answer with the movement of each plate at each row, reduced by the point held: the plate the load leaves through at its last row, or the first row of the other where the sentence says so. The loads it gives are the ones the answer had.
- **Half of the joint.** Where the sentence counts its loads on half of a joint in double shear, the answer leads with those, by the half-joint method unless another is asked for, and the whole joint's load stands beside.
- **Bearing of a metal** whose bearing strength is not stated is checked at its strength in tension, and said to be. It is on the safe side: metals bear at more. The rule that a strength is never assumed stands for composites and for every other strength.
- **What would make it stronger** (`improve_bolted`): each input at 1.5 times and at 1/1.5 of its value, a row and a bolt more and fewer, ranked by the load it fails at or the load on the most loaded bolt. A change that breaks a design rule is shown and not proposed. The card has the best change first, bars for every input, and the whole table folded.
- **An open layout** (`design_bolted`): the rows, the bolts across and the distances by the rules, over the materials and thicknesses the sentence offers. A patch said to be of the skin's own material takes the skin's values, and the answer says so. A plate's strength or a modulus left out is still asked for. Where a load is asked for and no more is said, the lightest layout that carries it is chosen; otherwise the one with the least material among the strongest.
- **The layout chosen is the joint of the conversation**, so every later question is of it.

**Evidence.** `engine/tests/test_bolted.py`, `engine/tests/test_bolted_design.py`, `api/tests/test_bolted_planner.py` and `tests/bolted.test.ts`, with values made up for them. The matrix's bolt loads are the springs'. The plans the real model had written stand under these rules, and hold every part asked for. Three questions of our own were added to the bank. The real model has not been asked them yet.

## Amendment 2, 2026-12-25 (a value said of all of it, and a patch said to be like the skin)

**Context.** The real model was asked the questions of amendment 1. Nine of eleven came out right. Two plans looked right, and once approved the page asked for what the sentence had given: the bolts' modulus after "205 GPa all", and the patch's strengths after "the patch is aluminium like the skin". The first also said that it left out a question its own step asks.

**Options.** (1) More words in the planner's instructions: rejected, they are paid for with every request, and the model had read the sentences rightly. (2) The server states what the sentence says of one part by another, and shows it in the step before the approval (chosen).

**Decision.**

- **A modulus said of all of it** ("205 GPa all", "all steel, 205 GPa", "207 GPa throughout") is the bolts' too. It is not where the sentence says it of the plates, names another material, or names the plates' material and not the bolts'. The bolts' modulus is then asked for as before.
- **A patch or an outer plate said to be like the skin**, of the same alloy or of the skin's own material, has the skin's modulus and strengths where none of its own is stated. Of several materials on offer only the one with no value of its own takes them. "Of the same thickness", "not like the skin", and the same said of the bolts do not count.
- **The design's step** names the thicknesses and the bolts it chooses from.
- **A question that a step's own question asks** is not named as left out.

**Evidence.** `api/tests/test_bolted_planner.py` carries each plan out to its answer, with values made up for it. The two plans the real model wrote now give their answers with nothing asked for. The plans it had written before stand as they did.

## Amendment 3, 2026-12-26 (only what the answer turns on is asked for; not yet confirmed by the founder)

**Context.** The engine worked a joint only when it was stated whole. A check of one plate's bearing was asked for the other plate, a joint whose bolt loads were given for every modulus and spacing, and one whose bolts "share the load equally" for a bolt stiffness that changes nothing. The answer's first line gave the largest stress at a hole whatever stress was asked for.

**Options.** (1) A small calculation for each partial question. Rejected: each would be a second place for the same checks. (2) The one calculation, on what is stated, with what it cannot reach named (chosen).

**Decision.**

- **What is missing** (`bolted_missing`) is found from the checks that the stated strengths, loads and sharing call for. One plate may be stated alone; the other is named as not checked. Single or double shear is needed only where a bolt's strength or a stiffness is.
- **The bolts' loads** may be stated row by row, as a force on each bolt or as a share, or be said to be equal. Equal sharing is only used where the engineer says it. The answer then says that by their stiffness the end rows carry more.
- **Loads and shares stated belong to the joint they were stated of.** When its spacing, its width or its size changes, the load on the joint stays and each row keeps its share. That load is a force where the whole joint is known, by its width or by two bolts or more across it, so a narrower strap carries the same kN. Of a spacing alone it is a load per unit width, so bolts set wider carry more each. Another number of rows, or of bolts in one row alone, is another joint: one row takes the whole load, and several need their stiffness.
- **A bolt's load on half** of a double shear joint is the force on the one plane there. It is not halved again.
- **What was not stated is said**: that no width is, or that the number of bolts in a row is not and one is taken.
- **With no width** every load is a total force, and what needs a width is left out.
- **The net section's plain average** is worked where it is asked for, and for a metal with no distance to the plate's end stated. For a metal whose hole raises the stress, the failure load is still the one with the full elastic concentration, and beside it stands the load with the stress spread evenly between the holes.
- **The bolt's shear stress** is given wherever single or double shear is stated.
- **The answer leads with what the question names**: the bearing, the net section, the bolt's shear, every row, the margin, a yes or a no.
- **Counts of one** and threads are read as an engineer writes them: "an 8 mm pin", "one in each row", "M8".

**Evidence.** `engine/tests/test_bolted.py` (closed forms, for one plate, stated loads and shares, equal sharing, the plain average), `api/tests/test_bolted_planner.py`, `tests/bolted.test.ts`. The answers to every earlier test are unchanged. Two questions of our own were added to the bank; the real model has not been asked them yet.

## Amendment 4, 2026-12-26 (one size found from the load; not yet confirmed by the founder)

**Context.** "How close together must the bolts be?", "how many do I need?" and "how thick does the lug have to be?" ask for a value that the joint cannot be worked without. The page asked for it back, or needed values to try.

**Options.** (1) The closed form of each case. Rejected: which way of failing decides changes with the size itself. (2) The whole joint worked again at trial sizes until it just carries the load (chosen).

**Decision.**

- `size_bolted` finds the least thickness, bolt diameter, distance to the end, number of bolts or number of rows that carries the load stated, and the largest spacing across the load that does. Every size of the range is tried first, as a size may be held from both sides: a bolt too thin shears, and one too wide leaves too little plate between the holes. The answer then says where the joint fails again, and a stated size beyond that is not called enough. Each trial is a whole joint, so what decides the size may change on the way and is said.
- A spacing over a stated width is also given as a whole number of bolts, each number worked as a joint of its own. Where none carries the load, the answer says that.
- The answer to a size says what is not checked and what that needs, and holds the assumptions of the joint it was found on.
- A size is closed in on to ten figures; a count is tried one by one. The joint a little to each side is in the answer's table.
- A size that was not stated becomes the joint's. One that was stated stays, and the answer says whether it is enough.
- Where no size carries the load, the answer says the most it reaches and by what. Where no load is stated, the load is asked for.
- How many bolts, with no rows stated, are bolts that share the load equally, and the answer says so.
- The model names the input and nothing else: a comparison with the one value `needed`.

**Evidence.** `engine/tests/test_bolted.py` (closed forms of bolt shear, bearing and the net section), `api/tests/test_bolted_planner.py`, `tests/bolted.test.ts`.

## Amendment 5, 2026-12-26 (a load is never given as safe while tear-out is not checked; the founder said go to the fixes, the choices below are not yet confirmed by the founder)

**Context.** A search for wrong answers found four that read too strong or were wrong. (1) With holes close to the plate's end and no shear strength stated, the answer gave the load of the next way of failing as the failure load, and named shear-out only in a folded list; with a shear strength stated the same joint failed at about a third of that load. (2) A total force was divided by the width when it was stated, so it shrank with a narrower width in the next message. (3) A total force with no width was put on one spacing between bolts and not on all the bolts counted. (4) Two plates with different end distances could not be told: one number was kept for both.

**Options.** For a check that a missing value prevents:

1. Give no load until the shear strength is stated. Rejected: a joint with ordinary end distances would lose a right answer.
2. Assume a shear strength from the strength in tension. Rejected: a strength is never made up (ADR-0003).
3. Give the load as the most the joint can carry, say in the main answer what is not checked and ask for it, except where the layout keeps shear-out from coming first (chosen).

For the total force: keep it as it was stated (chosen), or ask for a width each time. Rejected: the force is known, and one more question is not needed.

**Decision.**

- **At most.** Where a way of failing cannot be checked, the answer reads "fails at no more than", its second line says what is not checked, and the details say under which strength or end distance the joint fails at less, and which one carries the load stated. "Does it hold?" is not answered with a yes, and a margin of safety is "at most". A no stands: what is checked already fails.
- **Kept from coming first.** Shear-out with no shear strength stated is counted as kept where every hole has as much of the plate behind it as a hole at the design rule's distance (2 D in metals, 3 D in composites), and the shear strength needed is no more than half of a metal's strength in tension, or 50 MPa in a composite or a plate of no stated material: a laminate of 0 and 90 degree plies has little more than one ply's. The load then stands, and one line still says that shear-out is not checked and under which strength it would come first. Both limits decide what is said and enter no load.
- **At the side.** A hole nearer the plate's side than the rule and than half the width for each bolt is said the same way: breaking out at the side is not worked. A distance to the side no larger than the hole's radius is refused.
- **A total force stays a force** in the table (`applied.force`). The load per unit width follows from the joint's width as it stands, or from the spacing times the bolts counted across. Where neither is stated, the answer says that one line of bolts carries the whole force. A force stated on each strip of the width ("30 kN on every 100 mm"), or on a width that is not the joint's, is a load per unit width. Where the sentence is not plain about which of the two its width is ("30 kN on a strip of 100 mm"), the width is kept beside the force (`applied.strip`): both readings are one load at that width. Once the joint has another width, by its own number or by its bolts, they are not, and the answer asks which it is. No list of wordings decides it: code settles only the plain ones, the model may say it (`applied.width_is`), and the rest is asked. Words of the next message answer it only where the question stands open and the sentence is nothing but the answer. The joint's own width is never taken as a strip's: that is the one kept with the force, or it is asked for. Joints under one total force are compared, ranked and sized by the force they fail at, and the spacing one line of bolts needs is then a least and not a most.
- **Each plate's own end distance** is `members.<plate>.edge_distance`; one stated for the joint afterwards is both plates'. The stress concentration, the shear-out, the design rule, a patch's length and the drawing use it.
- **Every other answer** that names a failure load says the same: values compared, what makes it stronger, a size found and a layout designed. A size for the distance to the end asks for the shear strength, as nothing else depends on it. Bolt loads and stresses at that load do not call it the one the joint fails at. A size found says where, past it, the joint fails again.
- **Staggered rows** nearer than a hole's diameter have no hole behind another: the plate each hole can shear out runs to the next row that is farther than that, or to the end.

**Evidence.** `engine/tests/test_bolted.py` (closed forms of shear-out for each plate's own end, the strength that carries the load, the force at three widths, the layouts that keep shear-out from coming first), `api/tests/test_bolted_planner.py` (`ends`), `tests/bolted.test.ts` (the sentences), one question in the bank. The failure loads of the earlier tests are unchanged; two of them expected a force turned into a load per unit width and now expect the force.

## Amendment 6, 2026-12-26 (a relief beside a stated Kte, a hole that follows its bolt, a design for a total force, strengths no material has; not yet confirmed by the founder)

**Context.** The same search for wrong answers found four more. (1) A composite's relief C was dropped where Kte was stated as a number, while the answer said it was used, and a metal plate beside the composite was relieved too. (2) Another bolt diameter kept the old hole, so "6, 8 or 10 mm bolts?" changed nothing or was refused. (3) A total force an open layout has to carry was refused, or ignored where it was told with the joint. (4) A strength of 640 GPa was worked as it stood, so the bolts never failed.

**Options.** For a bolt changed in a stated hole: (a) keep the hole and say so; rejected: two bolts are then compared in the fit of one; (b) ask for each hole; rejected: one more question for each size; (c) keep the clearance unless the sentence uses one of a list of phrases for holes that stay; rejected in the solver review: a list always misses some, and a hole then taken too small gives a load too high; (d) the model says in the plan whether the holes stay, and where that is not said both are worked and the weaker is the answer (chosen). For a strength out of range: (a) take the unit it must have meant; rejected: a value is never changed (ADR-0003); (b) ask for it again (chosen).

**Decision.**

- **The relief** $`K_{tc} = 1 + C (K_{te} - 1)`$ is taken from a stated $`K_{te}`$ as from the formula's. It is the composite plate's alone; where no plate is said to be a composite, it is that of every plate not said to be metal. The answer names the plates that have it and those that do not, and gives a stated $`K_{te}`$ beside the value it is used as.
- **Another bolt goes in the holes there are or in new ones** with the clearance the first had (`bolt.holes`: kept, new or open). What the model says of the holes stands only on words about holes, and new ones never where the sentence says none is drilled. Where nothing says which, both are worked, the weaker is the answer, and the answer names the hole used and the load in the other. With the full stress concentration the weaker may be either. Where the two carry the same load, or no strength is stated, each stress is the higher of the two and each strength asked for is the one that does for both; a load below which something not checked decides is always worked for both. A bolt that does not go in the holes there are has new ones. A bolt found from the load, a layout designed and a trial of what helps have new holes and say so; a bolt found also gets its load in the holes there are.
- **An open layout's load** may be a total force (`design.force`). Where the design states no load and the joint has one, that is what it has to carry; that the loads are counted on half of the joint is no load.
- **A strength above 10 GPa, a metal plate's strength in tension above 2.8 GPa, or a modulus outside 0.1 to 1500 GPa,** is asked for again, with what was read.
- **A plate not said to be metal** whose net section decides the load at the formula's full value has that said in the answer: a composite relieves part of it.

**Evidence.** `engine/tests/test_bolted.py` and `test_bolted_design.py` (closed forms), `api/tests/test_bolted_planner.py` (`holes`, `force`), `tests/bolted.test.ts`, two questions in the bank. No earlier test's number changed.

## Amendment 7, 2026-12-26 (what the words beside a number say it is; not yet confirmed by the founder)

**Context.** The same search found answers that were wrong because the message was read wrongly. (1) "M8", "1/4-20", "quarter inch" and `1/4"` were not read as a bolt's size, or were read as another number. (2) A plan could put a value the message writes under the wrong name and pass every check, because the checks asked only that the number is written there: a load on each bolt as the whole joint's, a hole's diameter as the bolt's, a clear distance as a spacing, bearing and tension exchanged, "3 rows of 4" turned round. (3) A push, or a load to the side of the bolts, was answered as a pull through their centre. (4) A value the message gives and no step uses, such as a factor of safety, was dropped with nothing said.

**Options.** For a value under the wrong name: (a) more instructions to the model alone; rejected: nothing then holds a wrong plan back; (b) have code move the value to the right name; rejected: code would then guess what the engineer means; (c) code compares the words right beside the number with the name it was given, and sends the plan back with the reason where every place that writes the number says otherwise (chosen). For a value not used: (a) refuse the plan; rejected: most are only remarks; (b) list it with the answer (chosen).

**Decision.**

- **Sizes by name.** An inch fastener's name, a size in words and an inch mark become the size in inches before the model reads the message, and the checks read the same text. A metric thread is its diameter whatever follows it ("M8 x 1.25"). What may mean two things ("three quarter inch bolts") stays as written.
- **Values held to the words beside them** (`bolted_words.misread`). It judges only where the words are plain, and never changes a value: the model gets its one more try with the reason, and the engineer is asked if that fails too.
- **A push or a load to the side** is asked back about before anything is worked (`not_worked`). An answer of "work it as a pull instead" settles it.
- **A value nothing used** is listed beside the answer: "not used in this answer", or "taken as what the joint already has" where the joint holds the same value and no step states it anew.
- **A factor of safety is a value of the joint** (`[safety] factor`, the path `safety.factor`), by whatever name the message gives it. The model states it once, and it stays with the joint from one question to the next until it is taken off (1) or the joint is a new one. The load, the strengths and every stress stay as stated, as on the other pages (ADR-0099 amendment 12, ADR-0172 amendment 12). The engine gives the margin with the factor beside the margin without it, whether the factor is kept, and the load it allows; the strengths a load needs, a size found (amendment 4) and a design's load (amendment 6) are for the load times the factor. A factor kept exactly is kept: the comparison allows for the last digits of a sum, 1 part in 10⁸. A plan that works the factor into a load or a strength is sent back (`bolted_words._factored`), as it might then count twice.
- **There is no plain yes.** An answer that says a load is carried opens with what it was worked with: "With the factor of safety of 1.5, it carries your 25,000 N", or "With no factor of safety applied, it carries ...". Every margin, size and design says the same. So a factor the reading missed shows as missing, whatever words it stood in. A "no" stays plain.
- **Every number of the message has to be used** (`left_over`). Each number, in figures or in words, as a fraction, a percentage or "double", has to be used up by its place by one value the plan states from it. Whatever is left is named beside the answer, whether or not anyone can say what it is, and the answer then gives the margin and no word on whether the load is carried. That the joint already holds the same value accounts for nothing, as the message may mean something else by it. A factor or a margin named with no number counts as left too, unless one is counted.
- **A number is let off only where the words name what it is and the joint has just that**: how many plates, rows or bolts there are; a name of a known kind (M8, 7075-T6, grade 8.8, a layup) or one right before the part it names; a load where it is the subject of what it is ("The 20 kN is the limit load") or stands in the question right after what the joint is asked to do ("does it hold 20 kN?"), as beside any other words another part may bring it. A bare number may raise a load and never lower it.
- **What was left stays open for the answers after it**: a factor of safety its words name for the joint, or a number that may be one ("we want 1.5 on it"), until that very factor is stated; a margin with no number, until a factor is; all else until a new joint, as a width stated later settles no thickness, and a factor stated later no strength the message lowered ("reduced by 20 %", "a knock-down of 0.8"), which would stay as high as it was (`settled_by`). A named factor beside another one, named or counted, and one whose part has a word a factor of the whole joint is not asked for in ("a material safety factor of 1.25", "1.25 for heat", "another safety factor") are left with all else. Another factor settles none of them, since what a factor is of may stand in the next sentence; the price is a line that stays when a missed 1.5 is replaced by 2. Each has its own end, so that a factor stated later settles no value left beside it, and the answer says what settles it. A factor the model stated on its first try and left out on its second is left too.
- **The line that a safety factor may be missed stays on every card** (`FACTOR_MISSED`, the founder's choice of 2026-12-27), beside what an answer names itself. It goes in a change of its own, once wordings nobody here has seen show that it is not needed.
- **The words round a factor never keep the model from stating it**: any number the message writes may be it, also as a percentage said to be put on the load ("50 % more" is 1.5, "200 % more" and a margin of 2 are 3) or as a working ("= 1.5 * 1.3", "= 1 / 0.7"). A percentage taken off a strength is not one put on the load, and is sent back. 1 takes the factor off only where words right beside "factor" or "safety" say so.
- **How many bolts carry a total load** needs no load per unit width: the total is kept as a force (amendment 5).

**Evidence.** `api/tests/test_bolted_words.py`: each case is one a hand-written plan passed with before; and as many sentences whose words speak against nothing, which pass as before. `tests/proposals.test.ts`. One question in the bank. The paid check of 2026-12-27 found the factor of safety put into the load, and with it that a joint with a margin of 0.2 beside a stated factor of 1.5 would have been answered with a yes: `tests/bolted.test.ts` holds both.

**What was tried first and dropped.** The page read the factor from the words not used and divided the engine's margin by it. The solver review of 2026-12-27 found six ways to a plain yes with the factor not kept: wordings the pattern did not know ("FoS = 1.5", "should be 1.5", "two"), a factor equal to a count, two questions in one message, two factors, and the next message, by which time the factor was gone; and a factor counted twice after a size, or kept exactly and answered with a no. A list of wordings cannot be made complete, so the model states the factor and the engine works it. Two more looks found new wordings each time the page or the server still decided by a list what may be a factor ("we want 2 on it", "two thirds of its strength", a second factor smaller than the first, a number the plates already had). Hence the rule above, which asks only whether a number was used. Its price is a missing yes beside an odd number, with the margin still there. A fourth look found numbers let off that rule by their value or the letters near them (1, 100 %, "FF2", a figure inside another). These are closed, and as no reading of free text can be shown complete, the yes itself now says which factor it was worked with. `engine/tests/test_bolted.py` holds that the margin with the factor is the margin of the same joint under that many times the load, and that no other number moves; `api/tests/test_bolted_words.py` holds each wording, stated and left out.

**How we will know it was wrong.** A right plan is sent back because of a wording taken too strictly: the bank's paid check and the plans kept from earlier runs show it.

## Amendment 13, 2026-12-27 (a question of another bolted joint than the one worked is not answered from it; asked for by the founder's rule that a serious fault is fixed before anything else)

**Context.** With a joint on the page, "what load does it fail at if the straps are steel?" may be planned as an answer alone. The page then gave the load of the joint already worked, with nothing to say that its straps are aluminium. Amendment 7 lists a number that no step uses, but a change said in words ("steel", "single shear", "thinner straps", "hot and wet") has no number to list. On the plans tried by hand, most questions of another joint got the first joint's load. It is a wrong number shown as right, the most serious kind of fault.

**Options.** (1) Tell the model to state the change. Rejected as the only guard: nothing holds back a plan that does not. (2) List the words not used under the answer. Rejected: the load of the wrong joint still leads. (3) Have code make the change. Rejected: code would guess a size or a strength. (4) Chosen: the page reads the question itself, and gives no number where it names a joint other than the one worked, as the bonded joint's page does (ADR-0184 amendments 55 and 56).

**Decision.**

- **When it looks** (`components/workspace/bolted-chat.tsx`). A joint is on the page, and the plan only answers. It looks before anything is worked. Where the plan also states values and the joint comes out the same, it looks before the answer is shown. A message that states a whole joint, changes one, compares, designs or asks what would help is not held back: its answer is worked for what it says. Nor is a question of what the calculation leaves out.
- **What it reads** (`lib/bolted-other-case.ts`). Each number is set beside the quantity it is said of and compared with the joint's own. Each material is compared with that of the part it is said of, also from the messages the joint was stated and changed with, because the table holds only "metal" or "composite". Single and double shear, a push, another kind of load, the air, glue, a part taken away, "thinner" and their like are read as words. So is another number of bolts or rows said against the ones there are: more, fewer, "one bolt less", double, "half as many", a third, a dozen, a pair, "all but one", "both rows" where there are four, a row added, dropped or left out. A distance said of the bolts by where they sit ("the bolts at 36 mm", "the holes 20 mm in") is compared with the spacings and the distances to the ends and sides, not with the bolt's size. The words left over go to the readers the other pages share. What cannot be placed counts as another joint.
- **What it says.** That the result is for the joint as it was worked, which case is not worked, which joint was, and how to ask for the change. It shows no number of the answer.
- **What every answer says** (`boltedSolvedLine`). Under the first number stands "Solved for:" with the kind of shear, the plates, the rows, the number and size of the bolts, their spacing across the load, the plate's width, the spacing of the rows, and the load where one is stated. Each length is one the joint holds, under what it is there; none is worked out from another. A card that shows no result, such as a list of what is assumed, has no such line. Code writes it from the joint worked and never from the message, so a question of another joint that the reader misses still shows which joint the number is for.
- **Other units** (`lib/bolted-units.ts`). A unit the message asks for ("in kN", "in imperial units") is no part of the joint. The answer gives its first numbers in that unit beside the solver's own. Where none of them converts, as a load on each mm of width does not into a total, it says which units it is in.
- **The joint's own numbers said back** are not listed as left out once the question is found to be of this joint. A factor, a margin or a lowered strength is never taken off that list.
- **What was not counted stays so.** A message held back clears nothing that an earlier one left open (amendment 7). A factor of safety, a margin or a lowered strength in the message held back is left open itself, as it is when the message is answered. Another size or material is not: it was only asked about.

**Evidence.** `tests/bolted-other-case.test.ts`: 20 questions of another joint and 10 of the joint itself, written before the reader, and the builder's further ones. `tests/browser/bolted.spec.ts`: a question held back sends nothing to be worked. A free replay, with no model, over ten joints of the tests and the one recorded joint that could be worked again: all 181 questions of the joint itself that were answered before still are, and all 259 messages of another joint, planned as an answer alone, are held back. One question of the joint was lost at first ("the load left in it") and is mended. These are the builder's own questions and no proof.

**The first unseen mark was not met** (commit f7c8a08, 2026-12-27, questions written and marked by someone who built none of it). Of 20 questions of another joint, 1 was answered from the joint worked, where the mark was 0. Of 20 of the joint itself, 18 were answered, which was the mark. The builder was told only the kinds. The one answered changed the number of bolts in words, with no digit. The two held back were one of the joint's own values loosely said, read as another dimension, and a list of every way of failing. Two that asked for other units were answered in the solver's own, unsaid. The mend was tried on 49,900 questions, some 400 ways to say a number of bolts or rows, each in ten sentences on up to seven joints: 3,456 were answered before it, and after it 176, each of which names the joint's own count. Of 738 questions that say the joint's own values loosely or ask for every way of failing, 327 were held back before it and 15 after ("4 mm outside", "core plate", the load a design was asked for, half a thickness). A part of each stands in `tests/bolted-other-case.test.ts`. All of these are the builder's own too.

**The second unseen mark was met in part** (commit 9f0a17f, 2026-12-27, a new set, again written and marked by someone who built none of it). (A) Met: of 20 questions of another joint, none was answered from the joint worked. (B) Not shown: all 17 valid questions of the joint itself were answered, but 3 of the 20 were spoiled by a mistake of the marker's own, so the mark of 18 of 20 cannot be claimed. (C) Not met as written: 28 of 32 cards name the joint. The 4 that do not are cards of what is assumed, which show no result, and this is left as a limit.

The marker also saw a fault in the line itself. Three bolts in a line along the load, 25 mm apart in a plate 50 mm wide, were said to be "50 mm apart": the width divided by the one bolt across it was taken for a spacing. So a question of bolts 50 mm apart was read as one of this joint. One bolt across a width now has no spacing, neither in the line nor for the reader of questions. `tests/bolted-other-case.test.ts` holds one, two and three rows with the bolts along the load and across it.

**What it leaves.** "Does it hold 50 kN?" is held back unless 50 kN is the joint's own load: the load is part of the case. A question in a rare word may be held back and can be asked again. "Now by the half-joint method" is answered from the joint worked, where both methods stand in double shear. In a conversation kept from before this change the messages the joint was stated with are not known, so a material the table does not hold is held back. Whether the model drops the case in real use was not measured: that needs a paid run.

**How we will know it was wrong.** An engineer's question of the joint on the page is held back, or a question of another joint shows a number of the one worked.

## Amendment 14, 2026-12-27 (the width of a joint, and what a yes stands on; not yet confirmed by the founder)

**Context.** Two bolts 60 mm apart with 20 mm to each side are in a joint 100 mm wide. With no width stated the engine took one spacing for each bolt, 120 mm, and left the 20 mm unused: a joint that carries 16 kN was said to carry 18 with a margin of 0.111 (right: -0.111). With a width and a spacing and no number of bolts it took one bolt at every spacing. Rows that are staggered, and threads in the shear plane, were answered with a yes too, 17 and 34 % too strong; the words that say so can be named, but 23 of 40 unseen wordings is all a list reached.

**Options.** Say the width that was used and leave the number (what the page does since the change before this one): the number stays wrong. Ask for the width always: most messages give the values that settle it. Take the least width the bolts fit in: far too low for an ordinary joint. More words in the list: it is never complete.

**Decision.**

- **Three values settle the fourth** (`bolted_across.settle`): the width, the spacing across the load, the number of bolts in a row and the distance from the outer holes to the sides. The width is worked as the spacings between the bolts and twice the distance to the side; the number of bolts from the width, the spacing and that distance where it comes out whole (within 0.01). It is the rule of the direct answers, in one place for both.
- **Four values that cannot all hold are asked about**, within 0.1 %: "whether the width is 160 mm or the 138 mm that 4 bolts 40 mm apart with 9 mm to each side take". A distance to the side stated before goes when a later width, spacing or number of bolts no longer agrees with it.
- **A number of bolts nothing settles is asked for**, except where the load is one per unit width, or on a strip, which each spacing carries by itself, and where the layout is what is looked for.
- **A width nobody stated never gives a sure yes.** With the bolts and their spacing alone, one spacing for each bolt is still taken, and every margin and every yes says "if the joint is 120 mm wide".
- **Every yes says what it stands on**: "With no factor of safety applied, it carries your 190 kN if the rows are straight, the bolts' plain shank is sheared, the holes are round and close and the load is steady". A word that nobody read then leaves no bare yes. A no stays plain. The words the list knows still take the yes away.
- **Only words that say "side", or "across the load", make a distance settle the width.** One said to be to the end, or along the load, is sent back where it is stated as the one to the sides, and so are the two exchanged. "Edge" alone may be either: the server asks which.
- **A joint keeps its width when its bolts or their spacing change.** Taking a bolt out cuts no plate: two bolts 60 mm apart with 15 mm to each side leave one bolt in 90 mm, not in 60. The width stays until a width or a distance to the sides is told, every margin and yes says "if the joint is 90 mm wide", and bolts that no longer fit in it are asked about. One bolt left of a row whose sides nobody told has one spacing, and that is said too. A number of bolts that is looked for or compared is spread over the width there is, or, where only the spacing and the sides are told, makes the joint as wide as they do; a comparison says which width nobody stated.
- **A halving, a doubling or a percentage of strengths counts only where the working of every strength it names holds it**, each time it is said. Words that name no strength are of all of them.
- **A positive margin is a yes** and carries the same conditions, the one without the factor of safety too.
- **A width that was worked is said wherever a taken one is**, whatever words settled it: by the distance to the sides, by a lone bolt's spacing, or by "worked from 40 mm + 60 mm" where the plan worked the joint's own width. The last point below holds the words. The review found four more wordings of a distance along the load that still settle the width; no list of words ends that, and the width beside the yes does not hang on one.
- **A strength that no number of the message gives is named in the yes and the margin**: "with 400 MPa for both plates in bearing (worked from 800 MPa / 2)". It stays with the joint (`worked_from`) until it is stated again. Where the message has any word that may change a strength (half, twice, divide, percent, reduce, keeps, loses and the like) and one strength or more was left as written, every strength used is listed beside the margin, each with "worked from" or "as you wrote it" (`change_said`). That list of words is wide on purpose: one too many costs a line. Neither key moves a number, and the model is shown neither.
- **Every yes and every positive margin names the width and the bolts it stands on, whoever gave them** (`wide` of the report, `wideSaid` in lib/bolted.ts, the one place they all go through): "if the joint is 100 mm wide with 2 bolts (30 mm to each side; check that this is your width)", "if each 40 mm of the width has 1 bolt (check that this is your width)" where one spacing is worked, and "if the plates are wide enough for 2 bolts, as no width is used". It always says "check that this is your width", a stated width too: a size, a layout or a later message writes the joint anew, and following a width's origin through each of them failed three times. Where the joint still knows how its own width was worked, that stands beside it and never in its place: "(worked from 40 mm + 60 mm; check that this is your width)". The width of the strip a load is given on is never said to be the source of the joint's: the review found "worked from 50 mm + 50 mm" beside a bolt's spacing, on a joint whose width nobody had told. Where a width the plan worked decides the number of bolts, both are said with what the width was worked from. A layout that carries its load says all this too. It costs a line on a joint stated in full.

**Evidence.** `engine/tests/test_bolted_across.py`: closed forms, and 40 joints told by their width and by their sides that give one answer. Against main, 8,000 made-up joints: each of the 823 whose width or number of bolts is now worked gives what main gives for the same joint stated in full; the 645 whose answer changed (440) or is now asked about (205) all state a distance to the sides, which main left unused; all others are the same. The direct answers' rule and this one agree on 60,000 joints.

The naming moves no number: 6,000 made-up joints, with the changes, sizes, comparisons and designs on them, give the same loads, sizes and refusals before and after it, and of their answers none that says yes or gives a positive margin leaves out a width nobody stated.

**Limits.** A conversation saved before this amendment holds no mark of a strength that was changed, so a later answer in it does not name the working until that strength is stated again. A strength worked wrongly, or one of several that a message lowers and the plan does not, is shown and not corrected. Staggered rows, the thread's area and the other words of the list are named and not worked. A joint whose bolts are not midway in its width is taken as if they were.

**How we will know it was wrong.** Engineers are asked for a number of bolts their message settles in another way, or the condition in a yes is read as doubt about the numbers.

## Amendment 15, 2026-12-27 (another width in a later message; not yet confirmed by the founder)

**What was wrong.** A joint stated 110 mm wide, then "The load is 8 kN over the joint's whole 80 mm of width": the load was read as one on each 80 mm, the joint stayed 110 mm wide, and the margin read 1.345 where 1.10 is right on 80 mm. "80 mm of width" was taken for a strip's words, though "the joint's whole" stands before them. In a first message with no other width the same words were read the same way.

**Decision.** Which width the joint has, and which width the load goes with, are two facts. An answer with one of them leaves the other to be guessed.
- A later message with another width than the joint has, which does not say for certain whose width it is, is asked for both facts: "The joint is 110 mm wide so far, and this message gives 80 mm. How wide is the joint, and what is the whole load on it?". The question shows a sentence with two blanks and is the same each time. No number of ours stands in it, because a number shown could be sent back unread.
- Only one sentence with both is worked: "The joint is ... mm wide and carries ... kN in all". It is read from end to end, a word for the whole load has to be in it, and nothing may follow it but thanks, a strength asked for later or a plain question. Anything else is asked again. The last such sentence counts.
- Where that sentence is there, code reads it, and it wins over whatever the plan makes of the numbers before it. "In all" is the whole joint, also where loads were counted on half of a joint in double shear. A design is held to that load in every option it lays out, and a comparison or a size is worked at it. The numbers that the question was about, also said again ("The 80 mm was a typo"), are not listed as not used; any other number is.
- Nothing is asked where the load is on each, every or per so much width, on a strip or on so much "of its width": the words say what it is.
- Nothing is asked where the message plainly changes the joint: every word from the start of its part of the sentence to the number belongs to the change ("make the joint 80 mm wide", "what if it were 80 mm wide"). "Now the width it acts on is 80 mm" is no such change.
- A width that the plan leaves out is always asked about, however plainly it is said. So is any length, bigger than a bolt, that no step takes and that stands in a sentence of a load: "4 kN with 80 mm loaded". A length under two bolts wide that is the plates' thickness is none, "on the 5 mm plates", unless a word of width stands beside it. A joint described anew is never asked.
- A load on each so much width of a joint just that wide is the joint's total load, and so is one on "the joint's whole 80 mm of width", in a first message too.

**Alternatives.** Asking which width holds, and reading short answers ("80 mm", "the old one"): built first and dropped. The answer settled the joint's width and left the load's to be guessed, and there was always one more wording that was guessed too high. Taking the narrower width as the safe side: wrong where the bolts govern, since 9 kN on each 80 mm of 110 mm is 12.4 kN on the same bolts. Taking the latest width: right for a correction, wrong for a slip.

**Limits.** A short answer costs one more question. "The joint is 80 mm wide" said of one that is 110 mm is asked about, though it may well be a correction. Loads are not compared, with that sentence or without it, and the answer says so. A bolt's diameter or a number of rows still asked for after that sentence brings the question back once more, unless it is told before it.

**As built.** `bolted_width.py` in the API (`another_width`, `both_stated`, `whole_width`, `each_width`), called by `check_bolted_plan`; the engine is unchanged.

**Evidence.** `tests/test_bolted_width.py`: plans written by hand, the model not asked, margins worked by hand, also of a joint whose bolts govern.

**How we will know it was wrong.** Engineers are asked for the width and the load where their message had said both.
