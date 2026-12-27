/** The record of every factor of safety a scarf's conversation states, and whether each is in the load (ADR-0243 amendment 6). The API lists what one message
 * states and where the plan counted it; this file keeps the list over the conversation. Nothing here works out from a number whether a factor was counted: one
 * leaves the load when the value it is in is stated anew or is another, and leaves the record only at the engineer's word or with a scarf stated anew. Pure. */
import { allOf, keptLeft, LEAVES_OUT, leftOpen, numbersOf, quoted, scarfEmpty, valueAt, type LeftOut, type ScarfTable } from "./scarf";
import { shown } from "./repair";
import type { UnreadPart } from "./studio-api";

/** One factor of safety a message states. `at`: the scarf's values it is in, by path, none where it is in none; `is`: what those were when it was put there. */
export type FactorSaid = { n: number; quote: string; /** null where the words give no one number */ value: number | null; at: string[]; is: number[];
  /** compared in the answer just given, where each has its own row; in every later one it is a factor stated and not counted */ compared?: "now" | "before";
  /** the message says that the load or the strengths had it in them */ already?: true };
/** What a conversation has stated: every factor of safety, and every number left out. `next` numbers the factors, so that Undo knows which a message brought. */
export type ScarfRecord = { factors: FactorSaid[]; left: LeftOut[]; next: number };
export const EMPTY_RECORD: ScarfRecord = { factors: [], left: [], next: 1 };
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
    return { n: record.next + k, quote, value: at.includes(COUNTED) ? valueAt(table!, COUNTED) : factor?.value ?? null, at, is: held ? is as number[] : [], ...(factor?.compared && !at.length ? { compared: "now" as const } : {}), ...(factor?.already && at.length ? { already: true as const } : {}) };
  });
}
/** A factor the table has and no entry is for: it gets one, so the record never disagrees with what the load is worked with. */
function withTable(record: ScarfRecord, table: ScarfTable): ScarfRecord {
  const factor = valueAt(table, COUNTED);
  return factor === null || factor <= 1 || record.factors.some(counted) ? record
    : { ...record, factors: [...record.factors, { n: record.next, quote: "", value: factor, at: [COUNTED], is: [factor] }], next: record.next + 1 };
}
/** After a message that gave no answer: refused, asked about and then dropped, or lost on the way. Nothing it states is in any value. */
export function withUnworked(record: ScarfRecord, unread: readonly UnreadPart[]): ScarfRecord {
  const before = later(record), now = added(before, unread, null).map(({ compared: _, ...f }): FactorSaid => f);
  return now.length ? { ...before, factors: [...before.factors, ...now], next: before.next + now.length } : before;
}
/** After a message that was worked: `table` is the scarf as it is now, `held` as it was. `ended`: what was stated for the scarf before a new one, said once.
 * `joined`: whether the message is the one offered that states all of them as one factor, and that factor. */
export function afterAnswer(record: ScarfRecord, unread: readonly UnreadPart[], steps: Steps, table: ScarfTable, held: ScarfTable, joined?: number | null): { record: ScarfRecord; ended: FactorSaid[] } {
  const changes = steps.filter((s) => s.tool === "describe").map((s) => s.change as { whole?: unknown; stated?: { path?: unknown }[] } | null | undefined);
  const stated = new Set(changes.flatMap((c) => (c?.stated ?? []).map((e) => String(e.path)))), anew = !scarfEmpty(held) && changes.some((c) => c?.whole === true);
  const restated = (path: string): boolean => { const [of, key] = path.split("."); return stated.has(path) || (of === "laminate" || of === "patch") && (stated.has(`both.${key}`) || of === "patch" && stated.has(`laminate.${key}`)); };
  const past = later(record), now = added(past, unread, table), takes = now.some(counted);
  const stays = (f: FactorSaid): boolean => f.at.every((path, k) => { const is = valueAt(table, path); return is !== null && Math.abs(is - f.is[k]) <= 1e-4 * Math.max(is, f.is[k]) && !restated(path) && !(takes && path === COUNTED); });
  const before = past.factors.map((f): FactorSaid => (!f.at.length || stays(f) ? f : { n: f.n, quote: f.quote, value: f.value, at: [], is: [] }));
  const all = !!joined && takes && Math.abs((valueAt(table, COUNTED) ?? 0) / joined - 1) < 1e-5; // the one factor it was asked to be
  const kept = anew ? [] : all ? before.filter((f) => f.at.length) : before;
  return { record: withTable({ factors: [...kept, ...now], left: leftOpen(unread, steps, record.left, table), next: past.next + now.length }, table), ended: anew ? past.factors : [] };
}
/** After Undo: the record as it was before the answer, with what was stated since that is in no value. `gone`: what the change had counted. */
export function afterUndo(record: ScarfRecord, was: ScarfRecord): { record: ScarfRecord; gone: FactorSaid[] } {
  const since = later(record).factors.filter((f) => f.n >= was.next);
  return { record: { factors: [...later(was).factors, ...since.filter((f) => !f.at.length)], left: [...was.left, ...record.left.filter((p) => !was.left.some((q) => q.quote === p.quote))], next: record.next }, gone: since.filter((f) => f.at.length && f.quote) };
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
/** What a whole message takes off the record: the numbers and the factors not counted that "leave it out" names, or with "only 1.5 counts" every factor but the
 * one that counts. Null where it is no such message, or names none of them: it is then read as any other. */
export function takenOff(message: string, record: ScarfRecord): { left: LeftOut[]; factors: FactorSaid[] } | null {
  const out = record.factors.filter((f) => !f.at.length), one = record.factors.find(counted);
  const only = /^\s*only\s+(?:the\s+)?(?:(?:safety\s+factor|factor(?:\s+of\s+safety)?)\s+(?:of\s+)?)?(\d*\.?\d+)\s+counts[\s.!]*$/i.exec(message);
  if (only) return out.length && one?.value === Number(only[1]) ? { left: [], factors: out } : null;
  if (!LEAVES_OUT.test(message)) return null;
  const said = numbersOf(message);
  const left = record.left.filter((p) => allOf(said, numbersOf(p.quote))), factors = out.filter((f) => allOf(said, f.value !== null ? [f.value] : numbersOf(f.quote)));
  return left.length || factors.length ? { left, factors } : null;
}
export const without = (record: ScarfRecord, these: { left: LeftOut[]; factors: FactorSaid[] }): ScarfRecord => ({ ...later(record), left: record.left.filter((p) => !these.left.includes(p)), factors: later(record).factors.filter((f) => !these.factors.some((g) => g.n === f.n)) });

/** One factor in words, its number and the engineer's own words for it. */
const named = (f: FactorSaid): string => (f.value === null ? f.quote ? quoted([f]) : "one in an earlier message" : `${shown(f.value)}${f.quote ? ` (${quoted([f])})` : ""}`);
export const factorsNamed = (these: readonly FactorSaid[]): string => these.map(named).join("; ");
export const takenOffSaid = ({ left, factors }: { left: LeftOut[]; factors: FactorSaid[] }): string => `Left out, as you said: ${[...(left.length ? [quoted(left)] : []), ...(factors.length ? [`the factor${factors.length > 1 ? "s" : ""} of safety ${factorsNamed(factors)}`] : [])].join("; ")}.`;
/** What is stated and not counted, in one sentence; none where every one is. */
export function outSaid(factors: readonly FactorSaid[]): string[] {
  const out = factors.filter(isOut), many = out.length > 1;
  return out.length ? [`Stated and not counted: ${factorsNamed(out)}. If ${many ? "they are" : "it is"} meant too, the load is lower, and a length longer.`] : [];
}

/** What a conversation was kept with, read back; an earlier page's word that a factor may be left out is one with no number. */
export function keptRecord(values: unknown, table: ScarfTable): ScarfRecord {
  const held = (values && typeof values === "object" ? values : {}) as { factors?: unknown; next?: unknown; uncounted?: unknown }, is = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
  const factors = (Array.isArray(held.factors) ? held.factors : held.uncounted === true ? [{ quote: "" }] : []).filter((f): f is Partial<FactorSaid> => !!f && typeof f === "object").map((f, k): FactorSaid => {
    const at = Array.isArray(f.at) && Array.isArray(f.is) && f.at.length === f.is.length && f.at.every((p, i) => { const v = typeof p === "string" ? valueAt(table, p) : null; return v !== null && is(f.is![i]) && Math.abs(v - f.is![i]) <= 1e-4 * Math.max(v, f.is![i]); }) ? f.at : [];
    return { n: is(f.n) ? f.n : k + 1, quote: typeof f.quote === "string" ? f.quote : "", value: is(f.value) ? f.value : null, at, is: at.length ? f.is! : [], ...(f.compared && !at.length ? { compared: "before" as const } : {}), ...(f.already && at.length ? { already: true as const } : {}) };
  });
  return withTable({ factors, left: keptLeft(values), next: Math.max(is(held.next) ? held.next : 1, ...factors.map((f) => f.n + 1)) }, table);
}
