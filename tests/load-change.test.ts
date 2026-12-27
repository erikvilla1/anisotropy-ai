import assert from "node:assert/strict";
import { test } from "node:test";
import { askedLevel, askForNumber, quantitiesIn } from "../lib/asked-level";
import { changeOfLoad } from "../lib/load-change";

// A change of load is a difference from the load held, never a load (ADR-0099 amendment 20; register VR-772)
const read = (words: string) => { const [q] = quantitiesIn(words); assert.ok(q, words); return changeOfLoad(words, q.at, q.end); };
const ADDED = ["Does it hold if I raise the load by 5 kN?", "if the load goes up by about 5 kN", "if the load is increased by 5 kN", "if I raise the load 5 kN", "if the load goes up 5 kN", "with the load 5 kN higher", "with 5 kN more", "with 5 kN more load", "with an extra 5 kN",
  "with another 5 kN", "with the load plus 5 kN", "at the load + 5 kN", "if I add 5 kN", "with 5 kN on top", "with 5 kN more than now", "with 5 kN more than the load", "with a 5 kN increase", "with an increase of 5 kN", "with an increase in load of 5 kN", "at 5 kN above the limit load", "5 kN over the limit", "if the load is up by 5 kN", "if I raise the load by up to 5 kN", "if I increase the pull by 0.5 mm",
  "if I bump the load up by 40 N/mm", "if I put 5 kN more on it", "if I pull 5 kN harder", "if the pressure rises by 10 kPa", "with 5 kN of load added"];
const TAKEN = ["if I reduce the load by 5 kN", "if the load drops by 5 kN", "if I take 40 N/mm off the load", "if I take 40 N/mm off", "with 5 kN less", "with the load minus 5 kN", "with 5 kN removed", "if I lower the load 5 kN", "with a 5 kN reduction", "with a drop of 5 kN", "at 5 kN below the load", "5 kN under the limit load", "if I bring the load down by 5 kN"];
const LOADS = ["Does it hold 5 kN?", "Does it hold at 5 kN?", "if I raise the load to 5 kN", "if the load goes up to 5 kN", "if I pull it by 0.5 mm", "if I stretch it by 0.5 mm", "if the grips move by 0.5 mm", "Can it take 5 kN?", "with a load of 5 kN", "with 5 kN or more", "with more than 5 kN", "with less than 5 kN",
  "with up to 5 kN", "loaded by 5 kN", "a force of 5 kN on it", "if I increase the load from 5 kN to 12 kN", "is a lower load of 5 kN fine", "Does it hold 5 kN and by how much?", "with 5 kN over the width", "if I put 5 kN on it", "if it takes 5 kN", "is 5 kN more than it can take?", "is 5 kN less than the limit?", "Does it hold 5 kN under tension?", "at 5 kN under a pull", "Is it safe at the lower 5 kN load?", "when the load exceeds 5 kN", "Is 5 kN below the failure load?", "at 5 kN under limit load", "at 5 kN under this load case", "The load is 5 kN under tension.", "Does it hold up 5 kN?", "The part must hold up 5 kN", "when I increase the pull up to 5 kN", "when the load is raised up to 5 kN", "The load is increased up to 5 kN", "with a load of 5 kN off centre", "when loaded to 5 kN off axis", "if I apply 5 kN"];
for (const words of ADDED) test(`added: ${words}`, () => assert.equal(read(words), 1));
for (const words of TAKEN) test(`taken off: ${words}`, () => assert.equal(read(words), -1));
for (const words of LOADS) test(`a load: ${words}`, () => assert.equal(read(words), null));

test("a question at a load changed by an amount is judged at no level, and is asked for the load it comes to", () => {
  const level = askedLevel("Does it hold if I raise the load by 5 kN?");
  assert.deepEqual([level.unread, level.quantities], ["5 kN more", []]);
  assert.match(askForNumber(level)!, /^“5 kN more” is a change/);
  assert.equal(askedLevel("Does it hold if I take 40 N\/mm off the load?").unread, "40 N/mm less");
  assert.equal(askedLevel("Does it hold if I raise the load by 10%?").times, 1.1);
  assert.equal(askedLevel("Does it hold if I raise the load to 5 kN?").unread, null);
});
