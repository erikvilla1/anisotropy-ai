import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { shown, type RepairAnswer, type SliceReport } from "../lib/repair";
import { bandEdges, bondValues, peakPart, repairFrame } from "../lib/repair-model";
import { fieldBand, fieldPeak, fieldTicks, fieldWords, ofPlies, repairField, resultGap, RESULTS, type Result } from "../lib/repair-field";

// What the patch repair's model colours (ADR-0158 amendment 1), against the solver's own report.
const read = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/repair/${name}.json`, import.meta.url), "utf8"));
const CASES = (["example", "external"] as const).map((kind) => {
  const { report, views, repair } = read(`${kind}-answer`) as RepairAnswer, slice = read(`${kind}-solve`).report as SliceReport;
  return { report, slice, frame: repairFrame(report, views, repair), solved: bondValues(report, views, slice)!, hand: bondValues(report, views, null)! };
});
const peakOf = (c: (typeof CASES)[number], result: Result) => fieldPeak(c.report, c.solved, c.slice, c.frame, result, ofPlies(result) ? null : peakPart(c.report, c.solved, c.slice, result));

test("every value drawn is one the solver sent, and the scale runs from the lowest of them to the highest", () => {
  for (const c of CASES) for (const result of RESULTS) {
    const field = repairField(c.report, c.solved, c.frame, result)!, all = field.blocks.flatMap((b) => b.values ?? []);
    assert.equal(field.low, Math.min(...all)); assert.equal(field.high, Math.max(...all));
    for (const block of field.blocks) {
      const name = c.report.regions[block.region].name, part = c.slice.elements!.parts.find((p) => p.name === name)!, ply = c.slice.plies.find((p) => p.name === name)?.along;
      const sent = result === "load" ? part.along : result === "peel" ? part.through : result === "shear" ? part.shear.map(Math.abs) : null;
      if (sent) assert.deepEqual(block.values, sent);
      else if (ply) block.values!.forEach((v, i) => assert.equal(v, result === "fibres" ? ply.stress[i % part.columns] : 100 * ply.used![i % part.columns]));
      else assert.equal(block.values, null, `${name} is no ply`);
    }
  }
});

test("each ply's most strength used along the cut is the one its strength ratio in the report states", () => {
  for (const c of CASES) {
    let most = 0;
    for (const ply of c.slice.plies) { const top = Math.max(...ply.along!.used!); most = Math.max(most, top); assert.ok(Math.abs(top * ply.strength_ratio! - 1) < 1e-5, ply.name); }
    const peak = peakOf(c, "used")!;
    assert.equal(peak.value, 100 * most);
    assert.equal(c.report.regions[peak.part.region].name, c.slice.first_ply!.name);
    assert.equal(peak.words, `Most strength used, ${shown(peak.value)} %`);
  }
});

test("by hand the bond alone is coloured, each point's own band on its adhesive, and the other results say what they need", () => {
  for (const { report, hand, frame } of CASES) {
    const field = repairField(report, hand, frame, "shear")!;
    assert.ok(field.blocks.every((b) => report.regions[b.region].kind === "adhesive" && !b.solved));
    for (const line of hand.lines) {
      const block = field.blocks.find((b) => b.region === line.region)!, g = report.regions[line.region];
      assert.deepEqual(block.values, line.shear.map(Math.abs)); assert.deepEqual(block.r, bandEdges(line.r, g.r0, Math.min(g.r1, frame.a)));
    }
    assert.deepEqual(RESULTS.map((r) => resultGap(r, hand) === null), [true, false, false, false, false]);
    assert.match(resultGap("peel", hand)!, /solve the slice/);
  }
});

test("a slice solved before its plies were kept asks to be solved again, and one with no strengths has no strength used", () => {
  const { report, slice, frame, solved } = CASES[0];
  const old = { ...solved, plies: [], elements: null };
  assert.match(resultGap("load", old)!, /solve it again/);
  assert.equal(resultGap("shear", old), null);
  assert.ok(repairField(report, old, frame, "shear")!.blocks.every((b) => !b.solved), "its bond is drawn by its points");
  assert.match(resultGap("used", { ...solved, plies: solved.plies.map((p) => ({ ...p, used: null })) })!, /no strengths/);
  assert.match(fieldWords(report, old, slice, repairField(report, old, frame, "shear"), frame, "shear").note[0], /^Solve the slice again/);
  assert.equal(resultGap("shear", null) !== null, true);
});

test("the result can be left on the bond only, and its scale is then the bond's", () => {
  const { report, solved, slice, frame } = CASES[0], field = repairField(report, solved, frame, "shear", true)!;
  for (const b of field.blocks) assert.equal(b.values !== null, report.regions[b.region].kind === "adhesive");
  assert.equal(field.high, Math.max(...slice.elements!.parts.filter((p) => report.regions.find((g) => g.name === p.name)!.kind === "adhesive").flatMap((p) => p.shear.map(Math.abs))));
});

test("the legend numbers the edges of twelve even bands, and says a mean is lower than one element", () => {
  const c = CASES[0], field = repairField(c.report, c.solved, c.frame, "shear")!, ticks = fieldTicks(field);
  assert.equal(ticks.length, 13);
  assert.equal(ticks[0], shown(field.high, 3)); assert.equal(ticks[12], shown(Math.abs(field.low) < 5e-4 * field.high ? 0 : field.low, 3));
  assert.equal(fieldBand(field.high, field), 11); assert.equal(fieldBand(field.low, field), 0);
  assert.equal(fieldBand(field.low + (field.high - field.low) * 0.5001, field), 6);
  const words = fieldWords(c.report, c.solved, c.slice, field, c.frame, "shear");
  assert.equal(words.title, "Shear stress, MPa"); assert.equal(words.from, "100 N/mm, solved slice");
  assert.ok(words.note.includes(`The label is a mean over 0.1 mm of bond. A single element reads up to ${shown(field.high, 3)}.`));
  assert.equal(words.note.at(-1), "Thickness drawn 16 times.");
  assert.equal(fieldWords(c.report, c.hand, null, repairField(c.report, c.hand, c.frame, "shear"), { ...c.frame, k: 1 }, "shear").note.at(-1), "True thickness.");
});

test("each result's largest is marked at its own element or station, on the cut", () => {
  for (const c of CASES) for (const result of RESULTS) {
    const peak = peakOf(c, result)!, g = c.report.regions[peak.part.region];
    assert.ok(peak.at[1] === 0 && peak.at[0] >= g.r0 - 1e-9 && peak.at[0] <= g.r1 + 1e-9 && peak.at[2] >= g.z0 * c.frame.k - 1e-9 && peak.at[2] <= g.z1 * c.frame.k + 1e-9);
    if (ofPlies(result)) { const field = repairField(c.report, c.solved, c.frame, result)!; assert.equal(Math.abs(peak.value), Math.max(Math.abs(field.low), Math.abs(field.high))); }
    else assert.equal(peak.value, (result === "peel" ? c.slice.bond.peak_peel : c.slice.bond.peak_shear).value);
  }
});
