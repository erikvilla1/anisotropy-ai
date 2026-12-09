/**
 * A wing's description (ADR-0122) read into the one tree (ADR-0206 amendment 5): every value the description holds is a row, by its path
 * ("geometry.half_span", "skin.zones.0.start"), worded as the wing's panels word it where they name it (`lib/wing.ts`), so no value of
 * the tree before is lost. The root held fixed, which no value states, is listed as our rule's. Nothing is computed here (ADR-0001).
 */
import { groupsOf, leavesOf, modelRow as row, type OneTree, type TreeGroupId, type TreeRow } from "./one-tree";
import {
  AERO_FIELDS, AILERON_FIELDS, DESIGN_RULE_FIELDS, ENVELOPE_FIELDS, GEOMETRY_FIELDS, GUST_FACTOR_FIELDS, GUST_SPEED_FIELDS, OWN_MATERIAL_FIELDS, shown, SPAR_CAP_FIELDS,
  SPEED_FIELDS, unitLabel, WING_MATERIALS, type WingDescription, type WingField, type WingValue,
} from "./wing";

const RECORD_PATHS = new Set(["title", "source", "units"]);
const ANALYSIS_PATHS = new Set(["envelope.criterion", "envelope.ultimate_factor", "envelope.proof_factor"]);
const PART_WORDS: Record<string, string> = { skin: "Skin", spar: "Spar webs", rib: "Ribs", spar_caps: "Spar caps" };
const MEMBER_WORDS: Record<string, Pick<WingField, "label" | "unit">> = {
  half_stack: { label: "half stack", unit: "deg" }, core_thickness: { label: "core thickness", unit: "thickness" }, core_density: { label: "core density", unit: "density" },
  core: { label: "core" }, start: { label: "from", unit: "span" }, end: { label: "to", unit: "span" },
};

/** The group a value of the description is listed under, by its path. */
export function wingGroupOf(path: string): TreeGroupId {
  const keys = path.split(".");
  if (RECORD_PATHS.has(path)) return "record";
  if (keys[0] === "geometry" || (keys[0] === "spar_caps" && keys[1]?.endsWith("_width"))) return "geometry";
  if (keys[0] === "material" || ["core", "core_density"].includes(keys.at(-1)!)) return "materials";
  if (keys[0] in PART_WORDS) return "layups";
  if (keys[0] === "design_rules" || ANALYSIS_PATHS.has(path)) return "analysis";
  return "loads"; // the aerodynamics and the flight envelope: what loads the wing
}

const plain = (key: string): string => { const words = key.replace(/_/g, " "); return words.charAt(0).toUpperCase() + words.slice(1); };

function wordsOf(path: string): Pick<WingField, "label" | "unit"> {
  const named = [...GEOMETRY_FIELDS, ...AERO_FIELDS, ...DESIGN_RULE_FIELDS, ...SPAR_CAP_FIELDS, ...ENVELOPE_FIELDS, ...SPEED_FIELDS, ...GUST_SPEED_FIELDS, ...GUST_FACTOR_FIELDS,
    ...AILERON_FIELDS, ...OWN_MATERIAL_FIELDS].find((f) => f.path === path);
  if (named) return named;
  const keys = path.split(".");
  if (keys[0] in PART_WORDS) {
    const member = MEMBER_WORDS[keys.at(-1)!];
    const zone = keys[1] === "zones" ? `, zone ${Number(keys[2]) + 1}` : "";
    return { label: `${PART_WORDS[keys[0]]}${zone}: ${member?.label ?? plain(keys.at(-1)!).toLowerCase()}`, unit: member?.unit };
  }
  if (path === "title") return { label: "Name" };
  if (path === "material.library") return { label: "Ply material" };
  return { label: keys.length > 1 ? `${plain(keys[0])}: ${plain(keys.slice(1).join(" ")).toLowerCase()}` : plain(path) };
}

export function wingTree(wing: WingDescription): OneTree {
  const found: Partial<Record<TreeGroupId, TreeRow[]>> = {};
  for (const [path, value] of leavesOf(wing) as [string, WingValue][]) {
    const { label, unit } = wordsOf(path);
    const mark = unit ? unitLabel(wing, unit) : "";
    const one = (v: WingValue): string => (typeof v === "number" ? shown(v, 6) : String(v));
    const text = path === "material.library" ? WING_MATERIALS.find((m) => m.id === value)?.name ?? String(value)
      : Array.isArray(value) ? (unit === "deg" ? `[${value.map((v) => String(v).replace("-", "−")).join("/")}]` : `${value.map(one).join(", ")}${mark ? ` ${mark}` : ""}`)
        : `${one(value)}${mark && typeof value === "number" ? (mark === "°" || mark === "%" ? mark : ` ${mark}`) : ""}`;
    (found[wingGroupOf(path)] ??= []).push(row(path, label, text, "said"));
  }
  found.supports = [row("root", "Root", "Held fixed", "rule")];
  return { groups: groupsOf(found), needed: [] };
}
