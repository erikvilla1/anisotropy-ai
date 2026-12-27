/** A bonded patch or overlap chosen by working each one (ADR-0238 amendment 4), in words, a graph and a table: from the engine's own choice as the
 * plan's step holds it. This file words and orders what it is given and works out no result (ADR-0001). */
import { cap, listed, withUnit, type CompareView } from "./compare-view";
import type { Improved } from "./improve";
import { FACTOR_NOT_COUNTED, type JointReport } from "./joint";
import { shown, unitText } from "./repair";
import { CATEGORICAL } from "./studio-colors";

type Bond = { name: string; plies: number | null; lengths: number[]; overlap: number; long: number; load: number; first: string; fails: boolean; area: number; chosen: boolean };
export type BondDesign = {
  chosen: Bond; options: Bond[]; worked: number; steps: { length: number; plies: number | null; thickness: number }[]; by_plies: { name: string; points: { plies: number; load: number }[] }[];
  need: { load: number; met: boolean; any: boolean } | null; aim: "strongest" | "lightest"; damage: number | null; longest: number | null; width: number | null; ledge: number | null; drop: number | null;
  by_transfer: string[]; most: number; stiffness: number; /** the ply's own values stated beside a laminate's, and not used */ ply_aside?: boolean;
  /** the shortest overlap by the rule the message gives (ADR-0238 amendment 5): what the bond has to pass, and the two lengths it takes */
  rule?: { develops: number; first: string | null; passes: number; plastic: number; elastic: number; times: number; each: number; doubler: boolean; bonds: number; most: number | null } | null; units: { length: string; force: string };
};

/** A plan's design step, read from its change; null when it is not one. */
export function readBondDesign(change: unknown): BondDesign | null {
  const c = change as { action?: string; found?: Partial<BondDesign> } | null;
  if (typeof c !== "object" || c === null || c.action !== "design") return null;
  const f = c.found;
  return typeof f?.chosen?.load === "number" && Array.isArray(f.options) && Array.isArray(f.steps) && Array.isArray(f.by_plies) && typeof f.units?.force === "string" ? (f as BondDesign) : null;
}
/** A plan's improve step on a bonded joint, read from its change; null when it is not one. */
export function readImproved(change: unknown): Improved | null {
  const c = change as { action?: string; found?: Partial<Improved> } | null;
  return typeof c === "object" && c !== null && c.action === "improve" && (typeof c.found?.refused === "string" || Array.isArray(c.found?.rows)) ? (c.found as Improved) : null;
}

const NUMBERS: Record<number, string> = { 2: "two" };
/** A bond sized by the rule its message gives: its shortest length first, then what each part of it is for. */
function ruledView(d: BondDesign, rule: NonNullable<BondDesign["rule"]>): CompareView {
  const length = unitText(d.units.length), force = unitText(d.units.force), size = (v: number) => withUnit(shown(v, 4), length), { chosen } = d, longer = chosen.overlap > rule.each * (rule.doubler ? 2 : 1) * 1.0001;
  const side = rule.doubler ? chosen.overlap / 2 : chosen.overlap;
  return {
    lead: rule.doubler ? `The doubler needs ${size(side)} from its middle to its edge, ${size(chosen.overlap)} in all` : `The overlap needs to be ${size(side)}`,
    second: `The plastic zone takes ${size(rule.plastic)} and the elastic zone, ${shown(rule.times, 3)}/λ, takes ${size(rule.elastic)}${longer ? `. The least length asked for is longer than their sum, ${size(rule.each)}` : ""}.`,
    rest: [
      rule.first === null ? `It has to pass ${shown(rule.passes)} ${force}, ${rule.doubler ? `the doubler's share of the ${shown(rule.develops)} ${force} asked for` : "the load asked for"}.`
        : `The most the bond has to pass${rule.doubler ? " into the doubler" : ""} is ${shown(rule.passes)} ${force}, ${rule.doubler ? `the doubler's share of the joint's ${shown(rule.develops)} ${force}, ` : ""}set by ${rule.first === "adhesive" ? "the adhesive, however long the bond is" : chosen.first}.`,
      ...(typeof rule.most === "number" && rule.first !== "adhesive" ? [`A bond long enough can pass ${shown(rule.most)} ${force} before its adhesive fails, ${shown(rule.most / rule.passes, 3)} times that.`] : []),
      `The plastic zone is that load over the adhesive's shear strength${rule.bonds > 1 ? `, on ${NUMBERS[rule.bonds]} bonds` : ""}. 1/λ is the length over which the elastic bond hands the load across.`,
      `Worked at this length, the joint ${chosen.fails ? "fails at" : "reaches its adhesive's strength at"} ${shown(chosen.load)} ${force}, first by ${chosen.first}.`,
      "It is a design rule and has no margin of its own. It leaves out peel at the ends and what the adhesive does over years under load."],
    method: "Hand calculation · shear lag, with the adhesive's plastic zone · peel not included", graph: null,
    table: { caption: "How the length is made up", head: ["Part", `Length (${length})`], rows: [{ own: false, cells: ["Plastic zone", shown(rule.plastic, 4)] }, { own: false, cells: [`Elastic zone, ${shown(rule.times, 3)}/λ`, shown(rule.elastic, 4)] }, { own: true, cells: [rule.doubler ? "Middle to edge" : "Overlap", shown(rule.each, 4)] }] },
  };
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** What a hand calculation on the shear lag leaves out of a bonded patch, beside what every answer says. */
export const PATCH_LEAVES_OUT = "It leaves out peel at the patch's ends, the bending a one-sided patch brings, buckling where it is pushed, and the load the part itself carries beside the damage.";

export function bondDesignView(d: BondDesign, report?: Pick<JointReport, "adherends">): CompareView {
  const view = d.rule ? ruledView(d, d.rule) : strongestView(d, report);
  return { ...view, rest: [FACTOR_NOT_COUNTED, ...view.rest] };
}
function strongestView(d: BondDesign, report?: Pick<JointReport, "adherends">): CompareView {
  const length = unitText(d.units.length), force = unitText(d.units.force), size = (v: number) => withUnit(shown(v, 4), length), { chosen, need } = d, plies = chosen.plies, patch = plies !== null;
  const named = d.options.some((o) => o.name), fails = (o: Bond) => (o.fails ? "it fails at" : "the adhesive reaches its strength at"), last = d.steps[d.steps.length - 1], step = d.steps[0];
  const said = report?.adherends?.load_in?.trim() ?? "part", part = /^(?:the|an?)\b/i.test(said) ? said : `the ${said}`, several = d.by_plies.filter((s) => s.points.length > 1);
  return {
    lead: patch ? `Use ${plural(plies, "ply", "plies")}${chosen.name ? `, ${chosen.name}` : ""}, in ${plural(d.steps.length, "step")}${d.damage === null ? "" : " on each side of the damage"}: ${fails(chosen)} ${shown(chosen.load)} ${force}`
      : `Overlap the parts by ${size(chosen.overlap)}${chosen.name ? ` with ${chosen.name}` : ""}: ${fails(chosen)} ${shown(chosen.load)} ${force}`,
    second: patch ? `${d.steps.length > 1 ? `The full ${size(last.thickness)} thickness reaches ${size(last.length)} from the ${d.damage === null ? "joint's end" : "edge of the damage"}, then one ply ends every ${size(step.length)}` : `The one ply reaches ${size(last.length)} from the ${d.damage === null ? "joint's end" : "edge of the damage"}`}. The bond is ${size(chosen.overlap)} long${d.damage === null ? "" : ` on each side and the whole patch ${size(chosen.long)}`}${d.width ? `, ${size(d.width)} wide` : ""}.`
      : null,
    rest: [
      ...(need ? [need.met ? `That is above the ${shown(need.load)} ${force} asked for, in what is checked.` : `That is below the ${shown(need.load)} ${force} asked for: nothing tried carries it.`] : []),
      `It fails first by ${chosen.first}.`,
      ...(patch ? [`At its thickest the patch is ${shown(d.stiffness, 3)} times as stiff as ${part}.`] : []),
      ...(d.ledge !== null || d.drop !== null || d.longest !== null ? [`It keeps to ${listed([...(d.ledge === null ? [] : [`at least ${size(d.ledge)} past the damage`]), ...(d.drop === null ? [] : [`more than ${size(d.drop)} for each ply dropped`]), ...(d.longest === null ? [] : [`no more than ${size(d.longest)} in all`])])}.`] : []),
      ...(d.by_transfer.length ? [`No rule for the ${listed(d.by_transfer.map((key) => (key === "ledge" ? (patch ? "length past the damage" : "overlap") : "ply drops")))} was given, so it is set by the joint's own transfer length, 1/λ, over which the adhesive hands the load across.`] : []),
      ...(d.ply_aside ? ["Each laminate is worked by its own modulus and strength along the load, not by its ply's."] : []),
      `It is ${d.aim === "lightest" && need?.any ? "the lightest that carries the load" : "the one with the least material among those within 5 % of the strongest"}, of ${d.worked} worked.`,
      PATCH_LEAVES_OUT],
    method: `Hand calculation · shear lag · each ${patch ? "patch" : "overlap"} worked on its own · peel not included`,
    graph: several.length ? { title: "Load by number of plies", note: force, unit: force, across: "plies", limit: need ? { value: need.load, label: `asked for, ${shown(need.load)}` } : null,
      series: several.map((s, k) => ({ name: s.name || "As stated", color: CATEGORICAL[k % CATEGORICAL.length], points: s.points.map((p) => ({ x: p.plies, y: p.load })) })),
      bounds: Array.from(new Set(several.flatMap((s) => s.points.map((p) => p.plies)))).sort((a, b) => a - b).map((x) => ({ x, label: String(x) })),
      marks: patch ? [{ x: plies, y: chosen.load, text: shown(chosen.load) }] : [], alt: `The load the joint carries by the patch's number of plies, in ${force}` } : null,
    table: { caption: "The best of each choice beside it", head: [...(named ? ["Material"] : []), ...(patch ? ["Plies"] : []), `Bond (${length})`, ...(patch && d.damage !== null ? [`Patch (${length})`] : []), `Load (${force})`, "First by"],
      rows: d.options.map((o) => ({ own: o.chosen, cells: [...(named ? [o.name || "As stated"] : []), ...(patch ? [String(o.plies)] : []), shown(o.overlap, 4), ...(patch && d.damage !== null ? [shown(o.long, 4)] : []), shown(o.load), /adhesive/.test(o.first) ? "Adhesive" : cap(o.first)] })) },
  };
}
/** The steps of the patch chosen, from its tip in. */
export const bondStepsTable = (d: BondDesign): CompareView["table"] => { const length = unitText(d.units.length); return { caption: "The steps of the patch, from its tip in", head: ["Step", "Plies", `Length (${length})`, `Thickness (${length})`],
  rows: d.steps.map((s, k) => ({ own: false, cells: [String(k + 1), s.plies === null ? "–" : String(s.plies), shown(s.length, 4), shown(s.thickness, 4)] })) }; };
