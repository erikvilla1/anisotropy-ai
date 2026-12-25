import { test } from "node:test";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { answeredAsk, asksOf, asksWhy, boltBars, boltedAnswers, boltedCompareView, boltedGraph, boltedNext, boltedSaid, boltedTitle, boltedValues, keptBolted, modeBars, mostLoaded, PATCH_NOT_TESTED, rowsTable, ruleRows, type BoltedAsks } from "../lib/bolted";
import { readBolted, readJoint, readRepair, routeStart } from "../lib/work-intent";
import { routeWorkspace } from "../lib/draft";
import { routeCadAsk } from "../lib/cad-chat";
import { bannedIn } from "../lib/studio-copy";
import { readBoltedApproval, readPlanOutput } from "../lib/studio-api";

// ADR-0236: a bolted joint's answer in words, bars and rows, from the engine's own reports (api/tests/test_bolted_planner.py writes them)
const fixture = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/planner/bolted-${name}.json`, import.meta.url), "utf-8"));
const approved = (name: string) => readBoltedApproval(fixture(name).approved);
const ROW = approved("row"), ROWS = approved("rows"), PATCH = approved("patch"), MISSING = approved("missing");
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
  for (const { report, bolted } of [ROW, ROWS, PATCH]) {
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
  assert.deepEqual(view.rest, ["At 6 mm a design rule is missed: edge distance."]);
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
