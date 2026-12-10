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

## Amendment 2, 2026-12-09 (the coupon's and the plate's search: each try a preview solve, run as a job)

**Context.** The founder's choice ("Yes, everywhere") named the coupon and the plate. Their one suggestion (ADR-0152) judges each change by a preview solve of our kernel, about a second on the example coupon and up to half a minute on a fine mesh (ADR-0086 amendment 3), so a search of 40 tries can take from seconds to minutes. The card said so.

**Decision.**
- `api/src/anisotropy_api/setup_search.py`, `search_setup`: the suggestion's rules (`suggestions.candidates`: plies at the angle that carries the load, a weak 0° or 90° ply turned, the part 25 % wider; the 10 % rule, symmetry, balance and the form's 20 ply rows kept) applied round after round with `anisotropy_engine.search`. Each round reads the lowest margin of the setup it goes on from. Each setup is judged by a preview solve.
- Ranked by the wing's rule ("Pass first, then per kg"):
  - a setup that fails at its load: those that hold first, the lightest first, then the highest R;
  - one that holds: the most R added for each unit of mass added, a change that adds none first.
- A setup counts only when R rises by more than 1 % (the failure index falls, with nonlinear geometry), as one suggestion's change does.
- The mass is compared, not weighed: the length and the ply thickness are kept, so the mass goes with the plies times the width. `mass_added` is the share it adds (0.25 is 25 %).
- Each step of a found setup carries its typed changes, the row changes they compile into and their lines, so a page can apply the chain. Each step is said in one line ("Add two 0° plies: [45/0/−45/90]s → [45/0/−45/90/0]s").
- A set travel searches nothing, with the suggestion's reason.
- `anisotropy_engine.search.search` gains:
  - `parallel`: a round's designs are judged at once on the solver's warm workers, in the order offered, so the answer is the same at any `parallel`;
  - `seconds`: no round begins after it, set to 10 minutes for a coupon or a plate, and said as `stopped: "time"`;
  - `progress`: called after each round;
  - `judged`: the stated design's judgement when the caller has it, so it is not previewed twice.
- The situations gain `preview-ranked`, and the skill `run-the-pick` follows it: the R values are previews' (no mesh study, no second solver), so the full run of the pick is offered before it is settled on. `nothing-better`, `goal-not-reached` and `search-was-bounded` name the coupon's and the plate's rules and the time bound.
- The search runs as a job held by the process (`SearchJobs`). Each person may have one running, and each finished job is kept an hour.
  - `POST /v1/workspace/searches` starts one (202 with its id; 429 while the person's last one runs).
  - `GET /v1/workspace/searches/{id}` answers it running, with the setups worked so far, or done with `DesignSearch` (kind `coupon` or `plate`), or unsolved with the reason.
  - Another person's search, or one no longer held, is 404 in the same words.
  - A preview that finds every worker busy is asked again twice. A setup whose preview cannot be sent or times out is that setup's reason, and a solver that cannot run ends the search.
  - Recorded as it starts, and with its answer the first time it is read done.
- The tool list holds `materials.search_setup_designs` (MCP door). The MCP server's `search_setup_designs` starts a search or asks for one by id, waits up to 50 s, and answers the best setups in lines and numbers, or the id to ask again with.
- The Optimization agent's exam, version 2: six coupon and plate questions on four cases (`tests/fixtures/optimization/<case>-setup-search.json`, written by `scripts/make-optimization-exam-fixtures.py` with the kernel's own previews):
  - a coupon under 20 kN that fails;
  - the same coupon at 120 kN, which no setup within the bounds holds;
  - a coupon under a set travel;
  - a held plate that holds.
  The page questions are gaps until the coupon's and the plate's pages search.

**Evidence.**
- `api/tests/test_setup_search.py` (stand-in previews, the job and its routes, and the exam's cases held to the kernel's answers where the fea package is installed) and `engine/tests/test_design_search.py` (the same answer at any `parallel`, the time bound).
- `mcp-server/tests/test_design_search.py` and `test_questions.py`.
- On the kernel: the coupon under 20 kN (R 0.8216) is searched in 9 tries in about 7 s on two warm workers. Its best is two 0° plies (R 1.377, 25 % more mass). The turns are refused by the 10 % rule, and the 25 % wider coupon (R 1.027) is covered by the plies. The held plate's search takes 9 tries in about 4 s.

## Amendment 3, 2026-12-09 (the coupon's and the plate's pages search: the best 3 in the chat, Apply sets the rows of the one picked)

**Context.** Amendment 2 gave the coupon and the plate a search the API runs as a job, but their chat still offered one change. The Optimization exam's six coupon and plate questions were page gaps.

**Decision.**
- `lib/chat-route.ts`: a new route `setup-search`, tried before `suggest`. A message that asks for many designs (`asksSearch`, the wing's and the repair's reader, now also naming coupons, plates, setups, layups and laminates) on a setup the page can change, naming no row, starts a search. "find me a lighter coupon that holds" searches; "what should I change" is still one suggestion.
- `components/studio/coupon-chat.tsx`: the chat says it is searching ("Each setup tried is solved as a quick preview, so this takes from half a minute to a few minutes. Nothing changes until you apply one."), starts the job (`POST /v1/workspace/searches`) and reads it every 1.5 s while it runs, saying how many setups it has solved and in which round.
- `components/studio/proposal-card.tsx`, `SetupSearchCard`: the best 3 in rank, each with its changes in one title ("Add two 0° plies, three times"), R (or the failure index) before and after, and the mass it adds; a setup that still fails at its load says so. The basis it was ranked by is said, and the note says the values are quick previews at the setup's own mesh, to be confirmed by a run, with how many setups were solved and whether a bound or the ten minutes stopped it.
- Apply on one of them sets the rows its changes set (`setupRows`: the rows each step compiles into, in order; the found setup's stated rows only for a change not written as rows, and never a blank the search was not sent). The rows are kept as a version by the assistant with the changes as why, the last results are cleared and the setup is checked again, as one suggestion's Apply does (ADR-0152). A setup changed since the search was asked is left as it is and the card says so.
- The exam's four questions that ask for a search now take the route and are answered on the page. The two that ask about the last search ("can any of the changes make it hold at 120 kN?", "Is the first one strong enough?") stay gaps: a question about the last search is not answered from it yet.

**Evidence.**
- `tests/setup-search.test.ts`: the job read running and done, the lines on the exam's own answers (the 20 kN coupon, the 120 kN coupon that no setup holds), the rows of a found setup and the chain's title.
- `tests/browser/studio.spec.ts`, "a search for better setups runs as a job…": the progress, the card in rank on the API's own answer, the search sent the page's setup, Apply sets plies 5 and 6 to 0° and the setup is checked again.
- `tests/assistant-questions.test.ts`: every route is taken by a question.

## Amendment 4, 2026-12-10 (a request's wing optimization stage searches, and waits for the engineer's pick)

**Context.** A sentence worked as stages (ADR-0191) on a wing gave the Optimization agent's stage one suggested change (`materials.suggest_wing_change`), and the next working stage carried it. With the search built, that stage could offer the best 3. The founder's rule for the search is that nothing is applied until the engineer picks, and one approval of a request (ADR-0191 amendment 8) would otherwise carry on with a design nobody picked.

**Decision.**
- `orchestrator.READS`: the wing's Optimization agent reads with `materials.search_wing_designs`. `main._wing_search_facts` runs the search's own route and keeps, as the stage's facts, the best designs' changes (titles and the engine's sentences), their governing check and lowest margin, whether they pass and the mass they add, with the basis they were ranked by. Nothing of the wing is kept.
- `orchestrator.PICKS`: a stage whose read is a search and found designs waits, with no plan, for the engineer's pick. The request is `waiting`, and asking for its next step changes nothing.
- `POST /v1/projects/{id}/requests/{rid}/stages/{n}/pick {rank}`: the stage ends with that design only among its facts (`picked`, `offered`), so the stages after it are shown that one and can quote nothing of the others. The pick applies nothing: a later stage that changes the wing is planned and approved like any other. 409 when the stage does not wait for a pick, or already has one; 422 for a rank the search did not offer. No call to the model.
- A search that found nothing ends the stage with its reason, as the suggestion's `none` did, and the next stage may stop on it.
- The stage card shows the designs in rank, each with its changes, the lowest margin before and after and the mass added, and "Pick this one". The aside says "Nothing changes until you pick". After the pick the card shows the one picked.
- The orchestrator's instructions name the picked design as a result a later stage waits on. The orchestrator bank's two "next" questions now give the search's facts.

**Evidence.**
- `api/tests/test_orchestrator.py`: the founder's wing request end to end now searches (the example wing with caps: three designs, the first the caps' two 0° plies), waits, refuses a change, a wrong rank and a second pick, applies nothing on the pick, and goes on as before. The contract fixtures `tests/fixtures/orchestrator/wing-request.json` (now with `picked`) and `wing-change.json` were rewritten.
- `tests/agent-requests.test.ts` and `tests/browser/stage-card.spec.ts`: the designs offered, the pick sent, and the stage after it planned on the one picked.
