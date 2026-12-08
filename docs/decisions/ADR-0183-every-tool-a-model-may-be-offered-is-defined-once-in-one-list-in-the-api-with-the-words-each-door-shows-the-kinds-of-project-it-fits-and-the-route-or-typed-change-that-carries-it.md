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

## Amendment 4, 2026-12-07 (the materials group: the library, laminate theory, the suggestions and the first draft's steps; not yet confirmed by the founder)

**Context.** Group D of slice 1 (the plan's build brief): the material library's routes, laminate theory's, the first draft's tools (`draft.TOOL_WORDS`) and the suggestions after a result. Three of them are the MCP server's hand-written tools (`list_materials`, `material_values`, `suggest_change`); the first draft shows its seven shape steps and the repair's five step changes to its model; the three laminate routes and the wing's and repair's suggestions are called by pages alone (the calculator, the chat's laminate mode, the wing's and repair's pages).

**Options.**
- Laminate theory and the two page-only suggestions: left out until an agent needs them, rejected (slice 2's Composite and Optimization agents name their tools by id); listed as MCP tools, rejected (new tools for outside models, a change of behaviour, and their inputs are lists and numbers the generated tools do not type yet); listed with no door, calling their route: chosen.
- Their inputs: the request models' JSON schemas, rejected (their docstrings name the API, the engine and ADR numbers, words a model is never shown); written in the product's words, with a test that holds the keys and the required ones to the request model: chosen.
- `material_values`' docstring says "the engine": reworded, rejected (a word a client's model reads would change); kept where it stands with its allowance (`tests/fixtures/tool-list/allowed-words/materials.json`) until the tool is generated: chosen.
- The draft's `set`, `scale`, `add` and `feature`: the coupon's and plate's shape tools' records with the draft's own words, rejected (a draft's step is carried by its template's own shape route, coupon, plate, wing or repair, and words for one door); records of this group shown by the draft alone: chosen. The repair's five step changes are the repair group's records, with the draft's words as `words_for["draft"]`.

**Decision.**
- `tool_groups/materials.py` holds 15 tools: `list_materials` and `material_values` (MCP, by hand, every kind of project); `laminate_response`, `solve_laminate` and `laminate_moments_for_curvature` (no door, every kind, their routes' bodies sent key by key as given); `suggest_change` (MCP, by hand, coupon and plate); `suggest_wing_change` and `suggest_repair_change` (no door; the wing or the repair sent as its file's object); and the first draft's `set`, `scale`, `add`, `feature`, `add_rib`, `remove_rib` and `move_rib` (door `draft`, kind `changes`, carried as the shape change of that action, fitting the kinds whose templates take them).
- Every word is the word its door showed on main 189683c. The MCP server keeps its three docstrings this slice; `mcp-server/tests/test_tool_group_materials.py` holds each description (line breaks aside) and argument description to the list's entry.
- `draft.py` reads its tools' words from the list once the repair group's step records are in it (a second change); until then `api/tests/test_tool_group_materials.py` holds the list's draft words equal to `draft.TOOL_WORDS` and to the draft's tools and schema as main showed them (`tests/fixtures/tool-list/materials-draft-before.json`).

**Evidence.**
- `cd api && uv run pytest -q tests/test_tool_group_materials.py tests/test_tool_list.py`: 20 passed; with `test_draft.py`, `test_suggestions.py`, `test_part_tools.py`, `test_library_api.py`, `test_laminate_problems.py`, `test_curvature_api.py`, `test_planner.py` and `test_planner_kinds.py`: 184 passed, 42 skipped (the database's and the model's), 2026-12-07.
- `cd mcp-server && uv run pytest -q`: 215 passed, 3 skipped; the server's 36 tools, their descriptions and input schemas, listed in process before and after: equal.
- The first draft's view and schema (both with plates offered and without), `DRAFT_SYSTEM` and the API's routes, dumped before and after: equal but for the skeleton's new `GET /v1/tools`.
- `npx tsx --test tests/tool-list.test.ts`: passed.
