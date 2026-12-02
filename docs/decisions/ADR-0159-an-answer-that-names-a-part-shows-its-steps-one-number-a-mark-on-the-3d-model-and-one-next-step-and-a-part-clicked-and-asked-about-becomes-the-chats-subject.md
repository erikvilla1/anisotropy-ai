# ADR-0159: An answer that names a part shows its steps, one number, a mark on the 3D model and one next step, and a part clicked and asked about becomes the chat's subject

- Status: Proposed
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01: on the mockup, the analysis numbers answered by the chat and "the wing rotatable, clickable where needed"; on the build plan, "ok sounds good, continue". The plan is the Claude Doc "Results through the assistant: build plan for the wing and the patch repair"; this record is its slice 5: "highest stress in the spar", "which part fails first", "how far does the tip bend", "give me the patch analysis"; "each answer shows its steps, one number, marks the part on the model, and offers one suggestion"; "a part clicked on the model becomes the chat's subject". The words, the headings and the suggestions chosen are the drafter's | Drafted by: Claude Code
- Related: [ADR-0128](ADR-0128-a-wings-chat-reads-a-change-of-plies-into-the-engines-form-and-previews-it-on-a-copy-answers-from-the-wings-report-and-the-reference-pages-and-the-wing-changes-only-on-the-engineers-apply.md) (the wing's chat), [ADR-0136](ADR-0136-a-repairs-chat-reads-one-change-into-the-engines-form-and-previews-it-on-a-copy-and-a-sweep-names-the-smallest-repair-whose-adhesive-stays-elastic-at-a-load-with-that-pick-solved-as-a-slice.md) (the repair's chat), [ADR-0153](ADR-0153-a-wings-ply-check-keeps-the-governing-plys-stresses-at-limit-load-and-the-page-gets-each-walls-lowest-ply-margin-along-the-span-with-its-case.md) (the ply's stresses), [ADR-0156](ADR-0156-a-wings-and-a-repairs-project-card-carries-a-one-sentence-verdict-under-its-stages-and-the-repairs-names-the-first-limit-of-the-most-complete-run-made.md) (the card's verdict), [ADR-0157](ADR-0157-the-wings-stage-is-the-wing-in-3d-its-boxs-walls-coloured-station-by-station-from-the-engines-lowest-ply-margins-a-part-clicked-named-with-its-own-values-and-the-drawings-one-tap-away.md) and [ADR-0158](ADR-0158-the-repairs-stage-is-the-repair-in-3d-a-quarter-cut-away-its-bond-coloured-only-on-the-cut-along-the-load-a-part-clicked-named-with-its-own-values-and-the-drawings-one-tap-away.md) (the 3D stages), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the banks), [ADR-0107](ADR-0107-an-mcp-client-reaches-anisotropy-through-a-local-server-over-stdio-that-calls-the-api-it-solves-a-preview-and-starts-no-full-run-and-the-clients-model-writes-the-words.md) (the MCP server), `lib/wing-chat.ts`, `lib/repair-chat.ts`, `components/workspace/model-mark.tsx`, `components/workspace/answer-steps.tsx`
- Area: website, assistant

## Context

- The wing's and the repair's chats answer from their reports (ADR-0128, ADR-0136), and their stages are now the model in 3D, a part clicked naming its own values (ADR-0157, ADR-0158). Nothing tied the two: an answer about the front spar left the model as it was, and a part clicked could not be asked about.
- The founder's own questions (2026-12-01): "what is the highest stress in the spar?" had no answer, though the engine keeps the governing ply's three stresses at limit load since ADR-0153; "give me the patch analysis" was read as a change and refused.
- For a composite ply the stress that matters is the one nearest its strength, which is not always the largest number: σ1 is far larger than τ12 in the example's spar, yet τ12 is nearer its strength. Von Mises is not a failure measure for a ply (`chat-answer-quality`, criterion 7).
- An answer's heading is 60 characters at most (the banks' rule, criterion 8).

## Options considered

1. **The page's own reading computes a mark from the report alone; the stage turns it into a place on the model; one selection shared by the chat and the model in each workspace; the steps are what the page read (chosen).**
2. "Highest stress" as the largest of any ply stress. Rejected: along the fibres always wins on size, and its strength is ten times the others'; the answer would point at the wrong ply.
3. Steps and suggestions written by a model, for an agentic look. Rejected: every number and every step must be the page's own (ADR-0001, ADR-0051); the founder asked for answers to trust.
4. Every click on the model asks the chat. Rejected: a click shows the part's numbers over the model already; the chat would fill with answers nobody asked for. Asking is one tap, "Ask about this part".
5. The selection in the address or a store for the whole site. Rejected: it belongs to one workspace; a context round the workspace's columns is enough.

## Decision

- **The wing's answers** (`resultAnswer`, `stressAnswer` in `lib/wing-chat.ts`):
  - "highest stress" (with "max stress", "stress in the spar" and the like): the ply stress nearest its strength by the wing's criterion, in the spar webs, the skins, or the whole box when no part is named. The heading is the stress, what it is and the member ("41.82 MPa in-plane shear, front spar at the root"); the place along the span moves to the first line when the heading would pass 60 characters. The lines give the ply, the case, the ply's three stresses, its strength with its basis, R and the margin. The caps are checked with the skins, and the answer says so; a rib's own stresses are not worked, and the answer says that.
  - "which part fails first", the verdict, and the margins of the skins, the webs and each check mark the part named, at its station, in its case.
  - "how far does the tip bend" (and twist) shows that case's shape on the 3D wing at true scale.
- **The repair's answer** to "give me the patch analysis", "summarize the repair", "what are the results" (`analysisAnswer` in `lib/repair-chat.ts`): the card's verdict, short ("Elastic at 100 N/mm; first limit at 260.8 N/mm", "Adhesive elastic at 100 N/mm; limit 238.5 N/mm by hand"), then the card's sentence and the numbers of every run made for the repair as it is: the hand calculation, the slice's shear, peel and first ply, the bond followed, the plies damaging; that none of them is the repair's strength. Words of a run ("run a progressive failure analysis", "give me the report") stay commands.
- **Steps, a mark, one next step.** Each of these answers lists what the page did, ticked ("Read the hand calculation of the 34 cases run", "Found the spar webs' ply nearest its strength", "Marked it on the wing"). Its mark is shown on the model at once and again on "Show me on the model": the wing's member at its station with its numbers, the case chosen, the shape for the tip; the repair's largest shear, slice or hand, picked at the report's point on the cut along the load (`peakPart`), the bond coloured by shear. One next step follows: a change the chat previews ("Preview 2 more 45° plies in the spar webs", "Preview one more step"), a panel to open, or the next question.
- **The subject.** "Ask about this part" over the model puts the part's own words in the chat and shows "About: {part}" over the message box. A question that points ("here", "its margin", "tell me more") is answered with the part's numbers; a stress question with no part takes the part's ("the stress here" of the front web is the spar webs'). Clearing it, a new answer of the wing or new values of the repair end it.
- **One selection** (`ModelMarksProvider`, `useModelMarks` in `components/workspace/model-mark.tsx`) round each workspace's columns: the mark shown with a count, so the same one can be shown again; the subject; the part asked about with a count. Outside a provider it marks nothing.
- **The MCP server** gives the ply's stresses too: `wing_results` keeps `ply_stress` in each check's lowest, so a client's model answers "highest stress" from the engine's numbers.

## As built (2026-12-02)

- `lib/wing-chat.ts`: `WingMark`, `WingSuggest`, `WingSubject`, `memberName`, `suggestFor`, `readSteps`, `pointed`, `stressAnswer`, `subjectAnswer`, `withSubject`; the topic "stress" in `topicOf`. `lib/wing-model.ts`: `checkSpot`, which `governingSpot` now uses.
- `lib/repair-chat.ts`: `RepairMark`, `RepairSuggest`, `RepairSubject`, the topic "analysis", `analysisAnswer`, `subjectAnswer`. `lib/repair-model.ts`: `peakPart`. `lib/ask-words.ts`: `pointsAtPick`.
- `components/workspace/model-mark.tsx`, `components/workspace/answer-steps.tsx` (`AnswerSteps`, `AnswerTaps`, `ChatSubject`); the stages' marks and "Ask about this part" in `wing-stage.tsx` and `repair-stage.tsx`; the chats in `wing-chat.tsx` and `repair-chat.tsx`; styles in `app/workspace/canvas.css`.
- `mcp-server/src/anisotropy_mcp/server.py`: `ply_stress` in `results_of`.
- Not in the plan, from the screenshot beside the mockup and the banks:
  - the card's verdict for a slice whose adhesive comes first now says "reaches its elastic limit in shear first", the solver's own words, as the chat and the slice's line say it; it said "its shear strength", which the next line contradicted ("the adhesive yields before it fails");
  - an answer that marks the model sets its leading value large ("41.82 MPa"), as the mockup does; the heading's words are unchanged;
  - a marked web sets the upper faces aside ("See inside"), since the web is inside the box;
  - a part's numbers picked by the chat or the View menu stand under the page's name, not over it;
  - the chats' foot (the subject and the message box) is opaque, so no words show through it as they scroll, and the wing's chat brings a message just sent to the top of its column, as the repair's does.

## Why (evidence)

- `tests/model-marks.test.ts`, on the engine's answers to the example wing, the wing with caps and the flush repair by hand, solved and followed:
  - the spar's stress is the report's τ12 in the front spar's 45° ply at the root, 41.82 MPa, and its strength ratio 79.08 / 41.82 = 1.891 is the report's R; the skin's is σ1 in the upper skin's 0° ply, 947.1 MPa, 1,504 / 947.1 = 1.588;
  - the marks of which part fails first and of the tip's bend, `checkSpot` equal to `governingSpot`, the subject's answers and pointing words;
  - the analysis read as such and the commands kept, its headings within 60 characters, its numbers each run's own;
  - `peakPart` at the line's point nearest the report's peak, within 0.05 mm.
- The banks (ADR-0121): five wing questions and five repair questions, the founder's among them, with the MCP tools' answers. `npx tsx --test tests/assistant-questions.test.ts` 30 pass; `api/tests/test_assistant_questions.py` 34 pass; `mcp-server/tests/test_questions.py` 91 pass.
- `tests/browser/wing.spec.ts` and `repair.spec.ts`: the founder's questions asked, the part marked on the model, shown again after it was closed, the next step tapped, a part asked about, "here" answered with it and the subject cleared. The wing and repair suites: 36 pass.
- Not yet run: the real-model Assistant check (ADR-0121, check 2), which waits for the founder's go.

## Consequences

- An answer about a part and the part on the model are one: the engineer sees where, and its numbers, without searching.
- The founder's "give me the patch analysis" gets the repair's numbers instead of a refusal.
- The working of each number (plan slice 6) can hang from these answers.
- A question about a part the hand calculation does not work, such as a rib's stresses, still has only a plain no.

## How we will know it was wrong

- An engineer reads the stress nearest its strength as the largest stress, or asks for the largest σ1 and finds no answer.
- A mark lands on a part other than the one the answer names, or a subject's numbers are of a wing or a repair no longer shown.
- The steps read as padding: engineers skip them, or ask what they mean.
