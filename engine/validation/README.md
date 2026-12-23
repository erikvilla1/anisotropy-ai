# Validation cases

Each file in `cases/` is one solved problem: the inputs, and the answers from a source independent of this code (a textbook, an answer key, and later our own lab measurements). `tests/test_validation_cases.py` runs every case on each `uv run pytest`. A case fails when the engine and the source disagree by more than the case's tolerance.

Together these cases are the evidence that the engine gives the right numbers, and they show which kinds of problems it can already solve. Each case also has a generated document with every step, intermediate number and the source's answers: `uv run --project fea python docs/problems/build.py --all` from the repository root (`docs/problems/README.md`, ADR-0033).

## Add a case

1. Copy `cases/_template.toml` (one material) or `cases/_template-several-materials.toml` to a new file named after the problem, for example `daniel-ishai-problem-7-11.toml`. Files starting with `_` are ignored. Cases from the course's answer keys do not go here: they stay in `.local/homework/<set>/ours/` (ADR-0042). A constructed case states its closed form in `source` and adds the same closed form to `closed_forms.py`, which imports nothing from the engine; `tests/test_constructed_references.py` checks every expected number against it.
2. Fill in `title`, `source` and `units`, then the material(s), plies and one `[applied]` entry.
3. Under `[expected]`, give only the values the source states, in the case's units. Set `tolerance` to suit how the source rounds: 0.001 (0.1%) for four significant figures, 0.005 for three.
4. Check it with the calculator, which ends with an "Answer key vs engine" table: `uv run python examples/laminate_calculator.py validation/cases/<file>.toml`.
5. Run `uv run pytest tests/test_validation_cases.py -v`.

## Course Excel input files

The calculator also reads the course's Excel input template directly: `uv run python examples/laminate_calculator.py path/to/HW_Input.xlsx`. It finds the units cell, the material table ("Matl ID", including alpha and strengths), the load row ("Nx" ... "Mxy", "DT", or "sigx" for an applied stress) and the ply table ("Ply No.", ply 1 at the bottom). The template enters compressive strengths as negative numbers; the reader stores them as positive magnitudes. Placeholder text such as "TBD", repeated ply numbers and missing thicknesses stop the calculator with a message instead of being guessed. Excel files have no `[expected]` answers; to compare with a key, write the case as TOML.

## One material or several

- **From fiber and matrix (micromechanics, ADR-0034):** instead of E1, E2, G12 and nu12, a `[material]` or `[materials.<name>]` table may give `fiber = {E1, E2, G12, nu12}` (transversely isotropic; an isotropic fiber has E1 = E2 and G12 = E / (2 (1 + nu))), `matrix = {E, nu}`, `Vf` (a fraction), `E2_model` (`series`, `series_constrained`, `halpin_tsai`, `combination_square`) and `G12_model` (`series`, `halpin_tsai`, `combination_square`), with `xi_E2` and `xi_G12` required for `halpin_tsai` and refused otherwise. E1 and nu12 always use the rule of mixtures. Strengths and expansion coefficients may be added as measured values. See `constructed-micromechanics-eglass-epoxy-halpin-tsai.toml`.

- **One material:** `[material]` with the elastic constants, and `[laminate]` with `layup` (angles, bottom first) and one `ply_thickness`.
- **Several materials or thicknesses:** a `[materials.<name>]` table for each material, and `[laminate]` with `plies`, a list of `{angle = ..., material = "<name>", thickness = ...}`, bottom ply first. See `constructed-two-material-laminate-cooling.toml`.

## Inputs and results

| `[applied]` key | Values |
| --- | --- |
| `loads` | Nx, Ny, Nxy, Mx, My, Mxy |
| `stress` | sigma_x, sigma_y, tau_xy averaged through the thickness |
| `strains` | eps_x, eps_y, gamma_xy, kappa_x, kappa_y, kappa_xy |
| `local_stress` | sigma_1, sigma_2, tau_12 (one angle and one material) |
| `local_strain` | eps_1, eps_2, gamma_12 (one angle and one material) |
| `forces_curvature` | Nx, Ny, Nxy, kappa_x, kappa_y, kappa_xy; calculate the required moments |
| `[applied.mixed]` | A table naming one known quantity per pair: `Nx` or `sigma_x` or `eps_x`; `Ny` or `sigma_y` or `eps_y`; `Nxy` or `tau_xy` or `gamma_xy`; `Mx` or `kappa_x`; `My` or `kappa_y`; `Mxy` or `kappa_xy`. The other quantity of each pair is solved |
| `delta_T` | Optional, next to one of the entries above: a uniform temperature change. Needs `alpha1` and `alpha2` in every material used |

| `[expected]` key | Meaning |
| --- | --- |
| `Q11`, `Q12`, `Q22`, `Q66`; `S11` ... `S66` | Ply stiffness and compliance in fiber axes (one material) |
| `Qbar11` ... `Qbar66`; `Sbar11` ... `Sbar66` | Ply stiffness and compliance in laminate axes (one material and one angle) |
| `A11` ... `A66`, `B..`, `D..` | Laminate stiffness entries (indices 1, 2, 6) |
| `a11` ... `a66`, `b..`, `d..` | Blocks of the inverted ABD matrix; the course reader calls them alpha, beta, delta. `b` is not symmetric: `b21` is row 2, column 1 |
| `strain_global`, `curvature` | Mid-plane strains and curvatures |
| `Nx` ... `Mxy`, `sigma_x`, `sigma_y`, `tau_xy`, `eps_x` ... `kappa_xy` | The same quantities one at a time, as answer keys state them: mechanical resultants, average stress N/h, mid-plane strains and curvatures |
| `moments` | Applied Mx, My, Mxy resultants, in the case's moment-per-width units |
| `strain_local`, `stress_global`, `stress_local` | Ply state, for one angle and material without bending |
| `ply_strain_global`, `ply_strain_local`, `ply_stress_global`, `ply_stress_local` | One [3-value] row per ply at mid-thickness, which is the ply's value when curvature is zero |
| the same keys ending `_bottom` or `_top` | One [3-value] row per ply on that face |
| `N_T`, `M_T` | Thermal force and moment resultants, when the case has `delta_T` |
| `Ex`, `Ey`, `Gxy`, `nu_xy`, `nu_yx` | Laminate engineering constants |
| `E1`, `E2`, `G12`, `nu12`, `nu21` | Lamina constants from fiber and matrix (one material stated by constituents) |
| `fpf_ratio_max_stress`, `fpf_ratio_max_strain`, `fpf_ratio_tsai_hill`, `fpf_ratio_tsai_wu` | First-ply-failure strength ratio R on the variable loads (maximum strain needs strain limits; Tsai-Wu needs `f12_star`) |
| `fpf_forces_...`, `fpf_moments_...` | Loads at first-ply failure, fixed + R * variable (suffix `max_stress`, `max_strain`, `tsai_hill` or `tsai_wu`) |
| `fpf_ply_...`, `fpf_z_...` | Ply number (1 at the bottom) and z of the face where the first ply fails |
| `total_thickness` | The stack's thickness h, the sum of the ply thicknesses, in the case's length unit |
| `areal_mass` | Mass per area, the sum of density times thickness over the plies, when every ply's material is a library dataset that records a density (SI kg/m^2; US and psi lb/in^2, pound-mass); absent for a typed material |
| `buckling_factor`, `buckling_loads`, `buckling_mode`, `buckling_orthotropic_factor` | Plate buckling with `[plate]` and `[buckling]`: factor on the reference resultants, critical [Nx, Ny, Nxy], (m, n) half-waves for the closed form, and the orthotropic estimate beside a Ritz result |

Per-ply results can list every row, or only the plies an answer key reports, as a table keyed by ply number with ply 1 at the bottom:

```toml
[expected.ply_stress_local_top]
9 = [66040.0, 15970.0, -13320.0]
```

A case may add `[plate]` (`a`, `b` in the length unit, `edges = "simply-supported"`) and `[buckling]` (`loads = [Nx, Ny, Nxy]` reference resultants, compression negative, and `terms` for the Ritz series when the laminate has D16, D26 or the loads include shear) to get the plate buckling load (ADR-0022).

A `[material]` or `[materials.<name>]` table may name a library dataset instead of typing values: `library = "im7-8552"` with an optional `dataset = "..."`. The engine then takes E1, E2, G12, nu12, the strengths, the expansion coefficients and (for a one-material case) the ply thickness from the cited dataset, and the calculator prints the citation and page of every value (ADR-0020).

Shear strains are engineering shear. Layups are listed from the bottom face up. Units follow `src/anisotropy_engine/units.py`: compliances are in 1/GPa (`SI`), 1/Msi (`US`) or 1/psi (`psi`), so multiply a value in m^2/N by 1e9 for an `SI` case; `a`, `b` and `d` use the case's force and length units, for example in/lb, 1/lb and 1/(lb*in).

Case inputs reject unknown fields, partial strength sets and incomplete vectors. `loads`, `strains` and `forces_curvature` require all six components, including explicit zeros. Other applied vectors require three finite components. The calculator accepts this same format; `expected` is optional for calculation and required for an automated comparison. Tsai-Wu runs only when all strengths and an explicit `f12_star` are present. Maximum strain runs only when every material has strain limits: `eps1t`, `eps1c`, `eps2t`, `eps2c`, `gamma12` as positive fractions, or `strain_limits = "from-strengths"` to state the linear-to-failure assumption (strength divided by modulus, ADR-0021). Tsai-Hill runs whenever strengths are present.

`forces_curvature` converts the first three components as force/width and the last three as curvature; the moments are outputs, never zero-filled inputs. Its forward check must pass before results are returned. The two `constructed-*.toml` cases use independently evaluated scalar formulas with synthetic inputs. They check implementation, not experimental validity. The generic engineering constants still describe free bending (ADR-0005). Any failure ratio scales all solved force/moment resultants proportionally; it does not maintain a fixed nonzero curvature while increasing only the forces.

Mixed conditions: for example, a lamina held at `eps_y = 0.0` between rigid walls under a known stress is `sigma_x = 100.0`, `eps_y = 0.0`, `tau_xy = 0.0`, `Mx = 0.0`, `My = 0.0`, `Mxy = 0.0`, and `eps_x`, `sigma_y` and `gamma_xy` are solved. Give every pair, including explicit zeros; see `constructed-mixed-angle-lamina.toml`. Known loads are mechanical; `delta_T` adds the thermal resultants. Every solution must pass the forward check.

First-ply failure: by default every mechanical load scales with R, and a temperature change stays fixed (Daniel and Ishai Section 9.8). To hold some loads fixed, add a `[failure]` table with `fixed` and `variable`, six resultants each in the case's units; failure occurs at fixed + R * variable, and `delta_T` stays fixed. For example, Nx growing in steps of 100 N/mm while Ny = 40 N/mm stays fixed is `fixed = [0, 40e3, 0, 0, 0, 0]` and `variable = [100e3, 0, 0, 0, 0, 0]` in SI, so Nx at failure is R times 100 N/mm. See `constructed-cross-ply-cooling-first-ply-failure.toml`.

Thermal inputs: `alpha1` and `alpha2` are in 1/degC (`SI`) or 1/degF (`US`, `psi`), and `delta_T` is a change in degC or degF. Stresses then come from each ply's mechanical strain, total strain minus its free thermal strain. The comparison cannot judge an expected zero when every value in that result is rounding noise, such as `M_T` of a symmetric laminate; leave such values out.

Use `units = "SI"` for moduli in GPa, stresses in MPa and thickness in mm. For example, 140 GPa is entered as `E1 = 140`. `mm-MPa` is the millimetre-newton system of the coupon decks (MPa, mm, N/mm, N*mm/mm). `US` uses Msi/ksi/inches, and `psi` uses psi/inches. The engine still calculates in SI base units.

New result keys are added when a problem needs them.

## When a case fails

The failure message lists each value that disagrees. Check, in this order:

1. **Input typo or units.** For example, 2.13 entered where the source means 2.13e7 psi, or a shear modulus typed ten times too large in an input file.
2. **Convention.** Ply order, tensor versus engineering shear, or angle direction.
3. **Source error.** Answer keys and textbooks contain mistakes; confirm with a second method.
4. **Engine bug.** Fix the code; the case then guards against the bug permanently.
5. **Missing feature.** For example, a temperature change. The problem becomes the next feature to build.

## Sources and copyright

Store only the numbers and a short source reference. Course problem statements, solution files, Excel input files and textbook pages stay out of the repository; keep them in `.local/` or another ignored folder.

## Wing cases

`wing_cases/` holds wing files (the format `examples/example-wing.toml` shows) with `stations` and an `[expected]` table: `[expected.design]` for the section's numbers and `[expected.cases.<number>]` for a load case's, in the report's units, with one relative `tolerance`. `tests/test_wing_validation.py` runs each on every `uv run pytest`. They sit beside `cases/` because the laminate runner and the problem documents read `cases/` as laminates (ADR-0115). A wing case is constructed: its closed form goes in `closed_forms.py` under `WING_CASES`, written without the engine, and the test checks every expected number against it. A wing built to a course's or a team's requirements stays in `.local/` (ADR-0042).

`repair_cases/` holds stepped lap bonds (ADR-0130; the keys are at the top of `src/anisotropy_engine/repair/lap_file.py`) with an `[expected]` table in the case's units and one relative `tolerance`: `boundary_forces`, `shear_at_ends`, `peak_shear`, `adherend_stresses`, `lambda_length`, `shared_forces`, `elastic_limit_load`, `double_lap_strength` when the case has a `[double_lap]` table, and `failure_load`, `yielded_lengths` and `still_elastic` when it has a `[yielding]` table, which says that the lap is also worked to the load its adhesive fails at. A case is stated in a consistent system, mm-MPa or psi, so its closed form converts nothing. `tests/test_step_lap.py` checks every expected number against `closed_forms.py` (`LAP_CASES`) and runs the engine on the case. A course example or a joint of the team's goes in `.local/repair/cases/` in the same format, where the same test runs it (ADR-0042).

`patch_repair_cases/` holds stepped patch repairs stated by their plies (ADR-0131; the keys are at the top of `src/anisotropy_engine/repair/repair_file.py`) with an `[expected]` table in the case's units and one relative `tolerance`: `cut_radii`, `areas` and `volumes` (laminate, adhesive, patch, cover), `bond_on_laminate` (the bondline lying flat on the laminate, and the cavity's depth), `step_stiffnesses` (the patch's and the laminate's E t in every step of the lap), `boundary_forces`, `shear_at_ends`, `peak_shear` and `elastic_limit_load`. A case is stated in mm, MPa and N/mm with typed materials in plies at 0 and 90 degrees, so its closed form (`closed_forms.py`, `PATCH_REPAIR_CASES`) writes every stiffness by hand. A case with `kind = "external"` is a stepped patch bonded on top over a hole (ADR-0131 amendment 1, closed form `external_patch_repair`): its `cut_radii` are the radii the patch's steps reach, and its `bond_on_laminate` the one bondline on the top face and zero. `tests/test_patch_repair.py` checks every expected number against the closed form and runs the engine on the case. A repair of the team's or a course's goes in `.local/repair/patch-cases/` in the same format (ADR-0042).

`repair_solid_cases/` holds a ply as a solid for the finite element solve of a repair's slice (ADR-0132): one material with nine constants, a ply angle, a laminate and a load, with an `[expected]` table of the turned ply's stiffness (13 terms), its reduced stiffness when free through its thickness (6 terms), the laminate's far-field strains and each ply's far-field stress, and one relative `tolerance`. Its closed form is `turned_solid_ply` in `closed_forms.py` (`SOLID_CASES`), written term by term with no matrix inverse. `tests/test_repair_solid.py` checks every expected number against the closed form and runs the engine on the case.
