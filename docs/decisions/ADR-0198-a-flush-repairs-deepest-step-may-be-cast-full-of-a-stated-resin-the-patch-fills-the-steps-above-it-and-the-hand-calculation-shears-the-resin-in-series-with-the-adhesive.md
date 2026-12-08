# ADR-0198: A flush repair's deepest step may be cast full of a stated resin: the patch fills the steps above it, and the hand calculation shears the resin in series with the adhesive

- Status: Proposed
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Yes, in this order", on the card for finishing the repair plan, whose slice 6b(ii) is woven plies and a hole filled with a stated resin) | Drafted by: Claude Code
- Related: [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0130](ADR-0130-a-bonded-repairs-hand-calculation-is-the-stepped-lap-as-a-shear-lag-model-in-the-engine-the-patchs-force-at-every-step-boundary-the-adhesives-elastic-limit-and-the-long-overlap-strength-of-a-yielding-adhesive.md), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `engine/src/anisotropy_engine/repair/description.py`, `engine/src/anisotropy_engine/repair/section.py`, `engine/src/anisotropy_engine/repair/patch_lap.py`, `engine/src/anisotropy_engine/repair/step_lap.py`, `fea/src/anisotropy_fea/repair_model.py`, `fea/src/anisotropy_fea/repair_bond.py`, `fea/src/anisotropy_fea/repair_plies.py`, `lib/repair.ts`
- Area: engine, fea, website

## Context

A repair often fills the bottom of its cut with something other than patch plies. Where the damage is cut out, the deepest pocket, as wide as the damage, may be cast full of a resin, a potting or a filler, and the patch's plies are laid over it. Since ADR-0131 every step of a flush repair holds a group of patch plies, lined with adhesive on its floor and up its cut face. The description had no word for a pocket filled with anything else, and the hand calculation's last stretch, "over the floor", had the whole patch bonded to the plies under the cut by one bondline.

## Options considered

1. Read the pocket as a patch group of the resin's constants, typed as a ply isotropic in its plane. Rejected. The group would be lined with adhesive that is not there. It would be checked by a ply's criterion with strengths a resin does not have. And the patch's count of plies would include it.
2. Leave the pocket empty: a void under the patch. Rejected. The patch over it would carry its load with nothing under it, which reads the repair weaker over the pocket than it is, and a filled pocket is the common case.
3. A pocket as its own part of the description, filled with a stated isotropic resin. The resin is cast against the cut: no adhesive under it or up its face. The adhesive on the ledge above runs on over its top, and the patch has one group fewer. Chosen.

For the hand calculation over the pocket:

1. Leave the resin out of the lap: the adhesive alone between the patch and the plies under the pocket. Rejected. The resin is a layer the load must shear through, as soft in shear as the adhesive and several times thicker. It would read the patch taking up load over the pocket far faster than it does.
2. The resin in series with the adhesive. The same shear stress passes through both and their slips add, so it is a thicker bondline of the same adhesive: G/eta becomes 1/(eta/G + t_r/G_r). The resin's own stretch along the load is left out. Chosen.
3. A third adherend in the lap for the resin's stretch. Rejected. The shear-lag model of ADR-0130 has two adherends, the resin's modulus is a few hundredths of a ply's, and the slice solves the resin's share anyway.

For the resin's face against the cut in the slice:

1. Tied to the laminate's cut ply. Rejected as the default. That butt joint is the kind the slice leaves open on every other cut face, as the first thing to crack in tension across a thin layer. On the example, tied and open gave the same loads in the plies run (the first crack, the run's last load), so the choice is the convention's, not a measured difference.
2. A strip one bondline wide against the face, read as the adhesive's cut faces are: open unless the cut faces are asked bonded. Chosen.

## Decision

- **The description.**
  - A `[pocket]` table states what fills the deepest step: `fill = "patch"` (what every step holds unless said; the table then states nothing else) or `fill = "resin"` with the resin's Young's modulus `E` and Poisson's ratio `nu`, and a `name` when one is given ("Resin" unless said).
  - `PocketResin` checks them: the modulus positive, Poisson's ratio above -1 and below 0.5, and a name.
  - A pocket needs a step above it and plies under it. A repair of one step, a cut through every ply, and an external repair are refused in words.
  - The patch has `steps - 1` groups. Unless said, they take the angles of the plies removed above the pocket, and a stated patch lists that many plies.
- **The slice.**
  - The resin fills the pocket out to R_n and up to the ledge of step n - 1, with no adhesive on the floor or up the cut face.
  - "Adhesive over the resin" runs from the middle to R_n at the ledge's level, and the ledge's adhesive runs on from R_n.
  - The resin's last bondline's width against the cut face is a rectangle of its own ("Resin against the cut face of step n").
  - The areas, volumes and bondline lengths gain "resin" only for a repair with a pocket, so a repair without one reports as before. The report gains `pocket` (null without one).
- **The hand calculation.** The lap's last stretch is "Over the resin": the whole patch over the plies left under the pocket, from R_n to the middle, with `Step.layer_m_per_pa = g / G_r` in series with the adhesive.
- **The solves.**
  - The slice gives the resin its isotropic stiffness (`resin_stiffness`), and its forces add the resin's.
  - A bond is adhesive over the laminate or over the resin.
  - No ply's criterion reads the resin.
  - The resin's face against the cut is open unless the cut faces are bonded, and is reported as a cut face when they are.
  - The bond run pairs the adhesive over the resin as it pairs the floor's.
  - The plies run keeps the resin elastic and leaves it out of the plies' counts.
  - The Abaqus and Ansys files carry it as one more material.
- **The page.** The patch step offers "Deepest step filled with": patch plies or resin, with the resin's two constants. The resin is drawn in its own plain colour and named when picked. The slice's table of the lap's boundaries gains a resin column for a repair with a pocket.

## As built (2026-12-08)

- Engine:
  - `POCKET_FILLS`, `PocketResin`, `Repair.pocket`, `.patch_groups`, `.patch_over`, and the pocket's refusals in `description.py`;
  - `section.kinds`, and the pocket's rectangles and bondline in `regions`, `region_at` and `bond_lengths`;
  - `Step.layer_m_per_pa` and the series term in `step_constants`;
  - "Over the resin" in `lap_steps`;
  - `resin_stiffness` in `solid.py`;
  - `[pocket]` in `repair_file.py`.
- The constructed case `engine/validation/patch_repair_cases/constructed-cross-ply-patch-over-a-pocket-filled-with-resin.toml`, worked without the engine by `stepped_patch_repair` in `engine/validation/closed_forms.py`, which now takes a pocket.
- FEA:
  - `repair_model.BONDED_TO`, `SliceAnswer.resin_force`, `Boundary.resin`, the resin in `region_stiffness`, `is_cut_face` and `slice_report`;
  - `repair_bond`'s pairs over the resin;
  - `repair_plies`' resin elements without damage;
  - `repair_shape.lined_faces`, and the bond over the resin in `SliceMesh.bond_to_laminate`.
- Page: `POCKET_FILLS`, `POCKET_FIELDS`, `pocketFill`, `withPocket`, the rail's `PocketFields`, the stated groups' "Deepest step", the resin's colour, words and boundary column.
- Theory: the engine's Sections 16, 17 and 18, and `fea/docs/theory.md` 11.1, 11.2, 11.3, 11.4, 12.2 and 13.5.

## Why (evidence)

- `engine/tests/test_patch_repair.py`:
  - The constructed case agrees with its closed form within 1e-9: sizes, the five kinds' areas and volumes, the bondline, every step's stiffnesses, the boundary forces, the shear at every step's ends and the elastic limit load.
  - The pocket's rectangles agree with the level-by-level rule. Its envelope is the plain repair's, filled: the areas and the volumes add up to the same.
  - A layer in series equals a thicker bondline of the same adhesive to 1e-12.
  - A pocket's refusals and the file's are in words.
- `fea/tests/test_repair_model.py`, on the example with its deepest step filled with a 3.8 GPa resin:
  - The forces add up to the load within 1e-6 at every station.
  - The patch's force at every boundary of the lap is within a hundredth of the load of the hand calculation's, the largest gap 0.57 % at the inner end of ledge 3.
  - The resin carries under 2 % of the load, 0.76 % at the middle.
  - Asked bonded, the resin's face is a cut face of its own.
- `fea/tests/test_repair_bond.py`: the bond over the resin is pairs. With the bond whole, the patch's force midway along every step is CalculiX's within 0.3 % of the load.
- `fea/tests/test_repair_plies.py`: a small repair with a pocket is carried until it cannot hold the load, the plies around the resin crack, and the resin never does.
- `fea/tests/test_repair_files.py`: the Abaqus file of a slice with a pocket, solved by CalculiX, gives the deck's stresses within 1e-9. No Abaqus or Ansys run has been made of it: UNVERIFIED there.
- `fea/tests/test_repair_shape.py`: the mesh and the solids of a repair with a pocket measure back to the description.
- `tests/repair.test.ts`, `tests/repair-model.test.ts`: the page's fill, fields, file order and words.
- No answer of a repair without a pocket moved. The stored answers of the examples are unchanged but for the report's new `pocket: null`.

## Consequences

A repair whose damage is cut out and potted before the patch is laid can be described, solved by hand and in the slice, and carried until it cannot hold the load. The patch's plies stated for such a repair are one group fewer. The resin's strength is not stated and not checked: a resin that cracks before the plies and the bond do is not seen, and the run's load would then be high. A resin pocket in an external repair, a pocket deeper than one step, and a filler that is not isotropic are not stated. The chat cannot state a pocket yet: the page and the repair file can.

## How we will know it was wrong

A potted repair tested to failure cracks in its resin first, or its patch's strain over the pocket, read by a gauge, is outside what the slice gives by more than the scatter of the test. Or a slice with its resin's face bonded and one with it open bracket a test that the open reading is far below.
