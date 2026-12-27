import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { boltedValues, type BoltedReport, type BoltedTable } from "../lib/bolted";
import type { JointReport, JointTable } from "../lib/joint";
import { jointAnswer } from "../lib/joint-chat";
import { checkYours } from "../lib/load-stands";
import { boltedLoadTaken as boltedTaken, jointLoadTaken as jointTaken, variesBy, withUsed } from "../lib/load-taken";
import { readBoltedApproval } from "../lib/studio-api";

// How the load was taken and the values used, from the values the solver was given and never the message (ADR-0184 amendment 54).
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const boltedLoadTaken = (...of: Parameters<typeof boltedTaken>) => checkYours(boltedTaken(...of)), jointLoadTaken = (...of: Parameters<typeof jointTaken>) => checkYours(jointTaken(...of));
const bolted = (name: string) => { const a = readBoltedApproval(read(`bolted-${name}`).approved); return { table: a.bolted as BoltedTable, report: a.report as BoltedReport }; };

/** The report as the engine gives it under `force` on the whole joint: each row keeps its share of it. */
const under = (report: BoltedReport, force: number): BoltedReport => ({ ...report, at: { load: force, what: "applied", force }, rows: report.rows.map((r) => ({ ...r, bolt_load: (force * r.share) / r.bolts })) });

test("a bolted joint's load is said with every bolt it is on, as the engineer stated it", () => {
  const rows = bolted("rows");
  assert.equal(boltedLoadTaken(rows.table, rows.report), "Check that this load is yours: 3,000 lb/in on the whole joint, all its bolts and both outer plates together.");
  const half = bolted("half"); // stated whole, answered on half: 1,400 N and not the 700 N of the half
  assert.equal(boltedLoadTaken(half.table, half.report), "Check that this load is yours: 1,400 N on the whole joint, one line of 3 bolts and both outer plates together (466.667 N on each bolt on average, through both its shear planes), and the loads in this answer are on half of it.");
  const force = bolted("force"), of = (applied: { force?: number; load?: number; strip?: number }, more: Partial<BoltedReport> = {}) => boltedLoadTaken({ ...force.table, applied }, { ...(applied.force === undefined ? force.report : under(force.report, applied.force)), ...more });
  assert.equal(of({ force: 12000 }), "Check that this load is yours: 12,000 N on the whole joint, all 5 bolts together (2,400 N on each bolt on average).");
  assert.equal(of({ force: 60000 }, { shear: "double" }), "Check that this load is yours: 60,000 N on the whole joint, all 5 bolts and both outer plates together (12,000 N on each bolt on average, through both its shear planes).");
  assert.equal(of({ load: 120 }), "Check that this load is yours: 120 N/mm on the whole joint, all 5 bolts together.");
  assert.equal(of({ force: 3000, strip: 28 }, { strip: { width: 28, across: [1], whole: false } }), "Check that this load is yours: 3,000 N on each 28 mm of the joint's width, all the bolts in it together.");
});

test("the load on each bolt is the engine's own, on the whole joint, whichever way the load is stated and whatever half it is counted on", () => {
  const all = Object.entries(read("bolted-load-held") as Record<string, { table: BoltedTable; report: BoltedReport }>), number = (text?: string) => Number(text?.replaceAll(",", ""));
  assert.equal(all.length, 36);
  for (const [name, { table, report }] of all) {
    const line = boltedLoadTaken(table, report)!.replace(/[\u00a0\u202f]/g, " "), us = name.startsWith("US"), each = us ? 6744.27 : 30000;
    const added = report.rows.reduce((sum, r) => sum + r.bolt_load! * r.bolts, 0) * (report.half ? 2 : 1);
    const said = number((/\(([\d,.]+) \S+ on each bolt on average/.exec(line) ?? /yours: ([\d,.]+) \S+ on each bolt/.exec(line))?.[1]);
    assert.ok(Math.abs(said * 6 - added) < 1e-5 * added && Math.abs(said - each) < 0.01, `${name}: ${line}`);
    assert.equal(/through both its shear planes/.test(line), report.shear === "double", name);
  }
  const half = all.find(([name]) => name === "mm-MPa, joint, double shear, a load on the width of half")![1];
  assert.equal(boltedLoadTaken(half.table, half.report), "Check that this load is yours: 3,000 N/mm on the whole joint, all 6 bolts and both outer plates together (30,000 N on each bolt on average, through both its shear planes), and the loads in this answer are on half of it.");
  // at the load it fails at, and not at one that is stated, the bolts' loads are nobody's to check
  assert.doesNotMatch(boltedLoadTaken(half.table, { ...half.report, at: { ...half.report.at!, what: "failure" } })!, /on each bolt/);
});

test("one bolt: said there too, with both its shear planes, and as counted where nobody said that it is one", () => {
  const { table, report } = bolted("force"), rows = [{ ...report.rows[0], bolts: 1 }], one = { ...report, rows };
  assert.equal(boltedLoadTaken({ ...table, rows: [{ bolts: 1 }], applied: { force: 10000 } }, one), "Check that this load is yours: 10,000 N on the whole joint, its one bolt.");
  assert.equal(boltedLoadTaken({ ...table, rows: [{ bolts: 1 }], applied: { force: 10000 } }, { ...one, shear: "double" }), "Check that this load is yours: 10,000 N on the whole joint, both shear planes of its one bolt together.");
  assert.equal(boltedLoadTaken({ ...table, rows: [{}], applied: { force: 10000 } }, { ...one, one_line: true }), "Check that this load is yours: 10,000 N on the whole joint, counted as one bolt.");
});

test("a load nobody stated: what every load in the answer is on; loads stated on each bolt are said with the whole load they make", () => {
  const loads = bolted("loads"), none = bolted("force");
  const at = (bolts: number[], shear: "single" | "double", count = 2) => boltedLoadTaken({ ...loads.table, rows: bolts.map((bolt_load) => ({ bolt_load, bolts: count })) },
    { ...loads.report, shear, strip: { width: null, across: [], whole: false }, one_line: undefined, rows: bolts.map(() => ({ ...loads.report.rows[0], bolts: count })) });
  assert.equal(at([12000, 12000, 12000], "single"), "Check that this load is yours: 12,000 N on each bolt, which makes 72,000 N on the whole joint, all 6 bolts together.");
  assert.equal(at([12000, 12000, 12000], "double"), "Check that this load is yours: 12,000 N on each bolt, through both its shear planes together, which makes 72,000 N on the whole joint, all 6 bolts together.");
  assert.equal(at([12000, 9000], "single"), "Check that this load is yours: 12,000 N and 9,000 N on each bolt of its rows, in their order, which makes 42,000 N on the whole joint, all 4 bolts together.");
  assert.equal(at([12000], "single", 1), "Check that this load is yours: 12,000 N on each bolt, which makes 12,000 N on the whole joint, its one bolt.");
  assert.equal(boltedLoadTaken(none.table, none.report), "Every load here is on the whole joint, all 5 bolts together.");
  const values = boltedValues(loads.table, loads.report).map((r) => `${r.is}: ${r.value}`);
  assert.ok(values.includes("Row 1: load on each bolt: 4,600 N") && values.includes("Row 3: load on each bolt: 3,500 N") && values.includes("Bolts in each row: 1"), values.join("\n"));
});

test("a patch's load is on every bolt at each side of its hole", () => {
  const { table, report } = bolted("patch");
  assert.equal(boltedLoadTaken({ ...table, applied: { load: 90 } }, report), "Check that this load is yours: 90 N/mm on the whole patch, all its bolts on each side of the hole together.");
});

test("a double lap's load is said on both sides together, with each side's part; a single lap's on its one bond", () => {
  const { joint, report } = read("joint-double").stated.approved as { joint: JointTable; report: JointReport }, outer = "load_out" as const;
  const named = (name?: string): JointTable => ({ ...joint, adherends: { ...joint.adherends, [outer]: { ...joint.adherends[outer], name } } });
  assert.equal(jointLoadTaken(named("steel strap"), report), "Check that this load is yours: 600 N/mm on the whole joint, both straps together (300 N/mm on each).");
  assert.equal(jointLoadTaken(named(), report), "Check that this load is yours: 600 N/mm on the whole joint, both outer parts together (300 N/mm on each).");
  assert.equal(jointLoadTaken(named("strap"), { ...report, total: { unit: "N", load: 15000 } }), "Check that this load is yours: 15,000 N (600 N/mm) on the whole joint, both straps together (7,500 N on each).");
  assert.equal(jointLoadTaken({ ...named("strap"), applied: { load: 600, shear: 50 } }, report), "Check that this load is yours: 600 N/mm and 50 N/mm of shear on the whole joint, both straps together.");
  assert.equal(jointLoadTaken({ ...named("strap"), applied: undefined }, report), "Every load here is on the whole joint, both straps together.");
  const single = read("joint-talk").stated.approved;
  assert.match(jointLoadTaken(single.joint, single.report)!, /^Check that this load is yours: .+ on the whole joint, its one bond\.$/);
  const doubler: JointTable = { ...joint, middle: "load_in", doubler: "load_out" };
  assert.equal(jointLoadTaken(doubler, report), "Check that this load is yours: 600 N/mm on the part and both doublers together.");
});

test("a load that varies is not said as one number, and joints of several kinds are said together", () => {
  const { joint } = read("joint-double").stated.approved;
  assert.match(jointLoadTaken(joint, null, variesBy(["applied.load"]))!, /^Every load here is on the whole joint, both /);
  assert.equal(jointLoadTaken(joint, null, variesBy(["joint.middle"])), "Every load here is on the whole of its joint, every bond together.");
  const { table, report } = bolted("force"), applied = { ...table, applied: { force: 12000 } };
  assert.equal(boltedLoadTaken(applied, report, variesBy(["rows.count"])), "Check that this load is yours: 12,000 N on the whole joint, all its bolts together.");
  assert.equal(boltedLoadTaken(applied, report, variesBy(["applied.force"])), "Every load here is on the whole joint, all 5 bolts together.");
});

test("an answer in text ends with how the load was taken and every modulus and strength under its name", () => {
  const { joint, report } = read("joint-double").stated.approved, said = withUsed(jointAnswer("peak", report, "What is the peak shear?"), joint, report, ["From your message: 2 straps."]);
  assert.ok(said.lines.some((l) => /^Check that this load is yours: .+ on the whole joint, both .+ together/.test(l)));
  assert.ok(said.lines.includes("From your message: 2 straps."));
  const values = said.lines.find((l) => l.startsWith("Values used. "))!;
  for (const each of ["Inner plate: modulus: 70,000 MPa", "Adhesive: shear modulus: 800 MPa", "Adhesive: thickness: 0.2 mm", "Adhesive: shear strength: 35 MPa", "Load along the joint: 600 N/mm"]) assert.ok(values.includes(each), values);
  const outside = jointAnswer("outside", report, "What does it leave out?");
  assert.equal(withUsed(outside, joint, report, []), outside);
});

test("one line asks for the load, the width and the strengths together, in that order", () => {
  assert.equal(checkYours({ load: "12 kN on the whole joint, all 4 bolts together", width: true, strengths: ["the bolts 400 MPa in shear", "both plates 800 MPa in bearing"] }),
    "Check that this load, this width and these strengths are yours: 12 kN on the whole joint, all 4 bolts together; the bolts 400 MPa in shear; both plates 800 MPa in bearing.");
  assert.equal(checkYours({ every: "the whole joint, all 4 bolts together", strengths: ["the bolts 400 MPa in shear"] }),
    "Every load here is on the whole joint, all 4 bolts together. Check that these strengths are yours: the bolts 400 MPa in shear.");
  assert.equal(checkYours({}), null);
});
