import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { boltedValues, type BoltedReport, type BoltedTable } from "../lib/bolted";
import type { JointReport, JointTable } from "../lib/joint";
import { jointAnswer } from "../lib/joint-chat";
import { boltedLoadTaken, jointLoadTaken, variesBy, withUsed } from "../lib/load-taken";
import { readBoltedApproval } from "../lib/studio-api";

// How the load was taken and the values used, from the values the solver was given and never the message (ADR-0184 amendment 54).
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const bolted = (name: string) => { const a = readBoltedApproval(read(`bolted-${name}`).approved); return { table: a.bolted as BoltedTable, report: a.report as BoltedReport }; };

test("a bolted joint's load is said with every bolt it is on, as the engineer stated it", () => {
  const rows = bolted("rows");
  assert.equal(boltedLoadTaken(rows.table, rows.report), "3,000 lb/in taken as the load on the whole joint, all its bolts and both outer plates together.");
  const half = bolted("half"); // stated whole, answered on half: 1,400 N and not the 700 N of the half
  assert.equal(boltedLoadTaken(half.table, half.report), "1,400 N taken as the load on the whole joint, one line of 3 bolts and both outer plates together: 466.667 N on each bolt on average, through both its shear planes. The answer gives loads on half of it.");
  const force = bolted("force"), of = (applied: object, more: Partial<BoltedReport> = {}) => boltedLoadTaken({ ...force.table, applied }, { ...force.report, ...more });
  assert.equal(of({ force: 12000 }), "12,000 N taken as the load on the whole joint, all 5 bolts together: 2,400 N on each bolt on average.");
  assert.equal(of({ force: 60000 }, { shear: "double" }), "60,000 N taken as the load on the whole joint, all 5 bolts and both outer plates together: 12,000 N on each bolt on average, through both its shear planes.");
  assert.equal(of({ load: 120 }), "120 N/mm taken as the load on the whole joint, all 5 bolts together.");
  assert.equal(of({ force: 3000, strip: 28 }, { strip: { width: 28, across: [1], whole: false } }), "3,000 N taken as the load on each 28 mm of the joint's width, all the bolts in it together.");
});

test("one bolt: said where it has two shear planes, or where nobody said that it is one, and not where nothing can be mistaken", () => {
  const { table, report } = bolted("force"), rows = [{ ...report.rows[0], bolts: 1 }], one = { ...report, rows };
  assert.equal(boltedLoadTaken({ ...table, rows: [{ bolts: 1 }], applied: { force: 10000 } }, one), null);
  assert.equal(boltedLoadTaken({ ...table, rows: [{ bolts: 1 }], applied: { force: 10000 } }, { ...one, shear: "double" }), "10,000 N taken as the load on the whole joint, both shear planes of its one bolt together.");
  assert.equal(boltedLoadTaken({ ...table, rows: [{}], applied: { force: 10000 } }, { ...one, one_line: true }), "10,000 N taken as the load on the whole joint, taken as one bolt.");
});

test("nothing is said of a load nobody stated; loads stated on each bolt are said with the whole load they make", () => {
  const loads = bolted("loads"), none = bolted("force");
  const at = (bolts: number[], shear: "single" | "double", count = 2) => boltedLoadTaken({ ...loads.table, rows: bolts.map((bolt_load) => ({ bolt_load, bolts: count })) },
    { ...loads.report, shear, strip: { width: null, across: [], whole: false }, one_line: undefined, rows: bolts.map(() => ({ ...loads.report.rows[0], bolts: count })) });
  assert.equal(at([12000, 12000, 12000], "single"), "12,000 N taken as the load on each bolt: 72,000 N on the whole joint, all 6 bolts together.");
  assert.equal(at([12000, 12000, 12000], "double"), "12,000 N taken as the load on each bolt, through both its shear planes together: 72,000 N on the whole joint, all 6 bolts together.");
  assert.equal(at([12000, 9000], "single"), "The loads stated on the bolts are taken as the load on each bolt of their row: 42,000 N on the whole joint, all 4 bolts together.");
  assert.equal(at([12000], "single", 1), null);
  assert.equal(boltedLoadTaken(none.table, none.report), null);
  const values = boltedValues(loads.table, loads.report).map((r) => `${r.is}: ${r.value}`);
  assert.ok(values.includes("Row 1: load on each bolt: 4,600 N") && values.includes("Row 3: load on each bolt: 3,500 N") && values.includes("Bolts in each row: 1"), values.join("\n"));
});

test("a patch's load is on every bolt at each side of its hole", () => {
  const { table, report } = bolted("patch");
  assert.equal(boltedLoadTaken({ ...table, applied: { load: 90 } }, report), "90 N/mm taken as the load on the whole patch, all its bolts on each side of the hole together.");
});

test("a double lap's load is said on both sides together, with each side's part; a single lap says nothing", () => {
  const { joint, report } = read("joint-double").stated.approved as { joint: JointTable; report: JointReport }, outer = "load_out" as const;
  const named = (name?: string): JointTable => ({ ...joint, adherends: { ...joint.adherends, [outer]: { ...joint.adherends[outer], name } } });
  assert.equal(jointLoadTaken(named("steel strap"), report), "600 N/mm taken as the load on the whole joint, both straps together: 300 N/mm on each.");
  assert.equal(jointLoadTaken(named(), report), "600 N/mm taken as the load on the whole joint, both outer parts together: 300 N/mm on each.");
  assert.equal(jointLoadTaken(named("strap"), { ...report, total: { unit: "N", load: 15000 } }), "15,000 N (600 N/mm) taken as the load on the whole joint, both straps together: 7,500 N on each.");
  assert.equal(jointLoadTaken({ ...named("strap"), applied: { load: 600, shear: 50 } }, report), "600 N/mm and 50 N/mm of shear taken as the load on the whole joint, both straps together.");
  assert.equal(jointLoadTaken({ ...named("strap"), applied: undefined }, report), null);
  const single = read("joint-talk").stated.approved;
  assert.equal(jointLoadTaken(single.joint, single.report), null);
  const doubler: JointTable = { ...joint, middle: "load_in", doubler: "load_out" };
  assert.equal(jointLoadTaken(doubler, report), "600 N/mm taken as the load on the part and both doublers together.");
});

test("a load that varies is not said as one number, and joints of several kinds are said together", () => {
  const { joint } = read("joint-double").stated.approved;
  assert.match(jointLoadTaken(joint, null, variesBy(["applied.load"]))!, /^Each load taken as the load on the whole joint, both /);
  assert.equal(jointLoadTaken(joint, null, variesBy(["joint.middle"])), "Each load is taken as the load on the whole of its joint, every bond together.");
  const { table, report } = bolted("force"), applied = { ...table, applied: { force: 12000 } };
  assert.equal(boltedLoadTaken(applied, report, variesBy(["rows.count"])), "12,000 N taken as the load on the whole joint, all its bolts together.");
  assert.equal(boltedLoadTaken(applied, report, variesBy(["applied.force"])), "Each load taken as the load on the whole joint, all 5 bolts together.");
});

test("an answer in text ends with how the load was taken and every modulus and strength under its name", () => {
  const { joint, report } = read("joint-double").stated.approved, said = withUsed(jointAnswer("peak", report, "What is the peak shear?"), joint, report, ["From your message: 2 straps."]);
  assert.ok(said.lines.some((l) => /taken as the load on the whole joint, both .+ together/.test(l)));
  assert.ok(said.lines.includes("From your message: 2 straps."));
  const values = said.lines.find((l) => l.startsWith("Values used. "))!;
  for (const each of ["Inner plate: modulus: 70,000 MPa", "Adhesive: shear modulus: 800 MPa", "Adhesive: thickness: 0.2 mm", "Adhesive: shear strength: 35 MPa", "Load along the joint: 600 N/mm"]) assert.ok(values.includes(each), values);
  const outside = jointAnswer("outside", report, "What does it leave out?");
  assert.equal(withUsed(outside, joint, report, []), outside);
});
