# ADR-0216: Each support and load a part may be given is explained by one reviewed entry, its setup checked by the part's own check, and found by the one search

- Status: Proposed
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("so do we also build a support and loads database/library, i think this would help a lot for the agents to understand what all that means", stream E of the design library build he approved the same day, "everything should be on") | Drafted by: Claude Code
- Related: [ADR-0211](ADR-0211-every-agent-searches-one-shelf-our-pages-the-librarys-materials-in-words-and-our-own-worked-examples-ranked-by-words-each-result-with-its-source.md) (the one search), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the part's setup), [ADR-0193](ADR-0193-a-support-may-hold-an-edge-in-chosen-freedoms-alone-or-as-a-symmetry-plane-each-node-held-in-every-freedom-its-supports-name.md) (held freedoms, symmetry, moved supports, edge moments, acceleration), [ADR-0169](ADR-0169-a-parts-surfaces-are-solved-in-calculix-as-composite-shells-on-a-mesh-cut-where-they-meet-the-plies-stacked-from-side-a-and-each-support-reaction-taken-from-the-elements-forces.md) amendments 8 and 10 (the simply supported edge, a part held as a whole), [ADR-0187](ADR-0187-a-setup-may-name-a-piece-of-an-edge-or-a-hole-the-part-inside-a-box-and-hold-or-load-only-it-the-solve-cuts-the-surfaces-where-the-box-crosses-it.md) (pieces of edges and holes), `library/supports-loads/`, `api/src/anisotropy_api/theory.py`, `fea/tests/test_supports_loads_library.py`, `tests/assistant-questions/supports-loads.json`
- Area: api, assistant, data, fea

## Context

- A part's setup (`anisotropy.part-setup.v1`) takes five supports (clamped, pinned, simply supported, held in chosen freedoms, a symmetry plane), a set displacement on any of them but a simply supported edge, and five loads (edge force, point force, pressure, edge moment, acceleration of the walls' own mass), each on edges, walls or named pieces of edges and holes. The setup's own docstring and the MCP tools' words say what each field is; nothing says, in an engineer's words, which one fits a situation, what a customer means by "encastre", "built in" or "a bolt through the lug", what to check in the answer or the usual mistake.
- The founder asked, on 2026-12-10, whether a supports and loads library would help the agents understand what each means. The data thread, which owns the design library's plan, agreed the format.

## Options considered

1. **Reviewed JSON entries in the repository, one per kind and per common situation, shown as sections of the one search (chosen).** Every agent and MCP client reaches them with the search it already has; each example is checked by our own setup check on every change.
2. **Rows in the design library's tables.** Rejected (the data thread agreed): a support is not a design, and a design's usual setup already uses these kinds.
3. **Words added to each tool's description.** Rejected: the tools' words would grow for every question, and a situation (a panel on two beams, a rib on its spar holes) is not one tool's.
4. **Other programs' names for each kind (ENCASTRE, Fixed Support).** Rejected for what is shown: the one search's sections never name another program (ADR-0211's test); the words customers use, encastre among them, are kept.

## Decision

- `library/supports-loads/<id>.json`, schema `anisotropy.support-load.v1`, one file an entry: `id`, `is` (support, load, support or load, situation), `name`, `means`, `holds` (a support's), `states` (the setup's own fragment), `words` (what customers call it), `when` and `instead` (when it is right and which entry to use when it is not), `example` (a sentence, a made-up part as `anisotropy.drawn-part.v1` and its setup), `check` (what to look at in the answer), `mistake`, `related`, `findings` (where its meaning rests on a finding of ours) and `source` (ours, with its licence). Thirteen kinds and six situations (a row of bolts, a panel on two beams, a rib on its spar holes, a mass on a bracket, a pressure on one side of a skin, a g-load). `not-yet.json` lists six things a setup cannot state (a pressure that grows with depth, a thermal load, contact, a bolt preload, an elastic foundation, a support on an area of a face), each with what can be done instead; no entry promises them.
- `fea/tests/test_supports_loads_library.py` draws each example's part, reads it with our own reader and checks its setup with `part_setup.check_part_setup`, which must answer ready; the entries together use every support and load kind the setup takes, a moved support and a piece; what an entry states is in its example.
- `theory.support_load_sections()` makes one section per entry (subject "supports-loads", document "Supports and loads"): what it means, what it holds, how a setup states it, when and instead, the example with its setup, the check, the mistake, its other words, the findings and its source; and one per gap, titled "Not yet: ...". `shelf_sections()` holds them, ranked by words as the shelf is; no kind's own search holds them.
- The MCP server's `search_references` gives their kind as "support or load", tells the model that an entry's setup is written for its made-up part and that a project's walls, edges and holes come from its own part map, and its rule 40 sends what a support or a load means, how a setup states one, when it is right and its usual mistake to this search first, on any project. The tool's words name the library.
- Nothing in the library comes from a benchmark, the practice set or a customer's part.

## Why (evidence)

- `cd fea && uv run --extra mesh pytest -q tests/test_supports_loads_library.py`: 22 passed (2026-12-10). Six examples were also solved on our shell to check what their words claim: the pressure on side A deflects the skin toward -z and its reaction is the pressure times the area (500 N); the 3 g load's reaction is the strip's mass times 29.43 m/s^2; the bolt's and the rib's reactions balance their loads.
- The fifteen questions of `tests/assistant-questions/supports-loads.json`, asked of the shelf through the MCP server's stand-in, each find their entry among the four results shown (`mcp-server/tests/test_questions.py`). The shelf's own questions (`api/tests/fixtures/shelf-reference-questions.json`) gain 18 of supports and loads: 16 first, 17 in the first three; the shelf's 34 questions 30 first and 32 in the first three, within `api/tests/test_reference_questions.py`'s floor. An entry's line "Example:" first pushed a worked example's question to fourth (the word "example" in 25 more sections); it reads "For instance:".
- `api/tests/test_theory.py`: every entry and gap is a section, in order, each holding what its entry states and ending with its source, none naming another program or our code's paths.

## Consequences

- An agent asked "what does encastre mean", "the panel sits on two beams" or "can I model contact" finds an answer in our words with the setup's own form, the check and the mistake, or is told plainly that the setup cannot state it yet.
- An entry whose meaning rests on a solver finding says so (`findings`) and is changed when the finding is: a panel on two parallel simply supported edges (held as a whole, ADR-0169 amendment 10), the simply supported corners of a laminate with bending and twisting coupled, a clamped edge read at the edge.
- An area support and a concentrated couple are added when the setup takes them.

## How we will know it was wrong

- A real-model answer copies an entry's example edges (W1, E3) into a customer's setup instead of the project's own.
- A setup field changes and an entry's example still passes because the check stopped reading it; or the shelf's floor falls as entries are added.
- The recorded questions about supports and loads find a kind's page before the entry, often enough that the part's own search should hold the entries too.
