/** One reader of a stated factor of safety for every page (`lib/factor-words.ts`, ADR-0136 amendment 14), and the level a question names
 * taken from it (ADR-0099 amendment 22): one number is that factor, and a range, two factors or one that is not sure is asked about. */
import assert from "node:assert/strict";
import { test } from "node:test";
import { askedLevel, askForNumber, levelInFigures, withoutFactors } from "../lib/asked-level";

test("a factor of safety is read as one number, however it is written", () => {
  for (const [words, value] of [["a 3:1 safety factor", 3], ["a safety factor of 3:1", 3], ["a safety factor of three to one", 3], ["a three and a half safety factor", 3.5], ["an FOS of four", 4], ["SF 2 1/2", 2.5],
    ["a safety factor of at least two", 2]] as const) {
    const level = askedLevel(`does it hold with ${words}?`);
    assert.deepEqual([level.safety, level.times, level.unread], [value, value, null], words);
    assert.match(levelInFigures(`does it hold with ${words}?`), new RegExp(` of ${value}\\?`), words);
    assert.doesNotMatch(withoutFactors(`does it hold with ${words}?`), /\d|two|three|four/, words);
  }
});

test("a range, two factors or one put right is asked about, never judged at one of them", () => {
  for (const words of ["a safety factor of 1.5 to 2", "a safety factor between 1.5 and 2", "a safety factor of two or three", "a safety factor of 1.5-2", "a safety factor of 2 against yield and 3 against failure",
    "a safety factor of 2. No, 3."]) {
    const level = askedLevel(`does it hold with ${words}`);
    assert.equal(level.safety, null, words);
    assert.match(askForNumber(level) ?? "", /^Which factor of safety do you mean by/, words);
  }
});

test("a load, a size or a count beside the name is no factor", () => {
  for (const words of ["what is the safety factor at 50 kN?", "what is the safety factor?", "is it ok without a safety factor?", "which ply has the lowest safety factor?"]) assert.equal(askedLevel(words).unread, null, words);
});
