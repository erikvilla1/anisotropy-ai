# ADR-0030: Coupon models are generated from a parametric spec, and CalculiX is the independent reference solver

- Status: Accepted; amendment 5 (2026-11-08) bounds the twin's size for SPOOLES and keeps a stopped run's files; amendment 6 (2026-11-08) reads the .frd for what a viewer shows and puts CalculiX's numbers beside ours on the page; amendment 7 (2026-11-17, not yet confirmed by the founder) lets a coupon under a force be compared: its twin's top grip moves as one, written for CalculiX as the travel our kernel finds for the force; amendment 8 (2026-12-02, not yet confirmed by the founder) refines a hole's mesh with the element size below the default size and has the limit's advice name an element size; amendment 9 (2026-12-02, not yet confirmed by the founder) prints no COORD and reads a point's ply from its number, so a laminate of any number of plies runs, and the SPOOLES warning counts elements; amendment 10 (2026-12-02, not yet confirmed by the founder) meshes every hole with the rows that resolve it, within the element limit, and has the setup say where the peak beside a hole reads low; amendment 11 (2026-12-02, not yet confirmed by the founder) keeps the twin's normal straight on a membrane run, a stiff normal in CalculiX, so it checks our kernel like for like, its out-of-plane stresses and strains never compared; amendment 12 (2026-12-04, not yet confirmed by the founder) answers an open-hole coupon whose laminate's peak beside the hole is past 4.219, the largest its default hole mesh is measured for, "Not known yet" where no ply fails, until a rule that refines the hole until its reading settles replaces that bound; amendment 13 (2026-12-05, not yet confirmed by the founder) is that rule: an open-hole coupon's rows round its hole are refined by 1.5 until the estimated error left in its answer is under 0.5 %, within the element limit, "Not known yet" with the series where it does not settle, CalculiX checking our kernel on the rows as built, and amendment 12's bound left to the edit-by-edit preview; the coupon specs amendment 4 committed, built to the team's test design, leave the repository and its history by [ADR-0042](ADR-0042-course-keys-and-team-models-stay-off-the-repository.md); the X840-Z60 material record stays
- Date: 2026-10-15
- Decided by: Founder, accepted 2026-10-26 ("FEA method (7)", choosing which groups of the proposed records to accept) | Drafted by: Claude Code
- Related: ADR-0029 (finite element phase; amendment 3 below), ADR-0001, ADR-0003, ADR-0007, ADR-0018, ADR-0021, `fea/src/anisotropy_fea/{spec,mesher,femodel,write_abaqus}.py`, `fea/validation/specs/`, [installation of the tools](../installation-fea-tools.md), risks R-15 to R-18
- Area: fea

## Context

The founder wants finite element models created by us, with everything a model includes: mesh, sets, layup, materials, grips, loads, step and output requests, and wants to see them. ADR-0029 planned to compare our kernel with the team's Abaqus runs, but no Abaqus is available to the product (inventory 2026-10-15), and the team has exported no results. [Correction 2026-10-24: Abaqus is now an optional second reference for internal comparison, run without the GUI (ADR-0045). CalculiX stays the reference that needs no licence.] CalculiX is a free solver that reads an Abaqus-style deck. The founder's choices on 2026-10-15: CalculiX is the independent reference solver beside our kernel; models come from a parametric spec in code; the first models are unnotched tension, open-hole tension, compression or in-plane shear, and three- or four-point bending. CalculiX itself creates no models; a mesher and a writer do.

Facts from the CalculiX manual that bind the design (read 2026-10-15, version 2.7 and 2.18 pages of the same manual):

- `*SHELL SECTION, COMPOSITE` is for S8R (and S6) elements only; a layer line is `thickness, <unused>, material[, orientation]`; the layer order (first line bottom or top) is not stated ([*SHELL SECTION](https://web.mit.edu/calculix_v2.7/CalculiX/ccx_2.7/doc/ccx/node238.html)).
- An S8R is expanded into one C3D20R brick; a composite shell has two integration points per layer through the thickness; each layer's local x axis is the projection of its `*ORIENTATION` first axis onto the shell; a drilling rotation or moment is removed with a warning; reaction forces cannot be written to the `.frd` for composites ([S8 and S8R](https://www.feacluster.com/CalculiX/ccx_2.18/doc/ccx/node41.html)).
- `*KINEMATIC` constrains dofs 1 to 3 only, a `*COUPLING` surface must be face-based, and "Selecting RF on *NODE PRINT does not work for the reference node"; `*NODE PRINT` does not calculate forces induced by multiple point constraints (manual pages `*COUPLING`, `*KINEMATIC`, `*NODE PRINT`, read by the planning agent; page addresses in the plan file).
- `*ELASTIC` types are ISO, ORTHO, ENGINEERING CONSTANTS and ANISO; there is no LAMINA; ENGINEERING CONSTANTS takes `E1, E2, E3, nu12, nu13, nu23, G12, G13` and `G23, temperature` (manual page `*ELASTIC`).
- `*EL PRINT` prints in the orientation's local system by default and globally with `GLOBAL=YES`; `COORD` prints the integration point coordinates (manual page `*EL PRINT`).
- Ubuntu 24.04 packages `calculix-ccx` 2.21; PyPI `gmsh` 4.15 ships Windows and manylinux wheels; PrePoMax ships a portable Windows zip bundling CalculiX with a GUI ([PrePoMax](https://prepomax.fs.um.si/)).

## Options considered

How models are made:

1. **By hand in a GUI** (PrePoMax or Abaqus/CAE), exported as decks our tools read. Flexible; every model a manual, unversioned artefact; the structure of each deck differs.
2. **From a parametric spec in code** that generates the complete deck: reproducible, digest-stable, versioned, tested, the same mesh to every solver; costs a spec format and writers.
3. **Only the team's decks** (status quo): nothing to compare until the team exports.

The reference solver:

1. **Abaqus**: unavailable.
2. **CalculiX**: free, Abaqus-like deck, composite shells, installable in CI; S8R only for composites; grips cannot be reference-node couplings if the reaction is wanted.
3. **None**: the kernel checked only against the engine and closed forms; no independent finite element check.

Element strategy for one mesh in two solvers:

1. **Twin decks from the same corner nodes**: S4R for our kernel and Abaqus, S8R for CalculiX; the bilinear-against-quadratic difference stays in every comparison.
2. **An eight-node element in the kernel**, so one S8R deck runs everywhere; one element routine, a reader extension.

Grips in the CalculiX deck:

1. **Direct nodal constraints** on the grip node sets, reactions by `*NODE PRINT, TOTALS=YES` on those sets; our kernel already proves this equals a coupling whose reference rotations are fixed.
2. `*COUPLING`/`*KINEMATIC` to a reference node: the manual says the reference node's reaction cannot be printed.
3. `*RIGID BODY`: the manual says its reaction "will not be correct".

Out-of-plane constants, which CalculiX's three-dimensional law needs and Abaqus's LAMINA partly needs:

1. **Stated in the spec** (G13, G23, nu23, and either a declared transverse-isotropy rule or explicit E3 and nu13).
2. Silently E3 = E2, nu13 = nu12: excluded by ADR-0003.

## Decision

Option 2 for model creation, option 2 for the reference solver, option 1 now and option 2 later for the element strategy, option 1 for grips, option 1 for the out-of-plane constants. A spec (`fea/validation/specs/*.toml`, format in `fea/src/anisotropy_fea/spec.py`) names the kind, dimensions, mesh controls, layup, material (the engine's cited library or explicit constants) with its out-of-plane constants, grips (nodal or coupling; on the end rows or on the whole tabs), loading (displacement or force), probes and output requests; everything is required and every invalid combination is refused by name. `femodel.build_model` makes the solver-neutral model in SI; `write_abaqus` writes the deck our reader and Abaqus take, and the CalculiX writer, runner and `.dat` parser follow in the next chunk. Meshes come from our structured mesher now and from Gmsh for the open hole next. Committed specs use public library materials; a spec with a licensed material would be refused for committing by the tests (R-16). Chunks, in order: A1 spec, mesher, model, Abaqus writer, preview and solve (this record); A2 Gmsh open hole and the Kirsch case; B CalculiX writer, runner, parser, the conventions detection run (layer order, integration-point order, orientation, shear-strain convention) before any composite comparison, and the first comparison records; C compression and shear records; D bending in CalculiX only; E the eight-node element; later the Abaqus records when the team exports.

## Why (evidence)

- The manual pages listed in the context: they set S8R-only composites, the reaction-force limitation of couplings, the missing LAMINA type and the per-layer orientation rule.
- `fea/tests/test_write_abaqus.py`: a generated deck round-trips through our reader with no error and no note, the nodal and coupled grip models give the same displacements and reaction, a free-lateral-edge generated coupon reproduces the engine's mixed-solver strain to 1e-10, force control balances the reaction to 1e-6 N; `fea/tests/test_spec.py`: twenty-one invalid specs refused by name; results in the chunk A1 evaluation note.
- CalculiX 2.22 (PrePoMax v2.6.0 bundle) ran the generated unnotched coupon with no warnings; the conventions were detected by running it (`fea/validation/records/_calculix-conventions.toml`: first layer line is the bottom ply, two integration points per layer, points numbered by z level, global axes with per-ply orientation honoured, tensor shear strain); the first comparison record passes with the largest difference 0.3 % (reaction 16162 against 16212 N), ply stresses at the centre within 0.1 %; beside the grip the element types differ by up to 20 % on small components, reported in the note and excluded from the record ([comparison note](../evaluations/fea/2026-10-15-calculix-first-comparison.md)).
- Installation on the founder's machine done ([tools](../installation-fea-tools.md)); CI's apt step and Gmsh: UNVERIFIED until run.

## Consequences

Easier: every comparison model is reproducible from a short file and its SHA-256; one mesh goes to every solver; the founder opens the generated deck in PrePoMax or Abaqus/CAE and the results in ParaView; the team's decks remain inputs we read. Harder: two optional external tools (CalculiX, Gmsh) with version drift; a conventions file per CalculiX major version before any composite comparison; the reader must learn S8R before one deck serves both solvers; bending exists in CalculiX only until the kernel has bending. The team's grip idiom (couplings to reference nodes) is kept in the Abaqus deck but has no CalculiX counterpart with a readable reaction.

## How we will know it was wrong

If the conventions detection run gives different layer or point orders across CalculiX versions, the mapping is not stable and composite comparisons need the `.frd` route instead. If the reaction at shell constraint nodes in CalculiX does not balance (the manual's multiple-point-constraint caveat), switch to `*SECTION PRINT`. If a needed geometry cannot be built as a transfinite O-grid, add the OpenCASCADE route. If a customer's first real need is three-dimensional, the kernel stays as is and CalculiX carries it.

## Amendment 1, 2026-10-16 (plane stress for the CalculiX material)

**Context.** Our generated model of a team coupon ran in CalculiX stiffer than our kernel in reaction force while the centre strains agreed (numbers in a local note (ADR-0042)); the first comparison note attributed such gaps to the bilinear-against-quadratic element difference. A note from the founder reported the team's Abaqus model at a lower maximum stress than our CalculiX run (as reported to us, UNVERIFIED) and proposed the cause: CalculiX expands a composite S8R into one twenty-node brick, and the through-thickness Poisson ratios of its three-dimensional law (nu13, nu23, which Abaqus LAMINA does not have) lock the plies' different thickness contractions together. Checked in the `.dat`: at the gauge centre every ply carried a through-thickness stress, of opposite signs in plies of different angle, and the axial stress exceeded classical laminate theory. The same deck rerun with nu13 = nu23 = 0 removed the through-thickness stress and brought the reaction force to the kernel's within the element difference (numbers in a local note (ADR-0042)).

**Options.** (1) A required spec key `material.transverse.plane_stress`: `true` writes nu13 = nu23 = 0 and forbids giving nu23 or nu13; `false` keeps the stated values. (2) Always write zeros: rejected, a three-dimensional comparison (chunk D bending, a future solid model) needs the real constants. (3) Silently zero them when the reference is plane stress: rejected by ADR-0003. (4) Keep the constants and loosen the agreement target: rejected, the gap is a modelling difference the spec can state, not solver noise.

**Decision.** Option 1, in the spec (`spec.py`), the converter (`TransverseChoice(plane_stress=True)`, `convert_to_calculix.py --plane-stress`) and the deck headers, which say when zeros were written. The committed IM7/8552 specs state `plane_stress = false` and keep their record (its E2 and therefore E3 are small, so the coupling barely shows: 0.3 % there). A spec compared with our kernel or with an Abaqus LAMINA model states `plane_stress = true`.

**Evidence.** `fea/tests/test_calculix.py::test_plane_stress_removes_the_through_thickness_coupling_of_calculix_composite_shells` on a made-up fabric-like material (E1 = E2 = 50 GPa, nu12 = 0.05, nu23 = 0.4, [0/45]s, the small fixture mesh): through-thickness over axial stress 0.12 with the constants given, 0.0006 with plane stress; reaction force 4768 N and 4686 N against the kernel's 4724 N (the remaining 0.8 % is the coarse-mesh element difference). The paragraph in `fea/docs/theory.md`, section 1, states the mechanism. Agreement with Abaqus itself remains UNVERIFIED until the team exports numbers.

## Amendment 2, 2026-10-18 (Abaqus field reports as a record source)

**Context.** The team exported their coupon's results from Abaqus/CAE as CSV field reports (Report > Field Output: S11, S22 and Mises at the element centroids, outer section points only) rather than the `.dat` tables or the `odbreport` text the export recipe asked for. These are the first Abaqus numbers for any coupon.

**Options.** (1) Read the CAE CSV report as a third record source (`source = "csv"`): one row per element and section point, repeated header blocks, `IntPt` must be 1, the layer read from the section-point text; a component the team did not export written as `nan` and skipped by the comparison; Mises added as a per-ply group computed by `ply_mises`. (2) Insist on the `.dat` or `.rep` routes: rejected, the team's workflow produces reports and the numbers are the same. (3) Average multi-point reports to a centroid value: rejected, refused instead until a report of that kind exists (ADR-0003).

**Decision.** Option 1: `abaqus_report.py` (`read_field_report`, `report_quantities`), `tools/record_from_report.py`, the record grammar's `nan` and `ply_mises`. A record of the team's deck stays under `.local/abaqus/comparisons/` (material not public, R-16) and is checked by `tests/test_local_tension_deck.py` when present; a committed round-trip test feeds the kernel's own numbers through the CAE format.

**Evidence.** The 2026-10-18 comparison (`.local/abaqus/notes/abaqus-csv-vs-kernel-2026-10-18.md`, numbers not public): the two agree at the gauge centre and over the gauge (20 to 60 mm of 80), and differ in the one element row beside each tab line, a singular corner where S4R and the bilinear element differ and neither converges. The reports also settle three items the export recipe had marked UNVERIFIED: values at the centroid (`IntPt` 1), `Layer = 1` is the bottom ply (`SNEG`), and the outer-ply S11, S22 are in the ply's material axes. `fea/tests/test_abaqus_report.py`: the reader, ten refusals by line, the nan mapping, and the round trip to zero disagreements at 1e-9.

## Amendment 3, 2026-10-19 (the Gmsh O-grid for open-hole coupons, chunk A2)

**Context.** Chunk A1 built rectangles with the structured mesher; the open-hole coupon (ASTM D5766 proportions) needs a mesh around a hole. The design above chose a transfinite butterfly O-grid in Gmsh over OCC plus recombination for reproducibility.

**Options.** (1) Gmsh builds the corner nodes of the O-grid blocks (four annular blocks around an inner square of `ring_ratio` hole radii, the rectangular blocks around it, split at the tab lines) and our code adds the midside nodes and finds the named sets from coordinates, the same code as the structured mesher. (2) Let Gmsh make the order-2 mesh and the physical groups: rejected, its midside nodes on the arcs would not be at the chord midpoints that `Mesh2D` checks and our S8R twin deck assumes, and the sets would depend on Gmsh's group bookkeeping. (3) Write the O-grid in NumPy without Gmsh: rejected for this chunk, Gmsh is the route for the shapes to come (notched, tapered, bonded coupons) and the plan named it.

**Decision.** Option 1: `mesher.gmsh_open_hole_plate` (`gmsh` is the optional extra `mesh`, `uv sync --extra mesh`, 4.15.2 on the founder's machine and in CI). Gmsh coordinates are rounded to 1 pm and nodes and elements are renumbered by position, so a generated deck's text does not depend on Gmsh's internal numbering or on the platform; the committed decks are checked against their specs by `tests/test_open_hole.py` whenever Gmsh is installed. The spec refuses `nx`, `ny` and tabs that would reach the inner square by name. Two specs: `open-hole-im7-8552` (the D5766 coupon, 3168 elements, with its CalculiX record) and `open-hole-isotropic-kirsch` (a wide plate, d/w = 0.05, under a force, 7056 elements, for the Kirsch validation case).

**Evidence.** `fea/tools/kirsch_hole.py` against the Kirsch closed form (Timoshenko and Goodier, chapter 4) at the kernel's centroids, far-field stress 100 MPa: the hoop stress beside the hole is 8.6 % of the far-field stress below the closed form on a coarse mesh (1484 elements), 3.5 % at 5760, 1.8 % at the committed 7056 (first layer 0.15 mm), 1.0 % at 13416, so the bilinear element converges to it; two radii out and in the far field every component is within 0.44 % of the far-field stress. The case tolerance is 2 % relative, with the three small components (a few percent of the far-field stress) left out and the reason written in the case. The CalculiX record `open-hole-im7-8552-calculix` passes at 3 % (floor 2 %) on reactions, displacements and the gauge probe; beside the hole the two formulations differ in the small strain components (reading note), which stays UNVERIFIED until chunk E.

## Amendment 4, 2026-10-20 (committed specs may cite a licensed reference; the team's coupon material is the material we prove the engine on)

**Context.** The decision above said "committed specs use public library materials" and `fea/tests/test_spec.py` admitted only `open-publisher` and `public-domain`. The team's coupon material, X840-Z60, entered the library on 2026-10-18 from Z. M. Chen's 2015 UC San Diego dissertation (Tables 3.1 and 3.2), rights class `licensed-reference`: the copy was read through the cofounder's university access and no public copy was confirmed. Until this amendment the committed tension, compression and open-hole specs used IM7/8552 as a public stand-in, and our twins of the team's coupon stayed under `.local/`.

**Options.** (1) Keep the public-only rule and the IM7/8552 stand-ins; the team's coupon never leaves `.local/`. (2) Admit any library record whose values may be cited publicly under ADR-0018, so `licensed-reference` joins the two public classes: the spec names the record, the deck header and the generated document cite it by table and page, and nothing from the source is copied. (3) Admit every library material including `user-supplied`: rejected, a customer's or a supplier's confidential data has no public citation.

**Decision.** Option 2, decided by the founder on 2026-10-20: the engine is proved on the material of the problem at hand, the team's X840-Z60 coupon, and IM7/8552 is used only when a problem calls for it. `test_spec.py` admits the three citable classes; the specs `tension-coupon-x840-nodal` and `tension-coupon-x840-coupling` (the team's tension coupon; its design is local, ADR-0042), their generated decks and the CalculiX record `tension-coupon-x840-nodal-calculix` with its reading note move from `.local/fea/*/tension-coupon/` into `fea/validation/`. The committed name keeps the local test name `tension-coupon` (ADR-0032). The team's own deck, results and exports remain theirs and local. The IM7/8552 specs and records already committed stay as evidence of the public ladder; no new IM7/8552 case is added unless a problem needs that material.

**Evidence.** The deck header and the document's rebuild section print the library record, its rights class and every value's table and page (`femodel.py`, `docs/models/rebuild.py`); ADR-0018's policy table allows individual recorded values with table and page for a licensed reference; the dissertation PDF is under git-ignored `References/`. Evaluation note: `.local/notes/evaluations/fea/2026-10-20-x840-coupon-committed.md` (local, ADR-0042).

## Amendment 5, 2026-11-08 (the twin's size is bounded for SPOOLES; a stopped run says why and keeps its files; asked for by the founder)

**Context.** On 2026-11-08 a cofounder's hosted job stopped in CalculiX with "fatal error in GPart_makeYCmap ... bad input" from SPOOLES, and the page said only "run_calculix.py exited with code 1"; the deck and console were gone with the container. The founder: the error must be explained and the product made trustworthy. Reproduced the same day from the coupon's spec (AS4/8552 [45/90/0]s, 0.5 mm plies, 50 by 20 mm, 4000 S8R elements, 6 plies): SPOOLES fails in CalculiX 2.22 (PrePoMax's build) and in 2.21 (the image), with the form's G13 = G23 = 100 MPa and with 4,500 MPa alike; PaStiX solves the deck in 1.4 s; SPOOLES orders the same coupon at 2975 elements (17,850 layer bricks, 41,496 equations) and below, at 40 by 50 elements (12,000 bricks), and the open-hole check's Gmsh mesh of about 25,000 bricks (50,162 equations), so the failure is not a size rule: one structured 40 by 100 mesh stops it, for a reason not found. The image's `calculix-ccx` links neither PaStiX nor PARDISO. The iterative solver ends with the grips' totals 4 % apart. No ready Linux build with PaStiX was found (the preCICE and CalculiX forum pages describe building one from source with 8-byte-integer dependencies).

**Options.** (1) Build CalculiX with PaStiX into the image: the right end state, a day or more of build work with risk R-17, deferred and recorded here. (2) Fall back to the iterative solver: rejected on the evidence above (an unbalanced result is not a reference). (3) Coarsen the twin's mesh automatically past the bound: rejected, the twin is the spec's own mesh (this record) and a silent change breaks the comparison. (4) **Warn before the run and explain after** (chosen): the setup check warns on the mesh item when a structured mesh's elements times plies passes the count where SPOOLES failed (`SPOOLES_LAYER_BRICKS = 18000`, between the 17,850 that solved and the 24,000 that failed), naming the count, that the run may stop in CalculiX, and that a coarser mesh solves; a refusal was built first and withdrawn the same day when CI showed the open-hole check's larger Gmsh mesh solving in SPOOLES; `calculix.diagnose` puts our words on the known fatal text (`KNOWN_FATALS`); `run_coupon.script` carries the step's own last line into the job's message; a step's deck, console (`<job>.log`, now always written beside the deck) and status file stay reported when it fails, and the API stores a stopped job's files too. Also noted at setup: a G13 or G23 outside G12/4 to 4 G12 (the form's 100 MPa put CalculiX's reaction 4.6 % from the kernel's, 0.8 % at 4,500 MPa), since the brick uses it and the membrane does not.

**Evidence.** The runs of 2026-11-08 in `fea/checks/calculix-conventions.toml` (image solvers, the SPOOLES bound, the fatal text); `fea/tests/test_calculix.py::test_a_known_fatal_text_gets_our_words`, `fea/tests/test_run_coupon.py::test_a_failing_script_leaves_its_last_words_in_the_message`, `fea/tests/test_checks.py::test_a_twin_too_large_for_spooles_fails_the_mesh` and `::test_a_transverse_shear_modulus_far_from_g12_warns`, `api/tests/test_coupon_jobs_api.py::test_a_stopped_runs_files_go_to_the_store_too`. The count is a measurement on one coupon family, not SPOOLES's limit (the open-hole mesh past it solved; what stops SPOOLES on the 40 by 100 mesh is UNVERIFIED); the sources read: [calculix-build-pastix](https://github.com/rsmith-nl/calculix-build-pastix), [preCICE's PaStiX build page](https://precice.org/adapter-calculix-pastix-build.html), [the CalculiX forum on 2.22 with PaStiX on Ubuntu 24.04](https://calculix.discourse.group/t/trouble-compiling-and-running-calculix-with-pastix-on-ubuntu-24-04/2543).

**What it changes.** The reference solver's role is unchanged; a spec near where the image's solver has failed is warned at setup, and a run it stops says why and keeps its files. Option (1) is the way to remove the failure.

## Amendment 6, 2026-11-08 (the `.frd` is read: CalculiX's numbers beside ours on the page; asked for by the founder)

**Context.** The founder opened the hosted coupon's `.frd` in PrePoMax (2026-11-08) and saw von Mises 1580 MPa at node 68861 and "S11" from -463 to 428 MPa, while the page's Summary said ply S11 1322 MPa and ply von Mises 1316 MPa at element 1164: "not the same as the analysis, not good, need to make this trustworthy". Read from the files: the Summary is our engine's ply stresses in each ply's fibre axes at element centroids (order-1 membrane, coupled grips); the `.frd` is CalculiX's nodal field of the expanded model (one twenty-node brick per element and ply, "8 parts" in PrePoMax), in the global axes whatever the layers' orientation, extrapolated to the nodes, with the three-dimensional von Mises; PrePoMax's "S11" is sigma_xx across the width. Both peak at the free edge of a tab line, a clamped edge whose stress grows as the mesh is refined (1583 MPa nodal against 1322 MPa at the centroid for the fibre-direction stress of the ply along the pull); in the gauge section the two solvers agree within 0.1 % (this record's nodal record, `[expected.ply_stress_local]`; the `.frd`'s gauge SYY is 1196 MPa nodal). None of this was written anywhere: `fea/checks/calculix-conventions.toml` described `*EL PRINT` only.

**Options.** (1) Stop offering the `.frd` (ADR-0036 already keeps it out of the zips): rejected by the founder, the twin must be checkable in PrePoMax. (2) Gauge values only on the page: rejected, the peaks are what an engineer looks for. (3) **Show both, side by side** (chosen by the founder): the page prints the numbers PrePoMax prints, with their nodes, next to ours, says what each is, puts the gauge section where the two agree first, and drops the ply von Mises row, which invited a comparison with another quantity.

**Decision.** `anisotropy_fea.frd` reads the `.frd`'s node, DISP and STRESS blocks and finds what a viewer shows: the largest nodal von Mises, the extremes of SXX and SYY and the largest |SXY|, each with its node and position, and the same within the gauge rows (between the tab lines less a tenth of the gauge length at each end, `record_from_dat.gauge_rows`, for the gripped kinds). `tools/record_from_dat.py` reads the `.frd` beside the `.dat` (`--frd`, `none` to leave it out) and the record gains a flat `[frd]` block; `compare.validate_record` admits it. `anisotropy_fea.calculix_summary` puts the record's reaction (CalculiX's, ours, the difference), its gauge ply stresses (ours and CalculiX's in the fibre axes at the recorded centre element) and the `[frd]` block into the fields' unit system, and `run_coupon.py` writes it as `summary.calculix` into the fields file right after the record step, so the page reads one file; a record without the block gives `frd = null` and the page shows what there is. The Summary (`components/studio/results-view.tsx`): Applied; Reaction, ours and CalculiX's twin with our difference; Gauge section, a table of ours / CalculiX per ply with a mark outside the tolerance; Peaks at the tab line, ours at element centroids and CalculiX's as PrePoMax shows them (von Mises, SYY, SXX at nodes with positions, and the gauge's own); first-ply failure as before; a note on axes, nodes, the clamped edge and the gauge. The conventions file gains `frd_axes` and `frd_layers`.

**Evidence.** The downloaded `IM78552-UNT-L1-nodal-ccx.frd` of 2026-11-08 read with a scratch parser: 89,504 nodes, 17 z levels, von Mises 1580.4 at node 68861 (25, 57, 0) with SYY 1583.5, SXX -463.3 to 428.2, gauge SYY 1196.0, exactly PrePoMax's numbers. Tests, 2026-11-08: `fea/tests/test_frd.py` (a hand-written `.frd`: nodes, a negative value touching its neighbour column, the viewer's invariant, the peaks and their nodes, the gauge rows, the refusals; the public record read into mm-MPa and in-psi; the gauge rows of the public spec), `fea/tests/test_run_coupon.py` (the run tool with the step), `npm run typecheck`. Not yet seen: the live page with a record that holds the block (UNVERIFIED until the next hosted run after the deploy); the regenerated public records gain the block when Part A's regeneration runs them.

**What it changes.** The `.frd` route this record named as a fallback for composites becomes a read of its own, for what a viewer shows, not for the comparison, which stays on the `.dat`'s probe values. ADR-0036's "no `.frd` in the zips" stands; the `.frd` stays a download.

## Amendment 7, 2026-11-17 (a coupon under a force is compared with CalculiX: its twin's top grip moves as one, written for CalculiX as the travel our kernel finds for the force; not yet confirmed by the founder)

**Context.** The founder, 2026-11-17, with two pictures of the hosted site: a user wrote "now change to 10 kN" and clicked Run analysis, and the page said "The analysis stopped during post-processing"; "Why is there an error in the analysis". Reproduced on 2026-11-17 with the coupon of the pictures (T650 / 5320-1 [0/90/0/90]s under ASTM D3039, 2 mm elements, a force of 10000 N): `run_coupon.py` ended with `stopped at CalculiX: ... CalculixWriterError: force control with nodal grips is not written for CalculiX yet: a rigid grip under force needs a reference node`. Our engine had solved the coupon (coupled grips, the force on the top reference point). The form has offered "force" since it was written and the setup check passes it, so every run under a force stopped at the twin, on every coupon; runs under a displacement were not touched. Two things were missing. The twin with nodal grips under a force was a traction spread over the tab's nodes (`consistent_edge_loads` on a region, which is written for an edge), not the rigid tab the coupled model is. And `write_calculix` refused any force on nodal grips.

**Options.** (1) Refuse a force on the form until CalculiX can take it: rejected, a testing machine is as often run to a load as to a travel, and our engine already solves it. (2) Finish a run under a force without the comparison: rejected, every result on the page is shown beside the reference solver's (amendment 6). (3) Tie the top grip's nodes to one reference node in the CalculiX deck (`*EQUATION` on dof 2, or `*RIGID BODY`) and put the force on it: tried and rejected, see the evidence; CalculiX ties a shell node by its two faces only, so the plies between lag at the tab line, the grip travels 0.4 % further than a held one and a quasi-isotropic coupon drifts sideways past the record's floor. (4) Run the twin under a unit displacement and scale CalculiX's numbers to the force: rejected, a record holds what the solver printed (ADR-0007). (5) **State the rigid grip in the spec and the model, and write it for CalculiX as the grip moved by the travel our kernel finds for the force** (chosen): the twin states the user's problem, our kernel solves it as stated, and CalculiX solves the same grip the only way it holds a shell through its thickness. What CalculiX then says is the force it carries at that travel, which is the stiffness comparison a record under a displacement already makes.

**Decision.**
- `[loading] rigid_grip = true` (default false), for force control on nodal grips only: the bottom grip is held node by node; the top grip's nodes move together, coupled to one reference point `RF-Top` that is held in every other direction and carries the force. `spec.parse_spec` refuses it with a displacement or with coupled grips. Without it a force on nodal grips stays the traction along the grip that the Kirsch check (`fea/checks/open-hole-isotropic-kirsch/`) uses.
- `intake` writes `rigid_grip = true` in every spec with nodal grips under a force that it builds from a form: the CalculiX twin of a coupled coupon, and a coupon whose form asks for nodal grips.
- `FEModel.support_sets` names each grip by its reference point where it has one (`("RF-Top", "Grip-Bottom")` here), and `FEModel.reaction_set` is the grip that carries the reaction: the moving one under a displacement, the held one under a force.
- `write_calculix` writes such a grip held node by node and moved along the force by `grip_travel`: our kernel's solution of the same model on the corner nodes, the order-1 twin the record compares with. The deck says so above the line and carries no `*CLOAD`. A traction on nodal grips, and a reference point that is moved, turned or free in a second direction, are refused as before.
- A record made under a force holds the held grip's reaction alone. `case_pages.reaction_row` gives the readers of a record (the run's one line, the Verification table, the chord modulus beside CalculiX's, the case pages and the document) the moving grip's reaction or, under a force, the held grip's turned to the load's sign.

**Evidence.**
- CalculiX 2.21, 2026-11-17, the coupon above with a force of 10000 N. Tied by `*EQUATION` on the 1089 nodes of Grip-Top: the reference node travels 0.668266 mm, and with `*RIGID BODY` 0.6682665 mm, where the same grip held and moved 0.5 mm carries 7511.917 N, which is 0.665609 mm at 10000 N. The expanded model (`*NODE FILE, OUTPUT=3D`) at a corner node on the tab line: the two faces at 0.668266 mm, the mid-plane at 0.66351 mm; under a displacement every node through the thickness is at 0.5 mm. On the public IM7/8552 [45/0/-45/90]s coupon the tied deck gave 53 of 55 values in agreement, its centre node 0.0019 mm sideways where a held grip leaves 0.000013 mm.
- As built, the same day: the coupon of the pictures runs to its result, "59 of 59 recorded values agree with CalculiX; our reaction +0.00 %" (the deck moves Grip-Top 0.6655981667 mm, where CalculiX carries 9999.84 N). The public coupon under 10000 N: 55 of 55, CalculiX 9923.025 N, +0.78 %, the difference its record under a 1 mm pull shows (16086.41 N against 16211.20 N).
- `fea/tests/test_run_coupon.py::test_every_gripped_coupon_runs_under_a_force` runs the whole tool under a force for unnotched tension with coupled and with nodal grips, unnotched compression, open-hole tension and the D638 dog-bone (5 passed, CalculiX 2.21 and Gmsh 4.15.2 in a cloud container). `test_femodel.py` holds the model and that our kernel gives it the coupled model's displacements to 1e-12 m; `test_write_calculix.py` the deck and that the travel is the coupled model's; `test_intake.py` the twin's spec; `test_case_pages.py` the reaction row.
- UNVERIFIED on the hosted site: no run under a force has been made there with this change.

**What it changes.** The sentence of `fea/README.md` that CalculiX refuses "force control on nodal grips" now holds for a traction only. The CalculiX deck of a coupon under a force is no longer a function of the spec alone: it holds a number our kernel computed, and says so. A bending coupon still takes a displacement only.

## Amendment 8, 2026-12-02 (below the default element size the hole's mesh is refined with it, and the limit's advice names an element size; not yet confirmed by the founder)

**Context.** A plate with a hole ([ADR-0054](ADR-0054-a-plate-kind-states-supports-and-loads-as-lists-over-named-regions-and-the-studio-lets-the-user-click-a-region.md)) does not show a customer the four rows that mesh the hole (nodes around it, rings, ring ratio, growth), so every plate hole was meshed with the default rows, 32 nodes around and 6 rings, whatever the element size. Those rows were set for the public open-hole check at its 2 mm rows (amendment 3). A finer element size refined the plate away from the hole and left the hole as it was: the peak beside the hole hardly moved, so a refinement looked settled while the peak sat below the closed form, which is unconservative. Over the 40,000-element limit (ADR-0086 amendment 1) the advice counted the hole as stated and asked for fewer nodes around it: a row the plate does not show, and the opposite of what refining for a peak needs. Found by the first benchmark run in the product, under the founder's benchmark plan of 2026-12-01 ("the benchmark should happen within our software"; a runner fixes a real code error in its own pull request).

**Options.**
- (1) Show the hole rows on a plate: not chosen here, which rows a customer sees is the founders' choice (ADR-0089), and a customer who refines the element size would still have to know to refine the hole too.
- (2) Refine the hole with its diameter (a set number of rows per radius): rejected, it changes models at the default element size that are built and checked today, and a large hole, such as a repair's, would gain rows and could pass the limit.
- (3) **Below the default element size, never mesh the hole coarser than the default rows refined in the same proportion** (chosen): every model at 2 mm or coarser is built as before, and a hole's rows stated finer are kept.
- For the advice: (a) keep counting the stated rows and ask for fewer nodes: rejected, see the context; (b) **count the hole as the element size keeps it, and name the element size that fits before advising fewer rows** (chosen).

**Decision.**
- `intake.hole_rows(hole, size, units)`: with s the default element size over the element size, when s > 1 the nodes around the hole are at least 32 s (rounded up to a multiple of 4) and the rings at least 6 s (rounded up); where the rings are raised from n0 to n the growth g becomes g^(n0/n), so the rings' total grading g^n0 is kept and the first ring thins in proportion. The ring ratio never changes. At 1 mm: 64 nodes, 12 rings, growth 1.0954.
- `intake.mesh_data` builds the spec with these rows and comments the rows it raised; the setup check's mesh note names the rows the model is built with.
- `intake.hole_mesh_change` counts the hole as `hole_rows` keeps it. When even the fewest rows at the stated size do not fit, it names the smallest element size that fits ("use an element size of 1.1 mm or more"); otherwise it advises fewer rows only for rows stated above what the size keeps.
- The form's help for the two rows says that a finer element size refines the hole too (`lib/coupon-form-definition.json`, exported from `intake.FIELDS`).

**Evidence.**
- A public plate, 120 by 360 mm with a 6 mm hole, the bottom edge held and the top edge pulled to S = 100 MPa; one ply with E1 = E2 = 70,000 MPa, G12 = E1 / 2(1 + nu), nu12 = 0.33, isotropic in its plane, so the closed form is Kirsch's (Timoshenko and Goodier, chapter 4) and Kt = 3. Built from the form's rows as the product builds it (intake, spec, model, Abaqus deck, our kernel), 2026-12-02, a cloud container, Gmsh 4.15.2; "before" with the rows as stated, "after" with this change. Peak = the largest element sigma_y / S; Kirsch = the closed form at that element's centroid.

| Element size | Before: elements, rows, peak (Kirsch) | After: elements, rows, peak (Kirsch) |
| --- | --- | --- |
| 4 mm | 3,584; 32 and 6; 2.604 (2.652) | the same |
| 2 mm | 11,412; 32 and 6; 2.619 (2.652) | the same |
| 1.25 mm | 27,776; 32 and 6; 2.622 (2.652), 2.99 % of S below | 29,944; 52 and 10; 2.812 (2.820), 0.85 % of S below |
| 1.1 mm | 35,336; 32 and 6; 2.623 (2.652), 2.94 % of S below | 38,730; 60 and 11; 2.831 (2.835), 0.38 % of S below |

  Before, refining from 2 to 1.1 mm moved the peak by 0.4 % of S, and it stayed 12.6 % below Kt. After, the peak element agrees with the closed form at its centroid within 0.4 % of S at 1.1 mm, and the last refinement moves it by 1.9 % of S, so a refinement no longer looks settled while it is not. A value at an element's centroid stays below Kt at the edge (the first centroid is 2.5 % of the radius from it at 1.1 mm); reading the edge is not changed here.
- The same plate at 1 mm: before, refused with "give at most 20 nodes around the hole"; after, it counts 45,648 elements with the hole refined and is refused with "use an element size of 1.1 mm or more", which fits (38,730).
- `fea/tests/test_values_input.py`: `test_a_finer_element_size_refines_the_hole_too` (the rows at 1.25, 1 and 0.5 mm, the grading kept, finer stated rows kept) and `test_a_hole_past_the_limit_at_a_fine_size_is_told_a_size_not_fewer_nodes` (a plate and an open-hole coupon past the limit are told an element size, and it fits).

**What it does not change.** At 2 mm and coarser every model, deck and record is built as before. The value shown at a hole's edge, a mesh study for plates and which hole rows a customer sees are left as they were.

## Amendment 9, 2026-12-02 (no CalculiX deck prints COORD: a point's ply is read from its number, so a laminate of any number of plies runs; the setup's SPOOLES warning counts elements, not plies; not yet confirmed by the founder)

**Context.** The first tension benchmark run in the product (B02, NCAMP IM7/8552, under the founder's benchmark plan of 2026-12-01) ended every coupon of 16 or 20 plies "Analysis: Stopped" at the reference-solver step, though our result was shown. CalculiX 2.21 (Ubuntu 24.04's `calculix-ccx` 2.21-1, which the image and CI install) printed `*** stack smashing detected ***` and stopped (exit -6); at 20 plies it crashed (exit -11). Bisected on the D3039 check's coupon: 8 to 13 plies solve, 14 and more stop; a larger stack and one thread change nothing. Meanwhile the setup check blamed SPOOLES ("the reference solve would need N solid elements") and advised a coarser mesh, which does not help. The same stop had set the followed plate's refusal past 13 plies ([ADR-0142](ADR-0142-a-plate-that-deflects-far-is-followed-by-calculix-alone-under-our-composite-layer-proven-first-on-problems-with-exact-or-published-answers-and-the-tension-coupon-stays-linear.md)) and the wing's joining of plies past 13 layers ([ADR-0117](ADR-0117-a-wing-is-checked-in-calculix-with-composite-shells-under-superposed-load-patterns-its-panels-buckle-as-the-engines-ritz-plates-on-the-models-loads-and-flutter-is-a-typical-section-estimate.md) amendment 1), whose cause was not yet found. The benchmark thread asked for a fix that works for every model, not a ply limit.

**Cause.** In CalculiX 2.21's source (`printoutint.f`, from Ubuntu's source package) an element's printed integration-point coordinates are kept in `coords(3,27)`. A composite S8R is expanded to one C3D20R with 8 points per layer, and the coordinates are computed for every point when `*EL PRINT` asks for COORD or prints in the layers' own axes (GLOBAL=NO). From 4 layers (32 points) the table overflows silently; from 14 the stack protector stops the run.

**Options.**
- (1) A ply limit: refuse, or join same-angle plies, past 13. Rejected: the benchmark's own coupons have 16 and 20 plies, and joined plies lose the per-ply reading.
- (2) A CalculiX of our own build with a larger table, or a newer release. Rejected for now: a patched solver to keep in the image and CI, and no newer release is verified to have changed the table (UNVERIFIED).
- (3) Write the section another way (one section per ply, or solid layers). Rejected: a different model from the twin of our S8R composite, with more equations for SPOOLES.
- (4) **Print no COORD, and read each point's height from its number** (chosen). The conventions file already states the order (z levels from the bottom, 4 in-plane points a level, 2 levels a layer), so a point's ply and height follow from its number and the stated ply thicknesses, and the comparison needs only the ply.

**Decision.**
- `write_calculix` and `convert_deck` leave COORD out of every `*EL PRINT`. `el_print_coord` stays, off by default, for the conventions run on a small deck.
- `calculix.point_heights(points, thicknesses)` gives a point's height above the mid-surface from its number. `compare.reference_quantities`, `large_displacement.read_history` and `followed_plate.through_the_height` use it, and check that the stress and strain blocks name the same points.
- The followed plate's refusal past 13 plies (`MOST_LAYERS`) is removed.
- The wing is unchanged: it prints in the ply axes (GLOBAL=NO) and keeps its joining past 13 layers until it rotates its stresses itself. A follow-up.
- The setup check's SPOOLES warning counts the mesh's elements (`SPOOLES_ELEMENTS = 3000`), not elements times plies, and no longer names plies. CalculiX solves the composite as one brick through its plies, so the equations do not change with them.
- The committed CalculiX decks are regenerated without COORD. Their records keep their numbers and take the new decks' SHA-256 (`tools/regenerate_decks.py --refresh-digests`), since only an output request changed.

**Evidence.**
- CalculiX 2.21, a cloud container, 2026-12-02, the D3039 check's coupon on a coarse mesh: 16 plies with COORD stopped (exit -6), without it solved (exit 0); 20 plies with COORD crashed (exit -11), without it solved (exit 0).
- The heights from the numbers reproduce the z that CalculiX 2.22 printed with COORD on the 8-ply fixture (`fea/tests/test_calculix.py`). That file also runs B02's 16- and 20-ply laminates as the coupon job writes their twin: the runs end, and every ply is read.
- `fea/tests/test_followed_plate.py`: a 16-ply plate is followed to its last level.
- SPOOLES (`GPart_makeYCmap`), CalculiX 2.21: a 50 by 20 mm coupon on a 40 by 100 mesh (4000 elements, 55,733 equations) stopped alike with 2, 6 and 16 plies. The same coupon at 2975 elements (41,496 equations) of 16 plies solved, and the D3039 check's coupon at 4000 elements (52,801 equations) of 6 plies solved. The stop follows the mesh, so the count is a warning, as amendment 5 said.
- UNVERIFIED on the hosted site: it installs the same package, but no run has been made there with this change.

## Amendment 10, 2026-12-02 (every hole is meshed with the rows that resolve it, at every element size, within the element limit, and the setup says where the peak beside a hole reads low; not yet confirmed by the founder)

**Context.** Amendment 8 refined a hole only below the default element size of 2 mm. At 2 mm and coarser every plate hole was still meshed with the form's default rows, 32 nodes and 6 rings, and its peak read low: 12.7 % below Kirsch's Kt = 3 on the public plate below, and the run still said "Holds", with nothing telling the user the peak was low. The benchmark plan's review of the fix asked for the default to resolve the hole too, with the rows sized from the hole and not only from the element size, and, where that cannot fit the element limit, for the screen to say that the peak at a hole is under-read. Plates and open-hole coupons are hidden tests (ADR-0089 amendment 5), so no customer's result moves.

**Options.**
- (1) Keep the default rows and only warn: rejected, every default plate would warn and still read 13 % low.
- (2) A floor of 128 nodes and 24 rings: not chosen, it reads closer (2.7 % below Kt at 2 mm) but costs 43 % more elements on the plate below and makes the column and band through a small hole twice as thin; 64 and 12 are the fewest of those measured that meet the 1 % of the far-field stress rule the benchmark plan uses for a settled mesh.
- (3) **At least 64 nodes and 12 rings round every hole, refined in proportion below 2 mm, and round a hole large against the element size as many nodes as the square's sides need for elements no wider than the plate's; kept within the limit, with a warning where fewer are kept** (chosen).
- (4) Refuse a model whose called-for rows pass the limit, as amendment 8 did below 2 mm: rejected, rows the software adds would refuse a model whose own rows fit.

**Decision.**
- `intake.hole_rows(hole, size, units, diameter)`: the rows as stated, raised to at least the default rows times s, where s is the larger of 2 x max(1, 2 mm / element size) (`HOLE_RESOLVED`) and the ringed square's side (ring ratio x diameter) over the element size, per 8 nodes on a side. At 2 mm and coarser: 64 and 12. At 1.25 mm: 104 and 20; at 1 mm: 128 and 24. Round a 50 mm hole at 2 mm: 200 and 38, so the square's 100 mm sides have 2 mm elements where 32 nodes gave them 12.5 mm. Growth is eased over the rings added, as in amendment 8. Rows that the spec refuses (not a multiple of 4, fewer than 8 nodes, no ring) are left for it to refuse by name (ADR-0003).
- `intake.hole_rows_built`: where the rows called for would pass our solver's 40,000 elements (`MOST_ELEMENTS`) and the stated rows do not, it keeps the largest share of the added nodes and rings that fits. Where the stated rows pass 40,000 already, it does the same under the most a setup holds (100,000; the run is refused by the solver's limit either way). The rows added never refuse a model.
- The setup check's mesh item warns "the peak stress beside the hole reads low on this mesh" when fewer rows are kept than called for, and when the element size is larger than 0.8 of the hole's radius (`HOLE_ELEMENT_RADII`). In the second case it names the element size that resolves the hole. The plate's elements meet the ringed square, so elements large against the hole read the peak low however many rows the hole has.
- The limit's advice (amendment 8) counts the rows called for, so an element size it names is one at which the hole is resolved.

**Evidence.**
- The public plate of amendment 8 (120 by 360 mm, 6 mm hole, one in-plane isotropic ply, S = 100 MPa), 2026-12-02, through intake, spec, model, Abaqus deck and our kernel. Peak = the largest element sigma_y / S, and Kirsch = the closed form at that element's centroid. At 2 mm with the rows stated:

| Rows | Elements | Peak | Kirsch at its centroid | Peak against Kt = 3 |
| --- | --- | --- | --- | --- |
| 32 and 6 | 11,412 | 2.619 | 2.652 (3.36 % of S below) | 12.7 % below |
| 48 and 9 | 12,564 | 2.759 | 2.774 (1.46 % below) | 8.0 % below |
| 64 and 12 | 13,812 | 2.825 | 2.833 (0.73 % below) | 5.8 % below |
| 96 and 18 | 16,596 | 2.888 | 2.890 (0.19 % below) | 3.7 % below |
| 128 and 24 | 19,764 | 2.918 | 2.918 (0.00 %) | 2.7 % below |

- 64 and 12 against the element size, the same plate: the peak element against Kirsch at its centroid is 0.73 % of S below at 2 mm (0.67 radii), 1.07 % at 2.5 mm (0.83 radii), 1.54 % at 3 mm, 2.45 % at 4 mm and 7.72 % at 8 mm. Hence 0.8 radii.
- As built, the same plate at each size: at 4 and 2 mm, 64 and 12, peaks 2.808 and 2.825, where the stated rows gave 2.604 and 2.619. At 1.5 mm, 88 and 16 (24,800 elements), 2.876 against Kirsch's 2.876. At 1.25 mm, 104 and 20 (36,288), 2.904 against 2.901. At 1.1 mm the 120 and 22 called for would pass the limit, so 68 and 13 are kept (39,790), 2.858 against 2.860, and the setup check warns. At 1 mm, refused with "use an element size of 1.2 mm or more". At 4 mm it warns that "an element size of 2.4 mm or less resolves it".
- The remaining gap to Kt is where the value is read: an element's centroid sits a little way from the edge (2.3 % of the radius with 64 nodes and 12 rings). Reading the edge itself is not changed here.
- Tests: `fea/tests/test_values_input.py::test_every_hole_is_resolved_and_a_finer_element_size_refines_it_more`, `::test_a_hole_large_against_the_element_size_gets_a_square_no_coarser_than_the_plate`, `::test_rows_past_the_limit_are_kept_fewer_and_the_setup_says_the_peak_reads_low`. `fea/tests/test_plate_kind.py`: two plates with a 20 mm hole at 5 mm elements, whose first-failure factors move from 0.6239 to 0.5757 and from 0.6147 to 0.5968 (the peak resolved, so the factor is lower).

**What it changes.**
- Every model with a hole is built with more elements: on the plate above at 2 mm, 13,812 where it had 11,412.
- A first-failure factor beside a hole is lower than before (3 and 8 % in the two tests above), because the earlier one was read off an under-resolved peak.
- A form can no longer mesh a hole coarser than 64 and 12, for instance to match another program's coarser model.
- A hole small against the element size puts thin elements in the column and band through it, and the mesh check already warns past an aspect ratio of 10. The setup check now also says such elements read the peak low.
- The committed public checks state their rows in their specs and are not built from a form, so they do not change.

## Amendment 11, 2026-12-02 (on a membrane run the twin keeps its normal straight: CalculiX gets a stiff normal, so it checks our kernel like for like, and no out-of-plane stress or strain is compared; not yet confirmed by the founder)

**Context.**
- On the first tension benchmark (B02, NCAMP IM7/8552, the founder's benchmark plan of 2026-12-01) and on ten more laminates of the benchmark thread's study, CalculiX read softer than our kernel: the reaction 0.6 to 3.6 % below ours, and up to 17 of 153 compared values differing at today's floor of 2 %, mostly a balanced laminate's shear strain, which laminate theory makes zero.
- The cause, measured on gauge blocks with no grips: CalculiX expands an S8R composite shell into one C3D20R brick through the laminate, and the brick's quadratic mode through the thickness lets each ply's in-plane motion vary on its own. Near a free edge the ±45 plies relax, as in a real laminate (the free-edge effect). Our membrane kernel is laminate theory: a straight normal, so its plies cannot. The gap is the same with no grips, scales as 1/width, and is zero for [0] and [0/90].
- So the twin did not check our kernel like for like on such laminates. The benchmark thread chose, 2026-12-02, to make it do so without feeding it our laminate stiffness, to keep today's warning until the change merges, and to measure the cost on the largest models first.

**Options.**
- (1) Widen the floors for the groups that stray. Rejected: it hides a twin that answers another question, and it was chosen from the strays themselves.
- (2) Give CalculiX our laminate's stiffness as a general shell section. Rejected: the twin would no longer be independent of the stiffness it checks.
- (3) One C3D20R brick per ply (neighbouring plies of one angle merged), each column of nodes tied by `*EQUATION` to stay straight in u, v and w. Same answer as laminate theory, within 0.04 % in the reaction on H1 to H10, but three to four times the time and memory: 17 s and 1.55 GiB against 5 s and 0.46 GiB on H1, 84 s and 9.47 GiB against 27 s and 3.05 GiB on an open hole of 26,868 elements, and the largest models stopped past 11 GiB. Rejected on cost.
- (4) Knots, US3 shells or a composite section on C3D20R. Rejected: none works in CalculiX 2.21.
- (5) **A stiff normal** (chosen): the twin's material writes E3 = 10^6 E2, G13 = G23 = 10^6 G12 and nu13 = nu23 = 0. The normal can neither shear nor stretch, as in laminate theory, and with nu13 = nu23 = 0 the plane response is the plane-stress one (amendment 1). It gives option 3's answer at today's cost.

**Decision.**
- `write_calculix.stiff_normal(model)`: a linear run of a layered material that our membrane kernel solves, whose spec asks for it (`output.calculix.normal = "stiff"`), gets the stiff normal. The deck says so on a line beginning `** Stiff normal (ADR-0030 amendment 11):` that also lists the stated constants it replaces. A bending run (MITC4 with transverse shear, [ADR-0053](ADR-0053-plate-bending-by-an-mitc4-flat-shell-with-five-dofs-on-the-laminates-a-b-d-and-transverse-shear-stiffness.md)), an isotropic coupon, a large-displacement run ([ADR-0142](ADR-0142-a-plate-that-deflects-far-is-followed-by-calculix-alone-under-our-composite-layer-proven-first-on-problems-with-exact-or-published-answers-and-the-tension-coupon-stays-linear.md)) and the wing's own deck ([ADR-0117](ADR-0117-a-wing-is-checked-in-calculix-with-composite-shells-under-superposed-load-patterns-its-panels-buckle-as-the-engines-ritz-plates-on-the-models-loads-and-flutter-is-a-typical-section-estimate.md)) keep the stated constants.
- The coupon input form writes `normal = "stiff"` (`intake.spec_data`), so every product run's twin has it. A spec that does not say keeps `"stated"`: the six committed check records keep the decks and the CalculiX 2.22 runs they were made from.
- **Excluded from the comparison by name.** With a stiff normal the twin's zz, xz and yz stresses and strains mean nothing. A record reads `compare.COMPARED` = xx, yy and xy of every stress and strain and never `compare.NOT_COMPARED` = zz, xz and yz (`compare.IN_PLANE`, `reference_quantities`). The `.frd` peaks a viewer is shown use the in-plane von Mises of SXX, SYY and SXY on a stiff-normal deck, and say so (`frd.frd_peaks(..., in_plane=True)`, `mises = "in-plane: SXX, SYY and SXY only"`). `record_from_dat.py` reads the deck's line to choose them and the record's `known_differences`, and the model documents say it where they state the out-of-plane constants.
- Today's warning that names the values that differ stays as it is.

**Why it still finds a fault.** The twin is still solved from the plies alone; only its normal is held. Our kernel run on a seeded fault against the twin of the right laminate, `[45/45/-45/-45/90/90]s` on the D3039 coupon, is flagged by both twins: one +45 written as -45 (and its mirror) by 147 of 160 values with the stated and the stiff normal, two neighbouring plies swapped (the same A matrix and reaction) by 45 and 32 values, all through the plies' own stresses and strains. The same laminate written right: 13 values differ on the stated twin, none on the stiff one.

**Evidence.**
- The factor, on H1 of the study, `[-45/-45/-45/90/90/90/90/90/45/45/45/0]s`, the reaction against our kernel's 29,083.66 N: the stated constants -3.642 %; G13 and G23 10, 100, 1,000, 10^4 and 10^5 times G12 alone -0.97, -0.345, -0.26, -0.24 and -0.21 %; with E3 raised as much, 1,000 times -0.038 %, 10^4 times -0.026 %, 10^6 times -0.0250 %, which is the tied bricks' answer. No solver warning at any factor.
- Verdicts at today's tolerance and floor (3 %, 2 %), the stated twin against the stiff one, CalculiX 2.21 in a cloud container, one thread for SPOOLES as the product runs it:

| Runs | Values compared | Stated twin | Stiff twin | Our reaction against CalculiX's, stated, then stiff |
| --- | --- | --- | --- | --- |
| B02-1 `[45/0/-45/90]2s`: a 1 mm pull and a force, 2, 3 and 4 mm elements (6 runs) | 107 to 109 | all agree | all agree | +0.45 to +0.51 %, then +0.02 to +0.05 % |
| B02-2 `[45/-45/0/45/-45/90/45/-45/45/-45]s` (6 runs) | 131 to 133 | all agree | all agree | +0.24 to +0.37 %, then +0.11 to +0.25 % |
| B02-3 `[0/45/0/90/0/-45/0/45/0/-45]s` (6 runs) | 131 to 133 | **8 to 13 differ** | all agree | +0.18 to +0.22 %, then +0.02 to +0.04 % |
| H1 to H5 of the study, 20 to 24 plies, ±45 plies in blocks far apart | 133 to 157 | **11 to 17 differ** | all agree | +2.65 to +3.78 %, then +0.025 to +0.038 % |
| H6 to H10 | 133 to 157 | **1 to 17 differ** | all agree | +0.65 to +0.99 %, then +0.008 to +0.013 % |
| B01's three open holes (Lekhnitskii), the default mesh (26,412 elements) and the finest (39,552), every test offered | 55 to 67 | all agree | all agree | +0.01 to +0.17 %, then +0.002 to +0.004 % |

Every verdict that changes goes from "some differ" to "every value agrees": B02-3's six runs and H1 to H10. None goes the other way.

- The 32 laminates of the floor study (B02's three, F1 to F10, G1 to G10 and H1 to H10, the coupon pulled 1 mm, 2 mm elements): on the stiff twin every one agrees in every value, the worst at 0.17 of what it is allowed; on the stated twin eleven have values that differ, B02-3 and H1 to H10, the same verdicts that change above.
- The six committed check records: the three membrane ones (D3039, open hole, unnotched) agree in every value with both twins, their reaction gap going from +0.78, +0.62 and +0.68 % to +0.021, +0.035 and +0.023 %; the stated runs here reproduce the committed CalculiX 2.22 numbers. The other three (isotropic D638, the pressure plate and three-point bending) are not membrane layered runs and do not change.
- Runtime, the same deck with either normal: no change. B01's finest meshes take 110, 119 and 117 s with the stated normal and 110, 117 and 121 s with the stiff one, at a peak of 6.83 to 7.25 GiB either way (two threads for the assembly, one for SPOOLES, as the product runs it); the default meshes 61 to 66 s and 4.4 to 4.7 GiB either way; B02's and the study's coupons 1 to 5 s either way.
- Tests: `fea/tests/test_stiff_normal.py` (the deck, the cases that keep the stated constants, the components a record reads with zz, xz and yz scaled a thousandfold, the in-plane von Mises, and with CalculiX the like-for-like agreement, the seeded faults on both twins and coupons of 20 and 24 plies running without a warning); `fea/tests/test_intake.py::test_the_public_coupon_filled_in_gives_its_spec` and `fea/tests/test_values_input.py::test_the_public_coupon_reads_back_into_its_values` (the form writes `normal = "stiff"`).

**What it changes.**
- A product run's second-solver check on a ±45-rich laminate agrees where it used to differ, and its reaction gap falls to a few hundredths of a percent; the warning that named the stray values no longer fires on them. The tolerance and the floor stay 3 % and 2 % for every group.
- The twin's out-of-plane stresses and strains, and the three-dimensional von Mises a viewer computes from them, are no longer physical on a stiff-normal deck; the twin's peaks are given in the plane.
- The committed check records were made on the stated normal and keep it until they are re-made on the stiff one.
- Whether NCAMP's own tests show the free-edge softening is not checked against the tests, and our kernel is not changed.

## Amendment 12, 2026-12-04 (an open-hole coupon whose laminate peaks beside the hole past what its default hole mesh is measured for is "Not known yet" where no ply fails; not yet confirmed by the founder)

**Context.** The default rows round a hole (64 nodes and 12 rings at 2 mm and coarser, amendment 10) were set at Kirsch's Kt = 3 and checked on the Lekhnitskii regression, whose laminate peaks at 4.219 times the far stress beside the hole and reads 1.9 % under there on the product's 2 mm elements (`fea/tests/test_lekhnitskii_hole.py`). A laminate stiffer along the pull peaks higher, and its peak is read lower still. On the tool's public coupon (100 by 300 mm, 50 mm tabs, 5 mm hole), with one ply of the in-plane constants of a [0/90]2s laminate of IM7/8552 (peak 5.458), the stress at the hole's edge against Kt S, measured 2026-12-04:

| Element size | 2 mm (the product's) | 1.5 mm | 1 mm | 0.75 mm |
| --- | --- | --- | --- | --- |
| Edge against Kt S | -6.95 % | -4.11 % | -1.17 % | -0.37 % |

So the coupon's factor reads about 7 % high, on the unsafe side, and the page said "Holds" with nothing beside it. Open-hole tension is offered on the tension screen (ADR-0089 amendment 9).

**Options.**
- (1) A note beside "Holds": rejected, the verdict would still read as holding where it may not.
- (2) Correct the reading by a factor worked out from the peak: rejected, it tunes the number to match rather than resolving the peak.
- (3) Raise the default rows for every coupon: not now; how many rows a laminate needs depends on its peak, and a rule that refines the hole until its reading settles is the fix, which follows.
- (4) **Where the laminate's peak is past the largest the default mesh is measured for and no ply fails at the applied loading, answer "Not known yet" with one line why** (chosen, until the settle rule replaces it).

**Decision.**
- `fields.hole_peak(plies, along=1)`: Lekhnitskii's peak for an infinite plate of the coupon's laminate pulled along the coupon's axis, from the laminate's moduli along and across the pull (fea/docs/theory.md, Section 7).
- `fields.HOLE_PEAK_MEASURED = 4.2194`: the largest peak the default hole mesh is measured for, the Lekhnitskii regression's own case (4.21933, rounded up). It is not a tuned number: it is the largest case measured, and the rule that refines the hole until its reading settles replaces it.
- An open-hole coupon of one laminate, not isotropic, gets `summary.hole_peak` (the peak, 4.2194 and whether it is past). Where it is past and no ply fails at the applied loading, `run_answer` marks the answer `not_known`, which the API keeps (`JobAnswer.not_known`).
- The page leads with "Not known yet" on the results card, in the model tree's Results tab and in the list of past analyses, with one line: "Beside the hole this laminate's stress peaks at 5.458 times the far stress, past the 4.219 the mesh round the hole is measured for: a peak this sharp is read low, so R can read high." The factor is still shown as the package's. Asked "does it fail?" or "will it hold?", the chat answers "Not known from this mesh", never Yes or No; the failure card says the coupon "reads as holding, but whether it holds is not known from this mesh". The report's explanation says the same.
- A ply that fails at the applied loading fails all the same: the peak is read low, so a factor under 1 is under 1.
- A plate with a hole is not covered here; the settle rule covers every hole.

**Evidence.**
- The table above (2026-12-04, `tools/lekhnitskii_hole.py`'s path with that ply), and the regression's own study in `fea/tests/test_lekhnitskii_hole.py` (-1.91 % at 2 mm for 4.219).
- What it costs, on the tool's coupon with eight plies of IM7/8552 at 2 mm: [45/0/-45/90]s (peak 3.000, not past) and [0/90]2s (peak 5.458, past) each have 10,556 elements and take about 4 s to solve and read; the guard adds no element and about 0.4 ms.
- Tests: `fea/tests/test_lekhnitskii_hole.py::test_a_laminate_whose_peak_beside_the_hole_is_past_what_its_mesh_is_measured_for_is_not_known_yet`; the regression's two cases now also assert their peak is not past; `api/tests/test_coupon_jobs_api.py::test_an_open_hole_coupon_past_the_peak_its_mesh_is_measured_for_is_not_known_yet_in_its_answer`; `tests/studio-answer.test.ts`, `tests/result-failure.test.ts` and `tests/run-history.test.ts`.

**What it changes.**
- An open-hole coupon of a laminate stiff along the pull, such as [0/90]2s, that reads as holding says "Not known yet" until the settle rule. A quasi-isotropic laminate (3.000) and the regression's cases are unchanged.
- No result's numbers move, and no mesh changes.

## Amendment 13, 2026-12-05 (an open-hole coupon's rows round its hole are refined until its answer settles, within the element limit, and its answer is "Not known yet" where they do not settle; not yet confirmed by the founder)

**Context.** Amendment 12 stopped an open-hole coupon from saying "Holds" where its laminate peaks beside the hole past 4.219, the largest peak the default rows (64 nodes and 12 rings at 2 mm, amendment 10) were measured for, and said a rule that refines the hole until its reading settles would replace that bound. Measured since, the default rows read every laminate's factor R high, on the unsafe side, by an amount no peak bound sets. On the tool's public coupon (100 by 300 mm, 50 mm tabs, 5 mm hole, 1 mm pull), eight plies of IM7/8552 of 0.18288 mm with the library's strengths, maximum stress and Tsai-Hill, R on the default rows against the best value of the finer solves in the table under Evidence:

| Laminate | Hole | R on the default rows | Best value | Default rows read |
| --- | --- | --- | --- | --- |
| [45/0/-45/90]s | 5 mm | 0.504019 | 0.500137 | +0.78 % |
| [90]8 | 5 mm | 0.566865 | 0.563984 | +0.51 % |
| [0/15/0/-15]s | 5 mm | 0.282788 | 0.267598 | +5.68 % |
| [0/90]2s | 5 mm | 0.275749 | 0.26003 | +6.05 % |
| [0]8 | 5 mm | 0.206389 | 0.175061 | +17.90 % |
| [45/0/-45/90]s | 40 mm | 0.497569 | 0.496845 | +0.15 % |
| [0/90]2s | 40 mm | 0.325500 | 0.323175 | +0.72 % |

So no fixed count of rows is right for every laminate, and even a quasi-isotropic coupon reads under 1 % strong, inside the benchmark mark but always on one side. The rule applies to every open-hole coupon.

**Options.**
- (1) Raise the default rows for every coupon: rejected. The [0]8 coupon settles only on the largest rows that fit (312 nodes and 58 rings, 39,788 elements, against the quasi-isotropic coupon's 17,516), so every coupon would pay for the sharpest laminate, and nothing would say how far an answer is from its mesh's limit.
- (2) Choose the rows from the laminate's peak: rejected. It judges a laminate by a table of a few measured cases, and laminates of nearly one peak converge at different rates.
- (3) **Refine the rows round the hole by a fixed ratio from the rows as built, until an estimate of the error left in the answer is under a mark, within the element limit; where it does not settle within the limit, say so** (chosen, set out with the benchmark plan on 2026-12-04).
- (4) Refine past the 40,000-element limit: not without the founder (ADR-0086).
- For the second solver: (T1) CalculiX on the settled rows: rejected, a coupon of eight plies on the largest rows that fit needs more than the hosted solver's 8 GiB (B02's gap 7). (T2) **CalculiX keeps the rows as built and checks our kernel on that same mesh, as before** (chosen): it shows the two solve one model alike; the study, not CalculiX, judges the mesh.

**Decision.**
- `hole_study.settle(spec)`: our kernel solves the coupon with its rows as built, then with every row 1.5 times as many (`RATIO`): the nodes round the hole to the nearest count whose quarter is odd or even as built, so the peak is read at the same kind of point at every step (a series that mixed them read 0.7 % apart at one size), the rings to the nearest whole number, and the rings' growth g eased to g^(rings as built / rings) so they keep their span.
- A mesh's size is h = (nodes round the hole x rings)^(-1/2). From the last three answers the error left in the last is the grid convergence index with the order the series shows, for uneven steps (Celik et al. 2008; theory Section 7, `observed_order` and `estimate`), times a factor of safety of 1.5 (`SAFETY`). The answer has settled when the three move one way, the order is positive and the estimate is under 0.5 % of the answer (`SETTLED`). Roache's factor for three meshes is 1.25; it left two of the cases below under the error of their finer solves ([0/15/0/-15]s: 0.410 % against 0.418 %; [0/90]2s: 0.076 % against 0.072 to 0.082 %, its finer solves scattering by 0.01 %), so it was widened until it covers every case: the most one needed was 1.35.
- Where the next rows would pass 40,000 elements before the answer settles, the three meshes are the largest rows that fit (searched in steps of 1/400 of the rows as built) and those rows divided by 1.5 and by 2.25. The rows never pass 40,000.
- A series that does not settle leaves the answer "Not known yet" with the series: its factor on each mesh is shown, never the last as the answer. A ply that fails at the applied loading with the factor falling at every finer mesh fails all the same (`fields.hole_not_known`).
- The run (`tools/run_coupon.py`): a stage "the mesh round the hole" before the decks, shown under meshing. The main spec gets the rows the series ends on, each line saying so (`hole_study.with_rows`); the answer, the fields, the Abaqus and Ansys files and the report are on those rows. The study is the run's `hole-study.json` and the fields' `summary.hole_study`.
- CalculiX solves the twin on the rows as built, and the CalculiX record compares it with our kernel's solve of that twin (T2). The page's second-solver line and the QA record's second-solver check say it compared the first mesh round the hole, not the finer one the answer is on. The QA record adds `FEA-HOLE-SETTLED`: pass when the answer settled, warn when it did not.
- What the customer reads: one line, "The mesh round the hole was refined until the answer settled: 3 meshes, from 64 to 144 nodes round it, within an estimated 0.19 %.", with the series (nodes, rings, elements and R of each mesh) under Details; or, where it did not settle, that whether the coupon holds is not known from this mesh. No tool or method is named. The report's explanation says the same.
- Amendment 12's bound no longer judges a run's answer: the study does. It stays on the edit-by-edit preview (ADR-0086), which solves the rows as built only.
- A plate with a hole, and a coupon meshed on a grid, are not covered here.

**Evidence.**
- The estimate against finer solves of the same coupons, by our kernel alone, 2026-12-05 (the series the rule solves; references at 2.25 and 3.375 times the last rows, where they fit 160,000 elements; "best value" extrapolates the two references where both ran):

| Laminate | Hole | Meshes solved | Answer's rows | Estimate | Error against the best value |
| --- | --- | --- | --- | --- | --- |
| [45/0/-45/90]s | 5 mm | 3 | 144 and 27 | 0.185 % | 0.132 % |
| [90]8 | 5 mm | 3 | 144 and 27 | 0.122 % | 0.084 % |
| [0/15/0/-15]s | 5 mm | 3 | 144 and 27 | 0.492 % | 0.418 % |
| [0/90]2s | 5 mm | 7, at the limit | 312 and 58 | 0.091 % | 0.072 to 0.082 % |
| [0]8 | 5 mm | 7, at the limit | 312 and 58 | 0.163 % | 0.025 % |
| [45/0/-45/90]s | 40 mm (d/w 0.4) | 3 | 360 and 68 | 0.040 % | 0.023 % |
| [0/90]2s | 40 mm | 3 | 360 and 68 | 0.062 % | 0.025 % |
| one ply of [0/90]2s's constants, strength along the pull only (the Lekhnitskii regression's coupon) | 5 mm | 7, at the limit | 312 and 58 | 0.440 % | 0.150 % |

  Plies of 0.035 mm and of 0.35 mm give the [45/0/-45/90]s coupon's R to every printed digit on every mesh, and plies of 0.035 mm the [0/90]2s coupon's: on this membrane coupon R does not depend on the plies' thickness when every ply scales alike. The hole of 40 mm in 100 mm is near the largest the form allows (d/w under 0.5 with a ring ratio of 2).
- The study's own tests (`fea/tests/test_hole_study.py`): the estimate is exact, before its factor, for an answer that is a power of the size on uneven steps; the series keeps the quarter's parity; the [0/90]2s ply of the regression settles at the limit within the estimate of a finer solve past the limit (512 nodes and 96 rings, 80,444 elements, R 0.43815) and reads within 0.5 % of Lekhnitskii's Kt S at the edge; held to 20,000 elements it does not settle and says "Not known yet" with its series; every case of the table above is kept as a regression case. `fea/tests/test_run_coupon.py` runs an open-hole coupon to its result with the study, the twin on the rows as built and the QA row; `fea/tests/test_qa.py`; `tests/studio-answer.test.ts`, `tests/result-failure.test.ts`, `tests/studio-copy.test.ts`.
- What it costs, 2026-12-05, on the tool's coupon, one process on the build container. The study reads only the answer on each mesh (`fields.verdict_factor`, the number `field_data` gives, in about a fifth of its time):

| Laminate | Study | Meshes | Answer's rows | Elements (before) | The fields file (before), and sent compressed |
| --- | --- | --- | --- | --- | --- |
| [45/0/-45/90]s, 8 plies | 4.8 s | 3 | 144 and 27 | 17,516 (10,556) | 45 MB (26 MB), 7.4 MB (4.0 MB) |
| [45/0/-45/90]2s, 16 plies | 5.9 s | 3 | 144 and 27 | 17,516 (10,556) | not measured |
| [0/90]2s, 8 plies | 18.5 s | 7 | 312 and 58 | 39,788 (10,556) | 108 MB, 12.8 MB |
| [0/90]5s, 20 plies, the most the form holds | 24.2 s | 7 | 312 and 58 | 39,788 (10,556) | 239 MB (59 MB), 13.7 MB (3.0 MB) |

  The run's own solve and fields on the answer's rows take 6.5 s for the 8-ply quasi-isotropic coupon (3.3 s on the rows as built) and 29 s for the 20-ply cross-ply (7.7 s). CalculiX keeps the rows as built, so its size and memory do not change. A run could always reach 40,000 elements by a finer element size; the study now goes there by itself for laminates stiff along the pull.

**What it changes.**
- Every open-hole coupon's R moves to the rows its answer settles on: lower by under 1 % for a quasi-isotropic laminate, by 5 to 18 % for laminates stiff along the pull. A coupon whose answer does not settle within the limit says "Not known yet" with its series.
- An open-hole run takes longer by the study, before the decks, and by its own solve on the finer rows: about 8 s for a quasi-isotropic coupon of 8 plies, about 45 s at worst. The fields the page reads grow with the elements, to about 240 MB at worst (14 MB as sent). The twin's size and memory do not change.
- The files for Abaqus and Ansys carry the settled rows, so a check of an earlier export was of the rows as built.
