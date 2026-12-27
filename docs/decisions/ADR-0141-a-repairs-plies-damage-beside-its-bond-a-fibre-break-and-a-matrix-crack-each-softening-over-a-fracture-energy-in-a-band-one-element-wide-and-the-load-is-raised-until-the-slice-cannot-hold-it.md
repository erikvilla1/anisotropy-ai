# ADR-0141: A repair's plies damage beside its bond: a fibre break and a matrix crack, each softening over a fracture energy in a band one element wide, and the load is raised until the slice cannot hold it

- Status: Proposed; built 2026-11-24; the panel's end moves as one, the run is a job of the page on one mesh at a time, and the page, the report and the chat since amendment 1; the order in which it fails since amendment 2 (proposed); the panel without its repair carried alike since amendment 3 (proposed); a strip's width strain follows its damaged plies since amendment 4 (proposed); the patch starting to come off said beside the load since amendment 5 (proposed); a break begun at its most strained point and softened on its mean, one element wide, with what keeps the loads from being settled said, since amendment 6 (proposed); a break's start no longer following the load's step since amendment 8 (confirmed by the founder); its equations solved by CHOLMOD on the hosted image since amendment 9 (proposed); a thin or brittle bond's crack no longer held back by long elements since amendment 10 (proposed); a pushed repair refused, not carried as a pull, since amendment 11 (confirmed by the founder); a round repair narrows as its panel's plies crack since amendment 12 (confirmed by the founder), and is held to what its whole panel can carry across the hole since amendment 13 (confirmed by the founder); a low and a high load given where a value nobody measured decides it since amendment 14 (proposed); a load the repair breaks at over the middle of the hole says it may be too high since amendment 15 (the warning chosen by the founder), which a run made since amendment 16 no longer needs: from its first break across the fibres on it is carried in the whole slice (proposed)
- Date: 2026-11-24
- Decided by: Founder, 2026-11-24 ("ok start it", the plan's seventh slice, read as damage in the plies of the same plane slice as the sixth, with the three-dimensional model left for later) ; Founder, 2026-11-24 (chose "Softens over a fracture energy" on the card asking how a ply loses its stiffness once it reaches a strength) ; Founder, 2026-11-25 (chose "Run the chat check, then merge" on the card asking whether to merge the ply damage pull request; the choice named confirming amendment 1) | Drafted by: Claude Code ; Founder, 2026-12-10 (chose "A button: settle on three meshes" on the card asking how a break-set load is settled, amendment 7) ; Founder, 2026-12-25 (chose "Yes, fix both" on the card asking whether to fix two solver faults that made a repair's load read high, amendment 8) ; Founder, 2026-12-25 ("ok lets do it" to the plan to solve many problems at once, whose first step this is, on the condition that the answers match, amendment 9) ; Founder, 2026-12-26 ("Go" on the brief to stop thin glue repairs reading too strong, amendment 10)
- Related: [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0067](ADR-0067-we-build-on-open-source-solvers-our-kernel-stays-the-fast-path-for-flat-linear-laminates-and-new-physics-comes-from-calculix-under-our-composite-layer.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `fea/src/anisotropy_fea/ply_damage.py`, `fea/src/anisotropy_fea/repair_plies.py`
- Area: fea, engine
- Index: A repair's plies damage beside its bond: a fibre break and a matrix crack, each softening over a fracture energy in a band one element wide, and the load is raised until the slice cannot hold it (proposed; built 2026-11-24; the panel's end moves as one, the run as a job of the page, and the page, the report and the chat, amendment 1; the order in which it fails, amendment 2; the panel without its repair carried alike, amendment 3; a strip's width strain follows its cracked and yielding plies, amendment 4; the patch starting to come off said beside the load, amendment 5; a break begun at its most strained point, softened on its mean and one element wide, with what keeps the loads from being settled said, amendment 6; how far a load set by a break may still move, from three meshes, amendment 7; a break's start no longer following the load's step, amendment 8; its equations solved by CHOLMOD on the hosted image, two to four times faster, amendment 9; a thin or brittle bond's crack no longer held back by long elements, amendment 10; a pushed repair is refused, not carried as a pull, amendment 11; a round repair narrows as its panel's plies crack, the panel without its repair breaks as its first fibres do, and a laminate that is not balanced is refused, amendment 12; a round repair held to what its whole panel can carry across the hole, amendment 13; a low and a high load where a value nobody measured decides it, amendment 14; a load the repair breaks at over the middle of the hole says it may be too high, amendment 15; from its first break across the fibres on a repair is carried in the whole slice and not in its half, a stopped run is not settled as its mesh's load, and a turn works again only what has changed, amendment 16)

## Context

ADR-0140 follows a repair's bond until it lets go, with every ply elastic. For the example repair that run gives 1,339.8 N per mm of width, and the elastic slice of ADR-0132 has the first ply of the same repair reach a strength at 466.1 N/mm. So the example's answer is not the bond's: the plies decide, and nothing in the product can say what the repair carries once they begin to fail. The record of ADR-0140 says so and leaves it to the plan's seventh slice.

Two facts set the shape of the work. The slice is a plane of eight-node elements with a width strain in proportion to the load (ADR-0132), so a ply's damage must be stated in three dimensions and read in that plane. And a softening material, unlike a softening bond, has no length of its own: the energy a crack spends depends on how wide the band of elements it forms in is, so a band width must be chosen and defended, or a finer mesh moves every answer.

## Options considered

How a ply loses its stiffness once it reaches a strength (put to the founder on a card, 2026-11-24):

1. **It softens over a fracture energy (chosen; the founder's card).** Each crack has an energy per unit area, and the ply's stress falls to nothing over the strain that spends it. Four more numbers for a ply material. With a band width it is the only one of the three whose answer a finer mesh does not move.
2. **It drops to a fraction of its stiffness at once (a ply discount).** No new numbers, and what most laminate tools do. The fraction is arbitrary, the answer moves with the mesh, and a run would report a load that a finer mesh changes.
3. **It keeps its stress (a plateau).** Right for a ductile matrix in shear, wrong for a fibre break, and it never lets a ply fail.

Which cracks a ply has:

1. **Two: a break across the fibres and a crack along them, each with its own onset and energy (chosen).** The two Hashin modes, which is what a composite damage model in Abaqus or in Ansys holds; it separates what the fibres do from what the matrix does, and the matrix crack is the bond's own two-line law with the strain times the band width as the opening.
2. **One damage for the whole ply, from a failure index.** Cheaper, but a ply with its matrix cracked and its fibres whole is most of what happens in a laminate, and one damage cannot hold it.
3. **Four or more (the fibre and matrix modes split into tension and compression, with the shears apart).** More than the repair file's numbers can feed.

How wide the band a crack softens in is:

1. **One element, cut at the ply's angle (chosen).** The crack band of Bažant and Oh: the energy a crack spends per unit area is held fixed by setting the strain at which the stress reaches zero from the band's width, so the answer does not move with the mesh. The width across a fibre break is the element's length along the load times the cosine of the ply's angle, across a matrix crack times the sine.
2. **Half an element (one column of integration points).** Tried first, with each integration point damaging on its own: the energy spent came out twice over or half under the fracture energy, depending on which of an element's four points happened to soften. Rejected; an element now damages as one, from its mean strains.
3. **A length the engineer gives.** One more number, and no engineer has it.

How the load is carried past first softening:

1. **Hold a load and let the damage grow until it stops; then raise the load until the slice cannot hold it (chosen).** At each turn the slice is solved as an elastic body with the stiffness its damage leaves, and every element and pair then takes the damage of the strains found; the damage never falls. Where it stops the state is one the slice can rest in under that load, which is what a load-carrying answer means. The load it does not hold is found by halving, so the answer is a bracket, not a point.
2. **The path followed by the energy the damage spends, as ADR-0140 follows the bond.** Tried first, on the cross-ply strip that has an exact answer: dozens of plies reach their strength in the same step, the iterations pass back and forth between two states and never settle, and the step is cut until the path stalls. Nothing short of a different method got past first ply failure. ADR-0140's own run keeps this method, untouched.
3. **Steps of displacement with Newton's method.** Rejected for the bond already (ADR-0140), for the same reason.

## Decision

1. **A ply's two cracks.** In the ply's own axes (1 along the fibres, 2 across them in the ply, 3 through the thickness): a **fibre break**, whose plane's normal is 1, begins where E1 ε1 reaches the tensile strength F1t or −E1 ε1 the compressive F1c, and lowers the ply's stiffness along 1 and in the shears 12 and 13. A **matrix crack**, whose normal is 2, begins on the line (E2 ⟨ε2⟩ / F2t)² + (G12 γ12 / F6)² = 1 and lowers the stiffness along 2, while it is pulled open, and in the shears 12 and 23. A crack pressed shut carries the pressure with the whole stiffness. Damage only grows.
2. **The softening.** Each crack's stress falls in a straight line with the strain, the bond's law of ADR-0140 with the strain times the band's width as the opening and the slip, so that the crack spends its fracture energy per unit of its own area whatever the mesh. The damage enters the ply's compliance: each damaged term is divided by what is left of it, so a ply pulled along one axis alone carries that fraction of its elastic stress and the ply's stiffness stays one an elastic solid may have.
3. **The band.** One element wide, cut at the ply's angle: the element's length along the load times |cos θ| for a fibre break and |sin θ| for a matrix crack. An element damages as one, from its mean strains. A crack whose plane holds the load's direction cannot form in a slice along the load and is not followed: the matrix crack of a 0° ply, the fibre break of a 90° ply.
4. **The element's length.** A crack can soften only where its fracture energy is above the energy the ply holds when it reaches its strength, which bounds the band and so the element: 2 G E / X² for each of the four cracks of each material. The run takes two fifths of the smallest of those bounds, or the length asked for if that is shorter, and a model built with elements longer than the bound is refused in words (ADR-0003). Two fifths, not more: an element near its bound softens over almost no strain, and the load the slice holds then falls far below where a finer mesh puts it (the evidence below).
5. **The numbers.** Four new ones for a ply material in the repair file, beside the five strengths it may already state: `fibre_tension_energy`, `fibre_compression_energy`, `matrix_tension_energy` and `matrix_shear_energy`, in the unit system's force per length as the adhesive's two are. All four or none. The run is refused without them and without the strengths, and the engine says what is missing (`ply_needs`). The example repairs get round numbers of their own.
6. **The run.** The slice, the bond and the holds of ADR-0140, with the load on the panel's end alone: the stress the width strain makes is now the plies' own and moves with their damage. The load is raised from the first softening of anything, bond or ply, by 15 % at a time while the slice holds it, then halved in until the load held and the load not held are within half a percent of each other.
7. **The answer.** The load at which anything first softens and what it was; the largest load the slice holds and the smallest it does not, so the load it carries lies between them; what had failed at the largest load held, in plain words (how much of the bond is past its strength and how much carries nothing, and how many elements of which ply are broken across the fibres, crushed or cracked along them, with the worst one's place); and the levels of load held, with the end's movement. Every load reported comes with a mesh study beside it.
8. **The wording.** It is "the load the repair carries in this model", with the bracket and the mesh study's spread beside it, never the repair's strength: no test of a repair has been compared (ADR-0140's rule, kept).
9. **The checks.** (a) The law alone: its stress integrated over the strain, times the band's width, is its fracture energy. (b) A bar of one ply with a weak element breaks at exactly its strength, and that load does not move with the mesh. (c) A cross-ply strip: first ply failure is laminate theory's, and the last ply's load lies between two hand bounds. (d) The run with only the bond able to damage gives ADR-0140's own two loads. (e) The plies' forces add up to the load at every station of the largest load held. (f) A mesh study of each example.

Not decided here: a ply parting from its neighbour (delamination), a ply crushing across its fibres (F2c is not used), a saturation of matrix cracking, the width strain following the damage, and what the page, the chat and the report show.

## As built (2026-11-24)

Built as decided, in `fea/src/anisotropy_fea/ply_damage.py` (the two cracks, the band, the damaged compliance, the holder and the search for the largest load) and `fea/src/anisotropy_fea/repair_plies.py` (the repair's model, its run, its mesh study and its report; `python -m anisotropy_fea.repair_plies <repair file> --out <folder> [--meshes N]`). The engine reads the four fracture energies and says what a run still needs (`ply_needs`). The theory is `fea/docs/theory.md`, Section 13. The checks of item 9 are `fea/tests/test_ply_damage.py` (12) and `fea/tests/test_repair_plies.py` (9); with the bond's own 17 and the theory's markers, 42 pass in 3 min 39 s, and the engine's 901 pass.

What the decision left open, as built:

- **The load levels.** The first is the onset load itself, a thousandth under it. The search gives up after 60 levels; a slice that holds every load tried is refused in words rather than reported.
- **A load is not held** when the movement of the panel's end passes 50 times the elastic movement at that load, or when the damage is still growing after 400 turns. The answer says which.
- **Which cracks are pulled open** and which pairs of the bond are pressed together is found by solving again until it stops changing, as ADR-0140 does for a damaged bond.
- **The width strain** is the undamaged laminate's, in proportion to the load, and the load on the panel's end is the whole unit load. The stress the width strain makes is the plies' own and moves with their damage.
- **The report** holds the levels of load held with the end's movement, so a curve can be drawn, and the mesh study's rows when one was run.
- **Three changes to the bond's model reach this run** ([ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md) amendment 3): a bondline thicker than a ply is one bond through its whole thickness, a refusal states its numbers in the file's units, and the elastic slice is held to ADR-0140's far-field check before any load is raised, a check this run did not make before. The flush example passes it (off by 8 parts in 10^11) and softens first at the same 184.4 N/mm, so the run reported below stands.
- **The four energies ride through the page already**, because the flush example states them: `lib/repair-choices.json`, the API's stored answers and the saved-file fixture (`tests/fixtures/repair/example-saved.toml`) all carry them, and the page's writer keeps a key it does not itself offer. The page has no field for them and no button for this run yet; that is the next pull request.

**The example repair** (flush, four steps of 12.5 mm, bondline 0.1 mm; the ply energies are round numbers of our own: 80 N/mm for a fibre break either way, 0.3 N/mm for a matrix crack pulled open, 0.8 N/mm slid). The elements must be under 0.903 mm for the matrix crack slid along the fibres to soften, so the run takes 0.361 mm, a quarter of the elastic slice's 1.5625 mm: 6,322 elements, 489 pairs, 958 solves, 258 s on four cores.

- The first softening is the **bond**, at 184.4 N/mm on this run's mesh (ADR-0140's own run, on its mesh, has 184.0; its mesh study runs from 184.0 to 184.2).
- The slice **carries 1,208 N/mm and does not carry 1,213**. The mesh study, each row one run:

| Longest element, mm | Elements | Carries, N/mm | Does not carry, N/mm |
| --- | --- | --- | --- |
| 0.361 (the run's) | 6,322 | 1,208 | 1,213 |
| 0.289 | 7,458 | 1,212 | 1,217 |
| 0.231 | 9,008 | 1,217 | 1,223 |

  The three are within 0.8 %, still rising about 0.4 % as the mesh halves. Earlier meshes at four fifths of the bound gave 852 N/mm, 30 % below these, which is why the run now takes two fifths: 0.722 mm, 0.578, 0.462 and 0.370 gave 852, 1,186, 1,197 and 1,206 N/mm.
- At 1,208 N/mm, 16.5 mm of the 62.1 mm of bond is past its strength and none has parted; 4,570 of the 6,322 elements of ply are cracked along the fibres, 49 of them through, the worst in the laminate's fourth ply at 90°, 13.7 mm from the middle; and 13 elements are broken across the fibres, none through, the worst in the laminate's second ply at 0°, 34.1 mm from the middle. So what the slice runs out of is the plies, not the bond.
- **1,208 N/mm against ADR-0140's 1,339.8 N/mm for the bond alone**, and against the elastic slice's 466.1 N/mm for the first ply to reach a strength. The plies lower the load by a tenth below the bond's own, and the elastic first-ply load is a quarter of what the slice carries once the plies may soften. Both readings in the product stay as they are; this is the third.
- That 4,570 of 6,322 elements are cracked along the fibres is the panel's own far field cracking, which nothing here saturates: that count grows with the mesh, and only the load is held to the mesh study.

**No evidence yet**: the run's time on the hosted container (UNVERIFIED), the example of a patch bonded on top carried to its own load (only its bond-only check was run), and any comparison with a test of a repair.

## Why (evidence)

All of these were run on 2026-11-24 with the code of this record; the first four are the tests of item 9.

- **The law** (`ply_damage.softening`, the bond's own): driven through a rising strain at one point of a 0° ply, the stress peaks at the strength and the stress integrated over the strain, times the band's width, is 1.000009 of the fracture energy.
- **A bar of one ply**, 10 mm long, with one element 1 % weaker: the load at which it breaks is 1.00076 of that element's strength with 10, 20, 40 and 80 elements along the bar, for a 0° ply and for a 90° ply (1.00076 is the bracket's own half-width, 0.2 %). With the path method of ADR-0140, before it was set aside, the same bar spent 0.9965 to 1.0066 of the fracture energy over nine arrangements of mesh, angle and Poisson's ratio.
- **A cross-ply strip** [0/90/90/0] of a ply of round numbers, 0.2 mm plies, pulled along the 0° plies: first ply failure at 221.3 N/mm against laminate theory's 221.3 N/mm, written out fresh in the check and not taken from the engine. It then carries to 412.1 N/mm, with 413.9 not held, between the two hand bounds on the last ply failure: the whole laminate at the strain the 0° plies break at, 442.7 N/mm, and its 0° plies alone at that strain, 403.0 N/mm. The same strip of the library's IM7/8552 gives first ply failure 491.141 against laminate theory's 491.141 N/mm and carries to 1,028.5 N/mm, between its own bounds 1,023.4 and 1,035.0.
- **The ply rotation** this module uses gives the engine's own turned stiffness (`anisotropy_engine.repair.solid.turned_stiffness`) to 1.5 parts in 10^16 at 0, ±45, 90, 30 and −60 degrees.
- **The run with only the bond able to damage**, on the example of a patch bonded on top over a hole, where the bond is the only way across the hole and so the load at which it lets go is a load the slice cannot hold: ADR-0140's path method gives 873.21 N/mm, and this method holds 871.56 and does not hold 873.59, so that record's answer lies inside this one's bracket. The first softening agrees to ten digits (161.92553955738 against 161.92553955685 N/mm). The two methods share nothing past onset, so this is the strongest check of the new one.
- **On the flush example the two do not meet, and should not.** With its plies kept whole the slice holds 56,628 N/mm, forty times ADR-0140's 1,339.8. A flush repair leaves four plies running under the patch, so once the bond has parted the slice still carries, and ADR-0140's load there is the peak of a path, not a load the slice cannot hold. The two answers are not the same quantity for such a repair. (This was first written here as an agreement, wrongly, and the check above found it.)
- **Equilibrium** at the largest load held on the example repair: the plies' forces along the load add up to the load at every station within 1.3 parts in 10^11 (the run whose load and mesh study are above; an earlier run gave 3.9 parts in 10^12).
- **Why the path method was set aside**: on the cross-ply strip above, at 0.7 % past first ply failure, its iterations settle to a residual of 2 parts in 10^4 of the load and then alternate between two states for ever, 60 of 160 elements taking and losing their damage each turn; halving the correction did not break the cycle. The tangent itself is right: the change of the forces matches it to 5 parts in 10^8 by finite differences, and so do the slopes with the load factor and the width reaction.

UNVERIFIED, and said so wherever it is used: no comparison with a test of a repair, with a published repair study, or with Abaqus or Ansys (Abaqus's own composite damage is for plane-stress elements, not the solid elements of this slice, so it cannot check this run directly). The run's time on the hosted container is not measured.

## Consequences

- The repair gets a fourth answer: the load it carries with its bond and its plies both able to fail. For the example that is below the bond's own, which is the point of the slice.
- Four numbers more are asked of the engineer, and they are harder to find than the adhesive's two. A repair without them keeps its three earlier answers.
- The elements must be short enough for a crack to soften in them, and the fracture energies decide how short. With the example's round numbers that is 0.72 mm, half the elastic slice's own 1.5625 mm, so this run's mesh is always finer than the elastic one's and its model larger.
- The run is slower than the bond's: 258 s on four cores for the example at 6,322 elements, against 10 s for the bond, and a mesh study beside it is three times that. The route that serves it cannot be one the engineer waits on, as the bond's is; the run belongs in a job, as a coupon run does.
- Where the panel's far field itself cracks, the number of cracked elements grows with the mesh, because nothing in the model saturates matrix cracking. The mesh study is what says whether a load may be read, and a repair whose answer does not settle must be said to have none.
- The fea package now holds a damaging material beside its damaging bond. ADR-0140's path method stays for the bond alone, so there are two ways of carrying a load in one package, each with its own tests.

## How we will know it was wrong

- A load reported moves by more than 2 % between the mesh the run uses and a mesh with elements four fifths as long.
- A case with an exact answer is off by more than 2 %: the bar's break load, the strip's first ply failure, or the bond-only run against ADR-0140.
- A published repair test, when one is compared, lies outside the bracket the run gives by more than its own scatter.
- The run takes more than a few minutes on the hosted container for a repair an engineer would type.

## Amendment 1, 2026-11-25 (the panel's end moves as one; the run is a job of the page, one mesh at a time; the page, the report and the chat; confirmed by the founder, 2026-11-25)

**Context.** Two things. (a) A fault in the run as built. The load on the panel's end was put on as fixed forces, each ply's face given the stress that ply carries far from a repair while the laminate is whole (ADR-0140's `end_forces`, right for elastic plies). Once the 90° plies had cracked through, their share, about 3 % of the load, sat on nodes that only the residual stiffness of a broken element held. In the stored run of the example those five nodes had moved 0.68 to 1.49 m at 648 N/mm while the rest of the end had moved 1.07 mm, the end's movement the run reports (the mean over the end, weighted by the loads) read 35.2 mm at 648 N/mm against 0.93 mm at the level before, and the test for a load not held reads that movement. It was found on 2026-11-25, when the loads held were first drawn against the end's movement for the page. The mesh study could not see it, since every mesh has it, and the cross-ply strip of item 9 (c) had an elastic length at its loaded end, which hid it. (b) The record left open what the page, the report and the chat show, and its Consequences say the run is too slow for a route the engineer waits on.

**Options.** For the end: (1) the movements along the load of the end's nodes tied to one unknown, which takes the sum of their loads, so that each ply carries there what its stiffness, with its damage, gives it at that movement, as a grip does (chosen); (2) the fixed forces kept and an elastic strip put at the end, as the strip's test did: it hides the fault behind a length the engineer did not state; (3) the forces shared out again by the plies' damage at every turn: option 1 by a longer road; (4) the end moved by a stated amount and the load read back: a different search, when "the slice holds this load" is what the answer is defined by. For the page's run: (1) a job, started and then looked at, as a wing's check is (ADR-0119) (chosen); (2) a route the page waits on, as the bond's: four minutes is past what the page waits; (3) the mesh study inside the job: three runs, a quarter of an hour, past any time a job is given, so the page carries one mesh and a second, finer, run on request.

**Decision.**

1. **The end moves as one.** `Holder` takes the degrees of freedom that move together (`tied`), `RepairPliesModel.end` names them, and `run_plies` passes them. The theory's Section 13.3 says so.
2. **A job.** `POST /v1/repairs/plies` takes the description and `finer` (0 or 1) and answers 202 with a job; `GET /v1/repairs/plies/{id}` gives its state (queued, running, done, refused, stopped), its stage (the model built, the first softening held, the load raised, the largest load closed in on) and, done, the report. A run is given 540 s and 40,000 elements. A slice past the elements is refused before anything is solved, with what makes a smaller one. A run whose time comes first answers with the largest load it held by then and says that the time came first (`ended`: `closed`, `levels` or `time`); with no load found that it cannot hold, the load is a floor and is worded as one ("carries at least"). It counts as one of a sign-in's jobs for the day, as a coupon run does.
3. **One mesh at a time.** The job runs the run's own mesh, or with `finer` 1 the mesh a fifth finer, which is the mesh study's second row. The page says of a single run that it is one mesh, offers the second run, and then says how far the load moved between the two, with a caution above 2 %, this record's own mark. The three-mesh study stays the command's (`--meshes`).
4. **The report** gains what the page words: what first softened as data (`onset.crack`, `onset.place`), the counts at the largest load held (`at_held`), how the search ended (`ended`), and in each level the lengths of bond and the counts of elements.
5. **The page.** Four fracture energies for each ply material, typed or the library's, all or none. Under Solve and on the answer's card, "Carry the repair until it cannot hold the load", offered when the engine says the run needs nothing more (`ply_needs`), with what it needs when it does. The job is kept in the browser with the repair, looked at every two seconds, and goes on over a reload or a closed page. Done, the card says "it carries X in this model and not Y. Not the repair's strength.", and the details hold the model, the first softening, the two loads, what had failed, every load held as a table and as a curve against the end's movement, and the mesh. A change to the repair makes it a run of the repair as it was. The report prints the same as its own section, and the list of what the analysis is not gains a line for this run.
6. **The chat** answers "what is the largest load it carries" (by any of its names: maximum, ultimate, failure load, how much it takes) from the run, with the load it does not carry; "what had failed" and "which plies crack" from its counts; "do the fibres break" with a yes or a no; "does the bond fail before the plies" from what had failed at the largest load held; and a verdict still with none, the carried load listed with the others. "Carry the repair" starts the run, a run under way is said to be under way, and a repair that lacks what the run needs is told what and where. No model reads any of it (ADR-0136's patterns). A question of why goes to a new section of the reference page, "How the plies damage and what the load a repair carries means" (`engine/docs/references/bonded-repairs.md`, a draft awaiting the founder's review).
7. **The wording** is item 8's, kept everywhere: "carries X in this model", the load it does not carry beside it, never the repair's strength.

**Evidence.** All run on 2026-11-25 with this amendment's code.

- **The fault and the fix, in the stored runs of the example.** Before, the end's movement at the seventeen loads held ran 0.304, …, 0.932 mm and then 35.18, 40.47, …, 65.65 mm; with the end tied it runs 0.304, …, 0.932, 1.073, 1.241, …, 2.079 mm, never more than 4.3 % above the undamaged laminate's own at that load.
- **The loads did not move.** The largest load held and the smallest not held are the same to ten digits before and after (1,207.514 and 1,212.826 N/mm), at every one of the seventeen levels, and on all three meshes of the study (1,208, 1,212 and 1,217 N/mm; 0.82 % across them). The bond's softening length is the same at every level; the count of elements cracked through fell from 49 to 42 and one level's count of cracked elements by one. So the load the record reports stands, and what was wrong was the end's movement and a test for "not held" that would have misread it had the cracked plies' share or the residual stiffness been larger. Why the loads did not move is read, not proved: the share on the cracked plies is small and was passed to their neighbours within the end, far from the repair.
- **A hand answer for the tied end** (`test_a_strip_whose_end_moves_as_one_carries_what_its_plies_carry_at_the_fibres_strain`): a cross-ply strip with no elastic length at its end and Poisson's ratio zero carries, by hand, the 0° plies at their strength plus what the cracked 90° plies still hold at the strain the fibres break at, 414,737 N/m; the run holds within 2 parts in 10^5 of it.
- **The fault made to happen** (`test_the_panels_end_moves_as_one_so_a_ply_cracked_through_there_leaves_no_load_on_nothing`): on the tests' small repair, with the 90° plies' elements at the end cracked through by hand at half the load of first softening, a free end reads a movement 110 times the whole laminate's (a cracked ply's face has moved 3,553 times it) and the run calls the slice parted, which it is not; with the end tied every node of the end has moved 1.0044 times the whole laminate's and the load is held. On the example the same reading was 33 times, under the 50 at which a load is called not held, which is why its loads stood.
- **Coarser meshes, with the end tied**: elements of 0.722, 0.578 and 0.462 mm (0.8, 0.64 and 0.512 of the bound) give 852, 1,106 and 1,197 N/mm against 1,208 at the run's 0.361 mm, the first two ending with the damage still growing at the limit of 400 solves and not with the slice parted. So the 852 N/mm of this record's As built was not this fault, and item 4's two fifths stands. The 0.578 mm figure differs from the 1,186 N/mm written there, which was made with the earlier code; it is not a mesh the run uses.
- **The example's run** on the run's mesh: 953 solves, 238 s on four cores here; equilibrium within 8.2 parts in 10^12.
- **The page and the chat**: `tests/repair.test.ts`, `tests/repair-chat.test.ts`, the question bank (`tests/assistant-questions/repair.json`, seventeen questions more) and `tests/browser/repair.spec.ts` hold the words to the stored runs of the example on its own mesh and on the finer one (`tests/fixtures/repair/example-plies.json`, `example-plies-finer.json`, written by `scripts/repair-choices.py --plies`); `api/tests/test_repair_plies_api.py` holds the job.

**No evidence yet**: the run's time on the hosted container (UNVERIFIED; if the example does not finish in 540 s there, the page will say the time came first and give a floor), and everything this record already lists.

**The real-model check (2026-11-25, on the founder's card choice).** The Assistant check was run for the repair's bank on this branch (run 45674109890, $0.26 of a $1.00 budget). The seventeen questions this amendment adds are answered by the page's own patterns, so no model reads them and the run could not ask them; what it asked is the eight questions of the bank that a client's model reads through the MCP server, none of them new. Two hold, six are weak and none fails. Each weak one is the client's model leaving out a line the tool gives it (how a change is applied, which calculation a number is from) or adding one that was not asked; none touches a number. They are not changed here.

## Amendment 2, 2026-12-08 (the order in which the repair fails as its load is raised; proposed)

**Context.** A test of a repair coupon tells what failed first and what followed, not only the load the coupon carried. An engineer setting the model beside such a test compares that order. The run already passes each first as it raises the load, but it reported only the first softening and what had failed at the largest load held. The founder, 8 December 2026, on how reports show the product's values: "our reports should have the software getting the values".

**Options.**
1. Find each first's own load by solving again, as the first softening's is found. Rejected for now: each would be a search as long as the run, which already takes minutes, and the bracket between two loads held says the same to within the run's steps.
2. Give each first at the first load held at which it shows, with the load held before it. Chosen: it needs no solve, and the page says "between".
3. Leave the table of counts at every load held to say it. Rejected: the table says how many elements had failed, not which kind of damage came first or where.

**Decision.** The run gives the order of five firsts (`repair_plies.EVENTS`): the bond softens, a ply cracks along its fibres, the bond parts, a ply's fibres break, and a ply's fibres are crushed.
- The first softening is given at its own load and place. For a ply that is its element, now with whether its fibres are pulled or crushed (`PliesAnswer.onset_event`). For the bond it is the pair whose law's index is highest just under it (`PliesAnswer.onset_pair`).
- Every other first is given at the first load held at which it shows, with `after` the load held before it (not below the first softening). Its place is the element most damaged that way, or the bond's most damaged pair, or the bond's first parted pair.
- Each load held now keeps every pair's damage (`PliesState.bond`).
- A first that shows only at the load the slice does not hold is not given, since that load leaves no state that rests.
- The report carries the order (`failure_order`, report `order`). The page lists it under the plies' lines (`orderWords`), then the load not held and why.

**Evidence.**
- `fea/tests/test_repair_plies.py`, on the tests' small repair: its 90° ply cracks first, at the onset and the element the run gives, and the bond softens next, between two loads held.
- With a weaker bond, the bond softens first, at the pair its law reads highest, and that pair has softened by the next load held. The plies' crack and then a fibre break in tension follow.
- A bond parted by hand at the last load held is given there, at its first parted pair.
- Every first is shown at its load and at none before it.
- On the example repair the order is:
  - the bond softens at 208.0 N/mm, 37.34 mm from the middle, on the ledge of step 2;
  - the laminate's ply 5 (90°) cracks along its fibres between 274.8 and 316.0 N/mm, 24.96 mm from the middle;
  - the patch's ply 4 (45°) breaks across its fibres between 1,112 and 1,154 N/mm, 37.44 mm from the middle;
  - it holds 1,185 N/mm and comes apart under 1,190.

  No load moved: the stored runs were written again (`scripts/repair-choices.py --plies`) and differ only by the order.
- `tests/repair.test.ts` holds the page's words.

**How we will know it was wrong.** A test whose order is known, with the model's loads otherwise right, fails in another order than the one given. Or a first lies far from its bracket when found by solving again: then option 1 is built for it.

## Amendment 3, 2026-12-08 (the panel without its repair, carried alike; proposed)

**Context.** A repair is judged against the panel it mends: an engineer asks what share of the undamaged panel's load and stiffness the repair gives back, and a test of repaired coupons tests undamaged ones beside them. The run gave the repair's load alone. The share could only come from another feature's answer, on another model with other laws, so the two loads were not comparable.

**Options.**
1. Leave the undamaged panel to the laminate solver or the coupon page. Rejected: a linear first-ply answer is not what the run carries, which follows each ply's cracks and shear law until it cannot hold the load, and the share would compare two models.
2. Carry the same panel with no repair in the same run: the laminate's plies whole, with the repair's plies' laws, loads and reading. Chosen.
3. Carry it as an analysis of its own the engineer starts. Rejected for now: another control for what every repair asks, and the run is short (a slice of the laminate alone; about 30 s on the example, against minutes for the repair).

**Decision.**
- `unrepaired_regions` (engine) gives the laminate's plies whole from the middle to the panel's end. `build_bond_model` and `build_plies_model` take `unrepaired`: the slice of those rectangles, no bond and no pairs.
- A strip pulled evenly breaks across one section: its fibres (a woven ply's warp and weft) may break only in the middle column, where the half slice's band lies by symmetry (`PlyDamage.breaks`). Its cracks along the fibres and its shear may grow anywhere.
- It is held flat on its back face, a gripped strip too: a symmetric laminate with nothing bonded on does not bend under its pull, and the stiffening by the pull would hold the strip together after its fibres have broken through (seen: a broken [0/90]s strip held 1e7 N/m). An unsymmetric laminate gripped at its ends is refused for this run, and the repair is still carried.
- A gripped strip's gauge is read in both runs with the plies' own laws (`gauge_chord`): the load at which it reads each of ADR-0196's two strains, held from no damage; the chord modulus from them.
- The command's `--unrepaired` carries the panel first and gives the repair's run what is left of `--seconds`; the page's job always asks for it. The report gains `unrepaired` (its loads, first softening, the load at which its fibres first break, its gauge modulus, and the repair's load and modulus as shares) and `load.chord`; the headline adds the share; the page adds one line. A panel that cannot be carried is said in `unrepaired_not_carried`, and the repair's run goes on.

**Evidence.**
- `fea/tests/test_repair_plies.py::test_the_panel_without_its_repair_first_cracks_and_reads_its_gauge_as_laminate_theory_does` (held flat, and gripped with a gauge): on a [0/90]s strip the first softening equals the laminate solver's first ply failure by maximum strain (limits from the strengths) and the gauge's chord modulus equals laminate theory's, both within 1e-6 (measured 3e-14 and 8e-14); its fibres break only in the middle column and the strip parts. `::test_an_unsymmetric_laminate_gripped_at_its_ends_is_not_carried_without_its_repair`; `::test_the_report_gives_the_repairs_load_and_modulus_as_shares_of_the_panels_without_it` (the command and the report).
- `engine/tests/test_patch_repair.py::test_the_panel_without_its_repair_is_the_laminates_plies_whole_from_the_middle_to_the_panels_end` (flush and external); `api/tests/test_repair_plies_api.py` (the job asks for it); `tests/repair.test.ts` (the page's line).
- The flush example, held flat: the panel without its repair first cracks at 623.7 N/mm, its 0° fibres first break at 1,441 N/mm, and it holds 1,617 and not 1,624 N/mm (3,328 elements, 19 s); a mesh a fifth finer holds 1,651 (2.1 % higher), the first fibre break unchanged. The repair carries about 73 % of it. Without the middle-column rule the fibres broke a little along the whole strip at once and it held 1,688.

**How we will know it was wrong.** Undamaged coupons tested beside repaired ones break well outside the scatter of the load this run gives for the panel while the repaired ones fall within theirs; or the panel's load moves with the mesh by more than the repair's does.

## Amendment 4, 2026-12-08 (a strip's strain across the width follows its cracked and yielding plies; a hold's turns and a closing crack's flip; proposed)

**Context.** The run held the strain across the width at the undamaged laminate's whatever the plies' damage: the far field's for a round repair, each station's own for a strip (ADR-0132 amendment 3), both scaled with the load. A round repair sits in a wide panel whose undamaged plies round it hold its width, so that is right there. A strip, and the panel without its repair (amendment 3), are free across their width: as a ±45° ply yields in shear (ADR-0203) or a ply cracks, the strip narrows more under the same pull, and holding it at the elastic width strain forced the plies to a shear strain they would not reach. On a strip of ±45° plies alone, pulled past yield, the plies read 0.37 of the shear strain their own law gives at a shear stress of 184 MPa: the run did not return its own stated law.

**Options.**
1. Keep the undamaged width strain and state it as a limit. Rejected: on a free strip it contradicts the plies' own law, the very thing the run says it follows.
2. Solve the width strain as a further unknown in the slice's solve. Rejected for now: a new unknown per station in every solve, and the station's balance across the width is already exact by hand.
3. Each station's width strain follows its own stack with its damage: with $`a_{ij}`$ the sums over the station's elements of each element's stiffness free through its thickness, times its height, and $`p_i`$ those of the stress its plastic shear strain takes out, $`a_{11}\varepsilon_x + a_{12}\varepsilon_y = N + p_x`$ and $`a_{12}\varepsilon_x + a_{22}\varepsilon_y = p_y`$ (the in-plane shear held at none, as a balanced laminate's); added to the undamaged width strain as the change the damage makes, so that with no damage it is exactly the width strain the run had. Chosen.

**Decision.**
- `PlyDamage` takes each element's station and height (`stations`, `heights`); with them `width_now` gives each element's width strain at a load factor and a damage, found each turn of a hold, in the strains it damages by, in the load of each solve and in the forces read back.
- `build_plies_model` gives them for a strip and for the panel without its repair. A round repair keeps the far field's width strain, held by the panel round it.
- The bond run, the hand calculation and the elastic solve are unchanged: their plies stay elastic.
- A hold is given never fewer than 1,000 turns (400 before; ADR-0200's one turn a pair stands). Plies that yield in shear move a hold's fixed point more slowly, and a hold cut off with the run's time left is no finding about its load. The page's 540 s still bounds the whole run.
- A crack at the point of closing may open under one way and close under the other, turn after turn, while nothing grows. Where the ways come back to those of two turns before, the damage grows under neither and the movement under the load is the same in both within 1 % (`FLIP_TOLERANCE`), the hold ends held, keeping the ways its answer was solved with (`Held.pulled`, so the forces read back are that state's). The run counts such holds (`flipped_holds` in the report's model) and the page says how many. Where the two states differ by more, the hold turns on until its turns run out, and the run says "at least" as for any hold that does not settle.

**Evidence.**
- `fea/tests/test_repair_plies.py::test_a_strip_of_plies_at_45_degrees_alone_pulled_returns_the_plies_shear_law`: a [+45/−45]s strip with a made-up yield law (no softening) is held at loads along the elastic line and past yield; at each held state the plies' shear stress and shear strain fall on the stated law within 1e-4, the plastic part more than a tenth of the strain. Before the change the same strip read 0.37 of the law's shear strain at 184 MPa.
- `::test_a_strip_of_plies_at_0_90_and_45_degrees_follows_laminate_theory_with_the_45s_secant_stiffness`: a [0/45/−45/90]s strip with the same law, held before any crack, matches a hand laminate calculation with each 45° ply's secant shear modulus at its held shear stress within 1e-6.
- Both checks repeated on the strip gripped at its ends (`build_plies_model(..., hold="ends")`, for checks only: the run holds the panel without its repair flat): the ±45° strip returns the law and the mixed strip laminate theory within a part of the order of the strain (measured 1.7e-4 to 1.5e-3, and 0.92 of the strain), which is the stiffening by the pull acting on the stretch as a large-rotation solve's does (ADR-0195), present before any ply yields.
- `::test_a_hold_whose_crack_flips_open_and_closed_with_nothing_growing_ends_held_and_is_counted`: one element's way turned over every turn under a load the slice holds ends held after two solves and is counted; with no tolerance it turns until its turns run out.
- Small public strips of the tests' laminate with a made-up yield law, a flush strip repair in each, held flat and gripped: with 400 turns a [±45/0/90]s strip's last hold ran out of turns (420 and 890 turns needed, width held and followed), and gripped, with the width followed, one hold's crack flipped open and closed for 3,000 turns; with 1,000 turns and the flip's end every run closes, the slice coming apart. Width followed and width held then give 1,168 and 1,173, 1,195 and 1,200, 1,284 and 1,289 N/mm, and the gripped [±45/0/90]s strip 1,439 and 1,579 N/mm (9 %), one of its holds ending on a flip and one running out of turns on a flip whose two states differ by more than 1 % (with no tolerance on the flip it read 1,505). Why that strip gripped moves so much more than held flat is not shown; a likely reading, UNVERIFIED, is that the patch's strip makes each station's stack unsymmetric, so the width the damage leaves bends the strip between its grips, which held flat it cannot.
- The repair suites (`test_repair_plies.py`, `test_repair_gauge.py`, `test_ply_damage.py`, `test_repair_grips.py`, `test_repair_files.py`, `test_repair_page.py`, `test_theory_markers.py`) pass: a ply with no shear law, before cracking, keeps its width strain exactly.

**How we will know it was wrong.** A strip's width strain measured on a test coupon (a transverse gauge) departs from what the run gives after its plies yield by more than the scatter, or the load a strip holds moves with the mesh more than with the width held.

## Amendment 5, 2026-12-08 (the patch starting to come off, said beside the load the slice carries; proposed)

**Context.** For a repair the load at which its patch starts to come off is the one an engineer designs to; the load the slice carries at the end may be what the panel carries at its cut once the patch is off. The run listed the bond's first parting among the order's firsts (amendment 2) but its headline gave only the last load, and nothing said when that load was no longer the repair's.

**Options.**
1. Leave it to the order's list. Rejected: the headline and the card are what an engineer reads, and the parting sat in a list of six lines.
2. Say it beside the load: where the bond first parts before the largest load held, the loads it lies between and the length of bond parted at the end against the whole; where all of it has parted, that the last load is the panel's at its cut with the patch off, not the repair's. Chosen.
3. Stop the run at the bond's first parting. Rejected: the load the slice carries past it is still a finding, and a test runs on until the coupon breaks.

**Decision.** `patch_off_words` (fea) and `patchOffWords` (page) give the sentence; the headline adds it, and the page adds it after the order's lines. Nothing is solved again; the loads are the order's and the lengths the levels'.

**Evidence.** `fea/tests/test_repair_plies.py::test_the_patch_starting_to_come_off_is_said_with_its_load_and_the_bond_parted_at_the_end`; `tests/repair.test.ts` (the order's lines and the sentence, part parted and all parted; nothing on the example, whose bond never parts first).

**How we will know it was wrong.** An engineer reads the patch's coming off as the repair's strength, or a run whose bond parts first reads its last load as the repair's.


## Amendment 6, 2026-12-09 (a break begins at its most strained point, softens on its mean over the whole energy, one element wide; what keeps the loads from being settled is said; proposed)

**Context.** A constructed check put a sharp centre cut in a plate of one 0° ply, its fibre break carrying an energy, against fracture mechanics (Feddersen's width factor). The run read the cut's running load 1.60 and 1.52 times the closed form on two meshes (elements 0.5 and 0.25 of the length $E G/X^2$), unsafe and falling with the mesh. Two causes: both columns beside the tip softened, spending the energy twice; and the tip touches those elements only at a corner, so their mean strain reads it low. The same cut made as a broken column of elements read 1.089 and 1.032. A warning that the loads were being corrected went on the live page first (PR #554, the founder's card "Add the warning now", 2026-12-09).

**Options.**
1. One band alone (a break one element wide along the load). Kept, but alone it read 1.53 and 1.35: the corner under-read stays.
2. Damage and stress driven from the most strained integration point. Rejected: 1.04 on the coarse mesh but 0.91 on the finer, because the element softens on a strain its stress does not follow and spends less than the energy, the less as the mesh is refined.
3. Begin at the most strained point, soften on the mean along a line that spends exactly the energy over the band whatever the onset (chosen). With the onset at $s$ of the strain at the strength, the stress falls from $sX$ at $r = s$ to nothing at $r = m/s$; with $s = 1$, an even field, it is the earlier law to rounding.
4. A tuned factor on the element's strain. Rejected: no reason beyond matching the check.

**Decision.** Option 3 with option 1 for the fibres' and a woven ply's weft's breaks (`PlyDamage.damage_and_onsets`, `PlyDamage.one_band`): of neighbours along the load that would begin at one turn only the most strained begins, and none begins touching, in a column beside it, an element of its own ply already softening or broken that way (beside it, above or below those, or beside the one above or below it), so a band neither doubles nor wanders; a break in another ply is free, and a break reaches the next ply only where that ply's own strength is reached. A matrix crack is read at the mean and not yet held to one band. Because a break's onset at a sharp corner falls with the mesh without a limit, the run never gives the load a break begins at (`known` false in the report's onset and order); it says where, and that the load is not known from this model. Because a break's load comes down to its value only as the mesh is refined, a run where a break had begun by the largest load held gives that load as what this mesh gives, which may read high, with the largest element-over-length ratio where the break ran (`unsettled`: `break_set`, `break_band_ratio`); matrix cracks softening side by side and a break run into much larger elements are said too. The words read the same on the page, the card, the chat, the report and the headline. The warning of #554 is removed in the same change.

**Evidence.** Centre-cut matrix, running load over the closed form (Feddersen's width factor; a constructed plate, kept outside the repository), elements 0.5, 0.25, 0.125 and 0.0625 of the length $EG/X^2$: cut made by twin nodes, 2a = 20 mm, 1.247, 1.110, 1.053, and with the band held to one column 1.019 to 1.024 at 0.0625 (before that rule the band branched into five columns at 0.0625 and spent about 9 % more than the energy); the same cut made as a broken column of elements 1.030, 0.988, 0.982, 0.986. 2a = 40 mm reads 1.263, 1.124, 1.069 and 2a = 80 mm 1.265, 1.129: about 1.5 % more than 2a = 20 on every mesh, the direction of a size effect, so the twin-node series is not yet shown to meet the broken column's; a run at elements 1/32 of the length decides it. Every fully broken element spends the energy to 1e-11. An even field holds the same loads as before to ten figures. The first break's load falls by $\sqrt 2$ each time the mesh is halved (singular). The live example (with the hold fix of #588 on both sides): largest load held 1,185 to 1,169 N/mm, not held 1,190 to 1,174 (1,193 to 1,173 on the mesh a step finer, which now moves 0.3 % against 0.74 %); the bond's first softening and the first matrix crack unchanged; the first fibre break, between 1,154 and 1,174 before, now begun by 966.8 in patch ply 4 with its load not known. Tests: `fea/tests/test_ply_damage.py` (a break one element wide and not wandering, two plies breaking apart, driven from its most strained point), `fea/tests/test_repair_plies.py` (the settled flags and words), `tests/repair.test.ts`, `tests/repair-chat.test.ts`.

**How we will know it was wrong.** The centre cut on a finer mesh moves away from the closed form, a cut of another length or in another ply angle converges elsewhere, or a test's breaking load falls inside what the run gives as settled on three meshes while the run read it high.

## Amendment 7, 2026-12-10 (how far a load set by a break may still move, from three meshes; proposed)

**Context.** Amendment 6 gives a load set by a break only as what one mesh gives, since one mesh cannot say how far it may still move. The benchmark thread asked for a three-mesh settle estimate on the breaking load, proved on the centre-cut matrix before it is used.

**Options.**
1. The study's spread alone, as now. Rejected: the spread of two or three meshes says how far the load moved, not how far it may still move.
2. The grid convergence index of the coupon's hole study, with the order the meshes show and the coupon's safety rules (chosen). A load at a sharp corner has no formal order, so the order is held between 0.5 and 2 with a factor of safety of 3, as for a quantity with none (ADR-0030 amendment 16).
3. Richardson extrapolation to a value. Rejected: it gives a number on the unsafe side wherever the order is misread, and the twin-node series' order falls from 1.27 to 0.86.

**Decision.** Option 2 (`repair_plies.study_estimate`): a study of three or more meshes carries `estimate` (`left`, the share of the load that may still move, never below the bracket the load was found within; `settled` under 0.5 %), and the headline says it after the spread, or that the meshes do not say. How the page offers a three-mesh run is the founder's choice: "A button: settle on three meshes" (card, 2026-12-10), over settling every break-set load by itself or not offering it now.

**Evidence.** Constructed centre cut (kept outside the repository), load over fracture mechanics, elements halved each time: cut made by twin nodes 1.247, 1.110, 1.053: index 11.6 %, left 6.9 %; 1.110, 1.053, 1.0215: index 11.4 %, left 3.7 %; a cut twice as long 1.263, 1.124, 1.069: 10.1 %, left 8.5 %; the cut made as a broken column 1.030, 0.988, 0.982: 0.6 %, left 0.3 %; a third model's 1.058, 1.041, 1.013, whose steps grow: not known. Every series that closes is bounded. The twin-node cut on a mesh twice as fine again (elements 1/32 of the length, 2026-12-10) runs between 1.0025 and 1.0069, spending the energy times the broken length to seven figures: the series 1.053, 1.0215, 1.0047 closes at order 0.91 toward 0.9855, where the broken column settles at 0.985 to 0.986, so the two ways of making the cut meet within 0.2 % (amendment 6's open point), and the index on those three, 5.7 %, bounds it. Test: `fea/tests/test_repair_plies.py::test_a_study_says_how_far_its_load_may_still_move`.

**As built (2026-12-10).** A run joins the same repair's coarser runs as the last of a study (`repair_plies.with_earlier`, `--earlier FILE`: each run's units, model, load and how it ended; refused in other units or on a mesh not coarser). `POST /v1/repairs/plies` takes `settles`, the requester's own done runs of the same repair on its own mesh and one step finer, with `finer` 2 (`main._settles`; anything else is refused with `SETTLES_NOT_RUNS`). On the page, where a break set the load (`unsettled.break_set`), the Solve step offers "Settle on three meshes" (`repair-context.settlePlies`): it carries the repair one step finer first when no such run is done, then two steps finer with the two runs named, and says the load on each mesh and how much of it may still move (`settleWords`); the details, the report and the chat say it after the finer mesh's line, and an MCP client reads the estimate as a percentage. Tests: `fea/tests/test_repair_plies.py::test_a_run_joins_its_coarser_runs_as_the_last_of_a_study`, `api/tests/test_repair_plies_api.py::test_a_third_run_settles_the_load_with_the_two_coarser_runs_of_the_same_repair`, `tests/repair.test.ts`, `tests/browser/repair.spec.ts` (the stored third run of the example, `tests/fixtures/repair/example-plies-settle.json`, written by `scripts/repair-choices.py --settle`).


## Amendment 8, 2026-12-25 (a break begins at the mean strain its most strained point reached the strength at, whatever the load's step; confirmed by the founder)

**Context.** Amendment 6 begins a break in an element when its most strained point reaches the strength, and softens it from the element's mean strain then, $s$ of the strain at the strength. The run took $s$ from the strains of the load at which it found the break. The load is raised by 15 % at a time, so that load is up to 15 % past the one at which the point reached its strength, and $s$ was up to that much too high: the element began to soften from too large a stress. The load a break sets then depended on the step, and read high, the unsafe side.

**Options.**
1. A shorter step. Rejected: the error goes only as fast as the step, and each step costs a hold.
2. Solve for the load at which each break begins. Rejected: many elements begin in one hold, some because of another's break and not of the load, so there is no one load to solve for.
3. Take $s$ as the mean strain over the most strained point's, both at the load found (chosen). It is what the mean was when that point was at the strength, the element strained in the same shape. It is exact where the strains grow with the load, and with an even field it is 1, as before.

**Decision.** Option 3 (`PlyDamage.damage_and_onsets`). Nothing else of the law changes: the element still spends the break's energy over its band whatever $s$ is.

**Evidence.**
- `fea/tests/test_ply_damage.py`, worked by hand: a bar one element thick, pulled and bent at once, can carry no more than the load at which its most strained point reaches the strength. The run finds that load within 0.3 % with steps of 2, 5, 15 and 40 %. Before, it held 1.9, 4.9, 14.9 and 19.9 % more.
- The same file: an element's break found 0.1, 5 and 15 % past the strength begins at one and the same mean strain.
- A centre cut in one 0° ply against fracture mechanics (amendment 6's check, kept outside the repository, elements half the length $EG/X^2$): the running load over the closed form was 1.244 with steps of 15 % and 1.225 with 3 %; it is 1.228 with 15 %.
- The example repair, held flat, on three meshes each a fifth finer: 1,164, 1,178 and 1,189 N/mm, where it gave 1,169, 1,173 and 1,179. The study's words change with them: about 11 % of the load on the finest may still move (amendment 7's index), where the meshes did not say.

**What is left.** The change can move a repair's load either way: a break that begins lower spends the same energy, so its stress falls over a longer strain, and a repair with more than one path for its load can end a little higher. And where a ply is strained evenly over many elements, breaks begin in every second or third of them, since amendment 6's one band keeps two neighbours from both beginning, and which of them begin depends on the step (seen in the case with 45° plies below). On the small repairs of the tests, meshed coarsely so that they run in seconds, steps of 15 and 5 % give 462.2 and 461.5 N/mm (cross-ply), 645.9 and 651.1 (with 45° plies) and 335.8 and 331.5 (the cross-ply one made a strip and gripped): up to 1.3 %, either way. The example repair gives 1,164 and 1,161 N/mm.

**How we will know it was wrong.** The bar's load, or the centre cut's, moves with the step again; or a repair's load goes the same way each time the step is shortened, by more than its meshes move it.

## Amendment 9, 2026-12-25 (a repair's equations are solved by CHOLMOD, which keeps its order from one turn to the next; proposed)

**Context.** Carrying a repair to failure solves the slice's equations hundreds of times, once for each turn of the damage: the external patch example 730 times. SuperLU takes the factors anew each time and was most of the run, two minutes and more on a mesh fit to report. The founder asked for many problems to be solved side by side, which is as fast as its slowest solve. ADR-0073 amendment 3 had put CHOLMOD behind a switch for the shell, off everywhere since the hosted image did not hold it, and left this run with its own factors.

**Options.**
1. Leave SuperLU and run more solvers. Rejected as the only step: a repair's wait stays what it is, and each solve costs the same.
2. CHOLMOD anew at each turn. Rejected: half of its time goes in finding the order of elimination, which hangs on where the entries sit and not on their size.
3. CHOLMOD with the order found once (chosen). The terms of the bondline's turn and of the pull's stiffening (ADR-0195) were added to the matrix after it was formed, so its places changed with the load and the cracks. They now have their own places from the start, zero where they are not at work, and every matrix of a run has the same places.
4. Factors changed only where the damage moved (low-rank updates). Left: more code than the gain is worth while a turn takes 30 ms.

**Decision.** Option 3. `factoring.SamePlaces` solves one matrix after another whose entries sit in the same places. A slice with softened plies can press past what it can rest in, and its matrix is then not positive definite, which Cholesky's factors need. So CHOLMOD's answer is put back into the equations and kept only where they hold to 1e-8 of the largest load; where they do not, or the factors do not exist, SuperLU answers with the settings it had. `ANISOTROPY_REPAIR_FACTOR=cholmod` asks for it for a repair's runs alone and is set in the hosted image (`Dockerfile`, which builds the package from source at the locked version and checksum, with OpenBLAS inside the wheel, so that CalculiX keeps the BLAS it had, and stops if it does not load). `ANISOTROPY_FACTOR` stays unset: a part's solve is as it was. With neither set, as on a laptop, SuperLU answers.

Where elements are level with each other to a part in 10⁹, as two mirrored plies in an even strain are, the first of them is now the one named (`repair_plies._first_of_most`). Before, the last digits of the solve chose, and those differ from one library to the other.

**Evidence.** MEASURED. Whole runs in a cloud container of 4 cores, one thread each and four at a time, SuperLU as it was against this amendment:

| Run | Elements | Turns | SuperLU as it was | Now | Times faster | Load, N/mm |
| --- | --- | --- | --- | --- | --- | --- |
| Stepped patch example | 6,322 | 1,128 | 428.9 s | 142.3 s | 3.0 | 1,163.94 |
| External patch example, its plies' energies stated | 4,360 | 730 | 144.5 s | 52.9 s | 2.7 | 864.43 |
| Covered patch | 675 | 866 | 41.9 s | 11.0 s | 3.8 | 465.64 |
| Strip gripped at its ends, with a gauge | 440 | 2,079 | 103.5 s | 37.4 s | 2.8 | 335.84 |
| With 45° plies | 440 | 621 | 18.4 s | 7.1 s | 2.6 | 645.93 |
| With 45° plies that yield in shear | 440 | 674 | 24.4 s | 8.9 s | 2.8 | 646.83 |
| Covered patch whose plies part | 675 | 1,194 | 36.6 s | 17.4 s | 2.1 | 462.87 |
| Weak adhesive | 440 | 1,092 | 31.5 s | 14.9 s | 2.1 | 458.46 |
| Small patch | 440 | 1,111 | 32.6 s | 20.1 s | 1.6 | 462.21 |

Each run's report was compared value by value: every load is the same to a part in 10⁹ and every word is the same. The panel's movement at a load tried differs by up to 6 in 100,000 in the two runs with 45° plies, whose turns flip a crack open and closed at the point of closing; elsewhere by under 4 in 10 million. SuperLU answered none to three of each run's turns. One matrix of the external patch example: 117 ms by SuperLU, 56 ms by CHOLMOD anew, 29 ms with its order kept (51 ms with Ubuntu's reference BLAS in place of OpenBLAS). With this code and the switch off, the runs give the same loads too, 1.2 to 2.1 times faster than before, from matrices formed with less work. Tests: `fea/tests/test_factoring.py` (the two libraries' answers over a row of matrices, a matrix that is not positive definite, an answer whose equations do not hold), `fea/tests/test_repair_grips.py::test_the_plies_runs_matrix_holds_the_bondlines_turn_and_the_pulls_stiffening_in_the_same_places`, `fea/tests/test_repair_plies.py::test_of_elements_level_with_each_other_the_first_is_named`, and the repair tests run whole with each library.

**Consequences.** A repair's wait on the site falls to about half or less, and its loads move in their ninth figure at most. The image grows by about 60 MB, and its build takes about three minutes more when that layer is not kept. The bond's own run (ADR-0140) keeps SuperLU: it is short.

**How we will know it was wrong.** A repair's load read with the two libraries parts by more than round-off; SuperLU answers most turns of some repair, which then gains nothing; or the package no longer builds against a new SuiteSparse or Python.

## Amendment 10, 2026-12-26 (a thin or brittle bond's crack runs through long elements at a lowered strength and its own energy; proposed)

**Context.** The run took its longest element from the plies' cracks alone (`SHORTEN`). A bond's crack softens over a length of its own, and a thin or brittle bond over a fraction of a millimetre. In a longer element the crack stopped at the element's edge, held by the mesh, and the slice was said to hold more than it does: on the unsafe side and with no warning of it. On two made-up strip patches with a bondline of 0.006 in the run gave 2,638 and 2,427 lbf/in on its own mesh, where the bond followed alone (ADR-0140) lets go at 1,984 and 1,133. The founder asked for elements short enough for the crack to keep running where the glue needs them, and for a load that still moves with the mesh to be said so.

**Options.**
1. Shorter elements along the bond until its crack runs. Rejected as the whole answer: the brittle bond softens over about 0.008 in, so it needs elements of about 0.003 in over 4.8 in of bond, some 1,500 along it. The crack moves about a pair a turn, so the time grows faster than the elements: at 0.025 in, three times the length it softens over, the run took 254 s and still read 20 % high.
2. More points of the bond's law in each element. Not tried: the element's own movement is still a parabola, which cannot follow a zone a tenth of its length.
3. The bond's strength lowered in the elements too long for its crack, its energy kept (chosen; Turon, Dávila, Camanho and Costa, "An engineering solution for mesh size effects in the simulation of delamination using cohesive zone models", Engineering Fracture Mechanics 74, 2007). The load at which a long crack runs is set by the energy, which is not touched. The elements beside every edge, where a crack begins, are short already.

**Decision.** Option 3 (`repair_plies.running_laws`, `bond_solver.running_strength`), for the bond and for the patch's plies where they may part. An element may be a fifth of the bond's softening length (`RUNNING`, theory Section 13.2), so the crack's end has three elements or more. Where every element is shorter, nothing changes. Where the strength was lowered in a stretch that has begun to soften, the run says so with the smallest share used (`unsettled`: `crack_strength_share`), the load is "what this mesh gives" on the page, the card, the chat and the report, and the page offers to settle it on three meshes as it does for a break. The bond's own run (ADR-0140) is as it was: it follows the path and reads its first peak.

**Evidence.** MEASURED, elements none longer than the size given, lbf/in held:

| Made-up patch | 0.125 in (its own) | 0.08 in | 0.05 in | 0.035 in | 0.025 in | Bond alone |
| --- | --- | --- | --- | --- | --- | --- |
| Tough bond, before | 2,638 | | 2,075 | | | 1,984 |
| Tough bond, now | 1,994 | 1,995 | 1,993 | | | 1,984 |
| Brittle bond, before | 2,427 | | 1,656 | | 1,362 | 1,133 |
| Brittle bond, now | 1,130 | 1,146 | 1,160 | 1,160 | | 1,133 |

The share of the softening length was tried at 0.5, 0.25, 0.2 and 0.15 on elements of 0.05 in: 1,196, 1,170, 1,160 and 1,155 for the brittle bond; 2,048, 1,993 and 1,993 at the first three for the tough one. The run's time on its own mesh, beside three others: 137 and 135 s. The flush example (1,163.9 N/mm) and the external one with its plies' energies (864.43 N/mm) are unchanged to the last figure given, no element of theirs being too long. A third made-up patch, whose bond softens over a quarter of a millimetre in elements of up to 36 mm, gives 185.8 N/mm, and 188.3 and 187.5 on elements of 1 and 0.5 mm, where it gave 265.5 and 202.4; at the bond's own strength it settles at 195.8. Tests: `fea/tests/test_repair_plies.py::test_a_thin_brittle_bonds_crack_runs_through_long_elements`, `::test_a_pairs_strength_is_lowered_only_in_an_element_long_for_its_crack`, `tests/repair.test.ts`.

**Consequences.** Loads of repairs with a thin or brittle bond fall. A run stored before keeps its old load until the repair is carried again. The lowered strength lets a crack begin a little early beside a short edge, so such a load can read low by a few per cent (4 to 5 % on the third patch), the safe side. Where a bond is stressed evenly over long elements, its first softening could be read early there for the same reason; not seen on the patches above, whose bonds first soften at an edge.

**How we will know it was wrong.** A repair whose bond decides reads above the bond followed alone by more than a few per cent on its own mesh, or its load moves by more than 3 % on finer meshes; or a bond first softens away from every edge at a load that rises as the mesh is refined.

## Amendment 11, 2026-12-26 (a pushed repair is not carried to failure, and a push past the elastic limit is no longer called elastic; confirmed by the founder)

**Context.** The runs that carry a repair to failure, the bond's (ADR-0140) and this one, raise a pull. A repair whose stated load is a push was given the same run, and so was answered with the load it carries when pulled. Under a push the plies can crush (a ply's compression strength is lower than its tension strength in most tapes) and a thin panel can buckle, and neither run follows either; the slice is held flat, so it could not buckle. A second fault was found beside it: the elastic limit is a size, and a push was compared with it with its sign, so every push, however large, was said to be below the limit.

**Options.** (a) Run it as a pull and say so. Rejected: the number is on the unsafe side of the question asked. (b) Turn the load's sign in the run. Rejected for now: the plies' crushing is followed only in part (Section 13.8) and buckling not at all, so the answer would still read high. (c) Refuse in plain words what the runs cannot follow, and keep the elastic answers, which hold for either sign. Chosen.

**Decision.** `bond_needs` and `ply_needs` take the stated load, and a push is a need the repair cannot meet: "a pull, since this run follows a pull alone and the load stated is a push, under which plies can crush and the panel can buckle first". The page, the planner, the API and the two programs refuse with it. The hand calculation and the elastic slice still answer a push, compared by its size with the elastic limit, and their report says buckling is not checked (`not_checked`).

**Evidence.** `cd engine && uv run pytest -q tests/test_repair_suggestion.py`; `cd api && uv run pytest -q tests/test_repairs_api.py tests/test_repair_plies_api.py tests/test_planner_kinds.py`; `cd fea && uv run pytest -q tests/test_repair_plies.py tests/test_repair_bond.py`; `tests/repair.test.ts`, `tests/repair-chat.test.ts`, 2026-12-26.

**Consequences.** A pushed repair has no failure load in the product. An engineer who needs one is told what is missing.

**How we will know it was wrong.** If a repair stated with a push is answered with a load it fails at, or a push larger than the elastic limit is called elastic.

## Amendment 12, 2026-12-26 (a round repair narrows as its panel's plies crack, the panel without its repair breaks as its first fibres do, and a laminate that is not balanced is not carried to failure; confirmed by the founder)

**Context.** Three answers of this run read too strong, each found by an independent review on made-up repairs.
- A round repair kept the undamaged laminate's strain across the width whatever its plies did. Where most plies lie at 45°, they crack and scissor, and only a force across the width that nothing gives could stop it. A repair in ±45° plies alone was given twice what statics allows such a laminate, and more than its own panel without the repair.
- The panel without its repair broke across one column of elements, softening over its fracture energy there while the whole columns beside it held it back. It read 13 to 20 % above laminate theory's first fibre failure, and higher on a finer mesh. A repair's share of its panel read low for it, on the safe side; the panel's own load did not.
- A laminate with more plies at an angle than at its opposite was kept from shearing, as if a force along its sides held it. Plies all at 45° read about 70 % too strong.

**Options.** For the width: (a) free every station alone. Rejected: the panel beside a round patch does hold it, and the stations under the patch would narrow with nothing round them. (b) Hold the stations under the patch to the panel past it (chosen). (c) Solve the panel in its plane round the patch. Right in principle, and a second model beside the slice; left until a case shows (b) is not enough.
For the panel: (a) follow the unloading of the whole strip, with the length that springs back. Rejected: under a load that is held the break runs away whatever the length. (b) A shorter element where it breaks. Rejected: the load rises as the mesh is refined, since the band held back gets thinner. (c) A broken fibre in a panel strained evenly carries nothing at once (chosen).
For the unbalanced laminate: (a) carry the in-plane shear through the slice, as a third movement of every node. Rejected for now: the bond would need its shear along the edge too, and the round panel's hold on it is not known. (b) Lower the load by the elastic ratio. Rejected: a factor put on an answer that is not derived for failure. (c) Refuse in plain words, and say it beside the elastic answers (chosen).

**Decision.** `PlyDamage.width_now`: every station's width strain changes as its own stack's does with its damage, and the stations under a round patch by the mean change of the panel past it (`under_patch`). `PlyDamage.snaps`: the fibres of the panel without its repair, and of a repaired panel past midway from the patch to its end, carry nothing once broken. `balanced` in the engine's repair file: a laminate more than 1 % stiffer along the load kept from shearing than free (`solid.shear_held`) is a need the two runs to failure cannot meet, and a sentence of `not_checked` beside every other answer. No constant was set by a result. `--meshes N` now answers with its finest mesh's run, as a study made by `--earlier` does; it answered with its coarsest.

**Evidence.** MEASURED on made-up repairs, N/mm of width:

| | Before | Now | Held to |
| --- | --- | --- | --- |
| Round patch under a tough bond, ±45° plies alone | 536.3 | 262.3 | at most 267, 2 F6 t |
| The same laminate under the examples' bond | 330.2 (125 % of its panel) | 263.1 (99.8 %) | its panel, 263.6 |
| The panel of both examples without its repair | 1,475 | 1,306 | 1,307, laminate theory's first fibre failure |
| A pinhole under a tough bond, the same panel | | 1,304 | its panel, 1,306 |
| Plies at +45° alone | carried | refused | |
| The external example with its plies' energies | 864.4 | 864.4 | |
| The flush example | 1,164 | 1,159 | within the half per cent the load is found to |

The share of its panel's load the external example carries is so 66.2 % and no longer 58.6 %. Tests: `fea/tests/test_repair_plies_bounds.py`, `fea/tests/test_repair_plies.py`, `engine/tests/test_repair_solid.py`, `api/tests/test_repairs_api.py`, `api/tests/test_planner_kinds.py`, `tests/repair.test.ts`.

**Consequences.** Loads of round repairs in laminates of mostly 45° plies fall by up to half. A repair's share of its panel rises, since the panel's load falls. An engineer whose laminate is not balanced is asked for another, or gets the elastic answers with the sentence beside them. A run stored before keeps its old loads until the repair is carried again. In a strip the laminate's own cracks and yield were already followed this way (amendment 4), and its loads change only where it is gripped at its ends: its panel's fibres break past midway there too, 1,387 to 1,292 N/mm on a made-up one, against laminate theory's 1,308 (corrected with amendment 13).

**How we will know it was wrong.** A round repair in ±45° plies carries more than 2 F6 t, or any repair more than its panel; the panel's load moves with the mesh by more than its matrix cracks, softening side by side, account for (up to 5 % in ±45° plies with a few at 0°, the default mesh lowest; corrected with amendment 13); or a solve of the whole panel in its plane shows the stations under a round patch narrowing much less than the panel past it.

## Amendment 13, 2026-12-26 (a round repair is held to what its whole panel can carry across the hole; confirmed by the founder)

Decided by: Founder, 2026-12-26 ("Go" on the plan to fix the answers that read too strong: "round repairs in mostly 45 degree plies (about 2 times too strong)") | Drafted by: Claude Code

**Context.** The slice through a repair's middle does not know how wide the panel is. A thin round patch over a hole that takes a large share of the width gives back little of what the hole took, and the panel beside it carries the rest. In plies at 45° that panel parts along one line through the hole at a load the slice still holds: a review of amendment 12 found made-up repairs said to carry 26 to 40 % more than statics allows, and "99.5 % of the panel" beside them.

**Options.** (a) Solve the panel in its plane round the patch, its plies damaged as the slice's are. It gives the load itself and not only a limit, and it is a second damage model with a mesh of its own, whose cracks run at 45° across it; more than a day's work and minutes a run. (b) Hold the stations under the patch less stiffly to the panel past it. Rejected: how much less depends on the width, and nothing but a solve of the panel gives it. (c) A limit from statics on straight lines through the hole, no damage model needed (chosen). It is exact enough where the fault is: two routes that share no code with ours, a slip line and a plate solve, agree within 1 % on the review's cases. (d) Refuse a hole over some share of the width. Rejected: the share is a made-up line, and with fibres along the load the answer is right.

**Decision.** `repair_panel.panel_slip` gives the least load at which the two halves of the panel part along a straight line through the middle of the hole, from side to side, with every ply on it at its strengths and whatever the bond does (`fea/docs/theory.md`, Section 13.3). The run tries no load past it. Where it sets the answer, the reason is `panel`, and the headline, the page and the chat say the panel's width, the line's angle, that the limit is worked by hand, and that the panel may hold less. A strip, and a panel with no stated width, have none.

**Evidence.** MEASURED on the review's repairs, a hole of 60 mm under a round patch 90 mm across, N/mm of width:

| Laminate, patch, panel's width | Before | Now | Plate solve of the panel, shear capped |
| --- | --- | --- | --- |
| ±45° tape, two plies, 91 mm | 262.3 | 188.4 | 188 |
| ±45° tape, two plies, the examples' bond, 100 mm | 262.2 | 195.5 | 197 |
| ±45° tape, two plies, 120 mm | 262.3 | 207.0 | 207 to 209 |
| ±45° tape, one ply, 100 mm | 233.0 | 174.2 | 176 |
| ±45° glass fabric, two plies, 100 mm | 179.3 | 141.4 | |

A quasi-isotropic repair's limit is 1,868 N/mm, above what its slice and its panel carry, so its answer does not move. Tests: `fea/tests/test_repair_panel.py`, `tests/repair.test.ts`.

**Consequences.** Loads of thin round patches in ±45° laminates fall by up to 28 % in these cases, where the hole is wide. A run stored before keeps its old load until the repair is carried again. It is a limit from above: a panel beside a wide hole can fail below it, its stress being highest at the hole's edge, which a slice does not follow and this limit does not either.

**Not settled here.** An unbalanced patch on a strip (four 45° plies on [0/90/90/0] in the review) is carried as if the laminate held it from shearing; round a strip nothing past the patch does. The balance gate looks at stiffness, so a laminate at unusual angles can pass it and read up to 8 % high ([20/-20/70]s).

**How we will know it was wrong.** A solve of the whole panel, or a test, holds more than the limit; or a repair answered below it fails at a load well under the answer because of the panel's width.

## Amendment 14, 2026-12-27 (a low and a high load are given where a value nobody measured decides it; proposed)

Decided by: Founder, 2026-12-26 (chose "Start both now" on the brief to make repair strengths match real tests, whose fourth step is "Give a range: when an unmeasured value such as the glue's stretch decides the answer, show low and high loads and name that value") | Drafted by: Claude Code

**Context.** The run to failure takes strengths and fracture energies that are seldom all measured. An adhesive's fracture energy in shear is often a typical value or a guess, and the load can move with it by a large share. The page gave one load, to four figures, whatever the values were worth.

**Options.** (a) A set scatter of our own on every value, such as 30 %. Rejected: the number would be made up, and the engineer knows which value was measured. (b) The slope of the load with each value. Rejected: a load moves in jumps when what gives first changes. (c) Many runs over drawn values. Rejected for now: a run takes minutes. (d) The engineer states a low and a high beside a value, and the repair is carried at them (chosen).

**Decision.**
- The repair file takes a table, `[range]`, such as `"adhesive.shear_energy" = [1.0, 4.0]`, for a strength, a fracture energy, and the adhesive's shear modulus and thickness. The value itself stays stated, between the two. Nothing is guessed: a range that does not hold its value is refused, and the ranges of a material go when it is changed for another, even where the new value falls inside the old low and high.
- One job carries the repair as stated, then with each ranged value alone at its low and alone at its high, which finds the end at which it holds less. That end is never assumed: a thicker or a stiffer bond can lower the load. Where two or more have a range, the repair is then carried at every combination of their ends, first with every value at the end that held less, then with every one at the end that held more, then the rest. A value whose two ends held the same, within what the runs tell apart, or were not both carried, counts as either. That is 2n runs for n values and 2^n more: 8 for two values, 14 for three. Past 16 combinations (five values) only those at the ends that held less and more are made. The runs share the job's time, two at a time, on elements no longer than the stated run's.
- The low load is the lowest of the runs made, whichever values gave it, and the page, the card, the chat and the report call it that and no more, with the values it was carried with. It is not claimed as the lowest the ranges allow: a weaker value can hold more (ADR-0200 amendment 2). Where the spread is over 5 % of the stated load, the heading gives the low load to the high one, the value is named, and the low load is the one to go by until it is measured. At 5 % or less the stated load stands, and the words say the value does not decide it.
- Unless every run at the ends found to hold less was carried, no low load is given, and the words say which run was not made and that the repair may carry less. A run that ended before the load it holds and the one it does not were brought near says "at least", and so does the high load where such a run may hold more or a combination of the ends was not made. Where another combination of the ends was not carried, or was cut below the low load, the heading's line, the card and the full words say how many and that they may hold less, and loads near each other are then not said to show that the values do not decide it. Beside the loads the words say that only the lows and the highs were carried, and that values between them may hold less.
- The earliest load at which the patch starts to come off, and the first softening the card's verdict is judged by, are the earliest of every run. A finer mesh carries the values as stated alone and says so.
- A repair worked with the library's typical adhesive (ADR-0240) and no range is told to state one.
- What gives is said only where the run's counts settle it. Before, a run whose plies had cracked and whose bond had not parted was read as "What gives is the plies". On the patch bonded on top that was wrong to say: 25.3 of the bond's 40 mm was past its strength, the plies had only cracks along the fibres, and the load moved by 43 % with the adhesive's energy alone. With none of the bond parted, the plies are now said to fail first only where fibres are broken through or the patch's plies have parted from each other, and to give where the bond is nowhere past its strength. Otherwise the words give the counts and say the run does not settle which lets go. A ply's shear yielding is no longer counted as a broken fibre or as a ply that fails.

**Evidence.** MEASURED on the two example repairs, whose adhesive values are round numbers of our own, with the examples' fracture energies for the plies and the adhesive's fracture energy in shear from 1 to 4 N/mm round its 2 (one job of 540 s each, both at once on four processors), N/mm of width held and not held:

| Repair | At 1 N/mm | As stated, 2 N/mm | At 4 N/mm | Time |
| --- | --- | --- | --- | --- |
| Patch bonded on top (`example-external-patch-repair.toml`) | 673.3, not 676.1 | 864.4, not 868.1 | 1,045, not 1,050 | 200, 234 and 120 s |
| Stepped patch (`example-patch-repair.toml`) | 998.5, not 1,003 | 1,159, not 1,164 | 1,112, not 1,279: its time came | 352, 496 and 187 s |

On the first the one value moves the load by 43 % of the stated one. On the second it moves by at least 14 %, and a break had begun, so its loads are what the mesh gives. Tests: `fea/tests/test_repair_range.py`, `engine/tests/test_repair_changes.py`, `tests/repair-range.test.ts`, and `tests/browser/repair.spec.ts` for the fields and the page.

On a made-up strip of glass fabric with a patch on top, gripped at its ends, the two directions show (N/mm; fibre strength 200 to 300 MPa round 250, adhesive thickness 0.1 to 0.8 mm round 0.15):

| Thickness | Strength | Holds |
| --- | --- | --- |
| 0.15 | 200 | 103.9 |
| 0.8 | 250 | 114.4 |
| 0.8 | 200 | 93.8 |

Every value at its low, as this amendment was first written, would have given 103.9 as the load to go by, 11 % above what the ranges allow. The review of this change found it.

**How the lowest load is found.** The end at which one value holds less can change with another value, so ends found one value at a time are not enough. The same strip with an adhesive 0.15 mm thick, its shear strength 8 to 48 MPa round 10 and its fibre strength 200 to 300 MPa round 250, holds (N/mm):

| Adhesive's shear strength | Fibres 200 | 225 | 250 | 300 |
| --- | --- | --- | --- | --- |
| 8 | 114.5 | 115.0 | 114.0 | 114.0 |
| 14 | 112.0 | 126.0 | 140.3 | 176.3 |
| 20 | 106.5 | 123.5 | 136.8 | 170.9 |
| 30 | 104.3 | 122.0 | 135.1 | 167.3 |
| 48 | 103.9 | 118.4 | 134.4 | 158.0 |

Between strong fibres a weak adhesive holds less; between weak fibres a strong one does. The ends found alone gave 114.0 as the load to go by, 9.7 % too high; the second review of this change found it. Every combination of the ends gives 103.9, and no point between them on this grid is lower. That is no rule: with the adhesive 0.25 mm thick and the fibres at 250 MPa, 20 and 60 MPa hold 132.7 and 129.8, and 30 MPa, between them, holds 128.9, 0.7 % less than the lower end. With the adhesive at 48 MPa on that strip, a peel energy of 0.1 and 3 N/mm holds 129.6 and 129.3, and 0.3, between them, holds 126.6, 2.1 % less: the most the third review found in about 60 solves. So two things were weighed. Runs between the ends would lower the chance of missing a lower load and could never show there is none, at minutes a run. Saying what the number is costs nothing and is true of any repair. Every combination of the ends is therefore carried, which finds the large turns, and the load is called the lowest of the runs made (chosen).

**Consequences.** A repair with a range takes longer, and near the time a job is given its runs may answer "at least", or not be made: three values take fifteen runs with the stated one, and a repair whose runs take minutes may then be given no low load. What the runs of a range do not say: whether a value between its low and its high gives a lower load than either end, and how likely either end is.

**Not settled here.** The chat answers from the range and cannot be told one: a low and a high are typed on the page, under the value. The hand calculation and the bond's own run take the values as stated alone.

**How we will know it was wrong.** A repair whose measured value lies between its low and its high carries a load outside the two given, in this model; or a test of a repair fails below the low load with every other value measured.

## Amendment 15, 2026-12-27 (a load the repair breaks at over the middle of the hole says that it may be too high; the warning chosen by the founder)

Decided by: Founder, 2026-12-27 (chose "Show a warning" on the card asking what the site should do, until it is fixed, where a repair can read a little too strong because the patch breaks over the hole) | Drafted by: Claude Code

**Context.** The run solves half of the slice, cut at the repair's middle. A break in the elements on that cut is one with its mirror image, and the half charges it its whole energy, so the whole slice is charged twice. A break takes more to run there than it should, and the load reads high. A matrix crack is not touched: solved whole, a slice cracks on both sides of the middle.

**Options.** (a) Refuse the case. Not chosen by the founder for repairs. (b) Say it beside the load until the run is corrected (chosen). (c) Halve the energy of the elements on the cut now. Not done here: it changes the numbers and is a change to the solver with checks of its own; in part of the cases tried it reads up to 3.1 % low.

**Decision.** Where a break, of the fibres or of a woven ply's weft, has begun in the elements on the cut at the largest load held or at the smallest not held, the report's load carries `middle_break` and every place that gives the load says: "This load may be too high, by up to about 6 % in our checks so far: the repair breaks over the middle of the hole, where this model gives a break more energy than it has." That is the headline, the page's lines, card, report and plan, the chat, the finer mesh's line, the study on three meshes and the share of the panel's load. Where the break shows only at the load not held, the load held is not raised by the fault, and the warning is said there too: it asks for care in a case that may be right. The panel without its repair breaks there at once and spends no energy, so it is not touched. No load changes.

Of a repair carried more than once, any of the runs that is read high may be the one that holds least, so the warning does not wait for the run its load is of. Where the patch's plies may part and the lower of two loads is given (ADR-0200 amendment 2), it is said where either run breaks over the middle. Where a value is stated from a low to a high (amendment 14), the report's `range` carries `middle_break` where any run does, and the words are of both loads: "The low and the high load may be too high, by about 11 % in the worst case found so far and possibly by more: in at least one of these runs the repair breaks over the middle of the hole, where this model gives a break more energy than it has." Loads near each other are then not said to show that the value does not decide them. Where the stated load is given alone and another run breaks there, the card says that it may carry less with that value.

A report stored before has no `middle_break` and keeps only the place of its worst break. Where that is within half an element of the middle the page gives the same warning. Where its plies break and the worst is elsewhere, as at the hole's edge in the two round patches below, the page says that the load may be too high if the repair breaks over the middle of the hole, and to carry the repair again to see.

**Evidence.** MEASURED on made-up patches bonded on top of a [0/45/-45/0]s panel, N/mm of width, the half as the run solves it against the same mesh with its mirror image joined on:

| Patch | Hole, mm | Half | Whole | Half reads |
| --- | --- | --- | --- | --- |
| [45/0/0/-45], round | 3 | 1,131.4 | 1,071.3 | +5.6 % |
| [45/0/0/-45], round | 1 | 1,137.3 | 1,085.8 | +4.7 % |
| [0/45/-45/0], strip | 2 | 955.2 | 922.2 | +3.6 % |
| [0/45/-45/0], strip | 3 | 944.1 | 928.5 | +1.7 % |
| [45/0/0/-45], strip | 1 to 3 | 975.9 to 998.4 | 974.0 to 994.1 | +0.2 to +0.4 % |

The largest is not known: thicker patches over wider holes had not been tried when this was written (see the correction below). Tests: `fea/tests/test_repair_plies.py`, `tests/repair.test.ts`, `fea/tests/test_repair_range.py`, `tests/repair-range.test.ts`, the question bank's page "repair-middle-break".

**Consequences.** The warning is taken off only with the correction. If a case reads more than about 6 % high, its words change.

**Corrected, 2026-12-27 (the figures; the founder, told of a worst case of 9.8 %, chose "Keep the warning").** The whole slices in the table above were a check's own, and left out the slip that a turn of the bondline gives (ADR-0195), which the half has, so two different models were compared. With it, and with thicker patches tried too, on a [0/45/-45/0/0/-45/45/0] panel laid twice with 40 to 50 mm of overlap:

| Patch | Hole, mm | Half | Whole | Half reads |
| --- | --- | --- | --- | --- |
| [45/0/0/-45], round | 3 | 1,131.4 | 1,069.4 | +5.8 % |
| [45/0/0/-45], round | 1 | 1,137.3 | 1,084.0 | +4.9 % |
| [0/45/-45/0], strip | 2 | 955.1 | 917.3 | +4.1 % |
| [0/45/-45/0], strip | 3 | 944.1 | 924.8 | +2.1 % |
| [45/0/0/-45], strip | 1 | 998.4 | 992.4 | +0.6 % |
| [45/0/0/-45], strip | 3 | 975.9 | 972.2 | +0.4 % |
| [0/45/-45/90]s, strip, thicker panel | 4 | 1,333.3 | 1,197.2 | +11.4 % |
| [45/90/-45/0]s, round, thicker panel | 6 | 1,377.9 | 1,343.5 | +2.6 % |

So the words are now: "This load may be too high, by about 11 % in the worst case found so far and possibly by more: the repair breaks over the middle of the hole, where this model gives a break more energy than it has." They say what was found and set no limit: a few patches are not a search, and a larger case may exist. Where the warning shows, and every load, stay as they were.

**How we will know it was wrong.** A repair that breaks over the middle of the hole reads more than about 11 % above its whole slice (about 6 % until the correction above), or one that reads high has no warning.

## Amendment 16, 2026-12-27 (from the first break across the fibres on, a repair is carried in the whole slice; a stopped run is not settled as its mesh's load; a turn works again only what has changed; proposed)

**Context.** Amendment 15 put a warning beside loads that read high because the half slice charges a break on its cut twice. Looking for the size of that fault found a second one, with no warning: the half also breaks both edges of the hole at once, because its mirror image does whatever it does. No real repair has two sides exactly alike, so one side breaks first and the other lets go, at a lower load. The half read up to 5.7 % above such a slice where the break begins at the hole's edge.

**Options.** (a) Halve the energy of the elements on the cut: up to 3.1 % low in part of the cases, and nothing for the second fault. (b) Carry the whole slice from the start: right, and twice the work for the part of the run where the half is exact. (c) Carry the half until the first break across the fibres, or across a woven ply's weft, begins anywhere, and the whole slice from the last load held before it (chosen). (d) As (c) with two sides exactly alike, or joined only where the break is on the cut. Tried first and rejected: it reads up to 5.7 % high.

**Decision.** Option (c), with the image's strengths 0.1 % lower than the half's, which settles which of two equal breaks runs (`whole_slice.py`; `fea/docs/theory.md`, Section 13.4). The steps of the load, the tolerances and the laws are as they were. The report says `whole_slice`. A run made since carries no `middle_break`; the warning of amendment 15 stays beside every report stored before, on the page, in the chat and in a study, whose loads are not joined to a corrected run's. A low and a high load (amendment 14) stored before are told the same way, and say to carry the repair again.

*A stopped run in a study.* Where one mesh's run ended before it had found a load it does not hold close to the one it holds, its load is what it had reached and not its mesh's load. `study_of` keeps such a run in the study as not finished, compares it with no other mesh, and gives no estimate from it; the words say that the mesh's run did not finish. Before, three meshes could be called settled with one of them stopped.

*The time.* The whole slice has twice the equations, and the example's finest mesh no longer ended in the 540 s the page gives a run. No tolerance, step or limit is changed for it. A turn of a hold asked for every element's stiffness up to six times, and worked every element again though few change from turn to turn. Now a stiffness is worked where what it is found from differs, by value, from the last turn's, and only there; so are its share of its station's width strain (amendment 4) and its terms of the matrix (`PlyDamage._work`, `Holder._answer`). Each element's work is its own, so what is kept is what would be worked out, to the last bit; the matrix is summed whole each time, in the same order, since adding differences to it would drift. An iterative solve begun from the last turn's factors was left out: it moves the last digits, and the time is met without it.

**Evidence.** MEASURED on made-up repairs, N/mm of width. The reference is a whole slice written by other code and carried whole from the first load, with every element's strengths at random within 0.1 %, so that nothing says which side is weaker. The marks were written before the runs.

| What | Cases | Mark | Result |
| --- | --- | --- | --- |
| The corrected load against the lower of two such references, cases not seen before | 9 | 1 % | -0.15 to +0.15 % |
| Against one reference, cases seen before | 10 | 1 % | -0.15 to +0.30 % |
| Against one reference, holes of 8 and 10 mm, new cases | 8 | 1 % | -0.08 to 0.00 % |
| The image 0.05 or 0.5 % weaker, against 0.1 % | 10 | 1 % | -0.53 to +0.61 % |
| Repairs in which nothing breaks across the fibres: every load, movement and state as before | 5 | the last digit | the same |
| The half as it was, on repairs that do not break over the middle and so had no warning | 9 | 1 % | eight within 0.16 %, one +2.5 %: not met, the fault this amendment corrects |
| A small repair with a soft shear, at load steps of 5 %, against the mean of three references | 1 | 0.5 % | -0.44 % (and -0.69 % at steps of 2 %: not met, low) |
| The same repair at the page's own load steps, 15 % | 1 | 1 % | -1.25 %: not met, low |

The last two rows are the size of the load step, not the whole slice: between steps of 10 and 20 % that small repair reads 1.3 % low to 1.5 % high, and the code before this amendment moves with the step too. The solver review then tried twenty more made-up repairs at the page's steps against steps of 2 %: nine ordinary ones read 2.2 % low to 0.7 % high, and eleven where only the patch's fibres can fail 0.1 % low to 3.6 % high. The code before moves less with the step on the same cases, but at its own page's steps it stays above this one. What sets it is not known, and it is not corrected here.

The worst case of the half is no longer amendment 15's +11.4 %: the solver review found 4,877 N/mm where the whole slice holds 4,186, +16.5 %, on a made-up repair of a 1 mm hole with a patch of 20 plies along the load. So the warning a load stored before keeps now says "about 16 %". The shipped example's load on its own mesh does not change: 1,159 N/mm held, 1,164 not.

The time, the page's whole job alone on the machine, one thread, CHOLMOD with OpenBLAS as in the hosted image. The turns and every number of each report but its times are the same; the finest mesh before was stopped by the 540 s:

| The shipped example | Elements | Turns | Before | Now |
| --- | --- | --- | --- | --- |
| Its own mesh | 6,322 | 1,248 | 318 s | 183 s |
| Two meshes finer | 9,008 | 1,613 | stopped after 1,370, 1,153 N/mm held and 1,194 not | 346 s, 1,184 N/mm held and 1,189 not |

A turn of the half slice takes 70 ms where it took 131, and of the whole slice 147 where it took 265. The matrix's factor is now three fifths of a turn.

Tests: `fea/tests/test_whole_slice.py`, `fea/tests/test_ply_damage_kept.py` (each turn against a holder that has kept nothing, bit for bit), `fea/tests/test_repair_plies.py`, `tests/repair.test.ts`, `tests/repair-range.test.ts`.

**Consequences.** Repairs that break over or beside a hole read lower than before, by up to a tenth. A repair is run again to be corrected; nothing stored is changed. A run whose turns ran out with the damage still growing is told as a load it holds at least, and still joins a study as its mesh's load, as before.

**How we will know it was wrong.** A corrected load lies more than 1 % above a whole slice carried by other code; two sizes of the image's weakness give loads more than 1 % apart; a repair with no break across the fibres reads another load than before; or a hold that keeps its stiffnesses parts from one that does not, in any digit.
