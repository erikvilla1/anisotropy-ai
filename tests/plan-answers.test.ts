import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import * as planSteps from "../lib/plan-steps";
import type { PlanProgress } from "../lib/plan-steps";
import { readPlanApproval, type JobStatus } from "../lib/studio-api";
import type { QaReading } from "../lib/plan-qa";

// A plan with more than one answer step (ADR-0144 amendment 2; the planner keeps "one run, the changes before it and the answers after
// it"): every answer step is carried, each asked once and each with its own words, all at once (amendment 15).
const { planCount, stepsToReport, stepViews } = planSteps;
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const studio = (name: string) => JSON.parse(readFileSync(`tests/fixtures/studio/${name}.json`, "utf8")) as JobStatus;
const approval = readPlanApproval(planner("approve-running"));
const second = { ...approval.plan.steps[5], n: 7, question: "What is the largest deflection?", line: "Answer: What is the largest deflection?" };
const plan = { ...approval.plan, steps: [...approval.plan.steps, second] };
const PASS: QaReading = { verdict: "pass", headline: "Pass", checks: [] };
const STOP: QaReading = { verdict: "stop", headline: "Stop: the result does not hold up", checks: [] };
const job = studio("job-done");
const at = (p: Partial<PlanProgress>): PlanProgress => ({ approved: true, job, qa: PASS, answer: null, ...p });
const answers = (views: { n: number; tool: string; state: string; note: string | null }[]) => views.filter((v) => v.tool === "answer").map((v) => [v.n, v.state, v.note]);
const HOLDS = "Yes, it holds at 2 kN.", DEFLECTS = "The largest deflection is 0.4 mm.";

test("the plan of this test is the contract's with a second answer after the first", () => {
  assert.deepEqual(plan.steps.map((s) => s.tool), ["hold", "force", "check", "run", "qa", "answer", "answer"]);
  assert.notEqual(plan.steps[5].question, plan.steps[6].question);
});

test("a second answer step never takes the first one's words, and is not done because the first is", () => {
  // a caller that holds one answer holds the first answer step's
  const one = stepViews(plan, at({ answer: { state: "done", line: HOLDS } }));
  assert.deepEqual(answers(one), [[6, "done", HOLDS], [7, "planned", null]]);
  assert.deepEqual(stepsToReport(one, { 5: "done", 6: "running" }), [{ n: 6, state: "done", note: HOLDS }]);
  assert.equal(planCount(one).ended, false); // one answer is still to give
  const asking = stepViews(plan, at({ answer: { state: "running", line: null } }));
  assert.deepEqual(answers(asking), [[6, "running", null], [7, "planned", null]]);
});

test("each answer step is given by its own number, and reported with its own words", () => {
  const first = stepViews(plan, at({ answers: { 6: { state: "done", line: HOLDS } } }));
  assert.deepEqual(answers(first), [[6, "done", HOLDS], [7, "planned", null]]);
  const next = stepViews(plan, at({ answers: { 6: { state: "done", line: HOLDS }, 7: { state: "running", line: null } } }));
  assert.deepEqual(stepsToReport(next, { 5: "done", 6: "done" }), [{ n: 7, state: "running", note: null }]);
  const both = stepViews(plan, at({ answers: { 6: { state: "done", line: HOLDS }, 7: { state: "done", line: DEFLECTS } } }));
  assert.deepEqual(answers(both), [[6, "done", HOLDS], [7, "done", DEFLECTS]]);
  assert.deepEqual(stepsToReport(both, { 5: "done", 6: "done", 7: "running" }), [{ n: 7, state: "done", note: DEFLECTS }]);
  assert.deepEqual(planCount(both), { done: 7, of: 7, ended: true });
});

test("the answers are asked all at once, each once, once the QA let the result through (ADR-0144 amendment 15)", () => {
  const due = (p: Partial<PlanProgress>) => planSteps.answersDue(stepViews(plan, at({ answers: {}, ...p })));
  assert.deepEqual(due({ qa: null }), []); // not before the QA has read the result
  assert.deepEqual(due({ job: studio("job-running"), qa: null }), []);
  assert.deepEqual(due({}), [6, 7]); // both at once: each is its own question of the same result
  assert.deepEqual(due({ answers: { 6: { state: "running", line: null } } }), [7]); // one under way: the other does not wait on it
  assert.deepEqual(due({ answers: { 6: { state: "done", line: HOLDS } } }), [7]);
  assert.deepEqual(due({ answers: { 6: { state: "running", line: null }, 7: { state: "running", line: null } } }), []); // each asked once
  assert.deepEqual(due({ answers: { 6: { state: "done", line: HOLDS }, 7: { state: "done", line: DEFLECTS } } }), []); // none left
  const both = stepViews(plan, at({ answers: { 6: { state: "running", line: null }, 7: { state: "running", line: null } } }));
  assert.deepEqual(stepsToReport(both, { 5: "done" }), [{ n: 6, state: "running", note: null }, { n: 7, state: "running", note: null }]);
});

test("an answer that was not given stops no other; none is asked on a result the QA stopped", () => {
  const NONE = "No answer to read in this result";
  const failed = stepViews(plan, at({ answers: { 6: { state: "failed", line: NONE } } }));
  assert.deepEqual(answers(failed), [[6, "failed", NONE], [7, "planned", null]]);
  assert.deepEqual(planSteps.answersDue(failed), [7]); // asked still (a page that asked them in turn would reach it now)
  assert.deepEqual(stepsToReport(failed, { 5: "done", 6: "running" }).map((r) => [r.n, r.state]), [[6, "failed"]]);
  assert.equal(planCount(failed).ended, false);
  const after = stepViews(plan, at({ answers: { 6: { state: "failed", line: NONE }, 7: { state: "done", line: DEFLECTS } } }));
  assert.deepEqual(answers(after), [[6, "failed", NONE], [7, "done", DEFLECTS]]); // the second keeps its words
  assert.deepEqual(planCount(after), { done: 6, of: 7, ended: true });
  const stopped = stepViews(plan, at({ qa: STOP, answers: {} }));
  assert.deepEqual(answers(stopped), [[6, "skipped", null], [7, "skipped", null]]);
  assert.deepEqual(planSteps.answersDue(stopped), []);
});

test("a plan with one answer is asked as before", () => {
  const due = (p: Partial<PlanProgress>) => planSteps.answersDue(stepViews(approval.plan, at({ answers: {}, ...p })));
  assert.deepEqual(due({ qa: null }), []);
  assert.deepEqual(due({}), [6]);
  assert.deepEqual(due({ answers: { 6: { state: "running", line: null } } }), []);
  assert.deepEqual(due({ answers: { 6: { state: "done", line: HOLDS } } }), []);
});
