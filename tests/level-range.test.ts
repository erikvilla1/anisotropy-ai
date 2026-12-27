import assert from "node:assert/strict";
import { test } from "node:test";
import { askedLevel } from "../lib/asked-level";
import { otherLoading } from "../lib/other-loading";
import { talk } from "./assistant-questions/harness";

// Questions the result covers that were refused as another case (ADR-0099 amendment 20; register VR-560)
const ask = (words: string, page = "results") => talk({ ask: words, after: [], kind: "yes-no", style: "plain", route: "plan", page } as never, true).said;

test("a range of multiples is judged at its larger end, whichever stands first, and holds its smaller one", () => {
  for (const [words, low, high] of [["at 1.5 to 2 times the load", 1.5, 2], ["at 2 to 1.5 times the load", 1.5, 2], ["at 1.5-2 times the load", 1.5, 2], ["from 1.2x to 1.8x the load", 1.2, 1.8], ["at one and a half to two times the load", 1.5, 2],
    ["between half and twice the load", 0.5, 2], ["between twice and half the load", 0.5, 2], ["between 3 and 2 times the load", 2, 3],
    ["at 0.5 times the load to 3 times the load", 0.5, 3], ["at 1.02 times the load to 3 times the load", 1.02, 3], ["at 3 or 1.2 times the load", 1.2, 3], ["at 3 and 1.2 times the load", 1.2, 3], ["from 3 down to 1.2 times the load", 1.2, 3],
    ["at 300% to 120% of the load", 1.2, 3], ["at 80 to 120% of the load", 0.8, 1.2], ["at half the load and at 3 times the load", 0.5, 3], ["at 1.2, 2 or 1.5 times the load", 1.2, 2], ["in the range 2.5 to 1.2 times the load", 1.2, 2.5], ["at 3x - 1.2x the load", 1.2, 3], ["at 3 to about 1.2 times the load", 1.2, 3]] as [string, number, number][]) {
    const level = askedLevel(`does it hold ${words}?`);
    assert.deepEqual([level.low, level.times], [low, high], words);
  }
  for (const words of ["at twice the load", "at 10 kN to 2 times the load", "at twice the load and half the thickness", "with a width of 20 and 2 times the load", "in ply 3 to 2 times the load"]) assert.equal(askedLevel(`does it hold ${words}?`).low, undefined, words);
});

test("a load that was changed from one multiple to another is the one it is changed to", () => {
  for (const [words, times] of [["is it still elastic if I lower the load from 3 to 1.2 times the load?", 1.2], ["the load drops from 3 to 1.2 times the load, does it hold?", 1.2], ["I reduced the load from 3 times to 0.5 times the load. Does it hold?", 0.5], ["does it hold if the load is raised from 1.5 to 2 times the load?", 2]] as [string, number][]) {
    const level = askedLevel(words);
    assert.deepEqual([level.low, level.times], [undefined, times], words);
  }
  assert.match(ask("is it still elastic if I lower the load from 3 to 1.2 times the load?", "repair").heading, /^Yes, by hand: still elastic at 120 N\/mm/);
});

test("the answer to a range says both ends", () => {
  const coupon = ask("does it hold at 1.5 to 0.5 times the load?"), plate = ask("does it hold at 1.5 to 2 times the load?", "plate-results");
  assert.equal(coupon.heading, "No, it fails in tension at 1.5 × the load");
  assert.match(coupon.lines[0], /^At 0\.5 × the load the coupon holds: /);
  assert.equal(plate.heading, "No, it fails at 2 × the load");
  assert.match(plate.lines[0], /^At 1\.5 × the load the plate holds: /);
});

test("the repair page answers a range at its larger end too", () => {
  assert.match(ask("is it still elastic at 3 to 1.2 times the load?", "repair").heading, /^No, by hand: past its elastic limit at 300 N\/mm/);
});

test("ways a ply fails named together, and a loading left out that the result holds none of, are answered; another loading is not", () => {
  for (const words of ["Does it fail in tension or shear?", "Does it fail in compression or shear?", "Does it fail in either tension or shear?", "Does it hold without the bending?", "Does it hold with bending excluded?", "Does it hold without the compression?"]) assert.match(ask(words).heading, /holds in tension at 1 mm/, words);
  for (const words of ["Does it fail in peel or shear?", "Does it hold when it is pushed?", "Does it hold when it is bent by hand?", "Does it hold in tension or compression?", "Does it hold with the bending counted?", "Does it hold without bending?", "Does it hold without buckling?", "Does it hold in bending, the tension excluded?", "Does it hold without the bending under a bending moment?", "Does it hold without the bending and with bolts?"]) assert.match(ask(words).heading, /^This result is for /, words);
  assert.equal(otherLoading("Does it hold without the bending?", ["tension"], false), "bending"); // a laminate that is not symmetric bends as it is pulled
});
