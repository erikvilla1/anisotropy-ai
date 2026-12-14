# ADR-0149: The CAD page edits the project FEA opens, shows each typed shape change over the part, and keeps it only on Apply

- Status: Proposed; "Analyse it in FEA" becomes Send to FEA, held while a change is shown or the check refuses the part, by [ADR-0154](ADR-0154-the-coupon-goes-from-cad-to-fea-on-one-project-feas-geometry-tab-shows-the-sizes-cad-holds-and-edit-in-cad-goes-back-to-the-same-part.md); that a part starts from a template is replaced by [ADR-0206](ADR-0206-the-model-tree-is-built-by-the-agents-on-one-general-model-no-template-is-picked-first-and-a-part-stated-in-words-is-drawn-as-the-file-a-part-brought-in-is-read-from.md) (founder, 2026-12-08), and this record's routes stay until their flow moves onto the one model; a change the part cannot be made with says so and keeps Ignore alone since amendment 1
- Date: 2026-12-01
- Decided by: Founder, 2026-12-01: "keep going", on slice 2 of the Claude Doc "CAD first, AI inside: the plan for wings, coupons and patch repairs", which reads: "The CAD page for the coupon and the plate. Pick a template, see the part in 3D, change sizes and features on the left or through the assistant on the right. Preview over the old shape, Apply, versions." and "short clear sentences are read by fixed patterns at once; only loose sentences go to the model". The layout, the words, the reader's patterns and every choice below are the drafter's | Drafted by: Claude Code
- Related: [ADR-0148](ADR-0148-cad-reads-and-changes-a-coupons-or-a-plates-shape-through-its-size-rows-by-typed-shape-changes-that-the-fea-setup-check-judges.md) (the shape routes this page reads), [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md) (the CAD section, a placeholder until now), [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md) (layout D), [ADR-0143](ADR-0143-a-models-setup-is-changed-through-typed-tools-in-the-api-that-the-page-the-mcp-server-and-the-workspaces-planner-share-and-the-server-keeps-its-versions.md) (versions), [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md) (the Apply this page follows), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (what no chat sends a model), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (the question banks), `components/workspace/cad-*.tsx`, `lib/cad-shape.ts`, `lib/cad-chat.ts`
- Area: website, assistant

## Context

- ADR-0148 gave the API a shape map of a coupon or a plate and typed shape changes (set, scale, add, a feature on or off), judged by the fea package's own setup check, and applied to a kept project as a version. Nothing in the browser used them: `/workspace/cad` was a placeholder that sent every message to FEA.
- The FEA page keeps one project per browser and on the service (ADR-0062, ADR-0143); its tree, model and chat sit in layout D (ADR-0134). A CAD file's sizes already apply to a plate by the same pattern: a preview on the service, then Apply on the preview's digest, refused as stale when the setup moved (ADR-0147).
- The founder asked that the AI feel inside the product, that every change be fast, and that answers be short and plain (chat-answers-short).

## Options considered

1. A CAD page with a project of its own, sent to FEA as a copy. Rejected: two copies of the same rows, and "Send to FEA" would have to merge one over the other.
2. The CAD page edits the same project FEA opens, through the shape routes; a change is drawn over the part and kept only on Apply, as one version. Chosen.
3. Every edit kept at once, with Undo. Rejected: the check may refuse a part a change makes (a tab longer than half the length); showing it first, with the check's word, lets the engineer see that before anything is kept, as ADR-0147 does for a file's sizes.
4. Every message of the CAD assistant read by a model. Rejected for this slice: the sizes, the features and their names are on the page, so short sentences ("make it 20 % longer", "add a 6 mm hole", "tab length 40") are read by fixed patterns at once, with no model call and no cost; a loose sentence a pattern cannot read says what it can read. The model for loose sentences is a later slice.

## Decision

- **One project.** `/workspace/cad` opens the project the FEA page opens (`ProjectProvider`, with our kernel's live preview off: the run is FEA's). With no part yet it shows the templates: a coupon (the D3039 tension coupon, its test row set to unnotched tension) and, where plates are offered (ADR-0089 amendment 7), a flat plate. "Analyse it in FEA" opens FEA on the same project. The CAD tile, and a request the start box sends to CAD, open it on a blank project, as FEA's tile does (ADR-0124), so a part is never started over work already there.
- **The tree** (left, layout D): Template; Sizes, each size as written or, blank, the size the standard chose in grey, with the check's mark on a size it names and the standard's size classes as buttons; Features, each on or off, added with the sizes it needs, or taken off; Zones for FEA; History (the versions, ADR-0143). Typing a size and pressing Enter, a class button, and Add or Remove each stage a typed change; nothing is kept yet.
- **The part** (centre): the part in 3D, drawn from its rows with the chosen sizes filled in for the drawing only. A staged change is drawn as the part after it, with the part as it is dashed over it and a key that says so; each size it moves shows where it goes in the tree ("→ 300 mm").
- **The change's card** (under the part): one line per size moved, as the API worked it out; the check's word on the part as changed, in one line ("The sizes are fine. The whole part is checked once FEA has its material and its plies."); Apply, and Discard. Several staged changes are previewed together. A change the API refuses shows nothing and says why beside the size or in the chat. Apply follows ADR-0147: on a kept project the change is previewed again on the service and applied on that preview's digest, by the engineer ("Shape changed in CAD") or by the assistant (its sentences as the version's reason); where the service has no such route, the preview's rows are set in this browser; a setup changed since, or another project opened, applies nothing and says so.
- **The CAD assistant** (right): `routeCadAsk` in `lib/cad-chat.ts` reads a message by fixed patterns, against the size names the shape map gives, into one of: a template started; a typed change, shown over the part with Apply and Ignore under it ("apply" and "no" answer it too); the sizes, all or those named; whether the part can be made; a question back for a missing number or an unclear one ("400 x 300"); a refusal for what the template has not got (a thickness, a second hole, a winglet) or cannot do; FEA, Laminate or the wing page opened; what no chat sends a model (ADR-0139); and otherwise what it reads, with examples. Every clause of a message is read or none is. A message sent while the part is being read is answered when the reading ends, and, where the part could not be read, the answer says so. A relative change is sent as the engineer said it (a factor, an amount): the API works out the size.
- **The bank.** `tests/assistant-questions/cad-page.json` asks the assistant on five pages (no part, a coupon just started, a coupon with its plies, a plate, a coupon with bonded tabs), and the site check asks the two a customer reaches.

## As built (2026-12-01)

- `lib/cad-shape.ts` (reading the shape map and its previews, what the page shows of them, Apply), `lib/cad-chat.ts` (the reader and its answers), `lib/studio-api.ts` (`readShape`, `previewShapeChanges`, `projectShapeChanges`), `lib/studio-copy.ts` (their failure words).
- `components/workspace/cad-context.tsx` (the part's state: the shape read 250 ms after the setup settles, the staged changes, Apply, a template started), `cad-rail.tsx`, `cad-stage.tsx`, `cad-chat.tsx`, `cad-workspace.tsx`; `components/studio/sketch-canvas.tsx` draws a dashed part under a change (`ghost`); `components/studio/project-context.tsx` takes `live`.
- `app/workspace/cad/page.tsx` in layout D; `lib/site-nav.ts` counts it a canvas page; `lib/workspaces.ts` drops the CAD tile's "planned".
- Tests: `tests/cad-shape.test.ts` (10), `tests/assistant-questions/cad-page.json` (43 questions), `tests/browser/cad.spec.ts` (3 scenarios on the API's own answers in `tests/fixtures/cad`, written by `scripts/make-cad-fixtures.py`), the site check's pages `cad-new` and `cad`.
- Different from the plan: no model reads a loose sentence yet; versions are the History panel FEA has, with no compare view of two shapes.

## Why (evidence)

- `npx tsx --test tests/cad-shape.test.ts tests/assistant-questions.test.ts tests/site-check.test.ts`: 62 passed on 2026-12-01. `npx playwright test cad.spec.ts` against a dev build: 3 passed (25 s).
- Seen in a browser on 2026-12-01 against a local API with every test offered: a coupon started, "length 250, width 15, tab length 56" shown over an empty stage and applied, "make it 20 % longer" drawn as a 300 mm part over the 250 mm one dashed, a width typed in the tree, bonded tabs added from the Features row, and FEA opened on the same 15 × 250 mm coupon.
- Timings: no evidence yet on the hosted site; locally a preview answered in about 20 ms with a warm worker (ADR-0148).

## Consequences

- A part made in CAD is the part FEA analyses, with no copy and no merge; its versions are FEA's.
- The assistant answers a short sentence with no model call; a loose one ("make it a bit chunkier") gets "I couldn't read that" until the model slice.
- A plate is judged `incomplete` until FEA holds and loads it (ADR-0148), so its card says what FEA still needs.
- Dragging a size on the model (slice 4) stages the same typed changes this page stages.

## How we will know it was wrong

- An engineer edits a part in CAD and FEA shows a different part.
- A sentence the founder or a user types that a pattern reads into a change they did not ask for (the bank holds every such case once found).
- A preview on the hosted site slower than half a second, which would make typing a size feel slow.

## Amendment 1, 2026-12-14 (a change the part cannot be made with says so in the chat, names the next step and keeps Ignore)

**Context.** The site check of 2026-12-13 (issue #275, sorted in the answer checker's notes) found the repair's CAD assistant answering
“make the steps 40 mm long” and “use a 0.2 mm bondline” on the example repair with “Shown over the repair”, the check's reason under it,
and no chip: the change is shown and kept pending, but with the change the repair cannot be made, so Apply is never offered, and the
card named no next step. The judge read it as a change with nothing to tick. The coupon's and the wing's CAD assistants (ADR-0156,
ADR-0157 follow this page) answer the same way.

**Options.** (a) Refuse the change outright, as a change that cannot be written is refused: rejected, because the change can be drawn and
the engineer may want to see it over the part, or follow it with the change that makes it fit (a bigger panel), which the pending list
allows. (b) Offer Apply anyway: rejected, the check refuses the part (this record's Decision). (c) Keep showing it, say in the heading
that the part cannot be made with it, add one line naming the next step, and keep Ignore alone: chosen.

**Decision.** On the coupon's, the wing's and the repair's CAD pages, a change whose check fails is headed “Shown, but the <part> can't
be made with it”, keeps the check's reason, adds “Say a further change that makes it fit, or Ignore it to put it away.” and shows the
Ignore chip without Apply (`lib/cad-change.ts`; the three `components/workspace/cad-*chat.tsx`). A change the part can be made with is
headed “Shown over the <part>” as before. The drafter's choice, on the answer checker's request (criterion 11 of the
`chat-answer-quality` skill: a refusal says what to ask instead).

**Evidence.** `tests/cad-change.test.ts`; `tests/browser/cad-repair.spec.ts` (“a change the repair cannot be made with is shown in the
chat ...”). The site check reads the live answer again after this is deployed.
