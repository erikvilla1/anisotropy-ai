# ADR-0223: A part's solve writes its values by element and node beside its answer, their largest held to the answer's own, and the part's 3D view colours them in twelve bands

- Status: Proposed
- Date: 2026-12-11
- Decided by: Founder, 2026-12-11 ("Start piece A now", on the plan for the workspace after its mockup: piece A, per-element results in 3D) | Drafted by: Claude Code
- Related: [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (the part's solve as a job), [ADR-0172](ADR-0172-a-part-is-worked-on-a-page-of-its-own-its-step-file-held-in-the-pages-memory-each-wall-drawn-by-role-every-sentence-planned-in-the-chat-and-one-approval-that-sets-it-up-and-solves-it.md) (the part's page and its 3D view), [ADR-0180](ADR-0180-a-solved-parts-model-is-offered-as-an-abaqus-and-an-ansys-input-file-written-by-its-solve-job-from-the-mesh-calculix-solved-node-for-node.md) (the model files beside the answer, whose numbering the field keeps), [ADR-0182](ADR-0182-a-parts-walls-are-solved-on-our-own-shell-set-in-each-elements-axes-six-freedoms-a-node-the-drilling-rotation-tied-by-a-penalty-so-curved-and-joined-walls-keep-laminate-theory.md) (our shell, whose edge readings the field includes), [ADR-0202](ADR-0202-a-parts-natural-frequencies-are-found-on-our-shell-with-its-supports-held-and-no-load-each-mode-saying-where-it-moves-most-and-its-share-of-the-mass.md) and its amendment 1 (frequencies and buckling, whose mode 1 the field keeps), [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (the canvas and its free area), `fea/src/anisotropy_fea/part_field.py`, `lib/part-field.ts`, `components/workspace/part-field-view.tsx`
- Area: fea, api, website

## Context

- The part's page colours each wall in one colour, its strength used (ADR-0172), and marks where it fails first. An engineer cannot see where on a wall the strength is used, how the part moves, or where a buckle sits. Abaqus and Ansys colour every element, in bands, and so does the workspace the founder chose as the reference for ours (December 2026).
- The solve already computes each element's values: our shell reads a strength ratio at four Gauss points of every element and at its free, held and hole edges (`Solved.points`, `Solved.edges`), keeps every node's displacement (`Solved.displacements`), and a buckling or frequencies solve finds mode 1's shape. The part-result keeps only each wall's lowest, the largest displacement and the factors; the rest was dropped when the job ended.
- The answer card prints the answer's numbers. A colour map whose top is not the card's number would show two answers to one question. The mockup made for the founder labelled an element mean, 0.459 mm, where the solver's largest is a node's 0.468 mm (found when it was made, 2026-12-11).
- A part's solve takes up to 30,000 elements (`part_job.MOST_ELEMENTS`). The skin panel of the fea library settles at 27,968.

## Options considered

1. **Where the values come from.**
   - (a) The job writes them beside its answer, once, from the solve it answered (chosen).
   - (b) The API solves again when the page asks: a second solve of every part, minutes long, and a second answer that could differ.
   - (c) The page reads the Abaqus or Ansys file and the answer: those files hold the model, not the results.
2. **The file's form.**
   - (a) One JSON file, each array little-endian in base64 with its type and shape (chosen): one request, read by `JSON.parse` and typed arrays, about 2 MB at 28,000 elements.
   - (b) The same numbers as JSON text: about three times larger (measured on the skin panel's field: the arrays are 6 to 9 characters a number as text, 4 bytes as float32).
   - (c) A binary file and a JSON header: two files to keep, store and read for a 30 % saving over (a).
   - (d) VTU, as the coupon's kernel writes: a reader in the page for a format the page uses nowhere else.
3. **What "strength used" is for an element.** (a) 100 over the lowest ratio of all the element's ply faces, read where the answer reads them, Gauss points and edges (chosen): the largest is then the answer's own. (b) The mean over its Gauss points: lower than the answer at the place it fails first, the mock's error.
4. **A quantity whose largest is not the answer's.** (a) Left out with its reason, the rest drawn (chosen): a picture that disagrees with the card is worse than none. (b) Drawn with a note: two numbers for one question.
5. **How it is drawn.** (a) The solved mesh in place of the drawn walls, each element its own band for the strength used, the corner nodes' values banded across each element for a node's value, twelve bands as Abaqus draws them, a legend over the view with its top the answer's number (chosen). (b) A smooth gradient: a reader cannot read a value off it. (c) The legend in the card: its column is too narrow for thirteen values.

## Decision

A part's solve job writes `part-field.json` (`anisotropy.part-field.v1`, `fea/src/anisotropy_fea/part_field.py`) beside its part-result and lists it as `result_field` among its outputs; a field that cannot be written leaves the solve as it was. It holds the mesh the answer came from (corner nodes in mm, each element's four corners in the solve's order, so element k is element k + 1 of the model files, and each element's wall), each element's strength used with its ply, angle and face, each corner node's displacement, mode 1's shape (largest 1) with its factor or frequency, and which solve it is when the answer holds load cases or a sweep. Each largest is the answer's own number; a quantity whose largest is not the answer's within 1e-5 is left out with its reason.

`GET /v1/part-solves/{id}/field` answers a done solve's field from the job's folder or the store; no model is asked. The part's page reads it once the solve's result is the one shown, and draws the solved mesh coloured in twelve bands by what its Display menu shows (strength used, displacement, buckling mode 1 or mode 1's shape, or the plain mesh), with a View menu (iso, from above), its edges and a probe of the element pointed at. Every number printed (the legend's top, the marks' words, the probe at the place it fails first) is the answer's, written as the answer card writes it. A solve without a field is drawn as before.

## As built (2026-12-11)

- fea: `part_field.py` (`result_field`, `write_field`, `read_array`); `Solved.mode_shape` kept by `part_modes.solve_buckling` and `solve_modes`; `part_job` writes the field after the model files. Tests: `fea/tests/test_part_field.py` (7), the job tests' outputs (`test_part_job.py`, `test_part_buckling.py`).
- api: `GET /v1/part-solves/{id}/field` in `main.py` (409 until done, 404 `PART_FIELD_GONE`). Tests: `api/tests/test_part_solves_api.py` (the route on a stand-in tool, and the field of a real solve of the strip).
- website: `lib/part-field.ts` (read, scale, ticks, marks, probe, the colour strip), `components/workspace/part-field-view.tsx` (the mesh, the menus, the legend), `part-model-3d.tsx` and `part-stage.tsx` (the field read and drawn; the card's key says what is drawn and what was left out). Tests: `tests/part-field.test.ts` (6), `tests/browser/part.spec.ts` (2), on `tests/fixtures/part-page/angle-field.json`, the library's angle solved through a running API (`scripts/make-part-page-fixtures.py --field`).
- Differences from the plan: the plan named a compact binary file for larger parts; one JSON file with base64 arrays serves every size. The legend sits over the view, not in the card.

## Why (evidence)

- The skin panel solved by the job (27,968 elements, our shell): the field's largest strength used 16.532938 % (float32) against 100 / 6.04853 = 16.532942 %, at the element the answer names, ply 2 at 90°, toward side A as the answer says; the largest corner node displacement 0.048466742 mm against the answer's 0.0484667 mm at the answer's point (200, 40, 0). Nothing left out. The file is 2.0 MB.
- The mock's rib (chord 400 mm, three Ø30 holes, IM7/8552 8 plies, pinned at both spar holes, buckling) solved through the API: 4,849 elements, lowest ratio 14.21, largest displacement 0.4682 mm, lowest factor 2.832, the mock's numbers; nothing left out; the page's legend tops at 7.037 % and 0.468 mm (pictured beside the mockup for the founder, outside the repository).
- On CalculiX's eight-node shell the bent strip's field keeps both quantities: its largest ratio and displacement lie at corner nodes there. A middle-node largest would be left out by the rule above (`test_on_calculixs_shell_each_quantity_gives_the_answers_number_or_is_left_out_with_its_reason`).
- `cd fea && uv run pytest -q tests/test_part_job.py tests/test_part_buckling.py tests/test_part_modes.py tests/test_part_field.py`: 33 passed. `npx tsx --test tests/part-field.test.ts`: 6 passed. The part page's browser file on `next dev`: 32 passed, 12 pictures skipped.

## Consequences

- A done solve's folder and the store hold up to about 2.5 MB more per solve; the page fetches it once per solve shown.
- A design's verifying solve and a repair's solve write no field yet: their results keep one colour per wall.
- An answer with load cases or a sweep is drawn for the governing case or the sweep's first value, and says so; the others are not drawn.
- The legend's top is the answer's number, so a change to how the answer reads its lowest ratio or its largest displacement must change the field the same way, or the field is left out (the guard says so on the console and in `left_out`).

## How we will know it was wrong

- A field is left out on a real solve (its reason is on the job's console and on the card): the field and the answer read the solve differently, and one of them must change.
- An engineer reads a value off the colours that the probe or the answer contradicts.
- A field larger than about 5 MB, or a page that stalls drawing one: the binary form (option 2c) or a coarser drawing for large parts.
