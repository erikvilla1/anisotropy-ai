/** A question of another bolted joint than the one worked gets no number of the one that was (ADR-0236 amendment 13). */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { boltedOtherCase, boltedOtherCaseLines, saidBack, stillOpen } from "../lib/bolted-other-case";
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
    "The joint worked: double shear, plate 7 mm, straps 4 mm, 1 row of 8 mm bolts, 36 mm apart.", "To find out, ask for that change with its value (“make the bolts 10 mm”), then ask again."] });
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
