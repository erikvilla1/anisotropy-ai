import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { putRepairHandoff, readRepairConfirmed, readRepairReading, readsAsRepair, showsRepair, takeRepairHandoff } from "../lib/repair-reading";
import { readReading, showsCard } from "../lib/reading";

// ADR-0254 amendment 1: a whole repair message on one card. The fixtures are the API's own answers (api/tests/test_repair_card.py writes them).
const fixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/repair-reading-${name}.json`, "utf8"));

test("a whole repair is read as the API answers it, its fields in the card's order and the repair drawn", () => {
  const read = readRepairReading(fixture("on-top"));
  assert.ok(showsRepair(read) && read.card.ready);
  const names = read.card.fields.map((f) => f.name);
  assert.deepEqual(names.slice(0, 3), ["kind", "laminate", "damage"]);
  assert.ok(!names.includes("cover"), "a field nothing was said of has no row");
  assert.ok(read.card.drawing && "repair" in read.card.drawing);
  const scarf = readRepairReading(fixture("scarf"));
  assert.ok(showsRepair(scarf) && scarf.card.drawing && "scarf" in scarf.card.drawing);
});

test("a repair's card is no plate's, and a plate's is no repair's", () => {
  assert.equal(showsCard(readReading(fixture("on-top"))), false);
  assert.equal(readRepairReading(JSON.parse(readFileSync("tests/fixtures/planner/reading-proposed.json", "utf8"))), null);
});

test("an open reading holds every missing thing at once and no drawing", () => {
  const read = readRepairReading(fixture("open"));
  assert.ok(showsRepair(read));
  assert.equal(read.card.ready, false);
  assert.equal(read.card.drawing, null);
  assert.ok(read.card.needs.length >= 2);
});

test("a confirmed repair is left for its own page alone, once, with an answer for each question", () => {
  const confirmed = readRepairConfirmed(fixture("scarf-confirmed"));
  assert.ok(confirmed && confirmed.page === "scarf" && confirmed.answers.length === 3 && confirmed.answers.every((a) => a.words));
  const held = new Map<string, string>();
  const storage = { getItem: (k: string) => held.get(k) ?? null, setItem: (k: string, v: string) => void held.set(k, v), removeItem: (k: string) => void held.delete(k) };
  assert.ok(putRepairHandoff(storage, { statement: "a scarf", confirmed }));
  assert.equal(takeRepairHandoff(storage, "repair"), null, "the other page leaves it");
  assert.equal(takeRepairHandoff(storage, "scarf")?.statement, "a scarf");
  assert.equal(takeRepairHandoff(storage, "scarf"), null);
  assert.equal(putRepairHandoff(null, { statement: "", confirmed }), false);
});

test("a message goes to the reader when it states sizes and something mended, and the reader says the rest", () => {
  for (const said of ["We patched a 40 mm hole in a 2 mm skin with 6 plies bonded on. What margin at 200 N/mm?", "Repair: 8-ply skin, 0.2 mm plies, flush scarf 20:1, load 150 N/mm",
    "My laminate is 3 mm thick and was scarfed at 30 to 1. What load does it carry?"]) assert.ok(readsAsRepair(said), said);
  const bank = JSON.parse(readFileSync("tests/assistant-questions/repair-reading.json", "utf8")).questions as { ask: string; live: { repair: object } }[];
  for (const { ask, live } of bank) if (Object.keys(live.repair).length) assert.ok(readsAsRepair(ask), ask); // whatever a message calls its patch
  for (const said of ["What is a scarf repair?", "A square plate 300 mm by 300 mm, [0/90]s, under 2 kPa", "Repair with 6 bolts of 5 mm in two rows through a 2 mm patch"]) assert.ok(!readsAsRepair(said), said);
});
