/** What an answer was worked with (lib/worked-with.ts, ADR-0135 amendment 2, ADR-0184 amendment 19). */
import assert from "node:assert/strict";
import { test } from "node:test";
import { EXAMPLE_JOINT, withValue as jointWith, type JointTable } from "../lib/joint";
import { EXAMPLE_REPAIR, EXTERNAL_REPAIR, withValue } from "../lib/repair";
import { exampleJointSaid, exampleRepairSaid, lastStopped } from "../lib/worked-with";

test("a page still on its example says so whole, for either kind of repair and the joint", () => {
  for (const said of [exampleRepairSaid(EXAMPLE_REPAIR), exampleRepairSaid(EXTERNAL_REPAIR)]) assert.match(said!, /our example repair, not yours/);
  assert.match(exampleJointSaid(EXAMPLE_JOINT)!, /our example joint, not yours/);
});

test("a repair stated in part names only what is still the example's", () => {
  const loaded = withValue(withValue(EXAMPLE_REPAIR, "applied.load", 260), "adhesive.shear_modulus", 640);
  const said = exampleRepairSaid(loaded)!;
  assert.match(said, /^Still our example's: the laminate's ply material, the laminate's layup and the steps\./);
  assert.ok(!said.includes("adhesive") && !said.includes("load"));
});

test("a joint of its own says nothing, and one kept through a change of units is still the example's", () => {
  const own: JointTable = { units: "US", adherends: { load_in: { modulus: 7.5 }, load_out: { modulus: 29 } }, steps: [{ length: 0.4, load_in_thickness: 0.12, load_out_thickness: 0.04 }],
    adhesives: [{ shear_modulus: 65, thickness: 0.006 }], applied: { load: 2500 } };
  assert.equal(exampleJointSaid(own), null);
  assert.match(exampleJointSaid(jointWith(EXAMPLE_JOINT, "applied.load", 300))!, /the adherends' moduli, the steps and the adhesive\. The answer is worked with them/);
  const inches: JointTable = { ...own, adhesives: [{ shear_modulus: 101.5264, thickness: 0.00590551, shear_strength: 5.07632 }] };
  assert.equal(exampleJointSaid(inches), "Still our example's: the adhesive. The answer is worked with it, so set it if yours differs.");
});

test("a last request is stopped when nothing of it reached the page", () => {
  const plan = (state: string, stage = "proposed") => ({ plan: { state }, stage }) as never;
  const request = (state: string) => ({ state }) as never;
  assert.equal(lastStopped([]), null);
  assert.equal(lastStopped([{ id: 1, role: "user" }, { id: 2, role: "plan", flow: plan("refused") }, { id: 3, role: "assistant" }]), 2);
  assert.equal(lastStopped([{ id: 2, role: "plan", flow: plan("refused") }, { id: 4, role: "plan", flow: plan("proposed") }]), null);
  assert.equal(lastStopped([{ id: 5, role: "problem" }]), 5);
  assert.equal(lastStopped([{ id: 6, role: "request", request: request("stopped"), flows: {} }]), 6);
  assert.equal(lastStopped([{ id: 6, role: "request", request: request("stopped"), flows: { 1: plan("done", "approved") } }]), null, "a stage before it was applied");
  assert.equal(lastStopped([{ id: 7, role: "request", request: request("question"), flows: {} }]), null);
});
