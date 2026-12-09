import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { join } from "node:path";
import type { BendStudy, Fields, HoleRing, PlateStudy } from "../lib/studio-api";
import { answerOf, answerStat, plannedAnswer, statHeading, bendNotKnown, bendStudyWords, extremeRows, holeEdgeStat, heldOf, heldSentence, outsideWhere, peaksNote, peakWhere, plateNotKnown, plateStudyWords } from "../lib/studio-answer";
import { firstMeshOf, verificationOf } from "../lib/studio-copy";
import { printed } from "../lib/studio-colors";

// The answer card reads what the package wrote (ADR-0085); the fixtures are the package's own output (`studio_tool.py fixtures`).
const fixture = (dir: string) => JSON.parse(readFileSync(join(process.cwd(), "tests", "fixtures", dir, "fields.json"), "utf8")) as Fields;

test("a gripped coupon is answered in its gauge section, every number the package's, the clamped edge apart", () => {
  const fields = fixture("studio");
  const s = fields.summary;
  const a = answerOf(fields)!;
  assert.equal(a.basis, "gauge");
  assert.equal(a.basisWords, "the gauge section");
  assert.equal(a.earliest.criterion, s.verdict!.earliest);
  assert.equal(a.earliest.factor, s.fpf_gauge![s.verdict!.earliest].factor);
  assert.deepEqual(a.rows.map((r) => r.criterion), Object.entries(s.fpf_gauge!).sort(([, x], [, y]) => x.factor - y.factor).map(([c]) => c));
  for (const r of a.rows) {
    const f = s.fpf_gauge![r.criterion];
    assert.equal(r.fails, f.fails);
    assert.equal(r.applied, f.at_failure!.applied); // the package's R times the applied pull, not the page's
    assert.equal(r.reaction, f.at_failure!.reaction);
    assert.equal(r.tied.includes(r.ply), false);
  }
  assert.equal(a.control, "displacement");
  assert.deepEqual(a.appliedNow, { applied: s.applied.value, reaction: s.reaction.value }); // the state as applied, beside the state at failure
  assert.equal(a.appliedUnit, "mm");
  assert.equal(a.forceUnit, "N");
  assert.ok(a.outside, "the public coupon's clamped edge fails earlier than its gauge section");
  assert.equal(a.outside!.touches_grip, true);
  assert.equal(a.outside!.near_tab, false);
  assert.ok(a.outside!.factor < a.earliest.factor);
  // where the gauge section is read (ADR-0108), as the package wrote it: a quarter of the 25 mm width from each tab line
  assert.deepEqual(s.gauge_reading, { stand_off: 6.25, fraction: 0.25, of: "width", tab_lines: [56, 194], elements: 130, left_out: 10 });
  assert.equal(fields.mesh.gauge_elements!.length, 130);
  for (const r of a.rows) assert.ok(fields.mesh.gauge_elements!.includes(r.element) && Math.min(r.xy[1] - 56, 194 - r.xy[1]) >= 6.25);
});

test("a coupon without a gauge section is answered over the whole model", () => {
  const fields = fixture("studio-bending");
  const a = answerOf(fields)!;
  assert.equal(a.basis, "whole");
  assert.equal(a.earliest.criterion, fields.summary.earliest);
  assert.equal(a.outside, null);
  assert.equal(a.rows.length, Object.keys(fields.summary.fpf).length);
});

test("an older job without the package's answer shows none rather than one the page would compute", () => {
  const fields = fixture("studio");
  const older = { ...fields, summary: { ...fields.summary, verdict: undefined } } as Fields;
  assert.equal(answerOf(older), null);
});

test("the chat's results card leads with the page's answer, the earlier failure at the grip said apart", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const a = answerOf(fields)!;
  const stat = answerStat(fields, print)!;
  assert.equal(stat.verdict, a.earliest.fails ? "Fails" : "Holds");
  assert.equal(stat.fails, fields.summary.verdict!.fails);
  assert.equal(stat.factor, print(fields.summary.verdict!.factor)); // the gauge section's factor, not the whole model's lower one
  assert.notEqual(stat.factor, print(fields.summary.fpf[fields.summary.earliest!].factor));
  assert.equal(stat.facts, `${a.earliest.name}, ply ${a.earliest.ply} · ${a.earliest.angle}°, the gauge section`);
  assert.equal(stat.outside, `At a grip edge R = ${print(a.outside!.factor)}, reported apart: stress there grows with a finer mesh.`);
  const whole = answerStat(fixture("studio-bending"), print)!;
  assert.match(whole.facts, /, the whole model$/);
  assert.equal(whole.outside, null);
  const older = { ...fields, summary: { ...fields.summary, verdict: undefined } } as Fields;
  assert.equal(answerStat(older, print), null); // the card then keeps the whole model's first failure, as before
});

test("the largest ply stresses come one per component and sign, a sign never reached left out", () => {
  const set = fixture("studio").summary.ply_extremes!.overall;
  const rows = extremeRows(set);
  assert.deepEqual(rows.map((r) => r.key), ["S11-tension", "S11-compression", "S22-tension", "S22-compression", "S12-largest"]);
  assert.ok(rows[0].extreme.value > 0 && rows[1].extreme.value < 0);
  const none = extremeRows({ ...set, S22: { tension: set.S22.tension, compression: null } });
  assert.deepEqual(none.map((r) => r.key), ["S11-tension", "S11-compression", "S22-tension", "S12-largest"]);
});

const CORNER = "The first failure is where a held edge meets a free one: the stress there has no single value and keeps changing with the mesh, so this number depends on the mesh and the real support decides.";
const EDGE = "The first failure is at a held edge, where the stress changes as the mesh is refined: solve again with a smaller element size before relying on it.";

test("a plate clamped at one end is answered over its whole model, and its first failure where a held edge meets a free one is said to depend on the mesh (ADR-0108 amendment 6)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio-plate-clamped");
  const s = fields.summary;
  const a = answerOf(fields)!;
  assert.equal(a.basis, "whole");
  assert.equal(a.basisWords, "the whole model");
  assert.equal(a.earliest.factor, s.fpf[s.verdict!.earliest].factor);  // main's number: the smallest factor of the whole model
  assert.equal(a.earliest.factor, Math.min(...Object.values(s.fpf).map((f) => f.factor)));
  assert.equal(a.outside, null);
  assert.ok(s.fpf[s.verdict!.earliest].at_held_corner && s.fpf[s.verdict!.earliest].touches_held);
  assert.equal(a.held, CORNER);
  assert.equal(heldSentence(true), CORNER);
  const stat = answerStat(fields, print)!;
  assert.equal(stat.held, CORNER);
  assert.equal(stat.outside, null);
  assert.equal(stat.facts, `${a.earliest.name}, ply ${a.earliest.ply} · ${a.earliest.angle}°, the whole model`);
});

test("a plate answered at a held edge says so, as a held edge's and never a grip's, with what to do; a plate that bends never has no single value (ADR-0108 amendments 5 and 6)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const followed = fixture("studio-followed");
  const a = answerOf(followed)!;
  assert.equal(a.basis, "whole");
  assert.equal(a.held, EDGE);
  assert.equal(heldSentence(false), EDGE);
  assert.equal(answerStat(followed, print)!.held, EDGE);
  for (const words of [CORNER, EDGE]) assert.doesNotMatch(words, /grip|without limit|grows/);
  // the plate under pressure bends: no first failure of it is marked where a held edge meets a free one
  assert.ok(Object.values(followed.summary.fpf).every((f) => f.at_held_corner === false));
  // the linear plate fails first at its middle: nothing is said; a coupon read in its gauge section is never said to be at a held edge
  const linear = JSON.parse(readFileSync(join(process.cwd(), "tests", "fixtures", "studio-followed", "linear-fields.json"), "utf8")) as Fields;
  assert.equal(answerOf(linear)!.held, null);
  assert.equal(answerStat(linear, print)!.held, null);
  assert.equal(answerStat(fixture("studio"), print)!.held, null);
});

test("an earlier failure outside the gauge section is said at a grip edge or beside a tab line, and only there to grow with the mesh (ADR-0108)", () => {
  const grip = answerOf(fixture("studio"))!.outside!;
  assert.deepEqual(outsideWhere(grip, "the gauge section"), { where: "At a grip edge", singular: true });
  assert.deepEqual(outsideWhere({ ...grip, touches_grip: false, near_tab: true }, "the gauge section"), { where: "Beside a tab line", singular: true });
  assert.deepEqual(outsideWhere({ ...grip, touches_grip: false, near_tab: false }, "the gauge section"), { where: "Outside the gauge section", singular: false });
});

test("each criterion's row of a plate carries its own first failure's sentence, and the plate's peaks are marked where the package marked them, never at a grip (ADR-0108 amendment 6)", () => {
  const clamped = fixture("studio-plate-clamped");
  const a = answerOf(clamped)!;
  for (const row of a.rows) assert.equal(row.held, heldOf(clamped.summary.fpf[row.criterion]), row.criterion);
  const other = a.rows.find((row) => !row.earliest)!;  // maximum stress: it does not govern, and fails first beside the same clamped corner
  assert.deepEqual([other.criterion, other.held], ["max_stress", CORNER]);
  assert.equal(a.held, a.earliest.held);
  assert.equal(a.noun, "plate");
  assert.equal(answerOf(fixture("studio"))!.noun, "coupon");
  assert.ok(answerOf(fixture("studio"))!.rows.every((row) => row.held === null));
  // the peaks: ply 1's σ₁ peak is beside the clamped corner, ply 2's away from the clamp; the followed plate's only at held edges
  const peaks = clamped.summary.ply_peaks!;
  assert.deepEqual(peaks.map((p) => peakWhere(p.S11)), [", held corner", "", ", held corner", "", "", ", held corner", "", ", held corner"]);
  assert.equal(peaksNote(peaks), "Where a held edge meets a free one the stress has no single value: it keeps changing with the mesh, so these values are not compared.");
  const bent = fixture("studio-followed").summary.ply_peaks!;
  assert.deepEqual(bent.map((p) => peakWhere(p.S11)), ["", "", "", "", ", held edge", ", held edge", ", held edge", ", held edge"]);
  assert.equal(peaksNote(bent), "At a held edge the stress changes as the mesh is refined, so these values are not compared.");
  const coupon = fixture("studio").summary.ply_peaks!;
  assert.ok(coupon.some((p) => peakWhere(p.S11) === ", grip edge") && coupon.every((p) => [", grip edge", ""].includes(peakWhere(p.S11))));
  assert.match(peaksNote(coupon)!, /^At a grip's free edge/);
});

test("an open-hole coupon whose laminate peaks beside the hole past what its mesh is measured for is not known yet where no ply fails; a ply that fails still fails (ADR-0030 amendment 12)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const earliest = fields.summary.verdict!.earliest, table = fields.summary.fpf_gauge!;
  const peaked = (fails: boolean, beyond: boolean) => ({ ...fields, summary: { ...fields.summary, verdict: { ...fields.summary.verdict!, fails },
    fpf_gauge: { ...table, [earliest]: { ...table[earliest], fails } }, hole_peak: { peak: 5.4583, measured_to: 4.2194, beyond } } }) as Fields;
  assert.equal(answerOf(fields)!.holePeak, null); // no hole peak written: as before
  assert.equal(answerOf(peaked(false, false))!.holePeak, null); // within what the mesh is measured for
  assert.deepEqual(answerOf(peaked(false, true))!.holePeak, { peak: 5.4583, measured_to: 4.2194 });
  const unknown = answerStat(peaked(false, true), print)!;
  assert.equal(unknown.verdict, "Not known yet");
  assert.equal(unknown.notKnown, "Beside the hole this laminate's stress peaks at 5.458 times the far stress, past the 4.219 the mesh round the hole is measured for: a peak this sharp is read low, so R can read high.");
  assert.equal(unknown.measure, `R = ${print(fields.summary.verdict!.factor)}`); // the package's factor is still shown, with why it is not the answer
  const within = answerStat(peaked(false, false), print)!;
  assert.equal(within.verdict, "Holds");
  assert.equal(within.notKnown, null);
  const fails = answerStat(peaked(true, true), print)!;
  assert.equal(fails.verdict, "Fails");
  assert.equal(fails.notKnown, null);
});

test("a run's study of the hole's rows says in one line how many meshes it tried and that the answer settled, with the series under Details; where it did not settle within the limit the answer is not known yet, unless a ply fails and each finer mesh lowered R (ADR-0030 amendment 13)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const earliest = fields.summary.verdict!.earliest, table = fields.summary.fpf_gauge!;
  const series = [{ nodes: 64, rings: 12, elements: 10556, factor: 1.1006 }, { nodes: 96, rings: 18, elements: 13052, factor: 1.0953 },
    { nodes: 144, rings: 27, elements: 17516, factor: 1.0932 }];
  const studied = (settled: boolean, fails = false, factors = series) => ({ ...fields, summary: { ...fields.summary,
    verdict: { ...fields.summary.verdict!, fails }, fpf_gauge: { ...table, [earliest]: { ...table[earliest], fails } },
    hole_peak: { peak: 5.4583, measured_to: 4.2194, beyond: true }, // a run's study decides, never the peak
    hole_study: { settled, left: settled ? 0.0012 : 0.0071, mark: 0.005, rows: { nodes: 144, rings: 27, elements: 17516 },
      first: { nodes: 64, rings: 12, elements: 10556 }, meshes: 3, at_the_limit: !settled, most: 40000, series: factors } } }) as Fields;
  const settled = answerStat(studied(true), print)!;
  assert.equal(settled.verdict, "Holds");
  assert.equal(settled.notKnown, null);
  assert.equal(settled.hole, "The mesh round the hole was refined until the answer settled: 3 meshes, from 64 to 144 nodes round it, within an estimated 0.12 %.");
  assert.deepEqual(settled.holeSeries, series);
  assert.equal(answerOf(studied(true))!.holePeak, null);
  const open = answerStat(studied(false), print)!;
  assert.equal(open.verdict, "Not known yet");
  assert.equal(open.notKnown, "The mesh round the hole was refined to the finest the element limit allows (3 meshes, from 64 to 144 nodes round it) and the answer did not settle, so whether the coupon holds is not known from this mesh.");
  assert.equal(open.hole, null);
  const failing = answerStat(studied(false, true), print)!; // every finer mesh lowered R: a ply that fails fails all the same
  assert.equal(failing.verdict, "Fails");
  assert.match(failing.hole!, /but a ply fails and each finer mesh lowered R, so it fails all the same\.$/);
  const rising = answerStat(studied(false, true, [...series].reverse()), print)!; // R rose with the mesh: a fail is not known either
  assert.equal(rising.verdict, "Not known yet");
  assert.equal(verificationOf("57 of 57 recorded values agree with CalculiX", null, true, firstMeshOf(studied(true).summary))!.line,
    "Checked by a second solver on the first mesh round the hole (64 nodes), not the finer one the answer is on");
  assert.equal(firstMeshOf(fields.summary), null);
});

test("an open-hole run says how it checked the refined ring round its hole, and where a wider ring still moved the answer that it is not known (ADR-0030 amendment 15)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const earliest = fields.summary.verdict!.earliest, table = fields.summary.fpf_gauge!;
  const series = [{ nodes: 96, rings: 18, elements: 4352, factor: 1.0953 }, { nodes: 144, rings: 27, elements: 7376, factor: 1.0932 },
    { nodes: 216, rings: 40, elements: 13424, factor: 1.0925 }];
  const studied = (settled: boolean, ring: HoleRing, fails = false) => ({ ...fields, summary: { ...fields.summary,
    verdict: { ...fields.summary.verdict!, fails }, fpf_gauge: { ...table, [earliest]: { ...table[earliest], fails } },
    hole_study: { settled, left: 0.0027, mark: 0.005, rows: { nodes: 216, rings: 40, elements: 13424, growth: 1.0749358, ring: ring.used },
      first: { nodes: 64, rings: 12, elements: 3028 }, meshes: 7, at_the_limit: false, most: 40000, series, ring } } }) as Fields;
  const widened = answerStat(studied(true, { built: 2, used: 4, checked: 8, moved: -0.00087, held: true, checks: 2 }), print)!;
  assert.equal(widened.notKnown, null);
  assert.equal(widened.hole, "The mesh round the hole was refined until the answer settled: 7 meshes, from 64 to 216 nodes round it, within an estimated 0.27 %; "
    + "its refined ring widened from 2 to 4 hole radii, since a wider ring moved it, and one of 8 radii moved it 0.087 %.");
  const kept = answerStat(studied(true, { built: 2, used: 2, checked: 4, moved: 0.0015, held: true, checks: 1 }), print)!;
  assert.match(kept.hole!, /within an estimated 0\.27 %; a refined ring round it of 4 radii, not 2, moved it 0\.15 %\.$/);
  const wide = answerStat(studied(true, { built: 2, used: 2, checked: null, moved: null, held: true, checks: 1 }), print)!;
  assert.match(wide.hole!, /; the refined ring round it reaches the plate's sides, so no wider ring could check it\.$/);
  const moved = answerStat(studied(false, { built: 2, used: 16, checked: 32, moved: -0.011, held: false, checks: 3 }), print)!;
  assert.equal(moved.verdict, "Not known yet");
  assert.equal(moved.notKnown, "The mesh round the hole was refined until the answer settled (7 meshes, from 64 to 216 nodes round it), but a refined ring round it "
    + "of 32 radii, not 16, still moved it 1.1 %, so whether the coupon holds is not known from this mesh.");
  // a ply that fails, every finer mesh and the wider ring lowering R: it fails all the same; a wider ring that raised R leaves it not known
  assert.equal(answerStat(studied(false, { built: 2, used: 16, checked: 32, moved: -0.011, held: false, checks: 3 }, true), print)!.verdict, "Fails");
  assert.equal(answerStat(studied(false, { built: 2, used: 16, checked: 32, moved: 0.011, held: false, checks: 3 }, true), print)!.verdict, "Not known yet");
  const unchecked = answerStat(studied(false, { built: 2, used: 2, checked: 4, moved: null, held: null, checks: 1 }), print)!;
  assert.equal(unchecked.notKnown, "The mesh round the hole was refined until the answer settled (7 meshes, from 64 to 216 nodes round it), but a refined ring round it "
    + "of 4 radii, to check the one of 2, would pass the element limit, so whether the coupon holds is not known from this mesh.");
});

test("a run's study of a bending coupon's mesh says in one line how many meshes it tried and that the answer and the deflection settled, with the series under Details; where they did not settle the answer is not known yet, unless a ply fails and each finer mesh lowered R (ADR-0030 amendment 16)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const series = [{ size: 1.25, elements: 384, factor: 1.1006, bend_value: 0.7635 }, { size: 0.8333, elements: 864, factor: 1.0953, bend_value: 0.7639 },
    { size: 0.5556, elements: 1944, factor: 1.0932, bend_value: 0.7641 }];
  const mesh = { size: 0.5556, nx: 18, y_seeds: [18, 36, 36, 18], partitions: [10, 30, 50], elements: 1944 };
  const study = (settled: boolean, factors = series): BendStudy => ({ on: "factor", bend: "deflection", settled, left: settled ? 0.00074 : 0.0071,
    mark: 0.005, mesh, first: { ...mesh, size: 1.25, nx: 8, y_seeds: [8, 16, 16, 8], elements: 384 }, meshes: 3, at_the_limit: !settled, most: 40000,
    series: factors });
  const earliest = fields.summary.verdict!.earliest, table = fields.summary.verdict!.basis === "gauge" ? "fpf_gauge" : "fpf";
  const studied = (settled: boolean, fails = false, factors = series) => ({ ...fields, summary: { ...fields.summary,
    verdict: { ...fields.summary.verdict!, fails }, [table]: { ...fields.summary[table], [earliest]: { ...fields.summary[table]![earliest], fails } },
    bend_study: study(settled, factors) } }) as Fields;
  const settled = answerStat(studied(true), print)!;
  assert.equal(settled.verdict, "Holds");
  assert.equal(settled.notKnown, null);
  assert.equal(settled.bend, "The mesh was refined until the answer and the deflection under the loading nose settled: 3 meshes, from 384 to 1944 elements, within an estimated 0.074 %.");
  assert.deepEqual(settled.bendSeries, series);
  assert.equal(settled.hole, null);
  const open = answerStat(studied(false), print)!;
  assert.equal(open.verdict, "Not known yet");
  assert.equal(open.notKnown, "The mesh was refined to the finest the element limit allows (3 meshes, from 384 to 1944 elements) and the answer and the deflection under the loading nose did not both settle, so whether the coupon holds is not known from this mesh.");
  assert.equal(open.bend, null);
  const failing = answerStat(studied(false, true), print)!; // every finer mesh lowered R: a ply that fails fails all the same
  assert.equal(failing.verdict, "Fails");
  assert.match(failing.bend!, /but a ply fails and each finer mesh lowered R, so it fails all the same\.$/);
  assert.equal(answerStat(studied(false, true, [...series].reverse()), print)!.verdict, "Not known yet"); // R rose with the mesh
  assert.equal(bendNotKnown({ verdict: null, bend_study: null }), false); // a quick solve has no study
  assert.equal(bendStudyWords({ ...study(true), bend: "force" }, false, print),
    "The mesh was refined until the answer and the force on the loading nose settled: 3 meshes, from 384 to 1944 elements, within an estimated 0.074 %.");
  assert.equal(bendStudyWords({ ...study(true), on: "peak" }, false, print),
    "The mesh was refined until the largest stress along the fibres under the loading nose and the deflection under the loading nose settled: 3 meshes, from 384 to 1944 elements, within an estimated 0.074 %.");
  // the second solver's line says it solved the first mesh, not the one the answer is on
  assert.equal(firstMeshOf(studied(true).summary), "(384 elements)");
  assert.equal(verificationOf("57 of 57 recorded values agree with CalculiX", null, true, firstMeshOf(studied(true).summary))!.line,
    "Checked by a second solver on the first mesh (384 elements), not the finer one the answer is on");
  // where it differs, the mesh goes before the verb, so what differs follows "differs on" (never "the answer is on on")
  const differs = { agree: "3 of 5 values agree", tolerance: 0.03, differs_brief: "the deflection at node 12, at most 2 % of the largest deflection compared" };
  assert.equal(verificationOf("3 of 5 recorded values agree with CalculiX", differs, true, firstMeshOf(studied(true).summary))!.line,
    "A second solver, run on the first mesh (384 elements) and not the finer one the answer is on, differs on the deflection at node 12, at most 2 % of the largest deflection compared");
  assert.equal(verificationOf("3 of 5 recorded values agree with CalculiX", null, true, firstMeshOf(studied(true).summary))!.line,
    "A second solver, run on the first mesh (384 elements) and not the finer one the answer is on, differs on some values: treat this result with care");
  assert.equal(firstMeshOf({ bend_study: { ...study(true), mesh: study(true).first } }), null); // it settled where it began
});

test("with no failure criterion an open-hole run gives the peak stress at the hole it settled, says it is a stress that settled, and where it did not settle that it is not known from this mesh (ADR-0030 amendment 14)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const series = [{ nodes: 64, rings: 12, elements: 10556, factor: 2127.8 }, { nodes: 96, rings: 18, elements: 13052, factor: 2207.6 },
    { nodes: 144, rings: 27, elements: 17516, factor: 2250.8 }];
  const studied = (settled: boolean) => ({ ...fields, summary: { ...fields.summary, verdict: null, fpf: {}, fpf_gauge: {},
    hole_edge: { value: 2250.8, element: 17000, label: "Coupon-1.17001", xy: [2.5, 150.0] },
    hole_study: { on: "peak", settled, left: settled ? 0.004 : 0.0071, mark: 0.005, rows: { nodes: 144, rings: 27, elements: 17516 },
      first: { nodes: 64, rings: 12, elements: 10556 }, meshes: 3, at_the_limit: !settled, most: 40000, series } } }) as Fields;
  assert.equal(answerStat(studied(true), print), null); // no criterion, no verdict
  const settled = holeEdgeStat(studied(true), print)!;
  assert.deepEqual(settled, { value: "2251", unit: fields.labels.stress, notKnown: false,
    line: "The mesh round the hole was refined until the peak stress at the hole settled: 3 meshes, from 64 to 144 nodes round it, within an estimated 0.4 %." });
  const open = holeEdgeStat(studied(false), print)!;
  assert.equal(open.notKnown, true);
  assert.equal(open.line, "The mesh round the hole was refined to the finest the element limit allows (3 meshes, from 64 to 144 nodes round it) and the peak stress at the hole did not settle, so it is not known from this mesh.");
  // a quick solve has no study: the value alone, which the preview's own words qualify
  const quick = { ...studied(true), summary: { ...studied(true).summary, hole_study: null } } as Fields;
  assert.deepEqual(holeEdgeStat(quick, print), { value: "2251", unit: fields.labels.stress, notKnown: false, line: null });
  assert.equal(holeEdgeStat(fields, print), null); // a result with no peak stress at a hole has none to give
});

test("with a failure criterion an open-hole run gives the peak stress at the hole beside the verdict, saying the mesh it was read on, and leaves the study's words to the verdict (ADR-0030 amendment 18)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const fields = fixture("studio");
  const series = [{ nodes: 64, rings: 12, elements: 10556, factor: 1.2 }, { nodes: 96, rings: 18, elements: 13052, factor: 1.18 },
    { nodes: 144, rings: 27, elements: 17516, factor: 1.175 }];
  const studied = (settled: boolean | null) => ({ ...fields, summary: { ...fields.summary,
    hole_edge: { value: 412.66, element: 17000, label: "Coupon-1.17001", xy: [2.5, 150.0] },
    hole_study: settled === null ? null : { on: "factor", settled, left: settled ? 0.0014 : 0.0071, mark: 0.005,
      rows: { nodes: 144, rings: 27, elements: 17516 }, first: { nodes: 64, rings: 12, elements: 10556 }, meshes: 3, at_the_limit: !settled,
      most: 40000, series } } }) as Fields;
  assert.ok(fields.summary.verdict); // the example's verdict leads
  assert.deepEqual(holeEdgeStat(studied(true), print), { value: "412.7", unit: fields.labels.stress, line: null, notKnown: false,
    beside: "on the mesh its answer settled on" });
  assert.deepEqual(holeEdgeStat(studied(false), print), { value: "412.7", unit: fields.labels.stress, line: null, notKnown: true,
    beside: "on a mesh round the hole that did not settle" });
  assert.deepEqual(holeEdgeStat(studied(null), print), { value: "412.7", unit: fields.labels.stress, line: null, notKnown: false, beside: null });
});

test("each criterion's stress at first-ply failure is the test quantities' own, on the answer's basis and for its R (ADR-0085 amendment 3)", () => {
  const fields = fixture("studio-standards");
  const tm = fields.summary.test_method!;
  const a = answerOf(fields)!;
  assert.equal(a.basis, "gauge");
  assert.equal(tm.fpf_basis, "the gauge section");
  assert.deepEqual(a.rows.map((r) => r.criterion).sort(), Object.keys(tm.fpf).sort()); // every criterion of the table has its stress, not only the governing one
  for (const r of a.rows) {
    assert.deepEqual(r.stress, { value: tm.fpf[r.criterion].stress, net: null, unit: "MPa", area: "gross area" }); // the package's number, picked, not computed
    assert.equal(tm.fpf[r.criterion].factor, r.factor);
  }
  // read on another basis than the answer, or for another R: no stress, rather than a stress that belongs to another answer
  const other = { ...fields, summary: { ...fields.summary, test_method: { ...tm, fpf_basis: "the whole model" } } } as Fields;
  assert.ok(answerOf(other)!.rows.every((r) => r.stress === null));
  const moved = { ...fields, summary: { ...fields.summary, test_method: { ...tm, fpf: { ...tm.fpf, max_stress: { ...tm.fpf.max_stress, factor: tm.fpf.max_stress.factor * 1.01 } } } } } as Fields;
  const rows = answerOf(moved)!.rows;
  assert.equal(rows.find((r) => r.criterion === "max_stress")!.stress, null);
  assert.notEqual(rows.find((r) => r.criterion === "tsai_hill")!.stress, null);
  // no test quantities (a plate, a coupon solved before them): no stress at all
  const none = { ...fields, summary: { ...fields.summary, test_method: undefined } } as Fields;
  assert.ok(answerOf(none)!.rows.every((r) => r.stress === null));
});

test("a run's study of a plate's mesh says in one line that the answer and the largest deflection settled; at a corner of the supports where the answer keeps falling, that it is not known from this model whether or not a ply fails; and a held edge's advice to solve again is not given, since the run did (ADR-0030 amendment 17, ADR-0108 amendment 8)", () => {
  const print = (value: number) => String(Number(value.toPrecision(4)));
  const linear = JSON.parse(readFileSync(join(process.cwd(), "tests", "fixtures", "studio-followed", "linear-fields.json"), "utf8")) as Fields;
  const earliest = linear.summary.verdict!.earliest;
  const series = [{ size: 7.407, elements: 576, factor: 1.551, deflection: 11.239 }, { size: 4.938, elements: 1296, factor: 1.363, deflection: 11.249 },
    { size: 3.292, elements: 2916, factor: 1.204, deflection: 11.254 }];
  const study = (settled: boolean, corner = false, factors = series): PlateStudy => ({ on: "factor", settled, corner, where: corner ? [198.1, 1.852] : null,
    left: settled ? 0.0043 : 1.76, left_each: { answer: settled ? 0.0043 : 1.76, deflection: 0.0015 }, mark: 0.005,
    mesh: { size: 3.292, nx: 54, ny: 54, elements: 2916 }, first: { size: 25, nx: 8, ny: 8, elements: 64 }, meshes: 8, at_the_limit: !settled, most: 3000,
    series: factors });
  const studied = (plate: PlateStudy | null, fails = false, held = true) => ({ ...linear, summary: { ...linear.summary,
    verdict: { ...linear.summary.verdict!, fails },
    fpf: { ...linear.summary.fpf, [earliest]: { ...linear.summary.fpf[earliest], fails, touches_held: held, at_held_corner: false } },
    plate_study: plate } }) as Fields;
  // without a study, a first failure at a held edge gets the held edge's sentence; with one, the study's line says what the mesh did
  assert.equal(answerOf(studied(null))!.held, EDGE);
  assert.equal(answerOf(studied(study(true)))!.held, null);
  assert.ok(answerOf(studied(study(true)))!.rows.every((row) => row.held === null));
  const settled = answerStat(studied(study(true)), print)!;
  assert.equal(settled.notKnown, null);
  assert.equal(settled.plate, "The mesh was refined until the answer and the plate's largest deflection settled: 8 meshes, from 64 to 2916 elements, within an estimated 0.43 %.");
  assert.deepEqual(settled.plateSeries, series);
  const corner = answerStat(studied(study(false, true)), print)!;
  assert.equal(corner.verdict, "Not known yet");
  assert.equal(corner.notKnown, "The mesh was refined to the finest the element limit allows (8 meshes, from 64 to 2916 elements): the plate's largest deflection settled, but the answer keeps falling at a corner of the supports, where a plate model's stress has no finite value, so whether the plate holds is not known from this model: the real support at that corner decides it.");
  assert.equal(corner.plate, null);
  // a ply that fails there, R falling at every step: still not known, since the stress there passes any strength on a fine enough mesh
  const failing = [{ ...series[0], factor: 0.99 }, { ...series[1], factor: 0.95 }, { ...series[2], factor: 0.93 }];
  assert.equal(answerStat(studied(study(false, true, failing), true), print)!.verdict, "Not known yet");
  assert.equal(plateNotKnown({ verdict: { ...linear.summary.verdict!, fails: true }, plate_study: study(false, true, failing) }), true);
  // away from a corner, as a bending coupon's: a ply that fails as each finer mesh lowered R fails all the same; R rising, not known
  assert.equal(answerStat(studied(study(false, false, failing), true), print)!.verdict, "Fails");
  assert.equal(answerStat(studied(study(false, false, [...failing].reverse()), true), print)!.verdict, "Not known yet");
  assert.equal(answerStat(studied(study(false)), print)!.notKnown, "The mesh was refined to the finest the element limit allows (8 meshes, from 64 to 2916 elements) and the answer and the plate's largest deflection did not both settle, so whether the plate holds is not known from this mesh.");
  assert.equal(plateNotKnown({ verdict: null, plate_study: null }), false); // a quick solve has no study
  assert.equal(plateStudyWords({ ...study(false, true), on: "peak" }, true, print),
    "The mesh was refined to the finest the element limit allows (8 meshes, from 64 to 2916 elements): the plate's largest deflection settled, but the largest stress along the fibres keeps rising at a corner of the supports, where a plate model's stress has no finite value, so it is not known from this model: the real support at that corner decides it.");
  for (const words of [corner.notKnown!, settled.plate!]) assert.doesNotMatch(words, /grip|singular|Abaqus|CalculiX/);
  // the second solver's line says it solved the first mesh, not the one the answer is on
  assert.equal(firstMeshOf({ plate_study: study(true) }), "(64 elements)");
  assert.equal(firstMeshOf({ plate_study: { ...study(true), mesh: study(true).first } }), null); // it settled where it began
});


// A plan's answer step when its answer in words does not come (ADR-0144 amendment 16). The bending fixture was solved before a bending
// coupon carried its reading at the loading nose (ADR-0089 amendment 10), so the test gives it one: made up, on its centre line, a little
// short of the largest displacement as on a strip whose largest lies at a corner of its width. The reading itself is the package's, tested there.
const bent = () => {
  const fields = fixture("studio-bending");
  const d = fields.summary.max_displacement;
  fields.summary.flexure = { place: "under the loading nose", x: 6.5, y: d.xy[1], deflection: 0.98 * d.components[2] };
  return fields;
};

test("a planned question of a bending coupon's deflection is answered by its reading at the loading nose, signed, never 'no answer'", () => {
  const fields = bent();
  const nose = fields.summary.flexure!;
  const answer = plannedAnswer("what is the deflection at the middle of the span?", fields, printed);
  assert.equal(answer.state, "done");
  assert.equal(answer.heading, `Deflection under the loading nose: ${printed(nose.deflection)} mm`);
  assert.ok(nose.deflection < 0 && answer.heading.includes("−"), "the deflection keeps its sign");
  assert.match(answer.more[0], new RegExp(`^At \\(${printed(nose.x)}, ${printed(nose.y)}\\) mm, out of the plane \\(z\\); negative is down\\.$`));
  // the largest displacement, elsewhere, is said apart with its own place and sign
  const d = fields.summary.max_displacement;
  assert.notEqual(printed(d.value), printed(Math.abs(nose.deflection)));
  assert.match(answer.more[1], new RegExp(`^Largest displacement ${printed(d.value)} mm, at node \\d+ \\(${d.xy.map(printed).join(", ")}\\) mm, along z: ${printed(d.components[2])} mm\\.$`));
  assert.equal(answer.note, "Read from the run's stored result.");
  // with no reading at the nose, the same question is answered by the largest displacement, never by the verdict
  const plain = plannedAnswer("what is the deflection at the middle of the span?", fixture("studio-bending"), printed);
  assert.equal(plain.heading, `Largest displacement: ${printed(d.value)} mm`);
});

test("a planned question of a displacement, a force or the modulus is never answered by the verdict", () => {
  const fields = fixture("studio-bending"); // a result with a verdict and no reading at a nose (solved before it)
  const stat = answerStat(fields, printed)!;
  assert.ok(stat, "this result has a verdict, which answered every question before");
  const moved = plannedAnswer("what is its largest deflection?", fields, printed);
  assert.equal(moved.heading, `Largest displacement: ${printed(fields.summary.max_displacement.value)} mm`);
  assert.match(moved.more[0], /^At node \d+ \(.+\) mm, along z: −/);
  assert.match(plannedAnswer("what is the reaction force?", fields, printed).heading, /^Reaction: /);
  const modulus = plannedAnswer("what is the modulus?", fields, printed);
  assert.deepEqual([modulus.state, modulus.heading], ["failed", "No modulus in this result"]);
  // a question of failure, or one no reader takes, keeps the verdict beside its number, as before
  assert.equal(plannedAnswer("does the laminate fail?", fields, printed).heading, statHeading(stat));
});

test("with no verdict and no reading of the question, a planned answer says there is none", () => {
  const fields = fixture("studio-bending"); // as a result with no strength gives it: no verdict to read
  Object.assign(fields.summary, { verdict: null, earliest: null, fpf: {}, fpf_gauge: {}, earliest_gauge: null });
  assert.equal(answerStat(fields, printed), null);
  assert.deepEqual(plannedAnswer("which ply carries the most load?", fields, printed),
    { state: "failed", heading: "No answer to read in this result", more: [], note: null });
});
