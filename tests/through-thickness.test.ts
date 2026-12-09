import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { gunzipSync } from "node:zlib";
import type { Fields } from "../lib/studio-api";
import { probeTable } from "../lib/studio-fields";
import { throughColumns, throughLayout, throughProfile } from "../lib/through-thickness";

const coupon = () => JSON.parse(readFileSync("tests/fixtures/studio/fields.json", "utf8")) as Fields;
// a clamped [45/0/-45/90]s plate under pressure, solved as a shell by the package (tests/fixtures/studio-plate-shear, ADR-0066 amendment 4)
const plate = () => JSON.parse(gunzipSync(readFileSync("tests/fixtures/studio-plate-shear/fields.json.gz")).toString("utf8")) as Fields;
const print = (v: number) => String(Number(v.toPrecision(4)));

test("a membrane's ply carries one value through its thickness, the probe table's, placed at its height (ADR-0066 amendment 5)", () => {
  const fields = coupon();
  assert.deepEqual(throughColumns(fields, false), ["S11", "S22", "S12"]);
  assert.deepEqual(throughColumns(fields, true), ["SX", "SY", "SXY"]);
  assert.equal(throughProfile(fields, 122, "SXZ"), null, "a membrane holds no shear through the thickness");
  assert.equal(throughProfile(fields, 122, "S11")!.scaled, false, "this fixture was written before the package stated a ply thickness");
  const t = [0.125, 0.125, 0.125, 0.125, 0.125, 0.125, 0.125, 0.125];
  fields.mesh.ply_thickness = t;
  const profile = throughProfile(fields, 122, "S11")!;
  assert.equal(profile.scaled, true);
  assert.ok(Math.abs(profile.height - t.reduce((a, b) => a + b, 0)) < 1e-12);
  assert.equal(profile.plies.length, 8);
  const table = probeTable(fields, 122);
  for (const p of profile.plies) {
    assert.equal(p.shape, "constant");
    assert.deepEqual(p.points.map((q) => q.where), ["ply"]);
    assert.equal(p.points[0].value, table.rows[p.ply - 1].values[0]);
  }
  assert.ok(Math.abs(profile.plies[0].z0 + profile.height / 2) < 1e-12 && Math.abs(profile.plies[7].z1 - profile.height / 2) < 1e-12, "ply 1 at the bottom");
  assert.match(profile.note, /one value through its thickness/);
});

test("a shell's shear through the thickness is the quadratic through each ply's faces and middle, continuous, zero on both free faces, and integrates to the shear force", () => {
  const fields = plate();
  assert.deepEqual(throughColumns(fields, true), ["SX", "SY", "SXY", "SXZ", "SYZ"]);
  const e = 32; // element 33
  const profile = throughProfile(fields, e, "SXZ")!;
  assert.equal(profile.symbol, "τxz");
  assert.ok(profile.plies.every((p) => p.shape === "quadratic" && p.points.length === 3));
  const xy = fields.element.ply.transverse_shear_xy!;
  assert.equal(profile.plies[1].points[0].value, xy[e][1][0][0]); // ply 2's bottom face, as the table holds it: −0.7611
  assert.equal(profile.plies[1].points[1].value, fields.element.ply.transverse_shear_xy_middle![e][1][0]);
  for (let k = 1; k < profile.plies.length; k += 1) assert.equal(profile.plies[k].points[0].value, profile.plies[k - 1].points[2].value, "continuous across an interface");
  assert.equal(profile.plies[0].points[0].value, 0);
  assert.equal(profile.plies[7].points[2].value, 0);
  // Simpson's rule is exact for each ply's quadratic: the stress through the thickness gives back the element's shear force Q_x
  const integral = profile.plies.reduce((sum, p) => sum + ((p.z1 - p.z0) / 6) * (p.points[0].value + 4 * p.points[1].value + p.points[2].value), 0);
  const qx = fields.element.shear_force![e][0];
  assert.ok(Math.abs(integral - qx) < 1e-6 * Math.abs(qx), `${integral} against ${qx}`);
  assert.match(profile.note, /parabola through its two faces and its middle/);
  // the fibre axes' τ₁₃ of the 45° ply is not τxz: the graph follows the axes asked for
  const fibre = throughProfile(fields, e, "S13")!;
  assert.equal(fibre.plies[0].points[2].value, fields.element.ply.transverse_shear_12![e][0][1][0]);
  assert.notEqual(fibre.plies[0].points[2].value, profile.plies[0].points[2].value);
});

test("a shell's in-plane stress is straight through each ply, and a result solved before the middles draws its shear straight and says so", () => {
  const fields = plate();
  const sx = throughProfile(fields, 32, "SX")!;
  assert.ok(sx.plies.every((p) => p.shape === "straight" && p.points.map((q) => q.where).join() === "bottom,top"));
  assert.match(sx.note, /straight between its faces/);
  delete fields.element.ply.transverse_shear_xy_middle;
  const older = throughProfile(fields, 32, "SXZ")!;
  assert.ok(older.plies.every((p) => p.shape === "straight"));
  assert.match(older.note, /solve again for the curve/);
  fields.mesh.ply_thickness = null as unknown as number[];
  const unscaled = throughProfile(fields, 32, "SXZ")!;
  assert.equal(unscaled.scaled, false);
  assert.equal(unscaled.height, 8);
  assert.match(unscaled.note, /the same height/);
});

test("the graph is laid out z upward with the plies as bands, a dot per value and the curve's own extremes inside the axis", () => {
  const profile = throughProfile(plate(), 32, "SXZ")!;
  const layout = throughLayout(profile, print);
  assert.equal(layout.bands.length, 8);
  assert.ok(layout.bands.every((b, i) => i === 0 || Math.abs(b.y0 - layout.bands[i - 1].y1) < 1e-9), "the bands stack");
  assert.ok(Math.abs(layout.bands[0].y0 - (layout.height - layout.bottom)) < 1e-9, "ply 1 at the bottom");
  assert.equal(layout.dots.length, 24);
  assert.equal(layout.bands[1].label, "2 · 0°");
  assert.match(layout.dots[3].title, /^ply 2 \(0°\), bottom face, z = -0\.5486 mm, τxz -0\.7611 MPa$/);
  assert.equal((layout.path.match(/M/g) ?? []).length, 8, "one curve per ply");
  const xs = [...layout.path.matchAll(/[ML]([-\d.]+),/g)].map((m) => Number(m[1]));
  assert.ok(Math.min(...xs) >= layout.left - 0.05 && Math.max(...xs) <= layout.width - layout.right + 0.05, "inside the axis");
  assert.ok(layout.xTicks.length >= 2 && layout.yTicks.map((t) => t.label).includes("0"));
  // an axis starts at zero when every value is on one side of it, with no empty tick below
  const positive = throughLayout({ ...profile, plies: profile.plies.map((p) => ({ ...p, points: p.points.map((q) => ({ ...q, value: Math.abs(q.value) })) })) }, print);
  assert.equal(positive.xTicks[0].label, "0");
  assert.equal(positive.zero, null);
});
