# ADR-0186: The FEA agent reads a part's whole model before it acts: its shape, layups, supports and loads with a rigid body check, the mesh a solve will make and what is missing

- Status: Proposed; slice S1 of the FEA agent (its sight)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 ("Sight and self-checks first", his choice on the FEA agent's order; "the agents need to be able to recreate the model") | Drafted by: Claude Code
- Related: [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files: the FEA agent owns the tool), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list), [ADR-0177](ADR-0177-the-part-agents-tools-are-defined-once-in-the-api-as-the-outside-models-input-with-a-declared-way-to-make-each-routes-body-served-at-v1-part-tools-and-registered-by-the-mcp-server-one-tool-per-entry.md) (the part agent's tools, generated in the MCP server), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup's check the reading starts from), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 3 (the mesh's rules at small features), `fea/src/anisotropy_fea/part_reading.py`, `fea/tests/test_part_reading.py`, `api/tests/test_part_reading_api.py`
- Area: fea, api, assistant

## Context

- The founder chose, on 2026-12-07, to give the FEA agent sight and self-checks before new tools (the FEA deep dive, section 7): a "read the whole model" tool that answers like an analyst's first look at the screen, then checks read into every answer, then the first skills and an exam. The same evening he set the measure: the agents must be able to recreate a model from a team's Abaqus or Ansys input file, and say what they could not recreate.
- What the agent sees today is the part planner's view (`part_planner.part_view`): each wall, the edge groups, the setup by ids and counts. The setup's check (`part_setup.check_part_setup`) names the problems that stop a solve and gives each layup's numbers. Neither says whether the supports hold the part against every rigid motion, what the loads add up to, or how coarse the solve's one-size mesh will be at a hole, and nothing reads them together.
- The part map keeps each edge's middle and length, not its ends.

## Options considered

1. Add the reading to the part planner's view at once: changes what every part plan's model is given, so every part bank's real-model check, before the reading has been used once; rejected for this slice (the orchestrator's stages, slice 3, and S2 decide where the agent reads it).
2. Add the reading to the setup check's answer (`/v1/part-setups`): the page reads that answer, and a check is not a reading; rejected.
3. A reader of its own in the fea package (`part_reading.read_part_model`), behind a route of its own read in a fresh process as a setup is checked, and one tool of the one list that the MCP server registers with no code, owned by the FEA agent; chosen.
4. For the rigid body check, solve the part's stiffness for its zero modes: needs the mesh, so the file and Gmsh, for a question statics answers from the supports' places; rejected for a null space of the rigid motions the held points stop.

## Decision

- `anisotropy_fea.part_reading.read_part_model(part_map, setup, element_size_mm=None)` answers `anisotropy.part-reading.v1`: `shape` (kind, box, each wall's role, shape, thickness and where it comes from, size, area, span over thickness, holes; joins and whether the thickness changes across one; what was not read), `regions` (each layup's walls, plies, angles from side A, materials, thickness, symmetric, balanced, 0 degree direction; walls with none; the criterion), `supports_and_loads` (each with where it acts; the total force and its moment about the middle of the box; the rigid motions the supports leave free and whether the loads push the part that way; walls nothing holds or loads), `mesh` (the size, from the request or the solve's own rule, about how many elements, the shell that will answer, and each hole, curve or narrow wall the one-size mesh is too coarse beside by the solve's own rules), `missing` (what stops the solve: the check's problems, a part free to move, solid walls; what should be said: the check's notes, walls thick for a shell, the coarse features, loads not summed) and `says`, a few plain sentences.
- The rigid body check: each held edge is a straight piece from its middle, held at both ends and its middle (pinned: translations; clamped: translations and turns); the free motions are the null space of t + w x p = 0 over those points, said as translations along a direction or turns about an axis through a point. An edge's direction comes from its wall (a flat wall's normal and the side's facing, or the wall's middle, snapped to the wall's length or width; a curved wall's length for an edge as long as the wall); one whose straightness is not established makes the answer say the motion "may" be free. The solve settles it.
- A wall is said thick for a shell below a span of ten times its thickness, a rule of thumb said as one.
- Nothing names a part, body or wall by the file's name (R-11): the check is given the map without names, and the part's own words are left out when a name found its way into them.
- `POST /v1/part-readings` takes `part_map`, `setup` and optionally `element_size_mm`, reads them by `studio_tool.py part-reading` in a fresh process with none of the service's keys (`LiveSolver.read_part_model`), and answers `read` with the reading or `refused` with why; nothing is kept but the run record's size, digest, state and counts.
- The tool `read_part_model` joins the part agent's tools (`part_tools.TOOLS`, kind `reads`), shown by the MCP server alone and registered there from the list with no code. The FEA agent owns it (`part.read_part_model`). An agent that carries changes may own a tool no planner shows today when the tool only reads; the test says so.

## Why (evidence)

- `fea/tests/test_part_reading.py`: a plate pinned along one straight edge turns about that edge, through the point statics gives, and a pull in the edge's plane does not push it while a push out of the plane does, its moment the force times its arm; clamped along one edge, or pinned along two apart, it cannot move; held nowhere it has three translations and three turns free; a pressure sums to the pressure times the wall's area from the side named; the example wing clamped at its root is held, its curved skin's pressure said not summed; no name of the file appears; the holes too small for the solve's element are said, and a finer size given clears them; walls with no layup and walls nothing touches are listed; a 9 mm layup on an 80 mm wall is thick for a shell; a request that is not one is refused by the check's sentence; the map and the setup are not changed.
- `api/tests/test_part_reading_api.py`: the route's answers, refusals, limits and fresh process with a stand-in tool, and the real tool on the skin panel.
- `api/tests/test_part_tools.py`, `mcp-server/tests/test_part_tools.py`, `test_server.py`, `test_questions.py`: the tool's body is one its route reads; the server registers it with no code and passes the reading on; the part-tools bank asks it.
- No planner's words or tools change: the request comparison over the API suite is in the pull request.

## Consequences

- The FEA agent, an outside model through MCP, and the orchestrator's stages (slice 3) can look at a whole part before acting, and a part free to move as a rigid body is said before a solve instead of failing in it.
- The reading is where S2's self-checks and the recreation reports (a team's input file rebuilt through our tools) add what they find.
- A change to the solve's mesh rules (`part_solve.ROUND_A_HOLE`, `TURN_A_CURVE_DEG`, `FEWEST_ACROSS`, `default_element_size`) changes the reading with it, by import.

## How we will know it was wrong

- A part the reading says is held fails its solve for a rigid motion, or one it says is free solves with balanced reactions (beyond the "may" of an edge whose straightness was not established).
- A mesh the reading says is fine at a hole is flagged by the solve's own mesh check at that hole, or the other way round.
