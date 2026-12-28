import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { routeWorkspace } from "../lib/draft";
import { PART_START_KEY, bytesOf, damagedPanel, drawsAPanel, holdsOrLoadsAtAPoint, lengthsIn, plateNeedsAPart, plateStartsOnModel, pulledToFailure, putPartStart, startOutcome, startWay, startsAPart, statesSizes, takePartStart, unplacedGoesTo } from "../lib/part-start";
import { readsAsPlate } from "../lib/reading";
import { readPartDrawn, readPlanOutput } from "../lib/studio-api";

// ADR-0206 amendment 2: a whole problem with no file, sent from the start box, read for the shape of its part, drawn and handed to the part's page

const PROPOSED = JSON.parse(readFileSync("tests/fixtures/planner/part-start-proposed.json", "utf8"));
const plan = (change: Record<string, unknown> = {}) => readPlanOutput({ ...PROPOSED, ...change });
const NO_MODEL = { modelReads: false, plates: false };

test("a statement says enough of a part when it writes two lengths with their units", () => {
  assert.equal(lengthsIn(PROPOSED.ask), 4); // 320 mm, 48 mm, 8 mm, 0.125 mm
  assert.equal(statesSizes("a plate 12 in by 3 in with a 0.25 in hole"), true);
  assert.equal(statesSizes("a bracket 1.2 m long and 30cm wide"), true);
  assert.equal(statesSizes("a 300 mm strip, pull it 10 kN"), false, "one length is no part");
  assert.equal(lengthsIn("Hatch cover 500 x 350 mm, hinged on a long edge"), 2, "sizes written together before one unit are each a length");
  assert.equal(lengthsIn("a skin bay 18 by 12 in, and a 300 × 220 × 3 mm cover"), 5);
  assert.equal(statesSizes("a cover 300x220mm"), true);
  assert.equal(statesSizes("a [0/90]2s layup, 2 x 3 plies"), false, "numbers multiplied with no unit are no lengths");
  assert.equal(statesSizes("pull it with 300 N/mm over 20 N/m"), false, "a load by the length is no length");
  assert.equal(statesSizes("What is a mesh convergence study?"), false);
  assert.equal(statesSizes("ABD matrix of a [0/90]s laminate"), false);
});

test("the start of a part is tried only where the start box has no page of the statement's own", () => {
  const pick = { route: "workspace-pick" } as const;
  assert.equal(startsAPart(PROPOSED.ask, pick), true);
  assert.equal(startsAPart("What is a mesh convergence study?", pick), false);
  assert.equal(startsAPart("a bracket 120 mm long and 40 mm wide, check it in FEA", { route: "workspace-open", target: "fea" }), true);
  const repair = "a flush repair of a 30 mm hole with 5 steps of 12 mm";
  assert.equal(startsAPart(repair, routeWorkspace(repair, NO_MODEL)), false, "a repair keeps its page");
  const joint = "a titanium strap 100 mm long bonded to a carbon panel 200 mm long with a 3-step lap joint";
  assert.equal(startsAPart(joint, routeWorkspace(joint, NO_MODEL)), false, "a bonded joint keeps its page");
  assert.equal(startsAPart("a coupon 250 mm long and 25 mm wide", { route: "workspace-open", target: "coupon" }), false);
  assert.equal(startsAPart("a wing 5 m long with a 500 mm chord", { route: "workspace-open", target: "wing" }), false);
});

test("a proposed start is shown as its plan, with the description to draw and the statement whole", () => {
  const outcome = startOutcome(plan());
  assert.equal(outcome.show, "plan");
  if (outcome.show !== "plan") return;
  assert.deepEqual(outcome.start.lines, PROPOSED.steps.map((s: { line: string }) => s.line));
  assert.deepEqual(outcome.start.description, PROPOSED.steps[0].change.description);
  assert.equal(outcome.start.statement, PROPOSED.ask, "nothing of the statement is dropped");
});

test("a question is asked under the box; a refusal, no model, a used-up day or a plan the page cannot read answers as before", () => {
  assert.deepEqual(startOutcome(plan({ state: "question", steps: [], question: "Where is the hole?" })),
    { show: "question", heading: "One question first", words: "Where is the hole?" });
  for (const state of ["refused", "unavailable", "capped"]) assert.deepEqual(startOutcome(plan({ state, steps: [], reason: "why" })), { show: "as-before" });
  assert.deepEqual(startOutcome(plan({ steps: PROPOSED.steps.slice(0, 2) })), { show: "as-before" }, "no statement to carry");
  assert.deepEqual(startOutcome(plan({ steps: PROPOSED.steps.slice(1) })), { show: "as-before" }, "no description to draw");
});

test("the drawn part is read as its file or the sentence of why not", () => {
  assert.deepEqual(readPartDrawn({ state: "drawn", file_base64: "SVNP", map: {}, drawing: {} }), { state: "drawn", file_base64: "SVNP" });
  assert.deepEqual(readPartDrawn({ state: "refused", problem: "The hole is outside the panel." }), { state: "refused", problem: "The hole is outside the panel." });
  assert.throws(() => readPartDrawn({ state: "drawn" }));
});

test("a part drawn again is read whole: its description, its named sizes, the set-up carried and what could not be", () => {
  const again = { state: "drawn", file_base64: "SVNP", description: { schema: "anisotropy.drawn-part.v2" }, design: { id: "flat-wing-rib", sizes: { chord_mm: 400 } },
    setup: { regions: [], supports: [{ id: "s1" }], loads: [] }, not_found: [{ in: "loads", id: "l1", was: "edge 4", says: "No edge is where this one was." }] };
  assert.deepEqual(readPartDrawn(again), { state: "drawn", file_base64: "SVNP", again: { description: again.description, design: again.design, setup: again.setup,
    notFound: [{ id: "l1", was: "edge 4", says: "No edge is where this one was." }] } });
  const bare = readPartDrawn({ ...again, not_found: undefined });
  assert.deepEqual(bare.state === "drawn" ? bare.again?.notFound : null, []);
  // a set-up without its named sizes, or with a list missing, is not taken in part
  assert.throws(() => readPartDrawn({ ...again, design: null }));
  assert.throws(() => readPartDrawn({ ...again, setup: { regions: [], supports: [] } }));
});

function storage() {
  const kept = new Map<string, string>();
  return { kept, getItem: (k: string) => kept.get(k) ?? null, setItem: (k: string, v: string) => { kept.set(k, v); }, removeItem: (k: string) => { kept.delete(k); } };
}

test("a drawn part waits for the part's page in this tab and is taken once, within ten minutes", () => {
  const drawn = { statement: PROPOSED.ask, file_base64: Buffer.from("ISO-10303-21;").toString("base64") };
  const tab = storage();
  assert.equal(putPartStart(tab, drawn, 1000), true);
  assert.deepEqual(takePartStart(tab, 2000), drawn);
  assert.equal(takePartStart(tab, 2000), null, "once");
  putPartStart(tab, drawn, 1000);
  assert.equal(takePartStart(tab, 1000 + 11 * 60 * 1000), null, "left too long");
  assert.equal(tab.kept.has(PART_START_KEY), false);
  assert.equal(putPartStart(null, drawn), false);
  assert.equal(takePartStart(null), null);
  tab.setItem(PART_START_KEY, JSON.stringify({ at: 1000, drawn: { statement: "", file_base64: "x" } }));
  assert.equal(takePartStart(tab, 1000), null);
  assert.deepEqual([...bytesOf(drawn.file_base64)!].map((b) => String.fromCharCode(b)).join(""), "ISO-10303-21;");
  assert.equal(bytesOf("not base64 !"), null);
});

// ADR-0206 amendment 16: a plate stated with its sizes starts on the one model where the deployment says so

test("a plate with its sizes starts on the one model only where the deployment says so; a coupon of a test and a plate with no sizes keep their page", () => {
  const READS = { modelReads: true, plates: true };
  const on = { platesOnModel: true, plates: true }, off = { platesOnModel: false, plates: true };
  const plate = "Analyse a flat plate 300 mm by 200 mm, [0/45/-45/90]s IM7/8552, simply supported on all edges under 10 kPa";
  const ask = routeWorkspace(plate, READS);
  assert.deepEqual(ask, { route: "draft", page: "coupon" }, "today it is sent for a first draft on the plate's page");
  assert.equal(plateStartsOnModel(plate, ask, on), true);
  assert.equal(plateStartsOnModel(plate, ask, off), false, "the switch is off: as before");
  const bare = "Analyse a carbon plate clamped on all edges under 10 kPa";
  assert.equal(plateStartsOnModel(bare, routeWorkspace(bare, READS), on), false, "no sizes to draw a panel from");
  const coupon = "Run a tension test of a [0/90]2s IM7/8552 coupon 250 mm long and 25 mm wide";
  assert.equal(plateStartsOnModel(coupon, routeWorkspace(coupon, READS), on), false, "a coupon of a test keeps its page");
  const wing = "Design a wing with a 2 m span and a 300 mm chord, check it at 500 N";
  assert.equal(plateStartsOnModel(wing, routeWorkspace(wing, READS), on), false);
});

// ADR-0206 amendment 27: a plate held or loaded at a point or a corner starts as a part, which can state that place

test("a plate held or loaded at a point or a corner starts as a part on every deployment; a place a result is read at changes nothing", () => {
  const READS = { modelReads: true, plates: true };
  const needs = (said: string) => plateNeedsAPart(said, routeWorkspace(said, READS), { plates: true });
  const sign = "Check a flat plate 420 mm by 260 mm, [0/90]3s IM7/8552, clamped along the left edge with a 3 kg lamp hung from the far top corner";
  assert.deepEqual(routeWorkspace(sign, READS), { route: "draft", page: "coupon" }, "today it is sent for a first draft on the plate's page");
  assert.equal(needs(sign), true);
  assert.equal(needs("Analyse a carbon plate 600 x 400 mm, [0/45/-45/90]s, resting on its four corners under 2 kPa"), true, "held at corners");
  assert.equal(needs("Analyse a glass plate 15 in by 10 in, [0/90]4s, clamped on all edges with a point load of 40 lbf in the middle"), true);
  assert.equal(needs("Run a plate 300 mm by 200 mm, [0/90]2s IM7/8552, fixed on the left edge, and a concentrated force of 50 N at the centre"), true);
  const face = "Analyse a flat plate 300 mm by 200 mm, [0/45/-45/90]s IM7/8552, simply supported on all edges under 10 kPa, and tell me the deflection at the free corner";
  assert.equal(needs(face), false, "a result read at a corner is no load there");
  assert.equal(needs("Analyse a plate 300 mm by 200 mm, [0/90]2s IM7/8552, fix the left edge and pull the right edge with 500 N"), false);
  assert.equal(needs("Analyse a carbon plate clamped on one edge with 2 kg hung from a corner"), false, "no sizes to draw a panel from");
  assert.equal(holdsOrLoadsAtAPoint("a bracket with rounded corners, 200 mm by 80 mm"), false, "a corner of the shape is no place held or loaded");
  assert.equal(holdsOrLoadsAtAPoint("a 5 N load at each corner"), true);
});

test("a shape stated as a library design is read with its sizes and where each came from (ADR-0215)", async () => {
  const { statedDesign, DESIGN_STEP } = await import("../lib/part-start");
  const step = (change: Record<string, unknown>) => ({ steps: [{ n: 1, role: "Geometry", tool: DESIGN_STEP, line: "", quote: "wing rib", regions: [], change, question: null, state: "proposed", note: null }] }) as never;
  const change = { description: { schema: "anisotropy.drawn-part.v2" }, design: { id: "flat-wing-rib", sizes: { chord_mm: 450, hole_count: 3 } },
    sources: { chord_mm: { source: "said", quote: "450 mm chord" }, hole_count: { source: "agent", quote: null } }, proposed: ["hole_count"],
    shown: { name: "Flat wing rib", sizes: [{ name: "chord_mm", role: "the chord", unit: "mm" }, { name: "hole_count", role: "how many lightening holes", unit: "count" }] } };
  const stated = statedDesign(step(change));
  assert.deepEqual(stated?.design, { design: "flat-wing-rib", name: "Flat wing rib", kind: "", drawn: change.description, sizes: [
    { name: "chord_mm", role: "the chord", unit: "mm", value: 450, measured: false }, { name: "hole_count", role: "how many lightening holes", unit: "count", value: 3, measured: false }] });
  assert.deepEqual(stated?.sources, { chord_mm: { source: "said", quote: "450 mm chord" }, hole_count: { source: "agent", quote: null } });
  // a step that does not read names no design: the part is still a drawn part
  assert.equal(statedDesign(step({ ...change, shown: null })), null);
  assert.equal(statedDesign(step({ ...change, design: { id: "flat-wing-rib", sizes: { chord_mm: 450 } } })), null);
  assert.equal(statedDesign({ steps: [] } as never), null);
});

test("a statement that names a library design before any word of another kind of work starts as a part (ADR-0215)", async () => {
  const { namedDesignStarts } = await import("../lib/part-start");
  const route = (words: string) => routeWorkspace(words, { modelReads: true, plates: true });
  const rib = "Create a composite UAV wing rib with a 450 mm chord, three holes and interfaces for two spars.";
  assert.equal(route(rib).route, "draft", "by its words alone the start box would draft a wing");
  assert.equal(namedDesignStarts(rib, "wing rib", route), true);
  assert.equal(namedDesignStarts("A flat rib for a NACA 2412 wing, chord 300 mm", "rib", route), true);
  assert.equal(namedDesignStarts("Rib with a NACA 23012 section, 400 mm chord.", "rib", route), true);
  assert.equal(namedDesignStarts("an L-bracket with 50 mm legs", "l bracket", route), true, "a name spelled with a hyphen is the same name");
  // another kind of work named first keeps its page
  assert.equal(namedDesignStarts("a 2 m wing with a rib every 200 mm", "rib", route), false);
  assert.equal(namedDesignStarts("Repair the C-channel with a stepped patch", "c-channel", route), false);
  // no name, or a name the statement does not spell: nothing changes
  assert.equal(namedDesignStarts(rib, null, route), false);
  assert.equal(namedDesignStarts(rib, "hat stringer", route), false);
  assert.equal(namedDesignStarts("a calibre 50 mm tube", "rib", route), false, "a name inside another word is not the name");
});

test("where the deployment says so, a statement that names no section goes to the one model, a question to the FEA assistant, and no pick is left (ADR-0206 amendment 33)", () => {
  const on = { startOnModel: true }, off = { startOnModel: false };
  const READS = { modelReads: true, plates: true };
  const to = (text: string, opts = on) => unplacedGoesTo(text, routeWorkspace(text, READS), opts);
  const bracket = "I need a bracket that holds a camera on my drone";
  assert.deepEqual(routeWorkspace(bracket, READS), { route: "workspace-pick" });
  assert.equal(to(bracket), "model");
  assert.equal(to(bracket, off), "pick", "the switch is off: the three sections are offered as before");
  assert.equal(to("Make me a lighter seat post"), "model");
  assert.equal(to("What makes a part stiff?"), "fea", "a question is answered, not drawn");
  assert.equal(to("ok"), "fea", "no word to read: the FEA assistant asks back in fixed words");
  // a statement the start box places itself is not touched by the switch
  for (const placed of ["Analyse a wing with a 2 m span and a 300 mm chord under 500 N of lift", "Repair a 30 mm hole in a carbon panel with a stepped patch"]) {
    assert.notEqual(routeWorkspace(placed, READS).route, "workspace-pick");
    assert.equal(to(placed), "pick");
  }
});

test("a strip or a coupon followed past its first ply failure starts as a part, whatever it is called; a test the coupon page runs does not (ADR-0206 amendment 39)", () => {
  const says = { modelReads: true, staged: true, platesOnModel: false, startOnModel: true, plates: true };
  const read = (text: string) => routeWorkspace(text, { modelReads: true, plates: true });
  const way = (text: string, on = says) => startWay(text, read(text), on);
  for (const pull of [
    "Pull a tension coupon to failure: 7 in by 1.2 in, [0/45/90/-45]s, fracture energies 480 lbf/in for the fibre and 1.6 lbf/in for the matrix. One end is clamped and the other moves 0.15 in.",
    "Tensile specimen 180 x 25 mm, eight plies of 0.15 mm, [0/60/-60]s. The grip moves 4 mm. Follow the damage progressively and give me the peak load.",
    "Progressive failure of a 200 mm by 20 mm glass/epoxy strip pulled 5 mm by its end",
    "A 150 mm x 25 mm carbon coupon, [0/90]2s, stretched by 3 mm: plot force against displacement up to the peak",
    "How much more does this 150 x 25 mm tension coupon carry past first ply failure? [45/0/-45/90]s",
  ]) {
    assert.equal(pulledToFailure(pull), true, pull);
    assert.ok(["part", "part-or-draft"].includes(way(pull)), `${way(pull)}: ${pull}`);
    assert.equal(readsAsPlate(pull, read(pull)), false, `no plate's card first: ${pull}`);
  }
  for (const other of [
    "Tension test of a 250 x 25 mm coupon of IM7/8552, [45/0/-45/90]2s, 30 kN: what strain?",
    "Pull a 250 mm x 25 mm coupon with 20 kN: at what load does the first ply fail?",
    "Three-point bending of a 120 x 15 mm beam: load against deflection to failure",
    "Repair a 30 mm hole in a 300 x 200 mm panel with a stepped patch and follow the damage progressively",
    "What is progressive failure analysis?",
  ]) assert.equal(pulledToFailure(other), false, other);
  // read as the server reads it, whatever words say it (amendment 40)
  const alike = JSON.parse(readFileSync("tests/fixtures/pulled-to-failure.json", "utf8")) as { followed_to_failure: string[]; not: string[] };
  for (const pull of alike.followed_to_failure) {
    assert.equal(pulledToFailure(pull), true, pull);
    assert.ok(["part", "part-or-draft"].includes(way(pull)), `${way(pull)}: ${pull}`);
    assert.equal(readsAsPlate(pull, read(pull)), false, `no plate's card first: ${pull}`);
  }
  for (const other of alike.not) assert.equal(pulledToFailure(other), false, other);
  // with no stages nothing changes: the coupon keeps its page
  const coupon = "Pull a tension coupon 180 x 25 mm to failure, fracture energies 80 kJ/m2 and 0.3 kJ/m2";
  assert.notEqual(way(coupon), "draft");
  assert.equal(way(coupon, { ...says, staged: false }), "draft");
});

test("a flat panel only drawn, or stated with its damage, starts as a part; every other sentence keeps its page (ADR-0237 amendment 6)", () => {
  const { part, stays, stays_too } = JSON.parse(readFileSync("tests/fixtures/part-page/panel-in-words.json", "utf8")) as Record<"part" | "stays" | "stays_too", string[]>;
  const says = { modelReads: true, staged: true, platesOnModel: false, startOnModel: false, plates: true };
  const asked = (text: string) => routeWorkspace(text, { modelReads: true, plates: true });
  const opens = (text: string) => drawsAPanel(text, asked(text), { plates: true }) || damagedPanel(text);
  assert.deepEqual(part.filter((text) => !opens(text) || !["part", "part-or-draft"].includes(startWay(text, asked(text), says)) || readsAsPlate(text, asked(text))), []);
  assert.deepEqual([...stays, ...stays_too].filter(opens), []);
  // a flush scarf has a page of its own (ADR-0243), with the panel's sizes and its damage stated too
  const scarfs = ["A damaged flat panel 24 in wide and 40 in long with a 3.5 in hole, 19 plies, repaired with a flush scarf patch at 20 to 1",
    "Design a flush scarf repair for a damaged panel, 600 x 400 mm, 50 mm hole through it", "Scarf a laminate 2 mm thick, 24 x 40 in, impact damage 1.5 in across"];
  assert.deepEqual(scarfs.filter((text) => opens(text) || ["part", "part-or-draft"].includes(startWay(text, asked(text), says))), []);
  // where the agents do not work in stages, the start is as it was
  assert.deepEqual(part.slice(0, 10).filter((text) => startWay(text, asked(text), { ...says, staged: false }) !== "draft"), []);
});
