# ADR-0200: A repair's patch plies may part from each other where the repair says: the slice is split along every line where two lie one on the other, and each pair follows the stated law beside the bond's

- Status: Proposed
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 ("Yes, in this order", on the card for finishing the repair plan, whose slice 6b(iii) is delamination between the patch's ply groups) | Drafted by: Claude Code
- Related: [ADR-0140](ADR-0140-a-repairs-bond-is-followed-to-failure-in-a-plane-solver-of-our-own-a-traction-separation-law-across-the-bondline-the-path-followed-by-the-energy-the-bond-spends-checked-against-exact-fracture-answers-and-moose.md), [ADR-0141](ADR-0141-a-repairs-plies-damage-beside-its-bond-a-fibre-break-and-a-matrix-crack-each-softening-over-a-fracture-energy-in-a-band-one-element-wide-and-the-load-is-raised-until-the-slice-cannot-hold-it.md), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md), [ADR-0199](ADR-0199-a-flush-repairs-deepest-step-may-be-cast-full-of-a-stated-resin-the-patch-fills-the-steps-above-it-and-the-hand-calculation-shears-the-resin-in-series-with-the-adhesive.md), [ADR-0003](ADR-0003-reject-invalid-input.md), `engine/src/anisotropy_engine/repair/description.py`, `engine/src/anisotropy_engine/repair/section.py`, `engine/src/anisotropy_engine/repair/repair_file.py`, `fea/src/anisotropy_fea/bond_solver.py`, `fea/src/anisotropy_fea/repair_bond.py`, `fea/src/anisotropy_fea/repair_plies.py`, `lib/repair.ts`
- Area: engine, fea, website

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
