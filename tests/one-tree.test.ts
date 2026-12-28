import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EMPTY_PART_SETUP, readKeptModel, readPartRead, readPlanOutput, readProjectRecord, type PartMap, type PartSetup, type Plan } from "../lib/studio-api";
import { setupRows } from "../lib/part-page";
import { partTree, proposedRows, sizeSources, sourcesAfter, sourcesDesigned, sourceWords, TREE_GROUPS, type OneTree } from "../lib/one-tree";

// The one model tree (ADR-0206 amendment 4) on the API's own answers: a part's map as it was read (tests/fixtures/part-page/) and the
// plans and approvals of the API's contract (tests/fixtures/planner/part-*.json).
const recorded = (name: string) => JSON.parse(readFileSync(`tests/fixtures/part-page/${name}.json`, "utf8"));
const planner = (name: string) => JSON.parse(readFileSync(`tests/fixtures/planner/${name}.json`, "utf8"));
const read = readPartRead(recorded("product-wing").read);
assert.equal(read.state, "read");
const MAP = (read as { map: PartMap }).map;
const bare = { map: MAP, setup: EMPTY_PART_SETUP, check: null, fileName: "wing.step", drawn: false, sources: {}, proposals: [] };
const group = (tree: OneTree, id: string) => tree.groups.find((g) => g.id === id);
const texts = (tree: OneTree): string => tree.groups.flatMap((g) => g.rows.flatMap((r) => [r.id, r.label, r.value, r.detail ?? ""])).join(" | ");

test("a part just read lists its geometry alone, from the file, and says what a solve still needs", () => {
  const tree = partTree(bare);
  assert.deepEqual(tree.groups.map((g) => g.id), ["geometry"], "a group is there only when the model holds something of it");
  const geometry = group(tree, "geometry")!;
  assert.equal(geometry.rows.length, 9);
  assert.ok(geometry.rows.every((r) => r.source === "file" && !r.proposed));
  assert.equal(geometry.caption, "wing.step");
  assert.deepEqual(tree.needed, ["A layup on the walls", "A support", "A load"]);
  assert.ok(partTree({ ...bare, drawn: true }).groups[0].rows.every((r) => r.source === "said"), "a part drawn from the engineer's words is theirs");
});

test("a plan proposed adds its changes as rows of their own, not part of the model, each with the words it quotes", () => {
  const plan = readPlanOutput(planner("part-plan-proposed")) as Plan;
  const tree = partTree({ ...bare, proposals: [plan] });
  assert.deepEqual(tree.groups.map((g) => g.id), ["geometry", "layups", "supports", "loads"]);
  const support = group(tree, "supports")!.rows[0];
  assert.deepEqual([support.id, support.proposed, support.source, support.quote], ["S1", true, "said", "clamp the root at y = 0"]);
  assert.equal(support.value, plan.steps[1].line, "in the plan's own line");
  assert.equal(sourceWords(support), "you said, proposed");
  assert.deepEqual(tree.needed, ["A layup on the walls", "A support", "A load"], "a proposal fills nothing until it is approved");
  assert.deepEqual(proposedRows([{ ...plan, state: "approved" }]), {}, "an approved plan proposes nothing more");
  assert.equal(sourceWords({ source: "agent", proposed: true }), "agent proposes");
});

test("an approved plan's setup is listed with every row of the tree before, each from the words its step quoted", () => {
  const approval = planner("part-approve");
  const plan = readPlanOutput(approval.plan) as Plan;
  const setup = approval.setup as PartSetup;
  const sources = sourcesAfter({}, plan);
  assert.deepEqual(sources.R1, { source: "said", quote: "Put IM7/8552 [45/-45/0/90]s on every wall" });
  assert.deepEqual(Object.keys(sources).sort(), ["L1", "R1", "R2", "S1"]);
  const tree = partTree({ ...bare, setup, check: approval.check.check, sources });
  assert.deepEqual(tree.groups.map((g) => g.id), ["geometry", "layups", "supports", "loads", "analysis"]);
  assert.deepEqual(tree.groups.map((g) => g.id), TREE_GROUPS.filter((id) => group(tree, id)), "in the one order");
  const before = setupRows(setup, approval.check.check);
  const all = texts(tree);
  for (const r of before.regions) for (const word of [r.id, r.walls, r.layup, r.detail]) assert.ok(all.includes(word), word);
  for (const s of before.supports) for (const word of [s.id, s.holds, s.on]) assert.ok(all.includes(word), word);
  for (const l of before.loads) for (const word of [l.id, l.is, l.on]) assert.ok(all.includes(word), word);
  const criterion = group(tree, "analysis")!.rows[0];
  assert.deepEqual([criterion.value, criterion.source, sourceWords(criterion)], ["Maximum stress", "rule", "our rule"], "a criterion nobody stated is our rule's, said so by its source");
  assert.deepEqual(tree.needed, [], "a setup the check passed needs nothing");
  assert.ok(group(tree, "layups")!.rows.every((r) => r.source === "said" && sourceWords(r) === "you said"));
  const designed = partTree({ ...bare, setup, check: approval.check.check, sources: sourcesDesigned(sources, setup) });
  assert.ok(group(designed, "layups")!.rows.every((r) => sourceWords(r) === "agent, approved"), "a designed layup taken is the agent's");
  assert.equal(group(designed, "supports")!.rows[0].source, "said");
});

test("a setup the check found incomplete says the check's own problems, and a stated criterion is the engineer's", () => {
  const approval = planner("part-approve");
  const setup = { ...(approval.setup as PartSetup), criterion: "tsai_wu", supports: [] };
  const check = { ...approval.check.check, state: "incomplete", problems: [{ says: "Nothing holds the part." }] };
  const tree = partTree({ ...bare, setup, check, sources: { criterion: { source: "said", quote: "use Tsai-Wu" } } });
  assert.deepEqual(tree.needed, ["Nothing holds the part."]);
  assert.equal(group(tree, "supports"), undefined);
  assert.deepEqual([group(tree, "analysis")!.rows[0].source, group(tree, "analysis")!.rows[0].quote], ["said", "use Tsai-Wu"]);
  const half = partTree({ ...bare, setup: { ...EMPTY_PART_SETUP, regions: [{ ...(approval.setup as PartSetup).regions[0] }] } });
  assert.match(half.needed[0], /^A layup on W5/);
});

test("a library design on a model is a group of its own: the design by name, then its named sizes, dashed while proposed (ADR-0215)", () => {
  const design = { name: "Lightened plate", proposed: true, sizes: [
    { name: "length_mm", role: "the plate's length, along y", value: 400.00004, unit: "mm", measured: true },
    { name: "hole_count", role: "how many holes", value: 3, unit: "count", measured: false },
    { name: "lean_degrees", role: "the slot's lean", value: 12.5, unit: "degrees", measured: false }] };
  const proposed = partTree({ ...bare, design });
  assert.deepEqual(proposed.groups.map((g) => g.id).slice(0, 2), ["geometry", "design"]);
  const rows = group(proposed, "design")!.rows;
  assert.deepEqual(rows.map((r) => [r.id, r.label, r.value, r.source, r.proposed]), [
    ["design", "This part is", "Lightened plate", "agent", true],
    ["length_mm", "The plate's length, along y", "400 mm", "file", true],
    ["hole_count", "How many holes", "3", "agent", true],
    ["lean_degrees", "The slot's lean", "12.5°", "agent", true]]);
  assert.deepEqual(rows.map(sourceWords), ["agent proposes", "agent proposes", "agent proposes", "agent proposes"]);
  // taken, the same rows are the model's: a size the file's shape gave is from the file
  // taken, the same rows are the model's, each size from where the model's sources say: the file, the engineer's words, or the agent
  const sources = { ...sizeSources(design), lean_degrees: { source: "said" as const, quote: "lean the slot 12.5 degrees" } };
  assert.deepEqual(sizeSources(design).length_mm, { source: "file", quote: null });
  const taken = group(partTree({ ...bare, sources, design: { ...design, proposed: false } }), "design")!.rows;
  // a size nobody gave and no file shows is the design's own value: it stays a proposal on the model
  assert.deepEqual(taken.map(sourceWords), ["agent, approved", "from the file", "agent proposes", "you said"]);
  assert.deepEqual(taken.map((r) => r.proposed), [false, false, true, false]);
  assert.equal(taken[3].quote, "lean the slot 12.5 degrees");
  assert.equal(group(partTree({ ...bare, design: null }), "design"), undefined);
  assert.equal(group(partTree(bare), "design"), undefined);
});

test("a kept model is read back with its setup, its sources and its file's receipt, and anything else is no model (ADR-0206 amendment 6)", () => {
  const sources = { S1: { source: "said", quote: "clamp the root" }, R1: { source: "agent", quote: null }, L9: { source: "someone", quote: "x" }, P1: "said" };
  const record = (model: unknown, kind = "model") => readProjectRecord({ id: "4f0c2b1e-0000-4000-8000-000000000001", kind, name: "wing.step", content: { model },
    created_at: "2026-12-09T08:00:00Z", updated_at: "2026-12-09T08:00:00Z" });
  const model = { schema: "anisotropy.model.v1", part_map: MAP, setup: EMPTY_PART_SETUP, sources, drawn: null, file: { name: "wing.step", bytes: 90, sha256: "a".repeat(64) } };
  const kept = readKeptModel(record(model))!;
  assert.equal(kept.name, "wing.step");
  assert.deepEqual(kept.partMap, MAP);
  assert.deepEqual(kept.setup, EMPTY_PART_SETUP);
  assert.deepEqual(kept.sources, { S1: { source: "said", quote: "clamp the root" }, R1: { source: "agent", quote: null } }); // a source it does not know is left out
  assert.deepEqual(kept.file, { name: "wing.step", bytes: 90 });
  assert.equal(readKeptModel(record({ ...model, file: null }))!.file, null);
  // its last done solve (amendment 8): the job and the setup it was solved on; absent or malformed, none
  assert.equal(kept.solve, null);
  assert.deepEqual(readKeptModel(record({ ...model, solve: { job: "j1", setup: EMPTY_PART_SETUP } }))!.solve, { job: "j1", setup: EMPTY_PART_SETUP });
  assert.equal(readKeptModel(record({ ...model, solve: { job: 3, setup: EMPTY_PART_SETUP } }))!.solve, null);
  // the library design its part is and the description it is drawn from (ADR-0215): kept as they are, a design that does not read is none
  assert.deepEqual([kept.design, kept.drawn], [null, null]);
  const drawn = { schema: "anisotropy.drawn-part.v2", sizes: { length_mm: 200 }, moves: [] };
  const named = readKeptModel(record({ ...model, drawn, design: { id: "plate-with-holes", sizes: { length_mm: 200, hole_count: 2 } } }))!;
  assert.deepEqual([named.design, named.drawn], [{ id: "plate-with-holes", sizes: { length_mm: 200, hole_count: 2 } }, drawn]);
  for (const bad of [{ id: "x" }, { id: "", sizes: {} }, { id: "x", sizes: { length: 200 } }, { id: "x", sizes: { length_mm: "200" } }, "x"]) {
    assert.equal(readKeptModel(record({ ...model, design: bad }))!.design, null);
  }
  // as the list gives it (no map), of another schema, with no setup, or of another kind: no model to open
  for (const not of [{ ...model, part_map: null }, { ...model, schema: "anisotropy.model.v2" }, { ...model, setup: null }, { ...model, setup: { regions: [] } }]) {
    assert.equal(readKeptModel(record(not)), null);
  }
  assert.equal(readKeptModel(record(model, "fea")), null);
});

test("the library design a part is, said in the chat: how many sizes the file gave while proposed, what a sentence can do once taken (ADR-0215)", async () => {
  const { designWords } = await import("../lib/one-tree");
  const size = (name: string, measured: boolean) => ({ name, role: name, value: 1, unit: "mm", measured });
  const plate = { name: "Lightened plate", proposed: true, sizes: [size("length_mm", true), size("width_mm", true), size("hole_count", false)] };
  assert.equal(designWords(plate), "It reads as the library's Lightened plate. 2 of its 3 named sizes are read off your file; the other is proposed as the design has it.");
  assert.equal(designWords({ ...plate, sizes: plate.sizes.slice(0, 2) }), "It reads as the library's Lightened plate. All 2 of its named sizes are read off your file.");
  assert.equal(designWords({ ...plate, sizes: [size("a_mm", true), size("b_mm", false), size("c_mm", false)] }),
    "It reads as the library's Lightened plate. 1 of its 3 named sizes is read off your file; the other 2 are proposed as the design has them.");
  assert.match(designWords({ ...plate, sizes: [size("a_mm", false)] }), /None of its named sizes could be read off your file/);
  assert.match(designWords({ ...plate, proposed: false }), /^This part is the library's Lightened plate\. Name a size and its new value to change it/);
});

test("walls bonded to each other are rows of their own group, between the layups and the supports, with the adhesive in its own values", () => {
  const approval = planner("part-approve");
  const setup = { ...(approval.setup as PartSetup), connections: [
    { id: "J1", is: "bonded", walls: ["W3", "W5"], adhesive: { name: "a film adhesive", thickness_mm: 0.2, shear_modulus_mpa: 800, poisson_ratio: 0.35 } },
    { id: "J2", is: "bonded", walls: ["W4", "W6"], name: "Rear doubler" }, { id: 3 }] };
  const tree = partTree({ ...bare, setup, check: null, sources: { J1: { source: "said", quote: "bond the rib to the front spar with 0.2 mm of film adhesive" } } });
  const ids = tree.groups.map((g) => g.id);
  assert.deepEqual(ids.slice(ids.indexOf("layups"), ids.indexOf("supports") + 1), ["layups", "connections", "supports"]);
  const bonds = group(tree, "connections")!;
  assert.equal(bonds.title, "Connections");
  assert.deepEqual(bonds.rows.map((r) => [r.id, r.label, r.value, r.detail, r.source]), [
    ["J1", "Bonded", "W5 on W3", "Through a film adhesive, 0.2 mm thick, shear modulus 800 MPa", "said"],
    ["J2", "Rear doubler", "W6 on W4", "No adhesive stated: the walls move as one", "agent"]]);
  assert.equal(group(partTree(bare), "connections"), undefined, "no bond, no group");
});

test("a layup whose plies a later sentence changed carries both sentences, and one the agent changed is the agent's (ADR-0237 amendment 4)", () => {
  const step = (action: string, quote: string | null, effect: object) => ({ n: 1, tool: "setup", line: "", quote, change: { action, effect } });
  const after = (before: Parameters<typeof sourcesAfter>[0], ...steps: object[]) => sourcesAfter(before, { steps } as unknown as Parameters<typeof sourcesAfter>[1]);
  const laid = after({}, step("layup", "lay it up [0/90]s", { made: ["R1"], changed: [] }));
  const more = after(laid, step("add_plies", "add two more plies", { made: [], changed: ["R1"] }), step("change_material", "add two more plies", { made: [], changed: ["R1"] }));
  assert.deepEqual(more.R1, { source: "said", quote: "lay it up [0/90]s”, then “add two more plies" });
  assert.deepEqual(after(laid, step("change_material", null, { made: [], changed: ["R1"] })).R1, { source: "agent", quote: null });
  assert.deepEqual(after(laid, step("hold", "clamp it", { made: ["S1"], changed: ["R1"] })).R1, laid.R1);
});
