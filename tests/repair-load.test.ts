/** A bare number is a load only with a load's unit or the word load beside it, and never in a sentence that speaks of a factor (ADR-0136
 * amendment 14): "use 1.5 each for heat and for the fitting as a factor of safety" set the load to 1.5. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { readRepairAsk, type RepairAsk } from "../lib/repair-chat";

const CASES = JSON.parse(readFileSync(new URL("./fixtures/repair/numbers-as-loads.json", import.meta.url), "utf8")) as { no_load: string[]; asked: string[]; load: [string, number][] };
const load = (ask: RepairAsk): number | null => ask.route === "repair-change" ? (ask.change?.action === "set" && ask.change.quantity === "load" ? ask.change.value : null)
  : ask.route === "repair-result" ? ask.load?.value ?? null : ask.route === "repair-sweep" ? ask.sweep?.load ?? null : null;

test("no factor is read as a load", () => {
  for (const message of CASES.no_load) assert.equal(load(readRepairAsk(message)), null, message);
});
test("a bare number that is not said to be a load is asked about, and none is used", () => {
  for (const message of CASES.asked) {
    const ask = readRepairAsk(message);
    assert.equal(load(ask), null, message);
    assert.ok(ask.route === "repair-result" ? ask.unread : (ask.route === "repair-change" || ask.route === "repair-sweep") && ask.asks || ask.route === "repair-unread", message);
  }
});
test("a load said with its unit or with the word load is read, a factor beside it or not", () => {
  for (const [message, value] of CASES.load) assert.equal(load(readRepairAsk(message)), value, message);
});
test("a number that may be a factor is asked about after a load too", () => {
  const before = readRepairAsk("does it stay elastic at 100 N/mm?");
  assert.equal(load(readRepairAsk("and at 250?", "flush", before)), 250);
  assert.equal(load(readRepairAsk("and with 1.5?", "flush", before)), null);
});
test("a question beside a factor is answered with it, not taken for a change", () => {
  for (const [message, factor] of [["The plate is already cut, so use a factor of safety of 1.5. What is the largest load it can carry?", 1.5], ["The hole is already cut, so use a factor of safety of 1.5. What is the largest load it can carry?", 1.5],
    ["Use a factor of safety of 1.25 and a further factor of safety of 1.2 for heat. What is the largest load it can carry?", "named"]] as const) {
    const ask = readRepairAsk(message);
    assert.ok(ask.route === "repair-result" && ask.topic === "carries" && ask.safety === factor, `${message} ${JSON.stringify(ask)}`);
  }
  const kept = readRepairAsk("Make each step longer. Use a factor of safety of 2. What is the largest load it can carry?");
  assert.ok(kept.route === "repair-change" && kept.asks, JSON.stringify(kept));
});
