# ADR-0105: A model brought in as an Abaqus input file is read as it stands, solved by our kernel and asked about; nothing in it is changed, and nothing of it is kept

- Status: Proposed; the reader takes what a file written by Abaqus/CAE usually holds, and a refusal lists everything unread, since amendment 1; a file that states damage and a boundary that moves is followed to failure, since amendment 2; one layer of continuum shells is read as the shell on its mid-surface since amendment 3
- Date: 2026-11-16
- Decided by: Founder, 2026-11-16 ("do MCP last", after a plan of a live test, the MCP server and the import of an Abaqus .inp: the draft read it as import next, and said so); the scope of the first import was put on a card ("Open, solve, ask questions" recommended, over "Also edit loads by talking" and "Show me a written plan first") that was not answered when this was built, so every choice below is the draft's proposal | Drafted by: Claude Code
- Related: [ADR-0003](ADR-0003-reject-invalid-input.md); [ADR-0029](ADR-0029-finite-elements-own-membrane-kernel-validated-against-abaqus.md); [ADR-0051](ADR-0051-the-coupon-studio-a-browser-page-through-the-api-with-the-fea-package-computing-every-number.md); [ADR-0053](ADR-0053-plate-bending-by-an-mitc4-flat-shell-with-five-dofs-on-the-laminates-a-b-d-and-transverse-shear-stiffness.md); [ADR-0085](ADR-0085-a-coupons-answer-is-given-per-criterion-in-its-gauge-section-fails-or-holds-the-loading-at-first-ply-failure-and-where-with-the-clamped-edge-reported-apart.md); [ADR-0086](ADR-0086-every-edit-is-answered-by-our-kernel-as-a-labelled-preview-from-warm-workers-and-calculix-the-mesh-study-and-the-package-stay-on-the-full-run.md); [ADR-0089](ADR-0089-only-unnotched-tension-under-d3039-or-no-standard-is-offered-until-its-abaqus-comparison-is-validated.md); [ADR-0091](ADR-0091-the-workspace-speaks-to-the-customer-in-the-products-own-words-mapped-in-the-page-and-guarded-by-a-test.md); [ADR-0094](ADR-0094-models-move-to-and-from-abaqus-through-a-connector-under-the-users-own-abaqus-and-one-versioned-bundle-compared-privately.md); [ADR-0099](ADR-0099-the-assistant-answers-a-question-about-a-result-by-reading-its-place-with-fixed-patterns-and-looking-the-value-up-in-the-results-the-page-shows.md); [ADR-0104](ADR-0104-behind-the-sign-in-a-run-a-job-its-files-and-a-coupon-are-their-owners-alone-a-stranger-is-answered-as-if-there-were-none-and-the-local-api-narrows-nothing.md); `fea/src/anisotropy_fea/imported.py`, `fea/tools/studio_tool.py`, `api/src/anisotropy_api/live.py`, `api/src/anisotropy_api/main.py`, `components/workspace/import-rail.tsx`, `components/studio/imported-stage.tsx`
- Area: fea, api, website, assistant

## Context

- The FEA workspace builds every model itself, from a coupon's rows. An engineer who already has a model built elsewhere could not bring it in.
- The fea package already reads an Abaqus input deck: `abaqus_reader` takes the subset in `fea/README.md` (flat S4, S4R and S4R5 shells, composite or one-material shell sections, lamina or isotropic elasticity, `*Fail Stress`, one linear static step, `*Boundary`, `*Cload`, `*Dload` with P, kinematic couplings) and refuses anything else with its line. `kernel.solve_deck` solves what is read, and `fields.field_data` writes the fields, the answer (ADR-0085) and the working.
- Until now those were used on decks the package wrote itself, in the two unit systems it writes (mm-MPa, m-Pa).
- A deck carries no units.
- A deck is somebody's own work. Runs and jobs are their owner's alone since ADR-0104; uploads from Abaqus are stored for their owner (ADR-0094).
- The hosted site offers one workflow to customers and every test to the founders (ADR-0089 amendment 5).
- The assistant answers questions about the results on the page (ADR-0099, ADR-0100, ADR-0102, ADR-0103) and edits a coupon's rows by talking (ADR-0088, ADR-0101).

## Options considered

What is read:

1. The deck through the reader as it is: its subset, and a refusal with the line for anything outside it. Nothing new to trust.
2. A wider reader first (more element types, several steps, included files). The kernel solves none of those today, so the file would be read and then not solved.
3. Turn the deck into a coupon's rows, so it could be edited like one. A deck states no test, no regions and no mesh seeds; the rows would be guesses (ADR-0003).

What may be done with it:

4. Open it, solve it, ask about it. Nothing in it is changed.
5. Also change its loads and supports by talking. Needs the deck's sets offered as regions and a way to write the change back; a later record.

The units:

6. The engineer states one of the four systems a coupon may be stated in; nothing is inferred; a modulus outside 1 to 1000 GPa after converting is warned beside the choice.
7. Infer the system from the magnitudes. A guess, and wrong units make every result wrong.
8. Only the two systems the package writes. An inch model could not be brought in.

Where it is solved:

9. By the live solve's warm workers (ADR-0086), in the request, within their 30 s limit. No queue, no new process to run.
10. As a queued job, like a full run. Takes large models; needs the deck stored while it waits.

What is kept:

11. Nothing of the deck. It is written to a folder of its own for the answer and removed; the run record keeps its name, size, SHA-256, what was read in counts and names, and the answer's summary.
12. The deck stored for its owner, as uploads are. A model could be reopened; needs retention, deletion and consent words that do not exist for it.

Who is offered it:

13. Where every test is offered (ADR-0089): the local API with the switch on, and a founder's sign-in on the hosted site.
14. Every signed-in person. The import reads files nobody here has seen, and its answer has no second solver behind it.

Where it is on the page:

15. In the FEA workspace, over the coupon: its own panels on the left, its model in the centre, the assistant answering from it; "Back to the coupon" returns to the rows, which it never touched.
16. A page or a project kind of its own. A project is stored and reopened; with nothing of the deck kept there is nothing to reopen.

The file's name:

17. In a request header, percent-encoded. It stays out of the address and so out of the logs that keep addresses.
18. In the query string, beside the units.

## Decision

Options 1, 4, 6, 9, 11, 13, 15 and 17.

- A model is brought in as an Abaqus input file (.inp). `abaqus_reader` reads it; what is outside its subset is refused with the reader's line, and a file that is not text or is over 20 MB is refused before it is read. Nothing is repaired, guessed or filled in.
- The engineer states the unit system the file is written in, one of mm-MPa, m-Pa, in-psi and in-ksi; the results come back in it. A modulus far from any material's is warned.
- The answer has one of three states: `refused` (with why and the line), `read` (taken, but our kernel could not solve it as it stands, with why) or `solved`.
- A file that was taken comes with its reading: the counts of nodes, elements by type, sets and couplings, the layup, the materials, the step, the supports and loads, the reader's notes, and every keyword that was skipped (output and print requests, which change no result).
- A solved model has the fields, the answer and the working that a live solve has, from the same functions. It is labelled as solved as the file states it: no mesh study and no second solver.
- Nothing in the model can be changed. The assistant answers questions about its results and says once that nothing is changed by talking; the coupon's rows behind it are not touched.
- Nothing of the file is kept. The run record holds its name, size and digest, the state, the reading and the summary, and is its owner's alone (ADR-0104).
- It is offered where every test is offered, and refused with 403 elsewhere.

## As built (2026-11-16)

- `fea/src/anisotropy_fea/imported.py`: `import_model(content, name, units)` (the three states), `decoded` (the size limit, a NUL byte, UTF-8 then cp1252), `read_text` (the reader, `validate_deck`, `to_si`), `reading`, `model_preview` (the deck in the shape of `preview.preview_data`: its own sets by mesh index, each support once per set with its directions, a load on a coupling's reference point shown on the coupled surface, a pressure stated element by element as one load with its range), `plain` (a message without this repository's file names).
- `fea/src/anisotropy_fea/model.py`: `to_si(deck, units, any_system=False)`; a deck of ours is still stated in a deck system only.
- `fea/src/anisotropy_fea/abaqus_reader.py`: the `generate` lines of one deck may name 5,000,000 labels in all (`MAX_GENERATED`); past that the deck is refused at the line, before the range is built. The reader is otherwise unchanged.
- `fea/tools/studio_tool.py`: the command `import <file> --units <system> [--name <name>] --out <folder>` (import.json, preview.json, fields.json, summary.json, explanation.json, timings.json; exit 0 whatever the state), and `serve` answers a request that carries `deck`.
- `api/src/anisotropy_api/live.py`: `LiveSolver.read_model`, on the same workers and limits as a live solve. `api/src/anisotropy_api/main.py`: `POST /v1/imported-models?units=`, the body the file, the header `X-Anisotropy-Model-Name` its name; 403 where not every test is offered, 413 past 20 MB, 422 for no body, units outside the four or a solve past the time limit, 429 when every worker stays busy, 503 when none can run. A refused file is recorded as a rejection.
- The page: `lib/studio-api.ts` (`importModel`, `readImportedModel`), `components/studio/use-imported-model.ts` (the state, and `resultsOnPage`, what the stage shows and the assistant answers from), `components/workspace/import-rail.tsx`, `components/studio/imported-stage.tsx`, "Import a model" on the rail's head, and in `components/studio/coupon-chat.tsx` the announcement, the answers from the imported results and the one line for anything else.
- The page's words (ADR-0091): the panels may name Abaqus, as the card of the engineer's own Abaqus does (ADR-0094 part 7), since the file is theirs; a reader's message is shown only when it holds nothing else that is banned (`importText`, `importProblemWords`).
- Difference from the plan: none. Not built: anything of option 5.

## Why (evidence)

- The founder's words on the order, quoted above. No evidence yet that the scope is the one he wants: the card was not answered.
- `cd fea && uv run pytest -q tests/test_imported.py`: 27 passed on 2026-11-16. They cover: each of the eleven public check decks is read and solved; the answer equals `read_deck`, `solve_deck` and `field_data` on the same deck; the reading's counts and skipped keywords; the preview's supports and loads through couplings; a `*Include`, a solid element type, `nlgeom=YES`, a letter and an empty file each refused with the line the reader names; a file with a NUL byte, one over the size and an unknown unit system refused; a generated set of four billion labels refused at its line; the same digits read in in-psi give the same first-ply failure factors and the unit warning; a deck with no support is `read` with the kernel's reason and still drawn; the tool's files; the warm worker.
- Seconds on the eleven decks, one run in a cloud container on 2026-11-16: 0.00 to 0.35 s up to 256 shell elements, 1.6 s for 1024 shell elements (`plate-ss-32x32-cross-ply-im7-8552.inp`).
- `cd api && uv run pytest -q tests/test_imported_models_api.py`: 9 passed on 2026-11-16, with a stand-in for the tool: the answer passed on as written; the folder with the deck removed after a warm and a cold answer; 403 where not every test is offered, with nothing written; the name taken from the header as a file's name; 413, 422; the record holds the digest and the summary and never the deck or the arrays; a refused file recorded as a rejection.
- The whole API suite with a test database: 646 passed, 1 skipped. `npm test`: 377 passed. `npm run typecheck`: clean.
- `tests/browser/import.spec.ts`: 2 passed (the file and units sent, the reading, the results, three questions, the refusal, back to the coupon; no import where one workflow is offered).
- By hand on 2026-11-16, the local API and page in a headless browser: the gripped coupon solved and asked about; a solid-element file refused with line 15; a deck with no support read and drawn with the kernel's reason; the 1024-element pressure plate stated in in-psi solved in 1.9 s with the unit warning shown.
- UNVERIFIED: not tried on the hosted site. No deck written by Abaqus/CAE for a model of a customer's has been tried; the eleven decks are our own check decks, two of them in the form CAE writes. How large a model the 30 s limit takes is not measured beyond 1024 shell elements.

## Consequences

- An engineer with a flat shell laminate model in Abaqus can see our answer on it, and ask the assistant about it, without retyping it as a coupon.
- Most real models will be refused at first: curved shells, solids, several steps, contact, included files and parts placed by a translation are all outside the reader. The refusal names the line.
- The places in the answer are worded by the same rules as a coupon's. A model that is not a coupon can be told its failure is "at the edge of a gripped tab" when its supports look like grips.
- One laminate per model: elements that carry different ply counts are refused by the kernel.
- An imported model cannot be reopened; the file is chosen again.
- The import shares the live solve's workers: a model that takes 20 s holds one worker for 20 s.
- The reader now reads files from outside. It was written for our own decks: the size limit, the refusal of `*Include` (it never opens another file) and the count of generated labels are its guards; it has not been reviewed line by line against a hostile file, which matters before option 14.
- A founder's sign-in must be named in `ANISOTROPY_FOUNDER_EMAILS` for the import to show on the hosted site.

## Not in this record

- Changing an imported model's loads, supports or mesh, by talking or by hand (option 5).
- Storing an imported model, or a project made from one (option 12, option 16).
- CalculiX beside an imported model, a mesh study on it, or a report of it.
- A wider reader.
- Offering the import to customers (option 14).

## How we will know it was wrong

- A file is taken and its answer differs from Abaqus on the same deck by more than the tolerances of `fea/checks/cases`: then the import stops until the difference is explained.
- Something in a file changes the result and was listed as skipped, not refused.
- More than half of the first ten real decks tried are refused: then the reader is widened before anything else is built on the import.
- Engineers ask to change the load of an imported model more often than they ask about it: then option 5.
- A deck, or any line of one, is found on the machine or in a record after its answer was read.

## Amendment 1, 2026-11-17 (the reader takes what a file written by Abaqus/CAE usually holds, and a refused file is told everything in it that is not read; chosen by the founder as the next work, the contents not yet confirmed by the founder)

**Context.** The founder chose "Accept more Abaqus models" on a card on 2026-11-17 ("Import reads more of what a real Abaqus input file holds, and says plainly what it skipped, so a customer's own model opens"). The first reader took our own decks' subset, and a model built in Abaqus/CAE was refused at its first unfamiliar line: an instance that is moved, a `*Density`, a pressure written as `*Dsload` on a surface. A refusal named one line, so an engineer learned a model's limits one upload at a time. Which way Abaqus applies a surface load, and in which order it places an instance, was not known here; it was checked in Abaqus on 2026-11-17.

**Options.** For a refused file: (1) the first unread line, as before: rejected, for the reason above; (2) a survey of the whole file before the reader runs, listing each kind of unread thing once with its lines: chosen; (3) reading on past what is unread and reporting at the end: rejected, since the reader's state after a skipped keyword is not to be trusted. For a load on an edge: (1) a new load kind in both kernels; (2) nodal forces made by the reader, half an element edge's force at each of its two nodes, which is the consistent load of a four-node element, with the deck's own statement kept beside them for the record: chosen, since every solver, audit and converter then reads it with no change. For a turned instance whose section names no orientation: (1) refuse it; (2) do what Abaqus does, which is to keep the fibre reference along the assembly's x: chosen, as the file is read as it stands (the record's rule). For `*Fail Strain`: skipped with a note, or refused: refused, since the maximum strain criterion would otherwise be judged against limits the file does not state.

**Decision.** The reader takes, each as Abaqus applies it: an instance moved in the plane and turned about an axis along z, the move first and then the turn about the axis in the assembly's frame, the part's nodes read where the assembly has them (a part two instances share is copied per instance); a section's stated orientation turning with its instance, and a section with none keeping the assembly's x; `*Elastic, type=ENGINEERING CONSTANTS`, of which a shell uses six values and the other three are listed as not used; `*Density`, `*Expansion`, `*Conductivity` and `*Specific Heat`, left out with the reason, since a linear static step without a temperature change uses none (a `*Temperature` is refused); `*Dsload` with P on a face (SPOS pushes toward -z, SNEG toward +z) and with EDNOR, EDSHR or EDTRA on an edge (into the element, along the edge in the element's node order, along the normal); an element surface of several lines; and a set a part defines, named `Instance.Set`. Before the reader runs, `imported.unread` surveys the file: every keyword with no reading, every element type the kernels do not solve, a second step and large displacements, each kind once, in an engineer's words, with the keyword as written and its lines. The answer's `problem.unread` carries the list and the page shows it as one. What a keyword's own data holds is still refused by the reader, one at a time. The `*Dload` sign is ADR-0053 amendment 1.

**Evidence.** The directions were checked in Abaqus on 2026-11-17: EDNOR acts into the element, EDSHR along the edge in the element's node order and EDTRA along the normal; an instance is moved first and then turned about the axis in the assembly's frame; a part's stated orientation turns with its instance, and a section with none keeps the assembly's x. The kernel's numbers on a clamped 40 mm isotropic plate under EDNOR 1.0: -5.605e-4 mm on 4 by 4 elements and -5.623e-4 on 64 by 64, and with the sideways contraction free the exact -5.7143e-4. Three models laid out as Abaqus/CAE writes them (a 100 by 50 mm [0/45/-45/90]s plate, moved; moved with an edge load; moved and turned) are read and solved. Tests: `cd fea && uv run pytest -q tests/test_surface_loads.py tests/test_imported.py tests/test_reader_rejections.py`; the public fixture `fea/checks/decks/plate-10x5-cae-layout-im7-8552.inp` is laid out as those files are and written by hand. Not tried: a model from anyone else's Abaqus/CAE, a mesh that is not structured, more than one laminate, the hosted site. A file is still refused for contact, ties, solids, second-order or triangular shells, several steps, large displacements, amplitudes and a turn out of the plane; a model with both a pressure and an edge load is answered at "every applied load" while its summary line names the pressure alone.

## Amendment 2, 2026-12-25 (a file that states Hashin damage, fracture energies and a boundary that moves is read and followed to failure; not yet confirmed by the founder)

- Status: Proposed. It changes what a customer's file is answered with: it merges on the founder's word.
- Decided by: Founder, 2026-12-24 ("Go: words first, then file import", on the brief, whose step 7 is the import of a file with damage, a ramped move and an explicit step read as a slow pull) | Drafted by: Claude Code

**Context.** A model of a coupon pulled to failure is commonly written with `*Damage Initiation, criterion=HASHIN`, `*Damage Evolution, type=ENERGY`, a boundary moved along an `*Amplitude` or at a velocity, and a `*Dynamic, Explicit` step chosen because the softening converges there. The reader refused every one of these, so such a file did not open. A part's plies can be followed to failure by their fracture energies as a support moves (ADR-0205 amendments 1 to 4), on the same shell.

**Options.** For the damage keywords: (1) refuse, as before; (2) read the strengths and solve the first step only, linear: rejected, since the file asks what the model carries, and a linear reaction at the whole move is no answer to it; (3) read them and follow the model to failure: chosen. For the explicit step: (1) refuse; (2) our own explicit dynamics: rejected, no such solver here, and the step's mass and rate are a way to converge, not what is asked; (3) read it as the slow pull it states, solved without mass, and say so: chosen. For the mesh: (1) remesh the file's shape and study the meshes, as a part's pull is (ADR-0205 amendment 4): rejected for now, since an imported model is solved as it stands and nothing here remeshes a file; (2) the file's own mesh, with the largest force said not to be settled: chosen. For Hashin's shear part in fibre tension (`alpha`): only 0 is read; any other value is refused, since the kernel has no such term. For where the answer goes: beside the first solve's fields, which stay (the same model at the whole move with no ply failed), with the pull leading and the fields said to be the first solve's.

**Decision.**
- The reader takes `*Damage Initiation, criterion=HASHIN` (alpha 0; six strengths, the fifth the in-plane shear and the sixth the transverse shear), `*Damage Evolution, type=ENERGY` with linear softening (four energies, by Hashin's modes), `*Amplitude` (tabular or smooth step, relative), a `*Boundary` with `type=DISPLACEMENT` or `VELOCITY`, `amplitude=` and `op=`, `*Dynamic, Explicit` and a `*Static` step's time, and a shell section's `controls=`. A boundary's value is the whole move its step ends at. An amplitude that falls or does not start at nothing, a velocity turned back, a rotation moved at a velocity, loads in an explicit step and an explicit displacement with no amplitude are refused with the line. `*Section Controls`, `*Damage Stabilization`, `*Bulk Viscosity` and mass scaling are left out with the reason; a largest degradation under 0.99 is refused.
- A model whose plies soften and whose boundaries move is solved once as it stands, then followed to failure (`imported_pull.follow`): the file's mesh as a facet shell, each ply with the file's strengths and energies, the moves raised together, the force each moved boundary puts on the model along its move. A coupling's reference node moves its coupled nodes as a rigid body. A file with loads, with no boundary that moves, with a boundary turned through an angle or with a softening ply that states no energies is told so, and keeps its first solve.
- The answer's `pull` holds what a part's pull holds (ADR-0205 amendment 3): the curve, the stiffness it starts at, the first ply failure, the largest force and its move, the stages, each ply's failures and the solve's own account. The largest force is said not to be settled: it is read on the file's own mesh alone.
- The page leads with the largest force, draws the force against the move in the band and opens the details with the stages and plies (the part page's own parts, ADR-0172 amendment 22). The chat answers the largest force, the first failure, the order and the stiffness from the pull; a value it reads from the fields says they are the first solve's.
- A model moved in its plane across what the summary takes for grips is read at the boundary that moves: the summary reported the reaction along the other axis and an applied force of nothing.

**Evidence.** `cd fea && uv run pytest tests/test_imported_pull.py`: a one-direction strip breaks at its tensile strength times its section in seven ways of stating the same move (a displacement in a static step, along three ramps and along a smooth step, a velocity, and a velocity along a ramp), in a file written in inches and psi, and through a coupling as through the nodes themselves; Hashin's whole matrix compression form and the by-mode energy against their closed forms; the refusals; the first solve's reaction against the pull's start stiffness times the move, 0.014 % apart on two kernels. The fixture is a hand-written file of made-up values, `fea/tests/fixtures/imported-pull/strip-hashin-explicit.inp`. Twelve bank questions (`tests/assistant-questions/imported-and-past.json`) and a browser test (`tests/browser/import.spec.ts`). No comparison with another solver's run of such a file is recorded here: no evidence yet.

**How we will know it was wrong.** A file whose pull is not slow (its kinetic energy a real share of its work) answered as if it were; a file followed to failure whose largest force moves by more than its stated accuracy on a finer mesh without the answer having said it is not settled.

## Amendment 3, 2026-12-25 (one layer of continuum shells is read as the shell on its mid-surface; not yet confirmed by the founder)

- Status: Proposed. It changes what a customer's file is answered with: it merges on the founder's word.
- Decided by: Founder, 2026-12-24 ("Go: words first, then file import", on the brief, whose step 7 names the one-layer continuum shell: read as its mid-surface if that is general, else refused in plain words) | Drafted by: Claude Code

**Context.** A laminate is often meshed in a pre-processor as one layer of eight-node continuum shells (`SC8R`): a brick in shape, a shell in behaviour, its thickness taken from its nodes and its plies stacked from its bottom face to its top. The reader refused it as a type it does not read (amendment 2 left it open). Abaqus's documentation of the element states what it is: the bottom face's nodes are listed first; the stacking direction is the element's third unless `stack direction=` says otherwise; the section's layer thicknesses are relative and scaled to the distance between the faces; faces S1 and S2 are the bottom and the top and S3 to S6 the sides.

**Options.**
1. *Refuse it, with words on how to write shells.* Rejected: the element is a shell by its own definition, and a flat plate of it has one answer as a shell.
2. *Solve it as solid bricks.* Rejected: one brick through a laminate is not what the element is (it carries the whole layup as a shell does), and a solid solve would answer another model.
3. *Read it as the shell on its mid-surface where the part is one layer, flat, of one thickness and stacked along +z; refuse everything else in words (chosen).* The two faces' nodes are one node; what the file states on them is taken as a shell takes it or refused where a shell on a mid-surface cannot say it.

**Decision.** Option 3 (`continuum_shell.mid_surface`, `abaqus_reader._PartBuilder.collapse`, `_Parser._mid_surfaces`).
- The mid-surface is put in the plane z = 0 wherever the file has the plate, a part moved along z by its instance included, and the assembly's reference points move with it.
- The thickness is the distance between the faces. The section's layers take their shares of it; where the stated thicknesses do not add up to it the reading says so.
- `stack direction=` 1, 2, 3 or `ORIENTATION` is read; `thickness modulus=` and `poisson=` are left out with the reason (a shell's normal does not stretch here).
- A boundary along x or y must hold both faces alike, and then also holds the normal's turn that would move one face past the other. Across the thickness one face is enough. Rotations stated on these nodes are left out with the reason.
- A force is the sum over the two faces and must be the same on each along x or y. A coupling must take both faces. A pressure on a side face is that pressure times the thickness on the mid-surface's edge.
- Refused in words: more than one element through the thickness, a plate not flat or not of one thickness, plies stacked along another direction than z, one face held or loaded alone, a moment on these nodes, a reference point off the mid-surface whose rotations about x and y are free, mid-surfaces at different heights, and triangular continuum shells (`SC6R`).
- The reading names the type as the file writes it (`SC8R`) and says what was done with it.

**Evidence.** `cd fea && uv run pytest tests/test_imported_continuum.py` (28 tests, every value invented): the same strip written as four-node shells and as continuum shells is read, solved and followed to failure to the same stiffness, first failure, largest force and move within 1 in 10,000, at four heights, placed along z by its instance, with its plies stated as relative thicknesses and stacked along each of the element's three directions; a force on both faces, a pressure on a side face and a coupling of both faces answer as the shell's do; each refusal is asserted by its words.

**How we will know it was wrong.** A file of continuum shells whose answer in the solver that wrote it differs from ours by more than the same model written as shells does; a file read that holds something of the thickness direction which changes its in-plane answer (a clamp on one face that the reader took for both); a common pre-processor layout that is refused though it is one layer and flat.
