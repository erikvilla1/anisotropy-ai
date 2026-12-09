# ADR-0196: A gripped strip is read as its test reads it: a stated gauge on one face, its strain and chord modulus, the load against its strain, and the load over the strip's width

- Status: Proposed
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("our software should be able to produce graphs if needed as well, but our reports should have the software getting the values", on how benchmark reports show the product's own values; and "Yes, in this order", on the card for finishing the repair plan) | Drafted by: Claude Code
- Related: [ADR-0195](ADR-0195-a-strip-gripped-at-its-ends-is-solved-free-to-bend-by-our-own-plane-elements-stiffened-by-its-pull-with-calculixs-large-rotation-solve-as-its-twin.md), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), `fea/src/anisotropy_fea/repair_model.py`, `fea/src/anisotropy_fea/repair_grips.py`, `fea/src/anisotropy_fea/repair_bond.py`, `fea/src/anisotropy_fea/repair_plies.py`, `engine/src/anisotropy_engine/repair/description.py`, `lib/repair.ts`
- Area: fea, engine, website, assistant

## Context

A repair coupon's test reports what its instruments read: the strain over a gauge on one face (an extensometer's knife edges or a strain gauge, a stated length, centred on the repair), the load over the laminate's cross-section against that strain, the modulus from that curve, and the load in force on the whole coupon. Since ADR-0195 the product solves a strip gripped at its ends, but it gives the load per unit width and the movement of the panel's end only: the end's movement includes the grips' whole free length, and no face is read. An engineer comparing with a test, or a benchmark report showing the product's own values (the founder, 8 December 2026: "our reports should have the software getting the values"), had to read a gauge from the field files and multiply each load by the strip's width by hand.

## Options considered

1. The strain from the panel end's movement over the free length. Rejected: a test's gauge is shorter than the length between the grips and reads one face; a patch on one side bends the strip, so the two faces stretch differently.
2. The far field's strain from laminate theory. Rejected: it does not see the repair, which is what the coupon tests.
3. A gauge the engineer states, its length and its face, read on the solved movements. Chosen.

For the modulus:

1. The secant at the solved load (its stress over its strain). Rejected as the headline: it changes with the load the engineer happened to state, since the pull straightens the strip.
2. A chord between two of the gauge's strains, each found by solving again. Chosen, between 0.1 % and 0.3 %, the range ASTM D3039 gives a tensile chord modulus (UNVERIFIED against the standard's own text, which could not be reached from the build container).
3. The initial tangent. Rejected: no test reads it.

For the force on the strip: the reports state the strip's width, and the page multiplies (chosen), so every load per unit width the reports already hold keeps its one meaning.

## Decision

- `[panel] gauge` (a length) and `gauge_face` ("back", unless said, or "front") state a gauge centred on the repair of a strip gripped at its ends; refused on a panel held flat, at or beyond the length free between the grips, and for a face without a length. The repair chat and the planner may state both (`panel.gauge`, `panel.gauge_face`).
- The gauge's strain is one row times the movements: twice the movement along the load at half the gauge's length from the middle, on the face, by the element edge's quadratic shapes (`repair_model.gauge_row`). The front face is the highest solid there that is not adhesive.
- The solved slice gives the strain under the stated load and the chord modulus, the load per unit width over the laminate's thickness between the two loads at which the gauge reads 0.1 % and 0.3 % (`repair_grips.gauge_reading`); CalculiX's twin reads the same row on its own movements.
- The bond's run and the plies' run read the same row at every state (`RepairBondModel.gauge_strain`): the bond's curve, the plies' loads held, and the largest load held with its load over the laminate's thickness. The page draws the plies' loads held against the gauge's strain when a gauge is stated, the curve a test draws.
- The three reports give a strip's width (`strip_width`); the page gives a strip's limit loads, the load at which the bond lets go and the loads held and not held also as the force over the strip's width (kN from a thousand newtons on).

## As built (2026-12-08)

- Engine: `Repair.gauge_length_m`, `Repair.gauge_face`, `GAUGE_FACES`, `[panel] gauge, gauge_face`, the report's `gauge`; `changes.STATED_PATHS["panel.gauge"]`, `["panel.gauge_face"]`; the planner's path words.
- FEA: `repair_model.gauge_row`, `element_kinds`, `strip_width`, `gauge_report`, `SliceAnswer.gauge`; `repair_grips.gauge_reading`, `GAUGE_CHORD`, `_reached` (the search `_found` now uses), `twin_differences`' `gauge`; `RepairBondModel.gauge`, `gauge_strain`, `BondState.gauge_strain`, `BondAnswer.gauge_strains`, `gauge_words`; `PliesState.gauge_strain`; the reports' `gauge`, `gauge_strain`, `nominal_stress`, `strip_width`. `fea/docs/theory.md` 11.7.
- Page: the load's step offers the gauge's length and face once the strip is gripped (holding it flat again takes the gauge away); the solved slice's lines, the plies' lines, table and curve, and the bond's let-go line read it; `overStrip` gives a load over the strip's width.

## Why (evidence)

`fea/tests/test_repair_gauge.py`, on the example repair made a strip 26 mm wide, gripped, under 100 N/mm, its 50 mm gauge:

| | back face | front face |
| --- | --- | --- |
| strain under 100 N/mm | 0.1117 % | 0.1042 % |
| chord modulus, 0.1 % to 0.3 % | 63,150 MPa | 63,700 MPa |
| CalculiX's large-rotation solve, its strain from ours | 0.07 % | 0.07 % |
| the bond's model, the bond whole, from the slice | 0.53 % | 0.07 % |
| the plies' model, nothing damaged, from the slice | 0.53 % | 0.07 % |

- The row reads a movement that grows with r and with r squared exactly (to 1e-12), on both faces; a gauge 0.1 % shorter than the free length reads twice the grip's movement over its length within 0.2 %, on both faces.
- At each of the two loads found the gauge reads its strain within 2e-5; scaled from the stated load they would be off, as the pull straightens the strip.
- The bond's run gives the gauge's strain at every state of its curve, rising with the load up to its largest.

## Consequences

A strip's test can be read on the page as the test reads it, and a report can show the product's own modulus, curve and force. The gauge is a reading only: it changes no answer, and a repair without one is solved and reported as before. A narrow strip's curl across its width is not modelled (ADR-0195), and the gauge reads the slice's plane movement: a gauge on a face that curls reads the curl's share as nothing.

## How we will know it was wrong

A test whose gauge, face and load we can state reads a modulus outside its own scatter while the hand-set model is otherwise right; or ASTM D3039's own text gives another strain range for the chord modulus (then `GAUGE_CHORD` follows it, and this record says so).
