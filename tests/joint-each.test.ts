import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import type { JointTable } from "../lib/joint";
import type { JointCasesFound } from "../lib/joint-cases";
import { EACH_HEAD, eachCase, eachJointTables, eachOption, SAME_HEAD } from "../lib/joint-each";

// Every value each of several joints was worked with, by name (ADR-0184 amendment 49).
const FOUND = (JSON.parse(readFileSync("tests/fixtures/planner/joint-cases.json", "utf8")) as { cases: { found: { found: JointCasesFound }[] } }).cases.found[0].found;
const lap = (change: (joint: JointTable) => void = () => {}): JointTable => {
  const joint = { units: "mm-MPa", adherends: { load_in: { name: "steel plate", modulus: 200000, tension_strength: 400 }, load_out: { name: "steel strap", modulus: 200000, tension_strength: 400 } },
    steps: [{ length: 60, load_in_thickness: 3, load_out_thickness: 3 }], adhesives: [{ shear_modulus: 900, thickness: 0.2, shear_strength: 30 }], applied: { load: 100 } } as unknown as JointTable;
  change(joint);
  return joint;
};
const of = (joints: JointTable[]) => eachJointTables(joints.map((joint, k) => ({ name: `Joint ${k + 1}`, joint })));
const row = (tables: ReturnType<typeof of>, is: string) => tables.flatMap((t) => t.rows).find((r) => r[0] === is);

test("a second joint worked with a value of the first shows it by name", () => {
  // "the same lap in brass": the modulus is its own and the strength is the steel's
  const [differ, same] = of([lap(), lap((j) => { j.adherends.load_in.modulus = 100000; })]);
  assert.deepEqual(differ, { caption: differ.caption, head: [EACH_HEAD, "Joint 1", "Joint 2"], rows: [["Steel plate: modulus", "200,000 MPa", "100,000 MPa"]] });
  assert.equal(same.head[0], SAME_HEAD);
  assert.deepEqual(same.rows.find((r) => r[0] === "Steel plate: strength in tension"), ["Steel plate: strength in tension", "400 MPa"]);
  assert.ok(same.rows.some((r) => r[0] === "Overlap: length"), "every value stands in one of the two");
});

test("a value one joint does not have is a dash, and a joint alone has one list of every value", () => {
  const tables = of([lap(), lap((j) => { delete j.adherends.load_in.tension_strength; })]);
  assert.deepEqual(row(tables, "Steel plate: strength in tension"), ["Steel plate: strength in tension", "400 MPa", "–"]);
  assert.deepEqual(of([]), []);
  const [one, ...more] = of([lap()]);
  assert.deepEqual([one.head, more], [["Values used", "Value"], []]);
  for (const line of [["Steel plate: modulus", "200,000 MPa"], ["Steel plate: strength in tension", "400 MPa"], ["Steel strap: strength in tension", "400 MPa"], ["Adhesive: shear strength", "30 MPa"]])
    assert.deepEqual(one.rows.find((r) => r[0] === line[0]), line);
});

test("a part with another name in each joint keeps one row for each of its values", () => {
  const tables = of([lap(), lap((j) => { j.adherends.load_in.name = "brass plate"; j.adherends.load_in.modulus = 100000; })]);
  assert.deepEqual(row(tables, "The part the load comes in through"), ["The part the load comes in through", "steel plate", "brass plate"]);
  assert.deepEqual(row(tables, "The part the load comes in through: modulus"), ["The part the load comes in through: modulus", "200,000 MPa", "100,000 MPa"]);
  assert.deepEqual(row(tables, "The part the load comes in through: strength in tension")?.slice(1), ["400 MPa"]);
});

test("two parts of one name are told apart, so neither's value stands on the other's row", () => {
  const twin = (j: JointTable) => { j.adherends.load_out.name = "steel plate"; };
  const tables = of([lap(twin), lap((j) => { twin(j); delete j.adherends.load_in.tension_strength; j.adherends.load_out.tension_strength = 500; })]);
  assert.deepEqual(row(tables, "Steel plate, the part the load comes in through: strength in tension")?.slice(1), ["400 MPa", "–"]);
  assert.deepEqual(row(tables, "Steel plate, the part the load leaves through: strength in tension")?.slice(1), ["400 MPa", "500 MPa"]);
});

test("a single and a double lap side by side keep one name for each part, and more than three joints stand a row each", () => {
  const bare = (change: (j: JointTable) => void) => lap((j) => { delete j.adherends.load_in.name; delete j.adherends.load_out.name; change(j); });
  const tables = of([bare(() => {}), bare((j) => { j.middle = "load_in"; })]);
  assert.deepEqual(row(tables, "The part the load comes in through: modulus")?.slice(1), ["200,000 MPa"]);
  assert.deepEqual(row(tables, "Double lap, in the middle")?.slice(1), ["–", "part the load comes in through"]);
  const four = of([60, 70, 80, 90].map((length) => lap((j) => { j.steps[0].length = length; })));
  assert.deepEqual(four[0].head, [EACH_HEAD, "Overlap: length"]);
  assert.deepEqual(four[0].rows, [["Joint 1", "60 mm"], ["Joint 2", "70 mm"], ["Joint 3", "80 mm"], ["Joint 4", "90 mm"]]);
});

test("a part or an adhesive nobody named says so over its values, in one joint and beside others", () => {
  const bare = (change: (j: JointTable) => void = () => {}) => lap((j) => { delete j.adherends.load_in.name; change(j); });
  const [one] = of([bare()]), at = one.rows.findIndex((r) => r[0] === "The part the load comes in through: material");
  assert.deepEqual(one.rows.slice(at, at + 3), [["The part the load comes in through: material", "not named"], ["The part the load comes in through: modulus", "200,000 MPa"], ["The part the load comes in through: strength in tension", "400 MPa"]]);
  assert.deepEqual(row([one], "Adhesive: material"), ["Adhesive: material", "not named"]);
  assert.equal(row([one], "Steel strap: material"), undefined);
  assert.deepEqual(row(of([bare(), lap()]), "The part the load comes in through")?.slice(1), ["not named", "steel plate"]);
  assert.deepEqual(row(of([bare(), bare((j) => { j.middle = "load_in"; })]), "The part the load comes in through: material")?.slice(1), ["not named"]);
  const glued = of([lap(), lap((j) => { j.adhesives[0].name = "FM 300"; j.adhesives.push({ name: "EA 9309", shear_modulus: 700, thickness: 0.2, shear_strength: 25 } as JointTable["adhesives"][number]); })]);
  assert.deepEqual(row(glued, "Adhesive 1")?.slice(1), ["not named", "FM 300"]);
  assert.deepEqual(row(glued, "Adhesive 2")?.slice(1), ["–", "EA 9309"]); // no second adhesive there
});

test("the joints are those of the answer: a refused one has no values, and an answer kept from before has none to show", () => {
  const each = eachCase(FOUND.cases);
  assert.deepEqual(each.map((one) => one.name), ["Joint P", "Joint Q"]);
  assert.deepEqual(each.map((one) => one.joint), FOUND.cases.map((c) => c.joint));
  assert.equal(eachCase([{ ...FOUND.cases[0], refused: "no", joint: null }]).length, 0);
  assert.deepEqual(eachOption({ action: "design", found: {} }), []);
  assert.deepEqual(eachOption({ action: "design", found: { each: [{ name: "brass", joint: lap() }, { name: "steel", joint: null }] } }).map((one) => one.name), ["Brass"]);
});
