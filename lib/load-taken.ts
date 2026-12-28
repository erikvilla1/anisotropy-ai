/** How the load an answer rests on was taken, in one sentence, and the values it was worked with: said beside the answer and never folded, as a load
 * told for one bolt or one strap, or a value put under another's name, shows in no other place. Written from the values the solver was given and
 * never from the message, so it holds however the message was worded. Every number is the engineer's or the engine's. */
import type { BoltedReport, BoltedTable } from "./bolted";
import { withUnit } from "./compare-view";
import { JOINT_UNIT_LABELS, PEEL_IS, runsOnLine, type JointReport, type JointTable } from "./joint";
import type { JointSaid } from "./joint-chat";
import { JOINT_CHANGED, jointSolvedLine, withSolved } from "./joint-other-case";
import { jointFigures, valueRows, type JointForm } from "./joint-card";
import { shown, unitText } from "./repair";

/** What an answer was worked with, as its card shows it under the answer. `before`: the answer tries other values of one of them, so they are the joint's own
 * and not what every row was worked with. */
export type ValuesUsed = { /** the joint the numbers are for, in one line */ solved?: string; taken: string | null; values: readonly { is: string; value: string }[]; before?: boolean; /** what the values are of, where it is no joint: "scarf" */ of?: string };
export const usedTitle = ({ before, of = "joint" }: ValuesUsed): string => (before ? `Your ${of}'s values, before the ones tried here` : "Values used");

type Varies = { load?: boolean; bolts?: boolean };
const num = (value: unknown): number | null => (typeof value === "number" ? value : null);

/** Of a bolted joint or patch: null where no load is stated for it, or where it has one bolt in single shear and nothing can be mistaken. `varies`: what the
 * answer goes through values of, which is then not said as one number. */
export function boltedLoadTaken(table: BoltedTable, report: BoltedReport, varies: Varies = {}): string | null {
  const applied = (table.applied ?? {}) as Record<string, unknown>, load = num(applied.load), force = num(applied.force), strip = num(applied.strip);
  if (load === null && force === null) return null;
  const units = report.units, patch = report.kind === "patch", double = report.shear === "double", onStrip = load === null && strip !== null && report.strip.width !== null;
  const counted = report.strip.width === null || report.one_line || report.strip.whole; // else the bolts across the whole width are not told
  const count = !varies.bolts && counted ? report.rows.reduce((sum, r) => sum + r.bolts, 0) : null;
  const told = (Array.isArray(table.rows) ? table.rows as { bolts?: number }[] : []).every((r) => typeof r.bolts === "number");
  const said = varies.load ? "Each load" : load !== null ? withUnit(shown(load, 6), unitText(units.load)) : withUnit(shown(force!, 6), unitText(units.force));
  const plates = double && !patch ? " and both outer plates" : "", side = patch ? " on each side of the hole" : "";
  if (count === 1 && !double && told) return null;
  const all = count === null ? (onStrip ? `all the bolts in it${side}${plates}` : `all its bolts${side}${plates}`)
    : count === 1 ? (double && !patch ? "both shear planes of its one bolt" : `taken as one bolt${side}`)
    : report.one_line ? `one line of ${count} bolts${side}${plates}` : `all ${count} bolts${side}${plates}`;
  const together = count === 1 && !(double && !patch) ? "" : " together";
  const on = onStrip ? `each ${withUnit(shown(strip!, 6), unitText(units.length))} of the ${patch ? "patch" : "joint"}'s width` : `the whole ${patch ? "patch" : "joint"}`;
  return `${said} taken as the load on ${on}, ${all}${together}.${report.half ? " The answer gives loads on half of it." : ""}`;
}

const OUTER = [/\b(strap)s?\b/i, /\b(doubler)s?\b/i, /\b(splice plate)s?\b/i, /\b(patch)(?:es)?\b/i, /\b(plate)s?\b/i, /\b(skin)s?\b/i];
/** The two outside parts of a double lap, by the word the engineer has for one: "straps", "outer parts" where there is none. */
function outerWord(joint: JointTable): string {
  if (joint.doubler) return "doublers";
  const name = joint.adherends[joint.middle === "load_in" ? "load_out" : "load_in"].name ?? "", word = OUTER.map((of) => of.exec(name)?.[1].toLowerCase()).find((w) => w);
  return !word ? "outer parts" : word === "strap" || word === "doubler" ? `${word}s` : `outer ${word}${word === "patch" ? "es" : "s"}`;
}

/** Of a bonded joint: null where no load is stated, or where it has one bond. `report`, where the answer keeps one, gives the total on the width and each
 * side's part; `varies`, as above, or `bonds` where the answer holds joints of several kinds. */
export function jointLoadTaken(joint: JointTable, report?: JointReport | null, varies: { load?: boolean; bonds?: boolean } = {}): string | null {
  const { load, shear } = joint.applied ?? {}, stated = load !== undefined || shear !== undefined;
  if (varies.bonds) return stated || varies.load ? "Each load is taken as the load on the whole of its joint, every bond together." : null;
  if (!joint.middle || !(stated || varies.load)) return null;
  const on = joint.doubler ? "the part and both doublers together" : `the whole joint, both ${outerWord(joint)} together`;
  if (varies.load) return `Each load taken as the load on ${on}.`;
  const unit = unitText(JOINT_UNIT_LABELS[joint.units].load), one = load !== undefined && shear === undefined || load === undefined;
  const total = one && report?.total && report.total.load ? report.total : null, each = one && !joint.doubler ? report?.load_each : null;
  const value = (v: number, of: string) => withUnit(shown(Math.abs(v), 6), of);
  const words = [...(load === undefined ? [] : [`${total ? `${value(total.load, unitText(total.unit))} (${value(load, unit)})` : value(load, unit)}${load < 0 ? " in compression" : ""}`]),
    ...(shear === undefined ? [] : [`${total && load === undefined ? `${value(total.load, unitText(total.unit))} (${value(shear, unit)})` : value(shear, unit)} of shear`])];
  const part = typeof each === "number" ? `: ${total && report?.bonds ? value(total.load / report.bonds, unitText(total.unit)) : value(each, unit)} on each` : "";
  return `${words.join(" and ")} taken as the load on ${on}${part}.`;
}

/** Whether the paths an answer goes through values of change its load, its bolts or its bonds. */
export function variesBy(paths: readonly string[]): { load: boolean; bolts: boolean; bonds: boolean } {
  const has = (of: RegExp) => paths.some((path) => of.test(path));
  return { load: has(/\bapplied\b/), bolts: has(/\brows\b|\bpitch\b|\bwidth\b/), bonds: has(/\b(?:middle|doubler)\b/) };
}

/** The same as lines, for an answer shown as text and not on a card. */
export const usedLines = ({ taken, values }: ValuesUsed): string[] => [...(taken ? [taken] : []), ...(values.length ? [`Values used. ${values.map((v) => `${v.is}: ${v.value}`).join("; ")}.`] : [])];

/** Whether an answer in words tells a load or a stress of the joint, read from its own text and never from the kind of question it answers, so that no kind,
 * and none made later, can tell one without its values (ADR-0184 amendment 49). Every number counts but those of two sentences that hold no load: what the
 * peel is for, the same on every joint, and how far the parts have to run on, a length. A number too many costs a list nobody needed; one too few, a load alone. */
export function tellsLoad({ heading, lines }: { heading: string | null; lines: readonly string[] }, report: JointReport | null): boolean {
  const left = [PEEL_IS, report ? runsOnLine(report) : null].reduce<string>((text, line) => (line ? text.split(line).join(" ") : text), [heading ?? "", ...lines].join("\n"));
  return /\d/.test(left);
}
/** The same of a card's answers, whose drawings tell a stress or a load too. */
export const cardTellsLoad = (answers: readonly { said: JointSaid; form: JointForm }[], report: JointReport): boolean =>
  answers.some((a) => tellsLoad(a.said, report) || jointFigures(a.said.asks, a.form, report).length > 0);

/** A bonded joint's answer given as text, with the joint it is of, how its load was taken and its values after it, or, where it tells no load, that joint alone. `report` is null where the joint's own is not at hand.
 * `onPage`: the joint is still the one the page shows; where it is not, the answer says so last (amendment 61). */
export function withUsed(said: JointSaid, joint: JointTable, report: JointReport | null, onPage = true): JointSaid {
  return said.kind !== "answer" ? said : !tellsLoad(said, report) ? withSolved(said, joint, onPage)
    : { ...said, lines: [...said.lines, jointSolvedLine(joint), ...usedLines({ taken: jointLoadTaken(joint, report), values: valueRows(joint) }), ...(onPage ? [] : [JOINT_CHANGED])] };
}
