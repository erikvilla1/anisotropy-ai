import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import type { RepairAnswer, RepairReport, SliceReport } from "../lib/repair";
import { bondValues, repairFrame } from "../lib/repair-model";
import { capOf, cellAt, cutFaces, edgesOf, NO_VALUE, reachOn, solidOf } from "../lib/cut-face";
import { repairField } from "../lib/repair-field";

// The parts of a patch repair as solids, and their faces on a cut along the load (ADR-0158 amendment 1), against the engine's own
// rectangles and volumes.
const read = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/repair/${name}.json`, import.meta.url), "utf8"));
const FLUSH = read("example-answer") as RepairAnswer, EXTERNAL = read("external-answer") as RepairAnswer;
const F32 = 1e-4; // the meshes are single precision, in millimetres up to 180
const strip = { ...FLUSH.report, patch_shape: "strip" as const };
const CASES: [string, RepairReport, RepairAnswer][] = [["flush", FLUSH.report, FLUSH], ["on top", EXTERNAL.report, EXTERNAL], ["flush strip", strip, FLUSH]];
const frameOf = (a: RepairAnswer) => repairFrame(a.report, a.views, a.repair);
const area = (faces: { x0: number; x1: number; z0: number; z1: number }[]) => faces.reduce((sum, f) => sum + (f.x1 - f.x0) * (f.z1 - f.z0), 0);

/** The volume a closed solid holds, from its triangles and the way each faces. */
function volume({ positions: p, normals: n }: { positions: Float32Array; normals: Float32Array }): number {
  let total = 0;
  for (let i = 0; i < p.length; i += 9) {
    const u = [p[i + 3] - p[i], p[i + 4] - p[i + 1], p[i + 5] - p[i + 2]], v = [p[i + 6] - p[i], p[i + 7] - p[i + 1], p[i + 8] - p[i + 2]];
    const size = Math.hypot(u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]) / 2;
    total += (size * (p[i] * n[i] + p[i + 1] * n[i + 1] + p[i + 2] * n[i + 2])) / 3;
  }
  return total;
}

test("each part drawn holds the engine's volume, inside the panel and between its own faces", () => {
  for (const [name, report, answer] of CASES) {
    const frame = frameOf(answer), drawn: Record<string, number> = {};
    for (const g of report.regions) {
      const solid = solidOf(report, g, frame);
      for (let i = 0; i < solid.positions.length; i += 3) {
        const [x, y, z] = [solid.positions[i], solid.positions[i + 1], solid.positions[i + 2]];
        assert.ok(Math.abs(x) <= frame.a + F32 && Math.abs(y) <= frame.b + F32 && z >= g.z0 * frame.k - F32 && z <= g.z1 * frame.k + F32, `${name}: ${g.name}`);
      }
      drawn[g.kind] = (drawn[g.kind] ?? 0) + volume(solid) / frame.k;
      if (report === strip) { // a band across the whole width each side of the straight cut
        const band = 2 * (Math.min(g.r1, frame.a) - g.r0) * 2 * frame.b * (g.z1 - g.z0);
        assert.ok(Math.abs(volume(solid) / frame.k / band - 1) < 1e-3, `${g.name}: its band's volume`);
      }
    }
    // arcs drawn as chords of 2.5° lose a part in 3,000 of a disc's area
    if (report !== strip) for (const [kind, v] of Object.entries(report.volumes)) if (v) assert.ok(Math.abs(drawn[kind] / v - 1) < 1e-3, `${name} ${kind}: drawn ${drawn[kind]} against ${v}`);
  }
});

test("on the plane the slice is solved on, each face is the engine's rectangle and its mirror image, each drawn once", () => {
  for (const [, report, answer] of CASES) {
    const frame = frameOf(answer), faces = cutFaces(report, frame, 0);
    report.regions.forEach((g, region) => {
      const own = faces.filter((f) => f.region === region), r1 = Math.min(g.r1, frame.a);
      assert.deepEqual(own, g.r0 > 0 ? [{ region, x0: -r1, x1: -g.r0, z0: g.z0, z1: g.z1 }, { region, x0: g.r0, x1: r1, z0: g.z0, z1: g.z1 }] : [{ region, x0: -r1, x1: r1, z0: g.z0, z1: g.z1 }]);
    });
    faces.forEach((p, i) => faces.slice(i + 1).forEach((q) => assert.ok(Math.min(p.x1, q.x1) - Math.max(p.x0, q.x0) < 1e-9 || Math.min(p.z1, q.z1) - Math.max(p.z0, q.z0) < 1e-9, "no face lies over another")));
  }
});

test("off the middle a round part's face is its own chord, through a step, at the patch's edge and past it", () => {
  const { report } = FLUSH, frame = frameOf(FLUSH), named = (n: string) => report.regions.findIndex((g) => g.name.startsWith(n));
  const top = named("Cover ply 1"), deep = named("Patch ply 1"), ply = named("Laminate ply 8"), R = report.regions[top].r1;
  const chord = (r: number, y: number) => Math.sqrt(r * r - y * y);
  for (const y of [10, 30, -30]) {
    assert.deepEqual(reachOn(report, report.regions[top], frame, y), [0, chord(R, y)]);
    assert.deepEqual(reachOn(report, report.regions[ply], frame, y), [Math.sqrt(Math.max(report.regions[ply].r0 ** 2 - y * y, 0)), frame.a]);
  }
  assert.equal(reachOn(report, report.regions[deep], frame, 30), null, "the deepest ply is 25 mm to its edge");
  assert.equal(reachOn(report, report.regions[top], frame, R), null, "at the patch's edge nothing of it is cut");
  assert.equal(cutFaces(report, frame, R + 1).every((f) => report.regions[f.region].kind === "parent" && f.x1 - f.x0 === 2 * frame.a), true, "past it the laminate is whole");
  assert.deepEqual(cutFaces(report, frame, frame.b + 1), [], "outside the panel nothing is cut");
  // the faces fill the section with no gap: the laminate's own area, less what is cut from it, plus what is laid in
  for (const y of [0, 17, 40]) assert.ok(area(cutFaces(report, frame, y).filter((f) => report.regions[f.region].kind === "parent")) <= 2 * frame.a * report.sizes.thickness + 1e-9);
  // a strip's face is the same all across the panel's width
  assert.deepEqual(cutFaces(strip, frame, 40), cutFaces(strip, frame, 0));
});

test("the edges lie behind the cut, on the faces and the corners of their own part", () => {
  for (const [, report, answer] of CASES) {
    const frame = frameOf(answer);
    for (const y of [0, 17]) report.regions.forEach((g, region) => {
      const e = edgesOf(report, region, frame, y);
      for (let i = 0; i < e.length; i += 3) {
        assert.ok(e[i + 1] >= y - F32 && e[i + 1] <= frame.b + F32 && Math.abs(e[i]) <= frame.a + F32);
        assert.ok(e[i + 2] >= g.z0 * frame.k - F32 && e[i + 2] <= g.z1 * frame.k + F32);
      }
      const reach = reachOn(report, g, frame, y);
      if (reach) assert.ok([...Array(e.length / 3).keys()].some((i) => Math.abs(e[3 * i] - reach[1]) < F32 && Math.abs(e[3 * i + 1] - y) < F32), `${g.name}: its face on the cut is edged`);
    });
  }
});

test("on the solved plane each element is drawn on both halves with its own value; off it, the faces are plain", () => {
  for (const [name, answer] of [["example", FLUSH], ["external", EXTERNAL]] as const) {
    const slice = read(`${name}-solve`).report as SliceReport, { report, views } = answer, frame = frameOf(answer), values = bondValues(report, views, slice)!, field = repairField(report, values, frame, "load")!;
    let elements = 0;
    for (const block of field.blocks) {
      const cap = capOf(report, block.region, frame, 0, block), n = block.values!.length, g = report.regions[block.region];
      elements += n;
      assert.equal(cap.cells.length, 2 * n);
      for (let q = 0; q < cap.cells.length; q++) {
        const cell = cellAt(cap, 2 * q)!;
        assert.equal(cellAt(cap, 2 * q + 1), cell);
        for (let v = 6 * q; v < 6 * q + 6; v++) assert.equal(cap.values[v], Math.fround(block.values![cell.index]));
        assert.ok(Math.abs(cell.at[0]) > g.r0 - F32 && Math.abs(cell.at[0]) < g.r1 + F32 && cell.at[2] > g.z0 * frame.k - F32 && cell.at[2] < g.z1 * frame.k + F32);
      }
      const off = capOf(report, block.region, frame, 5, block);
      assert.ok(off.cells.length === 0 && off.values.every((v) => v === Math.fround(NO_VALUE)) && off.corners.every((v) => v === -1));
    }
    assert.equal(elements, slice.elements!.parts.reduce((sum, p) => sum + p.along.length, 0), "every solved element is drawn");
    assert.equal(slice.model.elements, elements);
  }
});
