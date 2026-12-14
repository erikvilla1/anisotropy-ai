import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartSolve, type PartResult } from "../lib/studio-api";
import { niceTicks, readSizeStudy, rulesWords, studyAsk, studyChart, studyRows, studyValues, studyWords, valueWords } from "../lib/part-size-study";
import { readField } from "../lib/part-field";

// A study of a size (ADR-0224) on the API's own answer: the design library's flat wing rib, its lightening holes studied from 20 to 40 mm
// (tests/fixtures/part-page/rib-study.json, written by scripts/make-part-page-fixtures.py --study from a running API). Every number the
// page words is the study's own.
const RIB = JSON.parse(readFileSync("tests/fixtures/part-page/rib-study.json", "utf8"));
const result = readPartSolve(RIB.polls.at(-1)).result as PartResult;
const raw = result.size_study as { best: number; shown: number; samples: { value: number; numbers: Record<string, number> }[] };
const study = readSizeStudy(result.size_study)!;

test("the study is read whole: the size, its unit, the rules, the pick and every sample with its numbers", () => {
  assert.ok(study);
  assert.equal(study.size, "hole_d_mm");
  assert.equal(study.unit, "mm");
  assert.deepEqual(study.values, [20, 24, 28, 32, 36, 40]);
  assert.deepEqual(study.rules, { least_strength_ratio: 1, least_buckling_factor: 1, least_web_mm: 5 });
  assert.equal(study.best, raw.best);
  assert.equal(study.shown, raw.shown);
  assert.equal(study.samples[3].numbers?.mass_g, raw.samples[3].numbers.mass_g);
  assert.deepEqual(study.samples[3].numbers?.web_between, ["lightening.3", "edge"]);
  // the answer whole is the shown sample's: its mesh is that sample's
  assert.equal(result.mesh.elements, raw.samples[raw.shown].numbers.elements);
});

test("a study that does not read whole is not read in part", () => {
  assert.equal(readSizeStudy(undefined), null);
  assert.equal(readSizeStudy({ ...RIB.polls.at(-1).result.size_study, what: "total_thickness" }), null);
  assert.equal(readSizeStudy({ ...RIB.polls.at(-1).result.size_study, best: 9 }), null);
  const unsolved = structuredClone(RIB.polls.at(-1).result.size_study);
  unsolved.samples[unsolved.shown].solved = false;
  assert.equal(readSizeStudy(unsolved), null);
  const noNumbers = structuredClone(RIB.polls.at(-1).result.size_study);
  noNumbers.samples[0].numbers = null;
  assert.equal(readSizeStudy(noNumbers), null);
});

test("the rows word each sample's numbers as the study answered them, the rule a sample fails in the study's own words", () => {
  const rows = studyRows(study);
  assert.deepEqual(rows.map((r) => r.result), ["pass", "pass", "pass", "pass", "fail", "fail"]);
  assert.deepEqual(rows.map((r) => r.value), ["20 mm", "24 mm", "28 mm", "32 mm", "36 mm", "40 mm"]);
  assert.equal(rows[3].mass, String(Number(raw.samples[3].numbers.mass_g.toPrecision(4))));
  assert.equal(rows[3].best, true);
  assert.equal(rows[4].words, "Web 4.409 mm, under 5 mm");
  assert.equal(rows.filter((r) => r.field).length, 6);
  assert.equal(rulesWords(study.rules), "Each size must reach a strength ratio of at least 1, a buckling factor of at least 1 and at least 5 mm of web round its holes.");
  assert.equal(rulesWords({}), "No rule was stated: every size solved passes.");
  const words = studyWords(study);
  assert.equal(words.counts, "6 sizes, 6 solved, 4 pass");
  assert.equal(words.pick, `Lightest that passes: 32 mm, ${Number(raw.samples[3].numbers.mass_g.toPrecision(4))} g`);
  assert.equal(words.answerAt, "The answer above is at 32 mm, the lightest that passes.");
});

test("a sample not drawn says why, and a study with no pass says so", () => {
  const changed = structuredClone(RIB.polls.at(-1).result.size_study);
  changed.samples[5] = { value: 40, drawn: false, solved: false, problem: "The holes lightening.2 and lightening.3 would meet", numbers: null,
    passes: null, fails: [], unjudged: [], field: null };
  for (const s of changed.samples.slice(0, 5)) s.passes = false;
  changed.best = null;
  const none = readSizeStudy(changed)!;
  const rows = studyRows(none);
  assert.equal(rows[5].result, "not drawn");
  assert.equal(rows[5].words, "Not drawn: The holes lightening.2 and lightening.3 would meet");
  assert.equal(rows[5].mass, "–");
  assert.equal(studyWords(none).pick, "No size passes the rules");
  assert.equal(studyWords(none).answerAt, "The answer above is at 32 mm, the first size solved.");
  const chart = studyChart(none)!;
  assert.equal(chart.points[5].y, null); // on the baseline, a cross
});

test("the values asked run from the first to the last a step apart, both ends kept, at most ten", () => {
  assert.deepEqual(studyValues(20, 40, 4), { values: [20, 24, 28, 32, 36, 40] });
  assert.deepEqual(studyValues(20, 30, 4), { values: [20, 24, 28, 30] });
  assert.deepEqual(studyValues(0.1, 0.3, 0.1), { values: [0.1, 0.2, 0.3] });
  assert.deepEqual(studyValues(20, 40, 1), { problem: "That is 21 values; a study solves at most 10. Take a larger step." });
  assert.deepEqual(studyValues(40, 20, 4), { problem: "The last value is larger than the first." });
  assert.deepEqual(studyValues(20, 40, 0), { problem: "The step is a number above 0." });
  assert.deepEqual(studyValues(Number.NaN, 40, 4), { problem: "Give the first value, the last and the step as numbers." });
});

test("the ask carries the design's description, the size, the values and only the rules stated", () => {
  assert.deepEqual(studyAsk(RIB.sweep.description, "hole_d_mm", [20, 24, 28, 32, 36, 40], { least_strength_ratio: 1, least_buckling_factor: 1, least_web_mm: 5 }), RIB.sweep);
  assert.deepEqual(studyAsk({ schema: "x" }, "hole_d_mm", [1, 2], { least_strength_ratio: 0 }), { what: "size", size: "hole_d_mm", description: { schema: "x" }, values: [1, 2] });
});

test("the chart sets each sample by its value and mass on round ticks, and a sample's field says its size", () => {
  const chart = studyChart(study)!;
  assert.deepEqual(chart.points.map((p) => p.x), [0, 0.2, 0.4, 0.6, 0.8, 1]);
  const masses = raw.samples.map((s) => s.numbers.mass_g);
  for (const [i, p] of chart.points.entries()) assert.ok(Math.abs(p.y! - (masses[i] - chart.low) / (chart.high - chart.low)) < 1e-12);
  assert.ok(chart.low <= Math.min(...masses) && chart.high >= Math.max(...masses));
  assert.deepEqual(niceTicks(28.32, 34.86).ticks, [28, 30, 32, 34, 36]);
  assert.deepEqual(niceTicks(1, 1), { ticks: [1, 1.2], low: 1, high: 1.2 });
  const field = readField(RIB.fields["4"]);
  assert.deepEqual(field.shows, { swept: "size", size: "hole_d_mm", value: 32, unit: "mm" });
  assert.equal(field.elements.length / 4, raw.samples[3].numbers.elements);
  assert.equal(valueWords(32, "mm"), "32 mm");
  assert.equal(valueWords(15, "degrees"), "15°");
  assert.equal(valueWords(12, "percent"), "12 %");
});
