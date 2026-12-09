# ADR-0209: The Optimization agent searches many designs within set bounds and offers the best three, never applying one

- Status: Accepted
- Date: 2026-12-09
- Decided by: Erik Villa (card "Should the Optimization agent search many designs instead of offering one change?": "Yes, everywhere", 2026-12-09) | Drafted by: Claude (thread "Give Repair, CAD and Optimization agents skills")
- Related: ADR-0152 (one suggestion after a result), ADR-0165 (the wing's and repair's suggestion), ADR-0185, ADR-0186 (the agents' skills), ADR-0208, `engine/src/anisotropy_engine/search.py`, `engine/src/anisotropy_engine/repair/design_search.py`, `engine/src/anisotropy_engine/wing/design_search.py`, `api/specialists/optimization/`, `tests/assistant-questions/optimization-exam.json`
- Area: engine, api, assistant

## Context

The Optimization agent asked the engine for one change after a result: each change a written rule offers is tried once on the design as
it is, and the best is offered (ADR-0152, ADR-0165). A design that needs two changes (plies on the skin and then on the caps; a thicker
bondline and one more step) was out of its reach, and it could not say how much a change costs against another. Asked why the agents are
limited, the founder said to make them as smart as possible, and chose a bounded search everywhere: combinations of the allowed changes,
at most 40 tries in 3 rounds, on coupon, plate, wing and repair; the best 3 shown with mass or size; nothing applied until the engineer
picks.

## Options considered

1. Keep one suggestion and let the client's model chain them: each step costs a model turn and the model chooses what to try. Rejected:
   the engine knows the rules and the order exactly (ADR-0001), and a model's chain has no bound it keeps.
2. An optimizer over continuous variables (gradient or Bayesian): it would propose sizes no written rule offers, which no engineer has
   reviewed. Rejected for now; the written rules stay the only changes offered.
3. A beam search over the written rules' changes, bounded in tries and rounds, ranked by the founder's rules for one suggestion, with
   skills for the situations its answer is in. Chosen.

## Decision

- `anisotropy_engine.search.search(base, kind, tries=40, rounds=3, beam=3, keep=3)`: each round applies the rules to the 3 best designs of
  the round before; a design found twice is worked once; a change that does not better the design it was made on by the kind's least rise
  (1 %) is worked but neither kept nor gone on from; at most 40 designs are worked. The answer: the stated design judged, the best 3 (each
  with its chain of changes), every design tried (refused or worked), the count worked, the rounds run, whether the bound stopped it.
  A design a better-ranked one already offered covers (as good within the least rise and no lighter or smaller) is not offered, so the
  three are three choices. Its situations (`SITUATIONS`): `designs-found`, `nothing-better`, `goal-not-reached`, `search-capped`,
  `hand-ranked`, `at-an-offer-bound`.
- The repair (`repair.design_search.search_repair`): the suggestion's offers (longer steps, one more step, a longer overlap, a thicker
  bondline up to 0.25 mm), each repair worked by hand; ranked with a load: those still elastic at it first, the smallest across first,
  then the highest first limit; with no load, the highest first limit. A repair with no first limit is answered with the reason and no
  search. Repeated changes of one quantity are said once at their last value.
- The wing (`wing.design_search.search_wing`): pairs of plies at the angle the governing check needs, on the part it names, over each
  stretch from the root; each round reads its own governing check. Ranked as the founder's rule for one suggestion ("Pass first, then per
  kg"): a failing wing, passing wings first, the lightest first; a passing wing, the most margin per unit of mass. A wing counts only
  when its lowest strength ratio rises by more than 1 % and it breaks no design rule the stated wing met.
- `POST /v1/repairs/search` and `POST /v1/wings/search` answer `DesignSearch` with the Optimization agent's skills for its situations and
  the rule it ranked by (`ranked_by`); each run is recorded with its state, counts and the best designs' changes and measures, not the
  designs. The tool list holds `materials.search_repair_designs` and `materials.search_wing_designs` (MCP door), and the MCP server's
  `search_repair_designs` and `search_wing_designs` answer the best designs in sentences and numbers, never a design file, with
  `applied: false` and a note only when skills load.
- Six skills in `api/specialists/optimization/skills/` (`offer-the-options`, `nothing-better`, `goal-not-reached`, `search-was-bounded`,
  `check-the-pick`, `at-an-offer-bound`): offer in rank with gain and cost, never pick or apply, never call a design safe; offer a solve
  before one is settled on; never suggest going past an offered bound.
- The Optimization agent's exam, version 1 (`tests/assistant-questions/optimization-exam.json`, 12 questions): the two example repairs,
  two of the Repair exam's cases (300 N/mm, no shear strength), the example wing and two wings made from it
  (`tests/fixtures/optimization/wing-fails.toml`, `wing-far-short.toml`), each with the API's answer
  (`scripts/make-optimization-exam-fixtures.py`). Every situation but `search-capped` is set by a case; the engine's tests set it with a
  smaller bound.

## Why (evidence)

`engine/tests/test_design_search.py`: the bound ends a search and is said; changes combine round after round; a change that does not
better its parent is not gone on from; a refused change is kept with its reason; the repair on top finds the bondline at 0.25 mm; the
flush repair at 300 N/mm finds none that carries it; the wing at a load factor of 6.0 finds passing wings, lightest first.
`api/tests/test_design_search_api.py`: a skill for every situation; the routes carry the skills of their situations; the exam's answers
are the API's. `mcp-server/tests/test_design_search.py` and `test_questions.py`: what the client reads.

On the examples: the flush repair's best is the bondline at 0.15 mm (first limit 237.1 to 290.3 N/mm; a thicker one is refused, the plies
of a step are thinner), and longer steps add nothing past the adhesive's elastic trough; the example wing is searched in 34 tries in about
8 seconds, its best two 0° plies on the skin from the root to 25 % of the half span.

## Consequences

The repair and wing searches answer through the MCP server now. The pages showing the best three, the coupon and plate searches (each try
a finite element preview solve, so minutes, which the founder accepted) and the orchestrator's optimization stage calling a search are
the next slices of this record. The exam's questions are marked as page gaps until the pages search. Retrieved knowledge can later add
rules (new changes) without changing how a search runs.

## How we will know it was wrong

The best design of a search is beaten by a change the rules offer that it did not try within its bounds, often; an engineer picks the
second or third design more often than the first (the order is wrong); or a client presents a hand-ranked design as checked.

## Amendment 1, 2026-12-09 (the wing's and the repair's pages search: the best 3 in the chat, one previewed, Apply applies the one shown)

**Context.** The founder's choice ("Yes, everywhere") showed the best 3 to the engineer, not only to an MCP client. The record above gave the search to the MCP server first.

**Decision.**
- The wing's and the repair's chats read a request for many designs as a search (`lib/design-search.ts`, `asksSearch`). The new routes are `wing-search` and `repair-search`. Matched phrasings: find or search for better, lighter or other designs, options, wings or repairs; optimise; a trade study; the best three; my options. A request for one change stays one suggestion.
- The page asks `POST /v1/wings/search` or `/v1/repairs/search` and shows a card:
  - how many designs do better, and the rule they are ranked by (`ranked_by`);
  - each design in one line, with its changes by their titles ("…, then the same to 50 % span") and what it gains and costs (a wing's lowest margin and the mass added; a repair's first limit and its width across);
  - the first design as the chat's own change preview, and "Preview this one" on each other design;
  - that a hand calculation ranked them, and how many designs were worked.
- Apply applies the design shown, as one suggestion's Apply does. Nothing changes before it.
- For the preview, a wing found carries the design rules of the parts it changes, and a repair search carries the file's units.
- On the repair page, "optimize the repair" was a sweep for the smallest repair, which asked for a load. It is now a search.

**Evidence.**
- `tests/browser/wing.spec.ts` and `tests/browser/repair.spec.ts`: the card, the picked design, another design previewed on a tap, and Apply working the design shown.
- The question banks: the Optimization exam's page questions now take the new routes. Five are still page gaps: a whether-any question (two on the repair page, one on the wing page) is read as a question of the result, and a question about the last search (one on each page) is not answered from it.
