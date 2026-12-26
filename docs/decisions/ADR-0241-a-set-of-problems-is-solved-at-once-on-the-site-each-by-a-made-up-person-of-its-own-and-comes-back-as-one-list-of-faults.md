# ADR-0241: A set of problems is solved at once on the site, each by a made-up person of its own, and comes back as one list of faults

- Status: Proposed
- Date: 2026-12-26
- Decided by: Erik Villa (the goal, the size, the limits: the brief of 2026-12-25) | Drafted by: Claude (AI-assisted)
- Related: ADR-0056 amendments 20 and 21 (the setup checks and the pool), ADR-0141 amendment 9 (the repair solves), ADR-0138 amendments 7 and 8 (what our checks spend, the testing key), ADR-0179 (the benchmark run); `scripts/batch/`, `.github/workflows/batch.yml`, `api/src/anisotropy_api/access.py`, `tests/batch.test.ts`, `api/tests/test_batch_people.py`
- Area: process, api, hosting

## Context

We find what is wrong with the product by giving it problems. Until now one problem was solved at a time, so a set of twenty took a day,
and its faults were met, and fixed, one by one. The founder asked for many problems at the same time and one list of what went wrong. The site
runs one job a person at a time and keeps a person's projects, conversations and coupons together, and all our testing comes in under one
service token, which has no address: twenty sessions of it would be one person who may run one job.

## Options considered

1. A private copy of the site for every set, as the tests with thirty people had. It touches nobody and needs no change to the API, but it is
   not the site: its solvers, its limits and its waits are a machine's of ours, and one machine holds four problems, not twenty.
2. Calls to the API without a browser. Quicker, but what fails on the page is not seen, and the page is where a customer meets a fault.
3. Twenty real sign-ins. Each needs an address and a mailbox, and the customers' reports would count them as people.
4. The site itself, in a browser, each problem as a made-up person our service token names.

## Decision

Option 4.

- **A person for each problem.** A request that comes with our service token may name a made-up person in the header
  `X-Anisotropy-Batch-Person`: a run and a number, such as `b7k2-03`. The API then keeps that problem's work under
  `b7k2-03@batch.invalid`. The ending `.invalid` is reserved (RFC 2606), so it is nobody's address and any report can leave it out. The
  header is read from a service token's request alone; a signed-in person who sends it stays who they are, and a sign-in whose own address
  ended so is refused.
- **Always solved.** A made-up person's job is never answered with another's kept solve (ADR-0234), since the repeats of a benchmark must each be a
  solve.
- **What it may spend.** The model answers a made-up person with the testing key only, never with the key the customers' questions use. All
  the sets of a day (UTC) share `ANISOTROPY_BATCH_MODEL_USD_PER_DAY`, 4 US dollars on the site; past it, with no testing key, or where the
  spend cannot be read, the site answers as one with no model. A set can also be run with the model off for nothing.
- **The size leaves room.** The runner works 20 problems at a time and at most the pool less ten, so ten solvers are always left to the
  people on the site.
- **One browser session a problem** (`scripts/batch/visit.ts`), on the real pages: the statement is typed, what the page offers to go on is
  pressed as offered, and the problem's own replies follow. It waits while the page works, while a request is out and while a job it
  heard of is queued or running.
- **Five marks.** Right (every value the problem names stands on the page, beside its words, with its unit, within what the problem allows),
  wrong, asked back, crashed, and answered, for a problem that names no value. Every mark but right and answered names the step it stopped at:
  opening the page, reading the problem, checking the setup, waiting for a solver, solving, the answer.
- **One list.** Problems that failed the same way, but for their numbers and names, are one fault with all their names under it. The AI's rate
  limit, a solve that ran out of its time and a wait over a minute are always reported, whatever the mark. A rerun asks only what was not
  right.
- **Sealed problems stay out.** A set whose file, folder, id or mark says sealed, held back or unseen is refused before a browser opens.
- **Private sets stay private.** This repository, its logs and its artifacts are public, so its workflow takes a file of `scripts/batch` alone, and
  the runner's screen shows counts, marks and times only. A private set runs from the private repository.

## Why (evidence)

A private copy of the site on one machine of four processors, with ten solvers, twenty problems at once and no model (2026-12-26): all
twenty finished, 18 right, one wrong and one with no value to compare. Nine of them were solved by the pool, and the longest wait for a
solver was 3 seconds. The set took 7.4 minutes, its slowest problem 7.4 minutes: two whole repairs that shared four processors with everything else.

The first try of the set showed six faults in the set itself, such as a coupon too short for its strain gauge and a button that a patch bonded on top
does not offer. The one wrong answer
was "Follow the bond", which is worked on the main server and not by a solver: it ran out of its 75 seconds and answered with the load it had
reached. The machine was shared by the main server, nine solves and twenty browsers, so this says where the site gives way first and not
that twenty people reach it: on two processors, the main server's size, one such run takes 13 seconds and four at once take 44, so the
limit is met at about seven at once. Asked again alone, as a rerun of the misses, it was right.

## Consequences

- A set takes about as long as its slowest problem, and its faults are fixed together.
- The founder's reports of who uses the site must leave out addresses that end in `@batch.invalid`.
- Each solve of a set keeps its files as a customer's does. A clean-up for made-up people can be written when they add up.
- A value is found by its words on the page. When the page's words change, the set's `near` changes with them, and the list says "it shows no ...".
- Fifty and then a hundred at once need a larger pool and a look at the main server; only the setting changes here.

## How we will know it was wrong

A set slows the people on the site (a solver wait over a minute for a customer while a set runs), a fault on the list turns out to be the
runner's own more than one time in ten, or a problem marked right is found wrong by hand.
