# ADR-0097: The changelog gets a dated section per production deploy, one sentence and its record per line

- Status: Proposed; each pull request's line in a file of its own, and no dated sections, since amendment 1
- Date: 2026-11-13
- Decided by: Founder, 2026-11-12 ("accept", on the audit's recommendation "give each production deploy a dated section with one-sentence entries") | Drafted by: Claude Code
- Related: [ADR-0096](ADR-0096-the-repository-is-all-rights-reserved-by-anisotropy-and-third-party-values-keep-their-owners-terms.md), `CHANGELOG.md`, `docs/documentation-guide.md`, `.github/workflows/deploy.yml`
- Area: docs, process
- Index: The changelog says what changed in one sentence and its record per line (proposed; one small file per pull request, from which the changelog and the index of the records are built, and no dated sections, amendment 1)

## Context

`CHANGELOG.md` keeps every change since the start under one Unreleased heading, with several Added, Changed and Fixed blocks and lines of a hundred words or more. A merge to `main` deploys to production once its Tests pass (`.github/workflows/deploy.yml`), so Unreleased mixes what is live with what is not. The professional audit of 2026-11-12 found it hard to read (finding documents-37).

## Options considered

1. One Unreleased section with one Added, Changed and Fixed block: rejected, because it still does not say what each deploy shipped.
2. A dated section per production deploy, one sentence and its record per line: chosen.
3. Numbered releases: rejected, because the site deploys from `main` on every merge and has no release step to number.

## Decision

Option 2. A pull request adds one line under `## [Unreleased]`, in its Added, Changed or Fixed block: one sentence saying what changed for a reader, then its decision record. The next change to `CHANGELOG.md` after a production deploy moves the lines that deploy shipped to `## [YYYY-MM-DD]`, the deploy's date; deploys on one day share a section. Each section has at most one Added, one Changed and one Fixed block, in that order. The rule starts with the first deploy after the 2026-11-12 audit's pull requests have merged, and that change also sorts the current Unreleased lines into dated sections. `docs/documentation-guide.md` carries the rule.

## Why (evidence)

The founder's decision D30 of 2026-11-12, answered on the audit's findings page. No evidence yet that the cadence is kept.

## Consequences

Every pull request still adds one line, as before. The first sorting of the existing lines is one larger change to `CHANGELOG.md`, made when no other pull request is open against it.

## How we will know it was wrong

If dated sections fall behind the deploys, or lines keep growing past one sentence, the rule is not being followed and a check in CI, or a simpler rule, is needed.

## Amendment 1, 2026-12-26 (one small file per pull request, and the two lists built from them; confirmed by the founder)

**Context.** Every pull request adds a line at the top of the same block of `CHANGELOG.md`, and most change a row of the table of decision records in `docs/README.md`. Any two of them clash. Of the 80 pull requests merged from 20 to 26 December 2026, 79 edited the changelog and 61 the table. `main` was taken into a waiting pull request 138 times; 75 of those times the clash was in these two files alone. Each time, every check ran again, or a person had to show that nothing else had changed. The dated sections decided above were never made: no change ever sorted the lines, which is the sign this record named for being wrong.

**Options.** (1) Git's union merge for the two files: rejected, because GitHub's own merge does not apply it as far as we know (UNVERIFIED), and a table row changed on both sides would be kept twice. (2) Build both lists on `main` after every merge, by a commit of a workflow: rejected, because it gives a workflow the right to write to `main`, and each such commit starts the tests and the deploy again. (3) No changelog, only the pull requests' titles: rejected, because the lines name the records and say what changed for a reader. (4) A small file per pull request, and the lists built from them now and then: chosen. It is how several large projects keep theirs, with tools such as towncrier; ours is one script with no install, since the table of records needs the same.

**Decision.** A pull request into `main` adds `changes/<day>-<short-name>.md` with its lines, each starting `Added: `, `Changed: ` or `Fixed: `. A new or amended record carries its row of the table in its own header, `- Index: <one sentence>`; a record nobody touches keeps the row it has. `node scripts/change-files.mjs gather` puts both into the lists, and the merge desk does that about once a week in a pull request of its own. `check` runs on every pull request into `main` ("change-lines"): it fails one with no file, one that edits either list by hand, and one whose new or amended record has no Index line. A pull request that touches only `docs/brain/`, and Dependabot's, need no file. `move` takes a branch written the old way to the new one. The dated sections are given up: a file's name holds its day until it is gathered. The founder's words: he approved the four steps of the merge line proposal on 2026-12-26 ("Yes, all four steps").

**What this gives up.** For up to a week the newest lines and the newest records' rows are in `changes/` and the records, not in the lists. Two pull requests that amend the same record still clash there, as they should.

**Evidence.** The counts above come from the pull requests and their merge commits, read through GitHub's API. On `main` as it is, `gather` leaves both files unchanged to the letter. `tests/change-files.test.ts` tries the check, a branch that clashes the old way and does not after `move`, and the gathering run twice.

**How we will know it was wrong.** If in January pull requests still take `main` in for a clash in these two files, or if the lists are not gathered for a month.
