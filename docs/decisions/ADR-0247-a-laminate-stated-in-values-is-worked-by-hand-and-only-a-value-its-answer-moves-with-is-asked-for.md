# ADR-0247: A laminate stated in values is worked by hand, and only a value its answer moves with is asked for

- Status: Proposed
- Date: 2026-12-27
- Decided by: Founder, 2026-12-26 ("Go" on the brief "Understand new problems first time": sizes given indirectly are worked out, only what the calculation needs is asked for, and every part is answered in the form asked) | Drafted by: Claude Code
- Related: [ADR-0060](ADR-0060-the-chat-solves-laminate-problems-through-the-case-solver-with-every-value-in-its-own-unit.md) (the case solver, unchanged), [ADR-0184](ADR-0184-a-bonded-joint-is-an-analysis-of-its-own-worked-by-hand-on-the-stepped-laps-shear-lag-model-two-adherends-of-any-material-steps-of-their-own-and-each-adhesive-answered.md) (the same form of table and description), `engine/src/anisotropy_engine/plies.py`, `engine/src/anisotropy_engine/plies_description.py`, `engine/docs/theory.md` Section 21
- Area: engine, api
- Index: A laminate, or a strip of it, stated in values is worked by laminate theory from one table (`plies_report`): stiffness, strain, ply stresses, the first ply's failure and an estimate of the last; a value nobody stated is asked for only where the answer moves with it (proposed)

## Context

Six of twenty new statements were about a laminate: a layup, a ply in values, a pull or a stress, and a question laminate theory answers. The engine's functions work each part, but nothing put them together from what an engineer states: a total force on a width, a strength asked for as a load, a hole in the strip. The case solver needs every ply value, whether the answer uses it or not.

## Options considered

1. Have the caller put the engine's functions together for each question: rejected. Each caller would settle anew what a missing value touches, and could get it wrong without a sign.
2. One table and one report, as a bonded joint and a bolted joint have: chosen.

For a value that is not stated: (a) a fixed list for each question of what it needs: rejected, since what a cross-ply needs an angle-ply does not; (b) a typical value filled in: rejected, a number nobody stated would move the answer; (c) work the laminate twice with two different values in its place and keep the numbers that agree: chosen.

## Decision

- **What is worked** (`plies_report`). The moduli, the stiffness matrices, the strain and the stretch, the stress in each ply in its own axes, the average stress over the whole width and over the width left beside a hole, the first ply's load with how it fails, the strength ratio and margin under a stated load, and an estimate of the last load by ply discount.
- **What is asked for** (`plies_left`). Only a value that moves the number asked for (option c). No filled-in value is given, nor a number that depends on one: it is null in the report. A load that something fails at is given only where every stress it was picked from agrees too: the least of many ways to fail can be alike in both workings and be another way at the real value. The solver review found this in glass, 1.52 times too high.
- **What is not said to hold.** A load is `at_most` the one given where a strength that a ply is loaded towards is not stated, or a hole's strip has no width. It can then be said to fail and never to hold. By Tsai-Hill, and for the last load, a missing strength can lower the load as well as raise it, so it is asked for and no load is given. The strengths looked at are those a ply is loaded towards by the load and by the temperature before it. The peak at a hole's edge is given for a load along x alone.
- **How a statement becomes the table** (`describe_plies`). One value at a time, each in its own unit, converted by the engine, as for a bonded joint (ADR-0184 amendment 2). A change of the layup keeps the ply's thickness, another ply (another name, or both its moduli) takes the old one's strengths, strains at failure and expansions off, and a direction is about the loads of its own message only: once a push has been spoken of, a load stated later with neither a minus nor a direction is asked about. Carrying a direction from one message to the next was tried first, and each solver review found another order of the words that gave a load the wrong sign; a question now and then costs less. What can't be used is refused, never dropped.
- **A strength ratio with no interaction term stated** for Tsai-Wu takes F12* = -0.5, and the report says so.
- **No page and no route here.** Whatever asks the engine this is a decision of its own. Until then its theory is a subject of its own in the search, as the flush scarf's is: a coupon's or a part's question of why finds what it found, and the shelf every agent searches holds it.

## Why (evidence)

- Closed forms: a cross-ply, an angle-ply, one ply at an angle, a temperature change, an open hole in a quasi-isotropic laminate (3.0) (`engine/tests/test_plies.py`).
- Every number of an unsymmetric laminate equals the engine's older functions worked apart (the same file).
- With a value left out, the numbers kept are those of the full statement: 400 made-up laminates by four criteria (the same file).

## Consequences

- Two ways into laminate theory: the case solver with every value given, and this table.
- Not covered: plies of different materials in one laminate, a sandwich, a bar over supports, a plate held at its edges.

## How we will know it was wrong

A value is asked for that the answer does not contain; or a number kept with a value left out differs from the one worked with it.
