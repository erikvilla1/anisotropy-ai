# ADR-0171: A sentence about any part is planned by the planner's one call into typed steps that fill its setup and solve it, on edge groups the server makes, and a service not available yet is answered in the server's words

- Status: Proposed; a question back on a setup not ready keeps the steps read, a step's line names no setup id, the solve says its basis in one line, and a change with no value is asked back once, since amendment 1; the layup design is available, planned as a design step in the solve's place, by [ADR-0174](ADR-0174-a-parts-layup-design-runs-as-a-job-like-its-solve-its-design-read-by-the-fea-packages-own-reader-before-it-starts-and-the-planner-plans-it-only-on-a-target-and-a-ply-limit-the-sentence-writes.md); the repair on one wall is available, planned as a repair step in the solve's place, by [ADR-0176](ADR-0176-a-repair-on-one-wall-of-a-part-runs-as-a-job-like-its-design-read-with-the-setup-by-the-fea-packages-own-reader-and-the-planner-plans-it-only-on-values-the-sentences-words-tie-to-what-they-are.md)
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("continue with the slices, deploy parallel agents, make no mistakes", on slices 4 to 7 of the general part agent; the order of the services is the founder's build order of 2026-12-03: the static check, then the layup design, then the repair) | Drafted by: Claude Code
- Related: [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the planner, amendment 3), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup and its check), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (the solve), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (guards and caps), [ADR-0120](ADR-0120-each-call-to-the-language-model-is-kept-as-a-row-with-who-asked-what-for-the-tokens-billed-and-their-cost-read-through-three-views.md) (cost rows), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0002](ADR-0002-si-units-inside-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `api/src/anisotropy_api/part_planner.py`, `api/src/anisotropy_api/part_services.py`, `api/src/anisotropy_api/main.py` (`/v1/part-plans`), `api/alembic/versions/0020_part_plans.py`, `tests/fixtures/part-agent/`, `tests/fixtures/planner/part-*.json`, `tests/assistant-questions/part-agent.json`, risk R-11
- Area: api, assistant

## Context

- Slices 1 to 3 of the general part agent read any part from a STEP file into a part map (ADR-0167), check a setup stated on it (`anisotropy.part-setup.v1`, ADR-0168) and solve it in CalculiX (ADR-0169). The setup is JSON: regions giving walls a layup from side A, supports on `{wall, edge}`, edge forces in N, pressures in kPa, the criterion. Nobody types that from a sentence.
- Slice 4 is the part agent: 4a runs the solve as a job (`POST /v1/part-solves`), 4b (this record) turns the engineer's sentence into the setup and the solve, 4c is the page.
- The planner (ADR-0144) already reads a sentence into checked typed steps for a coupon, a plate, a wing and a repair: one call to the model and one more with the reasons, the server's checks, a question asked back, one approval, every kind counted together against the day's 30 planned requests.
- A map names walls `W1`, `W2`, ... and edges by ids unique within a wall (`E1`, ...). An edge's id says nothing of where it is. The product's example wing has 9 walls and 36 edges, and two walls meeting along a seam each list an edge there.
- A map holds the names the customer's file gives (on the example wing, "Upper skin", "Rib 1"). They are the customer's words (R-11).
- The example wing's map lists as open which end is its root: the shape does not say.
- The founder named three services for the part agent on 2026-12-03, in the order they are built: the static check, the layup design, the repair. Only the static check exists (slice 3).

## Options considered

How a sentence becomes a setup:

1. **A free-running agent loop with tools**: the model calls a tool, reads its answer, and calls again until it judges the setup done. Pros: it can correct itself on the check's answer. Cons: calls and tokens unbounded per sentence; the model decides when it is done, and a solve could start with no approval; each tool's answer carries the map's numbers and names back to the model; a scripted model cannot stand in for it in tests. ADR-0144 rejected it for the coupon for the same reasons. Rejected.
2. **The planner's one call and its checks (chosen)**: one call, one more with the reasons, every step checked by the server, the changes made on a copy of the setup and checked by the setup's own check before the plan is kept, one approval. Pros: bounded cost, the contract and the plan card the other kinds have, tests with scripted answers. Cons: what one sentence asks must fit one plan; the model does not see the check's answer, so the server asks back when the setup is not ready.
3. **A fixed wizard of questions** (which layup, which edges, which load) with no model. Pros: no model, no cost. Cons: it does not read a sentence, and an engineer answers five questions for what one sentence says. Rejected.

How the model names the edges a support or a force goes on:

1. **Raw edges** (`W1.E4`): the model would choose among 36 ids by comparing their centres and lengths, and would list a seam twice. Rejected.
2. **Edge groups the server makes from the map (chosen)**: the part's ends along x, y and z (the edges whose middle lies at the part's lowest or highest coordinate there) and each wall's free edges, each with its words ("the end at y = 0 mm, an end of the span") and a seam counted once. Pros: a handful of groups in plain words; the model compares no number. Cons: an edge in no group (inside the part, a hole's edge) cannot be named yet.
3. **A click on the page**. Rejected for this slice: there is no page until 4c, and a sentence should plan on its own. It is the way to add an edge no group holds, later.

Numbers, units and the root:

- A unit converted by the model, or by fixed tables from the unit written beside the number: fixed tables (ADR-0002), and the model writes no number the sentence does not (ADR-0001).
- A root the shape does not show: guessed by the model, or asked back in the server's words before any model is asked: asked back.

## Decision

Option 2 with server-made edge groups, as kind `part` of the planner (ADR-0144 amendment 3).

- **Services** (`part_services.py`): `static_check` (available: the largest displacement, each wall's lowest strength ratio and the supports' reactions), `layup_design` (slice 5) and `repair` (slice 6), in the founder's order. The model names the service a sentence asks for, or none. One not available is answered in the catalog's fixed words, "Layup design is not available for a part yet. Available now: the static check, which gives ...", after one call, with no second (`Checked.final`).
- **What the model sees** (`part_view`): the sentence, the services, the part's kind, words and axes, each wall by id, role, shape, size, position, direction and side A, the edge groups, the directions 0 degrees may point, the library's ply materials (no core), the setup by ids and numbers, and the tools. Never a name: a wall's or a body's name the sentence writes whole is matched by the server (`names_in`), and the view says which walls those words name. The part's own words are dropped when a name is in them. The setup's check is given the map with every name taken out (`nameless`).
- **Tools**: `layup`, `hold`, `force`, `pressure`, `criterion`, `free`, `unload`, `solve`, `answer`; the server adds `check` before `solve`. Arguments: walls (or `all`), edge groups, the support's kind, material, layup, value and unit, direction, side, zero_degrees, criterion, question.
- **Checks before a plan is kept** (`check_part_plan`): only the tools, walls, groups, directions and materials on offer; a quote the sentence holds; one solve, changes before it, answers after it; a number the sentence writes, with the unit written beside it, converted by a fixed table (N, kN, lbf; kPa, Pa, MPa, psi; mm, in); a layup the sentence writes, read by a fixed reader (`read_layup`, the page's `parseLayup`); a support's kind, a force's direction, a pressure's side, the criterion and 0 degrees only as the sentence names them; a ply thickness the sentence gives, else the library's ply, else the plan is refused; a root or tip the sentence places, held to the step's edges; at most 12 steps; a solve that leaves out a change the sentence asks for is refused. The changes are made on a copy of the setup (`change_part_setup`, a pure function) and the setup they leave is checked by the setup's own check through the route's `LiveSolver`. An unknown wall, edge or material, a problem the check finds on what the plan made (a region, a support, a load, a wall it lays up, the criterion), and a change that takes nothing off refuse the plan. A setup left `incomplete` is kept for a plan that only adds to it; a plan with a solve on a setup not `ready` becomes a question in the check's words. An answer's question states no verdict.
- **0 degrees**: as the sentence names it, else the part's own rule: its first axis, and a flat wall that axis stands on more steeply than 45 degrees (a wing's rib) takes its own length, in a region of its own.
- **Root**: when the sentence says the root or the tip and the map leaves the root open, the server asks "Which end of the span is the root: the end at y = 0 mm, where W5 lies, or the end at y = 2000 mm, where W9 lies?" before any model is asked, unless the sentence places it (by its coordinate or a wall lying in it). Such a question does not count against the day's requests.
- **Routes**: `POST /v1/part-plans` (`{ask, part_map, setup}`, at most the part setup's 5,000,000 bytes, 413 past it; the map and setup checked first, 422 when the check refuses them); `GET /v1/part-plans/{id}`; `POST /v1/part-plans/{id}/approve` (`{part_map, setup, base}`; once; 409 when the plan is not proposed or the digest is stale; it makes the changes, checks the setup and answers the plan, the setup and its check); `POST /v1/part-plans/{id}/steps/{n}` for the solve, with the part-solve job the page started, and the answers. The plan's `base` is the digest of the map and the setup. A part's plan names no project (migration 0020). The run record keeps the sentence and the size and SHA-256 of the map and setup, never the map.

## As built (2026-12-03)

- `api/src/anisotropy_api/part_services.py`; `part_planner.py` (`read_offer`, `_edge_groups`, `part_view`, `names_in`, `part_schema`, `read_layup`, `check_part_plan`, `change_part_setup`, `root_of`, `root_question`, `make_part_plan`, `part_digest`); `assistant.py` (`PART_PLAN_SYSTEM`); `planner.py` (kind `part`, `Checked.final`, `material_reason`, `run_leaves_out`, `counted`); `records.py` (`fetch_part_plan`, `approve_part_plan`, `STALE_PART`, `edit_plan` writing the solve's job, `plans_since`); `schemas.py` (`PartPlanRequest`, `PartApproveRequest`, `PartApproveOutput`, `PartCheckOutput`, `PartStepReport`, the receipts); `main.py` (the four routes); `api/alembic/versions/0020_part_plans.py`.
- `tests/fixtures/part-agent/`: the maps of five public parts of the fea test library (the product's example wing, a plate with two holes, a solid tee, a surface panel, a surface stiffened skin), held to the reader's own by `fea/tests/test_part_map.py`.
- The example wing's groups, as the model sees them: `end-x-low` "the end at x = 3.7 mm" (the nose, one seam of W1 and W2, 2000 mm), `end-x-high` "the end at x = 426.5 mm" (the trailing edge), `end-y-low` "the end at y = 0 mm, an end of the span" (W1 to W5, 4 edges, 935.5 mm, W5 lying in it), `end-y-high` "the end at y = 2000 mm, an end of the span" (W9 lying in it). No free edges: every edge meets another wall.
- Differences from the brief: a pressure names the side it pushes on, and the sentence need not say it in those words (the line says which side, for the engineer to read before approving); a question the model asks back writes no number the sentence does not, so it cannot name an end by its coordinate; the approval's check runs on the map with no name, so its walls' names are null; the solve's job is written as the page reports it, not checked against slice 4a's jobs, which are not on this branch.

## Why (evidence)

- `cd api && uv run pytest -q tests/test_part_planner.py tests/test_part_plans_api.py tests/test_part_plan_questions.py`: 119 passed (2026-12-03), the setup's own check running in this process and behind the route's `LiveSolver`, a scripted model, no solver.
- The example wing's sentence "Put IM7/8552 [45/-45/0/90]s on every wall, clamp the root at y = 0, put 0.5 kPa on the lower skin pushing on its outer side and run the static check" is planned as a layup (W1 to W4 along the span, W5 to W9 each along its own length), a clamp of the four root edges, 0.5 kPa on W2 and the check and the solve; the setup it leaves is `ready` by the setup's own check (`tests/fixtures/planner/part-plan-proposed.json`, `part-approve.json`). The model's view of it, about 9.5 KB, holds no name but the sentence's "lower skin".
- The bank's 13 questions come out as it says with a model scripted to answer them (`api/tests/test_part_plan_questions.py`); `npx tsx --test tests/assistant-questions.test.ts`: 33 pass.
- No evidence yet of a real model on these questions, nor of a customer's part.

## Consequences

- A sentence on any part read from a STEP file plans its setup and a static check for approval, with the coupon's guards: nothing is computed in the API (ADR-0001), the model writes no number the sentence does not, and every word about availability and every question asked back on a root or a setup not ready is the server's.
- An edge in no group (an edge inside the part, a hole's edge, the end of one wall that is not an end of the part) cannot be planned on yet; such a sentence is refused or asked back. A click on the page, in 4c or later, would add one.
- The page carries the solve (`POST /v1/part-solves`, slice 4a) and reports it with its job. With 4a joined, the job named must be the requester's own part solve (404 otherwise, as its own route answers), and the solve is reported done only once its job has ended done (409 before): `api/tests/test_part_plans_api.py`.
- Slice 4a may add a migration numbered 0020 too; whichever lands second takes 0021.
- The layup design and the repair are answered as not available until slices 5 and 6 build them; the catalog's `available` and the words follow from one line each.

## How we will know it was wrong

- The real-model check of `part-agent` (once the page of 4c asks it) fails more than 2 of its 13 questions for a cause in the planner's checks or its groups.
- On customers' parts, more than one sentence in four is refused or asked back because no edge group holds the edges the engineer means: the groups are too coarse, and the click comes first.
- An engineer approves a part's plan and finds its solve was of another end, side or direction than the sentence said.

## Amendment 1, 2026-12-04 (what the first real-model check found; not yet confirmed by the founder)

**Context.** The first real-model Assistant check of the `part-agent` bank (run 47226619654, 2026-12-03, $0.20) held 11 of its 15 questions, with 4 weak and none failing. Every number was right. The four fell short in what the engineer reads:
- "Put IM7/8552 [45/-45/0/90]s on evry wall, clamp the root at y = 0 and run the static chek" (criteria 3 and 5). The server rightly asked back for a load, but `check_part_plan` dropped the steps it had read, so the layup and the clamp left the card, and no line said the basis.
- "make the skins a bit thicker" (criteria 2 and 8). The card said "No plan for that", with the sentence "not something you can set here yet". The system words allowed a question only on a root or on words that fit two walls ("otherwise the question is null"), so the model listed the sentence as not offered.
- The full wing sentence (criterion 8). Its step lines carried the setup's ids: "(R1, R2)", "(S1)", "(L1)", and on a setup that held some, "R3 goes; R1 keeps the rest".
- "... pull the end at x = 200 with 450 lbf, then solve" (criterion 7). The plan said nothing of what the solve does not establish.

**Options.**
- Mark the four as known gaps, or loosen the bank: rejected. Each cause is in our own words.
- The question back on a setup not ready:
  - the steps read written into the question's words: rejected, one long sentence where the card lists lines, and the question is the check's;
  - a new field on the plan for what was read: rejected, a change of the contract every kind shares, for what the steps already hold;
  - the question keeps the steps read as its `steps`: chosen. A question is never approved (409) and takes no step report (409), and its answer plans the whole sentence again.
- The ids: dropped from the step altogether, rejected, since the tree and a reaction's answer name them after the approval; kept in the step's change, out of its line: chosen.
- The basis: the step's note, rejected, since a note is a step's outcome once it has one; a paragraph under the plan, rejected as too long; one line after the solve's own: chosen.
- A change with no value: a question in the server's fixed words, rejected, since the server cannot tell which value from a sentence the model lists as not offered; the model allowed to ask once for that value, held by the rules of any question back (short, no number the sentence does not write, deciding nothing): chosen.

**Decision.**
- **A question back keeps what was read.** `check_part_plan` makes the plan's steps before it asks back on a setup not ready, and keeps them beside the question. `planner.plan_with` answers a question with the steps its check kept: none for a coupon's, a plate's, a wing's, a repair's or a draft's, nor for a question the model asks. The steps stay `planned`.
- **No setup id in a line.** A change that takes the place of one in the setup ends its line in plain words: "it replaces the layup there before" (the support, the force, the pressure). The ids each change makes, empties or takes a part of stay in the step's change as `effect`. `changes_of` leaves `effect` out, and the approval makes the ids again on the same setup (the plan's `base`).
- **The solve's basis.** The solve's line is followed by its basis in two short sentences: "Checked by the <criterion> criterion at the first ply to fail, not the part's ultimate strength. Static and linear only: no buckling, large displacement or mesh study" (`solve_line`; one run-on line until the reruns below). The criterion is the one the setup's check says the solve takes, stated or the engine's default. The words are the results card's (`resultWords`, `lib/part-page.ts`) and what ADR-0169 leaves out.
- **A change with no value.** `PART_PLAN_SYSTEM`: when the sentence asks for a change and writes no value it takes, such as a layup made thicker or thinner with no layup written, the model plans nothing and asks one short question for that value, never choosing one; choosing a layup for the loads is the layup design service. A layup is what is asked for: the layup step takes a whole layup, and no tool of a part adds plies.

**Evidence.**
- The run's report: job log of run 47226619654 (its judge's lines for the four weak answers).
- `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_part*.py tests/test_assistant*.py`: 225 passed, 3 skipped (2026-12-04). New tests: a line with no setup id and its ids in `effect`; "it replaces the layup there before" on the wing set up by an approval; the solve's basis by Tsai-Hill, by a criterion the setup holds and by the default; the steps read beside the question (`test_part_planner.py`); a question with its steps that is neither approved nor reported (`test_part_plans_api.py`, writing `tests/fixtures/planner/part-plan-not-ready.json`).
- `uv run pytest -q tests/test_planner*.py tests/test_draft.py tests/test_repairs_api.py` with the database: 205 passed, 1 skipped, so the other kinds' questions are unchanged.
- `uv run --project api python scripts/assistant-live.py --features part-agent --dry-run` (no key, a scratch store): "16 questions for the API's readers ... 15 of the readers' first requests are not stored yet, about $0.30 on the high side". Compared with the base commit's, every first request of the bank's 14 questions a model reads changed (the system words), and one is new; "clamp the root and solve" still asks no model.
- The rerun on these words (run 47234331867, 2026-12-04, $0.23): 16 asked, 11 held, 4 weak, 1 failed. The typo question and "make the skins a bit thicker" now hold. The failure was the bank's own judge text (below), not the plan.

**After the rerun.** The judge's remaining weak answers were about what the engineer reads, again:
- The wing sentence and its "lowest strength ratio" twin (criteria 2 and 5): the line said "W2, side A" and never that this is the sentence's lower skin and its outer side; "W1 to W9" were not explained.
- "clamp the root at y = 0 and push the tip up with 1 kN" (criterion 2): no line said that up was read as +z.
- The 450 lbf pull (criterion 8): the solve's line packed its basis into one run-on sentence.

**Decision after the rerun.**
- **Walls in the sentence's words.** When one name the sentence writes names exactly the step's walls, the line gives those words beside the ids: "the lower skin (W2)" (`_walls_words`). Every wall of a part of more than one is "all 9 walls (W1 to W9)". Otherwise the ids alone, as before. Only the sentence's words are ever written (R-11).
- **A side by its face.** A pressure's side is followed by the face the map says it is, when it says the same for every wall of the step: "side A (the outer side)", "side B (the inner side)" of a curved wall, "side B (facing -z)" of a flat one (`_side_words`).
- **A force's sense in the sentence's word.** "up (+z)" or "down (-z)" when the sentence says so, "pulling (+x)" or "pushing (-x)" on an end along that axis when the checks above hold the force to it; otherwise "along +x" (`_sense_words`).
- **The basis in two sentences**, as above.
- **A solve that changes nothing says so.** A plan with no setup step before its solve ("solve it" on a part already set up) begins the solve's line "Solve the part as it is set up, changing nothing:" (`solve_line(check, changed=False)`).
- Options rejected: the role from the map beside each id (a name or role the sentence does not write would reach the line, against R-11, and lengthen every line); and leaving the weak answers, which do not block a merge, when each fix is a few words of the server's own.

**Evidence after the rerun.**
- `cd api && TEST_DATABASE_URL=... uv run pytest -q tests/test_part*.py tests/test_assistant*.py`: 229 passed (2026-12-04). New test `test_a_lines_walls_sides_and_sense_are_said_in_the_sentences_words_beside_the_ids`: up (+z); a flat wall's side B facing -z; a suction on the upper skin's outer side said as a pressure on its inner side; a name that is not every wall of the step leaves the ids; faces that differ are not said; only the name the sentence writes reaches a line.
- `uv run pytest -q tests/test_planner*.py tests/test_draft.py tests/test_repairs_api.py`: 206 passed, so the other kinds' lines are unchanged.
- The second rerun (run 47237262158, on 297d18f, $0.00 with 23 answers from the store): 16 asked, 14 held, 1 weak, 1 failed. "solve it" on the panel failed for the first time once its basis line changed: the judge wanted the line to say plainly that the setup is solved as it stands, with nothing changed. The wing sentence was weak on criterion 7, what the results are not. Both are answered above: the line of a solve that changes nothing, and "not the part's ultimate strength" in the basis. `test_the_solve_says_its_basis_by_the_criterion_the_setup_is_checked_by` checks both; API part and assistant tests 229 passed.
- A real-model run of these lines: no evidence yet.

## Amendment 2, 2026-12-04 (what the first run on the live site found: a question back may name the ends on offer, and the other end is planned; not yet confirmed by the founder)

**Context.** The part's whole flow was run on the live site for the first time on 2026-12-04, with the page's example part (ADR-0172 amendment 4): read, planned, solved (5.58 mm at most, as here), its layup designed and applied, a repair on its web worked. Three faults:
1. "clamp the end at x = 0, 200 N down on the other end, solve" was answered "No plan for that: the question back writes 400, which the sentence does not". The model had asked a fair question (which way is down, on the end at x = 400 mm), naming the end by the coordinate the server offered it; `asked_back_reason` read the question against the sentence alone. `test_part_planner.py` pinned that refusal ("Which end: the end at x = 0 mm or the end at x = 200 mm?"), so "clamp one end" could never be asked back usefully.
2. A repair the fea package's reader refused (a bondline thicker than a ply) showed "The repair cannot be worked on this setup." without the reason: the reason began "The engine cannot make this repair", and the page shows no sentence with that word (`BANNED_TERMS`).
3. The same 422's `state` was `2`, not `"repair refused"`: `main.py` named a tool's exit code `REPAIR_REFUSED` further down, which replaced the state's value at import. Its test compared the answer with the same name, so it passed.

**Options.**
1. Keep the guard, and tell the model never to write a coordinate. Rejected: a question of which end cannot be asked without naming the ends, and a rule in a prompt is not a guarantee.
2. A question back may write any number of the part map. Rejected: wider than needed; a wall's area or a count is no part of asking which place is meant.
3. A question back may write a number the offered edge groups' own words write, beside the sentence's (chosen): `_opened(raw, sentence, places)`, the part planner passing every group's words ("the end at x = 400 mm"). The numbers are the file's, read by the server and already offered; a number neither the sentence nor those words write is refused as before. A coupon's, a wing's and a repair's questions are unchanged.

**Decision.** Option 3. The planner's instructions also say that after one end is named, the other end, the opposite end or the far end is the group at the other side of the same axis, planned and not asked. The repair's two refusals begin "This repair cannot be made" and "This repair cannot be worked by hand" (`part_repair.py`), so the page shows the reason; the 422's state is `PART_REPAIR_REFUSED`, and its tests compare it with the words themselves. The founder has not confirmed it.

**Evidence.** `cd api && uv run pytest -q tests/test_part_planner.py tests/test_part_plan_questions.py tests/test_assistant_questions.py tests/test_part_repairs_api.py`: passed, 2026-12-04 (the pinned refusal now of a coordinate no group has, a new test of a question naming both ends, two bank questions). `cd fea && uv run pytest -q tests/test_part_repair.py`: 56 passed. The live run: the solve job on the hosted tier ended in under 40 s for 2,072 elements with its three checks passed; the repair with a 0.15 mm bondline answered 39.56 N/mm at the site against an elastic limit load of 281.3 N/mm. Whether the model now plans "the other end" without asking is UNVERIFIED until the real-model check asks the bank's new question.

