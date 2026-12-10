# ADR-0218: The airfoil shelf holds named airfoils as reviewed files, each proved against its name, found by name and by the one search, and never guesses one it does not hold

- Status: Accepted
- Date: 2026-12-10
- Decided by: the founder (2026-12-10, on the design-library build: "maybe we should also add into the database is airfoils say someone says they want to analyze an airfoil we should have these airfoils in the database for hte agents to have"; the build plan approved with "everything should be on and i approve the plan") | Drafted by: Claude (agent developer)
- Related: [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md) (the one search), [ADR-0018](ADR-0018-source-rights-classes.md) (rights classes), ADR-0213 (the part description v2, whose sheet `airfoil` outline reads digits or points), ADR-0214 (the design library), `library/airfoils/`, `api/src/anisotropy_api/airfoil_library.py`, `api/src/anisotropy_api/theory.py`, `api/tests/test_airfoil_library.py`, `api/tests/test_airfoil_store.py`, `api/alembic/versions/0032_airfoil_store.py`, `scripts/load-airfoils.py`, `api/tests/fixtures/airfoil-reference-questions.json`, `tests/assistant-questions/reference-search.json`
- Area: api, assistant, data

## Context

- An engineer names an airfoil ("a rib for a NACA 4415 wing", "what does NACA 2412 mean?", "an S1223 rib"). The wing page and the sheet's
  `airfoil` outline draw NACA four-digit airfoils from their formula (the engine's `naca4`, NACA Report 460) or take points; nothing
  told an agent which airfoils we hold, what a name means, or to refuse to guess one we do not hold.
- NACA reports are public domain (NTRS, "public use permitted"). The UIUC coordinate database states no licence for its coordinates, so
  nothing is copied from it (source register, 2026-12-10).

## Options considered

1. Rows in the design library's tables: rejected. An airfoil is public reference data, an outline and not a design; a table adds a copy
   that can drift from the reviewed file and nothing a file does not already give.
2. **Reviewed files `library/airfoils/<id>.json` (`anisotropy.airfoil.v1`), each proved by a test, found by name and by the one search
   (chosen).** The same form as our designs' files and the supports and loads library.
3. A new tool to look an airfoil up: not now. The one search already reaches every agent; the in-process `by_name` serves the planners.

## Decision

- An entry: `id`, `name`, `words` (other spellings), `family` (naca4, naca5, naca6, other), then `naca` (four digits our formula draws)
  or `points` {upper, lower} ([x, z] fractions of the chord from one nose point at x 0 to x 1, with the table and page they came from),
  `thickness` {ratio, at}, `camber` {ratio, at}, `trailing_edge` (open thickness), `means` (one sentence: what the name says), `source`,
  `rights` (public domain or open publisher data only), `check` (what the proof checks).
- The proof (`airfoil_library.proof`, run on every entry by the tests and when the shelf is loaded): x increasing on both surfaces from
  one nose point to x 1; no crossing; largest thickness and camber within 0.1 % of the chord of the stated ratios, the mean line (half
  the sum of the surfaces' heights) at the stated camber place within 0.1 % of the chord of the stated camber, and the largest
  thickness's place within 1 % of the chord; the trailing edge as stated; past 5 % of the chord, no point further than 0.2 % of the chord
  from the cubic through its two neighbours on each side (a mistyped ordinate fails; a smooth table at 10 % stations passes). Where the
  mean line peaks is not checked: on a flat-topped mean line it is not defined to 1 % of the chord. A four-digit entry's stated
  thickness and camber are its digits'.
- v1 holds twelve four-digit airfoils as digits: 0006, 0009, 0012, 0015, 0018, 0021, 2412, 2415, 2418, 4412, 4415, 4418 (the common
  members, chosen from no benchmark, practice problem or customer's wing).
- Found by name: `airfoil_library.by_name` reads "NACA 2412", "naca-2412", "naca2412", "2412"; None for an airfoil not held.
- Found by the one search: one section per airfoil (subject "airfoils": what the name says, how it is drawn, its trailing edge, how to
  use it, its names, its source) and one section saying what the shelf does not hold: never drawn from a guess, ask for the coordinates,
  a held airfoil offered as a stand-in only as a question. A question's designation written apart ("NACA 2412") and its shares ("12 %")
  are also read as words (`theory.named_words`); only sections that carry such words among those they are asked by (the airfoils) are
  found by them, so no page's ranking changes.
- A customer's own airfoil (pasted, or a .dat file) is their input, kept with their model, never on the shelf.

## Why (evidence)

- `api/tests/test_airfoil_library.py`: all twelve proved; a points entry proved alike; a mistyped ordinate, x out of order and crossed
  surfaces refused; a wrong thickness, camber, camber place or trailing edge refused; strict reading (10 refusals); names however written;
  the one search's sections; each scored question found first.
- `api/tests/fixtures/airfoil-reference-questions.json`: seven questions ("what does naca 2412 mean", "do you have a 15 % thick symmetric
  airfoil", "can I use a NACA 23012 for my wing", "rib with an S1223 airfoil", ...) each find their section first in the one search.
- The existing searches' tests (`test_theory.py`, `test_reference_questions.py`, `test_general_answers.py`) pass unchanged: the question
  words added for designations and shares touch only sections that carry them.

## Consequences

- An agent asked about a held airfoil finds its entry and names its source; asked about one not held, it finds the section that says to
  ask for coordinates.
- The wing page's own answer for five-digit names ("Only NACA four-digit airfoils for now") is unchanged.
- The sheet's `airfoil` outline is unchanged: an entry resolves to digits or points before a move is written.

## How we will know it was wrong

- A named airfoil the shelf holds is not found first by its name, or an agent draws an airfoil the shelf does not hold.
- A transcribed table passes the proof but differs from its printed source (the four-digit tables of the same report, which our formula
  draws, are the check of the transcription method).

## As built

- 2026-12-10, v1: the format, the loader and proof, twelve four-digit entries, the one search's sections, find by name; three questions in
  the `reference-search` bank (MCP) and seven scored search questions. Drawing each entry with the sheet's `airfoil` outline and reading
  it back as one flat wall follows once that outline (ADR-0213, #610) is on main. Next (v2, the data thread): the 230-series and the 63-
  to 66-series transcribed from NACA TR 824 as points.

## Amendment 1, 2026-12-10 (the private airfoil store: airfoils we may read but not republish; chosen by the founder)

**Context.** The founder asked on 2026-12-10 for the UIUC Airfoil Coordinates Database's NACA and Eppler sections ("store ... name, family, coordinate arrays, max thickness, camber, etc maybe not all the airfoils but naca, eppler is fine"). The data thread built 297 entries in this record's form, every one passing the proof and thread A's file reader. The site lets anyone download the files and asks for credit, and it states no licence for the coordinates. That is "Open publisher data" (ADR-0018): we may use the values with their citation, but not host a copy. This repository is public, so a file here is a hosted copy.

**Options.** (a) A private store: the entries are kept in the private repository and loaded into the hosted database, the agents read them, and nothing serves them whole. This was chosen; the founder picked "Private store, agents read it" on 2026-12-10. (b) Files in this public repository with credit: refused, because that would publish a copy of the collection. (c) NACA sections alone, re-derived from public-domain reports: kept as the public shelf's way (v1 and the TR 824 check), but it gives no Eppler.

**Decision.**
- A file of `library/airfoils/` is Public domain alone. `airfoil_library.shelf` refuses any other class, so no Open publisher data entry can be added here by mistake.
- Migration 0032 adds the table `airfoils` (id, name, family, rights, the whole entry as JSON, its sha256, loaded at). Its rows come from the private repository's `library/airfoils/` by `scripts/load-airfoils.py`, run by that repository's own workflow (proof alone on a pull request, load on a push to main, with that repository's own database secret). A load is all or nothing (`airfoil_library.checked`): every entry is read and proved as a shelf file is, no id the public shelf holds, no two entries that answer to one name, no empty folder. It prints counts and ids alone, never points.
- The API reads the store back (`airfoil_library.stored`), proves every entry again, leaves out one that no longer proves (and says so in the log), and asks for a change at most every ten minutes, by one digest of the table. A database that cannot be read leaves the shelf answering without the store.
- The agents find a stored entry as they find a shelf file: by its name (`by_name(name, engine)`) and through the one search (`POST /v1/workspace/theory-sections`, `about="all"`), which calls `keep_level` and holds the stored entries' sections. A stored entry's section says that its points are the publisher's file, held for our agents alone and never republished, and it credits the source. It never shows the points. The section for airfoils not held counts what the store adds by family, and a held name no longer finds it. No route lists or serves the store whole.
- A stored airfoil is found by its name alone. `theory.find` scores its section only when the question holds one of the entry's names that carries a digit (e387, 23012, naca64008a, joined from pieces such as "NACA 64-008A" by `joined_words`). It counts how rare a word is, and how long a section is on average, without the stored sections. So holding the store moves no other section's rank, and the words every airfoil shares ("airfoil", "12 % thick") still find the public shelf and the section for airfoils not held.

**Evidence.** `cd api && uv run pytest tests/test_airfoil_store.py tests/test_airfoil_library.py`: 46 passed against a migrated test database. The test entries are made up from our own NACA 2412 formula, so no publisher's coordinates are in this repository. Against the private repository's 296 files, `scripts/load-airfoils.py --check` read and proved every one. Its first run refused two files, `n64215.dat` and `naca642215.dat`, that answer to one name. They are the same airfoil, NACA 64(2)-215, so the private copy keeps one. With all 296 held as a first draft scored them, 12 scored questions of other searches changed rank (one of them "does my skin meet the 10% rule?", which found a 10 % thick airfoil) and 3 of the shelf's own questions left the first three, so the floor test failed. With the rule above, the only scored question whose answer changes is "can I use a NACA 23012 for my wing", which now finds NACA 23012 rather than the section for airfoils not held, as it should.

**Consequences.** Until the private repository has its database secret and its workflow has run, the store is empty and the shelf answers as v1 did. The bank questions and the real-model checks run without the store, because CI has no private data. The sheet's `airfoil` outline is unchanged: a stored entry resolves to points through `by_name` and `points` before a move is written.
