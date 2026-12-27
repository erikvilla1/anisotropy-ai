/** Every load a repair's answer gives says which factor of safety is counted, or that none is (ADR-0136 amendment 14). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EXAMPLE_REPAIR, type RepairAnswer, type RepairBond, type RepairPliesJob, type RepairSolve } from "../lib/repair";
import { readRepairAsk, repairAnswer, type RepairHeld } from "../lib/repair-chat";
import { isCard, questionAnswered, repairCardWords } from "../lib/repair-card";
import { repairPlanAnswer } from "../lib/plan-kinds";
import { factorLine, NO_FACTOR, saidFactor } from "../lib/repair-safety";

const read = <T>(name: string): T => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8")) as T;
const report = read<RepairAnswer>("example-answer").report;
const HAND: RepairHeld = { repair: EXAMPLE_REPAIR, report, slice: null, sliceStale: false, needs: [], bondNeeds: [], pliesNeeds: [] };
const SOLVED: RepairHeld = { ...HAND, slice: read<RepairSolve>("example-solve").report };
const FOLLOWED: RepairHeld = { ...SOLVED, bond: read<RepairBond>("example-bond").report };
const CARRIED: RepairHeld = { ...FOLLOWED, plies: read<RepairPliesJob>("example-plies").report! };
const say = (message: string, held: RepairHeld) => repairAnswer(readRepairAsk(message), held);

test("a factor of safety is read as an engineer writes it, and one that is not sure is named and not counted", () => {
  const read: [string, number | "named" | undefined][] = [
    ["What is the largest load it can carry with a factor of safety of 2?", 2], ["The factor of safety is 2. What load does it carry?", 2], ["with an FoS of 1.5", 1.5],
    ["SF = 2", 2], ["a safety factor of two", 2], ["a safety factor of at least 1.5", 1.5], ["factor of safety 2:1", 2], ["1.5 safety factor on 100 N/mm", 1.5], ["factor of safety of 2, 25 mm steps", 2],
    ["a factor of safety between 1.5 and 2", "named"], ["a safety factor of 1.5 to 2", "named"], ["a safety factor of 2 on the adhesive and 1.5 on the plies", "named"],
    ["with a 50 % margin", "named"], ["with a factor of 2", "named"], ["with our usual safety factor", "named"], ["a safety factor of 150 %", "named"],
    ["a safety factor of one and a half", "named"], ["a factor of safety of 0.5", "named"],
    ["what is the factor of safety?", undefined], ["with no safety factor", undefined], ["without a factor of safety", undefined], ["what is the elastic limit?", undefined],
  ];
  for (const [message, factor] of read) assert.equal(saidFactor(message), factor, message);
});

const ASKS = ["What is the largest load it can carry", "What is the elastic limit load", "Is the adhesive still elastic at 200 N/mm", "Is it strong enough", "When does the bond let go",
  "When does the bond start to soften", "Does the bond fail before the plies", "Which ply fails first", "What fails first", "Give me the patch analysis", "What had failed at the largest load",
  "What is the peel stress", "How was the elastic limit calculated", "Why does the bond let go", "What is the failure load", "How much load does it carry"];

test("every answer that gives a load the repair reaches says once that no factor is applied, whatever has been run", () => {
  for (const held of [HAND, SOLVED, FOLLOWED, CARRIED]) for (const ask of ASKS) {
    const said = say(`${ask}?`, held), text = [said.heading, ...said.lines].join(" ");
    if (!/\bat (?:\d|−\d)|\d N\/mm/.test(text)) continue; // nothing run yet: no load is given
    assert.equal(text.split(NO_FACTOR).length - 1, 1, `${ask}: ${text}`);
  }
});

test("a factor stated is said first under every such load, never beside the line that none is applied", () => {
  for (const held of [SOLVED, FOLLOWED, CARRIED]) for (const ask of ASKS) for (const [message, line] of [[`${ask} with a factor of safety of 2?`, /The factor of safety of 2 is /],
    [`${ask} with a 50 % margin?`, /^No factor of safety is applied\. You name a factor/]] as const) {
    const plain = say(`${ask}?`, held), said = say(message, held);
    if (plain.kind === "none" || !plain.lines.some((l) => l.includes(NO_FACTOR))) continue;
    if (said.kind === "none") continue; // read as another question, which gives no load
    assert.match(said.lines[0], line, `${message}: ${said.heading} | ${said.lines.join(" ")}`);
    assert.ok(!said.lines.slice(1).some((l) => l.includes(NO_FACTOR)), message);
  }
  const most = say("What is the largest load it can carry with a factor of safety of 2?", CARRIED);
  assert.equal(most.lines[0], "The factor of safety of 2 is not counted: these are the loads the repair reaches, not the loads it allows.");
  const elastic = say("Is the adhesive still elastic with a safety factor of 2?", SOLVED);
  assert.equal(elastic.lines[0], "The factor of safety of 2 is in the 200 N/mm judged here. The loads the repair reaches are given without it.");
});

test("a factor stated in another sentence of the message is the question's, in the conversation's cards and a plan's answers", () => {
  const message = "The factor of safety is 2. Carry the repair until it fails. What load does it carry?", question = "What load does it carry?";
  const { found } = questionAnswered(question, "number", CARRIED, message);
  assert.ok(isCard(found) && found.lines[0] === factorLine(2));
  assert.equal(repairPlanAnswer(question, CARRIED, message).more[0], factorLine(2));
  assert.ok(repairPlanAnswer(question, CARRIED).more.some((line) => line.includes(NO_FACTOR)));
});

test("a card that says when the adhesive yields says the factor under it", () => {
  for (const [message, line] of [["", NO_FACTOR], ["The factor of safety is 2.", factorLine(2)]]) {
    const { found } = questionAnswered("", "number", HAND, message);
    assert.ok(isCard(found));
    const words = repairCardWords(found, report, true);
    assert.match(words.second ?? "", /it yields at/);
    assert.ok(words.rest.includes(line), `${words.rest}`);
  }
});

test("a sweep to a load with a factor beside it asks for the load with the factor in it, and picks nothing", () => {
  const ask = readRepairAsk("What is the smallest step length that stays elastic at 230 N/mm with a safety factor of 2?");
  assert.ok(ask.route === "repair-sweep" && ask.sweep === null && /already in it/.test(ask.problem ?? ""));
});
