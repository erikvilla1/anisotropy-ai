# ADR-0090: A tension coupon is built from its material and layup; the standard and the software choose the rest, and say so

- Status: Proposed; a coupon with no tabs held on its two end lines since amendment 4; each size row left blank chosen on its own and a blank field showing the value in use, amendment 1 (2026-11-14); the screen laid out as a model tree on the left by [ADR-0111](ADR-0111-the-fea-workspace-sets-a-model-up-in-a-model-tree-on-the-left-in-the-words-of-any-finite-element-program-and-the-chat-changes-the-same-tabs.md) (2026-11-18), the rows it sends unchanged; the screen sends the coupon's units and the package completes it in them, amendment 2 (2026-11-25); an own material given by its constants alone is named and sourced by the package, amendment 3 (2026-12-04)
- Date: 2026-11-11
- Decided by: Founder, 2026-11-11 (on the first plan: "another confusing non user friendly is the inputting for abaqus for abaqus deck it doesn't make sense why the user has to do all of that, it shouldn't be there, all we need is more simpler input for the user ... what we are trying to do is recreate the model with our AI/software gives us the output files boom"; then, asked: the screen is "Two choices + chat", and what may be changed is "Own material constants, Pull or force, Coupon size and tabs, Mesh size") | Drafted by: Claude Code
- Related: [ADR-0089](ADR-0089-only-unnotched-tension-under-d3039-or-no-standard-is-offered-until-its-abaqus-comparison-is-validated.md) (one test first), [ADR-0046](ADR-0046-coupon-intake-by-an-excel-input-form.md) (the form's rows), [ADR-0062](ADR-0062-the-chat-becomes-a-workspace-product-a-solver-independent-project-three-columns-one-panel-per-step-the-assistant-beside-it.md) (the workspace's panels), [ADR-0072](ADR-0072-a-coupons-test-standard-is-a-profile-of-clause-tagged-requirements-the-specimen-is-checked-against-and-a-deviation-is-reported-never-refused.md) (D3039's Table 2), [ADR-0003](ADR-0003-reject-invalid-input.md) (no silent defaults); `fea/src/anisotropy_fea/tension_input.py`, `lib/tension-screen.ts`, `components/workspace/tension-screen.tsx`, `fea/checks/d3039-im7-8552/`
- Area: fea
- Index: A tension coupon is built from its material and layup: the studio's screen asks for those two, four things may be changed, and the package chooses every other row by the D3039 class of the layup and stated rules, each listed with its reason on the screen and in the document; the IM7/8552 [45/0/-45/90]s pick builds the public D3039 check (proposed; built; each blank size row from Table 2 on its own and the values in use shown, amendment 1; laid out as a model tree by ADR-0111; the screen sends the coupon's units and the package completes it in them, amendment 2; an own material given by its constants alone is named and sourced by the package, amendment 3; a coupon with no tabs held on its two end lines, amendment 4)

## Context

The coupon workspace asked for a tension coupon in nine steps over about ninety rows: the test and the standard, the project, the geometry with its tabs and strain measurement, the layup and the material with G13 and G23, the loads and the grip kind and region, the mesh with "Your Abaqus mesh" (elements across, partition lines, rows per segment), a validate step, the run with the name of who runs it, and an Advanced panel with the Abaqus names of the part, the instance, the material, the layup and the section set. Most of those rows have one right answer for a D3039 coupon, or are already derived by the package when left blank (`intake.mesh_data` computes the partitions and seeds from an element size; D3039's Table 2 gives the size by the laminate's class). The founder found the input confusing and asked for the software to recreate the model from a simple input and hand back the files.

## Options considered

1. **Keep the panels and hide the advanced rows.** Rejected: most of what confused (G13, G23, the grips, the mesh, the strain measurement, the name) is not on the advanced panel, and the steps would still be nine.
2. **Fill the rows on the page with D3039's values.** Rejected: the page computes nothing (ADR-0051); the rules would live in two places.
3. **A preset the engineer loads, then edits.** Rejected: it leaves every row on the screen, which is what confused.
4. **The engineer gives the material and the layup; the package chooses every other row, each with its reason, and the page shows the list (chosen).** Four things stay changeable, as the founder named them.

## Decision

**The screen.** With the switch of ADR-0089 off, the coupon workspace is one screen: the standard (ASTM D3039, or no standard and the engineer's own size), the **material** (from the library, or the engineer's own constants), the **layup** (a notation, `[45/0/-45/90]s`), and **Build**. Folded under "Change a choice": the pull or force, the coupon's size and tabs, the element size; the own material's constants open when "My own material" is picked. The chat beside it fills the same choices from a sentence ("D3039 tension, IM7/8552, [45/0/-45/90]s") and asks only for what is missing. The check and the live preview run by themselves; Build runs the check and, when it is ready, the full analysis. The files (our Abaqus deck, the CalculiX deck and results, the document, the package) appear under Files. No Abaqus row is on the screen.

**The choices.** The page sends its own rows with `"input": "tension"`; `anisotropy_fea.tension_input.complete_tension` chooses every row the engineer left, before the setup check reads them, and never changes a row the engineer gave:

| Row | Chosen | Why |
|---|---|---|
| Test, units, standard | unnotched tension, mm-MPa, D3039 | the one test offered (ADR-0089); the decks' units; the test's standard |
| Width, length, tab length | D3039 Table 2 by the layup's class: 15 x 250 mm with 56 mm tabs for 0° unidirectional, 25 x 175 mm with 25 mm tabs for 90°, 25 x 250 mm for balanced and symmetric with our 56 mm grip length (Table 2 gives none) | the standard's size |
| Strain | an extensometer, 25 mm, at mid-length | D3039 §7.3; §7.3.2 allows 10 to 50 mm |
| Grips | nodal, on the whole tabs | the D3039 check and its CalculiX twin |
| Loading | a 1 mm pull | the model is linear: the loading at first-ply failure does not depend on it |
| Element size | 2 mm, structured, node rows at the tab lines and the extensometer's ends | the check's mesh; the full run adds a mesh study |
| G13, G23 | G13 = G12; for a tape G23 = E2 / 3, otherwise G23 = G12; to 0.01 MPa | the form's own estimates (its Definitions); only CalculiX's brick and the Abaqus shell's transverse shear read them, and a pull in the plane does not load them |
| Criterion | all; none when an own material gives not all five strengths | |
| Filled in by, date | the remembered name or "studio"; today | |

A layup in no Table 2 class, or a coupon under no standard, gets no size: the check asks for the length, width and tab length by row. Each choice is listed with its reason in the checklist (`built`), on the screen under "How we built it", and in the coupon's document (a section of the problem chapter, read again from the values file the job filed).

**The reference is the default path.** IM7/8552 with [45/0/-45/90]s under D3039 builds the public check `fea/checks/d3039-im7-8552` node for node, set for set and card for card. The check's spec takes the two rows that differed: G23 = E2 / 3 = 2987.73 MPa in place of a nominal 3000 MPa, and the studio's second element probe beside the bottom tab.

The full panels stay, unchanged, for the hidden tests in development (`ANISOTROPY_ALL_TESTS=on`). The Excel form keeps its rows for the team (ADR-0046).

## As built (2026-11-11)

- `fea/src/anisotropy_fea/tension_input.py` (`complete_tension`, `d3039_class`, `Built`); `intake.read_values` completes a values file that says `"input": "tension"` and refuses any other input word; `FormInput.built` and `Checklist.built` carry the list to the check's answer.
- `fea/checks/d3039-im7-8552`: G23 and the near-grip probe; both decks regenerated; the CalculiX record re-pinned on a new CalculiX 2.22 run (every value moved in its fifth significant figure or later; the reading says so).
- `docs/models/coupon.py`: `tension_choices`, `built_section`, in the problem chapter.
- Page: `lib/tension-screen.ts` (`tensionValues`, `tensionMissing`, `builtLines`), `components/workspace/tension-screen.tsx`; the workspace shows it with the switch off; the live solve sends its rows; the chat's steps are the material, the layup and, under no standard, the size (`nextStep(form, simple)`), and it waits for the API's switch before its first question.
- Tests: `fea/tests/test_tension_input.py` (each class, a layup in no class, given rows kept, the transverse moduli, the input word, and the reference pick against the check's model and deck); `fea/tests/test_coupon_document.py` (the section); `tests/tension-screen.test.ts`; the browser scenario of the screen in `tests/browser/studio.spec.ts`; the stand-in API's switch is on by default, so the other scenarios keep testing the full panels.

## Why (evidence)

- `intake.mesh_data` already derives the check's mesh from a 2 mm element size, nodal grips and a 25 mm extensometer (nx 12, seeds 28, 28, 12, 28, 28); `fea/tests/test_tension_input.py` builds the check's model from the two inputs.
- The tests and their output are in the pull request.

## Consequences

- Building a D3039 tension coupon takes two inputs. Every value the software chose is visible, with its reason, on the screen and in the document.
- The full panels are a development view until the other tests return; each will need its own short screen and its own choices when it is enabled.
- The G13/G23 estimate for a fabric is a placeholder (taken equal to G12); a membrane pull does not load it, a bending test would.

## How we will know it was wrong

- An engineer cannot state a coupon they need with the two inputs and the four changes (for example a tabbed coupon of a fabric under D3039 that falls in no class, or a coupon that needs coupling grips).
- A choice listed under How we built it differs from what the deck holds (a test of the reference pick fails).

## Amendment 1, 2026-11-14 (each size row left blank is chosen on its own, and a blank field shows the value in use; the founder asked "why is the geometry fixed")

**Context.** The founder saw 250 × 25 mm with 56 mm tabs for AS4/3501-6 [45/0/-45/90]s and asked why the geometry is fixed. It is not: D3039 Table 2 gives 25 × 250 mm for a balanced and symmetric layup and no grip length, and 56 mm is the software's choice; all three can be changed under Change settings. Two things made it look fixed. Under D3039 that panel starts folded and its fields stay blank, so nothing on it says what is in use. And `complete_tension` dropped Table 2 for all three rows as soon as one was typed (`size_given = any(...)`), so a width alone left the length and the tab length empty and the check refused the run.

**Options.**
1. *Each blank size row from Table 2 on its own; a blank field shows, as its placeholder, the number the latest check chose* (chosen). The check still reports a deviation from Table 2 and never refuses it (ADR-0072).
2. *Keep all or nothing and say so on the screen.* Rejected: typing one dimension is the common change.
3. *Fill the fields with the chosen values.* Rejected: the rows would then be the engineer's, and a later change of layup class would keep the old size.

**Decision.** Option 1. `size_from` says which rows were typed and that the rest come from Table 2, for example "the width as you gave, the rest from ASTM D3039/D3039M-17, Table 2, ...". The placeholders come from the check's `built` list (`valuesInUse` in `lib/tension-screen.ts`); the page chooses none of them, and the live preview's check refreshes them after each edit.

**Evidence.** `fea/tests/test_tension_input.py`: a width of 30 mm alone gives 30 × 250 mm with 56 mm tabs and a ready setup check, and so does a typed length with a typed tab length (13 passed). `tests/tension-screen.test.ts`: the placeholders are the built numbers only. No browser check of the placeholders yet.

## Amendment 2, 2026-11-25 (the screen sends its units, and the package completes the coupon in them; "show all the rows" is answered)

**Context.** The site check's second run (ADR-0138) found that "switch to inches" on the tension screen left the setup check working past a minute. The chat switches the coupon's units and the screen then shows its rows in inches, but `tensionValues` sent no `units` row, and the blank form's element size in inches (2 / 25.4 = 0.0787 in) went with it. The package read the coupon as mm-MPa and meshed it at 0.0787 mm: on a machine with 15 GB, one process reached 12 GB and was stopped for memory. `complete_tension` also chose every row in millimetres and MPa, whatever the coupon's units. The same run found "show all the rows" left without an answer here: the chat opened the full form's Advanced panel, which this screen does not have.

**Options.**
1. *The screen sends its units when they are not mm-MPa; the package chooses each row in the coupon's units* (chosen): D3039 Table 2's own inch sizes for a coupon in inches (the standard states them apart, `Preset.values_in`), our other choices (the 56 mm grip, the 25 mm extensometer, the 1 mm pull, the 2 mm mesh, the G13 and G23 estimates) converted, to six significant figures, with the millimetres they were chosen in named in the reason ("2.20472 in (56 mm)"). The blank form's element size in the coupon's units is left to the package, as in millimetres.
2. *The tension screen works in mm-MPa only and refuses a switch.* Rejected: the chat offers inches on this screen ("can I use inches?" answers yes), the full form takes them (ADR-0061), and the run and its files already come back in the coupon's units.
3. *The page converts every row to mm before it sends.* Rejected: the page converts nothing (ADR-0052), and the results would come back in mm beside rows shown in inches.

**Decision.** Option 1, as a fix: the founder asked for the three problems the run found to be fixed ("yes", 2026-11-24 8:10 PM PT). mm-MPa goes unsaid, so the package's choice of it stays under How we built it; How we built it labels its rows in the coupon's units. "show all the rows" is answered on both screens, "All inputs": on this one, that every row is in the model tree, which opens at its top; on the full form, that the names and codes are under Advanced, which opens.

**Evidence.** `fea/tests/test_tension_input.py::test_a_coupon_stated_in_inches_is_completed_in_inches`: 1.0 × 10 in from Table 2, 2.20472 in tabs, a 0.0787402 in mesh, a ready setup check with 1,764 elements against 1,488 for 25 × 250 mm (15 passed). `tests/tension-screen.test.ts`: `units` sent for inches, not for mm, and the inch default element size left out. Browser, `tests/browser/studio.spec.ts`, "on the tension screen a switch to inches sends the units ...": passed with the three tests of the tension screen and of inches. On this machine, against the local API: after "switch to inches" the check answered in about a second, "Yes, ready to run", 0.03937 in giving 3598 lbf at R 1.064 (the mm coupon: 1 mm, 16,210 N, R 1.033; the inch coupon is 1.6 % wider and its free length 2.9 % longer, which accounts for both).

## Amendment 3, 2026-12-04 (an own ply material given by its constants alone is named and sourced by the package, and says so)

**Context.** A problem stated in words, typed or pasted into the chat, often gives the ply material by its constants alone ("E1 = 140 GPa, E2 = 10 GPa, G12 = 5 GPa, nu12 = 0.3"), with no name and no source. The chat's proposals fill the constants (ADR-0088), but the screen still required two rows the statement does not hold: a name with no spaces and the source of the numbers. Both are hidden from the model (R-11), so the chat asked for them one by one, and the setup could not be checked or run until the engineer made up a name. The name only labels the material in the model's files; the coupon's material code is derived from the constants, never the name (ADR-0038 amendment 1, `intake.material_meaning`). The same screen already writes "Filled in by", the date and where the size comes from, each with its reason.

**Options.**
1. *The package chooses the name and the source when only the constants are given, each listed with its reason under How we built it and in the document* (chosen): `OWN-PLY`, which the Abaqus name rule accepts, and "the constants as you gave them". A name or a source the engineer gives is kept; a library material gets neither. The full form for the hidden tests keeps both rows required, as the Excel form does.
2. *The chat proposes a name and a source from the message.* Rejected: a statement that gives neither leaves nothing to propose, and R-11 keeps sources and names away from the model.
3. *Keep asking.* Rejected: the engineer is asked for a label the model does not need and a source their message already is, and a pasted problem stalls on it.

**Decision.** Option 1, proposed. `tension_input._own_identity` chooses both rows for the tension coupon, the open-hole coupon, three-point bending and a plate on the model tree, only when no library material is picked and an own constant is given. The page no longer counts the name and source as missing (`OWN_REQUIRED`), the tension screen's chat asks an own material for its constants only, the Material tab shows the two choices, and the setup reading the planner sees calls a material given by its constants alone an own material. It changes no number of any result. Founder's rule for the product's AI (2026-12-04): a problem a customer states must be solvable through the product's own AI, and what it cannot do is built as a general ability.

**Evidence.** `fea/tests/test_tension_input.py::test_an_own_material_given_by_its_constants_alone_is_named_and_sourced_and_says_so` (tension, three-point bending, plate: the two choices and their reasons, a given name and source kept, none for a library material, and the setup check ready with the list closed). `tests/tension-screen.test.ts` (nothing missing with the constants alone, no name sent), `tests/studio-chat.test.ts` (the screen's chat asks no name or source, the full form still does), `tests/model-tree.test.ts` (each choice in one tab), `api/tests/test_setup_tools.py::test_a_coupon_is_read_as_held_by_its_test` (an own material read by its constants alone).

## Amendment 4, 2026-12-26 (no tabs is a coupon held on its two end lines; not yet confirmed by the founder)

**Context.** The setup check says "0 for no tabs". With 0 the software still chose to hold the tabs, and the specification then refused the coupon.

**Decision.** Where the tab length is 0 and no grip region is given, the grips hold the two end lines, and the choice is listed with its reason. Any other tab length is held over the whole tab, as before.

**Evidence.** `fea/tests/test_tension_input.py`.
