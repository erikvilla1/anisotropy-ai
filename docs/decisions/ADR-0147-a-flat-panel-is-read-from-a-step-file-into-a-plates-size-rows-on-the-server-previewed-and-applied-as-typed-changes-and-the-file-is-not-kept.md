# ADR-0147: A flat panel is read from a STEP file into a plate's size rows on the server, previewed and applied as typed changes, and the file is not kept

- Status: Proposed
- Date: 2026-12-01
- Decided by: Founder, 2026-11-30 ("Read a CAD file in (STEP)", his choice of what to build next; "First slice: a flat panel with holes from a STEP file becomes a plate model in the workspace, as a draft pull request with a lesson."). Where the control sits, the limits, the tolerances, which side is the length, what is refused, the route, that the file is not kept and every wording are the drafter's | Drafted by: Claude Code
- Related: [ADR-0146](ADR-0146-a-coupon-or-a-plate-leaves-the-workspace-as-a-step-file-of-one-solid-per-part-at-its-real-thickness-and-the-layup-goes-with-it-as-a-part-table.md) (the STEP file the product writes, read back here), [ADR-0143](ADR-0143-a-models-setup-is-changed-through-typed-tools-in-the-api-that-the-page-the-mcp-server-and-the-workspaces-planner-share-and-the-server-keeps-its-versions.md) (the typed changes and their preview), [ADR-0113](ADR-0113-each-settled-change-to-a-setup-is-kept-as-a-version-in-the-browser-with-who-made-it-why-and-its-runs-answer-and-going-back-is-a-new-version.md) (versions), [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (the layout), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the chat's question banks), [ADR-0116](ADR-0116-a-wings-shape-is-built-by-gmsh-opencascade-from-the-same-description-as-surfaces-at-mid-thickness-and-its-step-file-names-every-part.md) (Gmsh's OpenCASCADE), `fea/src/anisotropy_fea/plate_step.py`, `fea/tools/studio_tool.py`, `api/src/anisotropy_api/main.py`, `components/workspace/step-file.tsx`
- Area: fea, api, website, assistant

## Context

- A plate in the FEA workspace is stated by rows: length, width, the layup, and at most one round hole at its centre (`hole_diameter`). Its thickness is the sum of its plies. Since ADR-0146 a plate leaves as a STEP file; nothing read one in.
- The mesher cuts one hole, at the panel's centre (`mesher.hole_centre`). A hole elsewhere, or several, has no row and no mesh yet.
- A STEP file holds shape, names and the unit its lengths are in. It holds no plies. A file from a CAD program is untrusted input: it may be large, malformed, or slow to read.
- Every change to a setup that the product proposes is a typed change, previewed, applied on the digest of the setup it was worked out on, and kept as a version (ADR-0143, ADR-0113).
- Before this record, asked on a plate to "import a step file", the chat offered to open the CAD section, where no file is read.

## Options considered

1. Read the file in the browser (a WebAssembly build of a CAD kernel). No upload; a download of tens of megabytes for every visitor, a second kernel beside the one the fea package uses, and sizes computed on the page, which the product does not allow.
2. Read it on the server in the fea tool, in a process of its own per file, and keep the file with the project. The engineer could read it again later; a customer's CAD file would then be stored, with a migration, retention and deletion to decide, for a slice that needs four numbers from it.
3. Read it on the server in the fea tool, in a process of its own per file, answer the sizes, and keep nothing of the file. Chosen.
4. Mesh the file's own shape (any outline, any holes). The solver's plate is rows, its checks and its supports name a rectangle's edges, and the mesher cuts one centred hole; this is the next slice's work, not a reader's.

Which side is the length: always the longer side (simple; a plate the product wrote with its width the longer would come back turned), or the side along y when the panel lies as the workspace draws a plate, else the longer. Chosen: the second, so every file the product writes reads back to itself.

Where the changes are applied: the page sets the rows itself (no version says where they came from), or the typed changes of ADR-0143 on the kept project. Chosen: the typed changes, with the page's own rows only where the service keeps no project.

## Decision

- **What is read.** One solid that is a flat panel of one thickness with a rectangular outline, placed and turned anywhere, with no hole or one round through hole whose centre is within 0.001 mm of the panel's (`CENTRE_TOLERANCE_MM`, the smallest size the product draws). It answers length, width, thickness and the hole's diameter. Sizes are compared to 1e-6 mm.
- **The length** is the side along y when the panel lies as the workspace draws a plate (thickness along z, sides along x and y), else the longer side. The preview says which rule was used.
- **Units.** The unit is read from the file's own text before the kernel is asked: millimetres, centimetres, metres, inches and feet are read. A file that states no length unit, several, or another one is refused; none is assumed. Sizes are answered in the plate's units.
- **The thickness is never applied.** The preview states the file's thickness beside the layup's, and the difference in plain words ("the file is 1.03696 mm thicker"), or that the layup is not set yet.
- **What is refused**, each with what was found, and nothing changes: not a STEP file or one that cannot be read; no solid, or several; not flat or not one thickness; an outline that is not a rectangle (rounded corners, a notch, a slot); more than one hole; a hole off the centre (with how far, along each side); a hole that is not round or not through; sizes the plate's own check refuses at a size row, in the check's own words. No new limit on a size was written. A check that would then stop at a row the file does not set is told with the preview and refuses nothing.
- **Off-centre and several holes are the next slice.** They need a hole's position as rows and a mesher that cuts them; this record builds neither and refuses both by name.
- **Where it runs.** `studio_tool.py step` in a process of its own for every file, never the warm worker, in its own process group, stopped whole at the live solver's time limit (30 s). At most two files are read at one time; the next is answered 429. The file's name is never sent and never used as a path: the API writes the bytes as `shape.step` in a folder of its own and removes the folder.
- **The limit** is 5,000,000 bytes, the limit of the other file that travels as base64 in JSON (`FORM_LIMIT_BYTES`), held while the body is streamed (413).
- **Nothing of the file is kept.** The run record holds its size, its SHA-256 and the setup's digest. The name stays in the browser and in the version's reason ("Read from panel.step"), which is the project's own.
- **The route** is `POST /v1/imported-shapes`: the setup and the file in, the sizes, the typed changes that would set the rows (`length`, `width`, `hole_diameter`; a row already equal is left out), their lines and the digest out. It changes nothing.
- **The page.** "Read from a CAD file (STEP)" under the plate's size rows in the Geometry step of the model tree. The preview is a table of each size row, now and from the file. Apply saves the project, previews the same changes on the server (`setup-changes`), applies them on that preview's digest by "you" with the reason, and takes the server's answer; a setup changed since, or a preview that no longer says what was shown, applies nothing. Where the service keeps no project the rows are set in the browser and the version carries the same reason. A preview of a plate since edited is put away.
- **The chat.** On a plate, a question about bringing in a CAD or STEP file is answered in fixed words that point to the control; other CAD programs' own files are told to be saved as STEP.

## As built (2026-12-01)

- `fea/src/anisotropy_fea/plate_step.py` (`read_plate_step`, `stated_length_unit`), `fea/tools/studio_tool.py` (`step`), `fea/tests/test_plate_step.py`, `fea/README.md`.
- `api/src/anisotropy_api/main.py` (`import_shape`), `live.py` (`LiveSolver.read_step`, `STEP_AT_ONCE`), `setup_tools.py` (`size_changes`), `schemas.py`, `api/tests/test_step_read_api.py`; CI's fea job runs that file with the real tool.
- `lib/step-file.ts`, `components/workspace/step-file.tsx`, `components/workspace/tension-screen.tsx`, `lib/studio-api.ts`, `lib/chat-about.ts`, `tests/step-file.test.ts`, `tests/model-file.test.ts`, `tests/assistant-questions/step-in.json`, and one scenario each in `tests/browser/studio.spec.ts` and `tests/browser/workspace.spec.ts`.
- Difference from the plan: none in scope. One fix beside it, found by the browser scenario: the reason said for a change (ADR-0113) was dropped when the page took more than 6 s to draw the changed model, or when the timer of a value typed just before fired first. The reason is now timed when the change is seen and is kept for the change it was said for (`saidFor`, `seenChanged` in `lib/model-versions.ts`); this holds for the assistant's changes too.

## Why (evidence)

- Round trip: every plate the product writes as STEP reads back to its length, width, thickness and hole to 1e-6 mm, through the package and through both routes: `fea/tests/test_plate_step.py` (`test_every_plate_the_product_writes...`, `test_the_round_trip_through_the_tool...`) and `api/tests/test_step_read_api.py` (`test_a_plate_the_product_writes_reads_back_to_the_same_sizes_through_both_routes`).
- Files drawn another way (Gmsh's OpenCASCADE directly): turned and moved in space; millimetres, centimetres, metres, inches and feet; and refused, each with its words: rounded corners, two holes, three holes with one at the centre, an L-shape, a notch, a parallelogram, two solids, a loose surface, a hole 0.5 mm off the centre, a curved shell, a ball, a round bar, a disc, a hole that does not go through, a slot, a square cut-out, a countersunk hole, a step in thickness, a chamfered edge (`REFUSED` in `fea/tests/test_plate_step.py`).
- A hole 0.0009 mm off the centre is read and one 0.0011 mm off is refused (`test_a_hole_within_a_micrometre...`).
- `cd fea && uv run pytest -q tests/test_plate_step.py`: 112 passed. `cd api && uv run pytest -q tests/test_step_read_api.py`: 47 passed (45 passed, 2 skipped as CI's fea job runs it, without a database). `npm test`: 656 tests, 655 pass, 1 skipped (2026-12-01).
- End to end on 2026-12-01, the built page against the local API with the real reader: a panel drawn 12 by 6 by 0.1 in with a 0.25 in hole, turned in space and stated in inches, previewed as 304.8 by 152.4 mm, 2.54 mm thick, hole 6.35 mm, "the file is 1.07696 mm thicker" than the 8-ply layup, and applied as a version "Read from wing panel rev B.step"; a panel with two holes and one with its hole 0.5 mm off the centre were refused with those words. Each read took 0.8 to 0.9 s.
- The size limit, the time limit, the two-at-once limit, a reader that dies, and that no answer names a folder of the machine or the kernel's error: `api/tests/test_step_read_api.py`.
- UNVERIFIED: no file written by a CAD program (SolidWorks, CATIA, NX, Fusion, FreeCAD) has been read; every test file is drawn by Gmsh's OpenCASCADE, the kernel that reads it. The reader process has a time limit and no memory limit. The chat's answers were checked by the banks' own tests (check 1); the real-model check (ADR-0121, check 2) was not run.

## Consequences

- A plate's sizes can come from the part's own CAD file, and the version says which file.
- The engineer picks the file again to read it again: nothing of it is on the server.
- The reader accepts less than CAD programs draw: a panel with rounded corners is refused, not approximated.
- The API depends on Gmsh for one more route; without it the route answers 503 and the control says the file could not be read.
- Each read costs a process start (0.8 to 0.9 s measured locally); two at a time is the ceiling.

## How we will know it was wrong

- A flat rectangular panel saved by a common CAD program is refused or read to other sizes than it was drawn with: the reader's rules or tolerances are wrong for real files.
- Engineers ask to read the same file again without picking it, or to see which file a plate came from beyond its name: keeping the file needs deciding.
- Most refusals in the run records are off-centre or several holes: the next slice is due.
- A read reaches the time limit or the service runs out of memory on a file under the size limit.
