# Agents as files (ADR-0185)

Each agent the API asks a model through is a folder here, read by one harness, `api/src/anisotropy_api/specialists.py`.

| Folder | Plans for | Door of the one tool list |
| --- | --- | --- |
| `coupon-plate/` | a coupon or a plate | `planner` |
| `wing/` | the wing | `wing_planner` |
| `repair/` | the repair page | `repair_planner` |
| `part/` | a part read from a STEP file | `part_planner` |
| `first-draft/` | a first draft from one sentence | `draft` |

Those five are the planners: one call to the model each. Since step 2b (ADR-0185 amendment 1) a planner is also made of agents by
work, each a folder whose `specialist.md` names no door:

| Agent | Owns | Its words on |
| --- | --- | --- |
| `fea/` | supports, loads, the criterion, the point read, the runs and the answers of the coupon and plate, the wing and the part | `part` |

A planner names its agents under `agents` and places each one's words where it has a line `{{fea}}`; an agent owns tools by their
ids in the one tool list (`coupon_plate.hold`, `part.solve`) and keeps its words for each planner under a line `## <planner>`. A tool
is owned by at most one agent of a planner; one no agent owns yet is the planner's own. Moving words between a planner and an agent
changes nothing the model is given.

- `specialist.md`: a front matter (`name`, `shown_as`, `does`, `door`, `kinds`, `model`, `effort`, `tools`, `skills`, `rules`), then the
  agent's instructions. The model is given the instructions as one line: each line break and blank line is one space, then each rule
  of `rules/` the file names, joined by one space.
- `tools`: the agent's tools in the order the model is shown them. Each must be a tool the one tool list
  (`api/src/anisotropy_api/tool_list.py`) offers through the agent's door: a file may leave tools out, never add one.
- `model: site` (the deployment's model) and `effort: low` are the only values the API honours today.
- `bank.json`: which questions of `tests/assistant-questions/` are the agent's, by route and page.
- `rules/`: words several agents share (`plan-steps`, `voice`, `decides`); `voice` and `decides` are also every other writer's.

Changing a file changes what a model is given: write `tests/fixtures/specialists/words.json` again
(`ANISOTROPY_WRITE_SPECIALIST_FIXTURES=1 uv run pytest tests/test_specialists.py` in `api/`) and run the agent's bank (ADR-0121).
