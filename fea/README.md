# anisotropy-fea

The finite element layer (ADR-0029). It reads the Abaqus input decks the team builds for coupon models and solves them on the engine's laminate stiffness with its own membrane kernel, so the two can be compared number for number. The theory behind every number is in [docs/theory.md](docs/theory.md), with the function that computes each equation.

## Run

```powershell
cd fea
uv sync --locked
uv run pytest -q -ra tests ../engine/tests
uv run python examples/deck_summary.py checks/decks/coupon-2x8-grips-im7-8552.inp --units mm-MPa
uv run python examples/solve_deck.py checks/decks/coupon-2x8-grips-im7-8552.inp --units mm-MPa
uv run python examples/plot_deck.py checks/decks/coupon-2x8-grips-im7-8552.inp --units mm-MPa --out ../.local/fea/checks/plots
```

`export_vtk.py` writes the solved model as a `.vtu` file for ParaView (points: displacement, reaction; cells: strains, section forces, failure indices with the worst ply, every ply's material-axis stresses), so the result can be rotated, probed and coloured like in any finite element tool. `plot_deck.py` draws the mesh and deformed shape, the three strain fields, the axial section force and the first-ply-failure map as one PNG (matplotlib, a development dependency). Write the pictures of a team deck to `.local/`, never into the repository.

The team's own decks go in `.local/fea/<coupon>/from-team/<date>/` (git-ignored; their materials may be proprietary; layout in ADR-0036 and the `workspace-layout` skill). `tests/test_local_tension_deck.py` runs against the team's deck in `.local/fea/X840PW-UNT-L1/from-team/<date>/` (found by `paths.team_deck`) when it is there and is skipped, with the reason shown, when it is not.

## A coupon in one command

`tools/run_coupon.py` takes a coupon from its filled-in input form to its package (ADR-0049). It runs the steps of the case page's Rebuild section: the specs, the decks, the next attempt, our kernel, the CalculiX twin, the record (gauge probes only) and the package. Then it adds the attempt's row to the case page and lists the files to open in Abaqus/CAE, PrePoMax and ParaView. It needs CalculiX and refuses before writing anything without it. It also takes a values file, the form's rows as one JSON object as the workspace sends them (ADR-0046 amendment 3), runs the setup check of `anisotropy_fea.checks` first and refuses a blocked one, rewrites a progress file after every step (`--progress`), and keeps the checklist and the preview in the attempt's `run/studio/` (ADR-0051).

```powershell
uv run python tools/run_coupon.py <filled form>.xlsx --run-by "<role>"            # a new coupon
uv run python tools/run_coupon.py <filled form>.xlsx --run-by "<role>" --replace  # after changing the form
uv run python tools/run_coupon.py <coupon> --run-by "<role>"                      # again, on the specs as they are
uv run python tools/run_coupon.py <values>.json --run-by "<role>"                # the same rows as the workspace sends them
```

`tools/weekly_coupons.py` is the weekly check of the coupons on this machine (ADR-0114): each coupon under `../.local/fea/` is copied, re-solved in the copy by `run_coupon.py --every-test --no-pdf`, and every compared value, ours and CalculiX's, set beside last week's (`../.local/weekly/snapshots/`), so a change to the code that moves a team number is seen. The coupons themselves are never touched. On Windows, `scripts/weekly-coupons.ps1 -Register` runs it on Sundays with today's main from a worktree of its own, and a notification says when something moved. A coupon whose last record is older than its deck is solved all the same and gets its first snapshot (ADR-0114 amendment 1).

## Units

An Abaqus deck carries no units. `read_deck(path, units)` requires `units` to be `"mm-MPa"` or `"m-Pa"` and converts coordinates, thicknesses, moduli, strengths, prescribed displacements and loads to SI base units on entry (ADR-0002). A missing or unknown statement is refused (ADR-0003). When a converted modulus falls outside 1 GPa to 1000 GPa the reader warns that the statement is probably wrong.

## What is read, and what is refused

The subset is exactly what the team's Abaqus/CAE coupon decks use. Anything else raises `DeckError` with the line number; nothing is skipped silently. Output requests (`*Preprint`, `*Restart`, `*Output`, `*Node Print`, `*El Print`, `*Node Output`, `*Element Output` and their relatives) cannot change the solution, so they are skipped and listed in `Deck.ignored_keywords`.

| Keyword | Read | Refused |
| --- | --- | --- |
| `*Heading`, `*Part` / `*End Part` | stored; one or more parts | nested parts |
| `*Node` | `label, x, y[, z]` in a part or in the assembly (reference points) | `nset=`, non-rectangular `system=`; any `z != 0` (the membrane is flat) |
| `*Element, type=` | `S4`, `S4R`, `S4R5`; `label, n1, n2, n3, n4`; `elset=` | every other type |
| `*Nset`, `*Elset` | `instance=`, `internal`, `generate`; multi-line lists; a repeated name is one set | `unsorted` |
| `*Orientation` | any right-handed frame in the plate's plane: a unit `a` with `a_z = 0`, `b` = z cross `a`, an optional rotation `3, angle`; the angle from x to local 1 becomes the section's rotation (ADR-0065) | an `a` out of the plane or not of unit length, a `b` other than z cross `a`, a rotation about axis 1 or 2, `system=`, `definition=` |
| `*Shell Section` | `composite` with layer lines `t, nip, material, angle[, name]` and `symmetric`; or `material=` with `t[, nip]` | `offset`, `nodal thickness`, `*Shell General Section`, `*Membrane Section`, `*Solid Section` |
| `*Material` / `*Elastic` | `type=LAMINA` with `E1, E2, nu12, G12, G13, G23`; `type=ENGINEERING CONSTANTS` (nine values on two lines; E3, nu13 and nu23 belong to the thickness direction and are recorded as not used); isotropic `E, nu` | other types, temperature or field dependence |
| `*Density`, `*Expansion`, `*Conductivity`, `*Specific Heat` | skipped and recorded with the reason: a linear static step with no temperature change uses none of them | `*Fail Strain` (it would change the maximum strain criterion's limits), `*Temperature`, every other material behaviour |
| `*Fail Stress` | one line `Xt, Xc, Yt, Yc, S[, f*[, sigma_biax]]`, stored as written | several lines |
| `*Assembly` / `*Instance` | one assembly; an instance moved in the plate's plane and turned about an axis along z, in Abaqus's order (the move, then the turn about the axis in the assembly's frame); the part's nodes are read where the assembly has them, and a section that names an orientation turns with the instance (a section with none keeps the assembly's x) | a move along z, a turn about any other axis |
| `*Surface` | `type=NODE` with weight 1; `type=ELEMENT` with one or more lines `element set, side` (SPOS, SNEG, E1 to E4) | other types, other weights |
| `*Coupling` + `*Kinematic` | dofs 1 and 2 coupled; the reference node's rotations fixed by a `*Boundary` | `*Distributing`, `*Structural`, `influence radius`, a free in-plane dof or reference rotation |
| `*Step` / `*Static` | one linear static step | `nlgeom=YES`, `perturbation`, a second step, other procedures, `*Static` parameters |
| `*Boundary` | `target, first[, last[, value]]`; `ENCASTRE`, `PINNED`, `XSYMM`, `YSYMM`, `ZSYMM`; targets are assembly sets, a part's set as `Instance.Set`, `Instance.label` or an assembly node label | `type=` other than displacement, `amplitude=`, `op=`, antisymmetry types, nonzero values on dofs 3 to 6 |
| `*Cload` | `target, dof, value` on dofs 1 to 5 (3 to 5 go to the flat shell, ADR-0053) | `amplitude=`, `follower`, dof 6 |
| `*Dload` | `element set or Instance.label, P, pressure`: a uniform pressure on the shell, positive along the element normal as Abaqus applies it (ADR-0053 amendment 1); the flat shell solves it | other labels |
| `*Dsload` | `surface, P, pressure` on a face (SPOS pushes toward -z, SNEG toward +z); `surface, EDNOR \| EDSHR \| EDTRA, force per length` on an edge (into the element, along the edge in the element's node order, along the normal), turned into nodal forces; `op=`, `follower=` | `EDMOM`, `TRVEC` and every other label, `amplitude=` |

Two deck habits of Abaqus/CAE are handled on purpose: the same set name defined twice is unioned, and a reference node listed inside its own coupled node set is dropped from the coupled nodes with a note in `Deck.notes`, since Abaqus runs such a deck as written.

## The kernel

Four-node isoparametric plane-stress elements whose stiffness is the laminate membrane matrix `A` from the engine, 2 by 2 Gauss integration, sparse assembly, kinematic couplings as dof aliasing (every coupled node translates with its reference node, so the reference node's reaction is the sum over the region), prescribed displacements by partitioning, sparse LU solve, reactions as the residual, element strain at the centroid and the Gauss points, section forces `N = A eps`. The layups are symmetric (`B = 0`), the loading is in-plane and the plate is flat, so the bending problem has the trivial solution and the membrane problem is exact for these decks; the kernel refuses a layup whose `B` does not vanish, a singular system (a free rigid-body motion), a node in no element, and prescriptions that conflict through a coupling. A deck that bends, carries a pressure, prescribes or loads a degree of freedom out of the plane, or has an unsymmetric layup goes to the flat shell kernel instead (`shell.py`, ADR-0053): the same four-node element with five degrees of freedom per node, MITC4 transverse shear tying, the laminate's `A`, `B`, `D` and shear-corrected transverse stiffness, pressures as consistent nodal forces; `kernel.solve_deck` dispatches. Its cases (`bend-*`, `plate-*`, `strip-*`) come from `tools/plate_closed_forms.py`. Validation cases live in `checks/cases/` and are run by `tests/test_fe_validation_cases.py`; the format is documented at the top of `src/anisotropy_fea/cases.py`.

## Models from a spec

A coupon model is generated from one TOML file in its test folder, `checks/<test>/` or, for our models of the team's coupons, the local `../.local/fea/<coupon>/`, never committed (ADR-0030, ADR-0036, ADR-0042): kind (`unnotched_tension`, `open_hole_tension`, `compression`, `shear_pm45`, `three_point_bending`, `four_point_bending`, `plate`), dimensions, mesh controls, layup, material from the engine's cited library or explicit constants with stated out-of-plane constants, grips (`nodal` or `coupling`, on the end rows or the whole tabs), loading by displacement or force, probe points and output requests; a `plate` lists `[[supports]]`, `[[loads]]` and `[[regions]]` over named regions instead of grips and a loading (ADR-0054). Every key is required and every invalid combination is refused by name; the format is documented at the top of `src/anisotropy_fea/spec.py`.

```powershell
uv run python examples/build_model.py checks/unnotched-im7-8552/unnotched-im7-8552-coupling.toml --out ../.local/fea/checks/unnotched-im7-8552/runs/kernel
```

writes the complete deck (`<spec>-abaqus.inp`: part, elements, sets, composite section, material with citations in the header, reference nodes and couplings when asked, step, boundaries, loads, output requests), a model preview (`<spec>-model.png`), then reads the deck back with our own reader, solves it with the kernel, and writes the result figure, the `.vtu` and `summary.txt`. Built today: unnotched tension and compression coupons on the structured mesher, open-hole coupons on a Gmsh transfinite O-grid (`mesher.gmsh_open_hole_plate`, optional extra `mesh`: `uv sync --extra mesh`; ADR-0030, amendment 3), and three- and four-point bending coupons resting on two support lines, pinned in their plane at the centre node of each, pushed by their loading nose(s) (ADR-0053; `checks/three-point-im7-8552/`), and plates held and loaded on named regions, pressures included (ADR-0054; `checks/plate-pressure-isotropic/`). Shear coupons follow. Each spec's generated decks live in its test folder's `decks/` (rewrite them with `tools/regenerate_decks.py`); the tools are described in [docs/installation-fea-tools.md](../docs/installation-fea-tools.md).

The studio's questions to the package run as one command each (ADR-0051): `uv run python tools/studio_tool.py check <values>.json --out <dir>` writes the setup checklist and the preview; `coupons` lists every coupon on the machine; `values <coupon>` reads a coupon's spec back into its rows; `fixtures <values>.json --out <dir>` adds a kernel solve's fields and explanation for the browser tests; `import <model>.inp --units <system> --out <dir>` takes a deck someone else wrote (ADR-0105, `anisotropy_fea.imported`): import.json says `refused` with the reader's line, `read` or `solved` and what was read and skipped, with the preview, the fields and the explanation beside it when there are any. `uv run python tools/export_form_definition.py` writes the form's rows as `lib/coupon-form-definition.json` for the website (`--check` reports drift; a test does too).

The team states a coupon on the coupon input form instead (ADR-0046): `uv run python tools/coupon_form.py` writes the blank Excel form, and `uv run python tools/coupon_from_form.py <filled form>.xlsx` checks it, names every problem by its row, and writes the coupon's two specs, its `team/<date>/` folder and its case page under `../.local/fea/<coupon>/`.

## CalculiX, the independent solver

```powershell
uv run python examples/run_calculix.py checks/unnotched-im7-8552/unnotched-im7-8552-nodal.toml --out ../.local/fea/checks/unnotched-im7-8552/runs/calculix
```

writes the CalculiX deck (`write_calculix`: S8R composite shells, four-field layer lines, one `*ORIENTATION` per ply angle, ENGINEERING CONSTANTS with the spec's out-of-plane constants, numeric boundaries, `*NODE PRINT` totals and `*EL PRINT, GLOBAL=YES` with COORD), runs the solver found through `ANISOTROPY_CCX` or on PATH (`calculix.run_calculix`), parses the `.dat` (`calculix.parse_dat`) and prints the reactions, probe displacements and strains next to the kernel's on the order-1 twin mesh. The `.frd` opens in PrePoMax (File, Open results). CalculiX refuses what its manual says it cannot do or we have not verified: order-1 composite shells, a reaction at a coupled reference node, a traction on nodal grips. A gripped tab under a force (`[loading] rigid_grip = true`, which the form's specs state) is written held node by node and moved by the travel our kernel finds for the force, because CalculiX ties a shell node by its faces alone (ADR-0030, amendment 7). `plane_stress = true` in `[material.transverse]` writes nu13 = nu23 = 0: CalculiX expands a composite S8R into a single brick, and nonzero through-thickness Poisson ratios then couple the plies' thickness contraction and raise the in-plane stresses, which neither Abaqus LAMINA nor our kernel does (ADR-0030, amendment 1). Use it whenever the reference is plane stress.

A deck our reader has read, such as the team's Abaqus coupon, converts to CalculiX too: `examples/convert_to_calculix.py <deck> --units mm-MPa --nu23 <value> --out <dir>` promotes the mesh to S8R, turns each coupling into direct constraints carrying the reference node's values, rewrites the material with the stated out-of-plane constants (`--plane-stress` for nu13 = nu23 = 0), runs the solver and prints the reactions and centre strain next to the kernel's. The converted deck opens laminated in PrePoMax.

How CalculiX reports composite results (layer order, integration points, axes, shear strain) was detected by running it and is recorded in `checks/calculix-conventions.toml`; the tests repeat the detection whenever the solver is present. `tools/record_from_dat.py` turns a run into a comparison record in the test's `records/` folder (numbers with provenance and both deck digests), and `tests/test_records.py` checks that the kernel reproduces every committed record within its tolerance and floor. The first record and its numbers: [the comparison note](../docs/evaluations/fea/2026-10-15-calculix-first-comparison.md).

## The model for Ansys

```powershell
uv run python tools/studio_tool.py model <values>.json --program ansys --out <folder>
```

writes the model the rows state as a Mechanical APDL input file, `<designation>-ansys.cdb` (`write_ansys`, ADR-0129; `--program abaqus` writes the Abaqus file the same way): the nodes, elements and components as `NBLOCK`, `EBLOCK` and `CMBLOCK`, layered `SHELL181` or `SHELL281` elements, the material and its strength limits, one `SECDATA` line per ply with the angle as the coupon states it (every element points at coordinate system 11, the global one turned 90 degrees about z), the supports, the grips, the loads and one linear static solution. A grip tied to a reference point is written as supports and a coupled set on the grip's own nodes; one whose reference point may turn is refused in words. The tests read every file back command by command (`tests/test_write_ansys.py`) and the open-source `mapdl-archive` reader finds the same mesh.

## Ply stresses and first-ply failure

`recovery.py` pushes each element's strain through its plies with the engine's `ply_surfaces` (zero curvature), giving every ply's strain and stress in laminate and material axes, and checks each ply with the engine's criterion dispatch (`face_strength_ratio`): maximum stress, Tsai-Hill, Tsai-Wu (the deck's `*Fail Stress` sixth value is the interaction term; refused without it) and maximum strain (refused: a deck carries no strain limits). The smallest ratio over the mesh is the first-ply-failure factor on the applied displacement or load; ties between identical plies resolve to the first element in deck order and the bottom-most ply. A deck without `*Fail Stress` is refused by name.

## Layout

```
src/anisotropy_fea/   abaqus_reader.py (tokenize, parse_deck, read_deck), model.py (Deck and records, validate_deck, to_si), units.py,
                      mesh.py (mesh_from_deck, section_stiffness), membrane.py (the kernel: element, constraint_map, assemble, solve_membrane),
                      results.py (MembraneSolution), recovery.py (element_ply_states, strength_ratios, deck_f12_star),
                      cases.py (validation case format, compare, disagreements)
docs/theory.md        every equation and the function that computes it, with code markers
tests/                reader, units, element, solve, recovery, validation-case, theory-marker and local-deck tests
models/<test>/        the models we show the team: spec(s), decks/, records/, README (models/README.md)
checks/              proofs that are not team models: cases/, decks/ (tiny fixtures), the IM7/8552 regression set, the Kirsch plate (checks/README.md)
examples/             deck_summary.py, solve_deck.py
```

## A coupon's or a plate's shape and STEP file

`anisotropy_fea.coupon_shape` draws the spec a coupon or a plate states as solids in Gmsh's OpenCASCADE, without cutting a mesh, and writes them as a STEP file in millimetres (ADR-0146). The laminate is one solid at its whole thickness: the outline the mesh is cut from (`geometry`, `dogbone.Outline`, the hole at `mesher.hole_centre`), extruded by the sum of the model's ply thicknesses, with z = 0 at mid-thickness. Bonded tabs are four more solids when the coupon states their thickness, with the bevel it states; a coupon that gives only the gripped length gets no tab. Every solid is named, and the file's header states each part's layup, ply count, thickness and material, because a STEP file holds no plies. It needs the optional extra `mesh`:

```
uv run --extra mesh python tools/studio_tool.py model <values>.json --program step --out <folder>
```

writes `<designation>.step` and, in `model.json`, the part table in the coupon's units. `model.json` says `unavailable` and no file is written where Gmsh is not installed, and `refused` with the reason, in the coupon's units, for a shape the model does not state (tabs that reach a dog-bone's fillet, a bevel longer than the tab) or a size under 0.001 mm, which the kernel is not asked to draw: every size of every kind is a row of one table (`coupon_shape.DRAWN_SIZES`). The setup check for a shape (`checks.shape_checklist`) judges the rows, the spec, the material and the plies and leaves pending the ten items it words from a built model (identity, units, geometry, material, laminate, constraints, load, mesh, criterion, probes). A setup whose mesh would pass 100,000 elements is blocked for a shape as for every file, from its rows (`spec.MOST_ELEMENTS_STATED`, ADR-0086 amendment 2). Names are written as ISO 10303-21 strings (`wing_shape._step_string`), so any character reads back as itself. `tests/test_coupon_shape.py` reads every kind's file back and holds its outline, its thickness and its hole against the model and the mesh's corner nodes to 1e-6 mm (a midside node of a second-order mesh lies on the chord between its corners, so on a curve it is off the outline by the chord's sagitta), and its volume against the outline's area times the thickness. The files have been read back by OpenCASCADE only; none has been opened in a CAD program yet.

## A flat panel read from a STEP file into a plate

`anisotropy_fea.plate_step` reads a STEP file with Gmsh's OpenCASCADE and answers the four sizes of a plate it holds: length, width, thickness and, when the panel has one round through hole at its centre, the hole's diameter (ADR-0147). It needs the optional extra `mesh`:

```
uv run --extra mesh python tools/studio_tool.py --every-test step <file>.step --values <values>.json --out <folder>
```

writes `step.json` and nothing else. `<values>.json` holds the plate's rows as the workspace sends them for a check; every size in the answer is in their units. `read` gives the sizes found, the rows they would set (`length`, `width`, `hole_diameter`, blank for a panel with no hole), the unit the file states, how the length was told from the width, and the layup's thickness beside the file's with the difference. Nothing is changed: the rows are the page's to apply, and the thickness is never one of them, because a plate's thickness is the sum of its plies. `refused` gives the reason, naming what was found: not a STEP file, no solid or several, a solid that is not flat or not of one thickness, an outline that is not a rectangle, several holes, a hole off the centre (with how far), a hole that is not round or does not go through, or sizes the plate's own setup check does not accept at a size row (the check's own words: no limit is set here). What the check would then stop at on another row is told with the sizes (`then`) and refuses nothing.

The file's unit is read from its text before the kernel is asked (`stated_length_unit`): millimetres, centimetres, metres, inches and feet are read, stated as a metric unit or as so many of a metric unit (the measure as `LENGTH_MEASURE_WITH_UNIT` or `MEASURE_WITH_UNIT`), and a file that states no unit, several, or another one is refused. A unit defined as so many of another defined unit (a foot as 12 inches) is refused by name: the kernel does not follow the second definition and reads the numbers as millimetres. Once the panel is read, the corner points the text states, in the unit it states, must span the panel the kernel read (`_confirm_unit`), so a file whose text and shape state different units is refused. The text is someone else's: it is read in one pass (`_plain`), a number written as not a number (`NAN`), an infinite one or one past 1e12 is refused before the kernel sees the file (`_refuse_numbers`), and the kernel is told to open no other file the file names (`Geometry.OCCImportLabels` set to 0 for the read and put back). The kernel converts to millimetres as it reads; the reader sets its target unit itself and puts it back, because the option is the kernel's own and outlasts a session. Sizes are read to 1e-6 mm; a hole counts as at the centre within 0.001 mm (`coupon_shape.SMALLEST_MM`). A check that fails by less than 0.001 mm (`COARSE_MM`) is the rounding of a file written with too few digits: the refusal says the numbers are too coarse to read the panel and to save the file with more digits, not that the part has a chamfer. A check that fails by more, but by no more than the rounding of numbers written as finely as the file's can make, cannot be told from a real shape, and the refusal names both, with how far out it is and the place the numbers are written to: the finest place any of the file's point coordinates is written to (the hole's centre among them), in millimetres by the unit the file states, and the finest of its direction components (`Written`); a check may be out by as much as 2√3 times the points' place plus the directions' place times the panel's size corner to corner (`Written.out`). A hole off the centre is named both ways when it is off by no more than √3 times the place its points are written to past the centre's tolerance (`Written.centre_mm`: the hole's centre and the corners' mean each out by half a place in each of three coordinates), 0.0044 mm in an inch file written to four decimals and 0.044 mm to three. Further out it is the shape, refused as what it is: a hole off the centre in a file written in full is refused as off the centre, not as too coarse. The panel may lie anywhere. A hole runs from face to face, so where the panel has one its axis is the thickness: along the file's axes, when the hole runs along z or along the panel's smallest side (a hole along another side is refused as not running through the thickness), and turned, when a flat face lies across it. With no hole, lying along the file's axes it is read as the workspace draws a plate, its thickness along z, when its span along z is its smallest; else, when its span along x or y is at most a third of each other span, it stands on its edge in the file, as a CAD program with y up draws a flat panel, and that span is its thickness (`plate_step.THIN`); else it is refused with its three sizes, because the file does not show which side is its thickness. Thirds and ties are compared within the size tolerance, so 2.2 mm is a third of 6.6 mm. Turned any other way it is read only when its thickness is at most a third of each other side, and refused otherwise. Lying as the workspace draws a plate (thickness along z, sides along x and y), the side along y is the length; otherwise the longer side is the length. Of the plates this package writes (width along x, length along y, thickness along z): every one with a hole reads back as itself, whatever its proportions; one with no hole reads back when it is no thicker than it is wide and long; one with no hole that is thicker than it is wide or long is refused with its three sizes, unless its width or its length is at most a third of each other side, when it lies in its file as a panel standing on that edge would and is read as one: that side for its thickness and its thickness for its width (4 wide, 100 long and 12 thick reads as 100 long, 12 wide and 4 thick; 10 long, 100 wide and 40 thick as 100 long, 40 wide and 10 thick). The preview is where that shows: it states the file's thickness beside the layup's ("The file is 4 mm thick and the layup is 12 mm (8 plies): the file is 8 mm thinner.") and that the panel is taken as turned; read into a plate whose layup is not set, nothing is compared and nothing shows it. `tests/test_plate_step.py` holds the three lists (`PLATES_WRITTEN` read back to 1e-6 mm, `PLATES_WRITTEN_THICKER_THAN_WIDE` refused, `PLATES_WRITTEN_ON_THEIR_EDGE` read on their edge) and the rule that divides them by proportions and hole (`what_becomes_of`), and files drawn with OpenCASCADE directly: turned in space, in each unit, and each refused shape. The reader is not part of `serve`: a file from outside is read by a process of its own, which the API stops when it takes too long, and which ends itself a little later (`studio_tool.py step --limit-s`, `hold_to`) when the API is no longer there to stop it. No file from a CAD program has been read yet.

## A wing's shape and STEP file

`anisotropy_fea.wing_shape` builds a wing file's parts (the engine's wing description, ADR-0115) as surfaces at their mid-thickness in Gmsh's OpenCASCADE, writes them as a STEP file in millimetres with every part named, and meshes them with four-node shells (ADR-0116). It needs the optional extra `mesh`:

```
uv run --project fea --extra mesh python -m anisotropy_fea.wing_shape engine/examples/example-wing.toml wing.step --mesh 20
```

prints each part's layup, thickness, area and mass. A STEP file holds no thickness or plies: a CAD program's thicken feature turns each surface into its solid. The wing file may also be the same description as JSON, and `--parts parts.json` writes the part table in the file's units: that is how the wing workspace's Download STEP calls it through the API (ADR-0118). A description the engine or the shape refuses ends with status 2 and its reason on stderr.

## A patch repair's slice and STEP file

`anisotropy_fea.repair_shape` takes a stepped patch repair's file (the engine's description, ADR-0131) and makes two things from the rectangles the engine lists for it. `slice_mesh` meshes one half of the slice through the repair's middle with four-node quadrilaterals on a grid, every element in one part (a laminate ply, the adhesive, a patch ply or a cover ply); it needs NumPy only. A patch bonded on top over a hole (`kind = "external"`, ADR-0131 amendment 1) is meshed and built the same way, a strip patch as slabs across the panel's width. `build_repair_shape` writes every ply and every piece of adhesive as a named solid of the whole repair in its panel to a STEP file in millimetres; it needs the optional extra `mesh`:

```
uv run --project fea --extra mesh python -m anisotropy_fea.repair_shape engine/examples/example-patch-repair.toml --step repair.step
```

prints the mesh's size and, part by part, the area in the mesh beside the area by the description, the bondline that touches the laminate, and each kind of solid's volume beside the description's. `--size 2.5` sets the element size along the slice in millimetres. A STEP file holds shape and names only: a ply's angle is in its name, and its material is not in the file. Nothing is solved here: the next section solves the slice.

## A patch repair's slice in CalculiX

`anisotropy_fea.repair_model` solves the slice of the same repair file in CalculiX (ADR-0132): eight-node plane elements on `slice_mesh`'s grid, graded to an eighth of the bondline's thickness beside every step's end, every ply an orthotropic solid turned to its angle and the adhesive an isotropic one (the engine's `repair.solid`), the laminate's far-field strain across the width, the middle a plane of symmetry and the laminate's bottom face held flat, the load on the panel's end as each ply's far-field stress.

```
uv run --project fea --extra mesh python -m anisotropy_fea.repair_model engine/examples/example-patch-repair.toml --out run
```

prints, beside the hand calculation's, the force the patch carries at every boundary of the lap, the largest shear and peel stress in the bondline (each a mean over a square of adhesive as long as the bondline is thick), the load at the adhesive's elastic limit, every ply's lowest strength ratio and where, and which of the three comes first; `--out` keeps the deck, CalculiX's files and `repair-solve.json`. The file has to state what a solve needs and a hand calculation does not: `nu23` for a unidirectional ply or `E3`, `G13`, `G23`, `nu13` and `nu23` for another, the adhesive's `poisson`, and strengths for the ply check; a solve without them is refused in words. `--cut-faces bonded` counts the adhesive on a flush repair's cut faces as bonded (left open otherwise, as the hand calculation takes it); `--criterion tsai_hill`, `--size` and `--fine` set the ply check and the mesh. Every solve checks itself and is refused otherwise: the forces add up to the load at every station, the strain far from the repair is the laminate theory's, and CalculiX's stresses are the engine's stiffness times its strains. The slice is the strip through the repair's middle, elastic and held flat: it does not count the laminate beside a hole narrower than the panel, a yielding adhesive, or a panel free to bend, and the load at the adhesive's elastic limit is not the repair's strength (`docs/theory.md`, Section 11). It needs CalculiX on the PATH or in `ANISOTROPY_CCX`.

## A patch repair's bond followed until it lets go

`anisotropy_fea.repair_bond` follows the bond of the same repair file past its elastic limit (ADR-0140): the slice's grid, elements, holds and load, with the adhesive along every flat bond as pairs of nodes that carry a law of two straight lines in peel and in shear (a strength and a fracture energy each), solved by this package's own plane solver (`bond_solver.py`) along the path by the energy the bond spends. No CalculiX is needed.

```
uv run --project fea --extra mesh python -m anisotropy_fea.repair_bond engine/examples/example-patch-repair.toml --out run
```

prints the load at which the bond first softens and where, and the load at which it lets go in this model with the length of bond softening and parted; `--out` keeps `repair-bond.json`, which also holds the bond's state by stretch and the path's curve. The file has to state what a solve needs and, for its adhesive, `shear_strength`, `peel_strength`, `peel_energy` and `shear_energy`. Every ply stays elastic, so the load is not the repair's strength. The theory is `docs/theory.md`, Section 12; the checks are `tests/test_bond_solver.py` and `tests/test_repair_bond.py`, and two runs in MOOSE are kept in `checks/bond_cases/`.

## A patch repair carried until it cannot hold the load

`anisotropy_fea.repair_plies` loads the same slice with its plies able to fail beside its bond (ADR-0141): a break across the fibres and a crack along them, each softening over its own fracture energy in a band one element wide. It holds a load until the damage stops growing, raises it, and closes in on the largest load the slice holds. The panel's end moves as one (amendment 1).

```
uv run --project fea --extra mesh python -m anisotropy_fea.repair_plies engine/examples/example-patch-repair.toml --out run --meshes 3
```

prints the first softening, the load the slice carries in this model and the smallest it does not, what had failed at the largest load held, and with `--meshes` the same repair on finer meshes; `--out` keeps `repair-plies.json`. One mesh of the example takes about four minutes on four cores. The file has to state what following the bond needs and, for each ply material, its five strengths and the four energies `fibre_tension_energy`, `fibre_compression_energy`, `matrix_tension_energy` and `matrix_shear_energy`. Plies parting from each other are not followed, so the load is not the repair's strength. The page runs it as a job, one mesh at a time (`--finer`, `--seconds`, `--most`, `--result`, `--progress`). The theory is `docs/theory.md`, Section 13; the checks are `tests/test_ply_damage.py` and `tests/test_repair_plies.py`.

`anisotropy_fea.repair_files` writes the same slice for two other solvers and reads them back (ADR-0132 amendment 1):

```bash
uv run --project fea --extra mesh python -m anisotropy_fea.repair_files engine/examples/example-patch-repair.toml --out run
uv run --project fea --extra mesh python -m anisotropy_fea.repair_files engine/examples/example-patch-repair.toml --abaqus run/example-patch-repair-abaqus.dat --ansys run/example-patch-repair-ansys.txt
```

The first writes `<name>-abaqus.inp` (Abaqus/Standard, CPE8R) and `<name>-ansys.cdb` (Mechanical APDL, PLANE183 in plane strain), the model CalculiX solves, node for node; run them yourself (`abaqus job=<name>-abaqus interactive`; Mechanical APDL in batch with the `.cdb` as its input, which writes the table `<name>-ansys.txt`). The second solves the slice in CalculiX, reads Abaqus's `.dat` and the Ansys table through the same reading, and prints every reported number three ways with the largest gaps. A file's results are refused unless they are this model's: every element present, and the program's stress the engine's stiffness times its own strain. Abaqus prints four figures and Mechanical APDL keeps seven, so agreement is to those figures. The files share the model's assumptions; they check the solver, not the model.

## A wing in CalculiX

`anisotropy_fea.wing_model` checks the same wing file with finite elements (ADR-0117): the shape's mesh as S8R composite shells carrying every ply and the core, the root clamped, every flight case of the envelope as a sum of four solved load patterns, each ply's strength ratio by the engine's criterion outboard of a root zone one web height long, each skin and web panel between ribs buckling as the engine's Ritz plate under its loads in the model, the first six vibration modes, the box's shear center and torsion stiffness, and a flutter estimate on that section (`anisotropy_engine.wing.flutter`). `--skins box` keeps only the skins between the spars, the hand calculation's box:

```
uv run --project fea --extra mesh python -m anisotropy_fea.wing_model engine/examples/example-wing.toml --mesh 40 --skins box --modes
```

prints every case beside the hand calculation, in about 20 s at 40 mm. The equations are in `docs/theory.md` Section 10.

`anisotropy_fea.wing_check` is the same check as a job runs it from the wing page (ADR-0119): the skins between the spars, one report in the wing file's units (`wing-check.json`: the lowest margins by the model and by hand, every case side by side, the wing as a beam, the modes, flutter and panel buckling), the progress after each stage and the outcome at the end, as `tools/run_coupon.py` writes them. A description the engine or the model refuses ends `refused` (exit 2):

```
uv run --project fea --extra mesh python -m anisotropy_fea.wing_check wing.json --out check --result outcome.json --progress progress.json
```

## Abaqus field reports

The team exports results from Abaqus/CAE as CSV field reports (Report > Field Output). `abaqus_report.read_field_report` reads one quantity (S11, S22, S12 or Mises; one row per element and section point, repeated header blocks allowed, `IntPt` must be 1 so the value is the centroid's, the layer taken from the section-point text with layer 1 at the bottom), `report_quantities` maps several into the record tables (`nan` for a component not exported, which the comparison skips; Mises into `ply_mises`), and `tools/record_from_report.py` writes the record. Records of the team's decks stay under `.local/fea/<coupon>/comparison/` and are checked by `tests/test_local_tension_deck.py` when present. Format samples and the round-trip test: `tests/test_abaqus_report.py`.

The same reports come out of an ODB without the GUI (ADR-0045): `tools/abaqus_extract_fields.py`, run under `abaqus python`, writes one CSV per quantity in that layout (every section point the field holds, one per layer, rows sorted, LF line endings, SHA-256 printed), the reactions as `<job>-RF.csv` and the provenance as `<job>-extract.json`; it refuses what it would otherwise have to guess (several steps, instances or frames, several section points in a layer without `--layer-point`, a full-integration shell). `anisotropy_fea.abaqus` finds the command (`ANISOTROPY_ABAQUS`, then `abaqus` on PATH), runs a deck (`run_abaqus`) and the extraction (`extract_fields`); `tools/run_abaqus.py` solves a spec, exports its fields and writes the record against the kernel into an attempt's `run/abaqus/`. Every generated deck is valid Abaqus/Standard input as written (ADR-0045 amendment 2): one variable per `*El Print` table (Abaqus allows nine per table and refused the combined `SF, SE` and `S, E` of a composite shell) and no line over 256 bytes (Abaqus counts the bytes of the UTF-8 file, so a long heading comment is wrapped); the run tool's deck is the spec's deck in `decks/`, byte for byte. Tests: `tests/test_abaqus_extract.py` (the script's plain parts, no Abaqus needed) and `tests/test_abaqus.py` (the runner; the solve skips without Abaqus).

## A model sent from Abaqus

A model comes in as one zip, the exchange bundle (ADR-0094; `anisotropy_fea.bundle`, version 1): a `manifest.json` (the format's version, the deck system as stated, who wrote it and when, each file with its size and SHA-256), the deck Abaqus solved, every element and ply in `tools/abaqus_every_output.py`'s columns and, when there are any, the reactions, the model as built in Abaqus/CAE and its journal. `open_bundle` checks the whole bundle before anything is read from it and refuses it with every reason at once: a file the manifest does not list, a path that leaves the bundle, a size or digest that does not match, a key or role version 1 does not know. Nothing in a bundle is executed; a journal is text. The module uses the standard library only, so the connector can run it under Abaqus's own Python.

```
uv run python tools/abaqus_upload.py pack --deck <job>.inp --every-output <job>-every-output.csv --rf <job>-every-output-RF.csv --units mm-MPa --out <bundle>.zip
uv run python tools/abaqus_upload.py check <bundle>.zip
uv run python tools/abaqus_upload.py compare <bundle>.zip --ours <package>/4-results/ours-every-output.csv --our-deck <our deck>.inp --json <result>.json
```

`compare` puts a bundle beside a run of ours from that run's own files; nothing is solved. The model is compared item by item (`equivalence.deck_equivalence`), after a coupon drawn elsewhere is moved onto ours, and the results by the rules of `tools/compare_every_output.py`, ADR-0089's acceptance. A model on another mesh is compared without its mesh (`equivalence.equivalence_without_mesh`: the outline, the element type, the section, the layup, each ply's constants), each of its gauge elements beside ours nearest its centroid, and at the reaction; its free length is reported, not judged. Two material constants that are one number written to six significant digits count as the same, and the item says so: Abaqus/CAE writes an input file's material lines with six digits. A bundle in the other deck system is converted first. The exit code is the verdict (0 agrees, 1 differs or incomplete, 2 refused or out of scope), and `--json` holds what a page will show: beside the tables, a `summary` with how many places differ, the model's items counted, and for each zone the quantity with the largest difference, its place and both numbers, which the run's card reads as it is (ADR-0094, step 6). Four such results of the public D3039 check are kept in `tests/fixtures/abaqus/` for the page's tests and pinned by `tests/test_abaqus_upload.py`; after a change that is meant to move them, rewrite them with `ANISOTROPY_WRITE_FIXTURES=1 uv run pytest tests/test_abaqus_upload.py -k fixtures`. Tests: `tests/test_bundle.py`, `tests/test_abaqus_upload.py`.

The connector writes the bundle on the machine that has Abaqus (ADR-0094, step 2; `tools/anisotropy_connector.py`). It is ten files kept in one folder, the standard library and Abaqus's own modules only (four for the command, two for the menu in Abaqus/CAE, step 8, three for a click on the site, amendment 1, and `tools/anisotropy_build.py`, which builds a coupon in Abaqus/CAE from data, amendment 4), with "Set up Anisotropy.bat", a README, `SECURITY.txt` (`tools/anisotropy_security.txt`: what it installs, reads and sends, for whoever decides whether it may be installed) and `SHA256SUMS.txt` in the zip; `connector` below writes them as one zip to hand over. The zip of a version is the same bytes wherever it is written, and `tools/connector-releases.json` records its SHA-256 (amendment 3): after changing any of these files, raise the version in `anisotropy_connector.py`, `anisotropy_link.py`, `anisotropy_plugin.py`, the note's first line and the record, and record the checksum `connector` prints. The site hands out only the recorded zip. The workflow "Connector release" publishes a version with a build attestation.

```
uv run python tools/abaqus_upload.py connector --out anisotropy-connector.zip
abaqus python anisotropy_connector.py <job>.odb --units mm-MPa
abaqus cae noGUI=anisotropy_connector.py -- <job>.odb --units mm-MPa --cae <model>.cae
abaqus python anisotropy_connector.py --watch <folder> --units mm-MPa [--send <the API's address> --token-file <file>]
```

The first Abaqus command reads the ODB (`abaqus_every_output.read`), takes `<job>.inp` from beside it and writes `<job>-anisotropy.zip`; it uses no seat of Abaqus/CAE. The second also reads the `.cae`, from a copy in a temporary folder because opening a `.cae` changes the file, and adds the model as built as `<job>-model.json` (the parts with their layups ply by ply, the materials, the sections, the assembly, the steps with what each boundary condition, load and output request is in them, the constraints; what could not be read is named under `not_read`) and the `.jnl` beside the `.cae`. Under Abaqus/CAE put the ODB first, and read the line the command prints: Abaqus/CAE ends with exit code 0 whatever happened. `--units` states the deck system, which an Abaqus model does not carry. Nothing is sent unless asked: the command writes one file. With `--send <the API's address>` (step 5) the bundle then goes to `POST /v1/connector/uploads` with the upload token from `--token-file` or `ANISOTROPY_UPLOAD_TOKEN`, never from the command line and never printed; the address is https or this machine, a redirect is not followed, and the command prints the upload's id and the verdict, or why it was not sent (the bundle still on the disk; the script ends with 1, which Abaqus's launcher on Windows turns into 0, so the line is the answer). Tests of the sending: `tests/test_connector_send.py`, over a socket on the same machine. From Abaqus's own Python it has been tried against a stand-in server, both commands (ADR-0094, the eighth trial); over https it is UNVERIFIED. `check` counts what the model file holds; the comparison is made on the deck and never on that file. Tests: `tests/test_anisotropy_connector.py`, with the two readers that need Abaqus replaced. The two trials inside Abaqus, both routes, are in ADR-0094's evidence.

With `--watch <folder>` (step 8) the command stays and does the same for each job as it finishes in the folder: a job has finished when its `.sta` ends with Abaqus's "completed successfully" and its `.lck` is gone. Jobs that had finished before the watch started are left alone unless `--existing`; a job Abaqus did not complete, and an ODB with no `.sta`, are said once. What was done for each ODB (its size and time, the bundle, the upload's id or the reason) is kept in `anisotropy-watch.json` in the folder, so none is sent twice and a job run again is taken again. `--every` sets the seconds between looks (5), `--once` looks once. One job's refusal does not end the watch. It runs under `abaqus python` only.

The menu in Abaqus/CAE (step 8) is the same folder copied into `abaqus_plugins` in the user's home directory: `tools/anisotropy_plugin.py` registers Plug-ins > Anisotropy > "Open from Anisotropy..." and "Send to Anisotropy..." as kernel plug-ins, and `tools/anisotropy_menu.py` is what they do. Open asks for a coupon file, the data Send to Abaqus left in `Anisotropy/<coupon>/` in the home directory (the format `anisotropy-coupon/1`), offering the newest, checks it field by field and builds it with `tools/anisotropy_build.py`; it runs no script, and a build script downloaded from a run's page is run with Abaqus's own File > Run Script (amendment 4). Send asks for the ODB, the units and, to send, the address and the file that holds the upload key; it reads the model as built from the open session (the model the job of the ODB's name was created for, no `.cae` opened or saved), reads the ODB from a copy so the one on the screen stays open, and then does what the command does. The answers, never the key, are kept in `.anisotropy/connector.json` in the home directory. Every line is shown in the message area. Tests: `tests/test_connector_watch.py`, `tests/test_anisotropy_menu.py`.

A click on the site (ADR-0094 amendment 1), Windows: `tools/anisotropy_setup.py` (run as `abaqus python anisotropy_setup.py`, or by "Set up Anisotropy" in the zip) copies the folder to `abaqus_plugins/anisotropy` in the home directory, registers the link type `anisotropy://` for the user alone with a command that names a Python it has tried, the helper and the link, and keeps where Abaqus's command is; `--remove` undoes it. `tools/anisotropy_link.py` is the helper: it takes `anisotropy://pair?code=...&site=...` (after a yes to a box that names the site and the account, the code is swapped for an upload key kept in `.anisotropy/upload-key.txt`) and `anisotropy://open?run=...` (the run's coupon is fetched with the key as data, `GET /v1/connector/runs/<id>/coupon`, checked by `anisotropy_build.check` before anything is written, kept as `<coupon>-coupon.json` in `Anisotropy/<coupon>/` in the home directory, and `abaqus cae script=anisotropy-start.py` is started there), and nothing else. Nothing the site answers is run: the site reads the numbers and names from the head of the run's stored build script (`api/src/anisotropy_api/abaqus_coupon.py`) and `tools/anisotropy_build.py` makes the calls the script's body makes, which `tests/test_anisotropy_build.py` sets side by side (amendment 4). `tools/anisotropy_start.py` hands over to `anisotropy_menu.opened_from_the_site`, which builds the coupon and sends the results of its job back to the run when Abaqus/CAE says the job completed; no other model is sent by itself. What that callback says is held and shown in the message area by the window's own side (`tools/anisotropy_plugin.py`, from `.anisotropy/messages-<the window's name>.txt`), because a print from the kernel can hold back the answer to a click made at that moment. Tests: `tests/test_anisotropy_link.py`, `tests/test_anisotropy_setup.py`, `tests/test_anisotropy_menu.py`. Tried on Windows against a stand-in site (the eleventh to thirteenth trials, ADR-0094 amendment 1).

The way out is a build script (ADR-0094, step 3; `anisotropy_fea.write_cae_script`): from the same model the input deck is written from, a script that Abaqus/CAE runs to build the coupon as a native model to edit, with its sketch, partitions, material, composite layup, grips, step, seeds, structured mesh, output requests and a job.

```
uv run python tools/abaqus_build_script.py <coupon>.toml --out <coupon>-build.py
abaqus cae noGUI=<coupon>-build.py -- save=<coupon>.cae
```

In Abaqus/CAE itself it is File > Run Script, which adds the model and its job to the open session and saves nothing (this route is not yet checked by us; the terminal route is). The script adds one model and one job, stops when either name is taken and never saves over a file. It covers the unnotched tension coupon on a structured mesh, with nodal or coupled grips, and refuses anything else with the reason. The package of such a coupon carries it as `2-our-model/abaqus/<coupon>-build.py`, and a run reports it as the output `abaqus_build`, which the run's card offers as a download. Tests: `tests/test_write_cae_script.py`, against a stand-in for Abaqus/CAE. The round trip (built by the script, solved, sent back by the connector, compared) is in ADR-0094's evidence.

The whole round trip is three tools on the machine that has Abaqus (ADR-0094, step 4; `tools/abaqus_tools.py`): `build` (Abaqus/CAE runs the build script and saves the model with its job's input file), `run` (the job, in the foreground) and `send` (the connector's bundle with the model as built, then the comparison with our own solve of the same spec). One coupon, one work folder.

```
uv run python tools/abaqus_tools.py state <coupon>.toml --folder <work>
uv run python tools/abaqus_tools.py plan  <coupon>.toml --folder <work> --tools build run send
uv run --project ../api python -m anisotropy_api.abaqus_round_trip "build this coupon in Abaqus and compare" --coupon <coupon>.toml --folder <work>
```

Each tool is one fixed command of Abaqus (ANISOTROPY_ABAQUS, or `abaqus` on PATH) whose names our code derives from the spec; no shell is used and no argument is free text. A tool whose output is already in the folder is refused, a chain with a gap is refused whole, and Abaqus/CAE's exit code is never taken for success: the files are. Every call goes to `<work>/abaqus-tools.json` with the command as run, the time and each file's SHA-256. Until uploads exist, `send` compares on the same machine and writes `<job>-comparison.json`; the exit code is the comparison's (0 agrees, 1 differs, 2 refused). The third line lets the assistant choose among the three from a sentence (it names tools and nothing else; with the assistant off, every step left runs). Tests: `tests/test_abaqus_tools.py`, with Abaqus replaced by a stand-in that leaves the files Abaqus leaves, and `api/tests/test_abaqus_round_trip.py`.

## Model comparison documents

Every comparison record gets its own typeset document, separate from the manual: `uv run --project fea python docs/models/build.py <record.toml>` from the repository root writes a self-contained LaTeX file and, with Tectonic, the PDF (ADR-0031). It holds the spec and deck headers, the kernel's solution figure, the engine's classical laminate theory hand check (`report.laminate_check`: the laminate as a uniaxial test with free lateral edges, from the deck's section and gripped node rows), the kernel theory with its code, the reference solver's provenance and conventions, the mapping and judging code, every compared number with its error (`report.comparison_rows`, `report.summarize`), and the reading note `<record>.md` written beside the record. Section 4 of each document is a step-by-step rebuild guide for Abaqus/CAE and PrePoMax generated from `report.model_facts` (the deck's extents, partition lines, seeds, sets, constraints, boundary conditions, ply stack with z positions and output requests), with an evidence tag on every value. Documents of committed records go to `docs/models/build/`; documents of local records stay in `report/` beside the record (ADR-0032). See [docs/models/README.md](../docs/models/README.md).

The component card is [docs/components/fea.md](../docs/components/fea.md); what the team must export for a comparison is in [docs/abaqus-export-recipe.md](../docs/abaqus-export-recipe.md).
