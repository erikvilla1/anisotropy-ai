import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { StudioError } from "../lib/studio-api";
import {
  countOf, countValue, readRepairShapeMap, readRepairShapePreview, repairApplicable, repairSendHeld, repairSketch, repairWords, sizeOf, thicknessScale, typedAngles,
  typedChange, typedCount, workedRows,
} from "../lib/cad-repair";
import { repairCadAnswer, repairCadExamples, repairSizesNamed, routeRepairCadAsk } from "../lib/cad-repair-chat";

// The patch repair on the CAD page (ADR-0157): the repair's shape map and its previews as the API answered them (tests/fixtures/cad/repair.json,
// written from a running API by scripts/make-repair-cad-fixtures.ts), what the page shows of them, and what it sends.

type Fixture = { reads: { repair: unknown; shape: unknown }[]; previews: { name: string; answer: unknown }[] };
const FIXTURE: Fixture = JSON.parse(readFileSync(new URL("./fixtures/cad/repair.json", import.meta.url), "utf8"));
const flush = readRepairShapeMap(FIXTURE.reads[0].shape);
const external = readRepairShapeMap(FIXTURE.reads[1].shape);
const preview = (name: string) => readRepairShapePreview(FIXTURE.previews.find((p) => p.name === name)!.answer);

test("the flush example reads with its sizes, its counts, its steps one by one and what the engine works out, in the API's own numbers", () => {
  assert.equal(flush.kind, "flush");
  assert.equal(flush.units.length, "mm");
  assert.deepEqual(flush.sizes.map((s) => [s.key, s.value]), [["panel_length", 300], ["panel_width", 200], ["damage", 25], ["step_length", 12.5], ["cover_overlap", 12.5], ["bondline", 0.1]]);
  assert.equal(countValue(countOf(flush, "steps")), 4);
  assert.equal(countValue(countOf(flush, "plies_per_step")), 1); // "one unless said", as a repair file reads it
  assert.deepEqual(flush.steps.map((s) => [s.step, s.radius, s.cuts]), [[1, 50, [8]], [2, 37.5, [7]], [3, 25, [6]], [4, 12.5, [5]]]);
  assert.equal(repairWords(flush), "Flush: 4 steps of 12.5 mm round a 25 mm cut, 4 plies deep; 125 mm across with the cover plies; in a 300 × 200 mm panel.");
  assert.equal(external.kind, "external");
  assert.match(repairWords(external), /^On top: 4 steps of 12\.5 mm over a 25 mm hole; the patch \d+(?:\.\d+)? mm across; in a 300 × 200 mm panel\.$/);
  assert.equal(repairSendHeld(flush, 0), null);
  assert.match(repairSendHeld(flush, 1) ?? "", /^Apply the change shown first\./);
});

test("a shape the page cannot read is a plain refusal, never a half-drawn repair", () => {
  assert.throws(() => readRepairShapeMap({ template: "wing" }), (e: unknown) => e instanceof StudioError && e.message === "The repair's shape could not be read. Try again.");
  assert.throws(() => readRepairShapePreview({ ok: true }), (e: unknown) => e instanceof StudioError && e.message === "The preview could not be read. Try again.");
});

test("a preview carries the repair after, its lines and what moves; one the check refuses cannot be applied", () => {
  const longer = preview("panel-longer");
  assert.deepEqual(longer.done, ["Panel length (mm): 300 → 400"]);
  assert.equal((longer.repair.panel as Record<string, unknown>).length, 400);
  assert.equal(repairApplicable(longer), true);
  const steps = preview("two-steps");
  assert.deepEqual(workedRows(flush, steps.shape).map((r) => r.key), ["depth", "plies_removed", "plies_left", "patch_diameter", "repair_diameter"]);
  assert.deepEqual(workedRows(flush, steps.shape).find((r) => r.key === "plies_removed"), { key: "plies_removed", label: "Laminate plies cut", before: "4", after: "6" });
  const bondline = preview("thick-bondline");
  assert.equal(bondline.ok, true);
  assert.equal(bondline.judged.state, "fail"); // the bondline thicker than a step's plies: written, then refused by the check
  assert.equal(repairApplicable(bondline), false);
});

test("the drawing is the shape's own sizes: the panel, the steps' radii and plies, the cover plies' reach; the thickness drawn over, and said", () => {
  const sketch = repairSketch(flush)!;
  assert.deepEqual([sketch.length, sketch.width, sketch.plies, sketch.hole, sketch.strip], [300, 200, 8, 12.5, false]);
  assert.deepEqual(sketch.steps.map((s) => s.radius), [50, 37.5, 25, 12.5]);
  assert.deepEqual(sketch.cover, { radius: 62.5, plies: 1 });
  assert.equal(thicknessScale(sketch), 5); // a twentieth of 200 mm is 10 mm, about 7 times 1.46 mm: the round factor under it
  assert.equal(repairSketch(preview("strip").shape)?.strip, true);
});

test("a value typed in the tree is sent as the number written, with its unit if one was; a count as set_steps or regroup", () => {
  const length = sizeOf(flush, "panel_length")!, steps = countOf(flush, "steps")!, plies = countOf(flush, "plies_per_step")!;
  assert.deepEqual(typedChange(length, "400"), { change: { action: "set", size: "panel_length", value: 400 } });
  assert.deepEqual(typedChange(length, "16 in"), { change: { action: "set", size: "panel_length", value: 16, unit: "in" } });
  assert.deepEqual(typedChange(length, "long"), { reason: "Type a number, with its unit if it is not the repair's." });
  assert.deepEqual(typedChange(length, "0"), { reason: "Type a value above 0." });
  assert.deepEqual(typedCount(steps, "6"), { change: { action: "set_steps", count: 6 } });
  assert.deepEqual(typedCount(plies, "2"), { change: { action: "regroup", count: 2 } });
  assert.deepEqual(typedCount(steps, "2.5"), { reason: "A whole number, 1 or more." });
  assert.deepEqual(typedAngles("45, -45"), [45, -45]);
  assert.deepEqual(typedAngles("0° 90°"), [0, 90]);
  assert.equal(typedAngles("95"), null);
});

test("the assistant reads the steps named with a length as the step length, and the panel by how it is measured", () => {
  assert.deepEqual(repairSizesNamed("make the steps 40 mm long", flush), ["step_length"]);
  assert.deepEqual(repairSizesNamed("add two steps", flush), ["steps"]);
  assert.deepEqual(repairSizesNamed("the panel 400 mm long", flush), ["panel_length"]);
  const ask = routeRepairCadAsk("make the hole bigger", flush, { pending: false });
  assert.equal(repairCadAnswer(ask, flush).heading, "How much bigger?");
  // a change of kind waits for the change shown; FEA waits too, in the same words as the button
  assert.equal(routeRepairCadAsk("send it to fea", flush, { pending: true }).route, "repair-cad-ask");
  assert.ok(repairCadExamples(external).includes("“make the patch a strip across the panel”"));
});
