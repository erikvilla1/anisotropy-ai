# ADR-0181: A stored result's value at a place named in words is read by one rule in the fea package, and asked of the API by the run

- Status: Proposed; the chat and a plan's answer step read a question at a place through the model since amendment 1; a plate's centre and a height through the thickness since amendment 2; a height inside a ply read on the shear's parabola since amendment 6; two places read at a time since amendment 10
- Date: 2026-12-04
- Decided by: Founder, 2026-12-02 ("our Ai in the software needs to be able to solve the benchmarks", on what the benchmarks examine); the reader's contract agreed among the benchmark runners on 2026-12-04 (one reader shared by every benchmark that reads a value at a place) | Drafted by: Claude Code
- Related: [ADR-0001](ADR-0001-deterministic-engine.md) (every number is the engine's), [ADR-0051](ADR-0051-the-coupon-studio-a-browser-page-through-the-api-with-the-fea-package-computing-every-number.md) (the studio tool), [ADR-0099](ADR-0099-the-assistant-answers-a-question-about-a-result-by-reading-its-place-with-fixed-patterns-and-looking-the-value-up-in-the-results-the-page-shows.md) and [ADR-0100](ADR-0100-a-model-reads-a-loose-question-about-a-result-into-a-fixed-request-and-the-page-looks-the-values-up-the-model-is-shown-no-result-and-writes-none.md) (a question about a result), [ADR-0104](ADR-0104-behind-the-sign-in-a-run-a-job-its-files-and-a-coupon-are-their-owners-alone-a-stranger-is-answered-as-if-there-were-none-and-the-local-api-narrows-nothing.md) (a job is its owner's), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md) (the MCP server), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) (a part's points, placed during its solve); `fea/src/anisotropy_fea/places.py`, `fea/src/anisotropy_fea/fields.py`, `fea/tools/studio_tool.py`, `fea/tests/test_places.py`, `api/src/anisotropy_api/coupon_jobs.py`, `api/src/anisotropy_api/main.py`, `api/src/anisotropy_api/schemas.py`, `api/tests/test_places_api.py`, `lib/studio-api.ts`, `api/src/anisotropy_api/result_questions.py`, `lib/place-answer.ts`, `lib/chat-route.ts`, `components/studio/coupon-chat.tsx`, `components/studio/plan-card.tsx`, [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md) (a plan's answer step)
- Area: fea, api, assistant, website

## Context

- An engineer asks of a result at a place named in words: the displacement at the centre, a ply's stress on its top face at a height through the laminate, the stress along the load on the line out from a hole at one, two and three radii, the tangential stress round a hole's edge, the stress concentration factor at a hole. Published problems state their answers at such places, and the product's own AI must answer them from the product's result.
- What a result could answer before this record: the value of an element, ply by ply, and where a quantity is largest (ADR-0099, ADR-0100, `lib/result-question.ts`, and the MCP server's `results.py`, written again there because a live solve's fields are held by whoever asked for them). Nothing placed a point inside an element, read a height through the plies, followed a line or a hole's edge, or divided a hole's largest stress by the far-field stress.
- A part's solve already reads its named points during the solve (ADR-0169, `part_solve`): the element whose mid-surface holds the point, and its natural coordinates.
- An element value is the value at the element's centroid. At a hole's edge the centroid lies half an element in, where the stress is lower than at the edge; on the open-hole coupon's default mesh the coupon's own answer at the edge reads 1.9 % below the closed form's (`fea/tests/test_lekhnitskii_hole.py`).

## Options considered

1. **One reader in the fea package, asked through the studio tool by the API (chosen).** The rule is written once, in Python beside the fields it reads, and the page, the planner, the API and the MCP server give the same digits. The API depends on the engine alone and runs the fea package in its own processes (ADR-0051), so the API asks `studio_tool.py place` with the run's fields file. A run's fields are on disk or in the object store, so the API reads them without the page sending them back.
2. **The rule written in TypeScript on the page, and again in the MCP server.** Lost: two or three copies of a rule with Newton's method, a ply's height and an extrapolation to a hole's edge, each to be held to the others by tests, as `results.py` is held to the page today.
3. **Solve again at the place asked for.** Lost: a value read must be the value of the result shown, not of another solve; and a full run takes minutes.
4. **Answer at the nearest element's centroid alone.** Lost: a point on a node four elements share would take one of them at random, a height between plies would take one face, and a hole's edge would read half an element in.

## Decision

- `anisotropy_fea.places.value_at(fields, place, quantity)` reads a stored result, as `fields.field_data` writes it, at a place:
  - a point (`[x, y]`, `"centre"`, a node or an element by label, or the middle of a node set), with a height through the laminate (`through`: a ply and face, or `z` from the mid-plane, `"top"`, `"bottom"` or `"mid"`);
  - points along a line (`line` with `at`), out from a hole (`from_hole` with `radii` in hole radii and `angle_deg` from the load's axis or from x or y);
  - the edge of a hole (`hole_edge` with `angles_deg`), and the concentration factor at a hole (`concentration`).
- A quantity is named as an engineer names it: `U1`, `U2`, `U3`, `U`; `laminate_sigma_x`, `laminate_sigma_y`, `laminate_tau_xy`; `N_x`, `N_y`, `N_xy`, `M_x`, `M_y`, `M_xy`, `Q_x`, `Q_y`; a ply's `sigma_x`, `sigma_y`, `tau_xy` in the model's axes and `S11`, `S22`, `S12`, `E11`, `E22`, `E12` in its fibre axes; `S13`, `S23`, `tau_xz`, `tau_yz` where the result holds a ply's transverse shear; and `tangential` on a hole's edge.
- The rules:
  - A point is placed in the element whose mid-surface holds it, its natural coordinates found by Newton's method, as a part's probe is (ADR-0169).
  - A nodal quantity is interpolated with the element's shape functions. An element quantity is the element's own value; on an edge or a node several elements share it is their mean, and each is listed.
  - A point off the model is answered from the nearest element, with how far off it lies.
  - A height is placed on the plies by their thicknesses (`mesh.ply_thickness`, written by `fields.field_data` from now on). An interface of two plies gives both faces unless a side is named, and a height inside a shell ply is the straight line between its faces. A membrane ply has one value through its thickness.
  - A value at a hole's edge is extrapolated to the edge from the three element centroids out along the radius (a quadratic), in each column of elements round the hole. It is taken at an angle in proportion between the two columns either side.
  - The concentration factor is the largest tangential stress on the edge over the far-field stress: the applied reaction over the gross section across the load.
- Every answer says how it was read: the elements and their centroids, the distance from the point, the ply and face, the axes, the method, and the frame x and y are in. What the result cannot answer is refused in words: a bending moment of a membrane solve, a ply's quantity with no ply named, a set or a hole the model does not have.
- `studio_tool.py place <fields> --place <JSON> --quantity <name>` prints the answers. `POST /v1/coupon-jobs/{job_id}/at` asks it with the run's fields, for the job's owner alone (ADR-0104). It answers `{answers, refused}`, 409 while the run has written no fields, and 422 for a place not written as one. Nothing is solved again.

## Why (evidence)

- `cd fea && uv run --extra mesh pytest tests/test_places.py`: 18 passed (2026-12-04). On a 2 by 2 mesh whose fields are made in the test, a displacement linear in x and y is interpolated exactly, the node four elements share takes their mean and lists each, a point off the model says it is 10 mm off, a height lands on the right ply and face, and a membrane result refuses a bending moment.
- The same file solves the public orthotropic open-hole coupon of the Lekhnitskii regression test by the product's path. On its default mesh the concentration factor read is within 3 % of the closed form's, the largest tangential stress lies beside the hole within one column of 90 degrees from the load, the edge is compressed on the load's axis, and the line out from the hole at one radius agrees with the edge within 0.5 %.
- `cd api && uv run pytest tests/test_places_api.py`: 10 passed (2026-12-04): the run's own fields file reaches the tool, a refusal is answered in words, a place with two kinds or an unknown key starts nothing, and a job with no fields is 409.
- A hole's concentration factor read through `studio_tool.py place` from a stored fine open-hole mesh, gzipped, took about 5.5 s with uv's start (2026-12-04, measured in a cloud container). UNVERIFIED on the hosted API.

## Consequences

- The planner and the chat can answer a question asked at a place by asking this route. That reading is a later change, with its question bank (ADR-0121); this record adds no route the assistant takes yet.
- A live preview's fields are kept by whoever asked for them, not by the API (ADR-0086), so a preview is not read here. A full run is.
- The MCP server holds a preview's fields too (ADR-0107) and has no fea package, so it does not read places yet.
- A mesh refined at a hole moves the edge's value less than a centroid's, but the edge's value still depends on the mesh: a converged answer still needs a converged mesh.

## How we will know it was wrong

- A value read here differs from the same place read by hand from the fields file by more than its printed digits.
- On the open-hole regression's finest meshes, the concentration factor read here moves away from the closed form as the mesh is refined.
- Engineers ask for a place this reader cannot name, three times or more in the question banks or the live site's records.

## Amendment 1, 2026-12-04 (the chat and a plan's answer step read a question at a place through the model, and ask this route)

**Context.** The record left the reading to a later change. A published open-hole problem asks its answers at places: the stress concentration factor, the stress along the load out from the hole at one and more radii, the stress round the edge. The coupon chat read a question of a result by its own patterns or by the model's typed request (ADR-0100), which names an element, plies and a quantity, never a place. A plan's answer step (ADR-0144) read the question in words only.

**Options.**
- The page's patterns read "Kt" or "at 1.5 radii". Rejected: a place comes in many forms (a line's two ends, a point by its coordinates, angles round the edge), typed loosely, and ADR-0100 gives loose reading to the model.
- The model writes the fea package's place itself. Rejected: the package's grammar has keys and frames the model would have to learn, and every number in it must still be checked against the message.
- One more kind of the model's typed request, "place", with fixed fields, which the API's guard checks and writes in the package's own words; the page asks this route and prints what it answers. Chosen.

**Decision.**
- The result-question reader (`/v1/workspace/result-questions`) takes the kind "place": a point, points along a line, points out from a hole across or along the load, points on a hole's edge, or a hole's concentration factor. The hole's three are offered only where the page says the result has one hole (`hole`, one node set named for a hole, `hasHole` in `lib/place-answer.ts`). The quantities are the laminate's stress along and across the load and its shear, a ply's σ₁, σ₂ and τ₁₂ with the ply named, the displacement, and on a hole's edge the tangential stress.
- The guard keeps a place only when every coordinate, distance, multiple of the radius and angle is a number the message writes, a ply's quantity names a ply the laminate holds, the laminate's names none, and the tangential stress is asked on the edge. It writes the place in `anisotropy_fea.places` words; an angle is measured from the load. The model is shown no value and no size of the model.
- `anisotropy_fea.places` reads `laminate_sigma_load` and `laminate_sigma_across_load`: the laminate's stress along the axis the coupon is pulled along, and across it, by the run's own applied displacement. A hole found by its node set is named by its size and centre.
- The coupon chat sends a message that names a place and a value (`asksPlace`) to the model first, on a result with a model to read it; a command on an edge ("fix the left edge") or a ply's angle ("the 45° plies") is read as before. The answer is the value as the heading, the places and values as a table when there are several, one line of basis (the place, the ply, the axes, that it is read from the stored result), and how it was read under Details. A refusal is given in the reader's words. A plan's answer step reads a place question the same way and falls back to the words answer.

**Evidence.** `cd fea && uv run --extra mesh pytest tests/test_places.py`: 21 passed (2026-12-04), with the stress along and across the load read on a coupon pulled along y. `cd api && uv run pytest tests/test_result_questions.py tests/test_assistant_questions.py tests/test_places_api.py`: 97 passed (2026-12-04), with nine refusals of a place the message does not write. `npx tsx --test tests/place-answer.test.ts tests/assistant-questions.test.ts tests/result-question.test.ts`: 62 passed. The question bank `tests/assistant-questions/result-places.json` asks eleven questions on a stored open-hole result made by the product's own path. The real-model check of 2026-12-05 (run 47476316966): every place question's reading matched the bank's request; a place's answer is the API's reader's, which the check does not call, so its readings are held to the request and not judged. Re-asked by the longer instructions, "which ply carries the most load?" was read as the most tensile and "is ply 2 above 1000 MPa?" as all three ply stresses; the instructions now say a ply's load, and only that, is its fibre stress by size, a ply's tension or compression with no direction named is read along and across its fibres, and a yes or no question of a threshold asks for one quantity; the re-check (run 47479403155) held every place question and the two, and found the tension question read too narrowly before that last rule.

## Amendment 2, 2026-12-09 (a plate's value at its centre and at a height through the thickness, asked in words)

**Context.** Plate problems are asked of at the plate's centre and at heights through its thickness: the centre's deflection, a ply's stress on the top or bottom surface or at a share of the thickness, the shear through the thickness on the mid-plane. The reader of this record could place each of them (a point, `"centre"`, a height `z`), but the model's typed request could not ask for them: its place quantities were the laminate's means, a ply's σ₁, σ₂ and τ₁₂ and the displacement's size, a ply's quantity needed a ply named, and a height could not be written. A height is most often given as a share of the thickness, which the model is not shown. In a live test the chat could not read a stress asked at a height at all.

**Options.**
- The model converts a share of the thickness into millimetres. Rejected: the model is shown no size of the model, and a number it computes is not a number the message writes.
- The page's patterns read "z = h/4". Rejected: a height comes in many forms ("the top surface", "the mid-plane", "3h/8", "1.5 mm below the mid-plane"), and loose reading is the model's (ADR-0100).
- The model copies the height as the message writes it, the API's guard reads it into the fea package's words, and the fea package places a share of the thickness by the plies' own thicknesses. Chosen.

**Decision.**
- `anisotropy_fea.places.through` takes `{"fraction": f}`: the height f times the laminate's whole thickness from the mid-plane (−0.5 to 0.5), with `side` as a height in millimetres takes it. A ply named with a height (`{"ply": n, "z": ...}` or `{"ply": n, "fraction": f}`) is that ply at that height, which must lie in it. A height on the top or bottom surface is named as that surface.
- The model's place takes the kind `centre` (the middle of the model in plan, when the message names the centre with no coordinates), a `height` copied as the message writes it (`h/4`, `-h/2`, `3h/8`, `0.25h`, a number of millimetres from the mid-plane, or the words `top`, `bottom` and `mid`) and a `side` (`below` or `above`). The guard keeps a height only when every number in it is one the message writes and it lies inside the laminate, and writes it as `{"fraction": f}` or `{"z": ...}`.
- The place quantities add the deflection (`U3`), a ply's stresses in the model's axes (`sigma_x`, `sigma_y`, `tau_xy`), its shear through the thickness in the model's axes (`tau_xz`, `tau_yz`) and in its fibre axes (`S13`, `S23`). A ply's quantity takes a ply, a height or both; the laminate's means take neither; a height asked with the deflection or the displacement is dropped, since a shell moves as one through its thickness.
- The page sends a question that names the centre, the mid-plane, a `z =` or the top or bottom surface to the place route (`asksPlace`), and says where through the thickness a value was read ("at z = 1 mm (0.25 of the thickness h), the interface between ply 3 and ply 4"). At an interface with no side named it gives both faces' values, each with its ply, where before it said "under Details" and Details did not hold them.

**Evidence.** `cd fea && uv run pytest tests/test_places.py`: 23 passed (2026-12-09), with a share of the thickness placed on the plies, the surfaces named, and a ply named with a height that is not in it refused. `cd api && uv run pytest tests/test_result_questions.py tests/test_assistant_questions.py tests/test_places_api.py`: 123 passed, 1 skipped, with eight plate places kept and six heights refused (a number the message does not write, outside the laminate, unreadable, a laminate mean with a height, a ply's stress with neither). `npx tsx --test tests/place-answer.test.ts tests/assistant-questions.test.ts`: the page's words, and eight new questions in the `result-places` bank on the solved plate with shear through the thickness. What a model makes of the new questions is UNVERIFIED until the Assistant check runs the bank.

## Amendment 3, 2026-12-15 (one result's fields, fetched for several places asked at once, are fetched whole before they are read)

**Context.** Found on the live site, 2026-12-15. A plan's answer steps ask this route for several places of one result at about the same time. On the hosted API a job's fields come back from the object store to one shared name on the disk, and a JSON file stored gzipped is decoded in place there. Three places were asked within 300 ms of each other. The first and third answered 404 ("These results are no longer available") and the second answered 200. Each request found no file and fetched its own copy onto the shared name. One fetch's decoded copy was then moved away under another, which found no file. The same requests asked one at a time of the same fields all answer (checked with the studio tool's place reader).

**Options.**
1. *A lock around the fetch.* Rejected as the only change: it holds within one process, and the hosted API may run several.
2. *Fetch to a name of its own beside the shared one, decode it there, and only then move it onto the shared name (chosen).* A move on one disk is whole, so every reader finds the whole file or none, in any number of processes. Two readers may fetch the same file once each; the second move replaces a whole file with the same whole file.

**Decision.** Option 2, `storage.fetch_whole`, used where a job's stored file is read back (`CouponJobs.output_file`).

**Evidence.** `api/tests/test_storage.py`: six readers ask at once for a file a slow store hands out gzipped, in two halves. Every reader gets the whole JSON, and nothing is left beside it. The same test run with the old fetch onto the shared name fails each time (3 of 3 runs).

## Amendment 4, 2026-12-15 (the middle of a straight edge, named by the one coordinate it lies at; follows amendment 3)

**Context.** Found on the live site, 2026-12-15. A plan's answer step asked for a shear stress through the thickness halfway along a plate's edge, the edge named by the one coordinate it lies at. The places on offer were a point by both coordinates, the centre, and lines and a hole's places. The message wrote only the edge's own coordinate, and the guard keeps only numbers the message writes, so the model could not place the point. It asked back where the middle was, and the step answered that no value was given for that point.

**Options.**
1. *Send the model the model's size, and let it work out the middle.* Rejected: a model writes no number of its own (ADR-0001), and the guard would rightly refuse it.
2. *A place of its own, the middle of an edge, named by the one coordinate the edge lies at (chosen).* The model copies that coordinate. The fea package finds the edge, the model's extent at that side, and its middle halfway along the nodes on it. A coordinate that is no side of the model is refused in words, with the model's extent.

**Decision.** Option 2: `edge_middle` among the places the reader offers (`result_questions.PLACES`), read into the fea package's point `{"edge_middle": {"x": a}}` or `{"y": b}` (`places._edge_middle`). Its value is read as at any point there, from the elements that hold it, with any height through the thickness.

**Evidence.** `fea/tests/test_places.py`: on the hand-made mesh, halfway along the edge at x = 0 is the same point and value as the middle of its node set, halfway along y = 20 interpolates a linear displacement exactly, and x = 7, both coordinates, or z are refused in words. `api/tests/test_result_questions.py`: the model's edge and a height are kept in the fea package's words, and both coordinates, neither, or one the message does not write are refused. Two new questions in `tests/assistant-questions/result-places.json`, both made up; the real-model run is pending.

## Amendment 5, 2026-12-15 (a plan's answer step asks the place reader with the numbers its quote writes; follows amendments 3 and 4)

**Context.** Found on the live site, 2026-12-15. A plan's answer step carries the planner's question and the engineer's words it answers (its quote). The page asked the place reader the question alone. The planner had written the question without a coordinate the engineer gave in brackets, so the reader, which keeps only numbers its message writes, could not place the point and asked back.

**Options.**
1. *Refuse a plan whose question leaves out a number its quote writes.* Rejected: it costs the engineer another model call to plan again, for words the page already holds.
2. *Ask the reader with the question and, where the quote writes a number the question leaves out, the quote beside it as written (chosen).* The reader then holds every number of the place as the engineer wrote it, and nothing is worked out for it.

**Decision.** Option 2, `placeAsked` in `lib/place-answer.ts`, used by the plan card's answer steps for the place reader. The answer in words from the fact sheet is asked as before.

**Evidence.** `tests/place-answer.test.ts`: a made-up question that dropped a bracketed coordinate is asked with its quote beside it and is still read as a place. A question that keeps every number, or a step with no quote, is asked alone. The page's bank tests pass (60).

## Amendment 6, 2026-12-19 (a shear through the thickness at a height inside a ply is read on the ply's parabola)

**Context.** Amendment 2 reads a height inside a ply on the straight line between the ply's two faces. That is exact for the in-plane stresses, which are linear in each ply. The shear through the thickness is not: the plies' equilibrium makes it quadratic in each ply (ADR-0053 amendment 2). A hand-set check on 2026-12-19 read the midplane shear of a laminate with a middle ply between its faces and got the faces' value, well below the parabola's peak. On a thick middle ply the gap was several times the value.

**Options.**
1. *Refuse a shear asked inside a ply.* Rejected: the engineer asks there, and the model knows the answer.
2. *Keep each ply's mid-height value in the fields and read on the parabola through the faces and the middle (chosen).* Three values fix a quadratic exactly.

**Decision.** Option 2. `transverse_shear_stresses` also gives each ply's mid-height shear (`xy_mid`, `12_mid`, from `mesh.shear_at_ply_middles` and `mesh.shear_integrals`), and the fields keep it as `transverse_shear_xy_mid` and `transverse_shear_12_mid`. `places.value_at_point` reads a shear between a ply's faces on that parabola, and the answer says so ("on the parabola through its faces and its middle"). A result written before has no middles: its shear is read on the straight line as before, and the answer says that. Every other quantity is read as before.

**Evidence.** `cd fea && uv run pytest -q tests/test_places.py tests/test_transverse_shear.py`. A made-up plate's mid-ply values sit on the parabola through its faces, and its midplane shear agrees with three-dimensional elasticity within 0.03 % (with ADR-0053 amendment 10).


## Amendment 7, 2026-12-19 (a place measured from the plate's middle is written as the page measures it)

**Context.** The page measures a plate's places from its corner, where Edge-Left meets Edge-Bottom. A sentence that measures its coordinates from the middle names a side as x = -a/2; read as written, that place lies off the plate.

**Decision.** In a sentence that measures its coordinates from the middle (`CENTRE_ORIGIN`), an answer step's question has each coordinate written from the corner with the sentence's kept beside it, from the plate's width and length as the setup holds them, converted when the sentence writes another length unit: "the side x = -150 mm" on a 300 mm wide plate reads "the side x = 0 mm (x = -150 mm from the centre)" (`planner.from_corner`). A sentence measured from a corner keeps its question as written.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py`: both, on made-up plates. What the place reader makes of the turned words on the hosted site: not yet seen.

## Amendment 8, 2026-12-21 (a place and a height written with their length unit; not yet confirmed by the founder)

**Context.** PL6 (live 5abf198c, a plate in inches) asked for values at heights and edges written in inches. The result question's guard took a height only in mm or with no unit and a coordinate only as a bare number, so three of five values were dropped as not a height or not a number.

**Decision.** The guard (`result_questions.place_read`) reads a coordinate, a distance or a height with its length unit (mm, cm, m, in); the place carries that one unit (`"unit"`), a place in two units is refused. The fea package's reader (`places.in_model_units`) turns the place's coordinates, distances and height into the model's own length unit before reading; a place with no unit is in the model's unit, as before. The API's place takes the key `unit`.

**Evidence.** `cd api && uv run pytest tests/test_result_questions.py`; `cd fea && uv run pytest tests/test_places.py`.

## Amendment 9, 2026-12-22 (a place measured from the middle uses the size the plan sets; not yet confirmed by the founder)

**Context.** Amendment 7 took the plate's size from the setup before the plan. A message that sets a new width and length and asks for a place measured from the centre was given a place measured on the old plate.

**Decision.** `planner.from_corner` is given the setup the plan's changes leave, so the size and the units are the ones the run will have.

**Evidence.** `cd api && uv run pytest tests/test_plate_axes_and_fibres.py`.

## Amendment 10, 2026-12-23 (two places are read at a time and the rest wait; not yet confirmed by the founder)

**Context.** Each question of a place starts a program of its own that reads the whole fields file: 278 MB for a fine plate, up to 2.6 GiB of memory for some seconds. Thirty made-up people used a private copy of the site held to the hosted container's 2 processors and 8 GiB. When the first ten answers arrived, ten people asked at once: the memory filled (7.85 GiB) and the system stopped two of the readings, which their askers saw as a failure. It could as well have stopped the server itself.

**Options.**
1. *A larger container.* Rejected for now: a cost each month, and enough people asking together fill any size.
2. *Read the place from a smaller file.* The better cure, and a larger change to what a run writes. Left for later.
3. *Read two at a time, the rest waiting their turn (chosen).* Two readings and the server's own peak of 1.6 GiB fit. One reading at a quiet moment took 7 s and ten together took 19 to 32 s each, so turns should cost little time.

**Decision.** Option 3: `coupon_jobs.PLACES_AT_ONCE` = 2. One that has waited `PLACE_WAIT_S` (120 s) is answered 504 and asked to try again in a minute.

**Evidence.** `cd api && uv run pytest tests/test_places_api.py`: eight questions at once are read two at a time and all answered.
