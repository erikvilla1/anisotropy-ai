# ADR-0224: A study of a size draws the part again at each value, solves and weighs each, and picks the lightest that passes the engineer's rules

- Status: Proposed
- Date: 2026-12-11
- Decided by: Founder, 2026-12-11 ("dam yes", on the plan "Make the rib workspace mock real", piece B the size study; and "deploy all the plans and features we currently have been having planned") | Drafted by: Claude Code
- Related: [ADR-0171](ADR-0171-a-sentence-about-any-part-is-planned-by-the-planners-one-call-into-typed-steps-on-edge-groups-the-server-makes-and-a-service-not-available-yet-is-answered-in-the-servers-words.md) amendment 7 (a sweep of cases), [ADR-0215](ADR-0215-a-part-is-matched-to-a-library-design-by-fitting-the-designs-named-sizes-to-it-and-its-sizes-change-only-when-the-redrawn-part-is-the-same-part.md) (a size changed by a word draws the part again), [ADR-0223](ADR-0223-a-parts-solve-writes-its-values-by-element-and-node-beside-its-answer-their-largest-held-to-the-answers-own-and-the-parts-3d-view-colours-them-in-twelve-bands.md) (values by element), `fea/src/anisotropy_fea/part_size_study.py`, `fea/src/anisotropy_fea/part_recipe.py`, `api/src/anisotropy_api/schemas.py` (`PartSweep`), `lib/part-size-study.ts`, `components/workspace/part-size-study.tsx`
- Area: fea, api, website

## Context

The rib workspace mock (the plan "Make the rib workspace mock real", piece B) lets an engineer try a named size of a part at many values, see each one's part, mass, strength ratio, buckling factor and narrowest web round its holes, and take the lightest that passes. On main a part can already be drawn again at one named size with its setup carried over (ADR-0215, `part_replace.replace_setup`) and solved once for each value of a total thickness or a load (ADR-0171 amendment 7). Nothing draws the part again at several values of one size in one job, weighs each, measures the web between holes, or holds each to the engineer's rules.

## Options considered

1. A new job kind and route for studies. Rejected: a study is a part's solve repeated, with the same file, setup check, queue, limits, receipt and stop rules; a second route would copy all of them.
2. The page draws and solves each value as its own job. Rejected: ten jobs, ten setup checks and ten queue places for one question, and nothing would hold the samples to one rule or pick among them.
3. A sweep of a size inside the part's solve (`sweep.what = "size"`), its samples solved one after another in one job, each sample's values by element kept beside the answer. Chosen.
4. A search (optimizer) over the size instead of listed values. Rejected for now: the engineer asked to see every sample side by side, and a list of up to ten values is what the mock shows; a search can be built on the same sample later.

## Decision

- **The study** (`anisotropy_fea.part_size_study`): the request's `sweep` is `{what: "size", size, values (2 to 10, each once), description (the anisotropy.drawn-part.v2 the part was drawn from), rules?}`; rules are `least_strength_ratio`, `least_buckling_factor` and `least_web_mm`, each above 0, any left out not judged. Each value is drawn from the description (`with_sizes`, `draw_recipe`), the setup carried as a size changed by a word is (`replace_setup`), checked and solved as any setup is (`settle`). A sample that cannot be drawn (holes that meet), whose setup cannot be carried whole, whose check is not ready or whose solve is refused is kept with its sentence, never guessed or left out.
- **The numbers of each sample**: the part's mass from its check (each region's walls' area times its layup's mass per area), the lowest strength ratio and where, the largest displacement, the lowest buckling factor where the setup asks for buckling, and the narrowest web round its holes: the least of each hole's clear distance to the sheet's outline and to every other hole, measured by the geometry kernel on the shape drawn (`part_recipe.Drawn.webs`, with the two it lies between).
- **The pick**: the lightest sample that passes every rule stated (`best`); the part's answer is that sample's, whole, with the study beside it (`size_study`); where none passes, the first sample solved is answered. The second solver checks the sample answered, on its own file.
- **Its values by element**: each solved sample's field is written beside the answer (`result_field_sample_n`), served by `GET /v1/part-solves/{id}/field?sample=n`.
- **The part must be its description's drawing**: the setup names walls, edges and holes by the map's ids, so a map that is not the drawing its description makes is refused with why, as a size changed by a word is.
- **On the page**: a study is offered by hand once the model names a library design and its setup holds what a solve needs (the size, from, to, step, the three rules). The answer card shows a button for each size with its result, the picked size's numbers and Take, which draws the model at that size as a size changed by a word is (the size is the engineer's own from there). The 3D view draws the picked size's own solved mesh and values. The details hold every size's row and mass against the size on one chart. A study's answer offers no sign-off: it is of a size the model is not drawn at until the size is taken and solved.

## As built (2026-12-11)

- fea: `part_size_study.py` (read_study, names_agree, mass_g, web_of, judge, solve_study), `part_recipe.py` (`Drawn.webs`, `_web`), `part_field.py` (`write_field(name, shows)`), `part_job.py` (the size sweep, the sample fields among the outputs, the headline "Studied ... the lightest that passes its rules is ...").
- api: `PartSweep` takes `what: "size"` with `size`, `description` and `rules` (`PartStudyRules`), up to 10 values (a thickness or a load still up to 8, each above 0); `GET /v1/part-solves/{id}/field?sample=n`.
- website: `lib/part-size-study.ts`, `components/workspace/part-size-study.tsx`, the stage's card, details and 3D view, `takeSize` in the part's context.
- Not built here: the assistant's stage that runs a study, and marking which sizes may change (the plan's piece C); a part whose description is its own recipe rebuilt from any STEP (piece D) is a separate thread and needs the redraw route to take a design that is no library row.

## Why (evidence)

- `cd fea && uv run pytest tests/test_part_size_study.py -q`: 16 passed (2026-12-11), among them a plate whose holes of 10, 16 and 22 mm are weighed to the holes' area times the plies' mass per area, its web shrinking by the growth, the rule of 11 mm of web ruling out 22 mm, 16 mm picked, and 40 mm refused because the holes would meet.
- `cd api && uv run pytest tests/test_part_solves_api.py -q`: 17 passed, 6 skipped (the skipped need CalculiX).
- The design library's flat wing rib studied through a running API (`python scripts/make-part-page-fixtures.py --study`, `tests/fixtures/part-page/rib-study.json`): lightening holes of 20 to 40 mm, all six solved, 32 mm the lightest that passes (31.46 g); 36 and 40 mm leave 4.41 and 2.41 mm of web to the outline, under the 5 mm rule.
- The page: `tests/part-size-study.test.ts` (7 passed) and the two `a study` scenarios of `tests/browser/part.spec.ts` (2 passed), both on that recording.

## Consequences

- One job holds up to ten solves; a study of a large part takes ten solves' time inside one job's ceiling.
- The study depends on the part being drawn from a description the API holds: a customer's own file is studied only once it is rebuilt as a description (piece D).
- The narrowest web counts every hole of the sheet (fastener and spar holes too), not only the size studied.

## How we will know it was wrong

- A study on a real part takes longer than a job may run, or engineers ask for more than ten values: then a search over the size, or samples spread over jobs, is needed.
- An engineer's rule cannot be said with the three rules (a displacement limit, a margin at a named place): the rules then need a general form.
