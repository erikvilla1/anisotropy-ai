import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { beforeSaid, cardAnswer, isCard, questionAnswered, repairAssumptions, repairCardWords, repairFigures, repairMethod, repairWorked, repairWorkingTable, sliceNeeds, wholeAnswer, whyThere,
  type RepairCardAnswer } from "../lib/repair-card";
import { readRepairAsk, type RepairHeld } from "../lib/repair-chat";
import { elasticLimit, EMPTY_REPAIR, EXAMPLE_REPAIR, repairEmpty, shown, type RepairAnswer, type RepairSolve } from "../lib/repair";
import { exampleRepairSaid } from "../lib/worked-with";

// A stepped repair's answer in its conversation (ADR-0136 amendment 10): every number of the card is the engine's, read from the answers
// the API gave (tests/fixtures/planner/repair-talk.json, written by api/tests/test_repair_first.py, and tests/fixtures/repair).
const read = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const TALK = read("planner/repair-talk"), SOLVE = read("repair/example-solve") as RepairSolve;
const STATED: RepairAnswer = TALK.stated.answer, UNLOADED: RepairAnswer = TALK.unloaded.answer, INCHES: RepairAnswer = TALK.inches.answer, EXAMPLE: RepairAnswer = read("repair/example-answer");
const held = (a: RepairAnswer, slice: RepairSolve | null = null): RepairHeld => ({ repair: a.repair, report: a.report, slice: slice?.report ?? null, sliceStale: false, needs: a.needs });
const card = (question: string, a: RepairAnswer, slice: RepairSolve | null = null): RepairCardAnswer => {
  const { found } = questionAnswered(question, "number", held(a, slice));
  assert.ok(isCard(found), `“${question}” gave ${"kind" in found ? found.kind : ""}: ${found.heading}`);
  return found;
};

test("the largest shear leads its answer with where it is and whether the adhesive stays elastic, in the units stated", () => {
  for (const [a, stress, force] of [[STATED, "MPa", "N/mm"], [INCHES, "ksi", "lb/in"]] as const) {
    const lap = a.report.lap.answer!, words = repairCardWords(card("What is the largest shear stress in the adhesive, and where is it?", a), a.report, true);
    assert.equal(words.lead, `The largest shear stress is ${shown(Math.abs(lap.peak_shear.value))} ${stress}, at the inner end of the ledge of step 1`);
    assert.equal(words.second, `The adhesive stays elastic at ${shown(a.report.lap.load!)} ${force}: it yields at ${shown(lap.elastic_limit_load!)} ${force}.`);
    assert.deepEqual(words.rest.filter((line) => /elastic|largest/i.test(line)), [], "nothing is said twice");
  }
});

test("with no load stated the whole answer is the load at which the adhesive yields, and a question of the stress says a load is missing", () => {
  const whole = wholeAnswer(held(UNLOADED));
  assert.ok(isCard(whole));
  assert.equal(repairCardWords(whole, UNLOADED.report, true).lead, `The adhesive yields at ${shown(elasticLimit(UNLOADED.report)!)} N/mm`);
  const asked = cardAnswer({ route: "repair-result", topic: "shear" }, held(UNLOADED), "number", "What is the largest shear stress?");
  assert.ok(!/\d+(\.\d+)? MPa/.test([asked.heading, ...asked.lines].join(" ")), asked.heading);
});

test("the working is the solver's own numbers, a row for each step from the edge inward", () => {
  for (const a of [STATED, INCHES]) {
    const table = repairWorkingTable(a.report)!, lap = a.report.lap;
    assert.equal(table.rows.length, lap.steps.length);
    table.rows.forEach((row, k) => assert.deepEqual(row.slice(3), [shown(lap.answer!.boundary_forces[k + 1]), ...lap.answer!.shear_at_ends[k].map((v) => shown(Math.abs(v)))]));
    assert.ok(table.head.every((h) => !/undefined/.test(h)));
  }
  assert.equal(repairWorkingTable(UNLOADED.report), null, "no load, no working");
});

test("an answer is kept with what it was worked with, smaller and the same to six figures", () => {
  const kept = repairWorked(EXAMPLE, SOLVE.report);
  assert.ok(JSON.stringify(kept.views).length < JSON.stringify(EXAMPLE.views).length);
  kept.views.lap!.shear.forEach((v, k) => assert.ok(Math.abs(v - EXAMPLE.views.lap!.shear[k]) <= 1e-5 * Math.abs(EXAMPLE.views.lap!.shear[k])));
  assert.deepEqual(kept.report, EXAMPLE.report);
  assert.equal(kept.slice!.load, SOLVE.report.load);
});

test("the question decides the drawings and what the answer is worked by", () => {
  const worked = repairWorked(EXAMPLE, SOLVE.report);
  assert.deepEqual(repairFigures("shear", "number", worked), ["section", "bond"]);
  assert.deepEqual(repairFigures("shear", "curve", worked), ["bond", "section"]);
  assert.deepEqual(repairFigures("shear", "explanation", worked), ["bond", "forces"]);
  assert.deepEqual(repairFigures("size", "number", worked), ["section"]);
  assert.match(repairMethod("shear", worked), /^Hand calculation/);
  assert.match(repairMethod("peel", worked), /^Finite element slice/);
  assert.match(repairMethod("shear", repairWorked(STATED)), /peel not included$/);
});

test("what a change did is the same question's answer before it, or that it is the same", () => {
  assert.equal(beforeSaid(STATED.report, TALK.changed.answer.report, "shear"), "Before this change it was the same.");
  const before = EXAMPLE.report.lap.answer!.peak_shear.value;
  assert.match(beforeSaid(EXAMPLE.report, STATED.report, "shear")!, new RegExp(`^Before this change: ${shown(Math.abs(before))} MPa, at `));
  assert.match(beforeSaid(EXAMPLE.report, STATED.report, "limit")!, /^Before this change: [\d.,]+ N\/mm\.$/);
  assert.equal(beforeSaid(null, STATED.report, "shear"), null, "stated now, so there was none before");
});

test("why it is highest there is read as a question our pages answer, over the repair's own number", () => {
  const why = whyThere(STATED.report), { found, explains } = questionAnswered(why, "explanation", held(STATED));
  assert.equal(readRepairAsk(why, "flush").route, "repair-reference");
  assert.ok(explains && isCard(found) && found.asks === "shear");
  assert.ok(!isCard(questionAnswered("What is peel stress?", "explanation", held(STATED)).found), "a word of the field alone has no number of this repair");
});

test("the finite element check asks for what the solver says it still needs, and a value left out is named as taken, never given", () => {
  assert.match(sliceNeeds(STATED.needs), /^The finite element model also needs .*nu23.*Poisson's ratio.*panel's length.*What are they\?$/);
  assert.equal(sliceNeeds([]), "");
  const said = repairAssumptions(repairWorked(STATED));
  assert.ok(said.is.some((line) => /No other material is stated for the patch/.test(line)));
  assert.ok(said.not.some((line) => line.startsWith("Peel stress")));
});

test("a new repair holds nothing, and its example is known as one", () => {
  assert.ok(repairEmpty(EMPTY_REPAIR) && !repairEmpty(EXAMPLE_REPAIR));
  assert.equal(exampleRepairSaid(EMPTY_REPAIR), null);
});

test("a bare number an elastic question ends on is the load, as amendment 14 says, until a factor is spoken of", () => {
  const answered = (...said: string[]) => questionAnswered(said.at(-1)!, "number", held(STATED), said.slice(0, -1)).found as { heading: string; lines: string[] };
  assert.match(answered("what is the peak shear?", "is it still elastic at 200?").heading, /^Yes, by hand: still elastic at 200 N\/mm$/);
  assert.match(answered("what is the peak shear?", "is the bond still elastic at 300?").heading, /^No, by hand: .* 300 N\/mm$/);
  assert.match(answered("the load is 300 N/mm", "is it still elastic at 200?").heading, /^Yes, by hand: still elastic at 200 N\/mm$/, "not at the load said before");
  for (const talk of [["is it still elastic at 15?"], ["Use a factor of safety of 2", "is it still elastic at 200?"], ["is it still elastic at 200 with a factor of safety of 2?"]]) {
    const said = answered(...talk);
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b/, talk.join(" / "));
    assert.match([said.heading, ...said.lines].join(" "), /is not read as a load/, talk.join(" / "));
  }
});
