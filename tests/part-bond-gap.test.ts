import assert from "node:assert/strict";
import { test } from "node:test";
import { readFileSync } from "node:fs";
import { gapChange, gapSize } from "../lib/part-bond-gap";

const lap = JSON.parse(readFileSync(new URL("../library/designs/single-lap-joint.json", import.meta.url), "utf8")).recipe;
const bond = (gap: number, bonded: number | null) => ({ id: "J1", is: "bonded", walls: ["W1", "W2"], gap_mm: gap, bonded_gap_mm: bonded });

test("the library's single lap joint lays its upper sheet at one named size, and a bond that asks for another gap changes it", () => {
  assert.equal(gapSize(lap), "bond_gap_mm");
  assert.deepEqual(gapChange(lap, [bond(2.2, 1.7)]), { size: "bond_gap_mm", was: 2.2, becomes: 1.7 });
  assert.equal(gapChange(lap, [bond(2.2, 2.2)]), null, "drawn right already");
  assert.equal(gapChange(lap, [bond(2.2, null)]), null, "a bond whose layups are not known yet asks for nothing");
  assert.equal(gapChange(lap, []), null);
  assert.equal(gapChange(lap, undefined), null);
});

test("two bonds that ask for one change move the one size, and two that ask for different changes move nothing", () => {
  const double = { ...lap, moves: [...lap.moves, { ...lap.moves[1], id: "third", on: { ...lap.moves[1].on, side: "b" } }] };
  assert.deepEqual(gapChange(double, [bond(2.2, 1.9), bond(2.2, 1.9)]), { size: "bond_gap_mm", was: 2.2, becomes: 1.9 });
  assert.equal(gapChange(double, [bond(2.2, 1.9), bond(2.2, 1.6)]), null);
});

test("a gap stated as a number, scaled, or at two sizes names no size to change", () => {
  const at = (gap: unknown) => ({ ...lap, moves: [lap.moves[0], { ...lap.moves[1], on: { ...lap.moves[1].on, gap_mm: gap } }] });
  assert.equal(gapSize(at(2.2)), null);
  assert.equal(gapSize(at({ size: "bond_gap_mm", times: 2 })), null);
  assert.equal(gapSize({ ...lap, moves: [lap.moves[0]] }), null, "no sheet is laid on another");
  assert.equal(gapChange(at(2.2), [bond(2.2, 1.7)]), null);
  assert.equal(gapChange(lap, [bond(2.2, -3)]), null, "a gap that would not be above zero is not drawn");
});
