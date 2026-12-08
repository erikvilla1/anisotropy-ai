import assert from "node:assert/strict";
import test from "node:test";
import {
  adhesiveLine, EXAMPLE_JOINT, JOINT_LEAVES_OUT, jointHeadline, readKeptJoint, valueAt, withAdhesiveAdded, withAdhesiveRemoved, withStepAdded, withStepRemoved,
  withValue, type JointReport, type JointState,
} from "../lib/joint";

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
