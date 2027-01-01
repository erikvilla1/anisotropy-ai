# Chunk 1: call the laminate engine over HTTP

This local API accepts one material, a bottom-first ply stack and six explicit load resultants. It returns the engine's A, B, D stiffness matrices, mid-plane strains and curvatures as JSON. The existing engine computes every engineering result.

Chunk 3 adds `POST /v1/laminates/prescribed-curvature`: known forces and explicit curvature in, required moments and a numerical forward check out. Use `examples/flat-cross-ply.json`; see the [chunk 3 walkthrough](../docs/walkthroughs/chunk-3-constrained-analysis.md). The original forward endpoint below keeps its existing contract.

## A laminate problem in its own units (ADR-0060)

`POST /v1/laminates/solve` takes the chat's laminate problem with every value as `{"value": 147, "unit": "GPa"}` in any unit the engine's table lists (`engine/src/anisotropy_engine/units.py`), a library material or your own constants, the layup bottom ply first, the ply thickness, the six load resultants and `report_units` (`SI`, `mm-MPa`, `US` or `psi`), converts each value into a case in that system, runs the case solver and returns every result in that system with its unit labels, the stack summary, first-ply failure by every criterion the inputs support and the explanation. Example request: `tests/test_laminate_problems.py::homework`.

## The whole engine in one call (chunk 5)

`POST /v1/cases/solve` takes a problem in the engine's case format, either as a JSON object under `case` or as the text of a `.toml` case under `toml`, and returns every result the case determines in the case's own units: stiffness and compliance, any of the seven applied forms including mixed conditions and a temperature change, library and several materials, first-ply failure by every criterion the inputs allow, plate buckling, and the answer-key comparison when the case has `[expected]`. Validation messages are the engine's own. Example: `examples/case-library-axial-check.json`; format: `../engine/validation/README.md`; see [the note](../docs/api-case-endpoint-2026-10-11.md) and ADR-0024.

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/v1/cases/solve' -ContentType 'application/json' -Headers @{ 'X-Anisotropy-Actor' = 'founder-terminal' } -InFile 'api/examples/case-library-axial-check.json' | ConvertTo-Json -Depth 10
```

The `X-Anisotropy-Actor` header is required on all three analysis endpoints: it says which client sent the request (`founder-terminal`, `calculator`, `founder-agent`, `assistant` or `test`; `founder-agent` is the founder's own tooling outside this repository, ADR-0028) and is stored with the run. Every request that reaches the engine is recorded, solved or rejected; the response carries the record's id as `run_id` and in the `X-Anisotropy-Run-Id` header, and `GET /v1/runs/{run_id}` returns the record: the request as received, which endpoint answered, versions, the response or the error (ADR-0026).

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/v1/runs/<run_id>' | ConvertTo-Json -Depth 10
```

`GET /v1/runs` lists the newest runs first, one summary line each (id, time, actor, endpoint, status, versions, input digest, error), narrowed by `actor`, `endpoint`, `status`, `since` (inclusive) and `until` (exclusive, both with a timezone offset such as `2026-10-14T00:00:00Z`), and `limit` (1 to 500, default 50). An unknown actor or status is refused, not answered with an empty list.

```powershell
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/v1/runs?actor=calculator&since=2026-10-14T00:00:00Z&limit=20' | Format-Table run_id, created_at, actor, endpoint, status
```

## Library materials (chunk 4)

`GET /v1/materials` lists every dataset of the cited material library; `GET /v1/materials/im7-8552` (optionally `?dataset=...`) returns the SI values the engine would use with the page of each. Either analysis endpoint accepts `"material": {"library_id": "im7-8552", "dataset_id": null}` in place of explicit constants, and the response then carries `material_provenance`. See [the loader note](../docs/material-loader-2026-10-10.md) and ADR-0020.

## Coupon jobs (ADR-0050)

A coupon job takes a filled-in coupon input form, or a coupon that already has its specs, to its package in the background. It runs `fea/tools/run_coupon.py` (ADR-0049) through `uv run --project fea`, the same command as in a terminal, so the machine needs uv, the fea environment and CalculiX. One job runs at a time.

```text
POST /v1/coupon-jobs                   {"form_name": "x.xlsx", "form_base64": "...", "run_by": "Erik Villa"}  -> 202, Location
                                       or {"coupon": "AS4-UNT-L2", "run_by": "Erik Villa"}; options replace, pdf, theory
GET  /v1/coupon-jobs/{job_id}          state (running, done, stopped, refused), the end of the console, the files once done
GET  /v1/coupon-jobs/{job_id}/package  the package as a zip, once done
POST /v1/coupon-jobs                   {"values": {...the form's rows by key...}, "run_by": "Erik Villa"}  -> 202 (the studio's input, ADR-0051)
POST /v1/coupon-jobs/check             {"values": {...}}  -> the setup checklist and the preview, without a run
POST /v1/imported-models?units=mm-MPa  <the .inp file>   -> a model brought in as a file: refused, read or solved (ADR-0105); nothing kept
GET  /v1/coupon-jobs                   the jobs, newest first (behind the sign-in, the requester's own: ADR-0104)
GET  /v1/coupon-jobs/{job_id}/files/{key}  one file by key (fields, explanation, checklist, preview while it runs; every key once done)
GET  /v1/coupon-jobs/{job_id}/qa       the run's quality checks and its verdict, to the job's owner only (ADR-0137); unchecked until it is done
GET  /v1/projects                      the requester's workspace projects, last changed first (ADR-0062 part 6; 503 with run records off)
PUT  /v1/projects/{id}                 {"kind": "fea", "name": "...", "content": {...}, "form_version": "0.6", "units": "mm-MPa"}  -> 201 created, 200 replaced
GET  /v1/projects/{id}                 the project with the jobs started for it
PATCH /v1/projects/{id}                {"name": "..."}
GET  /v1/conversations                 the requester's conversations, last changed first, without what was said (ADR-0235; ?kind=joint)
PUT  /v1/conversations/{id}            {"kind": "joint", "name": "...", "content": {"entries": [...], "values": {...}}, "base": 3, "writer": "..."}  -> 201, 200, or 409 when changed elsewhere
GET  /v1/conversations/{id}            one conversation with what was said
DELETE /v1/conversations/{id}          the conversation is gone
GET  /v1/coupons                       every coupon on this machine, from its spec and case page (behind the sign-in, those the requester's jobs alone have run)
GET  /v1/coupons/{name}/values         a coupon's rows as the values object the studio edits
POST /v1/coupon-jobs/{job_id}/explain  {"kind": "result" | "setup"}  -> the explanation and who wrote it (ADR-0052)
```

`uv run python examples/coupon_job.py <filled form>.xlsx --run-by "Erik Villa" --actor founder-terminal` does all three from a terminal: it prints each step as the job reaches it and saves the package zip (`--api` for another address, `--out` for another folder).

Every request needs the `X-Anisotropy-Actor` header. A second job while one runs gets 409. A job's status is kept in memory until the API stops. When a job ends, its receipt is a run record with endpoint `/v1/coupon-jobs`, solved or rejected; the record keeps the form's name and SHA-256, and the tool files the form itself in the coupon's `team/<date>/` folder. A values object is recorded by its digest the same way, and a check by the values' digest too (ADR-0050 amendment 1). The studio's own requests carry the actor `studio` (migration 0004). The status of a running job says its stage and the files made so far. The assistant is off unless `ANISOTROPY_ASSISTANT_PROVIDER`, `ANISOTROPY_ASSISTANT_MODEL` and `ANTHROPIC_API_KEY` (or `ANTHROPIC_AUTH_TOKEN`) are set; off, the template writes every explanation and no request leaves the machine.

## A round trip through Abaqus from one sentence (ADR-0094, step 4)

`uv run python -m anisotropy_api.abaqus_round_trip "build this coupon in Abaqus and compare" --coupon <coupon>.toml --folder <work>` runs on the machine that has Abaqus and is no endpoint. It asks `fea/tools/abaqus_tools.py` which of its three tools (build, run, send) are done in the folder, lets the assistant choose among those left, and starts the tool's `plan` with the chosen names. With `ANISOTROPY_ASSISTANT_PROVIDER` set (ADR-0052), the model is given the sentence, the tools' names and descriptions and which are done, and answers with names in a fixed schema; `tool_guard` keeps the names on offer, once each, in the tools' own order. With it unset, or when the model gives no answer, every step that is not done runs and the command says the words were not read. The model sees no file, path, coupon or result, and nothing it writes reaches a command. The exit code is the tools' (0 the bundle agrees with ours, 1 it differs, 2 refused or nothing chosen). Tests: `tests/test_abaqus_round_trip.py`, with a stub client and a stand-in for the tools.

## Uploads from Abaqus (ADR-0094, step 5)

```text
POST   /v1/upload-tokens                 {"name": "..."}; the answer holds the token, this once
GET    /v1/upload-tokens                 the requester's tokens, never a token itself
DELETE /v1/upload-tokens/{id}            cancel one; a bundle sent with it is refused from then on
POST   /v1/abaqus-uploads                the bundle's zip as the body [?job_id=<a finished coupon job>&may_train=true]
POST   /v1/connector/uploads             the same, from the connector, with  Authorization: Bearer <token>
GET    /v1/abaqus-uploads                the requester's uploads; a founder sees every owner's [?job_id=<a coupon job>&mine=true]
GET    /v1/abaqus-uploads/{id}           one upload with what the check found and the comparison
GET    /v1/abaqus-uploads/{id}/bundle    the bundle as sent, the same bytes [?actor=<actor>, for a link, which carries no header]
POST   /v1/abaqus-uploads/{id}/compare   beside a run of ours again [?job_id=...]
POST   /v1/abaqus-uploads/{id}/document  write the comparison as a PDF when it is not kept yet; the answer names the file
GET    /v1/abaqus-uploads/{id}/document  that PDF [?actor=<actor>, for a link]
DELETE /v1/abaqus-uploads/{id}           the bundle and its row, gone
GET    /v1/abaqus-exchange               what the page's card may offer: uploads kept, the connector's route open, the limits
GET    /v1/abaqus-connector              the connector's files as one zip
```

A bundle is what `fea/tools/anisotropy_connector.py` writes under the user's own Abaqus. The API judges it with `fea/tools/abaqus_upload.py check`, the same command a person runs; a file that breaks the format is refused with every reason, 422, and nothing is stored. A bundle is stored as one object, `uploads/<id>/bundle.zip`, in the bucket when one is named and under `.local/abaqus/` otherwise, and its row in `abaqus_uploads` names its owner: the signed-in email behind Cloudflare Access, the actor locally, as a project's. Only the owner opens, downloads, compares and deletes it; to anyone else it does not exist (404). The founders named in `ANISOTROPY_FOUNDER_EMAILS` list, open and download every upload and change none.

The comparison is `abaqus_upload.py compare` beside a finished coupon job's own files, taken from that job's package. The job is the one `job_id` names, or with none the owner's newest finished job of the coupon the bundle names. It runs inside the upload's request; when it cannot be made, the upload stands and `not_compared` says why. The verdict and every number are that command's. No run record is written for an upload: run records are read by every signed-in user, and an upload is private.

The comparison as a PDF (step 7) is written by `docs/models/upload.py` from the comparison the row keeps and from nothing else, at the first ask, and kept beside the bundle as `uploads/<id>/compared-<time of the comparison>.pdf`. The owner and the founders read it; anyone else gets 404. After a new comparison the next ask writes a new document and deletes the old; deleting the upload deletes both. 409 when there is no comparison to print, 503 when the PDF could not be compiled (Tectonic is in the hosted image; without it the answer says so) or kept. It is never added to a run's package.

A token is 256 random bits after `anisotropy_upload_`. It is in the answer that creates it and nowhere after: the table keeps its SHA-256. The connector sends with it: `abaqus python anisotropy_connector.py <job>.odb --units mm-MPa --send http://127.0.0.1:8000 --token-file <file>`. Behind Cloudflare Access the connector's route needs Access's token like every other, unless `ANISOTROPY_CONNECTOR_UPLOADS=on`, which lets that one POST through to be checked by the upload token alone; the Access application then needs a bypass policy for `/api/v1/connector/uploads`. Limits: a bundle of 50 MB as sent, 100 stored uploads and 10 live tokens per person. Tests: `tests/test_abaqus_uploads.py`, against the test database, with the real check and comparison; they are skipped without `TEST_DATABASE_URL` or `uv`.

## Database (run records, ADR-0025)

Run records will be stored in a local PostgreSQL 17 that Docker runs from `docker-compose.yml` at the repository root. Docker Desktop must be running. Copy `.env.example` to `.env`, set `POSTGRES_PASSWORD` (Compose refuses to start without it) and then, from the repository root:

```powershell
docker compose up -d        # start; `docker compose ps` shows "healthy" when ready
docker compose exec db psql -U anisotropy -d anisotropy   # SQL prompt inside the server; \q to leave
docker compose down         # stop, keep the data
docker compose down -v      # stop and wipe the data
```

Then create the tables (once, and again after every new migration):

```powershell
cd api
uv run alembic upgrade head
```

### Hosted on Neon (ADR-0056, ADR-0025 amendment 1)

The same code runs against Neon's hosted PostgreSQL with a changed address. The repository root is linked to the Neon project by the git-ignored `.neon` file and declares its services in `neon.ts`; the Neon CLI (`npm i -g neon`, `neon login` once in a browser) writes the branch's addresses into `.env`:

```powershell
neon deploy                 # applies neon.ts to the linked branch and writes DATABASE_URL, DATABASE_URL_UNPOOLED and NEON_BRANCH into .env
cd api; uv run alembic upgrade head   # migrates over the unpooled address
```

`DATABASE_URL` is the pooled address (`-pooler` in the host) for the API's own traffic; `DATABASE_URL_UNPOOLED` is used by the migrations whenever it is set, because a pooled connection does not keep session state between statements. Neon writes plain `postgresql://...?sslmode=require` addresses; `settings.sqlalchemy_url` routes them to psycopg, the one driver installed, and refuses any other driver by name. `neon checkout <name> --create` makes a copy-on-write branch of the data and points `.env` at it; `neon checkout production` points back. The tests keep `TEST_DATABASE_URL`, which `neon` never writes.

The API reads `DATABASE_URL` at startup, from the environment or the nearest `.env` found by walking up from the current directory. It refuses to start when the variable is missing, the server is unreachable or the table is absent, and each refusal names the fix. For an experiment without recording, set `ANISOTROPY_RUN_RECORDS=off` on purpose; the browser test does this. The tests use `TEST_DATABASE_URL` (the `anisotropy_test` database, created when the Docker volume is first initialised) and are skipped with a stated reason when it is absent. If the database stops answering while the API runs, a solve returns 503 and no result: a result without its record is not delivered (ADR-0026).

## What the model costs (ADR-0120)

Every call the assistant makes to the language model leaves one row in `model_calls`: when, who asked (the signed-in email; empty for nobody), from which client, what for, the model that answered, the tokens it was billed for and the cost in US dollars at the price list of the day (`model_costs.PRICES`, dated `PRICES_AS_OF`). The hidden thinking is billed as output: `thinking_tokens` is the part of `output_tokens` it took. `answer_characters` is the length of the answer we received, and `run_id` the run of the request.

Three views read it, in UTC as the provider's usage page and invoices are:

```sql
SELECT * FROM model_costs_by_person;    -- each month and person: calls, what they used, tokens, cost
SELECT * FROM model_costs_by_feature;   -- each week and feature: hidden thinking share and cost per call against the four weeks before, and a flag
SELECT * FROM model_costs_by_day;       -- each day and model: what to set beside the provider's usage page for the key
```

Or, from the repository root, with `DATABASE_URL` (or `DATABASE_URL_UNPOOLED`) pointing at the database:

```powershell
uv run --project api python -m anisotropy_api.cost_report               # this month
uv run --project api python -m anisotropy_api.cost_report --month 2026-11 --weeks 8
```

A week whose `flag` starts with "look" cost more than 30% more per call, or thought more than 30% more, than the four before it: see whether the model, the effort or a prompt changed that week (`git log`), else ask the provider. Once a month, set the month's total by model beside the provider's usage page for the key; they should agree within a few percent. When a price changes or another model is named, update `PRICES` and `PRICES_AS_OF`; until then the report counts the calls it could not price.

The report's last table is the prompt cache, by source (ADR-0220): of the tokens the model was sent, how many were read from the provider's cache and how many were written to it. Every call marks its instructions for that cache, so the read share on the `live` row is the share of the prompt people's requests did not pay full price for. A `live` row at 0 % in a month with requests close together means the mark has stopped working: look at what changed in `ClaudeAssistant._ask`.

### The monthly report (ADR-0120 amendments 1 and 2)

On the 1st of each month a scheduled session of Claude reads last month's views and writes a short report as a row of the Notion database "Model cost reports", under Expenses, with one line and the link in the project: the total and the month before, who used most and for what, flagged weeks with what changed in them, unpriced models, and suggestions. It reads through a login that can see the three views, and the guards' weekly counts (`assistant_guards_by_feature`, ADR-0139), and nothing else. Make it once, or again to replace its password, from the repository root with the Neon CLI signed in:

```powershell
$env:DATABASE_URL_UNPOOLED = neon connection-string production
uv run --project api python scripts/create-cost-reader.py | Select-Object -Last 1 | Set-Clipboard
```

The address is its last line; the pipe puts it on the clipboard without showing it. Paste the whole of it, from `postgresql://` to the end, into the project's cloud environment as `COST_READER_DATABASE_URL` (Project settings, Cloud environment, the gear), never into a chat, a file here or a GitHub log. The environment's network access must allow the address's host (the part after `@`, up to the `/`). A new session picks the address up.

The Assistant check, the practice runs and the speed probe keep what they spent as rows of source `check` (ADR-0120 amendment 3, `scripts/record-check-spend.py`) through a second login, `check_writer`, which may insert into `model_calls` and do nothing else. Make it, or replace its password, the same way with `scripts/create-check-writer.py`, and paste its address into the repository secret `CHECK_COST_DATABASE_URL`. Changing the secret alone leaves the old password working; the script replaces it.

## Run it

From the repository root, in PowerShell:

```powershell
cd api
uv sync --locked
uv run uvicorn anisotropy_api.main:app --host 127.0.0.1 --port 8000
```

Or in the solver image, which carries the API with CalculiX, Gmsh and Tectonic and listens on port 8080 (ADR-0056, [docker/README.md](../docker/README.md)): `docker build -t anisotropy-solver .` then `docker run --rm -p 8080:8080 -e ANISOTROPY_RUN_RECORDS=off anisotropy-solver`; `GET /healthz` answers `{"status":"ok"}` without the database.

Behind Cloudflare Access (ADR-0056): with `ANISOTROPY_ACCESS_TEAM_DOMAIN` (the team's domain, `<team>.cloudflareaccess.com`) and `ANISOTROPY_ACCESS_AUD` (the Access application's audience tag) set, every request but `GET /healthz` and a CORS preflight must carry the `Cf-Access-Jwt-Assertion` token Access adds, checked against the team's published keys; a request without a valid one is refused with 401, and the signed-in email is recorded as `user_email` on every run (ADR-0026 amendment 1, migration 0005). `ANISOTROPY_ALLOWED_ORIGINS` (comma-separated origins) replaces the local CORS origins. Unset, nothing changes.

Places and made runs (ADR-0252, migration 0047): `places`, `place_requests` and `solver_runs` are written by `anisotropy_api.solver_data`. From `fea/`, `uv run python -m anisotropy_fea.made_runs --places places.jsonl` writes every place of our library parts and `--seed 1 --numbers 0:100 --out runs.jsonl` makes runs; from `api/`, with `DATABASE_URL` set, `uv run python -m anisotropy_api.solver_data --host <the database's host> --places places.jsonl --runs runs.jsonl` loads them and refuses any other host. A run already held is not written twice. No route reads or writes these tables yet.

Durable outputs (ADR-0050 amendment 2): with `ANISOTROPY_R2_BUCKET`, `ANISOTROPY_R2_ENDPOINT`, `ANISOTROPY_R2_ACCESS_KEY_ID` and `ANISOTROPY_R2_SECRET_ACCESS_KEY` set (all four or none), every done job's files, its package zip and the coupon's whole folder go to the bucket under `coupons/<coupon>/`, the coupons come back from the bucket into `.local/fea/` when the API starts, and `GET /v1/coupon-jobs/{id}/files/{key}` and `/package` answer with a redirect to a ten-minute link there. Behind Cloudflare Access a signed-in person's coupons go under `owners/<key>/coupons/<coupon>/` and `.local/fea-owners/<key>/` in their place, `<key>` a digest of their email (ADR-0106); the tools are started with that folder in `ANISOTROPY_COUPONS_ROOT`, which the API sets itself and no deployment needs to. With run records on, the `jobs` table (migration 0006) keeps every job's status, so a job is still listed after the API restarts, and one that was running when the API stopped shows as `stopped` with the reason. Without the store, the files stay on the disk as before.

Per-user limits (ADR-0056, stage 5): with `ANISOTROPY_JOBS_PER_USER_PER_DAY` set to a whole number, a person (the signed-in email, or the actor when there is none) may have one coupon job running at a time and start at most that many a day, UTC, counted in the `jobs` table; a request past either is refused with 429 and the reason, which the studio's chat shows. It needs run records on, and is refused at startup otherwise. Unset, there is no per-user limit; the one-job-at-a-time 409 stays.

The reference search's embedding model (ADR-0178): `python3 scripts/fetch-embedding-model.py` fetches the files pinned in `api/embedding-model.json` by revision and checksum into `ANISOTROPY_EMBEDDING_DIR` (default `~/.cache/anisotropy/embedding`); `--check` only checks them. Without them the wing's and the part's searches rank by words alone and the API says so once; with `ANISOTROPY_EMBEDDING_REQUIRED=1` (the image, CI's api job) the API does not start. `cd api && uv run python tests/reference_questions.py` prints how every scored question file `api/tests/fixtures/*-reference-questions.json` ranks by words and by both.

Open <http://127.0.0.1:8000/docs>. This is FastAPI's interactive API explorer. Expand `POST /v1/laminates/response`, select **Try it out**, paste `examples/zero-degree-tension.json`, and select **Execute**. The page displays the HTTP status and response JSON. Stop the server with Ctrl+C.

Or, from a second PowerShell terminal at the repository root:

```powershell
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/v1/laminates/response' -ContentType 'application/json' -Headers @{ 'X-Anisotropy-Actor' = 'founder-terminal' } -InFile 'api/examples/zero-degree-tension.json' | ConvertTo-Json -Depth 10
```

The example's material numbers cite Daniel & Ishai Table A.4 and match the existing analytical practice case. Its thickness and load are constructed practice inputs, not test measurements. At zero degrees, the axial strain should be approximately `0.0006802721088435374`; the integration test checks this against the independent uniaxial compliance relation.

## Follow one request through the code

1. **Uvicorn** listens on local port 8000 and hands the HTTP request to **FastAPI**.
2. FastAPI routes `POST /v1/laminates/response` to `analyze_laminate()` in `src/anisotropy_api/main.py`.
3. Before that function runs, **Pydantic** reads the JSON into `AnalysisRequest` from `schemas.py`. It checks required fields, finite numbers, positive moduli/thicknesses, explicit units and unknown fields. `validate_compliance()` reuses the engine's material-validity check.
4. `MaterialInput.to_engine()` and `LoadInput.to_engine()` map the accepted fields into the engine's `Lamina` and `Loads` objects. `Ply` combines each supplied angle and thickness with the material.
5. The existing `abd_matrices()` integrates ply stiffness through the thickness. Its A matrix describes stretching, B describes stretching/bending coupling, and D describes bending stiffness. `midplane_response()` solves the existing ABD system for strain and curvature using **NumPy**.
6. `AnalysisResponse` checks the output shapes and finite values. Arrays become ordinary lists so FastAPI can return JSON, a text format of named fields, lists and numbers.

The API does not implement new laminate equations. `invalid_request()` returns the location and reason for an invalid field with HTTP status 422. Numerical failures also produce 422 rather than an apparent successful calculation. HTTP status 200 means the request completed; it does not establish experimental validity.

## Input and output contract

- `unit_system` must explicitly be `SI_BASE`: moduli in Pa, thickness in m, forces per width in N/m, and moments per width in N*m/m. This is different from the calculator's `SI` display/input scale (GPa, MPa, mm). No conversions are performed by this endpoint.
- Every material value and `source_reference` is required. The source text is supplied by the caller and echoed; the API does not verify that citation or load a curated dataset yet.
- Plies are bottom face first. Angles are degrees, counterclockwise from x to the fibers. All plies use the one supplied material.
- All six components `Nx`, `Ny`, `Nxy`, `Mx`, `My`, `Mxy` are required; enter `0` explicitly for unused components. Signed loads and angles are supported.
- Strings such as `"147e9"`, booleans in numeric fields, NaN/Infinity, empty stacks and unknown fields are rejected.
- Outputs: `A_N_per_m`, `B_N`, `D_N_m`; `midplane_strain = [epsilon_x, epsilon_y, gamma_xy]`; `curvature_per_m = [kappa_x, kappa_y, kappa_xy]`. Shear strain uses the engineering convention.
- `inputs` echoes the accepted request; `engine_version` identifies the installed package release. This is not a persistent run record or a code/dataset fingerprint.

## Libraries and their boundaries

| Library/tool | Job | Where it belongs |
| --- | --- | --- |
| FastAPI | HTTP routing, JSON responses, OpenAPI schema and interactive `/docs` | API only |
| Pydantic | Typed input/output contracts and validation | API and existing engine |
| Uvicorn | Runs the HTTP server | API only |
| NumPy | Matrix arithmetic and solves; API also checks results for finite numbers | Existing engine and API boundary |
| pytest + HTTPX2 | Send test requests to the app and check its behavior | Development/test only |
| uv | Installs the local packages and locked dependencies; runs commands | Development/runtime tooling |

`api/pyproject.toml` lists direct dependencies. `api/uv.lock` pins the resolved versions. `tool.uv.sources` points to `../engine`, so the API imports the existing engine package. The engine retains its own environment and does not depend on FastAPI. Current Starlette's TestClient prefers HTTPX2; using HTTPX emits a deprecation warning in the installed release.

## Check it

```powershell
cd api
uv run pytest -q
uv run pytest -q tests ../engine/tests
```

The combined command also verifies the engine under the API's dependency versions. CI runs the API's contract tests as a separate job. See [the evaluation record](../docs/evaluations/api/2026-10-03-api-chunk-1.md).

## Chunk boundary

This chunk provides local stiffness and deformation calculations only. The [chunk 2 calculator](../docs/walkthroughs/chunk-2-calculator.md) now calls it from the website. CORS permits JSON POST requests from `http://localhost:3000`, `http://127.0.0.1:3000`, `http://localhost:3001` and `http://127.0.0.1:3001`, without credentials. Restart the API after code changes. CORS is a browser policy, not authentication.

Curated material loading, ply-stress/failure endpoints, saved runs and the AI assistant are future chunks. No authentication or deployment controls are implemented; run on loopback for local development. The API inherits the engine's flat-laminate CLT scope and physical limitations.

Read [ADR-0011](../docs/decisions/ADR-0011-local-laminate-api.md) for the choices and [the component card](../docs/components/api.md) for the system-level boundary.
