# ADR-0183: Every tool a model may be offered is defined once in one list in the API, with the words each door shows, the kinds of project it fits and the route or typed change that carries it

- Status: Proposed
- Date: 2026-12-07
- Decided by: Founder, 2026-12-07 ("as long as no mistakes happen and it works perfectly start it now the plan [...] if slice 1 and 2 can do the parallel building yes start now", on building the orchestrator and agents plan, slice 1: one tool list for every API) | Drafted by: Claude Code
- Related: [ADR-0177](ADR-0177-the-part-agents-tools-are-defined-once-in-the-api-as-the-outside-models-input-with-a-declared-way-to-make-each-routes-body-served-at-v1-part-tools-and-registered-by-the-mcp-server-one-tool-per-entry.md) (the part agent's seven tools, the list this one extends), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md) (the MCP server), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (the coupon's and plate's planner, and the wing's and repair's), [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) (the part planner), [ADR-0047](ADR-0047-a-read-only-peer-review-subagent-for-generated-documents.md) (agents as files, which slice 2 follows), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the question banks), [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md) (no machinery named), [ADR-0056](ADR-0056-the-hosted-tier-runs-on-cloudflare-with-one-solver-image-r2-access-and-neon-postgres-invite-only.md) (the sign-in), `api/src/anisotropy_api/tool_list.py`, `api/src/anisotropy_api/tool_groups/`, `api/src/anisotropy_api/main.py` (`/v1/tools`), `scripts/export-tool-list.py`, `lib/tool-list.json`, `api/tests/test_tool_list.py`, `tests/tool-list.test.ts`
- Area: api, assistant

## Context

- A model is offered tools through six doors: the coupon's and plate's planner (`planner.TOOL_WORDS`), the wing's and the repair's (`planner_kinds.py`), the part's (`part_planner.TOOL_WORDS`), the first draft's (`draft.TOOL_WORDS`) and the MCP server. Each door writes its tools' words in its own module; only the part agent's seven MCP tools are defined once (ADR-0177). The MCP server's other 29 tools are written by hand in `mcp-server/src/anisotropy_mcp/server.py`.
- So one tool can be worded twice and drift: the MCP server's plate change takes `hold` to `row` but not `layup`, which `setup_tools.ACTIONS` and the planner take (`mcp-server/src/anisotropy_mcp/server.py`, `PlateChange.action`, on main 189683c).
- The benchmark exams of B01, B03 and B05 failed at routing and at the AI knowing its own tools, not at solver accuracy; B05's repair chat did not know it could set a titanium adherend, a step table and a second adhesive (the plan, section 8, and its build brief, in the project's files).
- The founder's plan (orchestrator and agents, slice 1) asks for one list of every tool, each with its words, inputs, route, kind and the projects it fits, read by the planners and the MCP server; slice 2 makes agents as files that may list only tools of that list. Slice 1 changes no behaviour: every prompt, every planner view and every MCP tool stays as it was, proved by the banks.

## Options considered

1. Leave each door's words in its module and add a test that compares them: catches drift after the fact, and gives slice 2 no list to name tools from. Rejected.
2. One record per door (a planner's `hold` and the MCP server's `hold` two records): simple, but the same tool is still defined twice. Rejected.
3. One record per tool, with the doors that show it, its words, and a door's own words where that door shows others today, kept byte-identical and listed until a later change makes them one, proved by that door's banks. Chosen.
4. One module holding every group's tools: four groups building side by side would edit one file. Rejected for one module per group (`tool_groups/<group>.py`), collected by `tool_list.every()`.

## Decision

- `api/src/anisotropy_api/tool_list.py` defines the record (`Tool`): `id` (`<group>.<name>`, unique), `name` (what a model is shown), `group`, `kind` (`reads`, `checks`, `changes`, `starts_run`, `polls`), `fits` (of `coupon`, `plate`, `wing`, `repair`, `part`, the planner's own kinds), `doors` (`planner`, `wing_planner`, `repair_planner`, `part_planner`, `draft`, `mcp`; none for a route only a page calls today, so an agent can name it later), `words` and `words_for` (a door's own sentence), `takes` and `takes_for` (a planner step's arguments in words), `input` (an MCP tool's JSON schema), `route` (method, path and, as ADR-0177's `body`, how its body is made, or none where the door's code makes it), `carries` (the typed change a planner's step is carried as by its plan's approval), `service` and `generated` (registered by the MCP server with no code, ADR-0177's schema rules).
- Each group's tools are in `tool_groups/<group>.py` (`part`, `coupon_plate`, `wing`, `repair`, `materials`). The part agent's seven tools are read from `part_tools.TOOLS`, so `GET /v1/part-tools` and `lib/part-tool-list.json` do not change.
- A planner makes its `TOOL_WORDS` with `tool_list.step_words(door, names, kind)`; the MCP server reads `lib/tool-list.json`, which `scripts/export-tool-list.py` writes and `GET /v1/tools` serves.
- `api/tests/test_tool_list.py` holds every record: one id each; no door shows two tools by one name on one kind of project; every route named is a route, and a body the list makes is one its route reads; a generated tool keeps the MCP server's schema rules; the file and the route answer the module. `tests/tool-list.test.ts` holds every word of the list to the product's banned words (ADR-0091). Each group's move is held by snapshot tests of its planner's view and schema and its MCP tools taken on main before the move.

## Why (evidence)

- The part agent's list (ADR-0177) has run since 2026-12-04 with the MCP server generating its seven tools from it; its tests (`api/tests/test_part_tools.py`, 9 passed on main 189683c) are the pattern the new rules follow.
- The skeleton's tests: `cd api && uv run pytest -q tests/test_tool_list.py tests/test_part_tools.py` passed (output in the pull request).
- That a list read by every door prevents the AI misjudging its tools is the plan's expectation, not yet measured: no evidence yet. The benchmark statements each slice names are its test.

## Consequences

- Each group moves its tools into its own module without editing another group's file; the shared files are `tool_list.py` (the record, changed only by agreement), `CHANGELOG.md` and `docs/README.md`.
- Slice 2's agent files can list tools by id, and a test can refuse an id the list does not hold.
- A door's own words are kept until a change proved by its banks makes them one: until then a tool can show two wordings, but both are in one place and listed.
- The MCP server reads one more file from the checkout (`lib/tool-list.json`), as it reads `lib/part-tool-list.json`.

## How we will know it was wrong

- A tool's words in a planner's view or the MCP server differ from the list's, or a test passes while a door offers a tool the list does not hold.
- A group's move changes a planner's view, its schema or an MCP tool without a bank run that shows it.
- `words_for` and `takes_for` still hold most of the list's words by the end of slice 2.

## Amendment 1, 2026-12-08 (the coupon's and the plate's tools join the list)

**Context.** The coupon and plate planner wrote its ten steps' words in `planner.TOOL_WORDS`, and the MCP server its eleven coupon and plate tools by hand in `server.py`. The amendments of this record are numbered by group, as the four groups agreed: 1 coupon and plate, 2 wing, 3 repair, 4 materials and laminates, 5 the MCP server's tools generated from the list.

**Options.** The MCP server's tools generated from the list now: it would change every coupon tool's description (a docstring's line breaks) and the schemas' shape, which a client's model reads, so it waits for amendment 5. The planner's words kept in `planner.py` with a test against the list: a second definition. Rejected for the words held once in `tool_groups/coupon_plate.py`.

**Decision.** `tool_groups/coupon_plate.py` holds the planner's ten steps (`hold`, `move`, `force`, `pressure`, `free`, `unload` on a plate; `row`, `layup`, `run`, `answer` on both), each carried by the change of `setup_tools.ACTIONS` of its name or by the run or the answer, and the MCP server's eleven tools (`describe_coupon_form`, `check_setup`, `read_plate`, `preview_plate_change`, `read_shape`, `preview_shape_change`, `solve_coupon`, `result_values`, `result_extreme`, `explain_result`, `show_working`) with their routes and inputs. `planner.TOOL_WORDS` is made by `tool_list.step_words`; the server reads every argument's description, the plate's and the shape's setup and each field of a plate change and a shape change from the list. A tool's docstring stays in the server until amendment 5, held equal to the list's words with the whitespace made single spaces.

**Evidence.** What the planner showed and the MCP server listed on main 189683c is fixed in `tests/fixtures/tool-list/coupon-plate-planner.json` and `coupon-plate-mcp.json`; `api/tests/test_tool_list_coupon_plate.py` and `mcp-server/tests/test_tool_list_coupon_plate.py` hold today's to them word for word and fail when one word of the list changes (tried). The move found one gap, held by a test as it stands: the MCP server's plate change offers every change of `setup_tools.ACTIONS` but `layup`, which the planner offers; closing it changes what a client's model reads and is its own change.

## Amendment 6, 2026-12-08 (the part planner's steps join the list)

**Context.** The part planner (ADR-0171) wrote its fourteen steps' words in `part_planner.TOOL_WORDS`; the split of slice 1 gave them to no group, and the coordinator gave them to the coupon and plate thread as their own change.

**Options.** Leave them in `part_planner.py`: slice 2's agents could not name them by id. A group of their own: the part's MCP tools already sit in `part`, so its planner's steps join them there. Chosen.

**Decision.** `tool_groups/part.py` holds the part planner's steps beside the part agent's seven tools: the setup's ten changes (`material`, `layup`, `hold`, `force`, `point_force`, `pressure`, `criterion`, `free`, `unload`, `probe`), the three runs (`solve`, `design`, `repair`, each with the service its part tool starts) and `answer`, each carried by the step of its name and fitting a part alone. `part_planner.TOOL_WORDS` is made by `tool_list.step_words`; `AT_WORDS` is the group's.

**Evidence.** `tests/fixtures/tool-list/part-planner.json` holds the part planner's `TOOLS` and `TOOL_WORDS` on main 189683c; `api/tests/test_tool_list_part.py` holds today's to them word for word and fails when a word of the list changes (tried). Its view's tools and its schema's tool names are made from those two alone.
