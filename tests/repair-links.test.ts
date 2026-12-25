import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { shown, type RepairAnswer, type SliceReport } from "../lib/repair";
import { bondValues, peakPart, repairFrame } from "../lib/repair-model";
import { byElement, ofPlies, repairField, RESULTS } from "../lib/repair-field";
import { cellPart, firstPly, hoverWords, linkedRows, nearestPoint, partPlace, plyRows, pointR, pointWords, repairMarks } from "../lib/repair-links";

const read = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/repair/${name}.json`, import.meta.url), "utf8"));
const CASES = (["example", "external"] as const).map((kind) => {
  const answer = read(`${kind}-answer`) as RepairAnswer, slice = read(`${kind}-solve`).report as SliceReport, { report, views, repair } = answer;
  return { kind, report, slice, frame: repairFrame(report, views, repair), solved: bondValues(report, views, slice)!, hand: bondValues(report, views, null)! };
});

test("the pointer on the graph finds the nearest solved point and never a value between two", () => {
  for (const { solved, hand } of CASES) for (const values of [solved, hand]) {
    const all = values.lines.flatMap((l) => l.r.map((r, k) => ({ r, shear: l.shear[k] }))), far = Math.max(...all.map((p) => p.r));
    for (let i = 0; i <= 200; i++) {
      const r = (far * i) / 200, part = nearestPoint(values, r, "shear")!, line = values.lines.find((l) => l.region === part.region)!;
      const gap = Math.min(...all.map((p) => Math.abs(p.r - r)));
      assert.ok(Math.abs(Math.abs(line.r[part.point!] - r) - gap) < 1e-9, "the point is the nearest one");
      assert.ok(all.some((p) => p.r === line.r[part.point!] && p.shear === line.shear[part.point!]), "its value is a solved one");
    }
  }
});

test("where two steps meet at one distance, the larger stress of the two is the one found, and a face's single value is not a point of the bond", () => {
  const values = { source: "hand" as const, load: 1, lines: [{ region: 0, r: [0, 5], shear: [1, 2], peel: null }, { region: 1, r: [5, 9], shear: [-7, 1], peel: null }, { region: 2, r: [5], shear: [99], peel: null }], plies: [], elements: null };
  assert.deepEqual(nearestPoint(values, 5.1, "shear"), { region: 1, point: 0 });
  assert.equal(nearestPoint(values, 5, "peel"), null); // no peel by hand
  assert.equal(nearestPoint(null, 5, "shear"), null);
});

test("the graph and the model name one solved point with the same value and the same distance", () => {
  for (const { report, solved, slice } of CASES) for (const key of ["shear", "peel"] as const) {
    const part = peakPart(report, solved, slice, key)!, words = hoverWords(report, solved, part, key), point = pointWords(report, solved, part, key)!;
    assert.ok(words.head.endsWith(point.value) && words.note!.startsWith(point.from));
    assert.equal(pointR(solved, nearestPoint(solved, pointR(solved, part)!, key)), pointR(solved, part));
  }
});

test("an element of the cut names its own value and the solved point of its station, the one the graph marks", () => {
  for (const { report, solved, slice, frame } of CASES) for (const key of RESULTS) {
    const field = repairField(report, solved, frame, key)!;
    for (const block of field.blocks) for (const cell of [0, Math.floor((block.values?.length ?? 1) / 2), (block.values?.length ?? 1) - 1]) {
      const part = cellPart(solved, field, block.region, cell), words = hoverWords(report, solved, part, key, field), point = pointWords(report, solved, part, key);
      if (!block.values) { assert.ok(!/\d (MPa|%)$/.test(words.head) || !!point); continue; }
      assert.ok(words.head.endsWith(`${shown(block.values[cell])} ${field.unit}`), words.head);
      if (!byElement(key)) assert.equal(point!.value, `${shown(block.values[cell])} ${field.unit}`, "a station has one value through its ply, on the model and on the graph");
      else if (point && block.z.length > 2) assert.ok(words.note!.endsWith(`mean through it ${point.value}`));
      if (ofPlies(key) && point) assert.deepEqual(nearestPoint(solved, pointR(solved, part)!, key, block.region), { region: block.region, point: part.point });
    }
  }
});

test("every label on the model is a value or a condition of the report", () => {
  for (const { report, solved, hand, slice, frame } of CASES) {
    const marks = repairMarks(report, solved, slice, frame, "shear", null), head = (id: string) => marks.labels.find((l) => l.id === id)!.head;
    assert.ok(head("peak").includes(shown(Math.abs(slice.bond.peak_shear.value))));
    assert.ok(repairMarks(report, solved, slice, frame, "peel", null).labels[0].head.includes(shown(slice.bond.peak_peel.value)));
    assert.ok(head("ply").includes(shown(slice.first_ply!.load)));
    assert.ok(head("load").startsWith(shown(slice.load)));
    assert.equal(head("held"), "Held flat below");
    // the hand calculation has no support and checks no ply
    assert.deepEqual(repairMarks(report, hand, null, frame, "shear", null).labels.map((l) => l.id), ["peak", "load"]);
    assert.ok(marks.held.every(([x, y, z]) => Math.abs(x) <= frame.a && y === 0 && z === 0));
    assert.ok(marks.arrows.every(({ at: [x, y] }) => Math.abs(x) === frame.a && y > 0 && y < frame.b), "the load stands on the ends that are drawn, behind the cut");
  }
});

test("a pull points away from the panel at both ends, a push into it, a gripped strip says so, and no load draws no arrow", () => {
  const { report, solved, slice, frame } = CASES[0];
  const ways = (load: number) => repairMarks(report, { ...solved, load }, slice, frame, "shear", null).arrows.map((a) => Math.sign(a.at[0]) * a.way[0]);
  assert.ok(ways(100).length === 6 && ways(100).every((w) => w === 1) && ways(-100).every((w) => w === -1));
  const gripped = repairMarks(report, solved, { ...slice, model: { ...slice.model, hold: "ends" } }, frame, "shear", null);
  assert.equal(gripped.labels.find((l) => l.id === "held")!.head, "Gripped at its ends");
  const { load: _, ...lap } = report.lap;
  assert.deepEqual(repairMarks({ ...report, lap }, null, null, frame, "shear", null), { labels: [], arrows: [], held: [], picked: null, keep: [] });
});

test("the list has every ply once, from the top down, with its own angle and reach", () => {
  for (const { report } of CASES) {
    const { repair, laminate } = plyRows(report), rows = [...repair, ...laminate];
    assert.deepEqual(rows.map((r) => r.region).sort((a, b) => a - b), report.regions.flatMap((g, i) => (g.kind === "adhesive" ? [] : [i])));
    for (const list of [repair, laminate]) for (let i = 1; i < list.length; i++) assert.ok(report.regions[list[i - 1].region].z0 > report.regions[list[i].region].z0);
    for (const row of rows) { assert.equal(row.angle, report.regions[row.region].angle); assert.ok(row.from >= 0 && row.from < row.to && row.to <= 1); }
  }
  assert.deepEqual(plyRows(CASES[0].report).repair.map((r) => r.name), ["Cover 1", "Patch 4", "Patch 3", "Patch 2", "Patch 1"]);
});

test("each row of the answer that stands for a place on the model has it, the hand calculation's own row beside a slice has none", () => {
  for (const { report, solved, hand, slice, frame } of CASES) {
    const rows = linkedRows(report, solved, slice, frame);
    assert.deepEqual(rows.map((r) => [r.is, r.part !== null]), [["Largest shear, solved slice", true], ["Largest peel, solved slice", true], ["First ply at a strength", true], ["Largest shear, by hand", false]]);
    assert.equal(report.regions[rows[2].part!.region].name, slice.first_ply!.name);
    assert.deepEqual(linkedRows(report, hand, null, frame).map((r) => [r.is, r.part !== null]), [["Largest shear, by hand", true], ["Where", false]]);
    const at = firstPly(report, slice, frame)!.at;
    assert.ok(Math.abs(at[0] - slice.first_ply!.r!) < 0.5 && at[1] === 0);
    rows.forEach((r) => { if (r.part) assert.equal(partPlace(report, frame, solved, r.part)![1], 0); });
  }
  const none = linkedRows(CASES[0].report, CASES[0].solved, { ...CASES[0].slice, first_ply: null }, CASES[0].frame);
  assert.equal(none.some((r) => r.is.includes("ply")), false);
});
