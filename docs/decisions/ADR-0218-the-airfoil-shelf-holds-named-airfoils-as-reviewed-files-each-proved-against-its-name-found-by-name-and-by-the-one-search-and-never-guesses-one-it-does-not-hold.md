# ADR-0218: The airfoil shelf holds named airfoils as reviewed files, each proved against its name, found by name and by the one search, and never guesses one it does not hold

- Status: Accepted
- Date: 2026-12-10
- Decided by: the founder (2026-12-10, on the design-library build: "maybe we should also add into the database is airfoils say someone says they want to analyze an airfoil we should have these airfoils in the database for hte agents to have"; the build plan approved with "everything should be on and i approve the plan") | Drafted by: Claude (agent developer)
- Related: [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md) (the one search), [ADR-0018](ADR-0018-source-rights-classes.md) (rights classes), ADR-0213 (the part description v2, whose sheet `airfoil` outline reads digits or points), ADR-0214 (the design library), `library/airfoils/`, `api/src/anisotropy_api/airfoil_library.py`, `api/src/anisotropy_api/theory.py`, `api/tests/test_airfoil_library.py`, `api/tests/fixtures/airfoil-reference-questions.json`, `tests/assistant-questions/reference-search.json`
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
