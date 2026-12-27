import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { askedStep, askedStress, inPlies, pliesWords, stressWords } from "../lib/asked-stress";
import { jointAnswer, jointQuestion } from "../lib/joint-chat";
import type { JointReport } from "../lib/joint";
import { partPlanAnswer } from "../lib/part-page";
import { EXAMPLE_REPAIR } from "../lib/repair";
import { readRepairAsk, repairAnswer, type RepairHeld } from "../lib/repair-chat";
import type { PartMap, PartResult } from "../lib/studio-api";
import { readWingAsk, wingAnswer } from "../lib/wing-chat";

// A question of one stress is answered with that stress, or told it is not kept, on every page (ADR-0099 amendment 14, ADR-0128
// amendment 3, ADR-0136 amendment 7, ADR-0184 amendment 18, ADR-0198 amendment 5).
const fixture = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));

test("a question's direction, sign, plies and angles are read, and nothing is where it names none", () => {
  const none = { component: null, sense: null, plies: null, angles: null };
  for (const [question, asked] of [
    ["largest shear stress", { component: "shear" }], ["largest compressive stress", { sense: "compression" }], ["largest tension along the fibres", { component: "fibre", sense: "tension" }],
    ["peak interlaminar shear", { component: "through" }], ["max stress in ply 3", { plies: [3] }], ["stress in plies 2 to 4", { plies: [2, 3, 4] }],
    ["the 90 degree plies", { angles: [90] }], ["the 0/90 plies", { angles: [0, 90] }], ["the 45 plies", { angles: [45, -45] }], ["the -45 ply", { angles: [-45] }], ["the ±45° plies", { angles: [45, -45] }],
    ["ply 45°", { angles: [45, -45] }], ["the ninety-degree plies", { angles: [90] }],
  ] as const) assert.deepEqual(askedStress(question), { ...none, ...asked }, question);
  for (const question of ["what is the largest stress?", "largest stress under the tensile load", "the 8 plies", "largest stress in the 24 ply laminate", "peak stress at 90 mm"]) assert.equal(askedStress(question), null, question);
  assert.equal(pliesWords({ plies: null, angles: [0, 45, -45] }), "the 0° and ±45° plies");
  assert.equal(stressWords({ component: "transverse", sense: "compression" }), "compression across the fibres");
  assert.ok(inPlies({ plies: null, angles: [90] }, 4, -90) && !inPlies({ plies: [2], angles: null }, 3, 0));
  assert.deepEqual(["in step 2", "the 3rd step", "at the last step", "each step"].map((q) => askedStep(q, 4)), [2, 3, 4, null]);
});

test("a part gives the stress asked, on the wall and in the ply asked, or says it is not kept", () => {
  const J = fixture("part-page/skin-panel-stresses");
  const find = (o: unknown, key: string): unknown => (!o || typeof o !== "object" ? null : key in o ? (o as Record<string, unknown>)[key]
    : Object.values(o).reduce<unknown>((got, v) => got ?? find(v, key), null));
  const result = (find(J, "part_result") ?? find(J, "result")) as PartResult & { result?: PartResult };
  const held = result.walls ? result : result.result!;
  const map = (find(J, "map") ?? { walls: held.walls.map((w) => ({ id: w.id, name: w.name, edges: [] })) }) as PartMap;
  const say = (q: string) => partPlanAnswer(q, held, map) as { state: string; heading: string; mark?: unknown };
  assert.match(say("what is the largest shear stress?").heading, /^−11\.87 MPa in-plane shear/);
  assert.match(say("largest compressive stress").heading, /^44\.1 MPa along the fibres, in compression/);
  assert.match(say("largest transverse stress").heading, /^10\.55 MPa across the fibres, in tension/);
  assert.match(say("max stress in ply 1").heading, /^188\.5 MPa/);
  assert.match(say("what is the largest stress?").heading, /^188\.5 MPa/);
  const other = say("what is the largest stress in the 90 degree plies?"); // the largest is in a 0 degree ply
  assert.ok(other.state === "failed" && /90° plies is not kept/.test(other.heading) && other.mark === null);
});

test("a wing answers a stress it keeps, and says when the one asked is not kept", () => {
  const W = fixture("wing/example-answer");
  const say = (q: string) => wingAnswer(readWingAsk(q), W.report, W.wing).heading;
  assert.match(say("largest compressive stress in the skin"), /^945\.2 MPa compression along the fibres/);
  assert.match(say("largest shear stress in the spar web"), /^42\.58 MPa in-plane shear/);
  assert.equal(say("what is the largest shear stress in the skin?"), "The largest in-plane shear is not kept");
  assert.equal(say("largest stress in the 90 degree plies of the skin"), "The largest stress in the 90° plies is not kept");
});

test("a repair gives the stress of the plies asked, and the shear of the step asked", () => {
  const held: RepairHeld = { repair: EXAMPLE_REPAIR, report: fixture("repair/example-answer").report, slice: fixture("repair/example-solve").report, sliceStale: false, needs: [] };
  const say = (q: string) => repairAnswer(readRepairAsk(q, "flush"), held).heading;
  assert.equal(say("largest shear stress in the plies"), "10.71 MPa in-plane shear, patch ply 4 (45°)");
  assert.equal(say("largest compressive stress in the plies"), "54.45 MPa compression along the fibres, patch ply 1 (90°)");
  assert.match(say("largest stress in the 90 degree plies"), /ply 5 \(90°\)$/);
  assert.match(say("largest stress in the patch plies"), /patch ply 4/);
  assert.equal(say("largest compressive stress in the 0 plies"), "No compression in the 0° plies where kept");
  assert.equal(say("what is the peak shear in step 3"), "2.565 MPa by hand, in step 3");
  assert.equal(say("what is the peak shear in step 9"), "There is no step 9");
  assert.equal(say("what is the largest shear stress in the adhesive"), "12.65 MPa by hand, at the inner end of the ledge of step 1");
});

test("a joint gives the shear of the step asked, and never answers an adherend's stress with the adhesive's", () => {
  const report = fixture("joint/example-answer").report as JointReport;
  const say = (q: string) => jointAnswer(jointQuestion(q), report, q).heading;
  assert.equal(say("what is the peak shear in step 2"), "11.09 MPa, in step 2");
  assert.equal(say("what is the peak shear in the last step?"), "22.66 MPa, in step 4");
  assert.equal(say("what is the peak shear in step 7"), "There is no step 7");
  // an adherend's own average stress is its load over its thickness (ADR-0184 amendment 46); a ply's own is not that, and is said not to be here
  for (const q of ["what is the largest stress in the titanium", "what is the largest normal stress in the adherend?"]) assert.equal(say(q), "144.4 MPa in the left laminate", q);
  assert.equal(say("what is the largest stress in the 0 degree plies"), "That stress is not in this answer: only each part's average is");
  for (const q of ["what is the peak stress", "what is the largest shear stress in the adhesive"]) assert.match(say(q), /^22\.66 MPa, at the start of step 1/, q);
});
