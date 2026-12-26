# Anisotropy MCP server

A small program that lets an MCP client, such as Claude Desktop or Claude Code, use Anisotropy as tools (ADR-0107). The client starts it on your own machine and talks to it over stdin and stdout. Each tool asks the Anisotropy API running on the same machine, so the engine and the fea package compute every number. No port is opened and nothing is written to disk.

What you can ask for through it: the library's materials, a check of a coupon setup, a solve of the coupon by our kernel (a preview: no mesh study, no CalculiX cross-check, no document), the stress or strain at an element and a ply, where a quantity is largest, the facts and theory sections behind a "why", and the working behind the first ply to fail. For a coupon it starts no full run. A part read from a STEP file on your machine can be checked, solved, designed or repaired: each run is a job of minutes on the API, which the client follows with `part_job` (ADR-0177). Nothing of yours is changed.

## 1. Start the API

The server needs the API on this machine. From the repository root:

```
cd api
ANISOTROPY_RUN_RECORDS=off uv run uvicorn anisotropy_api.main:app --port 8000
```

In PowerShell, run `$env:ANISOTROPY_RUN_RECORDS = "off"` first, then the `uv run` command without the prefix. Leave it running. `ANISOTROPY_RUN_RECORDS=off` starts the API without its run-records database; with the database ([api/README.md](../api/README.md)) every tool call that reaches the engine is recorded with the actor `assistant`.

## 2. Try it without a client

```
cd mcp-server
uv run python examples/ask.py
```

It starts the server the way a client does, solves the form's example coupon and prints what each tool answered. If this works, the server works; what is left is telling your client where it is.

## 3. Connect a client

Both clients need the full path of this folder. The steps below follow the clients' own documentation as read on 2026-11-17; they were not tried in either client from here (UNVERIFIED).

**Claude Desktop.** Settings, Developer, Edit Config opens `claude_desktop_config.json` (on Windows `%APPDATA%\Claude\claude_desktop_config.json`, on macOS `~/Library/Application Support/Claude/claude_desktop_config.json`). Add the server under `mcpServers`, with your own path, then quit and reopen Claude Desktop:

```json
{
  "mcpServers": {
    "anisotropy": {
      "command": "uv",
      "args": ["run", "--directory", "C:\\path\\to\\anisotropy-ai\\mcp-server", "anisotropy-mcp"]
    }
  }
}
```

A path on Windows needs each backslash doubled inside the JSON. If the tools do not appear, the server's own messages are in `mcp-server-anisotropy.log` in Claude Desktop's `logs` folder.

**Claude Code.** In a terminal:

```
claude mcp add anisotropy -- uv run --directory /path/to/anisotropy-ai/mcp-server anisotropy-mcp
```

Then `/mcp` inside Claude Code lists it.

Then ask, for example: "Run a [45/0/-45/90]s IM7/8552 tension coupon, 250 by 25 mm with 56 mm tabs, pulled 1 mm, and tell me which ply fails first."

## Settings

| Variable | Meaning | Default |
| --- | --- | --- |
| `ANISOTROPY_API_URL` | Where the API is. Plain `http` is taken only for this machine (`127.0.0.1`, `localhost`, `::1`); no user, password or query may be in it. | `http://127.0.0.1:8000` |

The hosted site sits behind a sign-in, which this server does not carry: it reaches an API that needs none, the one on your machine.

## Tools

| Tool | What it returns | Asks the API |
| --- | --- | --- |
| `list_materials` | The library's materials and whether a coupon setup can name each | `GET /v1/materials` |
| `material_values` | The SI values the engine would use for a material, each with its page | `GET /v1/materials/{id}` |
| `search_references` | The one search on any project (ADR-0211): every page, the library's materials in words (never a value) and our own worked examples, what each support and load means and how a part's setup states it (ADR-0216), each kind of bonded repair and joint (ADR-0217), the named airfoils (ADR-0218), published finite element examples set up in our form (ADR-0211 amendment 1), and published repairs told in our own words with their report and page, never their numbers (ADR-0242), each result with its kind and source | `POST /v1/workspace/theory-sections` with `about` `all` |
| `find_designs` | The design library's closest designs to the words, and to a part read with `read_part` (ADR-0214), each with why, how close and its named sizes | `POST /v1/designs/find` |
| `find_past_jobs` | Your own past jobs closed as verified that are closest to the words, and to a part read with `read_part` (ADR-0222 amendment 3): each as a starting point to propose, with why, what limited it and who closed it, and no value of its result | `POST /v1/past-jobs/find` |
| `describe_coupon_form` | The rows a setup is made of, what this API offers, and an example | `GET /v1/coupon-tests`; the rows are `lib/coupon-form-definition.json` |
| `check_setup` | The setup check, item by item, with the rows to change | `POST /v1/coupon-jobs/check` |
| `solve_coupon` | The check and our kernel's answer, the package's sentences, and a `result_id` | `POST /v1/coupon-jobs/live` |
| `result_values` | Stresses and strains of one element, ply by ply, and what each criterion says there | nothing: read from the result the server holds |
| `result_extreme` | Where a quantity is largest, per ply and overall, with the plies tied | nothing |
| `explain_result` | The result's fact sheet, the package's sentences and the theory sections a question finds | `POST /v1/workspace/theory-sections` (the question alone) |
| `show_working` | The formulas with the numbers put in, for the first ply to fail; one step alone with `step` (strain, stress, criterion, loading) | nothing |

The server keeps the last 8 solves of a session in memory and forgets them when the client closes it.

### A part's tools, from the API's list

The part agent's tools are not written here: the server registers one tool per entry of `lib/part-tool-list.json`, with the entry's name, words and input schema. That file is the API's own list (`api/src/anisotropy_api/part_tools.py`, also served at `GET /v1/part-tools`), written by `uv run --project api python scripts/export-part-tools.py` from the repository root; a test fails when the two differ. A tool added to the list is a tool here with no code. They are listed before the tools above.

| Tool | What it does | Asks the API |
| --- | --- | --- |
| `read_part` | Reads a STEP file (`.step` or `.stp`, at most 5 MB) by its full path on this machine into a part map, and holds the file and the map under a `part_id` (`p1`, `p2`, ...). The path and the file are never said back | `POST /v1/part-maps` |
| `check_part_setup` | Checks a setup stated on the part's map: ready, or each problem where it is, with each region's thickness, stiffness and mass | `POST /v1/part-setups` |
| `read_part_model` | Reads the part's whole model before acting: shape, layups, supports and loads with their sums and a rigid body check, the mesh a solve will make and where it is too coarse, what is missing | `POST /v1/part-readings` |
| `solve_part` | Starts the part's static check as a job (not read-only); a setup that is not ready starts nothing and says its problems | `POST /v1/part-solves` |
| `design_part_layup` | Starts a layup design for a strength ratio and a ply limit as a job (not read-only) | `POST /v1/part-designs` |
| `repair_part_wall` | Starts a repair on one wall as a job (not read-only) | `POST /v1/part-repairs` |
| `part_job` | Follows a run by its kind (`solve`, `design`, `repair`) and `job_id`: its stage while it runs, its result when done | `GET /v1/part-solves/{id}`, `/v1/part-designs/{id}`, `/v1/part-repairs/{id}` |
| `search_part_references` | The sections of the part's theory and reference pages a question finds, with their text | `POST /v1/workspace/theory-sections` with `about` `part` (refused by the API until slice 7a joins) |

The server keeps the last 4 parts read in a session in memory, with their files, and forgets them when the client closes it.

## Tests

```
uv run pytest
```

The tests call the tools through an in-process MCP client against a stand-in for the API that answers with the result files the browser tests use (`tests/fixtures/studio/`).

The part tools' tests (`tests/test_part_tools.py`) run against a stand-in that answers as the API answered the fea test library's public panel and wing. With an API running, they also run on it:

```
ANISOTROPY_MCP_TEST_API=http://127.0.0.1:8000 uv run pytest -q tests/test_part_tools.py
```

That run reads, checks and solves the public panel through the server (the fea environment with its mesher must be installed: `uv sync --extra mesh` in `fea/`), and with `ANISOTROPY_WRITE_MCP_FIXTURES=1` writes the stand-in's `tests/fixtures/part-answers.json` again.
