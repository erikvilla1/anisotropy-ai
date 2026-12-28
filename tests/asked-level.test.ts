import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { askedLevel, askForNumber, levelWords, multipleOf, quantitiesIn, withoutLevel } from "../lib/asked-level";
import type { JointReport } from "../lib/joint";
import { jointAnswer } from "../lib/joint-chat";
import { MIXED_WORDS_SOURCE, NUMBER_SOURCE, readNumber, readWorded, WORDED_SOURCE } from "../lib/numbers";
import { partPlanAnswer } from "../lib/part-page";
import { talk, type Question } from "./assistant-questions/harness";

// One reader of a number as typed, and of the load a question of a verdict names (ADR-0099 amendment 12).

test("a number is read whole: thousands, fractions, powers of ten and a decimal comma", () => {
  for (const [written, value] of [["1,200", 1200], ["12,345.5", 12345.5], ["1 200", 1200], ["1\u202f000\u202f000", 1e6], ["1 1/2", 1.5], ["1-1/2", 1.5], ["3/4", 0.75],
    ["1½", 1.5], ["½", 0.5], ["12,5", 12.5], ["0,125", 0.125], ["1.5", 1.5], [".25", 0.25], ["1.2e3", 1200], ["1.2 x 10^3", 1200], ["2 × 10³", 2000], ["5 x 10^-2", 0.05], ["250", 250]] as const) {
    assert.equal(new RegExp(NUMBER_SOURCE, "i").exec(`at ${written} now`)?.[0].trim(), written, written);
    assert.ok(Math.abs(readNumber(written) - value) < 1e-9 * Math.max(1, value), `${written} is ${value}, read ${readNumber(written)}`);
  }
  // the figure that numbers a thing is not the thousands of the one after it
  assert.deepEqual([..."make step 2 150 mm".matchAll(new RegExp(NUMBER_SOURCE, "gi"))].map((m) => m[0]), ["2", "150"]);
  assert.ok(Number.isNaN(readNumber("1,2,3")));
});

test("a load is read with its unit, and a place or a size is never a load", () => {
  const read = (text: string) => quantitiesIn(text).map((q) => [q.value, q.unit]);
  assert.deepEqual(read("does it hold at 50 kN?"), [[50, "kN"]]);
  assert.deepEqual(read("does it hold at 50kN and 1,200 N/mm"), [[50, "kN"], [1200, "N/mm"]]);
  assert.deepEqual(read("under 0.02 N/mm² or 2 kN/m^2"), [[0.02, "N/mm²"], [2, "kN/m²"]]);
  assert.deepEqual(read("a moment of 3 N·m, 40 in-lbf"), [[3, "N·m"], [40, "lbf·in"]]);
  assert.deepEqual(read("does it fail at 2 mm?"), [[2, "mm"]]);
  for (const text of ["does it fail at 50 mm from the root?", "is the 10 mm hole ok?", "does ply 4 fail?", "does the 0.125 mm ply hold?"]) assert.deepEqual(read(text), [], text);
  assert.ok(Math.abs(quantitiesIn("at 1 kip")[0].base - 4448.2216) < 1e-3);
});

test("a multiple of the load and a factor of safety are read, and only of a load", () => {
  for (const [text, times] of [["does it hold at twice the load?", 2], ["at 1.5 times the limit load", 1.5], ["three times the pressure", 3], ["if I double the load", 2], ["with the load doubled", 2],
    ["at half the load", 0.5], ["at 10x the load", 10], ["at 50 % of the load", 0.5], ["10% more load", 1.1], ["with 20 percent less load", 0.8], ["a factor of safety of 1.5", 1.5],
    ["with 2 as the safety factor", 2], ["FoS = 1.25", 1.25], ["at twice the load with a safety factor of 1.5", 3], ["does it hold?", 1], ["at twice the thickness", 1], ["a 10 x 20 mm patch", 1]] as const) {
    assert.ok(Math.abs(askedLevel(text).times - times) < 1e-9, `${text}: ${askedLevel(text).times}`);
  }
  assert.equal(askedLevel("does it hold at twice the ultimate load?").of, "ultimate");
  assert.equal(levelWords(askedLevel("does it hold at twice the limit load?")), "2 × the limit load");
  assert.equal(levelWords(askedLevel("does it hold at 50 kN?")), "50 kN");
});

test("a load named is compared with the result's own of its kind, or not at all", () => {
  const of = (text: string, applied: Parameters<typeof multipleOf>[1], together = true) => multipleOf(askedLevel(text), applied, together);
  const pull = [{ dimension: "length", base: 1 }, { dimension: "force", base: 10000 }] as const;
  assert.equal(of("at 50 kN", pull), 5);
  assert.equal(of("at 2 mm", pull), 2);
  assert.equal(of("at 5 kPa", pull), null, "a pressure is no multiple of a pull");
  const two = [{ dimension: "force", base: 2000 }, { dimension: "pressure", base: 1 }] as const;
  assert.equal(of("at 4 kN", two, false), null, "one load of two at another size");
  assert.equal(of("under the 2 kN and the 1 kPa", two, false), 1, "the result's own loads said back");
  assert.equal(of("at twice the loads", two, false), 2);
});

test("a share of the load, a change of it and a movement are read in words as in figures, and no other thing's change is a load's", () => {
  for (const [text, times] of [["at three quarters of the load", 0.75], ["at two thirds of this load", 0.6667], ["at a tenth of the pull", 0.1], ["at one and a half times the load", 1.5], ["at 0.75 of the load", 0.75],
    ["at half the load", 0.5], ["if the load goes up by a third", 1.3333], ["if the load goes up by half", 1.5], ["with the load cut by a third", 0.6667], ["if we raise the load by 20%", 1.2], ["with half as much load again", 1.5],
    ["with a third more load", 1.3333], ["with the load reduced to two thirds", 0.6667], ["if the load is three quarters of this", 0.75], ["if it is cut by half", 0.5], ["at three sevenths of the load", 0.4286], ["at twice the load", 2]] as const) assert.ok(Math.abs(askedLevel(`does it fail ${text}?`).times - times) < 1e-4, `${text}: ${askedLevel(text).times}`);
  for (const text of ["if the width is cut by a third", "if the width is cut by half", "if the width is cut in half", "with the width reduced to two thirds", "if the modulus goes up by 20%", "with a third more plies", "in a third ply", "with a third of the plies turned"]) assert.equal(askedLevel(`does it fail ${text}?`).words, null, text);
  assert.deepEqual(quantitiesIn("does it fail at half a millimetre, or when pulled two millimetres?").map((q) => [q.value, q.unit]), [[0.5, "mm"], [2, "mm"]]);
  const typed = "is it safe at one millimetre and at 50 kN?";
  assert.equal(quantitiesIn(typed)[1].at, typed.indexOf("50"), "a place is the place in the text as typed");
});

// "Half" is half the load only standing alone as the share; after a number, "and" or a digit it is that number's, read whole or asked for
// (ADR-0099 amendment 21). Until 2026-12-27 "a factor of safety of two and a half" was judged at half the load.
const HALVES: [times: number | null, phrases: string[]][] = [
  [0.25, [
    "at a quarter of the load", "a quarter load"]],
  [0.5, [
    "half the load", "at half load", "half as much load", "if I reduce the load by half?", "if the load is cut in half?", "at one half the load",
    "at one-half of the load", "one half times the load", "what about half?", "and half the load?", "at the full load, and half the load?",
    "at the full load and at half load?", "at fifty percent of the load", "at half the limit load", "at half of that?", "if the load is halved",
    "if the load is half, does it hold?", "at half its load", "does it hold if the load drops by half?", "does it take half as much?",
    "does the bond hold at half of the load?", "what about at half the pressure?", "does it fail at only half the load?", "would half the applied force break it?",
    "does it hold with half the load on it?", "does it hold if we halve the load?", "does it hold at less than half the load?", "does it hold at one half of this load?",
    "does it hold at half the ultimate load?", "does it hold when the load falls by one half?", "does it hold under half the pressure?",
    "does it hold with only half of the load?", "does it hold with the load down by half?", "does it hold at half of the ultimate load?", "what if the force is half?",
    "does it hold at zero point five times the load?", "does it hold at half?"]],
  [1, [
    "does it break in half?", "does it fail in the top half?", "does the plate fail in the left half?", "is the strength ratio above two and a half?",
    "does the two and a half mm ply hold?", "at two and a half times the thickness", "what factor of safety one gets", "at half a load", "does the first half hold?",
    "with a safety factor of 2, half the load", "with a safety factor of 2 at half the load", "is one and a half enough?", "does it hold at two and a half g?",
    "is the hole one and a half times the thickness away?", "does the lower half fail?", "does the second half of the panel fail?", "does it crack in the bottom half?",
    "does the load at half span matter?"]],
  [1.25, [
    "at one and a quarter times the load", "a factor of safety of two and a half at half the load", "does it hold at one and a quarter times the pressure?",
    "does it hold at one point two five times the load?", "does it hold at half load with a factor of safety of two and a half?"]],
  [1.375, [
    "does it hold at one and three eighths times the load?"]],
  [1.5, [
    "at one and a half times the load", "at half again as much load", "factor of safety of one point five", "at a load and a half?", "half as much again",
    "half as much load again", "if I increase the load by half?", "at one and a half times higher load", "at 1.5 times more load", "half more load",
    "with a hundred and fifty percent of the load", "at one point five times the load", "at the load and a half", "at half as much again load",
    "one and one half times the load", "1 and 1/2 times the load", "safe at one-and-a-half times limit load?", "does it hold if the load goes up by half?",
    "does it take half as much again?", "does it hold at half again the load?", "does it hold at 1 and half times the load?",
    "does it hold at one and a half times this load?", "does it hold with a safety factor of at least one and a half?",
    "does it hold at one and a half times the current one?", "does it hold at half as much more load?", "does it hold if we raise the load by a half?",
    "does it hold with a one and a half safety factor?", "does it hold with FoS = one and a half?", "does it hold when the load rises by one half?",
    "does it hold with the load up by a half?", "does the skin hold at one and a half times the proof load?", "what if the force is half as big again?"]],
  [1.6667, [
    "does it hold at one and two thirds times the load?"]],
  [1.75, [
    "one and three quarters times the load", "does it hold at a factor of safety of one and three quarters?"]],
  [2, [
    "factor of safety of two", "does it hold at one and a half to two times the load?"]],
  [2.25, [
    "with a factor of safety of two and a quarter?", "does it hold with a safety factor of two and one quarter?"]],
  [2.5, [
    "does it hold with a factor of safety of two and a half?", "with a factor of safety of 2 1/2", "factor of safety of 2 and a half?", "at 2 and a half times the load",
    "two-and-a-half times the load", "a two and a half factor of safety", "2½ times the load", "2 & a half times the load", "with an FoS of two and a half",
    "with SF = two and a half", "at two hundred and fifty percent of the load", "two and a half times as much", "two and half times the load", "2.5x the load",
    "at two and one half times the load does it fail?", "factor of safety: two and a half", "safety factor two and a half, does it hold?",
    "does it hold with two and a half as the factor of safety?", "does it keep a safety factor of at least two and a half?",
    "does it hold at two or two and a half times the load?", "does it hold at 2 and one half times the pull?",
    "does it hold at a load of two and a half times the present one?", "is it elastic at two-and-a-half times that?",
    "is it safe with a two-and-a-half factor of safety?"]],
  [3, [
    "at twice the load with a factor of safety of one and a half"]],
  [3.5, [
    "at three and a half times the load", "is it ok with a FoS of three and a half", "would it fail at three and one half times the limit load?"]],
  [3.75, [
    "does it hold at two and a half times the force with a factor of safety of one and a half?"]],
  [4.5, [
    "Will it survive four and a half times the applied load?", "does it hold at 4 and a half times that load?"]],
  [5.5, [
    "does it hold at five and a half times the tension?"]],
  [6.5, [
    "would it carry six and a half times the load?"]],
  [7, [
    "does it hold at 3 and a half times the load with a safety factor of two?"]],
  [7.5, [
    "does it hold at seven and a half times the design load?"]],
  [8.5, [
    "will it take eight and a half times the load without failing?"]],
  [10.5, [
    "does it hold at ten and a half times the load?"]],
  [11, [
    "does it hold at eleven times the load?"]],
  [22.5, [
    "at twenty two and a half times the load"]],
  [1500000, [
    "does it hold at one and a half million times the load?"]],
  [null, [
    "two and a quarter?", "at a couple and a half times the load", "at two and a half the load", "at two and a half?", "does it hold at 1.5 and a half times the load",
    "at 1,200 and a half times the load", "at full and half load?", "twice the load and half again", "the load by half", "with a load factor of two and a half?",
    "ply 2 and half the load", "at the load plus half?", "two and a halfx the load", "a safety factor of 2 and half the load", "holds at the load plus a half?",
    "does it hold at one and a half the load?", "does it hold with a margin of two and a half?", "can it hold two and a half times what it carries now?",
    "does it hold half the load again?", "does it hold at several and a half times the load?", "does it hold half the load extra?",
    "does it hold at twice and a half the load?", "does it hold when the pull is one and a half times as high?", "will it break at two and a half times today's load?",
    "does it hold at one and a half times what I stated?", "does it hold when the load is two and a half times larger?",
    "does it hold at a safety factor of nearly two and a half?", "does it hold for a load one and a half times bigger?",
    "does it hold at a third and a half of the load?", "does it hold at one hundred and a half times the load?"]],
];
test("half is half the load only where it stands alone as the share, and a number said with a half is read whole or asked for (ADR-0099 amendment 21)", () => {
  for (const [times, phrases] of HALVES) for (const text of phrases) {
    const level = askedLevel(text), load = [{ dimension: "force", base: 100 }] as const;
    if (times === null) {
      assert.ok(level.unread !== null && askForNumber(level)?.includes(level.unread), `${text}: read as ${level.words}`);
      assert.equal(multipleOf(level, load), null, text);
      assert.match(levelWords(level), /“.+”/, text);
    } else {
      assert.equal(level.unread, null, `${text}: not read, ${level.unread}`);
      assert.ok(Math.abs(level.times - times) < 1e-3, `${text}: ${level.times}, not ${times}`);
    }
  }
  // a number with no unit beside the load is a multiple of a limit, proof or ultimate load, and is asked for beside any other
  for (const text of ["does it hold at 1.5 load?", "at 1.5 the load", "under 2 of the load", "will it take 3 load?", "at 1 1/2 load", "at 1.5 applied load"]) assert.ok(askedLevel(text).unread !== null, text);
  for (const [text, times] of [["does it hold at 1.5 limit load?", 1.5], ["at 1.5 ultimate", 1.5], ["at 1.2 proof load", 1.2], ["does it hold at 0.9 of the load?", 0.9], ["The load is repeated a million times.", 1], ["at 1.5 kN load", 1], ["at a 1.5 kN load", 1], ["with 2 loads", 1], ["under the 2 point loads", 1], ["for 3 load cases", 1], ["at load case 2", 1],
    ["case 2 load", 1], ["with 40 N/mm tension", 1], ["at step 2 load", 1], ["at 50 % load", 0.5], ["for 2 applied loads", 1]] as const) {
    assert.equal(askedLevel(text).unread, null, text);
    assert.equal(askedLevel(text).times, times, text);
  }
  assert.deepEqual(askedLevel("at a 1.5 kN load").quantities.map((q) => q.words), ["1.5 kN"]);
  assert.deepEqual(askedLevel("does it hold at two and a half kN?").quantities.map((q) => q.words), ["2.5 kN"]);
  assert.deepEqual(askedLevel("does it hold at a hundred and fifty kN?").quantities.map((q) => q.words), ["150 kN"]);
});

test("a number in words is read whole, and is never the end of a longer one", () => {
  for (const [written, value] of [["two and a half", 2.5], ["2 and 3/4", 2.75], ["one-and-a-half", 1.5], ["twenty two and a third", 22 + 1 / 3], ["one point two five", 1.25], ["zero point five", 0.5], ["fifty thousand", 5e4],
    ["a hundred and fifty", 150], ["two & a half", 2.5], ["1 and one half", 1.5]] as const) {
    assert.equal(new RegExp(WORDED_SOURCE, "i").exec(`at ${written} now`)?.[0], written, written);
    assert.ok(Math.abs(readWorded(written) - value) < 1e-9, `${written}: ${readWorded(written)}`);
  }
  for (const text of ["at 1.5 and a half times", "at 1,200 and a half times"]) assert.equal(new RegExp(MIXED_WORDS_SOURCE, "i").exec(text), null, text);
});

test("every page answers a number said with a half at that number, asks where it can't be read, and answers half the load as before", () => {
  const heading = (page: string, ask: string) => talk({ ask, page, kind: "yes-no", style: "plain", route: "plan" } as Question, true).said;
  const panel = JSON.parse(readFileSync("tests/fixtures/part-page/skin-panel-stresses.json", "utf8"));
  const part = (ask: string) => { const answer = partPlanAnswer(ask, panel.polls.at(-1).result, panel.read.map)!; return { heading: answer.heading!, lines: answer.more }; };
  const JOINT = JSON.parse(readFileSync("tests/fixtures/joint/example-answer.json", "utf8")).report as JointReport;
  const odd = "a couple and a half times the load";
  for (const [said, wanted] of [
    [heading("results", "does it hold with a factor of safety of two and a half?"), "No, it fails in tension at a factor of safety of 2.5"], [heading("results", "does it hold at one and a half times the load?"), "No, it fails in tension at 1.5 × the load"],
    [heading("results", "does it hold at half again as much load?"), "No, it fails in tension at 1.5 × the load"], [heading("results", "does it hold at half the load?"), "Yes, the coupon holds in tension at 0.5 × the load"],
    [heading("plate-results", "does it hold with a factor of safety of two and a half?"), "No, it fails at a factor of safety of 2.5"], [heading("plate-results", "does it hold at half load?"), "Yes, the plate holds at 0.5 × the load"],
    [heading("wing", "does it hold with a factor of safety of two and a half?"), "No: it fails at a factor of safety of 2.5"], [heading("wing", "does the web hold at half the load?"), "Yes: it holds at 0.5 × the load"],
    [heading("joint", "is it still elastic with a factor of safety of two and a half?"), "Planned with the joint on the page"], [heading("joint", "is it still elastic at half the load?"), "Yes, it stays elastic at 125 N/mm, 0.5 × the load"],
    [heading("repair", "is the adhesive elastic at two and a half times the load?"), "No, by hand: past its elastic limit at 250 N/mm"], [heading("repair-external", "is the adhesive elastic at one and a half times the load?"), "No, by hand: past its elastic limit at 150 N/mm"],
    [heading("repair", "is the adhesive elastic at half the load?"), "Yes, by hand: still elastic at 50 N/mm"],
    [part("does it hold at ten and a half times the load?"), "No: a ply fails at 10.5 × the load; "], [part("does it hold at half the load?"), "Yes: no ply fails at 0.5 × the load; "],
    // a factor of safety on a bonded joint is planned, so that every answer after it keeps it (ADR-0184 amendment 50); the answer itself reads the number whole
    [jointAnswer("limit", JOINT, "is it still elastic with a factor of safety of two and a half?"), "No, it is not elastic at 625 N/mm, a factor of safety of 2.5"],
  ] as const) assert.ok(said.heading.startsWith(wanted), `${said.heading}, not ${wanted}`);
  for (const said of [heading("results", `does it hold at ${odd}?`), heading("plate-results", `does it hold at ${odd}?`), heading("wing", `does it hold at ${odd}?`), heading("repair", `is the adhesive elastic at ${odd}?`), part(`does it hold at ${odd}?`)]) {
    assert.doesNotMatch(said.heading, /^(?:Yes|No)\b(?!t)/, said.heading);
    assert.ok(said.lines.some((line) => /^Which load do you mean by “.+”\? Give it in figures/.test(line)), said.lines.join("\n"));
  }
  const joint = heading("joint", `is it still elastic at ${odd}?`);
  // the joint's own guard asks first of the words it can't place (ADR-0184 amendment 56)
  assert.ok(!/^(?:Yes|No)\b/.test(joint.heading) && joint.lines.some((line) => line.startsWith("“couple” and “half” could not be read")), joint.lines.join("\n"));
});

test("a fraction is a share of the load, and a number before halves is that many halves (ADR-0099 amendment 20)", () => {
  for (const [text, times] of [["does it hold at three halves of the load?", 1.5], ["does it hold at 3/4 load?", 0.75], ["does it hold at 3/4 of the load?", 0.75], ["check it at three quarters of the load", 0.75], ["does it hold at half the load?", 0.5]] as const)
    assert.equal(askedLevel(text).times, times, text);
  assert.equal(askedLevel("does it hold with a [3/4] layup?").words, null); // two plies, no share
  assert.equal(askedLevel("does it hold in load case 3/4?").words, null);
});

test("a factor of safety is read before the word in and beside a word of holding, and a length in inches is still one", () => {
  for (const text of ["does it hold at a safety factor of 2 in tension?", "is it ok with a factor of 2?", "will it hold if I use a safety factor of 2 on the load?"]) assert.equal(askedLevel(text).safety, 2, text);
  assert.equal(askedLevel("does it hold if it is pulled 2 in?").safety, null);
  assert.equal(askedLevel("does it hold if it is pulled 2 in?").quantities[0]?.unit, "in");
});

test("a share of something named after an if is never taken out as the load's (ADR-0099 amendment 20)", () => {
  for (const [text, left] of [["What is the failure load if width grows by 10 %?", /if width/], ["What is the elastic limit if G drops by a third?", /if G/]] as const) assert.match(withoutLevel(text), left, text);
  assert.doesNotMatch(withoutLevel("Does it fail if the load grows by 10 %?"), /load|10/);
});
