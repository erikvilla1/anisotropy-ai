# ADR-0184: A bonded joint is an analysis of its own, worked by hand on the stepped lap's shear-lag model: two adherends of any material, steps of their own, and each adhesive answered

- Status: Proposed; a load given for one strap or one bond is worked out to the whole only from a plain, whole phrase, and asked about where the words touching it tie it to one, since amendment 53; the peel nobody checked said in the main sentence of loads set side by side and of a length chosen, and in every answer of a pushed lap, since amendment 58; the peel nobody checked said in every answer that gives a load of a pulled lap since amendment 57; how a load was taken and every value used said in the answer's own text since amendment 54; a stress limit the question sets is refused since amendment 51; held against the factor of safety stated since amendment 50; another material leaves the old strengths behind since amendment 49; a joint read as its words say it since amendment 48; the bending and the peel of a lap of one bond worked by hand since amendment 46; what is not checked said beside every load a joint is found to carry since amendment 45; a load asked for with its part of a strength answered with both since amendment 44; several joints side by side in one message, the equations of a joint of several steps, in numbers and in letters, and the load at a stated strain added by [ADR-0238](ADR-0238-several-bonded-joints-are-worked-side-by-side-each-a-whole-joint-and-a-stepped-joints-equations-are-written-out-in-numbers-and-in-its-own-letters.md); what the adherends' shear does to the largest stress given with their moduli, the overlap and the load not stated since amendment 41; a finite element check that lacks a value holding back no answer since amendment 39; the formula of a joint stated in letters since amendment 38; the middle of the bond a place since amendment 37; a doubler on an adherend that is not cut since amendment 40; opened in CAD, its sizes changed on its drawing, since amendment 35; a double lap stated whole since amendment 34; the load it is expected to fail at and what fails first, where its adherends' strengths are stated, since amendment 28; a temperature change, alone or with the load, since amendment 24; the adherends' shear through their thickness, and the answer over a range of bondline thicknesses, since amendment 23; a shear load in the joint's plane, alone or with the load along it, since amendment 22; an adhesive with a stated plastic strain worked to the load it fails at since amendment 21; its page under FEA since amendment 1; a joint stated in words is planned since amendment 2; a joint's words open its page from every start since amendment 3; answers at a place and for each step since amendment 4; every adhesive's forces and each step's load shown under Details since amendment 5; a quantity asked at the elastic limit read as that quantity since amendment 6; places named along every step planned, and what the calculation leaves out answered, since amendment 7; a load stated as a total force on a width divided out by the engine, and a load's unit written in words read, since amendment 9; the limit said beside the load as a number, and three more wordings read, since amendment 10; steps stated by positions, measured from either end, and several positions asked at once since amendment 12; a joint known however it is said since amendment 13; a bond said to be long, the average shear stress and the stress of two loads together since amendment 42; a bond told only by its values opens the page since amendment 43
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Offer bonded joints directly", his choice on the card asking whether a customer who states a bonded joint is offered one directly or only through the repair). The table's form, its words, the answer's contents, the slices and what is left for later are the drafter's | Drafted by: Claude Code
- Related: [ADR-0002](ADR-0002-si-units-inside-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0026](ADR-0026-run-record-contents-and-startup-policy.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), `engine/src/anisotropy_engine/joint.py`, `engine/tests/test_joint.py`, `api/tests/test_joints_api.py`, `engine/docs/theory.md` Section 16
- Area: engine, api
- Index: A bonded joint is an analysis of its own, worked by hand on the stepped lap's shear-lag model of ADR-0130: two adherends of any material named by which way the load goes, steps of their own lengths, thicknesses and moduli, one or more adhesives each answered under the load and at its own elastic limit load, the adhesive's shear stress at every station and equal divisions of them, and `POST /v1/joints/analyze`; the page, the planner and the answers on the result come in later slices (proposed; its page under FEA, `/workspace/joint`, saying what the answer leaves out before any number, amendment 1; a joint stated in words planned with the joint's own tools, `describe` and `answer`, the engine converting every unit and multiplying out plies, amendment 2; its words open its page from the FEA start, the start box and CAD, a repair's words first, amendment 3; the shear stress and forces at a place asked for and each step's load, answered by the page, amendment 4; every adhesive's forces and each step's load under Details, amendment 5; the shear along the joint or the forces asked at the elastic limit read as those, answered at the limit, amendment 6; places named along every step ("the middle", "quarter points") set the stations' parts, and what the calculation leaves out is an answer, amendment 7; asked which adhesive gives the higher load the answer names it, and the highest limit is said beside the lowest, amendment 8; a load stated as a total force on a width divided out by the engine and said back as totals, and a load's unit written in words read, amendment 9; the limit said beside the load as a factor and a reserve, and mid-length, "not account for" and "most highly stressed" read, amendment 10; the limits compared as a number, one adherend's force at a place and every adhesive in an answer, amendment 11; steps stated by positions measured from either end, and several positions asked at once, amendment 12; a joint known however it is said, amendment 13; other joining verbs, amendment 14; an answer says what its question asks for, amendment 15; every place a question names is answered, amendment 16; the elastic limit is judged at the load the question names, amendment 17; a step's own shear, and an adherend's stress said not to be given, amendment 18; the answer says what of it is still the example's, amendment 19; a step stated by half its length, amendment 20; an adhesive with a plastic strain worked to the load it fails at, amendment 21; a shear load in the joint's plane, alone or with the load along it, with the end that yields first, amendment 22; the adherends' shear through their thickness and a range of bondline thicknesses, amendment 23; a temperature change, alone or with the load, amendment 24; the sentence's own words say which adherend or adhesive it means, amendment 25; a load at the elastic limit said to be at it, amendment 26; an adherend stated by the plies each step takes, amendment 27; the load it is expected to fail at and what fails first, amendment 28; an adherend stated by its plies and the first ply to fail, amendment 29; each conversation has a joint of its own, kept with the account, amendment 30; a joint starts empty and is answered in its conversation, amendment 31; several values of one input compared in one answer, amendment 32; the page in the workspace's one frame, amendment 33; a double lap stated whole, amendment 34; a joint in CAD, drawn in 3D with its sizes on it, one changed there shown first, then the joint's and said in its conversation, amendment 35; every part of the question answered again after a change, amendment 36; a doubler on an adherend that is not cut, amendment 40; what the adherends' shear does given with the moduli not stated, and a joint in inches answered in inches, amendment 41; the middle of the bond a place, amendment 37; a joint stated in letters answered with its formula, amendment 38; a finite element check that lacks a value holds back no answer, amendment 39; a bond said to be long, the average shear stress and two loads' stress together, amendment 42; a bond told only by its values opens the page, amendment 43; a load asked for with its part of a strength, amendment 44; a joint never said to hold where bending, peel, a part or buckling is not checked, amendment 45; the bending and the peel of a lap of one bond worked by hand, amendment 46; the page's answers give the loads with that bending in them, amendment 47; a joint read as its words say it, amendment 48; another material leaves the old strengths behind, amendment 49; held against the factor of safety stated, on the load alone, amendment 50; a stress limit the question sets refused until it is worked, amendment 51; how a load was taken, and every value used by its name, said in the answer's own text on both joint pages; a value the temperature alone breaks down has no load, and no bond is laid out under a pull and a shear at once, amendment 59; a load asked of a bond held only against a limit of its own kind, amendment 60; another material leaves the old strengths behind, amendment 49; a load of one strap or bond worked to the whole only from a plain phrase and asked about where the words touching it say one part, amendment 53; a figure the words give to a fracture energy is no load of the joint, and one that may be either is asked of, amendment 63)

## Context

- The stepped lap's shear-lag model (ADR-0130) is reached today only through a repair (ADR-0131): a patch cut into a damaged laminate, with one parent laminate, a patch, a cover and one adhesive. Its words are the repair's: a hole or a cut, ply counts, the patch, the cover.
- A customer who designs a joint between two parts, a metal strap stepped into a laminate or two laminates joined end to end, has no way to state it. On the live site, the start box offers no kind of work for a joint stated as a joint, and the repair's planner has no word for a step table of the customer's own, for a second adhesive, or for an adherend that is not the parent laminate's plies.
- The model itself does not care which adherend is a patch: it takes two adherends' stiffness in each step, one adhesive and a load (ADR-0130).

## Options considered

1. **A joint stated as a repair.** One adherend becomes the "parent laminate", the other the "patch", and the customer's steps become ledges. Rejected: a joint is not a repair, so the customer would have to translate their part into another's words; the repair's table asks for things a joint has not got (damage, a cover) and holds one adhesive; and the planner would need a rule that turns a joint into a repair, which is the kind of mapping a model should not be taught.
2. **A joint as an analysis of its own on the same calculator (chosen).** A table of its own words, answered by `step_lap` unchanged. Nothing new in the physics; what is new is the words, the answer for each adhesive and, in later slices, the page and the planner.
3. **A joint's slice solved by finite elements now**, as the repair's is (ADR-0132). Not now: the slice is built from a repair's rectangles. A joint's hand calculation is a complete answer of a stated kind; if a solved slice is added later, the page states both answers and why they differ, as the repair's page does.
4. **A library of bonded joints at once** (single lap, double lap, scarf, stepped). Not now: a single lap's answer is governed by peel and the bending from its offset, which this model does not have. Each kind comes as its own decision when a customer needs it.

## Decision

- **The table** (`anisotropy_engine.joint`): `units`, one of the unit systems; `[adherends.load_in]` and `[adherends.load_out]`, each a modulus along the load and an optional name; `[[steps]]` listed from the joint's start, each a length and both adherends' thicknesses, and optionally either adherend's modulus in that step; `[[adhesives]]`, one or more, each a shear modulus, a thickness and optionally a shear strength and a name; `[applied] load` per unit width, optional; `[stations] divisions`, optional. The adherends are named by which way the load goes, not by inner and outer or patch and parent: the load comes in through `load_in`, which ends at the joint's far end, and leaves through `load_out`, whose tip is at its start. In the lap's terms `load_out` is the outer adherend.
- **The answer** (`joint_report`): for each adhesive in the order stated, the joint under the load stated and, where its shear strength is stated, its elastic limit load (the load at which the shear stress first reaches that strength) and the joint at that load. Each state gives the largest shear stress and its place, the shear stress at the stations and each adherend's force at every step boundary. The stations are both ends of every step and the points that divide each step into `divisions` equal parts: 1, the steps' ends alone, when not stated, up to 20. More places are asked for by the customer or the assistant; the default is the same for every joint. The shear stress at 24 equal parts of every step (`curve`) comes with each state for a page to draw; it is a drawing, not the places reported.
- **No load** is allowed when every adhesive has a shear strength: the joint is then answered at each adhesive's elastic limit only. A load of zero, a value that is not positive where it must be, an unknown key and a missing value are refused in words (ADR-0003).
- **The API**: `POST /v1/joints/analyze` with `joint` (a JSON object) or `toml` (the table's text), exactly one. It answers with the table as read and the report; a refusal is a 422 in the engine's words. The run is recorded with its actor (ADR-0026): the table, its units, its number of steps and each adhesive's name, elastic limit load and largest shear stress, never every station.
- **What the answer is, and is not.** It is the elastic shear-lag hand calculation: the adhesive only shears, uniformly through its thickness, and the adherends only stretch. It is not peel, nor the bending from the load path's offset, nor a yielding adhesive, nor the stress concentration through the bondline's thickness at its ends, nor anything across the width. The elastic limit load is the load at which the adhesive leaves its elastic range, not the joint's strength. The page says all of this from the start, before any number.
- **Slices.** 1, this record: the engine's table and answer and the API route. 2, a page of its own under FEA, "Bonded joint", with what the answer leaves out. 3, the start box and the planner set a joint up when one is stated, deciding by what is joined (two parts make a joint; a patch bonded into a damaged laminate is a repair, whether it is called stepped or scarfed). 4, answers on the result: the shear stress at a place, an adherend's force, each adhesive's limit. Each is its own pull request with the founder's yes.

## Why (evidence)

- `cd engine && uv run pytest -q tests/test_joint.py`: 19 passed. One balanced step equals Volkersen's closed form at every station within 10⁻⁹; the adherends' forces sum to the load at every boundary, and Simpson's integral of the shear stress over each step equals the rise of the load-out adherend's force within 10⁻⁴; each adhesive reaches its own shear strength at its own elastic limit load; the same joint in inches and pounds gives the same answer; a joint equals the repair's own lap (`lap_from_dict`, `lap_report`) with the load-out adherend outside; a step's own modulus replaces its adherend's; every refusal is in words.
- `cd api && uv run pytest -q tests/test_joints_api.py`: 14 passed with the test database. The route passes the engine's report on unchanged in both forms, refuses in the engine's words, and records the headline without the stations.
- The model's own checks are ADR-0130's (`engine/tests/test_step_lap.py`, `engine/validation/repair_cases/`).

## Consequences

- A joint has words of its own, and the repair keeps its own. The assistant must tell them apart by what is joined, which slice 3 builds and the question banks check.
- `step_lap` now has two callers: a change to it changes both answers, and both test files run on it.
- A joint with no slice has no second, solved answer yet; its page must say which answer it gives.

## How we will know it was wrong

- Customers state joints this table cannot hold (a single lap with its offset, a tapered scarf, an adherend whose modulus changes within a step): the refusals in the run records of `/v1/joints/analyze` show it.
- A joint whose adherends are thin beside the adhesive's stiffness is governed by peel, so the elastic limit load misleads: a solved slice or a peel check would differ from it by more than the page admits.
- Customers read the elastic limit load as the joint's strength: questions in the chat after slice 4 show it.

## Amendment 1, 2026-12-08 (the joint's page)

**Context.** Slice 2: a customer needs a page to state a joint and read its answer, and the record asks the page to say what the answer leaves out before any number.

**Options.**
- The joint as a second kind on the repair's page. Rejected: the repair's tree, drawings and chat are a repair's (damage, patch, cover, one adhesive), and every one would need a joint's branch.
- A page of its own under FEA, `/workspace/joint`, in layout D like the repair's and the wing's. Chosen.
- A chat on it now. Not now: the planner that reads a joint is slice 3; until then the right column says what the answer is and gives it in words, and the page is reached by its pick in the FEA start's model tree.

**Decision.**
- `/workspace/joint`, "FEA · Bonded joint" (`JOINT_HREF`, a kind of `FEA_KINDS`). The model tree states the table: units; the two adherends, each a name and a modulus; the steps, each a length and both thicknesses, with a step's own moduli folded under it, added and taken out; the adhesives, each a name, a shear modulus, a bondline thickness and a shear strength, added and taken out; the load, optional; the places reported, optional. Every change is worked by hand after the typing settles, as the repair's page is (`joint-context.tsx`). One joint, kept in this browser with its name.
- What the answer is and what it leaves out (`JOINT_IS`, `JOINT_LEAVES_OUT`) stand at the top of the stage and first in the right column, before any number, and the card says the elastic limit load is not the joint's strength (`NOT_A_STRENGTH`).
- The stage draws the joint from its side to scale along the load, and each adhesive's shear stress along it from the answer's `curve`, under the load or at each adhesive's own elastic limit; the card gives the headline and a line for each adhesive; Details holds the shear stress at the places reported and each adherend's force at every step boundary.
- The FEA start's tree offers "Bonded joint"; its chat's chips and the kinds a model may offer are unchanged (`SAID_KINDS`, `ASKED_KINDS` leave the joint out) until slice 3 reads a joint in words.
- The page's tests draw from the engine's answers to its example (`lib/joint-example.json`), written by `scripts/joint-fixtures.py` and checked against the API by `api/tests/test_joints_api.py`.

**Evidence.** `npx tsx --test tests/joint.test.ts`: 5 passed (the table's paths, steps and adhesives added and taken out, a kept joint read back, the headline's words). `BROWSER_CHANNEL=chromium npx playwright test --config playwright.studio.config.ts tests/browser/joint.spec.ts tests/browser/workspace.spec.ts tests/browser/repair.spec.ts`: 43 passed (2026-12-08): the joint picked at the FEA start opens on the example with what it leaves out above the drawing; a change, a step and an adhesive are sent and worked; with no load each adhesive is shown at its limit; a refusal is shown in the engine's words beside the last answer. `npm test`: every website test passes.

## Amendment 2, 2026-12-08 (a joint stated in words)

**Context.** Slice 3: a customer states a joint in a sentence, as an engineer writes one (two adherends, the steps and each adherend's thickness in them, an adhesive and a load), in inches or millimetres, with thicknesses often given as plies of a stated thickness. The page held no chat, and the planner had no tool for a joint.

**Options.**
- The repair's planner, with the joint's words added. Rejected: the record keeps a joint's words apart from a repair's, and the repair's paths (parent, patch, cover, hole) do not fit two parts joined.
- A planner of the joint's own on the planner of ADR-0144: one call to the model, the same checks, one approval, the joint's table sent with the sentence as a repair's is. Chosen.
- The model writes the table itself. Rejected: it would convert units and multiply plies, and every number in a plan must be one the sentence writes (ADR-0001, ADR-0144).

**Decision.**
- Two tools: `describe` (the joint or any part of it, each value under a fixed path with the unit written beside it, and `whole` when the sentence states a joint of its own, so nothing of the joint on the page is kept) and `answer`. Paths: the units; each adherend's modulus, name and ply thickness; the steps' count and each step's (or every step's) length, thicknesses, thicknesses as a number of plies, and own moduli; the adhesives' count and each one's shear modulus, thickness, shear strength and name; the load; the stations' divisions, only when the sentence asks for each step in that many parts.
- The engine makes the description (`describe_joint`): units first, every value it keeps converted to them; counts cut or add rows; a row stated whole replaces the row; a thickness in plies is multiplied out by the engine with the adherend's ply thickness, which must be stated with them. The joint it leaves is read as any table, so a value missing is refused in its words, and the model asks back. `described_words` gives the step's line: each row's values in the table's units, a thickness in plies with its count, and a value typed in another unit shown as typed with the table's value beside it ("the load 3000 lb/in (525.381 N/mm)"), as a repair's line shows it; the real-model check of 2026-12-08 found a line showing only the converted value, so the engineer could not see what they typed.
- The checks: a quote of the sentence; every number the sentence's, a unit as written beside it and none dropped where the sentence writes one; a name in the sentence's words; an adherend or adhesive named in a change only with what it is made of; one description, before any answer. The model is shown the joint's values with their units and never a name (R-11).
- `POST /v1/workspace/joint-plans`, `GET` and `/approve` and `/steps/{n}`, as a repair's (`agent_plans.kind` `joint`, no project, migration 0022). The approval makes the description and works the joint by hand; the page takes that joint and answers each answer step.
- The page's chat (`joint-chat.tsx`, `lib/joint-chat.ts`): a question of the result is answered from the engine's answer by the page's own patterns, model or not (where the shear stress is largest, the elastic limit load with Yes or No when asked so, each adherend's force at every step's end, what the calculation leaves out); any other sentence is the planner's where a model reads, and with none the chat says to change the joint in the model tree.
- Bank `tests/assistant-questions/joint.json`: 14 questions on joints of our own.

**Evidence.** `cd engine && uv run pytest -q tests/test_joint.py`: 36 passed. `cd api && uv run pytest -q tests/test_joint_planner.py tests/test_assistant_questions.py`: 62 passed. `npx tsx --test tests/joint-chat.test.ts tests/assistant-questions.test.ts`: all pass. `BROWSER_CHANNEL=chromium npx playwright test --config playwright.studio.config.ts tests/browser/joint.spec.ts tests/browser/plan-kinds.spec.ts`: 8 passed (2026-12-08). No real-model run yet: the joint bank's `live` questions wait for the Assistant check.

## Amendment 3, 2026-12-08 (a joint's words open its page)

**Context.** Until now the words for a bonded joint led nowhere of its own. The FEA start, the start box and the CAD assistant read "a step-lap joint" as a patch repair (ADR-0135's repair words named it), and a sentence that stated a joint was sent to the start box's draft, which has no joint template, or was read as a plate by its panel. The joint's page, with its own planner since amendment 2, was reached only by its pick in the FEA start's tree. The founder chose to offer bonded joints directly (2026-12-08 00:13 UTC, decision card), and the build's terms say to route by what is joined: a scarf or stepped repair is still a repair.

**Options.** (1) Keep a step-lap joint a repair's words, and reach the joint by its pick only: rejected, since a customer who states a joint is taken to a repair page that cannot hold it. (2) Teach the model reading a question (`/v1/workspace/questions`) the joint as a kind to offer: not now, since that model is offered only coupon and wing today (`ASKED_KINDS`) and a repair is reached by fixed words too. (3) Fixed words for a bonded joint, read after a repair's, everywhere a repair's are read: chosen.

**Decision.** `readJoint` in `lib/work-intent.ts` reads a bonded joint's own words: a bonded or adhesive joint, a lap joint or splice (single, double or stepped), a strap joint, an adherend, "joint" said alone, and "jiont". A repair's words win: `readRepair` is tried first, and a stepped lap or a scarf said with what it mends (repair, patch, damage) is a repair; a scarf joint stays a repair's, since the joint's page has no scarf. As before, a statement asks for the work and a question only names it.
- The FEA start opens the joint's page for a statement and offers it under the answer to a question. The sentence goes with it by ADR-0124 amendment 1's rule (`carriedTo` in `lib/work-intent.ts`): one that says more than the kind is sent once by the joint's chat, as typed, when it knows whether a model reads; one that only asks for a joint heads the talk, answered by the page it opened.
- The start box sends a joint to the FEA start with the sentence, never to a draft: its panel is not a plate to draft.
- The CAD assistant opens the joint's page too: a joint has no shape to make there.
- Every kind is offered as words at the FEA start (`SAID_KINDS`), the joint's "Set up a bonded joint" among them. The model reading a question is still offered coupon and wing only.

**Evidence.** `npx tsx --test tests/work-intent.test.ts tests/draft.test.ts tests/cad-shape.test.ts tests/assistant-questions.test.ts`: all pass, the repair's words (ADR-0135's own test) still read as a repair. `BROWSER_CHANNEL=chromium npx playwright test --config playwright.studio.config.ts tests/browser/joint.spec.ts tests/browser/repair.spec.ts`: 26 passed (2026-12-08). Questions: `sections.json` (5), `draft.json` (1), `cad-page.json` (1).

## Amendment 4, 2026-12-08 (answers on the result)

**Context.** Slice 4 of the Decision: answers on the result, "the shear stress at a place, an adherend's force, each adhesive's limit". After amendment 2 the page answered the largest shear stress, the elastic limit load, each adherend's force at the steps' ends and what the calculation leaves out. It could not answer at a place the stations do not hold ("the shear at the middle of step 2", "the force in the strap 0.5 in from its tip"), nor say how much of the load each step passes. The page computes no number (ADR-0001): reading a value between two stations would be the page's own interpolation.

**Options.** (1) Interpolate between the stations on the page: rejected, a number the engine did not give. (2) Have the planner raise the stations' divisions until a station falls on the place: rejected, it changes the joint the engineer keeps to answer a question, and a distance such as 0.3 in falls on no division. (3) Let the engine report places asked for besides its stations, and let the page ask for one with a copy of the joint it holds: chosen.

**Decision.**
- **The engine** takes `[stations] at`, at most 20 places, each a step and a fraction of it (0 its start, 1 its end) or a distance `x` from the joint's start in the table's length unit or the unit it names. A distance on a boundary is the end of the first step, as the stations list it. Each state reports `places`: where each one is, the shear stress there and each adherend's force there, from the step's closed form (ADR-0130). Each state also reports `step_loads`: the load each step's adhesive passes from the load-in adherend to the load-out one, the rise of the load-out force across the step. A place off the joint, a step that is not one of the joint's, a fraction outside 0 to 1, or a unit that is not a length is refused in words. A change of unit system converts a distance in the table's own unit and keeps one stated with its unit.
- **The page** reads a place in words: a step's start, middle or end ("midle" too), the joint's start, far end or tip, "x = 12", "at 12 mm", "0.3 in from the start". A number is a place only with a length unit or after "x =", so "at 250 N/mm" is a load. A short question at one place is asked of `POST /v1/joints/analyze` with a copy of the joint the page holds and that place. It is answered from the reply, under the load or "at its elastic limit" when asked there, with the shear stress or, when the force is asked for, each adherend's force. Nothing the page holds changes. A refusal is said in the calculation's words.
- From the answer it holds, the page also answers the load each step passes (one step, the most with a tie kept, or each) and the shear stress at every station.
- **The planner's** answer step is told it may answer at one place and each step's load. An answer step at a place is answered on the joint the approval left, the same way.

**Evidence.** `cd engine && uv run pytest -q tests/test_joint.py`: 47 passed: a place by step, by distance and in inches is Volkersen's closed form for one balanced step, shear and both forces, to 10⁻⁹; a place on a boundary has the boundary's forces; the steps' loads sum to the load and are the boundaries' differences; places and steps' loads scale to the elastic limit; nine refusals in words. `cd api && uv run pytest -q tests/test_joints_api.py` (the fixtures are the API's own answers, places included) and the planner, record and bank suites: 555 passed. `npx tsx --test tests/joint-chat.test.ts tests/assistant-questions.test.ts`: all pass; bank `joint.json` gains 10 questions. `BROWSER_CHANNEL=chromium npx playwright test --config playwright.studio.config.ts tests/browser/joint.spec.ts`: 6 passed (2026-12-08).

## Amendment 5, 2026-12-08 (every value the page answers, shown on it)

**Context.** The founder's rule for reports of a solved problem (2026-12-08): a report shows the software itself getting the values, on the page a customer uses, not values read from files. Under Details the page showed the shear stress at the places reported for every adhesive, but each adherend's force at the steps' boundaries for the first adhesive alone, and the load each step passes (amendment 4) only in a chat answer. A joint with two adhesives had half of its forces shown nowhere.

**Options.** (1) Leave the forces to the chat: rejected, a value a customer must ask for is not on the page, and the tables are where the page lays the answer out. (2) A forces table for each adhesive: rejected, two or more tables of the same rows to read side by side. (3) One forces table in which each adherend heads a group with a column for each adhesive under it, so the same adherend's forces stand side by side and the table fits the Details column, and one table of the load each step passes, a column for each adhesive: chosen. A pair of columns for each adhesive, each headed by the adhesive and the adherend's full name, was tried and ran past the column's width with two adhesives.

**Decision.**
- Under Details, "Forces at the steps' boundaries" holds every adhesive the page shows at the chosen basis: each row a step boundary, named ("Start of step 1", "Between steps 1 and 2", "End of step 4") beside its distance. With one adhesive, a column for each adherend; with several, each adherend heads a group (its name and unit) and each adhesive has a column under it, the heads wrapping so the table fits.
- "The load each step passes" follows it when the answer reports `step_loads`: a row for each step, a column for each adhesive.
- Both follow the stage's switch between the load stated and each adhesive's own elastic limit, and say which in their captions. The page words the tables (`forcesTable`, `stepLoadsTable` in `lib/joint.ts`); every number is the engine's.

**Evidence.** `npx tsx --test tests/joint.test.ts`: 6 passed; the tables' cells are the engine's answers to the example with one adhesive and with two (`tests/fixtures/joint/example-two-adhesives.json`, written by `scripts/joint-fixtures.py` and checked against the API by `api/tests/test_joints_api.py`: 15 passed). `BROWSER_CHANNEL=chromium npx playwright test --config playwright.studio.config.ts tests/browser/joint.spec.ts`: 7 passed (2026-12-08); a second adhesive typed on the page shows its own force column under each adherend and its step loads, the table no wider than its column, and the switch to each elastic limit changes both tables.

## Amendment 6, 2026-12-15 (a quantity asked at the elastic limit)

**Context.** The page reads each answer step of a joint's plan with its own patterns (`jointQuestion` in `lib/joint-chat.ts`). They tested for the elastic limit before the shear stress at every station and before the forces, so a step that asked for the shear stress along the bondline, or each adherend's force at the steps' ends, "at the elastic limit load" was read as the elastic limit question and answered with the limit loads. A plan's three answer steps then gave the same answer three times, and the stations and forces reached the engineer only in the tables under Details. Under a load stated, the forces answer also ignored "at its elastic limit", which the stations and step-load answers already followed.

**Options.** (1) Ask the planner to word its answer steps without the limit: rejected, the engineer and the planner may both name the state a quantity is asked in, and the page must read either. (2) Test the stations and forces before the limit: rejected, "how much load can it carry" and "what forces act at the limit" would then turn on word order. (3) Read a phrase that names the state ("at the elastic limit", "at its elastic limit load", "at their elastic limits", "at each adhesive's elastic limit load") as the state alone: the question is the limit only when the limit is asked for beyond that phrase, or nothing else is; the forces answer, like the others, is given at the limit when the question says so: chosen.

**Decision.** `jointQuestion` takes the state phrase (`AT_LIMIT`, now also "their", "each adhesive's", a name's possessive, "own" and plural limits) out before it tests for the limit; a question still names the limit when it asks for it in other words ("each adhesive's elastic limit load", "is it still elastic at this load?") or asks for nothing else ("what is the load at its elastic limit?"). The forces answer passes the question's state to `stateOf`, as the stations and step-load answers do. Every number is the engine's.

**Evidence.** `npx tsx --test tests/joint-chat.test.ts`: 7 passed, with made-up questions in both forms; `tests/joint.test.ts`, `tests/assistant-questions.test.ts`, `tests/plan-kinds.test.ts` pass (78 tests in all), and `npm run typecheck` is clean (2026-12-15).

## Amendment 7, 2026-12-15 (places named along every step, and what the calculation leaves out)

**Context.** An unseen joint problem, sent once on the live site, asked for the adhesive's shear stress at each step's ends and its midpoint, and for the limits of the method. Three things fell short. The planner may set the stations' parts of each step (`stations.divisions`) only from a count the sentence writes, so a midpoint named for each step set nothing and the page kept the steps' ends. The page's own reader (`jointQuestion`) did not read a shear question naming each step's start, middle and end as the stations question, and answered with the joint's summary. And the answer tool's words did not offer what the calculation leaves out, so the planner listed that question as not something it could set, though the page holds the words (`JOINT_LEAVES_OUT`).

**Options.** (1) Let the model write the parts as a number it works out from the place words: rejected, a number the sentence does not write is the model's, which no planner may give (ADR-0001). (2) A fixed table from the sentence's own word for the places to the parts it makes, as the count words are read ("five" is 5): "middle" (and its other spellings) is 2 parts, "thirds" 3, "quarter points" 4; the word must be the sentence's: chosen. (3) For the page, read places named along every step as the stations question, and read "leaves out", "limitations", "assumptions", "not modelled" and "neglects" as the question of what the calculation leaves out; the answer tool names that question: chosen.

**Decision.**
- `stations.divisions` takes a count the sentence writes or one of the place words in `PLACE_PARTS` (`joint_planner.py`) the sentence writes, which the table turns into the parts of each step. Any other value is refused with what may be written. The path's words name the three.
- `jointQuestion` reads a step's start, end, middle, quarter or third points named along every or each step, with a shear stress, as the stations question; the forces question at every step's end is unchanged. A question that names places along every or each step (or every station or boundary) is never the one-place question, even when it also names the joint's start: on a later live send, a forces question naming the joint's start beside every step's end was answered at the start alone.
- The `answer` tool's words add what the calculation leaves out; the page answers it with what the model is and what it leaves out, as it answers peel or yielding.

**Evidence.** `api/tests/test_joint_planner.py`: 27 passed, with the place words, a count not written and a place word not written; `npx tsx --test tests/joint-chat.test.ts tests/assistant-questions.test.ts`: 60 passed, with four new questions in the joint bank; `api/tests/test_tool_list*.py`, `test_specialists.py`, `test_orchestrator.py`, `test_planner_kinds.py`: 174 passed; `mcp-server`: 429 passed (2026-12-15). A real-model check of the joint bank is owed before merge (the path's and the tool's words change what the model reads).

## Amendment 8, 2026-12-15 (asked which adhesive gives the higher load, the answer names it; not yet confirmed by the founder)

**Context.** With several adhesives the limit answer's headline names the lowest elastic limit, because that one governs. Asked "which of the two gives the higher load?", the page gave that headline and each adhesive's limit: every number right, and the adhesive asked for never named. A which-question is answered by naming the thing first.

**Options.** (1) Leave it: with two adhesives the reader can work it out. Rejected: the question asked was not answered, and with three it cannot be worked out from "the lowest". (2) Name the adhesive asked for in the heading, and always say the highest beside the lowest when there are several. Chosen: the second part answers a comparison in any wording, without a pattern for each.

**Decision.** `jointAnswer` for the limit, with more than one adhesive that has a limit: a line "The highest elastic limit is <name>'s, <value>." follows the headline (or that the limits are equal); and when the question asks which, with a word for the higher or for the lower, the heading is "<Name> has the highest (lowest) elastic limit load, <value>". The headline, each adhesive's line and the sentence that this is not a strength are as before. One adhesive is answered as before.

**Evidence.** `tests/joint-chat.test.ts` on the page's own fixture of two adhesives: four wordings asking for the higher, two for the lower, one asking for neither, and one adhesive. A question in `tests/assistant-questions/joint.json`.

## Amendment 9, 2026-12-15 (a load stated as a total force on a width, and a load's unit written in words; not yet confirmed by the founder)

**Context.** Two ways engineers write a joint's load could not be set. (1) "The strap is 40 mm wide and is pulled with 6 kN": the joint takes a load per unit width, the planner had one place for it, and the model may not work a number out (ADR-0001), so it asked for the load per unit width, was answered in the same words, and asked again. (2) "150 N per mm of width": the planner hands the unit on as written and the engine knows only the slash spellings, so the plan was refused for its unit. A coupon's load written either way is already read (ADR-0088 amendments 8 and 11).

**Options.** (1) Let the model divide and state the load per unit width. Rejected: a number the sentence does not write, which the quote check refuses, and rightly. (2) Ask the engineer for the load per unit width. Rejected: they stated the load; asking for arithmetic is the fault. (3) Two more values a description may state, `applied.force` and `applied.width`, each held to the sentence as every value is, and the engine divides. Chosen, as a thickness counted in plies is multiplied out by the engine (amendment 2). (4) For the unit: add each spelling to a table. Rejected for the one reader a coupon's load already has, `proposals.line_load_unit`, which reads "N per mm", "N per mm of width", "lb per inch", "kN for every metre".

**Decision.** `describe_joint` takes `applied.force` (in N, kN, lb or kip, its unit always stated) with `applied.width` and keeps `applied = {load, width}`: the load per unit width it worked out, and the width. A force with no width, a force beside a load per unit width, and a width with no load are refused in words. The table's `applied.width` is optional and may also stand beside a load stated per unit width; a load per unit width stated anew with no width leaves none. With a width, `joint_report` also gives `width`, `total` (the unit of a total force, N or lb, and the load stated as that total) and each adhesive's `elastic_limit_total`; the page says them in one line, "On the 40 mm width: 6,000 N applied; the elastic limit is ...", on the card and in the limit answer, and the model tree shows the width under the load. In the planner the unit of a load per unit width that is not one of the engine's is read by `line_load_unit` into the engine's spelling, and a force's unit from its common spellings; the words are still required to be the sentence's.

**Evidence.** `engine/tests/test_joint.py` (the division in two unit systems, the totals, the width kept and converted, five refusals), `api/tests/test_joint_planner.py` (a force on a width planned as written and a worked-out load refused; six wordings of a unit; four force spellings), `tests/joint.test.ts` (the totals line), three questions in `tests/assistant-questions/joint.json`. No real-model evidence yet: the joint bank's real-model check is owed.

**Not decided here.** The joint's finite element check (ADR-0231) asks for the joint's width as its own value; using the width stated here for it is left to that record.

## Amendment 10, 2026-12-18 (the limit beside the load as a number, and three wordings read; not yet confirmed by the founder)

**Context.** Four things an engineer asks of a joint were set up or answered short, every number shown being right. (1) "What is the reserve over the load?" and "is the load under the limit, and by what factor?": the answer gave the load and the limit and left the division to the reader. (2) "At both ends of each step and at its mid-length": the planner reads middle, midpoint, halfway and centre for the middle of every step, and not mid-length, so only the steps' ends were reported. (3) "What does the method not account for?" was answered with the limit sentence: the page reads "leaves out", "limitations" and "not accounted for", not "not account for". (4) "Where is the adhesive most highly stressed?" was answered with the headline, the place under Details: the page's pattern wants the word "stress", not "stressed".

**Options.** For (1): (a) let the page divide. Rejected: the page computes no number (ADR-0001). (b) The engine gives the limit beside the load. Chosen. For (2) to (4): (a) send every such question to the model. Rejected: the page's patterns answer at once and for nothing, and the planner's place words are a table by design (amendment 7), so a word missing from it is a word to add. (b) Add the words. Chosen, with the words engineers use for the same thing, not only the ones met.

**Decision.** `joint_report` gives each adhesive a `reserve` when both a load and a limit exist: `factor` (the limit over the load), `percent` (what the limit is above the load, as a share of it) and `above` (the difference, in the joint's unit of load); below 1 and negative past the limit. The limit answer says it in one sentence, "The elastic limit is 1.5 times the load stated: a reserve of 50 %, ... above it" (or "the load is ... over it"), for each adhesive when there are several; a question of the reserve, the margin, the headroom or "by what factor" is the limit's question. The planner's `PLACE_PARTS` takes mid-length, midway and half-way as the middle (2 parts), and the path's words name them. On the page, "not account for", "not taken into account", "not consider", "what does it ignore" are the question of what the calculation leaves out; "stressed" counts as "stress" in the largest-stress question, with "most", "worst" and "critical point".

**Evidence.** `engine/tests/test_joint.py` (the reserve under, over and with no load), `api/tests/test_joint_planner.py` (three words for the middle, each refused when the sentence does not write it), `tests/joint-chat.test.ts` (each wording, the sentence under and over the limit, and that "which step carries the most load" is still the steps' question), five questions in `tests/assistant-questions/joint.json`. No real-model evidence yet.

**Known and left.** A question typed on the page that names the middle of every step while the stations are the steps' ends is answered with the stations as they stand; only a sentence the planner reads sets the parts.

## Amendment 11, 2026-12-18 (limits compared as a number, one adherend's force at a place, and every adhesive in an answer; not yet confirmed by the founder)

**Context.** Six things were answered short or worded badly on joints with two adhesives or a force asked at a place, every number shown being right. (1) "Which adhesive carries more before its limit, and by what percentage?": the answer named the adhesive and gave both limits, and left the percentage to the reader. (2) With both adhesives past their limit, the headline named only the lowest as past it. (3) "The stress at the start and end of each of the four steps, for each adhesive" was not read as the stations' question ("each of the four steps" is not "each step"), and the stations and forces answers gave the first adhesive alone. (4) "How much load is the strap carrying at x = 12 mm?" was headed by the adhesive's shear stress there, the force one line below; "what force has passed into the skin at s = 12 mm?" was not read as a place at all, a place being read only after "x =". (5) "What pull takes each adhesive to its shear strength, and does the load stay below it?" was read as no question the page knows and answered whole. (6) A model that quoted "Adhesive A is a film" as the adhesive's name made every answer read "Adhesive A is a film has the highest limit".

**Options.** For (1): (a) let the page divide the two limits. Rejected: the page computes no number (ADR-0001). (b) The engine gives each limit beside the lowest. Chosen. For (3) and (4): (a) one answer per adhesive, asked again for the others. Rejected: "for each adhesive" is the question. (b) Every adhesive in the one answer. Chosen. For (6): (a) change the planner's words for a name. Rejected for now: the words are right ("words of the sentence") and a change of words needs a real-model run to show it helps. (b) Cut the name where what the sentence says of it begins. Chosen: certain, and the name is still the sentence's words.

**Decision.** `joint_report` gives each adhesive `above_lowest` when two limits or more exist: `factor`, `percent` (what its limit is above the lowest, as a share of the lowest) and `above` (the difference, in the joint's unit of load); the lowest reads 1, 0 and 0. The limit answer's "highest" line carries it ("... : 13.6 % above paste's (46.3 N/mm more)"), the heading too when the question asks by how much; with three adhesives or more each line carries its own. The headline says "Both adhesives are past their elastic limit" (or every adhesive, or how many of them) when more than one is. The stations answer gives every adhesive's value on each station's line and the forces answer each adhesive's list under its name; "each of the four steps" is every step. At a place, a question of force (force, load, pull, carrying, passed into, transferred, and not naming shear or stress) that names one adherend, by a word of its name the other's does not hold or as load-in or load-out, is headed by that adherend's force, the place in the first line; with several adhesives it gives that adherend's force with each. A distance written with another letter is a place when its length unit is written ("s = 12 mm"), so "E = 70 GPa" and "t = 2" never are. The load that takes the adhesive to its strength or allowable, and whether the load stays below it, are the limit's question. A name ends where "is", "are", a comma, a colon or a bracket begins what the sentence says of it.

**Evidence.** `engine/tests/test_joint.py` (the comparison with two limits, one, none and no load), `api/tests/test_joint_planner.py` (four names cut or kept), `tests/joint-chat.test.ts` (the percentage in heading and line, both past the limit, every adhesive in stations and forces, a place by another letter and what is never one, one adherend's force heading the answer, the shear stress still the shear stress), four questions in `tests/assistant-questions/joint.json`. No real-model evidence yet.

**Known and left.** A number the sentence writes only to define its axis (the joint's far end) is listed on the plan's card as used by no step: true, and noise. Amendment 10's note on a stations question typed on the page still holds.

## Amendment 12, 2026-12-18 (steps stated by positions, measured from either end, and several positions asked at once; not yet confirmed by the founder)

**Context.** A joint is often dimensioned the way its drawing is: by positions along it ("the steps finish at ...", "from x = ... to ..."), and as often from the fitting's end as from the laminate's. The joint's table takes a step only by its length, from the joint's start. Two things followed on joints stated this way. (1) The planner could not state the steps: a length that is the difference of two written positions is not a number the sentence writes, and the plan's check rightly refuses it (ADR-0001, ADR-0139); the question back ("what is each step's length?") cannot be answered by an engineer whose drawing holds positions, so nothing was planned. (2) Had the steps been set, a place asked "at x = ..." on an axis that starts at the other end would have been answered at the mirrored place, silently. Behind these, not reached: several positions asked in one question ("at x = a, b and c") are read as one place or none.

**Options.** For (1): (a) let the planner subtract. Rejected: the planner computes no number. (b) Ask the engineer for lengths. Rejected: it is the product asking the engineer to do its arithmetic, and it is what failed. (c) The description states positions and the engine works the lengths out, as it multiplies plies out (amendment 2) and divides a total force by its width (amendment 9). Chosen. For (2): (a) the planner mirrors each position. Rejected, same reason. (b) Renumber the steps from whichever end the sentence measures from. Rejected: "load-in" and "load-out" would stop meaning what every answer says they mean. (c) The table keeps the end the positions are measured from; the engine reads a place asked by its x as a position on that axis and gives every place of the answer its position beside its distance from the start. Chosen. For several positions: (a) one answer step for each. Rejected: a question of five places becomes five cards. (b) The engine is asked at all of them at once (it already takes up to 20 places). Chosen.

**Decision.** A description may state `steps.<n>.from` and `steps.<n>.to`, positions as written, in place of a length, and `axis.from`, the end they are measured from (`load_in`, the joint's start, or `load_out`). `describe_joint` works each length out (`_lengths`): a step with both positions is as long as they are apart; a step stated by where it ends alone starts where the step before it along the axis ends, the first at the axis' zero; the steps must follow one another, and a gap, an overlap, a step that does not run forward, or a step stated both ways is refused in words. The table keeps the lengths, and `axis` (`from`, and `offset`, the position written at that end of the joint) only where it is not the joint's start at 0; a joint stated anew drops the axis of the one before. The steps stay numbered from the joint's start. The plan's card shows each position as typed with the length made of it ("from 9 mm, to 23 mm, so 14 mm long") and the end ("positions measured from the load-out end"). A place asked by its `x` is a position on that axis, and every station, boundary, place and peak of the answer carries `at`, that position, beside `x`; the report names the axis. The page says a position as the engineer measures it wherever it says one in words or in a table ("(24 mm as you measure it)", the tables' first column headed by whose full-load end it is from); the charts stay drawn from the joint's start, their labels the engineer's positions. A question that lists positions after one letter ("at x = 2, 5 and 11", "by s = ..., by s = ...") is a question at those places: the engine is asked at all of them and each is answered on its line, the shear stress, both forces, or the one adherend's the question names. The planner's words gain the three paths and one sentence ("never subtract one position from another, and never ask for a length the positions already give"); "working hardest" asks for the largest shear stress, and "taken up", "picked up", "still in" ask for a force.

**Evidence.** `engine/tests/test_joint.py` (positions give the joint stated by lengths; the same joint from its other end has the same limit and its places at the positions asked; an offset; another unit system; four refusals), `api/tests/test_joint_planner.py` (positions planned as written, a worked-out length still refused, the card's line), `tests/joint-chat.test.ts` (lists read and what is never one, the answer at each place, the engineer's positions in the peak, the forces and the tables), `tests/fixtures/joint/example-own-axis.json`, four questions in `tests/assistant-questions/joint.json`. No real-model evidence yet: the planner's words changed, so the joint bank's real-model run is owed before this is called ready.

**Known and left.** The check by the solid model (ADR-0231) still lists its places from the joint's start, and says so in its column head. A joint whose steps are given part by lengths and part by positions is taken only where each positioned step can be placed from its neighbours. The chart's readout under the pointer gives the distance from the start, said as such.

## Amendment 13, 2026-12-18 (a joint known however it is said, the part it names first not taking it, and six more wordings; not yet confirmed by the founder)

**Context.** Two statements of a bonded joint never reached the joint's page. (1) One named the two parts first and how they are joined after ("a lug bonded to a boom along a stepped lap"). The start box hands a statement to the part's page when the library's find names a design in it and no word of another kind of work comes before that name (ADR-0215 amendment 5); the joint's words came after, so it went to the part's page, whose agents said, rightly, that a shear-lag calculation of a joint is not theirs. (2) One never used a phrase the fixed patterns know (`JOINT`: "bonded joint", "stepped lap", "lap joint", "adherend"): one part bonded into another over a number of steps, the bond called a glue line. No first draft could be made and the pick offered FEA, CAD or Laminate. Behind them, not reached: positions listed after their own word ("at stations ..."), every step boundary, the load coming down to the limit as a percentage, a yes or no asked from the other side ("is it more than the bond can take?"), and two more ways to ask what is left out.

**Options.** For (1): (a) leave the order rule and teach the part's agents to send a joint on. Rejected: a second hop, a model call, and the statement has already been placed wrongly. (b) A joint's words anywhere in the statement keep it from starting as the part named first. Chosen: a joint always names the parts it joins, so "before the name" can never hold for it; a repair keeps the rule as it is ("repair the C-channel"). For (2): (a) ask the model where a statement no pattern reads belongs. Rejected here: the start box has that route for statements of something to make (ADR-0206 amendment 33), and it sent a joint to the part's model; the miss is the pattern's. (b) A second, structural pattern: one sentence says a part is bonded to, into or onto another over steps or a lap, and the statement names the adhesive, the glue line, the bondline or a shear-lag calculation. Chosen; both halves are needed, so a coupon's bonded tabs or a load put on in steps is not a joint.

**Decision.** `readJoint` reads a joint by `JOINT` or by that structure (`bondedOver` and `BOND_NAMED`; a point inside a number ends no sentence). `namedDesignStarts` returns false when the whole statement reads as a joint. On the joint's page: `jointPositions` reads positions listed after "stations", "positions" or "distances" as it reads them after a letter; "every step boundary" or "each change of step" asks for the stations; "come down", "back off", "too much", "can take" and "elastically" ask for the limit; past the limit the reserve's line says what the load would come down by to sit at it, as the engine's share of the load; a yes or no asked with "more than", "exceed", "too much" or "past" is answered "Yes, ... is past the elastic limit" or "No, ... is within the elastic limit"; "shortcomings", "weaknesses", "caveats" and "blind to" ask what the calculation leaves out. No planner's words changed.

**Evidence.** `tests/joint-chat.test.ts` (a joint with no name read, with a point in a number, four statements that are not one; a statement that names a library design first still a joint, a library part still a part; the six wordings; both yes-or-no polarities), three questions in `tests/assistant-questions/joint.json`.

**Known and left.** A joint said with neither a known phrase nor "bonded ... over steps" (riveted-and-bonded, "glued in a staircase") is still not read at the start; the pick it gets has no joint among its choices.

## Amendment 14, 2026-12-18 (the joining said with another verb; a joint the start does not read is sent on by the part's page; not yet confirmed by the founder)

**Context.** Amendment 13 left a joint said with neither a known phrase nor "bonded ... over steps" unread at the start. One came: the parts were glued, one stepped onto the other, and the word "bonded" was never used.

**Options.** (a) Add verbs to the pattern. (b) Let the reader that understands the statement send it to the joint's page. Both chosen: (a) costs nothing and no model call for the common verbs; (b) is the net under every other wording ([ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) amendment 32). Amendment 13 rejected (b) as the only way for a joint the patterns can read; it stays the second way.

**Decision.** `lib/work-intent.ts`: `BONDED_TO` also reads glued, cemented, adhered, stuck, spliced and lapped before the same prepositions (and "across"), and "stepped onto" or "stepped into"; "stepped" joins nothing before any other word, so a load stepped up or through its levels is no joint. `BOND_NAMED` also reads "glue" and "bond layer".

**Evidence.** `tests/joint-chat.test.ts`: three made-up joints said with these verbs are read; a coupon with glued tabs under a load stepped up, and a load stepped through levels beside a cured adhesive, are not.

## Amendment 15, 2026-12-18 (an answer says what its question asks for, and the page answers by that; not yet confirmed by the founder)

**Context.** A plan's answer step carried only the question's words, and the page chose which answer to give by its own patterns (`jointQuestion`). Each new wording needed a new pattern (amendments 6, 7, 10, 11 and 13 each added some), and a question the patterns misread was answered with another answer under its heading: on the live site, 2026-12-18, a question for the adhesive's shear stress at every station, worded with another name for a step, was headed by the elastic limit, its values only in the tables below. The model that planned the step had read the sentence and knew what was asked; nothing let it say so. A message of two questions that the patterns read was also answered by the page as its first alone.

**Options.** (a) More patterns. Rejected as the only way: the list never ends. (b) The model writes the answer. Rejected: every number is the engine's (ADR-0001). (c) The planner's answer step says which of the page's answers the question asks for, from a closed list; the page gives that answer with the engine's numbers. Chosen. The page's patterns stay for a place (they read where, and the engine is asked there), for plans kept before this, and for a question asked with no model.

**Decision.** The `answer` tool takes `asks`, one of `joint_planner.JOINT_ASKS` (limit, peak, stations, forces, steps, place, outside, whole), each said in the tool's words; the check refuses an answer without one; the kept step carries it as its `change` (`{asks}`). The planner's instructions say to choose by what the question wants and not by its words, and that a question asking two of them is two answers. The page (`askedOf`): a place its patterns read first; else what the step says; a place the step names that the patterns cannot read is answered at the steps' ends (the shear stress, or the forces); with nothing said, the patterns as before. `routeJointAsk` sends a message of two questions that read as different answers (or one as none) to the planner where a model reads; the same thing asked twice stays the page's.

The step's line says how the question was read, after it ("(read as: the elastic limit load)"), so the engineer sees it before approving. Two sentences more in the instructions, from the first real-model run of the bank on this change: a question that only names a value the joint already holds is an answer alone, with no describe step; a sentence that is not about the joint at all is listed as not read, with no question back. Among several adhesives under a load stated, the limit answer names the ones within their elastic limit there and the ones past it, and a question that asks which to keep, choose or use is headed by that (found on the live site the same day: such a question was listed as not offered, and no answer named the adhesive); it stays a statement of the elastic limit, with the line that this is not the joint's strength.

**Evidence.** `api/tests/test_joint_planner.py` (an answer's `asks` kept and carried; a missing or unknown one refused; the schema's list; the words shown), `tests/joint-chat.test.ts` (wordings the patterns do not read answered by what the step says; a place read first; the fallback; two questions routed), three questions in `tests/assistant-questions/joint.json` (count 23). A real-model run of the joint bank is owed.

## Amendment 16, 2026-12-20 (every place a question names is answered; not yet confirmed by the founder)

**Context.** A question at a place was read as one place (`jointPlace`), or as a list only when a sketch's letter or the word "stations" led it (amendment 12). On the live site, 2026-12-20, two questions named their places otherwise and each lost one: distances written as "at <a> and at <b>" were answered at the first alone, and a list of distances followed by a place in words (the middle of a step named by its order) was answered at the steps' ends, since amendment 15's fallback for a place the patterns cannot read is the steps' ends. Neither answer said a place was left out.

**Options.** (a) The planner states every asked place as a station before the answer. Rejected as the only way: it changes the joint the engineer keeps, and the place route already asks the engine without changing anything (amendment 4). (b) The page reads every place the question names and asks the engine for all of them. Chosen. (c) The planner's answer step carries the places as typed values. Not chosen now: the page's reading covers the wordings seen, and a typed list can follow if it does not.

**Decision.** `jointPlaces` (`lib/joint-chat.ts`) returns every place a question names, in the order written: a letter's list as before; distances after "at", each with its unit, or the unit one of them carries, or none when the list is measured from somewhere (the joint's own unit and axis); and each step's named place, the step said by its number or its order ("the first step", "the last step", "the 2nd step"). A number followed by another kind of unit, a count or a size is no distance, and a list's last number with a load's unit behind it is the load asked at. `withPlaceAsked` asks the engine for all of them, and `jointPlaceAnswer` (unchanged) gives one line a place. When the plan's reader says a question asks at a place (`asks` = place, amendment 15), `askedOf` now sends it to the place route whenever any place can be read, bare numbers after "at" included; only with none readable does it fall back to the steps' ends.

**Evidence.** `tests/joint-chat.test.ts` (distances after "at", a step by its order, both together, what is not a distance, the reader's place read loosely, the engine asked for every place), two questions in `tests/assistant-questions/joint.json`. No model's words change, so no real-model run is owed.

## Amendment 17, 2026-12-21 (whether the joint stays elastic, at the load the question names; not yet confirmed by the founder)

**Context.** "Is it still elastic at twice the load?" of a joint at 250 N/mm with a limit of 386.1 N/mm was answered "Yes, it stays elastic at 250 N/mm".

**Options.** (1) Send every question that names a load to a model. Rejected: the page already holds the answer. (2) Give the answer at the load stated and say so. Rejected: its Yes or No is not that of the load named (criterion 1). (3) Compare the load named with the limit, and give no Yes or No where the two are not alike (chosen).

**Decision.** `loadAsked` in `lib/joint-chat.ts` judges the limit at the load named, a load per width in any unit or a multiple of the load stated (ADR-0099 amendment 12); a load of another kind gets the limit and no Yes or No. "Is the elastic limit more than twice the load?" asks it from the limit's side, so Yes means within it.

**Evidence.** `npx tsx --test tests/joint-chat.test.ts`: all pass; one question more in the `joint` bank.

## Amendment 18, 2026-12-22 (a step's own shear, and an adherend's stress said not to be given; not yet confirmed by the founder)

**Context.** "The peak shear in step 2" was answered with the whole joint's, and "the largest stress in the titanium" with the adhesive's shear.

**Decision.** A step named is answered with the largest of the engine's values along that step. A stress in an adherend, along it or in its plies, is said not to be in this answer, with the force per unit width it does give.

**Evidence.** `npx tsx --test tests/asked-stress.test.ts tests/joint-chat.test.ts`.

## Amendment 19, 2026-12-22 (the answer says what of it is still the example's, and when the last message changed nothing; not yet confirmed by the founder)

**Context.** As on the repair's page ([ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md) amendment 2): a joint stated in words whose plan was refused left the example joint's elastic limit on the page, unlabelled.

**Decision.** The same two lines above the joint's headline, on the card and in the right column. The parts named are the adherends' moduli, the steps, the adhesive and the load.

**Evidence.** `npx tsx --test tests/worked-with.test.ts`; `tests/browser/joint.spec.ts` plays a refused plan, then an approved one, and reads the lines come and go.

## Amendment 20, 2026-12-22 (a step may be stated by half its length; not yet confirmed by the founder)

**Context.** Textbooks and reports write an overlap as 2c and give c. A joint stated so was asked for its step length, which it had given, because a plan may state only numbers the sentence writes and must never double one.

**Decision.** A description takes `steps.<n>.half_length`. The engine doubles it, as it multiplies out plies and subtracts positions, and the step's line shows both ("half length 8 mm, so 16 mm long"). A step is stated once: by its length, by half of it, or by positions.

**Evidence.** `engine/tests/test_joint.py`, `api/tests/test_joint_planner.py`; one question more in the `joint` bank. The path and one sentence of the instructions are new to the model: a real-model check of the joint bank is owed.

## Amendment 21, 2026-12-22 (an adhesive with a stated plastic strain is worked to the load it fails at; not yet confirmed by the founder)

**Context.** The joint's answer stopped at the adhesive's elastic limit. "What load fails the bond" and "how much of the overlap has yielded" could not be answered, and a load above the limit was drawn with a stress the adhesive cannot hold ([ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md) amendment 2 has the solver).

**Options.** (1) Assume a plastic strain for an adhesive that states none. Rejected: a value nobody stated would set the load. (2) A page of its own for a yielding joint. Rejected: it is the same joint with one more number. (3) One more number of the adhesive, and the answer past the limit only where it is stated (chosen).

**Decision.**
- `adhesives.<n>.plastic_strain`, or `plastic_ratio` (times the elastic strain), or `failure_strain` (the total). The engine turns each into the plastic strain, so a model never computes it. A percentage is read as one. Without the number every answer is as it was.
- The report gives the failure load beside the elastic limit, never in its place, and each says its name. Under a load between the two the shear stress is the yielding adhesive's and the yielded length is given at each end of each step; above the failure load there is no state, and the answer says so.
- The planner's answer step may ask for `failure` and `yielded`. A failure load asked of an adhesive with no plastic strain is answered with the elastic limit, said to be that, and what to state for the other.
- The page shows the joint under its load, at the elastic limit or at the failure load, shades the yielded lengths and draws the adhesive's strain.
- Every failure load says it is the adhesive's: an adherend may break first, and this page does not work that out.
- The finite element check (ADR-0231) has an elastic adhesive only, so a load past the elastic limit is refused there.

**Evidence.** `engine/tests/test_yielding_lap.py`, `api/tests/test_joint_planner.py`, `api/tests/test_joints_api.py`, `tests/joint.test.ts`, `tests/joint-chat.test.ts` and `tests/browser/joint.spec.ts`; the stored answers of joints with no plastic strain did not change. Three questions more in the `joint` bank. The paths and the answers are new to the model: a real-model check of the joint bank is owed.

## Amendment 22, 2026-12-22 (a shear load in the joint's plane, alone or with the load along it, and the end that yields first; not yet confirmed by the founder)

**Context.** A joint took one load, along its length. The bond of a web or of a skin splice also carries a shear load in its plane, and "how much shear can it take with this tension on it, and which end yields first" could not be stated or answered ([ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md) amendment 3 has the solver).

**Options.** (1) Work the in-plane shear modulus out from each adherend's modulus where none is stated. Rejected: that holds for a metal and not for a laminate. (2) Let the model work a load given as a share of its own limit. Rejected: a model never computes a load. (3) The in-plane shear moduli, the shear load and the loads held are values of the description, and the engine works each case (chosen).

**Decision.**
- `adherends.<side>.shear_modulus`, `steps.<n>.<side>_shear_modulus` and `applied.shear`. A joint that states no in-plane shear modulus is answered as it was, and one that is only sheared may leave the moduli along the joint out.
- `held.<n>` holds one load while the other is raised to the elastic limit: the load along the joint or the shear load, as a value or as a share of its own elastic limit alone.
- The answer gives each load's limit alone, each limit with the other load held, and both raised together, each with the step boundary that yields first, or every one that does at once. Under both loads the stress is given with its two parts, and each adherend's shear load beside its force.
- The planner's answer step may ask for `combined`. "Which end yields first?" is answered with the place, whichever loads act.
- The page draws the loads the adhesive stays elastic under, one curve for each end that governs, with the loads stated and the cases asked on it.
- Past the elastic limit the two loads at once are not worked, and the answer says so. The finite element check (ADR-0231) takes no shear load and says so.

**Evidence.** `engine/tests/test_combined_lap.py`, `api/tests/test_joint_planner.py`, `api/tests/test_joints_api.py`, `fea/tests/test_joint_check.py`, `tests/joint.test.ts`, `tests/joint-chat.test.ts` and `tests/browser/joint.spec.ts`; the stored answers of joints with no in-plane shear modulus did not change. Three questions more in the `joint` bank. The paths and the answers are new to the model: a real-model check of the joint bank is owed.

## Amendment 23, 2026-12-22 (the adherends' shear through their thickness, and the answer against the bondline's thickness; not yet confirmed by the founder)

**Context.** A joint of composite adherends was answered as if they were rigid in shear through their thickness, and "how does the peak change with the bondline's thickness" could be answered one thickness at a time ([ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md) amendment 4 has the solver).

**Options.** (1) Assume a transverse shear modulus where none is stated. Rejected: a value nobody stated would raise the limit. (2) Answer with that shear alone. Rejected: near the bond's end the stress is above that answer, so the limit it gives can be too high. (3) Both answers, side by side, where the moduli are stated (chosen).

**Decision.**
- `adherends.<side>.transverse_shear_modulus`, both or neither, and a step's own. `transverse.share` is the share of each thickness that shears with the bond, a third when not stated; a formula's divisor (`transverse.divisor`) is turned into it by the engine.
- The answer is worked with that shear. Beside it the report gives the largest stress and the limits without it, and with the other share in use. The chat and the page say that the largest stress and each limit lie between the two, and that the limit without it is the safer one, wherever a limit worked with it is said.
- `bondline.from` and `bondline.to` work each adhesive over a range of thicknesses besides its own, 25 of them evenly spaced in ratio unless `bondline.count` says otherwise. The adhesive's own answer does not change.
- The planner's answer step may ask for `transverse` and `bondline`. Asked about a thicker bond with no range stated, the chat says what to state.
- The finite element check (ADR-0231) refuses a joint that states transverse shear moduli, since its solid shears by other constants.

**Evidence.** `engine/tests/test_adherend_shear.py`, `api/tests/test_joint_planner.py`, `api/tests/test_joints_api.py`, `fea/tests/test_joint_check.py`, `tests/joint.test.ts`, `tests/joint-chat.test.ts` and `tests/browser/joint.spec.ts`; the stored answers of joints with neither did not change. Three questions more in the `joint` bank. The paths and the answers are new to the model: a real-model check of the joint bank is owed.

## Amendment 24, 2026-12-22 (a temperature change added to the load; not yet confirmed by the founder)

**Context.** A joint cured hot and used cold, or of adherends that expand differently, is strained with no load on it. A sentence that stated the two expansions and the two temperatures was answered as if it had not, and the load it was told to take was judged without them ([ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md) amendment 5 has the solver).

**Options.** (1) The stress of the change as an answer of its own, for the engineer to add. Rejected: the two add with their signs at each end of the bond, so a sum left to a reader is where the mistake is made. (2) One limit, the lower of the two ways. Rejected: it hides that the change can raise the limit in tension and lower it in compression. (3) The change in every answer, with its own part said beside the load's and a limit each way (chosen).

**Decision.**
- `adherends.<side>.thermal_expansion`, both or neither, and a step's own. `temperature` is the change itself, negative for cooling, or the `cure` and the `service` temperatures, whose difference the engine takes. Degrees are the joint's: Fahrenheit in the two US systems, Celsius in the others.
- With a change stated a load of 0 is allowed and the change alone is answered. Every stress, force and limit has the change in it. Beside them each adhesive says the largest stress of the change alone, the stress of each at both ends of the bond, its limit in tension and in compression, and what they are without the change.
- Where the change alone takes the adhesive past its elastic limit there is no limit and no load it fails at, and the answer says why.
- The planner states a change as the sentence writes it and never works one out. A change whose sign is against its words ("cooled by" with a rise) is sent back. Its answer step may ask for `temperature`. Expansions written "in/in/°F", in microstrain, or with a fallen power of ten ("6.5x10-6") are read.
- The page draws the change's stress dashed beside the total, and the model tree has a place for the expansions and the temperatures.
- A temperature change is not taken with a shear load in the joint's plane or a load held, and the finite element check (ADR-0231) refuses it. The adhesive's values are those stated at every temperature, and creep, which lets this stress fade, is said to be left out.

**Evidence.** `engine/tests/test_temperature_lap.py`, `api/tests/test_joint_planner.py`, `api/tests/test_numbers_read.py`, `api/tests/test_joints_api.py`, `fea/tests/test_joint_check.py`, `tests/joint.test.ts`, `tests/joint-chat.test.ts` and `tests/browser/joint.spec.ts`; the stored answers of joints with no temperature change did not change. Three questions more in the `joint` bank. The paths and the answers are new to the model: a real-model check of the joint bank is owed.

## Amendment 25, 2026-12-22 (which adherend or adhesive the sentence means; not yet confirmed by the founder)

**Context.** On the real-model check of the joint bank a sentence that gave a value to "the left one" and another to "the right one" was asked which of the two the load comes in through, on a joint whose adherends are named the left and the right laminate and are drawn so. The model is shown that a row has a name and never the name (R-11), so it could not know. Two more sentences worded the same way were planned, so the outcome varied from run to run. Two of the labels an answer step carries were also read against their question: "at every station" for the ends of each step, and "how much of the adhesive has yielded" for the plastic zone's length.

**Options.** (1) Show the model the names. Rejected: they are the customer's words, and the view leaves them out on purpose. (2) Say only that the page draws the load-in adherend on the left. Not enough alone: it does nothing for "the skin" or "the paste", and is wrong for a joint whose load-in adherend is named the right one. (3) The words the sentence itself shares with a name are given beside that row, and the drawn sides decide where no name does (chosen).

**Decision.**
- `_called` (`api/src/anisotropy_api/joint_planner.py`) gives an adherend or an adhesive `called_in_the_sentence`: the sentence's words that are in its name and in no other row's. Nothing the sentence does not hold is sent. A letter or a number is one only with the word before it, so "a plate" is not plate A.
- The planner's instructions say that these words point at that row, that left and right are otherwise the load-in and the load-out adherend as the page draws them, and that neither is asked about.
- The answer step says "the adhesive's shear stress along each step, its start and end included" and "the plastic zone's length and the adhesive's shear strain".

**Evidence.** `api/tests/test_joint_planner.py`; one question more in the `joint` bank. The questions that say left or right are owed another real-model check.

## Amendment 26, 2026-12-23 (a load at the elastic limit, and the units an answer is asked in; not yet confirmed by the founder)

**Context.** A joint worked at its own elastic limit, the load given to the digits the page prints, was said to be "past its elastic limit at 1,250 lb/in: the limit is 1,250 lb/in". A sentence asking for "the stresses in psi" was listed as something the page cannot do beside an answer in psi.

**Options.** (1) A tolerance in the engine. Rejected: the engine's comparison is right, and the words are what mislead. (2) The page compares the two as it prints them, as a repair's card does since ADR-0135 (chosen).

**Decision.** `atLimit` (`lib/joint.ts`): a load that prints as the limit is at it, in the headline, in the answer to whether it stays elastic, and in the reserve. With two loads at once the comparison stays as it was. `_asks_units_held` (`joint_planner.py`): words left unread that only name the units the joint is answered in are dropped; another unit, a place or a value in them keeps them on the card.

**Evidence.** `tests/joint-chat.test.ts`, `api/tests/test_joint_planner.py`.

## Amendment 27, 2026-12-23 (an adherend stated by the plies each step takes; not yet confirmed by the founder)

**Context.** A patch is often given as so many plies in so many steps of so many plies each. The description took a thickness, or a number of plies, for each step by its number, so the planner either had to work them out, which it never does, or ask for what the sentence had said.

**Options.** (1) The model writes each step's plies. Rejected: they are numbers the sentence does not write. (2) The description takes the plies each step adds, and the engine counts (chosen).

**Decision.** `adherends.<side>.plies_per_step`, with the ply thickness and, where written, all the plies (`adherends.<side>.plies`). `describe_joint` counts from the adherend's own tip: the load-out adherend's is at the joint's start, the load-in one's at the far end. Refused in words: a total that is not the steps times the plies in each, the plies in all with none for a step, no ply thickness, and a thickness given a second way. The plan's line gives every step's thickness, so the engineer sees which end is thin before approving. The other adherend is stated as before.

**Evidence.** `engine/tests/test_joint.py`; two questions more in the `joint` bank. Asked of the real model on 2026-12-23, both plans stated the plies as the sentence does, with no question back.

## Amendment 28, 2026-12-23 (the load a joint is expected to fail at, and what fails first; not yet confirmed by the founder)

**Context.** Asked at what load a repair fails and how, the page gave the adhesive's failure load and said that an adherend may break first. The founder approved a brief on 2026-12-23 ("Go, as written") for the load, what breaks first and where.

**Options.** (1) A failure load only when every value is stated. Rejected: with one strength missing the rest is still worth saying. (2) Typical strengths filled in from the material's name. Rejected: the answer would rest on a number the engineer never gave. (3) Every load that can be worked, the least of them where they decide it, and each missing value by name (chosen).

**Decision.**
- `adherends.<side>.tension_strength` and `compression_strength`, both optional, a stress along the joint. Without them every stored answer is as it was.
- With one stated, each adhesive's answer has `breaks`: the load the joint is expected to fail at in the direction of the load stated, what fails first (an adherend or the adhesive), the place, and the reserve on the load stated. Each adherend has its own load, and the load that breaks it where it carries everything.
- An adherend with no strength in that direction is listed as not checked, and the headline says so.
- An adhesive with no plastic strain that reaches its elastic limit first gives no expected load. The answer has both loads, the adherend's with the bond taken as elastic and the adhesive's elastic limit, and names the value that is missing.
- Under a shear load in the joint's plane the strengths are not checked, and where a temperature change alone yields the adhesive nothing is worked from there. Both are said.
- Wherever the load is given the page says that the bending of a joint or patch bonded on one side, peel, and the stress a hole or a cut raises are left out, and that each can make the real load lower.
- The planner states a strength as the sentence writes it, and its answer step may ask for `breaks`. "At what load does the adhesive fail" stays `failure`. With no strength stated the page's own answer says what it needs.

**Evidence.** `engine/tests/test_plate_failure.py`, `api/tests/test_joint_planner.py` and `tests/joint-chat.test.ts`; the checks against published cases, and the one not met, are in ADR-0130 amendment 6. Four questions more in the `joint` bank. The paths and the answer are new to the model: a real-model check of those questions is owed.

## Amendment 29, 2026-12-23 (an adherend stated by its plies, and the first ply to fail; not yet confirmed by the founder)

**Context.** With a laminate the engineer has a layup and a ply's values, not a modulus and a strength of the whole. An earlier pull request (531) added plies to the joint before the load at failure existed; this amendment takes its place.

**Options.** (1) A calculator of the laminate beside the joint, its modulus and strength carried over by hand. Rejected: the first ply, its angle and its mode would be lost. (2) The plies stated for every step. Rejected as the only way: a patch or a scarfed panel is one layup that ends ply by ply. (3) The layup of the whole adherend with the side its plies end at, and a step's own layup where it differs (chosen).

**Decision.**
- `adherends.<side>` takes `layup`, `ply_thickness`, `E1`, `E2`, `G12`, `nu12` and the five strengths `F1t`, `F1c`, `F2t`, `F2c`, `F6`, or a ply of the library by `library` and `dataset`; `plies_dropped_at` says whether its plies end at the `bond` or at the `outside`; `steps.<n>.load_in_layup` and `load_out_layup` give a step its own; `check.criterion` and `check.f12_star` choose how they are checked, maximum stress where none is chosen. Angles are from the load, the bottom face first.
- A step holds the plies its thickness is a whole number of, and any other thickness is refused. Which plies those are is never guessed: a step that holds part of a layup of several angles needs the side they end at. One angle alone is every ply's.
- Each step's modulus follows from its plies where none is stated. Plies and one strength of the whole are two ways to state one adherend, and both together are refused.
- The answer names the first ply to fail, its number from the bottom in that step, its angle, its mode, its stresses and the place. Where the plies are not all at one angle it says the joint starts to fail there, that the laminate may carry more, and that the cure's own stresses are left out. A ply with a strength missing is not checked, and what it lacks is named.
- A plan states the layup as the sentence writes it, compared ply by ply, so a lost "s" or repeat is refused. A ply material the sentence only names is not looked up by the plan: it asks for the values, and the server says before the question that the page's panel takes a ply from the library. The model had been told to say so itself, and its reply was refused for not ending in a question (Assistant check run 51403037852).
- One reader reads a layup for the engine's tables and the API's setups (`layup_text.py`, moved from the API).
- Without any of these every stored answer is as it was.

**Evidence.** `engine/tests/test_ply_failure.py`, `api/tests/test_joint_planner.py`, `tests/joint-chat.test.ts` and the browser test in `tests/browser/joint.spec.ts`; the stored answers in `tests/fixtures/joint/` that hold no plies did not change. Questions of plies in the `joint` bank; their real-model check is owed.

## Amendment 30, 2026-12-23 (each conversation has a joint of its own, kept with the engineer's account; not yet confirmed by the founder)

**Context.** One joint, kept in one browser: a second problem wrote over the first, and a reload lost the talk.

**Decision.** The joint and its name are the values of a conversation ([ADR-0235](ADR-0235-a-conversation-is-kept-on-the-server-with-the-joint-or-patch-it-is-about-and-only-the-person-who-had-it-can-open-it.md)), with what was said. The page opens on the one its address names (`?c=`), else the last one; the joint this browser held becomes the first. A plan waiting for its yes is still waiting after a reload; one whose approval was on its way says so and can be asked again. The 3D view of a solid check is not kept, only what its card said.

**Evidence.** `tests/browser/conversation.spec.ts`: two joints in two conversations keep their values and talk after a reload and in a second browser, a second account is told not found, and a page with an older copy does not write over a newer one. The same file passes against the API run locally behind its sign-in check (`CONVERSATIONS_LIVE=1`, `api/tests/two_accounts.py`).

## Amendment 31, 2026-12-23 (a joint is stated and answered in its conversation; not yet confirmed by the founder)

**Context.** The page opened on an example joint. In a conversation that is wrong twice: an engineer who leaves a value out gets a number worked with ours, and the answer is a line on a plan's card, with its drawing and graph on another view. The founder approved the brief for a workspace that opens on a chat, with hand calculations answered there (2026-12-23).

**Options.**
- *What an unstated value is.* (1) The example's, said to be so (amendment 19). Rejected: the number still looks like an answer. (2) Asked for by the model that reads the sentence. Not enough alone: it may fill one in. (3) The joint starts empty, and the engine's own reading of the table says what is missing (chosen).
- *What starts the work in the conversation.* (1) Approve, as beside the model. Rejected: a hand calculation changes nothing that cannot be undone, and the tap stands between a question and its answer. (2) Asking is the approval, with an undo (chosen).
- *Who words the answer.* (1) The model. Rejected (ADR-0001). (2) The page, from the engine's report (chosen).

**Decision.**
- **An empty joint.** A new conversation holds no joint. `joint_missing` (`engine/src/anisotropy_engine/joint.py`) names every value a stated joint lacks, and the planner's code asks for all of them in one question; no plan is kept until they are there. A description that states the joint and is refused for one value is not a joint left unstated: the reason is that value's, and nothing is asked for that the sentence gave. A load is not needed where the adhesive's shear strength is stated, nor a strength where a load is. "Start from the example" is a button in every view.
- **"Every step" of a joint with none yet.** A plan may write one overlap's values for every step and every adhesive. The adhesive is then the one stated, and so is the overlap where the sentence speaks of no steps. Where it does and gives no number of them, that number alone is asked for.
- **The form of the answer.** The step that answers carries `form` beside `asks`: a number, a curve, an explanation or a comparison. Code holds each question to the forms it can take (`FORMS_OF`), and one it cannot take is put right.
- **Asking is the approval, in the conversation only.** There the sentence is planned at once, without the list of stages (one agent works a joint), and approved by the page as it arrives. The plan, its checks and its record are the same. Beside the model Approve stays.
- **The answer.** `JointAnswerCard`: the answer first, then how the joint was read and the shear along the bond, then the values, the steps and the assumptions, folded. The steps show each step's average shear and transfer length, new in the engine's report. The load each part carries is drawn from the engine at the curve's points, not from its boundaries. An explanation is our own pages' words (ADR-0102) over the same graphs, and is left out where they have none.
- **A change** with nothing asked is answered for the question before it, with the value before the change beside it.
- **An answer keeps** its joint, its report and the engine's version, and is drawn from them. When the joint differs it says so and offers the same question on the joint as it is.
- **"Check with a 3D model"** asks for the width and the Poisson's ratios in our own words, with no call to a model. The engineer's reply is planned as the check of [ADR-0231](ADR-0231-a-stepped-lap-bonded-joint-is-also-solved-in-calculix-as-solid-bricks-so-the-hand-worked-answer-can-be-checked-and-what-it-leaves-out-seen.md), and its answer sets the two curves together.

**Not in it.** A comparison of several values of one input in one answer, and the same for a patch repair, are the next slices. A double lap is still stated as half of itself.

**Evidence.** `engine/tests/test_joint_missing.py`; `engine/tests/test_joint.py` (the average, the transfer length and the load handed over against the closed form of a uniform lap, in mm and in inches); `api/tests/test_joint_planner.py` (each value left out gives a question and no number); `tests/joint-card.test.ts`; `tests/browser/joint-answer.spec.ts` (each number on the card equals the solver's for the same joint). Nine questions in the `joint` bank, three of them the published examples of our engine's tests asked in words. A real-model check of those nine is owed.

## Amendment 32, 2026-12-23 (several values of one input compared in one answer; not yet confirmed by the founder)

**Context.** "How long should the overlap be?" and "compare 20, 30 and 60 mm" are the questions a bond is designed with. The conversation of amendment 31 answered one joint at a time, so an engineer asked once for each value and put the answers together by hand.

**Options.**
- *Who works the values.* (1) The model asks for one answer per value. Rejected: twelve paid steps for one question, and nothing holds the rest of the joint the same. (2) The page changes the joint and asks again. Rejected: an answer would come and go on the joint the engineer holds. (3) The engine works copies of the joint in one call and returns a row for each value (chosen).
- *Values that were not named.* (1) Ask for them. Rejected: "how long should it be?" is asked by someone who does not know. (2) Fill them in silently. Rejected: a value never stated. (3) Round values about the joint's own, half to one and a half times it, and the answer says that they are ours (chosen).
- *Where the graph gets its line.* (1) Straight lines between the rows. Rejected: the curve bends between them. (2) 24 more joints worked over the same range (chosen).

**Decision.**
- `compare_joint` (`engine/src/anisotropy_engine/joint_compare.py`) changes one stated value of a joint at up to 12 values, in any unit of its kind, and works each joint whole. A value that cannot be worked keeps its row with the reason. It also gives the value past which a longer one no longer matters, by the same 1 % rule as a repair's sweep. `POST /v1/joints/compare` serves it.
- The planner has a `compare` step: the path, the values with their units as written, or a range with `between`. Code checks every value against the sentence. The joint itself does not change.
- A question of how long or how thick that names no value is read by the page and sent straight to the engine, with no call to a model. "How long should the overlap be?" is offered under an answer.
- `CompareCard` shows it: what the values do to the answer in one sentence, the graph, and a row for each value with the engineer's own marked. It keeps the joint and the engine's version, and says when the joint has changed since.
- Where an adherend's strength is stated (amendments 28 and 29), the load it fails at is the joint's in every row, and the answer says what fails first and where that changes.
- The joint's own value is worked beside the ones asked for, and the step's line says it is the joint's own.

**Not in it.** Two inputs changed together. A choice of the best value: the answer says where a longer overlap stops helping, never what to build.

**Evidence.** `engine/tests/test_joint_compare.py` (each row equals the joint worked on its own and Volkersen's closed form, in mm and in inches); `api/tests/test_joint_planner.py`; `api/tests/test_joints_api.py`; `tests/joint-compare.test.ts`; `tests/browser/joint-answer.spec.ts`. Two questions in the `joint` bank; a real-model check of them is owed.

## Amendment 33, 2026-12-23 (the joint's page in the workspace's one frame; not yet confirmed by the founder)

**Decision.** The joint's page takes the frame of [ADR-0227 amendment 2](ADR-0227-the-part-page-is-docked-panels-as-the-rib-mock-draws-them-and-the-start-screen-is-the-one-approved-on-2026-12-07.md). The model's area shows one thing at a time, picked at its top left: the solid model once it is solved, else the joint from its side, and the strain, what fails first, the temperature change, the two loads, the parts' shear and the bondline's thickness where the joint has them. The band holds the answer in a sentence, its values as rows (`adhesiveRows`), and the bond's shear along the joint, by hand and by the solid model together where a check stands.

This replaces amendment 1's order, where what the answer leaves out came before any number on the stage and beside it. It is now in one line beside the values and in full under Details, first.

**Evidence.** `tests/joint.test.ts`, `tests/browser/joint.spec.ts`, `tests/browser/joint-answer.spec.ts`.

## Amendment 34, 2026-12-23 (a double lap stated whole; not yet confirmed by the founder)

**Context.** The table held one bond between two adherends. An engineer with a double lap, one plate between two others, had to halve the middle plate and the load before stating it, and double every load of the answer. The founder's approved brief for the chat-first workspace asks that "the engineer states the whole double lap instead of half of it".

**Options.**
- *How the joint says it is a double lap.* (1) A kind of its own with three adherends. Rejected: two outer plates that differ bend the joint, which the hand calculation does not carry, so a third adherend would be a value that must equal another. (2) The planner halves the values as it reads them. Rejected: the page would then show a thickness and a load the engineer never wrote. (3) One key, `middle`, naming the adherend that lies between two of the other (chosen).
- *Which loads the answer gives.* (1) One bond's. Rejected: the load stated would not be the load answered. (2) The whole joint's, with each stress one bond's (chosen).

**Decision.**
- `middle` is `load_in` or `load_out`. That adherend's thickness is the whole of it; the other's is that of each of the two outside. The load, a shear load, a total force and a held load are the whole joint's. A description takes `middle` as any other value, and `none` makes the joint a single bond again.
- The joint is the same on both sides of the plane through its middle, so `joint.py` solves one bond between half of the middle adherend and one outer one under half the load, on the same stepped-lap solver, and gives every load back as the whole joint's. The report adds `middle`, `bonds` (2) and `load_each`, what each outer adherend carries of the load stated.
- With transverse shear moduli the halved adherend shears as half of the middle one does, whose shear falls to nothing at its middle plane.
- Strengths and plies (amendments 28 and 29) are stated as they are: the load an adherend breaks at is the whole joint's, and what breaks is named as "each of the outer plates". The middle adherend's layup is the whole of it, and in a thinner step its plies have ended at both bonds, as many at each; any other stack is stated for the step.
- The planner's words say it as an engineer does: the middle adherend and each outer one, in the lines of the plan and in what is asked for. A double strap joint is the same table with its middle adherend parted, and one of its two overlaps is stated.
- The conversation's answer draws the three plates, both bonds and the load on each, and its method line says that the loads are the whole joint's. The joint's page has a row for what is in the middle.

**Not in it.** Two outer adherends that differ, and an unbalanced joint's bending. A double lap with a bond of another thickness on each face.

**Evidence.** `engine/tests/test_double_lap.py`: over nine joints that together use every part of the answer, a double lap stated whole gives its half's stresses and twice its loads, number by number; so do the first ply of a laminate in the middle and the load it fails at; written from its other end it gives the same; a published double lap's largest stress falls with its adherends' shear by the factor of 1.56, about 36 %, that MIL-HDBK-17-3F prints; and long double laps fail at the load NASA CR-112235 gives in closed form. `api/tests/test_joint_planner.py`, `api/tests/test_joints_api.py`, `tests/joint-card.test.ts`, `tests/browser/joint-answer.spec.ts`. Two questions in the `joint` bank; a real-model check of them is owed.

## Amendment 35, 2026-12-23 (a joint in CAD; not yet confirmed by the founder)

**Context.** A joint had two views, its conversation and FEA. A coupon, a plate, a wing and a patch repair also have CAD. The founder's approved brief for the chat-first workspace asks that the engineer "opens any bonded joint in CAD to change its sizes", and its mockup draws that page: the joint in 3D with its sizes on it, and a card where one is changed with the bond's stress beside it.

**Options.**
- *Where a changed size is worked out.* (1) A shape map and typed shape changes on the server, as the repair has ([ADR-0151](ADR-0151-cad-reads-and-changes-a-repairs-shape-through-its-repair-file-by-typed-shape-changes-that-wrap-the-engines-repair-changes-and-the-engine-judges.md), [ADR-0157](ADR-0157-the-patch-repair-is-shaped-on-its-own-cad-page-on-the-same-repair-each-typed-shape-change-shown-over-the-repair-and-made-the-repairs-only-on-apply.md)). Rejected: a repair's sizes move each other, and only the engine knows how; a joint's table already holds each size as it is stated, and none moves another. (2) The page sets the one value in the table and asks the engine for the answer it already gives, `POST /v1/joints/analyze` (chosen).
- *When a changed size becomes the joint's.* (1) At once, as on the FEA page. Rejected: a slider passes through many values, and each would leave the last answer behind. (2) Shown first, with the joint as it is dashed under it and the engine's new values in the card, and the joint's once it is used (chosen, as the repair's).
- *What the conversation does with it.* (1) Nothing. Rejected: its last answer would then be for another joint with no word why. (2) It says what was set, and answers the question answered last again on the joint as it now is (chosen). No model is asked: the question's reading is kept with its answer.
- *Joints longer than they are thick.* (1) To one scale always. Rejected: a thin joint is then a line. (2) The thickness drawn a whole number of times over once the drawing would be more than 25 times longer than it is deep, and the number said over the drawing (chosen).

**Decision.**
- `/workspace/cad/joint` holds the joint of its conversation, the one its FEA page holds. Any joint opens there: a single lap, a stepped one, a double lap.
- The drawing is made from the table alone (`lib/joint-shape.ts`): a block for each part in each step and the bond between them. How far a part runs on past the bond is ours to draw and is no size of the joint. A joint with a size missing is not drawn, and the size is asked for.
- The width is the load's, or the one the conversation's last 3D check was given, which is kept with the joint for the drawing alone. Where neither is, it reads "not given", and the conversation says the width it is drawn with. It is changed with the load, not here.
- A size is changed in the card, by a slider, or typed in its row. A joint the engine refuses cannot be used, and its reason is shown in the engine's words. "Use 50 mm" makes it the joint's, and the conversation's line has Undo while the joint is still what it left.
- "Show me in CAD", "show it in FEA" and "back to the chat", said alone, change the view and ask no model. A message that says anything more is read as any other.
- A check by the solid model is kept while the page's program runs, so going from FEA to CAD and back does not solve it again. A reload still drops it from the drawing; its card stays in the conversation.
- The CAD section's start offers a joint, and a joint named to the CAD assistant opens here instead of in FEA.

**Not in it.** Dragging a face of the model, adding a step or changing the kind of joint in CAD, and a STEP file of the joint: the first two are done in the chat or in FEA.

**Evidence.** `tests/joint-shape.test.ts`: the shape, its sizes, the dashed edges, the words and the slider, over a double lap and a stepped joint. `tests/browser/cad-joint.spec.ts`: a double lap told in the chat, opened in CAD, its overlap shown at 50 mm, put away, set, answered again, there after a reload and taken back; the views asked for in words; a refused size; a phone. `tests/work-view.test.ts`. Pictures beside the mockup at 1440 x 900, 1568 x 717 and 390 x 844 are kept with the project.

## Amendment 36, 2026-12-24 (every part of the question is answered again after a change; not yet confirmed by the founder)

**Context.** The first double lap run on the live site asked "What is the peak shear in the bond, and does it yield?", which the reader gave as two answers. After the overlap was changed in CAD, only the second was answered again: the new largest shear stood on the graph and in no sentence. The page kept one answer as "the question answered last" (amendments 31 and 35), and so did the patch repair's ([ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) amendment 10).

**Decision.** The question answered last is every answer its message was given, in their order. A size set in CAD, a change told in the chat and a change to a patch repair each answer all of them again on the joint or repair as it now is, in one card. Two parts that come to the same words are said once. A part that asked for an explanation is answered with its number, as before, and what only a run gives (a repair's bond let go, the load it carries) is still not run again unasked.

**Evidence.** `tests/browser/cad-joint.spec.ts` and `tests/browser/repair-answer.spec.ts`: a question of two parts, answered in both after a size set in CAD, after a change told in the chat, after a reload, and after a repair's change. Both fail on the page as it was.

## Amendment 37, 2026-12-24 (the middle of the bond is a place; not yet confirmed by the founder)

**Context.** "What is the shear stress at the middle of the joint?" was answered with the values at the ends: the page knew the middle of a numbered step, and no other middle.

**Options.** (1) Read the value off the curve the page draws. Rejected: a drawn curve is not the engine's answer at a point. (2) Ask the engine at the place, as amendment 4 does for a step's (chosen).

**Decision.**
- The middle of the joint, bond, overlap or doubler, "mid-overlap", "its value at the middle" and "x = L/2" are one place: the step half the whole length falls in, and how far along it. "At the ends and at the middle" is three places.
- A question that asks for the largest value and the one at the middle is answered with both, the largest first.
- The middle of a step, of a plate or of a double lap's middle adherend is not this place.

**Evidence.** `tests/joint-chat.test.ts`. A question in the `joint` bank; a real-model check of it is owed.

## Amendment 38, 2026-12-24 (a joint stated in letters is answered with its formula; not yet confirmed by the founder)

**Context.** A joint stated in letters, with no values, was once answered with the numbers of the joint on the page (amendment 40), and since then with a question for its values. The engineer asked for a formula: how the load goes over, where the shear stress is largest and why.

**Options.** (1) Let the model write the derivation. Rejected: a formula is a result, and results are the engine's (ADR-0001); nobody checks the model's. (2) A computer algebra package. Rejected: one more dependency for one equation whose solution is known, and its output has to be tidied. (3) The engine writes the closed form of its own one-step equation as a small tree, which prints itself and also works itself for values (chosen): the tests put values in the very formula shown and compare it with the solver.

**Decision.**
- `joint_formula` (`engine/src/anisotropy_engine/joint_formula.py`, theory Section 16) writes, for a bond of one step: the balance, the adhesive's shear, each adherend's stretch, the governing equation, the end conditions, the solution, the loads and the shear stress along the bond, at its ends and at its largest, where that is and why.
- Three ways the adherends may end: a **lap**, a **doubler** (amendment 40) and an **anchor**, where one adherend is pulled and the other held at the same end of the bond. The anchor is written only as a formula; no joint in values has it yet.
- One adherend may be in the middle with one of the other on each face; the two may be said to be alike, and the formula is then simplified; a shear load in the plane, a temperature change (lap and doubler) and shear through the thickness are written in where their letters are stated.
- The planner has one more tool, `derive`. Its entries say which letter of the sentence is what, each checked to be a letter the sentence writes. A letter the formula needs and the sentence gives none for is a usual one, and the card says it is ours. A letter of ours is never one the sentence uses for something else: a load Np on a plate p leaves the load the plate carries another letter. One letter stated as two things is refused. No value is taken, asked for or shown.
- The formula is written as the plan is made and kept in its step, so the step's line shows how each letter was read, and it stands with no joint in values. An answer, a comparison or a check is never made from a joint in letters.
- "Which formula do you use?" on a joint of one step in values gives the formula of that joint in the usual letters.

**Not done.** A bond of several steps in letters: each step has constants of its own, and they meet in a set of equations, so the planner says a formula is written for one step. The load at which the adhesive yields, or fails, in letters.

**Evidence.** `engine/tests/test_joint_formula.py`: the formulas shown, with values put in, are the solver's answer to a part in a billion for eight joints, and with a shear load, a temperature change and shear through the thickness; the anchor satisfies its own equation and its ends. `api/tests/test_joint_planner.py`, `tests/joint-formula.test.ts`, `tests/browser/joint-answer.spec.ts`. Three questions in the `joint` bank, planned right by the real model (2026-12-24).

## Amendment 39, 2026-12-24 (a finite element check that lacks a value holds back no answer; not yet confirmed by the founder)

**Context.** A joint stated whole, with three questions of its result and a finite element check asked last, was answered with one question: the width and the adhesive's Poisson's ratio for the check. None of the three questions needs either.

**Options.** (1) Tell the planner only. Rejected alone: the planner asked the same question twice. (2) Make the check with a usual width and ratio. Rejected: no value is assumed (ADR-0003). (3) Answer the rest, and say on the card what the check still needs (chosen).

**Decision.**
- A check step states the values the sentence writes. Where one is missing and the plan has an answer, a comparison or a formula, the check is left out and its words are listed on the card as needing the width and each Poisson's ratio (`check_values`). The line stays once the plan is approved.
- A question back that asks only for the check's values, of a sentence that states a joint of its own, is given back to the planner once. Asked again, it stands.
- Where the check is all that is asked, its missing values are asked for, as before. A value the sentence does not write is refused, as before.

**Evidence.** `api/tests/test_joint_planner.py`, `tests/proposals.test.ts`. A question in the `joint` bank; the real model's check of it is owed.

## Amendment 40, 2026-12-24 (a doubler on an adherend that is not cut; not yet confirmed by the founder)

**Context.** A joint was two adherends that each end at the bond. A doubler, or a patch over a plate that carries on under it, had no way to be stated, so the planner stated a lap and the answer was that of another joint. The founder's approved brief of 2026-12-24 names it: "A doubler on a continuous skin was worked as a lap joint".

**Options.**
- *How the joint says it.* (1) A second kind of joint. Rejected: every value and every question of a lap is the same. (2) Either adherend may be the one that runs on. Rejected: one drawing for one joint, so the doubler is always the load-out adherend. (3) One key, `doubler`, beside `middle` (chosen).
- *Which load the answer gives.* (1) The load through the bond, in place of the joint's. Rejected: the load stated is the plate's. (2) The plate's load, and beside it what the doubler takes at that load (chosen).

**Decision.**
- `doubler = "load_out"`: that adherend ends at both ends of the bond, and the load-in one runs on past both and carries every load stated. The steps are the whole doubler's, tip to tip. A description takes it as any other value, and `none` makes both adherends end at the bond again. With `middle` = "load_in" there is a doubler on each face.
- Every state carries `doubler_load`, the most the doubler takes and where, in place of `step_loads`, which are what a lap hands on. The load an adherend breaks at has it too, so "what must the bond pass when the skin gives out" and "what can the bond pass" are both read from the answer.
- The planner's words, the answer, its drawing, the joint's page and its CAD view name the doubler and the adherend that runs on. A doubler's length is asked for when the sentence gives none.
- A sentence that says doubler and nothing of a lap is not worked until the description says which of the two it is, so a doubler is never a lap by omission.
- A joint stated in letters alone, with no values, is not answered from the joint the page happens to hold: its values are asked for.
- The 3D check says that a doubler is not built as a solid yet, and the conversation does not offer one.

**Not in it.** The 3D check of a doubler. A doubler with a hole or a crack under it. The bending a doubler on one face brings.

**Evidence.** `engine/tests/test_doubler.py`, with the published example of ADR-0130 amendment 8 stated as a joint and both its printed loads read from the answer; `api/tests/test_joint_planner.py`, `tests/joint-card.test.ts`, `tests/joint-shape.test.ts` and `tests/browser/joint-answer.spec.ts`. Two questions in the `joint` bank; a real-model check of them is owed.

## Amendment 41, 2026-12-25 (what a second recheck with the real model found; not yet confirmed by the founder)

**Context.** Ten joint problems were asked of the live version. Two were not answered. One asked for a formula in letters and then for numbers: the plan was right and was refused, because the formula came before the description. The other asked by what factor the adherends' shear through their thickness lowers the largest stress, and was asked back for each modulus, the overlap and the load, none of which that factor needs. Two joints stated in inches were answered in millimetres.

**Options.** *The factor.* (1) Work it on an example's moduli and overlap. Rejected: values nobody stated (ADR-0003). (2) Ask for them. Rejected: the source gives none, and they leave the ratio. (3) Give the ratio of a long bond from the values stated, and say what "long" is (chosen).

**Decision.**
- A description is made first wherever the plan writes it, and a formula in letters may come before it. An answer, a comparison or a check before it is still refused.
- Asked only what the adherends' shear does, a joint with values missing is answered with the ratio of the two λ (`adherend_shear_effect`), with a third and with a quarter of each thickness, where one step's thicknesses, both transverse shear moduli and the adhesive's two values are stated. It is a `derive` step, so no joint is made of it. Where one of those is missing, or anything else is asked too, the values are asked for as before.
- A joint stated whole with every length, modulus and load in inches and pounds, and no unit system named, is answered in inches, ksi and lb/in.
- Words on how an answer is set out ("show all steps"), and words that put on a load the description states, ask for no step of their own.

**Not in it.** The ratio for a bond of several steps. A second joint beside the first in one message ("compare it with the plain one"), which the answer names as left out.

**Evidence.** `engine/tests/test_joint_formula.py`: the ratio is the solver's own for two pairs of moduli and six kinds of joint, and within 2 % at five transfer lengths. `api/tests/test_joint_planner.py`, `tests/browser/joint-answer.spec.ts`. One question in the `joint` bank.

## Amendment 42, 2026-12-26 (a bond said to be long, and answers in the form asked for; not yet confirmed by the founder)

**Context.** In fifty problems of our own the joint's numbers were right and some answers still left out a part: the average beside the largest shear stress, the stress that each of two loads gives alone, the limit at each of several loads held, the margin of safety. A bond called very long, with no length, was asked for one.

**Options.** For the long bond: (1) ask for a length, rejected, none changes the answer; (2) a length of its own in the engine's equations, rejected, a second solution to keep; (3) work it at a length past which a longer one changes nothing, and say which (chosen).

**Decision.**

- **A length may be `long`** for a bond of one step whose sentence calls it so. It is worked at 12 transfer lengths, and more for an adhesive that yields, so that doubling it moves neither limit by one part in 100,000. The step says the length.
- **The average shear stress** over the bond, and how many times that the largest is, are in the answer under one load, and are said where the question asks.
- **Two loads together** lead with the stress of both where the stress is asked for, with each load's own beside it; with the limit left at each load held, in the order asked; or with one load's limit alone where the other is said to be absent.
- **The margin of safety** is the limit over the load less 1, against the elastic limit, and is said where it is asked for. What the adherends' shear takes off the largest stress is said as a percentage too.
- A line said under one answer of a card is not said again under the next.

**Evidence.** `engine/tests/test_joint.py`, `tests/joint-chat.test.ts`, `tests/joint-card.test.ts`.

## Amendment 43, 2026-12-26 (a bond told only by its values, and what the bond holds of the plate; not yet confirmed by the founder)

**Context.** The start screen knew a bonded joint by its names: a lap joint, a strap joint, adherends. Of fifty joint, bolt and patch problems of our own, 26 opened the page that works them. "Two sheets glued over 25 mm", "a seam", "a strip on each face" opened none.

**Options.** (1) More names. Rejected: there is always one more. (2) A model's reading of every first message. Rejected for now: it costs a call and a wait where the numbers already say it. (3) What only a bond is stated by: an adhesive layer with its own shear (chosen).

**Decision.**

- **A layer between two parts, given with its own shear modulus, strength or stiffness**, is a bond to work, whatever the parts are called. So is a lap, a splice or a strap held by an adhesive with its sizes, and the equation of a bond asked for in symbols.
- It is not one where the statement names a sandwich, a core, a coupon, a wing, a delamination or a toughness.
- **A patch** is the bond's where the moduli of the parts and the adhesive are given. It stays the repair page's where it is let into the part, where the repair's page has moduli to complete, or where the plies of both the part and the patch are given.
- **A pin, a bolt or a screw** with the bearing, the net section or its shear asked for opens the bolted page, for a lug too.
- **A specimen told by its grips or its gauge length**, with its numbers, is a coupon.
- Where an adherend's strength is stated, the answer gives the adhesive's limit as a part of what that adherend holds by itself, first where the question asks for a fraction or an efficiency.

**Evidence.** All fifty open the right page, and so do 18 more, worded after the rule was written (14 at first; the four misses each gave a word to a list above). Of the 1,893 questions in the banks, 26 change page: 25 joint questions that opened none or the wrong one, and a joint told as "a tongue in two ledges", which was worked as a part. `tests/work-intent.test.ts`, `engine/tests/test_joint.py`.

## Amendment 44, 2026-12-26 (a load asked for with its part of a strength; not yet confirmed by the founder)

**Context.** "What load makes the film yield, and what percentage of the skin's strength is that?" was answered with the load alone.

**Decision.** Where a question of the bond's elastic limit or failure load also asks what part of a strength it is, the answer gives that part first under the load, from amendment 43's numbers. It needs the adherend's strength, and says nothing of it otherwise.

**Evidence.** `tests/joint-chat.test.ts`.

## Amendment 45, 2026-12-26 (a joint is not said to hold where a way of failing is not checked; approved by the founder with the brief of 2026-12-26)

**Context.** "Does it hold?" of a single lap was answered "Yes, the adhesive holds at 300 N/mm", with bending and peel named only in the last line. The same words led where an adherend breaks at a lower load, because the question was read as one of the elastic limit. Buckling of a pushed joint was named nowhere.

**Decision.**
- A load the adhesive carries is answered "What is checked holds at 300 N/mm", and never with a Yes; asked whether it fails, "Nothing that is checked fails". A No, and whether the adhesive is still elastic, are answered as before.
- The first line under it, and under a failure load, says how the adhesive stands there and names what is not checked: bending of the overlap for a single bond, peel, each adherend with no strength stated, and buckling where the load or the question pushes the joint.
- A load past the one an adherend breaks at is answered by that adherend, whatever word of the bond the question used.
- Joints compared, set side by side or improved, and a patch designed, say the same once.

**Rejected.** Keeping the Yes with a warning under it: the first line is what is read. Refusing to answer: the adhesive's shear is worked, and is useful.

**Not done here.** Bending and peel are still not worked out. A push the plan states as a pull is not caught here.

**Evidence.** `tests/joint-chat.test.ts`. No number of the engine changes.

## Amendment 46, 2026-12-26 (the bending and the peel of a lap of one bond, by hand; approved by the founder with the brief of 2026-12-26)

**Context.** Amendment 45 names bending and peel as not checked. For a single lap they often decide: on two 3 mm plates of 70 GPa and 300 MPa with 25 mm of lap, held flat the joint fails at 875 N/mm, and bent, a plate's surface reaches its strength at 299 N/mm and the elastic limit falls from 353 to 215 N/mm.

**Options.**
1. Goland and Reissner's formulas, or Hart-Smith's. Closed forms for two adherends alike. Hart-Smith's moment goes to zero on a long lap, where a solid model's does not; his moment for a lap 50 thicknesses long would put the surface stress about 30 % low.
2. The two adherends as beams on an adhesive that shears and stretches, with the load on the deflected shape, solved as one boundary value problem. The adherends may differ, the adhesive may yield. Chosen.
3. The solid models of ADR-0194 and ADR-0231. Minutes for each joint, and singular at the bond's ends. Kept as the check.

**Decision.**
- `repair/bent_lap.py` solves option 2 for a pulled lap of one bond, 0.2 s for a joint with every limit. Theory Section 16.
- Each adhesive's answer carries `bending`: under the load, each adherend's moment, its factor and the stress on its surface, the largest shear and peel; the load each surface reaches its strength at; the elastic limit and the failure load with the bending in them; the load the peel reaches its strength at; and the least, with what it is of. Every other number of the answer stays the one of the bond held flat.
- An adhesive may state `peel_strength` and `tensile_modulus`. With no strength the peel is given and said not to be checked. With no modulus it is three times the shear modulus, and the answer says it was not stated. An adhesive of less than 300 MPa in shear has no peel given (`why` "soft"): it hardly changes its volume, and a thin film of it is far stiffer across than its own modulus.
- An adherend may state its `free_length`, how far it runs on alone outside the bond to an end that is held but can turn. Not stated it is taken as endless, and `free_length` in the answer says from what length on the numbers hold. Where one adherend is as stiff as one more than twice the other's thickness, the lengths decide and nothing is given without them.
- `first` and `load` name nothing past the elastic limit of an adhesive whose failure is not known, as `breaks` does; `missing` says what is needed.
- The peel is an elastic adhesive's, both under the load and at its strength.
- `worked` is false, with `why`, for a push, a shear load, a temperature change, a double lap, a doubler, steps that differ, an adherend of plies, a lap shorter than twice its thicker adherend, free lengths that decide and are not stated, and a solve that does not settle. Amendment 45's words stay true of those.
- Sweeps over many joints (`joint_compare`, `joint_design`, the elastic twin of `joint_cases`) leave it out, and so does every design: a patch over a cut or a hole bends more at the cut than a lap does at its end, and the joint's table does not say which of the two it is.

**Not done here.** The page's words: until they read `bending`, amendment 45's stay as they are, and still name it as not checked. Adherends of plies, a patch on one side over a cut (the solve has it, `strap`; the joint's table does not say it yet), adherends whose far ends are clamped or guided, and a soft adhesive's peel.

**Evidence.**
- `engine/tests/test_bent_lap.py`, `fea/tests/test_bent_lap_solid.py`. 456 random joints (thickness 0.3 to 15 mm, 5 to 300 GPa, laps to 80 thicknesses, soft to stiff adhesives) all settled; read from either end they agree within 0.2 %.
- Two-dimensional solid models in CalculiX, plane stress, followed as they turn. The far face's stress one thickness outside the lap, ours beside theirs in MPa: alike -76.4 and -77.5; 50 thicknesses of lap 75.6 and 74.4; 2 mm on 4 mm -31.6 and -34.7; 0.3 thicknesses of film -117.1 and -118.1; 20 GPa on 140 GPa -14.5 and -14.9; a strap over a cut 41.1 and 38.8. The largest peel: 59.9 and 64.5; 38.7 and 41.1; 47.6 and 52.2; 34.3 and 30.2; 72.6 and 72.0; 141.4 and 147.1. The scripts are not in the repository.
- After the solver review, in plane strain: free lengths of 50 to 100 mm on unlike plates, moments within 1 % and peel within 2 %; an adhesive that yields (six joints), the solved peel 3 to 50 % below ours; Poisson's ratios of 0.35 to 0.46 on films of 0.1 to 1 mm and plates of 1 to 8 mm from 400 MPa in shear up, the solved peel 9 % below to 18 % above ours up to a ratio of 0.42, and 32 % above at 0.46 on the thinnest film. On 210 joints with one plate 1 to 6 times the other, endless plates give the loads of plates as long as `free_length` asks within 1 %.

**How we will know it was wrong.** A solid model of a joint inside the range puts a surface stress more than 10 % or a peel more than 15 % above ours, off the singular corners.

## Amendment 47, 2026-12-26 (the page's answers read the bending; approved by the founder with the brief of 2026-12-26)

**Context.** Amendment 46 works the bending and the peel of a pulled single lap, and the page still answered from the bond held flat: 875 N/mm for a joint whose plate breaks at 299.

**Options.**
1. A sentence about the bending under each answer. The number in front would stay the one that is too high.
2. New words for every question of a load. Two sets of words for the same questions, which drift apart.
3. The engine gives the loads with the bending in them a second time, under the names they have of the bond held flat, and the page's words read those. Chosen.

**Decision.**
- Each adhesive's answer carries `bent` where `bending` is worked: `elastic_limit_load`, `failure_load`, `reserve`, `above_lowest`, `breaks` and what goes with them. In `breaks`, `first` may be `"peel"`; it is null past the elastic limit of an adhesive whose failure is not worked out, as it is of the bond held flat.
- Whether a joint holds, its elastic limit, the load it fails at and what breaks first are said from `bent`, in the headline, the answers, the band and the card. The last line gives the loads of the bond held flat, which most textbooks print.
- The shear stress and the forces along the overlap stay those of the bond held flat. Right under them the answer says so, with the largest shear stress, the peel and the loads as the lap bends.
- No wording gets the load of the bond held flat in place of the bent one. "Ignoring the bending" and "is it safe to ignore the bending?" differ by words no list holds, and the flat load is the higher one. A question that speaks of the bending, a flat bond or shear lag gets the bent load, with the loads of the bond held flat first under it. A question that names a push of a lap that is pulled keeps the bent loads and says that a push is not worked with them.
- The load at a shear strain asked for is the bond held flat's and says so; where the bent lap fails before it, that load leads. Where one of several adhesives did not settle, the others keep their bent loads and it is named.
- The card a size is changed in gives no load at a size the bending is not worked at and says why, because the load of the bond held flat beside bent ones reads as a gain. Under the loads it gives it says what is not checked, a soft adhesive's peel among it, and how far the parts have to run on.
- "What is the peel stress?" and "what is the bending moment?" are answered. Before, they were said not to be in the calculation.
- A peel strength and a modulus in tension can be stated on the page and in words. Where neither part's strength nor the peel's is stated, the answer still names each as not checked.
- The answer says how far each part has to run on outside the overlap for its bent loads to hold. The length can be stated for each part, on the page and in words, and is asked for where one part is so much stiffer that the bending is not worked without it. An adhesive too soft for its peel to be worked by hand says so in place of a peel.

- One value compared at several (amendment 32) gives the bent loads and stress at each, and a line through those values alone, as a bent lap takes thirty times as long to work. A value the bending can't be worked at, or at which the adhesive is too soft for a peel that counts at the others, has no load and says why. Where only some values leave a lap that bends, such as a temperature change, every row is of the bond held flat, the first line says so and the bent loads stand under it. A free length, a peel strength and a modulus in tension are not compared where the bending is not worked: every row would be alike and say that the value does not matter.
- Of several adhesives, the one too soft for its peel is named. A far end stated is taken as free to turn, and the answer says that the moment at a clamp there is not checked.

- Several joints side by side (ADR-0238) follow the same rule: every load, what goes first and the largest stress with the bending in them, with the loads of the bond held flat in one line under them; no load, and why, for a joint the bending can't be worked for; and all held flat, said in the first line with the bent loads under it, where only some of them bend. What each fails at leads, not the adhesive's own load, where a part or the peel fails first. The curves, the places and the table at the steps' ends stay the bond held flat's and say so. Joints that differ only in what the bending uses are refused where it is not worked. Over a range the loads are worked at the round values alone, and at fewer of them for many joints.

- What makes a joint stronger (ADR-0238 amendment 4) is tried and ranked by the loads with the bending in them, and what lowers the largest stress by the stress with it. A value the bending can't be worked at, or that puts the peel in the load or takes it out, has no load and says why. An overlap cut into steps is not tried, as the bending of a stepped one is not worked. Where the joint's own bending can't be worked, every trial is of the bond held flat and the first line says so. A stated peel strength, modulus in tension and free length are tried too.
- A lap whose length is left open is still chosen with its bond held flat, which its first line says, with the load it fails at as it bends right under it, held against the load asked for.

**Not done here.** Choosing an overlap's length by the bent loads. How far a bent bond yields is not given.

**Evidence.** `engine/tests/test_bent_lap.py`, `engine/tests/test_joint_compare.py`, `engine/tests/test_joint_cases.py`, `engine/tests/test_joint_design.py`, `tests/joint-design.test.ts`, `tests/joint-bends.test.ts`, `tests/joint-compare.test.ts`, `tests/joint-cases.test.ts`.

**How we will know it was wrong.** An answer that leads with a load above the one the same answer gives with the bending in it.

## Amendment 48, 2026-12-26 (a joint is read as its words say it; approved by the founder with the brief of 2026-12-26)

**Context.** Answers were right for the joint in the plan, and the plan was not always the joint in the message. 30 kN on a joint 100 mm wide became 9 kN when the joint was made 30 mm wide, and was said to hold. A load that peels, a bending moment and a push were worked as a plain pull. A paste of 35 GPa was worked. "40 °C lower than when bonded" was read as heating. A value with no unit was given one.

**Options.**
1. More rules in the planner's instructions. A model follows them most of the time, and nothing shows when it has not.
2. Checks by code of each value against the words beside it, as a bolted joint has (ADR-0236 amendment 7), and a question back where the message leaves two readings. Chosen.

**Decision.**
- The table keeps that a load was a total force and whose width it was given with (`applied.force_on`: `joint`, `strip` or `unclear`). On another width the force of a whole joint stays that force, and a force on each strip stays a load per unit width. Where nobody has said which, the engine asks once the width changes. A force stated with no width acts on the width the joint has. After a force on each strip, whose width is kept beside the joint's own (`applied.strip`), a new force is asked about, and a strip's width is never taken for the joint's. Where the message puts the force on each 100 mm and the plan spreads it over a joint 500 mm wide, the plan is sent back, and then the engineer is asked.
- A strength or a modulus past what anything bonded has is asked for again (`CREDIBLE`, from a foam or a gel to a carbon fibre or a braze). In a message, a plate softer than 100 MPa and a glue stronger than 150 MPa in shear are asked about, and taken once the engineer says so or names a foam, a rubber or a braze. These limits are a judgement and no check of a unit: 20 ksi written for 20 MPa, or 300 ksi for 300 MPa, passes them.
- A word of the message never changes a sign or drops a value. Where a word and the plan's sign disagree, or the words leave the sign open, the engineer is asked at once: the model gets no second try, since a plan turned round on being sent back would be the word's doing (`Checked.ask_now`). The first two forms of these checks offered the model the other sign, and the solver review found them turning "the cured joint is used 60 °C below room temperature" into heating, and dropping a strength at "leave everything else as it is".
- Text is an answer only where the page asked. The server keeps each question with the words it was asked of, and a page sends an answer as those words with more after them, so `records.questions_answered` gives every question asked of a message with what was sent after it. Each question is settled by its own answer alone, and a second question does not lose the first one's answer. For the three questions that settle a sign or a strength (colder or warmer, pushed or pulled, still right), it is an answer only where all of the text sent is one of a few forms ("Colder.", "No, it is warmer in use.", "-60 °C", "Not pushed.", "No."). Any other text is asked about again, and the question says what to write. A word found somewhere in the text was read before, and "it was warmer when it was made" turned cooling into heating. Words after a question mark are otherwise the message's own.
- A strength once stated is kept. It goes only when the engineer, asked, answers that it is not right or not known any more. An answer that is not read never keeps it: it is asked about again. Where it stands beside a new modulus, the step's line says that it was kept, its value and for which material.
- `joint_words.py` sends a plan back where the sentence's own words speak against a value: a length as a thickness, the adhesive's value as a plate's, a strength in tension as one in shear, a strain at failure as one past yield, a double lap as a single one. A number beside no telling word is left alone.
- Where a message speaks of a push, or of something compressed, and the plan has a pull, the plan has to say which it is (`applied.sense`), and where the words round the load say push the engineer is asked. A plan with a push is held to the same: where the only push in the message is of the glue or the cure, the engineer is asked.
- A load that peels the joint open and a bending moment are asked back about. One who agrees to the loads along the joint alone is told what is left out. A push with no size is asked for its size, since the joint may buckle first.
- A temperature change is the service temperature less the cure's. Words such as "above" and "lower" beside its number are read with what they compare, the cure or the service; where that is not told, it is asked.
- A length, a stress or a load with no unit is asked about, unless the sentence names its units, the number is in a list that ends in one, every other length is in the joint's own unit, or it takes the place of a value of about its size (within ten times). A bare load after a total force is always asked about.
- An adherend given another modulus beside a material's name it does not have is asked about, unless the message says what becomes of the rest: whether the strength given before still stands, or is no longer known.
- A value the message gives and no step uses, a factor of safety among them, is listed under the answer as not used. "A quarter inch" is read as 0.25 in.
- A load or a width typed in the page's own fields is a load per unit width, as its field says.

**Not done here.** A new material written by an alloy or library name alone ("7075-T6") is not noticed, so the strength held is kept with nothing said. A push in words not listed ("squeezes the joint end to end") is not held to its sign. A factor of safety is listed and not applied. A peeling load and a moment put on the joint are not worked.

**Evidence.** `engine/tests/test_joint_stated.py`, `api/tests/test_joint_words.py`, `api/tests/test_joint_planner.py` (the rounds of questions through the route), `tests/joint.test.ts`.

**How we will know it was wrong.** A message whose value stands under a name its own words speak against and is answered, or one that is plain and is asked about.

## Amendment 49, 2026-12-27 (another material leaves the old strengths behind; the founder asked for the rule, how it is read is not yet confirmed by the founder)

**Problem.** An adherend or an adhesive given another material and only its stiffness kept the strengths of the one before. A lap of 25 mm with an adhesive of 35 MPa fails at 875 N/mm; glued with a paste of 300 MPa in shear modulus whose strength nobody gave, it was still told 875 N/mm, where a paste of 20 MPa carries 500. Amendment 48 said in the step's line that a strength was kept beside a new modulus; the load was the old material's all the same, and a material told by its name alone was not noticed.

**Decision.** The rule of a bolted joint (ADR-0236 amendment 8) holds for a bonded one, and replaces what amendment 48 says of a strength kept beside a new modulus.

- **The engine drops what was given for the material before** (`joint_left_behind`, used by `describe_joint`): for an adherend its strengths, its expansion, its moduli in shear and its ply's strengths, also where a step holds them; for an adhesive its strengths, its strains and its moduli. Another name, another library ply, another modulus or a modulus stated again is another material. A thickness, a layup and a length are the joint's and stay. A ply told by its modulus along the fibres alone keeps the other three constants, without which nothing can be worked, and the step's line says so. A row stated whole replaces the row it falls on, as before.
- **The engineer is asked for the new values before a load is told**, once, with the old ones named. "The same" keeps them, "not known" leaves their checks out, and what is not used is said in the plan. A peak stress does not wait for a strength.
- **A new material the plan does not carry** is caught by the words of the sentence, with the plain words that a bonded joint adds (`joint_materials.vocabulary`). A part is known by its own name, by its place (middle, outer, doubler, over, under) or as one of the two.
- **A code whose pieces are plain when read apart is a material's** (`Vocabulary.codes`): "A 36", "D 2", "17 4", "18/8", "Ti", and a steel written like a bolt's size, "M50", as a bonded joint has no bolt. "Make the middle plate A 36, 3 mm thick" passed as an article and a small number. A number after an amount that has its unit already ("3 mm thick, 4130") is no part of that amount. A number with a unit, one the plan uses as a value, a count ("a 2 step joint") and a fraction below one are no code.
- **A bare number that is what the change changes, as it was, is no material** (`material_words.old_values`, for any kind of joint): "the load goes from 200 to 250 N/mm", "250 N/mm, not 200", "the overlap was 100, now 120 mm" were asked about as another material. The number has to be the value the joint holds now, for the very value the plan changes, in the change's unit or the joint's, and be told as the old one wherever it stands bare. With a new number after it ("from 304 to 316"), that number has to be the change's own. With none, it has to stand right after the new value or in a clause that names the thing changed: "the plates were 304", "all from 304" and "made from 301" are asked about whatever the load was, and so is an old value the joint does not hold. A number with a thousands comma is one number only where a unit follows it or it is such a value; "304,316" is two steels.
- **An adherend said to be of the other's material** ("straps of the same material as the middle plate") has the other's values (`joint_alike`), in a change, in joints side by side and in a design's options. Where the words only may say it, the engineer is asked, and the question names what the other adherend has.
- **A strength is copied or kept without asking only where the whole message is made of a few short written forms** (`joint_forms`, the one place for a change, joints side by side, a design's options and the answer to a question): a size, a stiffness, "of the same material as" the other part, "keep the strength", "keep everything else" and a plain question for the load. Every word, number and sign has to be used up. Anything left over, in the same sentence or in another ("at 70 %", "with a lower strength", "except the strength", "Their yield is 200 MPa."), is a question about the adherend that is changed. Three tries with lists of words that spoil a likeness each left gaps, all on the unsafe side; a list of forms can only cost a question too many. What is kept is kept of the one adherend its sentence names, or, where it names none, of the one named before it; after two named apart ("Keep their strength.") the engineer is asked. A likeness beside a stiffness, a strength that stays or a likeness the other way round is a question, for the two may contradict each other; so is a sentence that ends in "?" and is no question for the load ("Same strength?"), a load told as a statement ("It fails at 500 N/mm."), which says what a part holds, and a word inside "both annealed plates".
- **A joint stated in the same message** is told in more words than the forms have, so there the copy is always asked for.
- **A value said of both adherends** ("Make both plates 45 GPa, 500 MPa") and planned for one goes back to the model once, and then to the engineer: "Is that for both adherends, or for the middle adherend only?"
- **A modulus stated step by step is the adherend's**, in one step or in all, in a change, a case and a design's option: the strength is asked for anew.
- **A case or a design's option of another material** has only the values stated for it, and is asked for a stiffness it lacks. A range of moduli that names another material is one of materials, and has no strength of the one before.
- **One input varied on purpose** keeps the rest, and the line names the strengths it is worked with, each by its value, as an answer does for the part its question speaks of; so do joints compared by a size and joints side by side.

**Rejected.** A list of materials, dropping the strengths and answering at once, and keeping them with a warning, for the reasons ADR-0236 amendment 8 gives.

**Evidence.** `engine/tests/test_joint_left_behind.py`, `api/tests/test_joint_new_material.py` and `api/tests/test_joint_alike.py`, with plans written by hand. Two questions of the joint bank ask it of another adhesive; no check with a live model yet.

**Limits.** A code told in words ("seventeen four") or by a plain word and one small number ("type 2") is not heard. A change that ties one adherend to the other in words that are no likeness ("to the middle plate's spec", "from the middle plate's sheet", "7075 too") is not heard: the old strength stays, and the line of the change names it with its value. Plain wordings outside the forms cost a question. A strength stated alone is one value changed. A word that is not on the plain list and is no material costs a question. A joint and a design stated in one message, whose first option names its material with no values, may be asked for moduli the message gave. "Make the strap of the same material as the middle plate" planned with no change goes back to the model. A repair keeps the old strengths still: it is not covered here.

**A second joint in the message that states the first** (`joint_second`). "What would the failure load be in brass?" after a joint told in full was answered with the first joint's load.

- The first joint ends with the sentence by which every number of it is told. Past that, whatever words follow, a word that stands where a material's name does, and is not the first joint's, is asked about where no step gives it a stiffness of its own, also where no step was planned for it. Where the message turns to another joint earlier in words ("the same lap in"), it is read from there.
- Not asked about: a sentence that only says what a part of the joint is ("The plates are 4130."), a place ("where would cracking initiate?"), a word in brackets, and a word that was told of the first joint as no material. A part of the first joint that has no material's name yet takes the first one named.
- A load told as so many times the first ("At half the load, does it hold?") is asked for with its unit. "Does it carry twice the load?" asks for the joint's strength and is answered.
- "Not known" does not bring the same question again: the page says that joint can't be worked without the values, and offers the first joint alone.
- Rejected: going on adding turning words. Each list of them met a wording it did not know, and the joint was then worked with the first one's values.

**Every value of each joint is listed** under the answer of joints side by side and of a bond chosen among materials (`lib/joint-each.ts`): those that differ in a column a joint, then those the same in all. The list is written from the joints the solver was given, never from the message, so it also shows what no reading of the words can catch.

**An answer on one joint lists its values too**, open, on every card that tells a load or a stress: the answer, a comparison, a design, what would help, the 3D check, and the plan's card beside the model. One joint worked where the message named two is then seen for what it is: "What load does it fail at in brass?", missed by the reading, stands over a list that says 400 MPa.

- A card with no answer card beside it lists the joint its own plan left, kept with the plan as it was approved (`KindFlow.own`), and names its method from that joint. It used to drop the list once another joint was on the page, and its load then stood alone.
- On the plan's card the list stands under the answers and not inside Details.
- A part or an adhesive the plan gave no name has the line "material: not named" over its values. The list does not guess the material from the message, and nothing new is asked of the engine or the API.
- Whether a card lists them is read from its own text and drawings, never from the kind of question it answers (`tellsLoad`, `lib/load-taken.ts`): any number in it brings the list, but for the length the parts have to run on and the general note on what the peel is for. The kind "what is left out" went without one, and a question about the bending or the peel, which is of that kind too, told its failure load with the values folded away. Only the plain list of what is left out now stands without them. An answer in text at a place, and one given while the joint is worked again, end with the values of the joint they were worked on.
- A ply from the library is listed by its name and data set, with its thickness, its moduli and, where the record has all five, its strengths (`lib/library-ply.ts`), as the engine reads them.

**Limits of the second joint's rule, which the list shows.** A third joint planned with the second one's values, all of them written in the message, is worked with them. One value stated for two materials named together ("one brass plate and one titanium plate, modulus 110 GPa") goes to both. An adhesive named late, where the first has no name, is taken as the first joint's own. "Strap B, steel." with no verb and no colon is not heard. A name of a firm, a person or a program may cost a needless question where it stands as a material would.

**Limits of the list.** It names a part as the plan did: "inner plate" or "straps" says which part, not of which material, and only the values show whose they are. A load told as a multiple in the message that states the joint ("fifteen times the load", "a much higher load", "goes up by half") is not asked about, nor are most such loads in a later message: the answer is for the load stated, which its heading or its list names.

**Evidence of both.** `api/tests/test_joint_second.py`: 62 cases with plans written by hand, most of them wordings on one made-up lap. The rule was built with most of them, so they are no proof on unseen wordings. `tests/joint-each.test.ts` and `tests/browser/joint-answer.spec.ts` for the list. No check with a live model yet.

**How we will know it was wrong.** Engineers are asked for strengths after a change that was no new material, or a joint answers with a strength that was another material's.

## Amendment 50, 2026-12-27 (a joint is held against the factor of safety stated; approved by the founder with the brief of 2026-12-26)

**What was wrong.** A factor of safety stated with a joint was not a value of the joint. It was listed as not used at best, and the load the joint takes was given whole, which with a factor of 2 is twice what it allows.

**Decision.**

- `safety.factor` is a value of the joint, from 1 to 20, kept until another is stated or a new joint takes its place. 1 takes it off. Below 1 is refused; above 20 (150, for 150 %) it is asked for as a number. The rule is the bolted joint's (ADR-0236 amendment 7), and there is one of it.
- The factor is on the load. The answer's `safety` gives it with the load the joint has to carry, and each adhesive's `safety` holds each load it gives against it: the elastic limit, the load it fails at, what breaks first and the load at a design strain. For each: the load it allows (that load over the factor), the margin of safety with the factor in it, and whether the factor is kept. A load of exactly what is allowed keeps it.
- With the bending of a single lap worked, its loads are held against the factor by themselves (`bent`), and take the place of those of the bond held flat.
- Two loads at once are raised together, so both are divided. A temperature change is never multiplied: the limit is the load at which the load and the change together reach the strength, and it is that load which is divided.
- Every other number stays as it was, `reserve` and `elastic` among them: they are of the load stated, with no factor.
- Joints side by side (ADR-0238) each hold their own factor, which may be what differs. A comparison holds each row's loads against the joint's.
- A bond laid out for a load carries that load times the factor, also where its overlap is sized by a rule. With the bending of the lap chosen in it, whether it still carries it is said (`bends.met`).
- Where no load is asked of the bond, the joint's own load is the one it is held against (`need.stated`). It does not choose the layout by itself, but where any layout tried carries that load times the factor, one of those is chosen.

**What the page says.**

- Every answer about the joint names the factor it was worked with, or says that none was applied. This takes the place of the line that a factor in the message may not be counted, which stood on every answer until now.
- With a factor, whether the joint holds and what it can carry are answered with the factor in them. Its elastic limit and the load it fails at are said to be before the factor. Right under either stand the load the factor allows, whether the load stated keeps it and the margin of safety. The other loads are said to be without the factor. Of several adhesives, the one that allows least is named.
- "It stays elastic" and "it holds" are said of the load times the factor, never of the load stated where that does not keep the factor, whatever load or word the question names.
- Where part of the message is not counted, no answer says yes. It says that a part is not counted and asks for the factor of safety, also in the answers that follow and after the page is opened again, until a factor is stated.
- Joints side by side, one value compared at several, and a bond laid out are said against the factor too. A bond laid out names the load it needs, the load stated and the factor. Where its load falls below that once the lap bends, no line says that it is above it.
- The factor has a box of its own beside the joint's other values. A number outside 1 to 20 is refused there in words, beside the last answer.
- The words are in `lib/safety-factor.ts`, which the bolted joint's page reads too.
- Under a reply with a load or a stress stands the record of the conversation's factors (`lib/joint-record.ts`). It names each factor stated and not counted, in the engineer's words, and never says that every factor is counted, or that a load has one in it already. Counted is only the engine's own `safety.factor`. It is the factor of the joint the answer is of, the one last worked (amendment 61), never one set on the page since.
- The record keeps messages, not only factors: one that got no answer, or was asked about and dropped, stays on it whatever its words are. It goes when the engineer sends it again and it is worked, presses "Leave it out", or states a whole new joint. Taking the factor off ends the factors read before it, not such a message.
- While a factor on the record is open no answer gives a yes. A later factor stated by itself settles it, and what was stated is still named. One that adds to another ("another", "on top") settles nothing.
- Asked which factor holds, the engineer's answer settles the message it was asked of: the record then says "Asked which one holds, you answered 2" with that message's words. A second factor in the answer itself stays open. What lowers a strength ("a knock-down of 0.8 for heat") is no factor of safety: the answer does not settle it, it stays open and is named as not counted.
- The record is worked out from the conversation as it is kept, and is saved with the joint for the page beside it.

**How it is read.** The model states the factor as the sentence writes it, wherever that is, the question too, and code works its number out by the bolted joint's reading (`factor_written`). Which factor the message names is read by the one reader of a stated factor (`factor_words`, ADR-0136 amendment 14; `joint_factor.py` holds it for a bond, under a joint's other names too): a range ("between 1.5 and 2"), two factors, or one shared out ("1.5 each for heat and for the fitting") is counted nowhere, whatever the plan states. The engineer is asked "Which factor of safety? Write one number for the whole load.", and only an answer that is one number, or none, settles it. Joints side by side may each state their own, but not as the ends of a range. A factor with no such name ("must take 1.6 times that load") stays the bolted joint's reading, unless its number is one of two. A value with the factor worked into it is sent back. The bolted joint's rule for what is left over (`left_over`, ADR-0236 amendment 7) holds a bond too, told what a bond counts (`Counting`: steps, plies, adhesives, plates, the index of a symbol): a number that may be a factor and that no step uses is listed as not counted, and so is a factor stated on a first try and lost on the next. A number beside the name of a factor of safety stands for that alone, so a count of the same size never uses it up. A number whose own words say it is a Poisson's ratio, a strain, a part of a length or a change of a size is not listed, and neither is a multiple of the load in a question, which the page works the question at and says. Only a whole number counts parts, and so many design loads ("it must take 2 design loads") are a multiple of the load and no count of loads. "With an overlap at 15, 25 and 60 mm" gives sizes and no places along the bond. A number that may lower a strength or another value of the joint ("the strength is reduced by 20 %", "derate it by 40 %", "halve the strength") and that the plan does not use is a value left out and no factor: a factor stated later does not settle it, as the strength would stay as high as it was, and the answer asks for the whole joint again. Values with a unit that nothing uses are listed as amendment 48 has it.

**At so many times the load.** "Is it still elastic at twice the load?" in the message that states the joint is judged by the page at twice the load just stated, as it is once the joint is known. No load is asked for (this narrows amendment 49's question of another joint's load to what the page does not judge there: another value at that load, another joint, a load it "must take").

**What the numbers stand on.** The page takes a sentence that the model missed for no sentence at all, so no list of wordings makes a yes complete. Under every reply that gives a load, a margin, a length or a layout, and beside the page's own values, one function (`lib/joint-stands.ts`) now says which strengths and which load the numbers stand on, which factor of safety is counted and where, and that no other lowering of a strength or raising of a load is counted. It reads the joint that was worked and not the message, so no wording takes it away. It is the last line of the record under a reply (`recordLines`), of answers, comparisons, joints side by side and bonds laid out alike.

**A number is used or named.** A number with no unit is named as not used whatever its size ("the strength falls to 22"), "percent", "per cent" and "pct" are read as "%", "triples" and "quadruples" are numbers, a half is of a size only where a size is named beside it, and a second number equal to the factor of safety is a second one unless it is called the factor again. A factor the joint holds gives way only to a plain change of it (below); one for a cause or one more ("1.2 for heat", "another") is asked about. An answered question settles the whole range it was asked of. A factor that the message says is in the load already is counted on top of it, and the page says so.

**A factor held is held firmly.** On a joint held to a factor of safety, another number takes its place only where the whole sentence is one of a few: "change / set / raise / lower the factor of safety to 1.2", "the factor of safety is (now) 1.2", "use a factor of safety of 1.2 instead". The sentence on each side of it has to be a question, one that a step answers or one of a value the plan states. Any other message that states a factor, or changes one without writing the new number ("by 20 percent"), is asked which factor holds, whatever the plan makes of it (`joint_factor.py`, `_kept_from`). The rule was the other way round, a list of words that say a number is for a cause, and "For heat: use a factor of safety of 1.2" went past it. It asks more often than an engineer would: "Use a factor of safety of 1.2." is asked too, since it may be one more. Where one takes the place of the other the record names both. A factor in words before a question ("we want a factor of safety of two and a half, is it still elastic?") goes to the planner as one in figures does.

**The line in four more cases.** A load held while the other is raised is named, as held where the reply works the two together and as not used in any other. With what raises the failure load, the factor is said once not to be in the loads. Each of two comparisons is named. A load along the joint is a pull or a push, and with none stated the line says that the limit is for a pull, which is what the engine gives. A message worked in several plans has the loads and strengths of each of its joints.

**A digit of a name.** The digit in "to1 = 0.12 in", in "Lab 1" and an item's own number in a list are not named as numbers not counted. The value a symbol is given is still a number of its own. In doubt a number stays named: "two equations" and "3.5X higher" are.

**Not done here.** A load with the other one held (`interaction`), the loads over a range of bondline thicknesses, those with and without the adherends' shear through their thickness (`transverse`), the longest bond's (`long_bond`) and what each adherend breaks at by itself are given with no factor in them, and the page says so beside them. A bonded repair takes no factor of safety yet.

**Alternatives.** Dividing the strengths instead of the load: the same with no temperature change and an elastic bond, and wrong with either, since the stress is then no longer in proportion to the load. Multiplying the load stated and working the joint again: the same verdict, but every stress and place would then be of a load nobody stated.

**Evidence.**

- `api/tests/test_joint_factor_held.py`: 28 messages that change the factor held and 64 that do not, written before the code was run on them; `tests/joint-stands.test.ts`: the line's cases, from the engine's own reports; `api/tests/test_joint_harmless_numbers.py`: 25 messages whose number stays named and 9 with none to name.
- `engine/tests/test_joint_safety.py`: closed forms written there for the double lap, its failure with a plastic strain, both loads and a temperature change; for the single lap with its bending, two beams and the glue solved apart from the engine as a boundary value problem.
- `tests/joint-factor.test.ts`, from the answers of `api/tests/test_joint_factor_page.py`: 26 ways to state a factor on 3 joints, each through the plan check, the engine and the page. Each factor is counted once or named as not counted.
- The page was walked in a browser with the engine and the API running and the plans written by hand. A bond laid out for 200 N/mm with a factor of 1.5 allowed 133.6 N/mm and did not say that the 200 is not kept, and a question about three overlaps was answered at the one stated. Both are mended above.
- `tests/browser/joint-factor.spec.ts`, from the answers of `api/tests/test_joint_factor_talk.py`: four conversations, with a factor stated, kept and changed; one missed and then stated; three overlaps compared; an overlap laid out. Writing it found the layout that was said to be both below and above the load it needs.
- In all of these the plans are written by hand. They do not show how the model reads a message.
- `tests/joint-record.test.ts`: messages lost, asked about, answered by the page, repeated and shared out. A scenario in `tests/browser/joint-factor.spec.ts` loses a message, reloads the page and leaves it out.
- `api/tests/test_joint_factor_read.py`: ranges, two factors, a factor shared out, the answers to the question, a factor raised from the one held, and joints side by side with a factor each.
- What lowers the largest stress (`improve_joint`, "peak") is worked at the load stated times the factor, so the stress now and every trial's are at that load, and the answer says so. What raises a load gives the loads without the factor, says so, and keeps its order, as each would be divided by the same number.

- `api/tests/test_joint_lowerings.py`: made-up wordings that lower a strength or raise a load and that the plan leaves out, with a factor and with none, alone and beside a comparison, joints side by side and a bond laid out; a factor held and a second one; ranges answered. `tests/joint-record.test.ts` and `tests/browser/joint-factor.spec.ts` hold the line under every reply.
- "The strength is typical, not minimum" holds no number: nothing names it but that line.

**How we will know it was wrong.** A load given as allowed, or a joint said to keep a factor, where the joint worked again under the load times the factor is past its limit. An answer of the page that says yes beside a factor it did not count.

## Amendment 51, 2026-12-27 (a stress limit the question sets is refused until it is worked; confirmed by the founder)

**Context.** "At what load does the stress reach 20 MPa in the adhesive?" was answered with the load at the adhesive's own strength: in one lap 225 N/mm where the load asked for is 150. "Is the adhesive under half its strength at 180 N/mm?" was answered "Yes, it stays elastic", at 80 % of its strength. The solver review found both.

**Options.** Leave it until the load at a chosen stress is worked: a load half as high again is read, with nothing said. Answer with a warning under it: the first line is what is read. Refuse it: chosen by the founder on 2026-12-27 ("Refuse those questions"). Refuse from a list of ways to write a share: the next way is missed.

**Decision.** A question of a load or of the elastic limit that names a stress which is not a strength of the joint, or has a number or a share left beside a stress once the loads, sizes, names, multiples of the load and factors of safety in it are placed, is told that a chosen adhesive stress can't be answered for yet. No load and no Yes stand beside it, and what can be asked instead is named. A modulus, a peel strength and a strength stated as a value of the joint are not such a limit. When the joint fails is answered as before.

**Consequence.** A question with a number the page does not know in it may be refused where it could have been answered. That is the safe side, and it ends when the load at a chosen stress is worked.

**Evidence.** `tests/joint-chat.test.ts`. No number of the engine changes.

## Amendment 53, 2026-12-27 (a load given for one strap or one bond; not yet confirmed by the founder)

**Context.** A joint of two bonds carries its load through both. "Each strap carries 7 kN" stated as the whole joint's load is half of what the joint carries, and in a free test on plans made wrong on purpose the page accepted all 7 such plans.

**Decision.** The bonded joint reads its loads as the bolted one does (ADR-0236 amendment 12), with straps and bonds in place of bolts and rows. "Each strap carries 7 kN", "7 kN per bond line" and "both straps carry 7 kN each" are plain, whole phrases, and the plan goes back with "= 2 * 7 kN". One strap by its place ("the top strap"), "a strap", "either strap" and "each plate" are asked about where they touch the load: "Is 7 kN the load on the whole joint, both bonds together, or on each strap?". A single lap has one bond, so nothing is asked there. The cases of one question and the values of a comparison are held to the same. "Only one strap", said to our question, settles nothing and is asked again.

**Consequence.** One reply ends the question. No list of words reaches every wording, so the first answer of every card says right under its lead "Check that this load is yours: 600 N/mm on the whole joint, both outer plates together (300 N/mm on each)." That line takes the place of the sentence of amendment 54 ("... taken as the load on ...") and is there every time, with one bond too: a joint with one bond may still be read wrongly. The answer beside the model and the answers in text have it as well (`checkYours`, ADR-0236 amendment 12).

**Evidence.** `api/tests/test_load_part.py`, `tests/load-stands.test.ts` and `tests/browser/joint-answer.spec.ts`, where a button's answer, a new load told and a load typed on the joint each show the line with their own load. No number of the engine changes.

## Amendment 54, 2026-12-27 (how the load was taken and the values used are said with the answer; not yet confirmed by the founder)

**Context.** A load told for one bolt or one strap can be read as the whole joint's, and a value can be put under another's name. The solver then answers a joint nobody has, and the answer did not show it: the bonded answer to "What is the peak shear?" said only "at 280 N/mm", and the values stood under "Values", closed until opened. In a free test with plans made wrong on purpose, every load of one part was worked as the whole joint's on the bonded page, and every pair of values exchanged was accepted.

**Options.** Check the words of the message only: it stops what it knows and misses the next wording. Leave the values folded: they are right there, and nobody opens them. Open the fold: it can be closed again, and a load's row still does not say whose load it is. Say both in the answer: chosen.

**Decision.** The bonded and the bolted answer (ADR-0236) say in one sentence under the lead how the load was taken: "12,000 N taken as the load on the whole joint, all 4 bolts together.", "7,000 N (280 N/mm) taken as the load on the whole joint, both straps together: 3,500 N on each." The sentence is written from the values the solver was given and never from the message, so it holds for every wording. It is said where it can be misread: more than one bolt, two shear planes, two bonds, or bolts nobody counted. Under the answer every value used is listed by its name, open: thicknesses, moduli, strengths and loads. The fold keeps what was read and the solver's version. Where a reply has several cards, the list stands on the first and the sentence on each. An answer in text beside the model has both as its last lines. Where an answer tries other values of an input, the list is headed "Your joint's values, before the ones tried here". An older card never takes the values of a joint stated since: it keeps its own (amendment 49).

**Consequence.** The engineer can see a wrong reading, and still has to look. A check that refuses one comes next. Answers are longer by the list.

**Evidence.** `tests/load-taken.test.ts`, `tests/browser/bolted.spec.ts` and `tests/browser/joint-answer.spec.ts`. No number of the engine changes.

## Amendment 55, 2026-12-27 (a question of another joint than the one worked is not answered from it; asked for by the founder's rule that a serious fault is fixed before anything else)

**Context.** After a joint was worked, "what is the peak shear stress if the overlap is doubled?" was answered with the peak of the joint on the page, with no word that it was of another overlap. The page read the quantity asked and not the case.

**Options.** (1) A reader of its own for the joint. Rejected for the reason in ADR-0128 amendment 5: they would drift apart. (2) Send such a question to the planner, which would work the other case at once. Left for later: it costs a model call for each and rests on the planner keeping the case, which is not tested yet. (3) Chosen: the shared reader, given what the joint holds.

**Decision.**

- `lib/joint-other-case.ts` gives the shared reader (`lib/named-case.ts`) what the joint was worked with: lengths, steps, thicknesses, moduli, strengths, strains, loads, temperatures, layups, materials and the kind of lap. It reads strictly: any number or word of change it cannot place in the joint is another case. A value stated back as the joint has it is not.
- The page then gives no number. It says which joint was worked, what the question named, and how to ask for that change.
- `jointAnswer` checks this first when it is given the joint. So do a question at a place and a comparison ("how long should the overlap be if the adherends are steel?"). A plan with only answers in it is held to the whole message, as a case the plan left out would be answered from the present joint. A plan that changes the joint has read the case, and a question answered again after a change is asked of the joint as changed; neither is checked.
- A load named passes where the answer is itself a load or compares the one named: the elastic limit, the load it fails at, what breaks first. The peak at another load does not pass.
- A question of how the answer goes with a length or a thickness, or why, may speak of a thicker or a longer one.

- Under every answer read from the result, code says which joint was solved, so an answer the reader wrongly lets through can still be told from the one asked for. Where the answer lists the values used (amendment 54), that list says it. An answer without the list, at a place or on a joint changed since, ends with one line: its kind, overlap, bondline and load.

**What it leaves.** Some wordings still pass. On 20 questions of another joint that the builder had not seen, 17 were refused and 3 were answered with the present joint's elastic limit: a changed bondline, a changed kind of joint and changed conditions, each said in words. They say which joint was solved and nothing else, and are the next change. All 10 questions of the joint itself kept their answer. A plan that makes one change and leaves out another named with it is not caught here.

## Amendment 56, 2026-12-27 (a word the page cannot read in a question of the joint is said, not passed over; the mend of amendment 55)

**Context.** Three of 20 unseen questions of another joint were answered with the present joint's elastic limit: a bondline, a kind of joint and conditions, each changed in words. The builder's own wordings showed the cause: 26 of 36 passed ("once the glue has been squeezed nearly to nothing", "a tubular joint", "in a freezer"). The reader looked for words of change it knew, and there is no end to the words that describe another joint. It also refused some questions that state the joint's own values back, two in one sentence.

**Options.** (1) Add the words found. Rejected: the next question brings new ones. (2) Refuse every word not known. Tried and rejected: 6 of 30 plain questions of the joint itself were refused over words such as "heavily". (3) Chosen: hold the words a question of this joint is made of, and look for others only where a joint can be described.

**Decision.**

- `lib/joint-words.ts` holds the words of a question of a worked joint: how people ask, what the page answers with, and the parts every joint has. The joint's own materials and kind add theirs.
- A word outside that list counts where it can describe a joint: after "with", "of", "in", "if", "when", "after" and their like, beside a part's name ("a tubular joint"), after "a", and in a sentence that sets the scene before the question. Elsewhere, as in "how heavily can I load it", it does not.
- Known words count too where they set a scene beside a part: "with only the first step bonded".
- The page then gives no number. It says which words it could not read, which joint was worked, and how to ask again, for this joint or another.
- A slip of the keyboard is read as the word meant.
- A size said back as the joint has it is taken out first, each time it is said. Beside another size's name it stays: "a 32 mm bondline" is another joint where 32 mm is the overlap.

**What it leaves.** On wordings the builder wrote after each round, before looking: 2 of the last 40 of another joint passed the first time, one of them to an answer with no number, and 2 of the last 20 of the joint itself were refused over a word. These are the builder's own, not a proof. On a set the builder never saw, marked by another thread, none of 20 questions of another joint showed a number of the joint worked, and 19 of 20 questions of the joint itself kept their answer. Without a model to read the question, 2 of the answers given before are now refused, both over an everyday word the page does not know. "With the plates in line" still passes, as all its words are a joint's own. A question of the joint in a rare word is refused and can be asked again; that is the price chosen, against a number for the wrong joint.

**After main was taken in again** (998 on it: a pulled single lap is now answered with its bending). A question of the bonded joint that names the bending or the peel in some forms ("does it hold with the bending counted?", "does it fail in peel or in shear?") is held back as not read, with no number given. This is on the safe side and is left for the next change to the reader.

**The peel and the bending of another joint.** The check passed over every question of what the calculation leaves out, as its answer had no number. Since amendment 47 it has: the peel, the moments and the surface stress of a pulled single lap. "What is the peel stress if the overlap is 50 mm?" was answered with the peel of the 25 mm lap worked. Those questions are now held to the joint like any other, with the words of the bending read. A load that bends or peels the joint by itself is another case, as the bending worked is the one its pull makes. Two answers were passed over for the same reason and are held too where they name another case: what a bent lap leaves out, which gives the lengths its parts have to run on, and an adherend's own stress, which says the peel or the doubler's load beside it. A question of the limits in words, such as "is fatigue included?", is answered as before.

**The bending asked to be counted.** "Does it hold with the bending counted?" on a pulled single lap was answered with the stress at a part's surface, or held back as not read, though the loads the page gives there have had the bending in them since amendment 47. The condition is now taken out where it is said as one and closed ("with the bending counted", "including the peel", "if you take bending into account"), and the rest is answered as the plain question.

- Only where every adhesive's bending is in the result, and for the peel only where its strength is stated. Where the result has no bending in it, the answer is what the calculation leaves out, with no load. A plan that read such a question as one of the limit was given the load of the bond held flat; that is closed too.
- Whether the joint holds, and how strong it is, are answered with the load it fails at, as that answer says first what is not checked. The plain "does it hold?" does not say so of the peel; it is unchanged here and left for its own change.
- Not taken: the bond held flat, "without" or "ignoring" the bending, a bare "with bending" (it may be a load that bends), whether the bending is counted at all, and what it changes.
- Rejected: a list of whole questions, which grows without end; and answering whatever is left once the condition is out, as a rest the page cannot read would then get a load nobody asked for. Such a rest keeps the answer it had.

Of 20 wordings the builder wrote after the code and tried once, 14 were read, and one gave a load on joints with no bending worked; after that was mended, 16 of 20 new ones, with none. The rest got the bending's own values, which name the load it fails at and what is not checked. These are the builder's own wordings, not a proof.

## Amendment 57, 2026-12-27 (every answer that gives a load of a pulled lap says that its peel is not checked)

**Context.** "Does it hold?" on a pulled single lap with 44.75 MPa of peel nobody checked led with the load it is expected to fail at and said nothing of the peel. The answers of the elastic limit, of the failure and of what breaks first said it; the whole answer, the largest stress, the forces, the steps, the stations, how much has yielded, the load at a strain and the equations did not. Double laps, doublers and a lap pulled and sheared at once were silent in the same places. Each answer was left to say it by itself, and a new one could forget.

**Decision.**

- One function, `withPeel` in `lib/joint-chat.ts`, stands around every answer read from the result, at a place too. Where an answer gives a load the lap fails, breaks, holds or yields at, or opens with Yes or No, and does not say already that the peel is not checked, it adds the line that says what is not checked (`notChecked`, amendment 45).
- The line stands right under the first load, and first where the heading gives it. It is said once. Nothing else of the answer changes.
- It names what is not checked of that joint: of a double lap the peel, and not the bending of the overlap; of a lap worked with its bending, the peel it reaches.
- Not said where the peel is checked, where the lap is sheared alone, or where the answer gives no load, as a stress alone.
- The card puts the joint's headline, with its load, under a largest stress. That load brings the line with it.

**Rejected.** A line on every card whatever it says: it would be read past, and be wrong of a lap whose peel is checked. The words in each answer: that is how they came to be missing.

**What it leaves.** A pushed lap is as before. Values compared side by side, and a length found, keep the words they had. `tests/joint-peel-said.test.ts` asks every kind of question of every joint kept from the engine and fails where a load leaves without the line.

## Amendment 58, 2026-12-27 (the main sentence of loads set side by side, and of a length chosen, says that the peel is not checked; a pushed lap says its peel and its buckling)

**Context.** Amendment 57 left two things. "Overlap the parts by 40 mm: it fails at 900 N/mm" said the peel only in the small text under it, and so did values compared, joints side by side and the input that helps most. A comparison led by a stress could give loads under it with no word of the peel. An answer of a pushed lap was not held to the line at all.

**Decision.**

- One function, `loadIsOf` in `lib/joint.ts`, writes the end of a main sentence that gives a load: "with peel not checked", with "the bond held flat" before it where that is so. Comparisons, joints side by side, a range, inputs ranked, a patch, an overlap and a length by a rule all end with it.
- Where the joint is pushed it names the buckling too, and the bending of a single lap, which is not worked for a push.
- Nothing is added to a stress or a ratio that leads, to a joint sheared alone, to a bolted joint, or where the peel is checked. A length chosen with the bond held flat, whose load with the peel in it stands right under it, is not said to be unchecked.
- Any of these cards that gives a load anywhere says under it what is not checked, a stress that leads or not.
- `withPeel` (amendment 57) holds every answer of a pushed lap as well: the peel and the buckling are both said, in one line.

**Rejected.** A second line beside the main sentence: it is what was read past. "Peel" on every card: wrong of a lap whose peel is checked.

**What it leaves.** Plans written on the server, before anything is worked, keep their words. `tests/joint-lead-peel.test.ts` holds the kept comparisons, designs and trials, and every kind of answer of the kept joints turned round.

## Amendment 59, 2026-12-27 (what the temperature alone breaks down has no load, and a bond is not laid out under a pull and a shear at once; not yet confirmed by the founder)

**Context.** Two questions stopped with a program error. "What would make it stronger" stopped where one value tried let the temperature change alone take the adhesive past its elastic limit: such a joint has no load (amendment 24), and the missing load was divided. A bond to be laid out under a load along the joint and a shear load in its plane stopped where the lengths were open, as the first length is sized from equations that a joint under both loads does not give. With the lengths of the steps stated it did not stop: it gave the load along the joint alone, with the shear beside it unsaid and no adherend checked for its break.

**Options.** For the layout: size the first length from the load along the joint alone, which works, and then say both loads and the unchecked adherends in every line of the answer. Or refuse it, and say what does work: chosen, as a joint whose overlap is stated is answered under both loads already.

**Decision.** A value tried that the temperature alone takes past the elastic limit is listed with no number and that reason, for a load and for a stress. Where the joint itself is past it, the question is refused with that reason; before, it asked for a strength that was stated. So is a bond to be laid out. A bond under a load along it and a shear load in its plane at once is not laid out, whatever lengths are stated: "State the overlap, and the joint is worked under both".

**Consequence.** No number that was given and right changes. Laying out a bond under both loads is still to be built.

**Evidence.** `engine/tests/test_joint_design.py`, with the stress of the temperature change by a closed form written there, and `tests/joint-design.test.ts`.

## Amendment 60, 2026-12-27 (a load asked of a bond has a kind, and is held only against a limit of that kind; not yet confirmed by the founder)

**Context.** Amendment 59 refuses a bond under a pull and a shear in its plane at once where both are stated on the joint. A load can also be asked of the bond ("what overlap carries a pull of 130 N/mm as well?"), and that one was looked at by nobody: with a shear on the joint the bond was laid out for the shear alone, its limit in shear was held against the pull, and the answer said that the pull is carried. The line under it called every load asked a pull or a push. The other way round, a shear asked of a joint with no load was worked as a pull.

**Options.** Lay the bond out under both loads: still to be built. Read the kind from the path the plan puts the load under: the plan had one path for both, and a plan that takes the wrong one would again be believed. Or read it from the words round the number, as pushes and pulls are read: chosen.

**Decision.**

- A load asked of a bond is along the joint (`design.load`) or a shear in its plane (`design.shear`). The engine holds it only against a limit of its own kind, and gives the kind with it. A shear stated with the joint, with none asked of the bond, is held against the bond laid out as the joint's own pull is (amendment 50): it was compared with nothing, so a load past what the bond allows went unsaid. The overlap by a rule of the plastic zone is sized under a shear by the load it has to pass, no adherend's own break being worked there, and every bond laid out under one says that this is not checked. For a doubler it is refused.
- A bond is refused, in the words of amendment 59, where the joint's own loads, those held on it and those asked of the bond are of both kinds, and where a message writes one number plainly as both and the plan states it once.
- One number said twice, once of a pull or of a load with no kind and once of a shear that no plain word puts in the plane ("a pull of 200 N/mm and a shear of 200 N/mm"), may be one load or two. It is asked, also where the plan states just one of them: "one load along the joint or a shear load in its plane, or are they two loads at once?". "Both" is refused as two loads.
- A word of the other kind with no number on it asks at most. It never refuses a plan that states the pull.
- The planner settles the kind from the words round the number and puts the load under its own path, whatever the plan said (`joint_load_kind.py`). A number with no word of its kind is along the joint, as everywhere on this page, unless a shear load is on the joint or in the message, or the load is called neither: then it is asked, "along" or "shear".
- Every pull shears the glue. A shear said of the adhesive, the bond or the bonded area ("the bond sees 300 N/mm in shear"), or as the way the joint gives way ("so that it doesn't shear off under 300 N/mm"), is the pull that gives it, also where the load's own number is on it. One pull, said again as the bond's shear, is one load. A pull and a shear, each with its number and both said of the bond, are two, whichever comes first ("the bond carries 200 N/mm of shear and 200 N/mm of tension"); "the bond carries 300 N/mm in shear and the strips 300 N/mm in tension" stays one. A pull said of the lap, the joint or the sheets after the glue's own shear ("the glue carries 300 N/mm in shear when the lap is pulled with 300 N/mm") is that one load, unless a word adds it ("also", "too", "as well", "plus", "besides", "in addition"). A shear said not to be there ("no in-plane shear in it", "rather than sheared in its plane", "Nxy is zero") asks nothing, however the sentence goes on, unless a number or an exception follows ("no shear flow above 60 N/mm"). "Do not ignore the shear flow" denies nothing. A load spread over the width is no load across it.
- A load is a shear in the plane only where plain words say so of the sheets or the panel: in the plane, a shear flow, Nxy, racking, a web's or a skin's shear. "In shear" or "a shear load" of a lap with none of these is open, and is asked; where the same sentence says that the lap is pulled, it is that pull. A shear flow through the adhesive with no panel named, or from one sheet to the other, is asked too.
- A load that the plan states on the joint as a shear in the plane, where the message says it of the bond or of a pull, is sent back, and the other way round.
- A load said to come on top of an equal one ("what overlap carries another 95 N/mm?") is not held against the first one alone: its kind is asked, and of one kind the whole load is asked for.
- Of a bond laid out for a shear, the main sentence and the yes under it say "of in-plane shear" beside the load. The line under the answer names that load once.
- A shear asked of a joint with no load is put on the joint, so that every number of the answer is of the same load.
- The line under every reply names the load the numbers are for and the kind that is not there: "a pull of 200 N/mm and no in-plane shear, as the model has them". It is read from the joint worked and from no message, so a load that the reading missed, in whatever words, can be seen to be missing.
- The line names the load asked by its kind. A layout kept from before, with a shear on its joint and no kind told, gets no yes and says why.

**Corrected before it merged.** The first form of this amendment took any shear with a load's number on it for one in the plane. "The sheets are pulled, so the bond sees 300 N/mm in shear" was laid out at 19 mm, which a pull takes to the adhesive's strength at 276 N/mm as the lap bends; a pull needs 31 mm. A later form laid out "a pull of 200 N/mm and a shear of 200 N/mm" for the one the plan stated, with nothing said of the other, and refused "pulled with 95 N/mm and there is no in-plane shear in it" as two loads.

**Limit.** The words are read by rules, and an engineer can always find words that no rule holds. A second load of the same size told in words these rules do not know is passed over, as every version before this one did; the line under the answer says that the kind is not there. With a number of its own it is named as not read too.

**Consequence.** What the model is shown does not change. "What overlap carries 300 N/mm in shear?" costs a question, which it did not before. A pull asked while a shear is held is refused now, where it was laid out for the pull with a line that the shear is not used.

**Evidence.** `engine/tests/test_joint_design.py` (closed forms of the lap's limit under each load), `api/tests/test_joint_load_kind.py`, `tests/joint-stands.test.ts`, `tests/joint-lead-peel.test.ts`. The plans are written by hand; no check with a live model yet.

## Amendment 61, 2026-12-27 (a value at a place is the joint's last worked, and says so where the page's joint has changed since; follows the founder's rule that a serious fault is fixed before anything else)

**Context.** A value at a place is worked by a call of its own. The page read its joint again when the call came back, so a bondline changed from 0.15 to 0.03 mm in between got "22.66 MPa ... Solved for: ... bondline 0.03 mm". The right value there is 49.32 MPa, above the adhesive's 35 MPa. In the conversation, after a load of 3,000 N/mm could not be worked, a value at 3,000 N/mm stood on a card whose drawing and values were the 250 N/mm joint's.

**Options.** (1) Work the place on the joint the page holds and name that one. Rejected: beside a joint that was not worked, the card would hold two joints. (2) Chosen: one joint for the whole answer, the one last worked.

**Decision.** `answerHere` (`components/workspace/joint-chat.tsx`) takes the joint once, when the question is asked: the one the page's answer was worked for. The place, the middle, the check of another joint, the card and the line "Solved for" all use it. Where the page's joint is another one by then, the answer says "The joint on the page has been changed since, and this is not an answer for it." A question of the joint "now", or "with the change", while the change is not worked gets no number (`asksOfNow`, ADR-0099 amendment 25). With no joint worked yet, the place is worked on the joint the page holds and names that one.

**Limits.** A comparison at several values is still worked on the joint the page holds, and shows its own.

**Evidence.** `tests/browser/joint.spec.ts`: the bondline changed while a place is worked, a load the service cannot work, then a place, a place "now", a place at that load, and the peak.

## Amendment 62, 2026-12-27 (a value asked for a part changed in a word is not answered from the joint worked; follows the founder's rule that a serious fault is fixed before anything else)

**Context.** "What is the peak shear stress for weaker adherends?" got 22.66 MPa, the peak of the joint worked. "With weaker adherends" was already refused (amendment 56). "Weaker", "strong" and "thin" are words of plain questions too ("which adherend is weaker?"), so after "for", "in" or "of" they were read as known.

**Options.** (1) Take those words out of the plain ones. Rejected: "is the bond weaker than the plates?" would be refused. (2) Chosen: such a word straight before a part, after "for", "in", "of", "on", "at", "from", "by", "between" or "with" and with no "the", or on its own before the question ("weaker adherends: what is ..."), names a part of another joint.

**Decision.** `ofAnother` in `lib/joint-words.ts`. The answer gives no number, says which words were not read and names the joint worked. "In the weaker adherend" is still the joint's own. The bolted joint page shares the reader and gets the same rule, with its own parts ("for weaker bolts", "in weak cover plates"). One part named without "the", "thin plate side", is the joint's own, said in a hurry, and "typical of good joints" asks how this one compares.

**Limits.** "For steel bolts" on the bolted page is still answered where the joint worked does not say what its bolts are. A question of joints in general ("does the shear peak at the ends in thin adherends?") is refused in the same words. "The thicker plate" was refused before this and still is.

**Evidence.** `tests/joint-other-case.test.ts`, `tests/bolted-other-case.test.ts`: 52 questions of a changed part, and the plain ones that were answered before and still are. None of the 1,854 questions of the banks is read otherwise on the joint page, and none on the bolted page but the one this adds.

## Amendment 63, 2026-12-31 (a fracture energy is no load of a bonded joint, and says nothing of its material; confirmed by the founder as the brief of this change, 2026-12-31)

**Context.** 0.3 N/mm is a load on each millimetre of a joint's width and is also 0.3 kJ/m² of a crack. A plan that put such an energy where the load belongs passed this page's check: on a joint told whole in one message with an energy and no load, all 12 of 12 wordings were worked at the energy ("The film's GIc is 0.9 N/mm" as a pull of 0.9 N/mm). On a joint already set up, the page asked instead whether the material had changed, and after "The same." worked it at the energy. The flush scarf page has refused this since ADR-0243 amendment 11.

**Options.** (a) The scarf page's rule on this page too (chosen). (b) Tell the model in the planner's instructions that an energy is no load: the instructions grow on every question, and a plan that is wrong anyway still passes. (c) Refuse every message with a fracture energy: the load beside it is good.

**Decision.** `api/src/anisotropy_api/energy_not_load.py` holds what the scarf page did, and the bonded and the bolted page ask it before any other check of a plan.

- Every load that any step of a plan states is looked at: on the joint, held beside another, in a case, to compare, asked of a design, or named in the question of an answer.
- A figure the words give to an energy goes back to the planner, to be left out. One that may be either is asked of at once: "Is 268 N/mm the load, or a fracture energy?" The answer goes with the figure's name, so that the next plan reads it. The rule for which is which is ADR-0243 amendment 13.
- An answer lists the energy as not used. A message that holds nothing else changes nothing and says so with the load that stands.
- An energy alone no longer makes the page ask whether the material changed: its words are left out of the search for another material. A new material named beside one, "the film is now FM 300 with GIc 1.3 N/mm", is still asked about.
- The instructions the model reads are as they were.

**Evidence.** `api/tests/test_energy_not_load.py`, `tests/load-or-energy.test.ts`; the 12 wordings on a whole joint, 0 taken after; every earlier test of this page passes. No figure per width of the question banks that was read as a load is asked of now, and three questions join them. Every plan is written by hand; the real model has not been asked. 90 new messages for the three pages, 30 on this one, written and kept by someone who does not build, are run once on the finished code.

**Limits.** An energy is not used in any calculation. A message in words that name neither a crack, a toughness, a test nor an energy is read as before. A plan that wrongly answers without an energy that stands in a test's words ("DCB gave 1.3 N/mm") does not list it.

**How we will know it was wrong.** A joint worked at a load that the message gives as a toughness, or a load plainly given that the page asks about.
