# ADR-0226: Any flat part read from a file is rebuilt as named sizes by code, and its sizes are offered only when the part drawn again from them is the file's part

- Status: Proposed; taking the sizes moves the part onto the drawing that proved it, with its setup, since amendment 1; rounded corners are drawn as a size and rebuilt from a file, since amendment 2; an outline of curves is rebuilt as the NACA four-digit airfoil that draws it, its chord a size, since amendment 3; flat walls joined edge to edge are rebuilt as a sheet and the flanges on it, since amendment 4; a bent sheet, solid or surfaces, is rebuilt as the part drawn sharp with its bends' radius a size, since amendment 5; a flange's holes are placed along it and up it, since amendment 6; a flange along part of a side (a tab) is drawn and rebuilt by its length and the place of its middle, since amendment 7; a NACA airfoil is drawn as its definition draws it and a cambered rib drawn so is rebuilt, since amendment 8; an outline the file cuts into edges at other places (one curve round an airfoil's nose) is proved by runs of edges, since amendment 9; a chord fitted by least squares is stated round where the file cannot tell it from the round one, since amendment 10; a support or an edge load along a whole stretch of outline the drawing cuts at other places is carried onto the drawing's edges there, since amendment 11; a tab set in from its sheet's edge with bend reliefs beside its ends, as a CAD program draws one, is drawn and rebuilt by its inset and its reliefs' width and depth, since amendment 12; a tab's reliefs may be round-ended, drawn and rebuilt so, since amendment 13; a NACA airfoil's digits are rebuilt as three sizes in percent of its chord, so a sentence changes them, since amendment 14; walls standing on each other (tees) are drawn as a profile's section of several polylines and rebuilt as one section swept along the part, each place in it a size, since amendment 15; a section's walls may have holes, placed along the part and across each wall, since amendment 16; a wall drawn in two pieces where a wall stands between them (an I beam drawn for meshing, its flanges split at the web) is drawn and rebuilt as one section, since amendment 17; walls closing round a cell (a box beam, a box with webs inside it) are drawn as a closed section and rebuilt so, since amendment 18; a solid of flat walls meeting sharp (a machined or welded T, I, angle, channel or box) is read at its walls' mid-surfaces drawn sharp and rebuilt so, since amendment 19; a cross (a blade crossing a skin, each whole or in two pieces where they cross) is drawn and rebuilt as a skin and a blade crossing it, since amendment 20; a wall stopping short of the part's ends (a stiffener running out) is drawn and rebuilt as a branch along part of the length, where it starts and ends a size, since amendment 21; a solid cross (a blade through a skin, in one solid) is read at its four pieces' mid-surfaces, as a surface model drawn in four pieces, and rebuilt so, since amendment 22; holes on an airfoil's camber line and notches in its surfaces are rebuilt as placed from those lines, since amendment 23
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

## Amendment 1, 2026-12-11 (taking the sizes moves the part onto the drawing that proved it, with what was set up on the file)

**Context.** A part matched to a design (ADR-0215) or rebuilt from its file (this record) keeps the customer's file as its shape once
its sizes are taken. Its walls, edges and holes are named by the file's ids, and the file lies wherever the customer's CAD program put
it. So a setup made on it after the sizes are taken cannot be carried when a size changes (`main._same_names` refuses it), and the size
study (ADR-0224, PR #663) holds a part's map to its description's own drawing (`names_agree`) and refuses it too. The match proves the
drawing is the file's part within 0.01 mm with a motion that lays the file in the description's axes, and `same_part` already pairs
every wall, edge and hole of one with the other's to prove it.

**Options.** (1) Keep the file and refuse a setup carry, as before: the size study and every later change of size fail on a part set up
after its sizes were taken. (2) Draw the description where the file lies, by a placement added to the v2 description: every drawing of
it would lie turned in space, and `replace_setup` carries a point by its wall's box along the part's axes, which a turned wall does not
keep. (3) When the sizes are taken, move the part onto the description's own drawing, in the description's axes, and carry what was set
up on the file onto it by the proof's pairing and the motion. Chosen: (3). A model that is a drawing of its description is what every
later step already works on.

**Decision.** `part_recipe.paired_parts` answers the pairing `same_part` makes (the same matching; `same_part` itself is unchanged).
`part_onto.setup_onto_drawing` carries a setup stated on the file onto the drawing:
- walls, edges and holes by that pairing;
- points moved by the motion and laid on a flat wall's mid-surface, within the proof's tolerance, half a solid file's wall thickness
  and a micrometre;
- directions (forces, moments, accelerations, set movements, zero degrees, the way a pressure acts or varies) turned by the rotation,
  and a varying pressure's places shifted with it;
- held freedoms, a symmetry plane's normal and a piece's box renamed to the drawing's axes where the rotation lays each axis on an
  axis, and listed as not carried where it does not;
- `pushes_on` swapped where the drawing's wall faces the other way, and a region of such a wall listed as not carried, since its plies
  are listed from side A.

A mirror image carries nothing. `studio_tool.py part-resize` takes `held` {`part_map`, `motion`}: the setup goes onto the drawing at the
description's own sizes, then to the new sizes, and the sizes may be none. The match answers its `motion` (`PartMatch.motion`, for a
library match and a rebuild alike). `POST /v1/part-redrawings` takes `motion`, with `sizes` then allowed to be empty. On the page,
"Use these named sizes" asks that redraw with no size changed. It opens the drawing as the model's file, keeps it as the project's
file, and says in the chat what could not be carried. A model not kept yet, a match with no motion, or a redraw that fails leaves the
part its own file, as before.

**Evidence.** `cd fea && uv run pytest tests/test_part_onto.py` gave 3 passed:
- a solid plate turned 37 degrees about a slanting axis: every item is carried but a held support, whose freedoms name the file's
  axes; the probe and point force stay on the hole's rim, on the mid-surface; the setup then follows a width change with nothing lost;
- a plate lying along the file's x: the held freedoms are renamed;
- the tool moves a part onto its drawing, with and without a size change.

`cd api && uv run pytest tests/test_part_match_api.py -k taking` gave 2 passed: a library match and a rebuild, each taken with a
setup and then made wider, the setup ready on both drawings. The page's browser test "taking a rebuilt part's sizes moves the model
onto the drawing" passes. Related tests: `test_part_replace`, `test_part_fit` and `test_part_rebuild` gave 71 passed; `test_part_recipe`
gave 100 passed. The customer's own file is replaced in the project by its drawing once the sizes are taken, as it already was at
the first change of size.

## Amendment 2, 2026-12-11 (rounded corners are a size: drawn by the description, read from a file)

**Context.** Most flat parts a CAD program sends have rounded corners: a plate's outside corners, an L's inside fillet, a window's
corners. The drawing contract (ADR-0213) drew straight edges, circles and airfoils only, so the rebuild said "rounded corners or arcs"
and offered no sizes for such a part (the plan's next piece after D1). A part map reads each rounded corner as an arc between two
lines that runs on from both (`loops`, above).

**Options.**
1. Fillet the corners after drawing, by the kernel's fillet of a face's vertex. Rejected: the description would hold a radius the
   drawing's own arithmetic cannot check (area, the points its curves pass through), and the kernel's fillet of a surface's vertex
   is not offered for every corner of every outline.
2. A new outline kind, `rounded_polygon`. Rejected: a rectangle rounded alike would leave the rectangle and its two sizes, and every
   reader of a rectangle (door 1's fit, the setup's box) would need the new kind.
3. **Chosen:** an optional radius on the outlines and cutouts that have corners. A rectangle's `corner_radius_mm` rounds its four
   corners alike; a polygon's `corner_radii_mm` lists one radius a corner, 0 where it is sharp; a rectangle or polygon cutout takes
   the same. The arc is drawn tangent to both sides, so a corner whose sides turn in (outside) is cut and one whose sides turn out
   (inside) is filled.

**Decision.**
- The contract (`part_recipe`): each side keeps a straight part at least 1 µm long between its corners' arcs; a rounded corner whose
  sides run straight on, or arcs that cross the outline's other sides, are refused in a sentence. The drawing's arithmetic holds the
  rounding: the area less r² (tan(a/2) − a/2) at each outside corner turning by a, plus it at each inside one; the curves pass through
  each arc's ends and middle. A side keeps its name, `side.k`; the arc of corner k is the edge `corner.k` (a notch's `notch:corner.k`).
  A rectangle's box is its corners'; a rounded polygon's is reached by its arcs.
- The rebuild (`part_rebuild`): an arc between two lines that runs on from both (within 0.1 degrees) is a rounded corner, its corner
  where the two sides would meet, as a drawing dimensions it. A rectangle rounded alike stays a rectangle with `corner_radius_mm`.
  Otherwise the outline is a polygon: an outside corner's radius is `corner_radius_mm`, an inside one's `inside_corner_radius_mm`,
  one size for the corners rounded alike, and a letter each (`corner_a_radius_mm`, ...) where corners of one kind have several radii,
  in the order met going round the outline from its corner nearest the origin. A cutout's corners rounded alike are
  `<family>_corner_radius_mm`; a cutout rounded to several radii is said not to be rebuilt yet. A side the file cuts in two and a
  circle it writes as several arcs are read as one. The proof is unchanged: drawn again within 0.01 mm, or not offered.
- The words: `rebuilt_part.size_role` and the page's `sizeRole` say each new name ("the radius of the part's rounded corners", "the
  radius of the rounded corners of the cutout", ...), held to one fixture. Three questions join the part-start bank.

**Evidence.** `cd fea && uv run pytest tests/test_part_recipe.py` gave 109 passed: a rounded plate with a rounded window and a rounded
L with a notch are drawn with the areas the arithmetic above gives (to 1e-5 mm²), each arc an edge of its length; seven refusals say
why. `tests/test_part_rebuild.py` gave 23 passed: a solid plate rounded to 12 mm with a window rounded to 4 mm, an L filleted 8 mm
outside and 5 mm inside, and a plate with two radii, each made by Gmsh's own fillet as a CAD program would, turned in space, rebuilt
and drawn again within 0.01 mm. All part tests together (map, fit, recipe, replace, rebuild, onto, library designs, drawn part) gave
324 passed. `cd api && uv run pytest tests/test_rebuilt_part.py` gave 28 passed. Real-model check of the three new bank questions: not
yet run (asked at the merge desk, within the daily cap).

## Amendment 3, 2026-12-11 (an outline of curves is named as the NACA four-digit airfoil that draws it)

**Context.** The plan's piece D names curved outlines from the airfoil shelf ([ADR-0218](ADR-0218-the-airfoil-shelf-holds-named-airfoils-as-reviewed-files-each-proved-against-its-name-found-by-name-and-by-the-one-search-and-never-guesses-one-it-does-not-hold.md)).
Until now a rib's outline, two curves and a trailing edge, stopped the rebuild ("curved edges ... today"). A drawn part's sheet can
already be a NACA four-digit airfoil by its digits and chord ([ADR-0213](ADR-0213-a-part-is-described-by-named-sizes-and-building-moves-and-every-drawing-is-read-back-by-the-part-reader-before-it-is-answered.md)),
drawn by the formula the shelf's twelve `naca4` entries name (their `points` are null). So a rib that is such an airfoil can be stated
by two things, its digits and its chord, and drawn again to prove it.

**Options.**
1. Fit only the shelf's twelve entries. Rejected: a NACA 2410 or 0010 is on no shelf yet is drawn by the same formula. Fitting the
   formula covers every four-digit airfoil, the shelf's among them, and the shelf still names those it holds (below).
2. State the outline as its traced points (a `points` airfoil). Rejected: some 60 numbers, none an engineer can name or change.
3. **Chosen:** fit the four-digit formula. The digits are estimated from the traced outline's largest thickness and camber and where
   the camber lies, each digit is tried one either side, and the nearest is kept when every traced point lies within 0.05 % of the
   chord of it. The chord is the one size, `chord_mm`; the digits are stated in the description and are not a size.

**Decision.**
- The rebuild (`part_rebuild._airfoil`): an outline of curves with no arc and at most one straight piece is read as an airfoil. Its
  trailing edge is that straight piece (open) or the one place its pieces meet at 30 degrees or more (closed); its nose is the point
  farthest from the trailing edge's middle. The chord runs from the nose, tilted as the formula's own trailing edge lies (where the
  airfoil is cambered its middle is not on the chord), found in turn with the digits. Both faces are tried, and the axes turn so that
  the camber lies toward +y (half a turn about x when the file lies the other face up). The description's axes: origin at the nose,
  x along the chord, y toward the upper surface. A note says the outline ("Its outline is the NACA 0012 airfoil, 450 mm chord, as the
  four-digit formula draws it."), and the API adds the shelf's own sentence when the shelf holds those digits. An outline of curves
  that is no four-digit airfoil says so and names the nearest ("the nearest, NACA dddd, lies X mm from it"). The proof is unchanged.
- The words: `chord_mm` is "the chord of the part's airfoil outline, from its nose to its trailing edge (x)". Where a part names its
  chord, x and y are said along and across the chord, a place from the nose and from the chord line (`rebuilt_part.size_role`, the
  page's `sizeRole`, one fixture), and the page names those axes. Three questions join the part-start bank (count 40).
- Not yet: changing the digits by a sentence; other families (five-digit, the private store's coordinate entries).
- A limit found: the product draws a four-digit airfoil as the height of each surface at chord stations 0 to 1 (`Airfoil._naca_surface`,
  as the wing's file does). The textbook construction lays each surface off normal to the camber line, so a cambered section reaches
  ahead of the nose and past the trailing edge by up to y_t sin(theta), about 0.05 % of the chord at the nose of a NACA 4415. A
  customer's cambered rib drawn the textbook way is named right (NACA 2412, 300 mm) but our drawing of it is 0.05 mm short, so it is not
  offered: the proof says why. Symmetric sections are the same both ways. Drawing by the textbook construction is a geometry change for
  its own slice.

**Evidence.** `cd fea && uv run pytest tests/test_part_rebuild.py` gave 27 passed: the library rib rebuilt as NACA 0012, 450 mm, with
its two rows of holes placed from the nose; NACA 2412 at 300 mm turned anywhere, 4415 at 1000 mm the other face up, and a 2 mm solid
0009 at 160 mm with a drilled hole, each rebuilt and drawn again within 0.01 mm; an airfoil of stated points that is no four-digit
airfoil says why. All part tests together gave 328 passed. `cd api && uv run pytest tests/test_part_match_api.py` gave 15 passed: the
real tool rebuilds a cambered rib with the shelf's sentence, and refuses a curved outline that is no NACA airfoil. A NACA 4415 at
1000 mm drawn the textbook way (a scratch file, not a test): named NACA 4415, 1000 mm; not offered, its area 0.04 % off ours. Real-model
check of the three new bank questions: not yet run (asked at the merge desk, within the daily cap).

## Amendment 4, 2026-12-11 (flat walls joined edge to edge are a sheet and the flanges on it)

**Context.** The plan's piece D covers bent sheets after flat panels and ribs. A bracket, a channel, a Z or a hat section is several flat
walls joined at their edges, and the rebuild stopped at "this part has 2 walls". A drawn part already states such parts: a `flange`
stands on a straight edge of a sheet or of another flange, by its height and its angle from that wall
([ADR-0213](ADR-0213-a-part-is-described-by-named-sizes-and-building-moves-and-every-drawing-is-read-back-by-the-part-reader-before-it-is-answered.md)
amendment 1).

**Options.**
1. A `profile` (a section swept along a length) for every part of joined walls. Rejected: it states only parts whose walls all run the
   whole length, with no holes and no flange on a flange's end, and a bracket's base with its holes is not one.
2. **Chosen:** a `sheet` and `flange` moves. The wall at the middle of the tree of joins is the sheet (fewest joins to the farthest
   wall, then most holes, then largest), drawn as any flat wall is today; every other wall is a flange on the wall it is joined to
   nearer the sheet. A channel, a Z and a hat are a web and its flanges this way too.

**Decision.**
- The rebuild (`part_rebuild._walls`, `_flanges`): a file of surfaces whose flat walls are joined only at corners, as a tree. Each
  flange is a rectangle along the whole straight side it stands on: its height from that side and its angle from that wall's plane,
  turned toward that wall's side A or away from it, are found as the description draws a flange. Flanges of one height and angle are
  one family that shares two sizes: `flange_height_mm` and `flange_angle_degrees` for one flange, `flanges_height_mm` and
  `flanges_angle_degrees` where several share them, with a letter each where there are several families, in the order they are built.
  The point that names the side a flange stands on is written as the sum of the sizes that place that side, so the flange follows
  its side when a size changes. The proof is unchanged.
- Said, never guessed: a solid of several walls (a bent sheet's bends are curved walls, and its walls do not meet at their
  mid-surfaces); walls that close round (a tube, a box); walls laid on each other or apart; a flange with holes (a drawn flange takes
  no cutout); a flange along part of a side; a wall that is no rectangle square to its side.
- The words: the flange names are said in the API and on the page from one fixture; where a part has flanges its width and length are
  "the base wall's", and the page names its axes "x across its base wall, y along it, z square to it". Three questions join the
  part-start bank (count 43).
- Next: a solid bent sheet, its walls carried to their mid-surfaces and its bends' radius a size, which the description does not draw
  yet.

**Evidence.** `cd fea && uv run pytest tests/test_part_rebuild.py` gave 31 passed. An L-shaped base with three holes, a lip bent
75 degrees, a tab bent 110 degrees the other way and a tip square on the lip was sent as surfaces turned anywhere, both faces up,
then rebuilt and drawn again within 0.01 mm. It still draws as four walls and three joins with its length 30 mm longer. The library's
channel and hat, turned anywhere, are a web and flanges of one height sharing one size. A flange with a hole, a flange along part of
a side and a solid bent L each say why they are not rebuilt. All part tests together gave 332 passed. `cd api && uv run pytest`
(rebuilt part, part-start bank, specialists, part start, part plans, planner kinds, part match, design library/find, tool list) gave
336 passed, 2 skipped. Real-model check of the three new bank questions: not yet run (asked at the merge desk, within the daily cap).

## Amendment 5, 2026-12-11 (a bent sheet is the part drawn sharp and its bends' radius)

**Context.** Amendment 4 rebuilt flat walls joined at sharp corners, which is how surfaces are often drawn, but a formed bracket or
channel sent as a solid has round bends: curved walls between its flat walls, which then do not meet at their mid-surfaces, and the
rebuild said "a solid of several walls is not read". The description could not draw a bend either: a `flange` met its wall at a sharp
corner only.

**Options.**
1. Name a bent part by its outside sizes and inside radius, as sheet-metal drawings often do. Rejected: the part reader and the
   shell model work at the mid-surface, and outside sizes change with the thickness, so one thickness change would move every size.
2. Make each bend a move of its own between two flanges. Rejected: a bend never stands alone, and the flange's height and angle would
   then no longer be the sizes an engineer names.
3. **Chosen:** a flange takes an optional `bend_radius_mm`, the bend's radius at the middle of the wall's thickness, and every other
   size stays that of the part drawn sharp (the walls' planes meeting at the edge named). The rebuild folds each bend back into that
   sharp corner and keeps its radius as a size.

**Decision.**
- The description (`part_recipe`): a bent flange is drawn as the part drawn sharp, then each flat is taken back from the sharp line
  by the setback R tan(angle/2) and a round bend (`<flange>.bend`) joins the two smoothly, its area R times the turn in radians times its length. A bend is
  refused, with words, where it would take back more than a flat is high or long, where it stands on a side whose corners are rounded,
  where it shortens a side another flange stands on, where the sides beside it are not square to it, and where a cutout lies on it.
- The rebuild (`part_rebuild._sharpened`): a solid is first carried to its mid-surfaces (`part_recipe.as_mid_surface`, now with its
  bends: each a cylinder of one thickness tangent to two flat walls); then each bend between two flat walls, round and tangent to both
  along their whole edges, is folded into the corner where their planes meet and its radius kept. Amendment 4's sheet and flanges
  follow. The radii are `bend_radius_mm` where all bends share one, else `bend_a_radius_mm`, `bend_b_radius_mm`, ... in the order
  the flanges are built. The notes say the radius is taken at the middle of the wall's thickness, half the thickness more than inside
  the bend. The proof is unchanged: the description drawn again must be the file's part within 0.01 mm.
- Said, never guessed: a solid whose walls meet at sharp corners (welded or machined), a bend that is not round, not of one
  thickness or not tangent to both its walls along their whole edges.
- The words: the API and the page say the bend names from the one fixture; three questions join the part-start bank (count 46).

**Evidence.** `cd fea && uv run pytest tests/test_part_map.py tests/test_part_fit.py tests/test_part_recipe.py
tests/test_part_replace.py tests/test_part_rebuild.py tests/test_part_onto.py tests/test_part_design.py tests/test_drawn_part.py`
gave 376 passed. A drawn bent L read back as the same part as a solid bent L at its mid-surface. Solid parts rebuilt and drawn again
within 0.01 mm, plain and turned: an L (59 by 80 mm, flange 39 mm at 90 degrees, bend 4 mm); a lipped channel (bend 3 mm); a Z with
two radii (4 and 2.5 mm); a hat whose sides lean 71.57 degrees (bend 5 mm). Each was drawn again at a larger radius. A lipped
channel drawn as bent surfaces rebuilds as the description it was drawn from. A welded L says why. `cd api && uv run pytest`
(rebuilt part, part-start bank, specialists, part start, planner kinds, part match, design library, part planner) gave 523 passed and
1 failed: a planner test that fails only after `tests/test_specialists.py` in the same process, on the branch below too. `npm test`
gave 0 failed. Real-model check of the three new bank questions: not yet run (asked at the merge desk, within the daily cap).

## Amendment 6, 2026-12-11 (a flange's holes are placed along it and up it)

**Context.** An angle bracket almost always has holes in both legs, and a channel often has them in its sides. Amendment 4 refused
any flange with holes ("a flange's holes are not drawn yet"), so the most common bracket got no sizes. The description could not
draw a cutout in a flange either: a cutout went only `in` a sheet, placed at the part's x and y.

**Options.**
1. Place a flange's holes at the part's x, y and z. Rejected: on a flange leaning at an angle, a place is the angle's sine and cosine
   times a size, which no named size states, so its numbers could not all be sizes.
2. **Chosen:** each flange has its own axes, as a sheet has x and y. u runs along the edge the flange stands on, from the end that edge
   runs from toward +z, else +y, else +x (the rule that names a wall's side A). v runs up the flange from that edge, measured from
   where the walls would meet drawn sharp. A hole centred on a flange is then half its edge's length or half its height, which are
   sizes.

**Decision.**
- The description (`part_recipe`): a `cutout` may be `in` a flange before it, its `at_mm` and its shape in the flange's u and v. A
  cutout in a flange is a hole, wholly inside its flat and clear of its edges and its bends. One that crosses an edge, lies outside,
  lies on a bend (its own or that of a flange standing on it) or meets another cutout is refused with words. The tool is laid onto
  the flange by turns and a move only, which the kernel makes exactly (a general linear map redraws a circle as a spline).
- The rebuild (`part_rebuild._standing`, `_families`, `_cutouts`): each flange's holes are read in its own axes and placed by
  `<family>_along_mm` and `<family>_up_mm`. A family of holes is one shape whatever wall each is in, so a bracket's 8 mm holes share
  one `hole_diameter_mm`. A family's groups on each wall are its rows there, numbered across the part. Rows, grids, shared steps and
  centred places work as on the base: up is half the flange's height, and along is half its edge where one size is that edge's length.
- Found and fixed: the description's own slot is drawn a quarter of a circle at a time, and the rebuild read only a slot whose ends are
  one arc each, so a slot drawn by the description was not rebuilt. Arcs of one centre and radius in a row, and sides that run on, are
  now read as one (`_merged`).
- The words: `along_mm`, `up_mm`, `pitch_along_mm`, `pitch_up_mm`, `row_pitch_along_mm` and `row_pitch_up_mm` are said in the API and
  on the page from the one fixture. Where a part has flanges, a cutout's width and height are said for the base wall and for a flange
  alike. The planner's `WORDS` say how a flange's holes are placed. Three questions join the part-start bank (count 49).

**Evidence.** `cd fea && uv run pytest tests/test_part_recipe.py tests/test_part_rebuild.py`: the new tests pass. They cover:
- a hole and a row of slots in a sharp flange, in a flange leaning 60 degrees away, and in a flange on a side along y, each read
  back where its u and v place it;
- holes in a bent flange and in the lip bent on it, placed from the edges drawn sharp;
- five refusals, each with its words;
- an L bracket with holes in both legs and a slot, rebuilt and drawn again within 0.01 mm: as surfaces with either face up, and bent
  3 mm;
- a solid L of 2 mm sheet bent 4 mm, drilled through both legs, rebuilt at its mid-surface and proved.

All part tests (map, fit, recipe, replace, rebuild, onto, design, drawn part): 389 passed. `cd api && uv run pytest` (rebuilt part,
part-start bank, part start, planner kinds, part match, design library, part planner, specialists): 532 passed. `npm test`: 0 failed.
Real-model check of the three new bank questions: not yet run (asked at the merge desk, within the daily cap).

## Amendment 7, 2026-12-11 (a flange along part of a side, a tab, by its length and where its middle is)

**Context.** Sheet-metal parts often carry tabs: a flange bent up along only part of one side. Amendment 4 drew a flange only along a
whole side, and the rebuild refused any wall standing on part of a side ("a flange is drawn along a whole side today"), so a plate with
a mounting tab got no sizes. Two faults stood in the way of reading one bent: the rebuild took the straight edge nearest a bend as its
seam, and on a sheet beside a tab that is the sheet's own edge beyond the tab; and the reading of a solid at its mid-surface
(`as_mid_surface`) made the same choice.

**Options.**
1. Draw a tab as a whole flange on a sheet whose outline has a corner at each end of it. Rejected: the sheet's outline would then be
   a polygon of step sizes, and the tab's length would be the difference of two of them, which is not a size an engineer names.
2. **Chosen:** a flange may state `length_mm` and `along_mm`: its length along the edge, and where its middle is along it, from the
   end its holes' u runs from (amendment 6). The tab keeps its own sizes, and centred or at an end it stays so when the side changes.

**Decision.**
- The description (`part_recipe`): `length_mm` and `along_mm` together, or neither (the whole edge). A tab stands within its edge,
  running to an end of it or stopping at least `SMALLEST_MM` short. Bent, its sheet's flat is notched under it as deep as the bend
  takes back, from where the walls would meet drawn sharp; beside it the sheet reaches that line (a relief of no width). Where it runs
  to a corner, that corner moves in, as for a whole side. Flanges on one side stand apart; none stands on the part of a side a bend
  shortens. A bend along part of a side stands on a sheet; on a flange it is refused with words. A cutout in the notch's strip is
  refused as on any bend.
- The rebuild (`part_rebuild`): the wall each wall stands on is the one whose side it shares only part of (`_part_of_side`), so a tab
  never becomes the base; walls that meet along part of a side of each are refused with words. A bend's seam is the straight edge
  beside the bend's middle (`_seam`, and `line_of` in `as_mid_surface`); folding it sharp removes the notch's sides. A tab's family
  is flanges of one height, angle and length (`flange_length_mm`). Its middle is half the side where centred, half its own length at
  the start of the side, the side less half its length at the end, else `flange_along_mm` (`flanges_along_mm`, `flanges_along_2_mm`,
  ... in a family of several). A hole centred along a tab is half the tab's length.
- A solid sheet-metal tab drawn with reliefs (a slot each side, cut past the bend) is read at its mid-surface as a sheet whose outline
  runs round the reliefs: a polygon of step sizes, the tab a flange on its side between them. Naming reliefs as reliefs is left for
  later.
- The words: `flange_length_mm` and `flange_along_mm` (with letters and numbers as above) are said in the API and on the page from the
  one fixture. Three questions join the part-start bank (count 52).

**Evidence.** `cd fea && uv run pytest tests/test_part_recipe.py tests/test_part_rebuild.py`: the new tests pass. They cover:
- a sharp tab placed off the middle with a hole from its own end, two tabs on one side and one on the next, read back where placed;
- a bent tab notching its sheet 40 by 3 mm, one at the end of its side moving the corner, and two tabs with a whole bent flange;
- nine refusals, each with its words;
- a tab on the middle of a side read from surfaces; an off-centre tab, a bent tab at the end of its side, and two tabs with a hole,
  each with either face up, rebuilt and drawn again within 0.01 mm;
- a rebuilt part's tabs staying at the start of the side, centred and on their side when the side and the tabs' length change;
- a solid tab of 2 mm sheet bent 4 mm with 1 mm reliefs, rebuilt at its mid-surface and proved.

All part tests (map, fit, recipe, replace, rebuild, onto, design, drawn part): 409 passed. `cd api && uv run pytest` (rebuilt part,
part-start bank, part start, planner kinds, part match, design library, part planner, specialists): 540 passed. `npm test`: 0 failed.
Real-model check of the three new bank questions: not yet run (asked at the merge desk, within the daily cap).

## Amendment 8, 2026-12-11 (a NACA airfoil is drawn as its definition draws it, and a customer's cambered rib is rebuilt from it)

**Context.** Amendment 3 recorded a limit: the product drew a four-digit NACA airfoil as each surface's height at chord stations 0 to
1 (`Airfoil._naca_surface`), while the definition lays each point off from the camber line square to it, so a cambered section
reaches ahead of its nose and its upper surface past the end of its chord (y_t sin(theta): 0.047 % of the chord at the nose of a NACA
4415, 0.021 % at its trailing edge). A customer's rib drawn the textbook way was named right, but our drawing of it was short, and the
rebuild placed the chord from the point farthest from the trailing edge, which on such a rib is not the nose: a NACA 4415 rib of
1000 mm chord rebuilt with its hole 0.01 mm high and was not offered.

**Options.**
1. Keep the heights and widen the proof's tolerance near the nose. Rejected: the proof would pass parts that differ.
2. **Chosen:** draw the definition's points, and fit the formula's own outline to the file.

**Decision.**
- The engine: `Airfoil.outline_points(stations)` gives each surface's points laid off square to the camber line (an airfoil of points
  gives its heights), and `camber_height(x)` the camber line. `surface_heights` is unchanged, and so are the wing's calculation and its
  file, which read and draw heights at chord stations 0 to 1 (the same curve inside them).
- The description (`part_recipe`): a NACA outline is drawn through `AIRFOIL_POINTS` (61) such points a surface as one spline round the
  nose, cut at the nose so each surface stays a curve of its own (two splines each held square to the camber line at the nose, tried
  first, ran up to 0.66 mm off a 1000 mm NACA 4415 there). The open trailing edge is the line between the surfaces' ends, square to the camber line; edges are
  named upper or lower by the camber line, and a wall's box is its points'. A NACA 4415 of 1000 mm reads 103 008.72 mm2 against the
  definition's 103 008.70 mm2.
- The rebuild (`part_rebuild._airfoil`): the formula's airfoil, drawn as its definition draws it (`_naca_line`, 1001 stations a
  surface), has the middle of its trailing edge on its chord at its end. That middle is laid on the file's; the chord's length and way
  are found by least squares on the distance of every traced point from the formula's outline, for the digits near those the points'
  thickness and camber suggest (`_naca_digits`), either way up. Where the file's curves meet within the formula's share of the chord of
  the nose found, the chord runs from that point (a file drawn through the definition's points has one there), so the chord is read
  exactly. The nearest airfoil within `AIRFOIL_SHARE` names the outline, as before.
- The reader's two faults this found are ADR-0167 amendment 7: a face bounded by a long spline is integrated along its curves, and a
  curved outline's box is its own wherever the file lies.
- Not yet: a rib whose outline is one spline round the nose, uncut, is named right but not offered: the proof compares its 2 edges with
  our drawing's 3. The wing's file still draws heights. Three questions join the part-start bank (count 55).

**Evidence.** `engine/tests/test_wing.py::test_a_naca_outline_is_laid_off_square_to_its_camber_line_as_its_definition_draws_it`; `fea/tests/test_part_recipe.py::test_a_naca_airfoil_is_drawn_as_its_definition_lays_it_off_square_to_its_camber_line` (NACA 4415 of 1000 mm from x = -0.443 to 1000.208 mm, 2412 of 300 mm to 300.025 mm, 0012 of 450 mm to 450 mm, each area within 0.05 mm2 of the definition's); `fea/tests/test_part_rebuild.py::test_a_cambered_rib_drawn_the_textbook_way_is_rebuilt_as_its_digits_and_proved` (a 4415 of 1000 mm through 81 points a surface as two splines, a 2412 of 300 mm through 35 as one spline cut at the nose, turned over, and a 6409 of 500 mm through 101, a 2 mm solid, turned over; each with a hole on its camber line, rebuilt as its digits and chord and proved). Files drawn by hand the same ways, turned in the plane and over, as sheets and solids (4415, 2412 and 6409 at 300 to 1000 mm, 35 to 81 points) were all rebuilt and proved; one uncut spline round the nose was named and not offered, as stated. Local runs: fea part set 522 of 523 passed (the one, ADR-0167 amendment 7's rib fill, fixed and passing); the API set (rebuilt part, part start and its bank, planner kinds, part match, design library, part planner, specialists, part tools, part designs) 569 passed, and the design find and library again with the rib's corrected fill 68 passed, 2 skipped; the page's tests 1107 passed, 0 failed.

## Amendment 9, 2026-12-11 (an outline cut into edges at other places is the same outline; within the plan the founder asked to deploy)

**Context.** Amendment 8 left a limit: a rib whose outline is one spline round its nose, as many CAD programs draw a section through
its points, was named right but not offered. Its map has 2 edges (the curve and the trailing edge) where our drawing, cut at the
nose, has 3 (upper, lower, trailing), and the proof (`same_part`) matches edges one by one, by centre and length. A file may cut an
outline elsewhere too: a straight side in two pieces where another face met it, a spline in several.

**Options.**
1. Draw the airfoil uncut when the file is: a choice in the description that says how a file drew its curve, not what the part is,
   and only this one case; our edge names upper and lower are lost.
2. Compare outlines by sampled points (the largest distance between them): the map states a curve by 33 points, too few to hold
   0.01 mm along a 1000 mm chord.
3. **Chosen:** match edges one by one as before; then take the edges left on each side in runs that follow one another round the
   wall's outline (its outer loop, amendment 6 of ADR-0167) and match a run to a run as an edge is matched, by the centre of its
   length and its length, within the tolerance. One run of each pair has more than one edge, or the two would have matched before.

**Decision.** `part_recipe._compared` matches the edges left over by `_runs_matched` (runs from `_edge_runs`). Matched runs are no
difference; the edge count is a difference only when an edge is still left. `paired_parts` answers them as `edge_runs`
{(b wall, b edges): (a wall, a edges)}. A setup along an edge of such a run is not carried onto the drawing yet: `part_onto` lists it,
saying the drawing cuts that edge at other places (a support along half of the curve cannot be said along our upper edge, nor along
one of our edges what was set along the whole curve). The reader's fault this found (a solid wall's edge along a spline took the
kernel's centre of its side face, 0.49 mm off for a 600 mm rib) is ADR-0167 amendment 8. A one-curve file's chord is read by least
squares alone, so it is stated to a tenth of a micrometre as found (600.0005 mm for a 600 mm rib), not rounded.

**Evidence.** `fea/tests/test_part_rebuild.py::test_a_cambered_rib_drawn_the_textbook_way_is_rebuilt_as_its_digits_and_proved` gains a NACA 4415 of 1000 mm through 81 points a surface as one uncut spline, and the same of 600 mm through 61 points as a 3 mm solid turned over: both rebuilt and proved. `fea/tests/test_part_recipe.py::test_an_outline_cut_into_edges_at_other_places_is_the_same_outline_and_its_runs_are_paired`: a plate whose file cuts a side in two (45 and 75 mm) is the plate drawn whole, either way round, with one run paired; the same side bent 0.5 mm is not. `test_same_part_compares_each_edge_so_notches_moved_to_other_sides_are_a_difference` still finds the moved notches. `fea/tests/test_part_onto.py::test_an_edge_the_drawing_cuts_at_other_places_is_listed_as_not_carried_and_the_rest_is_carried`. Measured on the 600 mm solid rib: the file's curve 1238.9685 mm long, centre (293.9166, 16.3090) mm; our upper and lower as a run 1238.9695 mm, (293.9168, 16.3090) mm. The fea part set: 527 passed.

## Amendment 10, 2026-12-11 (a fitted chord is made round where the file cannot tell it apart; within the plan the founder asked to deploy)

**Context.** Amendment 9 left a rib drawn as one curve round its nose with a chord read by least squares alone: 1000.0007 mm for a
1000 mm rib, 600.0005 mm for a 600 mm one, and the hole placed from that nose at 300.0007 mm and 180.0005 mm. The rebuild proved,
but the engineer is offered sizes nobody drew, and the next change ("chord 1200") starts from them. The fit is the nearest of all
chords, so it lands a hair off what the file was drawn at; nothing in the file tells the two apart.

**Options.**
1. State every size rounded to a hundredth of a millimetre: a size drawn in inches (3.175 mm) or to a micrometre would change, and the
   rounded part may no longer be the file's.
2. Leave the fit's chord: true to the fit, untidy for the engineer, and every place measured from the nose carries the hair.
3. **Chosen:** where no joint of the file's curves fixed the chord (amendment 8), try the round chord nearest the fit, coarsest
   first (a whole millimetre, a tenth, a hundredth); for each, find the chord's way again with that chord held, and take the first
   whose outline lies no more than `SAME_MM` (1 µm) farther from the traced points than the fit's. Else the fit's chord stands.
   The part drawn from it is then proved against the file as any other.

**Decision.** `part_rebuild._round_chord` (steps `ROUND_CHORD_MM`), called by `_airfoil` when the chord did not come from a nose
joint. Only the chord is made round: the hole and flange places follow from the nose it places; no other size is touched. A chord a
few micrometres off round is a different chord to the file and stays as fitted.

**Evidence.** `fea/tests/test_part_rebuild.py::test_a_fitted_chord_is_made_round_only_where_the_file_cannot_tell_it_from_the_round_one`:
a NACA 2412 drawn as one curve at 450 mm reads 450.0 (the fit 450.0001) and its hole 135.0; at 457.2 mm (18 in) it reads 457.2, not
457; at 300.004 mm it stays 300.0041 (within 1 µm of the drawn chord, not 300.0); each proved. `test_a_cambered_rib_drawn_the_textbook_way_is_rebuilt_as_its_digits_and_proved`
now asks the chord and the hole's x exactly as drawn in all five cases (1000.0 and 300.0, 600.0 and 180.0 for the one-curve ribs).
Also tried by hand (not in the tests): 123.4567 mm stays 123.4567; 76.2 mm (3 in) reads 76.2; 999.6 mm reads 999.6. The fea part set (13 files):
460 passed, the two wing solve tests among them once #675's map check was fixed (ADR-0167 amendment 7). API: 287 passed, 2 skipped.

## Amendment 11, 2026-12-11 (a setup along a whole stretch the drawing cuts at other places is carried; within the plan the founder asked to deploy)

**Context.** Amendment 9 proved a part whose file cuts its outline into edges at other places than our drawing does (one curve
round a rib's nose against our upper and lower edges; a straight side the file draws as two edges), and listed any setup along
such an edge as not carried. A rib held or loaded along its whole curved edge (fixed to a skin all round, a line load along it) is
an ordinary setup, and it was lost when the engineer took the sizes.

**Options.**
1. Carry a setup on one file edge onto the drawing edge nearest it: holds half the rib; wrong.
2. Cut the drawing's edges where the file's are (pieces, ADR-0187, with boxes): exact for a straight side, but a box round part of a
   curve can take in part of the other edge (a cambered rib's lower surface rises above its chord aft), and a support's list would
   name pieces the engineer never made.
3. **Chosen:** a support or an edge load whose list names every edge of the file's run is carried onto every edge of the drawing's
   run. The two runs are one stretch of outline (the proof matched their length and centre), a support holds every edge it lists,
   and an edge force or moment is a total spread evenly along its edges, so nothing changes. One that names only some of a run, and a
   piece or a finer mesh, which name one edge, are listed as not carried, each saying why.

**Decision.** `part_onto._Onto.along` answers the drawing's edges for a file edge given the whole list it is in; `pairs` (supports'
and edge loads' `on`) uses it, carries a run once and names no drawing edge twice. `_Onto.edge` (pieces, refine) lists an edge of a
run as before, now saying that a piece or a finer mesh names one edge.

**Evidence.** `fea/tests/test_part_onto.py::test_a_setup_along_the_whole_curve_the_drawing_cuts_at_its_nose_is_carried_onto_both_its_edges`:
a NACA 4415 rib of 600 mm drawn as one curve, simply supported and loaded with 600 N along that curve: both carried onto our upper and
lower edges (together the curve's length to 0.01 mm), the force's total unchanged and turned with the part; a finer mesh along the
curve listed; the trailing edge's clamp carried as before; the carried setup has no problem on the drawing.
`test_a_side_the_file_cuts_in_two_is_carried_whole_when_both_halves_are_named_and_listed_when_one_is`: a plate whose file draws a
side as 45 and 75 mm edges, clamped and loaded along both, is clamped and loaded along the drawing's one side; a clamp along the 45 mm
edge alone is listed ("part of that stretch"). The onto, replace, recipe and rebuild tests: 210 passed. API (part drawing, part match,
rebuilt part): 75 passed.

## Amendment 12, 2026-12-11 (a tab set in from its sheet's edge, with bend reliefs, as a CAD program draws it; within the plan the founder asked to deploy)

**Context.** A sheet-metal tab from a CAD program is not a flange on the sheet's edge. Its outside face is flush with that edge, so
at the mid-surface the walls meet half the thickness in from it and the sheet beside the tab reaches past that line; and a bend that
stops short of a corner has a relief cut beside each end of it, a narrow notch deeper than the bend, so the metal does not tear.
Amendment 7 read such a file, but as a polygon round the notches: a 61 x 160 mm sheet with a 2 mm tab came back as eight sizes
(`step_x1_mm` 1, `step_x2_mm` 7, `step_y1_mm` 39 ... `step_y4_mm` 121) that an engineer cannot change as a tab, and a tab made
longer left its reliefs where they were.

**Options.**
1. Keep the polygon: every size proved, none of them a tab's.
2. Tie the inset to the thickness (half of it): the rebuild reads mid-surfaces and the layup gives the thickness, so the sheet's
   outline would change when the plies do; and other CAD programs place a tab elsewhere ("bend outside", an offset).
3. **Chosen:** two named things on a tab on a sheet, each a size. `inset_mm`: the walls meet drawn sharp on the line that far in from
   the edge named, and the sheet is notched under the tab to that line and on by the bend's set back. `relief_width_mm` with
   `relief_depth_mm`: beside each end of the tab short of the side's end, a notch that wide along the edge and that deep into the
   sheet from where the walls meet, deeper than the bend takes back. A whole-edge flange, or a tab on a flange, takes neither.

**Decision.** `part_recipe` draws them (`Flange.inset_mm`, `relief_width_mm`, `relief_depth_mm`; `_cut_back` notches the sheet).
`part_rebuild._set_in` reads them from the sheet's outline beside each end of a tab on the base: a step out to the edge running on
(set in), or a notch back from where the walls meet, along the edge and out past that line to the edge running on (a relief, and the
inset where it steps out past the line); a tab run to a corner says nothing at that end. Both ends must agree; then the outline is
read as the edge the tab stands in from, and the sizes are `tab_inset_mm`, `relief_width_mm` and `relief_depth_mm` (letters where
tabs differ, in the order the flanges are built). A sheet notched any other way keeps its own corners, and a part the reading leaves
unread is read again as before this amendment, so no part read before is lost. The API and the page say each size in words.

**Evidence.** `fea/tests/test_part_rebuild.py::test_a_solid_tab_bent_with_reliefs_is_rebuilt_set_in_from_its_sheets_edge_with_its_reliefs_named`:
the 2 mm CAD tab is a 61 x 160 mm rectangle with a tab 80 long, set in 1 mm (the note says: half the thickness, its outside face
flush), reliefs 1 mm wide and 6 mm deep, bend 4 mm, proved; drawn again with deeper reliefs and a longer tab. Round trips, either face
up, of sharp and bent tabs, set in and relieved alone or together, a tab run to the end of its side, and two tabs that differ
(`tab_inset_a_mm`, `relief_b_depth_mm`): all proved with no `step_` size. A sheet stepped 1 mm beside one end of a tab and 2 mm
beside the other stays a proved polygon. `fea/tests/test_part_recipe.py`: the drawn outline point by point, areas, and nine
refusals. The fea part tests: 325 passed. API (rebuilt part, part start and its bank, part match, plans, designs, orchestrator,
report, verification, draft, joint and planner kinds): 470 passed. One question joins
`tests/assistant-questions/part-start.json` (56): "Make the bend reliefs 8 mm deep."; its real-model check is owed.

## Amendment 13, 2026-12-11 (round-ended bend reliefs; a half circle's edge read at the mid-surface where it lies; within the plan the founder asked to deploy)

**Context.** Amendment 12 drew and read a bend relief as a square notch. CAD programs also cut it with a round end: Onshape offers
"Obround" reliefs and Fusion a "Round" relief shape (Onshape help, Sheet Metal Bend Relief; Autodesk Fusion help, sheet metal rules
reference; read through a search on 2026-12-11; which shape each program uses by default is UNVERIFIED). Such a file read as amendment
12 left the sheet a polygon with arcs, which is refused ("arcs that are not rounded corners between straight sides"), so the part
lost its sizes. Building the reading showed two faults of the readers under it. (1) `part_recipe._loop_edges`, which gives a solid's
mid-surface its edges, found an arc's middle along the way from the arc's centre to the middle of its chord; a half circle's chord
runs through its centre, and the map rounds its points, so that way was rounding noise and the edge's centre could fall on any side
of the arc's centre (0.23 mm across the thickness on a turned file), and the proof failed. (2) `part_recipe._edge_runs` (amendment 9)
skipped a piece of an outline that names no edge (a solid's mid-surface along a bend), so the edges either side of it were taken as
one run; and the bend's sharpening (`part_rebuild._carry_out`) refused a relief whose round starts where the bend ends, the arc
then running into the bend's edge with no straight side between.

**Options.**
1. Leave round reliefs to the polygon: refused, as above.
2. Read a round end as a square notch as deep as the round's bottom: the drawing is then another part, and the proof would refuse
   it.
3. **Chosen:** a tab's reliefs take `relief_shape`: "rectangle" (the default, amendment 12) or "obround", a notch whose end is a
   half circle as wide as it, `relief_depth_mm` to the bottom of the round. The round starts where the bend ends or past it, and,
   on a tab with no bend, its straight sides reach past where the walls meet; anything else is refused saying why.

**Decision.** `part_recipe` cuts an obround relief as a slot across the side, centred on it, whose inner half is the relief
(features `<flange>.relief.1` and `.2`). `part_rebuild._set_end` reads a relief's end that is one half circle, or up to four arcs
of one centre and radius, as wide as the notch, as obround, and its depth to the bottom of the round; `_fill` adds the half disc to
the sheet's area. Where the round starts at the bend's end, `_carry_out` meets the arc with a straight piece as long as the bend
takes back. The readers: an arc's middle is its start turned half its turn about the wall's normal, whatever the turn; and a piece
that names no edge ends a run. Sizes are unchanged (`relief_width_mm`, `relief_depth_mm`), and the API and the page say the depth
is to the reliefs' deepest point.

**Evidence.** `fea/tests/test_part_rebuild.py::test_a_solid_tab_with_round_ended_reliefs_is_rebuilt_with_its_reliefs_obround`: a
2 mm CAD tab, set in 1 mm, bend 4 mm, reliefs 2 mm wide with round ends cut by cylinders, their bottom 6 mm from where the walls
meet, and 5 mm, where the round starts at the bend's end: both rebuilt with `relief_shape` obround and the sizes above, and proved.
Before the reader fix the 6 mm part's proof failed at the half circle's edge; before the run fix the 5 mm part's did. Round trips
of four obround tabs, either face up, including one whose round starts where the bend ends: proved. `fea/tests/test_part_recipe.py`:
the drawn outline (four arcs of radius 1, areas with the half discs, a tab run to its side's end relieved at one end) and four
refusals. The fea part tests (map, recipe, rebuild, fit, onto, replace, joint, airfoil file, designs, solve): 500 passed. API
(rebuilt part, part start and its bank, part match, plans, designs, orchestrator, report, verification, draft, joint and planner
kinds): 471 passed.
One question joins `tests/assistant-questions/part-start.json` (57): "Make the round reliefs 3 mm wide"; its real-model check is
owed.

## Amendment 14, 2026-12-11 (a NACA airfoil's digits as three sizes in percent of its chord; within the plan the founder asked to deploy)

**Context.** Amendment 3 rebuilt a rib whose outline is a NACA four-digit airfoil as its digits and its chord, the digits a word of
the description (`"naca": "2412"`). A size change (`change_size`, ADR-0215) changes named sizes only, so "make it a NACA 4415" or
"make the rib 15 % thick" was not offered: the airfoil, the first thing an engineer changes on a rib, could not be changed by a
sentence or by the sizes the page shows.

**Options.**
1. Leave the digits a word: the sentence is not offered.
2. One size holding the designation as a number (4415): a number whose digits mean three things, which "15 % thick" cannot change
   without the model working out digits the sentence does not write.
3. **Chosen:** the three numbers the digits stand for, each a named size in percent of the chord: `camber_percent` (the first digit),
   `camber_position_percent` (the second, in tenths: 40 for 4) and `thickness_percent` (the last two). A new kind of size, `_percent`
   (0 to 100), unit "percent".

**Decision.** A description's airfoil states `naca` as its digits, as before, or as {camber_percent, camber_position_percent,
thickness_percent}, each a number or a named size; `part_recipe.naca_digits` turns them into the digits and refuses, saying why,
what four digits cannot name (a camber that is not a whole percent from 0 to 9, a place that is not a whole tenth from 10 to 90 %, a
thickness that is not a whole percent from 1 to 99, a camber with no place or a place with no camber). The rebuild names them as
sizes. The size check (`part_start.check_resize`) takes a share written in the sentence, and a designation the quote writes ("NACA
4415", "naca-0012") as writing its three numbers, so "Make it a NACA 4415" changes the camber and the thickness, and where the camber
is largest only where it differs; the part's rule says so. The API (`rebuilt_part`) and the page say each size in words, the tree shows
"%", and the airfoil shelf's words are found from either form (`rebuilt_part.naca_digits`). A description kept with its digits as a
word is read as before.

**Evidence.** `fea/tests/test_part_recipe.py`: the three numbers draw the airfoil the digits draw (area as the formula's), changed
they draw NACA 4415, and ten refusals; `fea/tests/test_part_rebuild.py`: every rebuilt rib names the three (the library rib, the
cambered ribs turned and flipped, the textbook ribs), its note still says "NACA 2412", and a rebuilt 2412 rib changed to 4415 keeps its
hole. `api/tests/test_part_start.py`: "Make it a NACA 4415.", "naca-0012", "15 % thick" and "Three percent thicker" (refused: no
digits written), a step that changes nothing, a designation that does not give the value, two designations, and a share past 100 %.
The fea part tests (map, recipe, rebuild, fit, onto, replace, joint, airfoil file, designs, design, solve): 555 passed. API
(the set of amendment 13 with the tool list, part tools and airfoil shelf): 539 passed.
Two questions join `tests/assistant-questions/part-start.json` (59): "Make it a NACA 2412." and "Bump t/c to 18%" on a rebuilt NACA
4415 rib; their real-model check is owed.

## Amendment 15, 2026-12-11 (walls standing on each other: one section of several polylines swept along the part; within the plan the founder asked to deploy)

**Context.** Every STEP file the repository holds was put through the rebuild (benchmark statements, practice problems, library
examples). A plain box beam and a round tube were refused, but the library's box spar and tube spar already match them (ADR-0215). The
parts nothing could make editable were those whose walls stand on each other inside a wall, a tee: the benchmark wing box (skins
running 25.4 mm past their spars, read as 4 walls joined by 4 tees), an I or T beam, a panel with blades. These are the commonest
shapes of composite structure. A tee could not even be drawn: a flange stands on an edge, and a profile was one open polyline.

**Options.**
1. A flange standing on a line across a sheet, with a second skin laid on the first and the web reaching it: three moves and a new
   rule for a wall whose far edge meets a laid sheet, for a part that is one section swept straight.
2. **Chosen:** a profile's section of several polylines (`branches_mm`), each standing on a segment before it, or one before it
   standing on it, where an end of one segment lies inside another: a tee. The walls of each polyline are numbered on after the
   section's (`section.5`, ...). Drawn, the walls of each polyline are cut only with each other, so a wall a branch stands on stays one
   surface and is read as a customer's surface model of that part is read (a tee, the stem the branch); the solver cuts them where
   they meet as it meshes.
3. Name the section's places by role (spar, skin, web): roles do not hold for every section (a blade on both faces, a lipped blade, a
   leaning one), and a name the API cannot say from the name alone breaks the grammar.

**Decision.** `part_recipe` reads `branches_mm` (at most 16), checks each polyline as the section, and refuses in a sentence two
polylines that meet at their ends, cross, come within 0.001 mm with no end of one inside the other, meet within 0.001 mm of the end of
the segment stood on, lie along each other (within 1 degree), or a branch that meets nothing before it. The drawing's read-back checks
each tee's stem. `part_rebuild` reads a part with a tee as one section (`_section`): every wall flat, a rectangle with no hole, square
to the section, as long as the others with its ends in line; segments joined at corners are one polyline, the first the one with the
wall most walls stand on (then the longest), the others as they meet those before them. Axes: y along the length, z the base wall's
normal toward the walls standing on it, x across; where that leaves a choice, the way whose places come first from the least, so the
description does not depend on how the file lies. Sizes: `width_mm` and `height_mm` across and up the section, `length_mm`, a place
half way across the size's half, a place as far in from the far side as one before it is from the near side that size taken back
from the width (a wing box's spars move together), every other place `step_x1_mm`, `step_z1_mm`, ... The API and the page say each
(`rebuilt_part.size_role`, `lib/rebuilt-part.ts`, a section named by `height_mm`), the page's axes "x across its section, y along
it, z up its section". Refused with words, never guessed: walls of other lengths or not square to one section, a wall with holes,
three walls at one corner, a closed cell of corners (a box with a web inside), a wall drawn in pieces that run on in one plane (an I
beam whose flanges are split at the web, as the library's example file draws it), and a solid. Building it found that the reader
read a stiffener ending inside a skin as not joined (ADR-0167 amendment 9).

**Evidence.** `fea/tests/test_part_recipe.py`: a wing box drawn as a section with three branches reads back as 4 walls and 4 tees, each
stem a web, at 90 degrees; changed deeper with its spars further in it draws again; a leaning lipped blade is a corner and a tee at
60 degrees; eight refusals. `fea/tests/test_part_rebuild.py`: a wing box with skins past its spars, an I beam, a panel with three
blades, a lipped blade, a leaning blade and blades on both faces, each drawn as surfaces turned anywhere and either face up, rebuild to
the same sizes and prove; a rebuilt wing box's one inset moves both spars; a blade on part of a skin, a holed blade, a box with a web
inside, a solid tee and the library's split I beam say why. The benchmark wing box file (B06) rebuilds as width 355.6, height 57.658,
length 812.8 and an inset of 25.4 mm, and proves. The fea part set: 494 passed. `api/tests/test_rebuilt_part.py` and
`tests/rebuilt-part.test.ts`: the section's words. Three questions join `tests/assistant-questions/part-start.json` (62) on a rebuilt
wing box: "Make the box 10 mm deeper.", "move both spars 15mm further in from the edges" and "skins 340mm wide"; their real-model check
is owed.

## Amendment 16, 2026-12-11 (holes in a section's walls, placed along the part and across each wall; within the plan the founder asked to deploy)

**Context.** Amendment 15 rebuilt parts whose walls stand on each other, but refused any wall with a hole. The parts it is for carry
holes: lightening holes in spar webs, access holes and slots in skins, holes through stiffener blades. A cutout could go only in a
sheet or a flange, so the description could not even state a hole in a profile's wall.

**Options.**
1. Place a section's holes in the part's own x, y and z: a wall that leans has no two of them in its plane, and a hole in a web would
   be placed by its y and z, in a skin by its x and y, so the grammar would depend on which way each wall faces.
2. **Chosen:** a cutout `in` a profile's wall (`section.2`, the profile's id and the wall's number) lies in that wall's own axes, as a
   flange's holes lie in the flange's (amendment 6): u along the part (the axis swept along, from where the sweep starts), v across
   the wall along its segment of the section, running toward +z, else +y, else +x, from the end it runs from. Such a cutout is a hole,
   wholly inside its wall, clear of its edges and at least 0.001 mm clear of every wall standing on it, so a stem's edge stays whole.
3. Allow notches across a wall's edge too: no file in hand needs one, and a notch changes the section along part of the length, which
   is no longer one section swept straight; refused in words for now.

**Decision.** `part_recipe` accepts `in` naming a wall of a profile before the cutout; a tube's walls take none. The check build
cuts each such wall with its cutouts in its own axes (`_cut_walls`, which also cuts flanges), refuses a cutout that reaches its wall's
edge, lies outside it, meets another, or reaches a wall standing on it (`_clear_of_stems`), and the drawing keeps a cut wall in its
polyline's group when the walls are cut where they meet. `part_rebuild._section` reads each wall's holes in those axes, in families of
one shape whatever wall each is in, placed by `along_mm` (along the part) and `across_mm` (across the wall), each half the length or
the wall's width where it is centred: a web from the base to the top is half `height_mm`, a skin across the whole section half
`width_mm`, any other wall half the sizes that place its ends. Where walls tie as the base (both skins of a wing box) or the section
is alike both ways, the axes are the choice whose places, then whose holes, come first, so a file turned end for end or upside down
gives the same description. The API and the page say the new names (`across_mm`, `pitch_across_mm`, `row_pitch_across_mm`, and in a
section `along_mm`, a cutout's `width_mm` along the part and `height_mm` across its wall).

**Evidence.** `fea/tests/test_part_recipe.py`: a wing box with four lightening holes in each spar web half way up and an access slot in
its upper skin reads back with each hole where it was placed and its four tees whole; drawn 30 mm deeper the holes stay half way up;
a hole crossing a stem's line, reaching an edge, meeting another or lying outside its wall is refused; a cutout in a tube's wall or in
a wall the profile does not have is refused. `fea/tests/test_part_rebuild.py`: a blade drawn by another CAD program with a hole half
way along and up rebuilds as that hole at half the length and half the height; a wing box with three holes in each spar and a slot in
a skin, drawn turned four ways (end for end and upside down among them), rebuilds to one description that proves each time, and drawn
deeper its spar holes stay half way up. `api/tests/test_rebuilt_part.py` and `tests/rebuilt-part.test.ts` hold the words to
`tests/fixtures/rebuilt-size-words.json` (8 rows more). Three questions join `tests/assistant-questions/part-start.json` (65) on the
rebuilt holed wing box: "Make the lightening holes in the spars 40 mm across.", "Space the spar holes 200 mm apart." and "Make the
access slot 30 mm wider."; their real-model check is owed.

## Amendment 17, 2026-12-11 (a wall drawn in two pieces where a wall stands between them; within the plan the founder asked to deploy)

**Context.** A surface model drawn for meshing often draws a flange as two walls, one each side of the web, so that the three meet
along one line and the mesh shares its nodes there. The library's I beam (`library/fe-examples/i-beam-loaded-at-its-tip.step`) is
drawn so: the reader finds five walls, the two pieces of each flange joined smoothly (in one plane) and the web at a corner with each
piece, and no tee. Amendment 15 rebuilt an I beam only when each flange is one wall with the web standing on it, and refused this one
in words ("one wall drawn in pieces"); FINDINGS row 163. The description could not state it either: a polyline that runs straight on
was refused, and a branch could stand only inside a segment.

**Options.**
1. Rebuild the split file as the I beam of whole flanges (amendment 15): the description draws three walls and tees, the file has
   five walls and corners, so the proof (`same_part`, wall by wall) fails; and a support or load on one piece has no wall to go to.
2. Join the pieces in the reader: the map would no longer be the file's walls, and every other reader of the map (the solver's walls,
   the part's roles) would change with it.
3. **Chosen:** let a polyline of a profile's section run straight on at a point where a branch's end stands: its two segments there
   are two walls in one plane, each joined to the branch at a corner, as the file draws them; the rebuild reads two flat walls joined
   smoothly, with one wall standing where they meet, as one polyline through that point and the third as a branch standing there.

**Decision.** `part_recipe` answers where each polyline runs straight on (`_polyline`); `_tees` finds each end of a polyline that lies
on such a point of another (a split), leaving that line at more than `TEE_DEGREES`, one branch to a point; `_straight_on` refuses a
straight point with no branch there ("make them one segment, or stand a branch where its two pieces meet"). The pieces are cut with
their own polyline, so they meet smoothly, and each is joined to the branch at a corner at the angle it turns to it. `part_rebuild`
routes a part with a tee or a smooth join of two flat walls to `_section` (`_stands_in`); `_splits` finds the one wall at a corner
with both pieces along the line they share, refusing two pieces with none ("with no wall standing where they meet") or more than one;
the pieces run on in one polyline, the wall standing is linked as a branch, and each piece counts that wall as standing on it when
the base is chosen. The sizes are those of the section as before: the library's I beam is `width_mm` 20, `height_mm` 40,
`length_mm` 200, its web at half the width.

**Evidence.** `fea/tests/test_part_recipe.py`: an I beam whose flanges each run straight on through the web's place reads back as
five walls, two smooth joins and four corners at 90 degrees, as the library's file does; a web leaning from where the pieces meet
gives corners of 60 and 120 degrees; a straight point with no branch, a branch along the line and two branches at one point are
refused. `fea/tests/test_part_rebuild.py`: the library's I beam rebuilds as that section and proves; an I beam and a leaning blade
drawn so, turned anywhere and either face up, rebuild and prove; two pieces with no wall between them, and pieces with a blade on
each face where they meet, are refused in words. Three questions join `tests/assistant-questions/part-start.json` (68) on the rebuilt
I beam: "Make the flanges 30 mm wide.", "beam 20mm deeper" and "can you stretch it out to 300 mm long"; their real-model check is
owed.

## Amendment 18, 2026-12-11 (walls closing round a cell: a box beam drawn and rebuilt as one closed section; within the plan the founder asked to deploy)

**Context.** A box beam, or a wing box whose skins end at its spars, is four flat walls joined at corners all the way round, and a
box with a web inside it is that ring with a wall standing on its floor and its lid. Amendments 15 to 17 rebuilt walls standing on
each other only when no walls closed round a cell, and refused such a file in words ("close round a cell"); the moves could draw a
box only as a rectangle `tube`, centred on the axis, with no wall inside it, no wall standing on it and no hole placed in one wall.
The library's box spar (`library/designs/box-spar.json`), drawn as a customer sends it, was refused for the same reason.

**Options.**
1. Rebuild a box of four walls as a rectangle `tube`: it covers no web inside it, no blade on it, no taper and no hole in a wall,
   and a second move would be needed for each of those.
2. A new `box` move: one more move for the agent to learn, and its webs and blades would repeat what a profile's branches already
   state.
3. **Chosen:** let a profile's section close round a cell, its last point its first: one wall a segment, the last joined to the first
   at a corner; branches stand on it (inside it as webs, outside it as blades) and holes go in its walls as before. The rebuild reads
   flat walls joined at corners round a cell as that one closed polyline.

**Decision.** `part_recipe._polyline` takes a closed section (`closes`): at least three segments, refused as "closes on itself in 2
segments"; a corner where it closes, refused as "runs straight on where it closes; start a closed section at a corner"; its last
segment may touch its first. Only the section closes: a branch that closes is refused ("only a profile's section closes round a
cell"). `_swept_walls` joins the closed section's walls round the cell, the last to the first. `part_rebuild._stands_in` also routes
to `_section` a part whose walls, every one flat, close round on themselves at corners; `_ring` states such walls as one closed
polyline from its corner whose place comes first, toward the nearer of its neighbours, so the description does not depend on the
order the file lists its walls in. The closed polyline is the section and the other walls its branches; walls closing round two
cells apart from each other are refused ("a section is rebuilt with one closed polyline, its branches standing on it, today"). A
box's skins drawn in two pieces at its web (amendment 17) are one ring with a straight point there. The base wall is the one most
walls stand on, then the one most other walls are square or parallel to, then the widest, so a tapering box lies on its square side.
The size words say what `height_mm` is in a box (`api/src/anisotropy_api/rebuilt_part.py`, `lib/rebuilt-part.ts`): from the
section's bottom to its top, z from the wall most walls stand on toward them, or square to a closed box's widest side. Curved walls
that close round (a round tube) are still refused.

**Evidence.** `fea/tests/test_part_recipe.py`: a box drawn as a closed section is the same part as the rectangle tube of its sizes
(`same_part`, within 0.001 mm), read as a box beam of four walls and four corners at 90 degrees; a box with a web inside reads five
walls, four corners and two tees, with a hole in its side placed in that wall's own axes; a section closing in two segments or at a
straight point, and a branch that closes, are refused. `fea/tests/test_part_rebuild.py`: a box beam, two cells with the web whole
and with the skins in pieces at it, a tapering box, a box with a blade on it and a box with a hole in a side, each turned anywhere and
either face up, rebuild and prove; a box with a web inside drawn by another CAD program rebuilds as 100 x 40 x 300, its web at half
the width; the library's box spar, drawn as a customer sends it, now rebuilds and proves; two boxes standing on each other are
refused in words. Three questions join `tests/assistant-questions/part-start.json` (71) on a rebuilt box beam with a web inside it:
"Make the box 80 mm deep.", "inner web at 150mm across" and "could the box be 1.2 m long instead"; their real-model check is owed.

## Amendment 19, 2026-12-11 (a solid of flat walls meeting sharp, read at their mid-surfaces drawn sharp; within the plan the founder asked to deploy)

**Context.** A machined, extruded or welded part (a T, an I beam, an angle, a channel, a box) is one solid whose flat walls meet sharp:
one wall's face runs into the other's, with no bend between. Amendments 15 to 18 rebuilt such shapes only from a file of surfaces;
a solid was refused ("meet at a sharp corner in a solid ... rebuilt when they are joined by bends today"), and `as_mid_surface`
called such a body surfaces without carrying its walls, so a solid I beam never matched the library's I beam either. Most customers'
CAD programs send solids.

**Options.** (1) Rebuild the solid as solids (a profile with a thickness per wall): the description draws a part at its mid-surfaces,
the layup gives the thickness, and every move would need a solid twin. (2) Ask the customer for a mid-surface model: a step the CAD
program can do, but it puts work on the customer for what the file already shows. (3) **Chosen:** carry the solid to its
mid-surfaces as a surface model drawn sharp meets: at each join, a wall's straight side that lies at the other wall (within half the
other's thickness of its mid-surface) is carried along its own plane to the other's mid-surface. Where only one wall's side lies at
the other, that wall stands on it inside its outline: a tee, the wall its stem. Where both do, they turn a corner, whichever wall
the file gave the corner's block to. The surfaces then rebuild as before.

**Decision.** `part_recipe.as_mid_surface` carries a body of flat walls of one thickness each whose joins are all corners
(`_mid_sharp`): each wall's outline straight, no loop that bounds no hole, no side at two walls and no two sides of a wall next to
each other carried (three walls at one corner); else the body is left a solid. Each wall's area and centre are then its outline's
less its holes' (`_loop_measure`: a polygon through its pieces and each arc's segment beyond its chord), its edges the pieces of its
outline, a carried side meeting the wall it was carried to; each join is relabelled a tee (with its stem) or a corner, its length the
carried side's. `part_rebuild._carried` does this before `_stands_in`, so a T, an I, a box and a box with a web rebuild as a section
(amendments 15 to 18) and an angle or a channel as a sheet and its flanges (amendment 4); each says "The file's walls are 4 and 2 mm
thick. The sizes are their mid-surfaces', where the walls meet drawn sharp: the layup gives the thickness." A solid whose walls meet
both at bends and sharp, or with a wall that is not flat (a tube with a fin), is refused in words. It needed the reader to measure a
flange on its whole side (ADR-0167 amendment 12).

**Evidence.** `fea/tests/test_part_rebuild.py`: a solid T 100 x 31 x 400, a T 60 wide with its 2 mm web 11 mm in from a side on a
4 mm flange, an I beam 60 x 94 x 500 (6 mm flanges, 4 mm web), a box 97 x 37 x 400 and the same with a web half way across, an angle
59 x 80 with a 39 mm leg, a channel 77 wide with 41.5 mm walls and a T with an 8 mm hole in its flange, each turned and shifted as a
file from anywhere is, rebuild at those mid-surface sizes and prove against the file; a tube with a fin is refused in words. A solid
I beam, its flanges' mid-surfaces 100 apart, matches the library's I beam (`library/designs/i-beam.json`) at 800 / 100 / 60. What
the agent is told of a rebuilt part is unchanged in kind (the same sizes and note sentences), so no bank question is added.

## Amendment 20, 2026-12-11 (a cross: a blade crossing a skin, drawn and rebuilt; within the plan the founder asked to deploy)

**Context.** A cruciform section (a skin with a blade standing on each face at one line, a blade passing through a skin, a cruciform
joint or test piece) was refused: the recipe let one branch stand where a polyline runs straight on (amendment 17) and refused a
second there, and refused a branch passing through a segment; the rebuild refused "more than one wall stands where its walls run on
from each other" and "pass through each other". A surface model draws a cross four ways: skin and blade each in two pieces where they
cross (read as two smooth joins and four corners), a whole skin with the blade in two pieces (two tees and a smooth join), the skin in
two pieces on a whole blade (the same, the other way round), and both whole (one crossing).

**Options.** (1) Describe a cross as two branches standing at one point, one each side: it draws only one of the four ways, so the
other three could not be proved against their files. (2) One description, the rebuild choosing the drawing: the proof compares walls
and joins, so a description must draw the file's own walls. (3) **Chosen:** a polyline runs straight on at a point only where
something stands there, and "drawn in two pieces" is said by that straight point: two polylines that each run straight on at one
point cross there, each piece joined at a corner to the other's two; a polyline that runs straight on at a point inside a segment of
another stands its two pieces on that segment's two faces, each a tee; a segment passing through another, each crossing the other
inside it, is one crossing. The four ways are four descriptions, each drawing its own file.

**Decision.** `part_recipe._tees` finds the crosses (the two polylines' straight points at one place, crossing at more than a
degree), holds a straight point lying inside another polyline's segment, and answers a segment passing through another as a crossing
(`_met`, at the angle between their planes, as the reader gives a crossing's); `_swept_walls` writes those joins, and `_read_back`
tells walls centred at one place apart by area and then by facing (a blade through a skin's middle). A third wall where two cross, two
branches meeting at their ends, and walls crossing at a degree or less are refused in words. `part_rebuild._splits` takes a skin's
two pieces with two walls standing where they meet that themselves run on from each other (each pair one polyline, crossing), and two
pieces standing on the two faces of a whole wall where they meet (one polyline through its segment); `_stands_in` and `_section` take
a crossing, the two walls' polylines joined by it. The sizes are a section's (width, height, length, and a step for each place off
the halves), so the agent's words and banks are unchanged. A solid cross is still refused: its skin is read in two pieces each side of
the blades' foot, and carrying a side to two walls at once is not done yet.

**Evidence.** `fea/tests/test_part_recipe.py`: the four ways drawn, each read back with the joins its surface model has (two smooth
and four corners; two tees and a smooth, either way round; one crossing at 45 degrees for a leaning blade); five refusals (a crossing
along the line it crosses, two polylines along each other at one point, a third branch at a cross, two branches meeting at their ends,
a near miss). `fea/tests/test_part_rebuild.py`: a skin and blade in pieces (100 x 60 x 400, both at the halves), a whole skin with the
blade in pieces, the skin's pieces on a whole blade (60 x 100: the blade is the wall they stand on) and a whole blade through a whole
skin 30 mm in and 20 mm up (`step_x1_mm`, `step_z1_mm`), each turned and shifted as a file from anywhere is, rebuild and prove; two
blades leaning apart from where a skin's pieces meet are still refused in words.

## Amendment 21, 2026-12-12 (a stiffener running out: a wall stopping short of the part's ends, drawn and rebuilt; within the plan the founder asked to deploy)

**Context.** A stiffener that stops short of its skin's ends (a run-out, a blade over part of a panel, a T stiffener ending before a
rib) was refused: a section's walls were each as long as the others, their ends in line, and the rebuild said "Its walls are not one
section swept along one length". The reader has read such a blade as a tee since ADR-0167 amendment 9, so the part map had what a
description needed except a way to say where the blade starts and ends.

**Options.** (1) A flange tab (amendment 7) on the skin: a tab stands at a sheet's edge and is notched into it, not inside a skin, and
a T stiffener's cap stands on the blade, not on a sheet. (2) Each branch an object with its points and its run: every reader of
`branches_mm` would change for a key most parts never use. (3) **Chosen:** `branches_along_mm` beside `branches_mm`, one entry a
branch, null for the whole length or [from, to] along it from where the sweep starts; a branch stands only where the wall under it runs,
and polylines drawn in pieces where it stands, or passing through it, run alike.

**Decision.** `part_recipe._profile` reads the runs (`_spans`: from 0 or more to the length, at least `SMALLEST_MM` long; a run from 0
to the length is the whole length) and checks them against the tees, splits and crossings `_tees` finds (`_spans_met`, refused in
words); `_swept_walls` sweeps each polyline along its run, its walls' own axes still starting where the part's sweep starts, so a
cutout in a wall running out is placed along the part as in any other wall. `part_rebuild._section` takes the way every wall runs
along (two sides of each along it, its facing square to it), the part's length from where the first wall starts to where the last
ends, and each polyline's run, its walls alike and the first polyline the whole length (a wall that others stand on is chosen as the
base before one that runs out); each place where a wall starts or ends short of the ends is a size along y as places across and up
are: half the length, the length less a size already named (a blade as far short of each end is one size), or `step_y1_mm`, ... from
the end where y is least. A polyline whose walls run along different lengths (an angle whose leg is cut back) is refused in words. The
size words (`api/src/anisotropy_api/rebuilt_part.py`, `lib/rebuilt-part.ts`) say `step_y<k>_mm` of a section as "where a wall of the
section starts or ends along the part (y), short of its ends (a stiffener running out)", and `length_mm` of a section as "end to end";
the part-start bank holds three sentences on a blade running out. A T stiffener running out is no I beam (ADR-0167 amendment 14).

**Evidence.** `fea/tests/test_part_recipe.py`: a blade from 50 to 300 of a 400 mm skin, one flush with an end, a T stiffener running
out and two blades (one whole, one running out at an end) drawn, read back with tees as long as they run, a cutout in a wall running
out placed from the part's start; seven refusals (runs with no branches, the wrong count, out of the length, of no length, past the end
of the wall stood on, a split and a crossing along another part). `fea/tests/test_part_rebuild.py`: a blade 100 mm short of each end
(`step_y1_mm`, the far end the length less it), one flush with an end, a T stiffener running out (`step_y1_mm`, `step_y2_mm`) as
surfaces and a machined blade running out as a solid, each turned and shifted as a file from anywhere is, rebuild and prove; an angle
with a cut-back leg and a skin with a blade each way are refused in words. `api/tests/test_rebuilt_part.py` and
`tests/rebuilt-part.test.ts` hold the words; `api/tests/test_part_start_bank.py` the bank.

## Amendment 22, 2026-12-13 (a solid cross: a blade through a skin in one solid, read at its mid-surfaces and rebuilt; within the plan the founder asked to deploy)

**Context.** Amendment 20 drew and rebuilt a cross drawn as surfaces; a machined or welded one, one solid, was still refused: "Its walls
W1 and W3 meet at a sharp corner in a solid, and such a solid is rebuilt where ...". The reader gives such a solid four walls (the
skin's two pieces and the blade's two, each ending at the block they share, which no wall owns) joined by four corners, each piece's
side at the block lying at both pieces of the other; `_mid_sharp` (amendment 19) carried a side to one wall only, and refused a side at
two ("three meeting at one line"). The findings list kept this open (row "a flange under a web measured on its cut face"). Found with it:
a skin with blades standing on both its faces at different places, one solid, was read half its width with a loop that is no hole
(ADR-0167 amendment 16), and its rebuild refused "The cutout cutout ... lies outside it".

**Options.** (1) Read the skin of a solid cross as one wall, its block inside it: the reader finds walls by faces facing each other,
and the block has none of its own; the skin's two faces each stop at the blade. (2) Refuse a solid cross in words, as before: a
cruciform joint or test piece is a common machined part. (3) **Chosen:** carry each piece's side at the block to the plane the other's
two pieces share, and join the two pieces of the skin, and of the blade, smoothly along it: the map is then the surface model drawn in
four pieces, which amendment 20 already rebuilds and proves.

**Decision.** `part_recipe._mid_sharp` groups the sides it finds at other walls by wall and side; a side at two walls is carried once,
only where those two are the two pieces of one wall through it (`_crossed`: their planes one within `SHARP_MM`, each of them with its
own side at this wall and at this wall's other piece, and so for all four); it answers the joins to add, a smooth join between the
skin's pieces and between the blade's, each as long as the side carried, and each carried side meets the three other pieces. A side
at three walls, or at two that share no plane, is still not carried. `as_mid_surface` adds those joins to the map and to the walls'
`joins`. The rebuild's refusal for a solid whose walls cannot be carried names a blade through a skin among what is carried. The
section's sizes are amendment 20's (width, height, length, a step for each place off the halves), so the agent's words and banks are
unchanged. `_loop_measure` moves to `part_map`, which measures a skin stood on from both faces (ADR-0167 amendment 16) with it.

**Evidence.** `fea/tests/test_part_rebuild.py`: a solid cross (a 3 mm skin 100 wide, a 3 mm blade 30 mm each side of it: 100 x 63 x
400) and one off its middle both ways with walls of two thicknesses (a 4 mm skin, a 2 mm blade 30 mm in, 18 below and 40 above:
`step_x1_mm` 30, `step_z1_mm` 20, "The file's walls are 4 and 2 mm thick"), turned and shifted as a file from anywhere is, rebuild and
prove; the cross carried has two smooth joins and four corners, 400 mm long, each carried side meeting the three other pieces;
`_crossed` refuses a blade's two pieces in two planes, a side at three walls, and a blade piece standing on one skin piece alone. A
skin with a blade on each face apart, and with two on one face and one on the other, rebuild as their surface models do (100 x 53 x
400, `step_x1_mm` 20, `step_z1_mm` 21.5).

## Amendment 23, 2026-12-13 (holes on an airfoil's camber line and notches in its surfaces, rebuilt as placed from those lines; within the plan the founder asked to deploy)

**Context.** ADR-0213 amendment 5 lets a description place a cutout in a sheet cut to an airfoil from its camber line, its upper
surface or its lower surface, and the library's ribs now place their spar and lightening holes on the camber line and a spar cap's
notches on the surfaces. A rib read from a customer's file was rebuilt with each hole at its own height from the chord: lightening holes
in equal steps along a cambered rib's camber line were not one row (the line curves), each hole had a height of its own, and a change
of the airfoil's camber, thickness or chord moved the airfoil out from under them. A rib notched for spar caps was refused ("Its
outline has curved edges that are no NACA four-digit airfoil"): its notches' straight sides broke the outline's curves, and the
library's own notched rib failed the test that each library design drawn as a customer would send it is rebuilt.

**Options.** (1) Holes kept at heights from the chord: one size changed leaves them off the camber line. (2) Every hole of an airfoil
sheet placed from its camber line: a hole off the line would move with the camber, which nothing in one file says was meant.
(3) **Chosen:** a hole whose centre lies on the camber line, within `SAME_MM`, is placed from it, its y 0; a hole off it stays placed
from the chord. A run of three straight edges between the airfoil's curves, its sides square to the chord and its bottom along it, is a
notch: a rectangle placed from the surface it opens into and centred on it, as the description draws one, so its width and its depth
(half its height) are sizes. Any other run of straight edges is said, never guessed.

**Decision.** `part_rebuild._on_camber` places a hole on the camber line from it (`_Hole.line`). `_airfoil` takes the outline's
straight pieces in runs (`_line_runs`): one run of a single piece is an open trailing edge, a closed one a sharp corner between two
curves only, and each longer run a notch (`_notch`), read in the description's axes once the airfoil is fitted to its curves alone (a
point where two curves meet across a notch is no nose). A notch is a hole kind of its own, `notch`, by `notch_width_mm` and
`notch_depth_mm` (its shape a rectangle `notch_depth_mm` times 2 high), placed as holes are; holes of one family placed from the same
line are rowed together (`_Placed.line`), and each cutout move says the line it is placed `from`. The notes say which holes and notches
are placed from which lines, so they stay on them when the camber, thickness or chord changes. The size words
(`api/src/anisotropy_api/rebuilt_part.py`, `lib/rebuilt-part.ts`) name a notch, "the depth of the notch, in from the airfoil's surface
at its middle" (a depth is a notch's alone: `hole_depth_mm` is no rebuilt name).

**Evidence.** `fea/tests/test_part_rebuild.py`: the library's flat rib rebuilds with its holes placed from the camber line; a NACA 2412
rib of 400 mm with three lightening holes on its camber line in 40 mm steps and a spar hole on it rebuilds as one row and one hole from
the line, a hole 4 mm above the chord stays placed from the chord, it proves, and drawn again as a NACA 4415 of 500 mm its holes from
the line lie on the new camber line and the other where it was; a 2412 rib notched 10 mm wide and 2.5 mm deep at both surfaces at two
places, sent the other face up, rebuilds as two rows of notches (upper and lower) of one width and depth, proves, and drawn again as a
4415 of 500 mm each notch is centred on its new surface at the same chord place; a vee cut into each surface is refused in words; the
cambered ribs drawn the textbook way (amendment 8) rebuild with their hole placed from the camber line, no height of its own; the
library's notched rib (`wing-rib-spar-caps`) now passes `test_each_design_of_the_library_drawn_as_a_customer_would_send_it_is_rebuilt_or_says_why`.
`api/tests/test_rebuilt_part.py` and `tests/rebuilt-part.test.ts` hold the notch's words in `tests/fixtures/rebuilt-size-words.json`.
