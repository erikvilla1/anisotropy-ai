# ADR-0229: A qualification report's cold, hot and hot-wet columns are datasets of their own beside its room-temperature record, each marked with its test environment

- Status: Proposed
- Date: 2026-12-14
- Decided by: Founder, 2026-12-13 ("Yes let's start it", on the card "Material library first": NCAMP systems, hot/wet and cold values, each value with its page, as a data PR; and "Ok I approve" for reading nine NCAMP reports) | Drafted by: Claude Code
- Related: [ADR-0018](ADR-0018-source-rights-classes.md), [ADR-0020](ADR-0020-material-library-as-engine-input.md), [ADR-0126](ADR-0126-a-wings-margins-use-the-b-basis-strengths-of-the-materials-public-qualification-report-kept-as-a-dataset-of-their-own-beside-its-means.md), [ADR-0164](ADR-0164-im7-8552-defaults-to-ncamps-normalized-means-fibre-dominated-values-normalized-to-the-nominal-ply-the-measured-means-kept-as-a-dataset.md), [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md), `lib/qualification-environments.ts`, `lib/qualification-environments.json`, `engine/src/anisotropy_engine/library.py`, `api/src/anisotropy_api/theory.py`
- Area: engine, data, api, assistant

## Context

Every material in the library held values at room temperature only. A part that runs hot, or hot after taking up moisture, must be checked at that condition, and matrix-dominated strengths (transverse and in-plane shear, compression) fall most there. The NCAMP reports the library already cites print cold (CTD, −65 °F), elevated dry (ETD) and elevated wet (ETW, after moisture equilibrium at 160 °F and 85 % RH) columns beside the room-temperature one, in Table 2-1 and in each individual test summary. NCAMP's site refuses our cloud's requests, so the reports were fetched in the founder's own browser on 2026-12-13 with his approval.

## Options considered

1. **One dataset per report environment, beside the room-temperature record** (chosen). The library already keeps a report's measured means, normalized means and B-basis values as separate datasets of one material (ADR-0126, ADR-0164), and every consumer names a dataset by id. Nothing that names no dataset changes.
2. **Environment columns inside the one record** (each property with values per environment). Every reader of the library would have to choose a column, and the engine's one-dataset-one-lamina rule (ADR-0020) would break.
3. **Knock-down factors on the room-temperature values.** Invented: a factor is not what the report measured, and a general factor would be wrong for one property or another.

## Decision

- A report's environment columns are datasets of their own, listed after the material's room-temperature datasets and never primary. Their id is the room-temperature record's with the environment's code in place of `rtd`/`rta` (`ncamp-im7-8552-2019-etw-measured-v1`), and their label names the code, temperature and moisture (`NCAMP 2019 · ETW 250 °F wet · measured means`).
- A dataset carries its `environment`: the report's code, its temperature in °F and `dry`, `wet` or `ambient`. The library export, `list_datasets` and `GET /v1/materials` give it; the room-temperature records of the same reports carry theirs too.
- Values are the measured means of Table 2-1 for that environment, each cited to the individual test summary page that prints the same mean in the same environment's column. The longitudinal compression back-calculated from cross-ply tests is printed only in Table 2-1 and cited there. Labels, units, methods and the source come from the room-temperature record of the same report, and the nominal ply thickness and glass transition temperatures are carried over from it.
- A dataset whose report tested too few properties for an elastic ply has no elastic input set and says so. A set of short-beam strength alone is not entered.
- The engine takes ASTM D3518's maximum shear stress before 5 % strain (`F12-max`) as F6 when the report gives no 5 % value, because the specimens failed first: it is the same quantity of that test. The 0.2 % offset strength still never stands in.
- The reference shelf says each dataset's environment in words ("tested hot and wet, after moisture uptake (ETW)"), with no number, and the material tools tell an agent to name the hot-and-wet dataset for a part that runs hot and wet.

## As built (2026-12-14)

- 20 datasets, 232 values, for the five NCAMP systems the library held: IM7/8552 (CTD, ETD, ETW), T650/5320-1 (CTD, ETD1, ETW1, ETD2, ETW2), IM7/BT250E-6 (CTD, ETW; its ETD tested short-beam strength only and is not entered), T1100GC/TC380 (CTD, ETD1, ETW1, ETW2) and IMS65/EP2190 (CTA, ETA2, ETA3, ETW1, ETW2, ETW3).
- `lib/qualification-environments.json` holds the values as printed with their pages; `lib/qualification-environments.ts` builds the datasets from the room-temperature records; `lib/curated-materials.ts` lists them after them.
- `engine/src/anisotropy_engine/library.py`: `F12-max` as F6; `list_datasets` gives `environment`. `api/src/anisotropy_api/theory.py`: `environment_words`, and a quantity after a Unicode minus is taken off a clause's end like one after a hyphen.

## Why (evidence)

- The values were read from each report's Table 2-1 by word position (pdfplumber) and checked two ways before entry: the room-temperature column read the same way equals, value for value, the library's existing room-temperature record of that report (every one of the five), and each other value was found as the Mean of the same environment's column on its individual test summary page (all but the back-calculated compression, which no test page prints).
- Rights: every report states its data "is intended for general distribution to the public"; seven also carry Distribution Statement A (source register, 2026-12-13).
- Tests: `tests/qualification-environments.test.ts` (every value as printed, with its page and its room-temperature record's words; five values read by hand), `engine/tests/test_library.py` (an ETW dataset as engine input; `F12-max` as F6), `api/tests/test_library_api.py`, the reference-search bank's new hot-and-wet question.

## Consequences

- An agent or a setup can check a part at the report's hot and wet condition by naming that dataset; nothing that names no dataset changes.
- The library page and `list_materials` list more datasets per material.
- Not done: the reports' normalized and B-basis columns at other environments, laminate-level values, adhesives, and four more NCAMP systems (a later batch).

## How we will know it was wrong

- A value in an environment dataset differs from its report's page (the tests hold the printed figures; a reader of the PDF finds the difference).
- An agent checks a part said to run hot and wet with the room-temperature dataset when this one exists (a bank question or a practice run shows it).
