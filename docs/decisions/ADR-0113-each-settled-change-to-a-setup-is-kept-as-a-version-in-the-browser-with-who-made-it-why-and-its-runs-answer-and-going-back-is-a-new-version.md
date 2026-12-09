# ADR-0113: Each settled change to a setup is kept as a version in the browser, with who made it, why, and its run's answer, and going back is a new version

- Status: Proposed; the versions are kept by the server, the browser keeping a copy, by [ADR-0143](ADR-0143-a-models-setup-is-changed-through-typed-tools-in-the-api-that-the-page-the-mcp-server-and-the-workspaces-planner-share-and-the-server-keeps-its-versions.md); a change's reason is for the change made with it and is timed when that change is seen, since amendment 1
- Date: 2026-11-18
- Decided by: Founder, 2026-11-17, on a review of the workspace he shared ("Model history, revisions, and traceability ... Every consequential change should be traceable and reversible"), choosing it among the gaps offered: "point 2 3 and 4 is good" | Drafted by: Claude Code
- Related: [ADR-0111](ADR-0111-the-fea-workspace-sets-a-model-up-in-a-model-tree-on-the-left-in-the-words-of-any-finite-element-program-and-the-chat-changes-the-same-tabs.md) (the model tree the History sits in), [ADR-0109](ADR-0109-a-persons-past-analyses-are-listed-from-their-own-jobs-each-with-the-answer-its-run-wrote-and-one-opens-again-as-it-was-solved-from-the-files-that-run-stored.md) (past runs, kept by the server), [ADR-0088](ADR-0088-the-model-proposes-rows-from-the-engineers-words-a-source-guard-keeps-what-the-message-writes-and-the-engineer-ticks-what-enters.md) (changes made by talking), [ADR-0001](ADR-0001-deterministic-engine.md); `lib/model-versions.ts`, `components/studio/use-versions.ts`, `components/workspace/history-tab.tsx`
- Area: website

## Context

- The workspace keeps one copy of a project's setup: each edit, by the engineer or by the assistant from a message, replaces it. A run's values are kept by the server (ADR-0109), but not which edit led to it, and an edit cannot be undone except by typing the old value again.
- A review the founder shared on 2026-11-17 asks that every consequential change be traceable and reversible: who made it, the values before and after, why, and the run made from it; and that the only copy of an earlier state is never overwritten. Asked which gaps to build, the founder chose this one with two others.
- A typed value changes the rows once per key pressed; a change from the chat or a click changes them once.

## Options considered

1. *Keep each settled change as a version in this browser, per project; going back is itself a new version (chosen).* A change counts once it has been still for 1.2 s, so a value typed key by key is one version; a change the assistant makes is kept apart from typing still settling. Nothing on the server changes. The versions are lost with the browser's site data, and another browser does not see them.
2. Keep the versions in the project the server stores (ADR-0062 part 6). Rejected for now: each edit is sent to the server; fifty copies of the setup in every save is a larger request on every key, and the projects table would need a migration. A later step if the founder wants versions across devices.
3. Undo and redo only, with no list. Rejected: no record of who changed what, and no comparison of runs, which the review asks for.
4. A version per key pressed. Rejected: a number typed as "250" would be three versions.

## Decision

- **A version** holds the rows and a plate's lists, when, who ("you", or "the assistant" for a change applied from a message), why (the message, the chip clicked, "Start over", "Back to version 3"), and what changed from the version before, in the rows' own labels ("Element size (mm): 2 → 4"), the plies as one layup ("[45/0/-45/90]s → [0/90]s") and a plate's lists as their sentences. The date the page fills in is not a change.
- **When.** A change becomes a version once it has settled (1.2 s). A change the assistant is about to make first keeps any typing still settling as the engineer's own version. A run settles the setup at once and marks the version it was made from; once its results are read, their reaction, largest displacement and first-ply failure, printed from the package's values, are kept on that version.
- **Going back** to a version sets its rows and lists again and is kept as a new version ("Back to version 3"): nothing is overwritten. The check and the results shown are cleared, as for any change; the live solve answers the setup again.
- **History** is the last panel of the model tree: "Undo the last change", then each version newest first with a "Go back to this" button and a box to tick; two ticked show what differs between them and each run's answer side by side.
- **Where kept.** In this browser's storage, per project, the last 50 versions.

## As built (2026-11-18)

- `lib/model-versions.ts`: `withVersion`, `changesBetween`, `withRun`, `withResult`, `comparison`, `readVersions`, `writeVersions`, `MAX_VERSIONS` (50).
- `components/studio/use-versions.ts` (`useVersions`, `SETTLE_MS` 1200): in the project context as `versions` (`list`, `attribute`, `restore`). The chat calls `attribute` before it changes the rows: the assistant with the message for a typed change or an applied proposal, "you" with the chip's words for a click.
- `components/workspace/history-tab.tsx`, under the tree in `components/workspace/tension-screen.tsx`; styles in `app/workspace/workspace.css`.

## Why (evidence)

- `tests/model-versions.test.ts` (4): a settled change is a version with its changes in the rows' labels and no change adds none; going back is a new version and the oldest go past 50; a run marks its version and keeps its answer, and two versions compare; versions are kept per project and a blocked or odd store gives none.
- Browser, `tests/browser/studio.spec.ts` "the model tree": "use 4 mm elements" is kept as a version by the assistant with the message; the run's answer is on it; two versions compare; "Undo the last change" brings the element size back and is kept as "Back to version …".
- `npm test`: 426 tests, 425 pass, 1 skipped. `npm run typecheck`: clean. The whole studio browser suite: 55 passed (5.6 min).
- UNVERIFIED: not deployed; no engineer has used it.

## Consequences

- Every change is listed and any setup can be had again, in the browser it was made in.
- A run's answer is tied to the setup that made it, so two runs can be compared by what differed.
- Versions do not follow the engineer to another browser or device, and clearing site data loses them (option 2 is the step for that).

## How we will know it was wrong

- An engineer looks for a version on another device, or loses versions they relied on.
- A change is put down to the wrong author, or one edit shows as several versions.
- The History is not opened, or "Undo the last change" is asked for in the chat instead.

## Amendment 1, 2026-12-01 (the reason said for a change is for the change made with it, timed when that change is seen; a word whose caller changed nothing is dropped; drafted, not yet confirmed by the founder)

**Context.** A version's "by" and "why" are said just before the change is made (`attribute`) and taken when the change settles, 1.2 s after the last edit, if said less than 6 s before. The browser scenario of [ADR-0147](ADR-0147-a-flat-panel-is-read-from-a-step-file-into-a-plates-size-rows-on-the-server-previewed-and-applied-as-typed-changes-and-the-file-is-not-kept.md) lost the reason two ways on a busy machine. The page drew the changed plate for 5 to 7 s before the timer ran (logged: the change seen 14 to 26 ms after the word, the settle 5.2 to 7.2 s after it), so the word had expired. And a timer still running from a value typed just before could fire between the word and the change, and take the word for no change. The first form of this amendment, on the branch and never merged, kept the word past any settle of the setup it was said on while the word was fresh. A review of the branch on 2026-12-01 found what that cost: a message that changes nothing (a row set to the value it holds) left its word in place, a run started a second later no longer cleared it, and an edit the engineer began within 6 s was put down to the assistant however late it settled. The rule before the amendment cleared the word at the run. This text is the amendment as corrected.

**Options.** A longer window: any length is wrong on a slower machine, and a longer one puts more of the engineer's later typing down to the assistant. Take the word at once and make the version without waiting to settle: the typing that follows within the 1.2 s would be a second version. Time the word when the change is first seen and keep it past any settle of the setup it was said on: the first form, which the review showed puts an engineer's edit down to the assistant. Time the word when its change is seen, look for that change at the first draw after the word and drop the word when there is none, and keep it past a settle of the unchanged setup for one settling time only: chosen.

**Decision.** The word carries the setup it was said on. Whoever says a word sets the rows in the same turn, and the hook draws the page once for every word, so the first draw after the word shows its change: the change is seen then, and the 6 s are counted to then. When that draw shows the setup the word was said on, its caller changed nothing: the word is for no change and is dropped (`afterTurn`), so an edit made afterwards is the engineer's. Before that draw, a settle of the unchanged setup (the timer of a value typed just before) leaves the word in place for one settling time, 1.2 s, at most; any other settle of the unchanged setup, a run's start among them, drops it. The rule is `saidFor`, `seenChanged` and `afterTurn` in `lib/model-versions.ts`; the hook (`components/studio/use-versions.ts`) asks them. It holds for the assistant's changes, for a file's sizes and for going back to a version, which use the same word. A caller that said its word and set the rows in a later turn would lose the word, not gain a wrong one; none does. A wing's versions (`use-wing-versions.ts`) are not changed.

**Evidence.** `tests/versions-hook.test.ts` runs the hook itself under React with the test's clock and timers. On the first form two of its five scenarios failed, the review's own among them: the assistant's word for no change at 0 s, a run at 1 s, the engineer typing from 5.5 s to 20 s, and the version settled at 21.2 s said `'assistant', 'use IM7/8552'` where `'you', null` was expected. With the corrected rule all five pass, the two the first form was made for among them (the timer of a value typed just before the word; a change that settles nine seconds after it was seen). `tests/model-versions.test.ts` holds the three functions. The scenario "a plate's sizes are read from a CAD file in the Geometry step" in `tests/browser/studio.spec.ts` failed 3 runs of 4 with two workers on a loaded machine before the first form (the newest version said "you" and no reason); with the first form every version carried its reason, 1 run of 4 still ran out of the scenario's own 10 s wait for the History, and with that wait at 30 s 4 of 4 passed. With the corrected rule, in Chromium on 2026-12-01: the scenario of a plate's sizes read from a CAD file passed with its version by "you" and "Read from a CAD file"; the three scenarios of versions kept on the server (ADR-0143) and the planner's (ADR-0144) passed; the model tree's scenario (ADR-0111) found its version by the assistant, "use 4 mm elements", and then failed twice where it waits 30 s for a run's results, as it does at the commit before this amendment with its History check left out (at that commit it fails first at the History check). UNVERIFIED: Firefox and WebKit, and nothing of this was seen on the hosted site.

## Amendment 2, 2026-12-09 (a version's reason longer than the server keeps is cut at a word; drafted, not yet confirmed by the founder)

**Context.** Found on the live site, 2026-12-09: a problem stated whole, over 400 characters, became a version's reason. The API keeps at most 400 (`ModelVersionInput.why`) and refused the version with 422, and the page sends versions in order, so every later version of the project waited behind it and none was kept.

**Options.** (1) Raise the server's limit. Rejected: any limit is met by a longer message. (2) Skip a refused version. Rejected: the history would lose a change. (3) Cut the reason at a word below the limit, with an ellipsis (chosen).

**Decision.** `whyKept` and `WHY_LIMIT` in `lib/model-versions.ts`; `versionUpload` sends the reason as kept.

**Evidence.** `tests/model-versions.test.ts` ("a reason longer than the server keeps is cut at a word ..."), which also reads the API's limit from `schemas.py`: passed.
