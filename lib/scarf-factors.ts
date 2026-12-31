/** The record of every factor of safety a scarf's conversation states, and whether each is in the load (ADR-0243 amendment 6). The API lists what one message
 * states and where the plan counted it; this file keeps the list over the conversation. Nothing here works out from a number whether a factor was counted: one
 * leaves the load when the value it is in is stated anew or is another, and leaves the record only at the engineer's word or with a scarf stated anew. Pure. */
import { allOf, keptLeft, LEAVES_OUT, leftOpen, numbersOf, quoted, scarfEmpty, valueAt, type LeftOut, type ScarfTable } from "./scarf";
import { shown } from "./repair";
import type { UnreadPart } from "./studio-api";

/** One factor of safety a message states. `at`: the scarf's values it is in, by path, none where it is in none; `is`: what those were when it was put there. */
export type FactorSaid = { n: number; quote: string; /** null where the words give no one number */ value: number | null; at: string[]; is: number[];
  /** compared in the answer just given, where each has its own row; in every later one it is a factor stated and not counted */ compared?: "now" | "before";
  /** the engineer's own answer, by a button: the load, or a strength, has it in it already. `on`: every value of that kind the scarf had when it was given (`valuesOf`). It stands only by `standsOn`, and `withMessage` ends it where a message may be about it */ already?: Kind; on?: string;
  /** beside a comparison alone (`besideCompared`): in the scarf's own value, and not in those compared */ apart?: true;
  /** no factor of its own: words that may ask for the one before it more than once, "1.5 each for heat and for the fitting" */ repeats?: true };
/** A message with no answer: refused, lost on the way, not read, or asked about and the question still open. A factor of safety in it is in no load, whatever its words are. */
export type Unworked = { n: number; text: string };
/** What a conversation has stated: the factors of safety read in it, the numbers left out, and the messages that gave no answer. `next` numbers the factors and the
 * messages, so that Undo knows which a message brought. */
export type ScarfRecord = { factors: FactorSaid[]; left: LeftOut[]; unworked: Unworked[]; next: number };
export const EMPTY_RECORD: ScarfRecord = { factors: [], left: [], unworked: [], next: 1 };
type Steps = readonly { tool: string; change?: unknown }[];

/** What the engineer may say has a factor in it already. */
export type Kind = "load" | "strengths";
const paths = (of: string, keys: string): string[] => keys.split(" ").map((key) => `${of}.${key}`);
/** Which of the scarf's values are the load and which are the strengths, a side's by `side`: the engine's own list (tests/fixtures/scarf-kinds.json is written from it, and both are held to it). A ply material,
 * its data set and a material's name bring strengths with them. A value in no list may be either, so a new one the page has not been told of ends an answer and never outlives it. */
export const KINDS: Readonly<Record<Kind | "neither", readonly string[]>> = {
  load: paths("applied", "load stress force width direction"),
  strengths: [...paths("side", "tension_strength compression_strength F1t F1c F2t F2c F6 library dataset name"), ...paths("adhesive", "shear_strength name")],
  neither: ["units", ...paths("side", "layup ply_thickness E1 E2 G12 nu12 alpha1 alpha2 thickness modulus thermal_expansion"), ...paths("scarf", "slope angle length length_per_ply depth plies_removed find"), "damage.length",
    ...paths("adhesive", "shear_modulus thickness plastic_strain"), ...paths("temperature", "cure service change"), ...paths("check", "criterion f12_star"), "safety.factor"],
};
const SIDES = ["laminate", "patch", "both"], byKind = (path: string): string => { const [of, key] = path.split("."); return SIDES.includes(of) ? `side.${key}` : path; };
export const isKind = (path: string, kind: Kind): boolean => { const of = byKind(path); return KINDS[kind].includes(of) || !(["load", "strengths", "neither"] as const).some((k) => KINDS[k].includes(of)); };
/** Every value of the scarf of this kind with its path, a material's name as much as a number. */
const ofKind = (table: ScarfTable, kind: Kind): [string, unknown][] => Object.entries(table).flatMap(([of, row]) => (row && typeof row === "object" && !Array.isArray(row) ? Object.entries(row).map(([key, value]): [string, unknown] => [`${of}.${key}`, value]) : []))
  .filter(([path]) => !path.endsWith(".as_laminate") && isKind(path, kind)).sort(([a], [b]) => (a < b ? -1 : 1));
const valuesOf = (table: ScarfTable, kind: Kind): string => JSON.stringify(ofKind(table, kind));
/** The one rule of the engineer's answer (`already`): it is about the values it was given on, so it stands beside those alone. It ends with any of them another, taken off or joined by one more, and with
 * any value of that kind stated anew (`anew`, by path), described or compared, whatever its number is. Every way the page goes from one answer to the next asks this: a message, a comparison, Undo and a reload. */
const standsOn = (f: FactorSaid, table: ScarfTable, anew: readonly string[] = []): boolean => !!f.already && f.on === valuesOf(table, f.already) && !anew.some((path) => isKind(path, f.already!));
/** Whether stating this path is stating the value `at`: said of both sides it is each one's, and a patch follows the laminate. */
const sameValue = (path: string, at: string): boolean => { const [of, key] = at.split("."); return path === at || (of === "laminate" || of === "patch") && (path === `both.${key}` || of === "patch" && path === `laminate.${key}`); };

export const COUNTED = "safety.factor";
export const counted = (f: FactorSaid): boolean => f.at.includes(COUNTED);
/** Stated, and in no value and no comparison of this answer. */
export const isOut = (f: FactorSaid): boolean => !f.at.length && f.compared !== "now";
/** The record as the answer after this one finds it: what was compared is now a factor stated and not counted. */
export const later = (record: ScarfRecord): ScarfRecord => ({ ...record, factors: record.factors.map((f) => (f.compared === "now" ? { ...f, compared: "before" } : f)) });

const saidIn = (unread: readonly UnreadPart[]): UnreadPart[] => unread.filter((p) => p.reason === "factor_stated" || p.reason === "no_factor");
/** The factors a message states, each with the values of the table it is in; with no table, for a message that is not worked, each is in none. */
function added(record: ScarfRecord, unread: readonly UnreadPart[], table: ScarfTable | null): FactorSaid[] {
  return saidIn(unread).map(({ quote, factor }, k) => {
    const is = (table && factor?.at ? factor.at : []).map((path) => valueAt(table!, path)), held = is.length > 0 && is.every((v) => v !== null);
    const at = held ? factor!.at : [];
    return { n: record.next + k, quote, value: at.includes(COUNTED) ? valueAt(table!, COUNTED) : factor?.value ?? null, at, is: held ? is as number[] : [], ...(factor?.compared && !at.length ? { compared: "now" as const } : {}), ...(factor?.repeats ? { repeats: true as const } : {}) };
  });
}
/** A factor the table has and no entry is for: it gets one, so the record never disagrees with what the load is worked with. */
function withTable(record: ScarfRecord, table: ScarfTable): ScarfRecord {
  const factor = valueAt(table, COUNTED);
  return factor === null || factor <= 1 || record.factors.some(counted) ? record
    : { ...record, factors: [...record.factors, { n: record.next, quote: "", value: factor, at: [COUNTED], is: [factor] }], next: record.next + 1 };
}
/** From the moment a message is sent it is on the record as one that gave no answer, so none that is refused or lost can be forgotten. Only an answer takes it off
 * (`answered`), or the engineer. */
export function withMessage(record: ScarfRecord, text: string): ScarfRecord {
  const factors = text === allCount(record) ? record.factors : record.factors.map((f) => (f.already && !leavesAlone(text, f) ? opened(f) : f));
  return { ...record, factors, unworked: [...record.unworked, { n: record.next, text }], next: record.next + 1 };
}
/** The factor in nothing: stated, not counted, and asked about. */
const opened = (f: FactorSaid): FactorSaid => ({ n: f.n, quote: f.quote, value: f.value, at: [], is: [], ...(f.repeats ? { repeats: true as const } : {}) });
const words = (list: string): ReadonlySet<string> => new Set(list.split(" "));
const ASKED = words("and so now then what whats what's is are the a an largest biggest highest greatest maximum most least shortest smallest load loads it this repair scarf joint patch that can will would does do must carry hold take withstand how much many long length slope be need needs needed for to of at which part gives give out goes fails fail first why where bond plies ply laminate adhesive stress angle mm cm m in inch inches");
const GIVEN = words("make set change use try compare slopes lengths thicknesses or and now then the a an to of is at for slope scarf patch laminate plate adhesive film thick thickness modulus shear elastic plastic strain length width plies ply layers deg degrees c f mm cm m in inch inches mpa gpa pa ksi psi msi one");
const IN_IT = /(?<!\d\s*)\bin\s+(?:(?:the|a|an)\s+)?(?:loads?|it|this|that|which)\b(?!\s+(?:repair|scarf|joint|patch|laminate|bond)\b)|(?<!\d\s*)\bin\s*\?/i, A_STRESS = /[a-z\d]\s*(?:mpa|gpa|pa|ksi|psi|msi)\b/i;
const NAMED = /\b(?:slopes?|lengths?|thick(?:ness(?:es)?)?|modulus|strain|angles?|plies|layers|to 1)\b|\d\s*:\s*1\b|\b1\s*:\s*\d|\d\s*(?:(?:mm|cm|m|in|inch|inches|deg|degrees)\b|°)/i, ELSE = { load: /\bstrengths?\b/i, strengths: /\bloads?\b/i };
/** Whether what a number is of is said, and is not what the answer was given on: "And 1100?" and "Use 90 MPa." may be another load or strength. */
const isOther = (part: string, held: Kind): boolean => (A_STRESS.test(part) ? /\bmodulus\b/i.test(part) || held === "load" && ELSE.load.test(part) : NAMED.test(part) || ELSE[held].test(part));
const OF_STRENGTHS = words("strength strengths tension tensile compression compressive"), OF_LOADS = words("load loads n kn lb lbf"), POLITE = words("ok okay thanks thank you yes please good great fine");
/** Whether a message leaves the engineer's answer on a factor as it was: each sentence is a plain question, another value or a thank you, in these words and no others, and none has the
 * factor's number. A question what is "in the load", and a number not said to be of something else (`isOther`), may be about it too. Whatever else is said, "that was wrong", "it is the limit load", may be about it, so it is asked again: a word not in the lists costs one press, and is never silent. */
export function leavesAlone(text: string, f: FactorSaid): boolean {
  return f.value !== null && !numbersOf(text).includes(f.value) && text.split(/(?<=[.?!])\s+|\n|;/).filter((part) => part.trim()).every((part) => {
    const said = part.toLowerCase().replace(/’/g, "'").match(/[a-z]+(?:'[a-z]+)?|[^\sa-z\d.,:/?!°()-]/g) ?? [], all = (...lists: ReadonlySet<string>[]) => said.every((w) => lists.some((list) => list.has(w)));
    const other = !f.already || !/\d/.test(part) || isOther(part, f.already);
    if (/^\s*(?:(?:and|so|now|then)\s+)*(?:what|how|which|why|where|will|can)\b/i.test(part)) return all(ASKED) && !IN_IT.test(part) && other;
    return /\d/.test(part) ? other && all(GIVEN, f.already === "load" ? OF_STRENGTHS : OF_LOADS) : all(POLITE);
  });
}
const sameWords = (a: string, b: string): boolean => a.trim().toLowerCase() === b.trim().toLowerCase();
/** The record without the messages an answer worked, by number: its own and those of the question it completed, and one of the same words sent before. */
export function answered(record: ScarfRecord, these: readonly number[]): ScarfRecord {
  const texts = record.unworked.filter((m) => these.includes(m.n)).map((m) => m.text);
  return { ...record, unworked: record.unworked.filter((m) => !texts.some((text) => sameWords(text, m.text))) };
}
const bare = (text: string): string => text.trim().toLowerCase().replace(/[\s.!]+$/, "");
/** The messages but for those whose words are, whole, those of a factor named as not counted: it is not said twice. */
const notNamed = (unworked: readonly Unworked[], factors: readonly FactorSaid[]): Unworked[] => unworked.filter((m) => !factors.some((f) => isOut(f) && !f.repeats && bare(f.quote) === bare(m.text)));
const A_NUMBER_WORD = /\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|hundred|thousand|half|third|quarter|twice|double[ds]?|triple[ds]?)\b/i;
/** Whether each number of the message is one of the factors not counted that were read in it, so that the one factor they are given as has them all. */
function readWhole(m: Unworked, factors: readonly FactorSaid[]): boolean {
  const from = factors.filter((f) => !f.at.length && f.quote && m.text.includes(f.quote)).map((f) => f.value), numbers = numbersOf(m.text);
  return numbers.length > 0 && !A_NUMBER_WORD.test(m.text) && numbers.every((n) => { const k = from.indexOf(n); if (k >= 0) from.splice(k, 1); return k >= 0; });
}
const NUMBER_WORDS = /\d|[¼½¾⅓⅔⅛⅜⅝⅞²³]|\b(?:two|three|four|five|six|seven|eight|nine|ten|twelve|fifteen|twenty|hundred|thousand|half|halve[ds]?|third|quarter|twice|double[ds]?|triple[ds]?|thrice|squared|cubed|again|another|\w+fold)\b/i;
const FACTOR_WORDS = /\b(?:factors?|factored|safety|margins?|reserve|FOS|FS|SF)\b/i;
/** Whether an answer beside this message gives no yes: it has a number, or words of a factor that are not a question why. Every such message is named whatever this says. */
export const mayCount = ({ text }: Unworked): boolean => NUMBER_WORDS.test(text) || FACTOR_WORDS.test(text) && !/^\s*why\b/i.test(text);
/** A question why that only asks: our own pages answer it whole. Any other stays on the record, "Why not a factor of safety of two on top of it? Please use it." */
export const onlyAsks = (text: string): boolean => !NUMBER_WORDS.test(text) && !FACTOR_WORDS.test(text) && !/\b(?:not|please|use|add|apply|take|put|make|count|include|multiply|raise|lower|reduce|increase)\b|n['’]t\b/i.test(text);
/** After a message that gave no answer: refused, asked about and then dropped, or lost on the way. Nothing it states is in any value. */
export function withUnworked(record: ScarfRecord, unread: readonly UnreadPart[]): ScarfRecord {
  const before = later(record), now = added(before, unread, null).map(({ compared: _, ...f }): FactorSaid => f);
  return now.length ? { ...before, factors: [...before.factors, ...now], next: before.next + now.length } : before;
}
/** After a message that came to nothing else than a fracture energy, which no value takes: its figure is named as not used, and the message is not one more that was not worked (amendment 11). `sent`: the
 * messages it is made of. Null where it holds any other number, or words of a factor. */
export function onlyAnEnergy(record: ScarfRecord, text: string, unread: readonly UnreadPart[], sent: readonly number[]): ScarfRecord | null {
  const energies = unread.filter((p) => p.reason === "fracture_energy"), rest = energies.reduce((left, p) => left.split(p.quote).join(" "), text);
  if (!energies.length || /\?/.test(rest) || NUMBER_WORDS.test(rest) || FACTOR_WORDS.test(text)) return null;
  const now = answered(record, sent);
  return { ...now, left: [...now.left.filter((l) => !energies.some((p) => p.quote === l.quote)), ...energies.map(({ quote }): LeftOut => ({ quote, energy: true }))] };
}
/** After a message that was worked: `table` is the scarf as it is now, `held` as it was. `ended`: what was stated for the scarf before a new one, said once.
 * `joined`: whether the message is the one offered that states all of them as one factor, and that factor. `takesOff`: the message says no more than to take the factor
 * off (`TAKES_OFF`), which is the engineer's word on the one that was counted. */
export function afterAnswer(record: ScarfRecord, unread: readonly UnreadPart[], steps: Steps, table: ScarfTable, held: ScarfTable, joined?: number | null, takesOff = false): { record: ScarfRecord; ended: FactorSaid[] } {
  const changes = steps.filter((s) => s.tool === "describe").map((s) => s.change as { whole?: unknown; stated?: { path?: unknown }[] } | null | undefined);
  const stated = changes.flatMap((c) => (c?.stated ?? []).map((e) => String(e.path))), compared = steps.filter((s) => s.tool === "compare").map((s) => String((s.change as { path?: unknown } | null | undefined)?.path)), anew = !scarfEmpty(held) && changes.some((c) => c?.whole === true);
  const past = later(record), now = added(past, unread, table), takes = now.some(counted);
  const stays = (f: FactorSaid): boolean => f.at.every((path, k) => { const is = valueAt(table, path); return is !== null && Math.abs(is - f.is[k]) <= 1e-4 * Math.max(is, f.is[k]) && !stated.some((one) => sameValue(one, path)) && !(takes && path === COUNTED); });
  const before = past.factors.map((f): FactorSaid => (!f.at.length || (f.already ? standsOn(f, table, [...stated, ...compared]) : stays(f)) ? f : opened(f)));
  const all = !!joined && takes && Math.abs((valueAt(table, COUNTED) ?? 0) / joined - 1) < 1e-5; // the one factor it was asked to be
  const off = takesOff && !((valueAt(table, COUNTED) ?? 1) > 1) ? past.factors.filter(counted).map((f) => f.n) : [];
  const kept = anew ? [] : all ? before.filter((f, k) => f.at.length || past.factors[k].already) : before.filter((f) => !off.includes(f.n) && !(f.repeats && off.includes(f.n - 1)));
  const unworked = anew ? [] : all ? record.unworked.filter((m) => !readWhole(m, past.factors)) : record.unworked;
  return { record: withTable({ factors: [...kept, ...now], left: leftOpen(unread, steps, record.left, table), unworked, next: past.next + now.length }, table),
    ended: anew ? [...past.factors, ...notNamed(record.unworked, past.factors).filter(mayCount).map(({ n, text }): FactorSaid => ({ n, quote: text, value: null, at: [], is: [] }))] : [] };
}
/** A whole message that only takes the factor of safety off. */
export const TAKES_OFF = /^\s*(?:please\s+)?(?:(?:take|leave)\s+(?:the|that|this|our)\s+(?:safety\s+factor|factor(?:\s+of\s+safety)?)\s+(?:off|away|out)|(?:remove|drop|take\s+off|leave\s+out)\s+(?:the|that|this|our)\s+(?:safety\s+factor|factor(?:\s+of\s+safety)?))(?:,?\s+please)?[\s.!]*$/i;
/** After Undo: the record as it was before the answer (`was`, without the message undone), with what was stated since that is in no value and every message still not worked. `gone`: what the change had counted.
 * Undo gives values back (`table`), never an answer: whether a factor is in the load already is as the engineer has it now, and only beside the values that was said of. */
export function afterUndo(record: ScarfRecord, was: ScarfRecord, table: ScarfTable): { record: ScarfRecord; gone: FactorSaid[] } {
  const all = later(record).factors, since = all.filter((f) => f.n >= was.next);
  const back = later(was).factors.map((f): FactorSaid => { if (f.at.length && !f.already) return f; const now = all.find((g) => g.n === f.n); return now && standsOn(now, table) ? now : f.already ? opened(f) : f; });
  return { record: { factors: [...back, ...since.filter((f) => !f.at.length || f.already).map((f) => (f.already ? opened(f) : f))], left: [...was.left, ...record.left.filter((p) => !was.left.some((q) => q.quote === p.quote))],
    unworked: [...(was.unworked ?? []), ...record.unworked.filter((m) => !was.unworked?.some((w) => w.n === m.n))].sort((a, b) => a.n - b.n), next: record.next }, gone: since.filter((f) => f.at.length && !f.already && f.quote) };
}
/** The factors as a comparison of `path` has them: one in a value of the scarf that is compared, worked in or by the engineer's answer, is in the scarf's own and in none of those compared. */
export function besideCompared(factors: readonly FactorSaid[], path: string): FactorSaid[] {
  const [of] = path.split("."), side = SIDES.includes(of);
  const within = (at: string): boolean => sameValue(path, at) || isKind(path, "load") && isKind(at, "load") || side && isKind(path, "strengths") && isKind(at, "strengths") && sameValue(`${of}.x`, `${at.split(".")[0]}.x`);
  return factors.map((f) => (path !== COUNTED && (f.already ? isKind(path, f.already) : f.at.some(within)) ? { ...opened(f), apart: true } : f));
}

/** The factor all of them make together, where each has a number and none was only compared; null where none is left out. */
export function together(record: ScarfRecord): number | null {
  const these = record.factors.filter((f) => counted(f) || !f.at.length);
  return these.some((f) => !f.at.length) && these.every((f) => f.value !== null && !f.compared) ? Number(these.reduce((all, f) => all * f.value!, 1).toPrecision(6)) : null;
}
/** All of them as one factor, in the words of its button, sent and read like any message. */
export const allCount = (record: ScarfRecord): string | null => { const all = together(record); return all === null ? null : `Use a factor of safety of ${all}${record.factors.filter((f) => counted(f) || !f.at.length).length > 1 ? " for all of them" : ""}`; };

/** One thing that waits for the engineer: a factor not counted, or words that may ask for one again; a number left out; a message not worked. */
export type Waits = { factor: FactorSaid } | { left: LeftOut } | { message: Unworked };
export const waiting = (record: ScarfRecord): Waits[] => [...record.left.map((left) => ({ left })), ...record.factors.filter(isOut).map((factor) => ({ factor })), ...notNamed(record.unworked, record.factors).map((message) => ({ message }))];
const holds = (w: Waits, said: readonly number[]): boolean => allOf(said, "left" in w ? numbersOf(w.left.quote) : "message" in w ? numbersOf(w.message.text) : w.factor.value !== null ? [w.factor.value] : numbersOf(w.factor.quote));
/** What a whole message such as "leave it out" or "leave out the 0.8" takes off: the one thing that waits, or the one with that number. "which" where more than one may be meant, where a message
 * holds more than the number named, or where it is a factor of safety: "it is in the load already" and "I do not want it" are two answers, and those words can be either, so its buttons settle it. Null where nothing waits for such words. */
export function takenOff(message: string, record: ScarfRecord): Waits | "which" | null {
  if (!LEAVES_OUT.test(message)) return null;
  const said = numbersOf(message), these = waiting(record).filter((w) => holds(w, said)), [one] = these;
  if (!one) return null;
  const more = said.length > 0 && "message" in one && (A_NUMBER_WORD.test(one.message.text) || !allOf(numbersOf(one.message.text), said));
  return these.length > 1 || more || "factor" in one && !one.factor.repeats ? "which" : one;
}
/** The record without this one thing. A message whose words are, whole, the factor's own goes with it: it is not named beside it. */
export function without(record: ScarfRecord, w: Waits): ScarfRecord {
  const now = later(record);
  if ("left" in w) return { ...now, left: record.left.filter((p) => p !== w.left) };
  if ("message" in w) return { ...now, unworked: record.unworked.filter((m) => m.n !== w.message.n) };
  return { ...now, factors: now.factors.filter((f) => f.n !== w.factor.n), unworked: sameLeft(record, w.factor) };
}
const sameLeft = (record: ScarfRecord, f: FactorSaid): Unworked[] => record.unworked.filter((m) => f.repeats || bare(m.text) !== bare(f.quote) || record.factors.some((g) => g.n !== f.n && isOut(g) && bare(g.quote) === bare(f.quote)));
/** The values of the scarf the engineer may say a factor is in: the load or stress stated, and every strength, a library ply's among them. */
export const inWhat = (table: ScarfTable, of: Kind): string[] => ofKind(table, of).filter(([path, value]) => typeof value === "number" || path.endsWith(".library")).map(([path]) => path);
/** The engineer's answer that the load, or a strength, has this factor in it already, held on the values that stand now. */
export function isIn(record: ScarfRecord, f: FactorSaid, of: Kind, table: ScarfTable): ScarfRecord {
  const now = later(record), at = inWhat(table, of);
  return !at.length ? now : { ...now, factors: now.factors.map((g) => (g.n === f.n ? { n: g.n, quote: g.quote, value: g.value, at, is: [], already: of, on: valuesOf(table, of) } : g)), unworked: sameLeft(record, f) };
}
export const isNotIn = (record: ScarfRecord, f: FactorSaid): ScarfRecord => ({ ...later(record), factors: later(record).factors.map((g) => (g.n === f.n ? opened(g) : g)) });

/** A line of its own for each thing that waits and each answer that is held, with its buttons: `does` is what a press makes of the record and says. */
export type Settle = { key: string; words: string; presses: { label: string; record: ScarfRecord; says: string }[] };
export function settles(record: ScarfRecord, table: ScarfTable): Settle[] {
  const out = (w: Waits) => ({ label: "Leave it out", record: without(record, w), says: takenOffSaid(w) });
  const held = record.factors.filter((f) => f.already).map((f): Settle => { const the = f.already === "load" ? "the load" : "a strength"; return { key: `in ${f.n}`, words: `${factorsNamed([f])}, in ${the} already, by your answer`, presses: [{ label: `It is not in ${the}`, record: isNotIn(record, f), says: `Not held as in ${the} any more: ${factorsNamed([f])}.` }] }; });
  return [...waiting(record).map((w, k): Settle => "left" in w ? { key: `left ${k} ${w.left.quote}`, words: quoted([w.left]), presses: [out(w)] } : "message" in w ? { key: `message ${w.message.n}`, words: `Not worked: ${messages([w.message])}`, presses: [out(w)] }
    : { key: `factor ${w.factor.n}`, words: factorsNamed([w.factor]), presses: [...(w.factor.repeats ? [] : (["load", "strengths"] as const).filter((of) => inWhat(table, of).length).map((of) => { const the = of === "load" ? "the load" : "a strength";
      return { label: `It is in ${the} already`, record: isIn(record, w.factor, of, table), says: `Held as in ${the} already, by your answer: ${factorsNamed([w.factor])}. When ${of === "load" ? "the load" : "a strength"} is stated anew or compared, this is asked again.` }; })), out(w)] }), ...held];
}

/** One factor in words, its number and the engineer's own words for it; where those have none, that is said. */
const named = (f: FactorSaid): string => (f.value === null ? f.quote ? `${quoted([f])}${NUMBER_WORDS.test(f.quote) ? "" : " (no number with it)"}` : "one in an earlier message" : `${shown(f.value)}${f.quote ? ` (${quoted([f])})` : ""}`);
export const factorsNamed = (these: readonly FactorSaid[]): string => these.map(named).join("; ");
const messages = (these: readonly Unworked[]): string => quoted(these.map((m) => ({ quote: m.text })));
export const takenOffSaid = (w: Waits): string => `Left out, as you said: ${"left" in w ? quoted([w.left]) : "message" in w ? `the message ${messages([w.message])}` : w.factor.repeats ? quoted([w.factor]) : `the factor of safety ${factorsNamed([w.factor])}`}.`;
/** Where "leave it out" may mean more than one thing: nothing goes, and each has its buttons. */
export const whichOut = (record: ScarfRecord): string[] => [`Nothing was left out yet: ${waiting(record).length > 1 ? "more than one thing waits, and each has its own buttons below" : "a factor of safety can be in the load already, or not wanted, and each is a button below"}.`];
/** The one question under what is not counted, whatever its words are: only the engineer can say that the load or a strength worked with has a factor in it already. Its answers are buttons (`settles`), never words that are read. */
const already = (many: boolean): string => `Is ${many ? "any of them" : "it"} already in the load or a strength this answer uses? Say so with the buttons below, or leave ${many ? "out what you do not want" : "it out if you do not want it"}.`;
/** What is stated and not counted, in one sentence, and what words may ask for a factor more than once, in another; none where there is no such. */
export function outSaid(factors: readonly FactorSaid[]): string[] {
  const apart = factors.filter((f) => f.apart), out = factors.filter((f) => isOut(f) && !f.repeats && !f.apart), many = out.length > 1, lower = "the load is lower, and a length longer";
  const again = factors.filter((f) => !f.apart).map((f) => ({ f, once: factors.some((g) => g.n === f.n - 1 && g.at.length > 0) })).filter(({ f }) => f.repeats && isOut(f));
  return [...(out.length ? [`Stated and not counted: ${factorsNamed(out)}. If ${many ? "they are" : "it is"} meant too, ${lower}. ${already(many)}`] : []),
    ...(apart.length ? [`In the scarf's own value and not in those compared, which are stated anew: ${factorsNamed(apart)}. If ${apart.length > 1 ? "they are" : "it is"} meant for them too, ${lower}.`] : []),
    ...[true, false].flatMap((once) => { const these = again.filter((a) => a.once === once).map((a) => a.f); return these.length ? [`${once ? "Counted once, but your words" : "Your words"} may ask for a factor of safety more than once: ${quoted(these)}. If they do, ${lower}: state the one factor they come to, or say "leave it out".`] : []; })];
}
/** The messages that gave no answer, in the engineer's words, under every answer until one works them or the engineer settles them. */
export function unworkedSaid(all: readonly Unworked[], factors: readonly FactorSaid[]): string[] {
  const these = notNamed(all, factors), it = these.length > 1 ? "them" : "it";
  return these.length ? [`Not worked: ${messages(these)}. A factor of safety in ${it} is not in this load: state it again, or say "leave it out".`] : [];
}

/** What a conversation was kept with, read back; an earlier page's word that a factor may be left out is one with no number. */
export function keptRecord(values: unknown, table: ScarfTable): ScarfRecord {
  const held = (values && typeof values === "object" ? values : {}) as { factors?: unknown; next?: unknown; uncounted?: unknown; unworked?: unknown }, is = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
  const factors = (Array.isArray(held.factors) ? held.factors : held.uncounted === true ? [{ quote: "" }] : []).filter((f): f is Partial<FactorSaid> => !!f && typeof f === "object").map((f, k): FactorSaid => {
    const own = { n: is(f.n) ? f.n : k + 1, quote: typeof f.quote === "string" ? f.quote : "", value: is(f.value) ? f.value : null, at: [], is: [], ...(f.repeats ? { repeats: true as const } : {}) };
    if (f.already) { const held = { ...own, already: f.already, on: f.on } as FactorSaid; return (f.already === "load" || f.already === "strengths") && standsOn(held, table) ? { ...held, at: inWhat(table, f.already) } : own; }
    const at = Array.isArray(f.at) && Array.isArray(f.is) && f.at.length === f.is.length && f.at.every((p, i) => { const v = typeof p === "string" ? valueAt(table, p) : null; return v !== null && is(f.is![i]) && Math.abs(v - f.is![i]) <= 1e-4 * Math.max(v, f.is![i]); }) ? f.at : [];
    return { ...own, at, is: at.length ? f.is! : [], ...(f.compared && !at.length ? { compared: "before" as const } : {}) };
  });
  const unworked = (Array.isArray(held.unworked) ? held.unworked : []).filter((m): m is Unworked => !!m && typeof m === "object" && is((m as Unworked).n) && typeof (m as Unworked).text === "string").map(({ n, text }) => ({ n, text }));
  return withTable({ factors, left: keptLeft(values), unworked, next: Math.max(is(held.next) ? held.next : 1, ...[...factors, ...unworked].map((e) => e.n + 1)) }, table);
}
