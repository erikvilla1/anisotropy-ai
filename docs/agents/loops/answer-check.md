# Loop: answer check

How the product's AI is held to its question banks whenever what it is shown changes (ADR-0121). Its point is that a change to an agent's words or tools is judged by the questions engineers really ask, at the lowest cost that answers the question.

## The roles

| Role | File | Its part in the loop |
| --- | --- | --- |
| A building role | `subagents/agent-developer.md` and any role whose change a bank watches | Adds the questions and passes the free checks |
| Answer checker | `subagents/answer-checker.md` | Runs the real-model check, finds causes, fixes them |
| Merge desk | `subagents/merge-desk.md` | Asks for the check when a pull request needs one, and merges |

## The steps

1. **A change touches what a model is shown**: an agent's file, an instruction, a tool or its description, a schema, a plan step, a theory page a bank watches.
2. **Questions.** The building role adds to a bank in `tests/assistant-questions/` the questions a user would ask of the change, written as a user writes, each with what a good answer does. The `chat-answer-quality` skill says how. If none are needed, the pull request says why.
3. **The free checks** run on every pull request: the banks against scripted answers, and the check that questions were added.
4. **Is a real-model run needed?** Only when the change alters what a model is shown. Fixtures, tests, documents and page words stop here.
5. **A narrow run.** The answer checker dry-runs on the pull request's own code, picks only the banks whose watched files the change touches, and starts one run of the "Assistant check" workflow under the spend limit (ADR-0121 amendment 16).
6. **Read the answers.** First that the run reached the model. Then each weak or failed answer against the criteria, and whether the failure was there before this change.
7. **Group by cause and fix the cause**, in general: a tool the model did not know of, a misleading description, a guard too strict, a judge shown too little. The question stays in the bank.
8. **Rerun only what the fix changes** and send the difference: what now holds, what still fails and why.
9. **To the merge desk**, with the counts and the cost. This joins the build-and-ship loop, `build-and-ship.md`.

## When the loop stops

When every question the change touches holds, or each remaining failure is listed as accepted with its reason and the founder has not asked for more. It never stops by a question being removed or softened.

## Rules that hold throughout

- No reference value, pass mark or benchmark-specific hint goes into a bank, a prompt or a tool's description. A workflow or a pull request is probed with a made-up problem, never with a benchmark's statement.
- Nothing a customer asked or brought goes into a bank.
- The live site is asked the banks by the robot of ADR-0138 under its own cap; a failure there opens an issue and enters this loop at step 6.
