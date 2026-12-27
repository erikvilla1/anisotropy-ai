import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { askedOf, atThatLoad, notThere, asksBondlineRatio, jointAnswer, jointPlace, jointPlaceAnswer, jointPlaces, jointPositions, jointQuestion, middleToo, routeJointAsk, withMiddle, withPlaceAsked } from "../lib/joint-chat";
import { type JointTable, forcesTable, jointCheckSaid, jointHeadline, positionHead, type JointCheck } from "../lib/joint";
import { shown } from "../lib/repair";
import { JOINT_PAGE_RUNS, kindReports, kindViews, readyToAnswer, waitingWords } from "../lib/plan-kinds";
import { readJoint, readRepair, routeStart } from "../lib/work-intent";
import { namedDesignStarts } from "../lib/part-start";
import { routeWorkspace } from "../lib/draft";
import { readJointCheckAsk, readJointPlanApproval, readPlanOutput } from "../lib/studio-api";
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
  assert.equal(approval.report!.adhesives.length, 1);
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
  assert.deepEqual(each.lines.slice(1, 5), ["Step 1: 72.18 N/mm", "Step 2: 52.82 N/mm", "Step 3: 52.82 N/mm", "Step 4: 72.18 N/mm"]);
  // and what those come to where the steps meet, with the stress there (ADR-0238)
  const { boundaries, stations: placed } = EXAMPLE.report.adhesives[0].at_load!;
  assert.match(each.lines[5], new RegExp(`carries ${shown(boundaries[1].load_out_force)}, ${shown(boundaries[2].load_out_force)} and ${shown(boundaries[3].load_out_force)} N/mm where the steps meet\\.$`));
  assert.ok(each.lines[6].startsWith(`The adhesive's shear stress at the steps' ends, in order: ${shown(Math.abs(placed[0].shear))}, `) && each.lines.length === 7, each.lines[6]);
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


test("a quantity asked at the elastic limit is that quantity, answered at the limit; the limit alone is still the limit (ADR-0184 amendment 6)", () => {
  // a plan's answer steps name the state they are asked in: the quantity decides, the state only where it is answered
  assert.equal(jointQuestion("what is the bondline's shear at every station at the elastic limit load, for each adhesive?"), "stations");
  assert.equal(jointQuestion("what shear does the adhesive see along the bondline at its elastic limit?"), "stations");
  assert.equal(jointQuestion("what force does each adherend carry at each step boundary at the elastic limit load?"), "forces");
  assert.equal(jointQuestion("which forces act in the two sides at their elastic limit loads?"), "forces");
  assert.equal(jointQuestion("at each adhesive's elastic limit load, what shear does the bondline see at every station?"), "stations");
  assert.equal(jointQuestion("what does each adherend carry at every step boundary at each one's own elastic limit?"), "forces");
  for (const limit of ["what is each adhesive's elastic limit load per unit width?", "what is the load at its elastic limit?", "is it still elastic at this load?",
    "how much load can it carry before the adhesive leaves its elastic range?", "what is the elastic limit load?"]) {
    assert.equal(jointQuestion(limit), "limit", limit);
  }
  // under a stated load, a forces question asked at the limit is answered at the limit, as the stations question already is
  const at = jointAnswer("forces", EXAMPLE.report, "what force does each adherend carry at each step boundary at the elastic limit load?");
  assert.match(at.heading, /at its elastic limit, 386\.1 N\/mm$/);
  assert.match(jointAnswer("forces", EXAMPLE.report).heading, /at 250 N\/mm$/);
});

test("places named along every step ask for the shear along the joint, and what the calculation leaves out is answered as such (ADR-0184 amendment 7)", () => {
  assert.equal(jointQuestion("what shear does the bondline see at the start, middle and end of each step?"), "stations");
  assert.equal(jointQuestion("give me the adhesive stress at the quarter points of every step"), "stations");
  assert.equal(jointQuestion("what force does each adherend carry at the end of every step?"), "forces", "a force at each step's end stays the forces");
  // the joint's start named beside every step's end is still the forces at every boundary, not the one place
  for (const forces of ["what force is in the left laminate at the joint's start and each step's end?",
    "what force does the left laminate take at the start of the joint and at every step's end?"]) {
    assert.equal(jointQuestion(forces), "forces", forces);
  }
  assert.equal(jointQuestion("what force does the left laminate carry at the joint's start?"), "place", "one place stays a place");
  for (const outside of ["which effects does this hand method leave out?", "what are the limitations of this answer?", "which assumptions does it make?",
    "what is not modelled here?"]) {
    assert.equal(jointQuestion(outside), "outside", outside);
    assert.equal(jointAnswer(jointQuestion(outside), EXAMPLE.report, outside).heading, "Not in this calculation");
  }
  assert.equal(jointQuestion("what is the elastic limit load?"), "limit");
});


test("a check of the hand answer by the solid model is the planner's to plan and the page's to run, kept and reported as an answer is (ADR-0231 amendment 4)", () => {
  // asked in any of its words, with or without values, it goes to the planner; with no model to read it, to what can be asked
  for (const ask of ["check the hand answer with a finite element model: 20 mm wide, Poisson's ratio 0.3", "can you verify this with FE?",
    "run a 3D model of the joint and compare the peel", "is the hand answer right? solve it as a solid model"]) {
    assert.equal(routeJointAsk(ask, true).route, "joint-plan", ask);
    assert.equal(routeJointAsk(ask, false).route, "joint-help", ask);
  }
  assert.equal(routeJointAsk("where is the shear stress highest?", true).route, "joint-answer");
  // the plan's contract (written by api/tests/test_joint_planner.py): a check step, then an answer
  const plan = readPlanOutput(planner("joint-plan-check"));
  assert.deepEqual(plan.steps.map((s) => [s.tool, s.role]), [["check", "Solver"], ["answer", "Report"]]);
  const ask = readJointCheckAsk(plan.steps[0].change);
  assert.deepEqual(ask, { adhesive: 1, width: 20, poisson_load_in: 0.28, poisson_load_out: 0.33, poisson_adhesive: 0.4 });
  assert.equal(readJointCheckAsk({ action: "check", adhesive: 1, width: "20" }), null);
  assert.equal(readJointCheckAsk(plan.steps[1].change), null);
  // before it starts the check is planned and the answer after it does not wait for it
  const none = kindViews(plan, { approved: true, check: null, answers: {} });
  assert.deepEqual(none.map((v) => v.state), ["planned", "planned"]);
  assert.equal(readyToAnswer(none, 2), false);
  assert.equal(readyToAnswer(none, 2, JOINT_PAGE_RUNS), true);
  // running is not reported; its end is, with its heading; and a check that did not end stops no answer
  const running = kindViews(plan, { approved: true, check: null, answers: { 1: { state: "running", heading: null, more: [], note: null } } });
  assert.equal(running[0].state, "running");
  assert.deepEqual(kindReports("joint", running, {}), []);
  const failed = kindViews(plan, { approved: true, check: null, answers: { 1: { state: "failed", heading: "The joint's check took too long", more: [], note: null },
    2: { state: "done", heading: "Not in this calculation", more: [], note: null } } });
  assert.deepEqual(failed.map((v) => v.state), ["failed", "done"]);
  assert.deepEqual(kindReports("joint", failed, {}).map((r) => [r.n, r.state, r.note]), [[1, "failed", "The joint's check took too long"], [2, "done", "Not in this calculation"]]);
});

test("the check is said with each of its three things apart, and a model that does not agree with the hand answer gives no other value", () => {
  // Test values only: a made-up check's report.
  const report: JointCheck["report"] = {
    units: { force: "N/mm", stress: "MPa", length: "mm" }, adhesive: { number: 1, name: "paste" }, load: 150, load_is: "the load stated",
    stated: { width: 20, poisson_load_in: 0.28, poisson_load_out: 0.33, poisson_adhesive: 0.4 },
    hand_assumptions: { agrees: true, agrees_within: 0.01, largest_shear_difference: 0.0012, largest_force_difference: 0.0004, elements: 3000 },
    solid: { settled: false, inside_settled: true, near_ends_settled: false, points_settled: false, capped: false,
      words: ["The bond's shear inside the steps has settled on 3 meshes: the error left is estimated at 0.3 % of the bond's largest shear or less at each of 6 places."],
      meshes: [{ elements: 900, nodes: 5000, end_size: 0.5, largest: 4, through_adhesive: 1, across: 2, seconds: 1 },
        { elements: 1600, nodes: 9000, end_size: 0.33, largest: 2.7, through_adhesive: 1, across: 3, seconds: 2 },
        { elements: 3300, nodes: 17000, end_size: 0.22, largest: 1.8, through_adhesive: 2, across: 4, seconds: 5 }],
      values: [], largest_mean_shear: 21, bond_carries_the_load_within: 1e-9, along: [] },
    beside: { largest_hand_shear: 30, largest_difference_inside: 0.029, largest_difference: 0.35, places: [] },
    leaves_out: "The hand calculation lets the adhesive only shear.",
  };
  const said = jointCheckSaid({ run_id: null, headline: "", report });
  assert.equal(said.heading, "Checked by a solid model: inside the steps within 2.9 % of the hand answer");
  assert.match(said.lines[0], /^For paste, at 150 N\/mm \(the load stated\), 20 mm wide\.$/);
  assert.match(said.lines[1], /agrees with the hand answer within 0\.12 %/);
  assert.match(said.lines[2], /on 3 meshes of 900, 1,600, 3,300 bricks/);
  assert.match(said.lines.join(" "), /by 35 % at the steps' ends/);
  assert.equal(said.lines.at(-1), "The hand calculation lets the adhesive only shear.");
  const off = jointCheckSaid({ run_id: null, headline: "", report: { ...report, hand_assumptions: { ...report.hand_assumptions, agrees: false, largest_shear_difference: 0.04 }, solid: null, beside: null } });
  assert.equal(off.heading, "The model does not agree with the hand answer under its own assumptions");
  assert.match(off.lines[0], /Largest difference: 4 %, where 1 % is allowed/);
});

test("asked which adhesive gives the higher load, the answer names it first, and with several the highest is always said beside the lowest (ADR-0184 amendment 8)", () => {
  // Test values only: the example's joint with a second, made-up adhesive, answered by the page's own fixture of two adhesives.
  const two: { report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-two-adhesives.json", "utf8"));
  const limits = two.report.adhesives.map((a) => Math.abs(a.elastic_limit_load as number));
  assert.equal(limits.length, 2);
  assert.notEqual(limits[0], limits[1]);
  const high = limits[0] > limits[1] ? 0 : 1, low = 1 - high;
  const name = (i: number) => two.report.adhesives[i].name ?? `adhesive ${i + 1}`;
  for (const ask of ["for each adhesive, what is the elastic limit load, and which gives the higher load?", "which of the two has the highest elastic limit?",
    "compare the two adhesives: which one is better on limit load?", "Which adhesive takes more load before its limit"]) {
    const said = jointAnswer("limit", two.report, ask);
    assert.match(said.heading.toLowerCase(), new RegExp(`^${name(high).toLowerCase()} has the highest elastic limit load, `), ask);
    assert.match(said.lines.join(" "), new RegExp(`The highest elastic limit is ${name(high)}'s`), ask);
    assert.match(said.lines.join(" "), new RegExp(`lowest elastic limit is ${name(low)}'s`, "i"), ask);
  }
  for (const ask of ["which adhesive reaches its elastic limit first?", "which has the lower limit load?"]) {
    assert.match(jointAnswer("limit", two.report, ask).heading.toLowerCase(), new RegExp(`^${name(low).toLowerCase()} has the lowest elastic limit load, `), ask);
  }
  // asked without a which, the heading is as before, and both ends are still in the lines
  const plain = jointAnswer("limit", two.report, "what are the elastic limit loads?");
  assert.equal(plain.heading, "Each adhesive's elastic limit load");
  assert.match(plain.lines.join(" "), /The highest elastic limit is /);
  // one adhesive has no highest to name
  assert.doesNotMatch(jointAnswer("limit", EXAMPLE.report, "which gives the higher load?").lines.join(" "), /highest/);
});

test("the limit is said beside the load as a number, and three more wordings are read (ADR-0184 amendment 10)", () => {
  // the reserve, the margin or the factor asked for is the limit's question, and its answer gives the number
  for (const ask of ["what is the reserve over the applied load?", "is the load under the limit, and by what factor?", "what margin is there?"]) {
    assert.equal(jointQuestion(ask), "limit", ask);
    const said = jointAnswer("limit", EXAMPLE.report, ask);
    assert.ok(said.lines.includes("The elastic limit is 1.545 times the load stated: a reserve of 54.45 %, 136.1 N/mm above it."), said.lines.join(" | "));
  }
  const over: JointReport = { ...EXAMPLE.report, adhesives: [{ ...EXAMPLE.report.adhesives[0], reserve: { factor: 0.8, percent: -20, above: -50 } }] };
  assert.ok(jointAnswer("limit", over, "").lines.includes("The elastic limit is 0.8 times the load stated: the load is 50 N/mm over it, and would come down by 20 % to sit at it."));
  assert.ok(!jointAnswer("limit", LIMIT.report, "").lines.some((line) => line.includes("times the load")), "no load stated, no reserve");
  // what the method does not account for is the question of what the calculation leaves out
  for (const ask of ["what does the method not account for?", "what is not taken into account here?", "what does it ignore?", "what does this not consider?"]) {
    assert.equal(jointQuestion(ask), "outside", ask);
  }
  // where the adhesive is most highly stressed is the question of the largest shear stress and its place
  for (const ask of ["where along the joint is the adhesive most highly stressed?", "where is the bondline stressed the most?", "which is the critical point?"]) {
    assert.equal(jointQuestion(ask), "peak", ask);
  }
  // the mid-length of every step is a question of the stations, as its middle is
  assert.equal(jointQuestion("what is the shear stress at both ends of each step and at its mid-length?"), "stations");
  assert.equal(jointQuestion("which step carries the most load?"), "steps", "still the steps' question");
});

test("with two adhesives the limits are compared as a number, both past the limit are both said so, and stations and forces give every adhesive (ADR-0184 amendment 11)", () => {
  // Test values only: the page's own fixture of two made-up adhesives.
  const two: { report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-two-adhesives.json", "utf8"));
  const [film, paste] = two.report.adhesives;
  assert.ok(Math.abs(film.elastic_limit_load as number) > Math.abs(paste.elastic_limit_load as number));
  // by what percentage one carries more: the engine's number, in the heading when asked and always in the lines
  const asked = jointAnswer("limit", two.report, "which adhesive has the larger elastic limit load, and by what percentage?");
  assert.equal(asked.heading, "Film adhesive has the highest elastic limit load, 386.1 N/mm: 13.63 % above paste adhesive's (46.32 N/mm more)");
  assert.ok(asked.lines.includes("The highest elastic limit is film adhesive's, 386.1 N/mm: 13.63 % above paste adhesive's (46.32 N/mm more)."), asked.lines.join(" | "));
  assert.equal(jointAnswer("limit", two.report, "which has the highest elastic limit?").heading, "Film adhesive has the highest elastic limit load, 386.1 N/mm");
  assert.equal(jointQuestion("which adhesive has the larger elastic limit load, and by what percentage?"), "limit");
  // a fixture written before the engine compared the limits says nothing of it
  const before: JointReport = { ...two.report, adhesives: two.report.adhesives.map(({ above_lowest: _, ...a }) => a) };
  assert.doesNotMatch(jointAnswer("limit", before, "which is higher, and by what percentage?").lines.join(" "), /% above/);
  // both past the limit: the headline says both, not the lowest alone
  const load = 400, past = (a: typeof film) => ({ ...a, at_load: { ...a.at_load!, load } });
  const over: JointReport = { ...two.report, adhesives: [past(film), past(paste)] };
  assert.equal(jointHeadline(over), "Both adhesives are past their elastic limit at 400 N/mm: the lowest limit is paste adhesive's, 339.8 N/mm");
  const one: JointReport = { ...two.report, adhesives: [{ ...film, at_load: { ...film.at_load!, load: 360 } }, { ...paste, at_load: { ...paste.at_load!, load: 360 } }] };
  assert.equal(jointHeadline(one), "paste adhesive is past its elastic limit at 360 N/mm: the limit is 339.8 N/mm");
  // the stress at the start and end of each of the steps, for each adhesive: every station with both values
  const ask = "what is the adhesive shear stress at the start and end of each of the four steps, for each adhesive?";
  assert.equal(jointQuestion(ask), "stations");
  const stations = jointAnswer("stations", two.report, ask);
  assert.equal(stations.lines.length, film.at_load!.stations.length);
  assert.match(stations.lines[0], /^start of step 1 \(0 mm\): film adhesive [\d.]+ MPa, paste adhesive [\d.]+ MPa$/);
  assert.doesNotMatch(stations.lines.join(" "), /the others are in/);
  // each adherend's force at every step's end: each adhesive under its name
  const forces = jointAnswer("forces", two.report, "what force does each adherend carry?");
  assert.equal(forces.lines.filter((line) => /adhesive:$/.test(line)).join(" "), "film adhesive: paste adhesive:");
  assert.equal(forces.lines.length, 2 * (film.at_load!.boundaries.length + 1));
});

test("a place named by another letter with its unit is a place, and one adherend's force asked there heads the answer (ADR-0184 amendment 11)", () => {
  assert.deepEqual(jointPlace("what force has passed into the skin at s = 12 mm?", 4), { x: 12, unit: "mm" });
  assert.deepEqual(jointPlace("the shear stress at d = 0.5 in", 4), { x: 0.5, unit: "in" });
  for (const not of ["a strap with E = 70 GPa", "make t = 2", "set the thickness t = 2 mm thick", "a load p = 300 N/mm"]) assert.equal(jointPlace(not, 4), undefined, not);
  assert.equal(routeJointAsk("what force has passed into the right laminate at s = 12 mm?", true).route, "joint-place");
  // Test values only: the example's joint asked at a place, by the page's own fixture.
  const report = AT.report, place = report.adhesives[0].at_load!.places![0];
  const names = `${report.adherends.load_in} / ${report.adherends.load_out}`;
  const outWord = /^(\w+)/.exec(String(report.adherends.load_out))![1], inWord = /^(\w+)/.exec(String(report.adherends.load_in))![1];
  assert.notEqual(outWord, inWord, names);
  const out = jointPlaceAnswer(report, `how much load is the ${outWord} carrying there?`);
  assert.match(out.heading, new RegExp(`^${shown(place.load_out_force).replace(".", "\\.")} N/mm in the ${outWord} \\w+$`), out.heading);
  assert.match(out.lines.join(" "), /At the middle of step 2 \(12 mm\), per unit width, at 250 N\/mm, by hand/);
  const inn = jointPlaceAnswer(report, `how much of the load has passed out of the ${inWord} there?`);
  assert.match(inn.heading, new RegExp(`^${shown(place.load_in_force).replace(".", "\\.")} N/mm in the ${inWord} \\w+$`), inn.heading);
  assert.match(jointPlaceAnswer(report, "what force does each adherend carry there?").heading, /^Forces at /);
  // the shear stress asked there is still the shear stress, whatever load the sentence names
  assert.match(jointPlaceAnswer(report, "what is the shear stress there at the service load?").heading, / MPa, at /);
  assert.match(jointPlaceAnswer(report, `what is the shear stress there, where the ${outWord} carries most?`).heading, / MPa, at /);
});

test("several positions asked at once are answered at each, and a joint measured from its other end is answered at the engineer's own positions (ADR-0184 amendment 12)", () => {
  // Test values only: the page's example measured from its load-out end, three positions asked (scripts/joint-fixtures.py).
  const OWN: { report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-own-axis.json", "utf8"));
  assert.deepEqual(jointPositions("the shear stress at x = 0, 9 and 21"), [{ x: 0 }, { x: 9 }, { x: 21 }]);
  assert.deepEqual(jointPositions("how much has the right laminate taken up by z = 9, by z = 21 and by z = 30 mm?"), [{ x: 9, unit: "mm" }, { x: 21, unit: "mm" }, { x: 30, unit: "mm" }]);
  assert.deepEqual(jointPositions("shear at s = 5, 10 and 15 mm"), [{ x: 5, unit: "mm" }, { x: 10, unit: "mm" }, { x: 15, unit: "mm" }]);
  for (const not of ["shear at d = 5, 10 and 15", "a strap with E = 70, 80 GPa", "the shear at x = 12 and 250 N/mm", "what is the shear at x = 12?", "shear at x = 3 and s = 4 mm"]) assert.deepEqual(jointPositions(not), [], not);
  assert.equal(jointQuestion("At 250 N/mm, the shear in the bondline at x = 0, 9 and 21."), "place");
  assert.equal(jointQuestion("the force still in the left laminate at x = 9 and at x = 21"), "place");
  assert.equal(jointQuestion("which spot of the bondline works hardest?"), "peak");
  const held: { steps: unknown[]; stations?: { divisions?: number; at?: unknown[] } } = { steps: [{}, {}, {}, {}], stations: { divisions: 2 } };
  assert.deepEqual(withPlaceAsked(held as Parameters<typeof withPlaceAsked>[0], "shear at x = 0, 9 and 21?")?.stations?.at, [{ x: 0 }, { x: 9 }, { x: 21 }]);

  const report = OWN.report, places = report.adhesives[0].at_load!.places!;
  assert.deepEqual(places.map((p) => [p.at, p.step]), [[0, 4], [9, 3], [21, 2]]);
  const shear = jointPlaceAnswer(report, "the shear in the bondline at x = 0, 9 and 21");
  assert.equal(shear.heading, "The adhesive's shear stress at the 3 places asked");
  assert.equal(shear.lines[0], "at 250 N/mm, by hand.");
  assert.equal(shear.lines[1], `End of step 4 (0 mm as you measure it): ${shown(Math.abs(places[0].shear))} MPa`);
  assert.equal(shear.lines[2], `9 mm as you measure it, in step 3: ${shown(Math.abs(places[1].shear))} MPa`);
  const one = jointPlaceAnswer(report, "the force still in the left laminate at x = 9 and at x = 21");
  assert.equal(one.heading, "The left laminate's force at the 3 places asked");
  assert.equal(one.lines[2], `9 mm as you measure it, in step 3: ${shown(places[1].load_in_force)} N/mm`);
  assert.match(jointPlaceAnswer(report, "what force does each adherend carry at x = 9 and 21?").lines[2], /the left laminate .* N\/mm, the right laminate .* N\/mm$/);
  // the largest shear stress is said at the engineer's own position, and the tables' positions are theirs too
  assert.match(jointAnswer("peak", report).heading, /at the start of step 1 \(32 mm as you measure it\)$/);
  assert.equal(positionHead(report), "Position as you measure it (mm), from the right laminate's full-load end");
  assert.deepEqual(forcesTable(report, "load")!.rows.map((row) => row[0]), ["32", "24", "16", "8", "0"]);
  assert.match(jointAnswer("forces", report).lines[1], /^At 24 mm as you measure it: /);
  // an answer measured from the joint's start reads as it always did
  assert.equal(positionHead(EXAMPLE.report), "From the start (mm)");
  assert.match(jointAnswer("peak", EXAMPLE.report).heading, /at the start of step 1 \(0 mm\)$/);
});

test("a bonded joint is known however it is said, and the part it names first does not take it; six more wordings are read (ADR-0184 amendment 13)", () => {
  // Test values only. A joint said without its name: one part bonded into another over steps, with the glue line or the adhesive named.
  const unnamed = "A steel lug is bonded into an aramid skin through three steps. Glue line 0.2 mm, adhesive 900 MPa in shear. It carries 120 N/mm.";
  assert.equal(readJoint(unnamed), "start");
  assert.deepEqual(routeStart(unnamed), { route: "set-up", kind: "joint" });
  assert.deepEqual(routeWorkspace(unnamed, { modelReads: true, plates: true }), { route: "workspace-open", target: "fea" });
  assert.equal(readJoint("A strap is bonded to a 2.5 mm skin over three steps. Bondline 0.2 mm."), "start", "a point in a number ends no sentence");
  for (const not of ["pull a coupon with bonded tabs in 3 steps of 0.5 mm", "a stiffener bonded onto the web. Adhesive 0.2 mm. Load it in two steps.",
    "a panel with stiffeners, loaded in four steps", "a bonded patch repair over three steps, adhesive 0.2 mm"]) assert.equal(readJoint(not), null, not);
  // the library names a design in the statement's first words; the joint's words come after, and it is still a joint
  const named = "A wing rib bonded to a boom along a stepped lap of three 10 mm steps, adhesive 0.2 mm, 150 N/mm.";
  const route = (words: string) => routeWorkspace(words, { modelReads: true, plates: true });
  assert.equal(namedDesignStarts(named, "wing rib", route), false);
  assert.equal(namedDesignStarts("a wing rib with a 450 mm chord", "wing rib", route), true, "a part of the library is still that part");

  // the joining said with another verb (amendment 14): glued, stuck, spliced, or stepped onto or into the other part
  for (const joined of ["An aluminium fitting is glued onto a glass strap over two steps. The glue is 0.15 mm thick.",
    "A titanium tongue is stepped into a carbon panel. Adhesive 0.1 mm, 28 MPa in shear.",
    "Two strips spliced together along a lap of 30 mm with a 0.2 mm bond layer."]) assert.equal(readJoint(joined), "start", joined);
  for (const not of ["a coupon with glued tabs, the load stepped up to 5 kN in four steps", "the adhesive is cured, then the load is stepped through three levels"])
    assert.equal(readJoint(not), null, not);

  // a patch whose bond is what is to be worked, by the name of its calculation or of its two parts, with its values, is a bonded joint (ADR-0238 amendment 1)
  for (const worked of ["Work this step lap repair patch by the shear lag model. Skin: E = 24 GPa, 0.5 mm thick. The patch, E = 19 GPa, goes on in 2 steps of 14 mm. Adhesive 0.2 mm thick, G = 650 MPa.",
    "An external repair patch of 3 steps, each 15 mm. Inner adherend 1.2 mm, outer adherend 0.4, 0.8 and 1.2 mm. Adhesive 0.15 mm, 900 MPa in shear. Plot the shear stress along the bond.",
    "Work this stepped repair patch by the shear lag model: skin E = 24 GPa, 1.2 mm thick; patch E = 19 GPa, on in 2 steps of 14 mm, 0.6 mm more in each; adhesive 0.2 mm thick, G = 650 MPa."]) {
    assert.deepEqual([readJoint(worked), readRepair(worked)], ["start", null], worked);
    assert.deepEqual([routeStart(worked), route(worked)], [{ route: "set-up", kind: "joint" }, { route: "workspace-open", target: "fea" }], worked);
  }
  for (const repair of ["Design a flush repair in 4 steps of 12 mm for a 30 mm hole, adhesive 0.15 mm thick, 900 MPa in shear", "draw a step lap repair patch by the shear lag model"]) assert.notEqual(readRepair(repair), null, repair);
  assert.equal(readJoint("How much shear lag is there in a 3 mm skin between stringers 150 mm apart?"), null, "the lag in a panel is no bond");

  assert.deepEqual(jointPositions("the shear stress at stations 0, 8 and 16"), [{ x: 0 }, { x: 8 }, { x: 16 }]);
  assert.deepEqual(jointPositions("each step in 4 stations"), []);
  assert.equal(jointQuestion("the force remaining in the left laminate at stations 8 and 16"), "place");
  assert.equal(jointQuestion("the shear at every change of step"), "stations");
  assert.equal(jointQuestion("by what percentage would the load have to come down?"), "limit");
  assert.equal(jointQuestion("is 250 N/mm more than the bond can take elastically?"), "limit");
  for (const asks of ["the shortcomings of this method", "what is this calculation blind to?"]) assert.equal(jointQuestion(asks), "outside", asks);
  // asked from the other side, yes means past the limit
  const report = EXAMPLE.report, limit = report.adhesives[0].elastic_limit_load!;
  assert.match(jointAnswer("limit", report, "is 250 N/mm more than the bond can take elastically?").heading, /^No, 250 N\/mm is within the elastic limit$/);
  const over: JointReport = { ...report, adhesives: [{ ...report.adhesives[0], at_load: { ...report.adhesives[0].at_load!, load: limit * 1.25 }, reserve: { factor: 0.8, percent: -20, above: -limit * 0.25 } }] };
  assert.match(jointAnswer("limit", over, "is that more than the bond can take?").heading, /^Yes, .* is past the elastic limit$/);
  assert.match(jointAnswer("limit", over, "does it stay elastic?").heading, /^No, it is not elastic at /);
  assert.ok(jointAnswer("limit", over, "by what percentage must the load come down?").lines.some((line) => /would come down by 20 % to sit at it/.test(line)));
});

test("a plan's answer is given for what its reader says the question asks, however it is worded; a place the page reads comes first (ADR-0184 amendment 15)", () => {
  // Test values only. Words the page's own patterns read as nothing, or as another answer.
  const ledges = "how hard is the film worked at the two ends of each land?";
  assert.equal(askedOf(ledges, "stations"), "stations");
  assert.equal(askedOf("what pull has the plate gathered once lands 1 and 2 are behind it?", "forces"), "forces");
  assert.equal(askedOf("what does the tongue give up to the strip on each land?", "steps"), "steps");
  assert.equal(askedOf("what is the bond good for?", "limit"), "limit");
  // a place the page reads is asked of the engine there, whatever the reader said
  assert.equal(askedOf("the shear stress at x = 4 mm", "stations"), "place");
  assert.equal(askedOf("the shear stress at the middle of step 2", "peak"), "place");
  // a place the reader names that the page cannot read is answered at the steps' ends: the stress, or the forces
  assert.equal(askedOf("the film's shear stress two thirds of the way along the second land", "place"), "stations");
  assert.equal(askedOf("what the tongue still holds partway along the last land", "place"), "forces");
  // nothing said (a plan kept before this), or a name the page does not know: the page's patterns as before
  assert.equal(askedOf("where is the shear stress highest?", undefined), "peak");
  assert.equal(askedOf("where is the shear stress highest?", "biggest"), "peak");
  assert.equal(askedOf(ledges, null), jointQuestion(ledges));
  assert.match(jointAnswer(askedOf(ledges, "stations"), EXAMPLE.report, ledges).heading, /shear stress/i);
  // two different questions in one message are planned, one answer each, where a model reads; the same thing asked twice stays the page's
  const two = "where is the shear stress highest, and what is the elastic limit?";
  assert.equal(routeJointAsk(two, true).route, "joint-plan");
  assert.equal(routeJointAsk(two, false).route, "joint-answer");
  assert.equal(routeJointAsk("what is the margin and what load fails it?", true).route, "joint-answer");
  assert.equal(routeJointAsk("where is the shear stress highest?", true).route, "joint-answer");
});

test("among several adhesives the ones within their elastic limit at the load stated are named, and a choice among them is answered by that (ADR-0184 amendment 15)", () => {
  // Test values only: the page's fixture of two made-up adhesives, with the load set between, below and above their limits.
  const two: { report: JointReport } = JSON.parse(readFileSync("tests/fixtures/joint/example-two-adhesives.json", "utf8"));
  const [film, paste] = two.report.adhesives.map((a) => Math.abs(a.elastic_limit_load as number));
  const at = (load: number): JointReport => ({ ...two.report, adhesives: two.report.adhesives.map((a) => ({ ...a, at_load: { ...a.at_load!, load } })) });
  const between = at((film + paste) / 2);
  const choice = jointAnswer("limit", between, "which adhesive should stay for this load?");
  assert.match(choice.heading, /^Film adhesive is within its elastic limit at .* N\/mm; paste adhesive is past its$/);
  assert.ok(choice.lines.some((line) => /not the joint's strength/.test(line)), "never said as the joint's strength");
  // asked another way, the same fact is a line of the answer
  assert.ok(jointAnswer("limit", between, "what is each elastic limit?").lines.some((line) => /^Film adhesive is within its elastic limit at .*; paste adhesive is past its\.$/.test(line)));
  assert.match(jointAnswer("limit", at(paste / 2), "which one should I use?").heading, /^Every adhesive is within its elastic limit at /);
  assert.match(jointAnswer("limit", at(film * 2), "which would you pick?").heading, /^No adhesive is within its elastic limit at /);
  // a comparison of the limits still names the highest
  assert.match(jointAnswer("limit", between, "which has the highest elastic limit?").heading, /^Film adhesive has the highest elastic limit load/);
  assert.equal(askedOf("which adhesive should stay for this load?", "limit"), "limit");
});


test("every place a question names is asked of the engine: distances after \"at\", a step named by its order, and both together (ADR-0184 amendment 16)", () => {
  // Test values only, made up for this test.
  assert.deepEqual(jointPlaces("what force is in the plate at 0.6 in and at 1.1 in?", 3), [{ x: 0.6, unit: "in" }, { x: 1.1, unit: "in" }]);
  assert.deepEqual(jointPlaces("the bond's shear at 90 N/mm at 0, 7, 15 and 21 measured from the strap's root, and midway down the first step", 3),
    [{ x: 0 }, { x: 7 }, { x: 15 }, { x: 21 }, { step: 1, fraction: 0.5 }]);
  assert.deepEqual(jointPlaces("shear at 3 mm, 9 mm and the end of the last step?", 4), [{ x: 3, unit: "mm" }, { x: 9, unit: "mm" }, { step: 4, fraction: 1 }]);
  assert.deepEqual(jointPlaces("shear at the start of the 2nd step and the middle of step 3", 4), [{ step: 2, fraction: 0 }, { step: 3, fraction: 0.5 }]);
  assert.deepEqual(jointPlaces("what is the shear stress at the middle of step 2?", 3), [{ step: 2, fraction: 0.5 }]);
  // a load, a count or a size after "at" is no distance; bare numbers are distances only as a list measured from somewhere
  for (const not of ["is the bond fine at 200 and 300 N/mm?", "what is the largest shear stress at 250 N/mm?", "the force at 7 and at 15", "look at 3 steps", "at 2 mm thick"]) assert.deepEqual(jointPlaces(not, 3), [], not);
  // ... unless the plan's reader said the question asks at a place
  assert.deepEqual(jointPlaces("the force at 7 and at 15, at 90 N/mm", 3, true), [{ x: 7 }, { x: 15 }]);
  assert.equal(askedOf("what force does the plate carry at 7 and at 15, at 90 N/mm?", "place"), "place");
  assert.equal(askedOf("what force does the plate carry at 7 and at 15, at 90 N/mm?", "forces"), "forces");
  assert.equal(askedOf("what shear stress does the film see there?", "place"), "stations"); // no place readable: the steps' ends, as before
  assert.equal(jointQuestion("what force is in the plate at 0.6 in and at 1.1 in?"), "place");
  const held = { steps: [{}, {}, {}], stations: { divisions: 1 } };
  assert.deepEqual(withPlaceAsked(held as Parameters<typeof withPlaceAsked>[0], "the shear at 0, 7 and 15 from the root, and midway down the first step?")?.stations?.at,
    [{ x: 0 }, { x: 7 }, { x: 15 }, { step: 1, fraction: 0.5 }]);
  assert.deepEqual(withPlaceAsked(held as Parameters<typeof withPlaceAsked>[0], "the force at 7 and at 15, at 90 N/mm?")?.stations?.at, [{ x: 7 }, { x: 15 }]);
});

test("whether the joint stays elastic is judged at the load the question names (ADR-0184 amendment 17)", () => {
  // 250 N/mm stated, elastic to 386.1 N/mm
  const say = (question: string) => jointAnswer("limit", EXAMPLE.report, question);
  for (const [text, said] of [["is it still elastic?", "Yes, it stays elastic at 250 N/mm"], ["Is it still elastic at twice the load?", "No, it is not elastic at 500 N/mm, 2 × the load"],
    ["is it still elastic at 1.5 times the load?", "Yes, it stays elastic at 375 N/mm, 1.5 × the load"], ["can it take 1,000 N/mm?", "No, it is not elastic at 1,000 N/mm"], ["can it carry 300 kN/m?", "What is checked holds at 300 N/mm"],
    ["is 400 N/mm more than it can take?", "Yes, 400 N/mm is past the elastic limit"], ["is 300 N/mm more than it can take?", "What is checked holds at 300 N/mm"],
    ["is the elastic limit more than the load?", "Yes, it stays elastic at 250 N/mm"], ["is the elastic limit more than twice the load?", "No, it is not elastic at 500 N/mm, 2 × the load"],
    ["is it still elastic at 2 kN?", "386.1 N/mm, the elastic limit load"]] as const) assert.equal(say(text).heading, said, text);
  assert.equal(say("is it still elastic at 2 kN?").lines[0], "Not compared at 2 kN: give the load in N/mm to compare it with the limit.");
});

// an adhesive worked past its elastic limit to the load it fails at (ADR-0184 amendment 21): the example's film with a plastic strain
const yielding = (name: string): JointReport => (JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")) as { report: JointReport }).report;
const DUCTILE = yielding("example-ductile"), YIELDS = yielding("example-yields"), PAST = yielding("example-past-failure"), TWO_DUCTILE = yielding("example-two-ductile");
const say = (question: string, report: JointReport) => jointAnswer(jointQuestion(question), report, question);

test("the load the adhesive fails at, how much has yielded and its elastic limit are three questions, whatever state they are asked in", () => {
  for (const [text, asks] of [["At what load does the adhesive fail?", "failure"], ["what is the failure load?", "failure"], ["what's the ultimate load of the bond?", "failure"],
    ["how strong is the joint, what load breaks it?", "failure"], ["will it break at this load?", "failure"], ["how long is the plastic zone?", "yielded"], ["how much of the glue has yielded?", "yielded"],
    ["what is the largest shear strain?", "yielded"], ["how big is the elastic trough at failure?", "yielded"], ["what load does the adhesive start to yield at?", "limit"],
    ["what is the elastic limit?", "limit"], ["what is the largest shear stress at failure?", "peak"], ["what force does each adherend carry at failure?", "forces"],
    ["what is the shear stress along the joint when it fails?", "stations"], ["does it account for plasticity?", "outside"], ["what about peel?", "outside"], ["fatigue life?", "outside"]] as const) {
    assert.equal(jointQuestion(text), asks, text);
  }
  assert.equal(routeJointAsk("what is the margin and what load fails it?", true).route, "joint-answer", "one answer gives both");
});

test("the load it fails at is answered first, beside the elastic limit and the load stated, and never as the joint's strength", () => {
  const fails = say("At what load does the adhesive fail?", DUCTILE);
  assert.equal(fails.heading, "909.3 N/mm, the load the adhesive fails at");
  assert.match(fails.lines.join(" "), /That is 2\.355 times its elastic limit, 386\.1 N\/mm\. It is 3\.637 times the load stated, 659\.3 N\/mm above it\./);
  assert.match(fails.lines.join(" "), /yielded from 0 to 3\.675 mm .*21\.63 of the 32 mm is still elastic\./);
  assert.match(fails.lines.at(-1)!, /Neither load is the joint's strength: peel, and an adherend that breaks first/);
  for (const [text, report, heading] of [["will it fail at this load?", DUCTILE, "Nothing that is checked fails at 250 N/mm"], ["will it fail at this load?", YIELDS, "Nothing that is checked fails at 700 N/mm"],
    ["can it carry this load without failing?", YIELDS, "What is checked holds at 700 N/mm"],
    ["does it fail at this load?", PAST, "Yes, the adhesive fails before 5,000 N/mm"], ["will it fail at 4 times the load?", DUCTILE, "Yes, the adhesive fails before 1,000 N/mm, 4 × the load"],
    ["is it still elastic?", YIELDS, "No, it is not elastic at 700 N/mm"]] as const) assert.equal(say(text, report).heading, heading, text);
  // the planner reads "can it take it?" as the limit's question: the load it fails at judges it where that is worked out
  assert.equal(jointAnswer("limit", YIELDS, "can it take 1,000 N/mm?").heading, "No, the adhesive fails before 1,000 N/mm");
  assert.equal(askedOf("can the glue stand it?", "failure"), "failure");
  // an adhesive with no plastic strain: within its elastic limit it does not fail, and past that nothing is guessed
  assert.equal(say("will it fail at this load?", EXAMPLE.report).heading, "Nothing that is checked fails at 250 N/mm");
  const unknown = say("at what load does the adhesive fail?", EXAMPLE.report);
  assert.equal(unknown.heading, "The adhesive reaches its shear strength at 386.1 N/mm", "what is known first, then what the failure load needs");
  assert.match(unknown.lines[0], /^State the adhesive's plastic shear strain/);
  assert.match(unknown.lines.join(" "), /386\.1 N\/mm/);
});

test("how much has yielded is answered under the load stated, at the failure when asked there or when the load is past it", () => {
  const now = say("how long is the plastic zone?", YIELDS);
  assert.equal(now.heading, "2.001 mm at each end has yielded");
  assert.match(now.lines[0], /^At 700 N\/mm it has yielded from 0 to 2\.001 mm .* 28 of the 32 mm is still elastic\.$/);
  assert.match(now.lines[1], /largest shear strain is 0\.108, at the start of step 1 \(0 mm\): it yields at 0\.05 and fails at 0\.17/);
  assert.equal(say("how long is the plastic zone at failure?", YIELDS).heading, "10.37 of the 32 mm has yielded");
  assert.match(say("how much has yielded?", PAST).lines[0], /^At the load it fails at, 909\.3 N\/mm, before the 5,000 N\/mm stated, it has yielded/);
  const none = say("how long is the plastic zone?", DUCTILE);
  assert.equal(none.heading, "Nothing has yielded at 250 N/mm");
  assert.match(none.lines[0], /^At the load it fails at, 909\.3 N\/mm, it has yielded/);
  assert.equal(say("what is the largest shear strain?", YIELDS).heading, "0.108, the largest shear strain");
  assert.equal(say("how long is the plastic zone?", EXAMPLE.report).heading, "Yielding is not worked out for this joint");
  assert.equal(say("what is the largest shear stress at failure?", DUCTILE).heading, "35 MPa, at the start of step 1 (0 mm)");
  assert.match(say("what force does each adherend carry at failure?", DUCTILE).heading, /at the load it fails at, 909\.3 N\/mm$/);
});

test("several adhesives worked to their failure are named and compared", () => {
  assert.equal(say("which adhesive fails at the higher load?", TWO_DUCTILE).heading, "Paste adhesive fails at the highest load, 960 N/mm");
  assert.equal(say("which one fails first?", TWO_DUCTILE).heading, "Film adhesive fails at the lowest load, 909.3 N/mm");
  assert.match(say("what load does each adhesive fail at?", TWO_DUCTILE).lines.join(" "), /paste adhesive's is 5\.57 % above film adhesive's \(50\.65 N\/mm more\)/);
  assert.equal(say("how much has yielded at failure?", TWO_DUCTILE).lines.length, 2);
  const one: JointReport = { ...TWO_DUCTILE, adhesives: [TWO_DUCTILE.adhesives[0], { ...EXAMPLE.report.adhesives[0], name: "brittle paste" }] };
  assert.match(say("what load does each adhesive fail at?", one).lines.join(" "), /brittle paste: no plastic strain stated, so the load it fails at is not worked out/);
});

/** A shear load in the joint's plane, alone and with a load along it (amendment 22). */
const SHEAR = yielding("example-shear"), BOTH = yielding("example-both"), HELD = yielding("example-held");

test("a shear load is named as one, and the end that yields first is said with the limit, both ends where they yield at once", () => {
  const limit = say("What is the elastic limit and where does it yield first?", SHEAR);
  assert.equal(limit.heading, "137.3 N/mm of in-plane shear, the elastic limit load");
  assert.match(limit.lines.join(" "), /It yields first at the start of step 1 \(0 mm\)\./);
  assert.match(say("What is the largest shear stress?", SHEAR).lines[0], /at 120 N\/mm of in-plane shear, by hand\.$/);
  for (const text of ["which end yields first?", "where does the adhesive yield first?", "at which end does yielding begin?"]) assert.equal(jointQuestion(text), "limit", text);
  assert.equal(say("which end yields first?", EXAMPLE.report).heading, "Step 1's start and step 4's end yield first");
  assert.match(say("which end yields first?", EXAMPLE.report).lines.join(" "), /It yields first at the start of step 1 \(0 mm\) and the end of step 4 \(32 mm\), at once\./);
  // how far it has gone is another question
  assert.equal(jointQuestion("how much of the overlap has yielded?"), "yielded");
});

test("two loads at once are answered together: each alone, one with the other held, both raised, and the shear stress's two parts", () => {
  assert.equal(say("is it still elastic?", BOTH).heading, "No, it is not elastic under both loads");
  assert.equal(say("is it still elastic with a safety factor of 1.5?", BOTH).heading, "No, it is not elastic under both loads, a factor of safety of 1.5");
  const both = say("How do the shear and tension act together?", BOTH);
  assert.equal(both.heading, "Both loads reach the elastic limit at 0.9193 times the loads stated");
  const said = both.lines.join(" ");
  assert.match(said, /In-plane shear alone: 137\.3 N\/mm; it yields first at the start of step 1/);
  assert.match(said, /With 250 N\/mm along the joint held \(0\.6475 of its own limit\): 104\.6 N\/mm of in-plane shear/);
  assert.match(said, /229\.8 N\/mm along the joint with 110\.3 N\/mm of in-plane shear/);
  assert.match(both.lines.at(-1)!, /none of these is the joint's strength\.$/);
  // asked for the stress, the stress of both leads, with what each load gives alone (ADR-0184 amendment 42)
  const stressed = say("what is the peak shear from each load, the resultant and the margin of safety, with shear and tension together?", BOTH);
  assert.match(stressed.heading, /^The largest shear stress is [\d.]+ MPa with both loads on$/);
  assert.match(stressed.lines[0], /^The load along the joint alone gives at most [\d.]+ MPa, and the in-plane shear alone [\d.]+ MPa\./);
  assert.match(stressed.lines[1], /^The margin of safety against the elastic limit is −0\.0807\.$/);
  // the parts, at right angles, make the stress of both
  const place = BOTH.adhesives[0].at_load!.places![0];
  assert.ok(Math.abs(Math.hypot(place.along!, place.across!) - Math.abs(place.shear)) < 1e-9 * Math.abs(place.shear));
  const there = say("what is the shear stress at the middle of step 2?", BOTH);
  assert.match([there.heading, ...there.lines].join(" "), new RegExp(`${shown(Math.abs(place.along!))} MPa along the joint and ${shown(Math.abs(place.across!))} MPa across it`));
  assert.match(say("what force does each adherend carry?", BOTH).lines[1], /^At 8 mm: left laminate 177\.8 N\/mm along the joint and 66\.66 N\/mm in shear, right laminate 72\.18 N\/mm along the joint and 53\.34 N\/mm in shear$/);
  // past the elastic limit the two at once are not worked, and it says so
  assert.equal(say("what load does it fail at?", BOTH).heading, "Past the elastic limit, two loads at once are not worked");
});

test("the end that yields first moves with the load held, and a joint with no in-plane shear moduli says what to state", () => {
  const held = say("What in-plane shear can it take with the tension held, and which end yields first?", HELD).lines;
  assert.match(held.join(" "), /With 250 N\/mm along the joint held \(0\.967 of its own limit\): 85\.75 N\/mm of in-plane shear; it yields first at the end of step 4/);
  assert.match(held.join(" "), /With 64\.63 N\/mm along the joint held \(0\.25 of its own limit\): 136\.6 N\/mm of in-plane shear; it yields first at the start of step 1/);
  assert.match(jointAnswer("combined", HELD, "how much in-plane shear at each tension, with the others held?").heading, /^(?:In-plane shear left: .+ at .+|The elastic limit in each case)$/);
  assert.equal(jointAnswer("combined", HELD, "What is the limit in tension with no shear at all?").heading, "258.5 N/mm along the joint alone, the elastic limit");
  const none = say("what is the elastic limit envelope?", EXAMPLE.report);
  assert.equal(none.heading, "The two loads are not worked together for this joint");
  assert.match(none.lines[0], /^State both adherends' modulus and in-plane shear modulus/);
  // the word "shear" beside a pull still asks for the stress
  for (const [text, kind] of [["what is the largest shear stress with this load?", "peak"], ["what does each step pass?", "steps"], ["what is the peel under combined loading?", "outside"]] as const) assert.equal(jointQuestion(text), kind, text);
});

/** The adherends' shear through their thickness, and a range of bondline thicknesses (amendment 23). */
const THICK = yielding("example-transverse"), BONDLINES = yielding("example-bondlines");

test("what the adherends' shear through their thickness changes is said with it and without it, and that the two bound the answer", () => {
  const change = say("what does the transverse shear change?", THICK);
  assert.equal(change.heading, "The largest stress falls to 0.7457 of what it was, 25.4 % lower");
  assert.match(change.lines[0], /^With it, a third of each thickness shearing with the bond: largest shear stress 16\.9 MPa, 2\.163 times the average, elastic limit 517\.8 N\/mm\.$/);
  assert.match(change.lines[1], /^Without it: largest shear stress 22\.66 MPa/);
  assert.match(change.lines[3], /^With a quarter of each thickness instead/);
  assert.match(change.lines.at(-1)!, /the largest stress and each limit lie between the two\. The one without is the safer limit\.$/);
  assert.equal(jointAnswer("transverse", THICK, "what load does it carry with it and without it?").heading, "517.8 N/mm with it, 386.1 N/mm without");
  // wherever a limit or the largest stress is worked with that shear, the other is said beside it
  assert.match(say("what is the elastic limit?", THICK).lines.at(-1)!, /without it the elastic limit is 386\.1 N\/mm, and the limit lies between the two\.$/);
  assert.match(say("what is the largest shear stress?", THICK).lines[1], /it is 22\.66 MPa: at the bond's end the stress lies between the two\.$/);
  assert.doesNotMatch(say("what is the elastic limit?", EXAMPLE.report).lines.join(" "), /adherends' shear/);
  const none = say("what does transverse shear do?", EXAMPLE.report);
  assert.equal(none.heading, "The adherends do not shear through their thickness here");
  assert.match(none.lines[0], /^State both adherends' transverse shear moduli/);
});

test("the answer against the bondline's thickness gives what is asked at both ends of the range and five thicknesses worked", () => {
  const peak = say("How does the peak stress change with the bondline thickness?", THICK);
  assert.equal(peak.heading, "19.96 MPa at 0.05 mm, 11 MPa at 1 mm");
  assert.match(peak.lines[0], /^At 0\.05 mm: largest shear stress 19\.96 MPa, elastic limit 438\.3 N\/mm, stress 0\.5217 times that without the adherends' shear \(0\.5713 with a quarter of each thickness\)\.$/);
  assert.equal(peak.lines.filter((line) => line.startsWith("At ")).length, 5);
  assert.equal(say("how does the ratio to the Volkersen answer vary with bond thickness?", THICK).heading, "0.5217 at 0.05 mm, 0.9655 at 1 mm");
  // and the graph beside it is that ratio's (ADR-0238 amendment 1)
  assert.deepEqual(["how does the ratio to the Volkersen answer vary with bond thickness?", "How does the peak stress change with the bondline thickness?"].map((text) => asksBondlineRatio(THICK, text)), [true, false]);
  assert.equal(asksBondlineRatio(BONDLINES, "how does the ratio to the Volkersen answer vary with bond thickness?"), false, "with no transverse shear stated there is no ratio");
  assert.equal(say("how does the elastic limit depend on the adhesive thickness?", THICK).heading, "438.3 N/mm at 0.05 mm, 795.8 N/mm at 1 mm");
  assert.equal(say("would a thicker bondline help?", BONDLINES).heading, "38.26 MPa at 0.05 mm, 11.39 MPa at 1 mm");
  const one = say("would a thicker bondline help?", EXAMPLE.report);
  assert.equal(one.heading, "One bondline thickness is worked for this joint");
  assert.match(one.lines[0], /^State the thinnest and the thickest bondline/);
  assert.equal(jointAnswer("bondline", null).kind, "help");
  for (const text of ["what is the adhesive thickness?", "what is the transverse shear stress in the laminate?"]) assert.equal(["bondline", "transverse"].includes(jointQuestion(text) ?? ""), false, text);
});

/** A temperature change beside the load (amendment 24): under the load, with none and a plastic strain, and past the limit by itself. */
const COOLED = yielding("example-cooled"), COOLED_ALONE = yielding("example-cooled-alone"), COOLED_PAST = yielding("example-cooled-past");

test("what a temperature change does is answered apart from the load, and the largest stress says what each gives", () => {
  for (const text of ["how much of the peak is from the cooldown?", "what does the temperature change do?", "what is the residual stress after cure?", "what's the stress with no load after cooling?", "how does the cure temperature affect it?"]) {
    assert.equal(jointQuestion(text), "temperature", text);
    assert.equal(say(text, COOLED).heading, "11.72 MPa from the temperature change alone", text);
  }
  assert.equal(say("what load can it take without the temperature change?", COOLED).heading, "258.5 N/mm without the temperature change");
  assert.equal(say("what does the cooling do to the load it can take?", COOLED).heading, "345.1 N/mm in tension and 172 N/mm in compression");
  assert.equal(say("what is the largest shear stress?", COOLED).lines[1], "9.587 MPa of it is from the temperature change and 13.74 MPa from the load.");
  assert.match(say("what is the largest shear stress?", COOLED_ALONE).lines[0], /at no load, after the temperature change alone/);
  const none = say("what does the temperature change do?", EXAMPLE.report);
  assert.equal(none.heading, "No temperature change is stated for this joint");
  // other questions of a cooled joint are still their own, and creep is still left out
  for (const [text, kind] of [["what is the elastic limit after the cooldown?", "limit"], ["where does it yield first after cooling?", "limit"], ["what is the peak shear stress after cooling?", "peak"], ["does it include creep at the hot end?", "outside"]] as const) assert.equal(jointQuestion(text), kind, text);
});

test("after a temperature change each way has its own limit and its own load it fails at, and none past the limit by the change alone", () => {
  assert.equal(say("what is the elastic limit?", COOLED).heading, "345.1 N/mm in tension and 172 N/mm in compression");
  assert.equal(say("how much compression can it take?", COOLED).heading, "172 N/mm in compression, the elastic limit load");
  assert.equal(say("is it still elastic?", COOLED).heading, "Yes, it stays elastic at 250 N/mm");
  // the load a question names is judged against the limit of the way it acts: 200 N/mm is within the one in tension and past the other
  assert.equal(jointAnswer("limit", COOLED, "Is it still elastic at 200 N/mm of compression?").heading, "No, it is not elastic at 200 N/mm");
  assert.equal(jointAnswer("limit", COOLED, "Is it still elastic at 200 N/mm of tension?").heading, "Yes, it stays elastic at 200 N/mm");
  assert.equal(say("which end yields first in compression?", COOLED).heading, "Step 4's end yields first");
  assert.equal(say("what load does it fail at?", COOLED_ALONE).heading, "It fails at 693.8 N/mm in tension and 523.6 N/mm in compression");
  assert.equal(say("what load does it fail at in compression?", COOLED_ALONE).heading, "523.6 N/mm in compression, the load the adhesive fails at");
  assert.equal(jointAnswer("failure", COOLED_ALONE, "Will it hold 600 N/mm of compression?").heading, "No, the adhesive fails before 600 N/mm");
  assert.equal(say("is it still elastic?", COOLED_PAST).heading, "No, the temperature change alone takes it past its elastic limit");
  assert.equal(say("what load does it fail at?", COOLED_PAST).heading, "The load it fails at is not worked out");
  assert.match(say("how much of it has yielded?", COOLED_PAST).lines[0], /^The temperature change alone takes the adhesive past/);
});

test("a load that is the elastic limit to the digits shown is at it: neither past it nor under it with a reserve (ADR-0184 amendment 26)", () => {
  const at: JointReport = structuredClone(EXAMPLE.report), a = at.adhesives[0], limit = a.elastic_limit_load as number;
  a.at_load!.load = limit * 1.000002;
  a.reserve = { factor: 1 / 1.000002, percent: -0.0002, above: -limit * 2e-6 };
  assert.equal(jointHeadline(at), "The adhesive is at its elastic limit at 386.1 N/mm");
  const said = say("does it stay elastic?", at);
  assert.equal(said.heading, "Yes, but 386.1 N/mm is its elastic limit, with nothing to spare");
  assert.ok(said.lines.includes("The elastic limit is the load stated, with no reserve left."), said.lines.join(" | "));
  assert.doesNotMatch([said.heading, ...said.lines].join(" "), /past its elastic limit|over it/);
  // a load over it by a digit that shows is past it, as before
  a.at_load!.load = limit * 1.002;
  assert.match(jointHeadline(at), /^The adhesive is past its elastic limit at 386\.9 N\/mm: the limit is 386\.1 N\/mm$/);
});

test("asked what breaks first or what load the joint fails at, the least load is said first, with what is and is not checked (amendment 28)", () => {
  const BREAKS = yielding("example-breaks"), BROKEN = yielding("example-broken"), MISSING = yielding("example-breaks-missing"), TWO = yielding("example-two-breaks");
  for (const text of ["What breaks first?", "how will the repair fail?", "does the patch break before the glue?", "what is the failure mode?", "is the panel's strength enough?", "What is the expected failure load of the repair?"]) {
    assert.equal(jointQuestion(text), "breaks", text);
  }
  assert.equal(jointQuestion("at what load does the adhesive fail?"), "failure");
  assert.equal(askedOf("which of the parts lets go?", "breaks"), "breaks");
  // the joint's failure is the least of the bond's and the adherends'; the adhesive's own is still answered, and says what comes before it
  const said = say("At what load does the joint fail?", BREAKS);
  assert.equal(said.heading, "450.4 N/mm, where the right laminate breaks first");
  assert.equal(said.lines[0], "Expected to fail at 450.4 N/mm: the right laminate breaks first, at the end of step 1 (8 mm).");
  assert.ok(said.lines.includes("That is 1.802 times the load stated.") && said.lines.includes("The adhesive fails at 909.3 N/mm."), said.lines.join(" | "));
  assert.match(said.lines[said.lines.length - 1], /^Left out, and each can make the real load lower: .*bonded on one side/);
  const bond = say("At what load does the adhesive fail?", BREAKS);
  assert.equal(bond.heading, "909.3 N/mm, the load the adhesive fails at");
  assert.ok(bond.lines.includes("The joint is expected to fail before that, at 450.4 N/mm: the right laminate breaks first, at the end of step 1 (8 mm)."), bond.lines.join(" | "));
  assert.equal(say("Will the patch break at 300 N/mm?", BREAKS).heading, "Nothing that is checked fails at 300 N/mm");
  assert.equal(say("Will the patch break at 500 N/mm?", BREAKS).heading, "The joint fails before 500 N/mm");
  assert.match(say("what compression does the panel break at?", BREAKS).lines[0], /^This is for a load in tension\. State the load in compression/);
  assert.match(jointHeadline(BROKEN), /^The joint fails before 2,000 N\/mm: it is expected to fail at 450\.4 N\/mm, where the right laminate breaks first/);
  // no plastic strain: both loads, what is missing, and no failure load; the laminate with no strength is said not to be checked
  const none = say("What breaks first?", MISSING);
  assert.equal(none.heading, "The adhesive reaches its shear strength first, at 386.1 N/mm");
  assert.match(none.lines[0], /^Where the adhesive is brittle, the joint fails there, at 386\.1 N\/mm\. With its plastic shear strain stated/);
  assert.ok(none.lines.includes("The left laminate is not checked: its strength in tension is not stated."));
  assert.ok(none.lines.some((line) => /^The right laminate would break at 450\.3 N\/mm, .* if the bond held that far and stayed elastic\.$/.test(line)), none.lines.join(" | "));
  assert.match(jointHeadline(MISSING), /^The adhesive stays elastic at 250 N\/mm/);
  assert.equal(say("What breaks first?", TWO).heading, "What fails first with each adhesive");
  assert.match(jointHeadline(TWO), /^The lowest load it is expected to fail at is with film adhesive, 450\.4 N\/mm/);
  // with no adherend's strength stated, what the adhesive does is answered and the strengths are asked for
  const unstated = say("What breaks first?", DUCTILE);
  assert.equal(unstated.heading, "Not worked out: no adherend's strength is stated");
  assert.ok(unstated.lines.includes("The adhesive fails at 909.3 N/mm."), unstated.lines.join(" | "));
});

test("asked which ply fails first, the first ply is named with its angle, its way of failing and where, as where damage begins (amendment 29)", () => {
  const PLIES = yielding("example-plies"), PAST = yielding("example-plies-past"), ALIKE = yielding("example-plies-alike"), MISSING = yielding("example-plies-missing");
  for (const text of ["Which ply fails first?", "what angle is the first ply to fail?", "does a 90 ply crack before the glue?", "first ply failure load?"]) assert.equal(jointQuestion(text), "breaks", text);
  assert.notEqual(jointQuestion("how many plies are in step 2?"), "breaks");
  const said = say("Which ply fails first?", PLIES);
  assert.equal(said.heading, "659.5 N/mm, where ply 2 (90°) of the right laminate fails first");
  assert.equal(said.lines[0], "Expected to start failing at 659.5 N/mm: ply 2 (90°) of the right laminate fails first, at the end of step 3 (24 mm).");
  assert.match(said.lines[1], /^This is where the laminate's damage begins\..*stresses from the cure are left out\.$/);
  assert.ok(said.lines.includes("The right laminate: its first ply, ply 2 (90°) of the 6 there from the bottom face, fails at 659.5 N/mm, at the end of step 3 (24 mm), in tension across its fibres by maximum stress. "
    + "Its stresses there: −223.9 along its fibres, 55 across them and −6.714 in shear, in MPa."), said.lines.join(" | "));
  assert.equal(say("Does a ply fail at 700 N/mm?", PLIES).heading, "The joint starts to fail before 700 N/mm");
  assert.match(jointHeadline(PAST), /^The joint starts to fail before 2,000 N\/mm: it is expected to start failing at 659\.5 N\/mm, where ply 2 \(90°\)/);
  // plies all at one angle fail together: the laminate breaks there, and nothing is said of what it carries after
  const alike = say("Which ply fails first?", ALIKE);
  assert.equal(alike.heading, "316 N/mm, where the right laminate (its plies all at 0°) breaks first");
  assert.ok(!alike.lines.some((line) => /damage begins/.test(line)) && alike.lines.some((line) => /its 0° plies fail at 316 N\/mm, .* by Tsai-Wu\./.test(line)), alike.lines.join(" | "));
  // a ply with a strength not stated is not checked, and what it needs is named
  assert.ok(say("Which ply fails first?", MISSING).lines.includes("The right laminate is not checked: its ply's F2t and F6 are not stated."));
  assert.match(jointHeadline(MISSING), /the right laminate is not checked$/);
});

test("the middle of the bond is a place of its own, asked alone, with the ends, or beside the largest", () => {
  const one: { stations?: { at?: object[] }; steps: unknown[] } = { stations: {}, steps: [{ length: 30 }] }, steps: typeof one = { stations: {}, steps: [{ length: 10 }, { length: 30 }, { length: 8 }] };
  const at = (joint: typeof one, question: string) => withPlaceAsked(joint as unknown as JointTable, question)?.stations?.at;
  for (const question of ["What is the shear stress at the middle of the joint?", "the shear at mid-overlap", "and its value at the middle?", "What is tau at the centre of the bond line?", "shear stress at x = L/2"])
    assert.deepEqual(at(one, question), [{ step: 1, fraction: 0.5 }], question);
  assert.deepEqual(at(steps, "shear at the middle of the joint"), [{ step: 2, fraction: 14 / 30 }], "half the length of every step together");
  assert.deepEqual(at(one, "the shear at the ends and at the middle"), [{ step: 1, fraction: 0 }, { step: 1, fraction: 0.5 }, { step: 1, fraction: 1 }]);
  for (const question of ["the shear in the middle adherend", "the shear at the middle of the plate", "the load at the middle of each step"]) assert.equal(at(one, question), undefined, question);
  assert.deepEqual(at(steps, "the shear at the middle of step 2"), [{ step: 2, fraction: 0.5 }]);
  // a plan's own words, and a question the page reads by itself
  assert.equal(askedOf("What is the shear stress at the middle of the joint?", "stations"), "place");
  assert.equal(jointQuestion("what is the shear stress at the middle of the bond?"), "place");
  const both = "What are the largest shear stress and its value at the middle?";
  assert.equal(askedOf(both, "peak"), "peak");
  assert.ok(middleToo("peak", both) && !middleToo("peak", "what is the largest shear stress?") && !middleToo("limit", both));
  const there = { kind: "answer" as const, heading: "0.4 MPa, at the middle of the bond (15 mm)", lines: ["By hand."], asks: "place" as const };
  assert.equal(withMiddle(jointAnswer("peak", EXAMPLE.report, both), there).lines[0], "0.4 MPa, at the middle of the bond (15 mm).");
});

test("a joint worked with the library's typical values says so in each answer, by the name its plan gave them (ADR-0240)", () => {
  const report = structuredClone(EXAMPLE.report);
  report.adhesives[0].name = "Film A (typical values)";
  for (const asks of ["peak", "limit", "stations"] as const) {
    assert.equal(jointAnswer(asks, report).lines.at(-1), "Worked with typical published values for Film A, not design values. The plan names their source.", asks);
    assert.ok(!jointAnswer(asks, EXAMPLE.report).lines.some((l) => /typical/.test(l)), asks);
  }
});

test("what would make the joint stronger, with no value to try, is worked by a plan and not answered with the load it has (ADR-0238 amendment 4)", () => {
  for (const text of ["How could I raise the load it fails at?", "How do I lower the peak shear stress?", "What can we do to increase the elastic limit?"]) {
    assert.equal(routeJointAsk(text, true).route, "joint-plan", text);
    assert.equal(routeJointAsk(text, false).route, "joint-answer", `${text} with no model`);
  }
  assert.equal(routeJointAsk("What load does it fail at?", true).route, "joint-answer");
});

test("the average and how many times it the largest is are said where they are asked for", () => {
  const asked = say("What are the average and the largest shear stress?", EXAMPLE.report), average = EXAMPLE.report.adhesives[0].at_load!.average!;
  assert.ok(asked.lines.includes(`The average over the bond is ${shown(average.shear)} MPa: the largest is ${shown(average.times)} times it.`));
  assert.ok(!say("What is the largest shear stress?", EXAMPLE.report).lines.some((l) => l.startsWith("The average")));
});

test("a load asked for with its part of the plate's strength is answered with both (amendment 44)", () => {
  const ask = "What load makes the film yield, and what percentage of the strap's strength is that?";
  const report = structuredClone(EXAMPLE.report);
  report.adhesives[0].breaks = { ...(report.adhesives[0].breaks ?? { direction: "tension", first: null, missing: [] }), adherends: {
    load_in: { checked: true, whole: 1000, bond_holds: { limit: 0.4 } }, load_out: { checked: false } } } as never;
  const lines = jointAnswer("limit", report, ask).lines;
  assert.ok(lines[0].startsWith("The adhesive reaches its elastic limit at 40 % of what "), lines[0]);
  assert.ok(!jointAnswer("limit", report, "What load makes the film yield?").lines.some((l) => l.includes(" % of what ")));
});

test("a joint is never said to hold where bending, peel, a part or buckling is not checked, and a part that breaks first leads (amendment 45)", () => {
  const BREAKS = yielding("example-breaks"), TWO = yielding("example-two-breaks");
  const holds = ["Does it hold?", "Can it carry this load?", "Is it safe at this load?", "Will the bond take it?", "Will it fail at this load?"];
  for (const report of [DUCTILE, YIELDS, EXAMPLE.report, BREAKS, TWO]) for (const asks of ["limit", "failure", "breaks"] as const) for (const text of holds) {
    const said = jointAnswer(asks, report, text), whole = [said.heading, ...said.lines].join(" ");
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b|^Nothing fails/, `${asks}: ${text}`);
    assert.match(whole, /peel/, `${asks}: ${text}`);
  }
  // the first line under it names what is not checked, the parts by whether their strength is stated
  assert.equal(jointAnswer("failure", DUCTILE, "Does it hold?").lines[0], "The adhesive holds in shear. Not checked: bending of the overlap, peel and whether either part breaks. Any of them can make the joint fail at less.");
  assert.equal(jointAnswer("breaks", BREAKS, "Does it hold?").lines[0], "Not checked: bending of the overlap and peel. Any of them can make the joint fail at less.");
  assert.match(jointAnswer("failure", YIELDS, "Does it hold?").lines[0], /^The adhesive yields and holds in shear\. Not checked: /);
  // the right laminate breaks at 450.4 and the adhesive fails at 909.3: whichever word asks, the laminate's load leads
  for (const asks of ["limit", "failure", "breaks"] as const) for (const text of ["Does it hold at 500 N/mm?", "Does the adhesive hold at 500 N/mm?", "Is it still elastic at 500 N/mm?"])
    assert.equal(jointAnswer(asks, BREAKS, text).heading, "The joint fails before 500 N/mm", `${asks}: ${text}`);
  // a pushed joint names buckling, by its load or by the question
  const pushed = { ...DUCTILE, adhesives: DUCTILE.adhesives.map((a) => ({ ...a, at_load: a.at_load && { ...a.at_load, load: -a.at_load.load } })) };
  assert.match(jointAnswer("failure", pushed, "Does it hold?").lines[0], /peel, whether either part breaks and buckling\./);
  assert.match(jointAnswer("limit", pushed, "What is the elastic limit load?").lines.at(-1)!, /whether it buckles first is not checked\./);
  assert.match(jointAnswer("failure", DUCTILE, "Does it hold when it is pushed?").lines[0], /buckling\./);
  assert.doesNotMatch(jointAnswer("failure", DUCTILE, "Does it hold?").lines.join(" "), /buckl/i);
});

test("each adherend's own stress, the bond's average and the stiffness ratio are answered in the form asked for (ADR-0184 amendment 47)", () => {
  const read = (name: string): JointReport => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")).report;
  const lap = read("double-lap"), stepped = read("example-answer"), limit = read("example-limit"), doubler = read("doubler");
  // the one named leads, and one that is stepped is more stressed where it is thin than past the bond
  const own = stepped.adhesives[0].at_load!.adherend_stress!;
  assert.match(jointAnswer("stress", lap, "What is the stress in the outer plates?").heading, /^100 MPa in each of the outer plates$/);
  assert.match(jointAnswer("stress", stepped, "What is the largest stress in the right laminate?").heading, new RegExp(`^${shown(own.load_out.value)} MPa in the right laminate$`));
  const over = jointAnswer("stress", stepped, "What is the stress in the right laminate over the cut?");
  assert.match(over.heading, new RegExp(`^${shown(own.load_out.full!)} MPa in the right laminate$`));
  assert.ok(own.load_out.full! < own.load_out.value && over.lines.some((l) => l.includes(`${shown(own.load_out.value)} MPa, largest at`) && l.includes("past the bond")));
  assert.ok(over.lines.some((l) => /no bending in it/.test(l)), "what it leaves out is said");
  // asked as the largest stress "in the laminates" it is the same answer, and no longer a refusal
  assert.match(jointAnswer("peak", stepped, "what is the largest stress in the left laminate?").heading, /^[\d,.]+ MPa in the left laminate$/);
  // the average over the bond leads where it is asked for; a doubler's bond has none
  const state = lap.adhesives[0].at_load!;
  const average = jointAnswer("average", lap, "What is the average shear stress in the glue?");
  assert.equal(average.heading, `${shown(state.average!.shear)} MPa on average over the bond`);
  assert.ok(average.lines[0].includes(`is ${shown(state.average!.times)} times it`));
  assert.match(jointAnswer("average", doubler).lines[0], /averages to nothing/);
  // the ratio both ways round
  const ratio = jointAnswer("stiffness", doubler);
  assert.match(ratio.heading, /^The doubler: E·t is 0\.6667 times that of the skin$/);
  assert.ok(ratio.lines.some((l) => l.includes("1.5 times")));
  // a stress asked for beside the load that brings the adhesive to its strength is given at that load
  const both = jointAnswer("limit", limit, "What load, and what remote stress in the left laminate, keeps the glue within its strength?");
  assert.match(both.lines[0], /^The adherends' average stress along the load past the bond, at its elastic limit, 386\.1 N\/mm: [\d,.]+ MPa in the left laminate/);
  assert.ok(!jointAnswer("limit", limit, "What load brings the adhesive to its shear stress limit?").lines[0].startsWith("The adherends'"));
  assert.ok(!jointAnswer("limit", limit, "What pull brings the glue to 35 MPa?").lines.some((l) => /Not compared/.test(l)), "the strength named is no load to compare");
});

test("a question at that load is answered at the load the question before it found (ADR-0184 amendment 47)", () => {
  assert.equal(atThatLoad("What is the stress in the patch at that load?", ["limit"]), "What is the stress in the patch at that load? (at the elastic limit)");
  assert.equal(atThatLoad("And the average stress at that load?", ["limit", "failure"]), "And the average stress at that load? (at the load it fails at)");
  assert.equal(atThatLoad("What is the stress in the patch?", ["failure"]), "What is the stress in the patch?");
  assert.equal(atThatLoad("What is the peak at that load?", ["peak"]), "What is the peak at that load?");
  const ductile: JointReport = JSON.parse(readFileSync("tests/fixtures/joint/example-ductile.json", "utf8")).report;
  const at = jointAnswer("stress", ductile, atThatLoad("What is the stress in the left laminate at that load?", ["failure"]));
  assert.ok(at.lines[0].includes("at the load it fails at"));
  assert.equal(at.heading, `${shown(ductile.adhesives[0].at_failure!.adherend_stress!.load_in.value)} MPa in the left laminate`);
});

test("a stress the adhesive is held to that is not its strength is answered at that stress, and never with the strength's load (ADR-0184 amendment 47)", () => {
  const read = (name: string): JointReport => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")).report;
  for (const name of ["double-lap", "example-answer", "example-limit", "example-ductile"]) {
    const report = read(name), limit = report.adhesives[0].elastic_limit_load!, at = shown((limit * 20) / 35);
    for (const question of ["What is the largest load that keeps the adhesive within 20 MPa?", "What load brings the adhesive's largest shear stress to 20 MPa?", "What load can it take with the glue below 20 MPa?", "What pull keeps the shear in the bond of the patch under 20 MPa?"]) {
      const said = jointAnswer("limit", report, question);
      assert.equal(said.heading, `${at} N/mm, where the adhesive peaks at 20 MPa`, question);
      assert.ok(said.lines.some((l) => l.includes(`reaches its own shear strength, 35 MPa, at ${shown(limit)} N/mm`)));
    }
    const own = report.adhesives[0].at_limit!.adherend_stress!.load_in, stressed = jointAnswer("limit", report, "What is the largest remote stress in the sheet with the adhesive below 20 MPa?");
    assert.ok(stressed.lines[0].includes(`${shown((Math.abs(own.full ?? own.value) * 20) / 35)} MPa`), stressed.lines[0]);
    // written as the strength itself it is the elastic limit, and past the strength the strength governs
    assert.match(jointAnswer("limit", report, "What load keeps the adhesive within 35 MPa?").heading, /the elastic limit load$/);
    // the words round the number, another number in front of it and the place of the adhesive's name change nothing
    for (const question of ["At what load does the stress reach 20 MPa in the adhesive?", "What load does it take to reach 20 MPa in the glue line?", "The adhesive strength is 35 MPa. What is the largest load that keeps the adhesive within 20 MPa?",
      "We carry 200 N/mm now. At what load does the adhesive reach 20 MPa?", "With 20 mm of overlap left, at what load does the adhesive reach 20 MPa?"]) assert.equal(jointAnswer("limit", report, question).heading, `${at} N/mm, where the adhesive peaks at 20 MPa`, question);
    for (const question of ["At what load does the adhesive reach half its strength?", "What load keeps the adhesive at 50 % of 35 MPa?", "What load brings the glue to half of the adhesive's shear strength?"])
      assert.equal(jointAnswer("limit", report, question).heading, `${shown(limit / 2)} N/mm, where the adhesive peaks at 17.5 MPa`, question);
    // where nobody says whose stress it is, the heading says the stress its load is for, and the line which it is not
    for (const question of ["At what load does it reach 20 MPa?", "At what load does the sheet reach 100 MPa and the adhesive 20 MPa?", "What load takes the FM73 to 20 MPa?", "At what load does the sheet reach half its strength?"]) {
      const said = jointAnswer("limit", report, question);
      assert.equal(said.heading, `${shown(limit)} N/mm, the elastic limit load, where the adhesive reaches its 35 MPa`, question);
      assert.match(said.lines.find((l) => l.startsWith("This is the load at"))!, /not at (?:100 MPa or )?(?:20 MPa|half its strength): /);
    }
    const past = jointAnswer("limit", report, "What load keeps the adhesive below 60 MPa?");
    assert.ok(past.heading.startsWith(`${shown(limit)} N/mm`) && past.lines[0].startsWith("60 MPa is more than the adhesive's shear strength, 35 MPa"));
    // a stress of another part, or of none named, is not the one this load is found at, and that is said
    for (const question of ["What load keeps the sheet below 75 MPa?", "What load keeps it below 20 MPa?"]) assert.ok(jointAnswer("limit", report, question).lines.some((l) => /^This is the load at the adhesive's own shear strength, not at /.test(l)), question);
  }
  const lap = read("double-lap");
  // no Yes and no No: the question may name another load, or ask of the whole joint
  const most = `${shown((lap.adhesives[0].elastic_limit_load! * 20) / 35)} N/mm, where the adhesive peaks at 20 MPa`;
  for (const question of ["Does the adhesive stay below 20 MPa?", "Does the glue exceed 20 MPa?", "Does 180 N/mm keep the adhesive within 20 MPa?", "Can we double the load with the adhesive below 20 MPa?", "Will the joint hold if we keep the adhesive below 20 MPa?", "Is the joint safe if the adhesive is limited to 20 MPa?"]) {
    const said = jointAnswer("limit", lap, question);
    assert.equal(said.heading, most, question);
    assert.ok(said.lines.includes("At the load stated, 600 N/mm, it peaks at 29.3 MPa."), said.lines.join(" / "));
  }
  assert.doesNotMatch(jointAnswer("limit", lap, "Is it below 20 MPa?").heading, /^(?:Yes|No)/);
  assert.doesNotMatch(jointAnswer("limit", lap, "Does the adhesive stay below 60 MPa at 900 N/mm?").heading, /^(?:Yes|No)/);
  // with a temperature change the stress does not grow with the load alone, so it is not worked and says so first
  const warm = jointAnswer("limit", { ...lap, temperature: { change: -100 } } as unknown as JointReport, "What load keeps the adhesive within 20 MPa?");
  assert.match(warm.kind === "answer" ? warm.lines[0] : "", /^This is not worked at 20 MPa/);
});

test("that load is the bond's where the bond goes first, and a load the question states is kept (ADR-0184 amendment 47)", () => {
  const ductile: JointReport = JSON.parse(readFileSync("tests/fixtures/joint/example-ductile.json", "utf8")).report, first = (which: string) => ({ ...ductile, adhesives: [{ ...ductile.adhesives[0], breaks: { direction: "tension", load: 800, first: which, missing: [] } }] }) as unknown as JointReport;
  const asked = "And the strap's stress at that load?";
  assert.match(atThatLoad(asked, ["breaks"], first("adhesive")), /\(at the load it fails at\)$/);
  assert.equal(atThatLoad(asked, ["breaks"], first("load_in")), asked);
  assert.match(notThere(asked, ["breaks"], first("load_in"))!, /^This is at the load stated, not at the load the joint breaks at/);
  assert.equal(notThere(asked, ["breaks"], first("adhesive")), null);
  assert.equal(atThatLoad("What is the peak shear at this load of 500 N/mm?", ["limit"]), "What is the peak shear at this load of 500 N/mm?");
});
