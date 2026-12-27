# ADR-0247: A laminate stated in values is worked by hand in its own conversation, and only a value its answer moves with is asked for

- Status: Proposed
- Date: 2026-12-27
- Decided by: Founder, 2026-12-26 ("Go" on the brief "Understand new problems first time": sizes given indirectly are worked out, only what the calculation needs is asked for, and every part is answered in the form asked). The page of its own is the drafter's and waits for his yes | Drafted by: Claude Code
- Related: [ADR-0124](ADR-0124-the-workspace-has-three-sections-fea-cad-and-laminate-fea-opens-blank-and-the-chat-sets-it-up-for-the-work-asked-for.md) amendment 6 (a strip told by its layup opens the coupon test; no longer where its ply is stated in values), [ADR-0060](ADR-0060-the-chat-solves-laminate-problems-through-the-case-solver-with-every-value-in-its-own-unit.md) (the Laminate section's own chat, unchanged), [ADR-0144](ADR-0144-one-planner-in-the-api-turns-an-engineers-sentence-into-a-plan-of-typed-tool-steps-the-server-checks-it-and-one-approval-applies-it-and-starts-the-run.md), [ADR-0207](ADR-0207-a-value-stated-by-a-ratio-a-share-or-a-percentage-is-worked-out-by-fixed-code-from-quoted-inputs-and-shown-as-a-line.md), `engine/src/anisotropy_engine/plies.py`, `engine/docs/theory.md` Section 21, `api/src/anisotropy_api/plies_planner.py`, `lib/plies.ts`, `readPlies` in `lib/work-intent.ts`
- Area: engine, api, website, assistant
- Index: A layup whose ply is stated in values, with a question laminate theory answers, is worked by hand in a conversation of its own (`/workspace/plies`): stiffness, strain, ply stresses, the first ply's failure; a value nobody stated is asked for only where the answer moves with it (proposed)

## Context

A strip told by its layup and its pull opened the coupon test (ADR-0124 amendment 6), which draws a specimen and solves it by finite elements. Asked for the stress in the plies, it first asked how long the strip is, how its tabs are made and what mesh to use. Laminate theory answers such a question from the layup, the ply and the load, and none of those three values is in it. The laminate table of the Laminate section solves a load per unit width in one set of units and needs every ply value, whether the answer uses it or not.

## Options considered

1. Teach the coupon test to answer by hand first: rejected. Its page holds a model, and a question about plies would stand beside a drawing nobody asked for.
2. Give the Laminate section's chat the new questions: rejected for now. It fills a table of rows that a person reads and changes, and its answers are that table's results.
3. A page of its own on the pattern of the bolted joint and the flush scarf, with a plan the server checks: chosen.

For a value that is not stated: (a) a fixed list for each question of what it needs: rejected, since what a cross-ply needs an angle-ply does not; (b) a typical value filled in: rejected, a number nobody stated would move the answer; (c) work the laminate twice with two different values in its place and keep the numbers that agree: chosen.

## Decision

- **What goes there.** A message with a layup, or a ply at an angle, at least two of the ply's values or three moduli, and a question of stiffness, strain, stress, load or failure. One that speaks of a panel by its two sizes, of supports, bending bars, buckling, a mesh, the stress beside a hole, or what comes after the first ply keeps the page it had, unless it names laminate theory or ply discount.
- **What is answered.** The moduli, the stiffness matrices, the strain and the stretch, the stress in each ply in its own axes, the average stress over the whole width and over the width left beside a hole, the first ply's load with how it fails, the strength ratio and margin under a stated load, and an estimate of the last load by ply discount. Each question of one message is answered in the order asked.
- **What is asked for.** Only a value that moves the number asked for (option c). No filled-in value is shown, nor a number that depends on one.
- **How strong the answer reads.** The first ply's load is not called the laminate's strength, and what was not checked is listed with it: plies coming apart, free edges, buckling, the stress beside a hole, moisture and fatigue. A ply value outside what plies have is said before the answer.
- **What the message gives and nothing uses** is named under the answer by the server, and a factor of safety left out is said in the verdict itself, as for bolted joints (ADR-0236 amendment 7).
- **A strength ratio with no interaction term stated** for Tsai-Wu takes F12* = -0.5, and the answer says so.

## Why (evidence)

- Closed forms: a cross-ply, an angle-ply, one ply at an angle, a temperature change, an open hole in a quasi-isotropic laminate (3.0) (`engine/tests/test_plies.py`).
- Every number of an unsymmetric laminate equals the engine's older functions worked apart (the same file).
- With a value left out, the numbers kept are those of the full statement (the same file, `api/tests/test_plies_planner.py`).
- Which messages go there and which stay: `tests/plies.test.ts`, `tests/work-intent.test.ts`. Of the question banks, only the composite exam's four questions with typed ply values moved.
- By the real model: no evidence yet. Its bank is `tests/assistant-questions/plies.json`.

## Consequences

- A strip with a library material and no typed ply values still opens the coupon test.
- Two pages work laminates by theory. The Laminate section keeps the table a person fills in; this one reads a statement. Joining them is a later choice.
- Not covered: plies of different materials in one laminate, a sandwich, a bar over supports, a plate held at its edges.
- Migration 0044 lets a kept conversation be of this kind.

## How we will know it was wrong

An engineer's statement that laminate theory answers is asked for a value its answer does not contain, or one that needs a model of the part is answered here as if it did not; or a number kept with a value left out differs from the one worked with it.
