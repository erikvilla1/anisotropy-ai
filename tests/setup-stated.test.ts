import { test } from "node:test";
import assert from "node:assert/strict";
import { ANSWERED_ONCE_SOLVED, askedOfResult, changesRows, modelAsksResults, resultOnceSolved, routeMessage, statesSetup, type ChatState } from "../lib/chat-route";
import { blankForm, exampleForm, PLATE_TEST } from "../lib/studio-form";

// A message that states a setup is read as one before it is read as a question of results (ADR-0100 amendment 2): a problem stated whole,
// with what to report at its end, was answered "No results to read yet", or with the largest stress of the coupon already solved.
const coupon = exampleForm("2026-12-04");
const state = (over: Partial<ChatState> = {}): ChatState => ({
  form: coupon, readOnly: false, results: false, facts: false, api: true, modelReads: true, onPlate: false, plates: true, here: [],
  ready: true, step: null, about: null, thread: null, sections: true, kept: false, ...over,
});

const STATED = [
  "A 250 mm by 25 mm coupon of IM7/8552, [0/90]2s, 0.125 mm plies, pulled with 12 kN. I need the largest stress in each ply.",
  "Our next coupon is 200 mm x 20 mm, [0/90]2s IM7/8552, 0.15 mm plies, loaded to 8 kN. Report the largest stress and where it is.",
  "coupon 300mm long and 30mm wide, AS4/8552 [45/-45]2s, pull it 1.5 mm, whats the stres in ply 2",
];

test("a message stating three values with their units, or three rows the setup reads, states a setup", () => {
  for (const text of STATED) assert.equal(statesSetup(text, coupon, false), true, text);
  for (const text of ["10 kN tension on the right edge", "change the width to 35 mm", "which ply fails first?", "make it [0/90]2s"]) {
    assert.equal(statesSetup(text, coupon, false), false, text);
  }
});

test("with results on the page, a question that names values is still a question of them", () => {
  for (const text of ["what is the stress at 10 mm, 20 mm and 30 mm from the left grip?", "where is the strain largest between 50 mm and 100 mm, 5 mm in?",
    "Is the stress in ply 2 above 300 MPa at 10 kN and 20 mm from the edge?"]) assert.equal(statesSetup(text, coupon, true), false, text);
  assert.equal(statesSetup(STATED[1], coupon, true), true);
});

test("a stated setup goes to the model that reads rows, never to a reading of results; with no model it goes on to the page's patterns", () => {
  for (const text of STATED) {
    assert.deepEqual(routeMessage(text, state()), { route: "model" }, text);
    assert.deepEqual(routeMessage(text, state({ results: true })), { route: "model" }, text);
    const offline = routeMessage(text, state({ modelReads: false })).route;
    assert.ok(!["value", "summary", "failure", "follow-up"].includes(offline), `${text}: ${offline}`);
  }
  assert.equal(routeMessage(STATED[0], state({ readOnly: true })).route, "read-only");
  // another unit system named is the chat's own switch, never a proposal read in the coupon's system (ADR-0061)
  assert.notEqual(routeMessage("A 10 in by 1 in coupon of IM7/8552, [0/90]2s, pulled with 2000 lbf, in US units", state()).route, "model");
});

test("what a stated setup asks of the result is said as read once the coupon is solved, never dropped (criteria 1 and 5)", () => {
  assert.deepEqual(STATED.map(askedOfResult), ["I need the largest stress in each ply", "Report the largest stress and where it is", "whats the stres in ply 2"]);
  assert.equal(askedOfResult("A 250 mm by 25 mm coupon of IM7/8552, [0/90]2s, 0.125 mm plies, pulled with 12 kN."), null, "a setup alone asks nothing");
  // the reader left the ask out: it is added, as written, with when it is answered
  assert.deepEqual(resultOnceSolved([], askedOfResult(STATED[0])), [{ quote: "I need the largest stress in each ply", words: ANSWERED_ONCE_SOLVED }]);
  // the reader kept it as a part it cannot set: the same line, said as answered once solved, and nothing added
  const kept = [{ quote: "whats the stres in ply 2", words: "not something you can set here yet" }, { quote: "pull it", words: "not something you can set here yet" }];
  assert.deepEqual(resultOnceSolved(kept, askedOfResult(STATED[2])), [{ quote: "whats the stres in ply 2", words: ANSWERED_ONCE_SOLVED }, kept[1]]);
  assert.deepEqual(resultOnceSolved(kept, null), kept, "a message that asks nothing of the result keeps its lines");
  assert.ok(ANSWERED_ONCE_SOLVED.includes("once the coupon is solved") && ANSWERED_ONCE_SOLVED.includes("run it"));
});

test("a question of a result that names a row as it already is goes to the result's reader, never to the setup (criteria 1 and 9)", () => {
  const plate = { ...blankForm(), test: PLATE_TEST, width: "100", length: "100" };
  const asked = "the deflection at the centre of the plate (x = 50 mm, y = 50 mm) on the mid-plane (z = 0)";
  assert.equal(changesRows(plate, asked), false); // "the plate" names the test the setup already holds
  assert.equal(modelAsksResults(asked, plate, true), true);
  assert.equal(modelAsksResults("the normal stress sigma_x at the centre of the plate on the top surface (z = +h/2)", plate, true), true);
  // a row it changes is still the setup's: on a tension coupon "make it a plate" is a change, and so is a new width on the plate
  assert.equal(changesRows(coupon, "make it a plate"), true);
  assert.equal(modelAsksResults("make it a plate", coupon, true), false);
  assert.equal(changesRows(plate, "width 200 mm"), true);
  assert.equal(modelAsksResults("the deflection of the plate", plate, false), false); // no results: nothing to ask of them
});
