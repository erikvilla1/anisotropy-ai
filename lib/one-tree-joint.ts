/**
 * A bonded joint's table (ADR-0184) read into the one tree (ADR-0206 amendment 5): every value the joint's panels show is a row, by its
 * path in the table ("steps.0.length"), in the table's own units; what the engine does when a value is left empty (each adhesive answered
 * at its own limit, the shear reported at the steps' ends) is listed as our rule's. Nothing is computed here (ADR-0001).
 */
import { groupsOf, modelRow as row, type OneTree, type TreeGroupId, type TreeRow } from "./one-tree";
import { anyPlies, JOINT_UNIT_LABELS, JOINT_UNIT_WORDS, valueAt, type JointTable } from "./joint";

type Unit = "length" | "modulus" | "stress" | "load";
/** Each value of the table the tree lists: its path, its group, its words and the unit it is read in. */
export function jointPaths(joint: JointTable): { path: string; group: TreeGroupId; label: string; unit?: Unit }[] {
  return [
    { path: "adherends.load_in.name", group: "materials", label: "Load-in adherend" },
    { path: "adherends.load_in.modulus", group: "materials", label: "Load-in adherend's modulus", unit: "modulus" },
    { path: "adherends.load_out.name", group: "materials", label: "Load-out adherend" },
    { path: "adherends.load_out.modulus", group: "materials", label: "Load-out adherend's modulus", unit: "modulus" },
    ...(["load_in", "load_out"] as const).filter((side) => anyPlies(joint, side)).flatMap((side) => {
      const whose = side === "load_in" ? "Load-in adherend's" : "Load-out adherend's";
      return [{ path: `adherends.${side}.layup`, group: "materials" as const, label: `${whose} layup` }, { path: `adherends.${side}.library`, group: "materials" as const, label: `${whose} ply` },
        { path: `adherends.${side}.ply_thickness`, group: "materials" as const, label: `${whose} ply thickness`, unit: "length" as const }];
    }),
    ...joint.steps.flatMap((_, k) => [
      { path: `steps.${k}.length`, group: "geometry" as const, label: `Step ${k + 1}: length`, unit: "length" as const },
      { path: `steps.${k}.load_in_thickness`, group: "geometry" as const, label: `Step ${k + 1}: load-in adherend's thickness`, unit: "length" as const },
      { path: `steps.${k}.load_out_thickness`, group: "geometry" as const, label: `Step ${k + 1}: load-out adherend's thickness`, unit: "length" as const },
      { path: `steps.${k}.load_in_modulus`, group: "materials" as const, label: `Step ${k + 1}: load-in adherend's modulus`, unit: "modulus" as const },
      { path: `steps.${k}.load_out_modulus`, group: "materials" as const, label: `Step ${k + 1}: load-out adherend's modulus`, unit: "modulus" as const },
    ]),
    ...joint.adhesives.flatMap((_, k) => [
      { path: `adhesives.${k}.name`, group: "materials" as const, label: `Adhesive ${k + 1}` },
      { path: `adhesives.${k}.shear_modulus`, group: "materials" as const, label: `Adhesive ${k + 1}: shear modulus`, unit: "stress" as const },
      { path: `adhesives.${k}.shear_strength`, group: "materials" as const, label: `Adhesive ${k + 1}: shear strength`, unit: "stress" as const },
      { path: `adhesives.${k}.thickness`, group: "geometry" as const, label: `Adhesive ${k + 1}: bondline thickness`, unit: "length" as const },
    ]),
    { path: "applied.load", group: "loads", label: "Load per unit width", unit: "load" },
    { path: "stations.divisions", group: "reads", label: "Equal parts of each step" },
  ];
}

export function jointTree(joint: JointTable): OneTree {
  const units = JOINT_UNIT_LABELS[joint.units];
  const found: Partial<Record<TreeGroupId, TreeRow[]>> = {};
  for (const { path, group, label, unit } of jointPaths(joint)) {
    const value = valueAt(joint, path);
    if (value === undefined || value === "") continue;
    (found[group] ??= []).push(row(path, label, `${value}${unit ? ` ${units[unit]}` : ""}`, "said"));
  }
  if (valueAt(joint, "applied.load") === undefined) (found.loads ??= []).push(row("applied.load", "Load per unit width", "Each adhesive's elastic limit load", "rule"));
  if (valueAt(joint, "stations.divisions") === undefined) (found.reads ??= []).push(row("stations.divisions", "Shear stress reported", "At the steps' ends", "rule"));
  (found.record ??= []).push(row("units", "Units", JOINT_UNIT_WORDS[joint.units], "said"));
  return { groups: groupsOf(found), needed: [] };
}
