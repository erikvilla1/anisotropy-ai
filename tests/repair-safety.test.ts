/** Every load a repair's answer gives says which factor of safety is counted, or that none is (ADR-0136 amendment 14). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { bondWords, cardAlone, EXAMPLE_REPAIR, NOT_STRENGTH_SHORT, pliesWords, type PliesReport, type RepairAnswer, type RepairBond, type RepairPliesJob, type RepairSolve } from "../lib/repair";
import { readRepairAsk, repairAnswer, sweepTable, sweepTold, type RepairHeld, type RepairSweepAnswer } from "../lib/repair-chat";
import { isCard, questionAnswered, proseUnder, repairCardWords } from "../lib/repair-card";
import { repairPlanAnswer } from "../lib/plan-kinds";
import { bareNumber, factorLine, factorReply, factorUnsure, NO_FACTOR, NOR_ANY, ONLY_ONE, pickFactorLine, recordOf, saidFactor, saysFactor, settledAsk, statedFactors, WHICH_FACTOR, withFactorSaid, withoutFactor } from "../lib/repair-safety";
import { readRun } from "../lib/factor-words";
import { readWorded } from "../lib/numbers";
import { subjectAnswer } from "../lib/repair-chat";
import { messagesOf, planAsksFactor, reachedLoads, runFactorLine, safetyAsked } from "../lib/repair-factor";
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
  for (const { message, number } of read<{ message: string; number: string | null }[]>("bare-numbers")) assert.equal(bareNumber(message)?.text ?? null, number, message);
});

test("a number in words is the same number to the factor's reader and to the load's", () => {
  const ones = ["one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "fifteen", "nineteen", "twenty", "twenty-one", "thirty five"];
  const parts = ["", " and a half", " and one half", " and a quarter", " and three quarters", " and two thirds", " point five", " point two five", " and 1/2"];
  for (const one of ones) for (const part of parts) assert.equal(readRun(one + part), readWorded(one + part), one + part);
  for (const said of ["2 and a half", "1 and 3/4", "two-and-a-half"]) assert.equal(readRun(said), readWorded(said), said);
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
    [`${ask} with a 50 % margin?`, /^No factor of safety is applied\. You name a factor|^The factor or the margin you name is not read as one factor of safety\./]] as const) {
    const plain = say(`${ask}?`, held), said = say(message, held);
    if (plain.kind === "none" || !plain.lines.some((l) => l.includes(NO_FACTOR))) continue;
    if (said.kind === "none") continue; // read as another question, which gives no load
    assert.match(said.lines[0], line, `${message}: ${said.heading} | ${said.lines.join(" ")}`);
    assert.ok(!said.lines.slice(1).some((l) => l.includes(NO_FACTOR)), message);
  }
  const most = say("What is the largest load it can carry with a factor of safety of 2?", CARRIED);
  assert.equal(most.lines[0], "The factor of safety of 2 is not counted: these are the loads the repair reaches, not the loads it allows. Check your message for any other factor, margin or reduction: it is not in these loads either.");
  const elastic = say("Is the adhesive still elastic with a safety factor of 2?", SOLVED);
  assert.equal(elastic.lines[0], "The factor of safety of 2 is in the 200 N/mm (2 times 100 N/mm) judged here. The loads the repair reaches are given without it. Only this one factor is counted. Check your message for any other factor, margin or reduction: it is not in these loads.");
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
  assert.match(judged(elastic, `The factor of safety is 2. ${elastic}`), /^Yes, by hand: still elastic at 200 N\/mm \| The factor of safety of 2 is in the 200 N\/mm \(2 times 100 N\/mm\) judged here/);
  assert.match(judged(elastic, `The factor of safety is 3. ${elastic}`), /^No, by hand: past its elastic limit at 300 N\/mm \| The factor of safety of 3 is in the 300 N\/mm/);
  assert.match(judged("Is the adhesive still elastic at 150 N/mm?", "Use a safety factor of 2. Is the adhesive still elastic at 150 N/mm?"), /^No, .* at 300 N\/mm/);
  assert.match(judged("Is it strong enough?", "Use a safety factor of 3. Is it strong enough?"), /of 3 is in the 300 N\/mm \(3 times 100 N\/mm\) judged here.* past its elastic limit at 300 N\/mm/);
  // whether the 100 N/mm held is the 50 N/mm stated with the factor in it is not guessed at: it is multiplied, and the line says of what
  for (const question of [elastic, "Is the adhesive still elastic with a factor of safety of 2?"])
    assert.match(judged(question, `The load is 50 N/mm and the factor of safety is 2. ${question}`), /^Yes, by hand: still elastic at 200 N\/mm \| The factor of safety of 2 is in the 200 N\/mm \(2 times 100 N\/mm\)/);
  assert.match(judged(elastic, `The load is 100 N/mm, the crease 50 N/mm, and the factor of safety is 3. ${elastic}`), /at 300 N\/mm/);
});

test("a card that says when the adhesive yields says the factor under it", () => {
  for (const [message, line] of [["", NO_FACTOR], ["The factor of safety is 2.", factorLine(2, null, "stress")]]) {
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
    assert.equal(say(`What is the smallest step length that stays elastic at 115 N/mm ${said}?`, HAND).heading, WHICH_FACTOR);
    const ask = swept(`What is the smallest step length that stays elastic at 115 N/mm ${said}?`);
    assert.ok(ask.sweep === null && ask.asks && /^Which factor of safety\? .* State one, as a number/.test(ask.problem ?? ""), said);
  }
});

test("a number after a semicolon that may be another factor is asked about, and one stated twice, or a load's, a size's or a count's number, is not", () => {
  for (const said of ["factor of safety of 2; for the bond 3", "a factor of safety of 2; 3 on the bond", "FS 2; bond 3", "a safety factor of 2; the plies get 1.5"])
    for (const messages of [[`What is the largest load it can carry with ${said}?`], [`Use ${said}.`, "What is the largest load it can carry?"]])
      assert.deepEqual([statedFactors(messages.at(-1)!, messages)].map((f) => typeof f === "object" && f.unread), [true], messages.join(" / "));
  for (const said of ["Use a factor of safety of 2; the load is 150 N/mm.", "Use a factor of safety of 2; each step is 12 mm.", "Use a factor of safety of 2; the patch has 4 steps.", "The factor of safety is 2; what does it carry with a factor of safety of 2?"]) // a label is no reader ("In case 1"): that one asks
    assert.equal((statedFactors(said, [said]) as { counts?: number }).counts, 2, said);
});

test("a sweep the engine counted a factor in says so, with the load each value allows, whatever its message says", () => {
  const counted = read<RepairSweepAnswer>("example-sweep-factor"), plain = read<RepairSweepAnswer>("example-sweep"); // 115 N/mm at 2, and 230 N/mm
  assert.deepEqual([counted.pick, counted.target], [plain.pick, plain.target]);
  for (const factor of [2, undefined, "named"] as const) {
    const view = repairCompareView(counted, false, factor);
    assert.equal(view.rest[0], "The factor of safety of 2 is counted: the pick is held to 230 N/mm, the load named times the factor. The elastic limit loads are given without it."
      + (factor === "named" ? " Another factor or margin you name is not in it." : "") + " Only this one factor is counted. Check your message for any other factor, margin or reduction: it is not in these loads.");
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
  assert.equal(planned.rest[0], `The factor of safety of 2 is not counted: the pick is held to ${sweep.target} N/mm itself. Check your message for any other factor, margin or reduction: it is not in these loads either.`);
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

/** What the page holds with the factor's loads, worked as the engine's `safety_factor.factored` does. */
const worked = (held: RepairHeld, factor: number): RepairHeld => {
  const { stated, loads } = safetyAsked(held, factor)!;
  return { ...held, safety: { factor, stated, loads: Object.fromEntries(Object.entries(loads).map(([name, load]) => { const ratio = stated ? Math.abs(load / stated) / factor : null;
    return [name, { load, allows: Math.abs(load) / factor, margin: ratio === null ? null : ratio - 1, kept: ratio === null ? null : ratio >= 1 }]; })) } };
};

test("the load asked for leads as the factor allows it, with the load reached and the factor under it", () => {
  const held = worked(CARRIED, 2), most = questionAnswered("What is the largest load it can carry?", "number", held, "The factor of safety is 2. What is the largest load it can carry?").found;
  assert.ok(isCard(most) && most.counted);
  assert.equal(most.heading, "579.4 N/mm allowed with a factor of safety of 2");
  assert.equal(most.lines[0], "The factor of safety of 2 is in the 579.4 N/mm: 1,159 N/mm, the largest load held, over 2. It is kept at the 100 N/mm stated. The other loads are given without it. Only this one factor is counted. Check your message for any other factor, margin or reduction: it is not in these loads.");
  assert.match(most.lines[1], /^Without the factor: .*1,159 N\/mm/);
  for (const [question, load] of [["At what load does the adhesive yield", "hand"], ["When does the bond let go", "let_go"], ["When does the bond start to soften", "soften"], ["What fails first", "first"]]) {
    const { found } = questionAnswered(`${question} with a factor of safety of 2?`, "number", held);
    assert.ok(isCard(found) && found.counted, question);
    const allows = held.safety!.loads[load].allows, words = repairCardWords(found, held.report!, true);
    assert.ok(Math.abs(parseFloat(words.lead.replace(/,/g, "")) - allows) <= 5e-4 * allows + 0.05, `${words.lead}: ${allows}`);
    assert.match(words.second ?? "", /^The factor of safety of 2 is in the /);
  }
  const low = worked(RANGED, 2), least = questionAnswered("What is the largest load it can carry with a factor of safety of 2?", "number", low).found;
  assert.ok(isCard(least) && /the low one of its range, over 2/.test(least.lines[0]), JSON.stringify(least));
  assert.equal(low.safety!.loads.held.load, Math.min(...RANGED.plies!.range!.runs.flatMap((run) => ("held" in run && typeof run.held === "number" ? [run.held] : [])), RANGED.plies!.load.held));
});

/** A run stored before the whole slice was carried (ADR-0141 amendment 16), whose load may be too high where its fibres break. */
const stored = (plies: PliesReport, breaks = true): PliesReport => { const { whole_slice: _, ...load } = plies.load;
  return { ...plies, load: { ...load, middle_break: false, ...(breaks ? {} : { whole: undefined }) }, ...(breaks ? {} : { unsettled: { ...plies.unsettled!, break_set: false }, at_held: { ...plies.at_held, plies: plies.at_held.plies.filter((row) => row.crack === "matrix") } }) }; };
test("a stored run whose load may be too high gives no Yes that the repair carries a load, no No that it breaks and no factor kept, and says so first", () => {
  const runs = CARRIED.plies!, wide = stored(RANGED.plies!, false), warning = /may be too high, by about 16 % in the worst case/g;
  const breaking = { ...wide, range: { ...wide.range!, runs: wide.range!.runs.map((run) => ({ ...run, of_mesh: true, gives: "plies" })) } } as PliesReport;
  const old: [string, RepairHeld][] = [["its own", { ...CARRIED, plies: stored(runs) }], ["its range's", { ...RANGED, plies: breaking }],
    ["its finer mesh's", { ...CARRIED, plies: stored(runs, false), pliesFiner: stored(read<RepairPliesJob>("example-plies-finer").report!) }]];
  const answer = (question: string, held: RepairHeld) => { const { found } = questionAnswered(question, "number", held); assert.ok(isCard(found), question); return found; };
  for (const [whose, held] of old) {
    const most = Math.floor(safetyAsked(held, 1)!.loads.held * 0.95), size = `${most.toLocaleString("en-US")} N/mm`;
    for (const question of [`Does the repair carry ${size}?`, `Will it hold ${size}?`, `Does the repair break at ${size}?`, `Does the repair fail at ${size}?`]) {
      const said = answer(question, held);
      assert.equal(said.heading, `The repair is not shown to carry ${size}`, `${whose}: ${question}`);
      assert.match(said.lines[0], /^The run with the plies damaging gives .* may be too high, by about 16 %/, whose);
      assert.equal(said.lines.join(" ").match(warning)!.length, 1, `${whose}: ${said.lines.join(" | ")}`);
    }
    const twice = answer(`Does the repair carry ${most / 2} N/mm with a factor of safety of 2?`, held);
    assert.match(twice.lines[0], /may be too high/);
    assert.match(twice.lines[1], /^The factor of safety of 2 is in the /);
    assert.match(answer("Does the repair carry 5,000 N/mm?", held).heading, /^No: the repair does not carry 5,000 N\/mm$/); // a lower load leaves it so
    if (held.bond) assert.equal(answer(`Does the bond let go at ${size}?`, held).heading, `The bond has not let go at ${size}`, whose); // it is followed with the plies kept whole
    const counted = worked(held, 2), allowed = answer("What is the largest load it can carry with a factor of safety of 2?", counted);
    assert.match(allowed.lines[0], /Whether the largest load held.* keeps it at the .* stated is not shown: that load may be too high\./, whose);
    assert.match(allowed.lines.slice(1).join(" "), warning);
    const line = runFactorLine(2, counted, pliesWords(held.plies!).headline, [pliesWords(held.plies!).card]);
    for (const text of [allowed.lines.join(" "), line]) assert.doesNotMatch(text, /[Ii]t is kept|They keep it/);
    assert.match(line, /is not shown: that load may be too high\./);
  }
  // carried since the correction, its load stands, whatever an older mesh beside it reads
  const now = { ...CARRIED, pliesFiner: stored(read<RepairPliesJob>("example-plies-finer").report!) };
  for (const held of [CARRIED, now]) assert.equal(answer("Does the repair carry 1,100 N/mm?", held).heading, "Yes: the repair carries 1,100 N/mm");
});

test("no load over what a finer mesh of the page holds gets a Yes, and the factor is counted on that mesh's load", () => {
  const finer = read<RepairPliesJob>("example-plies-finer").report!, settled = read<RepairPliesJob>("example-plies-settle").report!, own = CARRIED.plies!;
  const at = (run: PliesReport, held: number, not_held: number | null, more: object = {}, why = "parted"): PliesReport => ({ ...run, load: { ...run.load, held, not_held, why }, ...more });
  const middle = { ...settled, study: { ...settled.study!, meshes: settled.study!.meshes.map((mesh, i) => (i === 1 ? { ...mesh, held: 1100, not_held: 1105 } : mesh)) } };
  const answer = (question: string, held: RepairHeld) => { const { found } = questionAnswered(question, "number", held); assert.ok(isCard(found), question); return found; };
  for (const [which, held] of Object.entries({ finer: { ...CARRIED, pliesFiner: at(finer, 1100, 1105) }, finest: { ...CARRIED, pliesFiner: finer, pliesSettle: at(settled, 1100, 1105) }, middle: { ...CARRIED, pliesSettle: middle },
    stopped: { ...CARRIED, pliesFiner: at(finer, 1100, 1110, { ended: "time" }) } } as Record<string, RepairHeld>)) {
    for (const question of ["Does the repair carry 1,120 N/mm?", "Does the repair break at 1,120 N/mm?", "Does the repair carry 560 N/mm with a factor of safety of 2?"]) {
      const said = answer(question, held);
      assert.equal(said.heading, "The repair is not shown to carry 1,120 N/mm", `${which}: ${question}`);
      assert.match(said.lines.slice(0, 2).join(" "), /holds 1,159 N\/mm and does not hold 1,164 N\/mm\. On a finer mesh it holds 1,100 N\/mm and does not hold 1,1\d\d N\/mm\./, which);
    }
    assert.equal(answer("Does the repair carry 1,090 N/mm?", held).heading, "Yes: the repair carries 1,090 N/mm", which); // every mesh holds it
    const most = answer("What is the largest load it can carry with a factor of safety of 11.2?", worked(held, 11.2)); // 11.2 times the 100 N/mm stated is 1,120
    assert.equal(most.heading, "98.21 N/mm allowed with a factor of safety of 11.2", which);
    assert.match(most.lines[0], /1,100 N\/mm, the largest load held on a finer mesh, over 11\.2\. It is not kept at the 100 N\/mm stated\./);
  }
  // one that holds more, or was stopped with nothing found against the load, changes nothing
  for (const beside of [finer, at(finer, 1000, null, { ended: "time" }), at(finer, 1000, 1300, { ended: "time" }), at(finer, 1000, 1010, {}, "solves")])
    assert.equal(answer("Does the repair carry 1,150 N/mm?", { ...CARRIED, pliesFiner: beside }).heading, "Yes: the repair carries 1,150 N/mm");
  // a range's low is carried on the first mesh alone: it holds as much less there as the values stated do on the finer one
  const wide = RANGED.plies!, low = safetyAsked(RANGED, 1)!.loads.held, ranged: RepairHeld = { ...RANGED, pliesFiner: at({ ...wide, range: undefined }, 0.95 * wide.load.held, 0.954 * wide.load.held) };
  const size = (load: number) => `${Math.round(load)} N/mm`;
  assert.equal(answer(`Does the repair carry ${size(0.97 * low)}?`, RANGED).heading, `Yes: the repair carries ${size(0.97 * low)}`);
  assert.equal(answer(`Does the repair carry ${size(0.97 * low)}?`, ranged).heading, `The repair is not shown to carry ${size(0.97 * low)}`);
  assert.equal(answer(`Does the repair carry ${size(0.94 * low)}?`, ranged).heading, `Yes: the repair carries ${size(0.94 * low)}`);
  const stated = ranged.report!.lap.load!, factor = Math.round(97 * low / stated) / 100;
  assert.match(answer(`What is the largest load it can carry with a factor of safety of ${factor}?`, worked(ranged, factor)).lines[0], /keeps it at the .* stated is not shown: a finer mesh holds less\./);
  // fibres whole on the first mesh and broken on the finer one are not settled
  const early = { ...finer, levels: finer.levels.map((level) => (level.load >= 600 ? { ...level, fibre_broken: 3 } : level)) };
  assert.match(answer("Are any fibres broken at 700 N/mm?", CARRIED).heading, /^No: no fibres are broken/);
  assert.equal(answer("Are any fibres broken at 700 N/mm?", { ...CARRIED, pliesFiner: early }).heading, "It is not settled at 700 N/mm");
  assert.ok(own.load.held > 1100);
});

test("an answer of several loads lists what the factor allows of each, and says where it is not kept", () => {
  const said = questionAnswered("Give me the patch analysis with a factor of safety of 3", "number", worked(CARRIED, 3)).found;
  assert.ok(isCard(said) && !said.counted);
  assert.match(said.lines[0], /^The factor of safety of 3 is in these loads: .*N\/mm for .*; .* It is not kept at the 100 N\/mm stated for .* The other loads are given without it\. Only this one factor is counted\. Check your message for any other factor, margin or reduction: it is not in these loads\.$/);
  const shear = questionAnswered("What is the largest shear stress with a factor of safety of 2?", "number", worked(HAND, 2)).found;
  assert.ok(isCard(shear) && /^The factor of safety of 2 is in these loads: 118\.\d+ N\/mm for the adhesive's elastic limit by hand\./.test(shear.lines[0]), JSON.stringify(shear));
  assert.match(runFactorLine(2, worked(CARRIED, 2), "The repair carries 1,159 N/mm"), /is in these loads: 579.4 N\/mm for the largest load held/);
});

test("loads the engine has not worked for this factor and this repair are never shown as allowed", () => {
  const stale = { ...worked(CARRIED, 2), plies: null }, other = worked(CARRIED, 3), changed = { ...worked(CARRIED, 2), safety: { ...worked(CARRIED, 2).safety!, stated: 70 } };
  for (const held of [CARRIED, other, changed]) assert.equal(say("What is the largest load it can carry with a factor of safety of 2?", held).lines[0], factorLine(2));
  assert.ok(!reachedLoads(stale).some((r) => r.name === "held"));
  assert.equal(safetyAsked(CARRIED, "named"), null);
  assert.equal(safetyAsked(CARRIED, undefined), null);
});

test("every answer to a stated factor has one line that says what is in the load and what is not, whatever was asked", () => {
  const every = [...ASKS, "How big is the patch", "How many steps are there", "What is the layup", "What is the bondline thickness", "What is the largest shear stress", "What force does the patch carry", "What is the stress in the plies"];
  for (const held of [HAND, SOLVED, FOLLOWED, CARRIED, RANGED]) for (const with2 of [held, worked(held, 2)]) for (const ask of every) for (const talk of [["The factor of safety is 2."], ["Use a safety factor of 1.5.", "The factor of safety is 2."]]) {
    const { found } = questionAnswered(`${ask}?`, "number", with2, [...talk, `${ask}?`]);
    if (!isCard(found)) continue;
    const words = repairCardWords(found, held.report!, true), all = [words.second ?? "", ...words.rest].filter((l) => /factors? of safety/i.test(l));
    assert.equal(all.length, 1, `${ask}: ${all.join(" | ")}`);
    assert.match(all[0], /^The factor of safety of 2 is /);
    assert.equal(/of 1\.5 also stated is not in it\. (?:Only this one factor is counted\. )?Check your message for any other factor, margin or reduction: it is not in these loads(?: either)?\.$/.test(all[0]), talk.length === 2, all[0]);
  }
});

test("the record of the factors stated is kept message by message, and none is dropped in silence", () => {
  const ask = "What is the largest load?";
  assert.equal(statedFactors(ask, [ask]), undefined);
  assert.deepEqual(statedFactors(ask, ["The factor of safety is 2.", ask]), { counts: 2, others: [] });
  assert.deepEqual(statedFactors(ask, ["Use a factor of safety of 1.5.", "Use another factor of safety of 1.5 for the fitting.", ask]), { others: [1.5, "named"], words: ["factor of safety of 1.5 for the fitting"], unread: true }); // one more factor: how they go together is asked
  assert.deepEqual(statedFactors(ask, ["Use a factor of safety of 1.25.", "Use a second factor of safety of 1.2 for heat.", "Use another FS of 1.5 for the fitting.", ask]), { others: [1.25, 1.2, "named"], words: ["FS of 1.5 for the fitting"], unread: true });
  assert.deepEqual(statedFactors(ask, ["The factor of safety is 2.", "With no factor of safety now.", ask]), { others: [2] });
  assert.deepEqual(statedFactors("The largest load with no factor of safety?", ["The factor of safety is 2.", "The largest load with no factor of safety?"]), { others: [2] });
  assert.deepEqual(statedFactors(ask, ["The factor of safety is 2.", "Use a 50 % margin.", ask]), { others: [2, "named"], words: ["50 % margin"], unread: true });
  assert.deepEqual(statedFactors(ask, ["Use a 50 % margin.", "The factor of safety is 2.", ask]), { counts: 2, others: ["named"], words: ["50 % margin"] });
  assert.deepEqual(statedFactors(ask, ["A factor of safety of 2. No, 3.", ask]), { others: [2, "named"], words: ["No, 3"], unread: true });
  assert.deepEqual(statedFactors("The load with a factor of safety of 2?", ["The factor of safety is 1.5. The load with a factor of safety of 2?"]), { counts: 2, others: [1.5] });
  // a question answered again after a later message stated another factor, or none, goes by the later one
  const own = "The largest load with a factor of safety of 2?";
  assert.deepEqual(statedFactors(own, [own, "Make each step 15 mm and use a factor of safety of 3."]), { counts: 3, others: [2] });
  assert.deepEqual(statedFactors(own, [own, "Make each step 15 mm, with no factor of safety."]), { others: [2] });
  assert.deepEqual(statedFactors(own, ["The factor of safety is 3.", own, "Make each step 15 mm."]), { counts: 2, others: [3] });
  assert.deepEqual(statedFactors(own, [own, "Use a 50 % margin."]), { others: [2, "named"], words: ["50 % margin"], unread: true });
  assert.match(factorLine({ counts: 1.5, others: [1.5] }, "150 N/mm"), /It is counted once: 1\.5 is stated more than once\. Only this one factor is counted\. Check your message for any other factor, margin or reduction: it is not in these loads\.$/);
  assert.match(factorLine({ others: [2, 3] }), /^No factor of safety is applied\. The factors of safety of 2 and 3 also stated are not in it\.$/);
});

test("a load is never judged or given while the factor named is not read: the page asks which, and the reply answers the question", () => {
  const talk = (...said: string[]) => messagesOf(said.map((text, id) => (text === "?" ? { id, role: "assistant", said: { kind: "ask", heading: WHICH_FACTOR, lines: [], data: { factor: null } } } : { id, role: "user", text })));
  for (const held of [HAND, SOLVED, FOLLOWED, CARRIED, RANGED]) for (const ask of ["Is it strong enough", "Is the adhesive still elastic at 150 N/mm", "At what load does the adhesive yield", "What is the largest load it can carry", "When does the bond let go", "Give me the patch analysis"])
    for (const named of ["a safety factor of 1.5 to 2", "a 50 % margin", "a factor of safety of 2 against yield and 3 against failure", "our usual safety factor", "a factor of safety of two (2)", "a factor of safety of two hundred"])
      for (const said of [[`${ask} with ${named}?`], [`Use ${named}.`, `${ask}?`], ["The factor of safety is 2.", `Use ${named}.`, `${ask}?`]]) {
        const { found } = questionAnswered(said.at(-1)!, "number", held, said);
        if (!isCard(found) && found.kind === "none" && !/\bat \d/.test(found.lines.join(" "))) continue; // nothing run yet: no load is given
        assert.ok(!isCard(found) && found.kind === "ask" && found.heading === WHICH_FACTOR, `${said.join(" ")}: ${found.heading}`);
        assert.doesNotMatch(found.lines.join(" "), /N\/mm|\bYes\b/);
      }
  for (const named of ["a safety factor of 1.5 to 2", "a factor of safety of 2 against yield and 3 against failure"]) {
    const asked = `Is the adhesive still elastic at 150 N/mm with ${named}?`, { found } = questionAnswered(asked, "number", HAND, talk(asked, "?", "2"));
    assert.ok(isCard(found) && /^No, by hand: past its elastic limit at 300 N\/mm$/.test(found.heading), found.heading);
    const swept = sweepTold(`What is the smallest step length that stays elastic at 115 N/mm with ${named}?`, "flush", 2);
    assert.ok(swept?.route === "repair-sweep" && swept.sweep?.load === 115 && swept.sweep.factor === 2);
  }
});

test("a plan that asked for the factor goes on with the reply, whatever its sentence names, and the reply is what the talk states", () => {
  const phrases = read<{ message: string; factor: number | "named" | null }[]>("factor-phrases").filter((p) => p.factor === "named");
  const words = readFileSync("api/src/anisotropy_api/safety_words.py", "utf8").match(/^WHICH_FACTOR = \(([\s\S]*?)\)\n/m)![1].match(/"([^"]*)"/g)!.map((part) => part.slice(1, -1)).join("");
  const plan = (question: string) => ({ id: 2, role: "plan", flow: { plan: { state: "question", question, steps: [] } } });
  assert.ok(phrases.length > 30 && planAsksFactor(plan(words)) && !planAsksFactor(plan("What is the adhesive's thickness?")), words);
  assert.ok(planAsksFactor({ id: 2, role: "request", request: { state: "question", question: words } }) && !planAsksFactor({ id: 2, role: "request", request: { state: "staged", question: null } }));
  for (const { message } of phrases) {
    const ask = `Try 4 to 12 mm at 150 N/mm, then solve it. ${message}`;
    assert.equal(saidFactor(settledAsk(ask, "2")!), 2, message);
    assert.equal(saidFactor(settledAsk(ask, "use a safety factor of two and a half")!), 2.5, message);
    assert.equal(saidFactor(settledAsk(ask, "no factor of safety")!), undefined, message);
    assert.equal(settledAsk(ask, "what is the peel stress?"), null);
    const talk = [{ id: 1, role: "user", text: ask }, plan(words), { id: 3, role: "user", text: "2" }], said = statedFactors("", messagesOf(talk));
    assert.ok(typeof said === "object" && said.counts === 2, message);
    const settled = settledAsk(ask, "2")!, own = statedFactors(settled, messagesOf(talk));
    assert.ok(typeof own === "object" && own.counts === 2 && own.others.length > 0, `${settled}: the others stay named`);
  }
});

test("a multiple of the load that is not read is asked for, and no load is judged with the factor alone", () => {
  for (const said of [["The factor of safety is 2.", "Is it strong enough at 1 or 2 times the load?"], ["Is it strong enough at 1 or 2 times the load with a factor of safety of 2?"]]) {
    const ask = readRepairAsk(said.at(-1)!);
    if (ask.route !== "repair-result" || !ask.unread) continue;
    const { found } = questionAnswered(said.at(-1)!, "number", SOLVED, said);
    assert.doesNotMatch([found.heading, ...found.lines].join(" "), /still elastic at|past its elastic limit at/, said.join(" "));
  }
});

test("a bare number after a factor of safety is asked about, and changes nothing until the person says yes", () => {
  const talk = ["The factor of safety is 2.", "What is the largest load?"];
  for (const [said, value] of [["make it 3", 3], ["and with 3?", 3], ["no, two and a half", 2.5], ["double it", null]] as const) assert.equal(factorUnsure(said, talk)?.value, value, said);
  for (const said of ["make it 2", "make it 3 mm", "make it 300", "What is the largest shear stress?"]) assert.equal(factorUnsure(said, talk), null, said);
  assert.equal(factorUnsure("make it 3", ["What is the largest load?"]), null);
  for (const [value, reply, said] of [[3, "yes", "a factor of safety of 3"], [3, "Yes, that's right.", "a factor of safety of 3"], [3, "no, 2.5", "a factor of safety of 2.5"], [3, "no", null], [3, "yes, and what is the peel stress?", null], [null, "2", "a factor of safety of 2"],
    [null, "none", "no factor of safety"], [null, "no factor of safety", "no factor of safety"], [null, "yes", null], [null, "use a safety factor of 1.5", "use a safety factor of 1.5"], [null, "make each step 15 mm", null], [null, "100 N/mm", null]] as const)
    assert.equal(factorReply(value, reply), said, reply);
  const asked = { id: 3, role: "assistant", said: { kind: "ask", heading: "Is 3 the factor of safety?", lines: [], data: { factor: 3 } } }, before = [{ id: 1, role: "user", text: talk[0] }, { id: 2, role: "user", text: "make it 3" }, asked];
  // until the person says, the 3 may be the factor: no load is judged with the 2 in silence
  assert.deepEqual(statedFactors("", messagesOf(before)), { others: [2, "named"], words: ["make it 3"], unread: true });
  for (const no of ["no", "No, a load.", "it's a size"]) {
    const messages = messagesOf([...before, { id: 4, role: "user", text: no }]);
    assert.deepEqual(statedFactors("", messages), { counts: 2, others: [] }, no);
    assert.deepEqual(statedFactors("", [...messages, "For the bond 3."]), { others: [2, "named"], words: ["For the bond 3"], unread: true }, no);
  }
  assert.deepEqual(statedFactors("", messagesOf([...before, { id: 4, role: "user", text: "What is the largest load?" }])), { others: [2, "named"], words: ["make it 3"], unread: true });
  assert.deepEqual(statedFactors("", messagesOf([...before, { id: 4, role: "user", text: "yes" }])), { counts: 3, others: [2] });
});

test("a short message with a number nothing reads, after a factor of safety, is asked about at once, and one that says a size is not", () => {
  const talk = ["Use a factor of safety of 2."];
  for (const said of ["For the bond 3.", "Double it for the bond.", "3 on the bond", "The client asked for 3 on this job.", "Multiply by 2.5 for the fitting."]) {
    const unsure = factorUnsure(said, talk);
    assert.deepEqual(unsure, { text: said.replace(/\.$/, ""), value: null, counts: 2 }, said);
    assert.equal(factorUnsure(said, []), null, said); // no factor counts, so there is none to change
  }
  for (const said of ["Make the step length 15", "Make the steps 15", "The overlap 12", "Double the load.", "Add 2 plies to the cover.", "Use 5 steps.", "The bondline is 0.2 mm.", "What does it carry with 3 on the bond?", "Is it elastic at 200?", "Set the load to 150 N/mm.",
    "It is IM7/8552.", "The adhesive's shear strength is 12", "Use a factor of safety of 3 on the bond."]) assert.equal(factorUnsure(said, talk), null, said);
});

test("the messages an answer goes by are the person's own, up to its entry and never after it", () => {
  const talk = [{ id: 1, role: "user", text: "The factor of safety is 2." }, { id: 2, role: "assistant", said: { kind: "help", heading: "", lines: [], data: {} } }, { id: 3, role: "user", text: "Which load?" }, { id: 4, role: "plan", flow: { answers: {} } }, { id: 5, role: "user", text: "Use a factor of safety of 3." }];
  assert.deepEqual(messagesOf(talk, 4), ["The factor of safety is 2.", "Which load?"]);
  assert.deepEqual(messagesOf(talk).length, 3);
  assert.deepEqual(messagesOf(talk, 9).length, 3);
});

test("a number that a change or a plan carried out took does not make a later question ask, and one only offered still does", () => {
  const left = (...entries: object[]) => { // what the page would ask about after a factor of safety of 2, and nothing shown holds the sign
    const messages = messagesOf([{ id: 1, role: "user", text: "Use a factor of safety of 2." }, ...entries.map((e, i) => ({ id: i + 2, ...e } as { id: number; role: string }))]);
    const { others, words = [] } = recordOf(statedFactors("", messages));
    assert.ok(!words.some((w) => w.includes("\u2063")) && !factorLine(statedFactors("", messages)).includes("\u2063"));
    return others.length ? words : null;
  };
  const user = (text: string) => ({ role: "user", text }), change = { action: "set", quantity: "step_length", value: 15 };
  const preview = (outcome?: string) => ({ role: "assistant", outcome, said: { kind: "preview", heading: "", lines: [], data: { change } } });
  const size = "Make the step length 15";
  assert.equal(left(user(size), preview("applied")), null);
  assert.equal(left(user(size), { role: "card", answers: [], change }), null);
  for (const outcome of [undefined, "dismissed", "undone"]) assert.deepEqual(left(user(size), preview(outcome)), [size]);
  assert.deepEqual(left(user(size), { role: "card", answers: [] }), [size]); // a card that follows no change
  // the number not taken still asks, and one said twice may be meant for two things
  assert.deepEqual(left(user(`${size}. The bond needs 3.`), preview("applied")), ["The bond needs 3"]);
  assert.equal(left(user(`${size}. For the bond 15.`), preview("applied"))?.length, 2);
  assert.ok(left(user("Make it 3 steps, and 3 for the bond."), { role: "card", answers: [], change: { action: "set_steps", count: 3 } }));
  // a plan takes what its steps state once it is approved, and never what a step only quotes
  const plan = (ask: string, stage: string, stated: object[]) => ({ role: "plan", flow: { stage, answers: {}, plan: { ask, state: "ready", steps: [{ n: 1, tool: "describe", state: "planned", quote: ask, change: { action: "describe", stated } },
    { n: 2, tool: "answer", state: "planned", quote: ask, change: { form: "number" } }] } } });
  const sizes = "The bondline is 0.2, and the damage is 25 across.", stated = [{ path: "adhesive.thickness", value: 0.2 }, { path: "damage.diameter", value: 25 }];
  assert.equal(left(user(sizes), plan(sizes, "approved", stated)), null);
  assert.ok(left(user(sizes), plan(sizes, "proposed", stated)));
  assert.equal(left(user("The bondline is 0.2."), { role: "ask", ask: "", text: "The damage?" }, user("25"), plan("The bondline is 0.2. 25", "approved", stated)), null);
  assert.deepEqual(left(user("The customer wants 3 on the bond, what is the load?"), plan("The customer wants 3 on the bond, what is the load?", "approved", [])), ["The customer wants 3 on the bond, what is the load"]);
  assert.ok(left(user("A couple of steps and 2.5 on the bond."), plan("A couple of steps and 2.5 on the bond.", "approved", [{ path: "steps.count", value: 2.5 }])));
});

test("a question that says no factor of safety is wanted is read as the question it is", () => {
  for (const words of ["with no factor of safety", "without a factor of safety", "without any safety factor"])
    assert.deepEqual(readRepairAsk(`At what load does the adhesive yield ${words}?`, "flush"), readRepairAsk("At what load does the adhesive yield?", "flush"), words);
});

/** What a person may have stated, and what the line must then say of each: the factor counted, the others by number, and those not read in their own words. */
const STATED: { talk: string[]; counts?: number; numbers?: string[]; quotes?: string[] }[] = [
  { talk: [] },
  { talk: ["The factor of safety is 2."], counts: 2 },
  { talk: ["The factor of safety is 1.5.", "The factor of safety is 2."], counts: 2, numbers: ["1.5"] },
  { talk: ["Use a factor of safety of 3 on the bond and 1.5 on the plies.", "The factor of safety is 2."], counts: 2, quotes: ["factor of safety of 3 on the bond and 1.5 on the plies"] },
  { talk: ["Take a knock-down of 0.8 for heat.", "The factor of safety is 1.25.", "The factor of safety is 2."], counts: 2, numbers: ["1.25"], quotes: ["knock-down of 0.8 for heat"] },
  { talk: ["Keep a margin of 20 % in hand."] , quotes: ["margin of 20 % in hand"] },
];
test("a line on the factor names the one counted, each stated and not counted, and ends by saying that no other is", () => {
  for (const { talk, counts, numbers = [], quotes = [] } of STATED) {
    const factor = statedFactors("", talk);
    for (const line of [factorLine(factor), factorLine(factor, "200 N/mm"), pickFactorLine(factor, "230 N/mm"), pickFactorLine(factor, "230 N/mm", 2), withFactorSaid(NOT_STRENGTH_SHORT, factor)]) {
      const engine = counts === undefined && /^The factor of safety of 2 is counted/.test(line);
      assert.ok(counts === undefined && !engine ? line.includes(NO_FACTOR) : /The factor of safety of 2 is /.test(line) && (line.endsWith(ONLY_ONE) || line.endsWith(NOR_ANY)), line);
      for (const said of numbers) assert.match(line, new RegExp(`factors? of safety of ${said.replace(".", "\\.")}[^.]* also stated (?:is|are) not in it`), line);
      for (const said of quotes) assert.ok(line.includes(`“${said}”`), `${said}: ${line}`);
      assert.doesNotMatch(line, /\b(?:every|all) factors?\b/i);
    }
  }
  const long = statedFactors("", [`Use a factor of safety of 2 on the bond and 1.5 on ${"the plies near the edge of the hole and ".repeat(9)}the rest.`]);
  assert.ok(typeof long === "object" && long.words![0].length <= 91 && long.words![0].endsWith("…"));
});

test("no answer, run, part or page's words give a load without the line on the factor", () => {
  const load = /\d (?:N\/mm)\b/, asked = ["What is the largest load it can carry?", "Is it strong enough?", "Is the adhesive still elastic?", "At what load does the adhesive yield?", "What gives first?", "When does the bond let go?",
    "What is the largest shear?", "Which ply fails first?", "Why does the bond let go there?", "Why does it carry that load?", "Why does the adhesive yield there?", "Give me the analysis."];
  const open: RepairHeld = { ...FOLLOWED, bond: { ...FOLLOWED.bond!, let_go: null, ended: "stalled" } };
  let given = 0;
  for (const { talk } of STATED) for (const held of [HAND, SOLVED, FOLLOWED, open, CARRIED, RANGED]) for (const question of asked) {
    const all = [...talk, question], { found } = questionAnswered(question, "number", held, all);
    if (!isCard(found)) { // the page's own words: a load in them has its line too, or the question of the factor stands in its place
      const text = [found.heading, ...found.lines].join(" ");
      if (/\bat \d[\d.,]* N\/mm|carr\w+ (?:at least )?\d/.test(text) && found.kind !== "ask") { given++; assert.ok(found.lines.some(saysFactor), `${question}: ${text}`); }
      continue;
    }
    const words = repairCardWords(found, held.report!, true), shown = [words.lead, words.second ?? "", ...words.rest];
    if (!shown.some((line) => load.test(line) || /^(?:Yes|No)\b/.test(line))) continue;
    given++;
    if (/^The largest shear stress/.test(words.lead) && !shown.slice(1).some((line) => load.test(line))) continue; // a stress alone
    assert.equal(shown.filter(saysFactor).length, 1, `${question}: ${shown.join(" | ")}`);
    const told = proseUnder(words, { lines: ["Because."], from: "Our pages" }); // why, in our pages' words: the load it leads with keeps its line
    assert.ok([told.lead, told.second ?? "", ...told.rest].some(saysFactor), `${question}: ${JSON.stringify(told)}`);
  }
  assert.ok(given > 150, String(given));
  const part = { key: "ply", title: "Ply 3", lines: ["Its stress is 40 MPa.", "In the solved slice it reaches a strength by Tsai-Wu at 460 N/mm, in matrix."], part: { region: 3 } } as Parameters<typeof subjectAnswer>[0];
  assert.deepEqual([undefined, 2].map((f) => subjectAnswer(part, f).lines.filter(saysFactor).length), [1, 1]);
  assert.equal(subjectAnswer({ ...part, lines: subjectAnswer(part, 2).lines }, 2).lines.filter(saysFactor).length, 1);
});

test("the page's source shows no words that end on the factor except through the function that names it", () => {
  const files = readdirSync("components/workspace").filter((f) => /^repair-.*\.tsx$/.test(f)).map((f) => `components/workspace/${f}`);
  assert.ok(files.length > 10);
  const carries = /\b(?:NOT_THE_STRENGTH|NOT_STRENGTH_SHORT|LET_GO_IS_NOT_THE_STRENGTH|CARRIES_IS_NOT_THE_STRENGTH|NO_FACTOR)\b|\b(?:words|runWords|bondSaid|followed|carried|slice|carriedLine|pliesWords\(\w+\))\.(?:card|short|limit|detail)\b/;
  // through it, handed to the run's own note, taken out because the card says it above, or the settled line of a sentence with no load
  const through = /withFactorSaid\(|beside\(|RunNote limit=|useRunFactor\(|\.replace\(` \$\{NO_FACTOR\}`, ""\)|limit\.split\(NO_FACTOR\)/;
  for (const file of files) readFileSync(file, "utf8").split("\n").forEach((line, i) => {
    if (/^\s*(?:import|\/?\*|\/\/)|^ {2}[\w, ]+\} from|^ {2}bondModelWords/.test(line)) return;
    if (carries.test(line)) assert.match(line, through, `${file}:${i + 1}: ${line.trim().slice(0, 200)}`);
  });
});

test("a second number beside the factor of safety is asked about before anything is previewed, and a change the message holds is said to wait", () => {
  const answered = (message: string, talk: string[] = [message]) => questionAnswered(message, "number", HAND, talk).found;
  for (const [message, quoted] of [["Use a factor of safety of 2, for the bond 3. Is it still elastic at 100 N/mm?", "for the bond 3"], ["Use a factor of safety of 2. For the bond three. Is it still elastic at 100 N/mm?", "For the bond three"],
    ["Use a factor of safety of 2. Actually our rule book says 3. Is it still elastic at 100 N/mm?", "Actually our rule book says 3"], ["Is it still elastic at 100 N/mm? Use a factor of safety of 2. Actually our rule book says 3.", "Actually our rule book says 3"]] as const) {
    const ask = readRepairAsk(message);
    assert.ok(ask.route === "repair-result" && ask.topic === "elastic" && ask.load?.value === 100, message);
    const found = answered(message);
    assert.ok(!isCard(found) && found.heading === WHICH_FACTOR && found.lines.some((l) => l.includes(`${quoted}”`)), message);
    const after = answered(message, [message, "a factor of safety of 2"]); // the reply settles it, and the load of the question is judged
    assert.ok(isCard(after) && /^Yes/.test(after.heading) && !after.lines.some((l) => l.startsWith("Not made yet")), `${message}: ${after.heading} | ${after.lines.join(" | ")}`);
  }
  for (const question of ["What is the largest load it can carry?", "Is it still elastic at 100 N/mm?", "Why does the bond peak at the end?", "When does the adhesive yield?"]) for (const change of ["Make each step 15 mm", "Add a step", "Set the load to 150 N/mm"]) {
    for (const message of [`Use a factor of safety of 2. The bond needs 3. ${change}. ${question}`, `${question} Use a factor of safety of 2. The bond needs 3. ${change}.`, `${change}. ${question} Use a factor of safety of 2, for the bond 3.`]) {
      const waits = `Not made yet: “${change}”. Send it as its own message.`;
      assert.notEqual(readRepairAsk(message).route, "repair-change", message);
      for (const found of [answered(message), answered(message, [message, "a factor of safety of 2"]), repairAnswer(readRepairAsk(message), HAND)]) {
        assert.ok(found.lines.includes(waits), `${message}: ${found.heading} ${found.lines.join(" | ")}`);
        if (isCard(found)) { const words = repairCardWords(found, HAND.report!, true); assert.ok([words.second, ...words.rest].includes(waits) && proseUnder(words, { lines: [] }).rest.concat(words.second ?? "").includes(waits), message); }
      }
    }
  }
  // a change with no question stays a preview, whose line on the factor names the number
  for (const message of ["Make each step 15 mm. Use a factor of safety of 2. The bond needs 3.", "Use 1.5 each for heat and for the fitting as a factor of safety. Set the load to 120 N/mm."]) {
    const ask = readRepairAsk(message);
    assert.ok(ask.route === "repair-change" && ask.change, message);
  }
  assert.match(withFactorSaid(`By hand. ${NO_FACTOR}`, statedFactors("", ["Make each step 15 mm. Use a factor of safety of 2. The bond needs 3."])), /“The bond needs 3”/);
});

test("a number before the factor's name, or past the end of a long sentence's quote, is quoted too, and the reply settles a sentence that reads as a sweep", () => {
  const quoted = (message: string) => recordOf(statedFactors("", [message])).words ?? [];
  assert.deepEqual(quoted("Is it still elastic at 100 N/mm times 3 with a factor of safety of 2?"), ["Is it still elastic at 100 N/mm times 3 with a factor of safety of 2"]);
  assert.deepEqual(quoted("Is it elastic with 3 on the bond and a factor of safety of 2?"), ["Is it elastic with 3 on the bond and a factor of safety of 2"]);
  assert.ok(quoted("Use a factor of safety of 2 because the customer has always asked for it on every panel of this kind that we have made here, and 3 for the bond.").some((w) => /3 for the bond$/.test(w)));
  const message = "Use a factor of safety of 2. The bond wants at least 3. Is it still elastic at 100 N/mm?";
  const asked = questionAnswered(message, "number", HAND, [message]).found, after = questionAnswered(message, "number", HAND, [message, "a factor of safety of 2"]).found;
  assert.ok(!isCard(asked) && asked.heading === WHICH_FACTOR && asked.lines.some((l) => l.includes("“The bond wants at least 3”")));
  assert.ok(isCard(after) && /^Yes, .* 200 N\/mm$/.test(after.heading), after.heading);
});

test("a multiple of the load a yes or no question asks at is read beside a factor of safety, and no load is judged with a factor that is not", () => {
  const found = (message: string, held = SOLVED) => questionAnswered(message, "number", held, [message]).found;
  for (const [message, heading] of [["Is it still elastic at 1.5 times 100 N/mm with a factor of safety of 2?", /^No, .* 300 N\/mm$/], ["Is it still elastic at half the load with a factor of safety of 2?", /^Yes, .* 100 N\/mm$/],
    ["Does the peel reach its strength at twice 300 N/mm with a factor of safety of 2?", /^Yes: .* 1,200 N\/mm$/]] as const) assert.match(found(message).heading, heading, message);
  for (const message of ["Is it still elastic at 100 N/mm times 3 with a factor of safety of 2?", "Is it still elastic at 100 N/mm times 3 for the bond with a factor of safety of 2?", "Does the peel reach its strength at 600 N/mm with a factor of safety of 2 and 3 for the bond?"]) for (const held of [HAND, SOLVED, CARRIED]) {
    const answer = found(message, held);
    if (answer.lines.length && !isCard(answer) && answer.kind === "none") continue; // nothing solved yet, and no load given
    assert.equal(answer.heading, WHICH_FACTOR, message);
  }
});

test("a statement beside a counted factor that nothing reads is quoted under the answer, wherever it stands", () => {
  const F = "Use a factor of safety of 2.", S = "Knock the bond down for heat.", Q = "Is the adhesive still elastic?";
  for (const talk of [[`${F} ${S} ${Q}`], [`${F}\n${S}\n${Q}`], [`${S} ${F} ${Q}`], [F, S, Q], [`Use a factor of safety of 2, knock the bond down for heat. ${Q}`]])
    assert.deepEqual(recordOf(statedFactors(talk.at(-1)!, talk)).beside?.map((s) => s.toLowerCase()), ["knock the bond down for heat"], talk.join(" / "));
  assert.match(factorLine(statedFactors(Q, [F, S, Q])), / Not read as a factor: “Knock the bond down for heat”\. Check your message for any other factor/);
  for (const plain of ["Keep that factor for all answers.", "Is it still elastic at 90 N/mm?", "Thanks.", "The bond line is 0.2 mm thick.", "Undo that change.", "Carry the repair until it fails.", "No other factor applies."])
    assert.equal(recordOf(statedFactors(Q, [F, plain, Q])).beside, undefined, plain);
  for (const said of ["Do it to ultimate.", "Give the glue less credit.", "Do not trust the glue fully.", "Should be lower when hot.", "Heat too.", "Keep 10 N/mm in hand.", "The glue is good for 30 MPa only.", "No trust in the glue.", "Run the bond lower."]) assert.equal(recordOf(statedFactors(Q, [F, said, Q])).beside?.length, 1, said);
});

test("a factor brought up as a question is asked about by its name, and a question of the factor itself is not", () => {
  const found = (question: string) => { const talk = ["Use a factor of safety of 1.5.", question]; return questionAnswered(question, "number", SOLVED, talk).found; };
  for (const words of ["What about the fitting factor?", "How about the knock-down for heat?", "And the fitting factor?", "What of the fitting factor?"]) {
    const said = found(`Is it still elastic? ${words}`);
    assert.ok(said.heading === WHICH_FACTOR && said.lines.some((line) => line.includes(words.replace(/^And |\?$/g, "").replace(/^.*?(?=fitting|knock)/, ""))), `${words}: ${said.heading} ${said.lines.join(" ")}`);
  }
  for (const words of ["What is the factor of safety?", "What about the bond?", "Which factor is that?"]) assert.match(found(`Is it still elastic? ${words}`).heading, /^Yes, by hand: .* 150 N\/mm$|^No/, words);
});
