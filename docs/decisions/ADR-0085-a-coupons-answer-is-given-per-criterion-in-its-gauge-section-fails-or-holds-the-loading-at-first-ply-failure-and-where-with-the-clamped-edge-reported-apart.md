# ADR-0085: A coupon's answer is given per criterion in its gauge section: fails or holds, the loading at first-ply failure and where, with the clamped edge reported apart

- Status: Proposed; where the gauge section is read, at least a quarter of the coupon's width from each tab line in place of every element past the row at a grip, is set by [ADR-0108](ADR-0108-the-gauge-section-is-read-at-least-a-quarter-of-the-coupons-width-from-each-tab-line-the-same-distance-on-every-mesh-so-a-finer-mesh-does-not-move-the-answer.md); the chat's results card leads with this answer since amendment 1; the answer is read at a free edge too, from the strain carried there, since amendment 2; the answer table gives each criterion's stress at first-ply failure since amendment 3; a bending coupon's answer is read on its loading nose's line too, from each side, since amendment 4
- Date: 2026-11-10
- Decided by: Founder, 2026-11-10 ("the analysis of the specimen is given everything important such as max stress, where it will fail if it will fail ... if it doesn't fail how what is the load factor that causes the failure and where"; the plan of that day, PR 1, approved) | Drafted by: Claude Code
- Related: `fea/src/anisotropy_fea/fields.py` (`answer_of`, `verdict_of`, `ply_extremes`), `fea/src/anisotropy_fea/explain.py`, `fea/docs/theory.md` (section 7), [ADR-0051](ADR-0051-the-coupon-studio-a-browser-page-through-the-api-with-the-fea-package-computing-every-number.md), [ADR-0052](ADR-0052-the-assistant-explains-from-a-fact-sheet-through-one-provider-interface-with-a-number-guard.md), [ADR-0066](ADR-0066-solver-results-are-compared-as-one-set-of-quantities-in-the-ply-axes-at-stated-places-and-peaks-are-reported-apart.md), [ADR-0068](ADR-0068-every-coupon-result-carries-a-mesh-convergence-study-by-the-kernel-on-two-refinements-of-its-mesh.md)
- Area: fea

## Context

The kernel already computes, per criterion, the strength ratio of every ply of every element, the first-ply-failure factor over the whole model (`summary.fpf`) and over the gauge section (`summary.fpf_gauge`), with the ply, mode, element, place and position. A result did not say plainly what an engineer asks: does a ply fail at the loading I applied, and if not, at what loading and where. The explanation and the viewer read the whole model, whose first failure on a gripped coupon is usually at the clamped edge of a tab, a stress that grows as the mesh is refined (ADR-0066), not the gauge section a test coupon is accepted on. The largest ply stresses were the largest magnitudes over the whole model, tension and compression not apart.

## Options considered

Where the answer is read:

1. **The gauge section when the coupon has one, the whole model otherwise; an earlier failure outside it reported apart** (chosen). The gauge section is what a test coupon breaks in; the clamped edge is a modelling singularity that still deserves a word.
2. The whole model. Rejected: on a gripped coupon it answers with the clamped edge, which moves with the mesh.
3. Both as equals. Rejected: two answers to one question.

When a ply "fails":

1. **At a factor at or below one** (chosen): the failure index 1/R has reached one at the applied loading.
2. Below one only. Rejected: a failure index of exactly one meets the criterion.

The loading at failure:

1. **The factor times the applied value and times the reaction** (chosen): a linear model scales every quantity with the loading, the same reading `recovery.strength_ratios` already gives the factor.
2. A second solve at the failure loading. Rejected: the same numbers at twice the cost.

## Decision

- Every entry of `summary.fpf` and `summary.fpf_gauge` gains `fails` (factor at most one) and `at_failure` = {the factor times the applied value in its unit, the factor times the reaction in the force unit, and whether every load scales together, as on a plate}.
- `summary.verdict` = {basis "gauge" or "whole", the earliest criterion on that basis, its factor, whether it fails, and `outside_earlier`: the whole model's earliest failure when it comes before the gauge section's, with its place and whether it touches a grip}.
- `summary.ply_extremes`: over the same elements, each ply's sigma_1 and sigma_2 at their largest tension and largest compression apart, tau_12 and von Mises at their largest magnitude, each with element, centroid and face; and the same over every ply. A sign never reached is none. `max_ply` and `ply_peaks` stay as they are for the solver comparison (ADR-0066).
- The explanation's facts and sentences read the verdict's basis: by each criterion, the laminate fails or holds at the applied loading in the gauge section (or the whole model), the first ply to fail, its element and position, its place and mode, the factor and the loading at that factor; the earlier failure outside it in a sentence of its own; the largest ply stresses with their sign and position. Every number is a fact (ADR-0052).

## As built (2026-11-10)

- Part 1 (fea): `answer_of`, `verdict_of` and `ply_extremes` in `fields.py`; the explanation in `explain.py`; fea theory section 7. The plan's `grip_earlier` is named `outside_earlier`, since an earlier failure outside the gauge section need not touch a grip; it says whether it does.
- Part 2 (page): the answer card under the viewer (`components/studio/results-view.tsx` `AnswerCard`, picked and labelled by `lib/studio-answer.ts` `answerOf` and `extremeRows`, which compute nothing): fails or holds by each criterion in the gauge section, R, the loading at first-ply failure, the ply and mode in words, the element and position, the clamped edge apart with its own show button, and the largest ply stresses with their sign. The viewer frames the answer's element and colours its criterion; the per-criterion tables of the whole model and the gauge section fold under it. An older job without the package's answer shows the tables as before.

## Why (evidence)

- `fea/tests/test_fields.py`: `test_each_criterion_says_whether_a_ply_fails_and_at_what_loading`, `test_the_answer_reads_the_gauge_section_and_reports_the_grip_edge_apart`, `test_the_largest_ply_stresses_come_with_their_sign_and_place`, `test_a_coupon_without_a_gauge_section_answers_on_the_whole_model`, and the sentences' facts in `test_every_number_in_a_sentence_is_a_fact` (a number inside a place is a fact, as the API's guard already reads it).
- The browser fixtures were written again by `studio_tool.py fixtures`.

## Consequences

- **Easier:** the page and the assistant can answer "does it fail, at what load, where" from one place; the clamped edge stops being read as the answer.
- **Harder:** the explanation's sentences changed wording; a reader of the old wording ("does not exceed") meets "holds".
- **We now depend on** the gauge set and grip detection of `gauge_elements` for the basis.

## How we will know it was wrong

- A test coupon breaks first at the grip while the answer, read in the gauge section, said it holds there at that load: the basis would then need the grip region too.
- An engineer reads `at_failure` as an ultimate strength. It is the onset of damage in one ply of a linear model.

## Amendment 1, 2026-11-17 (the chat's results card leads with this answer too; not yet confirmed by the founder)

**Context.** After a full run on the hosted site on 2026-11-17 the chat's "Results" card said "First-ply failure R = 0.8948" in the colour of a failure, with "The first failure is at a grip edge", while the answer card on the same page, and the list of past analyses (ADR-0109), said "Holds at 1.085 × the applied load" for the gauge section. The chat card was written before this record and still read the whole model's first failure (`summary.fpf[summary.earliest]`), which is the clamped edge this record reports apart.

**Options.** Leave it: one run then has two headline answers, and the first one an engineer reads says the coupon fails. Remove the stat from the chat card: the card then says the reaction and nothing of the answer. Lead with this record's answer and say the earlier failure outside it in one short line: chosen.

**Decision.** The chat's results card shows "Holds" or "Fails" with the factor, the criterion, the ply and the basis of this record's answer (`answerOf`), and one line for an earlier failure outside it ("At a grip edge R = 0.8948, reported apart: stress there grows with a finer mesh."). A result written before the package's answer keeps the whole model's first failure, as before. The page still computes nothing (ADR-0051). Drafted by Claude Code; the founder has not confirmed it.

**Evidence.** `lib/studio-answer.ts` (`answerStat`), `components/studio/coupon-chat.tsx` (`resultMessage`). `npx tsx --test tests/studio-answer.test.ts`: the stat carries the gauge section's factor, not the whole model's lower one, and none for a result without a verdict. The browser scenario that runs a coupon from the chat (`tests/browser/studio.spec.ts`) reads "Holds" and "R = 1.032, Tsai-Hill, ply 4 · 90°, the gauge section" on the chat card beside "Holds at the applied loading" on the answer card. Not yet seen on the hosted site (UNVERIFIED).

## Amendment 2, 2026-12-02 (the answer is read at a free edge too, from the strain carried there; not yet confirmed by the founder)

**Context.** The kernel reads each element's strain at its centroid, half an element in from the model's edge. Where the stress rises
toward a free edge, as beside a hole, every centroid reads below the edge, and the smallest strength ratio over the centroids finds
the first ply to fail too late, so "Holds" and R were unconservative at a hole. On the public plate of ADR-0030 amendment 10 (120 by
360 mm, a 6 mm hole, one in-plane isotropic ply, S = 100 MPa, maximum stress with a strength of 400 MPa, so R = 400 / (3 S) = 1.3333
at the hole's edge by Kirsch), the product's default 2 mm mesh gave R = 1.4159, 6.2 % past the closed form, read at a centroid 2.3 % of
the radius in from the edge. The benchmark plan's open-hole benchmark found the same at a hole in a laminate and asked for the strength
check at a free edge to use the stress carried to the edge, for every model, with no new panel or label (the benchmark thread, 2026-12-02).

**Options.**
1. Keep the centroid reading and say on the screen that the peak at a hole reads low (ADR-0030 amendment 10 does where the mesh is
   coarse against the hole): rejected, the answer itself stays unconservative.
2. Read the display average at the edge node: rejected, it is the mean of the centroid values of the elements at the node, so it reads
   below the edge as the centroids do.
3. A least-squares quadratic in the plane over the centroids within two rows of each edge node: tried and rejected. On the plate above
   at 2 mm it read 2.84 S at the hole where the closed form gives 3.0 S, since one patch spans the steep gradient away from the hole and
   the change round it.
4. The quadratic through the three centroids of the column of elements behind each free side, carried along the side's normal to its
   middle: chosen. It is the reading the benchmark's amended brief sets for Kt at a hole (the three ligament centroids nearest the
   hole carried to r = R), and it carries a strain that is constant or linear along the column unchanged.
5. Refine until the centroids reach the edge: rejected, the element limit stops it (ADR-0086), and the answer still reads inside.

**Decision.** The answer is read at the element centroids and at the middle of every element side on a free edge
(`fea/src/anisotropy_fea/free_edges.py`, `recovery.at_edges`). The strain there, and the curvature in a shell state, is carried from
the centroids of the element and the two behind it by the quadratic through them; a column of two is carried by a straight line. The
strain is carried, not the stress, so each ply's stress and its strength ratio follow from it as at a centroid. A side is on a free
edge when no other element shares it and no support, load or coupling acts on either node. It is read only where the field is smooth:
no element of its column, nor any element sharing a node with one, has a node that a support, load or coupling acts on or is clamped
inside a grip, and the column holds the side's own laminate alone. A held or loaded edge, a free edge beside one, and the corner where
a tab line or a clamped edge meets a free edge, whose stress grows as the mesh is refined, are read at the centroids as before. The first
ply to fail moves to an edge point only where it reads lower than every centroid by more than the tie tolerance (a relative 1e-9), so a
model whose edges carry what their centroids carry keeps its answer to the digit. The element named is the one whose side it is, the
position the middle of that side (`edge_point` in the summary's first-failure rows), and the working (ADR-0103) starts from the strain
carried there. It is read the same way over the gauge section (among the gauge elements' sides), in the mesh study (ADR-0068) and at
every level of a followed plate (ADR-0142). The element fields keep their centroid values: they are what a reference solver prints at
an element, and the validation cases compare those. The viewer's colours are unchanged; its value at an edge node can follow the same
reading in a later change. Drafted by Claude Code; the founder has not confirmed it.

**Evidence.** The plate above, as the product builds it (its own hole rows), maximum stress, R against Kirsch's 1.3333:

| Element size | Elements | Before: R, where | After: R, where |
| --- | --- | --- | --- |
| 4 mm | 5,088 | 1.4245 (+6.8 %), centroid at r = 1.023 R | 1.3515 (+1.4 %), hole edge |
| 2 mm (the default) | 13,812 | 1.4159 (+6.2 %), centroid at r = 1.023 R | 1.3431 (+0.7 %), hole edge |
| 1.25 mm | 36,288 | 1.3774 (+3.3 %), centroid at r = 1.014 R | 1.3339 (+0.05 %), hole edge |

The public checks without a hole keep their answer to the digit, over the gauge section and over the whole model, the clamped edge's
included: `d3039-im7-8552`, `unnotched-im7-8552` (coupling and nodal grips), `compression-im7-8552` and `three-point-im7-8552`. The
public `open-hole-im7-8552` coupon is now answered at its hole's edge: Tsai-Wu 0.4931 where the first ring's centroid gave 0.5519. On a
plate without a hole clamped along its bottom edge and pulled, the element at the corner where the clamped edge meets the free one
still reads higher than every edge point (1.67 S against 1.19 S at 2 mm, 1.98 S against 1.41 S at 1 mm), so its answer stays there.
Two tests change: a 100 by 200 mm IM7/8552 plate with a 20 mm hole goes from 0.5757 to 0.5436, read at the hole's edge; a followed strip
four elements wide under pressure, read over its gauge section, goes from 0.7675 to 0.8174 and from 1.1014 to 1.1666 (failure index),
read at its free side edges, where on a mesh this coarse the column spans most of the width (solved linearly under 4 MPa the edge reads
3.478 on 6.25 mm elements and 3.394 on 3.125 mm, against 3.318 and 3.360 at the centroids). Tests:
`fea/tests/test_free_edges.py`, and `fea/tests/test_plate_kind.py`, `test_followed_plate.py`, `test_working.py`, `test_fields.py`.

**How we will know it was wrong.** A closed form or a reference solver's value at an edge that the carried value misses by more than the
centroid did; or an answer moved to an edge point beside a support, a load or a grip, where the stress has no finite value.

## Amendment 3, 2026-12-08 (each criterion's stress at first-ply failure beside its R and load; not yet confirmed by the founder)

**Context.** A coupon solved under a test standard prints its stress at first-ply failure for the governing criterion only: the test
quantities (ADR-0072) and the explanation give it, and the answer table gives every criterion's R and load at failure but no stress. The
test quantities already hold the stress for every criterion (`summary.test_method.fpf[criterion].stress`, the factor times the applied
stress over the standard's area, with the net-section stress of an open hole). An engineer who compares a criterion other than the
governing one with a measured strength had to divide the printed load by the printed area.

**Options.** Compute R times the stress on the page: rejected, the page computes nothing (ADR-0051). Add a row per criterion to the test
quantities card: rejected, that card reports the standard's own quantities and its first failure, and the criteria are compared in the
answer table. A column in the answer table from the test quantities, shown only where they were read on the answer's own basis and for the
same R: chosen.

**Decision.** The answer table gains "Stress at failure" beside "Load at failure" where the coupon has test quantities read on the
answer's basis (`fpf_basis` equal to the basis words) for the same factor as the row (to a relative 1e-9): the package's stress, gross or
on the standard's area, with the net-section stress on an open hole, at the table's four figures (`lib/studio-answer.ts` `stressOf`,
`AnswerRow.stress`). A row whose stress was read on another basis or for another R, a coupon without test quantities, a plate and a result
with nonlinear geometry show no stress, and the column is left out where no row has one. The note under the table says the stress is R
times the applied stress over the test standard's area. Drafted by Claude Code; the founder has not confirmed it.

**Evidence.** `npx tsx --test tests/studio-answer.test.ts`: every criterion of the public D3039 fixture (`tests/fixtures/studio-standards`)
carries the test quantities' own stress, and a stress read on another basis, for another R or absent is not shown. The browser scenario
"a coupon solved under a test standard shows the quantities the standard reduces a test to" reads each criterion's stress in the table.

## Amendment 4, 2026-12-08 (a bending coupon's answer is read on its loading nose's line too; not yet confirmed by the founder)

**Context.** In three-point bending the moment peaks on the loading nose's line and falls linearly on each side of it, a kink; under
a nose held by a set travel, which holds the strip straight across its width there, the moment across the width gathers at the line
too. Every centroid sits at least half an element from the line, so the largest ply stress over the centroids reads low and the
first-ply-failure factor high, the unsafe side, by about half an element over the distance from a support to the nose, and more where
the moment across the width matters. Amendment 2's free-edge points do not reach it: they skip the elements beside a loaded or held
node, which are the ones beside the nose. Refining alone settles it slowly: on the constructed strip below the centroid peak climbs at
order about 1, and reaching 0.5 % would take about 175,000 elements, past the limit of ADR-0086. The benchmark plan's bending benchmark
found it (its judged values are read on lines, `fields.flexure_readings`, and do not move) and asked for this reading (the benchmark
thread, 2026-12-08).

**Options.**
1. Refine until the centroids settle: rejected, the element limit stops it first.
2. Say on the screen that the peak reads low: rejected, the answer itself stays unsafe.
3. Read the nodal average on the line: rejected for amendment 2's reason, it averages the centroids beside the node and reads below the
   line as they do.
4. Extrapolate the centroid peak over several meshes: rejected, three solves for an order near 1, where the line reading is right on
   one mesh.
5. Read the line from each side by amendment 2's column: chosen. Each element side on the line is read twice, from the column of three
   elements behind it on each side, carried to the line by the quadratic through their centroids, so each smooth half is carried to
   its own edge and the kink is never averaged across.

**Decision.** A model with a loading nose (the sets `Nose`, `Nose-1`, `Nose-2`, shell solves) is also read at the middle of every
element side on a nose's line, once from each side (`free_edges.line_states`, `fields.nose_sets`). The strain and curvature are carried
as at a free edge; the column may start at the line although its nodes are loaded or held, since the line is where two smooth halves
meet, and a column with a node that a support acts on, or beside one, is not read. The points join the free edges' (`free_edges.merged`
in `fields.answer_edges`), so the first ply to fail, the factor, the verdict, the mesh study and the working (ADR-0103, "carried to the
loading nose's line") read them, with amendment 2's tie rule. The flexure readings add the largest ply stresses on the line, sigma_1,
sigma_2 and tau_12, tension and compression apart, with the ply, face and position (`fields.nose_line_extremes`), and the explanation
gives sigma_1's. The stress at a hole's edge (ADR-0030 amendment 10) reads free-edge points only. The element fields keep their centroid
values. A nose pushed by a force is now named as the place, "under the loading nose", as one moved by a travel already was
(`report.bending_lines`). Drafted by Claude Code; the founder has not confirmed it.

**Evidence.** Beam theory on a constructed [0/90/0] strip (plies 0.25, 0.5 and 0.25 mm; E1 120 GPa, E2 8 GPa, G12 4 GPa, nu12 0.3;
60 by 10 mm, span 40 mm, 50 N at the nose; maximum stress with F1c 1500 MPa): sigma_1 = 339.72 MPa on the outer 0 degree ply's face
under the nose, R = F1c / sigma_1 = 4.4154. On the default mesh (384 elements) the centroids gave 4.5365 (+2.7 %); the line gives
4.3949 (-0.46 %), its largest sigma_1 341.30 MPa (+0.47 %) at the free edge. First-ply-failure factors on the default meshes, centroid
before and line after:

| Coupon (constructed or public) | Pushed by | Maximum stress | Tsai-Hill |
| --- | --- | --- | --- |
| [0/90/0], the strip above | 50 N | 4.5365 to 4.3949 (-3.1 %) | 4.5444 to 4.4025 (-3.1 %) |
| [0/90/0], the strip above | 1 mm travel | 3.4336 to 3.3099 (-3.6 %) | 3.4301 to 3.3062 (-3.6 %) |
| [45/-45/0]s, 0.15 mm plies, E1 140 GPa, 80 by 15 mm, span 60 mm | 60 N | 0.6312 to 0.6266 (-0.7 %) | 0.5892 to 0.5782 (-1.9 %) |
| IM7/8552 [0/45/-45/90]s, 80 by 13 mm, span 64 mm | 100 N | 3.2527 to 3.1813 (-2.2 %) | 2.9729 to 2.9237 (-1.7 %) |
| IM7/8552 [0/90]2s, 80 by 13 mm, span 64 mm | 2 mm travel | 2.2965 to 2.2280 (-3.0 %) | 2.2966 to 2.2281 (-3.0 %) |
| `three-point-im7-8552`, [45/0/-45/90]s, 1 mm travel | 1 mm travel | 2.8034 to 2.5307 (-9.7 %) | 2.3798 to 2.1746 (-8.6 %) |

The public check moves most, and so the range of the move is 0.7 % to 9.7 % over these six: its first failure is transverse tension
in the 45 degree ply, driven by the moment across the width that its nose, held by a set travel, gathers at the line. The cross-ply
and angle-ply strips' first failures are along the fibres, where only the kink along the length acts. Its line answer is steady as
the mesh is refined 2, 4, 8 and 16 times (2.5307, 2.5326, 2.5309, 2.5307 and 2.5307 by maximum stress, near the middle of the width
each time), and the centroids close on it from above at about first order, as half an element from the line predicts: 2.8034,
2.6854, 2.6139, 2.5738 and 2.5526 (46,080 elements, centroids 0.0625 mm from the line); the last three extrapolate at their observed
order of 0.92 to 2.529, 0.08 % from the line's value. (The first three alone extrapolate at 0.72 to 2.50: too coarse to trust.) The public checks without a nose (`d3039-im7-8552`, both `unnotched-im7-8552` models, `compression-im7-8552`,
`open-hole-im7-8552`) keep every factor to the last digit, over the whole model and over the gauge section. A nose moved by a travel
holds the strip straight across its width, so its centre reads about 2 % above a beam free across its width; that is the model's
physics, and the test checks it against the centre line's own reading. Tests: `fea/tests/test_three_point_bending.py`
(`test_the_answer_is_read_on_the_loading_noses_line_where_the_moment_peaks`,
`test_a_nose_moved_by_a_set_travel_is_read_on_its_line_too`), `fea/tests/test_working.py`.

**How we will know it was wrong.** A closed form or a reference solver's value on the nose line that the carried value misses by more
than the centroid did; or a line answer that grows as the mesh is refined, which would mean the line is singular there after all.
