# ADR-0210: The Composite agent judges a laminate's answer by its own checks, and reads it by skills that load on the situations they find

- Status: Proposed; slice C1 of the Composite and Layup agents' skills
- Date: 2026-12-09
- Decided by: Founder, 2026-12-09 ("ok yes lets make them as smart as possible", his go to give the agents other than FEA skills, self-checks and an exam the way the FEA agent has them) | Drafted by: Claude Code
- Related: [ADR-0186](ADR-0186-the-fea-agent-reads-a-parts-whole-model-before-it-acts-its-shape-layups-supports-and-loads-with-a-rigid-body-check-the-mesh-a-solve-will-make-and-what-is-missing.md) amendments 1 to 3 (the FEA agent's self-checks, skills and exam: the pattern), [ADR-0185](ADR-0185-each-agent-the-api-asks-a-model-through-is-a-folder-of-files-its-instructions-and-tools-in-a-specialist-md-read-by-one-harness-narrowing-the-one-tool-list-never-adding-to-it.md) (agents as files), [ADR-0183](ADR-0183-every-tool-a-model-may-be-offered-is-defined-once-in-one-list-in-the-api-with-the-words-each-door-shows-the-kinds-of-project-it-fits-and-the-route-or-typed-change-that-carries-it.md) (the one tool list), ADR-0060 (a laminate problem as the chat states it), ADR-0123 (the stack's design rules), `api/src/anisotropy_api/laminate_checks.py`, `api/tests/test_laminate_checks.py`, `tests/assistant-questions/composite-exam.json`
- Area: api, assistant

## Context

- Of the agents on main only the FEA agent has skills; the Composite agent is its five read-only tools and no words (slice 2 moved the planners' words into files unchanged, and Composite had none). On 2026-12-09 the founder asked why the other agents are limited and, told it was build order, said to make them "as smart as possible".
- `/v1/laminates/solve` answers a laminate with the engine's numbers and a fact sheet (`laminate_problems.facts_of`): the stack's kind, symmetry and balance, the strains, and each criterion's lowest strength ratio with its ply, angle and mode. Nothing says whether those numbers should be trusted or how to read them: a typed modulus a unit slipped on, E1 and E2 the wrong way round, a first ply that is a matrix crack the laminate carries on past, criteria that disagree, or a load no fibre runs along.
- No door offered `solve_laminate` to a model: the chat's laminate mode calls it from the page, and the MCP server had no laminate tool.
- The benchmark findings ask that axes, signs and units in what an agent reads get a bank question on a made-up case (lesson 8), and the founder will add retrieved knowledge to the agents later (his data and RAG thread).

## Options considered

1. Words in `composite/specialist.md` alone: a model is told the rules for every answer, whether they apply or not, and nothing checks the answer; rejected.
2. Checks of the answer in code, and skills (short rules in the agent's folder) that load only on the situations the checks find, carried in the tool's answer: the FEA agent's pattern, so every agent's judgment is read the same way; chosen.
3. Add the checks to the chat's laminate prose (the template and the model's rewording): changes what customers read on the page; left for a later, asked change.

## Decision

- `laminate_checks.laminate_checks(facts, plies, material, typed)` answers `checks` (each `{name, verdict: pass|warn|fail|not run, says}`) and `situations`, in this order: `values` (a typed constant or a ply thickness outside the span a ply's values have, with the factor that would bring it in: `values-unlikely`), `fibre axes` (a typed E2 above E1 or F2t above F1t: `fibre-axes-swapped`), `strengths` (`no-strengths`), `first ply` (below 1: `fails-at-load`), `failure mode` (a matrix mode first: `matrix-first`), `criteria agree` (lowest ratios more than 10 % apart, or on plies of different angles: `criteria-differ`), `load along fibres` (no ply's fibres within 15 degrees of the in-plane load's largest principal resultant: `load-across-fibres`). A library material is cited, not judged. Nothing computes a laminate quantity: every number is the fact sheet's or the engine's.
- Five skills in `api/specialists/composite/skills/`, each loading on its situations: `criterion-choice`, `reading-a-ply-result`, `fibre-direction`, `units-and-values`, `strengths-missing`. Each ends with what to say.
- `/v1/laminates/solve` adds `checks`, `situations` and `skills` (the Composite agent's that load) to its answer; the template, the model's rewording and the page are unchanged.
- `solve_laminate` takes the MCP door: a hand-written tool whose words and arguments come from the one list; it answers the prose, the facts, the checks, the situations and the skills, with a note to open with any check that warns or fails and to say each skill's line.
- The Composite agent's exam v1, `tests/assistant-questions/composite-exam.json`: eleven made-up laminates, each a trap the checks must find and the skill that must load (one sound laminate that must find none). The free check plays them through the MCP server against the API's own answers (`tests/fixtures/laminate-exam/answers.json`, written by `scripts/make-laminate-exam-fixtures.py`). On the start page the questions go to the general answers, as they do today.

## Why (evidence)

- `api/tests/test_laminate_checks.py`: each situation found on a made-up laminate and none on a sound one; the principal direction of six load cases; every situation loads a skill.
- The exam's eleven questions pass the MCP free check on the API's own answers.
- No other answer changes: the laminate problem's tests, the tool list's tests and the TypeScript banks pass unchanged.

## Consequences

- An MCP client's model meets a laminate's traps in the tool's answer, with the rule to read them by; the workspace's models do not yet (the orchestrator gives Composite no read stage on a page yet).
- A skill is a file a person reads and changes in a pull request; retrieved knowledge can later be added beside a skill without changing how it loads.
- Thresholds (the spans, 10 %, 15 degrees) are stated as rules of thumb in the module and the skills; a change is a pull request with a test.

## How we will know it was wrong

- A real ply's values warned as unlikely, or a laminate an engineer calls sound warned: widen the span or the rule, with the case as a test.
- The real-model check of the exam shows the model ignoring the checks or the skills' lines: move the rule into the agent's words or the tool's note.
