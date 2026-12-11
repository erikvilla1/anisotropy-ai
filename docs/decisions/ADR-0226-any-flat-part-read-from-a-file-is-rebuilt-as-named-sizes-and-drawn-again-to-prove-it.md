# ADR-0226: Any flat part read from a file is rebuilt as named sizes by code, and its sizes are offered only when the part drawn again from them is the file's part

- Status: Proposed
- Date: 2026-12-11
- Decided by: Founder, 2026-12-11 ("no no deploy all the plans and features we currenlty hav been having planned" and "yea my bad don't pause anythign anymore", on the plans in progress, among them "Plan: make the rib workspace mock real", piece D: any customer STEP made editable) | Drafted by: Claude Code
- Related: [ADR-0215](ADR-0215-a-part-is-matched-to-a-library-design-by-fitting-the-designs-named-sizes-to-it-and-its-sizes-change-only-when-the-redrawn-part-is-the-same-part.md), [ADR-0213](ADR-0213-a-part-is-described-by-named-sizes-and-building-moves-and-every-drawing-is-read-back-by-the-part-reader-before-it-is-answered.md), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md), `fea/src/anisotropy_fea/part_rebuild.py`, `fea/src/anisotropy_fea/part_map.py` (`_loops`, `_rim`, `_reach`), `fea/src/anisotropy_fea/part_recipe.py` (`as_mid_surface`), `fea/tools/studio_tool.py` (`part-match`), `api/src/anisotropy_api/rebuilt_part.py`, `api/src/anisotropy_api/main.py` (`_rebuilt_match`, `_sized_part`), `fea/tests/test_part_rebuild.py`, `api/tests/test_part_match_api.py`, `api/tests/test_rebuilt_part.py`
- Area: fea, api, website, assistant

## Context

A customer's STEP file holds a shape and nothing an engineer can change by name: no history, no parameters. ADR-0215 gives named sizes
to a file that is one of the library's designs (twelve today): the design's sizes are fitted to the file and the design is drawn again
at them. Any other file has no sizes, so a sentence such as "add one more hole" or "make it 20 mm wider" cannot be worked on it. The
plan "make the rib workspace mock real" (piece D) asks for what PhysicsX's CAD agents show: any customer file made editable, the sizes
found shown as proposals until the engineer accepts them, each rebuild proved against the customer's file, sheet parts first.

Two faults of the reader stood in the way, found while building this:

1. The part map (ADR-0167) states each wall, edge and hole, but not the outline's pieces in order: a hole that is not round is stated
   by its extents alone, and an edge by its length and centre. A description cannot be written from that.
2. A solid file's flat wall is read on its faces: its holes' centres lie on a face, half the thickness from the mid-surface, and the
   file is one solid body. A description draws a sheet at its mid-surface with no thickness (the layup gives it). `same_part` so finds
   "1 solid bodies against 0" and every hole a half-thickness away: a solid file (the way most CAD programs write a plate) could match
   no design of the library through ADR-0215 either. And a wall's length and width were measured on 9 points a curve, so a round
   outline of 200 mm read as 194.4 mm, and a slot's extents moved by 0.02 mm with how its rim was split.

## Options considered

1. **The model writes the description from the map.** Rejected: a number written by a model is a number to check, and the check is
   the same drawing and comparison as code's, with a call's cost and a chance of a size that is a guess. The rebuild is geometry.
2. **Fit a library design anyway, the nearest one.** Rejected: a design that is not the part drawn at fitted sizes is another part
   (ADR-0215's own rule), and the engineer would change sizes of a shape that is not theirs.
3. **Rebuild by code from the outline traced by the reader, prove it by drawing it again, offer it only when proved** (chosen). The
   reader traces each flat wall's outline as loops of lines, arcs and curves; code writes `anisotropy.drawn-part.v2` whose numbers are
   named sizes; `part_recipe.same_part` compares the description's drawing with the file read at its mid-surface, to 0.01 mm.

For the words that say what each size is: in the fea package beside the rebuild (rejected: the API, which shows the words to the page
and to the model, does not import the fea package), or in the API from the size's name alone, by one grammar the rebuild writes
(chosen: `rebuilt_part.size_role`, the same words wherever a name is read).

## Decision

- **The reader traces outlines.** Each flat wall of the map gains `loops`: its outline at its mid-surface first, then one loop for each
  hole, each a list of pieces counterclockwise seen from side A. A piece is a `line` (`from_mm`, `to_mm`), an `arc` (`centre_mm`,
  `radius_mm`, `turn_degrees`; a whole circle turns 360) or a `curve` (33 points). An outline piece names its edge (`E1`, ...), a hole
  loop its hole (`H1`, ...). A curve within 0.1 µm of a line or a circle is that line or circle. A bent wall's `loops` is null.
- **The reader measures on the curves.** A hole that is not round is stated by its rim's extents sampled every 0.05 mm and the middle
  of its rim's length (no longer the mean of 16 points a curve); a flat wall's length and width by the farthest reach of its curves,
  found by sampling and sampling again round the best sample (`_reach`), so a circle of 200 mm reads 200 mm.
- **A solid file is compared at its mid-surface** (`part_recipe.as_mid_surface`): each flat solid wall of one thickness has its holes
  moved to its mid-surface and its body counted as surfaces. Door 1 (ADR-0215, `match_design`) and the rebuild both compare with it.
- **The rebuild** (`part_rebuild.rebuild`): one flat wall, as a solid of one thickness or a surface. The part's own axes: z its side
  A, y the way it runs, x across; the origin the corner of its outline's box where x and y are least (a round part's centre, with x
  toward its farthest hole). The outline: a rectangle (`width_mm`, `length_mm`), a polygon of straight edges (each corner coordinate a
  place it shares with others: `step_x1_mm`, ...) or a circle (`diameter_mm`). The holes: round, slots, rectangles, polygons; holes of
  one shape are a family with one set of sizes; a family is placed as a row (`count`, `pitch_mm`, the first one's place), a grid (a
  move a row, its rows running the way that makes fewer, `row_pitch_mm`) or one by one; a place at half the width or length follows
  that size; a place or step another family already sizes is that size again. Names: `hole`, `slot`, `cutout`, a letter for a second
  family of a kind, a number for a second placement, then what the size is. At most 64 sizes.
- **Proved or not offered.** The description is drawn and read back and compared with the file at its mid-surface, the file laid in
  the description's axes by the rebuild's motion, every wall, edge, hole and join within 0.01 mm (`same_part`). Not the same part: no
  sizes, and the differences say why. A part of several walls, a curved or bent wall, a rounded corner or a curved outline edge is
  said not to be rebuilt yet, in a sentence, never guessed.
- **In the product.** `POST /v1/part-matches` asks the tool to rebuild (`"rebuild": true`); the tool rebuilds only when no design held
  is the part. The answer is `matched` with `source` `file`, its design `rebuilt-from-your-file`, every size `measured`, `notes` (a
  solid's thickness goes to the layup), or `none` with `why_not`. The page shows the sizes dashed, source agent, until the engineer
  takes them; taken, they are the model's (`design`, `drawn`) and `change_size` works on them as on a library design: the planner of
  sizes is shown each size by what its name says, and the rule and the tool's words name both kinds of part. Nothing is kept by the
  match; the customer's file stays in their own project.

## As built (2026-12-11)

- Reader: `fea/src/anisotropy_fea/part_map.py` `_loops`, `_piece`, `_circle_within` (loops), `_rim` (holes not round), `_reach` (a
  flat wall's sizes). The part agent's committed maps (`tests/fixtures/part-agent/`) were written again: each gains its walls' loops,
  and the product wing's ribs read 4 µm longer (422.7532 mm, the airfoil's own reach, against 422.7490 on 9 points a curve).
- Rebuild: `fea/src/anisotropy_fea/part_rebuild.py` (`rebuild`, `prove`, `rebuild_part`). `as_mid_surface` lives in `part_recipe.py`
  beside `same_part`; `part_fit.match_design` and `studio_tool.py part-match` read with it.
- API: `rebuilt_part.py` (the grammar's words), `_rebuilt_match` and `_sized_part` in `main.py`, `PartMatch.source` and `notes`,
  `PartMatchResponse.why_not` in `schemas.py`; a finished model kept as a design says its rebuilt sizes in the same words
  (`design_library.kept_design`).
- Words the model sees: `part_start.RESIZE_RULE`, `orchestrator.PART_IS_A_DESIGN` and `change_size`'s words now name a design of the
  library or the engineer's own part rebuilt from its file. Four questions on rebuilt parts join `tests/assistant-questions/part-start.json`.
- Page: the proposal's words and buttons for a rebuilt part (`lib/one-tree.ts` `designWords`, `components/workspace/part-rail.tsx`).

## Why (evidence)

- `cd fea && uv run pytest tests/test_part_rebuild.py`: a solid plate with a row of holes rebuilds as the library's lightened plate
  states it (six sizes, the row on half the width); an L plate with a 4 x 2 grid, a slot and a rectangular cutout, turned 37° about
  (1, 2, 3) and shifted, rebuilds into 18 sizes; a disc's holes either side of its centre are a row of two from a place taken back; a
  slanting row is a step each way; each of the twelve library designs drawn as a customer would send it is rebuilt and proved, or
  says why (a curved outline, several walls); every rebuild drawn again is the file within 0.01 mm. 263 part tests pass with it
  (`tests/test_part_map.py tests/test_part_fit.py tests/test_part_recipe.py tests/test_part_replace.py tests/test_part_rebuild.py`).
- A solid file of the lightened plate is matched to the library's design through door 1 (`test_a_solid_file_of_a_library_design_is_
  matched_to_it_at_its_mid_surface`), which failed before `as_mid_surface` ("1 solid bodies against 0").
- `cd api && uv run pytest tests/test_part_match_api.py tests/test_rebuilt_part.py`: the route answers a rebuild with the real tool and
  draws it again; a cambered airfoil sheet is `none` with why.
- Real-model check of the four new bank questions: not yet run (asked at the merge desk, within the daily cap).

## Consequences

- Any flat sheet of straight edges and round holes, slots and cutouts a customer sends can be changed by a sentence, with no library
  design of it.
- The map is larger: the product wing's map grows from 14 KB to 25 KB as compact JSON, inside the 5 MB a request may hold.
- The size words are a contract between the fea package's names and the API's grammar: a name the grammar does not hold is no match.
- A setup is carried to a part drawn again only when its walls' ids are the description's own (ADR-0215's rule): a file set up before
  its sizes were taken is refused, as for a library design.
- Next, by the plan: an outline with rounded corners and an airfoil outline named from the airfoil store, then bent sheets and
  flanges, then solids.

## How we will know it was wrong

A rebuilt part whose drawing is the file within 0.01 mm and yet whose solve differs from the file's own by more than the mesh's
settling; a customer's flat file that is a sheet of straight edges and round holes and is said not rebuilt; or engineers asking for a
size the grammar's names do not make sense of.
