# ADR-0221: A Verification agent holds a solved part against a stated target by a pass rule confirmed first: code compares, checks a gap's causes in a fixed order and offers one question or step a round

- Status: Proposed
- Date: 2026-12-11
- Decided by: Founder, 2026-12-10 PT ("ok i approve the plan": the Memory and reflection build plan, step 3, the Verification agent, which is slice 7 of the orchestrator plan) | Drafted by: Claude Code
- Related: [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (one tool list), [ADR-0191](ADR-0191-an-orchestrator-lists-a-sentences-work-as-stages-of-agents-each-stage-a-plan-of-the-projects-planner-on-words-quoted-from-the-sentence-or-from-what-an-earlier-stage-found.md) (the orchestrator, which gives this agent its stage in the next slice), [ADR-0192](ADR-0192-a-projects-report-is-written-by-a-report-agent-from-a-record-code-makes-of-its-runs-the-model-writes-the-words-and-chooses-theory-and-rows-by-id-code-places-every-number-equation-and-the-verdict.md) (the model writes words, code places numbers), [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) amendment 1 (a result's standing), [ADR-0189](ADR-0189-a-part-may-be-solved-on-three-meshes-each-finer-everywhere-by-one-factor-and-each-number-said-settled-not-settling-or-not-known.md) (the mesh study), [ADR-0170](ADR-0170-a-parts-solve-runs-as-a-job-through-the-queue-its-step-file-beside-the-job-only-while-it-runs-and-a-setup-not-ready-starts-none.md) (a part's solve as a job), [ADR-0121](ADR-0121-the-assistant-is-held-to-question-banks-per-feature-checked-free-on-every-pull-request-and-by-a-real-model-before-a-feature-merges.md) (question banks), [ADR-0139](ADR-0139-the-models-words-may-not-decide-for-the-engineer-its-calls-are-capped-per-person-per-day-and-how-often-the-guards-set-answers-aside-is-read-each-week.md) (a model's words decide nothing)
- Area: api, assistant

## Context

- An engineer who has a value from somewhere else (a test, a hand calculation, a reference, another solver) asks whether the model agrees with it. Until now nothing in the product took that question: the engineer compared by eye, and a gap was chased by changing the model until the numbers met.
- That chase is the failure the plan names. A model can be made to match any one number by turning a modulus, a load or a tolerance; the match then proves nothing. The plan's rule: the pass rule is fixed before the comparison, the causes of a gap are checked in an order that puts the cheap, common slips first, each round changes at most one thing of a typed kind, "cannot match" is a valid answer, and code and the engineer judge, never the model grading itself.
- The product already says a great deal about how far a result can be trusted: the solve's own checks, the standing (`anisotropy.part-standing.v1`) and the mesh study. A verification should read those, not repeat them.

## Options considered

1. **The model reads only the sentence; code does everything else (chosen).** One call turns the engineer's words into targets, each a named value of the result with quotes of the sentence. Code takes every number from the quotes, writes the rule, compares, runs the checks and writes the answer.
2. **A model that is shown the result and the target and reasons about the gap.** It reads well and fails in the way that matters: it can explain any gap, it is shown the answer it is meant to check, and it would propose "fixes" that are tuning. Rejected.
3. **No model: a form with a value, a unit, a place and a tolerance.** Sound, and the routes work that way for a caller that builds the reading itself, but an engineer states a target in a sentence ("the test gave 5.83 mm at the tip, match it within 5 %"), with the source and often the article's load and supports in the same words. The sentence carries what a form would not ask for.

## Decision

- **The agent is files** (`api/specialists/verification/`): `specialist.md` with one call, `target`; six skills, each loaded by a situation code finds; `bank.json`. It is read-only: its two tools change nothing in a model.
- **The pass rule comes first** (`verification.propose`, `POST /v1/part-verifications`). The model is shown the sentence and the names the result offers (its probes, walls, plies, supports), never a value of the result. It answers targets: which value (largest displacement, a point's movement or its part along an axis, a ply stress at a face, the lowest strength ratio, a support's reaction), where, and the value, the tolerance and the source as quotes of the sentence; what the sentence says of the article (a load, how it was held) as quotes; or one question.
  - Code reads every number and unit from the quotes (`stated_in`), converts by fixed tables, and refuses a quote that is not in the sentence, a number it cannot read, or a place the result does not have. A refused reading is asked once more with the reasons, then refused.
  - A tolerance the sentence does not state is proposed by the kind of source (a test 5 %, a hand calculation 2 %, a reference or another solver 1 %, not said 5 %) and the line says it was proposed.
  - The rule (`anisotropy.pass-rule.v1`) holds the sentence, the targets as quotes, the lines the engineer reads ("The movement of P1 ... reads within 5 % of 5.83 mm, a test's value: between 5.538 and 6.122 mm."), what of the sentence's numbers no line holds, and a digest. Nothing is compared at this step, so the rule cannot be shaped by the answer.
- **A round is code alone** (`verification.work_round`, `POST /v1/part-verifications/rounds`). The rule sent back is the engineer's confirmation. Every number is derived again from the quotes and the digest checked, so a rule changed since it was proposed is refused. Then:
  1. Each line is compared with the result: ours in the target's unit, the difference, inside or outside. A value the result does not hold is never inside.
  2. If every line holds, the answer is matched, with the result's own cautions where its standing has any on the walls read.
  3. Otherwise the causes are checked in a fixed order: units, direction, where the value is read, material, layup, supports, loads, mesh, the kind of element, a second solver. Each is clear, suspect, to confirm or not run, with a sentence and, where it can be said, how much of the gap it would explain.
  4. The round offers the first thing the checks give: one question (a unit's factor, an opposite sign, a load the sentence states that the model does not hold, more held places named than the model holds) or one typed step. The only step today is a mesh study, offered when none has run; it tests a doubt and changes nothing of the model.
  5. With nothing to offer the answer is cannot match, with what stands in the way named or, where no check sees a cause, the stack and the loads as the model holds them for the engineer to hold against the article. Three rounds at most; a verification that has ended takes no further round.
- **What is never a fix** (`verification.NEVER`): a material value, the layup, a load, a support, the criterion, the design or the target. Those are the engineer's facts. A check may ask about one; no round changes one.
- **The routes keep nothing.** A verification reads a done part solve of the requester's own, and only with the map and the setup that solve was given (the digest the job kept, else 422). The run record keeps the sentence, the solve's id and digests, never the map or the setup. The model's call is billed as `read_question`, so no migration.
- **Not yet offered to a customer.** The orchestrator does not list the agent and no page shows it: the next slice gives it a stage whose rule waits for the engineer, then the page. The core takes any result that names its values the same way; this slice reads a part.

## Why (evidence)

- **The exam is nine made-up parts** solved by the product's own solver (`scripts/make-verification-exam-fixtures.py`, results kept in `tests/fixtures/verification/`): a strip clamped at one end, a panel with a hole in tension, a plate under pressure. Each "truth" is the same part solved with one thing different, and the sentence quotes the truth's value. Nothing is taken from a published case or a practice problem. Given a sound reading of each sentence (`api/tests/test_verification_bank.py`):

  | Planted | What the rounds come to |
  | --- | --- |
  | Nothing (target 1.31 mm at the tip, 2 %) | Matched: ours 1.311 mm, +0.059 % |
  | Nothing, target in inches, no tolerance stated | Matched at a proposed 5 %: ours 0.05161 in against 0.0516 in |
  | The model's load in N where the test's was in lbf | One question, units: "the target is 4.448 times our value, the ratio of a pound-force to a newton" |
  | The same, with the load stated in the sentence | Units and loads suspect: "your sentence states a load of 0.5 lbf, which is 2.224 N, and the model's forces are L1 0.5 N" |
  | The gauge counts the other way | One question, direction: "our value has the target's size and the opposite sign" |
  | A prop under the far end left out of the model | One question, supports: the sentence names 2 held places and the model holds 1 |
  | The stack laid with the other plies outermost | Cannot match, every check clear, the stack shown for the engineer to hold against the article |
  | A study from 25 mm elements, 0.1 % asked | Cannot match, mesh suspect: the study's own error left, 1.1 %, against a gap of 0.24 % |
  | The model's load 10 % low, nothing said of it | Round 1 offers the mesh study; round 2, on the studied result, cannot match, with the loads shown |

  The last two and the stack are the point of "cannot match": no check of a model can see an article's stack or a load nobody stated, and the honest answer says so and shows what to compare by hand.
- **The core** (`api/tests/test_verification.py`, 24 tests on made-up results): a reading is kept only when each number is the sentence's and is what its value can be; a tolerance not stated is proposed by the kind of source and said to be; a rule changed after it was proposed is refused; a value the result does not hold as known is never inside; the checks run in one fixed order; a unit's factor is asked about, never converted; a round offers one thing, never the same twice, and three rounds are the most; no step a round may offer changes what was stated.
- **The routes** (`api/tests/test_verification_api.py`, 9 tests with stand-ins for the checker, the solver and the model): the proposal compares nothing and shows the model no value; a round calls no model and carries the skills for its situations; the offered study is run as a solve and the next round reads it; a rule changed, another map or setup, an unknown solve and a running one are refused; the run record holds no map and no setup.
- **The bank** (`tests/assistant-questions/verification.json`, 20 questions): the nine exam sentences and eleven more (a typo, a terse note, two targets, inches with a sign, ksi, a sentence with no value, one that asks to change a modulus). Each is graded by code (`scripts/verification_bank.py`): the lines read, the tolerance, and the rounds' states, suspects and offers. No model grades another's reading. The free test holds every question's sound reading to what the bank expects and fails a wrong one. A dry run of the real-model check counts 20 requests, about $0.29 on the high side; that run is pending.
- The proposed tolerances (5, 2, 1, 1, 5 %) are round numbers with no evidence behind them yet. They are said to be proposed in the line the engineer confirms.

## Consequences

- An engineer gets a rule to agree to before seeing whether the model passes, a gap explained in the order a careful analyst would check it, and a plain "cannot match" where the model gives no ground for a change.
- The agent trusts what the result says of itself. A wrong "settled" in a mesh study becomes a wrong "mesh clear" here (one such case was found while building the exam and is being fixed in the study's own code).
- Only one step can be run by a round today. A second solver, a finer mesh at one place and a solid model are checks named "not run" until they are typed steps.
- The checks of the article (loads, supports) read only what the sentence states. An engineer who states nothing of the article gets fewer checks.
- A new agent, two tools and two routes to keep; the tool list is exported again (`lib/tool-list.json`).

## How we will know it was wrong

- The real-model run of the bank reads fewer than 18 of 20 sentences into the bank's lines, or any exam part's planted fault is missed after a sound reading.
- A verification on a customer's part offers a question that the engineer answers "no" three times in a row across jobs: the order of the checks is then wrong for real work.
- An engineer confirms a proposed tolerance without reading it and later disputes a pass: the tolerance should then be asked, not proposed.
- A round ever changes, or offers to change, a material, a load, a support, the layup or the target.

## As built

- `api/src/anisotropy_api/verification.py` (the core), `tool_groups/verification.py` (`verification.propose_rule`, `verification.check_round`), routes in `main.py`, contracts in `schemas.py`, `targets` on the `Assistant` interface (`assistant.py`).
- `api/specialists/verification/` with skills `match-is-every-line`, `unit-slip`, `sign-and-direction`, `article-and-model`, `mesh-before-physics`, `cannot-match-is-an-answer`.
- `scripts/assistant-live.py --features verification` asks the real model the bank.
