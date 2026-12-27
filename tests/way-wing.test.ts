import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { leftOfWing } from "../lib/way-wing";
import type { WingAnswer, WingFeReport } from "../lib/wing";
import { readWingAsk, wingAnswer, withCheck } from "../lib/wing-chat";

// The wing's yes or no only where the page understands the whole question (ADR-0099 amendment 20; register VR-625)
const stored = (name: string) => JSON.parse(readFileSync(`tests/fixtures/wing/${name}.json`, "utf8"));
const WORKED: WingAnswer = stored("example-answer"), CAPS: WingAnswer = stored("caps-answer"), CHECK: WingFeReport = stored("example-check").report ?? stored("example-check");
/** The example wing with its skins made to buckle and to break. */
const FAILING: WingAnswer = structuredClone(WORKED);
for (const c of FAILING.report.cases) { c.checks["skin buckling"].margin_ultimate = -0.2; c.checks["skin plies"].margin_ultimate = -0.3; }
FAILING.report.passes = false;
FAILING.report.governing = { ...FAILING.report.governing!, check: "skin plies", margin_ultimate: -0.3 };
/** Its finite element check with the ribs found short, which the hand calculation does not work. */
const SHORT: WingFeReport = { ...CHECK, cases: CHECK.cases.map((c) => ({ ...c, rib: -0.15 })) };

const asked = (words: string, of = WORKED, check: WingFeReport | null = null) => { const ask = readWingAsk(words); return withCheck(wingAnswer(ask, of.report, of.wing), ask, check, of.wing, of.report); };
const VERDICT = /^(?:Yes|No|Passes|Fails)\b|\bholds\b|\bit fails\b/, UNSURE = "The question may mean another case";

const ANOTHER = ["Does the wing hold here?", "Does the wing hold in a storm?", "Does the wing hold when it is loaded at 45 degrees?", "Does the wing hold if the ribs are cut?", "Does the wing hold if I support the tip?", "Does the wing hold after 10 years?",
  "Does the wing hold with this thickness halved?", "Does the wing hold when I pull it harder?", "Does the wing hold if I fly faster?", "Does the wing hold under a side gust?", "Is the wing safe to stand on?", "Does the skin buckle if I press on it?",
  "Does the web hold without stiffeners?", "The front spar has cracked. Does the wing hold?", "Does the wing hold? With ice, I mean.", "Does the wing hold with the load doubled and a hole?", "Does the wing hold in any other way?", "Do the ribs hold?",
  "Does the wing hold at twice the limit load in the cold?", "Does the wing hold together?", "Does the wing hold if the load stays on?", "Does the wing hold while the load is on?", "Does the wing hold if I raise the load by 500 N?", "Does the wing hold with 500 N more?"];
for (const [name, of] of [["example", WORKED], ["with spar caps", CAPS], ["that fails", FAILING]] as const) for (const words of ANOTHER) test(`${name}: no yes and no no: ${words}`, () => {
  const said = asked(words, of);
  for (const line of [said.heading, ...said.lines]) assert.doesNotMatch(line.replace(/“[^”]*”/g, ""), VERDICT, line);
});

const OWN: [string, RegExp][] = [["Is the wing safe?", /^Passes /], ["Does the wing hold?", /^Yes: passes/], ["Does the whole wing hold?", /^Yes: passes/], ["Will the wing fail?", /^No: passes/], ["Does it hold at cruise?", /^Yes: passes/], ["Does the wing hold at the root?", /^Yes: passes/],
  ["Does the wing hold in a gust?", /^Yes: passes/], ["Is there a case it fails?", /^No: passes/], ["Does the wing hold at the limit load?", /^Yes: it holds at /], ["Does it hold at twice the limit load?", /^No: it fails at 2 × the limit load/], ["Does the wing hold if the load is doubled?", /fails at 2 ×/],
  ["Does it hold with a factor of safety of 2?", /^No: it fails at /], ["Does the skin buckle?", /^No: skin buckling \+/], ["Does the skin between the spars buckle?", /^No: skin buckling \+/], ["Does the web buckle in shear?", /^No: web buckling \+/], ["Does the lower skin hold?", /^Yes: skin margin/],
  ["Does the wing hold according to Tsai-Wu?", /./]];
for (const [words, heading] of OWN) test(`answered as before: ${words}`, () => {
  const said = asked(words);
  assert.notEqual(said.heading, UNSURE);
  assert.match(said.heading, heading);
});

test("what is left unread is named, and the margin stands beside it", () => {
  const said = asked("Does the wing hold in a storm?");
  assert.equal(said.heading, UNSURE);
  assert.match(said.lines[0], /storm/);
  assert.ok(said.lines.some((line) => /^Lowest margin \+0\.061/.test(line)));
  assert.deepEqual(leftOfWing("Does the wing hold?", { of: "wing", holds: true, member: null, caps: false }), []);
});

test("a wing that fails in one case and place says nothing of the others", () => {
  assert.match(asked("Does the wing hold?", FAILING).heading, /^No: fails/);
  assert.match(asked("Does the skin buckle?", FAILING).heading, /^Yes: skin buckling −0\.200/);
  assert.match(asked("Does the upper skin fail?", FAILING).heading, /^Yes: skin margin −0\.300/);
  for (const words of ["Does the wing hold at cruise?", "Does the lower skin buckle?", "Does the wing hold at the tip?", "Does it fail in a gust?", "Does the skin buckle near the root?"]) assert.equal(asked(words, FAILING).heading, UNSURE, words);
});

/** The example wing with its upper skin made to fail in one case alone. */
const ONE: WingAnswer = structuredClone(WORKED);
ONE.report.cases[0].checks["skin plies"].margin_ultimate = -0.1;
ONE.report.passes = false;
ONE.report.governing = { ...ONE.report.governing!, check: "skin plies", margin_ultimate: -0.1, case: ONE.report.cases[0].number, altitude: ONE.report.cases[0].altitude };

test("a word for the whole wing is the wing itself, on one that fails too", () => {
  for (const words of ["Does the wing hold in flight?", "Does the wing hold everywhere?", "Does the wing hold along the whole span?", "Does the wing hold over the full span?", "Does the wing hold from root to tip?", "Does the wing hold at both altitudes?"]) {
    assert.match(asked(words, ONE).heading, /^No: fails/, words);
    assert.match(asked(words).heading, /^Yes: passes/, words);
  }
  for (const words of ["Does the wing fail anywhere?", "Does the wing fail in flight?"]) assert.match(asked(words, ONE).heading, /^Yes: fails/, words);
  for (const of of [WORKED, ONE]) for (const words of ["Which case fails?", "In which case does the wing fail?", "Does either skin fail?"]) assert.notEqual(asked(words, of).heading, UNSURE, words);
  // one place that fails says nothing of all of them, nor that none holds
  for (const words of ["Does the wing fail everywhere?", "Does the wing fail along the whole span?", "Does the wing fail at both altitudes?", "Does the wing hold anywhere?", "Does either skin hold?"]) assert.equal(asked(words, ONE).heading, UNSURE, words);
});

test("a finite element check that finds a part short is shown, and gives no yes or no for what it was not asked", () => {
  assert.match(asked("Does the wing hold?", WORKED, SHORT).heading, /^No: rib strength −0\.150 by the finite element check$/);
  for (const words of ["Does the wing hold at cruise?", "Does the wing hold at the tip?", "Does it fail in a gust?", "Does the wing hold in a storm?"]) {
    const said = asked(words, WORKED, SHORT);
    assert.equal(said.heading, UNSURE, words);
    assert.equal(said.lines[1], "Rib strength −0.150 by the finite element check, at ultimate load.", words);
  }
  // the ribs are that check's own to answer, where the whole question is understood (amendment 24)
  assert.equal(asked("Do the ribs hold?", WORKED, SHORT).heading, "No: rib strength −0.150 by the finite element check");
  for (const words of ["Do the ribs hold in a storm?", "Do the ribs hold after 10 years?"]) assert.doesNotMatch(asked(words, WORKED, SHORT).heading, VERDICT, words);
});

test("two multiples on one load, or one of a part, are no level of the load", () => {
  for (const words of ["Does the wing hold at half of twice the limit load?", "Does the wing hold at a third of twice the load?", "Does the wing hold at half the limit load doubled?", "Does the wing hold at half the load with half the skin?", "Does the wing hold at half the load with half of the spar?", "Does the wing hold at a third of 1.5 times the limit load?"]) assert.doesNotMatch(asked(words).heading, VERDICT, words);
  assert.match(asked("Does the wing hold at half of the limit load?").heading, /^Yes: it holds at 0\.5 × the limit load$/);
  assert.match(asked("Does the half wing hold?").heading, /^Yes: /);
  assert.match(asked("Does the wing hold at half the design load?").heading, /^Yes: it holds at 0\.5 × the load$/);
  assert.match(asked("Does the skin fail at 50% of the half span?").heading, /^No: skin margin /);
});

test("a long message is read in little time", () => {
  const from = performance.now();
  leftOfWing("Does the wing hold if the load is " + "raised and the load is ".repeat(400) + "applied?", { of: "wing", holds: true, member: null, caps: false });
  assert.ok(performance.now() - from < 2000);
});
