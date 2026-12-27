/** The one rule that no number of a text is dropped without a word (ADR-0136 amendment 15). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { markTaken, numbersLeft } from "../lib/numbers-left";

const left = (text: string, ...used: string[]) => numbersLeft(text, used.map((u) => ({ start: text.indexOf(u), end: text.indexOf(u) + u.length })), "load").map((n) => n.text);

test("a number that was not used is left, in figures and in words, whatever sign joins it", () => {
  for (const [text, want] of [["at 100 N/mm times 3", ["3"]], ["at 100 N/mm x3", ["3"]], ["at 100 N/mm/3", ["3"]], ["at 100 N/mm (3)", ["3"]], ["at 100 N/mm plus 200", ["200"]], ["at 100 N/mm three times over", ["three"]], ["at 100 N/mm with 3 on top", ["3"]],
    ["1.5 times 3 times 100 N/mm", ["1.5", "3"]], ["twice 100 N/mm", ["twice"]], ["a third of 100 N/mm", ["a third"]], ["100 N/mm for 1000 cycles", ["1000"]], ["is it elastic at 100 N/mm?", []]] as [string, string[]][]) assert.deepEqual(left(text, "100"), want, text);
});

test("a number with its own unit, count, label or name is another thing's", () => {
  for (const text of ["the 45 degree ply at 100 N/mm", "0.2 mm of adhesive at 100 N/mm", "step 2 at 100 N/mm", "steps 2 and 3 at 100 N/mm", "100 N/mm on 3 patch plies", "100 N/mm with FM 300", "AS4/3501-6 at 100 N/mm", "[45/0/-45]2 at 100 N/mm", "nu12 = 0.3, 100 N/mm", "100 N/mm on a double lap",
    "half the bond at 100 N/mm", "is this one elastic at 100 N/mm", "the 2nd ledge at 100 N/mm", "at 100 N/mm for 3 load cases", "30 MPa at 100 N/mm"]) assert.deepEqual(left(text, "100"), [], text);
});

test("beside a factor of safety the same rule is stricter: a label is no reader, and a force, a size or a change that took the number is", () => {
  const strict = (text: string) => numbersLeft(text).map((n) => n.text.trim());
  for (const [text, want] of [["For the bond 3.", ["3"]], ["case 3", ["3"]], ["bond3", ["bond3"]], ["Double it for the bond.", ["Double"]], ["a third of the bond", ["a third"]], ["a third of the bond’s length", []], ["the shear a third of the way along the bond", ["a third"]], ["the shear at a third of the way along the bond", []], ["the third step", []], ["The bond has its own factor.", ["factor"]], ["No other factor applies.", []], ["Use that factor throughout.", []], ["The glue is a quarter weaker when hot.", ["a quarter"]], ["Add one for the glue.", ["one"]], ["Add one ply.", []], ["Apply the usual penalty for moisture.", ["penalty"]], ["What is the margin?", []], ["Reduce the glue strength for heat.", ["Reduce the glue strength"]], ["Reduce the step length.", []], ["at 100 N/mm plus 200 N/mm", []], ["3 patch plies", []], ["Make each step 15 mm", []], ["IM7/8552", []]] as [string, string[]][])
    assert.deepEqual(strict(text), want, text);
  assert.deepEqual(numbersLeft(markTaken("Make the step length 15, and 3 for the bond", (run) => run.value === 15)).map((n) => n.value), [3]);
  for (const beside of ["factor", "load"] as const) for (const run of numbersLeft("at 100 N/mm x3, and 2.5 on top", [], beside)) assert.ok(run.value === null || run.value > 0);
});
