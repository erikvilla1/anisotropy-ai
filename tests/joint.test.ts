import assert from "node:assert/strict";
import test from "node:test";
import { readFileSync } from "node:fs";
import {
  degreesOf, loadStated, temperatureLines, temperatureTable, waysSaid, adhesiveLine, adhesiveRows, boundaryName, combinedLines, EXAMPLE_JOINT, forcesTable, JOINT_LEAVES_OUT, jointHeadline, jointTotals, notAStrength, readKeptJoint, stepLoadsTable, valueAt, withAdhesiveAdded,
  anyPlies, withoutPlies, withAdhesiveRemoved, withStepAdded, withStepRemoved, withValue, type JointReport, type JointState,
} from "../lib/joint";
import { shown } from "../lib/repair";
import { jointAnswer } from "../lib/joint-chat";

// The bonded joint's table and words (ADR-0184): the page edits the engine's table and words its answer; it computes no number.

test("a load given as a total force is the load per unit width its field shows once it or its width is typed on the page", () => {
  const forced = { ...EXAMPLE_JOINT, applied: { load: 300, width: 100, force_on: "joint" as const } };
  assert.deepEqual(withValue(forced, "applied.width", 30).applied, { load: 300, width: 30 });
  assert.deepEqual(withValue(forced, "applied.load", 200).applied, { load: 200, width: 100 });
  assert.deepEqual(withValue(forced, "steps.0.length", 9).applied, forced.applied, "another value leaves it a total force");
});

test("a value is set and emptied at its path, and an emptied load or stations table leaves the table", () => {
  const set = withValue(EXAMPLE_JOINT, "steps.1.length", 12);
  assert.equal(valueAt(set, "steps.1.length"), 12);
  assert.equal(valueAt(EXAMPLE_JOINT, "steps.1.length"), 8, "the example is never changed in place");
  const emptied = withValue(set, "steps.1.length", undefined);
  assert.equal("length" in emptied.steps[1], false, "the engine says what is missing");
  const noLoad = withValue(EXAMPLE_JOINT, "applied.load", undefined);
  assert.equal("applied" in noLoad, false, "no load: each adhesive is answered at its own limit");
  const divided = withValue(EXAMPLE_JOINT, "stations.divisions", 4);
  assert.deepEqual(divided.stations, { divisions: 4 });
  assert.equal("stations" in withValue(divided, "stations.divisions", undefined), false);
  assert.equal(valueAt(withValue(EXAMPLE_JOINT, "adherends.load_out.modulus", 70000), "adherends.load_out.modulus"), 70000);
  assert.equal(withValue(EXAMPLE_JOINT, "units", "US").units, "US");
});

test("a layup begun takes the place of the adherend's one modulus and strength, and an adherend goes back to one modulus with nothing of its plies left (amendment 29)", () => {
  const strong = withValue(withValue(EXAMPLE_JOINT, "adherends.load_out.tension_strength", 260), "steps.1.load_out_modulus", 50000);
  const plied = withValue(withValue(withValue(strong, "adherends.load_out.layup", "[0/90]s"), "adherends.load_out.E1", 150000), "check.criterion", "tsai_wu");
  assert.deepEqual(plied.adherends.load_out, { name: "right laminate", layup: "[0/90]s", E1: 150000 });
  assert.equal("load_out_modulus" in plied.steps[1], false);
  assert.deepEqual(plied.adherends.load_in, EXAMPLE_JOINT.adherends.load_in, "the other adherend is as it was");
  assert.equal(withValue(withValue(plied, "adherends.load_out.modulus", 70000), "adherends.load_out.layup", "[0/90]2s").adherends.load_out.modulus, 70000, "a modulus stated beside the plies stays");
  const back = withoutPlies(plied, "load_out");
  assert.deepEqual([back.adherends.load_out, "check" in back, anyPlies(back, "load_out")], [{ name: "right laminate" }, false, false]);
});

test("steps and adhesives are added after the last and taken out, never the last one", () => {
  const more = withStepAdded(EXAMPLE_JOINT);
  assert.equal(more.steps.length, EXAMPLE_JOINT.steps.length + 1);
  assert.deepEqual(more.steps.at(-1), EXAMPLE_JOINT.steps.at(-1));
  assert.equal(withStepRemoved(more, 0).steps[0].load_in_thickness, EXAMPLE_JOINT.steps[1].load_in_thickness);
  const one = { ...EXAMPLE_JOINT, steps: [EXAMPLE_JOINT.steps[0]] };
  assert.equal(withStepRemoved(one, 0).steps.length, 1);
  const two = withAdhesiveAdded(EXAMPLE_JOINT);
  assert.equal(two.adhesives.length, 2);
  assert.equal(two.adhesives[1].name, undefined, "a new adhesive takes the last one's values but not its name");
  assert.equal(two.adhesives[1].shear_modulus, EXAMPLE_JOINT.adhesives[0].shear_modulus);
  assert.equal(withAdhesiveRemoved(EXAMPLE_JOINT, 0).adhesives.length, 1);
});

test("a kept joint is read back, and anything else is none", () => {
  const kept = readKeptJoint(JSON.stringify({ title: "Splice", joint: EXAMPLE_JOINT }));
  assert.deepEqual(kept, { title: "Splice", joint: EXAMPLE_JOINT });
  assert.equal(readKeptJoint(null), null);
  assert.equal(readKeptJoint("not json"), null);
  assert.equal(readKeptJoint(JSON.stringify({ joint: { ...EXAMPLE_JOINT, units: "cubits" } })), null);
  assert.equal(readKeptJoint(JSON.stringify({ joint: { ...EXAMPLE_JOINT, steps: "four" } })), null);
});

const state = (load: number, peak: number): JointState => ({
  load, peak_shear: { value: peak, step: 1, end: "start", x: 0 }, stations: [], boundaries: [], curve: [],
});
const report = (adhesives: JointReport["adhesives"]): JointReport => ({
  units: { force: "N/mm", stress: "MPa", length: "mm", modulus: "MPa" }, adherends: { load_in: null, load_out: null }, length: 32, divisions: 1, adhesives,
});

test("with the width the load acts on stated, the loads are also said as totals on it", () => {
  // ADR-0184 amendment 9: an engineer who gave the pull as a force on a width reads the answer the same way
  const one = report([{ name: "film", at_load: state(250, 30), elastic_limit_load: 290, elastic_limit_total: 11600, at_limit: state(290, 35) }]);
  assert.equal(jointTotals(one), null);
  const wide: JointReport = { ...one, width: 40, total: { unit: "N", load: 10000 } };
  assert.equal(jointTotals(wide), "On the 40 mm width: 10,000 N applied; the elastic limit is 11,600 N");
  const two: JointReport = { ...wide, adhesives: [...wide.adhesives, { name: null, at_load: state(250, 40), elastic_limit_load: 200, elastic_limit_total: 8000, at_limit: state(200, 32) }] };
  assert.equal(jointTotals(two), "On the 40 mm width: 10,000 N applied; elastic limits: film 11,600 N, Adhesive 2 8,000 N");
  const noStrength: JointReport = { ...wide, adhesives: [{ name: "film", at_load: state(250, 30), elastic_limit_load: null, elastic_limit_total: null, at_limit: null }] };
  assert.equal(jointTotals(noStrength), "On the 40 mm width: 10,000 N applied");
  const limit = jointAnswer("limit", wide, "is it still elastic at this load?");
  assert.ok(limit.kind === "answer" && limit.lines.includes("On the 40 mm width: 10,000 N applied; the elastic limit is 11,600 N."));
  // a width is the load's: with the load cleared none is kept, so the joint can still be worked
  const kept = withValue(withValue(EXAMPLE_JOINT, "applied.width", 40), "applied.load", undefined);
  assert.equal(kept.applied, undefined);
});

test("the headline names the adhesive that reaches its limit first and says where the load stands beside it", () => {
  const one = report([{ name: "film", at_load: state(250, 30), elastic_limit_load: 290, at_limit: state(290, 35) }]);
  assert.equal(jointHeadline(one), "The adhesive stays elastic at 250 N/mm: its elastic limit is 290 N/mm");
  assert.equal(adhesiveLine(one.adhesives[0], one), "largest shear stress 30 MPa at the start of step 1 (0 mm); elastic limit 290 N/mm");
  const two = report([one.adhesives[0], { name: null, at_load: state(250, 40), elastic_limit_load: 200, at_limit: state(200, 32) }]);
  assert.equal(jointHeadline(two), "Adhesive 2 is past its elastic limit at 250 N/mm: the limit is 200 N/mm");
  const both = report([one.adhesives[0], { ...two.adhesives[1], elastic_limit_load: 260 }]);
  assert.equal(jointHeadline(both), "Every adhesive stays elastic at 250 N/mm: the lowest elastic limit is Adhesive 2's, 260 N/mm");
  const noLoad = report([{ name: "film", at_load: null, elastic_limit_load: 290, at_limit: state(290, 35) }]);
  assert.equal(jointHeadline(noLoad), "The adhesive's elastic limit is 290 N/mm");
  const noStrength = report([{ name: "film", at_load: state(250, 30), elastic_limit_load: null, at_limit: null }]);
  assert.match(jointHeadline(noStrength), /no adhesive has a shear strength/);
  assert.match(adhesiveLine(noStrength.adhesives[0], noStrength), /no elastic limit: its shear strength is not stated$/);
});

test("what the answer leaves out names peel, the offset's bending and a yielding adhesive", () => {
  const said = JOINT_LEAVES_OUT.join(" ").toLowerCase();
  for (const word of ["peel", "bending", "yields", "through the bondline's thickness"]) assert.ok(said.includes(word), word);
});

// the engine's answers to the page's example (scripts/joint-fixtures.py, checked against the API by api/tests/test_joints_api.py)
const answered = (name: string) => (JSON.parse(readFileSync(`tests/fixtures/joint/${name}.json`, "utf8")) as { report: JointReport }).report;

test("every adhesive's forces at the steps' boundaries and each step's load are shown, a column for each, in the engine's numbers (amendment 5)", () => {
  const one = answered("example-answer");
  const forces = forcesTable(one, "load")!;
  assert.deepEqual(forces.head, ["From the start (mm)", "Boundary", "left laminate (N/mm)", "right laminate (N/mm)"]);
  assert.equal(forces.caption, "Each adherend's force per unit width at the steps' boundaries, under the load stated.");
  const boundaries = one.adhesives[0].at_load!.boundaries;
  assert.deepEqual(forces.rows, boundaries.map((b, k) => [shown(b.x), boundaryName(k, 4), shown(b.load_in_force), shown(b.load_out_force)]));
  assert.deepEqual(forces.rows.map((r) => r[1]), ["Start of step 1", "Between steps 1 and 2", "Between steps 2 and 3", "Between steps 3 and 4", "End of step 4"]);
  assert.equal(forcesTable(answered("example-limit"), "limit")!.caption, "Each adherend's force per unit width at the steps' boundaries, at film adhesive's elastic limit load.");
  assert.equal(forcesTable(answered("example-limit"), "load"), null, "no load stated: nothing to show under it");

  const two = answered("example-two-adhesives");
  const both = forcesTable(two, "limit")!;
  // several adhesives: each adherend heads a group, an adhesive's column under it, so the table stays narrow
  assert.deepEqual(both.head, ["From the start (mm)", "Boundary", "film adhesive", "paste adhesive", "film adhesive", "paste adhesive"]);
  assert.deepEqual(both.groups, [{ label: "left laminate (N/mm)", span: 2 }, { label: "right laminate (N/mm)", span: 2 }]);
  assert.equal(forces.groups, undefined, "one adhesive: one row of heads");
  assert.equal(both.caption, "Each adherend's force per unit width at the steps' boundaries, each adhesive at its own elastic limit load.");
  both.rows.forEach((row, k) => assert.deepEqual(row.slice(2), [...two.adhesives.map((a) => shown(a.at_limit!.boundaries[k].load_in_force)),
    ...two.adhesives.map((a) => shown(a.at_limit!.boundaries[k].load_out_force))]));
  assert.equal(forcesTable(two, "load")!.caption, "Each adherend's force per unit width at the steps' boundaries, under the load stated, with each adhesive.");

  const loads = stepLoadsTable(two, "load")!;
  assert.deepEqual(loads.head, ["Step", "film adhesive (N/mm)", "paste adhesive (N/mm)"]);
  assert.equal(loads.caption, "The load each step passes from left laminate to right laminate, per unit width, under the load stated, with each adhesive.");
  assert.deepEqual(loads.rows, [0, 1, 2, 3].map((k) => [String(k + 1), ...two.adhesives.map((a) => shown(a.at_load!.step_loads![k].load))]));
  assert.deepEqual(stepLoadsTable(one, "load")!.head, ["Step", "Load passed (N/mm)"]);
  // an answer that does not report the steps' loads shows no table for them
  const older = { ...one, adhesives: one.adhesives.map((a) => ({ ...a, at_load: { ...a.at_load!, step_loads: undefined } })) };
  assert.equal(stepLoadsTable(older, "load"), null);
  // an adherend with no name is named by its role
  const unnamed = { ...one, adherends: { load_in: null, load_out: null } };
  assert.match(stepLoadsTable(unnamed, "load")!.caption, /^The load each step passes from the load-in adherend to the load-out adherend,/);
});

test("what breaks first in a double lap is said of each of the two outside, with the whole joint's load", () => {
  const lap = answered("double-lap-breaks"), rows = adhesiveRows(lap.adhesives[0], lap);
  assert.equal(rows.at(-1)!.value, "1,500 N/mm"); // 250 MPa on the two of them, 3 mm each
  assert.match(jointHeadline(lap), /^The joint is expected to fail at 1,500 N\/mm: each of the outer plates breaks first, at the end of step 1/);
  assert.match(jointHeadline({ ...lap, adherends: { load_in: null, load_out: null } }), /: each outer adherend breaks first/);
});

test("the headline and the adhesive's line say the elastic limit and the load it fails at apart, under, between and past the two", () => {
  const ductile = answered("example-ductile"), yields = answered("example-yields"), past = answered("example-past-failure"), two = answered("example-two-ductile");
  assert.equal(jointHeadline(ductile), "The adhesive stays elastic at 250 N/mm: its elastic limit is 386.1 N/mm, and it fails at 909.3 N/mm");
  assert.equal(jointHeadline(yields), "The adhesive has yielded at 700 N/mm but does not fail in shear: its elastic limit is 386.1 N/mm, and it fails at 909.3 N/mm");
  assert.equal(jointHeadline(past), "The adhesive fails before 5,000 N/mm: it fails at 909.3 N/mm, and its elastic limit is 386.1 N/mm");
  assert.match(adhesiveLine(yields.adhesives[0], yields), /fails at 909\.3 N\/mm; yielded over 4\.001 of its 32 mm at the load stated$/);
  assert.match(adhesiveLine(past.adhesives[0], past), /^fails below the 5,000 N\/mm stated/);
  // the same answer as rows, for the band under the model (ADR-0227 amendment 2)
  assert.deepEqual(adhesiveRows(yields.adhesives[0], yields).map((r) => r.is), ["Largest shear, by hand", "Where", "Elastic limit", "Fails at", "Yielded over"]);
  assert.deepEqual(adhesiveRows(yields.adhesives[0], yields).slice(-3).map((r) => r.value), ["386.1 N/mm", "909.3 N/mm", "4.001 of 32 mm"]);
  assert.deepEqual(adhesiveRows(past.adhesives[0], past)[0], { is: "The load stated", value: "5,000 N/mm, past its failure" });
  const breaks = answered("example-breaks"); // with the adherends' strengths, what fails first is a row of its own (ADR-0184 amendment 28)
  assert.deepEqual(adhesiveRows(breaks.adhesives[0], breaks).slice(-2).map((r) => r.is), ["The adhesive fails at", "Expected to fail at"]);
  assert.equal(adhesiveRows(breaks.adhesives[0], breaks).at(-1)!.value, "450.4 N/mm");
  const both = answered("example-two-breaks"); // of several, each says what fails first with it
  assert.match(adhesiveRows(both.adhesives[1], both).at(-1)!.value, /N\/mm: .+ first$/);
  const film = { ...two.adhesives[0], at_load: null, past_failure: 950 }, paste = two.adhesives[1];
  assert.equal(jointHeadline({ ...two, adhesives: [film, { ...paste, at_load: { ...paste.at_load!, load: 950 } }] }), "film adhesive fails before 950 N/mm: it fails at 909.3 N/mm");
  const wide: JointReport = { ...ductile, width: 20, total: { unit: "N", load: 5000 }, adhesives: [{ ...ductile.adhesives[0], elastic_limit_total: 7722, failure_total: 18187 }] };
  assert.equal(jointTotals(wide), "On the 20 mm width: 5,000 N applied; the elastic limit is 7,722 N, and it fails at 18,187 N".replace("18,187", shown(18187)));
  assert.equal(notAStrength(ductile) === notAStrength(answered("example-answer")), false);
  assert.equal(forcesTable(ductile, "failure")!.caption.includes("at the load film adhesive fails at"), true);
});

test("a joint under a shear load, or two loads at once, names each load it is under and shows the shear beside the force", () => {
  const shear = answered("example-shear"), both = answered("example-both"), pulled = answered("example-answer");
  assert.equal(jointHeadline(shear), "The adhesive stays elastic at 120 N/mm of in-plane shear: its elastic limit is 137.3 N/mm of in-plane shear");
  assert.match(jointHeadline(both), /250 N\/mm along the joint with 120 N\/mm of in-plane shear.*229\.8 N\/mm along the joint with 110\.3 N\/mm of in-plane shear/);
  assert.match(forcesTable(shear, "load")!.caption, /^Each adherend's in-plane shear load per unit width/);
  assert.match(forcesTable(both, "load", "shear")!.caption, /^Each adherend's in-plane shear load per unit width/);
  assert.deepEqual(forcesTable(both, "load", "shear")!.rows[1].slice(-2), ["66.66", "53.34"]);
  assert.equal(forcesTable(pulled, "load", "shear"), null);
  assert.deepEqual(combinedLines(pulled.adhesives[0], pulled), [], "no in-plane shear moduli, nothing of the two together");
  // a shear load alone keeps the load's table; both emptied, the table goes
  const alone = withValue(withValue(EXAMPLE_JOINT, "applied.shear", 120), "applied.load", undefined);
  assert.deepEqual(alone.applied, { shear: 120 });
  assert.equal("applied" in withValue(alone, "applied.shear", undefined), false);
});

test("a share of the adherends' thickness goes with their transverse shear moduli, and an emptied range leaves the table", () => {
  const thick = ["load_in", "load_out"].reduce((joint, side) => withValue(joint, `adherends.${side}.transverse_shear_modulus`, 4000), EXAMPLE_JOINT);
  const shared = withValue(thick, "transverse.share", 0.25);
  assert.deepEqual(shared.transverse, { share: 0.25 });
  assert.equal("transverse" in withValue(shared, "transverse.share", undefined), false);
  const bare = ["load_in", "load_out"].reduce((joint, side) => withValue(joint, `adherends.${side}.transverse_shear_modulus`, undefined), shared);
  assert.equal("transverse" in bare, false, "a share of no shear is nothing to work");
  assert.equal("bondline" in withValue(withValue(EXAMPLE_JOINT, "bondline.from", 0.1), "bondline.from", undefined), false);
  const report = answered("example-transverse");
  assert.match(jointHeadline(report), /its elastic limit is 517\.8 N\/mm$/);
  assert.match(notAStrength(report), /without it the elastic limit is 386\.1 N\/mm/);
});

test("a temperature change needs both expansions, leaves the table when it is emptied, and is said with each way's own limit", () => {
  const cooled = withValue(withValue(EXAMPLE_JOINT, "temperature.cure", 120), "temperature.service", -20);
  assert.deepEqual(cooled.temperature, { cure: 120, service: -20 });
  assert.equal("temperature" in withValue(withValue(cooled, "temperature.cure", undefined), "temperature.service", undefined), false);
  assert.deepEqual([degreesOf("mm-MPa"), degreesOf("SI"), degreesOf("US"), degreesOf("psi")], ["°C", "°C", "°F", "°F"]);
  const report = answered("example-cooled"), alone = answered("example-cooled-alone"), past = answered("example-cooled-past");
  assert.equal(jointHeadline(report), "After the temperature change, the adhesive stays elastic at 250 N/mm: its elastic limit is 345.1 N/mm");
  assert.match(adhesiveLine(report.adhesives[0], report), /elastic limit 345\.1 N\/mm in tension and 172 N\/mm in compression$/);
  // with no load stated the state is the change's own, never a load of nothing that is judged
  assert.equal(loadStated(alone), undefined);
  assert.equal(jointHeadline(alone), "After the temperature change, the adhesive's elastic limit is 345.1 N/mm in tension and 172 N/mm in compression, and it fails at 693.8 N/mm in tension and 523.6 N/mm in compression");
  assert.equal(jointHeadline(past), "The temperature change alone takes the adhesive past its elastic limit: 50.23 MPa with no load");
  assert.match(adhesiveLine(past.adhesives[0], past), /past its elastic limit from the temperature change alone$/);
  // the two stresses add with their signs, at each end of the bond
  const lines = temperatureLines(report.adhesives[0], report);
  assert.equal(lines[0], "The cooling of 140 °C, from 120 to −20 °C, puts 11.72 MPa in the adhesive with no load, at the end of step 4 (32 mm).");
  assert.equal(lines[2], "At the end of step 4 (32 mm): −11.72 MPa from the change and +33.84 MPa from the load, +22.13 MPa together.");
  assert.match(lines[3], /without the change it is 258\.5 N\/mm either way/);
  assert.match(temperatureLines(past.adhesives[0], past).at(-1)!, /no limit and no load it fails at/);
  const table = temperatureTable(report.adhesives[0], 0, report)!;
  assert.deepEqual([table.head.length, table.rows.length, table.rows[4].slice(2)], [5, 5, ["−11.72", "33.84", "22.13"]]);
  assert.equal(temperatureTable(alone.adhesives[0], 0, alone)!.head.length, 3);
  assert.match(notAStrength(report), /The stress from the temperature change is in every limit here\.$/);
  // a joint with no temperature change is worded as before
  const plain = answered("example-answer");
  assert.deepEqual([temperatureLines(plain.adhesives[0], plain), waysSaid(plain.adhesives[0], plain, "limit"), temperatureTable(plain.adhesives[0], 0, plain)], [[], null, null]);
});
