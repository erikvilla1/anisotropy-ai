/** What a bonded joint's numbers stand on (ADR-0184 amendment 50): which strength values and which load they were worked with, which factor of safety is counted and where,
 * and that nothing else is. Every yes, margin, load, length and layout the page gives has this line under it, whatever the model read of the message: a sentence it missed
 * ("hot, it keeps 60 percent of its strength") can be seen to be missing. It reads the joint worked and no message, so no wording can take it away. It never says "every":
 * what a message holds and nothing read is not known here. Pure; it computes nothing. */
import { listed } from "./compare-view";
import { JOINT_UNIT_LABELS, type JointTable } from "./joint";
import { shown, unitText } from "./repair";

/** The joints an answer was worked on, the one it is of first; and what else was tried in it. */
export type StandsOn = { joints: (JointTable | null | undefined)[]; /** the value compared, in the engine's words and by its path */ varied?: { name: string; path: string } | null;
  /** a load asked of a bond laid out, where it is not the joint's own */ need?: { load: number; unit: string } | null; /** materials tried beside the joint's own */ tried?: boolean };

const SIDES = ["load_in", "load_out"] as const;
const PLY = ["F1t", "F1c", "F2t", "F2c", "F6"] as const;
const or = (all: string[]): string => (all.length < 3 ? all.join(" or ") : `${all.slice(0, -1).join(", ")} or ${all[all.length - 1]}`);

/** The strengths of joints side by side: a value for each thing they are of, and all of them where they differ. */
function strengths(joints: JointTable[]): string[] {
  const found = new Map<string, string[]>();
  const add = (of: string, value: number | undefined, unit: string) => { if (value === undefined) return; const said = `${shown(Math.abs(value))} ${unit}`, all = found.get(of) ?? []; if (!all.includes(said)) found.set(of, [...all, said]); };
  for (const joint of joints) {
    const unit = unitText(JOINT_UNIT_LABELS[joint.units].stress), several = joint.adhesives.length > 1;
    joint.adhesives.forEach((a, i) => { const who = several ? a.name?.trim() || `adhesive ${i + 1}` : "the adhesive"; add(`${who} in shear`, a.shear_strength, unit); add(`${who} in peel`, a.peel_strength, unit); });
    for (const side of SIDES) {
      const a = joint.adherends[side], who = a.name?.trim() || (side === "load_in" ? "the load-in adherend" : "the load-out adherend");
      add(`${who} in tension`, a.tension_strength, unit); add(`${who} in compression`, a.compression_strength, unit);
      if (a.layup !== undefined && (a.library || PLY.some((key) => a[key] !== undefined))) found.set(`the plies of ${who}`, ["the strengths listed"]);
    }
  }
  return [...found].map(([of, values]) => `${or(values)} for ${of}`);
}
/** The load of joints side by side, or null where none is stated. */
function loads(joints: JointTable[]): string | null {
  const one = (joint: JointTable): string[] => { const unit = unitText(JOINT_UNIT_LABELS[joint.units].load), { load, shear } = joint.applied ?? {}; return [...(load === undefined ? [] : [`${shown(Math.abs(load))} ${unit}`]), ...(shear === undefined ? [] : [`${shown(Math.abs(shear))} ${unit} of in-plane shear`])]; };
  const all = [...new Set(joints.map((joint) => one(joint).join(" with ")).filter(Boolean))];
  return all.length ? or(all) : null;
}

/** The line itself. `named`: whether the words above it work a number with the factor of safety, or give all of them without it. */
export function standsOn({ joints, varied, need, tried }: StandsOn, factor: number | null, named: boolean): string {
  const worked = joints.filter((joint): joint is JointTable => !!joint?.adhesives && !!joint.adherends && JOINT_UNIT_LABELS[joint.units] !== undefined);
  const held = strengths(worked), load = [...(loads(worked) ? [loads(worked)!] : []), ...(need ? [`${shown(need.load)} ${need.unit} asked of the bond`] : [])];
  const strength = held.length ? `${held.length > 1 ? "strengths" : "a strength"} of ${listed(held)}` : worked.length ? "no stated strength" : "the strengths in the model when they were worked";
  const own = [...new Set(worked.map((joint) => (joint.safety?.factor && joint.safety.factor > 1 ? joint.safety.factor : null)))], ofEach = varied?.path === "safety.factor" || own.length > 1;
  const counted = ofEach ? "The factor of safety of each joint is counted once, on its load, and no other"
    : factor === null ? "No factor of safety is counted" : named ? `The factor of safety of ${shown(factor)} is counted once, on the load, and only where a line names it` : `The factor of safety of ${shown(factor)} is not in them`;
  return [`These numbers stand on ${strength}, and ${load.length ? `a load of ${listed(load)}` : worked.length ? "no stated load" : "the load there"}, as the model has them${varied && varied.path !== "safety.factor" ? `, with each value compared (${varied.name}) in its place` : ""}${tried ? ", and on the values stated for each material tried" : ""}.`,
    `${counted}.`, "No other lowering of a strength or raising of a load is counted.",
    `If you wrote of one, it is not in them: put it into the strength or the load and ask again${factor === null && !ofEach ? ", or state a factor of safety" : ""}.`].join(" ");
}
