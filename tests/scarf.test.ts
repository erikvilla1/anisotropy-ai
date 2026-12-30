import { test } from "node:test";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { usedTitle } from "../lib/load-taken";
import { comparedName, CONFIRM_YES, confirmSaid, picked, scarfCheck, type ScarfShown, sideName, asksOf, asksWhy, keptLeft, keptScarf, leftOpen, lengthsTable, loadBars, scarfAnswers, scarfCompareView, scarfGraph, scarfNext, scarfSaid, scarfTitle, scarfUsed, scarfValues, SCARF_EXAMPLES, SCARF_START, FIRST, HOT_WET, STANDING, SIDES, LEAST, UPPER, FACTOR, CHECK, type ScarfAsks, type ScarfReport, type ScarfTable } from "../lib/scarf";
import { afterAnswer, afterUndo, allCount, answered, EMPTY_RECORD, isIn, isKind, keptRecord, KINDS, leavesAlone, mayCount, onlyAnEnergy, onlyAsks, outSaid, settles, takenOff, takenOffSaid, TAKES_OFF, together, withMessage, without, withUnworked, type FactorSaid, type ScarfRecord, type Waits } from "../lib/scarf-factors";
import { readJoint, readRepair, readScarf, routeStart } from "../lib/work-intent";
import { routeWorkspace } from "../lib/draft";
import { routeCadAsk } from "../lib/cad-chat";
import { bannedIn } from "../lib/studio-copy";
import { readPlanOutput, readScarfApproval, type UnreadPart } from "../lib/studio-api";

// ADR-0243 amendment 3: a flush scarf's answer in words, bars and rows, from the engine's own reports (api/tests/test_scarf_planner.py writes them)
const fixture = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/planner/scarf-${name}.json`, import.meta.url), "utf-8"));
const approved = (name: string) => readScarfApproval(fixture(name).approved);
const SLOPE = approved("slope"), LENGTH = approved("length"), PLATES = approved("plates"), COMPARE = approved("compare"), MISSING = approved("missing");
const ALL: ScarfAsks[] = ["strength", "length", "bond", "plies", "outside", "whole"];
const change = (report: ScarfReport, over: (r: ScarfReport) => void): ScarfReport => { const r = structuredClone(report); over(r); return r; };
const said = (s: { lead: string; second: string | null; rest: string[] }) => [s.lead, s.second ?? "", ...s.rest].join("\n");

test("a plan and its answer are read as the API writes them: a value missing or a comparison alone holds no report", () => {
  assert.equal(readPlanOutput(fixture("slope").proposed).kind, "scarf");
  assert.equal(MISSING.report, null);
  assert.match(MISSING.question!, /\?$/);
  assert.equal(COMPARE.report, null);
  assert.equal(Object.keys(COMPARE.compared).length, 1);
  assert.throws(() => readScarfApproval({ ...fixture("slope").approved, report: {} }));
  assert.throws(() => readScarfApproval({ ...fixture("slope").approved, scarf: null }));
});

test("the load leads as a calculation with what gives out first, and says what was checked, what was not and that a test broke lower", () => {
  const s = scarfSaid("strength", SLOPE.report!, SLOPE.scarf);
  assert.equal(s.lead, "By hand calculation it carries up to 781.9 N/mm in tension, an upper estimate, before a 90° ply cracks between its fibres in the laminate (skin) and the patch");
  assert.match(s.second!, /^That is 88\.9 % of what the laminate \(skin\) carries undamaged/);
  assert.ok(s.rest.includes("Checked: the bond in shear, every ply of the laminate (skin) and every ply of the patch."));
  const not = s.rest.find((l) => l.startsWith("Not checked: "))!;
  for (const words of ["plies coming apart", "the plies' shear through their own thickness, which can lower the load the bond fails at by several percent", "moisture and heat", "cover plies"]) assert.ok(not.includes(words), words);
  assert.deepEqual(s.rest.slice(0, 6), [FACTOR, UPPER, FIRST, HOT_WET, STANDING, SIDES]); // right under the load, before anything else
  // the four limits this page is released with: an upper estimate, how it read against the tests, the first failure not matched, two repairs only
  for (const words of ["upper estimate", "do not use it as the load the repair may carry", "only two published scarf repairs", "from one report", "hot and wet", "above the tested load every time, by enough to matter"]) assert.ok(UPPER.includes(words), words);
  for (const words of ["do not build to it", "only two published scarf repairs", "above the tested load every time", "can be too short"]) assert.ok(LEAST.includes(words), words);
  assert.match(FIRST, /^What gives out first is not proven either: .*plies coming apart, where this method had named a ply\.$/);
  assert.doesNotMatch(UPPER + LEAST + FIRST, /%|per ?cent|\d/); // the figures stay in our own records
  // one modulus a side: nothing is said of plies
  const plates = scarfSaid("strength", PLATES.report!, PLATES.scarf);
  assert.match(plates.lead, /^By hand calculation it carries up to 7,?920 lb\/in in tension, an upper estimate, before the laminate \(aluminium\) reaches its strength$/);
  assert.doesNotMatch(plates.rest.filter((l) => ![FACTOR, UPPER, FIRST, HOT_WET, STANDING, SIDES].includes(l)).join(" "), /plies coming apart|every ply/);
});

test("every load and length carries the caution, whatever was asked", () => {
  for (const a of [SLOPE, LENGTH, PLATES]) for (const asks of ALL) {
    const length = a === LENGTH && ["length", "strength", "whole"].includes(asks); // a load read too high is a length read too short
    assert.deepEqual(scarfSaid(asks, a.report!, a.scarf).rest.slice(0, 6), [FACTOR, length ? LEAST : UPPER, FIRST, HOT_WET, STANDING, SIDES], asks);
  }
  assert.deepEqual(scarfCompareView(COMPARE.compared["2"], COMPARE.scarf)!.rest.slice(0, 6), [FACTOR, UPPER, FIRST, HOT_WET, STANDING, SIDES]);
});

test("with none stated, every answer says once, first under the words, that no factor of safety is counted and how to state one", () => {
  assert.match(FACTOR, /^No factor of safety is counted here\. If your message has one, state it again/); // no reading of free text can be shown complete
  const bare = structuredClone(SLOPE.report!); bare.strength = null; // the shear in the bond alone, with no load it carries
  for (const report of [SLOPE.report!, bare]) for (const asked of [...ALL.map((a) => [a]), ["strength", "length"], ["bond", "whole", "outside"]] as ScarfAsks[][]) {
    const said = scarfAnswers(asked, report, SLOPE.scarf);
    assert.equal(said[0].rest[0], FACTOR, asked.join());
    assert.equal(said.flatMap((s) => s.rest).filter((l) => l === FACTOR).length, 1, asked.join());
    assert.equal(said.flatMap((s) => s.rest).filter((l) => l !== STANDING && /factor of safety|two published scarf repairs/.test(l)).length, report.strength ? 2 : 1, asked.join()); // the engine's own lines of the two are not said beside them
  }
  const none = structuredClone(COMPARE.compared["2"]);
  for (const r of none.rows!) Object.assign(r, { strength: null, load: null });
  for (const compared of [COMPARE.compared["2"], none]) assert.equal(scarfCompareView(compared, COMPARE.scarf)!.rest[0], FACTOR);
});

// amendment 5, on two alike plates worked by hand: the bond carries 35 MPa over 30 mm, 1050 N/mm, and the plate 1500 (VR-113, VR-114)
const LARGEST = approved("factor"), HELD = approved("factor-held"), NEEDS = approved("factor-length"), SLOPES = approved("factor-compare");
const COUNTED = `One factor of safety is counted: 2, on the load. The loads that parts give out at, and the bond's stress, are without it. ${CHECK}`;

test("the largest load with a factor of safety is the one it allows, and still an upper estimate", () => {
  const largest = scarfSaid("strength", LARGEST.report!, LARGEST.scarf);
  assert.equal(largest.lead, "By hand calculation, with the factor of safety of 2, it carries up to 525 N/mm in tension, an upper estimate");
  assert.match(largest.second!, /^Without the factor, the bond fails in shear at 1,050 N\/mm\./);
  for (const a of [LARGEST, HELD]) for (const asks of ALL) {
    const all = said(scarfSaid(asks, a.report!, a.scarf));
    assert.ok(all.includes(COUNTED), asks);
    assert.ok(!all.includes(FACTOR), asks);
    for (const line of [FIRST, HOT_WET]) assert.ok(all.includes(line), asks);
    assert.ok(all.includes(UPPER) || all.includes(LEAST), asks);
  }
});

test("a load that is carried without the factor of safety and not with it gets a no", () => {
  assert.equal(HELD.report!.strength!.holds, true); // without the factor, and never read once one is stated
  const no = scarfSaid("strength", HELD.report!, HELD.scarf);
  assert.equal(no.lead, "It does not keep the factor of safety of 2 at your 600 N/mm: with it the most is 525 N/mm");
  assert.ok(no.rest.includes("The margin of safety, with the factor in it, is −0.125."));
  assert.doesNotMatch(said(no), /times yours|carries your/);
  const at = (over: Partial<NonNullable<ScarfReport["strength"]>>, load = 600) => change(HELD.report!, (r) => { Object.assign(r.strength!, over); r.load = load; });
  const kept = scarfSaid("strength", at({ allows: 700, margin: 1 / 6, kept: true }), HELD.scarf);
  assert.match(kept.lead, /^What is checked keeps the factor of safety of 2 at your 600 N\/mm, but the most it allows, 700 N\/mm, is an upper estimate$/);
  assert.ok(kept.rest.includes("The margin of safety, with the factor in it, is 0.167. It comes from an upper estimate, so do not rely on it."));
  assert.match(scarfSaid("strength", at({ holds: false, margin: -0.5, allows: 525 }, 1100), HELD.scarf).lead, /^It does not carry your 1,100 N\/mm, even without the factor/);
  // a side's strength not stated: the margin is of what was checked alone, so none is given, and nothing says it is kept
  const open = scarfSaid("strength", at({ holds: null, kept: null, margin: 1 / 6, allows: 700 }), HELD.scarf);
  assert.match(open.lead, /not every strength is stated$/);
  assert.doesNotMatch(said(open), /margin of safety|keeps/);
});

test("a length carries the load times the factor of safety, and none is given where no length keeps it", () => {
  const needs = scarfSaid("length", NEEDS.report!, NEEDS.scarf);
  assert.equal(needs.lead, "By hand calculation 600 N/mm with the factor of safety of 1.5 needs a scarf at least 25.71 mm long, 8.57 to 1");
  assert.ok(needs.rest.some((l) => l.includes("for 900 N/mm, your load times the factor")));
  assert.match(lengthsTable(NEEDS.report!, NEEDS.scarf)!.caption, /with the factor of safety of 1\.5$/);
  assert.ok(scarfSaid("length", HELD.report!, HELD.scarf).rest.includes("Yours is 30 mm long, which is too short."));
  // the plate gives out at 1500: with a factor of 2 on 800 no length does it, and the bond's own length does not lead
  const none = change(NEEDS.report!, (r) => { r.load = 800; r.safety = { factor: 2, load: 800, needs: 1600 }; r.lengths.whole = null; Object.assign(r.strength!, { load: 1500, allows: 750, margin: -0.0625, kept: false }); });
  for (const asks of ["length", "strength", "whole"] as const) assert.equal(scarfSaid(asks, none, NEEDS.scarf).lead, "No scarf length carries 800 N/mm with the factor of safety of 2: the laminate itself gives out at 1,500 N/mm, and that takes 1,600");
  // no length at all: no strength is worked, and the factor is still named
  const nothing = change(none, (r) => { r.strength = null; r.bond = null; r.along = null; r.lengths.failure = null; r.lengths.elastic = null; });
  assert.match(scarfSaid("strength", nothing, NEEDS.scarf).lead, /^No scarf length carries 800 N\/mm with the factor of safety of 2/);
});

test("a factor of safety that is not counted is said so: not worked, left out of the reading, or gone with the scarf before", () => {
  const unworked = change(HELD.report!, (r) => { r.strength = null; r.not_checked = ["the factor of safety of 2: it is on the load the repair carries, which is not worked", "the load the repair carries: the adhesive's shear strength is not stated"]; });
  const all = said(scarfSaid("outside", unworked, HELD.scarf));
  assert.match(all, /The factor of safety of 2 is not counted: that needs/);
  assert.equal(all.match(/factor of safety of 2/g)!.length, 1);
  const held = change(SLOPE.report!, (r) => { r.load = 300; r.strength!.holds = true; r.strength!.reserve = 2.6; });
  const factors = [{ n: 1, quote: "a healthy margin", value: null, at: [], is: [] }], left = scarfSaid("strength", held, SLOPE.scarf, { factors });
  assert.equal(left.rest[0], 'No factor of safety is counted here. Stated and not counted: "a healthy margin" (no number with it). If it is meant too, the load is lower, and a length longer. Is it already in the load or a strength this answer uses? Say so with the buttons below, or leave it out if you do not want it. ' + CHECK);
  assert.doesNotMatch(left.lead, /carries your|keeps/);
  const both = scarfSaid("strength", change(HELD.report!, (r) => { Object.assign(r.strength!, { allows: 700, margin: 1 / 6, kept: true }); }), HELD.scarf, { factors });
  assert.doesNotMatch(both.lead, /keeps/);
  assert.match(both.rest[0], /^One factor of safety is counted: 2, on the load\..* Stated and not counted: "a healthy margin" \(no number with it\)\./);
  const ended = [{ n: 1, quote: "with a factor of 2", value: 2, at: [], is: [] }];
  assert.equal(scarfSaid("strength", SLOPE.report!, SLOPE.scarf, { ended }).rest[0], `Stated for the scarf before this one, and not carried over: 2 ("with a factor of 2"). ${FACTOR}`);
});

test("each row of a comparison counts the factor of safety, and so does the one that leads", () => {
  const compared = Object.values(SLOPES.compared)[0], view = scarfCompareView(compared, SLOPES.scarf)!;
  assert.equal(view.lead, "By hand calculation, with the factor of safety of 2, 12 to 1 carries the most in tension: 630 N/mm");
  assert.deepEqual(view.table!.rows.map((r) => [r.cells[2], r.cells[3]]), [["420", "840"], ["525", "1,050"], ["630", "1,260"]]);
  assert.deepEqual(view.rest.slice(0, 5), [COUNTED, "The factor is not kept at your load with 8 to 1 and 10 to 1.", UPPER, FIRST, HOT_WET]);
  assert.ok(view.table!.rows.every((r) => r.cells.length === view.table!.head.length));
  const factors = { ...compared, path: "safety.factor", unit: null, rows: [1.5, 2].map((value) => ({ ...compared.rows![1], value, safety: { factor: value }, strength: { ...compared.rows![1].strength!, allows: 1050 / value, kept: value < 1.75 } })) };
  const own = scarfCompareView(factors, SLOPES.scarf)!;
  assert.equal(own.lead, "By hand calculation a factor of 1.5 allows the most in tension: 700 N/mm");
  assert.deepEqual(own.rest.slice(0, 2), [`The factors of safety compared are counted on the load, one to a row: 1.5 and 2. None is on top of the 2 this scarf has. ${CHECK}`, "Your load is not carried with a factor of 2."]);
});

test("a comparison of factors names every one the load is not carried with, 1 too, and one no length carries is not a value missing", () => {
  const short = JSON.parse(readFileSync(new URL("./fixtures/scarf-factor-compare-short.json", import.meta.url), "utf-8"));
  const { not_even_at_one: one, no_length: none } = short;
  assert.equal(scarfCompareView(one.compared, one.scarf)!.rest[1], "Your 529.8 N/mm is not carried with any of them.");
  const some = scarfCompareView(none.compared, none.scarf)!;
  assert.equal(some.lead, "Only a factor of 1 has a length that carries your 300 N/mm: 317.3 mm");
  assert.deepEqual(some.rest.slice(0, 2), ["No scarf length looked at carries your 300 N/mm with a factor of 1.5 or a factor of 3.", `The factors of safety compared are counted on the load, one to a row: 1, 1.5 and 3. ${CHECK}`]);
  assert.doesNotMatch([some.lead, some.second, ...some.rest].join("\n"), /not counted|without the adhesive's shear strength/);
  const all = scarfCompareView({ ...none.compared, rows: none.compared.rows.slice(1) }, none.scarf)!;
  assert.equal(all.lead, "No scarf length looked at carries your 300 N/mm with any of them");
  const thickness = { ...none.compared, path: "adhesive.thickness", unit: "mm", rows: none.compared.rows.map((r: object) => ({ ...r, safety: { factor: 2, load: 300 } })) };
  assert.equal(scarfCompareView(thickness, none.scarf)!.rest[0], "No scarf length looked at carries your 300 N/mm with the factor of safety of 2 at 1.5 mm or 3 mm.");
  // a stress over a laminate whose thickness is compared is 200, 600 and 2,400 N/mm: no one number is said of them, with a factor or without one
  const { stress_over_thickness: over, stress_over_thickness_plain: plain } = short;
  assert.match(scarfCompareView(over.compared, over.scarf)!.rest[0], /^No scarf length looked at carries your load with the factor of safety of 2 at /);
  for (const report of [plain.report, null]) assert.doesNotMatch(JSON.stringify(scarfCompareView(plain.compared, plain.scarf, report)), /your [\d,.]+ N\/mm/i);
  const bond = { ...over.compared, path: "adhesive.shear_strength", unit: "MPa", rows: over.compared.rows.map((r: { safety: object }) => ({ ...r, safety: { ...r.safety, load: 600 } })) };
  assert.match(scarfCompareView(bond, over.scarf)!.rest[0], /carries your 600 N\/mm/);
  const unstated = { ...none.compared, rows: none.compared.rows.map((r: { not_checked: string[] }) => ({ ...r, strength: null, needed: null, not_checked: [...r.not_checked, "the load the repair carries: the adhesive's shear strength is not stated"] })) };
  assert.equal(scarfCompareView(unstated, none.scarf)!.second, "No load it carries can be worked without the adhesive's shear strength.");
});

test("a load stated is held or not held, and never said to hold where a strength is not stated", () => {
  const at = (load: number, holds: boolean | null) => change(SLOPE.report!, (r) => { r.load = load; r.strength!.holds = holds; r.strength!.reserve = r.strength!.load / load; });
  const held = scarfSaid("strength", at(300, true), SLOPE.scarf);
  assert.equal(held.lead, "What is checked carries your 300 N/mm, but the load worked, 781.9 N/mm, is an upper estimate");
  assert.match(held.second!, /^At 781\.9 N\/mm a 90° ply cracks between its fibres/);
  assert.ok(held.rest.includes("The load worked is 2.61 times yours. Do not count that as a margin."));
  assert.match(scarfSaid("strength", at(900, false), SLOPE.scarf).lead, /^It does not carry your 900 N\/mm: at 781\.9 N\/mm a 90° ply cracks/);
  const open = scarfSaid("strength", at(300, null), SLOPE.scarf).lead;
  assert.match(open, /not every strength is stated$/);
  assert.doesNotMatch(open, /holds/);
});

test("no line reads as a plain yes to a load or a length, whatever was asked", () => {
  const held = change(SLOPE.report!, (r) => { r.load = 300; r.strength!.holds = true; r.strength!.reserve = r.strength!.load / 300; });
  const whole = LENGTH.report!.lengths.whole!;
  const longer = change(LENGTH.report!, (r) => { r.shape.found = false; r.shape.length = whole.length * 2; r.strength!.holds = true; r.strength!.reserve = 1.2; });
  const steep = change(LENGTH.report!, (r) => { r.lengths.whole = { ...whole, any: true }; });
  for (const [report, table] of [[held, SLOPE.scarf], [longer, LENGTH.scarf], [steep, LENGTH.scarf]] as const) for (const asks of ALL) {
    const words = said(scarfSaid(asks, report, table));
    assert.doesNotMatch(words, /\bholds your\b|^That is [\d.]+ times your load|which is longer\.|\bis safe\b/m, asks);
    for (const line of words.split("\n").filter((l) => /\bcarries (?:up to|your|\d)/.test(l))) assert.match(line, /upper estimate|^No (?:scarf )?length/, line);
  }
  assert.match(said(scarfSaid("length", longer, LENGTH.scarf)), /which is longer than that, but this does not show it is enough\./);
  assert.match(scarfSaid("length", steep, LENGTH.scarf).lead, /^By hand calculation even the steepest scarf looked at, .* but the load worked is an upper estimate$/);
});

test("the length a load needs leads, as the shortest on paper, with the bond's own beside it and why they differ", () => {
  const s = scarfSaid("length", LENGTH.report!, LENGTH.scarf);
  assert.equal(s.lead, "By hand calculation 380 N/mm needs a scarf at least 11.18 mm long, 5.37 to 1");
  assert.equal(s.second, "The bond decides it.");
  assert.ok(s.rest.includes("This is the shortest that works on paper, with nothing in hand, so a real repair needs a margin."));
  assert.ok(s.rest.some((l) => /^To keep the bond elastic it takes 12\.81 mm \(6\.16 to 1\)\.$/.test(l)));
  assert.equal(scarfSaid("strength", LENGTH.report!, LENGTH.scarf).lead, s.lead, "a length that was searched for is the answer to its strength too");
  const plies = change(LENGTH.report!, (r) => { r.lengths.whole = { length: 141, slope: 68, angle: 0.84, any: false }; });
  assert.equal(scarfSaid("length", plies, LENGTH.scarf).second, "The bond alone needs only 11.18 mm (5.37 to 1). By this calculation the longer scarf also keeps the laminate and the patch under their strength.");
  const never = change(LENGTH.report!, (r) => { r.lengths.whole = null; r.load = 900; });
  assert.match(scarfSaid("length", never, LENGTH.scarf).lead, /^No scarf length carries 900 N\/mm: the laminate itself gives out at 879\.4 N\/mm$/);
  assert.equal(scarfSaid("length", SLOPE.report!, SLOPE.scarf).lead, "The length depends on the load");
});

test("the bond's peak is said with its place and its load; yielded from end to end, no peak is made up", () => {
  assert.equal(scarfSaid("bond", PLATES.report!, PLATES.scarf).lead, "The bond's shear stress peaks at 4.5 ksi, at the patch's thin edge");
  assert.equal(scarfSaid("bond", PLATES.report!, PLATES.scarf).rest[6], "The repair gives out before that: at 7,920 lb/in the laminate (aluminium) reaches its strength.");
  const s = scarfSaid("bond", SLOPE.report!, SLOPE.scarf);
  assert.equal(s.lead, "The bond is at its strength, 34 MPa, along the whole scarf");
  assert.match(s.second!, /the most the bond takes\.$/);
  assert.equal(scarfGraph("bond", SLOPE.report!), "bond");
  assert.equal(scarfGraph("strength", SLOPE.report!), "loads");
  assert.equal(scarfGraph("outside", SLOPE.report!), null);
});

test("plies are named with their count from the bottom, and the bars run from the lowest load, the first to give out marked", () => {
  const s = scarfSaid("plies", SLOPE.report!, SLOPE.scarf);
  assert.match(s.lead, /^A 90° ply cracks between its fibres in the laminate \(skin\) first, at 781\.9 N\/mm$/);
  assert.match(s.second!, /^It is ply 4, counted from the bottom, 35\.8 mm from the patch's thin edge\.$/);
  assert.equal(scarfSaid("plies", LENGTH.report!, LENGTH.scarf).lead, "The bond fails before any ply does");
  const bars = loadBars(SLOPE.report!, SLOPE.scarf);
  assert.deepEqual(bars.map((b) => b.load), [...bars.map((b) => b.load)].sort((a, b) => a - b));
  assert.deepEqual(bars.filter((b) => b.strong).map((b) => b.words), ["The laminate (skin): first ply", "The patch: first ply"]);
  assert.equal(bars.length, 6);
});

test("several slopes are set side by side with the one that carries the most", () => {
  const view = scarfCompareView(COMPARE.compared["2"], COMPARE.scarf)!;
  assert.equal(view.lead, "By hand calculation 40 to 1 carries the most in tension: 802 N/mm");
  assert.equal(view.second, "The least is 707.2 N/mm, at 10 to 1.");
  assert.equal(view.table.rows.length, 3);
  for (const r of view.table.rows) assert.equal(r.cells.length, view.table.head.length);
  assert.equal(view.table.rows[0].cells.at(-1), "The bond fails in shear");
  assert.equal(view.graph!.series[0].points.length, 3);
  assert.equal(scarfCompareView({ path: "scarf.slope", refused: "no" }, COMPARE.scarf), null);
});

test("a comparison in compression says so, and a push is written by its size and its way, not as a number below zero", () => {
  const compared = structuredClone(COMPARE.compared["2"]);
  for (const r of compared.rows!) r.direction = "compression";
  const pushed = scarfCompareView(compared, COMPARE.scarf)!;
  assert.match(pushed.lead, /carries the most in compression/);
  assert.match(pushed.method!, /static load in compression/);
  const loads = { ...compared, path: "applied.load", unit: "N/mm", rows: compared.rows!.slice(0, 2).map((r, k) => ({ ...r, value: k ? -500 : 500, direction: k ? "compression" as const : "tension" as const })) };
  const both = scarfCompareView(loads, COMPARE.scarf)!;
  assert.match(both.lead, /500 N\/mm in compression carries the most/);
  assert.doesNotMatch(JSON.stringify([both.lead, both.second, both.table]), /[-−]500/);
  const values = scarfValues({ ...SLOPE.scarf, applied: { load: -500, direction: "compression" } }, SLOPE.report);
  assert.ok(values.some((v) => v.is === "Load" && v.value === "500 N/mm") && values.some((v) => v.is === "Direction" && v.value === "compression"));
});

test("a comparison says what each value leaves out, once where it is so at every value", () => {
  const compared = structuredClone(COMPARE.compared["2"]), rest = () => scarfCompareView(compared, COMPARE.scarf)!.rest.join("\n");
  assert.match(rest(), /^Not checked: plies coming apart; the plies' shear through their own thickness, which can lower the load the bond fails at by several percent; moisture and heat, beyond the values you state; cover plies\.$/m);
  compared.rows![0].assumptions!.push("The patch is 3 mm thick in a cut 2 mm deep, so it is not flush.");
  compared.rows![2].not_checked!.push("the patch's own strength, which is not stated");
  assert.match(rest(), /The patch is not flush with the surface at 10 to 1\./);
  assert.match(rest(), /Not checked: .*the patch's own strength, which is not stated \(at 40 to 1\)/);
  assert.doesNotMatch(scarfCompareView(COMPARE.compared["2"], COMPARE.scarf, SLOPE.report)!.rest.join("\n"), /Not checked/);
});

test("a patch that is what was removed but for a few values is said so, and stays a repair", () => {
  const table = { ...SLOPE.scarf, patch: { as_laminate: true, F2t: 40 } }, values = scarfValues(table, SLOPE.report);
  assert.ok(values.some((v) => v.is === "The patch otherwise" && v.value === "what was removed, put back"));
  assert.ok(values.some((v) => /patch: strength across the fibres, tension/i.test(v.is) && v.value === "40 MPa"));
  assert.ok(!values.some((v) => /as_laminate|both|true/.test(`${v.is} ${v.value}`)));
  assert.match(scarfTitle({ ...table, patch: { as_laminate: true, layup: "[0]8" } }, SLOPE.report), /^Scarf repair/);
});

test("a longer scarf is not said to carry the load where it carries less", () => {
  const whole = LENGTH.report!.lengths.whole!;
  const longer = change(LENGTH.report!, (r) => { r.shape.found = false; r.shape.length = whole.length * 2; r.strength!.holds = false; r.strength!.load = 300; r.assumptions.push("A longer scarf is not always a stronger one here: work it again."); r.lengths.adherend = { ...whole, any: false }; });
  const words = said(scarfSaid("length", longer, LENGTH.scarf));
  assert.match(words, /which is longer, but it carries less: 300 N\/mm\./);
  assert.match(words, /can even lower the load: work any other length again/);
  const unstated = change(SLOPE.report!, (r) => { r.strength = null; r.not_checked.unshift("the load the repair carries: the adhesive's shear strength is not stated", "the laminate's strength, though it is stated: that load is needed for it"); });
  assert.match(said(scarfSaid("strength", unstated, SLOPE.scarf)), /the laminate's strength, which needs that load/);
});

test("values carry the units they were read in, and the lengths a row each", () => {
  const values = new Map(scarfValues(PLATES.scarf, PLATES.report).map((r) => [r.is, r.value]));
  assert.equal(values.get("The laminate (aluminium): modulus"), "10.3 Msi");
  assert.equal(values.get("Adhesive: shear modulus"), "90 ksi");
  assert.equal(values.get("Cure temperature"), "250 °F");
  assert.equal(new Map(scarfValues(SLOPE.scarf, SLOPE.report).map((r) => [r.is, r.value])).get("The patch"), "what was removed, put back");
  const table = lengthsTable(LENGTH.report!, LENGTH.scarf)!;
  assert.ok(table.rows.every((r) => r.cells.length === table.head.length));
  assert.equal(table.rows.filter((r) => r.own).length, 1);
});

test("what is said twice is said once, what comes next is not what was asked, and nothing banned is said", () => {
  const twice = scarfAnswers(["strength", "whole", "bond"], SLOPE.report!, SLOPE.scarf);
  assert.equal(twice.length, 2);
  assert.equal(twice.flatMap((s) => s.rest).filter((l) => l === UPPER).length, 1);
  for (const asks of ALL) assert.ok(!scarfNext(SLOPE.report!, [asks]).some((q) => q.asks === asks));
  assert.deepEqual(asksOf("nonsense"), "whole");
  assert.deepEqual(keptScarf({ scarf: [] }), {});
  assert.equal(scarfTitle(SLOPE.scarf, SLOPE.report), "Scarf repair, 25 to 1");
  assert.equal(scarfTitle(PLATES.scarf, PLATES.report), "Scarf, 20 to 1");
  const every = [SLOPE, LENGTH, PLATES].flatMap((a) => ALL.map((asks) => said(scarfSaid(asks, a.report!, a.scarf))));
  assert.deepEqual(bannedIn([...every, ...SCARF_START, ...SCARF_EXAMPLES.map((x) => x.say)].join("\n")), []);
  for (const text of every) assert.doesNotMatch(text, /undefined|null|NaN|proven safe/);
});

test("a flush scarf goes to its own page from every start; steps, bolts and outside patches keep theirs", () => {
  for (const text of ["set up a scarf repair", "scraf repair", "a scarf joint", "A 3 mm carbon skin with a 40 mm hole gets a flush scarf repair, 20:1, adhesive 0.15 mm. What load does it take?",
    "Flush repair in a 16-ply skin, [45/0/-45/90]2s, tapered half an inch per ply.", "Design a flush scarf repair for a 3 mm carbon skin with a 40 mm hole, adhesive shear strength 35 MPa and 0.15 mm thick.",
    "Two 0.12 in adherends in a 1:20 scarf joint, adhesive 0.008 in with 90 ksi shear modulus: where does the bond's stress peak?", ...SCARF_EXAMPLES.map((x) => x.say)]) {
    assert.ok(readScarf(text), text);
    assert.equal(readRepair(text), null, text);
    assert.equal(readJoint(text), null, text);
    assert.deepEqual(routeStart(text), { route: "set-up", kind: "scarf" }, text);
    assert.deepEqual(routeWorkspace(text, { modelReads: true, plates: true }), { route: "workspace-open", target: "fea" }, text);
  }
  for (const text of ["what is a scarf repair?", "what is a scarf joint"]) { assert.equal(readScarf(text), "about", text); assert.equal(routeStart(text).route, "general", text); }
  for (const text of ["a scarf modelled as six steps of 10 mm", "a stepped patch repair of a skin", "an external patch with scarfed edges", "a flush patch repair, 4 plies deep", "a bolted scarf joint, four rows of bolts", "a wing with a 1:20 taper", "a tapered wing spar repair"]) assert.equal(readScarf(text), null, text);
  assert.deepEqual(routeCadAsk("a scarf repair of a carbon skin", null, { blank: true, pending: false, plates: true }), { route: "cad-section", target: "scarf" });
});

test("a question of why or of a word goes to our pages; one about this scarf is worked", () => {
  for (const text of ["Why does a longer scarf carry more?", "what is a scarf ratio?", "explain the feather edge"]) assert.ok(asksWhy(text), text);
  for (const text of ["What does this calculation leave out for a real repair?", "Which ply goes first, and is it in the skin or the patch?", "why not 30 to 1?"]) assert.ok(!asksWhy(text), text);
});

// ADR-0243 amendment 6: a number an answer left out stays said until the scarf's values have it in them, the scarf is stated anew, or the engineer leaves it out
const LOWERED = { quote: "The laminate's strength is factored by 0.8", reason: "not_used", needs: { "laminate.tension_strength": [400] } };
const TABLE = { units: "mm-MPa", laminate: { thickness: 3, modulus: 60000, tension_strength: 500 }, adhesive: { shear_strength: 35 } };
const describes = (stated: object[], whole = false) => [{ tool: "describe", change: { stated, whole } }];

test("a number left out stays open through a factor of safety and a change of the slope, and ends when the value has it, on a scarf stated anew, or at the engineer's word", () => {
  const first = leftOpen([LOWERED], describes([], true), [], TABLE), open = [{ quote: LOWERED.quote, needs: LOWERED.needs }];
  assert.deepEqual(first, open);
  const second = leftOpen([], describes([{ path: "safety.factor", value: 1.5 }]), first, { ...TABLE, safety: { factor: 1.5 } });
  assert.deepEqual(second, open); // the fault: 1,000 N/mm where 800 is right, with nothing said
  assert.deepEqual(leftOpen([], describes([{ path: "scarf.slope", value: 25 }]), second, { ...TABLE, scarf: { slope: 25 } }), open);
  assert.deepEqual(leftOpen([], [{ tool: "answer", change: { asks: "strength" } }], second, TABLE), open);
  const lowered = { ...TABLE, laminate: { ...TABLE.laminate, tension_strength: 400 } };
  assert.deepEqual(leftOpen([], describes([{ path: "both.tension_strength", value: 400 }]), second, lowered), []);
  assert.deepEqual(leftOpen([], describes([{ path: "both.tension_strength", value: 450 }]), second, { ...TABLE, laminate: { ...TABLE.laminate, tension_strength: 450 } }), open);
  assert.deepEqual(leftOpen([], describes([], true), second, TABLE), []);
  assert.deepEqual(leftOpen([LOWERED], [], second, TABLE), open); // said again, it is one
  const unknown = { quote: "Factored by 0.8", reason: "not_used" };
  assert.deepEqual(leftOpen([], describes([]), leftOpen([unknown], [], [], TABLE), lowered), [{ quote: unknown.quote }]);
  assert.deepEqual(leftOpen([{ quote: "an SF of 1.5", reason: "no_factor" }, { quote: "It is 3 mm", reason: "held_already", needs: {} }, { quote: "a picture", reason: "not_offered" }], [], [], TABLE), []);
  assert.deepEqual(leftOpen([{ quote: "a factor of safety of 2", reason: "factor_stated" }], [], [], TABLE), [], "a factor of safety is on the record, not here");
  const share = { quote: "1.5 on it", reason: "not_used", needs: { "safety.factor": [1.5] } };
  assert.equal(leftOpen([], [], leftOpen([share], [], [], TABLE), { ...TABLE, safety: { factor: 2 } }).length, 1);
  assert.equal(leftOpen([], [], leftOpen([share], [], [], TABLE), { ...TABLE, safety: { factor: 1.5 } }).length, 0);
  const patch = { quote: "The patch by 0.8", reason: "not_used", needs: { "patch.tension_strength": [400] } };
  assert.equal(leftOpen([patch], [], [], lowered).length, 0);
  assert.equal(leftOpen([patch], [], [], { ...lowered, patch: { tension_strength: 500 } }).length, 1);
  assert.deepEqual(keptLeft({ scarf: TABLE, left: open }), open);
  assert.deepEqual(keptLeft({ left: [{ quote: "x", needs: 3 }, null, "y"] }), [{ quote: "x" }]);
  assert.deepEqual(keptLeft(null), []);
});

test("while a number is left out every answer and comparison says so first and leads without a yes", () => {
  const note = { left: [{ quote: LOWERED.quote, needs: LOWERED.needs }] }, yes = /carries your|keeps the factor|What is checked|times yours|margin of safety/;
  const loads = change(SLOPE.report!, (r) => { r.load = 300; r.strength!.holds = true; r.strength!.reserve = 2.6; });
  const held = change(loads, (r) => { r.safety = { factor: 1.5, load: 450, needs: 450 }; Object.assign(r.strength!, { allows: 521.3, margin: 0.74, kept: true }); });
  const unknown = change(loads, (r) => { r.strength!.holds = null; }), unkept = change(held, (r) => { r.strength!.holds = null; r.strength!.kept = null; });
  for (const report of [SLOPE.report!, LENGTH.report!, loads, held, unknown, unkept]) for (const asks of ALL) {
    const s = scarfSaid(asks, report, SLOPE.scarf, note);
    assert.match(s.rest[0], /^Not in these values: "The laminate's strength is factored by 0\.8"\. If it lowers a strength, the load can read too high, and a length too short\. State the value with it counted, or say "leave it out"\.$/);
    if (asks !== "outside" && !/^The length depends on/.test(s.lead)) assert.match(s.lead, /^Without part of what you wrote, /, s.lead); // a lead with no result holds nothing back
    assert.doesNotMatch(said(s), yes);
  }
  assert.match(scarfSaid("strength", loads, SLOPE.scarf).lead, /^What is checked carries your 300/); // with nothing open it says it
  assert.match(scarfSaid("strength", held, SLOPE.scarf).lead, /^What is checked keeps the factor/);
  const any = change(LENGTH.report!, (r) => { r.lengths.whole!.any = true; });
  assert.doesNotMatch(said(scarfSaid("length", any, LENGTH.scarf, note)), /carries|keeps/);
  const view = scarfCompareView(Object.values(COMPARE.compared)[0], COMPARE.scarf, null, note)!;
  assert.match(view.lead, /^Without part of what you wrote, by hand calculation/);
  assert.match(view.rest[0], /^Not in these values: /);
  assert.match(scarfSaid("strength", SLOPE.report!, SLOPE.scarf, { left: [{ quote: "Factored by 0.8" }] }).rest[0], /State the scarf again with it counted, or say "leave it out"\.$/);
});

test("a fracture energy is named as not used in its own words on every answer until it is left out, and is never a value to state again", () => {
  const unread = [{ quote: "GIc = 0.3 N/mm", reason: "fracture_energy" as const }], energy = { quote: "GIc = 0.3 N/mm", energy: true as const };
  assert.deepEqual(leftOpen(unread, [], [], SLOPE.scarf), [energy]);
  assert.deepEqual(keptLeft({ left: [energy] }), [energy]);
  const line = 'Not used: "GIc = 0.3 N/mm". This calculation takes no fracture energy or toughness. If that is your load, say "the load is" and the figure, or say "leave it out".';
  const s = scarfSaid("strength", SLOPE.report!, SLOPE.scarf, { left: [energy] });
  assert.equal(s.rest[0], line); assert.match(s.lead, /^Without part of what you wrote, /);
  const both = scarfSaid("strength", SLOPE.report!, SLOPE.scarf, { left: [{ quote: "Factored by 0.8" }, energy] });
  assert.match(both.rest[0], /^Not in these values: "Factored by 0\.8"\./); assert.equal(both.rest[1], line);
  const only = "Set the peel fracture energy to 0.3 N/mm.", held = withMessage(EMPTY_RECORD, only), said = [{ quote: only.slice(0, -1), reason: "fracture_energy" as const }];
  const now = onlyAnEnergy(held, only, said, [held.unworked[0].n])!;
  assert.deepEqual([now.left, now.unworked], [[{ quote: only.slice(0, -1), energy: true }], []]);
  for (const text of [`${only} Make the slope 30 to 1.`, `${only} Does it hold?`, `${only} The factor of safety stays.`]) assert.equal(onlyAnEnergy(held, text, said, []), null, text);
  assert.equal(onlyAnEnergy(held, only, [], []), null);
});

test("an answer to whether a figure is the load or an energy is said of the figure", () => {
  const one = "Is 0.4 N/mm the load, or a fracture energy?", many = "Are 0.3 N/mm and 0.5 N/mm the loads, or fracture energies?";
  for (const say of ["the load", "It's the load.", "load", "The applied load", "that is the load, thanks"]) assert.match(picked(one, say), /^0\.4 N\/mm is the load\./, say);
  for (const say of ["a fracture energy", "It is the fracture energy", "energy", "toughness", "GIc"]) assert.equal(picked(one, say), "0.4 N/mm is a fracture energy.", say);
  assert.equal(picked(one, "a fracture energy. The load is 300 N/mm"), "0.4 N/mm is a fracture energy. The load is 300 N/mm");
  assert.equal(picked(many, "loads"), "0.3 N/mm and 0.5 N/mm are loads."); assert.equal(picked(many, "fracture energies"), "0.3 N/mm and 0.5 N/mm are fracture energies.");
  for (const as of ["neither", "yes", "the load is 300 N/mm", "energy per area of what?"]) assert.equal(picked(one, as), as);
});

test("only a whole message that leaves a number out ends it, the one it can mean, and where that cannot be told it takes nothing", () => {
  const left = [{ quote: "The laminate's strength is factored by 0.8" }, { quote: "reduced by 20 % when wet" }], record: ScarfRecord = { ...EMPTY_RECORD, left };
  const leaves = (say: string, of = record) => { const w = takenOff(say, of); return w && w !== "which" && "left" in w ? w.left : w; };
  for (const say of ["leave it out", "Leave it out.", "Please leave them out", "ok, leave that out", "ignore it", "Leave these out, thanks"]) { assert.equal(leaves(say), "which", say); assert.equal(leaves(say, { ...record, left: [left[1]] }), left[1], say); }
  for (const say of ["leave out the 0.8", "leave the 0.8 out", "ignore the 0.8", "Leave out the 0.8 factor."]) assert.equal(leaves(say), left[0], say);
  assert.equal(leaves("leave out the 20 % reduction"), left[1]);
  for (const say of ["leave out the patch", "leave it out and make the slope 25 to 1", "leave out the 0.8 and use 400 MPa", "leave out the 0.7", "What load does it carry?", "leave the slope", "do not leave it out", "do not ignore it"]) assert.equal(leaves(say), null, say);
  assert.equal(takenOff("leave it out", EMPTY_RECORD), null);
  assert.equal(takenOffSaid({ left: left[0] }), 'Left out, as you said: "The laminate\'s strength is factored by 0.8".');
});

test("under every answer and every comparison, whatever the message says: what it lowers or a factor counts only where the answer names it, and which part and direction each value was read for is to be checked", () => {
  assert.match(STANDING, /^A strength your message lowers, or a factor of safety in it, counts only where this answer names it/);
  assert.match(SIDES, /^Check each value under Values: .*wrong part.*wrong direction.*load read too high, or the length too short\.$/);
  for (const line of [STANDING, SIDES]) for (const a of [SLOPE, PLATES, LENGTH]) for (const asks of ["whole", "strength", "bond", "plies", "length", "outside"] as const) assert.equal(scarfSaid(asks, a.report!, a.scarf).rest.filter((l) => l === line).length, 1, asks);
  assert.equal(scarfCompareView(COMPARE.compared["2"], COMPARE.scarf)!.rest.filter((l) => l === STANDING || l === SIDES).length, 2);
});

// amendment 6: the record of every factor of safety stated. What a message states and where the plan counted it is what the API sends; the oracle here is the
// script's own list of what was stated and what the plan counted, never the code under test
type Message = { stated?: [value: number | null, at: string[], more?: { compared?: boolean; quote?: string }][]; set?: Record<string, number>; whole?: boolean; unworked?: boolean; compare?: string };
const stating = (m: Message): UnreadPart[] => (m.stated ?? []).map(([value, at, more], k) => ({ quote: more?.quote ?? `factor ${value ?? "x"} place ${k + 1}`, reason: "factor_stated", factor: { value, at, compared: !!more?.compared } }));
const withValues = (table: ScarfTable, set: Record<string, number> = {}): ScarfTable => Object.entries(set).reduce((t, [path, value]) => { const [of, key] = path.split("."); return { ...t, [of]: { ...(t[of] as object | undefined), [key]: value } }; }, table);
type Talk = { table: ScarfTable; record: ScarfRecord; ended: ScarfRecord["factors"] };
const START: Talk = { table: {}, record: EMPTY_RECORD, ended: [] };
/** A conversation as the page runs it. */
function talk(messages: Message[], from: Talk = START): Talk {
  return messages.reduce((t, m) => {
    if (m.unworked) return { ...t, record: withUnworked(t.record, stating(m)), ended: [] };
    const table = withValues(m.whole ? { units: "mm-MPa" } : t.table, m.set), steps = [{ tool: "describe", change: { whole: m.whole ?? Object.keys(t.table).length === 0, stated: Object.keys(m.set ?? {}).map((path) => ({ path })) } }, ...(m.compare ? [{ tool: "compare", change: { path: m.compare } }] : [])];
    return { table, ...afterAnswer(t.record, stating(m), steps, table, t.table) };
  }, from);
}
/** The record's line, with the engine's own word for the factor the table has. */
const lineOf = (t: Talk) => scarfSaid("strength", change(LARGEST.report!, (r) => { const factor = (t.table.safety as { factor: number } | undefined)?.factor; r.safety = factor && factor > 1 ? { factor } : undefined; }), t.table, { ...t.record, ended: t.ended }).rest.find((l) => /factors? of safety (?:is|are) counted|Stated and not counted|No factor of safety/.test(l) && l !== STANDING)!;
const notCounted = (t: Talk) => /Stated and not counted: (.*?)\. If (?:it is|they are) meant/.exec(scarfSaid("strength", SLOPE.report!, t.table, t.record).rest.join("\n"))?.[1] ?? "";
const F = (value: number): Message => ({ stated: [[value, ["safety.factor"]]], set: { "safety.factor": value } });
const SCARF: Message = { set: { "scarf.slope": 20, "laminate.tension_strength": 600, "applied.load": 300 }, whole: true };

test("a factor of safety that another took the place of stays named, whatever the numbers come to", () => {
  for (const [a, b, c] of [[1.25, 1.2, 1.5], [1.5, 2, 3], [1.25, 1.6, 2], [1.5, 1.5, 2.25], [2, 2, 2]]) {
    const t = talk([SCARF, F(a), F(b), F(c)]);
    assert.equal(notCounted(t), `${a} ("factor ${a} place 1"); ${b} ("factor ${b} place 1")`, `${a}, ${b}, ${c}`);
    assert.equal(allCount(t.record), `Use a factor of safety of ${Number((a * b * c).toPrecision(6))} for all of them`);
  }
});

test("a factor left out stays named through a slope, a load or a strength that happens to be the old one divided by it", () => {
  const out = (value: number): Message => ({ stated: [[value, []]] });
  for (const [value, set] of [[2, { "scarf.slope": 10 }], [1.25, { "scarf.slope": 16 }], [2, { "applied.load": 150 }], [2, { "laminate.tension_strength": 300 }]] as const) {
    const t = talk([SCARF, F(1.5), out(value), { set: { ...set } }, { set: { "adhesive.thickness": 0.2 } }]);
    assert.equal(notCounted(t), `${value} ("factor ${value} place 1")`);
    assert.match(lineOf(t), /^One factor of safety is counted: 1\.5 \("factor 1\.5 place 1"\), on the load\./, JSON.stringify(set)); // the table's own
  }
});

test("a factor in a strength or a load leaves with it, and one compared is out from the next answer on", () => {
  const strong = talk([SCARF, { stated: [[1.2, ["laminate.tension_strength", "patch.tension_strength"]]], set: { "laminate.tension_strength": 500 } }]);
  assert.match(lineOf(strong), /^One factor of safety is counted: 1\.2 \("factor 1\.2 place 1"\), in the strength in tension of the laminate and the strength in tension of the patch\. None is on the load\. Check this/);
  assert.equal(notCounted(strong), "");
  for (const value of [600, 500]) assert.equal(notCounted(talk([{ set: { "both.tension_strength": value, "laminate.tension_strength": value } }], strong)), '1.2 ("factor 1.2 place 1")', "stated anew, the same number too");
  const load = talk([SCARF, { stated: [[1.5, ["applied.load"]]] }]);
  assert.match(lineOf(load), /^One factor of safety is counted: 1\.5 \("factor 1\.5 place 1"\), in the load\. Check this/);
  assert.equal(notCounted(talk([{ set: { "applied.load": 400 } }], load)), '1.5 ("factor 1.5 place 1")');
  const compared = talk([SCARF, { stated: [[2, [], { compared: true }], [3, [], { compared: true }]] }]);
  assert.equal(notCounted(compared), "");
  assert.match(lineOf(compared), /^No factor of safety is counted here\. Compared, and not in this load: 2 .*; 3 /);
  const next = talk([{ set: { "scarf.slope": 30 } }], compared);
  assert.equal(notCounted(next), '2 ("factor 2 place 1"); 3 ("factor 3 place 2")');
  assert.equal(allCount(next.record), null, "values compared are not one factor");
  assert.equal(notCounted(talk([SCARF, { stated: [[1.2, ["patch.no_such_value"]]] }])), '1.2 ("factor 1.2 place 1")', "a value the scarf does not have counts nothing");
});

test("only the engineer takes a factor off the record: another scarf, one tap for all as one, or the button of each", () => {
  const three = talk([SCARF, F(1.25), F(1.2), F(1.5)]);
  const anew = talk([{ ...SCARF }], three);
  assert.deepEqual([anew.record.factors, anew.ended.map((f) => f.value)], [[], [1.25, 1.2, 1.5]]);
  assert.match(lineOf(anew), /^Stated for the scarf before this one, and not carried over: 1\.25 .*; 1\.2 .*; 1\.5 /);
  // the first scarf, always whole, takes nothing off what a refused message stated
  assert.equal(notCounted(talk([{ stated: [[2, []]], unworked: true }, SCARF])), '2 ("factor 2 place 1")');
  for (const say of ["Leave it out", "leave them out.", "leave out the 1.2", "ignore the factor of safety of 1.2"]) assert.equal(takenOff(say, three.record), "which", say);
  for (const say of ["Only 1.5 counts", "Leave out the 1.5", "Yes", "Use 2.25"]) assert.equal(takenOff(say, three.record), null, say);
  assert.deepEqual(press(three, "1.2 (", "Leave it out").record.factors.map((f) => f.value), [1.25, 1.5]);
  const words = allCount(three.record)!, set = { "safety.factor": 2.25 }, table = withValues(three.table, set), steps = describes([{ path: "safety.factor" }]);
  assert.equal(words, "Use a factor of safety of 2.25 for all of them");
  const one = stating({ stated: [[2.25, ["safety.factor"]]] });
  assert.deepEqual(afterAnswer(three.record, one, steps, table, three.table, 2.25).record.factors.map((f) => f.value), [2.25]);
  assert.deepEqual(afterAnswer(three.record, one, steps, table, three.table, null).record.factors.map((f) => f.value), [1.25, 1.2, 1.5, 2.25], "typed otherwise it is one more factor");
  assert.equal(afterAnswer(three.record, stating({ stated: [[2, ["safety.factor"]]] }), steps, withValues(three.table, { "safety.factor": 2 }), three.table, 2.25).record.factors.length, 4, "the plan made another of it");
  const off = talk([{ set: { "safety.factor": 1 } }], talk([SCARF, F(1.5)]));
  assert.equal(notCounted(off), '1.5 ("factor 1.5 place 1")');
});

test("Undo brings back the record of before with what was stated since and is not counted, and a kept conversation reads the same", () => {
  const before = talk([SCARF, F(1.5)]), after = talk([{ stated: [[2, ["safety.factor"]], [1.2, []]], set: { "safety.factor": 2 } }, { stated: [[3, []]], unworked: true }], before);
  const { record, gone } = afterUndo(after.record, before.record, before.table);
  assert.deepEqual(record.factors.map((f) => [f.value, f.at.length > 0]), [[1.5, true], [1.2, false], [3, false]]);
  assert.deepEqual(gone.map((f) => f.value), [2]);
  const kept = JSON.parse(JSON.stringify({ scarf: after.table, factors: after.record.factors, next: after.record.next }));
  assert.deepEqual(keptRecord(kept, after.table), after.record);
  assert.deepEqual(afterUndo(keptRecord(kept, after.table), before.record, before.table).record.factors.map((f) => f.value), [1.5, 1.2, 3]);
  assert.deepEqual(keptRecord({ factors: [null, 3, { quote: 4, value: "2", at: ["scarf.none"], is: [1] }] }, {}).factors, [{ n: 1, quote: "", value: null, at: [], is: [] }]);
  assert.deepEqual(keptRecord({}, { safety: { factor: 2 } }).factors.map((f) => [f.value, f.at]), [[2, ["safety.factor"]]], "a factor the scarf has is on the record");
  assert.equal(keptRecord({ uncounted: true }, {}).factors.length, 1);
  assert.deepEqual(keptRecord(null, {}), EMPTY_RECORD);
});

test("the one line stands under every answer and every comparison, and no answer says yes while a factor is out", () => {
  const t = talk([SCARF, F(1.25), F(2)]), note = t.record;
  for (const [report, table] of [[HELD.report!, HELD.scarf], [LARGEST.report!, LARGEST.scarf], [NEEDS.report!, NEEDS.scarf]] as const) for (const asks of ALL) {
    const s = scarfSaid(asks, report, table, note);
    assert.match(s.rest[0], /^One factor of safety is counted: [\d.]+ \("factor 2 place 1"\), on the load\..*Stated and not counted: 1\.25 \("factor 1\.25 place 1"\)\. If it is meant too, the load is lower, and a length longer\. Is it already in the load or a strength this answer uses\? Say so with the buttons below/, asks);
    assert.doesNotMatch(said(s), /keeps the factor|margin of safety, with|carries your/, asks);
    if (asks !== "outside" && !/^The length depends on/.test(s.lead)) assert.match(s.lead, /^Without part of what you wrote, /, s.lead);
    assert.deepEqual(bannedIn(said(s)), []);
  }
  const view = scarfCompareView(Object.values(SLOPES.compared)[0], SLOPES.scarf, null, note)!;
  assert.match(view.rest[0], /Stated and not counted: 1\.25/);
  assert.match(view.lead, /^Without part of what you wrote/);
});

test("a factor not counted is asked about, whether what was stated has it already, and only the engineer's own word settles it", () => {
  const t = talk([SCARF, { stated: [[1.5, []]] }, { set: { "scarf.slope": 25 } }]);
  assert.match(lineOf(t), /Is it already in the load or a strength this answer uses\? Say so with the buttons below, or leave it out if you do not want it\./);
  assert.doesNotMatch(lineOf(t), /as you said/);
  for (const asks of ALL) assert.doesNotMatch(said(scarfSaid(asks, HELD.report!, t.table, t.record)), /keeps the factor|margin of safety, with|carries your/, asks);
  assert.equal(takenOff("Leave it out.", t.record), "which");
  const settled = press(t, "1.5", "Leave it out");
  assert.equal(settled.says, 'Left out, as you said: the factor of safety 1.5 ("factor 1.5 place 1").');
  assert.equal(settled.record.factors.length, 0);
  assert.equal(notCounted(talk([{ stated: [[1.5, []]] }], settled)), '1.5 ("factor 1.5 place 1")', "stated again, it is asked about again");
  assert.match(lineOf(talk([SCARF, { stated: [[1.5, []], [2, []]] }])), /If they are meant too, .*Is any of them already in the load or a strength this answer uses\? Say so with the buttons below, or leave out what you do not want\./);
});

/** One button of the line that has these words. */
function press(t: Talk, of: string, label: string): Talk & { says: string } {
  const row = settles(t.record, t.table).find((one) => one.words.includes(of) && one.presses.some((p) => p.label === label)), does = row?.presses.find((p) => p.label === label);
  assert.ok(does, `${label} of ${of} in ${JSON.stringify(settles(t.record, t.table).map((one) => [one.words, one.presses.map((p) => p.label)]))}`);
  return { ...t, record: does.record, says: does.says };
}
test("a press settles one thing: no other factor of the same number, no words that ask for one again, no number left out and no message", () => {
  const t = sent(talk([SCARF, { stated: [[1.5, [], { quote: "the load already includes 1.5" }], [1.5, [], { quote: "another 1.5 for heat" }]] }]), "Hold back a third of the strength.");
  const all = { ...t, record: { ...t.record, left: [{ quote: "drop by 20 %" }], factors: [...t.record.factors, { n: 90, quote: "the fitting needs the same", value: null, at: [], is: [], repeats: true as const }] } };
  const names = (x: Talk) => settles(x.record, x.table).map((one) => one.words);
  assert.deepEqual(names(all), ['"drop by 20 %"', '1.5 ("the load already includes 1.5")', '1.5 ("another 1.5 for heat")', '"the fitting needs the same" (no number with it)', 'Not worked: "Hold back a third of the strength."']);
  for (const words of names(all)) for (const p of settles(all.record, all.table).find((one) => one.words === words)!.presses) {
    const now = { ...all, record: p.record };
    assert.deepEqual(names(now).filter((w) => !/by your answer/.test(w)), names(all).filter((w) => w !== words), `${p.label}: ${words}`);
    assert.match(scarfSaid("strength", LARGEST.report!, now.table, now.record).lead, /^Without part of what you wrote/);
  }
  for (const say of ["leave it out", "leave that one out", "leave out the 1.5", "Leave out the 1.5 in the load"]) assert.equal(takenOff(say, all.record), "which", say);
  assert.deepEqual(settles(all.record, all.table)[3].presses.map((p) => p.label), ["Leave it out"], "words that ask for one again are in no load");
});
test("the engineer's answer that the load has a factor in it holds on that load alone, and ends when it is stated anew or may be spoken of", () => {
  const loaded = { ...SCARF, set: { ...SCARF.set, "applied.load": 600 } }, t = talk([loaded, { stated: [[1.5, []]] }]), held = press(t, "1.5", "It is in the load already"), open = (x: Talk) => notCounted(x) === '1.5 ("factor 1.5 place 1")';
  assert.match(held.says, /^Held as in the load already, by your answer: 1\.5 .*When the load is stated anew or compared, this is asked again\.$/);
  assert.match(lineOf(held), /^One factor of safety is counted: 1\.5 \("factor 1\.5 place 1"\), in the load already, by your answer\. .*Check this/);
  assert.doesNotMatch(scarfSaid("strength", HELD.report!, held.table, held.record).lead, /^Without part/);
  assert.deepEqual([open(t), open(held), open(talk([{ set: { "scarf.slope": 30 } }], held))], [true, false, false]);
  for (const load of [500, 600]) assert.ok(open(talk([{ set: { "applied.load": load } }], held)), `stated anew as ${load}`);
  assert.ok(open(press(held, "1.5", "It is not in the load")));
  const kept = JSON.parse(JSON.stringify({ scarf: held.table, factors: held.record.factors, next: held.record.next }));
  assert.deepEqual(keptRecord(kept, held.table), held.record);
  assert.ok(open({ ...held, record: keptRecord(kept, withValues(held.table, { "applied.load": 500 })) }), "read back beside another load");
  assert.equal(allCount(talk([F(2)], held).record), null, "what the load has is not put on it again");
  const says = (text: string, x: Talk = held) => open({ ...x, record: withMessage(x.record, text) });
  for (const text of ["That was wrong, the load has no factor in it.", "My mistake, it is raw.", "The load is the limit load.", "No.", "Put it on the load.", "Use it on the load.", "Use 1.5 for the slope.", "The load is 600 N/mm.", "Is it in the load?", "Make the slope 25 to 1. Sorry, it does not.", "What can it carry without it?", "La carga no lo incluye."]) assert.ok(says(text), text);
  for (const text of ["Make the slope 25 to 1.", "Make the slope 25 to 1. What is the largest load it can carry?", "Will it hold the load?", "Why is it the bond?", "The tension strength is 700 MPa.", "Thanks.", "Use 0.2 mm adhesive."]) assert.ok(!says(text), text);
  const strong = press(t, "1.5", "It is in a strength already");
  assert.match(lineOf(strong), /in a strength already, by your answer\. None is on the load\./);
  assert.ok(open(talk([{ set: { "both.tension_strength": 700, "laminate.tension_strength": 700 } }], strong)));
  assert.ok(says("The tension strength is 600 MPa.", strong) && !says("The load is 500 N/mm.", strong));
  const base = talk([loaded]), back = afterUndo(held.record, base.record, base.table);
  assert.deepEqual([back.record.factors.map((f) => f.at), back.gone], [[[]], []], "Undo of the message that stated it asks again");
  assert.deepEqual(settles(talk([SCARF, { stated: [[1.5, []]] }]).record, {})[0].presses.map((p) => p.label), ["Leave it out"], "in no load where none is stated");
});

// one rule for the engineer's answer, however the values it was given on are left: another, stated anew, compared, undone or spoken of (amendment 6)
const PLIES: Message = { whole: true, set: { "scarf.slope": 60, "applied.load": 600, "adhesive.shear_strength": 40, ...Object.fromEntries(["laminate", "patch"].flatMap((side) => [["F1t", 2300], ["F1c", 1400], ["F2t", 62], ["F2c", 200], ["F6", 90], ["E1", 150000]].map(([key, v]) => [`${side}.${key}`, v]))) } };
const open15 = (t: { record: ScarfRecord }) => t.record.factors.filter((f) => f.value === 1.5).every((f) => !f.at.length);
test("the page's list of which values are the load and which are strengths is the engine's, and a value it does not know may be either", () => {
  assert.deepEqual(KINDS, JSON.parse(readFileSync("tests/fixtures/scarf-kinds.json", "utf8")));
  assert.deepEqual([isKind("both.F2t", "strengths"), isKind("patch.F2t", "load"), isKind("laminate.E1", "strengths"), isKind("laminate.new_key", "load"), isKind("laminate.new_key", "strengths")], [true, false, false, true, true]);
});
test("any strength stated anew or compared ends that the strengths have a factor, a ply's own among them, and any load that the load has it", () => {
  const t = talk([PLIES, { stated: [[1.5, []]] }]), held = { load: press(t, "1.5", "It is in the load already"), strengths: press(t, "1.5", "It is in a strength already") };
  for (const kind of ["load", "strengths"] as const) for (const of of ["load", "strengths", "neither"] as const) for (const path of KINDS[of]) for (const at of path.startsWith("side.") ? ["laminate", "patch", "both"].map((s) => path.replace("side", s)) : [path]) {
    if (at === "units" || at === "safety.factor") continue;
    const value = at === "both.F2t" ? 90 : at.startsWith("both.") ? 1 : Number((t.table[at.split(".")[0]] as Record<string, number> | undefined)?.[at.split(".")[1]] ?? 1); // the same number stated again too
    assert.equal(open15(talk([{ set: { [at.replace("both", "patch")]: value, ...(at.startsWith("both.") ? { [at]: value } : {}) } }], held[kind])), of === kind, `${kind}: ${at} stated`);
    assert.equal(open15(talk([{ compare: at }], held[kind])), of === kind, `${kind}: ${at} compared`);
  }
  const ply = talk([{ whole: true, set: { "applied.load": 600 } }, { stated: [[1.5, []]] }]), library = (id: string, set = "a") => ({ ...ply.table, laminate: { library: id, dataset: set } }), kept = press({ ...ply, table: library("im7") }, "1.5", "It is in a strength already");
  const next = (table: ScarfTable) => open15(afterAnswer(kept.record, [], [], table, kept.table));
  assert.deepEqual([next(library("im7")), next(library("t300")), next(library("im7", "b"))], [false, true, true], "another ply material, however it came");
  assert.deepEqual(settles(ply.record, { laminate: { name: "steel" } })[0].presses.map((p) => p.label), ["Leave it out"], "a name is no strength");
});
test("words that may be another strength or load, or that ask what is in the load, ask again", () => {
  const t = talk([PLIES, { stated: [[1.5, []]] }]), load = press(t, "1.5", "It is in the load already"), strong = press(t, "1.5", "It is in a strength already"), asks = (text: string, x: Talk) => open15({ record: withMessage(x.record, text) });
  for (const text of ["Use 90 MPa.", "And 450 MPa?", "And 1100?", "What can it carry at 1100?", "Compare 900 and 1100.", "Use 700.", "How can it be in the load?", "How is it in the load?", "Which load is it in?", "What is it in?"]) assert.deepEqual([asks(text, load), asks(text, strong)], [true, true], text);
  for (const text of ["Make the shear modulus 3000 MPa.", "How long is it in mm?", "What is the largest stress in the bond?", "Make the slope 25 to 1.", "Use 25 to 1.", "And 30:1?", "Compare 20:1 and 30:1.", "What is the largest load in this repair?", "Which ply fails first in this scarf?", "Use 0.2 mm.", "Compare slopes of 20 and 30.", "How much can it carry at a slope of 30?", "What is the length in inches?"]) assert.deepEqual([asks(text, load), asks(text, strong)], [false, false], text);
});
test("Undo gives back values and never an answer that has ended, or one given on other values", () => {
  const t = talk([PLIES, { stated: [[1.5, []]] }]), held = press(t, "1.5", "It is in the load already"), SLOPE25: Message = { set: { "scarf.slope": 25 } }, after = talk([SLOPE25], held), undone = (x: { record: ScarfRecord }) => open15(afterUndo(x.record, held.record, held.table));
  assert.equal(undone(after), false, "nothing was said in between");
  assert.equal(undone({ record: withMessage(after.record, "The load is the limit load.") }), true, "taken back, and lost on the way");
  assert.equal(undone(press(after, "1.5", "It is not in the load")), true);
  assert.equal(undone(press(after, "1.5", "It is not in the load")), true);
  assert.equal(undone(press(press(after, "1.5", "It is not in the load"), "1.5", "Leave it out")), true, "left out of the change that is undone");
  const heavier = talk([{ set: { "applied.load": 900 } }], held);
  assert.equal(undone(heavier), true, "ended by the load the change stated");
  assert.equal(undone(press(heavier, "1.5", "It is in the load already")), true, "said of 900, and 600 is back");
  assert.equal(open15(afterUndo(press(talk([SLOPE25], t), "1.5", "It is in the load already").record, t.record, t.table)), false, "said since, of the same load");
  const strong = press(press(after, "1.5", "It is not in the load"), "1.5", "It is in a strength already");
  assert.equal(afterUndo(strong.record, held.record, held.table).record.factors[0].already, "strengths", "the last word is the one that stands");
  const on = talk([PLIES, F(1.5)]), off = press(talk([F(2)], on), "1.5", "It is in the load already"), back = afterUndo(off.record, on.record, on.table).record.factors;
  assert.deepEqual(back.map((f) => [f.value, f.at, f.already]), [[1.5, ["safety.factor"], undefined]], "counted again, so not in the load as well");
});
test("values compared are stated anew: no factor in the scarf's own is said to be in them, a press under the comparison included", () => {
  const t = talk([SCARF, { stated: [[1.5, []]] }]), rows = SLOPES.compared["2"] ?? Object.values(SLOPES.compared)[0], view = (path: string, x: Talk) => said(scarfCompareView({ ...rows, path }, x.table, null, x.record)!);
  for (const [label, path, other] of [["It is in a strength already", "both.tension_strength", "scarf.slope"], ["It is in the load already", "applied.load", "both.tension_strength"], ["It is in the load already", "applied.stress", "adhesive.thickness"]]) {
    const held = press(t, "1.5", label);
    assert.match(view(path, held), /Without part of what you wrote[^]*In the scarf's own value and not in those compared, which are stated anew: 1\.5 \("factor 1\.5 place 1"\)\. If it is meant for them too, the load is lower/, path);
    assert.doesNotMatch(view(path, held), /by your answer/, path);
    assert.match(view(other, held), /by your answer/, other);
    assert.doesNotMatch(view(other, held), /not in those compared/, other);
  }
  const worked = talk([SCARF, { stated: [[1.5, ["laminate.tension_strength"]]], set: { "laminate.tension_strength": 400 } }]);
  assert.match(view("both.tension_strength", worked), /not in those compared, which are stated anew: 1\.5/);
  assert.doesNotMatch(view("adhesive.shear_strength", worked), /not in those compared/);
  assert.doesNotMatch(view("safety.factor", talk([SCARF, F(1.5)])), /not in those compared/);
});

/** The engineer's answer in conversations made by lot. What it should come to is kept here in a list of its own, as values and never as the page's record. */
test("in 6,000 conversations made by lot, an answer stands beside the values it was given on and no others, whatever comes between: restated, compared, undone, taken back, read back", () => {
  let seed = 11;
  const lot = (n: number) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 65536) % n; }, seen = { ended: 0, undoKept: 0, undoEnded: 0, held: 0 };
  const LOAD = ["applied.load"], STRONG = ["laminate.F1t", "laminate.F1c", "laminate.F2t", "laminate.F2c", "laminate.F6", "patch.F1t", "patch.F1c", "patch.F2t", "patch.F2c", "patch.F6", "adhesive.shear_strength"], ELSE = ["scarf.slope", "laminate.E1", "patch.E1"];
  type Is = { in: "load" | "strengths"; of: string } | "open" | "gone";
  const of = (t: Talk, kind: "load" | "strengths") => (kind === "load" ? LOAD : STRONG).map((path) => { const [side, key] = path.split("."); return (t.table[side] as Record<string, number>)[key]; }).join();
  for (let k = 0; k < 6000; k++) {
    let t = talk([PLIES, { stated: [[1.5, []], [2, []]] }]), is: [Is, Is] = ["open", "open"], undo: { t: Talk; is: [Is, Is] } | null = null;
    const log: string[] = [], end = (kinds: string[]) => { is = is.map((x) => (typeof x === "object" && kinds.includes(x.in) ? "open" : x)) as [Is, Is]; };
    for (let m = 0; m < 4 + lot(8); m++) {
      const what = lot(9), n = lot(2), one = t.record.factors.find((f) => f.value === [1.5, 2][n]), before = is.filter((x) => typeof x === "object").length;
      if (what <= 2 && one) {
        const rows = settles(t.record, t.table).filter((row) => row.words.includes(`"${one.quote}"`)), p = rows[0].presses[lot(rows[0].presses.length)];
        if (p.label === "Leave it out" && lot(3)) continue;
        log.push(`${p.label} ${n}`); t = { ...t, record: p.record };
        const kind = p.label.includes("the load") ? "load" as const : "strengths" as const;
        is[n] = p.label === "Leave it out" ? "gone" : p.label.startsWith("It is not") ? "open" : { in: kind, of: of(t, kind) };
      } else if (what === 3 || what === 4) {
        const all = [LOAD, STRONG, ELSE][lot(3)], path = all[lot(all.length)], [side, key] = path.split("."), value = [(t.table[side] as Record<string, number>)[key], 70, 95][lot(3)];
        log.push(`${path} ${value}`); undo = { t, is: [...is] }; t = talk([{ set: { [path]: value } }], t);
        end(all === LOAD ? ["load"] : all === STRONG ? ["strengths"] : []);
      } else if (what === 5) {
        const path = ["applied.load", "applied.stress", "both.F2t", "patch.F6", "adhesive.shear_strength", "scarf.slope"][lot(6)];
        log.push(`compare ${path}`); t = talk([{ compare: path }], t); undo = null; end(path.startsWith("applied") ? ["load"] : path === "scarf.slope" ? [] : ["strengths"]);
      } else if (what === 6) { const text = ["That was wrong.", "The load is the limit load.", "And 1100?"][lot(3)]; log.push(text); t = sent(t, text); end(["load", "strengths"]); }
      else if (what === 7) { log.push("read back"); t = { ...t, record: keptRecord(JSON.parse(JSON.stringify(t.record)), JSON.parse(JSON.stringify(t.table))) }; }
      else if (undo) {
        log.push("undo"); const was = undo, back = { ...was.t, record: afterUndo(t.record, was.t.record, was.t.table).record };
        is = is.map((x, j) => (typeof x === "object" && x.of === of(back, x.in) ? x : was.is[j] === "gone" ? "gone" : "open")) as [Is, Is];
        seen.undoKept += is.filter((x) => typeof x === "object").length; seen.undoEnded += was.is.filter((x, j) => typeof x === "object" && is[j] === "open").length; t = back; undo = null;
      }
      const after = is.filter((x) => typeof x === "object").length; seen.held += after; seen.ended += Math.max(0, before - after);
      const got = [1.5, 2].map((value) => { const f = t.record.factors.find((g) => g.value === value); return !f ? "gone" : f.already ?? (f.at.length ? "in a value" : "open"); });
      assert.deepEqual(got, is.map((x) => (typeof x === "object" ? x.in : x)), `${k}: ${log.join("; ")}`);
    }
  }
  for (const [what, times] of Object.entries(seen)) assert.ok(times > 100, `${what} was tried ${times} times`);
});

/** Conversations made by lot, of three and four messages with other values changed in between. */
test("in 4,000 conversations made by lot, every factor stated and not counted at the end is named, and none that is", () => {
  let seed = 7;
  const lot = (n: number) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 65536) % n; }, VALUES = [1.1, 1.2, 1.25, 1.5, 1.6, 2, 2.25, 3];
  for (let k = 0; k < 4000; k++) {
    let t = talk([SCARF]), slope = 20, load = 300, place = 0;
    const out: string[] = [], inside: { quote: string; path: string }[] = [];
    for (let m = 0; m < 3 + lot(2); m++) {
      const value = VALUES[lot(VALUES.length)], quote = `said ${++place}: ${value}`, kind = lot(7), held = [...inside];
      const drop = (path: string) => { inside.length = 0; for (const f of held) if (f.path === path) out.push(f.quote); else inside.push(f); };
      if (kind === 0) { drop("safety.factor"); inside.push({ quote, path: "safety.factor" }); t = talk([{ stated: [[value, ["safety.factor"], { quote }]], set: { "safety.factor": value } }], t); }
      else if (kind === 1) { out.push(quote); t = talk([{ stated: [[value, [], { quote }]], unworked: lot(2) === 0 }], t); }
      else if (kind === 2) { slope = slope / value; t = talk([{ set: { "scarf.slope": slope } }], t); }
      else if (kind === 3) { load = load / value; drop("applied.load"); t = talk([{ set: { "applied.load": load } }], t); }
      else if (kind === 4) { drop("laminate.tension_strength"); inside.push({ quote, path: "laminate.tension_strength" }); t = talk([{ stated: [[value, ["laminate.tension_strength"], { quote }]], set: { "laminate.tension_strength": 600 / value } }], t); }
      else if (kind === 5) { inside.push({ quote, path: "applied.load" }); t = talk([{ stated: [[value, ["applied.load"], { quote }]] }], t); }
      else { out.push(quote); t = talk([{ stated: [[value, [], { quote, compared: true }]] }, { set: { "adhesive.thickness": 0.1 + place / 100 } }], t); }
    }
    const line = notCounted(t);
    for (const quote of out) assert.ok(line.includes(`("${quote}")`), `${k}: ${quote} not in ${line}`);
    for (const f of inside) assert.ok(!line.includes(`("${f.quote}")`), `${k}: ${f.quote} is counted`);
  }
});

test("the line names what is counted, how many and what they come to on the load, asks the engineer to check it, and never says that all are counted", () => {
  const two = talk([SCARF, { stated: [[1.5, ["applied.load"]], [1.2, ["safety.factor"]]], set: { "safety.factor": 1.2 } }]);
  assert.equal(lineOf(two), `Two factors of safety are counted: 1.2 ("factor 1.2 place 2"), on the load; 1.5 ("factor 1.5 place 1"), in the load. On the load they come to 1.8. The loads that parts give out at, and the bond's stress, are without the one on the load. ${CHECK}`);
  const apart = talk([SCARF, { stated: [[1.5, ["safety.factor"]], [1.2, ["laminate.tension_strength"]]], set: { "safety.factor": 1.5, "laminate.tension_strength": 500 } }]);
  assert.match(lineOf(apart), /^Two factors of safety are counted: 1\.5 .*, on the load; 1\.2 .*, in the strength in tension of the laminate\. On the load that is 1\.5: one in a strength lowers that strength alone\./);
  const open = talk([SCARF, { stated: [[1.5, ["safety.factor"]], [null, ["applied.load"]]], set: { "safety.factor": 1.5 } }]);
  assert.match(lineOf(open), /One on the load has no number, so what they come to is not known\./);
  assert.match(CHECK, /^Check this against what you wrote/);
  const boasts = /\b(?:every|all|each|any|no other) (?:of (?:the|your) )?factors?\b|nothing (?:is )?left out/i;
  for (const t of [two, apart, open, talk([SCARF, F(2)]), talk([SCARF, F(2), { stated: [[3, []]] }])]) for (const asks of ALL) {
    const s = scarfSaid(asks, LARGEST.report!, t.table, t.record);
    assert.ok(s.rest[0].endsWith(CHECK), asks);
    assert.doesNotMatch(said(s), boasts, asks);
  }
  for (const a of [SLOPE, LENGTH, PLATES]) for (const asks of ALL) assert.doesNotMatch(said(scarfSaid(asks, a.report!, a.scarf)), boasts, asks);
});

test("one factor that the words may ask for more than once is counted once, named, and gives no yes until the engineer settles it", () => {
  const quote = "1.5 each for heat and for the fitting", twice: UnreadPart[] = [{ quote: "a factor of safety of 1.5", reason: "factor_stated", factor: { value: 1.5, at: ["safety.factor"], compared: false } }, { quote, reason: "factor_stated", factor: { value: null, at: [], compared: false, repeats: true } }];
  const at = talk([SCARF]), set = withValues(at.table, { "safety.factor": 1.5 }), t: Talk = { table: set, ...afterAnswer(at.record, twice, describes([{ path: "safety.factor" }]), set, at.table) };
  assert.match(lineOf(t), new RegExp(`^One factor of safety is counted: 1\\.5 .*Counted once, but your words may ask for a factor of safety more than once: "${quote}"\\. If they do, the load is lower`));
  assert.doesNotMatch(lineOf(t), /Stated and not counted/);
  assert.match(scarfSaid("strength", LARGEST.report!, t.table, t.record).lead, /^Without part of what you wrote, /);
  assert.deepEqual([together(t.record), allCount(t.record)], [null, null], "what they come to is never guessed");
  assert.deepEqual(without(t.record, takenOff("Leave it out", t.record) as Waits).factors.map((f) => f.value), [1.5]);
  assert.deepEqual(keptRecord(JSON.parse(JSON.stringify(t.record)), t.table), t.record);
  const later = talk([F(2)], t); // the factor before it is out of the load: it is not said to be counted once
  assert.match(lineOf(later), /Stated and not counted: 1\.5 .*Your words may ask for a factor of safety more than once/);
  assert.doesNotMatch(lineOf(later), /Counted once/);
  assert.equal(takenOff("leave out the 1.5", later.record), "which");
});

/** A message as the page sends it: on the record as not worked, and off it with an answer. */
const sent = (t: Talk, text: string, answer?: Message | null): Talk => {
  const n = t.record.next, record = withMessage(t.record, text);
  if (!answer) return { ...t, record, ended: [] };
  const now = talk([answer], { ...t, record: answered(record, [n]) });
  return now;
};
const LOST = "Multiply the load by 3.";

test("a message that gave no answer stands under every later answer in its own words, whatever they are, and is kept", () => {
  const t = sent(sent(talk([SCARF, F(1.5)]), LOST), "Make the slope 10 to 1.", { set: { "scarf.slope": 10 } });
  assert.deepEqual(t.record.unworked.map((m) => m.text), [LOST]);
  for (const [report, table] of [[HELD.report!, HELD.scarf], [LARGEST.report!, LARGEST.scarf], [NEEDS.report!, NEEDS.scarf]] as const) for (const asks of ALL) {
    const s = scarfSaid(asks, report, table, t.record);
    assert.match(s.rest[0], /Not worked: "Multiply the load by 3\."\. A factor of safety in it is not in this load: state it again, or say "leave it out"\./, asks);
    assert.doesNotMatch(said(s), /keeps the factor|margin of safety, with|carries your/, asks);
    assert.deepEqual(bannedIn(said(s)), []);
  }
  assert.match(scarfCompareView(Object.values(SLOPES.compared)[0], SLOPES.scarf, null, t.record)!.rest[0], /Not worked: "Multiply/);
  const none = scarfSaid("strength", SLOPE.report!, SLOPE.scarf, sent(START, LOST).record);
  assert.match(none.rest[0], /^No factor of safety is counted here\..*Not worked: "Multiply/);
  assert.deepEqual(keptRecord(JSON.parse(JSON.stringify(t.record)), t.table), t.record);
  assert.deepEqual(keptRecord({ unworked: [null, 3, { n: "1", text: "x" }, { n: 7, text: "y" }] }, {}), { ...EMPTY_RECORD, unworked: [{ n: 7, text: "y" }], next: 8 });
  // one that names no number and no factor is named too, and takes no yes away
  const thanks = sent(talk([SCARF]), "Thanks").record;
  assert.match(scarfSaid("strength", SLOPE.report!, SLOPE.scarf, thanks).rest[0], /Not worked: "Thanks"/);
  assert.match(scarfSaid("strength", SLOPE.report!, SLOPE.scarf, thanks).lead, /^By hand calculation/);
  for (const text of [LOST, "Now add another 1.5 on top.", "Apply the usual safety factor.", "Double it.", "Why not a factor of safety of two on top of it? Please use it."]) assert.ok(mayCount({ n: 1, text }), text);
  for (const text of ["Thanks", "Why is the margin so low?"]) assert.ok(!mayCount({ n: 1, text }), text);
  // said once where the factor named as not counted is the whole message
  const whole = "Use a second factor of safety of 2 for heat.", both = talk([{ stated: [[2, [], { quote: whole.slice(0, -1) }]], unworked: true }], sent(talk([SCARF, F(1.5)]), whole));
  assert.match(lineOf(both), /Stated and not counted: 2/);
  assert.doesNotMatch(lineOf(both), /Not worked/);
});

test("a message that gave no answer leaves with the same words worked, the question it was asked in answered, a new scarf or the engineer's word", () => {
  const held = talk([SCARF, F(1.5)]), t = sent(held, LOST), texts = (r: ScarfRecord) => r.unworked.map((m) => m.text);
  assert.deepEqual(texts(sent(t, "multiply the load by 3. ", { set: { "applied.load": 900 } }).record), []);
  assert.deepEqual(texts(sent(t, "Use three times the load", { set: { "applied.load": 900 } }).record), [LOST], "other words of it cannot be told");
  const asked = withMessage(t.record, "Use 1.2 for heat."), answer = withMessage(asked, "Yes, on the load."); // a question, then its answer
  assert.deepEqual(texts(answered(answer, [asked.next - 1, answer.next - 1])), [LOST]);
  const anew = talk([{ ...SCARF }], sent(sent(held, LOST), "Thanks"));
  assert.deepEqual([texts(anew.record), anew.ended.map((f) => f.quote)], [[], ["factor 1.5 place 1", LOST]]);
  assert.match(lineOf(anew), /^Stated for the scarf before this one, and not carried over: .*"Multiply the load by 3\."/);
  assert.deepEqual(texts(talk([SCARF], sent(START, LOST)).record), [LOST], "the first scarf ends nothing");
  for (const [say, stays] of [["Leave it out", 0], ["leave out the 3", 0], ["leave out the 1.2", null]] as const) {
    const these = takenOff(say, t.record);
    if (stays === null) { assert.equal(these, null, say); continue; }
    assert.equal(texts(without(t.record, these as Waits)).length, stays, say);
    assert.equal(takenOffSaid(these as Waits), 'Left out, as you said: the message "Multiply the load by 3.".');
  }
  assert.deepEqual(texts(without(t.record, takenOff("leave it out", t.record) as Waits)), []);
  const part = sent(t, "Add 1.2 for heat and 3 for the fitting.").record;
  assert.equal(takenOff("leave out the 3", part), "which", "a number of it was not named");
});

test("all of them as one factor takes off a message only where the factors read in it are the ones it has", () => {
  const base = talk([SCARF, F(1.5)]), joins = (t: Talk) => { const all = together(t.record)!, set = withValues(t.table, { "safety.factor": all }); return afterAnswer(t.record, stating({ stated: [[all, ["safety.factor"]]] }), describes([{ path: "safety.factor" }]), set, t.table, all).record; };
  const read = talk([{ stated: [[2, [], { quote: "a second factor of safety of 2" }]], unworked: true }], sent(base, "Use a second factor of safety of 2 for heat."));
  assert.deepEqual(joins(read).unworked, []);
  // the same number as the one that counts, in a message in which none was read
  const missed = talk([{ stated: [[2, []]] }], sent(base, "Now add another 1.5 on top."));
  assert.equal(joins(missed).unworked.length, 1);
  const more = talk([{ stated: [[2, [], { quote: "factor of safety of 2" }]], unworked: true }], sent(base, "Use a factor of safety of 2 for heat and three for the fitting."));
  assert.equal(joins(more).unworked.length, 1);
});

test("Undo brings back what the change took off with the scarf before, keeps the messages not worked since, and not the one undone", () => {
  const t = sent(talk([SCARF, F(1.5)]), LOST), record = withMessage(t.record, "A new scarf"), was = answered(record, [t.record.next]);
  const anew = talk([{ ...SCARF }], { ...t, record: was }), since = sent(anew, "Add 2 for heat.");
  assert.deepEqual(afterUndo(since.record, was, t.table).record.unworked.map((m) => m.text), [LOST, "Add 2 for heat."]);
});

test("the engineer's word that the factor of safety comes off ends it, and nothing else does", () => {
  for (const say of ["Take the factor of safety off", "Please take the safety factor off.", "Remove the factor of safety.", "drop the factor"]) assert.match(say, TAKES_OFF);
  for (const say of ["Take the factor of safety off the strengths", "Take the factor of safety off and use 2", "Remove the factor of 1.5 for heat", "Do not take the factor of safety off", "Should we remove the factor of safety?"]) assert.doesNotMatch(say, TAKES_OFF);
  const t = talk([SCARF, { stated: [[1.2, []]] }, F(1.5)]), one = withValues(t.table, { "safety.factor": 1 }), steps = describes([{ path: "safety.factor" }]);
  assert.deepEqual(afterAnswer(t.record, [], steps, one, t.table, null, true).record.factors.map((f) => f.value), [1.2]);
  assert.deepEqual(afterAnswer(t.record, [], steps, one, t.table).record.factors.map((f) => [f.value, f.at.length]), [[1.2, 0], [1.5, 0]]);
  assert.deepEqual(afterAnswer(t.record, [], [], t.table, t.table, null, true).record.factors.length, 2, "it is still counted");
});

test("a question why that only asks is answered whole, and any other stays on the record", () => {
  for (const say of ["Why does the bond give out first?", "Why is the load so low", "Explain the scarf ratio"]) assert.ok(onlyAsks(say), say);
  for (const say of ["Why not a factor of safety of two on top of it? Please use it.", "Why is no safety factor in it?", "Why did you not double it?", "Explain it and take twice the load"]) assert.ok(!onlyAsks(say), say);
});

test("every answer names the side and the way each value was used for, from the scarf that was worked (ADR-0243 amendment 7)", () => {
  assert.equal(scarfUsed(HELD.scarf, HELD.report).solved, "Worked with: the laminate, 3 mm thick, 500 MPa in tension; the patch, 3 mm thick, 500 MPa in tension; the adhesive, 0.15 mm thick, 35 MPa in shear.");
  assert.equal(scarfUsed(PLATES.scarf, PLATES.report).solved, "Worked with: the laminate (aluminium), 0.12 in thick, 66 ksi in tension; the patch (titanium), 0.12 in thick, 130 ksi in tension; the adhesive, 0.008 in thick, 4.5 ksi in shear.");
  assert.match(scarfUsed(SLOPE.scarf, SLOPE.report).solved!, /the laminate \(skin\), 2\.08 mm thick, its plies' own strengths; the patch, 2\.08 mm thick, its plies' own strengths/);
  // "the patch is 4 mm thick" put on both sides, and "the compression strength is 700 MPa" taken as the one in tension: each is seen
  const thick = change(HELD.report!, (r) => { r.shape.thickness = 4; r.shape.patch_thickness = 4; }), lam = HELD.scarf.laminate as Record<string, unknown>;
  assert.match(scarfUsed({ ...HELD.scarf, laminate: { ...lam, thickness: 4 } }, thick).solved!, /the laminate, 4 mm thick, .*; the patch, 4 mm thick/);
  assert.match(scarfUsed({ ...HELD.scarf, laminate: { ...lam, tension_strength: 700 } }, HELD.report).solved!, /the laminate, 3 mm thick, 700 MPa in tension; the patch, 3 mm thick, 700 MPa in tension/);
  // a patch of its own strength, and one of its own modulus alone, which keeps the laminate's strength
  assert.match(scarfUsed({ ...HELD.scarf, patch: { as_laminate: true, tension_strength: 700 } }, HELD.report).solved!, /the laminate, 3 mm thick, 500 MPa in tension; the patch, 3 mm thick, 700 MPa in tension/);
  assert.match(scarfUsed({ ...HELD.scarf, patch: { as_laminate: true, modulus: 70000 } }, HELD.report).solved!, /the patch, 3 mm thick, 500 MPa in tension/);
  assert.match(scarfUsed({ ...HELD.scarf, patch: { modulus: 70000, thickness: 3 } }, HELD.report).solved!, /the patch, 3 mm thick, no strength in tension stated/);
  // what is there and not used is said to be so
  const pushed = change(HELD.report!, (r) => { r.direction = "compression"; });
  assert.match(scarfUsed(HELD.scarf, pushed).solved!, /the laminate, 3 mm thick, no strength in compression stated/);
  assert.ok(scarfUsed(HELD.scarf, pushed).values.some((v) => v.is === "The laminate: strength in tension" && v.value === "500 MPa, not used in compression"));
  // two sides of one name are told apart
  const same = scarfUsed({ ...PLATES.scarf, patch: { ...(PLATES.scarf.patch as object), name: "aluminium" } }, PLATES.report);
  assert.match(same.solved!, /the laminate \(aluminium\), 0\.12 in thick, 66 ksi in tension; the patch \(aluminium\), 0\.12 in thick, 130 ksi in tension/);
  assert.ok(same.values.some((v) => v.is === "The patch (aluminium): strength in tension"));
});

test("whatever the two sides are called, every line that names one says laminate or patch (ADR-0243 amendment 7)", () => {
  for (const [one, two] of [["carbon", "carbon"], ["carbon", "Carbon"], ["the skin", "skin"], ["old skin", "new skin"], ["patch panel", "laminate"], ["aluminium", ""], ["carbon laminate", "carbon patch"]]) {
    const table = { ...PLATES.scarf, laminate: { ...(PLATES.scarf.laminate as object), name: one }, patch: { ...(PLATES.scarf.patch as object), name: two } } as typeof PLATES.scarf;
    const own = { laminate: sideName(table, "laminate"), patch: sideName(table, "patch") };
    assert.match(own.laminate, /^the (?:laminate\b|carbon laminate$)/); assert.match(own.patch, /^the (?:patch\b|carbon patch$)/); assert.notEqual(own.laminate.toLowerCase(), own.patch.toLowerCase());
    // one comparison planned on one side and on the other reads apart in every line it is told by
    for (const key of ["thickness", "tension_strength", "modulus"]) {
      const told = (["laminate", "patch"] as const).map((side) => { const path = `${side}.${key}`; return [comparedName(path, table), scarfUsed(table, null, path).solved!]; });
      for (const [n, side] of (["laminate", "patch"] as const).entries()) for (const line of told[n]) assert.ok(line.includes(own[side]) && !line.includes(` of ${own[side === "patch" ? "laminate" : "patch"]}`), line);
    }
    for (const asks of ["strength", "bond", "plies"] as const) for (const line of [scarfSaid(asks, PLATES.report!, table)].flatMap((s) => [s.lead, ...s.rest])) if (one === "carbon") assert.doesNotMatch(line, /\bthe carbon\b/i);
    assert.equal(new Set(loadBars(PLATES.report!, table).map((b) => b.words)).size, loadBars(PLATES.report!, table).length);
  }
});

test("a comparison says which side its values are taken for, and what the other side does", () => {
  const of = (path: string, table = HELD.scarf) => scarfUsed(table, null, path);
  assert.equal(of("both.tension_strength").solved, "Each value compared is taken as the strength in tension of the laminate and the patch.");
  assert.equal(of("patch.tension_strength").solved, "Each value compared is taken as the strength in tension of the patch.");
  assert.equal(of("laminate.tension_strength").solved, "Each value compared is taken as the strength in tension of the laminate. The patch keeps 500 MPa.");
  assert.equal(of("laminate.tension_strength", { ...HELD.scarf, both: [] }).solved, "Each value compared is taken as the strength in tension of the laminate, and the patch, put back as it, goes with it.");
  assert.equal(of("adhesive.shear_strength").solved, "Each value compared is taken as the adhesive's shear strength.");
  assert.equal(usedTitle(of("scarf.slope")), "Your scarf's values, before the ones tried here");
  assert.deepEqual(scarfUsed(HELD.scarf, HELD.report, "scarf.slope", false).values, []); // the answer beside it lists them
});

test("an answer that only counts is sent as the thing it means", () => {
  const side = "Is 4 mm the thickness of the patch alone, or of both the laminate and the patch?", way = "Is 700 MPa the strength in compression, or the strength in tension?", many = "Are 4 mm and 700 MPa for the patch, or for the laminate?";
  assert.equal(picked(side, "the second one"), "Of both the laminate and the patch.");
  assert.equal(picked(side, "The first."), "The thickness of the patch alone.");
  assert.equal(picked(way, "latter"), "The strength in tension."); assert.equal(picked(way, "It's the former"), "The strength in compression.");
  assert.equal(picked(many, "2"), "For the laminate.");
  for (const as of ["The patch.", "the second skin", "2 mm", "both"]) assert.equal(picked(side, as), as);
  assert.equal(picked("Which values does the scarf have?", "the first"), "the first");
  const list = "Is this right: 2.9 mm (laminate thickness), 3.3 mm (patch thickness), 46 GPa (laminate modulus) and 57 GPa (patch modulus)? If not, please say which is which.";
  for (const yes of ["Yes", "yes.", "Yes, that's right", "correct", "That is right.", "ok"]) assert.equal(picked(list, yes), "2.9 mm (laminate thickness), 3.3 mm (patch thickness), 46 GPa (laminate modulus) and 57 GPa (patch modulus).", yes);
  for (const other of ["No", "Yes, but the patch is 57 GPa", "the skin is 3.3 mm"]) assert.equal(picked(list, other), other);
});

type Shown = { shown: { scarf: ScarfTable; confirm: ScarfShown; plan: { steps: { tool: string; change: unknown }[] } } };
const comparedOf = (f: Shown) => f.shown.plan.steps.filter((x) => x.tool === "compare").map((x) => x.change as { path: string; values: { value: unknown; unit: string | null }[] });

test("a new statement's values are shown before a load, the laminate's beside the patch's, and an exchanged one stands under the side the plan gave it (ADR-0243 amendment 8)", () => {
  const { shown } = fixture("plates") as Shown, check = scarfCheck(shown.scarf, shown.confirm), rowOf = (c: typeof check, is: string) => c.table.rows.find((r) => r.cells[0].startsWith(is))?.cells.slice(1);
  assert.deepEqual(check.table.head, ["", "The laminate (aluminium)", "The patch (titanium)"]);
  assert.equal(check.follows, null);
  const swapped = JSON.parse(JSON.stringify(shown)) as Shown["shown"], sides = swapped.scarf as Record<string, Record<string, unknown>>, held = sides.laminate.modulus;
  sides.laminate.modulus = sides.patch.modulus; sides.patch.modulus = held; swapped.confirm.patch = { ...swapped.confirm.patch, modulus: held };
  assert.deepEqual(rowOf(check, "Thermal expansion"), ["1.3 × 10⁻⁵ 1/°F", "4.9 × 10⁻⁶ 1/°F"]);
  assert.notDeepEqual(rowOf(check, "Modulus"), rowOf(scarfCheck(swapped.scarf, swapped.confirm), "Modulus"));
  assert.deepEqual(rowOf(scarfCheck(swapped.scarf, swapped.confirm), "Modulus"), [...rowOf(check, "Modulus")!].reverse());
  // a value worked from the message shows its working on its own side, so a lowering counted twice or on the wrong side is seen (amendment 9)
  const [ours, theirs] = rowOf(check, "Strength in tension")!, lowered = (path: string) => rowOf(scarfCheck(shown.scarf, shown.confirm, [], [{ path, worked: "80 ksi × 85% = 68 ksi" }]), "Strength in tension");
  assert.deepEqual(lowered("patch.tension_strength"), [ours, `${theirs}, from 80 ksi × 85%`]);
  assert.deepEqual(lowered("laminate.tension_strength"), [`${ours}, from 80 ksi × 85%`, theirs]);
  assert.deepEqual(lowered("both.tension_strength"), [`${ours}, from 80 ksi × 85%`, `${theirs}, from 80 ksi × 85%`]);
});

test("what is shown before a load says which way it is loaded, that a patch put back has the laminate's values, a length searched for by no number, and what is compared", () => {
  const slope = (fixture("slope") as Shown).shown, check = scarfCheck(slope.scarf, slope.confirm);
  assert.match(check.follows!, /^The patch is what was removed/);
  assert.ok(check.table.rows.length > 8 && check.table.rows.every((r) => r.cells[1] === r.cells[2]));
  assert.ok(check.table.rows.some((r) => r.cells[0] === "Strength across the fibres, compression"));
  assert.equal(check.rest.find((r) => r.is === "Loaded in")?.value, "tension, unless you say the other way");
  const length = (fixture("length") as Shown).shown, searched = scarfCheck(length.scarf, length.confirm);
  assert.ok(!searched.rest.some((r) => /^(?:Scarf as worked|Scarf length|Slope)/.test(r.is)));
  const several = fixture("compare") as Shown, of = scarfCheck(several.shown.scarf, several.shown.confirm, comparedOf(several));
  assert.equal(of.rest.at(-1)?.is, "Compared: slope");
  assert.match(of.rest.at(-1)!.value, /^\d+, \d+ and \d+$/);
  const pushed = scarfCheck({ units: "mm-MPa", laminate: { modulus: 57000, tension_strength: 560, compression_strength: 480 }, patch: { modulus: 74000, as_laminate: true }, applied: { load: -300 } },
    { direction: "compression", patch: { modulus: 74000, tension_strength: 560, compression_strength: 480 }, shape: null });
  assert.deepEqual(pushed.table.rows.map((r) => r.cells), [["Modulus", "57,000 MPa", "74,000 MPa"], ["Strength in tension, not used in compression", "560 MPa", "560 MPa, as the laminate"], ["Strength in compression", "480 MPa", "480 MPa, as the laminate"]]);
  assert.deepEqual(pushed.rest, [{ is: "Load", value: "300 N/mm" }, { is: "Loaded in", value: "compression" }]);
});

test("a yes to the values shown is a yes only where it says nothing else", () => {
  for (const yes of ["yes", "Yes, that's right.", "ok", "Correct", "yes!", "Looks good.", "go ahead", "Confirmed", "Yes, looks right", CONFIRM_YES]) assert.equal(confirmSaid(yes), "yes", yes);
  for (const no of ["No", "no.", "wrong", "That's wrong", "not right"]) assert.equal(confirmSaid(no), "no", no);
  for (const words of ["yes?", "yes ✗", "✗ yes", "ok?", "looks good?", "go ahead with 395 MPa for the patch", "Yes, but the patch is 395 MPa", "No, the skin is 560 MPa", "swap them", "yes and what load does it carry with a factor of 1.5?"]) assert.equal(confirmSaid(words), "words", words);
});

test("the values shown for the yes say what each side is called wherever the two differ, and ask for nothing", () => {
  const { shown } = fixture("plates") as Shown;
  const called = (laminate?: string, patch?: string) => {
    const side = (of: string, name?: string) => { const { name: _, ...rest } = (shown.scarf[of as keyof typeof shown.scarf] ?? {}) as Record<string, unknown>; return name ? { ...rest, name } : rest; };
    return scarfCheck({ ...shown.scarf, laminate: side("laminate", laminate), patch: side("patch", patch) } as typeof shown.scarf, shown.confirm).called;
  };
  assert.equal(called("titanium", "carbon"), "The laminate is “titanium” and the patch is “carbon”. Check that these are not the other way round.");
  assert.equal(called("carbon", "titanium"), "The laminate is “carbon” and the patch is “titanium”. Check that these are not the other way round.");
  assert.equal(called(undefined, "CFRP"), "The patch is “CFRP”. Check that this is the right side.");
  for (const same of [["carbon", "Carbon"], ["skin", "the patch"], ["parent laminate", undefined], [undefined, undefined]] as const) assert.equal(called(...same), null, String(same));
});
