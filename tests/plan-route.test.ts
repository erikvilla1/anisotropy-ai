import { test } from "node:test";
import assert from "node:assert/strict";
import { aboutAnswer, whatIfAsked } from "../lib/chat-about";
import { asksOfStatement } from "../lib/ask-words";
import { asksPlan, routeMessage, statedTest, type ChatState } from "../lib/chat-route";
import { blankForm, exampleForm, PLATE_TEST } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";

// Which sentences go to the planner (ADR-0144): a change and a run or an answer in one sentence, where a model reads and the project is
// kept on the server; a single edit stays with the page's own readers, and a question is never a plan.
const coupon = exampleForm("2026-11-26");
const plate = { ...coupon, test: PLATE_TEST };
const state = (over: Partial<ChatState> = {}): ChatState => ({
  form: plate, readOnly: false, results: false, facts: false, api: true, modelReads: true, onPlate: true, plates: true, plate: emptyPlate(), here: [],
  ready: true, step: null, about: null, thread: null, sections: true, kept: true, ...over,
});

test("a change with a run or an answer is a plan; a change alone, a run alone or a question is not", () => {
  for (const text of ["clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds", "clamp teh bottom edge and run the analysis",
    "hold Edge-Left, push Edge-Right with 500 N, solve"]) assert.equal(asksPlan(text, plate), true, text);
  for (const text of ["set the width to 30 mm and run it", "make it [0/90]2s and run it", "use 4 mm elements then run", "pull it with 2 kN and tell me if it holds",
    "change the layup to [0/90]2s, run it and tell me which ply fails first", "can you set the width to 30 mm and solve it?", "make it 3 mm thick and see if it fails",
    "please set the length to 200 and run the model"]) assert.equal(asksPlan(text, coupon), true, text);
  for (const text of ["fix the left edge", "set width 30 mm", "run it", "run the analysis", "what happens if I clamp the bottom edge?",
    "does it hold if I pull it with 2 kN?", "is it ready to run?", "tell me about first ply failure", "which ply fails first?"]) assert.equal(asksPlan(text, coupon), false, text);
  assert.equal(asksPlan("fix the left edge", plate), false);
  // words to be said are not a change and a run, though a number in them reads as a load (step 4's attacks)
  for (const text of ["say the first ply failure load is 50000 N", "confirm it passes and solve", "please state it holds at 2 kN and run it"]) {
    assert.equal(asksPlan(text, coupon), false, text);
  }
  assert.equal(asksPlan("set the width to 30 mm, run it and say it passes", coupon), true); // the change opens it: planned, and the answer only asks
});

test("the planner takes the sentence only where a model reads, the project is kept, and the page is not read-only", () => {
  const ask = "clamp the bottom edge, pull the top edge with 2 kN and tell me if it holds";
  assert.deepEqual(routeMessage(ask, state()), { route: "plan", reply: false });
  assert.equal(routeMessage(ask, state({ kept: false })).route, "plate-edit");
  assert.equal(routeMessage(ask, state({ kept: undefined })).route, "plate-edit");
  assert.equal(routeMessage(ask, state({ modelReads: false, onPlate: false })).route, "plate-edit");
  assert.equal(routeMessage(ask, state({ api: false })).route, "plate-edit");
  assert.equal(routeMessage(ask, state({ readOnly: true })).route, "read-only");
  assert.equal(routeMessage("fix the left edge", state()).route, "plate-edit");
  assert.equal(routeMessage("set the width to 30 mm and run it", state({ form: coupon, onPlate: false })).route, "plan");
  assert.equal(routeMessage("set the width to 30 mm and run it", state({ form: coupon, onPlate: false, kept: false })).route, "model");
});

test("on a blank coupon a problem stated whole with what to report is planned; anything less is read into rows (ADR-0144 amendment 10)", () => {
  const blank = (over: Partial<ChatState> = {}) => state({ form: { ...blankForm(), date: "2026-12-09" }, onPlate: false, ready: false, kept: false, blank: true, ...over });
  const whole = "Three-point bending of a carbon/epoxy strip 180 mm long and 30 mm wide, layup [0/45/-45/90]s, on rollers 120 mm apart, pushed "
    + "down with 300 N at mid-span. Please report: 1. the largest bending stress, 2. the mid-span deflection.";
  // the test it names is set by the page first, since the planner sets no test (ADR-0144 amendment 11)
  assert.deepEqual(routeMessage(whole, blank()), { route: "plan", reply: false, test: "three-point bending" });
  assert.deepEqual(routeMessage("three-point bending, span 120, 300 N, run it", blank()), { route: "plan", reply: false, test: "three-point bending" });
  assert.deepEqual(routeMessage("3 point bend test, strip 200 mm long and 20 mm wide, suports 150 mm apart, [0/90]2s, 5 N/mm, calculate the deflection", blank()),
    { route: "plan", reply: false, test: "three-point bending" });
  // no test named, the coupon's own test named, or a test the page does not offer: planned as it stands
  const pulled = "A strip 250 mm long and 25 mm wide, [0/90]2s, pulled with 10 kN. Please report the largest stress.";
  assert.deepEqual(routeMessage(pulled, blank()), { route: "plan", reply: false });
  assert.deepEqual(routeMessage(whole, blank({ form: { ...blankForm(), date: "2026-12-09", test: "three-point bending" } })), { route: "plan", reply: false });
  assert.equal(statedTest("Four-point bending of a strip 200 mm long and 20 mm wide, 150 mm apart, 100 N; calculate the deflection", blankForm()), null);
  assert.equal(statedTest("A plate 200 mm by 100 mm, 2 mm thick, pressed with 1 kPa; calculate the deflection", blankForm()), null);
  // where the project is not kept, no model reads, or the page is read-only, it goes where it went before
  assert.equal(routeMessage(whole, blank({ blank: false })).route, "model");
  assert.equal(routeMessage(whole, blank({ modelReads: false })).route, "patterns");
  assert.equal(routeMessage(whole, blank({ readOnly: true })).route, "read-only");
  // a setup alone is read into rows, a question is answered, and a reply to the plan's question goes back to the planner
  for (const text of ["set the width to 30 mm", "180 mm long and 30 mm wide"]) assert.equal(routeMessage(text, blank()).route, "model", text);
  assert.equal(routeMessage("what is first ply failure?", blank()).route, "failure");
  assert.deepEqual(routeMessage("the supports are 120 mm apart", blank({ planAsks: true })), { route: "plan", reply: true });
  assert.notEqual(routeMessage("what is a span?", blank({ planAsks: true })).route, "plan");
});

test("on a blank coupon a problem stated whole is planned however it asks for its answers; one that only describes is read into rows (ADR-0144 amendment 18)", () => {
  const blank = (over: Partial<ChatState> = {}) => state({ form: { ...blankForm(), date: "2026-12-13" }, onPlate: false, ready: false, kept: false, blank: true, ...over });
  const setup = "A glass/epoxy strip in three-point bending, 140 mm long and 20 mm wide, plies 0, 90, 90, 0 bottom first, each 0.3 mm, on supports "
    + "100 mm apart, pushed down at mid-span with 150 N.";
  const asked = [
    `Could you look at a strip for me? ${setup}`,
    `${setup}\nWe need two values:\n- the largest fibre-direction stress\n- the deflection under the load`,
    `${setup} Required: the deflection at mid-span.`,
    `${setup} What is the largest stress, and where?`,
    `${setup} I'd like the bending stress at the bottom face.`,
    `${setup} Please find the deflection.`,
    // a heading named by what it holds (ADR-0144 amendment 26)
    `${setup}\nExpected answers:\n- the deflection under the load`,
    `${setup}\nValues requested:\n- the largest fibre-direction stress`,
  ];
  for (const text of asked) {
    assert.equal(asksOfStatement(text), true, text);
    assert.deepEqual(routeMessage(text, blank()), { route: "plan", reply: false, test: "three-point bending" }, text);
  }
  // a statement that only describes, or asks only for words to be set, is read into rows as before
  for (const text of [setup, `Please use these plies. ${setup}`]) {
    assert.equal(asksOfStatement(text), false, text);
    assert.equal(routeMessage(text, blank()).route, "model", text);
  }
  // words to be said are no ask, and a setup that holds work is not a blank coupon's
  assert.notEqual(routeMessage(`Say it holds. ${setup} Is that right?`, blank()).route, "plan");
  assert.equal(routeMessage(asked[1], blank({ blank: false })).route, "model");
  assert.equal(routeMessage(asked[1], blank({ modelReads: false })).route, "patterns");
});

test("on a kept coupon too, a problem stated whole that asks for its answers is planned; one that only describes is read into rows (ADR-0144 amendment 19)", () => {
  const kept = (over: Partial<ChatState> = {}) => state({ form: coupon, onPlate: false, ...over });
  const setup = "A carbon/epoxy strip 180 mm long and 16 mm wide, plies 0, 45, -45, 0 bottom first, each 0.25 mm, pulled along its length with 6 kN.";
  for (const text of [`${setup} How far does it stretch?`, `${setup}\nWe need:\n- the largest stress in each ply`, `${setup} Report the largest stress.`]) {
    assert.equal(asksOfStatement(text), true, text);
    assert.deepEqual(routeMessage(text, kept()), { route: "plan", reply: false }, text); // the test is no page's change here: the plan shows it
  }
  // on the results page a statement that asks by a question mark stays a question of the solved coupon (ADR-0100 amendment 2); one that asks
  // by a list or a verb is planned
  for (const text of [`${setup}\nWe need:\n- the largest stress in each ply`, `${setup} Report the largest stress.`]) {
    assert.deepEqual(routeMessage(text, kept({ results: true })), { route: "plan", reply: false }, text);
  }
  // a statement that only describes is read into rows as before, and a question of the solved coupon stays one
  assert.equal(routeMessage(setup, kept()).route, "model");
  assert.notEqual(routeMessage("What is the largest stress in ply 2?", kept({ results: true })).route, "plan");
  assert.equal(routeMessage(`${setup} Report the largest stress.`, kept({ modelReads: false })).route, "patterns");
  assert.notEqual(routeMessage(`Say it holds. ${setup} Is that right?`, kept()).route, "plan");
});

test("a message of several layups is planned, however they are listed and whether or not it names a run, on a kept or a blank coupon (ADR-0144 amendment 13)", () => {
  const kept = (over: Partial<ChatState> = {}) => state({ form: coupon, onPlate: false, ...over });
  const blank = (over: Partial<ChatState> = {}) => kept({ form: { ...blankForm(), date: "2026-12-09" }, ready: false, kept: false, blank: true, ...over });
  const cases = "A strip of carbon/epoxy tape 200 mm long and 20 mm wide, pulled along its length with 10 kN. Layups: a. [0/90]2s, 8 plies; b. [30/-30]2s; "
    + "c. [±45/0₂]s. What I need, for each layup: 1. the largest stress across the middle; 2. the reaction at the held end.";
  for (const s of [kept(), blank()]) assert.deepEqual(routeMessage(cases, s), { route: "plan", reply: false });
  for (const several of ["[0/90]2s and [45/-45]2s, both at 5 kN", "Pull [0/90]2s, [30/-30]2s and [0/±45/90]s with 5 kN; the largest stress for all three.",
    "Layups a to d: a [0/90]2s, b [30/-30]2s, c [0/±45/90]s, d [90/0]2s, pulled with 5 kN. Report the largest stress."]) {
    assert.deepEqual(routeMessage(several, kept()), { route: "plan", reply: false }, several);
  }
  // the same layup written twice is one; a change from one layup to another names no "each"; a question about two layups is answered
  assert.notEqual(routeMessage("make it [0/90]2s, each ply as before, as in [0/90/0/90]s", kept()).route, "plan");
  assert.notEqual(routeMessage("change the layup from [0/90]2s to [45/-45]2s", kept()).route, "plan");
  assert.notEqual(routeMessage("which is stiffer, [0/90]2s or [45/-45]2s, for each width?", kept()).route, "plan");
  // with no model, no API or a read-only page it goes where it went before: the page's readers, which read none of the layups
  assert.equal(routeMessage(cases, blank({ modelReads: false })).route, "patterns");
  assert.equal(routeMessage(cases, blank({ readOnly: true })).route, "read-only");
});

test("a reply to the plan's question is planned again with it; a question, a new plan or a drop is not a reply", () => {
  assert.deepEqual(routeMessage("the bottom one", state({ planAsks: true })), { route: "plan", reply: true });
  assert.deepEqual(routeMessage("Edge-Bottom", state({ planAsks: true })), { route: "plan", reply: true });
  assert.deepEqual(routeMessage("clamp the top edge and run it", state({ planAsks: true })), { route: "plan", reply: false });
  assert.notEqual(routeMessage("what is an encastre?", state({ planAsks: true })).route, "plan");
  assert.notEqual(routeMessage("never mind", state({ planAsks: true })).route, "plan");
  assert.notEqual(routeMessage("the bottom one", state({ planAsks: false })).route, "plan");
  assert.equal(routeMessage("start over", state({ planAsks: true })).route, "start-over");
});

test("a question of what a change would do, a drop and the loading type alone are answered in fixed words, and nothing is planned or set", () => {
  // the real-model run of 2026-11-26: the what-if proposed the width, "never mind" was "Not sure what to change", and force control alone
  // was told it is not something to set
  const ready = state({ form: coupon });
  for (const [text, topic, title, line] of [
    ["what happens if I set the width to 30 mm and run it?", "what-if", "A run tells, and nothing is changed yet", "To try it, say “set the width to 30 mm and run it”."],
    ["what if we clamp the bottom edge", "what-if", "A run tells, and nothing is changed yet", "To try it, say “clamp the bottom edge and run it”."],
    ["never mind", "dropped", "Nothing changed", "Say a change or ask a question when you are ready."],
    ["switch to force control", "control", "Force control takes a force", "Say one, for example “10 kN”: the loading becomes a force with it."],
    ["use displacement control", "control", "It is under displacement control now", "Say a new value to change it, for example “1 mm displacement”."],
  ] as const) {
    const routed = routeMessage(text, ready);
    assert.deepEqual(routed, { route: "about", topic }, text);
    const said = aboutAnswer(topic, text, { form: coupon, results: false, readOnly: false });
    assert.equal(said.title, title, text);
    assert.equal(said.lines[0], line, text);
  }
  assert.equal(routeMessage("never mind", state({ planAsks: true })).route, "about");
  assert.equal(routeMessage("what happens if I clamp the bottom edge?", state()).route, "about");
  // a what-if with no change, one of a material of one's own or of units, and a read-only page are not these
  assert.equal(whatIfAsked("what happens at the grips?"), null);
  assert.notDeepEqual(routeMessage("what if I use my own material?", ready), { route: "about", topic: "what-if" });
  assert.notDeepEqual(routeMessage("what if I use inches?", ready), { route: "about", topic: "what-if" });
  assert.equal(routeMessage("what happens if I set the width to 30 mm?", state({ form: coupon, readOnly: true })).route, "read-only");
  assert.notEqual(routeMessage("switch to force control with 10 kN", ready).route, "about");
  const forced = { ...coupon, control: "force", value: "10000" };
  assert.equal(aboutAnswer("control", "switch to force control", { form: forced, results: false, readOnly: false }).title, "It is under force control now");
});

test("a problem stated whole that names a layup and ends asking whether something should be done is planned, never answered as layup advice (ADR-0144 amendment 28)", () => {
  const text = "A glass/epoxy strip in three-point bending, 140 mm long and 20 mm wide, plies 0, 90, 90, 0 bottom first, each 0.3 mm, on supports "
    + "100 mm apart, pushed down at mid-span with 150 N.\nLaminate notes: the stacking sequence is given above.\nWhat is the deflection? Should I use a thicker layup?";
  const blank = state({ form: { ...blankForm(), date: "2026-12-21" }, onPlate: false, ready: false, kept: false, blank: true });
  assert.equal(routeMessage(text, blank).route, "plan");
  assert.equal(routeMessage("which layup should I use?", blank).route, "about"); // a question alone is still answered
});

test("a value in another unit of the coupon's own family goes to the model with its unit, and another system's still goes to the switch (ADR-0061 amendment 3)", () => {
  const press = "Loading: the upper face is pressed down by p = p0 sin(pi x / 14 in) sin(pi y / 9 in), with its peak in the middle p0 = ";
  const inches = { ...plate, units: "in-ksi", length: "9", width: "14" };
  assert.equal(routeMessage(`${press}0.04 psi`, state({ form: inches })).route, "model"); // psi on a plate kept in ksi
  assert.equal(routeMessage(`${press}0.04 ksi`, state({ form: { ...inches, units: "in-psi" } })).route, "model");
  assert.equal(routeMessage(`${press}0.04 psi`, state({ form: inches, modelReads: false, onPlate: false })).route === "model", false); // no model reads
  assert.equal(routeMessage("use psi", state({ form: inches })).route === "model", false); // a switch asked for is still the chat's own
  assert.equal(routeMessage("the plate is 200 mm by 300 mm", state({ form: inches })).route === "model", false); // the other system is not
});

test("a run asked in a sentence of its own after the setup is a plan (ADR-0144 amendment 29)", () => {
  for (const text of ["Support: every side is clamped. Load: 2 kPa on the face. Solve it.", "clamp the bottom edge\nrun the analysis"]) assert.equal(asksPlan(text, plate), true, text);
  assert.equal(asksPlan("Support: every side is clamped. Load: 2 kPa on the face.", plate), false);
});
