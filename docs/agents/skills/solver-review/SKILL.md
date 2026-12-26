---
name: solver-review
description: How to try to prove a change to a solver wrong before it merges (ADR-0047 amendment 4). Load when you are given the role solver-reviewer, or before you hand over a change that can move a number of the engine or the finite element code. Holds the order of work, the checklist of the ways our solvers have been wrong, how to build a case the author did not try, what counts as a fault, and the form of the finding and of the line the pull request carries.
version: 0.1.0
---

# Solver review

## When to use

- You hold the role `solver-reviewer` and a change that can move a number has been handed to you.
- You built such a change and want to try it yourself first. That does not replace the review: the author's own cases are the ones the author thought of.

The aim is not to confirm that the change works. It is to find an input the product accepts and answers wrongly, and above all one where it says a part is stronger, stiffer or safer than it is.

## The order of work

1. **Read the code before the author's account of it.** Read the diff, then the functions it calls and the functions that call it, and write down in your own words what is computed, from which equations, and what must hold for that to be true. Only then read the pull request's text, the decision record and the tests. Note every place where the two accounts differ. Where there is no change to compare with, because whole files are reviewed as they stand, say so and leave "before this change" out. Helper functions for a small model come from the package's own examples, not from the author's tests.
2. **List what a customer can put in.** Every input the code reads: its unit, the smallest and largest value accepted, what happens when it is left out. Follow each one from the door to the equation that uses it. An input that is read and never used, or used at one value whatever was stated, is a fault.
3. **List every length, load step and time the numerics choose**: element size along and across, steps of load, stopping tolerances, limits on elements or seconds. For each, find what it is tied to, and what it ought to be tied to.
4. **Choose the attacks.** Go through the checklist below and write, for each line, "tried", "does not apply, because" or "not tried, because". Rank what applies by how wrong an answer could be and how likely a customer is to meet it.
5. **Run them.** Make your own cases (below). The author's tests tell you what was thought of; do not spend the review running them again, the pull request's checks do that.
6. **Bring each suspicion to a number.** A suspicion with no wrong number is a question, not a fault. Show the input, the command, what came out, what is right and how you know, and which way it errs.
7. **Write the finding** in the form at the end.

## The checklist

Each line is a way a solver of ours, or of anyone, has given a wrong number while its tests passed.

**Does the number hang on something no customer chose?**

1. Refine every length the mesh has, one at a time, not only the one the study refines. Is each tied to every zone in the model that softens or varies fast, and does the study shorten the elements where the crack or the peak stands? Do it at the ends of the inputs' range and not only at the example, because a mesh that is fine for one part is coarse for another.
2. Halve the load steps, tighten the stopping tolerance, start from another state. An answer to a path problem that moves is not an answer.
3. Reach the limits on purpose: the most elements, the longest time, the largest number of steps. What is said when the run stops there? A partial answer must not read as a whole one.
4. Reorder what is listed: supports, plies, walls, loads. Nothing but the order changed, so nothing in the answer may change.
5. Turn and move the whole model, or state it in other units. The answer turns with it and is otherwise the same.

**Is the value read where and how it is said to be?**

6. Is the value at the place named, or at a point of integration or an element's middle near it? How far is it from a steep place?
7. Is the place one where theory gives no finite value (a sharp corner, a point load, the end of a support, the square end of a bond)? Then the number is the mesh's.
8. Is a mean said to be a largest, or a first event read at the load step where it was seen instead of the load where it happened?

**Is the physics kept as the state changes?**

9. Damage: is the energy a crack spends the energy stated, on every mesh, in every element shape, and where many elements are in one state together? Does every stiffness that should fall with the damage fall, including those added beside the material's own?
10. What unloads, contacts, closes or turns: does the state rest in balance? Add the forces up yourself, along the load and across it.
11. Where the movement is large, the wall is thick or the layers are of very unlike stiffness, does the theory still hold? Is the customer told where it stops?

**Does the answer stand beside what must be true?**

12. A closed form, at a limit where one exists: one layer, one material, a very long or very short part, a very soft or very stiff layer, no load, no damage.
13. A bound: a part with a hole, a crack or less material cannot hold more than the same part without; a joint cannot hold more than what it joins; a limit from energy cannot be passed.
14. A direction: raise one input and say first which way the answer must move. Then look. Turn the sign of every load and every move: is a part that was pulled also answered when it is pushed, by the same number, and does the answer say that it may buckle?
15. Another route in our own code to the same number. If the two share the step you doubt, their agreement says nothing. Say what they share.

**Is what is said true?**

16. The words beside the number: "settled", "agrees", "checked", "not known". Find the input for which that word is printed and is false. "None found" is a result of the mesh and of the search too: is it checked as a number is? And where the words allow the number to move with the mesh by so much, does the product's own example stay inside that on a finer mesh?
17. The error a customer cannot see: what does the answer leave out, or not check, and is that said beside the number, where it is read, and not folded away?
18. Jobs already kept: does the change need a file in `library/solver-faults/`, and does the file touch every job it should?
19. A change to what a message is read into: does a value written in the new form still pass every check that the plain form passes (its sign, its unit, that the message states it)? And when a second message changes one thing, does what was stated for the old thing still hold?

## Building a case the author did not try

- Start from the repository's own example, and move **one** input at a time to near each end of what is accepted or of what an engineer would really use. Take the range from published materials and real parts, not from the example.
- Then move the two inputs that matter most together, to the corner where the answer is most in doubt.
- At each case solve at least two meshes, so a wrong number and an unsettled one can be told apart.
- Prefer cases with an answer from outside the code: a closed form, a bound, an equilibrium.
- Use made-up parts only. Never a benchmark's statement, a customer's model, class material or a number from a licensed program (ADR-0042, ADR-0133).
- Keep every input file and command, so the author can run the same thing.

## What counts

| Grade | When | What it does |
| --- | --- | --- |
| **Blocks, unsafe** | An input the product accepts gives a strength, a stiffness, a life or a margin that is too good, by more than the error stated beside it, and nothing beside the answer warns of it | The change does not merge until it is fixed or that input is refused |
| **Blocks, wrong** | The same, erring on the safe side by more than 10 %, or a wrong place, ply or mode | As above |
| **Limit** | The number is outside what the theory holds for, and the answer does not say so | Merges once the words say it |
| **Note** | A question, a fragile step, a missing test | The author answers; it does not hold the merge |

A number beside the main one, such as a share or a comparison, is graded as the main one is. A warning that is true and speaks of something else is no warning. An input that was refused before and is answered wrongly now is the change's own fault.

A fault that was there before the change is reported the same way and marked "before this change". It does not hold the change that did not cause it, unless the change makes it easier to reach; it goes to the findings list with its owner.

## The form of a finding

```
Grade, and one line: what is wrong and which way it errs.
Input: the file or the values, all of them.
Run: the command and the commit.
Came out: the value. Right: the value, and how it is known.
Reaches: which customers' parts meet it.
Cause: file:line, or "not known".
```

End with the list of lines of the checklist: tried, does not apply, not tried. What was not tried is said as plainly as what was found.

## The line in the pull request

The pull request's description carries one line, and `scripts/solver-review-check.mjs` reads it:

- `Solver review: clear at <commit>` when nothing blocks. The commit is the one reviewed; if a file that computes changes after it, the line no longer holds and only what changed is reviewed again.
- `Solver review: not needed - <reason>` when no number can move: words, a refactor whose outputs are shown to be the same, an input's reading. The author may write this one, and the merge desk reads the reason.

## Pitfalls

- Stopping at the first fault. It explains one wrong number; the checklist has others.
- Agreeing because the account is well written. The change most in need of a review is the one that explains itself well.
- Calling a difference a fault because a finer mesh moved it by a percent the answer already states.
- Trying a hundred cases near the example. Ten at the ends of the range find more.
- Fixing the fault. The author fixes it; a reviewer who fixes has no reviewer.
