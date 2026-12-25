# ADR-0167: Any part is read from a STEP file into a part map of bodies and thin walls, found by faces that face each other across the material, thinnest first; what is not understood is listed, not guessed

- Status: Proposed; a hole drawn round, and each edge's curve, each hole's rim and each corner named in the drawing, since amendment 18; four walls meeting at one line are no box beam, and a curved wall another meets sharp is no bend, since amendment 13; a flat solid wall other walls stand on is measured on its whole side, and an end face several walls share gives each its own edge's centre, since amendment 12; a solid wall's edge along a free curve is centred on its curves by length since amendment 8; a flat face bounded by a free curve is integrated along its curves and a curved outline's box turned to its longest reach since amendment 7; a flat wall's outline is traced as loops and its holes and sizes measured on the curves since amendment 6; a file whose stated faces are read as none is refused saying so since amendment 5; surface models, the file's names and the seams where surfaces meet are read since amendment 1; each wall's role and the part's kind are read from the map since amendment 2; a light drawing of the walls is answered beside the map since amendment 3; a wall under a face other walls share is measured and drawn on its own side, and a step joins its neighbours only, since amendment 4; a seam that ends inside a surface (a stiffener running out on a skin) is a tee since amendment 9; a web between two flanges is named an I beam, and tubes joined end to end with a bend a bent tube, since amendment 10; skins with webs standing between them round one cell or more (a wing box whose covers run past its spars, a box of two cells) are named a box beam of skins and webs, since amendment 11; a web shorter than its flanges is no beam, since amendment 14; a strip turned back on itself is said a channel, a Z or a hat by which way each corner turns, and an angle's legs across its section, since amendment 15; a flat solid wall stood on from both its sides at different places is measured on its two sides together, since amendment 16; a file whose faces no product names is read from a copy that adds a nameless product for its shape, since amendment 17
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("we need to develop code for what we have been talking about", after asking on 2026-12-02 for "an agentic system where it understands what it is reading" for any customer part, "not hard coded to a wing, or a coupon"); 2026-12-03 (amendment 1: "Surfaces, names, joins next", on trying the reader on his wing: "our AI needs to understand what it is reading, needs to undesrtand eveything of the part"); 2026-12-03 (amendment 2: "continue with the slices, deploy parallel agents, make no mistakes", the build order naming roles and the part's kind as step 1c); 2026-12-03 (amendment 3: the same words, on slice 4c, the part's page; the workspace layout "Chat right", 2026-11-21) | Drafted by: Claude Code
- Related: `api/src/anisotropy_api/main.py` (`read_part_map`), `api/tests/test_part_map_api.py`, [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md) (the flat panel reader, whose file checks this reuses), [ADR-0146](ADR-0146-a-coupon-or-a-plate-leaves-the-workspace-as-a-step-file-of-one-solid-per-part-at-its-real-thickness-and-the-layup-goes-with-it-as-a-part-table.md), [ADR-0067](ADR-0067-we-build-on-open-source-solvers-our-kernel-stays-the-fast-path-for-flat-linear-laminates-and-new-physics-comes-from-calculix-under-our-composite-layer.md), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), `fea/src/anisotropy_fea/part_map.py`, `fea/tests/part_library.py`, `fea/tests/test_part_map.py`, `fea/tools/studio_tool.py` (`part-map`)
- Area: fea, assistant

## Context

- The founder's plan (2026-12-02, thread "Build a general agent for any customer part"): a customer brings a composite part as a STEP file, with no plies, material or names in it, and asks for a service on it (a static check, a layup, a repair, a bolted joint). The agent must know the part from the file, not from a template.
- On main (0c9cc0a) a STEP file is read only when it is one flat rectangular panel with at most one round hole at its centre (ADR-0147). Every other part is one of three templates (ADR-0116 wing, ADR-0131 repair, ADR-0146 and ADR-0148 coupon and plate), and a one-sentence draft refuses a part no template makes (ADR-0163).
- Composite parts are mostly thin: skins, ribs, spars, frame plates, tubes, a running foot's strip. A shell element stands for such a wall at its mid-surface, with the layup on it (ADR-0067: CalculiX under our composite layer).
- A STEP file states faces and how they bound solids. It does not say which faces are the two sides of a wall, which is the thickness, or which faces are edges.

## Options considered

1. **A part map of thin walls found from faces that face each other across the material (chosen).** Each face is sampled; from each point the face across the material along the inward normal is found and the distance is the thickness. Faces that face each other at one thickness are a candidate wall; candidates are taken thinnest first, and a candidate is a wall when it is at least 5 times as wide as it is thick, or when it runs on smoothly from a wall at the same thickness (a bend). Faces running through a wall's thickness are its edges and the walls of its holes. Pros: works on any solid, needs no feature history, is checked against parts drawn with known facts. Cons: a wall of steeply varying thickness or a solid blade is a block for now.
2. **Mid-surface extraction by the geometry kernel.** OpenCASCADE has no general mid-surface tool; Gmsh offers none. Commercial pre-processors (Abaqus, Ansys SpaceClaim) do it with their own heuristics. Rejected: not available on the open-source stack (ADR-0067).
3. **Ask a language model to read the STEP text.** Rejected: a file is thousands of statements of points and directions; the model would guess the shape, and every number must come from code (ADR-0001).
4. **Solid elements for every part, no walls.** Rejected for thin composite parts: through-thickness meshing of a 2 mm skin needs millions of elements, and plies are placed on a surface. Kept for blocks, in a later slice.
5. **Thickest first, or largest wall first.** Rejected by the J-strip test: a 3 mm strip, 10 to 40 mm wide, bent into a J has two pairs of faces that face each other: its 3 mm faces, and its J-shaped outline faces across its width. Thickest first reads it as a flat plate as thick as the strip is wide. Thinnest first takes the strip, and the outline faces become its edges.

## Decision

Option 1. `read_part_map` (`fea/src/anisotropy_fea/part_map.py`) answers `anisotropy.part-map.v1`:

- `bodies`: each solid, by volume, with its volume, centre, box, walls, faces not read, and `is`: walls, walls and more, or block.
- `walls`: id, body, thickness (or its range when it tapers, up to 10 degrees), shape (flat; curved one way, with its radius; curved both ways), area at the mid-surface, size (length and width), centre, the way side A faces, side A (outer for a bent wall, upward for a flat one: +z, else +y, else +x) and side B, edges (each with its length along side A), holes (round, with the kernel's diameter, or another shape with its size).
- `wall_joins`: smooth (a bend), corner (with its angle), or step (two thicknesses on one face).
- `body_joins`: bodies that touch, and their faces that touch.
- `file_unit`, `unit_checked` (one body: the corners the text states, times its unit, span what the kernel read; otherwise not checked, and said so).

`POST /v1/part-maps` (`{file_base64}`) answers the map through the API, read by `LiveSolver.read_part` exactly as a panel is read (ADR-0147); no chat reaches it yet. The file is checked as ADR-0147 checks a panel (its header, its text in one pass, numbers that cannot be sizes refused, a stated unit read from its text, no other file opened); a file of surfaces alone is refused for having no thickness; at most 500 solids and 4000 faces. The studio tool's `part-map` command writes `part-map.json` in a process of its own, as `step` does.

The test library (`fea/tests/part_library.py`) holds 16 parts drawn with OpenCASCADE, each with the facts the map must state: a plate with two holes, a J-strip, an angle bracket sharp and bent, a tube, a box beam, a bench of three bodies, a block, a dome, a rib on a skin, a stepped plate, a slotted plate, a tapered wall, a turned plate, a frame plate with 64 holes, a pinned lug. Parts a teammate or a customer brings go to a private set under `.local/` (ADR-0042), never this file.

## Why (evidence)

- `cd fea && uv run pytest tests/test_part_map.py -q`: 28 passed in 12.9 s (2026-12-03, Linux, Gmsh 4.15.2): every library part reads to its facts within 1e-6 mm (areas within 1e-6 of their share, volumes 1e-6); the J-strip is three 3 mm walls joined smoothly with its outline faces as edges; a file in inches reads in millimetres; a box 40 mm wide is a block at 8.5 mm thick and a wall at 7.5; refusals name no path.
- `cd api && uv run pytest tests/test_part_map_api.py -rs`: 9 passed (2026-12-03), the last with the real tool reading a plate the product writes (`/v1/coupon-jobs/model`, program step) back to one flat wall 1.46304 mm thick, 123.4 by 77.7 mm, with its 21.7 mm hole. `tests/test_step_read_api.py` and `tests/test_live_api.py` still pass after the reader's code was shared (79 passed, 3 skipped for want of a test database).
- The frame plate with 64 holes (70 faces) reads in 1.8 s; the others in 0.05 to 0.7 s (measured in this container).
- No evidence yet on customer files: the founder's teammates are drawing real parts (2026-12-03); they are the blind set this reader is measured on next.

## Consequences

- The agent and the page can name a customer's walls, their thicknesses, holes and edges, and offer loads and supports on edges, before any template exists for the part.
- A solid blade, a thick lug or a wall thicker than a fifth of its width is a block: it needs solid elements, which no slice offers yet.
- A face several walls could claim, a fillet between walls of different thickness, or a riser of a step is listed under faces not read, so the engineer sees what was not understood.
- A wall's layup reference (side A, and later its fibre direction) comes from this map, so changing how side A is chosen changes where plies are counted from.

## How we will know it was wrong

- On the founder's blind set, more than one part in five that an engineer would model as shells has a wall missing, a wall that is not one, or a wrong thickness.
- A real file of a few hundred faces takes longer than the API's read time to map.
- Engineers rename or regroup most walls before they can put a layup on them.

## Amendment 1, 2026-12-03 (surface models, the file's names and seams)

**Context.** The founder's first real file, his wing with ribs (a private file, on his computer, never committed), is a surface model: 12 surfaces at the parts' mid-thickness, each its own named part ("Upper skin", "Front spar", "Rib 3"), touching but not stitched. It is what the product's own wing export writes (ADR-0116), and how shell models are commonly handed over. The reader of slice 1 refused it: "a surface model has no thickness to read". The names were not read either: the kernel was told to read no labels, because with labels it also reads an assembly's documents and opens the files they name (ADR-0147).

**Options.** (1) Refuse surface models until the engineer thickens them in CAD: rejected, the surfaces are already the mid-surfaces a shell model needs, and the layup gives the thickness. (2) Read each surface as a wall drawn at its mid-surface, and find the seams by cutting the surfaces where they meet (chosen). (3) Find seams by sampling each surface's edges against the others: rejected, it misses surfaces that pass through each other (a spar web through a rib) and gives lengths only to the sampling. For the names: (a) read them with the kernel's labels only from a file whose every word, outside its strings and comments, is on a list of the long entity names a CAD program writes for shapes, assemblies, units, colours and who made the file, none of them a document or an external reference (`_NAMES_SAFE`; chosen). A first guard that looked for the documents' long names was bypassed by their short names (DCMFL for DOCUMENT_FILE), which the kernel also reads: found in review, so the list names what is allowed, not what is not; (b) parse product names from the text and match them to shapes ourselves: rejected for now, an assembly's placements would have to be followed too; (c) no names: rejected, the founder's "understand everything of the part" starts with what the customer called each part.

**Decision.** Option 2 with (a). A surface that is no solid's face is a wall with `drawn_as: "mid-surface"` and no thickness (`thickness_mm: null`: the layup gives it); surfaces that share an edge in the file are one body (`is: "surfaces"`). Its side A faces away from the middle of the part's surfaces when it is curved (out of a wing, out of a tube) and up when flat (+z, else +y, else +x), with `along_normal` saying which side of the surface's own normal that is. Its edges are its outer loop's curves, each with the walls it `meets`; its holes are inner loops, round when one circle (least squares in its plane, to 1e-6 mm). The seams are found last, by an OpenCASCADE fragment of the surfaces: a cut curve bounds one piece of a surface it lies on the edge of and two of one it runs across, so each seam is edge to edge (`smooth` within 1 degree, else `corner` with the angle one surface turns from the other, near 180 where they fold back, as at a sharp trailing edge), a `tee` with its `stem`, or a `crossing`; each with its length and whether the file `stitched` it. Names are the file's text, without control characters and cut to 120 characters, OpenCASCADE's placeholder being no name; the map says whether they were read (`names_read`) and gives the whole part's name (`name`). The unit check now covers one body of surfaces too. A file with neither a solid nor a surface is refused.

**Evidence.** `cd fea && uv run pytest tests/test_part_map.py -q`: 51 passed in 14.9 s (2026-12-03, Linux, Gmsh 4.15.2). The library gained six surface parts: a drilled skin panel, a stiffener on a skin (a tee), an angle (an unstitched corner), a tube surface, a closed box as one stitched surface body (12 stitched corners), and the product's own example wing written by `build_wing_shape`, read back as its skins, spars and 5 ribs at their stations, the skins smooth at the nose and folding back at the trailing edge, both spars standing on both skins along the 2000 mm span and crossing the 3 inner ribs, the root and tip ribs closing the skins, the skins' side A outside the wing. A file that names another document, by the entities' long names or their short ones, is read with no names and the other file is not opened (a named pipe, as ADR-0147's test; with names forced on, both spellings open it). A harmless short name (CRTPNT) only turns names off; a lower-case name, a user-defined entity, a binary value and a name cut by a comment turn them off too. The founder's wing with ribs reads in 2.4 s (2.0 s of it the fragment) as its 12 named walls (skins curved one way, flat spars and ribs) and 38 seams (1 smooth, 5 corners, 20 tees, 12 crossings); without ribs it reads in 0.3 s with the skins' and spars' root and tip edges free (its sizes stay in the private file). `cd api && uv run pytest tests/test_part_map_api.py`: 9 passed.

**Consequences.** A sheet that touches a solid, and seams between solids' walls and surfaces, are not found yet. A closed body of flat surfaces has each side A facing up rather than out. Names follow the kernel's path of names: a name with a "/" in it keeps only what follows its last "/".

## Amendment 2, 2026-12-03 (each wall's role and the part's kind)

**Context.** Amendment 1 reads the founder's wing as 12 named walls and 38 seams, but says nothing of what they are: an agent handed the map still has to work out that W3 is a spar and that the part is a wing, and a name such as "Rib 3" may be wrong or missing (a customer's file often names nothing). The founder asked that the AI "understand everything of the part"; the build order's step 1c is each wall's role and the part's kind, from the shape, with the names checked against it.

**Options.** (1) Leave it to the language model, handing it the map: rejected as the only way, its reading could not be tested or repeated, and every later service (setup, solve, repair) needs the same answer each time. (2) Rules over the map that say what each wall does and what the part is, each with the facts that decided it and what the shape cannot tell (chosen); the model then starts from a tested reading and asks the person only what is open. (3) A classifier trained on labelled parts: rejected for now, there are no labelled customer parts yet; the rules' answers on the library and the blind set are the labels one would need later.

**Decision.** Option 2, in `fea/src/anisotropy_fea/part_roles.py`, run on every map. The map gains each wall's direction (`along`) and the part's own axes (`axes`, principal directions of all its curves with the size along each; a first axis counts as its length when it is at least `LONG` = 1.5 times the second). Each wall gets `role` (`is`, `why`, `name_agrees`): skin, spar, rib, stiffener, leg, bend, box wall, end wall, plate, panel, tube wall, shell, lug, or wall when no rule fits. The part gets `kind` (`is`, `says`, `why`, `open`): plate, curved panel, tube, shell, wing (with `span_mm` and `span_axis`), stiffened panel, box beam, closed box, angle, bent strip, pinned joint, parts that touch, stepped plate, block, or walls. A wing is curved skins along the length meeting each other, spars flat along it standing between two skins, ribs flat across it against the skins; a solid wall meeting another at a corner stands on it (a tee) when its middle lies inside the other's outline by more than its own thickness. The shape decides a role; a name that says otherwise sets `name_agrees` false and becomes an open question, never the answer. What the shape cannot say is always listed as open: the material and layup, which end of a wing is its root, whether parts that touch are bonded.

**Evidence.** `cd fea && uv run pytest tests/test_part_map.py -q`: 53 passed in 15.6 s (2026-12-03, Linux, Gmsh 4.15.2). Every library part carries its expected kind and each wall its role, and the test holds the map to them: the product's example wing reads as a wing 2000 mm long along y, 2 skins meeting at a rounded and a sharp edge, 2 spars, 5 ribs, its names agreeing, the root asked between "Rib 1" and "Rib 5"; swapped names on the stiffened panel are flagged and asked about while the roles stay the shape's; two surfaces crossing in an X, which no rule fits, read as "2 walls joined by 1 crossing" with the part asked about. The founder's wing with ribs (a private file, never committed) reads as a wing of 2 skins, spars and ribs, every name agreeing; without ribs, as a wing with no rib (its sizes stay in the private file). `cd api && uv run pytest tests/test_part_map_api.py -q`: 9 passed.

**Consequences.** The rules know the kinds the library holds; a new kind (a propeller blade twisted along its span, a fuselage frame, a sandwich panel's core) reads as walls with its roles "wall" until a rule for it is written and a library part proves it, and each such part from the blind set is how the next rule is chosen. Directions within `PARALLEL_DEGREES` (20) count as the same way, so a strongly swept or tapered wing may need that rule widened, with a part to prove it.

## Amendment 3, 2026-12-03 (a drawing of the walls, beside the map)

**Context.** Slice 4c puts the part on a page: the engineer brings a STEP file and sees each wall drawn, with what it is. The map holds no surface to draw: a wall is its id, role, size, centre, direction and edges. The map also travels in every setup check, plan, approval and solve request (ADR-0168, ADR-0170, ADR-0171), within the 5,000,000 bytes those take, and its digest is a plan's `base`. The page cannot draw the walls from the file itself: reading a STEP file's surfaces takes the geometry kernel, which runs on the server.

**Options.** (1) Points and triangles inside the map: rejected, every later request would carry them and a plan's digest would change with the drawing. (2) A second route that reads the file again to draw it: rejected, the file would be sent and read twice, and the two reads would have to agree on the walls. (3) A drawing answered beside the map by the same read, from the same Gmsh model (chosen). (4) The page reads the STEP file in the browser with a kernel compiled to WebAssembly: rejected, it adds a second reader whose walls need not be the map's, and megabytes of code to the page.

**Decision.** Option 3. `part_map.read_part` answers the map, unchanged and the same as `read_part_map`'s, and a drawing: `{walls: [{id, positions, triangles}], edges: [{wall, edge, points}], triangles, size_mm, complete}`. Each wall is drawn as its side A: a surface's own face, a solid wall's side A faces. `positions` are x, y, z after each other in mm, rounded to 0.01 mm, a point the wall's faces share written once. `triangles` are three indices into them each. Each edge is one line of points per curve: a surface's edge is its curves; a solid wall's edge is the curves its through-thickness face shares with side A. The triangles are a coarse Gmsh mesh of the model as it was read, made before the surfaces are cut where they meet: frontal-Delaunay triangles of at most the part's diagonal over 40, 12 a full turn where a face curves, the smallest a tenth of the largest, and a hole's small triangles kept round the hole. The drawing holds at most `DRAWING_MOST_TRIANGLES` = 60,000 triangles, about 2 MB of JSON, which a browser reads and draws at once. A mesh past that is made again coarser, at least twice as coarse each time, up to 5 tries. Where even the last is past the cap, the walls past it are listed with no triangles and `complete` is false: the read is never refused for its drawing. A face the mesher leaves empty is drawn from an 8 by 8 grid over its parameters. The studio tool's `part-map` writes the drawing beside the map, and `POST /v1/part-maps` answers it as `drawing`. The run record keeps its counts alone (walls, triangles, edges, `complete`), never a point. The page never sends the drawing back. No theory note is needed: the drawing computes no result, and its points are the file's own surfaces.

**Evidence.** `cd fea && uv run pytest -q tests/test_part_map.py`: 82 passed in 42.89 s (2026-12-03, Linux, Gmsh 4.15.2). Every part of the library is drawn with every wall's triangles; each point lies within 0.01 mm of the wall's side A as the kernel measures it on the file read again; the triangles cover the wall's area within 2 % where side A is the wall's own; each edge's lines are as long as the map says. The 64-hole plate is drawn in 3,370 triangles, and in at most 800 when capped there. The product's example wing is drawn in 4,107 triangles, 114 KB of JSON, with about 0.7 s added to its 1.2 s read. At a cap of 10 its read still answers its map, and the drawing says it is not complete. `cd api && uv run pytest -q tests/test_part_map_api.py`: 10 passed. Among them, the drawing is answered beside the map, the record keeps its counts and no point, and the real tool draws a product plate's side A at its top face.

**Consequences.** A solid wall is drawn by its side A alone: its edges' faces and a block are not drawn, and a solid part looks like its walls' outer skins. A face the mesher could not mesh looks stepped at a trimmed edge. A part past the cap at its coarsest is drawn in part, and the page says so.

## Amendment 4, 2026-12-04 (a wall under a face other walls share; a step joins its neighbours only)

**Context.** A solid stepped on one side and flat on the other (a laminate dropping plies on one face) has one flat face across every step, so that face is a side of every step's wall. The reader took a wall's size and its edges' lengths on side A, its centre as the mean of its two sides' centres, and drew it on side A; and it joined as a step every two walls with a face in common. On a strip flat on top and stepped underneath, every step's wall had the whole strip's length, its centre lay toward the middle of the strip, its long edges were the strip's length, and the two end steps, which share only the top face, were joined to each other. The area was already right: `_area` takes the other side's area where one side is shared.

**Options.** (1) Leave it and list such a wall as a limit: rejected, a setup check, a solve's supports and loads and the page's drawing all read these sizes, centres and edges, so any part stepped on one face would be read wrong. (2) Cut the shared face where the risers meet it before reading: rejected, it changes the faces a setup names and what the page draws, for every part. (3) **Measure a wall on its own side (chosen).** Where a face of one side is shared by another wall and the other side's faces are this wall's own, the size, its direction, the edges' lengths and the holes are read on that own side; the centre is the own side's centre moved half the thickness into the material (a face's normals point out of it); an edge's centre is the middle of where its face meets the own side, moved the same way; and the wall is drawn on its own side. Two walls on one face are joined as a step only when their other sides meet, along a curve or along a face between them that does not reach the common face (a riser; a side face along the whole part reaches it and does not count). A wall with no shared side is read exactly as before.

**Decision.** Option 3, in `fea/src/anisotropy_fea/part_map.py` (`_own_side`, `_mid_shift`, `_wall_centre`, `_drawn_sides`, `_holes`, `_joins`). Side A keeps its meaning (the side facing up, or the outer side of a bend): a setup's plies are still listed from side A. The map's schema is unchanged. It corrects what the map says of a part it already reads, so no founder decision was asked; it goes through the merge desk as a fix.

**Evidence.** `fea/tests/part_library.py` gains a stepped strip (flat on top, steps 2, 4 and 6 mm thick and 30 mm long, 40 mm wide) and sizes and areas for the stepped plate's two walls. `test_a_wall_under_a_face_other_walls_share_is_measured_on_its_own_side_and_joins_only_its_neighbours` holds each step's size 40 by 30 mm, its centre at its own mid-thickness, its long edges 30 mm with their centres there, the two end steps joined to the middle one only, and the drawing on each step's own side covering its area within 2 %. `cd fea && uv run pytest -q tests/test_part_*.py`: 317 passed, 1 skipped (2026-12-04); `cd api && uv run pytest -q tests/test_part_map_api.py tests/test_part_setup_api.py tests/test_part_repairs_api.py`: 33 passed.

## Amendment 5, 2026-12-10 (a file whose faces the kernel reads as none is refused saying so; a reader finding)

**Context.** The NIST check (FINDINGS part 2) found a 1995 file stating a solid refused as "The file holds no solid and no surface,
only 0 curves". The kernel reads a shape through the product that names it (a SHAPE_DEFINITION_REPRESENTATION); a box written without
one is read as empty, without a word from the kernel. Whether that is the NIST file's cause is not yet known: it needs the file.

**Options.** (1) Keep the old words: lost, they say the file holds nothing when it states faces. (2) Add the missing product to a copy
before reading: not now, a file changed before it is read is not the customer's file, and the NIST file's cause is unconfirmed.
(3) Say what the text states and why none was read: chosen.

**Decision.** When the kernel reads no surface from a file whose text states faces (`ADVANCED_FACE`, `FACE_SURFACE`), the refusal
says how many it states and that none could be read, and, when the file has no SHAPE_DEFINITION_REPRESENTATION, that no product
names their shape (`part_map._unread_faces`). A file of curves alone is refused as before.

**Evidence.** `test_a_file_whose_faces_no_product_names_is_refused_saying_so_not_as_empty`: a 100 x 50 x 2 box written with its
SHAPE_DEFINITION_REPRESENTATION left out is refused as stating 6 faces with that reason; the same box with it reads.

## Amendment 6, 2026-12-11 (a flat wall's outline traced as loops; holes and sizes measured on the curves; within the plan the founder asked to deploy, ADR-0226)

**Context.** Rebuilding a part as named sizes (ADR-0226) needs each flat wall's outline in order, piece by piece, which the map did
not state. And three measures sampled curves sparsely: a hole that is not round took its extents and centre from 16 points a curve
(a slot's length moved by 0.02 mm with how its rim was split), and a flat wall's length and width from 9 points a curve (a 200 mm
disc read 194.4 mm).

**Options.** (1) Leave the map and trace outlines in the rebuild from the file: the rebuild then needs the file, and the page holds
the map. (2) Trace in the reader and state `loops` in the map: chosen. For the measures: (a) more points everywhere, slow on a large
part and still a sampling; (b) a hole's rim every 0.05 mm with its centre the middle of the rim's length, and a wall's two sizes by
the farthest reach of its curves, sampled and sampled again round the best sample: chosen.

**Decision.** Each flat wall gains `loops` (null for a bent wall): its outline at its mid-surface first, then a loop per hole, each a
list of `line`, `arc` or `curve` pieces counterclockwise seen from side A; an outline piece names its edge, a hole loop its hole
(`_loops`, `_piece`, `_circle_within`). A hole that is not round is measured by `_rim`; a flat wall's length and width by `_reach`.

**Evidence.** `fea/tests/test_part_rebuild.py` (rebuilds drawn again within 0.01 mm of solid and surface files); `fea/tests/test_part_map.py`
passes; the part agent's maps (`tests/fixtures/part-agent/`) were written again: their walls gain loops and the product wing's ribs
read 422.7532 mm (9 points a curve gave 422.7490).

## Amendment 7, 2026-12-11 (a flat face bounded by a free curve is integrated along its curves; a curved outline's box is its own wherever the file lies; within the plan the founder asked to deploy, ADR-0226)

**Context.** Rebuilding a customer's cambered rib (ADR-0226 amendment 8) proves it by drawing it again and comparing the two maps
within 0.01 mm. Two of the map's measures failed that for reasons of the reader, not of the part:
- A face's area and centre came from the kernel (`occ.getMass`, `getCenterOfMass`), which integrates with a fixed rule along each
  curve: exact for lines and circles, not for a long free curve. A NACA 0012 rib of 450 mm chord drawn as one spline round its nose
  read 16 674.5 mm2; the same curve cut at the nose read 16 647.5 mm2, as a dense shoelace sum of the curve gives. The product wing's
  ribs read 13 331.88 mm2 where the dense sum gives 13 330.58 mm2.
- A flat wall's box was the smallest among the file's own axes, the sampled points' principal direction and its straight edges. A
  cambered airfoil's trailing edge is not square to its chord when drawn as its definition draws it, so the file's axes won when the
  chord lay along x and something else when the file was turned: 300.048 by 36.479 mm against 300.042 by 36.764 mm for one rib.

**Options.** For the area: (1) mesh each face and sum the triangles: slow, and a sampling still; (2) integrate a flat face with a free
curve along its boundary (Green's theorem) with Gauss points over short stretches of each curve: chosen; faces of lines and circles
keep the kernel's exact answer. For the box: (a) the smallest box over the edges of the outline's hull: placement-free, but it turns a
cambered rib a degree or more off its chord, and a rib's layup takes 0 degrees along the way its wall runs; (b) the outline's straight
edges and its longest reach (its two points farthest apart, found on the curves, near enough its chord), each box measured on the
curves: chosen.

**Decision.** `_area_and_centre` integrates a flat face bounded by any curve that is not a line or a circle along its curves
(`FREE_SPANS` = 512 stretches a curve, `GAUSS_POINTS` = 4); the drawing (`part_recipe`) records its walls' areas and centres the same way,
so what it reads back agrees; so do the solve's check that a file is its map (`part_solve._check_against_map`) and the finding of a drawing's walls by their centres (`part_replace`). `_rectangle_along` turns the box of an outline with such a curve only to its straight edges and to its
longest reach (`_longest_reach`: the farthest pair among the hull corners of `HULL_SAMPLES` points a curve, each end sought again along
its curve), measuring each candidate on the curves (`_reach`). Other walls are read as before.

**Evidence.** `fea/tests/test_part_map.py`: a NACA 4415 of 450 mm drawn as one spline, as one cut at the nose and as two reads one area within 0.02 mm2 of a dense sum of its outline and one centre within 0.0002 mm (`test_a_flat_wall_bounded_by_long_splines_reads_one_area_and_centre_however_its_outline_is_split`), and the same box turned with the file, to 0.00001 mm (`test_a_curved_outlines_box_runs_along_its_longest_reach_wherever_the_file_lies`). Measured: a NACA 0012 of 450 mm as one spline read 16 674.46 mm2 by the kernel against the definition's 16 647.53 mm2, which it reads now; so the library's flat wing rib fills 0.685 of its box, not 0.686, and its file states 0.68 (it stated 0.69). The product wing's ribs read 13 330.58 mm2 (a dense sum gives 13 330.58; the kernel gave 13 331.88), their 0 degrees along the chord to 0.999998, and the wing fixtures that hold its map were written again. The solve's check that the wing's file is its map had kept the kernel's area and refused the wing's own shape ("wall W5 is not where the map put it", `fea/tests/test_wing_as_part.py`, two tests); it reads the map's area now and they pass. The fea part set: 522 of 523 passed, and the one that failed (the rib's stated fill) passes with its file corrected.

## Amendment 8, 2026-12-11 (a solid wall's edge along a free curve is centred on its curves; within the plan the founder asked to deploy, ADR-0226)

**Context.** A solid wall's edge took its centre from its side face: the kernel's centre of that face (`occ.getCenterOfMass`), or, on
a wall one of whose sides other walls share, the mean of points at equal steps of its curves' parameter, moved to the mid-surface.
For a face along a long spline neither is the curve's middle: a NACA 4415 rib of 600 mm, 3 mm thick, drawn as one spline round its
nose, read its curved edge at (294.405, 16.229) mm where the curve's own middle by length is (293.917, 16.309), 0.49 mm away, so its
rebuild could not be proved against our drawing of it (ADR-0226 amendment 9). Sheets were right: their edges are the curves themselves.

**Options.** (1) Integrate the side face ourselves: a face's surface is not flat, and Green's theorem (amendment 7) does not apply.
(2) **Chosen:** an edge whose curves are not all lines and circles takes the middle of its curves on the own side by length (the
kernel's centre of each curve, weighed by its length), moved off that side as the face's centre lies off it (or by the shared side's
shift). (3) Use the curves' middle for every edge: lines and circles are already exact, and every map's numbers would move for nothing.

**Decision.** `part_map._holes` centres such an edge by `_curve_centre`; edges of lines and circles are read as before.

**Evidence.** Measured with the kernel on that file: the side face's centre (294.405, 16.229, 1.5) mm, each of its two curves' centre (293.917, 16.309) mm; our drawing's upper and lower edges together (293.917, 16.309) mm. The rib proves with this amendment (`fea/tests/test_part_rebuild.py`, the 600 mm solid case). The fea part set, whose maps of solid parts with lines and circles are checked against kept files: 527 passed, none of those maps changed.

## Amendment 9, 2026-12-11 (a seam that ends inside a surface is a tee; within the plan the founder asked to deploy, ADR-0226)

**Context.** Where surfaces meet, `_seams` cuts them (an OpenCASCADE fragment) and names each curve they share by how many pieces of
each it bounds: one of a surface it ends on, two of one it runs across. A wall standing on part of another, its edge ending inside the
other's face (a stiffener that runs out on a skin, a rib over part of a panel), cuts that face nowhere: the face stays one piece and
keeps the edge inside it, embedded, so the curve bounded no piece of it and the two walls were read as not joined at all. Found
building ADR-0226 amendment 15: a 200 mm blade standing on the middle of a 400 mm skin was read as two walls, "not all joined into
one part", and the part as two bodies of surfaces.

**Options.** (1) Leave it: a customer's stiffened panel whose stiffeners stop short of its edges would be read as loose walls, and an
agent would say so. (2) Cut the skin along the curve ourselves: the kernel already keeps it, and a cut would change the surface the
map measures. (3) **Chosen:** a curve the kernel keeps embedded in a piece is a seam of that piece, which lies on both sides of it as
of a curve it runs across, so the wall whose edge it is meets the other as a tee, the stem the wall that ends there.

**Decision.** `part_map._seams` takes each piece's embedded curves (`gmsh.model.mesh.getEmbedded`) with its boundary curves; a piece
that holds a curve embedded does not end there. Nothing else in a map changes.

**Evidence.** `fea/tests/test_part_map.py`: the blade 200 mm long on a 100 x 400 mm skin is a tee 200 mm long, its stem the blade,
90 degrees, the skin's edges free, and the part a stiffened panel. The fea part set (map, recipe, rebuild, fit, onto, replace, joint,
airfoil file, designs, standing): 494 passed; no kept map changed.

## Amendment 10, 2026-12-11 (an I beam and a bent tube are named; within the plan the founder asked to deploy, ADR-0226)

**Context.** The part reader named an I-section cantilever drawn for meshing (each flange split at the web) "walls": "5 walls joined
by 4 corners, 2 smooths", "no rule of a known kind fits it"; an I beam whose flanges are single walls with the web standing on them
read the same way ("3 walls joined by 2 tees"). A round tube bent a quarter turn between two straight lengths read as "a bent strip:
0 straight parts and 3 bends", its straight lengths called bends. FINDINGS row 163 (design library D4). Every wall of such parts had
the role "wall", so an agent asked to lay up "the flanges" had no wall the map called one.

**Options.** (1) Leave the parts as walls and let the agent work them out from sizes: every agent would do it its own way, and the
words a customer uses (web, flange, elbow) would name nothing in the map. (2) One kind per section (I, H, T, channel, Z): a T already
reads as a stiffened panel and a channel as a bent strip, which the agents and the design library use; renaming them would change
what is answered for parts that work today. (3) **Chosen:** two kinds added where the reader had none: an I beam (an H beam when its
flanges are about as wide as it is deep), and a bent tube; the kinds already named stay as they are.

**Decision.** `part_roles._beam`: every wall flat and along the part's length, the walls joined smoothly into one plane grouped, three
groups: one wall, the web, and two flanges, each either one wall the web stands on (a tee) or two pieces at a corner with the web on
its two sides; the flanges parallel, the web square to them, nothing else joined. It says the length, the web's depth (the distance
between the flanges' planes, kept as `depth_mm`) and the flanges' widths, that a flange is drawn in two pieces, and "an H beam" where
the narrower flange is at least 0.9 of the depth wide. Roles `web` and `flange`; a name with "web" or "flange" agrees with them.
`part_roles._bent_tube`: walls each curved and closed round on itself (a surface's two edges; a solid's free end faces with the walls
joined to it, two in all), joined end to end in one open chain, with at least one bend (a wall curved both ways) or sharp corner;
roles `tube wall` (straight lengths) and `bend`; a name with "tube", "pipe" or "elbow" agrees. The design library's list of kinds
(`api/src/anisotropy_api/design_library.py` `KINDS`) gains both.

**Evidence.** `fea/tests/test_part_map.py`: the library's I beam (`library/fe-examples/i-beam-loaded-at-its-tip.step`) reads as an I
beam 200 mm long, its web 40 mm deep between two flanges 20 mm wide, each drawn in two pieces; an I beam of whole flanges 60 and 80
mm wide, and one with flanges as wide as its depth (an H beam), read so; a T stays a stiffened panel, a channel a bent strip, and a
box of skins past two spars stays walls. An elbow drawn as three surfaces, and as a solid 2 mm thick, reads as a bent tube 40 mm
across with 2 straight lengths and 1 bend. A named I beam of five surfaces joins the reader's library of parts (`fea/tests/
part_library.py` `i-beam-surfaces`) and the part agent's maps (`tests/fixtures/part-agent/i-beam-surfaces.json`); no other kept map
changed. Two questions join `tests/assistant-questions/part-agent.json` (111 in the part planner's bank): a layup for "the web" and
another for "the flanges", and a force on "the web's free end" alone; their real-model check is owed.

## Amendment 11, 2026-12-11 (a box beam of skins and webs is named; within the plan the founder asked to deploy, ADR-0226)

**Context.** The part reader named a box beam only where its walls along the length form one ring, each joined at a corner to two
others (`_box`, amendment 2). A box whose skins run past its webs, as a wing box's covers run past its spars, read as "4 walls joined
by 4 tees", "no rule of a known kind fits it", and asked the customer what the part is; so did a box with a web inside it (two
cells), one whose skins are drawn in two pieces where a web stands, and one with a blade on a skin. A file checked for the any-STEP
rebuild (a wing box of flat skins and two spars, 2026-12-11) read so. Every wall's role was "wall", so an agent asked to lay up "the
spars" or press "the upper skin" had no wall the map called one.

**Options.** (1) A ring rule widened to take tees: a ring has no skins and webs, so the walls a customer names would still name
nothing. (2) A wing kind for flat skins: `_wing` reads curved skins round an aerofoil, and a box of flat skins is a beam whether or
not it sits in a wing. (3) **Chosen:** a box of skins and webs: two families of parallel walls square to each other, one the skins,
the other webs standing between two skins either side of them, closing round at least one cell; the four-wall ring keeps its kind
and its roles as before.

**Decision.** `part_roles._skins_and_webs`, tried by `_box` where its ring rule does not fit: every wall flat; the walls along the
length, those joined smoothly in one plane taken as one (a skin drawn in pieces); the joins among them (corners and tees) closing round
at least one cell (joins less walls plus one, kept as `cells`); two families of walls by their normals, within 20 degrees square to
each other. One family is the skins and the other the webs where each web is joined to exactly two skins on either side of it, or
stands on one skin and nothing else (a stiffener); each skin is joined to two webs or more and to no skin. Where both families read
so, the webs are the family that stands on the other (tees), then the larger; then the family whose first wall comes first. Walls
across the length at the ends are end walls, two of them a closed box, as before. It says the length, how many skins, webs and cells,
that the skins run past the webs (every web standing on them), the stiffeners and that a wall in pieces counts as one. Roles `skin`,
`web` and `stiffener`; a name with "spar" now agrees with `web` as well as `spar`. A part shorter than 1.5 times its width has no
length (amendment 2) and is still read as walls.

**Evidence.** `fea/tests/test_part_map.py`: a box 800 mm long of two skins and two webs 30 mm in from their edges reads as a box beam
of 2 skins and 2 webs, 1 cell, the skins running past the webs; a box with a web inside reads 3 webs and 2 cells, and the same with
each skin in two pieces at the web says the pieces count as one and names each skin by its pieces (W1+W3 and W2+W4); a box with a blade on a skin
reads 1 stiffener; a ring of four walls stays four box walls; a web leaning 27 degrees off square leaves the part walls. A named
wing box of four surfaces, its webs named front and rear spar, joins the reader's library of parts (`fea/tests/part_library.py`
`wing-box-surfaces`) and the part agent's maps (`tests/fixtures/part-agent/wing-box-surfaces.json`); no other kept map changed. Two
questions join `tests/assistant-questions/part-agent.json` (113 in the part planner's bank): a layup for "the spars" and another for
"the skins", and a pressure on "the upper skin" alone; their real-model check is owed.

## Amendment 12, 2026-12-11 (a wall other walls stand on is measured on its whole side; within the plan the founder asked to deploy, ADR-0226)

**Context.** A flat solid wall is measured on side A, its upward face, unless a face of side A is one another wall shares
(`_own_side`, the face over a step in thickness). A solid T's flange has the web standing on its side A, and the web's foot cuts that
side into two strips. The flange was measured on them: its outline the larger strip and a "hole" loop the smaller one (named by an
edge, "E2", in the part agent's kept T-joint map); its area the mean of its sides, short by half the web's foot (19 800 mm2 for a
200 x 100 skin); its end edges 196 mm long, where the strips meet the end face, at that face's centre (5.67 mm up a 4 mm skin). The
end face of a T, an angle or a box beam is one face through every wall's thickness, so each wall's end edge took that face's centre:
the web's ends 5.67 mm up where its middle is 24. Found building ADR-0226 amendment 19 (a solid of walls meeting sharp, rebuilt at
its mid-surfaces), where the strip outline could not be carried.

**Options.** (1) Leave the reader and carry the strips: the hole loop is no hole, and the agent reads the map. (2) Measure every
flat wall on its larger side: a wall with bevelled edges has a larger side and its mid-surface is the mean. (3) **Chosen:** a side is
not the whole wall (`_partial`) where it is bounded by more loops than the other side: a foot standing on it cuts it apart or leaves
a hole the other side does not have. The wall is then measured on the other side, as it already is under a shared face: its outline,
edges, holes and size there, its area that side's, its centre that side's moved half its thickness into the material. An edge whose
face several walls' edges share (`common`) takes the middle of where it meets the wall's own side, moved half the wall's thickness in.

**Decision.** `part_map._partial` and `_loop_count` (loops of a side's boundary curves joined at their points) choose the side; `_area`,
`_mid_shift`, `_wall_centre` and `_own_side` take the partial side, and `_holes` the common end faces. `_drawn_sides` reads the same
choice from the map and the file open in the kernel, so the drawing draws each wall on the side it is measured on. A wall with walls
standing on both its sides (a cross) is unchanged: neither side is whole, and its outline is still the larger piece with a loop that
bounds no hole (FINDINGS).

**Evidence.** `fea/tests/test_part_rebuild.py`: solid T, T off its middle, I beam, box, box with a web, angle, channel and T with a
hole in its flange, each turned anywhere, read with their flanges whole and are rebuilt and proved (ADR-0226 amendment 19). The part
agent's kept T-joint map changes (`tests/fixtures/part-agent/t-joint.json`): its skin 20 000 mm2, one outline loop, end edges 200 mm
at its mid-thickness, the rib's end edges at its mid-height; no other kept map changed. fea part set: 873 of 874 passed before that
map was written again.

## Amendment 13, 2026-12-11 (a cross is no box beam, a fin on a tube no bent strip; within the plan the founder asked to deploy, ADR-0226)

**Context.** Checking solids for ADR-0226 amendment 19 found two misreadings. A skin with a blade standing on each side of it at
one place (a cross), one solid, is read as four walls: the skin in two halves and the two blades, each joined at a corner to two
others where all four meet. The ring rule (`_box`, amendment 2) asks only that each wall is joined to two others round a connected
loop, so it read "a box beam: 4 walls round its section". A fin standing on a tube, one solid, is the tube's curved wall and the
fin joined at a corner; the strip rule (`_strip`) gave every curved wall the role "bend, joining two straight parts smoothly" and
read "a bent strip: 1 straight part and 1 bend". Neither part encloses a cell or bends.

**Options.** (1) Name new kinds (a cruciform, a finned tube): no customer has sent one, and a kind is a promise of roles the
agent will act on. (2) **Chosen:** let each rule check the fact its name states. A ring round a cell has each wall in a plane of
its own (`_in_one_plane`: two parallel walls whose mid-surfaces lie within half the thicker's thickness of each other close round
nothing); a bend is joined smoothly to every wall it meets. A part that fails both falls through to "walls", which says what it
found and asks the customer what the part is.

**Decision.** `part_roles._box` sends a ring with two walls in one plane to `_skins_and_webs`, which does not read the cross
either (its blades stand between skins on one side of them); `_strip` reads no chain where a curved wall meets a wall sharp.

**Evidence.** `fea/tests/test_part_map.py`: the cross reads four walls of kind "walls"; the finned tube reads a curved wall and a
flat one, kind "walls", no bend. Every part of the reader's library keeps its kind and roles; no kept map changed (part map,
reading, rebuild and fit tests: 315 passed). No bank question's part changes kind.

## Amendment 14, 2026-12-12 (a web shorter than its flanges is no beam; within the plan the founder asked to deploy, ADR-0226 amendment 21)

**Context.** Drawing stiffeners that run out for ADR-0226 amendment 21 found that a T stiffener (a blade and a cap on it) standing on
part of a skin's length reads as "an H beam 400 mm long: a web 40 mm deep between two flanges 40 and 200 mm wide". The beam rule
(`_beam`, amendment 10) asked that the web stands between two flanges and that every wall runs along the part, not that the web runs
their length; the web here is 250 mm long on a 400 mm skin.

**Options.** (1) A new kind for a stiffener with a cap on a skin: whether a T on a skin is a stiffened panel or an I beam of unequal
flanges is a question of what it carries, not of shape, and it is left as read for whole-length parts. (2) **Chosen:** let the rule
check the fact its name states: a beam's web runs its flanges' whole length, each flange's length within `WHOLE_LENGTH` (1 % of
the part's length) of the web's. A part that fails falls through to the rules after it; this one reads "walls" and asks what the part is.

**Decision.** `part_roles._beam` skips a web whose length differs from a flange's by more than 1 % of the part's length.

**Evidence.** `fea/tests/test_part_recipe.py`: the T stiffener running out reads kind "walls"; a blade running out, flush with an end
or beside a whole one reads "stiffened panel". The library's I beams and the solid I beam keep their kind (part map, reading, rebuild
and fit tests).

## Amendment 15, 2026-12-12 (a Z stringer is no U, a hat is named, an angle's legs are said across its section; within the plan the founder asked to deploy)

**Context.** The findings list (row "Part kind: a Z-section read as a U", practice step E) found that `_strip` named any open chain
whose end walls face the same way "a strip turned back on itself (a U or a J)": it compared the end walls' facings only, not which
way each end turns. A Z stringer drawn with the product's own `profile` move, and a hat, were told to the customer as a U. The same
rule said an angle cleat 40 x 50 mm in section and 150 mm long had "two legs, 150 and 150 mm long": each leg's size along the way the
wall runs longest, which for a cleat longer than its legs is its length.

**Options.** (1) New kinds (a Z section, a hat section, a channel): a kind is a promise of roles the agents act on and every rule
after it sees it; the shape is a bent strip either way. (2) **Chosen:** keep the kind and say what it is. Where the flat walls of the
chain all run along one way (a section swept along a length, `_section_way`), each wall is its segment across the section and the
turn at each corner is read about that way (`_turns`). Three parts turning one way are a channel (a U, a C or a J), turning opposite
ways a Z, each a web between two flanges; five parts turning out, in, in and out are a hat, a crown on two webs with a flange (its brim)
either side. An angle says its legs' widths across its section and its length along it. A chain with no one way keeps the words it had.

**Decision.** `part_roles._strip` reads the chain in order from one end and, for a chain turned back on itself, says "a Z section 500
mm long along y: a web 30 mm deep, its flanges 15 mm wide turning opposite ways from it", "a channel (a U, a C or a J) ...", or "a hat
section ...: a crown 20 mm wide on two sides 25 mm high, a brim 15 mm wide either side", with the turn in `why` and roles web, flange
and crown (a wall named "crown" agrees with its role). An angle reads "an angle 150 mm long along y: two legs 50 and 40 mm wide, their
planes 90 degrees apart". The kind stays "bent strip" or "angle".

**Evidence.** `fea/tests/test_part_recipe.py`: an angle, a Z, a channel with unequal flanges and a hat drawn by `profile` say so, and
a cleat longer than its legs says its legs. `fea/tests/part_library.py`: a Z stringer of three surfaces (`z-stringer-surfaces`) reads
its facts, web and flange roles named by the file and by its shape; its map is the part agent's fixture
(`tests/fixtures/part-agent/z-stringer-surfaces.json`) and the part-agent bank holds two plans on it (`api/tests/test_part_plan_questions.py`).

## Amendment 16, 2026-12-13 (a flat wall stood on from both its sides is measured on both together; within the plan the founder asked to deploy, ADR-0226 amendment 22)

**Context.** Amendment 12 measured a flat solid wall on its other side where walls stand on one side (a web's foot on a flange), the
side bounded by more loops not being the whole wall. A skin with blades standing on both its faces at different places (a blade on
each face apart, two on one face and one on the other) has neither side whole: each lacks the feet of the blades on it, where the other
side runs on under them. Its sides were bounded by as many loops, or the side with more was set aside for one no more whole, and the
wall was measured on one side: its outline that side's larger strip with a loop for the other strip, named by an edge as if a hole,
its area the mean of its sides', its end edges 97 mm long on a 100 mm skin. `_mid_sharp` took the loop for a hole and the rebuild said
"The cutout cutout ... lies outside it".

**Options.** (1) A polygon union of the two sides' outlines (a geometry library): the pieces' arcs and the edges they bound would be
lost and found again. (2) Cut the solid at the wall's mid-plane: a boolean in the kernel for each wall, and the cut runs on into the
walls standing on it. (3) **Chosen:** each side's curves that bound one of the wall's own edges or holes are pieces of the outline,
and those that bound a foot (a face of another wall) are not; moved onto the mid-surface, the straight pieces along one flat edge are
joined where they overlap or meet, a curved edge or a hole's rim is taken from a side that bounds it as wholly as the other, and the
pieces are chained into loops as one side's are.

**Decision.** `part_map._both_sides` answers those pieces for a flat wall both of whose sides have a foot and no face of which another
wall shares; `_closed` (factored out of `_loops`) chains them. Where they close round more than the wall's own side's area, the wall's
loops, area and centre are theirs (`_measured`, with `_loop_measure` and its exact arc segments), its size is measured on both sides'
curves (`_rectangle_along`'s `also`), and each edge's length, and a straight edge's middle, are its pieces' (`_edges_measured`). Where
they do not close (each piece of a cross's skin ends at the blades on both its faces at one place; a leg ends at a corner) the wall
is measured as before. `part_recipe._mid_sharp` refuses a loop whose label is no hole of the wall, not only a loop with none.

**Evidence.** `fea/tests/test_part_map.py`: a 400 x 100 x 3 skin with a 30 mm blade on its upper face at the middle and a 20 mm one
under it 80 mm across, and one with two blades over it and one under it between them, each with an 8 mm hole, read 40 000 mm2 less
the hole, centred so, 400 x 100, its outline four edges and the hole's loop alone, its ends 100 mm long at their middles (before:
38 800 mm2, the larger strip and a loop named E1, ends 97 mm). `fea/tests/test_part_rebuild.py`: both rebuild and prove (ADR-0226
amendment 22). No kept part map changed (the part map, recipe, rebuild, fit and design tests pass unchanged).

## Amendment 17, 2026-12-13 (a file whose faces no product names is read, from a copy that names its shape; within the plan the founder asked to deploy)

**Context.** Amendment 5 refused a file whose faces the kernel reads as none, saying no product names their shape, and set aside
reading it from a copy with a product added: the NIST file's cause was not yet confirmed, and a file changed before it is read is not
the customer's file. The cause is now confirmed on the file itself (FINDINGS row "a 1995 AP203 solid read as holding nothing",
2026-12-11): 32 faces in one MANIFOLD_SOLID_BREP under an ADVANCED_BREP_SHAPE_REPRESENTATION, and no PRODUCT and no
SHAPE_DEFINITION_REPRESENTATION. A customer's file from such an exporter was refused whole although its shape is plain to read.

**Options.** (1) Keep refusing: the customer would have to export the file again from a program that may no longer exist. (2) Tell
the kernel to read representations without products: Gmsh offers no such setting. (3) **Chosen:** read a copy that adds, after the
file's own entities, one nameless product for each representation of a shape (an advanced, faceted, manifold-surface or bounded-surface
one; a bare SHAPE_REPRESENTATION only where none of those is there). A product states nothing of the shape, only that it is a part,
so every face, edge and size read is the file's own; the file itself is not changed.

**Decision.** `part_map._named` writes the copy when the kernel reads no surface, the text states faces and no
SHAPE_DEFINITION_REPRESENTATION, the text ends as a file does, and it holds at most `MOST_BODIES` representations; `_read` reads the
copy from a temporary folder with names off (there are none to read: `names_read` is false). Otherwise, or where the copy too reads as
nothing, the refusal is amendment 5's. The unit is read and checked on the file's own text, as before.

**Evidence.** `fea/tests/test_part_map.py`: a 100 x 50 x 2 plate and a 100 x 50 sheet written with their SHAPE_DEFINITION_REPRESENTATION
left out read the same walls and bodies as with it, their unit checked, no name read, the file unchanged; with their representation
left out too, they are refused in amendment 5's words. Locally (not in the repository, the file kept by the data thread): the NIST
design2 file now reads, in inches, its unit checked, as 3 walls joined by 1 step and more.

## Amendment 18, 2026-12-13 (a hole is drawn round, and the drawing names each edge's curve, each hole's rim and each corner; within the plan the founder asked to deploy)

**Context.** The founder, on a 450 mm rib drawn from the design library (2026-12-13): "i also see the shape of the holes not being exactly circular", and he expects to select a hole, an edge or a corner on any part and see what it is, as a wall's readout says today, and to change a hole's diameter there. The part's shape and its solve hold each hole as the kernel's true circle; only the drawing beside the map was coarse: amendment 3 drew it with Gmsh's `Mesh.MinimumCirclePoints` at 12, so a hole's rim was a 12-sided polygon. And the drawing held each wall's edges as lines but no hole's rim, no corner, and nothing of what an edge's curve is, so the page had nothing to name a hole, an edge or a corner by.

**Options.** (1) Leave the drawing and let the page smooth the rims: the page would draw a shape the reader did not read, and still could not tell a hole's rim from a wall's outline. (2) Name holes, edges and corners in the map: the map is what the agents read, so every planner bank would need asking again, for words the page alone uses. (3) **Chosen:** the drawing, which no agent reads (the MCP server leaves it out, `part_tools.LEFT_OUT`), draws a circle with 48 sides on its first try and names what the page picks.

**Decision.** `_tessellate` sets `Mesh.MinimumCirclePoints` to `DRAWING_CIRCLE` (48) on the first try, halving on each later try down to `DRAWING_CIRCLE_LEAST` (12), and 4 on the last, so the triangle cap still holds. It keeps each curve's kind (`_curve_kind`: "straight", "arc" with its radius, or "curve"; a kernel circle is an arc, a kernel line or a curve whose points lie on the line through its ends is straight) and its two ends with the directions it leaves them in (`_curve_ends`). `_drawing` adds `is` (and `radius_mm` for an arc) to each edge line; `holes`, each hole's rim as one closed line (`_chained`: its curves laid end to end), by wall and hole id; and `corners` (`_corners`): each point where the ends of two of a wall's edges meet, with the two edges and the angle between the directions they leave it in, none where they run on into each other within `SMOOTH_DEGREES` (a side cut in two, a rounded corner's arc). The map is unchanged.

**Evidence.** `fea/tests/test_part_map.py`: a 100 x 50 x 2 plate's 20 mm hole is drawn with at least 48 distinct rim points (23 before); the plate and a sheet with rounded corners name 4 straight edges, and 4 arcs of radius 5 for the sheet, one closed rim round the hole on its circle, 4 corners at 90 degrees on the plate and none on the sheet. Read on every part of the test library: each hole has its rim, the product wing 21 corners and 14 curved edges, the tube and the dome only arcs and no corner. The frame plate's 64 holes take its drawing from 3,370 to 6,664 triangles and 0.4 to 2.0 s; the product wing is unchanged at 4,107.

## Amendment 19, 2026-12-25 (a part of flat walls has its axes along its largest wall's sides; found while building ADR-0237)

**Context.** The map's first axis is where the 0 degree direction of a layup points when the engineer names none, and it is the principal direction of points along the part's curves. Every hole that is not in the middle turns it: on a 400 by 250 mm plate with one 20 mm hole near a corner it lay 4.6 degrees off the plate's own long sides. So a layup stated without a direction was solved turned by that much, and nothing on the page said so.

**Options.** (1) Leave holes out of the points: a part cut by a notch or a scalloped edge would still turn. (2) Always take the largest wall's longest side: a wing's skin or a bracket's web would move the axes of parts that read well today. (3) **Chosen:** keep the principal directions as they are, and lay them along the largest wall's own sides only where they already lie near them and the wall has a straight side to follow.

**Decision.** `part_map._along_the_plate`: on a part whose walls are all flat, where the largest wall has a straight side along its length at least half as long as the wall, and the principal directions lie within `TURNED_BY_CUTS` (10 degrees) of the wall's length, width and normal, the axes are those three, longest first, each with the part's size along it. Every other part keeps the axes it had.

**Evidence.** `fea/tests/test_part_map.py`: that plate, as drawn and turned 30 degrees in its plane, has its first axis along its long side within 1e-6, and its sizes 400 and 250 mm. The rest of the file's parts read the same axes as before.
