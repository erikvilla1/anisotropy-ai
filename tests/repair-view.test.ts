import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { goesWithLoad, loadSpan, withValue, type RepairAnswer, type RepairRegion, type SliceReport } from "../lib/repair";
import { bondValues, repairFrame } from "../lib/repair-model";
import { partPlace, repairMarks } from "../lib/repair-links";
import { cutAt, cutSpan, cutWords, isWhole, liftsOf } from "../lib/repair-view";
import { readRepairShapeMap, repairSketch, setAgain, stepChange, stepSpan } from "../lib/cad-repair";

const read = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/${name}.json`, import.meta.url), "utf8"));
const CASES = (["example", "external"] as const).map((kind) => {
  const answer = read(`repair/${kind}-answer`) as RepairAnswer, slice = read(`repair/${kind}-solve`).report as SliceReport, { report, views, repair } = answer;
  return { kind, report, repair, slice, frame: repairFrame(report, views, repair), solved: bondValues(report, views, slice)! };
});

test("pulled apart, the laminate stays, every other part goes up in the order the parts are stacked, and a step's adhesive goes as one", () => {
  for (const { report, frame } of CASES) {
    const up = liftsOf(report, frame), edge = Math.max(...report.regions.filter((g) => g.kind !== "parent").map((g) => g.r1));
    report.regions.forEach((g, i) => assert.equal(up[i] === 0, g.kind === "parent", g.name));
    const gaps = report.regions.flatMap((g, i) => report.regions.map((h, j) => [g, h, up[j] - up[i]] as const));
    for (const [g, h, gap] of gaps) {
      if (g.kind !== "adhesive" && h.kind !== "adhesive" && h.kind !== "parent" && h.z0 > g.z0) assert.ok(gap > 0, `${h.name} goes above ${g.name}`);
      if (g.kind === "adhesive" && h.kind === "adhesive" && g.step === h.step) assert.equal(gap, 0);
      if (g.kind === "adhesive" && h.kind === "patch" && h.step === g.step && h.z0 >= g.z1 - 1e-9) assert.ok(gap > 0, "a ply goes above the adhesive under it");
    }
    assert.ok(Math.max(...up) <= 1.6 * edge + 1e-9);
  }
  // a repair of many plies stays within a view
  const { report, frame } = CASES[1], g = report.regions[report.regions.length - 1];
  const many = { ...report, regions: [...report.regions, ...Array.from({ length: 60 }, (_, k): RepairRegion => ({ ...g, name: `Patch ply ${k + 9}`, z0: g.z1 + k, z1: g.z1 + k + 1 }))] };
  assert.ok(Math.max(...liftsOf(many, frame)) <= 1.6 * Math.max(...many.regions.filter((r) => r.kind !== "parent").map((r) => r.r1)) + 1e-9);
});

test("the cut's slider stands exactly on the solved middle, and at its end nothing is cut", () => {
  const { report, frame } = CASES[0], { min, max, step } = cutSpan(frame);
  assert.equal(cutAt(frame, 1e-9), 0);
  assert.ok(Number.isInteger(Math.round(-min / step)) && Math.abs(-min / step - Math.round(-min / step)) < 1e-9, "the middle is a place of the slider");
  assert.ok(isWhole(frame, cutAt(frame, min)) && !isWhole(frame, cutAt(frame, min + step)) && !isWhole(frame, cutAt(frame, max)));
  assert.equal(cutWords(report, frame, 0, true), "Middle, solved here");
  assert.equal(cutWords(report, frame, 0, false), "Through the middle");
  assert.equal(cutWords(report, frame, cutAt(frame, 30), true), "30 mm off the middle");
  assert.equal(cutWords(report, frame, cutAt(frame, min), true), "Whole panel");
});

test("off the middle nothing solved is marked, and a part's place is on the cut or nowhere", () => {
  for (const { report, slice, frame, solved } of CASES) {
    const at = repairMarks(report, solved, slice, frame, "shear", null, 0), off = repairMarks(report, solved, slice, frame, "shear", null, 30);
    assert.ok(at.labels.some((l) => l.id === "peak" && l.part !== undefined), "the peak goes with its part");
    assert.ok(!off.labels.some((l) => l.id === "peak" || l.id === "ply"));
    report.regions.forEach((g, region) => {
      const place = partPlace(report, frame, solved, { region, point: null }, 0.45 * frame.b);
      if (place) assert.equal(place[1], 0.45 * frame.b); else assert.ok(g.r1 <= 0.45 * frame.b);
      assert.equal(partPlace(report, frame, solved, { region, point: 0 }, 30), null);
    });
  }
});

test("a slice goes with its load only where the load alone changed, a pull stays a pull, and the panel is held flat", () => {
  for (const { repair, slice } of CASES) {
    assert.ok(goesWithLoad(repair, slice, withValue(repair, "applied.load", 200)));
    assert.ok(!goesWithLoad(repair, slice, withValue(repair, "applied.load", -100)));
    assert.ok(!goesWithLoad(repair, slice, withValue(repair, "applied.load", 0)));
    assert.ok(!goesWithLoad(repair, slice, withValue(repair, "applied.load", undefined)));
    assert.ok(!goesWithLoad(repair, slice, withValue(withValue(repair, "applied.load", 200), "adhesive.thickness", 0.2)));
    assert.ok(!goesWithLoad(repair, { ...slice, model: { ...slice.model, hold: "ends" } }, withValue(repair, "applied.load", 200)));
  }
});

test("the load's slider reaches past the load by hand at which the adhesive yields, and holds its span while it is moved", () => {
  const span = loadSpan(100, 237.1);
  assert.deepEqual(span, { max: 300, step: 5 });
  for (const load of [5, 150, 300]) assert.equal(loadSpan(load, 237.1, span), span);
  assert.ok(loadSpan(400, 237.1, span).max >= 800, "a load typed past it moves it");
  for (const load of [0.02, 7, 1234, -90]) { const s = loadSpan(load, null); assert.ok(s.max >= 2 * Math.abs(load) && s.max <= 5 * Math.abs(load) && s.max / s.step >= 50 && s.max / s.step <= 100 && Math.abs(s.max / s.step - Math.round(s.max / s.step)) < 1e-9, `${load}: ${s.max} by ${s.step}`); }
});

test("the step length's slider stops where the repair would leave the panel, and a value slid to takes the place of the last", () => {
  const map = readRepairShapeMap(read("cad/repair").reads[0].shape), sketch = repairSketch(map)!, span = stepSpan(map, sketch)!;
  assert.equal(span.value, 12.5); assert.equal(span.step, 0.5);
  const reach = Math.max(sketch.steps[0].radius, sketch.cover!.radius) + (sketch.steps.length - 1) * (span.max - span.value);
  assert.ok(reach <= Math.min(sketch.length, sketch.width) / 2 + 1e-9 && span.max > 20);
  assert.equal(stepSpan(map, { ...sketch, steps: sketch.steps.slice(0, 1) }), null);
  const other = { action: "set", size: "damage", value: 30 } as const;
  assert.deepEqual(setAgain([other, stepChange(14, 0.5)], stepChange(16, 0.5)), [other, stepChange(16, 0.5)]);
  assert.deepEqual(setAgain([stepChange(14, 0.5), other], stepChange(16, 0.5)), [stepChange(14, 0.5), other, stepChange(16, 0.5)]);
});
