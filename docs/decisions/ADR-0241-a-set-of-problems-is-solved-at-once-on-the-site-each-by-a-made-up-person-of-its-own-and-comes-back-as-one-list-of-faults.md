# ADR-0241: A set of problems is solved at once on the site, each by a made-up person of its own, and comes back as one list of faults

- Status: Proposed
- Date: 2026-12-26
- Decided by: Erik Villa (the goal, the size, the limits: the brief of 2026-12-25) | Drafted by: Claude (AI-assisted)
- Related: ADR-0056 amendments 20 and 21 (the setup checks and the pool), ADR-0141 amendment 9 (the repair solves), ADR-0138 amendments 7 and 8 (what our checks spend, the testing key), ADR-0179 (the benchmark run); `scripts/batch/`, `.github/workflows/batch.yml`, `.github/workflows/plate-times.yml`, `api/src/anisotropy_api/access.py`, `tests/batch.test.ts`, `api/tests/test_batch_people.py`
- Area: process, api, hosting
- Index: A set of problems is solved at once on the site, each by a made-up person of its own that our service token names, and comes back as one list of faults with the misses asked again (proposed; the token on every request, the list in the log and a page told what answers it, amendment 1; a set wakes its solvers before its first problem, amendment 2; two ready plates are timed to failure, amendment 3)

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

## Amendment 1, 2026-12-26 (what the first sets on the live site showed: the sign-in, the list in the log, and a page told what answers it)

**Context.** The first set on anisotropy.dev (run 51908994034) ended in two seconds with all twenty problems stopped at "opening the
page", and the workflow ended green. Three faults, none of which the private copy could show:

1. The runner signed each session in by the cookie Access answers a service token with. On anisotropy.dev Access gives a token no cookie
   (ADR-0114 amendment 6): the request is answered 200 and the session holds nothing (run 51910583809). The private copy signs in with
   its own token and never took this path.
2. The reason stood in the run's files alone. A development agent in a cloud session cannot open a run's files, and the green mark
   said the set had been tried.
3. With the sign-in mended (run 51910779215) all twenty finished, and four plain tension coupons were marked wrong: the page said "Your
   message was not read". `GET /v1/workspace/assistant` told the page a model reads here, as it does for a customer, while the set's
   requests asked for none, so the page sent the sentence to be read by a model that was not asked. The private copy has no model at
   all, so its page was told the truth.

**Options.** For the sign-in: (a) the token's two headers on every request to the site, as the site check sends them
(`scripts/site-check/run.ts`), a job's file asked from the bucket without them; (b) ask Cloudflare for a cookie for the token: not ours
to set from the repository, and the site check lives without it. For the page: (a) the page of a made-up person is told what answers
that person; (b) the same for every request that asks for no model: it would change what the site check's pages do, which are checked
as they stand; (c) leave it and write sets that avoid such sentences: the set would then not be the product as a site with no model
runs it, which is what "the AI off" promises.

**Decision.** (a) and (a). Every request of a session carries the token, and one request before the page opens says, by its status
alone, when the token is not taken. The list of faults is printed in the log as well as written, and a set in which no problem got
past opening the page ends red. For a made-up person of a set, and for nobody else, `GET /v1/workspace/assistant` answers with what
`_assistant` gives that person: the template when the set's AI is off, when no dollars are set or the day's are spent, the model
otherwise. A customer's page and our checks' pages are told what they were told before.

**Evidence.** MEASURED on anisotropy.dev, 2026-12-26, commit 1f1d35a6, the AI off, twenty at once, thirty solvers: run 51910779215, all
20 finished in 4.3 minutes, the slowest 4.2 minutes, 15 right, 4 wrong by fault 3, 1 answered with nothing to check; five solves, the
longest wait for a solver 32 s. `api/tests/test_batch_people.py::test_the_page_of_a_set_is_told_what_answers_it_and_a_customer_s_page_as_before`
holds fault 3. The same set on the private copy at this commit: the tension coupons right.

## Amendment 2, 2026-12-26 (what the second set on the live site showed: a set wakes its solvers before its first problem)

**Context.** MEASURED on anisotropy.dev, 2026-12-26, the site on commit 966a4461, the AI off, twenty at once, thirty solvers, thirteen
minutes after a release: run 51957512031, all 20 finished in 4.2 minutes, the slowest 4.2 minutes, 19 right, 1 answered with nothing to
check, no fault. Of its nine solves three waited 102 to 105 s for a solver, where the brief allows a minute. The Worker's log of those
minutes: the first five sleeping solvers started one after another over 55 s; the starts of the sixth, seventh and eighth were answered
503 twice, 27 s apart, and their jobs began 100 s after they were filed, on solvers that had become free. The 503 is the container
library's "There is no Container instance available at this time ... or are you currently provisioning the Container"
(`node_modules/@cloudflare/containers`, `containerFetch`). The platform's own record of the solver application showed 5 instances at the
release before the set, 7 minutes after it and 10 at the next release, with `max_instances` 30: it readies instances as they are asked
for, a few at a time, not thirty at once. A page that opens wakes the pool's first free solver alone (ADR-0056 amendment 11), so twenty
pages opening together woke one.

**Options.** (a) The set says how many solvers it needs before its first problem; the Worker starts that many and answers how many are
awake and free; the set asks until all are, at most 90 s, and begins with those it has. (b) A job refused for want of an instance
comes back sooner than 15, 30 and 45 s. Rejected as the fix: the first refusal came 40 s after the job was filed, so shorter waits
alone leave the wait over a minute. (c) Every page that opens wakes a solver of its own. Rejected here: it changes what each
customer's open page costs, which is the founder's to decide with the larger sizes. (d) The thirty solvers never sleep. Rejected:
the same, and more so.

**Decision.** (a). `POST /v1/wake?solvers=N` from a made-up person of a set is answered with the number in the wake-up header; from
anyone else the number is not heard and one solver is woken as before. The Worker asks the pool's first N solvers in the consumer's
order, several at once, passes over one that runs a job and asks the next in its place, starts none to make up for one the platform
has no instance for, and never touches the ten left to the people on the site. The list of faults says how many solvers were awake
and free before the first problem and how long the set waited for them; that time is part of the set's.

**Evidence.** `tests/worker-solver-queue.test.ts` (the count, the busy and the missing solvers, the ten left to others),
`tests/batch.test.ts` (the set begins when all are awake or the wait is over) and
`api/tests/test_batch_people.py::test_a_set_says_how_many_solvers_to_wake_and_nobody_else_is_heard`. On the live site: no evidence yet;
the set is run again once this is released, and how fast the platform readies twenty solvers is what that run measures.

**As measured (2026-12-26).** On anisotropy.dev with this amendment released, the AI off, twenty at once: run 51968786494, all 20
finished, 19 right, 1 answered with nothing to check, no fault; nine solves, the longest wait for a solver 8 s (105 s before), and no
start refused. The set took 5.8 minutes, its slowest problem 4.1 minutes, so it stayed within the slowest plus two minutes by 0.3
minutes. The Worker's log of the wake-up: 5 of 20 solvers free at 19, 37 and 55 s after the set began, 14 at 79 s and 18 at 98 s,
where the set began with those it had (99 s by its own clock, the last ask being under way at 90 s); the platform's record then
showed 20 instances. The platform therefore takes about a minute and a half to ready solvers beyond the five it keeps, and that wait
now stands once at the head of a set and no longer in the middle of its problems. Not changed: people who arrive together each wake
one solver, and meet the wait this set no longer does.

## Amendment 3, 2026-12-28 (two ready plates are followed to failure on the live site, and timed)

**Context.** A plate followed to failure is given 300 s on the mesh along its fibres and goes back to the rings past that (ADR-0205
amendment 13), and a job has 720 s in all. Both were set on another machine: the hosted solver was never timed. A set with the AI off
cannot ask for such a solve, since only a plan of the model sets one up.

**Options.** (a) A script that sends two made-up plates to the same routes the part page calls, each with its setup ready, and prints how
long each waited and ran and which mesh it answered on. (b) A set with the AI on. Rejected: it spends money on a model to time a
solver. (c) A problem of a set that carries a setup. Rejected for now: the set drives pages, and the page takes no setup from outside.

**Decision.** (a), `scripts/batch/plate-times.ts`, started by hand by the workflow Plate times. It signs in as a set does, as made-up
people, with the word that no model is asked, and one plate runs after the other. It shares the Batch workflow's place, so the two never
run together. The plates are made up, and the log says only times and the answers' own words.

**Evidence.** `tests/plate-times.test.ts` (which edge is held and which is loaded, and the line it prints). On the live site: the first run (52235739698) was
refused with 422, since the script did not say who sends the request; mended, and tried whole against the API on another machine.
The two plates took 103 s and 337 s on two processors of another machine with a limit of 360 s; the second took 369 s with the limit of
300 s, on the rings.
