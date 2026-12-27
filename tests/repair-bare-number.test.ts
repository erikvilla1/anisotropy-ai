/** A bare number is a load only with a load's unit or the word load beside it, and never in a sentence that speaks of a factor (ADR-0136
 * amendment 14): "use 1.5 each for heat and for the fitting as a factor of safety" set the load to 1.5. */
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { readRepairAsk, repairAnswer, type RepairAsk, type RepairHeld } from "../lib/repair-chat";
import { messagesOf } from "../lib/repair-factor";
import { recordOf } from "../lib/repair-safety";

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
    assert.ok(ask.route === "repair-result" ? ask.unread || recordOf(ask.safety).unread : (ask.route === "repair-change" || ask.route === "repair-sweep") && ask.asks || ask.route === "repair-unread", message);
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
test("“is it still elastic at 200?” is a load where no factor is spoken of in the conversation, and is asked about once one is", () => {
  const at = (message: string, talk?: string[]) => load(readRepairAsk(message, "flush", undefined, talk));
  assert.equal(at("is it still elastic at 200?", []), 200);
  assert.equal(at("is it past its elastic limit at 1,200?", ["What is the peak shear?"]), 1200);
  assert.equal(at("what bondline keeps it elastic at 260", []), 260);
  for (const spoken of ["Use a factor of 2.", "What margin do we keep?", "Allow 1.5 for heat.", "FS 2"]) assert.equal(at("is it still elastic at 200?", [spoken]), null, spoken);
  assert.equal(at("is it still elastic at 200?"), null, "a caller without the conversation asks");
  // a number that may be a multiple, a temperature, a life or a second value is no load
  for (const message of ["does it stay elastic at 1.5?", "is it still elastic at 20?", "is it still elastic at 80 degrees?", "is it still elastic at 200 °C?", "is it still elastic at 200 C?", "is it still elastic at 200 kelvin?",
    "is it still elastic at 200 with 1.5 on heat?", "is it still elastic at 200 with a factor of safety of 2?", "is it still elastic at 200 and at 300?", "will it hold at 250?", "smallest step length that stays elastic at 260 cycles"]) assert.equal(at(message, []), null, message);
});
test("a load's unit is never dropped: it is written in the engine's unit where it is a load per width, else asked about", () => {
  const set = (unit: string, value = "2") => { const ask = readRepairAsk(`Set the load to ${value} ${unit}`); return ask.route === "repair-change" && ask.change?.action === "set" ? [ask.change.value, ask.change.unit] : null; };
  for (const [unit, value, engine] of [["N/mm", 2, "N/mm"], ["kN per metre", 2, "kN/m"], ["kN/m of width", 2, "kN/m"], ["newtons per millimetre", 2, "N/mm"], ["N/cm", 0.2, "N/mm"], ["kN/cm", 200, "N/mm"], ["MN/m", 2, "kN/mm"],
    ["kN·m⁻¹", 2, "kN/m"], ["N mm^-1", 2, "N/mm"], ["N / mm", 2, "N/mm"], ["pounds per inch", 2, "lb/in"], ["kip/ft", 166.666666667, "lb/in"], ["kN/in", 78.7401574803, "N/mm"], ["kgf/mm", 19.6133, "N/mm"]] as const) assert.deepEqual(set(unit), [value, engine], unit);
  assert.deepEqual(set("kN per metre", "1,200"), [1200, "kN/m"]);
  for (const unit of ["kN", "N", "kip", "lb", "newtons", "kN over 25 mm", "N per unit width", "kg", "kg/mm", "k", "kN/m2", "kN/m²", "N/mm/mm", "N/mm3", "MPa", "kNm", "N·m", "kN/ply", "mN/mm", "tonnes/m"]) assert.equal(set(unit), null, unit);
  const force = readRepairAsk("Set the load to 2 kN");
  assert.ok(force.route === "repair-change" && force.asks && force.problem?.startsWith("“2 kN” is a whole force"), JSON.stringify(force));
  for (const message of ["Set the load to 2 kN and the step length to 10 mm", "Set the step length to 10 mm and the load to 2 kN"]) { const both = readRepairAsk(message); assert.ok(both.route === "repair-change" && !both.change && both.asks, message); }
});
test("a factor in a message kept only in its words counts, and so does the reply to the page's question of it", () => {
  const kept = (id: number, role: string, ...said: string[]) => ({ id, role: "kept", kept: { id: String(id), page: "repair", at: "", role, said: said.map((text) => ({ kind: "text" as const, text })) } });
  assert.deepEqual(messagesOf([kept(1, "user", "The factor of safety is 2."), kept(2, "assistant", "Not a message I can read yet"), { id: 3, role: "user", text: "And now?" }]), ["The factor of safety is 2.", "And now?"]);
  assert.deepEqual(messagesOf([kept(1, "assistant", "Which factor of safety?", "State it as one number."), kept(2, "user", "3")]), ["a factor of safety of 3"]);
  assert.deepEqual(messagesOf([kept(1, "assistant", "Is 4 the factor of safety?"), kept(2, "user", "yes")]), ["a factor of safety of 4"]);
});
test("a factor said alone that is not read is asked for, and its reply answers no question before it", () => {
  for (const message of ["Use a load factor of 1.5", "Make the load factor 1.5", "Use a factor of 1.5 and 1.2 for heat", "a knock-down of 0.8 for heat"]) {
    const ask = readRepairAsk(message), said = repairAnswer(ask, {} as RepairHeld);
    assert.equal(ask.route, "repair-unread", message); // so that a model that reads here still plans it
    assert.deepEqual([said.kind, said.heading, said.data.factor, said.data.questions], ["ask", "Which factor of safety?", null, []], message);
  }
  assert.equal(repairAnswer(readRepairAsk("banana"), {} as RepairHeld).kind, "redirect");
});
