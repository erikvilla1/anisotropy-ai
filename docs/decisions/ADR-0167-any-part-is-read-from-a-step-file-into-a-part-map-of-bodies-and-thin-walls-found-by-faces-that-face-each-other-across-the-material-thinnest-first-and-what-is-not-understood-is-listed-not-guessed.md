# ADR-0167: Any part is read from a STEP file into a part map of bodies and thin walls, found by faces that face each other across the material, thinnest first; what is not understood is listed, not guessed

- Status: Proposed
- Date: 2026-12-03
- Decided by: Founder, 2026-12-03 ("we need to develop code for what we have been talking about", after asking on 2026-12-02 for "an agentic system where it understands what it is reading" for any customer part, "not hard coded to a wing, or a coupon") | Drafted by: Claude Code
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
