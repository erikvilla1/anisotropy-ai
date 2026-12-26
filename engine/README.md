# Anisotropy engine

Python laminate analysis. It has no web or database code, so it can be tested on its own and called from the API, scripts or notebooks.

## Run the tests

Requires [uv](https://docs.astral.sh/uv/).

```sh
cd engine
uv sync
uv run pytest
```

## Conventions

- SI base units everywhere: Pa, m, N, N/m. Conversion to MPa, GPa, ksi or Msi happens only for display.
- Axis 1 is the fiber direction and axis 2 is transverse in-plane.
- Shear strain is engineering shear: gamma12 = 2 * epsilon12.
- Ply angle theta is in degrees, positive counterclockwise from laminate axis x to fiber axis 1.
- Plies are listed from the bottom face up. z is measured from the mid-plane, positive upward, so the first ply starts at z = -h/2.
- Compressive strengths are entered as positive magnitudes.
- Strength ratio R is the factor on all applied loads at which a criterion predicts failure (Daniel & Ishai's safety factor S_f). Margin of safety is MS = R / FS - 1 for a required factor of safety FS.
- First-ply failure is the onset of damage in one ply, not the ultimate strength of the laminate. Residual thermal stress and any loads held fixed stay constant while the remaining loads scale (Daniel & Ishai Section 9.8).
- Invalid input raises an error. The engine never substitutes a default value; the Tsai-Wu interaction term `f12_star` must be given explicitly.
- Unknown material, strength, ply and load fields are rejected. Stress, strain and curvature vectors need three finite components. Safety factors must be finite and at least one; an unstressed ply can still have an infinite strength ratio.

## Modules

The equations behind each module, and the function that computes each one, are in [docs/theory.md](docs/theory.md).

| Module | Contents |
| --- | --- |
| `lamina.py` | Ply elastic constants, optional `Strengths` and `ThermalExpansion` (`Lamina`), and the plane-stress stiffness `Q` and compliance `S` |
| `rotation.py` | Stress and strain transformations, and the rotated ply stiffness `Q_bar` and compliance `S_bar` |
| `laminate.py` | Ply stack (`Ply`), ply interface heights and the laminate `A`, `B`, `D` matrices |
| `response.py` | Applied `Loads`, the inverted ABD blocks a, b, d, the full ABD response, required moments for prescribed curvature with a forward check, and ply surface stress/strain |
| `failure.py` | Maximum-stress and Tsai-Wu strength ratios, margin of safety, and first-ply failure of a laminate, also with fixed loads and residual thermal stress |
| `mixed.py` | Mixed conditions: one known load or deformation per pair, the rest solved and verified |
| `thermal.py` | Rotated expansion coefficients, thermal force and moment resultants, the response to loads plus a temperature change, and residual ply stresses |
| `engineering.py` | Effective laminate constants Ex, Ey, Gxy, Poisson ratios and shear coupling, the moduli a D3039 test measures |
| `units.py` | SI, US (Msi, ksi) and psi unit systems for entering and reporting values |
| `buckling.py` | Buckling of a simply supported symmetric laminated plate: Navier closed form for specially orthotropic laminates, Ritz double sine series otherwise (ADR-0022) |
| `library.py` | Loads a cited dataset of the website's material library (`data/material-library.json`) as a `Lamina` in SI with the page of every value used (ADR-0020) |
| `cases.py` | Reads cases (one material, or several named materials per ply), solves them with `solve_case`, and compares expected values with engine results |
| `course_excel.py` | Reads the course Excel input template into a case |
| `sandwich.py` | Stiffness of a panel of two laminated faces on a core that carries no in-plane load, and its stiffness in shear across the panel |
| `wing/` | A straight two-spar composite wing worked as a beam (ADR-0115): `description.py` (the wing and its flight envelope), `airfoil.py`, `atmosphere.py`, `loads.py` (seventeen flight cases, Schrenk's lift, shear, moment, torque), `section.py` (the box between the spars), `analysis.py` (every case at every station, ply checks, buckling, margins), `aeroelastic.py` (divergence and aileron reversal, ADR-0115 amendment 1), `flutter.py` (a typical-section flutter estimate by the k method, ADR-0117) and `wing_file.py` (a wing as a file, in SI or US units) |
| `repair/` | A stepped lap bond between a patch and the laminate it covers, worked as a shear-lag model (ADR-0130): `step_lap.py` (the patch's force at every step boundary, the adhesive's shear stress, the load at its elastic limit, the strength of a long lap with a yielding adhesive) and `lap_file.py` (a lap as a file, in any of the unit systems). A stepped patch repair stated by its plies (ADR-0131), flush in a stepped cut or, since amendment 1, bonded on top over a hole: `description.py` (the repair from a few numbers), `section.py` (the slice through it as rectangles, its areas, volumes and bondline), `patch_lap.py` (the stepped lap the repair makes, each stack's stiffness its share of the bonded section's), `solid.py` (each ply as an orthotropic solid turned to its angle, the adhesive as an isotropic one and the laminate's far field, for the finite element solve of the slice, ADR-0132) and `repair_file.py` (a repair as a file) |

For a one-page guide to writing a case and reading the printout, see [docs/engine-cheat-sheet.md](../docs/engine-cheat-sheet.md).

## Validation and examples

- `validation/cases/` holds solved problems from textbooks and answer keys; `tests/test_validation_cases.py` checks the engine against all of them. See [validation/README.md](validation/README.md).
- `examples/laminate_calculator.py` prints every intermediate result from a TOML case, for checking hand or homework answers. Without an argument it runs the unchanged Problem 7.11 reference case.
- `examples/coupon_check.py` summarizes stiffness, ply stresses and first-ply failure for a tension coupon.

Run either example with `uv run python examples/<name>.py`.

The calculator also reads the course Excel input template, including several materials and ply thicknesses: `uv run python examples/laminate_calculator.py path/to/course-input.xlsx`. When a TOML case has `[expected]` answers, the calculator ends with an "Answer key vs engine" table.

For another problem: `uv run python examples/laminate_calculator.py validation/cases/as4-zero-degree-axial-check.toml`. Put personal cases, homework cases and the course's original files in the repository's ignored `.local/` directory (ADR-0042). See [the case format](validation/README.md).

Input scales are explicit: `SI` means GPa, MPa and mm; `US` means Msi, ksi and inches; `psi` means psi and inches. For 140 GPa, enter `E1 = 140` with `units = "SI"`, not `140e9`. Conversion to Pa happens inside the calculator. Moduli outside the example's existing 0.5-1000 GPa plausibility screen now stop the calculator; `--allow-unusual-moduli` explicitly overrides that screen after review. This screen is not a physical validity criterion or an engine restriction.

For a temperature change, give `alpha1` and `alpha2` in `[material]` and `delta_T` in `[applied]`, for example `uv run python examples/laminate_calculator.py validation/cases/constructed-cross-ply-cooling-first-ply-failure.toml`. The calculator then prints the thermal resultants and free thermal strains, and ply stresses include the residual thermal stress. Without `delta_T` it states that no temperature change was given.

Failure checks always include maximum stress when all five strengths are supplied. A temperature change stays fixed while the mechanical loads scale; a `[failure]` table holds chosen loads fixed as well. Tsai-Wu also requires `f12_star` in the case file; it is skipped when the assumption is absent.

For required moments under a curvature constraint, run `uv run python examples/laminate_calculator.py validation/cases/constructed-flat-cross-ply.toml`. The new `forces_curvature` case mode accepts known force resultants and prescribed curvature; zero curvature requests flatness. See the [chunk 3 walkthrough](../docs/walkthroughs/chunk-3-constrained-analysis.md) for the matching API operation and numerical verification policy.

## A bonded repair's stepped lap

`anisotropy_engine.repair` works the bond between a patch and the laminate it covers along one line (ADR-0130): `uv run python examples/step_lap_calculator.py validation/repair_cases/constructed-flush-three-step-repair.toml` prints the patch's force at every step boundary, the adhesive's shear stress at the ends of every step, each adherend's largest stress and the load at which the largest shear stress reaches the adhesive's strength. A file states its units, the adhesive, the steps from the patch's tip to the end of the laminate, and the load per unit width; the keys are at the top of `src/anisotropy_engine/repair/lap_file.py`. The equations are in `docs/theory.md` Section 16, with what the calculation leaves out: peel, bending and a yielding adhesive in a stepped lap among them. Laps checked against a closed form are in `validation/repair_cases/`; a course example or a joint of your own belongs in the repository's ignored `.local/repair/cases/`, where the same test runs it.

## A stepped patch repair

`anisotropy_engine.repair` also takes a repair stated by its plies (ADR-0131): `uv run python examples/patch_repair_calculator.py examples/example-patch-repair.toml` prints the repair's sizes, the area and volume of the laminate, the adhesive, the patch and the cover plies, the bondline's lengths, the steps of the lap the repair makes with each one's thicknesses and moduli, and the lap's answer under the file's load. A file states its units, the laminate's ply material (from the library or typed in full) and layup, the damage's diameter, the steps, the patch and cover plies if any, the adhesive and the panel; the keys are at the top of `src/anisotropy_engine/repair/repair_file.py`. The repair is round and cut from the top face in equal steps; a scarf, unequal steps, patch plies of another thickness and a backing plate are refused. A file with `kind = "external"` states a stepped patch bonded on top over a hole instead, round or a strip across the panel, with `[patch]` giving its `layup`, `overlap` and `shape` (`validation/patch_repair_cases/constructed-external-strip-patch-of-another-material.toml` is one). The equations are in `docs/theory.md` Section 17. The mesh of the slice and the STEP file come from `anisotropy_fea.repair_shape`, and the slice is solved in CalculiX by `anisotropy_fea.repair_model` (ADR-0132; see `fea/README.md`). For that solve a file also states each material's constants through the thickness (`nu23` alone for a unidirectional ply, or `E3`, `G13`, `G23`, `nu13` and `nu23`), the adhesive's `poisson` and, if the peel stress is to be judged, its `peel_strength`; the example states the first two. Section 18 of `docs/theory.md` has the equations. Repairs checked against a closed form are in `validation/patch_repair_cases/`; a repair of your own with its answers goes in `.local/repair/patch-cases/` at the repository root, where the same test runs it.

## A wing

`anisotropy_engine.wing` works one side of a straight two-spar composite wing as a beam (ADR-0115): `uv run python examples/wing_calculator.py examples/example-wing.toml` prints the design summary and the margins of seventeen flight cases at each altitude. A wing file states its units, "SI" or "US", and its speed unit; the table of what each quantity is entered in is at the top of `src/anisotropy_engine/wing/wing_file.py`. A speed, the gust entry, the aileron or the proof factor may be left out: the cases that need it are listed as not run, with what each needs. It also gives the wing's divergence and aileron reversal speeds when the file states the section's lift slope. The equations are in `docs/theory.md` Sections 12 and 13, with what the calculation leaves out. The same file gives the wing's shape and STEP file in the fea package (ADR-0116): `uv run --project ../fea --extra mesh python -m anisotropy_fea.wing_shape examples/example-wing.toml wing.step`. Its finite element check in CalculiX, with the vibration modes and a flutter estimate, is `python -m anisotropy_fea.wing_model` in the same package (ADR-0117). A layup's core may name a library core (`core = "divinycell-h45"`), whose density the hand calculation reads and whose stiffness the finite element model reads. Wings checked against a closed form are in `validation/wing_cases/`; a wing of your own, or one built to someone else's requirements, belongs in the repository's ignored `.local/` directory.
