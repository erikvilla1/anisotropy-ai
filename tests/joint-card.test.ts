import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { besideOf, cardMethod, cardWords, cardAnswers, workedOut, checkNeeds, formSaid, jointFigures, jointWorked, jointWorking, peaksAtEnd, stillWorked, valueRows, withFactorSaid } from "../lib/joint-card";
import { jointAnswer } from "../lib/joint-chat";
import { EMPTY_JOINT, FACTOR_NOT_COUNTED, jointEmpty, jointSent, type JointAnswer, type JointCheck, type JointTable } from "../lib/joint";
import { shown } from "../lib/repair";

// A bonded joint's answer in its conversation (ADR-0184 amendment 31): every number of the card is the engine's, read from the answers the
// API gave (tests/fixtures/joint and tests/fixtures/planner/joint-talk.json).
const read = (path: string) => JSON.parse(readFileSync(`tests/fixtures/${path}.json`, "utf8"));
const TALK = read("planner/joint-talk"), EXAMPLE = read("joint/example-answer") as JointAnswer, US = read("planner/joint-approve");
const answerOf = (turn: { approved: { joint: JointTable; report: JointAnswer["report"] } }) => ({ joint: turn.approved.joint, report: turn.approved.report, engine_version: "1" });
const LAP = answerOf(TALK.stated);

test("an answer to the largest stress leads with it, says once where it is, and whether the adhesive stays elastic", () => {
  const peak = LAP.report.adhesives[0].at_load!.peak_shear.value, limit = LAP.report.adhesives[0].bent!.elastic_limit_load!; // this lap bends (ADR-0184 amendment 47)
  const words = cardWords(jointAnswer("peak", LAP.report, "what is the largest shear stress?"), LAP.report, true);
  assert.equal(words.lead, `The largest shear stress is ${shown(Math.abs(peak))} MPa, at both ends of the overlap`);
  assert.equal(words.second, `The adhesive is past its elastic limit at 300 N/mm: the limit is ${shown(limit)} N/mm.`);
  assert.equal(words.rest.length, 2, "the load is said above");
  assert.equal(words.rest.filter((line) => /^Not checked: .*\bpeel\b/.test(line)).length, 1, "and that its peel is not checked, once"); // amendment 57
  assert.match(words.rest[0], /^This is of the bond held flat\. A single lap bends as it is pulled, and with that the largest shear stress is /);
  // where one end is worked harder, that end is named
  const uneven = structuredClone(LAP.report);
  for (const s of uneven.adhesives[0].at_load!.stations) if (s.x === 0) s.shear *= 0.5;
  assert.match(cardWords(jointAnswer("peak", uneven, "?"), uneven, true).lead, /at the (start|end) of step 1/);
});

test("the working under an answer is the solver's own numbers, in the joint's units, and none is shown where the answer gives none", () => {
  const step = LAP.report.adhesives[0].at_load!.step_loads![0], work = jointWorking(LAP.report, "load")!;
  assert.equal(work.rows.length, 1);
  assert.ok(work.rows[0].includes(shown(step.average_shear!)) && work.rows[0].includes(shown(step.transfer_length!)), work.rows[0].join(" | "));
  const inches = jointWorking(US.report, "load")!;
  assert.equal(inches.rows.length, US.joint.steps.length);
  assert.match(inches.head.join(" "), /in/);
  assert.equal(jointWorking(read("joint/example-both").report, "load"), null, "two loads at once have two of each");
  const older = structuredClone(LAP.report);
  delete older.adhesives[0].at_load!.step_loads![0].average_shear;
  assert.equal(jointWorking(older, "load"), null);
});

test("an answer is kept with what it was worked with, smaller and the same to six figures, and is old once a value changes", () => {
  const kept = jointWorked(EXAMPLE);
  assert.ok(JSON.stringify(kept).length < JSON.stringify(EXAMPLE).length);
  const [first, last] = [EXAMPLE.report.adhesives[0].at_load!, kept.report.adhesives[0].at_load!];
  assert.deepEqual(last.peak_shear, first.peak_shear);
  last.curve.forEach((c, k) => assert.ok(Math.abs(c.shear - first.curve[k].shear) <= 1e-5 * Math.abs(first.curve[k].shear)));
  assert.ok(stillWorked(kept, EXAMPLE.joint));
  assert.ok(!stillWorked(kept, { ...EXAMPLE.joint, applied: { load: 251 } }));
});

test("the question decides the figures, and a page that reads it says which form it takes", () => {
  assert.deepEqual(jointFigures("peak", "number", LAP.report), ["sketch", "shear"]);
  assert.ok(jointFigures("peak", "explanation", LAP.report).includes("forces"));
  assert.equal(formSaid("why is it highest at the ends?"), "explanation");
  assert.equal(formSaid("plot the shear along the bond"), "curve");
  assert.equal(formSaid("what is the largest shear stress?"), "number");
  assert.ok(peaksAtEnd(LAP));
});

test("every value stated is listed with its unit and none that was not; nothing stated is nothing sent", () => {
  const rows = valueRows(LAP.joint);
  assert.deepEqual(rows.find((r) => r.is === "Adhesive: thickness")?.value, "0.2 mm");
  assert.ok(rows.every((r) => !/undefined|NaN/.test(r.is + r.value)));
  assert.deepEqual(valueRows(EMPTY_JOINT), []);
  // an adherend stated by its plies and one with a strength of its own (amendments 28 and 29): each value is among them
  const plied = valueRows({ ...LAP.joint, check: { criterion: "tsai_hill" }, adherends: { load_in: { modulus: 70000, tension_strength: 320 },
    load_out: { name: "patch", layup: "[0/90]s", ply_thickness: 0.25, E1: 140000, nu12: 0.3, F6: 80, plies_dropped_at: "bond" } } });
  const row = (is: string) => plied.find((r) => r.is === is)?.value;
  assert.deepEqual(["Patch: layup", "Patch: ply thickness", "Patch: ply E1", "Patch: ply nu12", "Patch: ply F6", "Patch: its plies end", "Plies checked by"].map(row),
    ["[0/90]s", "0.25 mm", "140,000 MPa", "0.3", "80 MPa", "next to the bond", "Tsai-Hill"]);
  assert.equal(row("The part the load comes in through: strength in tension"), "320 MPa");
  assert.ok(jointEmpty(EMPTY_JOINT) && !jointEmpty(LAP.joint));
  assert.deepEqual(jointSent(EMPTY_JOINT), {});
});

test("a check by a 3D model asks for what the joint does not state, and draws the two answers it was given", () => {
  assert.equal(checkNeeds(LAP.joint), "The 3D model also needs the joint's width and the Poisson's ratio of each part and of the adhesive. What are they?");
  assert.doesNotMatch(checkNeeds({ ...LAP.joint, applied: { load: 300, width: 25 } }), /width/);
  assert.match(checkNeeds({ ...LAP.joint, adhesives: [{}, {}] }), /which adhesive/);
  const check = read("joint/held-check") as JointCheck, both = besideOf(check)!;
  assert.deepEqual(both.hand.map((p) => p.y), check.report.beside!.places.map((p) => p.hand));
  assert.equal(both.solid.length, check.report.solid!.along.length);
});

test("a double lap stated whole is answered with its whole loads, says its middle part, and draws its check against the hand answer's own curve", () => {
  const whole = read("joint/double-lap") as JointAnswer, state = whole.report.adhesives[0].at_load!;
  const words = cardWords(jointAnswer("peak", whole.report, "what is the peak shear in the bond, and does it yield?"), whole.report, true);
  assert.equal(words.lead, `The largest shear stress is ${shown(state.peak_shear.value)} MPa, at both ends of the overlap`);
  assert.equal(words.second, `The adhesive stays elastic at 600 N/mm: its elastic limit is ${shown(whole.report.adhesives[0].elastic_limit_load!)} N/mm.`);
  assert.equal(whole.report.load_each, 300);
  assert.match(cardMethod(whole.report), /loads of the whole double lap/);
  assert.doesNotMatch(cardMethod(LAP.report), /double lap/);
  assert.deepEqual(valueRows(whole.joint).find((r) => r.is === "Double lap, in the middle")?.value, "inner plate");
  assert.ok(jointWorking(whole.report, "load")!.lines.some((line) => line.includes("each of its two bonds")));
  const check = read("joint/double-check") as JointCheck, own = besideOf(check, whole.report)!, few = besideOf(check)!;
  assert.equal(own.hand.length, state.curve.length);
  assert.ok(own.hand.length > few.hand.length, "drawn through its own curve, not through the few places set side by side");
  const other = structuredClone(whole.report);
  other.adhesives[0].at_load!.load = 500;
  assert.deepEqual(besideOf(check, other)!.hand, few.hand, "an answer at another load is not drawn beside this check");
});

test("a doubler on a skin that is not cut is answered with what its bond passes, in the numbers its public report prints", () => {
  // NASA CR-112238, worked example 2: 900 lb/in through the bond as the skin breaks, and 3842 as the most the bond passes
  const one = read("joint/doubler") as JointAnswer, two = read("joint/doubler-two") as JointAnswer;
  const breaks = jointAnswer("breaks", one.report, "What is the largest load the bond has to pass into the doubler when the skin reaches 75 ksi?");
  assert.equal(breaks.heading, "900 lb/in into the doubler, when the skin breaks");
  assert.ok(!breaks.lines.some((line) => line.startsWith("Not compared")), "a strength the question names is no load");
  const fails = jointAnswer("failure", one.report, "What load per inch can the bond pass before the adhesive fails?");
  assert.equal(fails.heading, "3,842 lb/in, the most the bond can pass into the doubler");
  assert.equal(fails.lines[0], "9,605 lb/in, the load the adhesive fails at.");
  assert.ok(jointAnswer("steps", one.report, "how much load goes into it?").heading.startsWith("400 lb/in into the doubler"));
  const peak = jointAnswer("peak", one.report, "where is it highest?");
  assert.match(cardWords(peak, one.report, true).lead, /at both ends of the bond$/);
  assert.ok(peak.lines.some((line) => line.includes("the bond passes 400 lb/in into the doubler")));
  assert.ok(jointAnswer("whole", two.report).lines.some((line) => line.includes("571.4 lb/in into the two doublers together")));
  const work = jointWorking(one.report, "load")!;
  assert.match(work.lines[0], /both ends of the doubler are free, and the skin carries the whole load at each/);
  assert.equal(work.rows[0][1], "0.1");
  assert.ok(valueRows(one.joint).some((row) => row.is === "The part that runs on under the doubler" && row.value === "skin"));
  assert.ok(valueRows(one.joint).some((row) => row.is === "Doubler: length" && row.value === "3 in"));
});

test("a card says a line once over all its answers, and the sizes worked out of the message", () => {
  const report = LAP.report, twice = cardAnswers([jointAnswer("peak", report, "what is the peak?"), jointAnswer("limit", report, "what is the margin of safety?"), jointAnswer("limit", report, "and the limit?")], report);
  const lines = twice.flatMap((a) => [...(a.second ? [a.second] : []), ...a.rest]);
  assert.equal(new Set(lines).size, lines.length);
  assert.ok(lines.some((l) => /^The margin of safety against the elastic limit is [-−]?[\d.]+\.$/.test(l)));
  assert.deepEqual(workedOut(["State the joint: 30 mm long. Worked out from your message: 2 × 15 mm = 30 mm; 3 × 1 mm = 3 mm", "no working"]), ["From your message: 2 × 15 mm = 30 mm; 3 × 1 mm = 3 mm."]);
  assert.deepEqual(workedOut(["State the joint: 30 mm long"]), []);
});

test("a ply from the library is listed by its name, its data set and the values the engine reads of it, in the joint's units (ADR-0184 amendment 49)", () => {
  const listed = (row: object, units?: JointTable["units"]) => { const rows = valueRows({ ...LAP.joint, ...(units ? { units } : {}), adherends: { ...LAP.joint.adherends, load_in: { layup: "[0/45/-45/90]2s", ply_thickness: 0.183, ...row } } });
    return (is: string) => rows.find((r) => r.is === `The part the load comes in through: ${is}`)?.value; };
  const as4 = listed({ library: "as4-3501", dataset: "daniel-ishai-2006-as4-3501-v2" });
  assert.deepEqual(["ply", "ply thickness", "ply E1", "ply nu12", "ply F1t", "ply F1c", "ply F2t", "ply F2c", "ply F6"].map(as4),
    ["AS4 / 3501-6, Daniel & Ishai 2006 · typical values, from the material library", "0.183 mm", "147,000 MPa", "0.27", "2,280 MPa", "1,725 MPa", "57 MPa", "228 MPa", "76 MPa"]);
  assert.equal(as4("material"), undefined); // the ply says it
  assert.equal(listed({ library: "as4-3501" })("ply"), as4("ply")); // no data set named: the material's primary one, as the engine takes it
  assert.equal(listed({ library: "as4-3501" }, "US")("ply F1t"), "330.686 ksi");
  assert.notEqual(listed({ library: "im7-8552" })("ply F1t"), as4("ply F1t"));
  assert.equal(listed({ library: "one-we-do-not-hold" })("ply"), "one-we-do-not-hold, from the material library");
});

test("every bonded card says once, before the rest, that a factor of safety in the message may not be counted, whatever was asked and whether the load holds or not", () => {
  const asks = ["peak", "limit", "failure", "breaks", "whole"] as const;
  for (const asked of [...asks.map((a) => [a]), ["limit", "failure"], ["peak", "limit"]] as (typeof asks)[number][][]) for (const question of ["Will the bond hold?", "What is the margin of safety with a factor of safety of 1.5?", "What is the largest load it can carry with a factor of safety of 2?", ""]) {
    const cards = withFactorSaid(cardAnswers(asked.map((a) => jointAnswer(a, LAP.report, question)), LAP.report)), lines = cards.flatMap((c) => [c.lead, c.second, ...c.rest]);
    assert.equal(lines.filter((line) => line === FACTOR_NOT_COUNTED).length, 1, `${asked} ${question}`);
    assert.equal(cards[0].rest[0], FACTOR_NOT_COUNTED);
  }
  const twice = withFactorSaid(withFactorSaid(cardAnswers([jointAnswer("limit", LAP.report, "Will the bond hold?")], LAP.report)));
  assert.equal(twice[0].rest.filter((line) => line === FACTOR_NOT_COUNTED).length, 1);
});
