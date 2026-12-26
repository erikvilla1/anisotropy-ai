# ADR-0211: Every agent searches one shelf, our pages, the library's materials in words and our own worked examples, ranked by words, each result with its source

- Status: Proposed; since [ADR-0242](ADR-0242-published-repairs-are-told-to-an-agent-in-our-own-words-with-their-source-and-no-number-in-places-of-their-own-after-the-pages-and-one-checklist-decides-what-the-library-holds.md) up to three published repairs follow the results, in places of their own
- Date: 2026-12-10
- Decided by: Founder, 2026-12-10 ("wouldn't that make our software better and more agetnic?", on one search for every agent backed by a vector store; he then chose "One search now, Neon with cases": one search on today's search now, a vector store only once consulting case records exist) | Drafted by: Claude Code
- Related: [ADR-0178](ADR-0178-a-searchs-sections-are-ranked-by-words-and-meaning-together-by-a-small-open-model-in-our-own-api-only-where-the-scored-questions-find-the-right-section-first-as-often-and-lose-none-of-the-first-three.md) (words and meaning, and the rule for ranking by both), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md) (the MCP server), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list), [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files), [ADR-0018](ADR-0018-source-rights-classes.md) (rights classes), [ADR-0001](ADR-0001-deterministic-engine.md) and [ADR-0051](ADR-0051-the-coupon-studio-a-browser-page-through-the-api-with-the-fea-package-computing-every-number.md) (every number is the engine's), `api/src/anisotropy_api/theory.py`, `api/src/anisotropy_api/tool_groups/materials.py`, `mcp-server/src/anisotropy_mcp/server.py`, `tests/assistant-questions/reference-search.json`, `api/tests/fixtures/shelf-reference-questions.json`
- Area: api, assistant, data

## Context

- Our pages are 230 sections of eight documents (laminate theory, finite element theory, reasons behind a result, design rules, test methods, allowables, bonded repairs, thin-walled parts). Each is searched today only through the search of one kind of project: `search_wing_references`, `search_repair_references` and `search_part_references` for MCP clients; a coupon or a plate has no search tool, only the sections `explain_result` hands over once a result exists.
- The material library holds 26 materials in 32 datasets, each with its family, architecture, conditions of test, intended use and source with its rights class (`engine/src/anisotropy_engine/data/material-library.json`). A model finds one only by its id from `list_materials`; nothing finds "a glass fabric with a paste adhesive".
- `engine/validation/` holds 27 worked cases our tests solve on every change: 22 we constructed ("Constructed" or "Synthetic" in their source) and 5 printed problems of a textbook, a licensed reference.
- On 2026-12-10 the founder asked whether a vector store (Neon with pgvector) holding the material, geometry and data libraries would make the agents better and more agentic. Told the gain is one search every agent can call plus a memory of past jobs, he chose one search now on today's in-memory search, and the vector store only once consulting case records exist.

## Options considered

1. **One shelf of everything, ranked by words alone (chosen).** One tool for every agent and every kind of project; a material or a worked example is found by its description; nothing new to host.
2. **The same shelf ranked by words and meaning (ADR-0178).** Measured on the 210 scored questions: found first 147 against 136 by words, but seven questions leave the first three to gain ten, so ADR-0178's rule fails. Rejected.
3. **A shelf per kind of project** (its own theory, every reference page, the materials and the examples), taken by a `kind` argument: 144 found first and 186 in the first three against 136 and 181. Rejected for now: a small gain for an argument the model must get right.
4. **Replace the three searches of a kind with the one shelf.** Of the 194 scored questions of a kind, each kind's own search finds 180 in its first three (93 %), the shelf 166 (86 %); a coupon's fall most, 39 of 49 to 32. Rejected: they stay, and the shelf is for what they do not reach (a coupon or a plate had no search tool at all).
5. **A vector store now.** Rejected by the founder's choice: later, with case records.
6. **Materials described with their values.** Rejected: a value is the library's, given with its dataset and its source's page by `material_values` (ADR-0001, ADR-0051); a value copied into words can be read without its basis.
7. **The textbook's printed problems among the examples.** Rejected: a licensed reference's problem is not ours to show (ADR-0018).

## Decision

- `theory.shelf_sections()` is every section of every page, one section per library material and one per worked example of ours; `POST /v1/workspace/theory-sections` searches it with `about="all"`. It ranks by words alone: its subjects are not all in `MEANING_SUBJECTS`.
- **A material's section** (`material_section`) is built from the record's words, never its properties: the family and architecture, "In the library as <id>; its values, each with its source's page, come from the library by that id, never from this text", then each dataset's label and id, its strength basis, its conditions and intended use with every quantity cut (`words_only`), and a line `Source:` with the title, authors, publisher, revision, date, page, address and rights class. Only the public-domain, open-publisher and licensed-reference classes; a user's own data never.
- **A worked example's section** is a case of `engine/validation/` whose source opens "Constructed" or "Synthetic": its source paragraph with every file, module and record name taken out, ending "Source: Anisotropy's own worked check, not a printed problem; our tests solve it on every change and hold each answer it states to its tolerance. Its numbers are the example's, never a project's."
- **The tool** `materials.search_references` (reads, fits every kind of project, the bonded joint's too, shown by the MCP server) is owned by the Composite agent, read-only. The MCP server's `search_references(question)` returns up to four results, each with its id, its kind (page, material or example), where it is from and its text, and how to answer: name each result rested on and its source; a material's values from `material_values`, a project's from its own tools. The server's rule 40 sends a why, how, rule, method, test, basis, material choice or worked example to it, a wing's, a repair's and a part's own search first.
- The three searches of a kind are unchanged. No planner and no orchestrator stage calls the shelf yet: the tool is shown by the MCP server alone, so the part planner, which the Composite agent joined (ADR-0210 amendment 2), does not offer it; a read stage of the orchestrator follows its own pending change.

## Why (evidence)

- `cd api && uv run python tests/reference_questions.py`, 2026-12-10: the 16 new questions of `api/tests/fixtures/shelf-reference-questions.json` (9 materials, 7 examples) find their section first 13 times and in the first three 15 times by words. Every one of the 210 scored questions asked in the shelf: first 136 (65 %), first three 181 (86 %) by words; 147 and 184 fused, with seven out of the first three.
- `api/tests/test_theory.py`: a material's text is the same with its properties removed, carries no decimal number or quantity with a unit outside its `Source:` lines, and each dataset ends with its source; an example's text names no program, file or record. `api/tests/test_reference_questions.py` holds the shelf to a floor (80 % in the first three, 60 % first, each kind's questions 60 % in the first three).
- Every page section the shelf shows is already shown by one of the three searches of a kind; the new matter is the materials and the examples alone.
- `tests/assistant-questions/reference-search.json`: 13 questions (materials, examples, pages, a value that belongs to `material_values`, a fatigue life the shelf does not hold); the real-model check is linked in the pull request.

## Consequences

- Every agent and every MCP client can find a page, a material by its description and a worked example with one call on any project; a coupon or a plate has a search for the first time.
- What the shelf may show now depends on two cuts in code (`words_only`, `without_code`): a new kind of wording in the library or a new example can slip a number or a code name past them; the tests catch the cases above, not every future wording.
- A question of one kind may be answered from another kind's page; the client is told to name the section it rests on.

## How we will know it was wrong

- A real-model answer takes a number from a search result (a material's, an example's or a page's) instead of the tool that owns it.
- The floor test fails as pages, materials or examples are added, or a kind's questions land in the shelf's first three 15 points or more below its own search.
- The recorded questions sent with `about="all"` find nothing a reviewer would expect, often enough to show that words alone miss what meaning would find: the case for a vector store, with the case records.

## Amendment 1, 2026-12-11 (published finite element examples on the shelf; proposed, within the founder's approval of the design library plan)

**Context.** The design library plan's D4 (the founder, 2026-12-10: "everything should be on and i approve the plan") takes shell
examples of the CalculiX examples collection (Martin Kraska, MIT, commit 316273e) into our library, their setup in our form and their
stated result beside ours. The one of them that is a part's shape our moves draw, the L-shaped plate, is a design (ADR-0214 amendment
3). Three more are checks of how a setup is stated and solved, not shapes a customer starts from: a strip sagging under its own weight,
an I-beam loaded at its tip, and a tube bend's natural frequencies, the last two read from STEP files, since an I section and a bend
cannot be drawn by our moves yet.

**Options.**
1. Rows of the design library: rejected with the store thread. A design is a shape to start a part from, found by its kind and sizes;
   an I-beam and a bend cannot be drawn by a recipe, and a strip under gravity is no shape of its own.
2. Our own worked examples (`engine/validation/`, subject "examples"): rejected. Those are ours, solved by the engine; these are another
   author's, solved by the part job on a part, and carry a licence and a credit.
3. **Their own shelf, `library/fe-examples/`, subject "fe-examples" (chosen).**

**Decision.**
- One reviewed file an example (`anisotropy.fe-example.v1`): what it is, what it shows of stating a setup (`teaches`), how to check an
  answer, the words it is called by, its part (a recipe, or a STEP file of its own beside it), its setup in our form on that part, where
  it is cited from, the result its source states (`theirs`, with what solved it) and ours, how near ours must be (`within`), why when
  that is more than a per cent (`differs`), its source and its licence.
- `theory.fe_example_sections()`: one section each, on the one shelf only (no kind's own search holds them): what it is, what it shows,
  its supports, loads and analysis as a setup states them, how to check an answer, its words and its source in general words. Never a
  result, never the solver, the author or the licence, which stay in the file; the MCP server names its kind "finite element example",
  and the search's answer rule says its setup names its own part's walls and edges.
- `fea/tests/test_fe_examples.py` draws or reads each part, checks the setup with the part solve's check and solves it with the part job
  at the rule's element size: within 0.5 % of our stated values and within `within` of the source's.
- Not taken: the collection's sandwich test (lines held and loaded inside a wall, plasticity and contact, none of which a part's setup
  states) and two examples too close to benchmarks of ours.

**Evidence.** Ours against the source: the strip's sag 0.4 % and stress 0.1 % from the beam theory its source gives; the I-beam's
deflection at the middle of its tip's web 0.04 % from the example's own model solved as written (and 0.2 % below beam theory with shear;
read away from the forces, since under a point force a shell's displacement grows as the elements get smaller); the bend's in-plane
bending and ovalisation modes 3.0 % and 1.9 % from the source's solid model, because the source's elbow is not a true tube (its own
table gives its surface area 1.5 % short) and its shell's reference surface is the outside: on the true tube the same shell element of
the source's program gives within 0.2 % of ours. Three new scored questions find their example first; the shelf's floor holds.
