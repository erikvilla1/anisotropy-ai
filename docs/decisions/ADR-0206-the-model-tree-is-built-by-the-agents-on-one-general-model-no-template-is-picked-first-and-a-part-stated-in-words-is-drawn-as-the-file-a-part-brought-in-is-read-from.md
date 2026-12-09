# ADR-0206: The model tree is built by the agents on one general model, no template is picked first, and a part stated in words is drawn as the file a part brought in is read from

- Status: Accepted for the direction and its six slices (founder, 2026-12-08); the drawn part's description and route, slice 1's first piece, are proposed; a statement's shape is read by a planner of its own and the statement goes on whole, amendment 1 (proposed); the start box sends a statement of sizes there where no page of its own takes it, and the part's page opens the drawn part with the statement, amendment 2 (proposed)
- Date: 2026-12-09
- Decided by: Founder, 2026-12-08, on the live coupon tree and its start page: "why is it that the model tree already has set templates, I saw wing, repair, coupon, that is not the direction I had in mind"; on the 2026-12-01 decision to start every part from a template: "let's not do that decision from December 1st because it doesn't match the agentic development at all"; and on the plan this record states (eight pages, with worked examples): "ok I approve it". Founder, 2026-12-08, on who styles it: "this is still software optimization, not really UI/UX; maybe later we will be planning how the workspace should look" | Drafted by: Claude Code
- Related: [ADR-0167](ADR-0167-any-part-is-read-from-a-step-file-into-a-part-map-of-bodies-and-thin-walls-found-by-faces-that-face-each-other-across-the-material-thinnest-first-and-what-is-not-understood-is-listed-not-guessed.md) (the part map), [ADR-0168](ADR-0168-a-parts-setup-is-checked-against-its-part-map-refused-when-it-is-not-one-incomplete-with-every-problem-named-where-it-is-and-each-layups-numbers-from-the-engine.md) (the part setup), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) (the reading of a whole model), [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) (the orchestrator), [ADR-0163](ADR-0163-a-first-draft-of-a-part-is-made-from-one-sentence-the-model-picks-a-template-and-writes-its-sizes-as-typed-shape-changes-the-cad-page-shows-them-and-apply-sends-the-part-and-the-rest-of-the-sentence-to-fea.md) and [ADR-0149](ADR-0149-the-cad-page-edits-the-project-fea-opens-shows-each-typed-shape-change-over-the-part-and-keeps-it-only-on-apply.md) (a part starts from a template: what this record replaces), [ADR-0003](ADR-0003-reject-invalid-input.md), `fea/src/anisotropy_fea/drawn_part.py`, `fea/tools/studio_tool.py`, `api/src/anisotropy_api/main.py`
- Area: fea, api, assistant, website

## Context

A project's kind (coupon, plate, wing, repair, joint, part) is picked first today, by a tile or by fixed words of the first sentence (`lib/work-intent.ts`). The kind then fixes the page, the tree on its left (six hand-written trees: `lib/model-tree.ts` and the wing, repair, joint, part and import rails), the record that is kept, the chat and the planner (`orchestrator.KINDS`, `PLANNER_OF`). A coupon's tree opens with ten rows and a test standard before the customer has said anything. The one list of tools repeats ten names once per kind.

The founder saw this on the live site on 2026-12-08 and said it is not the direction: the tree is to be general and solver-neutral (his direction of 2026-11-18) and built by the agents from what the customer describes or brings in. He dropped the 2026-12-01 decision that every part starts from a template.

A general model already exists for a part brought in as a STEP file: the part map (ADR-0167), the setup stated on it (ADR-0168) and the reading of the whole model (ADR-0186). The FEA agent's abilities land there. A customer who brings no file has no way into it: a shape stated in words can only become a coupon's or a plate's size rows, on a page of that kind. The benchmark findings list records what that costs: a problem stated whole at the start is read by a kind's fixed patterns, and sizes, layups and loadings are dropped on the way.

## Options considered

1. Keep a kind picked first and widen each kind's reader. Lost: the founder's words above. Each kind would need every ability again, and a statement that fits no kind has nowhere to go.
2. A new general model beside the six. Lost: a seventh record, tree and tool set; the part map, setup and reading are already that model.
3. One model, the part's, for everything; the tree is drawn from its reading; the kinds' engines stay as methods the agents call. Chosen.

For a part stated in words, within option 3:

- a. The model writes a STEP file or geometry code. Lost: nothing could check it against what the customer said, and a file from a model is a file from outside.
- b. The words fill a kind's size rows (today's first draft, ADR-0163). Lost: it picks a template first.
- c. A small description of sizes alone, read strictly by code, drawn by the geometry kernel as a STEP file, and that file read by the part map as any file is. Chosen: one way in, and what the product knows of the part is what it would know of the same file brought in.

## Decision

**The direction.** There is one model record, the part's setup on its map, widened as flows move onto it, and one tree drawn from its reading. A row exists because the model holds something. Each value carries where it came from: the customer said it, a file states it, an agent proposes it (shown as a proposal and approved by stage), or a named rule gives it. Nothing the customer states is dropped: each number is placed in the model or listed as not placed, where the customer sees it. The kind is something the agents find and say with a reason, never a pick. A test standard is a set of rules an agent applies. A template is at most an example to open. The orchestrator, its stages, approvals and limits (ADR-0191) stay as they are.

**The slices.** 1, intake: a whole statement, with or without a file, becomes the model. 2, one tree. 3, one page and one kept record. 4, one set of tools. 5, the flows move over one at a time (plate and coupon, joint, repair, the wing last), each proved by the same solver input byte for byte and its benchmark's control run again. 6, the start page: one box and one file drop. No solver, settle rule or reading of a result changes in any slice.

**A part stated in words** is stated as sizes (`anisotropy.drawn-part.v1`, millimetres): a flat panel's length and width, and round holes each by its diameter and its centre from the panel's corner. Code reads the description strictly, draws one surface at the wall's mid-thickness, writes it as a STEP file and reads that file into its part map. Nothing is defaulted: a hole states where it is. A hole that reaches an edge or another hole is refused, as is any key the description does not have. Plies, material, supports and loads are the setup's, never the drawing's. The description grows by kinds of feature (a slot, a notch, a taper, a tube), each for every part, never for one case.

## As built (2026-12-09)

Slice 1, first piece. No page calls it yet and no model is called.

- `fea/src/anisotropy_fea/drawn_part.py`: `read_drawn_part` (the strict reading; `DrawnPartRefused` in a sentence) and `draw_part` (Gmsh's OpenCASCADE; the built surface is held to the description's box and area before a file is written).
- `fea/tools/studio_tool.py part-draw`: draws, then reads the map and the drawing from the file it wrote; answers `drawn`, `refused` or `unavailable`.
- `POST /v1/part-drawings` (`LiveSolver.draw_part`): the description goes to the tool in a process of its own with none of the service's keys; the answer is the file as base64, its map and its drawing, as `/v1/part-maps` answers them. Nothing is kept; the run record holds sizes and digests of the request and the file, and counts.

Not built yet: the reading of a statement into this description and a setup (the rest of slice 1), and slices 2 to 6.

## Why (evidence)

- The founder's words, quoted above.
- `cd fea && uv run pytest -q tests/test_drawn_part.py`: 31 passed. A panel with no hole, one hole and three holes reads back as one flat wall of the stated size, area, edges and holes; 23 descriptions are each refused with the sentence that names the fault.
- `cd api && uv run pytest -q tests/test_part_drawing_api.py`: 8 passed. With the real tool, the drawn file sent to `/v1/part-maps` answers the same map and drawing, and a setup with a layup, a clamped end and an edge force on the drawn panel checks `ready` at `/v1/part-setups`.
- That the agents place every number of a statement stated whole: no evidence yet. It is the proof of the rest of slice 1 (made-up problems in the question banks, then the live examinations).

## Consequences

- A part from words and a part from a file are the same thing after the first step, so every ability built on the part model serves both.
- A drawn part is a surface: its thickness is its layup's. A solid stated in words (a block, a thick lug) is not drawn.
- Until a flow moves over (slice 5), its own page, record and planner stay, and the routes of ADR-0149 and ADR-0163 keep working. The start page keeps its tiles until slice 6, which waits for the founder.
- The page a customer sees is not restyled here. How the workspace looks is planned with the founder later.

## How we will know it was wrong

- A statement stated whole loses a number between the start box and the model after slice 1 is live.
- A flow moved onto the one model writes a solver input that differs from its own page's, or its benchmark's control run changes.
- A shape customers state in words often is refused because the description cannot hold it, and widening the description by kinds of feature does not keep up.

## Amendment 1, 2026-12-09 (a whole problem with no file is read for its shape by a planner of its own, and goes on whole to the part's agents)

**Context.** The drawn part needs its sizes from the engineer's words. Today a whole problem typed at the start goes to the first draft (ADR-0163), which picks a template, or to a kind's fixed patterns; the benchmark findings list records sizes, layups and loadings lost between those hand-overs, where one reader's spans were joined and passed to the next.

**Options.** (1) Give the first draft a fifth template, "panel". Lost: it keeps a template picked first, which the founder dropped. (2) One model call that reads the whole problem into shape, layup, supports and loads at once. Lost: the part's planner already reads layup, supports and loads on a part's map, with its guards and question banks, and needs the map first; a second reader of the same things would drift from it. (3) A small planner that reads the shape alone as typed steps, in the planners' own frame (ADR-0144, ADR-0185), and hands the statement on whole. Chosen.

**Decision.** A planner `part-start` (door `start` of the one tool list, steps `panel` and `hole`, owned by the CAD agent) reads a statement for a flat panel and its round holes. Each number is one the statement writes and each unit one its step's quote writes. Code turns a length into millimetres by a fixed table (mm, cm, m, in), places a hole said to be at the centre at half the width and half the length, and asks back for a hole with no place; it never chooses one. The fea package draws the description once to hold the plan to a part that can be drawn. The last step carries the statement whole, in the engineer's words, for the page to send with the drawn part to the part's request (`/v1/part-requests`): nothing is cut into spans and joined again, so no number is lost at this hand-over. A shape that is no flat panel with round holes is listed as not read and no part is stated. The plan is kept with the plans as kind `draft`, with no project; no kind of project and no test standard is picked. The page that sends a statement here is the next piece.

**Evidence.** `cd api && uv run pytest -q tests/test_part_start.py tests/test_part_start_bank.py`: the checks, the route with a scripted model, and twelve made-up statements (`tests/assistant-questions/part-start.json`) whose plainest right answer passes the guards and comes to the description the bank wants. With the real model: no evidence yet; `scripts/assistant-live.py --features part-start` asks the bank, and it runs before this merges (ADR-0121).

## Amendment 2, 2026-12-09 (the start box sends a statement of sizes to the start of a part, and the part's page opens the drawn part with the whole statement)

**Context.** Amendment 1 built the start of a part and no page sent a statement there. The start box (ADR-0124, ADR-0163) routes a sentence by fixed words to a section, a kind of work or a template's first draft, and a whole problem that names none of them was offered the three sections, its sizes unread. The part's page (ADR-0172) holds a file the engineer drops and nothing of a part stated in words.

**Options.** (a) Send every statement in the start box to the start of a part first: one door, but it takes sentences from the coupon's, the wing's, the repair's and the joint's pages before the general model answers what they answer; those flows move in slice 5, each with its proof. (b) A new page for a part from words: a second page for the same model. (c) Try the start of a part only where the start box has no page of the statement's own, and hand the drawn part to the part's page as a file: nothing that works today changes. Chosen.

**Decision.** With a model reading, a statement that writes two lengths with their units (`statesSizes`, lib/part-start.ts: whether the model is asked at all, no reading of the part) goes to `/v1/workspace/part-starts` in three places: where the start box would offer the three sections; where it would open the FEA page with no kind of its own (a repair and a bonded joint keep their pages); and where a first draft was refused or could not be read. A coupon, a wing, a laminate and every sentence a template drafts go where they went. The plan's lines are shown under the box as the API wrote them. Nothing is drawn before the engineer says so: "Draw it and open the part" sends the plan's description to `/v1/part-drawings`, leaves the file and the whole statement in this tab's session storage for ten minutes, and opens the part's page. The page takes it once, opens the file as it opens one dropped (read again by `/v1/part-maps`; its name is sent nowhere), and when the map arrives sends the statement, whole, as if typed there: to `/v1/part-requests` where requests are worked as stages, to `/v1/part-plans` otherwise. A question back is answered in the same box and goes with its statement. A refusal, no model, a used-up day, a failed request or an answer the page cannot read is answered as the start box answered before; a drawing refused says why under the plan and opens nothing. No kind of project is picked, and the part's page still keeps nothing.

**Evidence.** `npx tsx --test tests/part-start.test.ts` (6 passed: the gate, where it is tried, the outcome of each plan state on the contract fixture `tests/fixtures/planner/part-start-proposed.json`, written from the API's own answer by `api/tests/test_part_start.py`, and the hand-over taken once within ten minutes). `BROWSER_CHANNEL=chromium npx playwright test -c playwright.studio.config.ts part-start.spec.ts` (3 passed: a statement planned, drawn on the engineer's word, opened on the part's page and sent whole to the part's planner, and not again after a reload; a question answered with its statement and a refusal answered as before; a refused drawing). `draft.spec.ts`, `part.spec.ts` and `workspace.spec.ts` pass unchanged (4 and 40 passed, 12 skipped as before). No evidence yet from a real model on the page: the bank `tests/assistant-questions/part-start.json` waits for its real-model run. The drawn file is read twice, once as it is drawn and once by the part's page; the second read's time on the hosted server is UNVERIFIED.
