import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { couponTree, groupOfKey, PLIES_ROW } from "../lib/one-tree-coupon";
import { TREE_GROUPS, type OneTree } from "../lib/one-tree";
import { MODEL_TREE } from "../lib/model-tree";
import { BENDING_TESTS, blankForm, exampleForm, fields, OPEN_HOLE_TEST, PLATE_TEST, PLY_KEYS, withTest, type Checklist, type StudioForm } from "../lib/studio-form";
import { emptyPlate, plateWords, type PlateLists } from "../lib/studio-plate";
import { layupNotation } from "../lib/studio-chat";
import { builtLines } from "../lib/tension-screen";
import { PANELS, visibleKeys } from "../lib/workspace-panels";

// A coupon's or a plate's record in the one tree (ADR-0206 amendment 5), against the panels and tabs that listed it before.
const READY = JSON.parse(readFileSync("tests/fixtures/studio/checklist.json", "utf8")) as Checklist;
// what the tension screen's check chooses for rows left blank (ADR-0090), as the package writes it
const CHECKLIST: Checklist = { ...READY, built: [{ row: "length", value: 250, reason: "the standard's Table 2" }, { row: "width", value: 25, reason: "the standard's Table 2" },
  { row: "grips", value: "nodal", reason: "the tabs are held as the grips hold them" }, { row: "element_size", value: 2, reason: "eight elements across the width or finer" },
  { row: "filled_by", value: "studio", reason: "set up here" }] };
const rows = (tree: OneTree) => tree.groups.flatMap((g) => g.rows);
const EXAMPLE = exampleForm("2026-12-09");
const plate: PlateLists = { supports: [{ region: "Edge-Left", dofs: [1, 2, 3], value: "" }], loads: [{ kind: "pressure", region: "Face", pressure: "0.01", distribution: "sine" } as PlateLists["loads"][number]],
  regions: [{ name: "Patch", x0: "10", x1: "20", y0: "5", y1: "15" }] };
const FORMS: [string, StudioForm][] = [
  ["the example coupon", EXAMPLE],
  ["an open-hole coupon", { ...withTest(EXAMPLE, OPEN_HOLE_TEST).form, hole_diameter: "6" }],
  ["a bending coupon", { ...withTest(EXAMPLE, BENDING_TESTS[0]).form, span: "100", overhang: "10" }],
  ["a plate", { ...withTest(EXAMPLE, PLATE_TEST).form }],
  ["an isotropic coupon", { ...EXAMPLE, material_kind: "isotropic", thickness: "3", own_E: "3000", own_nu: "0.35" }],
];

test("every row of the form has a group, and the groups are the one tree's", () => {
  const none = fields.map((f) => f.key).filter((key) => groupOfKey(key) === null);
  assert.deepEqual(none, [], "a row of the form no group lists");
  assert.ok(fields.every((f) => (TREE_GROUPS as readonly string[]).includes(groupOfKey(f.key)!)));
  assert.equal(groupOfKey("length"), "geometry");
  assert.equal(groupOfKey("library"), "materials");
  assert.equal(groupOfKey("ply_3"), "layups");
  assert.equal(groupOfKey("grips"), "supports");
  assert.equal(groupOfKey("value"), "loads");
  assert.equal(groupOfKey("criteria"), "analysis");
  assert.equal(groupOfKey("standard"), "analysis");
  assert.equal(groupOfKey("element_size"), "mesh");
  assert.equal(groupOfKey("filled_by"), "record");
});

for (const [name, form] of FORMS) {
  test(`every row a panel or a tab showed with a value is a row of the one tree: ${name}`, () => {
    const lists = form.test === PLATE_TEST ? plate : emptyPlate();
    const tree = couponTree({ form, plate: lists, checklist: null });
    const byId = new Map(rows(tree).map((r) => [r.id, r]));
    const shown = [...PANELS.flatMap((p) => visibleKeys(form, p.id)), ...MODEL_TREE.flatMap((t) => t.keys).filter((key) => PANELS.some((p) => visibleKeys(form, p.id).includes(key)))];
    let seen = 0;
    for (const key of shown) {
      const given = (form[key] ?? "").trim();
      if (!given) { assert.equal(byId.has(key), false, `${key} is blank and no check chose it, so it is not listed`); continue; }
      seen += 1;
      if (PLY_KEYS.includes(key) || key === "symmetric") { assert.equal(byId.get(PLIES_ROW)?.value, layupNotation(form)); continue; }
      const row = byId.get(key);
      assert.ok(row, `${key} is not in the tree`);
      assert.deepEqual([row.value, row.source, row.proposed], [given, "said", false], key);
    }
    assert.ok(seen > 8);
    assert.deepEqual(tree.groups.map((g) => g.id), TREE_GROUPS.filter((id) => tree.groups.some((g) => g.id === id)), "in the one order");
    assert.ok(tree.groups.every((g) => g.rows.length > 0), "no empty group");
    if (form.test === PLATE_TEST) {
      const all = rows(tree).map((r) => `${r.label} ${r.value}`.toLowerCase()).join(" | ");
      for (const sentence of plateWords(lists)) assert.ok(all.includes(sentence.toLowerCase()) || all.includes(sentence.slice(sentence.indexOf(" ") + 1).toLowerCase()), sentence);
      assert.deepEqual(rows(tree).filter((r) => r.numbered).map((r) => r.id), ["B1", "S1", "L1"]);
    }
  });
}

test("a row left blank that the software chose is listed as our rule's, with its reason; one the engineer gave stays theirs", () => {
  const lines = builtLines(CHECKLIST, "mm-MPa");
  assert.ok(lines.length > 0, "the fixture's check chose rows");
  const blank = { ...EXAMPLE };
  for (const line of lines) blank[line.key] = "";
  const tree = couponTree({ form: blank, plate: emptyPlate(), checklist: CHECKLIST });
  const byId = new Map(rows(tree).map((r) => [r.id, r]));
  const listed = lines.filter((line) => PANELS.some((p) => visibleKeys(blank, p.id).includes(line.key)));
  assert.ok(listed.length > 0);
  for (const line of listed) assert.deepEqual([byId.get(line.key)?.value, byId.get(line.key)?.source, byId.get(line.key)?.detail], [line.value, "rule", line.reason], line.key);
  const given = couponTree({ form: EXAMPLE, plate: emptyPlate(), checklist: CHECKLIST });
  assert.equal(rows(given).find((r) => r.id === "length")?.source, "said");
});

test("what a solve still needs is the check's once it ran, else what the form lacks", () => {
  assert.deepEqual(couponTree({ form: EXAMPLE, plate: emptyPlate(), checklist: null }).needed, []);
  assert.deepEqual(couponTree({ form: blankForm(), plate: emptyPlate(), checklist: null }).needed, ["What test or part this is"]);
  const bare = withTest(EXAMPLE, PLATE_TEST).form;
  assert.deepEqual(couponTree({ form: bare, plate: emptyPlate(), checklist: null }).needed.slice(-2), ["A boundary condition", "A load"]);
  const blocked: Checklist = { ...CHECKLIST, state: "blocked", problems: ["The layup is not stated."] };
  assert.deepEqual(couponTree({ form: EXAMPLE, plate: emptyPlate(), checklist: blocked }).needed, ["The layup is not stated."]);
  assert.deepEqual(couponTree({ form: EXAMPLE, plate: emptyPlate(), checklist: { ...CHECKLIST, state: "ready" } }).needed, []);
});
