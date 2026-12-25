# ADR-0195: A strip gripped at its ends is solved free to bend by our own plane elements stiffened by its pull, with CalculiX's large-rotation solve as its twin

- Status: Proposed; the bond's and the plies' runs stiffened by the pull's turning part alone since amendment 1 (confirmed by the founder)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Yes, in this order", on the card for finishing the repair plan, whose slice 6b(i) names a hold gripped at the ends and free to bend) ; Founder, 2026-12-25 (chose "Yes, fix both" on the card asking whether to fix two solver faults that made a repair's load read high, amendment 1) | Drafted by: Claude Code
- Related: [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), [ADR-0067](ADR-0067-we-build-on-open-source-solvers-our-kernel-stays-the-fast-path-for-flat-linear-laminates-and-new-physics-comes-from-calculix-under-our-composite-layer.md), `fea/src/anisotropy_fea/repair_grips.py`, `fea/src/anisotropy_fea/bond_solver.py`, `fea/src/anisotropy_fea/repair_model.py`, `engine/src/anisotropy_engine/repair/description.py`
- Area: fea, engine, website, assistant

## Context

A repair tested in a laboratory is a coupon: a strip, cut straight across by its repair (ADR-0131 amendment 4), gripped at its two ends in a test machine and pulled. The slice of ADR-0132 holds the laminate's bottom face flat, as a panel on its structure nearly is. A coupon is not held so. A patch on one side of it, or a flush repair's cover plies, moves the strip's neutral axis off the line the grips pull along, so the load bends the strip, and the pull straightens it again.

Measured on the example repair made a strip 26 mm wide and gripped at its ends, at 100 N/mm:

- A linear solve of the strip, each grip clamped, bends its middle 0.93 mm: the pull's straightening is missing. With the grip free to turn, about 2 mm.
- CalculiX's large-rotation solve of the same model (NLGEOM) bends it 0.098 mm, and its largest bondline shear is 3 % above the strip held flat (11.95 MPa against 11.61 MPa).
- On a stiffer repair at a higher load, gripping moved the largest bondline shear by about a tenth.

So how a strip is held changes the answer, and neither the flat slice nor a linear solve gives the gripped one.

## Options considered

1. **Keep the slice held flat and say so.** No work. It leaves a coupon's answer out by up to a tenth on the bondline.
2. **CalculiX's large-rotation solve as the answer.** It is the true geometry. It takes 13 iterations of the whole model on the example (15 s against 3 s for the flat slice), and more at higher loads. The limit loads of ADR-0132 come from scaling one linear answer; with a load-dependent answer each would need a solve of its own, a minute or more on the example, beyond the page's 120 s on a large slice. Its stress is the stress in the turned element (Cauchy's), which the slice's readings would first have to turn back.
3. **Our own plane elements, stiffened by the pull (chosen).** The solids' matrix plus the initial-stress (geometric) matrix of the stress the slice held flat carries under the same load, scaled with the load: (K + (N/N0) K_sigma) u = (N/N0) f0. One factorisation per load, so each limit load is found by solving again, a few solves each. It leaves out what changes past the strip's small turns, which the twin measures.
4. **A beam model of the strip (Goland and Reissner's kind).** Closed form and fast, but it gives no stresses through the plies and the bondline, the slice's whole point.

## Decision

Option 3. The repair's description states how the panel is held, `[panel] held = "flat"` (the default) or `"ends"`: a strip gripped at its two ends, free to bend between them, the panel's length then being its free length between the grips (`Repair.panel_held`). Only a strip may be gripped: a round repair's panel bends in three dimensions, which the slice through its middle cannot follow. A gripped strip is solved pulled only: pressed between its grips it may buckle, which this model does not follow.

- **The model** (`repair_grips.gripped_slice`): the slice of ADR-0132 with its bottom face free; the panel's end is the grip's edge, held through the thickness, its nodes tied to move along the load as one, the load one force on that movement; the solids stiffened by `bond_solver.stress_stiffness` of the held-flat stress (`repair_grips.flat_stress`) times the load over the load it was solved at.
- **What is read** is the slice's answer, unchanged (`slice_answer`), with two changes: the force a cut carries along the load includes the stress turned with the element (`repair_grips.along_load`), and the check far from the repair asks that the section there be plane, a stretch and a curvature, where the flat slice asks for the far field's strain (`repair_model.laminate_strain`).
- **The three limit loads** (adhesive, peel, first ply) are each found by solving again until the stress reaches its strength within 1e-5 (`repair_grips.gripped_limits`): the answer does not grow with the load.
- **The twin** is CalculiX's large-rotation solve of the same mesh (`*STEP, NLGEOM`, the grip's nodes tied by `*EQUATION`, one `*CLOAD`), its Cauchy stress turned back to the second Piola-Kirchhoff stress with the printed movements and held to the engine's stiffness times its Lagrange strain within 1e-3 (`repair_model.read_results` for a gripped strip). It runs with `--twin`; the page's solve does not wait for it.
- **The bond followed to failure and the plies carried to failure** hold the strip the same way: `bond_solver.BondModel` takes tied movements and a stiffening per unit of load factor, `follow` solves with the stiffening at each state's load factor, and `ply_damage.Holder` stiffens each solve at the load it holds.
- **A bond's slip takes its bondline's turn** (ADR-0140 amendment 5). The bond's pairs stand a bondline's thickness apart, so a turn of the bondline slid them: the bond's model bent the gripped strip 0.53 times as far as the slice. Each pair's slip now adds the thickness times the bondline's slope (`bond_solver.bondline_turn`), on every repair, held flat or gripped.
- **The Abaqus and Ansys files** state the same model with `nlgeom=YES` and `*Equation`, and `NLGEOM,ON` with a coupled set; reading their runs back is not built yet.
- **The page** offers "How the panel is held" on the load's step for a strip, and words the gripped solve and its bend; the AI's `describe` tool states `panel.held`.

## As built (2026-12-08)

`repair_grips.py` (new); `bond_solver.point_gradients`, `point_stresses`, `stress_stiffness`, `bondline_turn` and `BondModel.tied`, `stiffening`, `turn`, `reduction`; `repair_model` hold `"ends"`, `grip_nodes`, `laminate_strain`, `SliceAnswer.found_limits` and `deflection_m`; `repair_bond.build_bond_model` and `repair_plies` gripped; `repair_files` writes the gripped files; the engine's `Repair.panel_held` and `changes.STATED_PATHS["panel.held"]`; the page's `PANEL_HOLDS`.

## Why (evidence)

On the example repair made a strip 26 mm wide, gripped, 6,344 elements, 100 N/mm (`fea/tests/test_repair_grips.py`):

| | ours | CalculiX, large rotations | apart |
| --- | --- | --- | --- |
| largest bondline shear, MPa | 11.966 | 11.954 | 0.11 % |
| largest peel, MPa | 4.132 | 4.139 | 0.17 % |
| middle's movement, mm | -0.0975 | -0.0977 | 0.12 % |

Our solve took 4 s with its three limit loads (9 solves), CalculiX's 15 s. On a stiffer repair at a higher load the two stayed within 1 % on the shear and the deflection and 2 % on the peel, the one the strip's turn moves most. The forces at every station add up to the load within 1e-10 in ours and 1e-7 in CalculiX's, read with the turned stress. The bond's model, its bond whole, bends the gripped strip 0.0967 mm, within 0.9 % of the slice, on three meshes (0.0513 mm before its slip took the bondline's turn). The bond followed to failure on the gripped example first softens at 198.0 N/mm and lets go at 1,459 N/mm (held flat: 207.8 and 1,314).

## Consequences

- A coupon can be stated as it is tested, and every run of the repair (slice, bond, plies) answers it gripped.
- A gripped answer costs a few solves where the flat one costs one; the page's limits (40,000 elements, 120 s) still hold, unmeasured at the largest slice.
- The width strain stays each station's own, uniform through the thickness: a narrow strip's curl across its width as it bends is not modelled, and the page's limits say so.
- The energy that leads `follow` is worked out as for a model whose stiffness does not change with the load; with the stiffening it is no longer exactly the energy the bond spends, only the size of the step. Every state it reaches is in equilibrium.

## How we will know it was wrong

- The twin differs from ours by more than 1 % on the largest shear or the deflection, or 3 % on the peel, on any repair we solve: then the strip turns too far for a linearised stiffening, and the answer must follow the turns.
- A published coupon's measured bend, or its strain on its two faces, differs from ours by more than its scatter.

## Amendment 1, 2026-12-25 (the bond's and the plies' runs are stiffened by the pull's turning part alone; confirmed by the founder)

**Context.** The initial-stress matrix of `stress_stiffness` acts on both movements: it resists the strip's turning, which is what the pull does to a bent strip, and it resists its stretching, by a part of the order of the strain. It is made from the held-flat stress of the undamaged strip and scaled with the load. While every ply is whole the second part is small and belongs to a large-rotation solve. In the run that carries the plies to failure it does not fall as they break, so a ply broken through still carries load along the strip through it. The run's own check, that the plies' forces add up to the load at every station, counted that share as the plies' own (`along_load`), so it could not see it. The error is on the unsafe side. A plain [0/90]s strip with nothing bonded on, gripped, held every load tried; held flat it breaks between 933 and 937 N/mm. The panel without its repair was already carried held flat for this reason ([ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md) amendment 3), but the repair itself was not.

**Options.**
1. Make the matrix again at every turn of a hold from the stress of the damaged strip. Rejected for now: the matrix must be assembled and factorised at every turn, and on two repairs it moved the load carried by 1 % or less beside option 2 (a trial kept outside the repository).
2. Keep the turning part alone, σx along the load on the movements through the thickness (von Kármán's term), from the held-flat stress as before (chosen). It puts no force along the load, so a cut carries what its plies carry and nothing else.
3. Lower the matrix with each element's damage. Rejected: an element's stress along the load does not fall with its damage in the way its stiffness does, so the rule would be made up.

**Decision.** Option 2, for the bond's run and the plies' run (`bond_solver.turning_stiffness`, used by `repair_bond.build_bond_model`). The turned stress is taken out of both runs' sums of the forces along the load (`repair_bond._force_along`, `repair_plies._forces_along`), so the check is now on the plies' stress alone. The elastic slice (`repair_grips`) keeps the whole matrix: nothing breaks in it, and CalculiX's large-rotation solve is its twin.

**Evidence.** `fea/tests/test_repair_plies.py`, `fea/tests/test_repair_grips.py`:
- the plain [0/90]s strip gripped now breaks between 933.9 and 938.1 N/mm, held flat between 933.3 and 937.4;
- a pulled cantilever bends at its tip as the closed form gives with the turning part alone as with the whole matrix, within 1 %; turned as one, the two resist alike; stretched, the turning part puts no force along the pull;
- a yielding [45/-45]s strip gripped returns its plies' shear law within a part in ten thousand, where the law was off by about twice the strain;
- the bond's model, its bond whole, bends the gripped example at 100 N/mm 0.0968 mm (0.0967 before; the slice 0.0975). Its bond first softens at 197.6 N/mm (198.0 before) and lets go at 1,455 N/mm (1,459 before);
- the small repair of the tests, made a strip and gripped, carries 335.8 N/mm where it read 479.1 (both amendments of this day, [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md) amendment 8 the other).

**What it does not do.** A run kept with a gripped strip from before this change keeps its load until it is carried again.

**How we will know it was wrong.** A gripped strip of a symmetric laminate with nothing bonded on breaks at another load than held flat, or a large-rotation solve whose plies break gives a gripped repair a load further from ours than the meshes move it.
