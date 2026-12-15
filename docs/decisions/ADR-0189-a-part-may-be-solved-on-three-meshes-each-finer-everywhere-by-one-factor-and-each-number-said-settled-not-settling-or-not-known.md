# ADR-0189: A part may be solved on three meshes, each finer everywhere by one factor, and each number said settled, not settling or not known

- Status: Proposed; slice F2b of the FEA agent (mesh control), the solve's side
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent's order: partitions, then mesh control, "refine locally, seed an edge, read mesh quality, run a mesh study"; "the agents need to be able to recreate the model") | Drafted by: Claude Code
- Related: [ADR-0188](ADR-0188-a-setup-may-make-the-mesh-finer-along-an-edge-a-hole-or-a-piece-alone-by-a-size-field-the-rest-keeping-the-solves-size.md) (local refinement), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (singular points), ADR-0169 amendment 6 (the holes' rings and their study), ADR-0030 amendment 13 (the coupon's settling rule)
- Area: fea

## Context

- An analyst asked whether a result can be trusted runs a mesh study: the same model on finer meshes, to see whether the numbers stop moving. Abaqus and Ansys leave it to the analyst; the FEA deep dive names it in F2.
- The part solve has one study already: a flat sheet loaded in its plane refines the rings round its holes until the stress there settles (`part_hole_study.settle`). It does not touch a part solved as shells, the most common part, nor any number but the ratio beside a hole.
- The real-model check of PR #456 found the agent unable to say whether 64 elements round a hole are enough beyond the reading's rule: "the judge wants what a convergence check would show".

## Options considered

- Refine the holes' rings alone, as `settle` does. Rejected for a general study: a peak away from a hole (a clamped edge's end, a joint) would not move.
- Refine the element size everywhere and keep the rings' count. Rejected: the holes would stay at 64 while the rest shrinks, a study of the rest only.
- Shrink the whole mesh by one factor, the element size over 1.5 and the elements round each hole times 1.5, three meshes, each number judged by the coupon's rule, one rule in one place.

## Decision

- `part_mesh_study.study` solves the part on its own mesh (`part_solve.solve`, the same arguments), then at the size over `RATIO` (1.5, `hole_study.RATIO`) with `round_a_hole` times it, then once more: `MESHES` = 3, the fewest the rule estimates from. A refinement the setup states (ADR-0188) is kept.
- Two numbers are followed: the lowest strength ratio (and its wall) and the largest displacement. `followed` judges each by `hole_study.estimate` with the element sizes, settled by `hole_study.settled` (one way, the error left under 0.5 %).
- A number that has not settled and whose steps grow, or shrink at an observed order under `SLOW_ORDER` = 1 (half the elements' formal order of 2), is `singular`: said not settling, "as a value at a singular point does, where the mesh decides the value, not the part". A stress at a singular point grows as h to a power under one, so its steps shrink at that power or grow.
- The study stops where the next mesh's estimate passes the solve's ceiling (`most_elements_for`, 30,000 where none is stated), where a mesh passes it once made, or where the mesher refuses; with fewer than three meshes nothing is estimated and the sentence says so.
- On CalculiX's expanded shells (S8R; not a flat sheet solved as one layer in its plane, CPS8R), a finest element smaller than the thickest laminate is said to move the answer for the shells' reason as well (`shells_may_differ`; ADR-0169 amendment 5).
- The study answers `anisotropy.part-mesh-study.v1`: each mesh (size, count round a hole, elements, both numbers, seconds), each number's series and estimate, `settled`, `at_the_limit`, `refused`, `most`, and one sentence. The last solve is returned beside it.
- A part job whose request asks for a study (`"mesh_study": true`, `part_job.study_asked`) runs it in place of the holes' own study (the `study` stage, `STAGES`); the answer is the finest mesh's with the study as `mesh_study`, and the outcome's summary counts the meshes and says whether they settled.
- The standing (ADR-0186 amendment 1) reads a study when the result has one (`part_standing.study_check`): `mesh study` passes when every number settled, warns on the governing wall when the ratio did not (naming each number and why), warns when fewer than three meshes were solved, and counts among `unsettled`.
- Not in this slice: the route's field and the tool the FEA agent asks it through, and the exam's questions (F2b-ii, amendment 1). Nothing customer-visible changes.

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_part_mesh_study.py tests/test_part_job.py tests/test_part_standing.py`: 7, 16 and 20 passed (2026-12-08); the job's test solves the skin panel at 8, 5.33 and 3.56 mm through the job's own command line. Stand-ins of known forms: 2 + 0.001 h^2 settles at order 2; 2 h^0.5 is said not settling at order 0.5 while the displacement beside it settles; steps that grow are said not settling; a ceiling of 4,000 stops after one mesh; a mesher's refusal stops after two in its own words; the expanded shells' note appears only on CalculiX.
- The real skin panel, [0/90]2s, clamped at x = 0 and pulled 2000 N, on 2.8, 1.867 and 1.244 mm (4,360, 8,114, 15,366 elements, 17.5 s): the displacement reads 0.04847, 0.04848, 0.04848 mm and settles at order 2.01 (0.0064 % left); the lowest strength ratio reads 6.232, 6.169, 6.12 at order 0.61 and is said not settling: the clamped edge's ends, which ADR-0186's singular point rule names. Pushed down 200 N at one point instead (60.8 s), the displacement settles and the ratio turns back (0.7328, 0.7286, 0.7336).

## Consequences

- The agent can answer "is this mesh good enough" with a measured series, not a rule of thumb, once F2b-ii gives it the tool.
- Three solves cost about three to four times one: the skin panel's study took 17.5 s pulled and 61 s with a point force on the hosted ceiling's scale.
- A strength ratio at a clamped edge's end will usually be said not settling, which is the truth of a linear model there; the answer elsewhere is read from the walls' own values, as ADR-0186 says.

## How we will know it was wrong

- A number said settled whose next finer mesh moves it by more than the estimate (watch it as the coupon's `watch` does, when a fourth mesh is solved).
- A number said singular where no singular point is (a smooth peak that closes slowly): the order floor of 1 would then be too high.

## Amendment 1, 2026-12-08 (the FEA agent asks for a study through its own tool; slice F2b-ii; not yet confirmed by the founder)

**Context.** The study could only be run by a part job whose request said so; the route took no such field and the agent had no tool for it. The real-model check of ADR-0188 amendment 1 found the agent stating a hole's 64 elements as if they proved the stress settled: the mesh the reading reads is the solve's sizing rule, not a check.

**Options.**
- A field on the reading's route that runs the study. Rejected: the reading reads, it does not solve; a study takes three solves.
- A new route and service for studies. Rejected: a study is a solve with two more meshes, followed by the same job id; a new service would be one more thing the page could offer.
- A field on the solve's route (`mesh_study`) and an MCP tool that sets it, followed by `part_job` as any solve is.

**Decision.**
- `PartSolveRequest` and its receipt carry `mesh_study` (false unless asked); a design or a repair on a part is not sent it and does not keep it (both now stand on `PartJobRequest` and `PartJobReceipt`, what every job on a part is sent and keeps); `start_part_solve` puts `"mesh_study": true` in the job's request, which `part_job.study_asked` reads.
- The part tools (ADR-0183) gain `study_part_mesh`: a run started on `/v1/part-solves` with the solve's body and `mesh_study` true, under the solve's `static_check` service; `solve_part` stays the service's starter, so the page and its planner offer nothing new.
- Rule 33 of the MCP server's instructions names the tool, says a study is followed as a solve, and says the reading's mesh is the solve's sizing rule, not a check: whether a value has settled is said by a mesh study, offered when asked whether a mesh is fine enough, and answered in its `mesh_study` words, each number settled, not settling or not known.
- The FEA exam gains two questions: asked whether the stress has settled, the agent starts `study_part_mesh`; following that run, it says the mesh study's line and each number's words (`tests/fixtures/part-page/part-study-running.json` and `part-study-done.json`, written by the API's own test from a real study of a public panel).
- The standing's `mesh study` line joins its parts with "; ".

**Why (evidence).** `cd api && uv run pytest -q tests/test_specialists.py tests/test_part_tools.py tests/test_tool_list*.py tests/test_part_solves_api.py`: 92 passed; `scripts/export-tool-list.py --check` and `export-part-tools.py --check`: current; `cd mcp-server && uv run pytest -q`: 242 passed; `npm test`: 918 passed (2026-12-08). The fixtures' study: the displacement reads 0.04847, 0.04848, 0.04848 and settles; the strength ratio is said not settling.

**Consequences.** The agent can answer "is the mesh fine enough" with three solves' numbers. Nothing customer-visible changes: the page planner offers no study.

## Amendment 2, 2026-12-09 (how far each value can be trusted, from the part planner; asked of the FEA agent thread after a plate exam)

- Status: Proposed; needs the founder's yes (the part planner and the part page change)
- Context: an engineer asks "how far can I trust each of these values". The study followed only the lowest strength ratio and the largest displacement, and the part planner had no way to ask for it, so the planner's model marked the ask not offered. The benchmark runner of the plate page is building the same answer there, and the two pages agreed one shape for it.
- Decision:
  - `part_mesh_study` follows every value a point read gives on every mesh (`point_values`, `point_numbers`): how far the point moves, and at each height asked (ADR-0198 amendment 4) each ply's sigma_x, sigma_y and tau_xy in the wall's directions and the transverse shear. Each is judged by the rule the two numbers are (`followed_values`). A stress under 1 % of the largest read at its height (`SMALL`) is given and not judged. Every number, the two included, has one shape: `name`, `where`, `unit`, `values`, `estimate`, `settled`, `singular`, `left`, `small` and `says`. These are the study's `numbers` and `read`.
  - Beside the mesh the study gives `model` (`model_limits`): what the model leaves out, each `{kind: "theory limit" | "second solver", says, share or difference}`. The kinds are the transverse shear's estimate where a point read gives it, and the second solver's check where it ran.
  - The part planner offers `study` in place of the solve when the sentence asks how far its values can be trusted, whether the mesh is fine enough, or for a mesh or convergence study. Its step is the page's solve with `mesh_study`, and its line says the three meshes. The page posts the solve with `mesh_study` and answers a question of trust value by value from it, then gives what the model leaves out.
- Why: `cd fea && uv run --extra mesh pytest -q tests/test_part_mesh_study.py` (8 passed); `cd api && uv run pytest -q tests/test_part_planner.py tests/test_part_plan_questions.py`; `npx tsx --test tests/part-page.test.ts` (2026-12-09).
  - On a stand-in solve whose point values are known forms of the element size, a stress closing at second order settles with order 2, and one growing as h^0.5 is said not settling. A stress under 1 % beside the others at its height is not judged. The transverse shear's limit and the second solver's difference are listed apart. The study's sentence counts how many of the values read have settled.
- Consequences: one run answers both "what are the stresses there" and "how far can I trust them", each value with its own verdict. Model-form error is said in words, never put into a number. The study takes three solves, the finest about 5 times the first's elements.

## Amendment 3, 2026-12-11 (a narrow wall's rows are made finer with the size)

- Status: Proposed; a fix of the study, to merge on green (it says less is settled, never more)
- Context: the Verification agent's exam of 2026-12-11 (FINDINGS part 2, "a point read beside a held edge called settled while far off"): a made-up plate 200 by 100 mm clamped all round under 20 kPa, studied from 25 mm, read a point 2 mm inside a long edge as 0.005503, 0.00545 and 0.005428 mm and said it settled with 0.41 % left, where the same model at its own fine size reads 0.00295 mm (84 % lower). On our shell a wall narrower than `ACROSS_OURS` elements of the size is laid in rows across its narrowest span (ADR-0182 amendment 9), and the study made only the size smaller: the plate's 22 rows of 4.5 mm stayed on all three meshes (176, 264, 396 elements), the point sat inside the first row beside the clamp on each, and the rows, not the part, set its value. The study's meshes were not finer everywhere, as the record says they are.
- Options: (1) ask each mesh for the first's rows times the ratio, as the displacement's own study does (`part_settle.rows_at`, ADR-0182 amendment 10), and count the rows' elements in the ceiling's estimate. Chosen: it is what the study claims to do, and it holds for any value read anywhere. (2) Refuse "settled" for a point within one element of a held edge on the coarsest mesh. Not taken on its own: it would hide the cause (any value in a narrow wall, anywhere across it, was refined along one direction only) and would still call a value settled that only the rows held.
- Decision: option 1. `study` reads the rows the first solve laid (`model.across`) and asks the k-th mesh for that times `RATIO`^k, to whole rows; a part laid in no rows is asked for none, as before.
- Why: `cd fea && uv run pytest -q tests/test_part_mesh_study.py` (2026-12-11, 11 passed). On a stand-in the rows asked are 21, 32 and 47. On a made-up cross-ply plate 120 by 40 mm clamped all round under 20 kPa, studied from 20 mm with a point 1.5 mm inside a long edge and one at the middle, the meshes hold 132, 320 and 672 elements (they held 132, 220 and 308), and each value's last reading lies within the error the study states left of the same model's answer at 0.625 mm; before, the point beside the edge read 6 % above it with 1.3 % said to be left. The exam's plate now reads 0.005503, 0.004063 and 0.002937 mm and is not said settled.
- Consequences: a study of a part with narrow walls takes more elements, its finest about 1.5^4 = 5 times its first's, as a part with none already did, so its ceiling stops it sooner. The words for a series closing slower than order 1 still call it a singular point's; for a point near a held edge that is the mesh still far from the value, which the words could say better.

## Amendment 4, 2026-12-13 (the check of the stress at the holes on a study's refined rings is judged by the study)

- Status: Proposed; a fix of what the answer says, to merge on green (it says a hole's ratio is known only where the study's own series settled)
- Context: the second practice re-score (2026-12-13, FINDINGS row 215): an inspection plate with holes, asked for a mesh study, said "Every value followed has settled over 3 meshes" and, beside it, "144 elements round a hole are not measured for the stress beside it, so the strength ratio of W1 is not known from this mesh". The study refines the rings round each hole with the rest of the mesh (64, 96 and 144 round), and the check of one mesh (`part_solve.hole_peaks`, ADR-0169 amendment 6) knows only how closely `ROUND_A_HOLE` (64) elements read a peak, so on the study's last mesh it called the count unmeasured. The page showed both, then the ratio: a contradiction to the reader.
- Options: (1) measure the peak each count round a hole reads, so the one-mesh check knows 96 and 144: rejected for now, a measuring job of its own, and the study already measures the answer on this very part. (2) Chosen: where the study followed the part's lowest strength ratio on a wall the check names, over its three meshes, that series judges the check, as the holes' own study (`part_hole_study`) puts its check in place of the one mesh's.
- Decision: `part_mesh_study.holes_by_study` changes the last solve's check of the stress at the holes after the study: where the followed lowest ratio lies on a wall the check names and it settled, that wall holds; where it did not settle, the wall stays not known and the check says the study did not settle it; a wall the check names whose ratio the study did not follow (the part's lowest lies elsewhere) stays not known, said so. The check keeps its peaks and gains `by_study`. A check that held, a study of fewer than three meshes, or one that followed no ratio leave the check as it was.
- Why: `cd fea && uv run pytest -q tests/test_part_mesh_study.py` (2026-12-13, 13 passed): on the stand-in study, a check that called 144 round not measured holds after a settled series and says the counts and that it settled; a ratio growing as a singular point's keeps it not known with the reason; a check on another wall than the one followed is left as it was.
- Consequences: a study's answer no longer says a settled ratio beside a hole is unknown. The one-mesh check is unchanged for a solve with no study.

## Amendment 5, 2026-12-15 (a study planned with no answer step still answers how far the values can be trusted)

- Status: Proposed; a fix of the plan, to merge on green (it adds the answer the sentence asked for, never a change or a run)
- Context: the real-model Assistant check of 2026-12-15 asked the part planner to "solve and tell me how far the values can be trusted". It planned the study in place of the solve, as amendment 2 says, but no answer step. The engineer would have got the study's numbers and no answer to the question they asked. The same ask worded in the first person had kept its answer step on earlier runs, so the model's choice is not reliable.
- Options: (0) add the answer to every study: rejected, a verification round plans a study by name and reads its solve itself, asking nothing; (1) tell the planner in its instructions that a request such as "tell me" is a question too: rejected on its own, because it is a sentence and not a check, and it changes the cached instructions of every part plan; (2) refuse a study with no answer step and ask the planner again: rejected, because it spends a second call on something the server can write itself; (3) the server adds the answer after the study when the plan asks no question of the result. Chosen.
- Decision: `part_planner.check_part_plan` adds one answer step, "How far can I trust the values?", after a study's solve when the plan holds no answer step and the sentence asks how far its values can be trusted (`TRUST_ASKED`: the page's own words for that question in `lib/trust-answer.ts`, less those that only name a study or a convergence). A study asked for by name, as a verification round's step is ("Run a mesh study of the part"), gets no answer. Its quote is the study's quote. A plan that asks its own question keeps only its own, so a study asked beside another question is not given a second answer. Nothing else in the plan changes.
- Why: `cd api && uv run pytest -q tests/test_part_planner.py tests/test_part_plan_questions.py tests/test_verification_stage.py` (2026-12-15, passed): a made-up panel asked "say how reliable the numbers are" with a study and no answer gets the answer after the study; with its own answer step, it keeps that one only; asked to "run a mesh study", it gets none, and a verification round's study stays check and solve. Without the change, the new test fails.
- Consequences: a study's plan always ends with an answer of how far its values can be trusted, which the part page's reader already answers from the study.

