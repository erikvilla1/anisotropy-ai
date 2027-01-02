# ADR-0237: A damaged part is solved undamaged, damaged and with a round stepped patch in the part itself, and each state says where damage starts and the load its fibres or its walls stop carrying

- Status: Proposed; an answer worked before a change is not shown as the part's, and damage left out of a run is said, since amendment 1; the mesh at a step's end follows the plies that end there, and a load read there is an estimate, since amendment 7
- Date: 2026-12-25
- Decided by: Founder, 2026-12-25 ("Go", on the brief that asks for damage on a part in words, the load it can still carry, a step patch whose steps, step length, plies and size are suggested and can be changed, and one answer with the three loads side by side). The rules, their constants and what is left out are the drafter's | Drafted by: Claude Code
- Related: [ADR-0175](ADR-0175-a-repair-on-any-wall-of-a-part-is-cut-from-that-walls-own-layup-along-the-largest-principal-running-load-within-its-reach-clear-of-the-walls-edges-and-joints-and-worked-by-hand-from-one-solve-without-it.md) and [ADR-0176](ADR-0176-a-repair-on-one-wall-of-a-part-runs-as-a-job-like-its-design-read-with-the-setup-by-the-fea-packages-own-reader-and-the-planner-plans-it-only-on-values-the-sentences-words-tie-to-what-they-are.md) (a repair on one wall by hand, from one solve without it), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md) (the stepped lap), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) (what an elastic limit may be called), [ADR-0182](ADR-0182-a-parts-walls-are-solved-on-our-own-shell-set-in-each-elements-axes-six-freedoms-a-node-the-drilling-rotation-tied-by-a-penalty-so-curved-and-joined-walls-keep-laminate-theory.md) (our own shell), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) and [ADR-0172](ADR-0172-a-part-is-worked-on-a-page-of-its-own-its-step-file-held-in-the-pages-memory-each-wall-drawn-by-role-every-sentence-planned-in-the-chat-and-one-approval-that-sets-it-up-and-solves-it.md) (the part's planner and page), [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) (stages)
- Area: engine, fea, api, assistant, website
- Index: A damaged part is solved undamaged, damaged and with a round stepped patch in the part itself on our own shell; each state says where damage starts and the load its first fibres break at or its walls buckle at, and every size of the patch nobody stated is suggested with its reason (proposed; an answer worked before a change is not shown as the part's, and damage left out of a run is said, amendment 1; its changes are listed with the loads of both runs, amendment 3; the patch is a STEP file and each state an Abaqus and an Ansys file, amendment 5; a panel drawn in words starts here, and a request goes past an open question, amendment 6; the mesh at a step's end follows the plies that end there, and a load read there is said to be an estimate, amendment 7; changed plies are worked again with the approval that changed them, amendment 8; a change to the damage worked, or to its plies, is taken in one sentence, and which hole is asked where two could be meant, amendment 9; such a change is stated by the model in numbers with their working, and held to the message by code, amendment 10; a doubt of the wording warns on the plan, and only what code is sure of stops it, amendment 11)

## Context

- An engineer brings a part, says where it is damaged and how it is loaded, and wants three loads: what it carried, what it still carries, and what it carries once repaired, with the repair itself.
- The product had the last part only, and only half of it. A repair on one wall (ADR-0175) needs every size of the patch and every value of the adhesive stated, one material and one ply thickness in the wall, and answers with the adhesive's elastic limit by hand. Nothing said what the part carries with the damage left open, and nothing suggested a patch.
- A published test shows what is asked: DOT/FAA/TC-24/38 (2024), panel 2, a flat panel 40 by 24 in of 19 plies with a 3.50 in hole and a stepped patch, pulled until it broke.
- Out of the brief: STL files, curved skins, damage read from photographs, bolted patches.

## Options considered

How the repaired part is solved:

1. **The patch round, as it is, in the part, on our own shell (chosen).** Two layers of shell elements, the wall's plies left under each step and the patch's over them, glued through the adhesive. Load that goes round the repair is in the answer, and so is the bending of a patch cut from one side. A run takes about half a minute.
2. **A slice through the middle, by hand** (ADR-0175). Kept beside the answer as a check. It cannot say what the part carries: load that goes round the repair is not in it.
3. **Every ply and the adhesive as solids in the part.** Rejected for now: the elements of one repair fill the time a hosted run has, and the repair page's own solid model already looks at one repair in that detail.

What "the load it can still carry" is:

4. **The first fibres to break, read beside a hole's edge a set distance away (chosen).** Whitney and Nuismer's point stress rule on each ply's fibres, as Camanho, Maimi and Davila state it for a laminate of any layup (NASA, NTRS 20070035071).
5. **The first ply to reach a criterion.** Shown as where damage starts, never as the load carried: at the edge of a hole it comes long before the part breaks, at half the load on the published panel.
6. **Following the plies as they fail** (ADR-0205). Rejected for this answer: it takes many times as long, and it needs fracture energies that most engineers cannot state. It is what to check this rule against.

What the repaired part carries:

7. **Two loads, and the answer between them (chosen):** the adhesive's elastic limit, and the load the fibres break at if the bond holds past it. It is called an estimate.
8. **One load, from a yielding or failing adhesive.** Not now: a published round of coupon tests came out lower than our bonded repair's failure calculation, and until that is settled a single number would claim more than we know.

How the patch is suggested:

9. **From the slice by hand at the load where the damage is (chosen):** quick enough to try every step length, and the reason can be said in a sentence.
10. **By solving several patches in the part.** Rejected: each is half a minute, and the engineer changes one value and asks again.

## Decision

- **The damage** is a round place on one flat wall: its middle, its diameter, and its depth, through the wall or a number of plies from one side. Damaged plies carry nothing. A hole the file already has inside that circle goes with it.
- **Three states** are solved under the same loads on the part as it is set up: undamaged, damaged, repaired. The mesh of the place is laid by us in circles (`site_mesh.py`), fine where the stress turns, and joined to the part's own mesh node for node.
- **Each state is solved again with the pull of its own loads**, because a thin wall pulled in its plane straightens and one pushed bends more. The pull is taken at the load the state carries, and the two are brought within 2 % of each other.
- **Each state says two loads**, as factors on every load of the setup: where damage starts (the first ply by the setup's criterion, or the adhesive's elastic limit), and what it carries (the first fibres to break, or the load its walls buckle at where that is lower). A laminate whose load no fibres hold carries its first failure and no more.
- **The point distance is 0.75 mm** and can be changed (`point_distance_mm`). It is an assumption: the distance the same report measured on one hole size of IM7/8552. It is not fitted to any part.
- **The patch** is suggested where it is not stated, each value with its reason: one ply to a step, up to 20 steps; the shortest step of a short list (6 to 25 mm) that gives 95 % of the elastic limit of the longest that fits; the strongest film adhesive in shear of the library's, FM 300, with a bond line of 0.2 mm. The engineer states any of them, or how wide the patch is, and the rest follow. New plies take the angles of those they replace; cover plies are added only where asked.
- **The answer never calls the elastic limit a strength.** It keeps ADR-0136's sentence, "Not the repair's strength: the adhesive yields before it fails."
- **A pressure is worked while the wall moves less than half its thickness.** Past that a wall held at its edges carries by stretching, which these solves do not follow, and the part is refused with how far it would move. The first version answered such a wall, and gave the damaged part more load than the undamaged one.
- **What is refused, in a sentence:** damage at an edge, a support or a load, on a curved wall, or in two places; a wall whose material states no strength; a patch that does not fit. Where no patch fits, the damaged part is still answered.
- **In words** (`part_damage_plan.py`): the sentence's own words are read for the place, the width, the depth and every size of the patch, and each value is used only where the sentence ties it to what it is. What is missing is asked for once. A later sentence that changes one value ("use 8 steps", "make the hole 100 mm") keeps the others. With no size of load stated, the answer is worked from a load of 1 in the unit asked for.
- **The engineer confirms the damage before anything is solved:** the plan draws it on the model at its place, size and depth, and the run waits for a tap, also where the orchestrator would run a stage by itself.
- **A repair with every value stated by hand stays the repair of ADR-0175.** Its words, its route and its answer are not changed by this record.

## Why (evidence)

All with `cd fea && uv run pytest -q tests/test_damaged_part.py` unless another place is named.

| What | Against | Difference |
| --- | --- | --- |
| Strength with an open hole of 2, 4, 6, 8, 10 mm | measured, NTRS 20070035071 | +15, +5, 0, +7.5, +2 % |
| The same, 4 and 10 mm | the report's own formula, its equation (12) | under 1 % |
| The adhesive's peak shear, the wall held flat as the slice holds it | the engine's stepped lap (ADR-0130) | under 3 % |
| Buckling load of a pushed plate | the part's own buckling solve | under 1 % |
| A place meshed with no damage in it | the plain solve of the same part | under 0.2 % |

- The 2 mm hole is the known limit of a point stress rule: it reads small holes high.
- **The published panel** (DOT/FAA/TC-24/38, Section 2.2.2, Table 1), with IM7/8552 from the library standing in for its material, whose values the report does not give: the damaged panel carries 5,580 microstrain, and the report puts notched structure at 4,000 to 6,000. The repaired panel's adhesive reaches its elastic limit at 4,980 and its fibres break at 11,420 if the bond holds; the panel broke at 7,777, between the two, and the report's own prediction was 8,604. The test holds this, and nothing was changed to reach it. This is a wide range, which is why the answer says estimate.
- Left to suggest a patch for that panel, the software gives 19 steps of 6 mm, 12.0 in across; the drawing prints 12.00 in.
- The report prints that panel's plies in one order in the text and in another on the drawing. The text's is used.
- A second flat part, 400 by 250 mm with a hole of its own and damage off the middle, is worked by the same words and the same code. On the development container each run took 27 to 30 s.
- The page and the planner were tried on both with a scripted plan in the model's place. The real model was then asked the nine questions of `tests/assistant-questions/` that are of this record and three older ones: 11 of the 12 were read right. "Use 2 steps", beside a damaged part just worked, was asked back ("two steps of what?"), and is now planned with no such question (As built).

## Consequences

- The brief's question can be asked in one conversation, from the STEP file to the patch.
- Our own shell gains a stiffness a caller adds (`solve_facet(added=...)`), used here for the walls' own pull; without it every other solve is as it was.
- The materials are the library's or the engineer's own, never a guess at the part's: the answer names the ones it used.
- The answer is not kept with the part when the page is opened again (it is since amendment 2), the patch is not yet written as a STEP file, and no tool of the MCP server works a damaged part. Each is a later slice.
- Not in it: fatigue, moisture and temperature; plies parting round the damage; the load the bond lets go at; a wall that carries by stretching under pressure; a curved wall.

## How we will know it was wrong

- A published test of a laminate with an open hole of 4 mm or more whose strength is more than 15 % from ours with its own material.
- A published repaired panel that breaks below the adhesive's elastic limit or above the load the fibres break at.
- A repaired part's load that moves by more than 5 % when the place's mesh is made twice as fine.

## As built (2026-12-25)

- **Solver:** `fea/src/anisotropy_fea/damaged_part.py` and `site_mesh.py`; a job of the same runner as a part's solve, writing the answer (`anisotropy.damaged-part.v1`) and a field for each state. `fea/docs/theory.md`, Section 20.22.
- **API:** `POST /v1/part-damages` with `{file_base64, part_map, setup, damage, patch?, repaired?}`, `GET /v1/part-damages/{job_id}` and `/field?state=undamaged|damaged|repaired`. A setup's check (`/v1/part-setups`) reads the same under `damaged`, without solving. A state's field is drawn at the load the damaged part carries, so the three pictures compare.
- **Words:** one tool, `damage`, offered on a part's page; the orchestrator lists it for the repair service as a stage that waits for the engineer. A plan not yet run is changed by a sentence like an answer is, the value just stated standing over the one it replaces. A sentence that says only a size of the patch ("use 2 steps") while a damaged part is on the page is a change of that patch, and goes to the part planner at once: the orchestrator is not shown what the page holds, and asked back what the steps were of. A question back of the part planner's own is turned down once with that reason, and asked in the server's words only if the model asks again.
- **Page:** the damage drawn in the plan; the three loads as bars with what fails first; the patch drawn over the part with its steps in a table; each state's stress in the FEA view, and the adhesive's use on the patch.
- **Found while building:** the adhesive was drawn at the mean of an element's corners, 13 % under the answer's own peak; it is now drawn at its most. A part's 0 degree direction turned with a hole off its middle (ADR-0167 amendment 19).
- **A file that draws the part as a solid**, as most CAD programs write a flat panel, is still not solved as it is. Asked to, the chat now says so beside a tap that takes the sizes rebuilt from the file (ADR-0226), which draw the panel at its mid-surface, and puts the message back in the box to be checked and sent: that drawing has its own axes, x across the part and y along it. The published panel sent as a solid came to the same loads within 0.1 %.

## Amendment 1, 2026-12-27 (an answer worked before a change is not the part's, and damage left out of a run is said; not yet confirmed by the founder)

**Found.** On the part's page, two ways to a wrong load with nothing to warn of it:

- A new layup or material approved without a run left the loads worked before it on the card, on the model, in the tree and in the details, under "Solved". Beside them stood "Updating for your last change", though nothing was being worked.
- A plain solve asked for after the damage put the damage away and showed the undamaged part, "Holds." included. A change approved together with a solve does this in one tap.

**Decision.**

- A damaged part's answer is the part's only while the setup is the one it was worked on. The material, the layup, the supports, the loads, the failure criterion and anything else in the setup count; a point where a displacement is only read does not, nor does the order the setup is written in (`changedSince`, `lib/part-damage.ts`).
- Once it is not, no load, view, patch or table of that answer is shown on the card, the model, the tree or in the details. The damage stays drawn, and the card and the status say what changed and to ask for the damage again. The project is "Ready to solve", not "Solved".
- The answer in the chat stays, as what was said then, and says above its loads that they are not those of the part as it is now.
- A solve, a design or a repair started while the part has damage says that the damage is not in it: on the card above the verdict, in the tree, in the status or the details, and in the chat, where it is kept with the plan. Damage lost as the part is drawn again at another size is said the same way.
- The verdict of a solve, a design or a repair worked before a change now says "From before your last change: ask to work it again." on this page, which works nothing until it is asked. A repair's and a design's said nothing before.

**Rejected.** Keeping the old loads on the card, marked as old: the 3D view, its label and its colours would each need the mark, and one missed is the same fault again. Working the damage again without being asked: a run takes the engineer's word (Decision, above).

**Not in it.** The page opened again still does not know of the damage; that is its own change.

**Evidence.** `npx tsx --test tests/part-damage.test.ts` holds the rule and its words. Two scenarios of `tests/browser/part.spec.ts` failed on the page as it was and pass now: a new material approved alone, then the damage worked again; and a new material approved with a plain solve. The runs in them are the API's recorded answers, played; no assistant's reading of a sentence is tested by them.

## Amendment 2, 2026-12-27 (the damage, its patch and their answer come back when the part is opened again; not yet confirmed by the founder)

**Found.** After a reload the damage, the patch and their loads were gone from the card, the model and the tree, while the chat still showed the answer. "Make the patch 8 in" then had nothing to change.

**Decision.**

- A kept model (ADR-0206 amendment 6) holds `damage`: what was asked, whether the engineer wrote in inches, and the run that works it, by its job, the setup it was started on and the reference load it was asked for. Opened again, the page reads the run and shows its answer, or follows it if it still works. Nothing is solved again.
- Because the run's own setup is kept beside it, a change made after the run is still found (amendment 1): a part opened again says what changed, as it did before. `run` is null when the last thing run left the damage out, and the page says that too.
- An answer that cannot be read again is said ("The damaged part's answer could not be read again. Ask to work the damage again."), with the damage still on the part and no load beside it.

**Rejected.** Keeping the answer's numbers in the project: two copies of a load can differ, and the run already holds the one that was solved.

**Not in it.** A damage lost as the part is drawn again at another size is said until the page is opened again, not after.

**Evidence.** `tests/part-damage.test.ts` and `api/tests/test_projects.py` hold what is read and what is refused. Four scenarios of `tests/browser/part.spec.ts` open the part again: after its answer, after a new material, after a plain solve, and with the run no longer there. The runs in them are the API's recorded answers, played.

## Amendment 3, 2026-12-27 (the changes of a damaged part are listed, each with its time and its loads beside the ones before; not yet confirmed by the founder)

**Found.** Each run of the damage replaced the one before, so an engineer who changed the layup saw the new loads and nothing to hold them against. On a published 19-ply panel, two plies more raised the damaged load from 664 to 700 kN and lowered the patched load from 1,318 to 1,170 kN (on the mesh of amendment 7). The page did not say why.

**Decision.**

- Under Details, "Changes so far" lists every run of the damage, the newest first: the sentence, when it was asked, how long it took to solve, what differs from the last solved run before it (damage, patch, layup, material, mesh, the part's named sizes) and the loads of both. The card strikes the load before the last change through beside the new one.
- A run that failed or still works stands in the list with no load. A change made and not solved is said above the list.
- Where the patch's steps were not stated and came out another way, the list says so with both patches and the answer's own reason, and that thicker steps load each ledge more.
- What the lines do not name is still said: ply order or angles, supports, the failure criterion, and loads that changed, since the two runs are then not of the same loading.
- The model keeps for each run which run it was, what was asked, the setup and the sentence, never a load: each load is read from the run again. It keeps the last 20, fewer where they would not fit, and the list says how many are gone.

**Rejected.** A percentage between two runs: it would be a number no run gave (ADR-0001). The loads kept in the project: two copies can differ (amendment 2).

**Not in it.** Runs with no damage, a design's and a repair's. A run refused before it starts is said in the chat alone. The 3D view shows the last run only.

**Evidence.** The same 19-ply panel solved with two plies a step in place of one, nothing else changed: the patched load falls from 1,318 to 1,087 kN and the adhesive's limit from 583 to 359 kN, so the thicker steps are what lowers it. `tests/part-changes.test.ts`, `api/tests/test_projects.py` and a scenario of `tests/browser/part.spec.ts` hold the rest, on recorded answers.

## Amendment 4, 2026-12-27 (a damaged part has a report that names the run behind each number and says what was assumed; not yet confirmed by the founder)

**Found.** The loads, the patch and what they rest on were on the page only. An engineer who sends a changed part to a colleague had to copy them, and nothing said which run a number came from.

**Decision.**

- "Report", on the card and beside "Changes so far", opens a report over the model, as a project's report opens (ADR-0192). The browser's print saves it as a PDF.
- It reports the last solved run: its loads, what gives first, the patch cut through its middle, and the setup that run was started on, with whose words set each thing. Where a thing changed since, its source is "Not recorded" and not the later one's.
- Every run listed stands beside it, a column each. A run with no answer has no number, and the reason it has none.
- A change not solved, or a later run that failed or still works, is said above every number.
- After a change not solved or a run that failed, the card keeps "Details" and "Report", so the list of changes and its warning can be read. Before, that card had neither, and amendment 3's list could not be opened.
- A layup whose plies or material a later sentence changed carries both sentences as its source.
- What nobody stated, the adhesive's values and their source, the strengths, the failure criterion, what the loads rest on and what is not worked are each said once, with the runs they belong to.
- The last table gives each run's id, time, solving time and mesh.
- Code writes all of it. The report has no words from a model, so it costs nothing and cannot say a number no run gave (ADR-0001).
- A run's answer keeps each ply material's values as it took them, and the report prints them, with the side the patch was cut from in each run and that its plies are the wall's own.
- G13 and G23 that nobody stated and no record holds are said to be assumed, with the rule each was taken by; a library ply names its source and, beside each strength, what the source says it is, a mean or an allowable.
- The setup says that the plies are listed from side A, which way side A faces and which way 0 degrees runs, so the layup can be checked from the report alone.

**Rejected.** The report agent of ADR-0192: its record is made from a project's saved runs, and a part's damage has none there yet. A PDF typeset by the API: the same words twice, to be kept alike.

**Not in it.** A part with no damage. The solver's version: the answer does not carry it.

**Evidence.** `tests/part-report.test.ts` and two scenarios of `tests/browser/part.spec.ts`, on recorded answers.

## Amendment 5, 2026-12-27 (the patch is offered as a STEP file, and each state's model as an Abaqus and as an Ansys input file; not yet confirmed by the founder)

**Found.** A plain solve gave its model as a file for the engineer's own program (ADR-0180). A damaged part gave none, and the patch, the thing that is made, left the page as a picture and a table.

**Decision.**

- The damage's job writes the files beside its answer (`anisotropy_fea.damaged_files`), and `GET /v1/part-damages/{job}/model` answers them: `program=step` the patch, `program=abaqus` or `ansys` with a `state` that state's model. Under Details, "Files for your own programs" offers each.
- **The patch**: one solid a ply, named by the ply's number in the wall, its angle, its material and its step, the cover's plies after them, in the part's own axes where the solve has them. Each lies off its ledge by the adhesive's thickness, which is left empty.
- **A state's model** is the one our shell solved, not another: its four-node mesh (S4, SHELL181), the plies left at each place and where their middle lies, the held freedoms and the nodal forces. ADR-0180's files state eight-node shells because CalculiX solves those; no eight-node model of a damaged part was solved, so none is claimed.
- **Plies far from the drawn surface.** Beside the cut the wall is a ply or two, up to about ten of its own thicknesses from the drawn surface. The solve takes that as an offset of the section. A file states an offset only where no shell's plies lie further from its nodes than half its thickness. In a state where one does, every shell of the place with its plies off the drawn surface gets nodes of its own at their middle, each on a rigid link to the drawn surface's node. The two say the same to a small move; with large displacement on, a program can stop part of the way on an offset of many thicknesses. The first increment of that step is a sixteenth of the load.
- **Rows too thin to be read.** The first row at a step's end (amendment 7) can be thousands of times longer than wide, and the programs refuse an element past 1,000. A file draws such a row as wide as an 800th of its length and takes the width from the widest rows of the same step, so no step's end moves. The adhesive's springs hold the area of the rows as drawn: left at the solve's own areas, too little of the bond is held right at an end, and the peel there read 15 % too high on the 19-ply panel. The head of the file says how many rows, from what width to what, and how much the adhesive's largest shear and peel differ for it, from our own linear solve on both. On an ordinary patch that is under 1 %. On a patch over about 400 mm across with a thin, stiff bond line the peel falls away within the wider row and reads lower: 16 % at 700 mm with a 0.05 mm bond line. The file is still given, with the number. A step too narrow for its rows at that width has no file, and the answer says why. The solve itself keeps its rows.
- **The adhesive** is stated as the solve has it: at its middle over each glued node two nodes at one point, each on a rigid link to its own shell, joined by springs, two along the wall and one across.
- **The load** is the one that state carries, in one step with large displacement on, as the answer itself takes the walls' pull into account. Where the walls buckle at that load the step is linear and the file says so.
- A load at a node held in axes of its own is written along those axes, as both programs read it.
- A file that cannot be written, as for walls bonded face to face, is left out, and the answer stands. For walls bonded face to face the answer says why, and the page prints that in place of the buttons.

**Rejected.** Offsets everywhere, or thicker shells beside the cut: the first can stop a program's step, the second is another part. The solver's own rows made wider: they are what settles the loads (amendment 7). The adhesive as cohesive elements: they need faces that meet, and the two shells are drawn at their own surfaces. The patch as one fused solid: it loses the plies, and a CAD program joins solids in one step.

**Not in it.** The part's shape with the cut in it. A strength in either file. The adhesive as a solid.

**Evidence.** `cd fea && uv run pytest -q tests/test_damaged_files.py` reads each file back with a reader of its own and solves what it says on our shell: every node within 0.1 % of the state's own linear solve, for a pulled plate with a cover on its patch and for a leaning wall held along no axis of the part. A hole through sixteen plies, patched, whose wall beside the hole stands seven of its thicknesses or more from the drawn surface, reads within 0.2 % (0.11 %; the difference is our shell's own hold on the turn in its plane, taken a tenth as stiff it is 0.03 %), and no element is more than 900 times longer than wide. The 19-ply panel of the context, patched, reads within 0.03 % with 13 rows drawn wider, the narrowest 0.0109 mm for 0.0089 mm, and a 21-ply one within 0.02 %; the adhesive's largest shear and peel read from either file on our shell lie within 0.4 % of the solve's. The solve's own have settled there: with every first row at a step's end half as long they move by 0.3 % at most, in the linear solve. The STEP file is opened again and each solid measured. On the 19-ply panel of the context the patch measures 304.8 mm across in 19 solids. That is what the files say, not what either program answers: with large displacement on, its numbers will differ a little from ours, most right at a step's end, and none is claimed here.

## Amendment 6, 2026-12-27 (a flat panel that is only drawn, or stated with its damage, starts on the part's page; a request goes past an open question; not yet confirmed by the founder)

**Found.** "Draw a flat panel 24 in wide and 40 in long" opened the plate's page, where neither damage nor a patch can be set. On the part's page every message sent while a plan's question waited was joined to that question's sentence, so "Make the patch 13 in across" was planned as the answer to "How thick is each ply?", and nothing else could be asked first.

**Decision.**

- **The start** (`drawsAPanel`, `damagedPanel` in `lib/part-start.ts`, used by `startWay` and `readsAsPlate`): two kinds of sentence go to the part's page where the agents work in stages. One asks for a flat panel to be made by the two sizes of its face and says nothing of a load, a support, a layup, a strength, a study or a test. The other states a flat panel's two sizes and that it is damaged, or asks what it still carries with a hole in it, with the damage's own size. Every other plate sentence keeps its page. ADR-0206 amendment 16's switch, which sends every plate there, stays off.
- A repair stated by its bond's values, a bolted patch, a flush scarf (ADR-0243), a coupon, a wing, and damage that is asked after ("where does damage start") or that parts the plies keep their pages.
- **An open question** (`lib/own-request.ts`): a message goes alone when it opens with a word of change, says something is otherwise now, or asks something, and every thing it names (patch, damage, material, plies, load, support, adhesive, mesh, report) is one that neither the question nor its sentence names. Otherwise it is joined, as before. With no part drawn yet it is always joined.
- The question a request went by stays above the message box, "Still open", through a reload, with "Leave it". A later message is joined to it only if it looks like its answer: about what the question asks, or short and about nothing else.

**Rejected.** Turning amendment 16's switch on: every plate problem would move at once. A model asked whether a message is an answer: a call for each message, for what a closed list of words decides, and when the list is unsure the page does what it did.

**Not in it.** The coupon's, the wing's, the repair's and the joint's chats, which still join the next message to a question.

**Evidence.** `tests/part-start.test.ts` and `tests/own-request.test.ts` on sentences written before the rules (`tests/fixtures/part-page/panel-in-words.json`, `open-question.json`). Of the 2,346 sentences of the question banks, the practice problems and the rewording bank one changes its page, "Draw a flat panel 200 mm by 50 mm with a 10 mm hole in the middle". Four scenarios of `tests/browser/part-start.spec.ts` and `part.spec.ts`, with replies recorded. No real model has read a damaged panel stated in one sentence from the start: UNVERIFIED.

## Amendment 7, 2026-12-27 (the mesh at a step's end follows the plies that end there, and a load read there is said to be an estimate; not yet confirmed by the founder)

**Found.** An engineer's question, why a panel's first ply cracks earlier with its patch than without, was put to the solver. The effect is the model's own: where a step ends, the plies that stop there pass their load to the few left under it, and those stretch more. Its size was not. The first row of elements at a step's end was 0.4 mm for every repair, and it was checked on the adhesive's shear alone, whose peak it reads within a few percent. A ply's stress peaks in a shorter length than that. With the row shortened until nothing moved, twelve made-up repairs and two of a published panel's read, as the page printed them:

| Load, with a patch | Printed above the settled value |
|---|---|
| First ply crack | 1 to 114 %, 26 % on the panel |
| Load carried | 0 to 26 %, 6 % on the panel |
| Adhesive's elastic limit | up to 9 %, 2 % on the panel |

Without a patch, damage through the wall was right; damage part of the way through read its first crack 10 to 17 % high and its load 3 to 4 % high. The reviewer's twenty made-up parts, on the same old mesh, go further: with a patch the first crack up to 165 % high, the load carried up to 137 % and the adhesive's limit up to 50 %; part of the way through with no patch, the first crack up to 31 % and the load up to 18 %. So the words beside an old answer name the three loads and no "up to". All of these are on the unsafe side. The worst are the repairs in which a single thin ply ends at a step.

**Decision.**

- The first row at a step's end is a twentieth of the length the thinnest stack's bending dies away in from there, (4 D / k)^(1/4), D the stack's bending stiffness in its softest direction and k the adhesive's stiffness across the bond (`end_length`); a twentieth of the stack's thickness where no adhesive holds it. Never longer than before. One length for every repair is not enough: 0.05 mm settles the panel and leaves a single ply 14 % high.
- A load read within a stack's thickness of a step's end is said to be an estimate, beside the load and in what the answer rests on (`beside_step`). A finer mesh gives the plate model's own value; it does not give a solid's. Three stepped joints solved ply by ply as solids read the largest stress across a ply's fibres, averaged over one ply's thickness from the step's end, from 34 % under to 52 % over the plates', and along the fibres from 31 % under to 19 % over. Six more, made up by the reviewer, read across the fibres from 2 % to 93 % over with up to two plies a step, and 90 % and 227 % over with four, so the words say that the first crack may come at about half the load, and at less where a step is several plies thick.
- The page's answer checks itself. The repaired state, and one damaged part of the way through, is solved once more, linearly, with every first row at a step's end half as long, and compared with its own linear solve (`settle_check`). A load that moves more than 3 % is said not to have settled, in the answer and beside the loads. It lengthens a run by about 40 %, 8 to 18 s on one slow processor. The finer mesh and this check together make a run of the demo's panel about twice as long: 58 to 67 s where it took 28 to 32 s on the same machine. The one settle rule of the site never ran here: this answer comes from one mesh.
- An answer worked before this says beside its loads that they can read far too high and to ask for the damage again (`step_rows`, absent from it). No file is added to `library/solver-faults`: those files pull back remembered solves of a part, which hold no damage and were right, and one here would pull back every one of them.
- Where the first ply cracks earlier with the patch than without it, the answer says so beside the load, with the ply, where it is and why.
- The list of changes and the report (amendments 3 and 4) write a load "about" or "up to" as the answer does, and carry its warnings by the run they belong to, the report above its first number. Two runs solved on the two meshes are said to be, and the card strikes no load through between them.

**Rejected.** Reading the plies a set distance from a step's end, as the fibres are read beside a hole: no test gives that distance for a step. A solid model of the whole place: minutes to hours a run.

**Evidence.** `fea/tests/test_damaged_part.py` holds the length to the beam on an elastic foundation and a repair whose single ply ends at a step to rows four times shorter, within 3 %. The published panel of this record, repaired, now reads 4,900 microstrain at the adhesive's elastic limit and 11,070 at the fibres' break, where it read 4,980 and 11,420; it broke at 7,777, still between the two.

## Amendment 8, 2026-12-27 (a drawn part is shown at once, changed plies are worked again with the approval that changed them, and sizes come in the engineer's inches first; not yet confirmed by the founder)

**Found.** The path from a drawn panel to its report was walked in one go. After "Draw a flat panel" the chat filled the screen and the panel was not seen. A new material left "Not solved since the change of material" until the engineer asked again. A panel described in inches came back as "1016 x 609.6 mm". Walked again with a reload after each change, a run asked for after a reload was said in kilonewtons and millimetres among runs in pounds and inches, and two plies more of the same material were listed as "The material's stated values changed".

**Decision.**

- A part drawn from the engineer's words opens the model, with the chat beside it. A part opened again or brought as a file leaves the view as it is, and an engineer who goes back to the chat stays there.
- A plan that only changes plies, their layup or their material, works the damaged part again once it is approved: the damage and the patch as last asked, on the new plies (`worksAgain`, `lib/damage-again.ts`). The plan says so before the approval, so one approval covers both. In a request of several stages it runs once, after the last. It does not run where the plan has a run, a question or any other step, where the damage's last run was not solved, or where a later run left the damage out. The solve takes about a minute and asks no model.
- The part's own line, a plan's damage and patch, the tree's proposed damage and the report's part write inches first, with the millimetres after them, for an engineer who wrote inches (`inchesFirst`, `lib/part-inches.ts`). A coordinate in the file's axes stays in millimetres. Nothing sent to the server is rewritten.
- A message is brought to the top of the chat again when its first plan or answer arrives, so the approval of a plan beside the model is on the screen. A later stage's plan and a result move nothing.
- What a reader who built nothing found unsaid on the walk is said where it is read. An answer that a later run has followed says so over its loads, also in what is kept of a conversation (`gaveLoads`). A state whose colours top out beside a support, above what its first crack allows, says that the loads leave that edge out (`topAtSupport`): on the walk's undamaged panel the clamped corner read 112 % where the first crack stands at 74 %. The tree says "you said" of a patch width the engineer stated and "our rule" of the number of steps only. While a changed damage waits for its approval, the card says it is not solved yet, in place of asking for a layup, supports and loads that are set.
- The sentence a part was drawn from is kept as the source of its shape, and the report names it in place of "The file".
- A run asked in a sentence with no unit is said as the last run was, also after a reload, when the conversation is gone. Its reference load is kept while the part is loaded as it was.
- Plies added or taken out of the same materials change the layup and not the material (`changedSince`).
- Damage counted in plies from a face keeps its count when plies are added inside that depth, so it then takes in the added plies and fewer of the old ones. The plan's line says how many of each before the approval, and to say the depth if that is not so (`damage_words`, `part_stack.py`). Damage through the wall, a depth the sentence gives anew and plies added beyond the depth say nothing.

**Rejected.** Working the damage again after a change of a load or a support: an engineer often states several in a row, and each would be solved. Solving without saying so on the plan: the approval would cover something not read. Moving the damage inward by the plies added: the engineer may mean plies laid before the damage or after it, and only they know.

**Not in it.** The coordinates of a plan in inches. The layup's thickness and the criterion in the tree after a reload: they come from the setup's check, which is not asked again when a part is opened. The server's own words, which other pages share.

**Evidence.** `api/tests/test_part_stack.py`, `tests/damage-again.test.ts`, `tests/part-inches.test.ts`, `tests/part-damage.test.ts`, and scenarios of `tests/browser/part.spec.ts` and `tests/browser/part-start.spec.ts`.

## Amendment 9, 2026-12-31 (a change to the damage worked, or to its plies, is taken in one sentence; not yet confirmed by the founder)

**Found.** The demo was walked once on the live site with the real model. Two of its four changes were not taken. "The hole is 4 in across now, not 3.5 in." was answered as something the agents here do not do, though the Repair agent does it. "Add two more 45 degree plies, one on each face. Work the damaged panel and its patch again." stopped with nothing changed. No wrong number was shown. Three causes, each seen in the code:

- The model that lists a request's stages was shown nothing of what the page holds, so it could not know that the hole was the damage.
- A stage whose plan was refused went back to the same agents. The Repair agent alone has no tool that adds plies, so its second try failed as its first.
- The second message was joined to the question the first left open, because "Work the damaged panel" names the damage the question was about.

**Decision.**

- The model that lists the stages is told that the part held has a damage that was worked, and whether that run had a patch, with one rule: its size, depth and place are the Repair agent's, and other changes in the sentence go in one stage with it (`holds_damage`, `DAMAGED_RULE`, `orchestrator.py`). No size, no place, no wall and no name of the file is shown. The rule is shown only on such a part, so what any other sentence is listed as cannot change.
- Where a plan is refused with words that no tool of its stage's agents covers (`not_offered`), the agents are picked again, once, by the same model shown those words (`agents_again`). The agents the stage had stay, the ones added join them, and the stage is planned on its last try as before. A new list that is not one working stage, or adds no agent, changes nothing. The request's limits on calls and cost hold, and are read again after the pick.
- What a message only asks to work again is not a thing it names (`ownRequest`, `lib/own-request.ts`). A message about plies that ends with "Work the damaged panel again" goes alone, and the question stays open. An answer still answers it.
- "The hole" given a new size or place, on a part that has a worked damage and drawn holes, is asked about with no model: which hole, each by its size (`which_hole`, `part_damage_plan.py`). It is not asked where the words tell them apart, as when they say damage, a hole's number, or the size the damage has now; nor twice of one message.
- The damage held, called "the hole", keeps the depth it has unless the sentence gives another. A new hole ("there is a 30 mm hole now") goes right through, as before.

A writer who built none of this wrote ten unseen messages, and tried them with no model before any was asked of one. Five could not come out right. What they showed, in general:

- A damage moved from where it is ("20 mm towards the loaded end", "further from the clamped end", "10 mm in -x") is read from the place it has (`_by_shift`). Before, a step that left the words out worked the damage again at its old place with no word of it. A sentence that says the damage moved and gives no place that can be read is now asked where it is.
- While the page holds a worked damage, a statement about an impact or a delamination is planned. A question of theory is still answered from the reference pages (`readPartAsk`, `lib/part-chat.ts`).
- A new layup "in the same material" takes the walls' own material and ply thickness, where every ply has the same (`material_held`). Where there are two, or the sentence names one, nothing is chosen.
- A length in mil is read as thousandths of an inch in a part's sentence (`mils_in_inches`).

Then ten unseen messages were asked of the real model, once, five of them the writer's own that were left and five by a second writer. The mark was nine right and no wrong setup planned. **It was not met**: six were right, two were refused and two planned a wrong setup. The two demo sentences were right. What they showed, in general:

- A depth told by what is left sound ("all but the last 4 plies", "5 plies are still good", "leaving 1 mm of the laminate") was planned right through. It is now the rest of the wall, worked out from the plies the wall has (`_left_sound`, `_plies_deep`); a ply only partly sound counts as damaged, and the side of the sound plies is the side the damage is not on. Words that keep the damage from going right through and give no amount ask how deep it is (`NOT_ALL`).
- A new width whose words name neither the damage nor the patch ("make it 40 mm across") was taken as the damage's. It is asked, with how wide each is now, unless the words write what it was (`_whose`).
- A width told from the middle of the damage to its edge, or as a radius, is doubled (`_halves`). It was refused, or read as the whole width where the word hole stood beside it. The same for a patch. "Its middle" is not read as the middle of the wall.
- A layup told in words ("two plies at 45, four at 0 and two at 45") is read where every word is known and they have one meaning (`worded_layup.py`), and the plan writes it as a code. Where they have two, or the copy leaves out part of the list, the layup is asked. "Two plies at 45, four at 0 and two at 45" could also be read before as two plies at 45, which it no longer is.
- A partial damage whose side is not said again stays on its own side, and the plan says so.
- Tried here after it, with no model: a size told by how much it changes was read as the size itself ("10 mm wider" as 10 mm wide), or the damage was worked again unchanged ("twice as wide"). A change of the damage's width or of its depth in plies is worked out from the damage held, and any other such words, those of the patch too, ask for the new value (`_changes`).

These ten are spent: they show nothing more of messages not seen before, and a new set is needed for that.

Ten more unseen messages, by a writer who built none of this, were asked of the real model once. The mark was the same, and **it was not met** again: four were right, three asked a question that was not needed and three planned a wrong setup. In each wrong setup something the message said was left out with no word of it. So a plan is now held to its whole message in code, on every try, whatever the wording (`whole_message.py`):

- Every number. A length, or a count or a bare number among the damage's own words, that no step uses is asked about; any other, such as a load a question names, is named on the run's card as not used (`unused`). A size copied with no unit asks for the unit, and words for a depth that are not read ask for the depth; before, the old value was worked again.
- What the words keep. "Same ply thickness", "leave the layup alone" and "keep the patch as it is" are read (`keeps`). A new material's plies keep the thickness they have where the words say so, and anything else kept that the plan changes is asked about (`broken`).
- What a distance is measured from. Only an end or an edge of the part is measured from, and only the one the words name: a rivet row, a stiffener or a hole is asked about, whatever edge the step names, and so is "the clamped end" for an edge no support holds (`measured_from`, `_not_an_edge`). "The middle" of an edge or of half the wall is not the wall's middle.

Three questions that were not needed are gone:

- A size told against the one it has ("half again as wide", "20 % smaller", "5 mm wider on each side", "two more steps") is worked out from the damage or the patch held, the old size shown beside the new (`size_changes.py`). Growth on each side is counted twice.
- A depth told by which plies are cut ("plies 1 to 5", "down through the 7th ply") is read against the wall's own plies, counted from side A as the page lists them (`named_plies.py`). "Down to ply 7" asks whether ply 7 is cut.
- Some plies turned ("make the 90 degree plies 45", "swap the 0s and the 90s") is a layup step the server works out from the layup the wall has (`turned_plies`). Where the words fit plies at + and at - alike, which ones is asked.

A third check of ten more unseen messages, held to these rules, was not met either: two right, seven refused or asked needlessly and one wrong setup. Amendment 10 follows from it.

**Rejected.** Showing the damage's size and place to the model that lists the stages: it needs neither to choose, and they are the engineer's. Planning every stage of a damaged part with all the agents: each plan would carry every agent's words, which ADR-0206 amendment 11 took out. Reading "the hole" in code as the damage: with a drawn hole beside it, a wrong guess solves another problem than the one asked. Picking the agents again more than once: the second try is the stage's last.

**Not in it.** A drawn hole's size on a part that is not one of our designs still cannot be changed. An answer worked before a change stays in the chat, marked as before.

**Evidence.** `api/tests/test_orchestrator.py`, `api/tests/test_part_damage_plan.py`, `api/tests/test_worded_layup.py`, `api/tests/test_whole_message.py`, `tests/own-request.test.ts`, and the questions of `tests/assistant-questions/orchestrator.json` and `part-agent.json` that name this amendment.

## Amendment 10, 2026-12-31 (a change to a damaged part is stated in numbers with their working, and code checks the working; decided by the founder, 2026-12-31: "Go" on the brief)

**Found.** Three checks of ten unseen messages each were not met: six, four and two right. The model understood nearly all of them. It could only copy the message's words, and code then read the English: each new wording ("runs from 85 to 121 mm", "past the hole", "3.04 mm in total", "take two plies out") was one more rule missing, and each rule added for one set did not help the next.

**Options.**

1. **The model states the new value, how it follows and the words it comes from; code works it again and holds it to the message and the part (chosen).** The model does what it is good at, reading; code does what must not be wrong, the arithmetic and the check that nothing was made up or left out.
2. **More rules for reading English in code.** Rejected: that is what failed three times.
3. **The model states the new value alone.** Rejected: a wrong sum or a value of its own making would look like any other.
4. **A second model checks the first.** Rejected for now: it costs a second call each time, and it can share the first one's mistake.

**Decision.** While the page holds a damaged part, a change to its damage, its patch, or the plies or material of its wall is one step, `change_damaged` (`damage_form.py`). It takes the place of the `damage` step, and on a part of one wall of `layup`, `add_plies` and `change_material`, which copy words. The model is shown the part in numbers (`held_part`): the damage and its middle, each ply from side A, the wall's reach, its ends and edges, its drawn holes, the patch. It fills in, for each value that is new:

- what it is, the value it has now and its unit;
- the working, as plain arithmetic: `24 mm + 2 * 5 mm`, `(85 mm + 121 mm) / 2`, `16 - 5`, `3.04 mm / 16`;
- the words it comes from, and the end, edge or drawn hole a place is measured from.

Plies are a list of every ply of the wall as it then is, from side A: `3` or `1-8` as they were, `4=45` turned, `new 45` put in. A ply taken out is one the list does not name, so plies can be taken out, which no step could do before.

Code holds the form to the message and the part, and never reads a value out of the words:

- The words are in the message.
- Each number of a working is one the message writes, with its unit, or one the part has. Halves, doubles and the like are allowed, since words say them with no digit.
- The arithmetic is done again, with units, and gives the value stated.
- A value told by how much it changes is worked from the value it had. A place moved nearer to an end does get nearer to it, and one measured from an end starts there.
- Every number about the plies is answered for by the list: how many went in, came out or turned, at which angle, how many on each face.
- No number of the message is left over, and what the words keep is kept (`whole_message.py`, amendment 9).
- What the words say has changed and the form leaves out is refused.
- Words that plainly say another thing than the working send the form back (`damage_doubts.py`): a radius or a growth on every side taken once, the plies left sound taken as the ones cut, a move the wrong way, the other face, plies changed away from where the words put them. The words are looked at only to doubt the form.

One that fails is told to the model once. If it fails again, the engineer is asked about that one point. A number with no unit, a width that may be the damage's or the patch's, plies whose place is not said and a place measured from something the part does not have are asked at once. The card gives the new value, the one before and the working: "34 mm (24 mm before; 24 mm + 10 mm) across".

A question back may name the part's own holes, by size and place, and its plies by number, so it asks for the missing point alone ("the 10 mm hole at x = 50 mm or the 16 mm hole at x = 150 mm?"). Plies of the wall that change places are listed in their new order, and the words must say so.

**Tried.** 148 messages with an answer each are kept as tests (`tests/fixtures/part-page/damage-changes.json`), held to values worked by hand: the 35 of the unseen checks already scored, and 113 more. They show the code on answers as a model gives them, not what a model answers.

The run, its request, its answer and every other step are as before. A part's first damage, stated with none held, is still read by the `damage` step. The rules of amendment 9 that read a change of a held damage out of the words are taken out (`_changes`, `_by_shift` and their patterns); some of their words are still looked for, only to doubt a form that leaves a change out.

**Evidence.** `api/tests/test_damage_form.py`: each way a value can follow from another, the kinds of message the three checks missed, and wrong forms, which are refused or asked. The questions of `tests/assistant-questions/part-agent.json` that name this amendment. No solver file is changed.

**Not known.** Whether the real model fills the form in rightly on messages nobody here has seen. A small try and a sealed set of ten new messages, with the mark written before the run, are to show it. A form can be sound arithmetic on a wrong reading, such as a distance taken from a hole's middle that the engineer meant from its rim: the card shows the working for that reason.

**Wrong if** the sealed set is not met. Then this form stops here too, and the demonstration is given without such messages.

**Not in it.** A new kind of damage, a patch on both sides, the repair and scarf pages, and any solver.

## Amendment 11, 2027-01-02 (a doubt of the wording is a warning on the plan, and only what code can be sure of stops one; decided by the founder, 2027-01-02: "Go" on the brief)

**Found.** The fourth check of ten unseen messages was not met: four right, five not right on the safe side, one wrong setup. Ten messages already used had all come out right just before. The real model's saved answers were put through the code again, which is free. Of the six faults, four were the code spoiling a right answer: pi was "a number the message does not give", a depth of 5.03 plies was made 6, a material named in two pieces was "not named", and "the pair nearer the middle" was taken for a move of the damage. A fifth was the code's too: "7.5 mil a ply" reached the model as "0.0075 in a ply", which reads as a number with no unit, and the model asked for it. In the sixth, "1.25 in (38 mm)", the code was right to stop, and asked badly.

**Options.**

1. **A doubt that rests on reading a sentence warns; a check that rests on numbers stops (chosen).** Every check stays, and each does what it is good for.
2. **Mend each of the faults and keep every check a refusal.** Rejected: that is what was done after each of the four checks, and the next ten messages found new ones.
3. **Take the wording checks out.** Rejected: they find real slips, and the engineer who approves the plan can judge in a moment what code cannot.
4. **Give the doubt to the model for a second try first.** Rejected: on being doubted, the model gave up a right answer and asked.

**Decision.** Two kinds of check.

*These stop a plan.* A number that is in neither the message nor the part (pi and the millimetres of an inch are allowed); arithmetic that does not add up; a number of the message the plan does not use, or two sizes written for one thing that differ by more than 2 %, which are then set against each other in the question; a value, a unit, a side or a hole the message leaves open; what cannot be, such as damage off the wall or deeper than it. The model has one more try, or the engineer is asked at once where only they can know.

*These warn.* Words that may say a radius where the plan takes a width, by how much where it takes the new value, a move the other way, the other face, another end to measure from, plies left sound where it takes them as cut, plies changed elsewhere or in another order, a material written otherwise than in the library, something kept that the plan changes. The plan stands. The run's step carries `warnings`, a plain sentence each: what the message may say, and what this plan does. The card shows them right above Approve. Nothing is solved before the engineer approves, as before.

A material is taken with a warning only where every part of its name is in the message or is of the material the wall has: "keep the IM7 fibre but go to the BT250E-6 resin". One not named is refused.

A depth told as a length that lands within a tenth of a ply past a whole number of plies is that number, since a ply's thickness is known no better, and the line says so: "which is 5.03 plies and is taken as 5". This holds for a part's first damage too.

A question back that asks the unit of a number the message writes with its unit is refused once. A length in mil before a word such as "a" or "each" is written out as "inch".

**Price.** Of 28 wrong answers written by hand, amendment 10 sent back 21 and asked about 7. Now 19 are planned with a warning, and the engineer has to read it. A wrong setup still counts as wrong in every check, with a warning or without.

**Evidence.** `api/tests/test_damage_form.py` and `test_damage_doubts.py`: each check that stops and each that warns. `test_damage_changes_whole.py`: 158 messages, the ten of the fourth check with the real model's own answers among them (one of the ten, where the model had only asked, with an answer written here); a plan carries a warning only where the message is named as one that does. `tests/browser/part.spec.ts`: the warning on the card. No solver file is changed.

**Not known.** Whether it holds on messages nobody here has seen: these changes were made from the last ten. A new sealed ten, with the mark written before the run, is to show it. More than two needless warnings on ten right plans is a fault of its own, since a warning that is always there is not read.

**Wrong if** the sealed set is not met. Then typed changes to the damage and the plies of a worked part stay off the site.

**As checked, 2027-01-02.** The sealed set was asked once, and **it was not met**: nine of ten right, which is the count, and one wrong setup, where the mark allows none. One needless warning stood on a right plan. In the wrong setup the message gave two counts that cannot both hold for the wall; the model took one, and the code named the other only as "not used in this run". So, as said above, typed changes to the damage and the plies of a worked part stay off the site, and this work stops here unless the founder opens it again.
