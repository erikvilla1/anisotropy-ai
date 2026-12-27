import { test } from "node:test";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { allFactors, asksOf, asksWhy, factorOver, keptLeft, keptOver, keptScarf, leavesOut, leftOpen, leftOutSaid, lengthsTable, loadBars, scarfAnswers, scarfCompareView, scarfGraph, scarfNext, scarfSaid, scarfTitle, scarfValues, SCARF_EXAMPLES, SCARF_START, FIRST, HOT_WET, STANDING, LEAST, UPPER, FACTOR, UNCOUNTED, type ScarfAsks, type ScarfReport } from "../lib/scarf";
import { readJoint, readRepair, readScarf, routeStart } from "../lib/work-intent";
import { routeWorkspace } from "../lib/draft";
import { routeCadAsk } from "../lib/cad-chat";
import { bannedIn } from "../lib/studio-copy";
import { readPlanOutput, readScarfApproval } from "../lib/studio-api";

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
  assert.equal(s.lead, "By hand calculation it carries up to 781.9 N/mm in tension, an upper estimate, before a 90° ply cracks between its fibres in the skin and the patch");
  assert.match(s.second!, /^That is 88\.9 % of what the skin carries undamaged/);
  assert.ok(s.rest.includes("Checked: the bond in shear, every ply of the skin and every ply of the patch."));
  const not = s.rest.find((l) => l.startsWith("Not checked: "))!;
  for (const words of ["plies coming apart", "the plies' shear through their own thickness, which can lower the load the bond fails at by several percent", "moisture and heat", "cover plies"]) assert.ok(not.includes(words), words);
  assert.deepEqual(s.rest.slice(0, 5), [FACTOR, UPPER, FIRST, HOT_WET, STANDING]); // right under the load, before anything else
  // the four limits this page is released with: an upper estimate, how it read against the tests, the first failure not matched, two repairs only
  for (const words of ["upper estimate", "do not use it as the load the repair may carry", "only two published scarf repairs", "from one report", "hot and wet", "above the tested load every time, by enough to matter"]) assert.ok(UPPER.includes(words), words);
  for (const words of ["do not build to it", "only two published scarf repairs", "above the tested load every time", "can be too short"]) assert.ok(LEAST.includes(words), words);
  assert.match(FIRST, /^What gives out first is not proven either: .*plies coming apart, where this method had named a ply\.$/);
  assert.doesNotMatch(UPPER + LEAST + FIRST, /%|per ?cent|\d/); // the figures stay in our own records
  // one modulus a side: nothing is said of plies
  const plates = scarfSaid("strength", PLATES.report!, PLATES.scarf);
  assert.match(plates.lead, /^By hand calculation it carries up to 7,?920 lb\/in in tension, an upper estimate, before the aluminium reaches its strength$/);
  assert.doesNotMatch(plates.rest.filter((l) => ![FACTOR, UPPER, FIRST, HOT_WET, STANDING].includes(l)).join(" "), /plies coming apart|every ply/);
});

test("every load and length carries the caution, whatever was asked", () => {
  for (const a of [SLOPE, LENGTH, PLATES]) for (const asks of ALL) {
    const length = a === LENGTH && ["length", "strength", "whole"].includes(asks); // a load read too high is a length read too short
    assert.deepEqual(scarfSaid(asks, a.report!, a.scarf).rest.slice(0, 5), [FACTOR, length ? LEAST : UPPER, FIRST, HOT_WET, STANDING], asks);
  }
  assert.deepEqual(scarfCompareView(COMPARE.compared["2"], COMPARE.scarf)!.rest.slice(0, 5), [FACTOR, UPPER, FIRST, HOT_WET, STANDING]);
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
const COUNTED = "The factor of safety of 2 is counted on the load. The loads that parts give out at, and the bond's stress, are without it.";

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
  const left = scarfSaid("strength", held, SLOPE.scarf, { uncounted: true });
  assert.equal(left.rest[0], UNCOUNTED);
  assert.doesNotMatch(left.lead, /carries your|keeps/);
  const both = scarfSaid("strength", change(HELD.report!, (r) => { Object.assign(r.strength!, { allows: 700, margin: 1 / 6, kept: true }); }), HELD.scarf, { uncounted: true });
  assert.doesNotMatch(both.lead, /keeps/);
  assert.match(both.rest[1], /another factor of safety/);
  assert.deepEqual(scarfSaid("strength", SLOPE.report!, SLOPE.scarf, { went: 2 }).rest.slice(0, 2), ["The factor of safety of 2 you stated was for the scarf before this one.", FACTOR]);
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
  assert.deepEqual(own.rest.slice(0, 2), ["Each factor of safety is counted on the load in its own row. None is on top of the 2 this scarf has.", "Your load is not carried with a factor of 2."]);
});

test("a comparison of factors names every one the load is not carried with, 1 too, and one no length carries is not a value missing", () => {
  const short = JSON.parse(readFileSync(new URL("./fixtures/scarf-factor-compare-short.json", import.meta.url), "utf-8"));
  const { not_even_at_one: one, no_length: none } = short;
  assert.equal(scarfCompareView(one.compared, one.scarf)!.rest[1], "Your 529.8 N/mm is not carried with any of them.");
  const some = scarfCompareView(none.compared, none.scarf)!;
  assert.equal(some.lead, "Only a factor of 1 has a length that carries your 300 N/mm: 317.3 mm");
  assert.deepEqual(some.rest.slice(0, 2), ["No scarf length looked at carries your 300 N/mm with a factor of 1.5 or a factor of 3.", "Each factor of safety is counted on the load in its own row."]);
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
  assert.equal(scarfSaid("bond", PLATES.report!, PLATES.scarf).rest[5], "The repair gives out before that: at 7,920 lb/in the aluminium reaches its strength.");
  const s = scarfSaid("bond", SLOPE.report!, SLOPE.scarf);
  assert.equal(s.lead, "The bond is at its strength, 34 MPa, along the whole scarf");
  assert.match(s.second!, /the most the bond takes\.$/);
  assert.equal(scarfGraph("bond", SLOPE.report!), "bond");
  assert.equal(scarfGraph("strength", SLOPE.report!), "loads");
  assert.equal(scarfGraph("outside", SLOPE.report!), null);
});

test("plies are named with their count from the bottom, and the bars run from the lowest load, the first to give out marked", () => {
  const s = scarfSaid("plies", SLOPE.report!, SLOPE.scarf);
  assert.match(s.lead, /^A 90° ply cracks between its fibres in the skin first, at 781\.9 N\/mm$/);
  assert.match(s.second!, /^It is ply 4, counted from the bottom, 35\.8 mm from the patch's thin edge\.$/);
  assert.equal(scarfSaid("plies", LENGTH.report!, LENGTH.scarf).lead, "The bond fails before any ply does");
  const bars = loadBars(SLOPE.report!, SLOPE.scarf);
  assert.deepEqual(bars.map((b) => b.load), [...bars.map((b) => b.load)].sort((a, b) => a - b));
  assert.deepEqual(bars.filter((b) => b.strong).map((b) => b.words), ["The skin: first ply", "The patch: first ply"]);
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
  assert.match(said(scarfSaid("strength", unstated, SLOPE.scarf)), /the skin's strength, which needs that load/);
});

test("values carry the units they were read in, and the lengths a row each", () => {
  const values = new Map(scarfValues(PLATES.scarf, PLATES.report).map((r) => [r.is, r.value]));
  assert.equal(values.get("The aluminium: modulus"), "10.3 Msi");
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
  assert.match(scarfSaid("strength", SLOPE.report!, SLOPE.scarf, { left: [{ quote: "1.5 on it", needs: { "safety.factor": [1.5] } }] }).rest[0], /If it is a factor of safety, state it as one\.$/);
});

test("only a whole message that leaves a number out ends it, and with a number in the words only the part that has it", () => {
  const left = [{ quote: "The laminate's strength is factored by 0.8" }, { quote: "reduced by 20 % when wet" }];
  for (const say of ["leave it out", "Leave it out.", "Please leave them out", "ok, leave that out", "ignore it", "Leave these out, thanks"]) assert.equal(leavesOut(say, left)?.length, 2, say);
  for (const say of ["leave out the 0.8", "leave the 0.8 out", "ignore the 0.8", "Leave out the 0.8 factor."]) assert.deepEqual(leavesOut(say, left), [left[0]], say);
  assert.deepEqual(leavesOut("leave out the 20 % reduction", left), [left[1]]);
  for (const say of ["leave out the patch", "leave it out and make the slope 25 to 1", "leave out the 0.8 and use 400 MPa", "leave out the 0.7", "What load does it carry?", "leave the slope", "do not leave it out", "do not ignore it"]) assert.equal(leavesOut(say, left), null, say);
  assert.equal(leavesOut("leave it out", []), null);
  assert.equal(leftOutSaid([left[0]]), 'Left out, as you said: "The laminate\'s strength is factored by 0.8".');
});

test("under every answer and every comparison, whatever the message says: what it lowers or a factor counts only where the answer names it", () => {
  assert.match(STANDING, /^A strength your message lowers, or a factor of safety in it, counts only where this answer names it/);
  for (const a of [SLOPE, PLATES, LENGTH]) for (const asks of ["whole", "strength", "bond", "plies", "length", "outside"] as const) assert.equal(scarfSaid(asks, a.report!, a.scarf).rest.filter((l) => l === STANDING).length, 1, asks);
  assert.equal(scarfCompareView(COMPARE.compared["2"], COMPARE.scarf)!.rest.filter((l) => l === STANDING).length, 1);
});

test("a factor of safety given to a scarf that has one: which counts is said and asked under every answer until it is settled", () => {
  const unread = readPlanOutput(fixture("over-again").proposed).unread, again = approved("over-again"), over = factorOver(unread, [])!;
  assert.deepEqual(over, { said: 1.5, before: [1.5] });
  assert.equal(allFactors(over), 2.25);
  assert.deepEqual(leftOpen(unread, [], [], again.scarf), [], "it is no part of the message left out");
  for (const asks of ALL) {
    const s = scarfSaid(asks, again.report!, again.scarf, { over });
    assert.match(said(s), /One factor of safety of 1\.5 is counted: the one you gave again is not on top of the one before\. Are both meant\? Then the factor is 2\.25\./, asks);
    assert.doesNotMatch(said(s), /keeps the factor|margin of safety, with/, asks);
    assert.deepEqual(bannedIn(said(s)), []);
  }
  const slope = [{ tool: "describe", change: { whole: false, stated: [{ path: "scarf.slope", value: 30 }] } }], note = (held: number, given: number, both = false) => [{ over: { held, said: given, both } }];
  const words = (o: typeof over) => scarfSaid("strength", again.report!, again.scarf, { over: o }).rest[0];
  assert.deepEqual(factorOver([], slope, over), over, "a new slope settles nothing");
  assert.equal(factorOver(note(1.5, 2.25), slope, over), undefined, "both given as one factor settles it");
  assert.equal(factorOver([], [{ tool: "describe", change: { whole: true } }], over), undefined, "another scarf");
  assert.equal(factorOver([], [{ tool: "describe", change: { stated: [{ path: "safety.factor" }] } }], over), undefined, "the factor taken off");
  const two = factorOver(note(1.5, 1.25), slope)!, three = factorOver(note(1.25, 2), slope, two)!;
  assert.match(words(two), /^The factor of safety of 1\.25 took the place of the 1\.5 before it, and is not on top of it\. Are both meant\? Then the factor is 1\.875\.$/);
  assert.deepEqual(three, { said: 2, before: [1.5, 1.25] });
  assert.match(words(three), /the 1\.5 and the 1\.25 before it, and is not on top of them\. Are all meant\? Then the factor is 3\.75\.$/);
  const both = factorOver(note(1.5, 1.25, true), slope)!;
  assert.match(words(both), /^Both count: the load has a factor of 1\.25 in it, and the factor of safety of 1\.5 is on top of it\.$/);
  assert.equal(factorOver([], slope, both), undefined, "said once: nothing is open");
  assert.deepEqual(keptOver({ over: two }), two);
  assert.equal(keptOver({ over: { said: 1.5, before: ["x"] } }) ?? keptOver(null) ?? keptOver({ over: both }), undefined);
});
