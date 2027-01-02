import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { DRAFT_KEY, draftOf, draftOutcome, draftPart, putDraft, routeWorkspace, takeDraft, withAnswer, type Draft } from "../lib/draft";
import { readsAsPlate } from "../lib/reading";
import { readPlanOutput } from "../lib/studio-api";

// ADR-0163: a first draft of a part from one sentence, sent from the start box, shown on the template's CAD page

const fixture = (name: string) => readPlanOutput(JSON.parse(readFileSync(`tests/fixtures/planner/${name}`, "utf8")));
const MODEL = { modelReads: true, plates: true };

test("a sentence that names a part a template makes and says more is drafted; a name alone, a question or another test is not", () => {
  assert.equal(draftPart("a 5 m wing, carbon skin, check it at 4 g", true), "wing"); // the plan's own example, with a span the engine can make
  assert.equal(draftPart("a coupon 300 mm long and 30 mm wide, IM7/8552 [0/90]2s, pull it 1 mm and tell me if it holds", true), "coupon");
  assert.equal(draftPart("a flush repair of a 30 mm hole with 5 steps, then follow the bond at 300 N/mm", true), "repair");
  assert.equal(draftPart("a 200 mm flat plate with a 6 mm hole, pull it 10 kN", true), "coupon"); // a plate is made on the coupon's page
  assert.equal(draftPart("a 200 mm flat plate with a 6 mm hole, pull it 10 kN", false), null, "where plates are not offered");
  assert.equal(draftPart("a wing", true), null, "a name alone opens the section as before");
  assert.equal(draftPart("I want to test some coupons", true), null);
  assert.equal(draftPart("what is the stress in a 300 mm coupon?", true), null, "a question asks about the work, not for it");
  assert.equal(draftPart("an open-hole coupon 36 mm wide, IM7/8552", true), null, "the template makes the unnotched tension coupon only");
  assert.equal(draftPart("compression test of a 140 mm coupon", true), null);
  assert.equal(draftPart("ABD matrix of a [0/90]s laminate", true), null, "a laminate problem is no part");
  // a skin, sheet or laminate said to be flat, rectangular or square is a plate too (ADR-0163 amendment 7)
  assert.equal(draftPart("a square carbon sheet 400 mm by 400 mm, [0/90]s, pressed with 2 kPa: what is the sag?", true), "coupon");
  assert.equal(draftPart("a flat glass laminate 300 by 200 mm, clamped all round, 1 kPa on it, find the deflection", true), "coupon");
  assert.equal(draftPart("a 5 m wing, carbon skin, check it at 4 g", true), "wing", "a wing's skin stays the wing's");
});

test("a bending coupon stated whole opens the coupon, never a plate drafted from the panel it is cut from (ADR-0124 amendment 2)", () => {
  const stated = "We will bend-test a strip cut from a carbon panel: 80 mm by 10 mm, on rollers 60 mm apart, pushed with 50 N. How far does it sag?";
  assert.equal(draftPart(stated, true), null);
  assert.deepEqual(routeWorkspace(stated, MODEL), { route: "workspace-open", target: "coupon" });
  const held = "A strip cut from a panel rests on two supports 60 mm apart and is pushed with 50 N. What is its deflection?";
  assert.equal(draftPart(held, true), null);
  assert.deepEqual(routeWorkspace(held, MODEL), { route: "workspace-open", target: "coupon" });
  assert.equal(draftPart("a 200 mm flat plate with a 6 mm hole, pull it 10 kN", true), "coupon"); // a plate said as a plate is still drafted
});

test("a flat plate stated with its numbers is drafted though the statement ends by asking (ADR-0163 amendment 6)", () => {
  const stated = "A glass/epoxy panel 240 mm by 480 mm, [0/90/0] of 0.3 mm plies, on simple supports all round under 3 kPa. Can I trust a shell model for it?";
  assert.equal(draftPart(stated, true), "coupon");
  assert.deepEqual(routeWorkspace(stated, MODEL), { route: "draft", page: "coupon" });
  assert.equal(draftPart(stated, false), null, "no plate is drafted where plates are not offered");
  assert.equal(draftPart("What is a 300 mm plate?", true), null, "one value is no problem stated");
});

test("the start box drafts only with a model reading; otherwise it opens the work as before", () => {
  const wing = "a 5 m wing, carbon skin, check it at 4 g";
  assert.deepEqual(routeWorkspace(wing, MODEL), { route: "draft", page: "wing" });
  assert.deepEqual(routeWorkspace(wing, { modelReads: false, plates: true }), { route: "workspace-open", target: "wing" });
  assert.deepEqual(routeWorkspace("a flush repair of a 30 mm hole with 5 steps", { modelReads: false, plates: true }), { route: "workspace-open", target: "fea" });
  assert.deepEqual(routeWorkspace("I want to test some coupons", MODEL), { route: "workspace-open", target: "coupon" });
  assert.deepEqual(routeWorkspace("Laminate", MODEL), { route: "workspace-open", target: "laminate" });
  assert.deepEqual(routeWorkspace("What is a mesh convergence study?", MODEL), { route: "workspace-pick" });
});

test("a bonded joint is no template's: its panel is not drafted as a plate, and FEA opens with the sentence for the joint's page (ADR-0184 amendment 3)", () => {
  const joint = "a titanium strap bonded to a carbon panel with a 3-step lap joint, 250 N/mm";
  assert.equal(draftPart(joint, true), null);
  assert.deepEqual(routeWorkspace(joint, MODEL), { route: "workspace-open", target: "fea" });
  assert.deepEqual(routeWorkspace(joint, { modelReads: false, plates: true }), { route: "workspace-open", target: "fea" });
  assert.deepEqual(routeWorkspace("what is a double lap joint?", MODEL), { route: "workspace-open", target: "fea" }, "the FEA assistant answers it");
  assert.equal(draftPart("a stepped lap over the damage of a 30 mm hole, 4 steps", true), "repair", "a repair's words win");
});

test("a proposed draft is read into the template, its typed changes in order and the words FEA is given", () => {
  const plan = fixture("draft-proposed.json");
  assert.equal(plan.kind, "draft");
  assert.equal(plan.project, null, "a draft names no project");
  const draft = draftOf(plan);
  assert.ok(draft);
  assert.equal(draft.template, "wing");
  assert.equal(draft.page, "wing");
  assert.deepEqual(draft.changes, [{ action: "set", size: "span", value: "5", unit: "m" }]);
  assert.equal(draft.words, "carbon skin, check it at 4 g");
  assert.deepEqual(draft.lines, ["Start from the wing template", "Span, tip to tip (m): 4 → 5, so the half span is 2.5 m", "In FEA: “carbon skin, check it at 4 g”"]);
  assert.deepEqual(draftOutcome(plan), { show: "open", draft });
  assert.equal(draft.units, "", "the template's own unit system");
  // the example's loads and ply stand open, as its own until FEA sets them (ADR-0251 amendment 3)
  assert.deepEqual(draft.held?.workedAt.map((r) => r.what), ["Flight loads", "Strength check", "Ply material"]);
  assert.match(draft.held?.workedAt[0].value ?? "", /^Gross weight 2700 N, load factor up 3\.8,/);
  assert.match(draft.held?.rest?.summary ?? "", /^Everything else the part holds \(\d+ values\)$/);
  assert.equal(draftOf({ ...plan, run_card: null })?.held, null);
});

test("a blank coupon drafted in inches starts in inches on its CAD page (ADR-0163 amendment 1)", () => {
  const plan = fixture("draft-proposed.json");
  const inches = { ...plan, steps: [{ ...plan.steps[0], line: "Start from the coupon template, stated in in, psi and lbf",
    change: { template: "coupon", page: "coupon", units: "in-psi" } }, ...plan.steps.slice(1)] };
  const draft = draftOf(inches) as Draft;
  assert.equal(draft.units, "in-psi");
  assert.equal(draft.page, "coupon");
  const kept = new Map<string, string>();
  const storage = { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v), removeItem: (k: string) => void kept.delete(k) };
  putDraft(storage, draft, 0);
  assert.equal(takeDraft(storage, "coupon", 1)?.units, "in-psi");
});

test("a question back is shown under the box and its answer goes with the sentence; a refusal says why; anything else opens as before", () => {
  const asked = fixture("draft-question.json");
  assert.deepEqual(draftOutcome(asked), { show: "question", heading: "One question first", words: "Do you mean the span tip to tip or the half span?" });
  assert.equal(withAnswer("a 2 m wing.", "tip to tip"), "a 2 m wing. tip to tip");
  const refused = { ...asked, state: "refused" as const, question: null, reason: "1 is not a number the sentence writes" };
  assert.deepEqual(draftOutcome(refused), { show: "refused", heading: "No first draft for that", words: "1 is not a number the sentence writes" });
  for (const state of ["unavailable", "capped"] as const) assert.deepEqual(draftOutcome({ ...asked, state, question: null }), { show: "as-before" });
  const proposed = fixture("draft-proposed.json");
  assert.deepEqual(draftOutcome({ ...proposed, steps: proposed.steps.filter((s) => s.tool !== "template") }), { show: "as-before" }, "no template, no draft");
});

test("a draft waits in this tab for the page it was made for, once, for ten minutes at most", () => {
  const kept = new Map<string, string>();
  const storage = { getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => void kept.set(k, v), removeItem: (k: string) => void kept.delete(k) };
  const draft = draftOf(fixture("draft-proposed.json")) as Draft;
  assert.ok(putDraft(storage, draft, 1000));
  assert.equal(takeDraft(storage, "coupon", 2000), null, "a draft for the wing's page stays for it");
  assert.ok(kept.has(DRAFT_KEY));
  assert.deepEqual(takeDraft(storage, "wing", 2000), draft);
  assert.equal(takeDraft(storage, "wing", 3000), null, "read once");
  storage.setItem(DRAFT_KEY, JSON.stringify({ at: 1000, draft: { ...draft, held: { ...draft.held, workedAt: [{ what: "Flight loads" }] } } }));
  assert.equal(takeDraft(storage, "wing", 2000)?.held, null, "a row that cannot be read takes the whole card away");
  putDraft(storage, draft, 0);
  assert.equal(takeDraft(storage, "wing", 11 * 60 * 1000), null, "the engineer has moved on");
  assert.equal(kept.has(DRAFT_KEY), false);
  storage.setItem(DRAFT_KEY, "not json");
  assert.equal(takeDraft(storage, "wing"), null);
  assert.equal(takeDraft(null, "wing"), null);
});

test("a flat rectangular part of plies is a plate to draft whatever its use calls it, and a part with more to its shape is not (ADR-0163 amendment 8)", () => {
  const goes = (text: string) => routeWorkspace(text, { modelReads: true, plates: true }).route;
  for (const text of ["An access door, flat and rectangular, 310 mm by 190 mm, four carbon plies, held simply all round under 2 kPa. Find its deflection.",
    "Analyse a square floor tile, 420 x 420 mm, of three glass layers, clamped all round, 1 kPa. What is its deflection?",
    "The cover is a rectangle 14 x 9 in, laid up [0/90]s, clamped all round, 0.3 psi. How far does its middle move?"]) assert.equal(goes(text), "draft", text);
  for (const text of ["A flat rectangular door with two stiffeners, 310 x 190 mm, four plies, 2 kPa. Find the stress.",
    "A rectangular duct 310 x 190 mm of four plies under 2 kPa. Find the stress.", "a flat cover, 310 x 190 mm, of steel, under 2 kPa: find the stress",
    "A cover of four plies with 2 kPa on it, 3 mm thick. Find the stress."]) assert.notEqual(goes(text), "draft", text);
});

test("a plate that bends is FEA's though it checks a hand calculation, and laminate theory asked for by name is not (ADR-0163 amendment 9)", () => {
  const goes = (text: string) => routeWorkspace(text, { modelReads: true, plates: true });
  for (const text of ["Homework: a rectangular plate 210 mm by 120 mm of eight plies, clamped all round under 2 kPa. Find its deflection.",
    "Check my hand calc of a flat panel, 14 x 9 in, [0/90]s, simply supported, 0.3 psi pressure. How far does the middle move?",
    "A flat laminate 210 x 120 mm of four plies, simply supported, 1 kPa pressure"]) assert.deepEqual(goes(text), { route: "draft", page: "coupon" }, text);
  for (const text of ["Hand calculation for a laminated plate [0/90]s, Nx = 100 N/mm: the ply stresses?", "ABD of a flat plate [0/90]s, 210 x 120 mm, under pressure",
    "CLT homework: a plate [0/90]s, 210 x 120 mm, clamped, 2 kPa"]) assert.notEqual(goes(text).route, "draft", text);
});

test("a strip told by its layup and its pull goes to the coupon's page, neither drawn first nor read as a plate (ADR-0124 amendment 6)", () => {
  const said = "At what load does the first ply crack in a [0/90/90/0] strip 20 mm wide? Ply 0.125 mm, E1 = 135 GPa, E2 = 9 GPa, G12 = 5 GPa, nu12 = 0.3, F2t = 45 MPa.";
  const ask = routeWorkspace(said, { modelReads: true, plates: true });
  assert.deepEqual(ask, { route: "workspace-open", target: "coupon" });
  assert.equal(readsAsPlate(said, ask), false);
});
