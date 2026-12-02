# ADR-0160: An answer about a wing's check or a repair's limits carries its working one tap deeper, each step from the report, written only when it closes

- Status: Proposed; the MCP server writes the repair's working lines and names the stress nearest its strength since amendment 1
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: on the mockup, "the working" one tap under the answer; "is all of that math right?", "the math should be right, right?"; on the build plan, "ok sounds good, continue". The plan is the Claude Doc "Results through the assistant: build plan for the wing and the patch repair"; this record is its slice 6: "the working for the wing and the repair. Every step with its values, from the report: the wing's τ12, F6, R and margin; the repair's peak, adhesive strength, limit and the hand calculation beside it"; "check: each line's numbers equal the report's; 'show the working' questions in the banks". The words, the steps' titles and the tolerance are the drafter's | Drafted by: Claude Code
- Related: [ADR-0103](ADR-0103-the-working-behind-an-answer-is-written-by-the-fea-package-when-it-solves-and-shown-by-the-page-when-asked-no-model-writes-a-formula-or-a-number.md) (the coupon's working), [ADR-0159](ADR-0159-an-answer-that-names-a-part-shows-its-steps-one-number-a-mark-on-the-3d-model-and-one-next-step-and-a-part-clicked-and-asked-about-becomes-the-chats-subject.md) (answers that mark the model), [ADR-0153](ADR-0153-a-wings-ply-check-keeps-the-governing-plys-stresses-at-limit-load-and-the-page-gets-each-walls-lowest-ply-margin-along-the-span-with-its-case.md) (the ply's stresses), [ADR-0132](ADR-0132-a-repairs-slice-is-solved-in-calculix-as-a-plane-of-eight-node-elements-held-flat-with-the-laminates-far-field-width-strain-and-its-bondline-and-plies-are-read-back-as-means-by-the-engine.md) (the slice), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the banks), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md) (the MCP server), `lib/model-working.ts`, `components/workspace/answer-working.tsx`
- Area: website, assistant

## Context

- Since ADR-0159 the wing's and the repair's chats answer "what is the highest stress in the spar?" and "give me the patch analysis" with one number marked on the model. The founder asked whether "all of that math" is right; the mockup he approved shows "the working" under the answer: τ12 −41.8 MPa, F6 79.08 MPa, R = 79.08 / 41.8 = 1.89, margin = 1.89 / 1.5 − 1 = +0.26.
- The coupon's chat shows its working (ADR-0103), written by the analysis package in Python, each step closed against the engine. The wing's and the repair's reports hold every number the steps need: the governing ply's stresses at limit load (ADR-0153), the strengths with their basis and page, R and both margins; the hand calculation's and the slice's peaks and limit loads. The ultimate and proof factors and the criterion are in the wing's description, the adhesive's strengths in the repair's.
- Every relation is linear: MS = R / FS − 1; by maximum stress R is the governing mode's strength over its stress; each repair limit is the load stated scaled, N τp / τmax, N σp / σpeel, N R (engine theory 13 and 16; finite element theory 11.2).
- `lib/result-working.ts` is the coupon's: its `asksWorking` reads the request, its `WorkingSteps` typesets a chain.

## Options considered

1. **The page writes the steps from the report in the coupon's shape, every value put in and every result the report's, a step written only when its formula with the report's values gives the report's result (chosen).**
2. The engine or the API writes the steps, as the package does for the coupon. Rejected for now: the reports already hold every value, the steps are three relations, and a new field in two reports and the API is more to keep than a check that the relation closes.
3. The page recomputes R, the margins and the limits from the stresses and the strengths and shows its own. Rejected: two numbers for one thing; every number must be the engine's (ADR-0001, ADR-0051).
4. The steps as plain lines only, as the mockup draws them. Rejected: the coupon's working typesets its formulas; one renderer and one look for both. The plain lines stay, as the answer's words the checks and a client's model read.
5. Every ratio by maximum stress shown (R1, R2 and R6), as the coupon's working does. Rejected: the page would compute the two that are not the engine's; the step names the governing one and says the other two stresses are further from their strengths, as the mockup does.
6. A formula for Tsai-Hill or Tsai-Wu with the values put in. Rejected for now: the index is a number the report does not hold. Another criterion shows the engine's R alone.

## Decision

- **The wing** (`wingWorking` in `lib/model-working.ts`): for a ply check, the ply's three stresses at limit load; by maximum stress its strength for the governing mode with its basis and page and R = F / |σ| with the engine's R; the margin MS = R / FS_ult − 1 and, with a proof factor, MS_proof. For a buckling check, the engine's buckling ratio, then the margins. The factors and the criterion are the description's (`factorsOf`).
- **The repair** (`repairWorking`): the slice's largest shear with the load and the adhesive's shear strength; the load at the elastic limit N τp / τmax; the hand calculation's beside it; the peel and first ply limits and the lowest of the three. Before a solve, the hand calculation's alone. A followed bond or a run with the plies damaging is said to have no formula.
- **Closes or is not written.** Each relation is checked on the report's numbers to a relative 10⁻⁶; a working whose step does not close, or that lacks a value (a run made before the engine kept a ply's stresses), is not shown.
- **Figures.** Values put in to six significant figures, results to four, as ADR-0103.
- **Where it shows.** Every answer about a check of the wing, and the repair's answers about its limits (the analysis, the elastic limit, shear, peel, the first ply, what comes first), carry the working under a "Show the working" tap. "Show me the working", "how was that calculated?", "give me the formula for the web buckling margin" answer with it open: the last answer's working, else the check named, the part named, or the governing check. On the repair, "what are the steps?" stays the patch's steps.
- **The MCP server** gives what a client's model needs to write the same working: each check's strength ratio, each ply check's strength (its role, value, basis and page) and the wing's factors in `wing_results`, the adhesive's strengths and the first ply's ratio in `repair_results`, and the relations in their notes.

## As built (2026-12-02)

- `lib/model-working.ts` (`ShownWorking`, `wingWorking`, `repairWorking`, `texNumber`, `closes`); not `lib/result-working.ts` as the plan said, since that module is the coupon's; its `asksWorking` reads the request on both pages. `lib/wing-chat.ts`: the topic "working", `factorsOf`, `workingSaid`, `workingAgain`, `working` on `WingSaid`, the check a request names. `lib/repair-chat.ts`: the topic "working", `workingOf`, `working` on `RepairSaid`.
- `components/workspace/answer-working.tsx` (`AnswerWorking`), loading the coupon's `WorkingSteps` when first shown; the wing's and the repair's chats; the card in `app/workspace/canvas.css`.
- `mcp-server/src/anisotropy_mcp/server.py`: `strength_ratio` and `factors` in `results_of`, `adhesive_strengths` in `repair_results`, `strength_ratio` of the first ply.
- `tests/assistant-questions/harness.ts` shows the last answer's working again, as the component does.
- Not in the plan: the step texts shortened and the working set in a quiet card after the screenshot beside the mockup (`/mnt/project-files/results-panel/slice6/beside-mockup.png`).

## Why (evidence)

- `tests/model-working.test.ts` (9 tests), on the example wing, the wing with caps (every case and check: over 200 workings), the flush repair by hand, solved and followed, and the external repair solved:
  - every value put in is the report's (the stresses, the strength, the factors; the load, the peaks, the strengths) and every result is the report's (R, both margins; the limits by the slice and by hand, peel, first ply, first);
  - repeated from the values as shown, each step meets its result within the rounding of its two six-figure inputs (1.1 × 10⁻⁵ of it; case 12's spar R is 3.7315 either side of the fourth figure);
  - a changed margin, a missing ply stress or another ultimate factor leave the working out;
  - every formula typesets with KaTeX in strict mode; no working names a tool (ADR-0091); headings within 60 characters.
- The banks (ADR-0121): five wing questions and four repair questions of the working. `npx tsx --test tests/assistant-questions.test.ts` 30 pass; `api/tests/test_assistant_questions.py` 34 pass; `mcp-server/tests/test_questions.py` 95 pass.
- `tests/browser/wing.spec.ts` and `repair.spec.ts`: the working folded, shown on a tap with the report's values, asked for in words after the answer, the check named; the repair's by hand and solved. The wing, repair, workspace and plan suites: 60 pass; the coupon's working tests: 2 pass. `npm test` 766 pass.
- The real-model Assistant check (ADR-0121, check 2), run once after this slice as the founder chose on 2026-12-01 (run 46807006007, $0.70, the wing's and the repair's banks put to an MCP client): wing 2 hold, 10 weak, 3 fail; repair 2, 7, 3. The working questions that failed, and what changed after it:
  - "show me the working" on the wing: the answer could not give the compressive strength behind R = 1.588. `wing_results` now names each ply check's `strength` from the report, so a client can write R = F / |σ| without a second call.
  - "how was that calculated?" after the spar question: the check puts each question to the client alone, without the turn before it, and no other bank gives the client a follow-up. The question stays for the page and leaves the MCP client.
  - "show me the working" and "Give me the patch analysis" on the solved repair: the client is told of the repair, not of a solve, and gave the hand calculation's working; the bank expected a solve it had no reason to start, and the second question asks the client exactly what its unsolved twin asks. The first now expects the hand calculation's working; the second leaves the MCP client.
  - "how wide is the repair?" (not this slice): the client read the width from `read_repair_shape`, which answers it rightly since the CAD work; the bank takes it as well.
  - Unchanged and not this slice: "which ASTM test gives the compression allowable?" fails as before. The weak answers are the client's length and basis line.
- The check again after those changes, as the founder chose on 2026-12-02 (run 46813663188 stopped at its budget with no report, a fault of the check fixed in PR #318; run 46813992303 reused its answers, $0.02): wing 3 hold, 9 weak, 2 fail; repair 2, 8, 1. "show me the working" on the wing and "how wide is the repair?" now hold as weak. Still failing: "What is the highest stress in the spar?" (the client led with σ1 this time, though the tool names shear as governing; it led with shear in the first run) and the repair's "show me the working" (the client gave the relations in words without the numbers put in). Both are how the client writes from the tools' answers; the page gives both rightly. The ASTM question fails as before.

## Consequences

- The founder's "is all of that math right?" has an answer on the page: each number with the values it comes from and the section it rests on.
- Three relations are written twice, in the engine and as the page's check that they close; a change of the engine's margin or limit definitions makes the working disappear until the page is changed with it.
- The working of a criterion other than maximum stress shows the engine's R without a formula.

## How we will know it was wrong

- An engineer repeats a step and does not meet the result shown, or reads two numbers for one thing.
- A working disappears for a wing or a repair the engine worked as before (a step that should close did not).
- Engineers skip the working, or ask for it in words the chats do not read.

## Amendment 1, 2026-12-02 (the MCP server writes the repair's working lines and names the stress nearest its strength)

**Context.** After this slice the real-model Assistant check (run 46813992303) still failed two answers of an MCP client, though the page gives both rightly. Asked "What is the highest stress in the spar?", the client led with the ply's stress along the fibres, −78.43 MPa, the largest of its three, where the spar is judged by its in-plane shear, 41.82 MPa against F6 79.08 MPa (ADR-0159). Asked "show me the working" of the repair, it gave the relations in words without the numbers put in. `wing_results` gave the mode and the three stresses but left the client to pick the one the mode reads; `repair_results` gave the values and the relations in a note, and left the client to put them together.

**Options.** (1) A stronger rule in the server's instructions alone: the client could still pick the wrong stress, or slip a digit writing a relation out. (2) The client calls a new tool for the working: one more call for an answer the results already hold. (3) Chosen: the results carry what the page writes. Each ply check of `wing_results` names its `stress_nearest_its_strength`, the stress its mode reads by size, in the page's words and with its symbol; each check of `wing_results` and the answer of `repair_results` carry `working`, the lines `wingWorking` and `repairWorking` write on the page, each relation with the report's numbers put in to six figures and the result to four, written only when it closes to a relative 10⁻⁶. Rules 12 and 16 tell the client to lead with the stress, calling it the stress nearest its strength and not the largest, and to give the working lines as written.

**Decision.** Option 3, the drafter's, within this record's "the MCP server gives what a client's model needs to write the same working"; no founder decision yet.

**Evidence.** `mcp-server/tests/test_server.py`: the example repair's working by hand and solved, and the example wing's for a ply and a buckling check, are the page's words line for line, a relation that does not close is left out, and the spar's stress nearest its strength is its shear though its stress along the fibres is larger; `cd mcp-server && uv run pytest` 180 pass. The bank's MCP answers hold the same lines as its page answers (`tests/assistant-questions/repair.json`, `wing.json`); `npx tsx --test tests/assistant-questions.test.ts` 30 pass.

The real-model check on the wing's and the repair's banks (ADR-0121, check 2): run 46833324486 ($0.70) after the first change: repair 4 hold, 7 weak, 0 fail; wing 3, 9, 2. The repair's "show me the working" held. The spar's answer now led with 41.82 MPa in-plane shear but called it the highest stress beside a larger −78.43 MPa, so rule 12 now names it the stress nearest its strength, and the wing's checks gained their working lines. Run 46834108057 ($0.69): repair 3, 8, 0; wing 2, 11, 1. Both answers pass: the spar's leads with the stress nearest its strength (weak: its basis line), the repair's and the wing's working give every relation with its numbers in the page's digits (weak: symbols with too few words). The one fail left is "which ASTM test gives the compression allowable?", unchanged and not this amendment's. Between the two runs several answers moved between hold and weak with no change that touches them: the judge's own spread.
