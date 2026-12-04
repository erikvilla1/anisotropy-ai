# ADR-0046: A coupon enters as an Excel input form the team fills in, read into the spec by a tool

- Status: Proposed; the ply rows' count of angles from x, across the width, is replaced by [ADR-0065](ADR-0065-coupon-ply-angles-are-counted-from-the-coupons-length-axis.md): form version 0.7 counts them from the coupon's length axis, and a 0.6 values file is refused, never reinterpreted; the studio's tension screen sends the material and the layup and the package chooses the other rows, each with its reason, by [ADR-0090](ADR-0090-a-tension-coupon-is-built-from-its-material-and-layup-and-the-standard-and-the-software-choose-the-rest-and-say-so.md); the Excel form keeps its rows; a coupon too short for its strain measurement is refused, amendment 9; a layup may give one ply thickness per ply row, amendment 10; twenty ply rows, so a symmetric stack of 40 plies is entered as printed, form 0.10, amendment 11 (proposed, for the founder to confirm)
- Date: 2026-10-25
- Decided by: Founder, 2026-10-25: an Excel input form like the audit form; the founder runs the engine and the team only fills in the form; solver inputs only for now; a library material by name or the team's own constants with their source, own constants never in the repository. | Drafted by: Claude Code
- Related: `fea/src/anisotropy_fea/intake.py`, `fea/src/anisotropy_fea/forms.py`, `fea/tools/coupon_form.py`, `fea/tools/coupon_from_form.py`, `fea/tests/test_intake.py`, [ADR-0018](ADR-0018-source-rights-classes.md), [ADR-0030](ADR-0030-models-from-a-spec-calculix-as-reference-solver.md), [ADR-0038](ADR-0038-coupon-identity-card-and-designation.md), [ADR-0039](ADR-0039-case-pages-attempt-history-and-one-index.md), [ADR-0043](ADR-0043-coupon-audit-scored-by-a-fixed-rubric-delivered-as-one-package-folder.md)
- Area: fea

## Context

- **The founder's aim.** The team should produce data with our engine. An engineer states a coupon test, we build and solve it, and the package goes back. The team recreates the model in Abaqus/CAE and audits it. Later the coupon is fabricated and tested, so the engine can be validated against a physical test.
- **What existed.** A coupon was described only by the TOML spec that `spec.py` reads. The documented way to start one was "copy a neighbour's spec". Nothing told an engineer which inputs are needed, in which units, or what is refused. No template existed anywhere in the repository (checked 2026-10-25).
- **Found on the way:**
  - The library has no short material code. The codes in coupon names (X840PW) are chosen by hand.
  - Only four library records give G13 and G23, which every spec and every Abaqus LAMINA material needs.
  - The documented step `regenerate_decks.py <coupon> <coupon>-nodal --ccx` stopped at the coupling spec and never wrote the twin's CalculiX deck.
  - A file could set `si = true` and skip unit conversion.
  - An unknown unit system crashed a tool instead of being refused.
  - The case pages crashed for a coupon that has specs but no CalculiX record yet.
  - The record tool did not create `ours/verification/`.

## Options considered

1. **The team edits the TOML spec.** Rejected:
   - the team would need the tools and the spec's vocabulary;
   - errors would show only when the founder runs it;
   - there are no pick-lists.
2. **A web form.** Rejected for now. There is nothing to host and no accounts yet (ADR-0006, ADR-0027), and it is far more code for one team.
3. **An Excel input form and a reader.** Chosen:
   - the team already fills in the audit form;
   - openpyxl is already a dependency;
   - the founder runs the engine.

## Decision

Option 3.

- **The form.** `fea/tools/coupon_form.py` writes it on demand, so the material list and the versions are current; no binary is kept in the repository. Its sheets:
  - **Coupon:** one labelled row per input in ten blocks, each with its unit and a line of help. The team's cells are yellow, and the fixed words are lists.
  - **How to fill it in.**
  - **Library materials:** the records the engine can resolve, with their constants, strengths, ply thickness, source and rights class.
  - **Record:** hidden; the form version and the engine version.

  The house style is shared with the audit form through `forms.py`.
- **The reader.** `fea/tools/coupon_from_form.py <form>`, through `intake.convert`:
  - It checks the cells and names every problem by its row, all at once (ADR-0003).
  - It names the coupon by the rules the coupon tests enforce: a code means one thing, and one thing has one code. Blank codes are reused or, for a layup, proposed.
  - It renders the team's build and its CalculiX twin, and lets `parse_spec` judge the exact text it will write. A spec refusal is reported with the form rows it concerns.
  - It writes `ours/<coupon>.toml` and `ours/<coupon>-nodal.toml`. It files the form as received in `team/<date>/` with a README, and writes a case-page skeleton when there is none (status in progress; attempt 01 is the intake). Then it prints the next commands.
  - `--replace` rewrites the two specs and nothing else. `--dry-run` writes nothing.
- **Fixed by us**, stated in the specs' comments and on the form:
  - units mm, MPa and N; element order 1;
  - plane stress and transverse isotropy for CalculiX (ADR-0030 amendment 1);
  - probes from the geometry;
  - max stress and Tsai-Hill when the material has strengths, no Tsai-Wu;
  - every output request.
- **Asked of the team every time:** G13 and G23.
- **The mesh.** An element size is turned into seeds with a node row on each tab line. When the team already has an Abaqus model, it gives that model's elements across, partition lines and rows per segment instead, so the audit's B1 row can match node for node. A compression amount is typed as a magnitude.
- **Only the four in-plane tests are offered.** Bending is refused by the model builder today.
- **The team's own constants.**
  - `material.source` marks them, and the engine gives them the rights class `user-supplied` (ADR-0018).
  - The deck heading, the coupon card, the document's material section, the package's `3-material/<name>.csv` and audit row B6 state the source.
  - The team comparison sets each value beside the one in the team's deck.
  - A spec with them may exist only under `.local/` (a test enforces it). They never enter `lib/`.
- **The fixes found on the way.**
  - `regenerate_decks.py` skips a CalculiX deck it cannot write and says why.
  - `parse_spec` refuses the loader's fields in a file, and turns an unknown unit system into a refusal.
  - The case pages and indexes say "no record yet". `coupon.py --all` skips such a coupon.
  - `record_from_dat.py` creates the folder it writes to.

## Why (evidence)

- **Tests, 2026-10-25.**
  - `cd fea && uv run pytest`: 417 passed.
  - `tests/test_intake.py`: 32. The public IM7/8552 stand-in filled in gives a spec equal to the stand-in's. Writer and parser agree. An element size lands a node row on each tab line. 17 refusals each name their row, and several problems come in one message. The open-hole block meshes the hole. The designation rules hold. The filing writes five files, refuses a second reading without `--replace`, and writes nothing on a dry run.
  - `tests/test_coupon_document.py`: two builds with the team's own constants, one without and one with a team deck.
- **End to end on the founder's machine, 2026-10-25,** with the public stand-in filled in on a fresh blank form:
  - The layup code L1 was refused: "L1 already names another stacking sequence on this machine". With the code left blank, the coupon was named IM7-UNT-L2.
  - `regenerate_decks.py IM7-UNT-L2 IM7-UNT-L2-nodal --ccx` wrote three decks and skipped the coupling spec's CalculiX deck by name.
  - `new_attempt.py` made attempt 02.
  - Our engine gave a reaction of 16211.7 N; CalculiX 2.22 gave 16161.3 N on the twin.
  - The record: 57 of 57 values within 3 % (floor 2 %), reaction +0.31 %.
  - `case_pages.py --check` exited 0.
  - `coupon.py IM7-UNT-L2` wrote the package with its PDF, the audit form and `3-material/im7-8552.csv`.
  - The demonstration coupon was then removed from `.local/fea/`.
- **The own-constants path, in a scratch folder:** the coupon IM7OWN-UNT-L1, rights class user-supplied, its deck heading line "material IM7-Team: the team's own constants: the NCAMP IM7/8552 report, typed in by the team; rights class user-supplied".
- **The team's experience with the form:** no evidence yet.

## Consequences

- **Easier.** An engineer states a coupon without our tools or vocabulary. Every refusal names its row. Every coupon starts with the same files, case page and commands. The team's own material data can be used without being published.
- **Harder.** The form's rows and the spec's fields must stay in step: a new spec field needs a row, its key-to-row entry and a test. Spec rules still arrive one at a time, because `validate_spec` stops at the first broken rule.
- **We depend on** the team filling in the form as given, and on openpyxl.

## How we will know it was wrong

- A coupon needs more than two form round trips before it reads.
- The team asks for inputs the form does not offer: bending, m-Pa units, second-order elements, Tsai-Wu, fabrication or test-plan fields.
- The team sends coupons by other means than the form.

## Amendment 1, 2026-10-26 (every row says what it means, and a Definitions sheet; form version 0.2; asked for by the founder)

**Context.** Trying the tools on 2026-10-26, the founder asked what the test kind is, what the mesh counts mean, why the material must be typed, what G13 and G23 are and why they are needed, what the probes are, and which way a 0 degree ply points. The founder then asked for the answers on the form ("I would like definitions to be on the excel sheet as to what it means ... everything that has to be put into the excel sheet ... so that the team doesn't ask questions as well and it is easy to understand what it is that they are inputting"). The form's help beside each row was a few words, often none.

**Options.**
1. Longer help beside each row only. Rejected alone: a row cannot hold an example and the reason behind it without becoming a paragraph.
2. Excel pop-ups on each cell (input messages or comments). Rejected: hidden until a cell is selected, not printed, and an input message holds at most 255 characters.
3. A plain explanation beside every row, and a Definitions sheet with each term, what it means and an example (chosen).

**Decision.** Option 3. `intake.write_blank_form` writes a short explanation beside every row of the sheet Coupon (all but the 14 later ply rows), and a sheet Definitions after the instructions, from `intake.GLOSSARY`: the coupon and its directions, the tests, the layup, the material, loading and grips, the mesh, and what we send back. The sheet states the direction convention our models and the team's Abaqus models share: the coupon lies with its length along y, ply angles are measured from x, so 0 = fibres across the coupon and 90 = fibres along the pull. For G13 and G23 without a measured value it gives the usual estimate for a tape, G13 = G12 and G23 = E2 / 3 (MIL-HDBK-17-3F, section 10.2.4.1, with nu23 = 0.5), and says a woven fabric has no reliable estimate; the form still requires both values. The row Library material shows that instruction until a material is picked. Labels align with the first line of their explanation. Form version 0.2; the reader accepts 0.1 forms unchanged, because the labels are unchanged.

**Evidence.** `cd fea && uv run pytest -q tests/test_intake.py`: 35 passed, among them `test_every_row_says_what_it_means`, `test_the_definitions_answer_the_first_questions` and `test_a_form_of_version_0_1_still_reads`. The blank form was exported to PDF by Excel and read page by page (Coupon two pages, Definitions three). The team's experience with it: no evidence yet.

## Amendment 2, 2026-10-28 (the Failure criterion and f12* rows; form version 0.3; asked for by the founder)

**Context.** The founder wants the engineer to choose the failure criterion in the studio (ADR-0051). The form had no row for it: `FPF_CRITERIA` fixed maximum stress and Tsai-Hill whenever the material had strengths, and Tsai-Wu could not be asked for because its interaction term had no row.

**Options.** (1) Keep the fixed pair and let the studio alone choose: two inputs for one coupon. (2) Two rows on the form, Failure criterion (all, one of the three, or none) and Tsai-Wu interaction f12*, read by the same checks (chosen).

**Decision.** Option 2. "all", the default, reports every criterion the material allows: maximum stress and Tsai-Hill, and Tsai-Wu when f12* is given. A criterion on a material without strengths, Tsai-Wu without f12*, and an f12* outside (-1, 1) are refused by row. The library id is now checked on the form too, so an unknown id names its row instead of the spec's `material.library`. Form version 0.3; a 0.2 form still reads, its new rows blank.

**Evidence.** `cd fea && uv run pytest -q tests/test_intake.py tests/test_values_input.py`: 35 and 28 passed (2026-10-28), among them `test_all_reports_every_criterion_the_material_allows` and the five refusals of `test_a_criterion_the_inputs_cannot_support_is_refused_by_row`. The team's experience: no evidence yet.

## Amendment 3, 2026-10-28 (the same rows as one JSON object, a values file; asked for by the founder)

**Context.** The studio (ADR-0051) sends the form's rows from the browser. This record rejected a web form "for now" because there was nothing to host; the API's coupon jobs (ADR-0050) are now the thing to host.

**Options.** (1) The browser writes an Excel file: a spreadsheet library in the browser to make a file the tool reads back. (2) A second schema of the rows in TypeScript: two sources of truth. (3) One JSON object whose keys are the rows' field keys, read by `intake.read_values` into the same `FormInput` the Excel reader gives, so `check_form` and everything after it are unchanged; the rows' definition exported once to `lib/coupon-form-definition.json` with a drift test (chosen).

**Decision.** Option 3. `form_version` is required and must be the current form's; `angles` may stand in for the ply rows; a mesh row may hold a list; an unknown key is refused by name. `intake.read_input` takes either file by its suffix; `convert` and `fea/tools/run_coupon.py` accept both and file the input in `team/<date>/` on every run, a `--replace` included, so each attempt row has its input. `intake.values_of_spec` reads a coupon's spec back into its rows (a spec in other units, of order 2, without plane stress, or asking for a set of criteria the row does not offer is refused by name), so the studio reopens a coupon to change it. The Excel form stays for the team.

**Evidence.** `fea/tests/test_values_input.py`: 28 passed (2026-10-28): the values give the specs the filled form gives; every refusal names its row; the public coupon and four filled variants read back into the values that made them; a values file is filed with its coupon.

## Amendment 4, 2026-10-28 (the bending tests on the form; form version 0.4)

**Context.** The flat shell kernel (ADR-0053) builds three- and four-point bending coupons from the spec, whose bending kinds the form did not offer ("Three- and four-point bending are not on this form yet").

**Options.** (1) A second form for bending: two files to keep in step. (2) The same form with a bending block, read only for the two bending tests, as the open-hole block is read only for open-hole tension (chosen).

**Decision.** Option 2. The Test row offers three-point bending and four-point bending; a block Bending holds Support span (mm), Overhang (mm, default 0) and Loading span (mm, four-point only); for a bending test the tab length is left blank and the grip rows are ignored, since the coupon rests on two support lines; Length must equal the span plus twice the overhang, stated and checked, not derived; the loading type is displacement, the nose's travel, pushed down by the amount given; the mesh is seeded so that a node row falls on each support and nose line; the results are read at the quarter span (a node and an element), the element beside the nose line being left out of the record. The studio's form shows the bending rows for the bending tests and hides the grips and tabs. The sheet Definitions explains the two tests and the spans.

**Evidence.** `fea/tests/test_intake.py` and `test_values_input.py` with the form at 0.4; the public bending coupon `fea/checks/three-point-im7-8552/` and its browser fixtures `tests/fixtures/studio-bending/`, made from a values file of the form's rows.

## Amendment 5, 2026-11-06 (the Units row; form version 0.6)

**Context.** Every row with a unit carried "(mm)", "(MPa)" or "(N)" in its label, so a coupon drawn in inches had to be converted by hand before it was typed (ADR-0061).

**Options.** (1) A form per unit system: four files to keep in step. (2) One form with a Units row, every row with a unit labelled in the stated system, and the check reading each number in that system (chosen).

**Decision.** Option 2. The row Units, first in "The coupon", takes one of mm-MPa, m-Pa, in-psi and in-ksi (the words of `UNIT_SYSTEMS`, matched without regard to case; blank means mm-MPa, the labels' own system); every row with a unit has a label in each system (`Field.label_in`), the check names rows and refusals in the stated system, and a coupon reads back in its stated system (`values_of_spec`). The blank form and the library sheet stay in mm and MPa. A values file states `units` beside its rows. The decks a form's coupon makes are written in `deck_units_of` the stated system (ADR-0061).

**Evidence.** `fea/tests/test_intake.py`, `test_values_input.py` and `test_checks.py` with the form at 0.6 (2026-11-06): the Units row's default, case and refusal; the public coupon restated in in-psi gives the same SI spec and a deck in mm-MPa; refusals name their rows in inches; a coupon reads back in in-psi.

## Amendment 6, 2026-11-06 (the code rows are optional overrides; the form stays at 0.6)

**Context.** ADR-0038 amendment 1 derives a blank material code. The rows Material code and Layup code stayed on the form so an older values file and the team's overrides still read.

**Options.** (1) Remove the two rows and raise the form version: rejected, every values file filed so far and the team's forms carry them. (2) Keep them as optional rows whose help says what a blank one does: chosen.

**Decision.** Option 2. Both rows keep their keys and their refusals (capital letters and digits; `L` and a number); their help text says that a blank code is reused or derived. No key changes, so `FORM_VERSION` stays 0.6 and `read_values` reads every file written since amendment 5. The workspace of [ADR-0062](ADR-0062-the-chat-becomes-a-workspace-product-a-solver-independent-project-three-columns-one-panel-per-step-the-assistant-beside-it.md) shows the two rows on its Advanced panel only.

**Evidence.** `fea/tools/export_form_definition.py` run on 2026-11-06 changed the two help strings and nothing else in `lib/coupon-form-definition.json`; `cd fea && uv run pytest -q tests/test_intake.py tests/test_studio_tool.py`: the blank form's rows, lists and record unchanged but for the help, the definition equal to the package.

## Amendment 7, 2026-11-08 (the Standard row a list, and the Specimen, tab and strain rows; form version 0.8)

**Context.** The Standard row took any text and nothing read it. The founder asked that the engineer pick the test, then the standard for it from a list, and that the coupon be checked against it ([ADR-0072](ADR-0072-a-coupons-test-standard-is-a-profile-of-clause-tagged-requirements-the-specimen-is-checked-against-and-a-deviation-is-reported-never-refused.md)).

**Options.** (1) Keep the free text and match it loosely ("ASTM D3039", "D3039 proportions"): rejected, one code would carry several meanings and nothing could be checked. (2) A list of "none" and the designations we check, with the rows a standard needs (chosen). (3) A Test list whose entries are the standards themselves: rejected by the founder, who chose the Test row first and a Standard list after it.

**Decision.** Option 2. Standard is a list: none, ASTM D3039/D3039M-17, ASTM C1869-18(2023); the check refuses a standard that does not cover the test, and a word not on the list, by the row. New rows: Specimen (A, B or other, required for C1869 and refused otherwise); Tab thickness, Tab bevel angle and Tab material (bonded tabs of the pulled and pushed tests, thickness and bevel together, drawn and reported, not modelled); Strain measurement and Strain measurement length (an extensometer or a strain gauge, both or neither, required for D3039). The rows go into the spec's `[test_method]`, `[tabs]` and `[strain]` and back (`values_of_spec`). `FORM_VERSION` is 0.8. A 0.7 values file still reads, because no row changed its meaning (`READ_VERSIONS`); a 0.7 Excel form still reads without the new rows (`ROWS_ADDED`); a 0.7 file whose Standard text is not on the list is refused by the row, and `fea/tools/migrate_standard.py` restates such a spec.

**Evidence.** `cd fea && uv run pytest -q tests/test_standards.py tests/test_migrate_standard.py tests/test_intake.py tests/test_values_input.py tests/test_checks.py tests/test_studio_tool.py`, run 2026-11-08, all passed within the full fea and engine suite (1179 passed, 7 skipped, 1 failed: `test_abaqus`, which needs the Abaqus licence, as before the change); a 0.7 values file and a 0.7 Excel form without the new rows read (`test_standards.py`).

## Amendment 8, 2026-11-09 (the Test row lists the fibre tow test, which the studio states with its own rows; no new form version)

**Context.** ASTM D4018 tests a fibre tow, not a coupon. The founder put it on the coupon form's Test list ([ADR-0074](ADR-0074-the-fibre-tow-test-is-a-word-on-the-coupon-test-list-with-its-own-rows-and-specimens-reduced-by-the-engine-with-no-model-and-judged-against-astm-d4018-as-a-test-record.md)).

**Options.** (1) Add the tow's rows to the Excel form: every coupon form would carry some thirty rows a coupon never uses, and a sheet has no room for a list of specimens. Rejected. (2) The word on the Test row, the tow's rows stated from the studio only, as a plate's lists are (chosen). (3) Leave the word off the Excel form: the studio's Test list and the Excel's would differ. Rejected.

**Decision.** Option 2. The Test row's words end with "fibre tow tension"; the Excel form refuses it by the row, naming the studio's tow panels, and `read_values` refuses a values file of the tow with a pointer to `studio_tool.py tow`. The tow's rows and its specimens are exported under `tow` in `lib/coupon-form-definition.json` and read by `anisotropy_fea.tow_test`. `FORM_VERSION` does not change (0.9 since ADR-0075): no coupon row changed, a values file written before reads the same, and an Excel form downloaded before only lacks the word.

**Evidence.** `fea/tests/test_intake.py` (the Test list's words on the blank form) and `fea/tests/test_tow_test.py::test_the_coupon_form_and_the_coupon_check_send_the_tow_elsewhere`, run 2026-11-09, passed.


## Amendment 9, 2026-11-25 (the form's reading refuses a coupon too short for its strain measurement; asked for by the founder's team)

**Context.** The form's reading checked that the length and the width are above zero and that the two tabs are shorter than the length, and nothing else about the size. The founder's team, 2026-11-25, asked whether there is a maximum or a minimum: "Can it be really big or really small?" Tried in a cloud container, both ends ended the setup check with no checklist at all, so the workspace was left with nothing to show. A 0.5 x 0.05 mm coupon raised `ValueError: -12.25 is not in list` in `intake.mesh_data`, where the extensometer's gauge length is longer than the coupon and its partition line falls outside it; a 100 m x 10 m coupon at the default 2 mm elements raised `MemoryError` in `femodel.mesh_for_spec`, 250 million elements. The spec already carries the first rule (`spec.py`, the gauge length must fit between the grips), but the rows are laid out before the spec is parsed, so the crash beats the rule. The second was closed the same evening by [ADR-0086](ADR-0086-every-edit-is-answered-by-our-kernel-as-a-labelled-preview-from-warm-workers-and-calculix-the-mesh-study-and-the-package-stay-on-the-full-run.md) amendment 1, which refuses a mesh past 40,000 elements from the spec's counts before anything is meshed.

**Options.** (1) Leave it and let the API report the crash: rejected, an engineer is told nothing about their own coupon and the check writes no checklist. (2) Catch the exception where the rows are laid out and turn it into a message: rejected, it names no row and would hide the next such bug. (3) A stated maximum and minimum length and width: rejected, no length is wrong in itself, a 2 m coupon is a real specimen, and ASTM D3039's own sizes are already reported as deviations, never refused (ADR-0072). (4) A second limit on the mesh here, in the form's reading: built first at 250,000 elements, then dropped, since ADR-0086 amendment 1 already holds the mesh to 40,000 and a limit here would also have held the file written for Abaqus or Ansys to it, which the founder chose to leave free. (5) Read the spec's own rule before the rows are laid out: chosen.

**Decision.** `intake.check_form` adds one rule, in the engineer's words and naming its rows: the strain measurement must fit between the tabs. A size the standard questions is still only reported, never refused, and the mesh's size stays ADR-0086's.

**Evidence.** `fea/tests/test_intake.py::test_a_refusal_names_its_row` holds the refusal. After the merge of ADR-0086 amendment 1, the two values files that crashed answer, from `fea/tools/studio_tool.py check`: "the 25 mm extensometer must fit between the tabs, 0.3 mm apart" (this amendment) and "the mesh would have 250,000,000 elements; our solver takes at most 40,000 in one model" (ADR-0086); the standard 250 x 25 mm coupon checks as before.

## Amendment 10, 2026-12-04 (plies that differ in thickness: one thickness per ply row; no new form version)

**Context.** The Ply thickness row took one number, and every ply of the layup was given it (`spec.spec_ply_thickness`). A real laminate often has plies of more than one thickness: a thick core ply, a cap of thinner fabric, two prepregs in one stack. Such a laminate could be stated only by splitting a thick ply into several of the thin one, which needs the thicknesses to divide, adds ply rows the form may not have (it holds 16), and hides what was asked. The workspace's AI, asked to set up a laminate whose middle ply is four times as thick as the others, had no row to say so.

**Options.** (1) Split a thick ply into thin ones: rejected, as above. (2) A thickness row per ply row (16 new rows): rejected, every coupon form would carry 16 rows that are blank for nearly every coupon, and the Excel form would change its version. (3) The Ply thickness row takes one number, as before, or one number per ply row, bottom first, split by commas: chosen.

**Decision.** Option 3. The row reads one thickness for every ply, or one per listed ply row, bottom first, split at a semicolon, a slash or a comma followed by a space ("0,127" stays one number with a decimal comma, as before); a values file may send a JSON list. Each is a finite number above zero, a list has one per ply row given, and a list whose numbers are all equal is that one number. A symmetric layup mirrors the thicknesses with the angles, and the tension coupon's rule that a layup read the same from both faces (ADR-0089 amendment 4) compares the thicknesses too. The spec's `layup.ply_thickness` is a number, `"library"` or a list (`spec.spec_ply_thicknesses` gives every ply's; `spec_ply_thickness` refuses a layup whose plies differ, so no caller can take one ply's for all). The model's section, and the CalculiX, Abaqus and Ansys decks, give each ply its own thickness; the coupon card, the preview, the STEP part table and the sketch state each listed ply's and the sum, and the package states each ply's, bottom first, where they differ. The workspace's `row` change and the planner's rows take the list in the model's units, as one number is taken. `FORM_VERSION` does not change: a value written before reads the same.

**Evidence.** `fea/tests/test_ply_thicknesses.py`: the spec, the form's reading and refusals, the card, every deck, and a laminate of a 0° ply of 0.1 mm and a 90° ply of 0.3 mm, symmetric, solving to the displacements of [0/90/90/90]s of 0.1 mm plies to round-off through our Abaqus deck read back. The package of a coupon whose plies differ is written (it named one ply thickness and failed until the B04 runner's full job found it, 2026-12-04): `test_the_package_states_each_plys_thickness_where_they_differ`, and a full job on a [0/90/45/-45]s IM7/8552 tension coupon of 0.15/0.3/0.15/0.15 mm plies, package written, 61 of 61 recorded values agreeing with CalculiX. `api/tests/test_setup_tools.py::test_the_ply_thickness_row_takes_one_thickness_or_one_per_ply_row`, `api/tests/test_planner_attacks.py::test_plies_that_differ_in_thickness_are_planned_one_per_ply_row`, `tests/studio-sketch.test.ts`, `tests/model-shape.test.ts`. Run 2026-12-04: `cd fea && uv run pytest -q -ra tests ../engine/tests` 3464 passed (one local record from an earlier hand run, kept outside the repository since, and one engine case collected while main was merged in, both passed on their own afterwards); `cd api && uv run pytest -q tests` 1584 passed, 301 skipped (no test database here; one timing test passed on its own once the fea suite had stopped); `npm test` 857 passed; `npm run typecheck` clean.

## Amendment 11, 2026-12-04 (twenty ply rows, so a symmetric stack of 40 plies is entered as printed; form version 0.10; a limit customers see, for the founder to confirm)

**Context.** The form held 16 ply rows: 32 plies mirrored, 16 unmirrored. A published 40-ply laminate (a symmetric stack of 20 plies a half, as an aircraft wing skin is laid up) could not be entered as printed; a benchmark run of 2026-12-04 had to enter it as a ten-row stack with the same A matrix instead. The founder's rule for benchmarks is that a case the product cannot set up is a capability to build, not a reason to go around it. The second solver's check was measured on 32 plies at most and is not started past them (ADR-0064 amendment 5), so rows alone would give a 40-ply coupon no second check.

**Options.** (1) Keep 16 rows: rejected, the laminate cannot be entered as printed. (2) Twenty rows, 40 plies mirrored, with the second solver's memory measured to 40 plies (chosen). (3) Forty rows, any 40-ply stack, unmirrored too: rejected for now, mirrored it would allow 80 plies, past anything measured, and a 40-ply unmirrored stack is rare in the parts we see; a later amendment can add rows with their measurement. (4) One layup row in notation ([±45/0₄/...]s) instead of a row a ply: rejected here, the page already reads the notation into the rows (`lib/layup.ts`), and the Excel form, the values file and every tool read the rows.

**Decision.** Option 2. `intake.PLIES` is 20: the Excel form, the values file, the workspace's layup panel (two rows of ten inputs, five on a narrow screen), the chat's layup notation (`lib/layup.ts`, `MAX_PLIES`), the suggestion rules (`suggestions.MAX_PLY_ROWS`) and the MCP server's `angles` list (read from the form's definition) all take 20. `FORM_VERSION` is 0.10; a 0.9 form or values file is read as it is, its four new rows blank (`ROWS_ADDED`). The second solver's memory is measured on 40 plies and `calculix.FITTED_PLIES` is 40 (ADR-0064 amendment 6).

**Evidence.** `cd fea && uv run pytest -q tests/test_intake.py tests/test_studio_tool.py tests/test_tension_input.py` (125 passed, 2026-12-04): the blank form's twenty rows, each explained; `cd api && uv run pytest -q tests/test_suggestions.py` (21 passed: the rules refuse a change past the twentieth row, and their limit is the form definition's); `cd mcp-server && uv run pytest -q tests/test_server.py` (40 passed: "At most 20 entries"); `npx tsx --test tests/studio-form.test.ts tests/layup.test.ts tests/studio-chat.test.ts` and five more (68 passed: `[0]20` reads, `[0]21` is refused). The second solver's memory on 40 plies: ADR-0064 amendment 6.
