# A set of problems solved at once

One command opens a session of its own on the site for every problem of a set, all together, through the pages a customer uses, and ends
in one list of faults (ADR-0241). It is for our own testing: homework and class problems, benchmarks with repeats, a set asked again after
a change. Customers never see it.

```sh
npx tsx scripts/batch/run.ts --problems scripts/batch/free-set.json --ai off
```

| Setting | What it is |
|---|---|
| `--problems` | the file of the set |
| `--at-once` | how many problems are worked at the same time: 20 unless said, never more than leaves ten solvers to the people on the site |
| `--ai` | `on` (the site's model, with the testing key, within the day's limit) or `off` (the site's own patterns, nothing spent on a model) |
| `--missed` | the `results.json` of an earlier run: only the problems it did not get right are asked |
| `--site`, `--minutes`, `--out`, `--pictures` | the site's address, the most time a problem may take (20), where the results go, and whether pictures are taken |

Before its first problem a set wakes as many solvers as it works problems at once, and waits up to a minute and a half for them: the
platform readies sleeping solvers a few at a time, and of many jobs filed together the later ones would wait for one. The solvers stay
awake for a quarter of an hour after their last job, as after any job. The list says how many were awake when the set began.

The sign-in is the site's service token, in `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET`, carried on every request of a session
(Access gives the token no cookie on anisotropy.dev). The list of faults is printed in the run's log too. The workflow **Batch**
(`.github/workflows/batch.yml`) holds both, so a set of this folder is started from the Actions tab or with

```sh
gh api -X POST repos/erikvilla1/anisotropy-ai/actions/workflows/batch.yml/dispatches -f ref=main -f 'inputs[set]=free-set.json' -f 'inputs[ai]=off'
```

## The set

A JSON list, or one object a line:

```json
{"id": "repair-load-150", "kind": "repair", "open": "/workspace/repair", "replies": ["@press:Start from an example", "load 150 N/mm"],
 "expect": [{"near": "Largest shear, by hand", "value": 18.98, "unit": "MPa", "within": 1}]}
```

- `statement` is typed in the start box, or in the chat of the page `open` names. One of the two is needed.
- `replies` follow in order. `@press:Carry the repair` presses what the page calls so, `@press:#solve-button` the part with that test id. What
  the page offers to go on (approve a plan, apply a change that was asked for) is pressed without being written here.
- `expect` holds the values a right answer shows, each within `within` percent (1 unless said) and beside the words `near`. A value comes
  from a source outside the product. A problem with none is marked `answered` at best.

**This repository is public.** A set in this folder holds nothing private: no class problem, no lab data, no benchmark's reference value.
Those sets live in the private repository and run from there. A set whose file, folder, id or mark says sealed, held back or unseen is
refused.

## The results

- `faults.md`: how many were right, wrong, asked back or crashed; each fault once, with the step it stopped at and every problem that
  failed the same way; the AI's rate limit, solves that ran out of time and long waits for a solver; then a line for every problem.
- `results.json`: the same for a program, and what `--missed` reads.
- `visits/`: each problem's whole conversation, every call its page made with its answer, and a picture a turn.

`free-set.json` holds twenty problems the site answers with no model: seven coupons, seven repairs, three bonded joints, two wings and a
laminate. Its values are the load put on each coupon, which its supports must give back, the stiffness of the laminate by lamination
theory, and those our tests hold for the example joint and repairs.

## Two plates, timed

The workflow **Plate times** (`plate-times.ts`) follows two made-up plates with a hole to failure on the live site, one after the other, and
prints how long each waited and ran and which mesh it answered on. It asks no model. Run it after a change to that solve or to the
solvers' machine:

```sh
gh api -X POST repos/erikvilla1/anisotropy-ai/actions/workflows/plate-times.yml/dispatches -f ref=main
```
