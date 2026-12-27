// A repair that states a low and a high for a value nobody measured (ADR-0141 amendment 14): its fields, its file, and the low and the
// high load wherever the page and the chat say its load. The runs' numbers here are made up round a stored run.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { EXAMPLE_REPAIR, carriedData, givesOtherwise, orderWords, patchOffWords, pliesLine, pliesWords, rangeAt, rangeProblem, rangeWords, repairToml, repairVerdict, statedGroups, unrepairedWords,
  withLibraryMaterial, withRange, withTypedMaterial, withValue, type PliesRange, type PliesReport, type RangeRun, type RepairAnswer, type RepairPliesJob } from "../lib/repair";
import { readRepairAsk, repairAnswer, type RepairHeld } from "../lib/repair-chat";

const read = <T>(name: string): T => JSON.parse(readFileSync(new URL(`./fixtures/repair/${name}.json`, import.meta.url), "utf8"));
const JOB = read<RepairPliesJob>("example-plies"), ANSWER = read<RepairAnswer>("example-answer");
const ENERGY = "adhesive.shear_energy", NAME = "the adhesive's fracture energy in shear";
const STATED: PliesReport = { ...JOB.report!, unsettled: undefined, load: { ...JOB.report!.load, held: 1000, not_held: 1010 } };
const run = (which: RangeRun["which"], held: number, more: object = {}): RangeRun => ({ which, path: null, held, not_held: held + 10, ended: "closed", why: "held", gives: "unsettled", onset: 208,
  patch_off: null, of_mesh: false, middle_break: false, elements: 10, element_size: 1, seconds: 1, ...more }) as RangeRun;
const LOW = run("low", 700, { gives: "bond", onset: 80, patch_off: { load: 600, after: 590 } }), HIGH = run("high", 1100);
const RANGE: PliesRange = { values: [{ path: ENERGY, name: NAME, low: 3, stated: 5, high: 9, unit: "N/mm" }], runs: [LOW, HIGH],
  low: { held: 700, which: "low", path: null, open: false, of_mesh: false }, high: { held: 1100, which: "high", path: null, open: false, of_mesh: false }, moves: 0.4, missed: 0, decides: [ENERGY],
  patch_off: { load: 600, after: 590 }, onset: 80, middle_break: false };
const WIDE: PliesReport = { ...STATED, range: RANGE };
const CLOSE: PliesReport = { ...STATED, range: { ...RANGE, runs: [run("low", 990), HIGH], low: { ...RANGE.low!, held: 990 }, high: { ...RANGE.high!, held: 1005 }, moves: 0.015, decides: [], patch_off: null, onset: 208 } };
const UNWORKED: PliesReport = { ...STATED, range: { ...RANGE, runs: [{ which: "low", path: null, refused: "no time was left for it" }, HIGH], low: null, moves: null, decides: [], patch_off: null, onset: 208 } };
const FINER: PliesReport = { ...STATED, range: { ...RANGE, runs: [], low: null, high: null, moves: null, decides: [], patch_off: null, onset: null } };

test("a low and a high are kept under the value's whole path, written to the repair file as the engine reads it, and go with their value", () => {
  const typed = withRange(withValue(EXAMPLE_REPAIR, ENERGY, 5), ENERGY, [3, 9]);
  assert.deepEqual(typed.range, { [ENERGY]: [3, 9] });
  assert.deepEqual(rangeAt(typed, ENERGY), [3, 9]);
  assert.match(repairToml(typed), /\[range\]\n"adhesive\.shear_energy" = \[3, 9\]/);
  assert.equal("range" in withRange(typed, ENERGY, null), false);
  const rows = Object.fromEntries(statedGroups(typed).flatMap((g) => g.rows.map(([is, value]) => [`${g.title}: ${is}`, value])));
  assert.equal(rows["Adhesive: Fracture energy, shear"], "5 N/mm; low 3, high 9");
  assert.deepEqual([rangeProblem(3, 9, 5), rangeProblem(9, 3, 5), rangeProblem(0, 3, 2)], ["", "The low must be below the high.", "The low must be more than zero."]);
  assert.equal(rangeProblem(3, 9, 12), "The value must be between its low and its high.");
  assert.equal(rangeProblem(3, 9, undefined), "State the value itself too.");
  // a new material takes its own strengths' ranges with it, and leaves the adhesive's
  const strengths = withRange(withValue(withTypedMaterial(typed, "parent"), "parent.F1t", 2000), "parent.F1t", [1500, 2500]);
  assert.deepEqual(Object.keys(strengths.range as object), [ENERGY, "parent.F1t"]);
  assert.deepEqual(Object.keys(withLibraryMaterial(strengths, "parent", "example").range as object), [ENERGY]);
});

test("where the value decides the load, the heading, the card and the line give the low load to the high one and the low as the one to go by", () => {
  const words = pliesWords(WIDE);
  assert.equal(words.headline, "The slice carries 700 to 1,100 N/mm in this model");
  assert.equal(words.range, `With ${NAME} at its low value, 3 N/mm, it carries 700 N/mm, and at its high value, 9 N/mm, it carries 1,100 N/mm. The load rests on ${NAME}: until it is measured, go by the low load, 700 N/mm, the lowest of the runs made. Only the low and the high were carried: a value between them was not, and may hold less.`);
  assert.equal(words.card, `it carries 700 to 1,100 N/mm in this model. It rests on ${NAME}: until it is measured, go by the low load, 700 N/mm, the lowest of the runs made, with ${NAME} at its low, 3 N/mm. Not the repair's strength. No factor of safety is applied.`);
  assert.match(pliesLine({ ...JOB, report: WIDE }, false).text, /^The slice carries 700 to 1,100 N\/mm in this model\. It rests on .* go by the low load, 700 N\/mm, the lowest of the runs made, with .* at its low, 3 N\/mm\./);
  assert.match(words.bracket, /^With its values as stated, it holds 1,000 N\/mm and does not hold 1,010 N\/mm\.$/);
  assert.match(words.softens, /^With its values as stated, the first softening is at 208 N\/mm.* The earliest of the runs at the low and the high stated is at 80 N\/mm\.$/);
  assert.match(words.gives, new RegExp(`With ${NAME} at its low, the bond gives instead\\.$`));
  // a run at the low that does not settle it is said as that, where the stated one does
  const broken = { ...WIDE, at_held: { ...WIDE.at_held, plies: WIDE.at_held.plies.map((row) => ({ ...row, through: 5 })) }, range: { ...RANGE, runs: [run("low", 700), HIGH] } };
  assert.equal(givesOtherwise(broken), `With ${NAME} at its low, the run does not settle whether the bond or the plies give.`);
  assert.deepEqual(carriedData(WIDE), { held: 700, not_held: 710, high: 1100, onset: 80 });
  assert.match(unrepairedWords({ ...WIDE, unrepaired: { held: 1650, not_held: 1657, why: "held", ended: "closed", onset: { load: 1, what: "" }, fibres_break: null, share: 0.606 } }), /the repair, with its values as stated, carries 60\.6 % of it/);
  // either end only what its mesh gives, or cut by its time: said
  const coarse = pliesWords({ ...WIDE, range: { ...RANGE, low: { ...RANGE.low!, of_mesh: true }, high: { ...RANGE.high!, open: true } } });
  assert.equal(coarse.headline, "This mesh gives 700 to at least 1,100 N/mm in this model");
  assert.match(coarse.card, /One of these loads is what this mesh gives, not a settled value\. Not the repair's strength\. No factor of safety is applied\.$/);
});

const PEEL = "adhesive.peel_energy", PEEL_NAME = "the adhesive's fracture energy in peel";
const TWO_VALUES = [...RANGE.values, { path: PEEL, name: PEEL_NAME, low: 0.5, stated: 1, high: 2, unit: "N/mm" }];
const together = (held: number, energy: "low" | "high", peel: "low" | "high", more: object = {}) => run("together", held, { ends: { [ENERGY]: energy, [PEEL]: peel }, ...more });

test("two ranged values: the low load is of the ends found to hold less, said with each value's end, and the one that moves the load most is named", () => {
  const alone = [run("low", 800, { path: ENERGY }), run("high", 1050, { path: ENERGY }), run("low", 1020, { path: PEEL }), run("high", 900, { path: PEEL, gives: "bond" })];
  const range: PliesRange = { ...RANGE, values: TWO_VALUES, runs: [...alone, together(700, "low", "high"), together(1100, "high", "low")],
    low: { held: 700, which: "together", path: null, ends: { [ENERGY]: "low", [PEEL]: "high" }, open: false, of_mesh: false }, high: { ...RANGE.high!, which: "together" } };
  const report = { ...WIDE, range }, words = rangeWords(report);
  assert.ok(words.includes(`With ${NAME} at its low, 3 N/mm, and ${PEEL_NAME} at its high, 2 N/mm, it carries 700 N/mm. With ${NAME} at its high, 9 N/mm, and ${PEEL_NAME} at its low, 0.5 N/mm, it carries 1,100 N/mm.`), words);
  assert.match(words, new RegExp(`The load rests on ${NAME}: until it is measured, go by the low load, 700 N/mm, the lowest of the runs made\\. Only the lows and the highs were carried: values between them were not, and may hold less\\.`));
  assert.match(rangeWords({ ...WIDE, range: { ...range, decides: [] } }), /The load rests on the adhesive's fracture energy in shear and the adhesive's fracture energy in peel together: until they are measured, go by the low load/);
  assert.equal(carriedData(report).not_held, 710);
  assert.equal(givesOtherwise(report), `With ${PEEL_NAME} alone at its high, the bond gives instead.`);
  assert.equal(givesOtherwise({ ...WIDE, range: { ...range, runs: [together(700, "low", "high", { gives: "bond" })] } }), `With ${NAME} at its low, 3 N/mm, and ${PEEL_NAME} at its high, 2 N/mm, the bond gives instead.`);
  const missed = { ...range, runs: [...alone, { which: "together", path: null, ends: { [ENERGY]: "low", [PEEL]: "high" }, refused: "no time was left for it" } as RangeRun, together(1100, "high", "low")], low: null, moves: null, decides: [] };
  assert.match(rangeWords({ ...WIDE, range: missed }), /at its high, 2 N\/mm, it was not carried \(no time was left for it\)\..* no low load is given, and the repair may carry less\.$/);
});

test("a combination of the ends not known to hold the low load is said in the card, the line and the full words", () => {
  const alone = [run("low", 800, { path: ENERGY }), run("high", 1050, { path: ENERGY }), run("low", 1020, { path: PEEL }), run("high", 900, { path: PEEL })];
  const low = { held: 700, which: "together" as const, path: null, ends: { [ENERGY]: "low" as const, [PEEL]: "high" as const }, open: false, of_mesh: false };
  const range: PliesRange = { ...RANGE, values: TWO_VALUES, runs: [...alone, together(700, "low", "high"), together(1100, "high", "low")], low, high: { ...RANGE.high!, open: true }, missed: 2 };
  const said = "2 of the 4 combinations of the lows and the highs were not carried that far, and may hold less.", words = pliesWords({ ...WIDE, range });
  for (const text of [words.card, words.short, words.range, pliesLine({ ...JOB, report: { ...WIDE, range } }, false).text]) assert.ok(text.includes(said), text);
  assert.ok(words.card.includes(`the lowest of the runs made, with ${NAME} at its low, 3 N/mm, and ${PEEL_NAME} at its high, 2 N/mm. ${said}`), words.card);
  assert.ok(!pliesWords({ ...WIDE, range: { ...range, missed: 0 } }).card.includes("may hold less"));
  // the lowest with one value moved alone, or with none moved
  assert.match(pliesWords({ ...WIDE, range: { ...range, low: { ...low, which: "low", path: ENERGY, ends: { [ENERGY]: "low" } } } }).card, /with .* at its low, 3 N\/mm, the rest as stated\./);
  assert.match(pliesWords({ ...WIDE, range: { ...range, low: { ...low, which: "stated", ends: {} } } }).card, /the lowest of the runs made, with the values as stated\./);
  // loads near each other say nothing of a combination that was not carried: the stated load is given as that alone
  const near = pliesWords({ ...WIDE, range: { ...range, moves: 0.02, decides: [], high: { ...RANGE.high!, open: false } } });
  assert.equal(near.headline, "The slice carries 1,000 N/mm in this model, with its values as stated");
  assert.match(near.card, /Not every run of its low and high values was made, and it may carry less with them\./);
  assert.ok(near.range.includes(said) && !near.range.includes("not decide it"), near.range);
});

test("a low and a high of one material are not kept for another", () => {
  const typed = withRange(withValue(withTypedMaterial(EXAMPLE_REPAIR, "parent"), "parent.fibre_tension_energy", 90), "parent.fibre_tension_energy", [50, 120]);
  assert.ok("range" in typed);
  const first = withLibraryMaterial(typed, "parent", "one");
  assert.equal("range" in first, false);
  const again = withRange(withValue(first, "parent.fibre_tension_energy", 90), "parent.fibre_tension_energy", [50, 120]);
  assert.equal("range" in withLibraryMaterial(again, "parent", "two"), false);
});

test("where the value does not decide the load, or its low was not worked, the stated load stands and the words say which", () => {
  assert.equal(pliesWords(CLOSE).headline, "The slice carries 1,000 N/mm in this model");
  assert.match(pliesWords(CLOSE).range, /The highest load of these runs is 1\.5 % of the load above the lowest, so in them that value does not decide it\. Only the low and the high were carried: a value between them was not, and may hold less\.$/);
  for (const report of [UNWORKED, FINER]) {
    const words = pliesWords(report);
    assert.equal(words.headline, "The slice carries 1,000 N/mm in this model, with its values as stated");
    assert.match(words.card, /^with its values as stated, it carries 1,000 N\/mm .* Not every run of its low and high values was made, and it may carry less with them\. Not the repair's strength\. No factor of safety is applied\.$/);
    assert.match(words.short, /Not every run of its low and high values was made, and it may carry less with them\./);
  }
  assert.match(pliesWords(UNWORKED).range, /it was not carried \(no time was left for it\).* no low load is given, and the repair may carry less\.$/);
  assert.match(rangeWords(FINER), /this run did not carry them, so its load is of the value as stated alone\.$/);
  assert.match(rangeWords({ ...STATED, typical: ["FM 300"] }), /typical ones published for FM 300, not measured on this repair: state a low and a high/);
  assert.equal(rangeWords(STATED), "");
});

test("the patch is never said to start coming off later than the earliest run has it", () => {
  assert.equal(patchOffWords(WIDE), "The earliest the patch starts to come off, over the low and the high stated, is between 590 and 600 N/mm. With its values as stated, the bond does not part by the largest load held.");
  assert.ok(orderWords(WIDE).includes(patchOffWords(WIDE)));
  const parts = { load: 900, after: 880, plies: "whole" as const, sets: true };
  assert.match(patchOffWords({ ...WIDE, patch_off: parts }), /^The earliest .* is between 590 and 600 N\/mm\. With its values as stated, it starts to come off between 880 and 900 N\/mm,/);
  assert.match(patchOffWords({ ...WIDE, patch_off: { ...parts, load: 600, after: 590 } }), /^With its values as stated, the patch starts to come off between 590 and 600 N\/mm,/);
  assert.match(patchOffWords({ ...STATED, patch_off: parts }), /^The patch starts to come off between 880 and 900 N\/mm,/);
  // little as the load moves, an earlier parting is said
  assert.match(patchOffWords({ ...CLOSE, range: { ...CLOSE.range!, patch_off: { load: 600, after: null } }, patch_off: parts }), /^The earliest .* is at 600 N\/mm\./);
});

test("the card's verdict is judged by the earliest first softening of every run, and is elastic with its values as stated until the low is worked", () => {
  const verdict = (plies: PliesReport) => repairVerdict(ANSWER.report, { plies }), line = (v: ReturnType<typeof verdict>) => `${v.lead} ${v.text}${v.value}${v.after}`;
  assert.equal(line(verdict(STATED)), "Elastic at 100 N/mm. The bond starts to soften first, at 208 N/mm.");
  assert.equal(line(verdict(WIDE)), "Past its first limit at 100 N/mm. Over the low and the high stated, the earliest it starts to soften is at 80 N/mm.");
  assert.equal(verdict(WIDE).tone, "past");
  const early = { ...WIDE, range: { ...RANGE, onset: 150, runs: [run("low", 700, { onset: 150 }), HIGH] } };
  assert.deepEqual([verdict(early).lead, verdict(early).tone, verdict(early).value], ["Elastic at 100 N/mm.", "holds", "150 N/mm"]);
  const noLoad = { ...WIDE, range: { ...RANGE, onset: 208, runs: [run("low", 700, { onset: null }), HIGH] } }; // a break whose load is not known
  for (const plies of [UNWORKED, FINER, noLoad]) {
    assert.deepEqual([verdict(plies).lead, verdict(plies).tone], ["Elastic at 100 N/mm with its values as stated.", "none"]);
    assert.match(verdict(plies).after, /With the low and the high stated it may be sooner\./);
  }
  // before the repair is carried: a strength's range moves the first limit, a fracture energy's does not
  const by = (path: string) => repairVerdict(ANSWER.report, { repair: withRange(EXAMPLE_REPAIR, path, [1, 90]) });
  assert.deepEqual([by("adhesive.shear_strength").lead, by("adhesive.shear_strength").tone], ["The adhesive is elastic at 100 N/mm with its values as stated.", "none"]);
  assert.equal(by(ENERGY).tone, "holds");
  // the other of a repair's two runs softens sooner (ADR-0200 amendment 2)
  assert.equal(verdict({ ...STATED, onset: { ...STATED.onset, beside: { load: 90, what: "the bond", plies: "whole" } } }).tone, "past");
});

test("the chat gives the low load to the high one wherever it gives the load", () => {
  const held: RepairHeld = { repair: ANSWER.repair, report: ANSWER.report, slice: null, sliceStale: false, needs: [], plies: WIDE, pliesNeeds: [] };
  const say = (question: string, plies = WIDE) => repairAnswer(readRepairAsk(question, "flush"), { ...held, plies });
  const load = say("what load can the repair carry before it fails?");
  assert.equal(load.heading, "The slice carries 700 to 1,100 N/mm in this model");
  assert.match(load.lines[0], /go by the low load, 700 N\/mm, the lowest of the runs made\. Only the low and the high were carried/);
  assert.equal(load.data.held, 700);
  const which = say("does the bond fail before the plies?");
  assert.equal(which.heading, "This run does not settle which gives first");
  assert.match(which.lines[0], /the bond gives instead\.$/);
  // the stated run's fibres are broken through, so its plies give, and at the low the bond does: which comes first rests on the value
  const broken = { ...WIDE, at_held: { ...WIDE.at_held, plies: WIDE.at_held.plies.map((row) => ({ ...row, through: 5 })) } };
  assert.equal(say("does the bond fail before the plies?", broken).heading, "Which gives first rests on values not measured");
  assert.equal(givesOtherwise(CLOSE), "");
  assert.doesNotMatch(say("does the bond fail before the plies?", CLOSE).heading, /rests on/);
  const failed = say("what had failed at that load?");
  assert.match(JSON.stringify([failed.heading, failed.lines]), /700 to 1,100 N\/mm/);
  const all = [load, which, failed, say("where does it fail first and in which ply?"), say("is this repair strong enough?"), say("analyse it")];
  for (const answer of all) {
    const text = [answer.heading, ...answer.lines].join(" ");
    for (const at of text.matchAll(/1,000 N\/mm/g)) assert.match(text.slice(Math.max(0, at.index - 90), at.index + 60), /values as stated/, text);
  }
});

test("a range warns wherever its loads are given, whichever of its runs breaks over the middle of the hole", () => {
  const warned = "The low and the high load may be too high, by about 16 % in the worst case found so far and possibly by more", alone = "This load may be too high", elsewhere = "With one of its low or high values the repair breaks over the middle of the hole";
  const breaks = (report: PliesReport, own: boolean): PliesReport => ({ ...report, load: { ...report.load, middle_break: own, whole_slice: undefined }, at_held: { ...report.at_held, plies: [] }, unsettled: undefined, range: { ...report.range!, middle_break: true } });
  const count = (text: string, part: string) => text.split(part).length - 1;
  for (const own of [true, false]) {
    const wide = pliesWords(breaks(WIDE, own)); // the value decides: both loads are given, and the warning is of both
    for (const text of [wide.range, wide.short, wide.card]) assert.deepEqual([count(text, warned), count(text, elsewhere)], [1, 0]);
    for (const report of [CLOSE, UNWORKED]) { // the stated load stands alone: its own warning, or that another run breaks there
      const words = pliesWords(breaks(report, own));
      assert.equal(count(words.range, warned), 1);
      assert.doesNotMatch(words.range, /not decide it/);
      assert.match(words.headline, /with its values as stated/);
      for (const text of [words.short, words.card]) assert.deepEqual([count(text, alone), count(text, elsewhere)], own ? [1, 0] : [0, 1]);
      const figures = [words.range, words.short, words.card, words.headline].join(" ").match(/may be too high, by [^:,]+/g) ?? [];
      assert.deepEqual([...new Set(figures)], ["may be too high, by about 16 % in the worst case found so far and possibly by more"]); // one worst case, whoever says it
    }
  }
  // a range stored before the whole slice was carried (amendment 16), one of whose runs breaks across its fibres away from the middle: it said nothing, and may read high
  const old = (report: PliesReport, more: object): PliesReport => { const { whole_slice: _, ...load } = report.load;
    return { ...report, load: { ...load, middle_break: false }, unsettled: { ...report.unsettled!, break_set: false }, at_held: { ...report.at_held, plies: report.at_held.plies.filter((row) => row.crack === "matrix") },
      range: { ...report.range!, runs: [{ ...(report.range!.runs[1] as object), ...more } as RangeRun, ...report.range!.runs.slice(0, 1)] } }; };
  const across = "at least one of these runs breaks across its fibres", less = "With one of its low or high values the repair breaks across its fibres";
  const broke = pliesWords(old(WIDE, { gives: "plies", of_mesh: true }));
  for (const text of [broke.range, broke.short, broke.card]) assert.deepEqual([count(text, warned), count(text, across)], [1, 1], text);
  for (const report of [CLOSE, UNWORKED]) for (const text of [pliesWords(old(report, { gives: "plies", of_mesh: true })).short, pliesWords(old(report, { gives: "plies", of_mesh: true })).card]) assert.equal(count(text, less), 1, text);
  for (const quiet of [{ gives: "bond", of_mesh: true }, { gives: "plies", of_mesh: false }]) assert.doesNotMatch(JSON.stringify(pliesWords(old(WIDE, quiet))), /too high/);
  for (const report of [WIDE, CLOSE, UNWORKED]) {
    const words = pliesWords({ ...report, load: { ...report.load, middle_break: false } });
    assert.doesNotMatch(Object.values(words).flat().join(" "), /middle of the hole/);
  }
});
