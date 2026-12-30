# ADR-0136: A repair's chat reads one change into the engine's form and previews it on a copy, and a sweep names the smallest repair whose adhesive stays elastic at a load, with that pick solved as a slice

- Status: Proposed; an amount to add is asked for its value, never set, amendment 1; a repair stated from the engineer's words in one change, amendment 2; several values in one message are told to go one at a time, amendment 3; where it fails first and in which ply is read from the run that carried it, the plies' stress is a ply's, and each is marked, amendment 4; a change of units converts every number a repair holds, amendment 12; a load is worked with the factor of safety stated, and every load says which factor it counts, amendment 14; a question at a load, or a multiple of it, is answered at that load where the page holds the run, and an answer that is not says so, amendment 15; a load keeps the unit it is written in, and the page converts a load per width, which amendment 5 did not, amendment 16; changes of the load said one after the other are worked in that order, or asked about, amendment 17; a repair is judged at its own load unless the question states another, points back to one or an earlier message asks more of it, and a fracture energy is no load, amendment 18; a ply given another material leaves what was measured on the one before, says what was taken out, and no load to failure is worked until the new values are stated, amendment 19
- Date: 2026-11-21
- Decided by: Founder, 2026-11-21 ("Start slice 5 make no mistakes"; and his choice "Smallest that stays elastic" on the card "Choose what the repair's sweep may claim when you name a load") | Drafted by: Claude Code
- Related: [ADR-0128](ADR-0128-a-wings-chat-reads-a-change-of-plies-into-the-engines-form-and-previews-it-on-a-copy-answers-from-the-wings-report-and-the-reference-pages-and-the-wing-changes-only-on-the-engineers-apply.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0135](ADR-0135-a-stepped-patch-repair-is-worked-on-a-page-of-its-own-under-fea-by-hand-on-every-change-and-as-a-solved-slice-on-request-and-its-report-is-a-page-laid-out-for-paper.md), [ADR-0127](ADR-0127-the-wings-references-are-three-pages-in-our-own-words-design-rules-test-methods-and-allowables-searched-by-subject-with-the-wings-theory-each-section-with-the-other-words-it-is-asked-by.md), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md), [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md), `engine/src/anisotropy_engine/repair/changes.py`, `engine/src/anisotropy_engine/repair/sweeps.py`, `lib/repair-chat.ts`
- Area: engine, api, website, assistant
- Index: A repair's chat reads one change by fixed patterns into the engine's form, the engine previews it on a copy and the engineer applies it; a sweep of one quantity names the smallest repair whose adhesive is still elastic at a load named, that pick is solved as a slice, and it is never called a strength or a design (proposed; an amount to add, "5 mm bigger", is asked for its value, never set, amendment 1; a repair stated from the engineer's words in one change, its materials, plies, steps, adhesive and units, the engine writing and converting it, amendment 2; several values in one message are told to go one at a time, never asked back, amendment 3); where it fails first and in which ply read from the carried run, the plies' stress a ply's, each marked on the 3D repair, amendment 4; the elastic answer is at the load named, amendment 5; a change's number read whole, amendment 6; the plies' stress and the step's shear asked, amendment 7; one step's own length never set on every step, amendment 8; one angle given for every ply is every new ply's, amendment 9; a repair is stated from nothing and answered in its conversation, a value left out asked for, amendment 10; a sweep takes the values listed, and is answered in the conversation, amendment 11; a change of units converts every number a repair holds, amendment 12; a question of another repair than the one worked is told so, and every answer says which repair it is for, amendment 13; a load is worked with the factor of safety stated, and every load says which factor it counts, amendment 14; a question at a load, or a multiple of it, is answered at that load where the page holds the run, and an answer that is not says so, amendment 15; a load keeps the unit it is written in, amendment 16; changes of the load said one after the other are worked in that order, or asked about, amendment 17; a repair is judged at its own load unless another is asked for, and a fracture energy is no load, amendment 18; a ply given another material leaves what was measured on the one before, says what was taken out, and no load to failure is worked until the new values are stated, amendment 19)

## Context

The repair's page (ADR-0135) has no chat: a repair is changed field by field in the model tree. The plan's fifth slice is "Add a step", "make each step 0.5 in", and a first sweep, "the smallest repair that brings back a strength you name".

Two facts shape the sweep.

1. The engine gives no strength. Its hand calculation (ADR-0130) and the solved slice (ADR-0132) are elastic: they give the largest bondline stresses and the load at which the adhesive reaches its elastic limit, which every page prints beside "Not the repair's strength".
2. In that elastic model the step length soon stops mattering. Worked by the engine on `engine/examples/example-patch-repair.toml` (100 N/mm, shear strength 30 MPa), the load at the adhesive's elastic limit is 172.4 N/mm at a 0.5 mm step, 216.8 at 2 mm, 233.5 at 4 mm, 238.2 at 8 mm and 238.5 at 10 mm and every longer step the panel holds. On `example-external-patch-repair.toml` it is 142.2 N/mm from 2 mm up. What does move it: the four plies cut as one, two and four steps give 144.1, 178.9 and 238.5 N/mm; a bondline of 0.15 mm in place of 0.1 mm gives 292.1 N/mm. So a pick made on step length alone names a very short step, true to the model and not a design.

The founder was shown fact 2 on a card on 2026-11-21 and chose: the sweep names the smallest repair whose adhesive stays elastic at the load named, checks that pick in a solved slice, and says plainly it is not a strength or a design rule.

## Options considered

How a change is made:

1. **The page's patterns read one change into the engine's form, the engine previews it on a copy, and the engineer applies it** (chosen): the wing's way (ADR-0128). Every number in a change is one the message writes; a unit in the message goes to the engine with the value, which converts it (ADR-0002); nothing changes until Apply, and an applied change can be undone.
2. The chat changes the repair at once. Rejected: a misread message would change the model unseen.
3. A model reads the message. Left for later, behind a guard, as for the wing: no model reads a repair's message on the hosted site in this slice. An outside assistant reaches the same previews through the MCP server.

What a sweep may claim (the founder's card):

1. **The smallest repair whose adhesive stays elastic at the load named, the pick solved as a slice** (chosen).
2. Tables only, and no pick until the adhesive's yielding is modelled (the plan's sixth slice). Not chosen by the founder.
3. "The smallest repair that carries the load" or "that brings back the strength". Rejected: the engine has no strength to compare with (fact 1).

What a sweep varies:

1. **One stated quantity at a time** (chosen): the step length, the number of steps for the same plies, the bondline's thickness, the cover plies' overlap or the patch's overlap. A table of one quantity can be read and checked by eye, and every row is the hand calculation of a whole repair file.
2. Several at once, searched by an optimiser. Rejected for now: nothing to check its answer against, and a result nobody can read back.

How the pick is checked:

1. **The API solves the pick's slice in the same request** (chosen), when the repair states what a solve needs: the hand calculation has no peel stress and no ply stresses, so a pick is reported by both. A pick the slice does not hold is said so.
2. Sweep with solved slices throughout. Rejected: about 3 s a row.
3. The hand calculation alone. Rejected: the pick would rest on the weaker of the two models.

Where the chat's explanations come from:

1. **A page of our own words, "Bonded repairs", with its public sources, searched with the repair's theory by the subject "repair"** (chosen): as the wing's references (ADR-0127). The repair's theory sections stay out of every other search (ADR-0102 amendments 5 and 6).
2. A model's own knowledge. Rejected: ADR-0001, ADR-0102.

## Decision

**A change.** `anisotropy_engine.repair.changes.RepairChange` is one change: a quantity set to a value (`step_length`, `bondline`, `load`, `damage`, `cover_overlap`, `patch_overlap`, each with the unit the engineer wrote, or the file's), steps added or removed, the number of steps set, or the same plies regrouped into more or fewer steps (`plies_per_step`). `change_repair` writes the repair file the change gives and never changes the one given. A new step of a patch whose plies are listed (every patch bonded on top, and a flush patch with its own layup) needs its plies' angles, and is refused without them. `preview_change` reads both files by the engine's own rules, works both by hand and returns the changed file, the change in one sentence, and both summaries: the largest bondline shear and where, the load at the adhesive's elastic limit, the repair's width, its steps. A change the repair cannot take is refused in the engine's words.

**A sweep.** `anisotropy_engine.repair.sweeps.RepairSweep` names one quantity and, optionally, its range and a load. `sweep_repair` works the repair by hand at every value (the values are round ones the engine chooses, about 25 of them, with the repair as it stands among them) and returns a row for each: the value, the repair's width, the largest shear and where, the load at the elastic limit, or the engine's refusal of that value. With a load named, each row says whether the adhesive is still elastic at it, and the pick is the row of the smallest repair that is (the narrowest, then the nearest to the repair as it stands). The answer also says from which value the limit load stays within 1 % of its value at the end of the range: where the quantity stops mattering. A sweep with a load needs the adhesive's shear strength and is refused without it.

**The words.** A pick is "the smallest of these whose adhesive is still elastic at N". It is never the repair's strength, a design, a margin or "carries". Every sweep answer carries "Not the repair's strength" and, for the step length, that a short step that keeps the adhesive elastic is not a design rule for step length.

**The API.** `POST /v1/repairs/changes` previews a change. `POST /v1/repairs/sweeps` runs a sweep and, with a pick and `confirm` (the default), solves the pick's slice as `/v1/repairs/solve` does, returning its largest shear and peel, what comes first and at what load, and whether that load is at or above the load named. A solve that cannot run leaves the sweep's answer whole and says the pick is not checked. `POST /v1/workspace/theory-sections` takes `about: "repair"`.

**The page.** `lib/repair-chat.ts` reads a message by fixed patterns into one of: a change, a sweep, a question about the result (the largest shear, the limit load, the peel stress, the first ply, the patch's forces, the repair's size, its layups, or a verdict), a question of why, how or what a thing is, a command (solve the slice, the report, the STEP file), or "not read". A question about the result is answered from the report and the solved slice the page holds, every number as the engine or the solver gave it. A question that asks for a verdict ("is it strong enough?") is answered that the page gives no strength, with what it does give. "Solve the slice" starts the solve. The chat sits under the assistant's words; the line "This page has no chat yet" goes.

**Outside assistants.** The MCP server gains `read_repair`, `repair_results`, `preview_repair_change`, `sweep_repair` and `search_repair_references`: read and preview only, as the wing's.

**Questions.** `tests/assistant-questions/repair.json` holds the repair's questions (ADR-0121). The real-model "Assistant check" of the bank is run on the founder's word, since it spends his key.

## As built (2026-11-21)

Built as decided, with these additions and differences.

**Engine.** `engine/src/anisotropy_engine/repair/changes.py` (`RepairChange`, `change_repair`, `preview_change`, `summary`, `change_words`, `shown`) and `sweeps.py` (`RepairSweep`, `sweep_repair`, `pick_check`).
- A sixth action, `regroup_steps`: the same plies cut in `count` steps ("cut the same plies in 2 steps"), beside `regroup` (steps of `count` plies each).
- `shown` prints a number as the page does (four significant figures), so the engine's sentences and the page's tables read alike.
- A value's unit is the one written or the file's own; a unit of another kind ("set the step length to 5 MPa") is refused in words.
- `sweep_repair` also returns `answer`, the one or two sentences of `words` that answer the sweep (the pick, that there is none, or with no load named where the curve goes flat), and `cautions`. The swept quantities are the step length, the bondline's thickness, the cover plies' overlap, the patch's overlap and the number of steps the same plies are grouped in.
- `pick_check(target, solved)` words what the pick's solved slice says. What reaches its limit first in the slice may be the peel stress or a ply, which the hand calculation does not hold. A first limit within 2 % of the load named (`MESH_MARK`, the mark of ADR-0132 for what a finer mesh may move) is called too close to say: `holds` is null and `close` is true.
- `StepLap.peak_shear` names the place of the largest shear by the first of the ends that reach it within one part in 10^9. The end of one step and the start of the next are one place, and before this two repairs alike but for a small change could name it differently.
- The shorthand for the load at which the adhesive reaches its elastic limit is "elastic limit load" everywhere a person reads it, never "limit load" alone, which in aircraft work means a design load.

**API.** `POST /v1/repairs/changes` and `POST /v1/repairs/sweeps` (`api/src/anisotropy_api/main.py`, `schemas.py`: `RepairChangeRequest`, `RepairChangeAnswer`, `RepairSweepRequest`, `RepairSweepAnswer`). The theory search takes `about: "repair"` and then searches the repair's own theory sections and one new page, `engine/docs/references/bonded-repairs.md`, eleven sections in our own words with their sources named, of the subject "repair-references" that no other search finds (`theory.repair_sections`).

**The page.** `lib/repair-chat.ts`, `components/workspace/repair-chat.tsx`, styles in `app/workspace/workspace.css`. Beyond the decision:
- A fragment takes its question, its sweep or its change from the message before it: "and at 250?" after "is the adhesive still elastic at 200 N/mm", "now 0.2 mm" after "set the bondline to 0.15 mm".
- A sweep's answer is its `answer` sentences, the check and the cautions; the rest of its sentences and the table are folded under "Details". Where the pick's slice does not hold it, or is too close to say, the heading says so ("by hand; the slice says no", "by hand; too close in the slice").
- A change the chat does not make (the layups, the materials, the kind of repair) is said to be made in the model tree.
- Every heading is 60 characters at most.

**Outside assistants.** `mcp-server/src/anisotropy_mcp/server.py`: the five tools, and rules 16 to 20 of the instructions sent to the client's model (numbers only from the repair's tools; no strength, failure load, margin or verdict; one change at a time with the unit as written; a sweep's `answer`, `check` and `cautions` as written; why and how from the reference sections). The two examples are named `example` and `example-external`; a repair file's text is taken as well.

**Left as it is.** The engine reader's refusals of a swept value speak in metres inside a sweep in millimetres ("The repair is 0.2 m across…"): the reader's words from ADR-0131, not changed here. "Increase the overlap length to 15 mm" on a flush repair is read as the cover plies' overlap, and the preview says so. One question of the bank is a marked gap: a shear stress asked at a named place is answered with the largest and its place.

**Checks.**
- `cd engine && uv run pytest -q tests/test_repair_changes.py`: 36 passed. `cd api && uv run pytest -q tests/test_repairs_api.py tests/test_theory.py`: 25 and 13 passed. `cd mcp-server && uv run pytest -q tests/test_server.py`: 23 passed. `npx tsx --test tests/repair-chat.test.ts`: 16 passed. `npx playwright test --config playwright.studio.config.ts repair.spec.ts`: 13 passed.
- The answers the page's tests draw are the engine's and the solver's: `scripts/repair-choices.py --solve` writes `tests/fixtures/repair/example-change.json`, `example-step-change.json`, `example-sweep.json` and `example-sweep-check.json`, and `api/tests/test_repairs_api.py` and `fea/tests/test_repair_page.py` hold them to the API and the solver.
- The bank, `tests/assistant-questions/repair.json`: 41 questions, 8 of them answered by a tool, 6 by a reference section, 1 marked gap. Check 1 passes on the page's, the API's and the MCP server's side. The real-model check has not been run.
- The example: by hand the largest shear is 12.58 MPa under 100 N/mm and the adhesive reaches its elastic limit at 238.5 N/mm. A sweep of the step length from 3 to 25 mm at 230 N/mm picks 4 mm (the repair 74 mm across, 233.5 N/mm by hand), and from 6 mm up the elastic limit load stays within 1 % of 238.6 N/mm. A sweep of the number of steps gives 144.1, 178.9 and 238.5 N/mm for 1, 2 and 4 steps.
- The pick's slice at 4, 8, 16 and 32 elements to the bondline's thickness beside every edge: the largest shear 11.65, 11.72, 11.71, 11.73 MPa; the largest peel stress 4.154, 4.117, 4.104, 4.107 MPa; the adhesive's elastic limit at 257.6, 256.0, 256.2, 255.8 N/mm. The pick of a bondline sweep at 260 N/mm (0.12 mm, 261.3 N/mm by hand): 10.21, 10.26, 10.26, 10.28 MPa; 3.693, 3.692, 3.660, 3.661 MPa; 293.7, 292.5, 292.3, 291.8 N/mm. From the default (8) to 32 the shear moves by 0.2 % and the peel stress by 0.9 % at most, and the check's answer is the same on every mesh. The study's script was not kept.

## Why (evidence)

- Fact 2 above: `engine/tests/test_repair_changes.py::test_the_examples_limit_load_goes_flat_in_the_step_length` holds the example's numbers.
- The wing's chat has worked this way since ADR-0128 (preview on a copy, Apply by the engineer).
- No evidence yet that engineers ask a repair's chat for these changes in these words: the question bank is written from the plan's examples and the wing's bank, not from use.

## Consequences

- A repair can be changed and compared in words, and "what if" is one message.
- The sweep's pick teaches what the elastic model says: more steps and a thicker bondline lower the peak, a longer step does not. It can name a step far shorter than practice uses; the words beside it carry that.
- Every sweep row is a whole hand calculation, so a sweep costs milliseconds; the one solved slice costs seconds and is the API's longest wait on this page.
- The patterns read English as engineers typed the plan's examples. What they cannot read is said plainly, with examples.

## How we will know it was wrong

- An engineer reads a pick as a design or a strength: the wording, or the pick itself, goes (option 2 of the card).
- The solved slice often fails to hold the hand calculation's pick: the sweep should rank by the slice.
- The bank's real-model run shows an outside assistant quoting a pick as a strength: the tools' instructions change before the feature is offered to one.

## Amendment 1, 2026-12-02 (an amount to add is asked for its value, never set)

**Context.** "make the hole 5 mm bigger" set the damage's diameter to 5 mm (found 2026-12-01 by the repair's CAD slice, [ADR-0151](ADR-0151-cad-reads-and-changes-a-repairs-shape-through-its-repair-file-by-typed-shape-changes-that-wrap-the-engines-repair-changes-and-the-engine-judges.md), bank `cad-repair-shape`). The chat counted a change as relative only by %, "by", "times", double or half, so a number with its unit before "bigger" was read as the value to set; "add 5 mm to the step length" was read the same way.

**Options.** (1) Work the new value out on the page (25 + 5). Rejected: this record keeps the chat to the value it is given; the shape tools work a relative change out (ADR-0151), and the repair's CAD page is where they will be offered. (2) Read the amount as relative and ask for the value, as for "make the steps longer". Chosen.

**Decision.** Option 2: `BY_AN_AMOUNT` in `lib/repair-chat.ts`. A number and its unit before bigger (or "biger"), larger, smaller, longer, shorter, wider, narrower, thicker, thinner, deeper, shallower, higher, lower, more or less, "add 5 mm to", "plus" or "minus" an amount, and "take 1 mm off" make a change relative, so the chat answers "To what value? ..." with an example.

**Evidence.** `npx tsx --test tests/repair-chat.test.ts`: 22 passed, eight such messages asked for their value and four values still set (2026-12-02); `tests/browser/repair.spec.ts`: 17 passed.

## Amendment 2, 2026-12-04 (a repair stated from the engineer's words in one change; not yet confirmed by the founder)

**Context.** The repair's chat and its planner could change only a few sizes of the repair the page holds (the step length, the bondline, the load, the damage, the two overlaps) and its steps. An engineer who states a repair in words, its laminate's material and plies, a patch or cover plies of another material, the steps and their lengths, the adhesive and the units, had no way to set it but the page's rail, field by field. The founder asked, 2026-12-04, that the product's agents be able to solve whole engineering problems themselves ("if any agents are missing or code is missing for the agents please let me know or deploy them").

**Options.** (1) Teach the page's fixed patterns every value: rejected, a description is many values in one sentence, which this record keeps to one change a message. (2) Let the model write the repair file itself: rejected, the model would then convert units and work out constants (ADR-0144: every number is the sentence's and the engine converts). (3) One more change of the engine's, `describe`, whose values are each a path of the repair file, a number as written with its unit, a count, a list or a choice, written by the engine and read back by its reader; the planner plans it as one step and the server checks every number against the sentence: chosen.

**Decision.**
- The engine (`repair/changes.py`): `RepairChange(action="describe", stated=...)`, each `Stated` a path of `STATED_PATHS` (68: the units, the kind, each of the laminate's, the patch's and the cover plies' material keys, layup and number of plies, the steps' count, plies and lengths, the overlaps, the patch's shape, the adhesive, the hole, the panel and the load) with a number in its unit, a ratio, a count, an angle or words. `describe_repair` writes the file: the units first, every value kept converted (`in_units`); a material table stated is a new one (its layup and overlap kept unless stated), or one constant of a typed material set alone; a ply isotropic in its plane by E and nu, its G12 worked as E / 2 (1 + nu), and in every direction its constants through the thickness too (theory Section 17); a layup of such plies by its number of plies at 0°; a new adhesive when its shear modulus is stated, else the values stated set in it; what is not stated kept. A library material and typed constants together, an orthotropic layup by a number of plies, a new number of steps on listed lengths without new lengths, and a size of zero are refused in words; the reader refuses what is missing. `describe_words` gives the line the engineer ticks, each value in the file's units after the value as written when that was in another unit ("E 20 GPa (20,000 MPa)"). A change that states nothing dumps as before.
- The planner (`planner_kinds.py`): the repair's tools begin with `describe`, whose `stated` is a list of entries `{path, value, unit}` (no union and no optional parameter, so the schema keeps 12 unions). Every number and count is the sentence's, every unit written beside it (one written everywhere and given with none is refused), a name words of the sentence, a library material one the library holds by its id or name, a choice one on offer. Another tool states nothing. The view adds each path in words and what the laminate, the patch and the cover plies are made of, never a typed material's name. An answer may follow a change, read from the hand calculation of the repair the plan leaves, as the page already answers it. The planner's words (`REPAIR_PLAN_SYSTEM`) say a sentence that describes the repair in values is one describe step, first, with only the values it writes. A material typed by its constants states its ply thickness with them, and what the reader finds missing is refused in the offer's words ("the patch's ply thickness is not stated", `in_words`), never a key of the file, for the engineer and for the model's second try alike.
- The page (`lib/repair-chat.ts`): `describesRepair` sends a sentence with a material's constants and a number, or three values or more each with its unit, to the planner, where a model reads; a question is never one.

**Evidence.** `cd engine && uv run pytest -q tests/test_repair_changes.py`: a typed isotropic laminate, its plies, a patch isotropic in every direction, listed lengths and a new adhesive give the file written by hand and the same hand calculation; units converted keep the elastic limit load the same; seven descriptions are refused in words. `cd api && uv run pytest -q tests/test_planner_kinds.py -k "described or description"`: the plan's line is the engine's, every number, unit, name, count, choice and library material is checked against the sentence. `npx tsx --test tests/plan-kinds.test.ts`: four descriptions go to the planner and five sentences do not; the repair bank asks three descriptions. The real-model check of 2026-12-04 (run 47408726798) held 7 of the 9 repair plans; one left a typed patch's ply thickness out and the card showed the reader's key, and one showed E only in the file's unit: both answered by the two sentences above, `cd api && uv run pytest -q tests/test_planner_kinds.py -k "words"`; the re-check of the real model is UNVERIFIED until it runs.


## Amendment 3, 2026-12-07 (a message that states several values is told to send one change at a time, never asked back for a value it gave; not yet confirmed by the founder)

**Context.** A live test on 2026-12-07 sent a repair problem, stated whole, to the chat's own reading ("Read it the usual way" after the planner refused it). The message gave the bondline's thickness with its unit, and said "half" elsewhere about the load. The chat read the bondline as a change by an amount (amendment 1) and asked "To what value?" for a value the message held. That fails criteria 2 and 11.

**Options.** (1) Read every value of such a message as a change at once. Rejected: this record keeps the chat's own reading to one change; the planner states a whole repair in one step (amendment 2). (2) Look for "half" only near the quantity. Rejected: what "near" means differs between sentences, and the reading would still pick one value out of many. (3) A message that states several values with their units (`describesRepair`, three or more, or a material's constants) is answered "One value at a time" with an example, before any reading by an amount. Chosen.

**Decision.** Option 3: `changeOf` in `lib/repair-chat.ts`. Where a model reads, the same message still goes to the planner, which states it in one step.

**Evidence.** `npx tsx --test tests/assistant-questions.test.ts`: 37 pass (2026-12-07). The repair bank's new question, a message of three values with "half" before them, is answered "One value at a time" and never "To what value?". Before the change the same bank failed on it ("says “To what value?”"). "Work in inches: a 1.5 in hole, steps of 0.5 in, …" moves from the list of what the chat reads to "One value at a time". `npm test`: 897 pass, 0 fail. `tests/browser/repair.spec.ts`: 21 passed.

## Amendment 4, 2026-12-08 (where a repair fails first and in which ply, and the plies' largest stress, answered from the runs and marked on the 3D repair; by the founder's word)

**Context.** The founder, 2026-12-08: "in abaqus or ansys or solidworks it is really hard for me to see where the 'ply faiure is at' or what is the tsai wu, where is the max stress ... in our software it is fast, easy and accurate it just tells you what you want", and "yes please start it" on four questions every kind of analysis must answer (ADR-0121 amendment 17). On the example repair carried until it cannot hold the load, "where does the repair fail first and in which ply?" gave the elastic slice's first ply (laminate ply 6 at 460.3 N/mm), though in the run that carried it the bond softens first, at 183.1 N/mm, and the plies first crack between 278.1 and 319.9 N/mm. "Whats the largest stress in the plies" gave the adhesive's shear. No answer of the largest stress, the peel or the first ply marked its place.

**Options.** (1) Keep the elastic slice's first ply as the answer. Rejected: on a repair carried further, it is not what fails first in the analysis the page holds. (2) Read the answer from the runs the page holds, the carried run first (chosen). (3) Name which ply cracks first. Not possible yet: the carried run keeps the load the plies first crack at and the worst crack at the largest load held, not which ply cracked first; the bank keeps that as a gap.

**Decision.** In `lib/repair-chat.ts`: a question of the first ply, where the repair is carried and the run is the repair's as it stands, is answered from that run: what softens or cracks first and at what load, the two loads the plies first crack between (its levels), the worst of each kind of ply damage at the largest load held, and the elastic slice's first ply beside it, which follows no damage. A question of the plies' stress (`plystress`: the largest, highest or peak stress in the plies, a stress in a ply or the laminate) is the solved slice's ply nearest its strength, with the stress its mode reads, its three stresses, its strength ratio and the load it reaches its strength at. A mark may now be a ply at a distance from the middle (`RepairMark`); `plySpot` in `lib/repair-model.ts` finds that ply's rectangle and the 3D repair picks it, the patch shown when the ply is the patch's. The largest shear, the peel, what comes first in the slice and the first ply each mark their place.

**Evidence.** `npx tsx --test tests/repair-chat.test.ts tests/repair-model.test.ts`: 23 and 10 pass. The `core-questions` bank's three repair gaps closed and "which ply cracks first?" added as a gap; `tests/browser/repair.spec.ts`: 23 pass, with the plies' stress marked on laminate ply 6.

## Amendment 5, 2026-12-21 (whether the adhesive stays elastic is judged at the load named; not yet confirmed by the founder)

**Context.** "Is the adhesive elastic at three times the load?" was answered at the load stated, "at 1,200 N/mm" was read as 1 N/mm, and "at 2 kN" lost its unit.

**Options.** (1) Send every question that holds a number to a model. Rejected: the page already holds the answer, and a model may not write a number (ADR-0051). (2) Give the answer at the load solved and say so. Rejected: the question named another load, so its Yes or No is not that answer (criterion 1). (3) Compare the load named with the load solved, and give no Yes or No where the two are not alike (chosen).

**Decision.** The question's load is read by `lib/asked-level.ts` (ADR-0099 amendment 12), as `load` with its unit or as `times` the load stated. "Is it past its elastic limit?" is Yes when it is past it. The page still converts no number: a load in another unit gets the limit and is asked for in the repair's unit.

**Evidence.** `npx tsx --test tests/repair-chat.test.ts`: all pass; one question more in the `repair` bank.

## Amendment 6, 2026-12-22 (a change's number is read whole; not yet confirmed by the founder)

**Context.** The repair's chat read "1,200 N/mm" as 200 N/mm, "1 1/2 in" as 0.5 in and "12,5 mm" as 5 mm: its own pattern took the last piece of the number.

**Decision.** `lib/repair-chat.ts` reads numbers with the one reader the other pages use (`lib/numbers.ts`, ADR-0099 amendment 12), in changes, sweeps and ranges. "Step 2 1/2 in" is step 2 at half an inch; "each step 1 1/2 in" is one length. A stress in N/mm² is a MPa and never the running load.

**Evidence.** `npx tsx --test tests/repair-chat.test.ts`.

## Amendment 7, 2026-12-22 (the plies' stress and the step's shear that were asked; not yet confirmed by the founder)

**Context.** Whatever ply, direction or sign was named, the chat gave the ply nearest its strength; whatever step was named, the shear of the whole bond.

**Decision.** The stress asked is read from the plies the solved slice keeps, in the patch, the cover or the laminate where one is named. The answer says the slice keeps each ply's stresses where it is nearest its strength, so a ply may hold a larger one elsewhere. A step's largest shear is the larger of the hand calculation's two ends of that step.

**Evidence.** `npx tsx --test tests/asked-stress.test.ts tests/repair-chat.test.ts`.

## Amendment 8, 2026-12-22 (one step's own length is not every step's; not yet confirmed by the founder)

**Context.** "Set step 2 to 15 mm" was read as the step length, so every step became 15 mm long, and the preview said only "The step length set to 15 mm". A repair holds each ledge's own length only as a list with all of them (ADR-0131 amendment 3).

**Options.** (1) Write the list from the one length named and the length the others have. Rejected for now: a change of the chat holds one value, and the deepest step of a flush repair holds no ledge of its own, so some lengths named would still have to be asked about. (2) Say that the chat sets one length for all, change nothing, and say where each ledge's own length is typed (chosen).

**Decision.** `namesOneStep` in `lib/repair-chat.ts` reads a step or ledge named by its number or its place ("step 2", "the deepest ledge", "each step except the first"). "Step 2 mm" is a length, and a step's plies or angles are not its length. In a plan, `planner_kinds._one_steps_length` refuses a `set` or a description of one length whose words name one step; a description that lists every ledge's length stands.

**Evidence.** `npx tsx --test tests/repair-chat.test.ts tests/assistant-questions.test.ts`; `cd api && uv run pytest tests/test_planner_kinds.py`. One question more in the `repair` bank.

## Amendment 9, 2026-12-23 (one angle given for every ply; not yet confirmed by the founder)

**Context.** A patch whose plies are listed takes no new step without the angles of its plies, and none is guessed. A sentence that says "all plies at 0 degrees" gives them, but the change was refused for want of four angles where it wrote one, and the first draft's words for the number of steps named no angles at all.

**Options.** (1) The engine takes one angle for every new ply. Rejected: "add a step with a ply at 45°" on steps of two plies would lay two of them, and the engine cannot see the sentence. (2) The model writes the angle once for each ply. Rejected: it would have to work out how many. (3) The model copies the one angle, and code that reads the sentence repeats it for every new ply only where the sentence says every ply has it (chosen).

**Decision.** `api/src/anisotropy_api/new_plies.py`: "all", "every", "each" or "both" before the one angle, with no other number between and no second angle after. The plies are counted on the repair as the changes before it leave it, in the repair planner and in the first draft (ADR-0163), and the change carries every angle, so its line shows them and the page and the engine take it as before. The words the model is shown for `angles` say so, in both.

**Evidence.** `api/tests/test_new_plies.py`; one question more in the `draft` bank. Asked of the real model on 2026-12-23, the draft laid the four new plies at the one angle. It also gave the plies in each step as the template has them, as a change; such a count is now said and changes nothing, as a size is (`draft.as_it_is`).

## Amendment 10, 2026-12-23 (a repair is stated and answered in its conversation; not yet confirmed by the founder)

**Context.** The repair's page opened on an example, and its planner needed a whole repair to start from. An engineer who stated a repair of their own and left a value out got a number worked with ours. The founder approved hand calculations answered in the conversation (2026-12-23); [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md) amendment 31 did it for a bonded joint.

**Options.**
- *The panel's size.* (1) Ask for it with the rest. Rejected: the hand calculation is the same without it, so the engineer is asked for a value that changes nothing. (2) Take a usual size. Rejected: a value never stated. (3) Leave it out, and ask for it where a finite element model or the 3D view needs it (chosen).
- *A change of one value read by the page's patterns.* (1) Preview and Apply, as beside the model. Rejected in the conversation: a hand calculation undoes nothing. (2) Send it to the planner like the rest. Rejected: a paid call for a sentence the page reads whole. (3) The engine's preview, made the repair's at once, with an undo (chosen).
- *Which values are still the example's.* (1) Every value that equals the example's (ADR-0135 amendment 2). Rejected: a repair of the engineer's own on the same laminate was told it was ours. (2) Only once an example was put in, which the conversation keeps (chosen, for the joint too).

**Decision.**
- **An empty repair.** A new conversation holds none. `repair_missing` (`engine/src/anisotropy_engine/repair/changes.py`) names every value a stated repair lacks, and the planner's code asks for them in one question; no plan is kept until they are there. The panel's length and width may be left out of a repair, and what needs them says so: the solve of the slice, the runs of the bond and the plies, the shape and the 3D view. The CAD page still starts from its template's sizes.
- **Asking is the approval, in the conversation only.** A sentence that states or changes the repair is planned and worked at once, without the list of stages. A change the page reads itself is previewed by the engine and taken at once. A sweep, a suggestion and a search still wait for Apply, since each offers a choice.
- **The answer.** `RepairAnswerCard`: the answer first, then the repair cut through its middle and the shear along the bond, then the values, the steps and the assumptions, folded. It is drawn from the engine's report and keeps the repair, the report and the engine's version, as a joint's does. With no load stated the answer is the load at which the adhesive yields (`lap.elastic_limit_load`, new in the report).
- **A change** with nothing asked is answered for the question before it, and says what the value was, or that it is the same.
- **"Check with a finite element model"** solves the slice at once where nothing is missing. Else it asks for what the engine lists as needed, with no call to a model, and draws the hand curve and the solved ones together.
- **With no repair stated** a question of the result is told so on the page, with what to state and no call to a model.

**Not in it.** A comparison of several values of one input in one answer. The runs of the bond and of the plies are said as before, not on a card of their own.

**Evidence.** `engine/tests/test_repair_missing.py`; `api/tests/test_repair_first.py` (a value left out gives a question and no number; the report equals the engine's for the same repair, in mm and in inches); `tests/repair-card.test.ts`; `tests/browser/repair-answer.spec.ts` (each number on the card equals the solver's). Ten questions in the `repair` bank on a page with no repair stated. A real-model check of the seven it plans is owed.

## Amendment 11, 2026-12-23 (a sweep takes the values an engineer lists, and is answered in the conversation; not yet confirmed by the founder)

**Context.** A sweep took a range only. "Compare step lengths of 8, 10 and 15 mm" was read as a sweep with a load of 8, and answered for that load. "How long should each step be?" went to the reference pages, with no number of the engineer's repair. [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md) amendment 32 answers both for a bonded joint.

**Options.**
- *A comparison of its own, as for the joint, or the sweep.* (1) A second engine function. Rejected: the sweep already works the repair at every value, finds where it stops mattering and picks to a load. (2) The sweep, given the values (chosen).
- *A repair with no load.* (1) Refuse the sweep, as before. Rejected: the elastic limit load does not depend on the load, and a repair stated in the conversation may have none. (2) Sweep it for that load alone (chosen).

**Decision.**
- `RepairSweep.values`: up to 12 values in one unit, in place of a range, each a row beside the repair as it stands. The number of steps takes none, since its values are the ways the plies divide. The planner's `sweep` step takes them too, each checked against the sentence.
- The page's patterns read two or more lengths joined by commas, "and", "or" or "vs" as the values, never as a load, and read "how long should", "would a thicker one help" and the like as a sweep of that quantity. Two units in one list are asked about.
- With no load stated, a sweep gives the elastic limit loads and no stress. It is refused only when neither a load nor the adhesive's shear strength is there.
- In the conversation a sweep is drawn on the joint's `CompareCard`, from `lib/repair-compare.ts`: the graph of the elastic limit load, the rows the answer turns on, and all of them folded. A pick still waits for Apply. Beside the model it looks as before.
- When the page chose the range or the quantity, the answer says so.

**Not in it.** The assistant's own `sweep_repair` tool still takes a range only.

**Evidence.** `engine/tests/test_repair_changes.py` (each listed value equals the repair worked on its own, in mm and in inches; with no load, the same limit loads); `api/tests/test_planner_kinds.py`; `api/tests/test_repair_first.py`; `tests/repair-chat.test.ts`; `tests/repair-compare.test.ts`; `tests/browser/repair-answer.spec.ts`. Four questions in the `repair` bank, none of which asks a model.

## Amendment 12, 2026-12-27 (a change of units converts every number a repair holds; not yet confirmed by the founder)

**Context.** A description that names a unit system converts what the repair already holds (amendment 2). The conversion went by a list of keys, and three groups added to the repair file since were not in it: the law between the patch's plies (ADR-0200), the resin cast into the deepest step (ADR-0199) and a ply's yield and softening in shear (ADR-0203). They kept their old figures, so 3,800 psi between the plies was read as 3,800 MPa, 145 times the strength stated. A second list, of what belongs to a ply, lacked the same shear values, so a ply put in place of another kept the old one's.

**Options.** (1) Add the missing keys to the two lists. Rejected alone: the next key added to the reader would be lost the same way. (2) Convert from the reader's own values in SI. Rejected: the file would be written anew and lose which values are stated and which come from a library. (3) Add the keys, and refuse a number whose kind is not known. Chosen.

**Decision.** `in_units` in `engine/src/anisotropy_engine/repair/changes.py` walks the numbers the repair holds, not the list. Each is converted by its kind, is named as having no unit (a ratio, a count, an angle), or stops the change with its name in the message. A stiffness between plies is a stress per length. A new ply takes no shear value of the one it replaces.

**Evidence.** `engine/tests/test_repair_changes.py`: a made-up repair that states every key the reader takes is read in four unit systems and gives the same SI values each time; the test fails when the reader takes a key that the made-up repair lacks.

## Amendment 13, 2026-12-27 (a question of another repair than the one worked is not answered from it, and every answer says which repair it is for; asked for by the founder's rule that a serious fault is fixed before anything else)

**Context.** With a repair worked with a bondline modulus of 1 GPa, "what is the elastic limit if the adhesive's shear modulus is 3 GPa?" was answered 237.1 N/mm, where the engine gives 136.9 N/mm for that repair, with no word that the number was another repair's. The same held for a step length, a number of steps, a bondline, a layup, a material, a hole and a temperature: 17 of 20 wordings.

**Options.** (1) Send such a question to the planner as a change. Left for later: it changes what the model does, and the fault is live. (2) Say only which repair an answer is for. Rejected alone: the number still leads. (3) Chosen: both the shared reader `lib/named-case.ts`, given this repair's values, and the shared line `lib/solved-for.ts` under every answer.

**Decision.**
- `lib/repair-other-case.ts` gives the reader the repair's own values. A number the question states is a value of this repair stated back (within half a percent, any unit), a phrase that names no case ("step 3", "the 45 plies"), or another case. So is a change said in words ("without the cover ply", "a stiffer adhesive", "hot and wet", a push of a pulled repair) and an "if" that is not this repair.
- `repairAnswer` then says which repair the result is for and gives no number of it. The cards of the conversation, a change to try, a search and a sweep are held to the same; a sweep's own values are what it tries. A question of why keeps our pages' answer, without this repair's numbers beside it.
- Where the answer is a load itself or is given at the load named (the elastic limit, "does it stay elastic at 400 N/mm?", the load the bond or the repair carries), a load in the question is no other case. A stress asked at another load is one: it is not scaled.
- A fragment ("and at 400 N/mm?") asks of the case the message before it named. A plan's question is read on the repair its steps left, and a whole statement of a repair in a plan is that repair. Where a step of the plan changed the repair, a change said in words ("if the load is doubled") was read by the plan and is no other case; a value the reader places, and the repair does not have, still is. A repair stated and asked about in one sentence keeps its answer where every value the reader can place is the repair's own.
- A question already answered, and answered anew after the repair is changed, is of the repair as it now is: a value in it that no longer fits is the one just changed.
- A count and a size said together ("3 steps of 20 mm", "3 steps of 1 ply and 20 mm", "3 steps, 20 mm a step") are read one by one, and "glue" and "film" name the bondline.
- Every answer read from the repair carries "Solved for: ...", made by code from the repair's own values, whoever chose or worded the answer: beside the model, on a card and in a plan. The wing's answers carry theirs too.
- "Solved for" and the check of the question both read the repair the result was worked from, kept beside the result. Where the steps state another since, refused or still being worked, the answer says so and reads no run beside it. The wing does the same.
- Under a run asked for in the chat (the slice, the bond, the plies) the line is made from the repair kept with that run, in the place its numbers are read: a slice follows the load by itself, and its line goes with it.
- What is joined to a load in one condition ("if the load is 200 N/mm and there is no cover ply") is read as its own condition. A stress that a property of a material is or moves to is that property's, whatever verb stands between, and never a limit.
- A part or a property said to change with no value ("with the overlap reduced"), a part left out in a clause of its own (", no cover ply") and what is joined to a load by "or" are another case.
- A load the answer is given at is one thing with the whole phrase that names it ("with a load of", "if I pull it to", "once the load doubles"): the shared reader of loads takes the load out, and the words beside it that only name or raise a load go with it. What else stands there is still read. A multiple that reader leaves is not answered at the load stated.
- In a question of a stress, a stress is what the answer is held against ("under 30 MPa", "close to 30 MPa"). It is a value of the repair only where it is named as a property ("a 2 GPa adhesive", "a strength of 45 MPa"), beside "with" or "at", or in a condition.
- A value or a part of this repair said back after "with a" is no change, nor is what asks for the form of the answer ("with a plot").
- A question of whether the repair is strong enough, or of what gives first, may name how a part of it gives ("if its plies split") or that the load grows until it does: that is no other repair.
- Our reference pages alone, with nothing of this repair beside them, are given whatever the question names. A search or a change to try that is given a goal says that it takes none.
- In the shared reader, a bare number followed by the unit of something else ("the hole at 100 N/mm") is not that size, and a bare number is read in the page's own unit whatever its capitals.

**Limits.** It errs towards saying "another case": a number the page cannot place is not answered over. A case named by a word the rule does not know, with no number, no "if" and no change beside it, can still be answered from the repair shown, but the line under it says which repair that is: a load off centre, a pull in two directions, voids, a patch turned. After a step of a plan that changed the repair, a change in words the plan left out is not told apart. A multiple of the load in words the shared reader does not read ("1.5 times higher") is refused.

**Evidence.** Tests in `tests/repair-chat.test.ts` (50 wordings of another repair, 10 that state this one's values back, a fragment, a plan's questions, a repair stated and asked in one sentence, and a question answered again after a change), `tests/browser/repair.spec.ts`, four questions in the `repair` bank. One bank question changed its answer: two adhesives named in one message, with no planner, was answered from the present adhesive.

## Amendment 14, 2026-12-27 (a repair's loads are worked with the factor of safety stated, and every load says which factor it counts; not yet confirmed by the founder)

**Context.** Asked for the largest load with a factor of safety of 2, the repair's page gave the load itself, 1,164 N/mm in the example, and nothing said that the factor was left out. A sweep dropped the factor from its pick the same way, and "at what load does the adhesive yield with a factor of safety of 2" set the repair's load to 2. Such a load reads as twice what is allowed.

**Options.** (1) Refuse a question that states a factor. Rejected: the load without it is still of use, and a wording the page does not read would be answered as before. (2) Say with every load that no factor is applied, and name one that is read. Kept, as what stands wherever a factor is not counted. (3) Divide in the page. Rejected: every number is the engine's (ADR-0001). (4) Work the load with the factor in the engine. Chosen.

**Decision.**
- *The engine.* `safety_factor.py`: the load a factor allows is the load reached over the factor, and a load stated keeps the factor where the load reached is at least the factor times it. A factor below 1 or above 20 is refused. No strength, stress or stiffness is computed differently, and nothing is solved again. `POST /v1/repairs/safety` gives it for the loads the page holds, each by its name.
- *Answers.* A question for one load (the largest load, the adhesive's elastic limit, the first limit, the bond, a ply) leads with the load allowed, "582 N/mm allowed with a factor of safety of 2", then the load without it. An answer that gives several loads lists what the factor allows of each. A run's card does the same under its heading. Where a load was stated, the line says whether the factor is kept there. Of a repair with a low and a high, the low load is the one divided.
- *A question judged at a load named with a factor* is judged at their product, as before, and says so: it is never divided as well.
- *Sweeps.* A sweep to a load with a factor holds its pick, and the slice that checks the pick, to the load named times the factor. In a planned sweep the factor is read from the sentence in code (`safety_words.py`), never by the model. The page and the API read the same list of phrases (`tests/fixtures/repair/factor-phrases.json`).
- *Which factor.* The question's own, else the last one stated in the talk. A question answered again after a later message stated another factor, or none, goes by the later one. Every other factor stated is named as not in the load. One stated twice is counted once, and the line says so.
- *A factor or a margin not surely read* (a range, two factors in one sentence, a second number after a semicolon, a percentage, "a design factor", a knock-down) is asked about: "Which factor of safety?", with no load, no Yes and no No. A sweep waits for it the same way. The question before is then answered with the reply: "2" gives the factor, and a bare number after a factor already counted ("make it 4") is asked about, where "yes" counts it, "no" keeps the one before and "no, 2.5" gives another. A sentence that settles it, "Count a factor of safety of 2 and no other.", ends the question.
- *A number beside a factor that nothing read* is asked about as a factor not surely read is, and the question quotes it: "Use a factor of safety of 2. For the bond 3." and "2 in heat, 3 cold". Every number of the message is looked at, whoever wrote it and however small, and one that a size, a load, a ply, a date or another reader took is left out. One rule holds this on the page (`lib/numbers-left.ts`) and in the API (`numbers_left.py`). It is strict: it would rather ask once too often than count one factor of two.
- *A number that a carried-out change took* no longer makes the page ask: once "make the step 12 mm and the bond line 0.2" is applied, a factor stated later is counted. A number that stands twice in its message is never taken as used.
- *A question beside such a number* is asked about whole. A change held in the same message is not made, and the page says so: "Not made yet: “…”. Send it as its own message."
- *No load is judged while a factor is not read*, in any question, the peel's and the plies' too.
- *A second factor or a reduction said with no figure* ("a second one covers the bond", "the usual knock-down applies", "a third off for wear") is asked about as a number is, wherever it stands: before the factor, after it, behind a full stop or a new line, or in the next message. The names of a factor are read closely, so "no other factor", "keep that factor for all answers" and "what is the factor of safety?" ask nothing. "What about the fitting factor?" brings one up, and is asked about.
- *What no reader knows is quoted.* No list of words ends the ways to say a reduction ("fatigue takes its share too"). So every statement from the message that states the factor on, or before it in the same message, that is no question, no size or load of the repair and nothing the page is asked to do, is quoted under the answer: "Not read as a factor: “…”.", the newest three. A statement that has nothing to do with a load is quoted too, which costs a line and no answer. Rejected: asking about every such statement, which would refuse every plain remark beside a factor.
- *The line* that names the factor counted ends "Only this one factor is counted. Check your message for any other factor, margin or reduction: it is not in these loads." It never says that there is no other, which it cannot know.
- *A message that says only the factor* ("With a factor of safety of 2?" after "Is it still elastic at 120 N/mm?") asks the question before it again, at the load that question named, 240 N/mm. A load stated in between ends that; a change of anything else does not.
- *What makes a number a load.* A load's unit, or the word load beside it, and never in a sentence that speaks of a factor unless a unit says so. Any other bare number is asked about or named as not read as a load. One exception: "is it still elastic at 200?", and a sweep to a bare number, are taken at that number in the repair's own unit, which the answer names, as long as no factor has been spoken of and the number is above 20. At 20 or less it may be a factor, and it is not taken.
- *Units.* A load per width written with other units is converted ("2 kN/cm" is 200 N/mm); a whole force, a pressure or a number with no such unit ("2 kN", "2 kN/m2", "2k") is asked about, and no unit is dropped.
- *A planned load* is held to the same rule in code (`_factor_as_load` in `planner_kinds.py`): a plan that gives a factor's figure as the repair's load, or as a sweep's, is sent back.
- *The factor is no change and no request.* A change is read from the message without the factor's words, and a sentence that only states the factor ("Use a factor of safety of 2.") is left out whole, so the question beside it is answered.
- `NO_FACTOR`, "No factor of safety is applied.", stands with every other load, so a wording not read is still seen.

**Not in it.**
- A change to try, a search and a preview are judged without the factor, and say so. A sweep typed after a factor in an earlier message says that the factor is not counted.
- The tools for outside programs give no line on a factor. So a plan with no sweep that lists the factor's words as not read is sent back, as before, rather than run in silence.
- A message that writes both the load and the load with the factor in it is multiplied again. That is on the safe side, and the answer says at which load it judges.
- If the engine cannot be reached, the answer keeps the line that the factor is not counted.

**Limits.** Each was tried on the example repair.
- *A multiple of the load beside a factor.* "At 100 N/mm times 3 with a factor of safety of 2" asks which factor counts, though both are plain; "at 3 times 100 N/mm with a factor of safety of 2" is judged at 600 N/mm. "What fails first at twice 300 N/mm with a factor of safety of 2?" asks too.
- *Reserve, RF and MS.* "A reserve of 1.5", "an RF of 1.5" and "an MS of 0.5" are not read as factors. Most such questions get the load without them, and the answer says "No factor of safety is applied." **Open.**
- "1.5 for A and B each" counts 1.5 once. "The load already includes 1.5" beside a factor of 1.5 counts it, and the line says which load it is over.
- A percentage of the load beside a factor ("Use a safety factor of 2. Is it still elastic if the load is up by 30 %?") asks which factor counts.
- A share of something the reader does not know ("Half of the panel is painted.") and "the factor of safety is the one we always use" ask too: the second may be another figure.
- A change previewed beside a factor shows the load as it is set, with no line about the factor; the answers after it count the factor.
- "Set the load for a factor of safety of 2" asks "To what value?" and sets nothing.
- Asked though one factor is plain: "not of 2 but 3", "3 not 2", "2 instead of 3", "FS 2 100 N/mm", and "which is better, 8, 10 or 15 mm steps with a factor of safety of 2?".
- No load, though one is asked for: "at what load does the adhesive yield" with two factors by part starts following the bond; "is it strong enough with minimum factor of safety of 3" asks "Smallest for what load?"; "up from 2 to 3" is taken for a sweep of the load and refused.
- Where a hole's repair is told "Undamaged it carries 34,750 lb", the page asks "To what value?" about the hole; it used to sweep to 34,750 in the repair's own unit, a whole force taken for a load per width.
- The labels on the drawings and the first ply's tooltip show a load with no line about the factor. A factor said on another page of the same conversation counts.
- In a plan only the load is held to the rule: a factor's figure given as a step's length or a bond line is not caught, and a factor said in an earlier message is not known there.

**Evidence.** `engine/tests/test_safety_factor.py`, `engine/tests/test_repair_changes.py`, `api/tests/test_safety_words.py`, `tests/numbers-left.test.ts`, `api/tests/test_repairs_api.py`, `api/tests/test_planner_kinds.py`, `tests/repair-safety.test.ts`, the question bank `tests/assistant-questions/repair.json` with the engine's own answers in `tests/fixtures/repair/example-safety.json`, and the browser specs of the repair, its answers and the plans.

## Amendment 15, 2026-12-27 (a question at a load is answered at that load, or the answer says it is not; not yet confirmed by the founder)

**Context.** Asked "does the bond let go at twice the load?", the page gave the load at which it lets go and left the engineer to compare, and "what is the largest shear at twice the load?" gave the shear at the load stated with nothing to say so. A load said earlier in the talk ("it must take 300 N/mm") was not carried to the questions after it.

**Options.** (1) Multiply the values shown by the multiple named. Rejected: every number is the engine's or the solver's (ADR-0001), and past the first limit nothing grows in step with the load. (2) Set the load and solve again on every such question. Rejected: a question would change the repair. (3) Compare the load asked for with the limits and the runs the page already holds, and say of every other value which load it is of. Chosen.

**Decision** (`lib/repair-level.ts`).
- *The load asked for* is a load in the repair's unit, a multiple of the load stated, or both, read from the question, else from the engineer's earlier messages, whose words are told back ("You said before: …"). With a factor of safety counted it is their product. The page works out this load and no other number.
- *A yes or no question* (the bond, a ply, the matrix, the fibres, the load carried, the elastic limit, the peel) is answered at that load from the run that knows: the heading carries the load, and the load at which it happens stands under it. Between two loads of a run it is "not settled"; past its end it is "not known". No bond and no ply is said to hold at a load the repair is not shown to carry. Of a repair with a low and a high, the low load decides what it carries.
- *A value at the load stated* (a stress, the patch's load, the whole analysis) asked for at another load in the question itself is another case, and gets no number (amendment 13): "This result is for a load of 100 N/mm. Nothing here is worked for a load of 200 N/mm". Where the load was said earlier in the talk, or is a push of a repair that is pulled, the value keeps its number, and the heading or the first line says "Worked at 100 N/mm, not at 200 N/mm", with a tap that sets the load.
- *Another case beside the load.* The load a question is answered at, its multiple, its sense, a change of it and the words quoted as not read are the load reader's, and name no other repair. The rest of the question is held to the repair worked (amendment 13), before any answer: "does it hold 600 N/mm with 8 steps?" is refused. Which factor of safety is meant is asked first, since no load is said there.
- *A solve, a sweep to no load of its own, a change to try and a search* work at the load stated, and say so where another is asked for or was said before.
- *One load at a time.* Two loads or two multiples in one question are named back and asked about, and neither is judged. A multiple not read as one number ("twice or more the load") is asked for. A range of multiples ("1.2 to 3 times the load") is judged at its larger end, and a load changed from one multiple to another at the second, as on every page (ADR-0099 amendment 20); the answer says which.
- *A multiple and a number beside the load.* A multiple is read before or behind the load, in figures or in words, and in the sentence after it ("The load must be 200 N/mm. Times 2, I mean."): the question is judged at the product (`lib/load-multiple.ts`). A number beside the load that is no plain multiple ("100 N/mm plus 200", "a third of 300 N/mm") is named as not used, with no Yes and no No. This is the rule of amendment 14 (`lib/numbers-left.ts`) in a kinder setting: a load's sentence may name a ply, a size or a stress, which are left alone.
- *A number multiplied behind the load* ("100 N/mm times 3", "2 N/mm times 10") is asked about in every question, as amendment 16 asks of it, since it may be a pressure times a width.
- *An amount the load rises or falls by* ("if the load rises by 200 N/mm", "with another 50 N/mm") is added to the load stated or taken from it, and the answer says so: "300 N/mm is the 100 N/mm stated and 200 N/mm more." It was judged at the amount alone. "Take 40 N/mm off the load" and every other wording of a change (off, less, below, down by, more, on top, plus, an increase of) is the same amount, read by one rule for every page (`lib/load-change.ts`): 280 N/mm less 40 is judged at 240. An amount measured from anything but the load held ("40 N/mm below the elastic limit") is asked about, with no Yes and no No. As a change of the repair, or as the load of a sweep, the page asks for the value and sets none.
- *What stands before an amount says what it is.* After "at", "to", "under" or "a load of" it is the load itself, and only "more", "less" or a place measured from the load held ("40 N/mm below the load") behind it makes it a change. "Down", "lower", "from", "off" or "taken" behind a load belong to what follows, unless the load held is named or the clause ends there: 240 N/mm "down the span", "from cabin pressure" and "lower skin load" are judged at 240. Reading any of these words as a change was tried and dropped: with 280 N/mm stated it judged 240 at 40 and said Yes. Words that describe the load may stand between ("at the new lower 240 N/mm"), and a noun behind it may be its name ("240 N/mm drop-test load"). A changed load is worked only from a closed list of whole forms ("by 40", "40 off the load", "40 less than now", "a drop of 40"). Any other wording that reads as a change, such as a dash that may be a minus or a pause ("limit load – 240 N/mm") or a verb and an amount with no "by", where a comma may be missing ("when the pressure drops 240 N/mm remains"), is asked about, with no Yes and no No.
- *A Yes or a No is of the thing asked, read from a closed list of plain forms* (`lib/asked-of.ts`). "Is the adhesive permanently deformed at 240 N/mm before the repair breaks?" was held against the bond letting go, and a No of that is a false answer. The page starts from no Yes and no No, and gives one only where the question's own words are a form it knows, that form is the thing judged, no word turns it round ("avoid", "free of", "cease"), and no second thing or condition is joined to it. Every other question is told the facts without the word. Where it names the elastic limit beside something else, both are said: "The elastic limit is reached and the bond has not let go at 240 N/mm". A list of the words that mislead was tried first and always lacked one.
- *What was not worked is named, and what was worked is said.* "Does the repair carry 240 N/mm in bending?" was told Yes from a run of a pull. Another way of loading, or any words behind the load that are not in a closed list of loads, places and times, are now quoted first as not judged, with no Yes and no No. Every answer judged at a load asked for says it is worked for one steady pull along the strip, with the material values given and no fasteners. A load that comes from bending or pressure ("240 N/mm from wing bending") is still the pull stated.
- *A load that may be too high gives no Yes.* A run stored before the whole slice was carried may read up to about 16 % high where its fibres break (ADR-0141 amendment 16), and "Does the repair carry 1,100 N/mm?" was told Yes from its 1,164 N/mm, with the warning only further down. Where the load to go by carries that warning, of its own break, of a run of its range or of a stored finer mesh (`loadWarned` in `lib/repair.ts`), a load under it is "not shown to carry", in place of a Yes that the repair carries it or a No that it breaks. The warning is the first line, and is said once. No factor is called kept of that load, on the page, on a card or under a run. "Does not carry" stays, which a lower load leaves true. The bond and the plies are told at the load with no Yes that they hold.
- *The mesh that holds the least decides.* With a finer mesh that holds 1,100 N/mm beside the first one's 1,159, "Does the repair carry 1,120 N/mm?" was told Yes, and the finer load stood some lines below. A load is now carried only where every finished mesh of the page holds it, the finer one and those of a study (`lowerMesh` in `lib/repair.ts`); above the least of them it is "not shown to carry", with that mesh's load as the reason. A factor of safety is counted on that load. A range is carried on the first mesh alone, so its low is taken to hold as much less as the stated values do on the finer mesh. A finer mesh that holds more, or that was stopped with nothing found against the load, changes nothing. Fibres or plies whole on one mesh and broken on a finer one at a load are "not settled" there.
- *Words that put something to the load.* Another load, cause or part beside it ("200 N/mm from heat as well", "plus the gust", "with 40 N/mm carried by the stringer", "40 N/mm not there") is quoted and asked about, with no Yes and no No, and what is quoted hides no other repair the question names. Any other word leaves the question judged at that load, which the first line names, so a misreading shows. Asking about every unknown word was tried and dropped: it asked back half of a hundred ordinary questions ("at 200 N/mm along the span").
- *A load in words that is not read* ("three hundred N/mm", "a quarter kN/mm") is asked about, never answered at the load stated in its place.
- *A push.* A load set "in compression" previews a push, and "set the load to −150 N/mm" is read with its sign; said both ways ("−150 N/mm in tension"), it is asked about. A load below zero, or called a push, is judged only by a slice solved under a push, and a pull only by a pull's; the runs to failure follow a pull alone. An answer at a push says that buckling was not checked.
- *A load set later.* A multiple said before the load was set is told back and not multiplied into the new load, which may hold it already. A requirement in figures stays.
- *A question for a verdict* ("is the bond ok at 300 N/mm?") is told what has not happened and gets no Yes.

**Not in it.**
- A preview of a change shows the load stated in its table, and says nothing of a load named earlier.
- "What fails first at −300 N/mm?" on a pulled repair keeps the pull's first limit in its heading; the line under it says that −300 N/mm is a push and the loads are a pull's.
- A load set in the chat and then undone stays in the talk, so a question after it may be judged at it; the answer names that load and the message it is from.
- "Use a factor of safety of 2. Half as much again on the bond." is read as a multiple of the load: a later question is judged at 300 N/mm where 100 N/mm is stated, on the safe side, and says at which load.
- A sweep to a load "in compression" holds its pick to the load's size and does not say that the load is a push. **Open.**
- A stress beside the load ("with 30 MPa at 200 N/mm") is asked about as a second load.

**Evidence.** `tests/repair-level.test.ts`, `tests/numbers-left.test.ts`, the question bank `tests/assistant-questions/repair.json`, and `tests/browser/repair.spec.ts`. The pushed example is worked by the API (`tests/fixtures/repair/example-pushed-answer.json`, `example-pushed-solve.json`).

## Amendment 16, 2026-12-27 (a load keeps the unit it is written in; not yet confirmed by the founder)

**Context.** The page's patterns and the check of a plan each took a load's number and lost a unit they had no name for. "Is it still elastic at 3 kN/cm?" was answered Yes at 3 N/mm, where the load is 300 N/mm and the example's elastic limit is 237.1 N/mm. "Set the load to 2 kN" was previewed, or planned, as 2 N/mm.

**Options.** (1) Refuse every unit the engine has no name for. Rejected: "2 kN/cm" is a whole and clear load. (2) Send the message to a model. Rejected: the page can read it, and a model may not write a number (ADR-0051). (3) Convert what is a load per width by the units' definitions, and ask about everything else. Chosen.

**Decision.**
- *A load per width in any unit* (kN/cm, kN per metre, lb/ft, "2 (kN/cm)", "the load in kN/cm to 2") is taken as written, in the engine's unit where the engine has no name for the one written: `loadsSpelled` in `lib/repair-load.ts`. This holds for a change, a question and a sweep's load.
- *Any other unit* (kN, lb, kg, kN/m2, MPa) is no load of a repair. No load is taken, nothing is judged at it, and the page asks for the load with its unit.
- *A word nobody listed is asked about.* A load's number is bare only where the end, a stop or a joining word follows it. Anything else ("15 t", "800 #/in", "2 thousand lb/in") is asked about. A list of the units that are not loads was tried first and always lacked one. The cost is a question now and then for a load that was clear, such as "150 total".
- *A share of the load is not the load.* "50 N/mm per ply" and "for each ply" are asked about, in a question too; What a study runs over ("each step length", "every time") and a source ("per the drawing") are not shares; a word on neither list is asked about. A round bracket is read by the same rule, and a line break or a tab ends the number. The next item of a statement, a word with a value of its own behind it ("Load 150, t = 0.2 mm", "150 N/mm, a patch of 8 plies"), is never the load's unit or share.
- *A unit in words of its own is asked about and sets nothing.* "Load 150, units: kN" and "Load 150, units: kN/cm" get one question: is the load 150 in that unit, or 150 N/mm? No load is set or converted by such a unit, for it may be another quantity's: two drafts that worked out whose unit it was each gave some message a wrong load. N and N/mm, a system of units ("units: N, MPa, mm") and a unit named with another quantity ("peel strength 4, unit: N/cm") leave the load as it was read. A share behind a comma, "150 N/mm, each ply", is asked about as "150 N/mm per ply" is.
- *A question's load is compared in the repair's own unit.* "Is it still elastic at 230 kN/m?" gets a Yes or a No, and the heading names the load in N/mm. This replaces the sentence of amendment 5 that the page converts no number.
- *A plan's load is held to the sentence* by `load_read` in `api/src/anisotropy_api/repair_load.py`, for a load set, described or swept at. The same unit in other words stands ("kN/m" for "kN per metre"). A unit dropped, changed or cut short is refused, and asked about if the second try has it too. A whole force or weight is asked about at once, unless the sentence also writes a load per width. A number written with a unit that is no load is not excused by the same number standing bare as a factor, a ratio or an exponent.
- A bare number and a factor of safety are read as before.

**Not in it.** "Load = 2 kN over 25 mm" takes no load, but is answered as a message the page cannot read, not with the question about its unit. Factors of safety said as a load are a change of their own, and so are a load in compression, a load below zero in a question, a number in words and "from 100 N/mm to ..." in a change.

**Evidence.** `tests/repair-load.test.ts`; `api/tests/test_repair_load.py`; `tests/browser/repair.spec.ts` (3 kN/cm is No at 300 N/mm, 2 kN/cm is previewed as 200 N/mm, 2 kN is asked about and nothing is sent).

## Amendment 17, 2026-12-27 (what is said of the load over several messages is worked in order; not yet confirmed by the founder)

**Context.** Amendment 15 reads one change of the load from an earlier message. Of two it used the last alone. With 100 N/mm stated, "the load is 200 N/mm", then "add 50 N/mm", then "is it still elastic?" was answered Yes at 150 N/mm. The load the person means is 250 N/mm, over the 237.1 N/mm the adhesive stays elastic to. "Raise the load by 80 N/mm", then "add another 80 N/mm", was answered at 180 N/mm and not at 260. "200 N/mm", then "is it still elastic at twice the load?", was answered at 200 N/mm and did not say which load was doubled.

**Options.** (1) Ask whenever more than one thing was said of the load. Rejected: "200 N/mm", then "add 50 N/mm", has one meaning. (2) Always add up. Rejected: "raise it by 50", then "raise it by 80", may be two tries from the same load, and a Yes at a guess is the fault being mended. (3) Follow the talk in the order said and ask where a step can count from two loads. Chosen. (4) Give the talk to a model. Rejected: a model may not write a number (ADR-0051).

**Decision.** (`talked` in `lib/repair-level.ts`, with the words in `lib/load-steps.ts`.)
- *The load the talk has come to.* It starts at the load solved. A load in figures takes its place, a change by an amount or a percent is put on it, and a multiple multiplies it. The first line says how it was made up: "You said before: “the load is 200 N/mm”, then “add 50 N/mm”. 250 N/mm is the 200 N/mm you said and 50 N/mm more."
- *A step goes on from the last one* where it says so ("another", "then", "double that"), where it is the first change of a load just stated, or where it plainly adds to a change. A step that is only supposed, said twice, put right ("sorry, by 30"), said of a requirement, or a multiple behind a change, may count from another load. The page then names both loads and asks, with no Yes and no No.
- *A question's own change or multiple* is of the load the talk has come to or of the load stated. Where the two differ the page asks: "2 times which load: the 100 N/mm stated, which makes 200 N/mm, or 200 N/mm, which makes 400 N/mm?"
- *An amount behind a load takes its place only in a closed list of whole forms* ("the load is N", "raise it to N", "it must take N"). "There is also a gust of 50 N/mm" and "it was 300 N/mm before" are asked about.
- *Nothing said right behind a load is left out in silence.* A sentence with a number, a word of number or the word load in it that is not read is asked about. Any other is named with the answer: "Not counted in the load: “allow for the wind”." A plain "ok, thanks", a question, and a sentence of another thing of the repair are left alone. A list of the words that matter was tried first, and three fresh sets of talks in a row each held one it lacked.
- *A load changed on the page starts the talk again*, whoever changed it: an applied change, a plan, the form, its slider or an undo. The message sent last keeps the load of the repair (`loadKept`), so a change made with the chat hidden is known. The message then carries a mark (`LOAD_CHANGED`), and nothing said up to there is put on the new load. A card tapped late holds what was said up to the card, whatever unit its number was typed in; where a later card offered another load and was passed over, that load is no longer meant.
- *Taken back* only by a whole sentence that says so: "forget that", "back to the stated load". The answer names it. "Keep the steps as before" and "drop the last step" take nothing back. "Never mind", "drop it" and "back to the first one" may be of the load or not, and are asked about. Behind two things said, the page asks which one is meant.
- *Of what a multiple is.* "The overlap is 12.5 mm", then "halve it", may be of either, and is asked about. "That is 100 N/mm less than before" compares the load just said: it is no step where it tells the same load again, and is asked about where it does not. "It dropped by 100 N/mm", which gives the load just said when counted from the one stated, is asked about too.
- *Asked for and not carried out.* "Can you set the load to 300 N/mm?", "raise it to 300" and "+50 N/mm" are asked about, and so is a change said behind a question that named another load.
- *Directions.* "In the width direction", "at right angles" and the like are another way of loading, with no Yes and no No (amendment 15). "Width", "each", "fuel", "air", "hydraulic" and "service" are no longer words of a load's name. "Per unit width" stays one.

**Not in it.**
- A talk saved before this amendment, or kept only in its words, holds no mark of a load changed in the form, so a change said and then made there may count again; the first line shows it.
- A load offered and dismissed on its card still counts as said, as before. A change said between two cards goes with the later one where the first is tapped.
- "Double it" behind a sentence that is not of the load is often asked back, on the safe side.
- A plain question behind "what happens at 300 N/mm?" is judged at the load stated or said, which the answer names.
- Of a multiple and a later load in figures the larger is judged, as in amendment 15, on the safe side.
- "Take off 60 N/mm" and "take away 80 N/mm" with no "the load" behind them are asked about, as amendment 15 asks.
- "Undo that" is asked about.
- The pages of the coupon, the plate and the wing read an earlier load by `lib/stated-level.ts`, which is unchanged. **Open.**

**Evidence.** `tests/load-steps.test.ts`, `tests/repair-level.test.ts`, the question bank `tests/assistant-questions/repair.json`. Six sets of fresh talks, 340 in all, each written before it was run. Five of them each found a fault, which was mended, and the fifth set met its mark. The first solver review found four more, among them a load thrown away by "keep the steps as before"; its talks are run with every change. Four more rounds of the review found nine (a card tapped late, a load changed with the chat hidden, a number typed in another unit, a talk of an older version); the fifth is clear. Of its 6,000 generated talks 3,515 were judged at a wrong load before this amendment and 29 are now. The 7,108 lines of the earlier sets were replayed at 100 and 280 N/mm stated.

## Amendment 18, 2026-12-28 (a repair is judged at its own load, and a fracture energy is no load; approved to build by the founder)

**Context.** Amendments 15 and 17 judge a plain question at the load said last. That load need not be the repair's. A repair held at 300 N/mm is past the 237.1 N/mm its adhesive stays elastic to. After "set the peel fracture energy to 0.3 N/mm", "is it still elastic?" was answered "Yes, by hand: still elastic at 0.3 N/mm", because a fracture energy is written in the unit of a load per width. After "find the smallest repair for 60 N/mm", or a change of the load the person did not apply, it was answered Yes at that load. Of 666 pairs of one earlier message and one plain question on this repair, 383 were judged below 300 N/mm.

**Options.** (1) Judge at the load said last and name it more plainly. Rejected: the Yes still stands over a repair that is past its limit. (2) Judge at the repair's own load always, unless the question holds a figure. Rejected: "it must take 1,400 N/mm", then "is it still elastic?", would lose its No. (3) The repair's own load, replaced only by the question's own, by one it points back to, or by one that asks more of the repair. Chosen: what was said earlier can then make an answer stricter and never kinder.

**Decision.** (`levelOf` and `askedAt` in `lib/repair-level.ts`, `lib/fracture-energy.ts`.)
- *The question's own load* is used where it states one, as before. "And at 200?" behind a question answered yes or no asks that question again at 200 N/mm.
- *Else the repair's own load.* A load said earlier takes its place in two cases alone: the question points back to it ("at that load", "then", "in that case"), or it is larger than the repair's own. A smaller one is named above the answer as not judged at.
- *Every Yes and No names its load.* One at another load than the repair's own adds what the repair's own load does: "The repair's own load is 300 N/mm: ...".
- *Every load said counts, not the last alone.* The largest stands behind a smaller one of another kind ("the ultimate load is 400 N/mm", then "the limit load is 90 N/mm"). One said as a multiple or a change of the load counts the same; a range, or a multiple of another load, is asked about. One put right by a later load of the same kind is named as not judged at.
- *No load is left out in silence.* The readers know a closed list of forms, and each review found another form they pass over. So every earlier sentence with a figure per width, a whole force or a stress that is no material's value, or with a number or a multiple beside a word of the load, that was not judged at and is not named already is named with the answer: "Also said before, and not judged at here: ...". Listing more forms was rejected: the list never ends.
- *A search's load* ("the smallest repair that stays elastic at 60 N/mm") is what other repairs are held to, and is not this one's unless the question points back.
- *A fracture energy is no load.* A figure per width that its words give to a fracture energy, a toughness, an energy release rate or a peel strength is left out wherever a load is read. The forms that give one are a closed list ("GIc = 0.3 N/mm", "a toughness of 0.3 N/mm"); beside any other word, "the high toughness film, 300 N/mm", the figure stays a load, for a load dropped in silence may hide a No. The answer says which figures were taken for an energy. A figure of the question that may be either, and is under the repair's own load, is asked about; so is one under a tenth of that load beside a crack's words ("when mode I gives 0.3 N/mm"). The reader is shared (`quantitiesIn` in `lib/asked-level.ts`), so this holds on the coupon, plate and wing pages too.
- *The robot of ADR-0138* asks each question of a repair in a chat of its own, since an earlier question is now known to bear on a later one, and no longer reads the page's own caution about a margin or a factor of safety as a claim.

**Changes to an earlier rule.** In amendment 14's tests, 90 N/mm said of a repair stated at 100 N/mm, then "with a factor of safety of 2?", was judged at 180 N/mm. It is now judged at 200 N/mm, twice the repair's own load.

**Not in it.**
- A larger load said in passing ("our last repair held 400 N/mm") may still be judged at. The answer names it and what the repair's own load does.
- "Is it elastic with a fracture energy of 0.3 N/mm?" is answered from the reference pages, with no Yes and no No.
- The bolted joint and flush scarf pages read no load from earlier messages. The check of a scarf's plan takes a figure the planner gives as a load even where the message calls it a fracture energy. **Open.**

- "Find the smallest repair for 300 N/mm, because that is my load", then a plain question, is judged at the repair's own load, and the sentence is named as not judged at.

**First review.** Held at 639b06b6: 16 of 146 fresh talks gave a wrong Yes. A first reader of energies took any figure behind an energy's word, 14 cases, and only the load said last was compared with the repair's own, 2 cases. Both are mended as above.

**Second review.** Held at b19d8f81 on two faults in 97 fresh talks: a larger load said as a multiple or a range was passed over behind a smaller one, and two wordings of an energy without its name were judged as a load. Both are mended as above.

**Third review.** Held at d9b6228d: "the panel sees between 300 and 400 N/mm" was taken for a search and dropped, and four more forms of a larger load were passed over. The rule above closes the class: such a load is named beside the answer.

**Fourth review.** Held at a5299799 on two points in 228 fresh talks: a whole force or a stress was not named, and "the best estimate of the load is 350 N/mm" was dropped as a search. Both are mended.

**Fifth review.** Held at d71c67cc on two of 69 fresh talks: a stress in ksi, and a statement that opens like a question ("what matters is the 350 N/mm load"), were not named. Both are mended, and a message is now left out as a search only where it opens by asking for one.

**Sixth review.** Held at a5eb60d6 on one form in 68 fresh talks: "will see 350 N/mm in a crash" opens like a question and was not named. Only a sentence that ends in a question mark was then passed over as one.

**Seventh review.** Held at f272b8a6: "the skin takes 350 N/mm, right?" states a load with a question mark. No sentence is passed over as a question any more, so a load asked about earlier ("is it elastic at 150 N/mm?") is named beside later answers too. That is the cost, and it is taken on purpose.

**Evidence.** `tests/fracture-energy.test.ts`, `tests/repair-level.test.ts`, `tests/site-check.test.ts`, the question bank `tests/assistant-questions/repair.json`. The 666 pairs give no Yes and no No below 300 N/mm, nor do 2,500 talks of two or three earlier messages drawn from the same lists. Both sets were written by the builder; wordings written by someone else are the review's.

## Amendment 19, 2026-12-30 (a ply given another material leaves the strengths of the one before; approved to build by the founder, 2026-12-27)

**Context.** A description that gave a typed ply another name and new constants kept everything it did not state. A laminate of a carbon ply changed to "glass epoxy, E1 40 GPa, ..." kept the carbon's F1t of 2,700 MPa, its other strengths, its fracture energies and its ν23, and the run to failure was planned with them. The step's line said nothing of it. The law between the patch's plies (ADR-0200) stayed also where the new material was the library's. A strength is a measurement of one material, so the load to failure told was no material's. Bolted joints (ADR-0236) and bonded joints (ADR-0184 amendment 49) already hold the rule.

**Options.** (1) Ask what the old strengths are worth before changing anything, as for joints. Rejected for now: no message can state a ply's strengths (they are not among `STATED_PATHS`), so the question could not be answered in the conversation. (2) Take them out and work the rest. Rejected as it stands: a load to failure is then not worked, or a slice's first limit is told with those plies unchecked, and nothing says so. (3) Take them out, say each with its number and where the new one is stated, plan no run to failure, and have a slice name the plies it did not check. Chosen.

**Decision.** (`_of_another`, `left_of_before` and `describe_repair` in the engine's `repair/changes.py`; `check_repair_plan` in the API's `planner_kinds.py`; `lib/old-values.ts`.)
- *Another material* is another name, another E1 or the same one stated again, or E1, E2, G12 and ν12 stated together, as for a bonded joint's ply (`another_material.left_behind`). A name that only says whose plies they are ("the patch ply" of the patch) is no material; "new material", or "as the laminate" of the patch, is another.
- *What goes*: the five strengths, the fracture energies, the shear law, and with another name or four constants the constants through the thickness too. Another name also drops the constants and the thickness it does not state, and all of them are asked for at once (`MissingRepairValues`).
- *What stays* on E1 alone, since the ply cannot be worked without it: E2, G12, ν12, ν23, the weave and the thickness. The line says that they are as before.
- *The law between the patch's plies* goes when the patch's or the cover plies' material is another, or the laminate's where the patch is made of its ply. The patch is then one solid that cannot part, and that is said.
- *A new adhesive* takes no low and high of the one before.
- *It is said*: in the change's own line, with every number, and over the message box until the new values are stated or the change is undone. A later change of the same ply, or of the units, does not end it.
- *No load to failure*: a plan that changes the material and asks what the repair carries makes the change, leaves the run out, and names the words it did not answer (`no_strengths`, a reason of the server's own). The same holds for any plan that leaves plies whose strengths can only be stated on the page, such as a library ply changed to typed constants or a repair stated from nothing. Asked later, the question names the page's step where a ply's strengths are stated.
- *A slice* whose materials state strengths for some plies alone says beside its first limit which plies were not checked. This held before for any ply typed without strengths, and nothing said so. The solver's own line says it too, and an answer at a load speaks of the plies that were checked.
- *The bond before the plies*: where a ply was not checked, the page does not say that the bond lets go first. It says that this is not known, with both loads. A ply that was checked and goes before the bond is still told as first.

**Changes to an earlier rule.** Amendment 2 kept the rest of a typed material when one of its constants was stated. That now holds for every value but a name and E1. A question for a ply's strengths no longer ends in "What are they?".

**Not in it.**
- A weave stated alone keeps the ply's constants and strengths, as ADR-0219 decided; the line now says that they stand.
- E2, G12 or a Poisson's ratio stated alone is read as a correction of the same ply: its strengths stay, and the line says that its other values stand as they were.
- A material changed on the page's own form: the engineer has the fields in view.
- A ply's strengths still cannot be given in a message. That needs new paths, which the model sees, and a paid check. **Open.**

**Evidence.** `engine/tests/test_repair_new_material.py`, `api/tests/test_repair_plan_new_material.py`, `tests/old-values.test.ts`, `tests/repair.test.ts`, `tests/repair-chat.test.ts`, `fea/tests/test_slice_scale.py`. A solver review found the answer of the bond before the plies, the names that hid another material and the places that left out what was not checked; all three are in the decision above. Made-up materials, plans written by hand, no model. What the model is shown did not change.
