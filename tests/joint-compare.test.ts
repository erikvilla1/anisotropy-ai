/** One value of a joint compared at several, in words, a graph and a table (ADR-0184 amendment 32). The comparisons are the API's own, from
 * `tests/fixtures/planner/joint-talk.json` and `tests/fixtures/joint-compared.json`; every number said is looked for in them. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { runsWords } from "../lib/compare-view";
import { EXAMPLE_JOINT, type JointTable } from "../lib/joint";
import { compareAsked, offersOverlap, readCompareAsk, type JointCompareAsk, type JointCompared, type JointComparison } from "../lib/joint-compare";
import { shown } from "../lib/repair";
import { bannedIn } from "../lib/studio-copy";
import { jointCompareView } from "./without-factor";

type Kept = { joint: JointTable; comparison: JointComparison; engine_version: string };
const TALK = JSON.parse(readFileSync("tests/fixtures/planner/joint-talk.json", "utf-8")) as { about: { comparison: Kept }; compared: { plan: { steps: { change: unknown }[] }; comparison: Kept } };
const ASK: JointCompareAsk = { path: "steps.all.length", values: [], between: false, asks: "whole" };
const kept = (from: Kept, ask: Partial<JointCompareAsk> = {}, change: (c: JointComparison) => void = () => undefined): JointCompared => {
  const comparison = structuredClone(from.comparison);
  change(comparison);
  return { ask: { ...ASK, ...ask }, joint: from.joint, comparison, engine_version: from.engine_version };
};
const BENT = JSON.parse(readFileSync("tests/fixtures/joint-compared.json", "utf-8")) as Record<"free" | "peel" | "thick" | "soft" | "warm" | "load" | "pushed", JointCompared>;
// a pushed lap, whose bending is not worked: compared by the bond held flat, as joints of every other kind are
const about: Kept = BENT.pushed, listedOnes = TALK.compared.comparison;

test("the answer says where a longer overlap stops mattering, in the engine's own numbers", () => {
  const view = jointCompareView(kept(about)), rows = about.comparison.rows;
  assert.equal(view.lead, "Past 30 mm, a longer overlap hardly lowers the largest shear stress");
  assert.equal(view.rest[0], "The adhesive stays elastic under your load at every value compared.");
  assert.ok(view.second!.includes(`${shown(rows[1].adhesives[0].peak_shear!)} MPa at 30 mm and ${shown(rows[3].adhesives[0].peak_shear!)} MPa at 60 mm`), view.second!);
  assert.ok(view.rest.some((line) => line.includes("creep")));
  assert.ok(view.rest.at(-1)!.startsWith("You named no values, so these are round ones about yours, 40 mm."));
  assert.deepEqual(bannedIn([view.lead, view.second, ...view.rest].join(" ")), []);
});

test("the table has a row for each value, the engineer's own marked, and every cell is the engine's", () => {
  const { table } = jointCompareView(kept(about));
  assert.deepEqual(table.head, ["Overlap, mm", "Largest shear, MPa", "Smallest, MPa", "Yields at, N/mm"]);
  assert.deepEqual(table.rows.map((r) => r.own), [false, false, true, false]);
  about.comparison.rows.forEach((r, k) => {
    const [a] = r.adhesives;
    assert.deepEqual(table.rows[k].cells, [`${shown(r.value, 6)}${r.current ? ", yours" : ""}`, shown(a.peak_shear!), shown(a.least_shear!), shown(a.elastic_limit_load!)]);
  });
});

test("the graph draws the points the engine worked and marks the values compared", () => {
  const graph = jointCompareView(kept(about)).graph!;
  assert.equal(graph.series[0].points.length, about.comparison.line.length);
  assert.deepEqual(graph.marks.map((m) => m.x), [20, 30, 40, 60]);
  assert.equal(graph.limit?.value, 35);
  assert.equal(graph.note, "MPa, at 300 N/mm");
});

test("values the engineer listed are not said to be ours, and a load asked about leads with the load", () => {
  const view = jointCompareView(kept(listedOnes, { asks: "limit" }));
  assert.ok(!view.rest.some((line) => line.includes("round ones")));
  assert.ok(view.lead.includes("elastic limit load") && view.graph?.unit === "N/mm" && view.graph.limit === null, view.lead);
});

test("a load that takes the adhesive past its limit is said at the values it does", () => {
  const view = jointCompareView(kept(about, {}, (c) => { c.rows[0].adhesives[0].elastic = false; c.rows[1].adhesives[0].elastic = false; }));
  assert.equal(view.rest[0], "The adhesive stays elastic under your load at 40 and 60 mm, and not at 20 and 30 mm.");
});

test("with an adherend's strength stated, what fails first is said, and that strength is compared by the load it fails at", () => {
  const firsts = (...of: ("load_in" | "adhesive")[]) => (c: JointComparison) => c.rows.forEach((r, k) => { r.adhesives[0].first = of[Math.min(k, of.length - 1)]; r.adhesives[0].failure_load = 500 + k; });
  const joint = structuredClone(about.joint); joint.adherends.load_in.name = "skin";
  const said = (c: (c: JointComparison) => void, ask: Partial<JointCompareAsk> = {}) => jointCompareView({ ...kept(about, ask, c), joint });
  const values = about.comparison.rows.map((r) => `${shown(r.value)} mm`);
  assert.ok(said(firsts("load_in")).rest.includes("At every value the skin fails first."));
  assert.ok(said(firsts("adhesive", "load_in")).rest.some((l) => l.startsWith(`What fails first changes: the adhesive at ${values[0]}, the skin at ${values[1]}`)));
  assert.match(said((c) => { firsts("load_in")(c); c.path = "adherends.load_in.tension_strength"; }).graph!.title, /^Load it fails at/);
  assert.ok(!jointCompareView(kept(about)).rest.some((l) => /fails first/.test(l)), "nothing is said of it with no strength stated");
});

test("a value that can't be worked keeps its row and its reason, and two adhesives are each said", () => {
  const refused = jointCompareView(kept(about, {}, (c) => { c.rows[0] = { ...c.rows[0], refused: "The step is too short.", adhesives: [] }; }));
  assert.ok(refused.rest.includes("20 mm can't be worked: The step is too short."));
  assert.deepEqual(refused.table.rows[0].cells, ["20", "-", "-", "-"]);
  const two = jointCompareView(kept(about, {}, (c) => {
    c.adhesives = ["film", "paste"]; c.flat = [c.flat[0], { ...c.flat[0], peak_shear: null }];
    for (const r of c.rows) r.adhesives = [r.adhesives[0], { ...r.adhesives[0], name: "paste" }];
    for (const p of c.line) p.adhesives = [p.adhesives[0], p.adhesives[0]];
  }));
  assert.equal(two.graph?.series.length, 2);
  assert.ok([two.second, ...two.rest].some((line) => line?.startsWith("Film: past 30 mm")) && two.rest.some((line) => line.startsWith("Paste: the largest shear stress falls from")), two.rest.join("|"));
  assert.equal(two.table.rows.length, 8);
});

test("how an answer runs is said as it is: falling, rising, best in between, or not at all", () => {
  const run = (is: number[], better: "low" | "high" = "low") => runsWords("overlap", "mm", "peak", is.map((y, k) => ({ value: 10 * (k + 1), is: y })), "MPa", better, null);
  assert.equal(run([30, 20, 10]), "The peak falls from 30 MPa at 10 mm to 10 MPa at 30 mm");
  assert.equal(run([10, 20, 30]), "The peak rises from 10 MPa at 10 mm to 30 MPa at 30 mm");
  assert.equal(run([30, 10, 20]), "The peak is lowest at 20 mm: 10 MPa");
  assert.equal(run([10, 30, 20], "high"), "The peak is highest at 20 mm: 30 MPa");
  assert.equal(run([10, 10]), "The overlap does not change the peak: 10 MPa at every one");
});

test("a question that names no value is read here, and everything else is left to the planner", () => {
  const one = about.joint;
  for (const [text, path] of [["How long should the overlap be?", "steps.all.length"], ["Would a longer overlap help?", "steps.all.length"], ["what overlap do I need", "steps.all.length"],
    ["Would a thicker bondline help?", "adhesives.all.thickness"], ["How thick should the adhesive be?", "adhesives.all.thickness"], ["does a thinner glue make it worse?", "adhesives.all.thickness"]] as const) {
    assert.equal(compareAsked(text, one)?.path, path, text);
    assert.deepEqual(compareAsked(text, one)?.values, []);
  }
  assert.equal(compareAsked("How long should the overlap be so it does not yield?", one)?.asks, "limit");
  for (const text of ["Which is better, 20 or 30 mm of overlap?", "make the overlap longer", "What is the largest shear stress?", "how thick is the bondline?", "Would a stiffer strap help?",
    "How long should the overlap be, and what load does it fail at?"]) assert.equal(compareAsked(text, one), null, text);
  assert.equal(compareAsked("How long should the overlap be?", EXAMPLE_JOINT), null); // four steps of their own: which one is meant is the planner's to ask
  assert.ok(offersOverlap(one) && !offersOverlap(EXAMPLE_JOINT));
  assert.equal(compareAsked("How long should the overlap be?", null)?.path, "steps.all.length");
});

test("a plan's step is read as it was planned, and anything else is not a comparison", () => {
  assert.deepEqual(readCompareAsk(TALK.compared.plan.steps[0].change), { path: "steps.all.length", values: [20, 30, 60].map((value) => ({ value, unit: "mm" })), between: false, asks: "whole" });
  for (const wrong of [null, { action: "check" }, { action: "compare", path: 3, values: [] }, { action: "compare", path: "steps.1.length", values: [{ value: "20" }] }]) assert.equal(readCompareAsk(wrong), null);
});


test("a comparison of a lap that bends is of its loads with the bending in them, and says how far the parts run on and what is not checked", () => {
  const free = jointCompareView(BENT.free), peel = jointCompareView(BENT.peel);
  assert.equal(free.lead, "The load it fails at rises from 102.4 N/mm at 20 mm to 231.6 N/mm at 200 mm");
  assert.match(peel.lead, /^The load it fails at rises from 19\.37 N\/mm at 10 MPa to 211\.4 N\/mm at 60 MPa$/);
  assert.ok(free.rest.some((line) => /^What fails first changes: the adhesive's peel at 20 mm/.test(line)));
  assert.ok(free.rest.some((line) => /^The bending of the overlap is in these loads\. Not checked/.test(line)) && !free.rest.some((line) => /bending of a lap with one bond/.test(line)));
  assert.ok(free.rest.at(-1)!.startsWith("Worked with the length stated outside the overlap: 60 mm for the part the load comes in through. The far end is taken as free to turn"));
  assert.match(free.method, /with the overlap's bending/);
  assert.doesNotMatch(free.method, /peel not included/);
  assert.ok(free.table.head.includes("Smallest, bond held flat, MPa"));
});

test("a value the bending can't be worked at has no load and says why, never the higher one of the bond held flat", () => {
  const thick = jointCompareView(BENT.thick), soft = jointCompareView(BENT.soft);
  assert.deepEqual(thick.table.rows.at(-1)!.cells.slice(-2), ["-", "-"]);
  assert.ok(thick.rest.some((line) => /^At 4\.1 mm no load is given\. .*state|^At 4\.1 mm no load is given\. .*has to be stated/.test(line)));
  assert.ok(thick.rest.some((line) => /^These loads hold where the parts run on/.test(line)) && /peel not included/.test(thick.method));
  assert.match(soft.lead, /^The load it fails at is 25\.\d+ N\/mm at 310 MPa$/);
  assert.ok(soft.rest.some((line) => /^At 290 MPa the load it fails at is not given: the adhesive is too soft there/.test(line)));
  for (const view of [thick, soft]) assert.doesNotMatch([view.lead, view.second, ...view.rest, ...view.table.rows.flatMap((r) => r.cells)].join(" "), /\b600\b|null|NaN|undefined/);
});

test("where only some of the values have a lap that bends, the first line says the bond is held flat and the bent load stands under it", () => {
  const warm = jointCompareView(BENT.warm);
  assert.match(warm.lead, /600 N\/mm.*with the bond held flat and peel not checked$/);
  assert.match(warm.second!, /^With the bending of the overlap: at 0 degC it fails at 221\.9 N\/mm\.$/);
  assert.ok(warm.rest.some((line) => /^These are of the bond held flat, at every one alike/.test(line)));
});

test("a load past the one the joint fails at is said not to be carried", () => {
  assert.ok(jointCompareView(BENT.load).rest.includes("The joint fails at 221.9 N/mm, before 300 N/mm."));
});

test("a shear past the one the bond fails at is said not to be carried, as a pull is", () => {
  const sheared = structuredClone(BENT.load); // the same rows as loads in the plane
  Object.assign(sheared.comparison, { path: "applied.shear", bending: undefined }); sheared.joint.applied = { shear: 100 };
  assert.ok(jointCompareView(sheared).rest.some((line) => /^The joint fails at [\d.,]+ N\/mm, before 300 N\/mm\.$/.test(line)));
});
