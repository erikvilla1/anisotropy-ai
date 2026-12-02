import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  bandEdges, caseShape, deflectionInLength, deformed, drawnMargin, governingSpot, marginRgb, NO_LOAD_RGB, partWords, shapeWords, stationAt, strengthUsed,
  USED_STOPS, wingMeshes, FAILS_RGB,
} from "../lib/wing-model";
import type { WingReport, WingViews } from "../lib/wing";

// The wing in 3D (results plan, slice 3; ADR-0162): the meshes the page draws and the words of a part clicked on them, read back against
// the engine's own answer to the example wing (tests/fixtures/wing/example-answer.json, written by scripts/wing-choices.py).
const ANSWER = JSON.parse(readFileSync("tests/fixtures/wing/example-answer.json", "utf-8"));
const CAPS = JSON.parse(readFileSync("tests/fixtures/wing/caps-answer.json", "utf-8"));
const report = ANSWER.report as WingReport, views = ANSWER.views as WingViews;
const SIX = report.cases.findIndex((c) => c.number === 6 && c.altitude === 0);
const F32 = 1e-6; // the meshes are single precision, as the graphics card takes them

/** The corners of a mesh's triangles that carry a station, and those that carry none. */
function cornersOf(mesh: ReturnType<typeof wingMeshes>[number], coloured: boolean): number[][] {
  const out: number[][] = [];
  for (let t = 0; t < mesh.stations.length; t++) {
    if ((mesh.stations[t] >= 0) !== coloured) continue;
    for (let k = 0; k < 3; k++) { const v = mesh.index[3 * t + k]; out.push([mesh.positions[3 * v], mesh.positions[3 * v + 1], mesh.positions[3 * v + 2]]); }
  }
  return out;
}

test("colour lies only on the hand calculation's box: the skins between the walls' ends, the webs at the spars, nothing ahead, behind or on a rib", () => {
  for (const views_ of [views, CAPS.views as WingViews]) {
    const meshes = wingMeshes(views_, null);
    for (const name of ["upper skin", "lower skin"]) {
      const wall = views_.walls.find((w) => w.name === name)!;
      const [x0, x1] = [Math.min(...wall.x), Math.max(...wall.x)];
      const mesh = meshes.find((m) => m.key === name)!;
      const corners = cornersOf(mesh, true);
      assert.ok(corners.length > 0);
      assert.ok(corners.every(([x]) => x >= x0 - F32 && x <= x1 + F32), `${name} coloured only between ${x0} and ${x1}`);
    }
    for (const mesh of meshes.filter((m) => m.part.kind !== "member")) assert.equal(cornersOf(mesh, true).length, 0, `${mesh.key} carries no colour`);
    for (const [name, k] of [["front web", 0], ["rear web", 1]] as const) {
      const corners = cornersOf(meshes.find((m) => m.key === name)!, true);
      assert.ok(corners.every(([x]) => Math.abs(x - views_.walls.find((w) => w.name === name)!.x[0]) < F32), `${name} at its spar, ${views_.spars[k]}`);
    }
  }
});

test("each band of a wall is its own station's colour, halfway to the next station, and the tip, which nothing loads, has none", () => {
  const edges = bandEdges(views.stations);
  assert.equal(edges.length, views.stations.length + 1);
  assert.deepEqual([edges[0], edges[1], edges.at(-1)], [0, 0.02, 2]);
  const upper = wingMeshes(views, null).find((m) => m.key === "upper skin")!;
  const member = views.members!.find((m) => m.name === "upper skin")!;
  const seen = new Set<number>();
  for (let t = 0; t < upper.stations.length; t++) {
    const s = upper.stations[t];
    if (s < 0) continue;
    seen.add(s);
    for (let k = 0; k < 3; k++) {
      const y = upper.positions[3 * upper.index[3 * t + k] + 1];
      assert.ok(y >= edges[s] - F32 && y <= edges[s + 1] + F32, `station ${s}'s band holds y = ${y}`);
    }
  }
  assert.equal(seen.size, member.margin.filter((m) => m !== null).length);
  assert.equal(member.margin.at(-1), null);
  assert.ok(!seen.has(views.stations.length - 1));
  assert.equal(stationAt(views.stations, 0.83), 21); // 0.84 is nearer than 0.80
});

test("the colour reads strength used, 1 / (1 + margin): navy at none, red at all of it, the critical red past it, dark where nothing loads", () => {
  assert.equal(strengthUsed(0), 1);
  assert.equal(strengthUsed(1), 0.5);
  assert.equal(strengthUsed(null), null);
  assert.deepEqual(marginRgb(0), USED_STOPS.at(-1)![1]);
  assert.deepEqual(marginRgb(1e12).map(Math.round), USED_STOPS[0][1].map(Math.round));
  assert.deepEqual(marginRgb(1), USED_STOPS[2][1]); // 50 %
  assert.deepEqual(marginRgb(-0.01), FAILS_RGB);
  assert.deepEqual(marginRgb(null), NO_LOAD_RGB);
});

test("the deformed shape is the case's own at true scale: the tip's shear centre rises by the report's tip deflection, the section turns by its twist", () => {
  assert.equal(deflectionInLength(report.units), 1e-3); // mm in m
  assert.equal(deflectionInLength({ length: "in", deflection: "in" }), 1);
  const shape = caseShape(views, report.units, SIX)!;
  const c = report.cases[SIX];
  const tip = views.half_span, sc = views.shear_center, zc = views.centroid[1];
  const [x, , z] = deformed(views, shape, sc, tip, zc);
  assert.ok(Math.abs(x - sc) < 1e-12);
  // the drawing carries a deflection to four figures, so the tip is within half a unit of the fourth (212.0 mm against 211.96)
  const fourth = 10 ** (Math.floor(Math.log10(Math.abs(c.tip_deflection))) - 3) / 2 / 1000;
  assert.ok(Math.abs(z - zc - c.tip_deflection / 1000) <= fourth * (1 + 1e-9), `the tip rises ${z - zc} m against ${c.tip_deflection} mm`);
  // the leading edge rises above the trailing edge by the chord turned through the twist, nose up
  const le = deformed(views, shape, 0, tip, zc), te = deformed(views, shape, views.chord, tip, zc);
  const turned = Math.atan2(le[2] - te[2], te[0] - le[0]) * 180 / Math.PI;
  assert.ok(Math.abs(turned - c.tip_twist) < 1e-3 * c.tip_twist, `turned ${turned}° against ${c.tip_twist}°`);
  deformed(views, shape, 0.1, 0, 0.02).forEach((v, i) => assert.ok(Math.abs(v - [0.1, 0, 0.02][i]) < 1e-12)); // the root is held
  assert.equal(shapeWords(report, SIX), "Case 6 at true scale: the tip rises 212 mm and twists 1.11° nose up.");
});

test("a wall clicked states its own station's lowest ply margin and case, then its lowest along the span, as the engine sends them", () => {
  const root = partWords(report, views, { kind: "member", name: "upper skin", station: 0 }, SIX);
  assert.equal(root.title, "Upper skin");
  assert.deepEqual(root.lines, [
    "At the root: lowest ply margin +0.061 at ultimate load, case 6, Positive high angle of attack, at 0 m.",
    "Along the span its lowest is +0.061, at the root, in case 6, Positive high angle of attack, at 0 m.",
  ]);
  // the verdict and the wall agree: the report's governing margin is the upper skin's lowest
  assert.equal(drawnMargin(report.governing!.margin_ultimate), "+0.061");
  const web = partWords(report, views, { kind: "member", name: "front web", station: 21 }, SIX);
  const member = views.members!.find((m) => m.name === "front web")!;
  assert.equal(web.title, "Front spar web");
  assert.equal(web.lines[0], `0.84 m from the root: lowest ply margin ${drawnMargin(member.margin[21])} at ultimate load, case ${member.case[21]}, ${report.cases.find((c) => c.number === member.case[21] && c.altitude === member.altitude[21])!.label}, at 0 m.`);
  assert.match(web.lines[1], /^Along the span its lowest is \+0\.238, at the root, in case 6/);
  const tip = partWords(report, views, { kind: "member", name: "rear web", station: 50 }, SIX);
  assert.equal(tip.lines[0], "At the tip: no case loads it.");
  // a margin near the tip is printed to the drawing's four digits, not padded to three decimals
  assert.equal(drawnMargin(399.4), "+399.4");
  assert.equal(drawnMargin(0.2606), "+0.261");
});

test("a rib states how the hand calculation uses it and the buckling margins of its own bays in the case shown, not the root's", () => {
  const rib = partWords(report, views, { kind: "rib", index: 2 }, SIX); // 1 m from the root
  assert.equal(rib.title, "Rib 1 m from the root");
  const c = views.cases[SIX];
  const bay = views.stations.map((s, i) => (s >= 0.5 && s <= 1.5 ? i : -1)).filter((i) => i >= 0);
  const skin = Math.min(...bay.map((i) => c.margins["skin buckling"][i] as number));
  const web = Math.min(...bay.map((i) => c.margins["web buckling"][i] as number));
  assert.ok(skin > c.margins["skin buckling"][0]!, "a rib at mid-span is not given the root's margin");
  assert.equal(rib.lines[1], `In the bays either side, case 6, Positive high angle of attack, at 0 m: skin buckling lowest ${drawnMargin(skin)}, web buckling lowest ${drawnMargin(web)} at ultimate load.`);
  assert.equal(partWords(report, views, { kind: "rib", index: 0 }, SIX).title, "Root rib");
  assert.match(partWords(report, views, { kind: "rib", index: 0 }, SIX).lines[1], /^In the bay, case 6/);
  assert.equal(partWords(report, views, { kind: "rib", index: 4 }, SIX).title, "Tip rib");
  assert.match(partWords(report, views, { kind: "outside", edge: "leading" }, SIX).lines[0], /leaves the skin ahead of it out, so it has no margin here/);
});

test("the verdict's spot sits where the report puts the lowest margin, on the upper skin's outer face at the root", () => {
  const spot = governingSpot(report, views)!;
  const check = report.cases[SIX].checks["skin plies"];
  assert.equal(spot.words, "Lowest margin +0.061");
  assert.equal(spot.y, 0);
  assert.equal(spot.x, check.point![0]);
  assert.ok(spot.z > check.point![1], "on the outer face, above the skin's mid-surface");
});
