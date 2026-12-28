/** Which figures per width of a message are a fracture energy's, and so no load's (ADR-0136 amendment 18). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { energyFigures, mayBeEnergy, withoutEnergies } from "../lib/fracture-energy";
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
    ["Gf = 0.3 N/mm", ["0.3 N/mm"]],
    ["GIc and GIIc are 0.3 N/mm and 1.2 N/mm", ["0.3 N/mm", "1.2 N/mm"]],
    ["the toughness is 0.3 N/mm in peel and 1.2 N/mm in shear", ["0.3 N/mm", "1.2 N/mm"]],
    ["the energy release rate G is 0.3 N/mm", ["0.3 N/mm"]],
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
    ["GF skin, 300 N/mm", []],
    ["with the high toughness film, 300 N/mm", []],
    ["the energy absorbing floor puts 300 N/mm into the skin", []],
    ["FM 300 has high peel strength, and the skin has 300 N/mm", []],
    ["toughness was checked, so now 300 N/mm", []],
    ["max energy state is 300 N/mm", []],
    ["loaded to 300 N/mm for toughness", []],
    ["a 300 N/mm toughness panel", []],
    ["GIc 0.3 N/mm, 300 N/mm", ["0.3 N/mm"]],
    ["GIc=0.3, GIIc=1.2, 300 N/mm", []],
    ["GIc 0.3 N/mm and 300 N/mm on the skin", ["0.3 N/mm"]],
  ] as const) assert.deepEqual(claimed(text), figures, text);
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
