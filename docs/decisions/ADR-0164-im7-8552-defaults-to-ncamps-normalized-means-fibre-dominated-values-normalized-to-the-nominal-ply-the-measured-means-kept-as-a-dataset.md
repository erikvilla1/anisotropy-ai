# ADR-0164: IM7/8552 defaults to NCAMP's normalized means: the fibre-dominated values normalized to the nominal ply, the measured means kept as a dataset

- Status: Proposed
- Date: 2026-12-02
- Decided by: Founder, 2026-12-02 (chose "Use NCAMP's normalized values" on the card asking how the library should hold IM7/8552 after the B02 tension benchmark) | Drafted by: Claude Code
- Related: [ADR-0018](ADR-0018-source-rights-classes.md), [ADR-0020](ADR-0020-material-library-as-engine-input.md), [ADR-0126](ADR-0126-a-wings-margins-use-the-b-basis-strengths-of-the-materials-public-qualification-report-kept-as-a-dataset-of-their-own-beside-its-means.md), `lib/qualification-materials.ts`, `lib/curated-materials.ts`, `engine/src/anisotropy_engine/data/material-library.json`, [the IM7/8552 release note](../material-release-im7-8552-2026-10-10.md)
- Area: data, engine, website

## Context

The library's IM7/8552 record, `ncamp-im7-8552-2019-rtd-measured-v1`, holds the measured room-temperature dry means of NCAMP's data report CAM-RP-2009-015 Rev B and its 0.0072 in nominal cured ply thickness. NCAMP reports each fibre-dominated value twice: as measured, and normalized to the 0.0072 in ply (Table 2-1, p. 28; the normalization, p. 26). The longitudinal-tension panels behind E1t had plies thinner than the nominal one, so the measured 23.51 Msi on a 0.0072 in ply puts more fibre in a ply than the tests had; the normalized value is 22.99 Msi.

The first tension benchmark run in the product (B02, NCAMP's unnotched tension laminates UNT1 to UNT3, under the founder's benchmark plan of 2026-12-01) found the product's moduli 5.82 %, 5.26 % and 3.71 % above NCAMP's as-measured laminate means, with the product equal to laminate theory to 0.013 % and the mesh moving it less than 0.002 %. The gap was the input, not the model: the measured E1t on the nominal ply. The values were copied correctly, so they were not changed without the founder.

## Options considered

1. Keep the measured means as the default and report the benchmark as it is. Rejected by the founder: every laminate built of 0.0072 in plies is about 2 % stiff along the fibres.
2. Put each measured value on the thickness its own panels had. Rejected: the library states one ply thickness per dataset, and the specimen thicknesses differ from test to test.
3. **A dataset of NCAMP's normalized means, made the default; the measured means kept as a dataset of their own** (chosen by the founder). NCAMP normalizes exactly the values that scale with the fibre content, to the ply thickness the record states, and a project that names the measured dataset still opens with the values it used.

## Decision

- A new dataset `ncamp-im7-8552-2019-rtd-normalized-v1` ("NCAMP 2019 · normalized means"), the first dataset of IM7/8552 and so the one a material named alone takes (`lib/curated-materials.ts`, `materialDatasets`; the engine's `primary`). It holds the measured record's rows with four values from Table 2-1's RTD normalized column, each citing Table 2-1 (p. 28) and its own test summary:
  - E1t 22.99 Msi (measured 23.51; LT summary, p. 30)
  - F1t 362.69 ksi (measured 371.08; p. 30)
  - E1c 20.04 Msi (measured 20.44; LC summary, p. 32)
  - the derived longitudinal compressive strength 248.94 ksi (measured 251.13; p. 28)
- Every other value has no normalized column in Table 2-1 and is the measured record's own: E2t, ν12, G12, the transverse and shear strengths, the compression Poisson ratios, short-beam strength, the ply thickness and the panel properties.
- `ncamp-im7-8552-2019-rtd-measured-v1` stays in the library unchanged and listed second. A spec, case or project that names it keeps its values; one that names the material alone takes the normalized means.
- The home calculator's default (`lib/home-calculator.ts`) and the coupon form's library list (`lib/coupon-form-definition.json`) take the new dataset.
- The B-basis strengths (ADR-0126) get a new dataset too, `ncamp-im7-8552-2019-rtd-bbasis-v2`, listed before the old one so a wing takes it: the same record with the normalized E1t mean, 22.99 Msi from the statistical report's Table 3-3 (NCP-RP-2009-028 Rev B, p. 37), which prints each measured mean with its normalized value beside it. `ncamp-im7-8552-2019-rtd-bbasis-v1` stays with its values, named "NCAMP 2019 · B-basis · measured E1t" so the dataset list tells the two apart; a project that names it opens with the values it used, as the measured means do. The new dataset's moduli so stay the default means' own, and a laminate's stiffness does not change with the strengths chosen, as ADR-0126 decided. Its fibre-direction strengths were already Table 3-1's normalized values; its other moduli have no normalized value and stay as measured. That the founder's choice covers this dataset is the benchmark thread's reading (2026-12-02: a B-basis set paired with the 0.0072 in ply carries the same fibre stiffness error); the founder may still say otherwise.
- The committed checks that name the measured dataset (the coupon checks in `fea/checks/`, the engine case `library-im7-8552-axial-check.toml`, which now names it, and the API example of that case) keep it: they verify a solver on a stated material, and their records stay as solved. The examples that name the material alone (the patch repairs and the wing) take the new default, and their committed answers are written again.

## As built (2026-12-02)

- The dataset is `qualifiedCarbonIM7Normalized` in `lib/qualification-materials.ts`, built from the measured record's rows with the four values replaced; `lib/curated-materials.ts` lists it first. `npm run export:library` wrote `engine/src/anisotropy_engine/data/material-library.json`, and `fea/tools/export_form_definition.py` wrote `lib/coupon-form-definition.json`.
- The committed answers written again from the solvers, each by its own writer: the repair example and its changes (`scripts/repair-choices.py --solve --plies`, `tests/fixtures/repair/`, `lib/repair-choices.json`), the wing example (`scripts/wing-choices.py`, `tests/fixtures/wing/`), the repair and wing shape answers the MCP server is tested with (`mcp-server/tests/fixtures/repair-shape.json`, `wing-shape.json`) and the suggestion answers (`tests/fixtures/suggestion/answers.json`), each held to the API by its own test.
- Before and after, the examples that name the material alone:

| Example | Measured means | Normalized means |
| --- | --- | --- |
| Repair, elastic limit load | 238.5 N/mm | 237.1 N/mm |
| Repair, largest bondline shear by hand | 12.58 MPa | 12.65 MPa |
| Wing, lowest margin (skin plies, case 6) | +0.059 | +0.061 |
| Wing, tip deflection | 207.7 mm | 212.0 mm |
| Wing, first bending frequency | 19.63 Hz | 19.43 Hz |
| Coupon under a force, lowest reserve factor and after two 0° plies | 0.8377 and 1.405 | 0.8216 and 1.377 |
| Wing, front spar web's 45° ply at the root, case 6: in-plane shear at limit load, reserve factor, margin | −41.82 MPa, 1.891, +0.261 | −42.58 MPa, 1.857, +0.238 |
| Wing, web buckling margin, case 6 | +1.622 | +1.573 |
| Repair, solved slice: first limit, largest shear and peel at 100 N/mm | 260.8 N/mm, 11.50 and 4.112 MPa | 259.8 N/mm, 11.55 and 4.164 MPa |
| Repair, solved slice: first ply reaches a strength | 466.1 N/mm | 460.3 N/mm |
| Repair, bond followed: first softens, lets go | 184 and 1,340 N/mm | 182.8 and 1,330 N/mm |

- The answers that the results pull request #307 added (the wing's ply stresses and their working, the project cards' one-sentence verdicts, the marks on the 3D models) merged first and take the same values: its tests and questions moved with them by the mapping above, each new value read from the answers written again. Its test of the drawn deformed shape held the tip to 1 part in 10,000 of the report's deflection, which the drawing's four figures met by chance for 207.68 mm (drawn 207.7) and not for 211.96 mm (drawn 212.0); it now allows half a unit of the fourth figure.
- The question banks carry the new numbers (`tests/assistant-questions/repair.json`, `wing.json`, `cad-wing-shape.json`, `result-suggestion.json`). One repair heading was shortened to stay within 60 characters: "Bond first softens at 182.8 N/mm, 37.38 mm from the middle".
- The B-basis dataset beside the normalized means is `ncamp-im7-8552-2019-rtd-bbasis-v2`, named "NCAMP 2019 · B-basis", E1t 22.99 Msi (record revision 2026-12-02.1); `ncamp-im7-8552-2019-rtd-bbasis-v1` keeps its values and record revision under the name "NCAMP 2019 · B-basis · measured E1t". A first draft changed v1's E1t in place; the merge review found that a project naming it would then open with a new modulus, so it became a dataset of its own. The wing example takes its stiffness from the dataset a material named alone takes, so its answers do not move with it: `scripts/wing-choices.py`, run again, wrote the same files.
- Kept as solved: the page's example result (`tests/fixtures/studio/`), a stored result whose checklist names the measured dataset. Its numbers (16,220 N at 1 mm, Tsai-Hill R = 1.032) are quoted by the question banks, the chat's tests and the home page demo. `fea/tests/test_working.py` now holds its working to the package's answer with the dataset it names. Written again on the normalized means it would read 15,900 N and R = 1.033; that refresh is left as a follow-up.
- The plate tests that hold the plate's marks and words against main's numbers from the third and fourth reviews (`fea/tests/test_plate_kind.py`, `fea/tests/test_followed_plate.py`, the plate chapters of `fea/tests/test_coupon_document.py`) solve on the measured dataset those numbers were found on; the form names the material alone, so the tests name the dataset after it. The planner's wing and repair answers (`tests/fixtures/planner/`) and the browser tests of the repair, the wing, the studio's material and the library page carry the new numbers.
- The form and the tension screen name a library material alone, so they take the new default. Their round-trip tests against the public checks (`fea/tests/test_intake.py`, `fea/tests/test_tension_input.py`, `fea/tests/test_values_input.py`) now hold everything but the dataset to the public check, and the dataset to the library's default.
- Tests run on 2026-12-02 in the cloud container: `npm test` 756 passed, `npm run typecheck` clean, `engine` 981 passed, `api` 1272 passed and 254 skipped (a test database or object store not set), `mcp-server` 167 passed (170 after the latest main), and the 20 finite element test files that name IM7/8552 or solve the repair and the wing 454 passed and 1 skipped once their pins were moved. After the B-basis change and CI's first run: the browser suites (`playwright.studio.config.ts` 136 passed, `playwright.site.config.ts` 145 passed and 7 skipped), `api` against a local database 1522 passed (one test of a database password failed only because the local database trusts every login), and the finite element files CI found failing (`test_plate_kind.py`, `test_followed_plate.py`, `test_coupon_document.py`, `test_values_input.py`) pass. The whole finite element suite runs in the pull request's checks. After the B-basis set got its own id: `npm test` 757 passed and 1 skipped, `npm run typecheck` clean, `engine` 981 passed, `api` 1272 passed and 254 skipped, `mcp-server` 170 passed.

## Why (evidence)

- The source: CAM-RP-2009-015 Rev B, Table 2-1 (p. 28), RTD column, "Normalized & Measured (Normalized by CPT=0.0072 inch)"; the LT summary (p. 30) and the LC summary (p. 32) print the same means. Read on 2026-12-02 from the publisher's PDF of the report the measured record already cites (its fingerprint, from 2026-10-10, is in `lib/source-provenance.ts`; the copy read on 2026-12-02 was not fingerprinted).
- Laminate theory on the B02 laminates against NCAMP's as-measured laminate tension moduli (SAR NCP-RP-2009-028 Rev B, Tables 5-2, 5-4 and 5-6, pp. 59, 61 and 63), computed with the engine on 2026-12-02:

| Laminate | NCAMP, as measured | Measured means | Normalized means |
| --- | --- | --- | --- |
| UNT1, 25/50/25, 16 plies | 8.34 Msi (57.50 GPa) | 60.85 GPa, +5.82 % | 59.65 GPa, +3.74 % |
| UNT2, 10/80/10, 20 plies | 5.23 Msi (36.06 GPa) | 37.96 GPa, +5.26 % | 37.35 GPa, +3.58 % |
| UNT3, 50/40/10, 20 plies | 13.20 Msi (91.01 GPa) | 94.38 GPa, +3.71 % | 92.41 GPa, +1.54 % |

- The B-basis dataset's E1t: the statistical report's Table 3-3 (p. 37), RTD, "23.51 (22.99)", read on 2026-12-02 from the publisher's PDF. That copy's SHA-256 begins 15afcb03, not the 6313ba07 recorded in `lib/source-provenance.ts`; every value the B-basis record holds reads the same in it.
- The tests that pin the record: `tests/curated-materials.test.ts` (the four values, their pages and bases, every other row the measured record's; the new B-basis dataset's moduli the default's, every other row v1's, and v1's E1t the measured mean), `engine/tests/test_library.py`, `engine/tests/test_wing.py` (the wing takes v2), `api/tests/test_library_api.py`, `mcp-server/tests/test_server.py`.

## Consequences

- Every laminate of IM7/8552 named alone is about 2 % less stiff along the fibres, and its fibre-direction strengths 1 % to 2 % lower. Results stored before keep the dataset id they were made with and say so; run again, a project that named the material alone gets the new values.
- The repair example's elastic limit load goes from 238.5 to 237.1 N/mm (the numbers ADR-0136 quotes move by about 0.6 %); the wing example's margins move with its skin stiffness.
- The benchmark's deciding comparison stays the as-measured laminate means with its 5 % mark (the brief, amended 2026-12-02); the normalized means are reported beside it.

## How we will know it was wrong

- A benchmark of IM7/8552 laminates built of plies of a known thickness other than 0.0072 in shows the normalized means further from the tests than the measured ones.
- NCAMP revises Table 2-1, or a reader shows a value of the new dataset that is not the report's normalized RTD mean.
