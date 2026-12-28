/** Which figures per width of a message are a fracture energy's, and so no load's (ADR-0136 amendment 18). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { energyFigures, withoutEnergies } from "../lib/fracture-energy";
import { levelNamed } from "../lib/asked-level";

const claimed = (text: string) => energyFigures(text).map(({ start, end }) => text.slice(start, end));

test("a figure its words give to a fracture energy is one, before its name, behind it and in a list", () => {
  for (const [text, figures] of [
    ["set the peel fracture energy to 0.3 N/mm", ["0.3 N/mm"]],
    ["with GIc = 0.3 N/mm, is it still elastic?", ["0.3 N/mm"]],
    ["GIc is 0.3 N/mm and GIIc is 1.2 N/mm", ["0.3 N/mm", "1.2 N/mm"]],
    ["Change G1c from 0.3 N/mm to 0.2 N/mm", ["0.3 N/mm", "0.2 N/mm"]],
    ["an adhesive with 0.3 N/mm of toughness", ["0.3 N/mm"]],
    ["the critical strain energy release rate in shear is 1.2 kN/m", ["1.2 kN/m"]],
    ["peel strength 5 N/mm", ["5 N/mm"]],
  ] as const) assert.deepEqual(claimed(text), figures, text);
});

test("a load beside a fracture energy stays a load", () => {
  for (const [text, figures] of [
    ["is it still elastic at 200 N/mm?", []],
    ["with that toughness, is it fine at 200 N/mm?", []],
    ["with a fracture energy of 0.3 N/mm, does it carry 200 N/mm?", ["0.3 N/mm"]],
    ["the toughness is low; the load is 200 N/mm", []],
    ["set the fracture energy to 0.3 N/mm and the load to 200 N/mm", ["0.3 N/mm"]],
    ["does the peel reach its strength at 700 N/mm?", []],
  ] as const) assert.deepEqual(claimed(text), figures, text);
  assert.equal(withoutEnergies("with GIc = 0.3 N/mm, is it elastic at 200 N/mm?"), "with GIc = , is it elastic at 200 N/mm?");
});

test("the reader of an asked load, shared by the pages, takes no fracture energy for one", () => {
  assert.deepEqual(levelNamed("does it hold with a toughness of 0.3 N/mm?").quantities, []);
  assert.equal(levelNamed("does it hold at 200 N/mm?").quantities.length, 1);
});
