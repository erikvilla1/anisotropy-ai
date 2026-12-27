import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { cardWords, equationsShown, figuresOf, jointFigures } from "../lib/joint-card";
import { caseName, casesKept, caseSaid, jointCasesView, readCasesAsk, sameCases, togetherView, type JointCase, type JointCasesFound } from "../lib/joint-cases";
import { basisOf, jointAnswer } from "../lib/joint-chat";
import { lettered } from "../lib/joint-formula";
import type { JointReport, JointTable } from "../lib/joint";
import { FACTOR_NOT_COUNTED } from "../lib/joint";
import { shown } from "../lib/repair";

// Several joints side by side, a stepped joint's equations and the load at a strain asked for (ADR-0238). Every number is the engine's, read from the
// answers the API gave to a message that asks for each (tests/fixtures/planner/joint-cases.json, written by the planner's own test).
const FIXTURE = JSON.parse(readFileSync("tests/fixtures/planner/joint-cases.json", "utf8")) as {
  cases: { plan: { steps: { tool: string; change: unknown }[] }; approved: { joint: JointTable }; found: { found: JointCasesFound }[] };
  steps: { approved: { joint: JointTable; report: JointReport } }; letters: { approved: { report?: unknown } } };
const ASKS = FIXTURE.cases.plan.steps.filter((s) => s.tool === "cases").map((s) => readCasesAsk(s.change)!);
const [EACH, RANGE] = FIXTURE.cases.found.map((f, i) => ({ ask: ASKS[i], found: f.found }));
const STEPS = FIXTURE.steps.approved.report;
const changed = (from: JointCasesFound, change: (found: JointCasesFound) => void): JointCasesFound => { const found = structuredClone(from); change(found); return found; };
const words = (view: ReturnType<typeof jointCasesView>): string => [view.lead, view.second, ...view.rest].join(" ");

test("a plan's cases step is read whole or not at all", () => {
  assert.deepEqual(ASKS[0].cases.map((c) => c.name), ["Joint P", "Joint Q"]);
  assert.equal(ASKS[0].against, null);
  assert.deepEqual([ASKS[1].against!.from.value, ASKS[1].against!.to.value, ASKS[1].against!.to.unit], [0.05, 1, "mm"]);
  assert.equal(readCasesAsk({ action: "compare", cases: [{ stated: [] }] }), null, "a comparison of one input is not this");
  assert.equal(readCasesAsk({ action: "cases", cases: [] }), null);
  assert.equal(readCasesAsk({ action: "cases", cases: [{ stated: [{ path: "steps.1.length" }] }] }), null, "a value left out");
  assert.equal(readCasesAsk({ action: "cases", cases: [{ stated: [] }], against: { path: "steps.1.length" } }), null, "a range with no ends");
  assert.equal(readCasesAsk({ action: "cases", cases: [{ stated: [] }], asks: "colour" })!.asks, "whole");
});

test("two joints are answered with the larger load first, how many times the other's it is, and one graph for both", () => {
  const view = jointCasesView(EACH), [p, q] = EACH.found.cases.map((c) => c.adhesives[0]);
  assert.equal(view.rest.filter((line) => line === FACTOR_NOT_COUNTED).length, 1);
  assert.ok(p.elastic_limit_load! > q.elastic_limit_load!);
  assert.equal(view.lead, `The adhesive yields at ${shown(p.elastic_limit_load!)} N/mm in Joint P, ${shown(EACH.found.beside[0].elastic_limit_load![0]!, 3)} times the ${shown(q.elastic_limit_load!)} N/mm in Joint Q`);
  assert.match(words(view), /Joint P yields first at both ends/);
  assert.deepEqual(view.figures.map((f) => [f.key, f.series.length]), [["shear", 2], ["forces", 2]]);
  assert.equal(view.figures[0].limit!.value, 32);
  // each curve is its own case's, unmoved
  assert.deepEqual(view.figures[0].series[1].points.map((point) => point.x), q.curve.map((point) => point.x));
  const table = view.tables[0];
  assert.deepEqual(table.head.slice(1), ["Joint P", "Joint Q"]);
  assert.ok(table.rows.some((row) => row.includes(shown(p.elastic_limit_load!)) && row.includes(shown(q.elastic_limit_load!))));
  // what the engineer left out of the second is said to be the first's, so a wrong guess is seen
  assert.equal(table.caption, "The joints side by side. What is not stated of another one is as in Joint P.");
  const own = changed(EACH.found, (found) => { found.cases[0].name = null; });
  assert.equal(jointCasesView({ ask: EACH.ask, found: own }).tables[0].caption, "The joints side by side. What is not stated of another one is as in the joint as described.");
});

test("joints that come to the same are said to, and one that cannot be worked says why beside the ones that can", () => {
  const same = changed(EACH.found, (found) => { found.cases[1].adhesives = structuredClone(found.cases[0].adhesives); found.beside[0].elastic_limit_load = [1, 1]; });
  assert.match(jointCasesView({ ask: EACH.ask, found: same }).lead, /^The adhesive yields at 392\.7 N\/mm in both$/);
  const refused = changed(EACH.found, (found) => { found.cases[1] = { ...found.cases[1], refused: "Step 1 needs a length above zero", joint: null, adhesives: [] }; found.beside[0].elastic_limit_load = [1, null]; });
  const view = jointCasesView({ ask: EACH.ask, found: refused });
  assert.match(words(view), /Step 1 needs a length above zero/);
  assert.match(words(view), /392\.7 N\/mm/);
});

test("over a range the answer says which way each joint goes, from which value to which, with a curve for each", () => {
  const view = jointCasesView(RANGE), rows = RANGE.found.against!.rows, [figure] = view.figures;
  assert.equal(view.lead, "The elastic limit load rises with the adhesive thickness in both");
  assert.ok(words(view).includes(`Joint P: from ${shown(rows[0].cases[0]![0].elastic_limit_load!)} N/mm at 0.05 mm to ${shown(rows.at(-1)!.cases[0]![0].elastic_limit_load!)} N/mm at 1 mm.`), words(view));
  assert.deepEqual([figure.series.length, figure.series[0].points.length], [2, rows.length]);
  assert.ok(view.tables[0].rows.length >= 4 && view.tables[0].rows.length < rows.length, "the table keeps the round values, the graph all of them");
});

test("a brittle adhesive fails where another yields, and is said to once, with the load each part would break at", () => {
  const found = changed(EACH.found, (f) => { for (const c of f.cases) for (const a of c.adhesives) { a.failure_load = a.elastic_limit_load; a.expected_load = a.elastic_limit_load; a.first = "adhesive"; a.breaks = { load_in: { load: null, held: 900, whole: 900 }, load_out: { load: null, held: 700 + 10 * c.number, whole: 1000 } }; } f.beside[0].failure_load = f.beside[0].elastic_limit_load; });
  const view = jointCasesView({ ask: { ...EACH.ask, asks: "limit" }, found }), said = words(view);
  assert.match(view.lead, /^The adhesive fails at 392\.7 N\/mm in Joint P/);
  assert.ok(!/yields at/.test(said) && said.match(/392\.7/g)!.length === 1, said);
  const broken = words(jointCasesView({ ask: { ...EACH.ask, asks: "breaks" }, found }));
  assert.match(broken, /would break at 900 N\/mm in both, if the bond held that far\./);
  assert.match(broken, /would break at 710 N\/mm in Joint P and 720 N\/mm in Joint Q/);
  assert.match(words(jointCasesView({ ask: { ...EACH.ask, asks: "whole" }, found })), /would break at 710 N\/mm in Joint P/, "joints asked for as a whole say it too");
  // under a load it fails below, the stress shown is what it would be if it held
  const past = changed(found, (f) => { for (const c of f.cases) { const a = c.adhesives[0]; a.basis = "load"; a.load = 380; a.elastic = a.failure_load! > 380; a.peak_shear = 32 * 380 / a.failure_load!; } });
  assert.match(words(jointCasesView({ ask: EACH.ask, found: past })), /Joint Q fails below the load stated: the stress given for it is what it would be if the adhesive held\./);
});

test("asked what each fails at, joints that yield first are drawn at that load, with what has yielded and the strain", () => {
  const found = changed(EACH.found, (f) => { for (const c of f.cases) { const a = c.adhesives[0], n = a.curve.length; a.failure_load = 900 - 100 * c.number; a.longest = 950;
    a.at_failure = { load: a.failure_load, curve: a.curve, strain_curve: a.curve.map((_, k) => 0.2 * Math.abs(1 - 2 * k / (n - 1))), yielded: [{ from: 0, to: 6, length: 6 }, { from: 24, to: 30, length: 6 }], elastic_length: 18 }; } f.beside[0].failure_load = [8 / 7, 1]; });
  const view = jointCasesView({ ask: { ...EACH.ask, asks: "failure" }, found });
  assert.equal(view.lead, "The adhesive fails at 800 N/mm in Joint P, 1.143 times the 700 N/mm in Joint Q");
  assert.deepEqual(view.figures.map((f) => [f.key, f.note.split(", ").at(-1), f.series.length]), [["shear", "each at the load its adhesive fails at", 2], ["strain", "each at the load its adhesive fails at", 2]]);
  assert.match(words(view), /In Joint Q, the adhesive has then yielded over 6 mm at each end, and 18 mm is still elastic\. However long the overlap, the bond carries 950 N\/mm at most\./);
});

test("values asked for along the bond stand as the table, and one joint over a range has one curve and one column", () => {
  const along = jointCasesView({ ask: { ...EACH.ask, asks: "stations" }, found: EACH.found });
  assert.deepEqual([along.tables[0].rows.length, along.folds.map((f) => f.title)], [4, ["The joints side by side"]]);
  const alone = changed(RANGE.found, (f) => { f.cases = f.cases.slice(0, 1); for (const row of f.against!.rows) row.cases = row.cases.slice(0, 1); });
  const view = jointCasesView({ ask: { ...RANGE.ask, cases: [{ name: null, stated: [] }] }, found: alone });
  assert.equal(view.lead, "The elastic limit load rises with the adhesive thickness");
  assert.match(view.second!, /^It goes from 199\.5 N\/mm at 0\.05 mm to 706\.5 N\/mm at 1 mm\.$/);
  assert.deepEqual([view.figures[0].series.length, view.tables[0].head.length], [1, 2]);
});

test("a case is named as the engineer named it, and by its place where they did not", () => {
  const named = (name: string | null, differs: string[] = ["steps.1.length"]) => ({ ...EACH.found.cases[0], name, number: 2, differs }) as JointCase;
  assert.deepEqual([caseName(named("the stepped joint")), caseSaid(named("the stepped joint"))], ["Stepped joint", "the stepped joint"]);
  assert.deepEqual([caseName(named("Joint P")), caseSaid(named("Joint P"))], ["Joint P", "Joint P"]);
  assert.deepEqual([caseName(named(null)), caseSaid(named(null))], ["Joint 2", "joint 2"]);
  // a value or a number of plies is what a joint has, a describing word needs its noun, and a heading's capitals are none of a name's
  assert.deepEqual(["l = 30 mm", "8th ply", "plain", "4-step lap", "Plain Joint", "Type C"].map((name) => caseSaid(named(name))), ["the joint with l = 30 mm", "the joint with the 8th ply", "the plain joint", "the 4-step lap", "the plain joint", "Type C"]);
  assert.deepEqual([caseName(named(null, [])), caseSaid(named(null, []))], ["As described", "the joint as described"]);
  // a name that says the joint is that joint, whatever plies it goes on to count, and what a joint has takes the article it lacks (ADR-0238 amendment 3)
  assert.deepEqual(["a plain lap having 6 plies", "the 6-ply patch", "6-ply"].map((name) => caseSaid(named(name))), ["the plain lap having 6 plies", "the 6-ply patch", "the 6-ply joint"]);
  assert.deepEqual(["extra ply", "thicker ply", "fourth step", "one more ply", "four plies", "3 steps", "without the steps"].map((name) => caseSaid(named(name))),
    ["the joint with an extra ply", "the joint with a thicker ply", "the joint with the fourth step", "the joint with one more ply", "the joint with four plies", "the joint with 3 steps", "the joint without the steps"]);
  // joints told apart by one value are named by it, and a letter's own case is its meaning (amendment 1)
  assert.deepEqual([caseSaid(named("28 mm overlap")), caseSaid(named("8 mm overlap")), caseName(named("t = 0.2 mm")), caseName(named("28 mm overlap"))], ["the joint with a 28 mm overlap", "the joint with an 8 mm overlap", "t = 0.2 mm", "28 mm overlap"]);
});

test("an answer kept with its conversation draws the same curves in less room", () => {
  const kept = casesKept(EACH.found);
  assert.ok(JSON.stringify(kept).length < JSON.stringify(EACH.found).length);
  assert.deepEqual(kept.cases[0].adhesives[0].elastic_limit_load, EACH.found.cases[0].adhesives[0].elastic_limit_load);
  kept.cases[0].adhesives[0].curve.forEach((c, k) => assert.ok(Math.abs(c.shear - EACH.found.cases[0].adhesives[0].curve[k].shear) <= 1e-5 * Math.abs(c.shear)));
  assert.equal(jointCasesView({ ask: EACH.ask, found: kept }).lead, jointCasesView(EACH).lead);
});

test("a stepped joint's equations are answered with the loads they give, and the card sets the matrix those loads solve", () => {
  const said = cardWords(jointAnswer("equations", STEPS, "what are the loads where the steps meet, and the equations they come from?"), STEPS, false);
  const e = STEPS.adhesives[0].equations!, shows = equationsShown(STEPS, 0)!;
  assert.equal(said.lead, `${shown(e.loads[1])} and ${shown(e.loads[2])} N/mm in the carbon laminate, where the steps meet`);
  assert.equal(shows.constants.rows.length, e.constants.length);
  assert.ok(shows.latex.some((line) => line.includes("bmatrix") && e.rows.every((row) => row.terms.every((term) => line.includes(shown(term.times).replace("−", "-"))))));
  // the numbers it is shown with give the loads it is shown with
  for (const row of e.rows) assert.ok(Math.abs(row.terms.reduce((sum, term) => sum + term.times * e.loads[term.number - 1], 0) - row.value) < 1e-6 * Math.abs(e.load));
  // a number so small that it is written with a power of ten is typeset, not left in raised figures
  const small = structuredClone(STEPS); small.adhesives[0].equations!.rows[0].terms[1].times = -3.2e-7;
  assert.match(equationsShown(small, 0)!.latex.join(" "), /-3\.2(?:00)?\\times 10\^\{-7\}/);
  // past six places a row is a line of its own
  const many = structuredClone(STEPS), more = many.adhesives[0].equations!;
  more.rows = Array.from({ length: 8 }, (_, k) => ({ ...more.rows[0], after_step: k + 1 })); more.loads = Array.from({ length: 10 }, (_, k) => k);
  assert.ok(!equationsShown(many, 0)!.latex.some((line) => line.includes("bmatrix")));
  const none = structuredClone(STEPS); delete none.adhesives[0].equations;
  assert.equal(equationsShown(none, 0), null);
  assert.equal(jointAnswer("equations", none, "the equations?").heading, "The steps' equations are not worked here");
});

test("the load at a strain asked for says what the strain is, beside the elastic limit and the load it fails at", () => {
  const said = jointAnswer("design", STEPS, "what load brings it to that strain?"), a = STEPS.adhesives[0], text = said.lines.join(" ");
  assert.ok(said.heading!.startsWith(`${shown(a.design!.load!)} N/mm, where its shear strain reaches`), said.heading!);
  assert.match(text, /its elastic strain, 0\.0633, and 25 % of its plastic one/);
  assert.ok(text.includes(`${shown(a.design!.over_limit!.factor)} times its elastic limit`) && text.includes(`It fails at ${shown(a.failure_load!)} N/mm`), text);
  const none = structuredClone(STEPS); delete none.adhesives[0].design;
  assert.equal(jointAnswer("design", none, "?").heading, "No shear strain is stated to find the load at");
});

test("what has yielded is answered and drawn at the strain the question names (ADR-0238 amendment 1)", () => {
  const a = STEPS.adhesives[0], ask = (question: string) => jointAnswer("yielded", STEPS, question);
  for (const question of ["how large is the plastic zone at the elastic strain plus 25% of the plastic one?", "how long is the plastic zone at that strain?", "plastic zone at the allowable strain?"]) {
    assert.ok([ask(question).heading, ...ask(question).lines].join(" ").includes(`${shown(a.design!.load!)} N/mm`), question);
    assert.equal(basisOf(STEPS, question, "yielded"), "design", question);
  }
  assert.equal(basisOf(STEPS, "how long is the plastic zone at failure?", "yielded"), "failure");
  assert.notEqual(basisOf(STEPS, "how long is the plastic zone of the 25 mm step?", "yielded"), "design", "a length is no part of a strain");
});

test("each figure is drawn at the load its own answer is given at, and none twice", () => {
  assert.equal(basisOf(STEPS, "what load brings it to that strain?", "design"), "design");
  assert.equal(basisOf(STEPS, "what load does it fail at?", "failure"), "failure");
  assert.deepEqual(jointFigures("equations", "number", STEPS), ["equations", "forces", "sketch"]);
  const drawn = figuresOf(STEPS, [{ asks: "equations", form: "number", question: "the equations?" }, { asks: "design", form: "number", question: "that strain?" }]);
  assert.deepEqual(drawn.map((d) => `${d.figure} ${d.basis}`), ["equations limit", "forces limit", "sketch limit", "shear design", "strain design"]);
  const curves = figuresOf(STEPS, [{ asks: "limit", form: "curve", question: "plot the shear at the elastic limit" }, { asks: "failure", form: "curve", question: "plot it at failure" }]);
  assert.equal(new Set(curves.map((d) => `${d.figure} ${d.basis}`)).size, curves.length);
  assert.deepEqual(curves.filter((d) => d.figure === "shear").map((d) => d.basis), ["limit", "failure"], "with two loads asked for, the curve at each");
});

test("the words of an answer in letters hold their letters between dollar signs", () => {
  assert.deepEqual(lettered("In step $k$").map((part) => [part.math, part.text]), [[false, "In step "], [true, "k"]]);
});

test("the same joints asked for two things are one card, and nothing in it is said, drawn or listed twice (ADR-0238 amendment 4)", () => {
  const cased = { ...EACH, joint: FIXTURE.cases.approved.joint, engine_version: "x" }, view = jointCasesView(EACH), same = togetherView([view, view]);
  assert.ok(sameCases(cased, { ...cased, ask: { ...cased.ask, asks: "limit" } }));
  assert.ok(!sameCases(cased, { ...cased, ask: { ...cased.ask, cases: cased.ask.cases.slice(0, 1) } }));
  assert.deepEqual([same.also, same.figures.length, same.tables.length], [[], view.figures.length, view.tables.length]);
  const limit = togetherView([view, jointCasesView({ ...EACH, ask: { ...EACH.ask, asks: "peak" } })]);
  assert.equal(new Set(limit.figures.map((f) => f.title)).size, limit.figures.length);
});

test("the ratio to the answer without the adherends' shear is given with the other share of their thickness too (ADR-0238 amendment 4)", () => {
  const rated = (share: number | null) => changed(RANGE.found, (f) => f.against!.rows.forEach((row, k) => row.cases.forEach((each) => each?.forEach((a) => { a.ratio = 0.5 + 0.01 * k; a.other = share === null ? null : { share, ratio: 0.55 + 0.01 * k }; }))));
  const said = (share: number | null) => words(jointCasesView({ ask: { ...RANGE.ask, asks: "transverse" }, found: rated(share) }));
  assert.match(said(0.25), /With a quarter of each thickness instead: [^.]*0\.55/);
  assert.doesNotMatch(said(null), /each thickness instead/);
});
