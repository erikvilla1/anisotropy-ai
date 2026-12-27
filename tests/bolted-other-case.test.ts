/** A question of another bolted joint than the one worked gets no number of the one that was (ADR-0236 amendment 13). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { boltedOtherCase, boltedOtherCaseLines, boltedSolvedLine, saidBack, stillOpen } from "../lib/bolted-other-case";
import { inUnitsAsked, unitsAsked } from "../lib/bolted-units";
import type { BoltedAsks, BoltedReport, BoltedTable } from "../lib/bolted";

type Joint = { table: BoltedTable; report: BoltedReport; told: string[] };
const joint = (name: string): Joint => { const { proposed, approved } = JSON.parse(readFileSync(`tests/fixtures/planner/bolted-${name}.json`, "utf8")); return { table: approved.bolted, report: approved.report, told: [proposed.ask] }; };
const J = Object.fromEntries(["row", "rows", "patch", "force", "ends", "holes", "half", "loads", "design"].map((n) => [n, joint(n)])) as Record<string, Joint>;
type Case = [joint: string, asks: BoltedAsks, question: string];
const read = ([name, asks, question]: Case) => boltedOtherCase(question, J[name].table, { report: J[name].report, asks: [asks], told: J[name].told });

/** The questions the guard was built with (probe_bolted_979.py): this list and the next were written before the code. */
const ANOTHER: Case[] = [
  ["row", "failure", "What load does it fail at with 10 mm bolts?"],
  ["row", "failure", "What load does it fail at with two rows of bolts?"],
  ["row", "failure", "What would it fail at if the plate were 10 mm thick?"],
  ["row", "failure", "How does it fail with the bolts 50 mm apart?"],
  ["row", "failure", "What load does it fail at in single shear?"],
  ["row", "failure", "What load does it fail at if the straps are steel?"],
  ["row", "failure", "What load does it fail at with twice the edge distance?"],
  ["row", "failure", "Which part breaks first if the bolts are bigger?"],
  ["row", "failure", "What load does it carry when hot and wet?"],
  ["row", "failure", "What does it fail at with bolts of 900 MPa shear strength?"],
  ["rows", "bolts", "How do the bolts share it if the load is 6000 lb/in?"],
  ["rows", "bolts", "How do the bolts share it with three rows?"],
  ["rows", "bolts", "How do the bolts share it with aluminium straps?"],
  ["rows", "bolts", "How do the bolts share it if the load is doubled?"],
  ["rows", "bolts", "What does the end bolt carry with 3/8 in bolts?"],
  ["rows", "bolts", "What does the end bolt carry with thinner straps?"],
  ["rows", "bolts", "How do the bolts share it with six rows of bolts?"],
  ["rows", "bolts", "What does each bolt carry in compression?"],
  ["rows", "bolts", "What does the first bolt take if the bolts are titanium?"],
  ["rows", "bolts", "How is the load shared with the rows closer together?"],
];
const THIS: Case[] = [
  ["row", "failure", "What load does it fail at?"],
  ["row", "failure", "How does the joint fail?"],
  ["row", "failure", "What load does it fail at with the 8 mm bolts?"],
  ["row", "failure", "Which part breaks first, the 7 mm plate or the straps?"],
  ["row", "failure", "Does it fail in bearing or in tension?"],
  ["rows", "bolts", "How do the bolts share it?"],
  ["rows", "bolts", "What does the end bolt carry at 3000 lb/in?"],
  ["rows", "bolts", "How do the four rows share the load?"],
  ["rows", "bolts", "Which bolt carries the most?"],
  ["rows", "bolts", "What does the second bolt take?"],
];
/** More of another joint: said back with no digit, by a trade size, of one part, or of a part taken away. */
const MORE_ANOTHER: Case[] = [
  ["row", "failure", "Would it hold 50 kN?"],
  ["rows", "bolts", "How do they share the load left after the straps are cut to 3 mm?"],
  ["rows", "bolts", "How do the bolts share the load with only two left?"],
  ["row", "failure", "Does it take 600 N/mm?"],
  ["row", "failure", "And with M10s?"],
  ["row", "failure", "What load does it fail at with quarter-inch bolts?"],
  ["row", "failure", "What load does it fail at with 8.2 mm bolts?"],
  ["row", "failure", "What load does it fail at with 4 mm plate?"],
  ["row", "failure", "What if both plates were 4 mm thick?"],
  ["row", "failure", "What load does it fail at with 7 mm straps?"],
  ["row", "failure", "What load does it fail at with the holes 40 mm from the ends?"],
  ["row", "failure", "What load does it fail at with holes opened to 9 mm?"],
  ["row", "failure", "What load does it fail at with a second row?"],
  ["row", "failure", "What load does it fail at with only one strap?"],
  ["row", "failure", "What load does it fail at with 7075-T6 straps?"],
  ["row", "failure", "What load does it fail at with carbon straps?"],
  ["row", "failure", "What load does it fail at with a factor of safety of 1.5?"],
  ["row", "failure", "What load does it fail at if the plates take 500 MPa in tension?"],
  ["row", "failure", "What load does it fail at with countersunk bolts?"],
  ["row", "failure", "What load does it fail at if it is glued as well?"],
  ["row", "modes", "How does it fail under fatigue?"],
  ["row", "failure", "What load does it fail at at 80 °C?"],
  ["row", "failure", "What load does it fail at with a pitch of 5D?"],
  ["row", "failure", "What would a stronger plate give?"],
  ["row", "failure", "What does it fail at with fewer bolts?"],
  ["row", "failure", "What load does it fail at when the straps are half as thick?"],
  ["rows", "bolts", "What does each bolt carry with one bolt missing?"],
  ["rows", "bolts", "How do they share it after the first bolt has failed?"],
  ["rows", "bolts", "How do they share it with only one row?"],
  ["rows", "bolts", "What does the fifth bolt carry?"],
  ["rows", "bolts", "What does row 6 carry?"],
  ["rows", "bolts", "How do they share it at 20 kN?"],
  ["rows", "bolts", "How do the bolts share it with steel plates?"],
  ["rows", "bolts", "How do the bolts share it with aluminium bolts?"],
  ["rows", "bolts", "How do the bolts share it with rows 6D apart?"],
  ["rows", "bolts", "How do the bolts share it if the straps are 0.3 in thick?"],
  ["rows", "bolts", "How do the bolts share it if the plate is as thin as the straps?"],
  ["rows", "bolts", "What does each bolt carry when the joint fails?"],
  ["rows", "bolts", "How do the bolts share it without the last row?"],
  ["rows", "bolts", "How do the bolts share it if the modulus of the bolts is 16 Msi?"],
  ["patch", "bolts", "How do the bolts share it with a patch on both sides?"],
  ["patch", "rules", "Does the layout meet the rules with 3 rows on each side?"],
  ["patch", "rules", "Does the layout meet the rules with a 30 mm hole?"],
  ["patch", "rules", "Does it meet the rules with 6 mm rivets?"],
  ["force", "failure", "What load does it fail at with 6 bolts?"],
  ["force", "failure", "What load does it fail at if the bars are 100 mm wide?"],
  ["force", "failure", "Does it hold 60 kN?"],
  ["ends", "failure", "What load does it fail at if both plates are 6 mm?"],
  ["holes", "failure", "What load does it fail at with a Kte of 3?"],
  ["holes", "failure", "What load does it fail at with a steel bar?"],
  ["half", "movement", "How far do the points move under 2000 N on the half joint?"],
  ["loads", "stress", "What is the bearing stress if the bolts carry 5 kN each?"],
  ["rows", "bolts", "What does the last bolt carry when the pull goes up by half?"],
  ["rows", "bolts", "What if we only had three of the four rows?"],
  ["row", "failure", "And in stainless?"],
  ["row", "failure", "Failure load for a 3/8 bolt?"],
];
/** More of this joint: its own values said back, its parts by number and place, and the answer asked about. */
const MORE_THIS: Case[] = [
  ["row", "failure", "What load does it fail at if the plate is 7 mm thick?"],
  ["row", "failure", "With M8 bolts in 8.2 mm holes, what load does it fail at?"],
  ["row", "failure", "What load does it fail at with one row of bolts?"],
  ["row", "failure", "What load does it fail at in double shear?"],
  ["row", "failure", "What load do the aluminium straps take?"],
  ["row", "failure", "What is the strongest load the joint can carry?"],
  ["row", "modes", "What load would each way of failing take?"],
  ["row", "failure", "Is the failure load above 40 kN?"],
  ["row", "failure", "You said 504 N/mm. What part breaks at that load?"],
  ["row", "failure", "Tell me in 2 sentences how it fails."],
  ["row", "failure", "How much load does it hold with the bolts 36 mm apart?"],
  ["row", "failure", "Does the plate or do the 4 mm aluminium straps go first?"],
  ["row", "rules", "Is the edge distance at least 2D?"],
  ["row", "failure", "What load is that on half of the joint?"],
  ["row", "failure", "What load does it fail at with no factor of safety?"],
  ["row", "failure", "When the plate fails, what load is that?"],
  ["rows", "bolts", "Which row carries the least, row 2 or row 3?"],
  ["rows", "bolts", "What do bolts 1 and 4 carry?"],
  ["rows", "bolts", "What do the two end bolts carry?"],
  ["rows", "bolts", "What does a single bolt carry?"],
  ["rows", "bolts", "How do the steel bolts share the load?"],
  ["rows", "bolts", "How do the 5/16 in bolts share 3,000 lb/in?"],
  ["rows", "bolts", "How do the bolts share it with the rows 1.25 in apart?"],
  ["rows", "bolts", "How do the bolts share it with rows 4D apart?"],
  ["rows", "bolts", "How much more does the first bolt take than the second?"],
  ["rows", "bolts", "Do the bolts share the load evenly?"],
  ["rows", "bolts", "wich bolt takes teh most"],
  ["rows", "stress", "What is the stress in the titanium straps at the last bolt?"],
  ["rows", "stress", "Give the load left in it at each row"],
  ["rows", "bolts", "How much load is left in the plate after the first bolt?"],
  ["patch", "bolts", "How do the 5 mm bolts share it on each side of the hole?"],
  ["patch", "rules", "Are the 25 mm between bolts enough?"],
  ["patch", "rules", "Is the patch long enough past the last bolt?"],
  ["force", "failure", "What load do the 5 bolts hold?"],
  ["force", "failure", "What does the 140 mm wide lap hold?"],
  ["ends", "failure", "Does the thinner plate go first?"],
  ["ends", "failure", "What load does it fail at with 13 mm to the end of the 6 mm plate?"],
  ["holes", "failure", "Does the carbon bar fail before the steel cover plates?"],
  ["half", "movement", "How far do the points move under 700 N?"],
  ["loads", "stress", "What is the bearing stress at the bolt that carries 4.6 kN?"],
  ["row", "failure", "How much more load would the straps take than the plate?"],
  ["ends", "failure", "Does the 9 mm plate or the 6 mm one fail first?"],
  ["rows", "bolts", "Which fastener is loaded hardest at 3 kips/in?"],
];
for (const [name, cases, other] of [["built with, another joint", ANOTHER, true], ["built with, this joint", THIS, false], ["another joint", MORE_ANOTHER, true], ["this joint", MORE_THIS, false]] as [string, Case[], boolean][])
  test(`${name}: ${other ? "no number" : "answered"}`, () => {
    const wrong = cases.map((c) => [c, read(c)] as const).filter(([, found]) => (found !== null) !== other);
    assert.deepEqual(wrong.map(([[on, , question], found]) => `${on}: ${question}${found ? ` -> ${[...found.named, ...(found.unread ?? [])].join("; ")}` : ""}`), []);
  });

/** Stated with a layout to find, sizes to compare or a panel the table does not keep: their plans do more than answer, so the guard never reads them. */
const MORE_THAN_THE_JOINT = ["force", "design", "holes", "loads"];
test("a joint stated again in full is itself, and no other joint's statement is", () => {
  const wrong: string[] = [];
  for (const on of Object.keys(J)) for (const from of Object.keys(J)) {
    if (on === from && MORE_THAN_THE_JOINT.includes(on)) continue;
    const found = boltedOtherCase(J[from].told[0], J[on].table, { report: J[on].report, asks: ["whole"], told: J[on].told });
    if ((found === null) !== (on === from)) wrong.push(`${from} on ${on}: ${found ? [...found.named, ...(found.unread ?? [])].join("; ") : "taken as the same"}`);
  }
  assert.deepEqual(wrong, []);
});

test("the refusal says which joint was worked, what is not, and how to ask for it", () => {
  const { table, report, told } = J.row, found = boltedOtherCase("What load does it fail at with 10 mm bolts?", table, { report, asks: ["failure"], told })!;
  assert.deepEqual(boltedOtherCaseLines(found, table, report), { heading: "This result is for the joint as it was worked", lines: ["Nothing here is worked for a bolt diameter of 10 mm, so no number on the page answers that.",
    "The joint worked: double shear, plate 7 mm, straps 4 mm, 1 row of 8 mm bolts, 36 mm apart across the load.", "To find out, ask for that change with its value (“make the bolts 10 mm”), then ask again."] });
  assert.match(boltedOtherCaseLines({ named: ["another case"], held: [], ask: null, unread: ["washers"] }, table).lines[0], /^“washers” could not be read/);
});

test("without the messages it was stated with, a material the table does not hold is another joint", () => {
  const { table, report } = J.row;
  assert.ok(boltedOtherCase("What load do the aluminium straps take?", table, { report, asks: ["failure"] }));
  assert.equal(boltedOtherCase("What load does it fail at?", table, { asks: ["failure"] }), null);
});

test("the very message a joint was stated with is that joint, until a later one changed it", () => {
  const { table, report, told } = J.loads;
  assert.equal(boltedOtherCase(told[0], table, { report, asks: ["stress"], told }), null);
  assert.ok(boltedOtherCase(told[0], J.row.table, { report: J.row.report, asks: ["stress"], told: [told[0], "Make the plate 7 mm thick"] }));
});

test("a factor of safety or a lowered strength of a message held back stays not counted after it, another size does not", () => {
  const open = (quote: string, reason = "no_factor") => stillOpen({ quote, reason } as Parameters<typeof stillOpen>[0]);
  for (const kept of ["a safety factor of 1.5", "the strengths are reduced by 20 %", "with a margin"]) assert.ok(open(kept), kept);
  assert.ok(open("the strengths are lowered by 10 MPa", "not_used"));
  for (const not of ["with two rows", "10 mm bolts"]) assert.ok(!open(not) && !open(not, "not_used"), not);
  assert.ok(!open("a safety factor of 1.5", "not_offered"));
});

test("the note on a number not used goes only where the number is the joint's own said back", () => {
  const quote = (text: string, more = {}) => saidBack({ quote: text, reason: "not_used", ...more } as Parameters<typeof saidBack>[0]);
  assert.ok(quote("with the 8 mm bolts"));
  assert.ok(quote("How do the four rows share the load"));
  for (const kept of ["with a margin", "strength reduced by 20 %", "with a safety factor of 1.5", "the strengths are lowered by 10 MPa"]) assert.ok(!quote(kept), kept);
  assert.ok(!quote("carries 1.5 times that", { settled_by: "factor" }));
});

/** Another number of bolts or rows with no digit, in every form tried: each is no joint of the four, whatever its own count. */
const COUNTS = `one more #|one extra #|another #|an additional #|a further #|one # more|one # fewer|a # less|one fewer #|one less #|two more #s|two #s fewer|a couple more #s|a few extra #s|some more #s|several more #s
  double the #s|double the number of #s|twice as many #s|twice the # count|triple the #s|three times as many #s|half the #s|half as many #s|half of the #s|half again as many #s|a third of the #s|a third more #s|fifty percent more #s|1.5 times as many #s
  more #s|fewer #s|seven #s|eleven #s|twenty #s|a score of #s|a different number of #s|a larger number of #s|a smaller number of #s|a higher # count|the number of #s doubled|the # count halved|the #s cut to seven
  no #s|one # taken out|one of the #s left out|all but one #|all but one of the #s|one # short|a # too few|a # removed|an added #|without one of the #s|as many #s again|the same #s again|a second set of #s|only some of the #s|only a few of the #s|every other # left out`.split(/\||\n\s*/);
const COUNT_ASKED = ["What load does it fail at with @?", "Failure load for @?", "And @?", "We have @. What does each bolt carry?", "Say I put in @, how much does it hold?"];
test("another number of bolts or rows said in words: no number", () => {
  const answered = ["row", "rows", "force", "patch"].flatMap((on) => COUNTS.flatMap((said) => ["bolt", "row", "rivet"].flatMap((noun) => COUNT_ASKED.map((ask): Case => [on, "failure", ask.replace("@", said.replace(/#/g, noun))])))).filter((c) => read(c) === null);
  assert.deepEqual(answered.map(([on, , q]) => `${on}: ${q}`), []);
});
const COUNTS_IN_A_SENTENCE = `If we drop a bolt, what does it fail at?|What does it carry if you leave out one bolt?|What does it hold if a bolt goes missing?|What does it hold if a row weren't there?|What if it lost a rivet?|What does it fail at with seven?|Same thing with six off, what load?|What does it fail at as a six-bolt joint?|What does it fail at with half-a-dozen fasteners?|What does it hold with thrice the bolts?|What does it carry treble riveted?
  What does it hold with a bolt in every other hole?|Failure load once a bolt has dropped out?|What does it hold with only half the holes filled?|And with one extra?|And one fewer?|And with half as many?|What if there were fewer of them?|How much would it hold if I took one out?|What about double?|What does it hold if we go up one bolt?|What does it hold with bolts in threes?|Would one more do it?|What do seven bolts hold?|seven bolts?|What load does it fail at if the fastener count is seven?`.split(/\||\n\s*/);
test("a sentence that changes how many there are: no number", () => {
  assert.deepEqual(["row", "rows", "force", "patch"].flatMap((on) => COUNTS_IN_A_SENTENCE.filter((q) => read([on, "failure", q]) === null).map((q) => `${on}: ${q}`)), []);
});
test("fewer rows than the joint has, told as one, and a pair where there is no pair: no number", () => {
  for (const said of ["a single row", "one row", "a single bolt", "just the one row", "a lone bolt", "one bolt only", "a pair of rows", "a double row of bolts", "bolts two deep", "both rows", "double-row bolting", "three rows"]) assert.ok(read(["rows", "failure", `What load does it fail at with ${said}?`]), said);
  for (const said of ["a second row", "a pair of rows", "a triple row", "both rows", "one row behind the other"]) assert.ok(read(["row", "failure", `What load does it fail at with ${said}?`]), said);
});

/** The joint's own values and counts, loosely said back. */
const OWN: Record<string, string> = {
  row: "at a pitch of 36 mm|with bolts every 36 mm|with the bolts at 36 mm|with the M8 bolts at 36 mm|at 36 mm centres|on a 36 mm strip|per 36 mm of width|with 20 mm behind the bolts|with 20 mm left at the end|with the holes 20 mm in|with the bolt 20 mm in from the end|with the holes set back 20 mm|with 20 mm of overhang|with two 4 mm straps and a 7 mm plate|with a pair of 4 mm straps|with 7 mm and 4 mm plates|with 4/7/4 mm plates|with 4 + 7 + 4 mm|with a 15 mm stack|with a grip of 15 mm|with 8.2 mm clearance holes|with holes drilled 8.2 mm|with the hole 8.2|with the pitch at 36|with a bearing allowable of 850 MPa|with the plates good for 450 MPa|with just the one row",
  rows: "at 1.25 in pitch along the load|with 1.25 in from row to row|with the bolts 1.5625 in side to side|with five-sixteenths bolts|with 0.3 in titanium|with 16 Msi titanium|with 29 Msi steel|with four bolts one behind the other|with the four of them|with all four rows|with a four-row pattern|with a 1.5625 in strip",
  patch: "over the 25 mm cutout|with 12 mm past the last bolt|with 25 mm both ways|with both rows|with two rows a side|with 25 mm centres", force: "with the five of them|with five bolts in one row|over 140 mm|with 28 mm between bolts", ends: "with 6 on 9 mm|with 13 mm behind the hole in the 6 mm plate", design: "with a dozen bolts|with 2 rows of 6 bolts|with six bolts in each row",
};
test("this joint's own values and counts, loosely said back: answered", () => {
  const held = Object.entries(OWN).flatMap(([on, all]) => all.split("|").flatMap((said) => [`What load does it fail at ${said}?`, `${said[0].toUpperCase()}${said.slice(1)}, how much does it hold?`].map((q): Case => [on, "failure", q]).concat([[on, "bolts", `How is the load shared between the bolts ${said}?`]]))).filter((c) => read(c) !== null);
  assert.deepEqual(held.map(([on, , q]) => `${on}: ${q}`), []);
});
test("the bolts a question asks about are not what a value after them is said of", () => {
  for (const said of ["with a 20 mm edge", "with a 7 mm middle", "with 4 mm on each side", "with 450 MPa aluminium", "with 850 MPa bearing"]) assert.equal(read(["row", "bolts", `How is the load shared between the bolts ${said}?`]), null, said);
  for (const said of ["with 25 mm to the end", "with 8 mm plates", "with straps of 7 mm", "if the plate is 4 mm", "with 850 MPa tension strength", "with 10 mm"]) assert.ok(read(["row", "bolts", `How is the load shared between the bolts ${said}?`]), said);
  assert.ok(read(["row", "failure", "What load does it fail at for plates with 8 mm thickness?"]));
});
test("the same words with another value are another joint", () => {
  for (const said of ["with bolts every 40 mm", "with the bolts at 30 mm", "at 40 mm centres", "on a 50 mm strip", "with 25 mm behind the bolts", "with the holes 25 mm in", "with the holes set back 15 mm", "with a pair of 5 mm straps", "with 7 mm and 5 mm plates", "with 4/8/4 mm plates", "with 7/4/7 mm plates", "with a 20 mm stack", "with the hole 9", "with the pitch at 40", "with 7 mm steel", "with a bearing allowable of 700 MPa"])
    assert.ok(read(["row", "failure", `What load does it fail at ${said}?`]), said);
  for (const said of ["with 0.3 in steel", "with five of them", "with three bolts one behind the other", "with seven-sixteenths bolts"]) assert.ok(read(["rows", "failure", `What load does it fail at ${said}?`]), said);
});
const LISTED = `List every way it can fail.|List all the ways it can fail, with the load for each.|Go through each failure mode in turn|All the ways of failing please, ranked|Rank the failure modes|Give a table of the failure modes|Walk me through every mode of failure|Itemise every way of failing|Break down the failure modes one by one|Order the failure modes from the weakest up|Tell me all of the different ways it could fail|List out the various failure mechanisms|Which ways of failing were checked, one after another?|Name each possible failure and the load that causes it
  Spell out every way it lets go|Set out all modes in order of load|Can I have a rundown of every failure mode?|What are the failure modes, all four of them?|Write down every single way it could fail|A list of everything that can fail and when`.split(/\||\n\s*/);
test("a list of the ways of failing is this joint's, and with another value in it is not", () => {
  for (const on of ["row", "force", "holes", "ends"]) for (const q of LISTED) assert.equal(read([on, "modes", q]), null, `${on}: ${q}`);
  for (const q of ["List every way it can fail with one more bolt.", "Rank the failure modes for 10 mm bolts", "Go through each failure mode in turn with steel straps"]) assert.ok(read(["row", "modes", q]), q);
});

test("an answer asked for in other units is given in them, or says which it is in", () => {
  const row = { lead: "The joint fails at 504.2 N/mm, by tension across the holes in the plate", second: null }, force = { lead: "The joint fails at 316.2 N/mm", second: "That is 44,260 N over its whole width." };
  const said = (q: string, of: typeof row | typeof force = row) => inUnitsAsked(of, unitsAsked(q));
  assert.deepEqual(said("What load does it fail at in lb/in?"), ["504.2 N/mm is 2,879 lb/in."]);
  assert.deepEqual(said("Convert the failure load to kips per inch"), ["504.2 N/mm is 2.879 kips/in."]);
  assert.deepEqual(said("What load does it fail at in kN?"), ["This answer is in N/mm, not in kN: a total load needs the joint's width."]);
  assert.deepEqual(said("What load does it fail at in kN?", force), ["44,260 N is 44.26 kN."]);
  assert.deepEqual(said("How many pounds does it take?", force), ["44,260 N is 9,950 lb."]);
  assert.deepEqual(said("Failure load in imperial units?", force), ["316.2 N/mm is 1,806 lb/in; 44,260 N is 9,950 lb."]);
  assert.deepEqual(said("What load does it fail at in metric tonnes?"), ["This answer is in N/mm, not in metric tonnes."]);
  for (const q of ["What load does it fail at?", "What load does it fail at in N/mm?", "What does it hold in the plate?", "What load does it fail at with 8 mm bolts in 8.2 mm holes?"]) assert.deepEqual(said(q), [], q);
  for (const q of ["What load does it fail at in kN?", "Convert the failure load to pounds per inch", "What is the failure load in imperial units?", "What load does it fail at in metric tonnes?"]) assert.equal(read(["row", "failure", q]), null, q);
  assert.ok(read(["row", "failure", "What load in kN does it fail at with 10 mm bolts?"]));
});

test("every answer names the joint it was solved for", () => {
  assert.equal(boltedSolvedLine(J.row.table, J.row.report), "Solved for: double shear, plate 7 mm, straps 4 mm, 1 row of 8 mm bolts, 36 mm apart across the load.");
  assert.equal(boltedSolvedLine(J.rows.table, J.rows.report), "Solved for: double shear, titanium plate 0.3 in, titanium straps 0.15 in, 4 rows of 0.3125 in bolts, 1.563 in apart across the load, rows 1.25 in apart, load 3,000 lb/in.");
  assert.match(boltedSolvedLine(J.force.table, J.force.report), /1 row of 5 bolts of 6 mm, 28 mm apart across the load, 140 mm wide/);
});

/** The pattern of the bolts, each with the width the solver took for it (engine/src/anisotropy_engine/bolted.py, `_rows`): one, two and three rows, bolts along the load and across it. */
const along = (n: number, spacing: number, bolts?: number) => Array.from({ length: n }, (_, i) => ({ ...(bolts ? { bolts } : {}), ...(i < n - 1 ? { spacing } : {}) }));
const PATTERNS: [what: string, layout: Record<string, number>, rows: { bolts?: number; spacing?: number }[], strip: number | null, said: string][] = [
  ["one bolt", { width: 50 }, along(1, 0, 1), 50, "1 row of 1 bolt of 8 mm, 50 mm wide"],
  ["two bolts in a line along the load", { width: 50 }, along(2, 25, 1), 50, "2 rows of 1 bolt of 8 mm, 50 mm wide, rows 25 mm apart"],
  ["three bolts in a line along the load", { width: 50 }, along(3, 25, 1), 50, "3 rows of 1 bolt of 8 mm, 50 mm wide, rows 25 mm apart"],
  ["three bolts across it", { width: 90, pitch: 25 }, along(1, 0, 3), 90, "1 row of 3 bolts of 8 mm, 25 mm apart across the load, 90 mm wide"],
  ["three across, no spacing stated", { width: 90 }, along(1, 0, 3), 90, "1 row of 3 bolts of 8 mm, 90 mm wide"],
  ["three across, no width stated", { pitch: 25 }, along(1, 0, 3), 25, "1 row of 3 bolts of 8 mm, 25 mm apart across the load"],
  ["two rows of three", { width: 90, pitch: 25 }, along(2, 30, 3), 90, "2 rows of 3 bolts of 8 mm, 25 mm apart across the load, 90 mm wide, rows 30 mm apart"],
  ["three rows of two", { width: 90, pitch: 40 }, along(3, 30, 2), 90, "3 rows of 2 bolts of 8 mm, 40 mm apart across the load, 90 mm wide, rows 30 mm apart"],
  ["three rows, one bolt at each spacing", { pitch: 36 }, along(3, 25), 36, "3 rows of 8 mm bolts, 36 mm apart across the load, rows 25 mm apart"],
  ["three rows of one bolt, each with its width", { pitch: 36 }, along(3, 25, 1), 36, "3 rows of 1 bolt of 8 mm, 36 mm of width to each bolt, rows 25 mm apart"],
  ["rows that are not alike", { width: 90 }, [{ bolts: 2, spacing: 25 }, { bolts: 3, spacing: 30 }, { bolts: 2 }], 90, "3 rows of 2, 3 and 2 bolts of 8 mm, 90 mm wide, rows 25 mm and 30 mm apart"],
  ["a last row with a spacing to nothing", { width: 50 }, [{ bolts: 1, spacing: 25 }, { bolts: 1, spacing: 60 }], 50, "2 rows of 1 bolt of 8 mm, 50 mm wide, rows 25 mm apart"],
  ["a width the solver had no use for", { width: 50 }, along(2, 25), null, "2 rows of 8 mm bolts, rows 25 mm apart"],
];
const pattern = (layout: Record<string, number>, rows: object[], strip: number | null) => ({ table: { ...J.row.table, layout, rows } as BoltedTable, report: { ...J.row.report, strip: { ...J.row.report.strip, width: strip } } });

test("the joint solved for is said with each length under what it is", () => {
  for (const [what, layout, rows, strip, said] of PATTERNS) { const { table, report } = pattern(layout, rows, strip); assert.equal(boltedSolvedLine(table, report), `Solved for: double shear, plate 7 mm, straps 4 mm, ${said}.`, what); }
});

test("the plate's width is not taken for the bolts' spacing", () => {
  const asked = (question: string, layout: Record<string, number>, rows: object[]) => { const { table, report } = pattern(layout, rows, 50); return boltedOtherCase(question, table, { report, asks: ["failure"], told: J.row.told }); };
  const line = along(3, 25, 1), across = along(1, 0, 3);
  assert.ok(asked("What load does it fail at with the bolts 50 mm apart?", { width: 50 }, line));
  assert.equal(asked("What load does it fail at with the bolts 25 mm apart?", { width: 50 }, line), null);
  assert.equal(asked("What load does it fail at with the plate 50 mm wide?", { width: 50 }, line), null);
  assert.ok(asked("What load does it fail at with the bolts 30 mm apart?", { width: 90, pitch: 25 }, across)); // 90 / 3 is not the spacing stated
  assert.equal(asked("What load does it fail at with the bolts 25 mm apart?", { width: 90, pitch: 25 }, across), null);
  assert.equal(asked("What load does it fail at with the bolts 30 mm apart?", { width: 90 }, across), null);
});

// ADR-0184 amendment 62: the bolted joint's own parts, said without "the"
test("a load asked for weaker bolts, straps or plates is not the joint's own, and its weaker plate's is", () => {
  const asked = (question: string) => boltedOtherCase(question, J.row.table, { report: J.row.report, asks: ["failure"], told: J.row.told });
  for (const question of ["What load does it fail at for weaker bolts?", "What load does it fail at for stronger bolts?", "What load does it fail at with thin bolts?", "What load does it fail at for weaker fasteners?", "What load does it fail at for weaker straps?",
    "What load does it fail at in weak cover plates?", "What load does it fail at on thin plates?", "Weaker plates: what load does it fail at?"]) assert.ok(asked(question), question);
  for (const question of ["What load does it fail at in the weaker plate?", "What load does it fail at?", "Which is weaker, the bolts or the plates?", "Is this load typical of strong bolts?", "What is the force in thin plate?"]) assert.equal(asked(question), null, question);
});
