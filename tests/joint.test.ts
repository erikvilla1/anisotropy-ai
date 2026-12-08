import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import {
  adhesiveLine, boundaryName, EXAMPLE_JOINT, firstPlyLine, forcesTable, hasPlies, layupAt, layupText, pliesTable, readLayup, JOINT_LEAVES_OUT, jointHeadline, readKeptJoint, stepLoadsTable, valueAt, withAdhesiveAdded,
  withAdhesiveRemoved, withStepAdded, withStepRemoved, withValue, type JointReport, type JointState,
} from "../lib/joint";
import { shown } from "../lib/repair";

// The bonded joint's table and words (ADR-0184): the page edits the engine's table and words its answer; it computes no number.

test("a value is set and emptied at its path, and an emptied load or stations table leaves the table", () => {
  const set = withValue(EXAMPLE_JOINT, "steps.1.length", 12);
  assert.equal(valueAt(set, "steps.1.length"), 12);
  assert.equal(valueAt(EXAMPLE_JOINT, "steps.1.length"), 8, "the example is never changed in place");
  const emptied = withValue(set, "steps.1.length", undefined);
  assert.equal("length" in emptied.steps[1], false, "the engine says what is missing");
  const noLoad = withValue(EXAMPLE_JOINT, "applied.load", undefined);
  assert.equal("applied" in noLoad, false, "no load: each adhesive is answered at its own limit");
  const divided = withValue(EXAMPLE_JOINT, "stations.divisions", 4);
  assert.deepEqual(divided.stations, { divisions: 4 });
  assert.equal("stations" in withValue(divided, "stations.divisions", undefined), false);
  assert.equal(valueAt(withValue(EXAMPLE_JOINT, "adherends.load_out.modulus", 70000), "adherends.load_out.modulus"), 70000);
  assert.equal(withValue(EXAMPLE_JOINT, "units", "US").units, "US");
});

test("steps and adhesives are added after the last and taken out, never the last one", () => {
  const more = withStepAdded(EXAMPLE_JOINT);
  assert.equal(more.steps.length, EXAMPLE_JOINT.steps.length + 1);
  assert.deepEqual(more.steps.at(-1), EXAMPLE_JOINT.steps.at(-1));
  assert.equal(withStepRemoved(more, 0).steps[0].load_in_thickness, EXAMPLE_JOINT.steps[1].load_in_thickness);
  const one = { ...EXAMPLE_JOINT, steps: [EXAMPLE_JOINT.steps[0]] };
  assert.equal(withStepRemoved(one, 0).steps.length, 1);
  const two = withAdhesiveAdded(EXAMPLE_JOINT);
  assert.equal(two.adhesives.length, 2);
  assert.equal(two.adhesives[1].name, undefined, "a new adhesive takes the last one's values but not its name");
  assert.equal(two.adhesives[1].shear_modulus, EXAMPLE_JOINT.adhesives[0].shear_modulus);
  assert.equal(withAdhesiveRemoved(EXAMPLE_JOINT, 0).adhesives.length, 1);
});

test("a kept joint is read back, and anything else is none", () => {
  const kept = readKeptJoint(JSON.stringify({ title: "Splice", joint: EXAMPLE_JOINT }));
  assert.deepEqual(kept, { title: "Splice", joint: EXAMPLE_JOINT });
  assert.equal(readKeptJoint(null), null);
  assert.equal(readKeptJoint("not json"), null);
  assert.equal(readKeptJoint(JSON.stringify({ joint: { ...EXAMPLE_JOINT, units: "cubits" } })), null);
  assert.equal(readKeptJoint(JSON.stringify({ joint: { ...EXAMPLE_JOINT, steps: "four" } })), null);
});

const state = (load: number, peak: number): JointState => ({
  load, peak_shear: { value: peak, step: 1, end: "start", x: 0 }, stations: [], boundaries: [], curve: [],
});
const report = (adhesives: JointReport["adhesives"]): JointReport => ({
  units: { force: "N/mm", stress: "MPa", length: "mm", modulus: "MPa" }, adherends: { load_in: null, load_out: null }, length: 32, divisions: 1, adhesives,
});

test("the headline names the adhesive that reaches its limit first and says where the load stands beside it", () => {
  const one = report([{ name: "film", at_load: state(250, 30), elastic_limit_load: 290, at_limit: state(290, 35) }]);
  assert.equal(jointHeadline(one), "The adhesive stays elastic at 250 N/mm: its elastic limit is 290 N/mm");
  assert.equal(adhesiveLine(one.adhesives[0], one), "largest shear stress 30 MPa at the start of step 1 (0 mm); elastic limit 290 N/mm");
  const two = report([one.adhesives[0], { name: null, at_load: state(250, 40), elastic_limit_load: 200, at_limit: state(200, 32) }]);
  assert.equal(jointHeadline(two), "Adhesive 2 is past its elastic limit at 250 N/mm: the limit is 200 N/mm");
  const both = report([one.adhesives[0], { ...two.adhesives[1], elastic_limit_load: 260 }]);
  assert.equal(jointHeadline(both), "Every adhesive stays elastic at 250 N/mm: the lowest elastic limit is Adhesive 2's, 260 N/mm");
  const noLoad = report([{ name: "film", at_load: null, elastic_limit_load: 290, at_limit: state(290, 35) }]);
  assert.equal(jointHeadline(noLoad), "The adhesive's elastic limit is 290 N/mm");
  const noStrength = report([{ name: "film", at_load: state(250, 30), elastic_limit_load: null, at_limit: null }]);
  assert.match(jointHeadline(noStrength), /no adhesive has a shear strength/);
  assert.match(adhesiveLine(noStrength.adhesives[0], noStrength), /no elastic limit: its shear strength is not stated$/);
});

test("what the answer leaves out names peel, the offset's bending and a yielding adhesive", () => {
  const said = JOINT_LEAVES_OUT.join(" ").toLowerCase();
  for (const word of ["peel", "bending", "yields", "through the bondline's thickness"]) assert.ok(said.includes(word), word);
});

// the engine's answers to the page's example (scripts/joint-fixtures.py, checked against the API by api/tests/test_joints_api.py)
const answered = (name: string) => (JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")) as { report: JointReport }).report;

test("every adhesive's forces at the steps' boundaries and each step's load are shown, a column for each, in the engine's numbers (amendment 5)", () => {
  const one = answered("example-answer");
  const forces = forcesTable(one, "load")!;
  assert.deepEqual(forces.head, ["From the start (mm)", "Boundary", "left laminate (N/mm)", "right laminate (N/mm)"]);
  assert.equal(forces.caption, "Each adherend's force per unit width at the steps' boundaries, under the load stated.");
  const boundaries = one.adhesives[0].at_load!.boundaries;
  assert.deepEqual(forces.rows, boundaries.map((b, k) => [shown(b.x), boundaryName(k, 4), shown(b.load_in_force), shown(b.load_out_force)]));
  assert.deepEqual(forces.rows.map((r) => r[1]), ["Start of step 1", "Between steps 1 and 2", "Between steps 2 and 3", "Between steps 3 and 4", "End of step 4"]);
  assert.equal(forcesTable(answered("example-limit"), "limit")!.caption, "Each adherend's force per unit width at the steps' boundaries, at film adhesive's elastic limit load.");
  assert.equal(forcesTable(answered("example-limit"), "load"), null, "no load stated: nothing to show under it");

  const two = answered("example-two-adhesives");
  const both = forcesTable(two, "limit")!;
  // several adhesives: each adherend heads a group, an adhesive's column under it, so the table stays narrow
  assert.deepEqual(both.head, ["From the start (mm)", "Boundary", "film adhesive", "paste adhesive", "film adhesive", "paste adhesive"]);
  assert.deepEqual(both.groups, [{ label: "left laminate (N/mm)", span: 2 }, { label: "right laminate (N/mm)", span: 2 }]);
  assert.equal(forces.groups, undefined, "one adhesive: one row of heads");
  assert.equal(both.caption, "Each adherend's force per unit width at the steps' boundaries, each adhesive at its own elastic limit load.");
  both.rows.forEach((row, k) => assert.deepEqual(row.slice(2), [...two.adhesives.map((a) => shown(a.at_limit!.boundaries[k].load_in_force)),
    ...two.adhesives.map((a) => shown(a.at_limit!.boundaries[k].load_out_force))]));
  assert.equal(forcesTable(two, "load")!.caption, "Each adherend's force per unit width at the steps' boundaries, under the load stated, with each adhesive.");

  const loads = stepLoadsTable(two, "load")!;
  assert.deepEqual(loads.head, ["Step", "film adhesive (N/mm)", "paste adhesive (N/mm)"]);
  assert.equal(loads.caption, "The load each step passes from left laminate to right laminate, per unit width, under the load stated, with each adhesive.");
  assert.deepEqual(loads.rows, [0, 1, 2, 3].map((k) => [String(k + 1), ...two.adhesives.map((a) => shown(a.at_load!.step_loads![k].load))]));
  assert.deepEqual(stepLoadsTable(one, "load")!.head, ["Step", "Load passed (N/mm)"]);
  // an answer that does not report the steps' loads shows no table for them
  const older = { ...one, adhesives: one.adhesives.map((a) => ({ ...a, at_load: { ...a.at_load!, step_loads: undefined } })) };
  assert.equal(stepLoadsTable(older, "load"), null);
  // an adherend with no name is named by its role
  const unnamed = { ...one, adherends: { load_in: null, load_out: null } };
  assert.match(stepLoadsTable(unnamed, "load")!.caption, /^The load each step passes from the load-in adherend to the load-out adherend,/);
});

// The adherends' plies (ADR-0184 amendment 6): a layup as typed, kept as a list at its path, and the engine's ply check worded.
test("a layup reads as typed: commas, slashes, ± and a mirrored half; anything else does not read", () => {
  assert.deepEqual(readLayup("0, 45, -45, 90"), [0, 45, -45, 90]);
  assert.deepEqual(readLayup("[0/±45/90]s"), [0, 45, -45, 90, 90, -45, 45, 0]);
  assert.deepEqual(readLayup("[0 / −45]"), [0, -45]);
  assert.equal(readLayup("0, 45, 100"), null, "past 90 degrees");
  assert.equal(readLayup("zero, ninety"), null);
  assert.equal(readLayup("  "), null);
  assert.equal(layupText([45, -45]), "45, −45");
});

test("a layup is set at its path as a list, the example kept as it was; an empty check leaves the table", () => {
  const set = withValue(EXAMPLE_JOINT, "adherends.load_in.layup", [0, 90]);
  assert.deepEqual(layupAt(set, "adherends.load_in.layup"), [0, 90]);
  assert.equal(layupAt(EXAMPLE_JOINT, "adherends.load_in.layup")?.length, 16, "the example is never changed in place");
  assert.ok(hasPlies(EXAMPLE_JOINT, "load_out"));
  assert.deepEqual(layupAt(EXAMPLE_JOINT, "steps.1.load_in_layup"), [45, 0, -45, 90, 45, 0, -45, 90, 90, -45, 0, 45]);
  const checked = withValue(EXAMPLE_JOINT, "check.criterion", "tsai_wu");
  assert.deepEqual(checked.check, { criterion: "tsai_wu" });
  assert.equal(withValue(checked, "check.criterion", undefined).check, undefined, "an empty check leaves the table");
});

test("the first ply is worded from the engine's check: its place, load, step end, mode and criterion, and each step listed", () => {
  const report = answered("example-answer");
  assert.equal(firstPlyLine(report), "First ply to fail: ply 4 (90°) of the right laminate, at 815.2 N/mm, at the end of step 1 (8 mm): transverse tension by maximum stress");
  const table = pliesTable(report)!;
  assert.equal(table.caption, "Each step's plies, checked at both its ends by maximum stress, under the load stated: the ply nearest its strength in each adherend, with the load it reaches it at.");
  assert.equal(table.rows.length, 8);
  assert.deepEqual(table.rows[0], ["1", "start, 0", "left laminate", "250", "4 of 16 (90°)", "transverse tension", "3.766", "941.4"]);
  // with no load, the ratio is on one unit of load and is left out: the load it fails at says it
  const unloaded = pliesTable(answered("example-limit"))!;
  assert.ok(!unloaded.head.includes("Strength ratio"));
  assert.equal(unloaded.rows[1].at(-1), "815.2");
  const bare = { ...report, adhesives: report.adhesives.map((a) => ({ ...a, plies: null })) };
  assert.equal(firstPlyLine(bare), null);
  assert.equal(pliesTable(bare), null);
});
