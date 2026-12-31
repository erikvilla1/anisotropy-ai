/** Whether a figure is a load or a fracture energy, as the engineer answers it on the pages of the joints (ADR-0184 amendment 63, ADR-0236 amendment 22). */
import { test } from "node:test";
import assert from "node:assert/strict";
import { answeredAsk } from "../lib/bolted";
import { answeredBack } from "../lib/kept-plans";
import { loadOrEnergy, onlyEnergies } from "../lib/load-or-energy";
import type { KindFlow } from "../lib/plan-kinds";
import { leftUnanswered, unreadLines } from "../lib/proposals";

const ONE = "Is 90 N/mm the load, or a fracture energy?", MANY = "Are 90 N/mm and 0.5 N/mm the loads, or fracture energies?";
const ASK = "Fracture energies of 268 and 780 J/m2 at 90 N/mm.";

test("the answer names the figure that was asked of", () => {
  for (const say of ["the load", "It's the load.", "That is the applied load", "load"]) assert.equal(loadOrEnergy(ONE, say), "90 N/mm is the load.", say);
  for (const say of ["a fracture energy", "it is the toughness", "GIc", "an energy release rate"]) assert.equal(loadOrEnergy(ONE, say), "90 N/mm is a fracture energy.", say);
  assert.equal(loadOrEnergy(MANY, "fracture energies"), "90 N/mm and 0.5 N/mm are fracture energies.");
  assert.equal(loadOrEnergy(ONE, "the load. Does it hold?"), "90 N/mm is the load. Does it hold?");
});

test("another answer, or an answer to another question, is left as it is written", () => {
  for (const say of ["the load at the edge", "make it 40 mm long", "the load is 300 N/mm", ""]) assert.equal(loadOrEnergy(ONE, say), null, say);
  assert.equal(loadOrEnergy("Which adherend is 2 mm thick?", "the load"), null);
});

test("the bolted joint's next message carries it, and a value asked for still goes under its name", () => {
  assert.equal(answeredAsk(ASK, [], "the load", ONE), `${ASK} 90 N/mm is the load.`);
  assert.equal(answeredAsk(ASK, ["the load"], "a fracture energy", ONE), `${ASK} 90 N/mm is a fracture energy.`);
  assert.equal(answeredAsk("One row", ["the spacing"], "36 mm", "How far apart are the bolts?"), "One row. The spacing: 36 mm");
});

test("the bonded joint's next message carries it, from a plan's own card or the card of a request with several", () => {
  const flow = (question: string | null) => ({ stage: "waiting", answers: {}, plan: { state: question ? "question" : "proposed", question, ask: ASK } }) as unknown as KindFlow;
  assert.equal(answeredBack(ASK, [{ role: "said" }, { role: "plan", flow: flow(ONE) }], "the load"), `${ASK} 90 N/mm is the load.`);
  assert.equal(answeredBack(ASK, [{ role: "request", flows: { 1: flow(null), 2: flow(ONE) } }], "a fracture energy"), `${ASK} 90 N/mm is a fracture energy.`);
  assert.equal(answeredBack(ASK, [{ role: "plan", flow: flow("Which adhesive is it?") }], "the load"), `${ASK} the load`);
  assert.equal(answeredBack(ASK, [], "FM 300"), `${ASK} FM 300`);
});

test("a message of a fracture energy alone is no fault, and one beside a request stays on its card", () => {
  const energy = { quote: "GIc = 0.3 N/mm", reason: "fracture_energy" as const };
  assert.equal(onlyEnergies({ state: "refused", unread: [energy] }), true);
  assert.equal(onlyEnergies({ state: "refused", unread: [energy, { quote: "a wing", reason: "not_offered" }] }), false);
  assert.equal(onlyEnergies({ state: "refused", unread: [] }), false);
  assert.equal(onlyEnergies({ state: "proposed", unread: [energy] }), false);
  assert.match(JSON.stringify(unreadLines(leftUnanswered([energy]))), /GIc = 0\.3 N\/mm/);
});
