/** Every load a repair's answer gives says which factor of safety is counted, or that none is (ADR-0136 amendment 14). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { bondWords, cardAlone, EXAMPLE_REPAIR, NOT_STRENGTH_SHORT, pliesWords, type RepairAnswer, type RepairBond, type RepairPliesJob, type RepairSolve } from "../lib/repair";
import { readRepairAsk, repairAnswer, sweepTable, type RepairHeld, type RepairSweepAnswer } from "../lib/repair-chat";
import { isCard, questionAnswered, repairCardWords } from "../lib/repair-card";
import { repairPlanAnswer } from "../lib/plan-kinds";
import { factorLine, NO_FACTOR, saidFactor, withoutFactor } from "../lib/repair-safety";
import { repairCompareView } from "../lib/repair-compare";
import { readRepairSuggestion, repairSuggestionLines } from "../lib/repair-suggestion";
import { repairSearchLines, type RepairSearch } from "../lib/design-search";

const read = <T>(name: string): T => JSON.parse(readFileSync(`tests/fixtures/repair/${name}.json`, "utf8")) as T;
const report = read<RepairAnswer>("example-answer").report;
const HAND: RepairHeld = { repair: EXAMPLE_REPAIR, report, slice: null, sliceStale: false, needs: [], bondNeeds: [], pliesNeeds: [] };
const SOLVED: RepairHeld = { ...HAND, slice: read<RepairSolve>("example-solve").report };
const FOLLOWED: RepairHeld = { ...SOLVED, bond: read<RepairBond>("example-bond").report };
const CARRIED: RepairHeld = { ...FOLLOWED, plies: read<RepairPliesJob>("example-plies").report! };
/** A repair with a low and a high stated for a value nobody measured (ADR-0141 amendment 14), carried at both. */
const RANGED: RepairHeld = { ...HAND, repair: read<{ repair: RepairHeld["repair"] }>("external-range-answer").repair, report: read<RepairAnswer>("external-range-answer").report,
  slice: read<RepairSolve>("external-solve").report, bond: read<RepairBond>("external-bond").report, plies: read<RepairPliesJob>("external-range-plies").report! };
const say = (message: string, held: RepairHeld) => repairAnswer(readRepairAsk(message), held);

test("a factor of safety is read as an engineer writes it, and one that is not sure is named and not counted", () => {
  // the workspace's planner reads the same list in Python (api/tests/test_safety_words.py)
  const phrases = read<{ message: string; factor: number | "named" | null; without: string }[]>("factor-phrases");
  for (const { message, factor, without } of phrases) {
    assert.equal(saidFactor(message) ?? null, factor, message);
    assert.equal(withoutFactor(message), without, message);
  }
});

const ASKS = ["What is the largest load it can carry", "What is the elastic limit load", "Is the adhesive still elastic at 200 N/mm", "Is it strong enough", "When does the bond let go",
  "When does the bond start to soften", "Does the bond fail before the plies", "Which ply fails first", "What fails first", "Give me the patch analysis", "What had failed at the largest load",
  "What is the peel stress", "How was the elastic limit calculated", "Why does the bond let go", "What is the failure load", "How much load does it carry"];

test("every answer that gives a load the repair reaches says once that no factor is applied, whatever has been run", () => {
  for (const held of [HAND, SOLVED, FOLLOWED, CARRIED, RANGED]) for (const ask of ASKS) {
    const said = say(`${ask}?`, held), text = [said.heading, ...said.lines].join(" ");
    if (!/\bat (?:\d|−\d)|\d N\/mm/.test(text)) continue; // nothing run yet: no load is given
    assert.equal(text.split(NO_FACTOR).length - 1, 1, `${ask}: ${text}`);
  }
});

test("a factor stated is said first under every such load, never beside the line that none is applied", () => {
  for (const held of [SOLVED, FOLLOWED, CARRIED, RANGED]) for (const ask of ASKS) for (const [message, line] of [[`${ask} with a factor of safety of 2?`, /The factor of safety of 2 is /],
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

test("a question judged at a load is judged at that load times a factor stated in another sentence, and once", () => {
  const judged = (question: string, message: string, held: RepairHeld = SOLVED) => { const { found } = questionAnswered(question, "number", held, message); assert.ok(isCard(found)); return `${found.heading} | ${found.lines.join(" ")}`; };
  const elastic = "Is the adhesive still elastic?"; // 100 N/mm stated, and it yields at 237.1 N/mm
  assert.match(judged(elastic, `The factor of safety is 2. ${elastic}`), /^Yes, by hand: still elastic at 200 N\/mm \| The factor of safety of 2 is in the 200 N\/mm judged here/);
  assert.match(judged(elastic, `The factor of safety is 3. ${elastic}`), /^No, by hand: past its elastic limit at 300 N\/mm \| The factor of safety of 3 is in the 300 N\/mm/);
  assert.match(judged("Is the adhesive still elastic at 150 N/mm?", "Use a safety factor of 2. Is the adhesive still elastic at 150 N/mm?"), /^No, .* at 300 N\/mm/);
  assert.match(judged("Is it strong enough?", "Use a safety factor of 3. Is it strong enough?"), /of 3 is in the 300 N\/mm judged here.* past its elastic limit at 300 N\/mm/);
  // the plan wrote 100 N/mm for "50 N/mm with a factor of 2": the factor is in it already, stated beside the question or in it
  for (const question of [elastic, "Is the adhesive still elastic with a factor of safety of 2?"])
    assert.match(judged(question, `The load is 50 N/mm and the factor of safety is 2. ${question}`), /^Yes, by hand: still elastic at 100 N\/mm \| The factor of safety of 2 is in the 100 N\/mm/);
  assert.match(judged(elastic, `The load is 100 N/mm, the crease 50 N/mm, and the factor of safety is 3. ${elastic}`), /at 300 N\/mm/);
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

test("a sweep to a load with a factor beside it is worked with both, and one that is not read asks for one", () => {
  const swept = (message: string) => { const ask = readRepairAsk(message); assert.ok(ask.route === "repair-sweep", message); return ask; };
  for (const message of ["What is the smallest step length that stays elastic at 115 N/mm with a safety factor of 2?", "With a factor of safety of 2, what is the smallest step length that stays elastic at 115 N/mm?",
    "The factor of safety is 2. What is the smallest step length that stays elastic at 115 N/mm?", "What is the smallest step length that stays elastic at 115 N/mm? Use a safety factor of two."])
    assert.deepEqual(swept(message).sweep, { quantity: "step_length", load: 115, load_unit: "N/mm", factor: 2 }, message);
  assert.deepEqual(swept("Sweep the step length from 3 to 25 mm with a factor of safety of 2").sweep, { quantity: "step_length", start: 3, end: 25, unit: "mm", factor: 2 });
  assert.deepEqual(swept("Sweep the step length from 3 to 25 mm").sweep, { quantity: "step_length", start: 3, end: 25, unit: "mm" });
  // no load is named: the factor's own figure is never taken for it
  const none = swept("What is the smallest step length that stays elastic with a factor of safety of 2?");
  assert.ok(none.sweep === null && /^Smallest for what load\?/.test(none.problem ?? ""));
  for (const said of ["with a 50 % margin", "with a factor of 2", "with a safety factor of 1.5 to 2"]) {
    const ask = swept(`What is the smallest step length that stays elastic at 115 N/mm ${said}?`);
    assert.ok(ask.sweep === null && ask.asks && /is not read\. State one factor of safety/.test(ask.problem ?? ""), said);
  }
});

test("a sweep the engine counted a factor in says so, with the load each value allows, whatever its message says", () => {
  const counted = read<RepairSweepAnswer>("example-sweep-factor"), plain = read<RepairSweepAnswer>("example-sweep"); // 115 N/mm at 2, and 230 N/mm
  assert.deepEqual([counted.pick, counted.target], [plain.pick, plain.target]);
  for (const factor of [2, undefined, "named"] as const) {
    const view = repairCompareView(counted, false, factor);
    assert.equal(view.rest[0], "The factor of safety of 2 is counted: the pick is held to 230 N/mm, the load named times the factor. The elastic limit loads are given without it.");
    assert.ok(!view.rest.includes(NO_FACTOR) && !view.rest.some((line) => /not counted/.test(line)));
  }
  const table = sweepTable(counted), at = table.head.indexOf("Allowed at a factor of 2 (N/mm)"), limit = table.head.indexOf("Elastic limit load (N/mm)");
  const row = table.rows[counted.pick!];
  assert.ok(at > 0 && Math.abs(Number(row.cells[at]) * 2 - Number(row.cells[limit])) < 0.11, row.cells.join(" "));
  assert.equal(sweepTable(plain).head.length, table.head.length - 1);
});

test("a run's one line ends with the factor's line, and a bond that never let go says it under its largest load", () => {
  for (const card of [bondWords(FOLLOWED.bond!).card, pliesWords(CARRIED.plies!).card]) {
    assert.ok(card.endsWith(` ${NOT_STRENGTH_SHORT}`), card);
    assert.doesNotMatch(cardAlone(card), /strength|factor/);
  }
  const open = bondWords({ ...FOLLOWED.bond!, let_go: null, ended: "stalled" });
  for (const words of [open.card, open.short]) assert.ok(words.endsWith(NO_FACTOR), words);
});

test("a sweep, a change to try and a search say which factor their loads count: none, or that the one stated is not counted", () => {
  const sweep = read<RepairSweepAnswer>("example-sweep");
  assert.equal(repairCompareView(sweep).rest.filter((line) => line === NO_FACTOR).length, 1);
  const planned = repairCompareView(sweep, false, 2);
  assert.equal(planned.rest[0], `The factor of safety of 2 is not counted: the pick is held to ${sweep.target} N/mm itself.`);
  assert.ok(!planned.rest.includes(NO_FACTOR));
  const suggestion = readRepairSuggestion(read("example-suggestion"));
  assert.deepEqual([repairSuggestionLines(suggestion).factor, repairSuggestionLines(suggestion, 2).factor], [NO_FACTOR, factorLine(2)]);
  const none = { state: "none", reason: "None.", best: [], worked: 3, rounds: 1, units: suggestion.units } as unknown as RepairSearch;
  assert.deepEqual([repairSearchLines(none).factor, repairSearchLines(none, "named").factor], [NO_FACTOR, factorLine("named")]);
});

test("a factor of safety is never read as the value of a change: the question is answered, and a change keeps its own value", () => {
  for (const said of ["with a factor of safety of 2", "with an FOS of 1.5", "with a safety factor of two", "with a factor of 2", "with a 50 % margin"]) {
    const ask = readRepairAsk(`At what load does the adhesive yield ${said}?`);
    assert.ok(ask.route === "repair-result" && ask.topic === "limit" && ask.safety !== undefined, `${said}: ${JSON.stringify(ask)}`);
  }
  const range = readRepairAsk("At what load does the adhesive yield with a safety factor of 1.5 to 2?"); // two factors: said not to be read, and nothing is set
  assert.ok(range.route === "repair-result" && range.safety === "named");
  for (const text of ["set the load to 150 N/mm with a factor of safety of 2", "with a factor of safety of 2, set the load to 150 N/mm", "make each step 15 mm with a safety factor of 1.5", "add a step"]) {
    const plain = readRepairAsk(text.replace(/,? ?with a (?:factor of safety|safety factor) of [\d.]+,? ?/, ""));
    assert.ok(plain.route === "repair-change" && plain.change, text);
    assert.deepEqual(readRepairAsk(text), plain, text);
  }
});

test("the card shows the line on the factor whatever it sets anew: the load the adhesive yields at, and every other question", () => {
  const asked = ["At what load does the adhesive yield", "Is the adhesive still elastic", "When does the bond let go", "What load does the repair carry", "What is the largest peel stress", "Where does it fail first", "What is the largest shear stress"];
  const line = factorLine(2);
  for (const held of [HAND, SOLVED, FOLLOWED, CARRIED, RANGED]) for (const text of asked) {
    const { found } = questionAnswered(`${text} with a factor of safety of 2?`, "number", held);
    if (!isCard(found)) continue;
    const words = repairCardWords(found, held.report!, true), all = [words.lead, words.second ?? "", ...words.rest];
    if (all.some((l) => /N\/mm/.test(l))) assert.equal(all.filter((l) => /factor of safety/i.test(l)).length, 1, `${text}: ${all.join(" | ")}`);
  }
  const { found } = questionAnswered("At what load does the adhesive yield with a factor of safety of 2?", "number", HAND);
  assert.ok(isCard(found));
  assert.equal(repairCardWords(found, report, true).second, line);
  const plain = questionAnswered("At what load does the adhesive yield?", "number", HAND).found;
  assert.ok(isCard(plain) && repairCardWords(plain, report, true).rest.join(" ").includes(NO_FACTOR));
});
