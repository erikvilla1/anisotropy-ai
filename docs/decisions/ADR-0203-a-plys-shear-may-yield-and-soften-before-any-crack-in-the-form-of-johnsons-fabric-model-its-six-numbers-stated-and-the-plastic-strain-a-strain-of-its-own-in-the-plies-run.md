# ADR-0203: A ply's shear may yield and soften before any crack, in the form of Johnson's fabric model: its six numbers stated, and the plastic strain a strain of its own in the plies run

- Status: Proposed
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Yes, in this order", on the card for finishing the repair plan, whose slice 6b(iv) is the shear non-linearity of fabric plies) | Drafted by: Claude Code
- Related: [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), [ADR-0197](ADR-0197-a-repairs-ply-may-be-woven-its-weft-breaks-as-its-warp-does-at-its-own-strength-and-energy-and-its-crack-between-the-two-only-slides.md), [ADR-0200](ADR-0200-a-repairs-patch-plies-may-part-from-each-other-where-the-repair-says-the-slice-is-split-along-every-line-where-two-lie-one-on-the-other-and-each-pair-follows-the-stated-law-beside-the-bonds.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `engine/src/anisotropy_engine/repair/description.py`, `engine/src/anisotropy_engine/repair/repair_file.py`, `fea/src/anisotropy_fea/ply_damage.py`, `fea/src/anisotropy_fea/repair_plies.py`, `lib/repair.ts`
- Area: engine, fea, website

## Context

Since ADR-0141 a repair is carried until its plies and its bond cannot hold the load. Each ply is linear up to a crack: its shear stress is G12 times its shear strain until the matrix crack begins at F6. A fabric's resin does not behave so. Measured in a ±45° tension test, its shear stress bends away from the line at a fraction of F6, and the ply keeps a plastic strain when unloaded. A laminate with ±45° fabric plies pulled along 0° therefore strains more under a load than the linear plies say, and its 0° plies reach their fibre strength at a lower load. A run of such a laminate with linear plies reads a load too high, and no change to its strengths may fix that: the strength is what was measured. The published form most used for fabrics is Johnson's (Johnson, A.F., "Modelling fabric reinforced composites under impact loads", Composites Part A 32 (2001) 1197-1206), which Abaqus offers as its ply fabric material, with its numbers measured on the ±45° test.

## Options considered

The law:

1. Johnson's fabric form: plasticity on the effective shear stress, yield σy0 hardening as σy0 + C e^n, and a shear damage d12 = min(α ln r, dmax) beginning at S. Six numbers, the ones a ±45° test is reduced to for Abaqus's ply fabric material. Chosen.
2. A curve of shear stress against shear strain, stated as points (Hahn and Tsai's cubic, or a table). Rejected for now. It carries no plastic strain and no loss of stiffness, so it unloads along the loading curve, and a repair whose plies unload in one place as they load in another would read wrong. It may be added later as another way to state a ply.
3. A secant shear modulus lowered once a stress is reached. Rejected. It has no measured numbers behind it and would be a setting tuned to a load.

Where the plasticity acts:

1. On the effective stress G12 (γ − γp), the damage outside it. Chosen. It is Johnson's (the yield surface of the undamaged resin) and keeps the return to the yield stress a one-number problem in each element. The Abaqus pages read do not say which stress the yield function uses: UNVERIFIED against the model's own text, to be checked on the published single-element curve before a benchmark relies on it.
2. On the nominal stress (1 − d12) times it. Rejected for the reason above; it is the other reading of the same pages.

The strain the hardening counts: the tensor's plastic shear, half the engineering one, as Abaqus writes σ12 = 2 G12 ε12 with ε12 the tensor's. Chosen. Counting the engineering shear instead gives another curve from the same C and n, so the theory and the page say which.

How the solve carries it:

1. The plastic strain as a strain of its own, a load on the slice, the stiffness elastic with the damage: each turn of a hold solves, then each element returns to its yield stress at the strains found. Chosen. It needs no new solver and no tangent: the hold of ADR-0141 already turns until nothing grows.
2. A tangent stiffness and Newton's method. Rejected for now: the holds of ADR-0141 are fixed points, and one element yielding among cracking ones would need both.

## Decision

- **The description.** A ply material, from the library or typed in full, may state all six numbers or none: `shear_yield`, `shear_hardening` and `shear_damage_onset` as stresses in the file's units, `shear_hardening_power`, `shear_damage_rate` and `shear_damage_most` (at most 1) as numbers. `PlyShear` checks them, and `RepairMaterial.shear` holds them. Nothing is derived; a material without them is followed as before.
- **The plies run.**
  - `PlyDamage` takes the six numbers per element. An element of such a ply keeps three more numbers: its plastic shear strain γp, its plastic strain so far e and its shear damage d12. A model with no such ply keeps five damages an element, as before, and runs as before.
  - Its effective shear stress is G12 (γ12 − γp). Past σy0 + C e^n the plastic strain grows by the Δe that brings it back, |τ̃| − 2 G12 Δe = σy0 + C (e + Δe)^n, found by halving. Its shear damage is min(α ln r, dmax), r the largest |τ̃| / S so far. The ply's shear stiffness is (1 − d12) times what its cracks leave.
  - The plastic strain enters each solve as a stress taken out of each element (`plastic_stress`), as the width strain does. A matrix crack, or a woven ply's crack in shear, slides by the elastic part of the strain with the stiffness d12 leaves.
  - A hold stops when neither damage nor plastic strain grows. The first softening may be a ply's shear softening or yielding; the order gains `shear_softening` and `shear_yield`; what had failed counts the elements yielded and softened in shear, with no count "through".
- **The page.** Each ply material's step offers "How its shear yields and softens", the six fields, all or none. The run's words name the shear yielding and softening, and a ply that has only yielded or softened is not said to have given.
- The hand calculation, the elastic solve, the bond run and the Abaqus and Ansys files keep every ply's shear linear.

## As built (2026-12-08)

- Engine: `PlyShear` and `RepairMaterial.shear` in `description.py`; `SHEAR_LAW` and `_shear` in `repair_file.py`.
- FEA: in `ply_damage.py`, `PlyDamage`'s six fields and `bends`, `shear_state`, `effective_shear`, `shear_yield_now`, `_bend`, `plastic_stress`, the eight-number damage, and `Holder._answer(bent=True)`; in `repair_plies.py`, the law per element in `build_plies_model`, `PliesState.shear_yield` and `.shear_softening`, `CRACKS`, `BENDS`, `EVENTS` and the onset.
- Page: `SHEAR_FIELDS` and the material rows in `lib/repair.ts`, the rail's fieldset, and the run's words (`CRACK_WORDS`, `ONSET_WORDS`, `EVENT_WORDS`, `BENDING`).
- Theory: `fea/docs/theory.md` 13.6 (13.7 is now what the run leaves out).

## Why (evidence)

- `fea/tests/test_ply_damage.py`: sheared along a rising path to 250 MPa of effective stress, a ply follows its law worked by hand from the effective stress (γ = τ̃/G + 2((τ̃ − σy0)/C)^(1/n), carrying (1 − d12) τ̃) within 2 parts in a million, its shear damage stopping at dmax. A 45° bar pulled and held across its width is held at the strain P = (E1 + E2) ε / 4 + τ(ε) gives, worked by hand, within a part in ten thousand at twelve loads, and its first softening is the shear damage's at S exactly.
- `fea/tests/test_repair_plies.py`: on a small repair with 45° plies, a law stated far above any shear the slice reaches gives the run without it, the same loads within a tenth of a percent and the same order. A low law makes the 45° plies' shear soften first, the order's own rules hold, and the slice carries less (678 against 683 N/mm on that repair, made-up numbers).
- `engine/tests/test_patch_repair.py`: the six numbers in the file's units on a library and a typed woven ply, the patch taking the laminate's, and the refusals.
- `tests/repair.test.ts`: the fields, the stated rows, the words.
- No answer of a repair without the numbers moved: its model keeps five damages an element, and every earlier test passes unchanged.
- No evidence yet on a whole repair against a test, or against Abaqus's ply fabric material.

## Consequences

A fabric ply's shear can now be stated as it is measured, and the run that carries a repair until it cannot hold the load follows it. Its numbers are the engineer's to state from a ±45° test; the engine offers none. The run's holds may take more turns where many elements yield. What the law leaves out: the ply's shear unloads only along its elastic line, with no rate effect and no shear failure by a largest plastic strain (Abaqus's optional ε̄pl,max); the fibres' own non-linearity in compression; and the shear of a tape. The chat cannot state the six numbers yet: the page and the repair file can.

## How we will know it was wrong

A ±45° coupon run with its measured six numbers does not follow its own test curve; or a laminate of fabric plies tested to failure breaks at a load the run, with the ply's measured law, places outside the tests' scatter while the linear run was inside it; or Abaqus's ply fabric material, given the same numbers on one element, gives another curve, which would say the plasticity acts on the other stress or counts the other strain.

## Amendment 1, 2026-12-08 (the law's two halves may be stated apart)

**Context.** A fabric's ±45° test is not always reduced to both halves of the law: a source may give the yield stress and its hardening and only the stress where shear damage begins, or only the damage. The record asked for all six numbers or none, so such a ply could not be stated at all, and the run would have to be given numbers nobody measured.

**Options.** (a) Keep all six or none: a ply measured for one half must have the other half made up, which the record forbids (nothing is derived). (b) Default the missing half, for example a damage rate of zero: a number stated for the engineer without their word, refused by ADR-0003. (c) Two groups, each stated whole or left out, at least one stated: the yield (`shear_yield`, `shear_hardening`, `shear_hardening_power`) and the damage (`shear_damage_onset`, `shear_damage_rate`, `shear_damage_most`). Chosen: (c).

**Decision.** A ply states its yield, its damage, or both, each group all or none; a group short of a number is refused by name. A ply with only the yield hardens and never softens; one with only the damage softens and never takes a plastic strain. `PlyShear` holds `None` for a group left out and says which it has (`yields`, `softens`); `PlyDamage` keeps `yields` and `softens` per element (`bends` is either) and yields only where the yield is stated, softens only where the damage is. The page's hint says the first three, the last three or all six. Proposed; the founder has not seen it.

**Evidence.** `fea/tests/test_ply_damage.py::test_a_ply_with_half_its_shear_law_follows_that_half` (each half follows its law worked by hand within two parts in a million, and the other half stays zero); `engine/tests/test_patch_repair.py::test_a_ply_may_state_only_how_its_shear_yields_or_only_how_it_softens` and the refusals of a short group.
