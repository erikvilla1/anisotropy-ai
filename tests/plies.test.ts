import { test } from "node:test";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import { angleWords, askedOf, asksOf, asksWhy, factorLeft, keptPlies, matricesTable, pliesAnswers, pliesBars, pliesCompareView, pliesNext, pliesSaid, pliesTitle, pliesValues, PLIES_EXAMPLES, PLIES_START, stressTable, type PliesAsks, type PliesReport } from "../lib/plies";
import { readPlies, routeStart } from "../lib/work-intent";
import { draftPart, routeWorkspace } from "../lib/draft";
import { readsAsPlate } from "../lib/reading";
import { routeCadAsk } from "../lib/cad-chat";
import { bannedIn } from "../lib/studio-copy";
import { readPlanOutput, readPliesApproval } from "../lib/studio-api";

// ADR-0247: the answer of a laminate worked by hand in words, bars and rows, from the engine's own reports (api/tests/test_plies_planner.py writes them)
const fixture = (name: string) => JSON.parse(readFileSync(new URL(`./fixtures/planner/plies-${name}.json`, import.meta.url), "utf-8"));
const approved = (name: string) => readPliesApproval(fixture(name).approved);
const STRENGTH = approved("strength"), STRESS = approved("stress"), HOLE = approved("hole"), COMPARE = approved("compare"), MISSING = approved("missing");
const ALL: PliesAsks[] = ["strength", "last", "stress", "strain", "stiffness", "matrices", "section", "hole", "outside", "whole"];
const change = (report: PliesReport, over: (r: PliesReport) => void): PliesReport => { const r = structuredClone(report); over(r); return r; };
const one = (asks: PliesAsks, report: PliesReport, angles: number[] = []) => pliesSaid({ asks, angles }, report)[0];
const said = (s: { lead: string; second: string | null; rest: string[] }) => [s.lead, s.second ?? "", ...s.rest].join("\n");
const asked = (name: string) => readPlanOutput(fixture(name).proposed).steps.filter((s) => s.tool === "answer").map((s) => askedOf(s.change));

test("a plan and its answer are read as the API writes them: a value missing or a comparison alone holds no report", () => {
  assert.equal(readPlanOutput(fixture("strength").proposed).kind, "plies");
  assert.equal(MISSING.report, null);
  assert.deepEqual(MISSING.missing, ["the ply's modulus across its fibres", "the ply's Poisson's ratio"]);
  assert.equal(COMPARE.report, null);
  assert.throws(() => readPliesApproval({ ...fixture("strength").approved, report: {} }));
  assert.throws(() => readPliesApproval({ ...fixture("strength").approved, laminate: null }));
});

test("the first ply's failure leads with the load, the plies and how they fail, and is never called the laminate's strength", () => {
  const s = one("strength", STRENGTH.report!), force = STRENGTH.report!.strength!.force!;
  assert.match(s.lead, /^The first ply fails at [\d.]+ kN in tension: the ±60° plies crack between their fibres$/);
  assert.ok(Math.abs(Number(/at ([\d.]+) kN/.exec(s.lead)![1]) - force) < 0.005 * force);
  assert.equal(s.second, "It fails in tension across the fibres, by maximum stress.");
  assert.match(said(s), /average stress in the laminate there is [\d.]+ MPa/);
  assert.match(said(s), /not a proven strength of the laminate\. It may carry more after that/);
  assert.match(s.rest.at(-1)!, /^Not checked: plies coming apart/);
});

test("a load beyond the first ply's is said to be, with its ratio and its margin; one below it holds, and a factor asked for is held to", () => {
  const over = one("strength", change(HOLE.report!, (r) => { Object.assign(r.strength!, { ratio: 0.8, holds: false, margin: -0.2 }); }));
  assert.match(over.second!, /^Your 900 lb is more than that, so a ply fails: the strength ratio is 0\.8 by Tsai-Wu\.$/);
  assert.match(said(over), /margin of safety is −0\.2\./);
  const factor = one("strength", change(HOLE.report!, (r) => { Object.assign(r.strength!, { ratio: 1.2, holds: false, factor: 1.5, margin: -0.2 }); }));
  assert.match(factor.second!, /is below that, but not with the factor of 1\.5 asked for/);
  assert.match(said(one("strength", change(HOLE.report!, (r) => { r.strength!.f12_taken = true; r.strength!.f12_star = -0.5; }))), /interaction term was not stated, so F12\* = −0\.5 is taken/);
});

test("each question of one message is answered in turn, in the form asked", () => {
  const [net, stress, ratio] = pliesAnswers(asked("hole"), HOLE.report!);
  assert.match(net.lead, /^The average stress over the width left beside the hole is 18\.75 ksi$/);
  assert.match(net.second!, /^Over the whole width it is 15\.6\d* ksi\.$/);
  assert.match(stress.lead, /^The \+45° plies carry σ1 [\d.]+, σ2 [−\d.]+ and τ12 [−\d.]+ ksi$/);
  assert.match(ratio.second!, /strength ratio is [\d.]+ by Tsai-Wu/);
  assert.match(said(ratio), /With F12\* = 0\./);
  const [strain, ninety] = pliesAnswers(asked("stress"), STRESS.report!);
  assert.match(strain.lead, /^The laminate strains [\d,.]+ microstrain along the load$/);
  assert.match(strain.second!, /^That is [\d.]+ %\.$/);
  assert.match(ninety.lead, /^The 90° plies carry σ1 [−\d.]+, σ2 [\d.]+ and τ12 0 MPa$/);
  assert.deepEqual(pliesAnswers([{ asks: "strain", angles: [] }, { asks: "strain", angles: [] }], STRESS.report!).length, 1);
});

test("a value that may have a slipped unit is said before anything else", () => {
  const warned = change(STRESS.report!, (r) => { r.warnings = ["E2 = 0.009 GPa is outside what a ply's E2 is."]; });
  assert.equal(pliesAnswers([{ asks: "strain", angles: [] }], warned)[0].rest[0], "E2 = 0.009 GPa is outside what a ply's E2 is.");
});

test("every answer has a lead, reads plainly, and holds no word kept from customers", () => {
  for (const report of [STRENGTH.report!, STRESS.report!, HOLE.report!]) for (const asks of ALL) for (const s of pliesSaid({ asks, angles: [] }, report)) {
    assert.ok(s.lead.length > 10, asks);
    assert.doesNotMatch(said(s), /undefined|NaN|null|degC|\*mm|—|→/, asks);
    assert.deepEqual(bannedIn(said(s)), [], asks);
  }
  for (const line of [...PLIES_START, ...PLIES_EXAMPLES.flatMap((x) => [x.title, x.say])]) assert.deepEqual(bannedIn(line), []);
});

test("angles are said as an engineer writes them", () => {
  assert.equal(angleWords([60, -60]), "±60°");
  assert.equal(angleWords([0, 90, 45, -45]), "0°, 90° and ±45°");
  assert.equal(angleWords([30]), "30°");
  assert.equal(angleWords([-30]), "−30°");
});

test("bars, tables, values and what to ask next come from the report alone", () => {
  const bars = pliesBars(STRENGTH.report!)!;
  assert.equal(bars.unit, "kN");
  assert.deepEqual(bars.bars.map((b) => b.load), [...bars.bars.map((b) => b.load)].sort((a, b) => a - b));
  assert.equal(bars.bars[0].strong, true);
  assert.equal(stressTable(STRESS.report!)!.rows.length, 2);
  assert.equal(stressTable(HOLE.report!, [45])!.rows.find((r) => r.own)!.cells[0], "45°");
  assert.equal(matricesTable(STRENGTH.report!)!.rows.length, 9);
  assert.ok(pliesValues(HOLE.laminate, HOLE.report).some((r) => r.is === "Hole" && r.value === "0.2 in"));
  assert.ok(pliesValues(STRENGTH.laminate, STRENGTH.report).some((r) => r.is === "E1" && r.value === "145 GPa"));
  assert.deepEqual(pliesNext(STRENGTH.report!, ["strength"]).map((q) => q.asks), ["last", "stiffness", "outside"]);
  assert.equal(pliesTitle(STRENGTH.laminate), "[0/60/-60]s laminate");
  assert.deepEqual(keptPlies({ laminate: STRENGTH.laminate }), STRENGTH.laminate);
  assert.deepEqual(keptPlies({ scarf: {} }), {});
  assert.equal(asksOf("nonsense"), "whole");
});

test("two layups are compared by what the question asks", () => {
  const view = pliesCompareView(COMPARE.compared["2"])!;
  assert.match(view.lead, /^\[0\/0\/45\/-45\]s is the stiffest: [\d.]+ GPa$/);
  assert.equal(view.table.rows.length, 2);
  for (const r of view.table.rows) assert.equal(r.cells.length, view.table.head.length);
  assert.equal(pliesCompareView({ path: "laminate.layup", refused: "no" }), null);
});

test("a question of why goes to our pages, one with a number stays with the laminate", () => {
  for (const text of ["Why do the 90 plies crack first?".replace("90 ", ""), "What is classical laminate theory?", "what does the strength ratio mean?"]) assert.equal(asksWhy(text), true, text);
  for (const text of ["Why 45?", "what is its modulus?", "how much does it strain"]) assert.equal(asksWhy(text), false, text);
});

const PLY = "E1 = 138 GPa, E2 = 9 GPa, G12 = 5.2 GPa, nu12 = 0.3";
test("a laminate stated in values goes to its hand calculation from the start, however it is worded, and is never drawn first", () => {
  assert.deepEqual(routeStart("Set up a laminate by hand"), { route: "set-up", kind: "plies" });
  assert.equal(readPlies("Set up a laminate"), null);
  for (const text of [...PLIES_EXAMPLES.map((x) => x.say),
    `Coupon test: [0/45/-45/90]s, 20 mm wide, 0.14 mm plies, ${PLY}, pulled with 11 kN. Stress along the fibers in the 0 plies?`,
    `What strain will a gauge show on a [±45]2s specimen, 25 mm wide with a 5 mm hole, far from the hole, at 4 kN? ${PLY}, ply 0.15 mm`,
    `A lamina at 30° to the load carries 60 MPa. ${PLY}. Find σ1, σ2 and τ12.`,
    `Determine the ABD matrix of [0/90/45]. ${PLY}, tply 0.125 mm`,
    "Unidirectional ply, fibres at 45 degrees to x, E₁ = 20 Msi, E₂ = 1.3 Msi, G₁₂ = 0.8 Msi, ν₁₂ = 0.28: what is Ex?",
    `Using classical lamination theory (neglect buckling and free edge effects), find the first ply failure load of [0/90]s, ${PLY}, Xt 2000 Xc 1200 Yt 50 Yc 200 S 85 MPa`]) {
    assert.equal(readPlies(text), "start", text);
    assert.deepEqual(routeStart(text), { route: "set-up", kind: "plies" }, text);
    const ask = routeWorkspace(text, { modelReads: true, plates: true });
    assert.deepEqual(ask, { route: "workspace-open", target: "fea" }, text);
    assert.equal(draftPart(text, true), null, text);
    assert.equal(readsAsPlate(text, ask), false, text);
  }
  assert.deepEqual(routeCadAsk(`How stiff is [0/90]s? ${PLY}`, null, { blank: true, pending: false, plates: true }), { route: "cad-section", target: "plies" });
});

test("what laminate theory does not answer keeps the page that does", () => {
  for (const text of [
    `A 300 mm by 200 mm plate, [0/90]s, ${PLY}, simply supported, under 5 kPa: how far does it deflect?`,
    `[0/45/-45/90]s strip 30 mm wide with a 6 mm hole, ${PLY}, 0.13 mm plies, 8 kN: how high is the stress at the edge of the hole?`,
    `Three-point bend of a [0]16 bar, ${PLY}: what load gives 2 mm at the middle?`,
    `Will a [0/90]s panel, 400 x 300 mm, ${PLY}, buckle at 20 N/mm?`,
    `A [0/90]s skin, ${PLY}, bonded to an aluminium strap over 25 mm with a 0.2 mm adhesive, G 700 MPa: what is the peak shear?`,
    `Mesh a [0/90]2s coupon, ${PLY}, 25 mm wide and 150 mm between the tabs, and run it at 5 kN`,
    `Pull a [0/45/-45/90]s coupon past its first ply failure to its peak load. ${PLY}`,
    "What does a [0/90]s layup look like?", "what is a laminate?", "A [0/90]s IM7/8552 coupon, 25 mm wide: when does it fail?"]) {
    assert.equal(readPlies(text), null, text);
    assert.notDeepEqual(routeStart(text), { route: "set-up", kind: "plies" }, text);
  }
});

test("a factor of safety the message names and the plan leaves out is said beside the verdict, until one is stated (ADR-0236 amendment 7)", () => {
  const held = change(HOLE.report!, (r) => { Object.assign(r.strength!, { ratio: 1.2, holds: true, margin: 0.2, factor: null }); });
  const [open] = pliesSaid({ asks: "strength", angles: [] }, held, true);
  assert.match(open.second!, /is below that, with no factor of safety counted: /);
  assert.match(said(open), /margin of safety is 0\.2, with no factor of safety counted\./);
  assert.ok(pliesSaid({ asks: "strength", angles: [] }, STRENGTH.report!, true)[0].rest.includes("No factor of safety is counted in this load."));
  assert.doesNotMatch(said(one("strength", held)), /counted/);
  assert.equal(factorLeft([{ reason: "no_factor" }], {}, true, false), true);
  assert.equal(factorLeft([], {}, false, true), true);
  assert.equal(factorLeft([], { check: { factor: 1.5 } } as never, false, true), false);
  assert.equal(factorLeft([], {}, true, true), false);
});
