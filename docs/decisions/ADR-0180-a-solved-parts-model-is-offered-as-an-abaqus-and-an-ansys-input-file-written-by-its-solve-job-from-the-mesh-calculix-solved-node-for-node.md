# ADR-0180: A solved part's model is offered as an Abaqus and an Ansys input file, written by its solve's job from the mesh CalculiX solved, node for node

- Status: Proposed; a simply supported edge is written to both files, in its own axes where it runs along no axis of the drawing, by [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 7
- Date: 2026-12-04
- Decided by: Founder, 2026-12-01 ("the benchmark should happen within our software, the ansys and abaqus means that when we export to those softwares it should all hold the same", on the export check of every benchmark) | Drafted by: Claude Code
- Related: [ADR-0129](ADR-0129-the-model-on-the-page-downloads-as-a-file-for-the-engineers-own-program-one-writer-per-program-over-the-neutral-model-and-the-ansys-file-is-offered-to-founders-only-until-it-has-run-in-ansys.md), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md), [ADR-0133](ADR-0133-the-public-record-states-no-result-of-a-run-in-abaqus-or-ansys-and-names-no-licence-the-numbers-of-such-comparisons-are-kept-privately.md), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md), `fea/src/anisotropy_fea/part_files.py`, `fea/src/anisotropy_fea/part_job.py`, `api/src/anisotropy_api/main.py` (`part_solve_model`), `components/workspace/part-model-files.tsx`
- Area: fea, api, website

## Context

A coupon's model can be downloaded as an Abaqus and an Ansys input file (ADR-0129), so an engineer can solve it again in the program they trust, and the benchmarks' export check runs those downloaded files unchanged (within 1 % of ours). A part brought as a STEP file (ADR-0169, ADR-0170) offered no such file: its solve wrote only CalculiX's own deck, in a temporary folder. A benchmark whose only route through the product is the part flow (the NASA wing box) could therefore not have its export check, and a customer could not take a solved part to Abaqus or Ansys.

## Options considered

1. **The solve's job writes both files from the model it solved, and the API serves them (chosen).** The mesh, the orientation groups, the plies, the supports and every load as nodal forces are the ones CalculiX was given (`part_solve.Solved`), so the files are the solved model node for node, and a read-back can set either program's displacements beside CalculiX's by node number. The files are two more outputs of a job, stored as its part-result is.
2. **A separate route meshes the part again and writes the files on request**, as the coupon's model route does. Rejected: a part's mesh takes Gmsh and seconds to minutes, so it would need a job of its own, and a second mesh is not guaranteed to be the solved one, so the download could differ from the answer on the page.
3. **Hand CalculiX's own deck over.** Rejected: CalculiX's dialect is not Abaqus's (`*EL PRINT, GLOBAL=YES`, a layer's orientation by name only), and it says nothing to Ansys.

## Decision

- `anisotropy_fea.part_files` writes `part-abaqus.inp` (S8R, a flat input file in mm, N and MPa; one `*Orientation` per orientation group, 1 along the region's 0 degree direction projected onto the group's plane and 3 the normal out of side A; a composite `*Shell Section` per group listing the plies from side B up with their angles; `*Elastic, type=LAMINA` with the solve's out-of-plane rule G13 = G12, G23 = E2 / 3; the supports; every load as `*Cload`; every node's displacement and each support's reaction printed) and `part-ansys.cdb` (SHELL281; one `LOCAL` system per orientation group as each element's `ESYS`, so a layer's angle is the ply's; the plies as `SECDATA` from the bottom face up; each material's nine constants by the same rule; the same supports and nodal forces; one linear static step; each support's reactions listed and every node's displacement written to `part-ansys-u.txt`). Neither file states a strength: the strength ratios are the engine's. Neither states a transverse shear stiffness (`*Transverse Shear Stiffness`, `SECCONTROL`): CalculiX solves each S8R as a twenty-node brick through the laminate, whose shear comes from the plies' G13 and G23 with no shear factor, so each program is left to make its own from the same G13 and G23 the files state, a difference of element formulation that the export check names, not one of the model. The coupon's and plate's files follow our own shell (ADR-0053), whose shear stiffness is its own, and are not this rule.
- The part's job (`part_job`) writes both beside `part-result.json` as the outputs `abaqus_model` and `ansys_model`; a file that cannot be written is left out with its cause on the console, and the solve stands.
- `GET /v1/part-solves/{job}/model?program=abaqus|ansys` answers a done solve's file as an attachment, read from the job's folder or the store, never as a link; 422 for `step`, 403 for Ansys where it is not offered, 409 before the solve is done, 404 for a solve that kept none.
- The part page shows "The model for your own program" under a solve's details, with one button per file, saved under the part file's own name (`<part>-abaqus.inp`, `<part>-ansys.cdb`).
- `python -m anisotropy_fea.part_files request.json --abaqus RUN.dat --ansys part-ansys-u.txt [--files DIR]` reads what each program printed and sets every node's displacement, the largest, and each point read beside CalculiX's; with `--files` the downloaded files must be the ones this solve writes, character for character. Its numbers for a licensed program stay private (ADR-0133).

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_part_files.py tests/test_part_job.py`: 26 passed (2026-12-04). The tests read both files of a tee (a skin and a web at right angles, two orientation groups, an unsymmetric layup) back: nodes, elements, each group's axes (Ansys's angles turned back into axes within 1e-9), the plies reversed with their angles, the constants, the held nodes and the loads' total. Tables written in each program's printed form from CalculiX's own answer read back with no gap; a program 2 % stiffer reads 2 %; a missing node or total is refused; the command refuses a downloaded file of another mesh.
- `cd api && uv run pytest -q tests/test_part_solves_api.py`: 12 passed, 6 skipped (queue tests without a database), the real tools' test among the passed, its two files served.
- No Abaqus or Ansys run of these files yet: UNVERIFIED in either program until the export check runs them.

## Consequences

- A solved part can be taken to Abaqus or Ansys, and a benchmark solved in the part flow can have its export check.
- Each solve stores two more files, about 0.6 MB and 1.7 MB for a part of 3,644 elements.
- The chat does not offer the files yet, and the part agent's tools (ADR-0177) do not list them; a later slice can.

## How we will know it was wrong

- Abaqus or Ansys refuses either file as written, or the export check finds a displacement more than 1 % from ours on a converged mesh for a reason in the file (an orientation, a layer order, a constant), not in the element formulations.
- A solve's files differ from the model the part-result describes (another mesh or setup): the `--files` check refuses them.
