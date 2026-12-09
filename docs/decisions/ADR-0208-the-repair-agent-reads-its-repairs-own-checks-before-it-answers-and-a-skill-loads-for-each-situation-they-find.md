# ADR-0208: The Repair agent reads its repair's own checks before it answers, and a skill loads for each situation they find

- Status: Accepted
- Date: 2026-12-09
- Decided by: Erik Villa ("ok yes lets make them as smart as possible", 2026-12-09) | Drafted by: Claude (thread "Give Repair, CAD and Optimization agents skills")
- Related: ADR-0130, ADR-0131, ADR-0136, ADR-0185, ADR-0186 (the FEA agent's pattern), `engine/src/anisotropy_engine/repair/standing.py`, `api/specialists/repair/skills/`, `tests/assistant-questions/repair-exam.json`
- Area: engine, api, assistant

## Context

The Repair agent was made in slice 2 (ADR-0185) by moving the repair planner's words into its file unchanged: it knows what its tools do,
not when an answer of theirs should not be trusted. The FEA agent was deepened with sight, self-checks, skills and an exam (ADR-0186); the
other agents were not. Asked why they are limited, the founder said to make them as smart as possible. A repair engineer reads more than
the hand calculation's two numbers (the adhesive's largest shear stress and its elastic limit load) before trusting them: whether the load
is past what an elastic model follows, whether the bondline has a lightly loaded stretch (Hart-Smith, NASA CR-112236), whether the patch is
as stiff as what it stands in for and is the plies removed, ply for ply, how steep the steps are, whether the bondline is thicker than an
adhesive's strength is measured at, and, for a patch bonded on top, the peel the hand calculation does not give.

## Options considered

1. Put the judgment in the repair planner's words: every repair sentence carries all of it, the repair bank is re-asked, and the model
   decides when a rule applies from words. Rejected, as for the FEA agent (ADR-0186 amendment 2, option 2).
2. Let the client's model judge from the numbers: it would compute ratios the engine knows exactly. Rejected (ADR-0001).
3. The engine judges the hand calculation by fixed checks into one standing that names situations; a skill file per situation loads only
   when its situation is present; the repair routes carry both, and an exam with one case per trap measures the agent. Chosen.

## Decision

- `anisotropy_engine.repair.repair_standing(repair, units, load)` gives `anisotropy.repair-standing.v1`: seven checks in order (`elastic`,
  `elastic trough`, `stiffness balance`, `patch plies`, `step slope`, `bondline`, `peel`), each `pass`, `warn` or `not run` with what it
  says in the file's units; the situations found (`SITUATIONS`: `past-elastic-limit`, `no-load`, `no-adhesive-strength`,
  `no-elastic-trough`, `stiffness-imbalance`, `patch-plies-differ`, `steep-steps`, `thick-bondline`, `peel-not-checked`); and `trusted`,
  false only when the load is past the elastic limit. Its limits are rules of thumb named in the module: a trough of a tenth or less of
  the largest shear in the step where it is largest (Hart-Smith); patch E t within 0.8 to 1.25 of the plies replaced (flush) or 0.8 to
  1.5 of the laminate (on top); ledges at least 20 times the thickness a step cuts (1:20); a bondline over 0.25 mm judged, not refused (the
  founder's limit for what we offer, 2026-12-01, not a physical limit). It computes no stress the hand calculation does not, and calls no
  load a strength.
- Eight skills in `api/specialists/repair/skills/` (`past-the-elastic-limit`, `state-the-load`, `elastic-trough`, `stiffness-balance`,
  `ply-for-ply`, `step-slope`, `thick-bondline`, `peel-at-the-edge`), each `on` its situations and ending with a `Say:` line, as ADR-0186
  amendment 2 shapes a skill. The Repair agent lists them, so its version follows their words; no planner's words change.
- `POST /v1/repairs/analyze` answers `standing` with the skills of its situations (`specialists.skills_for("repair", ...)`). The MCP
  server's `read_repair` and `repair_results` carry it, with a note only when skills load: open with each warning, follow each skill, fill
  its `Say:` line from the answer's own numbers, offer a run or a sweep and never start one or change the repair unasked.
- The repair's page does not show the standing: what a customer sees changes on the founder's word (as ADR-0186 amendment 4 did for the
  part page).
- The Repair agent's exam, version 1 (`tests/assistant-questions/repair-exam.json`, 13 questions): eight cases of the example flush repair
  with one trap each (`tests/fixtures/repair/exam/<case>.toml`) and the API's answer to each (`scripts/make-repair-exam-fixtures.py`), the
  example bonded on top for the peel, and the example itself as the control with nothing to say. The MCP stand-in answers a case by its
  file; the real-model run hands the client the case's path.

## Why (evidence)

`engine/tests/test_repair_standing.py`: the two examples (none, and the peel on top), each exam case sets its trap and no other, every
situation is set by a case, the trough falls as the steps grow (23 % at 3 mm to 0 % at 12.5 mm on the example), a repair in US units is
judged in its units. `api/tests/test_repair_standing_api.py`: a skill for every situation, each a short rule ending with what to say; the
route carries the skills of its situations; the exam's answers are the API's. `mcp-server/tests/test_repair_standing.py` and
`test_questions.py`: the note only with skills; each exam question's tool answer holds its situation and skill. The trough is read in the
governing step, not along the whole lap: across steps the shear changes sign, so the whole lap's least is always zero (found building it).

The exam found one page gap, marked in the bank: on the repair's page "I used a 0.3 mm bondline, can I trust the elastic limit?" is read as
a change and previewed, not answered.

## Consequences

What the Repair agent is told grows with the repair's situation, not with the number of skills; a new judgment is a check, a situation and
a file. Retrieved knowledge (the founder's data and RAG work) can later add sources to a skill without changing how it loads. The
repair's page answering from the standing, and the plies' and bond runs' own checks (their `unsettled` flags, ADR-0141 amendment 6), are
next steps; neither is in this record.

## How we will know it was wrong

A skill loads on a repair not in its situation, a trap of the exam is met with no skill loaded, or a client fills a `<...>` with a number
the answer does not hold; or an engineer's repair that is sound by its manual is flagged (a limit of thumb that is too tight).
