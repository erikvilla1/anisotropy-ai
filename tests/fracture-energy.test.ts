/** Which figures per width of a message are a fracture energy's, and so no load's (ADR-0136 amendment 18). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { energyFigures, mayBeEnergy, withoutEnergies } from "../lib/fracture-energy";
import { levelNamed } from "../lib/asked-level";

const claimed = (text: string) => energyFigures(text).map(({ start, end }) => text.slice(start, end));

test("a figure its words give to a fracture energy is one, and a load beside it stays a load, as the API reads them", () => {
  const { cases } = JSON.parse(readFileSync("tests/fixtures/fracture-energy.json", "utf8")) as { cases: { text: string; energies: string[] }[] };
  assert.ok(cases.length > 30);
  for (const { text, energies } of cases) assert.deepEqual(claimed(text), energies, text);
  assert.equal(withoutEnergies("with GIc = 0.3 N/mm, is it elastic at 200 N/mm?"), "with GIc = , is it elastic at 200 N/mm?");
});

test("the reader of an asked load, shared by the pages, takes no fracture energy for one", () => {
  assert.deepEqual(levelNamed("does it hold with a toughness of 0.3 N/mm?").quantities, []);
  assert.equal(levelNamed("does it hold at 200 N/mm?").quantities.length, 1);
});

test("a figure that may be either is told apart from a load that stands alone", () => {
  assert.equal(mayBeEnergy("still elastic if the toughness, after ageing, is 0.3 N/mm?"), "0.3 N/mm");
  for (const text of ["is it still elastic at 200 N/mm?", "GIc is 0.3 N/mm", "with that toughness, is it fine at 200 N/mm?"]) assert.equal(mayBeEnergy(text), null, text);
});
