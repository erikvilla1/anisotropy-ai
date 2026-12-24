import assert from "node:assert/strict";
import { test } from "node:test";
import { plyBars } from "../components/workspace/ply-plot";
import { wallBars } from "../components/workspace/wall-plot";
import { laminateVerdict } from "../lib/laminate-chat";
import type { PartMap, PartResult, PlyExtremes } from "../lib/studio-api";

/** The graphs in the band under the model (ADR-0227 amendment 3): every bar is a number the answer already has. */
const at = (value: number, element = 1) => ({ value, element });

test("a ply's bars are its largest tension and compression, or its shear, and a way it has none of has no bar", () => {
  const plies = [
    { ply: 1, angle: 45, S11: { tension: at(120, 7), compression: at(-30, 9) }, S22: { tension: at(8), compression: null }, S12: { largest: at(-41) } },
    { ply: 2, angle: 0, S11: { tension: at(900, 12), compression: null }, S22: { tension: null, compression: null }, S12: { largest: null } },
  ];
  const extremes = { basis: "gauge", plies, overall: plies[1] } as unknown as PlyExtremes;
  assert.deepEqual(plyBars(extremes, "along"), [{ ply: 1, angle: 45, values: [120, -30], element: 7 }, { ply: 2, angle: 0, values: [900], element: 12 }]); // the element of the larger, marked on the model
  assert.deepEqual(plyBars(extremes, "across").map((p) => p.values), [[8], []]);
  assert.deepEqual(plyBars(extremes, "shear").map((p) => p.values), [[-41], []]);
});

test("a wall's bar is 100 over its lowest strength ratio, the lowest marked once, and a wall with none says so", () => {
  const walls = [["W1", 2.5], ["W2", 1.25], ["W3", null], ["W4", 1.25]].map(([id, r]) => ({ id, lowest_strength_ratio: r }));
  const bars = wallBars({ walls } as unknown as PartResult, { walls: [{ id: "W1", name: "Upper skin" }] } as unknown as PartMap);
  assert.deepEqual(bars.map((b) => b.values), [[40], [80], [], [80]]);
  assert.deepEqual(bars.map((b) => b.strong), [false, true, false, false]);
  assert.match(bars[0].said, /^W1 \(Upper skin\): 40 %, strength ratio 2\.5/);
  assert.equal(bars[2].said, "W3: no strength ratio");
});

test("a laminate's answer in a sentence says whether it holds and at how many times what was stated", () => {
  const say = (facts: Record<string, unknown>, results: Record<string, unknown> = {}) => laminateVerdict({ facts, results } as unknown as Parameters<typeof laminateVerdict>[0]);
  assert.equal(say({ earliest: "tsai_wu" }, { fpf_ratio_tsai_wu: 3.207 }), "Holds: the first ply fails at 3.207 times the loads.");
  assert.equal(say({ earliest: "tsai_wu" }, { fpf_ratio_tsai_wu: 0.5 }), "Fails: the first ply fails at 0.5 times the loads.");
  assert.equal(say({ earliest: "max_stress", thermal_only: true }, { fpf_ratio_max_stress: 2 }), "Holds: the first ply fails at 2 times the temperature change.");
  assert.equal(say({ earliest: "max_stress", delta_T: -150 }, { fpf_ratio_max_stress: 2 }), "Holds: the first ply fails at 2 times the loads, the temperature change held.");
  assert.equal(say({ F1t: 2280 }), "Solved. No load was applied, so nothing fails.");
  assert.equal(say({}), "Solved. The material has no strengths, so no failure is predicted.");
});
