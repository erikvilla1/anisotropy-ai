# ADR-0061: A coupon is stated in the unit system the engineer picks, its results and document come back in that system, and its decks stay in the deck system

- Status: Proposed; since amendment 2 (decided by the founder) the API converts a value of the other unit system with the engine's constants and shows it as given, and a message whose sizes mix the systems keeps the coupon's
- Date: 2026-11-06
- Decided by: Founder, 2026-11-05 and 2026-11-06 ("i see the units are hard coded to only GPa, i want it to be flexible to U.S and other S.I units like MPa, mm, m etc freedom for the user to pick the units"; asked whether the solver and decks would show the units the user selected, and told that the decks stay in one system while the results, the PDF and the package's PDF read in the user's units: "yes, make no mistakes"); 2026-12-09 (amendment 2: chose "Convert it and show both" on a decision card, a value of the other unit system converted exactly and shown beside the value as given) | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md), [ADR-0002](ADR-0002-si-units-inside-the-engine.md), [ADR-0003](ADR-0003-reject-invalid-input.md), [ADR-0046](ADR-0046-coupon-intake-by-an-excel-input-form.md) (amendment 5), [ADR-0051](ADR-0051-the-coupon-studio-a-browser-page-through-the-api-with-the-fea-package-computing-every-number.md), [ADR-0055](ADR-0055-the-studio-opens-on-a-guided-chat-that-fills-the-same-form-rows-and-the-full-form-stays-one-click-away.md), [ADR-0060](ADR-0060-the-chat-solves-laminate-problems-through-the-case-solver-with-every-value-in-its-own-unit.md); `fea/src/anisotropy_fea/units.py`, `fea/src/anisotropy_fea/intake.py`, `docs/models/coupon.py`, `lib/studio-chat.ts`, `fea/tests/test_deck_units.py`, `fea/tests/test_intake.py`, `fea/tests/test_checks.py`, `fea/tests/test_coupon_document.py`, `tests/studio-chat.test.ts`, `tests/browser/studio.spec.ts`
- Area: fea

## Context

ADR-0060 made the chat's laminate problem free in its units and left the coupon flow in mm and MPa: every row of the coupon input form (ADR-0046) carried "(mm)", "(MPa)" or "(N)" in its label, the checklist, the preview, the document and the package read the coupon in those units, and `units.py` knew two systems, `mm-MPa` and `m-Pa`, both of them deck systems. An engineer with a coupon drawn in inches and a datasheet in psi had to convert every number by hand before typing it, and read the results back the same way. The founder asked for the same freedom the laminate flow has.

Three facts shape the choice. The engine works in SI inside and converts only at entry and exit (ADR-0002), and nothing in the browser may compute a number (ADR-0001), so the page cannot convert. An Abaqus or CalculiX deck carries no units: every deck we write, read back, compare with the team's and record is in one of the two metric deck systems, and the team's own decks are stated in one of them (`team.py`), so a deck in inches would have no twin to compare with and no reader. A coupon job takes about ninety seconds of finite elements; the laminate flow re-solves the problem in another system on a toggle because it solves in milliseconds, which a coupon job cannot.

## Options considered

1. Convert in the browser: a unit menu, the page multiplies by the factor and sends millimetres. Rejected as in ADR-0060: a number the page computes, a second factor table that can drift, and a run record of values the engineer never typed.
2. A separate `stated_units` field beside `CouponSpec.units`, the deck's system staying in `units`. Rejected: two unit fields on every spec, every reader of a spec choosing between them, and a coupon file that states its units twice.
3. `CouponSpec.units` is the system the coupon is stated and read in, one of four: `mm-MPa`, `m-Pa`, `in-psi`, `in-ksi`. Every deck we write, read, compare and record is in `deck_units_of(units)`: the stated system when a deck is written in it (`mm-MPa`, `m-Pa`), `mm-MPa` otherwise. The reader-facing outputs (the checklist, the preview, the fields, the explanation, the document's problem, results and cover chapters, the values a coupon reads back into) use the stated system; the decks, the deck chapters, the CalculiX record, the audit, the verification, the team comparison and the package's CSV files use the deck system, and every one of them says which (chosen).
4. Decks in the stated system too, inches included. Rejected: a deck in inches has no twin among the team's metric decks (`team.py`), the public checks and CalculiX records are all metric, and a deck carries no units for a reader to tell them apart by.

For the chat: a message that names another system while dimensioned rows are already stated is refused with the reason, and an explicit switch (the Units menu on the test question, or a message that asks for the switch) clears the dimensioned rows and says which, so no number is ever read in a system other than the one it was typed in. A value typed without a unit takes the stated system's unit; a value typed with a unit of another system is converted by nothing: the chat reads the number and leaves the check to refuse it. The decks are never re-solved in another system after the fact; a coupon stated in in-psi is solved once and read in in-psi.

## Decision

Option 3. `units.py` gains `in-psi` and `in-ksi` (from the engine's `INCH`, `LBF` and `PSI`, one set of constants for the repository), `DECK_UNIT_SYSTEMS`, `DECK_UNITS = "mm-MPa"`, `deck_unit_factors` (refuses a system a deck is not written in: "An Abaqus deck carries no units."), `deck_units_of`, `units_words` and the `UNIT_LABEL` table that every document, the studio and the case pages share. The deck reader (`model.to_si`), the deck writers, `femodel` (whose heading says "units of this deck: mm-MPa (the coupon is stated in in-psi)"), `compare`, `audit`, the plots, the CalculiX record and the examples take the deck system from `deck_units_of(spec.units)`.

The form (version 0.6, ADR-0046 amendment 5) gains a Units row, first in "The coupon", with the four systems as its words; every row with a unit has a label in each system (`Field.label_in`), the check names rows in the stated system ("Length (in)"), and `values_of_spec` reads a coupon back in its stated system. The checklist's units item says "every row in in, psi and lbf; the results come back in the same units; the Abaqus and CalculiX decks are written in mm, MPa and N, as every deck we solve is". The document states the problem and the results in the stated system, adds a note when it differs from the deck system, and the package's README says "Numbers in the files are in mm, MPa and N; the PDF states the coupon in in, psi and lbf, as the team did."

The page converts nothing: `fea/tools/export_form_definition.py` writes each row's label and default in every system, the systems' words and labels, the deck system, and each library material's E1, E2, G12 and ply thickness in every system into `lib/coupon-form-definition.json`, and the chat reads them from there. The chat's test question carries the Units menu; its widgets, chips, tape estimate, thickness note and summary take their labels and figures from the definition.

## Why (evidence)

- `cd fea && uv run pytest -q tests/test_deck_units.py tests/test_intake.py tests/test_values_input.py tests/test_checks.py tests/test_spec.py`: the four systems' factors and `deck_units_of`; the public IM7/8552 coupon restated in in-psi gives the same SI spec, a deck written in mm-MPa with the heading above, and a card in inches; own constants typed in psi are the same material; every refusal names its row in inches; the checklist of an inch coupon reads "9.84252 by 0.984252 in, 2.20472 in tabs" and warns "Msi typed as psi"; a coupon reads back in in-psi.
- `cd fea && uv run pytest -q tests/test_coupon_document.py`: the in-psi public coupon's document reads "lengths are in in, stresses in psi, forces in lbf" with the deck note, its deck heading names both systems, and its README says where each number's units are.
- `npm test` (`tests/studio-chat.test.ts`, `tests/studio-form.test.ts`): labels, summary, chips and library constants per system; "pulled 0.04 in" and "2000 lbf" read in in-psi; a message naming another system refused while rows are stated, an explicit switch clearing them; `blankForm("in-psi")` taking the engine's element size for inches.
- `tests/browser/studio.spec.ts`, "a coupon stated in inches and psi is read, labelled and sent in those units": the chat with in-psi picked shows "G13 = 680000, G23 = 433300 psi" and "Ply thickness 0.0072 in", sends `units: "in-psi"` with the lengths in inches and the force in lbf to `POST /v1/coupon-jobs/check`, refuses "pull it 1 mm, in millimetres", and the full form reads "Length (in)".
- The counts and the full outputs are in the pull request of this change.

## Consequences

Easier: an engineer states a coupon in the system of their drawing and datasheet and reads every result, the checklist and the PDF in it; the labels, defaults and library figures the page shows in each system are the engine's; the laminate and coupon flows follow one rule (the engine converts, the page converts nothing).

Harder: the deck chapters, the audit and the package's files read in the deck system while the PDF's problem and results read in the stated one, and a reader of an inch coupon's package must read the sentences that say so; a coupon's units are fixed once typed, and changing them in the chat clears the dimensioned rows; `in-ksi` and `in-psi` share labels but for the stress, which the checklist's "Msi typed as psi" warning watches.

We now depend on `UNIT_LABEL` in `units.py` as the one table of labels, on `deck_units_of` at every place a deck is written or read, and on the form definition JSON carrying the per-system figures, held equal to the package by `fea/tests/test_studio_tool.py`.

## How we will know it was wrong

- A team deck arrives in inches and we need to compare with it: the deck system stops being a function of the stated system, and option 4 returns with a reader for inch decks.
- Engineers ask to see a solved coupon's results in another system without solving again: a conversion of the results on exit, in the API, as the laminate flow's re-solve is today.
- A number on the page in one system differs from the engine's in that system: the definition JSON has drifted, and `test_studio_tool.py` must have missed it.

## Amendment 1, 2026-12-09 (a number typed in the other system's units is left unread and named, never read in the coupon's units; not yet confirmed by the founder)

**Context.** The chat's own reader (`readMessage` in `lib/studio-chat.ts`) reads every number in the coupon's units, and it reads a number by the words before it ("ply thickness 0.0072") without looking at the unit after it. On the live site a stated setup in a coupon stated in mm said "cured ply thickness 0.0072 in.": the chat said "ply thickness 0.0072 mm", 25.4 times thin, with no word. A bare "in" is not read as naming inches (`unitsNamed`: too common a word), so the message was not taken as naming another system either. The API's proposals already refuse a unit of the other system ("converted only between the decimal units of one system ..., never across").

**Options.**
1. Convert the number to the coupon's units in the page. Rejected: the page converts nothing (this record), and a conversion here would be a second place that converts.
2. Leave such a number unread and say so, with the two ways on (chosen). Nothing is read wrong, and the engineer sees what was left out.
3. Convert in the API and engine, which hold the one set of unit constants. Not taken here: it changes what this record and the proposals decide (the founder's call); a statement that mixes systems (a datasheet in Msi and inches, a drawing in mm) still cannot be stated whole in either system, and that question stays open.

**Decision.** Option 2. Before it reads, the chat blanks every length or force written in a unit of the other system (`otherSystemValues`): in a coupon stated in mm or m, inches (`in`, `inch`, `inches`, `"`), feet, kips, lbf and lbs; in one stated in inches, mm, cm, m, kN and N. A size written "250 x 25 mm" is one value. A bare "in" is inches only where it ends the number's phrase (before punctuation, the end, or a length word such as thick, wide, long, diameter, hole, tabs, span or "per ply"), so "4 in the middle" or "45 in ply 3" is no length. The chat's note names them ("Not read: 0.0072 in (US units). This coupon is stated in mm, MPa and N, and the page converts nothing: give it in those units, or say “switch to in, psi and lbf” to restate the coupon."), also after a message that switches a blank coupon's units. The rest of the message is read as before. The founder has not confirmed it.

**Evidence.** `npx tsx --test tests/studio-chat.test.ts`: 14 passed, one new: a ply thickness in inches unread in an mm coupon with the rest read, the inch mark and "inches" read as inches and "4 in the middle" and "45 in ply 3" not, millimetres and kN unread in an inch coupon with "250 x 25 mm" as one value, the note after a switch, and no note when nothing is in the other system's units. `npm test`: 981 passed, 0 failed.

## Amendment 2, 2026-12-09 (a value in the other unit system is converted by the API with the engine's constants and shown as given; a message whose sizes mix the systems keeps the coupon's; a strength is no test; a value restated is no change; confirmed by the founder)

**Context.** A problem stated whole on the live site gave the coupon's sizes and loads in mm and kN and the ply's thickness and the material's constants in inches, Msi and ksi, as a datasheet gives them. The page's reader took the first unit word ("ksi") as the coupon's system and switched it to inches: a 56 mm tab became 56 in, the size and the forces in kN were not read, and "in-plane shear 13.22 ksi" in the material's sentence was read as asking for the in-plane shear test ("not offered yet"). Amendment 1 keeps a number of the other system from being read in the coupon's units on the page, but where the model reads, the setup tools, the proposals (ADR-0088, Units) and the shape tools refused every value of the other system, so such a statement could not be set at all; amendment 1 left the conversion as the founder's call. A step that set a row to the value it already held was refused as no change, so a plan that restated the setup in full stopped there.

**Options.**
1. Keep refusing a value of the other system. Rejected: a statement written as datasheets give it cannot be set, and the engineer converts by hand, the error this record set out to remove.
2. Convert in the page. Rejected as before: the page converts nothing (ADR-0001).
3. Convert in the API with the engine's constants, once, store the converted value, and show the value as given beside it (chosen).
4. Take the system of a mixed message from its first unit word or from which system most of its numbers are in. Rejected: a guess reads numbers in the wrong unit when it is wrong. The coupon's own system is kept.

**Decision.** Option 3, with the page's part of option 4's rejection.

- The API converts across the systems with the engine's `INCH` (0.0254 m) and `LBF` (4.4482216152605 N), both exact by definition, and `PSI` as `LBF / INCH²`, in 40-digit decimals rounded once to 15 significant figures (`coupon_converted`, `ACROSS_DIGITS` in `api/src/anisotropy_api/proposals.py`). The value is stored once in the coupon's system and never converted back; the change line says what was given: "Tab length (mm): blank → 38.1 (1.5 in as given)". This holds for the setup tools' rows (`setup_tools._row_change`), a plate's pressures, forces and moves, a force per unit of width, the shape tools' sizes (`shape_tools`) and the proposals, whose card already shows "written 1.5 in". The Units row stays the coupon's: no tool changes it (`setup_tools.FIXED_ROWS`).
- The page still converts nothing. Its reader leaves unread, and names, every length or force in a unit other than the coupon's own (`otherSystemValues` in `lib/studio-chat.ts`): the other system's units, and also centimetres or metres in a coupon stated in mm, millimetres in one in m, and feet in one in inches. The note offers a switch of system only for a number of the other system. A size whose two numbers carry different units is two values.
- The system a message states is the one its lengths and forces are in (`statedSystem`): all SI, the SI system it names, else the coupon's own if it is SI, else mm-MPa; all US, the same way. When a message's lengths and forces are in both systems, the coupon's own system is kept and nothing is guessed. Where a model reads, the message goes to it (`readsIntoRows` in `lib/chat-route.ts`), so each number reaches the API with its own unit and is converted; with no model, the other system's numbers are left unread and named. A strength in ksi no longer restates a coupon whose sizes are in mm.
- A material's property with its value is not a request for a test (`PROPERTY_VALUE`): "in-plane shear 13.22 ksi", "compressive strength = 1500 MPa", "tensile modulus of 160 GPa". Without a value the words still name the test ("the compressive strength of this laminate").
- A step that sets a row or the layup to what it already holds, in the row's unit or another, agrees and changes nothing: "Tab length (mm): 38.1 (1.5 in as given), as the setup has it". Each step still gives one line, and none is refused.
- The decks and the downloaded Abaqus and Ansys files are written as before, in the deck system from the stored values.

The founder chose it on 2026-12-09 (decision card, option "Convert it and show both": "The setup converts exactly and shows both, like Tab length 2.20472 in (56 mm). Mixed mm and ksi problems can be set up."); the card's figure is rounded for the example, and the setup keeps 15 significant figures.

**Evidence.**
- `cd api && uv run pytest -q tests/test_setup_tools.py tests/test_proposals.py tests/test_planner.py tests/test_draft.py tests/test_plate_proposals.py tests/test_shape_tools.py`: every length and stress row, in every unit of its quantity, in each of the four systems, is kept converted once by the engine's constants, is never relabelled, says "as given" only across the systems, and agrees when set again in its own unit or the row's; a grip travel, a force and a plate's loads the same; a made-up statement in mm, kN, inches and Msi sets a coupon in mm, N and MPa, and the same plan again agrees on every line.
- `npx tsx --test tests/studio-chat.test.ts`: 20 passed. Every row the page reads, in every length unit and every force unit, in each of the four systems: read only in the coupon's own unit, otherwise left unread and named, and on a blank coupon read only in the unit of the system it switched to. A message mixing the systems keeps the coupon's system in each of the four; "in-plane shear 13.22 ksi" is no test, and "a compression test at 100 MPa" still is.
- `npm test`: 997 tests, 996 passed, 0 failed. `npm run typecheck`: clean. `tests/assistant-questions.test.ts`: 40 passed, with four made-up questions in the coupon-setup and planner banks.
- A coupon set through the setup tools with "1 in" wide, "1.5 in" tabs, "0.0055 in" plies and "2 kip": the setup check reads "250 by 25.4 mm, 38.1 mm tabs", and the Abaqus and Ansys files from `fea/tools/studio_tool.py model` are written in mm-MPa ("units of this deck: mm-MPa", `/UNITS,MPA`), with a ply thickness of 0.1397 and a force of 8896.44323 N.
- The real-model check of the two touched banks: no evidence yet.

## Amendment 3, 2026-12-22 (a value in another unit of the coupon's own family is read by the model, not taken for another system; not yet confirmed by the founder)

**Context.** Bank questions for a plate kept in inches and ksi showed that a load stated in psi there never reached the model: `statedSystem` names in-psi, which is not the coupon's in-ksi, so the page kept the message to its own patterns, as if it were in millimetres. A load in psi beside moduli in ksi is how a problem in US units is usually stated.

**Options.**
1. Leave it, and have the engineer write 0.00004 ksi. Rejected: the hand conversion this record removes.
2. Restate the coupon in in-psi. Rejected: the engineer picked ksi, and one load's unit does not change that.
3. Let the message go to the model as amendment 2 lets a mixed one, each number with its unit, converted by the API (chosen).

**Decision.** Where a model reads, a message with a value whose units are of the coupon's own family (US or SI) goes to it (`readsIntoRows` in `lib/chat-route.ts`). A switch asked for in words, and a message whose sizes and loads are all in the other family, are handled as before. With no model nothing changes.

**Evidence.** `npx tsx --test tests/plan-route.test.ts`: psi on in-ksi and ksi on in-psi go to the model; "use psi" and a size in mm do not. `api/tests/test_plate_proposals.py`: a sine pressure in psi is kept in ksi. The real-model check of the plate bank: no evidence yet.

## Amendment 4, 2026-12-22 (a unit is read by its own name; not yet confirmed by the founder)

**Context.** A pressure in N/mm² or kN/m² was refused, though it is a MPa or a kPa by definition. A part's force in kip, kgf or MN was refused too, and a pressure in atm. "mN" and "mPa" were compared in lower case and so could be read as MN and MPa, a billion times larger.

**Options.**
1. Refuse and ask the engineer to convert. Rejected: the hand conversion this record removes.
2. Add each spelling to every planner's table. Rejected: the same unit would be listed in several places.
3. Read a force over an area by its own unit's name in the one place text is compared (chosen).

**Decision.** `proposals._plain` reads N/mm² as MPa, kN/mm² as GPa, N/m² as Pa and kN/m² as kPa, however the square is written. A part's force may be in N, kN, MN, lbf, kip or kgf, and its pressure also in ksi and atm, by exact factors (`part_planner.FORCE_UNITS`, `PRESSURE_UNITS`). "mN" and "mPa" name no unit, so a value in one is refused, never read as a million.

**Evidence.** `cd api && uv run pytest tests/test_numbers_read.py`.

## Amendment 5, 2026-12-22 (a plate's pressure shows the value as given in any other unit; not yet confirmed by the founder)

**Context.** The real-model check of amendment 3's question found the plan right but its line without the engineer's own number: "pressure of 0.0004 ksi" for a load written 0.4 psi. Amendment 2 shows the value as given only when it crosses from one system to the other.

**Decision.** A plate's pressure shows the value as given whenever its unit is not the plate's own, within a system too ("0.002 MPa ... (2 kPa as given)"), since a pressure on a plate is small beside a modulus and its converted number has several zeros. Forces, moves and the form's rows keep amendment 2's rule: 135 GPa set as 135000 MPa, or 10 kN as 10000 N, shows the setup's number alone. The value is converted as before.

**Evidence.** `cd api && uv run pytest tests/test_setup_tools.py tests/test_planner.py`.
