import { test } from "node:test";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { answeredAsk, asksOf, asksWhy, boltBars, boltedAnswers, boltedCompareView, boltedDesignView, boltedGraph, boltedImproveCheck, boltedNext, boltedSaid, boltedSizeView, boltedTitle, boltedValues, factorOpen, keptStrengths, keptUncounted, keptBolted, matrixTables, modeBars, mostLoaded, PATCH_NOT_TESTED, rowsTable, ruleRows, takenAcross, type BoltedAsks, type BoltedTable, type BoltedCompared, type BoltedDesign, type BoltedReport, type BoltedHoles, type BoltedSize, FACTOR_MISSED, boltedMethod, TAKEN_FOR_GRANTED } from "../lib/bolted";
import { improveView } from "../lib/improve";
import { shown, unitText } from "../lib/repair";
import { readBolted, readJoint, readRepair, routeStart } from "../lib/work-intent";
import { routeWorkspace } from "../lib/draft";
import { routeCadAsk } from "../lib/cad-chat";
import { bannedIn } from "../lib/studio-copy";
import { readBoltedApproval, readPlanOutput } from "../lib/studio-api";

/** What stands in every yes (ADR-0236 amendment 14), for one row. */
/** What a yes stands on: the width with its bolts first (amendment 14), then what every answer takes for granted. */
const onlyIf = (each: number) => ` if each ${each} mm of the width has 1 bolt, its strengths are the ones named here, the row is straight, the bolts' plain shank is sheared, the holes are round and close and the load is steady`;
const ONLY_IF = onlyIf(50);

// ADR-0236: a bolted joint's answer in words, bars and rows, from the engine's own reports (api/tests/test_bolted_planner.py writes them)
const fixture = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/planner/bolted-${name}.json`, import.meta.url), "utf-8"));
const approved = (name: string) => readBoltedApproval(fixture(name).approved);
const ROW = approved("row"), ROWS = approved("rows"), PATCH = approved("patch"), HALF = approved("half"), DESIGN = approved("design"), ENDS = approved("ends"), HOLES = approved("holes"), FORCE = approved("force"), MISSING = approved("missing");
const ALL: BoltedAsks[] = ["failure", "modes", "bolts", "stress", "rules", "movement", "outside", "whole"];

test("a plan and its answer are read as the API writes them, and an answer with a value missing holds no report", () => {
  assert.equal(readPlanOutput(fixture("row").proposed).kind, "bolted");
  assert.equal(ROW.report!.kind, "joint");
  assert.equal(MISSING.report, null);
  assert.equal(MISSING.missing.length, 1);
  assert.match(MISSING.question!, /\?$/);
  assert.throws(() => readBoltedApproval({ ...fixture("row").approved, report: { rows: [] } }));
  assert.throws(() => readBoltedApproval({ ...fixture("row").approved, bolted: null }));
});

test("the failure load leads with the engine's own first failure, and what comes next is under it", () => {
  const report = ROW.report!, said = boltedSaid("failure", report, ROW.bolted), first = report.failure!;
  assert.ok(first.load <= Math.min(...report.checks.map((c) => c.load)) + 1e-9);
  assert.match(said.lead, new RegExp(`^The joint fails at [\\d,.]+ N/mm, by ${first.words}$`));
  assert.match(said.rest[0], /^Next is .+ at [\d,.]+ N\/mm\.$/);
  if (first.mode === "net_section") assert.ok(said.rest.some((l) => l.includes("the real load is higher")), "a metal's elastic concentration is said beside the number");
});

test("the most loaded bolts lead, with the half-joint method second and named so", () => {
  const report = ROWS.report!, said = boltedSaid("bolts", report, ROWS.bolted), most = mostLoaded(report);
  assert.deepEqual(most, [1, 4], "an even joint carries most at both ends");
  assert.match(said.lead, /^Rows 1 and 4 carry the most: [\d,.]+ lb on each bolt at 3,?000 lb\/in$/);
  assert.match(said.rest[0], /^On half of the joint that is [\d,.]+ lb\.$/); // half a symmetric joint is how a hand calculation often works it
  assert.match(said.rest[1], /^The half-joint method gives rows 1 and 4 the most: [\d,.]+ lb on each bolt\.$/);
  const { bars, unit, other } = boltBars(report);
  assert.equal(unit, "lb");
  assert.equal(other, "The half-joint method");
  assert.deepEqual(bars.map((b) => b.strong), [true, false, false, true]);
  assert.deepEqual(bars.map((b) => b.value), report.rows.map((r) => r.bolt_load));
});

test("a patch always says that no published test of a bolted patch stands behind it", () => {
  for (const asks of ["failure", "modes", "bolts", "movement", "whole"] as const) assert.ok(boltedSaid(asks, PATCH.report!, PATCH.bolted).rest.includes(PATCH_NOT_TESTED), asks);
  const rules = boltedSaid("rules", PATCH.report!, PATCH.bolted), rows = ruleRows(PATCH.report!);
  assert.equal(rows.length, PATCH.report!.rules.length);
  assert.match(rules.lead, PATCH.report!.rules.some((r) => r.meets === false) ? /^The layout misses/ : /^The layout meets/);
});

test("with no strength stated no failure load is said, and what it needs is", () => {
  const said = boltedSaid("failure", ROWS.report!, ROWS.bolted);
  assert.equal(said.lead, "A failure load needs a strength");
  assert.match(said.second!, /^State /);
  assert.equal(boltedGraph("failure", ROWS.report!), "bolts");
  assert.equal(boltedGraph("failure", ROW.report!), "modes");
  assert.equal(boltedGraph("outside", ROWS.report!), null);
});

test("the bars, the rows and the values hold the engine's numbers, and no word a user should not see", () => {
  const bars = modeBars(ROW.report!);
  assert.deepEqual(bars.map((b) => b.load), [...bars.map((b) => b.load)].sort((a, b) => a - b));
  assert.equal(bars[0].strong, true);
  for (const { report, bolted } of [ROW, ROWS, PATCH, HALF, DESIGN]) {
    const table = rowsTable(report!);
    assert.ok(table.rows.every((r) => r.cells.length === table.head.length));
    assert.equal(table.rows.length, report!.rows.length);
    const values = boltedValues(bolted, report!);
    assert.ok(values.some((v) => v.is === "Bolts: diameter"));
    const all = [...ALL.flatMap((a) => { const s = boltedSaid(a, report!, bolted); assert.ok(s.lead); return [s.lead, s.second ?? "", ...s.rest]; }), ...values.map((v) => `${v.is} ${v.value}`), ...table.head, ...ruleRows(report!).flat(), ...report!.assumptions, ...report!.not_checked, boltedTitle(report!)];
    for (const line of all) { assert.deepEqual(bannedIn(line), [], line); assert.doesNotMatch(line, /undefined|NaN|null|\bclass\b/i, line); }
  }
});

test("values compared are put side by side, the best leading, and one refused keeps its reason", () => {
  const report = ROW.report!, failure = (load: number) => ({ ...report.failure!, load });
  const view = boltedCompareView({ path: "bolt.diameter", unit: "mm", rows: [{ value: 6, failure: failure(400), shares: [1], highest_bolt: 1, rules_missed: ["edge distance"] },
    { value: 10, failure: failure(700), shares: [1], highest_bolt: 1, rules_missed: [] }, { value: 8, failure: failure(500), shares: [1], highest_bolt: 1, rules_missed: [] }, { value: 40, refused: "The holes meet." }] }, report)!;
  assert.equal(view.lead, "10 mm carries the most: it fails at 700 N/mm");
  assert.equal(view.second, "The least is 400 N/mm, at 6 mm.");
  assert.deepEqual(view.graph!.series[0].points.map((p) => p.x), [6, 8, 10]);
  assert.deepEqual(view.rest, [FACTOR_MISSED, "At 6 mm a design rule is missed: edge distance."]);
  assert.ok(view.table.rows.some((r) => r.cells.includes("The holes meet.")));
  assert.equal(boltedCompareView({ path: "bolt.diameter", refused: "No." }, report), null);
});

test("an answer to a value asked for goes with the sentence it completes", () => {
  assert.equal(answeredAsk("A plate with one row of bolts. What load does it fail at?", ["the spacing of the bolts"], "36 mm"), "A plate with one row of bolts. What load does it fail at? The spacing of the bolts: 36 mm");
  assert.equal(answeredAsk("A plate with one row of bolts", ["the spacing"], "they are spaced 36 mm"), "A plate with one row of bolts. they are spaced 36 mm");
  assert.equal(answeredAsk("One row.", ["the spacing", "the end"], "36 and 20 mm"), "One row. 36 and 20 mm");
  assert.equal(asksOf("bolts"), "bolts");
  assert.equal(asksOf("other"), "whole");
  assert.deepEqual(keptBolted(null), {});
  assert.deepEqual(keptBolted({ bolted: { units: "US" } }), { units: "US" });
});

test("what is offered next is not what was just asked, and a why goes to our own pages", () => {
  assert.ok(boltedNext(ROWS.report!, ["bolts"]).every((c) => c.asks !== "bolts"));
  assert.ok(boltedNext(ROW.report!, ["failure"]).some((c) => c.asks === "modes"));
  for (const why of ["Why do the end bolts carry the most?", "what is bypass load?", "explain the half-joint method",
    "How would I lower the load on the outer bolts?", "what could I do to reduce the bearing stress?", "how do you spread the load more evenly?"]) assert.equal(asksWhy(why), true, why);
  for (const not of ["what is the bearing stress in the plate at row 2?", "What load does it fail at?", "why not 4 rows?", "make the bolts bigger", "How much load can it carry?", "how do the bolts share the load here?", "how would 10 mm bolts lower the load?"]) assert.equal(asksWhy(not), false, not);
});

test("a bolted joint's or patch's words open its page, and a part's bolts do not", () => {
  for (const text of ["Bolted joint", "Set up a bolted joint", "a riveted lap joint in 2024", "a bolted patch repair over a 25 mm hole", "Two 4 mm straps clamp a 7 mm plate with one row of 8 mm bolts",
    "A 2.5 mm skin has a hole covered by a patch bolted on, two rows of 5 mm bolts each side", "Four fasteners in a row, how much does each fastener carry? 6 mm plate, 300 N/mm",
    "a mechanically fastened double-lap joint", "a patch riveted over a hole in the skin", "bolted composite wing-skin splice"]) {
    assert.deepEqual(routeStart(text), { route: "set-up", kind: "bolted" }, text);
    assert.equal(readRepair(text), null, text);
    assert.equal(readJoint(text), null, text);
  }
  for (const text of ["How do bolts share the load?", "What is a bolted joint?", "how does bolt bearing work?"]) { assert.equal(readBolted(text), "about", text); assert.equal(routeStart(text).route, "general", text); }
  for (const text of ["a bracket with four bolt holes", "a wing skin riveted to the spar", "a bonded patch repair over a bolt hole", "an open-hole coupon", "a stepped-lap bonded joint", "a flange with 8 bolts", "", "a pipe with an 80 mm bolt circle"]) assert.equal(readBolted(text), null, text);
  assert.deepEqual(routeWorkspace("a bolted joint: 6 mm plate, one row of 8 mm bolts, 40 mm apart", { modelReads: true, plates: true }), { route: "workspace-open", target: "fea" });
  assert.deepEqual(routeCadAsk("a bolted joint with two rows of bolts", null, { blank: true, pending: false, plates: true }), { route: "cad-section", target: "bolted" });
});

test("two asks that lead with the same words are one answer, and a load on a double-shear joint is said on half of it too", () => {
  const report = ROW.report!, both = boltedAnswers(["failure", "modes"], report, ROW.bolted);
  assert.equal(both.length, 1);
  assert.equal(both[0].lead, boltedSaid("modes", report, ROW.bolted).lead);
  assert.equal(boltedAnswers(["bolts", "movement"], ROWS.report!, ROWS.bolted).length, 2);
  const halved = { ...report, failure: { ...report.failure!, on_half: report.failure!.load / 2 } };
  const said = boltedSaid("failure", halved, ROW.bolted), lines = [said.second, ...said.rest].filter((l) => l?.startsWith("On half of the joint that is "));
  assert.equal(lines.length, 1);
});

test("a stress asked for is said in both plates, and a movement asked for is in every row", () => {
  const said = boltedSaid("stress", ROWS.report!, ROWS.bolted);
  assert.ok(said.rest.some((l) => /^In .+ it is at most [\d,.]+ ksi\.$/.test(l)), said.rest.join(" | "));
  const table = rowsTable(ROWS.report!);
  assert.equal(table.head.filter((h) => h.includes("moves (")).length, 2);
  assert.ok(table.rows.every((r) => r.cells.length === table.head.length));
});

test("a bolted joint told by its bolts and one size opens its page; a question about bolts does not", () => {
  assert.deepEqual(routeStart("I have a bolted patch over a 60 mm hole in a skin, one plate held by 24 blind fasteners. How much load can it carry?"), { route: "set-up", kind: "bolted" });
  assert.equal(routeStart("How do four bolts share the load in a bolted joint?").route, "general");
});

test("a joint whose loads are counted on half is answered on half of it, its matrix written out with the point it is held at", () => {
  const report = HALF.report!, bolts = boltedSaid("bolts", report, HALF.bolted), tables = matrixTables(report)!;
  assert.match(bolts.lead, /^Row 3 carries the most: [\d,.]+ N on each bolt at [\d,.]+ N\/mm on half of the joint$/);
  assert.ok(!bolts.rest.some((l) => l.startsWith("On half")), "the load is on half already");
  assert.equal(boltedGraph("movement", report), null);
  assert.equal(tables.matrix.rows.length, 5);
  assert.ok(tables.matrix.rows.every((r) => r.cells.length === 6 && tables.matrix.head.length === 6));
  assert.deepEqual(tables.matrix.head.slice(1, 3), ["Cover plates 1", "Middle plate 2"]);
  assert.match(tables.note, /^N\/mm on half of the joint, the middle plate at row 1 held$/);
  assert.equal(tables.moves!.rows.length, 5);
  assert.equal(matrixTables(ROW.report!), null, "one row has no bars between its rows");
});

test("what would help leads with the change that helps most and keeps the design rules, every trial in its table", () => {
  const found = Object.values(HALF.compared)[0];
  assert.ok(found.kind === "improve");
  const view = improveView(found), top = found.rows[0];
  assert.match(view.lead, /^4 rows in place of 3 helps most: the most loaded bolt carries [\d,.]+ N on half of the joint, not [\d,.]+ N$/);
  assert.equal(top.best!.rules_missed!.length, 0);
  assert.ok(view.rest.some((l) => l.startsWith("What makes a strong difference: ")) && view.rest.some((l) => l.startsWith("What makes next to none: ")));
  assert.equal(view.table.rows.length, found.rows.reduce((n, r) => n + r.options.length, 0));
  assert.equal(view.table.rows.filter((r) => r.own).length, 1);
  assert.ok(view.bars.every((b) => b.low <= found.present && b.high >= found.present));
  for (const line of [view.lead, view.second!, ...view.rest, ...view.table.rows.flatMap((r) => r.cells)]) { assert.deepEqual(bannedIn(line), [], line); assert.doesNotMatch(line, /undefined|NaN|null/, line); }
  const none = improveView({ ...found, rows: found.rows.map((r) => ({ ...r, best: null, gain: 0 })) });
  assert.equal(none.lead, "No one change lowers the load on the most loaded bolt by itself");
});

test("a layout left open is answered with the one chosen, the rules it keeps and the best of each choice", () => {
  const design = Object.values(DESIGN.compared)[0];
  assert.ok(design.kind === "design");
  const view = boltedDesignView(design, DESIGN.report!);
  assert.match(view.lead, /^Use a [\d.]+ mm patch of .+ with \d rows? of \d bolts on each side of the hole: it fails at [\d,.]+ N\/mm$/);
  assert.ok(view.rest.some((l) => l.startsWith("By the design rules: ")));
  assert.equal(view.table.rows.length, 4);
  assert.equal(view.table.rows.filter((r) => r.own).length, 1);
  assert.match(boltedDesignView({ ...design, need: { load: 1e4, met: false, any: false } }, DESIGN.report!).rest[1], /^That is below the 10,000 N\/mm you asked for, with no factor of safety applied: nothing on offer carries it\.$/);
  for (const line of [view.lead, view.second!, ...view.rest]) assert.deepEqual(bannedIn(line), [], line);
});

test("a metal's bearing taken from its tension strength is said beside the load it decides", () => {
  const report = { ...ROW.report!, bearing_taken: [ROW.report!.names.inner], failure: { ...ROW.report!.failure!, mode: "bearing" as const, member: "inner" as const } };
  assert.ok(boltedSaid("failure", report, ROW.bolted).rest.some((l) => l.startsWith("No bearing strength was stated for ")));
  assert.ok(!boltedSaid("failure", ROW.report!, ROW.bolted).rest.some((l) => l.startsWith("No bearing strength")));
});

test("with a joint that stands, what would help is worked on it and not looked up", () => {
  assert.equal(asksWhy("How would I lower the load on the outer bolts?"), true);
  assert.equal(asksWhy("How would I lower the load on the outer bolts?", true), false);
  assert.equal(asksWhy("Why do the end bolts carry the most?", true), true);
});

// ADR-0236 amendment 3: only what the answer turns on is asked for, and each answer leads with what its question names
const LOADS = approved("loads");
test("one plate alone with its bolt loads given is answered row by row, with no drawing of a plate nobody gave", () => {
  const report = LOADS.report!, asked = readPlanOutput(fixture("loads").proposed).steps.filter((s) => s.tool === "answer").map((s) => (s.change as { question?: string }).question ?? s.quote ?? "");
  assert.equal(report.drawing, null);
  const [stress, margin] = boltedAnswers(["stress", "failure"], report, LOADS.bolted, ["What are the bearing stress and the load left in the skin at each row?", "What is the margin of safety?"]);
  assert.match(stress.lead, /^The largest bearing stress is 187\.8 MPa, in the plate at row 1$/);
  assert.equal(stress.rest.filter((l) => /^Row \d: bearing [\d.]+ MPa, .*N\/mm in the plate\.$/.test(l)).length, 3);
  assert.match(margin.lead, /^The margin of safety is at most 1\.45 at your 343\.8 N\/mm with no factor of safety applied if each 32 mm of the width has 1 bolt in each row, its strengths are the ones named here, the rows are straight, .*steady$/);
  assert.match(boltedTitle(report), /3 rows of bolts$/);
  assert.equal(asked.length, 2);
});

test("a failure load with shear-out not checked is only the most the joint can carry, and says when it is lower (ADR-0236 amendment 5)", () => {
  const report = ENDS.report!, failure = report.failure!, said = boltedSaid("failure", report, ENDS.bolted), all = (s: { lead: string; second: string | null; rest: string[] }) => [s.lead, s.second ?? "", ...s.rest].join("\n");
  assert.match(said.lead, /^The joint fails at no more than [\d,.]+ N\/mm, by /);
  assert.equal(said.second, "It may fail at less: shear-out behind the holes of both plates is not checked, and the holes are only 1.3 D from the plate's end (at least 2 D).");
  assert.match(said.rest[0], /^It fails at less if the shear strength of the plate the load comes in through is under [\d,.]+ MPa\.$/);
  assert.equal(said.rest[1], "State the shear strength of the plate the load comes in through for the real load.");
  assert.doesNotMatch(all(said), /real load is higher/);
  // a yes is never given on what is not checked, and a no always is
  const loaded = (load: number): BoltedReport => ({ ...report, at: { load, what: "applied" }, failure: { ...failure, margin: failure.load / load - 1 }, unchecked: report.unchecked!.map((u) => ({ ...u, needed: 100 })) });
  const holds = boltedSaid("failure", loaded(failure.load / 2), ENDS.bolted, "Does it hold?"), breaks = boltedSaid("failure", loaded(failure.load / 2), ENDS.bolted, "Will it fail?"), margin = boltedSaid("failure", loaded(failure.load / 2), ENDS.bolted, "What is the margin of safety?");
  assert.match(holds.lead, /^What is checked carries your [\d,.]+ N\/mm with no factor of safety applied if each 50 mm of the width has 1 bolt, its strengths are the ones named here, the row is straight, .*, but not everything is checked$/);
  assert.equal(breaks.lead, holds.lead);
  assert.ok(holds.rest.includes("It carries your load with no factor of safety applied only if each 50 mm of the width has 1 bolt, its strengths are the ones named here and the shear strength of the plate the load comes in through is at least 100 MPa."));
  assert.match(margin.lead, /^The margin of safety is at most 1 at your /);
  assert.match(boltedSaid("failure", loaded(failure.load * 2), ENDS.bolted, "Does it hold?").lead, /^No, it fails before your /);
  // with a layout that keeps shear-out from coming first the load stands, and what was not checked is said all the same
  const kept = { ...report, at_most: false, asks: [], unchecked: report.unchecked!.map((u) => ({ ...u, kept: true, below: 40 })) }, stands = boltedSaid("failure", kept, ENDS.bolted);
  assert.match(stands.lead, /^The joint fails at [\d,.]+ N\/mm, by /);
  assert.ok(stands.rest.includes("Shear-out behind the holes is not checked. It comes first only if the shear strength of both plates is under 40 MPa."));
  for (const asks of ["failure", "modes", "whole"] as const) assert.match(all(boltedSaid(asks, report, ENDS.bolted)), /no more than[^]*shear-out behind the holes[^]*not checked/, asks);
  for (const line of all(said).split("\n")) assert.deepEqual(bannedIn(line), [], line);
  assert.equal(report.drawing!.end, 13);
  assert.equal(report.drawing!.outer_end, 38);
});

test("a factor of safety is part of the answer, and one the answer does not count leaves no plain yes (ADR-0236 amendment 7)", () => {
  const report = ENDS.report!, failure = report.failure!, all = (s: { lead: string; second: string | null; rest: string[] }) => [s.lead, s.second ?? "", ...s.rest].join("\n");
  const at = (margin: number, factor = 1.5, open = false): BoltedReport => { const kept = (1 + margin) / factor - 1; return { ...report, at_most: open, unchecked: open ? report.unchecked!.map((u) => ({ ...u, needed: 100 })) : undefined, at: { load: 200, what: "applied" },
    failure: { ...failure, load: 200 * (1 + margin), margin }, ...(factor > 1 ? { safety: { factor, allows: 200 * (1 + margin) / factor, margin: Math.abs(kept) < 1e-8 ? 0 : kept, kept: kept > -1e-8 } } : {}) }; };
  const says = (margin: number, question: string, factor = 1.5, open = false, uncounted: Parameters<typeof boltedSaid>[4] = false) => boltedSaid("failure", at(margin, factor, open), ENDS.bolted, question, uncounted);
  // 1.2 times the load is not 1.5 times it: no yes, and the margin with the factor is 1.2 / 1.5 - 1
  const short = says(0.2, "Does it hold?");
  assert.equal(short.lead, "No, it does not keep the factor of safety of 1.5 at your 200 N/mm");
  assert.equal(short.second, "The margin of safety is −0.2 with the factor of safety of 1.5.");
  assert.equal(short.rest[0], `Without the factor of safety it is 0.2${ONLY_IF}.`); // a positive margin never stands bare
  assert.equal(says(0.2, "Does it keep a safety factor of 1.5?").lead, short.lead);
  assert.equal(says(0.2, "Will it fail?").lead, "It does not keep the factor of safety of 1.5 at your 200 N/mm");
  assert.equal(says(2, "Does it hold?").lead, "With the factor of safety of 1.5, it carries your 200 N/mm" + ONLY_IF);
  assert.equal(says(2, "Will it fail?").lead, "With the factor of safety of 1.5, it carries your 200 N/mm" + ONLY_IF);
  assert.equal(says(-0.5, "Does it hold?").lead, "No, it fails before your 200 N/mm");
  assert.equal(says(2, "What is the margin of safety?").lead, "The margin of safety is 1 at your 200 N/mm with the factor of safety of 1.5" + ONLY_IF);
  // a factor kept exactly is kept, and so is a load carried exactly: the last digit of a sum decides nothing
  for (const f of [1.25, 1.6, 2, 2.5, 4, 5]) assert.match(says(f - 1, "Does it hold?", f).lead, /^With the factor of safety of [\d.]+, it carries/, `${f}`);
  assert.match(says(-3e-16, "Does it hold?", 1).lead, /^With no factor of safety applied, it carries/);
  assert.equal(says(-3e-16, "Does it hold?", 1).second, "The margin of safety is 0 with no factor of safety applied.");
  // every way of asking for the load says the margin with the factor, the buttons too, which send no question
  for (const asks of ["failure", "modes", "whole"] as const) assert.match(all(boltedSaid(asks, at(0.2), ENDS.bolted)), /the margin of safety is −0\.2 with the factor of safety of 1\.5, so it does not keep it\./, asks);
  for (const said of boltedAnswers(["failure", "modes"], at(0.2), ENDS.bolted, ["What load does it fail at?", "What fails first?"])) assert.match(all(said), /does not keep it/);
  // where something is not checked there is no yes, a no stands, and what the load needs is said with its factor
  const open = says(2, "Does it hold?", 1.5, true), no = says(0.2, "Does it hold?", 1.5, true);
  assert.equal(open.lead, "What is checked carries your 200 N/mm with the factor of safety of 1.5" + ONLY_IF + ", but not everything is checked");
  assert.ok(open.rest.includes("The margin of safety is at most 1 with the factor of safety of 1.5.") && open.rest.includes("Without the factor of safety it is at most 2."));
  assert.match(all(open), /It carries your load with the factor of safety of 1\.5 only if/);
  assert.doesNotMatch(all(no), /only if/);
  assert.match(all(boltedSaid("modes", at(2, 1.5, true), ENDS.bolted)), /the margin of safety is at most 1 with the factor of safety of 1\.5 if each 50 mm of the width has 1 bolt, its strengths are the ones named here, the row is straight, .*steady\./);
  assert.match(all(boltedSaid("modes", at(2, 1, true), ENDS.bolted, "", "factor")), /at most 2 with no factor of safety applied if each 50 mm of the width has 1 bolt and its strengths are the ones named here, but part of what you wrote is not counted\./);
  assert.doesNotMatch(all(boltedSaid("modes", at(2, 1, true), ENDS.bolted, "", "factor")), /carries/);
  assert.equal(no.lead, short.lead);
  assert.equal(no.second, "The margin of safety is at most −0.2 with the factor of safety of 1.5.");
  // no load stated: the load the factor allows
  assert.ok(all(boltedSaid("failure", { ...at(2), at: null, failure: { ...failure, load: 600, margin: undefined }, safety: { factor: 1.5, allows: 400 } }, ENDS.bolted, "What load can it take?")).includes("With the factor of safety of 1.5 that allows 400 N/mm."));
  assert.match(all(boltedSaid("failure", { ...at(2, 1), at: null, failure: { ...failure, load: 600, margin: undefined } }, ENDS.bolted, "What load can it take?", "factor")), /Part of what you wrote is not counted in this load\./);
  // no factor: that there is none stands first, so one that was named and missed shows; there is never a plain yes, whatever was read
  assert.equal(says(0.2, "Does it hold?", 1).lead, "With no factor of safety applied, it carries your 200 N/mm" + ONLY_IF);
  for (const uncounted of [false, "factor", "value", "both"] as const) for (const open of [false, true]) for (const factor of [1, 1.5]) for (const margin of [-0.5, 0.2, 2]) for (const question of ["Does it hold?", "Is it safe?", "Will it fail?", "Can it carry this load?", "What is the margin of safety?", ""])
    for (const asks of ["failure", "modes", "whole"] as const) for (const line of all(boltedSaid(asks, at(margin, factor, open), ENDS.bolted, question, uncounted)).split("\n")) {
      assert.doesNotMatch(line, /^(?:Yes|No), it (?:carries|holds)/);
      if (/\bcarries your\b/.test(line)) assert.ok(!uncounted && /with (?:the|no) factor of safety/i.test(line) && / if /.test(line), line);
    }
  // part of the message not counted: the margin, what it was worked with, and no word on whether it holds
  const nothing = "The margin of safety is 0.6 at your 200 N/mm with no factor of safety applied if each 50 mm of the width has 1 bolt and its strengths are the ones named here, but part of what you wrote is not counted";
  for (const [question, factor, lead] of [["Does it hold?", 1, nothing], ["Will it fail?", 1, nothing], ["What is the margin of safety?", 1, nothing],
    ["Does it hold?", 1.5, "The margin of safety is 0.0667 at your 200 N/mm with the factor of safety of 1.5 if each 50 mm of the width has 1 bolt and its strengths are the ones named here, but part of what you wrote is not counted"]] as const)
    assert.equal(says(0.6, question, factor, false, "factor").lead, lead);
  assert.equal(says(0.6, "Does it hold?", 1, true, "factor").lead, nothing.replace("is 0.6", "is at most 0.6"));
  for (const asks of ["failure", "modes", "whole"] as const) assert.match(all(boltedSaid(asks, at(0.6, 1), ENDS.bolted, "", "factor")), /the margin of safety is 0\.6 with no factor of safety applied if each 50 mm of the width has 1 bolt and its strengths are the ones named here, but part of what you wrote is not counted\./, asks);
  assert.equal(says(-0.5, "Does it hold?", 1, false, "factor").lead, "No, it fails before your 200 N/mm"); // a no needs no factor
  for (const said of [short, open, no, says(0.6, "Does it hold?", 1, true, "factor")]) for (const line of all(said).split("\n")) assert.deepEqual(bannedIn(line), [], line);
  // it stays open from one answer to the next until another factor than the one held is stated, or the joint is a new one
  const left = [{ reason: "no_factor", settled_by: "factor" as const }], told = (whole: boolean, ...stated: [string, number][]) => [{ tool: "describe", change: { whole, stated: stated.map(([path, value]) => ({ path, value })) } }, { tool: "answer", change: { asks: "failure" } }];
  assert.deepEqual([factorOpen(left, told(true, ["safety.factor", 2]), false), factorOpen([], [], "factor"), factorOpen([], told(false, ["applied.load", 9]), "factor"), factorOpen([], told(false, ["safety.factor", 1.1]), "factor", 1.1)], ["factor", "factor", "factor", "factor"]);
  assert.deepEqual([factorOpen([], told(true, ["applied.load", 9]), "factor"), factorOpen([], told(false, ["safety.factor", 2]), "factor", 1.1), factorOpen([], [], false)], [false, false, false]);
  // a factor and a value left out together each have their own end: the factor stated later settles no value, and the kept conversation holds both
  const two = [...left, { reason: "not_used" }];
  assert.deepEqual([factorOpen(two, told(true), false), factorOpen([], [], "both"), factorOpen([], told(false, ["safety.factor", 1.1]), "both"), factorOpen([], told(true), "both"), factorOpen(left, [], "value"), factorOpen([{ reason: "not_used" }], [], "factor"), factorOpen([{ reason: "no_factor", quote: "1.2 on it", settled_by: 1.2 }], [], false)],
    ["both", "both", "value", false, "both", "both", "factor 1.2"]);
  // a strength the message lowers is no factor that a later one settles, and a number that may be one is settled by that very factor: message after message
  const lowered = [{ reason: "no_factor", quote: "factored by 0.8" }], may = factorOpen([{ reason: "no_factor", settled_by: 1.5 }], [], false), sf = (value: number) => told(false, ["safety.factor", value]);
  assert.deepEqual([factorOpen(lowered, told(true), false), factorOpen([], sf(1.5), "value"), factorOpen([], told(false, ["layout.width", 58]), factorOpen([], sf(1.5), "value")), factorOpen([], told(true, ["layout.width", 58]), "value")], ["value", "value", "value", false]);
  assert.deepEqual([may, factorOpen([], sf(2), may), factorOpen([], [], may), factorOpen([], sf(1.5), may), factorOpen([], told(true), may)], ["factor 1.5", "factor 1.5", "factor 1.5", false, false]);
  assert.deepEqual([factorOpen(lowered, [], may), factorOpen(left, [], may), factorOpen([{ reason: "no_factor", settled_by: 2 }], [], may), factorOpen([], sf(1.5), factorOpen(lowered, [], may)), factorOpen(left, sf(1.5), "value")], ["value", "both", "value", "value", "both"]);
  assert.ok(says(0.6, "Does it hold?", 1, false, "factor 1.5").rest.includes("If it is a factor of safety of 1.5, state it as one. If not, state the whole joint again with that part in it."));
  assert.deepEqual(["factor 1.5", "factor x"].map(keptUncounted), ["factor 1.5", "both"]);
  assert.deepEqual(["value", "factor", "both", true, undefined, false].map(keptUncounted), ["value", "factor", "both", "both", false, false]);
  assert.ok(says(0.6, "Does it hold?", 1.1, false, "value").rest.includes("To settle it, state the whole joint again with that part in it, or without it if it does not count."));
  // another value nothing used, whoever says so, takes the word away too, until the joint is a new one: a width stated later settles no thickness
  for (const unread of [{ reason: "not_used" }, { reason: "held_already" }, { reason: "not_offered", quote: "bolts 30 mm long" }]) assert.equal(factorOpen([unread], told(true), false), "value");
  assert.deepEqual([factorOpen([], [], "value"), factorOpen([], told(false, ["layout.width", 58]), "value"), factorOpen([], told(true, ["layout.width", 58]), "value"), factorOpen([], told(false, ["safety.factor", 2]), "value"), factorOpen([{ reason: "not_offered", quote: "in blue" }], [], false)], ["value", "value", false, "value", false]);
});

test("a size and a design found for a load say the factor of safety on it, or that none is counted, and loads compared say it is not in them", () => {
  const report = ENDS.report!, size: BoltedSize = { kind: "size", path: "bolt.diameter", unit: "mm", load: 25000, load_unit: "N", value: 10.93, sense: "least", stated: 12, first: "shear of the bolts", assumed_row: false, rows: [{ value: 10.93, failure: { load: 37500, words: "shear of the bolts" } }], rules_missed: [] };
  assert.equal(boltedSizeView({ ...size, factor: 1.5 }, report)!.lead, "The bolt diameter has to be at least 10.93 mm to carry the 25,000 N with the factor of safety of 1.5" + ONLY_IF);
  const none = boltedSizeView(size, report, "factor")!;
  assert.equal(none.lead, "The bolt diameter comes to at least 10.93 mm for the 25,000 N with no factor of safety applied if each 50 mm of the width has 1 bolt and its strengths are the ones named here, but part of what you wrote is not counted");
  assert.ok(none.rest.includes("You gave 12 mm. Part of what you wrote is not counted, so whether that is enough is not said."));
  const design = Object.values(FORCE.compared)[0] as BoltedDesign, need = { ...design.need!, factor: 1.5 };
  assert.match(boltedDesignView({ ...design, need }, FORCE.report!).rest.join("\n"), /That is (?:above|below) 1\.5 times the 271\.4 N\/mm \(38,000 N in all\) you asked for, as your factor of safety needs/);
  assert.match(boltedDesignView(design, FORCE.report!, "factor").rest.join("\n"), /you asked for, with no factor of safety applied if the joint is 140 mm wide with 5 bolts and its strengths are the ones named here, but part of what you wrote is not counted/);
  const rows = [8, 10].map((value) => ({ value, failure: { ...report.failure!, load: 30 * value }, highest_bolt: 1, rules_missed: [] }));
  assert.ok(boltedCompareView({ path: "bolt.diameter", unit: "mm", rows }, { ...report, safety: { factor: 2 } })!.rest.includes("These are the loads it fails at, so the factor of safety of 2 is not in them."));
  assert.doesNotMatch(boltedCompareView({ path: "bolt.diameter", unit: "mm", rows }, report)!.rest.join("\n"), /factor of safety/);
});

test("values compared and a size found say what they leave out, and a force is said as it was given", () => {
  const report = ENDS.report!, first = report.failure!, row = (value: number, load: number, open: boolean) => ({ value, failure: { ...first, load }, highest_bolt: 1, rules_missed: [], ...(open ? { not_checked: ["shear-out behind the holes of both plates"], asks: ["the shear strength of both plates"] } : {}) });
  const flat = boltedCompareView({ path: "layout.edge_distance", unit: "mm", rows: [row(9, 300, true), row(30, 300, false)] }, report)!;
  assert.equal(flat.lead, "The distance to the plate's end changes nothing in what is checked: 300 N/mm at every value");
  assert.match(flat.second!, /^At 9 mm not everything is checked\. Shear-out behind the holes of both plates is not checked\. That needs the shear strength of both plates\./);
  assert.match(boltedCompareView({ path: "bolt.diameter", unit: "mm", rows: [row(8, 300, true), row(10, 400, true)] }, report)!.lead, /carries the most in what is checked: it fails at no more than 400 N\/mm$/);
  assert.equal(boltedCompareView({ path: "bolt.diameter", unit: "mm", rows: [row(8, 300, false), row(10, 400, false)] }, report)!.lead, "10 mm carries the most: it fails at 400 N/mm");
  const forced: BoltedReport = { ...report, at_most: false, unchecked: undefined, at: { load: 200, what: "applied", force: 40000, stated: "force" }, failure: { ...first, load: 300, margin: 0.5 } };
  assert.equal(boltedSaid("failure", forced, ENDS.bolted).second, "At your 200 N/mm (40,000 N in all) the margin of safety is 0.5 with no factor of safety applied" + ONLY_IF + ".");
  assert.ok(boltedSaid("bolts", { ...forced, one_line: true }, ENDS.bolted).rest.some((line) => line.includes("one line of bolts")));
});

test("bolts compared say which holes they are in, and a design says the total force it was asked to carry (ADR-0236 amendment 6)", () => {
  const compared = boltedCompareView(Object.values(HOLES.compared)[0] as BoltedCompared, HOLES.report!)!, chosen = boltedDesignView(Object.values(FORCE.compared)[0] as BoltedDesign, FORCE.report!);
  assert.equal(compared.lead, "8 mm carries the most in what is checked: it fails at no more than 1,093 N/mm");
  assert.ok(compared.rest.includes("It is not clear from your message whether the holes stay, so each bolt that goes in the holes there are is worked in them and in new ones with the same 0.3 mm of clearance, and the weaker counts."));
  assert.equal(compared.table.head[1], "Hole (mm)");
  assert.ok(chosen.rest.includes("That is above the 271.4 N/mm (38,000 N in all) you asked for, with no factor of safety applied" + ONLY_IF.replace("each 50 mm of the width has 1 bolt", "the joint is 140 mm wide with 5 bolts") + "."));
  for (const line of [compared.lead, ...compared.rest, chosen.lead, ...chosen.rest]) assert.deepEqual(bannedIn(line), [], line);
});

test("another bolt's answer says which holes it is in, with the other case where that was not said, and a stress concentration lowered by the relief says both values", () => {
  const report = ROW.report!, of = (holes: BoltedHoles, asks: "failure" | "bolts" = "failure") => boltedSaid(asks, { ...report, holes }, ROW.bolted).rest[0];
  assert.equal(of({ hole: 9, is: "kept", said: true }), "The bolts are in the 9 mm holes there are.");
  assert.equal(of({ hole: 7, is: "new", said: true }), "The bolts are in new holes of 7 mm, with the clearance as before.");
  assert.equal(of({ hole: 9, is: "kept", said: false, other: 7, other_load: 1247 }), "This is for the 9 mm holes there are. It is not clear from your message whether the holes stay, so the weaker case is given: in new holes of 7 mm it fails at 1,247 N/mm.");
  assert.equal(of({ hole: 7, is: "new", said: false, other: 9, other_load: 1300 }, "bolts"), "This is for new holes of 7 mm. It is not clear from your message whether the holes stay, so the weaker case is given: in the 9 mm holes there are it fails at 1,300 N/mm.");
  assert.equal(of({ hole: 7, is: "new", said: false, other: 9, other_load: report.failure!.load }), "The bolts may be in the holes there are or in new ones of 7 mm: the load is the same.");
  assert.equal(of({ hole: 7, is: "new", said: false, other: 9, other_load: report.failure!.load, worst: true }), "The bolts may be in the holes there are or in new ones of 7 mm: the load is the same, and each stress and strength is given for the worse of the two.");
  assert.ok(boltedValues({ ...ROW.bolted, bolt: { ...ROW.bolted.bolt as object, hole_diameter: 7 } }, { ...report, holes: { hole: 9, is: "kept", said: false, other: 7, other_load: 1247 } }).some((row) => row.is === "Bolts: hole diameter" && row.value === "9 mm"));
  const relieved = [{ member: "the plate the load comes in through", side: "inner" as const, stated: 3, used: 1.5 }], table = { ...ROW.bolted, members: { inner: { thickness: 4, concentration: 3 } }, concentration: { relief: 0.25 } };
  assert.ok(boltedSaid("failure", { ...report, relieved }, table).rest.includes("Your stress concentration of 3 is used as 1.5 in the plate the load comes in through, because the relief C you stated lowers it."));
  const values = boltedValues(table, { ...report, relieved }).map((row) => `${row.is}: ${row.value}`);
  assert.ok(values.some((line) => /as stated: 3, used as 1\.5 with its relief$/.test(line)) && values.includes("Relief of a composite's stress concentration, C: 0.25"), values.join("; "));
  const size: BoltedSize = { kind: "size", path: "bolt.diameter", value: 5, unit: "mm", sense: "least", stated: 8, first: "shear of the bolts", load: 1200, load_unit: "N/mm", assumed_row: false, rules_missed: [], holes: { hole: 6, is: "new", said: true }, in_old: { hole: 9, load: 1100, enough: false },
    rows: [{ value: 5, failure: { load: 1200, words: "shear of the bolts" } }] };
  const found = boltedSizeView(size, report)!.rest;
  assert.ok(found.includes("It has new holes of 6 mm, with the clearance as before.") && found.includes("In the 9 mm holes there are it fails at 1,100 N/mm, which is not enough."), found.join(" "));
});

test("a plate that is not said to be metal says what its stress concentration leaves out, and one with a relief or a value of the engineer's own does not", () => {
  const { report, bolted } = approved("row"), plates = bolted.members as Record<string, object>, member = report!.failure!.member!;
  const rest = (values: object, more: object = {}) => boltedSaid("failure", report!, { ...bolted, ...more, members: { ...plates, [member]: { thickness: 7, ...values } } }).rest.filter((line) => line.includes("stress concentration"));
  assert.deepEqual(rest({}), ["This counts the hole's full elastic stress concentration, 4.82. A metal yields there first and a composite relieves part of it, so the real load is higher: say which the plate is."]);
  assert.deepEqual(rest({ material: "composite" }), ["This counts the hole's full elastic stress concentration, 4.82. A composite relieves part of it before it fails, so the real load is higher: state its share C if you know it."]);
  assert.deepEqual(rest({ material: "composite" }, { concentration: { relief: 0.3 } }), []);
  assert.deepEqual(rest({ material: "composite", concentration: 4.82 }), []);
});

test("bolt loads and stresses at a load that is not fully checked do not call it the load the joint fails at, and each plate's own end is listed", () => {
  const report = ENDS.report!, left = "The joint may fail at less: shear-out behind the holes of both plates is not checked, and the holes are only 1.3 D from the plate's end (at least 2 D).";
  for (const [asks, question] of [["bolts", ""], ["bolts", "What is the shear stress in the bolts?"], ["stress", ""], ["stress", "What is the bearing stress?"]] as const) {
    const said = boltedSaid(asks, report, ENDS.bolted, question), whole = [said.lead, said.second ?? "", ...said.rest].join("\n");
    assert.ok(said.rest.includes(left), `${asks} ${question}`);
    assert.doesNotMatch(whole, /it fails at/);
    assert.match(whole, /N\/mm,? (?:the load )?the checks made allow/);
  }
  assert.match(boltedSaid("bolts", ROW.report!, ROW.bolted).lead, /it fails at$/);
  const values = boltedValues(ENDS.bolted, report).map((row) => `${row.is} ${row.value}`);
  assert.ok(values.some((row) => /last holes to its own end 13 mm/.test(row)) && values.some((row) => /last holes to its own end 38 mm/.test(row)), values.join("; "));
});

test("under a total force joints are compared by the force they fail at, and a size says where it stops being enough", () => {
  const report = ROW.report!, first = report.failure!, row = (value: number, load: number, in_all: number) => ({ value, failure: { ...first, load }, highest_bolt: 1, rules_missed: [], in_all });
  const wider = boltedCompareView({ path: "layout.width", unit: "mm", rows: [row(80, 1056, 84480), row(200, 499.2, 99840)] }, report)!;
  assert.equal(wider.lead, "200 mm carries the most: it fails at 99,840 N");
  assert.deepEqual(wider.table.rows.map((r) => r.cells[1]), ["84,480", "99,840"]);
  const size: BoltedSize = { kind: "size", path: "layout.pitch", value: 36.125, unit: "mm", sense: "least", stated: 40, first: "tension across the holes", load: 15000, load_unit: "N", assumed_row: false, one_line: true, until: 300, rules_missed: [],
    rows: [{ value: 28.9, failure: { load: 11146, words: "tension across the holes" } }, { value: 36.125, failure: { load: 15000, words: "tension across the holes" }, at_most: true }] };
  const said = boltedSizeView(size, report)!;
  assert.match(said.lead, /has to be at least 36\.13 mm to carry the 15,000 N with no factor of safety applied if each 36 mm of the width has 1 bolt, its strengths are the ones named here, the row is straight, /);
  assert.ok(said.rest.includes("Above 300 mm it fails again.") && said.rest.some((line) => line.includes("one line of bolts")));
  assert.ok(said.rest.includes("The 40 mm you gave is enough with no factor of safety applied, if that holds.") && boltedSizeView({ ...size, stated: 310 }, report)!.rest.includes("The 310 mm you gave is not enough."));
  assert.equal(said.table.rows[1].cells[1], "≤ 15,000");
});

test("the question's own words choose the stress that leads, and a yes or a no comes first where one is asked", () => {
  const report = ROW.report!, of = (question: string, asks: BoltedAsks = "stress") => boltedSaid(asks, report, ROW.bolted, question);
  assert.match(of("What is the bearing stress in the straps?").lead, /^The bearing stress is .+ MPa, in the straps$/);
  assert.match(of("What is the tensile stress on the net section and the bearing stress in the plate?").lead, /^The (?:largest )?tension stress on the net section is /);
  assert.match(of("What is the shear stress in the bolts?").lead, /^The shear stress in each bolt is [\d.]+ MPa$/);
  assert.match(of("What are the stresses?").lead, /^The largest stress at a hole is /);
  const loaded = { ...report, at: { load: 100, what: "applied" as const }, failure: { ...report.failure!, margin: 0.4 } }, said = (question: string, margin = 0.4) => boltedSaid("failure", { ...loaded, failure: { ...loaded.failure, margin } }, ROW.bolted, question).lead;
  assert.equal(said("Can it carry this load?"), "With no factor of safety applied, it carries your 100 N/mm" + onlyIf(36));
  assert.equal(said("Can it carry this load?", -0.2), "No, it fails before your 100 N/mm");
  assert.equal(said("Does it fail at this load?"), "With no factor of safety applied, it carries your 100 N/mm" + onlyIf(36));
  assert.equal(said("Does it fail at this load?", -0.2), "Yes, it fails before your 100 N/mm");
  assert.match(said("Which hole is critical and what is its margin?"), /^The joint fails at /);
});

test("rows that carry the same are said to, and a metal's evened out stress has its own load", () => {
  const report = ROWS.report!, even = { ...report, shared: "equal" as const, rows: report.rows.map((r) => ({ ...r, share: 0.25 })) };
  assert.match(boltedSaid("bolts", even, ROWS.bolted).lead, /^Every row carries the same: 25 % of the load/);
  assert.ok(ROW.report!.yielded!.load > ROW.report!.failure!.load);
  assert.ok(boltedSaid("failure", ROW.report!, ROW.bolted).rest.some((l) => /with the stress spread evenly between the holes it fails at [\d,.]+ N\/mm, by /.test(l)));
});

test("every bolted card says once that a factor of safety in the message may be missed, whatever was asked and whether the load is carried or not", () => {
  const loaded = (margin: number, at_most: boolean) => ({ ...ROW.report!, at_most, at: { load: 100, what: "applied" as const }, failure: { ...ROW.report!.failure!, margin } });
  const lines = (answers: { lead: string; second: string | null; rest: string[] }[]) => answers.flatMap((a) => [a.lead, a.second, ...a.rest]);
  const asks: BoltedAsks[][] = [["failure"], ["modes"], ["whole"], ["bolts"], ["stress"], ["failure", "modes"], ["bolts", "failure"]];
  for (const asked of asks) for (const question of ["Does it hold?", "Will it fail?", "What is the margin of safety?", ""]) for (const margin of [0.4, 0, -0.2]) for (const at_most of [false, true]) {
    const said = lines(boltedAnswers(asked, loaded(margin, at_most), ROW.bolted, asked.map(() => question)));
    assert.equal(said.filter((line) => line === FACTOR_MISSED).length, 1, `${asked} ${question} ${margin}`);
    assert.ok(!said.some((line) => /\b(?:yes|no), it carries/i.test(line ?? "")));
  }
  for (const view of [boltedDesignView(Object.values(DESIGN.compared)[0] as BoltedDesign, DESIGN.report!), boltedCompareView(Object.values(HOLES.compared)[0] as BoltedCompared, HOLES.report!)!]) assert.equal(view.rest[0], FACTOR_MISSED);
  assert.deepEqual(bannedIn(FACTOR_MISSED), []);
});

test("a width or a number of bolts nobody stated is said beside the answer, worked from the spacing and the sides where they are known", () => {
  const { bolted, report } = approved("width"), r = report!, across = (settled: BoltedReport["settled"], layout: object, bolts?: number) => takenAcross({ ...bolted, layout, rows: [{ bolts }] } as BoltedTable, { ...r, settled });
  assert.ok(Math.abs(r.failure!.force! / r.failure!.load - 100) < 1e-9 && r.settled!.width === 100, "60 mm and twice 20 mm");
  assert.ok(Math.abs(r.failure!.margin! + 1 / 9) < 1e-9, "two 10 mm holes in 100 x 2 mm of 100 MPa carry 16 kN of the 18 kN");
  assert.equal(boltedSaid("failure", r, bolted, "Does it hold?").lead, "No, it fails before your 180 N/mm (18,000 N in all)");
  const said = "The joint is 100 mm wide: 2 bolts at 60 mm, with 20 mm on both sides.";
  for (const asks of ["failure", "modes"] as const) assert.ok(boltedSaid(asks, r, bolted).rest.includes(said), asks);
  assert.deepEqual(boltedValues(bolted, r).filter((v) => /^Width/.test(v.is)), [{ is: "Width of the joint", value: "100 mm, from the spacing and the sides" }]);
  assert.equal(across({ bolts: 2 }, { pitch: 60, width: 100, side_distance: 20 })!.said, "Each row has 2 bolts: one every 60 mm across the 100 mm, with 20 mm on both sides.");
  assert.match(across({ taken: 120 }, { pitch: 60 }, 2)!.said, /so 120 mm is used: 2 bolts at 60 mm\. A narrower joint is weaker\.$/);
  assert.equal(across(undefined, { pitch: 60, width: 100 })!.said, "No number of bolts across the 100 mm was read from what you wrote, so one every 60 mm is used.");
  // an answer kept from before the width was worked: what it used, and what it should have been
  assert.match(across(undefined, { pitch: 60, side_distance: 20 }, 2)!.said, /so 120 mm is used: 2 bolts at 60 mm\. With 20 mm on both sides it is 100 mm: state the width for that joint\.$/);
  for (const [layout, bolts] of [[{ pitch: 60, width: 100 }, 2], [{ pitch: 60 }, undefined], [{ pitch: 60 }, 1], [{ width: 100 }, 2]] as const) assert.equal(across(undefined, layout, bolts), null);
  // the width it had before its bolts changed, and one bolt left of a row whose sides nobody told
  assert.equal(across({ kept: 90 }, { width: 90, width_from: "kept" }, 1)!.said, "The joint is still taken as 90 mm wide, as before its bolts changed. A narrower joint is weaker: state the width if it is another.");
  assert.match(across({ taken: 60 }, { width: 60, pitch: 60, width_from: "spacing" }, 1)!.said, /so 60 mm is used: the bolt's own spacing\. A narrower joint is weaker\.$/);
  assert.match(boltedSaid("failure", { ...r, settled: { kept: 90 }, failure: { ...r.failure!, margin: 0.2 } }, bolted, "Does it hold?").lead, / if the joint is 90 mm wide with 2 bolts, its strengths are the ones named here, /);
  for (const line of [said, across({ kept: 90 }, { width: 90 }, 1)!.said, across({ bolts: 2 }, { pitch: 60, width: 100, side_distance: 20 })!.said, across({ taken: 120 }, { pitch: 60 }, 2)!.value]) assert.deepEqual(bannedIn(line), [], line);
});

test("a width nobody stated is never a sure yes, and every yes says what it stands on (ADR-0236 amendment 14)", () => {
  const { bolted, report } = approved("width"), r = { ...report!, settled: { taken: 120 }, failure: { ...report!.failure!, margin: 0.111 } }, all = (s: { lead: string; second: string | null; rest: string[] }) => [s.lead, s.second ?? "", ...s.rest].join("\n");
  const asked = (question: string, over: Partial<BoltedReport> = {}, uncounted: Parameters<typeof boltedSaid>[4] = false) => boltedSaid("failure", { ...r, ...over }, bolted, question, uncounted);
  assert.equal(asked("Does it hold?").lead, "With no factor of safety applied, it carries your 180 N/mm (18,000 N in all) if the joint is 120 mm wide with 2 bolts, its strengths are the ones named here, the row is straight, the bolts' plain shank is sheared, the holes are round and close and the load is steady");
  assert.match(asked("What is the margin of safety?").lead, /^The margin of safety is 0\.111 at your .* with no factor of safety applied if the joint is 120 mm wide with 2 bolts, its strengths are the ones named here, the row is straight, .*steady$/);
  assert.match(asked("Does it hold?", {}, "value").lead, / if the joint is 120 mm wide with 2 bolts and its strengths are the ones named here, but part of what you wrote is not counted$/);
  assert.match(all(asked("")), /the margin of safety is 0\.111 with no factor of safety applied if the joint is 120 mm wide with 2 bolts, its strengths are the ones named here, the row is straight, .*steady\./);
  const open = asked("Does it hold?", { at_most: true, unchecked: [{ mode: "bolt_shear", member: null, wants: [], kept: false, needed: 100 }], not_checked: ["shear of the bolts"], asks: ["the bolts' shear strength"] });
  assert.match(open.lead, /^What is checked carries .* if the joint is 120 mm wide with 2 bolts, its strengths are the ones named here, .*, but not everything is checked$/);
  assert.match(all(open), /It carries your load with no factor of safety applied only if the joint is 120 mm wide with 2 bolts, its strengths are the ones named here and the bolts' shear strength is at least 100 MPa\./);
  assert.match(asked("Does it hold?", { settled: undefined, wide: { width: 100, bolts: [2, 2] } }).lead, / if the joint is 100 mm wide with 2 bolts in each row, its strengths are the ones named here, /); // stated, or written anew by a size or a layout: said all the same
  // worked from the sides, by the plan, or a lone bolt's spacing: whatever the words were, the yes and the margin say it, and always ask for a look at it
  const named = "its strengths are the ones named here", from: [BoltedReport["settled"], BoltedReport["wide"], string][] = [
    [{ width: 100, side: 30 }, { width: 100, bolts: [2] }, `the joint is 100 mm wide with 2 bolts (30 mm to each side), ${named}`],
    [{ worked: 100, from: "40 mm + 60 mm" }, { width: 100, bolts: [2, 3] }, `the joint is 100 mm wide with 2 and 3 bolts in its rows (worked from 40 mm + 60 mm), ${named}`],
    [{ bolts: 3, side: 15 }, { width: 90, bolts: [3] }, `the joint is 90 mm wide with 3 bolts (15 mm to each side), ${named}`],
    // where the width decides the number of bolts, both are said, with what the width was worked from
    [{ bolts: 4, side: 25, worked: 200, from: "2 × 100 mm" }, { width: 200, bolts: [4] }, `the joint is 200 mm wide with 4 bolts (25 mm to each side; the width is worked from 2 × 100 mm), ${named}`],
    [{ kept: 130 }, { width: 130, bolts: [1] }, `the joint is 130 mm wide with 1 bolt, ${named}`],
    [undefined, { width: 80, bolts: [1] }, `the joint is 80 mm wide with 1 bolt, ${named}`],
    [{ each: 40 }, { each: 40, bolts: [1] }, `each 40 mm of the width has 1 bolt, ${named}`],
    [undefined, { bolts: [2] }, `the plates are wide enough for 2 bolts, as no width is used, ${named}`]];
  for (const [settled, wide, words] of from) for (const [question, uncounted] of [["Does it hold?", false], ["What is the margin of safety?", false], ["Will it fail?", false], ["", false], ["Does it hold?", "value"], ["", "value"]] as const) {
    const found = asked(question, { settled, wide }, uncounted);
    assert.ok((question ? found.lead : all(found)).includes(` if ${uncounted ? words.replace(", its", " and its") : words}`), `${question} ${words}`);
    assert.deepEqual(bannedIn(all(found)), []);
  }
  assert.doesNotMatch(asked("Does it hold?", { failure: { ...r.failure, margin: -0.2 } }).lead, / if /);
  const size: BoltedSize = { kind: "size", path: "bolt.diameter", unit: "mm", load: 18000, load_unit: "N", value: 9, sense: "least", stated: 10, first: "shear of the bolts", assumed_row: false, rows: [{ value: 9, failure: { load: 18000, words: "shear of the bolts" } }], rules_missed: [], width_taken: 120 };
  assert.match(boltedSizeView(size, r)!.lead, /at least 9 mm to carry the 18,000 N with no factor of safety applied if the joint is 120 mm wide with 2 bolts, its strengths are the ones named here, the row is straight, /);
  assert.match(boltedSizeView({ ...size, width_taken: 100, wide: { width: 100, bolts: [2] }, settled: { width: 100, side: 30 } }, r)!.lead, / if the joint is 100 mm wide with 2 bolts \(30 mm to each side\), its strengths are the ones named here, /);
  // several rows are straight one by one; a joint of one bolt has none to be out of line
  assert.match(asked("Does it hold?", { rows: [r.rows[0], r.rows[0]] }).lead, /the rows are straight/);
  assert.doesNotMatch(asked("Does it hold?", { rows: [{ ...r.rows[0], bolts: 1 }], strip: { ...r.strip, whole: true } }).lead, /straight/);
});

test("no yes and no positive margin leaves without the width and the bolts it stands on, whoever gave them (ADR-0236 amendment 14)", () => {
  const YES = /\bcarr(?:y|ies) (?:your|the [\d.,]+ \S+ with)|\bmargin of safety is (?:at most )?[\d.]|^Without the factor of safety it is (?:at most )?[\d.]|\bis enough\b|^That is above /m;
  const WIDTH = /\b(?:the joint is [\d.,]+ \S+ wide with|each [\d.,]+ \S+ of the width has) [\d, and]+ bolts?(?: in each row| in its rows)?(?: \([^)]+\))?(?:,| and) its strengths are the ones named here|\bthe plates are wide enough for [\d, and]+ bolts?\b/; // a source never takes the place of the look
  const text = (s: { lead: string; second: string | null; rest: string[] }) => [s.lead, s.second ?? "", ...s.rest].join("\n");
  let yes = 0;
  const holds = (said: string, what: string) => { if (YES.test(said)) { yes += 1; assert.match(said, WIDTH, `${what}: ${said}`); } };
  for (const { bolted, report } of [ROW, ROWS, PATCH, HALF, DESIGN, ENDS, HOLES, FORCE, approved("width"), approved("loads")]) {
    if (!report?.failure) continue;
    // with what the joint knows of its width, with none of it, and as a report kept from before it was written
    for (const known of [{}, { settled: undefined }, { settled: undefined, wide: undefined }, { settled: { worked: 100, from: "40 mm + 60 mm" } }, { settled: { width: 100, side: 25 } }]) for (const margin of [0, 0.2, 2]) for (const at_most of [false, true]) for (const safety of [undefined, { factor: 1.5, margin: (margin + 1) / 1.5 - 1, kept: margin >= 0.5 }]) {
      const r: BoltedReport = { ...report, ...known, at_most, safety, failure: { ...report.failure, margin }, at: { load: 100, what: "applied" } };
      for (const uncounted of [false, "factor", "value", "both"] as const) for (const asks of ALL) for (const question of ["", "Does it hold?", "Will it fail?", "What is the margin of safety?", "Which plate fails first?"]) holds(text(boltedSaid(asks, r, bolted, question, uncounted)), `${asks} ${question}`);
    }
  }
  const size: BoltedSize = { kind: "size", path: "rows.all.bolts", unit: "", load: 20000, load_unit: "N", value: 1, sense: "least", stated: 2, first: "bearing", assumed_row: false, rows: [{ value: 1, failure: { load: 20400, words: "bearing" } }], rules_missed: [] };
  for (const [path, unit] of [["rows.all.bolts", ""], ["rows.count", ""], ["bolt.diameter", "mm"]]) for (const uncounted of [false, "factor"] as const) for (const known of [{}, { width_taken: 80 }, { wide: { width: 80, bolts: [1] } }]) holds(text(boltedSizeView({ ...size, path, unit, ...known }, ROW.report!, uncounted)!), path);
  assert.match(boltedSizeView({ ...size, wide: { width: 80, bolts: [1] } }, ROW.report!)!.lead, /^1 bolt carries the 20,000 N .* if the joint is 80 mm wide with 1 bolt, its strengths are the ones named here, /);
  for (const f of [DESIGN, FORCE]) for (const found of Object.values(f.compared)) if ("kind" in found && found.kind === "design" && found.need) for (const uncounted of [false, "value"] as const) holds(text(boltedDesignView({ ...found, need: { ...found.need, met: true } }, f.report!, uncounted)), "design");
  assert.ok(yes > 5000, `${yes} answers with a yes`);
});

/** Every strength in the words an answer has to have, from the joint's own table: read here and not by the function under test. */
function strengthsIn(table: BoltedTable, unit: string): string[] {
  const rows = [...Object.values((table.members ?? {}) as Record<string, Record<string, unknown>>), (table.bolt ?? {}) as Record<string, unknown>];
  return rows.flatMap((row) => Object.entries(row).flatMap(([key, v]) => (key.endsWith("_strength") ? [`${shown(v as number)} ${unit} in ${key.slice(0, -9)}`] : [])));
}
test("every way out of the page names each strength with its part, in one line under the lead, and asks for a look (ADR-0236 amendment 16)", () => {
  const { bolted, report } = approved("width"), r = { ...report!, failure: { ...report!.failure!, margin: 0.111 } };
  const checked = (said: { check: string | null }, table: BoltedTable, unit: string, what: string) => { const want = strengthsIn(table, unit); assert.ok(want.length, what); for (const one of want) assert.ok(said.check!.includes(one), `${what}: ${one} in ${said.check}`); assert.match(said.check!, /^Check that (?:this width and )?these strengths are yours: /); assert.deepEqual(bannedIn(said.check!), []); };
  for (const f of [ROW, ROWS, PATCH, HALF, ENDS, HOLES, approved("width"), approved("loads"), approved("last")]) for (const margin of [-0.2, 0.2]) for (const at of [null, { load: 100, what: "applied" as const }]) {
    if (!f.report?.failure) continue;
    const now = { ...f.report, at, failure: { ...f.report.failure, margin: at ? margin : undefined } }, unit = unitText(now.units.stress);
    for (const kept of [now, { ...now, parts: undefined, strengths: undefined }]) { // and one kept from before its report held them
      for (const asks of ALL.filter((a) => a !== "outside")) for (const question of ["", "Does it hold?", "What is the margin of safety?"]) checked(boltedAnswers([asks], kept, f.bolted, [question])[0], f.bolted, unit, `${asks} ${question}`);
      const [first, second] = boltedAnswers(["stress", "failure"], kept, f.bolted, ["", "Does it hold?"]);
      checked(first, f.bolted, unit, "two asked"); assert.equal(second?.check ?? null, null); // said once
      const rows = [1, 2].map((value) => ({ value, failure: now.failure!, shares: [1], highest_bolt: 1 }));
      checked(boltedCompareView({ path: "layout.pitch", unit: "mm", rows }, keptStrengths({ table: f.bolted, report: kept, engine_version: "" }))!, f.bolted, unit, "compared");
    }
  }
  assert.equal(boltedAnswers(["outside"], ROW.report!, ROW.bolted)[0].check, null);
  // a yes asks for the width in the same line; a no, which names none, does not; and a strength looked for is not said to be the reader's
  assert.match(boltedAnswers(["failure"], { ...r, at: { load: 100, what: "applied" } }, bolted, ["Does it hold?"])[0].check!, /^Check that this width and these strengths are yours: /);
  assert.match(boltedAnswers(["failure"], { ...r, at: { load: 100, what: "applied" }, failure: { ...r.failure, margin: -0.2 } }, bolted, ["Does it hold?"])[0].check!, /^Check that these strengths are yours: /);
  const size: BoltedSize = { kind: "size", path: "bolt.shear_strength", unit: "MPa", load: 100, load_unit: "N/mm", value: 300, sense: "least", stated: null, first: "bearing", assumed_row: false, rows: [{ value: 300, failure: { load: 100, words: "bearing" } }], rules_missed: [] };
  const looked = boltedSizeView(size, r)!.check!;
  assert.doesNotMatch(looked, /the bolts/); assert.match(looked, /^Check that this width and these strengths are yours: .* in bearing/);
});
test("a part's material is said beside its strengths, a worked one says from what, and options of other strengths each say theirs (ADR-0236 amendment 16)", () => {
  const base = approved("width"), strengths: NonNullable<BoltedReport["strengths"]> = [{ of: "inner", kind: "tension", value: 450, taken: true }, { of: "outer", kind: "tension", value: 225, from: "450 MPa / 2" }, { of: "bolt", kind: "shear", value: 420 }];
  const r: BoltedReport = { ...base.report!, strengths, parts: { inner: { is: "the middle plate", name: "aluminium 7075" }, outer: { is: "each outer plate", name: "straps", material: "metal" }, bolt: { is: "the bolts" } } };
  const check = (over: Partial<BoltedReport> = {}) => boltedAnswers(["failure"], { ...r, at: null, ...over }, base.bolted)[0].check!;
  assert.equal(check(), "Check that these strengths are yours: the middle plate (aluminium 7075) 450 MPa in tension, used in bearing too (as you wrote it); the straps (metal) 225 MPa in tension (worked from 450 MPa / 2); the bolts (no material read) 420 MPa in shear (as you wrote it).");
  assert.match(check({ strengths: strengths.map((s) => ({ ...s, from: undefined })) }), /: the middle plate \(aluminium 7075\) 450 MPa in tension, used in bearing too; the straps/);
  assert.match(check({ strengths: strengths.map((s) => ({ ...s, from: undefined })), change_said: true }), /420 MPa in shear \(as you wrote it\)/);
  const plain = strengths.map(({ of, kind, value }) => ({ of, kind, value })), row = (value: string, outer: number) => ({ value, failure: r.failure!, shares: [1], highest_bolt: 1, strengths: plain.map((s) => (s.of === "outer" ? { ...s, value: outer } : s)) });
  assert.match(boltedCompareView({ path: "members.outer.thickness", rows: [row("thin", 300), row("thick", 700)] }, r)!.check!, /yours: the middle plate \(aluminium 7075\) 450 MPa in tension; the bolts \(no material read\) 420 MPa in shear; with thin, each outer plate 300 MPa in tension; with thick, each outer plate 700 MPa in tension\.$/);
  assert.doesNotMatch(boltedCompareView({ path: "members.outer.tension_strength", unit: "MPa", rows: [row("300", 300), row("700", 700)] }, r)!.check!, /outer plate/); // its own rows give them
  assert.match(boltedImproveCheck({ kind: "improve", goal: "failure", present: 1, unit: "N/mm", rows: [] }, r, base.bolted)!, /^Check that these strengths are yours: /);
});

test("a shear-out load worked without the last holes says so beside the number, in the list, in the line of what is next and in the bars (ADR-0236 amendment 5)", () => {
  const report = ROW.report!, out = report.checks.filter((c) => c.mode === "shear_out"), rest = report.checks.filter((c) => c.mode !== "shear_out"), left = (wants: string[], ...sides: ("inner" | "outer")[]) => sides.map((member) => ({ mode: "shear_out" as const, member, wants, kept: false }));
  const all = (r: BoltedReport) => boltedSaid("modes", r, ROW.bolted).rest.filter((line) => /^Shear-out /.test(line)), open = { ...report, at_most: true, unchecked: left(["end"], "inner", "outer") };
  assert.equal(out.length, 2);
  assert.ok(all(open).length === 2 && all(open).every((line) => /, without the last holes: at most [\d,.]+ N\/mm$/.test(line)), all(open).join("\n"));
  assert.ok(all(report).length === 2 && all(report).every((line) => !/without|at most/.test(line)));
  assert.equal(all({ ...open, unchecked: left(["end"], "inner") }).filter((line) => /without the last holes/.test(line)).length, 1); // the other plate's own end is stated
  assert.ok(all({ ...open, unchecked: left(["spacing"], "inner", "outer") }).every((line) => /, not in every row: at most /.test(line)));
  assert.match(boltedSaid("failure", { ...open, checks: [rest[0], ...out] }, ROW.bolted).rest.join("\n"), /Next is shear-out behind the holes in [^,]+, without the last holes, at no more than [\d,.]+ N\/mm\./);
  assert.deepEqual(modeBars(open).map((b) => b.left), modeBars(open).map((b) => (/^Shear-out /.test(b.words) ? "without the last holes" : "")));
  assert.ok(modeBars(open).some((b) => b.left) && !modeBars(report).some((b) => b.left));
  for (const line of [...all(open), ...modeBars(open).flatMap((b) => [b.words, b.left])]) assert.deepEqual(bannedIn(line), [], line);
});

test("a shear-out load worked without the last holes says so beside the number, in the list, in the line of what is next and in the bars (ADR-0236 amendment 5)", () => {
  const report = ROW.report!, out = report.checks.filter((c) => c.mode === "shear_out"), rest = report.checks.filter((c) => c.mode !== "shear_out"), left = (wants: string[], ...sides: ("inner" | "outer")[]) => sides.map((member) => ({ mode: "shear_out" as const, member, wants, kept: false }));
  const all = (r: BoltedReport) => boltedSaid("modes", r, ROW.bolted).rest.filter((line) => /^Shear-out /.test(line)), open = { ...report, at_most: true, unchecked: left(["end"], "inner", "outer") };
  assert.equal(out.length, 2);
  assert.ok(all(open).length === 2 && all(open).every((line) => /, without the last holes: at most [\d,.]+ N\/mm$/.test(line)), all(open).join("\n"));
  assert.ok(all(report).length === 2 && all(report).every((line) => !/without|at most/.test(line)));
  assert.equal(all({ ...open, unchecked: left(["end"], "inner") }).filter((line) => /without the last holes/.test(line)).length, 1); // the other plate's own end is stated
  assert.ok(all({ ...open, unchecked: left(["spacing"], "inner", "outer") }).every((line) => /, not in every row: at most /.test(line)));
  assert.match(boltedSaid("failure", { ...open, checks: [rest[0], ...out] }, ROW.bolted).rest.join("\n"), /Next is shear-out behind the holes in [^,]+, without the last holes, at no more than [\d,.]+ N\/mm\./);
  assert.deepEqual(modeBars(open).map((b) => b.left), modeBars(open).map((b) => (/^Shear-out /.test(b.words) ? "without the last holes" : "")));
  assert.ok(modeBars(open).some((b) => b.left) && !modeBars(report).some((b) => b.left));
  for (const line of [...all(open), ...modeBars(open).flatMap((b) => [b.words, b.left])]) assert.deepEqual(bannedIn(line), [], line);
});

test("a size found from the load is said first, with what decides it and the size beside it (ADR-0236 amendment 4)", () => {
  const report = ROW.report!, size = (over: Partial<BoltedSize>): BoltedSize => ({ kind: "size", path: "bolt.diameter", value: 9.874, unit: "mm", sense: "least", stated: null, first: "shear of the bolts", load: 250, load_unit: "N/mm",
    assumed_row: false, rows: [{ value: 7.9, failure: { load: 160, words: "shear of the bolts" } }, { value: 9.874, failure: { load: 250, words: "shear of the bolts" } }], rules_missed: [], ...over });
  const pin = boltedSizeView(size({}), report)!;
  assert.equal(pin.lead, "The bolt diameter has to be at least 9.874 mm to carry the 250 N/mm with no factor of safety applied" + onlyIf(36));
  assert.equal(pin.second, "What decides it is shear of the bolts.");
  assert.match(boltedSizeView(size({ stated: 8 }), report)!.rest[1], /^The 8 mm you gave is not enough\.$/);
  const pitch = boltedSizeView(size({ path: "layout.pitch", sense: "most", value: 45, over: 500, bolts: 12 }), report)!;
  assert.equal(pitch.lead, "The spacing across the load may be at most 45 mm to carry the 250 N/mm with no factor of safety applied" + onlyIf(36));
  assert.match(pitch.rest[1], /12 bolts in each row/);
  const count = boltedSizeView(size({ path: "rows.all.bolts", unit: "", value: 6, assumed_row: true, rows: [{ value: 5, failure: { load: 72000, words: "bearing" } }, { value: 6, failure: { load: 86400, words: "bearing" } }], load: 80000, load_unit: "N" }), report)!;
  assert.match(count.lead, /^6 bolts (?:in each row )?carry the 80,000 N with no factor of safety applied if each 36 mm of the width has 1 bolt, its strengths are the ones named here, the row is straight, /);
  assert.match(count.second!, /5 would fail at 72,000 N\.$/);
  assert.equal(boltedSizeView(size({ refused: "No value carries that load" }), report), null);
  // past the size found the plate parts between the holes: a stated size beyond that is not enough, and what was not checked is said
  const wide = boltedSizeView(size({ stated: 20, until: 14.5, not_checked: ["each outer plate"], asks: ["the outer plates' thickness"] }), report)!;
  assert.deepEqual(wide.rest, [FACTOR_MISSED, "Each outer plate is not checked. That needs the outer plates' thickness. It may need more than this.", "The 20 mm you gave is not enough.", "Above 14.5 mm it fails again."]);
  assert.match(boltedSizeView(size({ stated: 12, until: 14.5, not_checked: ["each outer plate"], asks: [] }), report)!.rest[2], /^The 12 mm you gave is enough for what is checked with no factor of safety applied, if that holds\.$/);
  const close = boltedSizeView(size({ path: "layout.pitch", sense: "most", value: 40, stated: 13, until: 15.2, over: 50, bolts: null }), report)!;
  assert.deepEqual(close.rest, [FACTOR_MISSED, "The 13 mm you gave is not enough.", "Across 50 mm no whole number of bolts carries it: fewer are too far apart, and more leave too little plate between the holes.", "Below 15.2 mm it fails again."]);
  assert.deepEqual(boltedSizeView(size({ assumptions: ["No width is stated, so every load is a total force and the net section is not worked.", "The bolts in one row share its load equally."] }), report)!.rest,
    [FACTOR_MISSED, "No width is stated, so every load is a total force and the net section is not worked."]);
});

test("each modulus is listed in its own unit, and a strength in the strengths', in every set of units", () => {
  const listed = (units: string) => Object.fromEntries(boltedValues({ ...ROWS.bolted, units, bolt: { ...ROWS.bolted.bolt as object, shear_strength: 95 } }, ROWS.report!).map((r) => [r.is, r.value]));
  for (const [units, unit] of [["US", "Msi"], ["SI", "GPa"], ["mm-MPa", "MPa"], ["psi", "psi"]]) {
    const values = listed(units), moduli = Object.keys(values).filter((is) => is.endsWith(": modulus"));
    assert.equal(moduli.length, 3); // the bolts' and both plates'
    for (const is of moduli) assert.match(values[is], new RegExp(`^[\\d.,]+ ${unit}$`), `${is}: ${values[is]}`);
  }
  assert.equal(listed("US")["Bolts: modulus"], "29 Msi"); // was "29 ksi", a thousandth of it
  assert.equal(listed("US")["Bolts: shear strength"], "95 ksi");
});

test("every bolted answer says what it takes for granted, so a wording that is missed is never silent", () => {
  const views = [DESIGN.report!, FORCE.report!].map(boltedMethod);
  for (const said of views) for (const words of ["one steady pull", "applied once", "every bolt in place and whole", "not staggered", "plain shank, not their thread", "round holes", "each plate of one thickness and one strength", "plates that touch", "room temperature"]) assert.ok(said.includes(words), words);
  assert.equal(bannedIn(TAKEN_FOR_GRANTED).length, 0);
});
