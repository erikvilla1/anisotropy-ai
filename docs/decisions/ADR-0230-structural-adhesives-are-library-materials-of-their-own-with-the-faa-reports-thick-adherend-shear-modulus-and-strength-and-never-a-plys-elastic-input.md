# ADR-0230: Structural adhesives are library materials of their own, with the FAA report's thick-adherend shear modulus and strength, and never a ply's elastic input

- Status: Proposed
- Date: 2026-12-14
- Decided by: Founder, 2026-12-13 ("Yes let's start it", on the card "Material library first": NCAMP systems, hot/wet and cold values and public adhesive data, each value with its page, as a data PR); 2026-12-14 approved the environment host rosap.ntl.bts.gov to read the report | Drafted by: Claude Code
- Related: [ADR-0018](ADR-0018-source-rights-classes.md), [ADR-0020](ADR-0020-material-library-as-engine-input.md), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md), [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md), [ADR-0229](ADR-0229-a-qualification-reports-cold-hot-and-hot-wet-columns-are-datasets-of-their-own-beside-its-room-temperature-record-each-marked-with-its-test-environment.md), `lib/adhesive-materials.ts`, `lib/adhesive-shear-data.json`
- Area: data, engine, api, assistant

## Context

The library held no adhesive. A bonded joint (ADR-0184) and a bonded repair take the adhesive's shear modulus and strength from what the
user states, so an agent asked "what do I use for FM 300 hot and wet?" had no cited value to name. The FAA's public report
DOT/FAA/AR-02/97, "Shear Stress-Strain Data for Structural Adhesives" (Tomblin et al., Wichita State University, November 2002), gives
the shear modulus and apparent shear strength of six film and twelve paste adhesives by ASTM D5656 (thick 2024-T3 adherends) at room
temperature dry (76 °F), 180 °F dry and 180 °F after 1000 h at 145 °F and 85% RH: Table 2 (films, printed p. 14) and Table 3 (pastes,
printed p. 15). Each value is the mean of two specimens. Its documentation page says it "is available to the public through the National
Technical Information Service". The FAA Technical Center hosts it; the copy read is the U.S. DOT repository's (ROSA P).

## Options considered

1. **Each adhesive a library material of its own, its room-temperature column the record and its two hot columns datasets beside it
   (ADR-0229), with no elastic input set.** Chosen.
2. **A separate adhesive table outside the library.** Rejected: the one search, `list_materials` and `material_values` already give
   every agent a cited value with its page; a second store would need its own tools.
3. **One dataset per table row, every bond line and cure cycle.** Rejected for now: 26 rows would make 78 datasets, most of them
   second panels; the first row the table prints is entered and the record says how many more there are.
4. **Wait for an NCAMP adhesive qualification report.** Rejected: none with values is public today (FM 300-2M and EA 9394 are in
   progress or on NCAMP's portal behind sign-up).

## Decision

Option 1. `lib/adhesive-shear-data.json` holds both tables' entered rows as printed; `lib/adhesive-materials.ts` makes 18 materials
(family "Structural adhesive", architecture "Film adhesive" or "Paste adhesive") and 54 datasets, each with `tau-apparent` (apparent
shear strength, ksi), `G-adhesive` (shear modulus, Msi) and `bondline` (the tested panel's bond line, in), cited to PDF pages 21 and 22
with their printed pages. A modulus printed "**" (the report: excessive vibration in the extensometer data) is left out, never zero.
An adhesive has no elastic input set, so the engine refuses it as a ply with that reason. The values are research means of two
specimens, not allowables, and each record says so.

## As built (2026-12-14)

- `lib/adhesive-materials.ts`, `lib/adhesive-shear-data.json`; `lib/curated-materials.ts` lists the adhesives and their hot datasets;
  `lib/property-symbols.ts` gives G, τ and tₐ.
- Source, fingerprint and rights evidence: `lib/qualification-references.json` (`faa-ar-02-97`), `lib/source-provenance.json`; the
  revision monitor watches the report for every adhesive (`services/material-monitor/sources.ts`).
- Library export: 48 materials, 124 datasets. The wing and repair choice lists do not change (an adhesive has no ply strengths).
- Bank: `tests/assistant-questions/reference-search.json` asks which FM 300 shear modulus to use hot and wet.

## Why (evidence)

- Every entered value was read twice, from the layout text and from the page's own text, with no mismatch; `tests/adhesive-materials.test.ts`
  holds every entered value against the data file and hand-read values (FM 300 RTD 6.8042 ksi and 0.1150 Msi; EA 9394 ETW 4.0856 ksi and
  0.0987 Msi; EA 9628 ETD without a modulus).
- `engine/tests/test_library.py`: FM 300's ETW dataset is listed with its environment and refused as a ply.
- Run 2026-12-14: `npx tsx --test tests/*.test.ts` 1171 pass; engine `tests/test_library.py` 21 passed; API library and shelf tests pass;
  MCP server 427 passed, 3 skipped.

## Consequences

- An agent can name a cited adhesive modulus and strength for a joint or repair, at room temperature or hot and wet.
- The joint and repair pages still take the adhesive the user states; reading a library adhesive there is a later step.
- The thick-adherend values characterise the adhesive, not a joint; the ETW conditioning (1000 h at 145 °F, 85% RH) is not stated to be
  moisture equilibrium, unlike NCAMP's.

## How we will know it was wrong

- A joint or repair answer takes an adhesive value from this record as an allowable, or uses one from a bond line far from the tested one
  without saying so.
- A public qualification report with many more specimens appears for an adhesive here and disagrees with it by more than the scatter.
