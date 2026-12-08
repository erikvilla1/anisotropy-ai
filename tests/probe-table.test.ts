import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import type { Fields } from "../lib/studio-api";
import { DEFAULT_CHOICE, fieldOptions, LAMINATE_COLUMNS, PROBE_COLUMNS, probeCsv, probeScales, probeTable, ROUND_OFF, shownValue, valuesFor } from "../lib/studio-fields";

const fields = JSON.parse(readFileSync("tests/fixtures/studio/fields.json", "utf8")) as Fields;

test("the viewer offers Tresca, the principal stresses, the pressure and the ply strains by plain names, element values only (ADR-0066 amendment 2, ADR-0091)", () => {
  const options = Object.fromEntries(fieldOptions(fields).map((o) => [o.id, o]));
  for (const id of ["tresca", "max_principal", "mid_principal", "min_principal", "pressure", "E11", "E22", "E12"]) {
    assert.ok(options[id], id);
    assert.equal(options[id].elementOnly, true, id);
    assert.equal(options[id].perPly, true, id);
  }
  assert.equal(options.tresca.label, "Ply Tresca stress");
  assert.equal(options.max_principal.label, "Ply max. principal stress");
  assert.equal(options.E11.label, "Ply strain ε₁");
  const k = 2; // ply 2, the 0 deg ply of [45/0/-45/90]s
  const tresca = valuesFor(fields, { ...DEFAULT_CHOICE(fields), id: "tresca", ply: k, averaged: true });
  assert.equal(tresca.by, "element", "no display average is written for an invariant, whatever the switch says");
  assert.deepEqual(tresca.values, fields.element.ply.invariants!.tresca.map((plies) => plies[k - 1]));
  assert.deepEqual(tresca.range, (fields.ranges as Record<string, { element: [number, number][] }>).tresca.element[k - 1]);
  const e22 = valuesFor(fields, { ...DEFAULT_CHOICE(fields), id: "E22", ply: k, averaged: false });
  assert.deepEqual(e22.values, fields.element.ply.strain_12.map((plies) => (plies[k - 1] as number[])[1]));
});

test("the probe table holds every ply of the element by its number in its instance, as CAE's Probe Values reads it", () => {
  const element = 0;
  const table = probeTable(fields, element);
  assert.equal(table.element, fields.mesh.element_labels[element]);
  assert.equal(`${table.instance}.${table.label}`, table.element);
  assert.equal(table.rows.length, fields.mesh.plies);
  assert.deepEqual(table.rows.map((r) => r.angle), fields.mesh.angles);
  const row = table.rows[1];
  const stress = fields.element.ply.stress_12[element][1] as number[];
  assert.deepEqual(row.values.slice(0, 3), stress);
  assert.equal(row.values[3], fields.element.ply.mises[element][1]);
  assert.equal(row.values[4], fields.element.ply.invariants!.tresca[element][1]);
  assert.deepEqual(row.values.slice(9, 12), fields.element.ply.strain_12[element][1]);
  assert.deepEqual(row.values.slice(12), [null, null]); // a membrane coupon carries no shear through the thickness
  assert.match(table.note, /S13 and S23 are not modelled/);
  assert.equal(PROBE_COLUMNS.length, row.values.length);
});

test("the probe CSV carries the same numbers with Abaqus's column names and the units", () => {
  const table = probeTable(fields, 3);
  const lines = probeCsv(fields, table).trim().split("\n");
  assert.equal(lines.length, 1 + fields.mesh.plies);
  assert.match(lines[0], /^Element,Ply,Angle \(deg\),S11 \(MPa\),S22 \(MPa\),S12 \(MPa\),Mises \(MPa\),Tresca \(MPa\),.*E12 \(-\),S13 \(MPa\),S23 \(MPa\),SX \(MPa\),SY \(MPa\),SXY \(MPa\),SXZ \(MPa\),SYZ \(MPa\)$/);
  assert.equal(lines[1].split(",")[3], String(table.rows[0].values[0]));
  const centre = fields.summary.gauge_centre!.element;
  const cells = probeCsv(fields, probeTable(fields, centre)).trim().split("\n")[2].split(",");
  assert.deepEqual(cells.slice(-5), [...(fields.element.ply.stress_xy[centre][1] as number[]).map(String), "", ""]); // ply 2 in the laminate axes; a membrane has no τxz, τyz
});

test("each ply's stress is offered in the laminate axes beside its fibre axes, element values by their Ansys names (ADR-0066 amendment 3)", () => {
  // a membrane coupon: σx σy τxy of every ply, as the package wrote them; no shear through the thickness to offer
  const options = Object.fromEntries(fieldOptions(fields).map((o) => [o.id, o]));
  for (const id of ["SX", "SY", "SXY"]) {
    assert.equal(options[id].group, "Ply stress, laminate axes", id);
    assert.equal(options[id].elementOnly, true, id);
    assert.equal(options[id].perPly, true, id);
  }
  assert.equal(options.SX.label, "Ply stress σx");
  assert.equal(options.SXY.label, "Ply shear stress τxy");
  assert.equal(options.SXZ, undefined);
  const k = 4; // ply 4, the 90 deg ply of [45/0/-45/90]s: its σx is its σ₁ turned to the laminate axes, a value of its own
  const sy = valuesFor(fields, { ...DEFAULT_CHOICE(fields), id: "SY", ply: k, averaged: true });
  assert.equal(sy.by, "element", "no display average is written for the laminate axes, whatever the switch says");
  assert.deepEqual(sy.values, fields.element.ply.stress_xy.map((plies) => (plies[k - 1] as number[])[1]));
  assert.equal(sy.label, "Ply stress σy (ply 4, 90°)");
  assert.equal(sy.range, null); // a job solved before their ends were written: the viewer's own ends
  const centre = fields.summary.gauge_centre!.element;
  const table = probeTable(fields, centre);
  const row = table.rows[k - 1];
  assert.deepEqual(row.laminate, [...(fields.element.ply.stress_xy[centre][k - 1] as number[]), null, null]);
  assert.equal(LAMINATE_COLUMNS.length, row.laminate.length);
  assert.match(table.laminateNote, /laminate axes x and y; .*τxz and τyz are not modelled/);
  // the axes do not turn with the ply: the 0 deg ply's fibres run along the coupon's length y, so its σy is its σ₁ and its σx its σ₂
  const zero = table.rows[1];
  assert.equal(zero.angle, 0);
  assert.deepEqual([zero.laminate[1], zero.laminate[0]], [zero.values[0], zero.values[1]]);
  assert.ok(Math.abs(zero.laminate[1]!) > 100 * Math.abs(zero.laminate[0]!)); // pulled along y
});

test("a job solved before the invariants were written shows no invariant option and the probe leaves them blank", () => {
  const older = JSON.parse(JSON.stringify(fields)) as Fields;
  delete older.element.ply.invariants;
  assert.equal(fieldOptions(older).some((o) => o.id === "tresca"), false);
  assert.equal(probeTable(older, 0).rows[0].values[4], null);
});

test("a shell's shear stress through the thickness is shown per ply and face and probed as S13 and S23 (ADR-0053 amendment 2)", () => {
  const plate = JSON.parse(readFileSync("tests/fixtures/studio-plate/fields.json", "utf8")) as Fields;
  assert.equal(fieldOptions(plate).some((o) => o.id === "S13"), false); // a plate solved before them: no option, the probe leaves them blank
  assert.deepEqual(probeTable(plate, 0).rows[0].values.slice(12), [null, null]);
  // the arrays as the fea package writes them: element -> ply -> face (bottom, top) -> [S13, S23]
  const shear = plate.element.strain.map((_, e) => [[[0, 0], [e + 0.5, -(e + 0.25)]]]);
  plate.element.ply.transverse_shear_12 = shear;
  plate.nodal.averages.ply_transverse_shear_12 = plate.nodal.displacement.map(() => [[[0, 0], [1, -1]]]);
  (plate.ranges as Record<string, unknown>).S13 = { element: [[[0, 0], [0.5, 9]]], nodal: [[[0, 0], [1, 1]]] };
  const options = Object.fromEntries(fieldOptions(plate).map((o) => [o.id, o]));
  assert.equal(options.S13.label, "Ply transverse shear stress τ₁₃");
  assert.equal(options.S23.perFace, true);
  const top = valuesFor(plate, { ...DEFAULT_CHOICE(plate), id: "S13", ply: 1, face: 1, averaged: false });
  assert.deepEqual(top.values, shear.map((plies) => plies[0][1][0]));
  assert.deepEqual(top.range, [0.5, 9]);
  const averaged = valuesFor(plate, { ...DEFAULT_CHOICE(plate), id: "S23", ply: 1, face: 1, averaged: true });
  assert.equal(averaged.by, "node");
  assert.equal(averaged.values[0], -1);
  const row = probeTable(plate, 2).rows[1]; // ply 1, top face
  assert.deepEqual(row.values.slice(12), [2.5, -2.25]);
  assert.match(probeTable(plate, 2).note, /S13 and S23 from the shear forces/);
});

test("a shell's shear through the thickness is offered and probed in the laminate axes too, τxz and τyz per ply and face (ADR-0066 amendment 3)", () => {
  const plate = JSON.parse(readFileSync("tests/fixtures/studio-plate/fields.json", "utf8")) as Fields;
  assert.equal(fieldOptions(plate).some((o) => o.id === "SXZ"), false); // a plate solved before them: σx σy τxy only
  assert.deepEqual(probeTable(plate, 0).rows[0].laminate.slice(3), [null, null]);
  // the arrays as the fea package writes them: element -> ply -> face (bottom, top) -> [τxz, τyz]
  const shear = plate.element.strain.map((_, e) => [[[0, 0], [-(e + 0.5), e + 0.75]]]);
  plate.element.ply.transverse_shear_xy = shear;
  (plate.ranges as Record<string, unknown>).SXZ = { element: [[[0, 0], [-256, -0.5]]] };
  const options = Object.fromEntries(fieldOptions(plate).map((o) => [o.id, o]));
  assert.deepEqual(fieldOptions(plate).filter((o) => o.group === "Ply stress, laminate axes").map((o) => o.id), LAMINATE_COLUMNS);
  assert.equal(options.SXZ.label, "Ply transverse shear stress τxz");
  assert.equal(options.SYZ.perFace, true);
  const top = valuesFor(plate, { ...DEFAULT_CHOICE(plate), id: "SXZ", ply: 1, face: 1, averaged: true });
  assert.equal(top.by, "element");
  assert.deepEqual(top.values, shear.map((plies) => plies[0][1][0]));
  assert.deepEqual(top.range, [-256, -0.5]);
  assert.equal(top.label, "Ply transverse shear stress τxz (ply 1, 0°, top face)");
  const sx = valuesFor(plate, { ...DEFAULT_CHOICE(plate), id: "SX", ply: 1, face: 0, averaged: false });
  assert.deepEqual(sx.values, plate.element.ply.stress_xy.map((plies) => (plies[0] as number[][])[0][0]));
  const row = probeTable(plate, 2).rows[1]; // ply 1, top face
  assert.deepEqual(row.laminate, [...(plate.element.ply.stress_xy[2][0] as number[][])[1], -2.5, 2.75]);
  assert.match(probeTable(plate, 2).laminateNote, /laminate axes x and y, bottom and top face of each ply\. τxz and τyz from the shear forces/);
});

test("the ply table shows round-off beside a quantity's largest size in the model as 0, and the CSV keeps it as written (ADR-0066 amendment 3)", () => {
  const plate = JSON.parse(readFileSync("tests/fixtures/studio-plate/fields.json", "utf8")) as Fields;
  // a shell's shear through the thickness as the package writes it, the mid-plane of element 3's ply 1 left with a solve's round-off
  plate.element.ply.transverse_shear_xy = plate.element.strain.map((_, e) => [[[0, 0], [-(e + 0.5), e === 3 ? 3.163e-17 : e + 0.75]]]);
  const scales = probeScales(plate);
  assert.equal(probeScales(plate), scales, "read once per result");
  const sx = plate.element.ply.stress_xy.flatMap((plies) => plies.flatMap((faces) => (faces as number[][]).map((f) => Math.abs(f[0]))));
  assert.equal(scales.laminate[0], Math.max(...sx)); // the largest |σx| over every element, ply and face
  assert.equal(scales.laminate[3], plate.element.strain.length - 0.5); // the largest |τxz| over every element, ply and face
  assert.equal(scales.laminate[4], plate.element.strain.length - 0.25);
  const row = probeTable(plate, 3).rows[1]; // ply 1, top face
  assert.equal(row.laminate[4], 3.163e-17);
  assert.equal(shownValue(row.laminate[4], scales.laminate[4]), 0);
  assert.equal(shownValue(row.laminate[3], scales.laminate[3]), -3.5, "a value the nine figures resolve is shown as written");
  assert.equal(shownValue(1e-6, 1), 1e-6);
  assert.equal(shownValue(-0.5 * ROUND_OFF, 1), 0);
  assert.equal(shownValue(null, 1), null);
  assert.match(probeCsv(plate, probeTable(plate, 3)), /3\.163e-17/);
  // a quantity zero everywhere stays 0, and one the result does not hold has no scale to judge by
  assert.equal(shownValue(0, 0), 0);
  assert.equal(scales.values[12], 0); // τ₁₃ is not written for this plate
});
