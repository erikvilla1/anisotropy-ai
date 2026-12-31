# ADR-0253: Every night a copy of the database is brought back, compared, locked with the founder's key, and kept 30 days outside Neon and Cloudflare

- Status: Accepted
- Date: 2026-12-30
- Decided by: Erik Villa (the brief of 2026-12-30: "Go, build it as written"; then "Move to Launch" for the Neon plan) | Drafted by: Claude (AI-assisted)
- Related: ADR-0056 (the hosted tier, Neon's plan), ADR-0026 (run records), ADR-0206 amendment 6 (a model deleted for good), ADR-0120 amendments 1 and 3 (logins that can do one thing); `lib/backup-note.ts`. The job, its tests and the steps of a restore are in the team's private repository
- Area: hosting, data
- Index: Every night a copy of the database and of customers' files is brought back and compared row for row, locked with a key only the founder holds, and kept 30 days outside Neon and Cloudflare (accepted)

## Context

Nothing of ours made a copy of the hosted database. Neon's Free plan goes back 6 hours, so a mistake found the next morning could not be undone, and a lost Neon account was a lost product. The page tells a customer who deletes a project that it is deleted for good, which a backup makes untrue for a while.

## Options considered

1. Neon's own scheduled backups, on a paid plan: nothing to build, but every copy stays with Neon, and nobody has tried one.
2. A nightly copy in Cloudflare's file store: near the site, and lost with the account that runs it.
3. A nightly copy made by a job of our private repository and kept there, locked: chosen.
4. The same job in this repository: rejected, because its logs and files are public.

## Decision

- **One moment.** `pg_dump` and a fingerprint of every table read the same snapshot, so work done meanwhile does not disturb either.
- **Tried the same night.** The copy is brought back in an empty database and every row, counter and the tables' layout are compared. A copy that differs is not kept.
- **A login that only reads.** It reads every table, those made later too. Each night an add, a change and a delete are tried and must be refused.
- **Locked before it is stored.** The key that opens a copy is the founder's alone and is in no repository. If it is lost, no copy opens.
- **30 days.** A copy is deleted before it is 30 days old, also on a night that fails. Where a page says something is deleted for good, it adds: "Our locked backups keep a copy for up to 30 days."
- **Customers' own files go along**: a project's CAD file and an upload from Abaqus. The solvers' result files do not; most can be solved again.
- **A limit on what is sent.** The size is worked out on the server first, and a copy past the plan's limit is not started.

## Why (evidence)

- On PostgreSQL 18.7 with made-up rows, 19 tests of the job pass: eight kinds of damage to a copy are each told, and the login is refused six kinds of writing.
- On this repository's 43 migrations with 30,000 made-up runs, every table came back the same: 486 MB sent, 121 MB locked.
- That trial found that PostgreSQL rewrites `x IN ('a', 'b')` with its casts in another place after a restore, so the layout is compared without those casts.
- The first copy of the live database and a timed practice restore: no evidence yet.

## Consequences

- At most a day of work is lost with the database, and a restore has written steps.
- What a customer deleted between the last copy and a loss comes back with a restore; the steps say how to find it. A deleted conversation or a project without a file can be named only while the old database can still be read.
- The team depends on GitHub to start the job. A weekly look from outside GitHub tells the founder when the newest copy is over two days old.

## How we will know it was wrong

The practice restore takes more than 60 minutes, a restored row differs, or the locked copy nears GitHub's 2 GiB for one file.
