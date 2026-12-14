# ADR-0210: The Composite agent judges a laminate's answer by its own checks, and reads it by skills that load on the situations they find

- Status: Proposed; slice C1 of the Composite and Layup agents' skills; amendment 1 (slice C2, the Layup agent's checks and skills); amendment 2 (slice C1b, the Composite agent's steps on a part); amendment 3 (every coupon and plate row has one owner)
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

## Amendment 1 (2026-12-09): the Layup agent's checks and seven skills

- Status: Proposed
- Decided by: Founder, 2026-12-09 (the same go) | Drafted by: Claude Code

### Context

The Layup agent sets and changes stacks but had no judgment of its own either. The engine already judges a stack's design rules
(ADR-0123: the 10 % rule, plies of one angle in a row, balance, symmetry) and a wing's ply drops (ADR-0125), in its own words, and the
summary knows when bending twists a stack (D16, D26). Nothing turned a rule not met into a rule to read it by, and the FEA reading's
thick wall (`thick-wall`) loaded only the FEA agent's view of it, not what the thickness means for the laminate.

### Decision

- `laminate_checks.layup_checks(facts, plies, summary)` adds five checks after the Composite agent's: `10 % rule`, `plies in a row`,
  `balance`, `symmetry` (each the engine's rule and its words; a rule not met warns) and `bending twist` (warns where a moment is stated
  and D16, D26 are not zero; not run with no moment). The situations: `unbalanced`, `unsymmetric`, `few-directions`, `plies-in-a-row`,
  `ply-drop` (any of the three drop rules) and `bend-twist`; `RULE_SITUATIONS` names a rule's situation, shared by every answer that
  carries the engine's rules.
- Seven skills in `api/specialists/layup/skills/`: `balance`, `symmetry`, `ten-percent`, `plies-in-a-row`, `ply-drops`,
  `thick-laminate` (on the FEA reading's `thick-wall`) and `bend-twist`. Each says when a stack breaks a rule on purpose (a tailored
  skin, a strap, a doubler) and asks before calling it a fault; none changes a stack.
- `/v1/laminates/solve` carries both agents' checks, situations and skills. `/v1/wings/analyze` adds `situations` and `skills` (each
  with `on`, the situations it loads on) for the rules the wing's layups do not meet; the MCP server's `wing_rules` gives the skills of
  the rules it shows. A part's reading adds `unbalanced` and `unsymmetric` where a region's layup is not, and its skills (`main._skills_on`)
  are the FEA agent's, then the Layup agent's, for a reading and a standing alike.
- The Layup agent's exam v1, `tests/assistant-questions/layup-exam.json`: seven made-up stacks, the example wing's skin and ribs, and the
  FEA exam's thick panel. The Composite exam's sound laminate becomes [0/45/-45/90]s in compression (a [0]4 strip breaks the 10 % rule).

### Evidence

`api/tests/test_laminate_checks.py` (each rule on a made-up stack, the wing's rules, a part's regions, the thick wall's two skills);
the exam's questions pass the MCP free check; the FEA exam's thick panel reading now carries both skills (fixture rewritten by the same
rule the route uses).

### Found on the way

On the wing page, "does the wing's skin layup follow good stacking practice?" is routed to the wing's result and "any layup rule the
ribs break, and why does it matter" to a wing change: only questions naming the design rules reach them. Not fixed here.

## Amendment 2 (2026-12-09): the Composite agent states a part's ply material and chooses its failure criterion

- Decided by: Founder, 2026-12-09, on the card "Should the Composite agent be allowed to change a model?": "Material and criterion
  steps", the Composite agent owns the material steps and the failure criterion step; each change still goes through the plan the
  engineer approves once.

### Context

The Composite agent read only: the material library, a material's values and laminate theory. A part's two steps that are its
work were held elsewhere: `part.material` (a ply material stated by its constants) was the part planner's own, owned by no agent, and
`part.criterion` (maximum stress or Tsai-Hill) was the FEA agent's. So an orchestrator stage could not name the agent whose skills
judge a material's values and the choice of criterion for those steps.

### Decision

- The part planner is made of Composite, FEA, Layup and Repair, Composite first (a material comes before its layup).
- The Composite agent owns `part.material` and `part.criterion`; the FEA agent no longer owns `part.criterion`. The planner's
  sentence on a stated material moves, word for word, to the Composite agent's `## part` section and is placed where it stood
  (`{{composite}}`), so the whole planner's words are unchanged to the byte (`tests/fixtures/specialists/words.json`).
- The orchestrator offers Composite on a part with those two tools. A stage of the part's agents that leaves Composite out is offered
  neither tool and not given the material's words, as with any agent. This supersedes the clause of ADR-0206 amendment 11 (marked there) that kept
  `material` unowned so that any stage planning a layup could state a material before it: with Composite an agent that changes a
  model, the orchestrator names Composite beside Layup when the sentence states a material by its constants, as it names FEA beside
  Layup when the sentence also loads the part. Nothing live changes today: `ANISOTROPY_AGENTS_PLAN` is off on the hosted site, so
  every part stage is planned with the planner whole, whose words and tools are unchanged. Before it is switched on, the stage-by-stage
  run (`scripts/assistant-live.py --agents-plan`) asks the two new questions below with the rest.
- Nothing changes on the coupon or the plate yet: their material is inside the planner's own `row`, which also sets the test and the
  size. Giving Composite the coupon's material means splitting `row`, which changes the coupon planner's words, so it is a step of
  its own with the coupon and plate bank checked by the real model.
- A plan the engineer approves stays the one gate: Composite's steps are shown and approved with the rest of the plan.

### Evidence

- `api/tests/test_specialists.py`: the owners (part: material and criterion are Composite's), the agents' words (Composite on part),
  the whole planner and a stage of every agent in any order are the same object, a stage of Layup and FEA lacks Composite's words and
  tools; the planners' words fixture unchanged.
- `api/tests/test_part_planner.py`, `api/tests/test_orchestrator.py`: a Layup stage is not offered `material`; the orchestrator
  shows the part's agents as Composite, FEA, Layup, Repair; a plan's row records the four agents' versions.
- `tests/assistant-questions/orchestrator.json`: two part questions, a material stated by its constants with a layup, support, load
  and solve (one stage of Composite, Layup and FEA), and a criterion with a solve (one stage of Composite and FEA). The real-model
  check of the orchestrator's part questions runs at the merge desk.

### How we will know it was wrong

The orchestrator names Composite for a sentence that only names a library material in a layup ("IM7/8552 [0/90]2s"), which is the
Layup agent's step, or leaves Composite out of a sentence that states E1, E2, G12 and nu12; either shows in the orchestrator bank's
part questions.

## Amendment 3 (2026-12-14): every row of a coupon or a plate is set by the step of the agent that owns it

- Decided by: Founder, 2026-12-14, on the card "Split the coupon's generic row step so every step has one owner?": "Split it
  fully" (his words before it: "I need the structure to be viable and perfect and scalable").

### Context

On the coupon and plate pages one step, `row`, set any row of the form: the material, the sizes, a ply's angle, the test, the
loading and the element size. No agent owned it, so it was every working stage's tool, and it was the one step in the product with
no owner. The Composite agent owned the material on a part (amendment 2) but not on a coupon or a plate.

### Decision

- `row` becomes four steps, each setting only its owner's rows (`planner.row_tool`):
  - `material`, the Composite agent's: the library material, an own material's constants, G13 and G23, the failure criterion and
    Tsai-Wu's f12* (`planner.MATERIAL_KEYS`);
  - `size`, the CAD agent's: the sizes of the coupon or the plate, the tabs, the spans, the hole, the specimen (`planner.SIZE_KEYS`);
  - `stack`, the Layup agent's: one ply's angle, whether the stack is mirrored, the ply thickness (`planner.STACK_KEYS`, `ply_N`);
  - `setting`, the FEA agent's: every other row, the test and its standard, the loading type and value, the grips, the strain
    measurement and the mesh. A row the form gains later is FEA's until it is given to another owner.
- The ply thickness is the Layup agent's, as it is on a part, where the layup step carries it.
- Each is carried as the row change it was (`{"action": "row", ...}`), so the page, the setup's checks and an old plan's `row` steps
  are unchanged. The model is shown each row with the tool that sets it, and a step that sets another owner's row is refused, naming
  the step that sets it.
- The coupon and plate planner is made of Composite, CAD, FEA and Layup; the orchestrator offers all four on a coupon or a plate, and
  no tool is left as any working stage's.

### Evidence

- `api/tests/test_specialists.py`: every coupon and plate tool has one owner; `api/tests/test_planner*.py`: the plans the tests
  script name the owner's step, and a step of another owner's row is refused; the planner's words fixture shows the one changed
  sentence of the frame.
- The banks' expected steps name the new tools (planner, attacks, coupon-setup); the orchestrator bank's width question is CAD and
  FEA, and a new question puts a library material with Composite and FEA. Real-model checks of the coupon and plate planner's bank
  and the orchestrator's coupon questions run at the merge desk.

### How we will know it was wrong

A real model sets a row with the wrong step often enough that coupon plans are refused where `row` planned them, seen in the coupon
bank's real-model run; or the orchestrator leaves CAD or Composite out of a coupon sentence that sets a size or a material.
