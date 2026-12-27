/** A question of another joint than the one worked is never answered from it (ADR-0184 amendment 55). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { compareAsked } from "../lib/joint-compare";
import { withSolved } from "../lib/joint-other-case";
import { jointAnswer, jointElsewhere, jointQuestion, plannedElsewhere } from "../lib/joint-chat";
import type { JointReport, JointTable } from "../lib/joint";

const held = (name: string): { joint: JointTable; report: JointReport } => JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8"));
const LAP = held("example-answer");
const said = (question: string, { joint } = LAP) => { const compares = !!compareAsked(question, joint); return jointElsewhere(compares ? undefined : jointQuestion(question), joint, question, compares); };

const ANOTHER = [
  "What is the elastic limit load if the overlap is 64 mm?",
  "What is the peak shear stress if the overlap is doubled?",
  "What is the peak shear stress if the overlap is half as long?",
  "What is the peak shear stress with a thicker bondline?",
  "What is the peak shear stress if the adhesive is twice as thick?",
  "What is the peak shear stress if the adherends are steel?",
  "What is the elastic limit load if the adherends are aluminium?",
  "What load does it fail at with a ductile adhesive?",
  "What is the peak shear stress with an epoxy paste instead?",
  "What is the elastic limit load if the joint is twice as wide?",
  "What is the peak shear stress if the load is doubled?",
  "What is the peak shear stress at twice the load?",
  "What is the elastic limit load at minus fifty degrees?",
  "What is the elastic limit load if it is hot and wet?",
  "What is the elastic limit load with only one step?",
  "What is the elastic limit load with six steps?",
  "What is the elastic limit load if it is a double lap joint?",
  "What is the peak shear stress if the adherends are half as thick?",
  "What is the peak shear stress at 500 N/mm?",
  "What is the peak shear with a 0.3 mm bondline?",
  "How far does the shear stress drop at the middle if the overlap is halved?",
  "What force does each adherend carry if the load is 400 N/mm?",
  "What is the largest shear stress if it is pushed instead?",
  "What is the peak shear in compression?",
  "What load does it fail at with titanium plates?",
  "What is the elastic limit load with a stiffer adhesive?",
  "What is the largest shear stress with FM 300 film?",
  "What would the peak be for a 2 in overlap?",
  "What is the elastic limit load if the bond is thinner?",
  "How much can it carry without the third step?",
  "What is the peak shear stress for a single step?",
  "What is the largest shear stress when it is cold?",
  "What load can it take after hot wet ageing at 82 °C?",
  "What is the limit load for a scarf joint?",
  "How much load can it carry if it is bolted too?",
  "What is the peak if the adhesive modulus is 1000 MPa?",
  "What is the elastic limit load if the shear strength is 50 MPa?",
  "What is the largest shear stress with twelve millimetre steps?",
  "How long should the overlap be if the adherends are steel?",
  "How thick should the bondline be if the load is doubled?",
  "What is the largest shear stress with 3 mm thick adherends?",
  "What is the shear stress at the middle at twice the load?",
  "What load does the step 2 transfer if the steps are longer?",
  "What is the peak shear stress of a wider joint?",
  "What is the peak for [0/90]s laminates?",
  "What is the peak shear stress if both laminates were glass?",
  "What is the elastic limit load at half the bond thickness?",
  "What is the peak shear if there were no steps?",
  "What is the peak with double the steps?",
];
const THIS = [
  "What is the peak shear stress?",
  "What is the elastic limit load?",
  "Is it still elastic at this load?",
  "Where is the shear stress highest?",
  "What is the shear stress at the end of step 2?",
  "What force does each adherend carry?",
  "What is the peak shear stress at 250 N/mm?",
  "What is the peak shear stress with a bondline of 0.15 mm?",
  "What is the elastic limit load with 4 steps?",
  "What is the largest shear stress with an 8 mm step?",
  "What is the peak shear stress with the film adhesive?",
  "What is the largest shear stress with a film adhesive?",
  "What is the elastic limit load with a 32 mm overlap?",
  "What is the shear stress at 12 mm from the start?",
  "What is the shear at x = 4 mm?",
  "What is the shear stress at the middle of step 3?",
  "How much load can it carry before the adhesive yields?",
  "How much load can it carry without failing?",
  "What load can it carry without exceeding its elastic limit?",
  "Is the peak below 35 MPa?",
  "What happens if the adhesive yields?",
  "Which step carries more load?",
  "What is the margin at 250 N/mm?",
  "How much compression can it take?",
  "What is the load in each adherend at the end of the second step?",
  "How does the peak shear change with a thicker bondline?",
  "Why is the peak shear lower with a thicker bondline?",
  "How long should the overlap be?",
  "What is the average shear stress?",
  "What is the peak shear stress if the shear strength is 35 MPa?",
  "What does it leave out?",
  "What is the peak shear stress at the elastic limit load?",
  "Will it break at this load?",
  "What share of the load does each step pass?",
  "How thick should the glue be?",
  "Does the joint hold?",
  "What is the shear stress with G = 700 MPa?",
  "How much would it carry in tension?",
  "Where along the bond is it lowest?",
  "What is the peak shear at 0.25 kN/mm?",
  "What is the peak shear at 1428 lb/in?",
  "Does it stay elastic at 500 N/mm?",
];
/** A load named where the answer is a load, or compares it: answered at that load, not read as another joint. */
const COMPARED = /\b(?:limit|elastic)\b.*(?:500 N|twice the load)/;

test("a question of another joint is told which joint was worked, with no number of its answer", () => {
  for (const question of ANOTHER) {
    if (COMPARED.test(question)) continue;
    const found = said(question);
    assert.ok(found, question);
    assert.equal(found.kind, "help", question);
    assert.match(found.lines.join(" "), /The joint worked: a single lap of 4 steps, overlap 32 mm, bondline 0\.15 mm, load 250 N\/mm\./, question);
    assert.doesNotMatch(`${found.heading} ${found.lines.join(" ")}`, /22\.66|386\.1/, question);
  }
});

test("a question of this joint, or one that states its own values back, is answered as before", () => {
  for (const question of THIS) assert.equal(said(question), null, question);
});

test("the page's answer is the refusal where it is given the joint, and the case is named with what was worked", () => {
  const answer = jointAnswer("peak", LAP.report, "What is the peak shear stress if the overlap is 64 mm?", LAP.joint);
  assert.equal(answer.heading, "This result is for an overlap of 32 mm");
  assert.equal(answer.lines[0], "Nothing here is worked for an overlap of 64 mm, so no number on the page answers that.");
  assert.equal(jointAnswer("limit", LAP.report, "What is the elastic limit load with six steps?", LAP.joint).heading, "This result is for 4 steps");
  assert.match(jointAnswer("peak", LAP.report, "What is the peak shear stress?", LAP.joint).heading, /^22\.66 MPa/);
});

test("a double lap and a doubler know their own kind", () => {
  const double = held("double-lap"), doubler = held("doubler");
  assert.equal(said("What is the peak shear stress of the double lap?", double), null);
  assert.ok(said("What is the peak shear stress if it is a single lap?", double));
  assert.ok(said("What is the peak shear stress if it is a double lap?", doubler));
});

test("a plan that only answers is held to the message; one that changes the joint has read the case itself", () => {
  const answer = [{ tool: "answer" }], ask = "What is the peak shear stress if the overlap is 64 mm?", short = "What is the peak shear stress?";
  assert.ok(plannedElsewhere(answer, "peak", LAP.joint, short, ask)); // the plan's step left the case out
  assert.equal(plannedElsewhere([{ tool: "describe" }, ...answer], "peak", LAP.joint, short, ask), null);
  assert.equal(plannedElsewhere(answer, "limit", LAP.joint, "Does it stay elastic at 500 N/mm?", "Does it stay elastic at 500 N/mm?"), null);
  assert.equal(plannedElsewhere([...answer, ...answer], "peak", LAP.joint, short, "What is the peak shear stress, and does it stay elastic at 500 N/mm?"), null);
});

test("every answer read from the result says which joint was solved; a refusal and what is left out say nothing of it", () => {
  const line = "Solved for: a single lap of 4 steps, overlap 32 mm, bondline 0.15 mm, load 250 N/mm.", answer = jointAnswer("limit", LAP.report, "What is the elastic limit load?", LAP.joint);
  assert.equal(withSolved(answer, LAP.joint).lines.at(-1), line);
  const refused = jointAnswer("peak", LAP.report, "What is the peak shear stress if the overlap is 64 mm?", LAP.joint), outside = jointAnswer("outside", LAP.report, "What is the peel stress?", LAP.joint);
  assert.equal(withSolved(refused, LAP.joint), refused);
  assert.equal(withSolved(outside, LAP.joint), outside);
  assert.equal(withSolved(answer, undefined), answer);
});
