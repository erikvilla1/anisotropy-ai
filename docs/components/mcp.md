# Component card: MCP server | version 0.3 | updated 2026-12-04

## Purpose and intended use

Let an engineer ask Anisotropy from an MCP client they already use, such as Claude Desktop or Claude Code (ADR-0107). The client starts `mcp-server/` on the engineer's machine and calls its tools; each tool asks the API on the same machine, so the engine and the fea package compute every number. Steps to start and connect it: [mcp-server/README.md](../../mcp-server/README.md).

## What it does and does not compute

It computes nothing about a result. It passes on what the API answers (the materials, the setup check, the kernel's live solve of ADR-0086 with the answer of ADR-0085, the theory sections a question finds) and picks stored values out of the result it holds: the value at an element and a ply, and the element where a quantity is largest, by the page's rules (ADR-0099, ADR-0100). Nothing is converted, averaged or rounded. The words the engineer reads are written by the client's model, and no guard of ours runs on them.

## Inputs / outputs

In: tool calls over stdin and stdout. A setup is the coupon form's rows by key (`lib/coupon-form-definition.json`), with `angles` as a list in place of the sixteen ply rows; the server adds the form's version and nothing else.

Out, per tool, as compact JSON text:

| Tool | Returns |
| --- | --- |
| `list_materials` | The library's datasets, each marked with whether a coupon setup can name it |
| `material_values` | The SI values the engine would use for a material, each with its page |
| `search_references` | The one search on any project (ADR-0211): up to four results, then the worked repair examples the question finds (ADR-0242), among every page of every subject, the library's materials in words (never a value), our own worked examples, the supports and loads library (ADR-0216), the repair and joint knowledge (ADR-0217) and the named airfoils (ADR-0218), each with its kind, where it is from and its text ending with its source (`about` `all`) |
| `find_designs` | The design library's closest designs (ADR-0214) to the engineer's words, and to a part read in the session by its map (kind, walls, holes, sizes): up to three, each with why, how close, what it is and its named sizes; none when none is close |
| `find_past_jobs` | The engineer's own past jobs closed as verified (ADR-0222 amendment 3) that are most like their words, and like a part read in the session by its map: up to three, each with why, how close, its layups, supports and loads as a starting point to propose, what limited it in words, and who closed it and when; never a strength ratio or a displacement of a past job; none when none is close |
| `describe_coupon_form` | The form's rows (key, meaning, required, choices, default), what this API offers, and an example marked as an example |
| `check_setup` | The check: what each passed item read, the items that did not pass with the rows to change, and which of them stop a solve |
| `solve_coupon` | The check and, when nothing blocks, the answer (verdict, first ply to fail per criterion, loading, reaction), the package's sentences, what can be asked, and a `result_id`. Never the fields |
| `result_values` | One element's stresses and strains ply by ply in fibre axes, and each criterion's strength ratio, index and mode there |
| `result_extreme` | Where a quantity is largest over the gauge section (the elements the package read, `mesh.gauge_elements`, ADR-0108), the whole model or a named region: the value, ply, element, tied plies, and each ply's own extreme |
| `explain_result` | The result's fact sheet, the package's sentences and the theory sections the question's words find, with their text |
| `read_repair` | A stepped patch repair as the engine reads it: one of the two examples by name, or a repair file's text (ADR-0136) |
| `repair_results` | The repair worked by hand: the largest shear in the adhesive and its place, the load at the adhesive's elastic limit, the patch's forces; with `solve`, the solved slice too (the peel stress, each ply, what reaches its limit first) |
| `preview_repair_change` | One change worked on a copy: the engine's sentence and the repair as it is beside the repair as changed. Nothing is applied |
| `sweep_repair` | One quantity worked by hand over a range: `answer`, `cautions`, the rows, and with a load named the pick and the `check` of it by a solved slice |
| `follow_repair_bond` | The bond followed past the adhesive's elastic limit until it lets go (ADR-0140, ADR-0107 amendment 7): the run's line, where the bond first softens and lets go, the checks, and that the load is what the slice carries in this model |
| `carry_repair_plies` | Starts the run that carries the repair until its plies and its bond cannot hold the load (ADR-0141) as a job, answering its `job_id`; only when asked, not read-only |
| `repair_plies_job` | A ply run as it stands: queued, running with its stage, then done with the load held and not held, what first softened, what had failed and the mesh study, or refused or stopped |
| `search_repair_references` | The sections of the repair's theory, of the page "Bonded repairs" and the repair and joint knowledge entries (ADR-0217) a question's words find, with their text |
| `show_working` | The working of ADR-0103: each formula, the formula with the numbers put in, and its result; one step alone with `step` (ADR-0107 amendment 4) |
| `read_plate` | A plate as the workspace reads it (ADR-0143): its units and size, every region it can be held and loaded on with where it lies and whether it is an end or a side, and what is held and loaded, one line each |
| `preview_plate_change` | Typed changes to a plate's supports, loads or rows made on a copy, every one or none (ADR-0143): what changed, one line each, or why each refused change cannot be made, the setup after and its values for `check_setup` and `solve_coupon`. Nothing is applied |
| `read_shape` | A coupon's or a plate's shape as CAD reads it (ADR-0148): each size with the names it is asked by, its unit and its value, or the size the standard or the software chose for a blank one with its reason; the features it may have and which it has; the zones its plies fill; the standard's own sizes; and what the setup check says about the shape |
| `preview_shape_change` | Typed shape changes made on a copy, every one or none (ADR-0148): a size set, scaled or added to (the API works the new size out), a feature turned on or off; what changed with its arithmetic, one line each, what the setup check says about the shape after, and the setup after. Nothing is applied |
| `read_wing_shape` | A wing's shape as CAD reads it (ADR-0150): each size with the names it is asked by, its unit and its value (the span and the spars' places from the leading edge worked out by the engine), the ribs by number from the root, the spar caps, features and zones, the parts the shape is built of, the hand calculation's summary, and what the engine, the shape and the hand calculation say of it |
| `preview_wing_shape_change` | Typed wing shape changes made by the engine on a copy, every one or none (ADR-0150): a size set, scaled or added to, the airfoil set, a rib added, moved or removed, the ribs on or off; what changed with its arithmetic, one line each, what judges the wing after (fail, incomplete, warn, pass), the hand calculation's summary before and after, the shape after and the wing after, which a next preview takes. Nothing is applied |
| `read_repair_shape` | A repair's shape as CAD reads it (ADR-0151): each size with the names it is asked by, its unit and its value as written; the counts (steps, plies in each step) and the changes that change them; the features its kind may have (cover plies, a strip patch); the plies; what the engine works the sizes out to (the widest cut and the repair across, the cut's depth, the plies cut and left, each step's radius); what it cannot have; and what the engine says of the shape |
| `preview_repair_shape_change` | Typed shape changes to a repair made on a copy, every one or none (ADR-0151): a size set, scaled or added to (the API works the new size out), steps added, removed or regrouped, a feature turned on or off; what changed with its arithmetic, one line each, what the engine says of the shape after, and the shape after. Nothing is applied |
| `read_part` | A part read from its STEP file, given by its path on this machine, into a part map (ADR-0167), held with the file under a `part_id` (ADR-0177); never the path or the file |
| `check_part_setup` | A setup stated on the part's map checked (ADR-0168): ready, or each problem where it is; each region's thickness, stiffness and mass |
| `solve_part`, `design_part_layup`, `repair_part_wall` | A part's static check, layup design or repair on one wall started as a job (ADR-0170, ADR-0174, ADR-0176): `started` with its `job_id`, or not started with the setup's problems |
| `part_job` | A part's run followed by its kind and `job_id`: its stage while it runs, its result when done (each wall's lowest strength ratio, a design's layups, a repair's loads) |
| `search_part_references` | The sections of the part's theory and reference pages a question's words find, with their text (`about` `part`, slice 7a) |
| `suggest_change` | After a result, one change to try (ADR-0152): the setup's lowest margin (criterion, R, ply, angle, mode, place) and the change written rules offer whose preview solve raises R the most, with R before and after, the rows it sets and every other change tried; or none with the reason. Nothing is applied |

The server also sends the client's model its rules (`INSTRUCTIONS` in `server.py`): the answer first in one line and at most three lines of basis; only what was asked; no tool, program, vendor, path or model named to the engineer; numbers only from tool results, as written, with units, to four significant figures at most; every missing row asked for in one message; say when a value was the example's; say once that the solve is a preview; the gauge section's answer, with a criterion reached first at a gripped edge said apart; answer a why in one to three sentences from the facts and sections only (ADR-0107 amendment 1). What a tool returns names none of this machine's programs or paths: the full run's own setup items are left out and the package's aside about another program's viewer is cut.

## Dependencies and connections

- The API on the same machine, at `ANISOTROPY_API_URL` (default `http://127.0.0.1:8000`), with the actor `assistant` (ADR-0026): `GET /v1/materials`, `GET /v1/materials/{id}`, `GET /v1/coupon-tests`, `POST /v1/coupon-jobs/check`, `POST /v1/coupon-jobs/live`, `POST /v1/workspace/theory-sections`, for a repair `POST /v1/repairs/analyze`, `/solve`, `/changes` and `/sweeps`, and for a plate's setup `POST /v1/workspace/setup` and `/v1/workspace/setup-changes` (ADR-0143); for a repair's shape `POST /v1/repairs/shape-map` and `/v1/repairs/shape-changes` (ADR-0151), and after a result `POST /v1/workspace/suggestion` (ADR-0152); for a part (ADR-0177) `POST /v1/part-maps`, `/v1/part-setups`, `/v1/part-solves`, `/v1/part-designs`, `/v1/part-repairs`, each run's `GET /{job_id}`, and `POST /v1/workspace/theory-sections` with `about` `part`.
- `lib/part-tool-list.json` in the checkout, the API's list of the part agent's tools (`api/src/anisotropy_api/part_tools.py`, `GET /v1/part-tools`): one MCP tool per entry, with its words and input schema, and no code here per tool.
- `lib/coupon-form-definition.json` in the checkout, for the form's rows.
- The `mcp` Python SDK (2.3 or later, below 3) and `httpx`; `uv` to run it.
- No port, no file written, no sign-in. The last 8 solves and the last 4 parts read (each with its STEP file) are held in memory until the client closes the server.

## Evaluation

`cd mcp-server && uv run pytest` (38 tests, 2026-11-17): the tools through an in-process client against a stand-in for the API that answers with `tests/fixtures/studio/`; the extremes held to the fea package's own in the same result. `uv run python examples/ask.py` tries the server over stdin and stdout against a running API. Evidence and what is unverified: [ADR-0107](../decisions/ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md).

The repair's five tools (ADR-0136, 2026-11-21): `tests/test_server.py` asks them of a stand-in that answers with `tests/fixtures/repair/` (the engine's and the solver's own answers), and `tests/test_questions.py` puts the eight tool questions of `tests/assistant-questions/repair.json` to them. For a repair the rules sent to the client's model add: numbers only from the repair's tools; no strength, failure load, margin or verdict; one change at a time with the unit as written; a sweep's `answer`, `check` and `cautions` as written; why and how from the reference sections. Tried against a running API through the SDK's client, not from Claude Desktop or Claude Code.

A repair's shape (ADR-0151, 2026-12-01): `read_repair_shape` and `preview_repair_shape_change` are asked of a stand-in that answers with `tests/fixtures/repair-shape.json`, the API's own answers, which `api/tests/test_repair_shape_tools.py` holds to the API, and `tests/test_questions.py` puts the fourteen questions of `tests/assistant-questions/cad-repair-shape.json` to them. Rules 27 and 28: the sizes, counts and features read before a change; a width, depth or radius only from what the engine works out; a factor or an amount passed as said, never a size worked out; new plies' angles and a cover's overlap asked for, never chosen; the load and the bondline's numbers left to the repair's other tools. Not tried from Claude Desktop or Claude Code.

A part (ADR-0177, 2026-12-04): the seven part tools are registered from `lib/part-tool-list.json`; `tests/test_part_tools.py` holds each tool's schema shown and the one the SDK validates with to the list's, and tries every tool on the fea test library's public panel and wing against a stand-in that answers as the API did. With an API running (`ANISOTROPY_MCP_TEST_API`), it reads, checks and solves the panel on it and follows the solve to done. `tests/test_questions.py` puts the thirteen questions of `tests/assistant-questions/part-tools.json` to the tools. Not tried from Claude Desktop or Claude Code.

The one tool list (ADR-0183, 2026-12-08): `lib/tool-list.json` holds every tool a model may be offered, read here by id (`src/anisotropy_mcp/tool_list.py`). The coupon's and plate's eleven tools are still written by hand, and read their arguments' descriptions and the plate's and shape's change fields from it; `tests/test_tool_list_coupon_plate.py` holds what they show to the list and word for word to what they showed on main before the move (`tests/fixtures/tool-list/coupon-plate-mcp.json`).

## Out of scope and limits

- Not connected to Claude Desktop or Claude Code yet (UNVERIFIED); tried through the SDK's own client only.
- For a coupon, a preview only: no mesh convergence study, no CalculiX cross-check, no document, no full run, nothing written to a coupon's folder. A part's runs are jobs on the API, started only by the three part tools that are marked not read-only (ADR-0107 amendment 6).
- A local API only. The hosted site's sign-in is not carried.
- The client's model can still state a number no tool returned; the rules ask it not to and nothing checks.
- The lookup rules are a second copy of the page's (`lib/result-question.ts`); a change to one must be made in the other.
- The working is written for the first ply to fail by maximum stress and Tsai-Hill (ADR-0103); a model brought in as an Abaqus file (ADR-0105) is not reachable through the tools. A plate's supports and loads are read and a change previewed (ADR-0143); the engineer applies it on the page.

## Owner

Founder / engineering.
