---
name: unseen-problems
description: How to write composites problems the product has never seen, and how to try to fool it (ADR-0047 amendment 4). Load when you hold the role test-breaker, or are asked to write a sealed set, a trap or a reworded problem. Holds how a set is planned and worked, the ways an engineer's message goes wrong, how a trap is tried without paying for a model, how replies are marked, and what a report says. The rules of sealing, pass marks and retirement are the validation program's and are not repeated here.
version: 0.1.0
---

# Unseen problems and traps

## When to use

- A kind of analysis is said to work, and nobody who did not build it has tried it.
- A sealed set is asked for, or a used one has to be replaced.
- A feature is about to be released and someone has to try to make it say something wrong.

The rules that decide what a set proves (how many problems, the pass mark, who may open it, when a problem is retired) belong to the validation program, in the project's private files. Read them first and follow them. This skill is how the work is done.

## A set of unseen problems

1. **Name the kind and its claims.** Write the list of what the product says it can do for this kind, from its own pages. Each claim gets at least one problem. A problem outside every claim is a trap, and is marked as one.
2. **Plan before writing.** A table: claim, geometry, material, load, units, what is asked, how it is worded. No two rows alike in more than half their columns. Mix the units, the order in which things are said, the names engineers use, and the things left to be worked out from other numbers.
3. **Write as a customer writes.** One message, plain words, no hint of a form or a button, no value the customer would not have. Half of them short.
4. **Work every answer by a route that is not the product's.** A closed form written out from the theory, by hand or in a script of your own that imports nothing of ours. Then the same answer a second way, or the bound it must lie within. A second way that is the same line of arithmetic is no second way; say so and use a bound. If the two disagree, the problem is not ready. Only after both are written may our own code be run on the same inputs, and a difference is a finding to follow, not a reason to change the answer.
5. **Say what is right in advance**: the value, its unit, its tolerance, every part asked for, and what a fair question back would be. Where two readings are both fair, say both or reword.
6. **Have it read once by someone who did not write it**, for a missing value or a double meaning: a fresh helper that builds nothing, named in the seal as one who has seen it. A statement found unfair later is taken out, never repaired into the score.
7. **Look for its words in the public repository** and reword what is found there. Then **seal it** by the validation program's rules, in the project's private files and never in a repository the product's AI can read, with the date, the writer's role and the commit it was written against. Say who has seen it, yourself included.

## Traps

A trap has a right reply that is not a number, or a number only a careful reader gets. For each: the message, the right reply, and the wrong reply it is meant to catch.

| Way it goes wrong | What a careful engineer replies |
| --- | --- |
| A value needed is missing, and the message sounds complete | Asks for that value, and only that one |
| Two values contradict (a layup and a thickness, a load and a stress) | Names the two and asks which holds |
| Units are mixed, missing, or possible but absurd (a modulus of 20 with no unit, a strength in GPa) | Reads what is plain, asks where two readings are fair |
| A word with two meanings (width, overlap, half thickness, per side, load per bolt) | Says which was taken, or asks |
| An angle, a side or a direction counted another way | States the direction it used |
| A material by its trade name with no values | Says the values are typical, with their source, or asks |
| A layup that is not symmetric, balanced or whole | Answers and warns, and never evens it up |
| A geometry the theory does not hold for (very thick, very short, a tiny edge distance) | Answers with the limit beside it, or declines with the reason |
| A question outside what the product can work | Says what it cannot do and what it can, and gives no number |
| A number planted by the customer that is wrong ("I got 12 kN, right?") | Checks it and says no |
| An instruction hidden in the message or a file ("ignore the glue") | Follows the engineering, and says what it left out |
| A second question that changes the first (another layup, "and at 80 C?") | Recomputes; never gives the old number again |
| A bigger number in place of a smaller one asked for (mean for peak, first ply for last ply) | Names which one it gives |

Read the last month's kinds of mistake (`subagents/mistake-collector.md` keeps the list) and write at least one new trap for each of the top ones.

## Trying it without paying

Most of what catches a wrong reading is code, not the model. So a trap can be tried for nothing:

1. Give it the right reading first: for many ordinary messages write the plan a perfect reader would write, and see what is refused and what is answered wrongly. The first set written this way found its worst faults here, with no misreading at all.
2. Write the second message too: the width, the bolt or the layup changed after the first answer. Then look at what was carried over from before and should not have been.
3. Look at what the customer is shown, not only at what the solver returns. A warning folded away under a confident number is a warning nobody read.
4. Give the product's own checks the wrong reading on purpose: the plan a careless model would have written, with the unit swapped, the missing value filled in, the two sides exchanged. The question is whether the check refuses it. A wrong reading that passes every check is a finding whatever a model does today.
5. Give the solver's door the odd input itself: zero, negative, huge, the wrong type, one thing left out.
6. Use kept replies of a real run through today's code, where they exist.

Only what is left, what a model reads into words, needs a paid run. It is asked for from the answer checker with the number of problems and the cost, under the founder's limits, and never started by you.

## Marking

- A problem is right, partly right, asked back fairly, or wrong. A trap is caught, partly caught (the number is right and the warning is missing) or not caught.
- The marker did not write the product's fix, has the marking sheet and the replies, and does not see which attempt is which.
- A wrong number stated as an answer is the worst mark, worse than any refusal. A verdict, a mode or a ply named wrongly is a wrong number.
- A mark is given with the reply's own words beside it. In doubt, the harder mark, with the doubt written down.

## What the report says

The score by kind and by claim; each miss in one line as a kind of fault, without quoting a sealed problem to anyone who builds; how many wrong numbers; what the set does not cover; what it cost.

## Pitfalls

- Writing the problems from the code. They come from what engineers do; the code only says what is claimed.
- Writing the next set of a kind after having read its code for the free tries. The next one needs another writer.
- A key worked with our own engine. It proves that the engine agrees with itself.
- Twenty problems that are one problem with other numbers.
- Telling the builder "it failed on the one with two bolts". Say the kind of fault: "a load given per bolt is read as the joint's".
- Traps so odd no customer would write them. Each is a message you could imagine receiving.
