# ADR-0227: The part page is docked panels as the rib mock draws them, and the start screen is the one approved on 2026-12-07

- Status: Proposed; its start screen replaced by a conversation, by [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md) amendment 4 (amendment 1 here)
- Date: 2026-12-11
- Decided by: Founder, 2026-12-07 ("Yes, as proposed", on the start screen and stage card of the workspace-for-agents proposal); Founder, 2026-12-11 ("why does the workspace still look like this", "what happened to what we planned" and "what about this", with a picture of the live start page and one of the rib mock) | Drafted by: Claude Code
- Related: [ADR-0134](ADR-0134-the-fea-workspace-is-the-model-across-the-window-with-the-chat-full-height-on-the-right-and-a-results-card-under-the-model.md), [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md), [ADR-0224](ADR-0224-a-study-of-a-size-draws-the-part-again-at-each-value-solves-and-weighs-each-and-picks-the-lightest-that-passes-the-engineers-rules.md), `components/workspace/canvas-shell.tsx`, `components/workspace/part-workspace.tsx`, `components/workspace/part-stage.tsx`, `components/workspace/chooser.tsx`, `app/workspace/canvas.css`, `app/workspace/workspace.css`
- Area: website

## Context

Two pictures were agreed and not built. The start screen of the workspace-for-agents proposal (one box, a strip to bring a file, the sections as small links, the agents who work on a project) was approved on 2026-12-07; the live start page still had the box, three large section tiles and a text link for a STEP file. The rib mock of 2026-12-11 (a part's study in a CAE-style frame: a bar across the top with the project's name and what it waits for, the model tree docked on the left with the files under it, the 3D view in the middle with a parameters panel, the study's table and chart under the view, the assistant on the right, a status line at the foot) was the target of the rib plan; its pieces built the abilities (values by element, the size study, which sizes may change, any STEP part rebuilt as sizes) but the part page kept layout D of ADR-0134, panels floating over the model.

## Options considered

1. **Keep layout D and only restyle it.** Least change; it does not give the founder the picture he asked about: floating cards over the model, the study's table hidden behind a button over the model, no top bar or status line.
2. **A docked layout as a second mode of the one shell, used by the part page first (chosen).** The shell draws either layout from the same state and the same places (slots), so a stage puts its parts in the same places either way and every test id stays; the other pages keep layout D until each is moved and pictured.
3. **A new shell for the part page only.** Duplicates the tree, chat, details and keyboard rules the shell already holds, and two copies drift.
4. **Projects on the start screen as cards, as the mockup draws them.** Left for later: the list's tests read it as table rows, and the cards need words per kind (what each project is at) that the list does not hold yet.

## Decision

- `CanvasShell` takes `layout: "float" | "docked"`. Docked, at 900 px and wider: a 44 px bar across the top (the tree's button, the logo, the project's name and kind, a badge of what it is at, the stages, home), the model tree docked on the left with the project's files at its foot, the model in the middle over a band of results (the card's three columns), the assistant docked on the right under an "Assistant" tab, and a status line at the foot (how to turn the model and the keys; the units). The details open in the band under the model in the results' place, so the model, the details and the chat stay in sight together. Below 900 px it is layout D's narrow sheet under the bar. Flat near-black panels parted by one-pixel lines, the mock's colours.
- The part page uses it. Its badge says what the project is at in two or three words ("Awaiting your choice" while a design or a study's answer waits to be taken). A study's picked size, its numbers, its result and Take sit in a "Parameters" panel over the model's top right corner on a wide screen; its overview (the table and the chart, side by side where there is room) opens under the model when the study's answer first shows, once per solve.
- The start screen is the approved one: "Say it in a line, or bring a file. The agents set it up and you approve each stage before anything changes."; a dashed "Bring a file" strip with "STEP part"; the example sentences with "Open a section: FEA CAD Laminate" as small links beside them; "Who works on it" with the eight agents by the names their files give them. The Abaqus and Ansys chips of the mockup are not shown: bringing those files is not offered from the start screen today.

## As built (2026-12-11)

- `components/workspace/canvas-shell.tsx`: the docked render beside the floating one, sharing the stages list, the details box, the chat and the sheet's tabs; the free area is the whole model's area when docked; Esc no longer closes a docked tree on a wide screen.
- `app/workspace/canvas.css`: the docked rules under `.cv-shell[data-layout=docked]`, the parameters panel, the files list.
- `components/workspace/part-workspace.tsx`: `layout="docked"`, the badge, `PartFiles`, the units. `components/workspace/part-stage.tsx`: `useWide`, the parameters panel, the study's overview opened once per solve.
- `components/workspace/chooser.tsx`, `app/workspace/workspace.css`: the start screen.
- Tests: `tests/browser/part.spec.ts` (a pictured test of the rib's study at the three sizes; the study test now finds the overview open), `tests/browser/workspace.spec.ts` (the sections as links, the file strip, the agents).

## Why (evidence)

- The founder's own words and pictures of 2026-12-07 and 2026-12-11 (above).
- Pictures beside the mocks at 1440x900, 1568x717 and 390x844, taken by `PART_SHOTS=<folder> npx playwright test tests/browser/part.spec.ts -g "rib's size study"`.
- Test results are listed in the pull request.

## Consequences

- The part page and the other workspace pages look different until each moves; each move is one prop and its pictures.
- The details of a solve, a design or a repair now take the band under the model while open; their "Details" button closes them from the band's own close button.
- The parameters panel can cover the far end of a long part at the home view; the engineer turns or zooms it away.

## How we will know it was wrong

- The founder, shown the pictures beside the mock, says the part page still does not look like it, or that the frame is worse to work in than layout D.
- An engineer cannot find the answer of a solve with the details open (they hide the results band while open).

## Amendment 1, 2026-12-23 (the start screen is a conversation; step 2 of the chat-first workspace, "Approve all five steps")

**Context.** This record made the start screen of 2026-12-07: a box, a strip to bring a file, the sections as small links, and the agents
who work on a project. The founder has since chosen a workspace that opens on a conversation.

**Decision.** `/workspace` is the opening conversation of ADR-0124 amendment 4. The box, the example sentences and the sections as small links
stay on it, a part's file is brought by the clip beside the box, and the projects are the list on its left. "Who works on it" is no longer
shown: the plan's stages already name what each agent does when it does it. The docked part page is as this record decided, with the
views in its bar.

**Evidence.** ADR-0124 amendment 4.
