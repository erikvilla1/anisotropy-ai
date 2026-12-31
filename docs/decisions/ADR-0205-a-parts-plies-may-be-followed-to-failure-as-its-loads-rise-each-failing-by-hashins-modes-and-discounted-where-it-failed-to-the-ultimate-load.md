# ADR-0205: A part's plies may be followed to failure as its loads rise, each failing by Hashin's modes and discounted where it failed, to the ultimate load

- Status: Proposed; slice F7a of the FEA agent (damage). A new kind of solve: it merges on the founder's word. How a fibre crack starts, and how a pull by a moving support ends, since amendment 2; a setup that pulls a part by a support that moves, answered in moves and forces, since amendment 3; a pull's largest force read on three meshes, since amendment 4; a pull's own default element size, since amendment 6.; a mode reached with no opening of its own fails at once, since amendment 7; a part that bends away, held by plies still whole, is no longer said to be in two, since amendment 8; no breaking load by fracture energies on a part cut at a symmetry plane, since amendment 9; one whose break starts at one place says it may read high and never that it settled, since amendment 10; a break is charged its energy over the published crack length, read by the work of one step of its growth, and pulls nothing across itself once open, since amendment 12; beside a hole or a notch the elements lie along the plies' fibres where the layup allows it, since amendment 13; a break is stopped by its work and never by the clock, and its mesh is the same at every run, since amendment 14
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 (the FEA agent must do what an analyst does in Abaqus or Ansys; order F4, F8, F3, F6, F5, F7) | Drafted by: Claude Code
- Related: ADR-0182 (our shell), ADR-0202 (frequencies and buckling, the other analysis kinds), ADR-0203 (a ply's shear may yield), ADR-0204 (bonded walls), ADR-0186 (standing), ADR-0189 (mesh study)
- Area: fea, api, assistant
- Index: A part's plies may be followed to failure as its loads rise, each failing by Hashin's modes and discounted where it failed, to the ultimate load (proposed; slice F7a of the FEA agent; amendment 1, slice F7b: plies softened by their fracture energies, a crack band, on request; amendment 2: a fibre crack starts along one line, a softening mode stays under its strength, and a pull by a moving support ends when the part has broken; amendment 3: a setup with no load and a support that moves pulls the part to failure, answered as the force on each moved support against its move, with its stages; amendment 4: a pull's largest force is read on three meshes and said settled or not, with where its fibres first break; amendment 5: a ply may state its transverse shear strength and its fracture energies by Hashin's modes, as a file read in states them; amendment 6: a pull with no size stated is meshed by its fibres' snap-back length, solved step by step from the last, and says where its first crack has spread; amendment 7: a mode reached with no opening of its own fails at once; amendment 8: a part that bends away once some of its plies crack, held by the plies still whole, is not said to be in two; amendment 9: a breaking load by fracture energies is not answered on a part cut at a symmetry plane, where it read too strong; amendment 10: a breaking load whose break starts at one place, as at a hole or a notch, says that it may read high and never that it settled; amendment 12: a break is charged its energy over the published crack length, pulls nothing across itself once open and is read by the work of one step of its growth, proposed; amendment 13: beside a hole or a notch the elements lie along the plies' fibres, where they split, proposed; amendment 14: a break is followed for a counted amount of work and not for a time, and a mesh in rings is the same at every run, so that one part has one load, proposed)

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
- `facet_softening.soften_to_failure`: each of Hashin's four modes, once reached at an element's middle, softens the ply along the straight line in its equivalent displacement whose energy released per crack area is the mode's (a matrix mode mixing its mode I and II energies by the shear's share of the work); the damaged lamina is Abaqus's, and the modes are read with Abaqus's effective stress (the damaged stiffness's stress over what each modulus keeps). An element longer than its ply can soften in (the snap-back length, about 0.85 mm for IM7/8552's matrix modes, 4 mm for fibre tension) fails at once.
- The damage comes in teeth, a sequentially linear analysis (Rots and Invernizzi): each tooth leaves a fibre mode 0.6 of the stiffness it had and a matrix mode 0.3, to 1e-3 at the last; each step is one linear solve at the loads as stated, the factor on them at which the next tooth is reached anywhere, and every fibre tooth within 0.2 % of it and every matrix tooth within 3 % taken. No iterations. Each step's energy given up (moves held) is shared among its teeth, and each mode's next tooth is placed so its energy meets the line's; the last takes the rest of the fracture energy.
- Under loads the ultimate load is the largest factor a tooth was taken at, the answer read in the state there; the part has given way once, its fibres breaking, a step reaches its tooth only below 0.8 of it, or once it is ten times softer than at the start. Matrix cracks alone do not end it. Under a support's moves alone the curve is followed until the part is ten times softer and every crack started has opened; the ultimate is the move at the largest force.
- The answer's `progressive` gives `law`, the energies used and their source, the first ply failure (the same reading as the static answer and the ply discount), the ultimate load, `ultimate_settled`, `elements_too_long` and `element_needed_mm`, `energy_cracks_took_j`, and each section's ply and mode as reached at the ultimate load. The ultimate load is settled only where no element failed at once short of its whole wall section (`mesh_settled`) and no matrix crack gathered into part of a section; a matrix crack that gathers is followed in coarse teeth, so the answer gives `may_read_high_measured_percent` (3, the one panel measured: a measurement, never a bound or a margin) and says the ultimate load may read high by a few per cent whatever the mesh, and a mesh series alone never makes it settled. Otherwise the check `ultimate load` warns and says the element size it needs, the coarse teeth, or both.
- The MCP door's setup words offer `"law": "crack band"` only when the engineer asks for plies softened by their fracture energies or an ultimate load that does not hang on the element size, and say it runs much longer.

### Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_facet_softening.py tests/test_part_progressive.py`: 22 passed (2026-12-09).
- First built with secant iterations at each level of the work of the loads. A sharp centre crack in a wide orthotropic plate (the benchmark researcher's check, against linear elastic fracture mechanics) showed it wrong: the iterations settled while the crack's front crept on an element an iteration, and the crack grew 55 mm at a rising load to 2.8 times the closed form. Rebuilt event by event as above.
- Centre crack, fibres along the load, IM7/8552-like stiffness, G = 50 kJ/m2, plate 20 half-lengths wide, the process zone (E'G/sigma0^2, about 0.6 mm) over several elements: the ultimate load over Sih, Paris and Irwin's orthotropic closed form with the secant width correction is 0.975 and 0.964 at half-length 2.5 mm, 0.980 and 0.996 at 5 mm, 1.012 and 1.001 at 10 mm, on elements of 0.2 and 0.1 mm: within 4 %, falling as 1/sqrt(a). Halving the elements moves it 1.1, 1.6 and 1.0 % at fixed a. The zone over a is 0.24, 0.12 and 0.06: the shortest crack's reading below 1 is the size effect of a finite process zone, which fracture mechanics leaves out. A test keeps the 5 mm case on both meshes within 3 %. Taking teeth within 1 % or 3 % together halves the solves but moves it up to 5 % and 7 %.
- A strip pulled through one weak row takes its fibres' fracture energy times its section to 0.1 % on elements of 1 and 0.5 mm, with teeth of 0.6 and 0.8; its force halves at the same move on both meshes. Teeth placed on the softening line itself (the usual saw-tooth) took about 20 % too much with teeth of 0.6 and 9 % with 0.8, because the rest of the part unloads into the band at a held move; a bar in series reproduces those numbers exactly. Reading the modes with the undamaged stiffness let a fibre crack's opening pull a false matrix crack through the Poisson's ratio; the effective stress fixed it.
- The cross-ply strip through the part flow, by the published energies: the first ply failure equals laminate theory's and the ultimate load is within 0.6 % of its last ply failure.
- The skin panel pulled at its free end, by the published energies: 14.81, 13.95 and 13.65 times the load with hole elements of about 0.8, 0.5 and 0.35 mm (8 mm far field), and 13.48 with 0.5 mm at the holes and 2 mm elsewhere; first ply failure 6.75, 6.52, 6.37 and 6.50. The ply discount's 13.39, 11.39 and 11.75 fell and turned; the crack band's fall by 5.8 % then 2.1 % as the hole's elements shrink, closing in from above, and the finer far field moves it 3.3 % more. It stays not settled by its own rule: IM7/8552's matrix modes soften only in elements up to about 0.88 mm and their cracks reach the far field, and the answer says so with that size. With matrix teeth as fine as the fibres' (0.6, within 0.2 %) the coarsest mesh gave 14.36 in 3,199 solves and the 0.5 mm mesh ran out of its 4,000 solves without giving way: the matrix's coarser teeth cost 3 % there and make it finish. Tooth sensitivity on the two coarsest meshes (fibre teeth 0.6 within 0.2 % throughout; matrix teeth 0.3 within 3 % as built): matrix teeth 0.45 within 3 % gave 14.88 and 14.09 (+0.5 % and +1.0 %), 0.3 within 1 % gave 14.98 and 14.12 (+1.2 % and +1.2 %), 0.6 within 0.2 % gave 14.36 (-3.0 %) on the coarsest and no answer in 4,000 solves on the next. So the coarse teeth do not err one way as they are refined, but the finest setting read lowest, 3 % below: the built teeth may read high, the unsafe side, and the answer says the ultimate load may read high by a few per cent (3 % on this one panel) wherever a matrix crack gathers. One panel and one mesh pair, the finer unable to finish its finest teeth: not a bound. That is the same size as the mesh's steps from 0.5 to 0.35 mm, so the mesh series here cannot show the panel settled.
- Stopping at the first deep fall of the curve whatever broke gave 9.5 to 10 on the panel: its matrix cracks run across a ply at a falling load and stop where the fibres still carry it. Hence the fibre rule.

### Consequences

- An engineer can ask for an energy-based ultimate load and is told whether it is settled and what mesh would settle it.
- Slow: one linear solve per tooth; the panel took 773 to 1,155 solves, 13 to 48 minutes with four runs sharing four cores. It stays a request, never the default. Faster ways: reuse the factorisation for a low-rank update of the damaged elements, or fewer teeth for the matrix modes.
- The panel's ultimate load still hangs on the far field's elements while its matrix cracks reach elements past their snap-back length. Bazant's strength reduction for such elements would keep the energy but move the onset; not done.
- The benchmark rule stands: no bare ultimate load where it depends on the mesh.
- Answers are a saw-tooth's: a crack's teeth dip and lift the load a few % as it runs, which is the scatter in the centre crack's ratios.

## Amendment 2, 2026-12-25 (a fibre crack starts along one line, a softening mode stays under its strength, and a pull by a moving support ends when the part has broken)

- Status: Proposed. A change to how the solver behaves: it merges on the founder's word.
- Decided by: Founder, 2026-12-24 ("Go: words first, then file import", on the brief to pull a laminate to failure by a moving grip: the load against displacement curve, first damage and peak in seconds) | Drafted by: Claude Code

**Context.** The brief asks for a laminate pulled to failure by a support that moves. `soften_to_failure` could already be driven by moves, but no setup reached it that way, and three things were wrong when it was. (1) Pulled on after it had broken, the run opened the cracks left part open in what had unloaded by loading the broken part through its plies' residual stiffness (the 1e-3 of the solve): a cross ply strip with one weaker row then read the stronger rows' strength, at 26 times the move, and a strip of 320 elements took 407 solves where 72 reach its fall. (2) The ultimate was the step with the largest sum of every reaction's size, not the force the moves work against. (3) Found while proving the first two, and true under loads as well: where a part is in one state over many elements, every element reached a fibre mode together and softened together, so nothing unloaded, the energy rule placed each next tooth above the mode's strength, and the ultimate load read high: a strip of 0 degree plies under a force read 779.5 N/mm on 256 elements of 2.8 mm (a tenth of the length its fibres soften in) where its strength is 600, and 600 on 16 elements.

**Options.** For the spread softening: (a) take one tooth a step, as a plain sequentially linear analysis does: it gathers the crack but costs a solve for every element of a crack's front, and a crack that should open evenly across a weak row opened raggedly and lost 3 to 7 % of its energy on the weak-row strip (tried); (b) start a fibre crack along one line across the fibres, the elements on the plane through the first across its ply's fibres, the rest following as the crack loads them: chosen, the weak-row strip keeps its energy to 0.2 % and the strip in one state carries its strength; (c) leave it and warn: rejected, the answer was wrong on the unsafe side. For a tooth above the strength: cap it just under the onset's stress (chosen: a softening mode does not carry its strength again), or lower the first tooth as the ripple methods do (rejected for now: it moves every proof of amendment 1). For the end of a pull: (a) stop at the stated move: rejected, the engineer seldom knows the move at failure, and the factor on the moves already answers it; (b) stop at any fall to 0.8 of the largest force, as under loads: rejected, a part whose grip is held can go on past a fall where one under its loads cannot; (c) follow every curve to the end: rejected, a crack running across a coupon took hundreds of solves for a tail no test machine sees; (d) the three ends below: chosen.

**Decision.**
- A fibre crack starts along one line across the fibres: of the elements reaching a fibre mode for the first time in a step, those whose centres lie within half the first one's length of the plane through it across its ply's fibres. Matrix cracks still start wherever they are reached, as cracks spread through a ply do.
- A mode's later teeth are placed at 0.999 of its onset's stress at most (`BELOW`).
- Under moves alone the force is the one the moves work against (the factor times the reactions' work on the stated moves, `Softening.pull`), and the ultimate is the move at its largest value.
- Under moves alone the run ends when (1) the part is ten times softer and every crack started has opened ("traced", as before); or (2) it is that soft, no crack that ran in the last step is still opening, and the next tooth needs the supports moved further than they have been ("gave way"); or (3) with fibres breaking, the curve has turned back under the move of its largest force and the force is under `fell` of the largest, 0.5 unless the caller states another ("gave way"). Matrix cracks never end it alone.
- The result also gives each mode's place in the order (`step`, the curve's point it was first reached at; a mode's factor does not order a curve that turns back) and the damage just before the step of the largest force (`at_ultimate`).
- Elements of one section at one damage share one laminate, kept from solve to solve. No number changes; a run of 320 elements and 47 solves went from about 8 s to 2.8 s.
- The setup that reaches a pull by a moving support, its answer and its page are the next slices; until they merge no customer's route reaches the moves, and the two rules on a fibre crack reach every crack band answer.

**Evidence.**
- `cd fea && uv run pytest -q tests/test_facet_softening.py tests/test_facet_damage.py`: 24 passed (2026-12-25), the 8 softening proofs of amendment 1 unchanged among them (the weak-row strip's energy to 0.1 %, the centre crack within 3 % of fracture mechanics on two meshes).
- A cross ply and a quasi-isotropic strip of a made-up carbon ply, free to narrow, pulled by a grip on elements of 6 and 3 mm: the first matrix crack at laminate theory's move and force to 1e-4, each later crack at its move to 1e-3, the largest force where the 0 degree fibres break to 1e-3, the same on both meshes, in 4 to 35 solves.
- The same cross ply under a force per width carries the same largest force to 1e-3.
- The strip of 0 degree plies under a force on 256 elements: 600.0 N/mm (779.5 before), eight elements starting the crack, one line.
- The quasi-isotropic strip with grips that hold its width: fibres break at the grips' corners at 0.98 of the free strip's force on 3 mm elements, and the run ends at under half that force in 42 solves; followed only to 0.8 it gives the same ultimate in fewer.
- The cross ply strip with one weaker row on elements of 1 and 0.5 mm: the same largest force to 1e-3 and the fibre crack's energy within 3 % (the matrix cracks add a little), in under 60 solves; before, the finer mesh was pulled on to the stronger rows' strength.

**Consequences.**
- A crack band answer for a part in one state all over (a plain coupon under tension) no longer reads high on a fine mesh. The fault is listed in `library/solver-faults/softening-spread-over-a-part-in-one-state.json`, so a job closed on a progressive solve from before it is set aside until solved again.
- Still open, and said in the answer when the part flow reaches it: where plies that are still whole take up the load the breaking fibres shed faster than those shed it (elements under about a third of the length the fibres soften in, in a laminate with many off-axis plies), a line of elements hardens after its fibres begin to break and the breaks spread line after line, so the largest force rises with refinement (9,607 N, laminate theory's, on 6 and 3 mm elements and 9,928 N on 1.5 mm on the quasi-isotropic strip). The force at the first fibre break is the same on every mesh there. It is a property of softening each ply by itself over the element's size, not of the saw-tooth.
- The half of the largest force is a convention, stated with the answer: a part with a second load path that takes over after a fall to under half with its supports held is not followed further unless the caller lowers `fell`.


## Amendment 3, 2026-12-25 (a part pulled to failure by a support that moves: the setup that states it, and an answer in moves and forces)

- Status: Proposed. A new ability on a customer's route: it merges on the founder's word.
- Decided by: Founder, 2026-12-24 ("Go: words first, then file import", on the brief to pull a laminate to failure by a moving grip: the load against displacement curve, first damage and peak in seconds) | Drafted by: Claude Code

**Context.** Amendment 2 made the kernel follow a part pulled by its supports until it has broken, but no setup reached it: a progressive setup refused a support that moves ("raises only the loads"), and its answer spoke only in factors on loads. A coupon in a test machine is pulled by a grip that moves, and what the engineer reads is the force against the grip's move.

**Options.** How the pull is stated: (a) a new kind of load, "pull to failure": a second way to say what `moves_mm` on a support already says; (b) a progressive setup with no load and a support that moves, whose stated moves are raised: chosen, the sentence a static setup uses, and what a displacement boundary condition ramped over a step is in a commercial pre-processor; (c) loads and moves raised together: refused in a plain sentence for now, since one factor cannot say which is raised. Which law: the ply discount drops a failed ply's stiffness at once and its kernel raises loads only; only a softening ply carries on past its strength at a held move, so a pull asks for the crack band in words and is not run as a ply discount. What the stated move means: (a) the end of the run: a move stated short of the break would answer no largest force; (b) the scale of the pull alone, the run going on until the part has broken: chosen, and the check says whether the largest force lies within the stated move or past it. Which force: (a) the work-conjugate of all the moves together: one number, but not a force any support carries when two move; (b) each moved support's own force on the part along its own move: chosen; the stages are read on the first moved support.

**Decision.**
- A progressive setup with no load and at least one support that gives `moves_mm` raises those moves, with `"law": "crack band"`. Loads and moves together, and a moved support under the ply discount, are answered as problems of the setup in plain sentences; a progressive setup with neither a load nor a move still asks for one.
- The answer's `progressive` says what was raised (`raised`: "loads" or "moves"). Under moves its factors are on the stated moves, and it adds:
  - `moved`, for each moved support: the unit direction it moves along, its stated move, the stiffness the part starts at (N/mm), the first ply failure by Hashin as a move and a force, the largest force and the move it is at, and its curve, the force it puts on the part along its move against the move, from the part at rest through the largest force down to where the run ended;
  - `stages`, in the order they come: each mode of each ply angle where it first begins, and the largest force among them, each with the first moved support's move and force and whether it is before, at or after the largest force. What begins at the largest force is what ends the rise;
  - `first_fibre_failure`, the first fibre mode with its move, force, ply and place; `followed_down_to`, the share of the largest force the curve is followed down to (0.5), and `force_fell`, whether it got there;
  - every mode that began is listed in `events`, those after the largest force too, each with its curve point, move, force and `when`. A mode is counted reached by the curve point it began at, since a curve that turns back is not ordered by its factors.
- The check "ultimate load" passes where the curve was followed past its largest force, so that force is the part's and not only the largest so far; it says the force, the move, and whether that is within or past the stated move. `settled` is the crack band's own (amendment 1). The job's line and the standing's opening say the move and the force in place of factors on loads.
- The words write numbers without powers of ten (36,590 N).

**Evidence.** `cd fea && uv run --extra mesh pytest -q tests/test_part_progressive.py`: 18 passed (2026-12-25). The part flow's strip [0/90/0/90]s of IM7/8552, 200 by 20 mm, free to narrow, pulled by its end moving 4 mm, on elements of 5 and 2.5 mm, against laminate theory worked by hand (`test_facet_softening.laminate_by_hand`): stiffness 12,306.5 N/mm against 12,306.5; the 90 degree plies crack at 1.43651 mm and 17,678.5 N against the same; the largest force 36,587.7 N at 3.13834 mm, where the 0 degree fibres break, against 36,587.7 N at 3.13834 mm. A move stated as 1 mm answers the same force at the same move, past the move stated. Pushed the other way the strip fails by fibre compression, its force still positive along the move. 1 to 5 s a run.

**Consequences.** An engineer can pull a laminate to failure as a test does and read the curve. Not yet: the product's AI does not state such a setup (its tool description still says no moving supports), the page draws no curve, and the same pull on several meshes is not compared; those are the next slices. A turn set to a value, loads raised while a support stays moved, and a pull under the ply discount are not possible. The first moved support names the stages; a setup that moves two supports reads the other's curve in `moved`.

## Amendment 4, 2026-12-25 (a pull's largest force is read on three meshes and said settled or not, with where its fibres first break)

- Status: Proposed. A new check on a customer's route: it merges on the founder's word.
- Decided by: Founder, 2026-12-24 ("Go: words first, then file import", on the brief, whose step 4 is the same pull on three meshes, saying not settled where the failure starts at a held corner) | Drafted by: Claude Code

**Context.** A crack band takes each crack's energy whatever the element's size, so a pull's answer on one mesh said its largest force "does not hang on the mesh". That holds for the softening, not for where the break begins. Grips that hold a coupon's width put a point at each grip's corner whose stress has no value in the model, and fibres that first break there break earlier on every finer mesh. A part's frequencies and its plies followed to failure kept their one mesh (ADR-0182 amendment 16), so nothing said so.

**Options.** (a) Leave the one mesh and the standing's singular point warning, which reads the static answer's lowest strength ratio: it does not say what the largest force does. (b) Three meshes finer than the answer's: about seven times the answer's cost, and a pull is tens to hundreds of linear solves a mesh. (c) The answer's mesh and two coarser, as the displacement's study starts (ADR-0182 amendment 19), about two thirds of the answer's cost, going finer only in place of a mesh whose elements are too long to soften: chosen. Which rule: the one rule of every study here (`hole_study.estimate`, settled under 0.5 % left), not a mark of the pull's own. What a mesh must be to count: one whose elements are short enough for its plies to soften in where the failure gathers; a mesh that fails them at once is a ply discount's answer, not a coarser crack band's.

**Decision.**
- A part pulled to failure by a support that moves, answered on our shell, is solved on the two coarser meshes too (`part_settle.settle_pull`), each `RATIO` larger. Its largest force and the move it is at are judged on the three, each against itself. A mesh whose elements are too long to soften where the failure gathers, or whose run ended before the force fell, is left out and said; the series then goes finer, two meshes at most, and the answer is the finest of the three judged.
- The check "ultimate load" is settled where the crack band's own check is and the three have settled. It carries the meshes (size, elements, seconds, largest force, its move, the force at the first fibre break), each quantity's estimate, the error left and the mark; its words give the three forces, how far apart they lie and the error left.
- Where the force has not settled the check says why where it can: the place where the fibres first break, where that is an end of a held edge (`begins_at`), with the grip that takes the corner away, held along the pull alone so the part is free to narrow, or the tabs modelled; and whether the fibres first broke before the largest force, a rise that grows as the elements shrink (amendment 2's open item), with the force at the first fibre break as the steadier number. Neither is chosen for the engineer.
- The answer's `progressive` gains `meshes` and `meshes_settled`, and its words end with the study's in place of "does not hang on the mesh".

**Evidence.** `cd fea && uv run --extra mesh pytest -q tests/test_part_progressive.py`: 23 passed (2026-12-25). The part flow's strip [0/90/0/90]s of IM7/8552, pulled by its end. Free to narrow: 36,587.7 N at 3.13834 mm on elements of 7.5, 5 and 3.33 mm, laminate theory's value, settled with nothing left; 11.25 mm, too long for the fibres' energy, left out. Clamped at both ends: 36,559, 36,540 and 36,508 N, within 0.14 % of one another but falling by steps that do not shrink, said not settled, its fibres first breaking at an end of a clamped edge. Measured and not a test, a made-up quasi-isotropic strip [0/45/90/-45]s clamped at both ends: 23,752, 23,395, 23,265 and 23,457 N on 11.25, 7.5, 5 and 3.33 mm, the force at the first fibre break 21,632 N on the finest, before the largest force.

**Consequences.** A pull's answer says what its largest force is worth. A pull costs about two thirds more; a mesh left out for its length costs a finer one. Slow still: the quasi-isotropic strip above took 9, 20, 30 and 77 s on its four meshes (118 to 291 linear solves each, 61 ms a solve at 396 elements, of which the assembly 27 and the factors 18), so a study of such a part is a minute or more; keeping the element stiffnesses of elements whose damage did not change is the first thing to try. A part pulled by loads, and the ply discount, keep their one mesh.

## Amendment 5, 2026-12-25 (a ply may state its transverse shear strength and its fracture energies by Hashin's modes, as a file read in states them)

- Status: Proposed. A change to the kernel's inputs, used only by a model read from a file: it merges on the founder's word.
- Decided by: Founder, 2026-12-24 ("Go: words first, then file import", on the brief, whose step 7 reads a file's own damage data) | Drafted by: Claude Code

**Context.** The kernel's matrix compression mode took a transverse shear strength of half the transverse compressive strength, which leaves the quadratic part alone (Section 19.13 of the theory), and its two matrix energies were a crack's opening and sliding, mixed by the share of work the shear does. A file's `*Damage Initiation` states the transverse shear strength, and its `*Damage Evolution` states one energy for each of Hashin's four modes (ADR-0105 amendment 2).

**Options.** (1) Read a file's values into the kernel's existing form: the sixth strength dropped and the two matrix energies taken as modes I and II: rejected, since the file would be answered with another law than it states, by an amount that grows with the shear in the matrix. (2) Change the form for every part: rejected, a part's setup states neither value and its answers would move. (3) Both forms, the file's on request: chosen.

**Decision.** `hashin_ratios` takes a ply's transverse shear strength where one is stated (`across`) and then uses Hashin's whole matrix compression form, its factor the positive root of a quadratic; without it nothing changes. `Energies.by_mode` states the matrix energies for tension and compression: matrix tension takes the first whatever its shear, matrix compression the second. A part's setup uses neither, so every existing answer stands.

**Evidence.** `cd fea && uv run pytest tests/test_imported_pull.py -k "transverse_shear_strength or by_mode"`: the whole form's index is one at the factor returned, the form without the strength is returned at half the compressive strength, and a ply pressed across its fibres alone fails at its compressive strength whatever the shear strength; a strip of plies at 60° either way dissipates its stated matrix tension energy per crack area within 2 % by mode, and more than half as much again by the mix. `tests/test_facet_softening.py` and `tests/test_facet_damage.py` pass unchanged.

## Amendment 6, 2026-12-25 (a pull to failure answers within a minute on a mesh of its own default size, and says where the first crack has spread; not yet confirmed by the founder)

- Status: Proposed. It changes the mesh a pull is answered on where no size is stated, and adds stages to its answer: it merges on the founder's word.
- Decided by: Founder, 2026-12-25 ("lets get it done now", on putting a coupon pulled to failure to the site's own assistant) | Drafted by: Claude Code

**Context.** A flat coupon of a quasi-isotropic laminate, clamped at both ends and pulled by one, was planned from words with no element size and did not answer within the twelve minutes a solve may take. Three causes. (1) Each of some hundreds of softening steps formed and factored the whole stiffness, though a step changes a few elements. (2) The default size, chosen for about 2,000 elements, was a quarter of the length over which a fibre crack softens before its line snaps back, $`2 G E_1 / X^2`$, on an irregular mesh: the break spread over many rows, and the force hung at 0.92 to 1.00 of its largest for as long as it was followed. (3) Nothing ended such a run. And the first ply failure it did give is a corner element's at a grip, at a force that falls as the mesh is refined, while a test's curve bends where the crack has run across its ply.

**Options.** For the steps: (a) factor each time, as before; (b) correct the last factors by a low-rank update: exact, but its cost grows with every step kept; (c) conjugate gradients from the last displacements with the last factors as the preconditioner, to the residual the factors themselves leave, factoring again where that is slow (chosen). For the size: (a) ask the engineer; (b) fewer elements for every pull: no reason in the part for the number; (c) a share of the plies' own snap-back length (chosen). For a force that hangs: (a) the time limit, which gives no answer; (b) as many steps again as reaching the largest force took, 300 at least, and then the largest force so far, said to be at least that (chosen).

**Decision.** `facet_steps.SteppedShell` keeps the stiffness and solves each step from the last. `part_solve.pull_element_size`: where a pull states no size, its elements are 0.42 of the shortest $`2 G E_1 / X^2`$ of its plies' fibre modes, never under the size a part's default takes and never fewer than four across its narrowest wall, and `pull_rows` lays the wall in rows of that size. The two coarser meshes of its study (1.5 and 2.25 times it) are then under the snap-back length too, so all three soften, and the finest is over about a third of it, where a break still gathers into one row. A size that is stated is used as stated. `soften_to_failure` ends at `PATIENCE`. `stages_of` adds, for each mode of each ply angle, where it has begun over half of a ply, where that is later than where it begins, and the answer's words give the first of these beside the first ply failure.

**Evidence.** `cd fea && uv run pytest tests/test_facet_steps.py tests/test_part_progressive.py`: each step's displacements, reactions, strains and section forces are the direct solve's within $`10^{-7}`$, with walls glued and with an edge held in axes of its own; 25 small steps take fewer than five factorisations. A made-up cross ply strip with no size stated is answered on three meshes that all soften, its largest forces within 3 % of one another. The coupon above, its three meshes and its checks take 8 s on the machine that ran past twelve minutes on the site. The share 0.42 rests on how the break gathers (Section 19.14 of the theory), not on any test's load; no evidence yet that it suits a part whose break is not across a wall.

## Amendment 7, 2026-12-26 (a mode reached with no opening of its own fails at once; not yet confirmed by the founder)

- Status: Proposed. It changes how a ply's mode softens in one case, and so which steps a solve takes: it merges on the founder's word.

**Context.** Made-up coupons were run through the part's solve job and set beside laminate theory by hand, 2026-12-26. A glass cross ply, 60 by 40 mm, gave the hand's forces and took 2,098 solves and 40 s; another took 24 s; carbon cross plies of the same shape took 11 solves. The cause is in the crack band's equivalent displacement (amendment 1): for matrix tension it is $`\delta = L\sqrt{\langle\varepsilon_2\rangle^2 + \gamma_{12}^2}`$. Once the 90 degree plies have cracked, their fibres still hold the 0 degree plies from narrowing. The 0 degree plies then reach matrix tension by their transverse stress, $`\sigma_2 > 0`$, while their strain across the fibres is a squeeze, $`\varepsilon_2 < 0`$, and they are not sheared. So $`\delta`$ at onset is nothing but the solve's rounding (measured $`10^{-19}`$ m), the softening line is drawn from it, and every later tooth is placed by rounding: each was reached at $`10^{-13}`$ of the stated move, one element a step, until every tooth of every element was taken. The curve answered carried those steps as points at no force between the first failure and the largest force.

**Options.**
- Take every tooth reached at no load in one step: rejected; it is quicker, but the line is still drawn from rounding.
- Leave such a mode unstarted until it has an opening: rejected; the mode's index is reached, and a ply that has failed would be answered as whole.
- Chosen: a mode whose equivalent displacement at onset is nothing has no softening line, and fails at once, as a ply discount, as a mode whose element is too long for its energy already does (amendment 1). It is where the steps of rounding ended, without them.

**Decision.** `facet_softening.soften_to_failure`: a mode first reached with $`\delta \le 10^{-9}\,L\,\lVert\varepsilon\rVert`$ (`OPENS`; $`L`$ the element's length, $`\varepsilon`$ the ply's strain there in its fibre axes) is taken to its last tooth in that step. Nothing else changes: a mode with an opening of its own softens over its energy as before.

**Evidence.** 2026-12-26, on a made-up glass ply (E1 40 GPa, E2 10 GPa, G12 4 GPa, nu12 0.26; strengths 1000, 600, 33, 125 and 60 MPa; energies 75, 50, 0.35 and 0.9 kJ/m2), a strip 200 by 20 mm, [0/90/0/90]s, pulled 8 mm at 5 mm elements (`fea/tests/test_part_progressive.py`). Before: not done after 100 s. After: 2.5 s for the test, under 40 solves; matrix tension in the 90 degree plies, then in the 0 degree plies, then the largest force where the 0 degree fibres break, at their strength times their area (within 0.2 %) and at the move their failure strain gives; no point of the curve up to the largest force lies under the first failure's force. The 60 by 40 mm cross ply above: 11 solves in place of 2,239 and 0.7 s in place of 38 s on one mesh, the same largest force to six figures. The other tests of softening pass unchanged (`tests/test_facet_softening.py`, `tests/test_facet_steps.py`, `tests/test_imported_pull.py`, `tests/test_ply_damage.py`).

## Amendment 8, 2026-12-26 (a part that bends away, held by plies still whole, is not said to be in two; not yet confirmed by the founder)

Decided by: Claude Code, on the founder's "Go" to fix the answers that read wrong, 2026-12-26 | Drafted by: Claude Code

**Context.** A pull by a moving support ends once the part is ten times softer and every crack started has opened, and the answer said "the part is in two". A review pulled a [0/30/90/45] strip whose ends are free to turn: 1,313 N, stopped there with no fibre broken, where the 0 degree ply alone holds 9,146 N. The laminate is not the same about its middle. Once its other plies have cracked, the fibres that carry the load lie off its middle, and the strip bends: under a force through the middle, one ply at 1.5 of its thicknesses from it is 28 times softer than the same ply pulled along itself. The end is reached by bending, not by parting.

**Options.**
- Follow it on to the fibres' break: rejected. The bending is far past what small displacements describe (302 mm on a strip of 200), and the force it would end at, near 9,000 N, leaves out what the bending does to the ply itself.
- Hold the ends from turning in every such setup: rejected; the person states the supports.
- Count only what fibres hold along themselves: tried first, and a review found it wrong. The plies beside a whole 0 degree ply never crack, and bent with it they hold most of the work across their fibres: [0/90x15] read 0.06 whole and was still said to be in two, "at most" 2,766 N, where its 0 degree ply alone holds 9,146 N.
- Chosen: tell the two apart and say which. Where plies still whole hold more than half of the part's work it has bent; where cracked plies' residual stiffness holds it, it is in two.

**Decision.** `facet_softening.unbroken_share`: all the work of a ply no crack has begun in, and the fibres' own along themselves in a ply only its matrix has cracked. The run stops as "bent", from either end that would call so soft a part broken. The answer says plies still whole hold it, that its largest force is not known, and what to do: hold the ends from turning, or make the laminate the same about its middle. The check of the ultimate load does not pass, as where the solves ran out. No force, move or damage changes.

**Evidence.** `fea/tests/test_part_progressive.py`: the strip above and four with whole plies beside the one that holds them are "bent"; strips of 90, of 10, of [45/45/-45/-45] and of [90/45] are "traced", in two. Over 21 laminates that reach this end the share is 0.96 to 0.99 in the 13 that bent and under 0.001 in the 8 that parted, so the half between them is not a fitted number. No largest force changed. The other tests of softening and of pulls pass unchanged.

**Consequences.** Some pulls that were said to be followed to the end are now said not to be. The force shown was on the safe side of what gripped ends give, and still is.

**How we will know it was wrong.** A part that has parted is said to have bent, or the other way round.

## Amendment 9, 2026-12-27 (a breaking load by fracture energies is not answered on a part cut at a symmetry plane)

- Status: Accepted by the founder, 2026-12-27.

Decided by: Founder, 2026-12-27 ("Fix it, refuse the case until then") | Drafted by: Claude Code

**Context.** A person may model a half or a quarter of a symmetric part and state the cut as a symmetry plane. A break that runs along the cut lies half in the model and half in its mirror image. The crack band charges the row of elements on the cut the crack's whole energy, and the mirror image's row is charged it again, so the crack costs twice what it should. On made-up sheets with a hole, cut across the pull through the hole, the cut model broke at 1.7 to 14.7 % more load than the same mesh joined to its mirror image and solved whole. Nothing in the answer warned of it.

**Options.**
- Answer with a warning: rejected. The number is on the unsafe side, and by how much is not known for a new part.
- Decline only where the break did run along the cut: rejected for now. It is known only after the solve, and the fix answers the case itself.
- Charge half the energy on the cut: the fix, to come in an amendment of its own once it is checked against whole models.
- Chosen until then: decline, before any solve, and say to model the whole part.

**Decision.** The setup's check (`part_setup.cut_by`) names a support that is a symmetry plane as a problem of a progressive analysis by the crack band, and so does the solve. An edge held still in exactly the freedoms a symmetry plane holds is the same cut under another name, and is declined with it. A model read from a file (`imported_pull.cut_at`) is declined in the same way where it states XSYMM or YSYMM, by name or by number: it is read and drawn, and not followed to failure. ZSYMM is the plate's own plane and cuts nothing of it.

A cut that the break crosses reads right, and is declined too for now: which way a part breaks is not known before it is solved. Not changed: whole parts, the ply discount, which uses no fracture energy, the first ply failure of a static answer, stiffness, stresses, frequencies and buckling.

**Evidence.** `fea/tests/test_part_progressive.py`: a strip with a symmetry plane, by either name, under a load or pulled by its end, is declined by the check and by the solve; the ply discount, a static answer and an edge held in other freedoms are not. `fea/tests/test_imported_pull.py`: a file cut at XSYMM or YSYMM is declined. The tests of pulls that stated a symmetry plane along the pull now hold that edge on rollers, and read the same forces.

**Consequences.** Until the fix, such a part is modelled whole, which takes two or four times the elements. An edge held along one direction alone is taken for a real roller or grip, since nothing in the setup says it is a cut: a person who cuts a part and states it so is still answered too strong, where the break runs along that edge.

**How we will know it was wrong.** A part held by real grips, and no cut, is declined for its freedoms.

## Amendment 10, 2026-12-27 (a breaking load whose break starts at one place says it may read high)

- Status: Accepted by the founder, 2026-12-27.

Decided by: Founder, 2026-12-27 ("Warn now, then fix", then "Warn on these parts too") | Drafted by: Claude Code

**Context.** The crack band spreads a crack's energy over the element's length, taken as the square root of its area. Where a break starts at one place, the elements there can be longer across the crack than that, so the break is charged more than its energy. Every mesh carries the same excess, so three meshes agree and the answer said that the largest force "had settled". A made-up 60 by 40 mm ply with a 10 mm hole was held against an independent calculation of the break along one line. It read 10 to 17.5 % high for a ply alike both ways, and 12 to 29 % high for a ply 14 times stiffer along its fibres. The same plate with a half-round notch in each long edge, and no hole, read 1 to 5 % high for the first ply and 4 to 9 % for the second. A strip loaded evenly reads its strength.

**Options.**
- Withdraw the answer until the fix: rejected by the founder.
- Warn only on parts with a hole: the founder's first choice, widened once notched parts were measured.
- Chosen: warn wherever the break starts at one place, and never say there that the load has settled.

**Decision.** A wall that broke and was not loaded evenly before any ply failed (`part_damage.starts_at_one_place`: its elements' forces and bending differ by more than a thousandth of the largest) makes `break_starts_at_one_place` true. Then `ultimate_settled`, `mesh_settled` and `meshes_settled` are false, no error left is given, and the answer's sentence, its check, its headline and its standing each say that the load may read high, by up to 29 % on the plates checked. This holds under loads and under moves, and for a model read from a file. An answer kept from before is given the same words as it is read, by the API (`kept_loads`) and by the page, and a remembered job that rests on one is pulled back (`library/solver-faults`). A kept answer does not say how its walls were loaded, so an even strip kept from before may be warned of too, which errs on the safe side. 29 % is the most measured, not a bound. No number of any answer changes.

**Evidence.** `fea/tests/test_part_progressive.py`: a plate with a hole pulled by a move and one with notches under a load say it everywhere, three meshes that agree settle nothing there, and an even strip still settles. `fea/tests/test_imported_pull.py`: a file's model with a hole or a notch. `tests/part-progressive.test.ts`: the page, and an answer kept from before.

**Consequences.** Almost every breaking load of a real part now carries the warning. The first ply failure and the ply discount are not touched. The warning goes once the fix has met its mark.

**How we will know it was wrong.** An evenly loaded part is warned of, or a break that starts at one place is said to have settled.

**The figure raised, 2026-12-27.** The first plates' own calculation let only the fibres break. A laminate of plies along and across a load can also split along its fibres from a hole's side, and elements that lie across that path hold the split back, so the load reads high for a second reason. A made-up [0/90/90/0] plate, 60 by 40 mm with an 8 mm hole, pressed evenly on one end, reads 251 to 285 MPa on seven meshes. An independent calculation that lets the split run reads 200 MPa (257 MPa with the split shut off), so the worst mesh reads 43 % high. Holes of 6, 10, 12, 16, 20 and 24 mm in plates 44 to 200 mm long read up to 33 % high. The warning now says 43 % in place of 29 %, and an answer kept with 29 % says 43 % when it is read (`kept_loads.with_todays_figure`). It is still the most measured, not a bound, and no number of any answer changes.

**The figure raised again, 2026-12-28.** Larger plates and other layups read further off than 43 %. A 16-ply [0/90] IM7/8552 plate, 150 by 100 mm with a 25 mm hole, pressed, reads 252 MPa; an independent calculation gives 149 MPa and the corrected solver, which is not yet in use, 151 MPa, so it reads about 70 % high. Four plies at 0 degrees, 60 by 40 mm with a 10 mm hole, pressed, read 332 MPa against 200 to 205 MPa, about 62 % high. A pulled plate with every ply at 0 degrees, 200 by 50 mm with a 10 mm hole, reads 571 MPa where the independent calculation gives 245 MPa and the corrected solver 305 MPa: high by 133 % or by 88 %. The two disagree and it is not known which is wrong, so no figure for that plate is stated to the reader. Since the worst case is not known, the warning no longer says "by up to": it says that the load may read high "by about 70 % on one plate checked and maybe more on others". An answer kept with 29 % or 43 % says the same when it is read. No number of any answer changes.

## Amendment 12, 2026-12-27 (what a growing break is charged, what it still carries, and the load it is read at; not yet confirmed by the founder)

- Status: Proposed. It merges on the founder's word. The warning of amendment 10 stays until then.

**Context.** Amendment 10 warns that a breaking load whose break starts at one place may read high, by up to 29 % on the plates checked. Five causes were found, each shown alone by a trial:
- A crack's energy was spread over the square root of the element's area, and the elements round a hole are 1.2 to 1.4 times longer than that across the crack, or lie turned to it.
- Rows of elements beside the first broke too, each taking a whole crack's energy.
- A break that grows needs a peak of load for each new element. The highest peak was read as the load, and the peaks are the mesh's.
- A ply also pulled sideways softened from under its strength.
- A broken ply kept a thousandth of its stiffness. That pulls across the open crack by its opening over the element's length: 80 MPa in each broken element at 0.2 mm, 175 at 0.1 mm and 300 at 0.05 mm, where the plate was pulled by 390. A crack held shut so needs more load the further it runs and the finer its mesh, where fracture mechanics says less: a 5 mm crack read 0.99 of fracture mechanics as it began and up to 1.38 of it 2 mm on.

The review of the correction found the other side of it: a pressed laminate whose matrix crushes round a hole or a slot read up to a third low. Two causes, each shown alone. A ply already crushed across its fibres cracks again at next to no load, and that one tooth was taken for the part giving way. And a step of the break was read only where the next element began right beside it; where the matrix crushes, the fibres go on breaking a little way off, so the last steps, with the largest loads, were left out.

**Options.**
- For the length: the area over the element's whole extent along the crack, rejected, since the extents of turned elements overlap and charge the crack up to twice; Oliver's length (1989), chosen, which counts a crack through turned elements once.
- For the climb: read the first peak instead of the largest load, rejected, since it hides a load that must fall and does not; let the last tooth leave a millionth of the stiffness, chosen. A hundred-thousandth and a ten-millionth give the same load to 0.01 %, and the repair's plies already keep a millionth (`ply_damage.RESIDUAL`).
- For the end of a run under loads: judge the fall by one tooth of any mode, rejected (above); follow every matrix tooth and end on a fibre's alone, rejected, since the matrix's long tail took up to three times the solves and moved no load read; end on a fibre's tooth, or once the load has fallen by the work of the last steps, chosen.
- For the same end under a support's moves: tried and not taken. The curve then climbed from 280 to 418 MPa on the one plate tried, where a second calculation gives 293 to 339 and then breaks. Which is right is not known, so a pull still ends as before, and may read low where its matrix crushes.
- For the matrix's teeth: 0.6 in place of 0.3 raises the pressed plate by 1.5 % and a pulled one by 5 %, towards the second calculation, for twice the solves. Not taken here.
- For a break that runs on into larger elements: a check that says so, planned and not built. The two cracks that asked for it read right once the open crack pulls nothing.

**Decision.** In `facet_softening`: `band_widths` gives every mode Oliver's length; a fibre mode's displacement is its stress over E1; `breaking_load` reads a growing break by the load that does the work of one step of it, wherever the next step begins, over the energy of all the fibres that began together and, where no next begins beside it, of one element of every end of the break that runs in it, whether or not they began together (`steps_over`), and a break that begins by itself, none begun before it within its softening length and no end begun before it still running, at the load it begins at; a fibre mode begins at 1.05 times its strength on the same fibres beside one that has begun; a fibre mode's teeth leave 0.8 of its stiffness each, and the last leaves a millionth. Under loads a run ends where a fibre's tooth, or the load by the work of the last steps (`fallen`), is under 0.8 of the largest. A pull whose force still falls after 300 solves is followed until it is under 0.8 of its largest and is not said to hang. A pull whose elements are too long for its fibres to soften in is solved on one finer mesh more, if that is expected to end within 480 s of the job's solve, and stopped at 600 s; both are said.

**Evidence.** `fea/tests/test_facet_softening.py`: a square turned 45 degrees takes the energy of the crack it carries; a centre crack is held to a line crack with a softening zone, worked apart from the solver, and as it runs each step is held to fracture mechanics for the crack as long as it then is. Of fracture mechanics the line crack is 0.976 at 5 mm and 0.994 at 20 mm. The code reads 0.967, 0.972 and 0.976 at 5 mm on elements of 0.2, 0.1 and 0.05 mm, and 0.991 and 0.995 at 20 mm on 0.2 and 0.1 mm; the steps in even elements lie within 0.8 % of fracture mechanics, where they climbed to 14 % over it. Twelve breaking loads of made-up plates with holes, notches and cut-outs, against an independent calculation of the break along drawn lines: eleven read from 8.4 % under to 0.9 % over, and one 3.2 % over. The code before read up to 22.9 % over on the same meshes. What the last tooth leaves moves none of the twelve: their loads are read before the break has run far.

**Consequences.** Breaking loads of parts with a hole, a notch or a cut-out fall. What is still known to be off:
- One mesh's load can be a few per cent off either way, and a finer mesh does not always bring it nearer. The first ply of a plate with two unlike slots 4 mm apart reads 1.6 % over on elements of 0.6 mm, 3.2 % over on 0.45 mm and 2.0 % under on 0.3 mm. That is more than the 3 % asked, on the unsafe side, at the middle size. Why that mesh reads highest is not known: elements beside one another on the same fibres soften together there, but with those held whole it reads higher still. Two loads of a plate whose slot stands beside a small hole read 4.0 and 8.4 % under, and one more of the two slots 3.2 % under. The causes are not known.
- The 1.05 beside a break is a chosen number. At 1.03 one of the loads tried falls by 1.3 %, and the others move by 0.5 % at most, as at 1.10.
- A break that has run on into elements more than twice as large reads up to 4.6 % over fracture mechanics there. In the cracks tried the load had fallen by then; in a part whose load still rises as its break grows it could be the load read.
- The same hole can read up to 0.4 % apart from one run to the next, where mirrored breaks tie. A pressed laminate whose matrix crushes reads further apart, since the mesher moves its nodes by a few hundredths of a millimetre when it draws a plate again. Those plates split along their fibres, and on rings of elements they read far too high (amendment 13).
- A pressed laminate pushed by a moving support reads lower than the code before.

**How we will know it was wrong.** A longer crack, or a finer mesh, reads a higher load; or a part's breaking load reads more than 3 % over an independent calculation.

## Amendment 13, 2026-12-27 (elements laid along the plies' fibres past a hole or a notch; not yet confirmed by the founder)

- Status: Proposed. It merges on the founder's word, with amendment 12.

**Context.** A ply loaded along its fibres splits along them from a hole's side, and the split sets free the strip behind the hole. An independent calculation, in which the split is a line that slides by its own law, puts pressed [0/90/90/0] plates with a hole at 100 to 200 MPa where the live code reads up to 43 % more (amendment 10). A crack band can only run where a row of elements lies along it, and rings of elements round a hole lie across its path. Laying the elements along the fibres was not enough by itself: 14 meshes of such rows read from 18 % under the calculation to 14 % over it. These plates break at the load at which the split starts beside the hole, and that load moved with four things about the mesh, one about the reading and one about the element, each shown alone by changing it between two meshes that disagreed:
- **Rows too high.** The split starts, and the fibres beside it break, at the stress of one element's middle. Rows 0.85 of the length a split softens over read 12 % more than low ones. Beside a small hole the height over the hole's radius counts as well, since the stress falls away from the edge within a small part of the radius.
- **Elements not as long as they are high.** The plies across the load share the split's shear, and their energy was charged over the element's length along their own crack. A row squeezed flat over the hole's top charged the split a third too little and read low.
- **A split that starts in the wrong row.** Two or three rows reach the strength within a few per cent of the load. The coarse matrix teeth took them together, and whichever lost most stiffness first kept the split. A row a twelfth of the radius lower needs a fifth more load.
- **The strip right over the hole was not laid.** Its centre of mass lies in the hole, so the mesher did not know whose wall it was and meshed it freely. Its skewed elements lay where the break starts.
- **A load held while the split runs was read at a tooth's peak.** The fibre breaks beside the hole come to rest and the split runs on at the load the plate holds. Each element of the split needs a peak of its own, and which peak was read is the mesh's: up to 5 % too much.

- **A split broken through that still held.** Our shell ties each node's turn about the normal to its element's own turn in the plane, by a hundredth of the laminate's shear stiffness averaged over every direction. That average is mostly the fibres' stiffness, so it did not fall when the plies split. A row of elements split through turns as its two sides slide, and its tie carried a load across it that grew with the slide over the row's height. The made-up plates hid it, since they give way as the split starts. Plates of IM7/8552 do not break then: one 100 by 50 mm with a hole of 5 mm read 461 MPa where the split runs through at 240. The code before this amendment has the same fault.
- **A run that was followed long after it was over.** Once the splits have run off, the load falls for good, and following the fall to the end took up to nine tenths of the solves.

**Options.**
- Halve the elements everywhere until the answer settles: rejected, since a mesh across the split's path settles on the wrong load.
- Put the split in as a line of its own, as the calculation does: rejected for now. It needs the split's path before the solve, and a law of its own for each pair of plies.
- Turn the elements along the fibres and let the band find the row: chosen.

**Decision.** `part_along` lays a flat wall's elements in rows along its plies' fibres, where a hole or a notch cuts fibres and every ply's fibres lie along or across one direction.
- Each tip, where a hole's or a notch's edge reaches furthest across the fibres, has one row whose middle lies at 0.975 of its radius, the height a split runs at with the least load.
- The rows beside a tip are at most 0.275 of the length a split of the plies softens over and at most 0.035 of the tip's radius high, but need be no lower than 0.1 of that length. The elements there are twice as long as high. Away from the tips they grow to the element size asked for, by 10 % each along the rows, where they stop at one and a half times that length or 12 times the lowest row's height, and by 15 % each across them. A line of the rows that would pass a corner of the wall's outline within a quarter of a strip is moved to the corner.
- The elements over a tip lie right over those of the line above it, and a piece whose centre of mass lies in a hole is found by its corners.
- A cracked element keeps of the tie of its nodes' turn what its laminate keeps of its least shear stiffness, on any mesh; beside a fold, where the tie is the joint's, it stays (`facet_shell.least_shear`).
- A split sheared along the rows takes the plies' energy per unit of split, whatever the elements' length (`facet_softening.Splits`).
- There the matrix softens in teeth of 0.6 in place of 0.3, taken together within 1 % in place of 3 %, and a split begins at 1.1 times its strength in the rows beside a tip that are not its own.
- A load held while the plies split and the fibre breaks begun are at rest is read by the work of the split's next step, over the energy of the matrix cracks that began last, and never over the load held; a step the run ends inside is not read (`facet_softening.split_load`).
- Rows are laid only where a ply is weaker across its fibres or in shear than half its fibres' strength, since no other ply splits.

- A step's equations are solved with the last factors of the stiffness and what its elements have changed by since (Woodbury's formula) in place of conjugate gradients, corrected to the same residual, and the freedoms no load reaches are left out (`facet_steps`). A run on such rows ends once the load that does the work of its last 100 steps, and the load now, are under 0.7 of the largest. In the hosted image CHOLMOD factors them, as it does a repair's (ADR-0141 amendment 9), and nothing else of a part's solve.
- A solve on such rows has 300 s of a job's 12 minutes; past that the part is solved in rings and the answer says so. A job that solves the part several times over, a sweep, a study of element sizes or of the mesh, keeps to rings and says so. A pull's further meshes are laid as its first one was, and share its time.

Where the elements cannot be laid so, the part is meshed in rings as before, and the answer says why, keeps the warning of amendment 10 and says that the part may carry less. That is so where the plies' fibres cross at other than a right angle, on a curved wall, where walls are bonded, where two holes ask for rows too near each other, where a hole is too large for rows so low, where the mesh would pass a solve's ceiling, and where the solve would run past its time. Where they are laid, the warning says 5 % only for the kinds of plate held against the calculation (`part_along.of_a_checked_kind`): a single flat wall with one hole, or two slots straight opposite; one support, and one even force on one edge, along the fibres and nothing else, until fibres are crushed; a stack that reads the same from both sides, with as much of it across the load as along it, up to 200 mm long, or with every ply along it, up to 100 mm. The review of 2026-12-28 found plates outside these told 5 %: one also pulled across, and a stack with four plies of five across the load, which its own calculation put 14 to 19 % lower. Every other laid part keeps the warning of amendment 10: a part pulled, pushed by a support that moves, loaded in a second way, longer, of another stack, with more holes, or that gives way by splitting alone. It is laid all the same, since that reads nearer than rings do. A part read at the load its first mode begins at says too that its break starts at one place, where it does; before, it said that the load had settled.

**Evidence.** Marks were set before the runs: no mesh over 1.03 of the independent calculation, whose split runs at the easiest height, and none under 0.87. Made-up plates 40 mm wide, pressed at an end:

| Plate, MPa by the calculation | In rings, 1.2 mm | Laid along the fibres, four meshes |
|---|---|---|
| Made-up ply, [0/90/90/0], hole of 8 mm, 60 mm long: 199.8 | 44 % over | 1.5 % under to 0.0 % |
| hole of 10 mm, 60 mm long: 179.6 | 36 % over | 1.7 to 5.3 % under |
| hole of 10 mm, 44 mm long: 167.6 | 22 % over | 0.9 to 3.7 % under |
| hole of 12 mm, 60 mm long: 164.5 | 33 % over | 1.1 to 4.0 % under |
| hole of 16 mm, 60 mm long: 141.0 | 19 % over | 2.3 to 5.4 % under |
| hole of 16 mm, 100 mm long: 156.9 | 36 % over | 2.2 to 7.3 % under |
| hole of 16 mm, 200 mm long: 160.1 | 38 % over | 0.1 to 6.6 % under |
| hole of 20 mm, 60 mm long: 120.1 | not run | 1.7 to 4.2 % under |
| hole of 24 mm, 60 mm long: 100.6 | 15 % over | 0.2 to 2.0 % under |
| two slots 5 mm deep, 60 mm long: 148.0 | 26 % over | 1.1 to 3.0 % under |
| Made-up ply, [0]4, hole of 10 mm, 60 mm long: 208.4 | 32 % over | 3.8 to 10.4 % under |
| [0]4, hole of 16 mm, 100 mm long: 176.1 | 10 % over | 5.2 to 7.0 % under |
| IM7/8552, [0/90/90/0], hole of 8 mm, 60 mm long: 191.4 | 58 % over | 0.3 to 2.1 % under |
| hole of 10 mm, 100 mm long: 182.6 | 56 % over | 0.4 to 1.3 % under |
| hole of 16 mm, 100 mm long: 153.0 | 38 % over | 3.9 to 4.2 % over |
| IM7/8552, [0]4, hole of 10 mm, 60 mm long: 205.1 | 57 % over | 0.6 to 2.3 % under |

The plate of IM7/8552 with a hole of 16 mm missed the mark of 1.03 on every mesh, so the warning says 5 %. A plate 150 by 100 mm of [0/90]4s with a hole of 25 mm, which gives way by splitting alone, reads 151.4 MPa where the calculation gives 148.5, and 245 in rings.

Pulled by loads, against marks of 0.87 to 1.05: the four plates of IM7/8552 read 3.8 % under to 1.5 % over on two meshes each. A plate 200 by 50 mm of [0]8 with a hole of 10 mm **missed**: 304.5 MPa where the calculation gives 244.8 (562 in rings). Its splits run first to the held end at about 220 MPa, and the answer is one late peak of elements 1.3 mm long far from the hole. Half as long they read 259.9, still over the mark, in more time than a job has. So a pull keeps the larger warning, and so does a long pressed plate with every ply along the load, which was not run.

Six of the made-up plates were used to find the causes; the other six, and the four of IM7/8552 before their calculation was read, were run once the rules stood. The meshes of a plate differ by 5 % and more in element size, and one has its hole moved by 0.3 mm. A plate with a hole and a very weak fin along it reads 178.4 MPa, the plate alone 174.4. `fea/tests/test_part_along.py` holds the rows, their heights and the refusals; `test_facet_softening.py` the reading of a held load; `test_part_progressive.py` a whole pressed plate against the calculation.

**Consequences.** On twelve parts an engineer might send, of IM7/8552 and 60 to 300 mm long, nine are laid along the fibres. Three are solved in rings and say why: one has plies at 45 degrees, one would take 28,960 elements where a solve takes 23,460, and one with two holes runs past its time. Held to two processors, as the hosted solver has, that last job took 700 s of the 720 s a job has while a solve on the rows had 360 s of it, so it has 300 s now. Not known: coupons with a hole, other materials than these two, a break beside one notch, two holes, a wall that joins another, and how fast the hosted machine is beside the one these times are from.

**How we will know it was wrong.** A coupon with a hole, pressed until it breaks, carries less than 0.97 of the load answered; or two meshes laid along the fibres disagree by more than 16 %, the width of the marks.

## Amendment 14, 2026-12-30 (a break is stopped by its work and never by the clock, and its mesh is the same at every run; not yet confirmed by the founder)

- Status: Proposed. It merges on the founder's word.

**Context.** The same part could answer two loads. A solve on elements laid along the fibres had 300 s of a job's 12 minutes (amendment 13), and past that the part was solved in rings. A plate 200 by 50 mm of [0]8 with a hole of 10 mm took about that long: 304.5 MPa on a quick machine, 562 to 571 on a busy one, with nothing changed but the minute it ran in. A pull's further meshes were started and stopped by the clock too (amendment 12), so that whether its largest force had settled could change. Measuring it showed a second cause. The mesher numbers and smooths a mesh in rings in an order that changes from process to process. It leaves a third of the nodes up to 3 millionths of a metre apart, which is nothing to a stress. Plies followed to failure crack in another order, though, and the load at which a plate 150 by 36 mm with a hole of 6 mm gave way moved by 3 %.

**Options.**
- A longer time: rejected. It moves the plate that has two answers and leaves it two.
- Laid along the fibres or not decided before the solve, by the number of elements: rejected. How many solves a break takes is not known before it is followed: 141 to 1,598 on ten plates of nearly one size.
- Both meshes always solved: rejected. It costs every job the rings' time for an answer that is not shown.
- The work counted as it is done, and the solve stopped at a set amount: chosen.
- For the rings, no smoothing at all: rejected, the least shape of an element fell from 0.68 to 0.26 of a square's. Numbering the nodes by where they lie and smoothing them in that order: chosen.

**Decision.**
- `facet_steps` counts what each solve takes: its elements, its plies read, the freedoms of each substitution, column and factorisation, and the cube of the equations at the changed freedoms. The shares were fitted to 13 runs. A unit is about a second of one processor with nothing beside it. No clock is read.
- A break followed on elements laid along the fibres is stopped once it has taken 330 units (`part_solve.ALONG_WORK`), looked at after every solve, and the part is then solved in rings and says so, as before.
- A pull starts a finer mesh only where it is expected to end within 430 units with the ones before it, and stops one at 500 (`part_settle.PULL_START_WORK`, `PULL_STOP_WORK`).
- The clock is a safety stop only. A part still being followed 640 s into its job (`part_job.FOLLOWED_S`) ends with no load: "The solve ran out of time before the part had broken, so it has no breaking load. Run it again, or with larger elements if it ends so twice". It is never solved another way for want of time, and such an outcome is not kept for an identical solve.
- The run's matrix arithmetic is held to one processor (`factoring.one_processor`). Two libraries each with a thread for every processor waited on one another: a substitution that takes 15 ms on one took 110 ms on two. It also leaves the sums in one order however many processors there are.
- The plies are read a column of one ply at a time (`facet_softening.read_plies`), the same operations in the same order, and the reactions are read from the product the correction already made. Without these no one limit would have let the plate above finish and left time for rings.
- A progressive analysis's mesh in rings is made without Gmsh's own smoothing, its nodes numbered by where they lie, moved by five passes of Gmsh's relocation in that order, and rounded to a nanometre (`part_solve._smoothed_in_order`). So is any wall that is not laid in rows beside one that is; the rows are left as they are laid. Every other analysis keeps its mesh.

**Evidence.** Marks were written before the runs. The plate of [0]8 took 225 s on one processor where it had taken 372 on two, and the largest, 200 by 100 mm with two holes and 22,400 elements, 275 where it had taken 479; the breaking loads are the same to eight figures. The plates took:

| Plate, IM7/8552 | Work, units | Load |
|---|---|---|
| 200 by 100 mm, [0/90/0/90]s, two holes of 8 mm, pulled | 284 | 210.8 MPa |
| 200 by 50 mm, [0]8, hole of 10 mm, pulled | 234 | 304.5 MPa |
| 150 by 36 mm, [0/90/0/90]s, hole of 6 mm, pulled | 200 | 222.7 MPa |
| the same, pulled by a support that moves | 171 | 8.48 kN |
| 120 by 60 mm, [0/90/0/90]s, hole of 12 mm, pulled by a support that moves | 126 | 21.6 kN |

So none lies within a tenth of 330, on either side. The two-hole plate went to rings before and read 342 to 346 MPa there. The rings of the same plate took 159 units.

The 48 meshes of amendment 13's table on which the elements lie along the fibres read the same as before, to the digit kept, and so do eight of IM7/8552.

Three of the plates above, the two-hole plate, the one of [0]8 and the one pulled by a support with a hole of 12 mm, were each run whole fifteen times: five with four free processors, five with two, and five with two that other work kept busy. Each gave one answer, the same in every number but the seconds, with the softening taking from 81 to 539 s. With the clock made to run three times too fast, five plates gave their same load and the two-hole plate ended out of time with none. The twelve ordinary plates took 35 to 332 s for the whole job on two free processors.

In rings the loads move once, to where they then stay:

| Plate in rings | Before, three runs | Now, every run |
|---|---|---|
| 150 by 36 mm, [0/45/-45/90]s, hole of 6 mm, pulled | 623.0 to 627.6 MPa | 628.0 MPa |
| 300 by 200 mm, [0/90]4s, hole of 30 mm, pressed | 276.1 to 286.7 MPa | 286.5 MPa |

A web 80 by 30 mm laid in rows with an alloy flange on its edge, which has a hole of its own and is meshed in rings, is the solver review's part: four meshes in six meshings, and 2.0877 to 2.0890 times its load. It now has one mesh and reads 2.1036, 0.7 % over. Five parts like it, pressed or of other materials, read within 0.02 % of before.

**Consequences.** "The same" is said of one build on one kind of processor. Another kind rounds another way: of 14 parts the solver review solved as an older processor would, 13 read the same and one 0.25 % off. A part in rings has no limit of work but the clock's: a plate with three small holes took 575 units, 231 s on two processors and 611 s on a crowded machine, so such a part can end out of time, which is why its message also names larger elements. A part's load can still differ where the inputs do, by a different element size or a hole moved by a hair, and between builds that change the mesher or a library. A part whose work lies within a few per cent of 330 could be laid by one build and not by the next; none that was run does. A plate in rings reads up to a few per cent from what it read before, inside what it moved by from run to run. What the limit does not mend is the load itself: the plate of [0]8 still reads 24 % over the independent calculation.

Three other places stop by the clock and are left as they are, written here so that they are not forgotten:
- A repair's plies followed at a load (`run_plies`, 540 s): a load still being tried when the time ends is not counted, so the load answered is the largest shown to be held. A slower machine can answer a lower one, never a higher one.
- A layup design (`part_design.BUDGET_S`, 600 s): a round that would end past it is not started, so a slower machine can answer an earlier round's layup.
- The buckling beside an answer (`part_beside.LIMIT_S`, 240 s): past it no other mesh is solved. The factor is then said to be "no more than" its value, or not known. The strength does not change.

**How we will know it was wrong.** One part, sent twice to one build, answers two loads more than 0.5 % apart; or parts an engineer sends end out of time.
