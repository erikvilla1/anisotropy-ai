# ADR-0238: Several bonded joints are worked side by side, each a whole joint, and a stepped joint's equations are written out in numbers and in its own letters

- Status: Proposed; one step takes every part its answer gives since amendment 1, and what is left out of another joint is as in the first since amendment 3; what would make a joint stronger and a patch designed from its rules since amendment 4
- Date: 2026-12-25
- Decided by: Founder, 2026-12-24 ("Start all four", on the brief that asks for the missing plots, ratios and part loads, the step matrix, and two joints compared in one message). How each is stated, worked and shown is the drafter's | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md) (its amendments 32, 38 and 41 left these out), `engine/src/anisotropy_engine/joint_cases.py`, `engine/src/anisotropy_engine/joint_formula_steps.py`, `engine/src/anisotropy_engine/joint.py`, `engine/docs/theory.md` Section 16
- Area: engine, api, assistant, website

## Context

- An engineer often asks about two joints at once: a stepped one and a plain one of the same length, two strap thicknesses, a repair with a ply more. The conversation answered one and named the other as left out (ADR-0184 amendment 41). Its comparison changed one input at a time, and a stepped joint and a plain one differ in several.
- A joint of several steps is worked from one equation at each place where two steps meet. The answer gave the loads and not the equations, and a joint stated in letters was refused where it had more than one step (ADR-0184 amendment 38).
- A design rule often names a shear strain and asks for the load: "the elastic strain and a quarter of the plastic one". The answer gave the load at the elastic limit and at failure, and none between.
- Some statements could not be put in the table: a middle plate written 2t, an adhesive "linear to failure", a change counted in the plies the description states.

## Options considered

Several joints in one message:

1. **The comparison with more than one input a value.** Rejected: a case with another number of steps is no value of an input, and a graph against one input has no place for it.
2. **A joint page for each.** Rejected: the question is how they differ, and that is then left to the engineer.
3. **Cases: each a whole joint, stated by what differs from the joint described (chosen).** Each is worked by the same calculation as a joint alone, so its numbers are the ones its own page gives.

The equations of a stepped joint in letters:

1. **Written by the language model.** Rejected: a term with the wrong sign reads as well as a right one (ADR-0001).
2. **A fixed text for a joint of N steps.** Rejected: which loads are known, what the ends set and the statement's letters change from joint to joint.
3. **Written by the engine from the joint's ends and letters, as trees the tests put numbers in (chosen).**

A bond that breaks before an adherend: what the adherend would take:

1. **Nothing**, as before. It hides how far the adherend is from its strength, which is what the engineer asks to see beside the bond's load.
2. **The load it would break at in a bond that held, said as such (chosen).**

## Decision

- **Joints side by side** (`joint_cases`, `POST /v1/joints/cases`): up to eight. A case is the joint described with what the sentence says differs, by the same paths a description takes; one with nothing stated is the joint itself. A case that cannot be worked says why and stops none of the others. The answer leads with the measure asked for, larger first and by how many times, one graph with a curve for each, and a table.
- **What they are drawn at.** The load stated; with none, each at its own elastic limit. Asked what they fail at, joints whose adhesive yields first are drawn at the load each fails at, with the strain and the lengths that have yielded. Under a load a brittle adhesive does not reach, the stress is given as what it would be if the bond held, and the answer says so.
- **Over a range.** The cases, or the joint alone, can be worked over a range of one more input, such as the adhesive's thickness: every point drawn is worked, none is interpolated.
- **The equations in numbers.** Each step's λ and the load its adherend tends to in a long step, and the equation at each place where steps meet, with its coefficients and its right side. They are the elastic bond's: under the load stated, or at the elastic limit where that load is past it.
- **The equations in letters** (`stepped_formula`): for a lap or a doubler of 2 to 20 steps, in the letters of the statement and its names for the places. What the ends set, each step's λ, what each row says and at which place, its entries, and what they come to when the steps are long. Up to four rows are written out; more are written by their general row.
- **A strain asked for.** `design_strain` is a whole shear strain and `design_share` a share of the plastic strain past the elastic one. The answer gives the load that brings the adhesive there, how many times the elastic limit it is, and the joint under it. For one step it also says what the longest overlap would carry.
- **Stated as it is written.** `load_in_half_thickness` and `load_out_half_thickness` take the t of a plate written 2t and the engine doubles it. A plastic strain of 0 may be stated from words, "linear to failure" or "brittle", and from nothing else. A case counted in plies keeps the description's ply thickness.
- **A value given only as the ones to compare**, or as a range, is not asked for: the joint described stands at the first of them, and its step says so. Where an answer is asked of the joint itself too, it is asked for as before.
- **An adherend the bond fails before** has `held`: the load it would break at in a bond that held and stayed elastic.
- **Not in it.** The equations in letters of a joint that changes temperature, whose adherends shear through their thickness or that has yielded. A strain asked for in the letters. More than one input as the range of the cases.

## Why (evidence)

- `cd engine && uv run pytest -q tests/test_joint_cases.py tests/test_joint_equations.py tests/test_joint_formula_steps.py tests/test_plate_failure.py`: 59 passed.
- The cases: Volkersen's closed form for one step, the closed form of a double lap whose bond yields from both ends, and each joint worked on its own.
- The equations in numbers: a four-step joint's constants and rows written in the test by hand. In letters: values put in the entries the engineer reads give the matrix and the loads the solver solves, for 2 to 7 steps, a lap and a doubler, either adherend's loads and from either end.
- The strain asked for: the closed form of a yielded lap, and Hart-Smith's strength of a long overlap as the bound a longer bond does not pass.
- Reading a sentence: `api/tests/test_joint_planner.py`, with sentences and values made up for it. The page: `tests/joint-cases.test.ts`, `tests/joint-chat.test.ts`, `tests/browser/joint-answer.spec.ts`.
- The questions added to the `joint` bank have not been asked of the real model yet.

## Consequences

- A comparison of whole joints, and the working of a stepped joint, are answered in one message with no model computing anything.
- An answer of eight joints with their curves is larger to keep with the conversation; its curves are kept to six figures.
- The assistant's words for the joint grow by two tools' arguments, so each reading costs a little more.

## How we will know it was wrong

- Engineers ask for more than eight joints, or for a range of two inputs at once.
- The real-model check shows a case stated as a change of the joint itself, or the joint's own values left out of a case.

## Amendment 1, 2026-12-25 (one step answers every part it gives; a bond asked for by its calculation is a joint)

**Context.** Problems in lettered parts were asked of the real model on the site. Most of its first plans were right and were refused all the same: a step takes the part it quotes, and a graph or a ratio asked for in the next part had no step of its own, though the answer holds it. The model was asked again at twice the cost, wrote a card for each part, and the answer still said "not in this answer" of what stood above it. A comparison at a few overlaps gave the loads and no curves where the curves were asked for. A patch to be worked by the shear lag model opened the shape drafts, which refused it.

**Options.** (1) Tell the model to quote every part: rejected, its instructions are paid for in every request, and its plans were right. (2) Drop the check that every ask is planned: rejected, it is what keeps a part from being left out in silence. (3) Say what each step's answer holds, and count a part as taken where a step of the plan gives it (chosen).

**Decision.**

- **Parts** (`joint_parts.Parts`). An ask in words no step quotes is taken where a step of the same part draws it or works it, or where joints set side by side before it show it: their table has every load of each and the ratios. Their graph is drawn at one load, so a part that asks for it at another, at the failure of an adhesive that yields first or at its elastic limit, is a part of its own. So is one that states a value no step works with, that changes the joint in words, that asks along the bond of joints worked over a range, or that asks for another calculation, a design, a formula or a reason. The most a bond carries however long is part of every answer on the load its adhesive fails at.
- **A comparison at two to four values** is worked as joints side by side where its part asks how each runs along its bond, or how much of it has yielded. Each is named by its value.
- **A range of the bondline** said with the description's own two ends is the range of the joints side by side.
- **What has yielded** is answered and drawn at the strain the question names. A question of the ratio the adherends' shear makes over a range of bondlines draws that ratio.
- **Where it starts.** A statement with values that names the shear lag model, Volkersen, Hart-Smith or its two adherends is a bonded joint, though it repairs something: the exception to "a repair's words win" ([ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md) amendment 13). A repair to be drawn or designed is a repair as before.

**Evidence.** `api/tests/test_joint_planner.py`, `tests/joint-cases.test.ts` and `tests/joint-chat.test.ts`, with values made up for them. The plans the real model had written stand on its first try under these rules, with nothing said to be missing that the answer holds. Two questions of our own were added to the banks, and the one asked of the model was first planned by hand through these rules. Over every text of the question banks and of our own collection, one statement changed where it starts, the patch this was written for. The real model has not been asked again yet.

## Amendment 2, 2026-12-25 (right plans that were still refused)

**Context.** Two real-model checks of the merged version. The joint bank: 18 of 19 plans were right; one stated a patch of so many plies in each step as a doubler, which the engine refuses, because a doubler has two tips, and the engineer was left with no answer. Two problems in lettered parts: both plans had every part and both were refused once more, one of them for good, over "solve for the unknown loads", "analyze half of the joint by symmetry", "solve numerically" and "what is the failure mode", all of which their answers hold. A joint in millimetres and MPa, planned in SI, came back in N/m.

**Options.** (1) More words in the planner's instructions: rejected, as in amendment 1. (2) Take what the model writes for what it means where only one meaning can be worked (chosen).

**Decision.**

- **How a problem is to be solved** (numerically, by hand, by symmetry, half of the joint) asks nothing beside the part's own asks. Unknowns are taken by the part's equations or loads, and the failure mode by the answer on what breaks first. Values no step works with still make a part of its own.
- **"Solve for ..."** in a problem worked by hand asks what the result says. Left out on the second try, it is named beside the answers and costs none of them ([ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) amendment 33). Of a plate it may still ask for the run itself.
- **A case with more steps or more plies in all** gains its plies in each step as the description's patch does.
- **A patch that gains its plies step by step**, from a sentence that never says doubler, is built up from its tip, and its step says that it takes the whole load over. One the sentence calls a doubler is still refused, and the refusal says what the plies in each step mean.
- **Millimetres are answered in N/mm** where neither the sentence nor the joint on the page names SI or a load per metre.

**Evidence.** `api/tests/test_joint_planner.py`, with values made up for it. The plans of both checks, read again under these rules, stand on the first try.

## Amendment 3, 2026-12-25 (what is left out of another joint is as in the first)

**Context.** Two more real-model checks. Asked for two laps, the first with two plates of 4 mm and the second with "an outer plate of 6 mm", the model asked back what the second one's other plate was, whether it had a middle plate and which plate the load came in through. The instructions said that a case states only what differs. They did not say what the rest of it is. Asked for a patch with one ply more, the model stated every step of it again with its plies, and not the skin under it, which is one thickness everywhere. The engine found the added step's skin missing, and that part was left out of the answer.

**Options.** (1) Ask, as it did: rejected, questions about a joint the engineer has mostly described. (2) Take the rest from the joint described first and say so where the joints stand side by side (chosen). A wrong guess is seen there and put right in one sentence.

**Decision.**

- **The planner** is told that whatever the sentence leaves out of another joint is as in the first, and is not asked about. A value missing from the joint described first is asked for as before.
- **A step added to a joint** with one adherend's thickness keeps the other's, where that is the same in every step before (`describe_joint`). It holds for a joint changed in the conversation too. A thickness that varies from step to step is asked for as before, as are a length, both thicknesses left out, and an adherend with a layup or a modulus of its own in a step.
- **A stepped joint cut to one step** is the joint with no steps: as long as all of them, and each adherend as thick as where it is thickest. Before, the first step alone was kept, which leaves the load-out adherend at its thinnest. No answer of the real model fell into this. It was found, with the next three, by stating problems in other ways by hand. A patch's plies stated in all are then the plies of its one step.
- **A patch counted step by step**, as many plies more in each, gains the same in a version with a step more, as one stated by its plies per step does (amendment 2).
- **"Without the steps"**, "non-stepped", "a plain lap", "of constant thickness": the joint has one step, though the sentence writes no 1.
- **A question that names a joint** a step sets beside the others ("and what would a fourth step give") is answered by that step, though it quotes the question before. A drawing, another load, a weight or a design of that joint is asked for by its own words.
- **The table of the joints** says what is not stated is as in the first, by its name. "What differs" no longer lists a value said again that is the first joint's own. A name that says the joint is that joint, whatever plies it goes on to count.

**Evidence.** `engine/tests/test_joint.py`, `engine/tests/test_joint_cases.py`, `api/tests/test_joint_planner.py` and `tests/joint-cases.test.ts`, with values made up for them. The plan the real model wrote for the patch stands under these rules on its first try, with every part. The real model was asked again with these rules: the two laps are planned with nothing asked back, a single joint's missing value is still asked for, and the patch problem is answered whole in one call.

## Amendment 4, 2026-12-25 (what makes a bond stronger, a patch left open, the free-body diagram and the second share)

**Context.** Whole engineering problems on bonded joints were asked of the real model on the site. No value it gave was wrong. What it left out was: how to raise the load a joint fails at, with numbers that show it; a patch whose plies, steps and lengths were for the answer to choose, which opened the repair page and asked for starting values; the shear parameter of the adherends' own shear and the same ratio with a quarter of each thickness in place of a third; and a free-body diagram. Three answers also named a part as "not in this answer" that they held.

**Options.** For a patch left open: (1) the search over many designs on the solved slice ([ADR-0209](ADR-0209-the-optimization-agent-searches-many-designs-within-set-bounds-and-offers-the-best-three-never-applying-one.md)), kept for a repair drawn there, but rejected here: it needs plies and a shape, takes minutes, and the statement gives a bond's own values; (2) every patch the limits allow worked by the shear lag model at once (chosen). For what makes a bond stronger, the reasons of [ADR-0236](ADR-0236-a-bolted-joint-or-patch-is-an-analysis-of-its-own-each-bolt-a-spring-by-huths-formula-on-the-whole-joint-and-the-first-bolt-or-hole-to-fail-its-strength.md) amendment 1 hold.

**Decision.**

- **What would make it stronger** (`improve_joint`): each input tried at 1.5 times and at 1/1.5 of its value, and a plain overlap in two and three steps, ranked by the load the joint fails at, by its elastic limit where no plastic strain is stated, or by the largest shear stress under the load. "How could I raise the load?" asked of the joint on the page is planned as this, and no longer answered with the load it has.
- **A patch or an overlap left open** (`design_joint`): one ply more in each step, up to 16; the lengths from the least the sentence allows or, with no rule, from the joint's own transfer length; every material offered. The lightest that carries the load asked for is chosen, or the least material within 5 % of the strongest where the most is wanted or no load is given. The patch chosen is the joint of the conversation. An adhesive's strength, a ply's thickness or a modulus left out is asked for.
- **A laminate and its ply both given** for the patch to be designed: the laminate's own modulus and strength along the load are used, the single ply's are not, and the answer says so. A joint described in full is still asked which of the two it is held against, since there both could be meant. A patch given by its ply and its angles alone is worked from its plies, in the order stated and over again as plies are added.
- **Where it starts.** A patch to be designed, said to be on the outside of the part and with its adhesive's own shear given, opens the bonded joint. One let into the part, scarfed or flush, is the repair page's as before.
- **The free-body diagram** of a short length of the bond stands with a joint in letters, in the statement's own letters: the load at each end of each part and the adhesive's shear between them.
- **The adherends' own shear** gives its parameter for each step, and the ratio over a range of bondlines is drawn with both shares in use, a third and a quarter of each thickness.
- **The same joints asked for two things** are one card, and what a formula, a drawing or a set of joints holds is not named as left out.
- **A model that cannot be asked** just now, as over a spend limit, is said to be so. Before, the page said that the message was not a question it could read.
- **An adhesive with no plastic strain stated** reads "where the adhesive is brittle, the joint fails there", with the load, in place of "no expected failure load".

**Evidence.** `engine/tests/test_joint_design.py`, `api/tests/test_joint_planner.py`, `tests/joint-design.test.ts`, `tests/joint-cases.test.ts` and `tests/work-intent.test.ts`, with values made up for them. The plans the real model had written stand under these rules with nothing falsely named as missing. Three questions of our own were added to the bank and planned by hand through these rules. The real model has not been asked them yet. Asked for a whole patch design, it wrote the right plan with the single ply's values beside the laminates' own, and was refused; that plan now stands as it was written.

## Amendment 5, 2026-12-25 (the shortest overlap by a stated design rule; not yet confirmed by the founder)

**Context.** A real message gave a doubler, its adhesive and both strengths, and asked for the doubler's width by a rule: its plastic zone and, beside that, three transfer lengths (3/λ). No length was stated, since the length was the question. The planner asked for one, and asked for a trial length when told there was none.

**Options.**
1. Compare a list of lengths and let the engineer read off the shortest. Rejected: it needs a first length, and it does not follow the rule asked for.
2. Search for the length at which the bond just carries the load. Rejected as the only way: a rule keeps an elastic zone in the middle on purpose, so its length is longer.
3. A limit of the design step of amendment 4 that takes the rule as stated (chosen).

**Decision.** `design.transfer_lengths` is the elastic part of the rule, as so many 1/λ. `design_joint` works the joint with a bond as long as one likes and takes the load it develops: the least that anything breaks at, or the load asked for. A doubler's bond passes the doubler's share of that load. The plastic zone is what the bond passes over the adhesive's shear strength, on each of its bonds, and the overlap is that and the elastic part; a doubler reaches it on each side of its middle. The joint of that length is then solved as any other, and is the joint of the conversation. The card says the length, its two parts, the load passed, the most a bond long enough can pass, and that the rule has no margin of its own. With no rule stated, amendment 4's choice stands. A patch built up of plies takes no such rule.

**Evidence.** `engine/tests/test_joint_design.py` holds the length, the load passed and the most a long bond passes against closed forms, for a lap, a doubler and a doubler on each face; at that length the yielding bond's own solution does develop the load. `api/tests/test_joint_planner.py` and `tests/joint-design.test.ts` hold the plan and the card. One question added to the bank. No evidence yet from the real model.
