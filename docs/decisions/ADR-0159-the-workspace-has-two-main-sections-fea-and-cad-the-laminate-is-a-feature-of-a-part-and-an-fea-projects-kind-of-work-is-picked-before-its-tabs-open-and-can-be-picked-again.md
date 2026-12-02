# ADR-0159: The workspace has two main sections, FEA and CAD; the laminate is a feature of a part; an FEA project's kind of work is picked before its tabs open and can be picked again

- Status: Proposed
- Date: 2026-12-02
- Decided by: Erik (pending) | Drafted by: Claude Code, asked for by the UI/UX lead
- Related: ADR-0124 (the workspace's sections), ADR-0134 (layout D), ADR-0154 (CAD to FEA on one project)
- Area: website

## Context

The UI/UX lead, after a review with a partner on 2026-12-01, found three things in the hosted workspace:

1. Laminate sits beside FEA and CAD as a main section, but it is a feature of a part (its layup), not a place an engineer starts.
2. On an FEA project not set up yet, every icon of the model tree's rail opens a tab, though there is nothing in any tab until the kind of work is picked.
3. Once Coupon test (or another kind) is picked, there is no way back to the pick.

These are the first two steps of a larger plan (projects with parts, one assistant across the workspace, one headline workflow) whose headline part is still being decided.

## Options considered

1. Keep three sections (ADR-0124). Pro: no change. Con: the lead's finding stands; Laminate reads as a peer of FEA and CAD.
2. Delete the laminate page. Pro: one less page. Con: loses the ABD, ply stress and first-ply failure hand check people use, and the requests ("ABD matrix of a [0/90]s laminate") that open it.
3. Keep the laminate page without a tile, reached from the layup of a part and from a request (chosen).

For the pick: (a) a Change button that clears the setup; (b) a Change button that returns the project to the pick and keeps its rows, so picking Coupon test again brings them back (chosen); (c) a confirm dialog before changing. With (b) nothing is lost, so no confirm is needed.

## Decision

- `/workspace` shows two tiles, FEA and CAD (`MAIN_SECTIONS` in `lib/workspaces.ts`). The laminate page stays at `/workspace/laminate`; its projects still list and open.
- The tension screen's Layup tab offers "Laminate hand check", which opens the laminate page with the layup and, for a library material, the material, read by the laminate chat as if typed.
- On an FEA project not set up yet, the rail's tab buttons are disabled with the words "pick what you are analysing first"; only the model tree's own button works.
- On a set-up FEA project, the kind of work shows with Change in the project card and at the tree's top. Change returns the project to the pick, rows kept; it is not offered while a run is under way, or while an imported model or a past analysis is open.

## Why (evidence)

The lead's review and screenshots of 2026-12-01. No user testing yet.

## Consequences

Laminate is reached in one more click from a coupon, and the start box still routes laminate requests. The `WORKSPACES` list keeps all three sections, so links and handoffs are unchanged.

## How we will know it was wrong

If engineers in the closed beta ask where the laminate calculator went, or open it more often from its URL than from a part's layup.
