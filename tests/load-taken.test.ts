import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { boltedValues, type BoltedReport, type BoltedTable } from "../lib/bolted";
import type { JointReport, JointTable } from "../lib/joint";
import { valueRows } from "../lib/joint-card";
import { jointAnswer, type JointQuestion } from "../lib/joint-chat";
import { boltedLoadTaken, cardTellsLoad, jointLoadTaken, tellsLoad, variesBy, withUsed } from "../lib/load-taken";
import { readBoltedApproval } from "../lib/studio-api";

// How the load was taken and the values used, from the values the solver was given and never the message (ADR-0184 amendment 54).
const read = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const bolted = (name: string) => { const a = readBoltedApproval(read(`bolted-${name}`).approved); return { table: a.bolted as BoltedTable, report: a.report as BoltedReport }; };

test("a bolted joint's load is said with every bolt it is on, as the engineer stated it", () => {
  const rows = bolted("rows");
  assert.equal(boltedLoadTaken(rows.table, rows.report), "3,000 lb/in taken as the load on the whole joint, all its bolts and both outer plates together.");
  const half = bolted("half"); // stated whole, answered on half: 1,400 N and not the 700 N of the half
  assert.equal(boltedLoadTaken(half.table, half.report), "1,400 N taken as the load on the whole joint, one line of 3 bolts and both outer plates together. The answer gives loads on half of it.");
  const force = bolted("force"), of = (applied: object, more: Partial<BoltedReport> = {}) => boltedLoadTaken({ ...force.table, applied }, { ...force.report, ...more });
  assert.equal(of({ force: 12000 }), "12,000 N taken as the load on the whole joint, all 5 bolts together.");
  assert.equal(of({ load: 120 }), "120 N/mm taken as the load on the whole joint, all 5 bolts together.");
  assert.equal(of({ force: 3000, strip: 28 }, { strip: { width: 28, across: [1], whole: false } }), "3,000 N taken as the load on each 28 mm of the joint's width, all the bolts in it together.");
});

test("one bolt: said where it has two shear planes, or where nobody said that it is one, and not where nothing can be mistaken", () => {
  const { table, report } = bolted("force"), rows = [{ ...report.rows[0], bolts: 1 }], one = { ...report, rows };
  assert.equal(boltedLoadTaken({ ...table, rows: [{ bolts: 1 }], applied: { force: 10000 } }, one), null);
  assert.equal(boltedLoadTaken({ ...table, rows: [{ bolts: 1 }], applied: { force: 10000 } }, { ...one, shear: "double" }), "10,000 N taken as the load on the whole joint, both shear planes of its one bolt together.");
  assert.equal(boltedLoadTaken({ ...table, rows: [{}], applied: { force: 10000 } }, { ...one, one_line: true }), "10,000 N taken as the load on the whole joint, taken as one bolt.");
});

test("nothing is said of a load nobody stated, nor of loads stated on each bolt, which are listed by name", () => {
  const loads = bolted("loads"), none = bolted("force");
  assert.equal(boltedLoadTaken(loads.table, loads.report), null);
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
  const { joint, report } = read("joint-double").stated.approved, said = withUsed(jointAnswer("peak", report, "What is the peak shear?"), joint, report);
  assert.ok(said.lines.some((l) => /taken as the load on the whole joint, both .+ together/.test(l)));
  const values = said.lines.find((l) => l.startsWith("Values used. "))!;
  for (const each of ["Inner plate: modulus: 70,000 MPa", "Adhesive: shear modulus: 800 MPa", "Adhesive: thickness: 0.2 mm", "Adhesive: shear strength: 35 MPa", "Load along the joint: 600 N/mm"]) assert.ok(values.includes(each), values);
  const outside = jointAnswer("outside", report, "What does it leave out?");
  assert.equal(withUsed(outside, joint, report), outside);
});

// Every kind of answer there is, by its name: the type asks for a line here for a new one, and each is tried with each question on each joint below.
const KINDS: Record<JointQuestion | "none", string> = { none: "", peak: "What is the peak shear?", limit: "What is its elastic limit?", failure: "What load does the bond fail at?", design: "What load brings it to a strain of 0.1?",
  breaks: "What load does it fail at, with the bending counted?", equations: "Show the equations.", yielded: "How much of it has yielded?", combined: "How do the two loads limit each other?", transverse: "What does the adherends' shear change?",
  bondline: "What does a thicker bondline change?", temperature: "What does the cooling do?", forces: "What force does each part carry?", steps: "What does each step pass?", stations: "What is the shear along the bond?", place: "What is the shear at 5 mm?",
  outside: "What is the peel stress?", whole: "Give me the result." };
const BENDING = ["What is the peel stress?", "How large is the bending moment?", "How much does the overlap bend?", "What load does it fail at, with the bending counted?"];
const JOINTS = ["lap-bends", "lap-bends-peel", "lap-bends-soft", "lap-bends-holds", "lap-unlike", "lap-unlike-free", "double-lap", "double-lap-breaks", "double-strap", "doubler", "example-answer", "example-at", "example-both", "example-breaks", "example-cooled",
  "example-ductile", "example-limit", "example-plies", "example-shear", "example-transverse", "example-two-adhesives", "example-two-ductile", "example-yields"];
const LEFT_OUT = "What does it leave out?";

test("every kind of answer that tells a load or a stress lists the joint's values, and only the plain what-it-leaves-out goes without", () => {
  let listed = 0;
  for (const name of JOINTS) {
    const { joint, report } = JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")) as { joint: JointTable; report: JointReport };
    assert.ok(valueRows(joint).length > 5, name);
    for (const kind of Object.keys(KINDS) as (keyof typeof KINDS)[]) for (const question of [KINDS[kind], ...BENDING, "Does it hold 100 N/mm?", LEFT_OUT]) {
      const asks = kind === "none" ? undefined : kind, said = jointAnswer(asks, report, question), where = `${name}, ${kind}, ${question}: ${said.heading}`;
      const number = [said.heading, ...said.lines].some((line) => /\d\S* (?:N|lb|kN|MPa|GPa|psi|ksi|Msi)\b/.test(line)); // a number with a unit of load or stress, read apart from the rule
      if (said.kind !== "answer") { assert.ok(!number, where); continue; }
      const text = withUsed(said, joint, report).lines.some((line) => line.startsWith("Values used. ")), card = cardTellsLoad([{ said, form: "number" }], report);
      if (said.heading === "Not in this calculation") { assert.ok((said.asks === "outside" || question === KINDS.breaks) && !number && !text && !card, where); continue; }
      assert.ok(text && card, where);
      listed++;
    }
  }
  assert.ok(listed > 2000, String(listed));
});

test("the bending of a lap, its peel and its moment stand over the values, in text and on a card", () => {
  const { joint, report } = JSON.parse(readFileSync("tests/fixtures/joint/lap-bends.json", "utf8")) as { joint: JointTable; report: JointReport };
  for (const question of BENDING) {
    const said = jointAnswer("outside", report, question);
    assert.ok(said.lines.some((l) => /fail/.test(l) && /N\/mm/.test(l)), question);
    assert.ok(withUsed(said, joint, report).lines.at(-1)!.startsWith("Values used. "), question);
  }
  const said = jointAnswer("outside", report, BENDING[0]), since = withUsed(said, joint, report, false).lines; // the joint on the page has changed since (amendment 61)
  assert.ok(since.some((l) => l.startsWith("Solved for: ")) && since.some((l) => l.startsWith("Values used. ")) && /has been changed since/.test(since.at(-1)!));
  const left = jointAnswer("outside", report, LEFT_OUT); // what it leaves out tells how far the parts run on and what the peel is for, and no load
  assert.ok(left.lines.some((l) => /\d/.test(l)) && !tellsLoad(left, report));
  assert.ok(tellsLoad({ heading: left.heading, lines: [...left.lines, "It fails at 467 N/mm."] }, report));
});
