import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { jointAnswer, jointQuestion, routeJointAsk } from "../lib/joint-chat";
import { kindReports, kindViews, waitingWords } from "../lib/plan-kinds";
import { readJointPlanApproval, readPlanOutput } from "../lib/studio-api";
import type { JointReport } from "../lib/joint";

// The bonded joint's chat (ADR-0184 amendment 2): who answers a message, the page's words for a question of the result, and the
// planner's contract (tests/fixtures/planner/joint-*.json, written by api/tests/test_joint_planner.py from the API's own answers).

const EXAMPLE: { report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf8"));
const LIMIT: { report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-limit.json", "utf8"));
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));

test("a question of the result is the page's, model or not; a sentence that states or changes the joint is the planner's where a model reads", () => {
  for (const reads of [true, false]) {
    assert.equal(routeJointAsk("where is the shear stress highest?", reads).route, "joint-answer");
    assert.equal(routeJointAsk("what is the elastic limit load?", reads).asks, "limit");
    assert.equal(routeJointAsk("and the peel stress?", reads).asks, "outside");
  }
  assert.equal(routeJointAsk("make the bondline 0.2 mm", true).route, "joint-plan");
  assert.equal(routeJointAsk("make the bondline 0.2 mm", false).route, "joint-help");
  assert.equal(routeJointAsk("is the peak shear under 30 MPa?", true).route, "joint-plan", "a number: the planner reads it");
  assert.equal(routeJointAsk("what's the weather?", false).route, "joint-help");
  assert.equal(jointQuestion("what force does each adherend carry?"), "forces");
});

test("the page's answers are the engine's numbers, short, and never call the joint strong", () => {
  const peak = jointAnswer("peak", EXAMPLE.report);
  assert.equal(peak.heading, "22.66 MPa, at the start of step 1 (0 mm)");
  assert.deepEqual(peak.lines, ["The largest shear stress in the adhesive, at 250 N/mm, by hand."]);
  const yes = jointAnswer("limit", EXAMPLE.report, "is it still elastic at this load?");
  assert.equal(yes.heading, "Yes, it stays elastic at 250 N/mm");
  assert.match(yes.lines.join(" "), /It is not the joint's strength/);
  assert.equal(jointAnswer("limit", EXAMPLE.report).heading, "386.1 N/mm, the elastic limit load");
  // with no load each adhesive is answered at its own elastic limit
  assert.match(jointAnswer("peak", LIMIT.report).lines[0], /at its elastic limit, 386\.1 N\/mm/);
  const forces = jointAnswer("forces", EXAMPLE.report);
  assert.equal(forces.lines.at(-1), "At 32 mm: left laminate 0 N/mm, right laminate 250 N/mm");
  assert.equal(jointAnswer("outside", null).heading, "Not in this calculation");
  assert.equal(jointAnswer("peak", null).kind, "help");
  for (const said of [peak, yes, forces]) {
    assert.ok(said.heading.length <= 60, said.heading);
    assert.doesNotMatch([said.heading, ...said.lines].join(" "), /\b(?:safe|strong enough|certified)\b/i);
  }
});

test("a joint's plan and its approval are read as the API answers them, and only its answers are the page's to report", () => {
  const proposed = readPlanOutput(planner("joint-plan-proposed"));
  assert.equal(proposed.kind, "joint");
  assert.deepEqual(proposed.steps.map((s) => s.tool), ["describe", "answer"]);
  assert.match(proposed.steps[0].line ?? "", /^State the joint anew: in US/);
  assert.equal(waitingWords(proposed), "The joint is described and worked by hand now: a moment. Stay on this page.");
  const approval = readJointPlanApproval(planner("joint-approve"));
  assert.equal(approval.joint.units, "US");
  assert.equal(approval.report.adhesives.length, 1);
  const views = kindViews(approval.plan, { approved: true, check: null, answers: { 2: { state: "done", heading: "x", more: [], note: null } } });
  assert.deepEqual(kindReports("joint", views, {}).map((r) => r.n), [2], "the description is the server's");
  assert.throws(() => readJointPlanApproval({ plan: approval.plan }), /could not be read/);
});
