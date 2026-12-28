/** A bonded patch or overlap chosen by working each one (ADR-0238 amendment 4), in words, a graph and a table: from the engine's own choice as the
 * plan's step holds it. This file words and orders what it is given and works out no result (ADR-0001). */
import { cap, listed, withUnit, type CompareView } from "./compare-view";
import { valueOf, type Improved } from "./improve";
import { comparedLeavesOut, isPushed, loadIsOf, NOT_COMPARED, WHY_NOT_BENT, type JointReport } from "./joint";
import { NO_FACTOR_SAID, settles, withFactor, type Uncounted } from "./safety-factor";
import { shown, unitText } from "./repair";
import { CATEGORICAL } from "./studio-colors";

type Bond = { name: string; plies: number | null; lengths: number[]; overlap: number; long: number; load: number; first: string; fails: boolean; area: number; chosen: boolean };
export type BondDesign = {
  chosen: Bond; options: Bond[]; worked: number; steps: { length: number; plies: number | null; thickness: number }[]; by_plies: { name: string; points: { plies: number; load: number }[] }[];
  need: { load: number; met: boolean; any: boolean; /** "load" along the joint or "shear" in its plane, the kind of limit it is held against (ADR-0184 amendment 60); none in one kept from before */ kind?: "load" | "shear"; /** the load is the joint's own, stated with it, and none was asked of the bond */ stated?: boolean; /** the factor of safety stated, and the load times it (ADR-0184 amendment 50) */ factor?: number; needs?: number } | null; aim: "strongest" | "lightest"; damage: number | null; longest: number | null; width: number | null; ledge: number | null; drop: number | null;
  /** the factor of safety the joint holds, also where no load is asked of the bond */ factor?: number;
  /** what a lap fails at with the bending of its overlap in it, or why that can't be worked: it is chosen with its bond held flat; null for a joint this does not concern, none in one kept from before */
  bends?: { load: number | null; first: string | null; fails: boolean; why: string | null; /** whether that carries the load asked for, with its factor of safety */ met?: boolean; peel?: "checked" | "soft" | "unstated" } | null;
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
/** Why a value tried has no number beside the joint's own. */
const NOT_GIVEN: Record<string, string> = { soft: "the adhesive is too soft there for its peel to be worked by hand, and it may peel first",
  peel: "the adhesive's peel can be worked there and not in the joint as it is, so the two can't be compared", past: "the adhesive fails before the load stated",
  temperature: "the temperature change alone takes the adhesive past its elastic limit there, and what the joint carries after that is not worked" };
const partSaid = (found: Improved, side: "load_in" | "load_out"): string => { const name = found.adherends?.[side]?.trim(); return !name ? (side === "load_in" ? "the part the load comes in through" : "the part the load leaves through") : /^(?:the|an?|each)\s/i.test(name) ? name : `the ${name}`; };
/** Whether the factor of safety is in the numbers of the inputs tried: it is in a stress, worked at the load stated times it, and in no load (amendment 50). A
 * stress past the load stated need not keep the order of the changes, so that is said of a load alone. */
/** That the factor held is in none of the loads beside it. */
export const factorNotIn = (factor: number): string => `The factor of safety of ${shown(factor)} is not in these loads.`;
export const improvedFactor = ({ goal, factor }: Improved): string => goal === "peak"
  ? (factor ? `The factor of safety of ${shown(factor)} is in these stresses: they are at the load stated times it.` : "No factor of safety is in these stresses: they are at the load stated.")
  : factor ? `${factorNotIn(factor)} The order of the changes is the same with it.` : "The numbers here have no factor of safety in them. The order of the changes is the same with any.";
/** What stands under the inputs tried on a bonded joint (ADR-0184 amendment 47): the values with no number and why, the steps not tried, and what the numbers do not check. */
export function improvedUnder(found: Improved, uncounted: Uncounted = false): string[] {
  const why = new Map<string, string[]>();
  for (const r of found.rows ?? []) for (const o of r.options) if (o.no_load) why.set(o.no_load, [...(why.get(o.no_load) ?? []), `the ${r.name} at ${valueOf(r, o.value)}`]);
  const number = found.goal === "peak" ? "stress" : "load", bends = (w: string) => (WHY_NOT_BENT[w] ? `the bending can't be worked there: ${WHY_NOT_BENT[w]}` : (NOT_GIVEN[w] ?? "the bending can't be worked there"));
  return [...(uncounted ? [`Part of what you wrote is not counted in this. ${settles(uncounted)}`] : []), ...Array.from(why, ([w, at]) => `No ${number} is given for ${listed(at)}, as ${bends(w)}.`),
    ...(found.steps_not_tried ? ["An overlap cut into steps is not tried: the bending of a stepped one can't be worked here."] : []),
    ...(found.bending ? comparedLeavesOut(found.bending, unitText(found.length_unit ?? "mm"), (side) => partSaid(found, side), () => "the adhesive") : found.goal === "peak" ? [] : [NOT_COMPARED]),
    improvedFactor(found)];
}

/** The load a bond has to carry: the one asked for, or else the joint's own, times the factor of safety stated. */
const needed = (need: NonNullable<BondDesign["need"]>): number => need.needs ?? need.load;
const askedSaid = (need: NonNullable<BondDesign["need"]>): string => (need.stated ? "stated" : "asked for");
/** A load that is a shear in the joint's plane says so wherever it stands: a pull of the same number needs another length (amendment 60). */
const IN_PLANE = " of in-plane shear";
const kindSaid = (need: NonNullable<BondDesign["need"]>): string => (need.kind === "shear" ? IN_PLANE : "");
const neededSaid = (need: NonNullable<BondDesign["need"]>, force: string): string => (need.factor ? `the ${shown(needed(need))} ${force}${kindSaid(need)} needed, the ${shown(need.load)} ${force} ${askedSaid(need)}${withFactor(need.factor)}` : `the ${shown(need.load)} ${force}${kindSaid(need)} ${askedSaid(need)}`);
/** The bending of the overlap takes the bond chosen below the load it has to carry, though held flat it carries it. */
const shortBent = ({ bends, need }: BondDesign): boolean => !!need && typeof bends?.load === "number" && (bends.met === undefined ? bends.load < needed(need) : !bends.met);
/** Whether the bond chosen carries that load; no yes where part of the message is not counted or the overlap's bending takes it below (said above it). */
const needSaid = (d: BondDesign, force: string, uncounted: Uncounted): string[] => { const { need } = d, load = `${shown(d.chosen.load)} ${force}`; return !need ? [] : !need.met ? [`${load} is below ${neededSaid(need, force)}: nothing tried carries it.`]
  : uncounted || shortBent(d) ? [] : [`${load} is above ${neededSaid(need, force)}, ${d.bends ? "with the bond held flat" : "in what is checked"}${need.factor ? "" : `,${NO_FACTOR_SAID}`}.`]; };
/** The factor of safety under a bond laid out: what its load allows with it, or that none is applied; and what of the message is not counted, which stands first. */
function withNeed(view: CompareView, d: BondDesign, force: string, uncounted: Uncounted): CompareView {
  const load = typeof d.bends?.load === "number" ? Math.min(d.bends.load, d.chosen.load) : d.chosen.load, unworked = d.bends?.load === null ? ", with the bond held flat" : "", factor = d.need?.factor ?? (d.factor === 1 ? undefined : d.factor);
  const line = factor ? `With the factor of safety of ${shown(factor)} it allows ${shown(load / factor)} ${force}${unworked}. Every other load here is given without the factor.` : "No factor of safety is applied.";
  return { ...view, ...(uncounted ? { second: `Part of what you wrote is not counted in this. ${settles(uncounted)}`, rest: [...(view.second ? [view.second] : []), line, ...view.rest] } : { rest: [line, ...view.rest] }) };
}

/** What the bending of a lap's overlap makes of the one chosen, right under its headline. */
function bendsSaid(d: BondDesign, force: string): string | null {
  const b = d.bends;
  if (!b) return null;
  if (b.load === null) return `A lap with one bond bends as it is pulled and fails at less${b.why && WHY_NOT_BENT[b.why] ? `, and that can't be worked here: ${WHY_NOT_BENT[b.why]}` : ""}.`;
  const short = shortBent(d) ? ` That is below ${neededSaid(d.need!, force)}: the length is chosen with the bond held flat.` : "";
  return `It bends as it is pulled, and with that ${b.fails ? "it fails at" : "the adhesive reaches its strength at"} ${shown(b.load)} ${force}, first by ${b.first}.${short}${b.peel === "checked" ? "" : " Its peel is not checked."}`;
}

/** How the joint is loaded, for what its loads do not check: pushed, `single` where its overlap bends, or sheared in its plane alone, where there is no peel and nothing buckles. */
type Push = { pushed: boolean; single: boolean; sheared?: boolean };
export const pushOf = (report: Pick<JointReport, "loading" | "middle"> & Parameters<typeof isPushed>[0] | null | undefined): Push => ({ pushed: !!report && isPushed(report), single: !report?.middle, sheared: report?.loading === "shear" });
const shearedOf = (d: BondDesign, report?: Partial<Pick<JointReport, "loading">>): Push | undefined => (d.need?.kind === "shear" || report?.loading === "shear" ? { pushed: false, single: false, sheared: true } : undefined);
/** What the main sentence of a design says of its load (amendment 58): the peel is never in the one a length or a patch is chosen by. Where the lap's bending is worked
 * with its peel checked, the line right under it gives that load instead. */
const chosenIs = (d: BondDesign, push?: Push): string => (push?.sheared || d.need?.kind === "shear" ? IN_PLANE : d.bends?.peel === "checked" && d.bends.load !== null ? ", with the bond held flat" : loadIsOf(null, { flat: !!d.bends, ...push }));

/** The same for a length given by a rule, where no load stands beside it. */
const ruledFor = (d: BondDesign, push?: Push): string => { const said = chosenIs(d, push); return said === IN_PLANE ? ", for a load in in-plane shear" : said; };

/** What a bond laid out under a shear in its plane leaves open beside the rest: no strength of a part is worked for it. */
const partsOpen = (d: BondDesign, push?: Push): string[] => (push?.sheared || d.need?.kind === "shear" ? ["Whether either part breaks under a shear load in its plane is not checked."] : []);

const NUMBERS: Record<number, string> = { 2: "two" };
/** A bond sized by the rule its message gives: its shortest length first, then what each part of it is for. */
function ruledView(d: BondDesign, rule: NonNullable<BondDesign["rule"]>, uncounted: Uncounted, push?: Push): CompareView {
  const length = unitText(d.units.length), force = unitText(d.units.force), size = (v: number) => withUnit(shown(v, 4), length), { chosen } = d, longer = chosen.overlap > rule.each * (rule.doubler ? 2 : 1) * 1.0001;
  const side = rule.doubler ? chosen.overlap / 2 : chosen.overlap, bends = bendsSaid(d, force), flat = d.bends ? ", with the bond held flat" : "";
  return {
    lead: rule.doubler ? `The doubler needs ${size(side)} from its middle to its edge, ${size(chosen.overlap)} in all${ruledFor(d, push)}` : `The overlap needs to be ${size(side)}${ruledFor(d, push)}`,
    second: `${bends ? `${bends} ` : ""}The plastic zone takes ${size(rule.plastic)} and the elastic zone, ${shown(rule.times, 3)}/λ, takes ${size(rule.elastic)}${longer ? `. The least length asked for is longer than their sum, ${size(rule.each)}` : ""}.`,
    rest: [
      rule.first === null ? `It has to pass ${shown(rule.passes)} ${force}${d.need ? kindSaid(d.need) : ""}, ${rule.doubler ? `the doubler's share of the ${shown(rule.develops)} ${force} asked for` : `the load ${d.need ? askedSaid(d.need) : "asked for"}`}${d.need?.factor ? `,${withFactor(d.need.factor)}` : ""}.`
        : `The most the bond has to pass${rule.doubler ? " into the doubler" : ""} is ${shown(rule.passes)} ${force}, ${rule.doubler ? `the doubler's share of the joint's ${shown(rule.develops)} ${force}, ` : ""}set by ${rule.first === "adhesive" ? "the adhesive, however long the bond is" : chosen.first}.`,
      ...(typeof rule.most === "number" && rule.first !== "adhesive" ? [`A bond long enough can pass ${shown(rule.most)} ${force} before its adhesive fails, ${shown(rule.most / rule.passes, 3)} times that.`] : []),
      `The plastic zone is that load over the adhesive's shear strength${rule.bonds > 1 ? `, on ${NUMBERS[rule.bonds]} bonds` : ""}. 1/λ is the length over which the elastic bond hands the load across.`,
      `Worked at this length${flat}, the joint ${chosen.fails ? "fails at" : "reaches its adhesive's strength at"} ${shown(chosen.load)} ${force}, first by ${chosen.first}.`,
      ...(d.need?.stated || d.need?.met === false ? needSaid(d, force, uncounted) : []),
      ...partsOpen(d, push),
      "It is a design rule and has no margin of its own. It leaves out peel at the ends and what the adhesive does over years under load."],
    method: "Hand calculation · shear lag, with the adhesive's plastic zone · peel not included", graph: null,
    table: { caption: "How the length is made up", head: ["Part", `Length (${length})`], rows: [{ own: false, cells: ["Plastic zone", shown(rule.plastic, 4)] }, { own: false, cells: [`Elastic zone, ${shown(rule.times, 3)}/λ`, shown(rule.elastic, 4)] }, { own: true, cells: [rule.doubler ? "Middle to edge" : "Overlap", shown(rule.each, 4)] }] },
  };
}

const plural = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`;
/** What a hand calculation on the shear lag leaves out of a bonded patch, beside what every answer says. */
export const PATCH_LEAVES_OUT = "It leaves out peel at the patch's ends, the bending a one-sided patch brings, buckling where it is pushed, and the load the part itself carries beside the damage.";

/** `push`: whether the joint it is chosen for is pushed (`pushOf`). */
export function bondDesignView(d: BondDesign, report?: Pick<JointReport, "adherends" | "loading">, uncounted: Uncounted = false, push: Push | undefined = undefined): CompareView {
  if (d.need && !d.need.kind && report?.loading === "shear") { // kept from before the kind was told apart: the load asked may be a pull, held against the limit in shear
    const view = bondDesignView({ ...d, need: null }, report, uncounted, push);
    return { ...view, rest: [`The ${shown(d.need.load)} ${unitText(d.units.force)} asked for was held against the limit in in-plane shear alone, so nothing is said of it here. Ask again, and say whether it is a load along the joint or a shear.`, ...view.rest] };
  }
  return withNeed(d.rule ? ruledView(d, d.rule, uncounted, push ?? shearedOf(d, report)) : chosenView(d, uncounted, report, push ?? shearedOf(d, report)), d, unitText(d.units.force), uncounted);
}
function chosenView(d: BondDesign, uncounted: Uncounted, report?: Pick<JointReport, "adherends">, push?: Push): CompareView {
  const length = unitText(d.units.length), force = unitText(d.units.force), size = (v: number) => withUnit(shown(v, 4), length), { chosen, need } = d, plies = chosen.plies, patch = plies !== null;
  const named = d.options.some((o) => o.name), fails = (o: Bond) => (o.fails ? "it fails at" : "the adhesive reaches its strength at"), last = d.steps[d.steps.length - 1], step = d.steps[0];
  const said = report?.adherends?.load_in?.trim() ?? "part", part = /^(?:the|an?)\b/i.test(said) ? said : `the ${said}`, flat = d.bends ? ", with the bond held flat" : "", several = d.by_plies.filter((s) => s.points.length > 1);
  return {
    lead: patch ? `Use ${plural(plies, "ply", "plies")}${chosen.name ? `, ${chosen.name}` : ""}, in ${plural(d.steps.length, "step")}${d.damage === null ? "" : " on each side of the damage"}: ${fails(chosen)} ${shown(chosen.load)} ${force}${chosenIs(d, push)}`
      : `Overlap the parts by ${size(chosen.overlap)}${chosen.name ? ` with ${chosen.name}` : ""}: ${fails(chosen)} ${shown(chosen.load)} ${force}${chosenIs(d, push)}`,
    second: patch ? `${d.steps.length > 1 ? `The full ${size(last.thickness)} thickness reaches ${size(last.length)} from the ${d.damage === null ? "joint's end" : "edge of the damage"}, then one ply ends every ${size(step.length)}` : `The one ply reaches ${size(last.length)} from the ${d.damage === null ? "joint's end" : "edge of the damage"}`}. The bond is ${size(chosen.overlap)} long${d.damage === null ? "" : ` on each side and the whole patch ${size(chosen.long)}`}${d.width ? `, ${size(d.width)} wide` : ""}.`
      : bendsSaid(d, force),
    rest: [
      ...needSaid(d, force, uncounted),
      `It fails first by ${chosen.first}${flat}.`,
      ...partsOpen(d, push),
      ...(patch ? [`At its thickest the patch is ${shown(d.stiffness, 3)} times as stiff as ${part}.`] : []),
      ...(d.ledge !== null || d.drop !== null || d.longest !== null ? [`It keeps to ${listed([...(d.ledge === null ? [] : [`at least ${size(d.ledge)} past the damage`]), ...(d.drop === null ? [] : [`more than ${size(d.drop)} for each ply dropped`]), ...(d.longest === null ? [] : [`no more than ${size(d.longest)} in all`])])}.`] : []),
      ...(d.by_transfer.length ? [`No rule for the ${listed(d.by_transfer.map((key) => (key === "ledge" ? (patch ? "length past the damage" : "overlap") : "ply drops")))} was given, so it is set by the joint's own transfer length, 1/λ, over which the adhesive hands the load across.`] : []),
      ...(d.ply_aside ? ["Each laminate is worked by its own modulus and strength along the load, not by its ply's."] : []),
      `It is ${d.aim === "lightest" && need?.any ? `the lightest that carries the load${flat}` : `the one with the least material among those ${need?.met ? `that carry it${flat ? `${flat},` : ""} and are ` : ""}within 5 % of the strongest`}, of ${d.worked} worked.`,
      PATCH_LEAVES_OUT],
    method: `Hand calculation · shear lag · each ${patch ? "patch" : "overlap"} worked on its own · peel not included`,
    graph: several.length ? { title: "Load by number of plies", note: force, unit: force, across: "plies", limit: need ? { value: needed(need), label: `${need.factor ? "needed" : askedSaid(need)}, ${shown(needed(need))}` } : null,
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
