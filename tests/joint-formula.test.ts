/** A bonded joint's formula in letters (ADR-0184 amendment 38): the plan's step read as the API wrote it (tests/fixtures/planner/joint-formula.json),
 * every formula of it one the typesetter reads, and which messages ask for one. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import katex from "katex";
import { asksFormula, lettered, readFormula } from "../lib/joint-formula";
import { routeJointAsk } from "../lib/joint-chat";
import { readJointPlanApproval } from "../lib/studio-api";

const KEPT = JSON.parse(readFileSync("tests/fixtures/planner/joint-formula.json", "utf-8")) as { proposed: { ask: string; steps: { change: Record<string, unknown> }[] }; approved: unknown };
const CHANGE = KEPT.proposed.steps[0].change;

test("a formula is read as the plan's step holds it, and typeset whole", () => {
  const formula = readFormula(CHANGE)!;
  assert.equal(formula.lead, "The adhesive's shear stress is largest at both ends of the strap");
  const written = [...formula.results.flatMap((r) => r.latex), ...formula.steps.flatMap((s) => s.latex), ...formula.given.map((g) => g.latex), ...lettered(formula.peak).filter((p) => p.math).map((p) => p.text)];
  assert.ok(written.length > 20);
  for (const latex of written) assert.doesNotThrow(() => katex.renderToString(latex, { throwOnError: true, strict: "error" }), latex);
  assert.deepEqual(lettered("at $x = c$, the far end"), [{ text: "at ", math: false }, { text: "x = c", math: true }, { text: ", the far end", math: false }]);
});

test("a step that is no formula, or one with a part missing, is not read as one", () => {
  for (const change of [null, { action: "compare" }, { ...CHANGE, results: [] }, { ...CHANGE, lead: undefined }, { ...CHANGE, steps: [{ title: "a", text: "b", latex: [1] }] }]) assert.equal(readFormula(change), null);
});

test("an approval with no joint in values has no report, and one with a report still needs its adhesives", () => {
  assert.equal(readJointPlanApproval(KEPT.approved).report, null);
  assert.throws(() => readJointPlanApproval({ ...(KEPT.approved as object), report: {} }));
});

test("a formula, and a joint stated in letters, are the planner's and never answered with the numbers of the joint on the page", () => {
  for (const ask of [KEPT.proposed.ask, "Which equation do you use for the peak shear stress?", "Derive the shear stress along the overlap.", "Give me an expression for the load in the strap.",
    "Two plates E1, t1 and E2, t2 are bonded over 2c with an adhesive Ga, ta. Where is the shear stress highest?"]) {
    assert.ok(asksFormula(ask), ask);
    assert.equal(routeJointAsk(ask, true).route, "joint-plan", ask);
    assert.equal(routeJointAsk(ask, false).route, "joint-help", ask);
  }
  for (const ask of ["Where is the shear stress highest?", "What is the peak shear stress?", "What is E1 of the skin?", "How much load does the strap carry at x = 10 mm?", "Use E1 = 10 Msi, t1 = 0.1 in and Ga = 60 ksi."]) assert.ok(!asksFormula(ask), ask);
});
