# ADR-0197: A repair's ply may be woven: its weft breaks as its warp does, at its own strength and energy, and its crack between the two only slides

- Status: Proposed
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Yes, in this order", on the card for finishing the repair plan, whose slice 6b(ii) is woven plies and a resin-filled pocket) | Drafted by: Claude Code
- Related: [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `engine/src/anisotropy_engine/repair/description.py`, `engine/src/anisotropy_engine/repair/repair_file.py`, `engine/src/anisotropy_engine/library.py`, `fea/src/anisotropy_fea/ply_damage.py`, `fea/src/anisotropy_fea/repair_plies.py`, `lib/repair.ts`
- Area: engine, fea, website

## Context

Many repairs, and the laminates they repair, are woven fabrics: a ply whose fibres run both ways, its warp and its weft. Since ADR-0141 a repair's plies damage as unidirectional tapes. A tape breaks across its fibres along 1, and cracks along them when pulled across or slid. A woven ply read that way is wrong where it matters. Pulled across its warp, its weft carries it to the weft's strength, of the order of the warp's. A tape cracks along its fibres there at a matrix strength, and softens over a matrix crack's small energy. Our material library already holds ten woven records, and says so in each record's architecture. The repair's description had no word for a woven ply. Its constants through the thickness were asked as a tape's, from `nu23` alone, which does not hold for a fabric.

## Options considered

1. Read a woven ply as a tape whose F2t is the weft's strength. Rejected: the crack across would soften over the matrix crack's energy, its band and its law would be a matrix crack's, and the page would name it a crack along the fibres.
2. Read a woven ply as two tapes, a 0 and a 90, of half the thickness each. Rejected: it doubles the elements through every ply. It puts a matrix crack in each half that a fabric does not have. And it cannot be told from the laminate the engineer wrote.
3. A woven ply as its own kind. Its weft breaks as its warp does, pulled or pressed, at the weft's own strength and fracture energy. Its crack between warp and weft only slides. Chosen.

## Decision

- **The material.** A ply material says how its fibres run: `weave = "woven"`, or `"tape"` unless said.
  - A library material's weave is its record's architecture ("Woven ..."), and a table that says otherwise is refused.
  - A woven ply's F2t and F2c are its weft's strengths.
  - A woven ply states all five constants through the thickness. Its E3 and its shear moduli across do not follow from its plane's, so `nu23` alone is refused for it.
  - To be followed as it damages, a woven ply's fracture energies are five: `fibre_tension_energy` and `fibre_compression_energy` (its warp's), `weft_tension_energy` and `weft_compression_energy`, and `matrix_shear_energy` (the crack between the two). A woven ply given a tape's `matrix_tension_energy` is refused, and so is a tape given a weft.
- **The damage.** Every element carries five damages: the warp's (the fibre's) in tension and compression, the matrix crack's, and the weft's in tension and compression. A tape's weft stays whole.
  - A woven ply's weft breaks when E2 e22 reaches F2t, or -E2 e22 reaches F2c. It softens over its own energy in the band of a crack whose normal is 2, the matrix crack's band. It lowers the stiffness along 2 and in the shears 12 and 23.
  - Its crack between warp and weft is the matrix crack's law with no opening. It begins when G12 g12 reaches F6, spends the shear energy, and lowers the shear 12 alone.
  - The element's bound (`longest_element`) takes the weft's two cracks in place of the matrix crack that opens.
- **The run.** The plies run names a woven ply's cracks as its own: `weft_tension`, `weft_compression`, and `shear` for the crack that slides; a tape's crack along its fibres stays `matrix`. The first softening is read from each of the five, and the order of ADR-0141 amendment 2 follows the weft's breaks and the crack in shear too.
- **The page.**
  - A typed ply offers its weave.
  - A woven ply, typed or from the library, offers its five constants through the thickness and its five fracture energies.
  - Turning a typed ply woven drops the energies that belong to the other weave.
  - The report's material rows say "Woven fabric".
  - The plies' lines word a weft break and a crack in shear.

## As built (2026-12-08)

- Engine:
  - `WEAVES`, `RepairMaterial.weave` and `.woven`;
  - `PlyEnergies.weft_tension` and `.weft_compression`, with `matrix_tension` now None for a woven ply;
  - `LibraryMaterial.architecture` and `.woven`;
  - in `repair_file`: `WOVEN_ENERGIES`, `EVERY_ENERGY`, `_weave`, and the woven forms of `_through`, `_energies`, `solve_needs` and `ply_needs`;
  - `changes.MATERIAL_KEYS` and the energies' unit kinds take the weave and the woven energies.
- FEA:
  - `PlyDamage.woven`, `weft_*`, `five`, `nearness_each`, `weft_follows`, and the woven terms of `damage` and `_own_stiffness`;
  - `repair_plies.CRACKS`, `CRACK_WORDS`, `ONSET_WORDS`, `EVENTS`, `PliesState.weft_tension`, `.weft_compression` and `.crack`;
  - `fea/docs/theory.md` 13.1.
- Page:
  - `WEAVES`, `WOVEN_ENERGY_FIELDS`, `THROUGH_FIELDS`, `isWoven`, `withWeave`, and the material step's weave, through-thickness and energy fields;
  - the woven crack words;
  - `scripts/repair-choices.py` gives each library material's `woven`.

## Why (evidence)

- `fea/tests/test_ply_woven.py`:
  - Pulled or pressed across its warp, a woven ply peaks at its weft's strength (580 and 480 MPa here) to 1e-4. The stress times the band's width integrates to the weft's energy to 1e-3.
  - In shear alone its crack peaks at F6 and spends the shear energy. Pulled across to nine tenths of the weft's strength, its crack stays whole, where a tape's would have cracked.
  - A 90° woven bar holds its weakest column's weft strength within the search's half percent, and what gives is the weft and never a matrix crack.
  - A repair of woven plies is carried until it cannot hold the load. No matrix crack is ever named, its ±45 plies crack in shear, and the report and the order say so.
- `engine/tests/test_patch_repair.py`: a woven ply is read with its weft and its five energies, and a library fabric is woven by its record. A woven ply stated as a tape would be is refused, and so is a tape with a weft, and a library record said to be what it is not.
- `tests/repair.test.ts`: the page's weave, energies and words.
- No answer of a tape moved. The stored runs of the examples, all tapes, are unchanged, and the plies' and the bond's tests pass as before.

## Consequences

A woven laminate, or a woven patch on a tape laminate, can be carried until it cannot hold the load. Its weft carries what a fabric carries, and the page names what gives in a fabric's words. A fabric's shear does not yet stiffen less as it strains: it is linear up to F6 and then softens over the shear energy. A ±45 fabric pulled along the load that yields in shear before its fibres break is still read as linear until its crack, which reads such a laminate stronger than it is. Shear non-linearity of fabric plies is slice 6b(iv), its own decision. The chat cannot yet state a weave: the page and the repair file can.

## How we will know it was wrong

A woven coupon whose fibres decide its load (a 0/90 fabric pulled along a fibre direction), with its constants and energies measured, is read outside its test's scatter while a tape of the same constants is read within it. Or a fabric's test shows a crack along the warp that opens, which this law holds shut.
