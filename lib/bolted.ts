/** A bolted joint's or patch's answer in words, rows and bars (ADR-0236), from the engine's report. Every number is stated by the engineer
 * or answered by the engine (ADR-0001); this file words, orders and picks, and computes nothing else. Pure, so `tests/bolted.test.ts` holds it. */
import type { Checks } from "./load-stands";
import { cap, listed, withUnit, type CompareView } from "./compare-view";
import type { Improved } from "./improve";
import { REPAIR_UNIT_LABELS, shown, unitText, type RepairUnits } from "./repair";

export type BoltedSide = "inner" | "outer";
export type BoltedTable = { units?: string } & Record<string, unknown>;
export type BoltedCheck = { mode: "bolt_shear" | "bearing" | "net_section" | "shear_out"; member: BoltedSide | null; row: number; words: string; load: number; strength: number;
  force?: number; on_half?: number; on_whole?: number; concentration?: number; stress?: number; margin?: number };
export type BoltedPlate = { load: number; bearing?: number; average?: number; concentration?: number; peak?: number };
export type BoltedRow = { row: number; bolts: number; share: number; bolt_load?: number; inner?: BoltedPlate; outer?: BoltedPlate;
  /** the shear stress in each bolt, where single or double shear is stated (amendment 3) */ bolt_shear?: number };
/** A way of failing left out for want of a value: `below` is the strength under which it comes before the failure load given, `needed` the least that carries the load
 * stated, and `end`, `end_needed` the same of the distance to the plate's end; `kept` where the layout keeps it from coming first. */
export type BoltedUnchecked = { mode: "bolt_shear" | "plate" | "bearing" | "net_section" | "shear_out" | "side"; member: BoltedSide | null; wants: string[]; kept: boolean; below?: number; needed?: number; end?: number; end_needed?: number };
export type BoltedRule = { rule: string; words: string; value: number | null; limit: string; meets: boolean | null; source: string };
export type BoltedDrawing = { inner_thickness: number; outer_thickness: number; bolt: number; hole: number; rows: number[]; strip: number; across: number[]; pitch: number | null; end: number | null;
  covers: number | null;
  /** the outer plate's own distance from its holes to its end, where it is not the inner one's */ outer_end?: number | null };
/** The joint as springs and bars: its stiffness matrix on the points free to move, with `held` left out, and how far each moves. */
export type BoltedMatrix = { held: "last_outer" | "first_inner"; half: boolean; points: { member: BoltedSide; row: number }[]; rows: number[][]; force?: number; movement?: number[] };
export type BoltedStrength = { of: "bolt" | BoltedSide; kind: "shear" | "bearing" | "tension"; value: number; from?: string; /** a metal's strength in tension, used in bearing too as none was stated */ taken?: boolean };
export type BoltedPart = "bolt" | BoltedSide;
export type BoltedReport = {
  kind: "joint" | "patch"; shear: "single" | "double"; names: Record<BoltedSide, string>;
  units: { length: string; stress: string; load: string; force: string };
  /** null with no width stated, where every load is a force */
  strip: { width: number | null; across: number[]; whole: boolean };
  failure: BoltedCheck | null; checks: BoltedCheck[]; not_checked: string[]; asks: string[];
  /** a way of failing that is not checked may come first, so the failure load is the most the joint can carry (amendment 5) */
  at_most?: boolean; unchecked?: BoltedUnchecked[];
  /** a total force put on one line of bolts, as neither a width nor the bolts across it are stated */
  one_line?: boolean;
  /** what nobody stated of the bolts across the width (amendment 14): `width` or `bolts` worked from the other three values, or `taken`, one spacing for each bolt, where nothing says how far the outer ones are from the sides */
  settled?: { width?: number; bolts?: number; taken?: number; /** the one it had before its bolts changed */ kept?: number; /** the distance to the sides `width` or `bolts` is worked from */ side?: number;
    /** the joint's own width where the plan worked it, and `from` what; never the strip a load is given on */ worked?: number; from?: string; /** a lone bolt's own spacing, taken as its width */ each?: number };
  /** the width the answer stands on with the bolts in each row across it, whoever gave them, or `each`, one spacing with the bolts on it, where no width is used */
  wide?: { width?: number; each?: number; bolts: number[] };
  /** every strength used, `from` where one was worked, and what each part is, with its name and kind of material where the plan holds one (amendment 16; an answer kept from before has no `parts`). `change_said`: the message speaks of a change of strength */
  strengths?: BoltedStrength[]; parts?: Partial<Record<BoltedPart, { is: string; name?: string; material?: string }>>; change_said?: boolean;
  holes?: BoltedHoles;
  /** a stress concentration of the engineer's own that a composite's relief lowers, with the value used */
  relieved?: { member: string; side: BoltedSide; stated: number; used: number }[];
  at: { load: number; what: "applied" | "failure"; force?: number; stated?: "force" } | null;
  rows: BoltedRow[]; rules: BoltedRule[]; assumptions: string[]; spread?: number;
  /** the factor of safety the joint has to keep on its load (amendment 7): what the failure load over it allows, and at a load that is stated the margin with it and whether it is kept */
  safety?: { factor: number; allows?: number; margin?: number; kept?: boolean };
  /** every load above is on half of a joint in double shear, as the engineer counts them (amendment 1) */
  half?: boolean;
  /** the plates whose bearing strength nobody stated, taken as the metal's strength in tension */
  bearing_taken?: string[];
  matrix?: BoltedMatrix;
  stiffness?: { method: string; bolt: number; words: string; inner: number[]; outer: number[] };
  movement?: Record<BoltedSide, number[]>;
  other?: { method: string; words: string; bolt: number; shares: number[]; bolt_loads?: number[]; failure?: { load: number; words: string } | null };
  patch?: { rows_each_side: number; hole: number; length: number | null; bolts?: number; of_whole_skin?: number };
  /** the lowest load with the stress spread evenly between a metal's holes, as it is once the metal there yields */
  yielded?: { load: number; words: string };
  /** how the rows' parts of the load were found: worked from the stiffnesses, alike as the engineer asks, or as stated */
  shared?: "stiffness" | "equal" | "stated";
  /** null where the plates or the rows are not stated in full: nothing is drawn that nobody gave */
  drawing: BoltedDrawing | null;
};
/** Which holes another bolt was worked in (amendment 6): the ones there are or new ones, whether that was said, and where it was not, the load in the other, which is not lower. */
export type BoltedHoles = { hole: number; is: "kept" | "new"; said: boolean; other?: number; other_load?: number | null; /** every number is the worse of the two holes' */ worst?: boolean };
export type BoltedComparedRow = { value: number | string; strengths?: BoltedStrength[]; refused?: string; failure?: BoltedCheck | null; shares?: number[]; highest_bolt?: number; rules_missed?: string[]; not_checked?: string[]; asks?: string[]; holes?: BoltedHoles;
  /** the load it fails at as a total force, where the joint's own load is one: what joints of other widths are set beside each other by */ in_all?: number; /** the width it is worked on, where nobody stated one */ width?: number };
export type BoltedCompared = { kind?: undefined; path: string; unit?: string | null; rows?: BoltedComparedRow[]; refused?: string;
  /** the room each bolt has in a hole drilled for it, where the bolt is what varies (amendment 6) */ clearance?: number };
/** A layout worked out by the design rules (amendment 1): the one chosen, the best of each material and thickness on offer, and what it was held to. */
export type BoltedDesignLine = { name: string; thickness: number; rows: number; across: number; bolts: number; length: number; load: number; diameter: number; /** where the joint states a hole */ hole?: number; first: string; chosen: boolean; at_most?: boolean; strengths?: BoltedStrength[] };
export type BoltedDesign = { kind: "design"; refused?: string; chosen: BoltedDesignLine; options: BoltedDesignLine[]; worked: number; need: { load: number; met: boolean; any: boolean; /** where a total force was told */ force?: number; /** the factor of safety on it */ factor?: number } | null; aim: "strongest" | "lightest";
  taken: string[]; longest: number | null; width: number; row_more: number | null; layout: { words: string; value: number; limit: string }[] };
/** What a plan's steps worked beside the answer. */
export type BoltedSize = { kind: "size"; path: string; refused?: string; value: number; unit: string; sense: "least" | "most"; stated: number | null; /** the factor of safety on the load it is for */ factor?: number; first: string; load: number; load_unit: string;
  /** where, past the size found, the joint fails again */ until?: number; one_line?: boolean; /** on a width nobody stated */ width_taken?: number; settled?: BoltedReport["settled"]; wide?: BoltedReport["wide"]; strengths?: BoltedStrength[];
  assumed_row: boolean; rows: { value: number; failure?: { load: number; words: string; margin?: number }; at_most?: boolean; refused?: string }[]; rules_missed: string[];
  over?: number; /** null: no whole number of bolts across `over` carries the load */ bolts?: number | null; not_checked?: string[]; asks?: string[]; assumptions?: string[];
  holes?: BoltedHoles; /** the bolt found, in the holes there are, where it goes in them */ in_old?: { hole: number; load: number; enough: boolean } };
export type BoltedWorkedOut = BoltedCompared | BoltedDesign | BoltedSize | Improved;
export type BoltedAsks = "failure" | "modes" | "bolts" | "stress" | "rules" | "movement" | "outside" | "whole";
const ASKS: readonly string[] = ["failure", "modes", "bolts", "stress", "rules", "movement", "outside", "whole"];
export const asksOf = (value: unknown): BoltedAsks => (ASKS.includes(String(value)) ? value as BoltedAsks : "whole");

/** What an answer was worked with, kept with it in the conversation. */
export type BoltedWorked = { table: BoltedTable; report: BoltedReport; engine_version: string };
export type BoltedSaid = { lead: string; second: string | null; rest: string[] };
/** What leaves for the page: with the strengths it was worked with, named under its lead and never folded, or null where nothing in it rests on one (amendment 16). Every way out ends in `withStrengths`. */
export type Named<T> = T & { check: Pick<Checks, "width" | "strengths"> | null };

export const boltedEmpty = (table: BoltedTable): boolean => Object.keys(table).length === 0;
export const sameBolted = (a: BoltedTable, b: BoltedTable): boolean => JSON.stringify(a) === JSON.stringify(b);

/** Its rows and, where they are counted over the whole width, its bolts: null on one line of them. */
export const boltedParts = ({ rows, strip, one_line }: BoltedReport): { row: number; bolt: number | null } => ({ row: rows.length, bolt: !one_line && (strip.width === null || strip.whole) ? rows.reduce((sum, r) => sum + r.bolts, 0) : null });

/** The joint a conversation holds, or an empty one. */
export function keptBolted(values: unknown): BoltedTable {
  const held = values && typeof values === "object" ? (values as { bolted?: unknown }).bolted : null;
  return held && typeof held === "object" && !Array.isArray(held) ? held as BoltedTable : {};
}

const percent = (share: number): string => `${shown(share * 100, 3)} %`;
const plural = (n: number, one: string): string => `${n} ${one}${n === 1 ? "" : "s"}`;
const is = (name: string): string => (/s$/.test(name) && !/ss$/.test(name) ? "are" : "is");
const unitOf = (report: BoltedReport) => ({ length: unitText(report.units.length), stress: unitText(report.units.stress), load: unitText(report.units.load), force: unitText(report.units.force) });
/** The rows whose bolts carry the most, each as near the largest as the answer is worked to. */
export function mostLoaded(report: BoltedReport, shares = report.rows.map((r) => r.share)): number[] {
  const each = report.rows.map((r, k) => shares[k] / r.bolts), most = Math.max(...each);
  return report.rows.filter((_, k) => each[k] > most * (1 - 1e-6)).map((r) => r.row);
}
const rowWords = (rows: number[]): string => (rows.length > 1 ? `Rows ${listed(rows.map(String))}` : `Row ${rows[0]}`);
const several = (report: BoltedReport): boolean => report.rows.length > 1;
const atRow = (check: BoltedCheck, report: BoltedReport): string => (several(report) && check.mode !== "bolt_shear" ? `, at row ${check.row}` : several(report) ? `, in row ${check.row}` : "");
/** The engineer's load, first as they stated it where that was a force. */
const loadSaid = (report: BoltedReport): string => { const unit = unitOf(report), at = report.at!; return `${shown(at.load)} ${unit.load}${at.stated === "force" && at.force !== undefined && unit.load !== unit.force ? ` (${shown(at.force)} ${unit.force} ${report.half ? "on that half" : "in all"})` : ""}`; };
/** The load the values are at where none is stated: the one the joint fails at, or, where a way of failing is not checked, the one that what is checked allows. */
const failsAt = (report: BoltedReport): string => (report.at_most ? "the checks made allow" : "it fails at");
const mayBeLess = (report: BoltedReport): string[] => (report.at_most && report.at?.what === "failure" ? [`The joint may fail at less: ${openWords(report)}.`] : []);
const onHalf = (report: BoltedReport): string => (report.half ? " on half of the joint" : "");
const OF_PLATE = { bearing: "bearing strength", net_section: "tension strength", shear_out: "shear strength" } as const;
const isAre = (names: string[]): string => (names.length > 1 || /^the bolts\b/.test(names[0] ?? "") || /^both\b/.test(names[0] ?? "") ? "are" : "is");
/** Which holes another bolt was worked in, said beside the load and never folded: where nothing says whether the holes stay, the weaker of the two is the answer. */
function holesSaid(report: BoltedReport): string[] {
  const holes = report.holes, unit = unitOf(report), size = (v: number) => withUnit(shown(v, 4), unit.length);
  if (!holes) return [];
  const used = holes.is === "kept" ? `the ${size(holes.hole)} holes there are` : `new holes of ${size(holes.hole)}`;
  if (holes.said || holes.other === undefined) return [`The bolts are in ${used}${holes.is === "new" ? ", with the clearance as before" : ""}.`];
  const other = holes.is === "kept" ? `new holes of ${size(holes.other)}` : `the ${size(holes.other)} holes there are`, load = holes.other_load;
  const same = report.failure && typeof load === "number" && Math.abs(load - report.failure.load) < 1e-6 * load;
  if (holes.worst && !report.failure) return [`It is not clear from your message whether the holes stay, so each stress is the higher of the two: in ${used} or in ${other}.`];
  return [same ? `The bolts may be in the holes there are or in new ones of ${size(holes.is === "new" ? holes.hole : holes.other)}: the load is the same${holes.worst ? ", and each stress and strength is given for the worse of the two" : ""}.`
    : `This is for ${used}. It is not clear from your message whether the holes stay, so the weaker case is given${typeof load === "number" ? `: in ${other} it fails at ${shown(load)} ${unit.load}` : ""}.`];
}
const relievedSaid = (report: BoltedReport): string[] => (report.relieved ?? []).filter((r, k, all) => all.findIndex((o) => o.stated === r.stated) === k).map((r) => `Your stress concentration of ${shown(r.stated, 3)} is used as ${shown(r.used, 3)} in ${listed(report.relieved!.filter((o) => o.stated === r.stated).map((o) => o.member))}, because the relief C you stated lowers it.`);
const leftOut = (names: string[], asks: string[]): string => `${cap(listed(names))} ${isAre(names)} not checked.${asks.length ? ` That needs ${listed(asks)}.` : ""}`;
/** Under which strengths, or how near the plate's end, a way of failing that is not checked comes before `key`'s load: "the shear strength of the middle plate is under 835 MPa". */
function comesFirst(report: BoltedReport, found: BoltedUnchecked[], key: "below" | "needed", than: string): string[] {
  const unit = unitOf(report), far = key === "below" ? "end" : "end_needed";
  // two plates of one size that want the same are said together
  const alike = found.length > 1 && report.shear === "single" && report.kind === "joint" ? found.filter((u) => u[key] !== undefined && found.some((o) => o !== u && o.mode === u.mode && o.member !== u.member && Math.abs((o[key] ?? 0) - u[key]!) < 1e-9 * u[key]!)) : [];
  return found.flatMap((u) => {
    if (alike.includes(u) && u.member !== null && u.mode !== "bolt_shear" && u.mode !== "plate" && u.mode !== "side") return u.member === "outer" ? [] : [`the ${OF_PLATE[u.mode]} of both plates is ${than} ${shown(u[key]!)} ${unit.stress}`];
    if (u.mode === "bolt_shear" && u[key] !== undefined) return [`the bolts' shear strength is ${than} ${shown(u[key]!)} ${unit.stress}`];
    if (u.member === null || u.mode === "plate" || u.mode === "side" || u.mode === "bolt_shear") return [];
    if (u[key] !== undefined) return [`the ${OF_PLATE[u.mode]} of ${report.names[u.member]} is ${than} ${shown(u[key]!)} ${unit.stress}`];
    return u[far] !== undefined ? [`the holes are ${key === "below" ? "nearer than" : "at least"} ${shown(u[far]!)} ${unit.length} ${key === "below" ? "to" : "from"} the end of ${report.names[u.member]}`] : [];
  });
}
const anyOf = (names: string[]): string => (names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} or ${names.at(-1)}`);
/** What a failure load leaves out, said beside it and never folded: each way of failing that is not checked, when it would come first, and what settles it (amendment 5). */
function strengthsLeft(report: BoltedReport, uncounted: Uncounted = false): string[] {
  const all = report.unchecked ?? [], open = all.filter((u) => !u.kept), kept = all.filter((u) => u.kept), out: string[] = [];
  if (open.length) {
    const by = judged(report), carries = report.at?.what === "applied" && by !== null && by.kept, met = carries ? comesFirst(report, open, "needed", "at least") : [], lower = comesFirst(report, open, "below", "under");
    if (carries && met.length && !uncounted) out.push(`It carries your load${by!.held} only if ${listed([...standsOn(report), ...met])}.`);
    else if (lower.length) out.push(`It fails at less if ${anyOf(lower)}.`);
    if (report.asks.length) out.push(`State ${listed(report.asks)} for the real load.`);
  }
  if (kept.length && !open.some((u) => u.mode === "shear_out")) {
    const lower = comesFirst(report, kept, "below", "under");
    out.push(`Shear-out behind the holes is not checked${lower.length ? `. It comes first only if ${anyOf(lower)}` : ""}.`);
  }
  return out;
}
/** Which ways of failing are not checked and may come first, with the distance to the plate's end where that is short: the words beside a failure load that is only the most it can be. */
function openWords(report: BoltedReport): string {
  const names = report.not_checked.filter((name) => (report.unchecked ?? []).some((u) => !u.kept && u.mode === "shear_out") || !name.startsWith("shear-out"));
  const short = (report.unchecked ?? []).some((u) => u.mode === "shear_out" && !u.kept) ? report.rules.find((r) => r.rule === "end_distance" && r.meets === false && r.value !== null) : undefined;
  return `${listed(names)} ${isAre(names)} not checked${short ? `, and the holes are only ${ruleValue(short)} from the plate's end (${short.limit})` : ""}`;
}
export const PATCH_NOT_TESTED = "This is not checked against a published test of a bolted patch, so test it before you rely on it.";

/** What of the joint's width nobody stated, as `Bolted` settles it (engine/src/anisotropy_engine/bolted.py; an answer kept from before amendment 14 has no `settled`): with the bolts counted and no width stated, one spacing for each bolt;
 * with a width, a spacing and no number of bolts, one bolt at every spacing. A real width that is less leaves less plate beside the holes, so the answer says it. */
export function takenAcross(table: BoltedTable, report: BoltedReport): { is: string; value: string; said: string } | null {
  const { pitch, width, side_distance: side } = (table.layout ?? {}) as { pitch?: number; width?: number; side_distance?: number }, rows = Array.isArray(table.rows) ? table.rows as { bolts?: number }[] : [];
  const unit = unitsOf(report, table).length, size = (v: number) => withUnit(shown(v, 6), unit), counts = rows.map((r) => r.bolts), many = counts.filter((n): n is number => typeof n === "number"), first = many[0];
  if (report.settled?.kept !== undefined) return { is: "Width of the joint", value: `${size(report.settled.kept)}, as before the bolts changed`, said: `The joint is still taken as ${size(report.settled.kept)} wide, as before its bolts changed. A narrower joint is weaker: state the width if it is another.` };
  if (typeof pitch !== "number") return null;
  if (typeof width === "number" && report.settled?.taken !== undefined) return { is: "Width of the joint", value: `${size(width)}, not stated: the bolt's own spacing`, said: `No width was read from what you wrote, so ${size(width)} is used: the bolt's own spacing. A narrower joint is weaker.` };
  const { settled } = report, sides = typeof side === "number" ? size(side) : "", every = first === 1 ? "1 bolt" : `${first} bolts`;
  if (settled?.width !== undefined) return { is: "Width of the joint", value: `${size(settled.width)}, from the spacing and the sides`, said: `The joint is ${size(settled.width)} wide: ${every} at ${size(pitch)}, with ${sides} on both sides.` };
  if (settled?.bolts !== undefined) return { is: "Bolts across the width", value: `${settled.bolts}, from the spacing and the sides`, said: `Each row has ${plural(settled.bolts, "bolt")}: one every ${size(pitch)} across the ${size(width!)}, with ${sides} on both sides.` };
  if (typeof width === "number") return many.length === counts.length ? null : { is: "Bolts across the width", value: `one every ${size(pitch)}, not stated`, said: `No number of bolts across the ${size(width)} was read from what you wrote, so one every ${size(pitch)} is used.` };
  if (!first || many.length !== counts.length || many.some((n) => n !== first)) return null; // rows that are not alike need a width
  const taken = pitch * first, by = first > 1 ? `${first} bolts at ${size(pitch)}` : "the bolt's own spacing", real = typeof side === "number" ? (first - 1) * pitch + 2 * side : null;
  if (first === 1 && (real === null || Math.abs(real - taken) <= 1e-3 * taken)) return null; // one bolt and the width it is given with
  const other = real !== null && Math.abs(real - taken) > 1e-3 * taken ? ` With ${size(side!)} on both sides it is ${size(real)}: state the width for that joint.` : "";
  return { is: "Width of the joint", value: `${size(taken)}, not stated: ${by}`, said: `No width was read from what you wrote, so ${size(taken)} is used: ${by}.${other || " A narrower joint is weaker."}` };
}
/** What qualifies the answer enough to be said beside it, not folded under it. */
function cautions(report: BoltedReport, table: BoltedTable): string[] {
  const { failure } = report, members = table.members as Record<string, { material?: string; concentration?: number }> | undefined, relief = (table.concentration as { relief?: number } | undefined)?.relief;
  const holed = failure?.mode === "net_section" && failure.member && failure.concentration && failure.concentration > 1 + 1e-9 ? members?.[failure.member] : undefined, metal = holed?.material === "metal";
  // the formula's value in full, on a plate that is not said to be metal: a composite relieves part of it, and with no material said nothing tells
  const full = holed && !metal && holed.concentration === undefined && (relief === undefined || relief > 1 - 1e-9), low = report.unchecked?.length ? "that load is on the low side for tension across the holes" : "the real load is higher";
  const taken = failure?.mode === "bearing" && failure.member ? report.bearing_taken?.includes(report.names[failure.member]) : false;
  return [...(taken ? [`No bearing strength was stated for ${report.names[failure!.member!]}, so its strength in tension is used, which is on the safe side. State it for a truer load.`] : []), ...(metal ? [`This counts the hole's full elastic stress concentration, ${shown(failure!.concentration!, 3)}. ${report.yielded && report.unchecked?.length ? `A metal yields there first: with the stress spread evenly between the holes, what is checked reaches ${shown(report.yielded.load)} ${unitOf(report).load}, by ${report.yielded.words}.`
    : report.unchecked?.length ? "A metal yields there first, so that load is on the low side for tension across the holes."
    : report.yielded ? `A metal yields there first, so the real load is higher: with the stress spread evenly between the holes it fails at ${shown(report.yielded.load)} ${unitOf(report).load}, by ${report.yielded.words}.` : "A metal yields there first, so the real load is higher."}`] : []),
    ...(full ? [`This counts the hole's full elastic stress concentration, ${shown(failure!.concentration!, 3)}. ${holed.material === "composite" ? `A composite relieves part of it before it fails, so ${low}: state its share C if you know it.` : `A metal yields there first and a composite relieves part of it, so ${low}: say which the plate is.`}`] : []),
    ...[takenAcross(table, report)?.said ?? []].flat(),
    ...(report.one_line ? ["No width and no number of bolts across it is stated, so the whole force is put on one line of bolts."] : []),
    ...(report.kind === "patch" ? [PATCH_NOT_TESTED] : [])];
}

const MARGIN = /\bmargins?\b/i, PICKS = /\b(?:which|where|what\s+fails)\b/i;
const HOLDS = /^\s*(?:is|are|does|do|can|could|will|would)\b(?!.*\b(?:fail|break|too)\b).*\b(?:hold|carry|carries|take|stand|withstand|bear|ok(?:ay)?|all\s+right|safe|enough|strong|survive|sufficient|adequate|pass|(?:keep|have|has|meet|reach)s?\b.*\b(?:factor|safety|FoS))\b/i;
const BREAKS = /^\s*(?:is|are|does|do|will|would)\b.*\b(?:fail|break|overloaded)\b/i;
const NEARLY = 1e-8;
const NO_FACTOR_SAID = " with no factor of safety applied";
const withFactor = (factor?: number | null): string => (factor ? ` with the factor of safety of ${shown(factor)}` : NO_FACTOR_SAID);
/** The margin an answer is judged by: with the factor of safety where the joint has one, and whether the load, and the factor on it, is kept. A load kept exactly is.
 * `held` says which factor, or that there is none, and stands in every answer that says a load is carried: one the message names and nobody read is then seen to be missing. */
function judged(report: BoltedReport): { margin: number; kept: boolean; held: string; factored: boolean } | null {
  const alone = report.failure?.margin, safety = report.safety;
  if (typeof alone !== "number") return null;
  if (safety && safety.margin !== undefined) return { margin: safety.margin, kept: safety.kept === true, held: withFactor(safety.factor), factored: true };
  return { margin: Math.abs(alone) < NEARLY ? 0 : alone, kept: alone >= -NEARLY, held: NO_FACTOR_SAID, factored: false };
}
/** The width a yes stands on, with the bolts across it, whoever gave them (amendment 14). The engineer is always asked to look at it: how it was worked, where the joint still knows,
 * stands beside that and never in its place. Never empty, so that no yes and no positive margin stands without its width: every one takes it from here. */
type Wide = Pick<BoltedReport, "settled" | "wide">;
function wideSaid(report: BoltedReport, { settled = {}, wide }: Wide = report): string {
  const size = (v: number) => withUnit(shown(v, 6), unitOf(report).length), rows = wide?.bolts ?? report.rows.map((r) => r.bolts), alike = new Set(rows).size === 1;
  const bolts = alike ? `${plural(rows[0], "bolt")}${rows.length > 1 ? " in each row" : ""}` : `${listed(rows.map((n) => shown(n)))} bolts in its rows`;
  const given = settled.kept ?? settled.taken ?? settled.width ?? settled.worked ?? wide?.width ?? (wide || !report.strip.whole ? undefined : report.strip.width ?? undefined);
  const each = given !== undefined ? undefined : wide?.each ?? settled.each ?? (wide ? undefined : report.strip.width ?? undefined);
  if (given === undefined && each === undefined) return `the plates are wide enough for ${bolts}, as no width is used`;
  const said = [...(settled.side === undefined ? [] : [`${size(settled.side)} to each side`]), ...(settled.worked !== undefined && settled.from ? [`${settled.side === undefined ? "" : "the width is "}worked from ${settled.from}`] : [])], how = said.length ? ` (${said.join("; ")})` : "";
  return given === undefined ? `each ${size(each!)} of the width has ${bolts}${how}` : `the joint is ${size(given)} wide with ${bolts}${how}`;
}
/** What every yes and positive margin stands on: its width, and the strengths that `withStrengths` puts under the lead. */
export const NAMED_HERE = "its strengths are the ones named here";
const standsOn = (report: BoltedReport, wide?: Wide): string[] => [wideSaid(report, wide), NAMED_HERE];
const ifOn = (report: BoltedReport, wide?: Wide): string => ` if ${listed(standsOn(report, wide))}`;

/** Words that say which part it is and not what it is made of. One that is missing here leaves the name in brackets, as it was written. */
const PART_WORD = /^(?:the|a|an|each|both|two|one|other|middle|cent(?:er|re|ral)|inner|outer|outside|inside|top|bottom|upper|lower|left|right|main|base|cover|splice|side|end|thick|thin|flat|loaded|bolted|connecting|plates?|straps?|skins?|patch(?:es)?|sheets?|bars?|laps?|doublers?|links?|lugs?|fittings?|panels?|parts?|pieces?|members?|webs?|flanges?|brackets?|forks?|clevis(?:es)?|bolts?|pins?|rivets?|screws?|fasteners?)$/i;
function partSaid(report: BoltedReport, of: BoltedPart, own: boolean): string {
  const part = report.parts?.[of];
  if (!part || !own) return part?.is ?? (of === "bolt" ? "the bolts" : report.names[of]);
  const name = part.name?.replace(/^(?:the|each)\s+/i, ""), bare = !name || name.split(/[\s-]+/).every((word) => PART_WORD.test(word));
  return `${bare && name ? `the ${name}` : part.is} (${!bare ? name : part.material ?? "no material read"})`;
}
/** The strengths part by part: "the middle plate (aluminium 7075) 450 MPa in tension and 900 MPa in bearing". `own`: with the parts' own names, which another option's are not. */
function strengthsSaid(report: BoltedReport, strengths: readonly BoltedStrength[], own = true): string[] {
  const worked = strengths.some((s) => s.from !== undefined), unit = unitOf(report).stress;
  return (["inner", "outer", "bolt"] as const).flatMap((of) => {
    const said = strengths.filter((s) => s.of === of).map((s) => `${withUnit(shown(s.value), unit)} in ${s.kind}${s.taken ? ", used in bearing too" : ""}${s.from !== undefined ? ` (worked from ${s.from})` : worked || report.change_said ? " (as you wrote it)" : ""}`);
    return said.length ? [`${partSaid(report, of, own)} ${listed(said)}`] : [];
  });
}
/** An answer kept from before its report held every strength: they are then read from the joint's own table, in the units its report has. */
function strengthsOf(report: BoltedReport, table?: BoltedTable): BoltedStrength[] {
  if (report.parts || !table) return report.strengths ?? [];
  const members = (table.members ?? {}) as Record<string, Record<string, unknown> | undefined>, told = (table.worked_from ?? {}) as Record<string, string>;
  return ([["inner", "tension"], ["inner", "bearing"], ["inner", "shear"], ["outer", "tension"], ["outer", "bearing"], ["outer", "shear"], ["bolt", "shear"]] as const).flatMap(([of, kind]): BoltedStrength[] => {
    const key = `${kind}_strength`, value = (of === "bolt" ? table.bolt as Record<string, unknown> | undefined : members[of])?.[key], from = told[of === "bolt" ? `bolt.${key}` : `members.${of}.${key}`];
    return typeof value === "number" ? [{ of, kind, value, ...(from === undefined ? {} : { from }), ...(kind === "tension" && report.bearing_taken?.includes(report.names[of as BoltedSide]) ? { taken: true } : {}) }] : [];
  });
}
/** The way out of every answer, size, comparison and design (amendment 16): each strength it was worked with, its value and the part it belongs to, and the reader asked whether they
 * are theirs. No reading of a message can be shown complete, so a strength or a material that was missed shows here. `varied`: the input the answer goes through values of, which its own
 * words give; `sets`: the strengths each option was worked with, where they are not one joint's. The width is asked about in the same line wherever the answer stands on one (amendment 14). */
function withStrengths<T extends BoltedSaid>(said: T, report: BoltedReport, { table, varied = "", sets = [], wide }: { table?: BoltedTable; varied?: string; sets?: { name: string; strengths?: BoltedStrength[] }[]; wide?: Wide } = {}, also: readonly BoltedSaid[] = []): Named<T> {
  const key = (s: BoltedStrength) => `${s.of} ${s.kind} ${s.value} ${s.from ?? ""}`, is = (s: BoltedStrength) => (s.of === "bolt" ? varied === `bolt.${s.kind}_strength` : varied === `members.${s.of}.${s.kind}_strength` || varied === `members.all.${s.kind}_strength`);
  const all = sets.filter((o) => o.strengths).map((o) => ({ name: o.name, strengths: o.strengths!.filter((s) => !is(s)) })), first = all[0]?.strengths ?? strengthsOf(report, table).filter((s) => !is(s));
  const alike = first.filter((s) => all.every((o) => o.strengths.some((t) => key(t) === key(s)))), same = new Set(alike.map(key));
  const others = [...new Set(all.map((o) => ({ name: o.name, list: strengthsSaid(report, o.strengths.filter((s) => !same.has(key(s))), false) })).flatMap((o) => (o.list.length ? [`with ${o.name || "the values stated"}, ${listed(o.list)}`] : [])))];
  const list = [...strengthsSaid(report, alike), ...others], on = wideSaid(report, wide), holds = [said, ...also].some((s) => [s.lead, s.second ?? "", ...s.rest].some((line) => line.includes(on))) && !on.endsWith("no width is used");
  return { ...said, check: list.length || holds ? { width: holds, strengths: list } : null };
}
/** What a yes stands under, in the yes itself (amendment 14): the width with its bolts, and what every answer here takes for granted. A word of the message
 * that was missed then never leaves a bare yes. */
function onlyIf(report: BoltedReport, wide?: Wide): string {
  const rows = report.rows.length > 1 ? ["the rows are straight"] : report.rows[0]?.bolts === 1 && report.strip.whole ? [] : ["the row is straight"];
  return ` if ${listed([...standsOn(report, wide), ...rows, "the bolts' plain shank is sheared", "the holes are round and close", "the load is steady"])}`;
}
/** A number of the message, or of one before it, that nothing in this answer uses, or a factor of safety it names and does not give: the answer then says no "it carries". */
const UNCOUNTED = ", but part of what you wrote is not counted";

/** On every bolted card (Erik, 2026-12-27), beside what an answer names itself: no reading of free words is sure to find every factor of safety. */
export const FACTOR_MISSED = "A safety factor in your message may be missed here, so check the margin against it yourself.";
/** The failure's words with a yes or a no, or the margin, in front where that is what was asked. The load stays as stated; with a factor of safety the answer is
 * judged by the margin with it, as on the other pages (ADR-0099 amendment 12). */
function failureAsked(said: BoltedSaid, report: BoltedReport, question: string, uncounted: Uncounted): BoltedSaid {
  const { at } = report, by = judged(report);
  if (!by || at?.what !== "applied") return said;
  const load = loadSaid(report), margin = shown(by.margin, 3), most = report.at_most && (by.kept || by.factored) ? "at most " : "", open = uncounted ? UNCOUNTED : "", wide = !by.kept ? "" : open ? ifOn(report) : onlyIf(report);
  const rest = [`${said.lead}.`, ...said.rest.filter((line) => !line.startsWith("At your ") && !line.startsWith("Without the factor "))], bare = withoutSaid(report);
  const holding = HOLDS.test(question), breaking = BREAKS.test(question), number = MARGIN.test(question) && !PICKS.test(question);
  if (!holding && !breaking && !number) return said;
  if (number && !holding) return { lead: `The margin of safety is ${most}${margin} at your ${load}${by.held}${wide}${open}`, second: report.at_most && by.kept ? said.second : null, rest: [...bare, ...rest] };
  if (by.kept && open) return { lead: `The margin of safety is ${most}${margin} at your ${load}${by.held}${wide}${open}`, second: report.at_most ? said.second : null, rest: [...(uncounted ? [settles(uncounted)] : []), ...bare, ...rest] };
  if (report.at_most && by.kept) return { lead: `What is checked carries your ${load}${by.held}${onlyIf(report)}, but not everything is checked`, second: said.second, rest: [`The margin of safety is at most ${margin}${by.held}.`, ...bare, ...rest] };
  const second = `The margin of safety is ${most}${margin}${by.held}.`;
  if (!by.kept && (report.failure!.margin ?? -1) >= -NEARLY) // it carries the load, and not the factor on it: no plain yes to either question
    return { lead: `${holding ? "No, it" : "It"} does not keep the factor of safety of ${shown(report.safety!.factor)} at your ${load}`, second, rest: [...bare, ...rest] };
  // never a plain yes: what the answer was worked with stands first, so a factor that was missed shows
  return { lead: by.kept ? `${cap(by.held.trim())}, it carries your ${load}${onlyIf(report)}` : `${holding ? "No" : "Yes"}, it fails before your ${load}`, second, rest: [...bare, ...rest] };
}
const withoutSaid = (report: BoltedReport): string[] => (report.safety?.margin === undefined ? [] : [`Without the factor of safety it is ${report.at_most ? "at most " : ""}${shown(report.failure!.margin!, 3)}${report.failure!.margin! >= -NEARLY && !report.safety.kept ? onlyIf(report) : ""}.`]);

function failureSaid(report: BoltedReport, table: BoltedTable, uncounted: Uncounted = false): BoltedSaid {
  const { failure, checks, at } = report, unit = unitOf(report);
  const what = report.kind === "patch" ? "The bolted patch" : "The joint";
  if (!failure) return { lead: "A failure load needs a strength", second: `State ${listed(report.asks)}.`, rest: [...cautions(report, table)] };
  // two plates that fail alike at one load are said together, and what comes next is at a higher one
  const twin = checks.some((c) => c.mode === failure.mode && c.member !== failure.member && Math.abs(c.load - failure.load) < 1e-9 * failure.load) && report.shear === "single" && report.kind === "joint";
  const next = [...checks].sort((a, b) => a.load - b.load).find((c) => (c.mode !== failure.mode || c.member !== failure.member) && !(twin && c.mode === failure.mode));
  const half = typeof failure.on_half === "number" ? `On half of the joint that is ${shown(failure.on_half)} ${unit.load}.` : typeof failure.on_whole === "number" ? `On the whole joint that is ${shown(failure.on_whole)} ${unit.load}.` : null;
  const by = judged(report);
  const second = at?.what === "applied" && by
      ? `At your ${loadSaid(report)} the margin of safety is ${report.at_most && (by.kept || by.factored) ? "at most " : ""}${shown(by.margin, 3)}${by.held}${!by.kept ? "" : uncounted ? ifOn(report) : onlyIf(report)}${uncounted ? UNCOUNTED : ""}${by.kept ? "" : report.safety && failure.margin! >= -NEARLY ? ", so it does not keep it" : ", so it fails"}.`
      : typeof failure.force === "number" ? `That is ${shown(failure.force)} ${unit.force} over its whole width.`
      : report.patch?.of_whole_skin ? `That is ${percent(report.patch.of_whole_skin)} of what the skin carries with no hole in it.` : null;
  const open = report.at_most ? `It may fail at less: ${openWords(report)}.` : null, allows = [...(uncounted ? [`Part of what you wrote is not counted in this load. ${settles(uncounted)}`] : []), ...(report.safety?.allows === undefined ? [] : [`With the factor of safety of ${shown(report.safety.factor)} that allows ${report.at_most ? "no more than " : ""}${shown(report.safety.allows)} ${unit.load}.`])], beside = [second, ...(at?.what === "applied" ? withoutSaid(report) : allows), half].filter((line): line is string => line !== null);
  return {
    lead: `${what} fails at ${report.at_most ? "no more than " : ""}${shown(failure.load)} ${unit.load}${onHalf(report)}, by ${twin ? failure.words.replace(report.names[failure.member!], "either plate") : `${failure.words}${atRow(failure, report)}`}`,
    second: open ?? beside[0] ?? null,
    rest: [...(open ? [...strengthsLeft(report, uncounted), ...beside] : beside.slice(1)), ...(next ? [`Next is ${next.words}${without(report, next)}, at ${without(report, next) && "no more than "}${shown(next.load)} ${unit.load}.`] : []), ...(open ? [] : strengthsLeft(report, uncounted)), ...cautions(report, table)],
  };
}

/** What a way of failing leaves out where only some of its rows could be worked: its load is then the most it can be, and a hole left out may fail at less. */
const without = (report: BoltedReport, check: { mode: string; member?: BoltedSide | null }): string => {
  const left = (report.unchecked ?? []).find((u) => u.mode === check.mode && u.member === (check.member ?? null));
  return !left ? "" : left.wants.includes("end") ? ", without the last holes" : ", not in every row";
};
function modesSaid(report: BoltedReport, table: BoltedTable, uncounted: Uncounted = false): BoltedSaid {
  if (!report.checks.length) return failureSaid(report, table, uncounted);
  const unit = unitOf(report), said = failureSaid(report, table, uncounted);
  return { lead: said.lead, second: said.second, rest: [...(report.at_most ? strengthsLeft(report, uncounted) : []), ...said.rest.filter((line) => /^On (?:half of|the whole) /.test(line) || (report.safety || uncounted) && /^(?:At your |With(?:out)? the factor )/.test(line)), ...[...report.checks].sort((a, b) => a.load - b.load).slice(1).map((c) => `${cap(c.words)}${without(report, c)}: ${without(report, c) && "at most "}${shown(c.load)} ${unit.load}`), ...(report.at_most ? [] : strengthsLeft(report, uncounted)), ...cautions(report, table)] };
}

const EACH_ROW = /\b(?:each|every|all(?:\s+the)?)\s+(?:\w+\s+)?(?:rows?|bolts?|rivets?|fasteners?|holes?|pins?)\b|\brow\s+by\s+row\b|\bhow\s+(?:do|does|is|are|much)\b.*\bshare/i;
const BOLT = "(?:bolts?|rivets?|fasteners?|pins?|screws?)";
const BOLT_SHEAR = new RegExp(`\\b${BOLT}(?:['’]s)?\\s+(?:average\\s+)?shear\\s+stress|\\bshear\\s+stress(?:es)?\\b[^,;]*\\b${BOLT}|\\b${BOLT}\\b[^,;]*\\bshear\\s+stress`, "i");
/** The shear stress in the bolt that carries the most, on as many planes as it is cut on. */
function boltShearSaid(report: BoltedReport): string | null {
  const top = report.rows[mostLoaded(report)[0] - 1];
  return typeof top.bolt_shear === "number" ? `The shear stress in ${several(report) && !allAlike(report) ? "the most loaded bolt" : "each bolt"} is ${shown(top.bolt_shear)} ${unitOf(report).stress}` : null;
}
const allAlike = (report: BoltedReport): boolean => mostLoaded(report).length === report.rows.length;

function boltsSaid(report: BoltedReport, table: BoltedTable, question = ""): BoltedSaid {
  const said = shareSaid(report), shear = boltShearSaid(report), unit = unitOf(report);
  const rows = several(report) && !allAlike(report) && EACH_ROW.test(question) ? report.rows.map((r) => `Row ${r.row}: ${percent(r.share)} of the load${r.bolt_load === undefined ? "" : `, ${shown(r.bolt_load)} ${unit.force} on each bolt`}.`) : [];
  if (shear && BOLT_SHEAR.test(question)) return { lead: shear, second: `${said.lead}.`, rest: [...mayBeLess(report), ...(said.second ? [said.second] : []), ...rows, ...said.rest, ...cautions(report, table)] };
  return { ...said, rest: [...mayBeLess(report), ...rows, ...said.rest, ...(shear ? [`${shear}.`] : []), ...cautions(report, table)] };
}
function shareSaid(report: BoltedReport): BoltedSaid {
  const unit = unitOf(report), most = mostLoaded(report), top = report.rows[most[0] - 1], load = top.bolt_load;
  const at = !report.at ? "" : report.at.what === "applied" ? ` at ${shown(report.at.load)} ${unit.load}${onHalf(report)}` : ` at the ${shown(report.at.load)} ${unit.load} ${failsAt(report)}`;
  if (!several(report)) return { lead: load === undefined ? "One row carries the whole load" : `Each bolt carries ${shown(load)} ${unit.force}${at}`, second: null, rest: [] };
  if (allAlike(report)) return { lead: `Every row carries the same: ${percent(top.share)} of the load${load === undefined ? "" : `, ${shown(load)} ${unit.force} on each bolt${at}`}`, second: report.shared === "equal" ? "The rows share the load alike, as you ask. Worked by their stiffness, the end rows carry more." : null, rest: [] };
  const half = report.other, inHalf = half ? mostLoaded(report, half.shares) : [], halfTop = (inHalf[0] ?? 1) - 1;
  return {
    lead: `${rowWords(most)} ${most.length > 1 ? "carry" : "carries"} the most: ${load === undefined ? percent(top.share) + " of the load" : `${shown(load)} ${unit.force} on each bolt${at}`}`,
    second: load === undefined ? null : `That is ${percent(top.share)} of the load${top.bolts > 1 ? ` in the row's ${top.bolts} bolts` : ""}.`,
    rest: [...(report.shear === "double" && report.kind === "joint" && !report.half && load !== undefined ? [`On half of the joint that is ${shown(load / 2)} ${unit.force}.`] : []), ...(half ? [`${cap(half.words)} gives ${rowWords(inHalf).toLowerCase()} the most: ${half.bolt_loads ? `${shown(half.bolt_loads[halfTop])} ${unit.force} on each bolt` : `${percent(half.shares[halfTop])} of the load`}.`] : [])],
  };
}

const NET = /\bnet\b|\btensi(?:le|on)\b|\bbetween\s+the\s+holes\b/i, BEARING = /\bbearing\b/i, HOLE = /\b(?:peak|concentration|(?:at|around|beside)\s+(?:the|each|every)\s+holes?)\b/i;
/** The stresses a question names, in the order it names them, the first of them leading; every row of them where each row is asked. With none named, the largest at a hole. */
function stressSaid(report: BoltedReport, table: BoltedTable, question = ""): BoltedSaid {
  const whole = largestStress(report, table), unit = unitOf(report), at = report.at;
  const places = report.rows.flatMap((r) => (["inner", "outer"] as const).flatMap((side) => (r[side] ? [{ row: r.row, side, ...r[side]! }] : [])));
  if (!places.length && report.rows.some((r) => r.bolt_shear !== undefined)) return boltsSaid(report, table, `${question} bolt shear stress`);
  if (!places.length || !at) return whole;
  const named = (side: BoltedSide) => (side === "inner" ? /\b(?:middle|cent(?:re|er)|inner|main|skin)\b/i : /\b(?:outer|side|cover|straps?|patch|splice)\b/i).test(question);
  const sides = named("inner") === named("outer") ? places : places.filter((p) => named(p.side)), among = sides.length ? sides : places, one = new Set(among.map((p) => p.side)).size === 1;
  const say = (key: "bearing" | "average" | "peak", what: string, again: boolean): string | null => {
    const found = among.filter((p) => typeof p[key] === "number");
    if (!found.length) return null;
    const most = found.reduce((best, p) => (p[key]! > best[key]! ? p : best)), alike = found.every((p) => p[key]! > most[key]! * (1 - 1e-9));
    return `The ${alike ? "" : "largest "}${what} is ${shown(most[key]!)} ${unit.stress}${again && one ? "" : `, in ${alike && !one && report.shear === "single" ? "both plates" : report.names[most.side]}`}${several(report) && !alike ? ` at row ${most.row}` : ""}`;
  };
  const shear = boltShearSaid(report), asked = [BOLT_SHEAR.test(question) && shear ? { at: question.search(BOLT_SHEAR), line: () => shear } : null, BEARING.test(question) ? { at: question.search(BEARING), line: (again: boolean) => say("bearing", "bearing stress", again) } : null,
    NET.test(question) ? { at: question.search(NET), line: (again: boolean) => say("average", "tension stress on the net section", again) } : null, HOLE.test(question) ? { at: question.search(HOLE), line: (again: boolean) => say("peak", "stress at the edge of a hole", again) } : null]
    .filter((a) => a !== null).sort((a, b) => a.at - b.at);
  const lines = asked.map((a, k) => a.line(k > 0)).filter((line) => line !== null);
  const rows = several(report) && EACH_ROW.test(question) ? among.map((p) => `Row ${p.row}${one ? "" : `, ${report.names[p.side]}`}: ${[...(p.bearing === undefined ? [] : [`bearing ${shown(p.bearing)} ${unit.stress}`]), ...(p.average === undefined ? [] : [`net section ${shown(p.average)} ${unit.stress}`]), ...(p.peak === undefined ? [] : [`at the hole ${shown(p.peak)} ${unit.stress}`]), `${shown(p.load)} ${unit.load} in the plate`].join(", ")}.`) : [];
  if (!lines.length) return { ...whole, rest: [...rows, ...whole.rest] };
  const concentrated = !HOLE.test(question) && NET.test(question) ? say("peak", "stress at the edge of a hole", true) : null;
  return { lead: lines[0], second: whole.second, rest: [...mayBeLess(report), ...lines.slice(1).map((line) => `${line}.`), ...(concentrated ? [`${concentrated}, with its stress concentration.`] : []), ...rows, ...cautions(report, table)] };
}
function largestStress(report: BoltedReport, table: BoltedTable): BoltedSaid {
  const unit = unitOf(report);
  const places = report.rows.flatMap((r) => (["inner", "outer"] as const).flatMap((side) => (r[side] ? [{ row: r.row, side, ...r[side]! }] : [])));
  if (!places.length || !report.at) return { lead: "Stresses need a load", second: "State the load on the joint, or the strengths to work out the load it fails at.", rest: [] };
  const largest = (key: "peak" | "average" | "bearing") => places.filter((p) => typeof p[key] === "number").reduce<(typeof places)[number] | null>((best, p) => (!best || p[key]! > best[key]! ? p : best), null);
  const peak = largest("peak"), net = peak ?? largest("average"), bearing = largest("bearing"), where = (p: { row: number; side: BoltedSide }) => `in ${report.names[p.side]}${several(report) ? ` at row ${p.row}` : ""}`;
  const value = net && (net.peak ?? net.average), of = (p: (typeof places)[number]) => p.peak ?? p.average ?? 0;
  const far = net && places.filter((p) => p.side !== net.side && of(p) > 0).reduce<(typeof places)[number] | null>((best, p) => (!best || of(p) > of(best) ? p : best), null);
  return {
    lead: net ? `The largest stress ${peak ? "at a hole" : "between the holes"} is ${shown(value!)} ${unit.stress}, ${where(net)}` : `The largest bearing stress is ${shown(bearing!.bearing!)} ${unit.stress}, ${where(bearing!)}`,
    second: `That is at ${shown(report.at.load)} ${unit.load}${onHalf(report)}${report.at.what === "failure" ? `, the load ${failsAt(report)}` : ""}.`,
    rest: [...mayBeLess(report), ...(peak ? [`It is ${shown(peak.average!)} ${unit.stress} on the net section, times a stress concentration of ${shown(peak.concentration!, 3)}.`] : []),
      ...(far ? [`${cap(where(far).replace(/^in /, "In "))} it is at most ${shown(of(far))} ${unit.stress}.`] : []),
      ...(net && bearing ? [`The largest bearing stress is ${shown(bearing.bearing!)} ${unit.stress}, ${where(bearing)}.`] : []), ...cautions(report, table)],
  };
}

const ruleValue = (rule: BoltedRule): string => (rule.value === null ? "not stated" : `${shown(rule.value, 3)} D`);
export const RULES_HEAD = ["Rule", "Here", "Should be", ""];
/** Each rule as a row: what it is of, what the joint has, what it should be and whether it is. */
export const ruleRows = (report: BoltedReport): string[][] => report.rules.map((r) => [cap(r.words), r.rule === "bolt_diameter" && r.value !== null ? shown(r.value, 3) : ruleValue(r), r.limit, r.meets === null ? "Not checked" : r.meets ? "Met" : "Not met"]);
function rulesSaid(report: BoltedReport): BoltedSaid {
  const missed = report.rules.filter((r) => r.meets === false), met = report.rules.filter((r) => r.meets === true), open = report.rules.filter((r) => r.meets === null);
  if (!missed.length && !met.length) return { lead: "No design rule can be checked yet", second: open.length ? `State ${listed(open.map((r) => r.words))}.` : null, rest: [] };
  const rest = [...[...missed.slice(1), ...met].map((r) => `${cap(r.words)}: ${ruleValue(r)} (${r.limit})`), ...(open.length ? [`Not checked: ${listed(open.map((r) => r.words))}.`] : []), "D is the bolt's diameter."];
  return missed.length ? { lead: `The layout misses ${plural(missed.length, "design rule")}: ${missed[0].words} ${is(missed[0].words)} ${ruleValue(missed[0])}`, second: `It should be ${missed[0].limit}.`, rest }
    : { lead: `The layout meets ${met.length === 1 ? "the one design rule" : `all ${met.length} design rules`} checked`, second: null, rest };
}

function movementSaid(report: BoltedReport, table: BoltedTable): BoltedSaid {
  const unit = unitOf(report), { stiffness, movement } = report, each = `${unit.force}/${unit.length}`;
  if (!stiffness) return { lead: "Stiffness needs the moduli", second: "State the modulus of the plates and of the bolts.", rest: [] };
  const far = movement ? Math.max(...movement.inner, ...movement.outer) : null;
  return { lead: `Each bolt's stiffness is ${shown(stiffness.bolt)} ${each}${onHalf(report)}, by ${stiffness.words}`, second: far && report.at ? `The plates move at most ${shown(far)} ${unit.length} at ${shown(report.at.load)} ${unit.load}${onHalf(report)}.` : null,
    rest: [...(report.matrix ? [`The stiffness matrix and every point's movement are below, with ${heldWords(report)} held.`] : []), ...(report.other ? [`${cap(report.other.words)} takes ${shown(report.other.bolt)} ${each}.`] : []), ...cautions(report, table)] };
}

const pointName = (report: BoltedReport, { member, row }: { member: BoltedSide; row: number }): string => `${cap(report.names[member].replace(/^the /, ""))} ${row}`;
const heldWords = (report: BoltedReport): string => (report.matrix?.held === "first_inner" ? `${report.names.inner} at row 1` : `${report.names.outer} at row ${report.rows.length}`);
/** The joint's stiffness matrix and the movement of each point, as tables; null where the engine writes none. */
export function matrixTables(report: BoltedReport): { matrix: CompareView["table"]; moves: CompareView["table"] | null; note: string; movesNote: string } | null {
  const m = report.matrix, unit = unitOf(report);
  if (!m) return null;
  const names = m.points.map((p) => pointName(report, p));
  return { note: `${unit.force}/${unit.length}${onHalf(report)}, ${heldWords(report)} held`, movesNote: m.force === undefined ? "" : `${unit.length}, for ${shown(m.force)} ${unit.force}${onHalf(report)}, ${heldWords(report)} held`,
    matrix: { caption: `The stiffness matrix over the points that move, with ${heldWords(report)} held`, head: ["", ...names], rows: m.rows.map((row, k) => ({ own: false, cells: [names[k], ...row.map((v) => (v === 0 ? "0" : shown(v).replace(/^-/, "−")))] })) },
    moves: m.movement ? { caption: "How far each point moves along the load", head: ["Point", `Moves (${unit.length})`], rows: m.movement.map((v, k) => ({ own: false, cells: [names[k], shown(v)] })) } : null };
}

/** What of the message an answer does not count: "factor", a margin with no number, "factor 1.5", a factor of safety its words name or a number that may be one, "value", all else, or "both". */
export type Uncounted = false | "factor" | `factor ${number}` | "value" | "both";
/** What this answer leaves out, or an answer before it did (`before`). A factor of safety that was named, or a number that may be one, stays left out until a later
 * message states that very factor; a margin with no number until one states a factor other than the joint already holds (`held`). All else stays left out until a new joint, which ends everything: a width stated later settles no thickness, and a factor no strength that the message lowered ("reduced by 20 %"). */
export function factorOpen(unread: readonly { reason: string; quote?: string; settled_by?: "factor" | number | null }[], steps: readonly { tool: string; change?: unknown }[], before: Uncounted, held?: number): Uncounted {
  const change = steps.find((s) => s.tool === "describe")?.change as { whole?: unknown; stated?: { path?: unknown; value?: unknown }[] } | undefined;
  const stated = change?.stated?.find((e) => e.path === "safety.factor" && e.value !== held)?.value;
  const ends = (one: Uncounted): boolean => change?.whole === true || stated !== undefined && (one === "factor" || one === `factor ${Number(stated)}`);
  const open = new Set<Uncounted>((before === "both" ? (["factor", "value"] as const) : [before]).filter((one) => one && !ends(one)));
  for (const { reason, quote, settled_by: by } of unread) {
    if (reason === "no_factor") open.add(by === "factor" ? by : typeof by === "number" ? `factor ${by}` : "value");
    else if (reason === "not_used" || reason === "held_already" || /\d/.test(quote ?? "")) open.add("value");
  }
  if (open.size < 2) return [...open][0] ?? false;
  return open.has("factor") ? "both" : "value"; // two that end apart: only the whole joint ends both
}
/** What the conversation was kept with, read back; a word not known here leaves both open. */
export const keptUncounted = (kept: unknown): Uncounted => (!kept ? false : kept === "value" || kept === "factor" || typeof kept === "string" && /^factor \d+(?:\.\d+)?$/.test(kept) ? kept as Uncounted : "both");
/** What ends what is left out, in words: an answer after it no longer shows the part of the message it was. */
const settles = (left: Exclude<Uncounted, false>): string => left === "factor" ? "To settle it, state the factor of safety."
  : left === "both" ? "To settle it, state the whole joint again with its factor of safety and that part in it."
  : left === "value" ? "To settle it, state the whole joint again with that part in it, or without it if it does not count."
  : `If it is a factor of safety of ${left.slice(7)}, state it as one. If not, state the whole joint again with that part in it.`;

/** The words of an answer: what was asked, first and large. `whole` answers with what the values stated can tell. */
export function boltedSaid(asks: BoltedAsks, report: BoltedReport, table: BoltedTable, question = "", uncounted: Uncounted = false): BoltedSaid {
  const said = saidOf(asks, report, table, question, uncounted), loads = asks === "failure" || asks === "modes" || asks === "whole" || asks === "stress";
  return loads ? { ...said, rest: [...holesSaid(report), ...relievedSaid(report), ...said.rest] } : asks === "bolts" && report.at?.what === "failure" ? { ...said, rest: [...holesSaid(report), ...said.rest] } : said;
}
function saidOf(asks: BoltedAsks, report: BoltedReport, table: BoltedTable, question: string, uncounted: Uncounted): BoltedSaid {
  switch (asks) {
    case "failure": return failureAsked(failureSaid(report, table, uncounted), report, question, uncounted);
    case "modes": return modesSaid(report, table, uncounted);
    case "bolts": return boltsSaid(report, table, question);
    case "stress": return stressSaid(report, table, question);
    case "rules": return rulesSaid(report);
    case "movement": return movementSaid(report, table);
    case "outside": return { lead: "What this assumes and leaves out", second: null, rest: [...report.assumptions, ...(report.not_checked.length ? [`Not checked: ${listed(report.not_checked)}.`] : [])] };
    case "whole": {
      if (report.failure && several(report)) { const said = failureSaid(report, table, uncounted), bolts = boltsSaid(report, table); return { ...said, rest: [`${bolts.lead}.`, ...said.rest] }; }
      return report.failure ? failureSaid(report, table, uncounted) : several(report) ? boltsSaid(report, table) : failureSaid(report, table);
    }
  }
}

/** The graph an answer leads with: the load on each bolt where there are rows to share it, the load for each way of failing where that was
 * asked or there is one row, or none. */
export function boltedGraph(asks: BoltedAsks, report: BoltedReport): "bolts" | "modes" | null {
  if (asks === "outside" || asks === "rules" || asks === "movement" && report.matrix) return null;
  if (asks === "modes" && report.checks.length > 1) return "modes";
  if (several(report)) return "bolts";
  return report.checks.length > 1 ? "modes" : null;
}

export type BoltBar = { row: number; value: number; other: number | null; strong: boolean; said: string };
/** The load on each bolt, a bar a row, with the half-joint method's beside it where the engine gives one; shares of the load where none is stated. */
export function boltBars(report: BoltedReport): { bars: BoltBar[]; unit: string; other: string | null } {
  const loads = report.rows.every((r) => typeof r.bolt_load === "number"), unit = loads ? unitText(report.units.force) : "% of the load", most = mostLoaded(report);
  const bars = report.rows.map((r, k): BoltBar => {
    const value = loads ? r.bolt_load! : (r.share / r.bolts) * 100, half = report.other ? (loads ? report.other.bolt_loads?.[k] ?? null : (report.other.shares[k] / r.bolts) * 100) : null;
    return { row: r.row, value, other: half, strong: most.includes(r.row), said: `Row ${r.row}: ${shown(value)} ${loads ? unit : "%"} on ${r.bolts > 1 ? `each of ${r.bolts} bolts` : "its bolt"}${loads ? `, ${percent(r.share)} of the load` : ""}${half === null ? "" : `; ${report.other!.words} ${shown(half)} ${loads ? unit : "%"}`}` };
  });
  return { bars, unit, other: bars.some((b) => b.other !== null) ? cap(report.other!.words) : null };
}
/** The load for each way of failing, the lowest first; `left`: what its load leaves out, so that it is the most it can be. */
export const modeBars = (report: BoltedReport) => [...report.checks].sort((a, b) => a.load - b.load).slice(0, 8).map((c, k) => ({ words: `${cap(c.words)}${several(report) ? `, row ${c.row}` : ""}`, left: without(report, c).slice(2), load: c.load, strong: k === 0 }));

/** What each question asks for, answered in turn, each led by what its own words name: two that lead with the same words are one answer, with the fuller of their lines. */
export function boltedAnswers(asked: readonly BoltedAsks[], report: BoltedReport, table: BoltedTable, questions: readonly string[] = [], uncounted: Uncounted = false): Named<BoltedSaid>[] {
  const out: BoltedSaid[] = [], told = new Set<string>();
  for (const said of asked.map((a, k) => boltedSaid(a, report, table, questions[k], uncounted))) {
    const at = out.findIndex((s) => s.lead === said.lead);
    if (at < 0) out.push(said); else if (said.rest.length > out[at].rest.length) out[at] = said;
  }
  return out.map((s, k) => (k || asked.every((a) => a === "outside") ? { ...s, check: null } : withStrengths(s, report, { table }, out.slice(1)))).map((s, k) => ({ ...s, rest: [...(k ? [] : [FACTOR_MISSED]), ...s.rest].filter((line) => !told.has(line) && !out.some((other) => other !== s && `${other.lead}.` === line) && !!told.add(line)) })); // a caution is said once
}

/** Every row of bolts as the engine works it. */
export function rowsTable(report: BoltedReport): { caption: string; head: string[]; rows: { cells: string[]; own: boolean }[] } {
  const unit = unitOf(report), loads = report.rows.some((r) => r.bolt_load !== undefined), most = mostLoaded(report), num = (v: number | undefined) => (typeof v === "number" ? shown(v) : "–");
  const sides = (["inner", "outer"] as const).filter((side) => report.rows.some((r) => r[side])), name = (side: BoltedSide) => cap(report.names[side].replace(/^the /, ""));
  const moved = report.movement;
  return { caption: `Each row of bolts, from the end the load comes in at${moved ? `. Movement is along the load, from ${report.names.outer} at the last row` : ""}`,
    head: ["Row", "Bolts", "Share of the load", ...(loads ? [`Each bolt (${unit.force})`] : []), ...sides.flatMap((side) => [`${name(side)}: load (${unit.load})`, `${name(side)}: bearing (${unit.stress})`, `${name(side)}: at the hole (${unit.stress})`, ...(moved ? [`${name(side)}: moves (${unit.length})`] : [])])],
    rows: report.rows.map((r) => ({ own: several(report) && most.includes(r.row), cells: [String(r.row), String(r.bolts), percent(r.share), ...(loads ? [num(r.bolt_load)] : []),
      ...sides.flatMap((side) => [num(r[side]?.load), num(r[side]?.bearing), num(r[side]?.peak ?? r[side]?.average), ...(moved ? [num(moved[side][r.row - 1])] : [])])] })) };
}

/** What the calculation is, in the small line under the answer. */
/** What every bolted answer takes for granted, said under each of them: a message that says otherwise in words the reading misses still finds it here. The direct answers say the same sentence (`GRANTED`, api/src/anisotropy_api/direct_taken.py). */
export const TAKEN_FOR_GRANTED = "Taken for granted: one steady pull in the plane of the plates, straight through the middle of the bolts and applied once; every bolt in place and whole; the holes of one row in line behind those of the next, not staggered; the bolts' plain shank, not their thread, where they are sheared; round holes that fit the bolts closely; each plate of one thickness and one strength throughout; plates that touch; the temperature your strengths are for, which is room temperature for most printed values. Where your joint is not like that, it can be weaker than this.";
export const boltedMethod = (report: BoltedReport): string => ["Hand calculation", ...(report.shared === "equal" ? ["bolts sharing the load alike"] : []), ...(report.stiffness ? [`each bolt a spring, ${report.stiffness.words}`] : []), "static load in tension"].join(" · ") + `. ${TAKEN_FOR_GRANTED}`;

const PLATE_VALUES: [string, string, keyof ReturnType<typeof unitsOf>][] = [["thickness", "thickness", "length"], ["edge_distance", "last holes to its own end", "length"], ["modulus", "modulus", "modulus"], ["tension_strength", "strength in tension", "stress"],
  ["bearing_strength", "strength in bearing", "stress"], ["shear_strength", "strength in shear", "stress"], ["concentration", "stress concentration, as stated", "none"], ["material", "material", "none"]];
const VALUES: [string, string, string, keyof ReturnType<typeof unitsOf>][] = [
  ["bolt", "diameter", "Bolts: diameter", "length"], ["bolt", "hole_diameter", "Bolts: hole diameter", "length"], ["bolt", "modulus", "Bolts: modulus", "modulus"], ["bolt", "shear_strength", "Bolts: shear strength", "stress"],
  ["layout", "pitch", "Spacing across the load", "length"], ["layout", "width", "Whole width", "length"], ["layout", "edge_distance", "Last holes to the plate's end", "length"], ["layout", "side_distance", "Holes to the plate's side", "length"],
  ["patch", "hole_diameter", "Hole the patch covers: diameter", "length"]];
/** With the units a modulus and a bolt's stiffness are stated in, which the report does not name: Msi beside ksi, GPa beside MPa. */
const unitsOf = (report: BoltedReport, table: BoltedTable) => {
  const own = REPAIR_UNIT_LABELS[table.units as RepairUnits] as (typeof REPAIR_UNIT_LABELS)[RepairUnits] | undefined;
  return { ...unitOf(report), modulus: own?.modulus ?? "", stiffness: own?.load ?? "", none: "" };
};
/** Every value stated, in words, in the order an engineer states them. */
export function boltedValues(table: BoltedTable, report: BoltedReport): { is: string; value: string }[] {
  const units = unitsOf(report, table), out = [{ is: "Bolts work in", value: `${report.shear} shear` }];
  const group = (name: string) => (table[name] ?? {}) as Record<string, unknown>;
  const add = (is: string, value: unknown, unit: string) => { if (typeof value === "number") out.push({ is, value: withUnit(shown(value, 6), unit) }); else if (typeof value === "string") out.push({ is, value }); };
  for (const side of ["inner", "outer"] as const) for (const [key, words, unit] of PLATE_VALUES) {
    const used = key === "concentration" ? report.relieved?.find((r) => r.side === side) : undefined;
    if (used) out.push({ is: `${cap(report.names[side])}: ${words}`, value: `${shown(used.stated, 6)}, used as ${shown(used.used, 4)} with its relief` });
    else add(`${cap(report.names[side])}: ${words}`, (group("members")[side] as Record<string, unknown> | undefined)?.[key], units[unit]);
  }
  for (const [of, key, words, unit] of VALUES) add(words, of === "bolt" && key === "hole_diameter" && report.holes ? report.holes.hole : group(of)[key], units[unit]);
  add("Relief of a composite's stress concentration, C", group("concentration").relief, "");
  const across = takenAcross(table, report);
  if (across) out.push({ is: across.is, value: across.value });
  const rows = Array.isArray(table.rows) ? table.rows as { spacing?: number; bolts?: number }[] : [], gaps = [...new Set(rows.map((r) => r.spacing).filter((s): s is number => typeof s === "number"))];
  add(report.kind === "patch" ? "Rows of bolts each side of the hole" : "Rows of bolts", rows.length, "");
  if (gaps.length) out.push({ is: "Row to row", value: withUnit(gaps.map((g) => shown(g, 6)).join(", "), units.length) });
  const each = rows as { bolts?: number; bolt_load?: number; share?: number }[], alike = each.every((r) => r.bolts === each[0]?.bolts);
  if (alike) add(each.length > 1 ? "Bolts in each row" : "Bolts in the row", each[0]?.bolts, "");
  each.forEach((r, k) => { const row = `Row ${k + 1}`; if (!alike) add(`${row}: bolts`, r.bolts, ""); add(`${row}: load on each bolt`, r.bolt_load, units.force); if (typeof r.share === "number") out.push({ is: `${row}: part of the load`, value: percent(r.share) }); });
  add("Bolts: stiffness of each", group("bolt").stiffness, units.stiffness);
  add(report.half ? "Load on the whole joint" : "Load", group("applied").load, units.load);
  const strip = group("applied").strip;
  add("Factor of safety on the load", group("safety").factor, "");
  add(typeof strip === "number" ? `Load on ${withUnit(shown(strip, 6), units.length)} of width` : "Load on the whole width", group("applied").force, units.force);
  return out;
}

const COMPARED: Record<string, string> = { "rows.count": "number of rows", "layout.pitch": "spacing across the load", "layout.edge_distance": "distance to the plate's end", "layout.width": "width", "bolt.diameter": "bolt diameter",
  "bolt.hole_diameter": "hole diameter", "bolt.modulus": "bolts' modulus", "bolt.shear_strength": "bolts' shear strength" };
export function comparedName(path: string, names: Record<BoltedSide, string>): string {
  const plate = /^members\.(inner|outer|all)\.(\w+)$/.exec(path);
  if (plate) return `${plate[2].replace(/_/g, " ")} of ${plate[1] === "all" ? "both plates" : names[plate[1] as BoltedSide]}`;
  return COMPARED[path] ?? (/spacing$/.test(path) ? "spacing between the rows" : /bolts$/.test(path) ? "number of bolts in a row" : path.split(".").at(-1)!.replace(/_/g, " "));
}

/** Several values of one input side by side: the failure load at each where the strengths are stated, else the most any bolt carries. */
export function boltedCompareView(compared: BoltedCompared, report: BoltedReport): Named<CompareView> | null {
  const rows = (compared.rows ?? []).filter((r) => !r.refused);
  if (compared.refused || !rows.length) return null;
  const unit = unitOf(report), name = comparedName(compared.path, report.names), of = compared.unit === "D" ? "bolt diameters" : compared.unit ? unitText(compared.unit) : "";
  const fails = rows.every((r) => r.failure), inAll = fails && rows.every((r) => r.in_all !== undefined), load = (r: BoltedComparedRow) => (inAll ? r.in_all! : r.failure!.load), loads = inAll ? unit.force : unit.load;
  const is = (r: BoltedComparedRow) => (fails ? load(r) : r.highest_bolt! * 100), isUnit = fails ? loads : "%", at = (r: BoltedComparedRow) => (typeof r.value === "number" ? withUnit(shown(r.value, 6), of) : r.value);
  const best = rows.reduce((b, r) => ((fails ? is(r) > is(b) : is(r) < is(b)) ? r : b)), least = rows.reduce((b, r) => ((fails ? is(r) < is(b) : is(r) > is(b)) ? r : b));
  const flat = Math.abs(is(best) - is(least)) < 1e-6 * Math.abs(is(best)), numeric = rows.every((r) => typeof r.value === "number"), missed = rows.filter((r) => r.rules_missed?.length);
  const sorted = numeric ? [...rows].sort((a, b) => Number(a.value) - Number(b.value)) : rows, open = fails ? rows.filter((r) => r.not_checked?.length) : [], most = (r: BoltedComparedRow) => (open.includes(r) ? "no more than " : "");
  const kept = rows.filter((r) => r.holes?.is === "kept"), unsaid = rows.some((r) => r.holes && !r.holes.said), holed = compared.path === "bolt.diameter" && rows.some((r) => r.holes), fresh = rows.some((r) => r.holes?.is === "new"), here = unitText(report.units.length);
  const holes = unsaid ? [`It is not clear from your message whether the holes stay, so each bolt that goes in the holes there are is worked in them and in new ones${compared.clearance ? ` with the same ${withUnit(shown(compared.clearance, 3), here)} of clearance` : ""}, and the weaker counts.`]
    : holed && !fresh ? [`The bolts are in the ${withUnit(shown(kept[0].holes!.hole, 4), here)} holes there are.`] : holed ? [`Each other bolt has new holes${compared.clearance ? ` with the same ${withUnit(shown(compared.clearance, 3), here)} of clearance` : ""}.`] : [];
  const left = open.length ? [`${open.length === rows.length ? "" : `At ${listed(open.map(at))} not everything is checked. `}${leftOut([...new Set(open.flatMap((r) => r.not_checked!))], [...new Set(open.flatMap((r) => r.asks ?? []))])} It may come first and change which is best.`] : [];
  const widths = [...new Set(rows.flatMap((r) => r.width ?? []))], unwide = widths.length ? [`Nobody stated the width, so ${widths.length === 1 ? `every one is worked on a joint ${withUnit(shown(widths[0], 6), here)} wide` : `each is worked on its own: ${listed(rows.flatMap((r) => (r.width === undefined ? [] : [`${at(r)} on ${withUnit(shown(r.width, 6), here)}`])))}`}. A narrower joint is weaker.`] : [];
  return withStrengths({
    lead: flat ? `The ${name} changes nothing ${open.length ? "in what is checked" : "here"}: ${withUnit(shown(is(best)), isUnit)} at every value` : fails ? `${cap(at(best))} carries the most${open.length ? " in what is checked" : ""}: it fails at ${most(best)}${withUnit(shown(is(best)), isUnit)}` : `${cap(at(best))} loads the bolts most evenly: at most ${shown(is(best), 3)} % on one`,
    second: flat || rows.length < 2 ? left[0] ?? null : `The least is ${withUnit(shown(is(least), fails ? undefined : 3), isUnit)}, at ${at(least)}.`,
    rest: [FACTOR_MISSED, ...(report.safety && fails ? [`These are the loads it fails at, so the factor of safety of ${shown(report.safety.factor)} is not in them.`] : []), ...unwide, ...(flat ? [] : left), ...holes, ...(missed.length ? [`At ${listed(missed.map(at))} a design rule is missed: ${listed([...new Set(missed.flatMap((r) => r.rules_missed!))])}.`] : [])],
    method: boltedMethod(report),
    graph: numeric && rows.length > 2 && !flat ? { title: fails ? "Load it fails at" : "Most on one bolt", note: isUnit, unit: isUnit, across: withUnit(name, of ? `(${of})` : ""), limit: null, marks: [{ x: Number(best.value), y: is(best), text: shown(is(best)) }],
      series: [{ name: cap(name), color: "#3987e5", points: sorted.map((r) => ({ x: Number(r.value), y: is(r) })) }], bounds: sorted.map((r) => ({ x: Number(r.value), label: shown(Number(r.value), 6) })), alt: `${fails ? "The load it fails at" : "The most one bolt carries"} against the ${name}` } : null,
    table: { caption: `The joint at each ${name}`, head: [cap(name), ...(holed ? [`Hole (${here})`] : []), ...(fails ? [`Fails at (${loads})`, "First by"] : []), "Most on one bolt"],
      rows: (compared.rows ?? []).map((r) => ({ own: r === best && !flat, cells: r.refused ? [String(r.value), r.refused, ...(holed ? [""] : []), ...(fails ? ["", ""] : [])] : [at(r), ...(holed ? [r.holes ? shown(r.holes.hole, 4) : shown(Number(r.value), 4)] : []), ...(fails ? [`${open.includes(r) ? "≤ " : ""}${shown(load(r))}`, r.failure!.words] : []), percent(r.highest_bolt!)] })) },
  }, report, fails ? { varied: compared.path, sets: rows.map((r) => ({ name: at(r), strengths: r.strengths })) } : { sets: [{ name: "", strengths: [] }] });
}


/** One input found from the load (amendment 4): the size or the count at which the joint just carries it, what decides it, and the joint a little to each side. */
export function boltedSizeView(size: BoltedSize, report: BoltedReport, uncounted: Uncounted = false): Named<CompareView> | null {
  if (size.refused || !size.rows?.length) return null;
  const count = size.unit === "", name = comparedName(size.path, report.names), units = unitText(size.unit), total = size.path === "rows.all.bolts" && report.rows.length === 1;
  const wide: Wide = { settled: size.settled, wide: size.wide ?? (size.width_taken === undefined ? report.wide : { width: size.width_taken, bolts: report.rows.map((r) => r.bolts) }) }, on = uncounted ? `${ifOn(report, wide)}${UNCOUNTED}` : onlyIf(report, wide);
  const at = (v: number) => (count ? shown(v) : withUnit(shown(v, 4), units)), load = `${withUnit(shown(size.load), unitText(size.load_unit))}${withFactor(size.factor)}${on}`;
  const comes = size.path === "rows.count" ? plural(size.value, "row") + " of bolts" : size.path === "rows.all.bolts" ? plural(size.value, "bolt") + (total ? "" : " in each row") : `${size.sense === "most" ? "at most" : "at least"} ${at(size.value)}`;
  const lead = uncounted ? `The ${name} comes to ${comes} for the ${load}`
    : size.path === "rows.count" ? `${plural(size.value, "row")} of bolts ${size.value === 1 ? "carries" : "carry"} the ${load}`
    : size.path === "rows.all.bolts" ? `${plural(size.value, "bolt")}${total ? "" : " in each row"} ${size.value === 1 ? "carries" : "carry"} the ${load}`
      : `The ${name} ${size.sense === "most" ? "may be at most" : "has to be at least"} ${at(size.value)} to carry the ${load}`;
  const now = size.stated === null ? null : size.until !== undefined && (size.sense === "most" ? size.stated < size.until : size.stated > size.until) ? false : size.sense === "most" ? size.stated <= size.value * (1 + 1e-9) : size.stated >= size.value * (1 - 1e-9);
  const less = size.rows[0], fewer = count && less.failure && less.value < size.value ? `${shown(less.value)} would fail at ${withUnit(shown(less.failure.load), unitText(size.load_unit))}.` : null;
  return withStrengths({
    lead, second: `What decides it is ${size.first}.${fewer ? ` ${fewer}` : ""}`,
    rest: [
      FACTOR_MISSED,
      ...(size.not_checked?.length ? [`${leftOut(size.not_checked, size.asks ?? [])} It may need ${size.sense === "most" ? "less" : "more"} than this.`] : []),
      ...(now === null ? [] : [now && uncounted ? `You gave ${at(size.stated!)}. Part of what you wrote is not counted, so whether that is enough is not said.` : `The ${at(size.stated!)} you gave ${now ? `is enough${size.not_checked?.length ? " for what is checked" : ""}${withFactor(size.factor)}, if that holds` : "is not enough"}.`]),
      ...(size.over !== undefined && size.bolts ? [`Across ${withUnit(shown(size.over, 4), unitText(report.units.length))} that is ${plural(size.bolts, "bolt")} in each row.`] : []),
      ...(size.over !== undefined && size.bolts === null ? [`Across ${withUnit(shown(size.over, 4), unitText(report.units.length))} no whole number of bolts carries it: fewer are too far apart, and more leave too little plate between the holes.`] : []),
      ...(size.holes ? [`${size.holes.is === "kept" ? "It goes in" : "It has"} ${size.holes.is === "kept" ? `the ${withUnit(shown(size.holes.hole, 4), unitText(report.units.length))} holes there are` : `new holes of ${withUnit(shown(size.holes.hole, 4), unitText(report.units.length))}, with the clearance as before`}.${size.holes.said ? "" : " It is not clear from your message whether the holes stay, so the weaker case counts."}`] : []),
      ...(size.in_old ? [`In the ${withUnit(shown(size.in_old.hole, 4), unitText(report.units.length))} holes there are it fails at ${withUnit(shown(size.in_old.load), unitText(size.load_unit))}${size.in_old.enough ? (uncounted ? "" : ", which is enough too") : ", which is not enough"}.`] : []),
      ...(size.until === undefined ? [] : [`${size.sense === "most" ? "Below" : "Above"} ${at(size.until)} it fails again.`]),
      ...(size.one_line ? ["No width and no number of bolts across it is stated, so the whole force is put on one line of bolts."] : []),
      ...(size.assumptions ?? []).filter((said) => /\bnot worked\b/.test(said)),
      ...(size.assumed_row ? ["The bolts are taken to share the load equally, as no rows are stated."] : []),
      ...(size.rules_missed.length ? [`At this size a design rule is missed: ${listed(size.rules_missed)}.`] : [])],
    method: boltedMethod(report), graph: null,
    table: { caption: `The joint at each ${name}`, head: [cap(name), `Fails at (${unitText(size.load_unit)})`, "First by"],
      rows: size.rows.map((r) => ({ own: r.value === size.value, cells: r.failure ? [at(r.value), `${r.at_most ? "≤ " : ""}${shown(r.failure.load)}`, r.failure.words] : [at(r.value), r.refused ?? "", ""] })) },
  }, report, { varied: size.path, wide, sets: [{ name: "", strengths: size.strengths }] });
}

/** A layout worked out for a joint left open, in words and one row for each material and thickness on offer. */
export function boltedDesignView(design: BoltedDesign, report: BoltedReport, uncounted: Uncounted = false): Named<CompareView> {
  const unit = unitOf(report), { chosen, need } = design, patch = report.kind === "patch", what = patch ? "patch" : "outer plate", size = (v: number) => `${shown(v, 4)} ${unit.length}`;
  const named = design.options.some((o) => o.name), sizes = new Set(design.options.map((o) => o.diameter)).size > 1;
  return withStrengths({
    lead: `Use a ${size(chosen.thickness)} ${what}${chosen.name ? ` of ${chosen.name}` : ""} with ${plural(chosen.rows, "row")} of ${chosen.across === 1 ? "one bolt" : `${chosen.across} bolts`}${patch ? " on each side of the hole" : ""}: it fails at ${shown(chosen.load)} ${unit.load}`.replace("it fails at ", chosen.at_most ? "it fails at no more than " : "it fails at ") + onHalf(report),
    second: `The ${patch ? "patch" : "overlap"} is ${size(chosen.length)} long and ${size(design.width)} wide, with ${chosen.bolts} bolts of ${size(chosen.diameter)}${chosen.hole && chosen.hole > chosen.diameter ? ` in holes of ${size(chosen.hole)}` : ""}. It fails by ${chosen.first}.`,
    rest: [
      FACTOR_MISSED,
      ...(need ? [`That is ${need.met ? "above" : "below"} ${need.factor ? `${shown(need.factor)} times ` : ""}the ${shown(need.load)} ${unit.load}${need.force === undefined ? "" : ` (${withUnit(shown(need.force), unit.force)} in all)`} you asked for${need.factor ? ", as your factor of safety needs" : NO_FACTOR_SAID.replace(" with", ", with")}${!need.met ? "" : uncounted ? ifOn(report) : onlyIf(report)}${uncounted ? UNCOUNTED : ""}${need.met ? `${chosen.at_most ? ", in what is checked" : ""}.` : ": nothing on offer carries it."}`] : []),
      ...strengthsLeft(report, uncounted),
      `By the design rules: ${listed(design.layout.map((r) => `${r.words} ${shown(r.value, 3)} D (${r.limit})`))}. D is the bolt's diameter.`,
      ...(design.row_more !== null ? [design.row_more > chosen.load * 1.02 ? `One more row would carry ${shown(design.row_more)} ${unit.load}.` : "One more row of bolts would add next to nothing, because the first row to fail sees the whole load."] : []),
      ...(design.taken.length ? [`No ${listed(design.taken)} was stated for the ${what}, so the skin's own is used.`] : []),
      `It is the ${design.aim === "lightest" ? "lightest that carries the load" : "strongest"} of ${design.worked} layouts worked${design.aim === "lightest" ? "" : ", with the fewest bolts where several are as strong"}.`],
    method: boltedMethod(report), graph: null,
    table: { caption: "The best layout for each choice on offer", head: [...(named ? ["Material"] : []), `Thickness (${unit.length})`, ...(sizes ? [`Bolts (${unit.length})`] : []), "Rows × across", `Length (${unit.length})`, `Fails at (${unit.load})`, "First by"],
      rows: design.options.map((o) => ({ own: o.chosen, cells: [...(named ? [o.name || "As stated"] : []), shown(o.thickness, 4), ...(sizes ? [shown(o.diameter, 4)] : []), `${o.rows} × ${o.across}`, shown(o.length, 4), `${o.at_most ? "≤ " : ""}${shown(o.load)}`, o.first] })) },
  }, report, { sets: [chosen, ...design.options.filter((o) => !o.chosen)] });
}

/** The sentence the next message goes to the planner with, where values were asked for: what was said before with the answer after it, the one value asked for named. */
export function answeredAsk(before: string, missing: string[], message: string): string {
  const said = before.trim().replace(/\s+$/, ""), lead = missing.length === 1 && !/[a-z]{4}/i.test(message.replace(/\b(?:inch(?:es)?|about)\b/gi, "")) ? `${cap(missing[0])}: ` : "";
  return `${said}${/[.?!]$/.test(said) ? "" : "."} ${lead}${message.trim()}`;
}

export const BOLTED_START = ["Say how thick each plate is, the bolts' size and spacing, the distance to the plate's end, and the load or the strengths. For a patch, also the hole it covers.",
  "You get the load it fails at, what fails first and how the bolts share the load. A value you leave out is asked for, never filled in."];
export const BOLTED_EXAMPLES: { title: string; say: string }[] = [
  { title: "One row of bolts", say: "A 6 mm aluminium plate sits between two 4 mm aluminium straps, held by one row of 8 mm bolts in 8 mm holes, 40 mm apart across the load and 24 mm from the plate ends. Tension strength 440 MPa, bearing 800 MPa and shear 260 MPa for the plates, 620 MPa shear for the bolts. What load does it fail at?" },
  { title: "Several rows", say: "Two 3 mm aluminium straps clamp a 6 mm aluminium plate with four rows of 6 mm steel bolts, 30 mm apart across the load and 24 mm between rows. E is 70 GPa for the plates and 210 GPa for the bolts. The load is 400 N/mm. How do the bolts share it?" },
  { title: "Patch over a hole", say: "A 2 mm aluminium skin with a 30 mm hole gets a 2.5 mm aluminium patch on one face, with two rows of 5 mm steel bolts on each side of the hole, 25 mm apart both ways and 12 mm from the patch end. E is 70 GPa for skin and patch, 210 GPa for the bolts. Does the layout meet the design rules?" },
];

/** A report as its cards take it: one kept from before with the strengths its table holds. */
export const keptStrengths = ({ table, report }: BoltedWorked): BoltedReport => (report.parts ? report : { ...report, strengths: strengthsOf(report, table) });
/** The strengths of what would help, whose words are not a bolted joint's own: the joint's, before the ones tried. */
export const boltedImproveCheck = (found: Improved, report: BoltedReport, table: BoltedTable): Pick<Checks, "width" | "strengths"> | null => (found.refused || found.goal !== "failure" ? null : withStrengths({ lead: "", second: null, rest: [] }, report, { table }).check);

/** What a conversation is called in the list of earlier ones. */
export function boltedTitle(report: BoltedReport): string {
  return `${report.kind === "patch" ? "Bolted patch" : "Bolted joint"}, ${plural(report.rows.length, "row")}${report.drawing ? ` of ${shown(report.drawing.bolt, 4)} ${unitText(report.units.length)} bolts` : " of bolts"}`;
}
/** What can be asked next of an answer that stands, answered from the engine's report the page holds: nothing is planned or worked again. */
export function boltedNext(report: BoltedReport, asked: readonly BoltedAsks[]): { asks: BoltedAsks; say: string }[] {
  const all: { asks: BoltedAsks; say: string; when: boolean }[] = [
    { asks: "bolts", say: "How do the bolts share the load?", when: several(report) },
    { asks: "failure", say: "What load does it fail at?", when: !!report.failure && !asked.includes("whole") && !asked.includes("modes") },
    { asks: "modes", say: "What else can fail, and at what load?", when: report.checks.length > 1 },
    { asks: "rules", say: "Does the layout meet the design rules?", when: report.rules.length > 0 },
    { asks: "stress", say: "What are the stresses at the holes?", when: report.at !== null },
  ];
  return all.filter((q) => q.when && !asked.includes(q.asks)).slice(0, 3).map(({ asks, say }) => ({ asks, say }));
}
/** A question of why, of what a word means, or of what would help with no value to try, which our own pages answer: one with a number in it
 * is about this joint, and with a joint that `stands` what would help is worked on it (amendment 1). */
const HOW_TO = /^\s*(?:how (?:(?:can|could|do|would|should) (?:i|we|you|one)|to)|what (?:can|could|would|should)(?: (?:i|we|you|one))?)\b.*\b(?:lower|reduce|even out|spread|improve|increase|raise|stronger|strengthen|help)\b/i;
export const asksWhy = (message: string, stands = false): boolean => !/\d/.test(message) && (!stands && HOW_TO.test(message) || /^\s*(?:why\b|explain\b|what (?:is|does|are) (?:a |an )?(?:bypass|bearing|net[- ]section|shear[- ]?out|stress concentration|half[- ]joint|edge distance|huth)\b[^,]*\b(?:mean|stress|load|method)?\s*\??\s*$)/i.test(message));
