/**
 * A stepped repair's description (ADR-0131) read into the one tree (ADR-0206 amendment 5): every value the description holds is a row,
 * by its path ("steps.count"), worded as the repair's panels word it where they name it (`lib/repair.ts`), so no value of the tree
 * before is lost and one the panels never showed is listed too. What the engine takes when a value is left out is listed as our rule's.
 * Nothing is computed here (ADR-0001).
 */
import { groupsOf, leavesOf, modelRow as row, type OneTree, type TreeGroupId, type TreeRow } from "./one-tree";
import {
  ADHESIVE_FIELDS, COVER_FIELDS, DAMAGE_FIELDS, ENERGY_FIELDS, EXTERNAL_PATCH_FIELDS, FLUSH_PATCH_FIELD, kindOf, layupText, materialMode, PANEL_FIELDS, PART_WORDS, REPAIR_KINDS,
  REPAIR_MATERIALS, REPAIR_UNIT_LABELS, REPAIR_UNIT_WORDS, shown, STRENGTH_FIELDS, TYPED_MATERIAL_FIELDS, unitsOf, valueAt, type MaterialTable, type RepairDescription,
  type RepairUnitKind, type RepairValue,
} from "./repair";

const MATERIAL_TABLES: readonly MaterialTable[] = ["parent", "patch", "cover"];
const SHAPE_PATHS = new Set(["patch.overlap", "patch.shape", "cover.overlap", "adhesive.thickness", "kind"]);
const RECORD_PATHS = new Set(["title", "source", "units"]);

/** The group a value of the description is listed under, by its path. */
export function groupOfPath(path: string): TreeGroupId {
  const [table, key] = path.split(".");
  if (RECORD_PATHS.has(path)) return "record";
  if (SHAPE_PATHS.has(path) || ["panel", "damage", "steps"].includes(table)) return "geometry";
  if (key === "layup") return "layups";
  if ((MATERIAL_TABLES as readonly string[]).includes(table) || table === "adhesive") return "materials";
  if (table === "applied") return "loads";
  return "analysis";
}

type Words = { label: string; unit?: RepairUnitKind | "deg" };
/** The panels' own words for a path, where they name it. */
function wordsOf(repair: RepairDescription): Map<string, Words> {
  const kind = kindOf(repair);
  const words = new Map<string, Words>();
  for (const f of [...DAMAGE_FIELDS[kind], ...(kind === "external" ? EXTERNAL_PATCH_FIELDS : [FLUSH_PATCH_FIELD]), ...COVER_FIELDS, ...PANEL_FIELDS]) words.set(f.path, { label: f.label, unit: f.unit });
  for (const f of ADHESIVE_FIELDS) words.set(f.path, { label: `${PART_WORDS.adhesive}: ${f.label}`, unit: f.unit });
  for (const table of MATERIAL_TABLES) {
    const part = PART_WORDS[table];
    words.set(`${table}.layup`, words.get(`${table}.layup`) ?? { label: table === "parent" ? "Laminate plies" : `${part}`, unit: "deg" });
    words.set(`${table}.library`, { label: `${part}: ply material` });
    words.set(`${table}.nu23`, { label: `${part}: ν23, across the fibres` });
    for (const f of TYPED_MATERIAL_FIELDS) words.set(`${table}.${f.key}`, { label: `${part}: ${f.label}`, unit: f.unit });
    for (const f of STRENGTH_FIELDS) words.set(`${table}.${f.key}`, { label: `${part}: ${f.label}`, unit: "stress" });
    for (const f of ENERGY_FIELDS) words.set(`${table}.${f.key}`, { label: `${part}: ${f.label}`, unit: "energy" });
  }
  words.set("title", { label: "Name" });
  words.set("source", { label: "Source" });
  words.set("units", { label: "Units" });
  words.set("kind", { label: "Repair" });
  words.set("patch.shape", { label: "Outline" });
  return words;
}

const plain = (key: string): string => { const words = key.replace(/_/g, " "); return words.charAt(0).toUpperCase() + words.slice(1); };

/** Every value the description holds, by its path, in the description's order. */
export const repairLeaves = (repair: RepairDescription): [string, RepairValue][] => leavesOf(repair) as [string, RepairValue][];

export function repairTree(repair: RepairDescription): OneTree {
  const kind = kindOf(repair);
  const units = REPAIR_UNIT_LABELS[unitsOf(repair)];
  const words = wordsOf(repair);
  const found: Partial<Record<TreeGroupId, TreeRow[]>> = {};
  const add = (path: string, label: string, value: string, source: TreeRow["source"]) => { (found[groupOfPath(path)] ??= []).push(row(path, label, value, source)); };
  const said = (path: string, value: RepairValue): string => {
    const unit = words.get(path)?.unit;
    if (path === "units") return REPAIR_UNIT_WORDS[unitsOf(repair)];
    if (path === "kind") return REPAIR_KINDS.find((k) => k.id === kind)?.label ?? String(value);
    if (path.endsWith(".library")) return REPAIR_MATERIALS.find((m) => m.id === value)?.name ?? String(value);
    if (Array.isArray(value)) return unit === "deg" ? layupText(value) : `${value.map((v) => (typeof v === "number" ? shown(v, 6) : String(v))).join(", ")}${unit ? ` ${units[unit as RepairUnitKind]}` : ""}`;
    if (typeof value === "number") return `${shown(value, 6)}${unit && unit !== "deg" ? ` ${units[unit]}` : ""}`;
    return String(value);
  };
  for (const [path, value] of repairLeaves(repair)) {
    const [table, ...rest] = path.split(".");
    add(path, words.get(path)?.label ?? (rest.length ? `${plain(table)}: ${plain(rest.join(" ")).toLowerCase()}` : plain(table)), said(path, value), "said");
  }
  // what the engine takes where the description says nothing
  if (valueAt(repair, "kind") === undefined) add("kind", "Repair", REPAIR_KINDS.find((k) => k.id === kind)?.label ?? kind, "rule");
  if (valueAt(repair, "units") === undefined) add("units", "Units", REPAIR_UNIT_WORDS[unitsOf(repair)], "rule");
  if (valueAt(repair, "steps.plies") === undefined) add("steps.plies", words.get("steps.plies")!.label, "1", "rule");
  if (kind === "flush" && valueAt(repair, "patch.layup") === undefined) add("patch.layup", "Patch plies", "The angles of the plies removed", "rule");
  if (materialMode(repair, "patch") === "laminate") add("patch.library", `${PART_WORDS.patch}: ply material`, "The laminate's own", "rule");
  if (valueAt(repair, "cover") !== undefined && materialMode(repair, "cover") === "laminate") add("cover.library", `${PART_WORDS.cover}: ply material`, "The patch's own", "rule");
  if (valueAt(repair, "patch.shape") === undefined) add("patch.shape", "Outline", "Round", "rule");
  return { groups: groupsOf(found), needed: valueAt(repair, "applied.load") === undefined ? ["A load per unit width: without it the repair is described and drawn, not worked"] : [] };
}
