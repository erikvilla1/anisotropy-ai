/** A flush scarf repair's or scarf joint's answer in words, rows and bars (ADR-0243 amendment 3), from the engine's report. Every number is stated by the
 * engineer or answered by the engine (ADR-0001); this file words, orders and picks, and computes nothing else. Pure, so `tests/scarf.test.ts` holds it. */
import { cap, listed, withUnit, type CompareView } from "./compare-view";
import { shortened } from "./proposals";
import { besideCompared, counted, factorsNamed, isOut, mayCount, outSaid, unworkedSaid, type FactorSaid, type Unworked } from "./scarf-factors";
import type { ValuesUsed } from "./load-taken";
import { shown, unitText } from "./repair";

export type ScarfSide = "laminate" | "patch";
export type ScarfTable = { units?: string } & Record<string, unknown>;
type Place = { x: number; ply: number | null; angle: number | null; mode: string | null };
export type ScarfStrength = Place & { load: number; stress: number; first: "bond" | ScarfSide; also: ScarfSide[]; of_undamaged: number | null; reserve: number | null;
  /** null where a side's strength is not stated, so nothing says that it holds */ holds: boolean | null } & Partial<ScarfFactored>;
/** A load held against the factor of safety stated (amendment 5): what it allows, that load over the factor, and beside a load stated the margin with the
 * factor in it and whether it is kept, null where a side's strength is not stated. With a factor `kept` is the yes or the no, never `holds`. */
export type ScarfFactored = { allows: number; margin?: number; kept?: boolean | null };
export type ScarfBond = { elastic_limit: number; failure: number | null; x: number; yielded_by_cure: boolean; followed_to: number; safety?: { limit: ScarfFactored; failure?: ScarfFactored } };
/** The factor of safety stated, and where a load is the load times it. Not there where none is stated. */
export type ScarfSafety = { factor: number; load?: number; needs?: number };
export type ScarfReach = (Place & { load: number }) | null;
export type ScarfLength = { length: number; slope: number; angle: number;
  /** the steepest scarf looked at does it already */ any: boolean };
export type ScarfReport = {
  direction: "tension" | "compression"; load: number | null;
  shape: { length: number | null; found: boolean; slope: number | null; angle: number | null; depth: number; plies_removed: number | null; length_per_ply: number | null; full: boolean; floor: number | null;
    thickness: number; patch_thickness: number };
  undamaged: { first: number | null; fibres: number | null };
  /** the shortest scarf that carries the load with nothing at its strength, by its bond alone, with the bond elastic; and from where the laminate or the patch, or their fibres, give out before the bond */
  lengths: Record<"whole" | "failure" | "elastic" | "adherend" | "fibres", ScarfLength | null>;
  strength: ScarfStrength | null; bond: ScarfBond | null;
  adherends: Partial<Record<ScarfSide, { first: ScarfReach; fibres: ScarfReach; plied: boolean } | null>>;
  along: { load: number; x: number[]; shear_stress: number[]; shear_strain: number[]; patch_load: number[]; peak: { x: number; shear_strain: number; shear_stress: number } } | null;
  pull_across: number | null; assumptions: string[]; not_checked: string[]; safety?: ScarfSafety;
};
export type ScarfComparedRow = { value: number | string; refused?: string; direction?: ScarfReport["direction"]; length?: number | null; slope?: number | null; found?: boolean; strength?: ScarfStrength | null; bond?: ScarfBond | null; needed?: ScarfLength | null; safety?: ScarfSafety;
  /** as the report's own, for the scarf at this value */ assumptions?: string[]; not_checked?: string[] };
export type ScarfCompared = { path: string; unit?: string | null; rows?: ScarfComparedRow[]; refused?: string };
export type ScarfAsks = "strength" | "length" | "bond" | "plies" | "outside" | "whole";
const ASKS: readonly string[] = ["strength", "length", "bond", "plies", "outside", "whole"];
export const asksOf = (value: unknown): ScarfAsks => (ASKS.includes(String(value)) ? value as ScarfAsks : "whole");

/** What an answer was worked with, kept with it in the conversation; the report is null where only a comparison was asked. */
export type ScarfWorked = { table: ScarfTable; report: ScarfReport | null; engine_version: string };
export type ScarfSaid = { lead: string; second: string | null; rest: string[] };

export const scarfEmpty = (table: ScarfTable): boolean => Object.keys(table).length === 0;
export const sameScarf = (a: ScarfTable, b: ScarfTable): boolean => JSON.stringify(a) === JSON.stringify(b);
/** The scarf a conversation holds, or an empty one. */
export function keptScarf(values: unknown): ScarfTable {
  const held = values && typeof values === "object" ? (values as { scarf?: unknown }).scarf : null;
  return held && typeof held === "object" && !Array.isArray(held) ? held as ScarfTable : {};
}

type Units = { length: string; stress: string; modulus: string; load: string; alpha: string; temperature: string };
const UNITS: Record<string, Units> = { // the engine's systems (engine/src/anisotropy_engine/units.py)
  "SI": { length: "mm", stress: "MPa", modulus: "GPa", load: "N/m", alpha: "1/°C", temperature: "°C" },
  "mm-MPa": { length: "mm", stress: "MPa", modulus: "MPa", load: "N/mm", alpha: "1/°C", temperature: "°C" },
  "US": { length: "in", stress: "ksi", modulus: "Msi", load: "lb/in", alpha: "1/°F", temperature: "°F" },
  "psi": { length: "in", stress: "psi", modulus: "psi", load: "lb/in", alpha: "1/°F", temperature: "°F" },
};
/** The units a scarf's report is in, as the page writes them. */
export const unitsOf = (table: ScarfTable): Units => UNITS[String(table.units)] ?? UNITS["mm-MPa"];
const row = (table: ScarfTable, name: string) => (table[name] && typeof table[name] === "object" ? table[name] : {}) as Record<string, unknown>;
/** What a side is called: laminate or patch, always, with the engineer's own name beside it: "the patch (carbon)", "the titanium patch". A name alone says no side where both have it, or
 * where the plan gave it to the wrong one (ADR-0243 amendment 7), so every line that names a side takes its words from here. */
export function sideName(table: ScarfTable, side: ScarfSide): string {
  const given = row(table, side).name, name = typeof given === "string" ? given.trim().replace(/^the\s+/i, "") : "", says = (word: ScarfSide) => new RegExp(`\\b${word}\\b`, "i").test(name);
  return !name ? `the ${side}` : says(side) && !says(side === "patch" ? "laminate" : "patch") ? `the ${name}` : `the ${side} (${name})`;
}
const percent = (share: number): string => `${shown(share * 100, 3)} %`;
const slopeWords = (slope: number): string => `${shown(slope, 3)} to 1`;
const degrees = (angle: number): string => `${shown(angle, 3)}°`.replace(/^-/, "−");
const close = (a: number, b: number): boolean => Math.abs(a - b) <= 0.01 * Math.max(Math.abs(a), Math.abs(b));

/** What gives out, in an engineer's words: the bond, a ply of a side by how it fails, or a side stated by one strength. */
function reachWords(table: ScarfTable, first: "bond" | ScarfSide, at: Place, also: ScarfSide[] = []): string {
  if (first === "bond") return at.mode === "adhesive elastic limit" ? "the bond reaches its elastic limit" : "the bond fails in shear";
  const where = [first, ...also].map((side) => sideName(table, side)).join(" and ");
  if (at.angle === null) return `${where} ${also.length ? "reach their" : "reaches its"} strength`;
  const ply = `a ${degrees(at.angle)} ply`, mode = at.mode ?? "", along = /^longitudinal/.test(mode) ? " along its fibres" : /^transverse/.test(mode) ? " across its fibres" : "";
  return `${mode === "transverse tension" ? `${ply} cracks between its fibres` : mode === "longitudinal tension" ? `the fibres of ${ply} break` : /(?:tension|compression|shear)$/.test(mode) ? `${ply} reaches its strength in ${mode.split(" ").at(-1)}${along}` : `${ply} reaches its strength`} in ${where}`;
}

/** On every answer with no factor of safety stated (ADR-0243 amendment 5). No reading of free text can be shown complete, so it says how one is counted. */
export const FACTOR = "No factor of safety is counted here. If your message has one, state it again, such as \"with a factor of safety of 1.5\".";
/** What an answer says beside its numbers (amendment 6): the factors of safety read in the conversation, the numbers it has left out, the messages that gave no
 * answer, and what went with the scarf before this one, said once. */
export type FactorNote = { factors?: FactorSaid[]; left?: LeftOut[]; unworked?: Unworked[]; ended?: FactorSaid[] };
/** A part of a message with a number no value uses (amendment 6), in the engineer's words, and what the scarf's values have to be, by path, for it to be used. */
export type LeftOut = { quote: string; needs?: Record<string, number[]>; /** a fracture energy's figure, which no value of a scarf takes (amendment 11) */ energy?: true };
/** A value of the scarf by its path: the patch's own, or the laminate's where it has none of its own. A push is kept below zero, so its size is read. */
export function valueAt(table: ScarfTable, path: string): number | null {
  const [of, key] = path.split("."), value = row(table, of)[key] ?? (of === "patch" ? row(table, "laminate")[key] : undefined);
  return typeof value === "number" ? Math.abs(value) : null;
}
const met = (needs: LeftOut["needs"], table: ScarfTable): boolean => !!needs && Object.entries(needs).every(([path, values]) => {
  const is = valueAt(table, path);
  return is !== null && values.some((v) => Math.abs(is - Math.abs(v)) <= 1e-4 * Math.max(is, Math.abs(v)));
});
/** What stays left out after an answer: what was left out before it and what it leaves out itself, but for a number the scarf's values now have in them. A scarf
 * stated anew ends what was said of the one before. A factor of safety stated later ends nothing: the lowered strength it is counted over is still not lowered. */
export function leftOpen(unread: readonly { quote: string; reason: string; needs?: Record<string, number[]> }[], steps: readonly { tool: string; change?: unknown }[], before: readonly LeftOut[], table: ScarfTable): LeftOut[] {
  const anew = steps.some((s) => s.tool === "describe" && (s.change as { whole?: unknown } | null | undefined)?.whole === true);
  const now = unread.filter((p) => p.reason !== "factor_stated").filter((p) => p.reason === "not_used" || p.reason === "held_already" || p.reason !== "no_factor" && /\d/.test(p.quote)).map(({ quote, needs, reason }): LeftOut => (reason === "fracture_energy" ? { quote, energy: true } : needs ? { quote, needs } : { quote }));
  const kept = anew ? [] : before.filter((b) => !now.some((p) => p.quote === b.quote));
  return [...kept, ...now.filter((p, k) => now.findIndex((q) => q.quote === p.quote) === k)].filter((p) => !met(p.needs, table));
}
/** What a conversation was kept with, read back. */
export function keptLeft(values: unknown): LeftOut[] {
  const left = values && typeof values === "object" ? (values as { left?: unknown }).left : null;
  return !Array.isArray(left) ? [] : left.filter((p): p is LeftOut => !!p && typeof p === "object" && typeof (p as LeftOut).quote === "string").map(({ quote, needs, energy }) => (energy === true ? { quote, energy } : needs && typeof needs === "object" && Object.keys(needs).length && Object.values(needs).every(Array.isArray) ? { quote, needs } : { quote }));
}
export const numbersOf = (text: string): number[] => (text.match(/\d+(?:\.\d+)?|\.\d+/g) ?? []).map(Number);
const LEAVE_WORD = "(?:please\\s+|ok(?:ay)?,?\\s+|yes,?\\s+|just\\s+)*", LEAVE_IT = "(?:it|(?:that|this)(?:\\s+one)?|them|those|these|both|all\\s+of\\s+(?:it|them))", LEAVE_NUMBER = "(?:the\\s+|that\\s+)?(?:(?:safety\\s+factor|factor(?:\\s+of\\s+safety)?)\\s+(?:of\\s+)?)?\\d*\\.?\\d+\\s*(?:%|per\\s?cent)?(?:\\s+(?!and\\b|but\\b|then\\b|out\\b)[a-z-]+){0,3}?";
/** A whole message such as "leave it out", or with a number, "leave out the 0.8". */
export const LEAVES_OUT = new RegExp(`^\\s*${LEAVE_WORD}(?:(?:leave|keep)\\s+(?:${LEAVE_IT}|${LEAVE_NUMBER})\\s+out|leave\\s+out\\s+(?:${LEAVE_IT}|${LEAVE_NUMBER})|ignore\\s+(?:${LEAVE_IT}|${LEAVE_NUMBER}))(?:,?\\s+(?:please|thanks|thank you))?[\\s.!]*$`, "i");
/** Whether every number the engineer names is among these. */
export const allOf = (said: readonly number[], among: readonly number[]): boolean => said.every((n) => among.includes(n));
export const quoted = (left: readonly { quote: string }[]): string => left.map((p) => `"${shortened(p.quote)}"`).join("; ");
/** First under the words of every answer while a number is left out. */
function openWords({ left: all = [] }: FactorNote): string[] {
  const left = all.filter((p) => !p.energy), energies = all.filter((p) => p.energy);
  return [...(left.length ? [`Not in these values: ${quoted(left)}. If it lowers a strength, the load can read too high, and a length too short. ${left.every((p) => p.needs) ? "State the value with it counted" : "State the scarf again with it counted"}, or say "leave it out".`] : []),
    ...(energies.length ? [`Not used: ${quoted(energies)}. This calculation takes no fracture energy or toughness. If ${energies.length > 1 ? "one of these" : "that"} is your load, say "the load is" and the figure, or say "leave it out".`] : [])];
}
/** No yes and no margin while a number or a factor of safety is left out, or a message that may have one was not worked. */
const unsure = (note: FactorNote): boolean => !!note.left?.length || !!note.factors?.some(isOut) || !!note.unworked?.some(mayCount);
/** A lead that gives no result has nothing to hold back. */
const NO_RESULT = /^(?:A strength needs|The length depends on|That needs the strengths)\b/;
const without = (lead: string, note: FactorNote): string => (!unsure(note) || NO_RESULT.test(lead) ? lead
  : `Without part of what you wrote, ${lead.replace(/^(?:By|It|What|The|With|Your|A|An|Only|No|Every)\b/, (word) => word.toLowerCase())}`);
const withFactor = (safety?: ScarfSafety | null): string => (safety ? ` with the factor of safety of ${shown(safety.factor)}` : "");
/** The margin with the factor in it: one that is nothing is 0, not the last figure of a search. */
const marginWords = (margin: number): string => shown(Math.abs(margin) < 1e-5 ? 0 : margin, 3).replace(/^-/, "−");
/** After what is counted, whatever it is: the reading goes by the words, so it can miss one, and only the engineer knows what they wrote. */
export const CHECK = "Check this against what you wrote: if a factor of safety is not named here, state it again.";
const COUNTS = ["", "One factor", "Two factors", "Three factors", "Four factors", "Five factors", "Six factors"];
/** The one line of the record under every answer (amendment 6): which factors of safety are counted, where, and what they come to; which were stated and are not;
 * the messages that gave no answer; and the words that ask the engineer to check it. `rows` is what a comparison of factors says of its own rows, in place of what
 * is counted on the load. It names what it knows and never says that every, all or no other is counted: a wording the reading missed is known to the engineer alone. */
export function factorLine(note: FactorNote, table: ScarfTable, safety: ScarfSafety | undefined, worked: boolean, rows?: string): string {
  const { factors = [], unworked = [], ended = [] } = note, factor = safety?.factor ?? valueAt(table, "safety.factor"), has = factor !== null && factor > 1, out = outSaid(factors), onLoad = has && !!safety && worked && !rows;
  const within = factors.filter((f) => f.at.length && !counted(f)), now = factors.filter((f) => f.compared === "now"), inLoad = within.filter((f) => f.at.some((path) => /^applied/.test(path)));
  const places = (f: FactorSaid) => f.already ? `in ${f.already === "load" ? "the load" : "a strength"} already, by your answer` : `in ${listed(f.at.map((path) => (/^applied/.test(path) ? "the load" : comparedName(path, table).replace(/^(?!the )/, "the "))))}`;
  const told = factors.find((f) => counted(f) && f.quote), named = [...(onLoad ? [`${told ? factorsNamed([{ ...told, value: factor }]) : shown(factor!)}, on the load`] : []), ...within.map((f) => `${factorsNamed([f])}, ${places(f)}`)];
  const load = [...(onLoad ? [factor!] : []), ...inLoad.map((f) => f.value)], comes = load.length > 1 || named.length > 1 && load.includes(null) ? load.includes(null) ? ["One on the load has no number, so what they come to is not known."] : [`On the load they come to ${shown(load.reduce<number>((all, v) => all * v!, 1))}.`]
    : named.length > 1 || !onLoad && !rows && !inLoad.length ? [load.length ? `On the load that is ${shown(load[0]!)}: one in a strength lowers that strength alone.` : "None is on the load."] : [];
  return [...(ended.length ? [`Stated for the scarf before this one, and not carried over: ${factorsNamed(ended)}.`] : []), ...(rows ? [rows] : []),
    ...(named.length ? [`${COUNTS[named.length] ?? `${named.length} factors`} of safety ${named.length > 1 ? "are" : "is"} counted: ${named.join("; ")}.`, ...comes] : []),
    ...(onLoad ? [`The loads that parts give out at, and the bond's stress, are without ${named.length > 1 ? "the one on the load" : "it"}.`] : has && !rows ? [`The factor of safety of ${shown(factor)} is not counted: that needs the load the repair carries, and so the adhesive's shear strength.`]
      : named.length || rows ? [] : out.length || now.length ? ["No factor of safety is counted here."] : [FACTOR]),
    ...(now.length && !rows ? [`Compared, and not in this load: ${factorsNamed(now)}.`] : []), ...out, ...unworkedSaid(unworked, factors), ...(named.length || rows || has || out.length || now.length ? [CHECK] : [])].join(" ");
}
/** What this method was held against and how it came out (ADR-0243 amendment 3): the limits of its use, said wherever a load or a length is. */
const COMPARED_WITH = "This method was compared with only two published scarf repairs, a thin and a thick one from one report, both cut right across and tested hot and wet. The load worked was above the tested load every time, by enough to matter";
export const UPPER = `Treat the load as an upper estimate, and do not use it as the load the repair may carry. ${COMPARED_WITH}.`;
/** The same of a length: a load read too high makes the length it needs too short. */
export const LEAST = `Treat this length as the least it needs, and do not build to it. ${COMPARED_WITH}, so a length worked from it can be too short.`;
export const FIRST = "What gives out first is not proven either: in both tests it was the bond or plies coming apart, where this method had named a ply.";
export const HOT_WET = "An adhesive's values from dry tests at room temperature read too high for hot, wet service.";
/** Beside every answer and comparison, whatever the message says: the reading can miss a wording, so this limit is stated and not silent. */
export const STANDING = "A strength your message lowers, or a factor of safety in it, counts only where this answer names it, so check the values it used.";
/** The same of a value read for the wrong part or direction, which the word checks and the list shown before the first load can both miss: where to look, and what it does to the number. */
export const SIDES = "Check each value under Values: one read for the wrong part, such as the patch's strength for the skin's, or for the wrong direction, such as a compression strength for a tension one, can make the load read too high, or the length too short.";
/** The engine's own lines of the same two cautions, which every reader of its report gets: `trust` says them here, first and in full. */
const IN_TRUST = /^a factor of safety: |^the factor of safety of |^the load against more than two published scarf repairs/;
/** The engine's whole list of what was not checked, but for what every answer has said already. */
export const notChecked = (report: ScarfReport): string[] => report.not_checked.filter((line) => !IN_TRUST.test(line));
const LEFT_WORDS: [RegExp, string][] = [[/^plies that part from each other$/, "plies coming apart"], [/^the plies' shear through their own thickness/, "the plies' shear through their own thickness, which can lower the load the bond fails at by several percent"], [/^moisture and heat in service/, "moisture and heat, beyond the values you state"], [/^cover plies$/, "cover plies"]];
/** What was not checked, of the engine's list: what this scarf's own values leave out, then what the method always does. */
function leftOut(left: string[], table: ScarfTable): string[] {
  const always = LEFT_WORDS.filter(([is]) => left.some((line) => is.test(line))).map(([, words]) => words);
  const here = left.filter((line) => /not stated|^stress in the bond from curing|though it is stated|yielding in the cure|bending of a repair|^buckling$/.test(line)).map((line) => line.replace(", though it is stated: that load is needed for it", ", which needs that load"));
  return [...here, ...always];
}
/** What was checked and what was not, said beside every load and length and not folded under it. The rest of the list is under Assumptions. */
export function cautions(report: ScarfReport, table: ScarfTable): string[] {
  const own = (["laminate", "patch"] as const).filter((side) => report.adherends[side]);
  const checked = report.strength ? [report.bond?.failure === null ? "the bond up to its elastic limit" : "the bond in shear", ...own.map((side) => (report.adherends[side]!.plied ? `every ply of ${sideName(table, side)}` : `the strength of ${sideName(table, side)}`))] : [];
  return [...(checked.length ? [`Checked: ${listed(checked)}.`] : []), `Not checked: ${leftOut(report.not_checked, table).join("; ")}.`];
}

/** Where along the scarf, from the patch's thin edge on the top face. */
export function placeWords(x: number, report: ScarfReport, table: ScarfTable): string {
  const length = report.shape.length ?? 0;
  return x <= 0.005 * length ? "at the patch's thin edge" : report.shape.full && x >= 0.995 * length ? "at the foot of the slope" : `${shown(x, 3)} ${unitsOf(table).length} from the patch's thin edge`;
}
/** The adhesive's shear strength is not stated, so no load the repair carries is worked, by the engine's own line. */
const NOT_WORKED = /^the load the repair carries: .* not stated$/;
const noBond = (report: ScarfReport): boolean => report.not_checked.some((line) => NOT_WORKED.test(line));
const NO_STRENGTH: ScarfSaid = { lead: "A strength needs the adhesive's shear strength", second: "State it, and the strengths of the laminate and the patch.", rest: [] };
function strengthSaid(report: ScarfReport, table: ScarfTable, note: FactorNote): ScarfSaid {
  const { strength: s, load, bond } = report, unit = unitsOf(table).load;
  if (!s) return noBond(report) || load === null ? { ...NO_STRENGTH, rest: cautions(report, table) } : lengthSaid(report, table, note);
  if (report.shape.found && report.load !== null) return lengthSaid(report, table, note);
  const words = reachWords(table, s.first, s, s.also), carries = `${shown(s.load)} ${unit}`, own = load === null ? "" : `${shown(load)} ${unit}`, factored = report.safety && s.allows !== undefined ? report.safety : null;
  const lead = load === null && factored ? `By hand calculation,${withFactor(factored)}, it carries up to ${shown(s.allows!)} ${unit} in ${report.direction}, an upper estimate`
    : load === null ? `By hand calculation it carries up to ${carries} in ${report.direction}, an upper estimate, before ${words}`
    : factored ? factoredLead(report, s, factored, table, note)
    : s.holds === false ? `It does not carry your ${own}: at ${carries} ${words}`
    : unsure(note) ? `The load worked is ${carries}, an upper estimate${s.holds ? "" : ", and not every strength is stated"}`
    : s.holds ? `What is checked carries your ${own}, but the load worked, ${carries}, is an upper estimate`
    : `Your ${own} is below the ${carries} at which ${words}, but not every strength is stated`;
  const second = [...(factored ? [`Without the factor, ${words} at ${carries}.`] : load !== null && (s.holds || s.holds === null && unsure(note)) ? [`At ${carries} ${words}.`] : []), ...(s.of_undamaged === null ? [] : [`That is ${percent(s.of_undamaged)} of what ${sideName(table, "laminate")} carries undamaged, by the same check.`])];
  return {
    lead: cap(lead), second: second.join(" ") || null,
    rest: [...(unsure(note) ? [] : factored ? marginLine(s) : s.reserve !== null && s.holds !== false ? [`The load worked is ${shown(s.reserve, 3)} times yours. Do not count that as a margin.`] : []),
      ...(bond && s.first !== "bond" ? [bond.failure === null ? `The bond reaches its elastic limit at ${shown(bond.elastic_limit)} ${unit}${bond.safety ? `, which allows ${shown(bond.safety.limit.allows)} with the factor` : ""}.` : `The bond by itself fails at ${shown(bond.failure)} ${unit}${bond.safety?.failure ? `, which allows ${shown(bond.safety.failure.allows)} with the factor` : ""}.`] : []),
      ...fibreLines(report, table), ...cautions(report, table)],
  };
}
/** The answer to a load stated with a factor of safety on it: by `kept`, never by `holds`, which is without the factor. */
function factoredLead(report: ScarfReport, s: ScarfStrength, safety: ScarfSafety, table: ScarfTable, note: FactorNote): string {
  const unit = unitsOf(table).load, own = `${shown(report.load!)} ${unit}`, allows = `${shown(s.allows!)} ${unit}`, factor = `the factor of safety of ${shown(safety.factor)}`;
  return s.holds === false ? `It does not carry your ${own}, even without ${factor}: with it the most is ${allows}`
    : s.kept === false ? `It does not keep ${factor} at your ${own}: with it the most is ${allows}`
    : s.kept && !unsure(note) ? `What is checked keeps ${factor} at your ${own}, but the most it allows, ${allows}, is an upper estimate`
    : s.kept || unsure(note) ? `With ${factor} the most is ${allows}, an upper estimate${s.kept ? "" : ", and not every strength is stated"}`
    : `With ${factor} your ${own} is below the most worked, ${allows}, but not every strength is stated`;
}
/** The margin with the factor in it. Where a strength is not stated it is of what was checked alone, so none is given. */
const marginLine = (s: ScarfStrength): string[] => (s.margin === undefined || s.kept === null ? [] : [`The margin of safety, with the factor in it, is ${marginWords(s.margin)}.${s.kept ? " It comes from an upper estimate, so do not rely on it." : ""}`]);
/** The load that breaks fibres, nearer to where a test ends than a first crack between them, where it stands above the first failure. */
function fibreLines(report: ScarfReport, table: ScarfTable): string[] {
  const least = (["laminate", "patch"] as const).flatMap((side) => { const at = report.adherends[side]?.plied ? report.adherends[side]?.fibres : null; return at ? [{ side, load: at.load }] : []; }).sort((a, b) => a.load - b.load)[0];
  return least && report.strength && least.load > report.strength.load * 1.001 ? [`Fibres first break at ${shown(least.load)} ${unitsOf(table).load}, in ${sideName(table, least.side)}.`] : [];
}

const LONGER_WEAKER = /^A longer scarf is not always a stronger one here/m;
/** The length stated beside the one the load needs. A longer one can still carry less (ADR-0243), so it is said to do where the strength says so. */
function yoursSaid(report: ScarfReport, whole: ScarfLength, table: ScarfTable): string[] {
  const { shape, strength: s } = report, { length: unit, load } = unitsOf(table);
  if (shape.found || shape.length === null) return [];
  const longer = shape.length >= whole.length * (1 - 1e-6), yours = `Yours is ${shown(shape.length)} ${unit} long`;
  if (longer && s?.kept === false) return [`${yours}, which is longer, but${withFactor(report.safety)} the most is less: ${shown(s.allows!)} ${load}.`];
  return [!longer ? `${yours}, which is too short.` : s?.holds === false ? `${yours}, which is longer, but it carries less: ${shown(s.load)} ${load}.` : `${yours}, which is longer than that, but this does not show it is enough.`];
}
function lengthSaid(report: ScarfReport, table: ScarfTable, note: FactorNote): ScarfSaid {
  const { lengths, load, undamaged, safety } = report, unit = unitsOf(table), of = (l: ScarfLength) => `${shown(l.length)} ${unit.length} (${slopeWords(l.slope)})`;
  const past = lengths.adherend && !lengths.adherend.any ? [`From ${of(lengths.adherend)} up, the laminate or the patch gives out before the bond, so more length adds little${LONGER_WEAKER.test(report.assumptions.join("\n")) ? " and can even lower the load: work any other length again" : ""}.`] : [];
  if (load === null) return { lead: "The length depends on the load", second: `State the load it has to carry, in ${unit.load}.`, rest: [...past, ...cautions(report, table)] };
  const own = `${shown(load)} ${unit.load}${withFactor(safety)}`, bond = lengths.failure ?? lengths.elastic, whole = lengths.whole, needs = safety?.needs ?? load;
  const elastic = lengths.elastic && lengths.failure && !lengths.elastic.any && !close(lengths.elastic.length, whole?.length ?? lengths.failure.length) ? [`To keep the bond elastic it takes ${of(lengths.elastic)}.`] : [];
  if (!whole) {
    const taken = undamaged.first !== null && undamaged.first <= needs;
    if (!bond && !taken && noBond(report)) return { ...NO_STRENGTH, rest: cautions(report, table) };
    return { lead: taken ? `No scarf length carries ${own}: ${sideName(table, "laminate")} itself gives out at ${shown(undamaged.first!)} ${unit.load}${safety ? `, and that takes ${shown(needs)}` : ""}` : `No length looked at carries ${own} with everything under its strength`,
      second: bond ? unsure(note) ? `By this calculation the bond alone needs ${of(bond)}.` : `The bond alone would carry it over ${of(bond)}.` : null, rest: [...elastic, ...cautions(report, table)] };
  }
  const differ = bond && !close(bond.length, whole.length);
  return {
    lead: whole.any && unsure(note) ? `By hand calculation the load worked is above ${own} even at the steepest scarf looked at, ${slopeWords(whole.slope)}, but it is an upper estimate`
      : whole.any ? `By hand calculation even the steepest scarf looked at, ${slopeWords(whole.slope)}, carries ${own}, but the load worked is an upper estimate` : `By hand calculation ${own} needs a scarf at least ${shown(whole.length)} ${unit.length} long, ${slopeWords(whole.slope)}`,
    second: differ ? unsure(note) ? `The bond alone needs only ${of(bond)}.` : `The bond alone needs only ${of(bond)}. By this calculation the longer scarf also keeps the laminate and the patch under their strength.` : "The bond decides it.",
    rest: [safety ? `This is the shortest that works on paper for ${shown(needs)} ${unit.load}, your load times the factor, with nothing in hand beyond it.` : "This is the shortest that works on paper, with nothing in hand, so a real repair needs a margin.", ...elastic, ...past,
      ...yoursSaid(report, whole, table), ...cautions(report, table)],
  };
}

function bondSaid(report: ScarfReport, table: ScarfTable): ScarfSaid {
  const { along, bond, load, pull_across } = report, unit = unitsOf(table);
  if (!along) return { ...NO_STRENGTH, rest: cautions(report, table) };
  const beyond = load !== null && along.load < load * (1 - 1e-6), where = placeWords(along.peak.x, report, table), s = report.strength;
  const most = Math.max(...along.shear_stress.map(Math.abs)), flat = along.shear_stress.every((v) => Math.abs(v) > most * (1 - 1e-6)); // where it has yielded from end to end, the strain says where it is worst
  return {
    lead: flat && bond?.failure ? `The bond is at its strength, ${shown(along.peak.shear_stress)} ${unit.stress}, along the whole scarf` : `The bond's shear stress peaks at ${shown(along.peak.shear_stress)} ${unit.stress}, ${where}`,
    second: `That is at ${shown(along.load)} ${unit.load}${load === null ? ", the most the bond takes" : beyond ? `, the most the bond takes: it fails before your ${shown(load)}` : ""}${report.safety && load !== null && !beyond ? ", your load without the factor of safety" : ""}.`,
    rest: [...(s && s.first !== "bond" && s.load < along.load * (1 - 1e-3) ? [`The repair gives out before that: at ${shown(s.load)} ${unit.load} ${reachWords(table, s.first, s, s.also)}.`] : []),
      ...(flat ? [`Its shear strain is largest ${where}: ${shown(along.peak.shear_strain, 3)}.`] : []),
      ...(bond && !(bond.failure !== null && close(bond.failure, bond.elastic_limit) && close(along.load, bond.failure)) ? [bond.yielded_by_cure ? "The cure alone takes the bond past its elastic limit." : `The bond stays elastic up to ${shown(bond.elastic_limit)} ${unit.load}.`] : []),
      ...(pull_across === null ? [] : [`The pull across the bond averages ${shown(pull_across, 3)} ${unit.stress}. It is not checked.`]), ...cautions(report, table)],
  };
}

function pliesSaid(report: ScarfReport, table: ScarfTable): ScarfSaid {
  const unit = unitsOf(table), sides = (["laminate", "patch"] as const).filter((side) => report.adherends[side]);
  if (!report.strength || !sides.length) return { lead: "That needs the strengths of the laminate and the patch", second: "State the ply's strengths, or each part's strength along the load.", rest: cautions(report, table) };
  const reached = sides.flatMap((side) => { const first = report.adherends[side]!.first; return first ? [{ side, ...first }] : []; }).sort((a, b) => a.load - b.load);
  const under = sides.filter((side) => !report.adherends[side]!.first).map((side) => `${cap(sideName(table, side))} stays under its strength until the bond fails.`);
  if (!reached.length) return { lead: "The bond fails before any ply does", second: `It fails at ${shown(report.strength.load)} ${unit.load}.`, rest: cautions(report, table) };
  const at = (r: (typeof reached)[number]) => `${r.ply === null ? "That is" : `It is ply ${r.ply}, counted from the bottom,`} ${placeWords(r.x, report, table)}.`, one = reached[0];
  return { lead: cap(`${reachWords(table, one.side, one)} first, at ${shown(one.load)} ${unit.load}`), second: at(one),
    rest: [...reached.slice(1).map((r) => `In ${sideName(table, r.side)}: ${reachWords(table, r.side, r)} at ${shown(r.load)} ${unit.load}. ${at(r)}`), ...under, ...fibreLines(report, table), ...cautions(report, table)] };
}

/** How far to trust the number, right under it and before anything else: what was done about a factor of safety, then, wherever a load is worked, how it
 * compared with tests, as a length where a length is what leads. */
function trust(report: ScarfReport, table: ScarfTable, asks: ScarfAsks = "outside", note: FactorNote = {}): string[] {
  const { lengths: { whole }, load, shape } = report, length = load !== null && !!whole && !whole.any && (asks === "length" || shape.found && (asks === "strength" || asks === "whole"));
  return [...openWords(note), factorLine(note, table, report.safety, !noBond(report)), ...(report.strength ? [length ? LEAST : UPPER, FIRST, HOT_WET] : []), STANDING, SIDES];
}
/** The words of an answer: what was asked, first and large. */
export function scarfSaid(asks: ScarfAsks, report: ScarfReport, table: ScarfTable, note: FactorNote = {}): ScarfSaid {
  const said = saidOf(asks, report, table, note);
  return asks === "outside" ? said : { ...said, lead: without(said.lead, note), rest: [...trust(report, table, asks, note), ...said.rest] };
}
function saidOf(asks: ScarfAsks, report: ScarfReport, table: ScarfTable, note: FactorNote): ScarfSaid {
  switch (asks) {
    case "length": return lengthSaid(report, table, note);
    case "bond": return bondSaid(report, table);
    case "plies": return pliesSaid(report, table);
    case "outside": return { lead: "What this assumes and leaves out", second: null, rest: [...trust(report, table, "outside", note), ...report.assumptions.filter((line) => !/^The factor of safety of .* is on the load alone/.test(line)), ...notChecked(report).map((line) => `Not checked: ${line}.`), "A scarf cut steeper in places than its average is not covered."] };
    case "strength": case "whole": return report.strength || !report.along ? strengthSaid(report, table, note) : bondSaid(report, table);
  }
}
/** What each question asks for, answered in turn: two that lead with the same words are one, and a line is said once. */
export function scarfAnswers(asked: readonly ScarfAsks[], report: ScarfReport, table: ScarfTable, note: FactorNote = {}): ScarfSaid[] {
  const out: ScarfSaid[] = [], told = new Set<string>();
  for (const said of asked.map((a) => scarfSaid(a, report, table, note))) if (!out.some((s) => s.lead === said.lead)) out.push(said);
  return out.map((s) => ({ ...s, rest: s.rest.filter((line) => !told.has(line) && !!told.add(line)) }));
}

export type LoadBar = { words: string; load: number; strong: boolean };
/** The load at which each thing checked gives out, the lowest first. */
export function loadBars(report: ScarfReport, table: ScarfTable): LoadBar[] {
  const out: LoadBar[] = [], add = (words: string, load: number | null | undefined) => { if (typeof load === "number") out.push({ words, load, strong: false }); };
  for (const side of ["laminate", "patch"] as const) {
    const own = report.adherends[side];
    add(`${cap(sideName(table, side))}: ${own?.plied ? "first ply" : "strength"}`, own?.first?.load);
    if (own?.plied) add(`${cap(sideName(table, side))}: fibres break`, own.fibres?.load);
  }
  add("The bond: elastic limit", report.bond?.elastic_limit);
  if (report.bond?.failure && !close(report.bond.failure, report.bond.elastic_limit)) add("The bond: fails", report.bond.failure);
  return out.sort((a, b) => a.load - b.load).map((bar) => ({ ...bar, strong: !!report.strength && Math.abs(bar.load - report.strength.load) <= 1e-3 * bar.load }));
}
/** The graph an answer leads with: the shear along the bond, or the load each thing gives out at. */
export function scarfGraph(asks: ScarfAsks, report: ScarfReport): "bond" | "loads" | null {
  if (asks === "outside") return null;
  if (asks === "bond" || !report.strength) return report.along ? "bond" : null;
  return "loads";
}

/** What the calculation is, in the small line under the answer. */
export const scarfMethod = (report: ScarfReport | null, direction: ScarfReport["direction"] | null | undefined = report?.direction): string => ["Hand calculation", "bond in shear along the slope", ...(report?.adherends.laminate?.plied ? ["each ply checked"] : []), direction ? `static load in ${direction}` : "static load"].join(" · ");

const PLY_ROWS: [string, string, keyof Units | "none"][] = [["layup", "layup, bottom ply first", "none"], ["library", "library material", "none"], ["ply_thickness", "ply thickness", "length"], ["E1", "E1", "modulus"], ["E2", "E2", "modulus"], ["G12", "G12", "modulus"], ["nu12", "ν12", "none"],
  ["F1t", "strength along the fibres, tension", "stress"], ["F1c", "strength along the fibres, compression", "stress"], ["F2t", "strength across the fibres, tension", "stress"], ["F2c", "strength across the fibres, compression", "stress"], ["F6", "shear strength", "stress"],
  ["thickness", "thickness", "length"], ["modulus", "modulus", "modulus"], ["tension_strength", "strength in tension", "stress"], ["compression_strength", "strength in compression", "stress"], ["thermal_expansion", "thermal expansion", "alpha"], ["alpha1", "expansion along the fibres", "alpha"], ["alpha2", "expansion across the fibres", "alpha"]];
const VALUE_ROWS: [string, string, string, keyof Units | "none" | "deg"][] = [["scarf", "slope", "Slope, length over depth", "none"], ["scarf", "angle", "Scarf angle", "deg"], ["scarf", "length", "Scarf length", "length"], ["scarf", "length_per_ply", "Scarf length for each ply", "length"], ["scarf", "depth", "Depth of the cut", "length"], ["scarf", "plies_removed", "Plies removed", "none"],
  ["damage", "length", "Damage along the load", "length"], ["adhesive", "name", "Adhesive", "none"], ["adhesive", "library", "Adhesive: library material", "none"], ["adhesive", "thickness", "Adhesive: thickness", "length"], ["adhesive", "shear_modulus", "Adhesive: shear modulus", "stress"], ["adhesive", "shear_strength", "Adhesive: shear strength", "stress"], ["adhesive", "plastic_strain", "Adhesive: shear strain past its elastic limit", "none"],
  ["temperature", "cure", "Cure temperature", "temperature"], ["temperature", "service", "Temperature in use", "temperature"], ["temperature", "change", "Temperature change since the cure", "temperature"], ["applied", "load", "Load", "load"], ["applied", "stress", "Load as a stress", "stress"], ["applied", "direction", "Direction", "none"], ["safety", "factor", "Factor of safety on the load", "none"]];
/** Every value stated, in words, then the scarf's own sizes as worked. */
export function scarfValues(table: ScarfTable, report: ScarfReport | null): { is: string; value: string }[] {
  const units: Record<string, string> = { ...unitsOf(table), none: "", deg: "°" }, out: { is: string; value: string }[] = [];
  const add = (is: string, value: unknown, unit: string) => { if (typeof value === "number") out.push({ is, value: withUnit(shown(value, 6), unit) }); else if (typeof value === "string") out.push({ is, value }); else if (Array.isArray(value)) out.push({ is, value: `[${value.join("/")}]` }); };
  for (const side of ["laminate", "patch"] as const) for (const [key, words, kind] of PLY_ROWS) {
    const before = out.length;
    add(`${cap(sideName(table, side))}: ${words}`, row(table, side)[key], units[kind]);
    if (out.length > before && report && (key === "tension_strength" || key === "compression_strength") && key !== `${report.direction}_strength`) out[before].value += `, not used in ${report.direction}`;
  }
  const patch = row(table, "patch"); // marked as the laminate, it is what was removed but for the values it lists
  if (patch.as_laminate || !Object.keys(patch).some((k) => k !== "name" && k !== "thickness")) out.push({ is: patch.as_laminate ? "The patch otherwise" : "The patch", value: "what was removed, put back" });
  for (const [of, key, words, kind] of VALUE_ROWS) { const value = row(table, of)[key]; add(words, of === "applied" && typeof value === "number" ? Math.abs(value) : value, units[kind]); } // a push is kept below zero with its direction beside it
  if (report?.shape.length) out.push({ is: "Scarf as worked", value: `${shown(report.shape.length)} ${units.length} over ${shown(report.shape.depth)} ${units.length}, ${slopeWords(report.shape.slope!)}, ${degrees(report.shape.angle!)}` });
  return out;
}

/** What the server shows of a new statement before it works a load (`confirm`, ADR-0243 amendment 8): which way it is loaded, the patch's values as they would be worked, the
 * laminate's where it is what was removed, and the scarf's own size, without a length that was searched for. */
export type ScarfShown = { direction: ScarfReport["direction"]; patch: Record<string, unknown>; shape: { thickness: number; patch_thickness: number; depth: number; length?: number | null; slope?: number | null; angle?: number | null } | null };
export type ScarfCheck = { table: CompareView["table"]; rest: { is: string; value: string }[]; follows: string | null; called: string | null };
export const CONFIRM = "Are these the values you mean? Nothing is worked with them until you say yes.";
export const CONFIRM_HOW = "If a value is wrong, or is on the wrong side, say which one and what it should be.";
export const CONFIRM_YES = "Yes, use these values";
const NONE = "not stated";
const NO_MATERIAL = /^(?:(?:the|a|an|our|my|new|old|original|repair|parent|damaged)\s+)*(?:laminates?|skins?|patch(?:es)?|plugs?|parent|panels?|plates?|sheets?|adherends?|repairs?|substrates?|scarf|part)$/i;
/** What each side is called, in one plain line under the values, wherever the two are not called the same: a message that gives its values by material, "Ti: 2.5 mm", can have the names on the wrong
 * sides with every value beside its own name, and no reading of the message tells for sure (VR-1119). Nothing is asked back for it: the engineer's one yes covers it. */
function sidesCalled(table: ScarfTable): string | null {
  const called = (["laminate", "patch"] as const).map((side) => ({ side, name: String(row(table, side).name ?? "").trim() })).filter((s) => s.name && !NO_MATERIAL.test(s.name));
  if (!called.length || called.length === 2 && called[0].name.toLowerCase() === called[1].name.toLowerCase()) return null;
  return `The ${called.map((s) => `${s.side} is “${s.name}”`).join(" and the ")}. Check that ${called.length === 2 ? "these are not the other way round" : "this is the right side"}.`;
}
/** Every value a new statement would be worked with, the laminate's beside the patch's, for the engineer's one yes. Written from the plan's own table and never from the message, so an
 * exchanged value stands here whatever the words were. `compared`: the inputs the plan goes through values of. `stated`: the plan's own values, for the working a value came from,
 * "400 MPa, from 500 MPa × 80%": a lowering counted twice, or on the wrong strength, is seen there and not in the result alone. */
export function scarfCheck(table: ScarfTable, seen: ScarfShown, compared: readonly { path: string; values: readonly { value: unknown; unit?: string | null }[] }[] = [], stated: readonly { path?: string; worked?: string }[] = []): ScarfCheck {
  const unit = unitsOf(table), laminate = row(table, "laminate"), own = row(table, "patch"), follows = !ownSide(own);
  const write = (value: unknown, of: string): string => (typeof value === "number" ? withUnit(shown(value, 6).replace(/\.?0+(?= ×)/, ""), of) : Array.isArray(value) ? `[${value.join("/")}]` : typeof value === "string" ? value : NONE);
  const from = (...paths: string[]): string => { const worked = stated.find((e) => e.worked && paths.includes(e.path ?? ""))?.worked; return worked ? `, from ${worked.replace(/ = [^=]*$/, "")}` : ""; };
  const rows: { cells: string[]; own: boolean }[] = seen.shape ? [{ own: false, cells: ["Thickness", write(seen.shape.thickness, unit.length), write(seen.shape.patch_thickness, unit.length)] }] : [];
  for (const [key, words, kind] of PLY_ROWS) {
    if (key === "thickness" && seen.shape || laminate[key] === undefined && seen.patch[key] === undefined) continue;
    const of = kind === "none" ? "" : unit[kind], unused = (key === "tension_strength" || key === "compression_strength") && key !== `${seen.direction}_strength`;
    rows.push({ own: false, cells: [`${key === "nu12" ? words : cap(words)}${unused ? `, not used in ${seen.direction}` : ""}`, `${write(laminate[key], of)}${from(`laminate.${key}`, `both.${key}`)}`, key === "thickness" && seen.patch[key] === undefined ? "as what was removed" : `${write(seen.patch[key], of)}${!follows && own[key] === undefined && seen.patch[key] !== undefined ? ", as the laminate" : ""}${from(`patch.${key}`, `both.${key}`)}`] });
  }
  const units: Record<string, string> = { ...unit, none: "", deg: "°" }, rest: { is: string; value: string }[] = [];
  for (const [of, key, words, kind] of VALUE_ROWS) {
    const value = row(table, of)[key];
    if (value !== undefined && !(of === "applied" && key === "direction")) rest.push({ is: words, value: write(of === "applied" && typeof value === "number" ? Math.abs(value) : value, units[kind]) + from(`${of}.${key}`) });
  }
  const applied = row(table, "applied"), way = applied.direction !== undefined || typeof applied.load === "number" || typeof applied.stress === "number";
  rest.push({ is: "Loaded in", value: way ? seen.direction : `${seen.direction}, unless you say the other way` });
  if (seen.shape?.length && seen.shape.slope && seen.shape.angle) rest.push({ is: "Scarf as worked", value: `${shown(seen.shape.length)} ${unit.length} over ${shown(seen.shape.depth)} ${unit.length}, ${slopeWords(seen.shape.slope)}, ${degrees(seen.shape.angle)}` });
  for (const { path, values } of compared) rest.push({ is: `Compared: ${comparedName(path, table)}`, value: listed(values.map((v) => write(v.value, v.unit ? unitText(v.unit) : ""))) });
  return { table: { caption: "The values of the laminate and of the patch", head: ["", cap(sideName(table, "laminate")), cap(sideName(table, "patch"))], rows }, rest,
    follows: follows ? "The patch is what was removed, put back, so it has the laminate's values." : null, called: sidesCalled(table) };
}
const AGREED = /^\s*(?:(?:yes|ok(?:ay)?)[\s,]+)?(?:(?:(?:that|this|it|all)\s+)?looks? (?:good|right|correct)(?: to me)?|go ahead|(?:i )?confirm(?:ed)?|all (?:good|right|correct))[\s.,!]*$/i;
/** What the engineer's next message is to the values shown: the yes, a bare no, or words that say what is wrong. */
export const confirmSaid = (message: string): "yes" | "no" | "words" => (YES.test(message) || AGREED.test(message) || message.trim().replace(/[.!]$/, "") === CONFIRM_YES ? "yes" : /^\W*(?:no|nope|not? (?:quite|right|correct)|wrong|(?:that|this|it)(?:['’]?s|\s+is)\s+(?:not (?:right|correct)|wrong))\W*$/i.test(message) ? "no" : "words");

/** What an answer was worked with, beside it and never folded (ADR-0243 amendment 7): which side each thickness is of, and which side and which way each strength is for. A value the
 * plan put on another side than the message names, or a strength in compression taken as one in tension, shows in no other place. Written from the scarf that was worked and never from the
 * message, so it holds however the message was worded. `compared`: the input an answer goes through values of. `alone`: whether no other card beside it lists the values. */
export function scarfUsed(table: ScarfTable, report: ScarfReport | null, compared: string | null = null, alone = true): ValuesUsed {
  const values = alone ? scarfValues(table, report) : [];
  return { taken: null, from: [], solved: compared ? comparedTaken(compared, table) : report ? workedWith(table, report) : undefined, values, ...(compared ? { before: true, of: "scarf" } : {}) };
}
const PLIED = ["layup", "library", "F1t", "F1c", "F2t", "F2c", "F6"], ownSide = (patch: Record<string, unknown>): boolean => Object.keys(patch).some((k) => k !== "name" && k !== "thickness" && k !== "as_laminate");
function workedWith(table: ScarfTable, report: ScarfReport): string {
  const unit = unitsOf(table), way = report.direction, laminate = row(table, "laminate"), patch = row(table, "patch"), glue = row(table, "adhesive");
  const plied = (of: Record<string, unknown>) => PLIED.some((k) => of[k] !== undefined);
  const strength = (of: Record<string, unknown>): string => {
    if (plied(of)) return "its plies' own strengths";
    const value = of[`${way}_strength`];
    return typeof value === "number" ? `${withUnit(shown(value, 6), unit.stress)} in ${way}` : `no strength in ${way} stated`;
  };
  // the patch as the engine works it: its own values, over the laminate's where it is what was removed
  const follows = !ownSide(patch) || patch.as_laminate === true, whose = !follows || patch[`${way}_strength`] !== undefined || plied(patch) ? patch : laminate;
  const side = (name: string, thick: number, of: Record<string, unknown>) => `${name}, ${withUnit(shown(thick, 6), unit.length)} thick, ${strength(of)}`;
  const bond = [...(typeof glue.thickness === "number" ? [`${withUnit(shown(glue.thickness, 6), unit.length)} thick`] : []), typeof glue.shear_strength === "number" ? `${withUnit(shown(glue.shear_strength, 6), unit.stress)} in shear` : glue.library ? "the library's strength in shear" : "no strength in shear stated"];
  return `Worked with: ${side(sideName(table, "laminate"), report.shape.thickness, laminate)}; ${side(sideName(table, "patch"), report.shape.patch_thickness, whose)}; the adhesive, ${bond.join(", ")}.`;
}
/** Of a comparison: what the values compared are, and whether the other side goes with them. */
function comparedTaken(path: string, table: ScarfTable): string {
  const [of, key] = path.split("."), patch = row(table, "patch"), said = `Each value compared is taken as the ${comparedName(path, table).replace(/^(?:the )/, "")}`;
  if (of !== "laminate" || ownSide(patch) && (patch.as_laminate !== true || patch[key] !== undefined) || patch[key] !== undefined) return `${said}.`;
  const stays = Array.isArray(table.both) && table.both.includes(key), held = row(table, "laminate")[key], unit = unitsOf(table), kind = PLY_ROWS.find(([k]) => k === key)?.[2] ?? "none";
  return !stays ? `${said}, and the patch, put back as it, goes with it.` : `${said}. The patch keeps ${typeof held === "number" ? withUnit(shown(held, 6), kind === "none" ? "" : unit[kind]) : "its own"}.`;
}

/** The lengths worked out, a row each. */
export function lengthsTable(report: ScarfReport, table: ScarfTable): CompareView["table"] | null {
  const unit = unitsOf(table).length, words: [keyof ScarfReport["lengths"], string][] = [["failure", "The bond carries the load"], ["elastic", "The bond stays elastic at the load"], ["whole", "Everything stays under its strength at the load"], ["adherend", "The laminate or the patch gives out before the bond"], ["fibres", "Fibres break before the bond fails"]];
  const rows = words.flatMap(([key, is]) => { const l = report.lengths[key]; return l ? [{ own: key === "whole", cells: [is, l.any ? `under ${shown(l.length)}` : shown(l.length), slopeWords(l.slope), degrees(l.angle)] }] : []; });
  return rows.length ? { caption: `The shortest scarf for each, by this calculation${report.safety && report.load !== null ? `, the load taken${withFactor(report.safety)}` : ""}`, head: ["From this length up", `Length (${unit})`, "Slope", "Angle"], rows } : null;
}

const COMPARED: Record<string, string> = { "scarf.slope": "slope", "scarf.length": "scarf length", "scarf.angle": "scarf angle", "scarf.length_per_ply": "length for each ply", "scarf.depth": "depth", "scarf.plies_removed": "plies removed", "damage.length": "damage length",
  "adhesive.thickness": "bond line's thickness", "adhesive.shear_modulus": "adhesive's shear modulus", "adhesive.shear_strength": "adhesive's shear strength", "adhesive.plastic_strain": "adhesive's plastic strain", "applied.load": "load", "applied.stress": "load as a stress",
  "temperature.change": "temperature change", "temperature.cure": "cure temperature", "temperature.service": "temperature in use", "safety.factor": "factor of safety" };
export function comparedName(path: string, table: ScarfTable): string {
  const [of, key] = path.split("."), side = of === "both" ? "the laminate and the patch" : of === "laminate" || of === "patch" ? sideName(table, of) : null;
  return COMPARED[path] ?? (side ? `${PLY_ROWS.find(([k]) => k === key)?.[1] ?? key.replace(/_/g, " ")} of ${side}` : key.replace(/_/g, " "));
}
/** What the values compared leave out or change: said once where it is so at every value, else with the values it is so at. What the answer beside them has said is not said again. */
function comparedCautions(rows: ScarfComparedRow[], at: (r: ScarfComparedRow) => string, report: ScarfReport | null, table: ScarfTable): string[] {
  const left = rows.map((r) => leftOut(r.not_checked ?? [], table)), told = report ? leftOut(report.not_checked, table) : [];
  const where = (of: ScarfComparedRow[]) => (of.length === rows.length ? "" : ` (at ${listed(of.map(at))})`);
  const lines = [...new Set(left.flat())].map((line) => ({ line, of: rows.filter((_, k) => left[k].includes(line)) })).filter(({ line }) => !told.includes(line)).map(({ line, of }) => line + where(of));
  const proud = rows.filter((r) => r.assumptions?.some((line) => /not flush\.$/.test(line)));
  return [...(proud.length ? [`The patch is not flush with the surface${proud.length === rows.length ? "" : ` at ${listed(proud.map(at))}`}.`] : []), ...(lines.length ? [`Not checked: ${lines.join("; ")}.`] : [])];
}
/** Several values of one input side by side: the length the load needs where it is searched for, else the load the scarf carries. */
export function scarfCompareView(compared: ScarfCompared, table: ScarfTable, report: ScarfReport | null = null, said: FactorNote = {}): CompareView | null {
  const note: FactorNote = { ...said, factors: besideCompared(said.factors ?? [], compared.path) }; // on every way here, a press under the comparison too
  const rows = (compared.rows ?? []).filter((r) => !r.refused);
  if (compared.refused || !rows.length) return null;
  const unit = unitsOf(table), name = comparedName(compared.path, table), of = compared.path === "scarf.slope" ? "to 1" : compared.path === "scarf.angle" ? "°" : compared.unit ? unitText(compared.unit) : "";
  const ways = [...new Set(rows.map((r) => r.direction))], way = ways.length === 1 ? ways[0] : null, loaded = /^applied\.(load|stress)$/.test(compared.path), size = (r: ScarfComparedRow) => (loaded ? Math.abs(Number(r.value)) : Number(r.value)); // a push is kept below zero
  const factors = compared.path === "safety.factor", safety = rows.find((r) => r.safety)?.safety, carries = (r: ScarfComparedRow) => r.strength!.allows ?? r.strength!.load;
  const at = (r: ScarfComparedRow): string => (factors ? `a factor of ${shown(Number(r.value))}` : typeof r.value === "number" && loaded ? `${withUnit(shown(Math.abs(r.value), 6), of)}${way === null && r.direction ? ` in ${r.direction}` : ""}` : typeof r.value === "number" ? withUnit(shown(r.value, 6), of).replace(" °", "°") : r.value), numeric = rows.every((r) => typeof r.value === "number") && (!loaded || way !== null);
  // a length searched for that is found at some values only: those with none are named, and the lengths of the others are set side by side
  const none = rows.every((r) => r.found && !r.not_checked?.some((line) => NOT_WORKED.test(line))) ? rows.filter((r) => !r.needed) : [], sought = none.length ? rows.filter((r) => r.needed) : rows;
  const lengths = sought.length > 0 && sought.every((r) => r.found && r.needed), loads = !none.length && rows.every((r) => r.strength), worked = lengths || loads || none.length > 0;
  const table_ = (own: ScarfComparedRow | null): CompareView["table"] => ({ caption: `The scarf at each ${name}`, head: [cap(name), `Length (${unit.length})`, ...(compared.path === "scarf.slope" ? [] : ["Slope"]), safety ? `Carries up to,${factors ? " with the factor" : withFactor(safety)} (${unit.load})` : `Carries up to (${unit.load})`, ...(safety ? [`Gives out at (${unit.load})`] : []), "First to give out"],
    rows: (compared.rows ?? []).map((r) => ({ own: r === own, cells: r.refused ? [String(r.value), r.refused, ...(compared.path === "scarf.slope" ? [] : [""]), "", "", ...(safety ? [""] : [])]
      : [factors ? shown(Number(r.value)) : compared.path === "scarf.slope" ? at(r).replace(/ /g, "\u00a0") : at(r), r.length ? shown(r.length) : "–", ...(compared.path === "scarf.slope" ? [] : [r.slope ? slopeWords(r.slope) : "–"]), r.strength ? shown(carries(r)) : "–", ...(safety ? [r.strength ? shown(r.strength.load) : "–"] : []), r.strength ? cap(reachWords(table, r.strength.first, r.strength, r.strength.also)) : "–"] })) });
  // a factor of 1 has no `kept`: its row is without a factor, so `holds` says it
  const short = safety && !none.length ? rows.filter((r) => r.strength?.kept === false || r.strength?.holds === false) : [], load = safety?.load ?? report?.load ?? null;
  // a stress over a laminate whose thickness is compared is another load in each row, so no one number is "your load"
  const each = row(table, "applied").stress !== undefined && /^(?:laminate|both)\.(?:thickness|layup|ply_thickness|library|dataset)$/.test(compared.path), stated = each || rows.some((r) => r.safety?.load !== undefined && r.safety.load !== load) ? null : load;
  const yours = loaded || stated === null ? "your load" : `your ${shown(Math.abs(stated))} ${unit.load}`, either = (r: ScarfComparedRow[]) => r.map(at).join(" or ");
  const notCarried = none.length === rows.length ? `No scarf length looked at carries ${yours}${factors ? "" : withFactor(safety)} with any of them.`
    : `No scarf length looked at carries ${loaded ? either(none) : yours}${factors ? "" : withFactor(safety)}${loaded ? "" : ` ${factors ? "with" : "at"} ${either(none)}`}.`;
  const rest = [...openWords(note), ...(none.length ? [notCarried] : []), factorLine(note, table, safety, worked, factors && worked ? `The factors of safety compared are counted on the load, one to a row: ${listed(rows.filter((r) => !r.refused).map((r) => shown(Number(r.value))))}.${Number(row(table, "safety").factor) > 1 ? ` None is on top of the ${shown(Number(row(table, "safety").factor))} this scarf has.` : ""}` : undefined),
    ...(short.length ? [`${factors ? `${cap(yours)} is not carried with` : "The factor is not kept at your load with"} ${short.length === rows.length ? "any of them" : listed(short.map(at))}.`] : []), ...(worked ? [loads && !lengths ? UPPER : LEAST, FIRST, HOT_WET] : []), STANDING, SIDES, ...(!report && worked ? ["Checked: the bond in shear, and every strength stated."] : []), ...comparedCautions(rows, at, report, table)];
  if (!lengths && none.length) return { lead: without(notCarried.slice(0, -1), note), second: null, rest: rest.filter((line) => line !== notCarried), method: scarfMethod(report, way), graph: null, table: table_(null) };
  if (!lengths && !loads) return { lead: without(`The scarf at ${listed(rows.map(at))}`, note), second: "No load it carries can be worked without the adhesive's shear strength.", rest, method: scarfMethod(report, way), graph: null, table: table_(null) };
  const is = (r: ScarfComparedRow) => (lengths ? r.needed!.length : carries(r)), isUnit = lengths ? unit.length : unit.load;
  const best = sought.reduce((b, r) => ((lengths ? is(r) < is(b) : is(r) > is(b)) ? r : b)), least = sought.reduce((b, r) => ((lengths ? is(r) > is(b) : is(r) < is(b)) ? r : b));
  const flat = sought.length > 1 && close(is(best), is(least)), sorted = numeric ? [...sought].sort((a, b) => size(a) - size(b)) : rows;
  return {
    lead: without(flat ? `The ${name} changes little here: about ${withUnit(shown(is(best)), isUnit)} at every value${none.length ? " that has a length" : ""}${factors ? "" : withFactor(safety)}` : lengths && sought.length === 1 ? `Only ${at(best)} has a length ${unsure(note) ? "for" : "that carries"} ${loaded ? "it" : yours}${factors ? "" : withFactor(safety)}: ${withUnit(shown(is(best)), isUnit)}` : lengths ? `${cap(at(best))} needs the shortest scarf${factors ? "" : withFactor(safety)}: ${withUnit(shown(is(best)), isUnit)}` : `By hand calculation${factors || !safety ? "" : `,${withFactor(safety)},`} ${at(best)} ${factors ? "allows" : "carries"} the most${way ? ` in ${way}` : ""}: ${withUnit(shown(is(best)), isUnit)}`, note),
    second: flat || sought.length < 2 ? null : `${lengths ? "The longest" : "The least"} is ${withUnit(shown(is(least)), isUnit)}, at ${at(least)}.`,
    rest, method: scarfMethod(report, way),
    graph: numeric && sought.length > 2 && !flat ? { title: lengths ? "Length it needs" : safety ? "Load it carries with the factor" : "Load it carries", note: isUnit, unit: isUnit, across: withUnit(name, of && of !== "to 1" ? `(${of})` : ""), limit: null, marks: [{ x: size(best), y: is(best), text: shown(is(best)), under: true }],
      series: [{ name: cap(name), color: "#3987e5", points: sorted.map((r) => ({ x: size(r), y: is(r) })) }], bounds: sorted.map((r) => ({ x: size(r), label: shown(size(r), 6) })), alt: `${lengths ? "The length the load needs" : "The load it carries"} against the ${name}` } : null,
    table: table_(flat ? null : best),
  };
}

export const SCARF_START = ["Say the layup and its ply values, the slope or the length, the adhesive's thickness, shear modulus and strength, and the load if you have one.",
  "You get the load it carries by hand calculation, as an upper estimate, what gives out first, or the length a load needs. A value you leave out is asked for, never filled in.",
  "Give strengths at the temperature and moisture it will see. It does not check patch plies coming apart or cover plies, so test a repair before you rely on it."];
export const SCARF_EXAMPLES: { title: string; say: string }[] = [
  { title: "What a repair carries", say: "A [45/0/-45/90]2s skin is repaired with a flush scarf of 25 to 1, the same plies put back. Each ply is 0.13 mm: E1 150 GPa, E2 9.2 GPa, G12 4.8 GPa, nu12 0.31, strengths 2300, 1400, 62, 240 and 88 MPa. The film is 0.2 mm thick, G 700 MPa, 34 MPa in shear, with 30 % plastic strain. What load does it carry in tension, and what fails first?" },
  { title: "The length a load needs", say: "How long must a scarf in a 4 mm laminate be to carry 900 N/mm? It has a modulus of 60 GPa and a strength of 500 MPa along the load. The adhesive is 0.2 mm thick, G 700 MPa, 34 MPa in shear, with 30 % plastic strain." },
  { title: "Two different materials", say: "A 3 mm titanium plate, 114 GPa and 900 MPa, meets a 3 mm carbon plate, 60 GPa and 600 MPa, in a 1:20 scarf joint. The adhesive is 0.2 mm thick, G 800 MPa, 35 MPa in shear and brittle. Where does the bond's stress peak?" },
];

/** What a conversation is called in the list of earlier ones. */
export function scarfTitle(table: ScarfTable, report: ScarfReport | null): string {
  const what = !row(table, "patch").as_laminate && Object.keys(row(table, "patch")).some((k) => k === "modulus" || k === "layup") && !row(table, "damage").length && report?.shape.full !== false ? "Scarf" : "Scarf repair";
  return report?.shape.slope ? `${what}, ${slopeWords(report.shape.slope)}` : what;
}
/** What can be asked next of an answer that stands, answered from the engine's report the page holds. */
export function scarfNext(report: ScarfReport, asked: readonly ScarfAsks[]): { asks: ScarfAsks; say: string }[] {
  const all: { asks: ScarfAsks; say: string; when: boolean }[] = [
    { asks: "strength", say: "What load does it carry?", when: !!report.strength && !report.shape.found && !asked.includes("whole") },
    { asks: "bond", say: "Where does the bond's stress peak?", when: !!report.along },
    { asks: "plies", say: "Which ply gives out first?", when: !!report.strength && !!(report.adherends.laminate?.plied || report.adherends.patch?.plied) },
    { asks: "length", say: "How long does the scarf have to be?", when: report.load !== null && !!report.strength },
    { asks: "outside", say: "What is not checked?", when: true },
  ];
  return all.filter((q) => q.when && !asked.includes(q.asks)).slice(0, 3).map(({ asks, say }) => ({ asks, say }));
}
/** A question of why or of what a word means, which our own pages answer; one with a number in it, or of what this answer leaves out, is about this scarf. */
export const asksWhy = (message: string): boolean => !/\d/.test(message) && /^\s*(?:why\b|explain\b|what (?:is|does|are) (?:a |an |the )?(?:scarf(?: (?:ratio|angle|repair|joint|slope))?|taper ratio|feather edge|cover pl(?:y|ies)|plastic strain|bond ?line|flush (?:scarf|repair))\b[^,]*\??\s*$)/i.test(message);

// only spaces and marks that end a sentence may stand about it: "yes?" and "yes ✗" are no yes
const YES = /^\s*(?:yes|yep|yeah|yup|right|correct|exactly|ok(?:ay)?|sure|(?:that|this|it)(?:['’]?s|\s+is)\s+(?:right|correct|it|so))(?:[\s,]+(?:please|thanks|thank you|(?:that|this|it)(?:['’]?s|\s+is)\s+(?:right|correct|it|so)|(?:that|this)\s+is|it\s+is))?[\s.,!]*$/i;
const A_LOAD = "(?:(?:the|a|my|our|an)\\s+)?(?:applied\\s+|running\\s+|line\\s+)?loads?", AN_ENERGY = "(?:(?:the|a|its|an)\\s+)?(?:fracture\\s+energ(?:y|ies)|energ(?:y|ies)|(?:fracture\\s+)?toughness(?:es)?|G_?I{1,3}c?|energy\\s+release\\s+rates?)";
const EITHER = new RegExp(`^\\s*(?:(?:it|that|this)(?:['’]s|\\s+is|\\s+was)\\s+|(?:they|those|these)(?:['’]re|\\s+are)\\s+|i\\s+mean(?:t)?\\s+)?(?:(${A_LOAD})|${AN_ENERGY})(?=\\s*(?:[.,;!]|$|please\\b|thanks\\b))[\\s.,;!]*`, "i");
/** The answer to "Is 0.4 N/mm the load, or a fracture energy?" said of its figure, since the planner reads the answer after the message and not the question (amendment 11); null for any other question or answer. */
function loadOrEnergy(question: string, message: string): string | null {
  const asked = /^(?:Is|Are) (\S.*?) the loads?, or (?:a fracture energy|fracture energies)\?$/.exec(question.trim()), said = asked && EITHER.exec(message);
  if (!asked || !said) return null;
  const many = question.startsWith("Are"), rest = message.slice(said[0].length).trim();
  return `${asked[1]} ${many ? "are" : "is"} ${said[1] ? (many ? "loads" : "the load") : many ? "fracture energies" : "a fracture energy"}.${rest ? ` ${rest}` : ""}`;
}
/** A "yes" to "Is this right: ...?" as the values it says yes to, and an answer that only counts, "the second", as the one of the two things the question offered that it means: the planner reads the message with the answer after it and not the question
 * (ADR-0243 amendment 7). Any other answer is as written. */
export function picked(question: string, message: string): string {
  const either = loadOrEnergy(question, message);
  if (either) return either;
  const asked = /^Is this right: (.+)\? If not, please say which is which\.$/.exec(question.trim());
  if (asked) return YES.test(message) ? `${cap(asked[1])}.` : message;
  const two = /^(?:Is|Are) .+? ((?:the|for)\b.+), or (.+)\?$/.exec(question.trim()), which = /^\W*(?:(?:it['’]?s|it is|i mean|use|take)\s+)?(?:the\s+)?(?:(first|former|1st|1)|(second|latter|last|2nd|2))(?:\s+(?:one|option|of (?:them|the two)))?\W*$/i.exec(message);
  return two && which ? `${cap(which[1] ? two[1] : two[2])}.` : message;
}
