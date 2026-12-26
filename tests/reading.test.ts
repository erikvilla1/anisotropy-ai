import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { routeWorkspace } from "../lib/draft";
import { CONFIRMED_KEY, putConfirmed, readReading, readsAsPlate, showsCard, startsAsPart, takeConfirmed, type Confirmed } from "../lib/reading";
import { readPlanOutput } from "../lib/studio-api";
import { asksTrust } from "../lib/trust-answer";

// ADR-0233: a stated plate problem read into fields, shown to confirm before anything is set up. The fixtures are the API's own answers
// (api/tests/test_reading_setup.py writes them).
const fixture = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const PROPOSED = fixture("reading-proposed"), OPEN = fixture("reading-open");
const goes = (statement: string) => readsAsPlate(statement, routeWorkspace(statement, { modelReads: true, plates: true }));

test("a reading is read as the API answers it, its fields in the card's order", () => {
  const read = readReading(PROPOSED);
  assert.ok(showsCard(read));
  assert.deepEqual(read.card.fields.map((f) => f.name), ["size", "layup", "zero", "material", "supports", "loads", "units", "places", "asks"]);
  assert.equal(read.card.ready, true);
  assert.deepEqual(read.card.picture?.plies, ["0", "90", "90", "0"]);
  assert.deepEqual([read.card.picture?.zero, read.card.picture?.edges.x_low], ["x", "supported"]);
  assert.deepEqual(read.card.fields.find((f) => f.name === "supports")?.flags[0].choice?.options.map((o) => o.value), ["yes", "no"]);
});

test("a reading with something open cannot be confirmed and says what is needed", () => {
  const read = readReading(OPEN);
  assert.ok(showsCard(read));
  assert.equal(read.card.ready, false);
  assert.deepEqual(read.card.needs.map((n) => n.field), ["supports"]);
  assert.equal(read.card.picture?.edges.x_low, "open", "an edge nobody spoke of is not drawn as free");
});

test("a strip whose end is moved, asked for its failure load, starts as a part and shows no plate's card (ADR-0206 amendment 40)", () => {
  assert.equal(startsAsPart(readReading({ ...PROPOSED, card: { ...PROPOSED.card, past_first_ply: true } })), true);
  assert.equal(startsAsPart(readReading(PROPOSED)), false);
  assert.equal(startsAsPart(readReading({ ...PROPOSED, state: "unavailable", card: null })), false);
});

test("a state or a hold the page does not know is shown as one to look at", () => {
  const read = readReading({ ...PROPOSED, card: { ...PROPOSED.card, fields: { size: { ...PROPOSED.card.fields.size, state: "sure" } }, picture: { ...PROPOSED.card.picture, edges: { x_low: "glued" } } } });
  assert.equal(read?.card?.fields[0].state, "check");
  assert.equal(read?.card?.picture?.edges.x_low, "open");
});

test("no card where there is nothing to confirm: no model, no plate, a laminate with no edges", () => {
  assert.equal(showsCard(readReading({ ...PROPOSED, state: "unavailable", card: null })), false);
  assert.equal(showsCard(readReading({ ...PROPOSED, state: "refused", card: null, reason: "no plate" })), false);
  assert.equal(showsCard(readReading({ ...PROPOSED, card: { ...PROPOSED.card, kind: "laminate" } })), false);
  assert.equal(showsCard(null), false);
  assert.equal(readReading({ id: "x", state: "somewhere" }), null);
});

test("a layered plate stated with its sizes goes to the reader, however it is worded", () => {
  for (const statement of [
    PROPOSED.statement, OPEN.statement,
    "Consider a 500 x 250 mm graphite/epoxy panel, 8 plies of 0.13 mm, quasi-isotropic, clamped on all edges under 3 kPa. By hand calculation, how far does it deflect?",
    "A 10 in. by 20 in. laminated plate with stacking sequence (0/90)s, h = 0.04 in, is compressed along its long side with 50 lb/in.",
    "All specimens were 10 in. long by 5 in. wide with ply thickness 0.005 in. and a [45/-45]2s lay-up, pulled at 200 lb/in.",
  ]) assert.equal(goes(statement), true, statement);
});

test("what another page reads keeps its page", () => {
  for (const statement of [
    "a 300 mm coupon of IM7/8552 [0/90]2s, 25 mm wide, pull it 1 mm",
    "a flush repair of a 30 mm hole with 5 steps of 12 mm in a [0/90]4s laminate",
    "a titanium strap 100 mm long bonded to a carbon laminate 200 mm long with a 3-step lap joint",
    "a 5 m wing with a 500 mm chord, skins of 8 plies",
    "an aluminium bracket 120 mm long and 40 mm wide",
    "What is a stacking sequence?",
  ]) assert.equal(goes(statement), false, statement);
});

const store = () => {
  const kept = new Map<string, string>();
  return { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); }, kept };
};

test("a confirmed plan is left for its own project's page and taken once", () => {
  const plan = readPlanOutput(fixture("plan-proposed"));
  const left: Confirmed = { project: "p1", statement: "a plate", plan, job: null, blocked: ["a line"] };
  const tab = store();
  assert.equal(putConfirmed(tab, left), true);
  assert.deepEqual(takeConfirmed(tab, "p1"), JSON.parse(JSON.stringify(left)));
  assert.equal(takeConfirmed(tab, "p1"), null, "taken once");
  putConfirmed(tab, left);
  assert.equal(takeConfirmed(tab, "p2"), null);
  assert.equal(tab.kept.has(CONFIRMED_KEY), false);
  assert.equal(putConfirmed(null, left), false);
});

test("an answer that names what it reads keeps the place and the quantity, and no other step does", () => {
  const plan = fixture("plan-proposed");
  const read = { place: { point: "centre" }, quantity: "U3" };
  const steps = plan.steps.map((s: { tool: string }) => ({ ...s, read }));
  const got = readPlanOutput({ ...plan, steps });
  for (const s of got.steps) assert.deepEqual(s.read, s.tool === "answer" ? read : undefined);
});

test("the questions the API writes for how far a result can be trusted are ones the page answers as that", () => {
  const written = readFileSync("api/src/anisotropy_api/reading_setup.py", "utf8").match(/"[^"]*result be trusted\?"/g) ?? [];
  assert.equal(written.length, 2);
  for (const question of written) assert.ok(asksTrust(question), question);
});
