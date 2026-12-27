import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import test from "node:test";
import type { JointReport, JointTable } from "../lib/joint";
import { cardAnswers } from "../lib/joint-card";
import { askedOf, jointAnswer, jointPlaceAnswer, type JointQuestion, type JointSaid } from "../lib/joint-chat";

// Every answer that gives a load of a pulled lap, or a Yes or a No of it, says once that its peel is not checked, where it is not (ADR-0184 amendment 57).
// Held on every joint kept from the engine and every kind of question, so a new kind of answer that forgets it fails here.
const DIR = "tests/fixtures/joint/";
type Kept = { name: string; joint: JointTable; report: JointReport };
const KEPT: Kept[] = readdirSync(DIR).map((name) => ({ name, ...JSON.parse(readFileSync(DIR + name, "utf8")) })).filter((k) => k.joint && k.report?.adhesives);
const KINDS: Record<JointQuestion, true> = { peak: true, limit: true, failure: true, design: true, breaks: true, equations: true, yielded: true, combined: true, transverse: true, bondline: true, temperature: true, forces: true, steps: true, stations: true, place: true, outside: true, whole: true };
const PLAIN = ["Does it hold?", "Is it strong enough?", "Will it carry the load?", "What load does it fail at?", "What breaks first?", "What is the elastic limit?", "Is it still elastic?", "What is the margin of safety?", "How much of it has yielded?",
  "What is the largest shear stress?", "What force does each part carry at the elastic limit?", "What load reaches the strain?", "How long is the plastic zone at failure?", "Which end yields first?", "How strong is this joint?"];

const words = (said: JointSaid): string[] => [said.heading, ...said.lines];
/** Said here on its own, not with the page's own patterns: a force beside what the joint does at it. */
const givesLoad = (said: JointSaid): boolean => said.kind === "answer" && (/^(?:yes|no),/i.test(said.heading)
  || words(said).some((line) => /\d\s*(?:N\/mm|N|lb\/in|lb)(?![\w/])/.test(line) && /fail|break|elastic|yield|\bholds?\b|margin|reserve|surviv/i.test(line)));
const saysPeel = (said: JointSaid): number => words(said).filter((line) => /peel/i.test(line) && /not (?:checked|worked|in (?:it|them)\b)|left out/i.test(line)).length;
const NOTICE = /^Not checked: /;
const sheared = (k: Kept) => k.report.loading === "shear", checked = (k: Kept) => k.report.adhesives.every((a) => a.bending?.peel?.checked);

function answers(k: Kept): { asks: JointQuestion | undefined; question: string; said: JointSaid }[] {
  return PLAIN.flatMap((question) => [undefined, askedOf(question, undefined), ...(Object.keys(KINDS) as JointQuestion[])].map((asks) => ({ asks, question, said: jointAnswer(asks, k.report, question, false, k.joint) })));
}

test("no answer that gives a load of a pulled lap, single, double or a doubler, leaves without saying its peel is not checked", () => {
  const held = KEPT.filter((k) => !sheared(k) && !checked(k));
  for (const kind of ["double-lap.json", "double-lap-breaks.json", "double-strap.json", "lap-bends-holds.json", "lap-bends-soft.json", "lap-unlike.json", "doubler.json", "example-both.json"]) assert.ok(held.some((k) => k.name === kind), kind);
  let gave = 0;
  for (const k of held) {
    for (const { asks, question, said } of answers(k)) {
      const where = `${k.name}, ${asks ?? "no kind"}, "${question}": ${said.heading}`;
      if (givesLoad(said)) { gave += 1; assert.ok(saysPeel(said) > 0, where); }
      assert.ok(said.lines.filter((line) => NOTICE.test(line)).length <= 1, `${where}, said twice`);
      if (k.report.middle && !k.report.doubler) assert.ok(!said.lines.some((line) => NOTICE.test(line) && /bending of the overlap/.test(line)), `${where}, a double lap does not bend so`);
    }
  }
  assert.ok(gave > 2000, `${gave} answers gave a load`);
});

test("it is not said where the peel is checked, where the lap is sheared alone, or where no load is given", () => {
  for (const k of KEPT.filter((one) => sheared(one) || checked(one))) for (const { asks, question, said } of answers(k)) assert.ok(!said.lines.some((line) => /^Not checked: [^.]*\bpeel\b/.test(line) && checked(k)), `${k.name}, ${asks}, ${question}`);
  assert.ok(KEPT.some(checked) && KEPT.some(sheared));
  const lap = KEPT.find((k) => k.name === "double-lap.json")!;
  assert.equal(saysPeel(jointAnswer("peak", lap.report, "What is the largest shear stress?", false, lap.joint)), 0);
});

test("it stands right under the first load, and the answer is otherwise as it was", () => {
  const lap = KEPT.find((k) => k.name === "double-lap-breaks.json")!, said = jointAnswer(undefined, lap.report, "Does it hold?", false, lap.joint);
  assert.match(said.heading, /^The joint is expected to fail at 1,500 N\/mm/);
  assert.equal(said.lines[0], "Not checked: peel. It can make the joint fail at less.");
  assert.match(said.lines[1], /^Adhesive 1: largest shear stress/);
  assert.deepEqual(said.lines.slice(2), ["No factor of safety is applied."]); // amendment 50
});

test("a stress at a place, asked of the engine apart, says it where its load is one the joint yields at", () => {
  const k = KEPT.find((one) => one.name === "example-at.json")!, said = jointPlaceAnswer(k.report, "what is the shear stress there at the elastic limit?");
  if (givesLoad(said)) assert.equal(saysPeel(said), 1, words(said).join(" | "));
  const unstated = structuredClone(k.report);
  for (const a of unstated.adhesives) { a.at_limit = a.at_load; a.at_load = null; }
  const limit = jointPlaceAnswer(unstated, "what is the shear stress there?");
  assert.ok(givesLoad(limit), words(limit).join(" | "));
  assert.equal(saysPeel(limit), 1);
});

test("the load a card puts under a largest stress brings the line with it, once on a card of several answers", () => {
  const lap = KEPT.find((k) => k.name === "double-lap.json")!, peak = jointAnswer("peak", lap.report, "What is the largest shear stress?", false, lap.joint);
  const [alone] = cardAnswers([peak], lap.report);
  assert.match(alone.second ?? "", /its elastic limit is 716\.7 N\/mm/);
  assert.equal(alone.rest.filter((line) => /^Not checked: peel and whether either part breaks\./.test(line)).length, 1);
  const both = cardAnswers([jointAnswer("whole", lap.report, "How does it do?"), jointAnswer("yielded", lap.report, "How much has yielded?")], lap.report);
  assert.equal(both.flatMap((a) => [a.second, ...a.rest]).filter((line) => line?.startsWith("Not checked: peel")).length, 1);
});
