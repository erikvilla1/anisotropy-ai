import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { readPartRead, readPartSolve, type PartMap, type PartResult } from "../lib/studio-api";
import { ratioText, resultWords } from "../lib/part-page";
import {
  BANDS, bandOf, displays, firstDisplay, leftOutWords, markWords, nearestCorner, probeLines, readField, scaleOf, showsWords, stripCoordinates, ticks, topNote,
} from "../lib/part-field";
import { shown } from "../lib/wing";

// A part's values by element (ADR-0223) on the API's own answers: the library's angle solved, and the field its job wrote, from one solve
// (tests/fixtures/part-page/angle-field.json, written by scripts/make-part-page-fixtures.py --field from a running API). The colours come
// from the field; every number the 3D view prints is the answer card's own.
const ANGLE = JSON.parse(readFileSync("tests/fixtures/part-page/angle-field.json", "utf8"));
const read = readPartRead(ANGLE.read);
assert.equal(read.state, "read");
const map = (read as { map: PartMap }).map;
const result = readPartSolve(ANGLE.polls.at(-1)).result as PartResult;
const field = readField(ANGLE.field);
const card = resultWords(result, map);

test("the field is read on the mesh the answer came from: its elements, its corner nodes and each element's wall", () => {
  assert.equal(field.elements.length / 4, result.mesh.elements);
  assert.deepEqual(field.walls, result.walls.map((w) => w.id)); // in the answer's order
  assert.equal(field.element, result.mesh.element);
  assert.deepEqual(field.leftOut, []);
  assert.deepEqual(displays(field).map((d) => d.id), ["used", "displacement", "plain"]);
  assert.equal(firstDisplay(field), "used");
  const onWall = new Set(Array.from(field.wallOf, (w) => field.walls[w]));
  assert.deepEqual([...onWall].sort(), ["W1", "W2"]);
});

test("the strength used tops out at 100 over the answer's lowest ratio, the number the card prints, where the card says it fails first", () => {
  const scale = scaleOf(field, "used")!;
  const lowest = Math.min(...result.walls.map((w) => w.lowest_strength_ratio ?? Infinity));
  assert.equal(scale.high, 100 / lowest);
  let top = -Infinity;
  for (const p of field.used!.percent) if (p > top) top = p;
  assert.ok(Math.abs(top - scale.high) <= 1e-5 * scale.high, `${top} against ${scale.high}`); // the colours' top is the label's
  assert.equal(ticks(scale)[0], shown(100 / lowest, 4));
  assert.equal(ticks(scale).length, BANDS.length + 1);
  assert.equal(topNote(field, "used"), `Top: 100 / ${card.walls[0].ratio}, the lowest strength ratio`);
  const at = field.used!.element;
  assert.equal(field.walls[field.wallOf[at]], card.walls[0].id);
  const lines = probeLines(field, "used", at, field.elements[4 * at], (id) => id);
  assert.ok(lines.includes(`Strength ratio ${card.walls[0].ratio}`), lines.join(" | ")); // the card's ratio, not one read back from 100 / %
  const wall = result.walls.find((w) => w.id === card.walls[0].id)!;
  assert.ok(lines.some((line) => line.startsWith(`Ply ${wall.ply} `)), lines.join(" | "));
  assert.equal(bandOf(scale.high, scale), BANDS.length - 1);
  assert.equal(bandOf(scale.low, scale), 0);
});

test("the displacement tops out at the answer's largest, its mark at the answer's node, in the card's words", () => {
  const scale = scaleOf(field, "displacement")!;
  assert.equal(scale.high, result.displacement.largest_mm);
  assert.ok(card.displacement.startsWith(`${ticks(scale)[0]} mm`), `${card.displacement} against ${ticks(scale)[0]}`);
  const mark = markWords(field, "displacement")!;
  assert.equal(mark.words, `Largest displacement ${card.displacement.split(",")[0]}`);
  const at = Array.from(field.nodes.subarray(3 * mark.node, 3 * mark.node + 3));
  at.forEach((v, k) => assert.ok(Math.abs(v - result.displacement.at_mm[k]) < 1e-3, `${at} against ${result.displacement.at_mm}`));
  let top = -Infinity;
  for (const v of field.moved!.size) if (v > top) top = v;
  assert.ok(Math.abs(top - scale.high) <= 1e-5 * scale.high);
  const element = Array.from({ length: field.elements.length / 4 }, (_, e) => e).find((e) => Array.from(field.elements.subarray(4 * e, 4 * e + 4)).includes(mark.node))!;
  assert.equal(nearestCorner(field, element, at as [number, number, number]), mark.node);
  assert.deepEqual(probeLines(field, "displacement", element, mark.node, (id) => `${id} (wall)`).slice(1), [`Node ${mark.node + 1}: ${shown(result.displacement.largest_mm, 3)} mm`]);
  assert.equal(markWords(field, "used"), null); // where it fails first is the page's own mark
  assert.equal(topNote(field, "plain"), null);
  assert.equal(scaleOf(field, "plain"), null);
});

test("each drawn corner's place on the colour strip: an element's own band for the strength used, its nodes' bands for a node's value", () => {
  const strip = BANDS.length + 1;
  const used = stripCoordinates(field, "used", scaleOf(field, "used"));
  const at = field.used!.element;
  for (let c = 0; c < 4; c++) assert.equal(Math.floor(used[4 * at + c] * strip), strip - 1); // the top band, all four corners
  const moved = stripCoordinates(field, "displacement", scaleOf(field, "displacement"));
  const node = field.moved!.node;
  const e = Array.from({ length: field.elements.length / 4 }, (_, k) => k).find((k) => Array.from(field.elements.subarray(4 * k, 4 * k + 4)).includes(node))!;
  const corner = Array.from(field.elements.subarray(4 * e, 4 * e + 4)).indexOf(node);
  assert.equal(Math.floor(moved[4 * e + corner] * strip), strip - 1);
  const node0 = Array.from(field.moved!.size).indexOf(Math.min(...field.moved!.size)); // the lowest, at the clamped edge: the first band, never grey
  const e0 = Array.from({ length: field.elements.length / 4 }, (_, k) => k).find((k) => Array.from(field.elements.subarray(4 * k, 4 * k + 4)).includes(node0))!;
  assert.equal(Math.floor(moved[4 * e0 + Array.from(field.elements.subarray(4 * e0, 4 * e0 + 4)).indexOf(node0)] * strip), 1);
  const plain = stripCoordinates(field, "plain", null);
  assert.ok(plain.every((u) => Math.floor(u * strip) === 0)); // one tone, the strip's first texel
});

/** A field of two elements written as the job writes one: arrays little-endian, base64. */
function made(more: Record<string, unknown> = {}) {
  const pack = (values: number[], dtype: "float32" | "uint32" | "uint16" | "uint8", shape: number[]) => {
    const typed = dtype === "float32" ? new Float32Array(values) : dtype === "uint32" ? new Uint32Array(values) : dtype === "uint16" ? new Uint16Array(values) : new Uint8Array(values);
    return { dtype, shape, base64: Buffer.from(typed.buffer).toString("base64") };
  };
  return {
    schema: "anisotropy.part-field.v1", analysis: "buckling", shows: null, left_out: [],
    mesh: { nodes_mm: pack([0, 0, 0, 10, 0, 0, 20, 0, 0, 0, 10, 0, 10, 10, 0, 20, 10, 0], "float32", [6, 3]), elements: pack([0, 1, 4, 3, 1, 2, 5, 4], "uint32", [2, 4]),
      wall_of: pack([0, 0], "uint16", [2]), walls: ["W1"], element: "MITC4", element_size_mm: 10 },
    strength_used: { percent: pack([NaN, 40], "float32", [2]), ply: pack([0, 3], "uint16", [2]), toward_side_a: pack([0, 1], "uint8", [2]),
      angle_degrees: pack([NaN, -45], "float32", [2]), criterion: "max_stress", lowest_ratio: 2.5, largest_percent: 40, element: 1, wall: "W1" },
    displacement: null,
    mode: { kind: "buckling", number: 1, factor: 2.83417, hz: null, shape: pack([0, 0, 0, 0, 0, 0.5, 0, 0, 1, 0, 0, 0, 0, 0, 0.5, 0, 0, 1], "float32", [6, 3]), node: 2 },
    ...more,
  };
}

test("a buckling solve's field shows mode 1 marked with the answer's factor, and an element whose plies have no strength is grey, said so", () => {
  const f = readField(made());
  assert.deepEqual(displays(f).map((d) => [d.id, d.label]), [["used", "Strength used"], ["mode", "Buckling mode 1"], ["plain", "Mesh"]]);
  assert.deepEqual(markWords(f, "mode"), { node: 2, words: "Buckles first here, factor 2.834" });
  assert.deepEqual(scaleOf(f, "mode") && [scaleOf(f, "mode")!.low, scaleOf(f, "mode")!.high], [0, 1]);
  assert.deepEqual(probeLines(f, "used", 0, 0, (id) => id), ["Element 1 · W1", "No strength ratio: its plies have no strengths"]);
  assert.deepEqual(probeLines(f, "used", 1, 2, (id) => id), ["Element 2 · W1", "Strength used 40 %", "Strength ratio 2.5", "Ply 3 (−45°), toward side A"]);
  assert.deepEqual(probeLines(f, "mode", 1, 5, (id) => id), ["Element 2 · W1", "Node 6: 1 of the largest"]);
  assert.deepEqual(probeLines(f, "plain", 1, 5, (id) => id), ["Element 2 · W1", "MITC4 · 10 mm"]);
  const strip = BANDS.length + 1;
  assert.equal(Math.floor(stripCoordinates(f, "used", scaleOf(f, "used"))[0] * strip), 0); // grey, outside the bands
  assert.equal(ratioText(2.5), "2.5");
  const natural = readField(made({ analysis: "frequencies", strength_used: null, mode: { ...made().mode, kind: "natural", factor: null, hz: 51.2 } }));
  assert.deepEqual(displays(natural).map((d) => d.label), ["Mode 1 shape", "Mesh"]);
  assert.equal(markWords(natural, "mode")!.words, "Moves most in mode 1, 51.2 Hz");
});

test("a field that is several solves says which one it shows, and one the page cannot read is refused whole", () => {
  assert.equal(showsWords(readField(made({ shows: { load_case: "Landing" } }))), "Shown: load case Landing, the one that governs");
  assert.equal(showsWords(readField(made({ shows: { swept: "thickness", value: 2, unit: "mm" } }))), "Shown: thickness 2 mm, the first of the sweep");
  assert.equal(showsWords(field), null);
  assert.deepEqual(leftOutWords(readField(made({ left_out: ["the corner nodes' displacements do not give the answer's largest, so they are not drawn",
    "this answer has no displacement under loads"] }))), ["Displacement is not drawn by element: its colours would not give the answer's largest."]);
  assert.deepEqual(leftOutWords(field), []);
  assert.throws(() => readField({ ...made(), schema: "anisotropy.part-field.v0" }));
  const short = made();
  (short.mesh as Record<string, unknown>).elements = { dtype: "uint32", shape: [2, 4], base64: Buffer.from(new Uint32Array([0, 1, 4, 3, 1, 2, 5, 9]).buffer).toString("base64") };
  assert.throws(() => readField(short), /corner is not a node/);
  assert.throws(() => readField(made({ mode: { ...made().mode, node: 6 } })), /no element or node/);
});
