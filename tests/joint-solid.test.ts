import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { besideTable, meshesTable, type JointCheckReport } from "../lib/joint";
import { BANDS } from "../lib/part-field";
import {
  bandOfValue, GLUE_DRAWN, placing, readSolidView, skinColours, SOLID_PLAIN, SOLID_QUIET, solidBox, solidCounts, solidDisplays, solidMarks, solidScale, solidSetupWords, solidSkins,
  solidTicks, thicknessDrawn, type JointSolidView,
} from "../lib/joint-solid";

// The solved mesh of a joint's check as the page draws it (ADR-0231 amendment 5), on a real run's report: the made-up joint of the
// planner's test, 20 mm wide (tests/fixtures/joint/held-check.json, written by `python -m anisotropy_fea.joint_check`).
const report = JSON.parse(readFileSync("tests/fixtures/joint/held-check.json", "utf8")).report as JointCheckReport;
const view = readSolidView(report.view) as JointSolidView;
const names = { load_in: "glass laminate", load_out: "The load-out adherend" };

test("the view is read as the report holds it, and anything else is not a view", () => {
  assert.ok(view);
  assert.equal(readSolidView(undefined), null);
  assert.equal(readSolidView({ ...view, xs: [0] }), null);
  assert.equal(readSolidView({ ...view, parts: [{ ...view.parts[0], shear: [1] }] }), null);
  assert.equal(readSolidView({ ...view, parts: [{ ...view.parts[0], cells: view.parts[0].cells.map(() => 9999) }] }), null);
  const counts = solidCounts(view);
  assert.equal(counts.load_in + counts.adhesive + counts.load_out, report.solid!.meshes.at(-1)!.elements); // the finest mesh, every brick
  assert.ok(counts.adhesive > 0);
});

test("what can be shown starts with the adhesive's own stresses; the scale's ends are the bricks' own values with zero kept", () => {
  assert.deepEqual(solidDisplays(view).map((d) => d.id), ["shear", "peel", "equivalent", "strain", "axial", "materials"]);
  const glue = view.parts.find((p) => p.region === "adhesive")!;
  const shear = solidScale(view, "shear", report.units.stress)!;
  assert.equal(shear.high, Math.max(...glue.shear));
  assert.equal(shear.low, Math.min(0, ...glue.shear));
  assert.equal(shear.unit, "MPa");
  const peel = solidScale(view, "peel", report.units.stress)!;
  assert.ok(peel.low < 0 && peel.high > 0); // pulled apart at one place, pressed together at another
  assert.equal(solidScale(view, "strain", report.units.stress)!.unit, "");
  assert.equal(solidScale(view, "materials", report.units.stress), null);
  const ticks = solidTicks(shear);
  assert.equal(ticks.length, BANDS.length + 1);
  assert.equal(bandOfValue(shear.high, shear), BANDS.length - 1);
  assert.equal(bandOfValue(shear.low, shear), 0);
});

test("each part is closed by its own outer faces, so the bondline can be opened; the adhesive's faces on an adherend are the bonded ones", () => {
  const whole = solidSkins(view, placing(view, "whole"));
  assert.deepEqual(whole.map((s) => s.region), ["load_out", "adhesive", "load_in"]);
  for (const skin of whole) {
    const faces = skin.brick.length;
    assert.ok(faces > 0);
    assert.equal(skin.positions.length, 12 * faces);
    assert.equal(skin.index.length, 6 * faces);
    assert.equal(skin.edges.length, 24 * faces);
  }
  const glue = whole[1];
  assert.ok(glue.bonded.length > 0 && glue.bonded.length % 12 === 0);
  assert.equal(whole[0].bonded.length, 0);
  // as built nothing moves: every corner lies on the lattice
  const zs = new Set(view.zs.map((z) => Math.fround(z)));
  for (let v = 2; v < glue.positions.length; v += 3) assert.ok(zs.has(glue.positions[v]));
  // apart: the load-in adherend is lifted by the opening, the load-out adherend stays, the adhesive is drawn thicker in between
  const place = placing(view, "apart");
  assert.equal(place.glue, GLUE_DRAWN);
  assert.ok(place.lift > 0);
  const apart = solidSkins(view, place);
  assert.deepEqual(Array.from(apart[0].positions), Array.from(whole[0].positions));
  for (let v = 2; v < whole[2].positions.length; v += 3) assert.ok(Math.abs(apart[2].positions[v] - whole[2].positions[v] - place.lift) < 1e-4);
  const span = (p: Float32Array) => { let low = Infinity, high = -Infinity; for (let v = 2; v < p.length; v += 3) { low = Math.min(low, p[v]); high = Math.max(high, p[v]); } return [low, high]; };
  const [low, high] = span(apart[1].positions), top = span(apart[0].positions)[1];
  assert.ok(low > span(whole[1].positions)[0] && high < top + place.lift + 1e-6);
  assert.equal(solidBox(view, place).max[2], view.zs.at(-1)! + place.lift);
});

test("a face takes its brick's band where its part has a value of what is shown, and the part's own tone where it has none", () => {
  const skins = solidSkins(view, placing(view, "whole"));
  const scale = solidScale(view, "shear", report.units.stress)!;
  const rgb = (hex: string) => [parseInt(hex.slice(1, 3), 16), parseInt(hex.slice(3, 5), 16), parseInt(hex.slice(5, 7), 16)];
  const glue = view.parts[1], colours = skinColours(view, skins[1], "shear", scale);
  const face = skins[1].brick.findIndex((b) => glue.shear[b] === scale.high);
  assert.deepEqual(Array.from(colours.slice(12 * face, 12 * face + 3)), rgb(BANDS.at(-1)!));
  assert.deepEqual(Array.from(skinColours(view, skins[0], "shear", scale).slice(0, 3)), rgb(SOLID_QUIET.load_out)); // an adherend, plain
  assert.notDeepEqual(Array.from(skinColours(view, skins[0], "axial", solidScale(view, "axial", report.units.stress)).slice(0, 3)), rgb(SOLID_QUIET.load_out));
  assert.deepEqual(Array.from(skinColours(view, skins[1], "materials", null).slice(0, 3)), rgb(SOLID_PLAIN.adhesive));
});

test("the supports and the load are marked where the report says the model is held and pulled, and said in words", () => {
  const marks = solidMarks(view, placing(view, "whole"));
  assert.ok(marks.pulled.length > 0 && marks.pulled.every((p) => Math.abs(p[0] - view.xs[0]) < 1e-6));
  assert.ok(marks.held.length > 0 && marks.held.every((p) => Math.abs(p[0] - view.xs.at(-1)!) < 1e-6));
  assert.ok(marks.through.length > 0 && marks.through.every((p) => p[2] === 0));
  assert.equal(marks.across[0][1], report.stated.width / 2);
  const lines = solidSetupWords(view, report, names);
  assert.deepEqual(lines.map((l) => l.key), ["supports", "load", "bonding"]);
  assert.match(lines[0].words, /^The load-out adherend's end face is held along the joint/);
  assert.match(lines[1].words, /^Tension of 150 N\/mm \(the load stated\) on glass laminate's end face, as an even pull of 75 MPa\.$/);
  assert.match(lines[2].words, /bonded, with no sliding/);
  assert.equal(thicknessDrawn(view), 1);
  assert.equal(thicknessDrawn({ ...view, xs: view.xs.map((x) => 20 * x) }), Math.ceil((20 * (view.xs.at(-1)! - view.xs[0])) / (view.zs.at(-1)! - view.zs[0]) / 25));
});

test("the two answers side by side and the meshes are tables of the report's own numbers", () => {
  const beside = besideTable(report)!;
  assert.equal(beside.rows.length, report.beside!.places.length);
  assert.deepEqual(beside.rows[0].slice(0, 2), ["0", "1, start"]);
  assert.match(beside.rows[0][4], /^[+−]?[\d.]+ %$/);
  assert.match(beside.caption, /not an error of either/);
  const meshes = meshesTable(report)!;
  assert.equal(meshes.rows.length, report.solid!.meshes.length);
  assert.equal(meshes.rows.at(-1)![1], report.solid!.meshes.at(-1)!.elements.toLocaleString("en-US"));
  assert.equal(besideTable({ ...report, beside: null }), null);
});

test("a double lap's solved half is drawn with its other half, held where its report says and marked on both faces", () => {
  const double = JSON.parse(readFileSync("tests/fixtures/joint/double-check.json", "utf8")).report as JointCheckReport, half = readSolidView(double.view) as JointSolidView;
  assert.equal(half.mirrored, true);
  assert.equal(readSolidView({ ...half, mirrored: "yes" }), null);
  const place = placing(half, "whole"), skins = solidSkins(half, place), top = half.zs.at(-1)!;
  for (const skin of skins) {
    const heights = Array.from(skin.positions).filter((_, n) => n % 3 === 2);
    assert.equal(Math.max(...heights), -Math.min(...heights), `${skin.region} is the same on both sides`);
    assert.equal(skin.positions.length, 12 * skin.brick.length);
  }
  const middle = skins.find((s) => s.region === "load_in")!, onPlane = Array.from({ length: middle.brick.length }, (_, f) => [2, 5, 8, 11].every((n) => middle.positions[12 * f + n] === 0));
  assert.ok(!onPlane.includes(true), "no face is drawn on the plane the two halves share");
  const marks = solidMarks(half, place);
  assert.deepEqual(marks.through, []);
  assert.equal(marks.way, 1, "the outer plates are pulled away from the middle one");
  assert.ok(marks.pulled.every((p) => p[0] === half.xs.at(-1)) && marks.pulled.some((p) => p[2] > 0) && marks.pulled.some((p) => p[2] < 0));
  assert.ok(marks.held.every((p) => p[0] === half.xs[0]));
  assert.deepEqual([solidBox(half, place).min[2], solidBox(half, place).max[2]], [-top, top]);
  const lines = solidSetupWords(half, double, { load_in: "Inner plate", load_out: "outer plates" });
  assert.match(lines[0].words, /^Inner plate's end face is held along the joint.*half of it was solved.*the other half is drawn as the same\.$/);
  assert.match(lines[1].words, /^Tension of 600 N\/mm \(the load stated\) on outer plates' end faces together, as an even pull of 100 MPa\.$/);
});
