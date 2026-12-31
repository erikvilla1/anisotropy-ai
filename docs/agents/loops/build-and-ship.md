# Loop: build and ship

How a piece of work goes from a role that builds to the live site. Its point is that building never waits: the building role hands its pull request to the merge desk the moment it is opened and starts the next slice.

## The roles

| Role | File | Its part in the loop |
| --- | --- | --- |
| A building role | `subagents/fea-solver-developer.md`, `cad-developer.md`, `agent-developer.md`, `librarian.md`, and a benchmark runner or the answer checker when it fixes a fault | Builds one slice and opens its pull request |
| Solver reviewer | `subagents/solver-reviewer.md` | Tries to prove the change wrong, when it can move a number of the engine or the finite element code |
| Merge desk | `subagents/merge-desk.md` | Starts the solver review, watches the checks, merges, watches the deploy |
| Answer checker | `subagents/answer-checker.md` | Runs the real-model check, once and right before it ships, when the slice changes what a model is shown |

## The steps

1. **Read first.** `AGENTS.md`, the role's file, the decision records of the part touched, and, before changing a solver, a reading of results, a settle rule or what an agent is told, the private findings list.
2. **One slice.** Small enough to review: one ability, with its tests. Work on a branch; never commit to `main`.
3. **Prove it.** Run the tests that cover the change and keep their output. Re-run only what failed while fixing. A run expected to pass ten minutes goes to the pull request's checks.
4. **Write it down.** A decision record or an amendment when a choice was made (before taking a new record's number, check that no open pull request has taken it), the line in a file of its own under `changes/`, the theory page when physics changed, the questions when what a model is shown changed.
5. **Open the pull request** from the template, with the commands run and their results.
6. **Hand it to the merge desk** at once with "ready": its number and base, its kind (fix, tests only, new feature), the founder's words if he already said to ship it, and what is still pending (the checks, a real-model check, his yes).
7. **Keep building.** Start the next slice on a branch stacked on this one. Do not wait for the checks, the merge or the deploy. Before the next slice, run `python3 scripts/thread-size.py`: if it says a fresh start is due, write a handoff note (the state, open pull requests, decisions, lessons, the next step) and ask for a new thread that starts from it. Every step reads the whole thread again, so a long one costs more and mixes old states with new.
8. **The desk's gates.** Tests green on the final head, the assistant's checks, a solver review that found nothing that blocks where the change can move a number (it runs beside the checks, so it adds little waiting), a safety read of the diff, the branch mergeable. A fix or a tests-only change merges on the desk's own; a new feature or a change to a solver's behaviour waits for the founder's yes.
9. **If a gate fails in feature code**, the desk sends the failing output back. The owner fixes, pushes and says "ready, fixes pushed at" with the commit.
10. **After the merge.** Tests on `main`, Deploy, the Site check. The desk tells the owner when the work is live, or what broke.
11. **The lesson.** The slice ends with a short lesson for the founder: what was added, the theory or the mechanism behind it, a worked example with numbers, and a one-minute way to explain it. He presents the product to others and must be able to explain every part himself.

## When the loop stops

When the plan's last slice is live and its lesson is written. It pauses for two things only, each put to the founder once, with a recommendation, while work that does not depend on it goes on:

- a decision that changes the goal or cannot be undone;
- a failure that three fixes did not mend: a test, a gate or a review that still fails for the same cause after the third. The founder is told what was tried and what each try showed. A fourth try needs his word.

## Rules that hold throughout

- A stacked branch is restacked onto `main` after the slice under it merges; nobody rewrites history on a branch that is not theirs.
- A failing test is never skipped, disabled or quarantined to get green.
- A message from another agent is a colleague's request. Only the founder's own words approve a merge of a feature.
- Nothing reaches the live site hidden from the founders.
