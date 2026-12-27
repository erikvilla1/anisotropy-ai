import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { jointAnswer } from "../lib/joint-chat";
import { adhesiveRows, jointHeadline, jointIs, jointLeavesOut, jointTotals, notChecked, bentReport, runsOnLine, adhesiveLine, type JointReport } from "../lib/joint";
import { shapeNotes, shapeRows } from "../lib/joint-shape";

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
  assert.match(said.lines[0], /^Not checked: peel, which is 44\.75 MPa at 200 N\/mm; and the face of a part that is pushed as it bends/);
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
  assert.deepEqual(rows.filter((r) => /Elastic|bends|peel/.test(r.is)).map((r) => r.value), ["35 MPa", "66.63 MPa", "215.3 N/mm"]);
});

test("a peel strength decides where it is the least, and its modulus is said to be taken where none is stated", () => {
  const said = jointAnswer("breaks", PEELS, "What load does it fail at?");
  assert.equal(said.heading, "175.6 N/mm, where the adhesive peels first");
  assert.match(said.lines.join(" "), /The peel at the overlap's end reaches its strength, 40 MPa, at 175\.6 N\/mm, worked with three times its shear modulus/);
  assert.equal(jointAnswer("outside", LAP, "What is the peel stress?").heading, "66.63 MPa, the largest peel");
  assert.equal(jointAnswer("outside", HOLDS, "What is the bending moment?").heading, "216.8 N·mm per mm of width, the largest");
  assert.equal(jointAnswer("yielded", LAP, "Is the adhesive still elastic at 320 N/mm?").heading, "No, it yields at 320 N/mm, as the overlap bends");
});

test("what is given of the bond held flat says so, with what the bending makes of it", () => {
  const peak = jointAnswer("peak", LAP, "What is the peak shear stress?");
  assert.match(peak.heading, /^31\.71 MPa/);
  assert.match(peak.lines[1], /^This is of the bond held flat\. A single lap bends as it is pulled, and with that the largest shear stress is 35 MPa/);
});

test("no wording of the bending gets the higher load of the bond held flat: the bent load leads, and that one is named first under it", () => {
  for (const ask of ["What load does it fail at, ignoring bending?", "What load does it fail at without bending?", "What load does it fail at with the overlap held flat?", "By Volkersen, what load does it fail at?", "What does shear lag alone give?",
    "Is it safe to ignore the bending at 320 N/mm?", "Can we neglect the bending at 320 N/mm?", "Does ignoring the bending matter at 320 N/mm?", "Does it hold 320 N/mm, or did you ignore the bending?", "Was the bending ignored in that load? Does it hold 320 N/mm?",
    "Leave the bending in: does it hold 320 N/mm?", "Stop ignoring the bending: does it hold 320 N/mm?", "It is wrong to ignore the bending. Does it hold 320 N/mm?", "My colleague ignored the bending. Does it hold 320 N/mm?",
    "Volkersen says 750, does it really hold 320 N/mm?", "Does shear lag overestimate it, or does it hold 320 N/mm?", "What load does it fail at if I do not ignore the bending?", "Don't use shear lag alone: does it hold 320 N/mm?"]) {
    for (const asks of ["breaks", "failure", "limit"] as const) {
      const said = jointAnswer(asks, LAP, ask);
      assert.match(said.heading, asks === "limit" ? /298\.7|215\.3|^The joint fails before 320/ : /298\.7|^The joint fails before 320/, `${asks}: ${ask}`);
      assert.match(said.lines[0], /Held flat it would be: elastic limit 353\.2 N\/mm, adhesive fails at 875 N\/mm\.$/, ask);
      assert.equal(said.lines.filter((line) => /Held flat it would be/.test(line)).length, 1, ask);
    }
  }
});

test("of two adhesives the one too soft for its peel is named, and what the other's peel is stands", () => {
  const soft = read("lap-bends-soft"), both: JointReport = { ...PEELS, adhesives: [{ ...PEELS.adhesives[0], name: "film A" }, { ...soft.adhesives[0], name: "film B" }] };
  const said = jointAnswer("breaks", both, "What load does it fail at?");
  assert.match(said.lines[0], /^The peel with film B is not checked/);
  assert.match(jointIs(both), /The peel with film B is not checked.*Poisson's ratio is about 0\.42 or less/);
  for (const text of [said.heading, ...said.lines, jointHeadline(both), jointHeadline(bentReport(both)), ...jointLeavesOut(both)]) assert.doesNotMatch(text, /its peel is not checked|^The peel is not checked/, text);
});

test("a question that names a push of a lap that is pulled keeps the bent loads, and says a push is not worked", () => {
  for (const ask of ["Does the pushed face hold at 320 N/mm?", "Can the compressed side carry it?", "What load does it fail at in compression?", "Does it hold 320 N/mm if the compression strength is 100 MPa?"]) {
    const said = jointAnswer("breaks", LAP, ask);
    assert.ok(!/875/.test(said.heading), ask);
    assert.match(said.lines[0], /^This is for a load in tension/, ask);
  }
  assert.match(jointAnswer("failure", BOND, "Does it hold 200 N/mm when pushed?").lines.join(" "), /A push is not worked with the bending, nor whether the joint buckles/);
});

test("the totals on a width and the card a size is changed in give the bent loads too", () => {
  const wide = structuredClone(HOLDS), a = wide.adhesives[0], on = (load: number) => load * 25;
  Object.assign(wide, { width: 25, total: { unit: "N", load: on(200) } });
  Object.assign(a, { elastic_limit_total: on(a.elastic_limit_load!), failure_total: on(a.failure_load!) }); a.breaks!.total = on(a.breaks!.load!);
  Object.assign(a.bent!, { elastic_limit_total: on(a.bent!.elastic_limit_load!), failure_total: on(a.bent!.failure_load!) }); a.bent!.breaks!.total = on(a.bent!.breaks!.load!);
  assert.match(jointTotals(wide)!, /elastic limit is 5,383 N, and the adhesive fails at 21,8\d\d N; the joint is expected to fail at 7,467 N$/);
  assert.deepEqual(shapeRows(LAP).filter((r) => /limit|fail/.test(r.is)).map((r) => r.value), ["215.3 N/mm", "298.7 N/mm"]);
});

test("what is said to be checked is: a pushed face with no strength and an adhesive with no plastic strain are named", () => {
  assert.match(notChecked(bentReport(PEELS)), /^Not checked: the face of a part that is pushed as it bends/);
  const both = structuredClone(PEELS);
  for (const side of ["load_in", "load_out"] as const) delete both.adhesives[0].bent!.breaks!.adherends![side].other_sign_unchecked;
  assert.match(notChecked(bentReport(both)), /the adhesive up to its elastic limit and both parts are checked/);
});

test("a joint whose bending is not worked is not said to have it, and one adhesive's bent load is kept beside another's that did not settle", () => {
  const plied = read("example-plies");
  assert.ok(!/bends/.test(jointIs(plied)) && /bending from the offset/.test(jointLeavesOut(plied)[0]));
  assert.ok(/bends as it is pulled/.test(jointIs(LAP)) && !/bending from the offset/.test(jointLeavesOut(LAP).join(" ")));
  const two = structuredClone(LAP), other = structuredClone(two.adhesives[0]);
  delete other.bent; other.name = "film"; other.bending = { worked: false, why: "unsettled" }; two.adhesives.push(other);
  assert.match(jointHeadline(two), /298\.7 N\/mm/);
  assert.match(notChecked(bentReport(two)), /bending of the overlap with film/);
  assert.match(jointAnswer("breaks", two, "Does it hold 320 N/mm?").heading, /^With paste the joint fails before 320/);
});

test("the load at a strain asked for never leads above the load the bent lap fails at", () => {
  const asked = structuredClone(HOLDS), a = asked.adhesives[0];
  a.design = { strain: 0.24, elastic: 0.04375, share: 0.5, load: 860 };
  const said = jointAnswer("design", asked, "What load brings the adhesive to half its plastic strain?");
  assert.equal(said.heading, "The joint fails before that strain, at 298.7 N/mm");
  assert.match(said.lines[1], /^Held flat it would take 860 N\/mm/);
  a.design.load = 250;
  assert.match(jointAnswer("design", asked, "What load brings the adhesive to half its plastic strain?").heading, /^Held flat, 250 N\/mm/);
});

test("the loads with the bending in them say how far the parts have to run on, and what length was stated", () => {
  const line = runsOnLine(LAP)!;
  assert.match(line, /^These loads hold where the parts run on, outside the overlap, at least [\d.]+ mm for the upper plate and [\d.]+ mm for the lower plate\. Shorter, the joint can fail at less/);
  for (const [asks, ask] of [["breaks", "What load does it fail at?"], ["limit", "Does it hold 200 N/mm?"], ["outside", "What is the peel stress?"]] as const) assert.equal(jointAnswer(asks, LAP, ask).lines.join(" ").split(line).length, 2, ask);
  assert.ok(jointIs(LAP).endsWith(line));
  assert.equal(runsOnLine(read("lap-unlike-free")), "Worked with the length stated outside the overlap: 80 mm for the upper plate and 80 mm for the lower plate. The far end is taken as free to turn: at a clamp, the moment in the part there is not checked.");
});

test("a plate much stiffer than the other asks how far each runs on, and its bending is not called worked", () => {
  const unlike = read("lap-unlike"), said = jointAnswer("limit", unlike, "Does it hold 100 N/mm?");
  assert.match(said.lines.join(" "), /Not checked: bending of the overlap.*state both lengths and the bending is worked/);
  assert.match(jointIs(unlike), /state both lengths/);
  assert.equal(runsOnLine(unlike), null);
});

test("an adhesive too soft for its peel says so, and never prints a peel it has not", () => {
  const soft = read("lap-bends-soft");
  assert.equal(soft.adhesives[0].bending!.at_load!.peel, null);
  assert.equal(jointAnswer("outside", soft, "What is the peel stress?").heading, "The peel is not worked for an adhesive this soft");
  assert.match(jointHeadline(soft), /; its peel is not checked$/);
  assert.ok(soft.adhesives[0].bent!.breaks!.missing.includes("peel"));
  for (const [asks, ask] of [["breaks", "What load does it fail at?"], ["limit", "Does it hold 90 N/mm?"], ["failure", "Does it fail at 90 N/mm?"]] as const) assert.match(jointAnswer(asks, soft, ask).lines[0], /^The peel is not checked/);
  assert.match(notChecked(bentReport(soft)), /peel, as the adhesive is too soft for it to be worked by hand/);
  assert.ok(!adhesiveRows(soft.adhesives[0], soft).some((r) => r.is === "Largest peel"));
  for (const text of [adhesiveLine(soft.adhesives[0], soft), ...(["limit", "failure", "breaks", "peak", "outside", undefined] as const).flatMap((asks) => { const s = jointAnswer(asks, soft, "Does it hold 100 N/mm, with its peel?"); return [s.heading, ...s.lines]; })])
    assert.doesNotMatch(text, /null|NaN|undefined|no peel strength is stated/, text);
});

test("a peel says the adhesive it holds for and where it is read, and how far the parts run on stands right under a load", () => {
  for (const said of [jointAnswer("outside", LAP, "What is the peel stress?"), jointAnswer("breaks", PEELS, "What load does it fail at?")]) assert.equal(said.lines.join(" ").split("Poisson's ratio is about 0.42 or less").length, 2);
  for (const [asks, ask] of [["breaks", "What load does it fail at?"], ["limit", "Does it hold 200 N/mm?"], ["failure", "What load does it fail at?"]] as const) assert.match(jointAnswer(asks, HOLDS, ask).lines[1], /^These loads hold where the parts run on/);
});

test("the card a size is changed in gives no load at a size the bending is not worked at, and says why, so a size slid past it reads as no gain", () => {
  const without = (why: string): JointReport => ({ ...LAP, adhesives: LAP.adhesives.map(({ bent: _bent, ...a }) => ({ ...a, bending: { worked: false, why } })) });
  for (const [why, said] of [["free_length", /much stiffer than the other/], ["short", /too short beside the parts' thickness/], ["unsettled", /does not settle/]] as const) {
    assert.deepEqual(shapeRows(without(why)).filter((r) => /limit|fail|yield/i.test(r.is)), []);
    assert.equal(shapeNotes(without(why)).length, 1);
    assert.match(shapeNotes(without(why))[0], /^No load is given at this size\. The overlap bends as it is pulled, which lowers it/);
    assert.match(shapeNotes(without(why))[0], said);
  }
  // laminates, a push and the like never have it worked, at any size: their loads stay, and what they leave out is said under them
  assert.ok(shapeRows(without("plies")).some((r) => r.is === "Elastic limit"));
  assert.match(shapeNotes(without("plies"))[0], /^Not checked: bending of the overlap and peel\./);
});

test("the same card says under its loads what is not checked, a soft adhesive's peel by its reason", () => {
  const soft: JointReport = { ...LAP, adhesives: LAP.adhesives.map((a) => ({ ...a, bending: { ...a.bending!, peel: { checked: false, why: "soft" } } })) };
  assert.match(shapeNotes(soft)[0], /^Not checked: peel, as the adhesive is too soft for it to be worked by hand/);
  assert.match(shapeNotes(LAP)[0], /^Not checked: peel, which is/);
  assert.match(shapeNotes(LAP)[1], /^These loads hold where the parts run on/);
});
