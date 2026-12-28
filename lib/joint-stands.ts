/** What a bonded joint's numbers stand on (ADR-0184 amendment 50): which strength values and which load they were worked with, which factor of safety is counted and where,
 * and that nothing else is. Every yes, margin, load, length and layout the page gives has this line under it, whatever the model read of the message: a sentence it missed
 * ("hot, it keeps 60 percent of its strength") can be seen to be missing. It reads the joint worked and no message, so no wording can take it away. It never says "every":
 * what a message holds and nothing read is not known here. Pure; it computes nothing. */
import { listed } from "./compare-view";
import { JOINT_UNIT_LABELS, type JointTable } from "./joint";
import { shown, unitText } from "./repair";

/** The joints an answer was worked on, the one it is of first; and what else was tried in it. */
export type StandsOn = { joints: (JointTable | null | undefined)[]; /** each value compared, in the engine's words and by its path, with what it was compared at */ varied?: { name: string; path: string; rows?: readonly { value: number }[] }[];
  /** the loads asked of a bond laid out, where they are not the joint's own */ need?: { load: number; unit: string; push?: boolean; /** a shear in the joint's plane, and no pull or push */ shear?: boolean }[]; /** materials tried beside the joint's own */ tried?: boolean;
  /** whether the reply works two loads together, one held while the other is raised: no other answer uses a load held */ together?: boolean };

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
const pullOr = (push: boolean): string => (push ? "a push" : "a pull");
/** A load along the joint as a pull or a push, which are not checked alike: a pushed lap does not bend as a pulled one does. */
const along = (load: number, unit: string): string => (load === 0 ? `a load of 0 ${unit}` : `${pullOr(load < 0)} of ${shown(Math.abs(load))} ${unit}`);
const forceOf = (joint: JointTable): string => unitText(JOINT_UNIT_LABELS[joint.units].load);
/** The load of joints side by side, or null where none is stated. */
function loads(joints: JointTable[]): string | null {
  const one = (joint: JointTable): string[] => { const unit = forceOf(joint), { load, shear } = joint.applied ?? {}; return [...(load === undefined ? [] : [along(load, unit)]), ...(shear === undefined ? [] : [`${shown(Math.abs(shear))} ${unit} of in-plane shear`])]; };
  const all = [...new Set(joints.map((joint) => one(joint).join(" with ") || "no stated load"))];
  return all.some((said) => said !== "no stated load") ? or(all) : null;
}
/** The loads held while the other is raised, each as it is stated: a load, or a share of its own limit. */
const heldLoads = (joints: JointTable[]): string[] => [...new Set(joints.flatMap((joint) => (joint.held ?? []).flatMap((each) => [
  ...(each.load === undefined ? [] : [`${along(each.load, forceOf(joint))} along the joint`]), ...(each.shear === undefined ? [] : [`${shown(Math.abs(each.shear))} ${forceOf(joint)} of in-plane shear`]),
  ...(each.load_share === undefined ? [] : [`${shown(Math.abs(each.load_share))} of the limit along the joint alone`]), ...(each.shear_share === undefined ? [] : [`${shown(Math.abs(each.shear_share))} of the limit in in-plane shear alone`])])))];
const capital = (text: string): string => text.charAt(0).toUpperCase() + text.slice(1);

/** The line itself. `named`: whether the words above it work a number with the factor of safety, or give all of them without it. */
export function standsOn({ joints, varied = [], need = [], tried, together }: StandsOn, factor: number | null, named: boolean): string {
  const worked = joints.filter((joint): joint is JointTable => !!joint?.adhesives && !!joint.adherends && JOINT_UNIT_LABELS[joint.units] !== undefined);
  // a shear asked of a bond is on the joint as well, to be worked with it: one load, named once
  const sheared = need.filter((n) => n.shear).map((n) => n.load), asShear = worked.length > 0 && worked.every((joint) => !joint.applied?.load && sheared.includes(joint.applied?.shear ?? NaN)), own = asShear ? null : loads(worked);
  const strong = strengths(worked), asked = need.map((n) => `${n.shear ? "an in-plane shear" : pullOr(!!n.push)} of ${shown(Math.abs(n.load))} ${n.unit} asked of the bond`), load = [...(own ? [own] : []), ...new Set(asked)], beside = heldLoads(worked);
  // the kind of load that nothing here has, so that one the reading missed is seen to be missing, however it was written
  const has = (kind: "load" | "shear"): boolean => need.some((n) => !!n.shear === (kind === "shear")) || varied.some((v) => v.path.startsWith(`applied.${kind}`)) || worked.some((joint) => joint.applied?.[kind] !== undefined || (joint.held ?? []).some((each) => each[kind] !== undefined || each[`${kind}_share`] !== undefined));
  const without = !load.length ? "" : !has("shear") ? " and no in-plane shear" : !has("load") ? " and no pull or push" : "";
  const strength = strong.length ? `${strong.length > 1 ? "strengths" : "a strength"} of ${listed(strong)}` : worked.length ? "no stated strength" : "the strengths in the model when they were worked";
  const factors = [...new Set(worked.map((joint) => (joint.safety?.factor && joint.safety.factor > 1 ? joint.safety.factor : null)))], ofEach = varied.some((v) => v.path === "safety.factor") || factors.length > 1;
  // with no load stated the engine works a load along the joint as a pull; with a temperature change it gives both ways, and says which is which
  const none = worked.some((joint) => joint.temperature) ? "no stated load" : "no stated load, so that a limit along the joint is for a pull";
  const compared = [...new Set(varied.filter((v) => v.path !== "safety.factor").map((v) => {
    const ways = v.path === "applied.load" ? [...new Set((v.rows ?? []).filter((row) => row.value !== 0).map((row) => pullOr(row.value < 0)))] : [];
    return ways.length ? `${v.name}, ${ways.length > 1 ? "a pull or a push as its sign says" : `each ${ways[0]}`}` : v.name;
  }))];
  const counted = ofEach ? "The factor of safety of each joint is counted once, on its load, and no other"
    : factor === null ? "No factor of safety is counted" : named ? `The factor of safety of ${shown(factor)} is counted once, on the load, and only where a line names it` : `The factor of safety of ${shown(factor)} is not in them`;
  return [`These numbers stand on ${strength}, and ${load.length ? `${listed(load)}${without}` : worked.length ? none : "the load there"}, as the model has them${compared.length ? `, with each value compared (${compared.join("; ")}) in its place` : ""}${tried ? ", and on the values stated for each material tried" : ""}.`,
    ...(beside.length ? [together ? `Held beside the load that is raised, where a line says so: ${listed(beside)}.` : `${capital(listed(beside))} ${beside.length > 1 ? "are" : "is"} held in the model and ${beside.length > 1 ? "are" : "is"} not used in these numbers.`] : []),
    `${counted}.`, "No other lowering of a strength or raising of a load is counted.",
    `If you wrote of one, it is not in them: put it into the strength or the load and ask again${factor === null && !ofEach ? ", or state a factor of safety" : ""}.`].join(" ");
}
