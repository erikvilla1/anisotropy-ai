# Agents as files (ADR-0185)

Read by one harness, `api/src/anisotropy_api/specialists.py`. Four kinds of folder:

## Planners: `planners/<name>/`

A planner is one call to the model: the frame of its instructions, the door of the one tool list it shows tools through, the kinds of
project it plans for, its tools in the order the model is shown them, the agents it is made of and the shared rules it ends with.

| Planner | Plans for | Door | Made of |
| --- | --- | --- | --- |
| `coupon-plate/` | a coupon or a plate | `planner` | fea, layup (the `row` step is still its own) |
| `wing/` | the wing | `wing_planner` | fea, layup |
| `repair/` | the repair page | `repair_planner` | repair |
| `part/` | a part read from a STEP file | `part_planner` | fea, layup, repair (the `material` step is still its own) |
| `first-draft/` | a first draft from one sentence | `draft` | cad, repair |
| `joint/` | the bonded joint page | `joint_planner` | fea (tools only: its words are its own) |
| `part-start/` | a part stated in words, with no file (ADR-0206 amendment 1) | `start` | cad |

- `specialist.md`: front matter `name`, `shown_as`, `does`, `door`, `kinds`, `model`, `effort`, `agents`, `tools`, `skills`, `rules`;
  then the words. A line `{{fea}}` places that agent's words for this planner.
- `bank.json`: which questions of `tests/assistant-questions/` are the planner's, by route and page.

## Agents by work: `<name>/`

| Agent | Owns (ids in the one tool list) | Its words on |
| --- | --- | --- |
| `fea/` | supports, loads, the point read, the runs and the answers of the coupon and plate, the wing and the part; the bonded joint's description and answer | part |
| `layup/` | a whole layup, plies added or removed on the wing, a part's layup and its design; seven skills that load on a stack's design rules not met, a bending twist and a thick wall (ADR-0210 amendment 1) | coupon-plate, wing, part |
| `repair/` | every step of the repair page, the repair's step changes on the CAD page, a repair on a part's wall; eight skills on its repair's own checks (ADR-0208) | repair, part |
| `cad/` | the first draft's shape changes: sizes, features, ribs; the panel and holes of a part stated in words; four skills on a part's shape checks (ADR-0208 amendment 1) | first-draft, part-start |
| `composite/` | a part's ply material stated by its constants and its failure criterion (ADR-0210 amendment 2); reads the material library, a material's values, the one search of every page, material and worked example (ADR-0211), laminate theory (response, solve, moments for a curvature); five skills that load on a laminate's own checks (ADR-0210) | part |
| `optimization/` | reads only: what to try next after a coupon, wing or repair result, a bounded search for better repairs and wings, a repair sweep's table; six skills on a search's answer (ADR-0209) | none yet |
| `reader/` | no tool: it fills a form from the words of a plate or laminate problem, or of a whole repair message, and changes nothing (ADR-0232, ADR-0254) | its own calls, `statement` and `repair` |
| `report/` | reads only: a project's report written from its runs, and a report as it was written | its own call, `write` |
| `verification/` | reads only: the pass rule for a target an engineer states for a part's result, and one round of a confirmed rule; six skills on what a round finds (ADR-0221) | its own call, `target` |

- `specialist.md`: front matter `name`, `shown_as`, `does`, `model`, `effort`, `tools` (ids), `skills`; then its words for each
  planner under a line `## <planner>`.
- A tool is owned by one agent at most. A tool no agent owns yet would be its planner's own; since ADR-0210 amendment 3 none
  is left: the coupon's and plate's old `row` is four steps, `material` (Composite), `size` (CAD), `stack` (Layup) and `setting`
  (FEA), each setting only its owner's rows (`planner.row_tool`).
- Optimization is read-only: it owns only tools of the kind `reads`, and no planner is made of it yet (the orchestrator gives it a
  stage of its own). Composite started read-only too and took a part's `material` and `criterion` (ADR-0210 amendment 2). An agent with no words has no `## <planner>` section.
- Report (ADR-0192) is read-only too, and part of no planner: it is asked in a call of its own (`specialists.AGENT_CALLS`), whose
  words are under `## write`. It writes only the words of a report's five sections and chooses theory and rows by id; code makes the
  record from the project's runs, places every value, equation and the verdict, and refuses words that write anything else
  (`report.py`). Its `bank.json` names its questions: `tests/assistant-questions/report.json`, graded by `scripts/report_bank.py`; a
  change to its words runs `scripts/assistant-live.py --features report` before it merges.
- Reader (ADR-0232) has no tool and is part of no planner: its first call, `statement`, copies what a plate problem says into fields, each
  with its quote, and names what the words leave out. Code holds each quote and number to the statement, expands the layup, converts
  the units and marks what is assumed, missing or in doubt (`statement_reader.py`). Its questions:
  `tests/assistant-questions/plate-reading.json`, graded field by field by `scripts/plate_reading_bank.py`; a change to its words runs
  `scripts/assistant-live.py --features plate-reading` before it merges. Its other call, `repair` (ADR-0254), copies a whole repair message
  into a form of its own in the same way (`repair_reader.py`), and code sets it up and answers it (`repair_setup.py`); no page uses it yet.
  Its questions: `tests/assistant-questions/repair-reading.json`, graded by `scripts/repair_reading_bank.py` (`--features repair-reading`).
- Verification (ADR-0221) is read-only and part of no planner: its one call, `target`, reads an engineer's sentence into targets as
  quotes of the sentence. Code takes every number from the quotes, writes the pass rule the engineer confirms, compares, checks a
  gap's causes in a fixed order and offers one question or step a round (`verification.py`); the skills load on what a round finds.
  Its questions: `tests/assistant-questions/verification.json`, each asked on a made-up part with a planted fault
  (`tests/fixtures/verification/`) and graded by `scripts/verification_bank.py`; a change to its words runs
  `scripts/assistant-live.py --features verification` before it merges.
  In a part's request the orchestrator gives it a stage of its own (ADR-0221 amendment 1): the stage's words are the sentence's
  quotes for the value, the place and the tolerance, the rule waits for the engineer's yes, and each round is kept in the stage.

## The orchestrator: `orchestrator/`

`specialist.md` (ADR-0191): front matter `name`, `shown_as`, `does`, `model`, `effort`, `rules`; then its words for each of its two
calls under a line `## stages` and `## next`. It owns no tool and plans no step: it lists a sentence's work as stages of the agents
above, and a stage's words are quotes of the sentence or of what an earlier stage found (`orchestrator.py`). Its words as a model is
given them are held in `tests/fixtures/specialists/orchestrator-words.json`. Its `bank.json` names its questions:
`tests/assistant-questions/orchestrator.json`, graded by `scripts/orchestrator_bank.py` (ADR-0191 amendment 1); a change to its words
runs `scripts/assistant-live.py --features orchestrator` before it merges.

## Shared rules: `rules/`

`plan-steps`, `voice`, `decides`, `workings`: words several planners end with (`workings`, ADR-0207 amendment 3: a value given indirectly is written as its
sum, never worked out by the model); `voice` and `decides` are also every other writer's.

## Versions and the plan's record

A planner's `version` is the digest of its file, its agents' files and skills, its rules and its skills; an agent's is the digest of its
file and its skills. A plan made with a model keeps the planner, its version and each agent's version (`agent_plans.planner`,
`planner_version`, `agents`; ADR-0185 amendment 4), so a plan can be traced to the exact words.

## What the model is given

A planner's words, each `{{agent}}` line replaced by that agent's words, as one line (each line break and blank line is one space),
then each rule. `model: site` (the deployment's model) and `effort: low` are the only values the API honours today. A file may leave
out a tool of the one tool list, never add one.

Changing a file changes what a model is given: write `tests/fixtures/specialists/words.json` again
(`ANISOTROPY_WRITE_SPECIALIST_FIXTURES=1 uv run pytest tests/test_specialists.py` in `api/`) and run the planner's bank (ADR-0121).
Moving words between a planner and an agent changes nothing: prove it with `api/tests/plan_requests.py` and
`scripts/compare-plan-requests.py`.
