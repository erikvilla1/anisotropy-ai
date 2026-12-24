# ADR-0130: A bonded repair's hand calculation is the stepped lap as a shear-lag model in the engine: the patch's force at every step boundary, the adhesive's elastic limit, and the long-overlap strength of a yielding adhesive

- Status: Proposed; a lap may also end at a plane of symmetry since amendment 1, a lap of any length and any steps is worked past its adhesive's elastic limit to the load it fails at since amendment 2, a lap is also worked under an in-plane shear load, alone or with the load along it, since amendment 3, its adherends may shear through their thickness since amendment 4, a temperature change strains it alone or with a load since amendment 5, the load that breaks an adherend is worked beside its adhesive's since amendment 6, a doubler with both its tips free since amendment 8, and a repair stated by its plies gives each step's moduli by [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md)
- Date: 2026-11-20
- Decided by: Founder, 2026-11-20 ("ideally the next project is step patch", on what comes after the wing; then "Downloads, then repair hand calc", his choice on the card "Start building now, and with which piece first?", whose plan names the repair's hand calculation as the step-lap shear-lag model, Volkersen per step and Hart-Smith after it). The form of the model in code, its boundary conditions, what a file states, the cases and what is left for later are the drafter's | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0002](ADR-0002-si-units-inside-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0007](ADR-0007-validation-cases-store-numbers-only.md), [ADR-0042](ADR-0042-course-keys-and-team-models-stay-off-the-repository.md), [ADR-0115](ADR-0115-a-wing-is-one-description-worked-first-as-a-beam-by-the-engine-over-every-flight-case-at-once-and-the-finite-element-model-of-the-same-description-is-its-check.md), `engine/src/anisotropy_engine/repair/`, `engine/docs/theory.md` Section 16, `engine/validation/repair_cases/`, `engine/validation/closed_forms.py`, `engine/tests/test_step_lap.py`
- Area: engine

## Context

- The founder's two first real projects are a step patch repair and a wing (2026-11-18), and the repair is the next structure (2026-11-20). The first users are students at his school, who have Abaqus, Ansys and SolidWorks; his course material works the stepped lap by hand.
- The wing was built hand calculation first, with the finite element model as its check (ADR-0115). The repair's plan follows the same order: this record is its first slice; a repair from a few numbers, a finite element section, the page, the chat and the bond's progressive failure come after it.
- Every number of the product comes from the engine (ADR-0001), in SI inside (ADR-0002), and invalid input is refused (ADR-0003).
- The founder's course material and his own term project are private (ADR-0042). The method itself is public: Volkersen (1938), and Hart-Smith's NASA contractor reports CR-112235 (double laps) and CR-112237 (scarf and stepped laps), 1973.

## Options considered

1. **The stepped lap as a shear-lag model, solved exactly step by step (chosen).** It is what the course teaches and what a reviewer can follow: one equation per step, one linear system for the forces at the step boundaries. It leaves out peel and bending.
2. **An average shear stress, the load over the bonded area.** One line, and wrong where it matters: the shear stress peaks at the ends of the steps at several times the average, so it overstates the strength. Rejected.
3. **Goland and Reissner's single lap, with peel and the bending of the eccentric load path.** It answers a different joint. A flush repair on a supported panel bends little, and its steps are the point. Later, with the finite element section.
4. **The yielding adhesive in the stepped lap now, solved numerically (what Hart-Smith's own program does).** The right strength for a ductile adhesive, and no longer a hand calculation. It belongs with the bond's progressive failure, where the same law is needed. Rejected for this slice; the closed form of a long overlap is kept as the first statement of what yielding adds.
5. **Go straight to a finite element model with a cohesive bond.** It would have nothing to be checked against. Rejected: the hand calculation comes first, as for the wing.

## Decision

**The model.** `anisotropy_engine.repair` works a lap of any number of steps between an outer adherend (the patch) and an inner one (the parent laminate). The steps are listed from the patch's tip, where the patch carries nothing, to the end of the laminate at the cut or the hole, where the patch carries the whole load. In a step each adherend has one thickness and one modulus along the load. The adherends only stretch and the adhesive only shears. The equations are in `engine/docs/theory.md` Section 16.

**What it gives.** The patch's force at every step boundary (a tridiagonal system that makes the adhesive's shear stress continuous from step to step); the force and the shear stress anywhere in a step; the largest shear stress with its step and end; the largest stress of each adherend in each step; and the load at which the largest shear stress reaches the adhesive's shear strength, called the load at the elastic limit and never the failure load.

**A yielding adhesive.** `long_overlap_strength` is the closed-form strength of one bondline between two uniform adherends with an elastic-perfectly plastic adhesive, however long the overlap, and `double_lap_strength` the double lap's. It is not applied to a stepped lap.

**A file.** A lap is stated as a table in one of the engine's unit systems: the adhesive (shear modulus, thickness, and for a strength its shear strength and plastic strain), the steps (length, each adherend's thickness and modulus) and the load per unit width. A missing value, an unknown key or an unknown unit system is refused. `examples/step_lap_calculator.py` prints a file's answer.

**The cases.** The public cases are constructed from round values of our own, each with a closed form worked without the engine by another route. Course examples and the founder's own project stay outside the repository, in the same format under `.local/repair/cases/`, and the same test runs them where they are present.

**Not in this record.** Peel and bending; a yielding adhesive in a stepped lap and the bond's progressive failure; residual stress from cure and thermal mismatch; failure of an adherend between its plies; the modulus of a patch or a laminate worked from its layup; the repair as a kind of model in the workspace, its page and its chat.

## Why (evidence)

- The founder's words and card choice are quoted above.
- `cd engine && uv run pytest tests/test_step_lap.py -q`: 15 passed (2026-11-20), 16 with the private case present.
- Two public cases, `engine/validation/repair_cases/`: a flush repair of three steps and a lap of one step with a long double lap. Every expected number equals `closed_forms.py` within 10⁻⁹: there each step's general solution has two constants, found from one linear system of twice as many unknowns as steps, and the yielding double lap is worked zone by zone. The engine reproduces them within 10⁻⁹ in mm, MPa and N/mm and in in, psi and lb/in.
- Properties held whatever the numbers: one step is Volkersen's formula for unlike adherends; the shear stress integrates to the load and is the slope of the patch's force; a uniform step cut in five gives the same answer; matching adherends give the same stresses from both ends; the answer is linear in the load; a step two metres long neither overflows nor loads its middle, and its elastic limit equals the long overlap's closed form with no plastic strain.
- The yielding bond's equation marched inward by Runge-Kutta from the governing end holds at 0.999 of `long_overlap_strength` and fails at 1.001; a balanced double lap gives Hart-Smith's 4√(η τp (γe/2 + γp) E t).
- The course's worked examples and the founder's term project are reproduced by a private check (`.local/repair/cases/`, and the script kept with the project's files); their numbers are not quoted here (ADR-0042).
- Sources: O. Volkersen, Luftfahrtforschung 15 (1938); L. J. Hart-Smith, "Adhesive-bonded double-lap joints", NASA CR-112235 (1973), and "Adhesive-bonded scarf and stepped-lap joints", NASA CR-112237 (1973), both on the NASA Technical Reports Server.
- No evidence yet: no comparison with a test or with a finite element model of a repair. The published benchmark planned for the later slices is Damghani et al., Int. J. Adhesion and Adhesives 136 (2025) 103886 (open access).

## As built (2026-11-20)

- `engine/src/anisotropy_engine/repair/step_lap.py`: `Adhesive`, `Step`, `StepLap`, `step_constants`, `boundary_forces`, `step_lap`, `elastic_limit_load`, `long_overlap_strength`, `double_lap_strength`; `repair/lap_file.py`: `lap_from_dict`, `lap_report`.
- `engine/docs/theory.md` Section 16 with its code markers; `repair.step_lap` among the modules the manual prints.
- `engine/validation/repair_cases/` (two cases), `stepped_lap` and `ductile_double_lap` in `engine/validation/closed_forms.py`, `engine/tests/test_step_lap.py`, `engine/examples/step_lap_calculator.py`.

## Consequences

- A student's hand calculation of a stepped lap can be checked in one command, in SI or in inches and psi.
- The later slices have their reference: the finite element section of the bond must give these forces and shear stresses where its assumptions are the model's.
- The load at the elastic limit is far below a ductile adhesive's real strength in a stepped lap, and nothing here says how far; until the yielding lap is built, a reader must not take it for the repair's strength.
- A patch or a laminate enters as one modulus per step. Someone has to work that modulus from the layup until the repair is stated by its plies.

## How we will know it was wrong

- A finite element model of the same lap, with adherends that only stretch and an adhesive that only shears, differs from these boundary forces or shear stresses by more than its mesh error.
- On the published repair benchmark, the shear-lag model's ranking of designs (more steps, longer steps, softer adhesive) disagrees with the tests' ranking.
- Students or the professor report that the course's method gives different numbers for a joint this model is meant to cover.

## Amendment 1, 2026-11-20 (a lap may end at a plane of symmetry that both adherends cross; not yet confirmed by the founder)

**Context.** The lap of this record ends where the inner adherend ends, with the outer one carrying the whole load. A patch over a cavity that does not go through every ply is another lap: the laminate carries on under the patch, and the lap runs to the repair's middle, which the patch and the laminate both cross ([ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md)).

**Options.** (1) End the lap at the last ledge as before: the patch would be given the whole load, which it does not carry. (2) Add the plies left under the patch to the patch's side of the last step: the bond between them is the adhesive on the floor, which the model would then leave out. (3) A second end condition: no shear stress at a plane of symmetry, the outer adherend's force there one more unknown. Chosen.

**Decision.** `boundary_forces` and `step_lap` take `inner_continues`. With it the system has one more row, the shear stress at the end of the last step set to zero, and the last boundary force is part of the answer. Without it nothing changes. A lap file (`lap_file.py`) does not state it yet; a repair's description sets it.

**Evidence.** `engine/tests/test_patch_repair.py`: one step equals its closed form, N(L) = P (1 - 1 / cosh(lambda L)) and tau(0) = P lambda tanh(lambda L), within 10^-12; a step cut in three gives the same answer; a step half a metre long hands the patch its whole share. The cases of `engine/validation/patch_repair_cases/` work the same end by the general solution of every step in `closed_forms.py` and agree within 10^-9. The 16 tests of `engine/tests/test_step_lap.py` pass unchanged.

## Amendment 2, 2026-12-22 (a lap of any length and any steps is worked past the yield to the load its adhesive fails at; not yet confirmed by the founder)

**Context.** The founder approved a plan on 2026-12-22 whose first ability is a yielding adhesive in the hand calculation: the elastic limit, the failure load and the length that has yielded. This record gives the first for any stepped lap and the second only for a long overlap of one step.

**Options.** (1) Keep the closed form and use it for any lap. Rejected: it is wrong for a short overlap, and for a stepped lap it says nothing. (2) March the equations from one end and shoot for the other. Rejected as the solver, because a long step loses its digits to the growing exponential; kept as a check. (3) A mesh of small lengths with the stress iterated in each. Rejected: the yielded lengths come out to the mesh's size. (4) Each step solved exactly from the strains at its two ends, a yielded length at either end and an elastic middle, with one equation at each step boundary (chosen).

**Decision.** `repair/yielding_lap.py` holds `failure_lap`, the lap when its largest adhesive strain reaches the elastic strain plus the plastic strain, and `yielding_lap`, the lap under a load between the elastic limit and that one. The adhesive is elastic, then holds its shear strength (Hart-Smith). The largest strain is held and the load found, because the load of a short lap stops rising while its strain goes on. Below the elastic limit the answer is `step_lap`'s own, and `step_lap` is not changed. A layer of resin in series under the adhesive (ADR-0199) is refused, since where it yields is not known.

The load is the adhesive's own. It is not the joint's strength where an adherend breaks first, and what is left in the bond when the load is taken off is not worked.

**Evidence.** `engine/tests/test_yielding_lap.py`: a long uniform lap gives the long overlap's strength, at the weaker end for unlike adherends; a balanced lap's yielded and elastic lengths and its load satisfy their closed form; stepped laps in tension and in compression satisfy their equations marched by Runge-Kutta; an adhesive with no plastic strain fails at the elastic limit; the bond of a doubler worked in NASA CR-112238 carries the load the report prints. `engine/validation/repair_cases/constructed-single-step-lap-whose-adhesive-yields.toml` is worked without the engine in `closed_forms.py`. The tests of the elastic lap and its benchmark cases pass unchanged.

## Amendment 3, 2026-12-22 (a lap sheared in its plane, alone or pulled along its length at once; not yet confirmed by the founder)

**Context.** The second ability of the plan the founder approved on 2026-12-22 is a bond under combined shear and tension, with the end that yields first. A beam's web joint or a skin splice carries an in-plane shear load, and this record worked only the load along the lap.

**Options.** (1) Add the two shear stresses. Rejected: they act at right angles. (2) Give each load's limit alone and let the reader combine them. Rejected: the end that yields first changes with the mix of the loads. (3) Solve the lap once for each load, with the moduli or the in-plane shear moduli, and take the resultant of the two stresses against the shear strength, which is von Mises' rule for two shear stresses (chosen; Kim and Kedward, DOT/FAA/AR-01/7, 2001).

**Decision.** `repair/combined_lap.py` holds `combined_lap`: the two solutions, the load of each kind that yields each step boundary, both loads raised together to the elastic limit, and one raised with the other held, with the boundary that yields first. Past the elastic limit a lap is worked under either load alone (amendment 2). Under both at once it is not: the stress of a yielded adhesive turns as it strains, and no published answer was found to hold it to.

**Evidence.** `engine/tests/test_combined_lap.py`: an unbalanced lap of three steps against the general solution in `closed_forms.py`; the envelopes of the report's figure 17, twelve cases, within 1 % of the chart; the elastic lap's own tests unchanged.

## Amendment 4, 2026-12-22 (the adherends' shear through their thickness, in series with the adhesive; not yet confirmed by the founder)

**Context.** The third ability of the plan the founder approved on 2026-12-22 is transverse shear in the adherends, against the bondline's thickness. A composite adherend is soft in shear through its thickness, which spreads the load over more of the bond. The lap of this record gives its thin bonds a peak that is too high and too narrow.

**Options.** (1) A beam or plate theory for each adherend. Rejected for the hand calculation: it brings the bending the lap leaves out, and four times the unknowns. (2) A third of each thickness in series with the adhesive, which follows from an even stress along the adherend and is what MIL-HDBK-17-3F gives (chosen). (3) A quarter, which some texts take. Kept as a share that may be stated, not as the default: no published derivation was found.

**Decision.** `with_adherend_shear` gives a lap's steps with that part in series, and `step_lap`, `yielding_lap` and `combined_lap` work them as they are. Without it every answer is as it was. The adhesive's own strain runs on from step to step. The resin of a pocket (ADR-0199) stays a layer of its own.

The correction is not an upper bound on the stress. Within about a thickness of the bond's end the stress is above it, up to 1.7 times in the cases worked, and below the lap without it. An answer that uses it gives the other beside it and says so.

**Evidence.** `engine/tests/test_adherend_shear.py`: the factor of 1.56 and the 36 % MIL-HDBK-17-3F prints for its double lap (Volume 3, 6.2.3.4.4; the 2.48 it prints for the factor's square is 2.43 by its own formula); the closed form of one step; a yielding stepped lap marched by Runge-Kutta; a solution in two dimensions worked in the test. The lap's own tests are unchanged.

## Amendment 5, 2026-12-22 (a temperature change, alone or with the load along the lap; not yet confirmed by the founder)

**Context.** The fourth ability of the plan the founder approved on 2026-12-22 is a temperature change in the lap, added to the load with the load's sign. A composite bonded to a metal is strained by its own cooling from the cure, and this record listed that as not covered.

**Options.** (1) Work the temperature's stress alone and leave the reader to add it. Rejected: the sign decides which end is relieved, and past the yield the two do not add. (2) An equal load that gives the same stress. Rejected: there is none, since the change strains both ends and carries nothing. (3) The difference of the adherends' free strains as a constant of each step, in the one equation the lap has (chosen; Hart-Smith, NASA CR-112235, 1973).

**Decision.** `with_temperature` gives a lap's steps their free strain, and `step_lap` and `yielding_lap` work them as they are. `elastic_range` gives the loads the adhesive stays elastic in, one end in tension and one in compression, with the boundary that yields first at each. Without a change every answer is as it was. A lap that the change alone has yielded is refused past its elastic limit: the load strains part of the yielded bond back, which a solution for a rising strain does not follow. A temperature change beside an in-plane shear load is not worked.

The change is counted from the temperature at which the joint is free of stress. That is near the adhesive's cure, and creep makes the true stress less. The adhesive's constants are those stated, at whatever temperature they were measured.

**Evidence.** `engine/tests/test_temperature_lap.py`: twenty-seven failure loads printed in NASA CR-112235 for a thermal mismatch, in tension and in compression, to the places printed; the force of NASA CR-112238's Example 4 in both senses; MIL-HDBK-17-3F's thermal shear stresses (Volume 3, table 6.2.3.4.2(c)) for carbon/epoxy on titanium, steel and aluminium, which are 4 to 5 % above this model's, while its other six pairs, whose strains differ less, are from 1 % below to 12 % above; a stepped lap marched from end to end. The report's compression table at short overlaps is up to 6 % below this solution, and the march gives this solution. The lap's own tests are unchanged.

## Amendment 6, 2026-12-23 (the load that breaks an adherend, beside the loads its adhesive takes; not yet confirmed by the founder)

**Context.** The lap gave the load its adhesive fails at and said that an adherend may break first. The founder asked for the load a repair is expected to fail at and what gives it, and approved its brief on 2026-12-23 ("Go, as written"): the panel's and the patch's strengths first, then their plies.

**Options.** (1) Compare each adherend's stress under the load stated with its strength. Rejected: it says whether the joint holds that load, not what it fails at. (2) Scale the elastic answer to the strength. Right below the adhesive's elastic limit and with no temperature change, wrong past it, where the load moves along the bond. (3) Raise the load on the lap as it is worked, elastic or yielded, and find where the largest stress over strength in each adherend is 1 (chosen).

**Decision.** `repair/plate_failure.py` holds `Strength`, one value along the load in tension and one in compression, either of them left out; `worst_stress`, the place in an adherend nearest its strength, looked for at both ends of every step and where the shear stress passes through zero inside one; `whole_load`, what the adherend takes where it carries everything; and `break_load`, the load that breaks it and where. Past the adhesive's elastic limit the lap is the yielding one where a plastic strain is stated. Where none is, the lap is worked elastic and the answer is marked, never assumed. A strength that is not stated is never filled in: that adherend is reported as not checked.

`yielding_lap` now takes smaller strides in strain where a stride does not solve. A lap in a few thousand random ones had stopped with no answer. Every answer it gave before is unchanged.

The bending of a joint or a patch bonded on one side is left out, as the founder chose, and so are peel, the stress raised at a hole or a cut, and buckling. Each can make the real load lower.

**Evidence.** `engine/tests/test_plate_failure.py`:

- The lap's equations marched from its start by Runge-Kutta, with nothing of the engine's, give the strength at the load found within 0.1 %: in tension and compression, with a temperature change and without, and past the yield.
- NASA CR-112238's Example 2: the skin breaks before its doubler's bond, with the report's 900 lb/in through the bond within 1 %.
- DOT/FAA/AR-00/46, figure 59: with one ply of patch on each face of an 8-ply laminate the patch breaks, and the load is within 2 % of the curve, dry and moist. The shortest lap lets go in the adhesive.
- **Not matched.** With two and three plies on that laminate this model is 4 to 18 % below the report's curves, and on the 32-ply one (figures 61 and 62) 18 to 28 % below, with the adhesive failing where the report has the patch. The aim was 15 %. The equations the report writes are these ones, but the adhesive values in its Table 13 do not give its own curves: two faces of 0.25 in at 2.0 ksi carry 1,000 lbf, and the curve there is at about 1,230. The curves were read off the figures. Against its tests on 8 plies this model is 1 to 21 % low.

## Amendment 7, 2026-12-23 (an adherend held against its plies; not yet confirmed by the founder)

**Context.** Amendment 6 holds an adherend against one strength along the load. A laminate has none of its own: it follows from its layup and its ply. The second part of the brief the founder approved on 2026-12-23 ("Go, as written") asks for the first ply to fail, its angle and its mode.

**Options.** (1) Work each ply's stress in every step at the load stated. Rejected, as in amendment 6: it says whether that load holds, not what fails and when. (2) Follow the laminate past its first ply, taking off what each failed ply carried. Rejected for now: how much a failed ply still carries is another choice, and the lap would have to be worked again after each. (3) What each step's stack takes along the load before its first ply fails, as that step's strength in the search of amendment 6 (chosen).

**Decision.** `repair/ply_failure.py`: `ply_limits` gives the force that brings a stack's first ply to its strength each way, the ply, its mode and its stresses; `laminate_modulus` gives the modulus along the load of the same stack, so the lap and the check rest on one laminate. The stack is held flat, as the lap already holds its adherends: a stack left unsymmetric where some plies end does not bend. `plate_failure` takes a strength for each step besides one for the whole adherend. The criteria are the engine's maximum stress, Tsai-Hill and Tsai-Wu, whose interaction term is stated and never assumed.

What the laminate carries after its first ply fails, its plies' stresses from the cure, the stresses between plies and bending are left out, and the answer says so.

**Evidence.** `engine/tests/test_ply_failure.py`: a flat laminate worked in the test without the engine gives the same ply, mode and load within 0.1 %, pulled and pressed; plies all along the load answer exactly as one strength does, elastic and past the yield. The search itself is checked in amendment 6. No published joint has been compared ply by ply: no evidence yet.

## Amendment 8, 2026-12-24 (a doubler, whose two tips are both free; not yet confirmed by the founder)

**Context.** Every lap here ends where one adherend does, so the outer one carries the whole load at the far end. A doubler is bonded to a plate that is not cut. A repair test stated one from a public report, and it was worked as a lap: the load the lap fails at, 6,403 lb/in, was given where the report has 3,842 through the bond.

**Options.** (1) Work half of it, to the plane of symmetry of amendment 1. Right for a doubler alike on both sides, but a stepped one need not be, and that lap is not worked past the yield. (2) A solver of its own. Rejected: the equation is the same. (3) The far end's force as part of the lap's last step (chosen).

**Decision.** `Step.end_share`, read of the last step alone, is the share of the load the outer adherend carries at the lap's end: 1, or 0 for a doubler, which `with_doubler` sets. The elastic lap, the yielding one, the temperature change and the search for the load an adherend breaks at read it from there. A doubler never carries the whole load, so it has no `whole_load`. `taken_load` gives the most it carries, which is the load the bond passes.

**Evidence.** `engine/tests/test_doubler.py`: a stepped doubler's equations marched from tip to tip by Runge-Kutta, elastic, yielded and at failure, in both senses, with a temperature change and without; the closed form of one step; and NASA CR-112238's Example 2, 900 and 3,842 lb/in through the bond, as printed.
