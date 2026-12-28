/** The record of the factors of safety stated in a bonded joint's conversation (ADR-0184 amendment 50): whatever was stated and is not the engine's own factor is named. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import test from "node:test";
import { standsOn, type StandsOn } from "../lib/joint-stands";
import type { JointTable } from "../lib/joint";
import { FACTOR_ASKED, recordLines, recordOf, recordOpen, turnsOf, type EntryRead } from "../lib/joint-record";

type Move = { say: string; /** the plan's factor after it; left out, the message got no answer */ left?: number | null; stated?: number; whole?: boolean; beside?: number[]; page?: boolean; question?: boolean | string };
/** The talk as the page keeps it: each message, then what became of it. */
function talk(moves: (Move | { leaveOut: string })[]): EntryRead[] {
  let held: number | null = null, asking = "";
  return moves.flatMap((m): EntryRead[] => {
    if ("leaveOut" in m) return [{ role: "leftout", text: m.leaveOut }];
    const said: EntryRead = { role: "user", text: m.say }, ask = asking ? `${asking}. ${m.say}` : m.say;
    asking = "";
    if (m.page) return [said, { role: "card", answers: [{ question: m.say }] }];
    if (m.question) { asking = ask.replace(/[.\s]+$/, ""); return [said, { role: "plan", said: m.say, flow: { stage: "proposed", left: null, plan: { ask, state: "question", question: typeof m.question === "string" ? m.question : FACTOR_ASKED, steps: [] } } }]; }
    if (m.left === undefined) return [said, { role: "problem", text: "The plan could not be made." }];
    const before = held; held = m.left;
    const steps = [...(m.stated !== undefined || m.whole ? [{ tool: "describe", change: { whole: !!m.whole, stated: m.stated === undefined ? [] : [{ path: "safety.factor", value: m.stated }] } }] : []),
      ...(m.beside ? [{ tool: "cases", change: { cases: m.beside.map((value) => ({ stated: [{ path: "safety.factor", value }] })) } }] : [])];
    return [said, { role: "plan", said: m.say, flow: { stage: "approved", left: JSON.stringify(m.left === null ? {} : { safety: { factor: m.left } }), before: before === null ? {} : { safety: { factor: before } }, plan: { ask, steps } } }];
  });
}
/** A made-up lap of two aluminium plates, as the page holds it. */
const LAP = (over: Partial<JointTable> = {}): JointTable => ({ units: "mm-MPa", adherends: { load_in: { modulus: 72000 }, load_out: { modulus: 72000 } }, steps: [{ length: 30, load_in_thickness: 4, load_out_thickness: 4 }],
  adhesives: [{ shear_modulus: 1100, thickness: 0.25, shear_strength: 32 }], applied: { load: 120 }, ...over }), ON: StandsOn = { joints: [LAP()] };
const NOTHING_ELSE = "No other lowering of a strength or raising of a load is counted.";
/** The lines above the last one, which is always there and says what the numbers stand on. */
const beneath = (lines: string[]): string => { assert.match(lines[lines.length - 1], /^These numbers stand on a strength of 32 MPa for the adhesive in shear, and a pull of 120 N\/mm and no in-plane shear, as the model has them\. .* No other lowering of a strength or raising of a load is counted\./); return lines.slice(0, -1).join("\n"); };
const under = (moves: Parameters<typeof talk>[0], counted: number | null, words = "") => { const record = recordOf(turnsOf(talk(moves)), counted); return { lines: beneath(recordLines(record, counted, words, ON).map((l) => l.text)), open: recordOpen(record), record }; };
const JOINT: Move = { say: "Two 3 mm plates, 25 mm overlap, 200 N/mm. Use a factor of safety of 1.5. What does it carry?", left: 1.5, stated: 1.5, whole: true };

test("a factor counted alone leaves nothing to name, and one none states is said to be none", () => {
  assert.deepEqual(under([JOINT], 1.5, "With the factor of safety of 1.5 it allows 144 N/mm."), { lines: "", open: false, record: [] });
  assert.equal(under([{ ...JOINT, say: "Two 3 mm plates, 25 mm overlap, 200 N/mm. What is the stress?", left: null, stated: undefined }], null, "39 MPa").lines, "No factor of safety is applied.");
  assert.match(under([JOINT, { say: "What is the shear at 5 mm?", page: true }], 1.5, "12 MPa").lines, /^The factor of safety of 1\.5 is not in these numbers: they are at the load as stated\.$/);
});

test("a message that gave no answer stays on the record with its own words until it is settled", () => {
  for (const say of ["Multiply the load by 3.", "Apply a load factor of 2.", "Now add another 1.5 on top.", "Use a second factor of safety of 2 for heat.", "Three times, please."]) {
    const { lines, open } = under([JOINT, { say }, { say: "Make the overlap 30 mm.", left: 1.5 }], 1.5);
    assert.ok(lines.includes(`This message was not worked, so a factor of safety in it is not counted: “${say}”`), lines);
    assert.equal(open, "factor", say);
    assert.ok(!under([JOINT, { say }, { leaveOut: say }], 1.5).lines.includes(say), say);
    assert.ok(!under([JOINT, { say }, JOINT], 1.5).lines.includes(say), "a whole new joint ends it");
    assert.ok(!under([JOINT, { say }, { say, left: 3, stated: 3 }], 3).lines.includes("not worked"), "worked when it is sent again");
  }
  // one asked about and dropped is on it, one asked about and answered is not
  const asked: Move = { say: "Use a factor of safety between 1.5 and 2.", question: true };
  assert.match(under([JOINT, asked, { say: "Two.", left: 2, stated: 2 }], 2).lines, /^(?![\s\S]*not worked)/);
  assert.match(under([JOINT, asked], 1.5).lines, /not worked.*between 1\.5 and 2/);
});

test("the word already never puts a factor in the load, and no line says that every factor is counted", () => {
  for (const say of ["The plate is already cut, so use a factor of safety of 1.5. What does it carry?", "The factor of safety is already fixed at 1.5.", "Our load already leaves out the factor of safety of 1.5.",
    "The load of 200 N/mm already includes a factor of safety of 1.5."]) {
    const { lines, open } = under([{ say, left: null }], null);
    assert.match(lines, /Stated and not counted: 1\.5, “/, say); assert.equal(open, "factor", say);
    assert.doesNotMatch(lines.replace(/“[^”]*”/g, ""), /every|already in|nothing left out|\ball\b/i, say);
  }
});

test("one number for two things is never said to be settled", () => {
  for (const say of ["Use a factor of safety of 1.5 each for heat and for the fitting.", "Heat and the fitting each need a factor of safety of 1.5.", "A factor of safety of 1.5 for heat and for the fitting.", "A factor of safety of 1.5 on heat, ditto on the fitting.",
    "A factor of safety of 1.5 on heat, and likewise for the fitting.", "A factor of safety of 1.5 for heat, moisture too.", "A factor of safety of 1.5 squared.", "A factor of safety of 1.5 and another for heat, the same size.", "Two things, a factor of safety of 1.5 for both."]) {
    const { lines, open } = under([{ say, left: 1.5, stated: 1.5 }], 1.5);
    assert.match(lines, /Not known how often it counts, and counted once at most: 1\.5, “|not read as one factor/, say); assert.equal(open, "factor", say);
  }
  for (const say of ["Use a factor of safety of 1.5 on each adherend and on the bond.".replace(" and on the bond", ""), "Use a factor of safety of 1.5 for both plates.", "Each plate is 2 mm thick and the factor of safety is 1.5."]) assert.equal(under([{ say, left: 1.5, stated: 1.5 }], 1.5).open, false, say);
});

test("a second factor, a range and a replaced factor are named, and a later one stated by itself settles them", () => {
  const two: Move = { say: "Use a factor of safety of 1.5. Use a factor of safety of 1.2 for heat.", left: 1.5, stated: 1.5 };
  assert.match(under([two], 1.5).lines, /Stated and not counted: 1\.2, “Use a factor of safety of 1\.2 for heat\.”/);
  assert.equal(under([two], 1.5).open, "factor");
  const after = under([two, { say: "Use a factor of safety of 1.8.", left: 1.8, stated: 1.8 }], 1.8);
  assert.equal(after.open, false); assert.match(after.lines, /1\.2, “/); assert.match(after.lines, /1\.5, “/);
  const added = under([JOINT, { say: "Add another factor of safety of 1.2.", left: 1.2, stated: 1.2 }], 1.2);
  assert.equal(added.open, "factor"); assert.match(added.lines, /Stated and not counted: 1\.5, “/);
  assert.match(under([{ say: "Use a factor of safety between 1.5 and 2.", left: 2, stated: 2 }], 2).lines, /not read as one factor: “Use a factor of safety between 1\.5 and 2\.”/);
  assert.equal(under([JOINT, { say: "Take the factor of safety off.", left: null, stated: 1 }], null).lines, "No factor of safety is applied."); // the engineer's own word ends it
});

test("one factor in the place of another is said with both numbers, wherever the first came from", () => {
  const change: Move = { say: "Change the factor of safety to 1.2.", left: 1.2, stated: 1.2 };
  const both = under([JOINT, change], 1.2);
  assert.match(both.lines, /Stated and not counted: 1\.5, “/); assert.match(both.lines, /^The factor of safety of 1\.2 took the place of 1\.5\.$/m); assert.equal(both.open, false);
  assert.equal(both.record.length, 2);
  // stated in the page's own field, so that it stands in no message
  const typed = turnsOf([{ role: "user", text: change.say }, { role: "plan", said: change.say, flow: { stage: "approved", left: JSON.stringify({ safety: { factor: 1.2 } }), before: { safety: { factor: 1.7 } }, plan: { ask: change.say, steps: [{ tool: "describe", change: { whole: false, stated: [{ path: "safety.factor", value: 1.2 }] } }] } } }]);
  assert.deepEqual(recordLines(recordOf(typed, 1.2), 1.2, "With the factor of safety of 1.2", ON).slice(0, -1), [{ text: "The factor of safety of 1.2 took the place of 1.7.", message: null }]);
  assert.deepEqual(recordOf(typed, 3).filter((item) => item.why === "replaced"), [], "typed on the page since");
  const again = under([JOINT, change, { say: "The factor of safety is 2.", left: 2, stated: 2 }], 2).lines;
  assert.match(again, /The factor of safety of 2 took the place of 1\.2\./); assert.doesNotMatch(again, /took the place of 1\.5/);
  assert.doesNotMatch(under([JOINT, change, JOINT], 1.5).lines, /took the place/, "a whole new joint ends it");
  for (const same of [[JOINT], [JOINT, { say: "Make the overlap 30 mm.", left: 1.5 }], [JOINT, { say: "Take the factor of safety off.", left: null, stated: 1 }]] as Move[][]) assert.doesNotMatch(under(same, same.at(-1)!.left ?? null).lines, /took the place/);
});

test("whole numbers in words count, a case's own factor is not left out, and what the page answers itself is read too", () => {
  for (const [say, factor] of [["Use a factor of safety of two and a half.", 2.5], ["Use a safety factor of 3:1.", 3]] as const) assert.equal(under([{ say, left: factor, stated: factor }], factor).open, false, say);
  assert.equal(under([JOINT, { say: "And with a factor of safety of 2?", left: 1.5, beside: [2] }], 1.5).open, false);
  assert.match(under([JOINT, { say: "Why not a factor of safety of two on top of it? Please use it.", page: true }], 1.5).lines, /“Why not a factor of safety of two on top of it\?”/);
  assert.equal(under([JOINT, { say: "What is the margin of safety at 150 N/mm?", page: true }], 1.5).open, false);
  // stated in the page's own field since: the engine's factor is another one, and answers what was open
  assert.equal(under([{ say: "A factor of safety of 2 for heat.", left: null }], 3).open, false);
});

test("the answer to which factor holds settles what was asked about, and nothing else", () => {
  assert.ok(readFileSync(new URL("../api/src/anisotropy_api/joint_factor.py", import.meta.url), "utf8").includes(`FACTOR_ASKED = "${FACTOR_ASKED}"`), "the planner's own words");
  const told = (words: string, question: boolean | string = true): Move => ({ say: `Two 3 mm plates, 25 mm overlap, 200 N/mm, with ${words}. What does it carry?`, question });
  for (const words of ["a safety factor between 1.5 and 2", "a factor of safety of 1.5 to 2", "a safety factor of 1.5 on yield and 2 on ultimate", "an FoS of 1.5 each for heat and for the fitting", "a safety factor of 2. I mean 3"])
    for (const [say, factor] of [["2", 2], ["2 please", 2], ["a factor of safety of 2", 2], ["1.5", 1.5], ["none", null]] as const) {
      const said = factor === null ? "with no factor of safety it allows 288 N/mm" : `With the factor of safety of ${factor} it allows 144 N/mm.`;
      const { lines, open } = under([told(words), { say, left: factor, whole: true, ...(factor ? { stated: factor } : {}) }], factor, said);
      assert.equal(open, false, `${words}, ${say}`);
      assert.match(lines, new RegExp(`^Asked which one holds, you answered ${factor ?? "no factor of safety"}: “Two 3 mm plates[^\\n]*”$`), `${words}, ${say}`);
    }
  // on a joint that holds one, and asked twice
  const range: Move = { say: "Now use a safety factor between 1.5 and 2.", question: true };
  assert.equal(under([JOINT, range, { say: "2", left: 2, stated: 2 }], 2).open, false);
  assert.equal(under([JOINT, range, { say: "the higher one", question: true }, { say: "2", left: 2, stated: 2 }], 2).open, false);
  // another question's answer, an answer with a second factor, and a message that is not the answer leave it open
  const answer: Move = { say: "2", left: 2, stated: 2, whole: true };
  assert.equal(under([told("a safety factor between 1.5 and 2", "What is the overlap?"), answer], 2).open, "factor");
  assert.equal(under([told("a safety factor between 1.5 and 2"), { ...answer, say: "A factor of safety of 2, and a factor of safety of 1.2 for heat." }], 2).open, "factor");
  assert.equal(under([JOINT, range, { say: "What is the shear at 5 mm?", page: true }, { say: "Make the overlap 30 mm.", left: 1.5 }], 1.5).open, "factor");
});

test("what lowers a strength is not settled by the answer to which factor holds", () => {
  const joint = "Two 3 mm plates, 25 mm overlap, 200 N/mm";
  for (const [words, say, factor] of [["Take a knock-down of 0.8 for heat. Use a factor of safety of 1.5.", "1.5", 1.5], ["Apply a 20 % knockdown for heat. Use a factor of safety of 1.5.", "1.5", 1.5],
    ["It has a knock-down of 0.8 for heat and a factor of safety of 1.5.", "1.5", 1.5], ["Use a derating factor of 0.8 and a factor of safety of 1.5.", "none", null]] as const) {
    const talk: Move[] = [{ say: `${joint}. ${words} Is it still elastic?`, question: true }, { say, left: factor, whole: true, ...(factor ? { stated: factor } : {}) }];
    const { lines, open } = under(talk, factor);
    assert.equal(open, "factor", words);
    assert.match(lines, /^Stated and not counted, as its number was not read as one factor: “[^”]*0\.8|^Stated and not counted, as its number was not read as one factor: “[^”]*20 %/m, words);
    assert.doesNotMatch(lines, /you answered [^“]*“(?:Take a knock-down|Apply a 20 %)/, words);
    assert.match(lines, /^Asked which one holds, you answered /m, words);
  }
});

test("what the numbers stand on is said under any reply, whatever the message was read as", () => {
  for (const say of ["Hot, it keeps 60 percent of its strength. Does it hold?", "Wet, the strength falls to 22.", "In a gust the load reaches 190.", "Shock triples the load.", "Does it hold?"]) for (const counted of [null, 1.5]) {
    const record = recordOf(turnsOf(talk([{ say, left: counted, stated: counted ?? undefined, whole: true }])), counted), last = recordLines(record, counted, counted ? "With the factor of safety of 1.5 it allows 141 N/mm." : "It holds.", ON).at(-1)!;
    assert.equal(last.message, null);
    assert.ok(last.text.includes(NOTHING_ELSE) && last.text.includes("32 MPa") && last.text.includes("120 N/mm"), last.text);
    assert.ok(last.text.includes(counted ? "The factor of safety of 1.5 is counted once, on the load" : "No factor of safety is counted."), last.text);
    assert.match(last.text, /put it into the strength or the load and ask again/);
    assert.doesNotMatch(last.text, /\bevery\b/i);
  }
});

test("the line names each joint's own strengths and loads, a value compared, a load asked of a bond and a factor that is not in the numbers", () => {
  const two = standsOn({ joints: [LAP(), LAP({ adhesives: [{ shear_strength: 22, peel_strength: 40 }], applied: { load: 190 } }), null] }, null, false);
  assert.match(two, /strengths of 32 MPa or 22 MPa for the adhesive in shear and 40 MPa for the adhesive in peel, and a pull of 120 N\/mm or a pull of 190 N\/mm/);
  assert.match(standsOn({ joints: [LAP({ safety: { factor: 1.5 } }), LAP({ safety: { factor: 2 } })] }, 1.5, true), /The factor of safety of each joint is counted once, on its load, and no other\./);
  assert.match(standsOn({ joints: [LAP()], varied: [{ name: "the adhesive's shear strength", path: "adhesives.1.shear_strength" }] }, null, false), /with each value compared \(the adhesive's shear strength\) in its place/);
  assert.match(standsOn({ joints: [LAP({ applied: undefined })], need: [{ load: 150, unit: "N/mm" }], tried: true }, 1.5, true), /a pull of 150 N\/mm asked of the bond and no in-plane shear, .*the values stated for each material tried/);
  assert.match(standsOn({ joints: [LAP()] }, 1.5, false), /The factor of safety of 1\.5 is not in them\./);
  assert.match(standsOn({ joints: [LAP({ adhesives: [{}], applied: undefined })] }, null, false), /stand on no stated strength, and no stated load/);
  assert.ok(standsOn({ joints: [undefined] }, null, false).includes(NOTHING_ELSE), "a reply kept from before has the line too");
  for (const each of [two]) assert.doesNotMatch(each, /\bevery\b/i);
});

test("a factor said to be in the load already is said to be counted on top of it", () => {
  const { lines, open } = under([{ say: "Two plates carry 80 N/mm with the factor of safety of 1.5 already in it. Does it hold?", left: 1.5, stated: 1.5, whole: true }], 1.5, "With the factor of safety of 1.5 it allows 141 N/mm.");
  assert.match(lines, /^You wrote that a value has it in already, and it is counted on top of that value: 1\.5, “Two plates/);
  assert.equal(open, false);
  assert.equal(under([{ say: "80 N/mm, a factor of safety of 1.5 not yet included. Does it hold?", left: 1.5, stated: 1.5, whole: true }], 1.5, "With the factor of safety of 1.5 it allows 141 N/mm.").lines, "");
});
