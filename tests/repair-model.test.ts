import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  bandEdges, bondValues, CUT_ANGLE, legendWords, partWords, peakSpots, plySpot, repairFrame, repairMeshes, scaleTop, scaleTops, sweepAngles,
  type RepairMesh,
} from "../lib/repair-model";
import { shown, type RepairAnswer, type RepairSolve } from "../lib/repair";

// The repair in 3D (results plan, slice 4; ADR-0158): the parts the page draws, the bond's values on them and the words of a part clicked,
// read back against the engine's and the solver's own answers to the two examples (tests/fixtures/repair, written by
// scripts/repair-choices.py).
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf-8"));
const FLUSH = read("example-answer") as RepairAnswer, EXTERNAL = read("external-answer") as RepairAnswer;
const SLICE = (read("example-solve") as RepairSolve).report;
const F32 = 1e-4; // the meshes are single precision, in millimetres up to 180

/** The corners of each triangle of a mesh, with the point of the bond line it carries. */
function triangles(mesh: RepairMesh): { point: number; corners: number[][] }[] {
  const out: { point: number; corners: number[][] }[] = [];
  for (let t = 0; t < mesh.points.length; t++) {
    const corners = [0, 1, 2].map((k) => { const v = mesh.index[3 * t + k]; return [mesh.positions[3 * v], mesh.positions[3 * v + 1], mesh.positions[3 * v + 2]]; });
    out.push({ point: mesh.points[t], corners });
  }
  return out;
}

test("the panel is drawn to the description's size, a quarter cut away, the thickness larger by a stated power of two", () => {
  const frame = repairFrame(FLUSH.report, FLUSH.views, FLUSH.repair);
  assert.deepEqual(frame, { a: 150, b: 100, k: 16 });
  assert.equal(repairFrame(EXTERNAL.report, EXTERNAL.views, EXTERNAL.repair).k, 8);
  const angles = sweepAngles(FLUSH.report, frame);
  assert.equal(angles[0], 0);
  assert.equal(angles.at(-1), CUT_ANGLE);
  assert.ok(angles.some((t) => Math.abs(t - Math.atan2(100, 150)) < 1e-12), "the panel's corner is an angle drawn");
  for (const answer of [FLUSH, EXTERNAL]) {
    const f = repairFrame(answer.report, answer.views, answer.repair);
    for (const mesh of repairMeshes(answer.report, f, null)) {
      const g = answer.report.regions[mesh.region];
      for (let v = 0; v < mesh.positions.length / 3; v++) {
        const [x, y, z] = [mesh.positions[3 * v], mesh.positions[3 * v + 1], mesh.positions[3 * v + 2]];
        assert.ok(Math.abs(x) <= f.a + F32 && Math.abs(y) <= f.b + F32, `${g.name} inside the panel`);
        assert.ok(!(x > F32 && y < -F32), `${g.name} not in the quarter cut away`);
        assert.ok(z >= g.z0 * f.k - F32 && z <= g.z1 * f.k + F32, `${g.name} between its faces`);
      }
    }
  }
});

test("each part holds the engine's volume: three quarters of the whole panel's, the thickness drawn k times", () => {
  for (const answer of [FLUSH, EXTERNAL]) {
    const { report } = answer, frame = repairFrame(report, answer.views, answer.repair);
    const drawn: Record<string, number> = {};
    for (const mesh of repairMeshes(report, frame, null)) {
      const g = report.regions[mesh.region];
      let area = 0;
      for (const { corners } of triangles(mesh)) {
        if (!corners.every((c) => Math.abs(c[2] - g.z1 * frame.k) < F32)) continue; // the top face
        const [p, q, r] = corners;
        area += Math.abs((q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])) / 2;
      }
      drawn[g.kind] = (drawn[g.kind] ?? 0) + area * (g.z1 - g.z0);
    }
    for (const [kind, volume] of Object.entries(report.volumes)) {
      if (!volume) continue;
      // arcs drawn as chords of 2.5° lose a part in 3,000 of a disc's area
      assert.ok(Math.abs(drawn[kind] / (0.75 * volume) - 1) < 1e-3, `${report.kind} ${kind}: drawn ${drawn[kind]} against ${0.75 * volume}`);
    }
  }
});

test("a flush strip is drawn as bands across the whole width, every middle cut out straight across, each holding its band's area", () => {
  // ADR-0131 amendment 4: a flush strip has the round flush repair's rectangles (the slice cannot tell them apart); in the panel each is a
  // band from r0 to r1 each side of the middle, across the whole width. Three quarters of it is drawn, the quarter at x > 0, y < 0 cut away.
  const report = { ...FLUSH.report, patch_shape: "strip" as const };
  const frame = repairFrame(report, FLUSH.views, FLUSH.repair);
  for (const mesh of repairMeshes(report, frame, null)) {
    const g = report.regions[mesh.region];
    let area = 0;
    for (const { corners } of triangles(mesh)) {
      for (const [x, y] of corners) {
        assert.ok(Math.abs(x) >= g.r0 - F32, `${g.name}: nothing inside the straight cut at ${g.r0}`);
        assert.ok(Math.abs(y) <= frame.b + F32 && Math.abs(x) <= Math.min(g.r1, frame.a) + F32, `${g.name} inside its band`);
      }
      if (!corners.every((c) => Math.abs(c[2] - g.z1 * frame.k) < F32)) continue; // the top face
      const [p, q, r] = corners;
      area += Math.abs((q[0] - p[0]) * (r[1] - p[1]) - (r[0] - p[0]) * (q[1] - p[1])) / 2;
    }
    const band = 0.75 * 2 * (Math.min(g.r1, frame.a) - g.r0) * 2 * frame.b;
    // straight edges are drawn where they are: only the single precision of the corners is lost
    assert.ok(Math.abs(area - band) < 1e-5 * band + 1e-3, `${g.name}: drawn ${area} against the band's ${band}`);
  }
  const cut = report.regions.find((g) => g.kind === "parent" && g.r0 > 0)!;
  assert.match(partWords(report, null, null, { region: report.regions.indexOf(cut), point: null }).lines[0], /long straight across the panel's width at the middle/);
});

test("colour lies only on the adhesive's face on the cut along the load, band by band, each point's own", () => {
  for (const [answer, slice] of [[FLUSH, null], [FLUSH, SLICE], [EXTERNAL, null]] as const) {
    const { report, views } = answer, frame = repairFrame(report, views, answer.repair);
    const values = bondValues(report, views, slice)!;
    const meshes = repairMeshes(report, frame, values);
    for (const mesh of meshes) {
      const g = report.regions[mesh.region];
      const line = values.lines.find((l) => l.region === mesh.region);
      const seen = new Set<number>();
      for (const { point, corners } of triangles(mesh)) {
        if (point < 0) continue;
        seen.add(point);
        assert.equal(g.kind, "adhesive", `${g.name} carries no value`);
        const edges = bandEdges(line!.r, g.r0, Math.min(g.r1, frame.a));
        for (const [x, y] of corners) {
          assert.ok(Math.abs(y) < F32 && x >= -F32, `${g.name}: on the cut along the load`);
          assert.ok(x >= edges[point] - F32 && x <= edges[point + 1] + F32, `${g.name}: point ${point}'s band holds x = ${x}`);
        }
      }
      assert.equal(seen.size, line ? line.r.length : 0, `${g.name}: every point of its line has its band`);
    }
    // the cut faces are left open in the slice and out of the lap by hand
    for (const mesh of meshes) if (/cut face/.test(report.regions[mesh.region].name)) assert.ok(mesh.points.every((p) => p < 0));
  }
});

test("by hand, each step of the lap lies on the adhesive of its own ledge, every point of the engine's lap once", () => {
  const values = bondValues(FLUSH.report, FLUSH.views, null)!;
  assert.equal(values.source, "hand");
  assert.equal(values.load, 100);
  const names = values.lines.map((l) => FLUSH.report.regions[l.region].name);
  assert.deepEqual(names, ["Adhesive on the floor", "Adhesive on the ledge of step 3", "Adhesive on the ledge of step 2", "Adhesive on the ledge of step 1", "Adhesive under the cover plies"]);
  const lap = FLUSH.views.lap!;
  const pairs = (r: number[], s: number[]) => r.map((x, i) => `${x}|${s[i]}`).sort();
  assert.deepEqual(pairs(values.lines.flatMap((l) => l.r), values.lines.flatMap((l) => l.shear)), pairs(lap.r, lap.shear));
  // a patch bonded on top has one layer of adhesive under its three steps: their points in order, inner step first
  const external = bondValues(EXTERNAL.report, EXTERNAL.views, null)!;
  assert.equal(external.lines.length, 1);
  assert.ok(external.lines[0].r.every((r, i, all) => i === 0 || r >= all[i - 1]));
  assert.equal(external.lines[0].r.length, EXTERNAL.views.lap!.r.length);
  assert.equal(bondValues(FLUSH.report, { ...FLUSH.views, lap: undefined }, null), null); // no load stated: nothing worked
});

test("the scales top at a round value at or above the largest drawn, and the legend says where colour is and how much larger the thickness", () => {
  assert.equal(scaleTop(11.650958999999995), 12);
  assert.equal(scaleTop(12.576568142135438), 15);
  assert.equal(scaleTop(6.555927125), 8);
  assert.equal(scaleTop(0.8), 0.8);
  const slice = bondValues(FLUSH.report, FLUSH.views, SLICE);
  assert.deepEqual(scaleTops(slice), { shear: 12, peel: 8 });
  assert.deepEqual(scaleTops(bondValues(FLUSH.report, FLUSH.views, null)), { shear: 15, peel: null });
  const frame = repairFrame(FLUSH.report, FLUSH.views, FLUSH.repair);
  assert.deepEqual(legendWords(FLUSH.report, slice, frame, "shear"), {
    title: "Bondline shear at 100 N/mm, solved slice",
    note: "Only on the cut along the load, where the slice is solved. Plies and the rest of the adhesive are plain. Thickness drawn 16 times.",
  });
  assert.equal(legendWords(FLUSH.report, bondValues(FLUSH.report, FLUSH.views, null), frame, "shear").title, "Bondline shear at 100 N/mm, by hand");
});

test("the adhesive clicked on the cut states its own point's shear and peel, and the slice's peak where it holds it", () => {
  const values = bondValues(FLUSH.report, FLUSH.views, SLICE)!;
  const region = FLUSH.report.regions.findIndex((g) => g.name === "Adhesive on the ledge of step 2");
  const line = values.lines.find((l) => l.region === region)!;
  const words = partWords(FLUSH.report, values, SLICE, { region, point: 39 });
  assert.equal(words.title, "Adhesive on the ledge of step 2");
  // the point at the ledge's outer end, its values as the solver sent them
  assert.equal(words.lines[0], `${shown(line.r[39])} mm from the middle, along the load: shear ${shown(line.shear[39])} MPa, peel ${shown(line.peel![39])} MPa at 100 N/mm, in the solved slice.`);
  assert.equal(line.shear[39], SLICE.bond.lines.find((l) => l.name === "Adhesive on the ledge of step 2")!.shear[39]);
  assert.equal(words.lines[1], "The slice's largest shear is here: 11.55 MPa, a mean over 0.1 mm of bond, 37.29 mm from the middle.");
  assert.match(words.lines[2], /^Its largest peel: 4\.972 MPa, /);
  const under = FLUSH.report.regions.findIndex((g) => g.name === "Adhesive under the cover plies");
  assert.equal(partWords(FLUSH.report, values, SLICE, { region: under, point: null }).lines[2], "The slice's largest peel is here: 4.164 MPa, a mean over 0.1 mm of bond, 62.45 mm from the middle.");
  const face = FLUSH.report.regions.findIndex((g) => g.name === "Adhesive on the cut face of step 2");
  assert.match(partWords(FLUSH.report, values, SLICE, { region: face, point: null }).lines[0], /^The solved slice leaves the adhesive on the cut faces open/);
});

test("by hand the adhesive states the lap's shear and where its largest is, and that peel needs the slice", () => {
  const values = bondValues(FLUSH.report, FLUSH.views, null)!;
  const region = FLUSH.report.regions.findIndex((g) => g.name === "Adhesive on the ledge of step 1");
  const words = partWords(FLUSH.report, values, null, { region, point: 0 });
  assert.equal(words.lines[0], "37.5 mm from the middle, along the load: shear 12.65 MPa at 100 N/mm, by hand.");
  assert.equal(words.lines[1], "The hand calculation's largest shear is here: 12.65 MPa, at the inner end of the ledge of step 1.");
  assert.equal(words.lines[2], "The hand calculation has no peel stress: solve the slice for it.");
  const face = FLUSH.report.regions.findIndex((g) => g.name === "Adhesive on the cut face of step 1");
  assert.equal(partWords(FLUSH.report, values, null, { region: face, point: null }).lines[0], "The hand calculation's lap runs along the ledges, so this adhesive has no stress by hand.");
});

test("a ply states what it is and, in the solved slice, the load at which it reaches a strength", () => {
  const values = bondValues(FLUSH.report, FLUSH.views, SLICE);
  const six = FLUSH.report.regions.findIndex((g) => g.name === "Laminate ply 6 (-45°)");
  const words = partWords(FLUSH.report, values, SLICE, { region: six, point: null });
  assert.equal(words.title, "Laminate ply 6 (−45°)");
  assert.deepEqual(words.lines, [
    "A −45° laminate ply, 0.183 mm thick, cut 50 mm across at the middle, out to the panel's edges.",
    "In the solved slice it reaches a strength by maximum stress at 460.3 N/mm, in transverse tension, 37.46 mm from the middle; it is linear, so that is 4.603 times the 100 N/mm applied.",
    "It is the first ply to reach a strength.",
  ]);
  assert.equal(SLICE.first_ply!.load.toFixed(1), "460.3");
  const cover = FLUSH.report.regions.findIndex((g) => g.kind === "cover");
  assert.equal(partWords(FLUSH.report, bondValues(FLUSH.report, FLUSH.views, null), null, { region: cover, point: null }).lines[1],
    "The hand calculation takes the plies together as bars; solve the slice for this ply's stresses.");
});

test("the peaks are marked where the report puts them, on the cut along the load, mid-way through their adhesive", () => {
  const frame = repairFrame(FLUSH.report, FLUSH.views, FLUSH.repair);
  const solved = peakSpots(FLUSH.report, bondValues(FLUSH.report, FLUSH.views, SLICE), SLICE, frame);
  const ledge = FLUSH.report.regions.find((g) => g.name === "Adhesive on the ledge of step 2")!;
  assert.deepEqual(solved.map((s) => s.words), ["Peak shear 11.55 MPa, solved slice", "Peak peel 4.164 MPa, solved slice"]);
  assert.deepEqual(solved[0].at, [SLICE.bond.peak_shear.r, 0, ((ledge.z0 + ledge.z1) / 2) * 16]);
  const hand = peakSpots(FLUSH.report, bondValues(FLUSH.report, FLUSH.views, null), null, frame);
  assert.equal(hand.length, 1);
  assert.equal(hand[0].words, "Peak shear 12.65 MPa, by hand");
  assert.equal(hand[0].at[0], 37.5); // the inner end of the ledge of step 1, as the report says
  assert.deepEqual(peakSpots(FLUSH.report, null, null, frame), []);
});

test("a pocket's resin is drawn in its own plain colour and named as the resin cast into the deepest step, not as a ply (ADR-0199)", () => {
  const deepest = FLUSH.report.regions.find((g) => g.name === "Adhesive on the floor")!;
  const resin = { ...deepest, kind: "resin" as const, name: "Resin in the pocket", z1: deepest.z0 + 0.15 };
  const report = { ...FLUSH.report, regions: [...FLUSH.report.regions, resin] };
  const words = partWords(report, null, null, { region: report.regions.length - 1, point: null });
  assert.equal(words.title, "Resin in the pocket");
  assert.equal(words.lines[0], `Resin cast into the deepest step, 0.15 mm thick, ${shown(2 * resin.r1)} mm across, with the adhesive over it.`);
  assert.match(words.lines[1], /not a ply: no ply's criterion reads it/);
  const meshes = repairMeshes(report, repairFrame(report, FLUSH.views, FLUSH.repair), null);
  assert.ok(meshes.some((mesh) => mesh.region === report.regions.length - 1 && !mesh.inside));
});

test("a ply an answer names is a part and a point of the 3D repair: that ply's rectangle holding the distance, mid-thickness (ADR-0136 amendment)", () => {
  const frame = repairFrame(FLUSH.report, FLUSH.views, FLUSH.repair);
  const spot = plySpot(FLUSH.report, frame, { kind: "parent", ply: 6, r: 37.46 });
  assert.ok(spot, "laminate ply 6 is found");
  const g = FLUSH.report.regions[spot!.part.region];
  assert.match(g.name, /^Laminate ply 6 \(/);
  assert.ok(spot!.at[0] >= g.r0 && spot!.at[0] <= g.r1);
  assert.ok(Math.abs(spot!.at[2] - ((g.z0 + g.z1) / 2) * frame.k) < 1e-9);
  assert.match(FLUSH.report.regions[plySpot(FLUSH.report, frame, { kind: "patch", ply: 4, r: 37.44 })!.part.region].name, /^Patch ply 4 /);
  assert.equal(plySpot(FLUSH.report, frame, { kind: "parent", ply: 40, r: 1 }), null);
});
