import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { EXAMPLE_JOINT, JOINT_UNIT_WORDS, valueAt, withValue, type JointTable } from "../lib/joint";
import { jointPaths, jointTree } from "../lib/one-tree-joint";
import { importTree } from "../lib/one-tree-import";
import { TREE_GROUPS, type OneTree } from "../lib/one-tree";
import { importedLines } from "../lib/model-tree";
import { appliedOf } from "../lib/applied";
import type { ImportedModel } from "../lib/studio-api";
import { ADHESIVE_FIELDS, COVER_FIELDS, DAMAGE_FIELDS, EXAMPLE_REPAIR, EXTERNAL_PATCH_FIELDS, EXTERNAL_REPAIR, kindOf, layupText, PANEL_FIELDS, shown,
  valueAt as repairValueAt, type RepairDescription } from "../lib/repair";
import { groupOfPath, repairLeaves, repairTree } from "../lib/one-tree-repair";
import { wingGroupOf, wingTree } from "../lib/one-tree-wing";
import { leavesOf } from "../lib/one-tree";
import { AERO_FIELDS, AILERON_FIELDS, ENVELOPE_FIELDS, EXAMPLE_WING, GEOMETRY_FIELDS, GUST_SPEED_FIELDS, newSparCaps, shown as wingShown, SPEED_FIELDS, valueAt as wingValueAt,
  withValue as withWingValue, type WingDescription, type WingValue } from "../lib/wing";

// The joint's table and a model brought in as a file in the one tree (ADR-0206 amendment 5), against what their own trees listed before.
const rows = (tree: OneTree) => tree.groups.flatMap((g) => g.rows);
const ordered = (tree: OneTree) => assert.deepEqual(tree.groups.map((g) => g.id), TREE_GROUPS.filter((id) => tree.groups.some((g) => g.id === id)));

// every value the joint's panels (components/workspace/joint-rail.tsx) show, by its path
const RAIL_PATHS = (joint: JointTable): string[] => ["adherends.load_in.name", "adherends.load_in.modulus", "adherends.load_out.name", "adherends.load_out.modulus",
  ...joint.steps.flatMap((_, k) => ["length", "load_in_thickness", "load_out_thickness", "load_in_modulus", "load_out_modulus"].map((key) => `steps.${k}.${key}`)),
  ...joint.adhesives.flatMap((_, k) => ["name", "shear_modulus", "thickness", "shear_strength"].map((key) => `adhesives.${k}.${key}`)), "applied.load", "stations.divisions"];

test("every value the joint's panels showed is a row of the one tree, in the table's units", () => {
  const full = withValue(withValue(withValue(EXAMPLE_JOINT, "applied.load", 100), "stations.divisions", 4), "steps.0.load_in_modulus", 70000);
  for (const joint of [EXAMPLE_JOINT, full]) {
    const tree = jointTree(joint);
    ordered(tree);
    const byId = new Map(rows(tree).map((r) => [r.id, r]));
    assert.deepEqual(jointPaths(joint).map((p) => p.path).sort(), RAIL_PATHS(joint).sort(), "the paths listed are the panels'");
    let seen = 0;
    for (const path of RAIL_PATHS(joint)) {
      const value = valueAt(joint, path);
      if (value === undefined) continue;
      seen += 1;
      const row = byId.get(path);
      assert.ok(row && row.value.startsWith(String(value)) && row.source === "said", path);
    }
    assert.ok(seen >= 8);
    assert.equal(byId.get("units")?.value, JOINT_UNIT_WORDS[joint.units]);
  }
  const plied = jointTree(withValue(withValue(EXAMPLE_JOINT, "adherends.load_out.layup", "[0/90]2s"), "adherends.load_out.ply_thickness", 0.25));
  assert.deepEqual(rows(plied).filter((r) => /load_out\.(?:layup|ply|modulus)/.test(r.id)).map((r) => [r.label, r.value]), [["Load-out adherend's layup", "[0/90]2s"], ["Load-out adherend's ply thickness", "0.25 mm"]]);
  const bare = jointTree({ ...EXAMPLE_JOINT, applied: undefined, stations: undefined });
  const byId = new Map(rows(bare).map((r) => [r.id, r]));
  assert.deepEqual([byId.get("applied.load")?.value, byId.get("applied.load")?.source], ["Each adhesive's elastic limit load", "rule"]);
  assert.deepEqual([byId.get("stations.divisions")?.value, byId.get("stations.divisions")?.source], ["At the steps' ends", "rule"]);
  assert.equal(byId.get("steps.0.length")?.value, `${EXAMPLE_JOINT.steps[0].length} mm`);
});

test("every line an imported model's tabs showed is a row of the one tree, from the file", () => {
  const model = { run_id: null, preview: null, fields: null, explanation: null, seconds: 1, warm: true,
    ...JSON.parse(readFileSync("tests/fixtures/studio-import/import.json", "utf8")) } as ImportedModel;
  const preview = JSON.parse(readFileSync("tests/fixtures/studio-import/preview.json", "utf8"));
  const tree = importTree({ ...model, preview });
  ordered(tree);
  const all = rows(tree).map((r) => `${r.label} | ${r.value} | ${r.detail ?? ""}`).join("\n");
  const reading = model.reading!;
  // a tab's line is listed whole, or as its parts where a row splits it (a layup's name is the row's label, its plies the value)
  for (const line of Object.values(importedLines(reading))) for (const part of all.includes(line) ? [line] : line.split(", ")) assert.ok(all.includes(part), part);
  for (const m of reading.materials) assert.ok(all.includes(m.name), m.name);
  const applied = appliedOf(preview);
  assert.ok(applied.conditions.length + applied.loads.length > 0);
  for (const c of applied.conditions) assert.ok(all.includes(c.words), c.words);
  for (const l of applied.loads) assert.ok(all.includes(l.words), l.words);
  for (const type of Object.keys(reading.element_types)) assert.ok(all.includes(type), type);
  assert.ok(rows(tree).every((r) => r.source === "file" || r.id === "units" || r.id === "skipped"));
  assert.equal(rows(tree).find((r) => r.id === "units")?.source, "said", "the file carries no units: the engineer says them");
  const refused = importTree({ ...model, state: "refused", reading: null, problem: { message: "A solid element is not read.", line: 12, unread: [] } });
  assert.deepEqual(refused, { groups: [], needed: ["A solid element is not read."] });
});

// ---------------------------------------------------------------------------------------------------------------- the repair

test("every value a repair's description holds is a row of the one tree, worded as its panels word it", () => {
  for (const repair of [EXAMPLE_REPAIR, EXTERNAL_REPAIR]) {
    const tree = repairTree(repair);
    ordered(tree);
    const said = new Map(rows(tree).filter((r) => r.source === "said").map((r) => [r.id, r]));
    const leaves = repairLeaves(repair);
    assert.ok(leaves.length > 15);
    for (const [path] of leaves) assert.ok(said.has(path), `${path} is not in the tree`);
    assert.equal(said.size, leaves.length, "one row a value, no more");
    // the panels' own fields (components/workspace/repair-rail.tsx), by their labels and values
    const fields = [...DAMAGE_FIELDS[kindOf(repair)], ...(kindOf(repair) === "external" ? EXTERNAL_PATCH_FIELDS : []), ...COVER_FIELDS, ...ADHESIVE_FIELDS, ...PANEL_FIELDS];
    for (const field of fields) {
      const value = repairValueAt(repair, field.path);
      if (value === undefined) continue;
      const row = said.get(field.path)!;
      assert.ok(row.label.endsWith(field.label), `${field.path}: ${row.label}`);
      assert.ok(row.value.startsWith(Array.isArray(value) && field.unit === "deg" ? layupText(value) : typeof value === "number" ? shown(value, 6) : String(value)), field.path);
    }
    assert.equal(said.get("parent.layup")?.value, layupText(repairValueAt(repair, "parent.layup")));
    assert.match(said.get("parent.library")?.value ?? "", /IM7/);
    assert.deepEqual(tree.needed, []);
  }
  assert.equal(groupOfPath("steps.count"), "geometry");
  assert.equal(groupOfPath("adhesive.thickness"), "geometry");
  assert.equal(groupOfPath("adhesive.shear_modulus"), "materials");
  assert.equal(groupOfPath("cover.layup"), "layups");
  assert.equal(groupOfPath("applied.load"), "loads");
});

test("what the engine takes where a repair's description says nothing is listed as our rule's, and a repair with no load says what it needs", () => {
  const ruled = new Map(rows(repairTree(EXAMPLE_REPAIR)).filter((r) => r.source === "rule").map((r) => [r.id, r.value]));
  assert.equal(ruled.get("kind"), "Flush, in a stepped cut");
  assert.equal(ruled.get("patch.layup"), "The angles of the plies removed");
  assert.equal(ruled.get("patch.library"), "The laminate's own");
  assert.equal(ruled.get("steps.plies"), "1");
  assert.equal(ruled.get("patch.shape"), "Round");
  const external = new Map(rows(repairTree(EXTERNAL_REPAIR)).map((r) => [r.id, r]));
  assert.deepEqual([external.get("kind")?.value, external.get("kind")?.source], ["Bonded on top, over a hole", "said"]);
  const unloaded = { ...EXAMPLE_REPAIR, applied: undefined } as unknown as RepairDescription;
  assert.match(repairTree(unloaded).needed[0], /^A load per unit width/);
});

test("every value a wing's description holds is a row of the one tree, worded as its panels word it, zones and caps too", () => {
  const zoned = withWingValue(withWingValue(EXAMPLE_WING, "skin.zones", [{ start: 0, end: 0.4, half_stack: [0, 0, 45] }] as unknown as WingValue), "spar_caps", newSparCaps(EXAMPLE_WING));
  for (const wing of [EXAMPLE_WING, zoned] as WingDescription[]) {
    const tree = wingTree(wing);
    ordered(tree);
    const said = new Map(rows(tree).filter((r) => r.source === "said").map((r) => [r.id, r]));
    const leaves = leavesOf(wing);
    assert.ok(leaves.length > 40);
    for (const [path] of leaves) assert.ok(said.has(path), `${path} is not in the tree`);
    assert.equal(said.size, leaves.length, "one row a value, no more");
    // the panels' own fields (components/workspace/wing-rail.tsx), by their labels and values
    for (const field of [...GEOMETRY_FIELDS, ...AERO_FIELDS, ...ENVELOPE_FIELDS, ...SPEED_FIELDS, ...GUST_SPEED_FIELDS, ...AILERON_FIELDS]) {
      const value = wingValueAt(wing, field.path);
      if (value === undefined) continue;
      const row = said.get(field.path)!;
      assert.equal(row.label, field.label, field.path);
      if (typeof value === "number") assert.ok(row.value.startsWith(wingShown(value, 6)), `${field.path}: ${row.value}`);
    }
    assert.equal(said.get("skin.half_stack")?.value, "[0/45/−45/0]");
    assert.match(said.get("material.library")?.value ?? "", /IM7/);
    assert.deepEqual(rows(tree).filter((r) => r.source === "rule").map((r) => [r.id, r.value]), [["root", "Held fixed"]]);
  }
  const tree = wingTree(zoned as WingDescription);
  assert.equal(rows(tree).find((r) => r.id === "skin.zones.0.half_stack")?.label, "Skin, zone 1: half stack");
  assert.equal(wingGroupOf("spar_caps.front_width"), "geometry");
  assert.equal(wingGroupOf("spar_caps.half_stack"), "layups");
  assert.equal(wingGroupOf("skin.core"), "materials");
  assert.equal(wingGroupOf("envelope.criterion"), "analysis");
  assert.equal(wingGroupOf("envelope.speeds.dive"), "loads");
  assert.equal(wingGroupOf("design_rules.max_dropped"), "analysis");
});
