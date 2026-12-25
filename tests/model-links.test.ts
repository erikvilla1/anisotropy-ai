import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { columnPlace, columnWords, jointMarks, largestColumn, nearestColumn, nearestOn } from "../lib/joint-links";
import { placing, readSolidView, thicknessDrawn } from "../lib/joint-solid";
import type { JointCheck } from "../lib/joint";
import { loadPlace, partMarks } from "../lib/part-links";
import type { PartDrawing, PartResult } from "../lib/studio-api";
import { lowestAt, stationSaid, wingHover, wingMarks, wingSpot } from "../lib/wing-links";
import type { WingAnswer } from "../lib/wing";

/** The joint's, the wing's and the part's numbers and their places on the model (ADR-0227 amendment 4): every value shown is one the answer
 * holds, at a place the answer holds, and none is made between two of them. */
const read = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}`, "utf-8"));

for (const name of ["held-check", "double-check"]) {
  const check = read(`joint/${name}.json`) as JointCheck, report = check.report;
  const view = readSolidView(report.view);
  test(`the joint's pointer finds a solved column of bricks, the same from the graph and the model (${name})`, () => {
    assert.ok(report.solid && view);
    const along = report.solid.along;
    for (const p of along) assert.equal(nearestColumn(report, p.x), p, "a solved place finds itself");
    const [a, b] = [along[0], along[1]];
    assert.equal(nearestColumn(report, a.x + 0.4 * (b.x - a.x)), a);
    assert.equal(nearestColumn(report, a.x + 0.6 * (b.x - a.x)), b);
    assert.match(columnWords(report, a).head, /^Shear \d/);
    const place = placing(view, "apart"), k = thicknessDrawn(view);
    for (const p of along) {
      const at = columnPlace(view, place, k, p.x);
      assert.ok(at, `the bond is drawn at ${p.x}`);
      assert.equal(at[0], p.x);
    }
    assert.equal(columnPlace(view, place, k, -1e6), null, "off the bond there is no place");
  });
  test(`the joint's labels are the report's own numbers (${name})`, () => {
    assert.ok(report.solid && view);
    const most = largestColumn(report, "shear")!;
    assert.equal(Math.abs(most.shear), Math.max(...report.solid.along.map((p) => Math.abs(p.shear))));
    assert.equal(largestColumn(report, "axial"), null, "the report gives no mean of it, so nothing is marked");
    const marks = jointMarks(view, report, placing(view, "whole"), thicknessDrawn(view), "shear", { load: true, supports: true }, { x: most.x });
    assert.deepEqual(marks.labels.map((l) => l.id), ["peak", "load", "held"]);
    assert.ok(marks.picked);
    assert.deepEqual(jointMarks(view, report, placing(view, "whole"), 1, "materials", { load: false, supports: false }, null).labels, []);
  });
}

test("of two points as near, the one with the larger value is found", () => {
  assert.deepEqual(nearestOn([{ x: 0, v: 1 }, { x: 2, v: -3 }], 1, (p) => p.v), { x: 2, v: -3 });
  assert.equal(nearestOn([], 1, () => 0), null);
});

test("a station of the wing says the same margin on the graph and on the model, as the engine gave it", () => {
  const { report, views } = read("wing/example-answer.json") as WingAnswer;
  views.stations.forEach((_, station) => {
    const low = lowestAt(views, 5, station);
    const held = Object.values(views.cases[5].margins).map((m) => m[station]).filter((m): m is number => m !== null);
    assert.equal(low?.margin ?? null, held.length ? Math.min(...held) : null);
    const words = wingHover(report, views, 5, { kind: "station", station });
    if (low) assert.ok(stationSaid(report, views, 5, station).includes(words!.head.replace("Margin ", "")));
    assert.equal(wingSpot(views, null, { kind: "station", station })![1], views.stations[station]);
  });
  assert.equal(wingHover(report, views, 5, { kind: "rib", index: 1 }), null);
  const c = report.cases[5], marks = wingMarks(report, views, null, 5, null, null);
  assert.equal(marks.labels.find((l) => l.id === "peak")?.head, "Lowest margin +0.061");
  assert.equal(marks.labels.find((l) => l.id === "load")?.head, `Case ${c.number}`);
  assert.ok(marks.arrows.every((a) => a.way[2] === 1), "a case that lifts the tip is drawn lifting");
  assert.ok(wingMarks(report, views, null, 7, null, null).arrows.every((a) => a.way[2] === -1), "and one that presses it down, pressing");
});

test("a part's supports and loads are labelled where the result or the drawing has them", () => {
  const drawing: PartDrawing = { walls: [{ id: "W1", positions: [0, 0, 0, 10, 0, 0, 10, 10, 0, 0, 10, 0, 5, 5, 0], triangles: [] }], edges: [{ wall: "W1", edge: "E2", points: [10, 0, 0, 10, 10, 0] }], triangles: 0, size_mm: 10, complete: true };
  assert.deepEqual(loadPlace({ id: "L1", is: "edge force", on: [{ wall: "W1", edge: "E2" }] }, drawing), [10, 5, 0]);
  assert.deepEqual(loadPlace({ id: "L2", is: "pressure", on: ["W1"], pressure_kPa: 2 }, drawing), [5, 5, 0]);
  assert.equal(loadPlace({ id: "L3", is: "pressure", on: ["W9"] }, drawing), null);
  const result = { loads: [{ id: "L1", force_N: [2, 0, 0] }, { id: "L2", force_N: [0, 0, 0.2] }], supports: [{ id: "S1", holds: "clamped", force_N: [-2, 0, 0], moment_N_mm: [0, 0, 0], about_mm: [0, 5, 0] }] } as unknown as PartResult;
  const setup = { schema: "", regions: [], supports: [], loads: [{ id: "L1", is: "edge force", on: [{ wall: "W1", edge: "E2" }], force_N: [2, 0, 0] }, { id: "L2", is: "pressure", on: ["W1"], pressure_kPa: 2 }] };
  const marks = partMarks(result, setup, drawing, { spot: { at: [1, 1, 0], words: "Fails first" }, peak: null, mark: null }, { loads: true, supports: true });
  assert.deepEqual(marks.labels.map((l) => l.id), ["first", "load L1", "load L2", "held S1"]);
  assert.equal(marks.arrows.length, 1, "a pressure has no one direction to draw");
  assert.equal(marks.labels[3].note, "carries 2 N");
  assert.match(marks.labels[2].head, /^L2: Pressure 2 kPa/);
  assert.deepEqual(partMarks(result, setup, drawing, { spot: null, peak: null, mark: null }, { loads: false, supports: false }).labels, []);
});
