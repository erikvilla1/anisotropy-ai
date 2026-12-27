import assert from "node:assert/strict";
import { test } from "node:test";
import { askedLevel, levelWords, multipleOf, quantitiesIn } from "../lib/asked-level";
import { NUMBER_SOURCE, readNumber } from "../lib/numbers";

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
    ["with a third more load", 1.3333], ["with the load reduced to two thirds", 0.6667], ["if the load is three quarters of this", 0.75], ["at twice the load", 2]] as const) assert.ok(Math.abs(askedLevel(`does it fail ${text}?`).times - times) < 1e-4, `${text}: ${askedLevel(text).times}`);
  for (const text of ["if the width is cut by a third", "if the width is cut by half", "with the width reduced to two thirds", "if the modulus goes up by 20%", "with a third more plies", "in a third ply", "with a third of the plies turned"]) assert.equal(askedLevel(`does it fail ${text}?`).words, null, text);
  assert.deepEqual(quantitiesIn("does it fail at half a millimetre, or when pulled two millimetres?").map((q) => [q.value, q.unit]), [[0.5, "mm"], [2, "mm"]]);
  const typed = "is it safe at one millimetre and at 50 kN?";
  assert.equal(quantitiesIn(typed)[1].at, typed.indexOf("50"), "a place is the place in the text as typed");
});
