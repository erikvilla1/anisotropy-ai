# ADR-0185: Each agent the API asks a model through is a folder of files, its instructions and tools in a specialist.md read by one harness, narrowing the one tool list and never adding to it

- Status: Proposed; slice 2a (today's five planners moved into files, no change in what a model is given); planners made of agents by work since amendment 1; Layup, Repair and CAD agents, planners in their own folder, amendment 2; Composite and Optimization read-only, amendment 3; a plan's row names its planner, agents and versions, amendment 4; the bonded joint's planner a file, its tools in the one tool list, amendment 5
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 ("as long as no mistakes happen and it works perfectly start it now the plan [...] if slice 1 and 2 can do the parallel building yes start now", on building the orchestrator and agents plan, slice 2: agents as files) | Drafted by: Claude Code
- Related: [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list an agent names its tools from), [ADR-0047](ADR-0047-a-read-only-peer-review-subagent-for-generated-documents.md) (our development agents as files, the shape followed), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the coupon's, plate's, wing's and repair's planners), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (the part planner), [ADR-0163](ADR-0163-a-first-draft-of-a-part-is-made-from-one-sentence-the-model-picks-a-template-and-writes-its-sizes-as-typed-shape-changes-the-cad-page-shows-them-and-apply-sends-the-part-and-the-rest-of-the-sentence-to-fea.md) (the first draft), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the question banks), [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md) (the voice rule), [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md) (the deployment's model), [ADR-0003](ADR-0003-reject-invalid-input.md), `api/specialists/`, `api/src/anisotropy_api/specialists.py`, `api/tests/test_specialists.py`, `tests/fixtures/specialists/words.json`, `api/tests/plan_requests.py`, `scripts/compare-plan-requests.py`, `scripts/assistant-questions-check.mjs`
- Area: api, assistant

## Context

- The API asks a model to plan through five planners: the coupon's and plate's (`planner.py`), the wing's and the repair's (`planner_kinds.py`), the part's (`part_planner.py`) and the first draft's (`draft.py`). Their instructions were Python strings in `assistant.py` (`PLAN_SYSTEM`, `WING_PLAN_SYSTEM`, `REPAIR_PLAN_SYSTEM`, `PART_PLAN_SYSTEM`, `DRAFT_SYSTEM`, with the shared `PLAN_STEPS`, `VOICE` and `DECIDES`), and their tool lists were tuples in each planner module (plan/agents at 61bdeb0).
- The founder's plan (orchestrator and agents, section 6; slice 2 of section 8) asks for each agent to be files: `api/specialists/<name>/specialist.md` with a front matter (name, shown as, model, effort, its tools, skills), `skills/` and `bank.json`, the same shape as our development agents (`docs/agents/subagents`, ADR-0047); readable without Python; a file may narrow the guards, never loosen them, and a test fails when a file lists a tool not in the one list; each run record names the agent and its file version. Step 2a moves today's planners with no change in behaviour; step 2b then regroups them by work (FEA, Layup, CAD, Repair; Composite and Optimization read-only), one agent at a time, each proved on its bank.
- Slice 1 (ADR-0183) made every planner step a record of one tool list, with the doors that show it and the kinds of project it fits.

## Options considered

1. Keep the instructions in Python and add a manifest of names beside them: no file a person can read as the agent; rejected.
2. One file per agent holding its whole instructions, the shared voice words copied into each: five copies of the voice rule that can drift; rejected.
3. One file per agent for its own words, the words several agents share in `api/specialists/rules/`, named in the front matter and added after its own; chosen. `assistant.py`'s other writers read the same voice and verdict rules, so the words exist once.
4. Front matter lists `reads`, `changes` and `runs` apart, as the plan's draft did: the repair planner shows `use_pick` (a change) between `sweep` and `solve` (runs), so three lists cannot give the order the model is shown, and a tool's kind is already defined once in the tool list; rejected for one ordered `tools` list, its kinds read from the tool list.
5. A YAML library for the front matter: no YAML library in the API's dependencies, and a strict reader of `key: value` and `key: [a, b]` lines refuses anything else by name (ADR-0003); chosen over adding one.
6. `model` and `effort` per agent honoured at once: every call today is on the deployment's model at effort low (`assistant.EFFORT`); honouring another value changes what is asked, so the harness accepts only `model: site` and `effort: low` until a change proved by the banks wires them.

## Decision

- An agent is a folder `api/specialists/<name>/` holding `specialist.md` and `bank.json` (and `skills/<skill>.md` once it has skills). `specialist.md` opens with the keys `name` (the folder's), `shown_as`, `does`, `door` (its door of the one tool list), `kinds` (the kinds of project it plans for), `model` (`site`), `effort` (`low`), `tools` (in the order the model is shown them), `skills` and `rules` (shared rules of `api/specialists/rules/`, added after its own words in that order); then its instructions.
- The instructions are written over lines for reading; the model is given them as one line: every line break and every blank line between paragraphs is read as one space, and its words and each rule are joined by one space. A line may not begin or end with a space or hold a tab or two spaces in a row, so the file shows every space the model is given.
- One harness, `api/src/anisotropy_api/specialists.py`, reads every agent the same way and refuses a file by what is wrong in it. `tools_offered(kind)` gives the agent's tools in its order, those fitting a kind of project; a tool the one tool list does not offer through the agent's door on one of its kinds is refused. The guards stay in code.
- Each agent's `version` is the digest of every file its words are made from (its `specialist.md`, then each rule and skill it names).
- `bank.json` chooses the agent's questions from `tests/assistant-questions/` by route and page, with the banks that hold them and their count; the banks stay where the free and real-model checks read them.
- The five agents of step 2a are today's planners: `coupon-plate`, `wing`, `repair`, `part`, `first-draft`. The coupon and plate planner still passes no instructions and is given the assistant's default, which is its file's (`assistant.PLAN_SYSTEM`), as before: a test's scripted model takes no instructions argument on that path.
- The free questions check (ADR-0121, `scripts/assistant-questions-check.mjs`) counts `api/specialists/` and the harness as the assistant's own files, so a change of an agent's words needs its questions or a stated reason, as a change of `assistant.py` did.

## As built (2026-12-08)

- Step 2a on the plan branch: `api/specialists/{coupon-plate,wing,repair,part,first-draft}/specialist.md` and `bank.json`; `api/specialists/rules/{plan-steps,voice,decides}.md`; `api/specialists/README.md`. `assistant.py` reads `VOICE`, `DECIDES`, `PLAN_STEPS` and `PLAN_SYSTEM` from them; `planner.OFFERED`, `planner_kinds.WING_TOOLS` and `REPAIR_TOOLS`, `part_planner.TOOLS` and `draft.TOOLS` are the files' tools; the wing's, the repair's, the part's and the first draft's planners pass their file's instructions.
- The run record does not name the agent yet: that is the next step (a column on the plans' rows).
- `skills/` folders: none yet; no planner reads a skill today.

## Why (evidence)

- `api/tests/test_specialists.py`: every planner's instructions, every tool list (a coupon's beside a plate's) and every other string of `assistant.py` are character for character those of plan/agents at 61bdeb0 (`tests/fixtures/specialists/words.json`, written there before the move); a file that lists a tool of another door or not in the list, names another model or effort, or is written wrong is refused; each agent's bank is the questions its planner answers and each such question is one agent's.
- Every request the planners made of the model during the whole API test suite, written down by `api/tests/plan_requests.py` before and after the move and compared by `scripts/compare-plan-requests.py`: the result is in the pull request (186 requests over the five planners before the move).
- The API suite, ruff, and the free bank checks: results in the pull request.

## Consequences

- An agent's words are reviewed as a file; changing one is a pull request that runs its bank (ADR-0121), and the fixture `words.json` is written again in it.
- Pull requests that change a planner's words in `assistant.py` on main must move the change into the agent's file when main is merged into the plan branch.
- Step 2b regroups by work on these files; slice 3's orchestrator loads the agents a stage needs through the same harness.

## How we will know it was wrong

- A request a planner makes differs from before the move with no change of its file (the request comparison or the words test fails).
- A file lists a tool the planner then refuses or never offers, or a bank question answered by a planner belongs to no agent.

## Amendment 1, 2026-12-08 (step 2b: planners are made of agents by work, the FEA agent first)

**Context.** The plan (section 6) groups agents by work (FEA, Layup, CAD, Repair; Composite and Optimization read-only), while today's planners are grouped by project, and one setup sentence touches several agents. Section 6 says agents in the same stage write one plan in one call; inside one project that is today's planner with its instructions kept as files. The planning thread agreed (2026-12-08): work agents own tools and words, today's five planners become frames that compose them, the first cut changes no word, and no planner is replaced outright in 2b.

**Options.** (1) Replace each planner by work agents now, with new words: changes what the model is given and needs a real-model check of every bank, against the founder's rule of 2026-12-07 to cut that spend; rejected for now. (2) Work agents that list reads, changes and runs per planner: repeats the tool list's kinds; rejected as in the record. (3) A planner keeps its frame, its door, kinds and tool order, and names the agents it is made of; an agent owns tools of the one list by id (across doors) and holds its words for each planner under `## <planner>`, placed where the planner has a line `{{agent}}`; chosen.

**Decision.** A planner's front matter gains `agents`; an agent's file has the keys `name`, `shown_as`, `does`, `model`, `effort`, `tools` (ids of the one list) and `skills`, and no door (a file that names a door is a planner). A tool a planner shows is owned by at most one of its agents; one no agent owns is the planner's own until it is regrouped. Every agent's words for a planner are placed exactly once in it, and only agents it names are placed. A planner's version is the digest of its file, its agents' files, its rules and skills. Moving words from a planner to an agent changes no word the model is given, held by `words.json` and the request comparison. The FEA agent (`api/specialists/fea/`) is first: it owns the supports, loads, criterion, point read, runs and answers of the coupon and plate, the wing's two analyses and answer, and the part's, and its words on the part planner (supports, directions, criterion, the root and the tip, the other end). On the coupon and plate and the wing it brings tools only: their instructions hold no sentence that is FEA's alone. Kept open for slice 3: a planner made of one agent alone (the orchestrator gives a stage to one agent), the door and kinds as the planner's data, and the run record naming the planner, its agents and their versions.

**Evidence.** `api/tests/test_specialists.py` (owners, placement, refusals, words unchanged); the request comparison over the API suite against the head of step 2a: in the pull request.

## Amendment 2, 2026-12-08 (the Layup, Repair and CAD agents; planners in their own folder)

**Context.** Amendment 1 made the FEA agent; the plan names Layup, CAD and Repair as the other agents that carry changes. The planner of the repair page and the Repair agent would both be the folder `api/specialists/repair/`.

**Options.** (1) Rename the agent (`repair-agent`): the plan and the founder call it Repair; rejected. (2) Rename the repair planner: its name is the page's; rejected. (3) Planners in `api/specialists/planners/<name>/`, agents in `api/specialists/<name>/`, shared rules in `api/specialists/rules/`: a folder's place says what it is; chosen.

**Decision.** Planners move to `api/specialists/planners/`. `layup/` owns `coupon_plate.layup`, `wing.add_plies`, `wing.remove_plies`, `part.layup` and `part.design`, with its words on the coupon and plate (a layup written whole), the wing (a count of plies) and the part (a layup with no value asked back; the layup design). `repair/` owns every step of the repair page, the repair's five step changes the first draft shows, and `part.repair`, with its words on the repair page (everything after the frame's opening) and the part (a repair on one wall). `cad/` owns the first draft's seven shape steps (`materials.set` ... `materials.move_rib`), with its words on the first draft (the template, its shape changes, the keys and numbers). The first draft is made of CAD and Repair, Repair bringing tools only there. A tool is owned by one agent across every planner (tested). Two steps stay their planner's own until Composite is built: the coupon's `row` and the part's `material`. No word a model is given changes.

**Evidence.** `api/tests/test_specialists.py` (the owners of every planner's tools, where each agent's words are, one owner per tool, words unchanged); the request comparison over the API suite against plan/agents: in the pull request.

## Amendment 3, 2026-12-08 (the Composite and Optimization agents, read-only)

**Context.** The plan (section 6) starts Composite and Optimization read-only. Amendment 2 left two steps without an owner, the coupon's `row` and the part's `material`, until Composite is built; the tools that read materials and laminates and that ask what to try next have no agent.

**Options.** (1) Give Composite the material changes now (`row`, `material`): changes which agent a step belongs to before the orchestrator gives Composite a stage, and the plan says read-only first; rejected. (2) Leave both agents until the orchestrator: slice 3 would build the agents and the stages at once; rejected. (3) Two agents that own only tools of the kind `reads` in the one tool list, part of no planner and with no words yet: the orchestrator finds them as files; chosen.

**Decision.** `composite/` owns `materials.list_materials`, `materials.material_values`, `materials.laminate_response`, `materials.solve_laminate` and `materials.laminate_moments_for_curvature`; `optimization/` owns `materials.suggest_change`, `materials.suggest_wing_change`, `materials.suggest_repair_change` and `repair.sweep_repair`. Every tool either owns is of the kind `reads` (tested), and no planner names them, so no word or tool a model is given changes. `row` and `material` stay their planner's own.

**Evidence.** `api/tests/test_specialists.py` (both agents own only reads, are part of no planner, and every tool has one owner); the request comparison over the API suite against plan/agents: in the pull request.

## Amendment 4, 2026-12-08 (a plan's row names the words its model was given)

**Context.** The founder's brief for slice 2 (2026-12-07) asks that the run record name the agent and the version of its files. A plan is kept as a row of `agent_plans` (ADR-0144); a planner's `version` is the digest of its files, but an agent had no version of its own and no row named either.

**Options.** (1) Name only the planner and its version: its digest already covers its agents' files, but a reader could not tell which agent changed between two plans; rejected. (2) Keep the whole words given in the row: up to several kilobytes repeated in every plan, when the files are in the repository at every version; rejected. (3) The planner, its version and each agent it is made of with that agent's version, the digest of the agent's file and skills; chosen.

**Decision.** An agent has a `version`, the digest of its `specialist.md` and its skills, and a planner's version covers its agents' skills too. `agent_plans` gains `planner` (the planner's folder name), `planner_version` and `agents` (an object of agent name to version, empty when none), by migration 0023: one is named only with the other (a check), and a row made before it, or with no model asked (no model, the day's cap), names none. The route that keeps a plan names the planner whose words its model was given whenever a call to the model was made, a refused plan included. Nothing the engineer sees changes: the plan's answer does not carry them. Migration 0023 follows 0021 on the plan branch; when the bonded joint's 0022 reaches it, its `down_revision` becomes 0022 in that merge.

**Evidence.** `api/tests/test_planner.py` (a proposed and a refused plan name the coupon and plate planner, its version and its agents'; an unavailable and a capped one name none; the check; the migration down and up), `api/tests/test_planner_kinds.py`, `test_part_plans_api.py` and `test_draft.py` (the wing's, the repair's, the part's and the first draft's rows), `api/tests/test_specialists.py` (an agent's version follows its file; every planner's record); the request comparison over the API suite against plan/agents: in the pull request.

## Amendment 5, 2026-12-08 (the bonded joint's planner is a file)

**Context.** The bonded joint (ADR-0184 amendment 2) reached the plan branch with its planner's instructions in `assistant.py` (`JOINT_PLAN_SYSTEM`) and its two tools' words in `joint_planner.py`, outside the one tool list, so its plans named no planner (amendment 4) and the orchestrator could not load it (ADR-0191).

**Options.** (1) A planner file whose tools stay in `joint_planner.py`: the harness checks every planner's tools against the one tool list, so the file could not be checked; rejected. (2) A Joint agent of its own owning both tools: the joint's page is an analysis under FEA (ADR-0184), worked by hand on a shear-lag model, and a seventh agent for two tools splits the FEA work the plan groups; rejected for now. (3) The joint's two tools in the one tool list (group `joint`, door `joint_planner`, project kind `joint`), the planner `api/specialists/planners/joint/` made of FEA, which owns both tools and brings tools only; chosen.

**Decision.** The one tool list gains the project kind `joint` (`planner.KINDS` with it), the door `joint_planner` and the group `joint` (`tool_groups/joint.py`: `joint.describe`, carried by the approval as the engine's description, and `joint.answer`), with the words the planner showed before. `api/specialists/planners/joint/specialist.md` holds the joint's frame, with the rules `plan-steps`, `voice` and `decides`; its `bank.json` chooses the 7 questions of `joint.json` on the route `joint-plan`. The FEA agent owns `joint.describe` and `joint.answer` and has no words on the joint. `JOINT_PLAN_SYSTEM` leaves `assistant.py`; a joint's plan names its planner, version and agents as every other plan does, and the orchestrator maps the kind `joint` to it. No word or tool a model is given changes.

**Evidence.** `api/tests/test_specialists.py` (the joint's instructions and tools equal to what the fixture held for `JOINT_PLAN_SYSTEM` before the move, its bank, FEA owning both tools), `api/tests/test_tool_list.py`, `api/tests/test_joint_planner.py` (the system sent is the planner's file; the row names it); the request comparison over the API suite against plan/agents: in the pull request.

## Amendment 6, 2026-12-22 (three instructions that contradicted another or the product; not yet confirmed by the founder)

**Context.** An audit of the workspace AI read every agent's words against each other and against the code.
- The skills `shell-or-solid` and `thick-laminate` load together on a thick wall. One said that only shells are solved today, and the other told the agent to offer a solve as solid layers. Since ADR-0201 a flat wall joined to no other can be solved as solid layers where the setup asks for it, but a plan on the part page solves shells only. Neither skill said so.
- The part planner's words ended "Otherwise the question is null" after a sentence about total thicknesses, so what it was otherwise to was lost.
- The wing's tools asked for a place along the span as a percentage, though the server now reads a share of the span and a length too (ADR-0128 amendment 4).

**Decision.**
- Both skills say the same: solid layers read what a shell leaves out, on a flat wall joined to no other. They name both cases: `solve_part` takes `"elements": "solid"`, and a plan on the part page cannot. (A first wording, "the part page's plans solve shells only: offer them where you can start them", was read by a client that has `solve_part` as its own limit, in the real-model check.)
- The part planner asks a question only where its words tell it to, and in every other plan the question is null.
- The wing's planner copies a place along the span as the sentence writes it, with its unit: a percentage, a share or a length.

**Evidence.** `cd api && uv run pytest tests/test_specialists.py tests/test_laminate_checks.py`. What a real model makes of the changed words is checked before the change is merged.
