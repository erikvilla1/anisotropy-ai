/** The record of every factor of safety a scarf's conversation states, and whether each is in the load (ADR-0243 amendment 6). The API lists what one message
 * states and where the plan counted it; this file keeps the list over the conversation. Nothing here works out from a number whether a factor was counted: one
 * leaves the load when the value it is in is stated anew or is another, and leaves the record only at the engineer's word or with a scarf stated anew. Pure. */
import { allOf, keptLeft, LEAVES_OUT, leftOpen, numbersOf, quoted, scarfEmpty, valueAt, type LeftOut, type ScarfTable } from "./scarf";
import { shown } from "./repair";
import type { UnreadPart } from "./studio-api";

/** One factor of safety a message states. `at`: the scarf's values it is in, by path, none where it is in none; `is`: what those were when it was put there. */
export type FactorSaid = { n: number; quote: string; /** null where the words give no one number */ value: number | null; at: string[]; is: number[];
  /** compared in the answer just given, where each has its own row; in every later one it is a factor stated and not counted */ compared?: "now" | "before";
  /** no factor of its own: words that may ask for the one before it more than once, "1.5 each for heat and for the fitting" */ repeats?: true };
/** A message with no answer: refused, lost on the way, not read, or asked about and the question still open. A factor of safety in it is in no load, whatever its words are. */
export type Unworked = { n: number; text: string };
/** What a conversation has stated: the factors of safety read in it, the numbers left out, and the messages that gave no answer. `next` numbers the factors and the
 * messages, so that Undo knows which a message brought. */
export type ScarfRecord = { factors: FactorSaid[]; left: LeftOut[]; unworked: Unworked[]; next: number };
export const EMPTY_RECORD: ScarfRecord = { factors: [], left: [], unworked: [], next: 1 };
type Steps = readonly { tool: string; change?: unknown }[];

const COUNTED = "safety.factor";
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
export const withMessage = (record: ScarfRecord, text: string): ScarfRecord => ({ ...record, unworked: [...record.unworked, { n: record.next, text }], next: record.next + 1 });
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
/** After a message that was worked: `table` is the scarf as it is now, `held` as it was. `ended`: what was stated for the scarf before a new one, said once.
 * `joined`: whether the message is the one offered that states all of them as one factor, and that factor. `takesOff`: the message says no more than to take the factor
 * off (`TAKES_OFF`), which is the engineer's word on the one that was counted. */
export function afterAnswer(record: ScarfRecord, unread: readonly UnreadPart[], steps: Steps, table: ScarfTable, held: ScarfTable, joined?: number | null, takesOff = false): { record: ScarfRecord; ended: FactorSaid[] } {
  const changes = steps.filter((s) => s.tool === "describe").map((s) => s.change as { whole?: unknown; stated?: { path?: unknown }[] } | null | undefined);
  const stated = new Set(changes.flatMap((c) => (c?.stated ?? []).map((e) => String(e.path)))), anew = !scarfEmpty(held) && changes.some((c) => c?.whole === true);
  const restated = (path: string): boolean => { const [of, key] = path.split("."); return stated.has(path) || (of === "laminate" || of === "patch") && (stated.has(`both.${key}`) || of === "patch" && stated.has(`laminate.${key}`)); };
  const past = later(record), now = added(past, unread, table), takes = now.some(counted);
  const stays = (f: FactorSaid): boolean => f.at.every((path, k) => { const is = valueAt(table, path); return is !== null && Math.abs(is - f.is[k]) <= 1e-4 * Math.max(is, f.is[k]) && !restated(path) && !(takes && path === COUNTED); });
  const before = past.factors.map((f): FactorSaid => (!f.at.length || stays(f) ? f : { n: f.n, quote: f.quote, value: f.value, at: [], is: [] }));
  const all = !!joined && takes && Math.abs((valueAt(table, COUNTED) ?? 0) / joined - 1) < 1e-5; // the one factor it was asked to be
  const off = takesOff && !((valueAt(table, COUNTED) ?? 1) > 1) ? past.factors.filter(counted).map((f) => f.n) : [];
  const kept = anew ? [] : all ? before.filter((f) => f.at.length) : before.filter((f) => !off.includes(f.n) && !(f.repeats && off.includes(f.n - 1)));
  const unworked = anew ? [] : all ? record.unworked.filter((m) => !readWhole(m, past.factors)) : record.unworked;
  return { record: withTable({ factors: [...kept, ...now], left: leftOpen(unread, steps, record.left, table), unworked, next: past.next + now.length }, table),
    ended: anew ? [...past.factors, ...notNamed(record.unworked, past.factors).filter(mayCount).map(({ n, text }): FactorSaid => ({ n, quote: text, value: null, at: [], is: [] }))] : [] };
}
/** A whole message that only takes the factor of safety off. */
export const TAKES_OFF = /^\s*(?:please\s+)?(?:(?:take|leave)\s+(?:the|that|this|our)\s+(?:safety\s+factor|factor(?:\s+of\s+safety)?)\s+(?:off|away|out)|(?:remove|drop|take\s+off|leave\s+out)\s+(?:the|that|this|our)\s+(?:safety\s+factor|factor(?:\s+of\s+safety)?))(?:,?\s+please)?[\s.!]*$/i;
/** After Undo: the record as it was before the answer (`was`, without the message undone), with what was stated since that is in no value and every message still not worked. `gone`: what the change had counted. */
export function afterUndo(record: ScarfRecord, was: ScarfRecord): { record: ScarfRecord; gone: FactorSaid[] } {
  const since = later(record).factors.filter((f) => f.n >= was.next);
  return { record: { factors: [...later(was).factors, ...since.filter((f) => !f.at.length)], left: [...was.left, ...record.left.filter((p) => !was.left.some((q) => q.quote === p.quote))],
    unworked: [...(was.unworked ?? []), ...record.unworked.filter((m) => !was.unworked?.some((w) => w.n === m.n))].sort((a, b) => a.n - b.n), next: record.next }, gone: since.filter((f) => f.at.length && f.quote) };
}

/** The factor all of them make together, where each has a number and none was only compared; null where none is left out. */
export function together(record: ScarfRecord): number | null {
  const these = record.factors.filter((f) => counted(f) || !f.at.length);
  return these.some((f) => !f.at.length) && these.every((f) => f.value !== null && !f.compared) ? Number(these.reduce((all, f) => all * f.value!, 1).toPrecision(6)) : null;
}
/** The two answers to which factors are meant, as they are sent: all of them as one, read like any message, and the one that counts alone, which is the page's. */
export const allCount = (record: ScarfRecord): string | null => { const all = together(record); return all === null ? null : `Use a factor of safety of ${all}${record.factors.filter((f) => counted(f) || !f.at.length).length > 1 ? " for all of them" : ""}`; };
export function onlyCounts(record: ScarfRecord): string | null {
  const one = record.factors.find(counted);
  return one?.value && record.factors.some((f) => !f.at.length) ? `Only ${one.value} counts` : null;
}
/** What a whole message takes off the record: the numbers, the factors not counted and the messages not worked that "leave it out" names, or with "only 1.5 counts"
 * every factor but the one that counts, and those messages. A message goes by a number only where all its numbers are named. Null where it is no such message, or names none of them: it is then read as any other. */
export type TakenOff = { left: LeftOut[]; factors: FactorSaid[]; unworked: Unworked[] };
export function takenOff(message: string, record: ScarfRecord): TakenOff | null {
  const out = record.factors.filter((f) => !f.at.length), one = record.factors.find(counted);
  const only = /^\s*only\s+(?:the\s+)?(?:(?:safety\s+factor|factor(?:\s+of\s+safety)?)\s+(?:of\s+)?)?(\d*\.?\d+)\s+counts[\s.!]*$/i.exec(message);
  if (only) return (out.length || record.unworked.length) && one?.value === Number(only[1]) ? { left: [], factors: out, unworked: record.unworked } : null;
  if (!LEAVES_OUT.test(message)) return null;
  const said = numbersOf(message);
  const left = record.left.filter((p) => allOf(said, numbersOf(p.quote))), named = out.filter((f) => allOf(said, f.value !== null ? [f.value] : numbersOf(f.quote))), factors = out.filter((f) => named.includes(f) || f.repeats && named.some((g) => g.n === f.n - 1));
  const unworked = record.unworked.filter((m) => { const numbers = numbersOf(m.text); return !said.length || numbers.length > 0 && !A_NUMBER_WORD.test(m.text) && allOf(numbers, said); });
  return left.length || factors.length || unworked.length ? { left, factors, unworked } : null;
}
export const without = (record: ScarfRecord, these: TakenOff): ScarfRecord => ({ ...later(record), left: record.left.filter((p) => !these.left.includes(p)), unworked: record.unworked.filter((m) => !these.unworked.includes(m)), factors: later(record).factors.filter((f) => !these.factors.some((g) => g.n === f.n)) });

/** One factor in words, its number and the engineer's own words for it; where those have none, that is said. */
const named = (f: FactorSaid): string => (f.value === null ? f.quote ? `${quoted([f])}${NUMBER_WORDS.test(f.quote) ? "" : " (no number with it)"}` : "one in an earlier message" : `${shown(f.value)}${f.quote ? ` (${quoted([f])})` : ""}`);
export const factorsNamed = (these: readonly FactorSaid[]): string => these.map(named).join("; ");
const messages = (these: readonly Unworked[]): string => quoted(these.map((m) => ({ quote: m.text })));
export const takenOffSaid = ({ left, factors, unworked }: TakenOff): string => `Left out, as you said: ${[...(left.length ? [quoted(left)] : []), ...(factors.length ? [`the factor${factors.length > 1 ? "s" : ""} of safety ${factorsNamed(factors)}`] : []),
  ...(unworked.length ? [`the message${unworked.length > 1 ? "s" : ""} ${messages(unworked)}`] : [])].join("; ")}.`;
/** The one question under what is not counted, whatever its words are: only the engineer can say that the load or a strength worked with has a factor in it already, and leaving it out is how. */
const already = (out: readonly FactorSaid[]): string => { const one = out.find((f) => f.value !== null);
  return out.length > 1 ? `Is any of them already in the load or a strength this answer uses? If so, leave that one out${one ? `, as in "leave out the ${shown(one.value!)}"` : ""}.` : 'Is it already in the load or a strength this answer uses? If so, say "leave it out".'; };
/** What is stated and not counted, in one sentence, and what words may ask for a factor more than once, in another; none where there is no such. */
export function outSaid(factors: readonly FactorSaid[]): string[] {
  const out = factors.filter((f) => isOut(f) && !f.repeats), many = out.length > 1, lower = "the load is lower, and a length longer";
  const again = factors.map((f) => ({ f, once: factors.some((g) => g.n === f.n - 1 && g.at.length > 0) })).filter(({ f }) => f.repeats && isOut(f));
  return [...(out.length ? [`Stated and not counted: ${factorsNamed(out)}. If ${many ? "they are" : "it is"} meant too, ${lower}. ${already(out)}`] : []),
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
    const at = Array.isArray(f.at) && Array.isArray(f.is) && f.at.length === f.is.length && f.at.every((p, i) => { const v = typeof p === "string" ? valueAt(table, p) : null; return v !== null && is(f.is![i]) && Math.abs(v - f.is![i]) <= 1e-4 * Math.max(v, f.is![i]); }) ? f.at : [];
    return { n: is(f.n) ? f.n : k + 1, quote: typeof f.quote === "string" ? f.quote : "", value: is(f.value) ? f.value : null, at, is: at.length ? f.is! : [], ...(f.compared && !at.length ? { compared: "before" as const } : {}), ...(f.repeats ? { repeats: true as const } : {}) };
  });
  const unworked = (Array.isArray(held.unworked) ? held.unworked : []).filter((m): m is Unworked => !!m && typeof m === "object" && is((m as Unworked).n) && typeof (m as Unworked).text === "string").map(({ n, text }) => ({ n, text }));
  return withTable({ factors, left: keptLeft(values), unworked, next: Math.max(is(held.next) ? held.next : 1, ...[...factors, ...unworked].map((e) => e.n + 1)) }, table);
}
