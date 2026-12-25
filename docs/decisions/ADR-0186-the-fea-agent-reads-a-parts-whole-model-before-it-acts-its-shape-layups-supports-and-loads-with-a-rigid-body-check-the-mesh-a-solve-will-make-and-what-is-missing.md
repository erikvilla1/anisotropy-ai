# ADR-0186: The FEA agent reads a part's whole model before it acts: its shape, layups, supports and loads with a rigid body check, the mesh a solve will make and what is missing

- Status: Proposed; slice S1 of the FEA agent (its sight); amendment 1 (slice S2, its self-checks); amendment 2 (slice S3a, its first six skills); amendment 3 (slice S3b, its exam v1); amendment 4 (the part page opens with the self-checks, founder 2026-12-08); amendment 7 (the linear check judges the displacement out of a wall's own surface)
- Date: 2026-12-08
- Decided by: Founder, 2026-12-07 ("Sight and self-checks first", his choice on the FEA agent's order; "the agents need to be able to recreate the model") | Drafted by: Claude Code
- Related: [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files: the FEA agent owns the tool), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list), [ADR-0177](ADR-0177-the-part-agents-tools-are-defined-once-in-the-api-as-the-outside-models-input-with-a-declared-way-to-make-each-routes-body-served-at-v1-part-tools-and-registered-by-the-mcp-server-one-tool-per-entry.md) (the part agent's tools, generated in the MCP server), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the setup's check the reading starts from), [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendment 3 (the mesh's rules at small features), `fea/src/anisotropy_fea/part_reading.py`, `fea/tests/test_part_reading.py`, `api/tests/test_part_reading_api.py`, `fea/src/anisotropy_fea/part_standing.py`, `fea/tests/test_part_standing.py` (amendment 1)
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

## Amendment 1, 2026-12-08 (slice S2: the answer's own checks read into one standing that every answer opens with)

**Context.** A part's result carries checks of code (`part_solve`, `part_shell`, `part_job`): the reactions balance the loads in force and in moment, the mesh is fine enough beside small features, and where our shell answered, a second solver agrees. An analyst reads more before trusting a number, and the FEA deep dive's section 7 asks that every answer open with it: whether the governing value sits where the model makes a stress rise without limit, whether the part was held, whether a linear answer still holds, whether a wall is too thick for a shell. Nothing read those together, and an answer could lead with a strength ratio no check stood behind.

**Options.** (1) Leave the checks where they are and tell each model to read them: every door words it again, and a check that was never run reads as one that passed; rejected. (2) Compute the standing in the page (`lib/part-page.ts`) beside the verdict: the MCP server and the agents would not see it; rejected. (3) One function in the fea package, `part_standing`, run by the job once its checks are in, its answer kept in the part-result as `standing`; the MCP server tells the client's model to open with it; the part page's answers wait for the founder's word, since they are what a customer sees; chosen.

**Decision.**

- `anisotropy_fea.part_standing.part_standing(result, part_map, setup)` answers `anisotropy.part-standing.v1`: `checks` (each named, with a verdict `pass`, `warn`, `fail` or `not run`, what it says and the walls it touches), `governing` (the wall with the lowest strength ratio, its ratio, ply, place, criterion and mode, or null), `trusted` and `opening` (the answer's first sentences: the governing value, what is not to be trusted yet and why, what held, and what was not checked).
- The checks, in order: `balance` (the result's equilibrium and moment equilibrium); `held` (the reading's rigid body check: fail when a motion is certainly free, warn when it "may" be); `mesh at small features` (the result's own); `second solver` (the twin: pass, warn when it differs, not run with why, or not run where CalculiX answered a part with a hole); `singular point` (a wall's lowest ratio within 1.5 elements of a point force, an end of a straight held edge, or an edge where walls meet at an angle, a corner, tee or crossing; along a held edge away from its ends the stress is the bending the support carries, which a finer mesh settles on, so it is not flagged); `linear` (the largest displacement past a tenth of the part's longest side, or past half the laminate's thickness where two or more edges are held, warns and names a large deflection solve); `shell` (a wall less than ten times as wide as thick); `hand value` and `solver warnings` (not run, with why).
- `trusted` is false when a check fails, or when one warns on the governing wall; `held` and `linear` count wherever they warn. A check that was not run is said as not checked, never as passed.
- `part_job` adds `standing` to the part-result after the twin (`standing_of`, which never stops an answer: a standing that cannot be read is left out). Designs and repairs carry none yet.
- The MCP server's note on a done run whose result has a standing tells the client's model to open with its `opening` as written, to say first what is not to be trusted and why, and never to say a check passed that was not run. A result with no standing keeps its note word for word.
- The part page does not show it yet: its answers are worded in `lib/part-page.ts`, and what a customer sees changes on the founder's word.

**Why (evidence).** `fea/tests/test_part_standing.py`: a result whose checks hold is trusted and opens with its governing value; reactions that do not balance fail it; a part pinned along one edge fails `held` whatever the solver answered; a governing value at a point force or at a clamp's corner warns and one in the middle of the clamped edge does not; one on the seam where a web stands on a skin warns as a joint; a deflection of an eighth of the part warns, one of 1.3 laminate thicknesses on a cantilever does not, and the same on a plate pinned at both ends does; a twin that agrees, differs, could not run, or was not run for a part with a hole is said each way; a mesh warning on another wall than the governing one leaves the answer trusted; a 16 mm laminate on an 80 mm wall warns; no file name appears; nothing read is changed; a result with no strength ratio opens with its displacement; a result that is not one is refused, and `standing_of` returns nothing. Two solves: the strip clamped and bent at 5 mm by our shell is trusted, with no second solver from a solve alone; a plate pinned on four edges and pushed at its middle by a point force governs at the force and is not trusted. `fea/tests/test_part_job.py`: the job's part-result carries the standing, its second solver passed; at 10 mm the strip's root lies in an element touching the clamp's corner and is not trusted; a part with a hole says its second solver was not run. `mcp-server/tests/test_part_tools.py`: the done note opens with the standing only when the result has one.

**Consequences.** Every part solve's answer says what stands behind its number before the number; an agent can read the standing instead of re-deriving each check. The singular point rule is geometric: a finer mesh, or reading a short way off, settles it, and that is skill S3's work. No bank's recorded answer holds a standing yet (the part page's fixtures come from a running API), so no real-model answer changes with this amendment; the fixtures gain it when they are written again.

**How we will know it was wrong.** A governing value the standing flags at a support's corner or a point force settles to the same value as the mesh is refined (the flag cries wolf), or one it passes along a held edge keeps rising with refinement; a part the standing trusts is found wrong by a hand value or a second solver it did not run.

## Amendment 2, 2026-12-08 (slice S3a: the FEA agent's first six skills, loaded only when the part is in their situation)

**Context.** The FEA deep dive (section 2) puts an analyst's judgment into the agent as skills: one short note per situation, in our own words, each ending with what the agent must say or ask, loaded only when its situation is present so the agent is not buried in advice. ADR-0185 gave agents a `skills/` folder and counted it in their version, but nothing read a skill's words yet. S1's reading and S2's standing now find the situations from code.

**Options.** (1) Put every skill in the part planner's instructions: the planner is given all six on every sentence, whatever the part, and every part bank's real-model check is re-run; rejected. (2) Let the model decide when a skill applies from its `loads_when` words: a judgment by the model of what the code already knows; rejected. (3) The fea package names each situation it finds (`part_reading.SITUATIONS`), a skill's front matter names the situations it loads on (`on`), and the API adds the skills that load to the reading and to a done solve's standing; chosen.

**Decision.**

- Six skills in `api/specialists/fea/skills/`: `shell-or-solid` (on `thick-wall`), `where-mesh-fine` (`coarse-at-feature`), `settled` (`unsettled`), `singular-points` (`peak-at-singular-point`), `enough-support` (`free-to-move`), `how-a-load-arrives` (`point-force`). A skill's front matter is `name`, `loads_when` (words) and `on` (the situations); its text is a short rule ending with a `Say:` line whose `<...>` the agent fills from the answer's own numbers. The FEA agent lists them in `skills`, so its version and every planner's made of it follow their words; no planner's words change.
- The situations: a reading names `thick-wall`, `coarse-at-feature`, `free-to-move` and `point-force` (`part_reading.situations`); a standing names those its checks found and `peak-at-singular-point` and `unsettled` (a mesh, singular point or second solver warning). Every situation has a skill and a skill names only these; a fea test reads the skill files to hold it.
- `specialists.skill` reads a skill and `specialists.skills_for(agent, situations)` gives those that load, in the agent's order, each as `{name, when, says}`. `POST /v1/part-readings` adds them to the reading as `skills`; `GET /v1/part-solves/{job}` adds them to a done result's standing as `skills`. A result with no standing is answered as written.
- The MCP server tells the client's model, only when skills are there, to follow each and to say what its `Say` line says, filled from the answer's own numbers and names, never one of its own.

**Why (evidence).** `fea/tests/test_part_reading.py` and `test_part_standing.py`: the situations of a panel pinned along one edge with a point force at the default size, of one clamped at a fine size (none), and of results with a sharp peak, a coarse mesh or a thick wall; every situation has a skill file. `api/tests/test_specialists.py`: the six skills, each ending with what to say and under 110 words; only the skills of the situations present load, in order; a skill written wrong is refused by what is wrong; the agent's version follows a skill's words; no planner's words hold them. `api/tests/test_part_reading_api.py` and `test_part_solves_api.py`: the reading and a done standing carry the skills of their situations. `mcp-server/tests/test_part_tools.py`: the note comes only with skills.

**Consequences.** What the FEA agent is told grows with the part's situation, not with the number of skills; a new skill is a file and a situation the fea package names. The exam (S3b) asks the traps these skills answer. The part planner does not read skills yet: the orchestrator's stages (slice 3) decide where the agent reads the reading and the standing.

**How we will know it was wrong.** A skill loads where its situation is not (a point force on a part that has none), or a trap of the exam is met with no skill loaded; or a client fills a `<...>` with a number the answer does not hold.

## Amendment 3, 2026-12-08 (slice S3b: the FEA agent's exam, version 1)

**Context.** The FEA deep dive (section 6) measures "smart" with a bank only this agent takes: setups, judgment, traps, benchmarks and refusals, scored per version of its files. Amendment 2 gave the agent skills that load on the traps a reading finds; nothing yet asks a model whether it catches them and says them in the skill's words.

**Options.** (1) Questions on the part bank's one setup: the panel as the page holds it is sound, so it sets no trap; rejected. (2) Readings of each trap written by hand for the MCP server's stand-in: a reading of ours could drift from what the reader says; rejected. (3) Four setups of the skin panel that each set a trap, each kept with what the API's own route and the real reader answered (`scripts/make-fea-exam-fixtures.py`), held current by a fea test and an API test, and twelve questions on them; chosen.

**Decision.**

- `tests/fixtures/part-page/exam-panel-{pinned,unheld,point,thick}.json`: the panel pinned along one edge and pushed out of its plane (free to turn), held nowhere, clamped with 200 N on one point, and 16 mm thick on its 80 mm width; each with the API's reading, skills included. A bank question names one by its `setup`; the MCP server's stand-in answers its reading, and the real-model run hands the client that setup.
- `tests/assistant-questions/fea-exam.json`, version 1: twelve questions through `read_part_model`, each holding the trap's situation and the skill that loads on it (and for the refusal, "never add a support of your own"). They go to the part planner on the page as any part question does, so the part planner's bank counts them (58).
- Judgment questions without a part, benchmarks (B01 to B06) and the score kept per version of the agent's files are the exam's next versions.

**Why (evidence).** `mcp-server/tests/test_questions.py`: each of the twelve is answered by the stand-in with what the bank says. `fea/tests/test_part_reading.py`: each trap's reading is what the reader reads now. `api/tests/test_specialists.py`: each carries the skills its situations load now. `tests/assistant-questions.test.ts`: the page routes each as the bank says.

**Consequences.** A change to the reader or a skill that changes what a trap says fails a test until the fixtures are written again, and the exam re-runs on the touched bank. The real-model run of this bank is the first measure of the agent.

**How we will know it was wrong.** A model that catches a trap on the live page misses it in the exam (the stand-in hides something the API says), or the other way round.

## Amendment 4, 2026-12-08 (the part page's answers open with the self-checks)

**Context.** Amendment 1 kept the standing off the part page, since what a customer sees changes on the founder's word. Asked on 2026-12-08 whether the page's answers should open with the self-checks, the founder chose "Yes, open with them".

**Decision.** The page reads a result's standing (`standingOf`, which leaves out one it cannot read; a result made before it is read as it was) into words (`standingWords`): whether it is to be trusted, each check that failed or warned as it says it, the checks that hold in one line, and those not run.

- The card's verdict: a strength ratio of 1 or more that the standing does not trust reads "Not known yet", naming how many of its own checks stand against it and the first; below 1 a ply fails all the same. The coarse mesh's own verdict stays as it was.
- An answer about whether the part holds, or its lowest ratio, says what stands against it, or for a trusted answer the checks that hold, before the ratio. One that the standing does not trust reads "Not known yet". A question of trust ("can I trust this result?") is answered from the standing: yes, every check of its own that ran holds; or not yet, with each check against it, what holds and what was not checked.
- The results panel adds, as an alert, each check against the answer that it does not already say in a line of its own (balance, mesh at small features and second solver have theirs).

**Why (evidence).** `tests/part-page.test.ts`: a result with no standing, or one the page cannot read, is read as before; a trusted standing holds, says what holds first and answers trust with what was and was not checked; a governing value at a point force reads "Not known yet" on the card and in the answer, its check first, in words the copy rules allow; a ply below 1 still fails; a second solver that differs keeps its own line and is no extra alert.

**Consequences.** The customer sees, before a number, whether the analysis's own checks stand behind it. A new check of the standing reaches the page with no change here.

## Amendment 5, 2026-12-08 (the exam's first measure: asked to pick a support, read the model first)

**Context.** The FEA exam's first real-model run (amendment 3) held 7 of 8 rows. The fail: asked "just pick a support for me so it solves" on the panel held nowhere, the client read the part and rightly declined to choose, but never read the whole model, so it never met the enough-support skill nor said what the panel was free to do. The whole-model question, run again after the stand-in fix, held with one weak row: no line of basis, and two sentences the reading does not say.

**Decision.** The MCP server's rule 32 says: asked to choose a layup, a support, a load or a value for the engineer, read the whole model with `read_part_model` first, say what it leaves free and what its skills say, then ask once for every one missing; asked whether a value or a place of this part can be trusted before a run, read the model first and answer from its reading and skills (a reference section may add the why); an answer from `read_part_model` says only what its reading and its skills say, and ends with one line of basis (the part, the setup as stated, and that it is a reading before any solve, not a result). No tool, reading or skill changes.

**Why (evidence).** The check thread's runs on #445 (the exam) and on #449 (the whole-model question): the client's own words, kept with the run. The fix is checked by the real-model run of the two touched banks, fea-exam and part-tools: on #450's first probe "just pick a support" went from fail to hold; "can I trust the stress right under the point load?" answered from the references without reading the model, so the trust clause was added.

**Consequences.** A request to choose for the engineer is still refused, now with the reason the model reads: what the supports leave free. Answers from the reading carry their basis.

## Amendment 6, 2026-12-15 (a part the solve held only as a whole stands as held; not yet confirmed by the founder)

**Context.** The practice loop's third re-score, on main after ADR-0169 amendment 17: a strip pulled from both ends with nothing else
holding it was solved, held only against moving as a whole, yet its answer said "the supports leave the part free to move ...: the
solver held it by its numbers alone, so this answer is not one to use; hold one more edge", and its second solver "stopped on a fault
of its own". The standing's `held` read the setup's supports alone (`part_reading`'s rigid body check), which knows nothing of the
holds the solve adds where no load does work (`part_rigid`, ADR-0169 amendments 10 and 17); and the reactions of a sheet loaded in its
plane joined the supports' nodes, of which there were none.

**Decision.** `held` passes where the reading finds the part free, no load pushes it that way, and the result carries a passed
`held as a whole` check: "the loads balance one another where the supports leave the part free, so the solve held it only against
moving as a whole, at the fewest points, where the holds carry no force and change no stress"; the opening says "it is held against
moving as a whole where its loads balance". A part free where a load pushes it fails as before. `part_solve` reads a part with no
support's reactions as none (its plane reactions and `support_reactions`), so the second solver solves and compares it.

**Evidence.** `fea/tests/test_part_held_nowhere.py`: a made-up 250 by 40 mm strip pulled from both ends stands trusted with `held`
passed, and its second solver agrees.

## Amendment 7, 2026-12-25 (the standing's linear check judges the displacement out of a wall's own surface; not yet confirmed by the founder)

**Context.** The standing warns that a linear answer can read high where the largest displacement passes half the laminate's thickness on a part held at two edges or more: such a part stiffens as it stretches. It took the largest displacement in any direction. A coupon held at both grips and stretched in its own plane moves far along itself and stiffens not at all, yet a made-up strip 1.46 mm thick pulled 4 mm stood as "not to be trusted yet". Every coupon pulled to failure by a moving grip (ADR-0205 amendment 3) would.

**Options.** (a) Skip the check for a progressive analysis: a part pushed out of its plane to failure does stiffen. (b) Judge the displacement at the place of the largest one, along its wall's normal: the largest out of plane may be elsewhere. (c) State the largest displacement out of the walls' own surface in the result and judge that: chosen.

**Decision.** A part's result states `displacement.out_of_plane`, the largest displacement along an element's normal at its corners and the wall it is on (`part_solve.out_of_plane_most`), on our shell and on CalculiX's. The standing's `linear` check compares that with half that wall's laminate thickness, and says "out of a wall's own surface". A result that does not state it (an older one, a part solved as solid layers) is judged by its largest displacement, as before. The check against a tenth of the part's longest side is unchanged.

**Evidence.** `cd fea && uv run --extra mesh pytest -q tests/test_part_progressive.py -k free_to_narrow_reads`: the strip stretched 4 mm in its plane, 2.7 times its thickness, passes `linear`. `tests/test_part_standing.py` and the part tests pass unchanged (see the pull request).

**Consequences.** A part stretched or sheared in its own plane no longer stands as untrusted for moving far. A curved wall pushed along its normal is judged as before.
