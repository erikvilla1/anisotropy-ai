# ADR-0194: A bonded single-lap joint is solved in CalculiX as two shells tied through a solid adhesive, followed as it turns, with peel and shear read along the bond

- Status: Proposed; a command and its JSON report since amendment 1
- Date: 2026-12-08
- Decided by: Founder, 2026-12-08 (asked that the agents be able to recreate a team's model and that missing abilities be built as general features). The model's form, the tie, the checks and what is left for later are the drafter's | Drafted by: Claude Code
- Related: [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0004](ADR-0004-sign-and-stacking-conventions.md), [ADR-0067](ADR-0067-we-build-on-open-source-solvers-our-kernel-stays-the-fast-path-for-flat-linear-laminates-and-new-physics-comes-from-calculix-under-our-composite-layer.md), [ADR-0142](ADR-0142-a-plate-that-deflects-far-is-followed-by-calculix-alone-under-our-composite-layer-proven-first-on-problems-with-exact-or-published-answers-and-the-tension-coupon-stays-linear.md), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md), `fea/src/anisotropy_fea/lap_joint.py`, `fea/tests/test_lap_joint.py`, `fea/docs/theory.md` Section 21
- Area: fea

## Context

- The bonded joint of ADR-0184 is the stepped lap's shear-lag model: the adhesive only shears and the adherends only stretch. Its page says first that it leaves out peel and the bending from the load path's offset.
- A single lap is governed by exactly those: the offset bends the adherends, the overlap turns under load, and the adhesive is pulled apart at the overlap's ends (Goland and Reissner, J. Appl. Mech. 11, 1944). Engineers commonly model it in Abaqus or Ansys as two shell adherends bonded to a solid adhesive layer, with large displacement on.
- None of our solves joins two bodies through a third, and our followed solve (ADR-0142) is the plate's alone.

## Options considered

1. **Shells tied to a solid adhesive through CalculiX's `*TIE` (chosen).** Each adherend an eight-node shell on its mid-surface; CalculiX expands a shell into a brick through its thickness, so its faces lie at the adherend's surfaces, and the adhesive's face nodes are tied to them. With the adhesive's plan mesh the shells' own, every tied node is a face node. What other programs call bonded contact with the shell's thickness effect.
2. **Every body as bricks.** Exact in the same sense, but a laminate needs a brick per ply or a smeared stack through its thickness, so a laminate of many plies is many times the model; and it is not how teams model it. Kept as the check: an isotropic joint meshed in bricks throughout is what the tied model is held to.
3. **Shells offset so that their nodes lie on the bonded faces, sharing nodes with the adhesive.** CalculiX then joins shell nodes and brick nodes through rigid knots at every node of the overlap; untried, more fragile under large rotation, and the loads and supports would sit on a face instead of the mid-surface teams use.
4. **Closed forms only** (Goland and Reissner, Hart-Smith). Cheap, but plane strain, isotropic or smeared adherends, and supports of their own; no use for recreating a team's model. A check to add later.

## Decision

- `anisotropy_fea.lap_joint`: a joint is a lower adherend held at its far end, an upper adherend pulled at its far end, each a laminate (plies bottom first, angles from x) or one isotropic material, a width, an overlap, an adhesive (modulus, Poisson's ratio, thickness, 1 to 8 bricks through it, 2 when not stated), a force per unit width, an element size, the held end clamped or pinned, the loaded end free or guided, and `large` to follow the shape. A pinned end with a free one is a mechanism and refused; a missing value or an unknown key is refused (ADR-0003). A table in SI or mm-MPa states it (`joint_from_dict`).
- The deck: S8R shells on the mid-surfaces, C3D20 adhesive bricks on the overlap, two `*TIE`s (adhesive bottom nodes to the lower shell's top face S2, top nodes to the upper shell's bottom face S1), the force spread as a quadratic edge spreads it and keeping its direction. Followed: `*STEP, NLGEOM` printing at every increment, then a one-increment step under the same load that writes the result file, because CalculiX writes prints and files at one frequency per step and a composite shell's result file is large.
- The answer: the loaded end's displacement at every increment, the held end's force, the adhesive's nodal stresses along the width's centre line at its bottom face, mid-thickness and top face (peel and shear in global axes and in the bondline's turned axes), and the shear added up over each adhesive face as a check of balance.
- This record is the solver piece only. Nothing a customer sees changes: a page, a planner tool and Abaqus and Ansys files of the joint each come as their own pull request, and the page's needs the founder's yes.

## Why (evidence)

- An aluminium joint, tied shells against the same joint meshed in bricks throughout, linear: the loaded end within 1 % and the adhesive's peel and shear at mid-thickness within 3 % of the largest at every station (`test_lap_joint.py`). The same comparison on a longer isotropic joint before this module was written: loaded end within 0.2 %, peel and shear at every adhesive integration point within 0.5 % of the largest in the mean square, peaks within 2.6 %. The same pair followed to its full load (large displacement, the overlap turning): loaded end within 0.03 %, peel and shear at every adhesive integration point within 0.8 % of the largest in the mean square, peaks within 3 %, so the tie holds as the joint turns.
- The held end carries the load to 1e-6 and the shear over each adhesive face is the load within 2 %. Under a ten-thousandth of its load a followed solve is the linear one within 0.2 %.
- A laminated joint of about 1,500 elements, its shells many plies thick, solves followed in a few minutes on four threads.

## Consequences

- A single lap's peel and the offset's bending can be answered, and a team's single-lap model can be recreated and compared.
- The elastic stresses at the adhesive's square ends are singular: a peak at an end node grows as the mesh is refined. An answer quotes the shape along the bond, values off the ends, or a mesh study, never one end value alone.
- Depends on CalculiX's tie and its expansion of composite shells, as the coupon and the wing already do.

## How we will know it was wrong

- A tied model and its all-brick twin differ by more than 3 % at mid-thickness on any joint, or a followed solve and its brick twin part at large rotation.
- A team's model, set up the same, differs from ours by more than the difference their own bonded-contact formulation explains.

## Amendment 1, 2026-12-08 (a command and a report)

**Context.** The API and the agents start fea tools as processes of their own (ADR-0051) and read a JSON answer; the joint had only a Python call.

**Options.**
- An API route that imports the module and solves in the request. Rejected: a followed joint takes minutes, and the API runs solves as tools it can stop whole.
- A command, `python -m anisotropy_fea.lap_joint joint.toml out/`, writing `lap-joint.json`. Chosen.

**Decision.** `joint_report` gives the answer in N, mm and MPa: the load and average shear, the loaded end's displacement at every fraction of the load, the held end's force, the shear carried over each adhesive face, and along the bond at each height the stations, peel and shear in both axes and the largest of each with its place, with a note that the ends are singular. The command writes it and prints one sentence; a table it cannot build is refused in its words with exit code 2. A route, a job and the agent's tool come next, each its own pull request.

**Evidence.** `test_the_command_solves_a_table_and_writes_the_answer_in_millimetres_and_megapascals`: the command's answer is the Python call's to 1e-6.
