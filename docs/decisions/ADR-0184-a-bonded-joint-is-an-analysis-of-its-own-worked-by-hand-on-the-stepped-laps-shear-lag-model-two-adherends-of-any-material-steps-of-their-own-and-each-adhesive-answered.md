# ADR-0184: A bonded joint is an analysis of its own, worked by hand on the stepped lap's shear-lag model: two adherends of any material, steps of their own, and each adhesive answered

- Status: Proposed; its page under FEA since amendment 1; a joint stated in words is planned since amendment 2; a joint's words open its page from every start since amendment 3
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Offer bonded joints directly", his choice on the card asking whether a customer who states a bonded joint is offered one directly or only through the repair). The table's form, its words, the answer's contents, the slices and what is left for later are the drafter's | Drafted by: Claude Code
- Related: [ADR-0002](ADR-0002-si-units-inside-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0026](ADR-0026-run-record-contents-and-startup-policy.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), `engine/src/anisotropy_engine/joint.py`, `engine/tests/test_joint.py`, `api/tests/test_joints_api.py`, `engine/docs/theory.md` Section 16
- Area: engine, api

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

