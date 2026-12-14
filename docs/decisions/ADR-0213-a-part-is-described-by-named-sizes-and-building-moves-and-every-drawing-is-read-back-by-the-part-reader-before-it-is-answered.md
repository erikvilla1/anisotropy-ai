# ADR-0213: A part is described by named sizes and building moves, and every drawing is read back by the part reader before it is answered

- Status: Accepted (the founder approved the plan this record builds, 2026-12-10); flanges, profiles and tubes since amendment 1; a size change carries the setup since amendment 2; an airfoil coordinate file is read as it is since amendment 3; a sheet laid on another at a named gap since amendment 4; rounded corners of rectangles and polygons, outlines and cutouts, by [ADR-0226](ADR-0226-any-flat-part-read-from-a-file-is-rebuilt-as-named-sizes-and-drawn-again-to-prove-it.md) amendment 2; a flange joined by a round bend of a named radius (`bend_radius_mm`), its other sizes those of the part drawn sharp, by ADR-0226 amendment 5; a cutout in a flange, placed in the flange's own axes, by ADR-0226 amendment 6; a flange along part of a side (a tab), by its length and where its middle is, by ADR-0226 amendment 7; a NACA airfoil drawn through points laid off square to its camber line, as its definition draws it, by ADR-0226 amendment 8; a profile's section of several polylines, each branch standing on a segment before it (a tee: an I or T beam, a panel with blades, a wing box whose skins run past its spars), by ADR-0226 amendment 15; two polylines crossing, each whole or in two pieces where they cross (a cross), by ADR-0226 amendment 20; a branch along part of the length (`branches_along_mm`, a stiffener running out), by ADR-0226 amendment 21; a cutout in an airfoil sheet placed from its camber line or a surface (`from`), so a rib's holes stay on its camber line and a spar cap's notch on its surface as the airfoil changes, since amendment 5
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("ok let's create the plan and i want it done fast so parallel agents deployed etc, make no mistakes", 12:04 PM PT, on the design library and parts-from-words build; "everything should be on and i approve the plan", 12:14 PM PT) | Drafted by: Claude Code
- Related: [ADR-0215](ADR-0215-a-part-is-matched-to-a-library-design-by-fitting-the-designs-named-sizes-to-it-and-its-sizes-change-only-when-the-redrawn-part-is-the-same-part.md) (the fit to a file), [ADR-0206](ADR-0206-the-model-tree-is-built-by-the-agents-on-one-general-model-no-template-is-picked-first-and-a-part-stated-in-words-is-drawn-as-the-file-a-part-brought-in-is-read-from.md) (the v1 drawn part), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0208](ADR-0208-the-repair-agent-reads-its-repairs-own-checks-before-it-answers-and-a-skill-loads-for-each-situation-they-find.md) amendment 1 (the shape's rules of thumb), `fea/src/anisotropy_fea/part_recipe.py`, `fea/src/anisotropy_fea/part_replace.py`, `fea/src/anisotropy_fea/airfoil_file.py`, `fea/src/anisotropy_fea/part_fit.py`, `fea/tests/test_part_recipe.py`, `fea/tests/test_part_fit.py`, `fea/tests/test_part_replace.py`, `api/tests/test_part_drawing_api.py`
- Area: fea, api

## Context

A part stated in words is drawn as a STEP file and then read like any customer's file (ADR-0206). The only drawing on main was
`anisotropy.drawn-part.v1`: a flat rectangle with round holes. The founder's example, "a composite UAV wing rib with a 450 mm chord, three
holes and interfaces for two spars", needs an airfoil outline; brackets, channels, stringers and tubes need walls joined to walls; and
"move the rear spar back 20 mm" needs the sizes to have names, so one change moves every place that depends on it. The design library
keeps one recipe per design in the same form, and the model record keeps it as `drawn`. Three threads build against the description at
once (CAD moves, the library store, the model tree), so it is one contract, kept in the build brief.

## Options considered

1. **Grow v1 key by key** (panel, holes, then slots, then flanges...). Lost: every new shape is a new key with its own rules, and nothing
   says how the shapes combine or which numbers move together when one changes.
2. **Templates per kind** (a rib template, a channel template). Lost: the founder dropped templates on 2026-12-08; a part kind is what the
   reader finds, not what the drawer is told.
3. **Named sizes and general building moves** (a sheet of any outline, cutouts, flanges, profiles, tubes), any number of a move a
   number or a reference to the sizes. Chosen.
4. **Trust the kernel's own build** and answer the file once Gmsh writes it. Lost: a description the kernel builds as another shape
   (a cutout that splits the wall, a hole on an edge) would reach the solver unannounced; the reader every customer file goes through
   must agree with what was drawn.

## Decision

`anisotropy.drawn-part.v2` (`part_recipe.py`): `sizes` by name (ending `_mm`, `_count` or `_degrees`; each used by a move) and `moves`
built in order. A number of a move is a number or `{"size", "times", "plus"}`, `plus` a number or another reference. Moves: `sheet` (a
rectangle, circle, polygon or airfoil outline in the x-y plane, side A up), `cutout` (round, slot, rectangle or polygon, at a place,
optionally repeated as `id.1`, `id.2`, ...; wholly inside and clear of the edges is a hole, across the outline a notch). Flanges,
profiles and tubes are amendment 1. A v1 description reads as a rectangle sheet `panel` and cutouts `hole-1`, ... and draws the same map.

Every drawing is built twice. The check build measures each outline and cutout against the description's own arithmetic, places each
cutout (hole, notch, or refused: outside, touching an edge, meeting another cutout, splitting the wall) and measures the cut wall. The
second build, the shape alone in v1's order, is written. The written file is read by `part_map.read_part` and must match what was
built (walls, each one's area, centre, edges and holes; no joins; a single sheet reads as a plate) before the file is answered with
`features`, what each move became in the map. `same_part(map_a, map_b, tolerance_mm, motion)` compares two maps by the same rule, so
"the recipe redraws the file within tolerance" is decided in one place. `with_sizes` changes named sizes and reads the whole
description again; `uses` lists each use of a size as sum of times x size plus a number.

`/v1/part-drawings` and `studio_tool.py part-draw` take v2 beside v1 (additive): a v2 answer adds `features`, and its shape is judged by
the map read from its file (`map_standing`), as a part brought in is.

## As built (2026-12-10)

`fea/src/anisotropy_fea/part_recipe.py` (`read_recipe`, `draw_recipe` -> `Drawn(path, part_map, drawing, features)`, `with_sizes`,
`uses`, `same_part`, `RecipeRefused`, a subclass of `DrawnPartRefused` so every caller of the v1 reader still catches it);
`fea/tools/studio_tool.py part-draw`; `api` `PartDrawingResponse.features`. `drawn_part.py` is not changed. The contract's details
(axes, cutout and airfoil conventions, features' shapes) are in the build brief's "Contract details settled by thread A, 2026-12-10".

## Why (evidence)

- `cd fea && uv run pytest tests/test_part_recipe.py tests/test_drawn_part.py`: 93 passed (2026-12-10). Among them: the rib (NACA 0012,
  450 mm chord, two 20 mm spar holes, three 30 mm lightening holes) reads back as a plate with five round holes where drawn, its area
  within 0.2 % of the usual estimate of a NACA four-digit section's area (about 0.685 x thickness x chord squared) less the holes; a slot reads as a hole and a rectangle across an edge as a notch of
  three edges (15, 15 and 20 mm); a polygon gusset, a disk and an airfoil from points; a v1 description gives a map and drawing equal
  to the v1 drawer's; seven drawings that are not one part are refused and leave no file; four lightening holes on the rib are refused
  because the fourth meets the rear spar's.
- `cd api && uv run pytest tests/test_part_drawing_api.py`: 9 passed, the new one through the real tool (features answered, the file
  maps to the same map when brought in, a slot too long refused).
- The rib draws and reads back in about 0.3 s on a cloud container.

## Consequences

The CAD stage, the library and the model record share one description; a named size changed redraws the part with its holes and notches
moved together. Map ids (W1, E3) are not stable across drawings: the setup is carried over by features and by geometry (amendment 2,
A3). Every drawing costs a second build and a read, well under a second for the parts tested. The kernel is trusted only where the
reader agrees with it.

## How we will know it was wrong

A drawing answered whose map, read from the same file again, differs from what the description states; a customer's part that cannot
be stated in these moves and has to wait for a new key that does not compose with the others; drawing times past a few seconds for
parts of a few dozen cutouts.

## Amendment 1, 2026-12-10 (flanges, profiles and tubes; within the plan the founder approved)

**Context.** Slice A2 of the plan: brackets, channels, stringers and spars are walls joined to walls, and the reader must name each the
kind its shape is.

**Options.** (1) Build joined walls as one solid and let the reader find the walls: lost, a drawn part is a surface model at
mid-thickness (ADR-0206), as a shell model is. (2) Join walls only where a move says they join, refusing any other touch or crossing:
chosen, so every join the reader finds was asked for. (3) Stitch the surfaces into one body before writing: lost for now, the product's
own example C-channel is written unstitched (each surface a body) and its seams are read as joins; the drawing matches it.

**Decision.** `flange` {on: {wall, edge_at_mm}, height_mm, angle_degrees, side}: a flat wall on the whole straight edge nearest the
point, turned from that wall's plane toward its side A ("a") or away ("b"), the angle the reader gives the join. `profile`
{section_mm, length_mm, along}: one wall per segment of an open polyline, joined at each turn; `tube` {section: round | rectangle,
length_mm, along}: one curved wall or four flat walls in a ring. Along x a section's [u, v] lies in (y, z), along y in (x, z), along z
in (x, y). The check build places every wall, refuses two walls that meet where no move joins them, cuts the walls where they meet
(each must stay one surface) and measures each one; the read-back adds each join (pair, kind, angle within 0.01 degree) and the kind
where the description fixes it: one round tube a tube, one rectangle tube a box beam, flat walls joined one after another at corners
an angle (two) or a bent strip (more). Cutouts are drawn in sheets only. `same_part` compares solid bodies by count and surface models
by their walls and joins, since stitched and unstitched files of one shape differ only in their bodies.

**Evidence.** `cd fea && uv run pytest tests/test_part_recipe.py`: 88 passed (2026-12-10). The C-channel recipe (profile
[[30, 0], [0, 0], [0, 60], [30, 60]] along x, 400 mm) redraws `public/examples/c-channel.step` with `same_part` at 1e-3 mm and no
difference, and with flanges 40 mm it differs; an angle bracket (base 80 x 60 with two bolt holes, a 50 mm flange on its back edge)
reads as an angle with the flange standing on y = 60, and at side b and 60 degrees hangs below at a 60 degree corner; an L, a Z and a
hat read as an angle and bent strips with every turn a corner; a 24 mm tube reads as a tube of area pi x d x length, a 30 x 40 box as
a box beam of four walls; a channel of two flanges and a lip on a flange read as bent strips; a flange on an airfoil's curved edge,
a point as near two edges, a profile through a sheet, two flanges on one edge and two flanges meeting at a corner are refused.

## Amendment 2, 2026-12-10 (a named-size change carries the setup over; within the plan the founder approved)

**Context.** Slice A3 of the approved plan: when an engineer or an agent changes a named size ("chord 500", "four lightening holes"),
the part is drawn again, and the setup stated on the old map (regions, supports, loads, probes, paths, connections, pieces, refines)
must be stated on the new one. The new map's ids are the reader's and are not promised to stay; an edge has no meaning in the map
beyond its place. The model tree thread calls this as `replace_setup(setup, old_drawn, new_drawn) -> (setup, not_found)`.

**Options.** (1) Match the new map's walls, edges and holes to the old by nearest place: lost, a size change moves them, and the
nearest edge of a rib made 50 mm longer can be another edge. (2) Carry by what the description made: chosen, since both drawings are
of one description and the check build knows which move made each wall, edge and hole. (3) Ask the agent to state the setup again:
lost, it would lose what the engineer placed by hand and say nothing of what changed.

**Decision.** A drawing answers, beside its features, each edge's name from its moves (`side.k` of an outline or a wall's
quadrilateral, `upper`, `lower`, `trailing` of an airfoil, `rim` of a circle, `start` and `end` of a round tube, `<notch>:side.k` of a
notch, `/1`, `/2` along a side cut in pieces) and each wall's box by its moves' arithmetic (`Drawn.edge_names`, `Drawn.boxes`; not
part of the answer of `/v1/part-drawings`). `part_replace.replace_setup` carries a wall by its feature, a hole by its cutout, an edge
by its name (a side now cut in pieces becomes all its pieces in a list of edges and is not found as one edge; a piece of a side
only when the side has as many pieces in both); a point near a hole (within the hole's largest size of its centre) moves and scales
with that hole, any other keeps its place in its wall's box scaled axis by axis; a probe, a point force or a path end must lie on its
new wall, measured on the new file, as near as it lay on the old. What cannot be carried, and whatever refers to it, is listed in
`not_found` with where it was, what it was and why, and left out of the setup answered; a point at a hole that is no longer drawn is
not found. `studio_tool.py part-resize` {description, sizes, setup?} answers the new drawing and, with a setup, the setup carried
and `not_found`; a setup that is not one is refused before anything is carried.

**Evidence.** `cd fea && uv run pytest tests/test_part_replace.py`: 5 passed (2026-12-10). The rib at 500 mm chord, 16 mm spar
holes and two lightening holes keeps its pinned spar holes (a box of a spar hole scaled 16/20 about the hole), its edge force on
the upper surface, a point force and a path scaled with the chord, a probe on lightening.2's rim on the rim, and reads `ready` in
`check_part_setup`; the probe and the refine at lightening.3 are not found, each naming lightening.3. A side cut by a notch carries
a clamped edge to both pieces and refuses one refine of it; a flange 40 mm high on a 90 mm base keeps its free edge's load and its
middle's probe; a profile losing a wall loses that wall from its region, named. Also `same_part` now compares each edge of a
matched wall by its centre and length, as it compares each hole (asked by the model tree thread: an edge count alone let parts
whose edges lie elsewhere pass).

## Amendment 3, 2026-12-10 (an airfoil's coordinate file is read as it is; within the plan the founder approved)

**Context.** The founder asked for airfoils the agents can use (2026-12-10, 12:48 PM PT). The data thread's airfoil shelf holds the
NACA four-digit sections from the formula and the NACA Report 824 tables; any other airfoil is the customer's, brought as the
coordinate file the airfoil collections publish (`.dat`), in the Selig layout (from the trailing edge over one surface to the nose
and back) or the Lednicer layout (two point counts, then the upper and lower surfaces from the nose as two blocks).

**Options.** (1) Read the file and normalize it (move the nose to 0, scale the chord to 1, thin it to the most points a surface takes):
lost, a shape changed to fit is no longer the customer's airfoil, and it would be changed without a word. (2) Read it as it is and
refuse what does not fit, naming the line: chosen. (3) Leave the reading to the agent: lost, a model reading hundreds of numbers is
where a digit slips.

**Decision.** `airfoil_file.read_airfoil_file` reads either layout (a name line or none; Lednicer's counts as `66.  66.` or `66 66`)
into {"name", "upper", "lower", "measured"} from the nose, the higher surface upper, ready for a sheet's airfoil `points`, with
the largest thickness and camber and where, and the trailing edge's gap, measured from the points as stated (`airfoil_measures`), so
the shelf's airfoils and a customer's are measured one way (the founder asked for thickness and camber with each airfoil, 12:59 PM PT). It refuses, naming the
line: a line that is not two numbers, counts that do not match the points, two noses, a nose not at x = 0, a surface not ending at
x = 1, a surface turning back, more than 200 points a surface, a file over 256 kB; and it reads the points as the outline does, so
an airfoil whose surfaces cross is refused too. The customer's file is their input, kept with their model, never put on the shelf.

**Evidence.** `cd fea && uv run pytest tests/test_airfoil_file.py`: 17 passed (2026-12-10); a NACA 2412 file measures 2.0 % camber near
40 % and 12.0 % thickness near 30 %, a NACA 0012 file no camber. Files made from the NACA formula in both
layouts read as the same surfaces, a file over the lower surface first reads the same, a NACA 0012 file of 41 points a surface drawn
at a 450 mm chord reads as a plate within 0.02 % of the formula's area, and thirteen malformed files are refused with their line.

## Amendment 4, 2026-12-10 (a sheet laid on another, its gap a named size; for a joint stated in words, within the plan the founder approved)

**Context.** The model-tree thread reads a part of two bonded walls as a joint (ADR-0206 amendment 17), and the setup bonds two walls
face to face only where their mid-surfaces lie half their layups' thicknesses and the adhesive's apart (ADR-0204 and its amendment 1).
A joint stated in words ("a single lap joint, 25 mm wide, 12.5 mm overlap") could not be drawn: every sheet lay at z = 0. And the gap
between the two mid-surfaces is not the engineer's to state: it follows the layups and the adhesive, which the layup stage chooses.

**Options.** (1) A new move that lays a copy of a sheet: lost, a doubler or a strap is rarely its skin's shape. (2) A sheet with a
place in 3D (z and a frame): lost for now, it says nothing of which wall it is bonded to and lets a gap be any number. (3) A sheet
laid `on` another, parallel, at a named gap: chosen. (4) The gap as a plain number the drawing works out from the layups: lost, the
drawing knows no layup, and a layup changed would leave the drawing behind.

**Decision.** A sheet may state `on` {"sheet", "side", "gap_mm", "at_mm"}: parallel to a sheet before it that is laid on no other
(as a wall bonded on bonds nothing on itself in the setup), its mid-surface `gap_mm` from that sheet's toward its side A ("a", +z) or
away from it ("b"), its outline's origin at `at_mm` in the part's x-y. The gap is always a reference to the named sizes (a single
`bond_gap_mm`, or half of each thickness and the adhesive's as three sizes); a number is refused, saying why, so the layup stage
sets it with `with_sizes` and the part is drawn again. The laid sheet must lie over the sheet under it, or it is refused; cutouts
go in it at the part's x-y and flanges stand on it, and the walls-meet check refuses one that crosses another wall. Its feature in
the drawing says what the setup bonds: `laid_on` {"wall", "sheet", "side", "gap_mm", "gap_from" (the sizes the gap is made of),
"overlap_mm2", "overlap_box_mm"}, the overlap measured where both walls are, after their cutouts. Three designs use it in the
library (ADR-0214): a single lap joint, a double lap joint (an outer adherend on each side of a centre one) and a doubler on a skin,
each with `bond_gap_mm`; a design of more than one sheet is fitted to a file by drawing it (ADR-0215, `part_fit.match_design`), so a
lap joint read from a file gives its gap too. The shape was agreed with the model-tree thread before it was built (2026-12-10).

**Evidence.** `cd fea && uv run --extra mesh pytest tests/test_part_recipe.py tests/test_part_replace.py tests/test_part_fit.py`
(2026-12-10): a single lap reads back as two flat mid-surface walls 2.2 mm apart with no join, its gap changed to 2.5 mm moves the
laid wall alone, its overlap 20 mm gives the box [[0, 80], [25, 100]]; a double lap of a gap stated as three thicknesses lies at
±2.45 mm; a doubler's hole and notch lie in its plane and its bonded area is its own less both; six descriptions are refused in
words; a lap bonded as its drawing says, with a quasi-isotropic layup on each adherend and a 0.2 mm adhesive, is ready in the setup's
check, and carried to the gap of a 0.4 mm adhesive is ready again once its bond states that adhesive; the three joint designs are
matched from a file at their own sizes and a third larger, the gap included. The part-start bank holds five joint statements
(single lap, double lap in inches, doubler, an SLJ in jargon whose thicknesses are not the gap, an overlap changed), held to the
planner's guards by `api/tests/test_part_start_bank.py`; the real model has not been asked them yet.

## Amendment 5, 2026-12-13 (a cutout placed from an airfoil's camber line or a surface; within the plan the founder approved)

**Context.** The library's rib (ADR-0214) puts its spar and lightening holes at y = 0, on the chord line. That is the middle of
the web only for an airfoil with no camber. On the live site the founder asked for "a composite UAV wing rib with a 450 mm chord,
three holes and interfaces for two spars" (2026-12-13, 12:33 PM PT) and asked why the part drawn did not look like that rib. Part
of the answer is that the rib's airfoil should be a size, so that a sentence naming NACA 2412 draws it. Drawn so, the rib's 30 mm
holes cross its lower surface: from 54 % of the chord aft that surface is 14 mm below the chord, and the drawing is refused. Every
number of a move is a sum of the named sizes (amendment 2), and the camber line's height is no sum of them: it is a product of the
chord and the airfoil's camber, along two parabolas. The same is true of the surfaces, where a spar's caps pass through notches in
the rib.

**Options.**
1. Keep the holes on the chord line and give the rib no cambered airfoil. Lost: the airfoil is the first thing an engineer changes
   on a rib.
2. Make each hole's height a named size of its own, and work it out from the camber when the airfoil changes. Lost: a code path for
   one kind of part, and "Make it a NACA 4415" would leave the holes behind.
3. **Chosen:** a cutout in an airfoil sheet may be placed from a line of that airfoil. Its y is then measured from that line at
   the cutout's own x. This is how a CAD program places a rib's holes: on the camber line, or a set distance below a surface.

**Decision.** A cutout `in` a sheet whose outline is an airfoil may state `from`: `camber` (its camber line), `upper` (its upper
surface) or `lower` (its lower surface). Its `at_mm` y, which is still a number or a reference to the named sizes, is then measured
from that line's height at the centre's x. Each copy of a repeated cutout is measured at its own x, so a row of holes follows the
camber line.

How a line's height is found (`part_recipe.airfoil_line`). For a NACA airfoil it comes from the formula: the camber line's own
height, and a surface where it passes over that x as it is drawn (laid off square to the camber line, amendment 8 of ADR-0226). For
an airfoil stated by points it is read straight between the points, with the camber line halfway between the surfaces. The height
moves with the chord and the airfoil's three shares, so a size change (amendment 2) keeps the hole on its line.

What is refused, each in words: a place from a line in a sheet that is no airfoil (a rectangle, a flange), a centre outside the
chord (a row is named by the copy that runs off it), and a `from` that is none of the three. An airfoil with no camber has its
chord as its camber line, so a hole placed from it lies where the same hole placed without `from` lies.

A cutout that crosses the outline is a notch, as before, and a rectangle centred on a surface is the notch a spar cap sits in. The
check that a cut sheet has its outline's area less its cutouts' (the opening of this record) holds such a sheet to
`CUT_CURVE_SHARE` (1e-6 of its outline) in place of 1e-9. The reader integrates a free curve such as an airfoil's surface in a fixed
number of stretches (`part_map.FREE_SPANS`), so the whole outline and the same curve cut in pieces at a notch differ by that
integration's own error. A NACA 2412 rib of 450 mm cut by two notches differs by 8.5e-4 mm² in 16 662 mm²; that difference falls
with more stretches (1.0 mm² at 64, 5.6e-3 mm² at 256), and a cutout lost or cut twice would be thousands of times more.

The fit to a customer's file (ADR-0215, `part_fit.match_design`) solves the named sizes from sums of them. A hole placed from the
camber line of an airfoil with no camber is still such a sum, so the library's rib is fitted as before. A hole placed from a surface
or from a cambered camber line is no sum, so its design is fitted by drawing it (`fit_drawn`), as a design of several walls is. A
notch is not looked for among a file's holes, so a notch placed from a surface leaves the fit by sums as it was.

The part's agents never write a description of their own (they fill a design's sizes or change them), so nothing they read
changes. Agreed with the "Make any STEP part editable by size" thread before it was built (2026-12-13). That thread will rebuild a
hole on a rebuilt rib's camber line as placed from it, so that a rebuilt rib keeps its holes there when its airfoil changes.

**Evidence.** `cd fea && uv run --extra mesh pytest tests/test_part_recipe.py tests/test_part_fit.py`:
- `test_a_cutout_placed_from_an_airfoils_camber_line_or_a_surface_stays_on_it_as_the_airfoil_and_its_chord_change` covers a NACA
  2412 of 300 mm, its shares and chord named sizes. The spar hole at 120 mm is 6.0 mm up, a row of three holes lies each at the
  formula's height, and a notch sits on each surface. Drawn, it has 4 holes and 2 notches, the surfaces are named in pieces
  (`upper/1`, `upper/2`), and the hole is read back 6.0 mm up. Changed to NACA 4415 the hole is 12.0 mm up. With a 400 mm chord
  it is 7.5 mm up. With no camber it is where it was stated.
- Four refusals are tested in words.
- `test_a_rib_whose_holes_sit_on_its_camber_line_is_matched_by_the_sums_or_cambered_by_drawing_it` covers a NACA 0012 rib and a
  NACA 2412 rib, each with every hole on its camber line, drawn at a 600 mm chord with a fourth lightening hole, turned and moved.
  Both are matched and changeable at the sizes drawn. The sums fit the 0012 and say why they cannot fit the 2412.
- `test_a_rib_notched_on_both_surfaces_for_a_spars_caps_is_matched_by_its_holes` is matched by its holes, with the notches' sizes
  kept.
