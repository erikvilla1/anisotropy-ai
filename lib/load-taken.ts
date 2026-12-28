/** How the load an answer rests on was taken, said right under the answer's lead (`checkYours`), and the values it was worked with, beside it and never folded: a load
 * told for one bolt or one strap, or a value put under another's name, shows in no other place. Written from the values the solver was given and
 * never from the message, so it holds however the message was worded. Every number is the engineer's or the engine's. */
import type { BoltedReport, BoltedTable } from "./bolted";
import { withUnit } from "./compare-view";
import { JOINT_UNIT_LABELS, PEEL_IS, runsOnLine, type JointReport, type JointTable } from "./joint";
import type { JointSaid } from "./joint-chat";
import { JOINT_CHANGED, jointSolvedLine, withSolved } from "./joint-other-case";
import { jointFigures, valueRows, type JointForm } from "./joint-card";
import { checkYours, type Checks } from "./load-stands";
import { shown, unitText } from "./repair";

/** What an answer was worked with, as its card shows it under the answer. `before`: the answer tries other values of one of them, so they are the joint's own
 * and not what every row was worked with. `from`: what the message's own numbers were worked out to, and on what (`workedOut`). Every card has to say it, so it is
 * never left out by default: empty only where another card of the same reply says it, or where no message was read. */
export type ValuesUsed = { /** the joint the numbers are for, in one line, or what a scarf was worked with */ solved?: string; taken: Checks | null; from: readonly string[]; values: readonly { is: string; value: string }[]; before?: boolean; /** what the values are of, where it is no joint: "scarf" */ of?: string };
export const usedTitle = ({ before, of = "joint" }: ValuesUsed): string => (before ? `Your ${of}'s values, before the ones tried here` : "Values used");

type Varies = { load?: boolean; bolts?: boolean };
const num = (value: unknown): number | null => (typeof value === "number" ? value : null);

/** Of a bolted joint or patch, there for every answer. `varies`: what the answer goes through values of, which is then not said as one number. */
export function boltedLoadTaken(table: BoltedTable, report: BoltedReport, varies: Varies = {}): Checks {
  const applied = (table.applied ?? {}) as Record<string, unknown>, load = num(applied.load), force = num(applied.force), strip = num(applied.strip);
  const units = report.units, patch = report.kind === "patch", double = report.shear === "double", onStrip = load === null && force !== null && strip !== null && report.strip.width !== null;
  const counted = report.strip.width === null || report.one_line || report.strip.whole; // else the bolts across the whole width are not told
  const count = !varies.bolts && counted ? report.rows.reduce((sum, r) => sum + r.bolts, 0) : null;
  const told = (Array.isArray(table.rows) ? table.rows as { bolts?: number }[] : []).every((r) => typeof r.bolts === "number");
  const plates = double && !patch ? " and both outer plates" : "", side = patch ? " on each side of the hole" : "", together = count === 1 && !(double && !patch) ? "" : " together";
  const all = count === null ? (onStrip ? `all the bolts in it${side}${plates}` : `all its bolts${side}${plates}`)
    : count === 1 ? (double && !patch ? "both shear planes of its one bolt" : told ? `its one bolt${side}` : `counted as one bolt${side}`)
    : report.one_line ? `one line of ${count} bolts${side}${plates}` : `all ${count} bolts${side}${plates}`;
  const the = `the whole ${patch ? "patch" : "joint"}`, half = report.half ? ", and the loads in this answer are on half of it" : "";
  if (load === null && force === null) return (varies.load ? null : boltLoadsTaken(table, report, varies)) ?? { every: report.half ? "half of the joint" : `${the}, ${all}${together}` };
  if (varies.load) return { every: `${onStrip ? `each ${withUnit(shown(strip!, 6), unitText(units.length))} of the ${patch ? "patch" : "joint"}'s width` : the}, ${all}${together}${half}` };
  const said = load !== null ? withUnit(shown(load, 6), unitText(units.load)) : withUnit(shown(force!, 6), unitText(units.force));
  const on = onStrip ? `each ${withUnit(shown(strip!, 6), unitText(units.length))} of the ${patch ? "patch" : "joint"}'s width` : the;
  // what that makes on each bolt, however the load was worded: a load given for each bolt, row or plane and taken for another shows here. It is the engine's own bolt loads
  // added up, brought to the whole joint where the engine counts on half of it, and never worked from the load again
  const loads = report.at?.what === "applied" && !onStrip && (load === null || report.strip.whole) ? report.rows.map((r) => num(r.bolt_load)) : [];
  const whole = loads.length && loads.every((v) => v !== null) ? loads.reduce<number>((sum, v, k) => sum + v! * report.rows[k].bolts, 0) * (report.half ? 2 : 1) : null;
  const each = count !== null && count > 1 && whole !== null ? ` (${withUnit(shown(whole / count, 6), unitText(units.force))} on each bolt on average${double ? ", through both its shear planes" : ""})` : "";
  return { load: `${said} on ${on}, ${all}${together}${each}${half}` };
}

/** Of a joint whose load is stated on its bolts: what each carries, through how many shear planes, and the whole load it makes. */
function boltLoadsTaken(table: BoltedTable, report: BoltedReport, varies: Varies): Checks | null {
  const loads = (Array.isArray(table.rows) ? table.rows as { bolt_load?: number }[] : []).map((r) => num(r.bolt_load)), stated = loads.filter((v) => v !== null);
  if (!stated.length) return null;
  const double = report.shear === "double", counted = !varies.bolts && (report.strip.width === null || report.one_line || report.strip.whole), every = stated.length === report.rows.length;
  const count = counted ? report.rows.reduce((sum, r) => sum + r.bolts, 0) : null;
  const force = (v: number) => withUnit(shown(v, 6), unitText(report.units.force)), alike = every && stated.every((v) => v === stated[0]);
  const planes = double ? ", through both its shear planes together" : "", on = `the whole ${report.kind === "patch" ? "patch" : "joint"}`;
  const total = every && count !== null ? `, which makes ${force(stated.reduce((sum, v, k) => sum + v * report.rows[k].bolts, 0))} on ${on}, ${count === 1 ? "its one bolt" : `all ${count} bolts together`}` : "";
  return { load: `${alike ? `${force(stated[0])} on each bolt` : `${listed(stated.map((v) => force(v)))} on each bolt of ${every ? "its rows, in their order" : "the rows it is stated for"}`}${planes}${total}` };
}
const listed = (list: readonly string[]): string => (list.length < 2 ? list.join("") : `${list.slice(0, -1).join(", ")} and ${list.at(-1)}`);

const OUTER = [/\b(strap)s?\b/i, /\b(doubler)s?\b/i, /\b(splice plate)s?\b/i, /\b(patch)(?:es)?\b/i, /\b(plate)s?\b/i, /\b(skin)s?\b/i];
/** The two outside parts of a double lap, by the word the engineer has for one: "straps", "outer parts" where there is none. */
function outerWord(joint: JointTable): string {
  if (joint.doubler) return "doublers";
  const name = joint.adherends[joint.middle === "load_in" ? "load_out" : "load_in"].name ?? "", word = OUTER.map((of) => of.exec(name)?.[1].toLowerCase()).find((w) => w);
  return !word ? "outer parts" : word === "strap" || word === "doubler" ? `${word}s` : `outer ${word}${word === "patch" ? "es" : "s"}`;
}

/** Of a bonded joint, there for every answer. `report`, where the answer keeps one, gives the total on the width and each side's part; `varies`, as above, or
 * `bonds` where the answer holds joints of several kinds. */
export function jointLoadTaken(joint: JointTable, report?: JointReport | null, varies: { load?: boolean; bonds?: boolean } = {}): Checks {
  const { load, shear } = joint.applied ?? {}, stated = load !== undefined || shear !== undefined;
  if (varies.bonds) return EVERY_BOND;
  const on = !joint.middle ? "the whole joint, its one bond" : joint.doubler ? "the part and both doublers together" : `the whole joint, both ${outerWord(joint)} together`;
  if (varies.load || !stated) return { every: on };
  const unit = unitText(JOINT_UNIT_LABELS[joint.units].load), one = load !== undefined && shear === undefined || load === undefined;
  const total = one && report?.total && report.total.load ? report.total : null, each = one && joint.middle && !joint.doubler ? report?.load_each : null;
  const value = (v: number, of: string) => withUnit(shown(Math.abs(v), 6), of);
  const words = [...(load === undefined ? [] : [`${total ? `${value(total.load, unitText(total.unit))} (${value(load, unit)})` : value(load, unit)}${load < 0 ? " in compression" : ""}`]),
    ...(shear === undefined ? [] : [`${total && load === undefined ? `${value(total.load, unitText(total.unit))} (${value(shear, unit)})` : value(shear, unit)} of shear`])];
  const part = typeof each === "number" ? ` (${total && report?.bonds ? value(total.load / report.bonds, unitText(total.unit)) : value(each, unit)} on each)` : "";
  return { load: `${words.join(" and ")} on ${on}${part}` };
}
/** Where the answer holds joints of several kinds, or the joint it was worked on is no longer kept. */
export const EVERY_BOND: Checks = { every: "the whole of its joint, every bond together" };

/** Whether the paths an answer goes through values of change its load, its bolts or its bonds. */
export function variesBy(paths: readonly string[]): { load: boolean; bolts: boolean; bonds: boolean } {
  const has = (of: RegExp) => paths.some((path) => of.test(path));
  return { load: has(/\bapplied\b/), bolts: has(/\brows\b|\bpitch\b|\bwidth\b/), bonds: has(/\b(?:middle|doubler)\b/) };
}

/** What was worked out and the values as lines, for an answer shown as text and not on a card. */
export const usedLines = ({ from, values }: Omit<ValuesUsed, "taken">): string[] => [...from, ...(values.length ? [`Values used. ${values.map((v) => `${v.is}: ${v.value}`).join("; ")}.`] : [])];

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

/** A bonded joint's answer given as text, with how its load was taken first, then the joint it is of, what that load was worked out from (`from`, empty only where the card around it says
 * it) and its values, or, where it tells no load, that joint alone. `report` is null where the joint's own is not at hand. `onPage`: the joint is still the one the page shows; where it is
 * not, the answer says so last (amendment 61). */
export function withUsed(said: JointSaid, joint: JointTable, report: JointReport | null, from: readonly string[], onPage = true): JointSaid {
  return said.kind !== "answer" ? said : !tellsLoad(said, report) ? withSolved(said, joint, onPage)
    : { ...said, lines: [checkYours(jointLoadTaken(joint, report))!, ...said.lines, jointSolvedLine(joint), ...usedLines({ from, values: valueRows(joint) }), ...(onPage ? [] : [JOINT_CHANGED])] };
}
