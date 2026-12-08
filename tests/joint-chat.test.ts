import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { jointAnswer, jointPlace, jointPlaceAnswer, jointQuestion, routeJointAsk, withPlaceAsked } from "../lib/joint-chat";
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

// ADR-0184 amendment 4: answers on the result, at a place named in words and for each step

const AT: { joint: { stations?: unknown }; report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-at.json", "utf8"));

test("a place is read in words as the engine takes it, and a load is never a place", () => {
  assert.deepEqual(jointPlace("the shear at the middle of step 2", 4), { step: 2, fraction: 0.5 });
  assert.deepEqual(jointPlace("step 3's end", 4), { step: 3, fraction: 1 });
  assert.deepEqual(jointPlace("at the joint's far end", 4), { step: 4, fraction: 1 });
  assert.deepEqual(jointPlace("at the tip", 4), { step: 1, fraction: 0 });
  assert.deepEqual(jointPlace("x = 12", 4), { x: 12 }, "no unit: the table's own");
  assert.deepEqual(jointPlace("what force at 0.5 inches?", 4), { x: 0.5, unit: "in" });
  assert.deepEqual(jointPlace("0.3 in from the start", 4), { x: 0.3, unit: "in" });
  for (const text of ["at 250 N/mm", "at 0.3 in step 2", "the bondline is 0.2 mm thick", "where is the shear stress highest?"]) assert.equal(jointPlace(text, 4), undefined, text);
  // a place question is the page's, asked of the calculation, model or not; a sentence that states a joint and asks at a place is the planner's
  for (const reads of [true, false]) assert.equal(routeJointAsk("what is the shear stress at the middle of step 2?", reads).route, "joint-place");
  assert.equal(routeJointAsk("make the middle of step 2 thicker", true).route, "joint-plan");
  assert.equal(routeJointAsk("A strap is stepped onto a laminate over 3 steps of 10 mm, 2 mm at the end of step 3, 300 N/mm. What is the shear at the middle of step 2?", true).route,
    "joint-plan");
  // the table asked with: the joint the page holds and that one place, nothing else changed
  const held = { units: "mm-MPa", steps: [{}, {}], stations: { divisions: 4 } };
  assert.deepEqual(withPlaceAsked(held, "shear at the end of step 1?"), { ...held, stations: { divisions: 4, at: [{ step: 1, fraction: 1 }] } });
  assert.equal(withPlaceAsked(held, "where is the shear stress highest?"), null);
  assert.deepEqual(held.stations, { divisions: 4 }, "the table held is not changed");
});

test("at a place the answer is the engine's value there, under the load or at the elastic limit, with each adherend's force", () => {
  assert.deepEqual(AT.joint.stations, { at: [{ step: 2, fraction: 0.5 }] });
  const shear = jointPlaceAnswer(AT.report, "what is the shear stress at the middle of step 2?");
  assert.equal(shear.heading, "4.773 MPa, at the middle of step 2 (12 mm)");
  assert.deepEqual(shear.lines, ["The shear stress in the adhesive there, at 250 N/mm, by hand.",
    "Each adherend's force there: the left laminate 150.6 N/mm, the right laminate 99.37 N/mm."]);
  const forces = jointPlaceAnswer(AT.report, "what force does each adherend carry at the middle of step 2?");
  assert.equal(forces.heading, "Forces at the middle of step 2 (12 mm)");
  assert.equal(jointPlaceAnswer(AT.report, "at its elastic limit, the shear at the middle of step 2").heading, "7.372 MPa, at the middle of step 2 (12 mm)");
  // the held answer, with no place asked for, says so rather than answering another place
  assert.equal(jointPlaceAnswer(EXAMPLE.report, "the shear at the middle of step 2").kind, "help");
});

test("each step's load is the engine's, the most named with a tie kept, and the shear at every station listed", () => {
  const each = jointAnswer("steps", EXAMPLE.report, "how much load does each step transfer?");
  assert.equal(each.heading, "The load each step passes, at 250 N/mm");
  assert.deepEqual(each.lines.slice(1), ["Step 1: 72.18 N/mm", "Step 2: 52.82 N/mm", "Step 3: 52.82 N/mm", "Step 4: 72.18 N/mm"]);
  assert.equal(jointAnswer("steps", EXAMPLE.report, "which step carries the most load").heading, "Steps 1 and 4 pass the most: 72.18 N/mm each");
  assert.equal(jointAnswer("steps", EXAMPLE.report, "how much does step 2 pass?").heading, "52.82 N/mm, through step 2");
  assert.equal(jointQuestion("how much load does each step transfer?"), "steps", "not the limit's “how much load”");
  assert.equal(jointQuestion("what force does each adherend carry at every step?"), "forces");
  const stations = jointAnswer("stations", EXAMPLE.report, "show me the shear stress along the bondline");
  assert.equal(stations.lines.length, EXAMPLE.report.adhesives[0].at_load!.stations.length);
  assert.equal(stations.lines[0], "start of step 1 (0 mm): 22.66 MPa");
  // with no load, at each adhesive's elastic limit
  assert.match(jointAnswer("steps", LIMIT.report, "how much load does each step pass?").heading, /^The load each step passes, at its elastic limit, 386\.1 N\/mm$/);
});


// The adherends' plies (ADR-0184 amendment 6): "which ply fails first?" is the page's, answered from the engine's ply check.
test("which ply fails first is read in plain words, typos and another program's words, model or not", () => {
  for (const reads of [true, false]) {
    for (const ask of ["which ply fails first in the joint?", "whcih ply breaks first", "what is the tsai-wu in the adherends?", "first ply failure load?"]) {
      assert.deepEqual([ask, routeJointAsk(ask, reads).route, routeJointAsk(ask, reads).asks], [ask, "joint-answer", "ply"]);
    }
  }
  assert.equal(jointQuestion("where is the shear stress highest?"), "peak", "the adhesive's peak stays the adhesive's");
});

test("the first ply is named with its load, where, by which criterion, its stresses, a ply tied with it and the adhesive's limit beside it", () => {
  const said = jointAnswer("ply", EXAMPLE.report, "which ply fails first?");
  assert.equal(said.heading, "Ply 4 (90°) of the right laminate fails first, at 815.2 N/mm");
  const text = said.lines.join("\n");
  assert.match(text, /In step 1, at its end \(8 mm\), where it carries 72\.18 N\/mm: transverse tension by maximum stress; strength ratio 3\.261 on the 250 N\/mm stated\./);
  assert.match(text, /across them/);
  assert.match(text, /Tied with ply 4 \(90°\) of the left laminate in step 4\./);
  assert.match(text, /Before it, the adhesive reaches its elastic limit, at 386\.1 N\/mm\./);
  assert.match(text, /held flat/);
  // with no load, the load it fails at is worked on one unit of load
  assert.match(jointAnswer("ply", LIMIT.report, "which ply fails first?").lines.join("\n"), /one unit of load/);
});

test("a criterion named that is not the check's is said so first, with where it is chosen; no ply check says how to state one", () => {
  const said = jointAnswer("ply", EXAMPLE.report, "what is the tsai-wu in the plies?");
  assert.equal(said.heading, "Not by Tsai-Wu: the plies are checked by maximum stress");
  assert.match(said.lines[0], /Choose Tsai-Wu under Check in the model tree to check them by it, with its interaction term f12\*\./);
  const bare = { ...EXAMPLE.report, adhesives: EXAMPLE.report.adhesives.map((a) => ({ ...a, plies: null })) };
  const none = jointAnswer("ply", bare, "which ply fails first?");
  assert.equal(none.kind, "help");
  assert.equal(none.heading, "No ply is checked: the adherends are stated by their modulus");
});
