# ADR-0153: A wing's ply check keeps the governing ply's stresses at limit load, and the page gets each wall's lowest ply margin along the span with its case

- Status: Proposed
- Date: 2026-12-02
- Decided by: Founder, 2026-12-01 ("keep the math out of the workspace", the numbers on the bottom project card and the AI answering "highest stress in the spar"; on the mockup, "the math should be right"; on the build plan, "ok sounds good, continue"). The plan is the Claude Doc "Results through the assistant: build plan for the wing and the patch repair"; this record is its slice 1. The field names, the units and the choice of walls are the drafter's | Drafted by: Claude Code
- Related: [ADR-0115](ADR-0115-a-wing-is-one-description-worked-first-as-a-beam-by-the-engine-over-every-flight-case-at-once-and-the-finite-element-model-of-the-same-description-is-its-check.md) (the hand calculation), [ADR-0118](ADR-0118-the-wing-workspace-works-the-engines-hand-calculation-through-the-api-on-every-settled-change-draws-what-the-engine-returns-and-keeps-the-wing-as-its-wing-file.md) (the page draws what the engine returns), [ADR-0125](ADR-0125-a-spar-cap-is-a-strip-of-each-skin-over-each-web-with-its-own-layup-any-layup-may-change-in-zones-along-the-span-and-the-hand-calculation-works-a-section-per-stretch.md) (caps and stretches), [ADR-0126](ADR-0126-a-wings-margins-use-the-b-basis-strengths-of-the-materials-public-qualification-report-kept-as-a-dataset-of-their-own-beside-its-means.md) (the strengths), [ADR-0001](ADR-0001-deterministic-engine.md), `engine/src/anisotropy_engine/wing/analysis.py`, `engine/src/anisotropy_engine/wing/wing_file.py`, `lib/wing.ts`
- Area: engine

## Context

- The wing's hand calculation finds, for every case and station, the weakest ply of each wall: it works [σ1, σ2, τ12] of each ply angle's outermost ply on both sides at every point, judges them by the envelope's criterion and keeps the lowest ratio (`_set_weakest` in `wing/analysis.py`). The stresses themselves were dropped. A `Check` kept the ratio, the margins, the station, the wall, the ply angle, the mode and the point, so the report could say "margin +0.26, in-plane shear, 45° ply of the front spar" but not "41.8 MPa".
- The plan's assistant answers "what is the highest stress in the spar?" from the solved numbers and never computes (ADR-0001). It needs the stress from the engine.
- `wing_views` sent each check's margin along the span per case, lowest of the two skins and of the two webs. A 3D model coloured part by part (plan slice 3) needs each wall on its own: the upper skin is not the lower skin. The worst over the cases, worked by the page, would be a number the engine never stated.

## Options considered

1. **Keep the governing ply's stresses in `Check` and report them; send each wall's lowest ply margin along the span over every case, with its case (chosen).** Small: the stresses are already worked; the walls' ratios are already in `SpanStations`.
2. Keep the stress of every ply at every point and station. Rejected: about 34 cases × 51 stations × 9 points × 6 states per wall, for answers that need one state.
3. Let the page or the assistant work τ12 back from the margin and the strength (|τ12| = F6 / R). Rejected: it holds only for maximum stress with one mode, it gives no σ1 or σ2, and it is arithmetic outside the engine (ADR-0001).
4. Send each wall's margins per case and let the page take the lowest. Rejected: the page would state a value the engine did not, and the plan's rule is that every number comes from the engine.

## Decision

- `Check` gains `ply_stress_Pa`: [σ1, σ2, τ12] of the governing ply at limit load, in Pa, None for the buckling checks. The strength ratio is that state judged by the envelope's criterion. Where two plies tie (the ±45° plies of a web in shear carry the same |τ12|), the ply named, its angle and its stresses are one and the same ply's.
- `wing_report` puts it in each check as `ply_stress`, in the file's stress unit (MPa or ksi). The strengths it is judged against are the report's `material` block (one ply material per wing file).
- `wing_views` gains `members`: for the upper skin, the lower skin, the front web and the rear web, at every station, the lowest margin at ultimate load of the wall's weakest ply over every case (a skin's caps included), and that case's number and altitude (the example flies each number at two altitudes); None where no case loads the wall (the tip). Where cases tie within a relative 1e-9 (cases 6 and 7 of the example bend the wing alike, and a ply that takes nothing from their different torques gives the same ratio), the first in the report's order is named, so another machine's last digits never change the case.
- `lib/wing.ts` types both as optional, so a run saved before reads as it did.

## As built (2026-12-02)

- `wing/analysis.py`: `_Weakest.stress` (cases, stations, 3), carried through `_wall_weakest` and the stretch loop with the other fields (`WEAKEST_FIELDS`); `_ply_check` fills `Check.ply_stress_Pa`.
- `wing/wing_file.py`: `ply_stress` in each check of `wing_report`; `_members` and `members` in `wing_views`.
- `lib/wing.ts`: `WingCheck.ply_stress`, `WingViews.members`, `WingMember` (`name`, `margin`, `case`, `altitude`).
- The browser tests' answers are written again by `scripts/wing-choices.py` (`tests/fixtures/wing/example-answer.json`, `caps-answer.json`), and the planner's wing contract by `ANISOTROPY_WRITE_PLANNER_FIXTURES=1` (`tests/fixtures/planner/wing-approve-answered.json`).
- Not in the plan: the case's altitude beside its number, added when the 3D wing (ADR-0157) came to name the case, since a number alone names two cases. And the tie rule above (`TIE` in `wing_file.py`). The first CI run named the cases by `argmin` and failed `api/tests/test_wings_api.py` on GitHub's runner while it passed here, since exact ties between the two cases broke differently there.

## Why (evidence)

- `engine/tests/test_wing.py`:
  - `test_each_ply_check_keeps_the_stresses_that_give_its_strength_ratio`: in every case, for maximum stress and for Tsai-Wu, the kept state judged again gives the check's ratio and mode to 1e-12.
  - `test_the_spars_kept_stresses_are_the_laminates_own_at_the_governing_point`: the pull-up case's spar check, worked again by `first_ply_failure` on the web's loads at the governing point. A face of a 45° ply has the kept stresses and the check's ratio.
  - `test_the_example_wings_spar_answer_is_its_shear_over_the_shear_strength`: the example wing's answer.
  - `test_the_page_gets_each_walls_lowest_ply_margin_along_the_span_and_its_case`: the members against the per-case ratios, each with its case's number and altitude, and the lowest of the walls against the lowest ply check over the cases. Case 7 nudged lower in its last digits still names case 6.
- The example wing (`engine/examples/example-wing.toml`), case 6 (3.8 g at 44.8 m/s), front spar web at the root, 45° ply:
  - [σ1, σ2, τ12] = [−78.43, 15.58, −41.82] MPa at limit load;
  - F6 = 79.08 MPa (B-estimate);
  - R = 79.08 / 41.82 = 1.891, margin +0.261 at ultimate.
- The upper skin's 0° ply: σ1 = −947.11 MPa against F1c 1504.4 MPa, R 1.588, margin +0.059. That is the wing's lowest.

## Consequences

- The assistant and "the working" (plan slices 5 and 6) can state the spar's stress and show R = F6 / |τ12| with the engine's values.
- The 3D wing (plan slice 3) can colour each skin and web by its own lowest margin and say which case it comes from.
- The report grows by three numbers per ply check (34 cases × 2). The views grow by four arrays of margins and four of cases.
- A run saved before this change has no `ply_stress` or `members`. The page must treat them as absent.

## How we will know it was wrong

- An answer or a page states a wing stress that `wing_report` does not hold. Or the test that works the spar's stresses again by the laminate functions fails.
- A coloured wall disagrees with the margin the report gives for that wall and case.
