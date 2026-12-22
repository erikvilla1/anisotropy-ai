/** What an answer on the repair's or the joint's page was worked with, said beside it (ADR-0135 amendment 2, ADR-0184 amendment 19): the
 * values that are still the page's own example, and a last message that changed nothing. The page opens on an example, so a request that
 * stops leaves an answer that reads as the engineer's and is not. Words only; no number is worked here. */

import type { AgentRequest } from "./agent-requests";
import type { KindFlow } from "./plan-kinds";
import { EXAMPLE_JOINT, type JointTable } from "./joint";
import { EXAMPLE_REPAIR, EXTERNAL_REPAIR, kindOf, type RepairDescription, type RepairUnits } from "./repair";

/** One of the system's units in mm, MPa and N/mm, only to see that a value kept through a change of units is still the example's. */
const IN = 25.4, PSI = 0.00689476, LB_IN = 0.175127;
const SIZE: Record<RepairUnits, Record<"length" | "modulus" | "stress" | "load" | "none", number>> = {
  "mm-MPa": { length: 1, modulus: 1, stress: 1, load: 1, none: 1 },
  SI: { length: 1, modulus: 1000, stress: 1, load: 0.001, none: 1 },
  US: { length: IN, modulus: PSI * 1e6, stress: PSI * 1000, load: LB_IN, none: 1 },
  psi: { length: IN, modulus: PSI, stress: PSI, load: LB_IN, none: 1 },
};
type Kind = keyof (typeof SIZE)["SI"];
type Group = { says: string; values: readonly (readonly [string, Kind])[] };

const REPAIR_GROUPS: readonly Group[] = [
  { says: "the laminate's ply material", values: [["parent.library", "none"], ["parent.E1", "modulus"], ["parent.E2", "modulus"], ["parent.G12", "modulus"], ["parent.nu12", "none"]] },
  { says: "the laminate's layup", values: [["parent.layup", "none"]] },
  { says: "the patch", values: [["patch.library", "none"], ["patch.E1", "modulus"], ["patch.layup", "none"], ["patch.overlap", "length"]] },
  { says: "the steps", values: [["steps.count", "none"], ["steps.length", "length"], ["steps.plies", "none"]] },
  { says: "the adhesive", values: [["adhesive.shear_modulus", "stress"], ["adhesive.thickness", "length"], ["adhesive.shear_strength", "stress"]] },
  { says: "the load", values: [["applied.load", "load"]] },
];
const JOINT_GROUPS: readonly Group[] = [
  { says: "the adherends' moduli", values: [["adherends.load_in.modulus", "modulus"], ["adherends.load_out.modulus", "modulus"]] },
  { says: "the steps", values: [["steps.length", "none"], ...[0, 1, 2, 3].flatMap((n) => (["length", "load_in_thickness", "load_out_thickness"] as const).map((k) => [`steps.${n}.${k}`, "length"] as const))] },
  { says: "the adhesive", values: [["adhesives.0.shear_modulus", "stress"], ["adhesives.0.thickness", "length"], ["adhesives.0.shear_strength", "stress"]] },
  { says: "the load", values: [["applied.load", "load"]] },
];

const at = (table: unknown, path: string): unknown => path.split(".").reduce<unknown>((here, key) => (typeof here === "object" && here !== null ? (here as Record<string, unknown>)[key] : undefined), table);
const same = (a: unknown, b: unknown, kind: Kind, units: RepairUnits, from: RepairUnits): boolean => {
  if (typeof a === "number" && typeof b === "number") {
    const one = a * SIZE[units][kind], other = b * SIZE[from][kind];
    return Math.abs(one - other) <= 1e-4 * Math.max(Math.abs(one), Math.abs(other));
  }
  if (Array.isArray(a) && Array.isArray(b)) return a.length === b.length && a.every((v, i) => same(v, b[i], kind, units, from));
  return a === b;
};

function kept(table: unknown, example: unknown, groups: readonly Group[]): { says: string[]; whole: boolean } {
  const units = at(table, "units") as RepairUnits, from = at(example, "units") as RepairUnits;
  if (!(units in SIZE)) return { says: [], whole: false };
  const stated = groups.filter((g) => g.values.some(([path]) => at(example, path) !== undefined || at(table, path) !== undefined));
  const says = stated.filter((g) => g.values.every(([path, kind]) => same(at(table, path), at(example, path), kind, units, from))).map((g) => g.says);
  return { says, whole: says.length === stated.length };
}

const listed = (parts: string[]) => parts.length === 1 ? parts[0] : `${parts.slice(0, -1).join(", ")} and ${parts.at(-1)}`;
function said(what: "repair" | "joint", found: { says: string[]; whole: boolean }): string | null {
  if (!found.says.length) return null;
  if (found.whole) return `This is our example ${what}, not yours: every value here is the example's.`;
  return `Still our example's: ${listed(found.says)}. The answer is worked with ${found.says.length === 1 ? "it" : "them"}, so set ${found.says.length === 1 ? "it if yours differs" : "them if yours differ"}.`;
}

/** What of the repair is still the example of its kind, in one line, or null when every part of it was set. */
export const exampleRepairSaid = (repair: RepairDescription): string | null =>
  said("repair", kept(repair, kindOf(repair) === "external" ? EXTERNAL_REPAIR : EXAMPLE_REPAIR, REPAIR_GROUPS));
/** The same of the joint. */
export const exampleJointSaid = (joint: JointTable): string | null => said("joint", kept(joint, EXAMPLE_JOINT, JOINT_GROUPS));

export const unchangedSaid = (what: "repair" | "joint"): string => `Your last message changed nothing here. This is the ${what} as it was before it.`;

type Asked = { id: number; role: string; flow?: KindFlow; request?: AgentRequest; flows?: Record<number, KindFlow>; problem?: string | null };
const STOPPED = ["refused", "capped", "unavailable", "stopped"];
/** The entry of the last request of a chat, when it ended with nothing of it on the page: no plan could be made, or every one was refused.
 * Null where the last request changed the page, still waits for the engineer, or is being worked. */
export function lastStopped(entries: readonly Asked[]): number | null {
  const last = entries.filter((e) => e.role === "plan" || e.role === "request" || e.role === "problem").at(-1);
  if (!last) return null;
  if (last.role === "problem") return last.id;
  if (last.role === "plan") return last.flow && STOPPED.includes(last.flow.plan.state) ? last.id : null;
  const applied = Object.values(last.flows ?? {}).some((f) => f.stage === "approved");
  return !applied && last.request && STOPPED.includes(last.request.state) ? last.id : null;
}
