import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { StudioError } from "../lib/studio-api";
import {
  nacaOutline, readWingShapeMap, readWingShapePreview, sizeOf, summaryRows, summaryWords, surfaceAt, typedAt, typedChange, wingApplicable, wingSendHeld, wingSketch, wingWords,
} from "../lib/cad-wing";
import { routeWingCadAsk, wingCadAnswer, wingCadExamples, wingSizesNamed } from "../lib/cad-wing-chat";

// The wing on the CAD page (ADR-0156): the wing's shape map and its previews as the API answered them for the example wing (the MCP
// server's fixture, which api/tests/test_wing_shape_api.py holds to the API), what the page shows of them, and what it sends.

type Fixture = { read: unknown; previews: { name: string; changes: unknown[]; answer: unknown }[] };
const FIXTURE: Fixture = JSON.parse(readFileSync(new URL("../mcp-server/tests/fixtures/wing-shape.json", import.meta.url), "utf8"));
const preview = (name: string) => readWingShapePreview({ ...(FIXTURE.previews.find((p) => p.name === name)!.answer as object) });
const shape = readWingShapeMap(FIXTURE.read);

test("the example wing reads with its sizes, its ribs one by one and its hand calculation, in the API's own numbers", () => {
  assert.equal(shape.template, "wing");
  assert.equal(shape.units.length, "m");
  assert.equal(sizeOf(shape, "half_span")?.value, 2);
  assert.equal(sizeOf(shape, "span")?.derived, "twice the half span: a change of it changes the half span");
  assert.equal(sizeOf(shape, "front_spar")?.fromLeadingEdge, 0.1125);
  assert.deepEqual(shape.ribs?.ribs.map((r) => [r.rib, r.at, r.where]), [[1, 0, "root"], [2, 0.5, null], [3, 1, null], [4, 1.5, null], [5, 2, "tip"]]);
  assert.equal(shape.judged?.state, "pass");
  assert.equal(wingWords(shape), "2 m half span, 0.45 m chord, NACA 2412, spars at 25 % and 65 % of the chord, 5 ribs.");
  assert.equal(summaryWords(shape.summary), "Lowest margin +0.059: skin plies, case 6 (Positive high angle of attack); mass 2.23 kg; tip deflection 207.7 mm.");
  assert.equal(wingSendHeld(shape, 0), null);
  assert.match(wingSendHeld(shape, 1) ?? "", /^Apply the change shown first\./);
});

test("a shape the page cannot read is a plain refusal, never a half-drawn wing", () => {
  assert.throws(() => readWingShapeMap({ template: "coupon" }), (e: unknown) => e instanceof StudioError && e.message === "The wing's shape could not be read. Try again.");
  assert.throws(() => readWingShapePreview({ ok: true }), (e: unknown) => e instanceof StudioError && e.message === "The preview could not be read. Try again.");
});

test("a preview carries the wing after, its lines, and the hand calculation before and after; a refused or failing one cannot be applied", () => {
  const wider = preview("wider");
  assert.deepEqual(wider.done, ["Chord (m): 0.45 → 0.5 (500 mm)"]);
  assert.equal((wider.wing.geometry as Record<string, unknown>).chord, 0.5);
  assert.equal(wingApplicable(wider), true);
  assert.deepEqual(summaryRows(wider.before, wider.after)[0], { label: "Lowest margin", before: "+0.059", after: summaryRows(wider.before, wider.after)[0].after });
  assert.equal(wingApplicable(preview("rear-spar-far-aft")), false); // the check refuses the wing: a web with no height
  assert.equal(wingApplicable(preview("root-rib")), false); // refused by the API
  assert.equal(preview("root-rib").refused[0].reason.startsWith("rib 1 is the root's"), true);
});

test("the drawing is the shape's own sizes: half span, chord, spars and ribs as shares, nothing worked out from another size", () => {
  const sketch = wingSketch(shape)!;
  assert.deepEqual([sketch.halfSpan, sketch.chord, sketch.airfoil, sketch.spars, sketch.ribs, sketch.caps], [2, 0.45, "naca-2412", [0.25, 0.65], [0, 0.25, 0.5, 0.75, 1], null]);
  assert.deepEqual(wingSketch(preview("rib-moved").shape)?.ribs, [0, 0.25, 0.4, 0.75, 1]);
  // a symmetric section is the same above and below; a cambered one is higher above than it is deep below
  const sym = nacaOutline("naca-0012");
  assert.ok(Math.abs(surfaceAt(sym.upper, 0.3) + surfaceAt(sym.lower, 0.3)) < 1e-9);
  assert.ok(Math.abs(surfaceAt(sym.upper, 0.3) - 0.06) < 0.001); // 12 % thick, at its thickest near 30 % of the chord
  const cambered = nacaOutline("naca-2412");
  assert.ok(surfaceAt(cambered.upper, 0.4) > -surfaceAt(cambered.lower, 0.4));
});

test("a value typed in the tree is sent as typed, with its unit; a spar in % of the chord; the airfoil by its four digits", () => {
  const chord = sizeOf(shape, "chord")!, front = sizeOf(shape, "front_spar")!, airfoil = sizeOf(shape, "airfoil")!;
  assert.deepEqual(typedChange(chord, "500 mm"), { change: { action: "set", size: "chord", value: "500", unit: "mm" } });
  assert.deepEqual(typedChange(chord, "0.5"), { change: { action: "set", size: "chord", value: "0.5" } });
  assert.deepEqual(typedChange(front, "22 %"), { change: { action: "set", size: "front_spar", value: "22", unit: "%" } });
  assert.deepEqual(typedChange(airfoil, "4415"), { change: { action: "set", size: "airfoil", value: "naca-4415" } });
  assert.deepEqual(typedChange(airfoil, "NACA 4415"), { change: { action: "set", size: "airfoil", value: "naca-4415" } });
  assert.deepEqual(typedChange(airfoil, "clark y"), { reason: "Give a NACA four-digit airfoil, such as 2412." });
  assert.deepEqual(typedChange(chord, "wide"), { reason: "Type a number." });
  assert.deepEqual(typedAt("1200 mm"), { at: "1200", unit: "mm" });
  assert.deepEqual(typedAt("40 %"), { at: "40", unit: "%" });
  assert.equal(typedAt("at the tip"), null);
});

test("the assistant names a size outright before a direction: “the chord longer” is the chord, “longer” alone the half span", () => {
  assert.deepEqual(wingSizesNamed("make the chord longer", shape), ["chord"]);
  assert.deepEqual(wingSizesNamed("make the wing longer", shape), ["half_span"]);
  const ask = routeWingCadAsk("make the chord longer", shape, { pending: false });
  assert.equal(wingCadAnswer(ask, shape).heading, "How much longer?");
});

test("the assistant's examples are in the wing's own unit", () => {
  const us = { ...shape, units: { system: "US", length: "in" } };
  assert.ok(wingCadExamples(us).includes("“chord 18 in”"));
  assert.ok(wingCadExamples(shape).includes("“chord 500 mm”"));
});
