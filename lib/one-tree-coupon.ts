/**
 * A coupon's or a plate's record read into the one tree (ADR-0206 amendment 5): the rows of the one values file (ADR-0046) the page's
 * panels edit (`lib/workspace-panels.ts`), a plate's lists of supports, loads and boxes, and what the software chose for a row left blank
 * (the latest check's `built`, ADR-0090), each a row with its source. Every row a panel shows with a value is a row here, so nothing of
 * the tree before is lost; `tests/one-tree-coupon.test.ts` holds that. Words and values are the form's and the check's: nothing is
 * computed (ADR-0001).
 */
import { groupsOf, modelRow as row, TREE_GROUPS, type OneTree, type TreeGroupId, type TreeRow } from "./one-tree";
import { layupNotation } from "./studio-chat";
import { fieldByKey, FOLLOWED_KEY, FOLLOWED_LABEL, labelFor, PLATE_TEST, PLY_KEYS, unitsOf, type Checklist, type StudioForm } from "./studio-form";
import { plateWords, type PlateLists } from "./studio-plate";
import { plateMissing } from "./model-tree";
import { builtLines, tensionMissing } from "./tension-screen";
import { PANELS, panelOfKey, visibleKeys } from "./workspace-panels";

export type CouponModel = { form: StudioForm; plate: PlateLists; checklist: Checklist | null };

/** The one row the plies and whether they are mirrored are read into: the layup as it is written, "[45/0/-45/90]s". */
export const PLIES_ROW = "plies";
const IN_PLIES = new Set([...PLY_KEYS, "symmetric"]);
const LAYUP_KEYS = new Set(["material_kind", "ply_thickness", "thickness"]);
const ANALYSIS_KEYS = new Set(["criteria", "f12_star"]);
const SUPPORT_KEYS = new Set(["grips", "region"]);

/** The group a row of the form is listed under, by the panel that edits it. */
export function groupOfKey(key: string): TreeGroupId | null {
  if (IN_PLIES.has(key) || LAYUP_KEYS.has(key)) return "layups";
  switch (panelOfKey(key)) {
    case "test": return "analysis";
    case "geometry": return "geometry";
    case "layup": return ANALYSIS_KEYS.has(key) ? "analysis" : "materials";
    case "loads": return SUPPORT_KEYS.has(key) ? "supports" : "loads";
    case "mesh": return "mesh";
    case "project": case "advanced": return "record";
    default: return null;
  }
}

const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** What a solve still needs: the check's problems once it blocked, else what the form plainly lacks. */
function needed({ form, plate, checklist }: CouponModel): string[] {
  if (checklist?.state === "ready") return [];
  if (checklist) {
    const failing = checklist.items.filter((item) => item.state === "fail" || item.state === "missing").map((item) => `${item.label}: ${item.message}`);
    return checklist.problems.length ? checklist.problems : failing;
  }
  if (!form.test) return ["What test or part this is"];
  return [...tensionMissing(form), ...(form.test === PLATE_TEST ? plateMissing(plate) : [])].map(capital);
}

/** A coupon's or a plate's record as the one tree. A row the engineer gave is theirs; a row left blank that the software chose is our
 * rule's, with its reason; a row with neither is not listed. */
export function couponTree(model: CouponModel): OneTree {
  const { form, plate, checklist } = model;
  const units = unitsOf(form);
  const chosen = new Map(builtLines(checklist, units).map((line) => [line.key, line]));
  const found = Object.fromEntries(TREE_GROUPS.map((id) => [id, [] as TreeRow[]])) as Record<TreeGroupId, TreeRow[]>;
  let plies = false;
  for (const panel of PANELS) {
    for (const key of visibleKeys(form, panel.id)) {
      const group = groupOfKey(key);
      if (!group) continue;
      if (IN_PLIES.has(key)) {
        const written = layupNotation(form);
        if (!plies && written) found.layups.push(row(PLIES_ROW, "Plies", written, "said"));
        plies = true;
        continue;
      }
      const field = fieldByKey[key];
      const given = (form[key] ?? "").trim();
      const built = chosen.get(key);
      if (given) found[group].push(row(key, labelFor(field, units), given, "said"));
      else if (built) found[group].push(row(key, built.label, built.value, "rule", built.reason));
    }
  }
  if (form[FOLLOWED_KEY] === "yes") found.analysis.push(row(FOLLOWED_KEY, FOLLOWED_LABEL, "yes", "said"));
  if (form.test === PLATE_TEST) {
    const words = plateWords(plate);
    const after = (name: string, line: string): string => capital(line.startsWith(`${name} `) ? line.slice(name.length + 1) : line);
    plate.supports.forEach((s, i) => found.supports.push(row(`S${i + 1}`, s.region, after(s.region, words[i]), "said", null, true)));
    plate.loads.forEach((l, i) => found.loads.push(row(`L${i + 1}`, l.region, after(l.region, words[plate.supports.length + i]), "said", null, true)));
    plate.regions.forEach((r, i) => found.geometry.push(row(`B${i + 1}`, r.name.trim() || "Box", words[plate.supports.length + plate.loads.length + i], "said", null, true)));
  }
  return { groups: groupsOf(found), needed: needed(model) };
}
