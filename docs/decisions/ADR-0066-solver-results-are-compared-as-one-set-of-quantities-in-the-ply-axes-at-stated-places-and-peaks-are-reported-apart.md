# ADR-0066: Solver results are compared as one set of quantities, in the ply axes, at stated places, and peaks are reported apart

- Status: Accepted (2026-11-08: the founder agreed to the record and asked for the stack #153 to #155 to be merged; the quantities, the page and the package tables are as written here; amendment 1 (2026-11-08) takes the Abaqus column off the page's tables and keeps Abaqus as a command-line check); amendment 2 (2026-11-11) compares every quantity Abaqus prints for a shell layer, Mises and Tresca among them as comparison quantities; on the page the columns read FEA and Reference solver, the table Verification, and the probe table uses σ₁ σ₂ τ₁₂ in place of Abaqus's names ([ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md)); amendment 3 (2026-12-08, drafted) shows each ply's stress in the laminate axes x and y beside its fibre axes on the page, by an axes switch on the probe table and fields of their own; amendment 4 (2026-12-08, drafted) has the chat, the API's result questions and the MCP server read σx σy τxy τxz τyz as quantities of their own, so τxz is never answered with a ply's τ₁₃ or τ₂₃; amendment 5 (2026-12-08, drafted) draws a ply stress through the thickness at the picked element
- Date: 2026-11-08
- Decided by: Founder, 2026-11-08 (direction: "why is everything different ... plan on how to fix this"; "i agree with the record") | Drafted by: Claude Code
- Related: [ADR-0030](ADR-0030-models-from-a-spec-calculix-as-reference-solver.md) amendment 6 (the `.frd` read beside ours), [ADR-0035](ADR-0035-team-models-matched-node-for-node-and-a-short-comparison-with-a-share-folder.md) (`equivalence`, `side_by_side`), [ADR-0045](ADR-0045-abaqus-without-the-gui-odbaccess-reports-and-an-optional-second-reference.md) (`tools/abaqus_extract_fields.py`, `tools/run_abaqus.py`), [ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md), [ADR-0004](ADR-0004-sign-and-stacking-conventions.md); `fea/src/anisotropy_fea/frd.py`, `fea/src/anisotropy_fea/calculix_summary.py`, `fea/src/anisotropy_fea/compare.py`, `components/studio/results-view.tsx`, `docs/abaqus-export-recipe.md`
- Area: fea

## Context

On 2026-11-08 the founder put three views of the hosted coupon `AS48552-UNT-L1` (AS4/8552 [45/0/-45/90]s, 250 by 25 mm, 56 mm tabs, 0.5 mm pull) side by side and found no two numbers alike: the studio's Summary said the largest σ₁ is 536.6 MPa in ply 2 (0°) at element 1164; PrePoMax on the CalculiX `.frd` said von Mises 630.1 and S22 633 MPa at node 68288, S11 from -167.4 to 159.7 and S12 from -174.9 to 165.6 MPa; and an Abaqus view of the same coupon gave other numbers again, for one face of one layer with 75 % averaging. His words: as an engineer he would be confused, validation is hard to explain and the result looks untrustworthy.

Read from the two decks he sent (`AS48552-UNT-L1-abaqus.inp`, `AS48552-UNT-L1-nodal-ccx.inp`) and from runs of both in a container (CalculiX 2.21; our kernel on the Abaqus deck), the three sources are one model solved three ways, and every visible difference is a difference of presentation:

- **Ply.** Abaqus shows Layer 1, the bottom 45° ply. PrePoMax shows the node that holds the model-wide maximum, node 68288 at z = -0.254 mm: the laminate is 1.016 mm thick, so that is the top of ply 2, the 0° ply. The Summary shows the ply where each component peaks, a different ply per row.
- **Frame.** The Summary's values are in each ply's fibre axes (σ₁, σ₂, τ₁₂). The `.frd` is in the global axes, so PrePoMax's "S11" is σxx across the width and its "S22" is σyy along the pull; for the 0° ply alone σyy equals σ₁. Abaqus prints a composite section point in the layer's axes, so its S11 is σ₁ of the 45° ply.
- **Point.** The Summary reads element centroids. PrePoMax reads values extrapolated to the corner nodes of the expanded bricks. Abaqus/CAE reads the bottom face of the layer, averaged over the elements at a node at 75 %.
- **Invariant.** PrePoMax's von Mises is the three-dimensional invariant of the brick state; Abaqus's is the plane-stress invariant of one layer; neither is a composite quantity.
- **Place.** All three maxima sit at the free-edge corner where a gripped tab ends, a clamped edge whose stress grows as the mesh is refined. The same place is read three ways, and a singular place at that.

Not a difference, checked: the grips. A kinematic coupling whose reference node has every dof fixed clamps the tab nodes as the `-nodal` deck does; CalculiX on the converted coupled deck gives the same nodal peaks to four figures. The two decks carry the same layup, material, orientation (`Ori-1`, local 1 along y) and load, card for card. The team's own earlier deck `Tension-test-print.inp` counts its angles from global x, so a team-built deck of this coupon would also differ by 90° in every layer; the comparison tool must say so when it happens (ADR-0065).

ADR-0030 amendment 6 put CalculiX's numbers beside ours on the page, but as the viewer shows them: global axes, nodal, a 3D von Mises, next to our fibre-axis centroid values. It told the engineer that the two differ and why, in prose, instead of showing them the one quantity they agree on. `docs/abaqus-export-recipe.md` tells the team what to print but not how to read a composite result in CAE.

## Options considered

1. Keep the Summary as it is and explain the differences in prose. Rejected: the founder read that prose and still asked why everything is different. A sentence does not make 536.6 and 633 the same number.
2. Show gauge values only and drop the peaks. Rejected (already in ADR-0030 amendment 6): the peaks are what an engineer looks for, and the stress concentration at the grip is real, only its value is not.
3. Report only what a viewer shows (nodal, global) so the page equals PrePoMax. Rejected: a composite result in the global axes is not what a laminate engineer or a failure criterion reads, and Abaqus would then disagree with both.
4. **One comparison contract: a fixed set of quantities, each defined once (ply, frame, point, place), reported for every solver in the same table, with peaks reported apart and labelled as singular.** Chosen (proposed here).

## Decision

### The quantities

Every comparison of this project's solvers with each other, with a reference solver, with the team's models and with classical laminate theory uses these quantities and no others as its validation set:

1. **Reaction force** at the moving grip, N.
2. **Gauge-centre strain** εx, εy, γxy at the centroid of the gauge-centre element (the spec's `centre` probe).
3. **Per ply, every ply**, σ₁, σ₂, τ₁₂ in the ply's fibre axes at the gauge-centre element: the element centroid for our kernel and for an Abaqus S4R (`position=CENTROIDAL`, section point at the ply's middle), the average of the ply's integration points for CalculiX (`*EL PRINT`, as `compare.reference_quantities` already does). Plies are numbered from the bottom face (ADR-0004); angles are stated from the length axis (ADR-0065).
4. **Classical laminate theory** for the same gauge state (the engine's A matrix under the gauge-centre strain) as the analytical column.

Peaks are reported in a second table, apart from the validation set: for every ply, the largest σ₁, σ₂ and |τ₁₂| in the fibre axes over the elements that touch a tab line, at the element centroid for every solver that has one, with the element named, and labelled "stress concentration at the clamped edge; grows as the mesh is refined; not a validation quantity". A nodal peak is shown only as a viewer's number, named as such, with its node and position, so the engineer who opens PrePoMax finds it.

Von Mises is not reported for a composite anywhere this project controls (it was already dropped from the Summary's ply rows; the `.frd`'s 3D von Mises stays only as "what PrePoMax shows").

### The table on the page and in the package

The Summary's three stress blocks (gauge table, peaks list, `.frd` list) become two tables. The validation table has one row per quantity above and one column per source: CLT, Anisotropy, CalculiX, Abaqus (when its fields were uploaded for this coupon; `-` otherwise), and a difference column against Anisotropy. Each column header says in one line how its value was taken ("centroid", "integration-point average", "CENTROIDAL, section point at the ply middle"). Each cell that a viewer can show carries a hint of where to find it ("PrePoMax: open ply 2's part, S22, element 751"; "Abaqus: Layer 2, MID, no averaging"). The peaks table follows, collapsed by default, with the same plies in every column. The PDF package prints the same two tables, from the same fields file, so the page and the report cannot say different things.

### The files

- `anisotropy_fea.frd` gains a per-ply read: each brick's ply from its nodes' z (the plies are unconnected layers, so a node belongs to one ply), the nodal state rotated by the ply's fibre angle (`stress_transformation`, ADR-0065), and the per-ply peaks in the fibre axes beside the global ones the record already holds. The record's `[frd]` block gains `ply_s1_max`, `ply_s2_max`, `ply_t12_max_abs` per ply with their nodes.
- A second results block in the `.frd`, or a `.vtu` beside it, carrying each ply's σ₁, σ₂, τ₁₂ in the fibre axes at the nodes, so an engineer sees the page's quantity in a viewer. Which of the two PrePoMax reads is UNVERIFIED until tried; `examples/export_vtk.py` already writes the kernel's per-ply material-axis stresses for ParaView.
- `docs/abaqus-export-recipe.md` gains the reading recipe for the validation set: `*El Print, position=CENTROIDAL` of S at the gauge-centre element with a section point per layer, or `tools/abaqus_extract_fields.py --layer-point middle` on the `.odb`; and for CAE: the layer, section point MID, "Quantity to plot: Discontinuities" off, averaging off, the material axes.
- `side_by_side` (ADR-0035) already pairs Abaqus field reports with the kernel element by element; the Abaqus column of the table is filled from its output when the reports are in the coupon's folder.
- The decision whether a team deck's orientation differs from ours is already judged by `equivalence`; the table's Abaqus column header names the deck's stated axis.

### The validation record

A record for `AS48552-UNT-L1` with all four columns is written once the Abaqus fields are exported, kept under the coupon (ADR-0042) and summarised in a public note without the team's numbers. The public check coupon `unnotched-im7-8552` gets the same table in its records, with the CLT column computed, as the test that holds this contract.

## Why (evidence)

The runs of 2026-11-08, in a cloud container, `apt` CalculiX 2.21, `anisotropy_fea` at `f05bedf`, on the two decks the founder sent (scratch script, not committed; the numbers are in the thread's document):

- `examples/convert_to_calculix.py` on `AS48552-UNT-L1-abaqus.inp` (nu13 = nu23 = 0, E3 = E2): CalculiX total grip force 4690.66 N, kernel 4706.78 N (0.34 %); centre-element strain [-0.001127, 0.003641, ~0] in both.
- `frd_peaks` on the `-nodal` `.frd`: von Mises 630.05 at node 68288 (0, 57, -0.254), SYY 632.99 at the same node, SXX 159.69 / -167.42, |SXY| 174.94, gauge SYY 488.23: PrePoMax's numbers to the digit.
- The `.frd` rotated per ply into the fibre axes, gauge-section median against the kernel's centre element: ply 1 (45°) 169.9 / 15.2 / -23.0 against 170.1 / 15.2 / -23.0 MPa; ply 2 (0°) 479.1 / -0.3 / 0.0 against 479.2 / -0.3 / 0.0; ply 4 (90°) -139.0 / 30.7 against -139.0 / 30.7.
- The same per-ply peaks: ply 2 σ₁ 633.0 at the corner node against 536.6 at the centroid of element 1164 (the Summary's number); ply 1 σ₁ 363.8 at node 68850 against 357.8 at the centroid of element 348; ply 1 σ₂ 27.2 at the centroid.
- The converted coupled deck's nodal per-ply peaks equal the `-nodal` deck's to four figures (633.0, 363.8, 350.6).
- The team's earlier deck `Tension-test-print.inp` (local, ADR-0042): `*Orientation, name=Ori-1` / `1., 0., 0., 0., 1., 0.`, axis 1 along global x.
- Not yet seen: the `Job-1.odb` fields as numbers (the screenshots only), so the Abaqus column above is read off a legend; UNVERIFIED until `tools/abaqus_extract_fields.py` runs on it.

## Consequences

- An engineer reads one table in which the same quantity sits in every column, and a second table that says in its title why its numbers are not expected to agree. The prose that explained the differences goes.
- The `.frd` read grows a per-ply rotation; the fields file and the record grow the per-ply peaks; the Summary component and the package's summary page change; the Abaqus recipe gains a reading section. No solver changes.
- A team deck counted from global x shows up as a 90° layer difference in the table's header, not as a silent mismatch.
- The page depends on the Abaqus fields being exported with `tools/abaqus_extract_fields.py` for its last column; without them it shows `-`.

## How we will know it was wrong

- An engineer with PrePoMax or Abaqus/CAE open beside the page cannot find a cell's value in their viewer with the cell's hint within a minute.
- The validation table's Anisotropy and CalculiX columns disagree by more than the record's tolerance in the gauge rows on a public check coupon, which would mean a solver or a rotation is wrong, not the presentation.
- The team asks again why the page and their viewer differ after the table is live.

## Amendment 1, 2026-11-08 (the Abaqus column leaves the page; an Abaqus run is read on the command line; decided by the founder)

**Context.** The tables shipped the same evening with the Abaqus column empty: no Abaqus is reachable from the hosted solvers (ADR-0045), so the column could only fill from files a person brings. A drop zone for the run's
`.dat` was started, then an agent on a local machine was proposed to make it automatic. The founder stopped both: "we want it to be easy for the
user, should be automatic"; then "don't put abaqus in table, open source calculix is enough".

**Decision.** The page's validation table has three columns, Laminate theory | Anisotropy | CalculiX, and the peaks table two; the coupon document prints an
Abaqus column only where the team's exported fields fill it (a team coupon with a comparison manifest), never an empty one. CalculiX stays the one
reference the site runs. An Abaqus run of our own deck, made by whoever has Abaqus, is read by `fea/tools/abaqus_beside.py`: `anisotropy_fea.abaqus_dat`
parses the `.dat`'s printed tables (the layout Abaqus 2025 prints), `anisotropy_fea.abaqus_summary` puts the reaction
(the `RF` TOTAL at the moving grip's reference node), the gauge strain (`SE2, SE1, -SE3`: the layup's axis 1 runs along the coupon, so the section strains
turn by a quarter) and every ply's σ₁ σ₂ τ₁₂ at the middle section point of each layer beside the kernel's on the same deck, with the record's tolerance
and floor; a `.dat` that prints the faces (an older deck) is refused with the points it printed. The `.dat` reader replaces nothing: the CSV field reports of
`tools/abaqus_extract_fields.py` remain the route for a team's model and for whole-field comparisons (`side_by_side`).

**Evidence.** On the founder's second run of 2026-11-08 the tool read 28 of 28 values within 3 %: reaction 4705 against 4706.8 N (+0.04 %), ply 2 (0°) σ₁
479.1 against 479.2 MPa, every ±45° and 90° ply's three components alike; the first run, without the section-point list, is refused as printing points 1
and 24 only. The validation record for the coupon stays the comparison note in the project files, since the coupon is a hosted job and not a folder under
`.local` (ADR-0042).

**Consequences.** "The page depends on the Abaqus fields being exported" above no longer holds: the page depends on CalculiX alone. The Summary's footnote
says where the Abaqus check lives. No API endpoint and no agent were added.

## Amendment 2, 2026-11-11 (every quantity Abaqus prints for a shell layer is compared, Mises and Tresca among them; decided by the founder)

**Context.** The founder set one workflow first (ADR-0089): the D3039 tension coupon built in Anisotropy and in Abaqus, with every output compared, "s11, s22, s12, s23, misses tresca, all of the FEA analysis". The quantity set above holds the reaction, the gauge strain and each ply's three in-plane components, and says von Mises is not reported for a composite; our kernel computes no Tresca and no principal stress.

**Options.** (1) Keep the set and explain the rest in prose: rejected, the team reads the quantities off Abaqus's own list. (2) Add Mises and Tresca as composite failure measures: rejected, they are not one (the engine's criteria judge a ply). (3) **Compare everything Abaqus prints for a shell layer as comparison quantities, each labelled as such (chosen).**

**Decision.** The comparison set grows to what Abaqus prints at a composite shell section point: each ply's S11, S22, S12 in its fibre axes; von Mises; Tresca; the maximum, middle and minimum principal stresses with the zero through the thickness among them; the pressure; the ply strains; and, at the gauge places, the reaction and the section strains and forces as before. Mises, Tresca and the principal stresses are labelled "what Abaqus shows; a comparison quantity, not a composite's failure criterion". S13 and S23 are not modelled by our membrane kernel: they are shown as "not modelled (membrane state)", never as a written zero, and Abaqus's transverse shear is judged against an absolute floor once its output is read. Each ply's three section points (bottom, middle, top) carry the same membrane values, which the document says. Abaqus stays off the page until the team's way in is decided (amendment 1); its numbers come in through the command line and the document.

**As built.** `recovery.ply_invariants` (theory section 6, beside `ply_mises`): Tresca, the three principal stresses and the pressure per element and ply, for a membrane or a shell state; `fields.py` writes them under `element.ply.invariants` with per-ply ranges and no display averages (the public fixtures grow by about 8 %, 1.11 to 1.20 MB and 1.29 to 1.40 MB). Tests: `fea/tests/test_ply_invariants.py` against closed forms (uniaxial, pure shear, equal biaxial, Mohr's circle on random states, a shell's two faces) and `fea/tests/test_fields.py`. The viewer, the deck's output requests and the readers follow in the next parts of the plan.

**Evidence.** The closed-form tests and their output are in the pull request. Which order Abaqus gives its principal stresses at a shell section point, and whether its Mises includes the transverse shear, are UNVERIFIED until a run of our deck prints them.

**As built, the viewer (2026-11-11).** The studio's Field list offers Tresca, the maximum, middle and minimum principal stresses and the pressure under Abaqus's names ("S, Tresca", "S, Max. Principal"), and each ply's strains E11, E22, E12 (engineering shear), as element values only. Clicking an element opens, beside its readout, every ply of that element as Abaqus/CAE's Query > Probe Values reads it for a composite shell: the element's number in its instance, the centroid, no averaging, each ply in its material axes, S11 S22 S12, Mises, Tresca, the principal stresses, the pressure and the strains, with "S13 and S23: not modelled (membrane state)" and a CSV of the same numbers (`lib/studio-fields.ts` `probeTable`, `probeCsv`; `components/studio/results-view.tsx` `ProbePanel`). Tests: `tests/probe-table.test.ts` and the first scenario of `tests/browser/studio.spec.ts`.

**Verified, 2026-11-11.** In Abaqus, the Mises, Tresca, pressure and principal stresses at a shell layer follow `recovery.ply_invariants` (the principal stresses with the zero among them), E12 is the engineering shear strain, and S13 and S23 are not part of a shell layer's S (Abaqus reports TSHR13, TSHR23). `fea/checks/abaqus-conventions.toml`.


## Amendment 3, 2026-12-08 (each ply's stress in the laminate axes x and y beside its fibre axes, on the page; drafted, not yet confirmed by the founder)

**Context.** The page shows each ply in its fibre axes alone: σ₁ σ₂ τ₁₂ and a shell's τ₁₃ τ₂₃. An engineer who checks a plate against a solution drawn in x and y, or reads a drawing's τxz, must turn every ply by its angle and work out a sign. On a 0° ply, whose fibres run along the length axis y ([ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md)), τ₁₃ is τyz and τ₂₃ is −τxz; on a ±45° ply σx is in no column at all. The package already writes each ply's stress in the laminate axes (`element.ply.stress_xy`) and a shell's τxz τyz (`element.ply.transverse_shear_xy`, [ADR-0053](ADR-0053-plate-bending-by-an-mitc4-flat-shell-with-five-dofs-on-the-laminates-a-b-d-and-transverse-shear-stiffness.md) amendment 2); the page did not show them.

**Options.** (1) Keep the fibre axes and say how to turn them: rejected, the sign is still the engineer's to get right. (2) Five more columns on the probe table: rejected, the table already scrolls sideways at fourteen. (3) Display averages for them too: rejected for now, five more per-ply arrays per node and face for a contour that the element values already give (as for the invariants, amendment 2). (4) **An axes switch on the probe table and fields of their own in the Field list, element values only (chosen).**

**Decision.** The probe table has an Axes choice, fibre axes (as before) or laminate axes: σx σy τxy and, on a shell, τxz τyz of every ply and face at the element's centroid, with no averaging. Mises, Tresca, the principal stresses and the pressure do not change with the axes and stay on the fibre axes' table; the package writes the strains in the fibre axes alone. The Field list has a group "Ply stress, laminate axes" with the same five, element values only, and the package writes their ends per ply and face (`ranges` `SX`, `SY`, `SXY`, `SXZ`, `SYZ`). The CSV carries both axes, the laminate axes by the names Ansys gives them. A value of the table below a billionth of its quantity's largest size anywhere in the model is the solve's round-off and is shown as 0 (a symmetric plate in bending writes some 3 × 10⁻¹⁷ at its mid-plane; the package writes nine figures, so nothing smaller is resolved beside the largest); the CSV keeps the numbers as written. The chat, the API's result questions and the MCP server still read "τxz" as the ply's τ₁₃ and τ₂₃; reading it in the laminate axes is a later amendment.

**As built.** `fea/src/anisotropy_fea/fields.py` (`LAMINATE_STRESS_NAMES`, `LAMINATE_SHEAR_NAMES`); `lib/studio-fields.ts` (`LAMINATE_COLUMNS`, the field options, `probeTable`'s `laminate` and `laminateNote`, `probeCsv`, `probeScales` and `shownValue` with `ROUND_OFF`); `components/studio/results-view.tsx` (`ProbePanel`'s Axes, `LAMINATE_GROUPS`). Tests: `fea/tests/test_transverse_shear.py`, `fea/tests/test_fields.py`, `tests/probe-table.test.ts`, the first scenario of `tests/browser/studio.spec.ts`.

**Evidence.** On the simply supported cross-ply plate under a sine load (`fea/tests/test_transverse_shear.py`), the mid-plane τxz beside the middle of the edge x = 0 is the Navier solution's within 0.5 %, and the 0° ply carries it as −τ₂₃ ("90: S23 = -tau_xz" in the package's own angles there); the page now shows τxz itself. On the public tension coupon fixture, the 0° ply's σy is its σ₁ (`tests/probe-table.test.ts`).

## Amendment 4, 2026-12-08 (the chat, the API's result questions and the MCP server read a ply's stress in the laminate axes by its own name; drafted, not yet confirmed by the founder)

**Context.** Amendment 3 put each ply's σx σy τxy τxz τyz on the page and left the chat, the API's result questions ([ADR-0100](ADR-0100-a-model-reads-a-loose-question-about-a-result-into-a-fixed-request-and-the-page-looks-the-values-up-the-model-is-shown-no-result-and-writes-none.md)) and the MCP server ([ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md)) reading "τxz" as the ply's τ₁₃ and τ₂₃. With the page's angles counted from the length axis y ([ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md)), a 0° ply's τ₁₃ is τyz and its τ₂₃ is −τxz, so "τxz in ply 2" was answered with the other component or the opposite sign; and the words the API gave a model for S13 called it "τxz on a 0° ply", which holds only for angles counted from x. A model was offered no quantity in the laminate axes at all.

**Options.** (1) Keep reading τxz as τ₁₃ and τ₂₃, with a note on the sign: rejected, the number shown is still not τxz on a 0° or a ±45° ply. (2) Turn τ₁₃ and τ₂₃ by the ply's angle in each reader: rejected, the package already writes τxz and τyz, and a second rotation in three readers is three more places for a sign. (3) **σx σy τxy τxz τyz as quantities of their own, read from the package's laminate-axes arrays (`element.ply.stress_xy`, `element.ply.transverse_shear_xy`), by their symbols, by their planes ("xz shear") and by the names Ansys gives them (SX, SY, SXY, SXZ, SYZ), in the chat's patterns, the API's typed request and the MCP server's result tools (chosen).**

**Decision.** "τxz", "tau xz", "txz", "xz shear" and "SXZ" read τxz, never τ₁₃ or τ₂₃; "τ13", "S13" and "interlaminar shear" keep reading the fibre axes. The API offers a model the five as quantities of their own, with words that name the axes ("ply shear stress through the thickness on a face normal to x, τxz, in the laminate axes"); S13 and S23 are described in the ply's own fibre axes and point to SXZ and SYZ. The MCP server's `result_values` and `result_extreme` take the same names and say that a drawing's or a paper's τxz is SXZ. τxy, τxz and τyz are read by their size where a sign is only a direction, as τ₁₂ is. A table that mixes the two axes says which columns are in the laminate axes. A membrane result refuses τxz and τyz as it refuses τ₁₃ and τ₂₃; a shell solved before the stress was written asks for the run again. The question banks gain a page with a shell's shear through the thickness: the clamped [45/0/-45/90]s plate of the nonlinear-geometry fixture, solved linear by our kernel.

**As built.** `lib/result-question.ts` (`RESULT_COLUMNS` SX to SYZ, `RESULT_ORDER`, the patterns, `PLANE_SHEAR`, `THROUGH_COLUMNS`, `axesNote`, `throughMissing` per column); `api/src/anisotropy_api/result_questions.py` (`QUANTITIES`) and `schemas.py` (`ResultQuantity`); `mcp-server/src/anisotropy_mcp/results.py` and `server.py`. The bank `tests/assistant-questions/result-values.json` (thirteen questions), its page "plate-shear" (`tests/fixtures/studio-plate-shear/fields.json.gz`, written by `fea/tests/test_transverse_shear.py`), and the harness's value rows naming each shell ply's face, as the page's table does. Tests: `tests/result-question.test.ts`, `api/tests/test_result_questions.py`, `mcp-server/tests/test_results.py`, the three checks of the banks.

**Evidence.** On the banks' clamped plate, every element's 0° plies hold τ₁₃ = τyz and τ₂₃ = −τxz on both faces, and its 90° plies τ₁₃ = τxz (`cd fea && uv run pytest tests/test_transverse_shear.py`); "tau xz in ply 2 at element 33" answers τxz −0.7611 MPa at the ply's bottom face where τ₂₃ is 0.7611 MPa; on its 45° ply 1 the same τxz −0.7611 and τyz 0.3962 MPa at the top face turn into τ₁₃ −0.8183 and τ₂₃ −0.2580 MPa (the ply's fibres 45° from y), and "τ13 in ply 1" still answers −0.8183. On the public tension coupon, ply 1 (45°) has σ₁ 413.9 and σ₂ 29.6 MPa at element 125, and its τxy, (σ₁ − σ₂) cos 135° sin 135° with τ₁₂ dropping out at 45°, is −192.2 MPa, as the chat answers. A real model reading the bank's questions in words: UNVERIFIED until the bank's real-model check runs.

## Amendment 5, 2026-12-08 (a ply stress through the laminate's thickness, drawn at the picked element; drafted, not yet confirmed by the founder)

**Context.** The ply table gives each ply's stress on its two faces at the picked element, a row per ply and face. How a stress runs through the laminate (σx jumping from ply to ply, τxz rising from zero on both faces to its peak inside) is the first thing an engineer draws to check a plate against a solution or a paper, and the page drew nothing: the engineer copied the CSV into another program. A shell's shear through the thickness is quadratic inside each ply ([ADR-0053](ADR-0053-plate-bending-by-an-mitc4-flat-shell-with-five-dofs-on-the-laminates-a-b-d-and-transverse-shear-stiffness.md) amendment 2), and the package wrote it on the faces alone, so a line between the faces would not be the curve the shell gives.

**Options.** (1) Leave it to the CSV: rejected, the product should draw its own graph. (2) Join the face values by straight lines for every quantity: rejected for the shear through the thickness, whose peak inside a ply it would cut. (3) Sample every ply at many heights in the package: rejected, many values per ply and element for one graph, when three fix a quadratic. (4) **A graph under the ply table, in the table's axes, of one stress chosen from the table's (σ₁ σ₂ τ₁₂ and a shell's τ₁₃ τ₂₃, or σx σy τxy and a shell's τxz τyz); the package writes each ply's shear through the thickness at the middle of its thickness too, so the graph draws the quadratic through the two faces and the middle (chosen).**

**Decision.** The graph puts z upward from the laminate's middle, ply 1 at the bottom, each ply a band labelled with its number and angle, and the stress across. Its values are the ply table's own, at the element's centroid with no averaging, round-off shown as 0 as in the table: a membrane's ply is one value through its thickness; a shell's in-plane stress is straight through each ply, as its theory gives it; a shell's shear through the thickness is the parabola through the ply's two faces and its middle. Each value is a dot with its ply, face and height. A result solved before the middles were written draws its shear straight between the faces and says to solve again for the curve; a result that does not state one ply thickness for every element draws each ply the same height and says so. The package writes `element.ply.transverse_shear_12_middle` and `transverse_shear_xy_middle` (element, ply, two components), element values only.

**As built.** `fea/src/anisotropy_fea/mesh.py` (`shear_at_ply_middles`), `recovery.py` (`transverse_shear_stresses`'s `xy_middle` and `12_middle`), `fields.py`; `fea/docs/theory.md` section 8.6; `lib/through-thickness.ts` (`throughColumns`, `throughProfile`, `throughLayout`); `components/studio/results-view.tsx` (`ThroughThickness` under the ply table); `app/studio/studio.css`. Tests: `fea/tests/test_transverse_shear.py`, `tests/through-thickness.test.ts`, the first scenario of `tests/browser/studio.spec.ts`. The banks' plate page (`tests/fixtures/studio-plate-shear/`) was written again with the middles.

**Evidence.** One material in four equal layers puts the middles on the parabola 3Q/(2h)(1 − 4z²/h²), 21/32 Q/h and 45/32 Q/h, to 1e-9; for symmetric and unsymmetric layups, Simpson's rule on each ply's faces and middle gives the shear forces back to 1e-9 with no ply split (`cd fea && uv run pytest tests/test_transverse_shear.py`). On the banks' clamped [45/0/-45/90]s plate, the profile the page draws of τxz at element 33 integrates by the same rule to the element's Q_x within 1e-6, continuous across every interface and zero on both free faces (`npx tsx --test tests/through-thickness.test.ts`).
