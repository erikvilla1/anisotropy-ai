# ADR-0205: A part's plies may be followed to failure as its loads rise, each failing by Hashin's modes and discounted where it failed, to the ultimate load

- Status: Proposed; slice F7a of the FEA agent (damage). A new kind of solve: it merges on the founder's word.
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in Abaqus or Ansys; order F4, F8, F3, F6, F5, F7) | Drafted by: Claude Code
- Related: ADR-0182 (our shell), ADR-0202 (frequencies and buckling, the other analysis kinds), ADR-0203 (a ply's shear may yield), ADR-0204 (bonded walls), ADR-0186 (standing), ADR-0189 (mesh study)
- Area: fea, api, assistant

## Context

Every solve of a part answered its loads with its first ply failure: the lowest strength ratio, by the criterion the setup names. An analyst asked what a part finally carries does not stop there. A cross-ply strip's 90 degree plies crack long before its 0 degree plies break, and a plate with a hole keeps carrying load after the plies at its edge fail. Abaqus answers it with Hashin's damage onset on its shells and a stiffness that falls once onset is reached. Ansys answers it with a progressive damage model of the plies. Both need an incremental solve that follows the damage. The part flow had one linear solve and no state of damage.

## Options considered

1. Abaqus's continuum damage: Hashin onset, then each mode's stiffness falling with an energy release rate over a characteristic length, solved by increments with viscous regularisation. It answers a softening curve, but needs four fracture energies a library seldom states, and a non-linear solver with arc length or damping that the part flow does not have.
2. A ply discount on our shell (this): Hashin onset, and each failed ply left a small share of its stiffness in the element where it failed, the loads raised from one failure to the next by linear solves. It needs only the strengths the library already holds. It is classical laminate theory's ply discount carried into each element, so a strip in one state everywhere can be proved against it exactly.
3. The first ply failure times a knock-down: no state, no path of failure, and no reason in the part for its number.

## Decision

- A setup may say `"analysis": "progressive"`. `modes` with it is refused.
- The check refuses a progressive setup with solid walls, no load, a moving support or a ply whose material states no strengths.
- The solve is our shell's, whichever shell would answer the part under loads (`part_damage.solve_progressive`).
  - The static answer is solved first, as a static setup's is, with its checks and second solver.
  - `facet_damage.hashin_ratios` gives each ply face's factor on the loads that reaches each of Hashin's four modes: fibre tension, fibre compression, matrix tension, matrix compression. Abaqus's form with alpha 0 is used, and the transverse shear strength is taken as half of F2c. A mode's index is quadratic in the stress, so its factor is one over the index's square root.
  - `facet_damage.progressive_failure` raises the loads to the lowest factor at which an intact mode of any ply of any element is reached. Every mode reached there, or within 1 % above it, fails in its elements. That 1 % (`STEP`) is a setting: an increment of the loads of 1 %, so a failure creeping round a hole does not take a solve for each element, and no ply fails more than 1 % early. The part is solved again at the same factor, and what its new stresses bring to failure fails too, until nothing more does. Then the loads rise again.
  - A matrix failure leaves the ply 0.001 of its E2, G12 and nu12. A fibre failure leaves it 0.001 of all four. Its strengths stay. The element's transverse shear stiffness falls with its in-plane stiffness.
  - It stops when:
    - the work of the loads at the factor one has grown 10 times since the start (a broken load path), or
    - the solve finds the part free to move, or
    - no ply is left to fail, or
    - 400 solves have run, when the answer says the ultimate load is at least the last factor.
- The answer is the static answer with `analysis` "progressive" and `progressive`:
  - `first_failure_factor` and `ultimate_factor`, each a factor on the loads as stated;
  - `ultimate_settled`, true only where every failure took its whole wall section at once. That is a state the same everywhere, whose ultimate load no mesh changes. Otherwise the failure began at a peak of stress and gathered into the elements there. A ply discount has no length of its own, so there the ultimate load falls as the elements shrink. The answer then says the ultimate load is not settled and that the first ply failure is the number to use;
  - `stopped`, why it stopped;
  - `events`, the first 60 failures in order: the factor, the walls, the ply counted from side A as the setup lists it, its angle, the mode, how many elements and where the first lies, and whether it spread at a constant load; `events_not_listed` counts the rest;
  - `curve`, the largest displacement at each factor, and `solves`;
  - `says`, the analysis in a few sentences, including that the ultimate load depends on the mesh where the failure starts at a peak of stress.
- Its own check, `ultimate load`, passes where the ultimate factor is above 1 and settled.
  - The standing warns where the factor is above 1 and not settled. It fails the check at or below 1, or where the solves ran out before the part gave way. Either way the answer is not trusted.
  - The standing's opening gives the first ply failure's factor and the ultimate load's after the governing value, the ultimate load "on this mesh, not settled" where it is not. A bare ultimate load is never given.
- No Abaqus or Ansys file of a damage step is written yet. The second solver checks the static answer the failures start from.
- The MCP door's setup words name it "only when the engineer asks what load the part finally carries, its ultimate load, or how its plies fail one after another past the first". The page's planner does not offer it.
- The assistant's bank gains one question on a panel with a hole's ultimate load.

## Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_facet_damage.py tests/test_part_progressive.py`: 15 passed (2026-12-08).
- A strip free to narrow, pulled and pressed, in one state everywhere, against classical laminate theory's ply discount written in the test on its own (the same Hashin modes and the same discount, laminate by laminate):
  - [0/90/90/0], quasi-isotropic [0/45/-45/90]s and [+45/-45]s, in tension and in compression: every failure's factor, ply and mode equal the hand laminate's to 1e-6.
  - Through the part flow, the cross-ply strip pulled and pressed, on elements of 2.5, 5 and 10 mm: the first and ultimate factors equal the hand laminate's to 1e-5 (the answer's rounding), with the plies counted from side A, and the answer says its ultimate load is settled.
- The skin panel (200 by 80 mm, holes of 10 and 16 mm), clamped at one end and pulled at the other, `"analysis": "progressive"` through the part flow:
  - It first fails at the 16 mm hole's edge, in its 90 degree plies by matrix tension, and gives way when the work of its load has grown ten times.
  - With the holes' rings as the part flow lays them (about 0.8 mm, 3,518 elements), and with elements of 0.5 and 0.35 mm round both holes (4,472 and 6,219 elements), the first ply failure is at 6.75, 6.52 and 6.37 times the load, as the hole's peak is resolved. The ultimate load is 13.39, 11.39 and 11.75 times, with no trend as the elements shrink. That is the ply discount's localisation, so these answers say the ultimate load is not settled.
  - Solving at each new lowest factor took 400 solves and 366 s at 4 mm. Taking the failures within 1 % with it took 192 solves and 171 s, with the ultimate load 0.01 % apart. Each solve is about 0.8 s, half of it the stiffness's factors.
  - Reusing the last factors as a preconditioner for conjugate gradients was tried and was slower (227 s), since each failed element changes the stiffness by 24 freedoms.

## Consequences

- An agent can answer "what load does it finally carry" and "which plies fail on the way" on any shell part whose plies state their strengths.
- A ply discount drops a ply's stiffness at once, so its curve is a staircase and its ultimate load is a lower estimate where a real ply would soften over a distance. Energy-based softening (option 1) is the next step, with the fracture energies stated by the engineer.
- Where the failure starts at a peak of stress, the path and the ultimate load depend on the element size, and the answer says so. A settled ultimate load there needs a length in the law that does not come from the mesh: a crack band, the softening scaled by the ply's fracture energy and the element's size, or a stated characteristic distance. That is a model choice with material inputs, so it waits on the founder's word and its own checks against a closed form or published notched data.
- Delamination is not followed. The solid layers (ADR-0201) read the stresses between plies, and a cohesive layer between them is a later slice.
- A part loaded past a buckling load is answered as if it stayed flat. The buckling analysis says whether it does.
- CalculiX as a second solver of the failure path, and the Abaqus and Ansys files of a damage step, are owed.

## How we will know it was wrong

If a coupon test's strength (an open-hole tension or compression coupon, a cross-ply strip) differs from the ultimate factor by more than the scatter of the test and the mesh's spread explain. Or if Abaqus's Hashin damage on the same shell mesh, with fracture energies near zero, follows a different path of failure.

## Amendment 1 (2026-12-09): plies softened by their fracture energies, a crack band, on request

- Status: Proposed; slice F7b of the FEA agent. A change to what the solver models: it merges on the founder's word.
- Decided by: Founder, 2026-12-08 ("Yes, build it next (F7b)": each ply softens by its fracture energy over the element's size; customers state fracture energies or accept published defaults) | Drafted by: Claude Code

### Context

A ply discount has no length of its own, so where a failure begins at a peak of stress the ultimate load falls as the elements there shrink (13.39, 11.39 and 11.75 times the load on the skin panel, above). An analyst in Abaqus gives Hashin's damage an evolution by fracture energy, which Abaqus spreads over the element's characteristic length (Lapczyk and Hurtado 2007, after Bažant and Oh's crack band), so a crack takes its fracture energy whatever the element's size.

### Decision

- A progressive setup may state `"law": "crack band"` or `"law": "ply discount"` (`part_setup.read_law`). The ply discount stays the default; stating `fracture_energies` makes the crack band the law, and states each material's energies: `[{"material", "fibre_tension_kj_m2", "fibre_compression_kj_m2", "matrix_mode_one_kj_m2", "matrix_mode_two_kj_m2"}]`, each 0.01 to 1000 kJ/m². A material no ply uses, energies with the ply discount, or either outside a progressive analysis is refused in words.
- A ply whose material states none takes its library material's published energies (`part_damage.PUBLISHED_ENERGIES`; IM7/8552 from Camanho, Maimí and Dávila 2007, Tables 3 and 5). A material with neither is refused, naming it.
- `facet_softening.soften_to_failure`: each of Hashin's four modes, once reached at an element's middle, softens the ply linearly in its equivalent displacement until the energy released per crack area is the mode's (a matrix mode mixing its mode I and II energies by the shear's share of the work); damage never falls, at most 1 - 1e-3; the damaged lamina is Abaqus's. An element longer than its ply can soften in (the snap-back length, about 0.85 mm for IM7/8552's matrix modes, 4 mm for fibre tension) fails at once.
- Under loads the curve is followed by the work of the loads, the factor following from it (indirect displacement control, as an arc-length method), each state found by secant iterations mixed by Anderson's method; the top of the curve is found to 0.5 % by going back to the state there in shorter steps; a crack that runs on is let run at that work or, where the work turns back, at that load. Under a support's moves alone the moves are stepped.
- The answer's `progressive` gives `law`, the energies used and their source, the first ply failure (the same reading as the static answer and the ply discount), the ultimate load, `ultimate_settled`, `elements_too_long` and `element_needed_mm`, `cracks_ran_at`, and each section's ply and mode as reached at the ultimate load. The ultimate load is settled only where no element failed at once short of its whole wall section; otherwise the check `ultimate load` warns and says the element size it needs.
- The MCP door's setup words offer `"law": "crack band"` only when the engineer asks for plies softened by their fracture energies or an ultimate load that does not hang on the element size, and say it runs much longer.

### Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_facet_softening.py tests/test_part_progressive.py`: 19 passed (2026-12-09).
- A bar pulled through one weak element: its end moves as the closed form u = sigma L / E1 + delta_f (1 - sigma / sigma_0) on elements of 1 and 0.5 mm, and the work to break it is the fracture energy times its section on both meshes.
- The cross-ply strip through the part flow, by the published energies, on elements of 2.5 and 5 mm: the first ply failure equals laminate theory's to 1e-4 and the ultimate load is within 0.15 % of its last ply failure.
- The skin panel pulled at its free end: 15.55, 14.45 and 14.78 times the load with hole elements of about 0.8, 0.5 and 0.35 mm (8 mm far field), and 13.64 with 0.5 mm at the holes and 2 mm elsewhere. The ply discount's 13.39, 11.39 and 11.75 fell with the hole's elements; the crack band's do not, but they spread about 7 %, because the matrix modes' cracks reach elements past 0.85 mm, which fail at once. The answer says so: not settled, elements of at most 0.85 mm needed there.
- Each panel run took 1,000 to 1,400 solves, 19 to 41 minutes on one core: most solves are secant iterations while a crack runs. Load control with the load held while cracks ran gave the same ultimate loads (15.50, 14.53, 14.93).

### Consequences

- An engineer can ask for an energy-based ultimate load and is told whether it is settled and what mesh would settle it.
- Too slow for a customer's job on a fine mesh: a tangent (Newton) solve of the damage would take a few iterations a state instead of tens. That is the next step before the crack band could be a default.
- The panel's ultimate load still hangs on the far field's elements while the matrix cracks reach them. Bažant's strength reduction for elements past the snap-back length would keep the energy but move the onset there; not done.
- The benchmark rule stands: no bare ultimate load where it depends on the mesh.
