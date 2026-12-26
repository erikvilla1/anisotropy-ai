import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { jointAnswer } from "../lib/joint-chat";
import { adhesiveRows, jointHeadline, type JointReport } from "../lib/joint";

/** A pulled single lap of two 3 mm plates, whose bending is worked (ADR-0184 amendment 47): held flat it fails at 875 N/mm, bent a plate breaks at 299. */
const read = (name: string): JointReport => JSON.parse(readFileSync(new URL(`./fixtures/joint/${name}.json`, import.meta.url), "utf8")).report;
const LAP = read("lap-bends"), HOLDS = read("lap-bends-holds"), PEELS = read("lap-bends-peel"), BOND = read("lap-bends-bond");

test("a load past what a bent plate takes is not said to hold, whatever word the question uses", () => {
  assert.match(jointHeadline(LAP), /^The joint fails before 320 N\/mm: it is expected to fail at 298\.7 N\/mm, where the upper plate breaks first/);
  for (const asks of ["limit", "failure", "breaks"] as const) for (const ask of ["Does it hold 320 N/mm?", "Is it safe at 320 N/mm?"]) assert.equal(jointAnswer(asks, LAP, ask).heading, "The joint fails before 320 N/mm");
  assert.equal(jointAnswer("breaks", LAP, "What load does it fail at?").heading, "298.7 N/mm, where the upper plate breaks first");
});

test("a load it carries says what is left unchecked, with the peel's own value, and the loads of the bond held flat under it", () => {
  const said = jointAnswer("limit", HOLDS, "Does it hold 200 N/mm?");
  assert.equal(said.heading, "Nothing that is checked fails at 200 N/mm");
  assert.match(said.lines[0], /^Not checked: peel, which is 44\.75 MPa at 200 N\/mm\. It can/);
  assert.match(said.lines.at(-1)!, /^A single lap bends as it is pulled.*Held flat it would be: elastic limit 353\.2 N\/mm, adhesive fails at 875 N\/mm\.$/);
  const both = jointAnswer("breaks", BOND, "What load does it fail at?");
  assert.equal(both.lines.filter((line) => /Held flat it would be/.test(line)).length, 1);
  assert.match(both.lines.join(" "), /353\.2/);
});

test("the elastic limit and yielding are the bent lap's", () => {
  assert.equal(jointAnswer("limit", LAP, "What is the elastic limit load?").heading, "215.3 N/mm, the elastic limit load");
  assert.match(jointAnswer("limit", BOND, "Is it still elastic at 300 N/mm?").heading, /^No/);
  assert.equal(jointAnswer("yielded", LAP, "Does it yield at 320 N/mm?").heading, "Yes, it yields at 320 N/mm, as the overlap bends");
  const rows = adhesiveRows(LAP.adhesives[0], LAP);
  assert.deepEqual(rows.filter((r) => /Elastic|bends|peel/.test(r.is)).map((r) => r.value), ["35 MPa", "66.75 MPa", "215.3 N/mm"]);
});

test("a peel strength decides where it is the least, and its modulus is said to be taken where none is stated", () => {
  const said = jointAnswer("breaks", PEELS, "What load does it fail at?");
  assert.equal(said.heading, "175.6 N/mm, where the adhesive peels first");
  assert.match(said.lines.join(" "), /The peel at the overlap's end reaches its strength, 40 MPa, at 175\.6 N\/mm, worked with three times its shear modulus/);
  assert.equal(jointAnswer("outside", LAP, "What is the peel stress?").heading, "66.75 MPa, the largest peel");
  assert.equal(jointAnswer("outside", HOLDS, "What is the bending moment?").heading, "216.8 N·mm per mm of width, the largest");
});

test("what is asked of the bond held flat, or of a push, is answered as that and says so", () => {
  const flat = jointAnswer("breaks", LAP, "What load does it fail at, ignoring bending?");
  assert.equal(flat.heading, "875 N/mm, where the adhesive fails first");
  assert.match(flat.lines[0], /^Held flat, as asked/);
  assert.match(jointAnswer("limit", LAP, "Does it hold 200 N/mm in compression?").lines.join(" "), /^This is for a load in tension\. State the load in compression/);
  const peak = jointAnswer("peak", LAP, "What is the peak shear stress?");
  assert.match(peak.heading, /^31\.71 MPa/);
  assert.match(peak.lines[1], /^This is of the bond held flat\. A single lap bends as it is pulled, and with that the largest shear stress is 35 MPa/);
});
