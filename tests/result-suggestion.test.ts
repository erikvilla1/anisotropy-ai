import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { asksSuggestion, marginLabels, NO_RESULT_YET, pliesWords, readSuggestion, SUGGESTED_ONCE_APPLIED, suggestionLines, suggestionOnApply, type Suggestion } from "../lib/result-suggestion";
import { routeMessage, type ChatState } from "../lib/chat-route";
import { exampleForm, PLATE_TEST } from "../lib/studio-form";
import { emptyPlate } from "../lib/studio-plate";
import { printed } from "../lib/studio-colors";
import { bannedIn } from "../lib/studio-copy";

// One change to try after a result (ADR-0152): the API's answer read and put into the chat's words, and the messages that ask for it. The
// answers are the API's own (tests/fixtures/suggestion/answers.json, held to the API by api/tests/test_suggestions.py).
const held = JSON.parse(readFileSync("tests/fixtures/suggestion/answers.json", "utf8"));
const answer = (name: "forced" | "travel" | "plate" | "example"): Suggestion => readSuggestion(held[name].answer);
const coupon = exampleForm("2026-11-19");
const state = (over: Partial<ChatState> = {}): ChatState => ({
  form: coupon, readOnly: false, results: true, facts: true, api: true, modelReads: false, onPlate: false, plates: true, plate: emptyPlate(), here: [],
  ready: true, step: null, about: null, thread: null, sections: true, kept: false, ...over,
});

test("the page's example coupon is the setup the stored answer was worked out for", () => {
  const rows = Object.fromEntries(Object.entries(coupon).filter(([, value]) => value !== ""));
  assert.deepEqual(held.example.content, { form: rows, plate: emptyPlate() });
});

test("a suggested change is the heading, R before and after the bold line, the lowest margin's labels the muted line, the rest folded", () => {
  const card = suggestionLines(answer("forced"), printed);
  assert.equal(card.heading, "Add two 0° plies");
  assert.equal(card.measure, `R = ${printed(held.forced.answer.lowest.factor)} → ${printed(held.forced.answer.suggestion.after.factor)}`);
  assert.equal(card.measure, "R = 0.8216 → 1.377");
  assert.equal(card.labels, "Lowest margin: plies 4 and 5 (90°) · Tsai-Hill · tension across the fibres · gauge section · at the applied load, with no factor of safety");
  assert.deepEqual(card.lines, []);
  assert.equal(card.applies, true);
  assert.deepEqual(card.details.slice(0, 3), [
    "The load runs across the fibres of plies 4 and 5 (90°); plies at 0° carry it along theirs. They go in at the middle of the stack.",
    "Ply 5: blank → 0 · Layup: [45/0/−45/90]s → [45/0/−45/90/0]s",
    "After it: plies 4 and 7 (90°) first, by Tsai-Hill, 13 mm from the nearer tab line."]);
  // the grip edge's earlier failure is said apart, as the result's card says it; what else was tried, with its R or why it was not
  assert.ok(card.details.includes("At a grip edge R = 0.7126, reported apart: stress there grows with a finer mesh."), card.details.join("\n"));
  assert.ok(card.details.some((d) => d.startsWith("Also tried: Turn plies 4 and 5 from 90° to 0°: not tried, it would leave fewer than 10 % of the plies at 90°. Make it 25 % wider: R = 1.027.")));
  assert.match(card.details.at(-1)!, /^From quick solves of this setup and of each change, at the same mesh, in \d+\.\d s\. Apply it, then run to confirm\.$/);
  for (const line of [card.heading, card.measure!, card.labels!, ...card.details]) assert.deepEqual(bannedIn(line), [], line);
});

test("a plate's lowest margin at a held corner says the number is the mesh's, and that both values are at the same mesh", () => {
  const card = suggestionLines(answer("plate"), printed);
  assert.equal(card.measure, "R = 1.429 → 2.411");
  assert.match(card.labels!, /· whole model · at the applied load, with no factor of safety$/);
  assert.ok(card.details.some((d) => d.includes("where a held edge meets a free one") && d.endsWith("Both values are read at the same mesh.")));
});

test("under a set travel nothing is offered: R as it stands and the reason, with no Apply", () => {
  for (const name of ["travel", "example"] as const) {
    const card = suggestionLines(answer(name), printed);
    assert.equal(card.heading, "No change to suggest");
    assert.match(card.measure!, /^R = \d/);
    assert.deepEqual(card.lines, ["Under a set travel the strain is set, and a ply fails at much the same strain whatever the plies or the size: no change raises R by much. Load it by a force to compare designs."]);
    assert.equal(card.applies, false);
  }
});

test("with nonlinear geometry the failure index is the measure, and a result with no margin or no solve says so", () => {
  const forced = held.forced.answer;
  const index = (m: Record<string, unknown>) => ({ ...m, followed: true, measure: "index" });
  const followed = readSuggestion({ ...forced, lowest: index(forced.lowest), suggestion: { ...forced.suggestion, after: index(forced.suggestion.after) } });
  assert.equal(suggestionLines(followed, printed).measure, `Failure index = ${printed(forced.lowest.index)} → ${printed(forced.suggestion.after.index)}`);
  const none = suggestionLines(readSuggestion({ ...forced, state: "no_answer", lowest: null, suggestion: null, tried: [],
    reason: "the result gives no first-ply failure: choose a failure criterion to have one" }), printed);
  assert.equal(none.heading, "No margin to improve yet");
  assert.deepEqual(none.lines, ["The result gives no first-ply failure: choose a failure criterion to have one."]);
  const unsolved = suggestionLines(readSuggestion({ ...forced, state: "unsolved", lowest: null, suggestion: null, tried: [], reason: "Length (mm): required" }), printed);
  assert.equal(unsolved.heading, "The setup does not solve as it is");
});

test("an answer the page cannot read is refused, not shown", () => {
  const forced = held.forced.answer;
  for (const bad of [null, {}, { ...forced, state: "maybe" }, { ...forced, suggestion: { ...forced.suggestion, rows: [{ key: "ply_5" }] } },
    { ...forced, suggestion: null }, { ...forced, lowest: { ply: 4 } }]) {
    assert.throws(() => readSuggestion(bad), /could not be read/);
  }
});

test("the plies a margin names are said with their angle, tied plies together", () => {
  const m = { ply: 4, angle: -45, tied_plies: [5, 12], face: null };
  assert.equal(pliesWords(m, printed), "plies 4, 5 and 12 (−45°)");
  assert.equal(pliesWords({ ...m, tied_plies: [], face: "top" }, printed), "ply 4 (−45°), top face");
  assert.equal(marginLabels({ ...answer("forced").lowest!, driver: null, mode: "in-plane shear" }, printed),
    "Lowest margin: plies 4 and 5 (90°) · Tsai-Hill · in-plane shear · gauge section");
});

test("a change to try is asked for in many words, and a change named or a question of a value is not that ask", () => {
  for (const text of ["what should I change?", "what should i change to make it stronger", "what would you change?", "any suggestions?", "Suggestions?",
    "sugest a change", "suggest a change", "can you recommend a design change", "how can I make it stronger?", "how do I raise the margin",
    "how could we increase the reserve factor?", "how do I improve the layup", "make it stronger", "what's the next step?", "what next?",
    "what design change would you recommend to lift the reserve factor?", "any ideas to improve it", "what should I try next"]) {
    assert.equal(asksSuggestion(text), true, text);
  }
  for (const text of ["make it 30 mm wider", "what is the reaction?", "which ply fails first?", "what width does the standard suggest?",
    "how do I increase the load?", "change the width to 35 mm", "what is the margin?", "why does ply 4 fail first?", "run it", "next"]) {
    assert.equal(asksSuggestion(text), false, text);
  }
});

test("asked for, the chat answers with the suggestion, before a result too; a change named, a past run or a plan stays with its reader", () => {
  assert.deepEqual(routeMessage("what should I change?", state()), { route: "suggest" });
  assert.deepEqual(routeMessage("how can I raise the margin?", state()), { route: "suggest" }); // before the failure card, which says no margin is worked out
  assert.deepEqual(routeMessage("what should I change?", state({ results: false, facts: false })), { route: "suggest" }); // said: run first
  assert.equal(NO_RESULT_YET.heading, "No result to suggest from yet");
  assert.notEqual(routeMessage("what should I change?", state({ readOnly: true })).route, "suggest"); // a past run or an imported model
  assert.notEqual(routeMessage("what should I change?", state({ api: false })).route, "suggest"); // no API, no previews
  assert.notEqual(routeMessage("any suggestions for a [0/90]2s layup?", state()).route, "suggest"); // a change named is the setup's
  // the plate named as it already is changes nothing, so the ask is still the suggestion's
  assert.deepEqual(routeMessage("any suggestions for the plate?", state({ form: { ...coupon, test: PLATE_TEST } })), { route: "suggest" });
  assert.deepEqual(routeMessage("make it stronger and run it", state({ modelReads: true, kept: true })), { route: "plan", reply: false });
});

test("a setup sentence that also asks for a change to try says the change follows once its rows are applied, not that it cannot be set", () => {
  // the setup's reader leaves "suggest one change" unread (no row): the proposal card says it is answered after Apply (ADR-0152 amendment 1)
  const lines = [{ quote: "suggest one change", words: "not something you can set here yet" }, { quote: "in blue", words: "not something you can set here yet" }];
  assert.deepEqual(suggestionOnApply(lines), [{ quote: "suggest one change", words: SUGGESTED_ONCE_APPLIED }, lines[1]]);
  assert.ok(asksSuggestion("suggest one change for my [45/0/-45/90]s IM7/8552 coupon pulled with 20 kN"));
  assert.deepEqual(bannedIn(SUGGESTED_ONCE_APPLIED), []);
});
