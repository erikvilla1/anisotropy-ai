# ADR-0214: The design library keeps our designs as reviewed files written into tables, a customer's design under its owner alone, and finds the closest by kind, sizes and meaning

- Status: Accepted; a customer's design is written and read only once its job is closed as verified, by amendment 2 and [ADR-0222](ADR-0222-a-job-is-remembered-only-once-an-engineer-closes-it-as-verified-and-its-case-record-says-who-closed-it-on-which-solve-and-by-which-versions.md) (proposed); a design's size may be a share in percent, and the rib's airfoil is three of them, since amendment 6
- Date: 2026-12-10
- Decided by: the founder ("everything should be on and i approve the plan", 2026-12-10, on the design-library build plan) | Drafted by: Claude (agent developer)
- Related: migration `0031_design_library`; `api/src/anisotropy_api/design_library.py`; `library/designs/`; `api/tests/test_design_library.py`; ADR-0206 (the agent-built model, the drawn part), ADR-0211 (one search), ADR-0178 (meaning), ADR-0104 (owner-only records), ADR-0213 (the part description v2), ADR-0215 (the library in the part flow)
- Area: api, data, assistant

## Context

An engineer either brings a STEP file or describes a part in words. Our part reader reads any STEP exactly (part map, roles, kind), and the
CAD agent draws a flat panel with round holes from words (ADR-0206). Neither knows what a part *is*: which of its sizes an engineer names
(a rib's chord, a channel's flange), or how a part of that kind is usually drawn. The founder asked for a library of designs (2026-12-10):
each kind of part with its named sizes, value and unit, so the agents can find what an uploaded part is and start a described part from
the closest design. A shared part description (`anisotropy.drawn-part.v2`, ADR-0213) now draws sheets, cutouts, flanges, profiles and
tubes from named sizes; a design's recipe is one of those.

## Options considered

1. Designs only as files in the repository: reviewed like code, but a customer's design cannot be kept, and the rows cannot be read in the
   database beside cases and results.
2. Designs only in the database (Neon): one store, but our designs are then changed without review and the repository no longer says what
   the product starts from.
3. Ours as reviewed files, written into the tables at every start; a customer's in the tables alone, under its owner and project (chosen).
4. A vector column (pgvector) now: not needed for tens or hundreds of rows; the founder chose pgvector once case records exist (2026-12-10).

## Decision

- Tables (migration 0031): `designs` (id, name, what it is `called` (the names an engineer gives such a part), kind, words, source, licence, owner as `actor` and `user_email` like a project's, the
  `project_id` a customer's design came from, `consent_shared` with `consent_at`, recipe, usual setup `model`, `reads_as`, `step`, times),
  `design_sizes` (one row per named size: name, role, value, unit `mm` | `count` | `degrees`, `came_from` file | said | agent | rule, in
  order), `design_results` (job, analysis, summary as printed, solver, settled, time).
- Ours: `library/designs/<id>.json` (`anisotropy.design.v1`), read strictly: the kind is one our part reader names (held equal to
  `part_roles` by a test); every named size is used by the recipe and every size the recipe uses is named; a size's unit is its name's
  ending; `reads_as` says the kind, each wall's two sizes and the count of holes its drawing reads as. Every source has a licence. Written
  into the tables when the API starts (a file the table no longer matches is rewritten; one removed from the repository is removed).
- A customer's design: in the tables alone, `source = customer-job`, owner and project required (constraints), deleted with its project,
  read by its owner alone. `consent_shared` is false unless a yes is recorded with its time; this build shows a customer's design to no
  one else whatever the column says.
- Routes: `GET /v1/designs` (ours, then the requester's own; no recipe), `GET /v1/designs/{id}` (whole; 404 alike for unknown and another's).
  Always on (the founder: "everything should be on").
- Find (`design_find.py`, `POST /v1/designs/find`, tool `design.find_designs`): the closest designs to an engineer's words, a part map
  our reader made, or both, best first, each with why, how close (0 to 1), what it is and its named sizes; none when none is close (the
  part is then built from moves alone). The words: a design lists what an engineer calls such a part (`called`); a name found as whole
  words leads, the one named earliest first (0.5, a later one 0.3), plus half its closeness in meaning (ADR-0178); a design the words do
  not name is found by meaning alone only at a cosine of 0.6 or more. A map: only designs of the kind our reader names and of the same
  count of walls (another's recipe could not draw it): 0.3, plus 0.2 for the same count of holes, plus 0.5 times how close the walls'
  sizes are (one less the mean share each differs, largest wall to largest). Both: the mean. Code alone: no model is called. The CAD
  stage calls it in its own process (ADR-0215); the tool is shown by the MCP server alone, owned by the CAD agent, so no planner's words
  change. A run record keeps the words and a map's kind and wall count, never its sizes.

## Why (evidence)

- All eight seed designs (rib, C-channel, angle bracket, hat, Z, tube, box, lightened plate) were drawn in a scratch Gmsh script and read
  by `part_map` on 2026-12-10: each read as the kind, walls and holes its `reads_as` states. The C-channel's sizes are those of the
  product's example file `public/examples/c-channel.step`, read by the same reader. A test drawing each through the recipe drawer
  (ADR-0213) follows once that drawer is on main.
- `api/tests/test_design_library.py`: strict reading (19 refusals), routes without records, the tables (write, rewrite, removal, owner-only,
  delete with project, consent constraints, a downgrade refused over a customer's design).

## Consequences

- The library is reviewed in pull requests and readable as rows in Neon. A new design is a file and a test.
- A customer's design never leaves its owner in this build; sharing between customers needs a recorded consent and a lawyer's reading.
- `public/` is not in the API image, so a design's STEP file is named (`has_step`) but not served; ours have no use for it at runtime.

## How we will know it was wrong

- A seed that does not draw and read back as its `reads_as` says (the drawn read-back test fails).
- Past a few thousand rows, or once case records exist, finding by meaning in memory is too slow or too coarse: move it to pgvector.

## As built

- 2026-12-10, part 1 (B1, B2 files, PR #611): the tables, the reader, our eight designs, the two routes, writing ours at start.
- 2026-12-10, part 2 (B3): the find, its route and the MCP tool, with the bank `tests/assistant-questions/design-library.json` (11
  questions) and the stand-in's answers written from the real find (`tests/fixtures/design-library/find.json`). Calibrated on the data
  thread's exam draft and made-up sentences: every sentence that names a library part finds it first; "a drone motor arm", "an I-beam" and
  "a cylindrical pressure vessel" find none. A design is called only by names that say what it is: the lightened plate
  answers to "lightened plate" or "plate with lightening holes", never to a bare "plate" or "panel" (the model-tree thread found a
  bare name put it before nearly every plain panel), and the Z stiffener not to a bare "stiffener"; a triangular gusset now finds none.
- 2026-12-10, part 3 (amendment 1, B4): the private shelf, `design_library.kept_design` and `keep`, `records.keep_customer_design`, called
  from `PUT /v1/projects/{id}` for a model; `api/tests/test_design_keep.py` (5 tests).

## Amendment 1, 2026-12-10 (a customer's finished model kept on their own shelf; within the founder's approval of the plan)

**Context.** The build brief's B4: a finished model is saved to the customer's own shelf, owner them, consent false, so a part they
describe or bring later is found beside ours. A model project (ADR-0206 amendment 6) already holds the part's map, its setup, where each
value came from, the description it was drawn from (`drawn`) and its last done solve (`solve`).

**Options.**
1. A keep button or tool the engineer or an agent calls: rejected for now. Nothing on the page or in the tool list would call it until the
   stage card changes, and a model would be kept or not by whoever remembered.
2. **Kept when the model is saved with a done solve (chosen).** "Finished" is the model's own record: a `solve` that is not null. Each save
   of a model project writes its design again, so the shelf holds the model as it last stood; the project saves whatever comes of it.

**Decision.**
- One design per model project, its id the project's id, source `customer-job`, owner the project's (actor and email), `project_id` the
  project, so it is deleted with it (`ON DELETE CASCADE`). `consent_shared` is false when made and never changed here.
- Kept only when the model has a done solve and its part map's kind is one our reader names; else nothing is written.
- Its sizes and recipe are the model's `drawn` description when it is an `anisotropy.drawn-part.v2` this library can hold (every size
  used, every size named); otherwise the design keeps its map's reading alone (`reads_as`), with no sizes and no recipe.
- A size's role is the one the design of ours it was started from gives it (the model's `design` key {id, sizes}, ADR-0215, when
  present), else its name in words; where it came from is what the model's `sources` say under the size's own name, else `agent`: a size
  is never claimed as said by the engineer unless the model says so. What it is called is that design's names, else none (found by its words and map).
- `model` holds the setup, where each value came from, the job it was solved by and the design it was started from; never the part map.
  `step` names the kept file's place when the model keeps one (`has_step`); the file itself stays where the project keeps it.
- A design id held by one of ours, by another project's design or by another owner is never written over.
- No result row is written: the solve's summary is not in the model, and a result is not invented.

**Consequences.** A customer's past parts are found for them alone (`yours: true`) by `find_designs` and listed by `GET /v1/designs`. A
customer may not yet remove one design and keep the project; deleting the project removes it.

## Amendment 2, 2026-12-11 (a customer's design is kept when its job is closed, not when its model is saved; proposed, within the founder's approval of the Memory and reflection plan of 2026-12-10)

**Context.** Amendment 1 kept every model saved with a done solve on its owner's shelf, where `find_designs` found it again. No engineer
had looked at the answer, so a wrong or unchecked result was remembered. The founder's plan names this the first risk to close.

**Options.**
1. Keep amendment 1 and mark each kept design unchecked: rejected, an agent would still find it.
2. **Keep a design only when an engineer closes the model's job as verified (chosen)**, the gate of [ADR-0222](ADR-0222-a-job-is-remembered-only-once-an-engineer-closes-it-as-verified-and-its-case-record-says-who-closed-it-on-which-solve-and-by-which-versions.md).

**Decision.**
- Saving a model project keeps nothing. Amendment 1's rule "kept when the model is saved with a done solve" no longer holds.
- A closing writes the design, in its own transaction, as amendment 1 describes it (one per model project, its id the project's,
  consent false, deleted with the project). A later save does not rewrite it; closing again does. A withdrawal removes it.
- A customer's design is read only through a join to a closed case (`records._owners_designs`): by `designs`, `design`,
  `find_designs` and `GET /v1/designs` alike. Ours are untouched.
- Migration 0033 deletes the customer designs amendment 1 kept: none was closed by an engineer. Nothing of a customer's is lost: each
  was written from its model project, which is kept, and is written again from it at closing. The 0031 downgrade guard stays.

**Evidence.** `api/tests/test_case_records.py`, `api/tests/test_design_keep.py` (see ADR-0222).

## Amendment 3, 2026-12-11 (a design taken from a published example carries its setup and the example's result beside ours; within the founder's approval of the plan)

**Context.** The build brief's D4: shell examples of the CalculiX examples collection (Martin Kraska, MIT, commit 316273e) as library
entries, "setup in our form, their stated result beside ours". The source `calculix-examples` was already allowed (migration 0031), but
no design of it was held, and `model` was read as any object or none. Of the examples worked, one is a part's shape that our moves draw:
Linear/L-Plate, a steel plate 400 x 200 mm with a 200 x 100 mm corner cut out, buckled by a push along its bottom edge. The others are
solver checks, not part shapes (a strip under its own weight; an I-beam's section and a pipe elbow, which the moves cannot draw): they go
on their own shelf in a later pull request.

**Options.**
1. Keep the example's result out of the library: rejected. The brief asks for it, and the result is the proof that the design's setup
   is right as stated.
2. Show the result with the design (to the page, the find, a planner): rejected. A planner shown a result for the shape could repeat it
   as an answer for another part; and nothing of a verification goes to a customer (the founder, 2026-11-08).
3. **The design file holds the setup, where it is cited from and both results; only the setup and the citation are ever answered
   (chosen).**

**Decision.**
- A design of source `calculix-examples` has a `model` of exactly `setup` (an `anisotropy.part-setup.v1` stated on the design's own
  drawing at its own sizes), `cites` (the example's files and what they state, at most 600 characters), `theirs` (the solver the example
  names and its values) and `ours` (our values and how they were solved); each value a number named in lower case words, every one of
  ours among theirs. `read_design` refuses any other shape with a sentence. Its licence names the author, the example and the commit.
- `GET /v1/designs/{id}` answers such a model's `setup` and `cites` alone. `find_designs`, `shown_designs` and `part_shown` carry no
  model, as before. The row keeps the file's model whole.
- An example's setup is its proof, stated on the example's own drawing: it is never carried into a customer's model. A part started
  from such a design takes its shape and named sizes alone (`use_design` reads the id and sizes), so the example's steel, supports and
  load never become a customer's; carrying any design's setup into a model would need its own decision and the founder's yes.
- A design's `called` says what the part is ("l-shaped plate", never a bare "plate"), as for ours.
- `fea/tests/test_library_designs.py` draws every design's recipe and reads it back as its `reads_as` says; for an example's design it
  checks the setup on its own drawing with the part solve's check and solves it with the part job at the rule's element size: within
  0.5 % of our stated value and 1 % of the example's.
- First entry: `l-shaped-plate`, lowest buckling factor 1.807 in the example's refined mesh (S8 shells; 1.855 on its own deck's coarser
  mesh), ours 1.808 at 3.24 mm and 1.811 at the rule's 5.4 mm. Its free modes, not stored, agree within 0.1 %.

**Evidence.** The L-plate solved by the part job against the example's deck refined twice; the strip under its own weight, the I-beam
and the elbow (for the later shelf) within 0.3 % of the same solver on the same mesh. Drawing every design for this test found that a
flat design without a hole could not be fitted to a part (`part_fit` reshaped an empty table of holes); fixed, with a made-up test.

## Amendment 4, 2026-12-11 (a design is found for a part only when its walls' outlines are the same shape; within the founder's approval of the plan)

**Context.** The L-shaped plate (amendment 3) was offered third, at 0.262, for a plain rectangular skin panel read from a STEP file. The flat wing rib was offered second. `reads_as` held each wall's two sizes alone, so an L, an airfoil rib and a rectangle of like sizes looked the same to the find. A rectangle is not an L at other sizes: no named size of the L plate's recipe makes it one.

**Options.** (a) Count each wall's outline edges. Refused: an airfoil outline is cut into as many edges as its CAD program chose (our rib reads as 3, a customer's may read as 2 or 5). (b) **How much of its bounding rectangle each flat wall's outline fills, with its round holes filled in (chosen).** It does not change when the part is scaled, it is the same whatever CAD drew it, and our reader already gives each wall's area and each round hole's diameter.

**Decision.**
- `design_library.wall_fill(wall)` gives a flat wall's outline fill, rounded to 0.01: 1 for a rectangle, 0.75 for the L plate, 0.70 for the flat wing rib. It gives None for a curved wall, a wall with no area read, or a hole with no diameter.
- `reads_as` may hold `fills`, one fill (or null) for each wall, in the walls' order. Every one of our designs now states it, and `fea/tests/test_library_designs.py` reads each back from the drawing. A customer's kept design gets its fills from its map.
- `find_designs` by a map leaves out a design when any of its walls, paired largest first, fills its rectangle more than `FILL_WITHIN` (0.15) differently from the part's: "walls of another count or outlines of another shape are another part". The tolerance allows a rib of another airfoil or other cut-outs (about 0.6 to 0.75). Where either fill is unknown, the walls are compared by their sizes alone, as before.

**Evidence.**
- `api/tests/test_design_find.py`: a rectangle is never offered the L plate or the rib. An L of other sizes finds the L plate first. A map with no area is compared as before.
- The rectangular skin panel from a STEP file now finds the lightened plate alone (`tests/fixtures/design-library/find.json`).
- The words-based bank answers are unchanged.

**Consequences.** A rib's outline is not told apart from an L's by its fill (0.70 against 0.75); the rib's five holes against the L's none rank it lower. A wall's sizes stay the first thing compared; the fill only leaves a design out.

## Amendment 5, 2026-12-11 (an I beam and a T-section stiffener join the library; within the founder's approval of the plan, ADR-0226)

**Context.** The library held no section where three walls meet at one line: no I beam and no T. The drawing moves could not draw one
until a profile's section could branch (ADR-0226 amendment 15), and the part reader named no I beam until ADR-0167 amendment 10.
The find answered "an I-beam" with nothing (As built, part 2), and an I beam or a T stiffener could come only from a customer's file.
FINDINGS row "Drawing moves: no T or I section" kept the design row open.

**Options.** (a) **Two designs drawn with whole flanges: the web stands on each flange (a tee), three walls for the I beam and two for
the T (chosen).** It is the section an engineer draws, and the I beam a meshing model draws with split flanges is rebuilt as sizes
(ADR-0226 amendment 17). (b) Draw the I beam with each flange in two pieces, as the library's FE example is: it fits only files drawn
for meshing, and the find compares walls one by one, so a file of whole flanges would not be offered it.

**Decision.**
- `library/designs/i-beam.json`: the I beam, kind "I beam", sizes `length_mm` 800, `web_mm` 100 (the web's depth between the flanges'
  mid-surfaces) and `flange_mm` 60 (each flange's width, the web at its middle); called an I-beam, I-section, H beam, wide-flange
  or universal beam. No bare "beam": a box beam, a channel and a tube are beams too.
- `library/designs/t-stiffener.json`: the T-section stiffener, kind "stiffened panel" (the reader names a T so), sizes `length_mm`
  500, `web_mm` 30 and `flange_mm` 40; called a T-stiffener, T-section, tee section, tee stiffener or T-stringer. No bare
  "stiffener" or "stringer", as for the Z.
- Both are profiles with one branch or two, drawn by their recipe and read back as their `reads_as` says.

**Evidence.**
- `fea/tests/test_library_designs.py`: both draw and read back as their files say (an I beam of three walls 800 x 60, 800 x 60 and
  800 x 100; a stiffened panel of two walls).
- `fea/tests/test_part_rebuild.py`: each, drawn as a customer would send it, rebuilds and proves.
- `api/tests/test_design_find.py`: "an I-beam 2 m long" now finds the I beam, where it found none; "a cylindrical pressure vessel"
  still finds none.
- The stand-in's answers (`tests/fixtures/design-library/find.json`) are rewritten from the find. "any design for a z stiffener?"
  now lists the T stiffener second, at 0.339, by meaning; the other answers are unchanged.
- Two questions join `tests/assistant-questions/design-library.json` (15): "is there a starting design for an I-beam 2 m long?" and
  "T-section stringer, 600 long". Their real-model check is owed.

## Amendment 6, 2026-12-13 (the rib's airfoil is three sizes in percent of its chord, and two rib versions for spar interfaces join the library; within the founder's approval of the plan)

**Context.** The library's flat wing rib drew one airfoil, NACA 0012, written into its recipe as a word. On the live site the
founder asked for "a composite UAV wing rib with a 450 mm chord, three holes and interfaces for two spars" (2026-12-13, 12:33 PM
PT) and asked whether the part drawn did not look like that rib because the library is thin for such input. A rib's airfoil is the
first thing an engineer names, and a sentence could not change it: a design's sizes were lengths, counts and angles only. A part
rebuilt from its own file already states its airfoil as three shares of its chord (ADR-0226 amendment 14).

**Decision.**
- A design's size may be a share in percent (`_percent`, unit "percent", 0 to 100), as the drawing's own sizes are (ADR-0226
  amendment 14). `design_library` reads it. The table's check on `design_sizes.unit` takes it (migration 0037, `records.SIZE_UNITS`),
  and so does the answer's schema (`LibraryDesignSize.unit`).
- `library/designs/flat-wing-rib.json` names its airfoil `camber_percent` 0, `camber_position_percent` 0 and `thickness_percent` 12,
  which is still NACA 0012, so the rib the library draws is unchanged. Its spar and lightening holes are placed from its camber line
  (ADR-0213 amendment 5): on a cambered airfoil they stay in the middle of the web. The roles of their places say "on the camber
  line", and the words that find it are unchanged.
- A sentence gives the three sizes by writing them or by naming the airfoil's digits (ADR-0215 amendment 4).
- The flat rib's words now name its front and rear spar, and it is also called a "flat rib".
- Two rib versions join the library for the usual spar interfaces. Each has the same airfoil sizes, and each is called a rib and a
  wing rib besides its own names:
  - `library/designs/wing-rib-spar-caps.json`, the wing rib notched for spar caps. It has a rectangular notch on the upper and the
    lower surface at each spar, placed from that surface, each `cap_width_mm` 12 wide and `cap_depth_mm` 3 deep. Its lightening
    holes are on the camber line. This is a built-up wing's rib, running whole between shear webs.
  - `library/designs/wing-rib-box-spar.json`, the wing rib for a box spar. It has a rectangular cutout with rounded corners on the
    camber line where the box spar passes (`box_width_mm` 60, `box_height_mm` 36, `box_corner_radius_mm` 3), a round rear spar
    hole, and lightening holes aft.
- Every rib is named by "rib" and "wing rib", so the find (amendment 1) ranks them by meaning: a sentence that says only "a wing
  rib" finds the flat rib first, and a sentence that names a box spar or spar caps finds that version first. Their words name what
  sets each apart and little else, so a generic sentence stays closest to the flat rib.

**Evidence.**
- `fea/tests/test_library_designs.py`: the rib and both versions draw and read back as their files say. Each version was also
  drawn at NACA 2412 and NACA 4415, with its holes, notches and box in the web.
- `fea/tests/test_part_fit.py`: each flat design is matched from a file at its own sizes and a third larger. The versions are
  included, the notched one by its holes.
- `api/tests/test_design_library.py`: the rib's rows hold the three shares in percent. A share of 120 % is refused, and so is a
  `_percent` size stated in mm.
- `api/tests/test_design_find.py`:
  - "make me a wing rib" finds the flat rib first and the two versions after it.
  - "is there a rib design for a wing built on a box spar?" finds the box spar version first.
  - "a wing rib with notches top and bottom for the spar cap strips" finds the notched version first.
  - "a box spar 800 long" finds no rib.
  - The stand-in's answers are written again from the find. Besides the two new questions, four answers changed:
    - The three rib sentences list the two versions after the flat rib, where a box spar and a tube spar stood.
    - A 200 x 80 mm plate read from a file lists the box spar rib after the lightened plate, at 0.29, by its kind and one wall. The
      rib's rectangular cutout has no diameter, so our reader gives its outline no fill to tell it from a rectangle (`wall_fill`).
      Filling a hole drawn by lines and arcs is the gap left.
- Two questions join `tests/assistant-questions/design-library.json` (17), one for each version. Their real-model check is owed.
- Two gaps a file of the new versions meets, each pinned by a test that says why rather than guess:
  - `fea/tests/test_part_fit.py`: a size that only a cutout that is not round or a notch measures (the box opening's width, height
    and corner radius; a cap notch's place, width and depth) is not fitted. At the design's own sizes both versions are matched; at
    a third larger, neither is called changeable, and each says why. Measuring such a cutout in the fit is the next step
    (ADR-0215).
  - `fea/tests/test_part_rebuild.py`: an airfoil outline cut by notches is not rebuilt from a file yet (the notch's straight sides
    break the curve fit), so the notched version says why. The box spar version is rebuilt and proved.

## Amendment 7, 2026-12-18 (a question asked before a setup is shown the library's designs close to its words; within the founder's approval of the plan)

**Context.** The answer checker ran the `design-library` bank on main (2026-12-18): 2 hold, 12 fail, one cause. Every question the start page sends to a general answer was answered "The theory pages do not cover that yet". That covers "do we have a C-channel in the design library?", "find me a design like a hat stringer", "is there a starting design for an I-beam 2 m long?" and the rib, box beam, L-plate and Z stiffener questions. `/v1/workspace/questions` (ADR-0124) showed the model only the theory sections the words find. The model never saw `find_designs`, so it could not know that the library holds a C-channel.

**Options.**
- Send every question that names a design to the part page. Rejected: "do we have ..." asks what the library holds, not to draw a part, and the start page already routes a statement of a part (amendment 5 of ADR-0215).
- A fixed answer listing the designs found, with no model. Rejected: it cannot tell a question of theory that happens to name a beam from a question about the library.
- Show the model the designs found beside the sections, under a rule. Chosen.

**Decision.**
- The endpoint asks `part_start.library_for` for the question's words and shows the designs found as `part_start.shown_designs` gives them, under `library_designs` with its rule (`general_answers.LIBRARY_DESIGNS_RULE`). Each design is shown by its id, its name, what it is and its named sizes. When none is close, an empty list is shown, so "a design for a drone motor arm" is answered that the library has none. When the library cannot be read, nothing of it is shown and the answer comes from the theory pages as before.
- The rule: a question about the library's designs is answered from them, the closest named first; its named sizes may be given as listed; a size the question gives is the engineer's. When none fits, the answer says so, and no design is invented. A question of theory is answered from the sections, as before.
- The schema gains `designs`, an enum of the ids shown. The guard keeps a design named only if it was shown, and `covered` needs a section or a design. The number guard reads the shown designs' sizes as numbers the answer may hold, beside the question's; any other number is still set aside.
- The system prompt gains one sentence pointing at the rule. The response is unchanged: the page shows the prose as before.

**Evidence.** `api/tests/test_general_answers.py`: the C-channel question finds the C-channel (400, 60, 30 mm). The model is shown it under the rule, and an empty list when none is close. An answer giving its sizes stands and is covered by the design. A size it does not have (75 mm) is set aside, and so is the same answer when no design was shown. A design not shown is dropped. With the library unread, the theory pages alone are shown. The real-model check is owed: the 12 general-route questions of `design-library.json`, re-asked by the answer checker once this is on main.
