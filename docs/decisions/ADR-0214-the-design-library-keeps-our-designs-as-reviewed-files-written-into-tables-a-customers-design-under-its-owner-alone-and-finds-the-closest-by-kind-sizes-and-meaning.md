# ADR-0214: The design library keeps our designs as reviewed files written into tables, a customer's design under its owner alone, and finds the closest by kind, sizes and meaning

- Status: Accepted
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
- The private shelf (keeping a finished model as the customer's design) follows in amendment 1.
