# ADR-0200: A repair's patch plies may part from each other where the repair says: the slice is split along every line where two lie one on the other, and each pair follows the stated law beside the bond's

- Status: Proposed; its stiffness may be left to the plies beside the line since amendment 1; the lower of two loads is given, with the plies whole and free to part, since amendment 2
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Yes, in this order", on the card for finishing the repair plan, whose slice 6b(iii) is delamination between the patch's ply groups) | Drafted by: Claude Code
- Related: [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0199](ADR-0199-a-flush-repairs-deepest-step-may-be-cast-full-of-a-stated-resin-the-patch-fills-the-steps-above-it-and-the-hand-calculation-shears-the-resin-in-series-with-the-adhesive.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `engine/src/anisotropy_engine/repair/description.py`, `engine/src/anisotropy_engine/repair/section.py`, `engine/src/anisotropy_engine/repair/repair_file.py`, `fea/src/anisotropy_fea/bond_solver.py`, `fea/src/anisotropy_fea/repair_bond.py`, `fea/src/anisotropy_fea/repair_plies.py`, `lib/repair.ts`
- Area: engine, fea, website
- Index: A repair's patch plies may part from each other where the repair says: the slice is split along every line where two lie one on the other, and each pair follows the stated law beside the bond's (proposed; its stiffness may be left to the plies beside the line, amendment 1; the lower of the loads with the plies whole and free to part is given, amendment 2)

## Context

Since ADR-0141 a repair is carried until its plies and its bond cannot hold the load: each ply can break across its fibres and crack along them, and the bond softens and parts (ADR-0140). Two plies cured one on the other could not part. A patch laid up in the cut and cured there is a laminate of its own, and where one of its plies ends over the next, at the edge of each step's group and of the cover plies, the stress pulls the plies apart. A repair that fails by its patch splitting between its plies was not seen, and the load the run gave for it was high. The run's own words said so ("Plies parting from each other ... are not followed").

## Options considered

Where the plies may part:

1. Between every two plies of the slice, the laminate's included. Rejected for now. The laminate's interfaces are many more than the patch's, each one adds a pair at every node along the panel, and the run's time grows with the pairs and the turns. A laminate splitting at a ledge is a real mode, left to a later slice with its own measurement of what it costs.
2. Between the patch's plies and cover plies only, where the repair says: between every two that lie one on the other, or only where one group lies on another (each step's plies one group, the cover plies one). Chosen. A patch laid up ply by ply may part at any of its interfaces; one whose groups are cured or laid as a unit parts where the groups meet. The engineer picks.
3. Only where groups meet. Rejected as the only choice, for the reason above.

The law between two plies:

1. Derived from the plies' constants, a stiffness of the through-thickness modulus over some thickness of resin. Rejected. No rule picks that thickness, and a value the engine made up would be a silent default (ADR-0003).
2. The adhesive's law, reused. Rejected. The resin between prepreg plies is not the repair's film adhesive, and its strengths and energies differ.
3. Stated in full: a stiffness, a strength and a fracture energy in peel and in shear, each energy above the energy the law holds at its strength. Chosen. A high stiffness leaves the two plies as one until they soften.

How the slice holds the plies apart:

1. Elements of the resin between the plies, of a thickness. Rejected. The plies are cured with no layer between them that the slice could mesh, and a layer one element thick would change the stiffness of the patch through its thickness.
2. Each node on a line where two plies may part gets a twin; the elements above take the twins, and each node and its twin are a pair with no gap, as the bond's pairs are, Simpson weights along each edge (ADR-0140). One model holds the bond's pairs and the plies' pairs, each pair on its own law. Chosen. It is the bond's method, already checked against exact fracture answers, with no new solver.
3. A second model for the plies, run after the bond's. Rejected. The two interact: a patch that splits stops carrying load to the bond beyond the split.

Which run follows it:

1. The bond run of ADR-0140 too. Rejected. That run keeps every ply elastic to read the bond alone; plies parting is a damage of the plies.
2. The plies run of ADR-0141 only. Chosen.

## Decision

- **The description.**
  - A `[delamination]` table states `between = "plies"` or `"groups"`, and the six numbers of the law: `peel_stiffness` and `shear_stiffness` as a stress per length (MPa/mm in "mm-MPa" and "SI", ksi/in in "US", psi/in in "psi"), `peel_strength` and `shear_strength` as a stress, `peel_energy` and `shear_energy` as a force per length, as the adhesive's.
  - `Delamination` checks them: all positive, and each energy above strength²/(2 × stiffness). The file's refusal gives the least energy in the file's units.
  - A patch of one ply and no cover ply has no two plies to part, and between groups needs two groups: both refused in words.
  - Without the table nothing changes.
- **The lines.** `interfaces` gives every line where the patch's plies may part: the height where the lower ply's top is the upper ply's bottom, from the middle out to where the shorter ends, named "Between patch plies 2 and 3", "Between patch ply 4 and cover ply 1", "Between cover plies 1 and 2". A pocket's resin is not a ply and has no line. The laminate's own plies have none. The report gains `delamination`: the law in the file's units and each line (null without one).
- **The plies run.**
  - The slice is split along each line (`split_interfaces`); the pairs of the plies follow the stated law (`interface_law`) and the bond's the adhesive's, in one model (`PairLaws`).
  - The first softening may be the plies parting ("the patch's plies parting, between patch plies 3 and 4"); the order follows two more firsts, the plies first softening between two of them and first parting; what had failed lists the length of the lines softening and parted.
  - The report gains `model.interface_length`, `at_held.delamination` and each level's `delamination_parted` and `delamination_softening`, only for a repair whose plies may part. The bond's length stays the bond's.
- **The turns of a hold.** A crack between plies runs from pair to pair, and the run's fixed point moves it about one pair a turn, so a hold of one load is given one turn a pair of the slice, and never fewer than 400 (`run_plies`). A hold that still runs out of turns with its damage growing is no finding about its load: the run then says the slice carries "at least" the load held, and that at the next load its damage was still growing when the hold's turns ran out, so whether the slice holds it this run does not say.
- **Where the first softening is read.** Where the plies first soften is the end of the shorter ply, and where the bond first softens is near the end of a ledge or of the patch: both are read where the stress peaks at a corner of the slice, and both move with the mesh. The page says so beside each, "it is not a settled value".
- **The page.** The patch step offers "Plies may part from each other": never, between any two plies, or between groups of plies, with the law's six fields. The run's words name the plies parting where they part; the card's verdict says "The patch's plies start to part from each other first" when they do. The limits say the patch's plies part only where the repair says, and the laminate's never do.

## As built (2026-12-08)

- Engine: `DELAMINATION_PLACES`, `Delamination` and `Repair.delamination` with its refusals in `description.py`; `Interface` and `interfaces` in `section.py`; `[delamination]` and `delamination_report` in `repair_file.py`.
- FEA:
  - `PairLaws` in `bond_solver.py`, and `BondModel.law` a `BondLaw` or a `PairLaws`;
  - `interface_law`, `split_interfaces`, `RepairBondModel.interfaces`, `.bond`, `.bond_length_m`, `.interface_length_m`, and `build_bond_model(delamination=True)` in `repair_bond.py`;
  - in `repair_plies.py`: the split, the onset of the plies parting, `EVENTS` and `PAIR_EVENTS` in `failure_order`, `failed_table`, `what_failed` and `plies_report`; `run_plies` gives a hold one turn a pair, and `headline` says "at least" for a hold cut off.
- Page: `RepairUnitKind` "stiffness", `DELAMINATION_PLACES`, `DELAMINATION_FIELDS`, `delaminationPlace`, `withDelamination`, the rail's `DelaminationFields`, the stated groups' "Plies parting", the run's words in `orderWords`, `pliesWords` and `repairVerdict`, `CUT_OFF_WORDS` for a hold cut off, and `BOND_ONSET_UNSETTLED` beside the bond's first softening in the plies run's words and the bond run's.
- Theory: the engine's Section 17 ("Plies that may part") and `fea/docs/theory.md` 13.5 (13.6 is now what the run leaves out).

## Why (evidence)

- `fea/tests/test_bond_solver.py`: a law for each pair answers pair by pair as each pair's own law. A bond on two laws, followed along its path, parts each half at the load its own energy gives, within 0.1 %.
- `fea/tests/test_ply_damage.py`: a lap whose two halves follow two laws, carried by holding loads, holds until the stronger half's crack runs, at P = 2 sqrt(G S) within 0.5 %, the weaker half parted before it.
- `fea/tests/test_repair_bond.py`: the split slice's pairs lie on the engine's lines, under and over at no gap, and their lengths add up to the lines' (to 1e-12 on the example, four lines, 124.6 mm). With the plies held stiffly, the split slice under load is the whole one.
- `fea/tests/test_repair_plies.py`: on a small repair with a cover ply, plies held strongly together give the run without lines, the same loads within 0.1 % and the same order. Held weakly, they part first, the run places it between them, and the report says how much.
- `engine/tests/test_patch_repair.py`: the lines of flush and external repairs, with cover plies and with a pocket, lie on the plies' faces and end where the shorter ply does; between groups leaves the lines where groups meet; the refusals and the file's units.
- `tests/repair.test.ts`: the page's choice, fields, file order and words.
- The flush example, with a law made up for it (1e6 MPa/mm, 60 and 90 MPa, 0.3 and 1.0 N/mm; not a material's): its plies first soften at 78.9 N/mm, between patch plies 3 and 4 where ply 3 ends, 37.4 mm from the middle, and first part between 737 and 848 N/mm. Held for 400 turns a load, the slice held 1,067 N/mm and the hold of 1,071 N/mm ran out of turns with its damage growing (2,663 solves, 841 s). Held for one turn a pair (1,477 pairs), it holds 1,122 N/mm and not 1,127 N/mm, the slice coming apart, against 1,185 and 1,190 N/mm with the plies whole; 1,362 solves and 520 s here, against 1,071 solves without lines. Holds of 1,200 turns gave the same two loads. Without lines the example's run is unchanged, solve for solve, so no hold there ever reached 400 turns. A law far weaker (15 and 20 MPa, 0.1 and 0.2 N/mm), whose plies first soften at 18.6 N/mm, ran out of turns at the same load with 400 and with 1,200 turns a hold (1,148 held, 4,928 solves, 1,646 s): such a run is worded "at least". On four meshes, each a fifth finer, the plies first soften at 78.9, 79.6, 78.2 and 77.2 N/mm.
- No answer of a repair without the table moved. The stored answers of the examples are unchanged but for the report's new `delamination: null`.

## Consequences

A repair can say its patch may split between its plies, and the run that carries it until it cannot hold the load then sees that split. The law is the engineer's to state: the engine offers no value for it. Where the plies first soften is at a corner of the slice, the end of the shorter ply, whose stress grows with the mesh, so that load moves with the mesh as the bond's onset does; how far they part under a load is set by their energies. A split that runs and stops needs many turns to hold one load; a hold now gets one turn a pair, and one that still runs out of turns is worded "at least", never as the load the slice does not hold. On the example the run took 1,362 solves and 520 s here, against 1,071 solves without lines, just under the 540 s the page gives a ply run; a repair with more pairs or a weaker law can pass that time, and the page then answers with the load it had reached. Where the plies first soften, and where the bond does, moves with the mesh by up to a few percent, and the page says it is not a settled value. The laminate's own plies still never part, the bond run of ADR-0140 keeps every ply whole, the Abaqus and Ansys files of the slice carry no lines, and the chat cannot state the table yet: the page and the repair file can.

## How we will know it was wrong

A repair tested to failure splits between its patch's plies at a load the run, with that interface's measured law, places well above the test's scatter; or the run with lines between groups and the run with lines between every two plies bracket a test far apart, which would say the choice matters more than the page lets the engineer see. Or the load moves with the mesh by more than the mesh study's spread once the plies part.

## Amendment 1, 2026-12-08 (the stiffness between the plies may be left to the plies beside the line)

**Context.** The law between two plies needed all six numbers. A source that measures how plies part gives their strengths and fracture energies, from peel and shear tests of the laminate; it gives no stiffness, because there is none to measure: two plies cured one on the other have no layer between them, and the stiffness only holds them together until they soften. Option 1 above was rejected because no rule picked a thickness of resin. There is a published rule that needs none: Turon, Dávila, Camanho and Costa (NASA/TM-2005-213547, 2005, eq. 13; Eng. Fract. Mech. 74 (2007) 1665-1682) set the penalty as $`K = \alpha E_3 / t`$, with $`t`$ the thickness of the plies beside the line, and show that at $`\alpha = 50`$ the line takes less than 2 % of the plies' stiffness through their thickness (their Fig. 4).

**Options.** (a) Keep the stiffness stated: an engineer with a source's strengths and energies must make a number up, and the answer then hangs on it unseen. (b) A fixed value for every repair, such as the example's: not scaled to the plies, so too soft on stiff thick plies and needlessly stiff on thin ones. (c) Turon's rule, $`\alpha = 50`$, from the plies beside the line, when the two stiffnesses are left out together; a stated pair is still used as stated. Chosen.

**Decision.** `peel_stiffness` and `shear_stiffness` may be left out together, not one alone. The repair then sets them to $`50 E_3 / t`$ and $`50 G_{13} / t`$ (`DELAMINATION_PENALTY`, `Repair.delamination_stiffness`): $`E_3`$ and $`G_{13}`$ the lower of the patch's and the cover plies' material, $`t`$ the thinnest ply where every two plies may part, the thinnest group (a step's plies, or the cover plies) where only groups may. A material with no constants through its thickness is refused, with the two stiffnesses to state. The energies are checked against the stiffness set as against a stated one. The report says `stiffness_set` and gives the values in the file's units; the page lets both fields be left empty and says what the repair then sets. The plies run is otherwise unchanged.

**Evidence.**
- `engine/tests/test_patch_repair.py::test_left_out_the_stiffness_between_the_plies_is_set_from_the_plies_beside_the_line` (plies and groups) and `::test_the_stiffness_between_the_plies_cannot_be_set_from_plies_with_no_constants_through_their_thickness`; `fea/tests/test_repair_bond.py::test_left_out_the_stiffness_between_the_plies_is_set_from_them_and_takes_almost_nothing_of_the_slices_stiffness`: the slice split on the set law is as stiff as the whole slice within a part in ten thousand (2.1e-5 on the example), ten times stiffer within 2.5e-6; `tests/repair.test.ts`.
- The flush example with the law made up above (60 and 90 MPa, 0.3 and 1.0 N/mm, between every two plies), its stiffness left out: the repair sets 2.45e6 and 1.28e6 MPa/mm. The slice holds 1,115.6 N/mm and not 1,120.4, the slice coming apart (1,784 solves). Stated at ten times that, 1,103.0 and not 1,108.0 (2,670 solves), 1.1 % lower; at the 1e6 MPa/mm above, 1,122 and not 1,127. Over a factor of 24 in the stiffness the load held moves by 1.7 %.
- Where the plies first soften, at the end of the shorter ply, moves with the stiffness as it moves with the mesh: 78.9, 62.9 and 42.6 N/mm at 1e6 MPa/mm, the set value and ten times it (in the elastic slice 177, 61 and 41 N/mm at a tenth, one and ten times the set value). It is a corner's, already worded "not a settled value"; the load held is set by the energies.
- Cost: a stiffer line takes more turns. On the example the set value took 1,784 solves against 1,362 at 1e6 MPa/mm, and may pass the 540 s the page gives a ply run on a slow machine; the page then answers with the load it had reached, worded as such.

## Amendment 2, 2026-12-26 (the lower of two loads, with the patch's plies whole and free to part)

- Decided by: Founder, 2026-12-26 (the brief to make repair strengths match real tests: until splitting is settled against a test, the site gives the lower of the two loads) | Drafted by: Claude Code

**Context.** A repair whose patch may split should not read stronger than the same repair whose patch cannot. On some repairs it does: on a one-sided stepped patch made up for this (six plies of glass fabric on a glass sheet, a tough paste, gripped at its ends) the slice held 2,157 lb/in with the plies whole and 2,381 lb/in with them free to part, 10 % more. The question was whether the method makes that load up.

**What was found.** The method does not. A stack of two layers glued on a strip, its first length already parted, was carried until its crack ran: the energy the crack frees at the load held was the glue's within 1 % with the layers whole, and with a weak plane between them it rose to at most what the glue and the plane spend, never past it. That is the limit the published work on a second crack beside a first gives (Goutianos and Sørensen, Engineering Fracture Mechanics 151 (2016) 92-108). What raises the load is the stated law. In the made-up repair the plies slip over each other ahead of the hole and the patch's first ply breaks at the hole's edge; the two together relieve the bond's end. With the plies kept from breaking, the same two runs gave 2,225 and 2,246 lb/in, 1 % apart; with half the energies between the plies, 2,306; with a fifth of them, 1,768, below the whole patch; with twice the strengths and the same energies, 2,224. So the extra load hangs on strengths and energies between the plies that are seldom measured, and on a break at a corner whose load moves with the mesh. No test of a repair has shown it.

**Options.** (a) Give the load with the plies free to part, as before: it can be the higher one, on values nobody measured. (b) Give the lower of the two loads. Chosen. (c) Give both and let the reader pick: the higher would be read as the strength.

**Decision.** `run_lower` carries the repair with its patch's plies whole, within two thirds of the run's time, then with them free to part and no further than the load the first held (`run_plies`, `whole`). Where the second holds that load too, the first run is the answer; otherwise the second is (`lower_of`). What failed, the order, what gives and what keeps the load from being settled are read from the run that sets the load, so they are of the slice the load is of. Two loads are taken from both runs, since neither run is always the lower for them: the load at which the patch starts to come off is the lower of the two, between bounds that hold it, with the run it is of (`patch_off`); and the first softening of the other run is said beside this one's where it comes at a lower load. The report's `load.whole` holds the first run's loads and `sets`, whether they are the ones given; the run's words and the page say which. Where the second run stops short of a load it does not hold, the words say that the lower of the two is not known, not that it is given. A run kept from before this amendment is not set beside one made after it: a study refuses to join them, and the page asks for the repair to be carried again. A repair without the table is carried once, as before, and nothing of its answer moves.

**Evidence.**
- `fea/tests/test_ply_damage.py::test_a_glued_stack_whose_plies_slip_never_holds_more_than_the_energies_its_bond_and_plies_spend`.
- `fea/tests/test_repair_plies.py::test_where_the_patchs_plies_may_part_the_lower_of_the_two_loads_is_given` and `::test_no_more_is_given_than_the_repair_holds_with_its_patchs_plies_whole`; `tests/repair.test.ts` for the page's words.
- The solver review's cases, in made-up repairs whose load the whole patch sets. A round flush repair holding 458.4 N/mm: its patch starts to come off between 183.6 and 211.1 N/mm with its plies whole and between 233.7 and 268.8 with them free to part, and the lower is given. A gripped glass strip holding 129.9 N/mm: between 114.8 and 123.4 N/mm, where the run free to part never parts its bond. Read from the run free to part alone, the first was up to 35 % high and the second not said. `fea/tests/test_repair_plies.py::test_the_patch_comes_off_at_the_lower_of_the_two_runs_loads_whichever_run_sets_the_load`, `::test_a_second_run_stopped_short_is_not_said_to_have_found_the_lower_load` and `::test_a_study_does_not_join_runs_from_before_the_lower_load_to_one_after`.
- The rise is not the mesh's: on the made-up patch, free to part against whole, 2,381 against 2,157 lb/in on the run's own mesh, 2,394 against 2,162 with elements at most 0.025 in long, and 2,410 against 2,123 with those at the edges half as long: 10, 11 and 14 %.
- Cost: the flush example with the law made up above closed in 507 s with its plies free to part alone; carried twice within 540 s it answers "at least 894.6 N/mm" where it closed on 1,067 before. The two runs do not fit in that time however it is shared (357 s and 507 s). The made-up repair above took 170 s with its plies whole and 105 s with them free to part up to that load, 276 s together, against 302 s for the one run free to part before this (one processor of a shared machine): the turns saved are those of the loads past the whole patch's.

**Consequences.** A patch tougher between its plies than its glue is given no credit for it. A repair near the time a run is given may answer "at least" where it closed before.

**How we will know it was wrong.** Tests of repairs whose strengths and energies between the plies were measured hold the higher load again and again: then the higher load has earned its place.
