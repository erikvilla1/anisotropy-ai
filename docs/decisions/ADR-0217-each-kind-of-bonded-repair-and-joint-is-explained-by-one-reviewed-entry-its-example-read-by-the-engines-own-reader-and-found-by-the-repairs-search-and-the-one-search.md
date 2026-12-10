# ADR-0217: Each kind of bonded repair and joint is explained by one reviewed entry, its example read by the engine's own reader, and found by the repair's search and the one search

- Status: Proposed
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("now fo rthe joint and repair, we might need to create a repair agent that undeerstand everythign about repair, we might need to create a database/table as well so that it can search through and be able to solve the problems"; stream F of the design library build he approved the same day, "everything should be on") | Drafted by: Claude Code
- Related: [ADR-0216](ADR-0216-each-support-and-load-a-part-may-be-given-is-explained-by-one-reviewed-entry-its-setup-checked-by-the-parts-own-check-and-found-by-the-one-search.md) (the same form for supports and loads), [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md) (the one search), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) (the repair's own search), [ADR-0131](ADR-0131-a-stepped-patch-repair-is-one-description-of-a-few-numbers-in-the-engine-its-slice-is-a-set-of-rectangles-and-the-hand-calculation-the-mesh-and-the-step-file-are-all-made-from-them.md) (the repair's description), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md) (the bonded joint's table), [ADR-0208](ADR-0208-the-repair-agent-reads-its-repairs-own-checks-before-it-answers-and-a-skill-loads-for-each-situation-they-find.md) (the Repair agent's checks and skills), `library/repairs-joints/`, `api/src/anisotropy_api/theory.py`, `engine/tests/test_repair_joint_entries.py`, `tests/assistant-questions/repairs-joints.json`, `api/tests/fixtures/repairs-joints-reference-questions.json`
- Area: api, assistant, data, engine

## Context

- The Repair agent reads its repair's own checks and loads a skill for each situation they find (ADR-0208), and searches the repair's theory and the page "Bonded repairs" (ADR-0136). Nothing tells it, in an engineer's words, what each kind of repair or bonded joint is, how the load crosses it, which one fits a job, the usual mistake, or how our description states it. A customer who says "scarf", "bonded doubler", "cap ply" or "double strap" finds nothing, or a page about something else.
- The founder asked on 2026-12-10 for a repair agent that understands everything about repair, with a table it searches. No new agent is needed: the Repair agent exists, and the bonded joint is reached by the one search (ADR-0211).
- The supports and loads library (ADR-0216) had just settled the form of such an entry with the data thread, which owns the design library's formats.

## Options considered

1. **Reviewed entries in the repository, the supports and loads form, found by the searches we have (chosen).** One JSON file per kind, rendered as a shelf section; no new store, no new tool.
2. **A table in the design library's database.** Rejected for now: these are our own words, reviewed like a page, read by every agent and every test; the database holds designs and customers' records (data thread's rule: the repository is the reviewed master, the database an index of it).
3. **More sections on the page "Bonded repairs".** Rejected: a page explains why a number is what it is; it has no field for the words customers use, the alternative to use, or the fragment our model reads, and no test can read its examples.

## Decision

- `library/repairs-joints/<id>.json`, schema `anisotropy.repair-joint.v1`, the fields of ADR-0216 (`id`, `is`, `name`, `means`, `states`, `words`, `example` {`says`, `setup`}, `mistake`, `related`, `source` {`by`, `licence`}, `when`, `instead` [{`entry`, `when`}], `check`) with one more, `carries`: how the load crosses it. `is` is one of repair, joint, damage, adhesive, check or term. `states` is the fragment of the repair's description (`repair_from_dict`) or of the joint's table (`joint_from_dict`) that states the entry, taken from its example.
- Twenty-five entries: five repairs (stepped flush, scarf, ply-by-ply replacement, external doubler, resin-filled pocket), four joints (single, double, stepped lap, scarf), two damages (the cut-out, partial depth), three adhesives (film, paste, fracture energies), five checks (shear peak, peel, elastic limit load, the bond followed until it lets go, adhesive, cohesive and adherend failure), six terms (step length, overlap, cover ply, taper ratio, bondline thickness, cut side). `not-yet.json` (`anisotropy.repair-joint-gaps.v1`) lists twelve things our descriptions or the chat cannot state yet.
- Proof gate: `engine/tests/test_repair_joint_entries.py` reads every example with the real reader and works it by hand; an entry that names a solve (peel, the bond followed, failure) states what that solve needs, so `solve_needs`, `bond_needs` or `ply_needs` is empty. A wrong field name, a missing value or a repair our engine cannot state fails CI. Entries name only other entries; words name no program, benchmark or class.
- Found by the one search (`theory.repair_joint_sections`, subject "repairs-joints": every entry and every gap) and by the repair's own search (`repair_sections` gains the entries, not the gaps). A section gives what it is, how the load goes, when, instead, the mistake, what to check and how our model states it in words; never the example's numbers, so a reader takes its numbers from the project. MCP: `search_references` labels them "repair or joint"; `search_repair_references` and both tools' words say they are there.
- Every example is made up: a library carbon tape and round numbers of our own in mm-MPa. Nothing is taken from a benchmark, its sources or runs, or the practice set: no metal adherend or patch, no fabric coupon, no gripped strip with a gauge; a number that would be a design rule (a taper ratio, an overlap) is said to be chosen per job.

## Why (evidence)

- 38 scored questions an engineer would type (`api/tests/fixtures/repairs-joints-reference-questions.json`): all 38 found first by the repair's search and among the first three of the one search.
- The repair's search still answers every question its test pins (`test_theory.REPAIR_ASKS`, 30) first. Adding sections moves the words' statistics: one pinned question ("why does the largest load move with the mesh") lost first place by 0.1 of a score that was 0.02 ahead on main; the page section it pins now names "mesh dependence" among its other words. Of the scored set, two repair questions now find an entry first ("do I need an extra ply on top of the flush patch" finds the cover ply entry, "what happens after the bond starts to fail" the bond entry, their pages second) and one leaves the first three ("how stiff is a patch ply at an angle on a ledge?", where the page on a patch as stiff as the laminate stays first). In the one shelf, one earlier question leaves the first three.
- 15 bank questions (`tests/assistant-questions/repairs-joints.json`) each find their entry through the MCP tool a model calls.

## Consequences

- The Repair agent finds what a customer's word for a repair or joint means and the usual mistake before it answers; an outside agent finds the same through the one search, on any project, the bonded joint's included.
- The repair chat can now explain a scarf, a doubler or a disbond, but it still cannot state a gauge, gripped ends or a woven ply from a sentence; the joint page has no route for a what-is question; and repair and joint still have their own flows, not the one model. These are listed in `not-yet.json` and are work of their own, not knowledge.
- Adding an entry needs its example to be read by the engine; changing the repair's description or the joint's table so an example no longer reads fails CI here first.

## How we will know it was wrong

- A real-model check of the bank finds a model taking an example's numbers as a project's, or promising what `not-yet.json` lists.
- Customers' questions about repairs keep finding an entry where a page answers better, and the scored set shows it.
