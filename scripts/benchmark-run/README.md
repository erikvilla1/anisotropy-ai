# Benchmark run

A benchmark's frozen problem statement given to the product's own AI with the real model, as a customer gives it (ADR-0179). The
workflow `.github/workflows/benchmark-run.yml` builds the page and the API of one commit (the live one unless another is named) with
CalculiX, Gmsh and a database, and `run.ts` types the statement into the chat in a real browser. Nothing here judges: no reference
value is in the repository, and the runner compares the transcript with the private reference values elsewhere.

## A statement

`tests/benchmark-statements/<id>/`:

- `statement.md`: the problem as the customer writes it. A line `---` alone splits it into messages, sent in order. The chat's box
  and the planner (`PlanRequest.ask`) both take 6,000 characters of one message (`MAX_MESSAGE`, ADR-0144 amendment 4), so a statement
  that fits is one message, as a customer pastes it, and only a longer one is split where a customer would send the next message;
  the run refuses a message over 6,000 before it starts.
- At most one STEP file (`.step` or `.stp`) of plain geometry: the run starts on the part page, where the start box's "Bring a part
  (STEP)" link takes a customer, and drops it there, then waits for the walls to be read before it writes.
- Without a STEP file the run starts where a customer with no file starts on the site, the workspace's start box (`/workspace`): each
  message is typed there until one opens a page (that page's chat answers it, and the rest are sent there), a question the box asks back
  under it is answered by the next message, and the run stops, saying why, when the box makes no first draft or asks which section
  should take it.
- `run.json` (optional): `{"page": "/workspace/fea"}` to start on another page of the workspace instead.

Only the statement and its STEP file live here, and they are public. Their source, reference values, pass marks, examiner notes,
results, comparisons and anything from a licensed run never go in this repository or in a workflow's log or artifact.

## What the run does

It sends each message and waits for the answer. Each plan the AI proposes is approved exactly as proposed, as a customer approves it,
and each approval is a turn of the transcript; it waits for every step's solve to end. Nothing is edited, rejected or typed that the
statement and the runner's answers do not say. It stops when every message is sent and the page stands still, at the 12th approval,
or at its time limit (`minutes`, 240 by default). When the AI's last word is a question back, the run says so; the runner answers in
the next run's `replies`, and the whole conversation runs again from the start with those answers after the statement, so each run is
reproducible from its inputs.

## Start a run

From the Actions tab ("Benchmark run", Run workflow), or:

```sh
gh api -X POST repos/erikvilla1/anisotropy-ai/actions/workflows/benchmark-run.yml/dispatches -f ref=main \
  -f 'inputs[statement]=B03-pagano-cross-ply-plate' -f 'inputs[replies]=["Yes, go ahead."]'
```

Inputs: `statement` (the folder's name), `replies` (a JSON list of strings, `[]` by default), `commit` (empty: the newest commit
Deploy put live; a named commit must be on main), `calls` (the most model calls, 80 by default; past it the API answers as the site does past its cap) and `minutes`.
The statement and this runner come from the branch the workflow is started on, so a statement added after the live commit runs on it.

## Read a run

The log prints in the clear only counts, times and the model's cost (`summary.json` and "Model calls: N, cost $X"). Everything else is
one block encrypted to `transcript-recipient.pem`, whose private half only the benchmark runners hold, never in this repository or in a
secret a job can read:

- `transcript.md` and `transcript.json`: each turn, what was sent or pressed, the chat and the page as they then stood;
- `network.jsonl`: every request the page made of the API with its answer (the AI's plans, their steps and every job), long strings and
  lists cut;
- `screens/*.jpg`, `model-calls.csv` (each call's tokens and cost), `api.log` and `preview.log`.

```sh
run=$(gh api "repos/erikvilla1/anisotropy-ai/actions/workflows/benchmark-run.yml/runs?per_page=1" --jq '.workflow_runs[0].id')
job=$(gh api "repos/erikvilla1/anisotropy-ai/actions/runs/$run/jobs" --jq '.jobs[0].id')
gh api "repos/erikvilla1/anisotropy-ai/actions/jobs/$job/logs" | sed 's/^[0-9T:.Z-]* //' \
  | sed -n '/-----BEGIN CMS-----/,/-----END CMS-----/p' > run.pem
mkdir -p out && openssl cms -decrypt -binary -inform PEM -in run.pem -inkey <the private key> | tar xz -C out
```

The same block is the run's artifact `benchmark-run` (`benchmark-run.pem`), kept 90 days.

## Locally

With the API on port 8000 and the site built against it on port 3001 (`npm run build` with
`NEXT_PUBLIC_ANISOTROPY_API_URL=http://127.0.0.1:8000`, then `npm run preview`):

```sh
npx tsx scripts/benchmark-run/run.ts --statement tests/benchmark-statements/B01-lekhnitskii-open-hole --out benchmark-out
```

`BROWSER_PATH` names a Chromium to use; without a model key the planner answers that plans are not available, which still shows the
file read and the messages sent. `npx tsx --test tests/benchmark-run.test.ts` checks the statements and the transcript's format.
